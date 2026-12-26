"""E6.6: zero sums by the number of events, the law of that number, and what one check alone misses.

E6.5 compared laws of the miss probability at each time. Here I ask the same at a fixed number K
of events, which is how E7 states its law: the transforms of E6.5 and E21.1 whose K contributions
sum to zero are counted for every K and compared with (1/q) sum_u phi(u)^K. The whole
distribution of K inside each device instance is tested against a Poisson law, not only its
variance. The last part counts exactly how many pairs and triples of errors with values in the
alphabet one linear check alone lets pass, for the all-one reference and for each weighted one,
and compares the pairs with the transforms of E21.1 and E28.

Usage:  python experiments/E6.6/E6_6_count_laws.py [--smoke]
"""
import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E6_6_config as C  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.events import decisions  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

TRANSFORMS = {"7681": (7681, 256), "ML-KEM": (3329, 128), "ML-DSA": (8380417, 256)}


def f(x, n=3):
    return f"{x:.{n}e}"


# ------------------------------------------------------------------ devices
def reverse(i, bits):
    return int(f"{i:0{bits}b}"[::-1], 2)


def points(name):
    """q and the points g_i of the outputs, output i = sum_j g_i^j x_j (the matrices of E28)."""
    q, n = TRANSFORMS[name]
    if name == "7681":
        w = find_nth_root_of_unity(n, q)
        return q, [pow(w, i, q) for i in range(n)]
    root, bits = (17, 7) if name == "ML-KEM" else (1753, 8)
    return q, [pow(root, 2 * reverse(i, bits) + 1, q) for i in range(n)]


def model_of(name):
    if name == "7681":
        return TraceModel(ntt_matrix(C.N, C.Q, find_nth_root_of_unity(C.N, C.Q)), C.Q, C.CELL_BITS, C.DAC_BITS)
    q, g = points(name)
    return TraceModel(np.array([[pow(p, j, q) for j in range(len(g))] for p in g], dtype=np.int64), q,
                      C.CELL_BITS, C.DAC_BITS)


