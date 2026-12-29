#!/usr/bin/env python3
"""Independent check of E29.2 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E29.2, with those of E29, E25, E27.1 and E28 for the staging,
the devices, the patterns and the input laws. The transforms, the array, the check of a
sub-transform, the patterns and the tables are mine. From E25 I take the conductances of the cells
and the means of the population (its deviations only to compare them with mine), from src/pcm_ntt the
bootstrap (`stats.ratio_bootstrap`), and from the script of the experiment only the seeds. Run it
from the top of the repository:

    python3 -B experiments/E29.2/independent/e29_2_check.py --run results/E29.2/<run>

It writes <run>/independent_check.txt: one line per item, PASS or FAIL with the numbers, and the
total. `--selftest DIR` plants errors in copies under DIR and shows that the items catch them; it
writes nothing into the run.

What I check:
 A. the run: its plan, the hashes of the code, the tables of the log against the csv files;
 B. the transforms: Algorithms 9 and 10 of FIPS 203 and Algorithms 41 and 42 of FIPS 204, written out
    as the standards have them, against the direct matrices, forward y_k = sum_j x_j zeta^(j (2k + 1))
    and inverse y_k = zeta^(-k) / n sum_j x_j zeta^(-2jk), at the bit-reversed places; the inverse
    against the forward transform that it undoes; the direct matrices against the two stages; the
    references of every sub-transform against its inputs; the numbers of the Definitions;
 C. the exact patterns: every set of four and of five points with the kernel of its syndromes, and
    every value of the alphabet at its first point (no logarithm and no arc is used for the counts);
    for 3329 also by the decision on every triple of values of the alphabet;
 D. the decisions: every pair of errors with values in the alphabet is written into a table with its
    four syndromes, and an output is looked up there; a plain search over places and values gives the
    same. Rule 7 is this table without the pairs of equal values half a turn apart;
 E. instances built again from their seeds, one for every transform, device and calibration, with
    every law and time (three of the five times for the forward transform of ML-DSA): each slice and
    input digit is one conversion of the whole column current to an integer, the codes are added up
    to the output, and the syndromes are those of a circuit, the weighted outputs less r times an
    input. Every count of the records is compared;
 F. the wrong repairs of three references: every transform with one is built again, and its wrong
    coefficients are counted and looked up in the alphabet;
 G. system.csv, stages.csv and summary.csv from the records, every column;
 H. the gates;
 I. the Record: its three tables cell by cell, and every sentence rebuilt from my values. A sentence
    that I do not state here, or a number left over, is a failure.
"""
import argparse
import csv
import hashlib
import itertools
import json
import math
import os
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

import E25_measured_devices as E25  # noqa: E402
from pcm_ntt.stats import ratio_bootstrap  # noqa: E402

PROTOCOL = "experiments/E29.2/E29_2_protocol.md"
COUNTS_E27_1 = "results/E27.1/20261226_0315/counts.csv"
DEVICES = ("hermes1", "hermes2", "pcmlike")
CALIBRATIONS = ("two-point, population", "two-point, per line")
SHORT = ("population", "per line")
TIMES = ("0", "1 h", "1 day", "30 days", "1 year")
SCHEMES = ("3 references", "4 references, rule 5", "4 references, rule 7")
RIGHT, REPAIRED, RECOMPUTED, SILENT, WRONG_REPAIR, FALSE_ALARM = range(6)
INSTANCES, BATCH, SEED, INPUT_SEED = 64, 512, 2920, 2921
COUNTS = ("blocks", "events", "erroneous", "missed_by_s0", "wrong", "wrong_with_s0")
TABLES = ("patterns", "system", "stages", "summary")
PLAN = {"BATCH": BATCH, "CALIBRATIONS": list(CALIBRATIONS), "CELL_BITS": 1, "DAC_BITS": 1, "DEVICES": list(DEVICES),
        "INPUT_SEED": INPUT_SEED, "INSTANCES": INSTANCES, "SEED": SEED, "TRANSFORMS": {
            "ML-KEM": {"q": 3329, "n": 128, "zeta": 17, "stages": [16, 8], "laws": ["CBD(2)", "uniform"], "parts": 2},
            "ML-DSA": {"q": 8380417, "n": 256, "zeta": 1753, "stages": [16, 16], "laws": ["uniform(2)", "uniform"], "parts": 1},
            "ML-KEM inverse": {"q": 3329, "n": 128, "zeta": 17, "stages": [16, 8], "laws": ["uniform"], "parts": 2, "inverse": True},
            "ML-DSA inverse": {"q": 8380417, "n": 256, "zeta": 1753, "stages": [16, 16], "laws": ["uniform"], "parts": 1,
                               "inverse": True}}}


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

    def total(self):
        self.say(f"TOTAL  {self.passed} PASS, {len(self.failed)} FAIL")


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------- the transforms of the standards
def reversed_bits(i, bits):
    return int(format(i, f"0{bits}b")[::-1], 2)


def fips203_algorithm_9(f):
    """NTT of ML-KEM of the columns of f (256 coefficients), in the order of the standard."""
    q, f, i, length = 3329, f.copy() % 3329, 1, 128
    while length >= 2:
        for start in range(0, 256, 2 * length):
            z, i = pow(17, reversed_bits(i, 7), q), i + 1
            t = z * f[start + length:start + 2 * length] % q
            f[start + length:start + 2 * length] = (f[start:start + length] - t) % q
            f[start:start + length] = (f[start:start + length] + t) % q
        length //= 2
    return f


def fips204_algorithm_41(w):
    """NTT of ML-DSA of the columns of w (256 coefficients), in the order of the standard."""
    q, w, m, length = 8380417, w.copy() % 8380417, 0, 128
    while length >= 1:
        for start in range(0, 256, 2 * length):
            m += 1
            t = pow(1753, reversed_bits(m, 8), q) * w[start + length:start + 2 * length] % q
            w[start + length:start + 2 * length] = (w[start:start + length] - t) % q
            w[start:start + length] = (w[start:start + length] + t) % q
        length //= 2
    return w


def fips203_algorithm_10(f):
    """Inverse NTT of ML-KEM of the columns of f, its inputs in the order of the standard."""
    q, f, i, length = 3329, f.copy() % 3329, 127, 2
    while length <= 128:
        for start in range(0, 256, 2 * length):
            z, i, t = pow(17, reversed_bits(i, 7), q), i - 1, f[start:start + length].copy()
            f[start:start + length] = (t + f[start + length:start + 2 * length]) % q
            f[start + length:start + 2 * length] = z * (f[start + length:start + 2 * length] - t) % q
        length *= 2
    return f * 3303 % q


def fips204_algorithm_42(w):
    """Inverse NTT of ML-DSA of the columns of w, its inputs in the order of the standard."""
    q, w, m, length = 8380417, w.copy() % 8380417, 256, 1
    while length < 256:
        for start in range(0, 256, 2 * length):
            m, t = m - 1, w[start:start + length].copy()
            w[start:start + length] = (t + w[start + length:start + 2 * length]) % q
            w[start + length:start + 2 * length] = -pow(1753, reversed_bits(m, 8), q) * (t - w[start + length:start + 2 * length]) % q
        length *= 2
    return w * 8347681 % q


