"""Independent check of E27.2, from its protocol and the outputs of a run.

I build the ten transforms from the roots of the standards, let every reference collapse, and count
again every pair of errors that rule 7 gives up and every failure of an input line. Two errors are
found by taking away one place: for every place z_j the differences s_(r+1) - z_j s_r are the
syndromes of the error without that place, and if two places explain four syndromes one error is
left; no quadratic is solved, as Peterson's formulas do. With the same decision I simulate instances
of E27, every output of it that rule 5 repairs at two places, and systems of E29 again, and recount
every table from the records of E27, E28, E29 and the run. I compare the two sources of the circuit,
map the new circuits again, let RTL and netlists decide vectors of my own, decide every vector that
the run printed, and form the tables of the circuits again from their reports; windows of both
circuits are simulated again with my own delays. The cost of the protection is added up again from
the windows, E26.2 and E29. Then come the gates and every number of the Record. No code of the
experiment and no src/pcm_ntt/half_turn.py is imported; how a report is read, a table compared and a
number of a Record traced comes from the independent check of E26.1. With --selftest I plant one
error at a time in copies in the work folder, and each must be caught.

    python3 -B experiments/E27.2/independent/e27_2_check.py --run results/E27.2/<run> \\
        --work <empty folder> [--all] [--reuse] [--selftest]
"""
import argparse
import difflib
import importlib.util
import itertools
import json
import os
import re
import shutil
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "experiments/E25")]


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# how a report is read, a table compared and a number of a Record traced
C = load_module("experiments/E26.1/independent/e26_1_check.py", "e26_1_check")
number, table = C.number, C.table

PROTOCOL = "experiments/E27.2/E27_2_protocol.md"
OUT, SCRIPTS = "synth/E27.2/out", "synth/E27.2"
RUNS = {"E10_1_RUN": "results/E10.1/20261226_0226", "E26_1_RUN": "results/E26.1/20261226_1439",
        "E26_2_RUN": "results/E26.2/20261227_0625", "E26_RUN": "results/E26/20261225_1425",
        "E27_RUN": "results/E27/20261225_0902", "E28_RUN": "results/E28/20261226_0046",
        "E29_RUN": "results/E29/20261225_2249", "E31_RUN": "results/E31/20261227_0327"}
E26, E26_1, E26_2 = RUNS["E26_RUN"], RUNS["E26_1_RUN"], RUNS["E26_2_RUN"]
E27, E28, E29 = (f"{RUNS['E27_RUN']}/records/outcomes.npz",
                 f"{RUNS['E28_RUN']}/records/transforms.npz",
                 f"{RUNS['E29_RUN']}/records/instances.npz")

Q, OMEGA, PSI = 7681, 5685, 4055              # the root of E1; psi^2 = omega (E0.1)
ML_KEM, ZETA_KEM = 3329, 17                   # FIPS 203
ML_DSA, ZETA_DSA = 8380417, 1753              # FIPS 204
CLOCK_NS, VDD = 10, 1.8
RIGHT, REPAIRED, REJECTED, SILENT, WRONG, ALARM = range(6)
CLEAN, CORRECTED, REFUSED = 0, 1, 2
TAUS, BATCH = [25, 40, 63, 100, 160, 250], 4096
DEVICES = ["hermes1", "hermes2", "pcmlike"]
CALIBRATIONS = ["two-point, population", "two-point, per line"]
TIMES = ["0", "1 h", "1 day", "30 days", "1 year"]
STAGED_BATCH, INSTANCES, SYSTEMS = 1024, 256, 64

LINES = ["dead in one slice", "dead in several slices, not in all that hold its weights",
         "dead in all slices that hold its weights", "open behind an output, in every slice",
         "open behind an output, in one slice"]
LINE_COLUMNS = ["failures", "missed_by_0", "missed_by_1", "missed_by_2", "missed_by_3",
                "three_silent", "three_wrong_repair", "four_silent", "rule_5_wrong_repair",
                "rule_5_wrong_repair_values", "rule_7_wrong_repair", "rule_7_wrong_repair_values",
                "half_turn", "s1_and_s3_zero"]


# ---- arithmetic modulo q, the ten transforms ------------------------------------------------

def power(x, e, q):
    x = np.asarray(x, dtype=np.int64) % q
    out = np.ones_like(x)
    while e:
        if e & 1:
            out = out * x % q
        x = x * x % q
        e >>= 1
    return out


def inverse(x, q):
    return power(x, q - 2, q)


def reversed_bits(k, bits):
    return int(format(k, f"0{bits}b")[::-1], 2)


