#!/usr/bin/env python3
"""Independent check of E29.3 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E29.3, with those of E29, E29.2, E25, E25.3 and E27.2 for the
staging, the cells, the noise and rule 7. The transforms in stages, the cells with their noise and their
calibrations, the array, the decisions and the tables are mine. From E25 I take the means of the population
(and its deviations only to compare them with mine), from src/pcm_ntt the fits of the devices, from the
checks of E25.3 and E29.2 the comparison of tables and the transforms of the standards. Run it from the top
of the repository:

    python3 -B experiments/E29.3/independent/e29_3_check.py --run results/E29.3/<run> [--cache DIR]

It writes <run>/independent_check.txt: one line per item, PASS or FAIL with the numbers, and the total.
`--selftest DIR` plants errors in copies under DIR and shows that the items catch them; it writes nothing
into the run.

What I check:
 A. the run: its plan, the hashes of the code, the tables of the log against the csv files;
 B. the transforms: the stages of the six systems, with the products between them, against the direct matrix,
    and that against Algorithm 9 of FIPS 203 and Algorithm 41 of FIPS 204; the references of every stage;
 C. the cells: with the one draw of E25 put back those of E29 and E29.2; both calibrations per line from
    their definition, a least-squares line through the cells of every output line, and the mean of many reads;
 D. instances built again from their seeds, one for every system, device and calibration, with every law and
    time: every count of the records. Every transform that three references deliver wrong is built again too;
 E. the same instances with a noise of my own, and the number of events that the definition gives for the
    recorded inputs, from the normal distribution; for some with a draw for every cell and conversion;
 F. system.csv and summary.csv from the records, every column, those with the noise kept from the records of
    E29 and E29.2;
 G. the gates;
 H. the Record: its three tables cell by cell, and every sentence with its numbers and its words from my
    values. A number that no sentence holds is a failure.

The protocol does not say in which order the noise is drawn; I found it by trying orders against the
records: for every stage and input digit one array of single-precision normals, lines (slice by slice) by
sub-transforms. The stages of E29 and E29.2 have their products before a stage, those of the two systems of
smaller arrays after it, and the sub-transforms stand in that order; without this the counts agree only
within their statistical error.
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


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


before = load_module("e25_3_check", "experiments/E25.3/independent/e25_3_check.py")    # report, tables, intervals, text
standards = load_module("e29_2_check", "experiments/E29.2/independent/e29_2_check.py")  # the algorithms of the standards
E25, MODELS = standards.E25, standards.E25.MODELS
Report, read_csv, cell_equals, edit, edit_cell = (before.Report, before.read_csv, before.cell_equals, before.edit, before.edit_cell)

EXP = "E29.3"
PROTOCOL = "experiments/E29.3/E29_3_protocol.md"
E29, E29_2 = "results/E29/20261225_2249", "results/E29.2/20261229_2257"
DEVICES = ["hermes1", "hermes2", "pcmlike"]
CALIBRATIONS = ["population", "per line, no noise", "per line, one read"]
TIMES = {"0": 0.0, "1 h": 3600.0, "1 day": 86400.0, "30 days": 2592000.0, "1 year": 31536000.0}
INSTANCES, BATCH = 64, 128
RIGHT, REPAIRED, RECOMPUTED, SILENT, WRONG_REPAIR, FALSE_ALARM = range(6)
SCHEMES = ["3 references", "4 references, rule 7"]
COUNTS = ("events", "erroneous", "missed_by_s0", "blocks", "wrong", "without_recomputing")
MY_SEED = 29301


# ---------------------------------------------------------------- the transforms in stages
def powers(base, exponents, q):
    """base^e mod q for a table of exponents."""
    exponents, column = np.asarray(exponents), [1]
    for _ in range(int(exponents.max(initial=0))):
        column.append(column[-1] * base % q)
    return np.array(column, dtype=np.int64)[exponents]


class System:
    """A transform of n points in stages: y_k = sum_j x_j base^(j (2k + 1)), base a 2n-th root of unity, for the
    two standards, and sum_j x_j base^(jk), base an n-th root, for 7681."""

    def __init__(self, i, name, q, base, n, odd, radices, parts, laws, seed, products_after=False):
        self.i, self.name, self.q, self.base, self.n, self.odd, self.radices = i, name, q, base, n, odd, radices
        self.parts, self.laws, self.seed, self.products_after = parts, laws, seed, products_after
        self.bits, self.order = q.bit_length(), 2 * n if odd else n
        if pow(base, self.order // 2, q) != q - 1:
            raise ValueError("the order of the root")
        self.F = []                                                   # the matrices that the arrays hold
        for s, r in enumerate(radices):
            row = self.k(np.arange(r)) if s == 0 else (2 if odd else 1) * np.arange(r)
            self.F.append(powers(base, np.outer(row, np.arange(r)) * (n // r) % self.order, q))
        self.C = [np.array([[pow(int(g), -k, q) for g in F[:, 1]] for k in range(4)], dtype=np.int64) for F in self.F]
        self.A = np.unique([v * pow(2, e, q) % q for e in range(2 * self.bits - 1) for v in (1, -1)])
        self.per_transform = parts * sum(n // r for r in radices)

    def k(self, v):
        """The factor of the output in the exponent."""
        return 2 * v + 1 if self.odd else v

    def direct(self):
        return powers(self.base, np.outer(self.k(np.arange(self.n)), np.arange(self.n)) % self.order, self.q)

    def stages(self, x):
        """The inputs of the sub-transforms of every stage, (r, sub-transforms, columns of x), every stage on right
        outputs of the one before; the outputs of the last one stay in self.y. `products_after`: every output of a
        stage is multiplied as soon as it is there; otherwise the inputs of the next stage are."""
        n, q, B, done = self.n, self.q, x.shape[1], 1
        V = x.reshape(n, 1, B)                                        # [inputs still to come, outputs so far, column]
        self.products = 0
        for s, r in enumerate(self.radices):
            left = n // (done * r)
            U, digits = V.reshape(r, left, done, B), list(self.radices[s + 1:])
            if s and not self.products_after:
                # the sequence of done r points has the root base^left; input j of output k' so far
                T = powers(self.base, np.outer(np.arange(r), self.k(np.arange(done))) * left % self.order, q)
                self.products += int((T != 1).sum()) * left
                U = U * T[:, None, :, None] % q
            order = np.arange(left)
            if not self.products_after and digits:                    # the sub-transforms with the first digit running first
                order = order.reshape(digits).transpose().ravel()
            yield s, U[:, order].reshape(r, left * done, B)
            Y = np.tensordot(self.F[s], U, axes=(1, 0)) % q           # [output, inputs still to come, outputs so far, column]
            if self.products_after and left > 1:
                row = self.k(np.arange(r)) if s == 0 else (2 if self.odd else 1) * np.arange(r)
                T = powers(self.base, np.outer(row, np.arange(left)) * done % self.order, q)
                self.products += int((T != 1).sum()) * done
                Y = Y * T[:, :, None, None] % q
            V, done = Y.transpose(1, 0, 2, 3).reshape(left, r * done, B), done * r
        self.y = V.reshape(n, B)


SMALL_LAWS = {"ML-KEM": "CBD(2)", "ML-DSA": "uniform(2)"}
SYSTEMS = [
    System(0, "7681, stages of 16", 7681, 5685, 256, False, (16, 16), 1, ["uniform"], lambda d, c, r, k, s: [2900, d, c, r, k, s]),
    System(1, "7681, stages of 4", 7681, 5685, 256, False, (4,) * 4, 1, ["uniform"], lambda d, c, r, k, s: [2900, d, c, r, k, s]),
    System(2, "ML-KEM, stages of 16 and 8", 3329, 17, 128, True, (16, 8), 2, ["CBD(2)", "uniform"],
           lambda d, c, r, k, s: [2920, 0, d, c, k, s]),
    System(3, "ML-DSA, stages of 16", 8380417, 1753, 256, True, (16, 16), 1, ["uniform(2)", "uniform"],
           lambda d, c, r, k, s: [2920, 1, d, c, k, s]),
    System(4, "ML-KEM, stages of 4, 4 and 8", 3329, 17, 128, True, (4, 4, 8), 2, ["CBD(2)", "uniform"],
           lambda d, c, r, k, s: [2932, 4, d, c, k, s], True),
    System(5, "ML-DSA, stages of 4", 8380417, 1753, 256, True, (4,) * 4, 1, ["uniform(2)", "uniform"],
           lambda d, c, r, k, s: [2932, 5, d, c, k, s], True)]
CASES = [(i, d, h) for i in range(6) for d in range(3) for h in range(3)]


# ---------------------------------------------------------------- cells, noise, calibrations
_levels = {}


def population(d):
    """The means of both levels at the five times, from many cells."""
    if d not in _levels:
        _levels[d] = [(float(m[0]), float(m[1])) for m in E25.calibration(DEVICES[d], 1)]
    return _levels[d]


def line_through(w, G, lowest, highest):
    """Offset and gain of every line, by least squares on its cells; a line whose cells all hold one level takes the
    quantity that they do not give from the population."""
    u, g = w.mean(axis=1, keepdims=True), G.mean(axis=1, keepdims=True)
    square, both = ((w - u) ** 2).sum(axis=1, keepdims=True), ((w - u) * (G - g)).sum(axis=1, keepdims=True)
    two, ones = square > 0, (square == 0) & (u > 0)
    gain = np.where(two, both / np.where(two, square, 1), np.where(ones, g - lowest, highest - lowest))
    return np.where(two, g - gain * u, np.where(ones, lowest, g)), gain


class Cells:
    """The arrays of one instance, one for each stage: at every time the deviations D of the cells without noise and the
    variances V of the noise of one conversion, in levels, lines (slice by slice) by inputs."""

    def __init__(self, system, d, h, k):
        m, self.D, self.V, self.kept, self.w, self.G, self.sigma, self.one = MODELS[DEVICES[d]], [], [], [], [], [], [], []
        for s, F in enumerate(system.F):
            r = len(F)
            rng = np.random.default_rng(system.seed(d, min(h, 1), r, k, s))
            w = np.concatenate([F >> b & 1 for b in range(system.bits)]).astype(float)
            draws = np.array([[rng.standard_normal((r, r)) for _ in range(3)] for _ in range(system.bits)])
            xi, zeta, eta = (draws[:, i].reshape(-1, r) for i in range(3))
            programmed = np.maximum(w + m.sigma_prog(w) * xi, 0)
            mean, spread = m.nu_params(w)
            per_time = []
            for t, (lowest, highest) in zip(TIMES.values(), population(d)):
                G = programmed * ((t + m.t0_s) / m.t0_s) ** -np.abs(mean + spread * zeta)
                sigma = G * m.q_read(programmed) * math.sqrt(math.log((t + m.t0_s + m.t_read_s) / (2 * m.t_read_s)))
                once = np.maximum(G + sigma * eta, 0)                 # the one draw of E25, a read of its own here
                offset, gain = ((lowest, highest - lowest) if h == 0 else
                                line_through(w, G if h == 1 else once, lowest, highest))
                kept_offset, kept_gain = (lowest, highest - lowest) if h == 0 else line_through(w, once, lowest, highest)
                per_time.append(((G - offset) / gain - w, (sigma / gain) ** 2, (once - kept_offset) / kept_gain - w, G, sigma, once))
            for name, values in zip(("D", "V", "kept", "G", "sigma", "one"), zip(*per_time)):
                getattr(self, name).append(values)
            self.w.append(w)


def inputs(system, law, rng, transforms=BATCH):
    """Residues, one part of a polynomial in a column; part p of polynomial t is column p x transforms + t."""
    shape = system.n, system.parts * transforms
    if system.laws[law] == "uniform":
        return rng.integers(0, system.q, shape)
    if system.laws[law] == "CBD(2)":
        ones = rng.integers(0, 2, (4,) + shape)
        return (ones[0] + ones[1] - ones[2] - ones[3]) % system.q
    return rng.integers(-2, 3, shape) % system.q


# ---------------------------------------------------------------- decisions
def decide(system, s, S, rule_7):
    """What a check takes off the outputs with these syndromes: corrections, clean, repaired. One wrong output of any
    value at a place that all references agree on; with four references also two with values in A, for which I solve the
    first two syndromes at every pair of places, but not two equal ones half a turn apart."""
    q, C = system.q, system.C[s]
    r = C.shape[1]
    S = S if rule_7 else S[:3]
    fix, clean, done = np.zeros((r, S.shape[1]), dtype=np.int64), ~S.any(axis=0), np.zeros(S.shape[1], bool)
    for i in range(r):
        here = (S[0] != 0) & (S == S[0] * C[:len(S), i, None] % q).all(axis=0)
        fix[i, here] = S[0, here]
        done |= here
    if rule_7:
        rest = np.flatnonzero(~clean & ~done)
        T, found = S[:, rest], np.zeros(len(rest), int)
        for i, j in itertools.combinations(range(r), 2):
            a = (T[1] - T[0] * C[1, j]) % q * pow(int(C[1, i] - C[1, j]) % q, -1, q) % q
            b = (T[0] - a) % q
            ok = (a != 0) & (b != 0) & ((a * C[2, i] + b * C[2, j]) % q == T[2]) & ((a * C[3, i] + b * C[3, j]) % q == T[3])
            ok[ok] = np.isin(a[ok], system.A) & np.isin(b[ok], system.A)
            found += ok
            if j - i == r // 2:
                ok &= a != b
            fix[i, rest[ok]], fix[j, rest[ok]], done[rest[ok]] = a[ok], b[ok], True
        if found.max(initial=0) > 1:
            raise ValueError("two pairs with the same four syndromes")
    return fix, clean, done


# ---------------------------------------------------------------- one batch of transforms through the arrays
def transforms(system, cells, j, x, rng, each_cell=False, expected=None):
    """Every count of the records for the columns of x at time j. The noise: a normal number for every line and
    conversion with the variance of its cells that see a one, or with `each_cell` one for every cell and conversion.
    `expected` collects the mean and the variance of the number of events for these inputs."""
    B, stages = x.shape[1] // system.parts, len(system.radices)
    out = dict(events=[], erroneous=[], missed_by_s0=[], blocks=np.zeros((stages, 2, 6), int), repairs=[])
    failed, again = np.zeros((4, B), bool), np.zeros((2, B), bool)
    for s, U in system.stages(x):
        r = system.radices[s]
        u = U.reshape(r, -1)
        of, D, V = np.arange(u.shape[1]) % B, cells.D[s][j].astype(np.float32), cells.V[s][j].astype(np.float32)
        slices, output = np.divmod(np.arange(len(D)), r)
        e, events = np.zeros((r, u.shape[1]), dtype=np.int64), 0
        for d in range(system.bits):
            ones = (u >> d & 1).astype(np.float32)
            mean, variance = D @ ones, V @ ones
            if each_cell:
                noise = sum(np.sqrt(V[:, b, None]) * ones[b] * rng.standard_normal(mean.shape, dtype=np.float32) for b in range(r))
            else:
                noise = np.sqrt(variance) * rng.standard_normal(mean.shape, dtype=np.float32)
            R = mean + noise
            line, c = np.nonzero(np.abs(R) > 0.5)
            events += len(line)
            if len(line):
                value = np.rint(R[line, c]).astype(np.int64) * powers(2, slices[line] + d, system.q) % system.q
                np.add.at(e, (output[line], c), value)
            if expected is not None:
                sd = np.sqrt(np.maximum(variance.astype(float), 1e-24))
                p = before.normal_below((mean - 0.5) / sd) + before.normal_below((-mean - 0.5) / sd)
                expected += [float(p.sum()), float((p * (1 - p)).sum())]
        e %= system.q
        wrong, S = e.any(axis=0), system.C[s] @ e % system.q
        missed = wrong & (S[0] == 0)
        for name, value in (("events", events), ("erroneous", int(wrong.sum())), ("missed_by_s0", int(missed.sum()))):
            out[name].append(value)
        failed[2, of[wrong]], failed[3, of[missed]] = True, True
        for v in range(2):
            fix, clean, done = decide(system, s, S, v == 1)
            good = (fix == e).all(axis=0)
            verdict = np.where(clean, np.where(wrong, SILENT, RIGHT), np.where(
                done, np.where(good, REPAIRED, WRONG_REPAIR), np.where(wrong, RECOMPUTED, FALSE_ALARM)))
            out["blocks"][s, v] = np.bincount(verdict, minlength=6)
            failed[v, of[(verdict == SILENT) | (verdict == WRONG_REPAIR)]] = True
            again[v, of[verdict >= RECOMPUTED]] = True
            if v == 0:
                for c in np.flatnonzero(verdict == WRONG_REPAIR):
                    out["repairs"].append((s, int(np.count_nonzero(e[:, c])), bool(np.isin(e[e[:, c] > 0, c], system.A).all())))
    out["wrong"], out["without_recomputing"] = failed.sum(axis=1), (~again).sum(axis=1)
    return {k: np.array(v) if k in COUNTS else v for k, v in out.items()}


def seeds(kind, i, d, h, k, law, j):
    return np.random.default_rng([{"inputs": 2931, "noise": 2930}[kind], i, d, h, k, law, j])


def instance_of(i, d, h):
    """The instance that I build again for a case: spread over the 64."""
    return (7 * i + 19 * d + 11 * h + 5) % INSTANCES


# ---------------------------------------------------------------- the long part, kept in a cache
def load_records(run):
    with np.load(run / "records" / "instances.npz") as z:
        return {(i, d, h): {n: z[f"{i}_{DEVICES[d]}_{h}__{n}"] for n in COUNTS} for i, d, h in CASES}


def heavy(new, cache):
    """My instances: `again` from the seeds of the run, `mine` with my own noise, `repairs` every transform batch with a
    wrong repair, `cells` a draw for every cell; every part once, kept in the cache."""
    def once(name, work):
        path = Path(cache) / f"{name}.pkl" if cache else None
        if path and path.exists():
            return pickle.loads(path.read_bytes())
        value = work()
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pickle.dumps(value))
        return value

    def case(i, d, h):
        system, k, again, mine = SYSTEMS[i], instance_of(i, d, h), {}, {}
        cells = Cells(system, d, h, k)
        for law, j in itertools.product(range(len(system.laws)), range(len(TIMES))):
            x = inputs(system, law, seeds("inputs", i, d, h, k, law, j))
            expected = [] if j in (1 + (i + d) % 2, 4) else None
            r = transforms(system, cells, j, x, seeds("noise", i, d, h, k, law, j), expected=expected)
            again[law, j] = {**r, "expected": np.array(expected).reshape(-1, 2).sum(axis=0) if expected is not None else None}
            if j in (2, 3 + (d + h + 1) % 2):
                mine[law, j] = transforms(system, cells, j, x, np.random.default_rng([MY_SEED, i, d, h, k, law, j]))
        return dict(k=k, again=again, mine=mine)
    out = {"cases": {}}
    for i, d, h in CASES:
        out["cases"][i, d, h] = once(f"case_{i}_{d}_{h}", lambda: case(i, d, h))
        print(f"    {SYSTEMS[i].name}, {DEVICES[d]}, {CALIBRATIONS[h]}", file=sys.stderr, flush=True)

    def wrong_repairs():
        found = {}
        for (i, d, h), z in new.items():
            for k, law, j in np.argwhere(z["blocks"][..., 0, WRONG_REPAIR].sum(axis=-1) > 0).tolist():
                x = inputs(SYSTEMS[i], law, seeds("inputs", i, d, h, k, law, j))
                found[i, d, h, k, law, j] = transforms(SYSTEMS[i], Cells(SYSTEMS[i], d, h, k), j, x, seeds("noise", i, d, h, k, law, j))
        return found
    out["repairs"] = once("wrong_repairs", wrong_repairs)

    def every_cell():
        found = {}
        for i, system in enumerate(SYSTEMS):
            d, h, j = (2, 0, 2) if i in (0, 2, 3) else (0, 2, 3)      # some events on 16 rows, and on 4
            cells, x = Cells(system, d, h, 9), inputs(system, len(system.laws) - 1, np.random.default_rng([MY_SEED, 1, i]), 24)
            expected = []
            r = transforms(system, cells, j, x, np.random.default_rng([MY_SEED, 2, i]), each_cell=True, expected=expected)
            found[i] = r["events"].sum(), *np.array(expected).reshape(-1, 2).sum(axis=0)
        return found
    out["every cell"] = once("every_cell", every_cell)
    return out


# ---------------------------------------------------------------- A. the run
PLAN = {"BATCH": BATCH, "CALIBRATIONS": CALIBRATIONS, "CELL_BITS": 1, "CELL_SEED": 2932, "DAC_BITS": 1, "DEVICES": DEVICES,
        "INPUT_SEED": 2931, "INSTANCES": INSTANCES, "NOISE_SEED": 2930, "RADIX": {s.name: s.radices[0] for s in SYSTEMS[:2]},
        "SMALL": {s.name: list(s.radices) for s in SYSTEMS[4:]}, "SYSTEMS": {s.name: s.laws for s in SYSTEMS}}
TABLES = ("system", "summary")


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
    done = re.findall(r"^cases done: (\d+) of (\d+)$", "\n".join(text), re.M)
    rep.item("log: every case done, the last line says so", done and done[-1] == (str(len(CASES)),) * 2 and text[-1] == "done",
             " of ".join(done[-1]) if done else "")


# ---------------------------------------------------------------- B. the transforms
def section_transforms(rep):
    rep.say("B. the transforms")
    rng, hold = np.random.default_rng(29302), []
    for name, algorithm, system in (("ML-KEM: Algorithm 9 of FIPS 203", standards.fips203_algorithm_9, SYSTEMS[2]),
                                    ("ML-DSA: Algorithm 41 of FIPS 204", standards.fips204_algorithm_41, SYSTEMS[3])):
        f = np.concatenate([np.eye(256, dtype=np.int64), rng.integers(0, system.q, (256, 64))], axis=1)
        place, y = [standards.reversed_bits(i, system.n.bit_length() - 1) for i in range(system.n)], algorithm(f)
        rep.item(f"{name} is the direct matrix y_k = sum_j x_j zeta^(j (2k + 1)), in bit-reversed order", all(
            np.array_equal(y[p::system.parts], (system.direct() @ f[p::system.parts] % system.q)[place]) for p in range(system.parts)),
            f"256 unit vectors and 64 random polynomials, {system.parts} x {system.n} points")
    for system in SYSTEMS:
        x = np.concatenate([np.eye(system.n, dtype=np.int64), rng.integers(0, system.q, (system.n, 64))], axis=1)
        sizes = [U.shape[1] for _, U in system.stages(x)]
        same = (system.y == system.direct() @ x % system.q).all(axis=0)
        first = "points zeta^(n/r (2i + 1)) in the first stage" if system.odd else "every stage cyclic"
        hold.append(bool(same.all()) and system.parts * sum(sizes) == system.per_transform)
        rep.item(f"R0, {system.name}: the stages and the products between them give the direct matrix", hold[-1],
                 f"{' x '.join(map(str, system.radices))} points, {first}, {system.parts * system.products} products other than 1, "
                 f"{system.per_transform} sub-transforms of a transform; {system.n} unit vectors and 64 random inputs, "
                 f"{int((~same).sum())} differ")
        good = [np.array_equal(C @ F % system.q, len(F) * np.eye(4, len(F), dtype=np.int64)) for F, C in zip(system.F, system.C)]
        rep.item(f"{system.name}: the four references of every stage collapse to r times one input", all(good),
                 f"{len(good)} stages, {len(system.A)} values of A")
    return all(hold)


# ---------------------------------------------------------------- C. the cells
E25_CALLED = ("two-point, population", "two-point, per line")


class SlicesOf:
    """What `deviations` of E25 needs of an array."""

    def __init__(self, slices):
        self.slices = slices


def section_cells(rep):
    rep.say("C. the cells and the calibrations")
    values, differ, k = 0, 0.0, INSTANCES - 1
    for system, d, h in itertools.product(SYSTEMS[:4], range(3), (0, 1)):
        cells = Cells(system, d, h, k)
        for s, F in enumerate(system.F):
            theirs = E25.deviations(SlicesOf([F >> b & 1 for b in range(system.bits)]), DEVICES[d], 1, E25.calibration(DEVICES[d], 1),
                                    np.random.default_rng(system.seed(d, h, len(F), k, s)), E25_CALLED[h], np.random.default_rng(1))
            for j in range(len(TIMES)):
                a, b = cells.kept[s][j], np.concatenate(theirs[j])
                values, differ = values + a.size, max(differ, float(np.abs(a - b).max()))
    rep.item("R0: with the one draw of E25 put back the cells are those of E29 and E29.2, last instance, population and per line",
             differ < 1e-9, f"{values} deviations, largest difference {differ:.1e} levels")
    lines, rest, slope, spread = 0, 0.0, 0.0, 0.0
    for i, d, h in itertools.product(range(6), range(3), (1, 2)):
        cells = Cells(SYSTEMS[i], d, h, 3)
        for (s, w), j in itertools.product(enumerate(cells.w), (0, 4)):
            two, seen = w.min(axis=1) < w.max(axis=1), (cells.G if h == 1 else cells.one)[s][j]
            offset, gain = line_through(w, seen, *population(d)[j])
            # my D and V are those of this line, and the line leaves of what it was fitted to neither a mean nor a slope
            rest = max(rest, float(np.abs((cells.G[s][j] - offset) / gain - w - cells.D[s][j]).max()),
                       float(np.abs((cells.sigma[s][j] / gain) ** 2 - cells.V[s][j]).max()))
            left = (seen - offset) / gain - w
            spread = max(spread, float(np.abs(left[two].sum(axis=1)).max()), float(np.abs((left * w)[two].sum(axis=1)).max()))
            n, lines = int(np.flatnonzero(two)[0]), lines + int(two.sum())
            slope = max(slope, abs(np.polyfit(w[n], seen[n], 1)[0] / gain[n, 0] - 1))
    rep.item("per line, no noise: the least-squares line through the cells of every output line without noise; per line, one read: that "
             "through one read of them, taken off the cells without noise", max(rest, slope, spread) < 1e-9,
             f"{lines} lines, what they leave has no mean and no slope to {spread:.1e} levels")
    cells, rng, reads = Cells(SYSTEMS[0], 1, 1, 3), np.random.default_rng(29303), 4000
    w, G, sigma = cells.w[0], cells.G[0][2], cells.sigma[0][2]
    mean = sum(rng.standard_normal((500,) + G.shape).sum(axis=0) for _ in range(reads // 500)) / reads * sigma + G
    offset, gain = line_through(w, mean, *population(1)[2])
    gap = np.abs((G - offset) / gain - w - cells.D[0][2])
    rep.item("the mean of many reads gives the calibration without noise",
             (gap < 6 * np.sqrt(cells.V[0][2].sum(axis=1, keepdims=True) / reads)).all(),
             f"{reads} reads of one array of 16 rows: the deviations move by at most {gap.max():.4f} levels")


# ---------------------------------------------------------------- D. from the seeds; E. with my own noise
def section_rebuilt(rep, h, new):
    rep.say("D. instances built again from their seeds")
    for i, system in enumerate(SYSTEMS):
        cells, bad, of = 0, [], []
        for (n, d, c), v in h["cases"].items():
            if n != i:
                continue
            of.append(v["k"])
            for (law, j), r in v["again"].items():
                for name in COUNTS:
                    theirs = new[n, d, c][name][v["k"], law, j]
                    cells += theirs.size
                    if not np.array_equal(r[name], theirs):
                        bad.append(f"{DEVICES[d]}, {CALIBRATIONS[c]}, {system.laws[law]}, {list(TIMES)[j]}: {name}")
        rep.item(f"{system.name}: events, erroneous, missed_by_s0, blocks, wrong, without_recomputing", cells and not bad,
                 f"{len(of)} instances ({', '.join(map(str, of))}) at {len(system.laws)} x 5 laws and times, {cells} counts, "
                 f"{len(bad)} differ" + ("; " + "; ".join(bad[:4]) if bad else ""))
    bad, found = [], []
    for (i, d, c, k, law, j), r in h["repairs"].items():
        if any(not np.array_equal(r[name], new[i, d, c][name][k, law, j]) for name in COUNTS):
            bad.append((i, d, c, k, law, j))
        found += [(SYSTEMS[i].radices[s], weight, in_a) for s, weight, in_a in r["repairs"]]
    wrong = {(*case, *v) for case, z in new.items() for v in np.argwhere(z["wrong"][..., 0] > 0).tolist()}
    weights = {w: sum(v[1] == w for v in found) for w in sorted({v[1] for v in found})}
    rep.item("every transform that three references deliver wrong, built again: each has a wrong repair, of an output with at least three "
             "wrong coefficients", found and not bad and wrong == set(h["repairs"]) and min(weights) >= 3,
             f"{len(h['repairs'])} batches, {len(found)} wrong repairs, by wrong coefficients " + ", ".join(
                 f"{w}: {n}" for w, n in weights.items()) + f"; {sum(v[0] == 16 for v in found)} on 16 rows, "
             f"{sum(v[0] == 8 for v in found)} on 8" + (f"; differ: {bad[:3]}" if bad else ""))
    rep.say("E. my own noise")
    z, total = [], np.zeros(3)
    for v in h["cases"].values():
        for r in v["again"].values():
            if r["expected"] is not None:
                mean, variance = r["expected"]
                total += mean, variance, r["events"].sum()
                if variance > 5:
                    z.append((r["events"].sum() - mean) / math.sqrt(variance))
    z, together_ = np.array(z), (total[2] - total[0]) / math.sqrt(total[1])
    rep.item("the events of the records against what the definition gives for their cells and inputs, P(|D b + sqrt(V b) xi| > 1/2) added "
             "up over all conversions", abs(together_) < 4 and np.abs(z).max() < 5 and 0.6 < (z ** 2).mean() < 1.5,
             f"{total[2]:.0f} events, {total[0]:.0f} expected, {together_:+.2f} standard deviations; {len(z)} batches, largest "
             f"{np.abs(z).max():.2f}, mean square {(z ** 2).mean():.2f}")
    gaps = {i: (a - b) / math.sqrt(v) for i, (a, b, v) in h["every cell"].items()}
    rep.item("a draw for every cell and conversion gives as many events as one for every line", max(map(abs, gaps.values())) < 4,
             "; ".join(f"{SYSTEMS[i].name}: {a} against {b:.0f}" for i, (a, b, _) in h["every cell"].items()))
    for group, inside in [(s.name, lambda c, i=s.i: c[0] == i) for s in SYSTEMS] + [
            (f"calibration {name}", lambda c, n=n: c[2] == n) for n, name in enumerate(CALIBRATIONS)]:
        a, b, runs, of = np.zeros(7), np.zeros(7), 0, set()
        for case, v in h["cases"].items():
            for place, r in v["mine"].items() if inside(case) else ():
                runs, of = runs + 1, of | {case}
                for out, y in ((a, r), (b, {n: new[case][n][(v["k"], *place)] for n in COUNTS})):
                    blocks = y["blocks"].sum(axis=0)
                    out += [*(y[n].sum() for n in COUNTS[:3]), *blocks[0, REPAIRED:SILENT], *blocks[1, REPAIRED:SILENT]]
        gap = np.abs(a - b) / np.sqrt(np.maximum(a + b, 1))           # for given cells and inputs the variance is at most the count
        rep.item(f"{group}: events, wrong sub-transforms, missed by s_0, repaired and computed again with three and with four references",
                 runs and gap.max() < 4, f"{len(of)} instances, {runs} batches of {BATCH} transforms: mine " + ", ".join(
                     f"{v:.0f}" for v in a) + "; the run " + ", ".join(f"{v:.0f}" for v in b)
                 + f"; largest gap {gap.max():.1f} standard deviations")
    mine = [r["blocks"] for v in h["cases"].values() for r in v["mine"].values()]
    rep.item("no wrong sub-transform clean, and none repaired wrongly by four references", mine and not sum(
        b[..., SILENT].sum() + b[:, 1, WRONG_REPAIR].sum() for b in mine), f"{len(mine)} batches")


# ---------------------------------------------------------------- F. the tables
def kept_values():
    """Events, repairs and sub-transforms computed again of a transform with the noise kept, from the records of E29 (four
    references, rule 5) and of E29.2 (rule 7): by system, law, device, 0 for the population or 1, time."""
    out = {}
    with np.load(ROOT / E29 / "records" / "instances.npz") as z:
        for (i, r), (d, name), c in itertools.product(((0, 16), (1, 4)), enumerate(DEVICES), range(2)):
            events, blocks = (sum(z[f"{name}_{c}_{r}_{k:03d}__{n}"] for k in range(INSTANCES)) for n in ("events", "blocks"))
            for j in range(len(TIMES)):
                out[i, 0, d, c, j] = [v / (INSTANCES * 1024) for v in (events[j], blocks[j, 4, 1], blocks[j, 4, 2])]
    with np.load(ROOT / E29_2 / "records" / "instances.npz") as z:
        for (i, standard), (d, name), c in itertools.product(((2, "ML-KEM"), (3, "ML-DSA")), enumerate(DEVICES), range(2)):
            events, blocks = (z[f"{standard}_{name}_{c}_{n}"].sum(axis=0) for n in ("events", "blocks"))
            for law, j in itertools.product(range(2), range(len(TIMES))):
                rule_7 = blocks[law, j, :, 2].sum(axis=0)
                out[i, law, d, c, j] = [v / (INSTANCES * 512) for v in (events[law, j].sum(), rule_7[1], rule_7[2])]
    return out


def printed_events():
    """Events with the noise kept as the table of E29.2 prints them, the sum of its two stages with four digits each."""
    names = {(s, law): (i, k) for i, s in ((2, "ML-KEM"), (3, "ML-DSA")) for k, law in enumerate(SYSTEMS[i].laws)}
    return {(*names[r["transform"], r["inputs"]], DEVICES.index(r["device"]), int(r["calibration"] != "population"),
             list(TIMES).index(r["time"])): float(r["events_stage_1"]) + float(r["events_stage_2"])
            for r in read_csv(ROOT / E29_2 / "system.csv") if (r["transform"], r["inputs"]) in names}


def tables(new, kept):
    printed, system_rows, summary = printed_events(), [], []
    for i, system in enumerate(SYSTEMS):
        for d, h, law, (j, time) in itertools.product(range(3), range(3), range(len(system.laws)), enumerate(TIMES)):
            z, n = {k: v[:, law, j].sum(axis=0) for k, v in new[i, d, h].items()}, INSTANCES * BATCH
            blocks = z["blocks"].sum(axis=0)
            row = {"system": system.name, "inputs": system.laws[law], "device": DEVICES[d], "calibration": CALIBRATIONS[h], "time": time,
                   "transforms": n, "sub_transforms_per_transform": system.per_transform, "events_per_transform": z["events"].sum() / n,
                   "erroneous_per_transform": z["erroneous"].sum() / n, "wrong_without_check": z["wrong"][2] / n,
                   "wrong_with_s0": int(z["wrong"][3])}
            for v, scheme in enumerate(SCHEMES):
                row |= {f"wrong_{scheme}": int(z["wrong"][v]), f"repaired_{scheme}": blocks[v, REPAIRED] / n,
                        f"recomputed_{scheme}": blocks[v, RECOMPUTED] / n,
                        f"right_without_recomputing_{scheme}": z["without_recomputing"][v] / n}
            case = i, law, d, min(h, 1), j
            events, *others = kept.get(case, (None,) * 3)
            system_rows.append(row | dict(zip(("noise_kept_events", "noise_kept_repaired_4", "noise_kept_recomputed_4"),
                                              (printed.get(case, events), *others))))
        for name, group in [(c, [h]) for h, c in enumerate(CALIBRATIONS)] + [("all", range(3))]:
            z = {k: sum(new[i, d, h][k].sum(axis=(0, 1, 2)) for d in range(3) for h in group) for k in COUNTS}
            n, blocks = 3 * len(group) * INSTANCES * len(system.laws) * len(TIMES) * BATCH, z["blocks"].sum(axis=0)
            row = {"system": system.name, "calibration": name, "transforms": n, "sub_transforms": n * system.per_transform,
                   "wrong_sub_transforms": int(z["erroneous"].sum()), "missed_by_s0": int(z["missed_by_s0"].sum()),
                   "wrong_without_check": int(z["wrong"][2]), "wrong_with_s0": int(z["wrong"][3])}
            for v, scheme in enumerate(SCHEMES):
                row |= {f"wrong_{scheme}": int(z["wrong"][v]), f"upper_limit_{scheme}": before.exact_interval(int(z["wrong"][v]), n)[1],
                        f"silent_{scheme}": int(blocks[v, SILENT]), f"wrong_repair_{scheme}": int(blocks[v, WRONG_REPAIR])}
            summary.append(row)
    return {"system": system_rows, "summary": summary}


def section_tables(rep, run, T, new):
    rep.say("F. the tables from the records")
    bad = []
    for (i, d, h), z in new.items():
        B = z["blocks"]
        ok = (B.sum(axis=-1) == BATCH * SYSTEMS[i].parts * SYSTEMS[i].n // np.array(SYSTEMS[i].radices)[:, None]).all()
        ok &= not B[..., FALSE_ALARM].any() and np.array_equal(B[..., 0, RIGHT], B[..., 1, RIGHT])
        ok &= np.array_equal(z["erroneous"], B[..., 0, REPAIRED:].sum(axis=-1)) and (z["missed_by_s0"] <= z["erroneous"]).all()
        ok &= (z["erroneous"] <= z["events"]).all() and (z["wrong"] <= z["wrong"][..., 2:3]).all()
        bad += [] if ok else [(i, d, h)]
    rep.item("records: every sub-transform has one outcome, none is a false alarm, the wrong ones are those not right", not bad,
             f"{len(new)} cases" + (f", not in {bad[:4]}" if bad else ""))
    kept, printed = kept_values(), printed_events()
    gap = max(abs(v - kept[k][0]) / max(kept[k][0], 1e-9) for k, v in printed.items())
    rep.item("noise_kept_events of the systems of E29.2 is the sum of its two stages as its table prints them; the records give the same",
             len(printed) == 120 and gap < 1e-3, f"{len(printed)} cases, relative gap at most {gap:.1e}")
    keys = {"system": ["system", "inputs", "device", "calibration", "time"], "summary": ["system", "calibration"]}
    for name in TABLES:
        before.compare_table(rep, name, T[name], read_csv(run / f"{name}.csv"), keys[name])


# ---------------------------------------------------------------- G. the gates
def section_gates(rep, run, log, T, transforms_hold):
    rep.say("G. the gates")
    rows = [r for r in T["summary"] if r["calibration"] == "all"]
    mine = {"R0": transforms_hold, "G1": not sum(r[f"silent_{s}"] for r in rows for s in SCHEMES),
            "G2": not sum(r[f"wrong_{SCHEMES[1]}"] for r in rows)}
    logged = {k: v == "PASS" for k, v in re.findall(r"\] ([RG]\d\w*): (PASS|FAIL)", log)}
    kept = json.loads((run / "config.json").read_text())["gates"]
    for short, value in mine.items():
        name = next((n for n in kept if n.startswith(short + "_")), short)
        rep.item(f"{name}: mine, the log and config.json", value is True and logged.get(name) is True and kept.get(name) is True,
                 f"{value}, {logged.get(name)}, {kept.get(name)}")
    rep.item("no other gate", len(kept) == len(mine) == len(logged), ", ".join(kept))
    return all(mine.values())


# ---------------------------------------------------------------- H. the Record
NUMBER = r"(\d{1,3}(?: \d{3})+(?:\.\d+)?|\d+(?:\.\d+)?(?:e[+-]?\d+)?)"


class Least(float):
    """A number that the text gives as a lower limit: my value rounded down to the digits shown."""


class Most(float):
    """An upper limit: my value rounded up."""


def differs(text, value):
    """Whether a number of the text is not my value to the digits that it shows. 0 stands for no event at all and 1 for
    every transform; <0.01 for something between."""
    if value is None:
        return text != "–"
    if text == "<0.01":
        return not 0 < value < 0.01
    number = text.replace(" ", "")
    if not re.fullmatch(NUMBER.replace("(?: \\d{3})+", "(?:\\d{3})+"), number):
        return True
    if isinstance(value, (Least, Most)):
        unit, gap = 10.0 ** -len(number.partition(".")[2]), (float(value) - float(number)) * (1 if isinstance(value, Least) else -1)
        return not -1e-12 <= gap < unit
    if number == "0":
        return value != 0
    if number == "1" and isinstance(value, float):
        return value != 1
    return not cell_equals(number, value)


class Text:
    """The Record: its tables, and its sentences one by one; what no item holds is left over."""

    def __init__(self, rep, protocol):
        self.rep, record = rep, protocol.split("## Record", 1)[1]
        self.lines = re.sub(r"^- \*\*R3\*\* and \*\*R4\*\* .*$", "", record, flags=re.M)
        self.own = re.search(r"^- \*\*R3\*\* and \*\*R4\*\* (.*)$", record, re.M)
        self.prose = re.sub(r"\s+", " ", " ".join(v for v in self.lines.splitlines() if not v.strip().startswith("|")))
        self.left = self.prose

    def tables(self, known):
        found = before.record_tables(self.lines)
        self.rep.item("the Record has its three tables", [t[0] for t in found] == [k[0] for k in known], f"{len(found)} found")
        for (header, rows), (_, names, mine) in zip(found, known):
            bad = [] if [tuple(r[:names]) for r in rows] == list(mine) else ["the names of the rows"]
            cells = 0
            for row in rows:
                for column, text, values in zip(header[names:], row[names:], mine.get(tuple(row[:names]), [])):
                    parts = text.split(" / ")
                    cells += len(parts)
                    if len(parts) != len(values) or any(differs(a, b) for a, b in zip(parts, values)):
                        bad.append(f"{', '.join(row[:names])}, {column}: {text}, mine " + " / ".join(
                            "none" if v is None else f"{v:.5g}" for v in values))
            self.rep.item(f"table '{' | '.join(header[:3])} ...'", rows and not bad,
                          f"{len(rows)} rows, {cells} numbers, {len(bad)} cells differ" + ("; " + "; ".join(bad[:6]) if bad else ""))

    def says(self, name, *wordings):
        """One sentence, {} for every number: the wordings that I accept, each with my values, whether its words hold and why."""
        for text, values, holds, why in wordings:
            m = re.search(NUMBER.join(re.escape(v) for v in text.split("{}")), self.prose)
            if not m:
                continue
            self.left = self.left.replace(m.group(0), " # ", 1)
            bad = [f"{a} against {float(b):.6g}" for a, b in zip(m.groups(), values) if differs(a, b)]
            bad += ["numbers missing"] * (len(m.groups()) != len(values)) + ["the words do not hold"] * (not holds)
            self.rep.item(f"Record, {name}", not bad, f"{len(values)} numbers" + (f"; {'; '.join(bad)}" if bad else "")
                          + (f"; {why}" if why else ""))
            return
        text = wordings[0][0]
        at = next((self.prose.find(text[:n]) for n in (50, 30, 15) if "{" not in text[:n] and text[:n] in self.prose), -1)
        self.rep.item(f"Record, {name}", False, "the sentence is not there as I state it" + (
            f"; it reads '{self.prose[at:at + 200]} ...'" if at >= 0 else ""))

    def end(self):
        rest = [v.strip(" *-") for v in self.left.split("#")]
        rest = [v for v in rest if v]
        self.rep.item("Record: no sentence and no number is left over", not rest, f"{len(rest)} left" + (
            ": '" + "' | '".join(v[:160] for v in rest[:6]) + "'" if rest else ""))
        if self.own:
            says = "(`experiments/E29.3/independent/e29_3_check.py`; `independent_check.txt`): PASS on every item." in self.own.group(1)
            self.rep.item("Record: it says that R3 and R4 PASS on every item, which every item above supports", says
                          and not self.rep.failed,
                          f"{self.rep.passed} PASS, {len(self.rep.failed)} FAIL before this one")


class Values:
    """The numbers of the Record from the records: means over the 8192 transforms of a case."""

    def __init__(self, new, kept, T):
        self.new, self.kept, self.T, self.n = new, kept, T, INSTANCES * BATCH

    def laws(self, i):
        return range(len(SYSTEMS[i].laws))

    def cases(self, systems, devices=range(3), calibrations=range(3), times=range(5), laws=None):
        return [(i, law, d, h, j) for i in systems for law in (self.laws(i) if laws is None else [self.laws(i)[v] for v in laws])
                for d in devices for h in calibrations for j in times]

    def again(self, i, law, d, h, j, rows=None):
        """Sub-transforms computed again with four references; `rows`: only in the stages of so many rows."""
        stages = [s for s, r in enumerate(SYSTEMS[i].radices) if rows in (None, r)]
        return float(self.new[i, d, h]["blocks"][:, law, j][:, stages, 1, RECOMPUTED].sum() / self.n)

    def alone(self, i, law, d, h, j):
        return float(self.new[i, d, h]["without_recomputing"][:, law, j, 1].sum() / self.n)

    def events(self, i, law, d, h, j):
        return float(self.new[i, d, h]["events"][:, law, j].sum() / self.n)

    def one_read_against_the_population(self, j):
        """Events of `hermes2` in every stage of 16 rows, one read over the population, less 1."""
        a, b = ({i: self.new[i, 1, h]["events"][:, :, j].sum(axis=0) for i in (0, 2, 3)} for h in (2, 0))
        return [float(a[i][law, s] / b[i][law, s] - 1) for i in a for law in self.laws(i)
                for s, r in enumerate(SYSTEMS[i].radices) if r == 16]

    def record_tables(self):
        rows = {r["system"]: r for r in self.T["summary"] if r["calibration"] == "all"}
        first = {(k,): [[r[c]] for c in ("transforms", "wrong_sub_transforms", "missed_by_s0", "wrong_with_s0", f"wrong_{SCHEMES[0]}",
                                         f"wrong_{SCHEMES[1]}")] for k, r in rows.items()}
        three, second, third = (0, 2, 4), {}, {}
        for (i, s), d in itertools.product(enumerate(SYSTEMS), range(3)):
            law = len(s.laws) - 1
            second[f"{s.name} ({s.per_transform})", DEVICES[d]] = [[self.again(i, law, d, h, j) for j in three] for h in range(3)] + [
                [self.kept[i, law, d, 1, j][2] for j in three] if i < 4 else [None]]
            third[s.name, DEVICES[d]] = [[self.alone(i, law, d, h, j) for j in three] for h in range(3)]
        return [(["system", "transforms", "wrong sub-transforms", "missed by s_0", "wrong transforms with s_0 alone",
                  "with three references", "with four, rule 7"], 1, first),
                (["system (sub-transforms of a transform)", "device", *CALIBRATIONS, "per line with the noise kept (E29, E29.2)"], 2,
                 second),
                (["system", "device", *CALIBRATIONS], 2, third)]


def span(values):
    values = list(values)
    return min(values), max(values)


def section_text(rep, run, log, protocol, v, h, gates_hold):
    rep.say("H. the Record (R4)")
    t = Text(rep, protocol)
    t.tables(v.record_tables())
    all_rows = [r for r in v.T["summary"] if r["calibration"] == "all"]
    big, small, limit = (0, 2, 3), (1, 4, 5), lambda n: 1 - 0.05 ** (1 / n)
    hermes1, hermes2, pcmlike = range(3)
    pop, none, one = range(3)
    total = {k: sum(r[k] for r in all_rows) for k in ("transforms", "wrong_sub_transforms", "missed_by_s0", "wrong_with_s0",
                                                      f"wrong_{SCHEMES[0]}", f"wrong_{SCHEMES[1]}")}

    # the run
    stamps = re.findall(r"^\[(\d{4})-(\d\d)-(\d\d) (\d\d:\d\d)", log, re.M)
    a, b = stamps[0], stamps[-1]
    t.says("the run and its files", (
        f"Run `{run.name}` ({int(a[2])} December, {a[3]}, to {int(b[2])} December, {b[3]} JST): tables in `results/{EXP}/{run.name}/`, "
        f"records `records/instances.npz` (not in the history; they are attached to the releases of this repository), log "
        f"`logs/{EXP}/{EXP}_{run.name}.log`. R0, G1 and G2 PASS.", [], gates_hold and a[1] == b[1] == "12", ""))
    three_wrong = {(i, law, d, c, j): int(v.new[i, d, c]["wrong"][:, law, j, 0].sum()) for i, law, d, c, j in v.cases(range(6))}
    three_wrong = {k: n for k, n in three_wrong.items() if n}
    by = [sum(n for k, n in three_wrong.items() if k[0] in g) for g in ((2, 4), (0,))]
    least = min(v.events(*k) for k in three_wrong)
    repaired = all(r["wrong"][0] and r["repairs"] for r in h["repairs"].values()) and len(h["repairs"]) <= total[f"wrong_{SCHEMES[0]}"]
    share = total["missed_by_s0"] / total["wrong_sub_transforms"], total["wrong_with_s0"] / total["transforms"]
    t.says("four references, three, and s_0 alone", (
        "**Four references deliver no wrong transform with this noise either** (`summary.csv`, all inputs, devices, calibrations and "
        "times together): of {} transforms with {} wrong sub-transforms four references with rule 7 deliver none wrong (one-sided {} % "
        "limit {} over all cases together, {} to {} for one system; a count, not a guarantee), three references {}, all by a wrong "
        "repair, {} of them for ML-KEM and {} for 7681 in stages of 16, all in cases with more than {} events for each transform. No "
        "wrong sub-transform passes as clean. s_0 alone misses {} % of the wrong sub-transforms and delivers {} transforms wrong, {} %.",
        [total["transforms"], total["wrong_sub_transforms"], 95, limit(total["transforms"]), *span(limit(r["transforms"])
                                                                                                  for r in all_rows),
         total[f"wrong_{SCHEMES[0]}"], *by, 100, 100 * share[0], total["wrong_with_s0"], 100 * share[1]],
        gates_hold and total[f"wrong_{SCHEMES[1]}"] == 0 and repaired and sum(by) == total[f"wrong_{SCHEMES[0]}"] and least > 100,
        f"events in these cases {least:.1f} or more"))

    # stages of 16 rows
    most = {k for k in v.cases(big) if v.alone(*k) > 0.5}
    CBD, UNIFORM = 0, 1
    first_said = {(i, law, pcmlike, c, 0) for i, law, _, c, _ in v.cases(big, [pcmlike]) if not (i == 3 and c == pop)}
    first_said |= {(i, law, hermes2, none, 0) for i in (0, 2) for law in v.laws(i)} | {(2, CBD, hermes2, c, 0) for c in range(3)}
    day_said = {(2, CBD, hermes2, none, 2), (2, CBD, pcmlike, none, 2), (2, CBD, pcmlike, one, 2)}
    early = all(k[4] <= 1 or (len(SYSTEMS[k[0]].laws) == 2 and k[1] == CBD) for k in most)
    lowest = {i: min(v.again(*k) / SYSTEMS[i].per_transform for k in v.cases([i], [hermes1])) for i in big}
    ends = (" Sub-transforms of one transform that are computed again with four references and rule 7, at the first read / after {} day / "
            "after {} year (`system.csv`, uniform inputs; the last column of the systems mod 7681 is E29, with rule 5):")
    quarter = "`hermes1` has at least a quarter of its sub-transforms computed again in every case, and "
    detail = f"smallest share of `hermes1` {min(lowest.values()):.3f}, mod 7681 {lowest[0]:.5f}, for ML-DSA {lowest[3]:.5f}"
    t.says("where stages of 16 rows deliver transforms alone", (
        "**With new noise, stages of 16 rows deliver most transforms without the digital unit only in the first hour or with small "
        "inputs**: at the first read for `pcmlike`, but not for ML-DSA with the population calibration, and for `hermes2` with lines "
        "calibrated without noise mod 7681 and for ML-KEM, there with CBD(2) inputs with every calibration; after a day only for ML-KEM "
        "with CBD(2) inputs, for both devices with lines calibrated without noise and for `pcmlike` also with one read.", [],
        early and {k for k in most if k[4] == 0} == first_said and {k for k in most if k[4] == 2} == day_said,
        f"more than half in {len(most)} of {len(v.cases(big))} cases"), (
        "**With new noise, stages of 16 rows deliver a transform without the digital unit only at early times**: at the first read for "
        "`pcmlike`, and for `hermes2` with lines calibrated without noise; for ML-KEM with CBD(2) inputs also after a day.", [],
        all(v.alone(3, law, hermes2, none, 0) > 0 for law in v.laws(3)), "`hermes2` delivers no transform of ML-DSA alone at any time"))
    t.says("hermes1 on stages of 16 rows", (
        quarter + "more than {} % of them mod 7681 and for ML-DSA." + ends, [99.9, 1, 1],
        min(lowest.values()) >= 0.25 and min(lowest[0], lowest[3]) > 0.999, detail), (
        quarter + "all of them mod 7681 and for ML-DSA." + ends, [1, 1], min(lowest.values()) >= 0.25 and lowest[0] == lowest[3] == 1,
        detail))
    kept = v.kept
    t.says("hermes2 with calibrated lines against the noise kept", (
        "For `hermes2` with calibrated lines {} of {} sub-transforms are computed again after one day and {} after a year in the "
        "transform mod 7681, where the noise kept gave {} and {}.",
        [v.again(0, 0, hermes2, none, 2), 32, v.again(0, 0, hermes2, none, 4), kept[0, 0, hermes2, 1, 2][2], kept[0, 0, hermes2, 1, 4][2]],
        True, ""))
    more = {j: v.one_read_against_the_population(j) for j in range(5)}
    up, down = span(100 * x for j in (0, 1, 2) for x in more[j]), span(-100 * x for x in more[4])
    detail = "events with one read against the population, stages of 16 rows: " + ", ".join(
        f"{name} {100 * min(more[j]):+.0f} to {100 * max(more[j]):+.0f} %" for j, name in enumerate(TIMES))
    t.says("a calibration from one read against the population", (
        "A calibration from one read is worse than that of the population for `hermes2` at 16 rows up to a day ({} % to {} % more events), "
        "likely because it adds the noise of that read to every later one; after a year it gives {} % to {} % fewer.", [*up, *down],
        up[0] > 0 and down[0] > 0, detail), (
        "A calibration from one read is no better than that of the population for `hermes2` at 16 rows, likely because it adds the noise "
        "of that read to every later one.", [], all(min(x) >= 0 for x in more.values()), detail))
    ratio = {g: [100 * (v.events(i, law, d, pop, j) / kept[i, law, d, 0, j][0] - 1) for i, law, d, _, j in v.cases(g, calibrations=[pop])
                 if kept[i, law, d, 0, j][0]] for g in (big, (1,))}
    without = sum(not kept[i, law, d, 0, j][0] and v.events(i, law, d, pop, j) > 0 for i, law, d, _, j in v.cases([1], calibrations=[pop]))
    head = ("So the results of E29 and E29.2 with calibrated lines hold only for a noise that the calibration knows; with the population "
            "calibration the number of events with the new noise is -{} % to +{} % off that with the noise kept (systems with stages of "
            "{}; -{} % to +{} % in stages of {} mod 7681")
    values = [-min(ratio[big]), max(ratio[big]), 16, -min(ratio[1,]), max(ratio[1,]), 4]
    known = all(v.events(i, law, d, none, j) >= kept[i, law, d, 1, j][0] for i, law, d, _, j in v.cases(big, calibrations=[none]))
    detail = f"{without} cases more in stages of 4 have events with the new noise only; with calibrated lines and stages of 16 rows the "
    detail += f"new noise never gives fewer events than the noise kept: {known}"
    t.says("the noise kept", (head + " where the noise kept gave events).", values, known, detail),
           (head + ").", values, known and not without, detail))

    # small arrays
    two = (hermes2, pcmlike)

    def least_alone(devices, calibration, times):
        return min(v.alone(*k) for k in v.cases(small, devices, [calibration], times))
    day, year = min(least_alone(two, c, (0, 1, 2)) for c in range(3)), least_alone(two, none, range(5))
    t.says("for which devices, times and calibrations the small arrays work", (
        "**Stages of 4 rows, and of 4, 4 and 8, keep working for two of the three devices up to a day with every calibration, and up to a "
        "year with lines calibrated without noise.** Share of the transforms that the arrays and the repairs deliver without a "
        "sub-transform computed again (`right_without_recomputing`, rule 7, uniform inputs, the same three times):", [],
        day > 0.7 and year > 0.9, f"at least {day:.4f} up to a day, {year:.4f} without noise up to a year, both input laws"))
    numbers = [least_alone(two, none, range(5)), least_alone(two, pop, (0, 1)), least_alone(two, pop, (2,))]
    later = [*(least_alone([d], pop, [3]) for d in two), least_alone([hermes2], pop, [4]), *(least_alone([d], one, [4]) for d in two)]
    text = ("With lines calibrated without noise `hermes2` and `pcmlike` deliver at least {} of the transforms of the three systems of "
            "small arrays alone at every time up to a year and with both input laws; with the population calibration at least {} in the "
            "first hour and {} after a day, after {} days {} for `hermes2` and {} for `pcmlike` at the lowest, after a year {} and none; "
            "with a calibration from one read {} and {} after a year.")
    t.says("the lowest shares of the small arrays", (
        text, [*map(Least, numbers), 30, *later], least_alone([pcmlike], pop, [4]) == 0, ", ".join(f"{x:.5f}" for x in numbers)))
    top = max((v.again(*k), SYSTEMS[k[0]].per_transform) for k in v.cases(small, [hermes2]))
    t.says("sub-transforms of the small arrays that are computed again", (
        "Counted by sub-transforms `hermes2` has at most {} of {} computed again in any case, `pcmlike` with the population calibration {} "
        "of {} and {} of {} after a year.",
        [Most(top[0]), top[1], *(x for i in (4, 5) for x in (max(v.again(i, law, pcmlike, pop, 4) for law in v.laws(i)),
                                                            SYSTEMS[i].per_transform))],
        max(v.again(*k) for k in v.cases((5,), [hermes2])) < 5, f"`hermes2`: {top[0]:.3f}"))
    needs = all(any(v.again(*k) > 0 for k in v.cases([i], [hermes1], [none])) for i in range(6))
    t.says("hermes1 in the small arrays", (
        "`hermes1` needs sub-transforms computed again in every system: with calibrated lines {} of {} after a year mod 7681, {} of {} for "
        "ML-DSA and {} of {} for ML-KEM, whose last stage has {} rows.",
        [v.again(1, 0, hermes1, none, 4), 256, v.again(5, 1, hermes1, none, 4), 256, v.again(4, 1, hermes1, none, 4), 160,
         SYSTEMS[4].radices[-1]], needs, ""))

    # small inputs
    little = [v.again(4, law, hermes1, none, 2) for law in (CBD, UNIFORM)]
    first = [v.new[i, d, none]["events"][:, UNIFORM, 2].sum(axis=0) for i, d in ((2, hermes2), (4, hermes1))]
    first = [float(x[0] / x.sum()) for x in first]
    sentence = ("for ML-KEM in stages of 16 and 8 with calibrated lines (without noise) {} instead of {} sub-transforms are computed again "
                "for `hermes2` after a day with CBD(2) inputs, and {} of the transforms need none ({} for `pcmlike`).")
    values = [v.again(2, CBD, hermes2, none, 2), v.again(2, UNIFORM, hermes2, none, 2), v.alone(2, CBD, hermes2, none, 2),
              v.alone(2, CBD, pcmlike, none, 2)]
    last = " Only the first stage has small inputs, the later ones have residues of any size."
    detail = f"events in the first stage: {first[0]:.2f} of all here, {first[1]:.2f} in stages of 4, 4 and 8"
    t.says("small inputs", (
        "**Small inputs help where the events are few and most of them in the first stage**: " + sentence + " In stages of 4, 4 and 8 they "
        "change little ({} against {} for `hermes1` after a day with lines calibrated without noise)." + last, [*values, *little],
        first[0] > 0.5 > first[1] and little[0] / little[1] > 0.95, detail), (
        "**Small inputs help where the events are few**: " + sentence + last, values, little[0] / little[1] < 0.95, detail + (
            f", where they leave {little[0]:.2f} of {little[1]:.2f} computed again for `hermes1` after a day")))

    # what this says, limits
    arrays = next(float(r["energy_per_transform_nJ"]) for r in read_csv(ROOT / "results/E10.1/20261226_0226/per_transform.csv")
                  if r["case"] == "stage of 4 points of E29, 1-bit cells")
    digital = next(float(r["energy_nJ"]) / float(r["transforms"]) for r in read_csv(ROOT / "results/E26.1/20261226_1439/energy.csv")
                   if r["design"] == "ntt" and r["window"] == "transforms back to back" and r["simulation"] == "cell delays"
                   and r["inputs"] == "edge")
    shares = [v.again(*k, 16) / (SYSTEMS[k[0]].per_transform if k[0] != 2 else 16) for k in v.cases(big, times=[4], laws=[-1])]
    said = {(i, law, pcmlike, c, 0) for i in big for law in v.laws(i) for c in (none, one)}
    said |= {(i, law, hermes2, none, 0) for i in (0, 2) for law in v.laws(i)}
    open_ = "**What this says**: the staged transform with 16 rows (E29, E29.2) shows that such a system can work for a noise that the "
    open_ += "calibration knows. With noise that is new at every conversion it still "
    close = " Real devices lie between the two limits; the three fits do not say where."
    longer = v.alone(2, CBD, hermes2, none, 2) > 0.5 > v.alone(2, UNIFORM, hermes2, none, 2)
    t.says("what this says", (
        open_ + "delivers most transforms alone at the first read for `pcmlike` with calibrated lines, and for `hermes2` with lines "
        "calibrated without noise mod 7681 and for ML-KEM, and longer for small inputs; later, arrays of 4 rows are needed, which mod 7681 "
        "take {} times the energy of the digital transform (E10.1, E26.6), or, after a year, nearly all sub-transforms of uniform residues "
        "on 16 rows are computed again digitally." + close, [arrays / digital], said <= most and longer and min(shares) > 0.95,
        f"after a year at least {min(shares):.3f} of the sub-transforms on 16 rows, uniform residues"), (
        open_ + "works at the first read for `pcmlike`, and for `hermes2` with lines calibrated without noise, and longer for small "
        "inputs; later, arrays of 4 rows are needed, which mod 7681 take {} times the energy of the digital transform (E10.1, E26.6), or "
        "most sub-transforms are computed again digitally." + close, [arrays / digital],
        all(v.alone(3, law, hermes2, none, 0) > 0 for law in v.laws(3)) and v.again(2, UNIFORM, hermes2, none, 4) > 24,
        f"after a year {v.again(2, UNIFORM, hermes2, none, 4):.1f} of 48 for ML-KEM and `hermes2`, and `hermes2` fails for ML-DSA at once"))
    t.says("the limits", (
        "**Limits**: the device fits are published statistical models, not measurements of these arrays. One-bit cells and digits; every "
        "stage works on right outputs of the one before; the products between the stages are digital and not checked. The noise has no "
        "correlation in time or between cells, and a negative conductance is not cut off.", [], True, "as I built it in D and E"))
    t.end()


# ---------------------------------------------------------------- the whole check, planted errors
def compare(rep, run, log_path, protocol, h, new, fixed):
    log = log_path.read_text()
    section_run(rep, run, log)
    hold = fixed(rep)
    section_rebuilt(rep, h, new)
    kept = kept_values()
    T = tables(new, kept)
    section_tables(rep, run, T, new)
    passed = section_gates(rep, run, log, T, hold)
    section_text(rep, run, log, protocol.read_text(), Values(new, kept, T), h, passed)


def fixed_part(rep):
    """What does not depend on the run."""
    hold = section_transforms(rep)
    section_cells(rep)
    return hold and not any(v.startswith("R0") for v in rep.failed)


def selftest(folder, run, log_path, h, new):
    """Every planted error is made in a fresh copy of the run, its log, the protocol or the records, and has to make items fail
    that pass without it."""
    rep = Report()
    rep.say(f"{EXP} self-test of the independent check, copies of {run.name}")

    def results(name, change=None, spoil=None):
        base = folder / name
        shutil.rmtree(base, ignore_errors=True)
        copy = base / run.name
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns("partial", "records", "independent_check.txt"))
        log, protocol, changed = base / log_path.name, base / "protocol.md", new
        shutil.copy(log_path, log)
        shutil.copy(ROOT / PROTOCOL, protocol)
        if spoil:
            changed = {c: {k: v.copy() for k, v in d.items()} for c, d in new.items()}
            spoil(changed)
        if change:
            change(copy, log, protocol)
        q = Report(quiet=True)
        compare(q, copy, log, protocol, h, changed, lambda _: True)
        return q
    clean = results("unchanged")
    at_first = {v for v in clean.lines if v.startswith("FAIL")}
    rep.item("the unchanged copy: items that fail also in the run itself, not counted below", True,
             f"{clean.passed} PASS, {len(clean.failed)} FAIL {clean.failed or ''}".strip())

    def planted(name, text, **how):
        q = results(name, **how)
        found = [v[6:] for v in q.lines if v.startswith("FAIL") and v not in at_first and "every item above supports" not in v]
        rep.item(f"planted: {text}", found, f"{len(found)} items fail: " + " | ".join(v[:100] for v in found[:4]) + (
            " | ..." if len(found) > 4 else "") if found else "not caught")
    case, k = (3, 1, 1), instance_of(3, 1, 1)

    def one_event(z):
        z[case]["events"][k, 1, 0, 0] += 1

    def exchange(z):
        a, b = z[2, 1, 1], z[2, 1, 2]
        for name in COUNTS:
            a[name], b[name] = b[name], a[name]

    def silent(z):
        z[4, 0, 0]["blocks"][0, 0, 0, 0, 1, [RECOMPUTED, SILENT]] += np.array([-1, 1])
        z[4, 0, 0]["wrong"][0, 0, 0, 1] += 1

    def row(name, column, new_, **where):
        return lambda c, *_: edit_cell(c / f"{name}.csv", where, column, new_)
    place = {"system": "ML-KEM, stages of 4, 4 and 8", "device": "hermes2", "inputs": "uniform", "calibration": "per line, one read",
             "time": "1 day"}
    planted("a_event", "one event more in one instance of the records", spoil=one_event)
    planted("b_calibrations", "the two calibrations per line of one case exchanged", spoil=exchange)
    planted("c_silent", "one rejected sub-transform counted as clean and its transform as wrong with rule 7", spoil=silent)
    planted("d_cell", "a share of system.csv", change=row("system", f"right_without_recomputing_{SCHEMES[1]}", "0.7899", **place))
    planted("e_kept", "events with the noise kept taken from the population", change=row(
        "system", "noise_kept_events", "329.9", **{**place, "system": "7681, stages of 16"}))
    planted("f_limit", "a two-sided limit where the count is 0 in summary.csv", change=row(
        "summary", f"upper_limit_{SCHEMES[1]}", "5e-06", system="ML-DSA, stages of 4", calibration="all"))
    planted("g_gate", "G1 false in config.json", change=lambda c, *_: edit(
        c / "config.json", '"G1_no_silent_sub_transform": true', '"G1_no_silent_sub_transform": false'))
    planted("h_log", "a number of a table of the log", change=lambda c, log, p: edit(log, " 44429753 ", " 44429735 "))
    planted("i_table_2", "a cell of the second table of the Record", change=lambda c, log, p: edit(p, "| 0.68 / 10.7 / 31.2 |",
                                                                                                 "| 0.68 / 10.7 / 31.3 |"))
    planted("j_table_3", "a share that is not every transform given as 1", change=lambda c, log, p: edit(
        p, "| 1 / 1.000 / 0.991 |", "| 1 / 1 / 0.991 |"))
    planted("k_number", "a number of a sentence", change=lambda c, log, p: edit(p, "128 082 718", "128 082 781"))
    planted("l_words", "a word of a sentence", change=lambda c, log, p: edit(p, "all by a wrong repair", "most by a wrong repair"))
    planted("m_more", "a sentence that nothing supports", change=lambda c, log, p: p.write_text(
        p.read_text() + "\n- The largest array of the run has 16 rows.\n"))
    rep.total()
    return 0 if not rep.failed else 1


def main():
    ap = argparse.ArgumentParser(description="Independent check of E29.3 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E29.3/<run>")
    ap.add_argument("--cache", help="directory for my rebuilt instances")
    ap.add_argument("--selftest", metavar="DIR", help="plant errors in copies under DIR; nothing is written into the run")
    args = ap.parse_args()
    run = Path(args.run).resolve()
    log_path = ROOT / "logs" / EXP / f"{EXP}_{run.name}.log"
    new = load_records(run)
    h = heavy(new, args.cache)
    if args.selftest:
        return selftest(Path(args.selftest), run, log_path, h, new)
    rep = Report()
    rep.say(f"{EXP} independent check of {run.name}")
    compare(rep, run, log_path, ROOT / PROTOCOL, h, new, fixed_part)
    rep.total()
    (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n", encoding="utf-8")
    return 0 if not rep.failed else 1


if __name__ == "__main__":
    sys.exit(main())
