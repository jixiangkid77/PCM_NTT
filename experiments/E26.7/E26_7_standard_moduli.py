"""E26.7: what does the check of a stage cost for the moduli of ML-KEM and ML-DSA, and what does it cost to see a dead input line?

E29.2 runs the transforms of ML-KEM (3329, 12 bits) and ML-DSA (8380417, 23 bits) in stages with the check, but every
circuit so far is built for 7681. Two things change with the modulus: the widths, and the reduction, since the
Horner step of E26 folds with 2^13 mod 7681 = 511 and the same fold for 3329 leaves its range. The first stage of
a negacyclic transform also needs other constants for the starting values. Here the check without a repair and with
the repair by trial (E26.2) are built for the stages of E29.2 and E29.3, with a Horner step for any modulus, beside
the unit that computes the sub-transform; and with the same step the stage of 16 points of 7681, for the comparison
with E26.2.
The second part builds the comparison of the first output with the inputs, the only test of E31 that sees an
input line that fails as a whole.

Usage:  python experiments/E26.7/E26_7_standard_moduli.py [--smoke]
Needs Icarus Verilog, yosys and OpenSTA, with the library files named in synth/README.md.
"""
import argparse
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)] + [str(HERE.parent / d) for d in ("E26.2", "E26.1", "E26", "E25", "E28", "E29")]
import E26_7_config as C  # noqa: E402
import E26_2_config as C2  # noqa: E402
import E26_2_staged_check as T  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.checker import CLEAN, CORRECTED, REJECTED  # noqa: E402
from pcm_ntt.transform import ntt_matrix  # noqa: E402

ROOT, F, H = runs.ROOT, T.F, T.H
F.SYN, F.BUILD = T.SYN, T.BUILD = SYN, BUILD = "synth/E26.7", "build/E26.7"
GATE, STEP, THREE = "rtl/E26/clock_gate.v", "rtl/E26.7/horner_wide.v", "rtl/E26.2/three_references.v"
MULTIPLY = {"7681": T.UNITS[1], "ML-KEM": T.UNITS[1], "ML-DSA": "rtl/E26.7/modmul_dilithium.v"}
ALL_KINDS = T.KINDS