def number_and_sum(odds, value, A, q, k_max):
    """P(S = 0 | K = k), k = 0, ..., k_max, for independent decisions with these odds p / (1 - p) and values.

    The decisions of one value v give the polynomial prod (1 + o y) in y = z e(u v / q); the product
    over the values is taken as a power series in z up to k_max, for every u of half the spectrum.
    """
    order = np.argsort(value, kind="stable")
    odds, value = odds[order], value[order]
    size = np.bincount(value, minlength=len(A))
    grid = np.zeros((len(A), int(size.max())))
    grid[value, np.arange(len(value)) - (np.cumsum(size) - size)[value]] = odds
    g = np.zeros((len(A), k_max + 1))                            # elementary symmetric sums, all terms positive
    g[:, 0] = 1
    for column in grid.T:
        g[:, 1:] += column[:, None] * g[:, :-1]
    u = np.arange((q + 1) // 2)
    series = np.zeros((k_max + 1, len(u)), dtype=complex)
    series[0] = 1
    for i in np.nonzero(size)[0]:
        w = np.exp(2j * np.pi * (u * int(A[i]) % q) / q)
        new, power = series.copy(), np.ones(len(u), dtype=complex)
        for j in range(1, k_max + 1):
            power = power * w
            new[j:] += g[i, j] * power * series[:k_max + 1 - j]
        series = new
    zero, total = zero_of(series, q), series[:, 0].real
    return np.divide(zero, total, out=np.zeros(k_max + 1), where=total > 0)


def pairs_in_two_rows(odds, row, value, A, q, refs):
    """P(c_i a + c_j b = 0) for two wrong decisions of independent decisions that lie in different rows i and j,
    for every reference c (a row of refs)."""
    n = refs.shape[1]
    O = np.zeros((n, len(A)))
    np.add.at(O, (row, value), odds)
    total = O.sum() ** 2 - (O.sum(axis=1) ** 2).sum()
    one_row = (O * O[:, ::-1]).sum()                             # A is sorted and symmetric: q - A[a] = A[-1 - a]
    out = []
    for c in refs:
        v, where = np.unique((c[:, None] * A[None, :] % q).ravel(), return_inverse=True)
        T = np.bincount(where.ravel(), weights=O.ravel())
        at = np.searchsorted(v, q - v)
        partner = np.where(v[np.minimum(at, len(v) - 1)] == q - v, T[np.minimum(at, len(v) - 1)], 0.0)
        out.append(((T * partner).sum() - one_row) / total if total > 0 else 0.0)
    return out


def device_laws(args):
    """One instance at each time, from its drift exponents alone (events.py): the mass of its events on the
    alphabet; with k_max P(S = 0 | K) with every decision at its own probability; with references the share of
    the pairs in two rows that each of them misses, every decision again at its own probability; and the part of
    P(S = 0 | 3) of three draws from the mass in which one decision is drawn twice."""
    name, seed, taus, k_max, refs = args
    model = model_of(name)
    A = alphabet(C.CELL_BITS, C.DAC_BITS, model.q)
    nu, mass, law, pairs, twice = model.instance(seed), [], [], [], []
    for tau in taus:
        up, down = decisions(model, model.residuals(nu, float(tau)))
        p, value, row, square = [], [], [], np.zeros(len(A))
        for x, sign in ((up, 1), (down, -1)):
            r, s, d = np.nonzero(x)
            p.append(x[r, s, d] / (1 - up - down)[r, s, d])
            row.append(r)
            value.append(np.searchsorted(A, model.values(s, d, np.full(len(r), sign))))
            mass.append(np.bincount(value[-1], weights=x[r, s, d], minlength=len(A)))
            square += np.bincount(value[-1], weights=x[r, s, d] ** 2, minlength=len(A))
        m = mass.pop() + mass.pop()
        mass.append(m / m.sum() if m.sum() > 0 else m)
        # draws c, c, d with 2 v_c + v_d = 0, in three orders
        third = mass[-1][np.minimum(np.searchsorted(A, (-2 * A) % model.q), len(A) - 1)]
        third = np.where(np.isin((-2 * A) % model.q, A), third, 0.0)
        twice.append(3 * (square * third).sum() / max(m.sum(), 1e-300) ** 2)
        if k_max:
            law.append(number_and_sum(np.concatenate(p), np.concatenate(value), A, model.q, k_max))
        if refs is not None:
            pairs.append(pairs_in_two_rows(*(np.concatenate(v) for v in (p, row, value)), A, model.q, refs))
    return np.array(mass), np.array(law), np.array(pairs), np.array(twice)


def of_devices(name, first_seed, instances, taus, k_max=0, refs=None):
    """The laws of device_laws, instance by time by ..."""
    with ProcessPoolExecutor(2) as ex:
        out = list(ex.map(device_laws, [(name, first_seed + k, taus, k_max, refs) for k in range(instances)]))
    return tuple(np.array(v) for v in zip(*out))


def load(log):
    """The transforms of both sets: {(set, time): K, zero sum, wrong output, one row per instance}, and the masses."""
    cells = {}
    for exp, seed, instances in C.SETS:
        run, use = report.latest(exp), min(instances, C.INSTANCES_USED or instances)
        if exp == "E6.5":
            with np.load(run / "records" / "instances.npz") as z:
                taus = [int(t) for t in z["tau"][0]]
                K, w, s0 = (z[n][:use] for n in ("K", "weight", "s0"))
        else:
            with np.load(run / "records" / "transforms.npz") as z:
                tau = z["tau"].reshape(instances, -1, C.BATCH)
                taus = [int(t) for t in tau[0, :, 0]]
                assert (tau == np.array(taus)[None, :, None]).all()
                assert (z["instance"].reshape(instances, -1) == np.arange(instances)[:, None]).all()
                K, w, s0 = (z[n].reshape(instances, -1, C.BATCH)[:use] for n in ("events", "weight", "s0"))
        p, law, _, twice = of_devices("7681", seed, use, taus, C.DECISIONS_TO)
        for j, t in enumerate(taus):
            cells[exp, t] = {"K": K[:, j].astype(np.int64), "zero": s0[:, j] == 0, "wrong": w[:, j] > 0, "mass": p[:, j],
                             "decisions": law[:, j], "twice": twice[:, j]}
        log.info(f"{exp} run {run.name}: {K.size} transforms, {use} instances, times {' '.join(map(str, taus))}")
    return cells


# ------------------------------------------------------------------ laws at a fixed number of events
def spectrum(mass, A, q):
    """phi(u) for u = 0, ..., (q - 1)/2 of a mass on A; the other half is its conjugate."""
    m = np.zeros(q)
    m[A] = mass
    return np.fft.rfft(m).conj()


def zero_of(phi_power, q):
    """(1/q) sum over all u of phi(u)^K from the half spectrum."""
    return (2 * phi_power.real.sum(axis=-1) - phi_power[..., 0].real) / q


def by_number(mass, A, q, k_max):
    """P(S = 0 | K) for K = 0, ..., k_max with K independent draws from the mass."""
    phi, out = spectrum(mass, A, q), np.empty(k_max + 1)
    p = np.ones_like(phi)
    for k in range(k_max + 1):
        out[k] = zero_of(p, q)
        p = p * phi
    return out


def prepare(cells, A):
    """For every set, time and instance: outputs, zero sums and wrong outputs by K, and P(S = 0 | K) of its device."""
    k_max = max(int(c["K"].max()) for c in cells.values())
    for c in cells.values():
        I = len(c["K"])
        flat = c["K"] + (k_max + 1) * np.arange(I)[:, None]
        for name, keep in (("n", None), ("zeros", c["zero"]), ("wrongs", c["wrong"]), ("silents", c["zero"] & c["wrong"])):
            c[name] = np.bincount(flat[keep] if keep is not None else flat.ravel(), minlength=I * (k_max + 1)).reshape(I, -1)
        c["own"] = np.array([by_number(m, A, C.Q, k_max) if m.sum() else np.zeros(k_max + 1) for m in c["mass"]])
        c["decisions"] = np.pad(c["decisions"], ((0, 0), (0, k_max - C.DECISIONS_TO)), constant_values=np.nan)
    return k_max


def label(lo, hi):
    return str(lo) if lo == hi else (f"{lo} and more" if hi >= 10 ** 6 else f"{lo}-{hi}")


def expected(c, law):
    """Zero sums that a law gives for the outputs of one set and time, instance by K; none where there is no output."""
    return np.where(c["n"] > 0, c["n"] * c[law], 0.0)


def pooled_by_instance(cells, name, weight=None):
    """Sum over the times of one array (instance by K), the instances of both sets one after another."""
    out = []
    for exp, _, _ in C.SETS:
        mine = [c[name] if weight is None else expected(c, weight) for (e, _), c in cells.items() if e == exp]
        out.append(np.sum(mine, axis=0))
    return np.concatenate(out)


ARRAYS = ("n", "zeros", "wrongs", "silents")


def count_row(n, zeros, wrongs, silents, own, decided, uniform, measured, lo, hi):
    """One class of K. All arrays are instance by K; own, decided: the zero sums that the devices give, with
    independent draws from the mass of the instance and with every decision at its own probability."""
    k = slice(lo, min(hi, n.shape[1] - 1) + 1)
    total, z = n[:, k].sum(1), zeros[:, k].sum(1)
    if total.sum() == 0:
        return None
    p, plo, phi = ratio_bootstrap(z, total)
    elo, ehi = exact_interval(int(z.sum()), int(total.sum()))
    laws = {}
    for name, x in (("mass", own), ("decisions", decided)):
        law = x[:, k].sum(1)                                     # not a number beyond DECISIONS_TO
        known = bool(np.isfinite(law.sum()))
        ratio = [f"{v:.3f}" for v in ratio_bootstrap(z, law)] if known and law.sum() >= C.SMALLEST_LAW else [""] * 3
        laws.update({f"law_device_{name}": f(max(law.sum() / total.sum(), 0)) if known else "",
                     f"zero_sums_of_{name}": f"{max(law.sum(), 0):.1f}" if known else "",
                     f"over_{name}": ratio[0], f"{name}_lo": ratio[1], f"{name}_hi": ratio[2]})
    share = n[:, k].sum(0) / total.sum()
    return {"K": label(lo, hi), "transforms": int(total.sum()), "zero_sums": int(z.sum()), "share": f(p),
            "lo": f(plo), "hi": f(phi), "exact_lo": f(elo), "exact_hi": f(ehi), "share_times_q": f"{p * C.Q:.3f}",
            "law_uniform_mass": f(max(float(share @ uniform[k]), 0)),
            "law_measured_mass": f(max(float(share @ measured[k]), 0)),
            **laws, "right_outputs": int(total.sum() - wrongs[:, k].sum()),
            "miss_rate_of_wrong_outputs": f(silents[:, k].sum() / max(wrongs[:, k].sum(), 1))}


def count_tables(cells, uniform, measured):
    get = [pooled_by_instance(cells, name) for name in ARRAYS]
    get += [pooled_by_instance(cells, "n", law) for law in ("own", "decisions")]
    rows = [count_row(*get, uniform, measured, lo, hi) for lo, hi in C.COUNTS + C.POOLED]
    times = []
    for t in sorted({t for _, t in cells}):
        mine = [c for (_, u), c in cells.items() if u == t]
        get = [np.concatenate([c[name] for c in mine]) for name in ARRAYS]
        get += [np.concatenate([expected(c, law) for c in mine]) for law in ("own", "decisions")]
        for lo, hi in C.BY_TIME:
            r = count_row(*get, uniform, measured, lo, hi)
            if r:
                times.append({"time_t0": t, **r})
    three = [(int(c["n"][:, 3].sum()), int(c["zeros"][:, 3].sum()), *(float((c["n"][:, 3] * c[law][:, 3]).sum())
              for law in ("own", "decisions")), float((c["n"][:, 3] * c["twice"]).sum())) for c in cells.values()]
    n, z, own, decided, twice = (sum(v) for v in zip(*three))
    three_events = [{"K": 3, "transforms": n, "zero_sums": z, "of_device_mass": f"{own:.1f}",
                     "of_them_one_decision_twice": f"{twice:.1f}", "of_device_decisions": f"{decided:.1f}"}]
    return [r for r in rows if r], times, three_events


# ------------------------------------------------------------------ the law of K
def poisson_law(lam, k_max):
    """P(K = k) for k = 0, ..., k_max; what is left is added to the last one."""
    k = np.arange(k_max + 1)
    logs = np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, k_max + 1)))])
    p = np.exp(k * math.log(lam) - lam - logs)
    p[-1] += max(1 - p.sum(), 0)
    return p


