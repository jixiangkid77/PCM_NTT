#!/usr/bin/env python3
r"""Independent check of E31 (checks R3 and R4 of the protocol).

What generates the devices is imported: the drift exponents of `TraceModel.instance`
(src/pcm_ntt/traces.py) and `calibration` and `deviations` of experiments/E25/E25_measured_devices.py.
Everything else is written here and uses none of the code of the experiment: the matrices and their
slices, the errors on top, the network of resistors, the calibration of the lines, the converter, the
complete outputs, the references, their decoders, the outcomes, the failures of an input line, the
bootstrap, the exact limits and every count. I run it from the top of the repository:

    python3 -B experiments/E31/independent/e31_check.py --run results/E31/<run> --selftest

It writes <run>/independent_check.txt: one line per item, ending in PASS or FAIL, with the numbers
compared (mine / the table), and the line `TOTAL  <n> PASS, <m> FAIL`.

What it checks:
 A. the run: config.json against the numbers of the protocol, the SHA-256 of the files of the run, the
    log, the shapes and the sums of the records; for every instance the dead lines, the inputs that are
    not 0 on them and the stuck cells;
 B. a sample of instances of both arrays rebuilt in every case and compared with every entry of their
    records. The converter reads the whole current of a line, sum of levels plus offset plus noise, and
    its code is compared with the exact sum; the references take their syndromes from the complete
    outputs and the inputs; the two errors of four references come from square roots mod q. The network
    of resistors is solved by taking in one input line after the other. For a dead input line it also
    compares what is delivered with the transform of the input without that line;
 C. the network by other routes: single outputs by conjugate gradients from the side of the converter,
    Kirchhoff's law at every node of these solutions, and for the small array all its 512 nodes at once;
 D. input_lines.csv: the error vector of every failure of an input line, its syndromes and what the
    decoders take out, with the number of inputs from 1 to 7680 for which they do; then the same verdicts
    from the syndromes at given inputs, one at random for every failure, and all 7680 for the lines dead in
    one slice and for the failures that four references repair wrongly for some inputs only;
 E. errors.csv from the records;
 F. the gates, mine against config.json and the log; the tables of the log against the csv files;
 G. the protocol before its Record: what a rebuild needs is stated, and its numbers;
 H. the Record: its tables, its sentences with my values, and every other number traced; a sentence that
    my values do not support comes with one that they do. For what no table holds I run the array again
    (r = 8.75e-6; lines whose resistance comes after the calibration) and try pairs of failing lines;
 I. with --selftest: errors planted in copies and in my own model, each of which must be found.
"""
import argparse
import csv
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
from pcm_ntt.traces import TraceModel  # noqa: E402

PROTOCOL = "experiments/E31/E31_protocol.md"

Q, OMEGA, POINTS, DIGITS = 7681, 5685, 256, 13
NU_MEAN, TAU = 0.06, 160.0                             # drift model of E1
DAY = 2                                                # place of 1 day among the times of E25
SEED, INPUT_SEED, NOISE_SEED, DRIFT_SEED = 3100, 311, 312, 31000
ARRAYS = {"256 rows, 2-bit cells": dict(rows=256, bits=2, batch=1024, instances=128),
          "16 rows, 1-bit cells": dict(rows=16, bits=1, batch=4096, instances=256)}
BIG, SMALL = ARRAYS
STUCK, LINE, TEMPERATURE, OFFSET, NOISE = ("stuck cells", "line resistance", "temperature",
                                           "converter offset", "noise of every read")
SIZES = {STUCK: [1e-6, 1e-5, 1e-4, 1e-3, 1e-2], LINE: [1e-6, 1e-5, 1e-4, 1e-3],
         TEMPERATURE: [0.002, 0.005, 0.01, 0.02, 0.05, 0.1], OFFSET: [0.05, 0.1, 0.15, 0.2], NOISE: [0.05, 0.1, 0.15, 0.2]}
TOGETHER = {STUCK: 1e-5, LINE: 1e-6, TEMPERATURE: 0.002, OFFSET: 0.05, NOISE: 0.05}
IN, IN_SLICE, OUT = "dead input line", "dead input line of one slice", "dead output line"
ALONE = ", nothing else"
# name of the case: (sizes of the errors, dead line, an array without any other error)
CASES = {"none": ({}, None, False)}
CASES.update({f"{e} {s}": ({e: s}, None, False) for e in SIZES for s in SIZES[e]})
CASES.update({ln + alone: ({}, ln, bool(alone)) for ln in (IN, IN_SLICE, OUT) for alone in (ALONE, "")})
CASES["all together"] = (TOGETHER, None, False)
NAMES = list(CASES)
NEAR = f"{LINE} 8.75e-06"                              # not in the run: 0.35 ohm and cells of 40 kohm
CASES[NEAR] = ({LINE: 8.75e-6}, None, False)
OUTSIDE = [NAMES.index(IN), NAMES.index(IN + ALONE)]   # the cases outside the check
OUTCOMES = ["right", "repaired", "rejected", "silent", "wrong_repair", "false_alarm"]
FIELDS = {"events": (), "several": (), "outside": (), "wrong": (), "all_in_A": (), "weight": (),
          "silent": (4,), "three": (6,), "four": (6,), "past_sum": (2,), "largest": (), "at_least": (3,), "stuck": ()}
CLASSES = ["dead in one slice", "dead in several slices, not in all that hold its weights",
           "dead in all slices that hold its weights", "open behind a row, in every slice", "open behind a row, in one slice"]