class Stage:
    """The sub-transform with the points g_i: the matrix F[i][a] = g_i^a that the array holds, and its check."""

    def __init__(self, q, points, rule_7=True):
        self.q, self.points, self.r, self.bits = q, points, len(points), q.bit_length()
        self.F = np.array([[pow(g, a, q) for a in range(self.r)] for g in points], dtype=np.int64)
        self.C = np.array([[pow(g, -k, q) for g in points] for k in range(4)], dtype=np.int64)
        self.slices = [self.F >> s & 1 for s in range(self.bits)]
        self.span = 2 * (self.bits - 1)                               # largest exponent of a slice and a digit
        self.A = np.array(sorted({v for e in range(self.span + 1) for v in (pow(2, e, q), q - pow(2, e, q))}), dtype=np.int64)
        self.rule_7 = rule_7
        self._pairs()

    def _pairs(self):
        """Every pattern of two errors with values in A, sorted by one key of 64 bits of its four syndromes."""
        i, j = np.array(list(itertools.combinations(range(self.r), 2))).T
        i, j, a, b = (v.ravel() for v in np.broadcast_arrays(
            i[:, None, None], j[:, None, None], self.A[None, :, None], self.A[None, None, :]))
        S = (self.C[:, i] * a + self.C[:, j] * b) % self.q
        key = self.key(S)
        order = np.argsort(key)
        self.pair_key, self.pair_S, self.pair = key[order], S[:, order], np.stack([i, j, a, b])[:, order]
        self.keys_differ = bool((self.pair_key[1:] != self.pair_key[:-1]).all())
        self.half_turn = (self.pair[1] - self.pair[0] == self.r // 2) & (self.pair[2] == self.pair[3])

    @staticmethod
    def key(S):
        mix = np.array([0x9E3779B97F4A7C15, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9, 0x27D4EB2F165667C5], dtype=np.uint64)
        return (S.astype(np.uint64) * mix[:, None]).sum(0, dtype=np.uint64)

    def one_error(self, S, references):
        """Place of the one error that gives these syndromes, every place tried; -1 where there is none."""
        place = np.full(S.shape[1], -1)
        for i in range(self.r):
            fits = S[0] != 0
            for k in range(1, references):
                fits &= S[k] == S[0] * self.C[k, i] % self.q
            place[fits] = i
        return place

    def pair_of(self, S):
        """Row of the table of pairs with these four syndromes; -1 where there is none."""
        key = self.key(S)
        n = np.minimum(np.searchsorted(self.pair_key, key), len(self.pair_key) - 1)
        return np.where((self.pair_S[:, n] == S).all(0), n, -1)

    def outcomes(self, S, e):
        """Outcome of every sub-transform under the three schemes, from its syndromes S and its true error e."""
        wrong, out = e.any(0), np.full((3, S.shape[1]), RECOMPUTED)
        for k, references in enumerate((3, 4, 4)):
            clean, place, fixed = ~S[:references].any(0), self.one_error(S, references), e.copy()
            done, at = place >= 0, np.flatnonzero(place >= 0)
            fixed[place[at], at] = (fixed[place[at], at] - S[0, at]) % self.q
            if k:
                rest = np.flatnonzero(~clean & ~done)
                n = self.pair_of(S[:, rest])
                take = n >= 0
                if k == 2 and self.rule_7:
                    take &= ~self.half_turn[n]
                rest, n = rest[take], n[take]
                for one in (0, 1):                                    # the table has i, j and then their values
                    row = self.pair[one, n]
                    fixed[row, rest] = (fixed[row, rest] - self.pair[one + 2, n]) % self.q
                done[rest] = True
            bad = fixed.any(0)
            out[k, done & ~bad], out[k, done & bad] = REPAIRED, WRONG_REPAIR
            out[k, clean & wrong], out[k, clean & ~wrong] = SILENT, RIGHT
            out[k, ~clean & ~wrong] = FALSE_ALARM
        return out


class Standard:
    """One transform of a standard as a direct matrix and in two stages, n = r1 r2, j = r2 a + b, k = k1 + r1 k2.

    Forward: y_k = sum_j x_j zeta^(j (2k + 1)). Inverse: y_k = zeta^(-k) / n sum_j x_j zeta^(-2jk)."""

    def __init__(self, name, second_root=1, rule_7=True):
        p = PLAN["TRANSFORMS"][name]
        self.name, self.q, self.n, self.zeta, self.parts, self.laws, self.inverse = (
            name, p["q"], p["n"], p["zeta"], p["parts"], p["laws"], p.get("inverse", False))
        self.standard = name.split()[0]
        self.r1, self.r2 = p["stages"]
        q, n, r1, r2 = self.q, self.n, self.r1, self.r2
        power = [1]
        for _ in range(2 * n - 1):
            power.append(power[-1] * self.zeta % q)
        power, k, j = np.array(power, dtype=np.int64), np.arange(n), np.arange(n)
        k1, k2, b = np.arange(r1), np.arange(r2), np.arange(r2)
        # exponents of zeta: of the direct matrix, of the points of both stages and of the products between them [k1, b];
        # `second_root` other than 1 is one of the errors that the self-test plants
        if self.inverse:
            scale = pow(n, -1, q)
            direct, one, two, between = -2 * np.outer(k, j) - k[:, None], -2 * r2 * k1, -2 * r1 * k2, -2 * np.outer(k1, b)
            self.last = scale * power[-k % (2 * n)] % q                  # one product for every output at the end
        else:
            scale = 1
            direct, one, two, between = np.outer(2 * k + 1, j), r2 * (2 * k1 + 1), 2 * r1 * k2, np.outer(2 * k1 + 1, b)
            self.last = np.ones(n, dtype=np.int64)
        self.W = scale * power[direct % (2 * n)] % q
        self.stages = [Stage(q, power[one % (2 * n)].tolist(), rule_7), Stage(q, power[second_root * two % (2 * n)].tolist(), rule_7)]
        self.T = power[between % (2 * n)]
        self.per_part = (r2, r1)                                      # sub-transforms of a stage for one part

    def first_inputs(self, x):
        """Inputs of the first stage, x[r2 a + b] of column t at [a, t r2 + b]."""
        B = x.shape[1]
        return x.reshape(self.r1, self.r2, B).transpose(0, 2, 1).reshape(self.r1, B * self.r2)

    def second_inputs(self, y, B):
        """Inputs of the second stage from the outputs [k1, t r2 + b] of the first, at [b, t r1 + k1]."""
        u = y.reshape(self.r1, B, self.r2) * self.T[:, None, :] % self.q
        return u.transpose(2, 1, 0).reshape(self.r2, B * self.r1)

    def in_stages(self, x):
        B, (one, two) = x.shape[1], self.stages
        y = two.F @ self.second_inputs(one.F @ self.first_inputs(x) % self.q, B) % self.q            # [k2, t r1 + k1]
        return self.last[:, None] * y.reshape(self.r2, B, self.r1).transpose(0, 2, 1).reshape(self.n, B) % self.q


# ---------------------------------------------------------------- my array
def programmed(stage, device, calibration, level, rng):
    """Cells of an array as the converter sees them, G[time][slice x row, input]: conductances of E25 less the
    offset and over the gain, those of the population or of my least-squares line through the cells of every
    output line (a line with one level takes the other constant from the population)."""
    dev, G = E25.MODELS[device], [[] for _ in TIMES]
    for w in stage.slices:
        for t, g in enumerate(E25.conductance(dev, w.astype(float), rng)):
            lo, hi = level[t]
            if calibration == CALIBRATIONS[0]:
                G[t].append((g - lo) / (hi - lo))
                continue
            lines = []
            for u, c in zip(w, g):
                if u.min() < u.max():
                    gain, offset = np.polyfit(u, c, 1)
                elif u.max() > 0:
                    gain, offset = c.mean() - lo, lo
                else:
                    gain, offset = hi - lo, c.mean()
                lines.append((c - offset) / gain)
            G[t].append(np.array(lines))
    return [np.concatenate(v) for v in G]


def through_the_array(stage, G, x, size=128):
    """Outputs mod q of the columns of x and the number of wrong codes. Every slice and input digit is one
    conversion of the current of a line to the nearest integer; the codes are added with their weights."""
    r, W, B = stage.r, stage.bits, x.shape[1]
    cells, weight = np.concatenate(stage.slices).astype(float), 2.0 ** np.arange(W)
    code, right, y, events = np.empty((W * r, size)), np.empty((W * r, size)), np.empty((r, B), dtype=np.int64), 0
    for start in range(0, B, size):
        total = np.zeros((W * r, size))
        for d in range(W):
            on = (x[:, start:start + size] >> d & 1).astype(float)
            np.matmul(G, on, out=code)
            np.floor(code + 0.5, out=code)
            np.matmul(cells, on, out=right)
            events += int(np.count_nonzero(code != right))
            total += code * weight[d]
        y[:, start:start + size] = np.tensordot(weight, total.reshape(W, r, size), 1).astype(np.int64)   # below 2^53
    return y % stage.q, events


def polynomials(law, q, shape, rng):
    """Residues of one law, one part of a polynomial per column."""
    if law == "uniform":
        return rng.integers(0, q, shape)
    if law == "CBD(2)":
        bits = rng.integers(0, 2, (4,) + shape)
        return (bits[0] + bits[1] - bits[2] - bits[3]) % q
    assert law == "uniform(2)"
    return rng.integers(-2, 3, shape) % q


class Builder:
    """Instances from their seeds; every result is kept, for the self-test."""

    def __init__(self, stds):
        self.stds, self.levels, self.results, self.at, self.arrays = stds, {}, {}, None, None

    def cells(self, t, d, c, k):
        if self.at != (t, d, c, k):
            if d not in self.levels:
                self.levels[d] = [(m[0], m[1]) for m in E25.calibration(DEVICES[d], 1)]
            self.arrays = [programmed(stage, DEVICES[d], CALIBRATIONS[c], self.levels[d],
                                      np.random.default_rng([SEED, t, d, c, k, s]))
                           for s, stage in enumerate(self.stds[t].stages)]
            self.at = (t, d, c, k)
        return self.arrays

    def result(self, t, d, c, k, law, j):
        if (t, d, c, k, law, j) not in self.results:
            std = self.stds[t]
            x = polynomials(std.laws[law], std.q, (std.n, std.parts * BATCH),
                            np.random.default_rng([INPUT_SEED, SEED, t, d, c, k, law, j]))
            self.results[t, d, c, k, law, j] = self.run(std, [G[j] for G in self.cells(t, d, c, k)], x)
        return self.results[t, d, c, k, law, j]

    @staticmethod
    def run(std, arrays, x):
        """Every count of the records for one batch; part p of polynomial t is column p BATCH + t."""
        out = dict(blocks=np.zeros((2, 3, 6), int), events=[], erroneous=[], missed_by_s0=[], ones=[], repairs=[], pairs=[])
        failed, passed, u = np.zeros((4, BATCH), bool), np.zeros(BATCH, bool), std.first_inputs(x)
        for s, (stage, G, per) in enumerate(zip(std.stages, arrays, std.per_part)):
            y, events = through_the_array(stage, G, u)
            right = stage.F @ u % stage.q
            S, e = (stage.C @ y - stage.r * u[:4]) % stage.q, (y - right) % stage.q
            wrong, verdict, of = e.any(0), stage.outcomes(S, e), np.arange(u.shape[1]) // per % BATCH
            out["events"].append(events)
            out["erroneous"].append(int(wrong.sum()))
            missed = e[:, wrong & (S[0] == 0)]
            out["missed_by_s0"].append(missed.shape[1])
            # two wrong coefficients with values of A among them; with s_0 = 0 the values are opposite
            out["pairs"].append(int(((np.count_nonzero(missed, axis=0) == 2) & ((missed == 0) | np.isin(missed, stage.A)).all(0)).sum()))
            out["ones"].append(float(np.mean([(u >> d & 1).mean() for d in range(stage.bits)])))
            out["blocks"][s] = [np.bincount(v, minlength=6) for v in verdict]
            for k in range(3):
                failed[k, of[(verdict[k] == SILENT) | (verdict[k] == WRONG_REPAIR)]] = True
            failed[3, of[wrong]] = True                               # the last place: no check at all
            passed[of[wrong & (S[0] == 0)]] = True
            for c in np.flatnonzero(verdict[0] == WRONG_REPAIR):
                out["repairs"].append((s, [int(v) for v in e[e[:, c] > 0, c]]))
            u = std.second_inputs(right, x.shape[1]) if s == 0 else u
        out["wrong"], out["wrong_with_s0"] = failed.sum(1), int(passed.sum())
        return out


# ---------------------------------------------------------------- A. the run
def section_run(rep, run, log):
    rep.say("A. the run")
    cfg = json.loads((run / "config.json").read_text())
    differ = [k for k in PLAN if cfg["config"].get(k) != PLAN[k]]
    rep.item("the plan is that of the protocol", not differ and set(cfg["config"]) == set(PLAN), f"{len(PLAN)} entries"
             + (f", differ: {differ}" if differ else ""))
    changed = [f for f, h in cfg["files"].items() if not (ROOT / f).exists() or sha256(ROOT / f) != h]
    rep.item("the code of the run is the code of the repository", cfg["files"] and not changed,
             f"{len(cfg['files'])} hashes" + (f", differ: {changed}" if changed else ""))
    text = [re.sub(r"^\[[^]]*\] ", "", v) for v in log.splitlines()]
    text = text[max(k for k, v in enumerate(text) if v.startswith(f"E29.2 run {run.name}")):]      # the last part of the run
    for name in TABLES:
        rows = read_csv(run / f"{name}.csv")
        at = text.index(name) + 1 if name in text else 0
        shown = [re.split(r"\s{2,}", v.strip()) for v in text[at:at + len(rows) + 1]]
        rep.item(f"{name}.csv is the table of the log", at and shown == [list(rows[0])] + [list(r.values()) for r in rows],
                 f"{len(rows)} rows, {len(rows[0])} columns")


# ---------------------------------------------------------------- B. the transforms
def share_of_ones(law, q):
    """Expected share of ones among the bits of a residue; law: the chance of every small value, or None for uniform."""
    bits = q.bit_length()
    if law is None:
        return sum(int((np.arange(q) >> d & 1).sum()) for d in range(bits)) / q / bits
    return sum(p * bin(v % q).count("1") for v, p in law.items()) / bits


def section_transforms(rep, stds, protocol):
    rep.say("B. the transforms")
    rng = np.random.default_rng(29201)
    for std, back, forward, inverse, texts in (
            (stds[0], stds[2], fips203_algorithm_9, fips203_algorithm_10, ("Algorithm 9 of FIPS 203", "Algorithm 10")),
            (stds[1], stds[3], fips204_algorithm_41, fips204_algorithm_42, ("Algorithm 41 of FIPS 204", "Algorithm 42"))):
        q, n, parts = std.q, std.n, std.parts
        f = np.concatenate([np.eye(256, dtype=np.int64), rng.integers(0, q, (256, 64))], axis=1)
        place, y = [reversed_bits(i, n.bit_length() - 1) for i in range(n)], forward(f)
        what = f"256 unit vectors and 64 random polynomials, {parts} x {n} points"
        rep.item(f"{std.name}: {texts[0]} is the direct matrix, in bit-reversed order", all(
            np.array_equal(y[k::parts], (std.W @ f[k::parts] % q)[place]) for k in range(parts)), what)
        # the inverse takes its inputs in natural order: input `place[i]` of the matrix is input i of the standard
        natural, z = np.empty_like(f), inverse(f)
        for k in range(parts):
            natural[k::parts][place] = f[k::parts]
        rep.item(f"{back.name}: {texts[1]} is the direct matrix of the inverse, its inputs in bit-reversed order", all(
            np.array_equal(z[k::parts], back.W @ natural[k::parts] % q) for k in range(parts)), what)
        undone = all(np.array_equal(back.W @ (std.W @ f[k::parts] % q) % q, f[k::parts]) for k in range(parts))
        rep.item(f"{back.name}: it undoes the forward transform, as the direct matrices, in stages and by the algorithms",
                 undone and np.array_equal(inverse(y), f) and np.array_equal(back.W @ std.W % q, np.eye(n, dtype=np.int64)) and all(
                     np.array_equal(back.in_stages(std.in_stages(f[k::parts])), f[k::parts]) for k in range(parts)), what)
    for std in stds:
        x = np.concatenate([np.eye(std.n, dtype=np.int64), rng.integers(0, std.q, (std.n, 64 * std.parts))], axis=1)
        same = (std.in_stages(x) == std.W @ x % std.q).all(0)
        rep.item(f"R0, {std.name}: the two stages give the direct matrix", same.all() and pow(std.zeta, std.n, std.q) == std.q - 1,
                 f"{std.r1} x {std.r2} points, {std.n} unit vectors and {64 * std.parts} random inputs, "
                 f"{int((~same).sum())} differ; zeta^{std.n} = -1")
        for s, stage in enumerate(std.stages):
            expected = stage.r * np.eye(4, stage.r, dtype=np.int64)
            rep.item(f"{std.name}, stage {s + 1}: the four references of the sub-transform collapse to {stage.r} times one input",
                     np.array_equal(stage.C @ stage.F % stage.q, expected) and len(set(stage.points)) == stage.r,
                     f"{stage.r} points, {stage.bits} slices and {stage.bits} digits, {len(stage.A)} values of the alphabet")
    between = [int((std.T != 1).sum()) * std.parts for std in stds]
    end = {int((std.last != 1).sum()) * std.parts for std in stds[2:]}

    def binomial(eta):
        return {k: math.comb(2 * eta, eta + k) / 4 ** eta for k in range(-eta, eta + 1)}

    def even(eta):
        return {k: 1 / (2 * eta + 1) for k in range(-eta, eta + 1)}
    kem, dsa = stds[0].q, stds[1].q
    match_sentences(rep, "Definitions", re.sub(r"\s+", " ", protocol.split("## Definitions")[1].split("\n## ")[0]), [
        ("products other than 1 between the stages", True, [(
            "(forward {} for a polynomial of ML-KEM and {} for one of ML-DSA; inverse {} and {}, and {} more at its end)",
            between + [min(end)], len(end) == 1)]),
        ("ones among the input bits of the laws", True, [(
            "CBD(2) {}, uniform on -2 to 2 mod 8 380 417 {}, uniform {} and {}. The other small laws of the standards lie between "
            "these (CBD(3) {}, uniform on -4 to 4 {}, from the residues of their values)",
            [share_of_ones(binomial(2), kem), share_of_ones(even(2), dsa), share_of_ones(None, kem), share_of_ones(None, dsa),
             share_of_ones(binomial(3), kem), share_of_ones(even(4), dsa)], True)])])


# ---------------------------------------------------------------- C. the exact patterns
def inverse_mod(a, q):
    out, p = np.ones_like(a), q - 2
    while p:
        if p & 1:
            out = out * a % q
        a, p = a * a % q, p >> 1
    return out


def kernels(stage, size):
    """All sets of `size` points and for each the values m that give size - 1 zero syndromes, one vector up to a factor."""
    sets, z, q = np.array(list(itertools.combinations(range(stage.r), size))), stage.C[1], stage.q
    m = np.ones_like(sets)
    for k in range(size):
        for o in range(size):
            if o != k:
                m[:, k] = m[:, k] * (z[sets[:, k]] - z[sets[:, o]]) % q
    m = inverse_mod(m, q)
    assert m.all() and all(not (m * stage.C[p][sets] % q).sum(1).__mod__(q).any() for p in range(size - 1))
    return sets, m


def exponents_of_two(q):
    """h, the smallest h with 2^h = +-1, and for every residue v its x < h with v = +-2^x, or -1."""
    power = np.ones(1, dtype=np.int64)
    while not np.isin(power[1:], (1, q - 1)).any():
        power = np.concatenate([power, power * pow(2, len(power), q) % q])
    h = 1 + int(np.flatnonzero(np.isin(power[1:], (1, q - 1)))[0])
    x = np.full(q, -1, dtype=np.int64)
    x[power[:h]] = x[q - power[:h]] = np.arange(h)
    return h, x


def table_patterns(stds):
    rows, of_two = [], {}
    for std in stds:
        if std.q not in of_two:
            of_two[std.q] = exponents_of_two(std.q)
        h, x = of_two[std.q]
        for s, stage in enumerate(std.stages):
            q, r, A, inA = std.q, stage.r, stage.A, np.zeros(std.q, bool)
            inA[A] = True

            def all_in_A(m):
                """Factors that bring every column of m into A: the value of the first column runs over A."""
                factor = A[None, :] * inverse_mod(m[:, 0], q)[:, None] % q
                return int(np.all([inA[factor * m[:, k, None] % q] for k in range(m.shape[1])], axis=0).sum())
            _, four = kernels(stage, 4)
            sets, five = kernels(stage, 5)
            triples, silent = sum(all_in_A(np.delete(four, k, axis=1)) for k in range(4)), all_in_A(four)
            e = np.sort(x[five * inverse_mod(five[:, 0], q)[:, None] % q], axis=1)
            arc = h - np.diff(np.concatenate([e, e[:, :1] + h], axis=1), axis=1).max(1)
            use = (sets[:, 0] == 0) & (e[:, 0] >= 0)                  # sets with coordinate 0, every ratio +-2^x
            shortest = np.flatnonzero(use)[arc[use].argmin()]
            rows.append({
                "group": "stage", "check": f"{std.name}, stage {s + 1} of {r} points", "q": q, "points": r, "alphabet": len(A),
                "largest_exponent": stage.span, "triples_taken_as_one": triples,
                "share": f"{triples / (math.comb(r, 3) * len(A) ** 3):.4e}", "share_for_any_values": f"{(r - 3) / (q - 1) ** 2:.4e}",
                "ratio": f"{triples / (math.comb(r, 3) * len(A) ** 3) * (q - 1) ** 2 / (r - 3):.3f}", "silent_quadruples": silent,
                "share_silent": f"{silent / (math.comb(r, 4) * len(A) ** 4):.4e}", "pairs_in_silent_quadruples": 6 * silent,
                "sets_of_five": int((sets[:, 0] == 0).sum()), "ratios_powers_of_2": int(use.sum()), "patterns_of_five": all_in_A(five),
                "smallest_arc_of_five": int(arc[shortest]), "at_coordinates": " ".join(map(str, sets[shortest]))})
    return rows


def triples_by_decision(stage):
    """Triples of values of the alphabet that three references repair as one error, by the decision itself, over the sets
    of three points with point 0 (a shift of the points keeps the number), scaled to all sets."""
    a, b, c = (v.ravel() for v in np.meshgrid(stage.A, stage.A, stage.A, indexing="ij"))
    found, done = 0, 0
    for i, j in itertools.combinations(range(1, stage.r), 2):
        S = np.stack([stage.C[k, 0] * a + stage.C[k, i] * b + stage.C[k, j] * c for k in range(3)]) % stage.q
        found, done = found + int((stage.one_error(S, 3) >= 0).sum()), done + len(a)
    return found * stage.r / 3, done


def section_patterns(rep, stds, mine, theirs):
    rep.say("C. the exact patterns")
    compare_table(rep, "patterns", mine, theirs)
    for t, s in itertools.product((0, 2), (0, 1)):
        found, done = triples_by_decision(stds[t].stages[s])
        rep.item(f"{stds[t].name}, stage {s + 1}: the decision on every triple of the alphabet gives the same number",
                 found == int(theirs[2 * t + s]["triples_taken_as_one"]),
                 f"{done} triples with point 0, {found:.0f} taken as one error in all")


# ---------------------------------------------------------------- D. the decisions
def plain_search(stage, S):
    """Decision of rule 5 on one set of four syndromes, every place and every value of the alphabet tried."""
    q, S = stage.q, [int(v) for v in S]
    if not any(S):
        return "clean"
    C, A = stage.C.tolist(), set(stage.A.tolist())
    found = [((i, S[0]),) for i in range(stage.r) if S[0] and all(S[k] == S[0] * C[k][i] % q for k in range(4))]
    if not found:
        found = [((i, a), (j, (S[0] - a) % q)) for i, j in itertools.combinations(range(stage.r), 2) for a in A
                 if (S[0] - a) % q in A and all((C[k][i] * a + C[k][j] * (S[0] - a)) % q == S[k] for k in (1, 2, 3))]
    assert len(found) <= 1
    return found[0] if found else "rejected"


def section_decisions(rep, stds, patterns=12):
    rep.say("D. the decisions")
    rng = np.random.default_rng(29202)
    for std in stds:
        for s, stage in enumerate(std.stages):
            q, r, e = std.q, stage.r, np.zeros((stage.r, 5 * patterns), dtype=np.int64)
            for c in range(e.shape[1]):                               # 1, 2 or 3 values of A, 2 or 3 values of any kind
                kind = c % 5
                at = rng.permutation(r)[:(1, 2, 3, 2, 3)[kind]]
                e[at, c] = rng.choice(stage.A, len(at)) if kind < 3 else rng.integers(1, q, len(at))
            i, a = rng.integers(0, r // 2, patterns), rng.choice(stage.A, patterns)
            half = np.zeros((r, patterns), dtype=np.int64)            # equal values half a turn apart
            half[i, np.arange(patterns)] = half[i + r // 2, np.arange(patterns)] = a
            S = stage.C @ np.concatenate([e, half], axis=1) % q
            place, n = stage.one_error(S, 4), stage.pair_of(S)
            table = [((int(p), int(v)),) if p >= 0 else tuple((int(stage.pair[k, m]), int(stage.pair[k + 2, m])) for k in (0, 1))
                     if m >= 0 else "rejected" for p, m, v in zip(place, n, S[0])]
            differ = sum(plain_search(stage, v) != w for v, w in zip(S.T, table))
            # no pattern but equal values half a turn apart has s_1 = s_3 = 0
            even = (stage.pair_S[1] == 0) & (stage.pair_S[3] == 0)
            rep.item(f"{std.name}, stage {s + 1}: the table of the pairs decides as a search over all places and values",
                     differ == 0 and stage.keys_differ and np.array_equal(even, stage.half_turn),
                     f"{S.shape[1]} patterns, {differ} differ; {len(stage.pair_key)} pairs, all with different syndromes; the "
                     f"{int(even.sum())} with s_1 = s_3 = 0 are the equal values half a turn apart")


# ---------------------------------------------------------------- E. instances built again
def section_deviations(rep, builder):
    """The cells after my least-squares lines against the deviations that E25 gives, at one instance."""
    for c in (0, 1):
        worst = 0.0
        for t, std in enumerate(builder.stds):
            for s, stage in enumerate(std.stages):
                D = E25.deviations(SimpleNamespace(slices=stage.slices), DEVICES[1], 1, E25.calibration(DEVICES[1], 1),
                                   np.random.default_rng([SEED, t, 1, c, 0, s]), CALIBRATIONS[c], None)
                worst = max(worst, *(np.abs(G - np.concatenate(stage.slices) - np.concatenate(d)).max()
                                     for G, d in zip(builder.cells(t, 1, c, 0)[s], D)))
        rep.item(f"my converter of the calibration '{CALIBRATIONS[c]}' leaves the deviations of E25", worst < 1e-9,
                 f"{DEVICES[1]}, instance 0, both stages of both transforms, five times; largest difference below 1e-9 levels"
                 if worst < 1e-9 else f"largest difference {worst:.1e} levels")


def key_of(std, d, c, name):
    return f"{std.name}_{DEVICES[d]}_{c}_{name}"


def cases_of(stds):
    return itertools.product(range(len(stds)), range(len(DEVICES)), range(len(CALIBRATIONS)))


def the_sample(stds, only=None):
    """One instance for every transform, device and calibration, spread over the 64, and its times. The forward transform of
    ML-DSA takes three of them in turn, so that both calibrations have every time."""
    out = [(t, d, c, (17 + 23 * n) % INSTANCES, ((0, 2, 4), (0, 1, 3))[(d + c) % 2] if stds[t].name == "ML-DSA" else tuple(range(5)))
           for n, (t, d, c) in enumerate(cases_of(stds))]
    return out if only is None else [out[k] for k in only]


def section_instances(rep, builder, records, sample):
    for t, d, c, k, times in sample:
        std, numbers, differ = builder.stds[t], 0, []
        for law, j in itertools.product(range(len(std.laws)), times):
            r = builder.result(t, d, c, k, law, j)
            for name in COUNTS + (("ones",) if j == 0 else ()):
                theirs = records[key_of(std, d, c, name)][k, law] if name == "ones" else records[key_of(std, d, c, name)][k, law, j]
                mine = np.array(r[name])
                numbers += mine.size
                if not (np.allclose(mine, theirs, rtol=0, atol=1e-12) if name == "ones" else np.array_equal(mine, theirs)):
                    differ.append(f"{std.laws[law]}, {TIMES[j]}: {name}")
        rep.item(f"{std.name}, {DEVICES[d]}, {SHORT[c]}, instance {k} built again", not differ,
                 f"{', '.join(std.laws)}, {len(times)} times, {numbers} counts, {len(differ)} differ"
                 + ("; " + "; ".join(differ[:4]) if differ else ""))


def misses(builder, sample):
    """For every transform the sub-transforms that s_0 misses in the instances of the sample: those with exactly two wrong
    coefficients, of opposite values of the alphabet, and all."""
    out = {std.name: [0, 0] for std in builder.stds}
    for t, d, c, k, times in sample:
        for law, j in itertools.product(range(len(builder.stds[t].laws)), times):
            r = builder.result(t, d, c, k, law, j)
            out[builder.stds[t].name][0] += sum(r["pairs"])
            out[builder.stds[t].name][1] += sum(r["missed_by_s0"])
    return out


def section_misses(rep, builder, sample):
    found = misses(builder, sample)
    two, every = (sum(v[k] for v in found.values()) for k in (0, 1))
    rep.item("most of what s_0 misses has two wrong coefficients with opposite values of the alphabet, in every transform",
             all(a > b / 2 for a, b in found.values() if b),
             f"{two} of {every} in the {len(sample)} instances above: " + ", ".join(f"{k} {a} of {b}" for k, (a, b) in found.items()))


# ---------------------------------------------------------------- F. the wrong repairs
def places_of_wrong_repairs(stds, records):
    out = []
    for t, d, c in cases_of(stds):
        n = records[key_of(stds[t], d, c, "blocks")][..., 0, WRONG_REPAIR].sum(-1)
        out += [(t, d, c, int(k), int(law), int(j)) for k, law, j in zip(*np.nonzero(n))]
    return out


def section_wrong_repairs(rep, builder, records):
    """Every wrong repair of three references with its wrong coefficients; returns one row for each."""
    rep.say("F. the wrong repairs of three references")
    rows, differ, places = [], [], places_of_wrong_repairs(builder.stds, records)
    for t, d, c, k, law, j in places:
        std, r = builder.stds[t], builder.result(t, d, c, k, law, j)
        differ += [(std.name, DEVICES[d], c, k, law, j, n) for n in COUNTS
                   if not np.array_equal(np.array(r[n]), records[key_of(std, d, c, n)][k, law, j])]
        for s, values in r["repairs"]:
            outside = int((~np.isin(values, std.stages[s].A)).sum())
            rows.append(dict(transform=std.name, stage=s + 1, inputs=std.laws[law], wrong=len(values), outside=outside))
            rep.say(f"      {std.name}, {std.laws[law]}, {DEVICES[d]}, {SHORT[c]}, {TIMES[j]}, instance {k}, stage {s + 1}: "
                    f"{len(values)} wrong coefficients, {outside} of them with a value outside the alphabet")
    counted = sum(int(records[k][..., 0, WRONG_REPAIR].sum()) for k in records if k.endswith("_blocks"))
    rep.item("every wrong repair of the records appears again, with every count of its instance, law and time",
             not differ and len(rows) == counted, f"{len(places)} instances, laws and times, {len(rows)} wrong repairs, "
             f"{counted} in the records, {len(differ)} counts differ")
    three = [r for r in rows if r["wrong"] == 3]
    more = [r["wrong"] for r in rows if r["wrong"] > 3]
    rep.item("each has more than three wrong coefficients, or three of which one at least has a value outside the alphabet",
             len(three) + len(more) == len(rows) and all(r["outside"] for r in three),
             f"{len(three)} with three, {len(more)} with {min(more, default=0)} to {max(more, default=0)}; "
             f"{sum(r['outside'] == 0 for r in rows)} with every value in the alphabet, "
             f"these with {sorted(r['wrong'] for r in rows if not r['outside'])}")
    return rows


# ---------------------------------------------------------------- G. the tables from the records
def binomial_below(k, n, p):
    """P(X <= k) of n draws with chance p."""
    return sum(math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p)
                        + (n - i) * math.log1p(-p)) for i in range(k + 1))


def limit(k, n, tail, upper=True):
    """End of the exact interval of a share k / n with `tail` beyond it."""
    lo, hi = 0.0, min(1.0, (k + 20 * math.sqrt(k + 1) + 20) / n)
    for _ in range(100):
        p = (lo + hi) / 2
        inside = binomial_below(k, n, p) > tail if upper else 1 - binomial_below(k - 1, n, p) < tail
        lo, hi = (p, hi) if inside else (lo, p)
    return lo


def upper_limit(k, n):
    """Upper end of the exact 95 % interval; for a count of 0 the one-sided limit, as in the tables of the run."""
    return 1 - 0.05 ** (1 / n) if k == 0 else limit(k, n, 0.025)


def table_system(stds, records):
    rows, n = [], INSTANCES * BATCH
    for t, d, c in cases_of(stds):
        std = stds[t]
        r = {name: records[key_of(std, d, c, name)].sum(0) for name in COUNTS}
        for law, j in itertools.product(range(len(std.laws)), range(len(TIMES))):
            blocks, row = r["blocks"][law, j].sum(0), {
                "transform": std.name, "inputs": std.laws[law], "device": DEVICES[d], "calibration": SHORT[c], "time": TIMES[j],
                "transforms": n, "events_stage_1": (r["events"][law, j, 0] / n, ".4g"),
                "events_stage_2": (r["events"][law, j, 1] / n, ".4g"), "wrong_without_check": (r["wrong"][law, j, 3] / n, ".4f"),
                "wrong_with_s0": int(r["wrong_with_s0"][law, j])}
            for k, scheme in enumerate(SCHEMES):
                row.update({f"wrong_{scheme}": int(r["wrong"][law, j, k]), f"repaired_{scheme}": (blocks[k, REPAIRED] / n, ".4g"),
                            f"recomputed_{scheme}": (blocks[k, RECOMPUTED] / n, ".4g")})
            rows.append(row)
    return rows


def table_stages(stds, records):
    """Uniform syndromes fit one error with a share r (q - 1) / q^3 under three references, and one error or two with values in A
    with (r (q - 1) + C(r, 2) |A|^2) / q^4 under four."""
    rows, cases = [], len(DEVICES) * len(CALIBRATIONS) * len(TIMES)
    for std in stds:
        for law, s in itertools.product(range(len(std.laws)), (0, 1)):
            z = {name: np.concatenate([records[key_of(std, d, c, name)] for d in range(3) for c in range(2)])
                 for name in ("blocks", "erroneous", "missed_by_s0", "ones")}
            wrong, missed = z["erroneous"][:, law, :, s].sum(1), z["missed_by_s0"][:, law, :, s].sum(1)
            rate, lo, hi = ratio_bootstrap(missed, wrong)             # over the 384 instances of the six cases
            blocks, q, r, m = z["blocks"][:, law, :, s].sum((0, 1)), std.q, std.stages[s].r, len(std.stages[s].A)
            row = {"transform": std.name, "inputs": std.laws[law], "stage": s + 1, "points": r,
                   "ones": (z["ones"][:, law, s].mean(), ".4f"),
                   "sub_transforms": cases * INSTANCES * BATCH * std.parts * std.per_part[s], "wrong": int(wrong.sum()),
                   "missed_by_s0": int(missed.sum()), "missed_share": (rate, ".3e"), "s0_times_q": (rate * q, ".3f"),
                   "lo": (lo * q, ".3f"), "hi": (hi * q, ".3f")}
            for k, scheme in enumerate(SCHEMES):
                row.update({f"silent_{scheme}": int(blocks[k, SILENT]), f"wrong_repair_{scheme}": int(blocks[k, WRONG_REPAIR])})
            rejected = int(blocks[1, RECOMPUTED])
            row.update(rejected_by_rule_5=rejected, expected_wrong_repair_3=(rejected * r * (q - 1) / q ** 3, ".2e"),
                       expected_wrong_repair_4=(rejected * (r * (q - 1) + math.comb(r, 2) * m ** 2) / q ** 4, ".2e"))
            rows.append(row)
    return rows


def table_summary(stds, records):
    """One row for every transform and law, and one for both laws of every forward transform."""
    rows = []
    for std, laws in [(std, [law]) for std in stds for law in range(len(std.laws))] + [(std, [0, 1]) for std in stds if not std.inverse]:
        r = {name: sum(records[key_of(std, d, c, name)][:, laws].sum((0, 1, 2)) for d in range(3) for c in range(2))
             for name in ("blocks", "wrong", "wrong_with_s0")}
        n, silent = 30 * INSTANCES * BATCH * len(laws), r["blocks"].sum(0)[:, SILENT]
        row = {"transform": std.name, "inputs": std.laws[laws[0]] if len(laws) == 1 else "all", "transforms": n,
               "wrong_without_check": int(r["wrong"][3]), "wrong_with_s0": int(r["wrong_with_s0"])}
        for k, scheme in enumerate(SCHEMES):
            w = int(r["wrong"][k])
            row.update({f"wrong_{scheme}": w, f"upper_limit_{scheme}": (upper_limit(w, n), ".2e"), f"silent_{scheme}": int(silent[k])})
        rows.append(row)
    return rows


def poisson_below(k, mean):
    """P(X <= k) of a Poisson count."""
    return sum(math.exp(-mean + i * math.log(mean) - math.lgamma(i + 1)) for i in range(k + 1))


def plain(value):
    return value[0] if isinstance(value, tuple) else value


def printed(value):
    """The ways my value can be printed, with a rounding error of the last bits on either side."""
    if not isinstance(value, tuple):
        return {str(value)}
    v, form = value
    return {format(v * f, form) for f in (1 - 1e-12, 1, 1 + 1e-12)}


def compare_table(rep, name, mine, theirs):
    """Every cell of a table as text."""
    same = len(mine) == len(theirs) and list(mine[0]) == list(theirs[0])
    differ = [f"row {n + 1}, {k}: mine {plain(a[k])}, theirs {b.get(k)}" for n, (a, b) in enumerate(zip(mine, theirs))
              for k in a if b.get(k) not in printed(a[k])]
    rep.item(f"{name}.csv: every cell recounted", same and not differ, f"{len(mine)} rows, {len(mine[0])} columns, "
             f"{len(mine) * len(mine[0])} cells, {len(differ)} differ" + ("; " + "; ".join(differ[:5]) if differ else ""))


def section_consistent(rep, stds, records):
    """What the counts of every instance, law and time owe each other."""
    names, faults, cells = {f"{std.name}_{d}_{c}_{n}" for std in stds for d in DEVICES for c in (0, 1) for n in COUNTS + ("ones",)}, [], 0
    for t, d, c in cases_of(stds):
        std = stds[t]
        r = {n: records[key_of(std, d, c, n)] for n in COUNTS}
        b, wrong = r["blocks"], r["erroneous"][..., None]
        cells += r["wrong_with_s0"].size
        size = np.array(std.per_part) * std.parts * BATCH
        bad = b[..., SILENT] + b[..., WRONG_REPAIR]                   # [instance, law, time, stage, scheme]
        for text, holds in (
                ("outcomes add up to the sub-transforms", b.sum(-1) == size[:, None]),
                ("the wrong ones are repaired, computed again, silent or wrongly repaired",
                 b[..., [REPAIRED, RECOMPUTED, SILENT, WRONG_REPAIR]].sum(-1) == wrong),
                ("no false alarm", b[..., FALSE_ALARM] == 0),
                ("wrong transforms against wrong sub-transforms", (r["wrong"][..., :3] <= bad.sum(3))
                 & ((r["wrong"][..., :3] > 0) == (bad.sum(3) > 0))),
                ("no check", (r["wrong"][..., 3] <= wrong[..., 0].sum(-1)) & ((r["wrong"][..., 3] > 0) == (wrong[..., 0].sum(-1) > 0))),
                ("s_0", (r["missed_by_s0"] <= r["erroneous"]).all(-1) & (r["wrong_with_s0"] <= r["missed_by_s0"].sum(-1))
                 & ((r["wrong_with_s0"] > 0) == (r["missed_by_s0"].sum(-1) > 0))),
                ("rule 7 gives up repairs of rule 5 and nothing else", (b[..., 2, REPAIRED] <= b[..., 1, REPAIRED])
                 & (b[..., 0, REPAIRED] <= b[..., 2, REPAIRED])),
                ("an event for every wrong sub-transform", r["erroneous"] <= r["events"])):
            if not np.all(holds):
                faults.append(f"{std.name}, {DEVICES[d]}, {SHORT[c]}: {text}")
    rep.item("records: the arrays of the 24 cases, and the counts of every instance, law and time fit together",
             set(records) == names and not faults, f"{len(records)} arrays, {cells} instances, laws and times, 8 relations"
             + ("; " + "; ".join(faults[:4]) if faults else ""))


# ---------------------------------------------------------------- H. the gates
def section_gates(rep, run, log, T, stages_agree):
    rep.say("H. the gates")
    cfg = json.loads((run / "config.json").read_text())["gates"]
    wrong, silent = ([sum(r[f"{what}_{scheme}"] for r in T["summary"] if r["inputs"] != "all") for scheme in SCHEMES]
                     for what in ("wrong", "silent"))
    mine = {"R0_stages_give_the_transform": (stages_agree, "section B"),
            "G1_no_pattern_of_five": (not any(r["patterns_of_five"] for r in T["patterns"]), f"0 patterns in {len(T['patterns'])} stages"),
            "G2_no_wrong_transform_with_four_references": (wrong[1] == wrong[2] == 0, f"{wrong[1]} with rule 5, {wrong[2]} with rule 7"),
            "G3_no_silent_sub_transform": (not any(silent), ", ".join(map(str, silent)) + " under the three schemes")}
    said = dict(re.findall(r"\] ([RG]\d_\w+): (\w+)$", log, re.M))
    for name, (ok, numbers) in mine.items():
        rep.item(f"{name}: holds for my values, true in config.json and PASS in the log",
                 ok and cfg.get(name) is True and said.get(name) == "PASS", f"{numbers}; {cfg.get(name)}, {said.get(name)}")
    rep.item("config.json and the log have these four gates and no other", set(cfg) == set(said) == set(mine))
    return all(ok for ok, _ in mine.values())


# ---------------------------------------------------------------- I. the Record
NUM = r"\d{1,3}(?: \d{3})+(?!\d)|\d+(?:\.\d+)?(?:e-?\d+)?"


def fits(text, value):
    """A number of the Record is my value rounded to the digits that it shows; a count has to be equal. None: the self-test
    builds too few instances for this number."""
    if value is None:
        return True
    text = text.replace(" ", "")
    if isinstance(value, (int, np.integer)):
        return text == str(value)
    mantissa, _, power = text.partition("e")
    unit = 10.0 ** (int(power or 0) - len(mantissa.partition(".")[2]))
    return abs(float(text) - value) <= 0.5 * unit * (1 + 1e-9)


def split_record(protocol):
    """The prose of the Record on one line, and its tables."""
    record, tables, prose = re.split(r"\n## ", protocol.split("## Record", 1)[1])[0], [], []
    lines = record.splitlines()
    for n, line in enumerate(lines):
        if not line.startswith("|"):
            prose.append(line)
            continue
        if not lines[n - 1].startswith("|"):
            tables.append([])
        tables[-1].append([v.strip() for v in line.strip().strip("|").split("|")])
    return re.sub(r"\s+", " ", " ".join(prose)).strip(), tables


def section_tables(rep, T, tables):
    """The three tables of the Record, cell by cell."""
    stages, system, summary = T["stages"], T["system"], [r for r in T["summary"] if r["inputs"] != "all"]

    def few(v):
        return f"{v:.0f}" if v >= 1000 else f"{v:.1f}" if v >= 0.1 else f"{v:.1e}"

    def spaced(n):
        return f"{n:,}".replace(",", " ")
    first = [["transform", "inputs", "transforms", "with a wrong sub-transform", "wrong with s_0 alone", "three references",
              "four, rule 5", "four, rule 7"], ["---"] * 8]
    first += [[r["transform"], r["inputs"], *(spaced(r[k]) for k in ("transforms", "wrong_without_check", "wrong_with_s0")),
               *(spaced(r[f"wrong_{scheme}"]) for scheme in SCHEMES)] for r in summary]
    second = [["transform", "inputs", "stage", "sub-transforms", "wrong", "missed by s_0", "share", "times q",
               "wrong repairs, three references", "expected"], ["---"] * 10]
    second += [[r["transform"], r["inputs"], f"{r['stage']} ({r['points']} points)", spaced(r["sub_transforms"]), spaced(r["wrong"]),
                spaced(r["missed_by_s0"]), f"{100 * plain(r['missed_share']):.3f} %",
                "{} ({} to {})".format(*(few(plain(r[k])) for k in ("s0_times_q", "lo", "hi"))),
                str(r["wrong_repair_3 references"]), few(plain(r["expected_wrong_repair_3"]))] for r in stages]
    third = [["transform", "inputs", "device, calibration", "first read", *TIMES[1:]], ["---"] * 8]
    for name, p in PLAN["TRANSFORMS"].items():
        for inputs, c, device in itertools.product(p["laws"], (1, 0), DEVICES[1:]):
            rows = [r for r in system if (r["transform"], r["inputs"], r["device"], r["calibration"]) == (name, inputs, device, SHORT[c])]
            third.append([name, inputs, f"`{device}`, {SHORT[c]}"] + [
                f"{plain(r['wrong_without_check']):.3f}, {plain(r['recomputed_' + SCHEMES[2]]):.3g}" for r in rows])
    for name, mine, at in (("the wrong transforms", first, 0), ("s_0 and the wrong repairs by stage", second, 1),
                           ("what the array saves", third, 2)):
        theirs = tables[at] if at < len(tables) else []
        differ = [f"row {n - 1}: mine '{a}', there '{b}'" for n, (x, y) in enumerate(zip(mine, theirs)) for a, b in zip(x, y) if a != b]
        rep.item(f"table of the Record, {name}", [len(v) for v in mine] == [len(v) for v in theirs] and not differ,
                 f"{len(theirs) - 2} rows, {sum(map(len, theirs[2:]))} cells, {len(differ)} differ"
                 + ("; " + "; ".join(differ[:4]) if differ else ""))
    rep.item("the Record has these three tables and no other", len(tables) == 3, f"{len(tables)} found")


def statements(run, log, T, records, repairs, pairs, passed):
    """Every sentence of the Record in its order: a label, whether it has to be there, and one or more wordings, each with {}
    for the numbers that I compute, my values for them, and whether what the wording says besides holds."""
    stages, system, summary = ([{k: plain(v) for k, v in r.items()} for r in T[n]] for n in ("stages", "system", "summary"))
    summary, out = [r for r in summary if r["inputs"] != "all"], []
    parts = [re.findall(r"^\[\S+ (\d\d:\d\d):\d\d JST\]", v, re.M) for v in re.split(r"(?m)^(?=.*\] E29\.2 run )", log) if v]
    clock = [t for v in parts for t in (v[0], v[-1])]
    kinds, both = ("ML-KEM", "ML-DSA"), ("", " inverse")

    def say(label, *wordings, needed=True):
        out.append((label, needed, [(text, values, bool(holds)) for text, values, holds in wordings]))

    def of(rows, kind=None, **where):
        """Rows of one standard, forward and inverse, with these values."""
        return [r for r in rows if (kind is None or r["transform"].split()[0] == kind) and all(r[k] == v for k, v in where.items())]

    def total(rows, column):
        return sum(r[column] for r in rows)
    n, again, three = total(summary, "transforms"), f"recomputed_{SCHEMES[2]}", f"wrong_{SCHEMES[0]}"
    size = {k: total(of(summary, k), "transforms") for k in kinds}
    case, q = INSTANCES * BATCH, {k: PLAN["TRANSFORMS"][k]["q"] for k in kinds}
    say("the run", (
        f"- Run `{run.name}` ({clock[0]} to {clock[1]} JST, the inverse transforms {clock[-2]} to {clock[-1]}): tables in "
        f"`results/E29.2/{run.name}/`, log `logs/E29.2/E29.2_{run.name}.log`; {{}} transforms, {{}} sub-transforms, in {{}} cases of "
        "transform, inputs, device, calibration and time. R0 and G1 to G3 PASS.",
        [n, total(stages, "sub_transforms"), len(system)], passed and len(parts) == 2))

    # four references
    right = not any(r[f"wrong_{scheme}"] for r in summary for scheme in SCHEMES[1:])
    say("four references", (
        "- **No wrong transform with four references** (`summary.csv`), forward or inverse, with rule 5 or rule 7:", [], right))
    say("the limit of the rate", (
        "With the transforms taken as independent the upper limit of the rate is {} for each standard and {} for both (95 %, "
        "one-sided), {} for one case at one time.", [upper_limit(0, size["ML-KEM"]), upper_limit(0, n), upper_limit(0, case)],
        right and size["ML-KEM"] == size["ML-DSA"] and all(r["transforms"] == case for r in system)))
    arrays = sum(len(v) for k, v in records.items() if k.endswith("_wrong_with_s0"))
    each = sorted({BATCH * v[0].size for k, v in records.items() if k.endswith("_wrong_with_s0")})
    say("the limit by arrays", (                                      # 'is below': the limit rounded up
        "The arrays are fewer: none of {} pairs of them gives a wrong transform in its {} or {}, so the share of pairs that would is "
        "below {} (95 %).", [arrays, *each, math.ceil(1e4 * upper_limit(0, arrays)) / 1e4], right))
    every = sum(int((v[:, law, j, 3] == BATCH).all()) for k, v in records.items() if k.endswith("_wrong")
                for law in range(v.shape[1]) for j in range(v.shape[2]))
    say("cases without a right transform", (
        "In {} of the {} cases every transform has a wrong sub-transform.", [every, len(system)], True))
    four = [total(of(stages, k), "expected_wrong_repair_4") for k in kinds]
    say("wrong repairs expected with four references", (
        "If the syndromes of the sub-transforms that rule 5 rejects were uniform, four references would have made {} wrong repairs in the "
        "whole run for ML-KEM and {} for ML-DSA, so none was to be expected.", four, max(four) < 0.1))

    # s_0 alone
    s0, worst = [total(of(summary, k), "wrong_with_s0") for k in kinds], max(system, key=lambda r: r["wrong_with_s0"])
    say("s_0 alone", (
        "- **s_0 alone is not enough for either standard** (`summary.csv`, `stages.csv`): with it {} transforms of ML-KEM ({} %) and {} of "
        "ML-DSA ({} %) would have come out wrong, in one case {} of {} (ML-KEM with CBD(2), `hermes1`, per line, after 30 days).",
        [s0[0], 100 * s0[0] / size["ML-KEM"], s0[1], 100 * s0[1] / size["ML-DSA"], worst["wrong_with_s0"], case],
        [worst[k] for k in ("transform", "inputs", "device", "calibration", "time")]
        == ["ML-KEM", "CBD(2)", "hermes1", "per line", "30 days"]))
    share, rate = ({k: [r[c] for r in of(stages, k)] for k in kinds} for c in ("missed_share", "s0_times_q"))
    say("the share that s_0 misses", (
        "By inputs and stage, over all devices, calibrations and times, it misses {} % to {} % of the wrong sub-transforms of ML-KEM and "
        "{} % to {} % of those of ML-DSA.", [100 * f(share[k]) for k in kinds for f in (min, max)], True))
    falls = [a / b for a, b in zip(share["ML-KEM"], share["ML-DSA"])]
    say("the misses against 1/q", (
        "That is {} to {} times 1/q for the first and {} to {} times for the second: row by row the share falls {} to {} times while the "
        "modulus grows {} times", [f(rate[k]) for k in kinds for f in (min, max)] + [min(falls), max(falls), q["ML-DSA"] / q["ML-KEM"]],
        [(r["inputs"] == "uniform", r["stage"]) for r in of(stages, "ML-KEM")]
        == [(r["inputs"] == "uniform", r["stage"]) for r in of(stages, "ML-DSA")]))
    two, missed = (sum(v[k] for v in pairs.values()) for k in (0, 1)) if pairs else (None, None)
    say("what s_0 misses", *((
        f"{most} of what it misses has two wrong coefficients with opposite values of the alphabet (independent check: {{}} of {{}} in the "
        "instances built again)", [two, missed], not pairs or all(a > b / 2 for a, b in pairs.values())) for most in ("most", "Most")),
        needed=False)

    # three references
    wrong, expected = [total(of(summary, k), three) for k in kinds], [total(of(stages, k), "expected_wrong_repair_3") for k in kinds]
    say("three references", (
        "- **Three references leave {} wrong transforms, all of ML-KEM**, {} of {}, each by a wrong repair and {} of them with the "
        "population calibration.",
        [wrong[0], wrong[0] / size["ML-KEM"], size["ML-KEM"], total(of(system, calibration="population"), three)],
        wrong[1] == 0 and wrong[0] == total(stages, f"wrong_repair_{SCHEMES[0]}") == len(repairs)))
    say("nothing silent", *((f"{who} passes a wrong sub-transform as clean.", [], not any(
        r[f"silent_{scheme}"] for r in stages for scheme in SCHEMES)) for who in ("No scheme", "None of the three schemes")))
    exactly, more = [r for r in repairs if r["wrong"] == 3], [r["wrong"] for r in repairs if r["wrong"] > 3]
    say("the wrong repairs built again", (
        "Built again from their seeds, {} of them have three wrong coefficients, at least one with a value outside the alphabet, and "
        "{} have {} to {}.", [len(exactly), len(more), min(more, default=0), max(more, default=0)],
        all(r["outside"] for r in exactly) and len(exactly) + len(more) == wrong[0]), needed=False)
    say("wrong repairs expected with three references", (
        "Uniform syndromes on every sub-transform that rule 5 rejects would give {} wrong repairs (column `expected`), and {} for ML-DSA.",
        expected, True))
    say("the estimate is an upper one", (                             # two errors and one of the repair: four columns of three syndromes
        "That is an upper estimate: sub-transforms with two wrong coefficients are among those rejected, and three references never "
        "repair them wrongly.", [], all(r["wrong"] > 2 for r in repairs)))
    agree = 0.025 < poisson_below(wrong[0], expected[0]) and 0.025 < 1 - poisson_below(wrong[0] - 1, expected[0])
    eight = [r for r in stages if r["points"] == 8]
    found = [records[k][..., 1, 0, WRONG_REPAIR].sum((1, 2)).max() for k in records if k.endswith("_blocks") and k.startswith("ML-KEM")]
    say("the size of chance", (
        "The {} are of the size that chance among residues of {} bits gives; whether the values of the errors add to it, as for 7681 "
        "(E29.1), the run does not decide: the stages of 8 points have {} against {}, and three of the {} come from one pair of arrays.",
        [wrong[0], q["ML-KEM"].bit_length(), total(eight, f"wrong_repair_{SCHEMES[0]}"), total(eight, "expected_wrong_repair_3"),
         total(eight, f"wrong_repair_{SCHEMES[0]}")], agree and max(found) == 3 and "the excess is the values" in (
            ROOT / "experiments/E29.1/E29_1_protocol.md").read_text()))
    old = next(int(r["triples_taken_as_one"]) for r in read_csv(ROOT / COUNTS_E27_1) if r["check"] == "stage of 16 points")
    say("the exact patterns", (
        "- **No coincidence of three or five values of the alphabet in the stages** (`patterns.csv`): in none of the eight stages do "
        "three references take errors in three coordinates with values in the alphabet for one error, and no pattern of five such values "
        "has four zero syndromes; in the stages of 16 points mod 7681 the first occurs {} times (E27.1).", [old],
        len(T["patterns"]) == 8 and not any(r["triples_taken_as_one"] or r["patterns_of_five"] for r in T["patterns"])))

    # what the array saves
    blocks = [total(of(stages, k), "sub_transforms") // size[k] for k in kinds]
    say("the table of the shares", (
        "- **What the array saves** (`system.csv`): share of the transforms with a wrong sub-transform, and sub-transforms per "
        "transform that are computed again digitally with rule 7, of {} for ML-KEM and {} for ML-DSA; `hermes1` is left out:",
        blocks, True))
    # means of every instance, law and time: [instance, law, time]
    means = {k: v[..., 2, RECOMPUTED].sum(-1) / BATCH for k, v in records.items() if k.endswith("_blocks")}
    wide = max(float(v[:, law, j].max() / v[:, law, j].mean()) for v in means.values() for law in range(v.shape[1])
               for j in range(v.shape[2]) if v[:, law, j].any())
    say("means over the instances", (
        "All entries are means over {} instances, which differ widely.", [INSTANCES], wide > 10))

    def line(kind, device, calibration, times):
        return [r[again] for r in of(system, kind, device=device, calibration=calibration) if r["time"] in times]
    kem2 = line("ML-KEM", "hermes2", "per line", TIMES)
    say("every line calibrated", (
        "With every line calibrated by itself `hermes2` computes less than one sub-transform of {} again up to one year for ML-KEM, "
        "forward and inverse ({} at most, {} in the worst instance), and less than one of {} up to one day for ML-DSA; `pcmlike` the "
        "same up to one day for ML-KEM and up to one hour for ML-DSA.",
        [blocks[0], max(kem2), max(float(means[f"ML-KEM{v}_hermes2_1_blocks"].max()) for v in both), blocks[1]],
        max(kem2) < 1 and max(line("ML-DSA", "hermes2", "per line", TIMES[:3])) < 1 < min(line("ML-DSA", "hermes2", "per line", TIMES[3:]))
        and max(line("ML-KEM", "pcmlike", "per line", TIMES[:3])) < 1 < max(line("ML-KEM", "pcmlike", "per line", TIMES[3:4]))
        and max(line("ML-DSA", "pcmlike", "per line", TIMES[:2])) < 1 < min(line("ML-DSA", "pcmlike", "per line", TIMES[2:]))))
    width = [q[k].bit_length() for k in ("ML-DSA", "ML-KEM")]
    cells = [sum(p["parts"] * a * b for a, b in (p["stages"], p["stages"][::-1])) for p in (PLAN["TRANSFORMS"][k] for k in kinds)]
    conversions = cells[1] * width[0] ** 2 / (cells[0] * width[1] ** 2)   # sub-transforms x lines x slices x digits, both stages

    def events(name, **where):
        rows = [r for r in of(system, inputs="uniform", **where) if r["transform"] == name]
        return [r["events_stage_1"] + r["events_stage_2"] for r in rows]
    ratio = [b / a for a, b in zip(events("ML-KEM"), events("ML-DSA")) if a]
    say("ML-DSA against ML-KEM", (
        "ML-DSA has {} slices and {} digits, {} times as many conversions as the {} and {} of ML-KEM, and forward with uniform inputs {} "
        "to {} times as many events where ML-KEM has any.",
        [width[0], width[0], conversions, width[1], width[1], min(ratio), max(ratio)], True))
    below_one = {(r["transform"], r["inputs"], r["device"], r["time"]) for r in of(system, calibration="population")
                 if r[again] < 1 and r["device"] != "hermes1"}
    as_said = {("ML-KEM", "CBD(2)", device, t) for device in DEVICES[1:] for t in TIMES[:2]}
    as_said |= {("ML-KEM" + v, "uniform", "pcmlike", "0") for v in both}
    dsa2, dsap = line("ML-DSA", "hermes2", "population", TIMES), line("ML-DSA", "pcmlike", "population", TIMES[1:])
    say("the population calibration", (
        "With the population calibration `hermes2` and `pcmlike` compute less than one of 48 again only for ML-KEM, with small inputs up "
        "to one hour, and `pcmlike` also with uniform inputs at the first read; for ML-DSA {} to {} of 32 with `hermes2`, and {} or more "
        "with `pcmlike` from one hour on.", [min(dsa2), max(dsa2), min(dsap)], below_one == as_said and min(dsap) >= 18))
    worse = [[r[again] for r in of(system, k, device="hermes1")] for k in kinds]
    say("hermes1", (
        "`hermes1` computes {} to {} of 48 and {} to {} of 32 again.", [f(v) for v in worse for f in (min, max)], blocks == [48, 32]))

    # small inputs, and the inverse
    first = [[r["events_stage_1"] for r in system if (r["transform"], r["inputs"]) == ("ML-KEM", law)] for law in ("CBD(2)", "uniform")]
    fewer, ones = [b / a for a, b in zip(*first) if a], [r["ones"] for r in stages if r["transform"] == "ML-KEM" and r["stage"] == 1]
    say("the small inputs", (
        "- **The small inputs of ML-KEM help the first stage**: {} of its input bits are ones with CBD(2) and {} with uniform inputs, "
        "which gives it {} to {} times fewer events.", ones + [min(fewer), max(fewer)], True))
    usual, apart = [], []
    for k, device, c in itertools.product(kinds, DEVICES, SHORT):
        pair = [events(name, device=device, calibration=c) for name in (k, k + " inverse")]
        for j, (a, b) in enumerate(zip(*pair)):
            if a:
                (apart if (k, device, c) == ("ML-KEM", "hermes2", "per line") and j < 3 else usual).append(b / a)
    say("the events of the inverse", (
        "An inverse transform has no small inputs; its two cyclic stages have {} to {} times the events of the forward transform with "
        "uniform inputs where that has any, except for ML-KEM with `hermes2` per line up to one day, {} to {} times.",
        [min(usual), max(usual), min(apart), max(apart)],
        all(p["laws"] == ["uniform"] for p in PLAN["TRANSFORMS"].values() if "inverse" in p)))
    other = (ROOT / "experiments/E31.2/E31_2_protocol.md").read_text()
    say("the scope of the calibration", (
        "- As in E29 the per-line calibration is an exact readout at the time of the read that knows the read noise of the cells; "
        "E31.2 has the calibration that does not.", [], "`new`, another draw at the read, independent of that at the calibration" in other))
    return out


def match_sentences(rep, title, prose, sentences):
    """One item for every sentence: it stands in the text in one of its wordings, its numbers are my values, and what it says
    besides holds. Returns the places of the text that no sentence covers."""
    left = np.ones(len(prose), bool)
    for label, needed, wordings in sentences:
        found = None
        for text, values, holds in wordings:
            for m in re.finditer(re.escape(text).replace(r"\{\}", f"({NUM})"), prose):
                if not found and left[m.start():m.end()].all():
                    found = m, values, holds
        if not found:
            if needed:
                head = wordings[0][0].split("{}")[0][:60]
                at = prose.find(head)
                rep.item(f"{title}, {label}", False, "the sentence is not there as I state it"
                         + (f"; it reads '{prose[at:at + len(wordings[0][0]) + 20]}'" if at >= 0 else ""))
            continue
        m, values, holds = found
        left[m.start():m.end()] = False
        differ = [f"{a} there, mine {b:.6g}" for a, b in zip(m.groups(), values) if not fits(a, b)]
        if not holds:
            differ.append("what it says besides does not hold for my values")
        rep.item(f"{title}, {label}", not differ and len(m.groups()) == len(values),
                 (f"{len(values)} numbers ({', '.join(m.groups())})" if values else "the statement holds" if holds else "no number")
                 + ("; " + "; ".join(differ) if differ else ""))
    return left


def section_record(rep, T, protocol, sentences, counts):
    rep.say("I. the Record")
    prose, tables = split_record(protocol)
    section_tables(rep, T, tables)
    left = match_sentences(rep, "Record", prose, sentences)
    rest = "".join(c if keep else "\0" for c, keep in zip(prose, left))
    final = re.search(r"- \*\*R3\*\*[^\0]*?(?= - |$|\0)", rest)
    rest = re.sub(r"\0+", "\n", rest[:final.start()] + "\0" + rest[final.end():] if final else rest)
    rest = [v.strip() for v in rest.splitlines() if v.strip(" .;:,")]                      # what joins two sentences is no text
    rep.item("Record: no sentence and no number is left over", not rest,
             f"{len(sentences)} sentences stated"
             + (f"; {len(rest)} left: '" + "' | '".join(v[:120] for v in rest[:6]) + "'" if rest else ""))
    if final:
        text = re.sub(r"`[^`]*`", "", final.group(0))
        odd = [v for v in re.findall(NUM, re.sub(r"\*\*R[34]\*\*|E\d+(\.\d+)?|FIPS 20[34]", "", text))
               if int(float(v.replace(" ", ""))) not in counts | {rep.passed, rep.passed + 1}]
        rep.item("Record: it says that R3 and R4 PASS, which every item above supports",
                 "**R4**" in text and "PASS" in text and "FAIL" not in text and "e29_2_check.py" in final.group(0)
                 and not rep.failed and not odd, f"{rep.passed} PASS, {len(rep.failed)} FAIL before this one"
                 + (f"; numbers without an origin: {odd}" if odd else ""))


# ---------------------------------------------------------------- the whole check
def load_records(run):
    with np.load(run / "records" / "instances.npz") as z:
        return {k: z[k] for k in z.files}


def compare(rep, run, log, protocol, builder, patterns, sample, records=None, only="ABCDEFGHI"):
    """Everything that depends on the files of the run; my own results come with the builder. The self-test needs only
    some of the sections for an error."""
    stds, records = builder.stds, records or load_records(run)
    theirs = {name: read_csv(run / f"{name}.csv") for name in TABLES}
    if "A" in only:
        section_run(rep, run, log)
    if "B" in only:
        section_transforms(rep, stds, protocol)
    agree = not any(v.startswith("R0") for v in rep.failed)
    if "C" in only:
        section_patterns(rep, stds, patterns, theirs["patterns"])
    if "D" in only:
        section_decisions(rep, stds)
    if "E" in only:
        rep.say("E. instances built again from their seeds")
        section_deviations(rep, builder)
        section_instances(rep, builder, records, sample)
        section_misses(rep, builder, sample)
    if "F" not in only:
        return
    repairs = section_wrong_repairs(rep, builder, records)
    rep.say("G. the tables from the records")
    section_consistent(rep, stds, records)
    T = dict(patterns=patterns, system=table_system(stds, records), stages=table_stages(stds, records),
             summary=table_summary(stds, records))
    for name in TABLES[1:]:
        compare_table(rep, name, T[name], theirs[name])
    passed = section_gates(rep, run, log, T, agree)
    counts = {len(sample), len(repairs)}                              # numbers that the line on R3 and R4 may give
    pairs = misses(builder, sample) if len(sample) == len(list(cases_of(stds))) else None
    section_record(rep, T, protocol, statements(run, log, T, records, repairs, pairs, passed), counts)


# ---------------------------------------------------------------- errors planted in copies
def edit(path, old, new):
    text = path.read_text()
    assert old in text, f"nothing to change for {old!r}"
    path.write_text(text.replace(old, new, 1))


def edit_cell(path, row, column, new):
    rows = read_csv(path)
    rows[row][column] = new
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def selftest(folder, run, log_path):
    """Every error is planted in a fresh copy of the run, its log and the protocol, or in my own model, and has to make
    items fail that pass without it."""
    rep, stds = Report(), [Standard(name) for name in PLAN["TRANSFORMS"]]
    sample = the_sample(stds, [2, 14])                                # hermes2, population: ML-KEM and its inverse
    rep.say(f"E29.2 self-test of the independent check, copies of {run.name}")
    good, patterns = Builder(stds), table_patterns(stds)

    def results(name, files=None, records=None, builder=None, only="ABCDEFGHI"):
        base = folder / name
        shutil.rmtree(base, ignore_errors=True)
        copy = base / run.name
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns("partial"))
        log, protocol = base / "run.log", base / "protocol.md"
        shutil.copy(log_path, log)
        shutil.copy(ROOT / PROTOCOL, protocol)
        if files:
            files(copy, log, protocol)
        r = load_records(copy)
        if records:
            records(r)
        q = Report(quiet=True)
        compare(q, copy, log.read_text(), protocol.read_text(), builder or good, patterns, sample, r, only)
        return q
    clean = results("unchanged")
    rep.item("the unchanged copy passes, but for items that fail in the run itself", True,
             f"{clean.passed} PASS, {len(clean.failed)} FAIL {clean.failed or ''}".strip())
    before = {v for v in clean.lines if v.startswith("FAIL")}

    def planted(name, text, *where, only="FGHI", **how):
        q = results(name, only=only, **how)
        new = [v[6:] for v in q.lines if v.startswith("FAIL") and v not in before]
        hit = all(any(w in v for v in new) for w in where)
        rep.item(f"planted: {text}", new and hit, f"{len(new)} items fail: " + " | ".join(v[:100] for v in new[:3])
                 + (" | ..." if len(new) > 3 else "") if new else "not caught")

    s0 = int(read_csv(run / "system.csv")[0]["wrong_with_s0"])
    planted("a_count", "one transform more that s_0 lets through in system.csv", "system.csv", files=lambda c, *_: edit_cell(
        c / "system.csv", 0, "wrong_with_s0", str(s0 + 1)))
    planted("b_interval", "the upper end of an interval in stages.csv 0.1 % too high", "stages.csv", files=lambda c, *_: edit_cell(
        c / "stages.csv", 4, "hi", f"{1.001 * float(read_csv(run / 'stages.csv')[4]['hi']):.3f}"))
    planted("c_pattern", "416 triples taken as one error for ML-KEM in patterns.csv", "patterns.csv", "the decision on every triple",
            only="C", files=lambda c, *_: edit_cell(c / "patterns.csv", 0, "triples_taken_as_one", "416"))
    planted("c_expected", "the expected wrong repairs of a stage of 8 points with those of 16 in stages.csv", "stages.csv",
            files=lambda c, *_: edit_cell(c / "stages.csv", 9, "expected_wrong_repair_3",
                                          f"{2 * float(read_csv(run / 'stages.csv')[9]['expected_wrong_repair_3']):.2e}"))
    t, d, c, k, _ = sample[0]
    name = key_of(stds[t], d, c, "blocks")

    def one_moved(r):
        """One sub-transform of the sampled instance from computed again to repaired, under rule 7."""
        r[name][k, 1, 2, 0, 2, RECOMPUTED] -= 1
        r[name][k, 1, 2, 0, 2, REPAIRED] += 1

    def other_instance(r):
        """A wrong repair of three references in another instance than the one that has it."""
        at = np.argwhere(r[name][..., 0, WRONG_REPAIR] > 0)[0]
        to = [v for v in range(INSTANCES) if v not in (k, at[0])][0]
        for key in COUNTS + ("ones",):
            r[key_of(stds[t], d, c, key)][[at[0], to]] = r[key_of(stds[t], d, c, key)][[to, at[0]]]
    planted("d_records", "one sub-transform repaired and not computed again in the records", f"instance {k} built again", only="E",
            records=one_moved)
    planted("e_records", "two instances exchanged in the records", "every wrong repair", records=other_instance)
    planted("f_gate", "G3 false in config.json", "G3", files=lambda c, *_: edit(
        c / "config.json", '"G3_no_silent_sub_transform": true', '"G3_no_silent_sub_transform": false'))
    planted("g_record", "a number of a sentence and one of a table of the Record changed", "the share that s_0 misses",
            "what the array saves", files=lambda c, log, p: (edit(p, "0.027 % to 0.098 %", "0.029 % to 0.098 %"),
                                                             edit(p, "0.733, 0.043", "0.733, 0.034")))
    planted("h_word", "'all of ML-KEM' without 'all' in the Record", "three references", "left over",
            files=lambda c, log, p: edit(p, "wrong transforms, all of ML-KEM", "wrong transforms of ML-KEM"))
    planted("i_sentence", "a sentence with a number of no origin added to the Record", "left over", files=lambda c, log, p: p.write_text(
        p.read_text() + "\n- The largest ratio over the instances is 7.31.\n"))
    planted("j_transform", "the inverse root in the second stage of my transforms", "R0, ML-KEM:", "R0, ML-DSA inverse:",
            only="B", builder=Builder(
        [Standard(n, second_root=-1) for n in PLAN["TRANSFORMS"]]))
    planted("k_rule", "rule 5 in the place of rule 7 in my decisions", *(f"instance {v[3]} built again" for v in sample),
            only="E", builder=Builder(
        [Standard(n, rule_7=False) for n in PLAN["TRANSFORMS"]]))
    rep.total()
    return 0 if not rep.failed else 1


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Independent check of E29.2 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E29.2/<run>")
    ap.add_argument("--selftest", metavar="DIR", help="plant errors in copies under DIR; nothing is written into the run")
    args = ap.parse_args()
    run = Path(args.run).resolve()
    log_path = ROOT / "logs" / "E29.2" / f"E29.2_{run.name}.log"
    if args.selftest:
        return selftest(Path(args.selftest), run, log_path)
    rep = Report()
    rep.say(f"E29.2 independent check of {run.name}")
    stds = [Standard(name) for name in PLAN["TRANSFORMS"]]
    compare(rep, run, log_path.read_text(), (ROOT / PROTOCOL).read_text(), Builder(stds), table_patterns(stds), the_sample(stds))
    rep.total()
    (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n", encoding="utf-8")
    return 0 if not rep.failed else 1


if __name__ == "__main__":
    sys.exit(main())
