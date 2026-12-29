#!/usr/bin/env python3
"""Independent check of E19.2 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E19.2, with those of E1 and E19.1 for the array and its drift,
of E25 and E29 for the transforms in stages and of E25.1 and E25.2 for what the Record says of them.
From src/pcm_ntt I import the bootstrap over the instances (deterministic) and the trace model, which
only confirms my own arrays on a few inputs. The deviations of the cells of part B are defined by
`calibration` and `deviations` of E25 with the generators of the protocol of E29, so I call them. The
arrays, the staging, the references, the laws, the exact intervals and all counts are mine. Run it
from the top of the repository:

    python3 -B experiments/E19.2/independent/e19_2_check.py --run results/E19.2/<run>

It writes <run>/independent_check.txt: one line per item, PASS or FAIL with the numbers, and the
total. `--selftest DIR` plants errors in copies under DIR and shows that the items catch them; it
writes nothing into the run. `--cache DIR` keeps my rebuilt instances for a second start.

What I check:
 A. the run: the plan in the configuration against the protocol, the hashes of the code, both logs and
    their tables against the csv files;
 B. what a reference sees from the last output: a unit error on every output of every stage goes
    through the later stages as numbers, and its syndromes are read at the end; no formula for them;
 C. part A: one instance of every configuration at one time with all of its inputs, the counts of all
    256 references by the number of events; for cells of 4 bits with digits of 8 also eight instances
    at the eight early times. The column sums are formed for all slices at once, in single precision
    where its rounding error is bounded, and every sum that this bound leaves open once more in double
    precision; on 64 inputs also as a converter that reads the drifted array;
 D. part B: two instances of each of the 12 cases at all five times. An array of r inputs is a table
    over its 2^r input patterns. The syndromes come from the last output, and once more from the
    contributions in sight;
 E. the second part, in the instances of C at the early times: the values of the events, the misses of s_0
    and s_128 and the lines (output, digit, slice) with events; the closed form with the counted values from
    the distribution of the sums, built by adding one contribution after the other; the law of the lines as
    an exact count over (number of events, total of the levels) of every exponent, joined by the residue
    that is missing to 0; both without a character; and the misses when every line has inputs of its own;
 F. the records: counts that must agree with each other, with E29 and between both parts;
 G. every column of every table from the records;
 H. the gates G1 to G3;
 I. the Record: its tables cell by cell, every sentence with a number rebuilt from my values, and no
    number may be left over.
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

from pcm_ntt.stats import ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402

EXP = "E19.2"
PROTOCOL = "experiments/E19.2/E19_2_protocol.md"
E29_RUN, E25_1_RUN = "20261225_2249", "20261229_2134"
Q, N, OMEGA, BITS = 7681, 256, 5685, 13
# cell bits, digit bits, spread of the drift exponent over that of E1
CASES = {"2-bit cells, 2-bit digits": (2, 2, 1), "2-bit cells, 4-bit digits": (2, 4, 1), "3-bit cells, 1-bit digits": (3, 1, 1),
         "4-bit cells, 4-bit digits": (4, 4, 1), "4-bit cells, 8-bit digits": (4, 8, 1), "drift spread x 2": (2, 1, 2),
         "drift spread x 4": (2, 1, 4), "drift spread x 8": (2, 1, 8)}
NAMES = list(CASES)
WIDE = NAMES.index("4-bit cells, 8-bit digits")
NU, NU_SPREAD = 0.06, 0.0015
TIMES, EARLY = [25, 63, 250], [1.005, 1.006, 1.007, 1.008, 1.01, 1.012, 1.02, 1.05]
LINES_AT = 6                                                       # the first early times, with the laws of the lines
FIRST_SEED, INPUT_SEED, INSTANCES, INPUTS, EARLY_INPUTS, DRAW = 19200, 1921, 64, 16384, 4096, 2048
CLASSES = [(1, 1), (2, 2), (3, 5), (6, 9), (10, 14), (15, 19), (20, 29), (30, 49), (50, 74), (75, 99), (100, 149), (150, 299),
           (300, 999), (1000, None)]
SEEN = [(0, 0), (1, 1), (2, 2), (3, 5), (6, 9), (10, 19), (20, 49), (50, None)]
DEVICES, CALIBRATIONS = ["hermes1", "hermes2", "pcmlike"], ["population", "per line"]
RADICES, READ_TIMES, STAGE_INPUTS = [16, 4], ["0", "1 h", "1 day", "30 days", "1 year"], 1024
STAGE_CASES = [(d, c, r) for r in RADICES for d in DEVICES for c in range(2)]
COUNTED = [2, 4, 16]
# the rebuilt instances of part A: configuration, instance, place of the time
SAMPLE = [(0, 5, 0), (1, 11, 1), (2, 17, 0), (3, 23, 2), (4, 29, 1), (5, 35, 0), (6, 41, 1), (7, 47, 2)]
EARLY_SAMPLE = [0, 9, 18, 27, 36, 45, 54, 63]
TABLES = ["seen_from_the_last_output", "stages", "stages_by_events_seen", "configurations", "by_time", "by_K"]
EARLY_TABLES = ["early_values", "early_by_K", "early_laws"]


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


# ---------------------------------------------------------------- arithmetic
POWERS = np.array([pow(OMEGA, k, Q) for k in range(N)], dtype=np.int64)
MATRIX = POWERS[np.outer(np.arange(N), np.arange(N)) % N]
REFERENCES = POWERS[-np.outer(np.arange(N), np.arange(N)) % N]                 # row r: the factors omega^(-r j)


def product(A, B):
    """A B mod q; every sum stays below 2^53, so double precision is exact."""
    return np.mod(np.asarray(A, dtype=np.float64) @ np.asarray(B, dtype=np.float64), Q).astype(np.int64)


def count_of(width):
    """Number of digits of `width` bits that hold a residue."""
    return -(-BITS // width)


def exponents_of(cell, digit):
    return sorted({cell * s + digit * d for s in range(count_of(cell)) for d in range(count_of(digit))})


def alphabet_of(cell, digit):
    """The values of an event of one level, both signs."""
    return np.unique([v % Q for e in exponents_of(cell, digit) for v in (pow(2, e, Q), -pow(2, e, Q))])


def class_of(K, classes):
    """Number of the class that holds each count (-1 below the first one)."""
    return np.searchsorted([a for a, _ in classes], K, side="right") - 1


def class_name(a, b):
    return f"{a} and more" if b is None else str(a) if a == b else f"{a}-{b}"


# ---------------------------------------------------------------- laws in the space of the sums
def zero_by_draws(mass, kmax):
    """P(K independent draws from `mass` (over the residues) sum to 0 mod q), K = 0 to kmax: the law of j
    draws by shifts of the law of j - 1, and P(sum = 0) = sum_x P_j(x) P_(K-j)(-x)."""
    values = np.flatnonzero(mass)
    mass, starts = mass[values], Q - values
    laws = [np.zeros(Q)]
    laws[0][0] = 1.0
    for _ in range((kmax + 1) // 2):
        twice = np.concatenate([laws[-1], laws[-1]])
        # row v of the window is the law shifted by the value v
        laws.append(mass @ np.lib.stride_tricks.sliding_window_view(twice, Q)[starts])
    back = [np.concatenate([p[:1], p[:0:-1]]) for p in laws]
    return np.array([laws[k // 2] @ back[k - k // 2] for k in range(kmax + 1)])


def equal_values(cell, digit, kmax=1000):
    """The closed form: every value of the alphabet equally likely."""
    A = alphabet_of(cell, digit)
    return zero_by_draws(np.bincount(A, minlength=Q) / len(A), kmax)


def of_chosen(odds, kmax):
    """Sum of the products of the odds of every choice of i lines, i = 0 to kmax."""
    c = np.zeros(kmax + 1)
    c[0] = 1.0
    for o in odds:
        c[1:] += o * c[:-1]
    return c


def zero_by_lines(chance, kmax):
    """P(sum = 0 mod q | K), K = 0 to kmax, when every line gives each of its values with its own chance and
    independently of all others. chance: {exponent e of the weight 2^e: {level: chances of the lines}}.

    For one exponent I count the ways to K events with a total of n levels; two exponents are joined by
    shifts, the third by the residue that is missing to 0."""
    groups = []
    for e, levels in sorted(chance.items()):
        ways = {(0, 0): 1.0}
        for level, p in levels.items():
            c = of_chosen(p[p > 0] / (1 - p[p > 0]), kmax)
            new = {}
            for (k, n), w in ways.items():
                for i in np.flatnonzero(c[:kmax + 1 - k] > 1e-40 * c.max()):
                    at = (k + int(i), n + level * int(i))
                    new[at] = new.get(at, 0.0) + w * c[i]
            ways = new
        groups.append((pow(2, e, Q), ways))
    span = [w * max(abs(n) for _, n in ways) for w, ways in groups]
    J = np.zeros((kmax + 1, 1))
    J[0, 0] = 1.0
    zero, every, reach = np.zeros(kmax + 1), np.ones(1), 0
    for g, (weight, ways) in enumerate(groups):
        by_number = np.zeros(kmax + 1)
        for (k, _), w in ways.items():
            by_number[k] += w
        every = np.convolve(every, by_number)[:kmax + 1]
        if g < len(groups) - 1:
            new, wide = np.zeros((kmax + 1, 2 * (reach + span[g]) + 1)), reach + span[g]
            for (k, n), w in ways.items():
                at = wide + n * weight - reach
                new[k:, at:at + 2 * reach + 1] += w * J[:kmax + 1 - k]
            J, reach = new, wide
        else:
            for (k, n), w in ways.items():
                first = (-n * weight + reach) % Q                 # places x + reach with x = -n 2^e mod q
                zero[k:] += w * J[:kmax + 1 - k, first::Q].sum(axis=1)
    return zero / every


# ---------------------------------------------------------------- intervals
_log_factorial = np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, 7_000_001)))])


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
    if k == n:
        return 0.025 ** (1 / n), 1.0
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


# ---------------------------------------------------------------- C. one array of 256 rows
class Array:
    """One instance of a configuration: all slices one under the other, each with its drift exponents."""

    def __init__(self, case, seed):
        self.cell, self.digit, spread = CASES[NAMES[case]]
        self.slices, self.digits, rng = count_of(self.cell), count_of(self.digit), np.random.default_rng(seed)
        self.w = np.concatenate([MATRIX >> (self.cell * s) & ((1 << self.cell) - 1) for s in range(self.slices)])
        self.nu = np.concatenate([NU + spread * NU_SPREAD * rng.standard_normal((N, N)) for _ in range(self.slices)])
        self.top = (1 << self.digit) - 1

    def bits(self, x, d):
        return x >> (self.digit * d) & self.top

    def weight(self, s, d):
        return pow(2, self.cell * s + self.digit * d, Q)

    def set_time(self, tau):
        """The deviations at this time, and the largest rounding error of a column sum in single precision."""
        self.D = self.w * (tau ** (NU - self.nu) - 1)
        self.error = (N + 4) * 2.0 ** -24 * self.top * float(np.abs(self.D).sum(axis=1).max())
        self.single = self.D.astype(np.float32) if self.error < 0.005 else None

    def levels(self, bits):
        """Levels by which every conversion is wrong: lines by inputs."""
        if self.single is None:
            return np.rint(self.D @ bits.astype(np.float64)).astype(np.float32)
        R = self.single @ bits.astype(np.float32)
        L = np.rint(R)
        np.abs(np.subtract(R, L, out=R), out=R)
        line, k = np.divmod(np.flatnonzero(R > 0.5 - self.error), R.shape[1])
        for i in range(0, len(line), 50000):                        # too close to half a level: in double precision
            a, b = line[i:i + 50000], k[i:i + 50000]
            L[a, b] = np.rint(np.einsum("ij,ij->i", self.D[a], bits.T[b].astype(np.float64)))
        return L

    def converter(self, x, tau):
        """The same errors from a converter that reads the drifted array and divides by the mean drift."""
        y = np.zeros_like(x)
        for d in range(self.digits):
            read = np.rint((self.w * tau ** -self.nu) @ self.bits(x, d).astype(float) / tau ** -NU).astype(np.int64)
            for s in range(self.slices):
                y += read[s * N:(s + 1) * N] * self.weight(s, d)
        return (y - product(MATRIX, x)) % Q

    def errors(self, x, keep=None):
        """Number of events and output errors of every transform, the events by value on outputs with an even
        and with an odd number, and those of more than one level; `keep` collects the levels of every digit."""
        e, K, several = np.zeros(x.shape), np.zeros(x.shape[1], dtype=np.int64), 0
        values = np.zeros((2, Q), dtype=np.int64)
        for d in range(self.digits):
            L = self.levels(self.bits(x, d))
            K += np.count_nonzero(L, axis=0)
            far = int(np.abs(L).max())
            if keep is not None:
                keep.append(L.astype(np.int8))
            for s in range(self.slices):
                part, weight = L[s * N:(s + 1) * N], self.weight(s, d)
                e += part * np.float32(weight)
                for odd in range(2):
                    n = np.bincount((part[odd::2] + far).astype(np.int16).ravel(), minlength=2 * far + 1)
                    n[far] = 0
                    several += int(n.sum() - n[max(far - 1, 0):far + 2].sum())
                    np.add.at(values[odd], np.arange(-far, far + 1) * weight % Q, n)
        return K, np.mod(e, Q), values, several


def lines_of(array, levels, instance, place, by_K):
    """The lines (output, digit, slice) of one instance at one early time, from their levels in every transform:
    how many have events, with one and with both signs, and the events of the high digit; the law of lines that
    are independent of each other; and the misses of s_0 and s_128 when every line gets inputs of its own, its
    events moved back by a random number of places in the batch."""
    size, kmax = EARLY_INPUTS, len(by_K) - 1
    kept = [np.concatenate(levels[d::array.digits], axis=1) for d in range(array.digits)]
    up, down = (np.array([(sign * L > 0).any(axis=1) for L in kept]) for sign in (1, -1))
    numbers = [int(np.count_nonzero(L)) for L in kept]
    chance = {}
    for d, L in enumerate(kept):
        for level in np.unique(L[L != 0]):
            p = (L == level).sum(axis=1).reshape(array.slices, N) / size
            for s in np.flatnonzero(p.any(axis=1)):
                chance.setdefault(array.cell * int(s) + array.digit * d, {}).setdefault(int(level), []).append(p[s])
    P = zero_by_lines({e: {v: np.concatenate(p) for v, p in w.items()} for e, w in chance.items()}, kmax)
    expected = np.zeros(len(CLASSES))
    np.add.at(expected, class_of(np.arange(1, kmax + 1), CLASSES), (by_K * P)[1:])
    rng = np.random.default_rng([INPUT_SEED, WIDE, instance, place, 1])
    K, e = np.zeros(size, dtype=np.int64), np.zeros((N, size), dtype=np.int64)
    for d, L in enumerate(kept):
        for s in range(array.slices):
            place_of = (np.arange(size) + rng.integers(0, size, N)[:, None]) % size
            part = np.take_along_axis(L[s * N:(s + 1) * N].astype(np.int64), place_of, axis=1)
            K += np.count_nonzero(part, axis=0)
            e += part * array.weight(s, d)
    wrong, at = (e % Q).any(axis=0), class_of(K, CLASSES)
    return dict(lines=int((up | down).sum()), both=int((up & down).sum()), high=numbers[-1], line_law=expected,
                own_wrong=np.bincount(at[wrong], minlength=len(CLASSES)),
                own_missed=np.array([np.bincount(at[wrong & (REFERENCES[r] @ (e % Q) % Q == 0)], minlength=len(CLASSES))
                                     for r in (0, 128)]))


def rebuild_array(case, instance, places):
    """The counts of the records for one instance at some of its times, all references."""
    array, out, factors = Array(case, FIRST_SEED + instance), [], REFERENCES.astype(np.float64)
    inside = alphabet_of(array.cell, array.digit)
    for j in places:
        tau = float((TIMES + EARLY)[j])
        array.set_time(tau)
        rng, size = np.random.default_rng([INPUT_SEED, case, instance, j]), INPUTS if j < len(TIMES) else EARLY_INPUTS
        r = dict(case=case, instance=instance, place=j, wrong=np.zeros(len(CLASSES), dtype=np.int64),
                 missed=np.zeros((len(CLASSES), N), dtype=np.int64), several=0, right_with_events=0, transforms=size,
                 values=np.zeros((2, Q), dtype=np.int64), smallest_K=10 ** 9, by_K=np.zeros(1, dtype=np.int64))
        kept = [] if len(TIMES) <= j < len(TIMES) + LINES_AT else None
        for start in range(0, size, DRAW):
            x = rng.integers(0, Q, (N, DRAW))
            K, e, values, several = array.errors(x, kept)
            wrong, at = e.any(axis=0), class_of(K, CLASSES)
            miss = np.mod(factors @ e, Q) == 0
            for c in np.unique(at[wrong]):
                m = wrong & (at == c)
                r["wrong"][c] += m.sum()
                r["missed"][c] += miss[:, m].sum(axis=1)
            r["values"] += values
            r["several"] += several
            r["right_with_events"] += int(((K > 0) & ~wrong).sum())
            r["smallest_K"] = min(r["smallest_K"], int(K.min()))
            n = np.bincount(K[wrong], minlength=len(r["by_K"]))
            n[:len(r["by_K"])] += r["by_K"]
            r["by_K"] = n
            if start == 0:
                few = x[:, :64]
                model = TraceModel(MATRIX, Q, array.cell, array.digit, nu_std=CASES[NAMES[case]][2] * NU_SPREAD)
                ev = model.run(model.residuals(model.instance(FIRST_SEED + instance), tau), few)
                r["converter"] = bool(np.array_equal(array.converter(few, tau), e[:, :64]))
                r["trace_model"] = bool(np.array_equal(np.bincount(ev[0], minlength=64), K[:64]))
        total = r["values"].sum(axis=0)
        r["events"], r["outside"] = int(total.sum()), int(total.sum() - total[inside].sum())
        if j >= len(TIMES):                                        # the closed form with the values as counted
            even, odd = r["values"]
            turned = even + np.concatenate([odd[:1], odd[:0:-1]])   # s_128: the odd outputs with the factor -1
            r["law"] = []
            for h in (total, turned):
                P = zero_by_draws(h / h.sum(), len(r["by_K"]) - 1)
                expected, at = np.zeros(len(CLASSES)), class_of(np.arange(len(P)), CLASSES)
                np.add.at(expected, at[1:], (r["by_K"] * P)[1:])
                r["law"].append(expected)
        if kept:
            r.update(lines_of(array, kept, instance, j, r["by_K"]))
        out.append(r)
    return out


# ---------------------------------------------------------------- B and D. a transform in stages
class Stages:
    """The transform of 256 points in stages of r points, decimation in time, as matrices on the 256 places."""

    def __init__(self, r):
        self.r, self.count = r, round(math.log(N) / math.log(r))
        p = np.arange(N)
        self.order = sum((p // r ** i % r) * r ** (self.count - 1 - i) for i in range(self.count))   # digits reversed
        self.twiddle, self.matrix, self.groups = [], [], []
        for s in range(self.count):
            m = r ** s
            a, within = p // m % r, p % m                          # input or output of a sub-transform, place inside m
            first = p - a * m                                      # the sub-transform, by its first place
            self.twiddle.append(POWERS[N // (m * r) * a * within % N])
            same = first[:, None] == first[None, :]
            self.matrix.append(np.where(same, POWERS[N // r * np.outer(a, a) % N], 0) * self.twiddle[-1] % Q)
            self.groups.append((np.unique(first)[:, None] + m * np.arange(r)))
        self.point = POWERS[N // r * np.outer(np.arange(r), np.arange(r)) % N]

    def last_from(self, s, errors):
        """The last output for `errors` (places by columns) added to the output of stage s."""
        for M in self.matrix[s + 1:]:
            errors = product(M, errors)
        return errors

    def whole(self):
        return self.last_from(-1, np.eye(N, dtype=np.int64)[self.order])


def seen_by_unit_errors(r, references=4):
    """The syndromes at the last output of a unit error on every output of every stage: stage, reference, place."""
    st = Stages(r)
    return np.array([product(REFERENCES[:references], st.last_from(s, np.eye(N))) for s in range(st.count)])


def table_of_patterns(D):
    """Wrong conversions and their contributions (without the weight of the digit) of every row of an array
    of 1-bit cells, for every pattern of its input bits. D: one matrix per slice, 13 of them."""
    r = D[0].shape[1]
    patterns = (np.arange(1 << r)[:, None] >> np.arange(r) & 1).astype(np.float64)
    number, value = np.zeros((1 << r, r), dtype=np.int64), np.zeros((1 << r, r))
    for s, matrix in enumerate(D):
        level = np.rint(patterns @ matrix.T)
        number += level != 0
        value += level * pow(2, s, Q)
    return number, np.mod(value, Q).astype(np.int64)


def rebuild_stages(device, how, r, instance, levels, seen):
    """The records of part B for one instance, all times, and whether the syndromes at the last output are the
    contributions in sight; `levels` from `calibration`, `seen` from `seen_by_unit_errors`."""
    from E25_config import CALIBRATIONS as CALLED
    from E25_measured_devices import deviations
    st, B, T = Stages(r), STAGE_INPUTS, len(READ_TIMES)
    tag = [2900, DEVICES.index(device), how, r, instance]
    model = SimpleNamespace(slices=[st.point >> s & 1 for s in range(BITS)])
    arrays = [deviations(model, device, 1, levels, np.random.default_rng(tag + [s]), CALLED[how],
                         np.random.default_rng(tag + [s, 7])) for s in range(st.count)]
    out = dict(wrong=np.zeros((T, 4, len(SEEN)), dtype=np.int64), missed=np.zeros((T, 4, len(SEEN)), dtype=np.int64),
               events=np.zeros((T, st.count), dtype=np.int64), weight=np.zeros((T, N + 1), dtype=np.int64),
               sum_differs=np.zeros(T, dtype=np.int64),
               **{k: np.zeros(T, dtype=np.int64) for k in ("wrong_outputs", "missed_by_three", "missed_by_four",
                                                           "none_seen_by_three", "none_seen_by_four")})
    for j in range(T):
        x = np.random.default_rng([291, *tag, j]).integers(0, Q, (N, B))
        v, seen_events, sums = x[st.order], np.zeros((4, B), dtype=np.int64), np.zeros((4, B), dtype=np.int64)
        for s in range(st.count):
            number, value = table_of_patterns(arrays[s][j])
            K, e = np.zeros((N, B), dtype=np.int64), np.zeros((N, B), dtype=np.int64)
            place = st.groups[s]
            u = (v * st.twiddle[s][:, None] % Q)[place]              # sub-transform, input, transform
            for d in range(BITS if number.any() else 0):           # an array without a wrong pattern has no event
                pattern = np.einsum("a,gab->gb", 1 << np.arange(r), u >> d & 1)
                K[place] += number[pattern].transpose(0, 2, 1)
                e[place] += value[pattern].transpose(0, 2, 1) * pow(2, d, Q) % Q
            e %= Q
            out["events"][j, s] = K.sum()
            seen_events += product(seen[s] != 0, K)
            sums += product(seen[s], e)
            v = (product(st.matrix[s], v) + e) % Q
        delta = (v - product(MATRIX, x)) % Q
        wrong, syndromes = delta.any(axis=0), product(REFERENCES[:4], delta)
        out["sum_differs"][j] = int((syndromes != sums % Q).sum())
        out["weight"][j] = np.bincount(np.count_nonzero(delta, axis=0), minlength=N + 1)
        out["wrong_outputs"][j] = wrong.sum()
        for r_ in range(4):
            at = class_of(seen_events[r_], SEEN)
            out["wrong"][j, r_] = np.bincount(at[wrong], minlength=len(SEEN))
            out["missed"][j, r_] = np.bincount(at[wrong & (syndromes[r_] == 0)], minlength=len(SEEN))
        for n, name in ((3, "three"), (4, "four")):
            out[f"missed_by_{name}"][j] = (wrong & ~syndromes[:n].any(axis=0)).sum()
            out[f"none_seen_by_{name}"][j] = (wrong & ~seen_events[:n].any(axis=0)).sum()
    return out


# ---------------------------------------------------------------- the records
def load_records(run):
    with np.load(run / "records" / "counts.npz") as z:
        counts = {k: z[k] for k in z.files}
    with np.load(run / "records" / "early_values.npz") as z:
        return counts, {k: z[k] for k in z.files}


def stage_key(device, how, r):
    return f"stages_{device}_{how}_{r}_"


def stage_sample(counts):
    """Two instances of every case: that with the most wrong transforms out of sight of three references
    (or, without any, with the most events) and one more."""
    out = []
    for i, (device, how, r) in enumerate(STAGE_CASES):
        key = stage_key(device, how, r)
        hidden = counts[key + "none_seen_by_three"].sum(axis=1)
        first = int(np.argmax(hidden if hidden.any() else counts[key + "events"].sum(axis=(1, 2))))
        second = (5 * i + 3) % INSTANCES
        out += [(device, how, r, k) for k in dict.fromkeys((first, second + (second == first)))]
    return out


def heavy(counts, early, cache):
    """My rebuilt instances and laws; with --cache they are read back on a second start."""
    def once(name, work):
        path = Path(cache) / f"{name}.pkl" if cache else None
        if path and path.exists():
            return pickle.loads(path.read_bytes())
        value = work()
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pickle.dumps(value))
        return value

    seen = {r: seen_by_unit_errors(r) for r in COUNTED}

    def stages():
        from E25_measured_devices import calibration
        levels = {d: calibration(d, 1) for d in DEVICES}
        return [(*case, rebuild_stages(*case, levels[case[0]], seen[case[2]])) for case in stage_sample(counts)]
    h = dict(seen=seen)
    h["laws"] = once("laws", lambda: [equal_values(*CASES[c][:2]) for c in NAMES])
    h["counted_values"] = once("counted_values", lambda: np.array([[zero_by_draws(v / v.sum(), 149) for v in of_instance]
                                                                   for of_instance in early["values"]]))
    h["stages"] = once("stages", stages)
    places = range(len(TIMES), len(TIMES) + len(EARLY))
    h["early"] = [r for k in EARLY_SAMPLE for r in once(f"early_{k}", lambda: rebuild_array(WIDE, k, places))]
    h["arrays"] = [r for c, k, j in SAMPLE for r in once(f"array_{c}_{k}_{j}", lambda: rebuild_array(c, k, [j]))]
    return h


# ---------------------------------------------------------------- A. the run
def section_run(rep, run, logs):
    rep.say("A. the run and its files")
    cfg = json.loads((run / "config.json").read_text())
    second = json.loads((run / "config_early_values.json").read_text())
    for name, c in (("config.json", cfg), ("config_early_values.json", second)):
        rep.equal(f"{name}: SHA-256 of the code against the repository", [(f, sha256(ROOT / f), h) for f, h in c["files"].items()])
    c = cfg["config"]
    listed, in_sight = ([[a, 10 ** 9 if b is None else b] for a, b in classes] for classes in (CLASSES, SEEN))
    rep.equal("config.json: the plan of the protocol", [
        ("N", N, c["N"]), ("q", Q, c["Q"]), ("configurations", {k: list(v) for k, v in CASES.items()}, c["CASES"]),
        ("instances", INSTANCES, c["INSTANCES"]), ("first seed", FIRST_SEED, c["FIRST_SEED"]), ("inputs", INPUTS, c["BATCH"]),
        ("inputs at the early times", EARLY_INPUTS, c["EARLY_BATCH"]), ("times", TIMES, c["TAUS"]),
        ("early times", {NAMES[WIDE]: EARLY}, c["EARLY"]), ("classes of K", listed, c["K_STRATA"]),
        ("classes of events in sight", in_sight, c["SEEN"]),
        ("inputs of R0", 64, c["R0_INPUTS"]), ("references of part B", 4, c["B_REFERENCES"]), ("stages", RADICES, c["RADICES"]),
        ("instances of part B", INSTANCES, c["B_INSTANCES"]), ("stages counted", COUNTED, c["COUNTED_RADICES"]),
        ("tolerance of G1", 0.03, c["TOLERANCE_ALL"]), ("tolerance of G2", 0.2, c["TOLERANCE_ONE"]),
        ("second part: configuration", NAMES[WIDE], second["config"]["case"]), ("times", EARLY, second["config"]["times"]),
        ("references", [0, 128], second["config"]["references"]),
        ("times with the law of the lines", EARLY[:LINES_AT], second["config"]["times_with_the_law_of_the_lines"])])
    for title, path, tables, first in (("log", logs[0], TABLES, f"{EXP} run {run.name}"),
                                       ("log of the second part", logs[1], EARLY_TABLES, run.name)):
        lines = [re.sub(r"^\[[^\]]*\] ?", "", v) for v in path.read_text().splitlines()]
        rep.item(f"{title}: names the run and ends with 'done'", first in lines[0] and lines[-1] == "done", f"'{lines[0]}', '{lines[-1]}'")
        bad, rows = [], 0
        for name in tables:
            at, table = lines.index(name) + 1, read_csv(run / f"{name}.csv")
            for r in [dict(zip(table[0], table[0]))] + table:
                rows += 1
                if lines[at].split() != " ".join(r.values()).split():
                    bad.append(f"{name} row {at - lines.index(name) - 1}")
                at += 1
        rep.item(f"{title}: its tables equal the csv files", not bad,
                 f"{rows} lines, {len(bad)} differ" + ("; " + "; ".join(bad[:6]) if bad else ""))
        r0 = [v for v in lines if v.startswith("R0 ")]
        rep.item(f"{title}: R0", r0 and all(v.endswith(": True") for v in r0), f"{sum(v.endswith(': True') for v in r0)} of {len(r0)} true")
    r0 = [v for v in logs[0].read_text().splitlines() if "] R0 " in v]
    rep.item("log: R0 for part B and for every configuration of part A", len(r0) == 1 + len(NAMES)
             and all(any(f"R0 {c}:" in v for v in r0) for c in NAMES) and any(f"E29 run {E29_RUN}" in v for v in r0), f"{len(r0)} lines")


# ---------------------------------------------------------------- B. what a reference sees
def table_of_the_seen(seen):
    rows = []
    for r in COUNTED:
        n = len(seen[r])
        hit = seen[r] != 0
        some = {"seen_by_three": hit[:, :3].any(axis=1), "seen_by_four": hit.any(axis=1)}
        lines = [(str(s + 1), slice(s, s + 1)) for s in range(n)] + [("all", slice(0, n))]
        for name, at in lines:
            rows.append(dict(points_of_a_stage=r, stage=name, stages=n, outputs=N * len(hit[at]),
                             **{f"seen_by_s{k}": int(hit[at][:, k].sum()) for k in range(4)},
                             **{k: int(v[at].sum()) for k, v in some.items()}))
    return rows


def section_seen(rep, seen):
    rep.say("B. what a reference sees from the last output")
    for r in COUNTED:
        st = Stages(r)
        rep.item(f"{st.count} stages of {r} points give the transform", np.array_equal(st.whole(), MATRIX), f"{N} by {N} entries")
    rng = np.random.default_rng(1902)
    bad = 0
    for r in RADICES:                                              # the same with a full transform and one wrong value
        st = Stages(r)
        for s in range(st.count):
            places, values = rng.integers(0, N, 40), rng.integers(1, Q, 40)
            e = np.zeros((N, 40), dtype=np.int64)
            e[places, np.arange(40)] = values
            x = rng.integers(0, Q, (N, 40))
            v = x[st.order]
            for k, M in enumerate(st.matrix):
                v = (product(M, v) + (e if k == s else 0)) % Q
            bad += int((product(REFERENCES[:4], (v - product(MATRIX, x)) % Q) != seen[r][s][:, places] * values % Q).sum())
    rep.item("a wrong value e on one output changes the syndromes by e times those of a unit error", bad == 0,
             f"40 transforms with one wrong value for each of 6 stages, 4 references, {bad} differ")


# ---------------------------------------------------------------- C to F. rebuilt instances and records
def section_rebuilt(rep, h, counts, early):
    rep.say("C. part A: rebuilt instances")

    def against(r):
        key, at = f"case_{r['case']}_", (r["instance"], r["place"])
        return [k for k in ("wrong", "missed", "events", "outside", "several", "right_with_events", "transforms", "smallest_K")
                if not np.array_equal(counts[key + k][at], r[k])]
    for r in h["arrays"]:
        bad = against(r)
        rep.item(f"{NAMES[r['case']]}: instance {r['instance']} at {TIMES[r['place']]} t0, all inputs and references, equals the records",
                 not bad, f"{r['events']} events, {r['wrong'].sum()} wrong outputs, {r['missed'].sum()} misses of the 256 references "
                 f"({r['missed'][:, 0].sum()} of s_0)" + (f"; {', '.join(bad)} differ" if bad else ""))
    bad = [f"instance {r['instance']} at {EARLY[r['place'] - 3]}: {', '.join(against(r))}" for r in h["early"] if against(r)]
    rep.item(f"{NAMES[WIDE]}: {len(EARLY_SAMPLE)} instances at the {len(EARLY)} early times equal the records", not bad,
             f"{sum(r['events'] for r in h['early'])} events, {sum(r['wrong'].sum() for r in h['early'])} wrong outputs, "
             f"{sum(r['missed'].sum() for r in h['early'])} misses of the 256 references" + ("; " + "; ".join(bad[:6]) if bad else ""))
    every = h["arrays"] + h["early"]
    rep.item("on the first 64 inputs of each, a converter that reads the drifted array gives these output errors and the trace model "
             "these numbers of events", all(r["converter"] and r["trace_model"] for r in every),
             f"{sum(r['converter'] for r in every)} and {sum(r['trace_model'] for r in every)} of {len(every)}")

    rep.say("D. part B: rebuilt instances")
    for case in STAGE_CASES:
        mine, bad, compared = [v for v in h["stages"] if v[:3] == case], [], 0
        for *_, k, r in mine:
            for name, v in r.items():
                compared += v.size
                if not np.array_equal(counts[stage_key(*case) + name][k], v):
                    bad.append(f"instance {k} {name}")
        events, wrong, missed = (sum(int(v[4][k].sum()) for v in mine) for k in ("events", "wrong_outputs", "missed_by_three"))
        rep.item(f"stages of {case[2]} points, {case[0]}, {CALIBRATIONS[case[1]]}: instances {' and '.join(str(v[3]) for v in mine)} "
                 "at all times equal the records", not bad, f"{events} events, {wrong} wrong transforms, {missed} missed by three "
                 f"references, {compared} counts" + (f"; {', '.join(bad[:6])} differ" if bad else ""))
    differ = sum(int(v[4]["sum_differs"].sum()) for v in h["stages"])
    rep.item("the syndromes at the last output are the contributions in sight", differ == 0,
             f"{len(h['stages'])} instances, {len(READ_TIMES) * STAGE_INPUTS * 4 * len(h['stages'])} syndromes, {differ} differ")

    rep.say("E. the second part: the lines, their values and the laws")
    bad, largest, lines = [], [0.0, 0.0], [r for r in h["early"] if "lines" in r]
    for r in h["early"]:
        at, a = (r["instance"], r["place"] - len(TIMES)), f"instance {r['instance']} at {EARLY[r['place'] - len(TIMES)]}"
        pairs = [("values", r["values"].sum(axis=0), "values"), ("wrong", r["wrong"], "wrong"),
                 ("s_0", r["missed"][:, 0], "missed_0"), ("s_128", r["missed"][:, 128], "missed_1")]
        laws = [(0, r["law"][0], "values_0"), (0, r["law"][1], "values_1")]
        if "lines" in r:
            pairs += [("lines", r["lines"], "lines"), ("lines with both signs", r["both"], "both_signs"),
                      ("high digit", r["high"], "high_digit"), ("wrong, own inputs", r["own_wrong"], "own_wrong"),
                      ("s_0, own inputs", r["own_missed"][0], "own_missed_0"),
                      ("s_128, own inputs", r["own_missed"][1], "own_missed_1")]
            laws.append((1, r["line_law"], "lines_0"))
        bad += [f"{a} {k}" for k, mine, name in pairs if not np.array_equal(mine, early[name][at])]
        for k, mine, name in laws:
            largest[k] = max(largest[k], float((np.abs(early[name][at] - mine) / np.maximum(mine, 1e-3)).max()))
    rep.item("events by value, wrong outputs, misses of s_0 and s_128, lines with events, and the same with inputs of its own for every "
             "line equal the records of the second part", not bad, f"{len(h['early'])} instances and times, {len(lines)} with the lines, "
             f"{sum(int(r['own_missed'][0].sum()) for r in lines)} misses of s_0 with own inputs"
             + ("; " + "; ".join(bad[:6]) if bad else ""))
    rep.item("the closed form with the counted values, s_0 and s_128, every class of K", largest[0] < 1e-6,
             f"{2 * len(h['early']) * len(CLASSES)} expected misses, largest relative difference {largest[0]:.1e}")
    rep.item("the law of the lines, s_0, every class of K", largest[1] < 1e-6 and len(lines) == LINES_AT * len(EARLY_SAMPLE),
             f"{len(lines) * len(CLASSES)} expected misses, largest relative difference {largest[1]:.1e}")
    out, two = [], 0.0
    for k in range(INSTANCES):                                     # every instance: the law of its values at every K of a class
        for j in range(len(EARLY)):
            P = h["counted_values"][k, j]
            for c, (a, b) in enumerate(CLASSES[:11]):
                n, got = early["wrong"][k, j, c], early["values_0"][k, j, c]
                low, high = n * P[a:b + 1].min(), n * P[a:b + 1].max()
                if not low * (1 - 1e-9) - 1e-9 <= got <= high * (1 + 1e-9) + 1e-9:
                    out.append(f"instance {k} at {EARLY[j]}, K {class_name(a, b)}")
                two = max(two, abs(got - high) if a == b else 0.0)
    rep.item("law of the values, s_0 in all instances up to 149 events: between the smallest and the largest value of my law in the class",
             not out and two < 1e-6, f"{INSTANCES * len(EARLY) * 11} classes, {len(out)} outside; for one and two events equal to {two:.0e}"
             + ("; " + "; ".join(out[:4]) if out else ""))


def section_records(rep, counts, early):
    rep.say("F. the records")
    bad = []
    for i, name in enumerate(NAMES):
        z = {k[len(f"case_{i}_"):]: v for k, v in counts.items() if k.startswith(f"case_{i}_")}
        size = np.array([INPUTS] * len(TIMES) + [EARLY_INPUTS] * (z["wrong"].shape[1] - len(TIMES)))
        lowest = np.array([a for a, _ in CLASSES])[np.argmax(z["wrong"] > 0, axis=2)]
        for text, ok in (("shape", z["missed"].shape == (INSTANCES, len(TIMES) + (len(EARLY) if i == WIDE else 0), len(CLASSES), N)),
                         ("transforms", (z["transforms"] == size).all()), ("more wrong than transforms", (z["wrong"].sum(2) <= size).all()),
                         ("more misses than wrong outputs", (z["missed"] <= z["wrong"][..., None]).all()),
                         ("outside", ((z["outside"] <= z["several"]) & (z["several"] <= z["events"])).all()),
                         ("smallest K", ((z["smallest_K"] == 0)
                                         | (class_of(z["smallest_K"], CLASSES) == class_of(lowest, CLASSES))).all())):
            if not ok:
                bad.append(f"{name}: {text}")
    rep.item("part A: shapes, numbers of transforms, misses within the wrong outputs, events outside the alphabet within those over one "
             "level, smallest K in the lowest class", not bad, "; ".join(bad) or f"{len(NAMES)} configurations")
    single = sum(int(counts[f"case_{i}_missed"][:, :, 0].sum()) for i in range(len(NAMES)))
    rep.item("no reference misses a single event", single == 0, f"{counts[f'case_{WIDE}_wrong'][:, :, 0].sum()} transforms, 256 references")
    with np.load(ROOT / "results" / "E29" / E29_RUN / "records" / "instances.npz") as z:
        bad, pairs = [], 0
        for device, how, r in STAGE_CASES:
            key = stage_key(device, how, r)
            for k in range(INSTANCES):
                theirs = z[f"{device}_{how}_{r}_{k:03d}__events"], z[f"{device}_{how}_{r}_{k:03d}__wrong"][:, 0]
                pairs += 10
                if not (np.array_equal(theirs[0], counts[key + "events"][k].sum(axis=1))
                        and np.array_equal(theirs[1], counts[key + "wrong_outputs"][k])):
                    bad.append(f"{key}{k:03d}")
    rep.item("part B: events and wrong transforms equal those of E29 without a check", not bad,
             f"{pairs} counts, {len(bad)} instances differ")
    bad = []
    for case in STAGE_CASES:
        z = {k: counts[stage_key(*case) + k] for k in ("wrong", "missed", "weight", "wrong_outputs", "sum_differs", "missed_by_three",
                                                       "missed_by_four", "none_seen_by_three", "none_seen_by_four")}
        if not ((z["wrong"].sum(3) == z["wrong_outputs"][:, :, None]).all() and (z["weight"].sum(2) == STAGE_INPUTS).all()
                and (z["weight"][:, :, 1:].sum(2) == z["wrong_outputs"]).all() and not z["sum_differs"].any()
                and (z["missed_by_four"] <= z["missed_by_three"]).all() and (z["none_seen_by_three"] <= z["missed_by_three"]).all()
                and (z["none_seen_by_four"] <= z["missed_by_four"]).all()
                and (z["missed_by_three"] <= z["missed"].sum(3)[:, :, :3].min(2)).all()):
            bad.append(stage_key(*case))
    rep.item("part B: the classes add up to the wrong transforms, every syndrome is the sum in sight, and what more references miss "
             "every one of them misses", not bad, "; ".join(bad) or f"{len(STAGE_CASES)} cases")
    z = {k: counts[f"case_{WIDE}_{k}"][:, len(TIMES):] for k in ("wrong", "missed", "events", "outside")}
    rest = early["values"].sum(axis=2) - early["values"][:, :, alphabet_of(4, 8)].sum(axis=2)
    rep.equal("second part: events, wrong outputs and misses against the records of the run", [
        (k, True, bool(np.array_equal(a, b))) for k, a, b in (
            ("events", early["values"].sum(axis=2), z["events"]), ("events outside", rest, z["outside"]),
            ("wrong outputs", early["wrong"], z["wrong"]), ("s_0", early["missed_0"], z["missed"][..., 0]),
            ("s_128", early["missed_1"], z["missed"][..., 128]))])
    moved = early["own_wrong"][:, :LINES_AT].sum(axis=2)
    rep.item("second part: with inputs of its own for every line an instance has at most its 4096 transforms as wrong outputs, none at the "
             "last two times; lines with both signs within those with events, at most 2048", (moved <= EARLY_INPUTS).all()
             and not early["own_wrong"][:, LINES_AT:].any() and (early["both_signs"] <= early["lines"]).all()
             and (early["lines"] <= N * count_of(4) * count_of(8)).all(),
             f"{moved.sum()} wrong outputs, {early['lines'].max()} lines at most")


# ---------------------------------------------------------------- G. tables from the records
def rate(missed, wrong):
    """Ratio of the sums with the bootstrap interval over the instances."""
    return tuple(float(v) for v in ratio_bootstrap(missed, wrong))


def miss_columns(wrong, missed):
    """wrong: by instance; missed: instance by reference."""
    n, per = int(wrong.sum()), missed.sum(axis=0) / wrong.sum()
    p, lo, hi = (Q * v for v in rate(missed[:, 0], wrong))
    a, a_lo, a_hi = (Q * v for v in rate(missed.sum(axis=1), wrong * N))
    e_lo, e_hi = (Q * v for v in exact_interval(missed[:, 0].sum(), n))
    return dict(wrong_outputs=n, missed_by_s0=int(missed[:, 0].sum()), s0_times_q=p, lo=lo, hi=hi, exact_lo=e_lo, exact_hi=e_hi,
                all_references_times_q=a, all_lo=a_lo, all_hi=a_hi, spread_of_the_references=float(Q * per.std(ddof=1)),
                spread_expected=math.sqrt(Q / n))              # of Poisson counts with the mean n / q


def tables_a(counts, laws):
    configurations, by_time, by_k = [], [], []
    for i, name in enumerate(NAMES):
        z = {k[len(f"case_{i}_"):]: v for k, v in counts.items() if k.startswith(f"case_{i}_")}
        times = TIMES + (EARLY if i == WIDE else [])
        common = range(len(TIMES))
        events, outside = z["events"][:, common].sum(), z["outside"][:, common].sum()
        assert z["smallest_K"][:, common].min() >= 100             # every transform of the common times enters the first table
        configurations.append(dict(case=name, events_outside=float(outside / events), smallest_K=int(z["smallest_K"][:, common].min()),
                                   outside_count=int(outside), **miss_columns(z["wrong"][:, common].sum(axis=(1, 2)),
                                                                              z["missed"][:, common].sum(axis=(1, 2)))))
        for j in np.argsort(times):
            events = int(z["events"][:, j].sum())
            by_time.append(dict(case=name, time_t0=times[j], transforms=int(z["transforms"][:, j].sum()),
                                mean_K=float(events / z["transforms"][:, j].sum()), smallest_K=int(z["smallest_K"][:, j].min()),
                                events_over_one_level=float(z["several"][:, j].sum() / events),
                                events_outside=float(z["outside"][:, j].sum() / events),
                                right_with_events=int(z["right_with_events"][:, j].sum()),
                                **miss_columns(z["wrong"][:, j].sum(axis=1), z["missed"][:, j].sum(axis=1))))
        for c, (a, b) in enumerate(CLASSES):
            if z["wrong"][:, :, c].any():
                by_k.append(dict(case=name, K=class_name(a, b),
                                 **miss_columns(z["wrong"][:, :, c].sum(axis=1), z["missed"][:, :, c].sum(axis=1)),
                                 uniform_law_at_first_K_times_q=float(Q * laws[i][a]),
                                 at_last_K_times_q=None if b is None else float(Q * laws[i][b])))
    return configurations, by_time, by_k


def tables_b(counts):
    rows, seen_rows = [], []
    for r in RADICES:
        of = {(d, c): {k: counts[stage_key(d, c, r) + k] for k in ("wrong", "missed", "events", "wrong_outputs", "missed_by_three",
                                                                   "missed_by_four", "none_seen_by_three", "none_seen_by_four")}
              for d, c, r_ in STAGE_CASES if r_ == r}
        for (device, how), z in of.items():
            for j, t in enumerate(READ_TIMES):
                wrong = z["wrong_outputs"][:, j]
                if not wrong.any():
                    continue
                row = dict(points_of_a_stage=r, device=device, calibration=CALIBRATIONS[how], time=t, transforms=INSTANCES * STAGE_INPUTS,
                           mean_K=float(z["events"][:, j].sum() / (INSTANCES * STAGE_INPUTS)), wrong_outputs=int(wrong.sum()))
                for k in range(2):
                    row[f"count_s{k}"] = int(z["missed"][:, j, k].sum())
                    row[f"missed_by_s{k}"], row[f"lo_s{k}"], row[f"hi_s{k}"] = rate(z["missed"][:, j, k].sum(axis=1), wrong)
                for n in ("three", "four"):
                    row[f"missed_by_{n}"], row[f"lo_{n}"], row[f"hi_{n}"] = rate(z[f"missed_by_{n}"][:, j], wrong)
                    row[f"no_event_seen_by_{n}"] = float(z[f"none_seen_by_{n}"][:, j].sum() / wrong.sum())
                    row[f"count_{n}"], row[f"hidden_{n}"] = int(z[f"missed_by_{n}"][:, j].sum()), int(z[f"none_seen_by_{n}"][:, j].sum())
                rows.append(row)
        for c, (a, b) in enumerate(SEEN):
            row = dict(points_of_a_stage=r, events_seen=class_name(a, b))
            for name, refs in (("s0", [0]), ("s1_to_s3", [1, 2, 3])):
                # the 64 instances of each device and calibration are different ones: 384 instances
                w, m = (np.concatenate([z[k][:, :, refs, c].sum(axis=(1, 2)) for z in of.values()]) for k in ("wrong", "missed"))
                p, lo, hi = (Q * v for v in rate(m, w))
                e_lo, e_hi = (Q * v for v in exact_interval(m.sum(), w.sum()))
                row.update({f"wrong_{name}": int(w.sum()), f"missed_{name}": int(m.sum()), f"{name}_times_q": p, f"lo_{name}": lo,
                            f"hi_{name}": hi, f"exact_lo_{name}": e_lo, f"exact_hi_{name}": e_hi})
            for k in range(4):                                     # every reference alone
                w, m = (sum(int(z[name][:, :, k, c].sum()) for z in of.values()) for name in ("wrong", "missed"))
                row[f"alone_{k}"] = [Q * m / w, *(Q * v for v in exact_interval(m, w))]
            seen_rows.append(row)
    return rows, seen_rows


def tables_early(counts, early, law):
    values, by_k, laws = [], [], []
    for j, t in enumerate(EARLY):
        v = early["values"][:, j].sum(axis=0)
        inside = v[alphabet_of(4, 8)].sum()
        values.append(dict(time_t0=t, events=int(v.sum()), different=int((v > 0).sum()), outside=int(v.sum() - inside),
                           share_outside=float(1 - inside / v.sum()),
                           **{f"share_2^{e}": float((v[pow(2, e, Q)] + v[-pow(2, e, Q)]) / v.sum()) for e in exponents_of(4, 8)},
                           share_in_the_high_digit=float(early["high_digit"][:, j].sum() / v.sum()),
                           both=int(early["both_signs"][:, j].sum()), lines_with_events=float(early["lines"][:, j].mean()),
                           lines_with_both_signs=float(early["both_signs"][:, j].mean())))
    all_missed = counts[f"case_{WIDE}_missed"][:, len(TIMES):]
    odd = np.arange(N) % 2 == 1
    other = ~np.isin(np.arange(N), [0, 128])
    for c, (a, b) in enumerate(CLASSES):
        wrong = early["wrong"][:, :, c].sum(axis=1)
        if not wrong.any():
            continue
        row = dict(K=class_name(a, b), wrong_outputs=int(wrong.sum()), uniform_law_at_first_K_times_q=float(Q * law[a]))
        for k, name in enumerate(("s0", "s128")):
            m, expected = early[f"missed_{k}"][:, :, c].sum(axis=1), float(early[f"values_{k}"][:, :, c].sum())
            p, lo, hi = (Q * v for v in rate(m, wrong))
            e_lo, e_hi = (Q * v for v in exact_interval(m.sum(), wrong.sum()))
            row.update({f"missed_by_{name}": int(m.sum()), f"{name}_times_q": p, f"lo_{name}": lo, f"hi_{name}": hi,
                        f"exact_lo_{name}": e_lo, f"exact_hi_{name}": e_hi,
                        f"law_of_the_values_{name}_times_q": Q * expected / int(wrong.sum())})
        missed = all_missed[:, :, c].sum(axis=1)
        for name, refs in (("odd", odd), ("other", other)):
            row[f"{name}_references_times_q"], row[f"lo_{name}"], row[f"hi_{name}"] = (
                Q * v for v in rate(missed[:, refs].sum(axis=1), wrong * refs.sum()))
        row["each"], row["each_times_q"] = missed.sum(axis=0), Q * missed.sum(axis=0) / wrong.sum()
        by_k.append(row)
        if a == 1 or b is None or b >= 150:                        # one event is never missed; above 149 the six times are not all
            continue
        n, m, v, li, own_n, own_m = (early[k][:, :LINES_AT, c].sum(axis=1) for k in
                                     ("wrong", "missed_0", "values_0", "lines_0", "own_wrong", "own_missed_0"))
        over_values, over_lines = rate(m, v), rate(m, li)
        pick = np.random.default_rng([INPUT_SEED, c]).integers(0, INSTANCES, (4000, INSTANCES))
        drawn = [x[pick].sum(axis=1) for x in (own_m, own_n, m, n)]
        lo_own, hi_own = np.quantile(drawn[0] / drawn[1] / (drawn[2] / drawn[3]), [0.025, 0.975])
        own = Q * own_m.sum() / own_n.sum()
        laws.append(dict(K=class_name(a, b), wrong_outputs=int(n.sum()), missed_by_s0=int(m.sum()),
                         s0_times_q=float(Q * m.sum() / n.sum()), law_of_the_values_times_q=float(Q * v.sum() / n.sum()),
                         count_over_law_of_the_values=over_values[0],
                         lo_values=over_values[1], hi_values=over_values[2], law_of_the_lines_times_q=float(Q * li.sum() / n.sum()),
                         count_over_law_of_the_lines=over_lines[0], lo_lines=over_lines[1], hi_lines=over_lines[2],
                         wrong_outputs_own_inputs=int(own_n.sum()), missed_by_s0_own_inputs=int(own_m.sum()),
                         s0_times_q_own_inputs=float(own), own_over_common_inputs=float(own / (Q * m.sum() / n.sum())),
                         lo_own=float(lo_own), hi_own=float(hi_own)))
    # over 2 to 149 events: misses, law of the lines and law of the values by instance
    many = [early[k][:, :LINES_AT, 1:11].sum(axis=(1, 2)) for k in ("missed_0", "lines_0", "values_0")]
    pooled = dict(missed=int(many[0].sum()), lines=float(many[1].sum()), over_lines=rate(many[0], many[1]),
                  over_values=rate(many[0], many[2]), one=float(early["lines_0"][:, :, 0].sum()))
    return values, by_k, laws, pooled


def my_tables(h, counts, early):
    T = {"seen_from_the_last_output": table_of_the_seen(h["seen"])}
    T["configurations"], T["by_time"], T["by_K"] = tables_a(counts, h["laws"])
    T["stages"], T["stages_by_events_seen"] = tables_b(counts)
    T["early_values"], T["early_by_K"], T["early_laws"], T["pooled"] = tables_early(counts, early, h["laws"][WIDE])
    T["law"] = h["laws"][WIDE]
    T["odd"] = counts[f"case_{WIDE}_missed"][:, len(TIMES):, 1, 1::2]
    return T


KEYS = {"seen_from_the_last_output": ["points_of_a_stage", "stage"], "configurations": ["case"], "by_time": ["case", "time_t0"],
        "by_K": ["case", "K"], "stages": ["points_of_a_stage", "device", "calibration", "time"],
        "stages_by_events_seen": ["points_of_a_stage", "events_seen"], "early_values": ["time_t0"], "early_by_K": ["K"],
        "early_laws": ["K"]}


def section_tables(rep, run, T):
    rep.say("G. the tables from the records")
    for name in TABLES + EARLY_TABLES:
        compare_table(rep, name, T[name], read_csv(run / f"{name}.csv"), KEYS[name])


# ---------------------------------------------------------------- H. gates
def section_gates(rep, run, log, T, counts):
    rep.say("H. the gates")
    rows, seen = T["configurations"], T["stages_by_events_seen"]
    every = all(np.array_equal(counts[stage_key(*c) + "missed"][..., 0], counts[stage_key(*c) + "wrong"][..., 0])
                and not counts[stage_key(*c) + "missed"][..., 1].any() for c in STAGE_CASES)
    none, one = (sum(r[f"wrong_{n}"] for r in seen if r["events_seen"] == k for n in ("s0", "s1_to_s3")) for k in ("0", "1"))
    gates = {"G1": (all(0.97 <= r["all_lo"] and r["all_hi"] <= 1.03 for r in rows), f"the 256 references together, {len(rows)} "
                    f"intervals from {min(r['all_lo'] for r in rows):.4f} to {max(r['all_hi'] for r in rows):.4f}"),
             "G2": (all(0.8 <= r["exact_lo"] and r["exact_hi"] <= 1.2 for r in rows), f"s_0, {len(rows)} exact intervals from "
                    f"{min(r['exact_lo'] for r in rows):.3f} to {max(r['exact_hi'] for r in rows):.3f}; "
                    f"{min(r['missed_by_s0'] for r in rows)} misses or more"),
             "G3": (every, f"in every instance and time: {none} without an event in sight all missed, {one} with one none missed")}
    in_config = {k.split("_")[0]: v for k, v in json.loads((run / "config.json").read_text())["gates"].items()}
    in_log = {a: b for a, b in re.findall(r"\] (G\d)_\w+: (\w+)$", log, re.M)}
    for k, (ok, numbers) in gates.items():
        rep.item(f"{k}: holds for my values, true in config.json and PASS in the log",
                 ok and in_config.get(k) is True and in_log.get(k) == "PASS",
                 f"{numbers}; config.json {in_config.get(k)}, log {in_log.get(k)}")
    second = json.loads((run / "config_early_values.json").read_text())["gates"]
    rep.item("the configurations and the log have these gates and R0 of the second part, and no other",
             set(in_config) == set(in_log) == set(gates) and second == {"R0_same_as_the_records": True}, f"second part {second}")
    return all(ok for ok, _ in gates.values())


# ---------------------------------------------------------------- I. the Record
NUM = r"-?\d+(?:\.\d+)?(?:e[+-]?\d+)?"
MASKED = r"\b(?:E\d+(?:\.\d+)?|G\d|R\d|s_\d+|t0|hermes\d)\b"        # names with a digit are no numbers


class Bound(float):
    """A number that the Record gives as a limit: my value rounded up to the digits shown."""


def printed(text, value):
    if isinstance(value, Bound):
        unit = 10.0 ** -len(text.partition(".")[2])
        return float(value) <= float(text) * (1 + 1e-9) and float(text) - float(value) < unit
    return cell_equals(text, value)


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
    """What differs between numbers of the Record and my values."""
    if len(tokens) != len(mine):
        return [f"'{' '.join(tokens)}' against {len(mine)} values"]
    return [f"{t} against {v:.6g}" for t, v in zip(tokens, mine) if not printed(t, v)]


def rows_of_the_record(T):
    """For both tables of the Record: the first words of the header and the rows with my values."""
    names = [n for n in NAMES if not n.startswith("drift")]
    names += ["2-bit cells, 1-bit digits, drift spread x 2", "the same, x 4", "the same, x 8"]
    first = {name: [[100 * r["events_outside"]], [r["missed_by_s0"]], [r["s0_times_q"]], [r["exact_lo"], r["exact_hi"]],
                    [r["all_references_times_q"], r["all_lo"], r["all_hi"]]] for name, r in zip(names, T["configurations"])}
    laws, second = {r["K"]: r for r in T["early_laws"]}, {}
    for r in T["early_by_K"]:
        by_lines = laws.get(r["K"])
        second[r["K"]] = [[r["wrong_outputs"]], [r["s0_times_q"], r["exact_lo_s0"], r["exact_hi_s0"]],
                          [r["uniform_law_at_first_K_times_q"]], [r["law_of_the_values_s0_times_q"]],
                          [by_lines["law_of_the_lines_times_q"]] if by_lines else [T["pooled"]["one"]] if r["K"] == "1" else [],
                          [by_lines[k] for k in ("count_over_law_of_the_lines", "lo_lines", "hi_lines")] if by_lines else [],
                          [r["odd_references_times_q"], r["lo_odd"], r["hi_odd"]]]
    return [(("configuration", "events outside the alphabet", "missed by s_0"), first),
            (("events K", "wrong outputs", "s_0, times q"), second)]


def section_record(rep, protocol, sentences, T):
    """R4: tables of the Record cell by cell, its sentences from my values, and nothing left over."""
    rep.say("I. the Record (R4)")
    record = protocol.split("## Record", 1)[1]
    known, tables = rows_of_the_record(T), record_tables(record)
    rep.item("the Record has its two tables", [t[0][:3] for t in tables] == [list(k[0]) for k in known], f"{len(tables)} found")
    for (header, rows), (_, mine) in zip(tables, known):
        bad, cells = [], 0
        if [r[0] for r in rows] != list(mine):
            bad.append(f"rows {[r[0] for r in rows]}")
        for row in rows:
            for text, values in zip(row[1:], mine.get(row[0], [])):
                cells += 1
                bad += [f"row {row[0]}: {v}" for v in faults(re.findall(NUM, text), values)]
        rep.item(f"table of the Record '{' | '.join(header[:3])} ...'", rows and not bad and cells == (len(header) - 1) * len(rows),
                 f"{len(rows)} rows, {cells} cells, {len(bad)} differ" + ("; " + "; ".join(bad[:6]) if bad else ""))

    def mask(text):
        return re.sub(MASKED, lambda m: "#" * len(m.group(0)), joined(text))
    plain = joined("\n".join(v for v in record.splitlines() if not v.strip().startswith("|")))
    prose = mask(plain)
    left = np.ones(len(prose), bool)
    for label, template, values, holds, why in sentences:
        template = mask(template)
        m = re.search(re.escape(template).replace(r"\{\}", f"({NUM})"), prose)
        if not m:
            at = next((prose.find(template[:n]) for n in (60, 40, 25, 12) if template[:n] in prose and "{" not in template[:n]), -1)
            rep.item(f"Record, {label}", False, "the sentence is not in the Record as I state it" + (f"; my values: {why}" if why else "")
                     + (f"; it reads '{plain[at:at + 240]} ...'" if at >= 0 else ""))
            continue
        left[m.start():m.end()] = False
        bad = faults(m.groups(), values)
        if not holds:
            bad.append("the statement does not hold for my values" + (f": {why}" if why else ""))
        shown = " (" + ", ".join(m.groups()) + ")" if values else ""
        rep.item(f"Record, {label}", not bad, f"{len(values)} numbers{shown}" + ("; " + "; ".join(bad) if bad else ""))
    for m in re.finditer(r"`[^`]*`", prose):                       # names of files; the run names are in the first sentence
        left[m.start():m.end()] = False
    rest = [plain[max(0, m.start() - 40):m.end() + 15] for m in re.finditer(NUM, prose) if left[m.start():m.end()].any()]
    rep.item("Record: every other number traces to a table, the records or the log", not rest,
             f"{len(rest)} left" + (": '" + "' | '".join(rest[:20]) + "'" if rest else ""))
    if "R3 and R4" in plain:
        rep.item("Record: it says that R3 and R4 PASS on every item, which every item above supports", not rep.failed,
                 f"{rep.passed} PASS, {len(rep.failed)} FAIL before this one")


def E25_1_eight_rows():
    """What E25.1 has on arrays of 8 rows: the zero sums of the references 0 to 3 over all cases, the cases in which
    s_1 or s_3 misses most, and s_1 of `pcmlike` with the population calibration after one day."""
    run = ROOT / "results" / "E25.1" / E25_1_RUN
    every = [int(r["zero_with_events"]) for r in read_csv(run / "references.csv") if r["rows"] == "8"]
    cases = [r for r in read_csv(run / "cases.csv") if r["rows"] == "8" and r["miss_s0_times_q"]]
    rates = [[float(r[f"miss_s{k}_times_q"]) for k in range(4)] for r in cases]
    rates = [v for v in rates if max(v) > 0]
    one = next(r for r in cases if (r["device"], r["calibration"], r["time"]) == ("pcmlike", "population", "1 day"))
    return dict(all=every, cases=len(rates), weakest=sum(max(v[1], v[3]) == max(v) for v in rates),
                one=[float(one[k]) for k in ("miss_s1_times_q", "lo_s1", "hi_s1")])


def record_statements(run, logs, T, gates_hold):
    """Every sentence of the Record with a number, in its order: a label, the text with {} for every number that
    I compute, my values for them, whether what the sentence says besides holds, and the numbers behind that."""
    conf, times = T["configurations"], {(r["case"], r["time_t0"]): r for r in T["by_time"]}
    k_rows, early = {(r["case"], r["K"]): r for r in T["by_K"]}, {r["K"]: r for r in T["early_by_K"]}
    seen = {(r["points_of_a_stage"], r["stage"]): r for r in T["seen_from_the_last_output"]}
    sight = {r["events_seen"]: r for r in T["stages_by_events_seen"] if r["points_of_a_stage"] == 16}
    stages = {(r["points_of_a_stage"], r["device"], r["calibration"], r["time"]): r for r in T["stages"]}
    wide, out = NAMES[WIDE], []

    def say(label, text, *values, holds=True, why=""):
        out.append((label, text, list(values), bool(holds), why))

    def with_interval(r, name=None, ends=("exact_lo", "exact_hi")):
        """Rate and interval of a row, in units of 1/q; `name` where the row holds several references."""
        keys = (f"{name}_times_q", *(f"{e}_{name}" for e in ends)) if name else ("s0_times_q", *ends)
        return [r[k] for k in keys]

    def contains(v):
        return v[1] <= 1 <= v[2]

    def shown(v):
        return f"{v[0]:.2f}/q ({v[1]:.2f} to {v[2]:.2f})"
    clock = [re.findall(r"^\[\S+ (\d\d:\d\d):\d\d JST\]", p.read_text(), re.M) for p in logs]
    r0 = [v for p in logs for v in p.read_text().splitlines() if "] R0 " in v]
    say("the run", f"Run `{run.name}` ({clock[0][0]} to {clock[0][-1]} JST; the second part {clock[1][0]} to "
        f"{clock[1][-1]}): tables in `results/{EXP}/{run.name}/`, logs `logs/{EXP}/{EXP}_{run.name}.log` and "
        f"`logs/{EXP}/{EXP}_{run.name}_early_values.log`. R0 and G1 to G3 PASS; the second part finds the events, wrong outputs and "
        "misses of the records again.", holds=gates_hold and len(r0) == 10 and all(v.endswith(": True") for v in r0))

    # every configuration by itself
    every = [[r["all_references_times_q"], r["all_lo"], r["all_hi"]] for r in conf]
    say("every configuration at the common times", "At 25, 63 and 250 t0 every configuration misses at 1/q by itself "
        "(`configurations.csv`, {} wrong outputs each; the transform with the fewest events has {}, {}, {}, {}, {}, {}, {} and {} of them, "
        "in the order of the table):", conf[0]["wrong_outputs"], *(r["smallest_K"] for r in conf),
        holds=all(contains(with_interval(r)) and contains(e) and r["wrong_outputs"] == conf[0]["wrong_outputs"]
                  for r, e in zip(conf, every)))
    away, together = max(abs(r["s0_times_q"] - 1) for r in conf), max(abs(e[0] - 1) for e in every)
    widest = max(abs(r[k] - 1) for r in conf for k in ("exact_lo", "exact_hi"))
    spread, outside = [r["spread_of_the_references"] for r in conf], [r["events_outside"] for r in conf]
    common = [times[c, t] for c in NAMES for t in TIMES]
    say("the eight configurations", "The counts of s_0 are within {} % of 1/q and their exact intervals within {} %. The 256 references "
        "together are within {} %; they narrow the rate of a reference on average, not that of s_0, and their rates scatter as counts at "
        "1/q would ({} to {} against {}). It holds with {} % of the events outside the alphabet as with none. By time (`by_time.csv`, {} "
        "cases) all exact intervals of s_0 contain 1/q.", Bound(100 * away), Bound(100 * widest), Bound(100 * together), min(spread),
        max(spread), conf[0]["spread_expected"], 100 * max(outside), len(common),
        holds=min(outside) < 1e-8 and all(contains(with_interval(r)) for r in common))     # one event of more than 10^9 counts as none

    # few events, cells of 4 bits with digits of 8
    values, laws, equal = {r["time_t0"]: r for r in T["early_values"]}, {r["K"]: r for r in T["early_laws"]}, T["law"]
    at100, late = early["100-149"], [early[k] for k in ("150-299", "300-999")]
    closed = {k: early[k]["uniform_law_at_first_K_times_q"] for k in laws}
    over_equal = [laws[k]["s0_times_q"] / v for k, v in closed.items() if v > 1e-9]
    say("few events", "With few events s_0 misses more than the closed form says, for cells of 4 bits with digits of 8 (times of 1.005 to "
        "1.05 t0; E19.1 has early times of four other geometries, for s_0 only). All events are inside the alphabet up to 1.008 t0, and "
        "all but {} of {} million at 1.01 t0, so this is a limit of the closed form with equal values, not of the alphabet: from 2 to "
        "149 events the count is {} to {} times that law in every class where the law is not zero, and at 100 to 149 events, where the "
        "law is at {}/q, s_0 is at {}/q (`early_by_K.csv`, `early_laws.csv`):", values[1.01]["outside"], values[1.01]["events"] / 1e6,
        min(over_equal), max(over_equal), closed["100-149"], at100["s0_times_q"],
        holds=[r["outside"] == 0 for r in values.values()] == [t <= 1.008 for t in EARLY]
        and [k for k, v in closed.items() if v < 1e-9] == ["3-5"],
        why="events outside the alphabet by time " + ", ".join(
            f"{r['outside']} of {r['events']} at {t}" for t, r in list(values.items())[3:6]))
    n, m = (sum(r[k] for r in late) for k in ("wrong_outputs", "missed_by_s0"))
    beyond, second = [Q * m / n, *(Q * v for v in exact_interval(m, n))], times[wide, 1.02]
    say("150 events and more", "The third column has the exact interval; the closed form is taken at the first K of the class (at K = 3 no "
        "three values cancel, at K = 4 it is {}/q); the last column has the 128 references with odd r together. At 150 to 999 events s_0 "
        "is at {}/q ({} to {}), and at 1.02 t0, where every transform has {} events or more, at {}/q ({} to {}).", Q * equal[4], *beyond,
        second["smallest_K"], *with_interval(second), holds=equal[3] < 1e-15)
    pooled = T["pooled"]
    say("the law of the lines", "The law of the lines gives the count: {} ({} to {}) of it over 2 to 149 events, {} misses against {} "
        "(`records/early_values.npz`), and in every class its interval contains 1.", *pooled["over_lines"], pooled["missed"],
        pooled["lines"],
        holds=all(r["lo_lines"] <= 1 <= r["hi_lines"] for r in laws.values()) and len(laws) == 10)
    say("the values and the lines", "Two things raise the misses over the closed form. The values: up to 1.008 t0 every event is one of "
        "1, 2^4 and 2^8 with either sign (`early_values.csv`), six values and not the twelve of the alphabet, which gives {}/q at two "
        "events. And the lines: few of them are wrong, {} of {} at 1.005 t0 and {} at 1.01 t0, each once at most and, up to 1.006 t0, "
        "always with the same sign, so that K events are not K draws from all values; without this the count is {} times the law ({} to "
        "{}).",
        early["2"]["law_of_the_values_s0_times_q"], values[1.005]["lines_with_events"], N * count_of(4) * count_of(8),
        values[1.01]["lines_with_events"], *pooled["over_values"],
        holds=[r["different"] == 6 and sum(r[f"share_2^{e}"] for e in (0, 4, 8)) > 1 - 1e-12 for r in values.values()]
        == [t <= 1.008 for t in EARLY] and len(alphabet_of(4, 8)) == 12
        and [r["both"] == 0 for r in values.values()] == [t <= 1.006 for t in EARLY])
    own = {k: [r[v] for v in ("own_over_common_inputs", "lo_own", "hi_own")] for k, r in laws.items()}
    change = max(abs(r["wrong_outputs_own_inputs"] / r["wrong_outputs"] - 1) for r in laws.values())
    say("inputs of its own", "What the lines have in common changes the law of K but not, within these intervals, the misses at a given K: "
        "with inputs of its own for every line s_0 misses {} ({} to {}) of the counted rate at two events, and every interval contains 1; "
        "from 75 events on they are wide ({} to {} and {} to {}). On arrays of 4 and 8 rows it does matter (E25.1, E25.2).", *own["2"],
        *own["75-99"][1:], *own["100-149"][1:], holds=all(v[1] <= 1 <= v[2] for v in own.values()) and change > 0.1)

    # the references
    def of(k, *refs):
        return float(early[k]["each_times_q"][list(refs)].mean())
    v, eight = np.array([pow(2, e, Q) * s % Q for e in (0, 4, 8) for s in (1, -1)]), E25_1_eight_rows()
    # values a, b on the outputs i and i + d + 1 that a reference with odd r misses
    pairs = {tuple(map(tuple, np.argwhere((v[:, None, None] + v[None, :, None] * REFERENCES[r][None, None, 1:]) % Q == 0)))
             for r in range(1, N, 2)}
    alike = pairs == {tuple((k, k, 127) for k in range(6))}
    single = [r for r in T["early_by_K"] if r["K"] == "2"][0]["each"]
    four = next(r for r in T["stages_by_events_seen"] if (r["points_of_a_stage"], r["events_seen"]) == (4, "2"))
    say("the references", "In this array the references with few different factors are the weak ones. At two events s_128 misses {}/q, "
        "s_64 and s_192 miss {}/q, those at odd multiples of 32 miss {}/q, s_2 {}/q, and every reference with odd r, among them s_1 and "
        "s_3, {}/q: the same {} transforms for all {} of them, two equal values on outputs 128 apart, which no reference with odd r sees. "
        "From about six events on the references with odd r are at 1/q. This is no ranking of the references for other arrays: in stages "
        "of 4 points on fitted devices s_0 misses none of {} wrong transforms with two events in sight, and on single arrays of 8 rows "
        "E25.1 finds s_1 and s_3 the weakest in one case, `pcmlike` with the population calibration after one day ({}/q, {} to {}), and "
        "s_0 over all cases together. No single reference is at 1/q with few events in general.",
        early["2"]["s128_times_q"], of("2", 64, 192), of("2", 32, 96, 160, 224), of("2", 2),
        early["2"]["odd_references_times_q"], int(single[1]), len(single[1::2]), four["wrong_s0"], *eight["one"],
        holds=alike and (T["odd"] == T["odd"][..., :1]).all() and all(r["lo_odd"] <= 1 <= r["hi_odd"] for r in T["early_by_K"][3:])
        and four["missed_s0"] == 0 and eight["weakest"] == 1 and eight["all"][0] == max(eight["all"])
        and [values[t]["different"] for t in EARLY if times[wide, t]["smallest_K"] <= 2] == [6, 6, 6],
        why=f"E25.1 on 8 rows, zero sums of s_0 to s_3 over all cases {eight['all']}; s_1 or s_3 the weakest in {eight['weakest']} of "
        f"{eight['cases']} cases with misses")

    # a transform in stages
    first, two, sees = seen[16, "1"], seen[2, "1"], seen_by_unit_errors(16, N)[0] != 0
    enough = np.flatnonzero(np.logical_or.accumulate(sees).all(axis=1))[0] + 1     # references 0, 1, ... until every output is seen
    say("what a reference sees", "A check at the last output does not cover a transform in stages (`seen_from_the_last_output.csv`, "
        "exact). Of the {} outputs of the first of two stages of 16 points a reference sees {}, three see {} and four {}; all would take "
        "{} references. Of the first of eight stages of 2 points a reference sees {} and four see {}. A wrong value on an output out of "
        "sight never reaches the syndrome, whatever it is.", first["outputs"], first["seen_by_s0"], first["seen_by_three"],
        first["seen_by_four"], int(enough), two["seen_by_s0"], two["seen_by_four"],
        holds=all(r[f"seen_by_s{k}"] == r["seen_by_s0"] for r in (first, two) for k in range(4)) and len(set(sees.sum(axis=1))) == 1
        and enough * sees[0].sum() == N)                           # each sees the same number, so fewer cannot cover all
    a, b = (stages[16, "hermes2", "per line", t] for t in ("0", "1 year"))
    say("the misses of hermes2", "On fitted devices this is nearly all of the misses of three and four references (`stages.csv`, two "
        "stages of 16 points). With every line calibrated by itself `hermes2` has {} events per transform at the first read and {} after "
        "one year, and s_0 misses {} % of the wrong transforms and {} %; three references miss {} % and {} %, four {} % and {} %.",
        a["mean_K"], b["mean_K"],
        *(100 * r[k] for k in ("missed_by_s0", "missed_by_three", "missed_by_four") for r in (a, b)),
        holds=all(sum(r[f"hidden_{k}"] for r in T["stages"]) > 0.99 * sum(r[f"count_{k}"] for r in T["stages"]) for k in ("three", "four")))
    sixteen, four = ([r for r in T["stages"] if r["points_of_a_stage"] == k] for k in RADICES)

    def total(rows, k):
        return sum(r[k] for r in rows)
    say("three and four references", "Over all cases three references miss {} of {} wrong transforms, and in {} of these no reference "
        "sees any event; for four {} and {}.",
        *(total(sixteen, k) for k in ("count_three", "wrong_outputs", "hidden_three", "count_four", "hidden_four")))
    many = [r for r in sixteen if r["mean_K"] > 50]
    worst = max(many, key=lambda r: r["missed_by_s0"])
    say("many events", "In the {} cases with more than 50 events per transform on average neither three nor four references miss any, "
        "and s_0 misses at most {} in 10 000.", len(many), Bound(1e4 * worst["missed_by_s0"]),
        holds=total(many, "count_three") == total(many, "count_four") == 0, why=f"{worst['count_s0']} of {worst['wrong_outputs']} for "
        f"{worst['device']}, {worst['calibration']}, {worst['time']}")
    say("four stages of 4 points", "In four stages of 4 points the misses are {} and {} of {}, all with no event in sight.",
        total(four, "count_three"), total(four, "count_four"), total(four, "wrong_outputs"),
        holds=all(total(four, f"count_{k}") == total(four, f"hidden_{k}") for k in ("three", "four")))
    none, one = (sight[k]["wrong_s0"] + sight[k]["wrong_s1_to_s3"] for k in ("0", "1"))
    names, tail = ("s0", "s1_to_s3"), ("10-19", "20-49", "50 and more")
    below = next(r for r in T["stages_by_events_seen"] if (r["points_of_a_stage"], r["events_seen"]) == (4, "20-49"))
    rows = [(r["points_of_a_stage"], r["events_seen"], name, contains(with_interval(r, name))) for r in T["stages_by_events_seen"]
            if r["events_seen"] in tail for name in names]
    off, chance = [r[:3] for r in rows if not r[3]], 1 - 0.95 ** len(rows) - len(rows) * 0.05 * 0.95 ** (len(rows) - 1)
    alone = {k: sight["50 and more"][f"alone_{k}"] for k in range(4)}
    say("by the events in sight", "By the number of events that it sees a reference is a check like any other "
        "(`stages_by_events_seen.csv`): counted for each of s_0 to s_3 in stages of 16 points, it misses all {} wrong transforms in "
        "which it sees none and none of the {} in which it sees one. With two in sight s_0 misses {}/q ({} to {}), s_1 to s_3 {}/q ({} "
        "to {}); with 6 to 9 s_0 is still at {}/q ({} to {}). With 50 and more s_0 is at {}/q ({} to {}) and s_1 to s_3 at {}/q ({} to "
        "{}); of the three alone only s_2 excludes 1/q, {}/q ({} to {}), s_1 is at {}/q and s_3 at {}/q. In stages of 4 points one class "
        "lies below, {}/q ({} to {}) with 20 to 49 in sight. Both are compatible with chance among the intervals of these classes; s_2 "
        "alone is {} standard deviations from 1/q, and no run with other seeds was made.", none, one,
        *(v for name in names for v in with_interval(sight["2"], name)), *with_interval(sight["6-9"], "s0"),
        *(v for name in names for v in with_interval(sight["50 and more"], name)), *alone[2], alone[1][0], alone[3][0],
        *with_interval(below, "s1_to_s3"), (alone[2][0] - 1) * math.sqrt(sight["50 and more"]["wrong_s0"] / Q),
        holds=off == [(16, "50 and more", "s1_to_s3"), (4, "20-49", "s1_to_s3")] and chance > 0.05     # two of these intervals or more
        and none == sight["0"]["missed_s0"] + sight["0"]["missed_s1_to_s3"]
        and [contains(alone[k]) for k in (1, 2, 3)] == [True, False, True]
        and sight["1"]["missed_s0"] == sight["1"]["missed_s1_to_s3"] == 0,
        why="with 50 and more in sight the misses over the number at 1/q are " + ", ".join(
            f"{(alone[k][0] - 1) * sight['50 and more']['wrong_s0'] / Q:.0f} of s_{k}" for k in (1, 2, 3)))
    say("what this says", "What this says: 1/q is a measured rate for these eight configurations at the three times of the first table. It "
        "is not a bound for few events; there the values, the lines that give them and the reference decide, and the law of the lines "
        "gives the rate. A transform in stages needs the check in every stage, as E29 has it.",
        holds=all(contains(with_interval(r)) for r in conf) and at100["exact_lo_s0"] > 1)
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


def selftest(folder, run, logs, h, counts, early):
    """Every planted error is made in a fresh copy of the run, its logs, the protocol or the records, and has to
    make items fail that pass without it."""
    rep = Report()
    rep.say(f"{EXP} self-test of the independent check, copies of {run.name}")

    def results(name, change=None, records=None):
        base = folder / name
        shutil.rmtree(base, ignore_errors=True)
        copy = base / run.name
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns("partial", "records"))
        own = [base / p.name for p in logs]
        for a, b in zip(logs, own):
            shutil.copy(a, b)
        protocol = base / "protocol.md"
        shutil.copy(ROOT / PROTOCOL, protocol)
        c, e = counts, early
        if records:
            c, e = ({k: v.copy() for k, v in z.items()} for z in (counts, early))
            records(c, e)
        if change:
            change(copy, own, protocol)
        q = Report(quiet=True)
        compare(q, copy, own, protocol, h, c, e)
        return q
    clean = results("unchanged")
    before = {v for v in clean.lines if v.startswith("FAIL")}
    rep.item("the unchanged copy: items that fail also in the run itself, not counted below", True,
             f"{clean.passed} PASS, {len(clean.failed)} FAIL {clean.failed or ''}".strip())

    def planted(name, text, **how):
        q = results(name, **how)
        new = [v[6:] for v in q.lines if v.startswith("FAIL") and v not in before]
        rep.item(f"planted: {text}", new, f"{len(new)} items fail: " + " | ".join(v[:110] for v in new[:4])
                 + (" | ..." if len(new) > 4 else "") if new else "not caught")

    def exchange(c, _):
        case, k, j = SAMPLE[1]
        m = c[f"case_{case}_missed"][k, j]
        m[:, [1, 255]] = m[:, [255, 1]]

    def shift_seen(c, _):
        device, how, r, k = stage_sample(counts)[2 * STAGE_CASES.index(("hermes2", 1, 16))]
        for name in ("wrong", "missed"):
            v = c[stage_key(device, how, r) + name][k, 0, 0]
            v[2] += v[0] // 2
            v[0] -= v[0] // 2

    def one_law(_, e):
        e["lines_0"][EARLY_SAMPLE[3], 1, 1:4] *= 1.02

    def one_input(c, _):
        c[f"case_{WIDE}_smallest_K"][9, 6] += 1
    planted("a_seen", "a reference sees 17 of the 256 outputs of the first of two stages", change=lambda c, *_: edit_cell(
        c / "seen_from_the_last_output.csv", {"points_of_a_stage": "16", "stage": "1"}, "seen_by_s2", "17"))
    planted("b_count", "one miss of s_0 more at 15 to 19 events in by_K.csv", change=lambda c, *_: edit_cell(
        c / "by_K.csv", {"case": NAMES[WIDE], "K": "15-19"}, "missed_by_s0", "362"))
    planted("c_interval", "the exact interval in place of the one over the instances in by_time.csv", change=lambda c, *_: edit_cell(
        c / "by_time.csv", {"case": NAMES[0], "time_t0": "250"}, "lo", "0.695"))
    planted("d_law", "the closed form at 75 events with one digit changed", change=lambda c, *_: edit_cell(
        c / "early_by_K.csv", {"K": "75-99"}, "uniform_law_at_first_K_times_q", "1.093"))
    planted("e_gate", "G2 false in config.json", change=lambda c, *_: edit(
        c / "config.json", '"G2_s0_of_every_configuration_at_1_over_q": true', '"G2_s0_of_every_configuration_at_1_over_q": false'))
    planted("f_references", "the misses of the references 1 and 255 exchanged in the records of one instance and time", records=exchange)
    planted("g_seen", "half of the wrong transforms out of sight of s_0 counted with two events in sight, one instance", records=shift_seen)
    planted("h_lines", "the law of the lines of one instance at 1.006 t0 two percent too high in the records", records=one_law)
    planted("i_own", "lower end of the interval for inputs of its own at two events from the draws of another generator",
            change=lambda c, *_: edit_cell(c / "early_laws.csv", {"K": "2"}, "lo_own", "0.9646"))
    planted("i_events", "the smallest number of events of one instance one too high in the records", records=one_input)
    planted("j_record", "a number of a sentence of the Record changed", change=lambda c, l, p: edit(p, "52 742", "52 724"))
    planted("k_table", "two digits of a cell of the Record exchanged", change=lambda c, l, p: edit(p, "| 118 588 |", "| 118 858 |"))
    planted("l_sentence", "a sentence with a number of no origin added to the Record", change=lambda c, l, p: p.write_text(
        p.read_text() + "\n- The largest ratio over the instances is 7.31.\n"))
    planted("m_log", "one cell of a table of the log changed", change=lambda c, l, p: edit(
        l[0], "3145728           385", "3145728           386"))
    rep.total()
    return 0 if not rep.failed else 1


# ---------------------------------------------------------------- main
def compare(rep, run, logs, protocol, h, counts, early):
    section_run(rep, run, logs)
    section_seen(rep, h["seen"])
    section_rebuilt(rep, h, counts, early)
    section_records(rep, counts, early)
    T = my_tables(h, counts, early)
    section_tables(rep, run, T)
    passed = section_gates(rep, run, logs[0].read_text(), T, counts)
    section_record(rep, protocol.read_text(), record_statements(run, logs, T, passed), T)


def main():
    ap = argparse.ArgumentParser(description="Independent check of E19.2 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E19.2/<run>")
    ap.add_argument("--cache", help="directory for my rebuilt instances")
    ap.add_argument("--selftest", metavar="DIR", help="plant errors in copies under DIR; nothing is written into the run")
    args = ap.parse_args()
    run = Path(args.run).resolve()
    logs = [ROOT / "logs" / EXP / f"{EXP}_{run.name}{end}.log" for end in ("", "_early_values")]
    counts, early = load_records(run)
    h = heavy(counts, early, args.cache)
    if args.selftest:
        return selftest(Path(args.selftest), run, logs, h, counts, early)
    rep = Report()
    rep.say(f"{EXP} independent check of {run.name}")
    compare(rep, run, logs, ROOT / PROTOCOL, h, counts, early)
    rep.total()
    (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n", encoding="utf-8")
    return 0 if not rep.failed else 1


if __name__ == "__main__":
    sys.exit(main())
