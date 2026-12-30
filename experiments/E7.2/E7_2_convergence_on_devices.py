"""E7.2: after how many events do the misses of one reference come down to 1/q on a device?

E7.1 answers this for contributions that are independent and equally likely. On a device the values have
their own shares and every output line its own chance to be wrong (E19.2), and all lines see the same input
bits. Here every storage geometry of E7.1 runs on instances of the drift model of E1 with 5 to 80 or 10 to
640 events per transform. The mean number of events from which the misses stay within a tolerance of 1/q is
found from four laws: equal values, the values of the instance, its lines, its digits. The misses counted
with other inputs test them. Two tables come from records: the misses on the fitted devices by the mean
number of events, and the spread of the misses over the instances of E21.1.

Usage:  python experiments/E7.2/E7_2_convergence_on_devices.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.special import ndtr

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E7_2_config as C  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

N, Q = C.N, C.Q
W = ntt_matrix(N, Q, find_nth_root_of_unity(N, Q))
HALF = np.arange((Q + 1) // 2)                                          # frequencies 0, ..., (q - 1)/2; the others are conjugate
TWICE = np.where(HALF == 0, 1, 2)
REFS, LAWS = ("s0", "s128"), ("uniform", "values", "lines", "digits")


def means(model):
    return C.MEANS_WIDE if (model.cell_bits, model.dac_bits) in C.WIDE else C.MEANS


def scales(model, wanted=None):
    """Drift scales s = spread x ln(t / t0) with the wanted mean number of events (those of the grid), for normal residuals.

    A cell of level w deviates by w (exp(-s z) - 1), z standard normal: time and spread enter as this product only.
    """
    x = np.random.default_rng(C.SCALE_SEED).integers(0, Q, (N, C.SCALE_INPUTS))
    v = np.concatenate([((w.astype(float) ** 2) @ ((x >> (model.dac_bits * d) & (1 << model.dac_bits) - 1).astype(float) ** 2)).ravel()
                        for w in model.slices for d in range(model.Kx)]) ** 0.5
    out = []
    for mean in wanted or means(model):
        lo, hi = 1e-7, 1.0
        for _ in range(60):
            mid = (lo * hi) ** 0.5
            lo, hi = (mid, hi) if (2 * ndtr(-0.5 / (mid * v[v > 0]))).sum() / C.SCALE_INPUTS < mean else (lo, mid)
        out.append(float(f"{hi:.3g}"))
    return out


def levels(model, D, x):
    """Level of every decision for the inputs x: (slice, digit, outputs by transforms)."""
    for d in range(model.Kx):
        xd = (x >> (model.dac_bits * d) & (1 << model.dac_bits) - 1).astype(np.float64)
        for s in range(model.Kw):
            yield s, d, np.rint(D[s] @ xd).astype(np.int64)


def first_inputs(model, D, rng, inputs):
    """What the first inputs show: {(slice, digit, level): share of the inputs for which each output line gives this level},
    and for every digit and input the part of the digit in S_0 and S_128 and its number of events."""
    p, sums, count = {}, np.zeros((2, model.Kx, inputs), dtype=np.int64), np.zeros((model.Kx, inputs), dtype=np.int64)
    for start in range(0, inputs, C.CHUNK):
        at = slice(start, start + C.CHUNK)
        for s, d, level in levels(model, D, rng.integers(0, Q, (N, C.CHUNK))):
            line, column = np.nonzero(level)
            v = level[line, column]
            for n in np.unique(v):
                p[s, d, int(n)] = p.get((s, d, int(n)), 0) + np.bincount(line[v == n], minlength=N) / inputs
            sign = np.where(line % 2, -1, 1)
            sums[0, d, at] += int(model.weight[s, d]) * np.bincount(column, v, C.CHUNK).astype(np.int64)
            sums[1, d, at] += int(model.weight[s, d]) * np.bincount(column, v * sign, C.CHUNK).astype(np.int64)
            count[d, at] += np.bincount(column, minlength=C.CHUNK)
    return p, sums, count


def law_of_the_lines(model, p):
    """P(S = 0) and P(K = 0) for both references when every line decides by itself with its own chances."""
    zero, none = [], 1.0
    by_decision = {}
    for (s, d, n), c in p.items():
        by_decision.setdefault((s, d), []).append((n * int(model.weight[s, d]) % Q, c))
    for i in range(2):
        total = np.ones(len(HALF), dtype=complex)
        for items in by_decision.values():
            on = np.nonzero(sum(c for _, c in items))[0]                 # the lines that are wrong at all
            f = np.ones((len(HALF), len(on)), dtype=complex)
            for v, c in items:
                turn = np.exp(-2j * np.pi * (HALF * v % Q) / Q) - 1
                f += np.where(on % 2 & i, turn[:, None].conj(), turn[:, None]) * c[on]
            total *= f.prod(axis=1)
        zero.append(float((TWICE * total.real).sum() / Q))
    for items in by_decision.values():
        none *= float(np.prod(1 - sum(c for _, c in items)))
    return zero, none


def law_of_the_digits(sums, count):
    """P(S = 0) for both references and P(K = 0) when the digits of the inputs are independent and all that happens within a
    digit is taken as it was seen: sums, the part of each digit in S_0 and S_128, count, its events, digits by inputs."""
    zero = []
    for s in sums:
        phi = np.ones(len(HALF), dtype=complex)
        for v in s:
            phi = phi * np.fft.rfft(np.bincount(v % Q, minlength=Q) / len(v))
        zero.append(float((TWICE * phi.real).sum() / Q))
    return zero, float(np.prod((count == 0).mean(axis=1)))


def masses(model, p):
    """Shares of the values of the events as each reference sees them."""
    m = np.zeros((2, Q))
    for (s, d, n), c in p.items():
        v = n * int(model.weight[s, d]) % Q
        m[:, v] += c[::2].sum(), c[::2].sum()
        m[0, v] += c[1::2].sum()
        m[1, -v % Q] += c[1::2].sum()
    return m / m.sum(axis=1, keepdims=True)


def curve(mass):
    """q P(S = 0 | K) for K = 0, ..., K_TOP with independent values of the shares `mass`."""
    phi, out, power = np.fft.fft(mass)[: len(HALF)], np.empty(C.K_TOP + 1), np.ones(len(HALF), dtype=complex)
    for k in range(C.K_TOP + 1):
        out[k] = (TWICE * power.real).sum()
        power = power * phi
    return out


def settled(x, tol):
    """Smallest K >= 1 from which |x - 1| stays at or below tol."""
    bad = np.nonzero(np.abs(x[1:] - 1) > tol)[0]
    return int(bad[-1]) + 2 if len(bad) else 1


def one_instance(args):
    g, k, out = args
    path = Path(out) / f"{g[0]}_{g[1]}_{k:03d}.npz"
    if path.exists():
        return
    model = TraceModel(W, Q, *g)
    T = len(means(model))
    equal = np.zeros(Q)
    equal[alphabet(*g, Q)] = 1
    uniform = curve(equal / equal.sum())
    z = [np.random.default_rng([C.FIRST_SEED, *g, k, s]).standard_normal(w.shape) for s, w in enumerate(model.slices)]
    r = {**{x: np.zeros(T, dtype=np.int64) for x in ("events", "with_events", "wrong", "outside", "beyond")},
         "missed": np.zeros((T, 2), dtype=np.int64), "law": np.zeros((T, 2, len(LAWS))), "none": np.zeros(T),
         "K_values": np.zeros((T, 2, len(C.TOLERANCES)), dtype=np.int64), "first_events": np.zeros(T)}
    for j, scale in enumerate(scales(model)):
        D = [w * np.expm1(-scale * v) for w, v in zip(model.slices, z)]
        rng = [np.random.default_rng([C.INPUT_SEED, *g, k, j, side]) for side in range(2)]
        p, sums, count = first_inputs(model, D, rng[0], C.FIRST_INPUTS[g[1]])
        if not p:
            continue
        by_digit, nothing = law_of_the_digits(sums, count)
        r["first_events"][j] = sum(c.sum() for c in p.values())
        zero, r["none"][j] = law_of_the_lines(model, p)
        own = [curve(m) for m in masses(model, p)]
        K, S, bad = np.zeros(C.BATCH, dtype=np.int64), np.zeros((2, C.BATCH), dtype=np.int64), np.zeros(C.BATCH, dtype=bool)
        for start in range(0, C.BATCH, C.CHUNK):
            at, e = slice(start, start + C.CHUNK), np.zeros((N, C.CHUNK), dtype=np.int64)
            for s, d, level in levels(model, D, rng[1].integers(0, Q, (N, C.CHUNK))):
                K[at] += np.count_nonzero(level, axis=0)
                e += level * int(model.weight[s, d])
                r["outside"][j] += np.count_nonzero(np.abs(level) > 1)
            S[0, at], S[1, at] = e.sum(axis=0) % Q, (e[::2].sum(axis=0) - e[1::2].sum(axis=0)) % Q
            bad[at] = (e % Q != 0).any(axis=0)
        some = K > 0
        r["events"][j], r["with_events"][j], r["wrong"][j], r["beyond"][j] = K.sum(), some.sum(), bad.sum(), (K > C.K_TOP).sum()
        few = np.minimum(K[some], C.K_TOP)
        for i in range(2):
            r["missed"][j, i] = (bad & (S[i] == 0)).sum()
            r["law"][j, i] = (uniform[few].sum() / Q, own[i][few].sum() / Q, some.sum() * (zero[i] - r["none"][j]) / (1 - r["none"][j]),
                               some.sum() * (by_digit[i] - nothing) / (1 - nothing))
            r["K_values"][j, i] = [settled(own[i], t) for t in C.TOLERANCES]
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **r)
    tmp.rename(path)


def boundary(mean, excess, tol):
    """Mean number of events from which |excess| stays at or below tol: interpolated between the last point of the grid
    beyond tol and the next one, in the logarithms of both."""
    bad = np.nonzero(np.abs(excess) > tol)[0]
    if not len(bad):
        return mean[0], "<"
    i = bad[-1]
    if i == len(mean) - 1:
        return mean[-1], ">"
    a, b = np.log(np.abs(excess[i])), np.log(max(abs(excess[i + 1]), tol / 10))
    return float(np.exp(np.log(mean[i]) + (a - np.log(tol)) / (a - b) * np.log(mean[i + 1] / mean[i]))), ""


def simulated(part, log):
    points, bounds, rec, last = [], [], {}, len(LAWS) - 1
    for g in C.GEOMETRIES:
        got = [dict(np.load(part / f"{g[0]}_{g[1]}_{k:03d}.npz")) for k in range(C.INSTANCES)]
        r = {n: np.array([x[n] for x in got]) for n in got[0]}
        rec.update({f"{g[0]}_{g[1]}__{n}": v for n, v in r.items()})
        model, name = TraceModel(W, Q, *g), {"cell_bits": g[0], "digit_bits": g[1]}
        some, mean = r["with_events"], r["events"].sum(axis=0) / C.INSTANCES / C.BATCH
        law = r["law"].sum(axis=2) / 2                                    # both references together

        def over(c, x):
            return {f"counted_over_{n}{e}": f"{v:.4f}" for n, i in (("lines", last - 1), ("digits", last))
                    for e, v in zip(("", "_lo", "_hi"), ratio_bootstrap(c, 2 * x[..., i]))}
        for j, s in enumerate(scales(model)):
            c, n = r["missed"][:, j].sum(axis=1), some[:, j]
            if not n.sum():
                continue
            p, x = ratio_bootstrap(c, 2 * n), exact_interval(int(c.sum()), int(2 * n.sum()))
            points.append({**name, "drift_scale": s, "mean_events": f"{mean[j]:.4g}", "with_events": int(n.sum()), "wrong_outputs": int(r["wrong"][:, j].sum()),
                           "levels_above_1": f"{r['outside'][:, j].sum() / max(r['events'][:, j].sum(), 1):.4f}",
                           **{f"{x}_times_q": f"{law[:, j, i].sum() / n.sum() * Q:.4f}" for i, x in enumerate(LAWS)},
                           "missed": int(c.sum()), "counted_times_q": f"{p[0] * Q:.3f}", "lo": f"{p[1] * Q:.3f}", "hi": f"{p[2] * Q:.3f}",
                           "exact_lo": f"{x[0] * Q:.3f}", "exact_hi": f"{x[1] * Q:.3f}", "predicted_by_digits": f"{2 * law[:, j, last].sum():.1f}",
                           **over(c, law[:, j])})
        c = r["missed"].sum(axis=(1, 2))
        row = {**name, "missed": int(c.sum()), **over(c, law.sum(axis=1))}
        keep = mean > 0
        for tol in C.TOLERANCES:
            for i, x in enumerate(LAWS):
                if x == "digits" and g[1] == 8:                           # one digit has all events: only a count (E7_2_counts.py)
                    row[f"{x}_{tol:.0%}"] = ""
                    continue
                v, sign = boundary(mean[keep], (law[..., i].sum(axis=0) / np.maximum(some.sum(axis=0), 1) * Q - 1)[keep], tol)
                row[f"{x}_{tol:.0%}"] = f"{sign}{v:.3g}"
            each = []
            for k in range(C.INSTANCES):
                m, n = r["events"][k] / C.BATCH, np.maximum(some[k], 1)
                each.append(boundary(m[m > 0], (law[k, :, last] / n * Q - 1)[m > 0], tol))
            v = sorted(a if s != ">" else np.inf for a, s in each)
            row[f"digits_{tol:.0%}_median_instance"] = f"{np.median(v):.3g}" if g[1] < 8 else ""
            row[f"digits_{tol:.0%}_largest_instance"] = f"{v[-1]:.3g}" if g[1] < 8 else ""
            x = np.abs(law[..., 1].sum(axis=0) / np.maximum(some.sum(axis=0), 1) * Q - 1)
            at = min(int(np.nonzero(keep & (x > tol))[0].max(initial=-1)) + 1, len(mean) - 1)     # first scale within the tolerance
            own = r["K_values"][:, at, :, C.TOLERANCES.index(tol)].max(axis=1)
            text = lambda k: f">{C.K_TOP}" if k > C.K_TOP else f"{k:.0f}"  # noqa: E731
            row[f"K_own_values_{tol:.0%}_median_instance"], row[f"K_own_values_{tol:.0%}_largest_instance"] = text(np.median(own)), text(own.max())
        bounds.append(row)
        log.info(f"geometry {g}: transforms with more than {C.K_TOP} events {r['beyond'].sum()}")
    return points, bounds, rec


def fitted_devices():
    """Misses of s0 on the fitted devices by the mean number of events of one array at one time: records of E25.1 and E25.2."""
    items = []
    for exp in ("E25.1", "E25.2"):
        with np.load(report.latest(exp) / "records" / "cases.npz") as z:
            for key in sorted({n.rsplit("__", 1)[0] for n in z.files}):
                a = key.split("_")
                if exp == "E25.1" and a[0] != "B":
                    continue                                               # part C repeats a few cases of part B
                bits = (1, 1) if exp == "E25.1" else (int(a[0]), int(a[1]))
                if exp == "E25.2" and bits == (1, 1):
                    continue                                               # these are the instances of E25.1
                rows = int(a[2] if exp == "E25.1" else a[3])
                silent = z[f"{key}__silent"][..., 0]
                items.append((bits, rows, z[f"{key}__K"], z[f"{key}__wrong"], silent))
    out = []
    for name, keep in [("1-bit cells, 1-bit digits", lambda b: b == (1, 1)), ("other geometries, digits of 1 bit", lambda b: b[0] > 1 and b[1] == 1),
                       ("digits of 2 bits and more", lambda b: b[1] > 1)]:
        for lo, hi in C.CLASSES:
            c, n, arrays, cases = [], [], 0, 0
            for bits, rows, K, wrong, silent in items:
                if not keep(bits):
                    continue
                mean = K / 2048
                at = (mean >= lo) & (mean < hi)
                if at.any():
                    c.append((silent * at).sum(axis=1))
                    n.append((wrong * at).sum(axis=1))
                    arrays, cases = arrays + int(at.any(axis=1).sum()), cases + 1
            if not c or not np.concatenate(n).sum():
                continue
            c, n = np.concatenate(c), np.concatenate(n)
            on = n > 0
            p, x = ratio_bootstrap(c[on], n[on]), exact_interval(int(c.sum()), int(n.sum()))
            out.append({"geometries": name, "mean_events": f"{lo} to {hi}" if hi < 10 ** 9 else f"{lo} and more", "cases": cases, "arrays": arrays,
                        "wrong_outputs": int(n.sum()), "missed_by_s0": int(c.sum()), "times_q": f"{p[0] * Q:.3f}", "lo": f"{p[1] * Q:.3f}",
                        "hi": f"{p[2] * Q:.3f}", "exact_lo": f"{x[0] * Q:.3f}", "exact_hi": f"{x[1] * Q:.3f}"})
    return out


def spread_over_instances():
    """How much the share of misses differs from instance to instance of the array of E1: records of E21.1.

    `counting`: the same quantiles if every instance had the pooled share and only the counts varied.
    """
    rows, rng = [], np.random.default_rng([C.INPUT_SEED, 0])
    with np.load(report.latest("E21.1") / "records" / "transforms.npz") as z:
        tau, instance, wrong, zero = z["tau"], z["instance"], z["weight"] > 0, z["s0"] == 0
        for t in np.unique(tau):
            at = tau == t
            n, c = (np.bincount(instance[at & m]) for m in (wrong, wrong & zero))
            c = np.append(c, np.zeros(len(n) - len(c), dtype=np.int64))
            on = n >= C.SPREAD_WRONG
            n, c = n[on], c[on]
            share, pooled = c / n * Q, c.sum() / n.sum()
            draws = rng.binomial(np.tile(n, (400, 1)), pooled) / n * Q
            q = lambda v: [f"{x:.2f}" for x in np.quantile(v, [0.05, 0.5, 0.95])]  # noqa: E731
            excess = max(share.var() - np.mean(share.mean() * Q / n), 0) ** 0.5
            rows.append({"time_t0": int(t), "instances": int(on.sum()), "wrong_outputs": int(n.sum()), "missed": int(c.sum()), "times_q": f"{pooled * Q:.2f}",
                         **dict(zip(("instances_5%", "median", "instances_95%"), q(share))), "largest": f"{share.max():.2f}",
                         **dict(zip(("counting_5%", "counting_median", "counting_95%"), q(draws))), "spread_beyond_counting": f"{excess:.2f}"})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E7.2", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E7.2", stamp)
    log.info(f"E7.2 run {stamp}" + (" resumed" if a.resume else ""))
    for d in ("partial", "records"):
        (run_dir / d).mkdir(exist_ok=True)
    part = run_dir / "partial"
    jobs = [(g, k, str(part)) for g in C.GEOMETRIES for k in range(C.INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(one_instance, jobs), 1):
            if n % C.INSTANCES == 0:
                log.info(f"geometries done: {n // C.INSTANCES} of {len(C.GEOMETRIES)}")
    points, bounds, rec = simulated(part, log)
    report.table(run_dir, "by_mean_events", points, log)
    report.table(run_dir, "boundaries", bounds, log)
    report.table(run_dir, "fitted_devices", fitted_devices(), log)
    report.table(run_dir, "spread_over_instances", spread_over_instances(), log)
    np.savez_compressed(run_dir / "records" / "instances.npz", **rec)
    counted = np.concatenate([rec[f"{a}_{b}__missed"].sum(axis=(1, 2)) for a, b in C.GEOMETRIES])
    p = {}
    for i, x in ((len(LAWS) - 2, "lines"), (len(LAWS) - 1, "digits")):
        predicted = np.concatenate([rec[f"{a}_{b}__law"][..., i].sum(axis=(1, 2)) for a, b in C.GEOMETRIES])
        p[x] = ratio_bootstrap(counted, predicted)
        log.info(f"all geometries: {counted.sum()} misses of both references, {predicted.sum():.1f} from the law of the {x}, "
                 f"{p[x][0]:.4f} ({p[x][1]:.4f} to {p[x][2]:.4f})")
    gates = {"G1_the_digits_predict_the_misses": bool(abs(p["digits"][0] - 1) <= C.G1_TOLERANCE)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E7_2_config.py", "E7_2_convergence_on_devices.py")] + sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files,
                     {"records": {e: report.latest(e).name for e in ("E21.1", "E25.1", "E25.2")}, "gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