WHOLE, PARTLY = [CLASSES[2], CLASSES[3]], CLASSES[:2]  # lost in every slice, dead in some of its slices
INVERSE = np.array([0] + [pow(v, Q - 2, Q) for v in range(1, Q)], np.int64)
ROOTS = np.full(Q, -1, np.int64)
ROOTS[np.arange(Q // 2 + 1) ** 2 % Q] = np.arange(Q // 2 + 1)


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
        self.say(f"  {text:<104s} {int(values):>8d} values, {int(differ):>6d} differ  {'PASS' if good else 'FAIL'}")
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


# ---------------------------------------------------------------- the errors of the array
def input_line_alone(g, r):
    """For every input line (last axis) with its driver at 1 and every output line held at 0: the diagonal
    of the inverse of its nodal matrix and the logarithms of the ratios that give the rest of it."""
    n, c = len(g), 1 / r
    own = 2 * c + g
    own[-1] -= c
    down, up = own.copy(), own.copy()
    for i in range(1, n):
        down[i] -= c * c / down[i - 1]
        up[n - 1 - i] -= c * c / up[n - i]
    return 1 / (down + up - own), np.vstack([np.zeros((1, n)), np.cumsum(np.log(c / down[:-1]), axis=0)])


def network(g, r):
    """The current that every input alone sends into the converter of every output, g relative to the
    highest level, every other input at 0. The array is taken in from the far end of the output lines, one
    input line after the other: what is behind a node of the output lines acts as currents of the inputs, M,
    and an admittance between the output lines, N; a segment of the lines turns N into (1 + r N)^-1 N."""
    n = len(g)
    diagonal, ratios = input_line_alone(g, r)
    N, M, one = np.zeros((n, n)), np.zeros((n, n)), np.eye(n)
    for k in range(n):
        q = ratios[:, k]
        upper = np.triu(np.exp(np.minimum(q[None, :] - q[:, None], 0.0)) * diagonal[:, k])
        inverse = upper + np.triu(upper, 1).T
        if k:
            behind = np.linalg.solve(one + r * N, np.hstack([N, M[:, :k]]))
            N, M[:, :k] = behind[:, :n], behind[:, n:]
        N = N + np.diag(g[:, k]) - g[:, k, None] * inverse * g[None, :, k]
        M[:, k] = g[:, k] * inverse[:, 0] / r
    return np.linalg.solve(one + r * N, M)


def with_lines(levels, digits, r, top):
    """Levels as the converters see them behind lines of resistance r, and the largest share of its own
    current that a cell with a target above 0 loses. A cell below level 0 carries no current; its level is
    added."""
    g = np.maximum(levels / top, 0.0)
    T, on = network(g, r), (g > 0) & (digits > 0)
    return top * T + np.minimum(levels, 0.0), float((1 - T[on] / g[on]).max(initial=0))


def first_order(levels, r, top):
    """The same to first order in r: cell (i, k) loses r g_ik (sum_l g_il (n - max(k, l)) + sum_l g_lk
    (1 + min(i, l))) of its current."""
    g, k = np.maximum(levels / top, 0.0), np.arange(len(levels))
    far, near = np.maximum(k[:, None], k[None, :]), np.minimum(k[:, None], k[None, :])
    return levels - top * r * g * (g @ (len(g) - far).astype(float) + (1.0 + near) @ g)


def calibrate(levels, digits, stuck):
    """Every line with the offset and the gain fitted to its own cells taken out, the stuck cells left out
    of the fit. A line of one level above 0 gets the gain alone, a line of zeros the offset alone."""
    w, out = digits.astype(float), np.empty_like(levels)
    for i, use in enumerate(~stuck):
        x, y = w[i, use], levels[i, use]
        dx = x - x.mean()
        if dx.any():
            gain = dx @ (y - y.mean()) / (dx @ dx)
            offset = y.mean() - gain * x.mean()
        elif x[0] > 0:
            offset, gain = 0.0, y.mean() / x[0]
        else:
            offset, gain = y.mean(), 1.0
        out[i] = (levels[i] - offset) / gain
    return out


# ---------------------------------------------------------------- the array and its check
class Array:
    def __init__(self, name):
        self.name, p = name, ARRAYS[name]
        self.rows, self.bits, self.batch, self.instances = p["rows"], p["bits"], p["batch"], p["instances"]
        n, self.top = self.rows, (1 << self.bits) - 1
        root = pow(OMEGA, POINTS // n, Q)
        powers = np.array([pow(root, e, Q) for e in range(n)], np.int64)
        i = np.arange(n)
        self.W = powers[np.outer(i, i) % n]
        self.K = -(-DIGITS // self.bits)
        self.digits = [(self.W // (1 << self.bits * s)) % (1 << self.bits) for s in range(self.K)]
        self.weights = powers[-np.outer(np.arange(4), i) % n]                       # references by outputs
        self.z = self.weights[1].copy()
        self.place = np.full(Q, -1, np.int64)
        self.place[self.z] = i
        self.in_A = np.zeros(Q, bool)
        for s in range(self.K):
            for d in range(DIGITS):
                self.in_A[[pow(2, self.bits * s + d, Q), -pow(2, self.bits * s + d, Q) % Q]] = True
        self.model = TraceModel(self.W, Q, self.bits, 1)
        self.population = E25.calibration("pcmlike", 1) if self.bits == 1 else None
        self.highest = (1 << (self.rows * self.top).bit_length()) - 1              # code of the converter
        # what a planted error replaces
        self.lines, self.calibrate, self.pair_values, self.range = with_lines, calibrate, self.in_A, (0, self.highest)

    # ---- draws
    def inputs(self, k):
        return np.random.default_rng([INPUT_SEED, self.rows, k]).integers(0, Q, (self.rows, self.batch))

    def dead(self, k):
        """Input line, output line, slice of the output line, slice of the input line."""
        g = np.random.default_rng([SEED, self.rows, k, 2])
        return [int(g.integers(m)) for m in (self.rows, self.rows, self.K, self.K)]

    def device(self, k):
        """Levels of the cells before the errors on top."""
        if self.bits == 2:
            nu = self.model.instance(DRIFT_SEED + k)
            return [w * TAU ** (NU_MEAN - v) for w, v in zip(self.digits, nu)]
        off = E25.deviations(self.model, "pcmlike", 1, self.population, np.random.default_rng([SEED, 16, k]),
                             "two-point, population", np.random.default_rng([SEED, 16, k, 7]))[DAY]
        return [w + d for w, d in zip(self.digits, off)]

    def draws(self, k):
        g, n = np.random.default_rng([SEED, self.rows, k, 1]), self.rows
        return [(g.random((n, n)), g.standard_normal((n, n)), g.standard_normal(n)) for _ in range(self.K)]

    def stuck(self, k):
        """Stuck cells of instance k in every case."""
        u = np.sort(np.concatenate([v[0].ravel() for v in self.draws(k)]))
        share = [CASES[c][0].get(STUCK, 0.0) for c in NAMES]
        return [int(np.searchsorted(u, p / 2, "left") + len(u) - np.searchsorted(u, 1 - p / 2, "right")) if p else 0
                for p in share]

    # ---- one instance
    def rebuild(self, k, cases=None):
        """The records of instance k for the cases named and, for a dead input line, the products delivered
        that are not the transform of the input without that line."""
        x, levels, draws, dead = self.inputs(k), self.device(k), self.draws(k), self.dead(k)
        bits = [((x >> d) & 1).astype(float) for d in range(DIGITS)]
        exact = [[np.rint(w.astype(float) @ b) for w in self.digits] for b in bits]
        true, out = self.W @ x % Q, {}
        for name in NAMES if cases is None else cases:
            size, line, alone = CASES[name]
            noise = np.random.default_rng([NOISE_SEED, self.rows, k, NAMES.index(name)]) if NOISE in size else None
            cells, tally = [], dict(events=0, several=0, outside=0, largest=0, stuck=0, loss=0.0)
            for s, (u, z, _) in enumerate(draws):
                if alone:
                    cells.append(self.digits[s].astype(float))
                    continue
                p, c = size.get(STUCK, 0.0), levels[s].copy()
                low, high = u < p / 2, u > 1 - p / 2
                c[low], c[high] = 0.0, self.top
                tally["stuck"] += int((low | high).sum())
                if LINE in size:
                    c, lost = self.lines(c, self.digits[s], size[LINE], self.top)
                    tally["loss"] = max(tally["loss"], lost)
                cells.append(self.calibrate(c, self.digits[s], low | high) * (1 + size.get(TEMPERATURE, 0.0) * z))
            j, i, s_out, s_in = dead
            cut = [] if line not in (IN, IN_SLICE) else list(range(self.K)) if line == IN else [s_in]
            for s in cut:
                cells[s][:, j] = 0.0
            if line == OUT:
                cells[s_out][i] = 0.0
            y = np.zeros((self.rows, self.batch), np.int64)
            for d, b in enumerate(bits):
                for s in range(self.K):
                    current = cells[s] @ b
                    if OFFSET in size:
                        current += size[OFFSET] * draws[s][2][:, None]
                    if NOISE in size:
                        current += size[NOISE] * noise.standard_normal(y.shape)
                    code, want = np.clip(np.rint(current), *self.range), exact[d][s]
                    if s in cut:
                        want = want - np.outer(self.digits[s][:, j], b[j])
                    level = (code - want)[code != want].astype(np.int64)
                    tally["events"] += level.size
                    tally["several"] += int(np.count_nonzero(np.abs(level) > 1))
                    tally["outside"] += int(np.count_nonzero(~self.in_A[level % Q * pow(2, self.bits * s + d, Q) % Q]))
                    tally["largest"] = max(tally["largest"], int(np.abs(level).max(initial=0)))
                    y += code.astype(np.int64) * (1 << self.bits * s + d)
            other = x.copy()
            other[j] = 0
            tally.update(self.check(y % Q, x, true, self.W @ other % Q if line == IN else None))
            out[name] = tally
        return out

    # ---- the check of the outputs
    def decode(self, s, allowed=None):
        """Accepted as clean, repaired, and the errors taken out: places and values, two of each. Four
        references take out two errors if both values are `allowed`, by default those in A."""
        allowed = self.pair_values if allowed is None else allowed
        S = [v.astype(np.int64) for v in s]
        clean = ~np.array(S).any(axis=0)
        t = S[1] * INVERSE[S[0]] % Q
        at = self.place[t]
        one = (S[0] != 0) & (at >= 0)
        for a, b in zip(S[1:], S[2:]):
            one &= a * t % Q == b
        where, value = np.stack([at, np.full(len(at), -1)]), np.stack([S[0], 0 * S[0]])
        found = one.copy()
        if len(S) == 4:
            # z_a and z_b are the roots of z^2 - sum z + product, from s_(r+2) = sum s_(r+1) - product s_r
            det = (S[0] * S[2] - S[1] ** 2) % Q
            total = (S[0] * S[3] - S[1] * S[2]) % Q * INVERSE[det] % Q
            product = (S[1] * S[3] - S[2] ** 2) % Q * INVERSE[det] % Q
            h = ROOTS[(total ** 2 - 4 * product) % Q]
            za, zb = (total + h) * INVERSE[2] % Q, (total - h) * INVERSE[2] % Q
            va = (S[1] - zb * S[0]) % Q * INVERSE[(za - zb) % Q] % Q
            vb = (S[0] - va) % Q
            two = (det != 0) & (h > 0) & (self.place[za] >= 0) & (self.place[zb] >= 0)
            two &= allowed[va] & allowed[vb] & ~one & ~clean
            where[:, two] = self.place[za[two]], self.place[zb[two]]
            value[:, two] = va[two], vb[two]
            found |= two
        return clean, found, where, value

    def check(self, y, x, true, of_the_wrong_input=None):
        e = (y - true) % Q
        wrong, columns = e.any(axis=0), np.arange(self.batch)
        s = (self.weights @ y - self.rows * x[:4]) % Q
        weight = np.count_nonzero(e, axis=0)
        out = dict(wrong=int(wrong.sum()), weight=int(weight.sum()), at_least=[int((weight >= m).sum()) for m in (3, 4, 5)],
                   all_in_A=int((wrong & (self.in_A[e] | (e == 0)).all(axis=0)).sum()),
                   silent=[int((wrong & (v == 0)).sum()) for v in s], past_sum=[], not_the_wrong_input=[])
        for key, references in (("three", 3), ("four", 4)):
            clean, found, where, value = self.decode(s[:references])
            fixed = y.copy()
            for p, v in zip(where, value):
                c = columns[found & (p >= 0)]
                fixed[p[c], c] = (fixed[p[c], c] - v[c]) % Q
            right = (fixed == true).all(axis=0)
            out[key] = [int(v.sum()) for v in (~wrong & clean, wrong & found & right, wrong & ~clean & ~found,
                                               wrong & clean, wrong & found & ~right, ~wrong & ~clean)]
            passed = (clean | found) & ~right
            out["past_sum"].append(int((passed & (fixed[0] == x.sum(axis=0) % Q)).sum()))
            if of_the_wrong_input is not None:
                out["not_the_wrong_input"].append(int((passed & (fixed != of_the_wrong_input).any(axis=0)).sum()))
        return out


def sample(z, a, array, count):
    """Instances that I rebuild: the first and the last, those that show the rare outcomes, others between."""
    inside = [c for c in range(len(NAMES)) if c not in OUTSIDE]
    repairs = np.nonzero(z[f"{a}_three"][:, inside, 4].sum(axis=1))[0]
    line = z[f"{a}_dead"][:, 0]
    over = z[f"{a}_several"][:, NAMES.index(f"{STUCK} 0.001")]
    chosen = [0, *repairs[:1], *np.nonzero(line < 3)[0][:1], array.instances - 1, int(over.argmax()),
              *np.nonzero(line == 3)[0][:1], 1, *repairs[1:2], *range(2, array.instances)]
    return list(dict.fromkeys(int(k) for k in chosen))[:count]


# ---------------------------------------------------------------- the network of resistors, by other routes
def along(I, axis, from_start):
    """Voltage that currents I into the nodes of the lines along `axis` give at these nodes, per r: the
    current of a segment is what enters behind it, seen from the end that is held at 0."""
    I = np.moveaxis(I, axis, -1)
    if from_start:
        v = np.cumsum(np.cumsum(I[..., ::-1], -1)[..., ::-1], -1)
    else:
        v = np.cumsum(np.cumsum(I, -1)[..., ::-1], -1)[..., ::-1]
    return np.moveaxis(v, -1, axis)


def one_output(g, r, i, precision=1e-11):
    """Row i of `network` by the reciprocity of the array: the converter end of output i at 1, every driver
    and every other converter at 0, and the current that leaves through each driver. Unknown is the
    current of every cell; conjugate gradients on (1 + r sqrt(g) Z sqrt(g)) u = sqrt(g) V with
    I = sqrt(g) u and Z the lines. Returns the row and the voltages of all nodes, of the output lines and
    of the input lines."""
    root, V = np.sqrt(g), np.zeros_like(g)
    V[i] = 1.0
    u = root * V
    size = (u * u).sum()
    if not size:
        return np.zeros(len(g)), V, np.zeros_like(g)

    def lines(I):
        return along(I, 1, False) + along(I, 0, True)
    rest = u - (u + r * root * lines(root * u))
    p, rr = rest.copy(), (rest * rest).sum()
    while rr > precision ** 2 * size:
        q = p + r * root * lines(root * p)
        a = rr / (p * q).sum()
        u += a * p
        rest -= a * q
        rr, old = (rest * rest).sum(), rr
        p = rest + rr / old * p
    I = root * u
    return I.sum(axis=0), V - r * along(I, 1, False), r * along(I, 0, True)


def kirchhoff(g, r, i, out, into):
    """Largest sum of the currents at a node, by the differences of the node voltages alone."""
    n = len(g)
    cell = g * (out - into)
    ends = np.zeros((n, 1))
    ends[i] = 1.0
    a = np.diff(np.hstack([out[:, :1], out, ends]), axis=1) / r               # towards the converter
    b = np.diff(np.vstack([np.zeros((1, n)), into, into[-1:]]), axis=0) / r   # from the driver
    return max(np.abs(a[:, 1:] - a[:, :-1] - cell).max(), np.abs(b[1:] - b[:-1] + cell).max())


def all_nodes(g, r):
    """The network by a direct solution of all nodes of the array."""
    n, G, B = len(g), np.zeros((2 * g.size, 2 * g.size)), np.zeros((2 * g.size, len(g)))

    def resistor(a, b, y):
        G[a, a] += y
        G[b, b] += y
        G[a, b] -= y
        G[b, a] -= y
    for i in range(n):
        for k in range(n):
            into, out = i * n + k, g.size + i * n + k
            resistor(into, out, g[i, k])
            if i:
                resistor(into - n, into, 1 / r)
            else:
                G[into, into] += 1 / r
                B[into, k] = 1 / r
            if k + 1 < n:
                resistor(out, out + 1, 1 / r)
            else:
                G[out, out] += 1 / r
    v = np.linalg.solve(G, B)
    return v[[g.size + i * n + n - 1 for i in range(n)]] / r


def other_routes(array, k, say):
    """For every r: the largest difference of `network` from the other routes, the largest sum of currents at
    a node, and the largest loss of a cell to first order in r, for instance k."""
    out, slices = {}, range(array.K) if array.rows == 16 else (0, array.K // 2, array.K - 1)
    for r in SIZES[LINE]:
        apart, node, levels = 0.0, 0.0, array.device(k)
        for s in slices:
            g = np.maximum(levels[s] / array.top, 0.0)
            T = network(g, r)
            for i in range(0, array.rows, array.rows // 8):
                row, a, b = one_output(g, r, i)
                apart, node = max(apart, float(np.abs(row - T[i]).max())), max(node, float(kirchhoff(g, r, i, a, b)))
            if array.rows == 16:
                apart = max(apart, float(np.abs(all_nodes(g, r) - T).max()))
        first = max(float((1 - first_order(c, r, array.top) / np.where(c > 0, c, 1))[(c > 0) & (w > 0)].max(initial=0))
                    for c, w in zip(levels, array.digits))
        out[r] = dict(apart=apart, node=node, first=first, slices=len(slices))
        say(f"lines of {array.name}, instance {k}, r = {r}")
    return out


# ---------------------------------------------------------------- the failures of an input line
def failures(array, j):
    """Every failure of input line j: its class and the error of every output for the input 1."""
    n, K = array.rows, array.K
    column = np.array([array.digits[s][:, j] << (array.bits * s) for s in range(K)])
    sets = (np.arange(1, 1 << K)[:, None] >> np.arange(K)) & 1
    whole = (sets >= column.any(axis=1)).all(axis=1)
    kinds = [np.where(whole, 2, np.where(sets.sum(axis=1) == 1, 0, 1))]
    behind = (np.arange(n)[None, :] > np.arange(n - 1)[:, None]).astype(np.int64)  # rows behind every break
    lost = [sets @ column, behind * column.sum(axis=0)] + [behind * c for c in column]
    kinds += [np.full(n - 1, 3)] + [np.full(n - 1, 4)] * K
    kinds, error = np.concatenate(kinds), -np.concatenate(lost) % Q
    some = error.any(axis=1)
    return kinds[some], error[some]


def verdicts(array, error):
    """For errors that grow with the input x_j: what three and four references do with each for the 7680
    values of x_j. For three: silent, repaired rightly, repaired wrongly (0 or 7680 of them), and whether
    the input sum passes the output that is delivered; for four the same with the pairs of rule 5, and
    without the pairs of equal values half a turn apart."""
    s, rows = (error @ array.weights.T % Q).T, np.arange(len(error))
    out = {"zero": s == 0}
    for key, references in (("three", 3), ("four", 4)):
        clean, found, where, value = array.decode(s[:references], np.ones(Q, bool))
        left = error.copy()
        for p, v in zip(where, value):
            at = found & (p >= 0)
            left[rows[at], p[at]] = (left[rows[at], p[at]] - v[at]) % Q
        pair = found & (where[1] >= 0)
        inputs = np.where(pair, 0, Q - 1)                    # values of x_j for which the errors are taken out
        a, b = value[0, pair], value[1, pair]
        for v in np.nonzero(array.in_A)[0]:                  # x_j a = v, and x_j b in A
            inputs[pair] += array.in_A[v * INVERSE[a] % Q * b % Q]
        half = pair & (np.abs(where[0] - where[1]) == array.rows // 2) & (value[0] == value[1])
        right = ~left.any(axis=1)
        out[key] = dict(silent=clean, repaired=np.where(found & right, inputs, 0), wrong=np.where(found & ~right, inputs, 0),
                        passed=left[:, 0] == 0, half=half)
    return out


def answers(array, error, x):
    """The same from the syndromes at one value of the input for every failure: silent, repaired rightly,
    repaired wrongly, with three and with four references."""
    e, at, out = error * x[:, None] % Q, np.arange(len(x)), {}
    s = (e @ array.weights.T % Q).T
    for key, references in (("three", 3), ("four", 4)):
        clean, found, where, value = array.decode(s[:references], array.in_A)
        left = e.copy()
        for p, v in zip(where, value):
            ok = found & (p >= 0)
            left[at[ok], p[ok]] = (left[at[ok], p[ok]] - v[ok]) % Q
        right = ~left.any(axis=1)
        out[key] = clean, found & right, found & ~right
    return out


def input_lines(array, seed=31311):
    """My count of every failure of an input line by class; how many verdicts I compared at given values of
    the input and how many of them are not those counted; the lines and slices that rule 5 repairs wrongly.

    The values: one at random for every failure, and all 7680 for the lines dead in one slice and for the
    failures that rule 5 repairs wrongly for some values only."""
    rng = np.random.default_rng(seed)
    count, tried, differ, taken = {c: {} for c in CLASSES}, 0, 0, []
    for j in range(array.rows):
        kinds, error = failures(array, j)
        v = verdicts(array, error)
        for c, name in enumerate(CLASSES):
            m, t = kinds == c, count[name]

            def add(key, what):
                t[key] = t.get(key, 0) + int(what[m].sum())
            add("failures", m)
            for i in range(4):
                add(f"missed_by_{i}", v["zero"][i])
            for key in ("three", "four", "four_no_half_turn"):
                o = v[key.removesuffix("_no_half_turn")]
                wrong = np.where(o["half"], 0, o["wrong"]) if key.endswith("turn") else o["wrong"]
                right = np.where(o["half"], 0, o["repaired"]) if key.endswith("turn") else o["repaired"]
                add(f"{key}_silent", o["silent"])
                add(f"{key}_repaired", right > 0)
                add(f"{key}_repaired_values", right)
                add(f"{key}_wrong_repair", wrong > 0)
                add(f"{key}_wrong_repair_values", wrong)
                add(f"{key}_past_the_input_sum", (o["silent"] | (wrong > 0)) & o["passed"])
                add(f"{key}_rejected", ~o["silent"] & (right + wrong == 0))
        x = rng.integers(1, Q, len(error))
        for key, given in answers(array, error, x).items():
            o, tried = v[key], tried + len(error)
            for mine, seen in zip((o["silent"] * (Q - 1), o["repaired"], o["wrong"]), given):
                differ += int(((mine == Q - 1) & ~seen).sum() + ((mine == 0) & seen).sum())
        some = (v["four"]["wrong"] > 0) & (v["four"]["wrong"] < Q - 1)
        for i in np.nonzero((kinds == 0) | some)[0]:
            for key, given in answers(array, np.repeat(error[i:i + 1], Q - 1, axis=0), np.arange(1, Q)).items():
                o, tried = v[key], tried + Q - 1
                differ += sum(int(a[i]) != int(b.sum()) for a, b in zip((o["silent"] * (Q - 1), o["repaired"], o["wrong"]), given))
        for i in np.nonzero((kinds == 0) & (v["four"]["wrong"] > 0))[0]:
            lost = -error[i] % Q
            taken.append((j, next(s for s in range(array.K) if np.array_equal(array.digits[s][:, j] << array.bits * s, lost))))
    return count, tried, differ, taken


# ---------------------------------------------------------------- intervals and tables
LOG_FACTORIAL = np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, (1 << 20) + 1)))])


def upper(k, n):
    """Exact upper limit of k in n: 2.5 % in the tail, for k = 0 the one-sided 95 % limit."""
    if k == 0:
        return -math.expm1(math.log(0.05) / n)
    if k == n:
        return 1.0
    i = np.arange(max(0, k - 60 - int(40 * math.sqrt(k))), k + 1)
    ways = LOG_FACTORIAL[n] - LOG_FACTORIAL[i] - LOG_FACTORIAL[n - i]
    lo, hi = k / n, 1.0
    for _ in range(60):
        p = (lo + hi) / 2
        lo, hi = (p, hi) if np.exp(ways + i * math.log(p) + (n - i) * math.log1p(-p)).sum() > 0.025 else (lo, p)
    return (lo + hi) / 2


def bootstrap(num, den):
    """Ratio of two sums with the 2.5 % and 97.5 % points of 4000 draws of the instances."""
    pick = np.random.default_rng(1).integers(0, len(num), (4000, len(num)))
    below = den[pick].sum(axis=1)
    b = np.sort(num[pick].sum(axis=1) / np.where(below > 0, below, 1))
    at = [0.025 * 3999, 0.975 * 3999]
    ends = [b[int(p)] + (p - int(p)) * (b[int(p) + 1] - b[int(p)]) for p in at]
    return [num.sum() / den.sum()] + ends


def errors_table(z):
    rows = []
    for a, (name, p) in enumerate(ARRAYS.items()):
        products, n = p["instances"] * p["batch"], p["rows"]
        pairs = n * (n - 1) // 2 * 50 ** 2                                  # two outputs, two values in A
        for c, case in enumerate(NAMES):
            v = {f: z[f"{a}_{f}"][:, c] for f in FIELDS}
            events, wrong = int(v["events"].sum()), v["wrong"]
            total, least = int(wrong.sum()), dict(zip((3, 4, 5), v["at_least"].sum(axis=0).tolist()))
            share = bootstrap(wrong, np.full(len(wrong), p["batch"]))
            r = {"array": name, "errors": case, "products": products, "events_per_product": f"{events / products:.4g}",
                 "events_over_one_level": f"{v['several'].sum() / events:.4g}" if events else "0",
                 "events_outside_A": f"{v['outside'].sum() / events:.4g}" if events else "0",
                 "largest_event": int(v["largest"].max()), "stuck_cells": int(v["stuck"].sum()),
                 "largest_loss_of_a_cell": f"{z[f'{a}_loss'][:, c].max():.3g}",
                 "wrong_products": total, "wrong_share": f"{share[0]:.4g}", "wrong_lo": f"{share[1]:.4g}",
                 "wrong_hi": f"{share[2]:.4g}", "wrong_coefficients": f"{v['weight'].sum() / total:.3g}",
                 "all_errors_in_A": f"{v['all_in_A'].sum() / total:.4f}",
                 **{f"products_with_{m}_or_more": least[m] for m in least}}
            for i in range(4):
                b = bootstrap(v["silent"][:, i], wrong)
                r.update({f"missed_by_{i}": int(v["silent"][:, i].sum()), f"missed_by_{i}_times_q": f"{b[0] * Q:.3g}",
                          f"lo_{i}": f"{b[1] * Q:.3g}", f"hi_{i}": f"{b[2] * Q:.3g}"})
            for i, (key, R) in enumerate((("three", 3), ("four", 4))):
                o = dict(zip(OUTCOMES, v[key].sum(axis=0).tolist()))
                r.update({f"{key}_{k}": o[k] for k in OUTCOMES[1:]})
                r[f"{key}_wrong_repairs_expected"] = \
                    f"{least[3] * (n * (Q - 1) + (pairs if R == 4 else 0)) / Q ** R:.3g}"
                r[f"{key}_silent_expected"] = f"{least[R + 1] / Q ** R:.3g}"
                r[f"{key}_delivered_wrong_hi"] = f"{upper(o['silent'] + o['wrong_repair'], products):.3g}"
                r[f"{key}_wrong_past_the_input_sum"] = int(v["past_sum"][:, i].sum())
            rows.append({k: str(x) for k, x in r.items()})
    return rows


def lines_table(lines):
    """input_lines.csv from my counts."""
    rows = []
    for a in ARRAYS:
        for c in CLASSES:
            t = lines[a][c]
            r = {"array": a, "input_line": c, "failures": t["failures"], **{f"missed_by_{i}": t[f"missed_by_{i}"] for i in range(4)}}
            for key in ("three", "four", "four_no_half_turn"):
                r.update({f"{key}_silent": t[f"{key}_silent"], f"{key}_wrong_repair": t[f"{key}_wrong_repair"]})
                if key != "three":
                    r[f"{key}_wrong_repair_values"] = t[f"{key}_wrong_repair_values"]
                r[f"{key}_wrong_past_the_input_sum"] = t[f"{key}_past_the_input_sum"]
            rows.append({k: str(v) for k, v in r.items()})
    return rows


def gates_of(z, lines):
    inside = [c for c in range(len(NAMES)) if c not in OUTSIDE]
    alone = NAMES.index(IN + ALONE)
    names = ["G1_no_wrong_product_clean", "G2_four_references_never_repair_wrongly", "G3_no_false_alarm",
             "G4_a_dead_input_line_is_seen_by_its_own_reference_only", "G5_nothing_wrong_passes_references_and_input_sum",
             "G6_three_references_reject_a_line_dead_in_some_slices",
             "G7_the_input_sum_sees_what_three_references_pass_of_a_line_lost_in_every_slice"]
    g = dict.fromkeys(names, True)
    for a, name in enumerate(ARRAYS):
        three, four, line = z[f"{a}_three"], z[f"{a}_four"], z[f"{a}_dead"][:, 0]
        g[names[0]] &= not three[:, inside, 3].any() and not four[:, inside, 3].any()
        g[names[1]] &= not four[:, inside, 4].any()
        g[names[2]] &= not three[..., 5].any() and not four[..., 5].any()
        for o, references in ((three, 3), (four, 4)):
            wrong = z[f"{a}_wrong"][:, alone]
            g[names[3]] &= bool((o[:, alone, 3] == np.where(line >= references, wrong, 0)).all())
            g[names[3]] &= bool((o[:, alone, 2] == np.where(line >= references, 0, wrong)).all())
        g[names[4]] &= not z[f"{a}_past_sum"][..., 1].any()
        g[names[5]] &= all(lines[name][c]["three_rejected"] == lines[name][c]["failures"] for c in PARTLY)
        g[names[6]] &= not any(lines[name][c]["three_past_the_input_sum"] for c in WHOLE)
    return g


# ---------------------------------------------------------------- the text of the protocol
def squeeze(s):
    return re.sub(r"\s+", " ", s)


def big(n):
    """An integer as the Record writes it: groups of three from 10 000 on."""
    return f"{int(n):,}".replace(",", " ") if abs(int(n)) >= 10000 else str(int(n))


def short(v):
    """A number of a table as the Record writes it: 1.089e4, 3.941e-8."""
    return re.sub(r"e([-+])0*(\d+)", lambda m: "e" + m.group(1).replace("+", "") + m.group(2), v)


def definitions(rep, text, mine, z):
    """What a rebuild needs is stated, and the numbers that the protocol gives before its Record."""
    flat = squeeze(text)
    needed = {
        "the inputs": "`default_rng([311, rows, k]).integers(0, q, (rows, products))`",
        "the seed of the errors": "`rng = default_rng([3100, rows, k, 1])`",
        "the place of the case in the seed of the noise": "the place among the cases of its array in `errors.csv`, counted from 0",
        "the order of the noise": "slice by slice within every input digit, least significant first",
        "a line of one level": "the gain from its own cells if that level is above 0, else the offset",
        "the stuck cells in the fit": "are left out of the fit",
        "the ends of the lines": "every input line has its driver one segment before its first row, every output line its "
                                 "converter, a virtual ground, one segment behind its last cell",
        "a cell below level 0 in the network": "its level is added to what the network gives for it",
        "the highest codes": f"({mine['arrays'][BIG].highest} with 256 rows, {mine['arrays'][SMALL].highest} with 16 rows",
        "an event": "a conversion whose code is not the right one",
        "the events of a dead input line": "the residual is taken against the sum without that input",
        "the draws of the bootstrap": "4000 replicates drawn by `default_rng(1)`",
        "the sets of slices that count": "a set of slices counts with all its slices",
        "the column stuck_cells": "`stuck_cells`",
        "the column largest_loss_of_a_cell": "`largest_loss_of_a_cell`"}
    missing = [f"{k}: {v}" for k, v in needed.items() if v not in flat]
    rep.item("the protocol states what a rebuild needs", len(needed), len(missing), missing or None)
    first = mine["routes"][0]
    loss = {r: float(z["0_loss"][0, NAMES.index(f"{LINE} {r}")]) for r in SIZES[LINE]}
    percent = lambda v: f"{100 * v:.2g} %" if v < 1 else f"{100 * v:.0f} %"                       # noqa: E731
    said = [f"(at 1e-5 and 1e-4 it takes {percent(first[1e-5]['first'])} and {percent(first[1e-4]['first'])} of the current of "
            f"a cell of the large array, the network {percent(loss[1e-5])} and {percent(loss[1e-4])})",
            f"0.35 ohm between two cells, as Rasch et al., Nat. Commun. 2023, assume, is r = {0.35 / 200e3 * 1e6:.3g}e-6 for a cell of 200 kohm and "
            f"{0.35 / 40e3 * 1e6:.3g}e-6 for one of 40 kohm"]
    rep.item("the numbers on the first-order formula and on the resistance of a segment", len(said),
             sum(v not in flat for v in said), [f"mine: {v}" for v in said if v not in flat] or None)
    drawn = [(d[0], d[3]) in mine["taken"][name] for name in ARRAYS for d in mine["dead"][name]]
    rep.item("the lines drawn for errors.csv hold none that rule 5 repairs wrongly, as the protocol says", len(drawn),
             sum(drawn) if "The lines drawn for `errors.csv` hold none of them" in flat else len(drawn))
    rep.item("the error of a line with an even j, dead in any set of slices, repeats after n/2 outputs", mine["even"][0],
             mine["even"][1])
    rep.say("  NOTE: what the protocol says of the first run and of the trials is not settled by files of the repository")


def two_lines(array, count, seed=31312):
    """Two failing input lines, both not 0: pairs of lines tried and pairs that pass the references and the
    input sum, for two dead lines whose inputs add up to 0 mod q and for two exchanged lines, with three and
    four references, for lines that no reference holds and for the others."""
    rng, out = np.random.default_rng(seed), {}
    j, k = np.triu_indices(array.rows, 1)
    if len(j) > count:
        pick = rng.choice(len(j), count, replace=False)
        j, k = np.concatenate([j[pick], np.zeros(8, int)]), np.concatenate([k[pick], np.arange(1, 9)])
    at = np.arange(len(j))
    x = rng.integers(0, Q, (array.rows, len(j)))
    x[j, at] = rng.integers(1, Q, len(j))
    for kind in ("dead", "exchanged"):
        a, b = x.copy(), x.copy()
        a[k, at] = -x[j, at] % Q if kind == "dead" else (x[j, at] + rng.integers(1, Q, len(j))) % Q
        b[:] = a
        b[j, at], b[k, at] = (0, 0) if kind == "dead" else (a[k, at], a[j, at])
        y = array.W @ b % Q
        s = (array.weights @ y - array.rows * a[:4]) % Q
        for references in (3, 4):
            passed = ~s[:references].any(axis=0) & (y[0] == a.sum(axis=0) % Q) & (y != array.W @ a % Q).any(axis=0)
            free = j >= references
            out[kind, references] = int(free.sum()), int(passed[free].sum()), int((~free).sum()), int(passed[~free].sum())
    return out


def further_runs(mine, say):
    """What the prose of the Record says and the tables do not hold: a resistance between two sizes of the
    run, lines whose resistance comes after the calibration, and two failing input lines."""
    small, big = mine["arrays"][SMALL], mine["arrays"][BIG]
    near = {a: {k: mine["arrays"][a].rebuild(k, [NEAR, "none"]) for k in ([0] if a == BIG else range(8))} for a in ARRAYS}
    say("r = 8.75e-6")
    name, refit = f"{LINE} 0.001", {}

    def after(c, w, stuck):
        g = calibrate(c, w, stuck)
        return g + with_lines(c, w, 0.001, small.top)[0] - c
    for key in ("fitted again", "not fitted again"):
        if key != "fitted again":
            small.lines, small.calibrate = lambda c, w, r, top: (c, 0.0), after
        refit[key] = [small.rebuild(k, [name])[name] for k in range(8)]
        small.lines, small.calibrate = with_lines, calibrate
    say("lines whose resistance comes after the calibration")
    return {"near": near, "refit": refit, "two lines": {a: two_lines(v, 2000) for a, v in ((BIG, big), (SMALL, small))}}


def further_counts(mine):
    """Lines open behind their first row in every slice that three and four references repair wrongly for
    every input, and those of them that the input sum passes; lines open in one slice with three wrong
    coefficients or more; the inputs for which rule 5 repairs a line that is dead in one slice wrongly."""
    first, three, values = {}, {}, []
    for name, array in mine["arrays"].items():
        first[name], three[name] = {"three": [], "four": [], "passed": []}, 0
        for j in range(array.rows):
            kinds, error = failures(array, j)
            three[name] += int((np.count_nonzero(error[kinds == 4], axis=1) >= 3).sum())
            rows = np.nonzero(kinds == 3)[0]
            alone = [i for i in rows if np.array_equal(error[i, 1:], -array.W[1:, j] % Q) and not error[i, 0]]
            o = verdicts(array, error[alone])
            for key in ("three", "four"):
                wrong = o[key]["wrong"] > 0
                first[name][key] += [(j, int(v)) for v in o[key]["wrong"][wrong]]
                first[name]["passed"] += [j] * int(o[key]["passed"][wrong].sum())
            if j in {v[0] for v in mine["taken"][name]}:
                wrong = verdicts(array, error[kinds == 0])["four"]["wrong"]
                values += wrong[wrong > 0].tolist()
    return {"first row": first, "three or more": three, "values": values}


def label(case):
    """The name of a case as the Record writes it."""
    return re.sub(r"e-0(\d)$", r"e-\1", case)


def record_tables(rows, mine):
    """The lines of the four tables of the Record from my tables."""
    out = {}
    for name in ARRAYS:
        out[name] = ["| " + " | ".join(
            [label(r["errors"]), short(r["events_per_product"]), short(r["events_over_one_level"]), short(r["events_outside_A"]),
             r["largest_event"], f"{int(r['wrong_products']) / int(r['products']):.4f}", r["wrong_coefficients"],
             f"{r['missed_by_0_times_q']} ({r['lo_0']} to {r['hi_0']})", big(r["three_repaired"]), big(r["three_rejected"]),
             big(r["three_wrong_repair"]), big(r["four_repaired"]), big(r["four_rejected"])]) + " |"
            for r in rows if r["array"] == name and CASES[r["errors"]][1] is None]
    lines = []
    for r in rows:
        if CASES[r["errors"]][1]:
            past = {r["three_wrong_past_the_input_sum"], r["four_wrong_past_the_input_sum"]}
            v = [f"{ARRAYS[r['array']]['rows']} rows", r["errors"].removeprefix("dead "), big(r["wrong_products"])]
            for k in ("three", "four"):
                v += [big(r[f"{k}_repaired"]), big(r[f"{k}_rejected"]), big(int(r[f"{k}_silent"]) + int(r[f"{k}_wrong_repair"]))]
            lines.append("| " + " | ".join(v + [" / ".join(sorted(past))]) + " |")
    out["dead lines"] = lines
    out["every failure of one input line"] = ["| " + " | ".join(
        [f"{ARRAYS[r['array']]['rows']} rows", r["input_line"], big(r["failures"])] + [big(r[f"missed_by_{i}"]) for i in range(3)] +
        [big(r[f"three_{k}"]) for k in ("silent", "wrong_repair", "wrong_past_the_input_sum")] +
        [big(r["four_silent"]), f"{big(r['four_wrong_repair'])} ({big(r['four_wrong_repair_values'])})",
         big(r["four_wrong_past_the_input_sum"]), big(r["four_no_half_turn_wrong_repair"]),
         big(r["four_no_half_turn_wrong_past_the_input_sum"])]) + " |" for r in lines_table(mine["lines"])]
    return out


def outside_the_tables(mine):
    """Numbers behind two sentences of the Record that come from rebuilds of my own."""
    share = lambda g, a, c: sum(sum(v[c]["four"][:2]) for v in g.values()) / (len(g) * ARRAYS[a]["batch"])   # noqa: E731
    wrong = {k: sum(v["wrong"] for v in g) / (len(g) * ARRAYS[SMALL]["batch"]) for k, g in mine["refit"].items()}
    return {a: [share(g, a, NEAR), share(g, a, "none")] for a, g in mine["near"].items()}, wrong, \
        sum(v["none"]["wrong"] for v in mine["near"][SMALL].values()) / (len(mine["near"][SMALL]) * ARRAYS[SMALL]["batch"])


def record_claims(rows, mine, gates, z, log):
    """Sentences of the Record with my values: (sentence, whether my values support it, another wording
    that they support)."""
    at = {(r["array"], r["errors"]): r for r in rows}
    num = lambda a, c, k: float(at[a, c][k])                                       # noqa: E731
    inside = [r for r in rows if NAMES.index(r["errors"]) not in OUTSIDE]
    plain = [r for r in rows if CASES[r["errors"]][1] is None]
    total, repairs, past, four_wrong = (sum(int(r[k]) for r in inside) for k in (
        "wrong_products", "three_wrong_repair", "three_wrong_past_the_input_sum", "four_wrong_repair"))
    alarms = sum(int(r[k]) for r in rows for k in ("three_false_alarm", "four_false_alarm"))
    clean = not any(int(r[f"{k}_silent"]) for r in inside for k in ("three", "four"))
    n = lambda r: ARRAYS[r["array"]]["rows"]                                       # noqa: E731
    least = lambda r, m: int(r[f"products_with_{m}_or_more"])                      # noqa: E731
    silent = [sum(least(r, R + 1) for r in inside) / Q ** R for R in (3, 4)]
    uniform = [sum(least(r, 3) * n(r) * (Q - 1) for r in inside) / Q ** 3,
               sum(least(r, 3) * (n(r) * (Q - 1) + n(r) * (n(r) - 1) // 2 * 2500) for r in inside) / Q ** 4]
    limit = short(f"{upper(0, total):.1e}")

    def right(a, c, k="four"):
        r = at[a, c]
        return (int(r["products"]) - int(r["wrong_products"]) + int(r[f"{k}_repaired"])) / int(r["products"])
    times = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d:\d\d):\d\d JST\]", log, re.M)
    n_a, n_b = (big(ARRAYS[a]["instances"] * ARRAYS[a]["batch"]) for a in ARRAYS)
    next_size = max(round(right(BIG, c) * int(n_a.replace(" ", ""))) for c in (
        f"{STUCK} 0.0001", f"{LINE} 1e-05", f"{TEMPERATURE} 0.005", f"{OFFSET} 0.1", f"{NOISE} 0.1"))
    none, worst = at[SMALL, "none"], at[SMALL, f"{LINE} 0.001"]
    near, wrong, base = outside_the_tables(mine)
    pct = lambda v: f"{100 * v:.2g}"                                               # noqa: E731
    ends = lambda a, cs, k: [f(num(a, c, k) for c in cs) for f in (min, max)]      # noqa: E731
    stuck, lines = [f"{STUCK} {p}" for p in SIZES[STUCK]], [f"{LINE} {r}" for r in SIZES[LINE][1:]]
    hot = [f"{TEMPERATURE} {v}" for v in SIZES[TEMPERATURE][-2:]]
    two = {k: ends(BIG, c, f"events_{v}") for c, w in ((stuck, "stuck"), (lines, "lines"))
           for v in ("over_one_level", "outside_A") for k in [(w, v)]}
    over_small = max(num(SMALL, r["errors"], "events_over_one_level") for r in plain if r["array"] == SMALL)
    pair = []                                          # of the products with two wrong coefficients, repaired by four
    for c in (stuck[0], f"{LINE} 1e-06"):
        v, single = at[BIG, c], int(at[BIG, c]["three_repaired"])
        pair.append((int(v["four_repaired"]) - single) / (int(v["wrong_products"]) - single - least(v, 3)))
    fewer = [r for r in plain if float(r["wrong_coefficients"]) < 3]
    odd = at[SMALL, f"{STUCK} 0.001"]
    low = [float(r["missed_by_0_times_q"]) for r in fewer if r is not odd]
    high = [float(r["missed_by_0_times_q"]) for r in plain if r not in fewer]
    L = mine["lines"]
    whole, first = "open behind a row, in every slice", mine["first row"]
    first_row = all(first[a]["three"] == [(j, Q - 1) for j in range(3, ARRAYS[a]["rows"])] and not first[a]["passed"] and
                    L[a][whole]["three_wrong_repair"] == ARRAYS[a]["rows"] - 3 for a in ARRAYS)
    one_open, taken = L[BIG]["open behind a row, in one slice"], L[BIG]["dead in one slice"]
    expected = mine["three or more"][BIG] * ARRAYS[BIG]["rows"] * (Q - 1) / Q ** 3
    given_up = [ARRAYS[a]["rows"] // 2 * 50 / (ARRAYS[a]["rows"] * (ARRAYS[a]["rows"] - 1) // 2 * 2500) for a in ARRAYS]
    pairs = mine["two lines"]
    free = all(v[0] == v[1] and v[3] == 0 and v[2] > 0 for a in ARRAYS for v in pairs[a].values())
    past_dead = sum(int(at[a, c][f"{k}_wrong_past_the_input_sum"]) for a in ARRAYS for c in (IN, IN + ALONE) for k in ("three", "four"))
    return [
        (f"- Run `{mine['run']}` ({times[0]} to {times[-1]} JST, interrupted once and resumed)",
         log.count(" resumed") == 1 and log.rstrip().endswith("done")),
        ("G1 to G7 PASS.", all(gates.values()) and len(gates) == 7),
        (f"(`errors.csv`, {n_a} products of {ARRAYS[BIG]['instances']} instances in every row; the first row is the device "
         f"alone, drift at {TAU:.0f} t0 after a calibration of every line)", True),
        (f"({n_b} products of {ARRAYS[SMALL]['instances']} instances in every row; `pcmlike` one day after programming, "
         f"calibrated per line; one cell of all instances is stuck at 1e-6, without an effect)",
         at[SMALL, stuck[0]]["stuck_cells"] == "1" and all(at[SMALL, stuck[0]][k] == v for k, v in none.items()
                                                           if k not in ("errors", "stuck_cells"))),
        (f"in the {len(inside)} cases other than an input line that is dead in every slice {big(total)} products are wrong. Neither "
         f"three nor four references return one of them as clean (one-sided 95 % limit {limit}, products taken as independent), "
         f"four references repair none wrongly, and no right product is rejected", clean and not four_wrong and not alarms),
        (f"Uniform syndromes would give {short(f'{silent[0]:.1e}')} silent products with three references, "
         f"{short(f'{silent[1]:.1e}')} with four and {uniform[1]:.2g} wrong repairs of four", True),
        ("so the run is too small to see them; it shows that none of these errors adds to them", False,
         "so the run is too small to see them; it bounds what these errors add to them by the limit above"),
        (f"Three references make {repairs} wrong repairs against {uniform[0]:.1f} of uniform syndromes, and the input sum, which "
         f"sees output 0 only, passes {past} of them", True),
        (f"With 256 rows of 2-bit cells {right(BIG, stuck[0]):.4f} at 1e-6 and {right(BIG, stuck[1]):.4f} at 1e-5 stuck cells, "
         f"{right(BIG, f'{LINE} 1e-06'):.4f} at r = 1e-6, {right(BIG, f'{TEMPERATURE} 0.002'):.4f} with a spread of 0.2 %, "
         f"{right(BIG, f'{OFFSET} 0.05'):.4f} and {right(BIG, f'{NOISE} 0.05'):.4f} with an offset or a noise of 0.05 levels; at "
         f"the next size of each, r = 1e-5 included, at most {next_size} of {n_a} products", True),
        (f"With 16 rows of 1-bit cells the line resistance changes little up to r = 1e-3, where a cell loses up to "
         f"{pct(num(SMALL, f'{LINE} 0.001', 'largest_loss_of_a_cell'))} % of its current and the calibration of the lines takes back "
         f"most of it ({right(SMALL, f'{LINE} 0.001'):.4f} against {right(SMALL, 'none'):.4f} without it)",
         num(SMALL, f"{LINE} 0.001", "wrong_share") < 1.1 * float(none["wrong_share"]),
         f"With 16 rows of 1-bit cells the line resistance changes little up to r = 1e-4; at 1e-3, where a cell loses up to "
         f"{pct(num(SMALL, f'{LINE} 0.001', 'largest_loss_of_a_cell'))} % of its current and the calibration of the lines takes back "
         f"most of it, {worst['wrong_share']} of the products are wrong against {none['wrong_share']} without it, and four "
         f"references deliver {right(SMALL, f'{LINE} 0.001'):.4f} right against {right(SMALL, 'none'):.4f}"),
        ("the calibration of the lines takes back most of it", wrong["fitted again"] - base < 0.5 * (wrong["not fitted again"] - base)),
        (f"{right(SMALL, f'{TEMPERATURE} 0.02'):.4f} with a spread of 2 % and {right(SMALL, f'{TEMPERATURE} 0.05'):.4f} with 5 %; "
         f"{right(SMALL, f'{STUCK} 0.0001'):.4f} and {right(SMALL, f'{STUCK} 0.001'):.4f} at 1e-4 and 1e-3 stuck cells; "
         f"{right(SMALL, f'{OFFSET} 0.05'):.4f} and {right(SMALL, f'{NOISE} 0.05'):.4f} with an offset or a noise of 0.05 levels, "
         f"{right(SMALL, f'{OFFSET} 0.1'):.4f} and {right(SMALL, f'{NOISE} 0.1'):.4f} with 0.1, hardly any with 0.15",
         max(right(SMALL, f"{e} 0.15") for e in (OFFSET, NOISE)) < 0.01),
        ("The line resistance of 0.35 ohm between two cells of 40 kohm (r = 8.75e-6, between two sizes of the run) is too much "
         "for the large array and changes nothing visible in the small one",
         near[BIG][0] < 0.01 and abs(near[SMALL][0] - near[SMALL][1]) < 0.001 and abs(right(SMALL, f"{LINE} 1e-05") - right(SMALL, "none")) < 0.001),
        (f"in the 2-bit array {pct(two['stuck', 'over_one_level'][0])} to {pct(two['stuck', 'over_one_level'][1])} % of the events of "
         f"stuck cells are of more than one level and {pct(two['stuck', 'outside_A'][0])} to {pct(two['stuck', 'outside_A'][1])} % "
         f"outside A; with r = 1e-5 to 1e-3 {pct(two['lines', 'over_one_level'][0])} to {pct(two['lines', 'over_one_level'][1])} % "
         f"and {pct(two['lines', 'outside_A'][0])} to {pct(two['lines', 'outside_A'][1])} %, with a spread of 5 and 10 % "
         f"{pct(num(BIG, hot[0], 'events_over_one_level'))} and {pct(num(BIG, hot[1], 'events_over_one_level'))} % and "
         f"{pct(num(BIG, hot[0], 'events_outside_A'))} and {pct(num(BIG, hot[1], 'events_outside_A'))} %", True),
        (f"In the 1-bit array at most {pct(over_small)} % are of two levels", num(SMALL, OUT + ALONE, "events_over_one_level") <= over_small,
         f"In the 1-bit array at most {pct(over_small)} % are of two levels, a dead output line apart "
         f"({pct(num(SMALL, OUT + ALONE, 'events_over_one_level'))} % of more than one)"),
        ("The verdicts do not depend on this: one wrong coefficient of any value is repaired, a dead output line alone in every product",
         False,
         f"No gate depends on this, and one wrong coefficient of any value is repaired, a dead output line alone in every product; "
         f"the repair of two wrong coefficients by four references does: it succeeds in {pct(pair[0])} % of the products of the "
         f"2-bit array that have two at 1e-6 stuck cells and in {pct(pair[1])} % at r = 1e-6"),
        (f"where a wrong product has fewer than 3 wrong coefficients on average, s0 misses {min(low):.3g} to {max(low):.3g} times 1/q "
         f"of the wrong products ({at[BIG, 'none']['missed_by_0_times_q']} and {none['missed_by_0_times_q']} with the device alone); "
         f"an exception are 1e-3 stuck cells in the 1-bit array ({odd['missed_by_0_times_q']}), where only "
         f"{100 * float(odd['all_errors_in_A']):.1f} % of the wrong products have all errors in A. With 3 or more s0 misses "
         f"{min(high):.2g} to {max(high):.3g} times 1/q", float(odd["missed_by_0_times_q"]) < min(low)),
        ("`delivered wrong` counts what the references return as clean and what they repair to a wrong product", True),
        ("A dead input line is outside the check, as predicted (G4): the references of the lines 0 to 2, or 0 to 3, see their own "
         "line, and without other errors every other product is delivered, as the right transform of a wrong input",
         gates["G4_a_dead_input_line_is_seen_by_its_own_reference_only"]),
        (f"The sum of the inputs, {ARRAYS[BIG]['rows'] - 1} or {ARRAYS[SMALL]['rows'] - 1} additions, catches all of them (G5)",
         past_dead == 0 and gates["G5_nothing_wrong_passes_references_and_input_sum"]),
        ("Three references reject every line that is dead in some of the slices (G6), and s0 alone sees every one of them",
         gates["G6_three_references_reject_a_line_dead_in_some_slices"] and not any(L[a][c]["missed_by_0"] for a in ARRAYS for c in PARTLY)),
        ("A line j >= 3 that is open behind its first row in every slice is repaired to the transform of x', and the input sum sees "
         "it (G7)", first_row and gates["G7_the_input_sum_sees_what_three_references_pass_of_a_line_lost_in_every_slice"]),
        (f"of the {big(one_open['failures'])} lines open behind a row in one slice of the 2-bit array three are repaired wrongly for "
         f"every x_j and pass the input sum, where uniform syndromes would give {expected:.1f}",
         one_open["three_wrong_repair"] == one_open["three_past_the_input_sum"] == 3 and
         one_open["three_wrong_repair_values"] == 3 * (Q - 1)),
        (f"rule 5 takes {taken['four_wrong_repair']} of the {taken['failures']} lines and slices of the 2-bit array, each for 50 of "
         f"the {Q - 1} values of x_j, for two equal errors half a turn apart, and in {taken['four_past_the_input_sum']} of the "
         f"{taken['four_wrong_repair']} the input sum does not see it",
         mine["values"] == [50] * taken["four_wrong_repair"] and taken["four_no_half_turn_wrong_repair"] == 0),
        (f"Without these pairs (a rejection when s1 = s3 = 0) rule 5 repairs no line that is dead in some slices wrongly, and gives "
         f"up {short(f'{given_up[0]:.1e}')} of the pairs of errors with values in A with 256 outputs, "
         f"{short(f'{given_up[1]:.1e}')} with 16",
         not any(L[a][c]["four_no_half_turn_wrong_repair"] for a in ARRAYS for c in PARTLY)),
        (f"Of the lines open behind a row four references repair {L[BIG][whole]['four_wrong_repair']} and "
         f"{one_open['four_wrong_repair']} wrongly in the 2-bit array, {len(first[BIG]['four'])} of them the lines j >= 4 open "
         f"behind their first row, which the input sum sees; it passes {L[BIG][whole]['four_past_the_input_sum']} and "
         f"{one_open['four_past_the_input_sum']} of these failures, {L[BIG][whole]['four_no_half_turn_past_the_input_sum']} and "
         f"{one_open['four_no_half_turn_past_the_input_sum']} without the half-turn pairs",
         first[BIG]["four"] == [(j, Q - 1) for j in range(4, ARRAYS[BIG]["rows"])] and not first[BIG]["passed"]),
        ("Two dead input lines pass the references and the input sum when their inputs add up to 0 mod q, two exchanged lines always",
         False, *(["Two dead input lines j, k >= 3 (>= 4 with four references) pass the references and the input sum when their "
                   "inputs add up to 0 mod q, two exchanged lines of these always"] if free else [])),
    ]


NUMBER = re.compile(r"(?<![\w.])\d{1,3}(?: \d{3})+(?![\d.])|(?<![\w.])\d+(?:\.\d+)?(?:e-?\d+)?(?!\w)")


def section_record(rep, text, rows, mine, gates, z, log):
    if "## Record" not in text:
        rep.say("  the protocol has no Record yet")
        return
    record = text.split("## Record", 1)[1]
    lines, rest = [ln.strip() for ln in record.splitlines()], record
    tables = record_tables(rows, mine)
    for what, want in tables.items():
        missing = [ln for ln in want if ln not in lines]
        key = 2 if "line" in what else 1
        at = [next((x for x in lines if x.split(" | ")[:key] == m.split(" | ")[:key]), "no such line") for m in missing]
        rep.item(f"Record, table of {what}: every line as my values give it", len(want), len(missing),
                 [f"mine {m} / the Record {a}" for m, a in zip(missing[:3], at)])
        for ln in want + [x for x in at if x.startswith("|")]:
            rest = rest.replace(ln, " ")
    rep.equal("Record: its tables have these lines and four headers, no other",
              [sum(map(len, tables.values())) + 4], [sum(ln.startswith("| ") for ln in lines)])
    flat, rest = squeeze(record), squeeze(re.sub(r"(?m)^\s*\| (?:errors on top|array) \|.*$", " ", rest))
    for claim, holds, *supported in record_claims(rows, mine, gates, z, log):
        if supported and supported[0].lower() in flat.lower():
            claim, holds = supported[0], True
        good, why = claim.lower() in flat.lower() and holds, []
        if not good:
            near = re.compile(r"[\d.e -]+".join(re.escape(v) for v in NUMBER.split(claim)), re.I).search(flat)
            why = [f"the Record: {near.group(0)}"] if near and near.group(0).lower() != claim.lower() else []
            why += [f"supported by my values: {supported[0]}"] if supported else [f"mine: {claim}"]
            rest = rest.replace(near.group(0), " ") if near else rest
        rep.item("Record: " + (claim if len(claim) < 88 else claim[:85] + "..."), 1, 0 if good else 1, why or None)
        rest = re.sub(re.escape(claim), " ", rest, flags=re.I)
    near, wrong, base = outside_the_tables(mine)
    rep.say(f"      my own rebuilds: at r = 8.75e-6 four references deliver {near[BIG][0]:.4f} of the products of instance 0 with 256 "
            f"rows right ({near[BIG][1]:.4f} without the resistance), {near[SMALL][0]:.4f} of instances 0 to 7 with 16 rows "
            f"({near[SMALL][1]:.4f});")
    rep.say(f"      at r = 1e-3 {wrong['fitted again']:.4f} of the products of these eight are wrong, {wrong['not fitted again']:.4f} "
            f"if the lines are not fitted again, {base:.4f} without the resistance")
    pool = {float(v) for p in ARRAYS.values() for v in p.values()} | {1.0, 2.0, 3.0, 95.0, 7680.0} | \
        {float(v) for vs in SIZES.values() for v in vs}
    left = [t.group(0) for t in NUMBER.finditer(re.sub(r"`[^`]*`", " ", rest))]
    untraced = [t for t in left if float(t.replace(" ", "")) not in pool]
    rep.item("Record: every number outside these lines and sentences is one of the plan", max(1, len(left)), len(untraced),
             f"untraced: {untraced}" if untraced else f"{len(left)} numbers: {left}")


# ---------------------------------------------------------------- one pass over a run
def log_table(log, name):
    """Cells of a table of the log, header first."""
    body = [re.sub(r"^\[[^\]]*\] ", "", ln) for ln in log.splitlines()]
    out = []
    for ln in body[body.index(name) + 1:]:
        if not ln.startswith("  "):
            break
        out.append(re.split(r"\s{2,}", ln.strip()))
    return out


def compare(rep, run, log_path, protocol, mine):
    """Sections A to H on the files given (the run, or a copy with a planted error)."""
    cfg = json.loads((run / "config.json").read_text())
    log, text = log_path.read_text(), protocol.read_text()
    with np.load(run / "records" / "instances.npz") as f:
        z = {k: f[k] for k in f.files}

    rep.section("A. the run")
    c = cfg["config"]
    plan = {"N": POINTS, "Q": Q, "SEED": SEED, "INPUT_SEED": INPUT_SEED, "NOISE_SEED": NOISE_SEED,
            "ERRORS": {"none": [0.0], **SIZES}, "TOGETHER": TOGETHER, "LINES": [IN, IN_SLICE, OUT],
            "ARRAYS": {a: {**{k: p[k] for k in ("rows", "bits", "instances", "batch")}, "device": d, "time": t}
                       for (a, p), d, t in zip(ARRAYS.items(), ("drift model of E1", "pcmlike"), (TAU, 86400.0))}}
    rep.equal("config.json: the plan as the protocol states it", [plan[k] for k in sorted(plan)],
              [c.get(k) for k in sorted(plan)])
    files = cfg["files"]
    rep.equal("SHA-256 of the files of the run against the repository", [sha256(f) for f in files], files.values())
    done, all_of = re.findall(r"instances done: (\d+) of (\d+)", log), str(sum(p["instances"] for p in ARRAYS.values()))
    rep.holds(f"log: names the run, all {all_of} instances done, ends with 'done'",
              f"E31 run {mine['run']}" in log and done[-1] == (all_of, all_of) and log.rstrip().endswith("done"))
    want = {f"{a}_{f}": (p["instances"], len(NAMES)) + s for a, p in enumerate(ARRAYS.values())
            for f, s in {**FIELDS, "loss": ()}.items()}
    want.update({f"{a}_dead": (p["instances"], 4) for a, p in enumerate(ARRAYS.values())})
    want.update({f"{a}_not_zero": (p["instances"],) for a, p in enumerate(ARRAYS.values())})
    rep.equal("records: names and shapes", sorted(want.items()), sorted((k, v.shape) for k, v in z.items()))
    for a, (name, array) in enumerate(mine["arrays"].items()):
        v, B = {f: z[f"{a}_{f}"] for f in FIELDS}, array.batch
        least = np.concatenate([v["wrong"][..., None], v["at_least"]], axis=2)
        bad = [int((v[k].sum(axis=2) != B).sum() + (v[k][..., 1:5].sum(axis=2) != v["wrong"]).sum()) for k in ("three", "four")]
        bad += [int((v["weight"] < v["wrong"] + v["at_least"].sum(axis=2)).sum()), int((v["several"] > v["events"]).sum()),
                int((v["outside"] > v["several"]).sum()), int((v["silent"][..., :3] < v["three"][..., 3:4]).sum()),
                int((v["four"][..., 3] > v["three"][..., 3]).sum()), int((np.diff(least, axis=2) > 0).sum()),
                int(((v["largest"] > 1) != (v["several"] > 0)).sum()), int(((v["largest"] > 0) != (v["events"] > 0)).sum()),
                int((v["three"][..., 4] > v["at_least"][..., 0]).sum()), int((v["four"][..., 4] > v["at_least"][..., 0]).sum()),
                int((v["three"][..., 3] > v["at_least"][..., 1]).sum()), int((v["four"][..., 3] > v["at_least"][..., 2]).sum())]
        rep.item(f"records of {name}: the outcomes add up, no count above what it is a part of", len(bad) * v["wrong"].size, sum(bad))
        rep.equal(f"records of {name}: the dead lines drawn, every instance", mine["dead"][name], z[f"{a}_dead"].tolist())
        rep.equal(f"records of {name}: the stuck cells in every case, every instance", mine["stuck"][name], v["stuck"].tolist())
        rep.equal(f"records of {name}: inputs that are not 0 on the dead line, every instance", mine["not zero"][name],
                  z[f"{a}_not_zero"].tolist())
        rep.equal(f"records of {name}: with this line dead alone, these products are wrong",
                  mine["not zero"][name], v["wrong"][:, NAMES.index(IN + ALONE)].tolist())

    rep.section("B. instances rebuilt in every case")
    for a, name in enumerate(ARRAYS):
        for k, got in mine["rebuilt"][name].items():
            bad, count, repaired = [], 0, 0
            for i, case in enumerate(NAMES):
                for f in FIELDS:
                    m, t = np.atleast_1d(got[case][f]), np.atleast_1d(z[f"{a}_{f}"][k, i])
                    count += m.size
                    bad += [f"{case}, {f}: mine {m.tolist()} / the records {t.tolist()}"] * int((m != t).sum())
                m, t = got[case]["loss"], float(z[f"{a}_loss"][k, i])
                count += 1
                bad += [f"{case}, largest loss: mine {m} / the records {t}"] * (abs(m - t) > 1e-9)
                repaired += got[case]["three"][4] if i not in OUTSIDE else 0
            e = sum(got[c]["events"] for c in NAMES)
            rep.item(f"{name}, instance {k} (dead input line {mine['dead'][name][k][0]}): {len(NAMES)} cases, {big(e)} events, "
                     f"{repaired} wrong repairs", count, len(bad), list(dict.fromkeys(bad))[:4] or None)
        got = mine["rebuilt"][name].values()
        if not got:
            rep.say(f"      no instance of {name} rebuilt")
            continue
        v = [g[c]["not_the_wrong_input"] for g in got for c in (IN, IN + ALONE)]
        n = sum(sum(g[c][k][3:5]) for g in got for c in (IN, IN + ALONE) for k in ("three", "four"))
        rep.item(f"{name}, dead input line: what is delivered wrong is W times the input without it", n, int(np.sum(v)))

    rep.section("C. the network of resistors by other routes")
    for (name, array), routes in zip(mine["arrays"].items(), mine["routes"]):
        what = "all nodes solved at once, every slice" if array.rows == 16 else "3 slices"
        rep.item(f"{name}, instance 0: 8 outputs a slice from the other side, Kirchhoff's law at every node; {what}",
                 len(routes), sum(v["apart"] > 1e-9 or v["node"] > 1e-7 for v in routes.values()),
                 f"largest difference {max(v['apart'] for v in routes.values()):.1e}, largest sum of the currents at a node "
                 f"{max(v['node'] for v in routes.values()):.1e}, a cell at the highest level carrying 1")

    rep.section("D. the failures of an input line")
    table, rows = read_csv(run / "input_lines.csv"), lines_table(mine["lines"])
    rep.equal("input_lines.csv, columns", sorted(rows[0]), sorted(table[0]))
    for a in ARRAYS:
        n = sum(t["failures"] for t in mine["lines"][a].values())
        rep.equal(f"input_lines.csv, {a}: {big(n)} failures",
                  [f"{r['input_line']}, {k}: {v}" for r in rows if r["array"] == a for k, v in r.items()],
                  [f"{r['input_line']}, {k}: {r[k]}" for r in table if r["array"] == a for k in rows[0] if k in r])
    rep.item("verdicts from the syndromes at given values of the input: one for every failure, all 7680 for some",
             sum(v[0] for v in mine["tried"].values()), sum(v[1] for v in mine["tried"].values()))
    for a in ARRAYS:
        rep.say(f"      lines dead in one slice that rule 5 repairs wrongly for some inputs, (line, slice), {a}: "
                f"{', '.join(map(str, mine['taken'][a])) or 'none'}")

    rep.section("E. errors.csv from the records")
    table, rows = read_csv(run / "errors.csv"), errors_table(z)
    rep.equal("errors.csv, columns", sorted(rows[0]), sorted(table[0]))
    groups = {"events, their shares and largest level, stuck cells, largest loss": ("events", "largest", "stuck"),
              "shares, wrong coefficients and misses with their intervals": ("wrong_share", "wrong_lo", "wrong_hi", "lo_", "hi_",
                                                                             "wrong_coefficients", "all_errors_in_A", "times_q"),
              "what uniform syndromes give, exact limits": ("expected", "delivered_wrong_hi"),
              "names and counts": ("",)}
    left = list(rows[0])
    for what, words in groups.items():
        keys = [k for k in left if any(w in k if w in ("times_q", "expected", "delivered_wrong_hi", "") else k.startswith(w)
                                       for w in words)]
        left = [k for k in left if k not in keys]
        rep.equal(f"errors.csv: {what}", [f"{r['array'][:7]}, {r['errors']}, {k}: {r[k]}" for r in rows for k in keys],
                  [f"{r['array'][:7]}, {r['errors']}, {k}: {r.get(k)}" for r in table for k in keys])

    rep.section("F. gates and log")
    gates = gates_of(z, mine["lines"])
    for g, v in gates.items():
        rep.equal(g, [True, True, True], [v, cfg["gates"].get(g), f"{g}: PASS" in log])
    rep.equal("no other gate in config.json or the log", [sorted(gates)] * 2,
              [sorted(cfg["gates"]), sorted(re.findall(r"\] (G\d_\w+): ", log))])
    for name in ("errors", "input_lines"):
        table = read_csv(run / f"{name}.csv")
        rep.equal(f"log: the table {name} as in its csv file", [list(table[0])] + [list(r.values()) for r in table],
                  log_table(log, name))

    rep.section("G. the protocol before its Record")
    definitions(rep, text.split("## Record", 1)[0], mine, z)

    rep.section("H. the Record")
    section_record(rep, text, rows, mine, gates, z, log)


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


def differences(array, k, cases, rec):
    """Entries of the records of instance k that a rebuild with the array as it is does not give."""
    got = array.rebuild(k, cases)
    return [f"{c}, {f}: {got[c][f]} against {np.asarray(rec[f][k, NAMES.index(c)]).tolist()}" for c in cases for f in FIELDS
            if np.any(np.asarray(got[c][f]) != rec[f][k, NAMES.index(c)])]


def selftest(rep, run, log_path, protocol, mine, base):
    """Plant one error at a time in a copy; `where` holds the sections of which an item must turn to FAIL."""
    kb = next(iter(mine["rebuilt"][SMALL]))
    records, at = "run/records/instances.npz", NAMES.index

    def moved(key, case, step):
        """A shift between outcomes of one rebuilt instance, undone in another one: the sums stay."""
        def change(z):
            o = z[key][:, at(case)]
            o[kb] += step
            o[len(o) // 2] -= step
        return lambda d: edit_records(d / records, change)

    def silent(z):
        c = at(f"{STUCK} 0.001")
        k = int(z["1_three"][:, c, 2].argmax())
        z["1_three"][k, c, 2:4] += [-1, 1]
        z["1_silent"][k, c, :3] += 1

    def past(z):
        z["1_past_sum"][kb, at(f"{NOISE} 0.1"), 1] += 1

    def events(z):
        z["0_events"][0, at("all together")] += 1
        z["0_events"][1, at("all together")] -= 1

    def dead(z):
        z["0_dead"][-1, 0] = (z["0_dead"][-1, 0] + 1) % 256

    def stuck(z):
        z["1_stuck"][-1, at(f"{STUCK} 0.001")] += 1
    plant = [
        ("records: a repair of the four references as rejected, the sums unchanged", "B",
         moved("1_four", f"{NOISE} 0.1", [0, -1, 1, 0, 0, 0])),
        ("records: an event moved to another instance", "B", lambda d: edit_records(d / records, events)),
        ("records: a rejected product of one instance as silent", "F", lambda d: edit_records(d / records, silent)),
        ("records: a wrong product that passes the input sum with four references", "F", lambda d: edit_records(d / records, past)),
        ("records: another dead input line in one instance", "A", lambda d: edit_records(d / records, dead)),
        ("records: a stuck cell more in one instance", "A", lambda d: edit_records(d / records, stuck)),
        ("input_lines.csv: one line dead in one slice less that rule 5 repairs wrongly", "D",
         lambda d: edit_csv(d / "run/input_lines.csv", {"array": BIG, "input_line": CLASSES[0]}, "four_wrong_repair",
                            lambda v: str(int(v) - 1))),
        ("input_lines.csv: one line open in one slice more", "D",
         lambda d: edit_csv(d / "run/input_lines.csv", {"array": SMALL, "input_line": CLASSES[4]}, "failures",
                            lambda v: str(int(v) + 1))),
        ("errors.csv: last figure of a bootstrap limit", "E",
         lambda d: edit_csv(d / "run/errors.csv", {"array": BIG, "errors": f"{OFFSET} 0.05"}, "hi_0", last_figure)),
        ("errors.csv: last figure of an exact limit", "E",
         lambda d: edit_csv(d / "run/errors.csv", {"array": SMALL, "errors": f"{OFFSET} 0.1"}, "three_delivered_wrong_hi",
                            last_figure)),
        ("errors.csv: last figure of the largest loss of a cell", "E",
         lambda d: edit_csv(d / "run/errors.csv", {"array": SMALL, "errors": f"{LINE} 0.001"}, "largest_loss_of_a_cell",
                            last_figure)),
        ("errors.csv: last figure of the wrong repairs of uniform syndromes", "E",
         lambda d: edit_csv(d / "run/errors.csv", {"array": SMALL, "errors": f"{OFFSET} 0.2"}, "three_wrong_repairs_expected",
                            last_figure)),
        ("config.json: another size of the stuck cells", "A", lambda d: swap(d / "run/config.json", "0.0001,", "0.0002,")),
        ("log: G6 as FAIL", "F", lambda d: swap(d / "log", "dead_in_some_slices: PASS", "dead_in_some_slices: FAIL")),
    ]
    for text, old, new in (("a count of the table of 256 rows", "| 37 583 | 15 042 |", "| 37 853 | 15 042 |"),
                           ("an interval of the table of 16 rows", "38.8 (35.7 to 42.1)", "38.8 (35.7 to 42.4)"),
                           ("a count of the table of the dead lines", "814 988", "814 898"),
                           ("a count of the table of every failure", "| 453 833 | 0 | 1169 |", "| 453 833 | 0 | 1196 |"),
                           ("the wrong products in the sentence on G1", "21 076 791", "21 076 719"),
                           ("a share of right products", "0.4551", "0.4515"),
                           ("the pairs given up with 256 outputs", "7.8e-5", "8.7e-5"),
                           ("the lines open behind their first row", "252 of them", "253 of them"),
                           ("the wrong repairs of uniform syndromes", "14.8", "18.4")):
        if old in protocol.read_text():
            plant.append((f"Record: {text}", "H", lambda d, old=old, new=new: swap(d / "protocol", old, new)))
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
                      f"{len(new)} items fail that did not, or with other differences, in section {', '.join(hit) or 'none'}")
            shutil.rmtree(d)
    # errors in my own model, against the records
    with np.load(run / "records" / "instances.npz") as f:
        rec = {k: f[f"1_{k}"] for k in FIELDS}
    array = mine["arrays"][SMALL]

    def differs(text, *cases, k=0):
        d = differences(array, k, cases, rec)
        rep.holds(f"planted: {text}", len(d) > 0, f"{len(d)} entries of instance {k} differ: {'; '.join(d[:2])}")
    everywhere = np.zeros((array.rows, array.rows), bool)
    array.lines = lambda c, w, r, top: tuple(v[::-1] if n == 0 else v for n, v in enumerate(with_lines(c[::-1], w[::-1], r, top)))
    differs("the driver of an input line at its far end", f"{LINE} 0.001")
    array.lines = with_lines
    array.calibrate = lambda c, w, stuck: calibrate(c, w, everywhere)
    differs("the stuck cells in the fit of their line", f"{STUCK} 0.01")
    array.calibrate = lambda c, w, stuck: calibrate(c, w, stuck) if not w[0].all() else \
        np.vstack([c[:1] - c[0].mean() + w[0, 0], calibrate(c, w, stuck)[1:]])
    differs("the offset in place of the gain for the line whose cells are all on", f"{OFFSET} 0.2", k=1)
    array.calibrate = calibrate
    array.range = (-np.inf, np.inf)
    differs("a converter without a range", f"{OFFSET} 0.2", k=1)
    array.range = (0, array.highest)
    array.pair_values = np.arange(Q) > 0
    differs("four references that accept two errors of any value", f"{NOISE} 0.1")
    array.pair_values = array.in_A
    array.weights[3, 5] = (array.weights[3, 5] + 1) % Q
    differs("one weight of the fourth reference off by one", "none")
    array.weights[3, 5] = (array.weights[3, 5] - 1) % Q


# ---------------------------------------------------------------- main
def everything(run, instances, say):
    """All that I compute without the tables of the run: the records choose the instances of the sample."""
    with np.load(run / "records" / "instances.npz") as f:
        z = {k: f[k] for k in f.files}
    arrays = {name: Array(name) for name in ARRAYS}
    mine = {"run": run.name, "arrays": arrays, "routes": [], "even": [0, 0],
            **{k: {} for k in ("rebuilt", "dead", "not zero", "stuck", "lines", "tried", "taken")}}
    for n, (name, array) in enumerate(arrays.items()):
        mine["dead"][name] = [array.dead(k) for k in range(array.instances)]
        mine["not zero"][name] = [int(np.count_nonzero(array.inputs(k)[d[0]])) for k, d in enumerate(mine["dead"][name])]
        mine["stuck"][name] = [array.stuck(k) for k in range(array.instances)]
        mine["lines"][name], tried, differ, mine["taken"][name] = input_lines(array)
        mine["tried"][name] = tried, differ
        say(f"{name}, failures of an input line")
        for j in range(0, array.rows, 2):
            kinds, error = failures(array, j)
            one, two = np.split(error[kinds < 3], 2, axis=1)
            mine["even"][0] += len(one)
            mine["even"][1] += int((one != two).any(axis=1).sum())
        mine["routes"].append(other_routes(array, 0, say))
        mine["rebuilt"][name] = {}
        for k in sample(z, n, array, instances[n]):
            mine["rebuilt"][name][k] = array.rebuild(k)
            say(f"{name}, instance {k} rebuilt")
    return {**mine, **further_runs(mine, say), **further_counts(mine)}


def main():
    ap = argparse.ArgumentParser(description="Independent check of E31 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E31/<run>")
    ap.add_argument("--instances", type=int, nargs=2, default=(4, 10), metavar=("A", "B"),
                    help="instances that I rebuild, of the array of 256 and of 16 rows")
    ap.add_argument("--selftest", action="store_true", help="plant errors in copies and show that they are found")
    ap.add_argument("--protocol", default=PROTOCOL, help="protocol to read, relative to the repository")
    ap.add_argument("--out", default=None, help="output file (default <run>/independent_check.txt)")
    a = ap.parse_args()
    run = Path(a.run).resolve()
    os.chdir(ROOT)
    run = Path(os.path.relpath(run))
    log_path = Path(f"logs/E31/E31_{run.name}.log")

    def say(s):
        print(f"  ({s})", file=sys.stderr, flush=True)
    mine = everything(run, a.instances, say)
    rep = Report()
    rep.say(f"E31 independent check of {run.name}")
    rep.say(f"(rebuilt in every case: {len(mine['rebuilt'][BIG])} of the 128 instances with 256 rows and "
            f"{len(mine['rebuilt'][SMALL])} of the 256 with 16 rows)")
    compare(rep, run, log_path, Path(a.protocol), mine)
    if a.selftest:
        base = dict(rep.failed)
        rep.section("I. planted errors, in copies")
        selftest(rep, run, log_path, Path(a.protocol), mine, base)
    line = "`independent_check.txt`): PASS on every item"
    if line in Path(a.protocol).read_text():
        rep.letter = "H"
        rep.holds("Record: the line on R3 and R4 says PASS on every item, as every other item of this check does",
                  not rep.failed, f"items that fail: {len(rep.failed)}" if rep.failed else None)
    rep.say(f"TOTAL  {rep.items - len(rep.failed)} PASS, {len(rep.failed)} FAIL")
    out = Path(a.out) if a.out else run / "independent_check.txt"
    out.write_text("\n".join(rep.lines) + "\n")
    return 1 if rep.failed else 0


if __name__ == "__main__":
    sys.exit(main())