class Transform:
    """A matrix with its four references: weights[r] on the outputs and side[r] on the inputs. An
    error e of the outputs has the syndromes s_r = sum_i c_i z_i^r e_i. Forward y_i = sum_j x_j g_i^j
    with z_i = 1 / g_i and c_i = 1; inverse x_j = n^-1 sum_i g_i^-j y_i with z_j = w^j, c_j = h^j."""

    def __init__(self, name, q, points, w, h=1, cell_bits=2, backward=False):
        self.name, self.q, self.n, self.cell_bits = name, q, len(points), cell_bits
        n, g = self.n, np.array(points, dtype=np.int64)
        base = inverse(g, q) if backward else g
        rows = np.ones((n, n), dtype=np.int64)                          # base_i^j
        for j in range(1, n):
            rows[:, j] = rows[:, j - 1] * base % q
        self.side = np.zeros((4, n), dtype=np.int64)
        if backward:
            self.matrix = rows.T * pow(n, -1, q) % q
            self.z = np.array([pow(w, j, q) for j in range(n)], dtype=np.int64)
            self.c = np.array([pow(h, j, q) for j in range(n)], dtype=np.int64)
            for r in range(4):                                  # the input y_i with g_i = h w^r
                self.side[r, np.flatnonzero(g == h * pow(w, r, q) % q)[0]] = 1
        else:
            self.matrix, self.z, self.c = rows, inverse(g, q), np.ones(n, dtype=np.int64)
            self.side[range(4), range(4)] = n % q
        self.constant = bool((self.c == 1).all())
        self.weights = np.array([self.c * power(self.z, r, q) % q for r in range(4)])
        width = q.bit_length()
        self.count = -(-width // cell_bits)                             # slices
        digits = (1 << cell_bits) - 1
        self.slices = [(self.matrix >> cell_bits * t & digits) << cell_bits * t
                       for t in range(self.count)]
        span = cell_bits * (self.count - 1) + width - 1                 # 2 s + d of the last event
        self.alphabet = np.array(sorted({s * pow(2, e, q) % q for e in range(span + 1)
                                         for s in (1, -1)}), dtype=np.int64)
        self.in_a = np.zeros(q, dtype=bool)
        self.in_a[self.alphabet] = True
        self.order = np.argsort(self.z)

    def place(self, z):
        """The output with the locator z, or -1."""
        ranked = self.z[self.order]
        k = np.minimum(np.searchsorted(ranked, z), self.n - 1)
        return np.where(ranked[k] == z, self.order[k], -1)

    def syndromes(self, e):
        return (self.weights @ e % self.q).T


def all_transforms():
    cyclic = [pow(OMEGA, k, Q) for k in range(256)]
    kem = [[pow(ZETA_KEM, 2 * k + 1, ML_KEM) for k in order] for order in
           ([reversed_bits(k, 7) for k in range(128)], range(128))]
    dsa = [[pow(ZETA_DSA, 2 * k + 1, ML_DSA) for k in order] for order in
           ([reversed_bits(k, 8) for k in range(256)], range(256))]
    natural, half = ", outputs in natural order", "ML-KEM, each half"
    kinds = [("cyclic", Q, cyclic, OMEGA, 1),
             ("negacyclic", Q, [PSI * g % Q for g in cyclic], OMEGA, PSI),
             (half, ML_KEM, kem[0], pow(ZETA_KEM, 2, ML_KEM), ZETA_KEM),
             (half + natural, ML_KEM, kem[1], pow(ZETA_KEM, 2, ML_KEM), ZETA_KEM),
             ("ML-DSA", ML_DSA, dsa[0], pow(ZETA_DSA, 2, ML_DSA), ZETA_DSA),
             ("ML-DSA" + natural, ML_DSA, dsa[1], pow(ZETA_DSA, 2, ML_DSA), ZETA_DSA)]
    out = [Transform(name, q, g, w, h) for name, q, g, w, h in kinds]
    out += [Transform(f"{name}, inverse", q, g, w, h, backward=True)
            for name, q, g, w, h in kinds if natural not in name]
    for n in (16, 4):
        w = pow(OMEGA, 256 // n, Q)
        out.append(Transform(f"stage of {n} points, 1-bit cells", Q,
                             [pow(w, k, Q) for k in range(n)], w, cell_bits=1))
    return {t.name: t for t in out}


T = all_transforms()
CYCLIC, STAGE = T["cyclic"], {n: T[f"stage of {n} points, 1-bit cells"] for n in (16, 4)}
SIZED = {256: CYCLIC, 16: STAGE[16]}          # the transforms that the circuits check


# ---- my decision -----------------------------------------------------------------------------

def one_error(s, t):
    """The syndromes that one error gives, with three and with four references: (which, place,
    value). s_1 = s_0 z and s_2 = s_0 z^2 (and s_3 = s_2 z) for the locator z of an output."""
    q = t.q
    f = np.flatnonzero((s[:, 0] != 0) & (s[:, 1] * s[:, 1] % q == s[:, 0] * s[:, 2] % q))
    at = t.place(s[f, 1] * inverse(s[f, 0], q) % q)
    f, at = f[at >= 0], at[at >= 0]
    value = s[f, 0] * inverse(t.c[at], q) % q
    four = s[f, 3] == s[f, 2] * t.z[at] % q
    return (f, at, value), (f[four], at[four], value[four])


def two_errors(s, t, skip, chunk=1 << 15):
    """The syndromes that two errors of any nonzero values give, but for those to skip: rows of
    (which, i, j, value at i, value at j), i < j. Without place j the error has the syndromes
    u_r = s_(r+1) - z_j s_r, r = 0 to 2; one error at i is left if u_1 = u_0 z_i, u_2 = u_1 z_i."""
    q, z, found = t.q, t.z, [np.zeros((0, 5), dtype=np.int64)]
    rest = np.flatnonzero(~skip & s.any(axis=1))
    for a in range(0, len(rest), chunk):
        k = rest[a:a + chunk]
        b = [s[k, r][:, None] for r in range(4)]
        u = [(b[r + 1] + (q - z) * b[r]) % q for r in range(3)]
        m, j = np.nonzero((u[0] != 0) & (u[1] * u[1] % q == u[0] * u[2] % q))
        u0 = u[0][m, j]
        i = t.place(u[1][m, j] * inverse(u0, q) % q)
        keep = (i >= 0) & (i < j)
        m, i, j, u0 = m[keep], i[keep], j[keep], u0[keep]
        first = u0 * inverse(z[i] - z[j], q) % q                        # c_i times the value at i
        second = (s[k[m], 0] - first) % q
        found.append(np.stack([k[m], i, j, first * inverse(t.c[i], q) % q,
                               second * inverse(t.c[j], q) % q], axis=1))
    found = np.concatenate(found)
    if len(np.unique(found[:, 0])) != len(found) or not found[:, 3:].all():
        raise AssertionError("two pairs with the same four syndromes, or a value of 0")
    return found


def half_turn(s):
    """Rule 7: s_1 = s_3 = 0 and another syndrome that is not 0."""
    return (s[:, 1] == 0) & (s[:, 3] == 0) & s.any(axis=1)


def explain(s, t):
    single3, single4 = one_error(s, t)
    skip = np.zeros(len(s), dtype=bool)
    skip[single4[0]] = True
    return single3, single4, two_errors(s, t, skip)


def decide(s, t, rule):
    """Verdict, number of corrections, place and value of each, for rule 5 or rule 7."""
    out = np.zeros((len(s), 6), dtype=np.int64)
    out[:, 0] = np.where(s.any(axis=1), REFUSED, CLEAN)
    _, (f, at, value), pairs = explain(s, t)
    out[f, 0], out[f, 1], out[f, 2], out[f, 3] = CORRECTED, 1, at, value
    pairs = pairs[t.in_a[pairs[:, 3]] & t.in_a[pairs[:, 4]]]
    out[pairs[:, 0]] = np.stack([np.full(len(pairs), CORRECTED), np.full(len(pairs), 2),
                                 pairs[:, 1], pairs[:, 3], pairs[:, 2], pairs[:, 4]], axis=1)
    if rule == 7:
        out[half_turn(s)] = [REFUSED, 0, 0, 0, 0, 0]
    return out


def left_over(e, d, q):
    """The errors e (outputs by cases) after the corrections of the decisions d."""
    e, at = e.copy(), np.arange(e.shape[1])
    for k in (0, 1):
        m = at[d[:, 1] > k]
        e[d[m, 2 + 2 * k], m] = (e[d[m, 2 + 2 * k], m] - d[m, 3 + 2 * k]) % q
    return e


def outcomes(e, t):
    """What rule 5 and rule 7 make of the errors e: right, repaired, rejected, silent, wrong repair,
    false alarm; the number of wrong coefficients; and where rule 5 corrects two."""
    wrong = np.count_nonzero(e, axis=0)
    out = np.zeros((2, e.shape[1]), dtype=np.int64)
    pair = np.zeros(e.shape[1], dtype=bool)
    bad = np.flatnonzero(wrong)                 # an error of 0 has syndromes 0: right and clean
    s = t.syndromes(e[:, bad])
    d = decide(s, t, 5)
    for k, given_up in enumerate((np.zeros(len(bad), dtype=bool), half_turn(s))):
        d_k = np.where(given_up[:, None], [REFUSED, 0, 0, 0, 0, 0], d)
        healed = ~left_over(e[:, bad], d_k, t.q).any(axis=0)
        out[k, bad] = np.select([d_k[:, 0] == CLEAN, d_k[:, 0] == REFUSED, healed],
                                [SILENT, REJECTED, REPAIRED], WRONG)
    pair[bad] = d[:, 1] == 2
    return out[0], out[1], wrong, pair


# ---- pairs of errors and failures of an input line -------------------------------------------

def pairs_given_up(t):
    """Every pair of outputs with every ordered pair of values of A: how many, those with s_1 =
    s_3 = 0, those of them with equal values, and those at opposite locators."""
    q, count = t.q, np.zeros(4, dtype=np.int64)
    one, three = (np.outer(t.weights[r], t.alphabet) % q for r in (1, 3))
    for i in range(t.n - 1):
        s1 = one[i][:, None, None] + one[None, i + 1:]                  # value at i, place j, value at j
        a, j, b = np.nonzero((s1 == 0) | (s1 == q))
        hit = (three[i][a] + three[i + 1 + j, b]) % q == 0
        count += [s1.size, hit.sum(), (a == b)[hit].sum(),
                  ((t.z[i] + t.z[i + 1 + j[hit]]) % q == 0).sum()]
    return count.tolist()


# An even input line that is dead in some slices is never repaired by rule 7 where the column
# factors are constant. Let i' be the output with the point -g_i (it exists, since w^(n/2) = -1).
# For an even j its weight (-g_i)^j is g_i^j, the same number, so every slice of it is the same and a
# failure that all outputs share, dead in any set of slices, gives e_i' = e_i for every input x_j.
# With z_i' = -z_i and constant factors the terms of i and i' cancel in s_r for every odd r: s_1 =
# s_3 = 0. Rule 7 then rejects the output, or calls it clean if s_0 = s_2 = 0 too; it corrects
# nothing. A factor h^i breaks this, h^(i + n/2) being no h^i. I also count it: `even` below.

class Failures:
    """The failures of one kind: their syndromes for the input 1, their line, the errors of some of
    them, their place: the set of slices, as bits, or the first output that gets 0."""

    def __init__(self, s, line, errors, place):
        self.s, self.line, self.errors, self.place = s, line, errors, place

    def named(self, which):
        return np.stack([self.place[which], self.line[which]], axis=1)


def failures_of(t):
    """Every failure of an input line that has a weight behind it, by kind. A set of slices is any
    set of the array's slices; it counts for a line if one of its slices holds a weight of it."""
    q, n, stack = t.q, t.n, np.array(t.slices)
    sums = np.zeros((1 << t.count, 4, n), dtype=np.int64)               # the sum over a set of slices
    held = np.zeros(n, dtype=np.int64)
    for k in range(t.count):
        sums[1 << k:2 << k] = (sums[:1 << k] + t.weights @ stack[k] % q) % q
        held |= stack[k].any(axis=0).astype(np.int64) << k
    chosen, line = (v.ravel() for v in np.meshgrid(np.arange(1 << t.count), np.arange(n),
                                                   indexing="ij"))
    some = (chosen & held[line]) != 0
    chosen, line = chosen[some], line[some]
    whole = (chosen & held[line]) == held[line]
    single = (chosen & (chosen - 1)) == 0
    out = {}
    for name, m in zip(LINES, (single & ~whole, ~single & ~whole, whole)):
        def dead(f, c=chosen[m], j=line[m]):
            return sum((c[f] >> k & 1) * stack[k][:, j[f]] for k in range(t.count)) % q
        out[name] = Failures(sums[chosen[m], :, line[m]], line[m], dead, chosen[m])

    def behind(matrix):
        """The syndromes of the outputs p to n - 1 of every column alone."""
        parts = t.weights[:, :, None] * matrix[None] % q
        return np.cumsum(parts[:, ::-1], axis=1)[:, ::-1] % q
    p, j = (v.ravel() for v in np.meshgrid(np.arange(1, n), np.arange(n), indexing="ij"))
    at = np.arange(n)[:, None]
    out[LINES[3]] = Failures(behind(t.matrix)[:, p, j].T, j,
                             lambda f: np.where(at >= p[f], t.matrix[:, j[f]], 0), p)
    s, places = [], []
    for k in range(t.count):
        left = np.cumsum((stack[k] != 0)[::-1], axis=0)[::-1]           # weights from output p on
        g = np.flatnonzero(left[p, j])
        s.append(behind(stack[k])[:, p[g], j[g]].T)
        places.append(np.stack([np.full(len(g), k), p[g], j[g]], axis=1))
    places = np.concatenate(places)

    def open_in_one(f):
        k, first, column = places[f].T
        return np.where(at >= first, stack[k, :, column].T, 0)
    out[LINES[4]] = Failures(np.concatenate(s), places[:, 2], open_in_one, places[:, 1])
    return out


def count_failures(failures, t):
    """The columns of input_lines.csv for one kind of failure, and what the table does not hold: the
    failures that rule 5 and rule 7 repair rightly for some input, the failed even lines and those of
    them with s_1 = s_3 = 0, the wrong repairs of rule 7 at a line open right behind its first output,
    and the lines that all four references miss. Also the failures with two errors that rule 5
    repairs wrongly."""
    s, q = failures.s, t.q
    zero = s == 0
    single3, single4, pairs = explain(s, t)

    def wrongly(which, *corrections):
        """Whether an error is left after these corrections of the error for the input 1."""
        e = failures.errors(which) if len(which) else np.zeros((t.n, 0), dtype=np.int64)
        for at, value in corrections:
            e[at, np.arange(len(which))] = (e[at, np.arange(len(which))] - value) % q
        return e.any(axis=0)
    three = wrongly(single3[0], single3[1:])
    four = wrongly(single4[0], single4[1:])
    # the values of a failure grow with its input: the inputs x with x a and x b in A
    ratio = pairs[:, 4] * inverse(pairs[:, 3], q) % q
    inputs = sum((t.in_a[v * ratio % q].astype(np.int64) for v in t.alphabet),
                 np.zeros(len(pairs), dtype=np.int64))
    pairs, inputs = pairs[inputs > 0], inputs[inputs > 0]
    two = wrongly(pairs[:, 0], (pairs[:, 1], pairs[:, 3]), (pairs[:, 2], pairs[:, 4]))
    given_up = half_turn(s)
    counts = [len(s), *zero.sum(axis=0), zero[:, :3].all(axis=1).sum(), three.sum(),
              zero.all(axis=1).sum()]
    right, wrong = [], np.zeros(len(s), dtype=bool)
    for lost in (np.zeros(len(s), dtype=bool), given_up):
        a, b = four & ~lost[single4[0]], two & ~lost[pairs[:, 0]]
        counts += [a.sum() + b.sum(), a.sum() * (q - 1) + inputs[b].sum()]
        wrong[:] = False
        wrong[single4[0][a]] = wrong[pairs[b, 0]] = True
        right.append(int((~four & ~lost[single4[0]]).sum() + (~two & ~lost[pairs[:, 0]]).sum()))
    opposite = (t.z[pairs[:, 1]] + t.z[pairs[:, 2]]) % q == 0
    counts += [(two & opposite & (pairs[:, 3] == pairs[:, 4])).sum(),
               (zero[:, 1] & zero[:, 3]).sum()]
    even = failures.line % 2 == 0
    return ([int(v) for v in counts],
            {"right": right, "even": [int(even.sum()), int((even & zero[:, 1] & zero[:, 3]).sum())],
             "first": int((wrong & (failures.place == 1)).sum()),
             "missed": len(np.unique(failures.line[zero.all(axis=1)])),
             "silent": failures.named(zero.all(axis=1)), "single": failures.named(single4[0][four]),
             "pair": np.concatenate([failures.named(pairs[two, 0]), pairs[two, 1:3],
                                     (pairs[two, 3] == pairs[two, 4])[:, None]], axis=1),
             "rightly": right_repairs(failures, t, single4[0][~four], pairs[~two], inputs[~two])},
            pairs[two])


def right_repairs(failures, t, single, pairs, inputs):
    """At 4 points: the failures with one or two wrong outputs; those that rule 5 repairs rightly at one
    output, at two, the most inputs for which it repairs one of these; those that rule 7 repairs at one
    and at two; and the pairs of equal values two outputs apart, which it rejects."""
    if t.n != 4:
        return [0] * 7
    wrong = np.count_nonzero(failures.errors(np.arange(len(failures.s))), axis=0)
    kept_ = ~half_turn(failures.s)
    equal = (pairs[:, 3] == pairs[:, 4]) & (pairs[:, 2] - pairs[:, 1] == 2)
    return [int((wrong <= 2).sum()), len(single), len(pairs), int(inputs.max(initial=0)),
            int(kept_[single].sum()), int(kept_[pairs[:, 0]].sum()), int(equal.sum())]


# ---- the transforms of E27 and the systems of E29, again ---------------------------------------

def array_errors(deviations, slices_of, x, step):
    """The errors of the products of an array: every column sum of cell deviations, for every input
    digit and slice, rounded to whole levels as the converter does, times its weight 2^(..)."""
    e = np.zeros((deviations[0].shape[0], x.shape[1]))
    for d in range(Q.bit_length()):
        digit = (x >> d & 1).astype(np.float64)
        for k in range(slices_of):
            e += np.rint(deviations[k] @ digit) * float(1 << (step * k + d))
    return e.astype(np.int64) % Q


def transforms_of_e27(k, places):
    """The outcomes of instance k of E27 at some of its times: rule 5, rule 7, weight, pair."""
    from pcm_ntt.traces import TraceModel
    model = TraceModel(CYCLIC.matrix, Q)
    nu, out = model.instance(21100 + k), {}
    for j in places:
        x = np.random.default_rng([211, k, j]).integers(0, Q, (256, BATCH))
        e = array_errors(model.residuals(nu, float(TAUS[j])), CYCLIC.count, x, 2)
        out[j] = np.stack([v.astype(np.int64) for v in outcomes(e, CYCLIC)])
    return out


def pairs_of_e27(run):
    """Every output of E27 that rule 5 repairs at two places, by the records of E27, simulated again:
    instance, place in the records of the instance, outcome of rule 5 and of rule 7, wrong
    coefficients, two corrected."""
    from pcm_ntt.traces import TraceModel
    model, e27, out = TraceModel(CYCLIC.matrix, Q), records(run, E27), []
    chosen = ((e27["weight"] == 2) & (e27["outcome_5"] == REPAIRED)).reshape(INSTANCES, len(TAUS), BATCH)
    for k in range(INSTANCES):
        nu = model.instance(21100 + k)
        for j, tau in enumerate(TAUS):
            at = np.flatnonzero(chosen[k, j])
            if len(at):
                x = np.random.default_rng([211, k, j]).integers(0, Q, (256, BATCH))[:, at]
                e = array_errors(model.residuals(nu, float(tau)), CYCLIC.count, x, 2)
                out.append(np.stack([np.full(len(at), k), j * BATCH + at, *outcomes(e, CYCLIC)]))
    return np.concatenate(out, axis=1)


class Stages:
    """A transform of 256 points in stages of r points, decimation in time: the inputs in reversed
    order of their digits, and for every stage the places and twiddle factors of each sub-transform."""

    def __init__(self, r):
        self.r, self.number = r, {16: 2, 4: 4}[r]
        digits = [np.arange(256) // r ** p % r for p in range(self.number)]
        self.order = sum(d * r ** (self.number - 1 - p) for p, d in enumerate(digits))
        self.places, self.twiddles = [], []
        for s in range(self.number):
            m = r ** s
            starts = [(a + b, b) for a in range(0, 256, m * r) for b in range(m)]
            self.places.append(np.array([[a + m * k for k in range(r)] for a, _ in starts]))
            self.twiddles.append(np.array([[pow(OMEGA, 256 // (m * r) * k * b % 256, Q)
                                            for k in range(r)] for _, b in starts]))


def arrays_of_e29(d, c, r, k, stages, calibrations):
    """The deviations of the cells of the arrays of a system, one array for each stage."""
    import E25_measured_devices as e25
    from pcm_ntt.traces import TraceModel
    model = TraceModel(STAGE[r].matrix, Q, 1, 1)
    return [e25.deviations(model, DEVICES[d], 1, calibrations[d],
                           np.random.default_rng((2900, d, c, r, k, s)), CALIBRATIONS[c],
                           np.random.default_rng((2900, d, c, r, k, s, 7)))
            for s in range(stages.number)]


def equal_pairs_of_a_system(d, c, r, k, j, stages, calibrations):
    """The pairs that rule 7 gives up in a system of E29 at one time: the stage and the two outputs of
    each, and whether both lines decided wrongly at the same digits, in the same slices, by the same
    levels."""
    t, out = STAGE[r], []
    arrays = arrays_of_e29(d, c, r, k, stages, calibrations)
    v = np.random.default_rng((291, 2900, d, c, r, k, j)).integers(0, Q, (256, STAGED_BATCH))[stages.order]
    for s in range(stages.number):
        u = v[stages.places[s]] * stages.twiddles[s][:, :, None] % Q
        x = u.transpose(1, 0, 2).reshape(r, -1)
        e = array_errors(arrays[s][j], t.count, x, 1)
        five, seven, _, _ = outcomes(e, t)
        lost = np.flatnonzero(five != seven)
        levels = np.array([np.rint(arrays[s][j][k_] @ (x[:, lost] >> b & 1).astype(np.float64))
                           for b in range(Q.bit_length()) for k_ in range(t.count)])
        for n, q in enumerate(lost):
            a, b = np.flatnonzero(e[:, q])
            out.append([s, a, b, int((levels[:, a, n] == levels[:, b, n]).all() and levels[:, a, n].any())])
        v = np.empty_like(v)
        v[stages.places[s]] = np.einsum("ab,kbt->kat", t.matrix, u) % Q
    return np.array(out, dtype=np.int64)


def system_of_e29(d, c, r, k, stages, calibrations):
    """One system of E29 under four references at its five times: the outcomes of rule 5 and rule 7
    over all sub-transforms, pairs taken and given up, transforms with a recomputation under each,
    wrong transforms. A sub-transform that is rejected is computed again from its inputs."""
    t, arrays = STAGE[r], arrays_of_e29(d, c, r, k, stages, calibrations)
    out = []
    for j in range(len(TIMES)):
        x = np.random.default_rng((291, 2900, d, c, r, k, j)).integers(0, Q, (256, STAGED_BATCH))
        v, five, seven = x[stages.order], np.zeros(6, dtype=np.int64), np.zeros(6, dtype=np.int64)
        taken = lost = 0
        again = np.zeros((2, STAGED_BATCH), dtype=bool)
        for s in range(stages.number):
            u = v[stages.places[s]] * stages.twiddles[s][:, :, None] % Q      # (sub, r, transform)
            y = np.einsum("ab,kbt->kat", t.matrix, u) % Q
            e = array_errors(arrays[s][j], t.count, u.transpose(1, 0, 2).reshape(r, -1), 1)
            a, b, _, pair = outcomes(e, t)
            five, seven = five + np.bincount(a, minlength=6), seven + np.bincount(b, minlength=6)
            taken, lost = taken + int(pair.sum()), lost + int((pair & (b == REJECTED)).sum())
            for n, o in enumerate((a, b)):
                again[n] |= (o.reshape(len(u), -1) == REJECTED).any(axis=0)
            left = np.where((a == SILENT) | (a == WRONG), 1, 0)
            v = np.empty_like(v)
            v[stages.places[s]] = y
            if left.any():
                raise AssertionError("rule 5 delivers a wrong sub-transform; the next stage differs")
        wrong = int((v != CYCLIC.matrix @ x % Q).any(axis=0).sum())
        out.append([*five, *seven, taken, lost, *again.sum(axis=1), wrong])
    return np.array(out, dtype=np.int64)


# ---- the circuits, their windows and simulations -----------------------------------------------

OLD_SOURCE, NEW_SOURCE = "rtl/E26/checker_stream4.v", "rtl/E27.2/checker_stream4.v"
BENCH, DECIDE_BENCH = "tb/E26.1/tb_stream4_edge.v", "tb/E26/tb_decide4.v"
AROUND = ["rtl/E26/clock_gate.v", "rtl/E26/horner_step.v"]
BARRETT, SMALL = "rtl/E5.1/modmul_barrett.v", "rtl/E26.2/points16.v"
RTL, ZERO, CELL = "rtl", "zero delay", "cell delays"
DELAY = {RTL: 1.0, ZERO: 1.0, CELL: 0.35}
PERIOD, STAGE_PERIOD, LONG_PERIOD, AGAIN = 1114, 275, 300, 69
PER_SET = {RTL: 48, ZERO: 8, CELL: 8}
LINE_VECTORS = 2000


class Circuit:
    def __init__(self, name, netlist, points, rule):
        self.name, self.netlist, self.points, self.rule = name, netlist, points, rule
        self.slug = re.sub(r"[ -]", "_", name.replace(", ", "_"))
        self.short = f"{points}_rule_{rule}"
        source = NEW_SOURCE if rule == 7 else OLD_SOURCE
        self.sources = ([SMALL] if points == 16 else []) + AROUND + [source, BARRETT]
        self.transform = SIZED[points]
        self.width = points.bit_length() - 1


def new_circuit(points):
    name = f"checker4 without half-turn pairs, {points} points"
    return Circuit(name, f"{OUT}/checker4_without_half_turn_pairs_{points}_points.v", points, 7)


OLD = {256: Circuit("checker4, 256 points", "synth/E26/out/checker4_gated.v", 256, 5),
       16: Circuit("checker4, 16 points", "synth/E26.2/out/checker4_16_points.v", 16, 5)}
NEW = {n: new_circuit(n) for n in (256, 16)}
CIRCUITS = {c.name: c for n in (256, 16) for c in (OLD[n], NEW[n])}

# the windows in the order of energy.csv: name, input files, cycles between two begins
HALF = "equal values half a turn apart"
WINDOWS = {
    256: [("no error, slow", "power_4_0", PERIOD), ("no error, fast", "power_4_0", 257),
          ("one wrong coefficient, slow", "power_4_1", PERIOD),
          ("one wrong coefficient, fast", "power_4_1", 257),
          ("a pair that cancels in s0, slow", "power_4_2", PERIOD),
          ("two wrong coefficients, values in A, slow", "power_4_5", PERIOD),
          ("two wrong coefficients, values in A, fast", "power_4_5", 257),
          ("two wrong coefficients of any value, slow", "power_4_6", PERIOD),
          ("three wrong coefficients, values in A, slow", "power_4_4", PERIOD),
          (f"{HALF}, slow", "window_half_turn_256", PERIOD)],
    16: [("no error", "window_4_0", STAGE_PERIOD), ("one wrong coefficient", "window_4_1", STAGE_PERIOD),
         ("a pair that cancels in s0", "window_4_2", LONG_PERIOD),
         ("two wrong coefficients, values in A", "window_4_3", LONG_PERIOD),
         ("three wrong coefficients, values in A", "window_4_4", STAGE_PERIOD),
         ("eight wrong coefficients, values in A", "window_4_5", STAGE_PERIOD),
         (HALF, "window_half_turn_16", LONG_PERIOD)]}
# the sets of vectors of decisions.csv: E26's, or E26.2's, and those of the protocol
NEW_SETS = [("equal values half a turn apart, every place and value of A", None),
            ("equal values half a turn apart, not in A", 512),
            ("two different values of A half a turn apart", 512),
            ("s1 = s3 = 0, s0 or s2 not", 512), ("a failed input line that rule 5 repairs", None)]
SETS_16 = [("no error", 16), ("one wrong coefficient, every coordinate and value of A", 800),
           ("a pair that cancels in s0", 512), ("two wrong coefficients, values in A", 512),
           ("three wrong coefficients, values in A", 512),
           ("eight wrong coefficients, values in A", 512),
           ("two wrong coefficients of any value", 512),
           ("wrong in every coefficient, any value", 512),
           ("syndromes of one error at no place", 512), ("wrong outputs of the devices of E29", 512)]

# The decision of a whole netlist on any four syndromes: the counter of the coefficients is held at
# N - 1, so the first coefficient, 0, ends the transform. After the begin s_r = -N x_r and after
# this one step s_r = -N x_r w^-r; the vectors hold the x_r that give the syndromes I want.
SYNDROME_BENCH = r"""`timescale 1ns / 1ps
module tb_syndromes4;
    localparam W = `Q_WIDTH, N = `N_POINTS, NW = `N_WIDTH;
    reg clk = 0, rst_n = 0, begin_t = 0, y_valid = 0;
    reg  [W-1:0]  x0 = 0, x1 = 0, x2 = 0, x3 = 0, y = 0;
    wire [NW-1:0] location, location2;
    wire [W-1:0]  repair_value, repair_value2;
    wire ready, valid, clean, corrected, reject, two;
    checker4_top DUT (.clk(clk), .rst_n(rst_n), .begin_t(begin_t), .x0(x0), .x1(x1), .x2(x2),
        .x3(x3), .y_valid(y_valid), .y(y), .ready(ready), .valid(valid), .clean(clean),
        .corrected(corrected), .two(two), .reject(reject), .location(location),
        .repair_value(repair_value), .location2(location2), .repair_value2(repair_value2));
    always #5 clk = ~clk;
    reg [4*W-1:0] vec [0:`CASES-1];
    reg [1023:0] name;
    integer c, cyc = 0, t0;
    always @(posedge clk) cyc <= cyc + 1;
    always @(posedge clk) if (cyc > 700 * `CASES) begin $display("X no verdict"); $finish(0); end
    initial force DUT.\u_stream.count = N - 1;
    initial begin
        if (!$value$plusargs("VEC=%s", name)) $finish(0);
        $readmemh(name, vec, 0, `CASES - 1);
        repeat (4) @(posedge clk);
        @(negedge clk); rst_n = 1;
        for (c = 0; c < `CASES; c = c + 1) begin
            @(negedge clk); while (!ready) @(negedge clk);
            {x0, x1, x2, x3} = vec[c]; begin_t = 1;
            @(negedge clk); begin_t = 0; y_valid = 1; t0 = cyc;
            @(negedge clk); y_valid = 0;
            while (!valid) @(negedge clk);
            if (clean + corrected + reject != 1) $display("X more than one verdict");
            $display("V %0d %0d %0d %0d %0d %0d %0d", clean ? 0 : (corrected ? 1 : 2),
                     corrected ? (two ? 2 : 1) : 0, corrected ? location : 0,
                     corrected ? repair_value : 0, corrected && two ? location2 : 0,
                     corrected && two ? repair_value2 : 0, cyc - t0);
        end
        $finish(0);
    end
endmodule
"""


def write_words(path, words, digits):
    path.write_text("\n".join(f"{int(v):0{digits}x}" for v in words) + "\n")


def packed(s):
    """Four residues as one word of 52 bits, s_0 the highest."""
    return [(int(a) << 39) | (int(b) << 26) | (int(c) << 13) | int(d) for a, b, c, d in s]


def unpacked(words):
    return np.stack([words >> shift & 8191 for shift in (39, 26, 13, 0)], axis=1)


def yosys_script(circuit, stat, netlist):
    return [f"read_liberty -lib {C.TYPICAL}",
            f"read_verilog -sv {' '.join(C.SIZE)} -DGATE_CELL {' '.join(circuit.sources)}",
            "hierarchy -check -top checker4_top", "synth -top checker4_top -flatten",
            f"dfflibmap -liberty {C.MAPPING}",
            f"abc -D {CLOCK_NS * 1000} -constr {C.CONSTRAINTS} -liberty {C.MAPPING}", "clean",
            f"tee -o {stat} stat -liberty {C.TYPICAL}", f"write_verilog -noattr {netlist}"]


def fresh(folder, inputs, how):
    """Whether what I made in a folder still has the same inputs; if not, the folder is emptied."""
    hashes = {re.sub(r"^results/E27\.2/[^/]+/", "run/", os.path.relpath(p, ROOT)): C.sha256_of(Path(p))
              for p in inputs}
    hashes["how"] = how
    done = folder / "done.json"
    if done.is_file() and json.loads(done.read_text()) == hashes:
        return True, done, hashes
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    return False, done, hashes


def my_mapping(circuit, work):
    folder = work / "map" / circuit.short
    script = yosys_script(circuit, folder / "stat.txt", folder / "netlist.v")
    same, done, hashes = fresh(folder, [ROOT / p for p in [*circuit.sources, C.TYPICAL, C.MAPPING,
                                                           C.CONSTRAINTS]], "map")
    if not same:
        (folder / "map.ys").write_text("\n".join(script) + "\n")
        C.sh(["yosys", "-q", "-s", str(folder / "map.ys")])
        done.write_text(json.dumps(hashes) + "\n")


def my_timing(circuit, work):
    """Slack at both corners with every port at the clock edge, and the delays of the cells for
    Icarus: a clock gate passes the clock at once, a triple min::max is read as min:min:max."""
    folder = work / "sta" / circuit.short
    same, done, hashes = fresh(folder, [ROOT / p for p in (circuit.netlist, C.TYPICAL,
                                                           C.SLOW_CORNER)], "sta")
    if same:
        return
    body = ["report_worst_slack -max -digits 4", "report_worst_slack -min -digits 4",
            "report_check_types -max_slew -max_capacitance -violators", "report_net -digits 5 clk"]
    for corner, library in (("typical", C.TYPICAL), ("slow", C.SLOW_CORNER)):
        lines = (C.sta_head(library, circuit.netlist, "checker4_top", CLOCK_NS)
                 + C.ports_at_the_edge() + body)
        if corner == "typical":
            lines.append(f"write_sdf -digits 4 -no_timestamp -no_version {folder}/cells.sdf")
        (folder / f"{corner}.tcl").write_text("\n".join(lines) + "\n")
        C.sh(["sta", "-no_splash", "-exit", str(folder / f"{corner}.tcl")], folder / f"{corner}.txt")
    cells = re.split(r"(?=\n \(CELL\n)", (folder / "cells.sdf").read_text())
    cells = [re.sub(r"\(IOPATH CLK GCLK \([^)]*\) \([^)]*\)\)",
                    "(IOPATH CLK GCLK (0.0000::0.0000) (0.0000::0.0000))", cell)
             if f'(CELLTYPE "{C.GATE}")' in cell else cell for cell in cells]
    (folder / "icarus.sdf").write_text(re.sub(r"\((-?[\d.]+)::(-?[\d.]+)\)", r"(\1:\1:\2)",
                                              "".join(cells)))
    done.write_text(json.dumps(hashes) + "\n")


def simulate(name, circuit, simulation, bench, arguments, cases, work, window=False, sources=None):
    """One simulation of the RTL or the netlist of a circuit: its lines, and the power of a window.
    Without a window the clock runs as in the testbench; the netlist comes from the repository."""
    folder = work / "sim" / name
    vectors = [Path(a.split("=", 1)[1]) for a in arguments if a.endswith(".hex")]
    parts = sources or ([ROOT / s for s in circuit.sources] if simulation == RTL else
                        [ROOT / circuit.netlist, ROOT / C.CELL_MODELS])
    sdf = work / "sta" / circuit.short / "icarus.sdf"
    inputs = [bench, *parts, *vectors] + ([sdf] if simulation == CELL else [])
    how = " ".join(a.split("/")[-1] for a in arguments) + f" {cases} {window}"
    same, done, hashes = fresh(folder, inputs, how)
    if same:
        return
    top = Path(bench).stem
    vvp, vcd = folder / "sim.vvp", work / "activity.vcd"
    command = ["iverilog", "-g2012", f"-DQ_MODULUS={Q}", "-DQ_WIDTH=13",
               f"-DN_POINTS={circuit.points}", f"-DN_WIDTH={circuit.width}", f"-DCASES={cases}",
               "-s", top, "-o", str(vvp)]
    extra = [f"+D={DELAY[simulation]:g}"]
    if simulation == RTL:
        command += [*map(str, parts), str(bench)]
    elif simulation == ZERO:
        command += ["-DFUNCTIONAL", "-DUNIT_DELAY=#1", C.PRIMITIVES, C.CELL_MODELS, str(parts[0]),
                    str(bench)]
    else:
        command += ["-gspecify", f"-DTB={top}", "-s", "sdf_annotate", C.PRIMITIVES,
                    str(work / "cells_timing.v"), str(parts[0]), str(bench), C.ANNOTATE]
        extra.append(f"+SDF={sdf}")
    if window:
        extra += ["+WINDOW", f"+VCD={vcd}"]
    if max(len(a.split("=", 1)[-1]) for a in map(str, arguments + extra)) > 127:
        raise SystemExit("the testbenches read names of files of up to 128 letters: a shorter work folder")
    C.sh(command)
    out, _ = C.sh(["vvp", "-n", str(vvp), *map(str, arguments), *extra])
    (folder / "out.txt").write_text("\n".join(C.result_lines(out)) + "\n")
    if window:
        script = folder / "power.tcl"
        script.write_text("\n".join(
            C.sta_head(C.TYPICAL, circuit.netlist, "checker4_top", CLOCK_NS)
            + [f"read_vcd -scope {top}/DUT {vcd}", "report_power -digits 6"]) + "\n")
        C.sh(["sta", "-no_splash", "-exit", str(script)], folder / "power.txt")
        vcd.unlink()
    vvp.unlink()
    done.write_text(json.dumps(hashes) + "\n")


# ---- vectors of my own ---------------------------------------------------------------------------

def errors_at(places, values, n):
    e = np.zeros((n, len(places)), dtype=np.int64)
    for at, value in zip(np.asarray(places, dtype=np.int64).T, np.asarray(values, dtype=np.int64).T):
        e[at, np.arange(e.shape[1])] = value
    return e


def failed_lines(t, failures, wrong_pairs):
    """The outputs of a dead input line, in one slice or in several, that rule 5 repairs wrongly:
    (error, line, input of the line) for every such failure and input. The array then gives W x less
    x_j times the lost part of column j, so the error is that of the input 1 times -x_j."""
    errors, lines, inputs = [], [], []
    for name in LINES[:2]:
        for f, _, _, a, b in wrong_pairs[name].tolist():
            x = t.alphabet * pow(a, -1, Q) % Q
            x = x[t.in_a[x * b % Q]]
            errors.append(failures[name].errors(np.array([f])) * x[None] % Q)
            lines += [failures[name].line[f]] * len(x)
            inputs += ((-x) % Q).tolist()
    return np.concatenate(errors, axis=1), np.array(lines), np.array(inputs)


def one_odd_syndrome(t, r):
    """Every pair of values of A with s_r = 0, r = 1 or 3, and the other of the two not 0: the errors by
    places and values. Rule 7 repairs them; a decision that asks for one of the two alone would not. Such
    a pair needs two locators whose ratio is +-2^x with x at most the span of A, other than -1."""
    i, j = np.triu_indices(t.n, 1)
    places, values = [], []
    for a in t.alphabet:
        b = -a * t.weights[r, i] % t.q * inverse(t.weights[r, j], t.q) % t.q
        k = np.flatnonzero(t.in_a[b] & ((a * t.weights[4 - r, i] + b * t.weights[4 - r, j]) % t.q != 0))
        places.append(np.stack([i[k], j[k]], axis=1))
        values.append(np.stack([np.full(len(k), a), b[k]], axis=1))
    return np.concatenate(places), np.concatenate(values)


def as_errors(s, t):
    """Errors at the outputs 0 to 3 with these syndromes: four equations with regular matrix."""
    m = np.concatenate([t.weights[:, :4] % Q, s.T % Q], axis=1)
    for c in range(4):
        at = c + int(np.flatnonzero(m[c:, c])[0])
        m[[c, at]] = m[[at, c]]
        m[c] = m[c] * pow(int(m[c, c]), -1, Q) % Q
        for row in range(4):
            if row != c:
                m[row] = (m[row] - m[row, c] * m[c]) % Q
    e = np.zeros((t.n, len(s)), dtype=np.int64)
    e[:4] = m[:, 4:]
    return e


ODD = {1: "pairs of A with s1 = 0 and s3 not", 3: "pairs of A with s3 = 0 and s1 not"}
CHANGED = "repairable outputs with one of the four syndromes changed"
ZEROS = "every one of the 16 sets of syndromes that are 0, the others random"
WHOLE_SETS = [*ODD.values(), CHANGED, ZEROS]      # the whole netlist takes these without exception


def my_vectors(t, failed):
    """Sets of errors of the outputs, and their syndromes with some that no such error has."""
    rng, n, a = np.random.default_rng([272, t.n]), t.n, t.alphabet
    half = n // 2

    def two(count):
        return np.argsort(rng.random((count, n)), axis=1)[:, :2]

    def opposite(count):
        at = rng.integers(0, half, count)
        return np.stack([at, at + half], axis=1)
    i, v = (m.ravel() for m in np.meshgrid(np.arange(half), a, indexing="ij"))
    outside = rng.choice(np.setdiff1d(np.arange(1, Q), a), 256)
    unlike = np.array([p for p in itertools.product(a, a) if p[0] != p[1]])
    unlike = unlike[rng.permutation(len(unlike))[:256]]
    some = np.concatenate([rng.choice(a, (n, 2)), rng.integers(1, Q, (n, 2))], axis=1)
    e = {"no error": np.zeros((n, 4), dtype=np.int64),
         "one error at every place, two values of A and two of any kind":
             errors_at(np.repeat(np.arange(n), 4)[:, None], some.reshape(-1, 1), n),
         "every pair of equal values of A half a turn apart":
             errors_at(np.stack([i, i + half], axis=1), np.stack([v, v], axis=1), n),
         "equal values outside A half a turn apart":
             errors_at(opposite(256), np.stack([outside, outside], axis=1), n),
         "two different values of A half a turn apart": errors_at(opposite(256), unlike, n),
         "two values of A": errors_at(two(512), rng.choice(a, (512, 2)), n),
         "two of any value": errors_at(two(256), rng.integers(1, Q, (256, 2)), n),
         "three values of A": errors_at(np.argsort(rng.random((256, n)), axis=1)[:, :3],
                                        rng.choice(a, (256, 3)), n),
         "a dead input line that rule 5 repairs": failed}
    for r, name in ODD.items():
        places, values = one_odd_syndrome(t, r)
        k = spread(len(places), 160)
        e[name] = errors_at(places[k], values[k], n)
    # repairable outputs, 32 of one error and 32 each of three kinds of pairs (a pair with s1 = 0 only
    # with 256 points), with each syndrome changed in turn
    base = [e[name][:, spread(e[name].shape[1], 32)] for name in
            ("one error at every place, two values of A and two of any kind", "two values of A",
             "every pair of equal values of A half a turn apart", ODD[1])]
    good = np.repeat(t.syndromes(np.concatenate(base, axis=1)), 4, axis=0)
    which = np.arange(len(good)) % 4
    good[np.arange(len(good)), which] += rng.integers(1, Q, len(good))
    e[CHANGED] = as_errors(good % Q, t)
    kept_ = np.arange(16)[:, None] >> np.arange(4) & 1
    e[ZEROS] = as_errors(rng.integers(1, Q, (16 * 16, 4)) * np.repeat(kept_, 16, axis=0), t)
    s = {name: t.syndromes(v) for name, v in e.items()}
    even = rng.integers(1, Q, (256, 4))
    even[:, [1, 3]] = 0
    even[:32, 0] = even[32:64, 2] = 0
    s["s1 = s3 = 0"] = even
    s["uniform syndromes"] = rng.integers(0, Q, (256, 4))
    return e, s


FORGOTTEN = {3: "if (t1 == 0) begin", 1: "if (t3 == 0) begin"}           # the test left out: of s_3, of s_1


def without_a_test(s, t, r):
    """The verdicts of a circuit that is that of rule 7 without the test of s_r, r = 1 or 3: where the
    other one is 0 it decides at once, clean if s_0 = s_2 = 0."""
    out = decide(s, t, 7)
    at = s[:, 4 - r] == 0
    out[at] = 0
    out[at, 0] = np.where(s[at][:, [0, 2]].any(axis=1), REFUSED, CLEAN)
    return out


def spread(count, n):
    return np.unique(np.linspace(0, max(count - 1, 0), min(n, count)).astype(np.int64))


def complete_outputs(t, sets, failed, each):
    """Whole outputs y = W x + e and their inputs x for the checkers: of every set of errors, and of
    dead input lines with the input that makes them."""
    errors, line, value = failed
    rng = np.random.default_rng([2721, t.n])
    picks = [(e[:, k], None) for name, e in sets.items() if "dead" not in name
             for k in spread(e.shape[1], each)]
    picks += [(errors[:, k], (line[k], value[k])) for k in spread(errors.shape[1], 2 * each)]
    x = rng.integers(0, Q, (t.n, len(picks)))
    for c, (_, driven) in enumerate(picks):
        if driven:
            x[driven[0], c] = driven[1]
    y = (t.matrix @ x + np.stack([e for e, _ in picks], axis=1)) % Q
    return y.T, x[:4].T


def inputs_for(s, t):
    """The inputs x_r with which the bench of the whole netlist reaches the syndromes s."""
    back = np.array([pow(int(t.z[1]), -r, Q) for r in range(4)])
    return -s * back % Q * pow(t.n, -1, Q) % Q


# ---- what I compute before the comparison ------------------------------------------------------

FULL_E27 = [0, 101, 255]                        # instances of E27, all their outputs
# systems of E29: device, calibration, radix, instance; both radices, every device and calibration,
# those with the most pairs given up among them
SOME_SYSTEMS = [(0, 0, 16, 7), (0, 1, 16, 0), (0, 1, 16, 27), (1, 0, 16, 3), (1, 1, 16, 23), (1, 1, 16, 35),
                (2, 0, 16, 7), (2, 1, 16, 9), (2, 1, 16, 56), (0, 0, 4, 0), (0, 0, 4, 41), (1, 0, 4, 7),
                (2, 0, 4, 16), (2, 0, 4, 30)]


def kept(work, name, make, reuse):
    """Numbers of mine, kept in the work folder; with --reuse taken from there."""
    path = work / "numbers" / f"{name}.npz"
    if not (reuse and path.is_file()):
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, **make())
    with np.load(path) as z:
        return {k: z[k] for k in z.files}


def exact_counts(name):
    t = T[name]
    out = {"pairs": pairs_given_up(t), "collapse": np.array_equal(t.weights @ t.matrix % t.q, t.side)}
    for k, failures in enumerate(failures_of(t).values()):
        counts, more, _ = count_failures(failures, t)
        out[f"line_{k}"], out[f"right_{k}"] = counts, more["right"]
        out[f"even_{k}"] = more["even"]
        for what in ("first", "missed", "silent", "single", "pair", "rightly"):
            out[f"{what}_{k}"] = more[what]
    return {k: np.array(v) for k, v in out.items()}


def wrong_lines(t):
    failures = failures_of(t)
    return failed_lines(t, failures, {n: count_failures(failures[n], t)[2] for n in LINES[:2]})


def records(run, path=None):
    """The arrays of a file of records, read once."""
    path = path or run.path("records/instances.npz")
    if (path, "arrays") not in run.memo:
        with np.load(run.where(path)) as z:
            run.memo[path, "arrays"] = {k: z[k] for k in z.files}
    return run.memo[path, "arrays"]


def my_circuits(run, work):
    """My mapping, timing, vectors and simulations, and the windows that I take again."""
    work.mkdir(parents=True, exist_ok=True)
    models = C.strip_timing_checks((ROOT / C.CELL_MODELS).read_text())[0]
    if not (work / "cells_timing.v").is_file():
        (work / "cells_timing.v").write_text(models)
    bench = work / "tb_syndromes4.v"
    if not bench.is_file() or bench.read_text() != SYNDROME_BENCH:
        bench.write_text(SYNDROME_BENCH)
    facts = {"vectors": {}, "outputs": {}, "mine": [], "work": work, "windows": []}
    for circuit in NEW.values():
        my_mapping(circuit, work)
    for circuit in CIRCUITS.values():
        my_timing(circuit, work)
    (work / "vectors").mkdir(exist_ok=True)
    for n, t in SIZED.items():
        failed = wrong_lines(t)
        errors, sets = my_vectors(t, failed[0])
        s = np.concatenate(list(sets.values()))
        facts["vectors"][n] = sets
        write_words(work / f"vectors/decide_{n}.hex", packed(s), 13)
        for circuit in (OLD[n], NEW[n]):
            simulate(f"decide_{circuit.short}", circuit, RTL, ROOT / DECIDE_BENCH,
                     [f"+VEC={work}/vectors/decide_{n}.hex"], len(s), work)
        for r, line in FORGOTTEN.items():                   # would the vectors of the run show it?
            source = work / f"without_s{r}.v"
            text = (ROOT / NEW_SOURCE).read_text()
            if text.count("if (t1 == 0 && t3 == 0) begin") != 1:
                raise AssertionError("the line to change is not in the source once")
            source.write_text(text.replace("if (t1 == 0 && t3 == 0) begin", line))
            theirs = ROOT / run.path(f"rtl/decide_{OLD[n].slug}.hex")
            simulate(f"without_s{r}_{n}", NEW[n], RTL, ROOT / DECIDE_BENCH, [f"+VEC={theirs}"],
                     len(theirs.read_text().split()), work,
                     sources=[source if p == NEW_SOURCE else ROOT / p for p in NEW[n].sources])
        # the whole netlist takes every syndrome that rule 7 decides at once, the sets around the
        # tests of s1 and s3, and some of the others
        whole = np.repeat([name in WHOLE_SETS for name in sets], [len(v) for v in sets.values()])
        late = np.flatnonzero(~half_turn(s) & s.any(axis=1) & ~whole)
        chosen = np.sort(np.concatenate([np.setdiff1d(np.arange(len(s)), late),
                                         late[spread(len(late), 120)]]))
        facts["vectors"][n, "netlist"] = chosen
        write_words(work / f"vectors/netlist_{n}.hex", packed(inputs_for(s[chosen], t)), 13)
        simulate(f"syndromes_{NEW[n].short}", NEW[n], ZERO, bench,
                 [f"+VEC={work}/vectors/netlist_{n}.hex"], len(chosen), work)
        for simulation, each in ((RTL, 24), (ZERO, {256: 4, 16: 24}[n]), (CELL, {256: 3, 16: 6}[n])):
            y, x = complete_outputs(t, errors, failed, each)
            tag = f"{n}_{simulation.replace(' ', '_')}"
            facts["outputs"][n, simulation] = y, x
            write_words(work / f"vectors/outputs_{tag}_y.hex", y.ravel(), 4)
            write_words(work / f"vectors/outputs_{tag}_x.hex", x.ravel(), 4)
            simulate(f"outputs_{tag}", NEW[n], simulation, ROOT / BENCH,
                     [f"+Y={work}/vectors/outputs_{tag}_y.hex",
                      f"+X={work}/vectors/outputs_{tag}_x.hex", "+P=1", "+GAP=0"], len(y), work)
    for circuit in CIRCUITS.values():
        for k, (_, files, period) in enumerate(WINDOWS[circuit.points]):
            for simulation in (ZERO, CELL):
                rtl = ROOT / run.path("rtl")
                simulate(f"window_{circuit.short}_{k}_{simulation[:4]}", circuit, simulation, ROOT / BENCH,
                         [f"+Y={rtl}/{files}_y.hex", f"+X={rtl}/{files}_x.hex", "+P=1",
                          f"+GAP={period - 1 - circuit.points}"], 10, work, window=True)
                facts["windows"].append((circuit.name, k, simulation))
    return facts


def window_name(circuit, k, simulation):
    return f"{circuit.slug}_{k}_{simulation.replace(' ', '_')}"


def prepare(run, work, everything, reuse):
    import E25_measured_devices as e25
    if not reuse and work.is_dir() and any(work.iterdir()):
        raise SystemExit("the work folder is not empty; with --reuse I take what is in it")
    note = lambda text: print(f"  ... {text}", flush=True)
    facts = {"exact": {}, "E27": {}, "E29": {}}
    for name in T:
        facts["exact"][name] = kept(work, "exact_" + re.sub(r"\W+", "_", name),
                                    lambda: exact_counts(name), reuse)
        note(f"exact counts: {name}")
    for k in range(INSTANCES) if everything else FULL_E27:
        facts["E27"][k] = kept(work, f"e27_{k:03d}", lambda: {
            "all": np.concatenate(list(transforms_of_e27(k, range(len(TAUS))).values()), axis=1)}, reuse)["all"]
    note(f"transforms of E27: {len(facts['E27'])} instances")
    facts["pairs of E27"] = kept(work, "e27_pairs", lambda: {"all": pairs_of_e27(run)}, reuse)["all"]
    note(f"pairs of E27: {facts['pairs of E27'].shape[1]}")
    stages, calibrations = {r: Stages(r) for r in (16, 4)}, [e25.calibration(d, 1) for d in DEVICES]
    systems = SOME_SYSTEMS if not everything else list(itertools.product(
        range(3), range(2), (16, 4), range(SYSTEMS)))
    for d, c, r, k in systems:
        facts["E29"][d, c, r, k] = kept(work, f"e29_{d}_{c}_{r}_{k:03d}", lambda: {
            "counts": system_of_e29(d, c, r, k, stages[r], calibrations)}, reuse)["counts"]
    facts["equal pairs"] = kept(work, "e29_equal_pairs", lambda: {"all": equal_pairs_of_a_system(
        2, 0, 4, 16, 4, stages[4], calibrations)}, reuse)["all"]
    note(f"systems of E29: {len(systems)}")
    facts.update(my_circuits(run, work))
    note("circuits: mapping, timing, my vectors, windows")
    return facts


# ---- A: files and plan ---------------------------------------------------------------------------

TABLES = ["pairs_given_up", "input_lines", "transforms", "staged", "implementation", "decisions",
          "energy", "system"]
SIMULATIONS = (ZERO, CELL)


def log_name(run):
    return f"logs/E27.2/E27.2_{run.name}.log"


def report_of(circuit, k, simulation):
    return f"{OUT}/{circuit.slug}_power_{k}_{simulation.replace(' ', '_')}.txt"


def saved_files():
    """The inputs of the simulations in rtl/ and the lines of each of them."""
    names = [f"decide_{c.slug}.{end}" for c in CIRCUITS.values() for end in ("hex", "txt")]
    names += [f"{window_name(c, k, s)}.txt" for c in CIRCUITS.values()
              for k in range(len(WINDOWS[c.points])) for s in SIMULATIONS]
    names += [f"{c.slug}_decisions_{s.replace(' ', '_')}.txt" for c in NEW.values()
              for s in (RTL, *SIMULATIONS)]
    names += [f"stream_{n}_{each}_{v}.hex" for n in SIZED for each in (48, 8) for v in "xy"]
    names += [f"window_4_{k}_{v}.hex" for k in range(6) for v in "xy"]
    names += [f"window_half_turn_{n}_{v}.hex" for n in SIZED for v in "xy"]
    return names + sorted(p.name for p in (ROOT / E26 / "rtl").glob("power_*.hex"))


def expected_files(run):
    files = [run.path(f"{name}.csv") for name in TABLES]
    files += [run.path("config.json"), run.path("records/instances.npz"), PROTOCOL, log_name(run),
              OLD_SOURCE, NEW_SOURCE, E27, E28, E29]
    files += [run.path(f"rtl/{name}") for name in saved_files()]
    for c in CIRCUITS.values():
        files += [c.netlist, f"{OUT}/{c.slug}_timing.txt", f"{OUT}/{c.slug}_timing_slow.txt",
                  f"{SCRIPTS}/timing_{c.slug}.tcl", f"{SCRIPTS}/timing_slow_{c.slug}.tcl"]
        files += [f(c, k, s) for k in range(len(WINDOWS[c.points])) for s in SIMULATIONS
                  for f in (report_of, power_script)]
    files += [p for c in NEW.values() for p in (f"{OUT}/{c.slug}_stat.txt", f"{SCRIPTS}/{c.slug}.ys")]
    return files


def power_script(circuit, k, simulation):
    return f"{SCRIPTS}/power_{window_name(circuit, k, simulation)}.tcl"


def check_plan(report, run, stored):
    report.say("A. files, plan, sources")
    files = expected_files(run)
    missing = [p for p in files if not run.exists(p)]
    report.count("files of the run, its scripts, netlists and reports, and the records it reads",
                 len(files), len(missing), ", ".join(missing[:3]))
    kept_ = sorted(p.name for p in (ROOT / run.path("rtl")).iterdir())
    report.equal("rtl/: the inputs and the lines of the simulations of the protocol, no other",
                 sorted(saved_files()), kept_)
    config = stored["config"]
    wanted = {"Q": Q, "N": 256, "OMEGA": OMEGA, "ML_KEM": ML_KEM, "ML_DSA": ML_DSA,
              "STAGES": [16, 4], "INSTANCES": None, "STAGED_INSTANCES": None,
              "LINE_VECTORS": LINE_VECTORS, "NET_PER_SET": PER_SET[ZERO],
              "STREAM_PER_SET": PER_SET[RTL], "EVEN_ANY": 512, **RUNS}
    report.equal("config.json: moduli, sizes, all instances of E27 and E29, numbers of vectors, the "
                 "runs it reads", [json.dumps(v) for v in wanted.values()],
                 [json.dumps(config.get(k, "absent")) for k in wanted])
    hashed = stored["files"]
    report.equal("SHA-256 of every file that the run hashed, as it is now",
                 [C.sha256_of(run.where(p)) for p in hashed], list(hashed.values()),
                 f"{len(hashed)} files")
    needed = list(dict.fromkeys(
        [p for c in CIRCUITS.values() for p in (c.netlist, *c.sources)] + [BENCH, DECIDE_BENCH, C.ANNOTATE,
         f"{E26_1}/energy.csv", f"{E26_2}/energy.csv", f"{E26_2}/system.csv",
         f"{RUNS['E27_RUN']}/by_time.csv", f"{RUNS['E29_RUN']}/system.csv",
         f"{RUNS['E31_RUN']}/input_lines.csv", E28]))
    report.count("the run hashed every source, netlist, testbench and table that it reads",
                 len(needed), sum(p not in hashed for p in needed),
                 ", ".join(p for p in needed if p not in hashed))


# ---- B: exact counts -----------------------------------------------------------------------------

def check_exact(report, run, facts, state):
    report.say("B. the references, the pairs given up, the failures of an input line")
    exact = facts["exact"]
    good = [bool(exact[name]["collapse"]) for name in T]
    state["R0"] = all(good)
    report.count("R0: the four references of the ten transforms and two natural orders each collapse "
                 "to one input", 4 * sum(t.n for t in T.values()), sum(not g for g in good))
    psi = [pow(PSI, 2, Q), pow(PSI, 256, Q), pow(OMEGA, 128, Q), pow(ZETA_KEM, 128, ML_KEM),
           pow(ZETA_DSA, 256, ML_DSA)]
    report.equal("the roots: psi^2 = omega, psi^256 = omega^128 = -1 mod 7681, 17^128 = -1 mod 3329, "
                 "1753^256 = -1 mod 8380417", [OMEGA, Q - 1, Q - 1, ML_KEM - 1, ML_DSA - 1], psi)
    mine = []
    for name, t in T.items():
        total, lost, equal, opposite = exact[name]["pairs"].tolist()
        mine.append([name, t.q, t.n, len(t.alphabet), total, lost, f"{lost / total:.4g}", equal,
                     opposite])
    rows = table(run, run.path("pairs_given_up.csv"))
    report.equal("pairs_given_up.csv: every pair of outputs with every ordered pair of values of A, "
                 "all counted", [[str(v) for v in r] for r in mine], [list(r.values()) for r in rows],
                 f"{sum(r[4] for r in mine)} pairs of errors")
    state["share"] = {r[0]: r[5] / r[4] for r in mine}
    state["given up"] = {r[0]: (r[5], r[4]) for r in mine}
    report.count("the share given up is 1/((n - 1) |A|) where the column factors are constant: every pair of places "
                 "and of values as often as any other", sum(t.constant for t in T.values()), sum(
                     r[5] * (t.n - 1) * len(t.alphabet) != r[4] for r, t in zip(mine, T.values()) if t.constant))
    wanted = [[t.n // 2 * len(t.alphabet)] * 3 if t.constant else [0] * 3 for t in T.values()]
    differ = report.equal("G1: n/2 |A| pairs where the column factors are constant, all of equal values "
                          "at opposite locators; none with the factors h^j, h != 1", wanted,
                          [exact[name]["pairs"][1:].tolist() for name in T])
    state["G1"] = not differ
    # with factors h^i the two values have the ratio h^(n/2), a square root of -1
    bad, seen = 0, 0
    for t in T.values():
        if not t.constant:
            i = int(t.c[t.n // 2])
            ratios = {int(v) for v in np.outer(t.alphabet, inverse(t.alphabet, t.q)).ravel() % t.q}
            seen += len(ratios)
            bad += int(i * i % t.q != t.q - 1 or i in ratios or t.q - i in ratios)
    report.count("the inverses with h != 1: h^(n/2) is a square root of -1 and no ratio of two values "
                 "of A", seen, bad)
    # the syndromes (s0, 0, s2, 0): what rule 5 makes of them depends on s2 / s0 but for the values
    corrected, others = [], 0
    for n, t in SIZED.items():
        s = np.zeros((Q + 1, 4), dtype=np.int64)
        s[:Q, 0], s[:Q, 2], s[Q, 2] = 1, np.arange(Q), 1
        _, single, pairs = explain(s, t)
        others += len(single[0]) + int((pairs[:, 3] != pairs[:, 4]).sum()
                                       + ((pairs[:, 2] - pairs[:, 1]) != n // 2).sum())
        corrected.append(len(pairs) * len(t.alphabet))
    report.equal("of all q^2 - 1 syndromes with s1 = s3 = 0 rule 5 corrects those of the equal pairs half "
                 "a turn apart, 6400 for 256 points and 400 for 16, and rejects every other",
                 [6400, 400, 0], [*corrected, others])
    rows = table(run, run.path("input_lines.csv"))
    theirs = {(r["check"], r["input_line"]): [int(r[c]) for c in LINE_COLUMNS] for r in rows}
    report.equal("input_lines.csv: the twelve checks with five kinds of failure each",
                 [[name, line] for name in T for line in LINES],
                 [[r["check"], r["input_line"]] for r in rows])
    everything = 0
    for name in T:
        mine = [exact[name][f"line_{k}"].tolist() for k in range(5)]
        everything += sum(m[0] for m in mine)
        report.equal(f"input_lines.csv, {name}: every failure, 14 counts", mine,
                     [theirs.get((name, line), []) for line in LINES],
                     f"{sum(m[0] for m in mine)} failures")
    state["failures"] = everything
    state["lines"] = {(name, line): dict(zip(LINE_COLUMNS, exact[name][f"line_{k}"].tolist()))
                      for name in T for k, line in enumerate(LINES)}
    state["right"] = {(name, line): exact[name][f"right_{k}"].tolist()
                      for name in T for k, line in enumerate(LINES)}
    dead = [(name, line) for name in T for line in LINES[:3]]
    wrong = [state["lines"][key]["rule_7_wrong_repair"] for key in dead]
    state["G2"] = not any(wrong)
    right = {key: state["right"][key] for key in dead if any(state["right"][key])}
    report.count("G2: rule 7 repairs no line wrongly that is dead in some or in all of the slices",
                 sum(state["lines"][key]["failures"] for key in dead), sum(wrong),
                 "rightly it repairs, where one or two outputs are wrong: " + "; ".join(
                     f"{name.split(',')[0]}, {line.split(',')[0]}: {seven} (rule 5: {five})"
                     for (name, line), (five, seven) in right.items()))
    even = [exact[name][f"even_{k}"].tolist() for name, t in T.items() if t.constant for k in range(3)]
    report.equal("the proof, counted: every even line that is dead in one slice, several or all of them "
                 "has s1 = s3 = 0 where the column factors are constant", [e[0] for e in even],
                 [e[1] for e in even], f"{sum(e[0] for e in even)} failures of even lines")
    half = [[state["lines"][key][c] for c in ("rule_5_wrong_repair", "half_turn")] for key in dead]
    report.equal("every wrong repair of rule 5 at a line that is dead in some slices has equal values "
                 "half a turn apart", [h[0] for h in half], [h[1] for h in half],
                 f"{sum(h[0] for h in half)} failures")
    # open behind an output in the order of the standards: where the outputs behind the break are whole
    # cosets four references see nothing; one output more or less is then taken for one error, two more
    # or less, neighbours 2 k and 2 k + 1 and half a turn apart, for a pair, equal for an even input and
    # opposite for an odd one. A break behind one or two outputs is of this kind too (n - 4 inputs)
    mine, theirs = [], []
    for name in ("ML-KEM, each half", "ML-DSA"):
        t, got = T[name], state["lines"][name, LINES[3]]
        beside = 2 * silent_by_cosets(t, 4) + t.n - 4
        state["beside", name] = beside
        mine.append([silent_by_cosets(t, 3), silent_by_cosets(t, 4), 2 * beside, beside // 2,
                     beside + beside // 2, beside * (t.q - 1) + beside // 2 * len(t.alphabet)])
        theirs.append([got[c] for c in ("three_silent", "four_silent", "rule_5_wrong_repair", "half_turn",
                                        "rule_7_wrong_repair", "rule_7_wrong_repair_values")])
    report.equal("open behind an output in bit-reversed order: whole cosets behind the break explain every missed "
                 "failure, a break one or two outputs beside them every wrong repair", mine, theirs)
    # the same by place: which break and which input
    differ = seen = 0
    for name in ("ML-KEM, each half", "ML-DSA"):
        n, rows = T[name].n, lambda what: {tuple(v) for v in exact[name][what][:, :2].tolist()}
        whole = rows("silent_3") | {(0, j) for j in range(4, n)}      # and a break ahead of every output
        for step, what in ((1, "single_3"), (2, "pair_3")):
            wanted = {(p + d, j) for p, j in whole for d in (step, -step) if 0 < p + d < n}
            seen, differ = seen + len(wanted), differ + len(wanted ^ rows(what))
        pairs = exact[name]["pair_3"]
        differ += int(((pairs[:, 2] ^ 1) != pairs[:, 3]).sum() + (pairs[:, 4] != (pairs[:, 1] % 2 == 0)).sum())
    report.count("the wrong repairs of rule 5 there, place by place: one error one output beside whole cosets, a pair "
                 "of neighbours two beside, equal for even inputs", seen, differ)
    dead_pairs = {name: [(k, *v) for k in (0, 1) for v in exact[name][f"pair_{k}"].tolist()] for name in T}
    order = ", outputs in natural order"
    twice = {name: len({v[:3] for v in dead_pairs[name]} & {v[:3] for v in dead_pairs[name + order]})
             for name in ("ML-KEM, each half", "ML-DSA")}
    state["dead"] = {"all": sum(map(len, dead_pairs.values())), "twice": twice,
                     "odd": sum(v[2] % 2 for rows in dead_pairs.values() for v in rows)}
    report.count("the wrong repairs of rule 5 at lines that are dead in some slices: all on lines of even inputs, the "
                 "same failures in both orders of ML-KEM and of ML-DSA", state["dead"]["all"], state["dead"]["odd"]
                 + sum(len(dead_pairs[name]) + len(dead_pairs[name + order]) - 2 * v for name, v in twice.items())
                 + sum(len(exact[name][f"single_{k}"]) for name in T for k in (0, 1)),
                 f"{state['dead']['all'] - sum(twice.values())} different ones")
    names = {"256 rows, 2-bit cells": "cyclic",
             "16 rows, 1-bit cells": "stage of 16 points, 1-bit cells"}
    columns = ["failures", *(f"missed_by_{r}" for r in range(4)), "three_silent", "three_wrong_repair",
               "four_silent", "four_wrong_repair", "four_wrong_repair_values",
               "four_no_half_turn_wrong_repair", "four_no_half_turn_wrong_repair_values"]
    e31 = table(run, f"{RUNS['E31_RUN']}/input_lines.csv")
    differ = report.equal("R1: input_lines.csv of E31 for its two arrays",
                          [[state["lines"][names[r["array"]], line][c] for c in LINE_COLUMNS[:12]]
                           for r, line in zip(e31, LINES + LINES)],
                          [[int(r[c]) for c in columns] for r in e31])
    state["R1"] = not differ


# ---- C, D: the transforms of E27 and E28, the systems of E29 --------------------------------------

def share_text(a, b, decimals):
    return f"{a / b:.{decimals}f}" if b else f"{0:.{decimals}f}"


def transforms_row(source, name, tau, five, seven, wrong, pairs, lost, share):
    count = lambda o: [int((o == v).sum()) for v in (REPAIRED, REJECTED, SILENT, WRONG)]
    alarms = int(((five == ALARM) | (seven == ALARM)).sum())
    return [source, name, tau, len(five), int(wrong.sum()), *count(five), *count(seven), alarms,
            int(pairs.sum()), int(lost.sum()), f"{pairs.sum() * share:.3g}",
            share_text((five == REPAIRED).sum(), wrong.sum(), 6),
            share_text((seven == REPAIRED).sum(), wrong.sum(), 6)]


def e27_of_run(run):
    """The records of the run on the transforms of E27, all instances one after the other."""
    key = run.path("records/instances.npz"), "transforms"
    if key not in run.memo:
        r = records(run)
        run.memo[key] = {c: np.concatenate([r[f"transforms_{k:03d}__{c}"] for k in range(INSTANCES)])
                         for c in ("tau", "weight", "outcome_5", "outcome_7", "pair")}
    return run.memo[key]


def check_transforms(report, run, facts, state):
    report.say("C. the transforms of E27 and E28")
    r = records(run)
    values = differ = 0
    for k, mine in facts["E27"].items():
        theirs = [r[f"transforms_{k:03d}__{c}"].astype(np.int64)
                  for c in ("outcome_5", "outcome_7", "weight", "pair")]
        values, differ = values + mine.size, differ + int((mine != np.array(theirs)).sum())
    report.count("records: my simulation of whole instances of E27, the outcome of both rules, the number "
                 "of wrong coefficients, two corrected", values, differ,
                 f"instances {', '.join(str(21100 + k) for k in facts['E27'])}"[:80])
    all_ = e27_of_run(run)
    e27 = records(run, E27)
    differ = report.equal("R2: time, number of wrong coefficients and outcome of rule 5 of all transforms "
                          "are those of the records of E27", [0, 0, 0, INSTANCES * len(TAUS) * BATCH],
                          [int((all_[a] != e27[b]).sum()) for a, b in
                           (("tau", "tau"), ("weight", "weight"), ("outcome_5", "outcome_5"))]
                          + [len(all_["tau"])])
    mine = []
    for tau in (*TAUS, "all"):
        m = slice(None) if tau == "all" else all_["tau"] == tau
        five, seven, pair = (all_[c][m] for c in ("outcome_5", "outcome_7", "pair"))
        mine.append(transforms_row("E27", "7681, uniform", tau, five, seven, all_["weight"][m] > 0, pair,
                                   pair & (five != seven), state["share"]["cyclic"]))
    by_time = {row["tau"]: row for row in table(run, f"{RUNS['E27_RUN']}/by_time.csv")
               if row["rule"] == "4 references, two errors in A"}
    differ += report.equal("R2: wrong, repaired and rejected outputs of rule 5 in by_time.csv of E27",
                           [[row[4], row[5], row[6]] for row in mine[:-1]],
                           [[int(by_time[str(tau)][c]) for c in ("wrong_outputs", "repaired", "rejected")]
                            for tau in TAUS])
    k, at, five, seven, weight, pair = facts["pairs of E27"]
    theirs = [all_[c][k * len(TAUS) * BATCH + at].astype(np.int64)
              for c in ("outcome_5", "outcome_7", "weight", "pair")]
    wrong = int((np.array([five, seven, weight, pair]) != np.array(theirs)).any(axis=0).sum())
    report.count("every output of E27 that rule 5 repairs at two places, simulated again and decided with "
                 "both rules", len(k), wrong + abs(len(k) - int(all_["pair"].sum())),
                 f"rule 7 gives up {int((five != seven).sum())} of them")
    state["R2"] = not differ
    changed = all_["outcome_5"] != all_["outcome_7"]
    report.count("rule 7 changes nothing but a repair of two errors into a rejection", len(changed),
                 int((changed & ~(all_["pair"] & (all_["outcome_5"] == REPAIRED)
                                  & (all_["outcome_7"] == REJECTED) & (all_["weight"] == 2))).sum()))
    mine += e28_rows(report, run, state)
    rows = table(run, run.path("transforms.csv"))
    report.equal("transforms.csv: E27 at each time and in all, and the 22 cases of E28",
                 [[str(v) for v in row] for row in mine], [list(row.values()) for row in rows])
    state["transforms"] = {(row[0], row[1], str(row[2])): row for row in mine}
    state["G3"].append(sum(sum(row[7:9]) + sum(row[11:14]) for row in mine))


def e28_rows(report, run, state):
    """The rows of E28 from its syndromes and outcomes of rule 5; I decide the pairs again."""
    key = E28, "rows"
    if key not in run.memo:
        rows, differ, decided = [], 0, 0
        with np.load(run.where(E28)) as z:
            for case in dict.fromkeys(name.rsplit("|", 1)[0] for name in z.files):
                q, law, shown = case.split("|")
                name = {"7681": "cyclic", "ML-KEM": "ML-KEM, each half"}.get(q, q)
                five, weight = z[f"{case}|outcome_5"].astype(np.int64), z[f"{case}|weight"]
                s = np.stack([z[f"{case}|s{r}"] for r in range(4)], axis=1).astype(np.int64)
                lost = half_turn(s)
                seven = np.where(lost & (five == REPAIRED), REJECTED, five)
                pair = (five == REPAIRED) & (weight == 2)
                rows.append(transforms_row("E28", f"{q}, {law}, {shown}", "all", five, seven, weight > 0,
                                           pair, pair & lost, state["share"][name]))
                d5, d7 = (decide(s[pair], T[name], rule) for rule in (5, 7))
                equal = (d5[:, 3] == d5[:, 5]) & (np.abs(half_place(d5[:, 4], name)
                                                         - half_place(d5[:, 2], name)) == T[name].n // 2)
                differ += int((d5[:, 1] != 2).sum() + ((d7[:, 1] != 2) != lost[pair]).sum()
                              + (equal != lost[pair]).sum()
                              + ((five != REPAIRED) & lost & (five != REJECTED)).sum())
                decided += len(d5)
        run.memo[key] = rows, differ, decided
    rows, differ, decided = run.memo[key]
    report.count("E28: every output that rule 5 repairs at two places has two errors with values in A by "
                 "my decision; rule 7 rejects those of equal values half a turn apart", decided, differ)
    return rows


def half_place(at, name):
    """The place of an output in natural order."""
    if name.startswith("ML-"):
        bits = T[name].n.bit_length() - 1
        return np.array([reversed_bits(k, bits) for k in range(T[name].n)])[at]
    return at


def staged_of_run(run):
    """The records of the run on the systems of E29: (cases, instances, times, 17 numbers)."""
    key = run.path("records/instances.npz"), "staged"
    if key not in run.memo:
        r = records(run)
        out = np.zeros((12, SYSTEMS, len(TIMES), 16), dtype=np.int64)
        for n, (radix, d, c) in enumerate(itertools.product((16, 4), range(3), range(2))):
            for k in range(SYSTEMS):
                name = f"staged_{DEVICES[d]}_{c}_{radix}_{k:03d}__"
                out[n, k, :, :6], out[n, k, :, 6:12] = r[name + "rule_5"], r[name + "rule_7"]
                for at, column in enumerate(("pairs", "again_5", "again_7", "wrong_transforms")):
                    out[n, k, :, 12 + at] = r[name + column]
        run.memo[key] = out
    return run.memo[key]


def check_staged(report, run, facts, state):
    report.say("D. the systems of E29")
    all_ = staged_of_run(run)
    values = differ = 0
    for (d, c, radix, k), mine in facts["E29"].items():
        n = [16, 4].index(radix) * 6 + 2 * d + c
        mine = np.delete(mine, 13, axis=1)                   # the run keeps no number of pairs given up
        values, differ = values + mine.size, differ + int((mine != all_[n, k]).sum())
    report.count("records: my simulation of systems of E29 at five times: outcomes of both rules, pairs "
                 "taken, transforms computed again, wrong transforms", values, differ,
                 f"{len(facts['E29'])} systems of 1024 transforms; {sum(int(m[:, 12].sum()) for m in facts['E29'].values())}"
                 f" pairs, {sum(int(m[:, 13].sum()) for m in facts['E29'].values())} given up")
    e29 = records(run, E29)
    order = [RIGHT, REPAIRED, REJECTED, ALARM, SILENT, WRONG]       # the outcomes in the order of E29
    differ = 0
    for n, (radix, d, c) in enumerate(itertools.product((16, 4), range(3), range(2))):
        for k in range(SYSTEMS):
            name = f"{DEVICES[d]}_{c}_{radix}_{k:03d}__"
            differ += int((e29[name + "blocks"][:, 4] != all_[n, k][:, order]).sum())
            differ += int((e29[name + "recomputed_transforms"][:, 4] != all_[n, k][:, 13]).sum())
            differ += int((e29[name + "wrong"][:, 4] != all_[n, k][:, 15]).sum())
    report.count("R3: outcomes of rule 5, transforms with a recomputation and wrong transforms of every "
                 "system are those of the records of E29", 12 * SYSTEMS * len(TIMES) * 8, differ)
    total, mine = all_.sum(axis=1), []
    transforms = SYSTEMS * STAGED_BATCH
    for n, (radix, d, c) in enumerate(itertools.product((16, 4), range(3), range(2))):
        subs = transforms * {16: 32, 4: 256}[radix]
        for j, time in enumerate(TIMES):
            five, seven = total[n, j, :6], total[n, j, 6:12]
            pairs, again5, again7, wrong = total[n, j, 12:]
            mine.append([radix, DEVICES[d], CALIBRATIONS[c], time, transforms, int(five.sum()),
                         int(five[1:5].sum()), *five[1:5], *seven[1:5], five[5] + seven[5], pairs,
                         five[1] - seven[1], share_text(again5, transforms, 4),
                         share_text(again7, transforms, 4), wrong])
            differ += int(five.sum() != subs) + int(seven.sum() != subs)
    rows = table(run, run.path("staged.csv"))
    differ += report.equal("staged.csv from the records: 60 cases of 65 536 transforms",
                           [[str(v) for v in row] for row in mine], [list(row.values()) for row in rows])
    e29_rows = {(row["radix"], row["device"], row["calibration"], row["time"]): row
                for row in table(run, f"{RUNS['E29_RUN']}/system.csv") if row["scheme"][0] == "4"}
    theirs = [e29_rows[str(m[0]), m[1], m[2], m[3]] for m in mine]
    differ += report.close("R3: repaired and rejected sub-transforms per transform in system.csv of E29 "
                           "(four digits)", [[m[7] / transforms, m[8] / transforms] for m in mine],
                           [[number(t[f"{c}_per_transform"]) for c in ("repaired", "recomputed")]
                            for t in theirs], 5.1e-4, relative=True)
    state["R3"] = not differ
    state["staged"] = {tuple(m[:4]): m for m in mine}
    instance = all_[:, :, :, 1] - all_[:, :, :, 7]                  # pairs given up by a system at a time
    state["growth"] = float((total[:, :, 14] - total[:, :, 13]).max() / transforms)
    state["given up by a system"], state["pairs of a system"] = instance, all_[:, :, :, 12]
    state["G3"].append(sum(sum(m[9:11]) + sum(m[13:16]) + m[20] for m in mine))
    differ = (all_[:, :, :, 7] > all_[:, :, :, 1]).sum() + (all_[:, :, :, 7:9].sum(axis=3)
                                                          != all_[:, :, :, 1:3].sum(axis=3)).sum()
    report.count("rule 7 turns repairs of rule 5 into rejections and changes nothing else", 12 * SYSTEMS * 5,
                 int(differ) + int((all_[..., 0] != all_[..., 6]).sum()))
    pairs = facts["equal pairs"]
    report.count("the pairs given up by instance 16 of pcmlike after one year (4 points): all at the outputs 0 and 2, "
                 "both lines wrong at the same digits, in the same slices and by the same levels", len(pairs),
                 int(((pairs[:, 1] != 0) | (pairs[:, 2] != 2) | (pairs[:, 3] != 1)).sum())
                 + abs(len(pairs) - int(instance[6 + 4, 16, 4])), f"stage {sorted(set((pairs[:, 0] + 1).tolist()))} of 4")
    state["same lines"] = bool((pairs[:, 1:] == [0, 2, 1]).all())
    passed = not any(state["G3"])
    state["G3 passed"] = passed
    report.count("G3: no silent output, no wrong repair, no false alarm and no wrong transform under either "
                 "rule, in E27, E28 and E29", 29 + 60, int(sum(state["G3"])))


# ---- E: the two sources, the netlists, my vectors, decisions.csv -----------------------------------

def code_lines(text):
    """A source without comments, line ends and spaces that say nothing."""
    lines = [re.sub(r"\s+", " ", re.sub(r"//.*", "", line)).strip() for line in text.split("\n")]
    return [line for line in lines if line]


def without_head(text):
    """A netlist without the comment lines at its head, which name the tool."""
    lines = text.split("\n")
    while lines and (not lines[0].strip() or lines[0].startswith("/*")):
        lines = lines[1:]
    return lines


def mine_text(run, path):
    return run.text(f"work/{path}") if run.exists(f"work/{path}") else ""


def check_sources(report, run, state):
    report.say("E. the two sources, the netlists, my vectors, decisions.csv")
    old, new = code_lines(run.text(OLD_SOURCE)), code_lines(run.text(NEW_SOURCE))
    parts = [(old[a:b], new[c:d], old[:a]) for tag, a, b, c, d in
             difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes() if tag != "equal"]
    removed = ["if (t0 == 0 && t1 == 0 && t2 == 0 && t3 == 0) begin",
               "clean <= 1'b1; valid <= 1'b1; st <= IDLE;"]
    added = ["if (t1 == 0 && t3 == 0) begin",
             "clean <= (t0 == 0 && t2 == 0); reject <= !(t0 == 0 && t2 == 0);", "valid <= 1'b1; st <= IDLE;"]
    before = parts[0][2] if parts else []
    label = re.compile(r"^([A-Z_]+): begin")
    inside = [label.match(line)[1] for line in before if label.match(line)][-1:]
    module = [line.split()[1] for line in before if line.startswith("module ")][-1:]
    differ = report.equal("R6: the sources differ in one place only, comments apart, the condition and "
                          "the outcome in the state CHECK of decide4",
                          ["1", "decide4", "CHECK", *removed, *added],
                          [str(len(parts)), *module, *inside, *(parts[0][0] + parts[0][1] if parts else [])],
                          f"{len(old)} and {len(new)} lines of code")
    state["R6"] = not differ
    # CHECK goes to IDLE or to PROD. PROD, PRE, DECIDE and all later states are the same code; they are
    # entered from CHECK only, now never with s1 = s3 = 0. What they did with these syndromes before:
    # s0 = 0: D = 0, rejected in DECIDE; s2 = 0: `one` holds, the ratio 0 is no omega^(-i), rejected at
    # the end of SEARCH; else D = s0 s2, sigma1 = 0, two roots z and -z or none: rejected in ROOTS_END,
    # or two equal values s0 / 2: corrected in VAL_CHECK if they lie in A, rejected if not. So only the
    # equal pairs of A get another verdict (6400 and 400 syndromes, item above), the others get theirs
    # sooner; every vector with s1 or s3 not 0 takes the same states for the same cycles.
    to = [re.findall(r"st <= (?:\w+(?:\[0\])? \? )?(\w+)", line) for line in new]
    into = [line for line, states in zip(new, to) if "PROD" in states]
    report.equal("the states after CHECK: PROD is entered in one place, from CHECK", [1, "kp <= 4'd0; st <= PROD;"],
                 [len(into), *into], "no later state changes, and none is entered with s1 = s3 = 0 any more")


def lines_of_decisions(text, letter):
    """The verdict lines of a testbench as numbers, without the number of the case; lines that do not
    belong there."""
    found, strange = C.lines_of(text, {letter: 7 if letter == "V" else 8, "T": 2, "W": 1})
    rows = np.array(found[letter], dtype=np.int64).reshape(-1, 7 if letter == "V" else 8)
    if letter == "C":
        strange += int((rows[:, 0] != np.arange(len(rows))).sum())
        rows = rows[:, 1:]
    return rows, strange, found


def check_netlists(report, run, facts, state):
    for c in NEW.values():
        mine = without_head(mine_text(run, f"map/{c.short}/netlist.v"))
        theirs = without_head(run.text(c.netlist))
        differ = sum(a != b for a, b in zip(mine, theirs)) + abs(len(mine) - len(theirs))
        report.count(f"{c.name}: my mapping of its sources gives the netlist of the run, line for line",
                     max(len(mine), len(theirs)), differ)
        script = C.script_lines(run.text(f"{SCRIPTS}/{c.slug}.ys"))
        report.equal(f"{c.name}: the mapping script has its sources and the flow of E26",
                     yosys_script(c, f"{OUT}/{c.slug}_stat.txt", c.netlist), script)
    same, seen, longest = 0, 0, {}
    odd = {(n, r): one_odd_syndrome(t, r) for n, t in {**SIZED, 4: STAGE[4]}.items() for r in ODD}
    state["odd"] = odd
    apart = {key: sorted(set((p[:, 1] - p[:, 0]).tolist())) for key, (p, _) in odd.items()}
    report.equal("pairs of values of A with s1 = 0 and s3 not, and with s3 = 0 and s1 not: with 256 outputs 31, "
                 "97, 159 or 225 places apart, and 53, 75, 181 or 203; none with 16 and 4",
                 ["[31, 97, 159, 225]", "[53, 75, 181, 203]", *["[]"] * 4], [str(v) for v in apart.values()],
                 ", ".join(f"{len(p)} with {n} outputs and s{r} = 0" for (n, r), (p, _) in odd.items()))
    for n, t in SIZED.items():
        sets = facts["vectors"][n]
        s = np.concatenate(list(sets.values()))
        got = {}
        for c in (OLD[n], NEW[n]):
            rows, strange, _ = lines_of_decisions(mine_text(run, f"sim/decide_{c.short}/out.txt"), "V")
            model = decide(s, t, c.rule)
            wrong = strange + (int((rows[:, :6] != model).any(axis=1).sum()) if len(rows) == len(s) else len(s))
            state["G4"].append(wrong)
            got[c.rule] = rows
            report.count(f"{c.name}: the decision unit (RTL) decides my vectors as my rule {c.rule}", len(s),
                         wrong, "; ".join(f"{len(v)} {name}" for name, v in sets.items()) if c.rule == 7 else "")
        at_once = (s[:, 1] == 0) & (s[:, 3] == 0)
        if len(got[5]) == len(got[7]) == len(s):
            same += int((got[5][~at_once] != got[7][~at_once]).any(axis=1).sum())
            same += int((got[7][at_once, 6] != 2).sum())
            seen += len(s)
            longest[n] = [int(got[5][at_once & s.any(axis=1), 6].min()), int(got[5][at_once, 6].max())]
            zero0, zero2 = s[:, 0] == 0, s[:, 2] == 0
            before = [sorted(set(got[5][at_once & m, 6].tolist())) for m in
                      (zero0 & ~zero2, zero2 & ~zero0, ~zero0 & ~zero2)]
            report.equal(f"{OLD[n].name}: with s1 = s3 = 0 it rejected in DECIDE (s0 = 0), at the end of SEARCH "
                         f"(s2 = 0), of ROOTS or in VAL_CHECK, where it also corrected",
                         ["[14]", str([139 + n]), str([146 + n, 276 + n])], [str(v) for v in before], "cycles")
        chosen = facts["vectors"][n, "netlist"]
        rows, strange, _ = lines_of_decisions(mine_text(run, f"sim/syndromes_{NEW[n].short}/out.txt"), "V")
        wrong = strange + (int((rows[:, :6] != decide(s[chosen], t, 7)).any(axis=1).sum())
                           if len(rows) == len(chosen) else len(chosen))
        state["G4"].append(wrong)
        pairs = {tuple(v) for v in sets["every pair of equal values of A half a turn apart"].tolist()}
        equal = len(pairs & {tuple(v) for v in s[chosen].tolist()})
        report.count(f"{NEW[n].name}: the whole netlist decides these syndromes as my rule 7 (its counter of "
                     f"coefficients held)", len(chosen), wrong,
                     f"among them the {equal} equal pairs of A half a turn apart, every dead line, and the "
                     f"sets around the tests of s1 and s3, {sum(len(sets[name]) for name in WHOLE_SETS)}")
        for simulation in (RTL, ZERO, CELL):
            y, x = facts["outputs"][n, simulation]
            tag = f"{n}_{simulation.replace(' ', '_')}"
            rows, strange, _ = lines_of_decisions(
                mine_text(run, f"sim/outputs_{tag}/out.txt"), "C")
            model = decide((y @ t.weights.T - n * x) % Q, t, 7)
            wrong = strange + (int((rows[:, :6] != model).any(axis=1).sum()) if len(rows) == len(y) else len(y))
            state["G4"].append(wrong)
            report.count(f"{NEW[n].name}: complete outputs of my own, "
                         f"{'RTL' if simulation == RTL else 'netlist, ' + simulation}", len(y), wrong)
    report.count("old and new decision unit: the same line, cycles too, wherever s1 or s3 is not 0; 2 cycles "
                 "in the new one where both are 0", seen, same + int(seen == 0),
                 "in the old one " + ", ".join(f"{a} to {b} cycles with {n} points"
                                               for n, (a, b) in longest.items()))


def pins_above(text):
    """The pins above the transition limit and those above the capacitance limit of a timing report."""
    out, name = {"max slew": set(), "max capacitance": set()}, None
    for line in text.splitlines():
        name = line if line in out else name
        found = re.fullmatch(r"(\S+)\s+-?[\d.]+\s+-?[\d.]+\s+-?[\d.]+ \(VIOLATED\)", line)
        if found and name:
            out[name].add(found[1])
    return list(out.values())


def timing_of(typical, slow):
    clock = C.clock_net(typical)[0] * VDD ** 2 / CLOCK_NS
    return [C.worst(typical, "max"), C.worst(typical, "min"), *C.violators(typical), round(clock, 6),
            round(CLOCK_NS - C.worst(slow, "max"), 4)]


def check_implementation(report, run, state):
    mine, again, reports, pins, pins_again = [], [], [], [], []
    areas = {OLD[256].name: "synth/E26/out/checker4_gated_stat.txt",
             OLD[16].name: "synth/E26.2/out/checker4_16_points_stat.txt",
             **{c.name: f"{OUT}/{c.slug}_stat.txt" for c in NEW.values()}}
    for c in CIRCUITS.values():
        texts = [run.text(f"{OUT}/{c.slug}_{kind}.txt") for kind in ("timing", "timing_slow")]
        reports.append(timing_of(*texts))
        own = [mine_text(run, f"sta/{c.short}/{corner}.txt") for corner in ("typical", "slow")]
        again.append(timing_of(*own))
        pins.append([pins_above(text) for text in texts])
        pins_again.append([pins_above(text) for text in own])
        mine.append([c.name, c.netlist, C.stat_area(run.text(areas[c.name])), *map(float, reports[-1])])
        state["clock mW"][c.name] = C.clock_net(texts[0])[0] * VDD ** 2 / CLOCK_NS
    rows = table(run, run.path("implementation.csv"))
    theirs = [[r["design"], r["netlist"], *(number(v) for v in list(r.values())[2:])] for r in rows]
    report.equal("implementation.csv: area, slack, pins above the limits, clock net and the clock of the slow "
                 "corner, from the reports", mine, theirs)
    report.close("my timing of the four netlists, every port at the clock edge, against the reports", again,
                 reports, 1e-9)
    state["built"] = {m[0]: m[2:] for m in mine}
    slow = [v[1] for v in pins]
    state["pins"] = dict(zip(CIRCUITS, slow))
    report.equal("the pins above a limit in my timing are those of the reports, at both corners; none at the typical "
                 "one", [*(str([sorted(a) for a in corner]) for v in pins_again for corner in v), 0],
                 [*(str([sorted(a) for a in corner]) for v in pins for corner in v),
                  sum(len(a) for v in pins for a in v[0])],
                 "slow corner: " + "; ".join(f"{name}: {len(a)} above the transition limit, {len(b)} above that of the "
                                             f"load, {len(a | b)} different" for name, (a, b) in state["pins"].items()))
    before = [next(r for r in table(run, f"{folder}/implementation.csv") if r["design"] == name)
              for folder, name in ((E26_1, "checker4"), (E26_2, OLD[16].name))]
    report.equal("the pins of the old circuits at the slow corner are as many as in E26.1 and E26.2",
                 [[len(v) for v in state["pins"][OLD[n].name]] for n in (256, 16)],
                 [[int(r[f"max_{c}_violations_slow_corner"]) for c in ("transition", "capacitance")] for r in before])
    met = [(v[0] > 0) + (v[1] > 0) + (v[2] == 0) + (v[3] == 0) for v in reports]
    state["G5"] = all(m == 4 for m in met)
    report.count("G5: setup and hold met and no pin above a limit at the typical corner", 4 * len(met),
                 4 * len(met) - sum(met), f"least setup slack {min(v[0] for v in reports):.4f} ns, least hold "
                 f"slack {min(v[1] for v in reports):.4f} ns")


def sets_of(run, n):
    """The sets of the vectors of decisions.csv, name and size, and the syndromes that E26 and E26.2
    keep for the first of them."""
    if n == 256:
        names = run.text(f"{E26}/rtl/checker4_sets.txt").split("\n")
        names = [name for name in names if name]
        sets = [(name, sum(1 for _ in group)) for name, group in itertools.groupby(names)]
        words = C.words(run, f"{E26}/rtl/checker4_syndromes.hex")
        first = unpacked(words)
    else:
        sets = SETS_16
        y, x = (C.words(run, f"{E26_2}/rtl/decisions_4_all_{v}.hex").reshape(-1, w)
                for v, w in (("y", 16), ("x", 4)))
        first = (y @ STAGE[16].weights.T - 16 * x) % Q
    return sets, first


def check_vectors(report, run, facts, state):
    """The vectors of the run: E26's or E26.2's first, then the sets of the protocol."""
    state["sets"], state["decided"] = {}, {}
    for n, t in SIZED.items():
        words = C.words(run, run.path(f"rtl/decide_{NEW[n].slug}.hex"))
        s = unpacked(words)
        sets, first = sets_of(run, n)
        count = len(t.alphabet) * n // 2
        my_failed = facts["vectors"][n]["a dead input line that rule 5 repairs"]
        lines_ = min(LINE_VECTORS, len(my_failed))
        sizes = [count, 512, 512, 512, lines_]
        sets = sets + [(name, size) for (name, _), size in zip(NEW_SETS, sizes)]
        ends = np.cumsum([size for _, size in sets])
        state["sets"][n] = list(zip([name for name, _ in sets], ends - [size for _, size in sets], ends))
        report.equal(f"{n} points: both decision units take the same vectors, {'E26' if n == 256 else 'E26.2'}'s "
                     f"{len(first)} first, then those of the protocol", [first.tolist(), int(ends[-1]), 0],
                     [s[:len(first)].tolist(), len(s), int((words != C.words(
                         run, run.path(f"rtl/decide_{OLD[n].slug}.hex"))).sum())])
        five = decide(s, t, 5)
        parts = {name: (s[a:b], five[a:b]) for name, a, b in state["sets"][n]}
        rows = lambda v: {tuple(row) for row in v.tolist()}
        (every, _), (outside, _), (_, d3), (even, d4), (dead, d5) = (
            parts[name] for name, _ in NEW_SETS)
        wanted = rows(facts["vectors"][n]["every pair of equal values of A half a turn apart"])
        half = pow(2, -1, Q)
        squares = {int(z * z % Q) for z in t.z}
        bad = [len(rows(every) ^ wanted) + len(every) - count,
               int((~half_turn(outside) | t.in_a[outside[:, 0] * half % Q]).sum())
               + sum(int(b * pow(int(a), -1, Q) % Q) not in squares for a, b in outside[:, [0, 2]]),
               int(((d3[:, 1] != 2) | (d3[:, 4] - d3[:, 2] != n // 2) | (d3[:, 3] == d3[:, 5])).sum()),
               int((~half_turn(even) | (d4[:, 0] != REFUSED)).sum()),
               len(rows(dead) - rows(my_failed)) + int((d5[:, 1] != 2).sum())]
        report.count(f"{n} points: every pair of equal values of A half a turn apart once; the others of the "
                     f"kind of their set; failed lines among those that I count", sum(sizes), sum(bad),
                     f"{len(rows(dead))} different vectors of {len(rows(my_failed))} dead lines and inputs that "
                     f"rule 5 repairs")
        state["failed outside"] = state.get("failed outside", 0) + len(rows(dead) - rows(every))
        state["failed vectors"] = state.get("failed vectors", 0) + len(dead)
        state["decided"][n] = {5: five, 7: np.where(half_turn(s)[:, None], [REFUSED, 0, 0, 0, 0, 0], five)}


def one_zero_repaired(s, t):
    """The outputs with one of s_1 and s_3 at 0 and the other not, and those of them that rule 7 repairs."""
    k = (s[:, 1] == 0) != (s[:, 3] == 0)
    return np.array([k.sum(), (k & (decide(s, t, 7)[:, 0] == CORRECTED)).sum()])


def check_forgotten_tests(report, run, state):
    """What the vectors of the run would have shown of a circuit without the test of s_3 or of s_1."""
    mine, theirs, seen, odd = [], [], {}, {}
    for n, t in SIZED.items():
        s = unpacked(C.words(run, run.path(f"rtl/decide_{NEW[n].slug}.hex")))
        odd[n] = one_zero_repaired(s, t)
        for each in sorted(set(PER_SET.values())):
            y, x = (C.words(run, run.path(f"rtl/stream_{n}_{each}_{v}.hex")).reshape(-1, w)
                    for v, w in (("y", n), ("x", 4)))
            odd[n] = odd[n] + one_zero_repaired((y @ t.weights.T - n * x) % Q, t)
        right = state["decided"][n][7]
        for r in FORGOTTEN:
            model = without_a_test(s, t, r)
            rows, strange, _ = lines_of_decisions(mine_text(run, f"sim/without_s{r}_{n}/out.txt"), "V")
            mine.append([0, len(s), 0])
            theirs.append([strange, len(rows), int((rows[:, :6] != model[:len(rows)]).any(axis=1).sum())])
            seen[n, r] = int((model != right).any(axis=1).sum())
    state["forgotten"], state["one zero"] = seen, odd
    report.equal("a circuit without the test of s3 or of s1 on the vectors of the run (RTL): the verdicts that I "
                 "expect of it", mine, theirs, "verdicts that would differ from rule 7: " + "; ".join(
                     f"without s{r}, {n} points: {v}" for (n, r), v in seen.items()))
    report.count("the vectors of the run hold no repairable output with only one of s1 and s3 at 0",
                 sum(len(d[7]) for d in state["decided"].values()), int(sum(v[1] for v in odd.values())),
                 "; ".join(f"{n} points: {v[0]} with only one of them at 0, complete outputs included"
                           for n, v in odd.items()))
    report.count("the failed lines among the vectors of the run have the syndromes of equal pairs half a turn apart",
                 state["failed vectors"], state["failed outside"])


def decision_row(circuit, simulation, name, got, model):
    verdicts = [int((got[:, 0] == v).sum()) for v in (CLEAN, CORRECTED)]
    return [circuit, simulation, name, len(model), *verdicts, int((got[:, 1] == 2).sum()),
            int((got[:, 0] == REFUSED).sum()),
            int((got[:, :6] != model).any(axis=1).sum()) if len(got) == len(model) else len(model),
            int(got[:, 6].min()), int(got[:, 6].max())]


def check_decisions(report, run, state):
    mine, strange_all, foreign, taken = [], 0, 0, 0
    for n, t in SIZED.items():
        for c in (OLD[n], NEW[n]):
            got, strange, _ = lines_of_decisions(run.text(run.path(f"rtl/decide_{c.slug}.txt")), "V")
            strange_all += strange + abs(len(got) - state["sets"][n][-1][2])
            for name, a, b in state["sets"][n]:
                mine.append(decision_row(c.name, "decision unit, RTL", name, got[a:b],
                                         state["decided"][n][c.rule][a:b]))
        all_ = unpacked(C.words(run, run.path(f"rtl/decide_{NEW[n].slug}.hex")))
        for simulation, each in PER_SET.items():
            y, x = (C.words(run, run.path(f"rtl/stream_{n}_{each}_{v}.hex")).reshape(-1, w)
                    for v, w in (("y", n), ("x", 4)))
            s = (y @ t.weights.T - n * x) % Q
            model = decide(s, t, 7)
            name = f"rtl/{NEW[n].slug}_decisions_{simulation.replace(' ', '_')}.txt"
            got, strange, _ = lines_of_decisions(run.text(run.path(name)), "C")
            strange_all += strange + abs(len(got) - len(s))
            label = "complete outputs, " + ("RTL" if simulation == RTL else simulation)
            at = 0
            for name, a, b in state["sets"][n]:
                size = min(each, b - a)
                own = {tuple(v) for v in all_[a:b].tolist()}
                foreign += sum(tuple(v) not in own for v in s[at:at + size].tolist())
                mine.append(decision_row(NEW[n].name, label, name, got[at:at + size], model[at:at + size]))
                at += size
            taken += at
            strange_all += abs(at - len(s))
    rows = table(run, run.path("decisions.csv"))
    report.equal("decisions.csv from the lines of the simulations and my decisions: verdicts, mismatches, "
                 "cycles", [[str(v) for v in row] for row in mine], [list(r.values()) for r in rows],
                 f"{sum(row[3] for row in mine)} decisions")
    report.count("the complete outputs have the syndromes of vectors of their set, every output one line", taken,
                 foreign + strange_all)
    wrong = sum(row[8] for row in mine)
    state["G4"].append(wrong + strange_all)
    state["decisions"] = mine
    report.count("G4: no mismatch in the lines of the run nor in my own simulations of both circuits",
                 sum(row[3] for row in mine), sum(state["G4"]))


# ---- F: energy.csv, my windows --------------------------------------------------------------------

GROUPS = ["power_mW", "sequential_mW", "combinational_mW", "clock_mW"]


def window_lines(run, circuit, k, text):
    """Verdicts of a window that are not those of the rule, or not eight or nine; its cycles."""
    _, files, period = WINDOWS[circuit.points][k]
    t, n = circuit.transform, circuit.points
    key = run.path(f"rtl/{files}_y.hex"), f"decided {circuit.rule}"
    if key not in run.memo:
        y = C.words(run, key[0]).reshape(-1, n)
        x = C.words(run, run.path(f"rtl/{files}_x.hex")).reshape(-1, 4)
        run.memo[key] = decide((y @ t.weights.T - n * x) % Q, t, circuit.rule)
    model = run.memo[key]
    got, strange, found = lines_of_decisions(text, "C")
    wrong = int((got[:, :6] != model[:len(got)]).any(axis=1).sum())
    cycles = C.first(found["W"])
    # at the cadence of the array the verdicts of outputs 0 to 8 are printed; back to back that of
    # the last output may come with the edge that ends the window
    whole = (8, 9) if period != n + 1 else (7, 8)
    if period != n + 1:
        strange += int(cycles != 8 * period)
    return wrong, strange + int(len(got) not in whole or len(model) != 10), cycles


def kinds_of_windows(report, run):
    """Every window holds errors of the kind of its name, as its syndromes show it."""
    bad, seen = [], 0
    for n, t in SIZED.items():
        for name, files, _ in WINDOWS[n]:
            y = C.words(run, run.path(f"rtl/{files}_y.hex")).reshape(-1, n)
            x = C.words(run, run.path(f"rtl/{files}_x.hex")).reshape(-1, 4)
            s = (y @ t.weights.T - n * x) % Q
            d = decide(s, t, 5)
            equal = (d[:, 3] == d[:, 5]) & (d[:, 4] - d[:, 2] == n // 2)
            _, _, pairs = explain(s, t)
            good = {"no error": d[:, 0] == CLEAN, "one wrong": d[:, 1] == 1,
                    "a pair that": (d[:, 1] == 2) & (s[:, 0] == 0),
                    "two wrong coefficients, v": (d[:, 1] == 2) & ~equal,
                    "two wrong coefficients of": (d[:, 0] == REFUSED) & (len(pairs) == len(s)),
                    "three": d[:, 0] == REFUSED, "eight": d[:, 0] == REFUSED, "equal": (d[:, 1] == 2) & equal}
            holds = next(v for key, v in good.items() if name.startswith(key))
            seen += len(y)
            if len(y) != 10 or not np.all(holds):
                bad.append(files)
    report.count("the windows: ten outputs of the kind of their name; ten pairs of equal values of A half a "
                 "turn apart in the new ones", seen, len(bad), ", ".join(bad))
    sources = {**{f"power_4_{k}_{v}.hex": E26 for k in (0, 1, 2, 4, 5, 6) for v in "xy"},
               **{f"window_4_{k}_{v}.hex": E26_2 for k in range(6) for v in "xy"}}
    report.count("the windows of E26 and E26.2: the same files", len(sources),
                 sum(run.text(run.path(f"rtl/{name}")) != run.text(f"{folder}/rtl/{name}")
                     for name, folder in sources.items()))


def check_energy(report, run, facts, state):
    report.say("F. energy.csv, my windows")
    kinds_of_windows(report, run)
    rows = table(run, run.path("energy.csv"))
    places = [(c, k, s) for c in CIRCUITS.values() for k in range(len(WINDOWS[c.points])) for s in SIMULATIONS]
    report.equal("energy.csv: every window of the four circuits in both simulations",
                 [[c.name, s, WINDOWS[c.points][k][0]] for c, k, s in places],
                 [[r["design"], r["simulation"], r["window"]] for r in rows])
    by = {(r["design"], r["window"], r["simulation"]): r for r in rows}
    power_mine, power_theirs, frame, energies, theirs, exact = [], [], [], [], [], {}
    for c, k, simulation in places:
        name, _, period = WINDOWS[c.points][k]
        row = by.get((c.name, name, simulation), {})
        power_ = C.power_of(run.text(report_of(c, k, simulation)))
        clock = state["clock mW"][c.name]
        power_mine.append([*power_, clock])
        power_theirs.append([number(row.get(g)) for g in GROUPS + ["clock_pin_net_mW"]])
        text = run.text(run.path(f"rtl/{window_name(c, k, simulation)}.txt"))
        wrong, strange, cycles = window_lines(run, c, k, text)
        state["G4"].append(wrong + strange)
        frame.append([[str(period), "8", str(cycles), str(wrong)],
                      [row.get(v) for v in ("period_cycles", "count", "cycles", "mismatches")]])
        exact[c.name, name, simulation] = C.energy_of(power_[0], clock, cycles)
        energies.append([exact[c.name, name, simulation], number(row.get("energy_nJ")) / 8])
        theirs.append([number(row.get("energy_nJ")), number(row.get("energy_each_nJ"))])
        state["energy"][c.name, k, simulation] = number(row.get("energy_each_nJ"))
    report.close("energy.csv: total, sequential, combinational and clock power of the reports, the clock net "
                 "from the input pin (mW)", power_mine, power_theirs, 0.5e-6 + 1e-9)
    report.equal("energy.csv: cycles between two outputs, 8 outputs, cycles and mismatches as the lines give "
                 "them; 8 verdicts in every window", [f[0] for f in frame], [f[1] for f in frame],
                 f"{sum(state['G4'])} lines or verdicts are strange")
    report.close("energy.csv: energy = (power + clock net) x cycles x 10 ns, and an eighth of it (nJ)", energies,
                 theirs, [0.5e-4 + 1e-9, 0.6e-5 + 1e-9])
    olds, ratios, given = [], [], []
    for c, k, simulation in places:
        name = WINDOWS[c.points][k][0]
        row = by.get((c.name, name, simulation), {})
        old = by.get((OLD[c.points].name, name, simulation), {})
        olds.append([number(old.get("energy_each_nJ")), number(row.get("energy_each_nJ"))
                     / number(old.get("energy_each_nJ"))])
        given.append([number(row.get("circuit_with_rule_5_nJ")), number(row.get("over_rule_5"))])
        ratios.append(olds[-1][1])
    report.close("energy.csv: the energy of the circuit with rule 5 in the same window, and the ratio to it", olds,
                 given, [1e-9, 0.5e-4 + 2e-6])
    state["ratio"] = {(c.name, k, s): r for (c, k, s), r in zip(places, ratios)}
    # R4: the circuits of E26 and E26.2 in their own windows
    before = {(OLD[256].name, r["window"], r["simulation"]): number(r["energy_per_transform_nJ"])
              for r in table(run, f"{E26_1}/energy.csv") if r["design"] == "checker4" and r["inputs"] == "edge"
              and r["input_delay_ns"] in ("1.0", "0.35")}
    before.update({(OLD[16].name, r["window"], r["simulation"]): number(r["energy_each_nJ"])
                   for r in table(run, f"{E26_2}/energy.csv") if r["design"] == OLD[16].name})
    keys = [key for key in before if key in by]
    differ = report.close("R4: the old circuits take the energies of E26.1 and E26.2 again (nJ)",
                          [before[key] for key in keys], [number(by[key]["energy_each_nJ"]) for key in keys],
                          [0.51e-4 if key[0] == OLD[256].name else 1.01e-5 for key in keys],
                          f"{len(keys)} windows")
    state["R4"] = not differ and len(keys) == 2 * (9 + 6)
    lines_, power_mine, power_theirs, energies, theirs = [], [], [], [], []
    for name, k, simulation in facts["windows"]:
        c = CIRCUITS[name]
        own = f"sim/window_{c.short}_{k}_{simulation[:4]}"
        text = mine_text(run, f"{own}/out.txt")
        if C.result_lines(text) != C.result_lines(run.text(run.path(f"rtl/{window_name(c, k, simulation)}.txt"))) \
                or not text:
            lines_.append(own)
        row = by.get((name, WINDOWS[c.points][k][0], simulation), {})
        power_mine.append(C.power_of(mine_text(run, f"{own}/power.txt")))
        power_theirs.append([number(row.get(g)) for g in GROUPS])
        energies.append(C.energy_of(power_mine[-1][0], state["clock mW"][name],
                                    window_lines(run, c, k, text)[2]) / 8)
        theirs.append(number(row.get("energy_each_nJ")))
    report.count("my simulations of windows, with my delays: the lines that the run kept", len(facts["windows"]),
                 len(lines_), ", ".join(lines_[:3]))
    report.close("my power of these windows against energy.csv (mW)", power_mine, power_theirs, 0.5e-6 + 1e-9)
    report.close("my energy of these windows against energy.csv (nJ)", energies, theirs, 1.2e-5,
                 f"{len(energies)} windows, from the netlists on")
    body = [[c, k, s] for c, k, s in places]
    differ = 0
    for c, k, simulation in body:
        script = C.script_lines(run.text(power_script(c, k, simulation)))
        head = C.sta_head(C.TYPICAL, c.netlist, "checker4_top", CLOCK_NS)
        differ += int(script[:len(head)] != head or script[-1] != "report_power -digits 6"
                      or not script[-2].startswith("read_vcd -scope tb_stream4_edge/DUT ")
                      or not script[-2].endswith(f"/{window_name(c, k, simulation)}.vcd"))
    report.count("the power scripts: library, netlist, clock of 10 ns, the activity of their window", len(body),
                 differ)


# ---- G: system.csv --------------------------------------------------------------------------------

def check_system(report, run, state):
    """A transform in two stages of 16 points: 32 checks, 64 buffers of 16 words and the unit that
    computes a rejected sub-transform again, as E26.2 adds them up. What four references repair beyond
    three is a pair. A pair that rule 7 gives up is a rejection: the check takes the energy of the
    window of equal values half a turn apart, its buffer holds no repair, and it is computed again."""
    report.say("G. system.csv")
    e26_2 = {(r["design"], r["window"], r["simulation"]): number(r["energy_each_nJ"])
             for r in table(run, f"{E26_2}/energy.csv")}
    unit = {s: [e26_2["recomputation, 16 points", w, s] for w in ("one after the other", "one every 275 cycles")]
            for s in SIMULATIONS}
    hold = {s: [e26_2["buffer, 16 words", f"{w}, 275 cycles", s] for w in ("0 repairs", "1 repair", "2 repairs")]
            for s in SIMULATIONS}
    outcome = {}
    for r in table(run, f"{RUNS['E29_RUN']}/system.csv"):
        if r["radix"] == "16" and r["scheme"][1:].startswith(" references"):
            outcome[r["device"], r["calibration"], r["time"], r["scheme"][0]] = [
                number(r[f"{c}_per_transform"]) for c in ("repaired", "recomputed")]
    old_rows = {(r["device"], r["calibration"], r["time"]): r for r in table(run, f"{E26_2}/system.csv")
                if r["references"] == "4" and r["way"] == "repair by division"}

    def protection(name, one, two, lost, rejected, s):
        clean, single, _, pair, _, eight, equal = (state["energy"][name, k, s] for k in range(7))
        check = (32 * clean + one * (single - clean) + (two - lost) * (pair - clean)
                 + rejected * (eight - clean) + lost * (equal - clean))
        buffers = 64 * hold[s][0] + one * (hold[s][1] - hold[s][0]) + (two - lost) * (hold[s][2] - hold[s][0])
        again = rejected + lost
        waiting = (unit[s][1] - unit[s][0]) / (STAGE_PERIOD - AGAIN)
        return check + buffers + again * unit[s][0] + (32 * STAGE_PERIOD - again * AGAIN) * waiting
    mine, state["system"] = [], {}
    for device, calibration, time in itertools.product(DEVICES, CALIBRATIONS, TIMES):
        case = device, calibration, time
        one, (repaired, rejected) = outcome[*case, "3"][0], outcome[*case, "4"]
        lost = state["staged"][16, *case][17] / (SYSTEMS * STAGED_BATCH)
        two = repaired - one
        costs = [protection(name, one, two, x, rejected, s) for s in SIMULATIONS
                 for name, x in ((OLD[16].name, 0.0), (NEW[16].name, lost))]
        mine.append([two, lost, *costs])
        state["system"][case] = [two, lost, *costs]
    rows = table(run, run.path("system.csv"))
    report.equal("system.csv: the 30 cases of E29 with 16 points, the array of E10.1 (380.6 nJ)",
                 [[*case, "380.6"] for case in state["system"]],
                 [[r["device"], r["calibration"], r["time"], r["array_nJ"]] for r in rows])
    columns = ["pairs_repaired_by_rule_5", "given_up_by_rule_7", "rule_5_nJ", "rule_7_nJ",
               "rule_5_nJ_cell_delays", "rule_7_nJ_cell_delays"]
    limits = [[5e-4 * m[0] + 1.1e-4, 5e-4 * m[1] + 1e-9, *[0.6e-3] * 4] for m in mine]
    report.close("system.csv: pairs and pairs given up per transform, the protection with rule 5 and with rule 7 "
                 "in both simulations (nJ)", mine, [[number(r[c]) for c in columns] for r in rows], limits)
    differ = report.close("R5: the protection with rule 5 is that of E26.2 (four references, a repair by "
                          "division)", [[number(old_rows[case][c]) for c in ("protection_nJ",
                                                                             "protection_nJ_cell_delays")]
                                        for case in state["system"]],
                          [[number(r["rule_5_nJ"]), number(r["rule_5_nJ_cell_delays"])] for r in rows], 1.01e-3)
    state["R5"] = not differ
    # the difference of the two rules: the netlists themselves, and what the pairs given up add
    parts, state["parts"] = [], {}
    big = {r["simulation"]: number(r["energy_per_transform_nJ"]) for r in table(run, f"{E26_1}/energy.csv")
           if r["design"] == "ntt" and r["window"] == C.BACK_TO_BACK and r["inputs"] == "edge"}
    state["again"] = {16: [unit[s][0] for s in SIMULATIONS], 256: [big[s] for s in SIMULATIONS]}
    for k, s in enumerate(SIMULATIONS):
        clean, pair, equal = (state["energy"][NEW[16].name, n, s] for n in (0, 3, 6))
        own = [m[1] * (equal - pair - hold[s][2] + hold[s][0] + unit[s][0]
                       - AGAIN * (unit[s][1] - unit[s][0]) / (STAGE_PERIOD - AGAIN)) for m in mine]
        state["parts"][s] = [(m[2 * k + 3] - m[2 * k + 2], v) for m, v in zip(mine, own)]
        parts.append(f"{min(own):+.3f} to {max(own) + 0.0:+.3f} nJ ({s})")
        state["given up, nJ", s] = min(own), max(own)
    report.say("    what the pairs given up change by themselves, a repair by division being dearer than a "
               f"rejection with its recomputation: {', '.join(parts)}; the rest is the two netlists")


# ---- H: log and gates -----------------------------------------------------------------------------

GATES = ["G1", "G2", "G3", "G4", "G5", "R4", "R5", "R6", "R0", "R1", "R2", "R3"]


def check_log(report, run, stored, state):
    report.say("H. log and gates")
    lines_ = [re.sub(r"^\[[^\]]*\] ?", "", line) for line in run.text(log_name(run)).split("\n")]
    bad, seen = [], 0
    for name in TABLES:
        rows = [[re.sub(r"\s+", " ", v) for v in r.values()] for r in table(run, run.path(f"{name}.csv"))]
        at = [k for k, line in enumerate(lines_) if line.strip() == name]
        shown = [re.split(r"  +", line.strip()) for line in lines_[at[0] + 2:at[0] + 2 + len(rows)]] if at else []
        seen += sum(map(len, rows))
        same = len(shown) == len(rows) and all(a == b or same_numbers(a, b) for a, b in zip(shown, rows))
        bad += [] if same else [name]
    report.count("log: the eight tables as in their files", seen, len(bad), ", ".join(bad))
    report.equal("log: ends with done", ["done"], [line for line in lines_ if line.strip()][-1:])
    logged = {name: value == "PASS" for line in lines_
              for name, value in re.findall(r"^([GR]\d_\w+): (PASS|FAIL)$", line)}
    gates = stored["gates"]
    mine = {"G1": state["G1"], "G2": state["G2"], "G3": state["G3 passed"], "G4": not any(state["G4"]),
            **{name: state[name] for name in GATES[4:]}}
    for short in GATES:
        name = next((v for v in gates if v.startswith(f"{short}_")), short)
        report.equal(f"{name}: this check, the log and config.json", [True] * 3,
                     [bool(mine[short]), logged.get(name), gates.get(name)])
    report.equal("log and config.json: these twelve gates and no other", sorted(GATES),
                 sorted({name.split("_")[0] for name in [*gates, *logged]}))
    return mine


def same_numbers(a, b):
    """Two rows of a table that print the same numbers in another number of digits."""
    def near(x, y):
        try:
            return abs(float(x) - float(y)) <= 1e-5 * max(abs(float(x)), 1e-30) or float(x) == float(y)
        except ValueError:
            return x == y
    return len(a) == len(b) and all(near(x, y) for x, y in zip(a, b))


# ---- I: Record (R4 in the other protocols) --------------------------------------------------------------------

FIGURE = r"(\d[\d ]*(?:\.\d+)?)"                 # a number, its thousands apart
# numbers of names, not of results
NAMES = re.compile(r"`[^`]*`|[Rr]ules? [57](?: and rule [57])?|\b[34] refs|2\^m|h\^j|g\^\(j - r\)|n/2 \|A\||"
                   r"s1 = s3 = 0|all syndromes 0|s[13] = 0|at 0\b|that are 0\b|alone not 0")


def named(text):
    """The pattern of a cell of the Record with every number of it in a group, and these numbers."""
    parts = re.split(r"(\d+)", text)
    return ("".join(f"({part})" if part.isdigit() else re.escape(part) for part in parts),
            [part for part in parts if part.isdigit()])


def silent_by_cosets(t, references):
    """The lines open behind an output that some references miss because the outputs behind the break,
    in bit-reversed order, are whole cosets of the group of order 2^m, 2^m the largest power of 2 in the
    place p of the break: the sum of g^(j - r) over them is 0 unless 2^m divides j - r."""
    return sum(all((j - r) % (p & -p) for r in range(references)) for p in range(1, t.n) for j in range(t.n))


def check_record(report, run, gates, state, facts):
    report.say("I. Record")
    text = run.text(PROTOCOL)
    record = text.split("## Record", 1)[1] if "## Record" in text else ""
    if f"`{run.name}`" not in record:
        report.count("Record: not written for this run yet, not checked", 0, 0, may_be_empty=True)
        return
    # the line on this check is written after it
    own = re.search(r"^- \*\*The independent check\*\* \(R3 and R4 in the other protocols; .*$", record, re.M)
    body = record if not own else record[:own.start()] + " " * len(own[0]) + record[own.end():]
    r = C.Record(report, body)
    times = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d):(\d\d):\d\d [A-Z]+\]", run.text(log_name(run)), re.M)
    r.numbers("the run, the first and the last line of its log, the gates",
              r"Run `([^`]+)` \((\d\d):(\d\d) to (\d\d):(\d\d) JST\).*? G1 to G5 and R0 to R6 (PASS|FAIL)\.",
              [run.name, *map(int, times[0]), *map(int, times[-1]), "PASS" if all(gates.values()) else "FAIL"])
    record_counts(r, state, facts)
    record_transforms(r, state)
    record_circuits(r, state)
    record_vectors(r, state, facts)
    plain = NAMES.sub(lambda m: " " * len(m[0]), body)
    numbers = list(C.NUMBER.finditer(plain))
    left = [plain[max(0, m.start() - 20):m.end() + 12].replace("\n", " ") for m in numbers
            if not any(a <= m.start() and m.end() <= b for a, b in r.taken)]
    report.count("Record: every number is checked by an item", len(numbers), len(left), "; ".join(left[:8]))
    says = own and re.search(r"`independent_check\.txt`\): PASS on every item\.$", own[0])
    report.equal("Record: the line on the independent check says what it finds", [not report.failed], [bool(says)],
                 f"{len(report.failed)} items before this one fail")


def record_counts(r, state, facts):
    for name in T:
        head, inside = named(name)
        lost, total = state["given up"][name]
        r.numbers(f"pairs given up, {name}", rf"\| {head} \| {FIGURE} \| {FIGURE} \| (\S+) \|",
                  [*inside, lost, total, f"{lost / total:.4g}"])
    r.sentence("equal values at opposite locators, n/2 |A| where the factors are constant, none for the three "
               "inverses with factors h^j", "the three inverses with column factors h^j give up none",
               gates_hold(state, "G1") and sum(not t.constant for t in T.values()) == 3)
    lines = state["lines"]
    for name in T:
        head, inside = named(name)
        some = [sum(lines[name, line][c] for line in LINES[:2]) for c in LINE_COLUMNS]
        some = dict(zip(LINE_COLUMNS, some))
        whole, one = lines[name, LINES[3]], lines[name, LINES[4]]
        r.numbers(f"failures of an input line, {name}",
                  rf"\| {head} \| {FIGURE} \| (\d+) \| (\d+) \({FIGURE}\) \| (\d+)" + rf" \| {FIGURE}" * 10
                  + r" \|",
                  [*inside, some["failures"], some["three_wrong_repair"], some["rule_5_wrong_repair"],
                   some["rule_5_wrong_repair_values"], some["rule_7_wrong_repair"],
                   *(whole[c] for c in ("failures", "three_silent", "four_silent", "three_wrong_repair",
                                        "rule_5_wrong_repair", "rule_7_wrong_repair")),
                   *(one[c] for c in ("failures", "three_wrong_repair", "rule_5_wrong_repair",
                                      "rule_7_wrong_repair"))])
    total = lambda c: sum(lines[name, line][c] for name in T for line in LINES[:2])
    dead = state["dead"]
    kem, dsa = "ML-KEM, each half", "ML-DSA"
    r.numbers("wrong repairs of the lines that are dead in some slices, how many different ones; none by rule 7",
              r"Rule 5 repairs (\d+) of the failures of lines that are dead in some slices wrongly in the (twelve) rows "
              r"\((\d+) different: the two orders of ML-KEM and of ML-DSA hold (\d+) and (\d+) twice\), all on lines of "
              r"even inputs, all as equal values half a turn apart, rule 7 (none) in any of the (twelve) checks",
              [total("rule_5_wrong_repair") if total("rule_5_wrong_repair") == total("half_turn") == dead["all"]
               and not dead["odd"] else np.nan, "twelve" if len(T) == 12 else "?",
               dead["all"] - sum(dead["twice"].values()), dead["twice"][kem], dead["twice"][dsa],
               "none" if total("rule_7_wrong_repair") == 0 else "some", "twelve"])
    even = [facts["exact"][name][f"even_{k}"].tolist() for name, t in T.items() if t.constant for k in range(3)]
    r.sentence("certain for the even inputs where the column factors are constant",
               "this is certain for the lines of the even inputs, which give s1 = s3 = 0 whatever slices fail",
               all(a == b > 0 for a, b in even))
    three = {name: sum(lines[name, line]["three_wrong_repair"] for line in LINES[:2]) for name in T}
    small = STAGE[4].name
    r.numbers("the wrong repairs of three references at these lines",
              r"Three references repair (two) of these (?:lines|failures) wrongly for the negacyclic transform "
              r"and (\d+) for the stage of (\d+) points",
              ["two" if three["negacyclic"] == 2 and sum(three.values()) == 2 + three[small] else "?",
               three[small], 4])
    one = np.array([facts["exact"][small][f"rightly_{k}"].tolist() for k in (0, 1)])
    few, single, pairs, most, single7, pairs7, equal = (int(v) for v in [*one[:, :3].sum(axis=0), one[:, 3].max(),
                                                                         *one[:, 4:].sum(axis=0)])
    r.numbers("the right repairs of dead lines at 4 points",
              rf"At (\d) points {FIGURE} of the {FIGURE} leave one or two wrong outputs\. Rule 5 repairs {FIGURE} of "
              rf"them rightly for at least one value of the input: the (\d+) with one wrong output for every value, "
              rf"{FIGURE} pairs for at most (\d+) of the {FIGURE} values\. Rule 7 repairs (\d+), the (\d+) and (\d+) "
              rf"pairs; the other {FIGURE} pairs are true errors of equal values half a turn apart\.",
              [4, few, sum(lines[small, line]["failures"] for line in LINES[:2]), single + pairs, single, pairs, most,
               Q - 1, single7 + pairs7, single7, pairs7, equal if equal == pairs - pairs7 else np.nan])
    r.sentence("no wrong repair at 4 points by either rule", "Neither repairs one wrongly, since the four references are "
               "the four inputs and determine the error: there rule 7 gains nothing and loses these repairs",
               sum(lines[small, line][c] for line in LINES for c in ("rule_5_wrong_repair",
                                                                     "rule_7_wrong_repair")) == 0 < equal)
    seen = {name: lines[name, LINES[2]] for name in T}
    r.numbers("a dead line is seen by its own reference only", r"the references of the inputs (\d) to (\d) see "
              r"their own line, no reference sees another",
              [0, 3] if all(v["rule_7_wrong_repair"] == v["rule_5_wrong_repair"] == 0 for v in seen.values())
              else [np.nan, np.nan])
    natural = ", outputs in natural order"
    at = lambda name, c: lines[name, LINES[3]][c]
    r.numbers("open lines in the order of the standards: missed by three and four references, wrong repairs",
              rf"three references miss {FIGURE} of {FIGURE} such failures of one half of ML-KEM and {FIGURE} of "
              rf"{FIGURE} of ML-DSA for every value of the input, four references {FIGURE} and {FIGURE}, and rule "
              rf"7 repairs {FIGURE} and {FIGURE} wrongly",
              [at(kem, "three_silent"), at(kem, "failures"), at(dsa, "three_silent"), at(dsa, "failures"),
               at(kem, "four_silent"), at(dsa, "four_silent"), at(kem, "rule_7_wrong_repair"),
               at(dsa, "rule_7_wrong_repair")])
    r.numbers("the same in natural order", rf"in natural order (none) is missed, and rule 7 repairs {FIGURE} and "
              rf"{FIGURE} wrongly",
              ["none" if not any(at(name + natural, c) for name in (kem, dsa) for c in ("three_silent",
                                                                                      "four_silent")) else "?",
               at(kem + natural, "rule_7_wrong_repair"), at(dsa + natural, "rule_7_wrong_repair")])
    cosets = [silent_by_cosets(T[name], n) for name in (kem, dsa) for n in (3, 4)]
    r.numbers("the reason: whole cosets behind the break explain every missed failure",
              r"over which g\^\(j - r\) sums to (0) unless 2\^m divides j - r",
              [0 if cosets == [at(name, c) for name in (kem, dsa) for c in ("three_silent", "four_silent")]
               else np.nan])
    r.numbers("the wrong repairs beside whole cosets",
              rf"which rule 5 repairs: {FIGURE} and {FIGURE} failures as one error and as many as a pair of "
              r"neighbours of the bit-reversed order, half a turn apart; half of these pairs have equal values, "
              r"which rule 7 rejects", [state["beside", name] for name in (kem, dsa)])
    first = {name: int(facts["exact"][name]["first_3"]) for name in T}
    r.sentence("a line open right behind its first output is repaired to the transform of another input by rule 7",
               "a line that is open right behind its first output, which leaves one wrong output of the transform "
               "of another input", all(first[name] == T[name].n - 4 for name in T))
    r.sentence("nor does it see a line that is dead in every slice", "nor against a line that is dead in every "
               "slice", all(int(facts["exact"][name]["missed_2"]) == T[name].n - 4 for name in T))


def gates_hold(state, *names):
    return all(state[name] for name in names)


def record_transforms(r, state):
    rows = [row for row in state["transforms"].values() if row[2] == "all"]
    for row in rows:
        head, inside = named(row[1])
        r.numbers(f"{row[0]}, {row[1]}",
                  rf"\| {row[0]} \| {head} \| {FIGURE} \| {FIGURE} \| (\d+) \| ([\d.]+) \| ([\d.]+) \| ([\d.]+) \|",
                  [*inside, row[4], row[14], row[15], row[16], row[17], row[18]])
    r.numbers("the wrong outputs of all rows", rf"Neither rule delivers one of the {FIGURE} wrong outputs, and no "
              r"right one is rejected", [sum(row[4] for row in rows) if state["G3 passed"] else np.nan])
    r.numbers("what rule 7 gives up of the repairs of rule 5", r"Rule 7 gives up at most ([\d.]+) % of the outputs "
              r"that rule 5 repairs", [max(100 * row[15] / row[5] for row in rows)])
    small = [q for q in (7681, 3329)]
    names = {"7681": "cyclic", "ML-KEM": "ML-KEM, each half", "ML-DSA": "ML-DSA"}
    over = {row[1] if row[0] == "E28" else "E27": row[15] / (row[14] * state["share"][names[row[1].split(",")[0]]])
            for row in rows if not row[1].startswith("ML-DSA")}
    uniform = [v for name, v in over.items() if "CBD" not in name]
    small_ = [v for name, v in over.items() if "CBD" in name]
    r.numbers("the pairs given up against even places and values",
              r"With uniform inputs mod (7681) and mod (3329) the number is ([\d.]+) to ([\d.]+) times that of even "
              r"places and values, with the small coefficients of the centred binomial laws ([\d.]+) to ([\d.]+) "
              r"times, at most ([\d.]+) % of the pairs",
              [*map(str, small), min(uniform), max(uniform), min(small_), max(small_),
               max(100 * row[15] / row[14] for row in rows)])
    # the alphabet of a sign split of CBD(2) or CBD(3): two digits, exponents 2 s + d with d = 0, 1
    own = {}
    for row in rows:
        if "CBD" in row[1] and "sign" in row[1]:
            t = T[names[row[1].split(",")[0]]]
            own[row[1]] = 2 * 2 * t.count, row[15] / (row[14] / ((t.n - 1) * 4 * t.count))
    sizes, full = sorted({v[0] for v in own.values()}, reverse=True), [over[name] for name in own]
    r.numbers("the same with the alphabet of the case for a sign split, and with the full one",
              r"In a sign split these laws have (\d+) values \((7681)\) and (\d+) \(ML-KEM\); with (?:that share|the "
              r"share of these values) the pairs given up are ([\d.]+) to ([\d.]+) times the expected number, against "
              r"([\d.]+) to ([\d.]+) times with the full alphabet",
              [sizes[0], "7681", sizes[1], min(v[1] for v in own.values()), max(v[1] for v in own.values()), min(full),
               max(full)])
    r.report.say("    against even places and the values of the alphabet of its own digits: " + "; ".join(
        f"{name} {ratio:.2f} ({size} values)" for name, (size, ratio) in own.items()))
    record_stages(r, state)


def record_stages(r, state):
    staged = state["staged"]
    sums = {n: [sum(m[c] for key, m in staged.items() if key[0] == n) for c in (16, 5, 17)] for n in (16, 4)}
    one = staged[4, "pcmlike", CALIBRATIONS[0], "1 year"]
    systems = state["given up by a system"][6 + 4]                # radix 4, pcmlike, population
    (lost, total), small = (state["given up"][STAGE[n].name] for n in (16, 4))
    r.numbers("the stages: pairs repaired, sub-transforms and pairs given up with 16 and with 4 points",
              rf"\((?:`staged\.csv`), (\d+) cases\): of {FIGURE} pairs that rule 5 repairs in {FIGURE} sub-transforms "
              rf"of (\d+) points rule 7 gives up {FIGURE} \(([\d.]+) %, against ([\d.]+) % of all pairs\), of "
              rf"{FIGURE} in {FIGURE} sub-transforms of (\d+) points {FIGURE} "
              r"\(([\d.]+) %, against ([\d.]+) %\)[;.]",
              [len(staged), sums[16][0], sums[16][1], 16, sums[16][2], 100 * sums[16][2] / sums[16][0],
               100 * lost / total, sums[4][0], sums[4][1], 4, sums[4][2], 100 * sums[4][2] / sums[4][0],
               100 * small[0] / small[1]])
    top = int(systems[:, 4].max())
    k = int(systems[:, 4].argmax())
    pairs = int(state["pairs of a system"][6 + 4][k, 4])
    r.numbers("the system with most of them", rf"{FIGURE} of these come from one of the (\d+) systems of `pcmlike` with "
              rf"the calibration of the population after one year, where rule 5 repairs {FIGURE} pairs \(instance (\d+); "
              rf"{FIGURE} in all (\d+)\)", [top, SYSTEMS, pairs, k, one[16], SYSTEMS])
    if "in the same slice and by the same level" in r.text:
        r.numbers("the two lines of that system", r"there the output lines (\d) and (\d) of one array decide wrongly for "
                  r"the same input patterns, in the same slice and by the same level, so their errors are equal",
                  [0, 2] if state["same lines"] else [np.nan, np.nan])
    else:
        r.numbers("the two lines of that system", r"two lines that decide wrongly for the same input pattern give equal "
                  r"errors at outputs k and k \+ (\d) \(E29\)", [2 if state["same lines"] else np.nan])
    r.numbers("every pair given up in the stages is a right repair of rule 5, no repair with 4 points is wrong",
              r"All of them are right repairs of rule 5; at (\d) points rule 7 only adds recomputations",
              [4 if not any(m[10] for m in staged.values()) else np.nan])
    r.report.say(f"    the pairs given up in that case by system: {top} in one of its {SYSTEMS} systems, "
                 f"{int(systems[:, 4].sum()) - top} in the others")
    r.numbers("the transforms with a recomputation", r"the share of transforms with a recomputation grows by at most "
              r"([\d.]+), and every transform comes out right with either rule",
              [state["growth"] if state["G3 passed"] else np.nan])


def record_circuits(r, state):
    b = state["built"]
    order = [OLD[256], NEW[256], OLD[16], NEW[16]]
    r.numbers("the areas", rf"{FIGURE} and {FIGURE} um2 with rule 5 and rule 7 for (\d+) points, {FIGURE} and "
              rf"{FIGURE} um2 for (\d+)[.]",
              [b[order[0].name][0], b[order[1].name][0], 256, b[order[2].name][0], b[order[3].name][0], 16])
    r.numbers("setup slack and the clock at the slow corner, with rule 7 and with rule 5",
              r"With rule 7 the setup slack at (\d+) ns is ([\d.]+) ns for (\d+) points and ([\d.]+) ns for (\d+) "
              r"\(rule 5: ([\d.]+) and ([\d.]+)\), and the slow corner needs ([\d.]+) and ([\d.]+) ns \(rule 5: "
              r"([\d.]+) and ([\d.]+)\)",
              [CLOCK_NS, b[NEW[256].name][1], 256, b[NEW[16].name][1], 16, b[OLD[256].name][1], b[OLD[16].name][1],
               b[NEW[256].name][6], b[NEW[16].name][6], b[OLD[256].name][6], b[OLD[16].name][6]])
    # the pins above the limit of the load are above that of the transition as well: each counts once
    pins = [state["pins"][c[n].name] for c in (NEW, OLD) for n in (256, 16)]
    none = "none" if all(v[3] == v[4] == 0 for v in b.values()) else "some"
    if "above the transition limit" in r.text:
        r.numbers("the pins above the limits of the library at the slow corner",
                  r"there (\d+) and (\d+) pins are above the transition limit of the library, (\d+) and (\d+) of them "
                  r"also above the capacitance limit \(rule 5: (\d+) and (\d+), (\d+) and (\d+) of them\), (none) at "
                  r"the typical corner", [len(pins[0][0]), len(pins[1][0]), len(pins[0][0] & pins[0][1]),
                                          len(pins[1][0] & pins[1][1]), len(pins[2][0]), len(pins[3][0]),
                                          len(pins[2][0] & pins[2][1]), len(pins[3][0] & pins[3][1]), none])
    else:
        r.numbers("the pins above a limit of the library at the slow corner, each counted once",
                  r"there (\d+) and (\d+) pins are above a limit of the library \(rule 5: (\d+) and (\d+)\), (none) at "
                  r"the typical corner", [*(len(a | b_) for a, b_ in pins), none])
    rows = state["decisions"]
    count = lambda c, kind: sum(row[3] for row in rows if row[0] == c.name and row[1] == kind)
    outputs = [(count(c, "decision unit, RTL"), count(c, "complete outputs, RTL"),
                (count(c, f"complete outputs, {ZERO}"), count(c, f"complete outputs, {CELL}"))) for c in NEW.values()]
    r.numbers("the vectors of decisions.csv", rf"{FIGURE} syndromes for (\d+) points and {FIGURE} for (\d+) through "
              rf"the old and the new decision unit, {FIGURE} and {FIGURE} complete outputs through the RTL, {FIGURE} "
              rf"and {FIGURE} through the netlists in both simulations",
              [outputs[0][0] if count(OLD[256], "decision unit, RTL") == outputs[0][0] else np.nan, 256,
               outputs[1][0] if count(OLD[16], "decision unit, RTL") == outputs[1][0] else np.nan, 16,
               outputs[0][1], outputs[1][1], outputs[0][2], outputs[1][2]])
    r.sentence("every vector is decided as its rule decides", "Every vector is decided as its rule decides",
               not any(row[8] for row in rows))
    even = [row[2] for row in rows if row[2] in (NEW_SETS[0][0], NEW_SETS[1][0], NEW_SETS[3][0])]
    cycles = lambda c, k: max(row[k] for row in rows if row[0] == c.name and row[1] == "decision unit, RTL"
                              and row[2] in even)
    r.numbers("the cycles of an output with s1 = s3 = 0", r"An output with s1 = s3 = 0 is decided after (\d+) cycles "
              r"instead of up to (\d+)",
              [2 if {cycles(c, k) for c in NEW.values() for k in (9, 10)} == {2} else np.nan, cycles(OLD[256], 10)])
    e = state["energy"]
    kinds = {"no error": (0, 0), "one wrong coefficient": (2, 1), "two wrong coefficients, values in A": (5, 3),
             "three wrong coefficients, values in A": (8, 4), HALF: (9, 6)}
    pair = r"([\d.]+) / ([\d.]+)"
    r.numbers("the sizes in the head of the table of energies",
              r"\| outputs \| (\d+) points, zero delay \| (\d+) points, cell delays \| (\d+) points, zero delay \| "
              r"(\d+) points, cell delays \|", [256, 256, 16, 16])
    for kind, places in kinds.items():
        r.numbers(f"energy, {kind}", rf"\| {kind} " + rf"\| {pair} " * 4 + r"\|",
                  [e[c[n].name, k, s] for n, k in zip((256, 16), places) for s in SIMULATIONS for c in (OLD, NEW)])
    far = {n: [abs(state["ratio"][NEW[n].name, k, s] - 1) * 100 for k in range(len(WINDOWS[n]) - 1)
               for s in SIMULATIONS] for n in SIZED}
    both = all(min(v) < 1 < max(v) for v in ([state["ratio"][NEW[n].name, k, s] for k in range(len(WINDOWS[n]) - 1)
                                              for s in SIMULATIONS] for n in SIZED))
    r.numbers("the difference of the circuits in the other windows, in either direction",
              r"Apart from the last line the two differ by at most ([\d.]+) % \((\d+) points\) and ([\d.]+) % "
              r"\((\d+) points\), in either direction",
              [max(far[256]) if both else np.nan, 256, max(far[16]), 16])
    equal = [[e[c[256].name, 9, s] for s in SIMULATIONS] for c in (OLD, NEW)]
    again = state["again"]
    costs = [equal[1][k] + again[256][k] for k in (0, 1)]
    head = (rf"a rejected output is computed again, for {pair} nJ at (\d+) points \(E26\.2\) and {pair} nJ at (\d+) "
            rf"\(E26\.1\), where a pair given up then costs ([\d.]+) nJ against ([\d.]+) nJ for its repair")
    values = [*again[16], 16, *again[256], 256, costs[0], equal[0][0]]
    if "for its repair (" in r.text:
        r.numbers("the recomputation of a rejected output, and what a pair given up costs at 256 points",
                  head + r" \(([\d.]+) against ([\d.]+) nJ with the delays of the cells\)",
                  [*values, costs[1], equal[0][1]])
    else:
        r.numbers("the recomputation of a rejected output, and what a pair given up costs at 256 points", head, values)
    cost = list(state["system"].values())
    gap = [[c[2 * k + 3] - c[2 * k + 2] for c in cost] for k in (0, 1)]
    span = [f(c[2 * k + 2] for c in cost) for k in (0, 1) for f in (min, max)]
    r.numbers("the protection with rule 7 against rule 5",
              r"take (-[\d.]+) to \+([\d.]+) nJ against rule 5 in the (thirty) cases of (\d+) points, of (\d+) to (\d+) "
              r"nJ with rule 5, and \+([\d.]+) to \+([\d.]+) nJ with the delays of the cells, of (\d+) to (\d+) nJ\.",
              [f"{min(gap[0]):.2f}", max(gap[0]), "thirty" if len(cost) == 30 else "?", 16, *span[:2], min(gap[1]),
               max(gap[1]), *span[2:]])
    r.numbers("what the pairs given up change in the protection", r"the pairs given up themselves change it by at "
              r"most ([\d.]+) nJ", [max(abs(v) for s in SIMULATIONS for v in state["given up, nJ", s])])
    # how much of a difference the pairs given up are
    share = {s: max(abs(v) / abs(total) for total, v in state["parts"][s]) for s in SIMULATIONS}
    phrase = "Most of it" if "Most of it" in r.text else "Nearly all of it"
    r.sentence(f"{phrase.lower()} is the difference of the netlists", f"{phrase} is the difference of the two netlists",
               max(share.values()) < (0.5 if phrase == "Most of it" else 0.1),
               "the pairs given up are up to " + " and ".join(f"{100 * v:.0f} % ({s})" for s, v in share.items())
               + " of the difference in a case")


def record_vectors(r, state, facts):
    """What the vectors of the run hold and what they leave to this check."""
    r.sentence("the outputs of failed lines repeat the equal pairs", "The outputs of failed lines add nothing for the "
               "decision unit: their syndromes are among those of the equal pairs", state["failed outside"] == 0)
    count = {k: len(state["odd"][256, k][0]) for k in ODD}
    apart = {k: sorted(set((p[:, 1] - p[:, 0]).tolist())) for (n, k), (p, _) in state["odd"].items() if n == 256}
    none = not any(v[1] for v in state["one zero"].values()) and not any(
        len(p) for (n, _), (p, _) in state["odd"].items() if n != 256)
    four = r"(\d+), (\d+), (\d+) or (\d+)"
    r.numbers("the pairs with one of s1 and s3 at 0, none of them among the vectors of the run",
              rf"The vectors of the run hold no output that rule 7 repairs with only one of s1 and s3 at 0\. With (\d+) "
              rf"outputs such pairs of errors with values in A exist, {FIGURE} with s1 = 0 \({four} places apart\), which "
              rf"a circuit without the test of s3 would reject, and {FIGURE} with s3 = 0 \({four}\), which one without "
              r"the test of s1 would reject",
              [256 if none else np.nan, count[1], *apart[1], count[3], *apart[3]])
    seen = state["forgotten"]
    r.numbers("the vectors of the run that show such a circuit by their verdicts",
              r"Of the vectors of the run only the (\d+) with s3 alone not 0 \((\d+) points\) tell a circuit without the "
              r"test of s3 from the right one(?: by its verdicts)?; none tells one without the test of s1, and none "
              r"either with (\d+) points",
              [seen[256, 3], 256, 16 if seen[256, 1] == seen[16, 3] == seen[16, 1] == 0 else np.nan])
    sets = facts["vectors"][256]
    r.numbers("the pairs that this check gives to RTL and netlists",
              r"[Tt]he independent check lets RTL and netlists(?: \(with every gate at once\))? decide (\d+) pairs of "
              r"each kind, outputs with one syndrome changed and every set of syndromes that are 0",
              [tuple(len(sets[name]) for name in ODD.values())])


# ---- the whole check and planted errors -------------------------------------------------------------

def check(run, facts, quiet=False):
    report = C.Report(quiet)
    report.say(f"E27.2 independent check of {run.name}")
    stored = json.loads(run.text(run.path("config.json")))
    state = {"G3": [], "G4": [], "clock mW": {}, "energy": {}}
    check_plan(report, run, stored)
    check_exact(report, run, facts, state)
    check_transforms(report, run, facts, state)
    check_staged(report, run, facts, state)
    check_sources(report, run, state)
    check_netlists(report, run, facts, state)
    check_implementation(report, run, state)
    check_vectors(report, run, facts, state)
    check_decisions(report, run, state)
    check_forgotten_tests(report, run, state)
    check_energy(report, run, facts, state)
    check_system(report, run, state)
    gates = check_log(report, run, stored, state)
    check_record(report, run, gates, state, facts)
    return report


def plant_cell(column, change, **where):
    """One cell of a table: the first row in which the named columns have these values."""
    def plant(text):
        def edit(rows):
            head = rows[0]
            k = next(i for i, row in enumerate(rows) if i and all(row[head.index(c)] == v
                                                                  for c, v in where.items()))
            at = head.index(column)
            old, rows[k][at] = rows[k][at], change(rows[k][at])
            return f"row {k}, {column}: {old} made {rows[k][at]}"
        return C.rewrite_csv(text, edit)
    return plant


def more(delta, decimals=0):
    return lambda text: f"{float(text) + delta:.{decimals}f}"


def plant_text(old, new):
    def plant(text):
        at = text.index(old)
        return text[:at] + new + text[at + len(old):], f"{old} made {new}"
    return plant


def plant_line(start, field):
    """A number of the first line of a simulation that starts like this, one more."""
    def plant(text):
        lines = text.split("\n")
        k = next(i for i, line in enumerate(lines) if line.startswith(start))
        fields = lines[k].split()
        old, fields[field] = fields[field], str(int(fields[field]) + 1)
        lines[k] = " ".join(fields)
        return "\n".join(lines), f"line {k + 1}, {start.strip()}: {old} made {fields[field]}"
    return plant


def plant_word(line, digits):
    def plant(text):
        lines = text.split("\n")
        old, lines[line] = lines[line], f"{int(lines[line], 16) ^ 1:0{digits}x}"
        return "\n".join(lines), f"line {line + 1}: {old} made {lines[line]}"
    return plant


def plant_record(run, name, at, value, number_):
    """A copy of the run whose file of records has one other outcome."""
    path = run.path("records/instances.npz")
    copy = C.Run(run.folder, run.work)
    copy.texts, copy.copies = dict(run.texts), dict(run.copies)
    copy.memo = {k: v for k, v in run.memo.items() if k[0] != path}
    arrays = dict(records(run))
    arrays[name] = arrays[name].copy()
    old, arrays[name][at] = arrays[name][at], value
    target = run.work / "planted" / str(number_) / "instances.npz"
    target.parent.mkdir(parents=True, exist_ok=True)
    np.savez(target, **arrays)
    copy.copies[path] = target
    return copy, f"{name}, {at}: {old} made {value}"


def plants(run):
    all_ = e27_of_run(run)                          # the last pair that rule 7 gives up in E27
    lost = divmod(int(np.flatnonzero(all_["outcome_5"] != all_["outcome_7"])[-1]), len(TAUS) * BATCH)
    gate = "sky130_fd_sc_hd__xor2_1 "
    verdict = run.path(f"rtl/decide_{NEW[256].slug}.txt")
    return [("a pair given up", run.path("pairs_given_up.csv"), plant_cell("given_up", more(1), check="ML-DSA")),
            ("a wrong repair of rule 7", run.path("input_lines.csv"),
             plant_cell("rule_7_wrong_repair", more(1), check="ML-DSA", input_line=LINES[1])),
            ("a rejection of rule 7", run.path("transforms.csv"),
             plant_cell("rule_7_rejected", more(1), source="E28", transform="ML-KEM, CBD(2), sign split")),
            ("a repair in the records", None, (f"transforms_{lost[0]:03d}__outcome_7", lost[1], REPAIRED)),
            ("a sub-transform in the records", None, ("staged_hermes2_0_16_063__rule_7", (0, 1), 1)),
            ("a pair of the stages", run.path("staged.csv"),
             plant_cell("of_these_rejected_by_rule_7", more(-1), radix="4", device="pcmlike", time="1 year")),
            ("a second change of the source", NEW_SOURCE,
             plant_text("one <= (t0 != 0) && (p02 == p11)", "one <= (t0 != 0) && (p11 == p02)")),
            ("a gate of the netlist", NEW[16].netlist, plant_text(gate, gate.replace("xor2", "or2"))),
            ("a slack", run.path("implementation.csv"),
             plant_cell("setup_slack_ns", more(1e-4, 4), design=NEW[256].name)),
            ("a place that the circuit printed", verdict, plant_line("V 1 2 ", 3)),
            ("a syndrome of a vector", run.path(f"rtl/decide_{NEW[16].slug}.hex"), plant_word(5000, 13)),
            ("the cycles of a verdict", run.path("decisions.csv"),
             plant_cell("cycles_max", more(1), design=NEW[16].name, simulation="complete outputs, cell delays",
                        vectors=NEW_SETS[2][0])),
            ("a power report", report_of(NEW[256], 9, CELL), C.plant_report),
            ("an energy", run.path("energy.csv"),
             plant_cell("energy_each_nJ", more(2e-5, 5), design=NEW[16].name, window=HALF)),
            ("a protection", run.path("system.csv"),
             plant_cell("rule_7_nJ", more(0.002, 3), device="pcmlike", time="30 days",
                        calibration=CALIBRATIONS[1])),
            ("a number of the Record", PROTOCOL, plant_text("| 274 084 | 34 |", "| 274 084 | 35 |"))]


MUTANTS = [("without the test of s3", "if (t1 == 0 && t3 == 0) begin", "if (t1 == 0) begin"),
           ("without the test of s1", "if (t1 == 0 && t3 == 0) begin", "if (t3 == 0) begin"),
           ("with a clean verdict for an equal pair", "clean <= (t0 == 0 && t2 == 0);",
            "clean <= (t0 != 0 && t2 != 0);"),
           ("with the reject line lost", "reject <= !(t0 == 0 && t2 == 0);", "")]


def selftest(report, run, facts, before):
    report.say("P. planted errors, one at a time, in copies in the work folder")
    for k, (what, path, change) in enumerate(plants(run)):
        copy, note = plant_record(run, *change, k) if path is None else run.planted(path, change, k)
        # a file that the run hashed would be caught by its hash alone; I ask for another item
        failed = [t for t in check(copy, facts, quiet=True).failed if t not in before
                  and not t.startswith(("SHA-256", "Record: the line on the independent check"))]
        report.count(f"planted: {what} ({note}): caught", 1, int(not failed),
                     f"by {len(failed)} items: " + "; ".join(t[:70] for t in failed[:3]))
    # faults of the circuit itself, in simulation on my vectors
    work = facts["work"]
    for (k, (what, old, new)), (n, t) in itertools.product(enumerate(MUTANTS), SIZED.items()):
        circuit, sets = NEW[n], facts["vectors"][n]
        s = np.concatenate(list(sets.values()))
        model = decide(s, t, 7)
        source = work / "planted" / f"mutant_{k}.v"
        text = (ROOT / NEW_SOURCE).read_text()
        if text.count(old) != 1:
            raise AssertionError("the line to change is not in the source once")
        source.write_text(text.replace(old, new))
        parts = [source if p == NEW_SOURCE else ROOT / p for p in circuit.sources]
        name = f"mutant_{k}_{n}"
        simulate(name, circuit, RTL, ROOT / DECIDE_BENCH, [f"+VEC={work}/vectors/decide_{n}.hex"], len(s), work,
                 sources=parts)
        rows, strange, _ = lines_of_decisions((work / "sim" / name / "out.txt").read_text(), "V")
        bad = (rows[:, :6] != model[:len(rows)]).any(axis=1)
        ends = np.cumsum([len(v) for v in sets.values()])
        by_set = {name: int(bad[end - len(v):end].sum()) for (name, v), end in zip(sets.items(), ends)}
        report.count(f"planted in the circuit, {what}, {n} points: caught in simulation", 1,
                     int(not bad.sum() + strange), f"{int(bad.sum())} of {len(s)} verdicts differ, {strange} other "
                     "lines; " + ", ".join(f"{v} {name}" for name, v in by_set.items() if v))
    circuit, model = NEW[16], decide(np.concatenate(list(facts["vectors"][16].values())), STAGE[16], 7)
    planted = work / "planted" / str([p[0] for p in plants(run)].index("a gate of the netlist")) / NEW[16].netlist
    faulty = Circuit(circuit.name, str(planted), 16, 7)
    chosen = facts["vectors"][16, "netlist"]
    simulate("mutant_netlist", faulty, ZERO, work / "tb_syndromes4.v", [f"+VEC={work}/vectors/netlist_16.hex"],
             len(chosen), work)
    rows, strange, _ = lines_of_decisions((work / "sim/mutant_netlist/out.txt").read_text(), "V")
    wrong = int((rows[:, :6] != model[chosen][:len(rows)]).any(axis=1).sum())
    report.count("the changed gate of the netlist in simulation: caught", 1, int(not wrong + strange),
                 f"{wrong} of {len(chosen)} verdicts differ, {strange} other lines")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="results/E27.2/<run>")
    parser.add_argument("--work", required=True, help="an empty folder for my numbers, builds and simulations")
    parser.add_argument("--all", action="store_true",
                        help="all instances of E27 and all systems of E29 (hours)")
    parser.add_argument("--reuse", action="store_true", help="take what the work folder already holds")
    parser.add_argument("--selftest", action="store_true", help="plant one error at a time in copies")
    arguments = parser.parse_args()
    folder, work = Path(arguments.run).resolve(), Path(arguments.work).resolve()
    os.chdir(ROOT)
    run = C.Run(Path(os.path.relpath(folder)), work)
    facts = prepare(run, work, arguments.all, arguments.reuse)
    report = check(run, facts)
    if arguments.selftest:
        selftest(report, run, facts, set(report.failed))
    report.total()
    (folder / "independent_check.txt").write_text("\n".join(report.lines) + "\n")
    sys.exit(0 if report.passed else 1)


if __name__ == "__main__":
    main()
