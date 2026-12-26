#!/usr/bin/env python3
r"""Independent check of E30 (checks R3 and R4 of the protocol).

What generates the errors is imported: `calibration` and `deviations` of
experiments/E25/E25_measured_devices.py (the fitted devices of part B) and the exact interval of
src/pcm_ntt/stats.py. Everything else is written here and uses none of the code of the experiment: the
search of the constants A, the stored matrices and their slices, the residue slices, the drift of part A,
the converter decisions, the complete integer outputs, the residues, tables and divisions, the references,
their decoders and the solving of flagged outputs, the outcomes and every count. I run it from the top of
the repository:

    python3 -B experiments/E30/independent/e30_check.py --run results/E30/<run> --selftest \
        --instances-a 8 --instances-b 64

It writes <run>/independent_check.txt: one line per item, ending in PASS or FAIL, with the numbers
compared (mine / the table), and the line `TOTAL  <n> PASS, <m> FAIL`.

What it checks:
 A. the run: config.json against the numbers of the protocol, the SHA-256 of the files outside the
    experiment, the log, the shapes and the sums of the records;
 B. the codes: constants.csv by trying every odd A, with B = 3, 5 and 7 where there is a second factor, that
    takes the slices of the smallest one, and pairs_in_one_output.csv from every pair of wrong decisions of one
    output, each built as a complete integer output and decoded; G2 on every pattern of every table;
 C. part A: a sample of instances rebuilt at every time under every scheme and compared with the records:
    outcomes, verdicts of the references by kind, events, events of output 0, outputs left wrong. The codes
    decode the complete integer output Y = A B (W x) + E, the residue slices compare two complete sums, the
    references take their syndromes from complete outputs and the inputs; at one instance and time the partial
    sums are converted from the whole currents, rint((w + D) x), and not from the deviations alone;
 D. part B: the same for a sample of instances of every device and calibration;
 E. outcomes.csv, pooled.csv, events_per_product.csv, share_of_output_0.csv and outputs_left_wrong.csv
    from the records;
 F. cost.csv and energy_with_recomputation.csv from the slices, the records, array.csv of E10.1 and
    energy.csv of E26.1, every verdict at the energy of its kind;
 G. the gates, mine against config.json and the log; the tables of the log against the csv files;
 H. the numbers that the protocol states outside its Record;
 I. the Record: its tables, its sentences rebuilt from my values, every other number traced; the wrong
    products that a second computation lets pass are rebuilt in every instance where the records have one;
 J. with --selftest: errors planted in copies and in my own decoders, each of which must be found.
"""
import argparse
import csv
import functools
import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np  # noqa: E402

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "experiments" / "E25")]
import E25_measured_devices as E25  # noqa: E402
from pcm_ntt.stats import exact_interval  # noqa: E402

PROTOCOL = "experiments/E30/E30_protocol.md"
E10_1_RUN, E26_1_RUN = "results/E10.1/20261226_0226", "results/E26.1/20261226_1439"
NOT_OPENED = {"experiments/E30/E30_config.py", "experiments/E30/E30_codes_and_checks.py"}

Q, OMEGA, DIGITS = 7681, 5685, 13
NU_MEAN, NU_STD = 0.06, 0.0015                       # drift model of E1
TAUS = [25, 40, 63, 100, 160]
TIMES = ["0", "1 h", "1 day", "30 days", "1 year"]
DEVICES = ["hermes1", "hermes2", "pcmlike"]
CALIBRATIONS = ["two-point, population", "two-point, per line"]
INSTANCES = 64
PARTS = {"A": dict(rows=256, cell_bits=2, batch=1024), "B": dict(rows=16, cell_bits=1, batch=2048)}

# name: a second factor B, decoded after every digit, pairs of one slice in the table, a table at all
FAMILIES = {
    "AN per output, detection only": (False, False, False, False),
    "AN per output": (False, False, False, True),
    "AN per output, pairs of a slice": (False, False, True, True),
    "ABN per output": (True, False, False, True),
    "AN per digit": (False, True, False, True),
    "ABN per digit": (True, True, False, True),
}
CODES = [f"{f}, {w} A" for f in FAMILIES for w in ("smallest", "best")]
MODULI = {"residue slices mod 3": 3, "residue slices mod 15": 15}
FLAGGING = list(MODULI) + CODES                       # the schemes that flag single outputs
FACTORS = (3, 5, 7)                                    # B of the best constant; the smallest has B = 3
TWO, THREE, FOUR = "two references, detection only", "three references", "four references"
FACTOR = 21                                            # of the inputs of the second run
AGAIN, COPY = f"run twice, inputs times {FACTOR}", "a second copy of the array"
CHECKS = ["no check", "all-one checksum", TWO, THREE, FOUR, AGAIN, COPY]
THEN, SOLVE = ", then four references", ", then four references that solve flagged outputs"
SCHEMES = CHECKS + FLAGGING + [f + t for f in FLAGGING for t in (THEN, SOLVE)]
WITH_REFERENCES = [THREE, FOUR] + SCHEMES[len(CHECKS) + len(FLAGGING):]
ARRAYS = ["plain"] + FLAGGING
OUTCOMES = ["right", "repaired", "flagged", "wrong"]
KINDS = ["one event", "two events, one slice, one sign", "two events, other", "three events or more"]
PAIRS = ["one slice, one sign", "other"]


# ---------------------------------------------------------------- report
class Report:
    """One line per item: what is compared, how many values, how many differ, PASS or FAIL."""

    def __init__(self, quiet=False):
        self.lines, self.failed, self.items, self.quiet, self.letter = [], {}, 0, quiet, ""

    def say(self, line):
        self.lines.append(line)
        if not self.quiet:
            print(line, flush=True)

    def section(self, title):
        self.letter = title[0]
        self.say(title)

    def item(self, text, values, differ, extra=None):
        self.items += 1
        good = differ == 0 and values > 0
        if not good:
            self.failed[f"{self.letter}. {text}"] = int(differ)
        self.say(f"  {text:<96s} {int(values):>8d} values, {int(differ):>6d} differ  {'PASS' if good else 'FAIL'}")
        for e in ([] if extra is None else ([extra] if isinstance(extra, str) else extra)):
            self.say(f"      {e}")
        return good

    def equal(self, text, mine, theirs, extra=None):
        a, b = list(mine), list(theirs)
        if len(a) != len(b):
            return self.item(text, max(len(a), len(b), 1), max(len(a), len(b), 1), extra)
        bad = [(x, y) for x, y in zip(a, b) if x != y]
        shown = [f"mine {x} / the table {y}" for x, y in bad[:4]]
        extra = ([] if extra is None else ([extra] if isinstance(extra, str) else list(extra))) + shown
        return self.item(text, len(a), len(bad), extra)

    def holds(self, text, condition, extra=None):
        return self.item(text, 1, 0 if condition else 1, extra)


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest() if Path(path).is_file() else "missing"


# ---------------------------------------------------------------- the codes
def slices_for(largest, cell_bits):
    """Slices of cell_bits bits that hold every integer up to `largest`."""
    n = 1
    while (1 << (cell_bits * n)) <= largest:
        n += 1
    return n


def patterns(slices, cell_bits, per_digit, pairs):
    """The integer errors a table must hold: one wrong decision, and two of one slice with one sign."""
    out = set()
    for s in range(slices):
        base = 1 << (cell_bits * s)
        out.update([base] if per_digit else [base << d for d in range(DIGITS)])
        if pairs:
            out.update(base * ((1 << a) + (1 << b)) for b in range(DIGITS) for a in range(b))
    return sorted(out | {-v for v in out})


class Code:
    """A code with the constants A and B over the stored matrix A B W, and the decoder of a complete integer."""

    def __init__(self, family, cell_bits, A, B=1):
        _, self.per_digit, self.pairs, self.has_table = FAMILIES[family]
        self.family, self.cell_bits, self.A, self.B = family, cell_bits, A, B
        self.slices = slices_for(A * B * (Q - 1), cell_bits)
        self.table = patterns(self.slices, cell_bits, self.per_digit, self.pairs) if self.has_table else []
        self.value, self.known = np.zeros(A, dtype=np.int64), np.zeros(A, dtype=bool)
        self.known[0] = True
        for v in self.table:
            self.value[v % A], self.known[v % A] = v, True

    def decode(self, Y):
        """Quotient of complete integers Y = A B y + E, and masks: flagged, repaired."""
        r = Y % self.A
        flagged = ~self.known[r]
        y = (Y - np.where(flagged, 0, self.value[r])) // self.A     # exact where not flagged
        if self.B > 1:
            flagged |= y % self.B != 0
            y = y // self.B
        return y, flagged, (r != 0) & ~flagged


def separates(family, cell_bits, a, B, slices):
    """A is prime to B and the patterns have different residues mod a, none 0; without a table only none 0."""
    _, per_digit, pairs, has_table = FAMILIES[family]
    if math.gcd(a, B) > 1:
        return False
    p = np.array(patterns(slices, cell_bits, per_digit, pairs)) % a
    return bool((p != 0).all() and (not has_table or len(np.unique(p)) == len(p)))


class Pairs:
    """Every pair of different decisions of one output, each wrong by one level with either sign."""

    def __init__(self, slices, cell_bits):
        S, D = (v.ravel() for v in np.meshgrid(np.arange(slices), np.arange(DIGITS), indexing="ij"))
        i, j = np.triu_indices(len(S), 1)
        i, j = np.tile(i, 4), np.tile(j, 4)
        n = len(i) // 4
        self.si, self.sj = np.repeat([1, 1, -1, -1], n), np.repeat([1, -1, 1, -1], n)
        self.vi, self.vj = self.si << (cell_bits * S[i]), self.sj << (cell_bits * S[j])
        self.di, self.dj = D[i], D[j]
        self.same = (S[i] == S[j]) & (self.si == self.sj)

    def outcome(self, code, y0):
        """Masks flagged and left wrong, from complete outputs with the right value y0."""
        if not code.per_digit:
            y, flagged, _ = code.decode(code.A * code.B * y0 + (self.vi << self.di) + (self.vj << self.dj))
            return flagged, ~flagged & ((y - y0) % Q != 0)
        x = y0 >> 3                                                # any right sum of one digit
        one = self.di == self.dj                                   # both in the sum of one digit, or one in each of two
        y, fa, _ = code.decode(code.A * code.B * x + self.vi + np.where(one, self.vj, 0))
        z, fb, _ = code.decode(code.A * code.B * x + np.where(one, 0, self.vj))
        flagged = fa | fb
        return flagged, ~flagged & ((((y - x) << self.di) + ((z - x) << self.dj)) % Q != 0)


