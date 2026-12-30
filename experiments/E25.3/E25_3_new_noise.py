"""E25.3: what changes in the laws of the miss probability when the read noise is new at every conversion?

In E25 to E25.2 the read noise of a cell is one draw that every conversion sees again, so a line that
is wrong for one digit is likely to be wrong for others, and the events depend on each other as much
as they can. Here the cells, their drift and the inputs are those of part B of E25, but the noise is
drawn anew for every conversion: the opposite limit. The zero sums are counted at every number of
events and set against the closed form, against independent decisions at their own probabilities and,
on 4 rows, against the law in which the lines of one digit share the input bits and nothing else.

Usage:  python experiments/E25.3/E25_3_new_noise.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.special import ndtr

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E25.1"), str(HERE.parent / "E25"), str(HERE.parent / "E6.6")]
import E25_3_config as C  # noqa: E402
import E25_config  # noqa: E402
from E25_1_law_on_devices import PAIRS, class_columns, fmt, independent_decisions, label, share, uniform_law  # noqa: E402
from E25_measured_devices import OMEGA, TIMES, calibration, deviations  # noqa: E402
from pcm_ntt import digit_law, report, runs  # noqa: E402
from pcm_ntt.devices import MODELS  # noqa: E402
from pcm_ntt.stats import exact_interval  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import stage_matrix  # noqa: E402

Q, KM = C.Q, C.K_MAX
LAWS = ("uniform", "decisions", "digit")
calibration = lru_cache(None)(calibration)


def cells(model, name, cal, rng, how):
    """Deviations without read noise and the variance of the noise of one conversion, in levels: D[time][slice], V[time][slice].

    The draws are those of E25 in its order; its draw of the read noise is made and only used by `with_kept_noise`.
    """
    dev, D, V, kept = MODELS[name], [[] for _ in TIMES], [[] for _ in TIMES], [[] for _ in TIMES]
    for w in model.slices:
        g = w.astype(float)
        gp = dev.program(g, rng.standard_normal(g.shape))
        nu, eta = dev.drift_nu(g, rng.standard_normal(g.shape)), rng.standard_normal(g.shape)
        for j, t in enumerate(TIMES):
            rel, (lo, hi) = (t + dev.t0_s) / dev.t0_s, (cal[j][0], cal[j][1])
            G = dev.drifted(gp, nu, rel)
            size = np.abs(G) * dev.q_read(gp) * dev.read_factor(rel)
            start, gain = np.full((len(w), 1), lo), np.full((len(w), 1), hi - lo)
            if how == "two-point, per line":                          # the fit of E25 to the cells without noise
                du = g - g.mean(axis=1, keepdims=True)
                var, ul, gl = (du ** 2).sum(axis=1), g.mean(axis=1), G.mean(axis=1)
                fit, on = var > 0, ul > 0
                b = np.where(fit, (du * (G - gl[:, None])).sum(axis=1) / np.where(fit, var, 1),
                             np.where(on, (gl - lo) / np.where(on, ul, 1), hi - lo))
                start, gain = np.where(fit, gl - b * ul, np.where(on, lo, gl))[:, None], b[:, None]
            D[j].append((G - start) / gain - g)
            V[j].append((size / gain) ** 2)
            kept[j].append((np.maximum(G + size * eta, 0) - lo) / (hi - lo) - g)
    return D, V, kept


def tails(m, sd):
    """P(level = l) for l = -2, -1, 1, 2 of a residual with mean m and standard deviation sd; the ends take the rest."""
    z = lambda edge: ndtr(np.divide(edge - m, sd, out=np.where(edge > m, 50.0, -50.0), where=sd > 0))  # noqa: E731
    low, high, far_low, far_high = z(-0.5), 1 - z(0.5), z(-1.5), 1 - z(1.5)
    return {-2: far_low, -1: low - far_low, 1: high - far_high, 2: far_high}


def laws(D, V, weights, digits, k_max, rng):
    """P(S_0 = 0 | K = k) up to k_max for independent decisions and, on small arrays, for lines that share the input bits."""
    n, one = D.shape[1], digit_law.ones(Q, digits)
    classes, group = np.unique(one.round(3), return_inverse=True)
    chance = {}                                                        # (line, level) -> probability by digit
    patterns = []
    if n not in C.PATTERNS:
        b = digit_law.all_patterns(n)
        count = b.sum(axis=1)
        for g in range(len(classes)):
            p = one[group == g].mean()
            patterns.append((np.nonzero(group == g)[0], b, p ** count * (1 - p) ** (n - count)))
        shared = tails(b @ D.T, np.sqrt(b @ V.T))
        shared = [shared] * len(classes)
    else:
        shared = []
        for g in range(len(classes)):
            b = (rng.random((C.PATTERNS[n], n)) < one[group == g].mean()).astype(np.float64)
            patterns.append((np.nonzero(group == g)[0], b, np.full(len(b), 1 / len(b))))
            shared.append(tails(b @ D.T, np.sqrt(b @ V.T)))
    for (ds, _, w), P in zip(patterns, shared):
        for level, p in P.items():
            mean = w @ p
            for i in np.nonzero(mean > C.SMALLEST_CHANCE)[0]:
                chance.setdefault((int(i), level), np.zeros(digits))[ds] = mean[i]
    law, share_of_k = {"digit": np.full(k_max + 1, np.nan)}, None
    if not chance:
        law["decisions"] = np.full(k_max + 1, np.nan)
        return law, share_of_k
    line, level, p = np.array([i for i, _ in chance]), np.array([v for _, v in chance]), np.array(list(chance.values()))
    value = level[:, None] * weights[line][:, None] * np.array([pow(2, d, Q) for d in range(digits)])[None] % Q
    by_line = np.zeros((len(D), digits))
    np.add.at(by_line, line, p)
    odds, on = p / (1 - by_line[line]), p > 0
    law["decisions"] = independent_decisions(odds[on], value[on], (line[:, None] * digits + np.arange(digits))[on], k_max)
    if n <= C.DIGIT_LAW_TO:
        factors, half = [], np.arange((Q + 1) // 2)
        turn = {v: np.exp(2j * np.pi * (np.outer(weights, half) * v % Q) / Q) for v in (-2, -1, 1, 2)}
        for (ds, b, w), P in zip(patterns, shared):
            F = np.zeros((k_max + 2, len(half)), dtype=complex)
            for i in range(len(b)):                                    # for given bits the lines are independent of each other
                series, total = np.zeros((k_max + 1, len(half)), dtype=complex), np.ones(len(half), dtype=complex)
                series[0] = 1
                for r in range(len(D)):
                    wrong = sum(P[v][i, r] for v in P)
                    if wrong <= C.SMALLEST_CHANCE:
                        continue
                    y = sum(P[v][i, r] * turn[v][r] for v in P)
                    total *= 1 - wrong + y
                    new = series * (1 - wrong)
                    new[1:] += series[:-1] * y
                    series = new
                F[:-1] += w[i] * series
                F[-1] += w[i] * total
            full = np.concatenate([F, F[:, :0:-1].conj()], axis=1)
            factors += [(full, int(d)) for d in ds]
        share_of_k, zero, _ = digit_law.combine(factors, Q)
        law["digit"] = np.divide(zero, share_of_k, out=np.full(k_max + 1, np.nan), where=share_of_k > 1e-15)
    return law, share_of_k


def one_instance(args):
    name, rows, how, k, out = args
    path = Path(out) / f"{name}_{rows}_{C.CALIBRATIONS.index(how)}_{k:03d}.npz"
    if path.exists():
        return
    model = TraceModel(stage_matrix(rows, Q, OMEGA, C.N), Q, C.CELL_BITS, C.DAC_BITS)
    cal, digits, slices, T = calibration(name, C.CELL_BITS), model.Kx, model.Kw, len(TIMES)
    weights = np.repeat([pow(2, s, Q) for s in range(slices)], rows)
    tag = [C.SEED, E25_config.MODELS.index(name), C.CELL_BITS, rows, 1, k]          # 1: part B of E25
    rng, noise = np.random.default_rng(tag), np.random.default_rng([C.NOISE_SEED, *tag[1:4], C.CALIBRATIONS.index(how), k])
    D, V, _ = cells(model, name, cal, rng, how)
    r = {**{x: np.zeros((T, KM + 2)) for x in ("n", "zeros", "right", *(f"by_{y}" for y in LAWS))},
         **{x: np.zeros(T) for x in ("K", "K2", "wrong", "misses", "with_law")},
         **{x: np.zeros((T, 3)) for x in ("pairs_at_two", "pairs_that_cancel")}}
    for j in range(T):
        Ds, Vs = np.concatenate(D[j]), np.concatenate(V[j])
        K, S, w = (np.zeros(C.BATCH, dtype=np.int64) for _ in range(3))
        for start in range(0, C.BATCH, C.BLOCK):
            size = min(C.BLOCK, C.BATCH - start)
            x, at = rng.integers(0, Q, (rows, size)), slice(start, start + size)
            level = np.empty((len(Ds), digits, size), dtype=np.int64)
            for d in range(digits):
                b = (x >> d & 1).astype(np.float64)
                R = Ds @ b + np.sqrt(Vs @ b) * noise.standard_normal((len(Ds), size))
                level[:, d] = np.where(np.abs(R) > 0.5, np.rint(R), 0)
            K[at] = np.count_nonzero(level, axis=(0, 1))
            two = np.array([pow(2, d, Q) for d in range(digits)])
            by_line = np.einsum("ldb,d->lb", level, two)
            e = (by_line.reshape(slices, rows, size) * np.array([pow(2, s, Q) for s in range(slices)])[:, None, None]).sum(axis=0)
            w[at], S[at] = np.count_nonzero(e % Q, axis=0), e.sum(axis=0) % Q
            pick = np.nonzero(K[at] == 2)[0]
            if len(pick):
                line, digit, col = np.nonzero(level[:, :, pick])
                o = np.argsort(col, kind="stable")
                a, b = o[0::2], o[1::2]
                kind = np.where(line[a] == line[b], 0, np.where(digit[a] == digit[b], 1, 2))
                r["pairs_at_two"][j] += np.bincount(kind, minlength=3)
                r["pairs_that_cancel"][j] += np.bincount(kind[S[at][pick][col[a]] == 0], minlength=3)
        c = np.minimum(K, KM + 1)
        count = lambda m: np.bincount(c[m], minlength=KM + 2)  # noqa: E731
        r["n"][j], r["zeros"][j], r["right"][j] = count(K >= 0), count(S == 0), count(w == 0)
        r["K"][j], r["K2"][j], r["wrong"][j], r["misses"][j] = K.sum(), (K ** 2).sum(), (w > 0).sum(), ((w > 0) & (S == 0)).sum()
        n, mean = r["n"][j], K.mean()
        if not 0 < mean <= C.LAW_TO:
            continue
        r["with_law"][j] = 1
        k_max = int(min(KM, np.nonzero(n)[0].max()))
        law, _ = laws(Ds, Vs, weights, digits, k_max, np.random.default_rng([C.NOISE_SEED, *tag[1:4], k, j, 7]))
        law["uniform"] = uniform_law()[:k_max + 1]
        for y in LAWS:
            r[f"by_{y}"][j, :k_max + 1] = np.where(n[:k_max + 1] > 0, n[:k_max + 1] * law[y], 0)
            r[f"by_{y}"][j, KM + 1] = n[KM + 1] / Q
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **r)
    tmp.rename(path)


def same_cells_as_e25(log):
    """R0: with the noise of E25 put back the deviations are those of E25, population calibration."""
    ok = True
    for name in C.MODELS:
        for rows in C.ROWS:
            model, cal = TraceModel(stage_matrix(rows, Q, OMEGA, C.N), Q, C.CELL_BITS, C.DAC_BITS), calibration(name, C.CELL_BITS)
            for k in (0, C.INSTANCES - 1):
                tag = [C.SEED, E25_config.MODELS.index(name), C.CELL_BITS, rows, 1, k]
                a, b = np.random.default_rng(tag), np.random.default_rng(tag)
                theirs = deviations(model, name, C.CELL_BITS, cal, a, C.CALIBRATIONS[0], np.random.default_rng(tag + [7]))
                mine = cells(model, name, cal, b, C.CALIBRATIONS[0])[2]
                ok &= all(np.allclose(x, y, rtol=0, atol=1e-12) for p, q in zip(theirs, mine) for x, y in zip(p, q))
                ok &= a.random() == b.random()
    log.info("R0 cells of part B of E25, with its read noise put back, and the state of the generator before the inputs: "
             + ("equal" if ok else "DIFFERENT"))
    return bool(ok)


def kept_noise():
    """The counts of E25.1 for the same cells and inputs, with one draw of the noise for all conversions."""
    run, out = report.latest("E25.1"), {}
    with np.load(run / "records" / "cases.npz") as z:
        for m in C.MODELS:
            for n in C.ROWS:
                for i in range(2):
                    out[m, n, i] = {x: z[f"B_{m}_{n}_{i}__{x}"][:C.INSTANCES]
                                    for x in ("n", "zeros", "with_law", "pairs_at_two", "K", "K2")}
    return run.name, out


def clusters(items):
    """Both calibrations of one device and number of rows have the same cells and stay together."""
    groups = {}
    for (m, n, _), v in items:
        groups[m, n] = groups.get((m, n), 0) + v
    return np.concatenate(list(groups.values()))


def by_count(data, before):
    rows, groups = [], [("all", lambda k: True)] + [(f"{n} rows", lambda k, n=n: k[1] == n) for n in C.ROWS]
    groups += [(f"{n} rows, {how.split(', ')[1]}", lambda k, n=n, i=i: k[1:] == (n, i))
               for n in C.ROWS for i, how in enumerate(C.CALIBRATIONS)]
    for name, keep in groups:
        items = [(k, v) for k, v in data.items() if keep(k)]
        get = {x: clusters([(k, (v[x] * v["with_law"][..., None]).sum(axis=1)) for k, v in items])
               for x in ("n", "zeros", *(f"by_{y}" for y in LAWS))}
        old = {x: clusters([(k, (before[k][x] * before[k]["with_law"][..., None]).sum(axis=1)) for k, _ in items])
               for x in ("n", "zeros")}
        for lo, hi in C.CLASSES:
            at = class_columns(lo, hi)
            n, z, n0, z0 = (x[:, at].sum(1) for x in (get["n"], get["zeros"], old["n"], old["zeros"]))
            if not n.sum():
                continue
            p, e = share(z, n), exact_interval(int(z.sum()), int(n.sum()))
            q0 = share(z0, n0) if n0.sum() else (np.nan,) * 3
            row = {"cases": name, "K": label(lo, hi), "transforms": int(n.sum()), "zero_sums": int(z.sum()), "share_times_q": fmt(p[0] * Q),
                   "lo": fmt(p[1] * Q), "hi": fmt(p[2] * Q), "exact_lo": fmt(e[0] * Q), "exact_hi": fmt(e[1] * Q),
                   "noise_kept_transforms": int(n0.sum()), "noise_kept_share_times_q": fmt(q0[0] * Q), "noise_kept_lo": fmt(q0[1] * Q),
                   "noise_kept_hi": fmt(q0[2] * Q)}
            for y in LAWS:
                x = get[f"by_{y}"][:, at].sum(1)
                if np.isnan(x).any():
                    row.update({k: "" for k in (f"law_{y}", f"over_{y}", f"{y}_lo", f"{y}_hi")})
                    continue
                v = share(z, x) if x.sum() >= C.SMALLEST_LAW else (np.nan,) * 3
                row.update({f"law_{y}": f"{x.sum():.1f}", f"over_{y}": fmt(v[0]), f"{y}_lo": fmt(v[1]), f"{y}_hi": fmt(v[2])})
            rows.append(row)
    return rows


def pairs_and_cases(data, before):
    pairs, cases = [], []
    for n in C.ROWS:
        for i, how in enumerate(C.CALIBRATIONS):
            two, zero, old = (sum(v[x].sum(axis=(0, 1)) for (m, r, c), v in d.items() if (r, c) == (n, i))
                              for d, x in ((data, "pairs_at_two"), (data, "pairs_that_cancel"), (before, "pairs_at_two")))
            for a, kind in enumerate(PAIRS):
                pairs.append({"rows": n, "calibration": how.split(", ")[1], "pair": kind, "pairs_at_K_2": int(two[a]),
                              "share": fmt(two[a] / max(two.sum(), 1), 4), "cancelling": int(zero[a]),
                              "noise_kept_pairs_at_K_2": int(old[a]), "noise_kept_share": fmt(old[a] / max(old.sum(), 1), 4)})
    for (m, n, i), v in data.items():
        for j, t in enumerate(E25_config.TIMES_S):
            K, K2, o = v["K"][:, j], v["K2"][:, j], before[m, n, i]
            spread = lambda a, b: (b / C.BATCH - (a / C.BATCH) ** 2).sum() / (a.sum() / C.BATCH) if a.sum() else np.nan  # noqa: E731
            some, wrong = v["n"][:, j, 1:].sum(), v["wrong"][:, j].sum()
            cases.append({"device": m, "rows": n, "calibration": C.CALIBRATIONS[i].split(", ")[1], "time": t,
                          "mean_K": f"{K.sum() / len(K) / C.BATCH:.4g}", "noise_kept_mean_K": f"{o['K'][:, j].sum() / len(K) / C.BATCH:.4g}",
                          "variance_over_mean_within": fmt(spread(K, K2)),
                          "noise_kept_variance_over_mean": fmt(spread(o["K"][:, j], o["K2"][:, j])), "transforms_with_events": int(some),
                          "wrong_outputs": int(wrong), "misses_of_s0": int(v["misses"][:, j].sum()),
                          "miss_times_q": fmt(v["misses"][:, j].sum() / wrong * Q) if wrong else "",
                          "instances_with_law": int(v["with_law"][:, j].sum())})
    return pairs, cases


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E25.3", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E25.3", stamp)
    log.info(f"E25.3 run {stamp}: a read noise that is new at every conversion")
    for d in ("partial", "records"):
        (run_dir / d).mkdir(exist_ok=True)
    part, same = run_dir / "partial", same_cells_as_e25(log)
    keys = [(m, n, i) for n in C.ROWS for m in C.MODELS for i in range(2)]
    jobs = [(m, n, C.CALIBRATIONS[i], k, str(part)) for m, n, i in keys for k in range(C.INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for i, _ in enumerate(ex.map(one_instance, jobs, chunksize=2), 1):
            if i % C.INSTANCES == 0:
                log.info(f"cases done: {i // C.INSTANCES} of {len(keys)}")
    data = {}
    for m, n, i in keys:
        got = [dict(np.load(part / f"{m}_{n}_{i}_{k:03d}.npz")) for k in range(C.INSTANCES)]
        data[m, n, i] = {x: np.array([g[x] for g in got]) for x in got[0]}
    name, before = kept_noise()
    log.info(f"the same cells and inputs with the noise kept: E25.1 run {name}")
    counts = by_count(data, before)
    pairs, cases = pairs_and_cases(data, before)
    for table, rows in (("cases", cases), ("pairs", pairs), ("by_count", counts)):
        report.table(run_dir, table, rows, log)
    np.savez_compressed(run_dir / "records" / "cases.npz", **{f"{m}_{n}_{i}__{x}": v for (m, n, i), c in data.items() for x, v in c.items()})
    four = next(r for r in counts if r["cases"] == "4 rows" and r["K"] == "2 and more")
    single = sum(int(v["zeros"][..., 1].sum()) for v in data.values())
    gates = {"R0_cells_of_E25": same, "G1_no_zero_sum_with_one_event": single == 0,
             "G2_law_with_common_bits_on_4_rows": bool(four["over_digit"]) and abs(float(four["over_digit"]) - 1) <= C.G2_TOLERANCE}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E25_3_config.py", "E25_3_new_noise.py")]
    files += [HERE.parent / d / f for d, f in (("E25", "E25_config.py"), ("E25", "E25_measured_devices.py"), ("E25.1", "E25_1_config.py"),
                                               ("E25.1", "E25_1_law_on_devices.py"), ("E6.6", "E6_6_config.py"), ("E6.6", "E6_6_count_laws.py"))]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
