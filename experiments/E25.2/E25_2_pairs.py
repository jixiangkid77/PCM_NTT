"""E25.2, second part: which pairs of events cancel, by geometry and calibration.

The run of E25_2_geometries.py counts how many transforms with exactly two events have a zero sum.
Here these transforms are taken again from the same seeds and every pair is sorted by position: in
one output line (two digits), in one digit and one slice (two rows), in one digit and two slices,
or neither. The table of the zero sums at two events is given for each calibration by itself.

Usage:  python experiments/E25.2/E25_2_pairs.py --run results/E25.2/<run>
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E25")]
import E25_2_config as C  # noqa: E402
import E25_config  # noqa: E402
from E25_2_geometries import Q, calibration, clusters, fmt  # noqa: E402
from E25_measured_devices import OMEGA, TIMES, deviations  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import stage_matrix  # noqa: E402

KINDS = ("one line", "one digit and slice", "one digit, two slices", "neither")


def pairs_of_case(args):
    """Pairs of the transforms with two events of one case, by instance and kind: all, those that cancel, and those of
    one level each in opposite directions."""
    (cell_bits, digit_bits, name, rows, how), two = args             # two: such transforms by instance and time
    model = TraceModel(stage_matrix(rows, Q, OMEGA, C.N), Q, cell_bits, digit_bits)
    cal, out = calibration(name, cell_bits), np.zeros((3, len(two), len(KINDS)), dtype=np.int64)
    tag = [C.SEED, E25_config.MODELS.index(name), cell_bits, rows, C.PART]
    for k in np.nonzero(two.any(axis=1))[0]:
        rng = np.random.default_rng(tag + [int(k)])
        D = deviations(model, name, cell_bits, cal, rng, how, np.random.default_rng(tag + [int(k), 7]))
        for j in range(len(TIMES)):
            for start in range(0, C.BATCH, 512):                     # the inputs are drawn for every time, to stay in step
                size = min(512, C.BATCH - start)
                x = rng.integers(0, Q, (rows, size))
                if not two[k, j]:
                    continue
                col, row, s, d, lev = model.run(D[j], x)
                m = np.nonzero(np.bincount(col, minlength=size)[col] == 2)[0]
                m = m[np.argsort(col[m], kind="stable")]
                a, b = m[0::2], m[1::2]
                v = model.values(s, d, lev)
                same_digit, same_slice = d[a] == d[b], s[a] == s[b]
                kind = np.where((row[a] == row[b]) & same_slice, 0, np.where(same_digit & same_slice, 1, np.where(same_digit, 2, 3)))
                cancel, opposite = (v[a] + v[b]) % Q == 0, (lev[a] == -lev[b]) & (np.abs(lev[a]) == 1)
                for i, take in enumerate((np.ones(len(a), dtype=bool), cancel, opposite)):
                    out[i, k] += np.bincount(kind[take], minlength=len(KINDS))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    run = Path(ap.parse_args().run).resolve()
    log = runs.get_logger("E25.2", f"{run.name}_pairs")
    log.info(f"E25.2 pairs of events, run {run.name}")
    with np.load(run / "records" / "cases.npz") as z:
        data = {}
        for w, d in ((w, d) for w in C.CELL_BITS for d in C.DIGIT_BITS):
            for m in C.DEVICES:
                for n in C.ROWS:
                    for c, how in enumerate(C.CALIBRATIONS):
                        stem = f"{w}_{d}_{m}_{n}_{c}__"
                        data[w, d, m, n, how] = {k: z[stem + k][:, :, 2] for k in ("n", "zeros", "by_uniform", "by_digit")}
    todo = {k: v for k, v in data.items() if v["n"].any()}
    with ProcessPoolExecutor(2) as ex:
        found = dict(zip(todo, ex.map(pairs_of_case, [(k, v["n"].astype(np.int64)) for k, v in todo.items()])))
    ok = all(np.array_equal(found[k][i].sum(1), v[x].sum(1)) for k, v in todo.items() for i, x in enumerate(("n", "zeros")))
    log.info(f"{len(todo)} cases with transforms of two events; their numbers and their zero sums equal the records: {ok}")
    zero_sums, pairs = [], []
    for n in C.ROWS:
        for w in C.CELL_BITS:
            for d in C.DIGIT_BITS:
                for how in C.CALIBRATIONS:
                    items = [(k, v) for k, v in todo.items() if (k[0], k[1], k[3], k[4]) == (w, d, n, how)]
                    if not items:
                        continue
                    label = {"cell_bits": w, "digit_bits": d, "rows": n, "calibration": how.split(", ")[1]}
                    t, z, uniform, digit = (clusters([(k, v[x].sum(1)) for k, v in items])
                                            for x in ("n", "zeros", "by_uniform", "by_digit"))
                    share, lo, hi = ratio_bootstrap(z, t)
                    ratio = ratio_bootstrap(z, digit) if digit.sum() >= C.SMALLEST_LAW else (np.nan,) * 3
                    e = exact_interval(int(z.sum()), int(t.sum()))
                    enough = digit.sum() >= C.SMALLEST_LAW
                    zero_sums.append({**label, "transforms": int(t.sum()), "zero_sums": int(z.sum()),
                                      "instances_with_zero_sums": int(np.count_nonzero(z)), "share_times_q": fmt(share * Q),
                                      "lo": fmt(lo * Q), "hi": fmt(hi * Q), "closed_form_times_q": fmt(uniform.sum() / t.sum() * Q),
                                      "digit_law_times_q": fmt(digit.sum() / t.sum() * Q),
                                      **dict(zip(("over_digit_law", "over_digit_law_lo", "over_digit_law_hi"), map(fmt, ratio))),
                                      "count_lo": fmt(e[0] * t.sum() / digit.sum()) if enough else "",
                                      "count_hi": fmt(e[1] * t.sum() / digit.sum()) if enough else ""})
                    total, cancel, opposite = sum(found[k].sum(axis=1) for k, _ in items)
                    for i, kind in enumerate(KINDS):
                        pairs.append({**label, "pair": kind, "pairs": int(total[i]), "share": fmt(total[i] / total.sum(), 4),
                                      "opposite_by_one_level": int(opposite[i]), "cancelling": int(cancel[i]),
                                      "share_of_the_zero_sums": fmt(cancel[i] / cancel.sum(), 4) if cancel.sum() else ""})
    report.table(run, "two_events_by_calibration", zero_sums, log)
    report.table(run, "pairs", pairs, log)
    log.info(f"R0_same_transforms_with_two_events: {'PASS' if ok else 'FAIL'}")
    np.savez_compressed(run / "records" / "pairs.npz", **{"_".join(map(str, (*k[:4], C.CALIBRATIONS.index(k[4])))): v
                                                          for k, v in found.items()})
    files = [HERE / n for n in ("E25_2_config.py", "E25_2_geometries.py", "E25_2_pairs.py")]
    files += [HERE.parent / "E25" / n for n in ("E25_config.py", "E25_g1_aihwkit.py", "E25_measured_devices.py")]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py")) + sorted((runs.ROOT / "third_party").rglob("*.py"))
    (run / "config_pairs.json").write_text(runs.json.dumps({"files": {runs.rel(f): runs.sha256(f) for f in files},
                                                            "gates": {"R0_same_transforms_with_two_events": bool(ok)}}, indent=2) + "\n",
                                           encoding="utf-8")
    log.info("done")


if __name__ == "__main__":
    main()
