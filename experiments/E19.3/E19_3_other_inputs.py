"""E19.3: does the law of the lines predict the misses of inputs it has not seen?

In E19.2 every output line gives its value with its own chance, and the chances were counted in the
same transforms as the misses. Here the chances come from one set of inputs and the misses from
another, for the geometry of E19.2 and for the one of the paper, and besides s_0 the reference
s_128 is predicted from the same chances, whose factors are 1 and -1.

Usage:  python experiments/E19.3/E19_3_other_inputs.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E19.2")]
import E19_3_config as C  # noqa: E402
from E19_2_each_configuration import W, stratum  # noqa: E402
from E19_2_early_values import events_of, law_of_the_lines  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402

N, Q, REFS = C.N, C.Q, ("s0", "s128")
NAMES = list(C.CASES)


def lines_and_errors(model, D, rng, batch):
    """The wrong lines of a batch by value and output, the number of events and the error of every transform."""
    lines, K, e = {}, np.zeros(batch, dtype=np.int64), np.zeros((N, batch), dtype=np.int64)
    for start in range(0, batch, C.CHUNK):
        part = slice(start, min(start + C.CHUNK, batch))
        x = rng.integers(0, Q, (N, part.stop - part.start))
        for i, (_, weight, level) in enumerate(events_of(model, D, x)):
            K[part] += (level != 0).sum(axis=0)
            e[:, part] += level * weight
            for n in np.unique(level[level != 0]):
                lines[i, int(n) * weight % Q] = lines.get((i, int(n) * weight % Q), 0) + (level == n).sum(axis=1)
    return lines, K, e


def chances(lines, batch, reference):
    """{value as the reference sees it: chances of the lines that give it}; s_128 sees the odd outputs with the other sign."""
    out = {}
    for (_, value), c in lines.items():
        for side in range(2):
            v = value if side == 0 or reference == "s0" else -value % Q
            p = c[side::2]
            if p.any():
                out.setdefault(v, []).extend(p[p > 0] / batch)
    return out


def one_instance(args):
    name, k, out = args
    path = Path(out) / f"{NAMES.index(name)}_{k:03d}.npz"
    if path.exists():
        return
    times, first, second = C.CASES[name]
    model, S, T = TraceModel(W, Q, *C.GEOMETRY[name]), len(C.K_STRATA), len(times)
    r = {"wrong": np.zeros((T, S), dtype=np.int64), "missed": np.zeros((T, S, 2), dtype=np.int64), "law": np.zeros((T, S, 2)),
         "law_same_inputs": np.zeros((T, S, 2)), "events": np.zeros((T, 2), dtype=np.int64), "lines": np.zeros((T, 2), dtype=np.int64)}
    nu = model.instance(C.FIRST_SEED + k)
    for j, tau in enumerate(times):
        D = model.residuals(nu, float(tau))
        rng = [np.random.default_rng([C.INPUT_SEED, NAMES.index(name), k, j, side]) for side in range(2)]
        a, K, _ = lines_and_errors(model, D, rng[0], first)
        r["events"][j, 0], r["lines"][j, 0] = K.sum(), sum((c > 0).sum() for c in a.values())
        b, K, e = lines_and_errors(model, D, rng[1], second)
        r["events"][j, 1], r["lines"][j, 1] = K.sum(), sum((c > 0).sum() for c in b.values())
        bad, at = (e % Q != 0).any(axis=0), stratum(np.maximum(K, 1), C.K_STRATA)
        sums = (e.sum(axis=0) % Q, (e[::2].sum(axis=0) - e[1::2].sum(axis=0)) % Q)
        r["wrong"][j] = np.bincount(at[bad], minlength=S)
        few = bad & (K <= C.K_MAX)
        for i, ref in enumerate(REFS):
            r["missed"][j, :, i] = np.bincount(at[bad & (sums[i] == 0)], minlength=S)
            if few.any():
                for what, lines, size in (("law", a, first), ("law_same_inputs", b, second)):
                    p = chances(lines, size, ref)
                    if p:
                        r[what][j, :, i] = np.bincount(at[few], law_of_the_lines(p, K[few]), minlength=S)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **r)
    tmp.rename(path)


def row_of(r, j, a, i):
    """Count and laws over the times j, the classes of K a and the references i."""
    n = r["wrong"][:, j][:, :, a].sum(axis=(1, 2)) * len(i)
    c, law, same = (r[k][:, j][:, :, a][..., i].sum(axis=(1, 2, 3)) for k in ("missed", "law", "law_same_inputs"))
    if not n.sum():
        return None
    if a == [0]:                                                       # one event: no sum of 0, which the law gives up to rounding
        law, same = np.zeros(len(n)), np.zeros(len(n))
    p = ratio_bootstrap(c, law) if law.sum() else (np.nan,) * 3
    q, text = exact_interval(int(c.sum()), int(n.sum())), lambda v: f"{v:.4f}" if np.isfinite(v) else ""
    return {"wrong_outputs": int(n.sum()) // len(i), "missed": int(c.sum()), "times_q": f"{c.sum() / n.sum() * Q:.3f}",
            "exact_lo": f"{q[0] * Q:.3f}", "exact_hi": f"{q[1] * Q:.3f}", "law_times_q": f"{law.sum() / n.sum() * Q:.3f}",
            "predicted": f"{law.sum():.1f}", "count_over_law": text(p[0]), "lo": text(p[1]), "hi": text(p[2]),
            "count_over_law_of_the_same_inputs": text(c.sum() / same.sum() if same.sum() else np.nan)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E19.3", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E19.3", stamp)
    log.info(f"E19.3 run {stamp}: the law of the lines with chances from other inputs")
    for d in ("partial", "records"):
        (run_dir / d).mkdir(exist_ok=True)
    part = run_dir / "partial"
    jobs = [(c, k, str(part)) for c in NAMES for k in range(C.INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(one_instance, jobs), 1):
            if n % 16 == 0:
                log.info(f"instances done: {n} of {len(jobs)}")
    rec, by_k, by_time, total = {}, [], [], []
    compared = [i for i, (lo, _) in enumerate(C.K_STRATA) if lo <= C.K_MAX]
    names = [str(lo) if lo == hi else f"{lo}-{hi}" for lo, hi in C.K_STRATA]
    for c, name in enumerate(NAMES):
        got = [dict(np.load(part / f"{c}_{k:03d}.npz")) for k in range(C.INSTANCES)]
        r = {n: np.array([g[n] for g in got]) for n in got[0]}
        rec.update({f"{c}_{n}": v for n, v in r.items()})
        times = C.CASES[name][0]
        for i, ref in enumerate(REFS):
            for s in compared:
                row = row_of(r, list(range(len(times))), [s], [i])
                if row:
                    by_k.append({"case": name, "reference": ref, "K": names[s], **row})
            for j, tau in enumerate(times):
                row = row_of(r, [j], compared, [i])
                if row:
                    mean = r["events"][:, j, 1].sum() / C.INSTANCES / C.CASES[name][2]
                    by_time.append({"case": name, "reference": ref, "time_t0": tau, "events_per_transform": f"{mean:.4g}",
                                    "lines_with_events": f"{r['lines'][:, j, 1].mean():.1f}", **row})
            total.append({"case": name, "reference": ref, **row_of(r, list(range(len(times))), compared, [i])})
        total.append({"case": name, "reference": "both", **row_of(r, list(range(len(times))), compared, [0, 1])})
        log.info(f"{name}: wrong outputs with more than {C.K_MAX} events, not compared: {r['wrong'][:, :, compared[-1] + 1:].sum()}, "
                 f"missed {r['missed'][:, :, compared[-1] + 1:].sum()}")
    report.table(run_dir, "by_events", by_k, log)
    report.table(run_dir, "by_time", by_time, log)
    report.table(run_dir, "total", total, log)
    np.savez_compressed(run_dir / "records" / "counts.npz", **rec)
    both = [float(t["count_over_law"]) for t in total if t["reference"] == "both"]
    gates = {"G1_the_law_predicts_the_count": all(C.G1_RANGE[0] <= v <= C.G1_RANGE[1] for v in both)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E19_3_config.py", "E19_3_other_inputs.py")]
    files += [HERE.parent / "E19.2" / f for f in ("E19_2_config.py", "E19_2_each_configuration.py", "E19_2_early_values.py")]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
