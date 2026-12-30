#!/usr/bin/env python3
"""Independent check of E7.2 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E7.2, with those of E1, E6.5, E7.1 and E19.2 for the drift, the common input
bits, equal values and the references. The arrays, the counts, the four laws, the boundaries and the tables are mine. The
laws I compute without characteristic functions: I carry the distribution of the sum of a reference over the 7681
residues, event by event for the laws of the values, line by line for that of the lines, digit by digit for that of the
digits. From src/pcm_ntt I take the bootstrap, from the check of E29.3 the comparison of tables and text. Run it from
the top of the repository:

    python3 -B experiments/E7.2/independent/e7_2_check.py --run results/E7.2/<run> [--cache DIR]

It writes <run>/independent_check.txt: one line per item, PASS or FAIL with the numbers, and the total.
`--selftest DIR` plants errors in copies under DIR and shows that the items catch them; it writes nothing into the run.

What I check:
 A. the run: its plan, the hashes of the code, the tables of the log against the csv files;
 B. the drift scales of both parts from their definition, normal residuals of the lines; what the protocol says of time,
    of the alphabets and of E7.1, E19.2 and E19.3;
 C. one instance of each of the 16 geometries built again from its seeds at all scales: every count, the four laws, the
    chance of no event, the numbers of events from which the values law stays within the tolerance;
 D. what the law of the digits is worth: from two halves of its inputs, and where the events of 8-bit digits lie;
 E. arrays with seeds of my own: their misses against the law of the digits;
 F. by_mean_events.csv, boundaries.csv, fitted_devices.csv and spread_over_instances.csv from the records, every column;
 G. the second part: one instance of each of the four geometries from its seeds at one scale, one of the repetition of the
    last count, and every column; the same count with inputs of my own;
 H. the gate;
 I. the Record: its tables cell by cell, and every sentence with its numbers and its words from my values. A sentence that
    no item holds is a failure.

What the protocol leaves open I found by trying it against the records: the arrays of fitted_devices.csv are resampled in
the order of their files for E25.2 and in alphabetical order for E25.1, and an array counts once with all its times of a
class together.
"""
import argparse
import collections
import importlib.util
import json
import math
import os
import pickle
import re
import shutil
import sys
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location("e29_3_check", ROOT / "experiments/E29.3/independent/e29_3_check.py")
staged = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(staged)

from pcm_ntt.stats import ratio_bootstrap  # noqa: E402

before, Report, read_csv, edit, edit_cell = staged.before, staged.Report, staged.read_csv, staged.edit, staged.edit_cell
EXP = "E7.2"
PROTOCOL = "experiments/E7.2/E7_2_protocol.md"
Q, N, OMEGA, BITS = 7681, 256, 5685, 13
GEOMETRIES = [(c, d) for c in (1, 2, 3, 4) for d in (1, 2, 4, 8)]
WIDE = [(3, 8), (4, 4), (4, 8)]                                       # where equal values need more than 20 events
MEANS, MEANS_WIDE = [5, 10, 14, 20, 28, 40, 80], [10, 20, 40, 80, 113, 160, 226, 320, 452, 640]
INSTANCES, BATCH, CHUNK, K_TOP, TOLERANCES = 16, 2048, 1024, 1200, [0.1, 0.01]
FIRST = {1: 2048, 2: 4096, 4: 8192, 8: 16384}                         # first inputs by the bits of a digit
COUNT_INPUTS = 262144
COUNT_MEANS = {1: [10, 14, 20, 28, 40, 80], 2: [20, 40, 80, 160], 3: [40, 80, 160, 226, 320], 4: [80, 160, 320, 452, 640]}
CLASSES = [(1, 5), (5, 10), (10, 20), (20, 40), (40, 80), (80, 160), (160, None)]
LAWS = ["uniform", "values", "lines", "digits"]
SOURCES = {"E21.1": "20261224_2311", "E25.1": "20261229_2134", "E25.2": "20261229_2230"}
MY_SEED = 7201


# ---------------------------------------------------------------- arrays and events
MATRIX = np.array([[pow(OMEGA, a * b % N, Q) for b in range(N)] for a in range(N)], dtype=np.int64)
SIGN = np.where(np.arange(N) % 2 == 0, 1, -1)                         # what s_128 sees of an output


