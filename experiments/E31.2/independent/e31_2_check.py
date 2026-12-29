#!/usr/bin/env python3
"""Independent check of E31.2 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E31.2 and, for the cells, the inputs, the calibration of a line
and the decisions, the protocols of E25, E27, E27.2 and E31.1. From src/pcm_ntt I import only the fits of
the devices (`MODELS`) and, to compare my decisions with them, the decoders. The cells at any time, both
read noises, the fit of the lines, the reference cells, the factor, the array without calibrated lines,
the converter, the complete outputs, the references, the three-reference rule, rule 7, the outcomes, the
bootstrap and every count are written here. Run it from the top of the repository:

    python3 -B experiments/E31.2/independent/e31_2_check.py --run results/E31.2/<run>

It writes <run>/independent_check.txt: one line per item, PASS or FAIL with the numbers, and the total.
`--selftest DIR` plants errors in copies under DIR and in my own model and shows that the items catch
them; it writes nothing into the run.

What I check:
 A. the run: plan, hashes of the code, the log and its table against reads.csv, the records and their sums;
 B. the generators: no two start in the same state; my decisions against the decoders of the repository;
 C. R0: the cases with 16 rows that E31.1 has too, instance by instance, with the events and the outcomes;
 D. the factor and the gain: the error of every instance and case rebuilt from the reference cells; its
    size against a large sample of cells of my own, its law, and where it comes from;
 E. a sample of instances of every device and size in all cases: events, wrong products and outcomes; the
    wrong repairs of three references found again;
 F. reads.csv from the records, with the intervals;
 G. the gates;
 H. the arrays without calibrated lines against the population calibration of E25, and two causes that the
    Record names: what the fit of a line takes out of the noise, and the spread of the drift exponents;
 I. the second part (the read noise in the calibration, and 4 rows): its files and fits.csv from its records,
    the cases that both parts have, a sample of instances rebuilt, what the noise of the calibration adds to a
    line, and what a calibration from the mean of many reads would give;
 J. the Record: its tables cell by cell, every sentence from my values, and no number may be left over.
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
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from pcm_ntt.decoders import Decoders, outcomes  # noqa: E402
from pcm_ntt.devices import MODELS  # noqa: E402
from pcm_ntt.half_turn import without_half_turn  # noqa: E402

PROTOCOL = "experiments/E31.2/E31_2_protocol.md"
E31_1, E25 = "results/E31.1/20261227_1550", "results/E25/20261225_0414"
E29, E27_2 = "results/E29/20261225_2249", "results/E27.2/20261227_1438"
Q, OMEGA, POINTS, BITS = 7681, 5685, 256, 13
SIZES, INSTANCES, PRODUCTS = [16, 8], 128, 2048               # SIZES: rows of the arrays
SIZE = INSTANCES * PRODUCTS
DEVICES = ["hermes1", "hermes2", "pcmlike"]
ARRAYS = [(n, d) for n in SIZES for d in range(len(DEVICES))]
TIMES = ["0", "1 h", "1 day", "30 days", "1 year"]
SECONDS = [0.0, 3600.0, 86400.0, 2592000.0, 31536000.0]
BOLTZMANN = 1.380649e-23 / 1.602176634e-19                   # eV / K, from the constants of the SI
T_0, E_A, E_A_SPREAD = 298.15, 0.2, 0.015
COUNTS, BOTH_LEVELS = [1, 16, 64, 256], [64, 256]
FACTORS = ["none", *[f"{n} reference cells" for n in COUNTS], "known"]
GAINS = [*[f"{n} reference cells of each level" for n in BOTH_LEVELS], "population"]
# reads with calibrated lines: calibrated, read, kelvin; without them: read, kelvin
READS = [(t, t, dt) for t in (0, 2, 4) for dt in (0, 5, 30)]
READS += [(0, 1, 0), (0, 2, 0), (1, 2, 0), (2, 3, 0), (2, 4, 0), (3, 4, 0), (2, 3, 5), (2, 4, 30)]
MOMENTS = [(b, dt) for b in (0, 2, 4) for dt in (0, 5, 30)] + [(1, 0), (3, 0), (3, 5)]
# a case: calibrated (None: no calibrated lines), read, kelvin, read noise, factor
CASES = [(*r, noise, f) for r in READS for noise in ("kept", "new") for f in FACTORS
         if noise == "new" or r[0] != r[1] or r[2] or f == "none"]
CASES += [(None, *m, "", f) for m in MOMENTS for f in GAINS]
AT = {c: i for i, c in enumerate(CASES)}
TWICE = {(t, t, 0, "new", "known") for t in (0, 2, 4)}        # the factor is 1 there: the case `none` again
# the second part, 25 degrees C and a new noise at the read: fit, calibrated (None: no calibrated lines), read, factor
SECOND_SIZES = [16, 8, 4]
SECOND = [(n, d) for n in SECOND_SIZES for d in range(len(DEVICES))]
NOISE_OF = {"one read": "kept", "no noise": "quiet"}          # fit of a line: the noise of its cells at the calibration
FIT_CASES = [(fit, t, t, "none") for t in (0, 2, 4) for fit in NOISE_OF]
FIT_CASES += [(fit, a, b, how) for a, b in ((0, 2), (2, 3), (2, 4)) for fit in NOISE_OF for how in (FACTORS[3], "known")]
FIT_CASES += [("no fit", None, b, how) for b in range(len(TIMES)) for how in (GAINS[0], GAINS[2])]
# the columns of the Record's table of lines calibrated once: calibrated, read, kelvin
COLUMNS = {"first read, 1 h": (0, 1, 0), "first read, 1 day": (0, 2, 0), "1 day, 30 days": (2, 3, 0), "1 day, 1 year": (2, 4, 0),
           "1 day, 5 K": (2, 2, 5), "1 day, 30 K": (2, 2, 30)}
CHECKS = ("three", "rule_7")
RIGHT, REPAIRED, REJECTED, SILENT, WRONG_REPAIR, FALSE_ALARM = range(6)
SAMPLE = [0, 127]                                             # instances of every array that I rebuild in all cases
CLOSING = "R3 and R4 (`experiments/E31.2/independent/e31_2_check.py`; `independent_check.txt`): PASS on every item."

INVERSE = np.array([0] + [pow(v, Q - 2, Q) for v in range(1, Q)], np.int64)
IN_A = np.zeros(Q, bool)
for _e in range(2 * BITS - 1):
    IN_A[[pow(2, _e, Q), Q - pow(2, _e, Q)]] = True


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

    def equal(self, name, pairs, more=""):
        """pairs of (label, mine, theirs); every pair has to be equal."""
        bad = [f"{k}: mine {a}, theirs {b}" for k, a, b in pairs if a != b]
        return self.item(name, pairs and not bad, f"{len(pairs)} values, {len(bad)} differ" + (f"; {more}" if more else "")
                         + ("; " + "; ".join(bad[:5]) if bad else ""))

    def same(self, name, mine, theirs, more=""):
        """Two arrays of counts."""
        mine, theirs = np.asarray(mine), np.asarray(theirs)
        if mine.shape != theirs.shape:
            return self.item(name, False, f"mine {mine.shape}, theirs {theirs.shape}")
        bad = np.argwhere(mine != theirs)
        return self.item(name, mine.size and not len(bad), f"{mine.size} values, {len(bad)} differ" + (f"; {more}" if more else "")
                         + "".join(f"; at {tuple(int(v) for v in b)}: mine {mine[tuple(b)]}, theirs {theirs[tuple(b)]}" for b in bad[:4]))

    def total(self):
        self.say(f"TOTAL  {self.passed} PASS, {len(self.failed)} FAIL")


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def label(case):
    a, b, dt, noise, how = case
    if a is None:
        return f"no calibrated lines, {TIMES[b]}, {dt} K, {how}"
    return f"{TIMES[a]} to {TIMES[b]}, {dt} K, {noise}, {how}"


def number_of(how):
    return int(how.split()[0])


# ---------------------------------------------------------------- cells, temperature, reference cells
def quiet_current(model, target, xi, zeta, seconds):
    """Conductance of cells without a read noise, in parts of the highest level, after programming and drift with
    an exponent of their own, and the relative size of the noise that they have at this time."""
    programmed = np.maximum(target + model.sigma_prog(target) * xi, 0)
    mean, spread = model.nu_params(target)
    late = seconds + model.t0_s
    size = model.q_read(programmed) * math.sqrt(math.log((late + model.t_read_s) / (2 * model.t_read_s)))
    return programmed * np.exp(-np.abs(mean + spread * zeta) * np.log(late / model.t0_s)), size


def current(model, target, draws, seconds):
    g, size = quiet_current(model, target, draws[0], draws[1], seconds)
    return np.maximum(g * (1 + size * draws[2]), 0)


def growth(kelvin, z=0.0):
    """Factor of a conductance after a rise from 25 degrees C; z: normal number of the activation energy."""
    return np.exp((E_A + E_A_SPREAD * z) / BOLTZMANN * (1 / T_0 - 1 / (T_0 + kelvin)))


def reference_cells(rows, number, k):
    """Currents {noise: [time]} of the reference cells of instance k, two levels by 256, and the numbers of their
    activation energies."""
    model, levels = MODELS[DEVICES[number]], np.repeat([[0.0], [1.0]], 256, axis=1)
    rng, fresh = (np.random.default_rng([3120, kind, rows, number, k]) for kind in (2, 3))
    draws = [rng.standard_normal(levels.shape) for _ in range(4)]
    other = [fresh.standard_normal(levels.shape) for _ in SECONDS]
    return {"quiet": [quiet_current(model, levels, *draws[:2], t)[0] for t in SECONDS],
            "kept": [current(model, levels, draws[:3], t) for t in SECONDS],
            "new": [current(model, levels, [*draws[:2], e], t) for t, e in zip(SECONDS, other)]}, draws[3]


class Arrays:
    """Arrays of one size on one device, with calibrated lines or with one offset and gain for all of them."""

    def __init__(self, rows, number):
        self.rows, self.number, self.model, order = rows, number, MODELS[DEVICES[number]], np.arange(rows)
        powers = np.array([pow(OMEGA, POINTS // rows * e, Q) for e in range(rows)], np.int64)
        self.W = powers[np.outer(order, order) % rows]
        self.slices = [(self.W >> s) & 1 for s in range(BITS)]
        self.references = np.array([powers[-r * order % rows] for r in range(4)])
        self.z = self.references[1]                                 # weight of every output in reference 1
        self.highest = (1 << rows.bit_length()) - 1                 # largest code of the converter
        self.pairs = [(i, j) for i in range(rows) for j in range(i + 1, rows)]
        rng = np.random.default_rng([2500, 1, 77])                  # the many cells of E25: lowest and highest level
        levels = np.repeat([[0.0], [1.0]], 200_000, axis=1)
        draws = [rng.standard_normal(levels.shape) for _ in range(3)]
        self.mean = [current(self.model, levels, draws, t).mean(axis=1) for t in SECONDS]
        # what a planted error replaces
        self.noise_of_the_reference, self.fitted_at_the_read, self.half_turn = "new", False, True
        self.time_by_time, self.noise_without_lines, self.late_inputs = False, "new", 10
        self.one_drift = False                                      # the same drift exponent for every cell of a level
        self.noise_of = dict(NOISE_OF)                              # second part: noise of the lines at the calibration
        self.noise_of_reference = dict(NOISE_OF)                    # and of the reference cells there

    def cells(self, k):
        """Currents {noise: [slice][time]} of the cells of instance k, and the numbers of their activation energies."""
        rng, fresh = (np.random.default_rng(v) for v in ([3110, 0, self.rows, self.number, k], [3120, 1, self.rows, self.number, k]))
        shape, out = (self.rows, self.rows), {"quiet": [], "kept": [], "new": []}
        other = [[fresh.standard_normal(shape) for _ in SECONDS] for _ in self.slices]
        if self.time_by_time:
            flat = [e for v in other for e in v]
            other = [flat[s::BITS] for s in range(BITS)]
        for w, e in zip(self.slices, other):
            draws, w = [rng.standard_normal(shape) for _ in range(3)], w.astype(float)
            if self.one_drift:
                draws[1] = np.zeros(shape)
            out["quiet"].append([quiet_current(self.model, w, *draws[:2], t)[0] for t in SECONDS])
            out["kept"].append([current(self.model, w, draws, t) for t in SECONDS])
            out["new"].append([current(self.model, w, [*draws[:2], v], t) for v, t in zip(e, SECONDS)])
        rng, z = np.random.default_rng([3110, 1, self.rows, k]), []
        for _ in self.slices:                                       # after uniform numbers and before those of the lines
            rng.random(shape)
            z.append(rng.standard_normal(shape))
            rng.standard_normal(self.rows)
        return out, z

    def inputs(self, k, b):
        place = {0: 0, 2: 1, 4: 2}.get(b, self.late_inputs + b)     # the place of the time in E31.1; 11 and 13 besides
        x = np.random.default_rng([3111, self.rows, self.number, k, place]).integers(0, Q, (self.rows, PRODUCTS))
        bits = np.concatenate([(x >> d) & 1 for d in range(BITS)], axis=1).astype(float)
        return dict(x=x, bits=bits, on=bits.sum(axis=0), true=self.W @ x % Q,
                    sums=[np.rint(w.astype(float) @ bits) for w in self.slices])

    def fit(self, g, w, a):
        """Offset and gain of every line. The cells have two levels, so the line of least squares goes through
        their two means; a line with one level takes the other mean from the many cells."""
        low, high = self.mean[a]
        ones = w.sum(axis=1)
        up = (g * w).sum(axis=1) / np.maximum(ones, 1)
        down = (g * (1 - w)).sum(axis=1) / np.maximum(self.rows - ones, 1)
        offset = np.where(ones == self.rows, low, down)
        gain = np.where(ones == 0, high - low, up - offset)
        return offset[:, None], gain[:, None]

    def correction(self, reference, z, case):
        """What the converters take: the factor of the output lines or, without calibrated lines, the offset and gain
        of all of them; and its error against the known one."""
        a, b, dt, noise, how = case
        if a is None:
            low, high = (float(v * growth(dt)) for v in self.mean[b])
            known = high - low
            if how != "population":
                n = number_of(how)
                low, high = (reference[self.noise_without_lines][b][:, :n] * growth(dt, z[:, :n])).mean(axis=1)
            return (low, high - low), (high - low) / known - 1
        known = float(self.mean[b][1] / self.mean[a][1] * growth(dt))
        if how in ("none", "known"):
            factor = 1.0 if how == "none" else known
        else:
            n, late = number_of(how), noise if noise == "kept" else self.noise_of_the_reference
            factor = float((reference[late][b][1, :n] * growth(dt, z[1, :n])).sum() / reference["kept"][a][1, :n].sum())
        return factor, factor / known - 1

    def second_correction(self, reference, z, case):
        """The same as `correction` for a case of the second part."""
        fit, a, b, how = case
        if a is None or how in ("none", "known"):
            return self.correction(reference, z, (a, b, 0, "new", how))
        n, known = number_of(how), float(self.mean[b][1] / self.mean[a][1])
        factor = float(reference["new"][b][1, :n].sum() / reference[self.noise_of_reference[fit]][a][1, :n].sum())
        return factor, factor / known - 1

    def convert(self, lines, fits, factor, x):
        """Outputs mod q from the codes of the converters, and the number of codes that are wrong. The current of
        a line is divided by the factor; its offset counts once for every input that is on."""
        y, events = np.zeros((self.rows, PRODUCTS), np.int64), 0
        for s, (c, (offset, gain), want) in enumerate(zip(lines, fits, x["sums"])):
            code = np.clip(np.rint((c / factor - offset * x["on"]) / gain), 0, self.highest)
            events += int(np.count_nonzero(code != want))
            code = code.astype(np.int64).reshape(self.rows, BITS, PRODUCTS)
            for d in range(BITS):
                y += code[:, d] << s + d
        return y % Q, events

    def decide(self, S):
        """For both checks the verdict (0 clean, 1 repaired, 2 rejected) and what is taken from the outputs.

        Three references: every place is tried for one error of any value. Rule 7: with four references the
        same, then every pair of places for two errors with values in A, but for equal ones half a turn apart."""
        out = []
        for m in (3, 4):
            verdict, take = np.where(S[:m].any(axis=0), 2, 0), np.zeros((self.rows, S.shape[1]), np.int64)
            for i in range(self.rows):
                hit = S[0] != 0
                for r in range(1, m):
                    hit = hit & (S[0] * int(self.references[r, i]) % Q == S[r])
                verdict[hit], take[i, hit] = 1, S[0, hit]
            out.append((verdict, take))
        verdict, take = out[1]
        rest = np.flatnonzero(verdict == 2)
        T = S[:, rest]
        for i, j in self.pairs:
            a = (T[1] - self.z[j] * T[0]) % Q * INVERSE[(self.z[i] - self.z[j]) % Q] % Q
            b = (T[0] - a) % Q
            hit = IN_A[a] & IN_A[b]
            for r in (2, 3):
                hit = hit & ((a * self.references[r, i] + b * self.references[r, j]) % Q == T[r])
            if j - i == self.rows // 2 and self.half_turn:
                hit = hit & (a != b)
            c = rest[hit]
            verdict[c], take[i, c], take[j, c] = 1, a[hit], b[hit]
        return out

    def judge(self, y, x):
        """Wrong products and the six outcomes of both checks for the outputs y, and which products three
        references repair wrongly."""
        wrong, S = (y != x["true"]).any(axis=0), (self.references @ y - self.rows * x["x"][:4]) % Q
        counts, places = [], []
        for verdict, take in self.decide(S):
            fixed, taken = ((y - take) % Q == x["true"]).all(axis=0), verdict == 1
            kinds = [~wrong & (verdict == 0), wrong & taken & fixed, wrong & (verdict == 2), wrong & (verdict == 0),
                     wrong & taken & ~fixed, ~wrong & (verdict != 0)]
            counts.append([int(v.sum()) for v in kinds])
            places.append(np.flatnonzero(kinds[WRONG_REPAIR]))
        return int(wrong.sum()), counts, places[0]

    def rebuild(self, k, cases=None):
        """{case: (events, wrong products, outcomes, places)} of instance k."""
        g, z = self.cells(k)
        reference, reference_z = reference_cells(self.rows, self.number, k)
        inputs, lines, fits, out = {}, {}, {}, {}
        for case in cases or CASES:
            a, b, dt, noise, _ = case
            noise = noise or self.noise_without_lines
            if b not in inputs:
                inputs[b] = self.inputs(k, b)
            if (b, dt, noise) not in lines:                         # the currents of the lines before any correction
                lines[b, dt, noise] = [c[b] * growth(dt, e) @ inputs[b]["bits"] for c, e in zip(g[noise], z)]
            f, _ = self.correction(reference, reference_z, case)
            if a is None:
                y, events = self.convert(lines[b, dt, noise], [f] * BITS, 1.0, inputs[b])
            else:
                at = (b, noise) if self.fitted_at_the_read else (a, "kept")
                if at not in fits:
                    fits[at] = [self.fit(c[at[0]], w, at[0]) for c, w in zip(g[at[1]], self.slices)]
                y, events = self.convert(lines[b, dt, noise], fits[at], f, inputs[b])
            out[case] = (events, *self.judge(y, inputs[b]))
        return out


    def rebuild_second(self, k, cases=None):
        """{case: (events, wrong products, outcomes, places)} of instance k in the second part."""
        g, z = self.cells(k)
        reference, reference_z = reference_cells(self.rows, self.number, k)
        inputs, lines, fits, out = {}, {}, {}, {}
        for case in cases or FIT_CASES:
            fit, a, b, _ = case
            if b not in inputs:
                inputs[b] = self.inputs(k, b)
                lines[b] = [c[b] @ inputs[b]["bits"] for c in g["new"]]
            f, _ = self.second_correction(reference, reference_z, case)
            if a is None:
                y, events = self.convert(lines[b], [f] * BITS, 1.0, inputs[b])
            else:
                if (fit, a) not in fits:
                    fits[fit, a] = [self.fit(c[a], w, a) for c, w in zip(g[self.noise_of[fit]], self.slices)]
                y, events = self.convert(lines[b], fits[fit, a], f, inputs[b])
            out[case] = (events, *self.judge(y, inputs[b]))
        return out


# ---------------------------------------------------------------- my long computations
def all_factors(arrays):
    """Error of the factor or gain of every array, instance and case."""
    out = np.zeros((len(ARRAYS), INSTANCES, len(CASES)))
    for i, a in enumerate(arrays):
        for k in range(INSTANCES):
            reference, z = reference_cells(a.rows, a.number, k)
            out[i, k] = [a.correction(reference, z, c)[1] for c in CASES]
    return out


def own_cells(arrays, cells=1 << 20, sets=2000):
    """From reference cells of my own: for every device and case with reference cells the root mean square and the
    standard deviation of the error, and the mean and the spread of the root mean square in sets of 128 instances."""
    out, rng = {}, np.random.default_rng([31266, 1])
    pick = rng.random((sets, INSTANCES))
    for a in arrays[:len(DEVICES)]:
        levels = np.repeat([[0.0], [1.0]], cells, axis=1)
        draws = [rng.standard_normal(levels.shape) for _ in range(4)]
        kept = [current(a.model, levels, draws[:3], t) for t in SECONDS]
        new = [current(a.model, levels, [*draws[:2], rng.standard_normal(levels.shape)], t) for t in SECONDS]
        warm = {dt: growth(dt, draws[3]) for dt in (0, 5, 30)}
        for case in CASES:
            c, b, dt, noise, how = case
            if how in ("none", "known", "population"):
                continue
            n, late = number_of(how), (kept if noise == "kept" else new)[b] * warm[dt]
            few = min(cells, 16384 * n)                             # so many groups at most
            top = late[:, :few].reshape(2, -1, n).mean(axis=2)
            if c is None:
                e = (top[1] - top[0]) / ((a.mean[b][1] - a.mean[b][0]) * growth(dt)) - 1
            else:
                e = top[1] / kept[c][1, :few].reshape(-1, n).mean(axis=1) * a.mean[c][1] / (a.mean[b][1] * growth(dt)) - 1
            some = np.sqrt((e[(pick * len(e)).astype(int)] ** 2).mean(axis=1))
            out[a.number, case] = tuple(float(v) for v in (np.sqrt((e ** 2).mean()), e.std(), some.mean(), some.std()))
    return out


def read_noise(arrays, cells=400_000):
    """Root mean square of the read noise of a cell at the highest level, relative to its current, at every time."""
    rng, out = np.random.default_rng([31266, 2]), {}
    for a in arrays[:len(DEVICES)]:
        xi, zeta = rng.standard_normal(cells), rng.standard_normal(cells)
        out[a.number] = [float(np.sqrt((quiet_current(a.model, np.ones(cells), xi, zeta, t)[1] ** 2).mean())) for t in SECONDS]
    return out


def left_by_the_fit(a, instances=6):
    """Part of the variance of the read noise on a line, over random inputs, that the fit of the line leaves when the
    calibration has the noise of the read; first read, lines with cells of both levels."""
    before = after = 0.0
    for k in range(instances):
        rng = np.random.default_rng([3110, 0, a.rows, a.number, k])
        for w in a.slices:
            draws, w = [rng.standard_normal(w.shape) for _ in range(3)], w.astype(float)
            g, size = quiet_current(a.model, w, draws[0], draws[1], 0.0)
            noise, on = g * size * draws[2], w.sum(axis=1)
            both = (on > 0) & (on < a.rows)
            noise, w, on = noise[both], w[both], on[both]
            up, down = (noise * w).sum(axis=1) / on, (noise * (1 - w)).sum(axis=1) / (a.rows - on)
            rest = noise - w * up[:, None] - (1 - w) * down[:, None]
            before, after = (total + float(((v.sum(axis=1) / 2) ** 2 + (v ** 2).sum(axis=1) / 4).sum())
                             for total, v in ((before, noise), (after, rest)))
    return after / before


def one_drift_for_all(arrays, instances=6):
    """`pcmlike`, 8 rows, no calibrated lines, population, after one year: share delivered right with rule 7 with a
    drift exponent for every cell, as in the run, and with the mean one for all cells of a level."""
    case, number, out = (None, 4, 0, "", GAINS[2]), ARRAYS.index((8, 2)), []
    for alike in (False, True):
        a = Arrays(8, 2) if alike else arrays[number]
        a.one_drift = alike
        counts = [a.rebuild(k, [case])[case][2][1] for k in range(instances)]
        out.append([(c[RIGHT] + c[REPAIRED]) / PRODUCTS for c in counts])
    return out


def heavy(records):
    """Everything that does not depend on the files a planted error changes."""
    arrays = [Arrays(*v) for v in ARRAYS]
    h = dict(arrays=arrays, factors=all_factors(arrays), own=own_cells(arrays), noise=read_noise(arrays), sample={}, found={},
             left=[left_by_the_fit(a) for a in arrays], drift=one_drift_for_all(arrays), **heavy_second())
    print("      (factors and my own cells done)", flush=True)
    for i, a in enumerate(arrays):
        for k in SAMPLE:
            h["sample"][i, k] = a.rebuild(k)
    print("      (sample of instances done)", flush=True)
    for i, a in enumerate(arrays):
        o = records[i]["outcomes"][:, :, 0, WRONG_REPAIR]
        for k in np.unique(np.nonzero(o)[0]):
            h["found"][i, int(k)] = a.rebuild(int(k), [CASES[c] for c in np.flatnonzero(o[k])])
    return h


def noise_on_a_line(a, t=0, instances=6):
    """Variance of what the read noise adds to a line over random inputs, in levels, when the line was fitted with one
    noisy read, without noise, or with the noise of the read itself; calibration and read at the same time, lines with
    cells of both levels. Every value is a mean over the lines and slices of some instances."""
    total, count = dict.fromkeys(("one read", "no noise", "kept"), 0.0), 0
    for k in range(instances):
        g, _ = a.cells(k)
        for s, w in enumerate(a.slices):
            quiet, kept, new = (g[v][s][t] for v in ("quiet", "kept", "new"))
            both = (w.sum(axis=1) > 0) & (w.sum(axis=1) < a.rows)
            for name, read, fitted in (("one read", new, kept), ("no noise", new, quiet), ("kept", kept, kept)):
                at_rest, seen = ((v - o) / b for v, (o, b) in ((quiet, a.fit(quiet, w, t)), (read, a.fit(fitted, w, t))))
                e = (seen - at_rest)[both]
                total[name] += float(((e.sum(axis=1) / 2) ** 2 + (e ** 2).sum(axis=1) / 4).sum())
            count += int(both.sum())
    return {k: v / count for k, v in total.items()}


def averaged_reads(a, instances=12):
    """Lines fitted to the mean of very many reads, first read: only the part of the noise that is slower than 1 s stays in
    it. Share delivered right with rule 7 when that part is still the one of the read (a calibration 1 s before it), when it is
    another one (a calibration long before), without it (`no noise`), and when the line knows one other read only."""
    m, rng, out = a.model, np.random.default_rng(31269), np.zeros((instances, 4))
    slow = math.log(m.t0_s) / math.log((m.t0_s + m.t_read_s) / (2 * m.t_read_s))
    for k in range(instances):
        cells, x, lines, fits = np.random.default_rng([3110, 0, a.rows, a.number, k]), a.inputs(k, 0), [], [[], [], [], []]
        for w in a.slices:
            draws, w = [cells.standard_normal(w.shape) for _ in range(3)], w.astype(float)
            g, size = quiet_current(a.model, w, draws[0], draws[1], 0.0)
            here, there = (math.sqrt(slow) * rng.standard_normal(w.shape) for _ in range(2))
            fast, other = (math.sqrt(1 - slow) * rng.standard_normal(w.shape) for _ in range(2))
            lines.append(np.maximum(g * (1 + size * (here + fast)), 0) @ x["bits"])
            for f, e in zip(fits, (here, there, 0.0, there + other)):
                f.append(a.fit(np.maximum(g * (1 + size * e), 0), w, 0))
        for i, f in enumerate(fits):
            c = a.judge(a.convert(lines, f, 1.0, x)[0], x)[1][1]
            out[k, i] = (c[RIGHT] + c[REPAIRED]) / PRODUCTS
    return slow, out.mean(axis=0)


def mean_of_many_reads(a, t=4, sets=4):
    """The arrays of `no fit` with their lines fitted, at the time t of the read, to the mean of very many reads that share no
    noise with it: how many of the 128 deliver less than half of their products, for some sets of my own draws. The slow part of
    the noise stays in the mean."""
    m, rng, below = a.model, np.random.default_rng(31270), [0] * sets
    late = SECONDS[t] + m.t0_s
    slow = math.log(late) / math.log((late + m.t_read_s) / (2 * m.t_read_s))
    for k in range(INSTANCES):
        cells, fresh = (np.random.default_rng(v) for v in ([3110, 0, a.rows, a.number, k], [3120, 1, a.rows, a.number, k]))
        x, lines, fits = a.inputs(k, t), [], [[] for _ in below]
        for w in a.slices:
            draws, new = [cells.standard_normal(w.shape) for _ in range(3)], [fresh.standard_normal(w.shape) for _ in SECONDS][t]
            g, size = quiet_current(m, w.astype(float), draws[0], draws[1], SECONDS[t])
            lines.append(np.maximum(g * (1 + size * new), 0) @ x["bits"])
            for f in fits:
                f.append(a.fit(np.maximum(g * (1 + size * math.sqrt(slow) * rng.standard_normal(w.shape)), 0), w.astype(float), t))
        for i, f in enumerate(fits):
            c = a.judge(a.convert(lines, f, 1.0, x)[0], x)[1][1]
            below[i] += int(2 * (c[RIGHT] + c[REPAIRED]) < PRODUCTS)
    return slow, below


def heavy_second():
    """My own numbers for the second part: a sample of instances, and what the noise of the calibration does."""
    arrays = [Arrays(*v) for v in SECOND]
    h = dict(second_sample={}, average=averaged_reads(arrays[SECOND.index((16, 1))]),
             many=mean_of_many_reads(arrays[SECOND.index((4, 0))]))
    for i, a in enumerate(arrays):
        for k in SAMPLE:
            h["second_sample"][i, k] = a.rebuild_second(k)
    h["on_a_line"] = [noise_on_a_line(a) for a in arrays]
    print("      (second part done)", flush=True)
    return h


# ---------------------------------------------------------------- the records and my table
def load_records(run):
    """One dictionary for every array, in the order of ARRAYS."""
    with np.load(run / "records" / "instances.npz") as r:
        return [{k: r[f"{n}_{DEVICES[d]}_{k}"] for k in ("events", "wrong", "factor_error", "outcomes")} for n, d in ARRAYS]


def load_e31_1():
    with np.load(ROOT / E31_1 / "records" / "instances.npz") as r:
        return [{k: r[f"0_{d}_{k}"][:INSTANCES] for k in ("events", "wrong", "outcomes")} for d in range(len(DEVICES))]


def bootstrap(counts, sets=4000):
    """2.5 % and 97.5 % points of the share of the products, over the instances drawn with replacement, for
    every column of `counts`. The draws are those of `pcm_ntt.stats.ratio_bootstrap` (seed 1)."""
    pick = np.random.default_rng(1).integers(0, INSTANCES, (sets, INSTANCES))
    often = np.zeros((sets, INSTANCES))
    np.add.at(often, (np.arange(sets)[:, None], pick), 1)
    return np.percentile(often @ counts / SIZE, [2.5, 97.5], axis=0)


def my_table(records):
    rows = []
    for (n, d), r in zip(ARRAYS, records):
        good = r["outcomes"][..., RIGHT] + r["outcomes"][..., REPAIRED]
        ends = [bootstrap(good[:, :, c].astype(float)) for c in (0, 1)]
        for i, case in enumerate(CASES):
            a, b, dt, noise, how = case
            row = {"rows": n, "device": DEVICES[d], "lines_calibrated": "no" if a is None else TIMES[a], "read": TIMES[b],
                   "kelvin": str(dt), "read_noise": noise, "factor": how,
                   "factor_error_rms": math.sqrt(float((r["factor_error"][:, i] ** 2).mean())), "products": SIZE,
                   "events_per_product": int(r["events"][:, i].sum()) / SIZE, "wrong_share": int(r["wrong"][:, i].sum()) / SIZE}
            for c, name in enumerate(CHECKS):
                o = [int(v) for v in r["outcomes"][:, i, c].sum(axis=0)]
                row.update({f"{name}_delivered_right": (o[RIGHT] + o[REPAIRED]) / SIZE, f"{name}_lo": float(ends[c][0, i]),
                            f"{name}_hi": float(ends[c][1, i]), f"{name}_rejected": o[REJECTED], f"{name}_silent": o[SILENT],
                            f"{name}_wrong_repair": o[WRONG_REPAIR]})
            row.update(wrong=int(r["wrong"][:, i].sum()), case=case)     # not columns of the run
            rows.append(row)
    return rows


def cell_equals(text, value):
    """The printed cell is my value rounded to the digits it shows."""
    if isinstance(value, str):
        return text == value
    if not re.fullmatch(r"-?\d+(\.\d+)?([eE][+-]?\d+)?", text):
        return False
    if isinstance(value, (int, np.integer)) and re.fullmatch(r"-?\d+", text):
        return int(text) == int(value)
    mantissa, _, power = text.lower().partition("e")
    unit = 10.0 ** (int(power or 0) - len(mantissa.partition(".")[2]))
    return abs(float(text) - float(value)) <= 0.5 * unit * (1 + 1e-6)


class UpTo(float):
    """A bound of the Record: my value rounded, or rounded up to the next digit, and nothing larger."""


# ---------------------------------------------------------------- A. the run
def section_run(rep, run, log, records):
    rep.say("A. the run and its files")
    cfg = json.loads((run / "config.json").read_text())
    c = cfg["config"]
    rep.equal("config.json: numbers of the protocol", [
        ("points", POINTS, c.get("N")), ("q", Q, c.get("Q")), ("rows", SIZES, c.get("ROWS")), ("bits of a cell", 1, c.get("CELL_BITS")),
        ("devices", DEVICES, c.get("DEVICES")), ("instances", INSTANCES, c.get("INSTANCES")), ("inputs", PRODUCTS, c.get("BATCH")),
        ("reference cells", COUNTS, c.get("REFERENCE_CELLS")), ("seed of the new draws", 3120, c.get("SEED")),
        ("times", TIMES, list(c.get("TIMES", []))), ("records of E31.1", E31_1, c.get("E31_1_RUN")),
        ("reads", [[TIMES[a], TIMES[b], float(t)] for a, b, t in READS], c.get("READS")),
        ("factors", FACTORS, c.get("LINES")), ("without calibrated lines", GAINS, c.get("ARRAY")),
        ("noise", ["kept", "new"], c.get("NOISE")),
        ("cases", [["" if a is None else TIMES[a], TIMES[b], float(dt), noise or "new", how] for a, b, dt, noise, how in CASES],
         c.get("CASES")),
        ("G2 from", 0.9, c.get("G2_GOOD")), ("G2 loss", 0.01, c.get("G2_LOSS"))])
    rep.equal("config.json: SHA-256 of the code of the run against the repository",
              [(f, sha256(ROOT / f), v) for f, v in cfg["files"].items()])
    lines = [re.sub(r"^\[[^\]]*\] ?", "", v) for v in log.splitlines()]
    rep.item("log: names the run and ends with 'done'", lines[0] == f"E31.2 run {run.name}" and lines[-1] == "done",
             f"'{lines[0]}', '{lines[-1]}'")
    table, bad = read_csv(run / "reads.csv"), []
    at = lines.index("reads") + 1
    for i, r in enumerate([dict(zip(table[0], table[0]))] + table):
        if lines[at + i].split() != " ".join(r.values()).split():
            bad.append(f"row {i}")
    rep.item("log: its table equals reads.csv", not bad, f"{len(table) + 1} lines, {len(bad)} differ" + "".join(f"; {v}" for v in bad[:5]))
    section_sums(rep, records, INSTANCES)


def section_sums(rep, records, instances):
    shapes = [(f"{n} {DEVICES[d]} {k}", (instances, len(CASES)) + ((2, 6) if k == "outcomes" else ()), v.shape)
              for (n, d), r in zip(ARRAYS, records) for k, v in r.items()]
    rep.equal(f"records: {instances} instances and {len(CASES)} cases of every array", shapes)
    o, w, events = (np.stack([r[k] for r in records]) for k in ("outcomes", "wrong", "events"))
    sums = {"the six outcomes add up to 2048 products": o.sum(axis=-1) - PRODUCTS,
            "repaired, rejected, silent and wrongly repaired are the wrong products":
            o[..., REPAIRED:FALSE_ALARM].sum(axis=-1) - w[..., None],
            "no false alarm": o[..., FALSE_ALARM], "an instance with a wrong product has an event": (w > 0) & (events == 0)}
    for text, v in sums.items():
        rep.item(f"records: {text}", not np.any(v), f"{v.size} values, {np.count_nonzero(v)} differ")
    twice = [(AT[t, t, 0, "new", "none"], AT[t, t, 0, "new", "known"]) for t in (0, 2, 4)]
    differ = sum(int(np.any(r[k][:, i] != r[k][:, j])) for r in records for k in ("events", "outcomes") for i, j in twice)
    rep.item("records: calibrated and read at the same time and temperature the known factor is 1, so with a new noise `none` and `known` "
             "are one case that is listed twice", differ == 0, f"{len(twice) * len(records)} pairs of cases, {differ} differ")


# ---------------------------------------------------------------- B. generators and decisions
def section_tools(rep, arrays):
    rep.say("B. the generators and my decisions")
    lists = [[2500, 1, 77]] + [[3110, 1, n, k] for n in SIZES for k in range(INSTANCES)]
    for n, d in ARRAYS:
        for k in range(INSTANCES):
            lists += [[3110, 0, n, d, k]] + [[3120, kind, n, d, k] for kind in (1, 2, 3)] + [[3111, n, d, k, j] for j in (0, 1, 2, 11, 13)]
    states = {tuple(np.random.SeedSequence(v).generate_state(4)) for v in lists}
    rep.item("no two generators of the run start in the same state (cells, energies, new noise, reference cells, inputs)",
             len(states) == len(lists), f"{len(lists)} generators, {len(states)} states")
    A = np.flatnonzero(IN_A)
    for a in arrays[::len(DEVICES)]:
        rng, blocks, (i, j) = np.random.default_rng(31267), [], np.triu_indices(a.rows, 1)
        equal = np.zeros((a.rows, len(i) * len(A)), np.int64)       # every pair of equal errors with a value in A
        for places in (i, j):
            equal[np.repeat(places, len(A)), np.arange(equal.shape[1])] = np.tile(A, len(i))
        blocks.append(equal)
        for m, values in ((1, np.arange(1, Q)), (2, A), (2, np.arange(1, Q)), (3, A), (3, np.arange(1, Q)), (5, A)):
            e = np.zeros((a.rows, 4000), np.int64)
            e[np.argsort(rng.random(e.shape), axis=0)[:m], np.arange(4000)] = rng.choice(values, (m, 4000))
            blocks.append(e)
        e = np.hstack(blocks)
        dec, S = Decoders(a.rows, Q, pow(OMEGA, POINTS // a.rows, Q)), a.references @ e % Q
        five = dec.decide(S, "peterson", None, IN_A)
        theirs = [outcomes(e, *dec.decide(S[:3]), Q), outcomes(e, *without_half_turn(S, *five), Q)]
        bad, repaired = [], []
        for (verdict, take), t in zip(a.decide(S), theirs):
            right = ((e - take) % Q == 0).all(axis=0)
            mine = np.where(verdict == 0, SILENT, np.where(verdict == 2, REJECTED, np.where(right, REPAIRED, WRONG_REPAIR)))
            bad.append(int((mine != t).sum()))
            repaired.append(int((mine == REPAIRED).sum()))
        half, verdict = np.repeat(j - i == a.rows // 2, len(A)), a.decide(S[:, :equal.shape[1]])[1][0]
        rep.item(f"{a.rows} rows: my decisions against the decoders of the repository, on constructed errors of one to five outputs",
                 bad == [0, 0], f"{e.shape[1]} errors, {bad[0]} and {bad[1]} differ (three references, rule 7); "
                 f"{repaired[0]} and {repaired[1]} repaired")
        rep.item(f"{a.rows} rows: rule 7 rejects every pair of equal errors half a turn apart and repairs every other pair of equal "
                 "errors in A", (verdict[half] == 2).all() and (verdict[~half] == 1).all(), f"{half.sum()} and {(~half).sum()} pairs")


# ---------------------------------------------------------------- C. the cases of E31.1
def section_e31_1(rep, records, theirs, log):
    """R0 on the arrays of 16 rows that are given; records and theirs: one entry for every device."""
    rep.say("C. R0: the cases with 16 rows that E31.1 has too")
    names = [r["errors"] for r in read_csv(ROOT / E31_1 / "errors.csv") if r["array"] == "16 rows, 1-bit cells"][:19]
    shared = [(0, "none", "none"), (5, "known", "5 K warmer, common factor known"), (5, "none", "5 K warmer"),
              (30, "known", "30 K warmer, common factor known")]
    ok, sums = False, []
    for gate in (True, False):
        for key in ("wrong", "events", "outcomes"):
            a, b = [], []
            for d, (r, t) in enumerate(zip(records, theirs)):
                for j, time in enumerate((0, 2, 4)):
                    for dt, how, name in shared[:2] if gate else shared[2:]:
                        x, y = r[key][:, AT[time, time, dt, "kept", how]], t[key][:len(r[key]), j, names.index(name)]
                        a.append(x)
                        b.append(y[:, [0, 2]] if key == "outcomes" else y)       # there: rule all, rule 5, rule 7
                        if gate and key == "wrong":
                            sums.append(f"R0 {DEVICES[d]}, {TIMES[time]}, {name}: {x.sum()} wrong products, {y.sum()} in E31.1")
            text = ("R0, no change of temperature and 5 K with the known factor" if gate
                    else "also there, 5 K with no factor and 30 K with the known one")
            same = rep.same(f"{text}: {key} of every instance", np.array(a), np.array(b))
            ok = same if gate and key == "wrong" else ok
    if log is not None:
        rep.item("log: the counts of R0", all(f"] {v}\n" in log for v in sums), f"{len(sums)} lines")
    return ok


# ---------------------------------------------------------------- D. the factor
def section_factor(rep, theirs, h):
    """theirs: errors [array, instance, case] of the run."""
    rep.say("D. the factor of the reference cells, and the gain without calibrated lines")
    gap = np.abs(theirs - h["factors"][:len(theirs), :theirs.shape[1]])
    rep.item("error of the factor or gain of every instance and case, from the reference cells rebuilt", gap.max() < 1e-10,
             f"{gap.size} values, largest difference {gap.max():.1e}, from the last digits of k_B")
    if theirs.shape[:2] == (len(ARRAYS), INSTANCES):
        rms, z = np.sqrt((theirs ** 2).mean(axis=1)), {}
        for i, (n, d) in enumerate(ARRAYS):
            for (number, case), (_, _, middle, spread) in h["own"].items():
                if number == d:
                    z[n, d, case] = (rms[i, AT[case]] - middle) / spread
        worst = max(z, key=lambda k: abs(z[k]))
        rep.item("its root mean square follows from the statistics of the devices: within 5 standard deviations of what sets of 128 "
                 "instances with my own cells give, in every case", abs(z[worst]) < 5,
                 f"{len(z)} values, farthest {z[worst]:+.1f} ({worst[0]} rows, {DEVICES[worst[1]]}, {label(worst[2])}), "
                 f"{sum(abs(v) > 2 for v in z.values())} beyond 2")
    own, law = h["own"], {"kept": [], "new": []}
    for (d, case), v in own.items():
        if case[0] is not None and case[4] == FACTORS[4]:
            law[case[3]].append(own[d, (*case[:4], FACTORS[2])][1] / v[1] / 4)
    law_ok = rep.item("the error falls with the square root of the number of cells: my own cells, from 16 to 256, within 5 %",
                      all(abs(v - 1) < 0.05 for w in law.values() for v in w),
                      "; ".join(f"noise {k} {min(v):.3f} to {max(v):.3f} of the law" for k, v in law.items()))
    spread = {dt: E_A_SPREAD / BOLTZMANN * (1 / T_0 - 1 / (T_0 + dt)) for dt in (5, 30)}
    one = {dt: [own[d, (t, t, dt, "kept", FACTORS[1])][0] for d in range(3) for t in (0, 2, 4)] for dt in (5, 30)}
    rep.item("noise kept, one cell, calibrated and read at the same time: the error is the spread of the activation energy, "
             "0.015 eV / k_B (1/T_0 - 1/T), within 2 %", all(abs(v / spread[dt] - 1) < 0.02 for dt in one for v in one[dt]),
             ", ".join(f"{dt} K {100 * spread[dt]:.3f} %, mine {100 * min(one[dt]):.3f} to {100 * max(one[dt]):.3f} %" for dt in one))
    noise, ratio = h["noise"], []
    for d in range(3):
        ratio += [own[d, (t, t, 0, "new", FACTORS[3])][1] * 8 / (math.sqrt(2) * noise[d][t]) for t in (0, 2, 4)]
    rep.item("noise new, no change of time or temperature: the error is the read noise at the calibration and that at the read, "
             "sqrt(2) times the noise of one cell, within 4 %", all(abs(v - 1) < 0.04 for v in ratio),
             f"64 cells, {min(ratio):.3f} to {max(ratio):.3f} of it; noise of a cell at the first read "
             + ", ".join(f"{100 * noise[d][0]:.1f} %" for d in range(3)) + ", after one year "
             + ", ".join(f"{100 * noise[d][4]:.1f} %" for d in range(3)))
    more = {dt: math.exp(spread[dt] ** 2 / 2) - 1 for dt in spread}
    rep.item("protocol: the known factor is the common one to 5e-5 at 5 K and 0.14 % below the mean of the cells at 30 K",
             more[5] < 5e-5 and cell_equals("0.14", 100 * more[30]), f"exp(spread^2 / 2) - 1: {more[5]:.1e} and {100 * more[30]:.3f} %")
    first = [100 * noise[d][0] for d in range(3)]
    sixty = {k: [100 * own[d, (0, 0, 5, k, FACTORS[3])][0] for d in range(3)] for k in ("kept", "new")}
    rep.item("protocol: the noise of a cell is 4 % to 8 % of its current at the first read, and 64 cells reach 0.7 % to 1.4 % and not "
             "0.1 %", cell_equals("4", min(first)) and cell_equals("8", max(first)) and cell_equals("0.7", min(sixty["new"]))
             and cell_equals("1.4", max(sixty["new"])) and all(cell_equals("0.1", v) for v in sixty["kept"]),
             f"{min(first):.2f} % to {max(first):.2f} %; 64 cells, first read, 5 K: new " + ", ".join(f"{v:.2f} %" for v in sixty["new"])
             + ", kept " + ", ".join(f"{v:.2f} %" for v in sixty["kept"]))
    return law_ok


# ---------------------------------------------------------------- E. instances rebuilt
def section_sample(rep, records, h):
    """records: {number of the array: dictionary}, with the instances of the sample in their places."""
    rep.say("E. instances rebuilt with my own arrays")
    for i, r in records.items():
        ks = [k for e, k in h["sample"] if e == i and k < len(r["events"])]
        if not ks:
            continue
        got = [h["sample"][i, k] for k in ks]
        at = [AT[c] for c in got[0]]
        text = f"{ARRAYS[i][0]} rows, {DEVICES[ARRAYS[i][1]]}, instances {', '.join(map(str, ks))}, {len(at)} cases"
        rep.same(f"{text}: events", [[g[c][0] for c in g] for g in got], r["events"][np.ix_(ks, at)])
        rep.same(f"{text}: wrong products", [[g[c][1] for c in g] for g in got], r["wrong"][np.ix_(ks, at)])
        mine = np.array([[g[c][2] for c in g] for g in got])
        rep.same(f"{text}: outcomes of three references and of rule 7", mine, r["outcomes"][np.ix_(ks, at)],
                 f"{mine[:, :, 1, REPAIRED].sum()} repaired and {mine[:, :, 1, REJECTED].sum()} rejected by rule 7")
    theirs = sum(int(r["outcomes"][:, :, 0, WRONG_REPAIR].sum()) for r in records.values())
    mine, products = 0, set()
    for (i, k), cases in h["found"].items():
        for c, (_, _, o, places) in cases.items():
            mine += o[0][WRONG_REPAIR]
            products |= {(i, k, c[1], int(p)) for p in places}
    rep.item("the wrong repairs of three references, each found again in its instance and case", mine == theirs,
             f"{mine} and {theirs} in the records, of {len(products)} different products (array, instance, time of the read and input)")


# ---------------------------------------------------------------- F. the table, G. the gates
KEYS = ("rows", "device", "lines_calibrated", "read", "kelvin", "read_noise", "factor")
ENDS = ("three_lo", "three_hi", "rule_7_lo", "rule_7_hi")


def section_table(rep, mine, theirs):
    rep.say("F. reads.csv from the records")
    if len(mine) != len(theirs):
        return rep.item("reads.csv: rows", False, f"mine {len(mine)}, theirs {len(theirs)}")
    columns = list(theirs[0])
    for title, cols in (("cases, counts and shares", [c for c in columns if c not in ENDS]), ("intervals", list(ENDS))):
        bad = [f"{'/'.join(b[k] for k in KEYS)} {c}: mine {a.get(c)}, theirs {b[c]}"
               for a, b in zip(mine, theirs) for c in cols if c not in a or not cell_equals(b[c], a[c])]
        rep.item(f"reads.csv: {title}", not bad, f"{len(mine)} rows, {len(cols)} columns ({', '.join(cols)}), "
                 f"{len(mine) * len(cols)} cells, {len(bad)} differ" + "".join(f"; {v}" for v in bad[:5]))


def delivered(rows, check="rule_7"):
    """{(rows, device, case): share delivered right}"""
    return {(r["rows"], r["device"], r["case"]): r[f"{check}_delivered_right"] for r in rows}


def losses(p):
    """Noise kept, 0 or 5 K: how much less than the known factor 64 cells deliver, where that delivers 0.9 or more."""
    return {(n, d, c): v - p[n, d, (*c[:4], FACTORS[3])] for (n, d, c), v in p.items()
            if c[3] == "kept" and c[2] <= 5 and c[4] == "known" and v >= 0.9}


def section_gates(rep, rows, run, log, r0):
    rep.say("G. the gates")
    loss, products = losses(delivered(rows)), sum(r["products"] for r in rows)
    worst, passed = max(loss, key=loss.get), sum(r["rule_7_silent"] + r["rule_7_wrong_repair"] for r in rows)
    gates = {"R0": (r0, "section C"), "G1": (passed == 0, f"{passed} silent or wrongly repaired by rule 7 in {products} products"),
             "G2": (max(loss.values()) <= 0.01, f"{len(loss)} cases with 0.9 or more, largest loss {loss[worst]:.4f} "
                    f"({worst[0]} rows, {worst[1]}, {label(worst[2])})")}
    cfg = {k.split("_")[0]: v for k, v in json.loads((run / "config.json").read_text())["gates"].items()}
    in_log = dict(re.findall(r"\] ([RG]\d)_\w+: (\w+)$", log, re.M))
    for k, (ok, numbers) in gates.items():
        rep.item(f"{k} {'holds' if ok else 'does not hold'} for my values; config.json and the log say the same",
                 cfg.get(k) is ok and in_log.get(k) == ("PASS" if ok else "FAIL"),
                 f"{numbers}; config.json {cfg.get(k)}, log {in_log.get(k)}")
    rep.item("config.json and the log have these three gates and no other", set(cfg) == set(in_log) == set(gates))
    printed = {tuple(r[k] for k in KEYS): float(r["rule_7_delivered_right"]) for r in read_csv(run / "reads.csv")}
    of_log = [v - printed[(*k[:6], FACTORS[3])] for k, v in printed.items()
              if k[4] in ("0", "5") and k[5:] == ("kept", "known") and v >= 0.9]
    m = re.search(r"where that delivers 0\.9 or more: (\d+) cases, largest loss (\S+)\n", log)
    rep.item("log: number of cases of G2 and the largest loss, there from the four digits of reads.csv",
             m and int(m[1]) == len(of_log) and cell_equals(m[2], max(of_log)),
             f"{m and m[1]} cases, {m and m[2]}; mine {len(of_log)}, {max(of_log):.4f}")
    wrong = sum(r["wrong"] for r in rows)
    m = re.search(r"\] (\d+) products, (\d+) of them wrong; one-sided 95 % limit for a count of 0 among the wrong ones: (\S+)\n", log)
    rep.item("log: products, wrong products and the limit for a count of 0 among them",
             m and int(m[1]) == products and int(m[2]) == wrong and cell_equals(m[3], 1 - 0.05 ** (1 / wrong)),
             f"{m and m.groups()}; mine {products}, {wrong}, {1 - 0.05 ** (1 / wrong):.2e}")
    return {k: v[0] for k, v in gates.items()}


# ---------------------------------------------------------------- H. without calibrated lines, against E25
def section_e25(rep, records, second, h, sets=20000):
    """The population calibration of E25 (part B: 128 instances, 2048 inputs, other cells) at 25 degrees C."""
    rep.say("H. the arrays without calibrated lines against the population calibration of E25, and two causes")
    printed = {(int(r["rows"]), r["device"], r["time"]): int(r["wrong_outputs"]) for r in read_csv(ROOT / E25 / "miss.csv")
               if r["part"] == "B" and r["calibration"] == "two-point, population"}
    rng, chance, shown, same = np.random.default_rng(31268), {}, [], []
    first = np.argsort(rng.random((sets, 2 * INSTANCES)), axis=1)[:, :INSTANCES]      # the instances of one side, dealt anew
    with np.load(ROOT / E25 / "records" / "cases.npz") as z:
        for (n, d), r in zip(SECOND, second):
            theirs = z[f"B_{DEVICES[d]}_1b_{n}_0__outcome"]
            for b, time in enumerate(TIMES):
                o = r["outcomes"][:, FIT_CASES.index(("no fit", None, b, GAINS[2])), 0]
                x, y = ((v[:, RIGHT] + v[:, REPAIRED]) / PRODUCTS for v in (o, theirs[:, b]))
                same.append(int(theirs[:, b, REPAIRED:FALSE_ALARM].sum()) == printed[n, DEVICES[d], time])
                both, gap = np.concatenate([x, y]), abs(x.mean() - y.mean())
                dealt = 2 * np.abs(both[first].mean(axis=1) - both.mean())
                chance[n, DEVICES[d], time] = float((dealt >= gap - 1e-12).mean())
                if n < 16 and b in (0, 2, 4):
                    shown.append(f"{n} rows {DEVICES[d]} {time} {x.mean():.3f} and {y.mean():.3f}")
    worst = min(chance, key=chance.get)
    population = rep.item(
             "share delivered right with three references, one offset and gain from the population: no difference from E25 that "
             "chance does not give, permutation test over the instances at 0.05 for all cases together",
             chance[worst] * len(chance) > 0.05 and all(same),
             f"{len(chance)} cases, smallest chance {chance[worst]:.4f} ({worst[0]} rows, {worst[1]}, {worst[2]}); here and there: "
             + ", ".join(shown))
    left = h["left"]
    fit = rep.item("noise kept: the fit of a line takes out more than half of the variance of the noise of its cells, at the first read",
                   max(left) < 0.5, "it leaves " + ", ".join(f"{v:.2f} ({n} rows, {DEVICES[d]})" for (n, d), v in zip(ARRAYS, left))
                   + f"; of the size {math.sqrt(min(left)):.2f} to {math.sqrt(max(left)):.2f}")
    o = records[ARRAYS.index((8, 2))]["outcomes"][:len(h["drift"][0]), AT[None, 4, 0, "", GAINS[2]], 1]
    run, (spread, alike) = (o[:, RIGHT] + o[:, REPAIRED]) / PRODUCTS, h["drift"]
    drift = rep.item("pcmlike, 8 rows, no calibrated lines, population, after one year: the spread of the drift exponents is what "
                     "makes it fail", np.array_equal(run, spread) and np.mean(alike) > 0.99,
                     f"{len(run)} instances: {np.mean(spread):.3f} as in the run, {np.mean(alike):.3f} with one exponent for all "
                     "cells of a level")
    return dict(fit=fit, drift=drift, population=population)


# ---------------------------------------------------------------- I. the second part
def in_the_first(case):
    """The case of the first part that a case of the second one repeats, if there is one."""
    fit, a, b, how = case
    return {"no fit": (None, b, 0, "", how), "one read": (a, b, 0, "new", how)}.get(fit)


def load_second(run):
    """One dictionary for every array of the second part, in the order of SECOND."""
    with np.load(run / "records" / "fits.npz") as r:
        return [{k: r[f"{n}_{DEVICES[d]}_{k}"] for k in ("events", "wrong", "outcomes")} for n, d in SECOND]


def second_table(second):
    rows = []
    for (n, d), r in zip(SECOND, second):
        good = r["outcomes"][..., RIGHT] + r["outcomes"][..., REPAIRED]
        ends = [bootstrap(good[:, :, c].astype(float)) for c in (0, 1)]
        for i, case in enumerate(FIT_CASES):
            fit, a, b, how = case
            row = {"rows": n, "device": DEVICES[d], "fit": fit, "lines_calibrated": "no" if a is None else TIMES[a], "read": TIMES[b],
                   "factor": how, "products": SIZE, "events_per_product": int(r["events"][:, i].sum()) / SIZE,
                   "wrong_share": int(r["wrong"][:, i].sum()) / SIZE}
            for c, name in enumerate(CHECKS):
                o = [int(v) for v in r["outcomes"][:, i, c].sum(axis=0)]
                row.update({f"{name}_delivered_right": (o[RIGHT] + o[REPAIRED]) / SIZE, f"{name}_lo": float(ends[c][0, i]),
                            f"{name}_hi": float(ends[c][1, i]), f"{name}_silent": o[SILENT], f"{name}_wrong_repair": o[WRONG_REPAIR]})
            row.update(wrong=int(r["wrong"][:, i].sum()), case=case)
            rows.append(row)
    return rows


def section_second(rep, run, log, records, second, h):
    """Files, table, repeated cases, factor, sample and gates of the second part. Returns my table and whether every
    gate holds for my values."""
    rep.say("I. the second part: the read noise in the calibration, and 4 rows")
    cfg = json.loads((run / "config_fits.json").read_text())
    rep.equal("config_fits.json: SHA-256 of the code of the run against the repository",
              [(f, sha256(ROOT / f), v) for f, v in cfg["files"].items()])
    lines, printed = [re.sub(r"^\[[^\]]*\] ?", "", v) for v in log.splitlines()], read_csv(run / "fits.csv")
    at = lines.index("fits") + 1
    bad = [i for i, r in enumerate([dict(zip(printed[0], printed[0]))] + printed)
           if lines[at + i].split() != " ".join(r.values()).split()]
    rep.item("log of the second part: ends with 'done', and its table equals fits.csv", lines[-1] == "done" and not bad,
             f"{len(printed) + 1} lines, {len(bad)} differ")
    o, w = (np.stack([r[k] for r in second]) for k in ("outcomes", "wrong"))
    rep.item("records: 128 instances and 28 cases of nine arrays, whose six outcomes add up to 2048 products and hold the wrong ones",
             o.shape == (len(SECOND), INSTANCES, len(FIT_CASES), 2, 6) and not (o.sum(axis=-1) - PRODUCTS).any()
             and not (o[..., REPAIRED:FALSE_ALARM].sum(axis=-1) - w[..., None]).any() and not o[..., FALSE_ALARM].any(), f"{w.size} values")
    pairs = [(i, AT[in_the_first(c)]) for i, c in enumerate(FIT_CASES) if in_the_first(c)]
    mine, theirs = [], []
    for v, r in zip(second, (records[ARRAYS.index(a)] for a in SECOND if a in ARRAYS)):
        for i, j in pairs:
            mine.append(np.column_stack([v["events"][:, i], v["wrong"][:, i], v["outcomes"][:, i].reshape(INSTANCES, -1)]))
            theirs.append(np.column_stack([r["events"][:, j], r["wrong"][:, j], r["outcomes"][:, j].reshape(INSTANCES, -1)]))
    same = rep.same("the cases that both parts have, on 16 and 8 rows: events, wrong products and outcomes of every instance",
                    np.array(mine), np.array(theirs), f"{len(mine)} cases")
    got, places = h["second_sample"], sorted(h["second_sample"])
    at = [FIT_CASES.index(c) for c in got[places[0]]]
    who = f"instances {', '.join(str(v) for v in sorted({k for _, k in places}))} of {len({i for i, _ in places})} arrays"
    for key, k in (("events", 0), ("wrong", 1), ("outcomes", 2)):
        rep.same(f"{who} rebuilt with my own model, {len(at)} cases: {key}", [[g[k] for g in got[v].values()] for v in places],
                 [second[i][key][n, at] for i, n in places])
    rows, more = second_table(second), []
    columns = list(printed[0])
    for r, q in zip(rows, printed):
        more += [f"{r['rows']}/{r['device']}/{'/'.join(map(str, r['case']))} {c}: mine {r.get(c)}, theirs {q[c]}"
                 for c in columns if c not in r or not cell_equals(q[c], r[c])]
    rep.item("fits.csv from its records, with the intervals", len(rows) == len(printed) and not more,
             f"{len(rows)} rows, {len(columns)} columns ({', '.join(columns)}), {len(more)} cells differ"
             + "".join(f"; {v}" for v in more[:5]))
    passed = sum(r["rule_7_silent"] + r["rule_7_wrong_repair"] for r in rows)
    in_config, in_log = cfg.get("gates", {}), dict(re.findall(r"\] ([RG]\d)_\w+: (\w+)$", log, re.M))
    gates = {"R0": same, "G1": passed == 0}
    in_config = {k.split("_")[0]: v for k, v in in_config.items()}
    rep.item("gates of the second part: mine, those of config_fits.json and those of the log",
             bool(in_config) and set(in_config) == set(in_log)
             and all(gates.get(k) is v and in_log[k] == ("PASS" if v else "FAIL") for k, v in in_config.items()),
             f"mine {gates}, config {in_config}, log {in_log}; {passed} silent or wrongly repaired by rule 7")
    line = h["on_a_line"]
    rep.item("noise that a line carries: least when it was fitted with the noise of the read, more when fitted without noise, most when "
             "fitted to one other noisy read", all(v["kept"] < v["no noise"] < v["one read"] for v in line),
             "variance in levels, first read: " + "; ".join(
                 f"{n} rows, {DEVICES[d]} {v['kept']:.4f}, {v['no noise']:.4f}, {v['one read']:.4f}" for (n, d), v in zip(SECOND, line)))
    m = re.search(r"\] R0 (\d+) cases of the first part, .*: (\w+)\n", log)
    w = sum(r["wrong"] for r in rows)
    n = re.search(r"\] (\d+) products, (\d+) of them wrong; one-sided 95 % limit for a count of 0 among them: (\S+)\n", log)
    rep.item("log of the second part: cases of R0, products, wrong products and the limit for a count of 0 among them",
             m and (int(m[1]), m[2]) == (len(mine), str(same)) and n and int(n[1]) == len(rows) * SIZE and int(n[2]) == w
             and cell_equals(n[3], 1 - 0.05 ** (1 / w)),
             f"{m and m.groups()}, {n and n.groups()}; mine {len(mine)}, {len(rows) * SIZE}, {w}")
    slow, (shared, apart, none, one) = h["average"]
    rep.item("hermes2, 16 rows, first read, a line fitted to the mean of very many reads: made long before the read it lies between the "
             "fit without noise and that to one read; made just before the read it shares the slow part of the noise and does better "
             "than both", one < apart < none < shared,
             f"1 s before {shared:.3f}, long before {apart:.3f}, without noise {none:.3f}, one read {one:.3f}; the part of the noise that "
             f"stays in the mean is {slow:.2f} of its variance, my own draws")
    o = second[SECOND.index((4, 0))]["outcomes"][:, [FIT_CASES.index(c) for c in (
        ("no fit", None, 4, GAINS[0]), ("one read", 4, 4, "none"), ("no noise", 4, 4, "none"))], 1]
    below = (2 * (o[..., RIGHT] + o[..., REPAIRED]) < PRODUCTS).sum(axis=0)
    many = float(np.mean(h["many"][1]))
    rep.item("hermes1, 4 rows, after one year, arrays that deliver less than half: fewest with lines fitted without noise, then with the "
             "mean of many reads, whose slow part stays, then with one read and without a fit",
             below[2] <= many <= below[1] <= below[0], f"{below[2]}, {many:.1f} ({', '.join(map(str, h['many'][1]))} in "
             f"{len(h['many'][1])} sets of my own draws), {below[1]} and {below[0]} of {INSTANCES}; slow part {h['many'][0]:.2f} of the "
             "variance")
    ratio = []
    for a, left in zip(h["arrays"], h["left"]):                     # n cells: n/2 before the fit and (n - 1)/4 after it
        n = np.concatenate([w.sum(axis=1) for w in a.slices])
        n = n[(n > 0) & (n < a.rows)]
        ratio.append(left / (((n - 1) / 4).sum() / (n / 2).sum()))
    rep.item("the fit of a line with n cells at the highest level takes out (n + 1)/2n of the variance of their noise over uniform inputs: "
             "what it leaves, (n - 1)/2n, summed over the lines of an array, against the noise measured on them, within 10 %",
             all(abs(v - 1) < 0.1 for v in ratio), "ratio " + ", ".join(
                 f"{v:.3f} ({n} rows, {DEVICES[d]})" for (n, d), v in zip(ARRAYS, ratio)))
    return rows, gates, dict(average=one < apart < none, many=many)


def section_protocol(rep):
    """Numbers of the protocol that follow from the law of the noise and the sizes of the arrays."""
    shared = []
    for d in DEVICES:                                               # noise slower than 1 s in what a cell has gathered since t_0
        m = MODELS[d]
        shared.append(math.log(m.t0_s / 1.0) / math.log((m.t0_s + m.t_read_s) / (2 * m.t_read_s)))
    rep.item("protocol: two reads 1 s apart share 0.17 to 0.29 of the variance of their noise at the first read, two reads 1 h apart "
             "none of it", cell_equals("0.17", min(shared)) and cell_equals("0.29", max(shared))
             and max(MODELS[d].t0_s for d in DEVICES) < 3600,
             ", ".join(f"{v:.3f} ({d})" for v, d in zip(shared, DEVICES)))
    sizes = [BITS * n * n for n in SECOND_SIZES]
    rep.item("protocol: 3328, 832 and 208 cells of an array of 16, 8 and 4 rows", sizes == [3328, 832, 208], f"{sizes}, with 13 slices")


# ---------------------------------------------------------------- J. the Record
NUM = r"-?\d+(?:\.\d+)?(?:e[+-]?\d+)?"
MASKED = r"\b(?:E\d+(?:\.\d+)?|G\d|R\d|hermes\d)\b"          # names with a digit are no numbers


def joined(text):
    """One line, no bold marks, the digit groups of a number joined."""
    text = re.sub(r"\s+", " ", text.replace("**", ""))
    return re.sub(r"(?<![\d.])\d{1,3}(?: \d{3})+(?![\d.])", lambda m: m.group(0).replace(" ", ""), text)


def fits_number(text, value):
    if cell_equals(text, value):
        return True
    digits = len(text.partition(".")[2])
    return isinstance(value, UpTo) and "e" not in text and 0 <= float(text) - value < 10.0 ** -digits


def record_statements(run, logs, rows, second, records, second_records, gates, law_ok, causes):
    """Every sentence of the Record, in its order: a name, the text with {} for every number that I compute,
    my values for them, whether what it says besides holds, and the numbers behind that."""
    out, p, q, by = [], delivered(rows), delivered(second), {(r["rows"], r["device"], r["case"]): r for r in rows}
    two, one, (sixteen, sixty, most) = DEVICES[1:], FACTORS[1], FACTORS[2:5]
    once = [r for r in rows if r["case"] not in TWICE]
    more = [r for r in second if r["rows"] not in SIZES or not in_the_first(r["case"])]
    products, wrong = ([sum(r[k] for r in v) for v in (once, more)] for k in ("products", "wrong"))

    def say(name, text, *values, holds=True, why=""):
        out.append((name, text, list(values), bool(holds), why))

    def off(noise, how, use):
        """Errors of the factor in percent, over the arrays and the reads that `use` takes."""
        return [100 * r["factor_error_rms"] for (_, _, c), r in by.items()
                if c[0] is not None and c[3:] == (noise, how) and use(*c[:3])]

    def lost(noise, how, kelvin, good=True):
        """The most that cells deliver less than the known factor where that delivers 0.9 or more, or
        (good=False) less than that."""
        return UpTo(max(v - p[n, d, (*c[:4], how)] for (n, d, c), v in p.items()
                        if c[3:] == (noise, "known") and c[2] in kelvin and (v >= 0.9) is good))

    def arrays_below(d, case, n=4):
        """Of the 128 arrays: how many deliver less than half of their products, how many every one, how many between."""
        o = second_records[SECOND.index((n, DEVICES.index(d)))]["outcomes"][:, FIT_CASES.index(case), 1]
        good = o[:, RIGHT] + o[:, REPAIRED]
        return int((2 * good < PRODUCTS).sum()), int((good == PRODUCTS).sum()), int(((2 * good >= PRODUCTS) & (good < PRODUCTS)).sum())

    # the run
    clock = [re.findall(r"^\[\S+ (\d\d:\d\d):\d\d JST\]", v, re.M) for v in logs]
    say("the run",
        f"Run `{run.name}` ({clock[0][0]} to {clock[0][-1]} JST; the second part {clock[1][0]} to {clock[1][-1]}): tables `reads.csv` "
        f"and `fits.csv` in `results/E31.2/{run.name}/`, logs `logs/E31.2/E31.2_{run.name}.log` and "
        f"`logs/E31.2/E31.2_{run.name}_fits.log`. R0 and G1 of both parts and G2 PASS. Taken once, the cases have {{}} products in the "
        "first part and {} more in the second, {} and {} of them wrong before the check.", *products, *wrong, holds=all(gates.values()))
    say("what the numbers are",
        "Where nothing else is said, the numbers below are shares of the products delivered right with four references and rule 7 "
        "(`rule_7_delivered_right`), at {} degrees C; the rest is rejected and has to be computed again.", 25,
        holds=all(r["rule_7_silent"] + r["rule_7_wrong_repair"] == 0 for r in rows + second))
    half = {(r["rows"], r["device"], str(r["case"])): max(r["rule_7_hi"] - r["rule_7_delivered_right"],
                                                         r["rule_7_delivered_right"] - r["rule_7_lo"]) for r in rows + second}
    widest, together = max(half, key=half.get), []
    for r in records:
        good = r["outcomes"][:, :, 1, RIGHT] + r["outcomes"][:, :, 1, REPAIRED]
        for c in CASES:
            for how in (sixty, most) if c[4] == "known" else ():
                a, b = good[:, AT[c]], good[:, AT[(*c[:4], how)]]
                if min(a.std(), b.std()) > 1e-3 * PRODUCTS:
                    together.append(float(np.corrcoef(a, b)[0, 1]))
    say("the intervals",
        "The {} % intervals over the {} arrays reach at most {} from the value (`rule_7_lo`, `rule_7_hi`); the cases of one device, "
        "number of rows and time of the read share their arrays and inputs, so that differences between them are more certain than "
        "the intervals say.", 95, INSTANCES, UpTo(half[widest]), holds=min(together) > 0,
        why=f"both tables, widest at {widest[0]} rows, {widest[1]}, {widest[2]}; 64 and 256 cells against the known factor: "
        f"{len(together)} pairs of cases, correlation over the instances {min(together):.2f} to {max(together):.2f}")

    # what the calibration knows of the noise
    known = {(n, d, t): [p[n, d, (t, t, 0, "kept", "none")] if n in SIZES else None, q[n, d, ("no noise", t, t, "none")],
                         q[n, d, ("one read", t, t, "none")], q[n, d, ("no fit", None, t, GAINS[2])]]
             for n in SECOND_SIZES for d in DEVICES for t in (0, 2, 4)}
    falls = {k: (1.0 if v[0] is None else v[0]) - v[2] for k, v in known.items()}
    say("what a calibration knows, the headline",
        "What a calibration knows of the read noise decides over {} rows, on `hermes1` also over {}, and hardly at all over {}.", 16, 8,
        4, holds=max(v for k, v in falls.items() if k[0] == 8 and k[1] in two) < 0.2 < min(falls[8, "hermes1", t] for t in (0, 2, 4))
        and max(v for k, v in falls.items() if k[0] == 4) < 0.05,
        why="8 rows lose " + ", ".join(f"{v:.3f} ({d}, {TIMES[t]})" for (n, d, t), v in falls.items() if n == 8))
    say("what a calibration knows, the table",
        "Calibration at the time of the read; every line fitted with the noise of this read (`kept`) / without noise / with the noise "
        "of another read, and no line fitted (population):")
    say("the first number", "The first number is the calibration of E25, E29 and E31.1.", holds=gates["R0"])
    say("what the fit does",
        "The fit of a line takes out more than half of the variance of its own noise (for uniform inputs (n + 1)/2n on a line with n "
        "cells at the highest level), and that is most of what makes {} rows work on these devices; a calibration made before the read "
        "does not know that noise, so the number is an upper limit.", 16,
        holds=causes["fit"] and all(v[0] is None or v[0] >= max(v[1:3]) for v in known.values()), why="section H and the table")
    say("many reads averaged",
        "A calibration that averages many reads, made so long before the read that the two share no noise, lies between the second and "
        "the third, since the slow part of the noise cannot be averaged out.", holds=causes["average"], why="section I")
    say("fitted to one other read",
        "Fitted to one other read, the lines of `hermes2` on {} rows are no better than without a fit ({} against {}).", 16,
        *known[16, "hermes2", 0][2:], holds=all(known[16, "hermes2", t][2] <= known[16, "hermes2", t][3] + 0.001 for t in (0, 2, 4)))
    say("4 rows, fitted or not", "With {} rows every device delivers {} or more in each of these cases, fitted or not.", 4,
        min(min(v[1:]) for k, v in known.items() if k[0] == 4))
    crowd = {(d, t): arrays_below(d, ("no fit", None, t, GAINS[2])) for d in DEVICES for t in range(5)}
    say("4 rows, whole arrays",
        "There an array delivers all of its products or few: of the {} arrays of `hermes1` without a fit {} deliver less than half at "
        "the first read and {} after one year.", INSTANCES, crowd["hermes1", 0][0], crowd["hermes1", 4][0],
        holds=max(v[2] for v in crowd.values()) <= 1,
        why=f"between half and all: {sum(v[2] for v in crowd.values())} array in all these cases")

    # calibrated once
    bare = {(n, d, c): v for (n, d, c), v in p.items() if c[4] == "none" and (c[0] != c[1] or c[2])}
    say("a common factor, the headline",
        "With {} rows drift and temperature need a common factor, and {} reference cells give most of it.", 16, 64,
        holds=max(v for k, v in bare.items() if k[0] == 16) < 0.05 and max(lost(v, sixty, (0, 5, 30)) for v in ("kept", "new")) < 0.1)
    say("without a factor",
        "Without one hardly any product comes out right there once the read is an hour later or 5 K warmer ({} at most); {} rows bear "
        "more, `hermes2` with a new noise {} one hour after a calibration at the first read.",
        UpTo(max(v for k, v in bare.items() if k[0] == 16)), 8, p[8, "hermes2", (0, 1, 0, "new", "none")])
    say("calibrated once, the table",
        "Every line calibrated once, {} reference cells (in brackets the known factor); the heads give the calibration and the read, "
        "or the time of both and the change of temperature:", 64)
    heads = [(*c, noise, how) for c in COLUMNS.values() for noise in ("kept", "new") for how in (sixty, "known")]
    say("hermes1 in that table",
        "`hermes1` is left out; on {} rows it delivers {} at most in the cases of this table and on {} rows with a new noise {}.", 16,
        UpTo(max(p[16, "hermes1", c] for c in heads)), 8, UpTo(max(p[8, "hermes1", c] for c in heads if c[3] == "new")))
    g2 = losses(p)
    say("64 cells, noise kept",
        "With the noise kept {} cells follow the known factor to {} % at 5 K and to {} % between the times, and where that factor "
        "delivers {} or more they lose at most {} at 0 and 5 K (G2, {} cases); {} cells lose up to {} there and one cell up to {}.",
        64, UpTo(max(off("kept", sixty, lambda a, b, dt: a == b and dt == 5))),
        UpTo(max(off("kept", sixty, lambda a, b, dt: a != b and dt <= 5))), 0.9, UpTo(max(g2.values())), len(g2),
        16, lost("kept", sixteen, (0, 5)), lost("kept", one, (0, 5)), holds=law_ok)
    warm = off("kept", sixty, lambda a, b, dt: dt == 30)
    say("64 cells at 30 K",
        "At 30 K the spread of the activation energies puts the factor of {} cells off by {} % to {} % and they lose up to {} where "
        "the known factor delivers {} or more, and up to {} elsewhere.", 64, min(warm), max(warm), lost("kept", sixty, (30,)), 0.9,
        lost("kept", sixty, (30,), False))
    say("256 cells, noise kept", "{} cells lose at most {} where it delivers {} or more.", 256, lost("kept", most, (0, 5, 30)), 0.9)
    same = [f(off("new", how, lambda a, b, dt: a == b and dt == 0)) for how in (sixty, most) for f in (min, max)]
    say("noise new",
        "With a new noise the factor of {} cells is off by {} % to {} % and that of {} by {} % to {} % already when nothing else has "
        "changed, since the cells carry their own noise into it; where the known factor delivers {} or more {} cells lose up to {}, "
        "{} up to {}.", 64, *same[:2], 256, *same[2:], 0.9, 64, lost("new", sixty, (0, 5, 30)), 256, lost("new", most, (0, 5, 30)),
        why=f"elsewhere up to {lost('new', sixty, (0, 5, 30), False):.3f} and {lost('new', most, (0, 5, 30), False):.3f}")

    # no calibrated lines
    free = {(n, d, c[2]): v for (n, d, c), v in q.items() if c[0] == "no fit" and c[3] == GAINS[0]}
    warmer = {(n, d, b, dt): v for (n, d, (a, b, dt, _, g)), v in p.items() if a is None and g == GAINS[0]}
    late = {(d, a, b): p[8, d, (a, b, 0, "new", sixty)] for d in two for a, b in ((0, 0), (0, 1), (0, 2), (1, 2), (2, 2), (2, 4))}
    say("no calibration of a line, the headline",
        "Small arrays work without a calibration of their lines: one offset and one gain for the whole array, from {} reference cells "
        "of the lowest and as many of the highest level that are read at the same time as the array (`fits.csv`, `no fit`):", 64,
        holds=min(v for k, v in free.items() if k[0] == 4) > 0.9)
    alone = {(d, b): arrays_below(d, ("no fit", None, b, GAINS[0])) for d in DEVICES for b in range(len(TIMES))}
    day = second_records[SECOND.index((4, 0))]["outcomes"][:, FIT_CASES.index(("no fit", None, 2, GAINS[0])), 1].sum(axis=0)
    say("4 rows without calibrated lines",
        "With {} rows `hermes2` and `pcmlike` deliver {} or more up to one year, and `hermes1` {} at the first read and {} after one "
        "year.", 4, min(v for (n, d, _), v in free.items() if n == 4 and d in two), free[4, "hermes1", 0], free[4, "hermes1", 4])
    say("4 rows without calibrated lines, whole arrays",
        "The loss is whole arrays: {}, {}, {} and {} of the {} arrays of `hermes1` deliver less than half of their products at the first "
        "read, after 1 day, {} days and one year, {} of `pcmlike` and {} of `hermes2` after one year, and {} or more deliver every "
        "product.", *(alone["hermes1", b][0] for b in (0, 2, 3, 4)), INSTANCES, 30, alone["pcmlike", 4][0], alone["hermes2", 4][0],
        min(v[1] for v in alone.values()), holds=max(v[2] for v in alone.values()) <= 1,
        why=f"after 30 days also {alone['pcmlike', 3][0]} of pcmlike; between half and all "
        f"{sum(v[2] for v in alone.values())} arrays in all")
    say("4 rows, before the check",
        "After 1 day {} % of the products of `hermes1` are wrong before the check, which repairs most of them.",
        100 * day[REPAIRED:FALSE_ALARM].sum() / SIZE, holds=day[REPAIRED] > 0.5 * day[REPAIRED:FALSE_ALARM].sum(),
        why=f"{100 * day[REPAIRED] / day[REPAIRED:FALSE_ALARM].sum():.1f} % of the wrong ones")
    say("8 rows without calibrated lines",
        "{} rows work on `hermes2` up to {} days and on `pcmlike` for one day, within that day as much as with every line calibrated at "
        "the first read and a factor from {} cells ({} and {} after one day).", 8, 30, 64, *(late[d, 0, 2] for d in two),
        holds=all(free[8, d, b] >= late[d, 0, b] - 0.001 for d in two for b in (0, 1, 2)) and free[8, "hermes2", 3] > 0.9,
        why=f"hermes2 {free[8, 'hermes2', 3]:.3f} after 30 days and {free[8, 'hermes2', 4]:.3f} after one year")
    say("lines calibrated later",
        "Lines of `pcmlike` that are calibrated later keep more, {} or more after one day when calibrated 1 h or 1 day after "
        "programming and {} after one year when calibrated after one day, because its cells drift apart.",
        min(late["pcmlike", a, 2] for a in (1, 2)), late["pcmlike", 2, 4], holds=causes["drift"], why="section H")
    say("8 rows, warmer",
        "After one day and 5 K warmer the {} rows deliver {} and {}, 30 K warmer {} and {}. `hermes1` works with {} rows only.", 8,
        *(warmer[8, d, 2, dt] for dt in (5, 30) for d in two), 4,
        holds=max(free[8, "hermes1", b] for b in range(5)) < 0.2 and min(free[4, "hermes1", b] for b in range(5)) > 0.9)
    rest = max(v for (n, d, b), v in free.items() if n == 16 and (d, b) != ("pcmlike", 0))
    say("16 rows without calibrated lines",
        "On {} rows this works for `pcmlike` at the first read only ({}). No cell of the array is ever read by itself for it.", 16,
        free[16, "pcmlike", 0], holds=rest < 0.5, why=f"at other times and on the others at most {rest:.3f}")
    lasting = {(d, a, b): q[4, d, ("one read", a, b, sixty)] for d in DEVICES for a, b in ((0, 2), (2, 3), (2, 4))}
    quiet = [arrays_below(d, ("no noise", a, b, sixty))[1] for d, a, b in lasting]
    say("4 rows calibrated once",
        "With {} rows a calibration to one read lasts on `hermes2` and `pcmlike`: fitted once, at the first read or after one day, with a "
        "factor from {} cells, `hermes2` and `pcmlike` deliver {} after one day, {} days and one year, and `hermes1` {} or more, {} of its "
        "{} arrays delivering less than half one year after a calibration at one day. Fitted without noise, every array of every device "
        "delivers all products in these cases.", 4, 64, min(v for (d, _, _), v in lasting.items() if d in two), 30,
        min(v for (d, _, _), v in lasting.items() if d == "hermes1"), arrays_below("hermes1", ("one read", 2, 4, sixty))[0], INSTANCES,
        holds=min(quiet) == INSTANCES,
        why=f"without noise {min(quiet)} of {INSTANCES} arrays deliver every product in each of the nine cases")

    # the check, and what it says
    hit = sum(int((r["outcomes"][:, :, 0, WRONG_REPAIR].sum(axis=1) > 0).sum()) for r in records)
    say("no wrong product passes",
        "No wrong product passes (G1): four references pass none as clean and repair none wrongly in {} wrong products, an upper limit "
        "of {} with the products taken as independent.", sum(wrong), 1 - 0.05 ** (1 / sum(wrong)), holds=gates["G1"])
    say("three references",
        "Three references pass none and repair {} wrongly, in {} of the {} arrays of the first part, and none in the cases that the second "
        "part adds.", sum(r["three_wrong_repair"] for r in once), hit, len(ARRAYS) * INSTANCES,
        holds=sum(r["three_silent"] for r in once + more) == 0 and sum(r["three_wrong_repair"] for r in more) == 0)
    say("what an old calibration costs", "With four references a calibration that has lost its hold costs work, not right results.",
        holds=gates["G1"])
    say("the earlier results",
        "What this says: the results of E25, E29 and E31.1 for {} rows with lines calibrated one by one are those of a calibration that "
        "knows the read noise; they are upper limits, and with a fit to another read they hold for `pcmlike` at the first read only.",
        16, holds=[k for k, v in known.items() if k[0] == 16 and v[0] > 0.1 and falls[k] < 0.01] == [(16, "pcmlike", 0)])
    say("what does not depend on it",
        "The results with the population calibration do not depend on it, nor do those of the check itself.",
        holds=causes["population"] and gates["G1"], why="section H and G1")
    eight, below = {(d, b): free[8, d, b] for d in DEVICES for b in (2, 3)}, arrays_below("hermes1", ("no noise", 4, 4, "none"))[0]
    say("the size of the arrays",
        "Of the sizes tried here only {} rows keep delivering over days on all three devices without a fit of their lines, at {} degrees "
        "C, with two reference columns of {} cells read with them: all arrays of `hermes2` and `pcmlike` but {} and {} of {} up to one "
        "year, and all but {} of `hermes1`, which a fit without noise brings back.", 4, 25, 64,
        *(max(alone[d, b][0] for b in range(5)) for d in two), INSTANCES, max(alone["hermes1", b][0] for b in range(5)),
        holds=min(eight.values()) < 0.9 < min(v for k, v in free.items() if k[0] == 4) and below == 0,
        why="8 rows without a fit: " + ", ".join(f"{v:.3f} ({d}, {TIMES[b]})" for (d, b), v in eight.items() if v > 0.9)
        + f"; hermes1 fitted without noise after one year: {below} arrays fail, to the mean of many reads {causes['many']:.1f} (section I)")
    stages = [r for r in read_csv(ROOT / E29 / "system.csv") if r["scheme"].startswith("4 references")]
    cost = {r["radix"]: (int(r["stages"]), int(r["conversions"])) for r in stages}
    say("stages of 4 points",
        "A transform in stages of {} points (E29: no wrong transform under four references) uses four such arrays and twice the "
        "conversions of stages of {} points, {} against {}, and an array that has failed has its sub-transforms rejected and computed "
        "again digitally.", 4, 16,
        cost["4"][1], cost["16"][1], holds=sum(int(r["wrong_transforms"]) for r in stages) == 0 and cost["4"][0] == 4
        and cost["4"][1] == 2 * cost["16"][1], why=f"E29, system.csv: {len(stages)} cases with four references")
    pairs = [r for r in read_csv(ROOT / E27_2 / "staged.csv") if r["radix"] == "4"]
    taken, given = (sum(int(r[k]) for r in pairs) for k in ("pairs_taken_by_rule_5", "of_these_rejected_by_rule_7"))
    largest = max(pairs, key=lambda r: int(r["of_these_rejected_by_rule_7"]))
    say("rule 7 on 4 points",
        "The shares here are with rule 7, which gives up {} % of the pairs that rule 5 repairs on {} points (E27.2, nearly all of them on "
        "`pcmlike` with the population calibration after one year).", 100 * given / taken, 4,
        holds=(largest["device"], largest["calibration"], largest["time"]) == ("pcmlike", "two-point, population", "1 year")
        and int(largest["of_these_rejected_by_rule_7"]) > 0.9 * given,
        why=f"E27.2, staged.csv: {given} of {taken}, {largest['of_these_rejected_by_rule_7']} of them in one case ({largest['device']}, "
        f"{largest['calibration']}, {largest['time']})")
    say("what is not among the cases",
        "{} rows at another temperature, stages of {} points mixed with others, and noise that changes between the conversions of one "
        "product are not among the cases.", 4, 8)
    return out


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


def known_tables(rows, second):
    """For every table of the Record its header, the first cells of its rows, and a function from these to the other
    cells: the form of a cell and my values."""
    p, q, two = delivered(rows), delivered(second), [f"`{d}`" for d in DEVICES[1:]]
    moments, every = ["first read", "1 h", "1 day", "30 days", "1 year"], [[str(n), f"`{d}`"] for n in SECOND_SIZES for d in DEVICES]

    def fitted(n, device):
        n, d, out = int(n), device.strip("`"), []
        for t in (0, 2, 4):
            values = [q[n, d, (fit, t, t, "none")] for fit in ("no noise", "one read")] + [q[n, d, ("no fit", None, t, GAINS[2])]]
            out.append(("{} / {} / {} / {}", [p[n, d, (t, t, 0, "kept", "none")], *values]) if n in SIZES
                       else ("\u2013 / {} / {} / {}", values))
        return out

    def once(n, device, noise):
        return [("{} ({})", [p[int(n), device.strip("`"), (*c, noise, how)] for how in (FACTORS[3], "known")]) for c in COLUMNS.values()]

    def free(n, device):
        return [("{}", [q[int(n), device.strip("`"), ("no fit", None, b, GAINS[0])]]) for b in range(len(TIMES))]
    return [(["rows", "device", "first read", "after 1 day", "after 1 year"], every, fitted),
            (["rows", "device", "read noise", *COLUMNS], [[str(n), d, noise] for n in SIZES for d in two for noise in ("kept", "new")],
             once), (["rows", "device", *moments], every[len(DEVICES):], free)]


def section_record(rep, protocol, statements, tables):
    """R4: the tables cell by cell, the sentences from my values, and nothing left over."""
    rep.say("J. the Record (R4)")
    record = protocol.split("## Record", 1)[1]
    if not rep.item("the Record is written", record.strip(), f"{len(record.split())} words"):
        return
    found = record_tables(record)
    rep.item("Record: it has the three tables that I know, in this order", [v[0] for v in found] == [v[0] for v in tables],
             f"{len(found)} and {len(tables)}")
    for (header, body), (_, heads, mine) in zip(found, tables):
        width, bad, cells = len(heads[0]), [], 0
        for row in body:
            if row[:width] not in heads or len(row) != len(header):
                bad.append(f"row {' '.join(row[:width])} is not known")
                continue
            for name, text, (form, values) in zip(header[width:], row[width:], mine(*row[:width])):
                cells += len(values)
                shown = re.findall(NUM, text)
                if re.sub(NUM, "{}", text) != form or any(not re.fullmatch(r"\d\.\d{3}", v) for v in shown):
                    bad.append(f"{' '.join(row[:width])}, {name}: '{text}'")
                bad += [f"{' '.join(row[:width])}, {name}: {s}, mine {v:.5f}" for s, v in zip(shown, values) if not cell_equals(s, v)]
        rep.item(f"Record, table '{' | '.join(header[:4])} ...': every cell, and every row that belongs to it once",
                 not bad and [r[:width] for r in body] == heads, f"{len(body)} rows, {cells} numbers, {len(bad)} differ"
                 + "".join(f"; {v}" for v in bad[:5]))

    def mask(text):
        return re.sub(MASKED, lambda m: "#" * len(m.group(0)), joined(text))
    raw = joined("\n".join(v for v in record.splitlines() if not v.strip().startswith("|")))
    prose, left = mask(raw), np.ones(len(raw), bool)
    for name, template, values, holds, why in statements:
        template = mask(template)
        m = re.search(re.escape(template).replace(r"\{\}", f"({NUM})"), prose)
        if not m:
            at = prose.find(template.split("{}")[0][:60])
            rep.item(f"Record, {name}", False, "the sentence is not in the Record as I state it"
                     + (f"; it reads '{raw[at:at + len(template) + 20]}'" if at >= 0 else ""))
            continue
        left[m.start():m.end()] = False
        bad = [f"{t} against {v:.6g}" for t, v in zip(m.groups(), values) if not fits_number(t, v)]
        if not holds:
            bad.append("the statement does not hold for my values")
        rep.item(f"Record, {name}", not bad, f"{len(values)} numbers" + (f" ({', '.join(m.groups())})" if values else "")
                 + "".join(f"; {v}" for v in bad) + (f"; {why}" if why else ""))
    closing = raw.find("R3 and R4")
    if closing >= 0:                                                 # the last line, once the check has run
        exact = raw[closing:].strip() == CLOSING
        rep.item("Record, R3 and R4: the line says PASS on every item, which every item above supports", exact and not rep.failed,
                 f"{rep.passed} PASS, {len(rep.failed)} FAIL before this one" + ("" if exact else "; its wording is another"))
        left[closing:] = left[closing:] & (not exact)
    rest = [m for m in re.finditer(NUM, prose) if left[m.start():m.end()].any()]
    words = re.sub(r"[\s\-]+", " ", "".join(c if k else " " for c, k in zip(raw, left))).strip()
    rep.item("Record: no sentence and no number is left over", not rest and not re.search(r"\w", words),
             f"{len(rest)} numbers, {len(re.findall(chr(92) + 'w+', words))} words left" + (f": '{words[:200]}'" if words else ""))


# ---------------------------------------------------------------- everything on one run
def compare(rep, run, log_path, protocol_path, h, theirs):
    log, records = log_path.read_text(), load_records(run)
    section_run(rep, run, log, records)
    section_tools(rep, h["arrays"])
    r0 = section_e31_1(rep, records[:len(DEVICES)], theirs, log)
    law_ok = section_factor(rep, np.stack([r["factor_error"] for r in records]), h)
    section_sample(rep, dict(enumerate(records)), h)
    rows = my_table(records)
    section_table(rep, rows, read_csv(run / "reads.csv"))
    gates = section_gates(rep, rows, run, log, r0)
    second, second_log = load_second(run), log_path.with_name(log_path.stem + "_fits.log").read_text()
    causes = section_e25(rep, records, second, h)
    section_protocol(rep)
    second_rows, second_gates, reads = section_second(rep, run, second_log, records, second, h)
    causes.update(reads)
    gates = {k: v and second_gates.get(k, True) for k, v in gates.items()}
    section_record(rep, protocol_path.read_text(),
                   record_statements(run, (log, second_log), rows, second_rows, records, second, gates, law_ok, causes),
                   known_tables(rows, second_rows))


# ---------------------------------------------------------------- errors planted in copies
def edit(path, old, new):
    text = path.read_text()
    assert old in text, f"nothing to change for {old!r}"
    path.write_text(text.replace(old, new, 1))


def edit_cell(run, where, column, change, name="reads.csv", keys=None):
    rows = read_csv(run / name)
    row = next(r for r in rows if tuple(r[k] for k in keys or KEYS) == where)
    row[column] = change(row[column])
    with open(run / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def edit_records(run, key, change, name="instances.npz"):
    path = run / "records" / name
    with np.load(path) as r:
        z = {k: r[k].copy() for k in r.files}
    change(z[key])
    np.savez_compressed(path, **z)


def with_model(h, places=((1, 127), (4, 0)), **change):
    """The sample replaced by one instance of some arrays in a few cases, with my own model changed."""
    reads = ((0, 0, 0), (0, 1, 0), (2, 3, 5))
    cases = [c for c in CASES if (c[:3] in reads and c[4] in (FACTORS[2], FACTORS[4])) or (c[0] is None and c[1:3] == (0, 0))]
    out = {}
    for i, k in places:
        a = Arrays(*ARRAYS[i])
        for name, v in change.items():
            setattr(a, name, v)
        out[i, k] = a.rebuild(k, cases)
    return dict(h, sample=out)


MODEL_ERRORS = [
    ("reference cells that keep their noise at the read", dict(noise_of_the_reference="kept")),
    ("arrays without calibrated lines with the kept noise", dict(noise_without_lines="kept")),
    ("the new noise drawn time by time first, then slice by slice", dict(time_by_time=True)),
    ("lines fitted at the time of the read", dict(fitted_at_the_read=True)),
    ("rule 5 in place of rule 7", dict(half_turn=False)),
    ("other inputs at 1 h and after 30 days", dict(late_inputs=20))]


def with_second_model(h, places=((1, 127), (8, 0)), **change):
    """The same for the sample of the second part."""
    cases, out = [c for c in FIT_CASES if c[:3] in (("no noise", 0, 0), ("no noise", 0, 2), ("one read", 2, 3))], {}
    for i, k in places:
        a = Arrays(*SECOND[i])
        for name, v in change.items():
            setattr(a, name, v)
        out[i, k] = a.rebuild_second(k, cases)
    return dict(h, second_sample=out)


SECOND_ERRORS = [
    ("lines fitted without noise take the noise of one read", dict(noise_of={"one read": "kept", "no noise": "kept"})),
    ("reference cells at a calibration without noise with the noise of one read",
     dict(noise_of_reference={"one read": "kept", "no noise": "kept"})),
    ("lines fitted with the noise of the read itself", dict(noise_of={"one read": "new", "no noise": "quiet"}))]


def selftest(folder, run, log_path, h, theirs):
    """Every planted error is made in a fresh copy of the run, its log or the protocol, or in my own arrays, and
    has to make items fail that pass without it."""
    rep = Report()
    rep.say(f"E31.2 self-test of the independent check, copies of {run.name}")

    def results(change=None, mine=h, other=theirs):
        base = folder / "copy"
        shutil.rmtree(base, ignore_errors=True)
        copy = base / run.name
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns("partial", "independent_check.txt"))
        log, protocol = base / "run.log", base / "protocol.md"
        shutil.copy(log_path, log)
        shutil.copy(log_path.with_name(log_path.stem + "_fits.log"), base / "run_fits.log")
        shutil.copy(ROOT / PROTOCOL, protocol)
        if change:
            change(copy, log, protocol)
        q = Report(quiet=True)
        compare(q, copy, log, protocol, mine, other)
        shutil.rmtree(base)
        return q
    clean = results()
    rep.item("the unchanged copy: items that fail also in the run itself, not counted below", True,
             f"{clean.passed} PASS, {len(clean.failed)} FAIL {clean.failed or ''}".strip())
    before = {v for v in clean.lines if v.startswith("FAIL")}

    def caught(change=None, **how):
        return [v[6:] for v in results(change, **how).lines if v.startswith("FAIL") and v not in before]

    def planted(text, change=None, **how):
        new = caught(change, **how)
        rep.item(f"planted: {text}", new, f"{len(new)} items fail: " + " | ".join(v[:100] for v in new[:4])
                 + (" | ..." if len(new) > 4 else "") if new else "not caught")

    where = ("16", "pcmlike", "0", "0", "5", "new", "64 reference cells")
    planted("one unit in the last digit of a share delivered right in reads.csv",
            lambda c, *_: edit_cell(c, where, "rule_7_delivered_right", lambda v: f"{float(v) - 1e-4:.4f}"))
    planted("one unit in the last digit of the end of an interval in reads.csv",
            lambda c, *_: edit_cell(c, where, "rule_7_lo", lambda v: f"{float(v) - 1e-4:.4f}"))

    def silent(o):
        at = np.argwhere(o[:, :, 1, REJECTED] > 0)[-1]
        o[at[0], at[1], 1, REJECTED] -= 1
        o[at[0], at[1], 1, SILENT] += 1
    planted("one rejected product of the records turned into a silent one", lambda c, *_: edit_records(c, "8_hermes2_outcomes", silent))

    def other_factor(e):
        e[13, AT[0, 1, 0, "new", FACTORS[2]]] += 1e-6
    planted("the factor of one instance off by 1e-6 in the records",
            lambda c, *_: edit_records(c, "8_pcmlike_factor_error", other_factor))

    def one_event(e):
        e[SAMPLE[1], AT[None, 3, 5, "", GAINS[0]]] += 1
    planted("one event more in one instance of the sample", lambda c, *_: edit_records(c, "16_hermes1_events", one_event))
    planted("G1 false in config.json", lambda c, *_: edit(c / "config.json", '_four_references": true', '_four_references": false'))
    planted("one unit in the last digit of a share in fits.csv", lambda c, *_: edit_cell(
        c, ("4", "hermes1", "no noise", "1 day", "1 year", "known"), "three_delivered_right", lambda v: f"{float(v) - 1e-4:.4f}",
        "fits.csv", ("rows", "device", "fit", "lines_calibrated", "read", "factor")))

    def one_more(e):
        e[40, FIT_CASES.index(("one read", 2, 3, "known"))] += 1
    planted("one event more in a case that both parts have, in the records of the second",
            lambda c, *_: edit_records(c, "8_pcmlike_events", one_more, "fits.npz"))
    planted("a number in a table of the Record, 0.697 to 0.698", lambda c, log, p: edit(p, "0.999 / 0.697", "0.999 / 0.698"))
    planted("two numbers of sentences, 0.042 to 0.041 and 0.959 to 0.960", lambda c, log, p: (
        edit(p, "lose up to 0.042 there", "lose up to 0.041 there"), edit(p, "`hermes1` 0.959 or more", "`hermes1` 0.960 or more")))
    planted("one array fewer below half, 12 for 13 of `hermes1` after one year",
            lambda c, log, p: edit(p, "2, 4, 7 and 13 of", "2, 4, 7 and 12 of"))
    planted("a bound that is too wide, at most 0.006 to 0.008", lambda c, log, p: edit(p, "lose at most 0.006 at", "lose at most 0.008 at"))
    planted("a word: three references repair none wrongly", lambda c, log, p: edit(p, "and repair 54 wrongly", "and repair none wrongly"))
    planted("a row of the last table left out",
            lambda c, log, p: edit(p, "| 4 | `hermes2` | 1.000 | 1.000 | 1.000 | 1.000 | 0.993 |\n", ""))
    planted("a sentence of no origin added to the Record",
            lambda c, log, p: p.write_text(p.read_text().rstrip() + "\n- Four cells are enough for every device.\n"))
    planted("a count of R0 in the log", lambda c, log, p: edit(log, " wrong products,", "0 wrong products,"))
    broken = [{k: v.copy() for k, v in r.items()} for r in theirs]
    broken[1]["wrong"][31, 1, 0] += 1
    planted("one wrong product more in one instance of E31.1", other=broken)
    new = caught(mine=with_model(h))
    rep.item(f"nothing planted, my arrays at the fewer cases of the next {len(MODEL_ERRORS)} lines: no item fails", not new,
             " | ".join(v[:100] for v in new))
    for text, change in MODEL_ERRORS:
        planted(f"my model: {text}", mine=with_model(h, **change))
    new = caught(mine=with_second_model(h))
    rep.item(f"nothing planted, the second part at the fewer cases of the next {len(SECOND_ERRORS)} lines: no item fails", not new,
             " | ".join(v[:100] for v in new))
    for text, change in SECOND_ERRORS:
        planted(f"my model, second part: {text}", mine=with_second_model(h, **change))
    q = results(lambda c, log, p: p.write_text(p.read_text().rstrip() + "\n- **R3** and **R4**" + CLOSING[9:] + "\n"))
    line = next((v for v in q.lines if "Record, R3 and R4" in v), "no such item")
    rep.item("the closing line on R3 and R4 added to the Record: it passes if and only if every item before it does",
             line.startswith("PASS") == (not before) and not any("left over" in v for v in q.failed), line[:4] + line[line.rfind(":"):])
    rep.total()
    return 0 if not rep.failed else 1


def main():
    ap = argparse.ArgumentParser(description="Independent check of E31.2 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E31.2/<run>")
    ap.add_argument("--selftest", metavar="DIR", help="plant errors in copies under DIR; nothing is written into the run")
    args = ap.parse_args()
    run = Path(args.run).resolve()
    log_path = ROOT / "logs" / "E31.2" / f"E31.2_{run.name}.log"
    h, theirs = heavy(load_records(run)), load_e31_1()
    if args.selftest:
        return selftest(Path(args.selftest), run, log_path, h, theirs)
    rep = Report()
    rep.say(f"E31.2 independent check of {run.name}")
    compare(rep, run, log_path, ROOT / PROTOCOL, h, theirs)
    rep.total()
    (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n", encoding="utf-8")
    return 0 if not rep.failed else 1


if __name__ == "__main__":
    sys.exit(main())
