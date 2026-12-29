"""E25.1: do the laws of the miss probability hold on devices with fitted statistics?

E6.6 compared the closed form for K events with complete transforms of the illustrative drift
model on an array of 256 rows. E25 found that with fitted devices only small arrays have few
events. Here the transforms of E25 (parts B and C, the same instances and inputs) are simulated
again with every event kept, the zero sums are counted at every number of events, and compared
with the closed form, with independent decisions at their own probabilities, and with the law in
which all decisions of a digit see the same input bits; on the smallest arrays also with the law
that keeps the four highest bits of an input together.

Usage:  python experiments/E25.1/E25_1_law_on_devices.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E25"), str(HERE.parent / "E6.6")]
import E25_1_config as C  # noqa: E402
import E25_config  # noqa: E402
from E25_measured_devices import OMEGA, TIMES, calibration, deviations  # noqa: E402
from E6_6_count_laws import poisson_law, zero_of  # noqa: E402
from pcm_ntt import digit_law, report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.checker import Checker  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import stage_matrix  # noqa: E402

Q, KM = C.Q, C.K_MAX
LAWS = ("uniform", "mass", "decisions", "digit")
PAIRS = ("one line", "one digit", "other")
JOB = 32                                                # instances in one job
calibration = lru_cache(None)(calibration)


def cases():
    """Part, device, rows and calibration of every case of E25 parts B and C."""
    b = [("B", m, n, how) for how in C.CALIBRATIONS for m in E25_config.MODELS for n in C.ROWS]
    return b + [("C", m, n, C.CALIBRATIONS[0]) for m, n in E25_config.C_CASES]


def closed_form(mass, k_max):
    """(1/q) sum_u phi(u)^K for K = 0, ..., k_max; mass: law of one contribution on Z_q."""
    phi, p, out = np.fft.rfft(mass).conj(), np.ones(Q // 2 + 1, dtype=complex), []
    for _ in range(k_max + 1):
        out.append((2 * p.real.sum() - p[0].real) / Q)
        p = p * phi
    return np.array(out)


@lru_cache(None)
def uniform_law():
    m = np.zeros(Q)
    A = alphabet(C.CELL_BITS, C.DAC_BITS, Q)
    m[A] = 1 / len(A)
    return closed_form(m, KM)


# ------------------------------------------------------------------ laws of one instance at one time
def independent_decisions(odds, value, decision, k_max):
    """P(S = 0 | K = k), k = 0, ..., k_max, when every decision is wrong independently of the others at its own odds.

    A decision can be wrong upwards or downwards but not both, so it gives one factor 1 + z sum_l o_l e(u v_l / q) over
    its levels. The decisions with the values c and -c alone are taken together as a polynomial in z and w = e(u c / q);
    a decision that can be wrong by several levels is multiplied in by itself.
    """
    u, c = np.arange((Q + 1) // 2), np.minimum(value, Q - value)
    order = np.lexsort((c, decision))
    first = np.r_[True, decision[order][1:] != decision[order][:-1]]
    number = np.cumsum(first) - 1                                  # decisions numbered from 0
    odds, value, c = odds[order], value[order], c[order]
    own = c[first]
    several = np.zeros(len(own), dtype=bool)
    several[number[c != own[number]]] = True
    up, down = (np.bincount(number, weights=odds * s, minlength=len(own)) for s in (value == c, value != c))
    values, group = np.unique(own[~several], return_inverse=True)
    group = group.ravel()
    up, down, o = up[~several], down[~several], np.argsort(group, kind="stable")
    size = np.bincount(group, minlength=len(values))
    grid = np.zeros((2, len(values), int(size.max(initial=0))))
    at = group[o], np.arange(len(o)) - np.repeat(np.cumsum(size) - size, size)
    grid[0][at], grid[1][at] = up[o], down[o]
    g = np.zeros((len(values), k_max + 1, 2 * k_max + 1))          # coefficient of z^k w^m, m from -k_max
    g[:, 0, k_max] = 1
    for i in range(grid.shape[2]):
        a, b = grid[0][:, i, None, None], grid[1][:, i, None, None]
        old = g[:, :-1].copy()
        g[:, 1:, 1:] += a * old[:, :, :-1]
        g[:, 1:, :-1] += b * old[:, :, 1:]
    series = np.zeros((k_max + 1, len(u)), dtype=complex)
    series[0] = 1
    for i, v in enumerate(values):
        w = np.exp(2j * np.pi * (np.outer(np.arange(-k_max, k_max + 1), u) * int(v) % Q) / Q)
        F, new = g[i] @ w, series.copy()
        for j in range(1, k_max + 1):
            new[j:] += F[j] * series[:k_max + 1 - j]
        series = new
    for k in np.nonzero(several)[0]:
        m = number == k
        y = (odds[m, None] * np.exp(2j * np.pi * (np.outer(value[m], u) % Q) / Q)).sum(axis=0)
        series[1:] += y * series[:-1].copy()
    total = series[:, 0].real
    return np.divide(zero_of(series, Q), total, out=np.zeros(k_max + 1), where=total > 0)


def device_laws(lines, weights, digits, k_max, rng):
    """Laws of one array from its cell deviations alone, up to k_max events.

    lines: deviations, lines by inputs; weights: what one level of a line adds to s_0, ..., s_3 in
    digit 0. Returns P(S0 = 0 | K) for the laws mass, decisions and digit, P(K = k) and the four
    P(S_r = 0) of the digit law, P(S0 = 0, K > k_max) and the expected pairs of events by class.
    """
    n = lines.shape[1]
    one = digit_law.ones(Q, digits)
    classes, group = np.unique(one.round(3), return_inverse=True)      # digits with the same probability of a one
    size = np.zeros(digits)
    options = {}                                                       # (line, level) -> probability by digit
    factors, single = [], [[] for _ in range(C.REFERENCES - 1)]
    pairs = np.zeros(3)
    if n <= C.ENUMERATE_TO:
        b = digit_law.all_patterns(n)
        K, V, wrong, level = digit_law.of_patterns(lines, b, weights, Q)
        count = b.sum(axis=1)
        draws = []
        for g in range(len(classes)):
            p = one[group == g].mean()
            draws.append((np.nonzero(group == g)[0], K, V, wrong, level, p ** count * (1 - p) ** (n - count)))
    else:
        draws, m = [], C.PATTERNS[n]
        for d in range(digits):
            b = (rng.random((m, n)) < one[d]).astype(np.float64)
            draws.append((np.array([d]), *digit_law.of_patterns(lines, b, weights, Q), np.full(m, 1 / m)))
    for ds, K, V, wrong, level, w in draws:
        G = [digit_law.transform(K, v, w, Q, k_max) for v in V[:1]]
        rest = [digit_law.transform(K, v, w, Q, 0) for v in V[1:]]
        for lev in range(int(level.min(initial=0)), int(level.max(initial=0)) + 1):
            if lev:
                p = w @ (level == lev)
                for i in np.nonzero(p)[0]:
                    options.setdefault((int(wrong[i]), lev), np.zeros(digits))[ds] = p[i]
        size[ds] = w @ (K * (K - 1) / 2)
        for d in ds:
            factors.append((G[0], int(d)))
            for r, x in enumerate(rest):
                single[r].append((x, int(d)))
    pk, zero, total = digit_law.combine(factors, Q)
    others = [digit_law.combine(f, Q)[2] for f in single]
    law = {"digit": np.divide(zero, pk, out=np.full(k_max + 1, np.nan), where=pk > 1e-15)}
    rest_of_k = 1 - pk.sum()
    beyond = (total - zero.sum()) / rest_of_k if rest_of_k > 1e-9 else np.nan
    # independent decisions, every one at its own probability, and independent draws from their mass
    if options:
        line, lev, p = np.array([i for i, _ in options]), np.array([v for _, v in options]), np.array(list(options.values()))
        value = lev[:, None] * weights[0][line][:, None] * np.array([pow(2, d, Q) for d in range(digits)])[None] % Q
        by_line = np.zeros((len(lines), digits))
        np.add.at(by_line, line, p)
        odds = p / (1 - by_line[line])
        on = p > 0
        which = (line[:, None] * digits + np.arange(digits))[on]
        law["decisions"] = independent_decisions(odds[on], value[on], which, k_max)
        mass = np.bincount(value[on], weights=p[on], minlength=Q)
        law["mass"] = closed_form(mass / mass.sum(), k_max)
        within = lambda x, axis: float(((x.sum(axis) ** 2 - (x ** 2).sum(axis)) / 2).sum())  # noqa: E731
        all_pairs = (by_line.sum() ** 2 - (by_line ** 2).sum()) / 2
        pairs[:] = within(by_line, 1), within(by_line, 0), 0
        pairs[2] = all_pairs - pairs[0] - pairs[1]
    else:
        law["decisions"] = law["mass"] = np.full(k_max + 1, np.nan)
    return law, pk, beyond, [total, *others], pairs, float(size.sum())


def joint_law(lines, weights, digits):
    """P(S_r = 0 with events) of the four references when the high bits of an input stay together.

    A uniform input is 512 h + l with h = 0, ..., 14 and l = 0, ..., 511, but for the value q - 1 = 7680: nine free
    bits and four that take every pattern but 1111. That pattern is taken out by inclusion and exclusion: for a set T of
    inputs the factor of each high digit runs over the bit vectors with a one in all of T, and the sets add up with the
    sign (-1)^|T|. The number of sets is that of the patterns, so I use this law for the smallest arrays only. Single
    precision for the products changes a probability by less than 10^-7.
    """
    n, low = lines.shape[1], digits - C.HIGH_BITS
    size, half = 1 << n, np.arange((Q + 1) // 2)
    K, V, _, _ = digit_law.of_patterns(lines, digit_law.all_patterns(n), weights, Q)
    sign = 1 - 2 * (np.array([bin(i).count("1") for i in range(size)]) % 2)
    every = ((1 << C.HIGH_BITS) / ((1 << C.HIGH_BITS) - 1)) ** n

    def over_supersets(x):                                        # row T: sum of the rows of the patterns that contain T
        x = x / size
        for i in range(n):
            y = x.reshape(-1, 2, 1 << i, x.shape[1])
            y[:, 0] += y[:, 1]
        return x

    quiet = over_supersets((K == 0)[:, None].astype(float))[:, 0]
    none, out = quiet[0] ** low * (sign @ quiet ** C.HIGH_BITS) * every, []
    table = np.exp(2j * np.pi * np.arange(Q) / Q)
    for v in V:
        x, at = np.unique(v, return_inverse=True)
        S, phase = over_supersets(np.eye(len(x))[at.ravel()]).T, table[np.outer(half, x) % Q]
        F, first = np.empty((len(half), size), dtype=np.complex64), phase @ S[:, 0]       # frequencies by sets T
        F.real, F.imag = (y.astype(np.float32) @ S.astype(np.float32) for y in (phase.real, phase.imag))

        def at_digit(G, d):                                       # noqa: B023
            i = half * pow(2, d, Q) % Q
            f = G[np.minimum(i, Q - i)]
            f[i > Q // 2] = f[i > Q // 2].conj()
            return f

        total, high = np.ones(len(half), dtype=complex), at_digit(F, low)
        for d in range(low):
            total *= at_digit(first, d)
        for d in range(low + 1, digits):
            high *= at_digit(F, d)
        total *= high @ sign.astype(np.float32) * every
        out.append((2 * total.real.sum() - total[0].real) / Q - none)
    return np.maximum(out, 0)


def joint_law_by_number(lines, weights, digits, k_max):
    """P(S_0 = 0 | K = k) for k up to k_max and P(S_0 = 0 | K > k_max) by the same law: for every set T one product of
    generating functions, nine digits over all patterns and four over those that contain T."""
    n, low = lines.shape[1], digits - C.HIGH_BITS
    every = ((1 << C.HIGH_BITS) / ((1 << C.HIGH_BITS) - 1)) ** n
    K, V, _, _ = digit_law.of_patterns(lines, digit_law.all_patterns(n), weights[:1], Q)
    pattern, pk, zero, total = np.arange(1 << n), 0, 0, 0
    G = [digit_law.transform(K, V[0], ((pattern & T) == T) / (1 << n), Q, k_max) for T in pattern]
    for T in pattern:
        sign = every * (-1) ** bin(T).count("1")
        a, b, c = digit_law.combine([(G[0], d) for d in range(low)] + [(G[T], d) for d in range(low, digits)], Q)
        pk, zero, total = pk + sign * a, zero + sign * b, total + sign * c
    rest = 1 - pk.sum()
    law = np.divide(zero, pk, out=np.full(k_max + 1, np.nan), where=pk > 1e-15)
    return law, (total - zero.sum()) / rest if rest > 1e-9 else np.nan


# ------------------------------------------------------------------ simulation
def run_job(args):
    part, name, rows, how, first, last, out = args
    path = Path(out) / f"{part}_{name}_{rows}_{C.CALIBRATIONS.index(how)}_{first:04d}.npz"
    if path.exists():
        return
    batch, I, T = C.PARTS[part][1], last - first, len(TIMES)
    model = TraceModel(stage_matrix(rows, Q, OMEGA, C.N), Q, C.CELL_BITS, C.DAC_BITS)
    cal, digits, slices = calibration(name, C.CELL_BITS), model.Kx, model.Kw
    refs = Checker(rows, Q, pow(OMEGA, C.N // rows, Q), C.REFERENCES).C
    weights = np.stack([np.outer([pow(2, C.CELL_BITS * s, Q) for s in range(slices)], c).ravel() % Q for c in refs])
    r = {"n": np.zeros((I, T, KM + 2)), "zeros": np.zeros((I, T, KM + 2)), "right": np.zeros((I, T, KM + 2)),
         "silent": np.zeros((I, T, C.REFERENCES)), "wrong": np.zeros((I, T)), "wrong_and_zero": np.zeros((I, T, KM + 2)),
         "K": np.zeros((I, T)), "K2": np.zeros((I, T)), "several": np.zeros((I, T)), "largest": np.zeros((I, T)),
         "histogram": np.zeros((I, T, 64)), "weight": np.zeros((I, T, rows + 1)), "pairs": np.zeros((I, T, 3)),
         "pairs_that_cancel": np.zeros((I, T, 3)), "pairs_at_two": np.zeros((I, T, 3)), "drawn_patterns_miss": np.zeros((I, T)),
         "with_law": np.zeros((I, T)), "without_law": np.zeros((I, T)),
         "expected_pairs": np.full((I, T, 3), np.nan), "expected_in_one_digit": np.full((I, T), np.nan),
         "miss_of_law": np.full((I, T, C.REFERENCES), np.nan), "law_of_K": np.full((I, T, KM + 1), np.nan),
         "miss_of_joint_law": np.full((I, T, C.REFERENCES), np.nan),
         "by_joint": np.zeros((I, T, KM + 2)) if rows <= C.JOINT_BY_NUMBER else np.full((I, T, KM + 2), np.nan),
         **{f"by_{x}": np.zeros((I, T, KM + 2)) for x in LAWS}}
    tag = [C.SEED, E25_config.MODELS.index(name), C.CELL_BITS, rows, "ABC".index(part)]
    for a, k in enumerate(range(first, last)):
        rng = np.random.default_rng(tag + [k])
        D = deviations(model, name, C.CELL_BITS, cal, rng, how, np.random.default_rng(tag + [k, 7]))
        for j in range(T):
            K, S, w = np.zeros(batch, dtype=np.int64), np.zeros((C.REFERENCES, batch), dtype=np.int64), np.zeros(batch, dtype=np.int64)
            for start in range(0, batch, 512):                   # as E25, so that the inputs are the same
                size = min(512, batch - start)
                x = rng.integers(0, Q, (rows, size))
                ev = model.run(D[j], x)
                col, row, s, d, lev = ev
                K[start:start + size] = np.bincount(col, minlength=size)
                e = model.output_error(ev, size)
                w[start:start + size] = np.count_nonzero(e, axis=0)
                S[:, start:start + size] = refs @ e % Q
                r["several"][a, j] += (np.abs(lev) > 1).sum()
                r["largest"][a, j] = max(r["largest"][a, j], np.abs(lev).max(initial=0))
                add_pairs(r, a, j, ev, model.values(s, d, lev), rows, slices, digits, size, K[start:start + size])
            c = np.minimum(K, KM + 1)
            add = lambda m: np.bincount(c[m], minlength=KM + 2)  # noqa: E731
            r["n"][a, j], r["zeros"][a, j] = add(K >= 0), add(S[0] == 0)
            r["right"][a, j], r["wrong_and_zero"][a, j] = add(w == 0), add((w > 0) & (S[0] == 0))
            r["wrong"][a, j] = (w > 0).sum()
            r["silent"][a, j] = ((S == 0) & (w > 0)).sum(axis=1)
            r["K"][a, j], r["K2"][a, j] = K.sum(), (K ** 2).sum()
            r["histogram"][a, j] = np.bincount(np.minimum(K, 63), minlength=64)
            r["weight"][a, j] = np.bincount(w, minlength=rows + 1)
            laws_here(r, a, j, D[j], weights, digits, rows, batch, np.random.default_rng(tag + [k, j, 251]))
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **r)
    tmp.rename(path)


def add_pairs(r, a, j, ev, v, rows, slices, digits, size, K):
    """Pairs of events of one transform: in one line at two digits, in one digit on two lines, and the others;
    all of them, and in the transforms with two events those that add up to 0."""
    col, row, s, d, _ = ev
    if not len(col) or len(col) > 4 * C.LAW_TO * size:           # far beyond the laws: the pairs are not used
        return
    two = lambda key, m: float((lambda c: (c * (c - 1) / 2).sum())(np.bincount(key, minlength=m)))  # noqa: E731
    line = row * slices + s
    one_line = two(col * rows * slices + line, size * rows * slices)
    one_digit = two(col * digits + d, size * digits)
    r["pairs"][a, j] += one_line, one_digit, (K * (K - 1) / 2).sum() - one_line - one_digit
    m = K[col] == 2
    if m.any():
        o = np.nonzero(m)[0][np.argsort(col[m], kind="stable")]
        x, y = o[0::2], o[1::2]
        kind = np.where(line[x] == line[y], 0, np.where(d[x] == d[y], 1, 2))
        r["pairs_at_two"][a, j] += np.bincount(kind, minlength=3)
        r["pairs_that_cancel"][a, j] += np.bincount(kind[(v[x] + v[y]) % Q == 0], minlength=3)


def laws_here(r, a, j, D, weights, digits, rows, batch, rng):
    """Zero sums that every law gives for the numbers of events counted in this instance at this time."""
    n, mean = r["n"][a, j], r["K"][a, j] / batch
    if mean == 0:
        return
    if mean > C.LAW_TO:
        r["without_law"][a, j] = 1
        return
    r["with_law"][a, j] = 1
    k_max = int(min(KM, np.nonzero(n)[0].max()))
    law, pk, beyond, miss, pairs, in_one_digit = device_laws(np.concatenate(D), weights, digits, k_max, rng)
    law["uniform"] = uniform_law()[:k_max + 1]
    unseen = np.isnan(law["digit"]) & (n[:k_max + 1] > 0)         # numbers of events that no drawn pattern gives
    r["drawn_patterns_miss"][a, j] = n[:k_max + 1][unseen].sum()
    law["digit"] = np.where(unseen, law["decisions"], law["digit"])
    for x in LAWS:
        r[f"by_{x}"][a, j, :k_max + 1] = np.where(n[:k_max + 1] > 0, n[:k_max + 1] * law[x], 0)
        r[f"by_{x}"][a, j, KM + 1] = n[KM + 1] * (beyond if x == "digit" else 1 / Q) if n[KM + 1] else 0
    r["expected_pairs"][a, j], r["expected_in_one_digit"][a, j] = pairs * batch, in_one_digit * batch
    r["miss_of_law"][a, j], r["law_of_K"][a, j, :k_max + 1] = np.array(miss) * batch, pk * batch
    if rows <= C.JOINT_TO:
        r["miss_of_joint_law"][a, j] = joint_law(np.concatenate(D), weights, digits) * batch
    if rows <= C.JOINT_BY_NUMBER:
        joint, beyond = joint_law_by_number(np.concatenate(D), weights, digits, k_max)
        assert not np.isnan(joint[n[:k_max + 1] > 0]).any()
        r["by_joint"][a, j, :k_max + 1] = np.where(n[:k_max + 1] > 0, n[:k_max + 1] * joint, 0)
        r["by_joint"][a, j, KM + 1] = n[KM + 1] * beyond if n[KM + 1] else 0


# ------------------------------------------------------------------ tables
def load(part_dir):
    data = {}
    for p, m, n, how in cases():
        files = sorted(part_dir.glob(f"{p}_{m}_{n}_{C.CALIBRATIONS.index(how)}_*.npz"))
        got = []
        for f in files:
            with np.load(f) as z:
                got.append({k: z[k] for k in z.files})
        data[p, m, n, how] = {k: np.concatenate([g[k] for g in got]) for k in got[0]}
    return data


def e25_records(data, log):
    """R0: the same events, wrong outputs, misses of s0, numbers of events and weights as in the records of E25."""
    run, ok = report.latest("E25"), True
    with np.load(run / "records" / "cases.npz") as z:
        for (p, m, n, how), c in data.items():
            stem, I = f"{p}_{m}_{C.CELL_BITS}b_{n}_{E25_config.CALIBRATIONS.index(how)}__", len(c["K"])
            for mine, theirs in (("K", "events"), ("wrong", "wrong"), ("histogram", "K"), ("weight", "weight"), ("several", "several")):
                ok &= np.array_equal(c[mine], z[stem + theirs][:I])
            ok &= np.array_equal(c["silent"][..., 0], z[stem + "silent_s0"][:I])
    log.info(f"compared with the records of E25 run {run.name}: {'equal' if ok else 'DIFFERENT'}")
    return ok


def share(num, den):
    p, lo, hi = ratio_bootstrap(num, den)
    return p, lo, hi


def fmt(x, n=3):
    return "" if x is None or not np.isfinite(x) else f"{round(x, n) + 0.0:.{n}f}"


def clusters(items):
    """Sum of the arrays (instance by ...) of several cases; the two calibrations of one device and number of rows
    use the same cells and stay together."""
    groups = {}
    for (p, m, n, _), v in items:
        groups[p, m, n] = groups.get((p, m, n), 0) + v
    return np.concatenate(list(groups.values()))


def holders(z):
    """Smallest number of instances that hold half of the zero sums."""
    s = np.cumsum(np.sort(z)[::-1])
    return int(np.searchsorted(s, s[-1] / 2) + 1) if s[-1] else 0


def class_columns(lo, hi):
    return slice(lo, KM + 2) if hi is None else slice(lo, hi + 1)


def label(lo, hi):
    return f"{lo} and more" if hi is None else (str(lo) if lo == hi else f"{lo}-{hi}")


def by_count(data):
    """Zero sums at each number of events, for every number of rows and every device, against the four laws."""
    rows = []
    groups = [("all", lambda k: True)] + [(f"{n} rows", lambda k, n=n: k[2] == n) for n in C.ROWS]
    groups += [(f"{n} rows, {how.split(', ')[1]}", lambda k, n=n, how=how: k[2] == n and k[3] == how)
               for n in C.ROWS for how in C.CALIBRATIONS]
    groups += [(f"{m}, {n} rows, {how.split(', ')[1]}, {p}", lambda k, key=(p, m, n, how): k == key) for p, m, n, how in data]
    for name, keep in groups:
        items = [(k, v) for k, v in data.items() if keep(k)]
        get = {x: clusters([(k, (v[x] * v["with_law"][..., None]).sum(axis=1)) for k, v in items])
               for x in ("n", "zeros", "right", "wrong_and_zero", *(f"by_{y}" for y in (*LAWS, "joint")))}
        for lo, hi in C.CLASSES:
            at = class_columns(lo, hi)
            n, z = get["n"][:, at].sum(1), get["zeros"][:, at].sum(1)
            if n.sum() == 0:
                continue
            p, a, b = share(z, n)
            ea, eb = exact_interval(int(z.sum()), int(n.sum()))
            row = {"cases": name, "K": label(lo, hi), "transforms": int(n.sum()), "zero_sums": int(z.sum()),
                   "share_times_q": fmt(p * Q), "lo": fmt(a * Q), "hi": fmt(b * Q), "exact_lo": fmt(ea * Q), "exact_hi": fmt(eb * Q),
                   "instances_with_zero_sums": int(np.count_nonzero(z)), "instances_with_half_of_them": holders(z),
                   "right_outputs": int(get["right"][:, at].sum()), "misses": int(get["wrong_and_zero"][:, at].sum())}
            for y in (*LAWS, "joint"):
                x = get[f"by_{y}"][:, at].sum(1)
                if np.isnan(x).any():                            # the joint law by number of events: 4 rows only
                    row.update({k: "" for k in (f"law_{y}", f"over_{y}", f"{y}_lo", f"{y}_hi", f"{y}_count_lo", f"{y}_count_hi")})
                    continue
                ratio = share(z, x) if x.sum() >= C.SMALLEST_LAW else (np.nan,) * 3
                row.update({f"law_{y}": f"{abs(x.sum()):.1f}", f"over_{y}": fmt(ratio[0]), f"{y}_lo": fmt(ratio[1]),
                            f"{y}_hi": fmt(ratio[2])})
                if y in ("digit", "joint"):                      # the count alone, if the law is right
                    lo_c, hi_c = (v * n.sum() / x.sum() for v in (ea, eb)) if x.sum() >= C.SMALLEST_LAW else (np.nan,) * 2
                    row.update({f"{y}_count_lo": fmt(lo_c), f"{y}_count_hi": fmt(hi_c)})
            rows.append(row)
    return rows


def by_case(data):
    """Every case and time: numbers of events and their spread, both definitions, and each reference alone."""
    rows = []
    for (p, m, n, how), c in data.items():
        B = C.PARTS[p][1]
        for j, t in enumerate(E25_config.TIMES_S):
            K, K2, wrong = c["K"][:, j], c["K2"][:, j], c["wrong"][:, j]
            some = c["n"][:, j, 1:].sum(1)
            zeros = c["zeros"][:, j, 1:].sum(1)
            mean = K / B
            within = (K2 / B - mean ** 2).sum() / mean.sum() if mean.sum() else np.nan
            law, use = c["miss_of_law"][:, j], c["with_law"][:, j] == 1
            row = {"part": p, "device": m, "rows": n, "calibration": how.split(", ")[1], "time": t, "mean_K": f"{mean.mean():.4g}",
                   "variance_over_mean_within": fmt(within), "transforms_with_events": int(some.sum()),
                   "right_with_events": int((c["right"][:, j, 1:]).sum()), "wrong_outputs": int(wrong.sum()),
                   "zero_sums": int(zeros.sum()),
                   "zero_sums_per_event_transform_times_q": fmt(share(zeros, some)[0] * Q) if some.sum() else "",
                   "instances_with_law": int(use.sum())}
            for r in range(C.REFERENCES):
                s = c["silent"][:, j, r]
                q3 = share(s, wrong) if wrong.sum() else (np.nan,) * 3
                row.update({f"miss_s{r}_times_q": fmt(q3[0] * Q), f"lo_s{r}": fmt(q3[1] * Q), f"hi_s{r}": fmt(q3[2] * Q)})
            # the closed form with the counted numbers of events and with Poisson numbers of the same mean
            counted = c["by_uniform"][:, j, 1:].sum() if use.any() else np.nan
            digit = c["by_digit"][:, j, 1:].sum() if use.any() else np.nan
            events = some[use].sum()
            if use.any() and events:
                pk = np.array([poisson_law(x, KM + 1) for x in mean[use]])
                miss = np.append(uniform_law(), 1 / Q)
                expected = (pk[:, 1:] * miss[1:]).sum() / pk[:, 1:].sum()
                row.update({"closed_form_times_q": fmt(counted / events * Q), "closed_form_poisson_times_q": fmt(expected * Q),
                            "digit_law_times_q": fmt(digit / events * Q),
                            "counted_with_law_times_q": fmt(zeros[use].sum() / events * Q)})
            else:
                row.update({k: "" for k in ("closed_form_times_q", "closed_form_poisson_times_q", "digit_law_times_q",
                                            "counted_with_law_times_q")})
            rows.append(row)
    return rows


def pair_table(data):
    """Pairs of events by position, against independent decisions of the same devices."""
    rows = []
    groups = [(f"{n} rows, {how.split(', ')[1]}", lambda k, n=n, how=how: k[2] == n and k[3] == how)
              for how in C.CALIBRATIONS for n in C.ROWS]
    for name, keep in groups:
        items = [(k, v) for k, v in data.items() if keep(k)]
        use = [v["with_law"][..., None] == 1 for _, v in items]
        seen = clusters([(k, np.where(u, v["pairs"], 0).sum(1)) for u, (k, v) in zip(use, items)])
        exp = clusters([(k, np.where(u, np.nan_to_num(v["expected_pairs"]), 0).sum(1)) for u, (k, v) in zip(use, items)])
        dig = clusters([(k, np.where(u[..., 0], np.nan_to_num(v["expected_in_one_digit"]), 0).sum(1)) for u, (k, v) in zip(use, items)])
        cancel = clusters([(k, np.where(u, v["pairs_that_cancel"], 0).sum(1)) for u, (k, v) in zip(use, items)])
        two = clusters([(k, np.where(u, v["pairs_at_two"], 0).sum(1)) for u, (k, v) in zip(use, items)])
        for i, kind in enumerate(PAIRS):
            q3 = share(seen[:, i], exp[:, i]) if exp[:, i].sum() > C.SMALLEST_LAW else (np.nan,) * 3
            d3 = share(seen[:, i], dig) if i == 1 and dig.sum() > C.SMALLEST_LAW else (np.nan,) * 3
            rows.append({"cases": name, "pair": kind, "pairs": int(seen[:, i].sum()),
                         "share_of_pairs": fmt(seen[:, i].sum() / max(seen.sum(), 1), 4),
                         "over_independent_decisions": fmt(q3[0]), "lo": fmt(q3[1]), "hi": fmt(q3[2]),
                         "over_the_digit_law": fmt(d3[0]), "digit_lo": fmt(d3[1]), "digit_hi": fmt(d3[2]),
                         "pairs_at_K_2": int(two[:, i].sum()), "share_at_K_2": fmt(two[:, i].sum() / max(two.sum(), 1), 4),
                         "cancelling_at_K_2": int(cancel[:, i].sum())})
    return rows


def references(data):
    """Each reference alone against the digit law and, on the smallest arrays, the law with the high bits together:
    transforms whose weighted sum is 0 with events, in the cases with a law."""
    rows = []
    for n in C.ROWS:
        for r in range(C.REFERENCES):
            seen, law, joint, wrong = [], [], [], []
            for k, v in data.items():
                if k[2] != n:
                    continue
                use = v["with_law"] == 1
                none = v["law_of_K"][..., 0]                       # P(no event) times the inputs
                seen.append((k, np.where(use, v["silent"][..., r] + v["right"][..., 1:].sum(-1), 0).sum(1)))
                law.append((k, np.where(use, np.nan_to_num(v["miss_of_law"][..., r] - none), 0).sum(1)))
                joint.append((k, np.where(use, np.nan_to_num(v["miss_of_joint_law"][..., r]), 0).sum(1)))
                wrong.append((k, np.where(use, v["wrong"], 0).sum(1)))
            seen, law, joint, wrong = clusters(seen), clusters(law), clusters(joint), clusters(wrong)
            q3 = share(seen, law) if law.sum() > C.SMALLEST_LAW else (np.nan,) * 3
            j3 = share(seen, joint) if n <= C.JOINT_TO and joint.sum() > C.SMALLEST_LAW else (np.nan,) * 3
            rows.append({"rows": n, "reference": r, "wrong_outputs": int(wrong.sum()), "zero_with_events": int(seen.sum()),
                         "digit_law": f"{law.sum():.1f}", "over_law": fmt(q3[0]), "lo": fmt(q3[1]), "hi": fmt(q3[2]),
                         "joint_law": f"{joint.sum():.1f}" if n <= C.JOINT_TO else "",
                         "over_joint_law": fmt(j3[0]), "joint_lo": fmt(j3[1]), "joint_hi": fmt(j3[2])})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E25.1", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E25.1", stamp)
    log.info(f"E25.1 run {stamp}" + (" resumed" if a.resume else ""))
    assert (report.latest("E25") / "records" / "cases.npz").exists(), "the records of E25 are needed: attached to the releases"
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    jobs = [(p, m, n, how, i, min(i + JOB, C.PARTS[p][0]), str(part)) for p, m, n, how in cases() for i in range(0, C.PARTS[p][0], JOB)]
    with ProcessPoolExecutor(2) as ex:
        for k, _ in enumerate(ex.map(run_job, jobs), 1):
            if k % 20 == 0 or k == len(jobs):
                log.info(f"jobs done: {k} of {len(jobs)}")
    data = load(part)
    same = e25_records(data, log)
    counts, table, pairs, refs = by_count(data), by_case(data), pair_table(data), references(data)
    for name, rows in (("cases", table), ("by_count", counts), ("pairs", pairs), ("references", refs)):
        report.table(run_dir, name, rows, log)
    (run_dir / "records").mkdir(exist_ok=True)
    np.savez_compressed(run_dir / "records" / "cases.npz", **{f"{p}_{m}_{n}_{C.CALIBRATIONS.index(how)}__{k}": v
                                                              for (p, m, n, how), c in data.items() for k, v in c.items()})
    unseen = sum(float(v["drawn_patterns_miss"].sum()) for v in data.values())
    log.info(f"transforms with a number of events that the drawn patterns do not give (law of independent decisions there): {unseen:.0f}")
    single = sum(int(v["zeros"][..., 1].sum()) for v in data.values())
    ratio = {r["cases"]: r for r in counts if r["K"] == "2 and more" and (r["cases"] == "all" or r["cases"].endswith(" rows"))}
    enough = {k: float(r["over_digit"]) for k, r in ratio.items() if float(r["law_digit"]) >= C.G2_LAW}
    log.info(f"zero sums with one event: {single}; simulated over digit law, two events and more: {enough}")
    tested = [r for r in refs if r["reference"] == 0 and r["rows"] <= C.JOINT_TO and float(r["joint_law"]) >= C.G2_LAW]
    gates = {"R0_same_transforms_as_E25": bool(same), "G1_no_zero_sum_with_one_event": single == 0,
             "G2_digit_law_within_10_percent": all(abs(v - 1) <= C.G2_TOLERANCE for v in enough.values()),
             "G3_joint_law_within_10_percent": all(abs(float(r["over_joint_law"]) - 1) <= C.G2_TOLERANCE for r in tested)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / n for n in ("E25_1_config.py", "E25_1_law_on_devices.py")]
    files += [HERE.parent / "E25" / n for n in ("E25_config.py", "E25_g1_aihwkit.py", "E25_measured_devices.py")]
    files += [HERE.parent / "E6.6" / n for n in ("E6_6_config.py", "E6_6_count_laws.py")]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py")) + sorted((runs.ROOT / "third_party").rglob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files,
                     {"gates": gates, "zero_sums_with_one_event": single, "over_digit_law": enough})
    log.info("done")


if __name__ == "__main__":
    main()
