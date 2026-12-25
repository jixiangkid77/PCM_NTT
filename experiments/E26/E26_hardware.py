"""E26: the check in one pass beside the array, and a digital transform under the same flow.

The checker of E21.1 reads the outputs three times, one reference after the other,
and takes 3885 cycles; the array delivers a transform every 781. Here the syndromes
are accumulated side by side in one pass over the outputs, with three references and
the rule of E21.1 (rtl/E26/checker_stream.v), and with four references and rule 5 of
E27, which also corrects two errors whose values lie in the alphabet
(rtl/E26/checker_stream4.v). A digital radix-2 transform with one butterfly and its
storage (rtl/E26/ntt_radix2.v) is built with the same units, library, clock and power
flow, so that the energy of a check can be set against a whole transform. Every design
is built with clock gates and without (NO_GATING: every gate passes the clock and the
registers keep their enables).

Usage:  python experiments/E26/E26_hardware.py [--smoke]
Needs Icarus Verilog, yosys, OpenSTA and the library files named in synth/README.md.
"""
import argparse
import csv
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E26_config as C  # noqa: E402
from pcm_ntt import runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.checker import CLEAN, CORRECTED, OUTCOME, REJECTED, VERDICT, Checker  # noqa: E402
from pcm_ntt.decoders import Decoders, outcomes  # noqa: E402
from pcm_ntt.traces import TraceModel, matches_crossbar  # noqa: E402
from pcm_ntt.transform import ntt_matrix  # noqa: E402

ROOT = runs.ROOT
SIZE = ["-DQ_MODULUS=7681", "-DQ_WIDTH=13", "-DN_POINTS=256", "-DN_WIDTH=8"]
UNITS = ["rtl/E5.1/modadd.v", "rtl/E5.1/modmul_barrett.v"]
BASE = ["rtl/E26/clock_gate.v", "rtl/E26/horner_step.v"]
CHECKERS = {
    "checker3": {"top": "checker_top", "src": BASE + ["rtl/E26/checker_stream.v", UNITS[1]], "refs": 3,
                 "stream": "tb/E26/tb_stream.v", "decide": "tb/E26/tb_decide.v", "rule": "rule all of E21.1"},
    "checker4": {"top": "checker4_top", "src": BASE + ["rtl/E26/checker_stream4.v", UNITS[1]], "refs": 4,
                 "stream": "tb/E26/tb_stream4.v", "decide": "tb/E26/tb_decide4.v", "rule": "rule 5 of E27"},
}
NTT = ["rtl/E26/clock_gate.v", "rtl/E26/modsub.v", *UNITS, "rtl/E26/ntt_radix2.v"]
NTT_TB = "tb/E26/tb_ntt.v"
TABLES = ["rtl/E5.1/tab_inv.hex", "rtl/E5.1/tab_g.hex", "rtl/E26/tab_tw.hex"]
SOURCES = sorted(set(sum((c["src"] + [c["stream"], c["decide"]] for c in CHECKERS.values()), []) + NTT
                     + [NTT_TB] + TABLES))
LIB = "synth/sky130_fd_sc_hd__tt_025C_1v80.lib"
SLOW_LIB = "synth/sky130_fd_sc_hd__ss_100C_1v60.lib"           # slow corner, for setup only
MAPLIB = "build/E26/sky130_fd_sc_hd__tt_025C_1v80_mapping.lib"   # written by mapping_library()
CONSTR = "synth/E26/abc_constraints.txt"
CELLS = ["synth/cells/primitives.v", "synth/cells/sky130_fd_sc_hd.v"]
GATE_SIM = ["-DFUNCTIONAL", "-DUNIT_DELAY=#1"]   # outputs of registers one unit after the edge
BUILDS = {"gated": "-DGATE_CELL", "ungated": "-DNO_GATING"}
SYN = "synth/E26"


def sh(cmd, out=None):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"{' '.join(cmd[:3])} ...\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}")
    text = "".join(line for line in p.stdout.splitlines(True) if not line.startswith("VCD info:"))
    if out:
        Path(out).write_text(text, encoding="utf-8")
    return text


def write_hex(path, values, width):
    Path(path).write_text("".join(f"{int(v):0{width}x}\n" for v in values), encoding="ascii")


def scratch():
    d = ROOT / "build" / "E26"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------ decisions
class Rules:
    """The decision of each checker, from its syndromes: verdict, coordinates (2 by B), values."""

    def __init__(self):
        self.chk = Checker(C.N, C.Q, C.OMEGA)
        self.dec = Decoders(C.N, C.Q, C.OMEGA)
        self.inA = np.zeros(C.Q, dtype=bool)
        self.inA[alphabet(C.CELL_BITS, C.DAC_BITS, C.Q)] = True

    def syndromes(self, e, refs):
        return self.dec.syndromes(e, refs)

    def decide(self, S, refs):
        if refs == 3:
            v, i, val = self.chk.decide(S[:3], "all")
            return v, np.stack([i, np.full_like(i, -1)]), np.stack([val, np.zeros_like(val)])
        return self.dec.decide(S[:4], "peterson", None, self.inA)


