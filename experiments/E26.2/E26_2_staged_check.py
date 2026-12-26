"""E26.2: what the check costs beside the arrays that work, and beside faster ones.

E26 and E26.1 cost the check of one transform on one array of 256 rows. With the fitted devices of
E25 only small arrays give right products, and E29 runs the transform in two stages of 16
sub-transforms of 16 points, each with its own verdict. Here the checkers of E26 are built for 16
points, and beside them a check that finds the place of one wrong coefficient by trying the 16
places instead of dividing, one without a repair, and a small digital transform that computes a
rejected sub-transform again. Their energies are put together with the verdicts of E29. Three
things that E26.1 left open for one array of 256 rows are measured as well: two buffers that take
turns when the array delivers the next transform before the last one has been read, the
subtraction of the two passes of a sign split, and the digital transform with the small inputs
for which the sign split is made.

Usage:  python experiments/E26.2/E26_2_staged_check.py [--smoke]
Needs Icarus Verilog, yosys and OpenSTA, with the library files named in synth/README.md.
"""
import argparse
import csv
import itertools
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)] + [str(HERE.parent / d) for d in ("E25", "E26", "E26.1", "E28", "E29")]
import E26_2_config as C  # noqa: E402
import E26_1_cell_delays as F  # noqa: E402
import E26_hardware as H  # noqa: E402
import E29_config as S  # noqa: E402
from E25_measured_devices import TIMES, calibration, deviations  # noqa: E402
from E28_input_laws import sample  # noqa: E402
from pcm_ntt import runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.checker import CORRECTED, REJECTED, Checker  # noqa: E402
from pcm_ntt.decoders import Decoders  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import ntt_matrix, stage_matrix  # noqa: E402

