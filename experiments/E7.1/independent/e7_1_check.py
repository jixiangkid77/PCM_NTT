"""Independent check of E7.1, from the protocol, the plan and the outputs of a run.

P(K) comes from convolving the mass on the alphabet with itself, one value at a time, and from
inner products of the convolved masses; I use the characteristic sums only for the largest |phi|
and to check my own convolution. The three wrong coefficients taken as one error I count by
solving for the value of the third coefficient, which enters s0 s2 - s1^2 linearly, and I confirm
it by brute force on some triples. The simulation of many wrong coefficients I repeat with a
generator of this script, output by output and summed exactly over the last coefficient. No code
of the experiment is imported.

    python3 -B experiments/E7.1/independent/e7_1_check.py --run results/E7.1/<run>
"""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import runpy
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
PLAN = "experiments/E7.1/E7_1_config.py"
PROTOCOL = "experiments/E7.1/E7_1_protocol.md"
MASS = "results/E6.4/20261224_2200/quantities.json"
LIMITS = "results/E0.1/20261225_0100/limits.csv"
P = {k: v for k, v in runpy.run_path(str(ROOT / PLAN)).items() if k.isupper()}
N, Q = P["N"], P["Q"]
OMEGA = 5685                       # root of order N modulo Q
CELL, DAC = 2, 1                   # geometry of the moduli, of the masses and of part B
SEED = 25122026                    # generator of this script
DIRECT = 3_000_000                 # outputs per weight simulated one by one
COMPLETED = 200_000                # draws per weight completed exactly over the last coefficient
SPREAD = 4                         # simulated shares agree within so many standard errors
TAIL, SILENT_TAIL = 0.025, 0.05    # tails of the intervals and of the upper limit of silent outputs
PCT = {t: f"{round(100 * t)}%" for t in P["TOLERANCES"]}
WORDS = {"no": "0", "one": "1", "two": "2", "three": "3", "four": "4"}
LIMIT_COLUMNS = {**{f"{name}_{PCT[t]}": spec for t in P["TOLERANCES"]
                    for name, spec in (("K_within", "d"), ("bound", "ceil"),
                                       ("mean_K_within", ".1f"))}, "largest_phi": ".4f"}
FORMATS = {"modulus": "s", "q": "d", "cell_bits": "d", "dac_bits": "d", "alphabet": "d",
           "q_over_A": ".1f", **LIMIT_COLUMNS, **{f"qP_{k}": ".4g" for k in P["K_SHOWN"]}}
MASS_FORMATS = {"mass": "s", "values_with_mass": "d", "variance_over_mean_of_K": "d",
                **LIMIT_COLUMNS}


class Report:
    """One line per item; every item counts the compared values and those that differ."""

    def __init__(self):
        self.lines, self.passed = [], True

    def say(self, line):
        self.lines.append(line)
        print(line, flush=True)

    def count(self, text, values, differ, may_be_empty=False):
        good = differ == 0 and (values > 0 or may_be_empty)
        self.passed &= good
        self.say(f"  {text:<78s} {values:>10d} values, {differ:>8d} differ  "
                 f"{'ok' if good else 'FAIL'}")

    def equal(self, text, mine, theirs):
        mine, theirs = list(mine), list(theirs)
        if len(mine) != len(theirs):
            size = max(len(mine), len(theirs), 1)
            return self.count(text, size, size)
        self.count(text, len(mine), sum(a != b for a, b in zip(mine, theirs)))


def write(value, spec):
    if value is None:
        return "none"
    if spec == "s":
        return str(value)
    if spec == "ceil":
        return str(math.ceil(value))
    return format(int(value) if spec == "d" else float(value), spec)


def like(value, printed):
    """A number written as the run printed it: the same decimals, or digits of the mantissa."""
    s = str(printed).strip()
    if m := re.fullmatch(r"-?\d+\.(\d+)", s):
        return f"{float(value):.{len(m[1])}f}"
    if m := re.fullmatch(r"-?\d(?:\.(\d+))?[eE]([+-]?\d+)", s):
        return f"{float(value):.{len(m[1] or '')}e}"
    return str(int(round(float(value)))) if re.fullmatch(r"-?\d+", s) else f"{value} ({s}?)"


def as_printed(mine, theirs):
    """My values in the format of the run, and the run's values rewritten in that format."""
    return [like(m, t) for m, t in zip(mine, theirs)], [like(float(t), t) for t in theirs]