def search(family, cell_bits, step=2):
    """Smallest and best constants of a code, by trying every odd A (step 2) with the slices of the smallest.

    The smallest A has B = 3 where there is a second factor; the best is chosen among B = 3, 5 and 7 by the pairs
    of one slice and sign left wrong, then the other pairs, then A B.
    """
    second = FAMILIES[family][0]
    B0, a = 3 if second else 1, 3
    while not separates(family, cell_bits, a, B0, slices_for(a * B0 * (Q - 1), cell_bits)):
        a += 2
    n = slices_for(a * B0 * (Q - 1), cell_bits)
    pairs, left = Pairs(n, cell_bits), {}
    for B in FACTORS if second else (1,):
        for c in range(3 if step == 2 else 2, ((1 << (cell_bits * n)) - 1) // (B * (Q - 1)) + 1, step):
            if slices_for(c * B * (Q - 1), cell_bits) == n and separates(family, cell_bits, c, B, n):
                wrong = pairs.outcome(Code(family, cell_bits, c, B), 123_456_789)[1]
                left[c, B] = (int((wrong & pairs.same).sum()), int((wrong & ~pairs.same).sum()))
    best = min(left, key=lambda k: (left[k], k[0] * k[1]))
    size = (int(pairs.same.sum()), int((~pairs.same).sum()))
    return {"slices": n, "constants": len(left), "smallest": (a, B0), "best": best,
            "ties": [k for k in left if left[k] == left[best]],
            "smallest_left": [v / m for v, m in zip(left[a, B0], size)],
            "best_left": [v / m for v, m in zip(left[best], size)]}


# ---------------------------------------------------------------- the transform and its references
def transform_matrix(rows):
    w = pow(OMEGA, 256 // rows, Q)
    return np.array([[pow(w, i * j % rows, Q) for j in range(rows)] for i in range(rows)], dtype=np.int64), w


class References:
    """Syndromes of a complete output y of inputs x, the rules that repair, and flagged outputs solved."""

    def __init__(self, rows, w):
        self.rows = rows
        inv = pow(w, Q - 2, Q)
        self.z = np.array([pow(inv, i, Q) for i in range(rows)], dtype=np.int64)
        self.weights = np.array([[pow(int(z), r, Q) for z in self.z] for r in range(4)], dtype=np.int64)
        self.at = {int(z): i for i, z in enumerate(self.z)}
        a = {pow(2, e, Q) for e in range(2 * DIGITS - 1)}          # exponents 0 to 24 in both parts
        self.alphabet = sorted(a | {Q - v for v in a})
        self.inverse = {v: pow(v, Q - 2, Q) for v in self.alphabet}
        self.splits = {}                                           # sum of two values: the pairs of values
        for u in self.alphabet:
            for v in self.alphabet:
                self.splits.setdefault((u + v) % Q, []).append((u, v))

    def syndromes(self, y, x):
        """s_r = sum_i w^(-r i) y_i - rows x_r mod q, r = 0 to 3."""
        return (self.weights @ (y % Q) - self.rows * x[:4]) % Q

    def one(self, s):
        """Coordinate and value of one error that explains every syndrome of s, else None."""
        if s[0] == 0:
            return None
        hit = np.nonzero(self.z * int(s[0]) % Q == s[1])[0]
        if not len(hit):
            return None
        i, v = int(hit[0]), int(s[0])
        return ((i, v),) if self.explains(((i, v),), s) else None

    def explains(self, errors, s):
        return all(sum(v * int(self.weights[r, i]) for i, v in errors) % Q == s[r] for r in range(len(s)))

    def two(self, s):
        """Two errors with values of A: every split s0 = u + v, every coordinate of u."""
        found = set()
        for u, v in self.splits.get(int(s[0]), ()):
            zj = (int(s[1]) - u * self.z) % Q * self.inverse[v] % Q
            ok = (u * self.weights[2] + v * (zj * zj % Q)) % Q == s[2]
            ok &= (u * self.weights[3] + v * (zj * zj % Q * zj % Q)) % Q == s[3]
            for i in np.nonzero(ok)[0]:
                j = self.at.get(int(zj[i]))
                if j is not None and j != i:
                    found.add(tuple(sorted(((int(i), u), (j, v)))))
        return found.pop() if len(found) == 1 else None

    def at_places(self, places, s):
        """Errors at one or two known places from s0 (and s1), if the other syndromes agree, else None."""
        if len(places) == 1:
            errors = ((places[0], int(s[0])),)
        else:
            i, j = places
            zi, zj = int(self.z[i]), int(self.z[j])
            b = (int(s[1]) - zi * int(s[0])) * pow(zj - zi, -1, Q) % Q
            errors = ((i, (int(s[0]) - b) % Q), (j, b))
        return errors if self.explains(errors, s) else None

    def check(self, y, x, true, references, flags=None, solve=False):
        """Masks flagged, repaired, wrong of the products under three (rule all) or four references (rule 5), and
        the number of verdicts by kind: accepted, one repair, two repairs, rejected.

        flags: outputs that a code has flagged. A product with any is flagged; with `solve` one or two of them
        are taken as errors at known places, whatever stands in y there. For its verdict a product that stays
        flagged by the code counts as accepted, and one with outputs solved for as two repairs.
        """
        S = self.syndromes(y, x)[:references]
        n = np.zeros(y.shape[1], dtype=int) if flags is None else flags.sum(axis=0)
        flagged, repaired, out = n > 0, np.zeros(y.shape[1], dtype=bool), y % Q
        kind = np.zeros(y.shape[1], dtype=int)
        for b in np.nonzero(S.any(axis=0) & (n == 0))[0]:
            fix = self.one(S[:, b])
            if fix is None and references == 4:
                fix = self.two(S[:, b])
            flagged[b], repaired[b], kind[b] = fix is None, fix is not None, len(fix) if fix else 3
            for i, v in fix or ():
                out[i, b] = (out[i, b] - v) % Q
        if solve:
            for b in np.nonzero((n > 0) & (n <= 2))[0]:
                fix = self.at_places([int(i) for i in np.nonzero(flags[:, b])[0]], S[:, b])
                flagged[b], repaired[b], kind[b] = fix is None, fix is not None, 2
                for i, v in fix or ():
                    out[i, b] = (out[i, b] - v) % Q
        return flagged, repaired, (out != true).any(axis=0), np.bincount(kind, minlength=4)


def tally(flagged, repaired, wrong):
    """right, repaired, flagged, wrong."""
    f = flagged
    return np.array([(~f & ~wrong & ~repaired).sum(), (~f & ~wrong & repaired).sum(), f.sum(), (~f & wrong).sum()])


# ---------------------------------------------------------------- the arrays
def digit_slices(M, n, cell_bits):
    return [((M >> (cell_bits * s)) & ((1 << cell_bits) - 1)).astype(np.float64) for s in range(n)]


def drift_deviations(slices, seed, tau):
    """Part A: exponents drawn slice by slice from one generator, currents over the mean drift."""
    rng = np.random.default_rng(seed)
    return [w * (tau ** -(NU_MEAN + NU_STD * rng.standard_normal(w.shape)) / tau ** -NU_MEAN - 1.0) for w in slices]


class Stored:
    """What E25's `deviations` needs of a model: the slices of the stored matrix."""

    def __init__(self, slices):
        self.slices = [w.astype(np.int64) for w in slices]


class ReadOut:
    """Wrong decisions of the slices of one array for the inputs x: errors per digit, events of an output."""

    def __init__(self, slices, D, x, cell_bits, whole=False):
        rows, B = x.shape
        self.E = np.zeros((DIGITS, rows, B), dtype=np.int64)       # sum over the slices, before 2^d
        self.count = np.zeros((rows, B), dtype=np.int32)
        signs = np.zeros((2, len(slices), rows, B), dtype=np.int8)
        for d in range(DIGITS):
            bits = ((x >> d) & 1).astype(np.float64)
            for s, (w, dev) in enumerate(zip(slices, D)):
                if whole:                                          # the converter sees the whole current
                    level = np.rint((w + dev) @ bits).astype(np.int64) - (w @ bits).astype(np.int64)
                    row, col = np.nonzero(level)
                    v = level[row, col]
                else:
                    R = dev @ bits
                    row, col = np.nonzero(np.abs(R) > 0.5)
                    v = np.rint(R[row, col]).astype(np.int64)
                if len(row):
                    self.E[d, row, col] += v << (cell_bits * s)
                    self.count[row, col] += 1
                    signs[(v < 0).astype(int), s, row, col] += 1
        self.same = (signs >= 2).any(axis=(0, 1))                  # two events or more of one slice and sign

    def total(self):
        return sum(self.E[d] << d for d in range(DIGITS))


def by_kind(bad, count, same):
    """Outputs of the mask by their events: one, two of one slice and sign, two others, three or more."""
    two = bad & (count == 2)
    return [int((bad & (count == 1)).sum()), int((two & same).sum()), int((two & ~same).sum()),
            int((bad & (count >= 3)).sum())]


class Part:
    """Matrices, codes and references of one part, and every scheme on one instance and time."""

    def __init__(self, part, found):
        self.part, p = part, PARTS[part]
        self.rows, self.c, self.batch = p["rows"], p["cell_bits"], p["batch"]
        self.W, self.w = transform_matrix(self.rows)
        self.refs = References(self.rows, self.w)
        self.plain = digit_slices(self.W, slices_for(Q - 1, self.c), self.c)
        self.residue = {n: digit_slices(self.W % m, slices_for(m - 1, self.c), self.c) for n, m in MODULI.items()}
        self.codes = {f"{f}, {w} A": Code(f, self.c, *found[f][w]) for f in FAMILIES for w in ("smallest", "best")}
        self.stored, self.passed = {}, {AGAIN: [], COPY: []}
        for k in self.codes.values():
            M = k.A * k.B * self.W
            self.stored[(k.A * k.B, k.slices)] = digit_slices(M, k.slices, self.c)
            assert np.array_equal(sum(w.astype(np.int64) << (self.c * s) for s, w in
                                      enumerate(self.stored[(k.A * k.B, k.slices)])), M)

    def cells(self, draw):
        """Deviations of every array of an instance: draw(slices, copy) for one array."""
        beside = [w for v in self.residue.values() for w in v]
        D = draw(self.plain + beside, 0)
        return D, draw(self.plain, 1), {key: draw(w, 0) for key, w in self.stored.items()}

    def run(self, cells, x, whole=False):
        """Outcomes (49 x 4), events (15), events of output 0 (15), outputs left wrong (14 x 4), the last for the
        residue slices by the events of the plain slices alone (2 x 4), and the verdicts of the references (30 x 4)."""
        D, D2, coded = cells
        exact, none = self.W @ x, np.zeros(x.shape[1], dtype=bool)  # integers, not reduced
        true, n = exact % Q, len(self.plain)
        out, events, first, left, plain_only, verdicts = {}, [], [], [], [], {}

        def count(c):
            events.append(int(c.sum()))
            first.append(int(c[0].sum()))

        def behind(name, y, flags, repaired):
            """A scheme that flags outputs: alone, and behind it the four references in both ways."""
            bad = (y % Q != true) & ~flags
            out[name] = tally(flags.any(axis=0), repaired, bad.any(axis=0))
            for then, solve in ((THEN, False), (SOLVE, True)):
                f, p, w, verdicts[name + then] = self.refs.check(y, x, true, 4, flags, solve)
                out[name + then] = tally(f, p | repaired, w)
            return bad
        plain = ReadOut(self.plain, D[:n], x, self.c, whole)
        count(plain.count)
        Y = exact + plain.total()                                  # the complete integer output
        y = Y % Q
        wrong = (y != true).any(axis=0)
        S = self.refs.syndromes(Y, x)
        out["no check"] = tally(none, none, wrong)
        out["all-one checksum"] = tally(S[0] != 0, none, wrong)
        out[TWO] = tally((S[0] != 0) | (S[1] != 0), none, wrong)
        for name, references in ((THREE, 3), (FOUR, 4)):
            *masks, verdicts[name] = self.refs.check(Y, x, true, references)
            out[name] = tally(*masks)
        for name, dev, inputs, want in ((AGAIN, D[:n], FACTOR * x % Q, FACTOR * y % Q), (COPY, D2, x, y)):
            r = ReadOut(self.plain, dev, inputs, self.c, whole)
            differ = ((self.W @ inputs + r.total()) % Q != want).any(axis=0)
            out[name] = tally(differ, none, wrong)
            for b in np.nonzero(~differ & wrong)[0]:               # the events of the two runs of such a product
                self.passed[name].append((int(plain.count[:, b].sum()), int(r.count[:, b].sum())))
        at = n
        for name, m in MODULI.items():
            slices = self.residue[name]
            r = ReadOut(slices, D[at:at + len(slices)], x, self.c, whole)
            at += len(slices)
            stored = sum(w.astype(np.int64) << (self.c * s) for s, w in enumerate(slices))
            total = stored @ x + r.total()                         # the complete sum of the residue slices
            count(plain.count + r.count)
            bad = behind(name, Y, (Y - total) % m != 0, none)
            left.append(by_kind(bad, plain.count + r.count, plain.same | r.same))
            plain_only.append(by_kind(bad, plain.count, plain.same))
        kept = {}
        for name, k in self.codes.items():
            key = (k.A * k.B, k.slices)
            if (key, k.family) in kept:                            # the smallest A is the best one
                other = kept[(key, k.family)]
                for t in ("", THEN, SOLVE):
                    out[name + t] = out[other + t]
                    if t:
                        verdicts[name + t] = verdicts[other + t]
                i = ARRAYS.index(other)
                events.append(events[i])
                first.append(first[i])
                left.append(left[i - 1])
                continue
            kept[(key, k.family)] = name
            r = ReadOut(self.stored[key], coded[key], x, self.c, whole)
            count(r.count)
            if k.per_digit:
                got, flags, rep = np.zeros_like(exact), np.zeros(x.shape, dtype=bool), np.zeros(x.shape, dtype=bool)
                for d in range(DIGITS):
                    g, f, p = k.decode(k.A * k.B * (self.W @ ((x >> d) & 1)) + r.E[d])
                    got, flags, rep = got + (g << d), flags | f, rep | p
            else:
                got, flags, rep = k.decode(k.A * k.B * exact + r.total())
            left.append(by_kind(behind(name, got, flags, rep.any(axis=0)), r.count, r.same))
        return np.array([out[s] for s in SCHEMES]), np.array(events), np.array(first), np.array(left), np.array(plain_only), \
            np.array([verdicts[s] for s in WITH_REFERENCES])


def instance_a(P, k, j, whole=False):
    """Part A, instance k at the time of place j."""
    x = np.random.default_rng([301, k, j]).integers(0, Q, (P.rows, P.batch))
    tau = float(TAUS[j])
    return P.run(P.cells(lambda w, copy: drift_deviations(w, 30000 + 5000 * copy + k, tau)), x, whole)


def instance_b(P, d, c, k, cal, whole_at=None):
    """Part B, one instance at its five times."""
    dev, how = DEVICES[d], CALIBRATIONS[c]
    D, D2, coded = P.cells(lambda w, copy: E25.deviations(
        Stored(w), dev, 1, cal, np.random.default_rng([3000, d, c, k, copy]), how,
        np.random.default_rng([3000, d, c, k, copy, 7])))
    out = []
    for j in range(len(TIMES)):
        x = np.random.default_rng([301, 3000, d, c, k, j]).integers(0, Q, (P.rows, P.batch))
        out.append(P.run((D[j], D2[j], {n: v[j] for n, v in coded.items()}), x, j == whole_at))
    return out


# ---------------------------------------------------------------- what I compute once
def spread(n):
    """n of the 64 instances, evenly over the run."""
    return sorted({int(round(v)) for v in np.linspace(0, INSTANCES - 1, n)})


def rebuild(found, ks_a, ks_b, say):
    """Every value of the records for the sampled instances of both parts."""
    parts = {p: Part(p, found[p]) for p in PARTS}
    mine = {}
    for k in ks_a:
        r = [instance_a(parts["A"], k, j, whole=(k == ks_a[0] and j == 2)) for j in range(len(TAUS))]
        mine[("A", k)] = [np.array([v[i] for v in r]) for i in range(6)]
        say(f"part A, instance {k} rebuilt")
    for d, dev in enumerate(DEVICES):
        cal = E25.calibration(dev, 1)
        for c in range(len(CALIBRATIONS)):
            for k in ks_b:
                r = instance_b(parts["B"], d, c, k, cal, 1 if k == ks_b[0] else None)
                mine[(f"B_{dev}_{c}", k)] = [np.array([v[i] for v in r]) for i in range(6)]
            say(f"part B, {dev}, {CALIBRATIONS[c]}: {len(ks_b)} instances rebuilt")
    return parts, mine


# ---------------------------------------------------------------- tables from the records
FIELDS = ("outcome", "events", "events_of_output_0", "left_wrong", "verdicts")


def cases():
    yield "A", "drift model of E1", "mean drift", [str(t) for t in TAUS], "A"
    for dev in DEVICES:
        for c, how in enumerate(CALIBRATIONS):
            yield "B", dev, how, TIMES, f"B_{dev}_{c}"


@functools.lru_cache
def drawn(n):
    """How often each of n instances is drawn in each of the 4000 replicates."""
    pick = np.random.default_rng(1).integers(0, n, (4000, n))
    return np.array([np.bincount(p, minlength=n) for p in pick], dtype=float)


def bootstrap(num, size):
    """Share of wrong products: 4000 replicates of the instances drawn by default_rng(1)."""
    b = drawn(len(num)) @ num / (len(num) * size)
    return num.sum() / (len(num) * size), np.percentile(b, 2.5), np.percentile(b, 97.5)


def shares(v, n):
    return {"delivered_right_share": f"{(v[0] + v[1]) / n:.5f}", "flagged_share": f"{v[2] / n:.5f}"}


def upper(k, n):
    return f"{exact_interval(int(k), int(n))[1]:.3e}"


def count_tables(z):
    """outcomes, pooled, events_per_product, share_of_output_0 and outputs_left_wrong from the records alone."""
    t = {k: [] for k in ("outcomes", "pooled", "events_per_product", "share_of_output_0", "outputs_left_wrong")}
    for part, dev, how, times, key in cases():
        o, e, f, w, _ = (z[f"{key}_{n}"] for n in FIELDS)
        size, case = PARTS[part]["batch"], {"part": part, "device": dev, "calibration": how}
        n = len(o) * size
        for j, at in enumerate(times):
            for i, s in enumerate(SCHEMES):
                v = o[:, j, i].sum(axis=0)
                p, lo, hi = bootstrap(o[:, j, i, 3].astype(float), size)
                t["outcomes"].append({**case, "time": at, "scheme": s, "products": n, **dict(zip(OUTCOMES, map(int, v))),
                                      **shares(v, n), "wrong_share": f"{p:.3e}", "wrong_lo": f"{lo:.3e}",
                                      "wrong_hi": f"{hi:.3e}", "wrong_exact_hi": upper(v[3], n)})
            total, first = e[:, j].sum(axis=0), f[:, j].sum(axis=0)
            t["events_per_product"].append({**case, "time": at, **{a: f"{v / n:.4g}" for a, v in zip(ARRAYS, total)}})
            t["share_of_output_0"].append({**case, "time": at, **{a: f"{b / max(v, 1):.4f}" for a, b, v in
                                                                 zip(ARRAYS, first, total)}})
        for i, s in enumerate(FLAGGING):
            v = w[:, :, i].sum(axis=(0, 1))
            t["outputs_left_wrong"].append({**case, "code": s, "outputs_left_wrong": int(v.sum()),
                                            **dict(zip(KINDS, map(int, v)))})
        for i, s in enumerate(SCHEMES):
            v, m = o[:, :, i].sum(axis=(0, 1)), n * len(times)
            t["pooled"].append({**case, "scheme": s, "products": m, **dict(zip(OUTCOMES, map(int, v))), **shares(v, m),
                                "wrong_share": f"{v[3] / m:.3e}", "wrong_exact_hi": upper(v[3], m)})
    return t


# ---------------------------------------------------------------- the codes and the cost
def constants_table(found):
    return [{"cell_bits": p["cell_bits"], "family": f, "slices": r["slices"], "constants": r["constants"],
             "smallest_A": r["smallest"][0], "B": r["smallest"][1],
             **{f"{k}_left_wrong": f"{v:.4f}" for k, v in zip(("one_slice", "others"), r["smallest_left"])},
             "best_A": r["best"][0], "best_B": r["best"][1],
             **{f"best_{k}_left_wrong": f"{v:.4f}" for k, v in zip(("one_slice", "others"), r["best_left"])}}
            for part, p in PARTS.items() for f, r in found[part].items()]


def table_is_repaired(code, y0):
    """G2: patterns tried, and how many are not repaired; without a table single decisions that raise no flag."""
    p = np.array(code.table if code.has_table else patterns(code.slices, code.cell_bits, code.per_digit, False))
    y, flagged, repaired = code.decode(code.A * code.B * y0 + p)
    return len(p), int((flagged | ~repaired | (y != y0)).sum() if code.has_table else (~flagged).sum())


def pairs_table(codes):
    rows, g2 = [], [0, 0]
    for part in PARTS:
        for name, k in codes[part].items():
            g2 = [a + b for a, b in zip(g2, table_is_repaired(k, 98_765_431))]
            pairs = Pairs(k.slices, k.cell_bits)
            flagged, wrong = pairs.outcome(k, 123_456_789)
            for kind, m in zip(PAIRS, (pairs.same, ~pairs.same)):
                v = [int(m.sum()), int((m & ~flagged & ~wrong).sum()), int((m & flagged).sum()), int((m & wrong).sum())]
                rows.append({"part": part, "code": name, "A": k.A, "B": k.B, "slices": k.slices, "pair": kind,
                             **dict(zip(("pairs", "repaired", "flagged", "left_wrong"), v)),
                             "left_wrong_share": f"{v[3] / v[0]:.4f}"})
    return rows, g2


def energies():
    """nJ of a transform: the array of E10.1, and of E26.1 the verdicts, the buffer and the digital transform."""
    array = [r for r in read_csv(f"{E10_1_RUN}/array.csv") if r["case"] == "7681, residue"]
    assert len(array) == 1 and array[0]["one_copy"] == "True" and array[0]["law"] == "uniform"
    assert int(array[0]["conversions"]) == 256 * slices_for(Q - 1, 2) * DIGITS
    rows, out = read_csv(f"{E26_1_RUN}/energy.csv"), {"array": float(array[0]["energy_nJ"])}
    wanted = [(c, k, w + ", slow") for c in ("checker3", "checker4") for k, w in (
        ("accepted", "no error"), ("one repair", "one wrong coefficient"),
        ("two repairs", "two wrong coefficients, values in A"), ("rejected", "three wrong coefficients, values in A"))]
    wanted += [("buffer", "", "0 repairs per transform"), ("ntt", "", "transforms back to back")]
    for design, kind, window in wanted:
        for simulation, delay in (("zero delay", "1.0"), ("cell delays", "0.35")):
            r = [x for x in rows if (x["design"], x["window"], x["simulation"], x["inputs"], x["input_delay_ns"]) ==
                 (design, window, simulation, "edge", delay)]
            assert len(r) == 1 or (design, kind) == ("checker3", "two repairs")
            out[design, kind, simulation] = float(r[0]["energy_per_transform_nJ"]) if r else 0.0
    return out


def references_of(scheme):
    """The checker of E26.1 that a scheme needs, or None."""
    if scheme == THREE:
        return "checker3"
    return "checker4" if scheme == FOUR or scheme.endswith((THEN, SOLVE)) else None


def cost_table(codes, nJ):
    rows = []
    for part, p in PARTS.items():
        plain = slices_for(Q - 1, p["cell_bits"])
        for s in SCHEMES:
            base = s.removesuffix(SOLVE).removesuffix(THEN)
            k = codes[part].get(base)
            n = k.slices if k else plain + (slices_for(MODULI[base] - 1, p["cell_bits"]) if base in MODULI else 0)
            twice = 2 if s in (AGAIN, COPY) else 1
            ratio = n * twice / plain
            check = references_of(s) if part == "A" else None
            rows.append({"part": part, "scheme": s, "A": k.A if k else "", "B": k.B if k else "", "slices": n,
                         "conversions": p["rows"] * n * DIGITS * twice, "extra_conversions": f"{ratio - 1:.4f}",
                         "cells": p["rows"] ** 2 * n * (2 if s == COPY else 1),
                         "array_nJ": f"{nJ['array'] * ratio:.2f}" if part == "A" else "",
                         "extra_array_nJ": f"{nJ['array'] * (ratio - 1):.2f}" if part == "A" else "",
                         **{c: f"{nJ[check, 'accepted', sim] + nJ['buffer', '', sim]:.2f}" if check else "" for c, sim in
                            (("check_nJ", "zero delay"), ("check_nJ_cell_delays", "cell delays"))}})
    return rows


KINDS_OF_VERDICT = ["accepted", "one repair", "two repairs", "rejected"]


def joules(z, codes, nJ, scheme, j):
    """nJ of a product of part A at the time of place j, zero delay: the array, the verdict at the energy of its kind
    with the buffer, and the digital transform for the flagged share. The array as cost.csv gives it, to 0.01 nJ."""
    base, zero = scheme.removesuffix(SOLVE).removesuffix(THEN), "zero delay"
    k, plain = codes["A"].get(base), slices_for(Q - 1, 2)
    n = k.slices if k else plain + (slices_for(MODULI[base] - 1, 2) if base in MODULI else 0)
    array = round(nJ["array"] * n / plain * (2 if scheme in (AGAIN, COPY) else 1), 2)
    o, verdict, checker = z["A_outcome"][:, j, SCHEMES.index(scheme)].sum(axis=0), 0.0, references_of(scheme)
    if checker:
        v = z["A_verdicts"][:, j, WITH_REFERENCES.index(scheme)].sum(axis=0)
        verdict = sum(a * nJ[checker, kind, zero] for a, kind in zip(v, KINDS_OF_VERDICT)) / v.sum() + nJ["buffer", "", zero]
    return array, verdict, o[2] / o.sum() * nJ["ntt", "", zero]


def recomputation_table(z, outcomes, codes, nJ):
    """energy_with_recomputation.csv; the total is their sum before the last two are rounded."""
    rows = []
    for r in (r for r in outcomes if r["part"] == "A"):
        parts = joules(z, codes, nJ, r["scheme"], TAUS.index(int(r["time"])))
        rows.append({"time": r["time"], "scheme": r["scheme"],
                     **{c: f"{v:.2f}" for c, v in zip(("array_nJ", "verdict_and_buffer_nJ", "recomputation_nJ"), parts)},
                     "total_nJ": f"{sum(parts):.2f}", "wrong_share": r["wrong_share"]})
    return rows


def table_items(rep, name, mine, path):
    """Every entry of a table against mine, row by row in the order of the table."""
    theirs = read_csv(path)
    a, b = [str(v) for r in mine for v in r.values()], [v for r in theirs for v in r.values()]
    text = f"{name}: every entry ({len(theirs)} rows)"
    if list(mine[0]) != list(theirs[0]) or len(a) != len(b):
        return rep.item(text, max(len(a), len(b)), max(len(a), len(b)), "other columns or rows")
    bad, n = [(i, x, y) for i, (x, y) in enumerate(zip(a, b)) if x != y], len(mine[0])
    return rep.item(text, len(a), len(bad), [f"row {i // n + 1}, {list(mine[0])[i % n]}: mine {x} / the table {y}"
                                             for i, x, y in bad[:3]])


# ---------------------------------------------------------------- the Record
def squeeze(s):
    return re.sub(r"\s+", " ", s)


def big(n):
    """200974 as 200 974; four figures stay together."""
    return str(int(n)) if n < 10_000 else f"{int(n):,}".replace(",", " ")


def wrong_text(k, n):
    """A share of wrong products as the Record writes it: 0, 8.916e-2, or three decimals from 0.1 on."""
    v = k / n
    if not k:
        return "0"
    if v >= 0.0999995:
        return f"{v:.3f}"
    m, e = f"{v:.3e}".split("e")
    return f"{m}e{int(e)}"


def listed(v):
    v = [str(x) for x in v]
    return ", ".join(v[:-1]) + " and " + v[-1] if len(v) > 1 else "".join(v)


class Shares:
    """Counts of the outcomes by case and time, from the records."""

    def __init__(self, z):
        self.o, self.n = {}, {}
        for part, dev, how, times, key in cases():
            for j, t in enumerate(times):
                for i, s in enumerate(SCHEMES):
                    self.o[key, t, s] = [int(v) for v in z[f"{key}_outcome"][:, j, i].sum(axis=0)]
            self.n[key] = INSTANCES * PARTS[part]["batch"]
        self.few = [(key, t) for p, _, _, times, key in cases() if p == "B" for t in times]

    def good(self, key, t, s):
        return self.o[key, t, s][0] + self.o[key, t, s][1]

    def right(self, key, t, s):
        return f"{self.good(key, t, s) / self.n[key]:.4f}"

    def wrong(self, key, t, s):
        return wrong_text(self.o[key, t, s][3], self.n[key])

    def both(self, key, t, s):
        return f"{self.right(key, t, s)} / {self.wrong(key, t, s)}"

    def total(self, part, s, i=3):
        return sum(v[i] for (key, _, q), v in self.o.items() if key[0] == part and q == s)

    def more(self, s, sign, group=None):
        """Cases and times at which s delivers more (or fewer) right products than four references."""
        return [(k, t) for k, t in (group or self.few) if sign * (self.good(k, t, s) - self.good(k, t, FOUR)) > 0]


def record_tables(mine, sh, z):
    """The five tables of the Record, line by line, from my values."""
    t = {}
    pair = {(r["part"], r["code"], r["pair"]): f"{r['left_wrong'] / r['pairs']:.4f}" for r in mine["pairs"]}

    def name(A, B):
        return f"{A} x {B}" if B and int(B) > 1 else str(A)
    t["the constants"] = [
        f"| {f} | {part} | {r['slices']} | {name(*r['smallest'])} | "
        + " / ".join(pair[part, f"{f}, smallest A", p] for p in PAIRS)
        + f" | {name(*r['best'])} ({r['constants']}) | "
        + " / ".join(pair[part, f"{f}, best A", p] for p in PAIRS) + " |"
        for part in PARTS for f, r in mine["found"][part].items()]
    cost = {r["scheme"]: r for r in mine["cost"] if r["part"] == "A"}

    def line(shown, s, times=TAUS):
        c = cost[s]
        x = float(c["extra_conversions"])
        return (f"| {shown} | {name(c['A'], c['B']) if c['A'] else ''} | {f'{100 * x:.1f} %' if x else '0'} | ".replace(
            "|  |", "| |") + " | ".join(sh.both("A", str(q), s) for q in times) + " |")
    t["part A, every scheme alone"] = [line(s, s) for s in CHECKS + FLAGGING]
    t["part A, the two together"] = [
        line(f"{s}, four references solve", s + SOLVE) for s in list(MODULI) + [f"{f}, best A" for f in FAMILIES]]
    rows, words = [], {"0": "first read"}
    for part, dev, how, times, key in cases():
        for at in times if part == "B" else ():
            if sh.good(key, at, FOUR) >= sh.n[key] / 1000:
                rows.append(f"| {dev}, {how.split(', ')[1]} | {words.get(at, at)} | {sh.right(key, at, 'no check')} | "
                            + " | ".join(sh.both(key, at, s) for s in (
                                FOUR, "ABN per output, best A", "AN per digit, best A", "AN per digit, best A" + SOLVE,
                                "ABN per digit, best A" + SOLVE)) + " |")
    t["part B"] = rows
    t["the energy"] = [
        f"| {shown} | " + " | ".join(f"{sum(joules(z, mine['codes'], mine['nJ'], s, j)):.1f}" for j in range(len(TAUS))) + " |"
        for shown, s in [(THREE, THREE), (FOUR, FOUR)] + [(f"{f}, best A, four references solve", f"{f}, best A" + SOLVE)
                                          for f in ("ABN per output", "AN per digit", "ABN per digit")]]
    return t


def second_runs(mine, z):
    """Wrong products that a second computation lets pass, in every instance and time of the records: for each its
    part, instance and time, the events in the two runs, its wrong outputs, and the events of the second run in them."""
    found = {AGAIN: [], COPY: []}
    for part, dev, how, times, key in cases():
        P, passes = mine["parts"][part], z[f"{key}_outcome"][:, :, [SCHEMES.index(s) for s in found], 3]
        cal = E25.calibration(dev, 1) if part == "B" and passes.any() else None
        for k in np.nonzero(passes.any(axis=(1, 2)))[0].tolist():
            def cells(copy, j):
                if part == "A":
                    return drift_deviations(P.plain, 30000 + 5000 * copy + k, float(TAUS[j]))
                seed = [3000, DEVICES.index(dev), CALIBRATIONS.index(how), k, copy]
                return E25.deviations(Stored(P.plain), dev, 1, cal, np.random.default_rng(seed), how,
                                      np.random.default_rng(seed + [7]))[j]
            for j in np.nonzero(passes[k].any(axis=1))[0].tolist():
                seed = [301, k, j] if part == "A" else [301, 3000, DEVICES.index(dev), CALIBRATIONS.index(how), k, j]
                x = np.random.default_rng(seed).integers(0, Q, (P.rows, P.batch))
                a = ReadOut(P.plain, cells(0, j), x, P.c)
                e = a.total() % Q
                for s, b, f in ((AGAIN, ReadOut(P.plain, cells(0, j), FACTOR * x % Q, P.c), FACTOR),
                                (COPY, ReadOut(P.plain, cells(1, j), x, P.c), 1)):
                    ok = (b.total() % Q == f * e % Q).all(axis=0) & e.any(axis=0)
                    found[s] += [(key, k, j, int(a.count[:, t].sum()), int(b.count[:, t].sum()),
                                  int((e[:, t] != 0).sum()), int(b.count[e[:, t] != 0, t].sum())) for t in np.nonzero(ok)[0]]
    return found


def record_claims(mine, sh, z, log):
    """Sentences of the Record with my numbers in them: text, the condition that it needs, a note, and where
    the condition fails the sentence that my values support."""
    clock = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d:\d\d):\d\d JST\]", log, re.M)
    e29 = sum(int(r["wrong_repairs"]) for r in read_csv("results/E29/20261225_2249/system.csv")
              if r["scheme"].startswith("3 references"))
    codes, found, b = mine["codes"]["A"], mine["found"]["A"], mine["codes"]["B"]
    an, an0, abn, abn0 = "AN per output, best A", "AN per output, smallest A", "ABN per output, best A", \
        "ABN per output, smallest A"
    dig, dig0, abnd, abnd0 = "AN per digit, best A", "AN per digit, smallest A", "ABN per digit, best A", \
        "ABN per digit, smallest A"
    pairs, det, (mod3, mod15) = "AN per output, pairs of a slice, best A", "AN per output, detection only, best A", MODULI
    nA, nB = sh.n["A"] * len(TAUS), sh.n["B_hermes1_0"] * len(sh.few)
    A = [("A", str(t)) for t in TAUS]

    def at(s, sign):
        return [t for _, t in sh.more(s, sign, A)]
    plain7, plain13 = slices_for(Q - 1, 2), slices_for(Q - 1, 1)
    kinds = [z["A_left_wrong"][:, :, FLAGGING.index(c)].sum(axis=(0, 1)) for c in (pairs, abnd)]
    no_pair = {(r["part"], r["code"]) for r in mine["pairs"]} - {(r["part"], r["code"]) for r in mine["pairs"] if r["left_wrong"]}
    ev, first = z["A_events"].sum(axis=0), z["A_events_of_output_0"].sum(axis=0)
    ratio = [[ev[j, ARRAYS.index(c)] / ev[j, 0] for c in CODES] for j in (0, 1)]
    xs = [codes[c].slices / plain7 for c in CODES]
    few = [q for q in sh.few if sh.good(*q, FOUR) >= sh.n[q[0]] / 1000]

    def three_figures(v):
        return f"{v:.2f}" if v < 9.995 else f"{v:.1f}"

    def zero_share(c):
        i = ARRAYS.index(c)
        return first[0, i] / ev[0, i]

    def constants(k):
        return f"A = {k.A} and B = {k.B}"
    shown = [THREE, FOUR, abn + SOLVE, dig + SOLVE, abnd + SOLVE]
    nJ = {(s, t): joules(z, mine["codes"], mine["nJ"], s, j) for s in shown for j, (_, t) in enumerate(A)}
    cheapest = [min(shown, key=lambda s: sum(nJ[s, t])) for _, t in A]

    def price(t, against):
        """nJ of a flagged product from which AN per digit in front of four references pays."""
        f = [sh.o["A", t, x][2] / sh.n["A"] for x in (against, dig + SOLVE)]
        return (sum(nJ[dig + SOLVE, t][:2]) - sum(nJ[against, t][:2])) / (f[0] - f[1])
    late = ("63", "100", "160")
    near = [sum(nJ[dig + SOLVE, t]) / sum(nJ[THREE, t]) for t in late[1:]]
    second = {(p, s): sh.total(p, s) for p in PARTS for s in (AGAIN, COPY)}
    runs = mine["second"]
    times = {0: "never", 1: "once", 2: "twice"}.get(sum(v[5] == 2 for v in runs[COPY]), "more than twice")
    return [
        (f"Run `{mine['run']}` ({clock[0]} to {clock[-1]} JST)", True, ""),
        (f"Energies from E10.1 `{Path(E10_1_RUN).name}` and E26.1 `{Path(E26_1_RUN).name}`. G1 to G5 PASS.",
         all(mine["gates"].values()), ""),
        (f"(`outcomes.csv`; {big(sh.n['A'])} products at each time)", True, ""),
        (f"four references deliver no wrong product, in part A ({big(sh.total('A', 'no check'))} of the {big(nA)} products "
         f"are wrong without a check) nor in part B ({big(sh.total('B', 'no check'))} of {big(nB)}); neither do three "
         f"references here (E29 found {e29} wrong repairs of three references",
         not any(sh.total(p, s) for p in PARTS for s in (THREE, FOUR)), ""),
        ("every code alone delivers wrong products", all(sh.total(p, c) for p in PARTS for c in CODES), ""),
        (f"A = {codes[an0].A} gives {len(codes[an0].table)} of its {codes[an0].A - 1} residues other than 0 to the table",
         True, ""),
        ("The best A of the same cost lowers the share delivered wrong at 63 t0 from "
         f"{sh.wrong('A', '63', an0)} to {sh.wrong('A', '63', an)} (AN per output), from {sh.wrong('A', '63', abn0)} to "
         f"{sh.wrong('A', '63', abn)} (ABN per output) and from {sh.wrong('A', '63', dig0)} to {sh.wrong('A', '63', dig)} "
         "(AN per digit)", True, ""),
        (f"Two codes leave no pair of wrong decisions wrong: A = {codes[pairs].A}, whose table also names the pairs of a "
         f"slice, at {codes[pairs].slices} slices instead of {plain7}, and A = {codes[abnd].A} with B = {codes[abnd].B} "
         f"decoded after every digit, at {codes[abnd].slices}", no_pair == {("A", pairs), ("A", abnd)}, f"{no_pair}"),
        (f"The outputs these two leave wrong, {big(kinds[0].sum())} and {big(kinds[1].sum())}, all hold three events or more",
         not kinds[0][:3].any() and not kinds[1][:3].any(), ""),
        (f"The second is the strongest code here: no wrong product up to 100 t0 and {sh.o['A', '160', abnd][3]} of "
         f"{big(sh.n['A'])} at 160 t0; in part B the best code of its kind, A = {b[abnd].A} with B = {b[abnd].B}, delivers "
         f"{big(sh.total('B', abnd))} wrong", sh.total("A", abnd) == sh.o["A", "160", abnd][3]
         == min(sh.total("A", c) for c in CODES) and min(CODES, key=lambda c: sh.total("B", c)) == abnd, ""),
        (f"The residue slices mod 15 let {sh.total('A', mod15)} wrong products of part A through and repair none",
         sh.total("A", mod15, 1) == 0, ""),
        (f"AN delivers more right products than four references in part A from 40 t0 on ({sh.right('A', '63', dig)} against "
         f"{sh.right('A', '63', FOUR)} at 63 t0) and in {len(sh.more(dig, 1))} of the {len(sh.few)} cases and times of "
         f"part B (fewer in {len(sh.more(dig, -1))})", at(dig, 1) == ["40", "63", "100", "160"], ""),
        (f"ABN with the best A delivers more only at {listed(at(abn, 1))} t0 of part A and in none of the {len(sh.few)} cases "
         f"of part B (fewer in {len(sh.more(abn, -1))})", not sh.more(abn, 1), ""),
        ("behind every scheme that looks at one output alone the four references deliver no wrong product (G4)",
         mine["gates"]["G4"], ""),
        ("With one or two flagged outputs solved for (G5)", mine["gates"]["G5"], ""),
        ("No scheme with four references behind it delivers a wrong product in either part",
         not any(sh.total(p, f + s) for p in PARTS for f in FLAGGING for s in (THEN, SOLVE)), ""),
        (f"At 160 t0, where the plain array makes {ev[4, 0] / sh.n['A']:.2f} wrong decisions per product and none of its "
         f"products is right, AN per digit with the references delivers {sh.right('A', '160', dig + SOLVE)} right and ABN per "
         f"digit {sh.right('A', '160', abnd + SOLVE)}, at {100 * (codes[dig].slices / plain7 - 1):.1f} % and "
         f"{100 * (codes[abnd].slices / plain7 - 1):.1f} % more conversions", sh.good("A", "160", "no check") == 0, ""),
        (f"gains little or loses: {sh.right('A', '63', mod3 + SOLVE)} (mod 3), {sh.right('A', '63', mod15 + SOLVE)} (mod 15) "
         f"and {sh.right('A', '63', det + SOLVE)} (A = {codes[det].A}) at 63 t0 against {sh.right('A', '63', FOUR)} for the "
         "four references alone", True, ""),
        (f"({big(sh.n['B_hermes1_0'])} sub-transforms for each device, calibration and time)", True, ""),
        (f"for the {len(few)} cases in which four references deliver at least 1 in 1000 right; the other "
         f"{len(sh.few) - len(few)} are in `outcomes.csv`", True, ""),
        (f"Part B needs {b[dig].slices - plain13} more slices for AN per digit "
         f"({100 * (b[dig].slices / plain13 - 1):.1f} % more conversions) and {b[abnd].slices - plain13} for ABN per digit "
         f"({100 * (b[abnd].slices / plain13 - 1):.1f} %)", True, ""),
        ("the arrays of the codes make more wrong decisions than the plain one, "
         f"{three_figures(min(ratio[0]))} to {three_figures(max(ratio[0]))} times at 25 t0 and {three_figures(min(ratio[1]))} "
         f"to {three_figures(max(ratio[1]))} times at 40 t0 for {min(xs):.2f} to {max(xs):.2f} times the conversions",
         min(ratio[0] + ratio[1]) > 1, ""),
        (f"At 25 t0 output 0 has {zero_share(abn0):.4f} of all wrong decisions of the array with {constants(codes[abn0])} and "
         f"{zero_share(abnd):.4f} with {constants(codes[abnd])}, but none in the plain array and with "
         f"{constants(codes[abnd0])}", first[0, 0] == 0 and zero_share(abnd0) == 0, ""),
        ("it doubles the conversions, flags more products than are wrong (either run may be the wrong one) and repairs none",
         all(sh.total(p, s, 2) > sh.total(p, "no check") and not sh.total(p, s, 1) for p in PARTS for s in (AGAIN, COPY)), ""),
        (f"With the inputs times {FACTOR} no wrong product passes in part A and {second['B', AGAIN]} in part B, each with one "
         f"wrong output in which three or more wrong decisions of the second run add up to {FACTOR} times the error of the "
         f"first; with a second copy of the array {second['A', COPY]} and {second['B', COPY]} pass, the same error in both, "
         f"in one output each and {times} in two", second["A", AGAIN] == 0 and all(v[5] == 1 for v in runs[AGAIN])
         and all(v[5] <= 2 for v in runs[COPY]) and all(v[6] >= 3 for v in runs[AGAIN])
         and [len(runs[s]) for s in (AGAIN, COPY)] == [second["A", s] + second["B", s] for s in (AGAIN, COPY)],
         f"wrong outputs of these products: {sorted({v[5] for v in runs[AGAIN]})} and {sorted({v[5] for v in runs[COPY]})}; "
         f"events of the second run in them, inputs times {FACTOR}: {[v[6] for v in runs[AGAIN]]}"),
        (f"{sh.total('A', 'all-one checksum')} and {sh.total('B', 'all-one checksum')} wrong products pass; two references "
         "let none pass", not any(sh.total(p, TWO) for p in PARTS), ""),
        ("the references alone are the cheapest up to 63 t0", all(c in (THREE, FOUR) for c in cheapest[:3]), f"{cheapest}"),
        ("at 100 and 160 t0 three references and AN per digit with four lie within 3 % of each other, and both below four "
         "references alone", max(near) < 1.03 and all(max(sum(nJ[s, t]) for s in (THREE, dig + SOLVE)) < sum(nJ[FOUR, t])
                                                       for t in late[1:]), f"ratios {near}"),
        (f"where a flagged product costs more than {price('63', FOUR):.0f} nJ at 63 t0, {price('100', FOUR):.0f} nJ at 100 t0 "
         f"and {price('160', FOUR):.0f} nJ at 160 t0", True, ""),
        (f"({listed([f'{price(t, THREE):.0f}' for t in late])} nJ against three)", None,
         "these prices are against four references alone; the Record does not give those against three"),
    ]


