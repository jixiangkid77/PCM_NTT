#!/usr/bin/env python3
r"""Independent check of E31.1 (checks R3 and R4).

I wrote it from the protocol of E31.1 and, for what that takes from them, the protocols of E31 (network of
resistors, kinds of errors), E25 (devices, calibration of a line), E29, E21.1 (rule `all`) and E27 (rule 5).
From the repository I import what generates the cells, `TraceModel.instance` (src/pcm_ntt/traces.py), the
fits of src/pcm_ntt/devices.py, `conductance`, `calibration` and `deviations` of
experiments/E25/E25_measured_devices.py, and the decoders of src/pcm_ntt/decoders.py to compare mine with
them. I use none of the code of the experiment. Everything else is written here: the errors put on top, the
fit of the lines, the network of resistors node by node, the temperature, the converter, the complete
outputs, the references, the three decisions, rule 7 among them, the outcomes, the bootstrap, the exact
limits and every count. The sizes of the errors and the names of the cases come from the plan
(E31_1_config.py): the protocol names it and does not list all of them.
I run it from the top of the repository:

    python3 -B experiments/E31.1/independent/e31_1_check.py --run results/E31.1/<run> --selftest

It writes <run>/independent_check.txt: one line per item, ending in PASS or FAIL, with the numbers
compared (mine / the run), and the line `TOTAL  <n> PASS, <m> FAIL`.

What it checks:
 A. the run: config.json against the protocol, the SHA-256 of its files, the log, the shapes and sums of the
    records; for every instance the dead lines and the stuck cells;
 B. what the protocol states and its numbers by my own arithmetic: temperature, resistance of a segment,
    converter codes, what rule 7 gives up, a wrong temperature as a wrong activation energy; the generators,
    no two of which start in the same state; R0, my calibration of a line against `deviations` of E25;
 C. the network: all nodes at once for small arrays, the mirrored array for large ones, Kirchhoff's law at
    every node; for the ideal cells the largest sum of the deviations of one sign on a line, which decides
    whether any input at all is misread;
 D. my decisions against the decoders of the repository on constructed errors, and rule 7 on every pair of
    equal errors with values in A;
 E. a sample of instances rebuilt end to end and compared with every number of their records; the case of an
    input line dead in one slice rebuilt in every instance, and every such line alone at every input; the
    wrong repairs of three references found again;
 F. errors.csv from the records; G. against_E29.csv from the records of E29 and of this run;
 H. the gates, mine against config.json and the log; the tables of the log against the csv files;
 I. what the protocol expects, beside the numbers of the tables (no verdict);
 J. the Record: its tables and its sentences with my values, from the records without rounding where it
    states a difference, and every other number traced to the plan;
 K. with --selftest: errors planted in copies and in my own model, each of which must be found.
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
from pcm_ntt.decoders import Decoders  # noqa: E402
from pcm_ntt.devices import MODELS  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402

PROTOCOL = "experiments/E31.1/E31_1_protocol.md"

Q, OMEGA, POINTS, DIGITS = 7681, 5685, 256, 13
NU_MEAN, TAU = 0.06, 160.0                             # drift model of E1
SEED, INPUT_SEED, NOISE_SEED, DRIFT_SEED = 3110, 3111, 3112, 31100
CELLS, ADDED, DEAD = 0, 1, 2                           # what a generator [SEED, ., ...] draws
BOLTZMANN = 1.380649e-23 / 1.602176634e-19             # eV / K, from the constants of the SI
T_0, E_A, E_A_SPREAD = 298.15, 0.2, 0.015
SECONDS = [0.0, 3600.0, 86400.0, 2592000.0, 31536000.0]
DEVICES = {"hermes1": 10.35, "hermes2": 20.7, "pcmlike": 25.0}       # g_max in uS
OHM, STUCK = [0.35, 3.5, 35.0], [1e-4, 1e-3]
LINE = {f"line resistance {r:g} ohm": {"ohm": r} for r in OHM}
TOGETHER = {"ohm": 0.35, "stuck": 1e-5, "rise": 5.0, "known": True, "offset": 0.05, "noise": 0.05}
CASES = {"none": {}, **LINE, **{f"stuck cells {p:g}": {"stuck": p} for p in STUCK},
         "5 K warmer, common factor known": {"rise": 5.0, "known": True},
         **{f"5 K warmer, common factor at {v} K less": {"rise": 5.0, "known": True, "less": v} for v in (0.2, 0.5)},
         "30 K warmer, common factor known": {"rise": 30.0, "known": True},
         **{f"{k:g} K warmer": {"rise": k} for k in (1.0, 5.0)},
         **{f"converter offset {v}": {"offset": v} for v in (0.05, 0.1)},
         **{f"noise of every read {v}": {"noise": v} for v in (0.05, 0.1)},
         "dead output line": {"dead": "output"}, "dead input line of one slice": {"dead": "input"}, "all together": TOGETHER}
WIRES = {"none": {}, **LINE}
LARGE = {"none": {}, **{f"line resistance 0.35 ohm, cells of {g:g} uS": {"ohm": 0.35, "g_max": g} for g in (5.0, 25.0)},
         **{k: CASES[k] for k in ("1 K warmer", "5 K warmer, common factor known")}}
ALONE = {f"{name}, cells of {g:g} uS": {**v, "g_max": g} for g in (5.0, 25.0) for name, v in LINE.items()}
# name of the array: rows, bits, devices, seconds of the reads, instances, products, cases
FITTED = list(DEVICES)
PLAN = {"16 rows, 1-bit cells": (16, 1, FITTED, [0.0, 86400.0, 31536000.0], 256, 2048, CASES),
        "32 rows, 1-bit cells": (32, 1, FITTED, [0.0, 86400.0], 128, 1024, WIRES),
        "64 rows, 1-bit cells": (64, 1, FITTED, [0.0, 86400.0], 128, 1024, WIRES),
        "256 rows, 2-bit cells": (256, 2, ["drift model of E1"], [TAU], 128, 1024, LARGE),
        **{f"{n} rows, {b}-bit cells, ideal": (n, b, ["ideal cells"], [0.0], 1, 1024, ALONE)
           for b in (1, 2) for n in (16, 32, 64, 128, 256)}}
SMALL, BIG = "16 rows, 1-bit cells", "256 rows, 2-bit cells"
OUTCOMES = ["right", "repaired", "rejected", "silent", "wrong_repair", "false_alarm"]
FIELDS = {"events": (), "several": (), "outside": (), "wrong": (), "weight": (), "at_least": (3,), "stuck": (), "loss": (),
          "outcomes": (3, 6)}                          # rule all, rule 5, rule 7, by outcome
INVERSE = np.array([0] + [pow(v, Q - 2, Q) for v in range(1, Q)], np.int64)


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
        self.say(f"  {text:<100s} {int(values):>8d} values, {int(differ):>6d} differ  {'PASS' if good else 'FAIL'}")
        for e in ([] if extra is None else ([extra] if isinstance(extra, str) else extra)):
            self.say(f"      {e}")
        return good

    def equal(self, text, mine, theirs, extra=None):
        a, b = list(mine), list(theirs)
        if len(a) != len(b):
            return self.item(text, max(len(a), len(b)), max(len(a), len(b)), [f"mine {len(a)} values / the run {len(b)}"])
        bad = [(x, y) for x, y in zip(a, b) if x != y]
        shown = [f"mine {x} / the run {y}" for x, y in bad[:4]]
        extra = ([] if extra is None else ([extra] if isinstance(extra, str) else list(extra))) + shown
        return self.item(text, len(a), len(bad), extra)

    def holds(self, text, condition, extra=None):
        return self.item(text, 1, 0 if condition else 1, extra)


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest() if Path(path).is_file() else "missing"


# ---------------------------------------------------------------- the network of resistors
def resistors(g, r):
    """Every resistor of the array as (node, node, conductance). Row i holds the nodes 2 n i + j of the input
    lines and 2 n i + n + j of the output lines; -1 - j is the driver of input line j and -1 - n the ground
    behind the converters. Conductances are relative to the highest level."""
    n = len(g)
    i, j = np.divmod(np.arange(n * n), n)
    into, out = 2 * n * i + j, 2 * n * i + n + j
    wire = np.full(n * n, 1 / r)
    return (np.concatenate([into, np.where(i > 0, into - 2 * n, -1 - j), out]),
            np.concatenate([out, into, np.where(j < n - 1, out + 1, -1 - n)]),
            np.concatenate([g.ravel(), wire, wire]))


def eliminate(g, r):
    """Kirchhoff's law at every node, G v = b, with G put together from the list of resistors. The nodes of a
    row couple only to those of the rows beside it, so I eliminate the rows one by one from the last to the
    first. Returns the matrix of the first row and, for every other one from the last to the second, the
    nodes of the row before it that it couples to and its voltages for 1 at each of them."""
    n, size = len(g), 2 * len(g)
    a, b, y = resistors(g, r)
    own, rows, behind = np.zeros(n * size), [], 0.0
    for end in (a, b):
        np.add.at(own, end[end >= 0], y[end >= 0])
    inside = (a >= 0) & (b >= 0)
    a, b, y = a[inside], b[inside], y[inside]
    order = np.argsort(b // size, kind="stable")
    a, b, y = a[order], b[order], y[order]
    first = np.searchsorted(b // size, np.arange(n + 1))
    for i in range(n - 1, -1, -1):
        p, q, c = (v[first[i]:first[i + 1]] for v in (a, b, y))
        p, q, S = p - i * size, q - i * size, np.diag(own[i * size:(i + 1) * size]) - behind
        here = p >= 0
        S[p[here], q[here]] -= c[here]
        S[q[here], p[here]] -= c[here]
        if i == 0:
            return S, rows
        L = np.zeros((size, size))                          # from this row to the one before it
        L[q[~here], p[~here] + size] = -c[~here]
        used = np.nonzero(L.any(axis=0))[0]
        Z = -np.linalg.solve(S, L[:, used])
        behind = np.zeros((size, size))
        behind[np.ix_(used, used)] = -L[:, used].T @ Z
        rows.append((used, Z))


def network(g, r):
    """The current that the driver of input j alone, at 1, sends into the converter of output i."""
    S, rows = eliminate(g, r)
    v = np.linalg.solve(S, np.eye(len(S), len(g)) / r)
    T = [v[-1] / r]
    for used, Z in rows[::-1]:
        v = Z @ v[used]
        T.append(v[-1] / r)
    return np.array(T)


def kirchhoff(g, r, drivers):
    """With these drivers alone at 1: the largest sum of the currents at a node, from the voltages of all
    nodes and the list of resistors, a cell at the highest level carrying 1."""
    n, m = len(g), len(drivers)
    S, rows = eliminate(g, r)
    v = [np.linalg.solve(S, np.eye(len(S), n)[:, drivers] / r)]
    for used, Z in rows[::-1]:
        v.append(Z @ v[-1][used])
    ends = np.zeros((n + 1, m))                             # the nodes -1 - n (ground) to -1 (driver 0)
    ends[n - np.array(drivers), np.arange(m)] = 1.0
    v = np.vstack(v + [ends])
    a, b, y = resistors(g, r)
    current, total = y[:, None] * (v[a] - v[b]), np.zeros_like(v)
    np.add.at(total, a, -current)
    np.add.at(total, b, current)
    return float(np.abs(total[:-n - 1]).max())


def all_nodes(g, r):
    """Voltages of all nodes with one dense matrix, for every driver alone at 1; one column per driver."""
    n = len(g)
    a, b, y = resistors(g, r)
    G, B = np.zeros((2 * n * n, 2 * n * n)), np.zeros((2 * n * n, n))
    for p, q in ((a, b), (b, a)):
        k = p >= 0
        np.add.at(G, (p[k], p[k]), y[k])
        k = (p >= 0) & (q >= 0)
        np.add.at(G, (p[k], q[k]), -y[k])
        k = (p >= 0) & (q < 0) & (q >= -n)
        np.add.at(B, (p[k], -1 - q[k]), y[k])
    return np.linalg.solve(G, B)


# ---------------------------------------------------------------- the errors of the array
def factor(rise, energy):
    """Factor of a conductance with activation energy `energy` (eV) after a rise from 25 degrees C."""
    return np.exp(energy / BOLTZMANN * (1 / T_0 - 1 / (T_0 + rise)))


def fit(c, w, stuck, low, high, top):
    """Offset and gain of every line from the cells that are not stuck, by least squares against the target
    in parts of the highest level. A line of one level takes the gain from its cells if the level is above
    the lowest, else the offset, and the other from the population (low, high)."""
    a, b = np.empty(len(c)), np.empty(len(c))
    for i, use in enumerate(~stuck):
        x, y = w[i, use] / top, c[i, use]
        dx = x - x.mean()
        if x.min() < x.max():
            b[i] = dx @ y / (dx @ dx)
            a[i] = y.mean() - b[i] * x.mean()
        elif x[0] > 0:
            a[i], b[i] = low, (y.mean() - low) / x[0]
        else:
            a[i], b[i] = y.mean(), high - low
    return a[:, None], b[:, None]


class Array:
    """The array `name` of the plan on its device number `number`."""

    def __init__(self, name, number=0):
        self.name, self.number = name, number
        self.rows, self.bits, devices, seconds, self.instances, self.products, self.cases = PLAN[name]
        self.device = devices[number]
        self.fitted = self.device in DEVICES
        self.times = [SECONDS.index(t) for t in seconds] if self.fitted else [0]
        n, bits = self.rows, self.bits
        self.top, self.K = (1 << bits) - 1, -(-DIGITS // bits)
        root = pow(OMEGA, POINTS // n, Q)
        powers = np.array([pow(root, e, Q) for e in range(n)], np.int64)
        i = np.arange(n)
        self.W = powers[np.outer(i, i) % n]
        self.digits = [(self.W >> bits * s) & self.top for s in range(self.K)]
        self.weights = powers[-np.outer(np.arange(4), i) % n]                      # references by outputs
        self.z = self.weights[1]
        self.place = np.full(Q, -1, np.int64)
        self.place[self.z] = i
        self.in_A = np.zeros(Q, bool)
        for s in range(self.K):
            for d in range(DIGITS):
                v = pow(2, bits * s + d, Q)
                self.in_A[[v, Q - v]] = True
        self.highest = (1 << (n * self.top).bit_length()) - 1                      # code of the converter
        self.mean = E25.calibration(self.device, bits) if self.fitted else None
        self.model = TraceModel(self.W, Q, bits, 1)
        # what a planted error replaces
        self.fit, self.factor, self.ohm, self.half, self.shift = fit, factor, 1.0, self.half_a_turn, 0
        self.seeds = lambda kind, *rest: [SEED, kind, *rest]

    def g_max(self, otherwise):
        """Conductance of the highest level in uS, for cells without one the value given."""
        return DEVICES.get(self.device, otherwise)

    # ---- draws
    def inputs(self, k, time):
        rng = np.random.default_rng([INPUT_SEED, self.rows, self.number, k, time])
        return rng.integers(0, Q, (self.rows, self.products))

    def cells(self, k):
        """Conductance of every cell in parts of g_max, [time][slice], and the means of the lowest and the
        highest level, [time]."""
        if self.device == "drift model of E1":
            nu = self.model.instance(DRIFT_SEED + k)
            return [[w / self.top * TAU ** (NU_MEAN - v) for w, v in zip(self.digits, nu)]], [(0.0, 1.0)]
        if not self.fitted:
            return [[w / self.top for w in self.digits]], [(0.0, 1.0)]
        rng = np.random.default_rng(self.seeds(CELLS, self.rows, self.number, k))
        by_slice = [list(E25.conductance(MODELS[self.device], w / self.top, rng)) for w in self.digits]
        return [[c[t] for c in by_slice] for t in self.times], [(self.mean[t][0], self.mean[t][self.top]) for t in self.times]

    def draws(self, k):
        """Uniform and normal numbers of the cells and normal numbers of the lines, for every slice."""
        rng, n = np.random.default_rng(self.seeds(ADDED, self.rows, k)), self.rows
        return [(rng.random((n, n)), rng.standard_normal((n, n)), rng.standard_normal(n)) for _ in range(self.K)]

    def dead(self, k):
        """Input line j and its slice s, output line i and its slice t."""
        rng = np.random.default_rng(self.seeds(DEAD, self.rows, k))
        return [int(rng.integers(m)) for m in (self.rows, self.K, self.rows, self.K)]

    def stuck(self, k):
        """Stuck cells of instance k in every case."""
        u = np.concatenate([v[0].ravel() for v in self.draws(k)])
        share = [c.get("stuck", 0.0) for c in self.cases.values()]
        return [int(((u < p / 2) | (u > 1 - p / 2)).sum()) if p else 0 for p in share]

    # ---- the cells as the converters see them
    def levels(self, cells, ends, draws, case):
        """Level of every cell behind the errors of the case, for every slice; stuck cells; largest loss of a
        cell with a target above 0 in the wire, before the calibration. After a rise of the temperature the
        network is solved again with the warm cells; with `once` in the case what every cell sends into the
        converter only grows by its factor. With `before` in the case the lines are fitted without the wire."""
        (low, high), out, count, loss = ends, [], 0, 0.0
        r = case.get("ohm", 0.0) * self.ohm * case.get("g_max", self.g_max(0.0)) * 1e-6
        p, rise = case.get("stuck", 0.0), case.get("rise", 0.0)
        for g, w, (u, z, _) in zip(cells, self.digits, draws):
            g, down, up = g.copy(), u < p / 2, u > 1 - p / 2
            g[down], g[up] = low, high
            count += int((down | up).sum())
            c = g
            if r:
                c, on = network(g, r), (w > 0) & (g > 0)
                loss = max(loss, float((1 - c[on] / g[on]).max(initial=0)))
            a, b = self.fit(g if case.get("before") else c, w, down | up, low, high, self.top)
            if rise:
                f = self.factor(rise, E_A + E_A_SPREAD * z)
                c = network(g * f, r) if r and not case.get("once") else c * f
                if case.get("known"):                       # the converter may take the temperature for too low
                    c = c / self.factor(rise - case.get("less", 0.0), E_A)
            out.append((c - a) / b * self.top)
        return out, count, loss

    # ---- one instance
    def setting(self, k, t):
        """Inputs, their digits, the exact sums and the exact outputs of instance k at the time t."""
        x = self.inputs(k, t)
        bits = [((x >> d) & 1).astype(float) for d in range(DIGITS)]
        exact = [[np.rint(w.astype(float) @ b).astype(np.int64) for w in self.digits] for b in bits]
        return x, bits, exact, self.W @ x % Q

    def rebuild(self, k, only=None, cases=None):
        """The records of instance k, {(time, case): fields}, for the cases named in `only`; the number of a
        case in the seed of the noise is its place among the cases of the array, counted from 0."""
        cases = self.cases if cases is None else cases
        cells, ends = self.cells(k)
        draws, dead, out = self.draws(k), self.dead(k), {}
        dead[1], dead[3] = (dead[1] + self.shift) % self.K, (dead[3] + self.shift) % self.K
        for t in range(len(self.times)):
            x, bits, exact, true = self.setting(k, t)
            for number, (name, case) in enumerate(cases.items()):
                if only is not None and name not in only:
                    continue
                levels, stuck, loss = self.levels(cells[t], ends[t], draws, case)
                noise = np.random.default_rng([NOISE_SEED, self.rows, self.number, k, t, number])
                y, tally = self.convert(levels, bits, exact, draws, noise, case, dead)
                out[t, name] = {**tally, **self.check(y, x, true), "stuck": stuck, "loss": loss}
        return out

    def convert(self, levels, bits, exact, draws, noise, case, dead):
        """The outputs mod q from the codes of the converters, and the events."""
        j, s_in, i, s_out = dead
        tally = dict(events=0, several=0, outside=0)
        y = np.zeros(bits[0].shape, np.int64)
        for d, b in enumerate(bits):
            for s, c in enumerate(levels):
                want, seen = exact[d][s], b
                if case.get("dead") == "input" and s == s_in:     # the line itself gives no event
                    seen = b.copy()
                    seen[j] = 0
                    want = want - np.outer(self.digits[s][:, j], b[j]).astype(np.int64)
                current = c @ seen
                if "offset" in case:
                    current += case["offset"] * draws[s][2][:, None]
                if "noise" in case:
                    current += case["noise"] * noise.standard_normal(current.shape)
                if case.get("dead") == "output" and s == s_out:
                    current[i] = 0.0
                code = np.clip(np.rint(current), 0, self.highest).astype(np.int64)
                off = (code - want)[code != want]
                tally["events"] += off.size
                tally["several"] += int((np.abs(off) > 1).sum())
                tally["outside"] += int((~self.in_A[off * pow(2, self.bits * s + d, Q) % Q]).sum())
                y += code << self.bits * s + d
        return y % Q, tally

    # ---- the references
    def two_errors(self, S):
        """Places and values of two errors from four syndromes: S_(r+2) - A S_(r+1) + B S_r = 0 has the two
        places as the roots of z^2 - A z + B; I try every place of the outputs."""
        det = (S[1] * S[1] - S[0] * S[2]) % Q
        A = (S[1] * S[2] - S[0] * S[3]) % Q * INVERSE[det] % Q
        B = (S[2] * S[2] - S[1] * S[3]) % Q * INVERSE[det] % Q
        zero = (self.z[:, None] * ((self.z[:, None] - A) % Q) + B) % Q == 0
        good = (det != 0) & (zero.sum(axis=0) == 2)
        i = np.argmax(zero, axis=0)
        j = self.rows - 1 - np.argmax(zero[::-1], axis=0)
        v = (S[1] - self.z[i] * S[0]) % Q * INVERSE[(self.z[j] - self.z[i]) % Q] % Q
        return good, i, j, (S[0] - v) % Q, v

    def half_a_turn(self, i, j, a, b):
        """The pairs that rule 7 rejects: equal errors at two outputs i and i + n/2."""
        return (j - i == self.rows // 2) & (a == b)

    def decisions(self, S):
        """Verdict (0 clean, 1 repaired, 2 rejected) and what is taken out, two places and two values, of
        rule all, rule 5 and rule 7."""
        S = S.astype(np.int64)
        t = S[1] * INVERSE[S[0]] % Q
        at, power, agree, out = self.place[t], [S[0]], S[0] != 0, []
        for r in range(1, 4):
            power.append(power[-1] * t % Q)
        one = [agree & (at >= 0) & np.all([power[r] == S[r] for r in range(1, m)], axis=0) for m in (3, 4)]
        nothing = np.zeros_like(at)
        for m, single in zip((3, 4), one):
            verdict = np.where(~S[:m].any(axis=0), 0, np.where(single, 1, 2))
            out.append((verdict, np.stack([at, nothing]), np.stack([np.where(single, S[0], 0), nothing])))
        verdict, where, value = (v.copy() for v in out[1])
        rest = np.nonzero(verdict == 2)[0]
        good, i, j, a, b = self.two_errors(S[:, rest])
        good &= self.in_A[a] & self.in_A[b]
        half = good & self.half(i, j, a, b)
        five = []
        for keep in (good, good & ~half):
            v, p, e = verdict.copy(), where.copy(), value.copy()
            c = rest[keep]
            v[c], p[:, c], e[:, c] = 1, np.stack([i[keep], j[keep]]), np.stack([a[keep], b[keep]])
            five.append((v, p, e))
        return [out[0]] + five

    def verdicts(self, y, x, true):
        """For every decision which products have which outcome, in the order of OUTCOMES."""
        wrong, columns, out = (y != true).any(axis=0), np.arange(x.shape[1]), []
        S = (self.weights @ y - self.rows * x[:4]) % Q
        for verdict, where, value in self.decisions(S):
            z, taken = y.copy(), verdict == 1
            for p, v in zip(where, value):
                np.add.at(z, (p[taken], columns[taken]), -v[taken])
            right = (z % Q == true).all(axis=0)
            out.append([~wrong & (verdict == 0), wrong & taken & right, wrong & (verdict == 2), wrong & (verdict == 0),
                        wrong & taken & ~right, ~wrong & (verdict != 0)])
        return out

    def check(self, y, x, true):
        """Counts of the outputs y against the true ones."""
        weight = np.count_nonzero(y != true, axis=0)
        return dict(wrong=int((weight > 0).sum()), weight=int(weight.sum()), at_least=[int((weight >= m).sum()) for m in (3, 4, 5)],
                    outcomes=[[int(v.sum()) for v in o] for o in self.verdicts(y, x, true)])


# ---------------------------------------------------------------- the network and the decisions by other routes
def other_routes(say):
    """(array, slice, r): differences of `network` from another solution and the largest sum of currents at a
    node. Up to 32 rows the other solution takes all nodes at once, from 64 rows on it is the mirrored
    array, whose drivers sit at the ends of the output lines: the current from driver j into converter i is
    the one from converter i, held at 1, into driver j."""
    out = []
    for name, number in [(SMALL, m) for m in range(3)] + [("32 rows, 1-bit cells", 1), ("64 rows, 1-bit cells", 2), (BIG, 0)]:
        array = Array(name, number)
        cells, _ = array.cells(0)
        for case in {"ohm": 35.0, "g_max": array.g_max(25.0)}, {"ohm": 0.35, "g_max": array.g_max(5.0)}:
            r = case["ohm"] * case["g_max"] * 1e-6
            for s in range(array.K) if array.rows == 16 else (0,) if array.rows == 256 else (0, array.K - 1):
                g = cells[0][s]
                T, n = network(g, r), len(g)
                if n <= 32:
                    v = all_nodes(g, r)
                    other = v[2 * n * np.arange(n) + 2 * n - 1] / r
                else:
                    other = network(g[::-1, ::-1].T, r)[::-1, ::-1].T
                out.append((name, r, float(np.abs(T - other).max()), kirchhoff(g, r, [0, n // 2, n - 1])))
        say(f"network of {name}, {array.device}")
    return out


def constructed(array, seed=31131):
    """Errors of the outputs, one column each, and their kind: 2 for equal errors with values in A half a turn
    apart, 1 for equal errors at two other outputs, 0 for single errors, pairs, triples and four errors."""
    rng, n = np.random.default_rng(seed), array.rows
    A, blocks, kinds = np.nonzero(array.in_A)[0], [], []
    i, j = np.triu_indices(n, 1)
    if n > 64:                                              # every pair half a turn apart, some of the others
        keep = (j - i == n // 2) | (rng.random(len(i)) < 0.02)
        i, j = i[keep], j[keep]

    def add(places, values, kind):
        e = np.zeros((n, places.shape[1]), np.int64)
        e[places, np.arange(places.shape[1])] = values
        blocks.append(e)
        kinds.append(np.broadcast_to(kind, e.shape[1]))
    add(np.repeat([i, j], len(A), axis=1), np.tile(A, (2, len(i))), np.repeat(1 + (j - i == n // 2), len(A)))
    for m, values in ((1, np.arange(1, Q)), (2, A), (2, np.arange(1, Q)), (3, A), (3, np.arange(1, Q)), (4, A)):
        add(np.argsort(rng.random((n, 3000)), axis=0)[:m], rng.choice(values, (m, 3000)), 0)
    return np.hstack(blocks), np.concatenate(kinds)


def against_the_repository(array):
    """My three decisions on constructed errors against the decoders of the repository: the errors, the
    decisions that differ (rule all, rule 5, and rule 7 as rule 5 with a rejection where s1 = s3 = 0); of the
    equal pairs half a turn apart and of the others how many there are, how many rule 5 and rule 7 repair."""
    e, kind = constructed(array)
    S = array.weights @ e % Q
    theirs = Decoders(array.rows, Q, pow(OMEGA, POINTS // array.rows, Q))
    mine, differ = array.decisions(S), []
    others = [theirs.decide(S[:3]), theirs.decide(S, two="peterson", allowed_two=array.in_A)]
    v, p, c = (x.copy() for x in others[1])
    v[(v == 1) & (S[1] == 0) & (S[3] == 0)] = 2
    for one, other in zip(mine, others + [(v, p, c)]):
        taken = np.zeros((2, *e.shape), np.int64)
        for f, (verdict, where, value) in zip(taken, (one, other)):
            for w, x in zip(where, value):
                k = np.nonzero((verdict == 1) & (x != 0))[0]
                f[w[k], k] += x[k]
        differ.append(int(((one[0] != other[0]) | (taken[0] != taken[1]).any(axis=0)).sum()))
    pairs = {m: [int((kind == m).sum())] + [int((mine[r][0][kind == m] == 1).sum()) for r in (1, 2)] for m in (2, 1)}
    return dict(errors=e.shape[1], differ=differ, half=pairs[2], others=pairs[1])


def every_single_error(array):
    """Every error of one coefficient: how many, and those that one of the three decisions does not repair."""
    e = np.zeros((array.rows, array.rows * (Q - 1)), np.int64)
    e[np.repeat(np.arange(array.rows), Q - 1), np.arange(e.shape[1])] = np.tile(np.arange(1, Q), array.rows)
    zero = np.zeros((array.rows, e.shape[1]), np.int64)
    lost = [~o[1] for o in array.verdicts(e, zero, zero)]
    return e.shape[1], int(sum(v.sum() for v in lost))


def lost_inputs(z):
    """The case of an input line that is dead in one slice, for every instance and time of the array of 16
    rows. For every device, time and decision: the products to which the lost input adds something, by
    outcome, and those to which it adds nothing that are not delivered right; besides, the outcomes that
    differ from the records."""
    case = "dead input line of one slice"
    out = dict(adds=np.zeros((3, 3, 3, 6), np.int64), short=np.zeros((3, 3, 3), np.int64), nothing=np.zeros((3, 3), np.int64),
               differ=0)
    for m in arrays_of(SMALL):
        array = Array(SMALL, m)
        for k in range(array.instances):
            (cells, ends), draws, dead = array.cells(k), array.draws(k), array.dead(k)
            for t in range(len(array.times)):
                x, bits, exact, true = array.setting(k, t)
                levels, _, _ = array.levels(cells[t], ends[t], draws, {})
                y, _ = array.convert(levels, bits, exact, draws, None, CASES[case], dead)
                adds = (x[dead[0]] != 0) & array.digits[dead[1]][:, dead[0]].any()
                o = np.array(array.verdicts(y, x, true))                                 # decision, outcome, product
                out["adds"][m, t] += (o & adds).sum(axis=2)
                out["short"][m, t] += (~(o[:, 0] | o[:, 1]) & ~adds).sum(axis=1)
                out["nothing"][m, t] += int((~adds).sum())
                out["differ"] += int((o.sum(axis=2) != z[SMALL, m]["outcomes"][k, t, cases_of(SMALL).index(case)]).sum())
    return out


def fitted_before_the_wire():
    """35 ohm on the first four instances of every device at 16 rows: events of all times with every
    line fitted behind the wire, as in the run, without the wire, and with no wire at all."""
    size, out = LINE["line resistance 35 ohm"], []
    for m in arrays_of(SMALL):
        array = Array(SMALL, m)
        got = [array.rebuild(k, None, {"behind": size, "before": {**size, "before": True}, "none": {}}) for k in range(4)]
        out.append([sum(v["events"] for g in got for (_, c), v in g.items() if c == name) for name in ("behind", "before", "none")])
    return out


def one_sign():
    """The wire alone, up to 128 rows, 0.35 and 3.5 ohm: the largest sum of the deviations of one sign on a line,
    in levels, behind the calibration, for every array and case; and whether the input made of the cells of
    that sign, with everything else 0, is misread. An input digit is 0 or 1, so no input can add up to more."""
    out = {}
    for name in list(PLAN)[4:]:
        array = Array(name)
        if array.rows > 128:
            continue
        cells, ends = array.cells(0)
        for case in [c for c in ALONE if "35 ohm" not in c or "0.35" in c]:
            levels, _, _ = array.levels(cells[0], ends[0], array.draws(0), ALONE[case])
            largest, against = -1.0, None
            for c, w in zip(levels, array.digits):
                for sign in (1, -1):
                    d = np.maximum(sign * (c - w), 0.0)
                    i = int(d.sum(axis=1).argmax())
                    if d[i].sum() > largest:
                        largest, against = float(d[i].sum()), (d[i] > 0).astype(np.int64)
            x = against[:, None]
            bits = [((x >> d) & 1).astype(float) for d in range(DIGITS)]
            exact = [[np.rint(w.astype(float) @ b).astype(np.int64) for w in array.digits] for b in bits]
            y, _ = array.convert(levels, bits, exact, array.draws(0), None, {}, array.dead(0))
            out[array.rows, array.bits, case] = largest, bool((y != array.W @ x % Q).any())
    return out


def one_slice(array):
    """Every input line that is dead in one slice, for every value of its input from 1 to 7680, nothing else
    wrong: how many of these lines have weights in another slice too, as E31 counts them (line 0 has its
    weights in one slice), and how many of the products each decision repairs, line 0 included."""
    count, repaired = 0, np.zeros(3, np.int64)
    zero = np.zeros((array.rows, Q - 1), np.int64)
    for j in range(array.rows):
        for s, w in enumerate(array.digits):
            if w[:, j].any():
                count += sum(bool(v[:, j].any()) for v in array.digits) > 1
                e = -np.outer(w[:, j] << array.bits * s, np.arange(1, Q)) % Q
                repaired += [int((o[1] | o[4]).sum()) for o in array.verdicts(e, zero, zero)]
    return count, repaired.tolist()


def wrong_repairs(z):
    """The wrong repairs of three references: how many the records count, how many of them I find again and
    in how many cases each product comes back."""
    counted, found, products = 0, 0, {}
    for (name, m), v in z.items():
        for k, t in sorted({(int(i), int(j)) for i, j, _ in zip(*np.nonzero(v["outcomes"][..., 0, 4]))}):
            array = Array(name, m)
            (cells, ends), draws, (x, bits, exact, true) = array.cells(k), array.draws(k), array.setting(k, t)
            for c, (case, size) in enumerate(array.cases.items()):
                if v["outcomes"][k, t, c, 0, 4]:
                    levels, _, _ = array.levels(cells[t], ends[t], draws, size)
                    noise = np.random.default_rng([NOISE_SEED, array.rows, m, k, t, c])
                    y, _ = array.convert(levels, bits, exact, draws, noise, size, array.dead(k))
                    at = np.nonzero(array.verdicts(y, x, true)[0][4])[0].tolist()
                    counted, found = counted + int(v["outcomes"][k, t, c, 0, 4]), found + len(at)
                    for p in at:
                        products[name, m, k, t, p] = products.get((name, m, k, t, p), 0) + 1
    return counted, found, products


# ---------------------------------------------------------------- intervals
def bootstrap(num, den):
    """Ratio of two sums with the 2.5 % and 97.5 % points of 4000 draws of the instances."""
    pick = np.random.default_rng(1).integers(0, len(num), (4000, len(num)))
    below = den[pick].sum(axis=1)
    b = np.sort(num[pick].sum(axis=1) / np.where(below > 0, below, 1))
    at = [0.025 * 3999, 0.975 * 3999]
    return [num.sum() / den.sum()] + [b[int(p)] + (p - int(p)) * (b[int(p) + 1] - b[int(p)]) for p in at]


def tail(k, n, p):
    """Probability of at most k of n at the rate p, added up from the largest term."""
    i = np.arange(max(0, k - 80 - int(40 * math.sqrt(k))), k + 1)
    ways = np.array([math.lgamma(n + 1) - math.lgamma(m + 1) - math.lgamma(n - m + 1) for m in i.tolist()])
    return float(np.exp(ways + i * math.log(p) + (n - i) * math.log1p(-p)).sum())


def upper(k, n):
    """Exact upper limit of k in n: 2.5 % in the tail, for k = 0 the one-sided 95 % limit."""
    if k == 0:
        return -math.expm1(math.log(0.05) / n)
    if k == n:
        return 1.0
    lo, hi = k / n, 1.0
    for _ in range(60):
        p = (lo + hi) / 2
        lo, hi = (p, hi) if tail(k, n, p) > 0.025 else (lo, p)
    return (lo + hi) / 2


# ---------------------------------------------------------------- the records
def cases_of(name):
    return list(PLAN[name][6])


def arrays_of(name):
    return range(len(PLAN[name][2]))


def agreement(z):
    """Relations between the numbers of a record: values compared and values that break one."""
    o, w, least = z["outcomes"], z["wrong"], z["at_least"]
    bad = [(o.sum(axis=-1) != z["products"]).sum(), (o[..., 1:5].sum(axis=-1) != w[..., None]).sum(),
           (z["weight"] < w + least.sum(axis=-1)).sum(), (least[..., 0] > w).sum(), (np.diff(least, axis=-1) > 0).sum(),
           (z["several"] > z["events"]).sum(), (z["outside"] > z["several"]).sum(),
           (o[..., 0, 4] > least[..., 0]).sum(), (o[..., 1:, 4] > least[..., 0, None]).sum(),
           (o[..., 0, 3] > least[..., 1]).sum(), (o[..., 1:, 3] > least[..., 2, None]).sum(),
           (o[..., 1, 1] < o[..., 0, 1]).sum(),                                   # rule 5 repairs what rule all does
           (o[..., 2, 1] > o[..., 1, 1]).sum(), (o[..., 2, 4] > o[..., 1, 4]).sum(),   # rule 7 takes no more than rule 5
           (o[..., 2, 3] != o[..., 1, 3]).sum(), (o[..., 2, 0] != o[..., 1, 0]).sum()]
    return len(bad) * w.size, int(sum(bad))


def differences(array, got, z, k):
    """Values compared and what differs between a rebuilt instance and its records."""
    count, bad, names = 0, [], list(array.cases)
    for (t, case), mine in got.items():
        for f in FIELDS:
            a, b = np.atleast_1d(mine[f]), np.atleast_1d(z[f][k, t, names.index(case)])
            count += a.size
            apart = np.abs(a - b) > (1e-9 if f == "loss" else 0)
            bad += [f"time {t}, {case}, {f}: mine {a.tolist()} / the records {b.tolist()}"] * int(apart.sum())
    return count, bad


def sample(z, name, number, count):
    """Instances that I rebuild: the first, that with most wrong repairs, that with most stuck cells in `all
    together`, the one where rules 5 and 7 differ most, the last, others between."""
    o, chosen = z[name, number]["outcomes"], [0]
    if name == SMALL:
        chosen += [int(o[..., 4].sum(axis=(1, 2, 3)).argmax()), int(z[name, number]["stuck"][:, 0, -1].argmax())]
    chosen += [int(np.abs(o[..., 1, 1] - o[..., 2, 1]).sum(axis=(1, 2)).argmax()), len(o) - 1, 1, *range(2, len(o))]
    return list(dict.fromkeys(chosen))[:count]


# ---------------------------------------------------------------- the protocol's own numbers
def squeeze(s):
    return re.sub(r"\s+", " ", s)


def arithmetic(rep, text):
    """Temperature, resistances, codes and what rule 7 gives up, by my own arithmetic."""
    flat = squeeze(text)
    slope = E_A / (BOLTZMANN * T_0 ** 2)
    one = factor(1.0, E_A) - 1
    rep.holds("the factor of E_a = 0.2 eV grows by 2.6 % per kelvin at 25 degrees C",
              f"{100 * slope:.1f}" == f"{100 * one:.1f}" == "2.6" and "a gain error of 2.6 %" in flat,
              f"E_a / (k_B T_0^2) = {100 * slope:.3f} % per kelvin, the factor of 1 K {1 + one:.5f}, of 5 K "
              f"{factor(5.0, E_A):.4f}, of 30 K {factor(30.0, E_A):.4f}")
    spread = {k: float(np.log(factor(k, E_A + E_A_SPREAD) / factor(k, E_A))) for k in (1.0, 5.0, 30.0)}
    z = np.random.default_rng(31130).standard_normal(400000)
    drawn = {k: float((factor(k, E_A + E_A_SPREAD * z) / factor(k, E_A)).std()) for k in spread}
    rep.holds("the spread that 0.015 eV leaves between the cells once the factor of 0.2 eV is taken out",
              all(abs(drawn[k] / spread[k] - 1) < 0.02 for k in spread),
              "; ".join(f"{k:g} K {100 * spread[k]:.3g} % (drawn {100 * drawn[k]:.3g} %)" for k in spread))
    rep.equal("r = R g_max: g_max of the fitted devices in the protocol and in the fits", [f"{v:g}" for v in DEVICES.values()],
              re.findall(r"[\d.]+", re.search(r"g_max of the device is ([\d., and]+) uS", flat).group(1)),
              "; ".join(f"{d} r = {', '.join(f'{r * MODELS[d].g_max_uS * 1e-6:.3g}' for r in OHM)}" for d in DEVICES) +
              f"; cells of 5 and 25 uS at 0.35 ohm {0.35 * 5e-6:.3g} and {0.35 * 25e-6:.3g}")
    rep.equal("g_max of the fits themselves", [MODELS[d].g_max_uS for d in DEVICES], DEVICES.values())
    codes = {n: (1 << (n * ((1 << b) - 1)).bit_length()) - 1 for n, b in ((16, 1), (32, 1), (64, 1), (256, 2))}
    said = (f"codes up to 2^b - 1, b the number of bits of rows times the highest level of a cell: {codes[16]}, {codes[32]} and "
            f"{codes[64]} with 16, 32 and 64 rows of 1-bit cells, {codes[256]} with 256 rows of 2-bit cells")
    rep.holds("highest codes of the converters", said in flat, f"mine: {said}")
    more = 16 * (factor(1.0, E_A) - 1)
    rep.holds("1 K adds up to 0.42 of a level to a line of 16 rows", f"{more:.2f}" == "0.42" and "up to 0.42 of a level" in flat,
              f"{more:.4f} of a level with all 16 cells at the highest level; a wrong code needs half a level, so cells that do "
              f"not deviate give no event at 1 K up to {int(0.5 / (factor(1.0, E_A) - 1))} rows")
    left = {v: factor(5.0, E_A) / factor(5.0 - v, E_A) - 1 for v in (0.2, 0.5)}
    low = {v: 100 * (1 - math.log(factor(5.0 - v, E_A)) / math.log(factor(5.0, 1.0)) / E_A) for v in left}
    rep.holds("the factors of 0.2 K and 0.5 K less at a rise of 5 K, as a mean activation energy taken too low",
              f"with a mean activation energy taken {low[0.2]:.1f} % and {low[0.5]:.1f} % too low" in flat and
              all(abs(factor(5.0, E_A * (1 - low[v] / 100)) / factor(5.0 - v, E_A) - 1) < 1e-12 for v in low),
              f"{low[0.2]:.3f} % and {low[0.5]:.3f} %")
    rep.say(f"      a factor taken at 0.2 and 0.5 K less leaves {100 * left[0.2]:.2f} and {100 * left[0.5]:.2f} % of gain at 5 K, "
            f"{16 * left[0.2]:.3f} and {16 * left[0.5]:.3f} of a level with 16 rows")
    lost = {n: n // 2 * 50 / (n * (Q - 1) + n * (n - 1) // 2 * 2500) for n in (16, 32, 64, 128, 256)}
    rep.holds("rule 7 takes fewer uniform syndromes than rule 5 by less than 0.2 %", max(lost.values()) < 0.002,
              ", ".join(f"{100 * v:.2g} % with {n} rows" for n, v in lost.items()))


STATED = {
    "the generators of the cells": "`default_rng([3110, 0, rows, device, k])`, slice by slice, the same cells at every time",
    "the generators of the added errors": "the same draws in every case, at every time and on every device (`default_rng([3110, "
                                          "1, rows, k])`",
    "the generators of the dead lines": "`default_rng([3110, 2, rows, k])`: j, s, i, t in this order",
    "the number of a case in the seed of the noise": "`case` the place of the case among those of its array in `errors.csv`, "
                                                     "counted from 0",
    "the number of a device where there is one alone": "0 for the drift model and the ideal cells",
    "the temperature behind a wire": "with a line resistance the network is solved again with the warmer conductances",
    "which array has which cases":
        "every case on 16 rows; no added error and the three line resistances on 32 and 64 rows; no added error, 0.35 ohm, 1 K, "
        "and 5 K with the common factor known on 256 rows; the three line resistances on the ideal cells",
    "the sizes of the stuck cells": "1e-4 and 1e-3 stuck cells",
    "the sizes of the offset and the noise": "0.05 and 0.1 levels of offset and of noise",
    "the rises of the temperature":
        "1 K and 5 K warmer; 5 K and 30 K with the common factor known, 5 K with the common factor at 0.2 K and at 0.5 K less",
    "what the largest loss of a cell is": "`largest_loss_of_a_cell` before the calibration",
    "what an interval of the ideal cells is": "with the one instance of the ideal cells the interval is the value itself"}


def definitions(rep, text):
    """What a rebuild needs and the protocol, before its Record, does not say in these words."""
    flat = squeeze(text.split("## Record", 1)[0])
    missing = [f"{k}; what the run does: {v}" for k, v in STATED.items() if v not in flat]
    rep.item("the protocol states what a rebuild needs", len(STATED), len(missing), missing or None)


def calibration_of_the_repository():
    """R0: the largest difference of my levels without an added error from `deviations` of E25, in levels, for
    three instances of every fitted device, 16, 32 and 64 rows, every time; cells compared."""
    worst, count = 0.0, 0
    for name in list(PLAN)[:3]:
        for m in arrays_of(name):
            array = Array(name, m)
            for k in (0, 1, array.instances - 1):
                rng = np.random.default_rng(array.seeds(CELLS, array.rows, m, k))
                theirs = E25.deviations(array.model, array.device, 1, array.mean, rng, "two-point, per line",
                                        np.random.default_rng(0))
                cells, ends = array.cells(k)
                for i, t in enumerate(array.times):
                    mine, _, _ = array.levels(cells[i], ends[i], array.draws(k), {})
                    for a, w, d in zip(mine, array.digits, theirs[t]):
                        worst, count = max(worst, float(np.abs(a - w - d).max())), count + d.size
    return worst, count


def generators():
    """How many generators the arrays with random errors draw from, and how many of them start in the state of
    another one."""
    lists = [[DRIFT_SEED + k] for k in range(PLAN[BIG][4])]
    for rows, _, devices, seconds, instances, _, cases in list(PLAN.values())[:4]:
        noisy = [c for c, v in enumerate(cases.values()) if "noise" in v]
        for k in range(instances):
            lists += [[SEED, kind, rows, k] for kind in (ADDED, DEAD)]              # the same on every device
            for m, device in enumerate(devices):
                lists += [[SEED, CELLS, rows, m, k]] if device in DEVICES else []
                for t in range(len(seconds)):
                    lists += [[INPUT_SEED, rows, m, k, t]] + [[NOISE_SEED, rows, m, k, t, c] for c in noisy]
    states = {tuple(np.random.SeedSequence(v).generate_state(4).tolist()) for v in lists}
    return len(lists), len(lists) - len(states)


def generators_of_the_first_run():
    """How many of its seed lists, [3110, rows, device, k] for the cells and [3110, rows, k, 1 or 2] for what is
    added, started two generators."""
    lists = []
    for rows, _, devices, _, instances, _, _ in list(PLAN.values())[:4]:
        lists += [(SEED, rows, m, k) for m, d in enumerate(devices) if d in DEVICES for k in range(instances)]
        lists += [(SEED, rows, k, kind) for kind in (ADDED, DEAD) for k in range(instances)]
    return sum(lists.count(v) == 2 for v in {w for w in lists if w[3] in (ADDED, DEAD)}), (SEED, 16, 1, 1) in lists


def grouped(n):
    """An integer as the Records write it: groups of three from 10 000 on."""
    return f"{int(n):,}".replace(",", " ") if abs(int(n)) >= 10000 else str(int(n))


def log_table(log, name):
    """Cells of a table of the log, header first."""
    body = [re.sub(r"^\[[^\]]*\] ", "", ln) for ln in log.splitlines()]
    out = []
    for ln in body[body.index(name) + 1:] if name in body else []:
        if not ln.startswith("  "):
            break
        out.append(re.split(r"\s{2,}", ln.strip()))
    return out


# ---------------------------------------------------------------- the tables
def record_key(name, number, field):
    return f"{list(PLAN).index(name)}_{number}_{field}"


def load(run):
    """The records, {(array, device): fields}, with the products of an instance."""
    with np.load(run / "records" / "instances.npz") as f:
        z = {k: f[k] for k in f.files}
    return {(name, m): {**{f: z[record_key(name, m, f)] for f in [*FIELDS, "dead"]}, "products": PLAN[name][5], "entries": len(z)}
            for name in PLAN for m in arrays_of(name)}


def errors_table(z):
    rows = []
    for (name, m), v in z.items():
        n, _, devices, seconds, instances, batch, cases = PLAN[name]
        total = np.full(instances, instances * batch // instances)
        taken = [n * (Q - 1) / Q ** 3] + [(n * (Q - 1) + n * (n - 1) // 2 * 50 ** 2) / Q ** 4] * 2
        for t, time in enumerate(seconds):
            for c, case in enumerate(cases):
                w, products = {f: v[f][:, t, c] for f in FIELDS}, instances * batch
                events, wrong = int(w["events"].sum()), int(w["wrong"].sum())
                s = bootstrap(w["wrong"], total)
                r = {"array": name, "device": devices[m], "time_s": f"{time:g}", "errors": case, "products": products,
                     "events_per_product": f"{events / products:.4g}",
                     **{f"events_{k}": f"{w[f].sum() / events:.4g}" if events else "0"
                        for k, f in (("over_one_level", "several"), ("outside_A", "outside"))},
                     "stuck_cells": int(w["stuck"].sum()), "largest_loss_of_a_cell": f"{w['loss'].max():.3g}",
                     "wrong_products": wrong, "wrong_share": f"{s[0]:.4g}", "wrong_lo": f"{s[1]:.4g}", "wrong_hi": f"{s[2]:.4g}",
                     "wrong_coefficients": f"{w['weight'].sum() / wrong:.3g}" if wrong else "0"}
                for i, rule in enumerate(("three", "rule_5", "rule_7")):
                    o = w["outcomes"][:, i]
                    s, sums = bootstrap(o[:, :2].sum(axis=1), total), dict(zip(OUTCOMES, o.sum(axis=0).tolist()))
                    r.update({f"{rule}_{k}": sums[k] for k in OUTCOMES[1:]})
                    r.update({f"{rule}_delivered_right": f"{s[0]:.4f}", f"{rule}_right_lo": f"{s[1]:.4f}",
                              f"{rule}_right_hi": f"{s[2]:.4f}",
                              f"{rule}_delivered_wrong_hi": f"{upper(sums['silent'] + sums['wrong_repair'], products):.3g}",
                              f"{rule}_wrong_repairs_uniform": f"{w['at_least'][:, 0].sum() * taken[i]:.3g}"})
                rows.append({k: str(x) for k, x in r.items()})
    return rows


def records_of_e29():
    """Events and wrong sub-transforms of 16 points in E29, calibration of every line: {device: (instances,
    times of E25, 2)}, and the products behind each number."""
    run = sorted(p for p in Path("results/E29").iterdir() if not p.name.endswith("_smoke"))[-1]
    with np.load(run / "records" / "instances.npz") as f:
        z = {d: np.array([[f[f"{d}_1_16_{k:03d}__{v}"] for v in ("events", "erroneous_blocks")] for k in range(64)])
             for d in FITTED}
    return {d: v.transpose(0, 2, 1) for d, v in z.items()}, 2 * 16 * 1024, read_csv(run / "system.csv")


TIMES = ["0", "1 day", "1 year"]


def e29_shares(e29):
    """Events per sub-transform and share of wrong ones, {(device, time of this run)}."""
    z, products, _ = e29
    return {(d, t): (z[d][:, i] / products).mean(axis=0).tolist() for d in FITTED for t, i in enumerate((0, 2, 4))}


def against_e29(z, e29):
    rows, theirs = [], e29_shares(e29)
    for m, d in enumerate(FITTED):
        v, batch = z[SMALL, m], PLAN[SMALL][5]
        for t, time in enumerate(TIMES):
            s = bootstrap(v["wrong"][:, t, 0], np.full(len(v["wrong"]), batch))
            events, wrong = theirs[d, t]
            rows.append({"device": d, "time": time, "wrong_share": f"{s[0]:.4g}", "lo": f"{s[1]:.4g}", "hi": f"{s[2]:.4g}",
                         "wrong_share_E29": f"{wrong:.4g}", "events_per_product": f"{v['events'][:, t, 0].mean() / batch:.4g}",
                         "events_E29": f"{events:.4g}"})
    return rows


def section_e29(rep, table, z, e29):
    """The columns of this run from its records; those of E29 from its table and from its records."""
    rows = against_e29(z, e29)
    rep.equal("against_E29.csv, columns", rows[0], table[0])
    own = [k for k in rows[0] if not k.endswith("E29")]
    rep.equal("against_E29.csv: the columns of this run from its records",
              [(r["device"], r["time"], k, r[k]) for r in rows for k in own],
              [(r["device"], r["time"], k, r[k]) for r in table for k in own])
    system = {(r["device"], r["time"]): r for r in e29[2] if r["radix"] == "16" and r["calibration"] == "two-point, per line" and
              r["scheme"] == "no check"}
    columns = {"wrong_share_E29": "erroneous_blocks_per_transform", "events_E29": "events_per_transform"}
    rep.equal("against_E29.csv: the columns of E29 from its table system.csv, 32 sub-transforms per transform",
              [(d, t, k, f"{float(system[d, t][c]) / 32:.4g}") for d in FITTED for t in TIMES for k, c in columns.items()],
              [(r["device"], r["time"], k, r[k]) for r in table for k in columns])
    exact = [(r, x, k) for r, x in zip(rows, table) for k in columns]
    last = [f"{r['device']} {r['time']} {k}: {r[k]} / {x[k]}" for r, x, k in exact if r[k] != x[k]]
    rep.item("the same from the records of E29, within the four figures of system.csv", len(exact),
             sum(abs(float(r[k]) - float(x[k])) > 1.1e-3 * float(r[k]) for r, x, k in exact),
             [f"system.csv is rounded, so {len(last)} of {len(exact)} numbers differ from those of the records in the last "
              "figure:"] + last)


# ---------------------------------------------------------------- the run against the protocol
def section_run(rep, cfg, log, z, mine):
    c = cfg["config"]
    plan = {"N": POINTS, "Q": Q, "SEED": SEED, "INPUT_SEED": INPUT_SEED, "NOISE_SEED": NOISE_SEED, "OHM": OHM, "STUCK": STUCK,
            "E_A": E_A, "E_A_SPREAD": E_A_SPREAD, "T_0": T_0,
            "ARRAYS": {a: [rows, bits, devices, times, instances, products, list(cases)]
                       for a, (rows, bits, devices, times, instances, products, cases) in PLAN.items()}}
    theirs = {**c, "ARRAYS": {a: [v[k] for k in ("rows", "bits", "devices", "times", "instances", "batch")] +
                              [list(c["CASE_SETS"][v["cases"]])] for a, v in c["ARRAYS"].items()}}
    rep.equal("config.json: arrays, names of the cases, sizes and seeds as I use them", [plan[k] for k in sorted(plan)],
              [theirs.get(k) for k in sorted(plan)])
    words = {"rise": "kelvin", "known": "common", "less": "off"}
    mine_too = {k: {f"dead_{v['dead']}": True} if "dead" in v else {words.get(a, a): b for a, b in v.items()}
                for cases in (CASES, WIRES, LARGE, ALONE) for k, v in cases.items()}
    rep.equal("config.json: what every case puts on the array", sorted(mine_too.items()),
              sorted({k: v for cases in c["CASE_SETS"].values() for k, v in cases.items()}.items()))
    rep.holds("config.json: the constant of Boltzmann", abs(c["K_B"] / BOLTZMANN - 1) < 1e-9, f"{c['K_B']} eV/K, mine "
                                                                                              f"{BOLTZMANN:.10g}")
    files = cfg["files"]
    rep.equal("SHA-256 of the files of the run against the repository", [sha256(f) for f in files], files.values())
    total = str(sum(v[4] * len(v[2]) for v in PLAN.values()))
    done = re.findall(r"instances done: (\d+) of (\d+)", log)
    rep.holds(f"log: names the run, all {total} instances done, ends with 'done'",
              f"E31.1 run {mine['run']}" in log and bool(done) and done[-1] == (total, total) and log.rstrip().endswith("done"))
    shapes, theirs = [], []
    for name, m in z:
        v = PLAN[name]
        shapes += [(name, m, f, (v[4], len(v[3]), len(v[6])) + s) for f, s in FIELDS.items()] + [(name, m, "dead", (v[4], 4))]
        theirs += [(name, m, f, z[name, m][f].shape) for f in [*FIELDS, "dead"]]
    rep.equal("records: every array, device and field, and their shapes", shapes, theirs)
    rep.equal("records: nothing else in the file", [len(shapes)], [z[SMALL, 0]["entries"]])
    for name in [*list(PLAN)[:4], "cells without any deviation"]:
        both = [agreement(v) for (a, _), v in z.items() if a == name or "ideal" in a and "without" in name]
        rep.item(f"records of {name}: no count contradicts another", sum(v[0] for v in both), sum(v[1] for v in both))
    for name, dead in mine["dead"].items():
        if "ideal" not in name:
            rep.equal(f"records of {name}: the dead lines and their slices, every instance and device",
                      [v for _ in arrays_of(name) for v in dead], [v for m in arrays_of(name) for v in z[name, m]["dead"].tolist()])
    for m, device in enumerate(FITTED):
        rep.equal(f"records of {SMALL}, {device}: the stuck cells of every instance, time and case",
                  [v for v in mine["stuck"] for _ in PLAN[SMALL][3]], [t for v in z[SMALL, m]["stuck"].tolist() for t in v],
                  "in all instances " + ", ".join(f"{c}: {n}" for c, n in zip(cases_of(SMALL), np.sum(mine["stuck"], axis=0)) if n)
                  if m == 0 else None)


def gates_of(z):
    """No wrong product returned as clean; no wrong repair of rule 7; no right product rejected or changed."""
    o = [v["outcomes"] for v in z.values()]
    return {"G1_no_wrong_product_clean": not any(v[..., 3].any() for v in o),
            "G2_rule_7_never_repairs_wrongly": not any(v[..., 2, 4].any() for v in o),
            "G3_no_false_alarm": not any(v[..., 5].any() for v in o)}


def right(z, name, m, t, case, rule=2):
    """Share of the products that a rule delivers right."""
    o = z[name, m]["outcomes"][:, t, cases_of(name).index(case), rule].sum(axis=0)
    return float(o[:2].sum() / o.sum())


def wrong(z, name, m, t, case):
    return float(z[name, m]["wrong"][:, t, cases_of(name).index(case)].mean() / PLAN[name][5])


PLACES = [(m, t) for m in range(3) for t in range(3)]                             # device and time, 16 rows
IDEAL = f"{BIG}, ideal"
KNOWN = "{} K warmer, common factor known"
PARTLY = ["dead in one slice", "dead in several slices, not in all that hold its weights"]      # classes of E31


def largest_change(z, case):
    """Largest change of the share that rule 7 delivers right in the array of 16 rows, and where."""
    return max((abs(right(z, SMALL, m, t, case) - right(z, SMALL, m, t, "none")), m, t) for m, t in PLACES)


def delivered_in_e31(r):
    """Share of the products that four references deliver right in a row of errors.csv of E31."""
    products = int(r["products"])
    return (products - int(r["wrong_products"]) + int(r["four_repaired"])) / products


def expectations(rep, z, mine):
    names = ["first read", "one day", "one year"]

    def both(case):
        return "; ".join(f"{FITTED[m]}, {names[t]}, {right(z, SMALL, m, t, 'none'):.4f} -> {right(z, SMALL, m, t, case):.4f}"
                         for m, t in PLACES)
    wire = cases_of(SMALL)[1]
    v, m, t = largest_change(z, wire)
    moved = max(abs(wrong(z, SMALL, *p, wire) - wrong(z, SMALL, *p, "none")) for p in PLACES)
    rep.say(f"  a wire of 0.35 ohm in 16 rows moves the share that rule 7 delivers right by at most {v:.5f} ({FITTED[m]}, "
            f"{names[t]}), the share of wrong products by at most {moved:.5f}")
    for case in list(ALONE)[:4:3]:
        rep.say(f"  256 rows of 2-bit cells, {case}: ideal cells {wrong(z, IDEAL, 0, 0, case):.4f} of the products wrong, "
                f"{right(z, IDEAL, 0, 0, case):.4f} delivered right by rule 7;")
        rep.say(f"      drift model {wrong(z, BIG, 0, 0, case):.4f} and {right(z, BIG, 0, 0, case):.5f}")
    rep.say(f"  1 K warmer, 16 rows, delivered right by rule 7 without and with it: {both('1 K warmer')};")
    rep.say(f"  5 K warmer, common factor known, 16 rows: {both(KNOWN.format(5))};")
    rep.say(f"      256 rows of 2-bit cells {right(z, BIG, 0, 0, 'none'):.4f} -> {right(z, BIG, 0, 0, KNOWN.format(5)):.4f}")
    for v in (0.2, 0.5):
        rep.say(f"  the same with the factor of {v} K less: {both(f'5 K warmer, common factor at {v} K less')}")
    a, b = mine["once"]
    rep.say(f"  all together, pcmlike, instance 0: events at the three times {a}; with the wire not solved again for the warm "
            f"cells {b}")
    shown = []
    e31 = {r["errors"]: r for r in mine["e31"] if r["array"] == SMALL}
    for case, r in e31.items():
        if case in CASES:
            shown.append(f"{case} {delivered_in_e31(r):.4f} / {right(z, SMALL, 2, 1, case, 1):.4f}")
    rep.say(f"  pcmlike after one day, delivered right by rule 5 in E31 / here: {'; '.join(shown)}")


# ---------------------------------------------------------------- the Record
NUMBER = re.compile(r"(?<![\w.])\d{1,3}(?: \d{3})+(?![\d.])|(?<![\w.])\d+(?:\.\d+)?(?:e[-+]?\d+)?(?!\w)")


def four(v):
    """A share as the Record writes it: four decimals, three figures below 0.001."""
    return f"{v:.4f}" if v >= 0.001 or v == 0 else f"{v:.2e}".replace("e-0", "e-")


def record_tables(z):
    """The lines of the three tables of the Record, from the records without rounding."""
    columns = [(0, 0)] + [(m, t) for m in (1, 2) for t in range(3)]
    out = {"16 rows": [f"| {c} | " + " | ".join(f"{four(wrong(z, SMALL, m, t, c))} / "
                                                f"{right(z, SMALL, m, t, c):.4f}" for m, t in columns) +
                       " |" for c in CASES], "the wire alone": [], "the larger arrays": []}
    for name in list(PLAN)[4:]:
        loss = z[name, 0]["loss"][0, 0]
        out["the wire alone"].append(f"| {name.removesuffix(', ideal')} | " + " | ".join(
            f"{four(wrong(z, name, 0, 0, c))} ({v:.4f})" for c, v in zip(ALONE, loss)) + " |")
    for name in list(PLAN)[1:4]:
        for m in (0,) if name == BIG else (1, 2):
            for i, c in enumerate(cases_of(name)):
                v = z[name, m]["events"][:, 0, i].mean() / PLAN[name][5]
                events = (f"{v:.4g}" if v >= 1 else f"{v:.3g}").replace("e+0", "e")
                out["the larger arrays"].append(
                    f"| {name.split(',')[0]} | {PLAN[name][2][m]} | {'160 t0' if name == BIG else 'first read'} | {c} | {events} | "
                    f"{four(wrong(z, name, m, 0, c))} | {right(z, name, m, 0, c):.4f} |")
    return out


def record_claims(rows, mine, gates, z, log):
    """Sentences of the Record with my values, from the records without rounding: (sentence, whether my values
    support it, another wording that they support)."""
    s = lambda m, t, c: right(z, SMALL, m, t, c)                                  # noqa: E731
    lost = lambda c, m, t: s(m, t, "none") - s(m, t, c)                           # noqa: E731
    cost = lambda c, least: [lost(c, m, t) for m, t in PLACES if s(m, t, "none") >= least]                   # noqa: E731
    power = lambda v: re.sub(r"e-0", "e-", f"{v:.1e}")                            # noqa: E731
    times = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d:\d\d):\d\d JST\]", log, re.M)
    change = [largest_change(z, c)[0] for c in LINE]
    loss = [max(float(z[SMALL, m]["loss"][:, :, cases_of(SMALL).index(c)].max()) for m in range(3)) for c in LINE]
    alone = {(PLAN[a][0], PLAN[a][1]): [wrong(z, a, 0, 0, c) for c in ALONE] for a in list(PLAN)[4:]}

    def free(bits, c):
        """Rows up to which no array of this width has a wrong product in the case c of the wire alone."""
        good = [n for n in (16, 32, 64, 128, 256) if all(alone[k, bits][c] == 0 for k in (16, 32, 64, 128, 256) if k <= n)]
        return max(good, default=0)
    sums, wire = mine["one sign"], list(ALONE)

    def sure(bits, c):
        """Rows up to which no input at all is misread in the case c of the wire alone."""
        bad = [n for n in (16, 32, 64, 128, 256) if n == 256 or sums[n, bits, wire[c]][0] >= 0.5]
        return bad[0] // 2
    more = z["64 rows, 1-bit cells", 2]["events"][:, 0].mean(axis=0) / PLAN["64 rows, 1-bit cells"][5]
    repairs = mine["wrong repairs"][2]
    logs = {k: 100 * E_A_SPREAD / BOLTZMANN * (1 / T_0 - 1 / (T_0 + k)) for k in (5, 30)}
    o = np.sum([v["outcomes"].sum(axis=(0, 1, 2)) for v in z.values()], axis=0)
    bad = int(sum(v["wrong"].sum() for v in z.values()))
    every = int(sum(v["wrong"].size * v["products"] for v in z.values()))
    least = {(n, i): sum(int(v["at_least"][..., i].sum()) for (a, _), v in z.items() if PLAN[a][0] == n)
             for n in (16, 32, 64, 128, 256) for i in range(3)}                     # products with 3, 4, 5 or more wrong ones
    silent = [sum(v for (_, i), v in least.items() if i == R - 2) / Q ** R for R in (3, 4)]
    uniform = [sum(v * n * (Q - 1) for (n, i), v in least.items() if i == 0) / Q ** 3,
               sum(v * (n * (Q - 1) + n * (n - 1) // 2 * 2500) for (n, i), v in least.items() if i == 0) / Q ** 4]
    given_up = int(o[1, 1] - o[2, 1])
    step = max(abs(right(z, a, m, t, c, 1) - right(z, a, m, t, c)) for a, m in z if "ideal" not in a
               for t in range(len(PLAN[a][3])) for c in cases_of(a))
    five = [int(z[IDEAL, 0]["outcomes"][0, 0, 0, i, 1]) for i in (1, 2)]
    alone_5, alone_7 = [sum(int(v["outcomes"][..., i, 1].sum()) for (a, _), v in z.items() if "ideal" in a) for i in (1, 2)]
    shares, apart = e29_shares(mine["e29"]), {}                 # of the cases whose interval does not hold the share of E29
    for m, t in PLACES:
        b = bootstrap(z[SMALL, m]["wrong"][:, t, 0], np.full(PLAN[SMALL][4], PLAN[SMALL][5]))
        theirs = shares[FITTED[m], t][1]
        if not b[1] <= theirs <= b[2]:
            apart[m, t] = abs(b[0] - theirs)
    ideal = right(z, IDEAL, 0, 0, list(ALONE)[0])
    larger = max(right(z, a, m, t, "none") for a in list(PLAN)[1:3] for m, t in ((0, 0), (0, 1), (1, 1), (2, 1)))
    first = {(a, m): [right(z, a, m, 0, c) for c in WIRES] for a in list(PLAN)[1:3] for m in (1, 2)}        # first read
    pcm = first["32 rows, 1-bit cells", 2]
    limited = max(v[0] for k, v in first.items() if v is not pcm) < 0.5 and min(pcm[:3]) > 0.9999
    dead, single = mine["lost"], mine["single"]
    big = {c: right(z, BIG, 0, 0, c) for c in cases_of(BIG)}
    known, less = KNOWN.format(5), ["5 K warmer, common factor at {} K less".format(v) for v in (0.2, 0.5)]
    levels = {v: [f"{e} {v}" for e in ("converter offset", "noise of every read")] for v in (0.05, 0.1)}
    e31 = {r["errors"]: delivered_in_e31(r) for r in mine["e31"] if r["array"] == BIG}
    dead_lines = {(v["array"], v["input_line"]): {k: int(n) for k, n in v.items() if n.isdigit()} for v in mine["e31 lines"]}
    partly = [v for (_, k), v in dead_lines.items() if k in PARTLY]
    values = {v["four_wrong_repair_values"] / v["four_wrong_repair"] for v in partly if v["four_wrong_repair"]}
    return [
        (f"- Run `{mine['run']}` ({times[0]} to {times[-1]} JST)", log.rstrip().endswith("done")),
        ("R0 and G1 to G3 PASS", all(gates.values()) and mine["r0"][0] < 1e-9),
        (f"({grouped(PLAN[SMALL][4] * PLAN[SMALL][5])} products of {PLAN[SMALL][4]} instances in every case; share of wrong "
         "products without a check / share delivered right with four references, rule 7)", True),
        (f"later it delivers at most {max(s(0, t, c) for t in (1, 2) for c in CASES):.4f} right in any case", True),
        # the wire
        (f"0.35 ohm from cell to cell changes the share delivered right by at most {change[0]:.5f}, on any device and at any time",
         True),
        (f"a cell loses at most {100 * loss[0]:.2f} % of its current", True),
        (f"With 3.5 ohm the largest change is {change[1]:.4f}, with 35 ohm, where a cell loses up to {100 * loss[2]:.0f} %, "
         f"{change[2]:.4f}", True),
        ("the calibration of every line stands behind the wire and takes back what the cells of a line lose in common",
         all(behind - none < 0.5 * (before - none) for behind, before, none in mine["before"][1:])),
        ("With 0.35 ohm the wire alone leaves every product right, for every input, up to 128 rows with cells of 5 uS and up to "
         "64 rows with cells of 25 uS, with 1-bit and with 2-bit cells: the deviations of one sign add up to less than half a "
         "level on every line", [sure(b, c) for c in (0, 3) for b in (1, 2)] == [128, 128, 64, 64] and free(1, 0) >= 128),
        ("With 128 rows of 1-bit cells of 25 uS none of the 1024 products is wrong either (0 of 1024 bounds the share by "
         f"{upper(0, 1024):.4f}, one-sided 95 %), but there they add up to {sums[128, 1, wire[3]][0]:.2f} levels, so an input "
         "chosen against the wire is misread", alone[128, 1][3] == 0 and sums[128, 1, wire[3]][1]),
        (f"With 256 rows and cells of 5 uS the wire makes {alone[256, 1][0]:.4f} (1-bit) and {alone[256, 2][0]:.4f} (2-bit) of the "
         "products wrong, with cells of 25 uS every one", alone[256, 1][3] == alone[256, 2][3] == 1),
        ("A wire of ten times that leaves every product right, for every input, up to 64 rows with cells of 5 uS and up to 32 "
         "rows with cells of 25 uS", [sure(b, c) for c in (1, 4) for b in (1, 2)] == [64, 64, 32, 32]),
        # the larger arrays
        (f"(`hermes1`, and all three after one day, deliver at most {larger:.4f} right without any error on top)", True),
        ("With 0.35 ohm the devices limit the arrays of 32 and 64 rows, not the wire (`pcmlike` with 32 rows at the first read is "
         "limited by neither)", limited and max(abs(v[1] - v[0]) for v in first.values()) < 0.002),
        ("3.5 ohm costs `hermes2` with 32 rows another "
         f"{first['32 rows, 1-bit cells', 1][0] - first['32 rows, 1-bit cells', 1][2]:.4f}, and with 64 rows, where the devices "
         f"alone leave next to nothing right, it more than doubles the events of `pcmlike` (from {more[0]:.4g} to {more[2]:.4g} "
         "per product)",
         more[2] - more[0] > more[0] and max(first["64 rows, 1-bit cells", m][0] for m in (1, 2)) < 0.001),
        ("With 256 rows of 2-bit cells on the drift model the wire of 0.35 ohm is too much with cells of 5 and of 25 uS (r = "
         f"{0.35 * 5:.2f}e-6 and {0.35 * 25:.2f}e-6; in E31 four references delivered {e31['line resistance 1e-06']:.4f} right at "
         "r = 1e-6 and nothing at 1e-5)", max(big[c] for c in cases_of(BIG)[1:3]) < 0.001 and e31["line resistance 1e-05"] == 0),
        (f"alone, with ideal cells of 5 uS, it leaves {1 - alone[256, 2][0]:.4f} right without a check and {ideal:.4f} with rule "
         "7", True),
        # the temperature
        (f"every conductance grows by {100 * E_A / (BOLTZMANN * T_0 ** 2):.1f} % per kelvin at 25 degrees C", True),
        ("The change that all cells have in common is a gain error, and it is the larger part by far",
         E_A / E_A_SPREAD > 10),
        (f"1 K leaves the array of 16 rows at {s(1, 0, '1 K warmer'):.4f} and {s(1, 1, '1 K warmer'):.4f} (`hermes2`, first read "
         f"and one day), {s(2, 0, '1 K warmer'):.4f} and {s(2, 1, '1 K warmer'):.4f} (`pcmlike`) right, and 5 K leaves nothing on "
         "any device", max(s(m, t, "5 K warmer") for m, t in PLACES) == 0),
        (f"5 K cost the array of 16 rows at most {max(cost(known, 0)):.4f} of the share; the spread of 15 meV leaves {logs[5]:.2f} "
         "% from cell to cell", True),
        (f"The array of 256 rows falls from {big['none']:.4f} to {big[known]:.4f} even then", True),
        (f"30 K, where the spread leaves {logs[30]:.1f} %, are too much for 16 rows one day after programming",
         max(s(m, 1, KNOWN.format(30)) for m in range(3)) < 0.5),
        (f"5 K with a factor taken for 0.2 K less cost at most {max(cost(less[0], 0.99)):.4f} of the share where the device alone "
         f"delivers at least 0.99, and {lost(less[0], 1, 2):.4f} on `hermes2` after one year; for 0.5 K less it is "
         f"{max(cost(less[1], 0.99)):.4f} and {lost(less[1], 1, 2):.4f}, and with the right factor {max(cost(known, 0.99)):.4f} "
         f"and {lost(known, 1, 2):.4f}", True),
        ("A temperature taken too high is not among the cases", all(v.get("less", 0) >= 0 for v in CASES.values())),
        ("So one day after programming an array of 16 rows needs the temperature at the time of the read to about 0.2 K, and "
         "after one year "
         f"closer than that (`hermes2` loses {lost(less[0], 1, 2) - lost(known, 1, 2):.4f} more with 0.2 K less than with the "
         "right factor)", max(lost(less[0], m, 1) for m in (1, 2)) < 0.01 < 0.04 < max(lost(less[1], m, 1) for m in (1, 2)) and
         lost(less[0], 1, 2) > 0.05),
        ("The same two factors are those of the right temperature with a mean activation energy taken 3.9 % and 9.9 % too low",
         [f"{100 * (1 - math.log(factor(5 - v, E_A)) / math.log(factor(5, E_A))):.1f}" for v in (0.2, 0.5)] == ["3.9", "9.9"]),
        ("Four references reject or repair what a wrong factor spoils", not o[1:, 3:5].any()),
        # stuck cells, offset, noise, dead lines
        (f"1e-4 stuck cells cost {min(cost(cases_of(SMALL)[4], 0.93)):.4f} to {max(cost(cases_of(SMALL)[4], 0.93)):.4f} of the "
         f"share where the device alone delivers at least 0.93, 1e-3 cost {min(cost(cases_of(SMALL)[5], 0.93)):.4f} to "
         f"{max(cost(cases_of(SMALL)[5], 0.93)):.4f}", True),
        (f"An offset or a noise of 0.05 levels costs at most {max(v for c in levels[0.05] for v in cost(c, 0.99)):.4f} where the "
         f"device alone delivers at least 0.99 and up to {max(lost(c, 1, 2) for c in levels[0.05]):.4f} on `hermes2` after one "
         f"year; 0.1 levels cost up to {max(v for c in levels[0.1] for v in cost(c, 0.99)):.4f} and "
         f"{max(lost(c, 1, 2) for c in levels[0.1]):.4f}",
         True),
        ("A dead output line is repaired where it is the only error", single[1] == 0),
        ("A dead input line of one slice is not repaired: at the first read of `pcmlike` the products delivered right are exactly "
         "those in which the lost input adds nothing, and all others are rejected",
         not dead["adds"][..., [0, 1]].any() and not dead["short"][2, 0].any() and dead["differ"] == 0 and
         bool((dead["adds"][2, 0, :, 2] == dead["adds"][2, 0].sum(axis=1)).all())),
        # the gates
        (f"{grouped(bad)} of the {grouped(every)} products of all cases are wrong", True),
        ("the cases of an array share its cells and inputs", True),
        (f"No decision returns one of them as clean (one-sided 95 % limit {power(upper(0, bad))}, products taken as independent), "
         "and four references repair none wrongly, by rule 5 or by rule 7", not o[:, 3].any() and not o[1:, 4].any()),
        (f"Uniform syndromes would give {power(silent[0])} silent products with three references, {power(silent[1])} with four and "
         f"{uniform[1]:.2g} wrong repairs with four, so the run is too small to see them", True),
        (f"Three references make {o[0, 4]} wrong repairs of {len(repairs)} products (one product in five cases, two in two cases "
         f"each), where uniform syndromes would give {uniform[0]:.1f}",
         sorted(repairs.values())[-4:] == [1, 2, 2, 5] and sum(repairs.values()) == o[0, 4]),
        # rule 7
        (f"rejects {given_up} of the {grouped(o[1, 1])} products that rule 5 repairs, {100 * given_up / o[1, 1]:.3f} %, all of "
         "them equal errors at two outputs half a turn apart",
         all(v["others"][1] == v["others"][2] and v["half"][2] == 0 for v in mine["decisions"].values())),
        ("In this run every one of these was a right repair, so rule 7 only costs here", not o[1, 4]),
        ("It is made for input lines that are dead in some of their slices, which rule 5 can take for such a pair for a few "
         "values of the input (E31)", values == {50.0} and not any(v["four_no_half_turn_wrong_repair"] for v in partly)),
        ("with 16 rows of 1-bit cells no line that is dead in one slice is taken so, and neither lines dead in several slices nor "
         f"a dead line in the array of 256 rows, where E31 counted {dead_lines[BIG, PARTLY[0]]['four_wrong_repair']} such lines "
         f"and slices of {dead_lines[BIG, PARTLY[0]]['failures']}, are among the cases",
         dead_lines[SMALL, PARTLY[0]]["four_wrong_repair"] == 0 and mine["one slice"][1] == [0, 0, 0] and
         not any("dead" in v for v in LARGE.values())),
        (f"It moves no share delivered right of the arrays on the devices by more than {np.ceil(1e4 * step) / 1e4:.4f}", True),
        (f"The wire alone gives such pairs more often: {alone_5 - alone_7} of the {alone_5} products that rule 5 repairs on the "
         f"ideal cells, {five[0] - five[1]} of the {five[0]} with 256 rows of 2-bit cells of 5 uS",
         min((alone_5 - alone_7) / alone_5, (five[0] - five[1]) / five[0]) > given_up / o[1, 1]),
        # E29
        ("(`against_E29.csv`; its columns of E29 come from the four figures of `system.csv`)", True),
        ("the interval of the share of wrong products holds the share of E29 in seven of the nine cases", len(apart) == 2),
        ("in the other two, `hermes1` after one day and `pcmlike` after one year, nearly every product is wrong and the two "
         f"differ by about {max(apart.values()):.3f} at most", list(apart) == [(0, 1), (2, 2)]),
        ("The cells and inputs are others", True),
        # the limits: what holds of the model that I rebuilt from the definitions and that gives the records
        ("I take the resistance in the input lines and in the output lines", True),
        ("The cells are linear, one mean activation energy holds at every level, and drift and read noise do not change with the "
         "temperature", True),
        ("A stuck cell has the mean conductance of the lowest or the highest level", True),
        ("The common factor is that of the exact mean activation energy, for the temperature that the array is taken to "
         "have", True),
        ("Every slice is an array of its own, and every line is calibrated behind its wires", True),
    ]


def section_record(rep, text, rows, mine, gates, z, log):
    if "## Record" not in text:
        rep.say("  the protocol has no Record yet")
        return
    record = text.split("## Record", 1)[1]
    lines, rest, tables = [ln.strip() for ln in record.splitlines()], record, record_tables(z)
    for what, want in tables.items():
        missing = [ln for ln in want if ln not in lines]
        key = 4 if what == "the larger arrays" else 1
        at = [next((x for x in lines if x.split(" | ")[:key] == m.split(" | ")[:key]), "no such line") for m in missing]
        rep.item(f"Record, table of {what}: every line as my values give it", len(want), len(missing),
                 [f"mine {m} / the Record {a}" for m, a in zip(missing[:3], at)])
        for ln in want + [x for x in at if x.startswith("|")]:
            rest = rest.replace(ln, " ")
    heads = [ln for ln in lines if re.match(r"\| (errors on top|array) \|", ln)]
    rep.equal("Record: its tables have these lines and three headers, no other", [sum(map(len, tables.values())) + 3, 3],
              [sum(ln.startswith("| ") for ln in lines), len(heads)])
    for ln in heads:
        rest = rest.replace(ln, " ")
    flat, rest = squeeze(record), squeeze(rest)
    claims = record_claims(rows, mine, gates, z, log)
    for claim, holds, *supported in claims:
        if supported and supported[0] and supported[0].lower() in flat.lower():
            claim, holds = supported[0], True
        good, why = claim.lower() in flat.lower() and holds, []
        if not good:
            near = re.compile(r"[\d.e -]+".join(re.escape(v) for v in NUMBER.split(claim)), re.I).search(flat)
            why = [f"the Record: {near.group(0).strip(' .-')}"] if near else ["not in the Record in these words"]
            why += [f"supported by my values: {supported[0]}"] if supported and supported[0] else [f"mine: {claim}"]
            rest = rest.replace(near.group(0), " ") if near else rest
        rep.item("Record: " + (claim if len(claim) < 88 else claim[:85] + "..."), 1, 0 if good else 1, why or None)
        rest = re.sub(re.escape(claim), " ", rest, flags=re.I)
    rep.say("      NOTE: events at 35 ohm in four instances of hermes1, hermes2 and pcmlike, the lines fitted behind the wire / "
            f"without it / no wire: {'; '.join(' / '.join(map(str, v)) for v in mine['before'])}")
    rep.say("      NOTE: what Rasch et al. and Giannopoulos et al. state is not checked here, only that the run uses the numbers "
            "stated")
    pool = {1.0, 5.0, 7.0, 0.2, 0.35, 15.0, 16.0, 32.0, 64.0, 128.0, 256.0}
    left = [t.group(0) for t in NUMBER.finditer(re.sub(r"`[^`]*`", " ", rest))]
    untraced = [t for t in left if float(t.replace(" ", "")) not in pool]
    rep.item("Record: every number outside these lines and sentences is one of the plan", max(1, len(left)), len(untraced),
             f"untraced: {untraced}" if untraced else f"{len(left)} numbers: {left}")


# ---------------------------------------------------------------- one pass over a run
def compare(rep, run, log_path, protocol, mine):
    """Sections A to J on the files given (the run, or a copy with a planted error)."""
    cfg = json.loads((run / "config.json").read_text())
    log, text = log_path.read_text(), protocol.read_text()
    z = load(run)

    rep.section("A. the run")
    section_run(rep, cfg, log, z, mine)

    rep.section("B. the numbers of the protocol, and R0")
    definitions(rep, text)
    arithmetic(rep, text)
    rep.item("no two generators of the run start in the same state (cells, added errors, dead lines, inputs, noise)",
             *generators(), "the ideal arrays, without a random error, take the inputs of device 0, instance 0, time 0")
    twice, among = generators_of_the_first_run()
    rep.equal("seed lists of the first run that started two generators", [twice, among],
              [int(v) for v in re.findall(r"with (\d+) seed lists that each started two generators", text)] + [True])
    worst, count = mine["r0"]
    said = re.search(r"R0: largest difference from the deviations of E25, levels: (\S+)", log)
    rep.item("R0: my levels without an added error against `deviations` of E25, 3 instances of every fitted array", count,
             int(worst > 1e-9) + int(said is None or float(said.group(1)) > 1e-9),
             f"largest difference {worst:.1e} levels; the log of the run says {said.group(1) if said else 'nothing'}")

    rep.section("C. the network of resistors by other routes")
    for name in dict.fromkeys(v[0] for v in mine["routes"]):
        some = [v for v in mine["routes"] if v[0] == name]
        rep.item(f"{name}: {'all nodes at once' if PLAN[name][0] <= 32 else 'the mirrored array'}, Kirchhoff's law at every node",
                 len(some), sum(v[2] > 1e-9 or v[3] > 1e-7 for v in some),
                 f"r = {min(v[1] for v in some):.3g} to {max(v[1] for v in some):.3g}: largest difference "
                 f"{max(v[2] for v in some):.1e}, largest sum of the currents at a node {max(v[3] for v in some):.1e}, a cell at "
                 "the highest level carrying 1")

    sums = mine["one sign"]
    rep.item("the wire alone: the input against the wire is misread where the deviations of one sign pass half a level, else not",
             len(sums), sum((v > 0.5) != bad for v, bad in sums.values()),
             [f"{n} rows, {b}-bit cells: " + ", ".join(f"{sums[n, b, c][0]:.4f}" for (m, w, c) in sums if (m, w) == (n, b))
              for n, b in dict.fromkeys(k[:2] for k in sums)] +
             ["the largest sum on a line in levels, for " +
              "; ".join(dict.fromkeys(k[2].removeprefix("line resistance ") for k in sums))])

    rep.section("D. the three decisions")
    for name, v in mine["decisions"].items():
        n, half, others = PLAN[name][0], v["half"], v["others"]
        rep.item(f"{n} outputs: rule all, rule 5 and rule 7 as the decoders of the repository on constructed errors",
                 3 * v["errors"], sum(v["differ"]))
        rep.holds(f"{n} outputs: rule 5 repairs the equal pairs of values in A half a turn apart, rule 7 rejects them, and "
                  f"no other", half[:2] == [n // 2 * 50] * 2 and half[2] == 0 and others[0] == others[1] == others[2],
                  f"{half[0]} pairs half a turn apart: rule 5 repairs {half[1]}, rule 7 {half[2]}; {others[0]} other equal pairs: "
                  f"{others[1]} and {others[2]}")

    rep.section("E. instances rebuilt end to end")
    for (name, m, k), got in mine["rebuilt"].items():
        count, bad = differences(mine["arrays"][name, m], got, z[name, m], k)
        events = sum(v["events"] for v in got.values())
        rep.item(f"{name}, {PLAN[name][2][m]}, instance {k}: {len(got)} times and cases, {grouped(events)} events", count, len(bad),
                 bad[:3] or None)

    lost = mine["lost"]
    rep.item(f"{SMALL}, every instance with an input line dead in one slice: the outcomes of the three decisions",
             18 * 9 * PLAN[SMALL][4], lost["differ"],
             f"{grouped(lost['adds'][..., 0, :].sum())} products to which the lost input adds something, by outcome with the three "
             f"decisions: {lost['adds'].sum(axis=(0, 1)).tolist()}; {grouped(lost['nothing'].sum())} to which it adds nothing")
    one, repaired = mine["one slice"]
    e31 = next(v for v in mine["e31 lines"] if v["array"] == SMALL and v["input_line"] == "dead in one slice")
    rep.equal("16 rows of 1-bit cells, every line dead in one slice at every input: lines and repairs of rule all, 5, 7, as in E31",
              [one, *repaired], [int(e31[k]) for k in ("failures", "three_wrong_repair", "four_wrong_repair",
                                                       "four_no_half_turn_wrong_repair")])
    rep.equal("the wrong repairs of three references found again, product by product", mine["wrong repairs"][1:2],
              mine["wrong repairs"][:1], f"they are {len(mine['wrong repairs'][2])} different products, in "
                                         f"{sorted(mine['wrong repairs'][2].values())} cases")

    rep.section("F. errors.csv from the records")
    table, rows = read_csv(run / "errors.csv"), errors_table(z)
    rep.equal("errors.csv, columns", rows[0], table[0])
    named = lambda r: ", ".join(r[k] for k in ("array", "device", "time_s", "errors"))        # noqa: E731
    for name in [*list(PLAN)[:4], "cells without any deviation"]:
        a, b = ([r for r in t if r["array"] == name or "ideal" in r["array"] and "without" in name] for t in (rows, table))
        rep.equal(f"errors.csv, {name}: {len(a)} rows, every column", [f"{named(r)}, {k}: {v}" for r in a for k, v in r.items()],
                  [f"{named(r)}, {k}: {v}" for r in b for k, v in r.items()])

    rep.section("G. against_E29.csv")
    section_e29(rep, read_csv(run / "against_E29.csv"), z, mine["e29"])

    rep.section("H. gates and log")
    gates = gates_of(z)
    r0 = next((g for g in cfg["gates"] if g.startswith("R0_")), "R0")
    for g, v in {r0: worst < 1e-9, **gates}.items():
        rep.equal(g, [True, True, True], [v, cfg["gates"].get(g), f"{g}: PASS" in log])
    rep.equal("no other gate in config.json or the log", [sorted([r0, *gates])] * 2,
              [sorted(cfg["gates"]), sorted(re.findall(r"\] ([RG]\d_\w+): ", log))])
    for name in ("errors", "against_E29"):
        table = read_csv(run / f"{name}.csv")
        rep.equal(f"log: the table {name} as in its csv file", [list(table[0])] + [list(r.values()) for r in table],
                  log_table(log, name))

    rep.section("I. what the protocol expects and what else I saw, beside the tables (no verdict)")
    expectations(rep, z, mine)

    rep.section("J. the Record")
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


def selftest(rep, run, log_path, protocol, mine, base):
    """Errors planted one at a time in copies of the run, then in my own model; `where` is the section of
    which an item must turn to FAIL."""
    m = FITTED.index("pcmlike")
    k, at, key = next(i for a, d, i in mine["rebuilt"] if (a, d) == (SMALL, m)), cases_of(SMALL).index, record_key(SMALL, m, "")
    records = "run/records/instances.npz"

    def moved(z):
        """One repair of rule 5 counted as a rejection in a rebuilt instance and the reverse in another one:
        no table changes."""
        o = z[key + "outcomes"][:, 1, at("noise of every read 0.1"), 1]
        other = next(i for i in range(len(o)) if (SMALL, m, i) not in mine["rebuilt"] and o[i, 2] > 0)
        o[k, 1:3] += [-1, 1]
        o[other, 1:3] += [1, -1]

    def events(z):
        z[key + "events"][-2, 0, at("none")] += 40

    def silent(z):
        o = z[key + "outcomes"][5, 2, at("5 K warmer")]
        o[2, 2:4] += [-1, 1]
        o[1, 2:4] += [-1, 1]

    def wrong_repair(z):
        z[key + "outcomes"][5, 2, at("5 K warmer"), 1:, 2] -= 1
        z[key + "outcomes"][5, 2, at("5 K warmer"), 1:, 4] += 1

    def dead(z):
        z[key + "dead"][9, 1] = (z[key + "dead"][9, 1] + 1) % DIGITS

    def stuck(z):
        z[key + "stuck"][-3, :, at("stuck cells 0.0001")] += 1
    one = {"array": SMALL, "device": "pcmlike", "time_s": "86400", "errors": "none"}
    plant = [
        ("records: one repair and one rejection exchanged between two instances, no table changes", "E",
         lambda d: edit_records(d / records, moved)),
        ("records: 40 events more in one instance", "F", lambda d: edit_records(d / records, events)),
        ("records: a rejected product as returned clean", "H", lambda d: edit_records(d / records, silent)),
        ("records: a rejected product as repaired wrongly by rules 5 and 7", "H",
         lambda d: edit_records(d / records, wrong_repair)),
        ("records: a dead input line in the slice beside the one drawn", "A", lambda d: edit_records(d / records, dead)),
        ("records: a stuck cell more in one instance", "A", lambda d: edit_records(d / records, stuck)),
        ("errors.csv: last figure of a limit of the bootstrap", "F",
         lambda d: edit_csv(d / "run/errors.csv", one, "rule_7_right_lo", last_figure)),
        ("against_E29.csv: last figure of a number", "G",
         lambda d: edit_csv(d / "run/against_E29.csv", {"device": "hermes2", "time": "1 day"}, "wrong_share_E29", last_figure)),
        ("config.json: another activation energy", "A", lambda d: swap(d / "run/config.json", '"E_A": 0.2,', '"E_A": 0.21,')),
        ("log: G2 as FAIL", "H", lambda d: (d / "log").write_text(re.sub(r"(G2_\w+): PASS", r"\1: FAIL", (d / "log").read_text()))),
    ]
    lines = protocol.read_text().splitlines()
    for what, table in record_tables(load(run)).items():
        old = next((ln for ln in table[len(table) // 2:] if ln in lines), None)
        if old:
            v = NUMBER.findall(old)[-1]
            new = last_figure(v).join(old.rsplit(v, 1))
            plant.append((f"Record: the last number of a line of the table of {what}", "J",
                          lambda d, old=old, new=new: swap(d / "protocol", old, new)))
    old = grouped(sum(v["wrong"].sum() for v in load(run).values()))
    if any(old in ln for ln in lines):
        plant.append(("Record: the wrong products of all cases", "J", lambda d: swap(d / "protocol", old, last_figure(old))))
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
            new = [f for f, v in r.failed.items() if base.get(f) != v]     # another item, or more differences
            hit = sorted({f[0] for f in new})
            rep.holds(f"planted: {text}", where in hit,
                      f"{len(new)} items fail that did not, or with other differences, in section {', '.join(hit) or 'none'}")
            shutil.rmtree(d)
    # errors in my own model, against the records
    z = load(run)

    def differs(text, change, *cases, device="pcmlike"):
        array = Array(SMALL, FITTED.index(device))
        change(array)
        for k in range(4):                                  # the first of four instances in which it shows
            count, bad = differences(array, array.rebuild(k, cases), z[SMALL, array.number], k)
            if bad:
                break
        rep.holds(f"planted: {text}", len(bad) > 0, f"{len(bad)} of {count} numbers of {device}, instance {k}, differ, the first: "
                  f"{bad[0] if bad else 'none'}")

    def is_set(name, value):
        return lambda array: setattr(array, name, value)

    def keep_stuck(c, w, stuck, *others):
        return fit(c, w, np.zeros_like(stuck), *others)

    def every_case(**also):
        return lambda array: setattr(array, "cases", {c: {**v, **also} for c, v in array.cases.items()})
    differs("the temperature with the wrong sign", is_set("factor", lambda rise, e: factor(-rise, e)), "1 K warmer")
    differs("the temperature with the wrong sign, common factor known", is_set("factor", lambda rise, e: factor(-rise, e)),
            KNOWN.format(30))
    differs("a calibration that keeps the stuck cells", is_set("fit", keep_stuck), "stuck cells 0.001")
    differs("0.36 ohm in place of 0.35", is_set("ohm", 0.36 / 0.35), "line resistance 0.35 ohm")
    differs("the dead lines in the slice beside theirs", is_set("shift", 1), "dead output line", "dead input line of one slice")
    differs("a rule 7 that rejects every pair of equal errors, half a turn apart or not", is_set("half", lambda i, j, a, b: a == b),
            "noise of every read 0.1")
    differs("a rule 7 that rejects every pair half a turn apart, equal or not", is_set("half", lambda i, j, a, b: j - i == 8),
            "noise of every read 0.1")
    differs("a rule 7 that rejects no pair", is_set("half", lambda i, j, a, b: a < 0), "noise of every read 0.1", device="hermes2")
    differs("the wire not solved again for the warm cells", every_case(once=True), "all together")
    differs("the factor of the true temperature in place of that of 0.2 K less", every_case(less=0.0), list(CASES)[7])
    differs("the lists of the seeds of the first run",
            is_set("seeds", lambda kind, *rest: [SEED, *rest, *([kind] if kind else [])]), "stuck cells 0.001")


# ---------------------------------------------------------------- main
def everything(z, run, counts, say):
    """All that I compute without the tables of the run; its records choose the instances of the sample."""
    mine = {"run": run, "arrays": {}, "rebuilt": {}, "dead": {}, "decisions": {}, "r0": calibration_of_the_repository()}
    say("R0")
    for name, m in z:
        mine["arrays"][name, m] = Array(name, m)
    for name in PLAN:
        array = mine["arrays"][name, 0]
        mine["dead"][name] = [array.dead(k) for k in range(array.instances)]
        if "ideal" not in name:
            mine["decisions"][name] = against_the_repository(array)
    mine["stuck"] = [mine["arrays"][SMALL, 0].stuck(k) for k in range(PLAN[SMALL][4])]
    say("decisions")
    mine["routes"] = other_routes(say)
    for (name, m), array in mine["arrays"].items():
        for k in [0] if "ideal" in name else sample(z, name, m, counts[array.rows]):
            mine["rebuilt"][name, m, k] = array.rebuild(k)
            say(f"{name}, {array.device}, instance {k} rebuilt")
    mine["single"] = every_single_error(mine["arrays"][SMALL, 0])
    mine["lost"], mine["one slice"], mine["wrong repairs"] = lost_inputs(z), one_slice(mine["arrays"][SMALL, 0]), wrong_repairs(z)
    say("input lines dead in one slice")
    array = Array(SMALL, FITTED.index("pcmlike"))
    pair = [array.rebuild(0, ["all together"], {c: {**v, "once": once} for c, v in CASES.items()}) for once in (False, True)]
    mine["once"] = [[v["events"] for v in p.values()] for p in pair]
    mine["before"], mine["one sign"] = fitted_before_the_wire(), one_sign()
    mine["e29"] = records_of_e29()
    e31 = sorted(p for p in Path("results/E31").iterdir() if not p.name.endswith("_smoke"))[-1]
    mine["e31"], mine["e31 lines"] = read_csv(e31 / "errors.csv"), read_csv(e31 / "input_lines.csv")
    return mine


def main():
    ap = argparse.ArgumentParser(description="Independent check of E31.1 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E31.1/<run>")
    ap.add_argument("--instances", type=int, nargs=4, default=(6, 2, 2, 2), metavar=("A", "B", "C", "D"),
                    help="instances of every device that I rebuild, with 16, 32, 64 and 256 rows")
    ap.add_argument("--selftest", action="store_true", help="plant errors in copies and show that they are found")
    ap.add_argument("--out", default=None, help="output file (default <run>/independent_check.txt)")
    a = ap.parse_args()
    run = Path(a.run).resolve()
    os.chdir(ROOT)
    run = Path(os.path.relpath(run))
    log_path, protocol = Path(f"logs/E31.1/E31.1_{run.name}.log"), Path(PROTOCOL)

    def say(s):
        print(f"  ({s})", file=sys.stderr, flush=True)
    mine = everything(load(run), run.name, dict(zip((16, 32, 64, 256), a.instances)), say)
    rep = Report()
    rep.say(f"E31.1 independent check of {run.name}")
    compare(rep, run, log_path, protocol, mine)
    if a.selftest:
        base = dict(rep.failed)
        rep.section("K. planted errors, in copies and in my own model")
        selftest(rep, run, log_path, protocol, mine, base)
    if "`independent_check.txt`): PASS on every item" in protocol.read_text():
        rep.letter = "J"
        rep.holds("Record: the line on R3 and R4 says PASS on every item, as every other item of this check does", not rep.failed,
                  f"items that fail: {len(rep.failed)}" if rep.failed else None)
    rep.say(f"TOTAL  {rep.items - len(rep.failed)} PASS, {len(rep.failed)} FAIL")
    out = Path(a.out) if a.out else run / "independent_check.txt"
    out.write_text("\n".join(rep.lines) + "\n")
    return 1 if rep.failed else 0


if __name__ == "__main__":
    sys.exit(main())
