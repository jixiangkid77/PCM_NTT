"""E30.1: what does a code on every digit output cost in front of the four references, with its circuits?

E30 found that a code decoded after every input digit and four references that also solve for the
outputs it flags deliver far more right products than either alone, and none wrong. Its energies took
the array in proportion to the conversions and left out the decoders of the code and the circuit
that solves for flagged outputs. Here all of these are built and measured: the arrays of the coded
matrices in NeuroSim with the setting of E10.1, the decoders, the reduction of a coded output, and the
check with rule 7 of E27.2 extended by the places of flagged outputs, with the flow of E26.1. The
products of E30 are decided again, now with every verdict counted, and the energies are put together
for the array of 256 rows and for the transform in stages of 16 points.

Usage:  python experiments/E30.1/E30_1_code_circuits.py --neurosim <checkout of DNN_NeuroSim_V1.3> [--smoke] [--resume RUN]
Needs Icarus Verilog, yosys and OpenSTA, with the library files named in synth/README.md.
"""
import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E30_1_config as C  # noqa: E402
import E30_1_arrays as arrays  # noqa: E402
import E30_1_circuit as circuit  # noqa: E402
import E30_1_outcomes as O  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402

ROOT = runs.ROOT
MODES = (("zero delay", ""), ("cell delays", "_cell_delays"))


