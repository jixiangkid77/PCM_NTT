#!/usr/bin/env python3
"""Independent check of E19.4 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E19.4, with those of E7.2, E19.2, E25 and E29.3 for the array, the
laws, the cells and the noise. The exponents with their common part, the arrays, the decisions, both laws and
the tables are mine. The laws I compute without characteristic functions: I add up the sum of a reference
residue by residue, line after line for the law of the lines, digit after digit for that of the digits. From
E25 I take the means of the population, from src/pcm_ntt the fits of the devices and the bootstrap, from the
check of E29.3 the calibration of a line and the comparison of the text. Run it from the top of the repository:

    python3 -B experiments/E19.4/independent/e19_4_check.py --run results/E19.4/<run> [--cache DIR]

It writes <run>/independent_check.txt: one line per item, PASS or FAIL with the numbers, and the total.
`--selftest DIR` plants errors in copies under DIR and shows that the items catch them; it writes nothing
into the run.

What I check:
 A. the run: its plan, the hashes of the code, the tables of the log against the csv files;
 B. the common part: the variance of an exponent, its correlation inside a group and outside, in the draws of the
    run and in draws of my own, on 256 rows and on 16 and 4;
 C. the drift scales from their definition, normal residuals of the lines;
 D. part A built again from its seeds, two instances of every case at all four scales: every count, both laws;
 E. part B built again from its seeds, one instance for every group, device and number of rows, both calibrations
    and all times;
 F. arrays with seeds of my own against the records, within their spread;
 G. one_array.csv and small_arrays.csv from the records, every column;
 H. the gates;
 I. the Record: its two tables cell by cell, and every sentence with its numbers and its words from my values. A
    sentence that no item holds is a failure.

The protocol does not say in which order the draws are made; I found it by trying orders against the records. A
generator gives the normals of all cells, slice by slice, then those of the groups. The inputs of part A come
in blocks of 1024. The generator of the programming errors gives two arrays of normals for every slice, of which
the first is used. The noise of part B is drawn as in E29.3.
"""
import argparse
import importlib.util
import itertools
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
_spec = importlib.util.spec_from_file_location("e29_3_check", ROOT / "experiments/E29.3/independent/e29_3_check.py")
staged = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(staged)

from pcm_ntt.stats import ratio_bootstrap  # noqa: E402

before, MODELS, Report, read_csv, edit, edit_cell = (staged.before, staged.MODELS, staged.Report, staged.read_csv, staged.edit,
                                                     staged.edit_cell)
EXP = "E19.4"
PROTOCOL = "experiments/E19.4/E19_4_protocol.md"
Q, N, OMEGA, DIGITS = 7681, 256, 5685, 13
CASES = [("independent", 0.0), ("output line", 0.1), ("output line", 0.5), ("input line", 0.1), ("input line", 0.5), ("block", 0.1),
         ("block", 0.5)]
GROUPS = [("independent", 0.0), ("output line", 0.5), ("input line", 0.5), ("block", 0.5)]
MEANS, INSTANCES, BATCH, CHUNK = [1, 5, 20, 80], 24, 4096, 1024
CLASSES = [(1, 1), (2, 2), (3, 5), (6, 16), (17, None)]              # by the number of events of a transform
B_INSTANCES, B_BATCH, ROWS = 128, 1024, [16, 4]
DEVICES, TIMES, CALIBRATIONS = staged.DEVICES, staged.TIMES, ["population", "per line, no noise"]
SCHEMES = staged.SCHEMES
RIGHT, REPAIRED, RECOMPUTED, SILENT, WRONG_REPAIR, FALSE_ALARM = range(6)
A_COUNTS = ("events", "squares", "some", "wrong", "missed", "outcomes", "lines_with_events")
B_COUNTS = ("events", "wrong", "outcomes")
MY_SEED = 19401