FIGURES = r"(?:\d{1,3}(?: \d{3})+|\d+(?:\.\d+)?(?:e[-+]?\d+)?)"
NUMBER = re.compile(r"(?<![\w.])" + FIGURES)


def with_any_numbers(claim):
    """The sentence with every number left open: finds what the Record says in its place."""
    return re.compile(FIGURES.join(re.escape(p) for p in NUMBER.split(claim)))


def section_record(rep, text, mine, sh, z, log):
    if "## Record" not in text:
        rep.say("  the protocol has no Record yet")
        return
    record = text.split("## Record", 1)[1]
    lines, rest = [ln.strip() for ln in record.splitlines()], record
    tables = record_tables(mine, sh, z)
    for what, want in tables.items():
        missing = [ln for ln in want if ln not in lines]
        at = [next((x for x in lines if x.split(" | ")[:2] == m.split(" | ")[:2]), "no such line") for m in missing]
        rep.item(f"Record, table of {what}: every line as my values give it", len(want), len(missing),
                 [f"mine {m} / the Record {a}" for m, a in zip(missing[:3], at)])
        for ln in want + [x for x in at if x.startswith("|")]:
            rest = rest.replace(ln, " ")
    rep.equal("Record: its tables have these lines and five headers, no other",
              [sum(map(len, tables.values())) + 5], [sum(ln.startswith("| ") for ln in lines)])
    flat, rest = squeeze(record), squeeze(re.sub(r"(?m)^\s*\|.*t0.*\|\s*$|^\s*\|.*per digit, best A, four.*$", " ", rest))
    pool = {float(v) for p in PARTS.values() for v in p.values()} | {float(v) for v in TAUS} | {3.0, 15.0, 1000.0, 0.0, 1.0}
    for claim, holds, note, *supported in record_claims(mine, sh, z, log):
        if supported and supported[0] in flat and not (claim in flat and holds):
            claim, holds = supported[0], True                      # the sentence that my values support
        near = with_any_numbers(claim).search(flat)
        if holds is None and not near:                             # a sentence that the Record may leave out
            rep.say(f"  NOTE: {note}: {claim}")
            continue
        said = near.group(0) if near else "no such sentence"
        good = claim in flat and (holds is None or holds)
        why = [] if good else ([f"the Record: {said}", f"mine: {claim}"] if claim not in flat
                               else ["my values do not support it"])
        why += [note] if note and why else []
        why += [f"supported: {supported[0]}"] if supported and why else []
        rep.item("Record: " + (claim if len(claim) < 84 else claim[:81] + "..."), 1, 0 if good else 1, why or None)
        rest = rest.replace(claim if claim in flat else said, " ")
    rest = re.sub(r"`[^`]*`", " ", rest)
    left = [t.group(0) for t in NUMBER.finditer(rest)]
    untraced = [t for t in left if float(t.replace(" ", "")) not in pool]
    rep.item("Record: every number outside these lines and sentences is one of the plan", max(1, len(left)),
             len(untraced), f"untraced: {untraced}" if untraced else f"{len(left)} numbers: {left}")