def chi_square_tail(x, df):
    """P(chi-square with df degrees of freedom > x), df a positive integer."""
    h = x / 2
    if df % 2 == 0:
        term, total = 1.0, 1.0
        for j in range(1, df // 2):
            term *= h / j
            total += term
        return math.exp(-h) * total
    term, total = math.sqrt(h) / math.gamma(1.5), 0.0
    for j in range((df - 1) // 2):
        total += term
        term *= h / (j + 1.5)
    return math.erfc(math.sqrt(h)) + math.exp(-h) * total


def merged(expected):
    """First and last K of the inner classes: both tails are joined until they hold enough."""
    lo = int(np.searchsorted(np.cumsum(expected), C.SMALLEST_EXPECTED))
    hi = len(expected) - 1 - int(np.searchsorted(np.cumsum(expected[::-1]), C.SMALLEST_EXPECTED))
    return lo, hi


def fit(hist, lam):
    """Chi-square of a histogram of K against the Poisson law of mean lam, its degrees of freedom, and the distance."""
    law = poisson_law(lam, len(hist) - 1) * hist.sum()
    distance = np.abs(hist - law).sum() / 2 / hist.sum()
    lo, hi = merged(law)
    if hi - lo < 2:                                              # fewer than three classes
        return None, 0, distance
    join = lambda v: np.concatenate([[v[:lo + 1].sum()], v[lo + 1:hi], [v[hi:].sum()]])  # noqa: E731
    o, e = join(hist), join(law)
    return float(((o - e) ** 2 / e).sum()), len(o) - 2, distance


def law_of_counts(cells):
    """The distribution of K inside each instance against a Poisson law of the same mean."""
    rows, rng = [], np.random.default_rng(C.NULL_SEED)
    for t in sorted({t for _, t in cells}):
        hist = np.concatenate([c["n"] for (_, u), c in cells.items() if u == t])
        k = np.arange(hist.shape[1])
        lam = hist @ k / C.BATCH
        hist, lam = hist[lam > 0], lam[lam > 0]
        test = [fit(h, m) for h, m in zip(hist, lam)]
        used = [i for i, (x, _, _) in enumerate(test) if x is not None]
        reject = sum(chi_square_tail(test[i][0], test[i][1]) < C.LEVEL for i in used)
        ratio = sum(test[i][0] for i in used) / max(sum(test[i][1] for i in used), 1)
        null_reject, null_ratio, null_distance = [], [], []
        laws = [poisson_law(m, hist.shape[1] - 1) for m in lam]
        for _ in range(C.NULL_REPLICATES):
            drawn = [rng.multinomial(C.BATCH, p / p.sum()) for p in laws]
            back = [fit(h, h @ k / C.BATCH) if h[0] < C.BATCH else (None, 0, 0.0) for h in drawn]
            mine = [b for b in back if b[0] is not None]
            null_reject.append(sum(chi_square_tail(x, df) < C.LEVEL for x, df, _ in mine))
            null_ratio.append(sum(x for x, _, _ in mine) / max(sum(df for _, df, _ in mine), 1))
            null_distance.append(np.median([b[2] for b in back]))
        expected = np.array(laws) * C.BATCH
        beyond = [int(np.nonzero(1 - np.cumsum(p) <= C.TAIL)[0][0]) for p in laws]
        tail = np.array([h[b + 1:].sum() for h, b in zip(hist, beyond)])
        tail_law = np.array([e[b + 1:].sum() for e, b in zip(expected, beyond)])
        r, lo, hi = ratio_bootstrap(tail, tail_law)
        over = lambda j: f"{hist[:, j].sum() / expected[:, j].sum():.4f}"  # noqa: E731
        rows.append({"time_t0": t, "instances": len(lam), "mean_K": f"{lam.mean():.4f}",
                     "smallest": f"{lam.min():.4f}", "largest": f"{lam.max():.4f}",
                     "instances_tested": len(used), "reject": reject, "poisson_reject": f"{np.mean(null_reject):.2f}",
                     "poisson_reject_most": int(np.max(null_reject)),
                     "chi_square_per_df": f"{ratio:.3f}", "poisson_lo": f"{np.percentile(null_ratio, 0.5):.3f}",
                     "poisson_hi": f"{np.percentile(null_ratio, 99.5):.3f}",
                     "poisson_larger": f"{(1 + np.sum(np.array(null_ratio) >= ratio)) / (1 + len(null_ratio)):.4f}",
                     "median_distance": f"{np.median([x[2] for x in test]):.4f}",
                     "poisson_distance": f"{np.mean(null_distance):.4f}",
                     **{f"K{j}_over_poisson": over(j) for j in range(4)},
                     "tail_observed": int(tail.sum()), "tail_of_poisson": f"{tail_law.sum():.1f}",
                     "tail_ratio": f"{r:.3f}", "tail_lo": f"{lo:.3f}", "tail_hi": f"{hi:.3f}"})
    return rows


def effect_of_counts(cells, A):
    """Share of zero sums among the transforms with events: simulated, and with four laws of K and of the values."""
    rows = []
    for t in sorted({t for _, t in cells}):
        n, zeros, own, mass = (np.concatenate([c[name] for (_, u), c in cells.items() if u == t])
                               for name in ("n", "zeros", "own", "mass"))
        k = np.arange(n.shape[1])
        lam, some = n @ k / C.BATCH, n[:, 1:].sum(1)
        z = zeros[:, 1:].sum(1)
        p, lo, hi = ratio_bootstrap(z, some)
        counted = (n * own)[:, 1:].sum(1)
        poisson = np.array([zero_of(np.exp(m * (spectrum(q, A, C.Q) - 1)), C.Q) - math.exp(-m) if m else 0.0
                            for m, q in zip(lam, mass)]) * C.BATCH
        some_poisson = C.BATCH * (1 - np.exp(-lam))
        one, all_mass = lam.mean(), (mass * lam[:, None]).sum(0) / lam.sum()
        shared = spectrum(all_mass, A, C.Q)
        own_mean = np.array([zero_of(np.exp(m * (shared - 1)), C.Q) - math.exp(-m) if m else 0.0 for m in lam]) * C.BATCH
        single = (zero_of(np.exp(one * (spectrum(all_mass, A, C.Q) - 1)), C.Q) - math.exp(-one)) / (1 - math.exp(-one))
        r1, lo1, hi1 = ratio_bootstrap(z, counted)
        r2, lo2, hi2 = ratio_bootstrap(z, poisson)
        rows.append({"time_t0": t, "transforms_with_events": int(some.sum()), "zero_sums": int(z.sum()), "share": f(p),
                     "lo": f(lo), "hi": f(hi), "counted_K": f(counted.sum() / some.sum()),
                     "poisson_in_each_instance": f(poisson.sum() / some_poisson.sum()),
                     "poisson_in_each_instance_one_mass": f(own_mean.sum() / some_poisson.sum()),
                     "one_poisson_for_all": f(single),
                     "over_counted": f"{r1:.3f}", "counted_lo": f"{lo1:.3f}", "counted_hi": f"{hi1:.3f}",
                     "over_poisson": f"{r2:.3f}", "poisson_lo": f"{lo2:.3f}", "poisson_hi": f"{hi2:.3f}"})
    return rows


def onset(cells):
    """How many instances have a wrong output at each time, and how the share of wrong outputs differs between them."""
    rows = []
    for t in sorted({t for _, t in cells}):
        wrong, silent = (np.concatenate([c[n].sum(1) for (_, u), c in cells.items() if u == t]) for n in ("wrongs", "silents"))
        share = wrong / C.BATCH
        lo, mid, hi = np.percentile(share, [5, 50, 95])
        rows.append({"time_t0": t, "instances": len(wrong), "with_a_wrong_output": int((wrong > 0).sum()),
                     "wrong_share": f(share.mean()), "instance_5_percent": f(lo), "median_instance": f(mid),
                     "instance_95_percent": f(hi), "with_a_miss": int((silent > 0).sum()), "misses": int(silent.sum()),
                     "wrong_outputs": int(wrong.sum())})
    return rows


# ------------------------------------------------------------------ one check alone
def references():
    """The weights of the references r = 0 to 3 (E0.1, the fourth E27): forward g_i^-r at output i, inverse g^j at output j
    with g = h w^r, a point of the transform."""
    q = 7681
    w, psi = find_nth_root_of_unity(256, q), find_nth_root_of_unity(512, q)
    sets = [("7681 cyclic", q, [pow(w, i, q) for i in range(256)], 1, w),
            ("7681 negacyclic", q, [pow(psi, 2 * i + 1, q) for i in range(256)], psi, w),
            ("ML-KEM, one half", 3329, points("ML-KEM")[1], 17, 289),
            ("ML-DSA", 8380417, points("ML-DSA")[1], 1753, 1753 ** 2 % 8380417)]
    for name, q, g, h, w in sets:
        n = len(g)
        yield name, "forward", q, [[pow(p, -r, q) for p in g] for r in range(C.REFERENCES)]
        rows = [h * pow(w, r, q) % q for r in range(C.REFERENCES)]
        yield name, "inverse", q, [[pow(p, j, q) for j in range(n)] for p in rows]


def pair_matrix(weights, A, q):
    """Ordered pairs of coordinates i != j with c_i a + c_j b = 0 for every a, b of A, and the ratios c_i / c_j that occur."""
    w = np.array(weights, dtype=np.int64)
    inv = np.array([pow(int(v), -1, q) for v in w], dtype=np.int64)
    out, found = np.zeros((len(A), len(A)), dtype=np.int64), set()
    for d in range(1, len(w)):
        ratio = w * np.roll(inv, d) % q                          # c_i / c_j with j = i - d
        b = (-(ratio[:, None] * A[None, :])) % q
        pos = np.searchsorted(A, b)
        i, k = np.nonzero(A[np.minimum(pos, len(A) - 1)] == b)
        np.add.at(out, (k, pos[i, k]), 1)
        found.update(ratio[i].tolist())
    return out, len(found)


def triples(weights, A, q):
    """Ordered triples of distinct coordinates with values of A and a zero sum, counted exactly."""
    w = np.array(weights, dtype=np.int64)
    v = (w[:, None] * A[None, :] % q).ravel()
    c = np.bincount(v, minlength=q)
    distinct, times = np.nonzero(c)[0], c[c > 0]
    total = 0
    for x, m in zip(distinct, times):                            # sum over x, y of c[x] c[y] c[-x - y]
        total += int(m) * int(times @ c[(q - x - distinct) % q])
    two = np.bincount((A[:, None] + A[None, :]).ravel() % q, minlength=q)
    s = np.nonzero(two)[0]
    same_two = sum(int(two[s] @ c[(-(int(ci) * s)) % q]) for ci in w)    # first two at one coordinate, third anywhere
    same_all = len(w) * int(sum(two[s] * np.isin((q - s) % q, A)))
    return total - 3 * same_two + 2 * same_all, total


def single_checks(log):
    """Every reference alone: exact shares of silent pairs and triples, and the law of K contributions."""
    rows, pairs = [], {}
    for name, side, q, refs in references():
        pairs[name, side] = np.array(refs, dtype=np.int64)
        A, n = alphabet(C.CELL_BITS, C.DAC_BITS, q), len(refs[0])
        for r, weights in enumerate(refs):
            M, cancelling = pair_matrix(weights, A, q)
            pairs[name, side, r] = M
            t, with_same = triples(weights, A, q)
            size = n * len(A)
            c = np.zeros(q)
            np.add.at(c, (np.array(weights, dtype=np.int64)[:, None] * A[None, :] % q).ravel(), 1.0 / size)
            phi = np.fft.rfft(c).real[1:]                        # the weighted values come in pairs +-v
            x, p = [], np.ones_like(phi)
            for _ in range(C.K_MAX):
                p = p * phi
                x.append(2 * float(p.sum()))
            x, top = np.array(x), float(np.abs(phi).max())
            row = {"transform": name, "side": side, "reference": r, "all_one": set(weights) == {1}, "alphabet": len(A),
                   "weighted_values": int((c > 0).sum()), "ratios_that_cancel": cancelling,
                   "silent_pairs": int(M.sum()), "pairs": n * (n - 1) * len(A) ** 2,
                   "pair_share_times_q": f"{M.sum() / (n * (n - 1) * len(A) ** 2) * q:.4g}",
                   "silent_triples": t, "triples": n * (n - 1) * (n - 2) * len(A) ** 3,
                   "triple_share_times_q": f"{t / (n * (n - 1) * (n - 2) * len(A) ** 3) * q:.4g}",
                   "largest_phi": f"{top:.4f}"}
            row.update({f"qP_{k}": f"{x[k - 1] + 1:.4g}" for k in (2, 3, 4, 8)})
            for tol in C.TOLERANCES:
                bad = np.nonzero(np.abs(x) > tol)[0]
                need = int(bad[-1]) + 2 if len(bad) else 1
                bound = math.ceil(math.log((q - 1) / tol) / -math.log(top))
                assert bound <= C.K_MAX or need < C.K_MAX - 10
                row[f"K_within_{tol:.0%}"] = need
            # the law with coordinates drawn with replacement against the integer count
            row["law_equals_count"] = abs((x[2] + 1) / q * size ** 3 / with_same - 1) < 1e-6
            rows.append(row)
        log.info(f"single checks: {name}, {side}")
    return rows, pairs


def against_transforms(pairs, log):
    """Outputs with two wrong coefficients from two events: how many each reference alone misses.

    The events of an instance lie in few rows, so its pairs repeat the same two rows and are not
    independent: the intervals resample instances. Also returned: for every instance the pairs that the
    references of G5 miss, and the numbers that the two laws of the device give.
    """
    rows, weighted = [], []

    def add(source, name, table, K, w, S, tau, instance, first_seed, instances):
        q, n = TRANSFORMS[name]
        taus = [int(t) for t in np.unique(tau)]
        mass, _, kept, _ = of_devices(name, first_seed, instances, taus, refs=pairs[table, "forward"])
        two = (K == 2) & (w == 2)
        at = np.zeros((instances, len(taus)))
        np.add.at(at, (instance[two].astype(int), np.searchsorted(taus, tau[two])), 1)
        A, one, more = alphabet(C.CELL_BITS, C.DAC_BITS, q), np.zeros((3, instances)), w >= 3
        others, missed = (w == 2) & (K > 2), np.zeros(len(K), dtype=bool)
        for r, s in enumerate(S):
            M = pairs[table, "forward", r] / (n * (n - 1))
            silent = np.bincount(instance[two][s[two] == 0].astype(int), minlength=instances)
            laws = {"mass": (at * np.einsum("ktp,pq,ktq->kt", mass, M, mass)).sum(axis=1),
                    "rows": (at * kept[:, :, r]).sum(axis=1)}
            if r in C.G5_REFERENCES:
                assert not (missed & two & (s == 0)).any()          # no output is counted twice
                missed |= two & (s == 0)
                one += np.stack([silent, laws["rows"], laws["mass"]])
            total, size = int(silent.sum()), int(two.sum())
            p, lo, hi = ratio_bootstrap(silent, at.sum(axis=1))
            elo, ehi = exact_interval(total, size)
            columns = {}
            for what, law in laws.items():
                ratio = [f"{v:.3f}" for v in ratio_bootstrap(silent, law)] if law.sum() >= C.SMALLEST_LAW else [""] * 3
                columns.update({f"exact_own_{what}": f"{law.sum() / size * q:.4g}", f"silent_of_own_{what}": f"{law.sum():.1f}",
                                f"over_own_{what}": ratio[0], f"{what}_lo": ratio[1], f"{what}_hi": ratio[2]})
            rows.append({"source": source, "transform": name, "reference": r, "outputs_with_two": size, "silent": total,
                         "share_times_q": f"{p * q:.4g}", "lo": f"{lo * q:.4g}", "hi": f"{hi * q:.4g}",
                         "exact_lo": f"{elo * q:.4g}", "exact_hi": f"{ehi * q:.4g}",
                         "exact_uniform_mass": f"{M.sum() / len(A) ** 2 * q:.4g}",
                         **columns,
                         "outputs_with_two_from_more_events": int(others.sum()), "silent_of_those": int((s[others] == 0).sum()),
                         "outputs_with_three_or_more": int(more.sum()), "silent_of_them": int((s[more] == 0).sum()),
                         "their_share_times_q": f"{(s[more] == 0).mean() * q:.4g}"})
        weighted.append(one)
        many = K >= C.POOLED[4][0]
        log.info(f"{source}, {name}: {int((S[0][many] == 0).sum())} zero sums in {int(many.sum())} transforms with "
                 f"{C.POOLED[4][0]} events or more")
        log.info(f"pairs of {source}, {name}: {int(two.sum())} outputs")

    exp, seed, instances = C.SETS[1]
    use = min(instances, C.INSTANCES_USED or instances)
    with np.load(report.latest(exp) / "records" / "transforms.npz") as z:
        m = z["instance"] < use
        add(exp, "7681", "7681 cyclic", *(z[k][m] for k in ("events", "weight")), [z[f"s{r}"][m] for r in range(3)],
            z["tau"][m], z["instance"][m], seed, use)
    with np.load(report.latest("E28") / "records" / "transforms.npz") as z:
        for name, table in (("7681", "7681 cyclic"), ("ML-KEM", "ML-KEM, one half"), ("ML-DSA", "ML-DSA")):
            key, use = f"{name}|uniform|residue|", min(C.E28_INSTANCES[name], C.INSTANCES_USED or 10 ** 6)
            m = z[key + "instance"] < use
            add("E28", name, table, *(z[key + k][m] for k in ("K", "weight")), [z[f"{key}s{r}"][m] for r in range(4)],
                z[key + "tau"][m], z[key + "instance"][m], C.E28_CASES[name], use)
    return rows, np.concatenate(weighted, axis=1)


def misses_by_instance(weighted):
    """The pairs that the references of G5 miss against the two laws of the device: in all, and instance by instance.

    The deviance 2 sum n ln(n / m) compares the counts of the instances with a law scaled to the same sum; its
    distribution comes from random allocations of the missed pairs with the shares of the law.
    """
    n, rows, rng = weighted[0].astype(int), [], np.random.default_rng(C.NULL_SEED + 1)

    def deviance(counts, share):
        m = counts.sum(axis=-1, keepdims=True) * share
        return 2 * np.where(counts > 0, counts * np.log(np.maximum(counts, 1) / np.maximum(m, 1e-300)), 0.0).sum(axis=-1)
    for name, law in (("decisions in two rows", weighted[1]), ("mass of the device", weighted[2])):
        share = law / law.sum()
        seen, null = float(deviance(n, share)), deviance(rng.multinomial(n.sum(), share, C.ALLOCATIONS), share)
        ratio, lo, hi = ratio_bootstrap(n, law)
        rows.append({"law": name, "instances": len(n), "missed": int(n.sum()), "expected": f"{law.sum():.1f}",
                     "missed_over_expected": f"{ratio:.3f}", "lo": f"{lo:.3f}", "hi": f"{hi:.3f}", "deviance": f"{seen:.1f}",
                     "deviance_of_allocations": f"{null.mean():.1f}", "allocations_lo": f"{np.percentile(null, 0.5):.1f}",
                     "allocations_hi": f"{np.percentile(null, 99.5):.1f}",
                     "allocations_larger": f"{(1 + (null >= seen).sum()) / (1 + len(null)):.4f}"})
    return rows


# ------------------------------------------------------------------ gates
def gates(tables, single):
    one = tables["by_count"][0]                                  # K = 1
    pooled = {r["K"]: r for r in tables["by_count"]}
    ones, kept = [r for r in single if r["all_one"]], tables["misses_by_instance"][0]
    return {"G1_no_zero_sum_from_one_event": one["K"] == "1" and one["zero_sums"] == 0 and one["right_outputs"] == 0,
            "G2_law_of_the_decisions_within_10_percent": all(abs(float(pooled[k]["over_decisions"]) - 1) <= 0.10
                                                             for k in ("2", "2-16", "3-16")),
            "G3_all_one_pairs_are_1_over_A": all(r["silent_pairs"] * r["alphabet"] == r["pairs"] for r in ones),
            "G4_law_equals_the_exact_count": all(r["law_equals_count"] for r in single),
            "G5_pairs_that_a_weighted_reference_misses": float(kept["lo"]) <= 1 <= float(kept["hi"])
            and float(kept["allocations_lo"]) <= float(kept["deviance"]) <= float(kept["allocations_hi"])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E6.6", "_smoke" if a.smoke else "")
    log = runs.get_logger("E6.6", stamp)
    log.info(f"E6.6 run {stamp}")
    A = alphabet(C.CELL_BITS, C.DAC_BITS, C.Q)
    freq = dict(json.loads((report.latest("E6.4") / "quantities.json").read_text())["value_freq"])
    mass64 = np.array([freq.get(int(v), 0) for v in A], dtype=float)
    cells = load(log)
    k_max = prepare(cells, A)
    uniform = by_number(np.full(len(A), 1 / len(A)), A, C.Q, k_max)
    measured = by_number(mass64 / mass64.sum(), A, C.Q, k_max)
    tables = {}
    tables["by_count"], tables["by_count_and_time"], tables["three_events"] = count_tables(cells, uniform, measured)
    tables["law_of_counts"] = law_of_counts(cells)
    tables["effect_of_counts"] = effect_of_counts(cells, A)
    tables["onset"] = onset(cells)
    single, pairs = single_checks(log)
    tables["single_checks"] = single
    tables["single_against_transforms"], weighted = against_transforms(pairs, log)
    tables["misses_by_instance"] = misses_by_instance(weighted)
    for name, rows in tables.items():
        report.table(run_dir, name, rows, log)
    g = gates(tables, single)
    for k, v in g.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / n for n in ("E6_6_config.py", "E6_6_count_laws.py")] + sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files,
                     {"records_of": {e: report.latest(e).name for e in ("E6.4", "E6.5", "E21.1", "E28")}, "gates": g})
    log.info("done")


if __name__ == "__main__":
    main()