def table(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def mirror(v):
    """v(-x) for x = 0 .. q - 1."""
    return np.roll(v[::-1], 1)


# ---- A: convergence -------------------------------------------------------------------------

def alphabet(q, cell, dac):
    """{+-2^e mod q} for e = cell s + dac d over the slices s and digits d of a number of q's bits."""
    return np.array(sorted({v for e in exponents(q, cell, dac) for v in (pow(2, e, q),
                                                                         q - pow(2, e, q))}))


def exponents(q, cell, dac):
    bits = q.bit_length()
    return sorted({cell * s + dac * d for s in range(-(-bits // cell)) for d in range(-(-bits // dac))})


def miss(q, values, steps, weights=None):
    """q P(k) - 1 for k = 0 .. 2 steps, q P_k(0) - 1 read off the masses for k <= steps, and
    q |P_steps|^2 - 1, which bounds |q P(k) - 1| for every k >= 2 steps (see `within`).

    The mass of a sum of k values is the mass of k - 1 values shifted by every value, and
    P(a + b) = sum_x P_a(x) P_b(-x). Without weights the mass is uniform on the symmetric alphabet,
    and the shift by -a is the mirror of the shift by a.
    """
    uniform = weights is None
    weights = np.full(len(values), 1 / len(values)) if uniform else weights
    pick = values < q / 2 if uniform else weights > 0
    mass = np.zeros(q)
    mass[0] = 1.0
    joint, direct = np.ones(2 * steps + 1), np.ones(steps + 1)
    for k in range(1, steps + 1):
        new = np.zeros(q)
        for a, w in zip(values[pick], weights[pick]):
            source = mass if uniform else w * mass
            new[a:] += source[:q - a]
            new[:a] += source[q - a:]
        if uniform:
            new = (new + mirror(new)) / len(values)
        joint[2 * k - 1], joint[2 * k] = mass @ mirror(new), new @ mirror(new)
        mass = new
        direct[k] = mass[0]
    return q * joint - 1, q * direct - 1, q * (mass @ mass) - 1


def characteristic(q, values, weights=None):
    """phi(u) = sum over the alphabet of p(a) exp(2 pi i u a / q), from its definition."""
    u = np.arange(q, dtype=np.int64)
    angle = 2 * np.pi * np.arange(q) / q
    if weights is None:                      # uniform and symmetric: real
        cosine = np.cos(angle)
        return 2 * sum(cosine[u * a % q] for a in values[values < q / 2]) / len(values)
    table_ = np.exp(1j * angle)
    return sum(w * table_[u * a % q] for a, w in zip(values, weights) if w > 0)


def sums_of_powers(phi, top):
    """Real part of the sum over u != 0 of phi(u)^k for k = 0 .. top."""
    power, out = np.ones(len(phi) - 1, dtype=phi.dtype), np.zeros(top + 1)
    for k in range(top + 1):
        out[k] = power.sum().real
        power *= phi[1:]
    return out


def within(dev, t, k_max, bound_beyond):
    """Smallest K with |q P(k) - 1| <= t for all K <= k <= k_max, or None.

    Beyond the last computed k = 2M: q P(a + b) - 1 = <f_a, f_b(-.)> / q with f_k = q P_k - 1, and
    a convolution does not increase the norm of f, so |q P(k) - 1| <= |f_M|^2 / q = q |P_M|^2 - 1.
    """
    top = len(dev) - 1
    if top < k_max and bound_beyond > t:
        return None
    bad = np.flatnonzero(np.abs(dev[1:min(top, k_max) + 1]) > t)
    return int(bad[-1]) + 2 if len(bad) else 1


def distribution(means, k, dispersion):
    """P(K = 0 .. top) for each mean: Poisson, or negative binomial with variance `dispersion` times
    the mean, generating function (1 + (D - 1)(1 - z))^(-mean/(D - 1)); built from the ratios
    P(K = k) / P(K = k - 1)."""
    means = means[:, None]
    if dispersion == 1:
        first, step = -means, np.log(means) - np.log(k)
    else:
        b = dispersion - 1
        first = -means / b * math.log1p(b)
        step = np.log(k - 1 + means / b) + math.log(b / (1 + b)) - np.log(k)
    return np.exp(np.concatenate([first, first + np.cumsum(step, axis=1)], axis=1))


def mean_within(dev, bound_beyond, t, dispersion=1, step=0.05):
    """Smallest mean m0 with |q P(miss | K >= 1) - 1| <= t for every mean >= m0 of K.

    My reading: P(miss | K >= 1) = sum over k >= 1 of P(K = k) P(k) / (1 - P(K = 0)). Terms beyond
    the computed k are bounded as in `within`; I find the last mean on a grid where the deviation
    with that bound exceeds t, refine it by bisection, and bound the deviation beyond the grid by
    the mass of K on the computed k.
    """
    top = len(dev) - 1
    k = np.arange(1, top + 1)
    beyond = abs(bound_beyond)

    def excess(means):
        p = distribution(np.atleast_1d(means), k, dispersion)
        given = 1 - p[:, 0]
        tail = np.clip(given - p[:, 1:].sum(axis=1), 0, None) * beyond
        return (np.abs(p[:, 1:] @ dev[1:]) + tail) / given - t, p[:, 1:].sum(axis=1), given

    grid = np.arange(step, 2 * dispersion * top + 50, step)
    values = np.concatenate([excess(grid[i:i + 2000])[0] for i in range(0, len(grid), 2000)])
    _, left, given = excess(grid[-1])
    if np.abs(dev[1:]).max() * left[0] + beyond > t * given[0]:
        return None
    above = np.flatnonzero(values > 0)
    if len(above) == 0:
        return float(step)
    low, high = grid[above[-1]], grid[above[-1]] + step
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if excess(middle)[0][0] > 0 else (low, middle)
    return high


def limits_of(q, values, weights=None, steps=None):
    """Largest |phi|, P(k), K within t and bounds of one mass."""
    dev, direct, beyond = miss(q, values, steps or P["K_MAX"] // 2, weights)
    phi = characteristic(q, values, weights)
    largest = float(np.abs(phi[1:]).max())
    return {"largest_phi": largest, "dev": dev, "direct": direct, "beyond": beyond,
            "sums": sums_of_powers(phi, len(dev) - 1),
            **{f"qP_{k}": dev[k] + 1 for k in P["K_SHOWN"]},
            **{f"K_within_{PCT[t]}": within(dev, t, P["K_MAX"], beyond) for t in P["TOLERANCES"]},
            **{f"bound_{PCT[t]}": math.log((q - 1) / t) / math.log(1 / largest)
               for t in P["TOLERANCES"]}}


def convergence():
    """My columns of every geometry at q and every modulus, keyed by (q, cell bits, digit bits)."""
    rows, done = {}, {}
    names = dict((q, name) for name, q in P["MODULI"])
    wanted = [(Q, c, d) for c, d in P["GEOMETRIES"]] + [(q, CELL, DAC) for _, q in P["MODULI"]]
    for q, cell, dac in wanted:
        values = alphabet(q, cell, dac)
        key = (q, tuple(values))
        if key not in done:
            steps = None if q * len(values) < 10 ** 7 else -(-max(P["K_SHOWN"]) // 2)
            done[key] = limits_of(q, values, steps=steps)
            done[key].update({"alphabet": len(values), "q_over_A": q / len(values),
                              **{f"mean_K_within_{PCT[t]}": mean_within(
                                  done[key]["dev"], done[key]["beyond"], t)
                                 for t in P["TOLERANCES"]}})
        rows[q, cell, dac] = dict(done[key], modulus=names[q], q=q, cell_bits=cell, dac_bits=dac)
    return rows


def masses():
    """My rows of masses.csv: uniform and measured mass at q, 2-bit cells, 1-bit digits."""
    rows = {}
    for name, weights in (("uniform", None), ("measured", measured_mass()[0])):
        base = limits_of(Q, VALUES, weights)
        base.update(mass=name, values_with_mass=len(VALUES) if weights is None
                    else int(np.count_nonzero(weights)))
        for d in P["DISPERSIONS"]:
            rows[name, d] = dict(base, variance_over_mean_of_K=d, **{
                f"mean_K_within_{PCT[t]}": mean_within(base["dev"], base["beyond"], t, d)
                for t in P["TOLERANCES"]})
    return rows


def predicted_size(q):
    """|A| = 4 b - 2 for an odd number b of bits and 4 b - 4 for an even one, b = ceil(log2 q)."""
    b = math.ceil(math.log2(q))
    return 4 * b - 2 if b % 2 else 4 * b - 4


def inversions(rows, t):
    """Pairs of alphabets at q where K within t falls while the largest |phi| grows."""
    points = sorted({(round(r["largest_phi"], 12), r[f"K_within_{PCT[t]}"]) for r in rows})
    return [((ka, round(ma, 3)), (kb, round(mb, 3))) for i, (ma, ka) in enumerate(points)
            for mb, kb in points[i + 1:] if mb > ma and kb < ka]


# ---- B: arithmetic for wrong repairs --------------------------------------------------------

Z = np.array([pow(OMEGA, -i, Q) for i in range(N)], dtype=np.int64)     # locator of coordinate i
ZZ = Z * Z % Q
INV = np.array([pow(x, Q - 2, Q) for x in range(Q)], dtype=np.int64)    # INV[0] = 0
IS_ROOT = np.array([x != 0 and pow(x, N, Q) == 1 for x in range(Q)])
VALUES = alphabet(Q, CELL, DAC)
INDEX = np.full(Q, -1)
INDEX[VALUES] = np.arange(len(VALUES))
SUMS_IN_A = np.array([np.count_nonzero(INDEX[(t + VALUES) % Q] >= 0) for t in range(Q)])
UNIFORM_SYNDROMES = N * (Q - 1) / Q ** 3            # share taken as one error, uniform syndromes
VALUE_UNIT = N * len(VALUES) / Q ** 3               # the same with the value test


def measured_mass():
    """The mass of E6.4 on A, pooled over its times; counts outside A and values given."""
    pairs = json.loads((ROOT / MASS).read_text())["value_freq"]
    mass = np.zeros(len(VALUES))
    outside = 0
    for value, count in pairs:
        if INDEX[value % Q] >= 0:
            mass[INDEX[value % Q]] += count
        else:
            outside += count
    return mass / mass.sum(), outside, len(pairs)


def syndromes(places, errors):
    return np.stack([errors.sum(axis=1), (errors * Z[places]).sum(axis=1),
                     (errors * ZZ[places]).sum(axis=1)], axis=1) % Q


def looks_single(s):
    """Silent, taken as one error (s1/s0 a root of order N, s0 s2 = s1^2), and so with s0 in A."""
    s0, s1, s2 = s.T
    silent = (s0 == 0) & (s1 == 0) & (s2 == 0)
    one = (s0 != 0) & ((s0 * s2 - s1 * s1) % Q == 0) & IS_ROOT[s1 * INV[s0] % Q]
    return silent, one, one & (INDEX[s0] >= 0)


def completions(t, places):
    """The value c of A at each coordinate of `places` that makes t + c (1, z, z^2) look like one
    error, for partial syndromes t of shape (n, 3).

    u0 u2 - u1^2 = (t0 t2 - t1^2) + c (t0 z^2 - 2 t1 z + t2), so c is unique where the slope is
    nonzero. Where slope and constant vanish, t is a multiple of (1, z, z^2) ("flat" places).
    Returns the index of c in A or -1, whether u0 then lies in A, and the flat places.
    """
    t0, t1, t2 = (t[:, r, None] for r in range(3))
    z, zz = Z[places], ZZ[places]
    slope = (t0 * zz - 2 * t1 * z + t2) % Q
    constant = (t0 * t2 - t1 * t1) % Q
    c = (Q - constant) * INV[slope] % Q
    u0, u1 = (t0 + c) % Q, (t1 + c * z) % Q
    one = (INDEX[c] >= 0) & (u0 != 0) & IS_ROOT[u1 * INV[u0] % Q]
    return np.where(one, INDEX[c], -1), one & (INDEX[u0] >= 0), (slope == 0) & (constant == 0)


def three_wrong(masses_):
    """Three wrong coefficients with values of A that look like one error, exactly.

    The cyclic shift by t multiplies s_r by w^-rt and keeps both conditions, so the first
    coordinate is 0. For every second coordinate j and pair of values (a, b) I solve for the value
    at every third coordinate l. A triple with its values appears twice among the ordered (j, l),
    and 3 of its N shifts contain 0, so the totals are N X / 6.
    """
    n = len(VALUES)
    a, b = np.divmod(np.arange(n * n), n)
    count, weight, flat, by_place = np.zeros(2, dtype=np.int64), np.zeros((len(masses_), 2)), 0, {}
    for j in range(1, N):
        t = np.stack([VALUES[a] + VALUES[b], VALUES[a] + VALUES[b] * Z[j],
                      VALUES[a] + VALUES[b] * ZZ[j]], axis=1) % Q
        places = np.delete(np.arange(1, N), j - 1)
        index, in_a, degenerate = completions(t, places)
        one = index >= 0
        count += [np.count_nonzero(one), np.count_nonzero(in_a)]
        for m, mass in enumerate(masses_):
            w = (mass[a] * mass[b])[:, None] * mass[np.maximum(index, 0)]
            weight[m] += [w[one].sum(), w[in_a].sum()]
        flat += int(np.count_nonzero(degenerate))
        for col in np.flatnonzero(one.any(axis=0)):
            by_place[j, int(places[col])] = (int(one[:, col].sum()), int(in_a[:, col].sum()))
    total = N * count
    return {"count": total // 6, "whole": int(np.count_nonzero(total % 6)), "flat": flat,
            "share": weight * N / 6 / math.comb(N, 3), "by_place": by_place}


def brute_force(j, l):
    """Values at coordinates 0, j, l, all |A|^3 of them, that look like one error."""
    e = np.stack(np.meshgrid(VALUES, VALUES, VALUES, indexing="ij"), axis=-1).reshape(-1, 3)
    _, one, in_a = looks_single(syndromes(np.broadcast_to([0, j, l], e.shape), e))
    return int(one.sum()), int(in_a.sum())


def draw(rng, n, w):
    """Outputs with w wrong coordinates, uniform, an output with a repeat dropped; values uniform
    on A."""
    places = rng.integers(0, N, (n, w))
    keep = (np.diff(np.sort(places, axis=1), axis=1) != 0).all(axis=1)
    return places[keep], VALUES[rng.integers(0, len(VALUES), (int(keep.sum()), w))]


def simulate(rng, w, outputs):
    """Silent outputs, taken as one error, taken as one with the value in A, and outputs."""
    counts = np.zeros(4, dtype=np.int64)
    while counts[3] < outputs:
        places, errors = draw(rng, 500_000, w)
        counts += [*(np.count_nonzero(f) for f in looks_single(syndromes(places, errors))),
                   len(places)]
    return counts


def completed(rng, w, draws, chunk=8_000):
    """Shares of taken as one error, of so with the value in A, and of silent outputs, with the
    last coefficient summed over every free coordinate and value of A, and their standard errors.

    At a flat place the syndromes are (t0 + c)(1, z, z^2): one error unless c = -t0, which is
    silent.
    """
    n, rows, done = len(VALUES), [], 0
    while done < draws:
        places, errors = draw(rng, chunk, w - 1)
        t = syndromes(places, errors)
        index, in_a, flat = completions(t, np.arange(N))
        free = np.ones(index.shape, dtype=bool)
        free[np.arange(len(t))[:, None], places] = False
        flat &= free
        cancel = INDEX[(Q - t[:, :1]) % Q] >= 0
        rows.append(np.stack([((index >= 0) & free).sum(axis=1) + (flat * (n - cancel)).sum(axis=1),
                              (in_a & free).sum(axis=1) + (flat * SUMS_IN_A[t[:, :1]]).sum(axis=1),
                              (flat * cancel).sum(axis=1)], axis=1) / ((N - w + 1) * n))
        done += len(t)
    rows = np.concatenate(rows)
    return rows.mean(axis=0), rows.std(axis=0, ddof=1) / math.sqrt(len(rows))


def binomial_below(k, n, p):
    """P(X <= k) for X binomial(n, p), from the ratios of successive terms, in logarithms."""
    j = np.arange(1, k + 1)
    log = n * math.log1p(-p) + np.concatenate(
        [[0.0], np.cumsum(np.log((n - j + 1) / j) + math.log(p) - math.log1p(-p))])
    top = log.max()
    return math.exp(top) * float(np.exp(log - top).sum())


def exact_interval(k, n, tail=TAIL):
    """Clopper-Pearson: P(X >= k | lo) = tail and P(X <= k | hi) = tail, by bisection in log p."""
    def solve(target, below):
        low, high = -60.0, -1e-12
        for _ in range(100):
            middle = (low + high) / 2
            low, high = (middle, high) if below(math.exp(middle)) > target else (low, middle)
        return math.exp(high)
    return (0.0 if k == 0 else solve(1 - tail, lambda p: binomial_below(k - 1, n, p)),
            solve(tail, lambda p: binomial_below(k, n, p)))


# ---- checks ---------------------------------------------------------------------------------

def check_plan(report, stored, run):
    report.say("A. plan and inputs")
    plan = dict(P)
    smoke = plan.pop("SMOKE")
    if run.name.endswith("_smoke"):
        plan.update(smoke)
    plan = json.loads(json.dumps(plan))
    config = stored["config"]
    names = sorted(set(plan) | set(config))
    report.equal("parameters of the run against the plan", [json.dumps(plan.get(n)) for n in names],
                 [json.dumps(config.get(n)) for n in names])
    present = {f: h for f, h in stored["files"].items() if (ROOT / f).is_file()}
    report.equal(f"SHA-256 of the files of the run in this copy ({len(present)} of "
                 f"{len(stored['files'])})", [hashlib.sha256((ROOT / f).read_bytes()).hexdigest()
                                              for f in present], list(present.values()))
    report.equal("measured mass of E6.4 and counts of E0.1 named in config.json",
                 [MASS.split("/")[2], "E0.1 " + LIMITS.split("/")[2]],
                 [stored.get("measured_mass"), stored.get("counts_of")])
    report.equal("w has order N modulo q", [1, Q - 1], [pow(OMEGA, N, Q), pow(OMEGA, N // 2, Q)])
    return config


def compare_table(report, name, rows, keys, formats, theirs):
    report.equal(f"{name}: rows and columns", [len(keys), sorted(formats)],
                 [len(theirs), sorted(theirs[0]) if theirs else []])
    for column, spec in formats.items():
        report.equal(f"{name}: {column}", [write(rows[k][column], spec) for k in keys],
                     [r.get(column, "missing") for r in theirs[:len(keys)]])


def check_convergence(report, rows, mrows, run, known):
    report.say("B. convergence of the miss probability")
    every = [*rows.values(), *mrows.values()]
    mine = list({id(r["dev"]): r for r in every}.values())
    worst = max(np.abs(r["dev"] - r["sums"]).max() / max(1, np.abs(r["dev"]).max()) for r in mine)
    report.count("q P(k) - 1, convolution against sums of phi^k, relative 1e-9",
                 sum(len(r["dev"]) for r in mine), int(worst > 1e-9))
    report.count("q P(k) read off the masses against inner products",
                 sum(len(r["direct"]) for r in mine),
                 sum(int(np.count_nonzero(np.abs(r["direct"] - r["dev"][:len(r["direct"])])
                                          > 1e-9 * np.maximum(1, np.abs(r["direct"]))))
                     for r in mine))
    report.count("K and mean K within t determined to K_MAX and beyond", 4 * len(every),
                 sum(r[f"{f}_{PCT[t]}"] is None for r in every
                     for f in ("K_within", "mean_K_within") for t in P["TOLERANCES"]))
    for name, keys in (("geometries.csv", [(Q, c, d) for c, d in P["GEOMETRIES"]]),
                       ("moduli.csv", [(q, CELL, DAC) for _, q in P["MODULI"]])):
        compare_table(report, name, rows, keys, FORMATS, table(run / name))
    compare_table(report, "masses.csv", mrows, list(mrows), MASS_FORMATS, table(run / "masses.csv"))
    exponent = exponents(Q, CELL, DAC)
    unused = VALUES[measured_mass()[0] == 0]
    lost = sorted({e for e in exponent if pow(2, e, Q) in unused or Q - pow(2, e, Q) in unused})
    times = json.loads((ROOT / MASS).read_text())["per_time"]
    events = {p["t"]: sum(k * c for k, c in p["K_hist"]) for p in times}
    said = re.search(r"(\d+) % of its events come from (\d+) and (\d+) t0", text_of(PROTOCOL))
    report.equal("protocol: share of the events of E6.4 at the two latest times",
                 *as_printed([100 * sum(events.get(int(t), 0) for t in said.groups()[1:])
                              / sum(events.values())], [said[1]]) if said else ([], [None]))
    said = re.search(r"E6\.4 gives ([\d.]+) to ([\d.]+) from (\d+) t0 on", text_of(PROTOCOL))
    spread = [p["varK"] / p["meanK"] for p in times if said and p["t"] >= int(said[3])]
    report.equal("protocol: variance over mean of K in E6.4 from that time on",
                 *as_printed([min(spread), max(spread)], said.groups()[:2]) if said else ([], [None]))
    sizes = [rows[q, CELL, DAC]["alphabet"] for _, q in P["MODULI"]]
    report.equal("|A| = 4 log2 q - 2 or - 4 for 2-bit cells and 1-bit digits", sizes,
                 [predicted_size(q) for _, q in P["MODULI"]])
    pairs = [(r[f"K_within_{PCT[t]}"], math.ceil(r[f"bound_{PCT[t]}"])) for r in every
             for t in P["TOLERANCES"]]
    report.count("every bound at most K_MAX", len(pairs), sum(b > P["K_MAX"] for _, b in pairs))
    geometry = [rows[Q, c, d] for c, d in P["GEOMETRIES"]]
    for key, r in [*rows.items(), *mrows.items()]:
        known += [(float(r[c]), f"{key}: {c}") for c in {**FORMATS, **MASS_FORMATS}
                  if c in r and not isinstance(r[c], str) and r[c] is not None]
    base = rows[Q, CELL, DAC]["K_within_1%"]
    k1 = [r["K_within_1%"] for r in geometry]
    near = [k for k in k1 if k <= 1.5 * min(k1)]
    known += [(r["K_within_1%"] / base, f"K within 1 % over {base}, cells {r['cell_bits']}, "
               f"digits {r['dac_bits']}") for r in geometry]
    known += [(float(len(near)), "geometries with K within 1 % under 1.5 times the least"),
              (float(len(geometry)), "geometries"), (float(len(unused)), "values without mass"),
              (min(b / k for k, b in pairs), "least printed bound over K"),
              (max(b / k for k, b in pairs), "largest printed bound over K")]
    facts = {"near": near, "ratio": [min(b / k for k, b in pairs), max(b / k for k, b in pairs)],
             "inversions": {t: inversions(geometry, t) for t in P["TOLERANCES"]},
             "lost": lost, "unused": [int(v) for v in unused]}
    return {"G1": all(k is not None and k <= b for k, b in pairs)}, facts


def check_three(report, run, known):
    report.say("C. three wrong coefficients, exact")
    measured, outside, values = measured_mass()
    report.count("values of the mass of E6.4 outside A", values, outside > 0)
    exact = three_wrong([np.full(len(VALUES), 1 / len(VALUES)), measured])
    report.count("ordered pairs (j, l) give whole totals N X / 6", 2, exact["whole"])
    report.count("no two coefficients make the third free (flat places)", 255 * 254, exact["flat"])
    rng = np.random.default_rng(SEED)
    hits = sorted(exact["by_place"])
    chosen = [hits[i] for i in rng.choice(len(hits), min(6, len(hits)), replace=False)]
    chosen += [tuple(int(x) for x in 1 + rng.choice(N - 1, 2, replace=False)) for _ in range(6)]
    report.equal(f"{len(chosen)} triples by brute force over all values",
                 [brute_force(j, l) for j, l in chosen],
                 [exact["by_place"].get((j, l), (0, 0)) for j, l in chosen])
    triples = math.comb(N, 3) * len(VALUES) ** 3
    limits = next(r for r in table(ROOT / LIMITS) if r["transforms"] == "cyclic, negacyclic")
    report.equal("E0.1 limits.csv: positions, alphabet, triples",
                 [N, len(VALUES), triples], [int(limits[c]) for c in ("positions", "alphabet", "triples")])
    of_e01 = [int(limits["taken_as_single"]), 4 * int(limits["silent"])]
    report.equal("E0.1 limits.csv: taken as single, 4 x silent quadruples (value test)",
                 [int(c) for c in exact["count"]], of_e01)
    report.equal("E0.1 limits.csv: share taken as single", *as_printed(
        [exact["count"][0] / triples], [limits["share_taken_as_single"]]))

    unit = N / Q ** 2
    share = {"uniform": exact["share"][0], "measured": exact["share"][1]}
    rows = {r["mass"]: r for r in table(run / "three_wrong.csv")}
    columns = {"share": lambda s: s[0], "in_units_of_N_over_q2": lambda s: s[0] / unit,
               "with_value_test": lambda s: s[1], "reduction": lambda s: 1 - s[1] / s[0]}
    report.equal("three_wrong.csv: rows", sorted(share), sorted(rows))
    for column, value in columns.items():
        report.equal(f"three_wrong.csv: {column}", *as_printed(
            [value(share[m]) for m in share], [rows.get(m, {}).get(column, "nan") for m in share]))
    g2 = [int(c) for c in exact["count"]] == of_e01 and all(
        like(share["uniform"][k], rows["uniform"][c]) == like(float(rows["uniform"][c]),
                                                              rows["uniform"][c])
        for k, c in enumerate(("share", "with_value_test")))
    known += [(float(triples), "C(N, 3) |A|^3"), (unit, "N/q^2"), (VALUE_UNIT, "N |A| / q^3"),
              (UNIFORM_SYNDROMES, "N (q - 1)/q^3"),
              (float(limits["share_silent"]), "E0.1 share silent of four"),
              (share["uniform"][1] / VALUE_UNIT, "value test, uniform, over N |A| / q^3")]
    known += [(f(share[m]), f"three wrong, {m}: {c}") for m in share for c, f in columns.items()]
    return {"G2": g2}, share


def check_many(report, config, run, known):
    report.say("D. many wrong coefficients, simulated")
    rows = table(run / "many_wrong.csv")
    rng = np.random.default_rng(SEED + 1)
    report.equal("many_wrong.csv: weights", config["WEIGHTS"],
                 [int(r["wrong_coefficients"]) for r in rows])
    out = lambda r: int(r["outputs"])
    report.count("outputs at least SAMPLES", len(rows), sum(out(r) < config["SAMPLES"] for r in rows))
    columns = ["share", "standard_error", "over_uniform_syndromes", "lo", "hi",
               "share_with_value_test", "with_value_test_over_N_A_over_q3", "value_test_lo",
               "value_test_hi", "silent_upper_limit"]
    derived, mine, theirs = [], [], []
    for r in rows:
        n, wrong, kept = out(r), int(r["repaired_wrongly"]), int(r["with_value_test"])
        interval = [x / UNIFORM_SYNDROMES for x in exact_interval(wrong, n)]
        in_a = [x / VALUE_UNIT for x in exact_interval(kept, n)]
        values = [wrong / n, math.sqrt(wrong) / n, wrong / n / UNIFORM_SYNDROMES, *interval,
                  kept / n, kept / n / VALUE_UNIT, *in_a,
                  exact_interval(int(r["silent"]), n, SILENT_TAIL)[1]]
        derived.append(dict(zip(columns, values), reduction=1 - kept / wrong))
        ours, printed = as_printed(values, [r.get(c, "nan") for c in columns])
        mine += ours
        theirs += printed
    report.equal("many_wrong.csv: shares, units, exact intervals, upper limit of silent",
                 mine, theirs)
    report.say("    upper limit of the silent share with a 2.5 % tail instead: " + ", ".join(
        f"{exact_interval(int(r['silent']), out(r), TAIL)[1]:.1e}" for r in rows))
    silent = sum(int(r["silent"]) for r in rows)
    report.count("many_wrong.csv: no silent output", len(rows), int(silent != 0))
    far_direct = far_completed = own_silent = 0
    for r, d in zip(rows, derived):
        w = int(r["wrong_coefficients"])
        direct = simulate(rng, w, DIRECT)
        mean, error = completed(rng, w, COMPLETED)
        own_silent += int(direct[0])
        report.say(f"    weight {w}: run {float(r['share']):.4e} +- {float(r['standard_error']):.1e}, "
                   f"one by one {direct[1] / direct[3]:.3e} ({direct[1]} of {direct[3]}), "
                   f"completed {mean[0]:.4e} +- {error[0]:.1e} ({mean[0] / UNIFORM_SYNDROMES:.3f} "
                   f"of uniform syndromes); value test run {float(r['share_with_value_test']):.2e}, "
                   f"completed {mean[1]:.2e} +- {error[1]:.0e}; silent per output {mean[2]:.1e}")
        for k, column in enumerate(("repaired_wrongly", "with_value_test")):
            theirs_share = int(r[column]) / out(r)
            theirs_se = math.sqrt(max(int(r[column]), 1)) / out(r)
            own_se = math.sqrt(max(direct[1 + k], 1)) / direct[3]
            far_direct += abs(theirs_share - direct[1 + k] / direct[3]) > SPREAD * math.hypot(
                theirs_se, own_se)
            far_completed += abs(theirs_share - mean[k]) > SPREAD * math.hypot(theirs_se, error[k])
        known += [(float(r[c]), f"many_wrong.csv weight {w}: {c}") for c in ("outputs",
                  "repaired_wrongly", "with_value_test", "silent")]
        known += [(v, f"weight {w}: {c}") for c, v in d.items()]
    known += [(1 - 2 * TAIL, "level of the exact intervals"),
              (1 - SILENT_TAIL, "level of the upper limit of silent outputs")]
    report.count(f"run against my simulation one by one, {DIRECT} outputs, {SPREAD} se",
                 2 * len(rows), far_direct)
    report.count(f"run against my exact completion, {COMPLETED} draws, {SPREAD} se", 2 * len(rows),
                 far_completed)
    report.count("my simulation one by one: no silent output", len(rows), own_silent)
    return {"G3": silent == 0 and len(rows) == len(config["WEIGHTS"])}, (rows, derived)


def text_of(path):
    path = ROOT / path
    return path.read_text() if path.is_file() else ""


def log_lines(run):
    return [re.match(r"\[([^\]]*)\] ?(.*)$", line).groups()
            for line in text_of(f"logs/E7.1/E7.1_{run.name}.log").splitlines()
            if re.match(r"\[[^\]]*\]", line)]


def check_log(report, run, facts):
    report.say("E. log")
    lines = [text for _, text in log_lines(run)]
    mine, theirs = [], []
    for name in ("geometries", "moduli", "three_wrong", "masses", "many_wrong"):
        with open(run / f"{name}.csv", newline="") as handle:
            rows = list(csv.reader(handle))
        start = lines.index(name) + 1 if name in lines else len(lines)
        block = [re.split(r"\s{2,}", line.strip()) for line in lines[start:start + len(rows)]]
        mine += rows
        theirs += block + [[]] * (len(rows) - len(block))
    report.equal("tables of the log against the CSV files", [json.dumps(r) for r in mine],
                 [json.dumps(r) for r in theirs])
    found = next((re.findall(r"= (\S+?);?(?:\s|$)", line) for line in lines
                  if line.startswith("N/q^2")), ["nan", "nan"])
    report.equal("log: N/q^2 and N |A| / q^3", *as_printed([N / Q ** 2, VALUE_UNIT], found))
    listed = next((line.split(":")[1] for line in lines if line.startswith("values of A without")),
                  "")
    report.equal("log: values of A without measured mass", facts["unused"],
                 [int(v) for v in re.findall(r"\d+", listed)])


def check_gates(report, gates, stored, run):
    report.say("F. gates")
    lines = [text for _, text in log_lines(run)]
    for name, value in sorted(gates.items()):
        stored_value = [v for k, v in stored.get("gates", {}).items() if k.split("_")[0] == name]
        logged = [m[1] for line in lines if (m := re.fullmatch(rf"{name}_\w*: (PASS|FAIL)", line))]
        report.equal(f"{name}: mine, config.json, log", [True, True, True],
                     [value, stored_value == [True], logged == ["PASS"]])


def sentences(rows, mrows, share, facts, many):
    """Sentences of the Record with the values of this check that they name, in their order."""
    g = lambda c, d, column: rows[Q, c, d][column]
    m = [rows[q, CELL, DAC] for _, q in P["MODULI"]]
    u, w = share["uniform"], share["measured"]
    base, near = g(2, 1, "K_within_1%"), facts["near"]
    table_, derived = many
    pick = lambda column: [float(r[column]) for r in table_]
    each = lambda *columns: [d[c] for d in derived for c in columns]
    return [
        ("K of the geometries",
         r"K within 1 % is (\d+) for 2-bit cells and 1-bit digits \(within 10 %: (\d+); mean of a "
         r"Poisson K within 1 %: ([\d.]+)\), (\d+) to (\d+) for (\d+) of the (\d+) geometries, (\d+) "
         r"for 3-bit cells and 8-bit digits, (\d+) and (\d+) for 4-bit cells with 4- and 8-bit "
         r"digits, ([\d.]+) and ([\d.]+) times (\d+)",
         [base, g(2, 1, "K_within_10%"), g(2, 1, "mean_K_within_1%"), min(near), max(near),
          len(near), len(P["GEOMETRIES"]), g(3, 8, "K_within_1%"), g(4, 4, "K_within_1%"),
          g(4, 8, "K_within_1%"), g(4, 4, "K_within_1%") / base, g(4, 8, "K_within_1%") / base, base]),
        ("exceptions to K following |phi|",
         r"at 1 %, 2-bit cells with 8-bit digits need (\d+) at ([\d.]+) and 3-bit cells with 2-bit "
         r"digits (\d+) at ([\d.]+); at 10 % there are (\w+) such inversions",
         [g(2, 8, "K_within_1%"), g(2, 8, "largest_phi"), g(3, 2, "K_within_1%"),
          g(3, 2, "largest_phi"), len(facts["inversions"][0.1])]),
        ("bounds over K", r"at most its bound, which is ([\d.]+) to ([\d.]+) times larger",
         facts["ratio"]),
        ("moduli", r"K within 1 % is (\d+) for ML-KEM \(q = (\d+)\), (\d+) for (\d+), (\d+) for Falcon "
         r"\((\d+)\) and (\d+) for ML-DSA \((\d+)\); the alphabet has (\d+), (\d+), (\d+) and (\d+) "
         r"values, .*? q/\|A\| grows from ([\d.]+) to (\d[\d ]*\d)",
         [x for r in m for x in (r["K_within_1%"], r["q"])] + [r["alphabet"] for r in m]
         + [m[0]["q_over_A"], m[-1]["q_over_A"]]),
        ("masses", r"gives no weight to (\d+) of the (\d+) values \(\+-2\^(\d+) and \+-2\^(\d+) mod "
         r"q\); its largest \|phi\| is ([\d.]+) against ([\d.]+), and K within 10 % and 1 % is (\d+) "
         r"and (\d+) instead of (\d+) and (\d+)\. The mean of K within 1 % is ([\d.]+) \(uniform\) "
         r"and ([\d.]+) \(measured\) for a Poisson K, and ([\d.]+) and ([\d.]+) when the variance "
         r"of K is twice its mean",
         [len(facts["unused"]), len(VALUES), *facts["lost"],
          *(mrows["measured", 1][c] for c in ("largest_phi",)), mrows["uniform", 1]["largest_phi"],
          *(mrows["measured", 1][f"K_within_{PCT[t]}"] for t in P["TOLERANCES"]),
          *(mrows["uniform", 1][f"K_within_{PCT[t]}"] for t in P["TOLERANCES"]),
          *(mrows[name, d]["mean_K_within_1%"] for d in (1, 2) for name in ("uniform", "measured"))]),
        ("three wrong coefficients",
         r"taken as one error in (\S+) of the patterns with uniform mass, (\S+) N/q\^2, the count of "
         r"E0\.1, and in (\S+) \((\S+) N/q\^2\) with the measured mass\. The value test leaves (\S+) "
         r"and (\S+): it removes (\S+) % and (\S+) % of them, still (\S+) times N \|A\| / q\^3 = "
         r"(\S+) for the uniform mass",
         [u[0], u[0] * Q ** 2 / N, w[0], w[0] * Q ** 2 / N, u[1], w[1], 100 * (1 - u[1] / u[0]),
          100 * (1 - w[1] / w[0]), u[1] / VALUE_UNIT, VALUE_UNIT]),
        ("simulated wrong repairs",
         r"of ([\d ]+), ([\d ]+) and ([\d ]+) outputs with (\d+), (\d+) and (\d+) wrong coefficients, "
         r"(\d+), (\d+) and (\d+) are repaired wrongly, (\S+) \((\S+) to (\S+)\), (\S+) \((\S+) to "
         r"(\S+)\) and (\S+) \((\S+) to (\S+)\) times N \(q - 1\)/q\^3 = (\S+), the share for uniform "
         r"syndromes: at four, six and ten wrong coefficients the share is that of uniform syndromes "
         r"within its (\d+) % interval \((-?\d+) % to \+?(\d+) %\), while three give (\S+) times",
         [*pick("outputs"), *P["WEIGHTS"], *pick("repaired_wrongly"),
          *each("over_uniform_syndromes", "lo", "hi"), UNIFORM_SYNDROMES, 100 * (1 - 2 * TAIL),
          100 * (min(each("lo")) - 1) if all(d["lo"] <= 1 <= d["hi"] for d in derived) else 0,
          100 * (max(each("hi")) - 1), u[0] / UNIFORM_SYNDROMES]),
        ("simulated value test",
         r"The value test leaves (\d+), (\d+) and (\d+), (\S+) \((\S+) to (\S+)\), (\S+) \((\S+) to "
         r"(\S+)\) and (\S+) \((\S+) to (\S+)\) times N \|A\| / q\^3: at every weight examined "
         r"\((\d+), (\d+), (\d+) and (\d+)\) it removes (\d+) % or more of the wrong repairs, but at three "
         r"and four it leaves (\S+) and (\S+) times",
         [*pick("with_value_test"), *each("with_value_test_over_N_A_over_q3", "value_test_lo",
                                          "value_test_hi"), 3, *P["WEIGHTS"],
          10 * math.floor(10 * min(1 - u[1] / u[0], *each("reduction"))), u[1] / VALUE_UNIT,
          derived[0]["with_value_test_over_N_A_over_q3"]]),
        ("upper limit of silent outputs",
         r"upper limit of the silent share \((\d+) %, one-sided\) is (\S+) at each weight",
         [100 * (1 - SILENT_TAIL), *each("silent_upper_limit")])]


NUMBER = re.compile(r"(?<![\w.^/:+-])(\d{1,3}(?:[ \u2009\u202f]\d{3})+(?!\d|\.\d)|\d+(?:\.\d+)?)"
                    r"(?:[eE]([+-]?\d+)|\s*(?:x|\u00d7)\s*10\^\(?([+-]?\d+)\)?)?(\s*%)?")


def check_record(report, run, gates, known, facts, said):
    """Every number of the Record against a value of this check, to the digits it is written with,
    and the sentences that name them."""
    report.say("G. record")
    text = text_of(PROTOCOL).split("## Record", 1)[-1].split("\n## ", 1)[0]
    bullets = [b for b in re.split(r"\n(?=- )", text.strip()) if b.startswith("- ")]
    report.count("bullets of the Record", len(bullets), 0)
    times = [stamp.split()[1][:5] for stamp, _ in log_lines(run)]
    values = np.array([v for v, _ in known])
    missing, total = [], 0
    for number, bullet in enumerate(bullets, 1):
        bullet = re.sub(r"`[^`]*`", " ", bullet)
        for clock in re.findall(r"\b\d\d:\d\d\b", bullet):
            total += 1
            if clock not in times[:1] + times[-1:]:
                missing.append(f"{clock} (bullet {number})")
        for m in NUMBER.finditer(re.sub(r"\b\d\d:\d\d\b", " ", bullet)):
            mantissa = re.sub(r"\s", "", m[1])
            decimals = len(mantissa.split(".")[1]) if "." in mantissa else 0
            exponent = int(m[2] or m[3] or 0) - (2 if m[4] else 0)
            x, unit = float(mantissa) * 10.0 ** exponent, 10.0 ** (exponent - decimals)
            hit = [i for i in np.flatnonzero(np.abs(values - x) <= 0.5 * unit * (1 + 1e-9))
                   if not m[4] or re.search(r"reduction|TOLERANCES|level", known[i][1])]
            total += 1
            if not hit:
                missing.append(f"{m[0].strip()} (bullet {number})")
    report.count("numbers of the Record found among my values or checked tables", total,
                 len(missing))
    if missing:
        report.say("    not found: " + ", ".join(missing))
    flat = " ".join(text.split())
    for name, pattern, mine in said:
        found = re.search(pattern, flat)
        printed = [WORDS.get(x, re.sub(r"\s", "", x)) for x in found.groups()] if found else []
        if found and 0 < len(printed) < len(mine):      # one value said "at each" of several
            printed += printed[-1:] * (len(mine) - len(printed))
        report.equal(f"Record, {name}", *as_printed(mine, printed) if found else ([], [None]))
    named = [(int(k), float(v)) for k, v in re.findall(r"(\d+) at (0\.\d{3})", text)]
    report.equal("exceptions at 1 % are exactly the pairs where K falls as |phi| grows",
                 sorted(x for pair in facts["inversions"][0.01] for x in pair), sorted(named))
    report.equal("G1 to G3 PASS, as written", ["PASS"] * len(gates),
                 ["PASS" if v else "FAIL" for v in gates.values()] if "G1 to G3 PASS" in text
                 else ["not written"] * len(gates))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="results/E7.1/<run>")
    run = Path(parser.parse_args().run).resolve()
    os.chdir(ROOT)
    run = Path(os.path.relpath(run))
    target = run / "independent_check.txt"
    target.unlink(missing_ok=True)
    stored = json.loads((run / "config.json").read_text())

    report = Report()
    report.say(f"E7.1 independent check of {run.name}")
    config = check_plan(report, stored, run)
    known = [(float(x), f"plan {k}") for k, v in P.items() if k != "SMOKE"
             for x in re.findall(r"\d+(?:\.\d+)?", str(v))]
    rows, mrows = convergence(), masses()
    gates, facts = check_convergence(report, rows, mrows, run, known)
    three, share = check_three(report, run, known)
    gates.update(three)
    many, simulated = check_many(report, config, run, known)
    gates.update(many)
    check_log(report, run, facts)
    check_gates(report, gates, stored, run)
    check_record(report, run, gates, known, facts, sentences(rows, mrows, share, facts, simulated))
    report.say(f"R3 independent check: {'PASS' if report.passed else 'FAIL'}")
    target.write_text("\n".join(report.lines) + "\n")
    sys.exit(0 if report.passed else 1)


if __name__ == "__main__":
    main()