# ---------------------------------------------------------------- matrices and alphabets
def transform(n):
    return np.array([[pow(OMEGA, N // n * a * b, Q) for b in range(n)] for a in range(n)], dtype=np.int64)


class Outputs:
    """The check of the outputs of a transform of n points; the values of an event are +-2^e with e up to `top`."""

    def __init__(self, n, top):
        self.n = n
        self.C = np.array([[pow(OMEGA, -(N // n) * k * i, Q) for i in range(n)] for k in range(4)], dtype=np.int64)
        self.A = np.unique([v * pow(2, e, Q) % Q for e in range(top + 1) for v in (1, -1)])
        self.in_A, self.place = np.zeros(Q, bool), np.full(Q, -1)
        self.in_A[self.A], self.place[self.C[1]] = True, np.arange(n)

    def verdicts(self, e):
        """The outcomes of every output with three and with four references, from its errors e."""
        C, S, wrong = self.C, self.C @ e % Q, e.any(axis=0)
        inverse, out = _inverse[S[0]], np.zeros((2, e.shape[1]), dtype=np.int64)
        i = self.place[S[1] * inverse % Q]                            # one wrong output at i: s_1 = s_0 z_i, s_k = s_0 z_i^k
        columns = np.arange(e.shape[1])
        for v, references in enumerate((3, 4)):
            clean = ~S[:references].any(axis=0)
            one = (S[0] != 0) & (i >= 0)
            for k in range(2, references):
                one &= S[k] == S[0] * C[k, np.maximum(i, 0)] % Q
            fix = np.zeros_like(e)
            fix[i[one], columns[one]] = S[0, one]
            done = one.copy()
            if v:
                self.pairs(S, np.flatnonzero(~clean & ~one), fix, done)
            good = (fix == e).all(axis=0)
            out[v] = np.where(clean, np.where(wrong, SILENT, RIGHT), np.where(done, np.where(good, REPAIRED, WRONG_REPAIR), np.where(
                wrong, RECOMPUTED, FALSE_ALARM)))
        return np.stack([np.bincount(v, minlength=6) for v in out])

    def pairs(self, S, rest, fix, done):
        """Two wrong outputs with values in A but not two equal ones half a turn apart (rule 7): for every value a with s_0 - a
        in A and every place i of a, the place of the other follows from s_1; s_2 and s_3 have to agree."""
        z = self.C[1]
        for a in self.A.tolist():
            b = (S[0, rest] - a) % Q
            at = np.flatnonzero(self.in_A[b])
            for part in np.split(at, range(2000, len(at), 2000)):
                if not len(part):
                    continue
                s, other = S[:, rest[part]], b[part]
                j = self.place[(s[1][:, None] - a * z) % Q * _inverse[other][:, None] % Q]
                ok = (j >= 0) & (j > np.arange(self.n))               # every pair once: a stands at the smaller place
                c, i = np.nonzero(ok)
                j = j[c, i]
                ok = ((a * self.C[2, i] + other[c] * self.C[2, j]) % Q == s[2, c]) & (
                    (a * self.C[3, i] + other[c] * self.C[3, j]) % Q == s[3, c])
                ok &= (j - i != self.n // 2) | (other[c] != a)
                c, i, j = c[ok], i[ok], j[ok]
                columns = rest[part[c]]
                if done[columns].any() or len(set(columns.tolist())) != len(columns):
                    raise ValueError("two repairs of one output")
                fix[i, columns], fix[j, columns], done[columns] = a, other[c], True


_inverse = np.array([0] + [pow(v, -1, Q) for v in range(1, Q)], dtype=np.int64)


# ---------------------------------------------------------------- exponents with a common part
def normals(kind, share, slices, n, block, rng):
    """The normal draws of the exponents of all cells, (slice, output, input): sqrt(1 - r) times those of the cells plus
    sqrt(r) times those of the groups."""
    own = rng.standard_normal((slices, n, n))
    if kind == "independent":
        return own
    shape = {"output line": (slices, n, 1), "input line": (1, 1, n), "block": (slices, n // block, n // block)}[kind]
    group = rng.standard_normal(shape)
    if kind == "block":
        group = group.repeat(block, axis=1).repeat(block, axis=2)
    return math.sqrt(1 - share) * own + math.sqrt(share) * group


def correlations(kind, block, z):
    """Mean square of the draws, the mean product of two cells of one group, and of two that share nothing: neighbours in the
    other direction, or across the border of two blocks."""
    slices, n, _ = z.shape
    if kind == "input line":
        lines, m = z.reshape(-1, n), slices * n                       # one input in all slices
        inside = ((lines.sum(axis=0) ** 2 - (lines ** 2).sum(axis=0)) / (m * (m - 1))).mean()
        outside = (z[:, :, :-1] * z[:, :, 1:]).mean()
    elif kind == "block":
        b = z.reshape(slices, n // block, block, n // block, block)
        inside = ((b.sum(axis=(2, 4)) ** 2 - (b ** 2).sum(axis=(2, 4))) / (block ** 2 * (block ** 2 - 1))).mean()
        outside = (z[:, :, block - 1:-1:block] * z[:, :, block::block]).mean() if n > block else (z[:-1] * z[1:]).mean()
    else:
        inside = ((z.sum(axis=2) ** 2 - (z ** 2).sum(axis=2)) / (n * (n - 1))).mean()
        outside = (z[:, :-1] * z[:, 1:]).mean()
    return float((z ** 2).mean()), float(inside), float(outside)


# ---------------------------------------------------------------- part A
SLICES = 7
MATRIX = transform(N)
CELLS = np.concatenate([MATRIX >> 2 * s & 3 for s in range(SLICES)]).astype(float)      # lines (slice, output) by inputs
SIGN = np.where(np.arange(N) % 2 == 0, 1, -1)                         # what s_128 sees of an output
WEIGHT = np.array([[pow(2, 2 * s + d, Q) for d in range(DIGITS)] for s in range(SLICES)], dtype=np.int64)
_checks = {}


def check_of(n, top):
    if (n, top) not in _checks:
        _checks[n, top] = Outputs(n, top)
    return _checks[n, top]


def drift_scales():
    """The scales for about 1, 5, 20 and 80 events: the residual of a line is normal with the variance that its cells and the
    groups that they share give, s^2 ((1 - r) sum w^2 + r sum over the groups of the line of (sum w)^2) over the inputs with
    a one; the mean over 24 inputs."""
    x = np.random.default_rng(1940).integers(0, Q, (N, 24))
    ones = [(x >> d & 1).astype(float) for d in range(DIGITS)]
    alone = np.stack([CELLS ** 2 @ b for b in ones])
    line = np.stack([(CELLS @ b) ** 2 for b in ones])
    block = np.stack([sum((CELLS[:, c:c + 16] @ b[c:c + 16]) ** 2 for c in range(0, N, 16)) for b in ones])
    out = []
    for kind, share in CASES:
        # an input line gives one cell to a line: its cells share nothing with each other
        variance = (1 - share) * alone + share * {"output line": line, "block": block}.get(kind, alone)
        spread, often = np.unique(np.round(variance, 9), return_counts=True)
        spread = np.sqrt(spread)
        row = []
        for mean in MEANS:
            low, high = 1e-5, 1e-1
            for _ in range(60):
                s = math.sqrt(low * high)
                events = 2 * (often * before.normal_below(-0.5 / np.maximum(s * spread, 1e-12))).sum() / x.shape[1]
                low, high = (s, high) if events < mean else (low, s)
            row.append(float(f"{s:.3g}"))
        out.append(row)
    return out


def deviations(z, s):
    return CELLS * np.expm1(-s * z.reshape(-1, N))


def drawn(seed):
    rng = np.random.default_rng(seed)
    return np.concatenate([rng.integers(0, Q, (N, CHUNK)) for _ in range(BATCH // CHUNK)], axis=1)


def levels(D, x):
    """The level by which every conversion is wrong: digit by digit, lines by transforms."""
    return [np.rint(D @ (x >> d & 1).astype(float)).astype(np.int16) for d in range(DIGITS)]


def shifted(v, by):
    return np.concatenate([v[-by:], v[:-by]]) if by else v


def law_of_the_lines(L, reference):
    """P(S = 0) - P(K = 0) over 1 - P(K = 0), every line in every digit giving each of its levels with its own chance,
    independently of all others: the residue of the sum is carried from line to line."""
    v, none, size = np.zeros(Q), 1.0, L[0].shape[1]
    v[0] = 1.0
    for d, level in enumerate(L):
        for line in np.flatnonzero(level.any(axis=1)).tolist():
            values, often = np.unique(level[line], return_counts=True)
            s, output = divmod(line, N)
            unit = int(WEIGHT[s, d]) * (int(SIGN[output]) if reference else 1)
            v = sum(n / size * shifted(v, int(value) * unit % Q) for value, n in zip(values.tolist(), often.tolist()))
            none *= float(often[values == 0].sum() / size)
    return (float(v[0]) - none) / (1 - none)


def law_of_the_digits(L, reference):
    """The same with the digits independent and what happens in a digit taken as it was seen: the shares of the sums of every
    digit are folded one after the other."""
    v, none, size, sign = np.zeros(Q), 1.0, L[0].shape[1], SIGN[:, None] if reference else 1
    v[0] = 1.0
    for d, level in enumerate(L):
        S = sum((level[s * N:(s + 1) * N].astype(np.int64) * sign).sum(axis=0) * WEIGHT[s, d] for s in range(SLICES)) % Q
        none *= float((~level.any(axis=0)).mean())
        share = np.bincount(S, minlength=Q) / size
        if d == DIGITS - 1:
            zero = float((share * v[-np.arange(Q) % Q]).sum())
        else:
            v = sum(share[a] * shifted(v, a) for a in np.flatnonzero(share).tolist())
    return (zero - none) / (1 - none)


def one_array(z, s, first, second, laws=True):
    """The records of one array at one scale: chances from the first inputs, counts from the second."""
    D = deviations(z, s)
    L = levels(D, second)
    K = sum((level != 0).sum(axis=0) for level in L)
    e = sum(level[a * N:(a + 1) * N].astype(np.int64) * WEIGHT[a, d] for d, level in enumerate(L) for a in range(SLICES)) % Q
    wrong, sums = e.any(axis=0), [e.sum(axis=0) % Q, (e * SIGN[:, None]).sum(axis=0) % Q]
    which = [(K >= a) & (K <= (b or K.max())) & wrong for a, b in CLASSES]
    out = dict(events=int(K.sum()), squares=int((K ** 2).sum()), some=int((K > 0).sum()), wrong=np.array([w.sum() for w in which]),
               missed=np.array([[(w & (S == 0)).sum() for S in sums] for w in which]), outcomes=check_of(N, 24).verdicts(e))
    weight = np.count_nonzero(e, axis=0)
    out["many"] = int((weight > 3).sum())
    if laws:
        F = levels(D, first)
        # as in E19.3: a line of a digit counts once for every level that it gives
        out["lines_with_events"] = int(sum((level == v).any(axis=1).sum() for level in F for v in np.unique(level[level != 0])))
        for name, law in (("law", law_of_the_lines), ("digits", law_of_the_digits)):
            out[name] = np.array([out["some"] * law(F, r) for r in (0, 1)])
    return out


# ---------------------------------------------------------------- part B
def small_cells(n, d, z, xi):
    """Deviations and variances in levels at every time for both calibrations, as in E29.3, from the draws of the exponents and
    of the programming errors."""
    F, m = transform(n), MODELS[DEVICES[d]]
    w = np.stack([F >> s & 1 for s in range(DIGITS)]).astype(float)
    programmed = np.maximum(w + m.sigma_prog(w) * xi, 0)
    mean, spread = m.nu_params(w)
    lines, out = w.reshape(-1, n), []
    for t, (lowest, highest) in zip(TIMES.values(), staged.population(d)):
        G = programmed * ((t + m.t0_s) / m.t0_s) ** -np.abs(mean + spread * z)
        sigma = G * m.q_read(programmed) * math.sqrt(math.log((t + m.t0_s + m.t_read_s) / (2 * m.t_read_s)))
        G, sigma = G.reshape(-1, n), sigma.reshape(-1, n)
        out.append([((G - offset) / gain - lines, (sigma / gain) ** 2) for offset, gain in (
            (lowest, highest - lowest), staged.line_through(lines, G, lowest, highest))])
    return out


def products(n, D, V, x, rng):
    """Counts of one batch of products on n rows, with a noise that is new at every conversion."""
    D, V, e, events = D.astype(np.float32), V.astype(np.float32), np.zeros(x.shape, dtype=np.int64), 0
    for d in range(DIGITS):
        ones = (x >> d & 1).astype(np.float32)
        level = np.rint(D @ ones + np.sqrt(V @ ones) * rng.standard_normal((len(D), x.shape[1]), dtype=np.float32)).astype(np.int64)
        events += int(np.count_nonzero(level))
        e += sum(level[s * n:(s + 1) * n] * pow(2, s + d, Q) for s in range(DIGITS))
    e %= Q
    return dict(events=events, wrong=int(e.any(axis=0).sum()), outcomes=check_of(n, 24).verdicts(e))


def small_array(i, n, d, k, mine=False):
    """The records of one instance of part B: calibrations by times."""
    seed = (lambda *v: np.random.default_rng([MY_SEED, 43, *v])) if mine else (lambda *v: np.random.default_rng([1943, *v]))
    z = normals(*GROUPS[i], DIGITS, n, 4, seed(0, i, n, d, k))
    xi = seed(1, n, d, k).standard_normal((DIGITS, 2, n, n))[:, 0]
    cells = small_cells(n, d, z, xi)
    return [[products(n, *cells[j][c], seed(2, n, d, k, j).integers(0, Q, (n, B_BATCH)), seed(3, i, c, n, d, k, j))
             for j in range(len(TIMES))] for c in range(2)]


# ---------------------------------------------------------------- the long part, kept in a cache
def load_records(run):
    with np.load(run / "records" / "instances.npz") as z:
        a = {i: {n: z[f"A_{i}__{n}"] for n in (*A_COUNTS, "law", "digits")} for i in range(len(CASES))}
        b = {(n, d): {c: z[f"B_{n}_{DEVICES[d]}__{c}"] for c in B_COUNTS} for n in ROWS for d in range(3)}
    return a, b


def of_case(i):
    """The two instances of a case of part A that I build again."""
    return [(5 * i + 1) % INSTANCES, (5 * i + 14) % INSTANCES]


def of_small(i, n, d):
    return (31 * i + 7 * n + 45 * d + 3) % B_INSTANCES


OWN_A, OWN_B = 3, 12                                                  # arrays with my own seeds for every case


def heavy(cache):
    def once(name, work):
        path = Path(cache) / f"{name}.pkl" if cache else None
        if path and path.exists():
            return pickle.loads(path.read_bytes())
        value = work()
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pickle.dumps(value))
        print(f"    {name}", file=sys.stderr, flush=True)
        return value
    h = {"scales": once("scales", drift_scales), "A": {}, "own A": {}, "B": {}, "own B": {}}

    def instance(i, k):
        z = normals(*CASES[i], SLICES, N, 16, np.random.default_rng([1941, i, k]))
        return [one_array(z, s, *(drawn([1942, i, k, j, side]) for side in (0, 1))) for j, s in enumerate(h["scales"][i])]

    def own(i, k):
        z = normals(*CASES[i], SLICES, N, 16, np.random.default_rng([MY_SEED, 41, i, k]))
        return [one_array(z, s, None, drawn([MY_SEED, 42, i, k, j]), laws=False) for j, s in enumerate(h["scales"][i])]
    for i in range(len(CASES)):
        for k in of_case(i):
            h["A"][i, k] = once(f"A_{i}_{k}", lambda: instance(i, k))
    for i, n, d in itertools.product(range(4), ROWS, range(3)):
        h["B"][i, n, d] = once(f"B_{i}_{n}_{d}", lambda: small_array(i, n, d, of_small(i, n, d)))
    for i in range(len(CASES)):
        h["own A"][i] = once(f"own_A_{i}", lambda: [own(i, k) for k in range(OWN_A)])
    for i, n, d in itertools.product(range(4), ROWS, range(3)):
        h["own B"][i, n, d] = once(f"own_B_{i}_{n}_{d}", lambda: [small_array(i, n, d, k, mine=True) for k in range(OWN_B)])
    return h


# ---------------------------------------------------------------- A. the run
PLAN = {"BATCH": BATCH, "BLOCK": 16, "B_BATCH": B_BATCH, "B_BLOCK": 4, "B_CALIBRATIONS": CALIBRATIONS, "B_CASES": [list(g) for g in GROUPS],
        "B_DEVICES": DEVICES, "B_INSTANCES": B_INSTANCES, "B_ROWS": ROWS, "B_SEED": 1943, "CASES": [list(c) for c in CASES],
        "CELL_BITS": 2, "CELL_SEED": 1941, "CHUNK": CHUNK, "DIGIT_BITS": 1, "G1_TOLERANCE": 0.1, "INPUT_SEED": 1942,
        "INSTANCES": INSTANCES, "K_STRATA": [[a, b or 10 ** 9] for a, b in CLASSES], "MEANS": MEANS, "N": N, "Q": Q, "SCALE_INPUTS": 24,
        "SCALE_SEED": 1940}
TABLES = ("one_array", "small_arrays")


def section_run(rep, run, log):
    rep.say("A. the run")
    cfg = json.loads((run / "config.json").read_text())
    names = sorted(set(PLAN) | set(cfg["config"]))
    wrong = [k for k in names if PLAN.get(k) != cfg["config"].get(k)]
    rep.item("the plan is that of the protocol", not wrong, f"{len(names)} entries" + (f", differ: {wrong}" if wrong else ""))
    changed = [f for f, h in cfg["files"].items() if not (ROOT / f).exists() or before.sha256(ROOT / f) != h]
    rep.item("the code of the run is the code of the repository", cfg["files"] and not changed,
             f"{len(cfg['files'])} hashes" + (f", differ: {changed}" if changed else ""))
    text = [re.sub(r"^\[[^]]*\] ", "", v) for v in log.splitlines()]
    for name in TABLES:
        rows = read_csv(run / f"{name}.csv")
        at = text.index(name) + 1 if name in text else 0
        shown = [[v for v in re.split(r"\s{2,}", v.strip()) if v] for v in text[at:at + len(rows) + 1]]
        mine = [list(rows[0])] + [[v for v in r.values() if v != ""] for r in rows]
        rep.item(f"{name}.csv is the table of the log", at and shown == mine, f"{len(rows)} rows, {len(rows[0])} columns")
    rep.item("log: the last line says done", text[-1] == "done", text[-1])


# ---------------------------------------------------------------- B. the common part; C. the scales
def section_draws(rep):
    rep.say("B. the common part of the exponents")
    for source, seed in (("the seeds of the run", lambda i, k: [1941, i, k]), ("seeds of my own", lambda i, k: [MY_SEED, 1, i, k])):
        worst, shown = 0.0, []
        for i, (kind, share) in enumerate(CASES):
            found = np.array([correlations(kind, 16, normals(kind, share, SLICES, N, 16, np.random.default_rng(seed(i, k))))
                              for k in range(6)])
            mean, error = found.mean(axis=0), found.std(axis=0, ddof=1) / math.sqrt(len(found))
            groups = 6 * {"input line": N}.get(kind, SLICES * N)
            # the spread of the estimate itself: a share r of the variance rests on so many group draws
            floor = np.array([share * math.sqrt(2 / groups), share * math.sqrt(2 / groups), 2 / math.sqrt(groups * 16)]) + 1e-3
            gap = np.abs(mean - (1, share, 0)) / np.maximum(error, floor / 2)
            worst = max(worst, float(gap.max()))
            shown.append(f"{kind} {share:g}: {mean[0]:.3f}, {mean[1]:.3f}, {mean[2]:+.3f}")
        rep.item(f"256 rows, {source}: the variance of an exponent stays 1, two of one group correlate by r, others not", worst < 5,
                 "variance, inside, outside: " + "; ".join(shown))
    shown, worst = [], 0.0
    for n, (i, (kind, share)) in itertools.product(ROWS, enumerate(GROUPS)):
        found = np.array([correlations(kind, 4, normals(kind, share, DIGITS, n, 4, np.random.default_rng([1943, 0, i, n, d, k])))
                          for d in range(3) for k in range(B_INSTANCES)])
        mean, error = found.mean(axis=0), found.std(axis=0, ddof=1) / math.sqrt(len(found))
        worst = max(worst, float((np.abs(mean - (1, share, 0)) / np.maximum(error, 1e-4)).max()))
        shown.append(f"{n} rows, {kind}: {mean[0]:.3f}, {mean[1]:.3f}, {mean[2]:+.3f}")
    rep.item("16 and 4 rows, all exponents of the run: the same", worst < 4.5, "variance, inside, outside: " + "; ".join(shown))


def section_scales(rep, h, run):
    rep.say("C. the drift scales")
    rows = [r for r in read_csv(run / "one_array.csv") if r["drift_scale"] != "all"]
    mine = [f"{s:.3g}" for row in h["scales"] for s in row]
    rep.item("normal residuals with the variance of the lines give about 1, 5, 20 and 80 events at these scales, to three digits",
             [f"{float(r['drift_scale']):.3g}" for r in rows] == mine, "; ".join(f"{kind} {share:g}: " + ", ".join(
                 f"{s:.3g}" for s in row) for (kind, share), row in zip(CASES, h["scales"])))


# ---------------------------------------------------------------- D, E. from the seeds; F. my own arrays
def section_rebuilt(rep, h, a, b):
    rep.say("D. part A from the seeds")
    for i, (kind, share) in enumerate(CASES):
        bad, counts, gap, part = [], 0, 0.0, 0.0
        for k in of_case(i):
            for j, r in enumerate(h["A"][i, k]):
                for name in A_COUNTS:
                    counts += np.size(r[name])
                    if not np.array_equal(r[name], a[i][name][k, j]):
                        bad.append(f"instance {k}, scale {j + 1}: {name}")
                for name in ("law", "digits"):
                    counts += 2
                    # P(S = 0) - P(K = 0) is a difference of nearly equal numbers where events are rare: compared in misses,
                    # and relative to the law only where it expects more than a thousandth of a miss
                    off, law = np.abs(r[name] - a[i][name][k, j]), a[i][name][k, j]
                    gap = max(gap, float(off.max()))
                    part = max(part, float((off / np.maximum(law, 1e-3))[law > 1e-3].max(initial=0)))
        rep.item(f"{kind}, {100 * share:.0f} %: events, squares, transforms with events, wrong and missed by the number of events, "
                 f"outcomes, "
                 "lines with events; both laws added up residue by residue", not bad and gap < 1e-9 and part < 1e-8,
                 f"instances {', '.join(map(str, of_case(i)))} at 4 scales, {counts} values, {len(bad)} counts differ, the laws by at most "
                 f"{gap:.0e} misses, {part:.0e} of their value" + ("; " + "; ".join(bad[:4]) if bad else ""))
    rep.say("E. part B from the seeds")
    for n in ROWS:
        bad, counts = [], 0
        for (i, m, d), v in h["B"].items():
            k = of_small(i, m, d)
            for c, j, name in itertools.product(range(2), range(len(TIMES)), B_COUNTS) if m == n else ():
                counts += np.size(v[c][j][name])
                if not np.array_equal(v[c][j][name], b[m, d][name][k, i, c, j]):
                    bad.append(f"{GROUPS[i][0]}, {DEVICES[d]}, {CALIBRATIONS[c]}, {list(TIMES)[j]}: {name}")
        rep.item(f"{n} rows: events, wrong products and outcomes of one instance for every group and device, both calibrations, all times",
                 counts and not bad, f"12 instances, {counts} counts, {len(bad)} differ" + ("; " + "; ".join(bad[:4]) if bad else ""))
    rep.say("F. arrays with seeds of my own")
    z, shown = [], []
    for i, own in h["own A"].items():
        for j in range(4):
            mine, theirs = np.array([r[j]["events"] for r in own]) / BATCH, a[i]["events"][:, j] / BATCH
            # few arrays with a wide spread: compared on the scale of the logarithm
            x, y = np.log(mine + 0.05), np.log(theirs + 0.05)
            z.append((x.mean() - y.mean()) / (y.std(ddof=1) * math.sqrt(1 / len(x) + 1 / len(y))))
        means = [np.mean([r[j]["events"] for r in own]) / BATCH for j in range(4)]
        shown.append(f"{CASES[i][0]} {CASES[i][1]:g}: " + ", ".join(f"{v:.3g}" for v in means))
    rep.item("part A: the events of my arrays lie within the spread of those of the run", max(map(abs, z)) < 4,
             f"{OWN_A} arrays for each case; largest gap {max(map(abs, z)):.1f} standard errors; events: " + "; ".join(shown))
    every = [r for own in h["own A"].values() for array in own for r in array]
    missed = sum(int(r["missed"].sum()) for r in every)
    silent = sum(int(r["outcomes"][:, SILENT].sum() + r["outcomes"][1, WRONG_REPAIR]) for r in every)
    rep.item("part A: no wrong output of my arrays passes as clean and four references repair none wrongly", not silent and missed > 0,
             f"{sum(int(r['wrong'].sum()) for r in every)} wrong outputs, {missed} misses of one reference")
    worst, n_z, silent = 0.0, 0, 0
    for (i, n, d), own in h["own B"].items():
        for c, j in itertools.product(range(2), range(len(TIMES))):
            for value in (lambda r: r["events"], lambda r: r["outcomes"][1, :RECOMPUTED].sum()):
                mine = np.array([value(v[c][j]) for v in own], float)
                theirs = np.array([value({x: b[n, d][x][k, i, c, j] for x in B_COUNTS}) for k in range(B_INSTANCES)], float)
                spread = math.sqrt(theirs.var(ddof=1) * (1 / len(mine) + 1 / len(theirs)))
                if np.minimum(theirs, B_BATCH - theirs if theirs.max() <= B_BATCH else theirs).sum() > 200 and spread > 0:
                    worst, n_z = max(worst, abs(mine.mean() - theirs.mean()) / spread), n_z + 1
            silent += sum(int(v[c][j]["outcomes"][:, SILENT].sum() + v[c][j]["outcomes"][1, WRONG_REPAIR]) for v in own)
    rep.item("part B: events and products delivered right of my arrays lie within the spread of those of the run, none passes wrongly",
             worst < 5 and not silent, f"{OWN_B} arrays for each group, device and number of rows; {n_z} comparisons, largest gap "
             f"{worst:.1f} standard errors")


# ---------------------------------------------------------------- G. the tables
def miss_columns(z, places):
    """The columns of one_array.csv that rest on the misses, for some of the scales together; instances resampled whole."""
    missed, wrong = z["missed"][:, places].sum(axis=(1, 2, 3)), z["wrong"][:, places].sum(axis=(1, 2))
    row = {"wrong_outputs": int(wrong.sum()), "missed": int(missed.sum())}
    row |= {k: float(v) * Q for k, v in zip(("times_q", "lo", "hi"), ratio_bootstrap(missed, 2 * wrong))}
    for law, names in (("law", ("law_of_the_lines", "over_law", "over_lo", "over_hi")),
                       ("digits", ("law_of_the_digits", "over_digits", "digits_lo", "digits_hi"))):
        value = z[law][:, places].sum(axis=(1, 2))
        row |= dict(zip(names, (float(value.sum()), *map(float, ratio_bootstrap(missed, value)))))
    two = int(z["wrong"][:, places, 1].sum())
    row |= {"wrong_with_two_events": two,
            "missed_with_two_events_times_q": float(z["missed"][:, places, 1].sum() / (2 * two) * Q) if two else None}
    outcomes = z["outcomes"][:, places].sum(axis=(0, 1))
    for v, scheme in enumerate(SCHEMES):
        row |= {f"{name}_{scheme}": int(outcomes[v, at]) for name, at in (("repaired", REPAIRED), ("silent", SILENT),
                                                                          ("wrong_repair", WRONG_REPAIR))}
    return row


def tables(a, b, scales):
    one, small = [], []
    for i, (kind, share) in enumerate(CASES):
        z = a[i]
        for j in (*range(4), None):
            places = [j] if j is not None else list(range(4))
            E = z["events"][:, places].astype(float)
            mean = float(E.mean()) / BATCH
            row = {"in_common": kind, "share": share, "drift_scale": scales[i][j] if j is not None else "all", "mean_events": mean,
                   "variance_over_mean": None, "within_instances": None}
            if j is not None:
                squares, E = z["squares"][:, j] / BATCH, E[:, 0] / BATCH
                row["variance_over_mean"] = float(squares.mean() - mean ** 2) / mean
                row["within_instances"] = float((squares - E ** 2).sum() / E.sum())
            one.append(row | miss_columns(z, places))
    for n, d, (i, (kind, share)), c, (j, time) in itertools.product(ROWS, range(3), enumerate(GROUPS), range(2), enumerate(TIMES)):
        z = {k: v[:, i, c, j] for k, v in b[n, d].items()}
        good, products_ = z["outcomes"][:, 1, :RECOMPUTED].sum(axis=1), np.full(B_INSTANCES, B_BATCH)
        outcomes, share_ = z["outcomes"].sum(axis=0), [float(v) for v in ratio_bootstrap(good, products_)]
        row = {"rows": n, "device": DEVICES[d], "calibration": CALIBRATIONS[c], "in_common": kind, "share": share, "time": time,
               "events_per_product": float(z["events"].mean()) / B_BATCH, "wrong_share": float(z["wrong"].mean()) / B_BATCH,
               "delivered_right": share_[0], "lo": share_[1], "hi": share_[2]}
        for v, scheme in enumerate(SCHEMES):
            row |= {f"silent_{scheme}": int(outcomes[v, SILENT]), f"wrong_repair_{scheme}": int(outcomes[v, WRONG_REPAIR])}
        small.append(row)
    return {"one_array": one, "small_arrays": small}


def section_tables(rep, run, T, a, b):
    rep.say("G. the tables from the records")
    bad = []
    for i, z in a.items():
        ok = (z["outcomes"].sum(axis=-1) == BATCH).all() and not z["outcomes"][..., FALSE_ALARM].any()
        ok &= np.array_equal(z["wrong"].sum(axis=-1), z["outcomes"][:, :, 0, REPAIRED:].sum(axis=-1)) and not z["missed"][:, :, 0].any()
        bad += [] if ok and (z["wrong"].sum(axis=-1) <= z["some"]).all() else [i]
    for key, z in b.items():
        ok = (z["outcomes"].sum(axis=-1) == B_BATCH).all() and not z["outcomes"][..., FALSE_ALARM].any()
        bad += [] if ok and np.array_equal(z["wrong"], z["outcomes"][..., 0, REPAIRED:].sum(axis=-1)) else [key]
    rep.item("records: every output has one outcome, none is a false alarm, the wrong ones are those not right, no reference misses one "
             "event",
             not bad, f"{len(a)} cases of part A and {len(b)} of part B" + (f", not in {bad[:4]}" if bad else ""))
    keys = {"one_array": ["in_common", "share", "drift_scale"], "small_arrays": ["rows", "device", "calibration", "in_common", "time"]}
    for name in TABLES:
        before.compare_table(rep, name, T[name], read_csv(run / f"{name}.csv"), keys[name])


# ---------------------------------------------------------------- H. the gates
def section_gates(rep, run, log, T):
    rep.say("H. the gates")
    all_ = [r for r in T["one_array"] if r["drift_scale"] == "all"]
    both = [*all_, *T["small_arrays"]]
    ratio = sum(r["missed"] for r in all_) / sum(r["law_of_the_digits"] for r in all_)
    mine = {"G1": abs(ratio - 1) <= 0.1, "G2": not sum(r[f"silent_{s}"] for r in both for s in SCHEMES),
            "G3": not sum(r[f"wrong_repair_{SCHEMES[1]}"] for r in both)}
    logged = {k: v == "PASS" for k, v in re.findall(r"\] ([RG]\d\w*): (PASS|FAIL)", log)}
    kept = json.loads((run / "config.json").read_text())["gates"]
    for short, value in mine.items():
        name = next((n for n in kept if n.startswith(short + "_")), short)
        rep.item(f"{name}: mine, the log and config.json", value and logged.get(name) is True and kept.get(name) is True,
                 f"{value}, {logged.get(name)}, {kept.get(name)}" + (f"; all cases together {ratio:.4f} times the law of the digits, by "
                                                                     f"case "
                 + ", ".join(f"{r['over_digits']:.3f}" for r in all_) if short == "G1" else ""))
    rep.item("no other gate", len(kept) == len(mine) == len(logged), ", ".join(kept))
    return all(mine.values())


# ---------------------------------------------------------------- I. the Record
Least, Most, differs = staged.Least, staged.Most, staged.differs


class Text(staged.Text):
    """The Record as in the check of E29.3; the cells of its tables hold several numbers each."""

    def tables(self, known):
        found = before.record_tables(self.lines)
        self.rep.item("the Record has its two tables", [t[0] for t in found] == [k[0] for k in known], f"{len(found)} found")
        for (header, rows), (_, names, mine) in zip(found, known):
            bad, numbers = [] if [tuple(r[:names]) for r in rows] == list(mine) else ["the names of the rows"], 0
            for row in rows:
                for column, text, values in zip(header[names:], row[names:], mine.get(tuple(row[:names]), [])):
                    parts = re.findall(r"\d+(?:\.\d+)?", text)
                    numbers += len(parts)
                    if len(parts) != len(values) or any(not before.cell_equals(a, float(b)) for a, b in zip(parts, values)):
                        bad.append(f"{', '.join(row[:names])}, {column}: {text}, mine " + ", ".join(f"{v:.5g}" for v in values))
            self.rep.item(f"table '{' | '.join(header[:3])} ...'", rows and not bad,
                          f"{len(rows)} rows, {numbers} numbers, {len(bad)} cells differ" + ("; " + "; ".join(bad[:9]) if bad else ""))

    def end(self):
        own, self.own = self.own, None
        super().end()
        if own:
            says = f"(`experiments/{EXP}/independent/e19_4_check.py`; `independent_check.txt`): PASS on every item." in own.group(1)
            self.rep.item("Record: it says that R3 and R4 PASS on every item, which every item above supports", says
                          and not self.rep.failed,
                          f"{self.rep.passed} PASS, {len(self.rep.failed)} FAIL before this one")


def drift_left_by_the_calibration():
    """What the calibration of a line leaves of the variance that the drift gives the cells of level 1, with half of the variance
    of the exponents in common along an output line, over the same with independent exponents: `pcmlike`, 16 rows, one year."""
    out = []
    ones = np.concatenate([transform(16) >> s & 1 for s in range(DIGITS)]) == 1
    for i in (0, 1):
        total = np.zeros(2)
        for k in range(12):
            xi = np.random.default_rng([1943, 1, 16, 2, k]).standard_normal((DIGITS, 2, 16, 16))[:, 0]
            cells = small_cells(16, 2, normals(*GROUPS[i], DIGITS, 16, 4, np.random.default_rng([1943, 0, i, 16, 2, k])), xi)
            total += [(cells[j][1][0][ones] ** 2).mean() for j in (0, 4)]
        out.append((total[1] - total[0]) / 12)
    return out[1] / out[0]


def section_text(rep, run, log, protocol, a, b, T, h, gates_hold):
    rep.say("I. the Record (R4)")
    t = Text(rep, protocol)
    one = {(r["in_common"], r["share"], r["drift_scale"] if r["drift_scale"] == "all" else k % 5): r
           for k, r in enumerate(T["one_array"])}
    name = lambda kind, share: kind if not share else f"{kind}, {100 * share:.0f} %"  # noqa: E731
    small = {(r["rows"], r["device"], r["calibration"], r["time"], r["in_common"]): r for r in T["small_arrays"]}
    first, second = {}, {}
    for kind, share in CASES:
        r, every = [one[kind, share, j] for j in range(4)], one[kind, share, "all"]
        first[name(kind, share),] = [
            [x for v in r for x in (v["times_q"], v["mean_events"])], [every["missed_with_two_events_times_q"]],
            [every[k] for k in ("over_law", "over_lo", "over_hi")], [every[k] for k in ("over_digits", "digits_lo", "digits_hi")],
            [r[2]["variance_over_mean"]], [100 * every[f"repaired_{s}"] / every["wrong_outputs"] for s in SCHEMES]]
    kinds, pop, line = [g[0] for g in GROUPS], *CALIBRATIONS
    shown = [(16, d, c, j) for d in ("hermes2", "pcmlike") for c in (pop, line) for j in ("1 day", "1 year")] + [
        (4, "hermes1", pop, "1 day"), (4, "hermes1", pop, "1 year"), (4, "hermes2", pop, "1 year"), (4, "pcmlike", pop, "1 day"),
        (4, "pcmlike", pop, "1 year")]
    for n, d, c, j in shown:
        second[str(n), d, c, j] = [[small[n, d, c, j, g][k] for k in ("events_per_product", "delivered_right")] for g in kinds]
    t.tables([(["in common", "misses, 1/q, by the mean number of events", "at two events, 1/q", "counted over the law of the lines",
                "over the law of the digits", "variance over mean of the number of events, at about 20", "repaired by 3 / 4 references"],
               1, first), (["rows", "device", "calibration", "time", *kinds], 4, second)])

    stamps = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d:\d\d)", log, re.M)
    t.says("the run and its files", (
        f"Run `{run.name}` ({stamps[0]} to {stamps[-1]} JST): tables in `results/{EXP}/{run.name}/`, records `records/instances.npz` "
        f"(not in the history; they are attached to the releases of this repository), log `logs/{EXP}/{EXP}_{run.name}.log`. G1 to G3 "
        f"PASS.", [],
        gates_hold, ""))
    wrong = [sum(int(z["wrong"].sum()) for z in x.values()) for x in (a, b)]
    repairs = [sum(int(z["outcomes"][..., 0, WRONG_REPAIR].sum()) for z in x.values()) for x in (a, b)]
    limit = 1 - 0.05 ** (1 / sum(wrong))
    t.says("the checks", (
        "**The checks keep their properties.** Of {} wrong outputs in both parts none passes as clean with three or with four references "
        "(one-sided {} % limit {}); four references with rule 7 repair none wrongly, three references {}, {} in part A and {} in part B "
        "(`one_array.csv`, `small_arrays.csv`).", [sum(wrong), 95, limit, sum(repairs), *repairs], gates_hold,
        f"{wrong[0]} in part A, {wrong[1]} in part B"))
    missed, lines, digits = (np.concatenate([z[k].reshape(INSTANCES, -1).sum(axis=1) for z in a.values()]) for k in (
        "missed", "law", "digits"))
    t.says("the misses against both laws", (
        "**The misses of one reference follow the law of the digits, not that of the lines** (part A; `one_array.csv`, s_0 and s_128 "
        "together, all four scales of a case in the last columns): over all cases {} misses are {} ({} to {}) times the first and {} ({} "
        "to {}) times the second. The cases are compared at about the same number of events, not at the same time: the drift scale for "
        "about one event is {} without a common part and {} for an output line with {} %.",
        [int(missed.sum()), *map(float, ratio_bootstrap(missed, digits)), *map(float, ratio_bootstrap(missed, lines)), h["scales"][0][0],
         h["scales"][2][0], 50], ratio_bootstrap(missed, lines)[1] > 1, "resampled over the 168 arrays"))
    every = {c: one[(*c, "all")] for c in CASES}
    outside = [1 - 1 / every[c]["over_law"] for c in (("output line", 0.5), ("block", 0.5))]
    ratio = [r["over_digits"] for r in every.values()]
    without = [c for c, r in every.items() if not r["digits_lo"] <= 1 <= r["digits_hi"]]
    free = every["independent", 0.0]
    t.says("what lies outside the law of the lines, and what that of the digits is", (
        "Without a common part the law of the lines is close (E19.2, E19.3), with half of the variance in common along an output line or "
        "in a block about half of the misses are outside it. Lines that share exponents, and a line whose residuals add up, are wrong "
        "together for the same input bits, which only the law of the digits has. By case the ratio to this law is {} to {}; for an "
        "output line its interval does not contain 1. It is no closed form: it takes the sums of every digit from {} other inputs of the "
        "same array, and where the events of a transform lie in one digit it gives what was seen there.", [min(ratio), max(ratio), BATCH],
        free["over_lo"] < 1 < free["over_hi"] and all(0.45 < x < 0.6 for x in outside) and without == [("output line", 0.1),
                                                                                                       ("output line", 0.5)],
        "outside the law of the lines: " + ", ".join(f"{100 * x:.0f} %" for x in outside)))

    # about 20 events
    half = [("output line", 0.5), ("input line", 0.5), ("block", 0.5)]
    at20 = [one[(*c, 2)] for c in half]
    few, many, held = [], [], []
    for c in half:
        z = a[CASES.index(c)]
        m, w = z["missed"][:, 2].sum(axis=-1), z["wrong"][:, 2]       # instances by classes
        few.append(100 * float(m[:, :4].sum() / m.sum()))
        top, bottom = int(m[:, 4].sum()), 2 * int(w[:, 4].sum())
        many += [top / bottom * Q, *(Q * x for x in before.exact_interval(top, bottom))]
        held.append(100 * float(np.sort(m.sum(axis=1))[::-1][:2].sum() / m.sum()))
    last = [one[(*c, 3)] for c in CASES]
    tenth = [one[kind, 0.1, 2]["times_q"] for kind in ("output line", "input line", "block")]
    free20 = [one["independent", 0.0, j] for j in (2, 3)]
    start = (
        "**A mean of about 20 events is no longer enough.** Without a common part the misses are at 1/q from a mean of about 20 events on. "
        "With half of the variance in common they are still {}/q ({} to {}) at {} events along an output line, {}/q ({} to {}) at {} "
        "along an input line and {}/q ({} to {}) at {} in a block. The events are spread unevenly over instances and inputs, with a "
        "variance of up to {} times the mean there, so that transforms with few events stay frequent. {} % to {} % of these misses come "
        "from transforms with fewer than {} events; those with {} and more miss {}/q ({} to {}) for an output line, {}/q ({} to {}) for "
        "an input line and {}/q ({} to {}) for a block (`records/instances.npz`, exact {} % intervals). ")
    end = (" At about 80 events every case is at {}/q to {}/q, and the interval of each contains 1/q. With a tenth of the variance in "
           "common the misses at about 20 events are {}/q to {}/q.")
    values = [x for r in at20 for x in (r["times_q"], r["lo"], r["hi"], r["mean_events"])]
    values += [max(r["variance_over_mean"] for r in at20), min(few), max(few), CLASSES[-1][0], CLASSES[-1][0], *many, 95]
    close = [min(r["times_q"] for r in last), max(r["times_q"] for r in last), min(tenth), max(tenth)]
    holds = all(r["lo"] <= 1 <= r["hi"] for r in (*free20, *last)) and all(r["lo"] > 1 for r in at20)
    detail = "the two arrays with the most misses hold {:.0f}, {:.0f} and {:.0f} % of them for output line, input line and block"
    detail = detail.format(*held)
    t.says("about 20 events", (
        start + "For an output line two of the {} instances hold {} % of them, so the rate belongs to these draws." + end,
        [*values, INSTANCES, held[0], *close], holds, detail), (
        start + "For an output line one or two of the {} instances hold half of the misses, so the rates belong to these draws." + end,
        [*values, INSTANCES, *close], False, detail))

    # small arrays
    right = {k: r["delivered_right"] for k, r in small.items()}
    fours = min(v for k, v in right.items() if k[0] == 4 and k[2] == line)
    head = ("**On small arrays with fitted devices a common part changes how often a product is right, not what the checks do** (part B; "
            "events of a product and the share delivered right by four references with rule 7; `small_arrays.csv`; ")
    none = max(v for k, v in right.items() if k[:2] == (16, "hermes1")) == 0
    day = min(right[4, "hermes2", pop, "1 day", g] for g in kinds)
    detail = f"smallest share {fours:.5f}; `hermes2` on 4 rows after a day {day:.5f}; `hermes1` on 16 rows delivers none: {none}"
    checks = not any(r[f"silent_{s}"] for r in T["small_arrays"] for s in SCHEMES)
    t.says("what the table of small arrays shows", (
        head + "left out are rows of 4 with calibrated lines, which deliver at least {} in every case, `hermes2` on 4 rows after a day, at "
        "least {}, and `hermes1` on 16 rows, which delivers none):", [Least(fours), Least(day)], checks and none, detail), (
        head + "rows of 4 with calibrated lines are left out, they deliver at least {} in every case):", [Least(fours)],
        checks, detail))
    change = {(n, c, g): max(((abs(right[n, d, c, j, g] - right[n, d, c, j, "independent"]), right[n, d, c, j, g]
                               < right[n, d, c, j, "independent"], d, j) for d in DEVICES for j in TIMES), key=lambda v: v[0])
              for n in ROWS for c in CALIBRATIONS for g in kinds[1:]}
    worst = max(((right[n, d, c, j, "independent"] - right[n, d, c, j, g], n, d, c, j, g) for n in ROWS for d in DEVICES
                 for c in CALIBRATIONS for j in TIMES for g in ("output line", "block")))
    hour = [right[16, "pcmlike", pop, "1 h", g] for g in ("independent", "output line", "block")]
    month = [right[16, "pcmlike", line, "30 days", g] for g in ("output line", "independent")]
    input_line = max(v[0] for k, v in change.items() if k[2] == "input line")
    four = max((right[4, d, pop, j, "independent"] - right[4, d, pop, j, g], d, g, j) for d in DEVICES for j in TIMES for g in kinds[1:])
    fewer = all(small[16, d, line, j, "output line"]["events_per_product"] < small[16, d, line, j, "independent"]["events_per_product"]
                for d in DEVICES for j in list(TIMES)[1:])
    left = drift_left_by_the_calibration()
    opened = ("A part in common along an output line or in a block costs most where the line is not calibrated: the deviations of a line "
              "add up, and `pcmlike` on 16 rows with the population calibration falls ")
    middle = (" With lines calibrated at the time of the read the calibration takes the common part of an output line away. Since the "
              "variance of a cell is kept, half of it is then gone, and the arrays have fewer events than with independent exponents; "
              "delivered right are {} against {} for `pcmlike` on 16 rows after {} days. A part in common along an input line changes "
              "the share by at most {}. On 4 rows with the population calibration the largest loss is {}, `pcmlike` with blocks after a "
              "year.")
    values = [*month, 30, Most(input_line), four[0]]
    holds = worst[2:5] == ("pcmlike", pop, "1 h") and four[1:] == ("pcmlike", "block", "1 year") and fewer and 0.35 < left < 0.65
    detail = (f"after an hour {hour[0]:.4f}, output line {hour[1]:.4f}, block {hour[2]:.4f}; the calibration leaves {left:.2f} of the "
              f"variance of the drift; input line at most {input_line:.4f}")
    t.says("what a common part does to small arrays", (
        opened + "after an hour from {} to {} with a part in common along an output line and to {} with blocks." + middle,
        [*hour, *values], holds, detail), (
        opened + "from {} to {} after an hour." + middle, [*hour[:2], *values], holds, detail))

    # what this says, limits
    many_wrong = [sum(r["many"] for v in h["A"].values() for r in v), sum(int(r["wrong"].sum()) for v in h["A"].values() for r in v)]
    opening = ("**What this says**: that wrong values in one to three outputs (one to four with four references) are seen is proven and "
               "does not rest on independent cells. For more wrong outputs a miss needs every sum at 0, about 1/q^3 for three "
               "references; these outputs cannot test that")
    closing = (" A mean number of events from which one reference misses 1/q does depend on them; such a number (E7.1, E7.2) must be "
               "given for the events of a transform, or with the assumption of independent exponents. No measured size of a common part "
               "is known to us; {} % and {} % are assumptions.")
    check = check_of(16, 24)
    minors = all(determinant(check.C[:k][:, list(c)]) for k in (3, 4) for c in itertools.combinations(range(16), k))
    detail = f"{many_wrong[0]} of {many_wrong[1]} wrong outputs of the arrays built again have more than three wrong values"
    t.says("what this says", (
        opening + "; they show only that with a common part at most {} of all wrong outputs are missed ({} %)." + closing,
        [limit, 95, 10, 50], minors and Q ** -3 < limit, detail), (
        opening + ", they show only that a common part does not raise it above {}." + closing, [limit, 10, 50],
        False, detail + "; the limit is that for all wrong outputs, not for those with more than three wrong values"))
    t.says("the limits", (
        "**Limits**: normal exponents, one part in common at a time; only the exponents have it, not the programming errors or the "
        "noise. One geometry in part A.", [], True, ""))
    t.end()


def determinant(m):
    """Whether a small matrix can be inverted mod q."""
    m = [[int(v) for v in row] for row in m]
    for k in range(len(m)):
        at = next((i for i in range(k, len(m)) if m[i][k] % Q), None)
        if at is None:
            return False
        m[k], m[at] = m[at], m[k]
        inverse = pow(m[k][k], -1, Q)
        for i in range(k + 1, len(m)):
            f = m[i][k] * inverse % Q
            m[i] = [(x - f * y) % Q for x, y in zip(m[i], m[k])]
    return True


# ---------------------------------------------------------------- the whole check, planted errors
def fixed_part(rep, h, run):
    section_draws(rep)
    section_scales(rep, h, run)


def compare(rep, run, log_path, protocol, h, a, b, fixed=fixed_part):
    log = log_path.read_text()
    section_run(rep, run, log)
    fixed(rep, h, run)
    section_rebuilt(rep, h, a, b)
    T = tables(a, b, h["scales"])
    section_tables(rep, run, T, a, b)
    passed = section_gates(rep, run, log, T)
    section_text(rep, run, log, protocol.read_text(), a, b, T, h, passed)


def selftest(folder, run, log_path, h, a, b):
    """Every planted error is made in a fresh copy of the run, its log, the protocol or the records, and has to make items fail
    that pass without it."""
    rep = Report()
    rep.say(f"{EXP} self-test of the independent check, copies of {run.name}")

    def results(name, change=None, spoil=None):
        base = folder / name
        shutil.rmtree(base, ignore_errors=True)
        copy = base / run.name
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns("partial", "records", "independent_check.txt"))
        log, protocol, x, y = base / log_path.name, base / "protocol.md", a, b
        shutil.copy(log_path, log)
        shutil.copy(ROOT / PROTOCOL, protocol)
        if spoil:
            x, y = ({c: {k: v.copy() for k, v in d.items()} for c, d in z.items()} for z in (a, b))
            spoil(x, y)
        if change:
            change(copy, log, protocol)
        q = Report(quiet=True)
        compare(q, copy, log, protocol, h, x, y, section_scales_only)
        return q

    def section_scales_only(q, h_, run_):
        section_scales(q, h_, run_)
    clean = results("unchanged")
    at_first = {v for v in clean.lines if v.startswith("FAIL")}
    rep.item("the unchanged copy: items that fail also in the run itself, not counted below", True,
             f"{clean.passed} PASS, {len(clean.failed)} FAIL {clean.failed or ''}".strip())

    def planted(name, text, **how):
        q = results(name, **how)
        found = [v[6:] for v in q.lines if v.startswith("FAIL") and v not in at_first and "every item above supports" not in v]
        rep.item(f"planted: {text}", found, f"{len(found)} items fail: " + " | ".join(v[:100] for v in found[:4]) + (
            " | ..." if len(found) > 4 else "") if found else "not caught")
    k = of_case(2)[0]

    def one_event(x, _):
        x[2]["events"][k, 1] += 1

    def groups(_, y):
        z = y[16, 2]
        for name in B_COUNTS:
            z[name][:, [1, 3]] = z[name][:, [3, 1]]

    def law(x, _):
        x[6]["digits"][of_case(6)[1], 2] *= 1.001

    def silent(_, y):
        y[4, 1]["outcomes"][5, 0, 0, 4, 1, [REPAIRED, SILENT]] += np.array([-1, 1])

    def row(name, column, new, **where):
        return lambda c, *_: edit_cell(c / f"{name}.csv", where, column, new)
    planted("a_event", "one event more in one array of the records", spoil=one_event)
    planted("b_groups", "output line and block exchanged for one device", spoil=groups)
    planted("c_law", "the law of the digits of one array 0.1 % too high in the records", spoil=law)
    planted("d_silent", "one repaired output counted as clean with four references", spoil=silent)
    planted("e_interval", "an interval over the inputs in place of one over the arrays", change=row(
        "one_array", "hi", "71.512", in_common="independent", drift_scale="0.00596"))
    planted("f_spread", "the variance within the arrays in place of that over all", change=row(
        "one_array", "variance_over_mean", "13.624", in_common="input line", share="0.5", drift_scale="0.00744"))
    planted("g_scale", "a drift scale", change=row("one_array", "drift_scale", "0.00104", in_common="output line", share="0.5",
                                                   drift_scale="0.00103"))
    planted("h_small", "a share of small_arrays.csv", change=row("small_arrays", "delivered_right", "0.8559", rows="16", device="pcmlike",
                                                                 calibration=CALIBRATIONS[1], in_common="output line", time="30 days"))
    planted("i_gate", "G2 false in config.json", change=lambda c, *_: edit(
        c / "config.json", '"G2_no_silent_output": true', '"G2_no_silent_output": false'))
    planted("j_log", "a number of a table of the log", change=lambda c, log, p: edit(log, " 355702 ", " 355720 "))
    planted("k_table", "a cell of the first table of the Record", change=lambda c, log, p: edit(
        p, "2.30 (1.36 to 3.15)", "2.30 (1.36 to 3.51)"))
    planted("l_number", "a number of a sentence", change=lambda c, log, p: edit(p, "17 645 790", "17 654 790"))
    planted("m_words", "both laws exchanged in a sentence", change=lambda c, log, p: edit(
        p, "follow the law of the digits, not that of the lines", "follow the law of the lines, not that of the digits"))
    planted("n_more", "a sentence that nothing supports", change=lambda c, log, p: p.write_text(
        p.read_text() + "\n- A block of 32 x 32 cells gives the same.\n"))
    rep.total()
    return 0 if not rep.failed else 1


def main():
    ap = argparse.ArgumentParser(description="Independent check of E19.4 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E19.4/<run>")
    ap.add_argument("--cache", help="directory for my rebuilt arrays")
    ap.add_argument("--selftest", metavar="DIR", help="plant errors in copies under DIR; nothing is written into the run")
    args = ap.parse_args()
    run = Path(args.run).resolve()
    log_path = ROOT / "logs" / EXP / f"{EXP}_{run.name}.log"
    a, b = load_records(run)
    h = heavy(args.cache)
    if args.selftest:
        return selftest(Path(args.selftest), run, log_path, h, a, b)
    rep = Report()
    rep.say(f"{EXP} independent check of {run.name}")
    compare(rep, run, log_path, ROOT / PROTOCOL, h, a, b)
    rep.total()
    (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n", encoding="utf-8")
    return 0 if not rep.failed else 1


if __name__ == "__main__":
    sys.exit(main())