def read_csv(path):
    with open(ROOT / path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ------------------------------------------------------------------ what a product costs
def reference_energies(mode):
    """Energies of E26.1, E26.2 and E27.2 for one product of each part: verdicts of three references and of rule 7,
    buffers with 0, 1 or 2 repairs, reduction of the outputs, and the recomputation."""
    delay = {"zero delay": 1.0, "cell delays": 0.35}[mode]
    one = {(r["design"], r["window"]): float(r["energy_per_transform_nJ"]) for r in read_csv(f"{C.E26_1_RUN}/energy.csv")
           if r["simulation"] == mode and r["inputs"] == "edge" and float(r["input_delay_ns"]) == delay
           and r["energy_per_transform_nJ"]}
    two = {(r["design"], r["window"]): r for r in read_csv(f"{C.E26_2_RUN}/energy.csv") if r["simulation"] == mode}
    new = {(r["design"], r["window"]): float(r["energy_each_nJ"]) for r in read_csv(f"{C.E27_2_RUN}/energy.csv")
           if r["simulation"] == mode}
    each = lambda d, w: float(two[d, w]["energy_each_nJ"])  # noqa: E731
    rule_7 = "checker4 without half-turn pairs, {} points"
    in_a = "wrong coefficients, values in A"
    names = ("no error", "one wrong coefficient", f"two {in_a}", "equal values half a turn apart")
    busy, slow = two["recomputation, 16 points", "one after the other"], two["recomputation, 16 points", "one every 275 cycles"]
    length = int(busy["cycles"]) / int(busy["count"])
    wait = (float(slow["energy_each_nJ"]) - float(busy["energy_each_nJ"])) / (275 - length)
    repairs = ("0 repairs", "1 repair", "2 repairs")
    return {
        "A": {"three": [one["checker3", f"{w}, slow"] for w in (*names[:2], f"three {in_a}")],
              "rule_7": [new[rule_7.format(256), f"{w}, slow"] for w in (*names, f"three {in_a}")],
              "buffer": [one["buffer", f"{w} per transform"] for w in repairs],
              "reduction": one["reduce", "array outputs at the cadence of the array"],
              "again": one["ntt", "transforms back to back"], "idle": 0.0},
        # the outputs of a sub-transform and its inputs are held until the verdict; the unit waits when it does not compute
        "B": {"three": [each("checker3, 16 points", w) for w in (*names[:2], f"eight {in_a}")],
              "rule_7": [new[rule_7.format(16), w] for w in (*names, f"eight {in_a}")],
              "buffer": [each("buffer, 16 words", f"{w}, 275 cycles") + each("buffer, 16 words", "0 repairs, 275 cycles")
                         for w in repairs],
              "reduction": each("reduction of a stage output", "outputs of a stage"),
              "again": float(busy["energy_each_nJ"]) - length * wait, "idle": 275 * wait}}


def totals(verdicts, array_rows, energies):
    """Every case and scheme: array, decoders, reduction, check, buffers and recomputation of a transform in nJ (part B:
    32 sub-transforms), with every gate switching at once and with the delays of the cells."""
    mine = {(r["design"], r["window"], r["simulation"]): r["energy_each_nJ"] for r in energies}
    array_nj = {}
    for part in C.PARTS:
        plain, *coded = (float(r["energy_nJ"]) for r in array_rows if r["part"] == part)
        array_nj.update({(part, s): plain for s in (O.SCHEMES[0], O.SCHEMES[2])})
        array_nj.update({(part, f"{f}, then rule 7, places solved"): e for f, e in zip(C.FAMILIES, coded)})
    ref = {mode: reference_energies(mode) for mode, _ in MODES}
    rows = []
    for v in verdicts:
        part, scheme, times = v["part"], v["scheme"], 32 if v["part"] == "B" else 1
        three, family = scheme == O.SCHEMES[0], next((f for f in C.FAMILIES if scheme.startswith(f)), None)
        share = np.array([v[k] / v["products"] for k in (O.KINDS3 if three else O.KINDS)])
        flagged = share[2] if three else share[[3, 4, 6, 8, 9]].sum()
        one, two = (share[1], 0.0) if three else (share[[1, 5]].sum(), share[[2, 7]].sum())
        row = {**{k: v[k] for k in ("part", "device", "calibration", "time", "scheme")}, "recomputed_share": f"{flagged:.6g}"}
        for mode, tag in MODES:
            r, short = ref[mode][part], circuit.SHORT.get(family)
            if family:
                # the window with the most: errors make the decoders switch a little more
                decoders = max(e for (d, _, m), e in mine.items() if d == f"decoders, {short}, part {part}" and m == mode)
                reduction = mine[f"reduction, {short}, part {part}", "outputs of products", mode]
                check = float(share @ [mine[f"decision, part {part}", w, mode] for w in circuit.WINDOWS])
            else:
                decoders, reduction = 0.0, r["reduction"]
                check = float(share[:3] @ r["three"]) if three else float(share[:5] @ r["rule_7"])
            hold = r["buffer"][0] + one * (r["buffer"][1] - r["buffer"][0]) + two * (r["buffer"][2] - r["buffer"][0])
            again = r["idle"] + flagged * r["again"]
            parts = {"array": array_nj[part, scheme], "decoders": decoders, "reduction": reduction, "check": check,
                     "buffers": hold, "recomputation": again}
            row.update({f"{k}_nJ{tag}": f"{times * e:.3f}" for k, e in parts.items() if k != "array" or not tag})
            row[f"total_nJ{tag}"] = f"{times * sum(parts.values()):.3f}"
            row[f"rest{tag}"] = times * (sum(parts.values()) - again)            # without rounding, for break_even
        rows.append({**row, "flagged": flagged})
    return rows


def break_even(rows):
    """The energy of one recomputation (a transform in part A, a sub-transform in part B) from which on a code in front
    of the references takes less than the references alone; empty where it recomputes no less."""
    out = []
    for r in rows:
        if r["scheme"] in (O.SCHEMES[0], O.SCHEMES[2]):
            continue
        for alone in (O.SCHEMES[0], O.SCHEMES[2]):
            case = ("part", "device", "calibration", "time")
            base = next(b for b in rows if b["scheme"] == alone and all(b[k] == r[k] for k in case))
            row = {**{k: r[k] for k in case}, "scheme": r["scheme"], "against": alone}
            less = base["flagged"] - r["flagged"]
            for _, tag in MODES:
                need = (r[f"rest{tag}"] - base[f"rest{tag}"]) / less / (32 if r["part"] == "B" else 1) if less > 0 else None
                row[f"recomputation_of_nJ{tag}"] = f"{need:.1f}" if need is not None else ""
            out.append(row)
    return out


# ------------------------------------------------------------------ against E30 and E10.1
def against_e30(outcomes):
    """R1: rule 5 gives the outcomes of E30 in every case, a run with all its instances."""
    theirs = {(r["part"], r["device"] if r["part"] == "B" else "", r["calibration"] if r["part"] == "B" else "", r["time"],
               r["scheme"]): r for r in read_csv(f"{C.E30_RUN}/outcomes.csv")}
    names = {"three references": "three references", "four references, rule 5": "four references"}
    for f in C.FAMILIES:
        names[f"{f}, alone"] = f
        names[f"{f}, then rule 5, places solved"] = f"{f}, then four references that solve flagged outputs"
    mine = [r for r in outcomes if r["scheme"] in names]
    same = []
    for r in mine:
        where = (r["device"], r["calibration"]) if r["part"] == "B" else ("", "")
        t = theirs[(r["part"], *where, r["time"], names[r["scheme"]])]
        same.append(all(int(t[k]) == r[k] for k in ("products", *O.OUTCOME)))
    return len(same) == len(names) * len(O.cases()) and all(same)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--neurosim", required=True, help="checkout of DNN_NeuroSim_V1.3")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for key, v in C.SMOKE_SIZES.items():
            setattr(C, key, v)
    run_dir, stamp = runs.new_run("E30.1", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E30.1", stamp)
    log.info(f"E30.1 run {stamp}{' resumed' if a.resume else ''}: the circuits of a code in front of the four references")
    part = run_dir / "partial"
    for d in ("partial", "rtl", "records"):
        (run_dir / d).mkdir(exist_ok=True)
    codes = O.codes()
    path = part / "arrays.json"
    if not path.exists():
        path.write_text(json.dumps(arrays.arrays(codes, a.neurosim, stamp, log)))
    array_rows = json.loads(path.read_text())
    report.table(run_dir, "arrays", array_rows, log)
    jobs = O.jobs(part)
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(O.one_instance, jobs), 1):
            if n % 32 == 0 or n == len(jobs):
                log.info(f"instances done: {n} of {len(jobs)}")
    outcomes, verdicts = O.tables(part)
    np.savez_compressed(run_dir / "records" / "instances.npz", **{
        f"{f.stem}__{key}": v for f in sorted(part.glob("[AB]_*.npz")) for key, v in np.load(f).items()})
    report.table(run_dir, "outcomes", outcomes, log)
    report.table(run_dir, "verdicts", verdicts, log)
    implementation, energies, tests, decided, chains, r0 = circuit.run(run_dir, codes, part, log)
    for name, rows in (("implementation", implementation), ("tests", tests), ("decisions", decided), ("chain", chains),
                       ("energy", energies)):
        report.table(run_dir, name, rows, log)
    rows = totals(verdicts, array_rows, energies)
    report.table(run_dir, "totals", [{k: v for k, v in r.items() if k != "flagged" and "rest" not in k} for r in rows], log)
    report.table(run_dir, "break_even", break_even(rows), log)
    per_transform = {r["case"]: r["energy_per_transform_nJ"] for r in read_csv(f"{C.E10_1_RUN}/per_transform.csv")}
    longest = max(r["cycles_max"] for r in decided if r["design"] == "decision, part A" and r["simulation"] == "rtl")
    pace = all(C.PARTS[p]["rows"] // circuit.constants_of(p, i, codes[p][f])[1]["CODE_LANES"] * 13 <= C.PARTS[p]["period"][i]
               for p in C.PARTS for i, f in enumerate(C.FAMILIES)) and 1 + C.N + longest <= min(C.PARTS["A"]["period"])
    gates = {"G1_the_circuits_give_what_the_model_gives": all(r["mismatches"] == 0 for r in tests + decided + energies)
             and all(r["different_from_the_model"] == r["delivered_wrong"] == 0 for r in chains),
             "G2_timing_met_at_the_typical_corner": all(
                 r["setup_slack_ns"] > 0 and r["hold_slack_ns"] >= 0 and r["max_transition_violations"] == 0
                 and r["max_capacitance_violations"] == 0 for r in implementation),
             "G3_no_wrong_product_behind_four_references": all(r["wrong"] == 0 for r in outcomes if "rule" in r["scheme"]),
             "G4_the_circuits_keep_pace_with_the_array_of_256_rows": pace,
             "R0_the_sizes_are_those_of_the_codes": r0, "R1_rule_5_as_in_E30": against_e30(outcomes),
             "R2_the_plain_arrays_of_E10_1": all(r["energy_per_transform_nJ"] == per_transform[case] for r, case in zip(
                 (r for r in array_rows if r["factor"] == 1), ("7681, residue", "stage of 16 points of E29, 1-bit cells")))}
    for key, v in gates.items():
        log.info(f"{key}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E30_1_config.py", "E30_1_code_circuits.py", "E30_1_arrays.py", "E30_1_circuit.py",
                                "E30_1_outcomes.py")]
    files += [HERE.parent / d / f for d, f in (("E10.1", "E10_1_array.py"), ("E10.1", "E10_1_config.py"), ("E25", "E25_config.py"),
                                               ("E25", "E25_measured_devices.py"), ("E30", "E30_config.py"),
                                               ("E30", "E30_codes_and_checks.py"))]
    files += circuit.files() + sorted((ROOT / "src" / "pcm_ntt").glob("*.py"))
    files += [ROOT / r["netlist"] for r in implementation]
    files += [ROOT / f for f in (f"{C.E10_1_RUN}/per_transform.csv", f"{C.E26_1_RUN}/energy.csv", f"{C.E26_2_RUN}/energy.csv",
                                 f"{C.E27_2_RUN}/energy.csv", f"{C.E30_RUN}/outcomes.csv")]
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and not k.startswith("SMOKE")}, files,
                     {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
