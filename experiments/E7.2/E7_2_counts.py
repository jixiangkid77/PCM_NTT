"""E7.2, second part: the misses of one reference for digits of 8 bits, counted.

An input of 13 bits has two digits of 8 bits, and the upper one holds 5 bits: at the times of E7.2 nearly
all events come from the lower one. The law of the digits is then no more than a count over its inputs, and
the law of the lines leaves out that all lines see the same digit. So the number of events from which the
misses are no more than 10 % above 1/q is taken here from the count alone, with the instances of the first part and
262 144 inputs for each instance and drift scale. --again repeats the last scale of the cells of 4 bits, where
the first count was low, with other inputs, four times as many, and adds a scale above it.

Usage:  python experiments/E7.2/E7_2_counts.py --run results/E7.2/<run> [--again] [--smoke]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E7_2_config as C  # noqa: E402
from E7_2_convergence_on_devices import N, Q, W, boundary, levels, scales  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402


AGAIN = {"cell_bits": 4, "means": [640, 900], "inputs": 1048576, "seed": 723}


def one_instance(args):
    c, k, out, wanted, inputs, seed, name = args
    path = Path(out) / f"{name}_{c}_{k:03d}.npz"
    if path.exists():
        return
    model = TraceModel(W, Q, c, 8)
    z = [np.random.default_rng([C.FIRST_SEED, c, 8, k, s]).standard_normal(w.shape) for s, w in enumerate(model.slices)]
    T = len(wanted)
    r = {**{x: np.zeros(T, dtype=np.int64) for x in ("events", "upper_digit", "with_events", "wrong")}, "missed": np.zeros((T, 2), dtype=np.int64)}
    for j, scale in enumerate(scales(model, wanted)):
        D, rng = [w * np.expm1(-scale * v) for w, v in zip(model.slices, z)], np.random.default_rng([seed, c, k, j])
        for _ in range(0, inputs, C.CHUNK):
            K, e = np.zeros(C.CHUNK, dtype=np.int64), np.zeros((N, C.CHUNK), dtype=np.int64)
            for s, d, level in levels(model, D, rng.integers(0, Q, (N, C.CHUNK))):
                if level.any():
                    n = np.count_nonzero(level, axis=0)
                    K += n
                    r["upper_digit"][j] += n.sum() * d
                    e += level * int(model.weight[s, d])
            even, odd = e[::2].sum(axis=0), e[1::2].sum(axis=0)
            bad = (e % Q != 0).any(axis=0)
            r["events"][j] += K.sum()
            r["with_events"][j] += np.count_nonzero(K)
            r["wrong"][j] += bad.sum()
            r["missed"][j] += (bad & ((even + odd) % Q == 0)).sum(), (bad & ((even - odd) % Q == 0)).sum()
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **r)
    tmp.rename(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--again", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir = Path(a.run).resolve()
    log = runs.get_logger("E7.2", run_dir.name)
    plan, inputs, seed = C.COUNT_MEANS, C.COUNT_INPUTS, C.COUNT_SEED
    name, table = "count", "counts_digits_of_8_bits"
    if a.again:
        plan, inputs, seed = {AGAIN["cell_bits"]: AGAIN["means"]}, C.COUNT_INPUTS if a.smoke else AGAIN["inputs"], AGAIN["seed"]
        name, table = "again", "counts_again"
    log.info(f"E7.2, digits of 8 bits counted with {inputs} inputs, seed {seed}, run {run_dir.name}")
    part = run_dir / "partial"
    with ProcessPoolExecutor(2) as ex:
        list(ex.map(one_instance, [(c, k, str(part), plan[c], inputs, seed, name) for c in plan for k in range(C.INSTANCES)]))
    rows, rec = [], {}
    for c in plan:
        got = [dict(np.load(part / f"{name}_{c}_{k:03d}.npz")) for k in range(C.INSTANCES)]
        r = {n: np.array([x[n] for x in got]) for n in got[0]}
        rec.update({f"{c}__{n}": v for n, v in r.items()})
        mean = r["events"].sum(axis=0) / C.INSTANCES / inputs
        share = r["missed"].sum(axis=(0, 2)) / 2 / r["with_events"].sum(axis=0) * Q
        v, sign = boundary(mean, np.maximum(share - 1, 1e-6), 0.10)              # more than 10 % above 1/q
        for j, s in enumerate(scales(TraceModel(W, Q, c, 8), plan[c])):
            m, n = r["missed"][:, j], r["with_events"][:, j]
            p, x = ratio_bootstrap(m.sum(axis=1), 2 * n), exact_interval(int(m.sum()), int(2 * n.sum()))
            each = m.sum(axis=1) / 2 / n * Q
            rows.append({"cell_bits": c, "digit_bits": 8, "drift_scale": s, "mean_events": f"{mean[j]:.4g}", "with_events": int(n.sum()),
                         "events_of_the_upper_digit": int(r["upper_digit"][:, j].sum()), "missed_by_s0": int(m[:, 0].sum()), "missed_by_s128": int(m[:, 1].sum()),
                         "times_q": f"{p[0] * Q:.3f}", "lo": f"{p[1] * Q:.3f}", "hi": f"{p[2] * Q:.3f}", "exact_lo": f"{x[0] * Q:.3f}",
                         "exact_hi": f"{x[1] * Q:.3f}", "smallest_instance": f"{each.min():.2f}", "largest_instance": f"{each.max():.2f}",
                         "counting_error_of_an_instance": f"{(Q / 2 / n.mean()) ** 0.5:.2f}", "boundary_10%": f"{sign}{v:.3g}" if j == 0 else ""})
    report.table(run_dir, table, rows, log)
    np.savez_compressed(run_dir / "records" / ("again.npz" if a.again else "counts.npz"), **rec)
    log.info("done")


if __name__ == "__main__":
    main()