def parts(bits):
    """The number of slices or digits of 13 bits."""
    return -(-BITS // bits)


def lines_of(c):
    """The levels of all cells, slices one under the other: lines (slice, output) by inputs."""
    return np.concatenate([MATRIX >> c * s & (1 << c) - 1 for s in range(parts(c))]).astype(float)


def weights(c, d):
    """What one level of a slice and a digit is worth mod q."""
    return np.array([[pow(2, c * s + d * i, Q) for i in range(parts(d))] for s in range(parts(c))], dtype=np.int64)


def digits_of(x, d):
    return [(x >> d * i & (1 << d) - 1).astype(float) for i in range(parts(d))]


def drift_scales(c, d, means):
    """The scales for the given mean numbers of events: the residual of a line is normal with the variance s^2 sum (w x)^2
    over its cells w and digits x, over 24 inputs; to three digits."""
    x = np.random.default_rng(720).integers(0, Q, (N, 24))
    square = lines_of(c) ** 2
    spread, often = np.unique(np.concatenate([(square @ v ** 2).ravel() for v in digits_of(x, d)]), return_counts=True)
    spread, out = np.sqrt(spread), []
    for mean in means:
        low, high = 1e-7, 1.0
        for _ in range(60):
            s = math.sqrt(low * high)
            events = 2 * (often * before.normal_below(-0.5 / np.maximum(s * spread, 1e-12))).sum() / 24
            low, high = (s, high) if events < mean else (low, s)
        out.append(float(f"{s:.3g}"))
    return out


def exponents(c, d, k, mine=False):
    """The normal draws of all cells, a generator for every slice."""
    seed = (lambda s: [MY_SEED, 0, c, d, k, s]) if mine else (lambda s: [7200, c, d, k, s])
    return np.concatenate([np.random.default_rng(seed(s)).standard_normal((N, N)) for s in range(parts(c))])


def drawn(seed, size):
    rng = np.random.default_rng(seed)
    return np.concatenate([rng.integers(0, Q, (N, CHUNK)) for _ in range(size // CHUNK)], axis=1)


def levels(D, x, d):
    """The level by which every conversion is wrong: digit by digit, lines by transforms."""
    return [np.rint(D @ v).astype(np.int32) for v in digits_of(x, d)]


def sums_of(level, digit, w, reference):
    """What a reference sees of the events of one digit."""
    sign = SIGN[:, None] if reference else 1
    return sum((level[s * N:(s + 1) * N].astype(np.int64) * sign).sum(axis=0) * w[s, digit] for s in range(len(w))) % Q


def counted(L, w):
    """Events, transforms with events, wrong ones, events of more than one level, and the misses of both references."""
    K = sum((level != 0).sum(axis=0) for level in L)
    e = sum(level[s * N:(s + 1) * N].astype(np.int64) * w[s, i] for i, level in enumerate(L) for s in range(len(w))) % Q
    bad = e.any(axis=0)
    missed = [int((bad & ((e * v).sum(axis=0) % Q == 0)).sum()) for v in (1, SIGN[:, None])]
    return K, dict(events=int(K.sum()), with_events=int((K > 0).sum()), wrong=int(bad.sum()),
                   outside=int(sum((np.abs(level) > 1).sum() for level in L)), missed=np.array(missed))


# ---------------------------------------------------------------- the four laws
def shifted(v, by):
    return np.concatenate([v[-by:], v[:-by]]) if by else v


def after_draws(mass, top):
    """P(S = 0 | K) for K = 0 to `top` events whose values are drawn independently from `mass` over the residues: the
    distributions after up to top / 2 draws, one draw after the other until they are flat, and from two of them that of the
    sum of both."""
    at = np.flatnonzero(mass)
    p, v = mass[at] / mass.sum(), np.zeros(Q)
    v[0] = 1.0
    kept, out = [v], np.zeros(top + 1)
    while len(kept) <= (top + 1) // 2 and np.ptp(v) > 1e-17:
        v = sum(b * shifted(v, a) for a, b in zip(at.tolist(), p.tolist()))
        kept.append(v)
    back = -np.arange(Q) % Q
    for K in range(top + 1):
        a, b = min(K // 2, len(kept) - 1), min(K - K // 2, len(kept) - 1)
        out[K] = kept[a] @ kept[b][back]
    return out


def equal_values(c, d):
    """The alphabet of E7.1, every value once: plus and minus what one level of a slice and a digit is worth."""
    mass = np.zeros(Q)
    for v in weights(c, d).ravel().tolist():
        mass[[v, -v % Q]] = 1
    return mass


def values_seen(L, w, reference):
    """How often a reference sees every value among the events."""
    mass = np.zeros(Q)
    for i, level in enumerate(L):
        for s in range(len(w)):
            for odd in (0, 1):
                seen, often = np.unique(level[s * N + odd:(s + 1) * N:2], return_counts=True)
                for a, b in zip(seen.tolist(), often.tolist()):
                    if a:
                        mass[a * int(w[s, i]) * (-1 if odd and reference else 1) % Q] += b
    return mass


def law_of_the_lines(L, w, reference):
    """P(S = 0) and P(K = 0), every line in every digit giving each of its levels with its own chance, independently of all
    others: the distribution of the sum is carried from line to line."""
    v, none, size = np.zeros(Q), 1.0, L[0].shape[1]
    v[0] = 1.0
    for i, level in enumerate(L):
        for line in np.flatnonzero(level.any(axis=1)).tolist():
            seen, often = np.unique(level[line], return_counts=True)
            s, output = divmod(line, N)
            unit = int(w[s, i]) * (int(SIGN[output]) if reference else 1)
            v = sum(n / size * shifted(v, a * unit % Q) for a, n in zip(seen.tolist(), often.tolist()))
            none *= float(often[seen == 0].sum() / size)
    return float(v[0]), none


def law_of_the_digits(sums, quiet):
    """The same with independent digits and what happens within a digit taken as it was seen: `sums` are the sums of every
    digit, input by input, `quiet` whether it has no event."""
    v, none = np.zeros(Q), 1.0
    v[0] = 1.0
    for i, (S, free) in enumerate(zip(sums, quiet)):
        none *= float(free.mean())
        share = np.bincount(S, minlength=Q) / len(S)
        if i == len(sums) - 1:
            return float((share * v[-np.arange(Q) % Q]).sum()), none
        v = sum(share[a] * shifted(v, a) for a in np.flatnonzero(share).tolist())


def share_missed(zero, none):
    return (zero - none) / (1 - none)


def from_which(P, tolerance):
    """The number of events from which q P(S = 0 | K) stays within the tolerance."""
    beyond = np.flatnonzero(np.abs(P[1:] * Q - 1) > tolerance)
    return int(beyond[-1]) + 2 if len(beyond) else 1


def digits_law(L, w, reference, part=slice(None)):
    return share_missed(*law_of_the_digits([sums_of(v[:, part], i, w, reference) for i, v in enumerate(L)],
                                           [~v[:, part].any(axis=0) for v in L]))


def one_array(c, d, k, scale, j):
    """The records of one instance at one scale: the chances from the first inputs, the counts from the second."""
    D, w = lines_of(c) * np.expm1(-scale * exponents(c, d, k)), weights(c, d)
    F = levels(D, drawn([721, c, d, k, j, 0], FIRST[d]), d)
    L = levels(D, drawn([721, c, d, k, j, 1], BATCH), d)
    K, out = counted(L, w)
    out["first_events"] = sum(int(np.count_nonzero(v)) for v in F) / FIRST[d]
    out["beyond"] = int((K > K_TOP).sum())
    out["by_digit"] = np.array([np.count_nonzero(v) for v in F])
    some, half = out["with_events"], FIRST[d] // 2
    P = after_draws(equal_values(c, d), int(K.max()))
    law, limits, halves = np.zeros((2, 4)), np.zeros((2, 2), int), np.zeros((2, 2))
    for r in (0, 1):
        own = after_draws(values_seen(F, w, r), K_TOP)
        zero, none = law_of_the_lines(F, w, r)
        law[r] = P[K[K > 0]].sum(), own[K[K > 0]].sum(), some * share_missed(zero, none), some * digits_law(F, w, r)
        limits[r] = [from_which(own, t) for t in TOLERANCES]
        halves[r] = [some * digits_law(F, w, r, part) for part in (slice(half), slice(half, None))]
    return out | dict(law=law, none=none, K_values=limits, halves=halves)


def own_array(c, d, k, scale, j, size):
    """An array with seeds of my own: the misses of both references and what the law of the digits expects."""
    D, w = lines_of(c) * np.expm1(-scale * exponents(c, d, k, mine=True)), weights(c, d)
    F = levels(D, drawn([MY_SEED, 1, c, d, k, j], FIRST[d]), d)
    K, out = counted(levels(D, drawn([MY_SEED, 2, c, d, k, j], size), d), w)
    half = FIRST[d] // 2
    return out | dict(law=np.array([out["with_events"] * digits_law(F, w, r) for r in (0, 1)]), halves=np.array([[
        out["with_events"] * digits_law(F, w, r, part) for part in (slice(half), slice(half, None))] for r in (0, 1)]))


def counted_array(c, k, scale, j, seed=None, size=COUNT_INPUTS):
    """One instance of the second part at one scale, digits of 8 bits."""
    D, w, rng = lines_of(c) * np.expm1(-scale * exponents(c, 8, k)), weights(c, 8), np.random.default_rng(seed or [722, c, k, j])
    total = collections.Counter()
    for _ in range(size // CHUNK):
        L = levels(D, rng.integers(0, Q, (N, CHUNK)), 8)
        r = counted(L, w)[1]
        total.update({n: r[n] for n in ("events", "with_events", "wrong")})
        total.update({"upper_digit": int(np.count_nonzero(L[1])), "s_0": int(r["missed"][0]), "s_128": int(r["missed"][1])})
    return {n: total[n] for n in ("events", "with_events", "wrong", "upper_digit")} | {"missed": np.array([total["s_0"], total["s_128"]])}


# ---------------------------------------------------------------- the long part, kept in a cache
def means_of(g):
    return MEANS_WIDE if g in WIDE else MEANS


def instance_of(c, d):
    """The instance of a geometry that I build again."""
    return (5 * c + 3 * int(math.log2(d)) + 2) % INSTANCES


OWN = {(1, 1): 4096, (1, 4): 8192, (2, 2): 8192, (3, 1): 8192, (3, 4): 8192, (4, 4): 8192}   # my own arrays: inputs
OWN_INSTANCES, OWN_SCALES = 6, 2
REPEATED, REPEATED_MEANS, AGAIN_ONCE_MORE = 1048576, [640, 900], (3, 0)   # the last count once more: inputs, means, my instance
AGAIN = {1: (13, 0), 2: (6, 1), 3: (11, 2), 4: (3, 0)}                # second part: instance and scale by the bits of a cell


def heavy(cache):
    def once(name, work):
        path = Path(cache) / f"{name}.pkl" if cache else None
        if path and path.exists():
            return pickle.loads(path.read_bytes())
        value = work()
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pickle.dumps(value))
        print(f"    {name}", file=sys.stderr, flush=True)
        return value
    h = {"scales": once("scales", lambda: {g: drift_scales(*g, means_of(g)) for g in GEOMETRIES}),
         "count scales": once("count_scales", lambda: {c: drift_scales(c, 8, COUNT_MEANS[c]) for c in COUNT_MEANS}),
         "repeated scales": once("repeated_scales", lambda: drift_scales(4, 8, REPEATED_MEANS))}
    h["again"] = {g: once("again_%d_%d" % g, lambda: [one_array(*g, instance_of(*g), s, j) for j, s in enumerate(h["scales"][g])])
                  for g in GEOMETRIES}
    h["own"] = {g: once("own_%d_%d" % g, lambda: [[own_array(*g, k, h["scales"][g][j], j, size) for j in range(OWN_SCALES)]
                                                  for k in range(OWN_INSTANCES)]) for g, size in OWN.items()}
    h["counts"] = {c: once(f"count_{c}", lambda: counted_array(c, k, h["count scales"][c][j], j)) for c, (k, j) in AGAIN.items()}
    h["last scale"] = once("last_scale", lambda: np.array([
        counted_array(4, k, h["count scales"][4][4], 4, seed=[MY_SEED, 3, 4, k, 4])["missed"] for k in range(INSTANCES)]))
    h["repetition"] = once("repetition", lambda: counted_array(4, AGAIN_ONCE_MORE[0], h["count scales"][4][4], AGAIN_ONCE_MORE[1], seed=[
        723, 4, *AGAIN_ONCE_MORE], size=REPEATED))
    h["equal"] = once("equal", lambda: {g: (int(equal_values(*g).sum()), *(from_which(P, t) for t in TOLERANCES))
                                        for g in GEOMETRIES for P in [after_draws(equal_values(*g), K_TOP)]})
    return h


# ---------------------------------------------------------------- intervals and boundaries
def exact_interval(k, n):
    """Clopper-Pearson, 2.5 % in each tail; for a count of 0 the one-sided 95 % limit. The logarithm of the binomial
    coefficient is added up factor by factor, so that n may be tens of millions."""
    k, n = int(k), int(n)
    if not k:
        return 0.0, 1 - 0.05 ** (1 / n)
    j = np.arange(k + int(60 * math.sqrt(k + 1)) + 51)
    coefficient = np.concatenate([[0.0], np.cumsum(np.log(n - j[:-1]) - np.log(j[1:]))])

    def tail(p, use):
        logs = coefficient[use] + j[use] * math.log(p) + (n - j[use]) * math.log1p(-p)
        return math.exp(logs.max()) * float(np.exp(logs - logs.max()).sum())
    out = []
    for use, low, high, rising in ((slice(k, None), k / n * 1e-6, k / n, True),
                                   (slice(0, k + 1), k / n, (k + 10 * math.sqrt(k) + 30) / n, False)):
        for _ in range(100):
            p = (low + high) / 2
            low, high = (low, p) if (tail(p, use) > 0.025) == rising else (p, high)
        out.append((low + high) / 2)
    return tuple(out)


def boundary(events, shares, tolerance, above_only=False):
    """('', '<' or '>') and the mean number of events from which the shares stay within the tolerance of 1/q, or no more than the
    tolerance above it."""
    excess = np.asarray(shares, float) * Q - 1
    excess = excess if above_only else np.abs(excess)
    beyond = np.flatnonzero(excess > tolerance)
    if not len(beyond):
        return "<", float(events[0])
    i = int(beyond[-1])
    if i == len(events) - 1:
        return ">", float(events[-1])
    a, b = math.log(excess[i]), math.log(max(excess[i + 1], tolerance / 10))
    part = (a - math.log(tolerance)) / (a - b)
    return "", math.exp((1 - part) * math.log(events[i]) + part * math.log(events[i + 1]))


def printed(pair):
    return pair[0] + f"{pair[1]:.3g}"


# ---------------------------------------------------------------- the tables from the records
def load_records(run):
    with np.load(run / "records" / "instances.npz") as z:
        a = {g: {k.split("__")[1]: z[k] for k in z.files if k.startswith("%d_%d__" % g)} for g in GEOMETRIES}
    return a


def over_law(missed, law):
    return {f"counted_over_{law[1]}{end}": float(v) for end, v in zip(("", "_lo", "_hi"), ratio_bootstrap(missed, law[0]))}


def by_mean_events(a, scales):
    rows = []
    for (c, d), z in a.items():
        for j, scale in enumerate(scales[c, d]):
            some, missed, law = z["with_events"][:, j], z["missed"][:, j].sum(axis=1), z["law"][:, j].sum(axis=1)
            n = 2 * int(some.sum())
            row = {"cell_bits": c, "digit_bits": d, "drift_scale": scale,
                   "mean_events": float(z["events"][:, j].sum()) / (INSTANCES * BATCH), "with_events": int(some.sum()),
                   "wrong_outputs": int(z["wrong"][:, j].sum()),
                   "levels_above_1": float(z["outside"][:, j].sum() / z["events"][:, j].sum())}
            row |= {f"{name}_times_q": float(law[:, i].sum()) / n * Q for i, name in enumerate(LAWS)}
            row |= {"missed": int(missed.sum())}
            row |= {k: Q * float(v) for k, v in zip(("counted_times_q", "lo", "hi"), ratio_bootstrap(missed, 2 * some))}
            row |= {k: Q * v for k, v in zip(("exact_lo", "exact_hi"), exact_interval(missed.sum(), n))}
            row |= {"predicted_by_digits": float(law[:, 3].sum())}
            rows.append(row | over_law(missed, (law[:, 2], "lines")) | over_law(missed, (law[:, 3], "digits")))
    return rows


def boundaries(a):
    rows = []
    for (c, d), z in a.items():
        missed, law, some = z["missed"].sum(axis=(1, 2)), z["law"].sum(axis=2), 2 * z["with_events"]
        row = {"cell_bits": c, "digit_bits": d, "missed": int(missed.sum())}
        row |= over_law(missed, (law[:, :, 2].sum(axis=1), "lines")) | over_law(missed, (law[:, :, 3].sum(axis=1), "digits"))
        mean, share = z["events"].sum(axis=0) / (INSTANCES * BATCH), law.sum(axis=0) / some.sum(axis=0)[:, None]
        for t, tolerance in enumerate(TOLERANCES):
            name = f"{100 * tolerance:.0f}%"
            row |= {f"{v}_{name}": printed(boundary(mean, share[:, i], tolerance)) for i, v in enumerate(LAWS)}
            own = [boundary(z["events"][k] / BATCH, law[k, :, 3] / some[k], tolerance) for k in range(INSTANCES)]
            own = [math.inf if mark == ">" else v for mark, v in own]
            row |= {f"digits_{name}_median_instance": f"{np.median(own):.3g}", f"digits_{name}_largest_instance": f"{max(own):.3g}"}
            if d == 8:                                                # not given: the law is a count over the first inputs
                row |= {k: "" for k in row if k.startswith(f"digits_{name}")}
            inside = np.flatnonzero(np.abs(share[:, 1] * Q - 1) <= tolerance)
            K = z["K_values"][:, inside[0] if len(inside) else -1, :, t].max(axis=1)
            row |= {f"K_own_values_{name}_median_instance": float(np.median(K)), f"K_own_values_{name}_largest_instance": int(K.max())}
        rows.append(row)
    return rows


def label(low, high):
    return f"{low} to {high}" if high else f"{low} and more"


def fitted_devices():
    """The misses of s_0 in the arrays of E25.1 (part B) and E25.2 by the mean number of events of an array at one time; an
    array counts with all its times of the class together."""
    kept, order = {}, {}
    for name in ("E25.1", "E25.2"):
        with np.load(ROOT / "results" / name / SOURCES[name] / "records" / "cases.npz") as z:
            names = list(dict.fromkeys(k.rsplit("__", 1)[0] for k in z.files))
            order[name] = names
            for k in names:
                kept[name, k] = z[f"{k}__K"] / z[f"{k}__n"].sum(axis=-1), z[f"{k}__wrong"], z[f"{k}__silent"][:, :, 0]
    digit = {k: int(k.split("_")[1]) for k in order["E25.2"]}
    groups = [("1-bit cells, 1-bit digits", [("E25.1", k) for k in sorted(order["E25.1"]) if k.startswith("B_")]),
              ("other geometries, digits of 1 bit", [("E25.2", k) for k in order["E25.2"] if digit[k] == 1 and k[:4] != "1_1_"]),
              ("digits of 2 bits and more", [("E25.2", k) for k in order["E25.2"] if digit[k] > 1])]
    rows = []
    for name, keys in groups:
        for low, high in CLASSES:
            cases, wrong, missed = 0, [], []
            for key in keys:
                mean, w, m = kept[key]
                use = (mean >= low) & (mean < (high or math.inf))
                cases += int(use.any())
                some = use.any(axis=1)
                wrong += (w * use).sum(axis=1)[some].tolist()
                missed += (m * use).sum(axis=1)[some].tolist()
            wrong, missed = np.array(wrong), np.array(missed)
            row = {"geometries": name, "mean_events": label(low, high), "cases": cases, "arrays": len(wrong),
                   "wrong_outputs": int(wrong.sum()), "missed_by_s0": int(missed.sum())}
            row |= {k: Q * float(v) for k, v in zip(("times_q", "lo", "hi"), ratio_bootstrap(missed, wrong))}
            rows.append(row | {k: Q * v for k, v in zip(("exact_lo", "exact_hi"), exact_interval(missed.sum(), wrong.sum()))})
    return rows


def quantile(values, weight, at):
    order = np.argsort(values, kind="stable")
    return float(values[order][np.searchsorted(np.cumsum(weight[order]) / weight.sum(), at)])


def spread_over_instances():
    """The misses of s_0 in the instances of E21.1, and the percentiles that binomial counts with one share for all would have,
    from their distribution."""
    with np.load(ROOT / "results/E21.1" / SOURCES["E21.1"] / "records" / "transforms.npz") as z:
        time, weight, s0, instance = (z[k] for k in ("tau", "weight", "s0", "instance"))
    rows = []
    for t in np.unique(time).tolist():
        at = (time == t) & (weight > 0)
        wrong = np.bincount(instance[at])
        missed = np.bincount(instance[at & (s0 == 0)], minlength=len(wrong))
        some = wrong >= 200
        if not some.any():
            continue
        w, m = wrong[some].astype(float), missed[some]
        x, p = Q * m / w, m.sum() / w.sum()
        counts = np.arange(int(m.max()) + 200)
        chance = [np.cumsum(np.concatenate([[n * math.log1p(-p)], np.log((n - counts[:-1]).clip(1)) - np.log(counts[1:])
                                            + math.log(p) - math.log1p(-p)])) for n in w]
        values, each = np.concatenate([Q * counts / n for n in w]), np.exp(np.concatenate(chance))
        row = {"time_t0": t, "instances": int(some.sum()), "wrong_outputs": int(w.sum()), "missed": int(m.sum()), "times_q": Q * float(p)}
        row |= {k: float(np.percentile(x, v)) for k, v in (("instances_5%", 5), ("median", 50), ("instances_95%", 95))}
        row |= {"largest": float(x.max())} | {k: quantile(values, each, v) for k, v in (("counting_5%", 0.05), ("counting_median", 0.5),
                                                                                        ("counting_95%", 0.95))}
        row["spread_beyond_counting"] = math.sqrt(max(x.var() - x.mean() * Q * (1 / w).mean(), 0))
        rows.append(row)
    return rows


# ---------------------------------------------------------------- A. the run
PLAN = {"BATCH": BATCH, "CHUNK": CHUNK, "CLASSES": [[a, b or 10 ** 9] for a, b in CLASSES], "COUNT_INPUTS": COUNT_INPUTS,
        "COUNT_MEANS": {str(c): v for c, v in COUNT_MEANS.items()}, "COUNT_SEED": 722,
        "FIRST_INPUTS": {str(d): v for d, v in FIRST.items()}, "FIRST_SEED": 7200, "G1_TOLERANCE": 0.1,
        "GEOMETRIES": [list(g) for g in GEOMETRIES], "INPUT_SEED": 721, "INSTANCES": INSTANCES,
        "K_TOP": K_TOP, "MEANS": MEANS, "MEANS_WIDE": MEANS_WIDE, "N": N, "Q": Q, "SCALE_INPUTS": 24, "SCALE_SEED": 720,
        "SPREAD_WRONG": 200, "TOLERANCES": TOLERANCES, "WIDE": [list(g) for g in WIDE]}
KEYS = {"by_mean_events": ["cell_bits", "digit_bits", "drift_scale"], "boundaries": ["cell_bits", "digit_bits"],
        "fitted_devices": ["geometries", "mean_events"], "spread_over_instances": ["time_t0"],
        "counts_digits_of_8_bits": ["cell_bits", "drift_scale"], "counts_again": ["cell_bits", "drift_scale"]}


def section_run(rep, run, log):
    rep.say("A. the run")
    cfg = json.loads((run / "config.json").read_text())
    names = sorted(set(PLAN) | set(cfg["config"]))
    wrong = [k for k in names if PLAN.get(k) != cfg["config"].get(k)]
    rep.item("the plan is that of the protocol, and the records that it names", not wrong and cfg["records"] == SOURCES,
             f"{len(names)} entries, " + ", ".join(f"{k} {v}" for k, v in SOURCES.items()) + (f"; differ: {wrong}" if wrong else ""))
    changed = [f for f, h in cfg["files"].items() if not (ROOT / f).exists() or before.sha256(ROOT / f) != h]
    rep.item("the code of the run is the code of the repository", cfg["files"] and not changed,
             f"{len(cfg['files'])} hashes" + (f", differ: {changed}" if changed else ""))
    text = [re.sub(r"^\[[^]]*\] ", "", v) for v in log.splitlines()]
    cells = lambda v: [x for x in re.split(r"\s{2,}", v.strip()) if x]  # noqa: E731
    twice, other = [], collections.defaultdict(list)
    for name in KEYS:
        rows = read_csv(run / f"{name}.csv")
        written = [[cells(v) for v in text[i + 1:i + len(rows) + 2]] for i, v in enumerate(text) if v == name]
        twice += [] if len(written) == (1 if name == "counts_again" else 2) else [f"{name}: {len(written)} times"]
        mine = [list(rows[0])] + [[v for v in r.values() if v != ""] for r in rows]
        rep.item(f"{name}.csv is the last table of that name in the log", written and written[-1] == mine,
                 f"{len(rows)} rows, {len(rows[0])} columns")
        for old in written[:-1]:
            for row, first in zip(rows, old[1:]):
                # the numbers of an earlier writing: the same cells, but for the boundaries for digits of 8 bits
                now = [v for k, v in row.items() if v != "" or (name == "boundaries" and len(first) == len(row))]
                if len(first) != len(now):
                    twice.append(f"{name}: a row of {len(first)} cells")
                    continue
                for a, b in zip(first, now):
                    free = row.get("digit_bits") == "8" and ((name == "boundaries" and b == "") or (
                        name == "counts_digits_of_8_bits" and a is first[-1]))
                    if a != b:
                        (other[name] if free else twice).append(f"{a} now {b or 'blank'}")
    rep.item("every table but counts_again stands twice in the log, with the same numbers but for boundaries for digits of 8 bits: those "
             "of the law of the digits are no longer given, that of the counts is now taken only above 1/q", not twice
             and len(other["boundaries"]) == 24 and
             len(other["counts_digits_of_8_bits"]) == 2, f"{len(other['boundaries'])} cells and " + ", ".join(
                 other["counts_digits_of_8_bits"]) + (f"; {twice[:4]}" if twice else ""))
    starts = sum(v.startswith("E7.2 run ") or v.startswith("E7.2, digits of 8 bits") for v in text)
    rep.item("log: every start ends with done", text[-1] == "done" and text.count("done") == starts, f"{starts} starts")


# ---------------------------------------------------------------- B. scales and what the protocol says before the run
def section_scales(rep, run, h):
    rep.say("B. the drift scales and the statements of the protocol")
    rows = read_csv(run / "by_mean_events.csv")
    mine = [f"{s:.3g}" for g in GEOMETRIES for s in h["scales"][g]]
    rep.item("first part: normal residuals of the lines give the means of the plan at these scales, to three digits",
             [f"{float(r['drift_scale']):.3g}" for r in rows] == mine, f"{len(mine)} scales of 16 geometries")
    rows = read_csv(run / "counts_digits_of_8_bits.csv")
    mine = [f"{s:.3g}" for c in COUNT_MEANS for s in h["count scales"][c]]
    rep.item("second part: the same", [f"{float(r['drift_scale']):.3g}" for r in rows] == mine, f"{len(mine)} scales, " + "; ".join(
        f"{c} bits: " + ", ".join(f"{s:.3g}" for s in h["count scales"][c]) for c in COUNT_MEANS))
    rows = [f"{float(r['drift_scale']):.3g}" for r in read_csv(run / "counts_again.csv")]
    rep.item("the repetition of the last count: the same scale, and one for 900 events", rows == [f"{s:.3g}" for s in h["repeated scales"]]
             and h["repeated scales"][0] == h["count scales"][4][-1], ", ".join(rows))
    one, first = math.exp(0.00663 / 0.0015), h["scales"][1, 1][0]
    rep.item("the scale 0.00663 is 83 t0 at a spread of 0.0015, and cells and digits of 1 bit need more than 10^4 t0 for as many events",
             round(one) == 83 and h["scales"][2, 1][0] == 0.00663 and math.exp(first / 0.0015) > 1e4,
             f"{one:.1f} t0, the first scale of 2-bit cells with 1-bit digits; {first} for 1-bit cells is "
             f"{math.exp(first / 0.0015):.0f} t0")
    equal = h["equal"]
    more = [g for g in GEOMETRIES if equal[g][1] > 20]
    rep.item("equal values: the alphabets of 14 and 12 values, 72 events for 4-bit cells with 8-bit digits, more than 20 only for the "
             "three geometries with ten scales", equal[4, 4][0] == 14 and equal[4, 8][:2] == (12, 72) and more == WIDE,
             "values, events for 10 % and 1 %: " + "; ".join(f"{c}/{d}: {', '.join(map(str, equal[c, d]))}" for c, d in GEOMETRIES))
    a = next(r for r in read_csv(ROOT / "results/E19.2/20261229_1755/early_laws.csv") if r["K"] == "100-149")
    b = next(r for r in read_csv(ROOT / "results/E19.3/20261230_1221/by_events.csv")
             if (r["case"], r["reference"], r["K"]) == ("4-bit cells, 8-bit digits", "s0", "100-149"))
    values = [Q * int(a["missed_by_s0"]) / int(a["wrong_outputs"]), Q * int(b["missed"]) / int(b["wrong_outputs"])]
    rep.item("E19.2 and E19.3 count 2.6/q to 3.0/q at 100 to 149 events", [f"{v:.1f}" for v in values] == ["3.0", "2.6"],
             f"s_0: {values[0]:.2f} in E19.2, {values[1]:.2f} in E19.3")


# ---------------------------------------------------------------- C. from the seeds; D. the law of the digits; E. my own arrays
COUNTS = ("events", "with_events", "wrong", "outside", "beyond", "missed", "K_values", "first_events")


def section_rebuilt(rep, h, a):
    rep.say("C. the first part from the seeds")
    for g in GEOMETRIES:
        k, bad, number, gap, z = instance_of(*g), [], 0, 0.0, a[g]
        for j, r in enumerate(h["again"][g]):
            for name in COUNTS:
                number += np.size(r[name])
                if not np.array_equal(r[name], z[name][k, j]):
                    bad.append(f"scale {j + 1}: {name}")
            # a law of a thousandth of a miss and less is a difference of nearly equal numbers: compared in misses only
            off, law = np.abs(r["law"] - z["law"][k, j]), z["law"][k, j]
            gap = max(gap, float((off / np.maximum(law, 1e-3)).max()), abs(r["none"] - z["none"][k, j]))
        rep.item(f"{g[0]}-bit cells, {g[1]}-bit digits: every count, the four laws and P(K = 0)", not bad and gap < 1e-9,
                 f"instance {k} at {len(h['again'][g])} scales, {number} counts, {len(bad)} differ, the laws by at most {gap:.0e} of their "
                 f"value" + ("; " + "; ".join(bad[:4]) if bad else ""))
    rep.say("D. what the law of the digits is worth")
    spread = {}
    for g in GEOMETRIES:
        law = np.array([r["law"][:, 3].sum() for r in h["again"][g]])
        # the law of both halves together has half of the difference between them as its standard error
        error = np.array([np.diff(r["halves"], axis=1).sum() / 2 for r in h["again"][g]])
        spread[g] = float(math.sqrt((error ** 2).sum()) / law.sum()), float(np.sqrt(((error / law)[law > 0] ** 2).mean()))
    small = [spread[g][1] for g in GEOMETRIES if g[1] < 8]
    rep.item("digits of 1 to 4 bits: from two halves of its inputs its statistical error is small", max(small) < 0.1,
             "standard error of one array at one scale, root mean square over the scales, in % of the law: " + "; ".join(
                 f"{c}/{d}: {100 * spread[c, d][1]:.1f}" for c, d in GEOMETRIES if d < 8))
    rep.item("digits of 8 bits: it is larger in each geometry than in any with digits of 1 to 4 bits", min(
        spread[c, 8][1] for c in range(1, 5)) > max(small), "; ".join(f"{c}/8: {100 * spread[c, 8][1]:.1f}" for c in range(1, 5)))
    upper = {c: [float(r["by_digit"][1] / r["by_digit"].sum()) for r in h["again"][c, 8]] for c in range(1, 5)}
    rep.item("digits of 8 bits: nearly all events come from the lower digit", max(max(v) for v in upper.values()) < 0.1,
             "share of the upper digit from the first to the last scale, %: " + "; ".join(
                 f"{c}-bit cells " + ", ".join(f"{100 * v:.2g}" for v in upper[c]) for c in upper))
    rep.say("E. arrays with seeds of my own")
    z = []
    for g, own in h["own"].items():
        every = [r for v in own for r in v]
        missed, law = sum(int(r["missed"].sum()) for r in every), sum(float(r["law"].sum()) for r in every)
        error = math.sqrt(sum(float((np.diff(r["halves"], axis=1).sum() / 2) ** 2) for r in every))
        z.append((missed - law) / math.sqrt(law + error ** 2))
        theirs = [float(a[g]["events"][:, j].mean()) / BATCH for j in range(OWN_SCALES)]
        mean = [np.mean([v[j]["events"] for v in own]) / OWN[g] for j in range(OWN_SCALES)]
        rep.item(f"{g[0]}-bit cells, {g[1]}-bit digits: the misses agree with the law of the digits within the error", abs(z[-1]) < 3,
                 f"{len(own)} arrays with {OWN[g]} inputs at {OWN_SCALES} scales, {', '.join(f'{v:.1f}' for v in mean)} events (run: "
                 f"{', '.join(f'{v:.1f}' for v in theirs)}); {missed} misses, {law:.1f} expected, {z[-1]:+.1f} standard errors")


# ---------------------------------------------------------------- F. the tables
def tables(a, h):
    T = {"by_mean_events": by_mean_events(a, h["scales"]), "boundaries": boundaries(a)}
    return T | {"fitted_devices": fitted_devices(), "spread_over_instances": spread_over_instances()}


def section_tables(rep, run, a, T):
    rep.say("F. the tables from the records")
    bad = [g for g, z in a.items() if (z["beyond"] != 0).any() or (z["with_events"] > BATCH).any() or (z["wrong"] > z["with_events"]).any()
           or (z["missed"] > z["wrong"][..., None]).any() or (z["K_values"] > K_TOP + 1).any()
           or z["events"].shape != (INSTANCES, len(means_of(g)))]
    hidden = sum(int((z["with_events"] - z["wrong"]).sum()) for z in a.values())
    rep.item("records: no transform with more than 1200 events, no more wrong outputs than transforms with events, no more misses than "
             "wrong outputs", not bad,
             f"16 geometries; {hidden} transforms with events have every output right" + (f"; not in {bad}" if bad else ""))
    for name in ("by_mean_events", "boundaries", "fitted_devices"):
        before.compare_table(rep, name, T[name], read_csv(run / f"{name}.csv"), KEYS[name])
    theirs, gap = read_csv(run / "spread_over_instances.csv"), 0.0
    drawn_, mine = ("counting_5%", "counting_median", "counting_95%"), [dict(r) for r in T["spread_over_instances"]]
    for m, r in zip(mine, theirs):
        for c in drawn_:
            off = abs(float(r[c]) - m[c])
            gap, m[c] = max(gap, off), float(r[c]) if off <= 0.15 else m[c]
    before.compare_table(rep, "spread_over_instances", mine, theirs, KEYS["spread_over_instances"])
    rep.item("spread_over_instances: the percentiles of the counts are drawn in the run, mine are exact; accepted up to 0.15/q",
             gap <= 0.15,
             f"largest difference {gap:.2f}/q")
    with np.load(ROOT / "results/E25.1" / SOURCES["E25.1"] / "records" / "cases.npz") as x, np.load(
            ROOT / "results/E25.2" / SOURCES["E25.2"] / "records" / "cases.npz") as y:
        both = [k for k in dict.fromkeys(k.rsplit("__", 1)[0] for k in y.files) if k.startswith("1_1_")]
        same = all(np.array_equal(x[f"B_{k[4:]}__{n}"], y[f"{k}__{n}"]) for k in both for n in ("K", "wrong", "silent"))
    rep.item("the 1-bit cells with 1-bit digits of E25.2 are left out of fitted_devices.csv, they are the arrays of E25.1 once more", same,
             f"{len(both)} cases, equal in events, wrong and missed outputs")


# ---------------------------------------------------------------- G. the second part; H. the gate
def load_counts(run):
    """The counts by the bits of a cell, and those of the repetition."""
    with np.load(run / "records" / "counts.npz") as z:
        out = {c: {k.split("__")[1]: z[k] for k in z.files if k.startswith(f"{c}__")} for c in COUNT_MEANS}
    with np.load(run / "records" / "again.npz") as z:
        return out | {"again": {k.split("__")[1]: z[k] for k in z.files}}


def counts_table(b, scales, inputs=COUNT_INPUTS):
    rows = []
    for c, z in b.items():
        both, some = z["missed"].sum(axis=2), 2 * z["with_events"]
        mean = z["events"].sum(axis=0) / (INSTANCES * inputs)
        limit = printed(boundary(mean, both.sum(axis=0) / some.sum(axis=0), 0.1, above_only=True))
        for j, scale in enumerate(scales[c]):
            missed, n = both[:, j], some[:, j]
            own, total = Q * missed / n, int(missed.sum())
            row = {"cell_bits": c, "digit_bits": 8, "drift_scale": scale, "mean_events": float(mean[j]), "with_events": int(n.sum()) // 2,
                   "events_of_the_upper_digit": int(z["upper_digit"][:, j].sum()), "missed_by_s0": int(z["missed"][:, j, 0].sum()),
                   "missed_by_s128": int(z["missed"][:, j, 1].sum())}
            row |= {k: Q * float(v) for k, v in zip(("times_q", "lo", "hi"), ratio_bootstrap(missed, n))}
            row |= {k: Q * v for k, v in zip(("exact_lo", "exact_hi"), exact_interval(total, n.sum()))}
            # what the counts alone would scatter if every instance missed 1/q
            row |= {"smallest_instance": float(own.min()), "largest_instance": float(own.max()),
                    "counting_error_of_an_instance": math.sqrt(Q / (2 * inputs)), "boundary_10%": limit if j == 0 else ""}
            rows.append(row)
    return rows


def count_tables(b, h):
    first = {c: b[c] for c in COUNT_MEANS}
    return {"counts_digits_of_8_bits": counts_table(first, h["count scales"]),
            "counts_again": counts_table({4: b["again"]}, {4: h["repeated scales"]}, REPEATED)}


def section_counts(rep, run, h, b, T):
    rep.say("G. the second part")
    for c, r in h["counts"].items():
        k, j = AGAIN[c]
        bad = [n for n in r if not np.array_equal(r[n], b[c][n][k, j])]
        rep.item(f"{c}-bit cells from the seeds: events, those of the upper digit, transforms with events, wrong ones, misses of both "
                 "references", not bad, f"instance {k} at scale {j + 1}, {COUNT_INPUTS} inputs: {r['events']} events, {r['missed'][0]} and "
                 f"{r['missed'][1]} misses" + (f"; differ: {bad}" if bad else ""))
    r, (k, j) = h["repetition"], AGAIN_ONCE_MORE
    bad = [n for n in r if not np.array_equal(r[n], b["again"][n][k, j])]
    rep.item("the repetition from the seeds: the same counts", not bad, f"instance {k} at scale {j + 1}, {REPEATED} inputs: {r['events']} "
             f"events, {r['missed'][0]} and {r['missed'][1]} misses" + (f"; differ: {bad}" if bad else ""))
    for name in ("counts_digits_of_8_bits", "counts_again"):
        before.compare_table(rep, name, T[name], read_csv(run / f"{name}.csv"), KEYS[name])


def all_together(a, i):
    """The misses of all geometries against a law, resampled over the 256 arrays."""
    missed = np.concatenate([z["missed"].sum(axis=(1, 2)) for z in a.values()])
    law = np.concatenate([z["law"][..., i].sum(axis=(1, 2)) for z in a.values()])
    return int(missed.sum()), float(law.sum()), [float(v) for v in ratio_bootstrap(missed, law)]


def section_gate(rep, run, log, a):
    rep.say("H. the gate")
    for i, name in ((2, "lines"), (3, "digits")):
        missed, law, ratio = all_together(a, i)
        line = (f"all geometries: {missed} misses of both references, {law:.1f} from the law of the {name}, {ratio[0]:.4f} ({ratio[1]:.4f} "
                f"to {ratio[2]:.4f})")
        rep.item(f"log: the misses of all geometries against the law of the {name}, at every writing of the tables",
                 log.count(line) == log.count("] by_mean_events\n") > 0, line)
    holds = abs(ratio[0] - 1) <= 0.1
    logged = {k: v == "PASS" for k, v in re.findall(r"\] ([RG]\d\w*): (PASS|FAIL)", log)}
    kept = json.loads((run / "config.json").read_text())["gates"]
    rep.item("G1, the only gate: mine, the log and config.json", holds and logged == kept == {"G1_the_digits_predict_the_misses": True},
             f"{ratio[0]:.4f} times the law of the digits")
    return holds


# ---------------------------------------------------------------- I. the Record
Least, Most, differs = staged.Least, staged.Most, staged.differs


def shows(text, value):
    """A cell of a table: my value to the digits shown, or to the three or four significant digits of the csv files."""
    text = text.replace(" ", "")
    if isinstance(value, (int, np.integer)):
        return text == str(int(value))
    return text in (f"{value:.3g}", f"{value:.4g}") or ("." in text and before.cell_equals(text, float(value)))


class Text(staged.Text):
    """The Record as in the check of E29.3; the cells of its tables hold several numbers each."""

    def tables(self, known):
        found = before.record_tables(self.lines)
        self.rep.item("the Record has its four tables", [t[0] for t in found] == [k[0] for k in known], f"{len(found)} found")
        for (header, rows), (_, names, mine) in zip(found, known):
            bad, numbers = [] if [tuple(r[:names]) for r in rows] == list(mine) else ["the names of the rows"], 0
            for row in rows:
                for column, text, values in zip(header[names:], row[names:], mine.get(tuple(row[:names]), [])):
                    parts_ = re.findall(staged.NUMBER, text) if values else []
                    numbers += len(parts_)
                    if len(parts_) != len(values) or not all(map(shows, parts_, values)) or (not values and text != "–"):
                        bad.append(f"{', '.join(row[:names])}, {column}: {text}, mine " + ", ".join(f"{v:.5g}" for v in values))
            self.rep.item(f"table '{' | '.join(header[:3])} ...'", rows and not bad,
                          f"{len(rows)} rows, {numbers} numbers, {len(bad)} cells differ" + ("; " + "; ".join(bad[:9]) if bad else ""))

    def end(self):
        own, self.own = self.own, None
        super().end()
        if own:
            says = f"(`experiments/{EXP}/independent/e7_2_check.py`; `independent_check.txt`): PASS on every item." in own.group(1)
            self.rep.item("Record: it says that R3 and R4 PASS on every item, which every item above supports", says
                          and not self.rep.failed,
                          f"{self.rep.passed} PASS, {len(self.rep.failed)} FAIL before this one")


def limits(a):
    """The boundaries as numbers, by geometry and tolerance: the four laws, and the instances by the law of the digits."""
    out = {}
    for g, z in a.items():
        law, some = z["law"].sum(axis=2), 2 * z["with_events"]
        mean, share = z["events"].sum(axis=0) / (INSTANCES * BATCH), law.sum(axis=0) / some.sum(axis=0)[:, None]
        for t in TOLERANCES:
            own = [boundary(z["events"][k] / BATCH, law[k, :, 3] / some[k], t) for k in range(INSTANCES)]
            out[g, t] = [boundary(mean, share[:, i], t)[1] for i in range(4)] + [
                [math.inf if mark == ">" else v for mark, v in own]]
    return out


def resampled_limits(b):
    """The boundary of the counts when the instances are resampled: the middle 90 % of 20 000 replicates."""
    rng, out = np.random.default_rng([MY_SEED, 4]), {}
    for c in COUNT_MEANS:
        z = b[c]
        mean, both, some = z["events"].sum(axis=0) / (INSTANCES * COUNT_INPUTS), z["missed"].sum(axis=2), 2 * z["with_events"]
        found = [boundary(mean, both[k].sum(axis=0) / some[k].sum(axis=0), 0.1, above_only=True)
                 for k in rng.integers(0, INSTANCES, (20000, INSTANCES))]
        found = np.array([math.inf if mark == ">" else v for mark, v in found])
        out[c] = [float(np.quantile(found, q, method="lower")) for q in (0.05, 0.95)]
    return out


def on_devices(geometries):
    """Some geometries together on the fitted devices of E25.2 at 20 to 40 events: misses of s_0 in 1/q with their interval over
    the arrays, wrong outputs, misses, and the share of the events that are wrong by more than one level."""
    wrong, missed, events = [], [], np.zeros(2)
    with np.load(ROOT / "results/E25.2" / SOURCES["E25.2"] / "records" / "cases.npz") as z:
        for k in dict.fromkeys(v.rsplit("__", 1)[0] for v in z.files):
            if tuple(map(int, k.split("_")[:2])) in geometries:
                K, n = z[f"{k}__K"], z[f"{k}__n"].sum(axis=-1)
                use = (K >= 20 * n) & (K < 40 * n)
                some = use.any(axis=1)
                wrong += (z[f"{k}__wrong"] * use).sum(axis=1)[some].tolist()
                missed += (z[f"{k}__silent"][:, :, 0] * use).sum(axis=1)[some].tolist()
                events += [z[f"{k}__several"][use].sum(), K[use].sum()]
    rate = [Q * float(v) for v in ratio_bootstrap(np.array(missed), np.array(wrong))]
    return dict(rate=rate, wrong=int(sum(wrong)), missed=int(sum(missed)), several=float(events[0] / events[1]))


def section_text(rep, run, log, protocol, a, b, T, h, gate_holds):
    rep.say("I. the Record (R4)")
    t = Text(rep, protocol)
    B, count, spread = limits(a), T["counts_digits_of_8_bits"], read_csv(run / "spread_over_instances.csv")
    counted_ = {c: boundary(z["events"].sum(axis=0) / (INSTANCES * COUNT_INPUTS), z["missed"].sum(axis=(0, 2))
                            / (2 * z["with_events"].sum(axis=0)), 0.1, above_only=True)[1] for c, z in b.items() if c in COUNT_MEANS}
    K = {(r["cell_bits"], r["digit_bits"]): [round(r[f"K_own_values_10%_{k}_instance"]) for k in ("median", "largest")]
         for r in T["boundaries"]}
    first = {}
    for c, d in GEOMETRIES:
        ten, one = B[(c, d), 0.1], B[(c, d), 0.01]
        few = d < 8
        first[f"{c}, {d}",] = [[ten[0]], [ten[1]], [ten[2]], [ten[3] if few else counted_[c]],
                               [float(np.median(ten[4])), max(ten[4])] if few else [], K[c, d], [one[0]], [one[3]] if few else []]
    second = {(str(r["cell_bits"]), f"{r['mean_events']:.4g}"): [[r["missed_by_s0"] + r["missed_by_s128"]],
                                                                 [r["times_q"], r["lo"], r["hi"]],
                                                                 [r["exact_lo"], r["exact_hi"]]] for r in count}
    third = {(r["geometries"], r["mean_events"]): [[r["arrays"]], [r["wrong_outputs"]], [r["missed_by_s0"]],
                                                   [r["times_q"], r["lo"], r["hi"]]]
             for r in T["fitted_devices"]}
    # the percentiles of the counts are drawn in the run (section F): these cells are compared with the csv file
    fourth = {(str(m["time_t0"]),): [[m["instances"]], [m["times_q"]], [m["instances_5%"], m["instances_95%"]], [m["largest"]],
                                     [float(r["counting_5%"]), float(r["counting_95%"])], [m["spread_beyond_counting"]]]
              for m, r in zip(T["spread_over_instances"], spread)}
    t.tables([
        (["cells, digits (bits)", "equal values", "values of the instance", "its lines", "its digits",
          "one instance by its digits, median and largest", "K of the values law, median and largest", "1 %: equal values",
          "1 %: digits"], 1, first),
        (["cells (bits)", "mean events", "misses of s_0 and s_128", "in 1/q", "exact interval"], 2, second),
        (["arrays of fitted devices", "mean events", "arrays", "wrong outputs", "missed by s_0", "in 1/q"], 2, third),
        (["time, t0", "instances", "misses, 1/q", "instances, 5 to 95 %", "largest", "counting alone, 5 to 95 %", "spread beyond counting"],
         1, fourth)])

    stamps = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d:\d\d):\d\d \w+\] (.*)", log, re.M)
    at = lambda *starts: [when for when, v in stamps if v.startswith(starts)]  # noqa: E731
    done, start, counts_start, resumed = at("done"), at("E7.2 run")[0], at("E7.2, digits of 8 bits"), at("E7.2 run")[1]
    times = (f"({start} to {done[0]} JST, the second part from {counts_start[0]} to {done[2]}; the tables of both parts were written "
             f"once more from the same instance files after a change of what they show, at {done[1]} and {done[3]}")
    twice = ("; the first time the boundary of the counts was taken on both sides of 1/q, {} events for 3-bit cells and more than {} for "
             "4-bit cells, for the low last count below; that count was repeated from ")
    twice += f"{counts_start[2]} to {done[4]}"
    files = (f"): tables in `results/{EXP}/{run.name}/`, records `records/instances.npz`, `records/counts.npz` and `records/again.npz` "
             f"(not in the history; they are attached to the releases of this repository), log `logs/{EXP}/{EXP}_{run.name}.log`. G1 "
             f"PASS: {{}} "
             "misses in the sixteen geometries, {} ({} to {}) times the law of the digits. The count is {} ({} to {}) times the law of the "
             "lines, which leaves out that all lines of a digit see the same input bits.")
    missed, _, digits = all_together(a, 3)
    lines = all_together(a, 2)[2]
    old = [v.split() for v in log.split("] counts_digits_of_8_bits", 1)[1].splitlines()]
    old = [v[-1] for v in old if len(v) == 20 and v[3] in ("3", "4")]  # the boundaries in the first writing of the table
    t.says("the run and its files", (
        f"Run `{run.name}` {times}{twice}{files}", [float(old[0]), float(old[1].strip(">")), missed, *digits, *lines],
        gate_holds and old[1][0] == ">" and resumed == "04:02", ""))

    most = {g: (counted_[g[0]] if g[1] == 8 else B[g, 0.1][3]) for g in GEOMETRIES}
    ratio = {g: most[g] / B[g, 0.1][0] for g in GEOMETRIES}
    many = [g for g in GEOMETRIES if ratio[g] > 2]
    gap = [most[g] - B[g, 0.1][0] for g in GEOMETRIES if g not in many]
    detail = "times equal values: " + ", ".join(f"{c}/{d} {ratio[c, d]:.1f}" for c, d in GEOMETRIES)
    fine = min(ratio.values()) > 1 and many == [(2, 8), (3, 8), (4, 4), (4, 8)] and len(gap) == 12
    grid = {g: z["events"].sum(axis=0) / (INSTANCES * BATCH) for g, z in a.items()}
    apart = [float(v) for m in grid.values() for v in m[1:] / m[:-1]]
    around = [v for g in ((2, 1), (4, 4)) for x in [B[g, 0.1][3]] for v in (x, grid[g][grid[g] < x].max(), grid[g][grid[g] > x].min())]
    caption = (
        "**On a device more events are needed than for equal values, {} to {} more in twelve geometries and {} to {} times as many for "
        "digits of 8 bits with cells of 2 bits and more and for 4-bit cells with 4-bit digits** (`boundaries.csv`; mean number of events "
        "per transform from which the misses of one reference stay within {} % of 1/q, or within {} %; for digits of 8 bits the number "
        "from which the counted misses are no more than {} % above 1/q, `counts_digits_of_8_bits.csv`). These are positions of each "
        "law{} between two points of the grid, which are {} to {} times apart ({} between {} and {} events for 2-bit cells with 1-bit "
        "digits, {} between {} and {} for 4-bit cells with 4-bit digits), not measured numbers:")
    values = [min(gap), max(gap), min(ratio[g] for g in many), max(ratio[g] for g in many), 10, 1, 10, min(apart), max(apart), *around]
    first_, last_ = caption.split("each law{}")
    t.says("more events than for equal values", *((first_ + "each law" + counts + last_, values, fine, detail) for counts in (
        ", for digits of 8 bits of the counts,", "")))
    eleven = [g for g in GEOMETRIES if g[1] < 8 and g != (4, 4)]
    span = lambda t_, i: [f(B[g, t_][i] for g in eleven) for f in (min, max)]  # noqa: E731
    single = {t_: max((max(B[g, t_][4]) / B[g, t_][3], g) for g in GEOMETRIES if g[1] < 8) for t_ in TOLERANCES}
    head = ("For the {} geometries with digits of 1 to 4 bits other than 4-bit cells with 4-bit digits it takes {} to {} events on "
            "average with the digits of the device, against {} to {} with equal values, and {} to {} for 1 %, against {} to {}. For the "
            "2-bit cells and 1-bit digits of the paper these are {} and {} on average. ")
    values = [len(eleven), *span(0.1, 3), *span(0.1, 0), *span(0.01, 3), *span(0.01, 0), B[(2, 1), 0.1][3], B[(2, 1), 0.01][3]]
    detail = ("largest instance over all together: " + ", ".join(f"{v:.2f} for {100 * t_:.0f} % ({g[0]}/{g[1]})"
                                                                 for t_, (v, g) in single.items()))
    t.says("the eleven geometries and the paper's", (head, values, True, ""))
    paper = next(r for r in T["boundaries"] if (r["cell_bits"], r["digit_bits"]) == (2, 1))
    e19 = next(r for r in read_csv(ROOT / "results/E19.2/20261229_1755/early_laws.csv") if r["K"] == "100-149")
    e19 = [Q * int(e19["missed_by_s0"]) / int(e19["wrong_outputs"])] + [float(e19[k]) for k in (
        "law_of_the_values_times_q", "count_over_law_of_the_values", "lo_values")]
    # where the mean from the values law stands to that of the digits, or of the counts
    off = {g: B[g, 0.1][1] / most[g] for g in GEOMETRIES}
    narrow = all(abs(off[g] - 1) < 0.03 for g in GEOMETRIES if g[1] < 4) and min(off[g] for g in many) < 0.8 and e19[3] > 1.2
    detail_K = "values law over digits or counts: " + ", ".join(f"{c}/{d} {off[c, d]:.2f}" for c, d in GEOMETRIES)
    detail_K += f"; at 100 to 149 events the law of the values gives {e19[1]:.2f}/q in E19.2"
    numbers = [round(paper["K_own_values_10%_median_instance"]),
               *(round(paper[f"K_own_values_1%_{k}_instance"]) for k in ("median", "largest"))]
    same = paper["K_own_values_10%_largest_instance"] == numbers[0]
    start = ("For the events of one transform, with independent values in the shares of the device, they are {} and {} to {} "
             "(`K_own_values`); that column ")
    middle = " for 4-bit cells with 8-bit digits E19.2 counts {}/q at {} to {} events, "
    t.says("the number of events of one transform", (
        start + "holds for narrow digits only, since" + middle + "{} times what independent values in the shares of its array give "
                                                                 "({}/q). ",
        [*numbers, e19[0], 100, 149, e19[2], e19[1]], narrow and same, detail_K), (
        start + "holds for narrow digits only, since" + middle + "far above what independent values give. ", [*numbers, e19[0], 100, 149],
        narrow and same, detail_K))
    t.says("4-bit cells with 4-bit digits and a single instance", (
        "With 4-bit cells and 4-bit digits {} events are needed instead of {}. A single instance can need up to {} times the number for "
        "all together, for 1 % up to {} times (4-bit cells and digits both). ", [B[(4, 4), 0.1][3], B[(4, 4), 0.1][0], single[0.1][0],
                                                                             single[0.01][0]],
        single[0.1][1] == single[0.01][1] == (4, 4), detail))
    rows = [r for r in T["by_mean_events"] if 1.05 <= r["digits_times_q"] <= 1.5]
    near = [[sum(r[k] for r in rows if r["digit_bits"] in d) for k in ("missed", "predicted_by_digits")] for d in ((1, 2, 4), (8,))]
    trials = [sum(2 * r["with_events"] for r in rows if r["digit_bits"] < 8)]
    interval = [v * trials[0] / near[0][1] for v in exact_interval(near[0][0], trials[0])]
    much = [r for r in T["by_mean_events"] if r["digits_times_q"] > 1.5]
    ratio_much = sum(r["missed"] for r in much) / sum(r["predicted_by_digits"] for r in much)
    detail = (f"where the law is above 1.5/q the count is {ratio_much:.3f} times the law; between 1.05/q and 1.5/q digits of 8 bits have "
              f"{near[1][0]} misses against {near[1][1]:.0f}")
    start = "The counts confirm the law of the digits where the misses are many. At the tolerance itself they are too few to test it: "
    end = "where the law lies between {}/q and {}/q, {} misses stand against {} (exact interval of the ratio {} to {})."
    t.says("what the counts can test", *((start + of + end, [1.05, 1.5, *near[0], *interval], abs(ratio_much - 1) < 0.03 and max(
        interval) - min(interval) > 0.2, detail) for of in ("for digits of 1 to 4 bits, ", "")))

    # digits of 8 bits
    upper = [r["events_of_the_upper_digit"] / (r["mean_events"] * INSTANCES * COUNT_INPUTS) for r in count]
    needs_most = all(counted_[c] > max(B[(c, d), 0.1][3] for d in (1, 2, 4)) for c in counted_)
    head = ("**Digits of 8 bits need the most**: about {}, {}, {} and {} events for cells of 1, 2, 3 and 4 bits, against {}, {}, {} and "
            "{} with equal values")
    values = [*counted_.values(), *(B[(c, 8), 0.1][0] for c in counted_)]
    resampled = resampled_limits(b)
    detail = "resampled over the instances: " + "; ".join(f"{c} bits {v[0]:.0f} to {v[1]:.0f}" for c, v in resampled.items())
    detail += f"; share of the upper digit at most {max(upper):.3f}, above 0.001 at {sum(v > 1e-3 for v in upper)} scale"
    lower = (" Nearly all their events come from the lower digit (`events_of_the_upper_digit`), so the values are few, and all lines see "
             "the same digit:")
    few = max(upper) < 0.05 and sum(v > 1e-3 for v in upper) == 1 and needs_most
    t.says("digits of 8 bits", (
        head + "; with the instances resampled these numbers lie in {} to {}, {} to {}, {} to {} and {} to {} ({} %, independent check)."
        + lower,
        [*values, *(v for c in resampled for v in resampled[c]), 90], few, detail))
    last = count[-1]
    n, x = 2 * last["with_events"], last["missed_by_s0"] + last["missed_by_s128"]
    below = (n / Q - x) / math.sqrt(n / Q)
    law = a[4, 8]["law"][:, -1, :, 3] / a[4, 8]["with_events"][:, -1, None] * Q
    again = h["last scale"]
    m, size = int(again.sum()), 2 * len(again) * COUNT_INPUTS
    mine = [m, m / size * Q, *(Q * v for v in exact_interval(m, size))]
    detail = (f"{x} against {n / Q:.0f}; law of the digits for these arrays {law.mean():.3f} with a standard error of "
              f"{law.std(ddof=1) / math.sqrt(law.size):.3f}; counted again with inputs of my own: {m} misses, {mine[1]:.3f}/q "
              f"({mine[2]:.3f} to {mine[3]:.3f})")
    each = b[4]["missed"][:, -1].sum(axis=1) / (2 * b[4]["with_events"][:, -1])
    two = T["counts_again"]
    more = [two[0]["missed_by_s0"] + two[0]["missed_by_s128"]] + [two[j][k] for j in (0, 1) for k in ("times_q", "exact_lo", "exact_hi")]
    chance = below > 0 and more[2] < 1 < more[3] and more[5] < 1 < more[6] and mine[2] < 1 < mine[3] and abs(law.mean() - 1) < 0.02
    t.says("the last count", (
        "The last count is below 1/q by {} standard deviations of a count, and in every one of the {} instances. This is chance: the "
        "same arrays with other inputs, four times as many, have {} misses, {}/q (exact interval {} to {}), and {}/q ({} to {}) at {} "
        "events (`counts_again.csv`).", [below, INSTANCES, *more, two[1]["mean_events"]], chance and max(each) < 1 / Q
        and REPEATED == 4 * COUNT_INPUTS,
        detail))

    # fitted devices
    F = {(r["geometries"], r["mean_events"]): r for r in T["fitted_devices"]}
    names = list(dict.fromkeys(r["geometries"] for r in T["fitted_devices"]))
    above = [F[names[1], label(*c)] for c in CLASSES[4:]]
    above = sum(r["missed_by_s0"] for r in above) / sum(r["wrong_outputs"] for r in above) * Q
    device = {g: on_devices([g]) for g in GEOMETRIES if g[1] > 1}
    four_ = on_devices(many)
    wrong, silent, several = four_["wrong"], four_["missed"], four_["several"]
    small = over_one_level(a, most, many)
    where = ("(`fitted_devices.csv`; arrays of {} to {} rows of E25.1 and E25.2; the mean number of events of an array at one time):")
    detail = (f"2/8, 3/8, 4/4 and 4/8 at 20 to 40 events: {silent} misses of {wrong} wrong outputs, {silent / wrong * Q:.3f}/q, "
              f"{100 * several:.0f} % of the events over one level")
    detail += "; one by one: " + ", ".join(f"{c}/{d} {v['rate'][0]:.2f} ({v['rate'][1]:.2f} to {v['rate'][2]:.2f})"
                                             for (c, d), v in device.items())
    beyond = [g for g, v in device.items() if v["rate"][1] > 1.05]     # one geometry of the third group is still above
    t.says("the title of the fitted devices", (
        "**On the fitted devices the misses are close to 1/q at {} to {} events in every group but the wider cells with digits of one "
        "bit, also for the geometries that need the most above** " + where, [20, 40, 4, 32],
        F[names[0], "20 to 40"]["hi"] < 1.2 and F[names[2], "20 to 40"]["hi"] < 1.1 and F[names[1], "20 to 40"]["lo"] > 1.1
        and exact_interval(silent, wrong)[1] * Q < 1.1, detail))
    read = [F[names[i], c]["times_q"] for c in ("20 to 40", "10 to 20") for i in (0, 2)]
    head = ("With {} to {} events on average the misses are at {}/q for cells and digits of one bit and at {}/q with digits of {} bits "
            "and more; with {} to {} events still at {}/q and {}/q. The other geometries with digits of one bit have {}/q ({} to {}) at "
            "{} to {} events and {}/q above {}.")
    alone = " Among those with digits of {} bits and more, {}-bit cells with {}-bit digits are at {}/q ({} to {}) at {} to {} events."
    other = F[names[1], "20 to 40"]
    values = [20, 40, *read[:2], 2, 10, 20, *read[2:], other["times_q"], other["lo"], other["hi"], 20, 40, above, 40]
    t.says("the fitted devices by the number of events", (
        head + alone + " The four geometries that need {} to {} events above are at {}/q ({} to {}, exact) at {} to {} events here, {} "
        "misses of {} wrong outputs: on these small arrays {} % of their events are wrong by more than one level (E25.2, "
        "`records/cases.npz`), so that the values are many; on the arrays above at most {} % are at the points of the grid up to those "
        "numbers (`levels_above_1`). The numbers for these geometries hold for drift that is small beside a level.",
        [*values, 2, 1, 8, *device[1, 8]["rate"], 20, 40, min(most[g] for g in many), max(most[g] for g in many), silent / wrong * Q,
         *(Q * v for v in exact_interval(silent, wrong)), 20, 40,
         silent, wrong, 100 * several, 100 * small], several > 0.5 and small < 0.05 and beyond == [(1, 8)], detail))

    # instances
    S = {r["time_t0"]: r for r in T["spread_over_instances"]}
    at63, r63 = S[63], next(r for r in spread if r["time_t0"] == "63")
    t.says("the title of the spread over instances", (
        "**Before that number the misses differ from instance to instance** (`spread_over_instances.csv`; the array of E1, records of "
        "E21.1):",
        [], all(S[v]["spread_beyond_counting"] > 5 for v in (40, 63, 100)), "beyond counting at 40, 63 and 100 t0"))
    t.says("the spread over instances", (
        "At {} t0, where one reference misses most, {} % of the instances lie between {}/q and {}/q; the counts alone would spread them "
        "over {}/q to {}/q.", [63, 90, at63["instances_5%"], at63["instances_95%"], float(r63["counting_5%"]), float(r63["counting_95%"])],
        at63["times_q"] == max(r["times_q"] for r in S.values()),
        f"mine for the counts: {at63['counting_5%']:.1f} to {at63['counting_95%']:.1f}"))

    # what this says
    own = {g: K[g][0] for g in GEOMETRIES}
    lower_limit = min(ratio.values()) > 1 and all(own[g] >= h["equal"][g][1] for g in GEOMETRIES)
    paper = B[(2, 1), 0.1][3], B[(2, 1), 0.01][3]
    rest = (" For the paper's geometry about {} events on average bring one reference within {} % of 1/q and about {} within {} %, for "
            "independent drift exponents, by the law of the digits; for cells and digits of many bits the number has to be found for the "
            "geometry. A mean is a condition on an array; when the events are spread unevenly (exponents with a part in common, E19.4) "
            "the number of events of the transform itself decides. What three and four references promise for up to three and four wrong "
            "outputs does not rest on a number of events.")
    # about 20 and 27: my values rounded up, as events that are enough
    enough = [20 if 18.5 <= paper[0] <= 20 else paper[0], 10, 27 if 26 <= paper[1] <= 27 else paper[1], 1]
    detail = f"paper's geometry {paper[0]:.1f} and {paper[1]:.1f}"
    t.says("what this says", (
        "**What this says**: the numbers of E7.1 for equal values are too low for these arrays in all sixteen geometries." + rest, enough,
        lower_limit, detail))
    t.says("the limits", (
        "**Limits**: the drift model of E1 without programming and read noise; two references that do not spread the values; {} instances.",
        [INSTANCES], True, ""))
    t.end()


def over_one_level(a, most, many):
    """The largest share of events over one level at the points of the grid up to the number of events that these geometries need."""
    out = []
    for g in many:
        share, mean = a[g]["outside"].sum(axis=0) / a[g]["events"].sum(axis=0), a[g]["events"].sum(axis=0) / (INSTANCES * BATCH)
        out.append(float(share[mean <= most[g]].max()))
    return max(out)


# ---------------------------------------------------------------- the whole check, planted errors
def compare(rep, run, log_path, protocol, h, a, b):
    log = log_path.read_text()
    section_run(rep, run, log)
    section_scales(rep, run, h)
    section_rebuilt(rep, h, a)
    T = tables(a, h) | count_tables(b, h)
    section_tables(rep, run, a, T)
    section_counts(rep, run, h, b, T)
    passed = section_gate(rep, run, log, a)
    section_text(rep, run, log, protocol.read_text(), a, b, T, h, passed)


def selftest(folder, run, log_path, h, a, b):
    """Every planted error is made in a fresh copy of the run, its log, the protocol or the records, and has to make items fail
    that pass without it."""
    rep = Report()
    rep.say(f"{EXP} self-test of the independent check, copies of {run.name}")

    def results(name, change=None, spoil=None):
        base = folder / name
        shutil.rmtree(base, ignore_errors=True)
        copy = base / run.name
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns("partial", "records", "independent_check.txt"))
        log, protocol, x, y = base / log_path.name, base / "protocol.md", a, b
        shutil.copy(log_path, log)
        shutil.copy(ROOT / PROTOCOL, protocol)
        if spoil:
            x, y = ({c: {k: v.copy() for k, v in d.items()} for c, d in z.items()} for z in (a, b))
            spoil(x, y)
        if change:
            change(copy, log, protocol)
        q = Report(quiet=True)
        compare(q, copy, log, protocol, h, x, y)
        return q
    clean = results("unchanged")
    at_first = {v for v in clean.lines if v.startswith("FAIL")}
    rep.item("the unchanged copy: items that fail also in the run itself, not counted below", True,
             f"{clean.passed} PASS, {len(clean.failed)} FAIL {clean.failed or ''}".strip())

    def planted(name, text, **how):
        q = results(name, **how)
        found = [v[6:] for v in q.lines if v.startswith("FAIL") and v not in at_first and "every item above supports" not in v]
        rep.item(f"planted: {text}", found, f"{len(found)} items fail: " + " | ".join(v[:100] for v in found[:4]) + (
            " | ..." if len(found) > 4 else "") if found else "not caught")

    def one_miss(x, _):
        x[2, 4]["missed"][instance_of(2, 4), 1, 1] += 1

    def law(x, _):
        x[3, 2]["law"][instance_of(3, 2), 0, 1, 3] *= 1.001

    def events_needed(x, _):
        x[4, 4]["K_values"][instance_of(4, 4), 2, 0, 0] += 1

    def second_part(_, y):
        k, j = AGAIN[3]
        y[3]["missed"][k, j] += np.array([1, -1])

    def row(name, column, new, **where):
        return lambda c, *_: edit_cell(c / f"{name}.csv", where, column, new)
    planted("a_miss", "one miss more in one array of the records", spoil=one_miss)
    planted("b_law", "the law of the digits of one array and one reference 0.1 % too high in the records", spoil=law)
    planted("c_K", "a number of events from which the values law stays within 10 % one higher in the records", spoil=events_needed)
    planted("d_second", "a miss of s_128 counted as one of s_0 in the second part", spoil=second_part)
    planted("e_interval", "the exact interval in place of that over the instances", change=row(
        "by_mean_events", "hi", "22.297", cell_bits="1", digit_bits="1", drift_scale="0.0164"))
    planted("f_scale", "a drift scale", change=row("by_mean_events", "drift_scale", "0.000164", cell_bits="4", digit_bits="4",
                                                   drift_scale="0.000165"))
    planted("g_boundary", "a boundary between the wrong points of the grid", change=row(
        "boundaries", "digits_10%", "17.2", cell_bits="2", digit_bits="1"))
    planted("h_two_sided", "the boundary of the counts taken on both sides of 1/q", change=row(
        "counts_digits_of_8_bits", "boundary_10%", ">641", cell_bits="4", drift_scale="1.57e-05"))
    planted("q_repetition", "the first count of 641 events in the table of the repetition", change=row(
        "counts_again", "times_q", "0.898", drift_scale="0.000104"))
    planted("i_devices", "an interval over cases and times in place of arrays", change=row(
        "fitted_devices", "lo", "8.842", geometries="other geometries, digits of 1 bit", mean_events="1 to 5"))
    planted("j_spread", "the spread beyond counting with the mean number of wrong outputs", change=row(
        "spread_over_instances", "spread_beyond_counting", "9.60", time_t0="40"))
    planted("k_gate", "G1 false in config.json", change=lambda c, *_: edit(
        c / "config.json", '"G1_the_digits_predict_the_misses": true', '"G1_the_digits_predict_the_misses": false'))
    planted("l_log", "a number of the log", change=lambda c, log, p: edit(log, "10053.6 from the law of the digits",
                                                                          "10035.6 from the law of the digits"))
    planted("m_table", "a cell of the second table of the Record", change=lambda c, log, p: edit(
        p, "1.448 (1.259 to 1.634)", "1.448 (1.295 to 1.634)"))
    planted("n_number", "a number of a sentence", change=lambda c, log, p: edit(
        p, "144 events are needed instead of 50", "144 events are needed instead of 81"))
    planted("o_words", "both laws exchanged in a sentence", change=lambda c, log, p: edit(
        p, "times the law of the lines, which leaves out", "times the law of the values, which leaves out"))
    planted("p_more", "a sentence that nothing supports", change=lambda c, log, p: p.write_text(
        p.read_text() + "\n- With programming noise the numbers are the same.\n"))
    rep.total()
    return 0 if not rep.failed else 1


def main():
    ap = argparse.ArgumentParser(description="Independent check of E7.2 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E7.2/<run>")
    ap.add_argument("--cache", help="directory for my rebuilt arrays")
    ap.add_argument("--selftest", metavar="DIR", help="plant errors in copies under DIR; nothing is written into the run")
    args = ap.parse_args()
    run = Path(args.run).resolve()
    log_path = ROOT / "logs" / EXP / f"{EXP}_{run.name}.log"
    a, b, h = load_records(run), load_counts(run), heavy(args.cache)
    if args.selftest:
        return selftest(Path(args.selftest), run, log_path, h, a, b)
    rep = Report()
    rep.say(f"{EXP} independent check of {run.name}")
    compare(rep, run, log_path, ROOT / PROTOCOL, h, a, b)
    rep.total()
    (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n", encoding="utf-8")
    return 0 if not rep.failed else 1


if __name__ == "__main__":
    sys.exit(main())
