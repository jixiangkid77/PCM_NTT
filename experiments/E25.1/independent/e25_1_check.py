#!/usr/bin/env python3
"""Independent check of E25.1 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E25.1, with the protocol of E25 for the transforms. The
deviations of the cells come from the functions of E25 (`calibration`, `deviations`), because the
instances are those of E25; from src/pcm_ntt I import the transform matrix, the alphabet and the
intervals. The events, the sums and the five laws are mine. src/pcm_ntt/digit_law.py and the script
of the experiment are new in this experiment, and I do not import them. Run it from the top of the
repository:

    python3 -B experiments/E25.1/independent/e25_1_check.py --run results/E25.1/<run>

It writes <run>/independent_check.txt: one line per item, PASS or FAIL with the numbers, and the
total. `--selftest DIR` plants errors in copies under DIR and shows that the items catch them; it
writes nothing into the run. `--cache DIR` keeps my long computations for a second start.

What I check:
 A. the run: the numbers of the plan, the hashes of the code, the tables of the log against the csv
    files;
 B. the records: instances of every case built again from their seeds. The sum of a line comes from
    two tables with the sums over the lower and the upper half of the inputs, not from a product of
    matrices; K, the four sums s_r, the errors of the rows and the pairs by position follow from the
    levels. All instances against the records of E25, and the records against each other;
 C. the laws in the space of the sums, without characters. Laws 1 and 2: the distribution of the sum
    of j draws, one draw after the other. Law 3: the joint law of K and the sum, decision after
    decision; each decision has one factor over its levels, so that it is wrong once at most. Law 4:
    the joint law of min(K, 17) and the sum, digit after digit. For 4 and 8 rows every bit pattern
    shifts the law (a direct convolution); for 16 rows the values are convolved as sequences of
    integers and folded at q; for 32 rows I draw patterns of my own and compare within the spread of
    my blocks. Law 5: for 4 rows I list all 15^4 patterns of the high bits; for 8 rows I group the
    pairs of digits (9, 10) and (11, 12) by the inputs that have both bits one and add the groups that
    share no input. This is exact and has no terms with a minus sign. By the number of events on 4 rows;
 D. every row and column of the four tables from the records;
 E. the gates;
 F. why law 4 is above the count on 4 rows: transforms simulated with 13 independent bits against law
    4, and with inputs below q against law 5; and the zero sums of law 4 that no input can give;
 G. the Record: every sentence with its wording, its numbers from my values and what its words claim
    (only, no, most, at most, every); no number may be left over.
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

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "experiments" / "E25")]

import E25_measured_devices as devices  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.transform import stage_matrix  # noqa: E402

PROTOCOL = "experiments/E25.1/E25_1_protocol.md"
E25_RECORDS = "results/E25/20261225_0414/records/cases.npz"
E25_EVENTS = "results/E25/20261225_0414/events.csv"
GEOMETRIES = "results/E7/20261224_2201/geometries.csv"
Q, BITS, N, TOP = 7681, 13, 256, 17                       # TOP: the class of 17 events and more
MODELS, ROWS = ["hermes1", "hermes2", "pcmlike"], [4, 8, 16, 32]
CALIBRATIONS = [("two-point, population", "population"), ("two-point, per line", "per line")]
TIMES = ["0", "1 h", "1 day", "30 days", "1 year"]
PARTS = {"B": (128, 2048), "C": (1536, 1024)}
CASES = [("B", m, n, c) for c in (0, 1) for m in MODELS for n in ROWS] + [
    ("C", "hermes1", 4, 0), ("C", "hermes2", 8, 0), ("C", "pcmlike", 16, 0)]
CLASSES = [(2, 2), (3, 3), (4, 8), (9, 16), (2, 16), (17, None), (2, None)]
LAWS = [("uniform", "by_uniform"), ("mass", "by_mass"), ("decisions", "by_decisions"), ("digit", "by_digit")]
LAW_TO, SMALLEST_LAW, G2_LAW, TOLERANCE = 50, 5, 100, 0.1
TABLES = ["by_count", "cases", "pairs", "references"]
ONE = np.array([np.count_nonzero(np.arange(Q) >> d & 1) / Q for d in range(BITS)])       # P(bit d of an input is one)
MY_SEED, PATTERNS, BLOCKS = 251901, 16384, 8
SIMULATED = 4_000_000                                      # transforms for each instance of section F
INTERVALS = re.compile(r"(lo|hi)(_s\d)?$")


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


def cell_equals(text, value, slack=1e-6):
    """The printed cell is my value rounded to the digits it shows."""
    if value is None or isinstance(value, str):
        return text == (value or "")
    if not re.fullmatch(r"-?\d+(\.\d+)?([eE][+-]?\d+)?", text):
        return False
    if isinstance(value, (int, np.integer)):
        return re.fullmatch(r"-?\d+", text) is not None and int(text) == int(value)
    mantissa, _, power = text.lower().partition("e")
    unit = 10.0 ** (int(power or 0) - len(mantissa.partition(".")[2]))
    return abs(float(text) - float(value)) <= 0.5 * unit * (1 + 1e-6) + slack * abs(float(value))


def compare_table(rep, name, mine, theirs, keys):
    if len(mine) != len(theirs):
        return rep.item(f"{name}: rows", False, f"mine {len(mine)}, theirs {len(theirs)}")
    columns = list(theirs[0])
    known = [c for c in columns if c in mine[0]]
    for title, cols in (("counts, shares and laws", [c for c in known if not INTERVALS.search(c.split("_s")[0])]),
                        ("intervals", [c for c in known if INTERVALS.search(c.split("_s")[0])])):
        bad = []
        for a, b in zip(mine, theirs):
            for c in cols:
                if not cell_equals(b[c], a[c]):
                    shown = f"{a[c]:.6g}" if isinstance(a[c], float) else a[c]
                    bad.append(f"{'/'.join(str(b[k]) for k in keys)} {c}: mine {shown}, theirs {b[c] or 'blank'}")
        rep.item(f"{name}: {title}", cols and not bad,
                 f"{len(mine)} rows, {len(cols)} columns ({', '.join(cols)}), {len(mine) * len(cols)} cells, "
                 f"{len(bad)} differ" + ("; " + "; ".join(bad[:8]) if bad else ""))
    missing = [c for c in columns if c not in mine[0]]
    rep.item(f"{name}: every column is recounted", not missing, f"{len(columns)} columns"
             + (f", not covered: {missing}" if missing else ""))


# ---------------------------------------------------------------- the array
def case_name(c):
    return f"{c[0]} {c[1]} {c[2]} rows {CALIBRATIONS[c[3]][1]}"


_calibrated = {}


def cells(case, k):
    """Deviations of the cells in levels [time][slice] of instance k, and the generator, which gives
    the inputs next. Both come from E25."""
    part, name, n, how = case
    if name not in _calibrated:
        _calibrated[name] = devices.calibration(name, 1)
    W = stage_matrix(n, Q, devices.OMEGA, N)
    array = type("Array", (), {"slices": [(W >> s) & 1 for s in range(BITS)]})
    rng = np.random.default_rng([devices.C.SEED, MODELS.index(name), 1, n, "ABC".index(part), k])
    return devices.deviations(array, name, 1, _calibrated[name], rng, CALIBRATIONS[how][0], None), rng


def weights_of_references(n):
    w = pow(devices.OMEGA, N // n, Q)
    return np.array([[pow(w, (-r * i) % n, Q) for i in range(n)] for r in range(4)], dtype=np.int64)


def subset_sums(D):
    """Sum of every line (row of D) over the inputs in every set b, b from 0 to 2^n - 1."""
    R = np.zeros((len(D), 1))
    for i in range(D.shape[1]):
        R = np.concatenate([R, R + D[:, i:i + 1]], axis=1)
    return R


def levels(R):
    """Wrong levels of the converter: an exact sum plus R is read as the next integer."""
    return np.where(np.abs(R) > 0.5, np.rint(R), 0).astype(np.int8)


def bits_of(x):
    """[digit, input, transform] bits of the inputs."""
    return np.array([x >> d & 1 for d in range(BITS)])


def count_transforms(D, rng, batch):
    """The counts of one instance and time over the transforms of the generator."""
    n = len(D[0])
    x = np.concatenate([rng.integers(0, Q, (n, min(512, batch - a))) for a in range(0, batch, 512)], axis=1)
    b, half = bits_of(x), n // 2
    low = (b[:, :half] << np.arange(half)[:, None]).sum(1)
    high = (b[:, half:] << np.arange(n - half)[:, None]).sum(1)
    K, by_line = np.zeros((BITS, batch), np.int64), np.zeros(batch, np.int64)
    error, several, largest, opposite = np.zeros((n, batch), np.int64), 0, 0, 0
    for s in range(BITS):
        L = levels(subset_sums(D[s][:, :half])[:, low] + subset_sums(D[s][:, half:])[:, high]).astype(np.int64)
        wrong = L != 0                                                  # [row, digit, transform]
        K += wrong.sum(0)
        of_line = wrong.sum(1)
        by_line += (of_line * (of_line - 1) // 2).sum(0)
        up = (L > 0).sum(1)
        opposite += int((up * (of_line - up)).sum())
        error += (L * (np.int64(1) << (s + np.arange(BITS)))[None, :, None]).sum(1)
        several, largest = several + int((np.abs(L) > 1).sum()), max(largest, int(np.abs(L).max()))
    error %= Q
    s_r, wrong, k = weights_of_references(n) @ error % Q, (error != 0).any(0), K.sum(0)
    zero, two, group = s_r[0] == 0, k == 2, np.minimum(k, TOP)
    by_digit = (K * (K - 1) // 2).sum(0)
    pairs = np.array([by_line, by_digit, k * (k - 1) // 2 - by_line - by_digit])

    def classes(mask):
        return np.bincount(group[mask], minlength=TOP + 1)
    return dict(n=classes(k >= 0), zeros=classes(zero), right=classes(~wrong), wrong_and_zero=classes(zero & wrong),
                silent=((s_r == 0) & wrong).sum(1), wrong=wrong.sum(), K=k.sum(), K2=(k ** 2).sum(), several=several,
                largest=largest, histogram=np.bincount(np.minimum(k, 63), minlength=64),
                weight=np.bincount((error != 0).sum(0), minlength=n + 1), pairs=pairs.sum(1),
                pairs_that_cancel=pairs[:, two & zero].sum(1), pairs_at_two=pairs[:, two].sum(1)), opposite


# ---------------------------------------------------------------- the laws
def pattern_weights(n, p):
    ones = np.zeros(1, dtype=int)
    for _ in range(n):
        ones = np.concatenate([ones, ones + 1])
    return p ** ones * (1 - p) ** (n - ones)


class Patterns:
    """The wrong lines of one instance and time for every bit pattern of a digit."""

    def __init__(self, D, bits=None):
        self.n = n = len(D[0])
        if bits is None:
            L = [levels(subset_sums(d)) for d in D]
            self.low, self.high = pattern_weights(n, ONE[0]), pattern_weights(n, ONE[BITS - 1])
        else:
            L = [levels(d @ bits) for d in D]
        self.L = np.stack(L)                                            # [slice, row, pattern]
        self.K = np.count_nonzero(self.L, axis=(0, 1))
        sums = np.einsum("srb,s->rb", self.L.astype(np.int64), np.int64(1) << np.arange(BITS))
        self.V = weights_of_references(n) @ (sums % Q) % Q              # [reference, pattern], without the factor 2^d

    def of(self, d):
        return self.low if d < 9 else self.high


def turned(J, v):
    """The law of the sum plus v."""
    return np.concatenate([J[:, Q - v:], J[:, :Q - v]], axis=1) if v else J


def add_digit(J, K, V, P):
    """Joint law [min(K, TOP), sum] with one more digit: every pattern shifts it."""
    top = len(J) - 1
    key, at = np.unique(np.minimum(K, top) * Q + V, return_inverse=True)
    new = np.zeros_like(J)
    for a, w in zip(key, np.bincount(at.ravel(), weights=P)):
        k, v = divmod(int(a), Q)
        moved = turned(J, v) * w
        new[k:] += moved[:top + 1 - k]
        if k:
            new[top] += moved[top + 1 - k:].sum(0)
    return new


def nothing(top=TOP):
    J = np.zeros((top + 1, Q))
    J[0, 0] = 1.0
    return J


def meet(A, B):
    """P(sum 0, class of K) and P(class of K) from the laws of two independent parts."""
    top = len(A) - 1
    both, a, b = A @ np.concatenate([B[:, :1], B[:, :0:-1]], axis=1).T, A.sum(1), B.sum(1)
    zero, every = np.zeros(top + 1), np.zeros(top + 1)
    for i in range(top + 1):
        for j in range(top + 1):
            zero[min(i + j, top)] += both[i, j]
            every[min(i + j, top)] += a[i] * b[j]
    return zero, every


def law4_direct(p, r=0):
    A, B = nothing(), nothing()
    for d in range(7):
        A = add_digit(A, p.K, (p.V[r] << d) % Q, p.of(d))
    for d in range(7, BITS):
        B = add_digit(B, p.K, (p.V[r] << d) % Q, p.of(d))
    return meet(A, B)


def table_of(K, V, P):
    return np.bincount(np.minimum(K, TOP) * Q + V, weights=P, minlength=(TOP + 1) * Q).reshape(TOP + 1, Q)


def convolve(A, B, m=16384):
    """Law of the sum of two independent parts: the values as integers from 0 to 2 q - 2, folded at q."""
    a, b, C = np.fft.rfft(A, m), np.fft.rfft(B, m), np.zeros((TOP + 1, m // 2 + 1), complex)
    for i in np.flatnonzero(A.any(1)):
        for j in np.flatnonzero(B.any(1)):
            C[min(i + j, TOP)] += a[i] * b[j]
    c = np.fft.irfft(C, m)
    out = c[:, :Q].copy()
    out[:, :Q - 1] += c[:, Q:2 * Q - 1]
    return out


def folded(a, b, m=16384):
    """The same for laws of the sum alone; `a` may have several rows."""
    c = np.fft.irfft(np.fft.rfft(a, m) * np.fft.rfft(b, m), m)
    out = c[..., :Q].copy()
    out[..., :Q - 1] += c[..., Q:2 * Q - 1]
    return out


def scaled(J, d):
    """The law of 2^d times the sum."""
    out = np.empty_like(J)
    out[:, (np.arange(Q) << d) % Q] = J
    return out


def law4_folded(p, r=0):
    """Law 4 for all patterns; digits with the same chance of a one share their laws."""
    low, high = table_of(p.K, p.V[r], p.low), table_of(p.K, p.V[r], p.high)
    two = convolve(low, scaled(low, 1))
    four = convolve(two, scaled(two, 2))
    two = convolve(high, scaled(high, 1))
    top = scaled(convolve(two, scaled(two, 2)), 9)
    return meet(convolve(four, scaled(low, 8)), convolve(scaled(four, 4), top))


def low_digits(p, r=0, count=True):
    J = nothing() if count else nothing(0)
    for d in range(9):
        J = add_digit(J, p.K, (p.V[r] << d) % Q, np.full(len(p.K), 1 / len(p.K)))
    return J


_high = {}


def high_patterns(n):
    """All patterns of the four high bits of n inputs (values h from 0 to 15), the bit vector of every
    digit, whether all h are 14 or less, and their chance with independent bits."""
    if n not in _high:
        h = np.stack(np.meshgrid(*[np.arange(16)] * n, indexing="ij")).reshape(n, -1)
        b = [((h >> d & 1) << np.arange(n)[:, None]).sum(0) for d in range(4)]
        w = pattern_weights(n, ONE[BITS - 1])
        _high[n] = b, (h < 15).all(0), np.prod([w[v] for v in b], axis=0)
    return _high[n]


def law5_by_list(p, r=0, low=None):
    """4 rows: the laws of the high digits when every input has h from 0 to 14; for law 4 the part with
    such inputs and the part with an input that has h = 15. Each: P(sum 0, K) and P(K)."""
    b, possible, chance = high_patterns(p.n)
    K, V = sum(p.K[v] for v in b), sum((p.V[r][v] << (9 + d)) % Q for d, v in enumerate(b)) % Q
    low = low_digits(p, r) if low is None else low
    return [meet(low, table_of(K, V, w)) for w in (possible / 15.0 ** p.n, chance * possible, chance * ~possible)]


def law5_by_groups(p, r=0):
    """8 rows: P(sum 0) and P(no event). The bit vectors of the digits 9 and 10 have the inputs c in
    common, those of 11 and 12 the inputs a; no input may have all four bits, so c and a are disjoint."""
    n, size = p.n, len(p.K)
    low, a = low_digits(p, r, count=False)[0], np.arange(size)
    x, y = (v.ravel() for v in np.meshgrid(a, a, indexing="ij"))
    c, V = x & y, p.V[r]
    first, second = ((V[x] << 9) + (V[y] << 10)) % Q, ((V[x] << 11) + (V[y] << 12)) % Q
    inside = np.bincount(c * Q + second, minlength=size * Q).reshape(size, Q).astype(float)
    right = (p.K[x] == 0) & (p.K[y] == 0)
    quiet = np.bincount(c[right], minlength=size).astype(float)
    alone = quiet.copy()
    for i in range(n):                                                  # afterwards: summed over all a inside a set
        out = (a >> i & 1) == 0
        inside[~out] += inside[out]
        quiet[~out] += quiet[out]
    disjoint = inside[size - 1 - a]
    law = folded(disjoint, low)
    return law[c, (-first) % Q].sum() / 15.0 ** n, alone @ quiet[size - 1 - a] / 15.0 ** n * np.mean(p.K == 0) ** 9


def decisions(p, chances=None):
    """P(level l) of every decision, one entry [l, array (slice, row, group of digits)]; groups: 0 to 8, 9 to 12."""
    w = np.stack([p.low, p.high], axis=1) if chances is None else chances
    most = int(np.abs(p.L.astype(int)).max())
    return [(l, (p.L == l).astype(float) @ w) for l in range(-most, most + 1) if l and (p.L == l).any()]


def law3(pr, top=16):
    """Every decision wrong independently of the others, once at most: P(sum 0 | K), K = 0 to 16."""
    halves = []
    every = sum(v for _, v in pr)
    for digits in (range(7), range(7, BITS)):
        J = nothing(top)
        for d in digits:
            g = int(d >= 9)
            for s, i in zip(*np.nonzero(every[:, :, g])):
                new = J * (1 - every[s, i, g])
                for level, v in pr:
                    if v[s, i, g]:
                        new[1:] += v[s, i, g] * turned(J[:-1], (level << int(s + d)) % Q)
                J = new
        halves.append(J)
    A, B = halves
    both, a, b = A @ np.concatenate([B[:, :1], B[:, :0:-1]], axis=1).T, A.sum(1), B.sum(1)
    zero = np.array([sum(both[i, k - i] for i in range(k + 1)) for k in range(top + 1)])
    law = np.array([sum(a[i] * b[k - i] for i in range(k + 1)) for k in range(top + 1)])
    return np.where(law > 0, zero / np.where(law > 0, law, 1), 0)


def mass_of(pr):
    m = np.zeros(Q)
    for level, v in pr:
        for s in range(BITS):
            for d in range(BITS):
                m[(level << (s + d)) % Q] += v[s, :, int(d >= 9)].sum()
    return m


def zero_by_draws(m, top=16):
    """P(K independent draws with the mass m sum to 0), K = 0 to 16."""
    m, laws = m / m.sum(), [nothing(0)]
    for _ in range(top // 2):
        laws.append(sum(m[v] * turned(laws[-1], int(v)) for v in np.flatnonzero(m)))
    back = [np.concatenate([p[0, :1], p[0, :0:-1]]) for p in laws]
    return np.array([laws[k // 2][0] @ back[k - k // 2] for k in range(top + 1)])


def expected_pairs(p, pr, chances=None):
    """Pairs of events per transform in one line, in one digit and elsewhere for independent decisions,
    and the pairs in one digit with the patterns kept."""
    w = np.stack([p.low, p.high], axis=1) if chances is None else chances
    v, digits = sum(x for _, x in pr), np.array([9, 4])
    of_line = ((v @ digits) ** 2 - v ** 2 @ digits).sum() / 2
    of_digit = digits @ (v.sum((0, 1)) ** 2 - (v ** 2).sum((0, 1))) / 2
    every = ((v.sum((0, 1)) @ digits) ** 2 - (v ** 2).sum((0, 1)) @ digits) / 2
    return np.array([of_line, of_digit, every - of_line - of_digit]), digits @ ((p.K * (p.K - 1) / 2) @ w)


def uniform_mass():
    m = np.zeros(Q)
    m[alphabet(1, 1, Q)] = 1
    return m


def expected_zero_sums(n, zero, every):
    """Counted transforms of every class of K times P(sum 0 | class)."""
    return np.where((every > 0) & (n > 0), n * zero / np.where(every > 0, every, 1), 0.0)


# ---------------------------------------------------------------- A. the run
def section_run(rep, run, log_path):
    rep.say("A. the run and its files")
    cfg, log = json.loads((run / "config.json").read_text()), log_path.read_text()
    c = cfg["config"]
    rep.equal("config.json: numbers of the protocol", [
        ("q", Q, c["Q"]), ("N", N, c["N"]), ("rows", ROWS, c["ROWS"]), ("cells", 1, c["CELL_BITS"]), ("digits", 1, c["DAC_BITS"]),
        ("parts", {k: list(v) for k, v in PARTS.items()}, c["PARTS"]), ("seed", devices.C.SEED, c["SEED"]),
        ("calibrations", [v[0] for v in CALIBRATIONS], c["CALIBRATIONS"]), ("laws by K up to", TOP - 1, c["K_MAX"]),
        ("laws up to events per transform", LAW_TO, c["LAW_TO"]), ("all patterns up to rows", 16, c["ENUMERATE_TO"]),
        ("drawn patterns", {"32": PATTERNS}, c["PATTERNS"]), ("references", 4, c["REFERENCES"]),
        ("smallest law", SMALLEST_LAW, c["SMALLEST_LAW"]), ("G2 from", G2_LAW, c["G2_LAW"]), ("G2 within", TOLERANCE, c["G2_TOLERANCE"]),
        ("high bits together", 4, c["HIGH_BITS"]), ("law 5 up to rows", 8, c["JOINT_TO"]),
        ("law 5 by the number of events up to rows", 4, c["JOINT_BY_NUMBER"]),
        ("classes", [list(v) for v in CLASSES], c["CLASSES"])])
    rep.equal("config.json: SHA-256 of the code of the run against the repository",
              [(f, hashlib.sha256((ROOT / f).read_bytes()).hexdigest(), h) for f, h in cfg["files"].items()])
    lines = [re.sub(r"^\[[^\]]*\] ?", "", v) for v in log.splitlines()]
    rep.item("log: names the run and ends with 'done'", lines[0].startswith(f"E25.1 run {run.name}") and lines[-1] == "done",
             f"'{lines[0]}', '{lines[-1]}'")
    bad, rows = [], 0
    for name in TABLES:
        at, table = lines.index(name) + 1, read_csv(run / f"{name}.csv")
        for k, r in enumerate([dict(zip(table[0], table[0]))] + table):
            rows += 1
            if lines[at + k].split() != " ".join(r.values()).split():
                bad.append(f"{name} row {k}")
    rep.item("log: its tables equal the csv files", not bad,
             f"{rows} lines, {len(bad)} differ" + ("; " + "; ".join(bad[:6]) if bad else ""))
    return cfg, lines


# ---------------------------------------------------------------- B. the records
def load_records(run):
    with np.load(run / "records" / "cases.npz") as z:
        out = {}
        for c in CASES:
            head = f"{c[0]}_{c[1]}_{c[2]}_{c[3]}__"
            out[c] = {k[len(head):]: z[k] for k in z.files if k.startswith(head)}
        names = {f"{c[0]}_{c[1]}_{c[2]}_{c[3]}" for c in CASES}
        extra = [k for k in z.files if k.split("__")[0] not in names]
    return out, extra


def section_records(rep, rec, extra, cache):
    rep.say("B. the records: instances built again from their seeds")
    rep.item("the records hold the 27 cases of parts B and C with every instance and time", not extra and all(
        rec[c]["n"].shape == (PARTS[c[0]][0], 5, TOP + 1) for c in CASES), f"{len(CASES)} cases, {len(extra)} other keys")

    def rebuild():
        found = {}
        for c in CASES:
            size = PARTS[c[0]][0]
            for k in (size // 7, size - 9):
                D, rng = cells(c, k)
                found[c, k] = [count_transforms(d, rng, PARTS[c[0]][1]) for d in D]
        return found
    found = cache("rebuilt", rebuild)
    bad, values, opposite, line_pairs, partly = {}, 0, np.zeros(2, np.int64), np.zeros(2, np.int64), 0
    for (c, k), times in found.items():
        for j, (mine, other) in enumerate(times):
            if rec[c]["with_law"][k, j]:
                opposite[c[3]] += other
                line_pairs[c[3]] += int(mine["pairs"][0])
            for name, v in mine.items():
                values += np.size(v)
                same = np.array_equal(np.asarray(v, float), rec[c][name][k, j])
                if name == "pairs" and not same and mine["K"] > LAW_TO * PARTS[c[0]][1]:
                    partly += 1                                         # outside the tables; see the relations below
                    same = (rec[c][name][k, j] <= v).all()
                if not same:
                    bad.setdefault(name, []).append(f"{case_name(c)} {k} {TIMES[j]}")
    some = next(iter(found.values()))[0][0]
    transforms = sum(PARTS[c[0]][1] * 5 for c, _ in found)
    events = sum(int(m["K"]) for v in found.values() for m, _ in v)
    rep.item(f"two instances of every case at every time ({', '.join(some)})", not bad,
             f"{len(found)} instances, {transforms} transforms, {events} events, {values} values, {sum(map(len, bad.values()))} differ"
             + (f": {[(a, b[:2]) for a, b in bad.items()]}" if bad else "")
             + f"; at {partly} places with more than {LAW_TO} events per transform the records hold only a part of the pairs")
    e25 = np.load(ROOT / E25_RECORDS)
    pairs, places = [], 0
    for c in CASES:
        r, head = rec[c], f"{c[0]}_{c[1]}_1b_{c[2]}_{c[3]}__"
        places += r["K"].size
        for mine, name in ((r["K"], "events"), (r["several"], "several"), (r["wrong"], "wrong"), (r["silent"][:, :, 0], "silent_s0"),
                           (r["histogram"], "K"), (r["weight"], "weight"), (r["right"][:, :, 1:].sum(2), "right_with_events")):
            pairs.append((f"{case_name(c)} {name}", 0, int(np.count_nonzero(mine != e25[head + name]))))
    rep.equal(f"R0: the records of all {places} instances and times against those of E25 (events, over one level, wrong outputs, "
              "misses of s_0, numbers of events, weights, right outputs with events)", pairs)
    wrong = {}
    for c in CASES:
        r, batch, h = rec[c], PARTS[c[0]][1], np.arange(64)
        few = r["histogram"][:, :, :TOP]
        with_law = (r["K"] > 0) & (r["K"] <= LAW_TO * batch)
        for name, ok in (
                ("n is the histogram of K in classes", (few == r["n"][:, :, :TOP]).all() and (r["n"].sum(2) == batch).all()),
                ("K from the histogram where it ends below 63", np.array_equal(*(v[r["histogram"][:, :, 63] == 0] for v in (
                    r["histogram"] @ h, r["K"]))) and np.array_equal(*(v[r["histogram"][:, :, 63] == 0] for v in (
                        r["histogram"] @ h ** 2, r["K2"])))),
                ("without events every sum is 0 and every output right", (r["zeros"][:, :, 0] == r["n"][:, :, 0]).all()
                 and (r["right"][:, :, 0] == r["n"][:, :, 0]).all()),
                ("zero sums are right outputs and misses", (r["zeros"] == r["right"] + r["wrong_and_zero"]).all()
                 and (r["wrong_and_zero"].sum(2) == r["silent"][:, :, 0]).all()),
                ("right and wrong outputs make the batch", (r["right"].sum(2) + r["wrong"] == batch).all()),
                ("the pairs are K (K - 1) / 2 where the laws are computed, and never more",
                 (r["pairs"].sum(2) == (r["K2"] - r["K"]) / 2)[with_law].all() and (r["pairs"].sum(2) <= (r["K2"] - r["K"]) / 2).all()),
                ("the pairs at K = 2 are its transforms, those that cancel its zero sums",
                 (r["pairs_at_two"].sum(2) == r["n"][:, :, 2]).all() and (r["pairs_that_cancel"].sum(2) == r["zeros"][:, :, 2]).all()),
                ("laws where a mean of K up to 50 has events", (r["with_law"] == with_law).all()
                 and (r["without_law"] == ((r["K"] > 0) & ~with_law)).all())):
            if not ok:
                wrong.setdefault(name, []).append(case_name(c))
            wrong.setdefault("", []).append(name)
    two, cancel = (sum(int(rec[c][v][rec[c]["with_law"] > 0][:, 0].sum()) for c in CASES) for v in ("pairs_at_two", "pairs_that_cancel"))
    rep.item("two events in one line never cancel as a pair", cancel == 0 and two > 0, f"{cancel} of {two} pairs at K = 2; their digits "
             "differ, their signs need not: opposite in " + " and ".join(
                 f"{opposite[h]} of {line_pairs[h]} ({opposite[h] / line_pairs[h]:.1%}, {CALIBRATIONS[h][1]})" for h in (0, 1))
             + " of the pairs in one line in the instances built again, where the laws are computed")
    names = sorted(set(wrong.pop("")))
    rep.item("the records agree with each other in every case", not wrong, f"{len(names)} relations ({'; '.join(names)})"
             + (f"; not in {wrong}" if wrong else ""))
    return opposite, line_pairs


# ---------------------------------------------------------------- C. the laws
def one_place(c, D, folded, listed):
    """My laws of one instance and time as chances for one transform."""
    p = Patterns(D)
    pr = decisions(p)
    zero, every = law4_folded(p) if folded else law4_direct(p)
    out = dict(zero=zero, every=every, law2=zero_by_draws(mass_of(pr)), law3=law3(pr), refs=[zero.sum()], joint=None)
    out["pairs"], out["one_digit"] = expected_pairs(p, pr)
    if folded:
        out["refs"] += [law4_folded(p, r)[0].sum() for r in range(1, 4)]
    else:
        for r in range(1, 4):
            A, B = nothing(0), nothing(0)
            for d in range(BITS):
                if d < 7:
                    A = add_digit(A, p.K, (p.V[r] << d) % Q, p.of(d))
                else:
                    B = add_digit(B, p.K, (p.V[r] << d) % Q, p.of(d))
            out["refs"].append(meet(A, B)[0].sum())
    if listed and c[2] == 4:
        out["five"] = one_line_five_digits(p)
        out["parts"] = law5_by_list(p)                                  # law 5; law 4 with possible inputs; with impossible ones
        b, possible, _ = high_patterns(4)
        none = (possible & (sum(p.K[v] for v in b) == 0)).sum() / 15.0 ** 4 * np.mean(p.K == 0) ** 9
        out["joint"] = [out["parts"][0][0].sum() - none]
        for r in range(1, 4):
            V = sum((p.V[r][v] << (9 + d)) % Q for d, v in enumerate(b)) % Q
            out["joint"].append(low_digits(p, r, count=False)[0][(-V) % Q] @ possible / 15.0 ** 4 - none)
    elif listed and c[2] == 8:
        both = [law5_by_groups(p, r) for r in range(4)]
        out["joint"] = [a - b for a, b in both]
    return out


def one_line_five_digits(p):
    """Chance of exactly five events, all of one line with one level and at the digits 0, 9, 10, 11 and 12,
    for independent bits and for possible inputs; by the inputs whose bit is one in every pattern in
    which the line alone is wrong: [all of the lines, those that need a one of some input, those for
    which one input alone decides]."""
    b, possible, _ = high_patterns(p.n)
    out, quiet = np.zeros((3, 2)), (p.low[p.K == 0].sum() ** 8, np.mean(p.K == 0) ** 8)
    for s, i in np.argwhere((p.L != 0).any(2)):
        for level in (-1, 1):
            only = (p.L[s, i] == level) & (p.K == 1)
            if not only.any():
                continue
            law4 = p.high[only].sum() ** 4 * p.low[only].sum() * quiet[0]
            law5 = (only[b[0]] & only[b[1]] & only[b[2]] & only[b[3]] & possible).sum() / 15.0 ** p.n * only.mean() * quiet[1]
            needed = np.bitwise_and.reduce(np.flatnonzero(only))
            alone = needed and (only == ((np.arange(len(only)) & needed) == needed)).all() and bin(needed).count("1") == 1
            for k, yes in enumerate((True, needed, alone)):
                out[k] += np.array([law4, law5]) * bool(yes)
    return out


def places_of(rec, rows, step_b, step_c):
    """Instances and times with laws: every step-th instance of the cases with this number of rows."""
    out = []
    for c in CASES:
        if c[2] == rows:
            for k in range(0 if step_b == 1 else 3, PARTS[c[0]][0], step_b if c[0] == "B" else step_c):
                times = np.flatnonzero(rec[c]["with_law"][k])
                if len(times):
                    out.append((c, k, times))
    return out


def laws_at(rec, rows, step_b, step_c, half_law5=1):
    out = []
    for count, (c, k, times) in enumerate(places_of(rec, rows, step_b, step_c)):
        D, _ = cells(c, k)
        for j in times:
            out.append((c, k, int(j), one_place(c, D[j], rows == 16, rows == 4 or count % half_law5 == 0)))
    return out


class Gaps:
    """Largest differences between my values and the records, absolute and relative to the size of the row."""

    def __init__(self):
        self.of, self.count = {}, {}

    def add(self, name, mine, theirs):
        gap = float(np.abs(np.asarray(mine) - np.asarray(theirs)).max())
        self.of[name] = max(self.of.get(name, 0.0), gap if math.isfinite(gap) else math.inf)
        self.count[name] = self.count.get(name, 0) + np.size(mine)


def compare_laws(rep, rec, rows, places, law1, limit=1e-8, limit5=1e-3):
    """Law 5 of the run adds terms of both signs and is exact to about 1e-5 transforms; I allow it more."""
    g, total, beyond = Gaps(), np.zeros(6), 0
    for c, k, j, v in places:
        r, batch = rec[c], PARTS[c[0]][1]
        n = r["n"][k, j]
        by = {"by_uniform": n * law1, "by_mass": n * np.append(v["law2"], 1 / Q), "by_decisions": n * np.append(v["law3"], 1 / Q),
              "by_digit": expected_zero_sums(n, v["zero"], v["every"])}
        for (_, name), x in zip(LAWS, by.values()):
            g.add(name, x[1:], r[name][k, j][1:])
        given = ~np.isnan(r["law_of_K"][k, j])                          # the run stops at the largest counted K
        beyond += int(n[:TOP][~given].sum())
        g.add("law_of_K", batch * v["every"][:TOP][given], r["law_of_K"][k, j][given])
        g.add("miss_of_law", batch * np.array(v["refs"]), r["miss_of_law"][k, j])
        g.add("expected_pairs", batch * v["pairs"] / max(r["K2"][k, j], 1), r["expected_pairs"][k, j] / max(r["K2"][k, j], 1))
        g.add("expected_in_one_digit", batch * v["one_digit"] / max(r["K2"][k, j], 1),
              r["expected_in_one_digit"][k, j] / max(r["K2"][k, j], 1))
        if v["joint"] is not None:
            g.add("miss_of_joint_law", batch * np.array(v["joint"]), r["miss_of_joint_law"][k, j])
        if "parts" in v:
            g.add("by_joint", expected_zero_sums(n, *v["parts"][0])[1:], r["by_joint"][k, j][1:])
        total += [1, r["zeros"][k, j][1:].sum()] + [x[1:].sum() for x in by.values()]
    rep.item(f"{rows} rows: laws 1 to 4 by K, the law of K, the references, the pairs"
             + (" and law 5" if rows < 16 else "") + " at my places", places and beyond == 0 and all(
        v < (limit5 if k in ("miss_of_joint_law", "by_joint") else limit) for k, v in g.of.items()),
             f"{len(places)} instances and times" + (" (all)" if rows == 4 else "") + "; largest difference in transforms (pairs: "
             "for one event pair) " + ", ".join(f"{a} {b:.0e} of {g.count[a]}" for a, b in g.of.items())
             + f"; zero sums there: counted {total[1]:.0f}, laws 1 to 4 " + ", ".join(f"{x:.1f}" for x in total[2:]))


def drawn_place(D, key):
    """32 rows: the values of the records for one instance and time from my own patterns, BLOCKS times 16384
    for each digit."""
    rng, out = np.random.default_rng([MY_SEED, *key]), []
    for _ in range(BLOCKS):
        J, plain, one_digit, found = [nothing(), nothing()], [nothing(0)[0] for _ in range(3)], 0.0, {}
        for d in range(BITS):
            p = Patterns(D, (rng.random((len(D[0]), PATTERNS)) < ONE[d]).astype(float))
            even = np.full(PATTERNS, 1 / PATTERNS)
            J[d >= 7] = convolve(J[d >= 7], table_of(p.K, (p.V[0] << d) % Q, even))
            for r in range(3):
                plain[r] = folded(plain[r], np.bincount((p.V[r + 1] << d) % Q, minlength=Q) / PATTERNS)
            one_digit += (p.K * (p.K - 1) / 2).mean()
            for level in np.unique(p.L[p.L != 0]):
                found.setdefault(int(level), np.zeros((BITS, len(D[0]), 2)))[:, :, int(d >= 9)] += (
                    p.L == level).mean(2) / (4 if d >= 9 else 9)
        pr = sorted(found.items())
        zero, every = meet(*J)
        p.K = np.zeros(1)
        refs = [zero.sum()] + [float(v[0]) for v in plain]
        out.append(dict(zero=zero, every=every, law2=zero_by_draws(mass_of(pr)), law3=law3(pr), refs=refs, one_digit=one_digit,
                        pairs=expected_pairs(p, pr, np.zeros((1, 2)))[0]))
    return out


def compare_drawn(rep, rec, places):
    """The run has one draw of its patterns and I have several: the distance in units of my spread."""
    names, far, runs, mine_sum, theirs_sum = [], [], [], {}, {}
    for c, k, j, blocks in places:
        r, batch = rec[c], PARTS[c[0]][1]
        n = r["n"][k, j]

        def row(v):
            by = expected_zero_sums(n, v["zero"], v["every"])
            return {"law 4, K = 2": by[2], "law 4, K = 3 to 16": by[3:TOP].sum(), "law 4, 17 and more": by[TOP],
                    "law 2": n[2:TOP] @ v["law2"][2:], "law 3": n[2:TOP] @ v["law3"][2:],
                    "pairs in one digit": batch * v["one_digit"], **{f"s_{i} by law 4": batch * x for i, x in enumerate(v["refs"])},
                    **{f"pairs by law 3, {a}": batch * x for a, x in zip(("one line", "one digit", "other"), v["pairs"])}}
        mine = [row(v) for v in blocks]
        run = {"law 4, K = 2": r["by_digit"][k, j, 2], "law 4, K = 3 to 16": r["by_digit"][k, j, 3:TOP].sum(),
               "law 4, 17 and more": r["by_digit"][k, j, TOP], "law 2": r["by_mass"][k, j, 2:TOP].sum(),
               "law 3": r["by_decisions"][k, j, 2:TOP].sum(), "pairs in one digit": r["expected_in_one_digit"][k, j],
               **{f"s_{i} by law 4": r["miss_of_law"][k, j, i] for i in range(4)},
               **{f"pairs by law 3, {a}": r["expected_pairs"][k, j, i] for i, a in enumerate(("one line", "one digit", "other"))}}
        for name, x in run.items():
            v = np.array([m[name] for m in mine])
            spread = v.std(ddof=1) * math.sqrt(1 + 1 / len(v))
            mine_sum[name], theirs_sum[name] = mine_sum.get(name, 0) + v.mean(), theirs_sum.get(name, 0) + x
            if spread > 1e-9 * max(abs(v.mean()), 1e-9):
                far.append((x - v.mean()) / spread)
                names.append(f"{case_name(c)} {k} {TIMES[j]} {name}")
    far = np.array(far)
    rms, expected = math.sqrt((far ** 2).mean()), math.sqrt((BLOCKS - 1) / (BLOCKS - 3))
    worst = int(np.abs(far).argmax())
    rep.item(f"32 rows: laws 2 to 4, the references and the pairs of the run against {BLOCKS} draws of {PATTERNS} patterns a digit",
             np.abs(far).max() < 6 and 0.6 * expected < rms < 1.5 * expected,
             f"{len(places)} instances and times, {len(far)} values; distance in units of my spread: root mean square {rms:.2f} "
             f"(expected {expected:.2f}), largest {far[worst]:.1f} ({names[worst]}); sums mine and run: "
             + ", ".join(f"{a} {mine_sum[a]:.4g} and {theirs_sum[a]:.4g}" for a in mine_sum))


def section_laws(rep, rec, cache):
    rep.say("C. the laws, in the space of the sums")
    law1 = np.append(zero_by_draws(uniform_mass()), 1 / Q)
    rep.item("law 1 is 154/q at K = 2", round(law1[2] * Q) == 154, f"{law1[2] * Q:.2f}/q")
    gap = max(float(np.abs(rec[c]["by_uniform"] - rec[c]["n"] * law1 * (rec[c]["with_law"][:, :, None] > 0))[:, :, 1:].max())
              for c in CASES)
    rep.item("law 1 in all records: the counted K times my law", gap < 1e-9, f"largest difference {gap:.0e} transforms")
    four = cache("laws4", lambda: laws_at(rec, 4, 1, 1))
    compare_laws(rep, rec, 4, four, law1)
    compare_laws(rep, rec, 8, cache("laws8", lambda: laws_at(rec, 8, 12, 60, 3)), law1)
    compare_laws(rep, rec, 16, cache("laws16", lambda: laws_at(rec, 16, 25, 200)), law1)

    def drawn():
        out = []
        for c, k, j in ((("B", "hermes2", 32, 1), 3, 0), (("B", "hermes2", 32, 1), 70, 1), (("B", "pcmlike", 32, 0), 11, 0),
                        (("B", "pcmlike", 32, 1), 3, 1), (("B", "pcmlike", 32, 1), 40, 2)):
            assert rec[c]["with_law"][k, j]
            out.append((c, k, j, drawn_place(cells(c, k)[0][j], [ROWS.index(32), k, j])))
        return out
    compare_drawn(rep, rec, cache("laws32", drawn))
    missing = sum(float(rec[c]["drawn_patterns_miss"].sum()) for c in CASES)
    rep.item("no transform has a number of events that the drawn patterns do not give", missing == 0, f"{missing:.0f}")
    return four, law1


# ---------------------------------------------------------------- D. the tables
def class_name(a, b):
    return f"{a} and more" if b is None else (str(a) if a == b else f"{a}-{b}")


def by_instance(rec, cases, value):
    """One value for every instance: all times, and the two calibrations of part B, which use the same cells."""
    out = {}
    for c in cases:
        v = value(rec[c])
        out[c[:3]] = out.get(c[:3], 0) + v
    return np.concatenate([out[k] for k in dict.fromkeys(c[:3] for c in cases)])


def lawful(r, name, ks=slice(None)):
    v = r[name] if r[name].ndim == 3 else r[name][:, :, None]
    return np.where(r["with_law"][:, :, None] > 0, np.nan_to_num(v[:, :, ks]), 0)


def ratio(top, bottom, least=SMALLEST_LAW):
    """Ratio with its interval, or blanks where the law gives too little."""
    return ratio_bootstrap(top, bottom) if bottom.sum() >= least else (None, None, None)


def fewest_with_half(zeros):
    """Smallest number of instances that hold half of the zero sums."""
    return int(np.argmax(np.cumsum(np.sort(zeros)[::-1]) >= zeros.sum() / 2)) + 1 if zeros.sum() else 0


def table_by_count(rec):
    groups = [("all", CASES)] + [(f"{n} rows", [c for c in CASES if c[2] == n]) for n in ROWS]
    groups += [(f"{n} rows, {name}", [c for c in CASES if c[2:] == (n, how)]) for n in ROWS for how, (_, name) in enumerate(CALIBRATIONS)]
    groups += [(f"{c[1]}, {c[2]} rows, {CALIBRATIONS[c[3]][1]}, {c[0]}", [c]) for c in CASES]
    rows = []
    for name, cases in groups:
        for a, b in CLASSES:
            ks = np.arange(a, (TOP if b is None else b) + 1)

            def total(key):
                return by_instance(rec, cases, lambda r: lawful(r, key, ks).sum((1, 2)))
            n, zeros, right = total("n"), total("zeros"), total("right")
            if n.sum() == 0:
                continue
            share, lo, hi = ratio_bootstrap(zeros, n)
            exact = exact_interval(int(zeros.sum()), int(n.sum()))
            row = dict(cases=name, K=class_name(a, b), transforms=int(n.sum()), zero_sums=int(zeros.sum()), share_times_q=share * Q,
                       lo=lo * Q, hi=hi * Q, exact_lo=exact[0] * Q, exact_hi=exact[1] * Q, right_outputs=int(right.sum()),
                       misses=int(total("wrong_and_zero").sum()), instances_with_zero_sums=int((zeros > 0).sum()),
                       instances_with_half_of_them=fewest_with_half(zeros))
            for law, key in LAWS + [("joint", "by_joint")]:
                blank = law == "joint" and any(c[2] != 4 for c in cases)      # law 5 by the number of events: 4 rows only
                x = np.zeros(len(n)) if blank else total(key)
                over, lo, hi = ratio(zeros, x)
                row.update({f"law_{law}": None if blank else float(x.sum()), f"over_{law}": over, f"{law}_lo": lo, f"{law}_hi": hi})
                if law in ("digit", "joint"):                                 # the spread of the count alone
                    count = [v * n.sum() / x.sum() for v in exact] if over is not None else [None] * 2
                    row.update({f"{law}_count_lo": count[0], f"{law}_count_hi": count[1]})
            rows.append(row)
    return rows


def table_cases(rec, law1):
    rows = []
    for c in CASES:
        batch, r = PARTS[c[0]][1], rec[c]
        for j, time in enumerate(TIMES):
            K, wrong, use = r["K"][:, j] / batch, r["wrong"][:, j], r["with_law"][:, j] > 0
            events, zeros = r["n"][:, j, 1:].sum(1), r["zeros"][:, j, 1:].sum(1)
            some = events.sum() > 0
            row = dict(part=c[0], device=c[1], rows=c[2], calibration=CALIBRATIONS[c[3]][1], time=time, mean_K=float(K.mean()),
                       variance_over_mean_within=float((r["K2"][:, j] / batch - K ** 2).sum() / K.sum()) if some else None,
                       transforms_with_events=int(events.sum()), right_with_events=int(r["right"][:, j, 1:].sum()),
                       wrong_outputs=int(wrong.sum()), zero_sums=int(zeros.sum()),
                       zero_sums_per_event_transform_times_q=float(zeros.sum() / events.sum() * Q) if some else None,
                       instances_with_law=int(use.sum()))
            for i in range(4):
                v = [x * Q for x in ratio_bootstrap(r["silent"][:, j, i], wrong)] if wrong.sum() else [None] * 3
                row.update({f"miss_s{i}_times_q": v[0], f"lo_s{i}": v[1], f"hi_s{i}": v[2]})
            row.update(dict.fromkeys(("closed_form_times_q", "closed_form_poisson_times_q", "digit_law_times_q",
                                      "counted_with_law_times_q")))
            if use.any():
                e, mean = events[use].sum(), K[use]
                k = np.arange(TOP)
                P = np.exp(-mean[:, None] + k * np.log(mean[:, None]) - np.array([math.lgamma(v + 1) for v in k]))
                poisson = P[:, 1:] @ law1[1:TOP] + np.maximum(1 - P.sum(1), 0) / Q
                row.update(closed_form_times_q=float(r["by_uniform"][use, j, 1:].sum() / e * Q),
                           closed_form_poisson_times_q=float(poisson.sum() / (1 - np.exp(-mean)).sum() * Q),
                           digit_law_times_q=float(r["by_digit"][use, j, 1:].sum() / e * Q),
                           counted_with_law_times_q=float(zeros[use].sum() / e * Q))
            rows.append(row)
    return rows


def table_pairs(rec):
    rows = []
    for how, name in enumerate(v[1] for v in CALIBRATIONS):
        for n in ROWS:
            cases = [c for c in CASES if c[2] == n and c[3] == how]
            pairs = [by_instance(rec, cases, lambda r: lawful(r, "pairs")[:, :, i].sum(1)) for i in range(3)]
            two = [by_instance(rec, cases, lambda r: lawful(r, "pairs_at_two")[:, :, i].sum(1)).sum() for i in range(3)]
            every, every_two = sum(v.sum() for v in pairs), sum(two)
            for i, title in enumerate(("one line", "one digit", "other")):
                expected = by_instance(rec, cases, lambda r: lawful(r, "expected_pairs")[:, :, i].sum(1))
                digit = by_instance(rec, cases, lambda r: lawful(r, "expected_in_one_digit")[:, :, 0].sum(1))
                a, b = ratio(pairs[i], expected), ratio(pairs[i], digit) if i == 1 else (None,) * 3
                rows.append(dict(
                    cases=f"{n} rows, {name}", pair=title, pairs=int(pairs[i].sum()), share_of_pairs=float(pairs[i].sum() / every),
                    over_independent_decisions=a[0], lo=a[1], hi=a[2], over_the_digit_law=b[0], digit_lo=b[1], digit_hi=b[2],
                    pairs_at_K_2=int(two[i]), share_at_K_2=float(two[i] / every_two), cancelling_at_K_2=int(by_instance(
                        rec, cases, lambda r: lawful(r, "pairs_that_cancel")[:, :, i].sum(1)).sum())))
    return rows


def reference_sums(rec, n, r):
    """By instance: transforms with events and s_r = 0, law 4 and law 5 of them, wrong outputs."""
    cases = [c for c in CASES if c[2] == n]
    return [by_instance(rec, cases, f) for f in (
        lambda v: (lawful(v, "silent")[:, :, r] + lawful(v, "right", slice(1, None)).sum(2)).sum(1),
        lambda v: (lawful(v, "miss_of_law")[:, :, r] - lawful(v, "law_of_K")[:, :, 0]).sum(1),
        lambda v: lawful(v, "miss_of_joint_law")[:, :, r].sum(1), lambda v: lawful(v, "wrong").sum((1, 2)))]


def table_references(rec):
    rows = []
    for n in ROWS:
        for r in range(4):
            zero, law4, law5, wrong = reference_sums(rec, n, r)
            a, b = ratio(zero, law4), ratio(zero, law5) if n <= 8 else (None,) * 3
            rows.append(dict(rows=n, reference=r, wrong_outputs=int(wrong.sum()), zero_with_events=int(zero.sum()),
                             digit_law=float(law4.sum()), over_law=a[0], lo=a[1], hi=a[2],
                             joint_law=float(law5.sum()) if n <= 8 else None, over_joint_law=b[0], joint_lo=b[1], joint_hi=b[2]))
    return rows


def section_tables(rep, rec, tables, law1, mine=None):
    rep.say("D. the tables from the records")
    if mine is None:
        mine = dict(by_count=table_by_count(rec), cases=table_cases(rec, law1), pairs=table_pairs(rec), references=table_references(rec))
    for name, keys in (("by_count", ["cases", "K"]), ("cases", ["part", "device", "rows", "calibration", "time"]),
                       ("pairs", ["cases", "pair"]), ("references", ["rows", "reference"])):
        compare_table(rep, name, mine[name], tables[name], keys)
    zero = [f"{name}: {v}" for name in TABLES for r in tables[name] for v in r.values() if re.fullmatch(r"-0(\.0*)?", v)]
    rep.item("no cell of the tables is a zero with a minus sign", not zero, f"{len(zero)} cells")
    return mine


# ---------------------------------------------------------------- E. the gates
def section_gates(rep, rec, mine, cfg, lines):
    rep.say("E. the gates")
    e25 = np.load(ROOT / E25_RECORDS)
    same = all(np.array_equal(a, e25[f"{c[0]}_{c[1]}_1b_{c[2]}_{c[3]}__{k}"]) for c in CASES for a, k in (
        (rec[c]["K"], "events"), (rec[c]["several"], "several"), (rec[c]["wrong"], "wrong"), (rec[c]["silent"][:, :, 0], "silent_s0"),
        (rec[c]["histogram"], "K"), (rec[c]["weight"], "weight")))
    one = sum(int(rec[c]["zeros"][:, :, 1].sum()) for c in CASES)
    alone = sum(int(rec[c]["n"][:, :, 1].sum()) for c in CASES)
    ratios = {r["cases"]: (r["over_digit"], r["law_digit"]) for r in mine["by_count"]
              if r["K"] == "2 and more" and (r["cases"] == "all" or re.fullmatch(r"\d+ rows", r["cases"]))}
    tested = {k: v for k, (v, x) in ratios.items() if x >= G2_LAW}
    joint = {r["rows"]: r["over_joint_law"] for r in mine["references"] if r["reference"] == 0 and r["rows"] <= 8}
    gates = {"R0": same, "G1": one == 0, "G2": all(abs(v - 1) <= TOLERANCE for v in tested.values()),
             "G3": all(abs(v - 1) <= TOLERANCE for v in joint.values())}
    rep.item("R0: the transforms are those of E25", gates["R0"], f"{len(CASES)} cases")
    rep.item("G1: no zero sum with one event", gates["G1"], f"{one} in {alone} transforms with K = 1")
    rep.item("G2: zero sums within 10 % of law 4 for all cases and every number of rows with a law of 100 or more", gates["G2"],
             ", ".join(f"{k} {v:.3f}" for k, v in tested.items()))
    rep.item("G3: zero sums of s_0 within 10 % of law 5 on 4 and 8 rows", gates["G3"],
             ", ".join(f"{k} rows {v:.3f}" for k, v in joint.items()))
    rep.equal("config.json: the gates", [(k, gates.get(k.split("_")[0]), v) for k, v in cfg["gates"].items()]
              + [("number of gates", 4, len(cfg["gates"]))])
    rep.equal("log: the gates", [(k, f"{k}: {'PASS' if v else 'FAIL'}" in lines, True) for k, v in cfg["gates"].items()])


# ---------------------------------------------------------------- F. law 4 and law 5 on 4 rows
def simulate(p, seed, true_inputs):
    """Transforms with K >= 1 and s_r = 0, r = 0 and 1: inputs uniform below q, or 13 independent bits."""
    rng, zero, done = np.random.default_rng([MY_SEED, *seed, int(true_inputs)]), np.zeros(2, np.int64), 0
    weights = (np.arange(1 << p.n)[:, None] >> np.arange(p.n) & 1).astype(bool)
    assert weights.shape == (len(p.K), p.n)
    while done < SIMULATED:
        size = 500_000
        K, s = np.zeros(size, np.int64), np.zeros((2, size), np.int64)
        x = rng.integers(0, Q, (p.n, size)) if true_inputs else None
        for d in range(BITS):
            one = (x >> d & 1) if true_inputs else (rng.random((p.n, size)) < ONE[d]).astype(np.int64)
            b = (one << np.arange(p.n)[:, None]).sum(0)
            K += p.K[b]
            s += p.V[:2, b] << d
        zero += ((s % Q == 0) & (K > 0)).sum(1)
        done += size
    return zero


def section_explanation(rep, rec, four, cache):
    rep.say("F. why law 4 is above the count on 4 rows")
    sums = np.zeros((6, TOP + 1))
    five, plain = np.zeros((3, 2)), np.zeros(2)
    for c, k, j, v in four:
        r, batch = rec[c], PARTS[c[0]][1]
        n = r["n"][k, j]
        (z5, e5), (z_in, _), (z_out, _) = v["parts"]
        sums += [n, r["zeros"][k, j], expected_zero_sums(n, v["zero"], v["every"]), expected_zero_sums(n, z5, e5),
                 expected_zero_sums(n, z_in, v["every"]), expected_zero_sums(n, z_out, v["every"])]
        five += batch * v["five"]
        plain += batch * np.array([v["zero"][5], z5[5]])
    sums[:, 0] = 0
    total = sums.sum(1)
    more, at5 = total[2] - total[3], sums[2, 5] - sums[3, 5]
    rep.item("4 rows, zero sums by K: law 4 has more than law 5, and most of the difference is at K = 5", more > 0 and at5 > 0.5 * more,
             f"{len(four)} instances and times; counted {total[1]:.0f}, law 4 {total[2]:.1f}, law 5 at the counted K {total[3]:.1f} "
             f"(count over law 5 {total[1] / total[3]:.3f}); difference {more:.1f}, at K = 5 {at5:.1f} (counted {sums[1, 5]:.0f}, "
             f"law 4 {sums[2, 5]:.1f}, law 5 {sums[3, 5]:.1f}); by K from 2 to 9 counted "
             + " ".join(f"{x:.0f}" for x in sums[1, 2:10]) + ", law 4 " + " ".join(f"{x:.1f}" for x in sums[2, 2:10])
             + ", law 5 " + " ".join(f"{x:.1f}" for x in sums[3, 2:10]))
    rep.item("4 rows: the zero sums of law 4 with an input whose four high bits are all one (7680 to 8191)", total[5] > 0,
             f"{total[5]:.1f} of {total[2]:.1f}, at K = 5 {sums[5, 5]:.1f} of {sums[2, 5]:.1f}; the other {total[4]:.1f} have possible "
             "inputs")
    weight = sum(1 << d for d in (12, 11, 10, 9, 0))
    rep.item("the weights of the digits 12, 11, 10, 9 and 0 add up to 7681", weight == Q, f"{weight}")
    share = (five[0, 0] - five[0, 1]) / (plain[0] - plain[1])
    rep.item("4 rows, K = 5 without a condition on K: five events of one line at these five digits are the difference of the two laws",
             0.9 < share < 1.1, f"law 4 {plain[0]:.1f}, law 5 {plain[1]:.1f}; of them the events of one line {five[0, 0]:.1f} and "
             f"{five[0, 1]:.1f}, {share:.3f} of the difference")
    rep.item("where the line is wrong only with a one of a certain input, law 5 has none of them: that input would be 7681 or more",
             five[1, 1] == 0 and five[1, 0] > 0.9 * five[0, 0], f"{five[1, 0]:.1f} of {five[0, 0]:.1f} in law 4, {five[1, 1]:.1f} in "
             f"law 5; lines that one input alone decides {five[2, 0]:.1f}")

    def chosen():
        """The places where the laws differ most for their size, and those with the most zero sums in law 5."""
        def chances(v):
            return v["zero"][1:].sum(), v["parts"][0][0][1:].sum()
        order = sorted(four, key=lambda f: -(chances(f[3])[0] - chances(f[3])[1]) ** 2 / max(chances(f[3])[0], 1e-12))
        found, seen = [], set()
        for some, limit in ((order, 6), (sorted(four, key=lambda f: -chances(f[3])[1]), 10)):
            for c, k, j, v in some:
                key = tuple(f"{x:.6e}" for x in chances(v))
                if key not in seen and len(found) < limit:
                    seen.add(key)
                    found.append((c, k, j, v))
        out = []
        for c, k, j, v in found:
            p = Patterns(cells(c, k)[0][j])
            none = v["every"][0]
            out.append((c, k, j, [v["refs"][r] - none for r in (0, 1)], v["joint"][:2],
                        simulate(p, (4, k, j), False), simulate(p, (4, k, j), True)))
        for c, k in ((("C", "hermes2", 8, 0), None), (("B", "hermes1", 8, 0), None)):
            z = rec[c]["by_digit"][:, :, 2:].sum(2)
            k, j = (int(v) for v in np.unravel_index(np.argmax(z), z.shape))
            p = Patterns(cells(c, k)[0][j])
            law4 = [(lambda zero, every: zero.sum() - every[0])(*law4_direct(p, r)) for r in (0, 1)]
            out.append((c, k, j, law4, [a - b for a, b in (law5_by_groups(p, r) for r in (0, 1))],
                        simulate(p, (8, k, j), False), simulate(p, (8, k, j), True)))
        return out
    places = cache("simulated", chosen)
    for title, count, law, other in (("13 independent bits: law 4", 5, 3, 4), ("inputs below q: law 5", 6, 4, 3)):
        for r in (0, 1):
            got = np.array([v[count][r] for v in places], float)
            want, not_want = (np.array([v[i][r] for v in places]) * SIMULATED for i in (law, other))
            z = (got - want) / np.sqrt(np.maximum(want, 1))
            far = (got - not_want) / np.sqrt(np.maximum(not_want, 1))
            rep.item(f"{title} holds for s_{r}, and the other law does not", np.abs(z).max() < 4 and np.abs(far).max() > 10,
                     f"{len(places)} instances and times (10 with 4 rows, 2 with 8), {SIMULATED} transforms each; zero sums "
                     + " ".join(f"{a:.0f}/{b:.1f}" for a, b in zip(got, want)) + f"; sum {got.sum():.0f} of {want.sum():.1f}, "
                     f"largest distance {np.abs(z).max():.1f} standard deviations; the other law gives {not_want.sum():.1f}, distance up "
                     f"to {np.abs(far).max():.0f}")


# ---------------------------------------------------------------- G. the Record
NUMBER = r"(\d{1,3}(?: \d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"


def shown(text, value):
    """The number in the text is my value rounded to the digits it shows."""
    text = text.replace(" ", "")
    unit = 10.0 ** -len(text.partition(".")[2])
    return abs(float(text) - float(value)) <= 0.5 * unit * (1 + 1e-9)


class Sentences:
    """The Record as one line; every sentence that I check is taken out, and no number may stay."""

    def __init__(self, rep, record):
        self.rep, self.left = rep, re.sub(r"\s+", " ", record)

    def check(self, name, pattern, values, holds=True, note=""):
        """`pattern` is the wording with {} for every number, `values` are mine in the same order; `holds`
        is what the words claim beside the numbers (only, no, most, at most, every)."""
        found = re.search(NUMBER.join(re.escape(v) for v in pattern.split("{}")), self.left)
        if not found:
            return self.rep.item(f"Record, {name}", False, f"wording not found: '{pattern[:90]}'")
        mine = [f"{v}" if isinstance(v, (int, np.integer)) else f"{v:.5g}" for v in values]
        bad = [f"{a} for {c}" for a, b, c in zip(found.groups(), values, mine) if not shown(a, b)]
        self.left = self.left[:found.start()] + " # " + self.left[found.end():]
        return self.rep.item(f"Record, {name}", not bad and len(values) == len(found.groups()) and holds,
                             (f"{len(values)} numbers, mine {', '.join(mine)}" if values else "words only")
                             + (f"; not my value: {'; '.join(bad)}" if bad else "") + ("" if holds else "; the words do not hold")
                             + (f"; {note}" if note else ""))


def of_both_directions(rec):
    """8 rows, every line calibrated by itself, K = 2: zero sums of law 2, and the part in which it draws one
    decision upwards and the same decision downwards."""
    total, digits = np.zeros(2), np.array([9, 4])
    for c, k, times in places_of(rec, 8, 1, 1):
        D = cells(c, k)[0] if c[3] == 1 else None
        for j in times if D else []:
            pr = decisions(Patterns(D[j]))
            up, down = (sum((v for level, v in pr if level * sign > 0), np.zeros((BITS, 8, 2))) for sign in (1, -1))
            both = 2 * ((up * down) @ digits).sum() / ((up + down) @ digits).sum() ** 2
            total += rec[c]["n"][k, j, 2] * np.array([zero_by_draws(mass_of(pr))[2], both])
    return total


def section_record(rep, protocol, run, rec, mine, signs, lines, log, cache):
    rep.say("G. the Record")
    S = Sentences(rep, protocol.partition("## Record")[2])
    count = {(r["cases"], r["K"]): r for r in mine["by_count"]}
    more = {k[0]: r for k, r in count.items() if k[1] == "2 and more"}
    pairs = {(r["cases"], r["pair"]): r for r in mine["pairs"]}
    refs = {(r["rows"], r["reference"]): r for r in mine["references"]}
    by_case, names = mine["cases"], [v[1] for v in CALIBRATIONS]
    classes = [class_name(a, b) for a, b in CLASSES if (a, b) not in ((2, TOP - 1), (2, None))]

    def place(r):
        return f"{r['part']} {r['device']} {r['rows']} rows {r['calibration']} {r['time']}"

    def text(r, law):
        """The count over a law with its interval, or what the law gives where the table has no ratio."""
        a, b, c = (r[k] for k in (f"over_{law}", f"{law}_lo", f"{law}_hi"))
        return f"law {r[f'law_{law}']:.1f}" if a is None else f"{a:.3f} ({b:.3f} to {c:.3f})"

    def holds(r, law):
        return r[f"over_{law}"] is None or r[f"{law}_lo"] <= 1 <= r[f"{law}_hi"]
    stamps = re.findall(r"\[\d+-\d+-\d+ (\d+):(\d+):\d+ JST\]", log)
    S.check("the run", "Run `" + run.name + "` ({}:{} to {}:{} JST): tables in `results/E25.1/" + run.name + "/`, log `logs/E25.1/E25.1_"
            + run.name + ".log`; {} cases at five times, {} transforms, the same events, wrong outputs and misses as in the records of "
            "E25 `" + Path(E25_RECORDS).parts[2] + "`. R0, G1, G2 and G3 PASS.", [int(v) for v in stamps[0] + stamps[-1]] + [
                len(CASES), sum(PARTS[c[0]][0] * PARTS[c[0]][1] * len(TIMES) for c in CASES)],
            all(any(re.fullmatch(rf"{g}_\w+: PASS", v) for v in lines) for g in ("R0", "G1", "G2", "G3")))
    # laws 4 and 5
    every, four = more["all"], more["4 rows"]
    middle = count["4 rows", "4-8"]
    large = [(n, k) for n in (8, 16, 32) for k in classes]
    S.check("law 4 on 8, 16 and 32 rows, laws 4 and 5 on 4 rows", "**Law 4 gives the counted zero sums on 8, 16 and 32 rows; on 4 rows it "
            "gives too many at 4 to 8 events, and law 5 corrects this**", [], all(holds(count[f"{n} rows", k], "digit") for n, k in large)
            and middle["digit_hi"] < 1 and all(holds(count["4 rows", k], "joint") for k in classes),
            f"1 is inside the interval of the count over law 4 in all {len(large)} classes with 8 rows or more, and over law 5 in all "
            f"with 4; 4 rows at 4 to 8 events: law 4 {text(middle, 'digit')}, law 5 {text(middle, 'joint')}, at 2 events law 4 "
            f"{text(count['4 rows', '2'], 'digit')}")
    S.check("law 4, all cases and by size", ": over the {} transforms with two events or more in the instances and times with laws there "
            "are {} zero sums against {} of law 4, a ratio of {} ({} to {}); {}, {} and {} on 8, 16 and 32 rows.", [every[k] for k in (
                "transforms", "zero_sums", "law_digit", "over_digit", "digit_lo", "digit_hi")]
            + [more[f"{n} rows"]["over_digit"] for n in (8, 16, 32)])
    S.check("4 rows", " On 4 rows it is {} ({} to {}), at 4 to 8 events {} against {}; law 5, which keeps the four highest bits of an "
            "input together, gives {} for the {} counted there, a ratio of {} ({} to {}), and {} at 4 to 8 events.", [
                four["over_digit"], four["digit_lo"], four["digit_hi"], middle["zero_sums"], middle["law_digit"], four["law_joint"],
                four["zero_sums"], four["over_joint"], four["joint_lo"], four["joint_hi"], middle["law_joint"]])
    a, b, c, d = ([refs[n, r][k] for r in range(4)] for k, n in (("over_joint_law", 4), ("over_joint_law", 8), ("over_law", 4),
                                                                 ("over_law", 8)))
    S.check("the references", " Without a condition on K law 5 gives {} to {} for the four references on 4 rows and {} to {} on 8 rows, "
            "where law 4 gives {} to {} and {} to {}.", [f(v) for v in (a, b, c, d) for f in (min, max)])
    # law 1 and the table
    low, high = classes[:-1], classes[-1]
    S.check("law 1 is right from 17 events on, wrong at two and three and on 32 rows", "**The closed form with equal mass (law 1) is right "
            "from 17 events on. At two and at three events it is wrong at every number of rows, and on 32 rows at every number up to 16.**",
            [], all(holds(count[f"{n} rows", high], "uniform") for n in ROWS) and not any(
                holds(count[f"{n} rows", k], "uniform") for n in ROWS for k in low[:2]) and not any(
                    holds(count["32 rows", k], "uniform") for k in low), "count over law 1 at 4, 8, 16 and 32 rows: " + "; ".join(
                        f"K = {k} " + ", ".join(text(count[f"{n} rows", k], "uniform") for n in ROWS) for k in classes))
    S.check("law 1 at K = 2", " two events and more, and the share of zero sums at K = 2, for which law 1 gives {}/q:",
            [zero_by_draws(uniform_mass())[2] * Q])
    S.check("the head of the table", "| rows, calibration | transforms | zero sums | share at K = 2, times q | law 1 | law 2 | law 3 | "
            "law 4 | |---|---|---|---|---|---|---|---|", [])
    for n, name in [(4, names[0])] + [(n, v) for n in ROWS[1:] for v in names]:
        r, two = more[f"{n} rows, {name}"], count[f"{n} rows, {name}", "2"]
        S.check(f"table, {n} rows, {name}", f"| {n}, {name} | {{}} | {{}} | {{}} ({{}} to {{}}) | {{}} | {{}} | {{}} | {{}} |", [
            r["transforms"], r["zero_sums"], two["share_times_q"], two["lo"], two["hi"]] + [r[f"over_{k}"] for k, _ in LAWS])
    r = more["4 rows, per line"]
    S.check("4 rows, per line", " With 4 rows calibrated line by line, {} transforms with two events or more have no zero sum; law 1 "
            "gives {} there and law 4 none.", [r["transforms"], r["law_uniform"]], r["zero_sums"] == 0 and r["law_digit"] < 0.05,
            f"law 4 {r['law_digit']:.2g}")
    a, b = more["16 rows"], more["32 rows"]
    S.check("law 1 on 16 and 32 rows", " The two calibrations together, the count is {} % below the closed form on 16 rows ({}, {} to {}) "
            "and above it on 32 rows ({}, {} to {}), at 2, at 3, at 4 to 8 and at 9 to 16 events.", [100 * (1 - a["over_uniform"])]
            + [r[k] for r in (a, b) for k in ("over_uniform", "uniform_lo", "uniform_hi")],
            all(count["32 rows", k]["uniform_lo"] > 1 for k in classes[:-1]))
    r = count["all", classes[-1]]
    S.check("from 17 events on", " From 17 events on the share is {}/q ({} to {}) over all cases.", [r["share_times_q"], r["lo"], r["hi"]])
    single = {k[0]: r for k, r in count.items() if k[1] == "2" and k[0].count(", ") == 3 and r["transforms"] >= 20000}
    low, high = (f(single, key=lambda k: single[k]["share_times_q"]) for f in (min, max))
    above = [k for k, r in single.items() if r["lo"] > zero_by_draws(uniform_mass())[2] * Q]
    S.check("the share at K = 2 by case", " In the {} cases with {} transforms or more that have exactly two events their share of zero "
            "sums is {}/q (`hermes1`, 4 rows, part B) to {}/q (`hermes2`, 32 rows, per line); three of them lie above {}/q with their "
                "interval.", [
                len(single), 20000, single[low]["share_times_q"], single[high]["share_times_q"], zero_by_draws(uniform_mass())[2] * Q],
            low == "hermes1, 4 rows, population, B" and high == "hermes2, 32 rows, per line, B" and len(above) == 3,
            f"{low}, {high}; above: {'; '.join(above)}")

    # why
    def at(n, how, kind, key):
        return pairs[f"{n} rows, {how}", kind][key]
    two = {n: [at(n, names[0], k, "cancelling_at_K_2") for k in ("one line", "one digit", "other")] for n in (4, 8)}
    S.check("pairs in one line", " with the population calibration {} % of the pairs of events at K = 2 lie in one line on 4 rows and {} "
            "% on 8 rows, and none of these pairs cancels, because the digits differ.", [100 * at(n, names[0], "one line", "share_at_K_2")
                                                                                  for n in (4, 8)],
            all(r["cancelling_at_K_2"] == 0 for (_, kind), r in pairs.items() if kind == "one line"))
    S.check("pairs that cancel", " Those that cancel come on these arrays mostly from one digit: {} of {} on 4 rows and {} of {} on 8 "
            "rows, though only {} % and {} % of the pairs at K = 2 lie in one digit.",
            [f(two[n]) for n in (4, 8) for f in (lambda v: v[1], sum)]
            + [100 * at(n, names[0], "one digit", "share_at_K_2") for n in (4, 8)], all(2 * v[1] > sum(v) for v in two.values()))
    a, b = ([at(n, names[0], "one digit", k) for n in ROWS] for k in ("over_independent_decisions", "over_the_digit_law"))
    S.check("pairs in one digit", " so with this calibration such pairs are {} to {} times as frequent as for independent decisions, and "
            "{} to {} times as frequent as law 4 gives.", [min(a), max(a), min(b), max(b)])
    r = [more[f"{n} rows, {names[1]}"] for n in (16, 32)]
    S.check("every line calibrated by itself", " With every line calibrated by itself {} % of the pairs at K = 2 still lie in one line on "
            "8 rows; on 16 and 32 rows {} % and {} % do, pairs in one digit are {} and {} times as frequent, and independent decisions "
            "come close to the count: law 3 gives {} ({} to {}) and {} ({} to {}).",
            [100 * at(n, names[1], "one line", "share_at_K_2") for n in (8, 16, 32)]
            + [at(n, names[1], "one digit", "over_independent_decisions") for n in (16, 32)]
            + [v[k] for v in r for k in ("over_decisions", "decisions_lo", "decisions_hi")], all(holds(v, "decisions") for v in r))
    # not as expected
    small, lined = [more[f"{n} rows, {names[0]}"] for n in (4, 8)], more[f"8 rows, {names[1]}"]
    S.check("law 2 errs in both directions", " law 2 errs in both directions on small arrays.", [], all(v["mass_lo"] > 1 for v in small)
            and lined["mass_hi"] < 1, "; ".join(f"{v['cases']} {text(v, 'mass')}" for v in small + [lined]))
    S.check("laws 2 and 3 with the population calibration", " With the population calibration laws 2 and 3 give too few zero sums on 4 "
            "and 8 rows, since they leave out that the lines of a digit are wrong together;", [], all(
                v[f"{k}_lo"] > 1 for v in small for k in ("mass", "decisions")), "law 3 " + "; ".join(text(v, "decisions") for v in small))
    both = cache("both_directions", lambda: of_both_directions(rec))
    S.check("laws 2 and 3 on 8 rows, per line", " with every line calibrated by itself law 2 gives {} on 8 rows where {} were counted, "
            "because it draws both directions of one decision, and law 3 gives {} ({}, {} to {}; {} instances).",
            [lined[k] for k in ("law_mass", "zero_sums", "law_decisions", "over_decisions", "decisions_lo", "decisions_hi",
                                "instances_with_zero_sums")], both[1] > 0.5 * lined["law_mass"],
            f"at K = 2 law 2 gives {both[0]:.1f}, {both[1]:.1f} of them from both directions of one decision")
    share = [signs[0][h] / signs[1][h] for h in (0, 1)]
    S.check("the signs of a pair in one line", " The reason that I gave for a pair in one line, the same sign, holds almost always with "
            "the population calibration only; with every line calibrated by itself about half of these pairs have opposite signs "
            "(independent check), and they cannot cancel because their digits differ.", [], share[0] < 0.01 and 0.4 < share[1] < 0.6,
            f"opposite signs: {share[0]:.1%} with the population calibration, {share[1]:.1%} with every line calibrated by itself")
    # few instances
    held = ("instances_with_zero_sums", "instances_with_half_of_them")
    S.check("instances that hold the zero sums", " on 4 rows {} instances have any and {} hold half of them, on 8 rows {} and {}, on 16 "
            "rows {} and {}, on 32 rows {} and {}. With 8 rows calibrated line by line {} instances have any and {} hold half.",
            [more[f"{n} rows"][k] for n in ROWS for k in held] + [lined[k] for k in held])

    def without(cases, instances, laws):
        """Share of zero sums and ratios to laws without the instances that hold most: their relative changes,
        and what the zero sums that stay allow (two standard deviations)."""
        v = [by_instance(rec, cases, lambda r: lawful(r, k, np.arange(2, TOP + 1)).sum((1, 2))) for k in ["zeros", "n"] + laws]
        rest = np.argsort(-v[0])[instances:]
        return [v[0][rest].sum() / x[rest].sum() / (v[0].sum() / x.sum()) - 1 for x in v[1:]], 2 / math.sqrt(v[0][rest].sum())
    a, room_a = without([c for c in CASES if c[2] == 4], four[held[1]], ["by_digit", "by_joint"])
    b, room_b = without([c for c in CASES if c[2:] == (8, 1)], lined[held[1]], ["by_digit"])
    S.check("the ratios rest on them far less", " A share on 4 rows, and on 8 rows calibrated line by line, is therefore one of these "
            "instances and not of the device, and its interval in the table above is too narrow; the ratio to laws 4 and 5, which "
            "compares every instance with itself, rests on them far less.", [],
            max(abs(v) for v in a[1:]) < abs(a[0]) / 3 and abs(b[1]) < room_b,
            f"without the instances that hold half: 4 rows, share {a[0]:+.1%}, ratio to law 4 {a[1]:+.1%}, to law 5 {a[2]:+.1%} (the zero "
            f"sums left allow {room_a:.1%}); 8 rows, per line, share {b[0]:+.1%}, ratio to law 4 {b[1]:+.1%} (they allow {room_b:.1%})")
    S.check("the spread of the count alone", " The count alone would spread the ratio to law 4 on 4 rows over {} to {} and that to law 5 "
            "over {} to {}.", [four[k] for k in ("digit_count_lo", "digit_count_hi", "joint_count_lo", "joint_count_hi")])
    # by case and time
    ratios = {place(r): r["counted_with_law_times_q"] / r["closed_form_times_q"] for r in by_case
              if r["closed_form_times_q"] is not None and r["zero_sums"] >= 100}
    S.check("count over the closed form", " where {} zero sums or more were counted and the laws exist, the count is {} to {} times the "
            "closed form with the counted numbers of events.", [100, min(ratios.values()), max(ratios.values())], True,
            f"{len(ratios)} cases and times, {min(ratios, key=ratios.get)} and {max(ratios, key=ratios.get)}")
    ratios = [r["closed_form_poisson_times_q"] / r["closed_form_times_q"] for r in by_case
              if r["closed_form_times_q"] is not None and r["transforms_with_events"] >= 20000]
    S.check("Poisson numbers", " The closed form with Poisson numbers of the same mean is {} to {} times that with the counted ones where "
            "{} transforms or more have events.", [min(ratios), max(ratios), 20000], True, f"{len(ratios)} cases and times")
    var = [(r["variance_over_mean_within"], r["rows"]) for r in by_case if r["transforms_with_events"] and r["mean_K"] <= LAW_TO]
    on4 = [v for v, n in var if n == 4]
    S.check("variance of K", " Up to {} events per transform the variance of K is {} to {} times its mean, and below the mean on 4 rows "
            "in every case.", [LAW_TO, min(var)[0], max(var)[0]], max(on4) < 1,
            f"{len(var)} cases and times; 4 rows: {len(on4)}, at most {max(on4):.3f}")
    # the references alone
    row = {place(r): r for r in by_case if r["wrong_outputs"]}
    miss = {(k, i): r[f"miss_s{i}_times_q"] for k, r in row.items() for i in range(4)}
    top = max((k for k in miss if k[1] == 0), key=miss.get)
    S.check("s_0 alone", " s_0 misses at most {}/q of the wrong outputs (`pcmlike`, 32 rows, per line, 1 h), {} %.", [
        miss[top], 100 * miss[top] / Q], top[0] == "B pcmlike 32 rows per line 1 h", top[0])
    a, b, other = (row[k] for k in ("B pcmlike 8 rows population 1 day", "C hermes1 4 rows population 30 days",
                                    "B hermes1 4 rows population 30 days"))

    def values(r, i):
        return [r[f"miss_s{i}_times_q"], r[f"lo_s{i}"], r[f"hi_s{i}"]]

    def largest(case, j, i, instances):
        v = np.sort(rec[case]["silent"][:, j, i])[::-1]
        return v[:instances].sum() / v.sum()
    held = [largest(("B", "pcmlike", 8, 0), 2, 1, 1), largest(("B", "pcmlike", 8, 0), 2, 3, 1), largest(("C", "hermes1", 4, 0), 3, 2, 4)]
    S.check("the weakest reference on small arrays", " On small arrays single instances make another reference the weakest: s_1 and s_3 "
            "miss {}/q ({} to {}) for `pcmlike` with 8 rows, population, after 1 day, where s_0 misses {}/q ({} to {}), and s_2 {}/q ({} "
            "to {}) for `hermes1` with 4 rows after 30 days in part C but {}/q in part B.", values(a, 1) + values(a, 0) + values(b, 2) + [
                other["miss_s2_times_q"]], all(shown(t, v) for t, v in zip(("47", "0", "161"), values(a, 3))) and min(held) > 0.9
            and a["miss_s2_times_q"] < a["miss_s1_times_q"] and max(b[f"miss_s{i}_times_q"] for i in (0, 1, 3)) < b["miss_s2_times_q"],
            f"one instance holds {held[0]:.1%} and {held[1]:.1%} of the misses of s_1 and s_3, four hold {held[2]:.1%} of those of s_2")
    v = {k: x for k, x in miss.items() if k[1] and row[k[0]]["rows"] >= 16}
    S.check("s_1 to s_3 on 16 and 32 rows", " On 16 and 32 rows s_1 to s_3 miss at most {}/q.", [max(v.values())], True,
            f"{len(v)} values, s_{max(v, key=v.get)[1]} of {max(v, key=v.get)[0]}")
    v = [x for k, x in miss.items() if row[k[0]]["mean_K"] > LAW_TO]
    S.check("above 50 events", " Above {} events per transform each reference misses {}/q to {}/q.", [LAW_TO, min(v), max(v)], True,
            f"{len(v)} values")
    S.check("right outputs", " {} of the {} zero sums ({} %) have a right output, their events having cancelled inside the outputs.", [
        every["right_outputs"], every["zero_sums"], 100 * every["right_outputs"] / every["zero_sums"]])
    # the range of E7
    shares = {(r["cell_bits"], r["dac_bits"]): Q / int(r["alphabet"]) for r in read_csv(ROOT / GEOMETRIES)}
    least = [k for k, v in shares.items() if v == min(shares.values())]
    S.check("the range of E7", "What this says about a range such as {}/q to {}/q** (E7): these are the closed form for two independent "
            "and equally likely contributions in sixteen storage geometries, not limits for an array.",
            [min(shares.values()), max(shares.values())],
            len(shares) == 16)
    r = [count[f"{n} rows", "2"] for n in ROWS]
    S.check("the geometry of 154/q", " Here, with 1-bit cells and digits, one of the geometries of {}/q, the share at two "
            "events is about {}/q on 4 rows, {}/q ({} to {}) on 8, {}/q ({} to {}) on 16 and {}/q ({} to {}) on 32 rows.",
            [shares["1", "1"], r[0]["share_times_q"]] + [v[k] for v in r[1:] for k in ("share_times_q", "lo", "hi")],
            len(least) > 1 and ("1", "1") in least,
            f"{len(least)} of the sixteen geometries give it (bits of a cell and of a digit: {', '.join('-'.join(k) for k in least)})")
    with np.load(ROOT / E25_RECORDS) as z:
        heads = {k.partition("__")[0] for k in z.files if k.split("_")[2] == "2b"}
        kept = {(k[0], z[f"{k}__silent_s0"].shape[0], int(z[f"{k}__K"][0, 0].sum())) for k in heads}
    columns = read_csv(ROOT / E25_EVENTS)[0]                           # the only table of E25 with 2-bit cells
    S.check("the other geometries", " The other geometries are not compared here: E25 counts the events of 2-bit cells, and their misses "
            "of s_0 stand only in its records ({} instances with {} inputs), in no table.", [v for k in kept for v in k[1:]],
            len(kept) == 1 and not [k for k in columns if "silent" in k or "miss" in k], f"{len(heads)} cases of part A with 2-bit cells")
    S.check("R3 and R4", " - **R3** and **R4** (`experiments/E25.1/independent/e25_1_check.py`; `independent_check.txt`): PASS on every "
            "item.",
            [], not rep.failed, f"{rep.passed} items before this one, {len(rep.failed)} fail")
    # what is left may hold names only
    names = r"\bs_\d|\bE\d+(\.\d+)?\b|\bR\d\b|\bG\d\b|\blaws? \d( (to|and) \d)?|K = 2|hermes\d|\b\d+(, \d+)* and \d+ rows|\b\d+ rows"
    over_numbers = re.findall(r".{0,30}\d.{0,20}", re.sub(names, " ", S.left))
    rep.item("Record: no number is left over", not over_numbers, "; ".join(over_numbers) or f"{len(S.left)} characters of words are left")
    rep.say("      words without a number that I do not check: " + " / ".join(
        v.strip(" *-;:.,|") for v in S.left.split("#") if re.search(r"[a-z]{3}", v)))


# ---------------------------------------------------------------- main
def caching(folder):
    def cache(name, make):
        path = Path(folder) / f"{name}.pkl" if folder else None
        if path and path.exists():
            return pickle.loads(path.read_bytes())
        value = make()
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pickle.dumps(value))
        return value
    return cache


def check(run, log_path, protocol, cache, quiet=False, mine=None):
    """All sections. `mine`: my tables of the same records, if I have them already."""
    rep = Report(quiet)
    rep.say(f"Independent check of E25.1, run {run.name}")
    cfg, lines = section_run(rep, run, log_path)
    rec, extra = load_records(run)
    tables = {name: read_csv(run / f"{name}.csv") for name in TABLES}
    signs = section_records(rep, rec, extra, cache)
    four, law1 = section_laws(rep, rec, cache)
    mine = section_tables(rep, rec, tables, law1, mine)
    section_gates(rep, rec, mine, cfg, lines)
    section_explanation(rep, rec, four, cache)
    section_record(rep, protocol.read_text(encoding="utf-8"), run, rec, mine, signs, lines, log_path.read_text(encoding="utf-8"), cache)
    rep.total()
    return rep, mine


# ---------------------------------------------------------------- planted errors
def edit_cell(path, where, column, value):
    rows = read_csv(path)
    hit = [r for r in rows if all(r[k] == v for k, v in where.items())]
    assert len(hit) == 1 and hit[0][column] != value, (where, column, len(hit))
    hit[0][column] = value
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def edit_records(run, name, change):
    path = run / "records" / "cases.npz"
    with np.load(path) as z:
        all_of = {k: z[k] for k in z.files}
    all_of[name] = change(all_of[name].copy())
    np.savez(path, **all_of)


def two_events_of_one_decision(c, k, j, n):
    """Law 3 with the two directions of a decision as two events that do not exclude each other."""
    pr = decisions(Patterns(cells(c, k)[0][j]))
    none = 1 - sum(v for _, v in pr)
    odds = [(level, v / none) for level, v in pr]
    J = nothing(TOP - 1)
    for d in range(BITS):
        for s in range(BITS):
            for level, v in odds:
                for w in v[s, :, int(d >= 9)]:
                    if w:
                        new = J.copy()
                        new[1:] += w * turned(J[:-1], (level << (s + d)) % Q)
                        J = new
    return n[:TOP] * np.where(J.sum(1) > 0, J[:, 0] / np.where(J.sum(1) > 0, J.sum(1), 1), 0)


def selftest(folder, run, log_path, cache):
    """Every planted error is made in a fresh copy and has to make items fail that pass without it."""
    rep = Report()
    rep.say(f"E25.1 self-test of the independent check, copies of {run.name}")

    def result(name, change=None, mine=None):
        base = folder / name
        shutil.rmtree(base, ignore_errors=True)
        copy = base / run.name
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns("partial", "independent_check.txt"))
        log, protocol = base / "run.log", base / "protocol.md"
        shutil.copy(log_path, log)
        shutil.copy(ROOT / PROTOCOL, protocol)
        if change:
            change(copy, log, protocol)
        out = check(copy, log, protocol, cache, quiet=True, mine=mine)
        shutil.rmtree(base)
        return out
    clean, mine = result("unchanged")
    before = {v for v in clean.lines if v.startswith("FAIL")}
    rep.item("the unchanged copy: its failing items are not counted below", True,
             f"{clean.passed} PASS, {len(clean.failed)} FAIL {clean.failed or ''}".strip())

    def planted(name, text, change, records=False):
        q, _ = result(name, change, None if records else mine)
        new = [v[6:] for v in q.lines if v.startswith("FAIL") and v not in before]
        rep.item(f"planted: {text}", new, f"{len(new)} items fail: " + " | ".join(v[:110] for v in new[:4])
                 + (" | ..." if len(new) > 4 else "") if new else "not caught")

    first = {(r["cases"], r["K"]): r for r in mine["by_count"]}
    planted("count", "one zero sum more at K = 2 on 8 rows in by_count.csv", lambda c, *_: edit_cell(
        c / "by_count.csv", {"cases": "8 rows", "K": "2"}, "zero_sums", str(first["8 rows", "2"]["zero_sums"] + 1)))
    planted("law", "law 4 for all cases at K = 2 in by_count.csv 0.1 % too high", lambda c, *_: edit_cell(
        c / "by_count.csv", {"cases": "all", "K": "2"}, "law_digit", f"{1.001 * first['all', '2']['law_digit']:.1f}"))
    planted("interval", "the exact interval in place of the one over the instances, 4 rows, K = 2 and more", lambda c, *_: edit_cell(
        c / "by_count.csv", {"cases": "4 rows", "K": "2 and more"}, "hi", f"{first['4 rows', '2 and more']['exact_hi']:.3f}"))
    planted("half", "one instance more to hold half of the zero sums on 4 rows", lambda c, *_: edit_cell(
        c / "by_count.csv", {"cases": "4 rows", "K": "2 and more"}, "instances_with_half_of_them",
        str(first["4 rows", "2 and more"]["instances_with_half_of_them"] + 1)))
    planted("spread", "the spread of the count over law 4 in the column of law 5, 4 rows", lambda c, *_: edit_cell(
        c / "by_count.csv", {"cases": "4 rows", "K": "2 and more"}, "joint_count_lo",
        f"{first['4 rows', '2 and more']['digit_count_lo']:.3f}"))
    planted("poisson", "the closed form with the counted K in the column for Poisson numbers", lambda c, *_: edit_cell(
        c / "cases.csv", {"part": "C", "device": "hermes1", "time": "0"}, "closed_form_poisson_times_q",
        read_csv(c / "cases.csv")[-15]["closed_form_times_q"]))
    planted("reference", "law 4 in the column of law 5, 4 rows, s_1", lambda c, *_: edit_cell(
        c / "references.csv", {"rows": "4", "reference": "1"}, "joint_law", read_csv(c / "references.csv")[1]["digit_law"]))
    planted("gate", "gate G3 as failed in config.json", lambda c, *_: (c / "config.json").write_text(
        re.sub(r'("G3[^"]*": )true', r"\1false", (c / "config.json").read_text())))

    def moved(v):
        i, j = np.argwhere(v[:, :, 2] > 0)[0]
        v[i, j, 2:4] += [-1, 1]
        return v
    planted("record", "one count of the Record with two digits exchanged", lambda c, log, protocol: protocol.write_text(
        protocol.read_text(encoding="utf-8").replace("809 of the", "890 of the"), encoding="utf-8"))
    planted("word", "a sentence of the Record with another range: 1.5/q above 50 events as 1.4/q", lambda c, log, protocol: (
        protocol.write_text(protocol.read_text(encoding="utf-8").replace("0.6/q to 1.5/q", "0.6/q to 1.4/q"), encoding="utf-8")))

    planted("moved", "one zero sum moved from K = 2 to K = 3 in the records", lambda c, *_: edit_records(
        c, "C_pcmlike_16_0__zeros", moved), records=True)

    def half(v):
        i, j = np.argwhere(v[:, :, 5] > 0.05)[0]
        v[i, j, 5] /= 2
        return v
    planted("digit", "law 4 at K = 5 halved for one instance and time with 4 rows in the records", lambda c, *_: edit_records(
        c, "C_hermes1_4_0__by_digit", half), records=True)
    case = ("B", "pcmlike", 16, 1)

    def both(v):
        with np.load(run / "records" / "cases.npz") as z:
            n = z["B_pcmlike_16_1__n"]
        v[3, 3, :TOP] = two_events_of_one_decision(case, 3, 3, n[3, 3])
        return v
    planted("directions", "law 3 with both directions of one decision as two events, one instance and time", lambda c, *_: edit_records(
        c, "B_pcmlike_16_1__by_decisions", both), records=True)

    def exchanged(v):
        k = PARTS["B"][0] // 7
        v[k, 4] = v[k, 4][[1, 0, 2]]
        return v
    planted("pairs", "pairs in one line and in one digit exchanged for one instance and time in the records", lambda c, *_: edit_records(
        c, "B_hermes2_16_0__pairs", exchanged), records=True)
    rep.total()
    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--cache", default=None, metavar="DIR")
    ap.add_argument("--selftest", default=None, metavar="DIR")
    a = ap.parse_args()
    run = Path(a.run)
    log_path = ROOT / "logs" / "E25.1" / f"E25.1_{run.name}.log"
    if a.selftest:
        sys.exit(bool(selftest(Path(a.selftest), run, log_path, caching(a.cache)).failed))
    rep, _ = check(run, log_path, ROOT / PROTOCOL, caching(a.cache))
    (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
