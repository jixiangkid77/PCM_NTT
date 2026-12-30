"""E31.3: do arrays of 4 rows bear another temperature, and how well must their reference cells follow it?

In E31.2 arrays of 4 rows deliver nearly every product without a calibration of their lines, one year
after programming, at 25 degrees C. Here the same arrays are read at 0 to 85 degrees C. One offset
and one gain for the whole array come from 64 reference cells of each level that stand beside it, at
its temperature or a few kelvin off, or from their means at 25 degrees C, or from the population.
Beside this stand the arrays whose lines were fitted once, at 25 degrees C.

Usage:  python experiments/E31.3/E31_3_temperature.py [--smoke]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)] + [str(HERE.parent / d) for d in ("E31.2", "E31.1", "E31", "E25")]
import E31_1_config as P  # noqa: E402
import E31_2_fits as F2  # noqa: E402
import E31_3_config as C  # noqa: E402
from E31_2_reference_cells import CHECKS, E31_1_TIMES, TIMES, arrays, calibration, reference_cells  # noqa: E402
from E31_1_measured_errors import OMEGA, OUTCOME, CountingModel, fit_lines, warmer  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.decoders import Decoders, outcomes  # noqa: E402
from pcm_ntt.half_turn import without_half_turn  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.transform import stage_matrix  # noqa: E402

E31_2_RUN = "results/E31.2/20261230_0029"


def one_instance(args):
    device, k = args
    q, rows, d = C.Q, C.ROWS, C.DEVICES.index(device)
    model = CountingModel(stage_matrix(rows, q, OMEGA, C.N), q, C.CELL_BITS, 1)
    dec, inA = Decoders(rows, q, pow(OMEGA, C.N // rows, q)), np.zeros(q, dtype=bool)
    inA[alphabet(C.CELL_BITS, 1, q)] = True
    G, xi, lo, hi = arrays(model, device, rows, k)                     # cells, their read noise and activation energies as in E31.2
    ref, ref_xi = reference_cells(device, rows, k)
    nothing, inputs, fits = [np.zeros(rows) for _ in range(model.Kw)], {}, {}
    n = len(C.CASES)
    rec = {"events": np.zeros(n, dtype=np.int64), "wrong": np.zeros(n, dtype=np.int64), "gain": np.full(n, np.nan),
           "outcomes": np.zeros((n, len(CHECKS), 6), dtype=np.int64)}
    for i, (lines, cal_at, read_at, kelvin, apart, how) in enumerate(C.CASES):
        b = C.TIMES[read_at]
        if b not in inputs:
            j = E31_1_TIMES.index(TIMES[b]) if TIMES[b] in E31_1_TIMES else 10 + b
            x = np.random.default_rng([P.INPUT_SEED, rows, d, k, j]).integers(0, q, (rows, C.BATCH))
            inputs[b] = x, model.sums([x] * model.Kw)
        x, right = inputs[b]
        warm = [g * warmer(kelvin, z) for g, z in zip(G["new"][b], xi)]
        there = 0.0 if how.endswith("25 degrees C") else kelvin + apart
        low, high = (ref["new"][b][:, :C.CELLS] * warmer(there, ref_xi[:, :C.CELLS])).mean(axis=1)
        if how == "population":
            low, high = lo[b] * warmer(kelvin), hi[b] * warmer(kelvin)
        if lines == "no fit":
            rec["gain"][i] = (high - low) / ((hi[b] - lo[b]) * warmer(kelvin))
            D = [(g - low) / (high - low) - w for g, w in zip(warm, model.slices)]
        else:                                                          # every line fitted to one read of its cells at 25 degrees C
            a = C.TIMES[cal_at]
            if a not in fits:
                fits[a] = [fit_lines(g, w, np.ones(w.shape, dtype=bool), lo[a], hi[a], 1) for g, w in zip(G["kept"][a], model.slices)]
            factor = high / ref["kept"][a][1, :C.CELLS].mean()
            rec["gain"][i] = factor / (hi[b] / hi[a] * warmer(kelvin))
            D = [(g / factor - start[:, None]) / gain[:, None] - w for g, w, (start, gain) in zip(warm, model.slices, fits[a])]
        e, count = model.errors_with(D, [x] * model.Kw, right, nothing, 0.0, None, inA)
        S = dec.syndromes(e, 4)
        rec["events"][i], rec["wrong"][i] = count[0], e.any(axis=0).sum()
        for c, found in enumerate((dec.decide(S[:3]), without_half_turn(S, *dec.decide(S, "peterson", None, inA)))):
            rec["outcomes"][i, c] = np.bincount(outcomes(e, *found, q), minlength=6)
    return rec


def same_as_e31_2(rec, log):
    """R0: the cases at 25 degrees C that E31.2 has too, array by array."""
    ok, n = True, 0
    how_there = {"reference cells": f"{C.CELLS} reference cells of each level", "population": "population"}
    with np.load(runs.ROOT / E31_2_RUN / "records" / "fits.npz") as z:
        for device in C.DEVICES:
            for i, (lines, a, b, kelvin, apart, how) in enumerate(C.CASES):
                case = ("no fit", "", b, how_there.get(how)) if lines == "no fit" else ("one read", a, b, f"{C.CELLS} reference cells")
                if kelvin or apart or case not in F2.CASES:
                    continue
                for name in ("events", "wrong", "outcomes"):
                    mine, theirs = rec[f"{device}_{name}"][:, i], z[f"{C.ROWS}_{device}_{name}"][:, F2.CASES.index(case)]
                    same = min(len(mine), len(theirs))
                    ok &= np.array_equal(mine[:same], theirs[:same])
                n += 1
    log.info(f"R0 {n} cases of E31.2 at 25 degrees C, every array: events, wrong products and outcomes equal: {bool(ok)}")
    return bool(ok) and n > 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E31.3", "_smoke" if a.smoke else "")
    log = runs.get_logger("E31.3", stamp)
    log.info(f"E31.3 run {stamp}: arrays of {C.ROWS} rows at other temperatures")
    (run_dir / "records").mkdir(exist_ok=True)
    rec, rows = {}, []
    with ProcessPoolExecutor(2) as ex:
        for device in C.DEVICES:
            got = list(ex.map(one_instance, [(device, k) for k in range(C.INSTANCES)], chunksize=2))
            rec.update({f"{device}_{name}": np.array([g[name] for g in got]) for name in got[0]})
            log.info(f"done: {device}")
    per, size = np.full(C.INSTANCES, C.BATCH, dtype=float), C.INSTANCES * C.BATCH
    for device in C.DEVICES:
        for i, (lines, cal_at, read_at, kelvin, apart, how) in enumerate(C.CASES):
            g = rec[f"{device}_gain"][:, i]
            row = {"device": device, "lines": lines, "calibrated": cal_at or "no", "read": read_at, "kelvin": f"{kelvin:g}",
                   "reference_cells_apart_K": f"{apart:g}", "offset_and_gain": how, "gain_over_known_mean": f"{g.mean():.4f}",
                   "gain_over_known_rms_error": f"{np.sqrt(((g - 1) ** 2).mean()):.4f}", "products": size,
                   "events_per_product": f"{rec[f'{device}_events'][:, i].sum() / size:.4g}",
                   "wrong_share": f"{rec[f'{device}_wrong'][:, i].sum() / size:.4f}"}
            for c, check in enumerate(CHECKS):
                o = rec[f"{device}_outcomes"][:, i, c]
                p, lo, hi = ratio_bootstrap(o[:, 0] + o[:, 1], per)
                s = dict(zip(OUTCOME, o.sum(axis=0)))
                row.update({f"{check}_delivered_right": f"{p:.4f}", f"{check}_lo": f"{lo:.4f}", f"{check}_hi": f"{hi:.4f}",
                            f"{check}_silent": int(s["silent"]), f"{check}_wrong_repair": int(s["wrong_repair"])})
            o = rec[f"{device}_outcomes"][:, i, 1]
            row["arrays_below_half"] = int(((o[:, 0] + o[:, 1]) < C.BATCH / 2).sum())
            rows.append(row)
    report.table(run_dir, "temperature", rows, log)
    np.savez_compressed(run_dir / "records" / "arrays.npz", **rec)
    wrong = sum(int(v.sum()) for name, v in rec.items() if name.endswith("_wrong"))
    log.info(f"{sum(r['products'] for r in rows)} products, {wrong} of them wrong; one-sided 95 % limit for a count of 0 among them:"
             f" {exact_interval(0, wrong)[1]:.1e}")
    find = {(r["device"], r["read"], r["kelvin"]): float(r["rule_7_delivered_right"]) for r in rows
            if (r["lines"], r["offset_and_gain"], r["reference_cells_apart_K"]) == ("no fit", "reference cells", "0")}
    change = {key: v - find[key[:2] + ("0",)] for key, v in find.items()}
    log.info(f"reference cells beside the array, 0 to 85 degrees C against 25: {min(change.values()):+.4f} to {max(change.values()):+.4f}")
    gates = {"R0_cases_of_E31_2": same_as_e31_2(rec, log),
             "G1_nothing_wrong_passes_four_references": all(r["rule_7_silent"] == 0 and r["rule_7_wrong_repair"] == 0 for r in rows),
             "G2_the_temperature_costs_little": max(abs(v) for v in change.values()) < C.G2_CHANGE}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E31_3_config.py", "E31_3_temperature.py")]
    files += [HERE.parent / d / f for d, f in (
        ("E31.2", "E31_2_config.py"), ("E31.2", "E31_2_reference_cells.py"), ("E31.2", "E31_2_fits.py"),
        ("E31.1", "E31_1_config.py"), ("E31.1", "E31_1_measured_errors.py"), ("E31", "E31_config.py"), ("E31", "E31_other_errors.py"),
        ("E25", "E25_config.py"), ("E25", "E25_measured_devices.py"))]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
