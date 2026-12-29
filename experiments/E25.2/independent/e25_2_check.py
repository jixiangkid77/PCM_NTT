#!/usr/bin/env python3
"""Independent check of E25.2 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E25.2, with the protocols of E25 and E25.1 for the transforms and
the laws. The deviations of the cells come from the functions of E25 (`calibration`, `deviations`), because
the instances are those of E25; from src/pcm_ntt I import the transform matrix and the intervals. The
alphabets, the read of the array, the events, the sums, the laws and the pairs are mine.
src/pcm_ntt/digit_law.py and the scripts of this experiment are not imported. Run it from the top of the
repository:

    python3 -B experiments/E25.2/independent/e25_2_check.py --run results/E25.2/<run>

It writes <run>/independent_check.txt: one line per item, PASS or FAIL with the numbers, and the total.
`--selftest DIR` plants errors in copies under DIR and shows that the items catch them; it writes nothing
into the run. `--cache DIR` keeps my long computations for a second start.

What I check:
 A. the run: the numbers of the plan, the hashes of the code, the tables of the log against the csv files;
 B. the records: one instance of every one of the 192 cases built again from its seed. The array is read as a
    converter reads it: every sum of a line, cells with their deviations times digits, to the nearest integer;
    the outputs are put together from these integers and compared with the exact transform, and the sums s_r
    come from the outputs and the inputs. All records against each other, and those with cells and digits of
    one bit against E25.1;
 C. the alphabets and the closed form of the sixteen geometries, one draw after the other. The law of the
    digits for digits of any width: K and the sum of every pattern of the digit values of the inputs, weighted
    with the exact chances of these values, give a table [number of events, sum mod q] for every digit; the
    tables are convolved on Z_q (as sequences of integers, folded at q) and two halves meet at the sum 0. No
    character is used. Where the run draws the patterns I draw several sets of my own and compare within
    their spread;
 D. every row and column of the five tables from the records;
 E. the gates;
 F. why digits of several bits raise the share of zero sums at two events: the transforms with two events
    again, their pairs by position against the records of the pairs, and which of them cancel; the same share
    for decisions that are wrong independently of each other;
 G. the classes on 4 rows where the count lies outside the interval of chance: the law with whole inputs
    (the digits that hold the four highest bits of an input together), and transforms whose digits come from
    inputs of their own, for which the law of the digits is exact;
 H. the Record: every sentence with its wording, its numbers from my values and what its words claim.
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
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.transform import stage_matrix  # noqa: E402

PROTOCOL = "experiments/E25.2/E25_2_protocol.md"
E25_1_RECORDS = "results/E25.1/20261229_2134/records/cases.npz"
E25_1_BY_COUNT = "results/E25.1/20261229_2134/by_count.csv"
E7_GEOMETRIES = "results/E7/20261224_2201/geometries.csv"
Q, BITS, N, TOP = 7681, 13, 256, 17                       # TOP: the class of 17 events and more
CELLS, DIGITS, ROWS = [1, 2, 3, 4], [1, 2, 4, 8], [4, 8]
MODELS = ["hermes1", "hermes2", "pcmlike"]
CALIBRATIONS = [("two-point, population", "population"), ("two-point, per line", "per line")]
TIMES = ["0", "1 h", "1 day", "30 days", "1 year"]
INSTANCES, BATCH, PART = 128, 2048, 1
CASES = [(w, d, m, n, c) for w in CELLS for d in DIGITS for m in MODELS for n in ROWS for c in (0, 1)]
CLASSES = [(2, 2), (3, 3), (4, 8), (9, 16), (2, None)]
LAW_TO, SMALLEST_LAW, TOLERANCE, ALL_PATTERNS = 50, 5, 0.1, 65536
RECORDS = ["n", "zeros", "right", "by_uniform", "by_digit", "K", "several", "outside", "wrong", "silent", "with_law", "unseen"]
TABLES = ["geometries", "cases", "zero_sums"]
MY_SEED, BLOCKS = 252901, 8
SIMULATED = 2_000_000                                      # transforms for each place and kind of inputs of section G
INTERVALS = re.compile(r"(^|_)(lo|hi)$")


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
    for title, cols in (("counts, shares and laws", [c for c in known if not INTERVALS.search(c)]),
                        ("intervals", [c for c in known if INTERVALS.search(c)])):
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
    missing = [c for c in columns if c not in mine[0]]
    rep.item(f"{name}: every column is recounted", not missing, f"{len(columns)} columns"
             + (f", not covered: {missing}" if missing else ""))


# ---------------------------------------------------------------- the array
def key(c):
    return "_".join(str(v) for v in c)


def case_name(c):
    return f"{c[0]}-bit cells, {c[1]}-bit digits, {c[2]}, {c[3]} rows, {CALIBRATIONS[c[4]][1]}"


def parts(bits):
    """Number of slices or digits of an entry of 13 bits."""
    return -(-BITS // bits)


def slices_of(n, w):
    W = stage_matrix(n, Q, devices.OMEGA, N)
    return [(W >> w * s) & ((1 << w) - 1) for s in range(parts(w))]


def digit(x, d, t):
    return x >> d * t & ((1 << d) - 1)


_calibrated = {}


def cells(case, k):
    """Deviations of the cells in levels [time][slice] of instance k, and the generator, which gives the inputs
    next. Both come from E25, part B; they do not depend on the width of the digits."""
    w, _, name, n, how = case
    if (name, w) not in _calibrated:
        _calibrated[name, w] = devices.calibration(name, w)
    array = type("Array", (), {"slices": slices_of(n, w)})
    rng = np.random.default_rng([devices.C.SEED, MODELS.index(name), w, n, PART, k])
    return devices.deviations(array, name, w, _calibrated[name, w], rng, CALIBRATIONS[how][0], None), rng


def alphabet_of(w, d):
    """The values that one wrong level can add to an output."""
    up = {pow(2, w * s + d * t, Q) for s in range(parts(w)) for t in range(parts(d))}
    return np.array(sorted(up | {Q - v for v in up}))


def weights_of_references(n):
    w = pow(devices.OMEGA, N // n, Q)
    return np.array([[pow(w, (-r * i) % n, Q) for i in range(n)] for r in range(4)], dtype=np.int64)


def inputs(n, rng):
    return np.concatenate([rng.integers(0, Q, (n, 512)) for _ in range(BATCH // 512)], axis=1)


def read_array(case, D, x):
    """The transforms of the inputs x as the converter reads them: my counts for one instance and time, and the
    events as [transform, row, slice, digit, levels]."""
    w, d, _, n, _ = case
    S, y, K, events = slices_of(n, w), np.zeros((n, x.shape[1]), np.int64), np.zeros(x.shape[1], np.int64), []
    for t in range(parts(d)):
        v = digit(x, d, t)
        for s, cell in enumerate(S):
            exact = cell @ v
            read = np.rint(exact + D[s] @ v.astype(float)).astype(np.int64)
            y += read << (w * s + d * t)
            row, at = np.nonzero(read != exact)
            K += np.bincount(at, minlength=len(K))
            events.append(np.stack([at, row, np.full(len(at), s), np.full(len(at), t), (read - exact)[row, at]]))
    at, row, s, t, level = events = np.concatenate(events, axis=1)
    error = (y - stage_matrix(n, Q, devices.OMEGA, N) @ x) % Q
    s_r = (weights_of_references(n) @ y - n * x[:4]) % Q                    # n x_r is the weighted sum of right outputs
    zero, wrong, group = s_r[0] == 0, (error != 0).any(0), np.minimum(K, TOP)

    def classes(mask):
        return np.bincount(group[mask], minlength=TOP + 1)
    counts = dict(n=classes(K >= 0), zeros=classes(zero), right=classes(~wrong), K=K.sum(), several=(np.abs(level) > 1).sum(),
                  outside=(~np.isin((level << (w * s + d * t)) % Q, alphabet_of(w, d))).sum(), wrong=wrong.sum(),
                  silent=((s_r == 0) & wrong).sum(1))
    return counts, events, K, zero


# ---------------------------------------------------------------- the laws
def chances_of_digit(d, t):
    """Exact chance of every value of digit t of an input that is uniform below q."""
    return np.bincount(digit(np.arange(Q), d, t), minlength=1 << d) / Q


def together(p, n):
    """Chance of every pattern of n inputs, the last input counting fastest."""
    out = np.ones(1)
    for _ in range(n):
        out = np.multiply.outer(out, p).ravel()
    return out


def sums_of_lines(A, d):
    """Deviation of the sum of every line (row of A) for all patterns of the digit values of the inputs."""
    R, values = np.zeros((len(A), 1)), np.arange(1 << d, dtype=float)
    for i in range(A.shape[1]):
        R = (R[:, :, None] + np.multiply.outer(A[:, i], values)[:, None, :]).reshape(len(A), -1)
    return R


class Patterns:
    """Number of events K and sum V of one digit for all patterns, or for the drawn patterns of digit values;
    V is without the factor 2^(d t) of the digit."""

    def __init__(self, D, w, d, drawn=None):
        self.n, self.w, self.d = len(D[0]), w, d
        for s, A in enumerate(D):
            L = np.rint(sums_of_lines(A, d) if drawn is None else A @ drawn)
            if s == 0:
                self.K, self.V = np.zeros((2, L.shape[1]), np.int64)
            self.K += np.count_nonzero(L, axis=0)
            self.V += L.sum(0).astype(np.int64) << w * s


def table_of(K, V, P):
    """[min(K, TOP), sum mod q] of one digit."""
    return np.bincount(np.minimum(K, TOP) * Q + V % Q, weights=P, minlength=(TOP + 1) * Q).reshape(TOP + 1, Q)


def convolve(A, B, m=16384):
    """Law of two independent parts: the sums as integers from 0 to 2 q - 2, folded at q."""
    a, b, C = np.fft.rfft(A, m), np.fft.rfft(B, m), np.zeros((TOP + 1, m // 2 + 1), complex)
    for i in np.flatnonzero(A.any(1)):
        for j in np.flatnonzero(B.any(1)):
            C[min(i + j, TOP)] += a[i] * b[j]
    c = np.fft.irfft(C, m)
    out = c[:, :Q].copy()
    out[:, :Q - 1] += c[:, Q:2 * Q - 1]
    return out


def meet(A, B):
    """P(sum 0, class of K) and P(class of K) from the laws of two independent parts."""
    both, every = A @ np.concatenate([B[:, :1], B[:, :0:-1]], axis=1).T, np.multiply.outer(A.sum(1), B.sum(1))
    at = np.minimum(np.add.outer(np.arange(TOP + 1), np.arange(TOP + 1)), TOP).ravel()
    return np.bincount(at, weights=both.ravel()), np.bincount(at, weights=every.ravel())


def law_of(tables):
    half = (len(tables) + 1) // 2
    A, B = tables[0], tables[half]
    for T in tables[1:half]:
        A = convolve(A, T)
    for T in tables[half + 1:]:
        B = convolve(B, T)
    return meet(A, B)


def law_of_digits(p):
    """The digits independent of each other, every value of a digit with its exact chance."""
    return law_of([table_of(p.K, p.V << p.d * t, together(chances_of_digit(p.d, t), p.n)) for t in range(parts(p.d))])


def law_from_draws(D, w, d, rng):
    """The same with 65 536 patterns of my own for every digit."""
    tables = []
    for t in range(parts(d)):
        p = Patterns(D, w, d, digit(rng.integers(0, Q, (len(D[0]), ALL_PATTERNS)), d, t).astype(float))
        tables.append(table_of(p.K, p.V << d * t, np.full(ALL_PATTERNS, 1 / ALL_PATTERNS)))
    return law_of(tables)


_whole = {}


def law_of_whole_inputs(p):
    """4 rows: the digits that hold the bits 9 to 12 of an input stay together. An input below 7680 is
    2^b h + l with every h and l equally likely (b the lowest bit of these digits, h from 0 to 14 for b = 9 and
    to 29 for b = 8); the input 7680 is left out. The digits below are independent of all others."""
    n, d, first = p.n, p.d, 9 // p.d
    if (n, d) not in _whole:
        h = np.stack(np.meshgrid(*[np.arange((Q - 1) >> d * first)] * n, indexing="ij")).reshape(n, -1)
        at = []
        for t in range(first, parts(d)):
            of = np.zeros(h.shape[1], np.int64)
            for v in digit(h, d, t - first):
                of = (of << d) + v
            at.append(of)
        _whole[n, d] = at
    at = _whole[n, d]
    K, V = sum(p.K[v] for v in at), sum(p.V[v] << d * (first + i) for i, v in enumerate(at))
    high = table_of(K, V, np.full(len(K), 1 / len(K)))
    low = None
    for t in range(first):
        T = table_of(p.K, p.V << d * t, np.full(len(p.K), 1 / len(p.K)))
        low = T if low is None else convolve(low, T)
    return meet(low, high)


def expected_zero_sums(n, law):
    """Counted transforms of every class of K times P(sum 0 | class)."""
    zero, every = law
    return np.where((every > 0) & (n > 0), n * zero / np.where(every > 0, every, 1), 0.0)


def closed_form(A):
    """P(K independent draws from A sum to 0) for K = 0 to 16, one draw after the other, and 1/q for more."""
    laws = [np.eye(1, Q)[0]]
    for _ in range((TOP - 1) // 2):
        laws.append(sum(np.roll(laws[-1], int(a)) for a in A) / len(A))
    back = [np.concatenate([p[:1], p[:0:-1]]) for p in laws]
    return np.array([laws[k // 2] @ back[k - k // 2] for k in range(TOP)] + [1 / Q])


# ---------------------------------------------------------------- A. the run
def table_lines(rep, title, lines, run, tables):
    bad, rows = [], 0
    for name in tables:
        at, table = lines.index(name) + 1, read_csv(run / f"{name}.csv")
        for k, r in enumerate([dict(zip(table[0], table[0]))] + table):
            rows += 1
            if lines[at + k].split() != " ".join(r.values()).split():
                bad.append(f"{name} row {k}")
    rep.item(f"{title}: its tables equal the csv files", not bad,
             f"{', '.join(tables)}, {rows} lines, {len(bad)} differ" + ("; " + "; ".join(bad[:6]) if bad else ""))


def section_run(rep, run, logs):
    rep.say("A. the run and its files")
    cfg, pairs_cfg = (json.loads((run / f).read_text()) for f in ("config.json", "config_pairs.json"))
    c = cfg["config"]
    rep.equal("config.json: numbers of the protocol", [
        ("q", Q, c["Q"]), ("N", N, c["N"]), ("cells", CELLS, c["CELL_BITS"]), ("digits", DIGITS, c["DIGIT_BITS"]),
        ("rows", ROWS, c["ROWS"]), ("devices", MODELS, c["DEVICES"]), ("calibrations", [v[0] for v in CALIBRATIONS], c["CALIBRATIONS"]),
        ("seed", devices.C.SEED, c["SEED"]), ("part B", PART, c["PART"]), ("instances", INSTANCES, c["INSTANCES"]),
        ("inputs", BATCH, c["BATCH"]), ("references", 4, c["REFERENCES"]), ("laws by K up to", TOP - 1, c["K_MAX"]),
                                                       ("laws up to events per transform", LAW_TO, c["LAW_TO"]),
        ("all patterns up to", ALL_PATTERNS, c["ENUMERATE_TO"]), ("drawn patterns", ALL_PATTERNS, c["PATTERNS"]),
        ("smallest law", SMALLEST_LAW, c["SMALLEST_LAW"]), ("G2 within", TOLERANCE, c["G2_TOLERANCE"]),
        ("classes", [list(v) for v in CLASSES], c["CLASSES"])])
    for name, files in (("config.json", cfg["files"]), ("config_pairs.json", pairs_cfg["files"])):
        rep.equal(f"{name}: SHA-256 of the code against the repository",
                  [(f, hashlib.sha256((ROOT / f).read_bytes()).hexdigest(), h) for f, h in files.items()])
    lines = [[re.sub(r"^\[[^\]]*\] ?", "", v) for v in log.splitlines()] for log in logs]
    for title, of, first in (("log", lines[0], f"E25.2 run {run.name}"),
                             ("log of the pairs", lines[1], f"E25.2 pairs of events, run {run.name}")):
        rep.item(f"{title}: names the run and ends with 'done'", of[0] == first and of[-1] == "done", f"'{of[0]}', '{of[-1]}'")
    table_lines(rep, "log", lines[0], run, TABLES)
    table_lines(rep, "log of the pairs", lines[1], run, PAIR_TABLES)
    return cfg, pairs_cfg, lines


# ---------------------------------------------------------------- B. the records
def load_records(run):
    with np.load(run / "records" / "cases.npz") as z:
        rec = {c: {k: z[f"{key(c)}__{k}"] for k in RECORDS} for c in CASES}
        extra = set(z.files) - {f"{key(c)}__{k}" for c in CASES for k in RECORDS}
    with np.load(run / "records" / "pairs.npz") as z:
        # [pairs, those that cancel, those of one level in opposite directions]; I keep the cancelling ones last
        pairs = {tuple(int(v) if v.isdigit() else v for v in k.split("_")): z[k][[0, 2, 1]] for k in z.files}
    return rec, pairs, extra


def section_records(rep, rec, pairs, extra, cache):
    rep.say("B. the records: instances built again from their seeds")
    rep.item("the records hold the 192 cases with every instance and time", not extra and len(CASES) == 192 and all(
        rec[c]["n"].shape == (INSTANCES, len(TIMES), TOP + 1) for c in CASES), f"{len(CASES)} cases, {len(extra)} other keys")

    def rebuild():
        found = {}
        for i, c in enumerate(CASES):
            k = (37 * i + 5) % INSTANCES
            D, rng = cells(c, k)
            found[c, k] = [read_array(c, d, inputs(c[3], rng))[0] for d in D]
        return found
    found = cache("rebuilt", rebuild)
    bad, values = {}, 0
    for (c, k), times in found.items():
        for j, mine in enumerate(times):
            for name, v in mine.items():
                values += np.size(v)
                if not np.array_equal(np.asarray(v, float), rec[c][name][k, j]):
                    bad.setdefault(name, []).append(f"{case_name(c)}, instance {k}, {TIMES[j]}")
    rep.item(f"one instance of every case at every time ({', '.join(found[next(iter(found))][0])})", not bad,
             f"{len(found)} instances in {len({(c[:2], c[3]) for c, _ in found})} geometries and sizes, "
             f"{len(found) * len(TIMES) * BATCH} transforms, {sum(int(m['K']) for v in found.values() for m in v)} events, {values} "
             f"values, {sum(map(len, bad.values()))} differ" + (f": {[(a, b[:2]) for a, b in bad.items()]}" if bad else ""))
    old, differ, gap, count = np.load(ROOT / E25_1_RECORDS), [], 0.0, 0
    for c in (c for c in CASES if c[:2] == (1, 1)):
        for name in ("n", "zeros", "right", "K", "several", "wrong", "silent", "with_law", "by_digit", "by_uniform"):
            v = old[f"B_{c[2]}_{c[3]}_{c[4]}__{name}"]
            count += v.size
            if name.startswith("by_"):
                gap = max(gap, float(np.abs(np.nan_to_num(v) - rec[c][name])[:, :, 1:].max()))
            elif not np.array_equal(v, rec[c][name]):
                differ.append(f"{case_name(c)} {name}")
    rep.item("R0: cells and digits of one bit against the records of E25.1 (numbers of events, zero sums, right and wrong outputs, "
             "misses, both laws)", not differ and gap < 1e-9, f"12 cases, {count} values, {len(differ)} of the counts differ, largest "
             f"difference of a law {gap:.0e} transforms")
    relations = {}
    for c in CASES:
        r = rec[c]
        whole = r["n"][:, :, TOP] == 0
        has_law = (r["K"] > 0) & (r["K"] <= LAW_TO * BATCH)
        for name, ok in (
                ("n adds up to the inputs", (r["n"].sum(2) == BATCH).all()),
                ("K from n where no transform has more than 16 events",
                 np.array_equal((r["n"] @ np.arange(TOP + 1))[whole], r["K"][whole])),
                ("without events every sum is 0 and every output right", np.array_equal(r["zeros"][:, :, 0], r["n"][:, :, 0])
                 and np.array_equal(r["right"][:, :, 0], r["n"][:, :, 0])),
                ("a zero sum is a right output or a miss of s_0",
                 np.array_equal(r["zeros"].sum(2), r["right"].sum(2) + r["silent"][:, :, 0])),
                ("right and wrong outputs make the inputs", (r["right"].sum(2) + r["wrong"] == BATCH).all()),
                ("a value outside the alphabet needs more than one level", (r["outside"] <= r["several"]).all()
                 and (r["several"] <= r["K"]).all()),
                ("laws where the instance has an event and at most 50 per transform on average",
                 np.array_equal(r["with_law"] > 0, has_law)),
                ("no law elsewhere", not r["by_digit"][~has_law].any() and not r["by_uniform"][~has_law].any())):
            relations.setdefault(name, []).extend([] if ok else [case_name(c)])
    wrong = {k: v[:3] for k, v in relations.items() if v}
    rep.item("the records agree with each other in every case", not wrong, f"{len(relations)} relations ({'; '.join(relations)})"
             + (f"; not in {wrong}" if wrong else ""))
    two = {c: np.stack([rec[c][v][:, :, 2].sum(1) for v in ("n", "zeros")]) for c in CASES}
    some = {c for c in CASES if two[c][0].any()}
    rep.item("records of the pairs: every case with two events in a transform, its transforms and zero sums as in the records",
             set(pairs) == some and all(np.array_equal(pairs[c][[0, 2]].sum(2), two[c]) for c in some),
             f"{len(pairs)} cases, {sum(int(v[0].sum()) for v in pairs.values())} transforms, "
             f"{sum(int(v[2].sum()) for v in pairs.values())} zero sums")


# ---------------------------------------------------------------- C. the laws
def places_with_law(rec, w, d, n):
    return [(c, int(k), int(j)) for c in CASES if (c[0], c[1], c[3]) == (w, d, n) for k, j in np.argwhere(rec[c]["with_law"] > 0)]


def same_place(places):
    """The deviations of every place; an instance is built once for places that follow each other."""
    last, D = None, None
    for c, k, j in places:
        if (c, k) != last:
            last, D = (c, k), cells(c, k)[0]
        yield c, k, j, D[j]


def section_laws(rep, rec, cache):
    rep.say("C. the alphabets, the closed form and the law of the digits")
    given = {(int(r["cell_bits"]), int(r["dac_bits"])): r for r in read_csv(ROOT / E7_GEOMETRIES)}
    forms = {(w, d): (alphabet_of(w, d), closed_form(alphabet_of(w, d))) for w in CELLS for d in DIGITS}
    rep.item("the sixteen alphabets and the closed form at K = 2 against E7", len(given) == 16 and all(
        cell_equals(given[k]["alphabet"], len(A)) and cell_equals(given[k]["in_units_of_1_over_q"], law[2] * Q)
        for k, (A, law) in forms.items()), "cells-digits, values, closed form times q: " + ", ".join(
            f"{w}-{d} {len(A)} {law[2] * Q:.1f}" for (w, d), (A, law) in forms.items()))
    rep.item("at K = 2 the closed form is one over the number of values",
             all(abs(law[2] * len(A) - 1) < 1e-12 for A, law in forms.values()))
    gap = max(float(np.abs(rec[c]["by_uniform"] - rec[c]["n"] * forms[c[:2]][1] * (rec[c]["with_law"][:, :, None] > 0))[:, :, 1:].max())
              for c in CASES)
    rep.item("the closed form in all records: the counted K times mine, K = 1 to 16, and 1/q beyond", gap < 1e-9,
             f"largest difference {gap:.0e} transforms")

    def every_pattern():
        out = []
        for w in CELLS:
            for d in DIGITS:
                for n in ROWS:
                    places = places_with_law(rec, w, d, n) if d * n <= 16 else []
                    for c, k, j, D in same_place(places[len(places) // 40::max(len(places) // 12, 1)]):
                        out.append((c, k, j, expected_zero_sums(rec[c]["n"][k, j], law_of_digits(Patterns(D, w, d)))))
        return out
    of, gap = {}, 0.0
    for c, k, j, mine in cache("law_every_pattern", every_pattern):
        theirs = rec[c]["by_digit"][k, j]
        a = of.setdefault((c[0], c[1], c[3]), np.zeros(3))
        a += [1, mine[1:].sum(), rec[c]["zeros"][k, j, 1:].sum()]
        gap = max(gap, float(np.abs(mine - theirs)[1:].max()))
    rep.item("law of the digits with every pattern, by K, at a sample of instances and times of every geometry and size that has it",
             gap < 1e-9 and set(of) == {(c[0], c[1], c[3]) for c in CASES if c[1] * c[3] <= 16 and rec[c]["with_law"].any()},
             f"{sum(int(v[0]) for v in of.values())} instances and times, {TOP * sum(int(v[0]) for v in of.values())} values, largest "
             f"difference {gap:.0e} transforms; cells-digits-rows, places, zero sums of the law and counted: "
             + ", ".join(f"{a}-{b}-{n} {v[0]:.0f} {v[1]:.1f} {v[2]:.0f}" for (a, b, n), v in of.items()))

    def drawn():
        out = []
        for w, d, n in [(w, 8, 4) for w in CELLS] + [(1, 4, 8)]:
            places = sorted(places_with_law(rec, w, d, n), key=lambda p: rec[p[0]]["K"][p[1], p[2]])
            for c, k, j, D in same_place([places[0], places[len(places) // 8]]):
                rng = np.random.default_rng([MY_SEED, w, d, n, k, j])
                out.append((c, k, j, [expected_zero_sums(rec[c]["n"][k, j], law_from_draws(D, w, d, rng)) for _ in range(BLOCKS)]))
        return out
    far, names, sums = [], [], np.zeros(2)
    for c, k, j, blocks in cache("law_drawn", drawn):
        blocks, theirs = np.array(blocks), rec[c]["by_digit"][k, j]
        for a, b in ((2, 8), (9, 16), (TOP, TOP)):
            v, x = blocks[:, a:b + 1].sum(1), theirs[a:b + 1].sum()
            spread = v.std(ddof=1) * math.sqrt(1 + 1 / BLOCKS)
            sums += [v.mean(), x]
            if spread > 1e-9:
                far.append((x - v.mean()) / spread)
                names.append(f"{case_name(c)}, K = {a} to {b}")
    far, worst = np.array(far), int(np.abs(far).argmax())
    rep.item(f"law of the digits with drawn patterns: the run against {BLOCKS} draws of {ALL_PATTERNS} patterns a digit of my own",
             len(far) >= 15 and np.abs(far).max() < 6 and math.sqrt((far ** 2).mean()) < 2, f"digits of 8 bits on 4 rows and of 4 bits "
             f"on 8, 10 instances and times, {len(far)} values; distance in units of my spread: root mean square "
             f"{math.sqrt((far ** 2).mean()):.2f} (expected {math.sqrt((BLOCKS - 1) / (BLOCKS - 3)):.2f}), largest {far[worst]:.1f} "
             f"({names[worst]}); zero sums mine {sums[0]:.3f}, run {sums[1]:.3f}")
    unseen = [(c, int(rec[c]["unseen"].sum())) for c in CASES if rec[c]["unseen"].any()]
    rep.item("transforms with a number of events that the drawn patterns do not give: few, and only where patterns are drawn",
             all(c[1] * c[3] > 16 for c, _ in unseen) and sum(v for _, v in unseen) < 10, f"{sum(v for _, v in unseen)} ("
             + "; ".join(f"{case_name(c)}: {v}" for c, v in unseen) + "); the law of the digits has no zero sums for them")
    return {k: v[1] for k, v in forms.items()}


# ---------------------------------------------------------------- D. the tables
PAIR_TABLES = ["two_events_by_calibration", "pairs"]
KINDS = ["one line", "one digit and slice", "one digit, two slices", "neither"]


def class_name(a, b):
    return f"{a} and more" if b is None else (str(a) if a == b else f"{a}-{b}")


def by_instance(rec, cases, value):
    """One value for every set of cells: all times, and the calibrations and digit widths that share the cells."""
    out = {}
    for c in cases:
        same = (c[0], c[2], c[3])
        out[same] = out.get(same, 0) + value(rec[c])
    return np.concatenate(list(out.values()))


def lawful(r, name, ks):
    return np.where(r["with_law"][:, :, None] > 0, r[name][:, :, ks], 0).sum((1, 2))


def ratio(top, bottom):
    """Ratio with its interval, or blanks where the law gives too little."""
    return ratio_bootstrap(top, bottom) if bottom.sum() >= SMALLEST_LAW else (None, None, None)


def zero_sum_row(rec, cases, ks):
    if not cases:
        return None
    n, zeros, form, law = (by_instance(rec, cases, lambda r: lawful(r, k, ks)) for k in ("n", "zeros", "by_uniform", "by_digit"))
    if not n.sum():
        return None
    share, a, b, exact = *ratio_bootstrap(zeros, n), exact_interval(int(zeros.sum()), int(n.sum()))
    of_law = [v * n.sum() / law.sum() for v in exact] if law.sum() >= SMALLEST_LAW else [None] * 2
    return dict(transforms=int(n.sum()), zero_sums=int(zeros.sum()), instances_with_zero_sums=int((zeros > 0).sum()),
                share_times_q=share * Q, lo=a * Q, hi=b * Q, closed_form_times_q=float(form.sum() / n.sum() * Q),
                digit_law_times_q=float(law.sum() / n.sum() * Q), law_digit=float(law.sum()),
                **dict(zip(("over_closed_form", "over_closed_form_lo", "over_closed_form_hi"), ratio(zeros, form))),
                **dict(zip(("over_digit_law", "over_digit_law_lo", "over_digit_law_hi"), ratio(zeros, law))),
                count_lo=of_law[0], count_hi=of_law[1])


def groups():
    """Cases of every geometry and number of rows, the rows of all geometries last."""
    for n in ROWS:
        for w in CELLS:
            for d in DIGITS:
                yield w, d, n, [c for c in CASES if (c[0], c[1], c[3]) == (w, d, n)]
    for n in ROWS:
        yield "all", "all", n, [c for c in CASES if c[3] == n]


def table_zero_sums(rec):
    rows = []
    for w, d, n, cases in groups():
        for a, b in CLASSES:
            r = zero_sum_row(rec, cases, np.arange(a, (TOP if b is None else b) + 1))
            if r:
                rows.append(dict(cell_bits=w, digit_bits=d, rows=n, K=class_name(a, b), **r))
    return rows


def table_geometries(rec, forms):
    rows = []
    for w in CELLS:
        for d in DIGITS:
            for n in ROWS:
                cases = [c for c in CASES if (c[0], c[1], c[3]) == (w, d, n)]
                K, several, outside, wrong, use = (np.stack([rec[c][k] for c in cases])
                                                   for k in ("K", "several", "outside", "wrong", "with_law"))
                miss, few = np.stack([rec[c]["silent"][:, :, 0] for c in cases]), (K * (use > 0)).sum()
                of_all = [v * Q for v in ratio_bootstrap(by_instance(rec, cases, lambda r: r["silent"][:, :, 0].sum(1)),
                                                         by_instance(rec, cases, lambda r: r["wrong"].sum(1)))]
                rows.append(dict(
                    cell_bits=w, digit_bits=d, rows=n, converter_bits=int(n * ((1 << w) - 1) * ((1 << d) - 1)).bit_length(),
                    values=len(alphabet_of(w, d)), closed_form_at_2_times_q=float(forms[w, d][2] * Q), instances_and_times=K.size,
                    without_events=int((K == 0).sum()), up_to_50_events=int((use > 0).sum()), more=int((K > LAW_TO * BATCH).sum()),
                    median_events=float(np.median(K / BATCH)), over_one_level=float(several.sum() / K.sum()),
                    outside_the_alphabet=float(outside.sum() / K.sum()), outside_where_few=float((outside * (use > 0)).sum() / few)
                                 if few else None,
                    wrong_outputs=int(wrong.sum()), misses_of_s0=int(miss.sum()), misses_times_q=of_all[0], lo=of_all[1], hi=of_all[2]))
    return rows


def table_cases(rec):
    rows = []
    for c in CASES:
        r = rec[c]
        for j, time in enumerate(TIMES):
            use, wrong, miss = r["with_law"][:, j] > 0, r["wrong"][:, j].sum(), r["silent"][:, j, 0].sum()
            rows.append(dict(
                cell_bits=c[0], digit_bits=c[1], device=c[2], rows=c[3], calibration=CALIBRATIONS[c[4]][1], time=time,
                mean_K=float(r["K"][:, j].mean() / BATCH), wrong_outputs=int(wrong), misses_of_s0=int(miss),
                misses_times_q=float(miss / wrong * Q) if wrong else None, transforms_with_two_events=int(r["n"][:, j, 2].sum()),
                zero_sums_at_two=int(r["zeros"][:, j, 2].sum()), instances_with_law=int(use.sum()),
                zero_sums=int(r["zeros"][use, j, 2:].sum()), digit_law=float(r["by_digit"][use, j, 2:].sum())))
    return rows


def table_two_events(rec):
    rows = []
    for w, d, n, cases in groups():
        for how, (_, name) in enumerate(CALIBRATIONS if w != "all" else []):
            # the intervals are over the instances of the devices that have such transforms at all
            r = zero_sum_row(rec, [c for c in cases if c[4] == how and rec[c]["n"][:, :, 2].any()], np.array([2]))
            if r:
                rows.append(dict(cell_bits=w, digit_bits=d, rows=n, calibration=name, **{k: v for k, v in r.items() if k not in (
                    "law_digit", "over_closed_form", "over_closed_form_lo", "over_closed_form_hi")}))
    return rows


def table_pairs(pairs):
    rows = []
    for w, d, n, cases in groups():
        for how, (_, name) in enumerate(CALIBRATIONS if w != "all" else []):
            v = sum((pairs[c].sum(1) for c in cases if c[4] == how and c in pairs), np.zeros((3, 4), np.int64))
            for i, kind in enumerate(KINDS if v.any() else []):
                rows.append(dict(cell_bits=w, digit_bits=d, rows=n, calibration=name, pair=kind, pairs=int(v[0, i]),
                                 share=float(v[0, i] / v[0].sum()),
                                 opposite_by_one_level=int(v[1, i]), cancelling=int(v[2, i]),
                                 share_of_the_zero_sums=float(v[2, i] / v[2].sum()) if v[2].any() else None))
    return rows


def section_tables(rep, rec, pairs, tables, forms, mine=None):
    rep.say("D. the tables from the records")
    if mine is None:
        mine = dict(geometries=table_geometries(rec, forms), cases=table_cases(rec), zero_sums=table_zero_sums(rec),
                    two_events_by_calibration=table_two_events(rec), pairs=table_pairs(pairs))
    for name, keys in (("geometries", ["cell_bits", "digit_bits", "rows"]),
                       ("cases", ["cell_bits", "digit_bits", "device", "rows", "calibration", "time"]),
                       ("zero_sums", ["cell_bits", "digit_bits", "rows", "K"]),
                       ("two_events_by_calibration", ["cell_bits", "digit_bits", "rows", "calibration"]),
                       ("pairs", ["cell_bits", "digit_bits", "rows", "calibration", "pair"])):
        compare_table(rep, name, mine[name], tables[name], keys)
    zero = [f"{name}, {' '.join(list(r.values())[:4])}, {k}" for name in TABLES + PAIR_TABLES for r in tables[name] for k, v in r.items()
            if re.fullmatch(r"-0(\.0*)?", v)]
    negative = [f"{name}, {k}: {v}" for name in TABLES + PAIR_TABLES for r in tables[name] for k, v in r.items()
                if re.match(r"-.*[1-9]", v)]
    rep.item("no value below zero in the tables", not negative, f"{len(negative)} values; {len(zero)} cells show a zero with a minus "
             f"sign, the rounded sum of a law that is zero up to its rounding error, and count as zero" 
             + (f": {'; '.join(zero)}" if zero else ""))
    return mine


# ---------------------------------------------------------------- E. the gates
def section_gates(rep, rec, pairs, mine, cfg, pairs_cfg, lines):
    rep.say("E. the gates")
    old = np.load(ROOT / E25_1_RECORDS)
    same = all(np.array_equal(old[f"B_{c[2]}_{c[3]}_{c[4]}__{k}"], rec[c][k])
               for c in CASES if c[:2] == (1, 1) for k in ("n", "zeros", "silent"))
    laws = max(float(np.abs(old[f"B_{c[2]}_{c[3]}_{c[4]}__by_digit"] - rec[c]["by_digit"])[:, :, 1:].max()) for c in CASES
               if c[:2] == (1, 1))
    one, alone = (sum(int(rec[c][k][:, :, 1].sum()) for c in CASES) for k in ("zeros", "n"))
    over = {r["rows"]: r["over_digit_law"] for r in mine["zero_sums"] if r["cell_bits"] == "all" and r["K"] == "2 and more"}
    gates = {"R0": same and laws < 1e-9, "G1": one == 0,
             "G2": set(over) == set(ROWS) and all(abs(v - 1) <= TOLERANCE for v in over.values())}
    rep.item("R0: numbers of events, zero sums, misses and the law of the digits of E25.1", gates["R0"], f"12 cases, largest difference "
             f"of the law {laws:.0e}")
    rep.item("G1: no zero sum with one event", gates["G1"], f"{one} in {alone} transforms with K = 1")
    rep.item("G2: zero sums within 10 % of the law of the digits on 4 and on 8 rows", gates["G2"],
             ", ".join(f"{k} rows {v:.4f}" for k, v in over.items()))
    rep.equal("config.json: the gates", [(k, gates.get(k.split("_")[0]), v) for k, v in cfg["gates"].items()] + [
        ("number of gates", 3, len(cfg["gates"])), ("zero sums with one event", one, cfg["zero_sums_with_one_event"])] + [
        (f"over the law, {k} rows", round(v, 3), cfg["over_the_law_of_the_digits"][str(k)]) for k, v in over.items()])
    two = all(np.array_equal(v[[0, 2]].sum(2), np.stack([rec[c][k][:, :, 2].sum(1) for k in ("n", "zeros")])) for c, v in pairs.items())
    rep.equal("config_pairs.json: the same transforms with two events", [
        ("gates", {"R0_same_transforms_with_two_events": two}, pairs_cfg["gates"])])
    rep.equal("logs: the gates", [(k, f"{k}: {'PASS' if v else 'FAIL'}" in of, True)
                                  for g, of in ((cfg["gates"], lines[0]), (pairs_cfg["gates"], lines[1])) for k, v in g.items()])


# ---------------------------------------------------------------- F. why digits of several bits raise the share at two events
def kinds_of(events, K, zero):
    """[pairs, those of one level in opposite directions, those that cancel] by kind, for the transforms with two events."""
    two = events[:, K[events[0]] == 2]
    two = two[:, np.argsort(two[0], kind="stable")]
    (at, row, s, t, level), (_, row2, s2, t2, level2) = two[:, ::2], two[:, 1::2]
    kind = np.where(t == t2, np.where(s == s2, 1, 2), np.where((row == row2) & (s == s2), 0, 3))
    return np.stack([np.bincount(kind[v], minlength=4) for v in (at >= 0, (level + level2 == 0) & (np.abs(level) == 1), zero[at])])


def independent_pairs(D, w, d):
    """Chance of two events, and of two events that cancel, by kind, when every decision is wrong independently of the
    others with the chances of its own levels. For a decision with the chances p(l) of its levels let o(l) = p(l) / p(0);
    then P(two events at two decisions) is the product of all p(0) times o(l) o(l')."""
    n = len(D[0])
    P, chance = np.stack([together(chances_of_digit(d, t), n) for t in range(parts(d))], axis=1), {}
    for s, A in enumerate(D):
        L = np.rint(sums_of_lines(A, d)).astype(np.int8)
        for level in range(int(L.min()), int(L.max()) + 1):
            hit = L == level
            if level and hit.any():
                chance.setdefault(level, np.zeros((len(D), n, parts(d))))[s] = hit.astype(float) @ P
    if not chance:
        return np.zeros((2, 4))
    right = 1 - sum(chance.values())
    odds = {level: v / right for level, v in chance.items()}
    o = sum(odds.values())                                                  # [slice, row, digit]

    def pairs_within(axes):
        return ((o.sum(axes) ** 2).sum() - (o ** 2).sum()) / 2
    line, slice_, digit_, every = (pairs_within(a) for a in (2, 1, (0, 1), (0, 1, 2)))
    found = np.array([line, slice_, digit_ - slice_, every - line - digit_])
    mass, of_slice, both, of_line = np.zeros((parts(d), Q)), 0.0, 0.0, 0.0
    for level, v in odds.items():
        for s in range(len(D)):
            np.add.at(mass, (np.arange(parts(d)), [(level << (w * s + d * t)) % Q for t in range(parts(d))]), v[s].sum(0))
        if level > 0 and -level in odds:
            of_slice += (v.sum(1) * odds[-level].sum(1)).sum() - (v * odds[-level]).sum()
            both += (v * odds[-level]).sum()                                # one decision has one level only

    def opposite(m):
        return m[1:] @ m[:0:-1] / 2
    for a, v in odds.items():                                               # one line, two digits
        for b, u in odds.items():
            for t in range(parts(d)):
                for t2 in range(t + 1, parts(d)):
                    if ((a << d * t) + (b << d * t2)) % Q == 0:
                        of_line += (v[:, :, t] * u[:, :, t2]).sum()
    in_digits, everywhere = sum(opposite(m) for m in mass) - both, opposite(mass.sum(0)) - both
    return np.stack([found, [of_line, of_slice, in_digits - of_slice, everywhere - in_digits - of_line]]) * np.prod(right)


def section_pairs(rep, rec, pairs, forms, cache):
    rep.say("F. why digits of several bits raise the share of zero sums at two events")

    def again():
        """All instances with two events in a transform for cells of 1 and digits of 4 bits on 4 rows, two instances of
        every other case; and independent decisions for cells of 1 bit on 4 rows, at the instances and times that hold
        most of the transforms with two events."""
        found, alone, least = {}, {}, {}
        for d, part in ((2, 0.5), (4, 0.75)):
            n = np.sort(np.concatenate([rec[c]["n"][:, :, 2].ravel() for c in CASES if (c[0], c[1], c[3]) == (1, d, 4)]))[::-1]
            least[1, d, 4] = max(n[np.argmax(np.cumsum(n) >= part * n.sum())], 1)
        for c in pairs:
            two = rec[c]["n"][:, :, 2]
            some, limit = np.flatnonzero(two.any(1)), least.get((c[0], c[1], c[3]), np.inf)
            compared = set(np.flatnonzero((two >= limit).any(1)))
            chosen = some if (c[0], c[1], c[3]) == (1, 4, 4) else (np.argmax(two.sum(1)), some[len(some) // 2])
            for k in sorted(set(chosen) | compared):
                D, rng = cells(c, k)
                counts = np.zeros((3, 4), np.int64)
                for j in range(len(TIMES)):
                    x = inputs(c[3], rng)
                    if two[k, j]:
                        mine = kinds_of(*read_array(c, D[j], x)[1:])
                        counts += mine
                        if two[k, j] >= limit:
                            law = independent_pairs(D[j], c[0], c[1])
                            a = alone.setdefault(c[1], np.zeros((5, 4)))
                            a[:2] += two[k, j] * law / law[0].sum()
                            a[2:4] += mine[[0, 2]]
                            a[4, :2] += two[k, j], rec[c]["by_digit"][k, j, 2]
                found[c, int(k)] = counts
        return found, alone
    found, alone = cache("pairs", again)
    bad = [f"{case_name(c)}, instance {k}" for (c, k), v in found.items() if not np.array_equal(v, pairs[c][:, k])]
    main = {k: v for k, v in found.items() if (k[0][0], k[0][1], k[0][3]) == (1, 4, 4)}
    total = sum(main.values())
    rep.item("the pairs of events by kind, those of one level in opposite directions and those that cancel, against the records", not bad,
             f"cells of 1 bit, digits of 4, 4 rows: all {len(main)} instances with two events, {total[0].sum()} transforms, "
             f"{total[2].sum()} zero sums; the other cases: {len(found) - len(main)} instances, "
             f"{sum(int(v[0].sum()) for k, v in found.items() if k not in main)} "
             f"transforms; {len(bad)} instances differ" + (f": {bad[:3]}" if bad else ""))
    every = sum(v.sum(1) for v in pairs.values())
    rep.item("two events in one line never cancel, whatever their directions: their digits differ", every[2, 0] == 0,
             f"0 of {every[0, 0]} pairs, {every[1, 0]} of them of one level in opposite directions")
    rep.item("two events in one digit and slice cancel when their levels are opposite; nearly all have one level",
             every[2, 1] - every[1, 1] >= 0
             and every[1, 1] > 0.99 * every[2, 1], f"{every[2, 1]} of {every[0, 1]} pairs cancel, {every[1, 1]} with one level each")
    rep.say("      cells of 1 bit, 4 rows: which pairs cancel (share of the pairs, part that cancels, contribution to the share of zero "
            "sums in 1/q)")
    share = {}
    for d in (1, 2, 4):
        v = sum(pairs[c].sum(1) for c in pairs if (c[0], c[1], c[3]) == (1, d, 4))
        share[d] = v / v[0].sum()
        rep.say(f"      digits of {d}: " + "; ".join(f"{KINDS[i]} {share[d][0, i]:.1%}, {v[2, i] / max(v[0, i], 1):.1%}, "
                                                     f"{share[d][2, i] * Q:.1f}"
                                                   for i in range(4)) + f"; together {share[d][2].sum() * Q:.1f}/q")
    rep.item("cells of 1 bit, 4 rows: from digits of 1 to digits of 4 bits fewer pairs lie in one line and more in one digit and slice",
             share[1][0, 0] > share[2][0, 0] > share[4][0, 0] and share[1][0, 1] < share[2][0, 1] < share[4][0, 1],
             "one line " + ", ".join(f"{share[d][0, 0]:.1%}" for d in share) + "; one digit and slice " + ", ".join(
                 f"{share[d][0, 1]:.2%}" for d in share))
    v = share[4]
    rep.item("digits of 4 bits: the share above the closed form comes from pairs in one digit and slice, half of which are opposite",
             v[2, 1] > 0.95 * v[2].sum() and v[2, 1] > forms[1, 4][2] and 0.4 < v[2, 1] / v[0, 1] < 0.6,
             f"{v[2, 1] * Q:.1f}/q of {v[2].sum() * Q:.1f}/q: {v[0, 1]:.1%} of the pairs, {v[2, 1] / v[0, 1]:.1%} of them cancel; the "
             f"closed form lets any pair cancel with 1 in {len(alphabet_of(1, 4))}, {forms[1, 4][2] * Q:.1f}/q")
    for d in (2, 4):
        a = alone[d]
        mine, law, n = a[3].sum() / a[2].sum() * Q, a[4, 1] / a[4, 0] * Q, a[2].sum()
        free = a[1].sum() / a[0].sum() * Q
        rep.item(f"digits of {d} bits: independent decisions with the same chances give less; the common values of the digit "
                 "raise the share",
                 free < 0.8 * law and abs(mine / law - 1) < 4 / math.sqrt(a[3].sum()) and a[0, 1] < 0.7 * a[2, 1],
                 f"at the instances and times with {int(n)} of the transforms with two events counted {mine:.1f}/q, law of the digits "
                 f"{law:.1f}/q, independent decisions {free:.1f}/q, closed form {forms[1, d][2] * Q:.1f}/q; pairs in one digit and "
                 f"slice {a[2, 1] / n:.1%}, for independent decisions {a[0, 1] / n:.1%}; in one digit {a[2, 1:3].sum() / n:.1%} and "
                 f"{a[0, 1:3].sum() / n:.1%}; in one line {a[2, 0] / n:.1%} and {a[0, 0] / n:.1%}")
    return share, alone


# ---------------------------------------------------------------- G. the classes outside the interval of chance
def simulate(p, seed, whole):
    """New transforms: zero sums for 2 and more events and for 9 to 16. With `whole` the digits of an input belong
    together; without, every digit is taken from an input of its own."""
    rng, found, done = np.random.default_rng([MY_SEED, 7, *seed, int(whole)]), np.zeros(2, np.int64), 0
    while done < SIMULATED:
        size = min(500_000, SIMULATED - done)
        K, V = np.zeros((2, size), np.int64)
        x = rng.integers(0, Q, (p.n, size))
        for t in range(parts(p.d)):
            if t and not whole:
                x = rng.integers(0, Q, (p.n, size))
            at = np.zeros(size, np.int64)
            for v in digit(x, p.d, t):
                at = (at << p.d) + v
            K += p.K[at]
            V += p.V[at] << p.d * t
        zero = V % Q == 0
        found += [(zero & (K >= 2)).sum(), (zero & (K >= 9) & (K <= 16)).sum()]
        done += size
    return found


def section_outliers(rep, rec, mine, cache):
    rep.say("G. the classes where the count lies outside the interval of chance")
    tested = [r for r in mine["zero_sums"] if r["cell_bits"] != "all" and r["law_digit"] >= 100]
    outside = [r for r in tested if not r["count_lo"] <= 1 <= r["count_hi"]]
    rep.say(f"      {len(tested)} classes of one geometry and size with 100 or more zero sums of the law; outside the interval of the "
            f"count: " + "; ".join(
        f"{r['cell_bits']}-{r['digit_bits']}, {r['rows']} rows, K = {r['K']}: {r['zero_sums']} of {r['law_digit']:.1f}, "
                                   f"{r['over_digit_law']:.3f} "
        f"({r['count_lo']:.3f} to {r['count_hi']:.3f})" for r in outside) + f"; 5 % of {len(tested)} are {0.05 * len(tested):.1f}")
    some = sorted({(r["cell_bits"], r["digit_bits"]) for r in outside})

    def whole():
        """The law with whole inputs where the law of the digits has most of its zero sums at 9 to 16 events or in all."""
        out = {}
        for w, d in some:
            places = places_with_law(rec, w, d, 4)
            many, all_of = (np.array([rec[c]["by_digit"][k, j, a:b].sum() for c, k, j in places]) for a, b in ((9, 17), (2, TOP + 1)))
            chosen = sorted(set(np.argsort(-many)[:200]) | set(np.argsort(-all_of)[:200]))
            out[w, d] = [(c, k, j, expected_zero_sums(rec[c]["n"][k, j], law_of_whole_inputs(Patterns(D, w, d))))
                         for c, k, j, D in same_place([places[i] for i in chosen])]
        return out
    laws = cache("whole_inputs", whole)
    result = {}
    for r in outside:
        w, d = r["cell_bits"], r["digit_bits"]
        a, b = (int(v) for v in r["K"].split("-")) if "-" in r["K"] else (int(r["K"].split()[0]), TOP if "more" in r["K"]
                                                                          else int(r["K"]))
        there = sum(rec[c]["by_digit"][k, j, a:b + 1].sum() for c, k, j, _ in laws[w, d])
        changed = sum(v[a:b + 1].sum() for *_, v in laws[w, d])
        law = r["law_digit"] - there + changed
        spread = [v * r["law_digit"] / law for v in (r["count_lo"], r["count_hi"])]
        result[w, d, r["K"]] = (r["zero_sums"] / law, *spread, law)
        rep.say(f"      cells of {w}, digits of {d}, 4 rows, K = {r['K']}: at {len(laws[w, d])} instances and times with "
                f"{there / r['law_digit']:.0%} of the law whole inputs give {changed:.1f} zero sums for the {there:.1f} of the law of "
                f"the digits; the count over the law is then {result[w, d, r['K']][0]:.3f} ({spread[0]:.3f} to {spread[1]:.3f}) in "
                f"place of {r['over_digit_law']:.3f}")
    one = result.get((1, 1, "2 and more"))
    rep.item("cells and digits of one bit on 4 rows: the four highest bits of an input explain the count", one and one[1] <= 1 <= one[2],
             f"count over the law with whole inputs {one[0]:.3f} ({one[1]:.3f} to {one[2]:.3f}), law {one[3]:.1f}" if one else "")
    others = {k: v for k, v in result.items() if k[:2] != (1, 1)}
    zero_sums = {(r["cell_bits"], r["digit_bits"], r["K"]): r["law_digit"] for r in outside}
    rep.item("the other classes: whole inputs change the law by a few percent only, so the four highest bits are not the reason there",
             all(0 < 1 - v[3] / zero_sums[k] < 0.06 for k, v in others.items()),
             "; ".join(f"{k[0]}-{k[1]}, K = {k[2]}: law {v[3]:.1f}, count over it {v[0]:.3f} ({v[1]:.3f} to {v[2]:.3f})"
                       for k, v in others.items()))

    def chosen():
        out = []
        for (w, d), v in laws.items():
            gap = [(rec[c]["by_digit"][k, j, 2:].sum() - law[2:].sum(), i) for i, (c, k, j, law) in enumerate(v)]
            most = [(rec[c]["by_digit"][k, j, 9:17].sum(), i) for i, (c, k, j, law) in enumerate(v)]
            for i in sorted({i for _, i in sorted(gap, reverse=True)[:2] + sorted(most, reverse=True)[:2]}):
                c, k, j, _ = v[i]
                p = Patterns(cells(c, k)[0][j], w, d)
                chance = [np.array([z[2:].sum(), z[9:17].sum()]) for z in (law_of_digits(p)[0], law_of_whole_inputs(p)[0])]
                out.append((c, k, j, *chance, simulate(p, (w, d, k, j), False), simulate(p, (w, d, k, j), True)))
        return out
    places = cache("simulated", chosen)
    for i, name in enumerate(("2 events and more", "9 to 16 events")):
        for title, count, law, other in (("every digit from an input of its own: the law of the digits", 5, 3, 4),
                                         ("whole inputs: the law with whole inputs", 6, 4, 3)):
            got = np.array([v[count][i] for v in places], float)
            want, not_want = (np.array([v[q][i] for v in places]) * SIMULATED for q in (law, other))
            z, far = (got - want) / np.sqrt(np.maximum(want, 1)), (got - not_want) / np.sqrt(np.maximum(not_want, 1))
            rep.item(f"{title} holds, {name}, and the other one does not", np.abs(z).max() < 4 and np.abs(far).max() > 6,
                     f"{len(places)} instances and times "
                     f"({', '.join(f'{c[0]}-{c[1]} {c[2]} {k} {TIMES[j]}' for c, k, j, *_ in places)}), {SIMULATED} new transforms "
                     f"each; zero sums and law " + " ".join(f"{a:.0f}/{b:.0f}" for a, b in zip(got, want))
                     + f"; largest distance {np.abs(z).max():.1f} standard deviations, from the other law up to {np.abs(far).max():.0f}")
    return result


# ---------------------------------------------------------------- H. the Record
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
        is what the words claim beside the numbers (only, never, most, at most, every)."""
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


def runs_beside(run, first, last):
    """Logs of other experiments with a line between the first and the last line of this run."""
    out = []
    for path in sorted((ROOT / "logs").glob("*/*.log")):
        if run.name not in path.name:
            times = re.findall(r"^\[(\d+-\d+-\d+ \d+:\d+:\d+) JST\]", path.read_text(encoding="utf-8", errors="replace"), re.M)
            if any(first <= t <= last for t in times) or (times and times[0] <= first and times[-1] >= last):
                out.append(path.parent.name)
    return sorted(set(out))


def section_record(rep, protocol, run, rec, pairs, mine, forms, lines, logs, alone, outliers):
    rep.say("H. the Record")
    S = Sentences(rep, protocol.partition("## Record")[2])
    geo = {(r["cell_bits"], r["digit_bits"], r["rows"]): r for r in mine["geometries"]}
    zero = {(r["cell_bits"], r["digit_bits"], r["rows"], r["K"]): r for r in mine["zero_sums"]}
    two = {(r["cell_bits"], r["digit_bits"], r["rows"], r["calibration"]): r for r in mine["two_events_by_calibration"]}
    kinds = {(r["cell_bits"], r["digit_bits"], r["rows"], r["calibration"], r["pair"]): r for r in mine["pairs"]}
    stamps = [re.findall(r"^\[(\d+-\d+-\d+ (\d+):(\d+):\d+) JST\]", log, re.M) for log in logs]
    beside = runs_beside(run, stamps[0][0][0], stamps[0][-1][0])
    name = f"E25.2_{run.name}"
    same_pairs = all(np.array_equal(v[[0, 2]].sum(2), np.stack([rec[c][k][:, :, 2].sum(1) for k in ("n", "zeros")]))
                     for c, v in pairs.items())
    S.check("the run", f"Run `{run.name}` ({{}}:{{}} to {{}}:{{}} JST, beside other runs; the pairs {{}}:{{}} to {{}}:{{}}): tables in "
            f"`results/E25.2/{run.name}/`, logs `logs/E25.2/{name}.log` and `logs/E25.2/{name}_pairs.log`; {{}} cases at five times, "
            f"{{}} transforms. R0, G1 and G2 PASS; the second part finds the same transforms with two events and the same zero sums as "
            f"the records (`R0_same_transforms_with_two_events` PASS).", [int(v) for t in stamps for i in (0, -1) for v in t[i][1:]] + [
                len(CASES), len(CASES) * len(TIMES) * INSTANCES * BATCH],
            all(any(re.fullmatch(rf"{g}_\S+: PASS", v) for v in lines[0]) for g in ("R0", "G1", "G2")) and len(beside) > 0
            and "R0_same_transforms_with_two_events: PASS" in lines[1] and same_pairs,
            f"logs of other experiments with lines in this time: {', '.join(beside)}")

    # the law of the digits
    large = {k: r for k, r in zero.items() if k[0] != "all" and k[3] == "2 and more" and r["law_digit"] >= 100}
    off = {k: r for k, r in large.items() if abs(r["over_digit_law"] - 1) > 0.06}
    S.check("the law of the digits by geometry and size", "**The law of the digits gives the counted zero sums within {} % in every "
            "geometry and size but one** (`zero_sums.csv`, two events and more, where the law gives {} or more):", [6, 100],
            list(off) == [
                (1, 1, 4, "2 and more")], f"{len(large)} geometries and sizes; count over the law without that one "
            f"{min(r['over_digit_law'] for k, r in large.items() if k not in off):.3f} to "
            f"{max(r['over_digit_law'] for k, r in large.items() if k not in off):.3f}")
    a, b = (zero["all", "all", n, "2 and more"] for n in ROWS)
    of = ("over_digit_law", "over_digit_law_lo", "over_digit_law_hi")
    S.check("all geometries", " over all geometries {} zero sums against {} of the law on 4 rows, a ratio of {} ({} to {}), and {} "
            "against {} on 8 rows, {} ({} to {}).", [r[k] for r in (a, b) for k in ("zero_sums", "law_digit", *of)])
    S.check("no fitted quantity", " The law has no fitted quantity.", [], not [v for v in rep.failed
                                                                               if v.startswith("law of the digits")],
            "my law of section C, from the deviations of the cells and the chances of the input values alone, equals the records")
    S.check("the exception", " The exception is {} ({} to {}), cells and digits of one bit on 4 rows.", [
        zero[1, 1, 4, "2 and more"][k] for k in of], len(off) == 1)
    classes = [r for k, r in zero.items() if k[0] != "all" and r["law_digit"] >= 100]
    outside = [r for r in classes if not r["count_lo"] <= 1 <= r["count_hi"]]
    S.check("the classes outside the interval of chance", " In four of the {} classes of one geometry, number of rows and number of "
            "events with "
            "{} or more the count lies outside the interval that chance gives it, all four on 4 rows and below the law; about three "
            "would be expected by chance.", [len(classes), 100], len(outside) == 4 and all(r["rows"] == 4 and r["over_digit_law"] < 1
                                                                                  for r in outside)
            and round(0.05 * len(classes)) == 3, "; ".join(f"{r['cell_bits']}-{r['digit_bits']}, K = {r['K']} {r['over_digit_law']:.3f} "
                                                          f"({r['count_lo']:.3f} to {r['count_hi']:.3f})" for r in outside)
            + f"; 5 % of {len(classes)} are {0.05 * len(classes):.1f}")
    one = outliers.get((1, 1, "2 and more"))
    S.check("the cause for cells and digits of one bit", " For cells and digits of one bit E25.1 finds the cause, the four highest bits "
            "of an input, which depend on each other.", [], one is not None and one[1] <= 1 <= one[2],
            f"with whole inputs the count over the law is {one[0]:.3f} ({one[1]:.3f} to {one[2]:.3f})" if one else "")

    # two events
    many = {k: r for k, r in two.items() if r["transforms"] >= 5000}

    def case_of(k):
        return f"{k[0]}-{k[1]}, {k[2]} rows, {k[3]}"

    def side(r):
        return "below" if r["hi"] < r["closed_form_times_q"] else "above" if r["lo"] > r["closed_form_times_q"] else ""
    sides = {k: side(r) for k, r in many.items()}
    S.check("two events, the heading", "**Two events: the share of zero sums is below or above the closed form, by size, digit width and "
            "calibration** (`two_events_by_calibration.csv`, `pairs.csv`). Cases with {} or more transforms with exactly two events; "
            "`below` and `above` where the interval of the share does not contain the closed form:", [5000],
            {"below", "above"} <= set(sides.values()),
            f"{len(many)} cases: {sum(v == 'below' for v in sides.values())} below, {sum(v == 'above' for v in sides.values())} above, "
            f"{sum(v == '' for v in sides.values())} with the closed form inside")
    S.check("the head of the table", "| cell bits | digit bits | rows | calibration | transforms with two events | share of zero sums, "
            "times q | closed form | | law of the digits | count over the law | pairs in one line | pairs in one digit and slice | "
            "zero sums from these | |---|---|---|---|---|---|---|---|---|---|---|---|---|", [])
    for k, r in many.items():
        S.check(f"table, cells of {k[0]}, digits of {k[1]}, {k[2]} rows, {k[3]}",
                f"| {k[0]} | {k[1]} | {k[2]} | {k[3]} | {{}} | {{}} ({{}} to {{}}) | {{}} | {sides[k]}{' ' if sides[k] else ''}| "
                f"{{}} | {{}} "
                "({} to {}) | {} % | {} % | {} % |", [r[v] for v in ("transforms", "share_times_q", "lo", "hi", "closed_form_times_q",
                                                                    "digit_law_times_q", *of)]
                + [100 * kinds[(*k, kind)][v] for kind, v in (
                    (KINDS[0], "share"), (KINDS[1], "share"), (KINDS[1], "share_of_the_zero_sums"))])
    rep.item("Record: the table has no other row", not re.search(r"\| \d \| \d \| \d \| p", S.left), f"{len(many)} rows")
    part = {k: kinds[(*k, KINDS[1])]["share_of_the_zero_sums"] for k in many}
    level = sum(kinds[(*k, KINDS[1])]["opposite_by_one_level"] for k in many) / sum(kinds[(*k, KINDS[1])]["cancelling"] for k in many)
    main = (1, 4, 4, CALIBRATIONS[1][1])
    at, share = kinds[(*main, KINDS[1])], many[main]
    S.check("which pairs cancel", " The pairs in one line never cancel. On 4 rows most of those that do are two rows of one slice in "
            "one digit, wrong by one level in opposite directions, on 8 rows at most about half:", [], not any(
                r["cancelling"] for r in mine["pairs"] if r["pair"] == KINDS[0]) and all(v > 0.5 for k, v in part.items() if k[2] == 4)
            and all(v < 0.55 for k, v in part.items() if k[2] == 8) and level > 0.99,
            f"zero sums from one digit and slice: {min(v for k, v in part.items() if k[2] == 4):.1%} to "
            f"{max(v for k, v in part.items() if k[2] == 4):.1%} on 4 rows, at most {max(v for k, v in part.items() if k[2] == 8):.1%} "
            f"on 8 rows; {level:.2%} of these pairs have one level each")
    S.check("cells of 1 bit and digits of 4", " with cells of 1 bit and digits of 4 on 4 rows {} % of the pairs lie there, half of them "
            "cancel, and they give {} of the {} zero sums; that makes the share {}/q ({} to {}), {} times the closed form.", [
                100 * at["share"], at["cancelling"], share["zero_sums"], share["share_times_q"], share["lo"], share["hi"],
                share["share_times_q"] / share["closed_form_times_q"]], abs(at["cancelling"] / at["pairs"] - 0.5) < 0.02,
            f"{at['cancelling'] / at['pairs']:.1%} of them cancel; independent decisions with the same chances give "
            f"{alone[4][1].sum() / alone[4][0].sum() * Q:.0f}/q where {alone[4][3].sum() / alone[4][2].sum() * Q:.0f}/q are counted "
            f"(section F)")
    S.check("digits of one bit", " With digits of one bit at most {} % of the pairs lie there.", [
        100 * max(kinds[(*k, KINDS[1])]["share"] for k in many if k[1] == 1)])
    below, above = ([k for k, v in sides.items() if v == side] for side in ("below", "above"))
    S.check("the expectation", " The expectation that the share at two events is below the closed form in every geometry is wrong: it "
            "holds in {} of "
            "the {} cases, and in two the share is above, both with every line calibrated by itself.", [len(below), len(many)],
            len(above) == 2 and {k[3] for k in above} == {CALIBRATIONS[1][1]}, "above: " + "; ".join(case_of(k) for k in above)
            + "; the interval contains the closed form in the others: " + "; ".join(
                f"{case_of(k)} {many[k]['share_times_q']:.0f}/q" for k, v in sides.items() if not v))

    # the upper part of the range of E7
    top = [k for k in geo if forms[k[:2]][2] * Q >= 340]
    counted = sum(int(rec[c]["n"][:, :, 2].sum()) for c in CASES if (c[0], c[1], c[3]) in top)
    S.check("the upper part of the range of E7, the heading", "**In the geometries of the upper part of the range of E7 a transform "
            "with two events hardly occurs on arrays of 4 and 8 rows of these three fits, under either calibration.**", [], counted < 10)
    of = [[geo[k][v] for k in top] for v in ("median_events", "outside_the_alphabet", "misses_times_q")]
    S.check("the upper part of the range of E7", " In those with a closed form of {}/q or more (cells of 2 and 3 bits with digits of 8, "
            "cells of 4 bits with digits of 4 and 8) {} of the {} transforms have two events; the median over instances and times is "
            "{} to {} events per transform, {} % to {} % of the events have a value outside the alphabet, and s_0 misses {}/q to {}/q "
            "of the wrong outputs.",
            [340, counted, sum(geo[k]["instances_and_times"] for k in top) * BATCH, min(of[0]), max(of[0]),
             100 * min(of[1]), 100 * max(of[1]), min(of[2]), max(of[2])], {k[:2] for k in top} == {(2, 8), (3, 8), (4, 4), (4, 8)})
    S.check("the reason", " The deviation of a cell enters a sum times the input value, up to {}, and a decision is wrong from half "
            "a level on.", [max((1 << d) - 1 for d in DIGITS)])
    middle = {k: geo[k] for k in geo if round(forms[k[:2]][2] * Q) == 295}
    n2 = {k: sum(int(rec[c]["n"][:, :, 2].sum()) for c in CASES if (c[0], c[1], c[3]) == k) for k in middle}
    S.check("the geometries of 295/q", " At {}/q the expectation of many events holds for cells of 4 bits with digits of 2 and for "
            "cells of 2 bits with digits of 4, with {} and {} transforms with two events on 4 rows, but not for cells and digits of 2 "
            "bits, with {}.",
            [forms[2, 2][2] * Q, n2[4, 2, 4], n2[2, 4, 4], n2[2, 2, 4]], {k[:2] for k in middle} == {(2, 2), (2, 4), (4, 2)}
            and all(geo[k]["without_events"] == 0 for k in middle if k[:2] != (2, 2)), "median of the events on 4 and 8 rows: "
            + ", ".join(
                f"{k[0]}-{k[1]} {geo[k]['median_events']:.1f}" for k in middle))

    # the miss probability
    high, low = ({k: r["misses_times_q"] for k, r in geo.items() if (r["misses_times_q"] > 2) == v} for v in (True, False))
    allowed = {(1, 1), (1, 2), (1, 4), (2, 1), (2, 2), (3, 1)}
    S.check("the geometries above 2/q", "**Where the miss probability is above 1/q** (`geometries.csv`, `cases.csv`): in eight of the "
            "{} geometries and sizes s_0 misses more than {}/q over all instances and times, all with cells of 1 bit and digits of up "
            "to 4, cells of 2 bits and digits of up to 2, or cells of 3 and digits of 1 bit; {}/q to {}/q. In the other {} it misses "
            "{}/q to {}/q.",
            [len(geo), 2, min(high.values()), max(high.values()), len(low), min(low.values()), max(low.values())],
            len(high) == 8 and {k[:2] for k in high} <= allowed, "; ".join(
                f"{k[0]}-{k[1]}, {k[2]} rows {v:.1f}" for k, v in high.items()))
    wrong = [r for r in mine["cases"] if r["wrong_outputs"] >= 20000]
    most = max(wrong, key=lambda r: r["misses_times_q"])
    c = (most["cell_bits"], most["digit_bits"], most["device"], most["rows"], [v[1] for v in CALIBRATIONS].index(most["calibration"]))
    miss, of_all = (v[:, TIMES.index(most["time"])] for v in (rec[c]["silent"][:, :, 0], rec[c]["wrong"]))
    k = int(np.argmax(miss))
    S.check("the largest share of a case", " By device, calibration and time the largest share where {} outputs or more are wrong is "
            "{}/q, {} % (`pcmlike`, cells of 1 bit, digits of 2, 4 rows, calibrated line by line, after 1 day: {} of {}; one instance "
            "holds {} of them, and there s_0 misses every wrong output, so this share belongs to the instance and not to the device), "
            "and {} of these {} cases are above {}/q.", [
                20000, most["misses_times_q"], 100 * most["misses_of_s0"] / most["wrong_outputs"], most["misses_of_s0"],
                most["wrong_outputs"], int(miss[k]), sum(r["misses_times_q"] > 2 for r in wrong), len(wrong), 2],
            c == (1, 2, "pcmlike", 4, 1) and most["time"] == "1 day" and miss[k] == of_all[k], f"instance {k}: {miss[k]:.0f} of "
            f"{of_all[k]:.0f} wrong outputs; the other instances {miss.sum() - miss[k]:.0f} of {of_all.sum() - of_all[k]:.0f}")
    above = {}
    for c in CASES:
        busy, v = rec[c]["K"] > LAW_TO * BATCH, above.setdefault((c[0], c[1], c[3]), np.zeros(2))
        v += [rec[c]["silent"][:, :, 0][busy].sum(), rec[c]["wrong"][busy].sum()]
    above = {k: v[0] / v[1] * Q for k, v in above.items() if v[1]}
    S.check("one reference alone", " One reference alone is not enough where events are few; over the instances and times with more "
            "than {} events per transform it misses {}/q to {}/q of the wrong outputs, by geometry and size (records).", [
                LAW_TO, min(above.values()), max(above.values())], True, f"{len(above)} geometries and sizes")
    heads = [(ROOT / "experiments" / e / f"{e.replace('.', '_')}_protocol.md").read_text(encoding="utf-8") for e in ("E25.1", "E29")]
    S.check("the other references", " E25.1 has the other references and E29 the check with three and four.", [],
            "`references.csv`" in heads[0] and "3 references" in heads[1] and "4 references" in heads[1])
    # what this says about the range
    values = [forms[v][2] * Q for v in forms]
    shares, laws = ([r[v] for r in many.values()] for v in ("share_times_q", "over_digit_law"))
    old = {r["cases"]: float(r["share_times_q"]) for r in read_csv(ROOT / E25_1_BY_COUNT) if r["K"] == "2"}
    S.check("the range of E7", "**What this says about a range such as {}/q to {}/q**: these are values of the closed form for two "
            "independent and "
            "equally likely events, not bounds for an array. Where arrays of 4 and 8 rows of these fits have two events, their share "
            "of zero sums lies between {}/q and {}/q by geometry, size and calibration (cases of the table; E25.1 has {}/q and {}/q on "
            "16 and 32 rows with cells and digits of one bit), and the law in which all decisions of a digit see the same inputs gives "
            "it within {} % in every case of the table.", [min(values), max(values), min(shares), max(shares), old["16 rows"],
                                                        old["32 rows"],
                       math.ceil(100 * max(abs(v - 1) for v in laws))], min(shares) < min(values),
            f"count over the law {min(laws):.3f} to {max(laws):.3f}")
    closing = "- **R3** and **R4** (`experiments/E25.2/independent/e25_2_check.py`; `independent_check.txt`): PASS on every item."
    if "**R3**" in S.left or "**R4**" in S.left:
        S.check("R3 and R4", closing, [], not rep.failed, f"{rep.passed} items before this one, {len(rep.failed)} fail")
    else:
        rep.say("      the Record has no line about R3 and R4 yet")
    # what is left may hold names only
    names = r"\bs_\d|\bE\d+(\.\d+)?\b|\bR\d\b|\bG\d\b"
    over_numbers = re.findall(r".{0,30}\d.{0,20}", re.sub(names, " ", S.left))
    rep.item("Record: no number is left over", not over_numbers, "; ".join(over_numbers) or f"{len(S.left)} characters of words are left")
    rep.say("      words without a number that I do not check: " + (" / ".join(
        v.strip(" *-;:.,|") for v in S.left.split("#") if re.search(r"[a-z]{3}", v)) or "none"))


# ---------------------------------------------------------------- main
def caching(folder):
    kept = {}

    def cache(name, make):
        path = Path(folder) / f"{name}.pkl" if folder else None
        if name not in kept and path and path.exists():
            kept[name] = pickle.loads(path.read_bytes())
        if name not in kept:
            kept[name] = make()
            if path:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(pickle.dumps(kept[name]))
        return kept[name]
    return cache


def check(run, log_paths, protocol, cache, quiet=False, mine=None):
    """All sections. `mine`: my tables of the same records, if I have them already."""
    rep = Report(quiet)
    rep.say(f"Independent check of E25.2, run {run.name}")
    logs = [p.read_text(encoding="utf-8") for p in log_paths]
    cfg, pairs_cfg, lines = section_run(rep, run, logs)
    rec, pairs, extra = load_records(run)
    tables = {name: read_csv(run / f"{name}.csv") for name in TABLES + PAIR_TABLES}
    section_records(rep, rec, pairs, extra, cache)
    forms = section_laws(rep, rec, cache)
    mine = section_tables(rep, rec, pairs, tables, forms, mine)
    section_gates(rep, rec, pairs, mine, cfg, pairs_cfg, lines)
    _, alone = section_pairs(rep, rec, pairs, forms, cache)
    outliers = section_outliers(rep, rec, mine, cache)
    section_record(rep, protocol.read_text(encoding="utf-8"), run, rec, pairs, mine, forms, lines, logs, alone, outliers)
    rep.total()
    return rep, mine


# ---------------------------------------------------------------- planted errors
def edit_cell(path, where, column, change):
    rows = read_csv(path)
    hit = [r for r in rows if all(r[k] == v for k, v in where.items())]
    assert len(hit) == 1, (where, column, len(hit))
    old, hit[0][column] = hit[0][column], change(hit[0][column])
    assert old != hit[0][column], (where, column, old)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def edit_records(path, name, change):
    with np.load(path) as z:
        all_of = {k: z[k] for k in z.files}
    all_of[name] = change(all_of[name].copy())
    np.savez(path, **all_of)


def edit_text(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, (old, text.count(old))
    path.write_text(text.replace(old, new), encoding="utf-8")


def selftest(folder, run, log_paths, cache):
    """Every planted error is made in a fresh copy and has to make items fail that pass without it."""
    rep = Report()
    rep.say(f"E25.2 self-test of the independent check, copies of {run.name}")

    def result(name, change=None, mine=None):
        base = folder / name
        shutil.rmtree(base, ignore_errors=True)
        copy = base / run.name
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns("partial", "independent_check.txt"))
        logs, protocol = [base / p.name for p in log_paths], base / "protocol.md"
        for a, b in zip(log_paths, logs):
            shutil.copy(a, b)
        shutil.copy(ROOT / PROTOCOL, protocol)
        if change:
            change(copy, protocol)
        out = check(copy, logs, protocol, cache, quiet=True, mine=mine)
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

    def geometry(w, d, n, **more):
        return {"cell_bits": str(w), "digit_bits": str(d), "rows": str(n), **more}

    def one_more(v):
        return str(int(v) + 1)
    planted("count", "one zero sum more for cells of 2 and digits of 2 bits on 4 rows, K = 4 to 8", lambda c, _: edit_cell(
        c / "zero_sums.csv", geometry(2, 2, 4, K="4-8"), "zero_sums", one_more))
    planted("law", "the law of the digits 0.1 % too high in one row of zero_sums.csv", lambda c, _: edit_cell(
        c / "zero_sums.csv", geometry(1, 2, 8, K="2"), "law_digit", lambda v: f"{1.001 * float(v):.1f}"))
    planted("interval", "the interval of the count in place of the one over the instances for one calibration", lambda c, _: edit_cell(
        c / "two_events_by_calibration.csv", geometry(1, 4, 4, calibration="per line"), "over_digit_law_lo", lambda v: "0.980"))
    planted("kind", "one cancelling pair counted in two slices", lambda c, _: edit_cell(
        c / "pairs.csv", geometry(1, 4, 4, calibration="per line", pair=KINDS[2]), "cancelling", one_more))
    planted("median", "the mean number of events in place of the median for one geometry", lambda c, _: edit_cell(
        c / "geometries.csv", geometry(4, 1, 4), "median_events", lambda v: "54.51"))
    planted("case", "one miss more in one row of cases.csv", lambda c, _: edit_cell(
        c / "cases.csv", geometry(4, 8, 8, device="hermes2", calibration="per line", time="1 day"), "misses_of_s0", one_more))
    planted("gate", "gate G2 as failed in config.json", lambda c, _: (c / "config.json").write_text(
        re.sub(r'("G2[^"]*": )true', r"\1false", (c / "config.json").read_text())))
    planted("record", "one count of the Record with two digits exchanged", lambda c, protocol: edit_text(
        protocol, "13 893 against", "13 839 against"))
    planted("word", "`below` as `above` in one row of the table of the Record", lambda c, protocol: edit_text(
        protocol, "10.0 (2.8 to 19.2) | 154 | below", "10.0 (2.8 to 19.2) | 154 | above"))
    planted("range", "a range of the Record too narrow, 0.95/q to 1.93/q as 0.96/q to 1.93/q", lambda c, protocol: edit_text(
        protocol, "0.95/q to 1.93/q", "0.96/q to 1.93/q"))

    def moved(v):
        i, j = np.argwhere(v[:, :, 2] > 0)[0]
        v[i, j, 2:4] += [-1, 1]
        return v
    planted("moved", "one zero sum moved from K = 2 to K = 3 in the records", lambda c, _: edit_records(
        c / "records" / "cases.npz", "2_2_pcmlike_4_1__zeros", moved), records=True)
    place = next(v for v in cache("law_every_pattern", None) if v[0][:2] == (3, 2) and v[3][2:].sum() > 0.1)

    def halved(v):
        v[place[1], place[2], 2:] /= 2
        return v
    planted("digits", f"the law of the digits halved for one instance and time ({case_name(place[0])})", lambda c, _: edit_records(
        c / "records" / "cases.npz", f"{key(place[0])}__by_digit", halved), records=True)

    def one_outside(v):
        v[(37 * CASES.index((3, 8, "hermes1", 8, 0)) + 5) % INSTANCES, 3] += 1
        return v
    planted("outside", "one event more outside the alphabet in one instance (3-bit cells, 8-bit digits)", lambda c, _: edit_records(
        c / "records" / "cases.npz", "3_8_hermes1_8_0__outside", one_outside), records=True)

    def exchanged(v):
        k = int(np.argmax(v[0].sum(1)))
        v[:, k] = v[:, k][:, [0, 2, 1, 3]]
        return v
    planted("pairs", "one digit and slice and one digit, two slices exchanged for one instance in the records of the pairs",
            lambda c, _: edit_records(c / "records" / "pairs.npz", "1_4_hermes1_4_1", exchanged), records=True)
    rep.total()
    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--cache", default=None, metavar="DIR")
    ap.add_argument("--selftest", default=None, metavar="DIR")
    a = ap.parse_args()
    run = Path(a.run)
    logs = [ROOT / "logs" / "E25.2" / f"E25.2_{run.name}{v}.log" for v in ("", "_pairs")]
    if a.selftest:
        sys.exit(bool(selftest(Path(a.selftest), run, logs, caching(a.cache)).failed))
    rep, _ = check(run, logs, ROOT / PROTOCOL, caching(a.cache))
    (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