# ---------------------------------------------------------------- one pass over a run
TABLES = ["constants", "pairs_in_one_output", "cost", "outcomes", "events_per_product", "share_of_output_0",
          "outputs_left_wrong", "energy_with_recomputation", "pooled"]


def compare(rep, run, log_path, protocol, mine):
    """Sections A to I on the files given (the run, or a copy with a planted error)."""
    cfg = json.loads((run / "config.json").read_text())
    log, text = log_path.read_text(), protocol.read_text()
    with np.load(run / "records" / "instances.npz") as f:
        z = {k: f[k] for k in f.files}
    plan = text.split("## Record", 1)[0]
    rep.section("A. the run and its files")
    want = {"N": 256, "Q": Q, "A_CELL_BITS": 2, "A_INSTANCES": 64, "A_BATCH": 1024, "A_TAUS": TAUS, "A_SEED": 30000,
            "COPY": 5000, "INPUT_SEED": 301, "B_SEED": 3000, "B_ROWS": 16, "B_CELL_BITS": 1, "B_INSTANCES": 64,
            "B_BATCH": 2048, "B_DEVICES": DEVICES, "B_CALIBRATIONS": CALIBRATIONS}
    rep.equal("config.json against the plan of the protocol", [json.dumps(v) for v in want.values()],
              [json.dumps(cfg["config"].get(k)) for k in want])
    files = [f for f in cfg["files"] if f not in NOT_OPENED]
    rep.equal("SHA-256 of the files of the run outside the experiment", [sha256(f) for f in files],
              [cfg["files"][f] for f in files])
    rep.equal("the runs whose energies are used", [Path(E10_1_RUN).name, Path(E26_1_RUN).name],
              [cfg["energies_of"].get("E10.1"), cfg["energies_of"].get("E26.1")])
    rep.holds("the log names the run and ends with 'done'",
              f"E30 run {mine['run']}" in log and log.rstrip().endswith("done"))
    shapes, sums, few = [], 0, 0
    for part, _, _, times, key in cases():
        n = (64, len(times))
        shapes += [z[f"{key}_{a}"].shape == n + b for a, b in zip(FIELDS, ((49, 4), (15,), (15,), (14, 4), (30, 4)))]
        sums += int((z[f"{key}_outcome"].sum(axis=3) != PARTS[part]["batch"]).sum())
        few += int((z[f"{key}_verdicts"].sum(axis=3) != PARTS[part]["batch"]).sum())
    rep.equal("shapes of the records", [True] * len(shapes), shapes)
    rep.item("records: the outcomes, and the verdicts, of a scheme sum to the products of an instance and time",
             sum(z[f"{c[4]}_{f}"][..., 0].size for c in cases() for f in ("outcome", "verdicts")), sums + few)

    rep.section("B. the codes")
    table_items(rep, "constants.csv", constants_table(mine["found"]), run / "constants.csv")
    for part in PARTS:
        for f, r in mine["found"][part].items():
            if len(r["ties"]) > 1:
                rep.say(f"      part {part}, {f}: {len(r['ties'])} constants (A, B) leave the same smallest shares wrong, "
                        f"{r['ties'][:6]}; the smallest A B decides")
    table_items(rep, "pairs_in_one_output.csv", mine["pairs"], run / "pairs_in_one_output.csv")
    rep.item("G2: every pattern of every table repaired, every single wrong decision flagged by a code without one",
             *mine["g2"])

    plain_kinds = "those of the plain slices" in plan              # the kinds of the residue slices
    for letter, part in (("C", "A"), ("D", "B")):
        keys = [key for key in mine["rebuilt"] if key[0].startswith(part)]
        ks = sorted({k for _, k in keys})
        rep.section(f"{letter}. part {part}: {len(keys)} instances rebuilt at every time (numbers "
                    + (", ".join(map(str, ks)) if len(ks) < 12 else f"{ks[0]} to {ks[-1]}")
                    + ("" if part == "A" else " of every device and calibration") + ")")

        def both(field, i, *pick):
            a = np.array([mine["rebuilt"][k][i] for k in keys])[(slice(None), slice(None), *pick)]
            b = np.array([z[f"{k[0]}_{field}"][k[1]] for k in keys])[(slice(None), slice(None), *pick)]
            return a.ravel().tolist(), b.ravel().tolist()
        n = len(CHECKS)
        for what, pick in ((f"outcomes of the {n} checks and second computations", list(range(n))),
                           ("outcomes of the 2 residue slices", [n, n + 1]),
                           ("outcomes of the 12 codes", list(range(n + 2, n + 14))),
                           ("outcomes of the 14 behind four references", list(range(n + 14, 49, 2))),
                           ("outcomes of the 14 behind four references that solve flagged outputs",
                            list(range(n + 15, 49, 2)))):
            rep.equal(f"part {part}: {what}", *both("outcome", 0, pick))
        rep.equal(f"part {part}: events of the 15 arrays", *both("events", 1))
        rep.equal(f"part {part}: events of output 0", *both("events_of_output_0", 2))
        rep.equal(f"part {part}: verdicts of the 30 schemes with references by kind", *both("verdicts", 5))
        rep.equal(f"part {part}: outputs left wrong without a flag by their events, the 12 codes",
                  *both("left_wrong", 3, list(range(2, 14))))
        rep.equal(f"part {part}: the same, the 2 residue slices, "
                  + ("events of the plain slices" if plain_kinds else "events of all slices"),
                  *both("left_wrong", 4 if plain_kinds else 3, [0, 1]))

        want = [(s, *v[3:5]) for s, rows in mine["second"].items() for v in rows if (v[0], v[1]) in keys]
        rep.equal(f"part {part}: wrong products that a second computation lets pass, their events by two routes",
                  [len(want)] + sorted(want), [sum(map(len, mine["parts"][part].passed.values()))]
                  + sorted((s, *v) for s, rows in mine["parts"][part].passed.items() for v in rows))

    rep.section("E. the tables from the records")
    tables = count_tables(z)
    for name, rows in tables.items():
        table_items(rep, f"{name}.csv", rows, run / f"{name}.csv")

    rep.section("F. the cost")
    table_items(rep, "cost.csv", mine["cost"], run / "cost.csv")
    table_items(rep, "energy_with_recomputation.csv",
                recomputation_table(z, tables["outcomes"], mine["codes"], mine["nJ"]), run / "energy_with_recomputation.csv")

    rep.section("G. the gates and the log")
    gates = gates_of(tables["pooled"], mine["g2"])
    for g, v in gates.items():
        stated = [(k, x) for k, x in cfg["gates"].items() if k.startswith(g + "_")]
        in_log = re.search(rf"\] {g}_\w+: (\w+)", log)
        rep.holds(f"{g}: mine, config.json and the log agree", len(stated) == 1 and stated[0][1] is v and
                  in_log is not None and in_log.group(1) == ("PASS" if v else "FAIL"),
                  f"mine {v}, config.json {stated[0][1] if stated else 'missing'}, "
                  f"log {in_log.group(1) if in_log else 'missing'}")
    body = {squeeze(re.sub(r"^\[[^\]]+\]", "", ln)).strip() for ln in log.splitlines()}
    n, miss = 0, []
    for t in TABLES:
        for r in read_csv(run / f"{t}.csv"):
            n, ln = n + 1, squeeze(" ".join(r.values())).strip()
            if ln not in body:
                miss.append(f"{t}: {ln[:90]}")
    rep.item("the tables of the log against the csv files, line by line", n, len(miss), miss[:3] or None)

    rep.section("H. the plan sections of the protocol")
    section_plan(rep, squeeze(plan), mine)
    rep.section("I. the Record (R4)")
    section_record(rep, text, {**mine, "gates": gates}, Shares(z), z, log)