class Stage:
    """The matrix, the references and the decisions of one sub-transform, y_i = sum_a x_a g_i^a with g_i = g0 w^i."""

    def __init__(self, name):
        standard, self.points, negacyclic = C.STAGES[name]
        s = C.STANDARDS[standard]
        self.name, self.standard, self.q, self.bits, self.clock = name, standard, s["q"], s["bits"], s["clock_ns"]
        n, q = self.points, self.q
        step = pow(s["root"], s["n"] // n, q)                       # zeta^(n/points); for 7681 omega^(256/16) is w itself
        self.w = step if standard == "7681" else step * step % q
        self.g0 = step if negacyclic else 1
        assert pow(self.w, n, q) == 1 and pow(self.w, n // 2, q) == q - 1
        g = [self.g0 * pow(self.w, i, q) % q for i in range(n)]
        self.F = np.array([[pow(v, a, q) for a in range(n)] for v in g], dtype=np.int64)
        self.cyclic = np.array([[pow(self.w, i * a, q) for a in range(n)] for i in range(n)], dtype=np.int64)
        self.R = np.array([[pow(self.w, -r * i, q) for i in range(n)] for r in range(4)], dtype=np.int64)
        self.dec = SimpleNamespace(C=self.R)
        self.A = alphabet(1, 1, q)
        self.period = round(C.DIGIT_NS[n] * self.bits / self.clock)

    def constants(self):
        """What the points file of the stage and its tables must hold."""
        q, n = self.q, self.points
        c = {"Q_MODULUS": q, "Q_WIDTH": self.bits, "N_POINTS": n, "N_WIDTH": n.bit_length() - 1, "G0_CONST": self.g0}
        c.update({f"W{r}_CONST": int(self.R[r][1]) for r in (1, 2, 3)})
        c.update({f"I{r}_CONST": -n * pow(self.g0, r, q) % q for r in range(4)})
        return c, {"tab_inv": [int(v) for v in self.R[1]], "tab_tw": [pow(self.w, t, q) for t in range(n // 2)]}

    def decide(self, e, design):
        """Clean if every syndrome is 0; one coefficient if s_r = s_0 w^(-r i) for every reference at one place i; otherwise
        rejected. Written without the products and the search of the circuit."""
        refs = T.REFS[design]
        s = self.R[:refs] @ e % self.q
        v, place = np.where(s.any(axis=0), REJECTED, CLEAN), np.full(e.shape[1], -1)
        if design.startswith("trial"):
            for i in range(self.points):
                hit = (s[0] != 0) & np.all(s == s[0] * self.R[:refs, i:i + 1] % self.q, axis=0)
                v[hit], place[hit] = CORRECTED, i
        value = np.where(v == CORRECTED, s[0], 0)
        return v, np.stack([place, np.full_like(place, -1)]), np.stack([value, np.zeros_like(value)])


def use(stage):
    """The circuits, decisions and windows of E26.2 for this stage and its clock."""
    points = f"rtl/E26.7/points_{stage.name}.v"
    T.P, T.Q, T.KINDS = stage.points, stage.q, ALL_KINDS[:C.KINDS[stage.points]]
    C2.STAGE_PERIOD, C2.VEC_SINGLE, C2.VEC_EACH = stage.period, stage.points * len(stage.A), C.VEC_EACH
    F.C.CLOCK_NS = F.HC.CLOCK_NS = C2.CLOCK_NS = stage.clock
    base = [GATE, STEP, "rtl/E26.7/stage_syndromes.v"]
    multiply = MULTIPLY[stage.standard]
    T.DESIGNS, T.REFS = {}, {}
    for what, top, circuit, tb in (("detector", "detector_top", ["rtl/E26.2/detector_stream.v"], "tb_detect"),
                                   ("trial", "trial_top", ["rtl/E26.2/trial_stream.v", multiply], "tb_trial")):
        for refs in (3, 4):
            first = [points] + ([THREE] if refs == 3 else [])
            design = f"{what}{refs}, {stage.name}"
            T.DESIGNS[design] = (top, first + base + circuit, None, first + [f"tb/E26.2/{tb}.v"], tb)
            T.REFS[design] = refs
    T.DESIGNS[f"recomputation, {stage.name}"] = ("ntt_small", [points, GATE, "rtl/E26/modsub.v", T.UNITS[0], multiply, "rtl/E26.2/ntt_small.v"],
                                                 None, [points, "tb/E26.2/tb_small.v"], "tb_small")
    T.DESIGNS[f"first output, {stage.name}"] = ("input_row", [points, GATE, STEP, "rtl/E26.7/input_row.v"], None,
                                                [points, "tb/E26.7/tb_input_row.v"], "tb_input_row")
    return points


def simulate(run_dir, design, netlist, tag, args, defs, mode, power=True):
    """T.simulate with the clock of the standard: the testbench is copied to build/ with its half period."""
    top, src, _, tb, tb_top = T.DESIGNS[design]
    key, clock = T.key_of(design), F.C.CLOCK_NS
    name = f"{key}_{tag}_{mode.replace(' ', '_')}"
    vvp, vcd, bench = f"{BUILD}/{name}.vvp", f"{BUILD}/{name}.vcd", f"{BUILD}/{tb_top}_{clock}ns.v"
    text = (ROOT / tb[-1]).read_text()
    assert text.count("always #5 clk = ~clk;") == 1
    (ROOT / bench).write_text(text.replace("always #5 clk", f"always #{clock / 2} clk"))
    pre = tb[:-1]
    if mode == "rtl":
        cmd = [*H.SIZE, *defs, "-s", tb_top, *src, bench]
    elif mode == "zero delay":
        cmd = [*H.GATE_SIM, *H.SIZE, *defs, "-s", tb_top, *pre, *H.CELLS, netlist, bench]
    else:
        cmd = ["-gspecify", f"-DTB={tb_top}", *H.SIZE, *defs, "-s", tb_top, "-s", "sdf_annotate", *pre,
               *F.timing_models()[::-1], netlist, bench, F.SDF_TOP]
        args = args + [f"+SDF={BUILD}/{key}.sdf"]
    F.sh(["iverilog", "-g2012", "-o", vvp, *cmd])
    text = F.sh(["vvp", "-n", vvp, *args, f"+D={C2.EDGE_DELAY_NS.get(mode, 1.0)}"] + ([f"+VCD={vcd}"] if power else []),
                runs.rel(run_dir / "rtl" / f"{name}.txt"))
    (ROOT / vvp).unlink()
    if not power:
        return text, None, None
    cycles = int(re.search(r"^W (\d+)", text, re.M).group(1))
    pw = F.power(key, top, netlist, vcd, tb_top, f"{tag}_{mode.replace(' ', '_')}")
    (ROOT / vcd).unlink()
    return text, cycles, pw


T.simulate = simulate


# ------------------------------------------------------------------ windows
def recomputation_windows(place, stage):
    """The cyclic transform with the root of the stage; a first stage would need the factors g0^a on top."""
    x = np.random.default_rng([C2.RECOMPUTE_SEED, stage.points]).integers(0, stage.q, (stage.points, C2.RECOMPUTED))
    want = (stage.cyclic @ x % stage.q).T

    def check(text):
        got = T.numbers(text, "Y", 1)
        return int(got.shape != want.shape) or int((got != want).sum())
    return [T.window(label, C2.RECOMPUTED, period, [f"+X={T.save_hex(place, f'recompute_{period}_x', x.T, 4)}"],
                     [f"-DCASES={C2.RECOMPUTED}", f"-DPERIOD={period}"], check)
            for label, period in (("one after the other", 0), (f"one every {stage.period} cycles", stage.period))]


def row_inputs(place, tag, x, y0):
    return [f"+X={T.save_hex(place, f'row_{tag}_x', x.T, 4)}", f"+Y={T.save_hex(place, f'row_{tag}_y', y0, 4)}"]


def row_cases(design, place, netlist, F_row, q, period):
    """The first output against the inputs: right transforms, and the transforms of inputs with one line at 0."""
    n, k = len(F_row), C.ROW_CASES
    rng = np.random.default_rng([C.ROW_SEED, n, q % 1000])
    x = rng.integers(0, q, (n, 2 * k))
    seen = x.copy()
    dead = rng.integers(0, n, k)
    seen[dead, k + np.arange(k)] = 0
    y0 = F_row @ seen % q
    want = (F_row @ x % q == y0).astype(int)
    rows = []
    for mode in ("rtl", "zero delay", "cell delays"):
        text, _, _ = simulate(Here(place), design, netlist, "cases", row_inputs(Here(place), "cases", x, y0),
                              [f"-DCASES={2 * k}", "-DPERIOD=0"], mode, False)
        got = T.numbers(text, "G", 1).ravel()
        assert len(got) == 2 * k
        for what, m in (("right transform", slice(0, k)), ("one input line dead", slice(k, 2 * k))):
            rows.append({"design": design, "simulation": mode, "case": what, "count": k, "agree": int(got[m].sum()),
                         "expected_to_agree": int(want[m].sum()), "mismatches": int((got[m] != want[m]).sum())})
    x = rng.integers(0, q, (n, C.ROW_WINDOW))
    return rows, T.window("no error", C.ROW_WINDOW, period, row_inputs(Here(place), "window", x, F_row @ x % q),
                          [f"-DCASES={C.ROW_WINDOW}", f"-DPERIOD={period}"],
                          lambda text: int((T.numbers(text, "G", 1).ravel() != 1).sum()))


class Here:
    """E26.2 writes the vectors and the outputs of its simulations to <run>/rtl; here to a directory of the stage."""

    def __init__(self, place):
        self.place = place

    def __truediv__(self, _):
        return self.place


# ------------------------------------------------------------------ one circuit
def implement(name, design, map_ns, log):
    """Synthesis for a shorter clock, timing at the clock itself."""
    top, src, _, _, _ = T.DESIGNS[design]
    key, clock = T.key_of(design), F.C.CLOCK_NS
    F.C.CLOCK_NS = map_ns
    netlist, area = F.synthesize(key, top, src)
    F.C.CLOCK_NS = clock
    typ, slow = F.timing(key, top, netlist, sdf=True), F.timing(key, top, netlist, lib=F.SLOW_LIB, tag="_slow")
    pin = typ["clock_pin_net_pF"] * 1e-12 * C2.VDD ** 2 / (clock * 1e-9) * 1e3
    row = {"stage": name, "design": design, "netlist": netlist, "clock_ns": clock, "cell_area_um2": area, "setup_slack_ns": typ["setup"],
           "hold_slack_ns": typ["hold"], "max_transition_violations": typ["slew"], "max_capacitance_violations": typ["cap"],
           "clock_pin_net_mW": round(pin, 6), "clock_needed_slow_corner_ns": round(clock - slow["setup"], 4)}
    log.info(f"implementation {row}")
    return netlist, pin, row


def energies(name, design, place, netlist, pin, windows, log):
    rows = []
    for k, w in enumerate(windows):
        for mode in C2.EDGE_DELAY_NS:
            text, cycles, power = simulate(Here(place), design, netlist, str(k), w["args"], w["defs"], mode)
            r = H.energy_row(design, mode, w["window"], w["count"], cycles, power, pin)
            rows.append({"stage": name, "design": design, "simulation": mode, "window": w["window"], "period_cycles": w["period"],
                         "count": w["count"], "cycles": cycles, "power_mW": r["power_mW"], "energy_nJ": r["energy_nJ"],
                         "energy_each_nJ": round(r["energy_nJ"] / w["count"], 5), "mismatches": w["check"](text)})
            log.info(f"energy {rows[-1]}")
    return rows


def points_file(stage):
    """Whether the points file and the tables hold the constants of the stage."""
    text = (ROOT / f"rtl/E26.7/points_{stage.name}.v").read_text()
    consts, tables = stage.constants()
    held = {k: int(v) for k, v in re.findall(r"`define (\w+)\s+(\d+)", text)}
    return held == consts and all([int(v, 16) for v in (ROOT / f"rtl/E26.7/{t}_{stage.name}.hex").read_text().split()] == want
                                  for t, want in tables.items())


def circuits_of(run_dir, name, log):
    stage = Stage(name)
    use(stage)
    place = run_dir / "rtl" / name
    place.mkdir(parents=True, exist_ok=True)
    same = points_file(stage)
    log.info(f"{name}: q = {stage.q}, g0 = {stage.g0}, w = {stage.w}, one sub-transform every {stage.period} cycles of {stage.clock} ns; "
             f"constants and tables of the circuit: {same}")
    e, sets = T.decision_errors(stage, log)
    implementation, decided, energy, compared = [], [], [], []
    for design in T.DESIGNS:
        netlist, pin, row = implement(name, design, C.STANDARDS[stage.standard]["map_ns"], log)
        implementation.append(row)
        if design in T.REFS:
            decided += [{"stage": name, **r} for r in T.decisions(Here(place), design, netlist, stage, e, sets, log)]
            windows = T.checker_windows(Here(place), design, stage)
        elif design.startswith("first output"):
            rows, w = row_cases(design, place, netlist, stage.F[0], stage.q, stage.period)
            compared += [{"stage": name, **r} for r in rows]
            windows = [w]
        else:
            windows = recomputation_windows(Here(place), stage)
        energy += energies(name, design, place, netlist, pin, windows, log)
    return implementation, decided, energy, compared, same


def whole_transform(run_dir, log):
    """The sum of the inputs of a transform of 256 points mod 7681 on one array."""
    s, design, place = C.STANDARDS["7681"], "first output, 256 points", run_dir / "rtl" / "whole"
    place.mkdir(parents=True, exist_ok=True)
    F.C.CLOCK_NS = F.HC.CLOCK_NS = C2.CLOCK_NS = s["clock_ns"]
    T.DESIGNS = {design: ("input_row", [GATE, STEP, "rtl/E26.7/input_row.v"], None, ["tb/E26.7/tb_input_row.v"], "tb_input_row")}
    netlist, pin, row = implement("256 points", design, s["map_ns"], log)
    compared, w = row_cases(design, place, netlist, ntt_matrix(s["n"], s["q"], s["root"])[0], s["q"], C.WHOLE_PERIOD)
    return [row], energies("256 points", design, place, netlist, pin, [w], log), [{"stage": "256 points", **r} for r in compared]


# ------------------------------------------------------------------ tables
def each_table(energy):
    """One check of a right output, one repair, the first output against the inputs, and computing the sub-transform."""
    get = {(r["stage"], r["design"].split(",")[0], r["window"], r["simulation"]): r["energy_each_nJ"] for r in energy}
    former = {}
    for path, points in ((C.E26_2_RUN, lambda r: 16), (C.E26_6_RUN, lambda r: int(r["points"]))):
        for r in T.read_csv(f"{path}/energy.csv"):
            former[points(r), r["design"].split(",")[0], r["window"], r["simulation"]] = float(r["energy_each_nJ"])
    rows = []

    def add(source, stage, standard, points, bits, mode, look):
        compute = look("recomputation", "one after the other")
        for what in C.WAYS:
            for refs in (3, 4):
                check, one = (look(f"{what}{refs}", kind) for kind in ALL_KINDS[:2])
                first = look("first output", "no error")
                rows.append({"circuits": source, "stage": stage, "standard": standard, "points": points, "simulation": mode, "way": T.WAYS[what],
                             "references": refs, "check_nJ": check, "one_wrong_nJ": one, "computing_nJ": compute,
                             "first_output_nJ": "" if first is None else first,
                             "check_over_computing": f"{check / compute:.4f}",
                             "check_and_first_output_over_computing": "" if first is None else f"{(check + first) / compute:.4f}",
                             "check_per_output_and_bit_pJ": f"{check / points / bits * 1e3:.3f}"})
    for mode in C2.EDGE_DELAY_NS:
        for name in C.STAGES:
            s = Stage(name)
            add("E26.7", name, s.standard, s.points, s.bits, mode, lambda d, w, name=name: get[name, d, w, mode])
        for points in (16, 8, 4):
            add("E26.2" if points == 16 else "E26.6", f"q7681_{points}", "7681", points, 13, mode, lambda d, w, points=points: former.get((points, d, w, mode)))
    return rows


def per_polynomial(each):
    """All checks of one polynomial in stages, every output right, over computing all its sub-transforms."""
    get, rows = {(r["stage"], r["simulation"], r["way"], r["references"]): r for r in each if r["circuits"] == "E26.7"}, []
    for standard, plans in C.PLANS.items():
        for plan, parts in plans.items():
            if not all(name in C.STAGES for name in parts):
                continue
            for mode in C2.EDGE_DELAY_NS:
                for what in C.WAYS:
                    for refs in (3, 4):
                        total = {k: sum(count * float(get[name, mode, T.WAYS[what], refs][k]) for name, count in parts.items())
                                 for k in ("check_nJ", "first_output_nJ", "computing_nJ")}
                        rows.append({"standard": standard, "stages": plan, "simulation": mode, "way": T.WAYS[what], "references": refs,
                                     "sub_transforms": sum(parts.values()), "checks_nJ": f"{total['check_nJ']:.2f}",
                                     "first_outputs_nJ": f"{total['first_output_nJ']:.2f}", "computing_all_nJ": f"{total['computing_nJ']:.2f}",
                                     "checks_over_computing": f"{total['check_nJ'] / total['computing_nJ']:.4f}",
                                     "checks_and_first_outputs_over_computing": f"{(total['check_nJ'] + total['first_output_nJ']) / total['computing_nJ']:.4f}"})
    return rows


def first_output_table(energy):
    """The comparison of the first output with the inputs beside the check of the transform on one array (E26.1)."""
    whole = {r["simulation"]: r["energy_each_nJ"] for r in energy if r["stage"] == "256 points"}
    theirs = {(r["design"], r["simulation"]): float(r["energy_per_transform_nJ"]) for r in T.read_csv(f"{C.E26_1_RUN}/energy.csv")
              if r["inputs"] == "edge" and r["window"] in ("no error, slow", "transforms back to back") and float(r["input_delay_ns"]) == C2.EDGE_DELAY_NS[r["simulation"]]}
    return [{"simulation": mode, "first_output_nJ": whole[mode], **{f"{d}_nJ": theirs[d, mode] for d in ("checker3", "checker4", "ntt")},
             "over_checker3": f"{whole[mode] / theirs['checker3', mode]:.4f}", "over_checker4": f"{whole[mode] / theirs['checker4', mode]:.4f}",
             "over_digital_transform": f"{whole[mode] / theirs['ntt', mode]:.5f}"} for mode in C2.EDGE_DELAY_NS]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    if a.smoke:
        for module, plan in ((C, C.SMOKE), (C2, C2.SMOKE)):
            for k, v in plan.items():
                setattr(module, k, v)
    run_dir, stamp = runs.new_run("E26.7", "_smoke" if a.smoke else "")
    log = runs.get_logger("E26.7", stamp)
    log.info(f"E26.7 run {stamp}: the checks of the stages of ML-KEM and ML-DSA, and the first output against the inputs")
    for d in (BUILD, f"{SYN}/out"):
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    H.mapping_library()
    tables = {k: [] for k in ("implementation", "decisions", "energy", "first_output_cases")}
    same, sources = True, set()
    for name in C.STAGES:
        i, d, e, c, s = circuits_of(run_dir, name, log)
        same = same and s
        for k, rows in zip(tables, (i, d, e, c)):
            tables[k] += rows
        sources |= {f for _, src, _, tb, _ in T.DESIGNS.values() for f in src + tb}
    i, e, c = whole_transform(run_dir, log)
    tables["implementation"] += i
    tables["energy"] += e
    tables["first_output_cases"] += c
    tables["each"] = each_table(tables["energy"])
    tables["per_polynomial"] = per_polynomial(tables["each"])
    tables["first_output"] = first_output_table(tables["energy"])
    for name, rows in tables.items():
        report.table(run_dir, name, rows, log)
    periods = {name: Stage(name).period for name in C.STAGES}
    late = [r for r in tables["decisions"] if r["simulation"] == "rtl, alone" and 1 + Stage(r["stage"]).points + r["cycles_to_verdict_max"] > periods[r["stage"]]]
    gates = {"R0_constants_and_tables": same,
             "G1_verdicts_equal_the_decisions": all(r["mismatches"] == 0 for r in tables["decisions"]),
             "G2_outputs_equal_the_model": all(r["mismatches"] == 0 for r in tables["energy"] + tables["first_output_cases"]),
             "G3_timing_met_at_the_typical_corner": all(r["setup_slack_ns"] > 0 and r["hold_slack_ns"] >= 0 and r["max_transition_violations"] == 0
                                                        and r["max_capacitance_violations"] == 0 for r in tables["implementation"]),
             "G4_every_verdict_before_the_next_outputs": not late}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E26_7_config.py", "E26_7_standard_moduli.py")]
    files += [HERE.parent / d / f for d, f in (("E26", "E26_config.py"), ("E26", "E26_hardware.py"), ("E26.1", "E26_1_config.py"),
                                               ("E26.1", "E26_1_cell_delays.py"), ("E26.2", "E26_2_config.py"), ("E26.2", "E26_2_staged_check.py"),
                                               ("E25", "E25_measured_devices.py"), ("E29", "E29_config.py"))]
    files += sorted((ROOT / "src" / "pcm_ntt").glob("*.py")) + sorted((ROOT / "rtl" / "E26.7").iterdir())
    files += [ROOT / f for f in sorted(sources | {F.SDF_TOP, H.CONSTR}) if not f.startswith("rtl/E26.7/")]
    files += [ROOT / f for f in (f"{C.E26_1_RUN}/energy.csv", f"{C.E26_2_RUN}/energy.csv", f"{C.E26_6_RUN}/energy.csv")]
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