# ------------------------------------------------------------------ vectors
def transforms(rules, log):
    """Four syndromes and the weight of every transform; errors and inputs of a sample of them."""
    model = TraceModel(ntt_matrix(C.N, C.Q, C.OMEGA), C.Q, C.CELL_BITS, C.DAC_BITS)
    x = np.random.default_rng([C.INPUT_SEED, 999]).integers(0, C.Q, (C.N, 16))
    same = all(matches_crossbar(model, C.FIRST_SEED, float(t), x) for t in C.TAUS)
    log.info(f"R0 batch equals the converter-level model at every time: {same}")
    assert same
    pick = np.random.default_rng(C.DRIFT_SEED)
    per = len(C.TAUS) * C.INSTANCES
    rec = {"s": [], "weight": []}
    keep = {"e": [], "x": []}
    for k in range(C.INSTANCES):
        nu = model.instance(C.FIRST_SEED + k)
        for j, tau in enumerate(C.TAUS):
            xb = np.random.default_rng([C.INPUT_SEED, k, j]).integers(0, C.Q, (C.N, C.BATCH))
            e = model.output_error(model.run(model.residuals(nu, float(tau)), xb), C.BATCH)
            w = np.count_nonzero(e, axis=0)
            rec["s"].append(rules.syndromes(e, 4))
            rec["weight"].append(w)
            for good, n in ((w > 0, C.DRIFT_OUTPUTS), (w == 0, C.DRIFT_CORRECT)):
                idx = np.nonzero(good)[0]
                idx = pick.choice(idx, min(len(idx), -(-n // per) + 2), replace=False)
                keep["e"].append(e[:, idx])
                keep["x"].append(xb[:, idx])
    rec = {"s": np.concatenate(rec["s"], axis=1), "weight": np.concatenate(rec["weight"])}
    e, xs = np.concatenate(keep["e"], axis=1), np.concatenate(keep["x"], axis=1)
    w = np.count_nonzero(e, axis=0)
    take = np.concatenate([pick.choice(np.nonzero(w > 0)[0], C.DRIFT_OUTPUTS, replace=False),
                           pick.choice(np.nonzero(w == 0)[0], C.DRIFT_CORRECT, replace=False)])
    log.info(f"transforms: {rec['s'].shape[1]}, wrong: {int((rec['weight'] > 0).sum())}")
    return rec, e[:, take], xs[:, take]


def partial_errors(rules, rng, n, power):
    """Three wrong coefficients with s0 = 0 and s_power = 0, the third syndrome nonzero."""
    q, out = C.Q, []
    while len(out) < n:
        i = rng.choice(C.N, 3, replace=False)
        z = rules.dec.C[power][i]
        if len(set(z.tolist())) < 3:                # z^2 repeats after N/2 coordinates
            continue
        lam = int(rng.integers(1, q))
        e = np.zeros(C.N, dtype=np.int64)
        e[i] = [lam * int(z[1] - z[2]) % q, lam * int(z[2] - z[0]) % q, lam * int(z[0] - z[1]) % q]
        out.append(e)
    return np.array(out).T


def errors_at(rng, n, count, values):
    """n errors of `count` wrong coefficients at random coordinates, values drawn by `values`."""
    e = np.zeros((C.N, n), dtype=np.int64)
    for c in range(n):
        e[rng.choice(C.N, count, replace=False), c] = values(count)
    return e


def decision_vectors(rec, rules, refs):
    """Syndromes (refs by B) for the decision, and the name of the set of each."""
    rng = np.random.default_rng([C.VEC_SEED, refs])
    q, A = C.Q, alphabet(C.CELL_BITS, C.DAC_BITS, C.Q)
    S, src = [], []

    def add(name, s):
        S.append(np.asarray(s, dtype=np.int64)[:refs])
        src.extend([name] * S[-1].shape[1])

    verdict = rules.decide(rec["s"], refs)[0]
    for name, lo, hi in C.WEIGHT_CLASSES:
        for v in (CLEAN, CORRECTED, REJECTED):
            k = np.nonzero((rec["weight"] >= lo) & (rec["weight"] <= hi) & (verdict == v))[0]
            if len(k):
                add(f"transforms, {name} wrong, {VERDICT[v]}",
                    rec["s"][:, rng.choice(k, min(len(k), C.VEC_PER_CLASS), replace=False)])
    k = np.nonzero((rec["weight"] > 0) & (rec["s"][0] == 0))[0]
    add("transforms, wrong with s0 = 0", rec["s"][:, rng.choice(k, min(len(k), C.VEC_ZERO_S0), replace=False)])
    e = np.zeros((C.N, C.VEC_SINGLE), dtype=np.int64)
    e[np.arange(C.VEC_SINGLE) % C.N, np.arange(C.VEC_SINGLE)] = rng.choice(A, C.VEC_SINGLE)
    add("one wrong coefficient", rules.syndromes(e, 4))
    add("s0 = s1 = 0, s2 nonzero", rules.syndromes(partial_errors(rules, rng, C.VEC_PARTIAL, 1), 4))
    add("s0 = s2 = 0, s1 nonzero", rules.syndromes(partial_errors(rules, rng, C.VEC_PARTIAL, 2), 4))
    if refs == 4:
        e = errors_at(rng, C.VEC_PAIRS, 2, lambda n: rng.choice(A, n))
        add("two wrong coefficients, values in A", rules.syndromes(e, 4))
        e = errors_at(rng, C.VEC_PAIRS, 2, lambda n: rng.choice(A, n))
        for c in range(e.shape[1]):
            nz = np.nonzero(e[:, c])[0]
            e[nz[1], c] = (q - e[nz[0], c]) % q
        add("two wrong coefficients that cancel in s0", rules.syndromes(e, 4))
        add("two wrong coefficients of any value",
            rules.syndromes(errors_at(rng, C.VEC_PAIRS, 2, lambda n: rng.integers(1, q, n)), 4))
        add("three wrong coefficients, values in A",
            rules.syndromes(errors_at(rng, C.VEC_PAIRS, 3, lambda n: rng.choice(A, n)), 4))
    # branches that the transforms reach seldom: the ratio t = s1 / s0 of one error is no
    # coordinate; one error in s0 .. s2 but not in s3; only s3 nonzero; a double root
    z = set(rules.dec.z.tolist())
    t_ = rng.choice(np.array([v for v in range(1, q) if v not in z]), C.VEC_CORNER)
    s0 = rng.integers(1, q, C.VEC_CORNER)
    add("s0 s2 = s1^2, t no coordinate", np.stack([s0 * pow_mod(t_, r, q) % q for r in range(4)]))
    if refs == 4:
        i = rng.integers(0, C.N, C.VEC_CORNER)
        s = np.stack([s0 * pow_mod(rules.dec.z[i], r, q) % q for r in range(4)])
        s[3] = (s[3] + rng.integers(1, q, C.VEC_CORNER)) % q
        add("one error in s0 to s2, not in s3", s)
        s = np.zeros((4, C.VEC_CORNER), dtype=np.int64)
        s[3] = rng.integers(1, q, C.VEC_CORNER)
        add("s0 = s1 = s2 = 0, s3 nonzero", s)
        zi = rules.dec.z[rng.integers(0, C.N, C.VEC_CORNER)]
        s = np.zeros((4, C.VEC_CORNER), dtype=np.int64)
        s[0], s[1] = rng.integers(1, q, C.VEC_CORNER), rng.integers(0, q, C.VEC_CORNER)
        for r in (2, 3):                            # x^2 - 2 z x + z^2: s_r = 2 z s_(r-1) - z^2 s_(r-2)
            s[r] = (2 * zi * s[r - 1] - zi * zi % q * s[r - 2]) % q
        add("a double root", s)
    add("uniform syndromes", rng.integers(0, q, (4, C.VEC_RANDOM)))
    return np.concatenate(S, axis=1), src


def pow_mod(v, e, q):
    """v^e mod q for an array v."""
    out = np.ones_like(np.asarray(v, dtype=np.int64))
    for _ in range(e):
        out = out * v % q
    return out


def solve_mod(M, b, q):
    """x with M x = b mod q, M square and invertible (Gauss-Jordan)."""
    n = M.shape[0]
    A = np.concatenate([M % q, b % q], axis=1).astype(object)
    for c in range(n):
        p = next(r for r in range(c, n) if A[r, c] % q)
        A[[c, p]] = A[[p, c]]
        A[c] = A[c] * pow(int(A[c, c]), q - 2, q) % q
        for r in range(n):
            if r != c and A[r, c]:
                A[r] = (A[r] - A[r, c] * A[c]) % q
    return np.array(A[:, n:], dtype=np.int64)


def outputs_with(rules, S, refs, rng):
    """Complete outputs y = W x + e whose error, on coordinates 0 .. refs-1, has the syndromes S."""
    q = C.Q
    V = np.array([[pow(int(rules.dec.z[j]), r, q) for j in range(refs)] for r in range(refs)], dtype=np.int64)
    e = np.zeros((C.N, S.shape[1]), dtype=np.int64)
    e[:refs] = solve_mod(V, S % q, q)
    assert (rules.syndromes(e, refs) == S % q).all()
    x = rng.integers(0, q, e.shape)
    return (ntt_matrix(C.N, q, C.OMEGA) @ x + e) % q, x


def save_outputs(d, name, y, x, refs):
    write_hex(d / f"{name}_y.hex", y.T.ravel(), 4)
    write_hex(d / f"{name}_x.hex", x[:refs].T.ravel(), 4)
    return [f"+Y={runs.rel(d)}/{name}_y.hex", f"+X={runs.rel(d)}/{name}_x.hex"]


# ------------------------------------------------------------------ simulations
def compile_sim(name, top_tb, sources, defs):
    vvp = runs.rel(scratch() / f"{name}.vvp")
    sh(["iverilog", "-g2012", *SIZE, *defs, "-s", top_tb, "-o", vvp, *sources])
    return vvp


def parse(txt, tag, refs, stream):
    """Lines of a testbench as arrays: verdict, coordinates (2 by B), values, cycles."""
    assert not any(ln.startswith("X") for ln in txt.splitlines()), "more than one verdict"
    rows = np.array([[int(t) for t in ln.split()[1:]] for ln in txt.splitlines() if ln.startswith(tag + " ")])
    if stream:
        assert (rows[:, 0] == np.arange(len(rows))).all()
        rows = rows[:, 1:]
    if refs == 3:              # verdict, coordinate, value, cycles
        where = np.stack([rows[:, 1], np.full(len(rows), -1)])
        value = np.stack([rows[:, 2], np.zeros(len(rows), dtype=np.int64)])
        return rows[:, 0], where, value, rows[:, 3]
    # verdict, errors corrected, coordinate, value, second coordinate, second value, cycles
    where = np.stack([rows[:, 2], np.where(rows[:, 1] == 2, rows[:, 4], -1)])
    return rows[:, 0], where, np.stack([rows[:, 3], rows[:, 5]]), rows[:, 6]


def mismatches(got, want):
    v, w, val = got[:3]
    bad = v != want[0]
    c = want[0] == CORRECTED
    bad |= c & ((w[0] != want[1][0]) | (val[0] != want[2][0]) | (w[1] != want[1][1]))
    two = c & (want[1][1] >= 0)
    bad |= two & (val[1] != want[2][1])
    return bad


def rows_of(design, build, model, test, cadence, src, got, want, total="", waited=""):
    bad = mismatches(got, want)
    out = []
    for name in dict.fromkeys(src):
        m = np.array([s == name for s in src])
        out.append({"design": design, "build": build, "model": model, "test": test, "cadence": cadence,
                    "vectors": name, "count": int(m.sum()),
                    **{v: int((got[0][m] == j).sum()) for j, v in enumerate(VERDICT)},
                    "two_corrected": int(((got[0][m] == CORRECTED) & (got[1][1][m] >= 0)).sum()),
                    "mismatches": int(bad[m].sum()), "latency_min": int(got[3][m].min()),
                    "latency_max": int(got[3][m].max()), "cycles": total, "cycles_waited": waited})
    return out


def stream_totals(txt):
    return tuple(int(t) for t in re.search(r"^T (\d+) (\d+)", txt, re.M).groups())


def spread(lo, hi, n):
    """n indices spread evenly over lo .. hi - 1 (all of them if there are fewer)."""
    return np.unique(np.linspace(lo, hi - 1, min(n, hi - lo)).round().astype(int))


def simulate(run_dir, rec, drift_e, drift_x, rules, log, netlists=None):
    """RTL (netlists None) or the netlists: verdicts, latencies and transforms."""
    d = run_dir / "rtl"
    d.mkdir(exist_ok=True)
    model = "RTL" if netlists is None else "netlist"
    rows, truth = [], []
    yd = (ntt_matrix(C.N, C.Q, C.OMEGA) @ drift_x + drift_e) % C.Q
    dsrc = ["crossbar model, wrong"] * C.DRIFT_OUTPUTS + ["crossbar model, right"] * C.DRIFT_CORRECT
    if netlists is not None:
        # a netlist simulates a few hundred cycles a second, so the netlists take vectors spread
        # evenly over each set and over the wrong and the right outputs of the crossbar model
        dkeep = np.r_[spread(0, C.DRIFT_OUTPUTS, C.NET_DRIFT_WRONG),
                      spread(C.DRIFT_OUTPUTS, C.DRIFT_OUTPUTS + C.DRIFT_CORRECT, C.NET_DRIFT_RIGHT)]
        drift_e, yd, drift_x = drift_e[:, dkeep], yd[:, dkeep], drift_x[:, dkeep]
        dsrc = [dsrc[i] for i in dkeep]
    jobs = []
    for design, c in CHECKERS.items():
        refs = c["refs"]
        S, src = decision_vectors(rec, rules, refs)
        want = rules.decide(S, refs)
        dwant = rules.decide(rules.syndromes(drift_e, refs), refs)
        y, x = outputs_with(rules, S, refs, np.random.default_rng([C.VEC_SEED + 1, refs]))
        if netlists is None:
            write_hex(d / f"{design}_syndromes.hex", sum(S[r] << (13 * (refs - 1 - r)) for r in range(refs)),
                      -(-13 * refs // 4))
            name = design
        else:
            keep = []
            for s in dict.fromkeys(src):
                k = [i for i, n in enumerate(src) if n == s]
                keep += [k[j] for j in spread(0, len(k), C.NET_PER_SET)]
            S, src, y, x = S[:, keep], [src[i] for i in keep], y[:, keep], x[:, keep]
            want = rules.decide(S, refs)
            name = f"{design}_netlist"
        save_outputs(d, f"{name}_vectors", y, x, refs)
        save_outputs(d, f"{name}_drift", yd, drift_x, refs)
        (d / f"{name}_sets.txt").write_text("".join(f"{s}\n" for s in src), encoding="ascii")
        log.info(f"{design}, {model}: vectors {S.shape[1]}; crossbar outputs {drift_e.shape[1]}")
        vec = [f"+Y={runs.rel(d)}/{name}_vectors_y.hex", f"+X={runs.rel(d)}/{name}_vectors_x.hex"]
        drift = [f"+Y={runs.rel(d)}/{name}_drift_y.hex", f"+X={runs.rel(d)}/{name}_drift_x.hex"]
        for build, flag in BUILDS.items():
            jobs.append((design, build, flag, c, S, src, want, dwant, vec, drift))

    def one_build(job):
        """Every simulation of one checker in one build; the builds run side by side."""
        design, build, flag, c, S, src, want, dwant, vec, drift = job
        refs, tb, out, tr = c["refs"], Path(c["stream"]).stem, [], []
        tag = f"{design}_{model.lower()}_{build}"
        if netlists is None:
            src_sim, defs = c["src"] + [c["stream"]], ([] if build == "gated" else [flag])
            vvp = compile_sim(f"decide_{design}_{build}", Path(c["decide"]).stem, c["src"] + [c["decide"]],
                              defs + [f"-DCASES={S.shape[1]}"])
            txt = sh(["vvp", "-n", vvp, f"+VEC={runs.rel(d)}/{design}_syndromes.hex"],
                     d / f"decide_{design}_{build}.txt")
            got = parse(txt, "V", refs, False)
            assert len(got[0]) == S.shape[1]
            out += rows_of(design, build, model, "decision", "", src, got, want)
        else:
            src_sim, defs = [*CELLS, f"{netlists[(design, build)]}.v", c["stream"]], GATE_SIM
        vvp = compile_sim(f"stream_{tag}", tb, src_sim, defs + [f"-DCASES={S.shape[1]}"])
        p, gap = C.FAST
        txt = sh(["vvp", "-n", vvp, *vec, f"+P={p}", f"+GAP={gap}"], d / f"stream_vectors_{tag}.txt")
        out += rows_of(design, build, model, "stream", "fast", src, parse(txt, "C", refs, True), want,
                       *stream_totals(txt))
        vvp = compile_sim(f"drift_{tag}", tb, src_sim, defs + [f"-DCASES={len(dsrc)}"])
        for cadence, (p, gap) in (("slow", C.SLOW), ("fast", C.FAST)):
            txt = sh(["vvp", "-n", vvp, *drift, f"+P={p}", f"+GAP={gap}"], d / f"stream_drift_{tag}_{cadence}.txt")
            got = parse(txt, "C", refs, True)
            out += rows_of(design, build, model, "stream", cadence, dsrc, got, dwant, *stream_totals(txt))
            o = outcomes(drift_e, got[0], got[1], got[2], C.Q)
            tr.append({"design": design, "build": build, "model": model, "cadence": cadence,
                       **{k: int((o == j).sum()) for j, k in enumerate(OUTCOME)}})
        return out, tr

    with ThreadPoolExecutor(2) as ex:
        for out, tr in ex.map(one_build, jobs):
            rows += out
            truth += tr
    # the digital transform
    if netlists is None:
        xn = np.random.default_rng(C.NTT_SEED).integers(0, C.Q, (C.N, C.NTT_CASES))
        xn[:, 0] = 0
        xn[0, 0] = 1                                   # a unit vector: every output 1
        xn[:, 1] = C.Q - 1                             # every input q - 1
        write_hex(d / "ntt_x.hex", xn.T.ravel(), 4)
        np.save(scratch() / "ntt_x.npy", xn)
    xn = np.load(scratch() / "ntt_x.npy")
    yn = ntt_matrix(C.N, C.Q, C.OMEGA) @ xn % C.Q
    for build, flag in BUILDS.items():
        if netlists is None:
            src_sim, defs = [*NTT, NTT_TB], ([] if build == "gated" else [flag])
        else:
            src_sim, defs = [*CELLS, f"{netlists[('ntt', build)]}.v", NTT_TB], GATE_SIM
        tag = f"ntt_{model.lower()}_{build}"
        vvp = compile_sim(tag, "tb_ntt", src_sim, defs + [f"-DCASES={xn.shape[1]}"])
        txt = sh(["vvp", "-n", vvp, f"+X={runs.rel(d)}/ntt_x.hex"], d / f"{tag}.txt")
        ys = np.array([[int(t) for t in ln.split()[2:]] for ln in txt.splitlines() if ln.startswith("Y ")]).T
        cyc = [int(ln.split()[2]) for ln in txt.splitlines() if ln.startswith("T ")]
        assert ys.shape == yn.shape
        rows.append({"design": "ntt", "build": build, "model": model, "test": "transform", "cadence": "",
                     "vectors": "inputs", "count": xn.shape[1], "mismatches": int((ys != yn).any(axis=0).sum()),
                     "latency_min": min(cyc), "latency_max": max(cyc), "cycles": "", "cycles_waited": ""})
    for r in rows + truth:
        log.info(f"{model.lower()} {r}")
    return rows, truth


# ------------------------------------------------------------------ implementation
def mapping_library():
    """The library without its power-intent cells (lpflow), probe cells and clock cells.

    The first are isolation, level-shift, keep-alive and probe cells, which the mapper
    otherwise takes as ordinary logic (E21.1); the clock buffers and inverters (clk*) belong
    on clock nets, not in the data paths. The clock gates are instantiated from the whole
    library. The other cells are copied unchanged.
    """
    src = (ROOT / LIB).read_text()
    cells = list(re.finditer(r'\n\s*cell\s*\(\s*"?([A-Za-z0-9_]+)"?\s*\)\s*\{', src))
    keep, dropped = [src[:cells[0].start()]], []
    for k, m in enumerate(cells):
        end = cells[k + 1].start() if k + 1 < len(cells) else src.rfind("}")
        if "lpflow" in m.group(1) or "probe" in m.group(1) or m.group(1).startswith("sky130_fd_sc_hd__clk"):
            dropped.append(m.group(1))
        else:
            keep.append(src[m.start():end])
    (ROOT / MAPLIB).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / MAPLIB).write_text("".join(keep) + "\n}\n")
    return len(cells), dropped


YS = """read_liberty -lib {lib}
read_verilog -sv {defs} {src}
hierarchy -check -top {top}
synth -top {top} -flatten
dfflibmap -liberty {maplib}
abc -D {delay} -constr {constr} -liberty {maplib}
clean
tee -o {out}_stat.txt stat -liberty {lib}
write_verilog -noattr {out}.v
"""
STA = """read_liberty {lib}
read_verilog {out}.v
link_design {top}
create_clock -name clk -period {period} [get_ports clk]
"""


def synthesize(name, top, src, flag):
    out = f"{SYN}/out/{name}"
    script = f"{SYN}/{name}.ys"
    # with a delay target and the drive and load of the ports, abc buffers and sizes the cells
    (ROOT / CONSTR).write_text(f"set_driving_cell {C.ABC_DRIVE}\nset_load {C.ABC_LOAD}\n", encoding="ascii")
    (ROOT / script).write_text(YS.format(lib=LIB, maplib=MAPLIB, out=out, src=" ".join(src), top=top,
                                         defs=" ".join(SIZE + [flag]), delay=int(C.CLOCK_NS * 1000),
                                         constr=CONSTR), encoding="ascii")
    sh(["yosys", "-q", "-s", script])
    net = (ROOT / f"{out}.v").read_text().split("\n", 1)
    (ROOT / f"{out}.v").write_text(net[1].lstrip("\n") if net[0].startswith("/*") else "\n".join(net))
    stat = (ROOT / f"{out}_stat.txt").read_text()
    count = lambda pat: sum(int(n) for n in re.findall(rf"sky130_fd_sc_hd__(?:{pat})\w*\s+(\d+)", stat))
    return out, {"area_um2": float(re.findall(r"Chip area for .*?: ([\d.]+)", stat)[-1]),
                 "cells": int(re.findall(r"Number of cells:\s+(\d+)", stat)[-1]),
                 "flip_flops": count("dfx|edfx|dfr|dfs"), "clock_gates": count("dlclkp"),
                 "power_intent_cells": count("lpflow")}


def timing(name, top, out, io=False, lib=LIB, tag=""):
    """Worst setup and hold slack and the longest path; with io also the inputs (the reset
    among them) and the outputs at the clock edge, the transition and load limits of the
    library, and the capacitance on the clock net from the input pin."""
    head = STA.format(lib=lib, out=out, top=top, period=C.CLOCK_NS)
    tail = ""
    if io:
        ins = "[delete_from_list [all_inputs] [get_ports clk]]"
        head += (f"set_input_delay 0 -clock clk {ins}\nset_output_delay 0 -clock clk [all_outputs]\n"
                 f"set_driving_cell -lib_cell {C.ABC_DRIVE} {ins}\nset_load {C.ABC_LOAD} [all_outputs]\n")
        tail = "report_check_types -max_slew -max_capacitance -violators\nreport_net -digits 5 clk\n"
    script = f"{SYN}/timing{tag}{'_io' if io else ''}_{name}.tcl"
    (ROOT / script).write_text(head + "report_checks -path_delay max -digits 4\n"
                               "report_checks -path_delay min -digits 4\nreport_worst_slack -max -digits 4\n"
                               "report_worst_slack -min -digits 4\n" + tail, encoding="ascii")
    t = sh(["sta", "-no_splash", "-exit", script], ROOT / f"{SYN}/out/timing{tag}{'_io' if io else ''}_{name}.txt")
    found = (float(re.findall(r"worst slack max (-?[\d.]+)", t)[-1]),
             float(re.findall(r"worst slack min (-?[\d.]+)", t)[-1]),
             float(re.findall(r"^\s+(-?[\d.]+)\s+data arrival time", t, re.M)[0]))
    if not io:
        return found
    def violators(head):
        """Pins above a limit: the VIOLATED lines of its section, which ends at the next one."""
        if head not in t:
            return 0
        rest = t.split(head, 1)[1]
        for stop in ("max slew", "max capacitance", "Net clk"):
            if stop != head and stop in rest:
                rest = rest.split(stop, 1)[0]
        return rest.count("VIOLATED")
    slew, cap = violators("max slew"), violators("max capacitance")
    lo, hi = map(float, re.search(r"Total capacitance: ([\d.]+)-([\d.]+)", t).groups())
    return found + (slew, cap, (lo + hi) / 2)


def power(name, top, out, vcd, scope):
    tcl = f"{SYN}/power_{name}.tcl"
    (ROOT / tcl).write_text(STA.format(lib=LIB, out=out, top=top, period=C.CLOCK_NS) +
                            f"read_vcd -scope {scope}/DUT {vcd}\nreport_power -digits 6\n", encoding="ascii")
    p = sh(["sta", "-no_splash", "-exit", tcl], ROOT / f"{SYN}/out/power_{name}.txt")
    grab = lambda g: float(re.search(rf"^{g}\s+\S+\s+\S+\s+\S+\s+(\S+)", p, re.M).group(1))
    return {g.lower(): grab(g) for g in ("Sequential", "Combinational", "Clock", "Total")}


# windows of activity of a checker: kind of output, cadences
KINDS = {"checker3": [("no error", ("slow", "fast")), ("one wrong coefficient", ("slow", "fast")),
                      ("a pair that cancels in s0", ("slow",)), ("a pair that does not cancel", ("slow",)),
                      ("three wrong coefficients, values in A", ("slow",))],
         "checker4": [("no error", ("slow", "fast")), ("one wrong coefficient", ("slow", "fast")),
                      ("a pair that cancels in s0", ("slow",)), ("two wrong coefficients, values in A", ("slow", "fast")),
                      ("two wrong coefficients of any value", ("slow",)),
                      ("three wrong coefficients, values in A", ("slow",))]}


def power_vectors(run_dir, rules):
    """Complete outputs of one kind each, for the activity windows: one transform before the
    window, POWER_TRANSFORMS in it and one after it. A single wrong coefficient lies at
    coordinates spread evenly over 0 .. N-1, since the search for it takes one cycle a
    coordinate; the values are drawn from A, or uniformly, not both in A, for two of other
    values."""
    d, q = run_dir / "rtl", C.Q
    rng = np.random.default_rng(C.POWER_SEED)
    A = alphabet(C.CELL_BITS, C.DAC_BITS, q)
    inA = np.zeros(q, dtype=bool)
    inA[A] = True
    W = ntt_matrix(C.N, q, C.OMEGA)
    T = C.POWER_TRANSFORMS + 2
    # a window holds 8 decisions: back to back those of transforms 0 .. T-3 (each is decided
    # while the next streams in), at the cadence of the array those of 1 .. T-2 (each within
    # its own period); the spread coordinates on 0 .. T-3, repeated from the first on T-2,
    # put each coordinate once into either window
    spread_c = np.linspace(C.N / (2 * T - 4), C.N - C.N / (2 * T - 4), T - 2).round()
    spots = np.r_[spread_c, spread_c[:1], rng.integers(0, C.N, 1)].astype(int)
    out = {}
    names = list(dict.fromkeys(k for kinds in KINDS.values() for k, _ in kinds))
    for n, name in enumerate(names):
        E = np.zeros((C.N, T), dtype=np.int64)
        for c in range(T):
            i = rng.choice(C.N, 3, replace=False)
            a, b, e = rng.choice(A, 3)
            if name == "one wrong coefficient":
                E[spots[c], c] = a
            elif name == "a pair that cancels in s0":
                E[i[:2], c] = [a, q - a]
            elif name == "a pair that does not cancel":
                E[i[:2], c] = [a, b if (a + b) % q else e]
            elif name == "two wrong coefficients, values in A":
                E[i[:2], c] = [a, b]
            elif name == "two wrong coefficients of any value":
                u = rng.integers(1, q, 2)
                while inA[u].all():
                    u = rng.integers(1, q, 2)
                E[i[:2], c] = u
            elif name == "three wrong coefficients, values in A":
                E[i, c] = [a, b, e]
        x = rng.integers(0, q, E.shape)
        out[name] = {refs: (save_outputs(d, f"power_{refs}_{n}", (W @ x + E) % q, x, refs),
                            rules.decide(rules.syndromes(E, refs), refs)[0]) for refs in (3, 4)}
    xn = rng.integers(0, q, (C.N, C.NTT_POWER))
    write_hex(d / "power_ntt_x.hex", xn.T.ravel(), 4)
    return out, [f"+X={runs.rel(d)}/power_ntt_x.hex"]


def energy_row(design, build, label, count, cycles, pw, clk_mw):
    """Energy of a window: the power report plus the clock net from the input pin."""
    e_nj = (pw["total"] + clk_mw / 1e3) * cycles * C.CLOCK_NS     # W x ns = nJ
    return {"design": design, "build": build, "window": label, "transforms": count, "cycles": cycles,
            "power_mW": round(pw["total"] * 1e3, 6), "sequential_mW": round(pw["sequential"] * 1e3, 6),
            "combinational_mW": round(pw["combinational"] * 1e3, 6), "clock_mW": round(pw["clock"] * 1e3, 6),
            "clock_pin_net_mW": round(clk_mw, 6),
            "energy_nJ": round(e_nj, 4), "energy_per_transform_nJ": round(e_nj / count, 4) if count else ""}


def implement(run_dir, rules, log):
    (ROOT / SYN / "out").mkdir(parents=True, exist_ok=True)
    total, dropped = mapping_library()
    log.info(f"mapping library: {total - len(dropped)} of {total} cells; without {', '.join(dropped)}")
    impl, energy, nets = [], [], {}
    kinds, ntt_args = power_vectors(run_dir, rules)
    designs = {k: (c["top"], c["src"]) for k, c in CHECKERS.items()} | {"ntt": ("ntt_top", NTT)}
    for design, (top, src) in designs.items():
        for build, flag in BUILDS.items():
            name = f"{design}_{build}"
            out, stat = synthesize(name, top, src, flag)
            nets[(design, build)] = out
            setup, hold, path = timing(name, top, out)
            io_setup, io_hold, _, slew, cap, clk_pf = timing(name, top, out, io=True)
            slow, _, _, slow_slew, slow_cap, _ = timing(name, top, out, io=True, lib=SLOW_LIB, tag="_slow")
            # the clock net from the input pin is charged once a cycle: C V^2 f
            clk_mw = clk_pf * 1e-12 * C.VDD ** 2 / (C.CLOCK_NS * 1e-9) * 1e3
            impl.append({"design": design, "build": build, **stat, "setup_slack_ns": setup, "hold_slack_ns": hold,
                         "worst_path_ns": path, "setup_slack_with_io_ns": io_setup, "hold_slack_with_io_ns": io_hold,
                         "max_transition_violations": slew, "max_capacitance_violations": cap,
                         "clock_pin_net_pF": round(clk_pf, 5), "clock_pin_net_mW": round(clk_mw, 6),
                         "setup_slack_slow_corner_ns": slow, "clock_needed_slow_corner_ns": round(C.CLOCK_NS - slow, 4),
                         "max_transition_violations_slow_corner": slow_slew,
                         "max_capacitance_violations_slow_corner": slow_cap})
            log.info(f"implementation {impl[-1]}")
            if design in CHECKERS:
                c = CHECKERS[design]
                tb, refs = Path(c["stream"]).stem, c["refs"]
                sim_src = [*CELLS, f"{out}.v", c["stream"]]
                cases = [(f"{k}, {cad}", kinds[k][refs][0], getattr(C, cad.upper()), C.POWER_TRANSFORMS, kinds[k][refs][1])
                         for k, cads in KINDS[design] for cad in cads]          # steady state: + 2 transforms
                cases.append(("idle", kinds["no error"][refs][0], None, 0, None))
            else:
                tb, sim_src = "tb_ntt", [*CELLS, f"{out}.v", NTT_TB]
                cases = [("transforms back to back", ntt_args, None, C.NTT_POWER, None), ("idle", ntt_args, None, 0, None)]
            for k, (label, args, cad, count, want) in enumerate(cases):
                window = tb != "tb_ntt" and label != "idle"
                vvp = compile_sim(f"power_{name}_{k}", tb, sim_src,
                                  GATE_SIM + [f"-DCASES={C.NTT_POWER if tb == 'tb_ntt' else C.POWER_TRANSFORMS + 2}"])
                vcd = runs.rel(scratch() / f"power_{name}_{k}.vcd")
                extra = [f"+P={cad[0]}", f"+GAP={cad[1]}"] if cad else []
                if label == "idle":
                    extra.append(f"+IDLE={C.IDLE_CYCLES}")
                if window:
                    extra.append("+WINDOW")
                txt = sh(["vvp", "-n", vvp, *args, *extra, f"+VCD={vcd}"], run_dir / "rtl" / f"power_{name}_{k}.txt")
                if window:
                    cycles = int(re.search(r"^W (\d+)", txt, re.M).group(1))
                    got = list(parse(txt, "C", refs, True)[0])
                    # the verdict of the last decision in the window may come on its closing edge
                    assert len(got) >= count - 1 and got == list(want)[:len(got)], label
                elif tb == "tb_ntt":
                    cycles = int(re.search(r"^W (\d+)", txt, re.M).group(1))
                else:
                    cycles = int(re.search(r"^T (\d+)", txt, re.M).group(1))
                pw = power(f"{name}_{k}", top, out, vcd, tb)
                (ROOT / vcd).unlink()
                energy.append(energy_row(design, build, label, count, cycles, pw, impl[-1]["clock_pin_net_mW"]))
                log.info(f"energy {energy[-1]}")
    return impl, energy, nets


def comparison(energy):
    """Energy and time of one transform: array, checks, digital transform, the checker of E21.1."""
    with open(ROOT / C.ARRAY_CSV, newline="") as f:
        arr = {r["quantity"]: float(r[C.CONVERTER]) for r in csv.DictReader(f)}
    with open(ROOT / C.E21_IMPLEMENTATION, newline="") as f:
        old = [r for r in csv.DictReader(f) if r["rule"] == "all" and r["output"] == "no error"][0]
    # its energy, from the same kind of power report, gains the clock net from the input pin
    tcl = f"{SYN}/clock_net_E21_1.tcl"
    (ROOT / tcl).write_text(STA.format(lib=LIB, out=C.E21_NETLIST[:-2], top="protection_top", period=C.CLOCK_NS)
                            + "report_net -digits 5 clk\n", encoding="ascii")
    lo, hi = map(float, re.search(r"Total capacitance: ([\d.]+)-([\d.]+)",
                                  sh(["sta", "-no_splash", "-exit", tcl], ROOT / f"{SYN}/out/clock_net_E21_1.txt")).groups())
    old_clock_nj = (lo + hi) / 2 * 1e-12 * C.VDD ** 2 * int(old["cycles"]) * 1e9
    with open(ROOT / C.E21_WEIGHTS, newline="") as f:
        mix = {r["wrong_coefficients"]: int(r["transforms"]) for r in csv.DictReader(f) if r["rule"] == "all"}
    pick = lambda d, b, w: next(r for r in energy if r["design"] == d and r["build"] == b and r["window"] == w)
    rows = [{"part": "array (E10)", "build": "", "cycles_per_transform": round(arr["read_latency_ns"] / C.CLOCK_NS, 1),
             "energy_per_transform_nJ": round(arr["read_energy_pJ"] / 1e3, 3)},
            {"part": "checker of E21.1, no error", "build": "ungated", "cycles_per_transform": int(old["cycles"]),
             "energy_per_transform_nJ": round(float(old["energy_nJ"]) + old_clock_nj, 4)}]
    for b in BUILDS:
        for design in CHECKERS:
            for w in [f"{k}, {cad}" for k, cads in KINDS[design] for cad in cads]:
                r = pick(design, b, w)
                rows.append({"part": f"{design}, {w}", "build": b, "cycles_per_transform": r["cycles"] / r["transforms"],
                             "energy_per_transform_nJ": r["energy_per_transform_nJ"]})
            # the outputs of E21.1, each class of wrong coefficients with the window of its kind
            kind = {"0": "no error", "1": "one wrong coefficient",
                    "2": "a pair that does not cancel" if design == "checker3" else "two wrong coefficients, values in A"}
            w = {k: pick(design, b, f"{kind.get(k, 'three wrong coefficients, values in A')}, slow") for k in mix}
            n = sum(mix.values())
            rows.append({"part": f"{design}, the outputs of E21.1, slow", "build": b,
                         "cycles_per_transform": sum(mix[k] * w[k]["cycles"] / w[k]["transforms"] for k in mix) / n,
                         "energy_per_transform_nJ": round(sum(mix[k] * w[k]["energy_per_transform_nJ"] for k in mix) / n, 4)})
        r = pick("ntt", b, "transforms back to back")
        rows.append({"part": "digital transform", "build": b, "cycles_per_transform": r["cycles"] / r["transforms"],
                     "energy_per_transform_nJ": r["energy_per_transform_nJ"]})
    a = rows[0]["energy_per_transform_nJ"]
    for r in rows:
        dig = pick("ntt", r["build"] or "gated", "transforms back to back")["energy_per_transform_nJ"]
        r["share_of_array"] = round(r["energy_per_transform_nJ"] / a, 6)
        r["share_of_digital_transform"] = round(r["energy_per_transform_nJ"] / dig, 6)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E26", "_smoke" if a.smoke else "")
    log = runs.get_logger("E26", stamp)
    log.info(f"E26 run {stamp}")
    rules = Rules()
    for path, r in ((TABLES[0], 1), (TABLES[1], 2)):
        assert [int(v, 16) for v in (ROOT / path).read_text().split()] == rules.dec.C[r].tolist(), path
    assert [int(v, 16) for v in (ROOT / TABLES[2]).read_text().split()] == [pow(C.OMEGA, k, C.Q) for k in range(C.N // 2)]
    log.info("R0 tables of omega^(-i), omega^(-2i) and omega^t: True")

    rec, drift_e, drift_x = transforms(rules, log)
    (run_dir / "records").mkdir(exist_ok=True)
    np.savez_compressed(run_dir / "records" / "crossbar_outputs.npz", e=drift_e, x=drift_x)
    rtl, truth = simulate(run_dir, rec, drift_e, drift_x, rules, log)
    impl, energy, nets = implement(run_dir, rules, log)
    net, net_truth = simulate(run_dir, rec, drift_e, drift_x, rules, log, nets)
    rows = comparison(energy)
    for r in rows:
        log.info(f"comparison {r}")
    runs.save_csv(run_dir / "rtl.csv", rtl + net)
    runs.save_csv(run_dir / "outcomes.csv", truth + net_truth)
    runs.save_csv(run_dir / "implementation.csv", impl)
    runs.save_csv(run_dir / "energy.csv", energy)
    runs.save_csv(run_dir / "comparison.csv", rows)

    slow = [r for r in rtl + net if r["test"] == "stream" and r["cadence"] == "slow"]
    gates = {
        "G1_verdicts_equal_the_decision": all(r["mismatches"] == 0 for r in rtl + net if r["test"] != "transform"),
        "G2_transform_equals_the_matrix": all(r["mismatches"] == 0 for r in rtl + net if r["test"] == "transform"),
        "G3_timing_met": all(r["setup_slack_ns"] > 0 and r["hold_slack_ns"] >= 0 and r["setup_slack_with_io_ns"] > 0
                             and r["hold_slack_with_io_ns"] >= 0 for r in impl),
        "G4_check_keeps_pace_with_the_array": all(r["cycles_waited"] == 0 for r in slow) and
        all(r["latency_max"] < 1 + C.SLOW[0] * C.N + C.SLOW[1] for r in slow),
    }
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E26_config.py", "E26_hardware.py")]
    files += sorted((ROOT / "src" / "pcm_ntt").glob("*.py"))
    files += [ROOT / p for p in SOURCES]
    files += [ROOT / p for p in (C.ARRAY_CSV, C.E21_IMPLEMENTATION, C.E21_WEIGHTS, C.E21_NETLIST)]
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"},
                     files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