def gates_of(pooled, g2):
    def wrong(part, s):
        return sum(r["wrong"] for r in pooled if r["part"] == part and r["scheme"] == s)
    return {"G1": all(wrong(p, FOUR) == 0 for p in PARTS), "G2": g2[1] == 0,
            "G3": all(wrong("A", c) > 0 for c in CODES),
            "G4": all(wrong(p, f + THEN) == 0 for p in PARTS for f in FLAGGING),
            "G5": all(wrong(p, f + SOLVE) == 0 for p in PARTS for f in FLAGGING)}


def section_plan(rep, plan, mine):
    """Numbers of the definitions against mine."""
    def big(n):
        return f"{n:,}".replace(",", " ")
    ml_dsa = [r for r in read_csv(f"{E10_1_RUN}/array.csv") if r["case"] == "ML-DSA, residue" and r["law"] == "uniform"]
    base = [r for r in read_csv(f"{E10_1_RUN}/array.csv") if r["case"] == "7681, residue"]
    n = {(m, p): slices_for(m - 1, PARTS[p]["cell_bits"]) for m in (3, 15) for p in PARTS}
    words = {1: "one", 2: "two", 4: "four"}
    for s in (f"({big(64 * 5 * 1024)} products)", f"({big(3 * 2 * 64 * 5 * 2048)} products)",
              f"({slices_for(Q - 1, 2)} slices in part A, {slices_for(Q - 1, 1)} in part B)",
              f"m = 3 ({words[n[3, 'A']]} slice in part A, {words[n[3, 'B']]} in part B) and m = 15 "
              f"({words[n[15, 'A']]} and {words[n[15, 'B']]})",
              f"exact products of {(256 * (Q - 1) ** 2).bit_length()} bits",
              f"(one copy, uniform residues, {mine['nJ']['array']:.2f} nJ)",
              f"{base[0]['pJ_per_conversion']} pJ per conversion with {base[0]['slices']} slices, "
              f"{ml_dsa[0]['pJ_per_conversion']} pJ with the {ml_dsa[0]['slices']} of ML-DSA",
              f"{256 / Q ** 2:.2e} with uniform syndromes".replace("e-0", "e-")):
        rep.holds(f"plan: {s}", s in plan)
    A = {pow(2, e, Q) for e in range(2 * DIGITS - 1)}
    A |= {Q - v for v in A}
    sums = A | {(u + v) % Q for u in A for v in A}
    first = next(f for f in range(2, Q) if not any(f * v % Q in sums for v in A))
    rep.holds(f"plan: {first} is the smallest factor for which no value of A times it lies in A or is a sum of two values "
              "of A", first == FACTOR and f"{first} is the smallest factor for which no value of A times it lies in A or is "
              "a sum of two values of A" in plan)
    new = ("Any four columns of the four references are independent, so with one or two flagged outputs up to four wrong "
           "ones, the flagged included, are never accepted wrongly")
    tried, bad, example = flagged_and_wrong(mine["parts"])
    rep.holds("plan: which wrong outputs the four references behind a code never accept wrongly",
              new in plan and bad == 0 and example is not None,
              [f"{tried} products with one or two flagged outputs and up to four flagged or wrong ones: {bad} accepted "
               "wrongly", f"without a flagged output accepted wrongly: errors (output, value) {example}"]
              + ([] if new in plan else [f"supported: {new}"]))
    kinds = {c: [f"{mine['nJ'][c, k, 'zero delay']:.2f}" for k in KINDS_OF_VERDICT] for c in ("checker3", "checker4")}
    a, b = kinds["checker3"], kinds["checker4"]
    for s in (f"three references: accepted {a[0]}, one repair {a[1]}, rejected {a[3]} nJ; four: accepted {b[0]}, one repair "
              f"{b[1]}, two {b[2]}, rejected {b[3]} nJ",
              f"the digital transform for every flagged product ({mine['nJ']['ntt', '', 'zero delay']:.2f} nJ)",
              f"about 1 in q^2 = {Q ** 2:.1e} with two flagged outputs".replace("e+0", "e")):
        rep.holds(f"plan: {s}", s in plan)


