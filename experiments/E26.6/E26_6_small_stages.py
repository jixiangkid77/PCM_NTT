"""E26.6: what does the check of a sub-transform of 4 or 8 points cost, against computing it?

Arrays of 4 rows are the only ones of E31.2 that work without a calibration of their lines, and a
transform on them takes four stages of 4 points. E26.2 built the checks for stages of 16 points. A
smaller sub-transform has fewer outputs, but the same number of references, so the check takes a
larger part of what the sub-transform would cost in digital logic. Here the circuits of E26.2 are
built with 4 and with 8 points: the check without a repair and with a repair by trial, three and four
references, the unit that computes a sub-transform again, and the buffer of its outputs.

Usage:  python experiments/E26.6/E26_6_small_stages.py [--smoke]
"""
import argparse
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)] + [str(HERE.parent / d) for d in ("E26.2", "E26.1", "E26", "E25", "E28", "E29")]
import E26_6_config as C  # noqa: E402
import E26_2_config as C2  # noqa: E402
import E26_2_staged_check as T  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402

ROOT, F, H, Q = runs.ROOT, T.F, T.H, T.Q
F.SYN, F.BUILD = T.SYN, T.BUILD = "synth/E26.6", "build/E26.6"
SIXTEEN = {"designs": dict(T.DESIGNS), "kinds": T.KINDS}


