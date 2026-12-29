"""E31.2, second part: what the read noise in the calibration itself costs, on 16, 8 and 4 rows.

In the first part a line is fitted to one read of its cells, so the fit carries the noise of that read.
A calibration that averages many reads carries less. Here the fit has the noise of one read or none,
the limit of many reads whose noise is independent, and the read after it has a noise of its own.
Arrays of 4 rows are added, the stages of 4 points of E29, and arrays without a fit of their lines.

Usage:  python experiments/E31.2/E31_2_fits.py --run results/E31.2/<run> [--smoke]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)] + [str(HERE.parent / d) for d in ("E31.1", "E31", "E25")]
import E31_1_config as P  # noqa: E402
import E31_2_config as C  # noqa: E402
from E31_2_reference_cells import CHECKS, E31_1_TIMES, TIMES, calibration, reads  # noqa: E402
from E31_1_measured_errors import OMEGA, OUTCOME, CountingModel, fit_lines  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.decoders import Decoders, outcomes  # noqa: E402
from pcm_ntt.devices import MODELS  # noqa: E402
from pcm_ntt.half_turn import without_half_turn  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.transform import stage_matrix  # noqa: E402

ROWS, CELLS = [16, 8, 4], 64
FITS = ["one read", "no noise"]
SAME, LATER = ["0", "1 day", "1 year"], [("0", "1 day"), ("1 day", "30 days"), ("1 day", "1 year")]
CASES = [(f, t, t, "none") for t in SAME for f in FITS]
CASES += [(f, a, b, how) for a, b in LATER for f in FITS for how in (f"{CELLS} reference cells", "known")]
CASES += [("no fit", "", t, how) for t in C.TIMES for how in (f"{CELLS} reference cells of each level", "population")]


class Given:
    """Draws that are handed out in the order in which `reads` asks for them; nought when there are none left."""

    def __init__(self, *draws):
        self.draws = list(draws)

    def standard_normal(self, shape):
        return self.draws.pop(0) if self.draws else np.zeros(shape)


def three_reads(device, target, rng, rng_new):
    """Conductances at every time with the read noise of E25, with a draw of its own and without noise."""
    program, drift, eta = (rng.standard_normal(target.shape) for _ in range(3))
    kept, new = reads(MODELS[device], target, Given(program, drift, eta), rng_new)
    return {"one read": kept, "new": new, "no noise": reads(MODELS[device], target, Given(program, drift), Given())[0]}


def one_instance(args):
    rows, device, k = args
    q, d = C.Q, C.DEVICES.index(device)
    model = CountingModel(stage_matrix(rows, q, OMEGA, C.N), q, C.CELL_BITS, 1)
    dec, inA = Decoders(rows, q, pow(OMEGA, C.N // rows, q)), np.zeros(q, dtype=bool)
    inA[alphabet(C.CELL_BITS, 1, q)] = True
    rng, rng_new = np.random.default_rng([P.SEED, P.CELLS, rows, d, k]), np.random.default_rng([C.SEED, 1, rows, d, k])
    slices = [three_reads(device, w.astype(float), rng, rng_new) for w in model.slices]
    G = {name: [[s[name][j] for s in slices] for j in range(len(TIMES))] for name in slices[0]}
    target = np.repeat(np.array([[0.0], [1.0]]), max(C.REFERENCE_CELLS), axis=1)
    ref = three_reads(device, target, np.random.default_rng([C.SEED, 2, rows, d, k]), np.random.default_rng([C.SEED, 3, rows, d, k]))
    lo, hi = ([m[i] for m in calibration(device, C.CELL_BITS)] for i in (0, 1))
    nothing, inputs, fits = [np.zeros(rows) for _ in range(model.Kw)], {}, {}
    rec = {"events": np.zeros(len(CASES), dtype=np.int64), "wrong": np.zeros(len(CASES), dtype=np.int64),
           "outcomes": np.zeros((len(CASES), len(CHECKS), 6), dtype=np.int64)}
    for i, (fit, cal_at, read_at, how) in enumerate(CASES):
        b = C.TIMES[read_at]
        if b not in inputs:
            j = E31_1_TIMES.index(TIMES[b]) if TIMES[b] in E31_1_TIMES else 10 + b
            x = np.random.default_rng([P.INPUT_SEED, rows, d, k, j]).integers(0, q, (rows, C.BATCH))
            inputs[b] = x, model.sums([x] * model.Kw)
        x, right = inputs[b]
        if fit == "no fit":
            low, high = (lo[b], hi[b]) if how == "population" else ref["new"][b][:, :CELLS].mean(axis=1)
            D = [(g - low) / (high - low) - w for g, w in zip(G["new"][b], model.slices)]
        else:
            a = C.TIMES[cal_at]
            if (fit, a) not in fits:
                fits[fit, a] = [fit_lines(g, w, np.ones(w.shape, dtype=bool), lo[a], hi[a], 1) for g, w in zip(G[fit][a], model.slices)]
            factor = {"none": 1.0, "known": hi[b] / hi[a]}.get(how)
            if factor is None:
                factor = ref["new"][b][1, :CELLS].mean() / ref[fit][a][1, :CELLS].mean()
            D = [(g / factor - start[:, None]) / gain[:, None] - w for g, w, (start, gain) in zip(G["new"][b], model.slices, fits[fit, a])]
        e, count = model.errors_with(D, [x] * model.Kw, right, nothing, 0.0, None, inA)
        S = dec.syndromes(e, 4)
        rec["events"][i], rec["wrong"][i] = count[0], e.any(axis=0).sum()
        for c, found in enumerate((dec.decide(S[:3]), without_half_turn(S, *dec.decide(S, "peterson", None, inA)))):
            rec["outcomes"][i, c] = np.bincount(outcomes(e, *found, q), minlength=6)
    return rec


def same_as_first_part(run_dir, rec, log):
    """R0: the cases that both parts have, instance by instance, on 16 and 8 rows."""
    ok, n = True, 0
    with np.load(run_dir / "records" / "instances.npz") as z:
        for rows in C.ROWS:
            for device in C.DEVICES:
                for i, (fit, a, b, how) in enumerate(CASES):
                    case = (a, b, 0.0, "new", how)
                    if fit == "no noise" or case not in C.CASES:
                        continue
                    for name in ("events", "wrong", "outcomes"):
                        mine = rec[f"{rows}_{device}_{name}"][:, i]
                        ok &= np.array_equal(mine, z[f"{rows}_{device}_{name}"][:len(mine), C.CASES.index(case)])
                    n += 1
    log.info(f"R0 {n} cases of the first part, every instance: events, wrong products and outcomes equal: {bool(ok)}")
    return bool(ok)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    run_dir, n = Path(a.run).resolve(), 4 if a.smoke else C.INSTANCES
    log = runs.get_logger("E31.2", run_dir.name + "_fits" + ("_smoke" if a.smoke else ""))
    log.info(f"E31.2 read noise in the calibration, run {run_dir.name}")
    rec, rows = {}, []
    with ProcessPoolExecutor(2) as ex:
        for r in ROWS:
            for device in C.DEVICES:
                got = list(ex.map(one_instance, [(r, device, k) for k in range(n)], chunksize=2))
                rec.update({f"{r}_{device}_{name}": np.array([g[name] for g in got]) for name in got[0]})
                log.info(f"done: {r} rows, {device}")
    per = np.full(n, C.BATCH, dtype=float)
    for r in ROWS:
        for device in C.DEVICES:
            for i, (fit, cal_at, read_at, how) in enumerate(CASES):
                size = n * C.BATCH
                row = {"rows": r, "device": device, "fit": fit, "lines_calibrated": cal_at or "no", "read": read_at, "factor": how,
                       "products": size, "events_per_product": f"{rec[f'{r}_{device}_events'][:, i].sum() / size:.4g}",
                       "wrong_share": f"{rec[f'{r}_{device}_wrong'][:, i].sum() / size:.4f}"}
                for c, check in enumerate(CHECKS):
                    o = rec[f"{r}_{device}_outcomes"][:, i, c]
                    p, lo, hi = ratio_bootstrap(o[:, 0] + o[:, 1], per)
                    s = dict(zip(OUTCOME, o.sum(axis=0)))
                    row.update({f"{check}_delivered_right": f"{p:.4f}", f"{check}_lo": f"{lo:.4f}", f"{check}_hi": f"{hi:.4f}",
                                f"{check}_silent": int(s["silent"]), f"{check}_wrong_repair": int(s["wrong_repair"])})
                rows.append(row)
    if a.smoke:
        for row in rows:
            log.info(str({k: row[k] for k in ("rows", "device", "fit", "lines_calibrated", "read", "factor", "rule_7_delivered_right")}))
        same_as_first_part(run_dir, rec, log)
        return
    report.table(run_dir, "fits", rows, log)
    np.savez_compressed(run_dir / "records" / "fits.npz", **rec)
    wrong = sum(int(v.sum()) for name, v in rec.items() if name.endswith("_wrong"))
    log.info(f"{sum(r['products'] for r in rows)} products, {wrong} of them wrong; one-sided 95 % limit for a count of 0 among them:"
             f" {exact_interval(0, wrong)[1]:.1e}")
    gates = {"R0_cases_of_the_first_part": same_as_first_part(run_dir, rec, log),
             "G1_nothing_wrong_passes_four_references": all(r["rule_7_silent"] == 0 and r["rule_7_wrong_repair"] == 0 for r in rows)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E31_2_config.py", "E31_2_reference_cells.py", "E31_2_fits.py")]
    files += [HERE.parent / d / f for d, f in (
        ("E31.1", "E31_1_config.py"), ("E31.1", "E31_1_measured_errors.py"), ("E31", "E31_config.py"), ("E31", "E31_other_errors.py"),
        ("E25", "E25_config.py"), ("E25", "E25_measured_devices.py"))]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    (run_dir / "config_fits.json").write_text(runs.json.dumps(
        {"config": {"rows": ROWS, "reference_cells": CELLS, "fits": FITS, "cases": CASES, "instances": n},
         "files": {runs.rel(f): runs.sha256(f) for f in files}, "gates": gates}, indent=2) + "\n", encoding="utf-8")
    log.info("done")


if __name__ == "__main__":
    main()