def flagged_and_wrong(parts):
    """Products with flagged outputs solved, at most four outputs flagged or wrong, and an example of three
    wrong outputs without a flag that rule 5 takes for two errors with values of A."""
    rng, tried, bad = np.random.default_rng(30), 0, 0
    for P in parts.values():
        x = np.zeros((P.rows, 500), dtype=np.int64)
        for f in (1, 2):
            for w in range(5 - f):
                e, flags = np.zeros_like(x), np.zeros(x.shape, dtype=bool)
                for b in range(x.shape[1]):
                    at = rng.choice(P.rows, f + w, replace=False)
                    e[at, b], flags[at[:f], b] = rng.integers(0, Q, f + w), True
                flagged, _, wrong, _ = P.refs.check(e, x, np.zeros_like(e), 4, flags, True)
                tried, bad = tried + x.shape[1], bad + int((~flagged & wrong).sum())
    P = parts["A"]
    while True:                                                    # five columns, one relation between them
        at = [int(v) for v in rng.choice(P.rows, 5, replace=False)]
        z = [int(P.refs.z[i]) for i in at]
        u = [pow(math.prod((z[m] - v) % Q for v in z if v != z[m]) % Q, -1, Q) for m in range(5)]
        for v in P.refs.alphabet:
            t = v * pow(u[0], -1, Q) % Q
            if t * u[1] % Q in P.refs.inverse:
                e = np.zeros((P.rows, 1), dtype=np.int64)
                e[at[2:], 0] = [t * u[m] % Q for m in (2, 3, 4)]
                flagged, _, wrong, _ = P.refs.check(e, np.zeros_like(e), np.zeros_like(e), 4)
                return tried, bad, [(i, int(e[i, 0])) for i in at[2:]] if not flagged[0] and wrong[0] else None