def use_size(n):
    """The circuits, decisions and windows of E26.2 for n points."""
    small = f"rtl/E26.6/points{n}.v"
    T.P, T.ROOT16, T.KINDS = n, pow(C2.OMEGA, C2.N // n, Q), SIXTEEN["kinds"][:C.KINDS[n]]
    C2.STAGE_PERIOD, C2.VEC_SINGLE = C.PERIODS[n], n * C.SINGLES
    T.DESIGNS, T.REFS = {}, {}
    for name, (top, src, net, tb, tb_top) in SIXTEEN["designs"].items():
        what = name.split(",")[0]
        if not what.startswith((*C.WAYS, "recomputation", "buffer")):
            continue
        name = f"buffer, {n} words" if what == "buffer" else f"{what}, {n} points"
        put = lambda files: [{T.SMALL: small, "rtl/E26.1/output_buffer.v": "rtl/E26.6/output_buffer.v"}.get(f, f) for f in files]  # noqa: E731
        T.DESIGNS[name] = (top, put(src), net, put(tb), tb_top)
        if what.startswith(tuple(C.WAYS)):
            T.REFS[name] = int(what[-1])
    return small


def other_windows(run_dir, design, rules, n):
    if design.startswith("buffer"):
        return T.buffer_windows(run_dir, design, n)
    rows, x = [], np.random.default_rng([C2.RECOMPUTE_SEED, n]).integers(0, Q, (n, C2.RECOMPUTED))
    want = (rules.F @ x % Q).T

    def check(text):
        got = T.numbers(text, "Y", 1)
        return int(got.shape != want.shape) or int((got != want).sum())
    for label, period in (("one after the other", 0), (f"one every {C2.STAGE_PERIOD} cycles", C2.STAGE_PERIOD)):
        rows.append(T.window(label, C2.RECOMPUTED, period, [f"+X={T.save_hex(run_dir, f'recompute_{n}_{period}_x', x.T, 4)}"],
                             [f"-DCASES={C2.RECOMPUTED}", f"-DPERIOD={period}"], check))
    return rows


def circuits_of(run_dir, n, log):
    """Synthesis, timing, decisions and energies of every circuit for n points."""
    use_size(n)
    rules = T.Rules()
    tables = {f"rtl/E26.6/tab_inv{n}.hex": rules.dec.C[1], f"rtl/E26.6/tab_tw{n}.hex": [pow(T.ROOT16, k, Q) for k in range(n // 2)]}
    same = all([int(v, 16) for v in (ROOT / f).read_text().split()] == [int(v) for v in want] for f, want in tables.items())
    log.info(f"R0 {n} points, the tables of w^(-i) and w^t, w = {T.ROOT16}: {same}")
    e, name = T.decision_errors(rules, log)
    (run_dir / "rtl" / f"{n}_points").mkdir(parents=True, exist_ok=True)
    place = run_dir / "rtl" / f"{n}_points"

    class Here:                                                       # E26.2 writes its vectors to <run>/rtl
        def __truediv__(self, _):
            return place
    here, implementation, decided, energy = Here(), [], [], []
    for design, (top, src, _, _, _) in T.DESIGNS.items():
        key = T.key_of(design)
        netlist, area = F.synthesize(key, top, src)
        typ, slow = F.timing(key, top, netlist, sdf=True), F.timing(key, top, netlist, lib=F.SLOW_LIB, tag="_slow")
        clock = typ["clock_pin_net_pF"] * 1e-12 * C2.VDD ** 2 / (C2.CLOCK_NS * 1e-9) * 1e3
        implementation.append({"points": n, "design": design, "netlist": netlist, "cell_area_um2": area, "setup_slack_ns": typ["setup"],
                               "hold_slack_ns": typ["hold"], "max_transition_violations": typ["slew"], "max_capacitance_violations": typ["cap"],
                               "clock_pin_net_mW": round(clock, 6), "clock_needed_slow_corner_ns": round(C2.CLOCK_NS - slow["setup"], 4)})
        log.info(f"implementation {implementation[-1]}")
        if design in T.REFS:
            decided += [{"points": n, **r} for r in T.decisions(here, design, netlist, rules, e, name, log)]
        windows = T.checker_windows(here, design, rules) if design in T.REFS else other_windows(here, design, rules, n)
        for k, w in enumerate(windows):
            wrong = ""
            if design not in T.REFS:
                wrong = w["check"](T.simulate(here, design, netlist, str(k), w["args"], w["defs"], "rtl", False)[0])
            for mode in C2.EDGE_DELAY_NS:
                text, cycles, power = T.simulate(here, design, netlist, str(k), w["args"], w["defs"], mode)
                r = H.energy_row(design, mode, w["window"], w["count"], cycles, power, clock)
                energy.append({"points": n, "design": design, "simulation": mode, "window": w["window"], "period_cycles": w["period"],
                               "count": w["count"], "cycles": cycles, "power_mW": r["power_mW"], "energy_nJ": r["energy_nJ"],
                               "energy_each_nJ": round(r["energy_nJ"] / w["count"], 5), "mismatches": w["check"](text), "mismatches_rtl": wrong})
                log.info(f"energy {energy[-1]}")
    return implementation, decided, energy, same


def each_against_computing(energy):
    """One check without an error against computing the sub-transform, for every size; 16 points from E26.2."""
    theirs = [{**r, "points": 16} for r in T.read_csv(f"{C.E26_2_RUN}/energy.csv")]
    get = {(int(r["points"]), r["design"].split(",")[0], r["window"], r["simulation"]): float(r["energy_each_nJ"]) for r in energy + theirs}
    rows = []
    for n in sorted({k[0] for k in get}):
        for mode in C2.EDGE_DELAY_NS:
            compute = get[n, "recomputation", "one after the other", mode]
            buffer = next(v for k, v in get.items() if k[0] == n and k[1] == "buffer" and k[2].startswith("0 repairs") and k[3] == mode)
            for what in C.WAYS:
                for refs in (3, 4):
                    check, one = (get[n, f"{what}{refs}", kind, mode] for kind in T.KINDS[:2])
                    rows.append({"points": n, "simulation": mode, "way": T.WAYS[what], "references": refs, "check_nJ": check, "one_wrong_nJ": one,
                                 "check_per_output_pJ": f"{check / n * 1e3:.2f}", "computing_nJ": compute, "buffer_nJ": buffer,
                                 "check_over_computing": f"{check / compute:.4f}", "check_and_two_buffers_over_computing": f"{(check + 2 * buffer) / compute:.4f}"})
    return rows


def per_transform(each):
    """A transform of 256 points in stages without an error: checks and buffers against the digital transform and the arrays."""
    get, digital = {(r["points"], r["simulation"], r["way"], r["references"]): r for r in each}, {}
    for r in T.read_csv(f"{C.E26_1_RUN}/energy.csv"):
        if (r["design"], r["window"], r["inputs"]) == ("ntt", "transforms back to back", "edge"):
            digital[r["simulation"]] = float(r["energy_per_transform_nJ"])
    arrays = {r["case"]: float(r["energy_per_transform_nJ"]) for r in T.read_csv(f"{C.E10_1_RUN}/per_transform.csv")}
    rows = []
    for plan, parts in C.PLANS.items():
        if any((n, "zero delay", T.WAYS["detector"], 3) not in get for n in parts):
            continue
        for mode in C2.EDGE_DELAY_NS:
            for what in C.WAYS:
                for refs in (3, 4):
                    checks, buffers, compute = (sum(count * float(get[n, mode, T.WAYS[what], refs][x]) for n, count in parts.items())
                                                for x in ("check_nJ", "buffer_nJ", "computing_nJ"))
                    array = arrays.get(C.ARRAY_CASES.get(plan))
                    rows.append({"stages": plan, "simulation": mode, "way": T.WAYS[what], "references": refs, "sub_transforms": sum(parts.values()),
                                 "checks_nJ": f"{checks:.2f}", "buffers_nJ": f"{2 * buffers:.2f}", "computing_all_nJ": f"{compute:.2f}",
                                 "digital_transform_nJ": f"{digital[mode]:.2f}", "checks_over_digital_transform": f"{checks / digital[mode]:.4f}",
                                 "checks_and_buffers_over_digital_transform": f"{(checks + 2 * buffers) / digital[mode]:.4f}",
                                 "arrays_nJ": "" if array is None else array,
                                 "arrays_checks_and_buffers_over_digital_transform": "" if array is None else
                                 f"{(array + checks + 2 * buffers) / digital[mode]:.3f}"})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    if a.smoke:
        for module, plan in ((C, C.SMOKE), (C2, C2.SMOKE)):
            for k, v in plan.items():
                setattr(module, k, v)
    run_dir, stamp = runs.new_run("E26.6", "_smoke" if a.smoke else "")
    log = runs.get_logger("E26.6", stamp)
    log.info(f"E26.6 run {stamp}: the check of sub-transforms of 4 and 8 points")
    for d in (T.BUILD, f"{T.SYN}/out"):
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    H.mapping_library()
    implementation, decided, energy, same = [], [], [], True
    for n in C.SIZES:
        i, d, e, s = circuits_of(run_dir, n, log)
        implementation, decided, energy, same = implementation + i, decided + d, energy + e, same and s
    each = each_against_computing(energy)
    tables = {"implementation": implementation, "decisions": decided, "energy": energy, "each": each, "per_transform": per_transform(each)}
    for name, rows in tables.items():
        report.table(run_dir, name, rows, log)
    gates = {"R0_tables": same, "G1_verdicts_equal_the_decisions": all(r["mismatches"] == 0 for r in decided),
             "G2_outputs_equal_the_model": all(r["mismatches"] == 0 and r["mismatches_rtl"] in ("", 0) for r in energy),
             "G3_timing_met_at_the_typical_corner": all(r["setup_slack_ns"] > 0 and r["hold_slack_ns"] >= 0 and r["max_transition_violations"] == 0
                                                        and r["max_capacitance_violations"] == 0 for r in implementation)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E26_6_config.py", "E26_6_small_stages.py")]
    files += [HERE.parent / d / f for d, f in (("E26", "E26_config.py"), ("E26", "E26_hardware.py"), ("E26.1", "E26_1_config.py"),
                                               ("E26.1", "E26_1_cell_delays.py"), ("E26.2", "E26_2_config.py"), ("E26.2", "E26_2_staged_check.py"),
                                               ("E25", "E25_measured_devices.py"), ("E29", "E29_config.py"))]
    files += sorted((ROOT / "src" / "pcm_ntt").glob("*.py")) + sorted((ROOT / "rtl" / "E26.6").iterdir())
    files += [ROOT / f for f in sorted({f for _, src, _, tb, _ in T.DESIGNS.values() for f in src + tb} | {F.SDF_TOP, H.CONSTR})
              if not f.startswith("rtl/E26.6/")]
    files += [ROOT / f for f in (f"{C.E10_1_RUN}/per_transform.csv", f"{C.E26_1_RUN}/energy.csv", f"{C.E26_2_RUN}/energy.csv")]
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