ROOT = runs.ROOT
F.SYN, F.BUILD = SYN, BUILD = "synth/E26.2", "build/E26.2"      # the flow of E26.1, its scripts and reports kept here
Q, P = C.Q, C.POINTS
ROOT16 = pow(C.OMEGA, C.N // P, Q)
SMALL = "rtl/E26.2/points16.v"                                 # the sizes of a check of 16 points, read first
GATE, UNITS = "rtl/E26/clock_gate.v", H.UNITS
# design: top, sources to build it (None: a netlist of E26 or E26.1), netlist, sources of the testbench, its top
DESIGNS = {
    "checker3, 16 points": ("checker_top", [SMALL] + H.CHECKERS["checker3"]["src"], None,
                            [SMALL, "tb/E26.1/tb_stream_edge.v"], "tb_stream_edge"),
    "checker4, 16 points": ("checker4_top", [SMALL] + H.CHECKERS["checker4"]["src"], None,
                            [SMALL, "tb/E26.1/tb_stream4_edge.v"], "tb_stream4_edge"),
    "detector3, 16 points": ("detector_top", [SMALL, "rtl/E26.2/three_references.v"] + H.CHECKERS["checker3"]["src"][:-1]
                             + ["rtl/E26/checker_stream4.v", "rtl/E26.2/detector_stream.v", UNITS[1]], None,
                             [SMALL, "rtl/E26.2/three_references.v", "tb/E26.2/tb_detect.v"], "tb_detect"),
    "detector4, 16 points": ("detector_top", [SMALL] + H.CHECKERS["checker3"]["src"][:-1]
                             + ["rtl/E26/checker_stream4.v", "rtl/E26.2/detector_stream.v", UNITS[1]], None,
                             [SMALL, "tb/E26.2/tb_detect.v"], "tb_detect"),
    "trial3, 16 points": ("trial_top", [SMALL, "rtl/E26.2/three_references.v"] + H.CHECKERS["checker3"]["src"][:-1]
                          + ["rtl/E26/checker_stream4.v", "rtl/E26.2/trial_stream.v", UNITS[1]], None,
                          [SMALL, "rtl/E26.2/three_references.v", "tb/E26.2/tb_trial.v"], "tb_trial"),
    "trial4, 16 points": ("trial_top", [SMALL] + H.CHECKERS["checker3"]["src"][:-1]
                          + ["rtl/E26/checker_stream4.v", "rtl/E26.2/trial_stream.v", UNITS[1]], None,
                          [SMALL, "tb/E26.2/tb_trial.v"], "tb_trial"),
    "recomputation, 16 points": ("ntt_small", [SMALL, GATE, "rtl/E26/modsub.v", *UNITS, "rtl/E26.2/ntt_small.v"], None,
                                 [SMALL, "tb/E26.2/tb_small.v"], "tb_small"),
    "buffer, 16 words": ("output_buffer", [SMALL, GATE, "rtl/E26.1/output_buffer.v"], None,
                         [SMALL, "tb/E26.1/tb_buffer.v"], "tb_buffer"),
    "two buffers": ("output_buffer_pair", [GATE, "rtl/E26.1/output_buffer.v", "rtl/E26.2/output_buffer_pair.v"], None,
                    ["tb/E26.2/tb_pair.v"], "tb_pair"),
    "subtraction of two passes": ("split_subtract", [GATE, "rtl/E26.2/split_subtract.v"], None,
                                  ["tb/E26.2/tb_split.v"], "tb_split"),
    "reduction of a stage output": ("reduce_fold", None, "synth/E26.1/out/reduce.v",
                                    [SMALL, "tb/E26.1/tb_reduce.v"], "tb_reduce"),
    "reduction of two passes": ("reduce_fold", None, "synth/E26.1/out/reduce.v", ["tb/E26.1/tb_reduce.v"], "tb_reduce"),
    "digital transform": ("ntt_top", None, "synth/E26/out/ntt_gated.v", ["tb/E26.1/tb_ntt_edge.v"], "tb_ntt_edge"),
}
# what a check does with a wrong sub-transform; whatever it does not repair is computed again
WAYS = {"checker": "repair by division", "trial": "repair of one by trial", "detector": "no repair"}
REFS = {f"{what}{refs}, 16 points": refs for what in WAYS for refs in (3, 4)}


def lines_of(design):
    """The form of the verdict lines of a testbench (3 or 4, as in E26): that of four references names two repairs."""
    return 4 if design.startswith("checker4") else 3


def key_of(design):
    return re.sub(r"\W+", "_", design)


def read_csv(path):
    with open(ROOT / path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ------------------------------------------------------------------ the check of 16 points
class Rules:
    """The decisions of E26 for a sub-transform of 16 points."""

    def __init__(self):
        self.F = stage_matrix(P, Q, C.OMEGA, C.N)
        self.chk, self.dec = Checker(P, Q, ROOT16), Decoders(P, Q, ROOT16)
        self.A = alphabet(S.CELL_BITS, 1, Q)
        self.inA = np.zeros(Q, dtype=bool)
        self.inA[self.A] = True

    def decide(self, e, design):
        """Verdict, coordinates and values, as in E26; a detector only accepts or rejects."""
        refs = REFS[design]
        s = self.dec.syndromes(e, refs)
        if design.startswith("detector"):
            none = np.zeros((2, e.shape[1]), dtype=np.int64)
            return np.where(s.any(axis=0), REJECTED, 0), none - 1, none
        if refs == 3 or design.startswith("trial"):
            v, i, val = self.chk.decide(s, "all")
            if refs == 4:                                          # the fourth syndrome must fit too
                fits = np.where(v == CORRECTED, (s[3] - val * self.dec.C[3][np.maximum(i, 0)]) % Q == 0, s[3] == 0)
                v, i, val = (np.where(fits, a, b) for a, b in ((v, REJECTED), (i, -1), (val, 0)))
            return v, np.stack([i, np.full_like(i, -1)]), np.stack([val, np.zeros_like(val)])
        return self.dec.decide(s, "peterson", None, self.inA)


KINDS = ("no error", "one wrong coefficient", "a pair that cancels in s0", "two wrong coefficients, values in A",
         "three wrong coefficients, values in A", "eight wrong coefficients, values in A")


def errors_of(kind, n, rules, rng, spread=False):
    """n errors (16 x n) of one kind; spread: a single error visits the coordinates evenly."""
    e = np.zeros((P, n), dtype=np.int64)
    weight = dict(zip(KINDS, (0, 1, 2, 2, 3, 8)))[kind]
    for c in range(n):
        i = rng.choice(P, weight, replace=False)
        v = rng.choice(rules.A, weight)
        if spread and weight == 1:
            i[0] = (2 * c + 1) % P
        if kind == KINDS[2]:
            v[1] = Q - v[0]
        e[i, c] = v
    return e


def device_errors(rules, log):
    """Wrong outputs of a sub-transform on the arrays of E29 (first stage, every device, calibration and time)."""
    model = TraceModel(rules.F, Q, S.CELL_BITS, 1)
    rng, out = np.random.default_rng([C.VEC_SEED, 1]), []
    cases = [(d, c, k) for d in range(len(S.DEVICES)) for c in range(len(S.CALIBRATIONS)) for k in range(C.DEVICE_INSTANCES)]
    per = -(-C.DEVICE_OUTPUTS // (len(cases) * len(TIMES))) + 8
    for d, c, k in cases:
        tag = [S.SEED, d, c, P, k]
        D = deviations(model, S.DEVICES[d], S.CELL_BITS, calibration(S.DEVICES[d], S.CELL_BITS),
                       np.random.default_rng(tag + [0]), S.CALIBRATIONS[c], np.random.default_rng(tag + [0, 7]))
        for j in range(len(TIMES)):
            e = model.output_error(model.run(D[j], rng.integers(0, Q, (P, 512))), 512)
            wrong = np.nonzero(e.any(axis=0))[0]
            out.append(e[:, wrong[:per]])
    e = np.concatenate(out, axis=1)
    e = e[:, rng.permutation(e.shape[1])[:C.DEVICE_OUTPUTS]]
    log.info(f"wrong sub-transforms of the devices of E29: {e.shape[1]}, up to {np.count_nonzero(e, axis=0).max()} wrong "
             f"coefficients")
    return e


def no_place_errors(n, rules, rng):
    """n errors (16 x n) with the syndromes of one wrong coefficient, s_r = s0 t^r for r < 4, at a t that is no w^(-i).

    They pass the product tests, so a check that looks for the place looks through all of them. The
    error lies on the coordinates 0 to 3: four columns of the references are independent.
    """
    V, e = [[int(rules.dec.C[r][i]) for i in range(4)] for r in range(4)], np.zeros((P, n), dtype=np.int64)
    for c in range(n):
        t = int(rng.integers(2, Q))
        while pow(t, P, Q) == 1:
            t = int(rng.integers(2, Q))
        s0 = int(rng.integers(1, Q))
        rows = [V[r] + [s0 * pow(t, r, Q) % Q] for r in range(4)]
        for i in range(4):                                        # Gauss and Jordan, pivots are not 0: a Vandermonde matrix
            inv = pow(rows[i][i], -1, Q)
            rows[i] = [v * inv % Q for v in rows[i]]
            for k in range(4):
                if k != i:
                    rows[k] = [(a - rows[k][i] * b) % Q for a, b in zip(rows[k], rows[i])]
        e[:4, c] = [row[4] for row in rows]
    return e


def decision_errors(rules, log):
    """Errors for the comparison of the circuits with the decisions, and the name of the set of each."""
    rng, e, name = np.random.default_rng(C.VEC_SEED), [], []

    def add(label, x):
        e.append(x)
        name.extend([label] * x.shape[1])
    add("no error", np.zeros((P, 16), dtype=np.int64))
    single = np.zeros((P, C.VEC_SINGLE), dtype=np.int64)
    n = np.arange(C.VEC_SINGLE)
    single[n % P, n] = rules.A[n // P % len(rules.A)]
    add("one wrong coefficient, every coordinate and value of A", single)
    for kind in KINDS[2:]:
        add(kind, errors_of(kind, C.VEC_EACH, rules, rng))
    any_two = np.zeros((P, C.VEC_EACH), dtype=np.int64)
    for c in range(C.VEC_EACH):
        any_two[rng.choice(P, 2, replace=False), c] = rng.integers(1, Q, 2)
    add("two wrong coefficients of any value", any_two)
    add("wrong in every coefficient, any value", rng.integers(1, Q, (P, C.VEC_EACH)))
    add("syndromes of one error at no place", no_place_errors(C.VEC_EACH, rules, rng))
    add("wrong outputs of the devices of E29", device_errors(rules, log))
    return np.concatenate(e, axis=1), np.array(name)


# ------------------------------------------------------------------ simulations
def simulate(run_dir, design, netlist, tag, args, defs, mode, power=True):
    """One simulation: the RTL, or the netlist with every gate at once or with the delays of its cells."""
    top, src, _, tb, tb_top = DESIGNS[design]
    key, delay = key_of(design), C.EDGE_DELAY_NS.get(mode, 1.0)
    name = f"{key}_{tag}_{mode.replace(' ', '_')}"
    vvp, vcd = f"{BUILD}/{name}.vvp", f"{BUILD}/{name}.vcd"
    pre, bench = [f for f in tb if f.startswith("rtl/")], [f for f in tb if f.startswith("tb/")]
    if mode == "rtl":
        cmd = [*H.SIZE, *defs, "-s", tb_top, *(src or []), *bench]
    elif mode == "zero delay":
        cmd = [*H.GATE_SIM, *H.SIZE, *defs, "-s", tb_top, *pre, *H.CELLS, netlist, *bench]
    else:
        cmd = ["-gspecify", f"-DTB={tb_top}", *H.SIZE, *defs, "-s", tb_top, "-s", "sdf_annotate", *pre,
               *F.timing_models()[::-1], netlist, *bench, F.SDF_TOP]
        args = args + [f"+SDF={BUILD}/{key}.sdf"]
    F.sh(["iverilog", "-g2012", "-o", vvp, *cmd])
    text = F.sh(["vvp", "-n", vvp, *args, f"+D={delay}"] + ([f"+VCD={vcd}"] if power else []),
                runs.rel(run_dir / "rtl" / f"{name}.txt"))
    (ROOT / vvp).unlink()
    if not power:
        return text, None, None
    cycles = int(re.search(r"^W (\d+)", text, re.M).group(1))
    pw = F.power(key, top, netlist, vcd, tb_top, f"{tag}_{mode.replace(' ', '_')}")
    (ROOT / vcd).unlink()
    return text, cycles, pw


def numbers(text, head, skip):
    return np.array([[int(v) for v in line.split()[1 + skip:]] for line in text.splitlines() if line.startswith(head + " ")])


def save_hex(run_dir, name, values, width):
    path = run_dir / "rtl" / f"{name}.hex"
    H.write_hex(path, np.asarray(values).ravel(), width)
    return runs.rel(path)


def window(label, count, periods, args, defs, check):
    return {"window": label, "count": count, "period": periods, "args": args, "defs": defs, "check": check}


def outputs(run_dir, name, y, x, refs):
    return [f"+Y={save_hex(run_dir, name + '_y', y.T, 4)}", f"+X={save_hex(run_dir, name + '_x', x[:refs].T, 4)}"]


def checker_windows(run_dir, design, rules):
    refs, T, rows = REFS[design], C.CHECKED + 2, []
    for k, kind in enumerate(KINDS):
        rng = np.random.default_rng([C.KIND_SEED, k])
        e, x = errors_of(kind, T, rules, rng, spread=True), rng.integers(0, Q, (P, T))
        want = rules.decide(e, design)[0]

        def check(text, want=want):
            got = H.parse(text, "C", lines_of(design), True)[0]
            # the verdict of the last sub-transform of the window may come on its closing edge
            return int(len(got) < T - 2) + int((got != want[:len(got)]).sum())
        args = outputs(run_dir, f"window_{refs}_{k}", (rules.F @ x + e) % Q, x, refs)
        long = design == "checker4, 16 points" and kind in KINDS[2:4]
        period = C.LONG_PERIOD if long else C.STAGE_PERIOD
        rows.append(window(kind, C.CHECKED, period, args + ["+P=1", f"+GAP={period - 1 - P}", "+WINDOW"],
                           [f"-DCASES={T}"], check))
    return rows


def repairs_for(y, count, rng):
    """`count` repairs for every transform (rows of y): the words of the testbench and what is read."""
    words, want = [], y.copy()
    for c in range(len(y)):
        where = rng.choice(y.shape[1], 2, replace=False)
        for j in range(2):
            value, on = int(rng.integers(1, Q)), int(j < count)
            words.append((on << 23) | (int(where[j]) << 13) | value)
            if on:
                want[c, where[j]] = (want[c, where[j]] - value) % Q
    return words, want


def buffer_windows(run_dir, design, n):
    pair = design == "two buffers"
    rows, transforms = [], C.PAIR_TRANSFORMS if pair else C.BUFFERED
    periods = C.PAIR_PERIODS if pair else {C.STAGE_PERIOD: (0, 1, 2)}
    for period, repairs in periods.items():
        for count in repairs:
            rng = np.random.default_rng([C.BUFFER_SEED, n, count])
            y = rng.integers(0, Q, (transforms, n))
            words, want = repairs_for(y, count, rng)
            args = [f"+Y={save_hex(run_dir, f'buffer_{n}_{count}_y', y, 4)}",
                    f"+F={save_hex(run_dir, f'buffer_{n}_{count}_f', words, 6)}"]

            def check(text, want=want):
                got = numbers(text, "B", 1)
                return int(got.shape != want.shape) or int((got != want).sum())
            rows.append(window(f"{count} repair{'s' if count != 1 else ''}, {period} cycles", transforms, period, args,
                               [f"-DCASES={transforms}", f"-DPERIOD={period}", f"-DVERDICT={C.VERDICT}"], check))
    return rows


def split_products(n):
    """Unreduced outputs of the two passes of a sign split, CBD(2) inputs: W |x|+ and W |x|-, one column per transform."""
    x = sample("CBD(2)", Q, (C.N, n), np.random.default_rng(C.SPLIT_SEED))
    W = ntt_matrix(C.N, Q, C.OMEGA)
    return W @ np.maximum(x, 0), W @ np.maximum(-x, 0), W @ x % Q


def other_windows(run_dir, design, rules):
    def lines(head, want, skip=0):
        def check(text):
            got = numbers(text, head, skip)
            return int(got.size != want.size) or int((got.ravel() != want.ravel()).sum())
        return check
    if design == "recomputation, 16 points":
        rows, x = [], np.random.default_rng(C.RECOMPUTE_SEED).integers(0, Q, (P, C.RECOMPUTED))
        for label, period in (("one after the other", 0), (f"one every {C.STAGE_PERIOD} cycles", C.STAGE_PERIOD)):
            rows.append(window(label, C.RECOMPUTED, period, [f"+X={save_hex(run_dir, f'recompute_{period}_x', x.T, 4)}"],
                               [f"-DCASES={C.RECOMPUTED}", f"-DPERIOD={period}"], lines("Y", (rules.F @ x % Q).T, 1)))
        return rows
    if design == "buffer, 16 words":
        return buffer_windows(run_dir, design, P)
    if design == "two buffers":
        return buffer_windows(run_dir, design, C.N)
    n = C.BUFFERED
    if design == "reduction of a stage output":
        x = np.random.default_rng([C.RECOMPUTE_SEED, 1]).integers(0, Q, (P, 8 * n))
        s = rules.F @ x
        return [window("outputs of a stage", 8 * n, C.STAGE_PERIOD, [f"+S={save_hex(run_dir, 'stage_s', s.T, 9)}"],
                       [f"-DCASES={s.size}", f"-DPERIOD={C.STAGE_PERIOD}"], lines("R", s.T % Q))]
    plus, minus, want = split_products(n)
    period = C.SPLIT_PERIOD
    down = slice(None, None, -1)                                  # descending index, as the array delivers them
    if design == "reduction of two passes":
        s = np.stack([plus[down], minus[down]]).transpose(2, 0, 1)      # transform, pass, index
        return [window("both passes, CBD(2)", n, period, [f"+S={save_hex(run_dir, 'split_s', s, 9)}"],
                       [f"-DCASES={s.size}", f"-DPERIOD={period // 2}"], lines("R", s % Q))]
    if design == "subtraction of two passes":
        args = [f"+P={save_hex(run_dir, 'split_p', plus.T % Q, 4)}", f"+M={save_hex(run_dir, 'split_m', minus.T % Q, 4)}"]
        return [window("both passes, CBD(2)", n, period, args, [f"-DCASES={n}", f"-DPERIOD={period}"],
                       lines("R", want[down].T))]
    rows = []
    for k, law in enumerate(C.NTT_LAWS):
        x = sample(law, Q, (C.N, C.NTT_TRANSFORMS), np.random.default_rng([C.NTT_SEED, k])) % Q
        rows.append(window(f"transforms back to back, {law} residues", C.NTT_TRANSFORMS, "",
                           [f"+X={save_hex(run_dir, f'ntt_{k}_x', x.T, 4)}"], [f"-DCASES={C.NTT_TRANSFORMS}"],
                           lines("Y", (ntt_matrix(C.N, Q, C.OMEGA) @ x % Q).T, 1)))
    return rows


def decisions(run_dir, design, netlist, rules, e, name, log):
    """The verdicts of the RTL on every error, one after the other and each alone, and of the netlist on some of each
    set, against the decisions."""
    refs, rows = REFS[design], []
    x = np.random.default_rng([C.VEC_SEED, refs]).integers(0, Q, e.shape)
    some = np.concatenate([np.nonzero(name == s)[0][H.spread(0, int((name == s).sum()), C.NET_PER_SET)]
                           for s in dict.fromkeys(name)])
    every = np.arange(e.shape[1])
    for mode, keep in (("rtl", every), ("rtl, alone", every), ("zero delay", some), ("cell delays", some)):
        alone = mode == "rtl, alone"
        y = (rules.F @ x[:, keep] + e[:, keep]) % Q
        args = outputs(run_dir, f"decisions_{refs}_{'all' if len(keep) == len(every) else 'some'}", y, x[:, keep], refs)
        text, _, _ = simulate(run_dir, design, netlist, "alone" if alone else "decisions",
                              args + ["+P=1", f"+GAP={C.ALONE_GAP if alone else 0}"], [f"-DCASES={len(keep)}"],
                              "rtl" if alone else mode, False)
        got, want = H.parse(text, "C", lines_of(design), True), rules.decide(e[:, keep], design)
        assert len(got[0]) == len(keep)
        bad = H.mismatches(got, want)
        for s in dict.fromkeys(name):
            m = name[keep] == s
            rows.append({"design": design, "simulation": mode, "errors": s, "count": int(m.sum()),
                         "clean": int((got[0][m] == 0).sum()), "corrected": int((got[0][m] == CORRECTED).sum()),
                         "rejected": int((got[0][m] == REJECTED).sum()), "mismatches": int(bad[m].sum()),
                         "cycles_to_verdict_min": int(got[3][m].min()), "cycles_to_verdict_max": int(got[3][m].max()),
                         "cycles_to_rejection_max": int(max(got[3][m & (got[0] == REJECTED)], default=0))})
    log.info(f"decisions {design}: {sum(r['count'] for r in rows)} outputs, mismatches {sum(r['mismatches'] for r in rows)}")
    return rows


# ------------------------------------------------------------------ what a transform costs
def system_rows(energy):
    """The transform in two stages of E29 with every sub-transform checked: the verdicts of E29 with the energies here."""
    get = {(r["design"], r["window"], r["simulation"]): r["energy_each_nJ"] for r in energy}
    array = next(r for r in read_csv(f"{C.E10_1_RUN}/per_transform.csv") if r["case"] == C.STAGE_CASE)
    array_nj = float(array["energy_per_transform_nJ"])
    digital = {r["simulation"]: float(r["energy_per_transform_nJ"]) for r in read_csv(f"{C.E26_1_RUN}/energy.csv")
               if r["design"] == "ntt" and r["window"] == "transforms back to back" and r["inputs"] == "edge"}
    product_nj = float(next(r for r in read_csv(f"{C.E5_1_RUN}/units.csv")
                            if r["unit"] == "modmul_barrett" and r["q"] == str(Q))["energy_pJ"]) / 1e3
    verdicts = [r for r in read_csv(f"{C.E29_RUN}/system.csv") if r["radix"] == str(P)]
    reduction = {mode: get["reduction of a stage output", "outputs of a stage", mode] for mode in C.EDGE_DELAY_NS}
    work = {(r["window"], r["simulation"]): r for r in energy if r["design"] == "recomputation, 16 points"}
    rows = []
    for device in S.DEVICES:
        for how in S.CALIBRATIONS:
            mine = [r for r in verdicts if r["device"] == device and r["calibration"] == how]
            for t in dict.fromkeys(r["time"] for r in mine):
                at = {r["scheme"]: r for r in mine if r["time"] == t}
                one = float(at[S.SCHEMES[3]]["repaired_per_transform"])
                for what, refs in itertools.product(WAYS, (3, 4)):
                    # four references that repair one coefficient repair what three do and recompute the rest
                    r = at[S.SCHEMES[4 if refs == 4 and what == "checker" else 3]]
                    fixed, again, blocks = (float(r[k]) for k in ("repaired_per_transform", "recomputed_per_transform",
                                                                  "blocks_per_transform"))
                    if what == "detector":                       # every wrong sub-transform is computed again
                        fixed, again = 0.0, fixed + again
                    # three references repair one wrong coefficient; what four repair beyond that are pairs
                    single, two = min(one, fixed), max(fixed - one, 0.0)
                    row = {"device": device, "calibration": how, "time": t, "references": refs,
                           "way": WAYS[what],
                           "repaired": f"{fixed:.4g}", "recomputed": f"{again:.4g}", "sub_transforms": int(blocks)}
                    for mode, tag in (("zero delay", ""), ("cell delays", "_cell_delays")):
                        e = {k: get[f"{what}{refs}, 16 points", k, mode] for k in KINDS}
                        check = blocks * e[KINDS[0]] + single * (e[KINDS[1]] - e[KINDS[0]]) + \
                            two * (e[KINDS[3]] - e[KINDS[0]]) + again * (e[KINDS[5]] - e[KINDS[0]])
                        hold = {n: get["buffer, 16 words", f"{n} repair{'s' if n != 1 else ''}, {C.STAGE_PERIOD} cycles", mode]
                                for n in range(3)}
                        # the outputs until they are read, and the inputs until the verdict, for the recomputation
                        buffer = 2 * blocks * hold[0] + single * (hold[1] - hold[0]) + two * (hold[2] - hold[0])
                        # a recomputation, and the unit waiting for the rest of the time of the stages
                        busy, slow = work["one after the other", mode], work[f"one every {C.STAGE_PERIOD} cycles", mode]
                        length = busy["cycles"] / busy["count"]
                        wait = (slow["energy_each_nJ"] - busy["energy_each_nJ"]) / (C.STAGE_PERIOD - length)
                        repeat = again * busy["energy_each_nJ"] + (blocks * C.STAGE_PERIOD - again * length) * wait
                        total = check + buffer + repeat
                        row.update({f"check_nJ{tag}": f"{check:.3f}", f"buffers_nJ{tag}": f"{buffer:.3f}",
                                    f"recomputation_nJ{tag}": f"{repeat:.3f}", f"protection_nJ{tag}": f"{total:.3f}",
                                    f"share_of_array{tag}": f"{total / array_nj:.4f}",
                                    f"reduction_nJ{tag}": f"{blocks * reduction[mode]:.3f}",
                                    f"digital_transform_nJ{tag}": f"{digital[mode]:.2f}"})
                    row.update({"array_nJ": array_nj, "twiddle_products": int(r["twiddle_products"]),
                                "twiddles_nJ": f"{int(r['twiddle_products']) * product_nj:.3f}"})
                    rows.append(row)
    return rows


def cadence_rows(implementation, energy, decided):
    """The longest verdict and the read of a transform against the time between two transforms of an array.

    The longest verdict is that of an output whose decision does not wait for the one before it. A
    rejected sub-transform of a stage is computed again: its inputs are read from their buffer, one
    word a cycle, while the unit takes two, and the result takes the place of the outputs.
    """
    slow = {r["design"]: float(r["clock_needed_slow_corner_ns"]) for r in read_csv(f"{C.E26_1_RUN}/implementation.csv")}
    slow.update({r["design"]: r["clock_needed_slow_corner_ns"] for r in implementation})
    longest = {}
    for r in read_csv(f"{C.E26_RUN}/rtl.csv"):
        if r["design"] in ("checker3", "checker4") and r["test"] == "decision":        # one cycle more in the stream
            longest[r["design"]] = max(longest.get(r["design"], 0), int(r["latency_max"]) + 1)
    for r in decided:
        if r["simulation"] == "rtl, alone":
            again = next(e for e in energy if e["design"] == "recomputation, 16 points")
            rejected = r["cycles_to_rejection_max"] + P // 2 + again["cycles"] // again["count"]
            longest[r["design"]] = max(longest.get(r["design"], 0), r["cycles_to_verdict_max"], rejected)
    times = {r["case"]: float(r["time_per_transform_ns"]) for r in read_csv(f"{C.E10_1_RUN}/per_transform.csv")}
    rows = []
    for name, case in C.ARRAYS.items():
        stage = case == C.STAGE_CASE
        n, period = (P, times[case] / P) if stage else (C.N, times[case])
        for design in ([d for d in longest if "16 points" in d] if stage else ["checker3", "checker4"]):
            for corner, clock in (("typical", float(C.CLOCK_NS)), ("slow", max(float(C.CLOCK_NS), slow[design]))):
                verdict = (1 + n + longest[design]) * clock              # the begin, the outputs, then the decision
                rows.append({"array": name, "between_two_outputs_ns": f"{period:.1f}", "design": design, "corner": corner,
                             "clock_ns": f"{clock:.4f}", "outputs_ns": f"{n * clock:.0f}",
                             "cycles_after_the_outputs": longest[design],
                             "longest_verdict_ns": f"{verdict:.0f}", "verdict_in_time": verdict <= period,
                             "read_out_ns": f"{verdict + n * clock:.0f}",
                             "buffers_needed": int(np.ceil((verdict + n * clock) / period))})
    return rows


# ------------------------------------------------------------------
def kept(path):
    """What an interrupted run has finished of a design: its row, its decisions, its windows."""
    return json.loads(path.read_text()) if path.exists() else {"implementation": None, "decisions": None, "windows": []}


def keep(path, done):
    path.with_suffix(".tmp").write_text(json.dumps(done, default=lambda v: v.item()))
    path.with_suffix(".tmp").rename(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for key, v in C.SMOKE.items():
            setattr(C, key, v)
    run_dir, stamp = runs.new_run("E26.2", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E26.2", stamp)
    log.info(f"E26.2 run {stamp}{' resumed' if a.resume else ''}: the check of the stages of E29, two buffers, the subtraction "
             "of two passes, small inputs")
    for d in (BUILD, f"{SYN}/out"):
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    for d in ("rtl", "partial"):
        (run_dir / d).mkdir(exist_ok=True)
    H.mapping_library()
    rules = Rules()
    tables = {"rtl/E26.2/tab_inv16.hex": rules.dec.C[1], "rtl/E26.2/tab_g16.hex": rules.dec.C[2],
              "rtl/E26.2/tab_tw16.hex": [pow(ROOT16, k, Q) for k in range(P // 2)]}
    same = all([int(v, 16) for v in (ROOT / f).read_text().split()] == [int(v) for v in want] for f, want in tables.items())
    log.info(f"R0 the tables of w^(-i), w^(-2i) and w^t, w = {ROOT16}: {same}")
    e, name = decision_errors(rules, log)
    implementation, energy, decided = [], [], []
    for design, (top, src, netlist, _, _) in DESIGNS.items():
        key = key_of(design)
        path, area = run_dir / "partial" / f"{key}.json", ""
        done = kept(path)
        if done["implementation"] is None:
            if src:
                netlist, area = F.synthesize(key, top, src)
            typ, slow = F.timing(key, top, netlist, sdf=True), F.timing(key, top, netlist, lib=F.SLOW_LIB, tag="_slow")
            clk_mw = typ["clock_pin_net_pF"] * 1e-12 * C.VDD ** 2 / (C.CLOCK_NS * 1e-9) * 1e3
            done["implementation"] = {"design": design, "netlist": netlist, "cell_area_um2": area,
                                      "setup_slack_ns": typ["setup"], "hold_slack_ns": typ["hold"],
                                      "max_transition_violations": typ["slew"], "max_capacitance_violations": typ["cap"],
                                      "clock_pin_net_mW": round(clk_mw, 6), "setup_slack_slow_corner_ns": slow["setup"],
                                      "clock_needed_slow_corner_ns": round(C.CLOCK_NS - slow["setup"], 4),
                                      "max_transition_violations_slow_corner": slow["slew"],
                                      "max_capacitance_violations_slow_corner": slow["cap"]}
            done["clock_mW"] = clk_mw
            log.info(f"implementation {done['implementation']}")
            keep(path, done)
        netlist = done["implementation"]["netlist"]
        if done["decisions"] is None:
            done["decisions"] = decisions(run_dir, design, netlist, rules, e, name, log) if design in REFS else []
            keep(path, done)
        rows = checker_windows(run_dir, design, rules) if design in REFS else other_windows(run_dir, design, rules)
        for k, w in enumerate(rows):
            if k < len(done["windows"]):
                continue
            wrong, both = "", []
            if src and design not in REFS:                         # the RTL of the new blocks on the same window
                text, _, _ = simulate(run_dir, design, netlist, str(k), w["args"], w["defs"], "rtl", False)
                wrong = w["check"](text)
            for mode in C.EDGE_DELAY_NS:
                text, cycles, pw = simulate(run_dir, design, netlist, str(k), w["args"], w["defs"], mode)
                r = H.energy_row(design, mode, w["window"], w["count"], cycles, pw, done["clock_mW"])
                both.append({"design": design, "simulation": mode, "window": w["window"], "period_cycles": w["period"],
                             "count": w["count"], "cycles": cycles,
                             **{k_: r[k_] for k_ in ("power_mW", "sequential_mW", "combinational_mW", "clock_mW",
                                                     "clock_pin_net_mW", "energy_nJ")},
                             "energy_each_nJ": round(r["energy_nJ"] / w["count"], 5), "mismatches": w["check"](text),
                             "mismatches_rtl": wrong})
                log.info(f"energy {both[-1]}")
            done["windows"].append(both)
            keep(path, done)
        done = kept(path)
        implementation.append(done["implementation"])
        decided += done["decisions"]
        energy += [row for both in done["windows"] for row in both]
    system, cadence = system_rows(energy), cadence_rows(implementation, energy, decided)
    for table, rows in (("implementation", implementation), ("decisions", decided), ("energy", energy), ("system", system),
                        ("cadence", cadence)):
        runs.save_csv(run_dir / f"{table}.csv", rows)
    for r in system + cadence:
        log.info(f"{'system' if 'device' in r else 'cadence'} {r}")
    gates = {"G1_verdicts_equal_the_decisions": all(r["mismatches"] == 0 for r in decided),
             "G2_outputs_equal_the_model": all(r["mismatches"] == 0 and r["mismatches_rtl"] in ("", 0) for r in energy),
             "G3_timing_met_at_the_typical_corner": all(r["setup_slack_ns"] > 0 and r["hold_slack_ns"] >= 0
                                                        and r["max_transition_violations"] == 0
                                                        and r["max_capacitance_violations"] == 0 for r in implementation),
             "G4_verdict_before_the_next_sub_transform": all(r["verdict_in_time"] for r in cadence if r["corner"] == "typical"
                                                             and r["array"] == "stage of 16 points"
                                                             and r["design"] != "checker4, 16 points"),
             "R0_tables": same}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E26_2_config.py", "E26_2_staged_check.py")]
    files += [HERE.parent / d / f for d, f in (("E26", "E26_config.py"), ("E26", "E26_hardware.py"),
                                               ("E26.1", "E26_1_config.py"), ("E26.1", "E26_1_cell_delays.py"),
                                               ("E25", "E25_measured_devices.py"),
                                               ("E28", "E28_input_laws.py"), ("E29", "E29_config.py"))]
    files += sorted((ROOT / "src" / "pcm_ntt").glob("*.py"))
    sources = {f for _, src, net, tb, _ in DESIGNS.values() for f in (src or [net]) + tb}
    sources |= set(tables) | {F.SDF_TOP, H.CONSTR}
    files += [ROOT / f for f in sorted(sources)]
    files += [ROOT / f for f in (f"{C.E10_1_RUN}/per_transform.csv", f"{C.E26_1_RUN}/energy.csv",
                                 f"{C.E26_1_RUN}/implementation.csv",
                                 f"{C.E26_RUN}/rtl.csv", f"{C.E29_RUN}/system.csv", f"{C.E5_1_RUN}/units.csv")]
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    shutil.rmtree(run_dir / "partial")
    log.info("done")


if __name__ == "__main__":
    main()