# ---------------------------------------------------------------- planted errors
def edit_csv(path, row, column, change):
    rows = read_csv(path)
    r = next(x for x in rows if all(x[k] == v for k, v in row.items()))
    r[column] = change(r[column])
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def swap(path, old, new):
    s = path.read_text()
    assert old in s, f"nothing to change: {old}"
    path.write_text(s.replace(old, new, 1))


def edit_log(path, gate):
    line = re.search(rf"{gate}_\w+: PASS", path.read_text()).group(0)
    swap(path, line, line.replace("PASS", "FAIL"))


def edit_records(path, change):
    with np.load(path) as f:
        z = {k: f[k] for k in f.files}
    change(z)
    np.savez_compressed(path, **z)


def last_figure(v):
    """A number of a table with its last figure changed by one."""
    m = re.match(r"(.*\d)(e[-+]\d+)?$", v)
    s = m.group(1)
    return s[:-1] + ("8" if s[-1] == "9" else str(int(s[-1]) + 1)) + (m.group(2) or "")


def selftest(rep, run, log_path, protocol, mine, base):
    """Plant one error at a time in a copy; `where` holds the sections of which an item must turn to FAIL."""
    ka = next(k for p, k in mine["rebuilt"] if p == "A")
    kb = next(k for p, k in mine["rebuilt"] if p != "A")
    an, best = "AN per output, smallest A", "AN per output, best A"
    records = "run/records/instances.npz"

    def moved(key, j, scheme, step):
        """A shift between outcomes of one rebuilt instance, undone in another instance: the sums stay."""
        def change(z):
            o = z[f"{key}_outcome"][:, j, SCHEMES.index(scheme)]
            k = ka if key == "A" else kb
            o[k] += step
            o[(k + 1) % INSTANCES] -= step
        return lambda d: edit_records(d / records, change)

    def one_kind(z):
        w = z["A_left_wrong"][ka, 3, FLAGGING.index(an)]
        w += [0, -1, 1, 0]

    def verdict(z):
        z["A_verdicts"][ka, 2, WITH_REFERENCES.index("AN per digit, best A" + SOLVE)] += [-1, 0, 1, 0]

    def first(z):
        z["B_hermes2_0_events_of_output_0"][kb, 2, ARRAYS.index(best)] += 1
    plant = [
        ("records: a wrong product of the AN code as repaired, the sums unchanged", "C", moved("A", 3, an, [0, 1, 0, -1])),
        ("records: a repair of the four references as flagged, the sums unchanged", "D",
         moved("B_hermes2_0", 1, FOUR, [0, -1, 1, 0])),
        ("records: a product of the residue slices mod 3 with solved outputs as flagged, the sums unchanged", "C",
         moved("A", 2, "residue slices mod 3" + SOLVE, [0, -1, 1, 0])),
        (f"records: a product of the second run on inputs times {FACTOR} as wrong, the sums unchanged", "D",
         moved("B_pcmlike_0", 1, AGAIN, [0, 0, -1, 1])),
        ("records: a pair of one slice and sign left wrong as another pair", "C",
         lambda d: edit_records(d / records, one_kind)),
        ("records: an accepted product counted as two repairs", "C", lambda d: edit_records(d / records, verdict)),
        ("records: one event more in output 0", "D", lambda d: edit_records(d / records, first)),
        ("constants.csv: the best A of the ABN code with B = 3 for the one with B = 5", "B",
         lambda d: edit_csv(d / "run/constants.csv", {"cell_bits": "2", "family": "ABN per digit"}, "best_B", lambda v: 3)),
        ("pairs_in_one_output.csv: one pair more left wrong", "B",
         lambda d: edit_csv(d / "run/pairs_in_one_output.csv", {"part": "A", "code": best, "pair": "other"},
                            "left_wrong", lambda v: int(v) + 1)),
        ("outcomes.csv: last figure of a bootstrap limit", "E",
         lambda d: edit_csv(d / "run/outcomes.csv", {"part": "A", "time": "160", "scheme": best}, "wrong_lo", last_figure)),
        ("pooled.csv: last figure of an exact limit", "E",
         lambda d: edit_csv(d / "run/pooled.csv", {"part": "A", "scheme": an}, "wrong_exact_hi", last_figure)),
        ("events_per_product.csv: last figure of one entry", "E",
         lambda d: edit_csv(d / "run/events_per_product.csv", {"part": "A", "time": "100"}, "plain", last_figure)),
        ("share_of_output_0.csv: last figure of one entry", "E",
         lambda d: edit_csv(d / "run/share_of_output_0.csv", {"part": "A", "time": "100"}, best, last_figure)),
        ("energy_with_recomputation.csv: every verdict as one without an error", "F",
         lambda d: edit_csv(d / "run/energy_with_recomputation.csv", {"time": "100", "scheme": FOUR},
                            "verdict_and_buffer_nJ", lambda v: "11.83")),
        ("cost.csv: the verdict of four references without the buffer", "F",
         lambda d: edit_csv(d / "run/cost.csv", {"part": "A", "scheme": best + THEN}, "check_nJ", lambda v: "5.14")),
        ("energy_with_recomputation.csv: last figure of a total", "F",
         lambda d: edit_csv(d / "run/energy_with_recomputation.csv", {"time": "63", "scheme": best}, "total_nJ",
                            last_figure)),
        ("log: G5 as FAIL", "G", lambda d: edit_log(d / "log", "G5")),
        ("log: G4 as FAIL", "G", lambda d: swap(d / "log", "G4_none_after_four_references: PASS",
                                                "G4_none_after_four_references: FAIL")),
    ]
    for text, old, new in (("a constant of its table", "175 x 3 (33)", "131 x 3 (33)"),
                           ("a share of the table of part A", "0.9124 / 2.184e-2", "0.9124 / 2.148e-2"),
                           ("a share of the two together", "0.9455 / 0", "0.9545 / 0"),
                           ("a share of the table of part B", "0.5924 / 0.196", "0.5924 / 0.169"),
                           ("an energy of its table", "| 401.5 |", "| 405.1 |"),
                           ("the outputs left wrong in a sentence", "22 165", "22 156"),
                           ("the wrong products of the best code of part B", "23 445", "23 454"),
                           ("the share of output 0", "0.5825", "0.5852"),
                           ("the price of a flagged product", "176 nJ", "167 nJ")):
        if old in protocol.read_text():
            plant.append((f"Record: {text}", "I", lambda d, old=old, new=new: swap(d / "protocol", old, new)))
    with tempfile.TemporaryDirectory() as tmp:
        for n, (text, where, act) in enumerate(plant):
            d = Path(tmp) / str(n)
            d.mkdir()
            shutil.copytree(run, d / "run", ignore=shutil.ignore_patterns("partial"))
            shutil.copy(log_path, d / "log")
            shutil.copy(protocol, d / "protocol")
            act(d)
            r = Report(quiet=True)
            compare(r, d / "run", d / "log", d / "protocol", mine)
            new = [f for f, n in r.failed.items() if base.get(f) != n]     # another item, or more differences
            hit = sorted({f[0] for f in new})
            rep.holds(f"planted: {text}", any(h in where for h in hit),
                      f"{len(new)} items fail that did not, or with other differences, in section "
                      f"{', '.join(hit) or 'none'}")
            shutil.rmtree(d)
    # errors in my own decoders, against the records
    with np.load(run / "records" / "instances.npz") as f:
        rec = f["A_outcome"][ka, 2]
    P, j3, first3 = mine["parts"]["A"], len(CHECKS), MODULI["residue slices mod 3"]

    def differs(text, *schemes):
        got = instance_a(P, ka, 2)[0]
        i = [SCHEMES.index(s) for s in schemes]
        rep.holds(f"planted: {text}", all((got[k] != rec[k]).any() for k in i),
                  "; ".join(f"mine {got[k].tolist()} / the records {rec[k].tolist()}" for k in i))
    k = P.codes[best]
    keep = k.value.copy()
    v = k.table[len(k.table) // 2]
    k.value[v % k.A] += k.A                                        # one entry of the table, same residue
    differs("one entry of the table of the AN code (best A) off by A", best)
    k.value = keep
    keep = P.refs.weights.copy()
    P.refs.weights[3, 100] = (P.refs.weights[3, 100] + 1) % Q
    differs("one weight of the fourth reference off by one", FOUR)
    P.refs.weights = keep
    keep = P.refs.z
    P.refs.z = np.roll(keep, 1)
    differs("the places of flagged outputs off by one where two are solved", best + SOLVE)
    P.refs.z = keep
    name = SCHEMES[j3]
    keep = P.residue[name]
    P.residue[name] = [np.roll(w, 1, axis=1) for w in keep]
    differs(f"the residue slices mod {first3} with their columns off by one", name)
    P.residue[name] = keep


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Independent check of E30 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E30/<run>")
    ap.add_argument("--instances-a", type=int, default=4, help="instances of part A that I rebuild (of 64)")
    ap.add_argument("--instances-b", type=int, default=4, help="instances per device and calibration of part B")
    ap.add_argument("--selftest", action="store_true", help="plant errors in copies and show that they are found")
    ap.add_argument("--protocol", default=PROTOCOL, help="protocol to read, relative to the repository")
    ap.add_argument("--out", default=None, help="output file (default <run>/independent_check.txt)")
    a = ap.parse_args()
    run = Path(a.run).resolve()
    os.chdir(ROOT)
    run = Path(os.path.relpath(run))
    log_path = Path(f"logs/E30/E30_{run.name}.log")
    rep = Report()
    rep.say(f"E30 independent check of {run.name}")
    rep.say(f"(rebuilt: {a.instances_a} of the 64 instances of part A and {a.instances_b} of 64 for every device and "
            f"calibration of part B, at every time and under every scheme)")
    found = {p: {f: search(f, PARTS[p]["cell_bits"]) for f in FAMILIES} for p in PARTS}
    parts, rebuilt = rebuild(found, spread(a.instances_a), spread(a.instances_b),
                             lambda s: print(f"  ({s})", file=sys.stderr, flush=True))
    mine = {"run": run.name, "found": found, "parts": parts, "rebuilt": rebuilt, "nJ": energies(),
            "codes": {p: parts[p].codes for p in PARTS}}
    with np.load(run / "records" / "instances.npz") as f:
        mine["second"] = second_runs(mine, {k: f[k] for k in f.files})
    mine["pairs"], mine["g2"] = pairs_table(mine["codes"])
    mine["cost"] = cost_table(mine["codes"], mine["nJ"])
    compare(rep, run, log_path, Path(a.protocol), mine)
    if a.selftest:
        base = dict(rep.failed)
        rep.section("J. planted errors, in copies")
        selftest(rep, run, log_path, Path(a.protocol), mine, base)
    line = "`independent_check.txt`): PASS on every item"
    if line in Path(a.protocol).read_text():
        rep.letter = "I"
        rep.holds("Record: the line on R3 and R4 says PASS on every item, as every other item of this check does",
                  not rep.failed, f"items that fail: {len(rep.failed)}" if rep.failed else None)
    rep.say(f"TOTAL  {rep.items - len(rep.failed)} PASS, {len(rep.failed)} FAIL")
    out = Path(a.out) if a.out else run / "independent_check.txt"
    out.write_text("\n".join(rep.lines) + "\n")
    return 1 if rep.failed else 0


if __name__ == "__main__":
    sys.exit(main())
