"""E25.4: the zero sums of two events in the storage geometries of E7 when the read noise is new at every conversion.

E25.2 counts them on the fitted devices with one draw of the read noise for all conversions, E25.3 with a new
draw for every conversion but for cells and digits of one bit only. Here all sixteen geometries have the cells and
inputs of E25.2 and noise that is new at every conversion.

Usage:  python experiments/E25.4/E25_4_geometries_new_noise.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.special import ndtr

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)] + [str(HERE.parent / d) for d in ("E25.2", "E25.1", "E25", "E6.6", "E31.1", "E31")]
import E25_4_config as C  # noqa: E402
import E25_config  # noqa: E402
from E25_1_law_on_devices import independent_decisions  # noqa: E402
from E25_2_geometries import class_columns, closed_form, fmt, label  # noqa: E402
from E25_measured_devices import OMEGA, TIMES, calibration, deviations  # noqa: E402
from E31_1_measured_errors import fit_lines  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.devices import MODELS  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import stage_matrix  # noqa: E402

Q, KM = C.Q, C.K_MAX
calibration = lru_cache(None)(calibration)


def cases():
    return [(w, d, m, n, i) for w in C.CELL_BITS for d in C.DIGIT_BITS for m in C.DEVICES for n in C.ROWS for i in range(2)]


def cells(model, name, cal, rng, how):
    """Deviations without read noise, variance of the noise of a conversion for an input digit of 1, both in levels, and the
    deviations with the one draw of E25 (population): lists by time, lines by inputs."""
    dev, top, out = MODELS[name], (1 << model.cell_bits) - 1, ([[] for _ in TIMES], [[] for _ in TIMES], [[] for _ in TIMES])
    for w in model.slices:
        g = w / top
        gp = dev.program(g, rng.standard_normal(g.shape))
        nu, eta = dev.drift_nu(g, rng.standard_normal(g.shape)), rng.standard_normal(g.shape)
        for j, t in enumerate(TIMES):
            rel, lo, hi = (t + dev.t0_s) / dev.t0_s, cal[j][0], cal[j][top]
            G = dev.drifted(gp, nu, rel)
            size = np.abs(G) * dev.q_read(gp) * dev.read_factor(rel)
            start, gain = np.full(len(w), lo), np.full(len(w), hi - lo)
            if how == "two-point, per line":                           # the fit of E25 to the cells without noise
                start, gain = fit_lines(G, w, np.ones(w.shape, dtype=bool), lo, hi, top)
            out[0][j].append((G - start[:, None]) / gain[:, None] * top - w)
            out[1][j].append((size / gain[:, None] * top) ** 2)
            out[2][j].append((np.maximum(G + size * eta, 0) - lo) / (hi - lo) * top - w)
    return [[np.concatenate(v) for v in part] for part in out]


def chances(D, V, digit_bits, digits, rng):
    """{level: P(level) of every line in every digit}, from inputs drawn for this purpose."""
    x, L, p = rng.integers(0, Q, (D.shape[1], C.PATTERNS)), C.LARGEST_LEVEL, {}
    for d in range(digits):
        b = (x >> digit_bits * d & (1 << digit_bits) - 1).astype(np.float64)
        m, sd = D @ b, np.sqrt(V @ b ** 2)
        below = lambda edge: ndtr(np.divide(edge - m, sd, out=np.where(edge > m, 50.0, -50.0), where=sd > 0)).mean(axis=1)  # noqa: B023, E731
        edges = {v: below(v - 0.5) for v in range(-L + 1, L + 1)}
        for v in range(-L, L + 1):
            if v:
                p.setdefault(v, np.zeros((len(D), digits)))[:, d] = edges.get(v + 1, 1.0) - edges.get(v, 0.0)
    return p


def law_of_the_decisions(p, weights, digit_bits, k_max):
    """P(S_0 = 0 | K) for K up to k_max when every decision is wrong at its own chance, whatever the others do."""
    levels = list(p)
    P = np.array([p[v] for v in levels])                               # level, line, digit
    P = np.where(P > C.SMALLEST_CHANCE, P, 0)
    wrong = P.sum(axis=0)
    if not wrong.any():
        return np.full(k_max + 1, np.nan)
    at = np.nonzero(P)
    digit = np.array([pow(2, digit_bits * d, Q) for d in range(P.shape[2])])
    value = np.array(levels)[at[0]] * weights[at[1]] * digit[at[2]] % Q
    odds = P[at] / np.maximum(1 - wrong[at[1], at[2]], 1e-12)
    return independent_decisions(odds, value, at[1] * P.shape[2] + at[2], k_max)


def run_case(args):
    w, d, name, rows, i, out = args
    path = Path(out) / f"{w}_{d}_{name}_{rows}_{i}.npz"
    if path.exists():
        return
    model, T, B = TraceModel(stage_matrix(rows, Q, OMEGA, C.N), Q, w, d), len(TIMES), C.BATCH
    cal, weights = calibration(name, w), np.repeat([pow(2, w * s, Q) for s in range(model.Kw)], rows)
    r = {k: np.zeros((C.INSTANCES, T, *s)) for k, s in (("n", (KM + 2,)), ("zeros", (KM + 2,)), ("by_uniform", (KM + 2,)), ("by_decisions", (KM + 2,)),
                                                       ("K", ()), ("wrong", ()), ("misses", ()), ("with_law", ()), ("several", ()))}
    tag = [C.SEED, E25_config.MODELS.index(name), w, rows, C.PART]
    for k in range(C.INSTANCES):
        rng, noise = np.random.default_rng(tag + [k]), np.random.default_rng([C.NOISE_SEED, *tag[1:4], d, i, k])
        D, V, _ = cells(model, name, cal, rng, C.CALIBRATIONS[i])
        for j in range(T):
            K, e = np.zeros(B, dtype=np.int64), np.zeros((rows, B), dtype=np.int64)
            for start in range(0, B, C.BLOCK):                         # the inputs of E25.2
                size = min(C.BLOCK, B - start)
                x, at = rng.integers(0, Q, (rows, size)), slice(start, start + size)
                for g in range(model.Kx):
                    b = (x >> d * g & (1 << d) - 1).astype(np.float64)
                    level = np.rint(D[j] @ b + np.sqrt(V[j] @ b ** 2) * noise.standard_normal((len(D[j]), size))).astype(np.int64)
                    K[at] += np.count_nonzero(level, axis=0)
                    r["several"][k, j] += np.count_nonzero(np.abs(level) > 1)
                    e[:, at] += (level * (weights * pow(2, d * g, Q) % Q)[:, None]).reshape(model.Kw, rows, size).sum(axis=0)
            S, wrong, c = e.sum(axis=0) % Q, (e % Q).any(axis=0), np.minimum(K, KM + 1)
            r["n"][k, j], r["zeros"][k, j] = np.bincount(c, minlength=KM + 2), np.bincount(c[S == 0], minlength=KM + 2)
            r["K"][k, j], r["wrong"][k, j], r["misses"][k, j] = K.sum(), wrong.sum(), (wrong & (S == 0)).sum()
            n, k_max = r["n"][k, j], int(min(KM, K.max()))
            if not 0 < K.mean() <= C.LAW_TO or n[2:KM + 1].sum() < C.SMALLEST_COUNT:
                continue
            r["with_law"][k, j] = 1
            r["by_uniform"][k, j] = n * np.append(closed_form(w, d), 1 / Q)
            p = chances(D[j], V[j], d, model.Kx, np.random.default_rng([C.NOISE_SEED, *tag[1:4], d, i, k, j]))
            law = law_of_the_decisions(p, weights, d, k_max)
            r["by_decisions"][k, j, 2:k_max + 1] = np.where(n[2:k_max + 1] > 0, n[2:k_max + 1] * law[2:], 0)
            r["by_decisions"][k, j, KM + 1] = n[KM + 1] / Q
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **r)
    tmp.rename(path)


def same_cells(log):
    """R0: with the one draw of E25 put back the deviations are those of E25.2 and the generator stands where its inputs begin."""
    ok = True
    for w in C.CELL_BITS:
        for m in C.DEVICES:
            for n in C.ROWS:
                model, cal = TraceModel(stage_matrix(n, Q, OMEGA, C.N), Q, w, 1), calibration(m, w)
                for k in (0, C.INSTANCES - 1):
                    tag = [C.SEED, E25_config.MODELS.index(m), w, n, C.PART]
                    a, b = np.random.default_rng(tag + [k]), np.random.default_rng(tag + [k])
                    theirs, mine = deviations(model, m, w, cal, a, C.CALIBRATIONS[0], None), cells(model, m, cal, b, C.CALIBRATIONS[0])[2]
                    ok &= all(np.allclose(np.concatenate(x), y, rtol=0, atol=1e-12) for x, y in zip(theirs, mine)) and a.random() == b.random()
    log.info(f"R0 cells of E25.2 with its read noise put back, and the generator before the inputs: {'equal' if ok else 'DIFFERENT'}")
    return bool(ok)


def kept_noise():
    """The counts of E25.2 for the same cells and inputs with one draw of the noise."""
    run, out = report.latest("E25.2"), {}
    with np.load(run / "records" / "cases.npz") as z:
        for c in cases():
            out[c] = {x: z["_".join(map(str, c)) + f"__{x}"][:C.INSTANCES] for x in ("n", "zeros", "K", "with_law")}
    return run.name, out


def clusters(items):
    """Cases with the same cells (digit widths and calibrations) stay together."""
    groups = {}
    for (w, _, m, n, _), v in items:
        groups[w, m, n] = groups.get((w, m, n), 0) + v
    return np.concatenate(list(groups.values()))


def zero_sums(data, before):
    rows = []
    groups = [((w, d), n) for n in C.ROWS for w in C.CELL_BITS for d in C.DIGIT_BITS] + [(None, n) for n in C.ROWS]
    for g, n in groups:
        items = [(k, v) for k, v in data.items() if k[3] == n and (g is None or k[:2] == g)]
        get = {x: clusters([(k, (v[x] * v["with_law"][..., None]).sum(axis=1)) for k, v in items]) for x in ("n", "zeros", "by_uniform", "by_decisions")}
        old = {x: clusters([(k, (before[k][x] * before[k]["with_law"][..., None]).sum(axis=1)) for k, _ in items]) for x in ("n", "zeros")}
        for lo, hi in C.CLASSES:
            at = class_columns(lo, hi)
            t, z, uniform, own, t0, z0 = (x[:, at].sum(1) for x in (get["n"], get["zeros"], get["by_uniform"], get["by_decisions"], old["n"], old["zeros"]))
            if not t.sum():
                continue
            p, x = ratio_bootstrap(z, t), exact_interval(int(z.sum()), int(t.sum()))
            q0 = ratio_bootstrap(z0, t0) if t0.sum() else (np.nan,) * 3
            row = {"cell_bits": g[0] if g else "all", "digit_bits": g[1] if g else "all", "rows": n, "K": label(lo, hi), "transforms": int(t.sum()),
                   "zero_sums": int(z.sum()), "share_times_q": fmt(p[0] * Q), "lo": fmt(p[1] * Q), "hi": fmt(p[2] * Q), "exact_lo": fmt(x[0] * Q),
                   "exact_hi": fmt(x[1] * Q), "closed_form_times_q": fmt(uniform.sum() / t.sum() * Q), "noise_kept_transforms": int(t0.sum()),
                   "noise_kept_times_q": fmt(q0[0] * Q), "noise_kept_lo": fmt(q0[1] * Q), "noise_kept_hi": fmt(q0[2] * Q),
                   "decisions_times_q": fmt(own.sum() / t.sum() * Q)}
            for name, x in (("closed_form", uniform), ("decisions", own)):
                v = ratio_bootstrap(z, x) if x.sum() >= C.SMALLEST_LAW else (np.nan,) * 3
                row.update({f"over_{name}": fmt(v[0]), f"over_{name}_lo": fmt(v[1]), f"over_{name}_hi": fmt(v[2])})
            rows.append(row)
    return rows


def by_case(data, before):
    rows = []
    for (w, d, m, n, i), v in data.items():
        for j, t in enumerate(E25_config.TIMES_S):
            two, zero, wrong, s0 = (int(v[x][:, j, 2].sum()) for x in ("n", "zeros")), None, int(v["wrong"][:, j].sum()), int(v["misses"][:, j].sum())
            two, zero = two
            rows.append({"cell_bits": w, "digit_bits": d, "device": m, "rows": n, "calibration": C.CALIBRATIONS[i].split(", ")[1], "time": t,
                         "mean_K": f"{v['K'][:, j].mean() / C.BATCH:.4g}", "noise_kept_mean_K": f"{before[w, d, m, n, i]['K'][:, j].mean() / C.BATCH:.4g}",
                         "over_one_level": fmt(v["several"][:, j].sum() / v["K"][:, j].sum(), 4) if v["K"][:, j].sum() else "",
                         "wrong_outputs": wrong, "misses_of_s0": s0, "misses_times_q": fmt(s0 / wrong * Q) if wrong else "",
                         "transforms_with_two_events": two, "zero_sums_at_two": zero, "instances_with_law": int(v["with_law"][:, j].sum())})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E25.4", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E25.4", stamp)
    log.info(f"E25.4 run {stamp}" + (" resumed" if a.resume else ""))
    for x in ("partial", "records"):
        (run_dir / x).mkdir(exist_ok=True)
    part, same = run_dir / "partial", same_cells(log)
    jobs = [(*c, str(part)) for c in cases()]
    with ProcessPoolExecutor(2) as ex:
        for k, _ in enumerate(ex.map(run_case, jobs), 1):
            if k % 12 == 0:
                log.info(f"cases done: {k} of {len(jobs)}")
    data = {c: dict(np.load(part / ("_".join(map(str, c)) + ".npz"))) for c in cases()}
    name, before = kept_noise()
    log.info(f"the same cells and inputs with the noise kept: E25.2 run {name}")
    counts = zero_sums(data, before)
    report.table(run_dir, "cases", by_case(data, before), log)
    report.table(run_dir, "zero_sums", counts, log)
    np.savez_compressed(run_dir / "records" / "cases.npz", **{"_".join(map(str, c)) + f"__{x}": v for c, r in data.items() for x, v in r.items()})
    two = [r for r in counts if r["K"] == "2" and r["cell_bits"] != "all" and r["transforms"] >= C.ENOUGH]
    shares = [float(r["share_times_q"]) for r in two]
    log.info(f"two events, {len(two)} cases with {C.ENOUGH} transforms or more: {min(shares)}/q to {max(shares)}/q")
    single = sum(int(v["zeros"][..., 1].sum()) for v in data.values())
    gates = {"R0_cells_of_E25_2": same, "G1_no_zero_sum_with_one_event": single == 0}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E25_4_config.py", "E25_4_geometries_new_noise.py")]
    files += [HERE.parent / d / f for d, f in (("E25", "E25_config.py"), ("E25", "E25_measured_devices.py"), ("E25.1", "E25_1_law_on_devices.py"),
                                               ("E25.2", "E25_2_config.py"), ("E25.2", "E25_2_geometries.py"), ("E31.1", "E31_1_measured_errors.py"))]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
