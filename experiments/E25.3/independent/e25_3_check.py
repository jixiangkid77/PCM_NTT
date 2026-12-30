#!/usr/bin/env python3
"""Independent check of E25.3 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E25.3, with those of E25 for the devices and their inputs, of E25.1
for the events, the pairs and the counts with the noise kept, and of E31.2 for what the Record says of it.
From src/pcm_ntt I import the fits of the devices and the bootstrap over the instances (deterministic). From
E25 I call `calibration`, the means of the population, and `deviations`, only to compare my cells with it.
The arrays, the fit of the lines, the noise, the laws, the exact intervals and all counts are mine. Run it
from the top of the repository:

    python3 -B experiments/E25.3/independent/e25_3_check.py --run results/E25.3/<run>

It writes <run>/independent_check.txt: one line per item, PASS or FAIL with the numbers, and the total.
`--selftest DIR` plants errors in copies under DIR and shows that the items catch them; it writes nothing
into the run. `--cache DIR` keeps my simulations and laws for a second start.

What I check:
 A. the run: the plan in the configuration against the protocol, the hashes of the code, the log and its
    tables against the csv files;
 B. the cells: programming error, drift exponent and noise from the seeds of E25 with my own code; with the
    noise put back they are those of E25 for both calibrations, and so is the generator before the inputs;
 C. the events: for given cells and inputs every conversion is wrong with a chance that I can write down, so
    the expected number of events of an instance and its spread have no free quantity. The number in the
    records has to scatter around it by this spread. This tests the variance of the noise, the fit of the
    lines without noise and the inputs, whatever the order in which the run draws its noise;
 D. my own noise on the same cells and inputs: transforms, zero sums and pairs by the number of events
    against the records of the same instances;
 E. the laws: independent decisions by counting the ways to K events and their total of levels for every
    exponent, joined over the residues, without a character; the law with common bits from the product over
    the lines on a circle of values of z, from which the coefficients of z^K are read, without a series.
    All patterns of the inputs on 4, 8 and 16 rows, 16 384 of my own on 32;
 F. the records: counts that must agree with each other, and the counts with the noise kept from E25.1;
 G. every column of every table from the records;
 H. the gates G1 and G2, and R0;
 I. the text: the numbers on the conductances clipped at 0 and on the short run, the tables of the Record cell
    by cell, every sentence with a number rebuilt from my values, and no number may be left over.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import pickle
import re
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "experiments" / "E25")]

from pcm_ntt.devices import MODELS  # noqa: E402
from pcm_ntt.stats import ratio_bootstrap  # noqa: E402

EXP = "E25.3"
PROTOCOL = "experiments/E25.3/E25_3_protocol.md"
E25_1_RUN, E31_2_RUN = "20261229_2134", "20261230_0029"
Q, N, OMEGA, BITS = 7681, 256, 5685, 13
DEVICES, ROWS, CALIBRATIONS = ["hermes1", "hermes2", "pcmlike"], [4, 8, 16, 32], ["population", "per line"]
TIMES = {"0": 0.0, "1 h": 3600.0, "1 day": 86400.0, "30 days": 2592000.0, "1 year": 31536000.0}
SEED, INSTANCES, INPUTS, BLOCK, KM, LAW_TO = 2500, 128, 2048, 512, 16, 50
CASES = [(d, n, c) for n in ROWS for d in DEVICES for c in range(2)]
CLASSES = [(2, 2), (3, 3), (4, 8), (9, 16), (2, 16), (17, None), (2, None)]
PAIRS = ["one line", "one digit", "other"]
LAWS = ["uniform", "decisions", "digit"]
TABLES = ["cases", "by_count", "pairs"]
SIMULATED = {4: 64, 8: 32, 16: 12, 32: 6}                           # instances of every case with my own noise
MY_SEED, MY_PATTERNS = 25301, 16384
# share of ones in every digit of an input: one half for the digits 0 to 8 and 0.467 for the four highest, each group at its mean
ONES = np.array([np.mean(np.arange(Q) >> d & 1) for d in range(BITS)])
ONES[:9], ONES[9:] = ONES[:9].mean(), ONES[9:].mean()


# ---------------------------------------------------------------- report
class Report:
    def __init__(self, quiet=False):
        self.lines, self.passed, self.failed, self.quiet = [], 0, [], quiet

    def say(self, text):
        self.lines.append(text)
        if not self.quiet:
            print(text, flush=True)

    def item(self, name, ok, numbers=""):
        ok = bool(ok)
        self.passed += ok
        if not ok:
            self.failed.append(name)
        self.say(f"{'PASS' if ok else 'FAIL'}  {name}" + (f": {numbers}" if numbers else ""))
        return ok

    def equal(self, name, pairs):
        """pairs of (label, mine, theirs); every pair has to be equal."""
        bad = [f"{k}: mine {a}, theirs {b}" for k, a, b in pairs if a != b]
        return self.item(name, pairs and not bad, f"{len(pairs)} values, {len(bad)} differ"
                         + ("; " + "; ".join(bad[:6]) if bad else ""))

    def total(self):
        self.say(f"TOTAL  {self.passed} PASS, {len(self.failed)} FAIL")


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cell_equals(text, value, slack=1e-6):
    """The printed cell is my value rounded to the digits it shows."""
    if value is None:
        return text == ""
    if isinstance(value, str):
        return text == value
    if not re.fullmatch(r"-?\d+(\.\d+)?([eE][+-]?\d+)?", text):
        return False
    if isinstance(value, (int, np.integer)) and re.fullmatch(r"-?\d+", text):
        return int(text) == int(value)
    mantissa, _, power = text.lower().partition("e")
    unit = 10.0 ** (int(power or 0) - len(mantissa.partition(".")[2]))
    return abs(float(text) - float(value)) <= 0.5 * unit * (1 + 1e-6) + slack * abs(float(value))


def compare_table(rep, name, mine, theirs, keys):
    """Every column of a table; one item for the counts, rates and laws and one for the intervals."""
    if len(mine) != len(theirs):
        return rep.item(f"{name}: rows", False, f"mine {len(mine)}, theirs {len(theirs)}")
    columns = list(theirs[0])
    known = [c for c in columns if c in mine[0]]
    interval = re.compile(r"(^|_)(lo|hi)(_|$)")
    for title, cols in (("counts, rates and laws", [c for c in known if not interval.search(c)]),
                        ("intervals", [c for c in known if interval.search(c)])):
        if not cols:
            continue
        bad = []
        for a, b in zip(mine, theirs):
            for c in cols:
                if not cell_equals(b[c], a[c]):
                    shown = f"{a[c]:.6g}" if isinstance(a[c], float) else a[c]
                    bad.append(f"{'/'.join(str(b[k]) for k in keys)} {c}: mine {shown}, theirs {b[c] or 'blank'}")
        rep.item(f"{name}: {title}", not bad,
                 f"{len(mine)} rows, {len(cols)} columns ({', '.join(cols)}), {len(mine) * len(cols)} cells, "
                 f"{len(bad)} differ" + ("; " + "; ".join(bad[:8]) if bad else ""))
    missing = [c for c in columns if c not in known]
    rep.item(f"{name}: every column is recounted", not missing,
             f"{len(columns)} columns" + (f", not covered: {missing}" if missing else ""))


# ---------------------------------------------------------------- intervals
_log_factorial = np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, 9_000_001)))])


def binomial_sum(j, n, p):
    L = _log_factorial
    logs = L[n] - L[j] - L[n - j] + j * math.log(p) + (n - j) * math.log1p(-p)
    top = logs.max()
    return min(1.0, math.exp(top) * float(np.exp(logs - top).sum()))


def exact_interval(k, n):
    """Clopper-Pearson, 2.5 % in each tail; for a count of 0 the one-sided 95 % upper limit."""
    k, n = int(k), int(n)
    if k == 0:
        return 0.0, 1 - 0.05 ** (1 / n)
    reach = int(60 * math.sqrt(k + 1)) + 50
    under, over = np.arange(max(0, k - reach), k + 1), np.arange(k, min(n, k + reach) + 1)

    def root(rises, a, b):
        for _ in range(100):
            c = (a + b) / 2
            a, b = (a, c) if rises(c) else (c, b)
        return (a + b) / 2
    lo = root(lambda p: binomial_sum(over, n, p) > 0.025, k / n * 1e-6, k / n)
    hi = root(lambda p: binomial_sum(under, n, p) < 0.025, k / n, min(1 - 1e-12, (k + 10 * math.sqrt(k) + 30) / n))
    return lo, hi


# ---------------------------------------------------------------- B. cells
STEP = 512                                                         # nodes of the normal distribution per unit
_at = np.arange(-9 * STEP, 9 * STEP + 1) / STEP
_below = np.array([0.5 * math.erfc(-v / math.sqrt(2)) for v in _at])
_density = np.exp(-_at ** 2 / 2) / math.sqrt(2 * math.pi)


def normal_below(x):
    """P(a normal number < x): the value at the next node and four terms of the Taylor series."""
    x = np.clip(x, -9, 9)
    i = np.rint((x + 9) * STEP).astype(np.int64)
    g, f = _at[i], _density[i]
    h = x - g
    return _below[i] + f * h * (1 - g * h / 2 + (g * g - 1) * h ** 2 / 6 - (g ** 3 - 3 * g) * h ** 3 / 24)


def bits_of_matrix(rows):
    """The matrix of the transform of this size, its 13 bits one slice under the other: lines by inputs."""
    F = np.array([[pow(OMEGA, N // rows * a * b, Q) for b in range(rows)] for a in range(rows)])
    return np.concatenate([F >> s & 1 for s in range(BITS)]).astype(float)


def fitted(w, G, lowest, highest, how):
    """Offset and gain of every line: from the means of the population, or by least squares on its cells. A line
    with one level only takes the quantity that its cells do not give from the population."""
    a, b = np.full((len(w), 1), lowest), np.full((len(w), 1), highest - lowest)
    if how == 1:
        u, g = w.mean(axis=1, keepdims=True), G.mean(axis=1, keepdims=True)
        square, both = ((w - u) ** 2).sum(axis=1, keepdims=True), ((w - u) * (G - g)).sum(axis=1, keepdims=True)
        for i in range(len(w)):
            if square[i] > 0:
                b[i] = both[i] / square[i]
                a[i] = g[i] - b[i] * u[i]
            elif u[i] > 0:
                b[i] = (g[i] - lowest) / u[i]
            else:
                a[i] = g[i]
    return a, b


class Cells:
    """One instance: for every time the deviations in levels without read noise, the variances of the noise, and
    the deviations with the noise of E25; and the generator as it stands before the inputs."""

    def __init__(self, device, rows, how, k, levels):
        m, self.w = MODELS[device], bits_of_matrix(rows)
        self.rng = np.random.default_rng([SEED, DEVICES.index(device), 1, rows, 1, k])
        draws = np.array([[self.rng.standard_normal((rows, rows)) for _ in range(3)] for _ in range(BITS)])
        xi, zeta, eta = (draws[:, i].reshape(-1, rows) for i in range(3))
        programmed = np.maximum(self.w + m.sigma_prog(self.w) * xi, 0)
        mean, spread = m.nu_params(self.w)
        self.D, self.V, self.kept, self.G, self.sigma, self.gain = [], [], [], [], [], []
        for t, (lowest, highest) in zip(TIMES.values(), levels):
            age = (t + m.t0_s) / m.t0_s
            G = programmed * age ** -np.abs(mean + spread * zeta)
            sigma = G * m.q_read(programmed) * math.sqrt(math.log((t + m.t0_s + m.t_read_s) / (2 * m.t_read_s)))
            a, b = fitted(self.w, G, lowest, highest, how)
            noisy = np.maximum(G + sigma * eta, 0)
            c, d = fitted(self.w, noisy, lowest, highest, how)
            self.D.append((G - a) / b - self.w)
            self.V.append((sigma / b) ** 2)
            self.kept.append((noisy - c) / d - self.w)
            self.G.append(G), self.sigma.append(sigma), self.gain.append(b)

    def inputs(self):
        """The inputs of one time, in the blocks of E25; the times follow each other."""
        rows = self.w.shape[1]
        return np.concatenate([self.rng.integers(0, Q, (rows, BLOCK)) for _ in range(INPUTS // BLOCK)], axis=1)


def can_be_wrong(D, V):
    """The lines that some pattern brings within eight standard deviations of half a level; the others are never wrong."""
    far = np.maximum(np.maximum(D, 0).sum(axis=1), np.maximum(-D, 0).sum(axis=1))
    return np.flatnonzero(far + 8 * np.sqrt(V.sum(axis=1)) > 0.5)


def wrong(D, V, bits):
    """P(a line is wrong) for given input bits."""
    mean, sd = D @ bits, np.sqrt(V @ bits)
    sd = np.where(sd > 0, sd, 1e-12)
    return normal_below((mean - 0.5) / sd) + normal_below((-mean - 0.5) / sd)


def chances(D, V, bits):
    """P(a line is wrong by l levels) for given input bits (inputs by patterns), l = -2, -1, 1, 2; the last level
    of each sign takes all beyond it."""
    mean, sd = D @ bits, np.sqrt(V @ bits)
    sd = np.where(sd > 0, sd, 1e-12)
    above = [normal_below((mean - c) / sd) for c in (0.5, 1.5)]
    below = [normal_below((-mean - c) / sd) for c in (0.5, 1.5)]
    return {-2: below[1], -1: below[0] - below[1], 1: above[0] - above[1], 2: above[1]}


# ---------------------------------------------------------------- D. transforms with my own noise
def simulated(cells, times, rng):
    """Counts of one instance at the times with laws: transforms, zero sums and right outputs by number of events, and
    the pairs at two events with those that cancel."""
    rows = cells.w.shape[1]
    lines = len(cells.w)
    out = {j: dict(**{k: np.zeros(KM + 2) for k in ("n", "zeros", "right")}, pairs=np.zeros(3), cancel=np.zeros(3)) for j in times}
    slices, output = np.divmod(np.arange(lines), rows)
    for j in range(len(TIMES)):
        x = cells.inputs()
        if j not in times:
            continue
        D, V = cells.D[j], cells.V[j]
        use = can_be_wrong(D, V)
        D32, V32 = D[use].astype(np.float32), V[use].astype(np.float32)
        found = []
        for d in range(BITS):
            b = (x >> d & 1).astype(np.float32)
            R = D32 @ b + np.sqrt(V32 @ b) * rng.standard_normal((len(use), INPUTS), dtype=np.float32)
            at, t = np.nonzero(np.abs(R) > 0.5)
            found.append(np.stack([t, use[at], np.full(len(t), d), np.rint(R[at, t]).astype(np.int64)]))
        t, line, d, level = np.concatenate(found, axis=1)
        value = level * np.array([pow(2, e, Q) for e in range(2 * BITS)])[slices[line] + d]
        K, e = np.bincount(t, minlength=INPUTS), np.zeros((rows, INPUTS), dtype=np.int64)
        np.add.at(e, (output[line], t), value)
        e %= Q
        r, at = out[j], np.minimum(K, KM + 1)
        r["n"] += np.bincount(at, minlength=KM + 2)
        r["zeros"] += np.bincount(at[e.sum(axis=0) % Q == 0], minlength=KM + 2)
        r["right"] += np.bincount(at[~e.any(axis=0)], minlength=KM + 2)
        two = np.flatnonzero(K[t] == 2)
        first, second = two[np.argsort(t[two], kind="stable")].reshape(-1, 2).T
        kind = np.where(line[first] == line[second], 0, np.where(d[first] == d[second], 1, 2))
        r["pairs"] += np.bincount(kind, minlength=3)
        r["cancel"] += np.bincount(kind[(value[first] + value[second]) % Q == 0], minlength=3)
    return out


# ---------------------------------------------------------------- E. laws
def chances_by_digit(D, V, rng):
    """P(a line is wrong by l levels) over the inputs and the noise, for the digits with a one in half of the inputs
    and for the four highest: {level: lines by digits}, and the chances for every pattern where all are taken."""
    rows, out, use = D.shape[1], {l: np.zeros((len(D), BITS)) for l in (-2, -1, 1, 2)}, can_be_wrong(D, V)
    low = [d for d in range(BITS) if abs(ONES[d] - 0.5) < 0.01]
    groups = [low, [d for d in range(BITS) if d not in low]]
    if rows <= 16:
        b = (np.arange(1 << rows)[None] >> np.arange(rows)[:, None] & 1).astype(float)
        every, ones = chances(D[use], V[use], b), b.sum(axis=0)
        for digits in groups:
            p = ONES[digits].mean()
            weight = p ** ones * (1 - p) ** (rows - ones)
            for l in out:
                out[l][np.ix_(use, digits)] = (every[l] @ weight)[:, None]
        return out, every, use
    for digits in groups:
        b = (rng.random((rows, MY_PATTERNS)) < ONES[digits].mean()).astype(float)
        for l, p in chances(D[use], V[use], b).items():
            out[l][np.ix_(use, digits)] = p.mean(axis=1)[:, None]
    return out, None, use


def law_of_decisions(chance, rows):
    """P(sum = 0 | K), K = 0 to 16, every decision (line and digit) wrong independently of the others, by one level or
    two, up or down but not both. For every exponent e = slice + digit I count the ways to k events with a total of n
    levels; the exponents are joined over the residues by shifts of n 2^e."""
    top = 2 * KM
    use = {l: np.where(p >= 1e-9, p, 0) for l, p in chance.items()}
    right = 1 - sum(use.values())
    size, exponents = BITS * rows, 2 * BITS - 1
    odds = {l: np.zeros((size, exponents)) for l in use}
    for s in range(BITS):
        for d in range(BITS):
            at = slice(s * rows, (s + 1) * rows)
            for l in use:
                odds[l][at, s + d] = use[l][at, d] / right[at, d]
    ways = np.zeros((exponents, KM + 1, 2 * top + 1))
    ways[:, 0, top] = 1
    for i in range(size):
        new = ways.copy()
        for l in odds:
            o = odds[l][i]
            if o.any():
                moved = np.zeros_like(ways)
                moved[:, 1:, max(l, 0):2 * top + 1 + min(l, 0)] = ways[:, :-1, max(-l, 0):2 * top + 1 - max(l, 0)]
                new += o[:, None, None] * moved
        ways = new
    J = np.zeros((KM + 1, Q))
    J[0, 0] = 1
    for e in range(exponents):
        new = np.zeros_like(J)
        for k, n in np.argwhere(ways[e] > 0):
            new[k:] += ways[e, k, n] * np.roll(J[:KM + 1 - k], (int(n) - top) * pow(2, e, Q) % Q, axis=1)
        J = new
    every = J.sum(axis=1)
    return np.divide(J[:, 0], every, out=np.zeros(KM + 1), where=every > 0)


def law_with_common_bits(every, lines, rows, mean, points=48):
    """P(sum = 0 | K) when the lines of a digit see the same bits: prod_d sum_b P_d(b) prod_lines (1 - p + z sum_l p_l
    e(u v / q)) at `points` values of z on a circle; the coefficient of z^K is the mean of the product times z^-K.
    The radius goes with the mean number of events, so that the coefficients up to K = 16 stand well above the rounding."""
    radius = min(max(0.6, 3 / mean), 100)
    z, u = radius * np.exp(2j * np.pi * np.arange(points) / points), np.arange(Q)
    patterns = 1 << rows
    F = np.ones((patterns, points, Q), dtype=complex)
    for i, line in enumerate(lines):
        weight = pow(2, int(line) // rows, Q)
        for b in range(patterns):
            p = {l: v[i, b] for l, v in every.items() if v[i, b] >= 1e-9}
            if p:
                turn = sum(v * np.exp(2j * np.pi * (u * (l * weight % Q) % Q) / Q) for l, v in p.items())
                F[b] *= 1 - sum(p.values()) + z[:, None] * turn[None]
    ones = np.array([bin(b).count("1") for b in range(patterns)])
    total = np.ones((points, Q), dtype=complex)
    for d in range(BITS):
        weight = ONES[d] ** ones * (1 - ONES[d]) ** (rows - ones)
        total *= np.tensordot(weight, F, axes=1)[:, u * pow(2, d, Q) % Q]
    powers = z[None] ** -np.arange(KM + 1)[:, None] / points
    zero, every_k = (powers @ total.mean(axis=1)).real, (powers @ total[:, 0]).real
    return zero, every_k


def closed_form():
    """P(K draws from the 50 equally likely values sum to 0), by adding one draw after the other."""
    values = np.unique([s * pow(2, e, Q) % Q for e in range(2 * BITS - 1) for s in (1, -1)])
    law, out = np.zeros(Q), []
    law[0] = 1
    for _ in range(KM + 1):
        out.append(float(law[0]))
        law = sum(np.roll(law, v) for v in values) / len(values)
    return np.array(out), len(values)


# ---------------------------------------------------------------- the records and my long computations
def load_records(run):
    with np.load(run / "records" / "cases.npz") as z:
        new = {(d, n, c): {k.split("__")[1]: z[k] for k in z.files if k.startswith(f"{d}_{n}_{c}__")} for d, n, c in CASES}
    with np.load(ROOT / "results" / "E25.1" / E25_1_RUN / "records" / "cases.npz") as z:
        kept = {(d, n, c): {k: z[f"B_{d}_{n}_{c}__{k}"] for k in ("n", "zeros", "right", "K", "K2", "with_law", "pairs_at_two",
                                                                  "pairs_that_cancel", "by_decisions")} for d, n, c in CASES}
    return new, kept


def instances_of(case):
    """The instances of a case with my own noise, spread over the 128; the first two also for the laws."""
    m, shift = SIMULATED[case[1]], CASES.index(case)
    return [(shift + 7 + i * INSTANCES // m) % INSTANCES for i in range(m)]


def one_case(case, use, n, levels):
    """Sections B to E for one case; use and n: instances and times with laws, and transforms by number of events, of the
    records."""
    from E25_config import CALIBRATIONS as CALLED
    from E25_measured_devices import deviations
    device, rows, how = case
    out = dict(case=case, cells=[], events=[], counts={}, laws=[])
    for i, k in enumerate(instances_of(case)):
        times = [j for j in range(len(TIMES)) if use[k, j]]
        if i < 2:
            c, w = Cells(device, rows, how, k, levels), bits_of_matrix(rows).astype(np.int64)
            other = np.random.default_rng([SEED, DEVICES.index(device), 1, rows, 1, k])
            model = SimpleNamespace(slices=[w[s * rows:(s + 1) * rows] for s in range(BITS)])
            D = deviations(model, device, 1, levels, other, CALLED[how], np.random.default_rng(1))
            out["cells"].append((max(float(np.abs(np.concatenate(a) - b).max()) for a, b in zip(D, c.kept)),
                                 other.bit_generator.state == c.rng.bit_generator.state))
            for j in range(len(TIMES)):
                x, mean, var, some = c.inputs(), 0.0, 0.0, can_be_wrong(c.D[j], c.V[j])
                for d in range(BITS):
                    p = wrong(c.D[j][some], c.V[j][some], (x >> d & 1).astype(float))
                    mean, var = mean + float(p.sum()), var + float((p * (1 - p)).sum())
                out["events"].append((k, j, mean, var))
            for j in times:
                if n[k, j, 2:KM + 1].sum() == 0 or (rows > 8 and i > 0):
                    continue
                chance, every, lines = chances_by_digit(c.D[j], c.V[j], np.random.default_rng([MY_SEED, 1, CASES.index(case), k, j]))
                odds = sum(chance.values())
                odds = odds / (1 - odds)
                inside, everywhere = (odds.sum(axis=1) ** 2 - (odds ** 2).sum(axis=1)).sum(), odds.sum() ** 2 - (odds ** 2).sum()
                law = dict(k=k, j=j, decisions=law_of_decisions(chance, rows), in_one_line=float(inside / everywhere))
                if rows == 4:
                    law["zero"], law["every"] = law_with_common_bits(every, lines, rows, float(sum(chance.values()).sum()))
                out["laws"].append(law)
        rng = np.random.default_rng([MY_SEED, 0, CASES.index(case), k])
        for j, r in simulated(Cells(device, rows, how, k, levels), times, rng).items():
            out["counts"][k, j] = r
    return out


def clipped_cells(levels):
    """What a clip of the conductance at 0 would do to the lowest level of `pcmlike`, over all its cells in the run, by
    time: share of cells that are 0 after programming; for the others the share of the draws below 0, the mean
    and the largest shift of a cell and its mean noise, in levels of the population calibration."""
    parts = [[] for _ in TIMES]
    for rows in ROWS:
        for k in range(INSTANCES):
            c = Cells("pcmlike", rows, 0, k, levels)
            for j in range(len(TIMES)):
                low = c.w == 0
                parts[j].append(np.stack([c.G[j][low], c.sigma[j][low]]) / c.gain[j][0, 0])
    out = []
    for v in parts:
        G, s = np.concatenate(v, axis=1)
        on = s > 0
        r = G[on] / s[on]
        shift = s[on] * (np.exp(-r * r / 2) / math.sqrt(2 * math.pi) - r * normal_below(-r))
        out.append(dict(at_zero=float(1 - on.mean()), below=float(normal_below(-r).mean()), shift=float(shift.mean()),
                        largest=float(shift.max()), noise=float(s[on].mean()), median=float(np.median(r)),
                        all_shift=float(shift.sum() / len(on)), all_noise=float(s.mean())))
    return out


def heavy(new, cache):
    """My simulations and laws; with --cache they are read back on a second start."""
    def once(name, work):
        path = Path(cache) / f"{name}.pkl" if cache else None
        if path and path.exists():
            return pickle.loads(path.read_bytes())
        value = work()
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pickle.dumps(value))
        return value

    def means():
        from E25_measured_devices import calibration
        return {d: [(float(a), float(b)) for a, b in calibration(d, 1)] for d in DEVICES}
    levels = once("levels", means)
    h = dict(cases=[once("case_" + "_".join(map(str, c)), lambda: one_case(c, new[c]["with_law"] == 1, new[c]["n"], levels[c[0]]))
                   for c in CASES])
    h["clip"], h["closed"] = once("clip", lambda: clipped_cells(levels["pcmlike"])), once("closed", closed_form)
    return h


# ---------------------------------------------------------------- A. the run
def section_run(rep, run, log_path):
    rep.say("A. the run and its files")
    cfg = json.loads((run / "config.json").read_text())
    rep.equal("config.json: SHA-256 of the code against the repository", [(f, sha256(ROOT / f), h) for f, h in cfg["files"].items()])
    c = cfg["config"]
    rep.equal("config.json: the plan of the protocol", [
        ("devices", DEVICES, c["MODELS"]), ("rows", ROWS, c["ROWS"]),
        ("calibrations", [f"two-point, {v}" for v in CALIBRATIONS], c["CALIBRATIONS"]),
        ("instances", INSTANCES, c["INSTANCES"]), ("inputs", INPUTS, c["BATCH"]), ("cell bits", 1, c["CELL_BITS"]),
        ("digit bits", 1, c["DAC_BITS"]),
        ("q", Q, c["Q"]), ("laws up to", KM, c["K_MAX"]), ("laws to a mean of", LAW_TO, c["LAW_TO"]),
        ("tolerance of G2", 0.1, c["G2_TOLERANCE"]),
        ("rows with the law with common bits", 4, c["DIGIT_LAW_TO"]), ("drawn patterns", {"16": 16384, "32": 4096}, c["PATTERNS"]),
        ("classes of K", [list(v) for v in CLASSES], c["CLASSES"])])
    lines = [re.sub(r"^\[[^\]]*\] ?", "", v) for v in log_path.read_text().splitlines()]
    rep.item("log: names the run and ends with 'done'", lines[0].startswith(f"{EXP} run {run.name}") and lines[-1] == "done",
             f"'{lines[0]}', '{lines[-1]}'")
    bad, rows = [], 0
    for name in TABLES:
        at, table = lines.index(name) + 1, read_csv(run / f"{name}.csv")
        for r in [dict(zip(table[0], table[0]))] + table:
            rows += 1
            if lines[at].split() != " ".join(r.values()).split():
                bad.append(f"{name} row {at - lines.index(name) - 1}")
            at += 1
    rep.item("log: its tables equal the csv files", not bad,
             f"{rows} lines, {len(bad)} differ" + ("; " + "; ".join(bad[:6]) if bad else ""))
    r0 = [v for v in lines if v.startswith("R0 ")]
    rep.item("log: R0, and the counts with the noise kept are those of E25.1", len(r0) == 1 and r0[0].endswith(": equal")
             and any(v.endswith(f"E25.1 run {E25_1_RUN}") for v in lines), "; ".join(r0))


# ---------------------------------------------------------------- B to E. rebuilt instances
def section_rebuilt(rep, h, new):
    rep.say("B. the cells")
    cells = [v for r in h["cases"] for v in r["cells"]]
    rep.item("with the noise put back my cells are those of E25, both calibrations, and the generator stands where E25 draws the inputs",
             max(v[0] for v in cells) < 1e-12 and all(v[1] for v in cells), f"{len(cells)} instances at {len(TIMES)} times, largest "
             f"difference {max(v[0] for v in cells):.0e} of a level")

    rep.say("C. the number of events against its expectation for these cells and inputs")
    for how, name in enumerate(CALIBRATIONS):
        z, total, expected = [], 0, 0.0
        for r in h["cases"]:
            if r["case"][2] == how:
                for k, j, mean, var in r["events"]:
                    total, expected = total + new[r["case"]]["K"][k, j], expected + mean
                    if var > 5:
                        z.append((new[r["case"]]["K"][k, j] - mean) / math.sqrt(var))
        z = np.array(z)
        rep.item(f"calibration {name}: the events of the records scatter around my expectation as they should",
                 abs(z.mean()) < 4 / math.sqrt(len(z)) and abs((z ** 2).mean() - 1) < 4 * math.sqrt(2 / len(z)) and np.abs(z).max() < 4.5,
                 f"{int(total)} events, expected {expected:.0f}; {len(z)} instances and times with a variance above 5: mean of the "
                 f"deviations {z.mean():.2f}, mean square {(z ** 2).mean():.2f}, largest {np.abs(z).max():.1f} standard deviations")

    rep.say("D. my own noise on the same cells and inputs, against the records of the same instances")
    for rows in ROWS:
        mine, theirs, number = (dict(n=0, zeros=0, right=0, pairs=0, cancel=0) for _ in range(2)), None, 0
        mine, theirs = mine
        for r in h["cases"]:
            if r["case"][1] == rows:
                for (k, j), v in r["counts"].items():
                    number += 1
                    for a, b in (("n", "n"), ("zeros", "zeros"), ("right", "right"), ("pairs", "pairs_at_two"),
                                 ("cancel", "pairs_that_cancel")):
                        mine[a], theirs[a] = mine[a] + v[a], theirs[a] + new[r["case"]][b][k, j]
        pairs = [(f"transforms with {label(a, b)}", mine["n"][cut(a, b)].sum(), theirs["n"][cut(a, b)].sum()) for a,
                 b in [(1, 1)] + CLASSES[:4] + CLASSES[5:6]]
        pairs += [(f"zero sums at {label(a, b)}", mine["zeros"][cut(a, b)].sum(), theirs["zeros"][cut(a, b)].sum()) for a,
                  b in CLASSES[:4] + CLASSES[5:6]]
        pairs += [(f"pairs in {p}", mine["pairs"][i], theirs["pairs"][i]) for i, p in enumerate(PAIRS)]
        pairs += [(f"zero sums from {p}", mine["cancel"][i], theirs["cancel"][i]) for i, p in enumerate(PAIRS)]
        pairs += [("right outputs with events", mine["right"][1:].sum(), theirs["right"][1:].sum())]
        z = {k: (a - b) / math.sqrt(a + b) for k, a, b in pairs if a + b > 0}
        worst = max(z, key=lambda k: abs(z[k]))
        shares = [Q * v["zeros"][2] / v["n"][2] for v in (mine, theirs)]
        rep.item(f"{rows} rows: my counts agree with those of the records within the spread of two counts", abs(z[worst]) < 4,
                 f"{number} instances and times, {len(z)} counts, largest deviation {abs(z[worst]):.1f} standard deviations ({worst}); "
                 f"at two events {mine['zeros'][2]:.0f} zero sums in {mine['n'][2]:.0f} transforms, {shares[0]:.1f}/q, against "
                 f"{theirs['zeros'][2]:.0f} in {theirs['n'][2]:.0f}, {shares[1]:.1f}/q; pairs in one line {mine['pairs'][0]:.0f} against "
                 f"{theirs['pairs'][0]:.0f}")

    rep.say("E. the laws")
    law, values = h["closed"]
    largest = max(float(np.abs(v["by_uniform"] - v["with_law"][..., None] * np.where(np.arange(KM + 2) <= KM, v["n"] * np.append(law, 0),
                                                                                     v["n"] / Q))[..., 1:].max()) for v in new.values())
    rep.item(f"closed form with {values} equal values, and 1/q beyond 16 events: `by_uniform` of every instance and time", largest < 1e-6,
             f"largest difference {largest:.0e} zero sums; {Q * law[2]:.1f}/q at two events")
    for name, rows_of, limit in (("independent decisions", [4, 8], 1e-5), ("common bits", [4], 1e-4), ("independent decisions", [16], None),
                                 ("independent decisions", [32], None)):
        key, ratio, a, b, number = "by_digit" if name == "common bits" else "by_decisions", [0.0], 0.0, 0.0, 0
        for r in h["cases"]:
            if r["case"][1] not in rows_of:
                continue
            for v in r["laws"]:
                rec, number = new[r["case"]], number + 1
                P = v["zero"] / v["every"] if name == "common bits" else v["decisions"]
                n, theirs = rec["n"][v["k"], v["j"], 2:KM + 1], rec[key][v["k"], v["j"], 2:KM + 1]
                mine = n * P[2:KM + 1]
                a, b = a + mine[:7].sum(), b + theirs[:7].sum()
                some = mine > 1e-6
                if some.any():
                    ratio.append(float(np.abs(theirs[some] / mine[some] - 1).max()))
        title = f"law of {name}, {' and '.join(map(str, rows_of))} rows"
        if limit:
            rep.item(f"{title}: equal to mine at every number of events, but for the levels cut at 1e-9", max(ratio) < limit
                     and number > 10,
                     f"{number} instances and times, {a:.1f} zero sums at 2 to 8 events, largest relative difference {max(ratio):.0e}")
        else:
            rep.item(f"{title}: the drawn patterns of the run agree with mine to 1 % in the sum", abs(b / a - 1) < 0.01 and number > 2,
                     f"{number} instances and times, {b:.2f} zero sums at 2 to 8 events against {a:.2f}, a ratio of {b / a:.4f}; largest "
                     f"relative difference at one number of events {max(ratio):.3f}")
    seen, expected, all_pairs = 0.0, 0.0, 0.0
    for r in h["cases"]:
        for v in r["laws"] if r["case"][1] <= 8 else []:
            rec = new[r["case"]]
            seen, expected = seen + rec["pairs_at_two"][v["k"], v["j"], 0], expected + rec["n"][v["k"], v["j"], 2] * v["in_one_line"]
            all_pairs += rec["n"][v["k"], v["j"], 2]
    rep.item("4 and 8 rows: the pairs in one line are those of independent decisions with the chances of the cells, so they come from what "
             "does not change between the conversions", abs(seen / expected - 1) < 0.1,
             f"{seen:.0f} of {all_pairs:.0f} pairs, {expected:.0f} expected")


# ---------------------------------------------------------------- F. records
def label(a, b):
    return f"{a} and more" if b is None else str(a) if a == b else f"{a}-{b}"


def cut(a, b):
    return slice(a, KM + 2) if b is None else slice(a, b + 1)


def section_records(rep, new):
    rep.say("F. the records")
    bad, k = [], np.arange(KM + 1)
    for case, v in new.items():
        mean = v["K"] / INPUTS
        least = (v["n"][..., :KM + 1] * k).sum(axis=2) + (KM + 1) * v["n"][..., KM + 1]
        tests = {
            "transforms": (v["n"].sum(axis=2) == INPUTS).all(), "zero sums within the transforms": (v["zeros"] <= v["n"]).all(),
            "without an event": (v["zeros"][..., 0] == v["n"][..., 0]).all() and (v["right"][..., 0] == v["n"][..., 0]).all(),
            "right outputs are zero sums": (v["right"] <= v["zeros"]).all(), "wrong": (v["wrong"] == INPUTS - v["right"].sum(axis=2)).all(),
            "misses": (v["misses"] == (v["zeros"] - v["right"]).sum(axis=2)).all(),
            "events": (np.where(v["n"][..., KM + 1] == 0, v["K"] == least, v["K"] >= least)).all(),
            "with a law": np.array_equal(v["with_law"] == 1, (mean > 0) & (mean <= LAW_TO)),
            "pairs": (v["pairs_at_two"].sum(axis=2) == v["n"][..., 2])[v["with_law"] == 1].all(),
            "pairs that cancel": (v["pairs_that_cancel"].sum(axis=2) == v["zeros"][..., 2])[v["with_law"] == 1].all(),
            "beyond 16": np.allclose((v["by_decisions"][..., KM + 1] - v["n"][..., KM + 1] / Q)[v["with_law"] == 1], 0)}
        bad += [f"{case}: {name}" for name, ok in tests.items() if not ok]
    rep.item("counts agree with each other: transforms, zero sums, right outputs, misses, events, pairs and the instances and times with "
             "laws",
             not bad, "; ".join(bad[:6]) or f"{len(new)} cases, {len(tests)} relations")


# ---------------------------------------------------------------- G. tables from the records
def together(data, key, keep):
    """Sums over the times with laws by instance; both calibrations of an instance, which has the same cells, together."""
    groups = {}
    for case, v in data.items():
        if keep(case):
            groups.setdefault(case[:2], []).append((v[key] * v["with_law"][..., None]).sum(axis=1))
    return np.concatenate([sum(v) for v in groups.values()])


def groups_of_cases():
    out = [("all", lambda c: True)] + [(f"{n} rows", lambda c, n=n: c[1] == n) for n in ROWS]
    return out + [(f"{n} rows, {name}", lambda c, n=n, i=i: c[1] == n and c[2] == i) for n in ROWS for i, name in enumerate(CALIBRATIONS)]


def rate(top, bottom):
    return tuple(float(v) for v in ratio_bootstrap(top, bottom))


def tables(new, kept):
    cases, by_count, pairs = [], [], []
    for case, v in new.items():
        old = kept[case]
        for j, t in enumerate(TIMES):
            row = dict(device=case[0], rows=case[1], calibration=CALIBRATIONS[case[2]], time=t)
            for name, w in (("", v), ("noise_kept_", old)):
                mean = w["K"][:, j] / INPUTS
                row[f"{name}mean_K"] = float(mean.mean())
                row[f"{name}variance_over_mean" + ("" if name else "_within")] = (
                    float((w["K2"][:, j] / INPUTS - mean ** 2).sum() / mean.sum()) if mean.any() else None)
            some, wrong, misses = v["n"][:, j, 1:].sum(), int(v["wrong"][:, j].sum()), int(v["misses"][:, j].sum())
            row.update(transforms_with_events=int(some), wrong_outputs=wrong, misses_of_s0=misses,
                       miss_times_q=Q * misses / wrong if wrong else None, instances_with_law=int(v["with_law"][:, j].sum()))
            cases.append(row)
    for name, keep in groups_of_cases():
        got = {k: together(new, k, keep) for k in ("n", "zeros", *(f"by_{v}" for v in LAWS))}
        old = {k: together(kept, k, keep) for k in ("n", "zeros", "by_decisions")}
        for a, b in CLASSES:
            at = cut(a, b)
            n, z = got["n"][:, at].sum(axis=1), got["zeros"][:, at].sum(axis=1)
            if not n.any():
                continue
            m, y = old["n"][:, at].sum(axis=1), old["zeros"][:, at].sum(axis=1)
            share, exact = [Q * v for v in rate(z, n)], [Q * v for v in exact_interval(z.sum(), n.sum())]
            was = [Q * v for v in rate(y, m)] if m.any() else [None] * 3
            row = dict(cases=name, K=label(a, b), transforms=int(n.sum()), zero_sums=int(z.sum()), share_times_q=share[0], lo=share[1],
                       hi=share[2],
                       exact_lo=exact[0], exact_hi=exact[1], noise_kept_transforms=int(m.sum()), noise_kept_share_times_q=was[0],
                       noise_kept_lo=was[1], noise_kept_hi=was[2])
            for law in LAWS:
                x = got[f"by_{law}"][:, at].sum(axis=1)
                known = law != "digit" or name.startswith("4 rows") or a > KM
                ratio = rate(z, x) if known and x.sum() >= 5 else (None,) * 3
                row.update({f"law_{law}": float(x.sum()) if known else None, f"over_{law}": ratio[0], f"{law}_lo": ratio[1],
                            f"{law}_hi": ratio[2]})
            x = old["by_decisions"][:, at].sum(axis=1)
            row["kept_over_decisions"] = rate(y, x) if x.sum() > 0 else None
            by_count.append(row)
    for n in ROWS:
        for i, name in enumerate(CALIBRATIONS):
            two, off, old = (together(d, k, lambda c: c[1:] == (n, i)).sum(axis=0) for d, k in
                             ((new, "pairs_at_two"), (new, "pairs_that_cancel"), (kept, "pairs_at_two")))
            for k, kind in enumerate(PAIRS):
                pairs.append(dict(rows=n, calibration=name, pair=kind, pairs_at_K_2=int(two[k]), share=float(two[k] / two.sum()),
                                  cancelling=int(off[k]),
                                  noise_kept_pairs_at_K_2=int(old[k]), noise_kept_share=float(old[k] / old.sum())))
    return dict(cases=cases, by_count=by_count, pairs=pairs)


KEYS = {"cases": ["device", "rows", "calibration", "time"], "by_count": ["cases", "K"], "pairs": ["rows", "calibration", "pair"]}


# ---------------------------------------------------------------- H. gates
def section_gates(rep, run, log, T, new):
    rep.say("H. the gates")
    at_one = [int(sum(v[k][..., 1].sum() for v in new.values())) for k in ("n", "zeros")]
    four = next(r for r in T["by_count"] if (r["cases"], r["K"]) == ("4 rows", "2 and more"))
    gates = {"G1": (at_one[1] == 0, f"{at_one[0]} transforms with one event, {at_one[1]} zero sums"),
             "G2": (abs(four["over_digit"] - 1) <= 0.1, f"{four['zero_sums']} zero sums on 4 rows against {four['law_digit']:.1f} of the "
                    f"law with common bits, {four['over_digit']:.3f} ({four['digit_lo']:.3f} to {four['digit_hi']:.3f})")}
    in_config = {k.split("_")[0]: v for k, v in json.loads((run / "config.json").read_text())["gates"].items()}
    in_log = {a: b for a, b in re.findall(r"\] ([GR]\d)_\w+: (\w+)$", log, re.M)}
    for k, (ok, numbers) in gates.items():
        rep.item(f"{k}: holds for my values, true in config.json and PASS in the log", ok and in_config.get(k) is True
                 and in_log.get(k) == "PASS",
                 f"{numbers}; config.json {in_config.get(k)}, log {in_log.get(k)}")
    rep.item("config.json and the log have these gates and at most R0 beside them", set(in_config) == set(in_log)
             and set(in_config) - {"R0"} == set(gates)
             and in_config.get("R0", True) is True, f"{', '.join(in_config)}")
    return all(ok for ok, _ in gates.values())


# ---------------------------------------------------------------- I. the text
NUM = r"-?\d+(?:\.\d+)?(?:e[+-]?\d+)?"
MASKED = r"\b(?:E\d+(?:\.\d+)?|G\d|R\d|s_\d+|t0|hermes\d)\b"        # names with a digit are no numbers


def joined(text):
    """One line, no bold marks, the digit groups of a number joined."""
    text = re.sub(r"\s+", " ", text.replace("**", ""))
    return re.sub(r"(?<![\d._])\d{1,3}(?: \d{3})+(?!\d)", lambda m: m.group(0).replace(" ", ""), text)


def record_tables(record):
    """The tables of the Record: header and rows as lists of cells."""
    out, block = [], []
    for line in record.splitlines() + [""]:
        if line.strip().startswith("|"):
            block.append([c.strip() for c in joined(line).strip().strip("|").split("|")])
        elif block:
            out.append((block[0], block[2:]))
            block = []
    return out


def faults(tokens, mine):
    """What differs between numbers of the text and my values."""
    if len(tokens) != len(mine):
        return [f"'{' '.join(tokens)}' against {len(mine)} values"]
    return [f"{t} against {v:.6g}" for t, v in zip(tokens, mine) if not cell_equals(t, v)]


def tables_of_the_record(T):
    """For both tables of the Record: the first words of the header, the number of columns that name a row, and the rows."""
    counts, first, second = {(r["cases"], r["K"]): r for r in T["by_count"]}, {}, {}
    for n in [*map(str, ROWS), "all"]:
        for k in ("2", "3", "4-8", "2 and more"):
            r = counts["all" if n == "all" else f"{n} rows", k]
            first[n, k] = [[r["share_times_q"], r["lo"], r["hi"]], [r["noise_kept_share_times_q"]]] + [
                [r[f"over_{law}"], r[f"{law}_lo"], r[f"{law}_hi"]] if r[f"over_{law}"] else [] for law in LAWS]
    for i in range(0, len(T["pairs"]), 3):
        three = T["pairs"][i:i + 3]
        second[f"{three[0]['rows']}, {three[0]['calibration']}",] = [[100 * r["share"], 100 * r["noise_kept_share"]] for r in three]
    return [(("rows", "K", "noise new: share of zero sums, 1/q"), 2, first),
            (("rows, calibration", "one line: noise new / kept", "one digit"), 1, second)]


def section_text(rep, protocol, sentences, T):
    """R4: tables of the Record cell by cell, sentences from my values, and nothing left over in the Record."""
    rep.say("I. the text (R4)")
    plan, record = protocol.split("## Record", 1)
    known, found = tables_of_the_record(T), record_tables(record)
    rep.item("the Record has its two tables", [t[0][:3] for t in found] == [list(k[0]) for k in known], f"{len(found)} found")
    for (header, rows), (_, names, mine) in zip(found, known):
        bad, cells = [], 0
        if [tuple(r[:names]) for r in rows] != list(mine):
            bad.append(f"rows {[r[:names] for r in rows]}")
        for row in rows:
            for text, values in zip(row[names:], mine.get(tuple(row[:names]), [])):
                cells += 1
                bad += [f"row {' '.join(row[:names])}: {v}" for v in faults(re.findall(NUM, text), values)]
        rep.item(f"table of the Record '{' | '.join(header[:3])} ...'", rows and not bad and cells == (len(header) - names) * len(rows),
                 f"{len(rows)} rows, {cells} cells, {len(bad)} differ" + ("; " + "; ".join(bad[:6]) if bad else ""))

    def mask(text):
        return re.sub(MASKED, lambda m: "#" * len(m.group(0)), joined(text))
    texts = {"plan": joined(plan), "Record": joined("\n".join(v for v in record.splitlines() if not v.strip().startswith("|")))}
    prose = {k: mask(v) for k, v in texts.items()}
    left = np.ones(len(prose["Record"]), bool)
    for part, name, template, values, holds, why in sentences:
        template, plain = mask(template), texts[part]
        m = re.search(re.escape(template).replace(r"\{\}", f"({NUM})"), prose[part])
        if not m:
            at = next((prose[part].find(template[:n]) for n in (60, 40, 25, 12) if template[:n] in prose[part]
                       and "{" not in template[:n]), -1)
            rep.item(f"{part}, {name}", False, "the sentence is not there as I state it" + (f"; my values: {why}" if why else "")
                     + (f"; it reads '{plain[at:at + 240]} ...'" if at >= 0 else ""))
            continue
        if part == "Record":
            left[m.start():m.end()] = False
        bad = faults(m.groups(), values)
        if not holds:
            bad.append("the statement does not hold for my values" + (f": {why}" if why else ""))
        shown = " (" + ", ".join(m.groups()) + ")" if values else ""
        rep.item(f"{part}, {name}", not bad, f"{len(values)} numbers{shown}" + ("; " + "; ".join(bad) if bad else ""))
    for m in re.finditer(r"`[^`]*`", prose["Record"]):             # names of files; the run names are in the first sentence
        left[m.start():m.end()] = False
    rest = [texts["Record"][max(0, m.start() - 40):m.end() + 15] for m in re.finditer(NUM, prose["Record"])
            if left[m.start():m.end()].any()]
    rep.item("Record: every other number traces to a table, the records or the log", not rest,
             f"{len(rest)} left" + (": '" + "' | '".join(rest[:20]) + "'" if rest else ""))
    if "R3 and R4" in texts["Record"]:
        rep.item("Record: it says that R3 and R4 PASS on every item, which every item above supports", not rep.failed,
                 f"{rep.passed} PASS, {len(rep.failed)} FAIL before this one")


def statements(run, log, T, h, new, kept, gates_hold):
    """Every sentence with a number that I check, in its order: where it stands, a label, the text with {} for every
    number that I compute, my values for them, whether what it says besides holds, and the numbers behind that."""
    counts = {(r["cases"], r["K"]): r for r in T["by_count"]}
    pairs = {(r["rows"], r["calibration"], r["pair"]): r for r in T["pairs"]}
    cases = {(r["device"], r["rows"], r["calibration"], r["time"]): r for r in T["cases"]}
    out = []

    def say(part, name, text, *values, holds=True, why=""):
        out.append((part, name, text, list(values), bool(holds), why))

    def of(n, k="2", calibration=""):
        return counts[f"{n} rows{', ' + calibration if calibration else ''}", k]

    def shown(v):
        return f"{v[0]:.2f} ({v[1]:.2f} to {v[2]:.2f})"

    # the plan
    clip = h["clip"]
    say("plan", "the clip of a conductance at 0", "That is left out here: it touches only the lowest level of `pcmlike`. Half of these "
        "cells are at 0 after programming and have no noise; the others are about one standard deviation of their noise above 0, so that "
        "{} % to {} % of their draws would be clipped; this would shift them by {} to {} of a level on average and {} at most, against a "
        "noise of {} to {} on average, and the noise is then not exactly normal.", 100 * clip[0]["below"], 100 * clip[-1]["below"],
        clip[0]["shift"], clip[-1]["shift"],
        max(v["largest"] for v in clip), min(v["noise"] for v in clip), max(v["noise"] for v in clip),
        holds=all(abs(v["at_zero"] - 0.5) < 0.01 and 0.8 < v["median"] < 1.3 for v in clip),
        why=f"over the cells above 0: clipped {100 * clip[0]['below']:.1f} % to {100 * clip[-1]['below']:.1f} %, mean shift "
        f"{clip[0]['shift']:.2e} to {clip[-1]['shift']:.2e}, noise {clip[-1]['noise']:.4f} to {clip[0]['noise']:.4f}; over all cells of "
        f"the level, half of them without noise: {clip[0]['all_shift']:.2e} to {clip[-1]['all_shift']:.2e} and "
        f"{clip[-1]['all_noise']:.4f} to {clip[0]['all_noise']:.4f}")
    few, few_kept = ({c: {k: v[:4] for k, v in d.items()} for c, d in data.items()} for data in (new, kept))
    first = [[Q * together(d, "zeros", lambda c: c[1] == n)[:, 2].sum() / together(d, "n", lambda c: c[1] == n)[:, 2].sum() for n in ROWS]
             for d in (few, few_kept)]
    of_four = [rate(together(few, "zeros", keep)[:, 2:].sum(axis=1), together(few, "by_decisions", keep)[:, 2:].sum(axis=1))
               for keep in (lambda c: True, lambda c: c[1] == 4)]
    say("plan", "the short run, as the first four instances of the records", "A short run with 4 instances: at K = 2 a share of {}/q, "
        "{}/q, {}/q and {}/q on 4, 8, 16 and 32 rows ({}, {}, {} and {} with the noise kept), {} ({} to {}) of the law of independent "
        "decisions over all cases, {} on 4 rows.", *first[0], *first[1], *of_four[0], of_four[1][0])

    # the run
    clock = re.findall(r"^\[\S+ (\d\d:\d\d):\d\d JST\]", log, re.M)
    wrong, misses = (sum(r[k] for r in T["cases"]) for k in ("wrong_outputs", "misses_of_s0"))
    use = [v["with_law"] == 1 for v in new.values()]
    say("Record", "the run", f"Run `{run.name}` ({clock[0]} to {clock[-1]} JST): tables in `results/{EXP}/{run.name}/`, log "
        f"`logs/{EXP}/{EXP}_{run.name}.log`. R0, G1 and G2 PASS; R0 covers the calibration of the population only, the fit of the lines "
        f"without "
        "noise and the variances of the noise are left to R3. {} million wrong outputs, {} misses of s_0; laws for {} of {} instances and "
        "times.", wrong / 1e6, misses, int(sum(v.sum() for v in use)), sum(v.size for v in use), holds=gates_hold)

    # shares and laws
    kept_law, new_law = ([of(n)[k] for n in ROWS] for k in ("kept_over_decisions", "over_decisions"))
    given = sum((together(new, "n", lambda c: c[1] == 32).sum(axis=0) * together(kept, "zeros", lambda c: c[1] == 32).sum(axis=0)
                 / together(kept, "n", lambda c: c[1] == 32).sum(axis=0))[2:KM + 1])
    seen = of(32, "2-16")["zero_sums"]
    say("Record", "what the new noise changes", "With a read noise that is new at every conversion the events no longer come together in "
        "a few lines, and the share of zero sums at two events rises on 4, 8 and 16 rows (`by_count.csv`; both calibrations together; "
        "intervals over the instances; the noise kept: E25.1, the same cells and inputs; each column over its own instances and times "
        "with at most 50 events per transform, so the sets differ, and a row over several K also compares two laws of K: on 32 rows {}/q "
        "against {}/q at two events and more is that, not fewer misses at a given K):", of(32, "2 and more")["share_times_q"],
        of(32, "2 and more")["noise_kept_share_times_q"],
        holds=abs(seen - given) < 3 * math.sqrt(seen) and all(of(n)["lo"] > of(n)["noise_kept_hi"] for n in (4, 8, 16)),
        why="the count over the law of independent decisions at two events, noise kept, " + ", ".join(map(shown, kept_law)) + " on 4, 8, "
        "16 and 32 rows, noise new, " + ", ".join(f"{v:.2f}" for v in new_law) + ": it is no nearer to independent decisions than "
        "before; the chances of the lines have changed")
    say("Record", "shares at two events", "At two events the share is {}/q, {}/q, {}/q and {}/q on 4, 8, 16 and 32 rows, against {}/q, "
        "{}/q, {}/q and {}/q with one draw of the noise for all conversions and {}/q of the closed form.",
        *(of(n)["share_times_q"] for n in ROWS),
        *(of(n)["noise_kept_share_times_q"] for n in ROWS), Q * h["closed"][0][2])
    alone = [of(n, "2", "population") for n in ROWS]
    say("Record", "the calibration of the population alone", "Both calibrations together mix two things on the per-line rows, since the "
        "calibration of E25.1 knows the noise. With the calibration of the population alone, where only the noise differs, the shares "
        "are {}/q, {}/q, {}/q and {}/q against {}/q, {}/q, {}/q and {}/q, and the count is {}, {}, {} and {} (on 32 rows {} to {}) times "
        "the law of independent decisions.",
        *(r["share_times_q"] for r in alone), *(r["noise_kept_share_times_q"] for r in alone), *(r["over_decisions"] for r in alone),
        alone[3]["decisions_lo"], alone[3]["decisions_hi"])
    smaller, all_k = [of(n)["over_decisions"] for n in ROWS[:3]], of(4, "2 and more")
    say("Record", "the law of independent decisions", "Over both calibrations it is {} times the law of independent decisions, every one "
        "at its own probability, on 32 rows and {} to {} times on smaller arrays. With the noise kept the same law is as near, at the "
        "probabilities that the decisions have there: the count is {} ({} to {}), {}, {} and {} times it on 4, 8, 16 and 32 rows "
        "(records of E25.1). So the new noise changes the probabilities, which no longer lie in a few lines, and not how far the "
        "decisions depend on each other.",
        of(32)["over_decisions"], min(smaller), max(smaller), *kept_law[0], *(v[0] for v in kept_law[1:]))
    say("Record", "4 rows and the common bits", "On 4 rows, where it is furthest off, the law in which the lines of a digit see the same "
        "bits gives the count, {} ({} to {}) times over all K, so on 4 rows what is left is accounted for by the input bits that the "
        "lines have in common; on 8 and 16 rows this law was not computed. Over 17 events and more the share is {}/q ({} to {}).",
        all_k["over_digit"], all_k["digit_lo"],
        all_k["digit_hi"], *(counts["all", "17 and more"][k] for k in ("share_times_q", "lo", "hi")),
        holds=max(new_law) == new_law[0] and all_k["digit_lo"] <= 1 <= all_k["digit_hi"])

    # pairs
    line, was = [r for r in T["pairs"] if r["pair"] == "one line"], pairs[4, "population", "one line"]
    one = together(kept, "n", lambda c: c[1:] == (4, 0)).sum(axis=0)
    say("Record", "the pairs", "What the kept noise did (`pairs.csv`, the two events of the transforms with K = 2): Two events of one "
        "level in one line have the same weight but for the digit and cannot cancel; none of the {} pairs in one line does. With one "
        "draw of the noise a line that is wrong at one digit is mostly wrong at another, and on 4 rows {} % of the pairs of the "
        "population calibration lie in one line; with a new draw {} % do, and on 8 rows {} % instead of {} %. The rest stays in one line "
        "because the errors of programming and drift are the same at every conversion.",
        sum(r["pairs_at_K_2"] for r in line), 100 * was["noise_kept_share"],
        100 * was["share"], 100 * pairs[8, "population", "one line"]["share"], 100 * pairs[8, "population", "one line"]["noise_kept_share"],
        holds=not any(r["cancelling"] for r in line) and one[2:].sum() > one[1],
        why=f"with the noise kept {100 * one[1] / one[1:].sum():.0f} % of the transforms with events on 4 rows (population) have one "
            f"event only, so a "
        "line that is wrong once is not always wrong again")

    # events
    def growth(calibration):
        some = [r for r in T["cases"] if r["calibration"] == calibration and r["noise_kept_mean_K"] >= 0.01]
        return [(r["mean_K"] / r["noise_kept_mean_K"], r["device"], r["rows"], r["time"]) for r in some]
    population, per_line = growth("population"), growth("per line")
    a, b = (cases["hermes2", 16, "per line", t] for t in ("0", "1 year"))
    reads = [r for r in read_csv(ROOT / "results" / "E31.2" / E31_2_RUN / "reads.csv")
             if r["lines_calibrated"] == r["read"] and r["kelvin"] == "0" and r["factor"] == "none"]
    events = {}
    for r in reads:
        events.setdefault((r["rows"], r["device"], r["read"]), {})[r["read_noise"]] = float(r["events_per_product"])
    rises = [v["new"] > v["kept"] for v in events.values() if v["new"] > 0 or v["kept"] > 0]
    say("Record", "the number of events", "The noise that a calibration of every line had taken out is back (`cases.csv`). With the "
        "calibration of the population the mean number of events is {} to {} times that with the noise kept, wherever that is 0.01 or "
        "more; with every line calibrated it grows {} to {} times ({} cases), most on `hermes2` with 16 rows, from {} to {} at the first "
        "read and from {} to {} after one year; E31.2 finds the same direction for a noise that is new at the read.", min(population)[0],
        max(population)[0], min(per_line)[0], max(per_line)[0],
        len(per_line), a["noise_kept_mean_K"], a["mean_K"], b["noise_kept_mean_K"], b["mean_K"],
        holds=max(per_line)[1:] == ("hermes2", 16, "0") and len(rises) > 10 and all(rises), why=f"E31.2: more events with the new noise in "
        f"{sum(rises)} of {len(rises)} cases calibrated at the read")

    # what this says
    within = [r["noise_kept_lo"] <= r["share_times_q"] <= r["noise_kept_hi"]
              and r["lo"] <= r["noise_kept_share_times_q"] <= r["hi"] for r in alone]
    say("Record", "what this says", "What this says: the shares of E25.1 and E25.2 at few events belong to a read noise that stays for "
        "the whole transform; there the events of a line come together. With a noise that changes at every conversion they come together "
        "far less, and the share at two events is {} to {} times that of independent decisions. These are the two limits of the noise; a "
        "noise between them was not simulated, and that its shares lie between is expected, not shown. With the calibration of the "
        "population the limits at two events are {}/q and {}/q on 4 rows, {}/q and {}/q on 8, {}/q and {}/q on 16, and the same within "
        "the intervals on 32 ({}/q and {}/q). The share rises on 16 rows too, where I had expected little change. No single number, "
        "neither {}/q nor another, holds for all arrays, and the closed form is no bound in either limit: it is below the count on 16 "
        "and 32 rows here.", min(new_law), max(new_law),
        *(v for r in alone for v in (r["noise_kept_share_times_q"], r["share_times_q"])), Q * h["closed"][0][2],
        holds=within == [False, False, False, True] and all(of(n)["uniform_lo"] > 1 for n in (16, 32)),
        why=f"16 rows, both calibrations: {of(16)['noise_kept_share_times_q']:.0f}/q to {of(16)['share_times_q']:.0f}/q, against the "
            f"expectation of the "
        "plan that it changes little")
    return out


# ---------------------------------------------------------------- errors planted in copies
def edit(path, old, new):
    text = path.read_text()
    assert text.count(old) >= 1, f"nothing to change for {old!r}"
    path.write_text(text.replace(old, new, 1))


def edit_cell(path, where, column, new):
    """Changes one cell of a csv file; where: the first row with these values."""
    rows = read_csv(path)
    row = next(r for r in rows if all(r[k] == v for k, v in where.items()))
    assert row[column] != new
    row[column] = new
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def selftest(folder, run, log_path, h, new, kept):
    """Every planted error is made in a fresh copy of the run, its log, the protocol or the records, and has to make items
    fail that pass without it."""
    rep = Report()
    rep.say(f"{EXP} self-test of the independent check, copies of {run.name}")

    def results(name, change=None, records=None):
        base = folder / name
        shutil.rmtree(base, ignore_errors=True)
        copy = base / run.name
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns("partial", "records"))
        log, protocol, changed = base / log_path.name, base / "protocol.md", new
        shutil.copy(log_path, log)
        shutil.copy(ROOT / PROTOCOL, protocol)
        if records:
            changed = {c: {k: v.copy() for k, v in d.items()} for c, d in new.items()}
            records(changed)
        if change:
            change(copy, log, protocol)
        q = Report(quiet=True)
        compare(q, copy, log, protocol, h, changed, kept)
        return q
    clean = results("unchanged")
    before = {v for v in clean.lines if v.startswith("FAIL")}
    rep.item("the unchanged copy: items that fail also in the run itself, not counted below", True,
             f"{clean.passed} PASS, {len(clean.failed)} FAIL {clean.failed or ''}".strip())

    def planted(name, text, **how):
        q = results(name, **how)
        found = [v[6:] for v in q.lines if v.startswith("FAIL") and v not in before and "every item above supports" not in v]
        rep.item(f"planted: {text}", found, f"{len(found)} items fail: " + " | ".join(v[:110] for v in found[:4])
                 + (" | ..." if len(found) > 4 else "") if found else "not caught")

    def noise(d):                                                  # events of a noise with a variance 3 % too high
        for case, v in d.items():
            v["K"] = np.round(v["K"] * (1.03 if case[2] == 1 else 1))

    def moved(d):
        for c in range(2):
            v = d["hermes1", 4, c]
            v["zeros"][:, :, 2] += np.floor(0.4 * v["zeros"][:, :, 2])
    planted("a_noise", "3 % more events with the calibration of every line in the records", records=noise)
    planted("b_zeros", "40 % more zero sums at two events in the records of one device on 4 rows", records=moved)
    planted("c_law", "the law of independent decisions of one instance 0.1 % too high in the records", records=lambda d: d[
        "hermes1", 8, 0]["by_decisions"].__setitem__((instances_of(("hermes1", 8, 0))[0], 0), 1.001 * d["hermes1", 8, 0]["by_decisions"][
            instances_of(("hermes1", 8, 0))[0], 0]))
    planted("d_cell", "one zero sum more at three events on 16 rows in by_count.csv", change=lambda c, *_: edit_cell(
        c / "by_count.csv", {"cases": "16 rows", "K": "3"}, "zero_sums", "927"))
    planted("e_interval", "the exact interval in place of the one over the instances on 8 rows", change=lambda c, *_: edit_cell(
        c / "by_count.csv", {"cases": "8 rows", "K": "2"}, "lo", "135.655"))
    planted("f_pairs", "the pairs with the noise kept of two rows of pairs.csv exchanged", change=lambda c, *_: (
        edit_cell(c / "pairs.csv", {"rows": "32", "calibration": "population", "pair": "one line"}, "noise_kept_pairs_at_K_2", "519"),
        edit_cell(c / "pairs.csv", {"rows": "32", "calibration": "population", "pair": "one digit"}, "noise_kept_pairs_at_K_2", "398")))
    planted("g_gate", "G2 false in config.json", change=lambda c, *_: edit(
        c / "config.json", '"G2_law_with_common_bits_on_4_rows": true', '"G2_law_with_common_bits_on_4_rows": false'))
    planted("h_log", "one cell of a table of the log changed", change=lambda c, log, p: edit(log, " 20667 ", " 20676 "))
    planted("i_sentence", "two digits of a number of the Record exchanged", change=lambda c, log, p: edit(p, "24 952", "24 925"))
    planted("j_table", "a cell of a table of the Record changed", change=lambda c, log,
            p: edit(p, "| 186.3 (181.9 to 190.7) |", "| 186.3 (181.9 to 190.1) |"))
    planted("k_origin", "a sentence with a number of no origin added to the Record", change=lambda c, log, p: p.write_text(
        p.read_text() + "\n- The largest ratio over the instances is 7.31.\n"))
    rep.total()
    return 0 if not rep.failed else 1


# ---------------------------------------------------------------- main
def compare(rep, run, log_path, protocol, h, new, kept):
    log = log_path.read_text()
    section_run(rep, run, log_path)
    section_rebuilt(rep, h, new)
    section_records(rep, new)
    T = tables(new, kept)
    rep.say("G. the tables from the records")
    for name in TABLES:
        compare_table(rep, name, T[name], read_csv(run / f"{name}.csv"), KEYS[name])
    passed = section_gates(rep, run, log, T, new)
    section_text(rep, protocol.read_text(), statements(run, log, T, h, new, kept, passed), T)


def main():
    ap = argparse.ArgumentParser(description="Independent check of E25.3 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E25.3/<run>")
    ap.add_argument("--cache", help="directory for my simulations and laws")
    ap.add_argument("--selftest", metavar="DIR", help="plant errors in copies under DIR; nothing is written into the run")
    args = ap.parse_args()
    run = Path(args.run).resolve()
    log_path = ROOT / "logs" / EXP / f"{EXP}_{run.name}.log"
    new, kept = load_records(run)
    h = heavy(new, args.cache)
    if args.selftest:
        return selftest(Path(args.selftest), run, log_path, h, new, kept)
    rep = Report()
    rep.say(f"{EXP} independent check of {run.name}")
    compare(rep, run, log_path, ROOT / PROTOCOL, h, new, kept)
    rep.total()
    (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n", encoding="utf-8")
    return 0 if not rep.failed else 1


if __name__ == "__main__":
    sys.exit(main())
