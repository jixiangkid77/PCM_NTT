"""Independent check of E26.7, from its protocol, its circuits and the outputs of a run.

I form every constant and table of the nine stages from the roots of unity of the standards, show by
numbers that the references of a stage give 0 for a right output and e w^(-ri) for an error e at place i,
and that the sub-transforms counted for a polynomial make up the transform of its standard. The new
arithmetic I check twice: with exact bounds from integers, and by simulation of the circuits with test
benches that I write here, at the extremes and on random values. Every vector of the run is decided again
with my own decoder, a search over all places, and compared with every line that the testbenches printed;
the wrong outputs of the devices of E29 I draw again from their seeds. Windows of every circuit are
simulated again with one bench of my own, RTL and netlist; some circuits are mapped again and compared
line for line, and the power of some windows is taken again from my own simulations, with my own count of
the switching. Every table is then formed again from the reports and from the earlier runs that it cites,
the gates are taken again, and every number and every sentence of the Record is traced. No code and no
parameter file of the experiment is imported; the reader of netlists comes from the independent check of
E26.3, the count of the changes of a net from that of E26.6, how reports are read and tables compared from
that of E26.1, and the model of the devices from that of E29. With --selftest I plant one error at a time in
copies (in the work folder) and each must be caught.

    python3 -B experiments/E26.7/independent/e26_7_check.py --run results/E26.7/<run> \\
        --work <empty folder for what I build> [--reuse] [--selftest]

What I check:
 A. the files, the scripts and the constants of the circuits (R0);
 B. the arithmetic: references, plans, Horner step, reduction, multipliers;
 C. the vectors of the windows and of the decisions;
 D. the lines of every simulation (G1, G2, G4), decisions.csv and first_output_cases.csv;
 E. netlists, areas and timing (implementation.csv, G3);
 F. energy.csv from the reports, and my simulations;
 G. each.csv, per_polynomial.csv and first_output.csv;
 H. log and gates;
 I. the Record (R4).
"""
import argparse
import ast
import importlib.util
import itertools
import json
import os
import re
import shutil
import sys
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


L = load_module("experiments/E26.6/independent/e26_6_check.py", "e26_6_check")       # changes of the nets, tables
D, B, C = L.D, L.B, L.C                                                              # netlists; hashes; reports
number, table = C.number, C.table

PROTOCOL = "experiments/E26.7/E26_7_protocol.md"
OUT, SCRIPTS, RTL_FOLDER = "synth/E26.7/out", "synth/E26.7", "rtl/E26.7"
E10_1 = "results/E10.1/20261226_0226/per_transform.csv"
E26_1, E26_2 = "results/E26.1/20261226_1439", "results/E26.2/20261227_0625"
E26_3, E26_6 = "results/E26.3/20261229_1815", "results/E26.6/20261230_1358"
E29_CHECK = "experiments/E29/independent/e29_check.py"

VDD = 1.8
RTL, ZERO, CELL = "rtl", "zero delay", "cell delays"
BOTH = (ZERO, CELL)
AFTER = {RTL: 1000, ZERO: 1000, CELL: 350}      # ps from a clock edge to the change of an input
AGAIN = {4: 19, 8: 36, 16: 69}                  # cycles of a computation, its outputs included
SOME, EACH = 24, 512

CLEAN, ONE, CANCEL, PAIR, THREE, EIGHT = L.CLEAN, L.ONE, L.CANCEL, L.PAIR, L.THREE, L.EIGHT
SINGLES, NO_PLACE, DEVICES, ANY, ALL_WRONG = L.SINGLES, L.NO_PLACE, L.DEVICES, L.ANY, L.ALL_WRONG
NONE, TRIAL = L.NONE, L.TRIAL
WAYS = L.WAYS
ORDER = [(NONE, 3), (NONE, 4), (TRIAL, 3), (TRIAL, 4)]
RIGHT, DEAD = "right transform", "one input line dead"


# ---- the stages, from the standards --------------------------------------------------------

class Standard:
    """A transform: modulus, its root of unity and the order of that root, points, whether negacyclic."""

    def __init__(self, name, q, zeta, order, n, negacyclic, clock):
        self.name, self.q, self.zeta, self.order, self.n = name, q, zeta, order, n
        self.negacyclic, self.clock = negacyclic, clock
        self.width = q.bit_length()
        # 1-bit cells and 1-bit digits: a converter decision off by one adds 2^(s + d)
        self.a = np.unique([v * pow(2, k, q) % q for k in range(2 * self.width - 1) for v in (1, -1)])

    def full(self):
        """The matrix of the whole transform."""
        odd = 1 if self.negacyclic else 0
        step = self.zeta if self.negacyclic else pow(self.zeta, self.order // self.n, self.q)
        return powers(step, np.outer((2 if odd else 1) * np.arange(self.n) + odd, np.arange(self.n)), self.q)


def powers(base, exponents, q):
    """base^e mod q for a table of exponents."""
    exponents = np.asarray(exponents)
    column, value = [], 1
    for _ in range(int(exponents.max()) + 1):
        column.append(value)
        value = value * base % q
    return np.array(column, dtype=np.int64)[exponents]


SEVEN = Standard("7681", 7681, 5685, 256, 256, False, 10)
KEM = Standard("ML-KEM", 3329, 17, 256, 128, True, 10)
DSA = Standard("ML-DSA", 8380417, 1753, 512, 256, True, 15)


class Stage:
    """m points of a transform: g_i = g0 w^i, with g0 = zeta^(n/m) in the first stage of a negacyclic
    transform, where a row is zeta^(n/m (2i + 1)), and g0 = 1 in every other one."""

    def __init__(self, name, standard, m, first):
        self.name, self.standard, self.n, self.first = name, standard, m, first
        self.q, self.width, self.clock = standard.q, standard.width, standard.clock
        q = self.q
        self.w = pow(standard.zeta, standard.order // m, q)
        self.g0 = pow(standard.zeta, standard.n // m, q) if first else 1
        self.points = np.array([self.g0 * pow(self.w, i, q) % q for i in range(m)], dtype=np.int64)
        self.matrix = np.array([[pow(int(g), a, q) for a in range(m)] for g in self.points], dtype=np.int64)
        self.weights = np.array([[pow(self.w, -r * i % m, q) for i in range(m)] for r in range(4)], dtype=np.int64)
        self.starts = np.array([m * pow(self.g0, r, q) % q for r in range(4)], dtype=np.int64)
        self.folder = f"{name}"
        self.source = f"{RTL_FOLDER}/points_{name}.v"

    def constants(self):
        """What the circuits of this stage must have, by the names of the points file."""
        q, m = self.q, self.n
        return {"Q_MODULUS": q, "Q_WIDTH": self.width, "N_POINTS": m, "N_WIDTH": m.bit_length() - 1, "G0_CONST": self.g0,
                **{f"W{r}_CONST": pow(self.w, -r, q) for r in (1, 2, 3)},
                **{f"I{r}_CONST": int(-self.starts[r] % q) for r in range(4)}}

    def syndromes(self, y, x):
        refs = x.shape[1]
        return (y @ self.weights[:refs].T - self.starts[:refs] * x) % self.q

    def cyclic(self, x):
        """What the unit computes: a cyclic transform of the inputs, whatever the stage."""
        return x @ powers(self.w, np.outer(np.arange(self.n), np.arange(self.n)), self.q) % self.q


STAGES = {s.name: s for s in (
    Stage("q7681_16", SEVEN, 16, False), Stage("kem16", KEM, 16, True), Stage("kem8", KEM, 8, False), Stage("kem4", KEM, 4, True),
    Stage("kem4c", KEM, 4, False), Stage("dsa16", DSA, 16, True), Stage("dsa16c", DSA, 16, False), Stage("dsa4", DSA, 4, True),
    Stage("dsa4c", DSA, 4, False))}
WHOLE = "256 points"
# all sub-transforms of a polynomial: ML-KEM transforms the even and the odd coefficients, two halves of 128
PLANS = {("ML-KEM", "16 x 8"): ("kem16", "kem8"), ("ML-KEM", "4 x 4 x 8"): ("kem4", "kem4c", "kem8"),
         ("ML-DSA", "16 x 16"): ("dsa16", "dsa16c"), ("ML-DSA", "4 x 4 x 4 x 4"): ("dsa4", "dsa4c", "dsa4c", "dsa4c")}
HALVES = {"ML-KEM": 2, "ML-DSA": 1}


def blocks(name, plan):
    """The sub-transforms of every stage of a polynomial."""
    return [HALVES[name] * STAGES[s].standard.n // STAGES[s].n for s in plan]


# ---- decisions -----------------------------------------------------------------------------

def decide(stage, y, x, kind):
    """The decision on every output: verdict (0 clean, 1 repaired, 2 rejected), place, value, and the
    cycles from the last coefficient to the verdict where no decision waits for another. One wrong
    coefficient e at place i gives s_r = e w^(-ri); I search all places."""
    s, q, n, refs = stage.syndromes(y, x), stage.q, stage.n, x.shape[1]
    out = np.zeros((len(s), 4), dtype=np.int64)
    wrong = s.any(axis=1)
    out[wrong, 0] = 2
    if kind == "detector":
        out[:, 3] = 2
        return out
    first = s[:, 0]
    for i in range(n):
        here = (first != 0) & (s == first[:, None] * stage.weights[:refs, i] % q).all(axis=1)
        out[here, :3] = np.column_stack([np.ones(here.sum(), dtype=np.int64), np.full(here.sum(), i), first[here]])
    one = first * s[:, 2] % q == s[:, 1] ** 2 % q
    two = first * s[:, 3] % q == s[:, 1] * s[:, 2] % q if refs == 4 else np.ones(len(s), dtype=bool)
    # nothing to multiply; the first test fails; the second one; place after place
    tried = np.where(out[:, 0] == 1, out[:, 1], n - 1)
    out[:, 3] = np.select([first == 0, ~one, ~two], [3, 9, 11], 14 + 2 * (refs - 3) + tried)
    return out


def inverse_of(matrix, q):
    """The inverse of a small matrix mod q."""
    m = len(matrix)
    rows = [[int(v) for v in row] + [int(i == k) for k in range(m)] for i, row in enumerate(matrix)]
    for k in range(m):
        at = next(i for i in range(k, m) if rows[i][k] % q)
        rows[k], rows[at] = rows[at], rows[k]
        inverse = pow(rows[k][k], -1, q)
        rows[k] = [v * inverse % q for v in rows[k]]
        for i in range(m):
            if i != k and rows[i][k]:
                rows[i] = [(a - rows[i][k] * b) % q for a, b in zip(rows[i], rows[k])]
    return np.array([row[m:] for row in rows], dtype=np.int64)


def given_by(stage, s, m, in_a=True):
    """Which rows of syndromes m wrong coefficients at different places give, with values in A or any:
    the first m references fix the values at every m places, the others must agree."""
    q, refs = stage.q, s.shape[1]
    out = np.zeros(len(s), dtype=bool)
    for places in itertools.combinations(range(stage.n), m):
        g = stage.weights[:refs, list(places)]
        values = s[:, :m] @ inverse_of(g[:m], q).T % q
        good = (values != 0).all(axis=1) & (values @ g[m:].T % q == s[:, m:]).all(axis=1)
        if in_a:
            good &= np.isin(values, stage.standard.a).all(axis=1)
        out |= good
    return out


def of_kind(stage, s, kind):
    """Whether every row of syndromes is one of an output of this kind, as far as they show it."""
    q, wrong = stage.q, s.any(axis=1)
    if kind == CLEAN:
        return ~wrong
    if kind in (ONE, SINGLES):
        return given_by(stage, s, 1)
    if kind == CANCEL:
        return wrong & (s[:, 0] == 0) & given_by(stage, s, 2)
    if kind == PAIR:
        return given_by(stage, s, 2)
    if kind == THREE:
        return given_by(stage, s, 3)
    if kind == ANY:
        return given_by(stage, s, 2, in_a=False)
    if kind == NO_PLACE:
        products = s[:, 0] * s[:, 2] % q == s[:, 1] ** 2 % q
        if s.shape[1] == 4:
            products &= s[:, 0] * s[:, 3] % q == s[:, 1] * s[:, 2] % q
        return products & (s[:, 0] != 0) & ~given_by(stage, s, 1, in_a=False)
    return wrong


def in_stream(n, alone):
    """The cycles from the last coefficient to the verdict when the next output follows at once. A
    decision starts when its output is complete and the verdict before it is out; an output begins when
    the one before it has been taken. `alone` are the cycles of each without waiting."""
    out, last, verdict, before = [], 0, -10 ** 9, -10 ** 9
    for c, cycles in enumerate(alone):
        last = max(last, before - 1) + n + 1 if c else 0
        before, verdict = verdict, max(last + 1, verdict) + cycles - 1
        out.append(verdict - last)
    return np.array(out, dtype=np.int64)


# ---- circuits and simulations --------------------------------------------------------------

GATE, HORNER, SYNDROMES = "rtl/E26/clock_gate.v", f"{RTL_FOLDER}/horner_wide.v", f"{RTL_FOLDER}/stage_syndromes.v"
MULTIPLIERS = {"7681": "rtl/E5.1/modmul_barrett.v", "ML-KEM": "rtl/E5.1/modmul_barrett.v",
               "ML-DSA": f"{RTL_FOLDER}/modmul_dilithium.v"}
TOPS = {"detector": "detector_top", "trial": "trial_top", "recomputation": "ntt_small", "first output": "input_row"}


class Circuit:
    """A circuit: its stage (None for the first output of 256 points), what it does, its references,
    its sources and its netlist."""

    def __init__(self, stage, kind, refs=0):
        self.stage, self.kind, self.refs, self.is_check = stage, kind, refs, refs > 0
        self.place = stage.name if stage else WHOLE
        self.what = f"{kind}{refs or ''}"
        self.name = f"{self.what}, {self.place}"
        self.slug = L.slug(self.name)
        self.netlist, self.top = f"{OUT}/{self.slug}.v", TOPS[kind]
        self.standard = stage.standard if stage else SEVEN
        self.n, self.q, self.clock = stage.n if stage else 256, self.standard.q, self.standard.clock
        self.folder = stage.name if stage else "whole"
        points, multiplier = [stage.source] if stage else [], MULTIPLIERS[self.standard.name]
        own = {"detector": [HORNER, SYNDROMES, "rtl/E26.2/detector_stream.v"],
               "trial": [HORNER, SYNDROMES, "rtl/E26.2/trial_stream.v", multiplier],
               "recomputation": ["rtl/E26/modsub.v", "rtl/E5.1/modadd.v", multiplier, "rtl/E26.2/ntt_small.v"],
               "first output": [HORNER, f"{RTL_FOLDER}/input_row.v"]}[kind]
        self.sources = [*points, *(["rtl/E26.2/three_references.v"] if refs == 3 else []), GATE, *own]


CIRCUITS = {c.name: c for c in (
    *(Circuit(s, kind, refs) for s in STAGES.values() for kind, refs in (
        ("detector", 3), ("detector", 4), ("trial", 3), ("trial", 4), ("recomputation", 0), ("first output", 0))),
    Circuit(None, "first output"))}
CHECKS = [c for c in CIRCUITS.values() if c.is_check]


def digit_times():
    """The time that an array takes for one digit of its inputs (ns), by the stages of 16 and of 4
    points of 7681 in E10.1; 8 points have that of 16 rows."""
    rows = {r["case"]: number(r["time_per_transform_ns"]) / float(r["runs_per_array"]) / SEVEN.width
            for r in table(C.Run("results/E10.1/20261226_0226", "."), E10_1) if r["case"].startswith("stage of")}
    sixteen, four = (rows[f"stage of {m} points of E29, 1-bit cells"] for m in (16, 4))
    return {16: sixteen, 8: sixteen, 4: four}


DIGIT_NS = digit_times()
PERIOD = {s.name: round(DIGIT_NS[s.n] * s.width / s.clock) for s in STAGES.values()}
PERIOD[WHOLE] = C.PERIOD                                         # that of the checkers of E26.1


class Sim:
    """One simulation of the run: a window (k a number), a stream of decisions (`decisions`, `alone`) or
    the cases of a first output (`cases`)."""

    def __init__(self, circuit, k, simulation, label, files, count, period=None):
        self.circuit, self.k, self.simulation, self.label = circuit, k, simulation, label
        self.files, self.count, self.period = files, count, period
        self.stem = f"{circuit.slug}_{k}_{simulation.replace(' ', '_')}"
        self.lines = f"rtl/{circuit.folder}/{self.stem}.txt"
        self.window = isinstance(k, int)
        tail = f"{k}_{simulation.replace(' ', '_')}"
        self.report, self.script = f"{OUT}/{circuit.slug}_power_{tail}.txt", f"{SCRIPTS}/power_{circuit.slug}_{tail}.tcl"

    def vectors(self, run):
        """The input files as tables: outputs and inputs of the references, or inputs and first outputs."""
        c = self.circuit
        widths = (c.n, c.refs) if c.is_check else (c.n, 1)
        return [C.words(run, run.path(f"rtl/{c.folder}/{f}.hex")).reshape(-1, m) for f, m in zip(self.files, widths)]


def sets_of(run, stage):
    """The sets of decisions of a stage with their numbers; those of the devices as many as I draw."""
    eight = [(EIGHT, EACH)] if stage.n > 4 else []
    return [(CLEAN, 16), (SINGLES, stage.n * len(stage.standard.a)), (CANCEL, EACH), (PAIR, EACH), (THREE, EACH), *eight,
            (ANY, EACH), (ALL_WRONG, EACH), (NO_PLACE, EACH), (DEVICES, len(run.devices[stage.name]))]


def kinds_of(stage):
    return [CLEAN, ONE, CANCEL, PAIR, THREE] + ([EIGHT] if stage.n > 4 else [])


def all_simulations(run):
    out = []
    for c in CIRCUITS.values():
        period = PERIOD[c.place]
        if c.is_check:
            sizes = [m for _, m in sets_of(run, c.stage)]
            for k, simulation, part, count in (
                    ("decisions", RTL, "all", sum(sizes)), ("alone", RTL, "all", sum(sizes)),
                    *(("decisions", s, "some", sum(min(m, SOME) for m in sizes)) for s in BOTH)):
                out.append(Sim(c, k, simulation, k, [f"decisions_{c.refs}_{part}_{v}" for v in "yx"], count))
            windows = [(kind, [f"window_{c.refs}_{k}_{v}" for v in "yx"], 8, period) for k, kind in enumerate(kinds_of(c.stage))]
        elif c.kind == "recomputation":
            windows = [(L.ONCE, ["recompute_0_x"], 16, 0), (f"one every {period} cycles", [f"recompute_{period}_x"], 16, period)]
        else:
            windows = [(CLEAN, ["row_window_x", "row_window_y"], 8, period)]
            out += [Sim(c, "cases", s, "cases", ["row_cases_x", "row_cases_y"], 128) for s in (RTL, *BOTH)]
        out += [Sim(c, k, simulation, label, files, count, every) for k, (label, files, count, every) in enumerate(windows)
                for simulation in BOTH]
    return out


class Drive(D.Drive):
    """My driver of E26.3, for any clock: the inputs of a circuit as a list of times (ps) and values."""

    def __init__(self, netlist, clock, after):
        super().__init__(netlist)
        self.clock, self.after = 1000 * clock, after

    def bench(self):
        text = super().bench()
        if text.count("always #5 clk") != 1:
            raise ValueError("the clock of the bench")
        return text.replace("always #5 clk", f"always #{self.clock / 2000:g} clk")

    def rising(self, cycle):
        """The inputs of a cycle, a moment after its rising edge."""
        return self.clock // 2 + self.clock * cycle + self.after

    def falling(self, cycle):
        return self.clock + self.clock * cycle


FIRST = 5                                       # the cycle of the first input, after the reset


def drive_of(sim, netlist, vectors):
    """My inputs for a simulation, and how I read its outputs."""
    c, n = sim.circuit, sim.circuit.n
    drive, period = Drive(netlist, c.clock, AFTER[sim.simulation]), sim.period
    if c.is_check:
        y, x = vectors
        period = period or n + 1 + 40                            # longer than any verdict
        for k in range(len(y)):
            start = FIRST + k * period
            drive.put(drive.rising(start), **{f"x{r}": v for r, v in enumerate(x[k])})
            drive.put(drive.falling(start), begin_t=1)
            drive.put(drive.rising(start + 1), begin_t=0)
            for i in range(n):
                drive.put(drive.rising(start + 1 + i), y_valid=1, y=y[k, n - 1 - i])
            drive.put(drive.rising(start + 1 + n), y_valid=0)
        # from the second begin to the last one
        drive.window = drive.falling(FIRST + period), drive.falling(FIRST + (len(y) - 1) * period), (len(y) - 2) * period

        def read(out):
            rows = np.flatnonzero(out["valid"] == 1)
            repaired = out["corrected"][rows] == 1 if "corrected" in out else np.zeros(len(rows), dtype=bool)
            got = np.zeros((len(rows), 4), dtype=np.int64)
            got[:, 0] = np.where(out["clean"][rows] == 1, 0, np.where(repaired, 1, 2))
            for k, port in ((1, "location"), (2, "repair_value")):
                if port in out:
                    got[:, k] = np.where(repaired, out[port][rows], 0)
            got[:, 3] = rows - (FIRST + np.arange(len(rows)) * period + n) - 1
            return got
        return drive, read
    x = vectors[0]
    period = period or (AGAIN[n] if c.kind == "recomputation" else n + 4)
    for k in range(len(x)):
        start = FIRST + k * period
        if c.kind == "recomputation":
            for i in range(n // 2):
                drive.put(drive.rising(start + i), in_valid=1, in_a=x[k, 2 * i], in_b=x[k, 2 * i + 1])
            drive.put(drive.rising(start + n // 2), in_valid=0, in_a=0, in_b=0)
        else:
            for i in range(n):
                drive.put(drive.rising(start + i), begin_t=i == 0, x_valid=1, x=x[k, n - 1 - i])
            drive.put(drive.rising(start + n), x_valid=0, begin_t=0, y_valid=1, y0=vectors[1][k, 0])
            drive.put(drive.rising(start + n + 1), y_valid=0)
    drive.window = drive.rising(FIRST), drive.rising(FIRST + len(x) * period), len(x) * period
    if c.kind == "recomputation":
        def read(out):
            rows = np.flatnonzero(out["out_valid"] == 1)
            return np.column_stack([out["out_a"][rows], out["out_b"][rows]]).reshape(-1, n)
    else:
        def read(out):
            return out["good"][np.flatnonzero(out["valid"] == 1)][:, None]
    return drive, read


def expected(sim, vectors):
    """What a simulation must give, by my own model: verdict, place, value and cycles of every decision
    without waiting, the outputs of the transforms, or whether the first output agrees."""
    c = sim.circuit
    if c.is_check:
        return decide(c.stage, *vectors, c.kind)
    if c.kind == "recomputation":
        return c.stage.cyclic(vectors[0])
    g0 = c.stage.g0 if c.stage else 1
    return (vectors[0] @ powers(g0, np.arange(c.n), c.q) % c.q == vectors[1][:, 0]).astype(np.int64)[:, None]


# ---- what I map, time and simulate ---------------------------------------------------------

def mapping_script(c, stat, netlist):
    aim = {10: 8000, 15: 12500}[c.clock]                         # ps, what the mapping aims at
    return [f"read_liberty -lib {C.TYPICAL}", f"read_verilog -sv {' '.join(C.SIZE)} -DGATE_CELL {' '.join(c.sources)}",
            f"hierarchy -check -top {c.top}", f"synth -top {c.top} -flatten", f"dfflibmap -liberty {C.MAPPING}",
            f"abc -D {aim} -constr {C.CONSTRAINTS} -liberty {C.MAPPING}", "clean", f"tee -o {stat} stat -liberty {C.TYPICAL}",
            f"write_verilog -noattr {netlist}"]


def my_mapping(c, work):
    """The netlist of a circuit, mapped again from its sources."""
    folder = work / "map" / c.slug
    script = "\n".join(mapping_script(c, folder / "stat.txt", folder / "netlist.v")) + "\n"
    same, done, marks = D.same_inputs(folder, [ROOT / s for s in (*c.sources, C.TYPICAL, C.MAPPING, C.CONSTRAINTS)],
                                      script.replace(str(work), "work"))
    if not same:
        (folder / "map.ys").write_text(script)
        C.sh(["yosys", "-q", "-s", str(folder / "map.ys")])
        done.write_text(json.dumps(marks) + "\n")


def my_timing(c, work):
    """Timing at both corners with every port at the clock edge, and the delays of the cells, those of
    the clock gates from clock to gated clock set to 0, as the simulator reads them."""
    folder = work / "sta" / c.slug
    same, done, marks = D.same_inputs(folder, [ROOT / p for p in (c.netlist, C.TYPICAL, C.SLOW_CORNER)], str(c.clock))
    if same:
        return
    body = ["report_worst_slack -max -digits 4", "report_worst_slack -min -digits 4",
            "report_check_types -max_slew -max_capacitance -violators", "report_net -digits 5 clk"]
    for corner, library in (("typical", C.TYPICAL), ("slow", C.SLOW_CORNER)):
        lines = C.sta_head(library, c.netlist, c.top, c.clock) + C.ports_at_the_edge() + body
        if corner == "typical":
            lines.append(f"write_sdf -digits 4 -no_timestamp -no_version {folder}/cells.sdf")
        (folder / f"{corner}.tcl").write_text("\n".join(lines) + "\n")
        C.sh(["sta", "-no_splash", "-exit", str(folder / f"{corner}.tcl")], folder / f"{corner}.txt")
    cells = re.split(r"(?=\n \(CELL\n)", (folder / "cells.sdf").read_text())
    for i, cell in enumerate(cells):
        if f'(CELLTYPE "{C.GATE}")' in cell:
            cells[i] = re.sub(r"\(IOPATH CLK GCLK \([^)]*\) \([^)]*\)\)",
                              "(IOPATH CLK GCLK (0.0000::0.0000) (0.0000::0.0000))", cell)
    (folder / "icarus.sdf").write_text(re.sub(r"\((-?[\d.]+)::(-?[\d.]+)\)", r"(\1:\1:\2)", "".join(cells)))
    (folder / "cells.sdf").unlink()
    done.write_text(json.dumps(marks) + "\n")


def simulate(sim, drive, netlist, work, power):
    """A simulation with my bench: what it prints and, with `power`, the power report and the switching
    power by my own count."""
    c = sim.circuit
    folder, sdf = work / "sim" / sim.stem, work / "sta" / c.slug / "icarus.sdf"
    lines, bench = drive.lines(), drive.bench()
    inputs = [ROOT / s for s in c.sources] if sim.simulation == RTL else [ROOT / c.netlist, ROOT / C.CELL_MODELS]
    inputs += [sdf] if sim.simulation == CELL else []
    same, done, marks = D.same_inputs(folder, inputs, lines + bench + str(drive.window) + str(power))
    if same:
        return
    (folder / "bench.v").write_text(bench)
    (folder / "events.txt").write_text(lines)
    vvp, vcd = folder / "sim.vvp", folder / "activity.vcd"
    models = {RTL: [*C.SIZE, *c.sources], ZERO: ["-DFUNCTIONAL", "-DUNIT_DELAY=#1", C.PRIMITIVES, C.CELL_MODELS, c.netlist],
              CELL: ["-gspecify", C.PRIMITIVES, str(work / "cells_timing.v"), c.netlist]}[sim.simulation]
    C.sh(["iverilog", "-g2012", "-s", "bench", "-o", str(vvp), *models, str(folder / "bench.v")])
    extra = [f"+SDF={sdf}"] if sim.simulation == CELL else []
    out, err = C.sh(["vvp", "-n", str(vvp), *extra, f"+EVENTS={folder}/events.txt", f"+FROM={drive.window[0]}",
                     f"+TO={drive.window[1] + (0 if power else 60 * drive.clock)}", *([f"+VCD={vcd}"] if power else
                                                                                       ["+VCD=/dev/null"])])
    (folder / "out.txt").write_text(out)
    (folder / "messages.txt").write_text("\n".join(
        line for line in (out + err).splitlines() if "SDF" in line and "Cannot find" not in line))
    if power:
        script = folder / "power.tcl"
        script.write_text("\n".join(C.sta_head(C.TYPICAL, c.netlist, c.top, c.clock) + [
            f"read_vcd -scope bench/DUT {vcd}", "report_activity_annotation", "report_power -digits 6"]) + "\n")
        C.sh(["sta", "-no_splash", "-exit", str(script)], folder / "power.txt")
        counts, seconds = L.changes(vcd)
        own = D.switching_power(netlist, D.ClockTree(netlist), counts, seconds, {})
        (folder / "switching.json").write_text(json.dumps(own) + "\n")
        vcd.unlink()
    vvp.unlink()
    done.write_text(json.dumps(marks) + "\n")


# ---- the arithmetic, on benches of my own --------------------------------------------------

HORNER_BENCH = """`timescale 1ns / 1ps
module bench;
    reg [{w}:0] a = 0;
    reg [{w1}:0] y = 0;
    integer file;
    reg [2047:0] name;
    wire [{w1}:0] p;
    reduce_partial #(.Q({q}), .W({width})) u_p (.a(a), .r(p));
{units}
    initial begin
        if ($value$plusargs("IN=%s", name)) file = $fopen(name, "r");
        while ($fscanf(file, "%h %h", a, y) == 2) begin
            #1 $display("R %h{format}", p{shown});
        end
        $finish(0);
    end
endmodule
"""
HORNER_UNIT = """    wire [{w}:0] r{k};
    wire [{w1}:0] p{k};
    horner_step #(.Q({q}), .W({width}), .C({c})) u_h{k} (.a(a), .y(y), .r(r{k}));
    reduce_partial #(.Q({q}), .W({width})) u_p{k} (.a(r{k}), .r(p{k}));"""
MULTIPLIER_BENCH = """`timescale 1ns / 1ps
module bench;
    reg clk = 0, rst_n = 0, go = 0;
    reg [{w1}:0] a = 0, b = 0;
    wire [{w1}:0] r;
    wire out_valid;
    integer file, taken = 2, waited = 0;
    reg [2047:0] name;
    modmul_barrett #(.Q({q}), .W({width})) DUT (.clk(clk), .rst_n(rst_n), .in_valid(go), .a(a), .b(b), .r(r),
                                                .out_valid(out_valid));
    always #5 clk = ~clk;
    initial if ($value$plusargs("IN=%s", name)) file = $fopen(name, "r");
    always @(negedge clk) begin
        if (rst_n && out_valid) $display("R %h", r);
        rst_n = 1;
        if (taken == 2) taken = $fscanf(file, "%h %h", a, b);
        go = taken == 2;
        if (!go) waited = waited + 1;
        if (waited == 8) $finish(0);
    end
endmodule
"""
PAIRS = {"horner": 4000, "multiplier": {"7681": 20000, "ML-KEM": 20000, "ML-DSA": 120000}}


def horner_constants(stage):
    """Every constant that a Horner step of this stage has."""
    found = stage.constants()
    names = [f"W{r}_CONST" for r in (1, 2, 3)] + [f"I{r}_CONST" for r in range(4)] + ["G0_CONST"]
    return sorted({1} | {found[n] for n in names})


def edges(q, bits):
    """Values at which a carry or a comparison changes, below 2^bits."""
    values = {0, 1, 2, q - 1, q, q + 1, 2 * q - 1, 2 * q, 2 * q + 1, q + 2 ** q.bit_length() - 1}
    values |= {2 ** k + d for k in range(bits + 1) for d in (-1, 0, 1)}
    return np.array(sorted(v for v in values if 0 <= v < 2 ** bits), dtype=np.int64)


def horner_vectors(stage):
    """States and new coefficients: every pair of extremes, then random ones."""
    rng = np.random.default_rng([267, *stage.name.encode()])
    a, y = edges(stage.q, stage.width + 1), edges(stage.q, stage.width)
    y = y[y < stage.q]
    pairs = np.array(list(itertools.product(a.tolist(), y.tolist())), dtype=np.int64)
    more = np.column_stack([rng.integers(0, 2 ** (stage.width + 1), PAIRS["horner"]), rng.integers(0, stage.q, PAIRS["horner"])])
    return np.concatenate([pairs, more])


def horner_model(stage, constant, a, y):
    """The step as the head of the circuit states it: the sum of its terms, then H 2^W mod q + L; and
    the sum."""
    q, w = stage.q, stage.width
    total = y.copy()
    for k in range(w + 1):
        total = total + (a >> k & 1) * (constant * pow(2, k, q) % q)
    return (total >> w) * pow(2, w, q) % q + (total & (1 << w) - 1), total


def product_vectors(standard):
    rng = np.random.default_rng([2670, standard.q])
    one = edges(standard.q, standard.width)
    one = one[one < standard.q]
    pairs = np.array(list(itertools.product(one.tolist(), one.tolist())), dtype=np.int64)
    return np.concatenate([pairs, rng.integers(0, standard.q, (PAIRS["multiplier"][standard.name], 2))])


def run_bench(work, name, bench, sources, vectors):
    """A bench on a list of pairs."""
    folder = work / "arithmetic" / name
    lines = "\n".join(f"{a:x} {b:x}" for a, b in vectors.tolist()) + "\n"
    same, done, marks = D.same_inputs(folder, [ROOT / s for s in sources if s.endswith(".v")], bench + lines)
    if same:
        return
    (folder / "bench.v").write_text(bench)
    (folder / "pairs.txt").write_text(lines)
    C.sh(["iverilog", "-g2012", "-s", "bench", "-o", str(folder / "sim.vvp"), *sources, str(folder / "bench.v")])
    C.sh(["vvp", "-n", str(folder / "sim.vvp"), f"+IN={folder}/pairs.txt"], folder / "out.txt")
    (folder / "sim.vvp").unlink()
    done.write_text(json.dumps(marks) + "\n")


def simulate_arithmetic(work):
    for stage in STAGES.values():
        size = {"q": stage.q, "width": stage.width, "w": stage.width, "w1": stage.width - 1}
        constants = horner_constants(stage)
        units = "\n".join(HORNER_UNIT.format(k=k, c=c, **size) for k, c in enumerate(constants))
        shown = "".join(f", r{k}, p{k}" for k in range(len(constants)))
        bench = HORNER_BENCH.format(units=units, format=" %h %h" * len(constants), shown=shown, **size)
        run_bench(work, f"horner_{stage.name}", bench, [stage.source, HORNER], horner_vectors(stage))
    for standard in (SEVEN, KEM, DSA):
        size = {"q": standard.q, "width": standard.width, "w1": standard.width - 1}
        run_bench(work, f"multiplier_{standard.name}", MULTIPLIER_BENCH.format(**size), [MULTIPLIERS[standard.name]],
                  product_vectors(standard))


# ---- what I make before the comparison -----------------------------------------------------

def device_errors(stage, seed, e29, instances=4, inputs=512):
    """The errors of wrong sub-transforms of the devices of E29 on arrays with the matrix of this stage,
    in slices of as many bits as the modulus has: every device, calibration and time, with the deviations
    and the trace model of the independent check of E29; of the wrong ones of every case the first, then as
    many as are kept in the order of a permutation, as in E26.2."""
    q, m, bits = stage.q, stage.n, stage.width
    e29.Q, e29.BITS = q, bits
    e29.WEIGHT = np.array([[pow(2, s + d, q) for d in range(bits)] for s in range(bits)], dtype=np.int64)
    array = object.__new__(e29.Staging)
    array.r, array.L, array.F, array.slices = m, 1, stage.matrix, [stage.matrix >> k & 1 for k in range(bits)]
    e25, rng, out = e29.import_e25(), np.random.default_rng([seed, 1]), []
    cases = list(itertools.product(range(3), range(2), range(instances)))
    each = -(-EACH // (len(cases) * len(e29.TIMES))) + 8
    for d, c, k in cases:
        deviations = e29.e25_deviations(e25, d, c, m, k, array)[0]
        for j in range(len(e29.TIMES)):
            e, _ = e29.array_errors(deviations[j], rng.integers(0, q, (m, inputs)))
            out.append(e[:, np.flatnonzero(e.any(axis=0))[:each]])
    out = np.concatenate(out, axis=1)
    return out[:, rng.permutation(out.shape[1])[:EACH]].T


# circuits that I map again: every kind and every multiplier, and both forms of a stage of ML-DSA
MAPPED = [f"{what}, {place}" for place in ("kem16", "dsa4c") for what in ("detector3", "detector4", "trial3", "trial4",
                                                                        "recomputation", "first output")] + [
    "detector3, q7681_16", "trial4, dsa16", f"first output, {WHOLE}"]
# and whose windows I give a power report also with every gate at once
MEASURED = ("kem16", "kem4", WHOLE)
SPARSE = "detector3, kem4"                      # simulated once more with twice the time between two outputs


def prepare(run, work, reuse, progress=True):
    if not reuse:
        for part in ("map", "sta", "sim", "arithmetic", "planted"):
            shutil.rmtree(work / part, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    (work / "cells_timing.v").write_text(C.strip_timing_checks((ROOT / C.CELL_MODELS).read_text())[0])
    seed = json.loads((ROOT / E26_2 / "config.json").read_text())["config"]["VEC_SEED"]
    e29 = C.load_module(E29_CHECK, "e29_check")
    run.devices = {s.name: device_errors(s, seed, e29) for s in STAGES.values()}
    simulate_arithmetic(work)
    library, sims, mine = D.read_library(C.TYPICAL), all_simulations(run), []
    for name in MAPPED:
        my_mapping(CIRCUITS[name], work)
    if progress:
        print("    arithmetic simulated, circuits mapped", file=sys.stderr, flush=True)
    for c in CIRCUITS.values():
        my_timing(c, work)
        netlist = D.netlist_of(run, c.netlist, library)
        own = {(s.k, s.simulation): s for s in sims if s.circuit is c}
        first, second = own[0, CELL], own.get((1, CELL)) or own["cases", CELL]
        plan = [(first, CELL, True), (first, ZERO, c.place in MEASURED), (first, RTL, False), (second, ZERO, False),
                (second, RTL, False)]
        for s, simulation, power in plan:
            s = Sim(c, s.k, simulation, s.label, s.files, s.count, s.period)
            simulate(s, drive_of(s, netlist, s.vectors(run))[0], netlist, work, power)
            mine.append((s, power))
        if c.name == SPARSE:
            s = Sim(c, "sparse", CELL, first.label, first.files, first.count, 2 * first.period)
            simulate(s, drive_of(s, netlist, s.vectors(run))[0], netlist, work, True)
        if progress:
            print(f"    timed and simulated: {c.name}", file=sys.stderr, flush=True)
    return {"library": library, "sims": sims, "mine": mine}


# ---- A: files, scripts, constants ----------------------------------------------------------

TABLES = ["implementation", "decisions", "energy", "each", "per_polynomial", "first_output", "first_output_cases"]
HASHES = "programs, circuits, testbenches and earlier tables have the hashes that the run kept"


def log_name(run):
    return f"logs/E26.7/E26.7_{run.name}.log"


def expected_files(run, facts):
    files = [run.path(f"{t}.csv") for t in TABLES] + [run.path("config.json"), log_name(run), PROTOCOL, E10_1]
    for stage in STAGES.values():
        files += [stage.source, *(f"{RTL_FOLDER}/tab_{t}_{stage.name}.hex" for t in ("inv", "tw"))]
    for c in CIRCUITS.values():
        files += [c.netlist, *c.sources, f"{OUT}/{c.slug}_stat.txt", f"{SCRIPTS}/{c.slug}.ys",
                  *(f"{OUT}/{c.slug}_{t}.txt" for t in ("timing", "timing_slow")),
                  *(f"{SCRIPTS}/{t}_{c.slug}.tcl" for t in ("timing", "timing_slow"))]
    for s in facts["sims"]:
        files += [run.path(s.lines), *(run.path(f"rtl/{s.circuit.folder}/{f}.hex") for f in s.files)]
        files += [s.report, s.script] if s.window else []
    files += [f"{e}/energy.csv" for e in (E26_1, E26_2, E26_3, E26_6)]
    return list(dict.fromkeys(files))


def check_plan(report, run, facts, state):
    report.say("A. files, scripts, constants")
    marks = json.loads(run.text(run.path("config.json")))["files"]
    changed = [p for p, v in marks.items() if C.sha256_of(run.where(p)) != v]
    report.count(HASHES, len(marks), len(changed), ", ".join(changed[:3]))
    differ = [c.name for c in CIRCUITS.values() if C.script_lines(run.text(f"{SCRIPTS}/{c.slug}.ys")) !=
              mapping_script(c, f"{OUT}/{c.slug}_stat.txt", c.netlist)]
    report.count("the mapping of every circuit is that of E26.2 with these sources, aimed at 8 ns, for ML-DSA at 12.5 ns",
                 len(CIRCUITS), len(differ), ", ".join(differ[:3]))
    differ, scripts = [], 0
    for c in CIRCUITS.values():
        for corner, library in (("timing", C.TYPICAL), ("timing_slow", C.SLOW_CORNER)):
            lines = C.script_lines(run.text(f"{SCRIPTS}/{corner}_{c.slug}.tcl"))
            wanted = [*C.sta_head(library, c.netlist, c.top, c.clock), "set_input_delay 0 -clock clk $ins",
                      "set_output_delay 0 -clock clk [all_outputs]", f"set_load {C.LOAD} [all_outputs]"]
            scripts += 1
            differ += [f"{corner} {c.name}"] * any(w not in lines for w in wanted)
    for s in (s for s in facts["sims"] if s.window):
        lines = C.script_lines(run.text(s.script))
        head = C.sta_head(C.TYPICAL, s.circuit.netlist, s.circuit.top, s.circuit.clock)
        scripts += 1
        differ += [s.stem] * (lines[:4] != head or not lines[-2].endswith(f"/{s.stem}.vcd") or len(lines) != 6)
    report.count("the scripts of timing and power: library, netlist, clock of 10 ns or of 15 ns, ports at the clock edge, the "
                 "activity of their window", scripts, len(differ), ", ".join(differ[:3]))
    wrong, values = [], 0
    for stage in STAGES.values():
        found = {k: int(v) for k, v in re.findall(r"`define (\w+)\s+(\d+)", run.text(stage.source))}
        want = stage.constants()
        w, q, m = stage.w, stage.q, stage.n
        tables = {"inv": [pow(w, -i, q) for i in range(m)], "tw": [pow(w, i, q) for i in range(m // 2)]}
        values += len(want) + sum(map(len, tables.values()))
        wrong += [f"{stage.name}, {k}" for k in want.keys() | found.keys() if want.get(k) != found.get(k)]
        wrong += [f"{stage.name}: order of w"] * (pow(w, m // 2, q) != q - 1)
        for name, column in tables.items():
            wrong += [f"tab_{name}_{stage.name}"] * (C.words(run, f"{RTL_FOLDER}/tab_{name}_{stage.name}.hex").tolist() != column)
    report.count("R0: every constant and table of the nine stages from 7681 and 5685, 3329 and 17, 8380417 and 1753: g0, w^(-r), "
                 "-m g0^r, w^(-i), w^t", values, len(wrong), ", ".join(wrong[:4]))
    state["R0"] = not wrong
    text = re.findall(r"\] (\w+): q = (\d+), g0 = (\d+), w = (\d+), one sub-transform every (\d+) cycles of (\d+) ns; constants and "
                      r"tables of the circuit: (\w+)$", run.text(log_name(run)), re.M)
    report.equal("log: modulus, g0, w, period and clock of every stage; the period is the time that the arrays of E10.1 take for a "
                 "digit, times the digits", [[s.name, *map(str, (s.q, s.g0, s.w, PERIOD[s.name], s.clock)), "True"]
                                             for s in STAGES.values()], [list(v) for v in text])


# ---- B: arithmetic -------------------------------------------------------------------------

def staged(name, plan, x):
    """A transform in the stages of a plan, from the sub-transforms and the products between them, on
    inputs in rows; and the number of sub-transforms of every stage."""
    standard = STAGES[plan[0]].standard
    q, counts = standard.q, [0] * len(plan)

    def part(x, depth, base, odd):
        # rows of x: sum_j x_j base^((2k + 1) j) in the first stage of a negacyclic transform, else base^(k j)
        stage, points = STAGES[plan[depth]], x.shape[1]
        rest = points // stage.n
        counts[depth] += rest
        row = powers(base, (2 * np.arange(stage.n) + 1 if odd else np.arange(stage.n)), q)
        if not np.array_equal(np.array([pow(int(v), rest, q) for v in row]), stage.points):
            raise ValueError(f"{stage.name} is no stage of {name}")
        u = np.stack([x[:, b::rest] @ stage.matrix.T % q for b in range(rest)], axis=2)        # (row, i, b)
        if rest == 1:
            return u[:, :, 0]
        out = np.empty_like(x)
        for i in range(stage.n):
            v = u[:, i] * powers(int(row[i]), np.arange(rest), q) % q
            out[:, i::stage.n] = part(v, depth + 1, pow(base, (2 if odd else 1) * stage.n, q), False)
        return out
    base = standard.zeta if standard.negacyclic else pow(standard.zeta, standard.order // standard.n, q)
    return part(x, 0, base, standard.negacyclic), [HALVES[name] * k for k in counts]


def check_arithmetic(report, run, state):
    report.say("B. arithmetic: references, plans, Horner step, reduction, multipliers")
    rng, bad, values = np.random.default_rng(2672), [], 0
    for stage in STAGES.values():
        q, m = stage.q, stage.n
        x = rng.integers(0, q, (400, m))
        y = np.array([[sum(int(v) * int(g) ** a for a, v in enumerate(row)) % q for g in stage.points] for row in x])
        right = stage.syndromes(y, x[:, :4])
        places, e = rng.integers(0, m, 400), rng.integers(1, q, 400)
        wrong = y.copy()
        wrong[np.arange(400), places] = (wrong[np.arange(400), places] + e) % q
        want = np.array([[int(v) * pow(stage.w, -r * int(i), q) % q for r in range(4)] for i, v in zip(places, e)])
        # the recurrence of the circuit: from the last output to the first, from the starting value -m g0^r x_r
        run_on = np.array([stage.constants()[f"I{r}_CONST"] for r in range(4)]) * x[:, :4] % q
        for i in range(m - 1, -1, -1):
            run_on = (run_on * np.array([pow(stage.w, -r, q) for r in range(4)]) + wrong[:, [i]]) % q
        values += 12 * 400
        bad += [stage.name] * bool(right.any() or not np.array_equal(stage.syndromes(wrong, x[:, :4]), want)
                                   or not np.array_equal(run_on, want))
    report.count("s_r = sum_i w^(-ri) y_i - m g0^r x_r is 0 for right outputs and e w^(-ri) for an error e at place i; the recurrence "
                 "of the circuits gives the same", values, len(bad), ", ".join(bad))
    bad, shown, state["plans"] = [], [], {}
    for (name, label), plan in PLANS.items():
        standard = STAGES[plan[0]].standard
        x = rng.integers(0, standard.q, (6, standard.n))
        y, counts = staged(name, plan, x)
        whole = standard.full()
        bad += [label] * (not np.array_equal(y, x @ whole.T % standard.q) or counts != blocks(name, plan))
        state["plans"][name, label] = dict(zip(dict.fromkeys(plan), (0,) * len(plan)))
        for s, k in zip(plan, counts):
            state["plans"][name, label][s] += k
        shown.append(f"{label}: " + ", ".join(f"{k} {s}" for s, k in state["plans"][name, label].items()))
    report.count("the sub-transforms of every plan, with the products between the stages, give the transform of the standard: "
                 "sum_j x_j zeta^((2k + 1) j)", len(PLANS), len(bad), "; ".join(shown))
    bounds, wrong, values, wrong_bound = [], [], 0, []
    for stage in STAGES.values():
        q, w, tops = stage.q, stage.width, []
        for c in horner_constants(stage):
            top = sum(c * pow(2, k, q) % q for k in range(w + 1)) + q - 1
            following = max(h * pow(2, w, q) % q for h in range((top >> w) + 1)) + 2 ** w - 1
            tops.append(top)
            high = 4 if w + 2 <= 16 else 5
            if w + 2 > (16 if high == 4 else 32) or top >= 2 ** (w + high) or following >= 2 ** (w + 1) or following >= q + 2 ** w:
                wrong_bound.append(f"{stage.name}, C = {c}")
        bounds.append(f"{stage.name} {max(tops) >> w}")
    report.count("Horner step, exact bounds for every constant: the sum fits its W + 4 bits (W + 5 for ML-DSA), the next state is "
                 "below q + 2^W and so below 2^(W + 1)", sum(len(horner_constants(s)) for s in STAGES.values()), len(wrong_bound),
                 "largest H: " + ", ".join(bounds))
    for stage in STAGES.values():
        pairs, constants = horner_vectors(stage), horner_constants(stage)
        a, y = pairs.T
        rows = re.findall(r"^R (.+)$", run.text(f"work/arithmetic/horner_{stage.name}/out.txt"), re.M)
        got = np.array([[int(v, 16) for v in row.split()] for row in rows], dtype=np.int64)
        want = [a % stage.q]
        congruent = True
        for c in constants:
            r, _ = horner_model(stage, c, a, y)
            congruent &= np.array_equal(r % stage.q, (a.astype(object) * c + y) % stage.q) and int(r.max()) < 2 ** (stage.width + 1)
            want += [r, r % stage.q]
        values += got.size
        wrong += [stage.name] * (not congruent or got.shape != (len(pairs), len(want)) or not np.array_equal(got, np.array(want).T))
    report.count("Horner step and reduce_partial in simulation, every constant of every stage: congruent to a C + y, below 2^(W + 1), "
                 "the state as I form it, reduced to [0, q)", values, len(wrong),
                 ", ".join(wrong) or f"all pairs of extremes and {PAIRS['horner']} random ones for each stage")
    wide = [v for v in range(2, 40) if v + 2 <= 32 and 2 * (2 ** v - 1) < 2 ** 31]
    third = {s.name: s.q > 2 ** (s.width + 1) / 3 for s in (SEVEN, KEM, DSA)}
    small = np.arange(2 ** (KEM.width + 1))
    twice = np.where(small >= 2 * KEM.q, small - 2 * KEM.q, small)
    whole = np.array_equal(np.where(twice >= KEM.q, twice - KEM.q, twice), small % KEM.q)
    state["widest"] = max(wide)
    report.count("reduce_partial takes two subtractions where 2^(W + 1) is at most 3 q, as for all three moduli; horner_wide.v holds "
                 "up to 30 bits (32 terms, constants below 2^31 while they are doubled)", 5,
                 list(third.values()).count(False) + int(not whole) + int(max(wide) != 30))
    # the fold of E26, H (2^W mod q) + L, for the largest H that a sum of W + 2 terms below q gives
    fold = {}
    for s in (SEVEN, KEM, DSA):
        high = ((s.width + 2) * (s.q - 1)) >> s.width
        fold[s.name] = high * pow(2, s.width, s.q) + 2 ** s.width - 1, 2 ** (s.width + 1)
    state["fold"] = fold
    report.say("    the fold of E26 in the place of the table: largest next state "
               + "; ".join(f"{k} {a}, {'below' if a < b else 'not below'} 2^(W + 1) = {b}" for k, (a, b) in fold.items()))
    # three folds with 2^23 = 2^13 - 1, from integers
    q, limits = DSA.q, [(DSA.q - 1) ** 2]
    for _ in range(3):
        limits.append((limits[-1] >> 23) * 8191 + 2 ** 23 - 1)
    good = pow(2, 23, q) == 8191 and limits[1] < 2 ** 37 and limits[2] < 2 ** 28 and limits[3] < 2 * q
    wrong, values = [] if good else ["bounds of the folds"], 4
    for standard in (SEVEN, KEM, DSA):
        pairs = product_vectors(standard)
        rows = re.findall(r"^R (\S+)$", run.text(f"work/arithmetic/multiplier_{standard.name}/out.txt"), re.M)
        got = np.array([int(v, 16) for v in rows], dtype=np.int64)
        values += len(pairs)
        wrong += [standard.name] * (not np.array_equal(got, pairs[:, 0] * pairs[:, 1] % standard.q))
    report.count("the multipliers in simulation, all pairs of extremes and random ones (120 000 for 8380417): a b mod q; three folds "
                 "of a product mod 8380417 end below 2 q", values, len(wrong), ", ".join(wrong)
                 or "after the folds at most " + ", ".join(str(v) for v in limits[1:]))


# ---- C: vectors ----------------------------------------------------------------------------

def check_vectors(report, run, facts, state):
    report.say("C. the vectors of the windows and of the decisions")
    kept = sorted(str(p.relative_to(ROOT / run.path("rtl"))) for p in (ROOT / run.path("rtl")).rglob("*") if p.is_file())
    wanted = {s.lines[4:] for s in facts["sims"]} | {f"{s.circuit.folder}/{f}.hex" for s in facts["sims"] for f in s.files}
    report.equal("rtl/: the inputs and the lines of every simulation of the protocol, no other", sorted(wanted), kept)
    for stage in STAGES.values():
        sets, differ, values = sets_of(run, stage), [], 0
        bounds = np.cumsum([0] + [m for _, m in sets])
        some = np.cumsum([0] + [min(m, SOME) for _, m in sets])
        errors = run.devices[stage.name]
        for refs in (3, 4):
            def read(part):
                return [C.words(run, run.path(f"rtl/{stage.name}/decisions_{refs}_{part}_{v}.hex")).reshape(-1, k)
                        for v, k in (("y", stage.n), ("x", refs))]
            (y, x), (y2, x2) = read("all"), read("some")
            values += len(y) + len(y2)
            if len(y) != bounds[-1] or len(y2) != some[-1] or max(y.max(), x.max()) >= stage.q:
                differ.append(f"{refs} references: {len(y)} and {len(y2)} outputs")
                continue
            s = stage.syndromes(y, x)
            differ += [f"{refs} references, {kind}" for (kind, _), a, b in zip(sets, bounds, bounds[1:])
                       if not of_kind(stage, s[a:b], kind).all()]
            a, b = bounds[1:3]
            found = decide(stage, y[a:b], x[a:b], "trial")
            if sorted(map(tuple, found[:, 1:3].tolist())) != list(itertools.product(range(stage.n), stage.standard.a.tolist())):
                differ.append(f"{refs} references: not every place with every value of A")
            if not np.array_equal(errors @ stage.weights[:refs].T % stage.q, s[bounds[-2]:]):
                differ.append(f"{refs} references: the errors of the devices")
            rows, rows2 = np.concatenate([y, x], axis=1), np.concatenate([y2, x2], axis=1)
            for (kind, _), a, b, c, d in zip(sets, bounds, bounds[1:], some, some[1:]):
                if {tuple(r) for r in rows2[c:d].tolist()} - {tuple(r) for r in rows[a:b].tolist()}:
                    differ.append(f"{refs} references, {kind}: the netlists take others")
        report.count(f"{stage.name}: {bounds[-1]} outputs, every one with the syndromes of its set: one wrong coefficient at each of "
                     f"{stage.n} places with all {len(stage.standard.a)} values of A = +-2^k, k = 0 .. {2 * stage.width - 2}; the last "
                     f"{len(errors)} with the errors of the devices of E29 that I draw", values, len(differ), "; ".join(differ[:3])
                     or f"up to {np.count_nonzero(errors, axis=1).max()} wrong coefficients")
    text = [list(map(int, v)) for v in re.findall(r"devices of E29: (\d+), up to (\d+) wrong coefficients$",
                                                   run.text(log_name(run)), re.M)]
    report.equal("log: how many wrong sub-transforms of the devices every stage has, and their most wrong coefficients",
                 [[len(e), int(np.count_nonzero(e, axis=1).max())] for e in run.devices.values()], text)
    bad, values = [], 0
    for sim in (s for s in facts["sims"] if s.window and s.circuit.kind == "detector" and s.simulation == CELL):
        s = sim.circuit.stage.syndromes(*sim.vectors(run))
        values += len(s)
        bad += [f"{sim.circuit.place}, {sim.files[0]}"] * (len(s) != 10 or not of_kind(sim.circuit.stage, s, sim.label).all())
    report.count("windows of the checks: ten outputs of their kind, one more before and after the eight", values, len(bad),
                 ", ".join(bad[:3]))
    bad, values = [], 0
    for stage in STAGES.values():
        x = [C.words(run, run.path(f"rtl/{stage.name}/recompute_{p}_x.hex")) for p in (0, PERIOD[stage.name])]
        values += x[0].size
        bad += [stage.name] * (len(x[0]) != 16 * stage.n or x[0].max() >= stage.q or x[0].tolist() != x[1].tolist())
    report.count("computing: the same 16 inputs one after the other and one in every period", values, len(bad), ", ".join(bad))
    bad, values, state["dead lines"] = [], 0, []
    for c in (c for c in CIRCUITS.values() if c.kind == "first output"):
        g0 = c.stage.g0 if c.stage else 1
        sim = next(s for s in facts["sims"] if s.circuit is c and s.k == "cases")
        x, y = sim.vectors(run)
        terms = x * powers(g0, np.arange(c.n), c.q) % c.q
        gap = (terms.sum(axis=1) - y[:, 0]) % c.q
        # the outputs of the last 64 lack exactly one term of the sum: that of a line at 0
        lines = [np.flatnonzero(t == v).tolist() for t, v in zip(terms[64:], gap[64:])]
        state["dead lines"].append(min(map(len, lines)))
        window = next(s for s in facts["sims"] if s.circuit is c and s.window)
        xw, yw = window.vectors(run)
        values += x.size + xw.size
        bad += [c.place] * bool(gap[:64].any() or not gap[64:].all() or not all(lines) or len(x) != 128 or len(xw) != 8
                                or max(x.max(), xw.max()) >= c.q
                                or ((xw * powers(g0, np.arange(c.n), c.q) % c.q).sum(axis=1) - yw[:, 0]).any() and
                                ((xw * powers(g0, np.arange(c.n), c.q) % c.q).sum(axis=1) % c.q != yw[:, 0]).any())
    report.count("first output: 64 transforms whose first output is sum_a x_a g0^a, 64 whose first output lacks the term of one line; "
                 "8 right ones in the window", values, len(bad), ", ".join(bad))


# ---- D: lines and decisions ----------------------------------------------------------------

LETTERS = {"detector": "C", "trial": "C", "recomputation": "Y", "first output": "G"}


def cached(run, sim):
    """My model of a simulation, made once for its input file."""
    key = run.path(f"rtl/{sim.circuit.folder}/{sim.files[0]}.hex"), ("model", sim.circuit.kind, sim.circuit.refs)
    if key not in run.memo:
        run.memo[key] = expected(sim, sim.vectors(run))
    return run.memo[key]


def compare(run, sim, text):
    """The lines of a simulation against my model: values, lines that differ, and the outputs that differ
    as the run counts them."""
    c, n, model = sim.circuit, sim.circuit.n, cached(run, sim)
    letter = LETTERS[c.kind]
    found, strange = C.lines_of(text, {letter: {"C": 5, "Y": n + 1, "G": 2}[letter], "T": 2, "W": 1})
    got = np.array(found[letter], dtype=np.int64)
    if got.ndim != 2 or len(got) > len(model):
        return model.size, len(model), len(model)
    numbered = int((got[:, 0] != np.arange(len(got))).sum())
    if c.is_check:
        cycles = model[:, 3]
        if sim.k == "decisions" and c.kind == "trial":
            cycles = in_stream(n, cycles.tolist())
        wrong = int((got[:, 1:4] != model[:len(got), :3]).any(axis=1).sum())
        differ = wrong + int((got[:, 4] != cycles[:len(got)]).sum())
        missing = sim.count - len(got) if not sim.window else int(not sim.count <= len(got) <= sim.count + 1)
    else:
        wrong = int((got[:, 1:] != model[:len(got)]).any(axis=1).sum())
        differ, missing = wrong, len(model) - len(got)
    closing = sim.count * (sim.period or AGAIN.get(n, 0)) if sim.window else None
    differ += strange + numbered + abs(missing)
    if sim.window:
        differ += int(found["W"] != [[closing]])
    if letter == "Y":
        differ += int(found["T"] != [[k, AGAIN[n] - 1] for k in range(sim.count)])
    return got.size, differ, wrong + (0 if sim.window else abs(missing))


def check_lines(report, run, facts, state):
    report.say("D. the lines of every simulation of the run against my model; decisions.csv, first_output_cases.csv")
    state.update({"G1": True, "G2": True, "G4": True, "wrong": {}})
    what = {"detector": "clean where every syndrome is 0, else rejected", "trial": "one wrong coefficient repaired, any other error "
            "rejected, every one at my cycle", "recomputation": "w^(jk) x mod q", "first output": "agrees with sum_a x_a g0^a or not"}
    for place in (*STAGES, WHOLE):
        for kind in what:
            own = [s for s in facts["sims"] if s.circuit.place == place and s.circuit.kind == kind]
            if not own:
                continue
            values, differ, bad = 0, 0, []
            for sim in own:
                v, d, state["wrong"][sim.stem] = compare(run, sim, run.text(run.path(sim.lines)))
                values, differ = values + v, differ + d
                bad += [sim.stem] * bool(d)
            report.count(f"{place}, {kind}: every line ({what[kind]})", values, differ,
                         f"{len(own)} simulations" + (f"; {', '.join(bad[:3])}" if bad else ""))
            state["G1" if own[0].circuit.is_check else "G2"] &= not differ
    mine, state["alone"], state["queued"] = [], {}, {}
    for c in CHECKS:
        sets = sets_of(run, c.stage)
        for name, simulation, label in (("decisions", RTL, "rtl"), ("alone", RTL, "rtl, alone"), ("decisions", ZERO, ZERO),
                                        ("decisions", CELL, CELL)):
            sim = next(s for s in facts["sims"] if s.circuit is c and s.k == name and s.simulation == simulation)
            model = cached(run, sim)
            cycles = model[:, 3]
            if name == "decisions" and c.kind == "trial":
                cycles = in_stream(c.n, cycles.tolist())
            state["alone" if name == "alone" else "queued"].setdefault(c.name, []).append(int(cycles.max()))
            sizes = [m if simulation == RTL else min(m, SOME) for _, m in sets]
            for (kind, _), a, b in zip(sets, np.cumsum([0] + sizes), np.cumsum(sizes)):
                part, times = model[a:b], cycles[a:b]
                verdicts = [int((part[:, 0] == v).sum()) for v in (0, 1, 2)]
                rejected = times[part[:, 0] == 2]
                mine.append([str(v) for v in (c.place, c.name, label, kind, b - a, *verdicts, 0, times.min(), times.max(),
                                              rejected.max() if len(rejected) else 0)])
    rows = [list(r.values()) for r in table(run, run.path("decisions.csv"))]
    report.equal("decisions.csv: every set in every simulation: number, verdicts, mismatches, cycles from the last coefficient to "
                 "the verdict and to the longest rejection, all from my model", mine, rows, f"{len(rows)} rows")
    state["decisions"], state["mismatches"] = sum(int(r[4]) for r in mine), sum(int(r[8]) for r in rows)
    state["G1"] &= not state["mismatches"]
    slowest = {c.name: max(state["alone"][c.name]) for c in CHECKS}
    late = [c.name for c in CHECKS if slowest[c.name] + c.n >= PERIOD[c.place]]
    report.count("G4: in every check the longest verdict that waits for no other comes before the outputs of the next sub-transform",
                 len(CHECKS), len(late), f"at most {max(slowest.values())} cycles after the last output; the shortest period is "
                 f"{min(PERIOD.values())} cycles")
    state["G4"] = not late
    mine = []
    for c in (c for c in CIRCUITS.values() if c.kind == "first output"):
        for simulation in (RTL, *BOTH):
            sim = next(s for s in facts["sims"] if s.circuit is c and s.k == "cases" and s.simulation == simulation)
            agree = cached(run, sim)[:, 0]
            mine += [[c.place, c.name, simulation, label, "64", str(int(part.sum())), str(want), "0"] for label, part, want in
                     ((RIGHT, agree[:64], 64), (DEAD, agree[64:], 0))]
    rows = [list(r.values()) for r in table(run, run.path("first_output_cases.csv"))]
    report.equal("first_output_cases.csv: 64 right transforms and 64 with a line at 0, RTL and both simulations of the netlist", mine,
                 rows, f"{len(rows)} rows")
    state["cases"] = all(r[5] == r[6] and r[7] == "0" for r in rows)
    state["G2"] &= state["cases"]


# ---- E: netlists and timing ----------------------------------------------------------------

BUILT = L.BUILT


def timing_of(c, typical, slow):
    net, _ = C.clock_net(typical)
    return [C.worst(typical, "max"), C.worst(typical, "min"), *C.violators(typical), net * VDD ** 2 / c.clock,
            c.clock - C.worst(slow, "max")]


def check_circuits(report, run, facts, state):
    report.say("E. the circuits: netlists, areas, timing")
    rows = {r["design"]: r for r in table(run, run.path("implementation.csv"))}
    report.equal("implementation.csv: the 55 circuits, their stages, netlists and clocks",
                 [[c.place, c.name, c.netlist, str(c.clock)] for c in CIRCUITS.values()],
                 [[r["stage"], r["design"], r["netlist"], r["clock_ns"]] for r in rows.values()])
    differ = [name for name in MAPPED if B.without_head(run.text(f"work/map/{CIRCUITS[name].slug}/netlist.v"))
              != B.without_head(run.text(CIRCUITS[name].netlist))]
    report.count(f"{len(MAPPED)} netlists that I map again from the sources, line for line", len(MAPPED), len(differ), ", ".join(
        differ[:3]) or "all of kem16 and dsa4c, detector3 of 7681, trial4 of dsa16, the first output of 256 points")
    reports, mine, theirs = [], [], []
    for c in CIRCUITS.values():
        netlist = D.netlist_of(run, c.netlist, facts["library"])
        reports.append([C.stat_area(run.text(f"{OUT}/{c.slug}_stat.txt")), *timing_of(c, run.text(
            f"{OUT}/{c.slug}_timing.txt"), run.text(f"{OUT}/{c.slug}_timing_slow.txt"))])
        mine.append([sum(netlist.of(n).area for n in netlist.cells), *timing_of(c, *(run.text(f"work/sta/{c.slug}/{k}.txt")
                                                                                    for k in ("typical", "slow")))])
        theirs.append([number(rows.get(c.name, {}).get(k)) for k in BUILT])
    half = [0.5e-4 + 1e-6, *[0.5e-4 + 1e-9] * 2, 0, 0, 0.5e-6 + 1e-9, 0.5e-4 + 1e-9]
    report.close("implementation.csv from the reports of the run (area, slacks, pins above the limits, clock net, the clock of the slow "
                 "corner)", reports, theirs, half)
    report.close("the same from the cells of the netlists with the areas of the library, and from my timing at both corners", mine,
                 theirs, half)
    missed = sum(not (m[1] >= 0 and m[2] >= 0 and m[3] == m[4] == 0) for m in mine)
    report.count("G3: setup and hold met at the typical corner, no pin above the limits", len(mine), missed,
                 f"smallest setup slack {min(m[1] for m in mine):.4f} ns, hold {min(m[2] for m in mine):.4f} ns")
    state["G3"] = not missed
    state["built"], state["clock mW"] = dict(zip(CIRCUITS, mine)), {c: m[5] for c, m in zip(CIRCUITS, mine)}


# ---- F: energies ---------------------------------------------------------------------------

def energy_of(c, power, clock_mw, cycles):
    """(power + clock net from the input pin) x cycles x clock, in nJ."""
    return (power + clock_mw) * cycles * c.clock / 1000


def check_energy(report, run, facts, state):
    report.say("F. energy.csv from the reports and the lines; my simulations")
    rows = table(run, run.path("energy.csv"))
    sims = [s for s in facts["sims"] if s.window]
    report.equal("energy.csv: every window in both simulations, in the order of the circuits",
                 [[s.circuit.place, s.circuit.name, s.simulation, s.label] for s in sims],
                 [[r["stage"], r["design"], r["simulation"], r["window"]] for r in rows])
    by = {(r["design"], r["simulation"], r["window"]): r for r in rows}
    frame, mine, theirs, limits, state["energy"], state["groups"] = [], [], [], [], {}, {}
    for s in sims:
        c, row = s.circuit, by.get((s.circuit.name, s.simulation, s.label), {})
        found, _ = C.lines_of(run.text(run.path(s.lines)), {"W": 1})
        cycles = C.first(found["W"])
        frame.append([[str(v) for v in (s.period, s.count, cycles, state["wrong"][s.stem])],
                      [row.get(k) for k in ("period_cycles", "count", "cycles", "mismatches")]])
        groups = C.power_rows(run.text(s.report))
        power = C.power_of(run.text(s.report))[0]
        whole = energy_of(c, power, state["clock mW"][c.name], cycles)
        mine.append([power, whole, whole / s.count])
        theirs.append([number(row.get(k)) for k in ("power_mW", "energy_nJ", "energy_each_nJ")])
        window = 0.5e-4 + 1e-6 * cycles * c.clock / 1000
        limits.append([0.5e-6 + 1e-9, window, window / s.count + 0.5e-5])
        state["energy"][c.name, s.simulation, s.k] = whole / s.count
        state["groups"][c.name, s.simulation, s.k] = {g: v[3] * 1e3 * cycles * c.clock / 1000 / s.count for g, v in groups.items()}
    report.equal("energy.csv: cadence, number of outputs, cycles as printed, mismatches as I count them", [f[0] for f in frame],
                 [f[1] for f in frame])
    state["G2"] &= all(r["mismatches"] == "0" for r in rows)
    report.close("energy.csv: power of the reports (mW), (power + clock net) x cycles x clock, and for each output (nJ)", mine, theirs,
                 limits)
    values, wrong, messages, pins = 0, [], [], [0, 0]
    power, printed, exact, counted, switched = [], [], [], [], []
    for s, measured in facts["mine"]:
        folder, c = f"work/sim/{s.stem}", s.circuit
        drive, read = drive_of(s, D.netlist_of(run, c.netlist, facts["library"]), s.vectors(run))
        got, model = read(drive.read(run.text(f"{folder}/out.txt"))), cached(run, s)
        enough = s.count <= len(got) if s.window and c.is_check else len(got) == len(model)
        values += got.size
        wrong += [s.stem] * (not enough or not np.array_equal(got, model[:len(got)]))
        messages += [s.stem] * bool(run.text(f"{folder}/messages.txt").strip())
        if not measured:
            continue
        text = run.text(f"{folder}/power.txt")
        found = [int(v) for v in re.findall(r"^(?:vcd|unannotated) +(\d+)", text, re.M)]
        pins = [a + b for a, b in zip(pins, found if len(found) == 2 else [0, 1])]
        whole = C.power_of(text)[0]
        power.append([whole, energy_of(c, whole, state["clock mW"][c.name], drive.window[2]) / s.count])
        row = by.get((c.name, s.simulation, s.label), {})
        printed.append([number(row.get(k)) for k in ("power_mW", "energy_each_nJ")])
        exact.append(s.simulation == CELL)
        own, groups = json.loads(run.text(f"{folder}/switching.json")), C.power_rows(text)
        names = "Sequential", "Combinational", "Clock"
        counted.append([own[g] for g in names])
        switched.append([groups[g][1] * 1e3 for g in names])
    report.count("the outputs of my simulations are those of my model, those of the checks at my cycle", values, len(wrong),
                 f"two windows of each of the {len(CIRCUITS)} circuits, of a first output its window and its cases, RTL and netlist: "
                 f"{len(facts['mine'])} simulations" + (f"; {', '.join(wrong[:3])}" if wrong else ""))
    report.count("every pin of my power reports has its activity from the simulation, and the simulator takes every delay without an "
                 "error", sum(pins), pins[1] + len(messages), ", ".join(messages[:3]))
    for flag, text, share in ((True, "with the delays of the cells, first window of every circuit: my power (mW) and energy of an output "
                               "(nJ) against energy.csv, within 1e-4 and the digits of the table", 1e-4),
                              (False, "the same with every gate at once for the circuits of " + ", ".join(MEASURED) + ", within 0.5 %",
                               5e-3)):
        a, b = ([v for v, e in zip(column, exact) if e == flag] for column in (power, printed))
        report.close(text, a, b, [[share * v[0] + 0.5e-6, share * v[1] + 1.2e-5] for v in a],
                     f"{len(a)} windows, largest relative deviation {D.largest(a, b):.1e}")
    report.close("switching power by my count of the changes of every net and the pins behind it, against my power reports (mW)", counted,
                 switched, 1e-3, f"largest relative deviation {D.largest(counted, switched):.1e}", relative=True)


# ---- G: each.csv, per_polynomial.csv, first_output.csv -------------------------------------

def compare_table(report, text, rows, keys, mine, slack):
    """A table cell by cell, each to the digits that it prints and to `slack` (one number for each column,
    or one for all, by the key), as the run forms its columns from rounded energies; an empty cell where I
    have no value."""
    found = {tuple(r[k] for k in keys): [v for k, v in r.items() if k not in keys] for r in rows}
    values, wrong = 0, [str(k) for k in set(found) ^ set(mine)] + ["rows"] * (len(rows) != len(found))
    for key in found.keys() & mine.keys():
        if len(found[key]) != len(mine[key]):
            wrong.append(f"{key}: columns")
        for k, (printed, want, more) in enumerate(zip(found[key], mine[key], slack(key))):
            values += 1
            good = printed == "" if want is None else (
                abs(number(printed) - want) <= 0.5 * 10 ** -D.decimals(printed) + more + 1e-9)
            wrong += [f"{', '.join(key)}, value {k + 1}: mine {want}, run {printed}"] * (not good)
    report.count(text, values, len(wrong), "; ".join(wrong[:3]))


EARLIER = {E26_2: ("E26.2", ("q7681_16",)), E26_6: ("E26.6", ("q7681_8", "q7681_4"))}


def check_ratios(report, run, state):
    report.say("G. each.csv, per_polynomial.csv and first_output.csv")
    e, each = {}, {}
    for c in CIRCUITS.values():
        for s in BOTH:
            e[c.place, s, c.what] = state["energy"][c.name, s, 0]
            if c.is_check:
                e[c.place, s, c.what, "one"] = state["energy"][c.name, s, 1]
    size = {s.name: (s.standard.name, s.n, s.width) for s in STAGES.values()}
    old = {}
    for folder, (label, names) in EARLIER.items():
        found = {(r["design"], r["simulation"], r["window"]): number(r["energy_each_nJ"]) for r in table(run, f"{folder}/energy.csv")}
        for name in names:
            m = int(name.split("_")[1])
            size[name] = "7681", m, 13
            for s in BOTH:
                old[name, s, "recomputation"] = found[f"recomputation, {m} points", s, L.ONCE]
                for (way, refs), (key, window) in itertools.product(ORDER, (((), CLEAN), (("one",), ONE))):
                    old[(name, s, f"{WAYS[way]}{refs}", *key)] = found[f"{WAYS[way]}{refs}, {m} points", s, window]
    for label, source in (("E26.7", e), ("E26.2", old), ("E26.6", old)):
        names = list(STAGES) if label == "E26.7" else [n for known, group in EARLIER.values() if known == label for n in group]
        for name, s, (way, refs) in itertools.product(names, BOTH, ORDER):
            standard, m, width = size[name]
            check, unit = source[name, s, f"{WAYS[way]}{refs}"], source[name, s, "recomputation"]
            row = source.get((name, s, "first output"))
            each[label, name, standard, str(m), s, way, str(refs)] = [
                check, source[name, s, f"{WAYS[way]}{refs}", "one"], unit, row, check / unit,
                None if row is None else (check + row) / unit, 1000 * check / m / width]
    state["e"], state["old"], state["each"] = e, old, each
    unit = 1.2e-5                       # nJ: the run rounds the power to 1e-6 mW and the energy of 8 outputs to 1e-4 nJ
    compare_table(report, "each.csv: the check without an error and with one wrong coefficient, computing, the first output, their "
                  "ratios, and pJ for each output and bit; E26.2 and E26.6 from their runs", table(run, run.path("each.csv")),
                  ["circuits", "stage", "standard", "points", "simulation", "way", "references"], each,
                  lambda k: [unit] * 4 + [6 * unit / each[k][2]] * 2 + [1000 * unit / float(k[3]) / size[k[1]][2]])
    whole = {}
    for (name, label), s, (way, refs) in itertools.product(PLANS, BOTH, ORDER):
        parts = state["plans"][name, label]
        checks, rows, units = (sum(k * e[place, s, what] for place, k in parts.items())
                               for what in (f"{WAYS[way]}{refs}", "first output", "recomputation"))
        whole[name, label, s, way, str(refs)] = [sum(parts.values()), checks, rows, units, checks / units, (checks + rows) / units]
    state["whole"] = whole
    compare_table(report, "per_polynomial.csv: sub-transforms, all checks, all first outputs, computing all sub-transforms, their "
                  "ratios", table(run, run.path("per_polynomial.csv")), ["standard", "stages", "simulation", "way", "references"], whole,
                  lambda k: [0] + [whole[k][0] * unit] * 3 + [6 * unit * whole[k][0] / whole[k][3]] * 2)
    earlier = {(r["design"], r["simulation"], r["window"]): number(r["energy_nJ"]) / number(r["transforms"]) for r in table(
        run, f"{E26_1}/energy.csv") if r["inputs"] == C.EDGE and number(r["transforms"]) and r["input_delay_ns"] in ("0.35", "1.0")}
    state["first"] = {}
    for s in BOTH:
        one = e[WHOLE, s, "first output"]
        beside = [*(earlier[f"checker{k}", s, "no error, slow"] for k in (3, 4)), earlier["ntt", s, C.BACK_TO_BACK]]
        state["first"][(s,)] = [one, *beside, *(one / v for v in beside)]
    compare_table(report, "first_output.csv: 256 points beside the checkers and the digital transform of E26.1",
                  table(run, run.path("first_output.csv")), ["simulation"], state["first"],
                  lambda k: [unit, *[5e-5] * 3, *[2 * unit / v for v in state["first"][k][1:4]]])


# ---- H: log and gates ----------------------------------------------------------------------

GATES = ["R0", "G1", "G2", "G3", "G4"]


def check_log(report, run, state):
    report.say("H. log and gates")
    text = run.text(log_name(run))
    last = [line for line in text.splitlines() if line.strip()][-1:]
    report.equal("log: ends with done", ["done"], [line.split("] ", 1)[-1] for line in last])
    for kind in ("implementation", "energy"):
        logged = [{k: "" if v is None else str(v) for k, v in ast.literal_eval(entry).items()} for entry in
                  re.findall(rf"^\[[^\]]*\] {kind} (\{{.*\}})$", text, re.M)]
        rows = table(run, run.path(f"{kind}.csv"))
        report.equal(f"{kind}.csv equals its lines in the log",
                     [[e.get(c, "absent") for c in r] for e, r in zip(logged, rows)] if len(logged) == len(rows) else [],
                     [list(r.values()) for r in rows], f"{len(rows)} rows")
    decided = re.findall(r"\] decisions (.+): (\d+) outputs, mismatches (\d+)$", text, re.M)
    want = []
    for c in CHECKS:
        sizes = [m for _, m in sets_of(run, c.stage)]
        want.append([c.name, str(2 * sum(sizes) + 2 * sum(min(m, SOME) for m in sizes)), "0"])
    report.equal("log: the decisions of every check, no mismatch", want, [list(v) for v in decided])
    logged = {name: value == "PASS" for name, value in re.findall(r"^\[[^\]]*\] ((?:G\d|R0)\w*): (PASS|FAIL)", text, re.M)}
    gates = json.loads(run.text(run.path("config.json"))).get("gates", {})
    for short in GATES:
        full = [n for n in sorted(set(gates) | set(logged)) if re.match(rf"{short}(_|$)", n)]
        name = full[0] if len(full) == 1 else short
        report.equal(f"{name}: this check, the log and config.json", [bool(state.get(short))] * 2, [logged.get(name), gates.get(name)])
    report.equal("log and config.json: these gates and no other", sorted(GATES),
                 sorted({n.split("_")[0] for n in set(gates) | set(logged)}))
    return {g: bool(state.get(g)) for g in GATES}


# ---- I: the Record (R4) --------------------------------------------------------------------

NUMBER_OF_THE_RECORD = r"(\d{1,3}(?: \d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"


class Record(D.Record):
    """The Record: its tables cell by cell, and its text sentence by sentence. A sentence is given with
    {} in the place of every number, with my values, and with what decides whether its words hold; where
    I give several wordings, the one that stands in the Record counts. What no item covers is counted."""

    def __init__(self, report, text):
        super().__init__(report, text)
        self.covered = []

    def says(self, label, *wordings):
        for text, mine, holds, detail in wordings:
            pattern = NUMBER_OF_THE_RECORD.join(re.escape(part) for part in text.split("{}"))
            found = re.search(pattern, self.text)
            if not found:
                continue
            printed = found.groups()
            self.covered.append(found.span())
            for a, b in zip(printed, mine):
                self.tie(label, a, b)
            wrong = [f"Record {a}, mine {b:.6g}" for a, b in zip(printed, mine) if not C.agrees(a, b)]
            wrong += ["the numbers of the sentence"] * (len(printed) != len(mine)) + ["the words do not hold"] * (not holds)
            self.report.count(f"Record: {label}", len(mine) + 1, len(wrong), "; ".join([*wrong, *[detail] * bool(detail)]))
            return
        self.report.count(f"Record: {label}", 1, 1, "not found in the Record")

    def rows(self, label, head, mine):
        """A table; its lines are covered."""
        at = self.text.find(f"\n{head}\n")
        self.table(label, head, mine)
        if at >= 0:
            end = re.compile(r"(?:\n\|[^\n]*)+").match(self.text, at).end()
            self.covered.append((at, end))

    def left(self):
        """The text that no item covers, without the marks of lists and of bold type."""
        out = list(self.text)
        for a, b in self.covered:
            out[a:b] = " " * (b - a)
        return re.sub(r"[-*\s]+", " ", "".join(out)).strip()


def span(values):
    values = list(values)
    return [min(values), max(values)]


def code_of(run, path):
    return re.sub(r"//[^\n]*", "", run.text(path))


def check_record(report, run, gates, state):
    report.say("I. Record (R4)")
    whole = run.text(PROTOCOL)
    record = whole.split("## Record", 1)[-1]
    if f"`{run.name}`" not in record:
        report.count("Record: is written for this run", 1, 1)
        return
    own = re.search(r"^- \*\*R3\*\* and \*\*R4\*\* .*$", record, re.M)
    body = record if not own else record[:own.start()] + " " * len(own[0]) + record[own.end():]
    # the cells `0.442 nJ, 0.27` and `16 035; 17.5` hold two numbers each
    body = re.sub(r"(\| \d\.\d{3}) nJ, (?=\d\.\d\d \|)", r"\1   , ", re.sub(r"(\| [\d ]+); (?=[\d.]+ \|)", r"\1, ", body))
    body = re.sub(r"(\d\.\d\d) \| (\d\.\d{3}) nJ, (?=\d\.\d\d \|)", r"\1 | \2   , ", body)
    body = re.sub(r"(\| [\d ]+); (?=[\d.]+ \|)", r"\1, ", body)
    r = Record(report, body)
    record_run(r, run, gates, state)
    record_shares(r, run, state)
    record_polynomials(r, state)
    record_first_output(r, run, state)
    record_circuits(r, run, state)
    record_limits(r, run, state)
    left = r.left()
    report.count("Record: every sentence and every number is checked by an item", len(body), len(left), left[:200])
    if own:
        says = "(`experiments/E26.7/independent/e26_7_check.py`; `independent_check.txt`): PASS on every item." in own[0]
        report.count("Record: the line on R3 and R4 says what this check finds", 1, int(not says or bool(report.failed)),
                     f"{len(report.failed)} items before this one fail")
    report.say(f"    values half-way between two roundings to the digits of the Record: {len(r.ties)}"
               + (": " + "; ".join(r.ties) if r.ties else ""))


def record_run(r, run, gates, state):
    times = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d:\d\d):\d\d JST\]", run.text(log_name(run)), re.M)
    r.says("the run, the first and the last line of its log, its files", (
        f"Run `{run.name}` ({times[0]} to {times[-1]} JST): tables in `{run.folder.as_posix()}/`, "
        f"the inputs of the simulations and the output lines in its `rtl/`, netlists and reports in `{OUT}/`, log `{log_name(run)}`.",
        [], True, ""))
    simulations = {(s.k, s.simulation) for s in all_simulations(run) if s.circuit.is_check and not s.window}
    r.says("the gates and the decisions", (
        "R0 and G1 to G4 PASS; {} decisions in the four simulations of the {} checks with no mismatch. Values with the delays of the "
        "cells where nothing else is said.", [state["decisions"], len(CHECKS)],
        all(gates.values()) and len(simulations) == 4 and not state["mismatches"], ""))


NAMES = {"7681, 16 points": "q7681_16", "ML-KEM, 16 points, first stage": "kem16", "ML-KEM, 8 points": "kem8",
         "ML-KEM, 4 points, first stage": "kem4", "ML-KEM, 4 points, second stage": "kem4c", "ML-DSA, 16 points, first stage": "dsa16",
         "ML-DSA, 16 points, second stage": "dsa16c", "ML-DSA, 4 points, first stage": "dsa4", "ML-DSA, 4 points, later stages": "dsa4c"}


def record_shares(r, run, state):
    e, old = state["e"], state["old"]
    kinds = [f"{WAYS[way]}{refs}" for way, refs in ORDER]

    def shares(source, places, s=CELL):
        return [source[p, s, k] / source[p, s, "recomputation"] for p in places for k in kinds]
    seven, kem, dsa = shares(e, ["q7681_16"]), shares(e, ["kem16"]), shares(e, ["dsa16", "dsa16c"])
    small = shares(old, ["q7681_4"])
    larger = [d > s for p in ("dsa16", "dsa16c") for d, s in zip(shares(e, [p]), seven)]
    larger += [d > s for p in ("dsa4", "dsa4c") for d, s in zip(shares(e, [p]), small)]
    r.says("the check works for both moduli, and its share is larger for ML-DSA, with 16 and with 4 points and every kind of check", (
        "**The check carries over to both moduli, and for ML-DSA it takes a larger share of computing the sub-transform than for 7681, "
        "with the multipliers used here** (`each.csv`; energy of one check of an output without an error, and over that of computing "
        "the sub-transform):", [], state["G1"] and all(larger), f"{larger.count(True)} of {len(larger)}"))
    r.rows("energy of one check and its share", "| stage | computing, nJ | three references, no repair | four, no repair | three, repair "
           "by trial | four, repair by trial | first output against the inputs, nJ |",
           {name: [e[p, CELL, "recomputation"], *((e[p, CELL, k], v) for k, v in zip(kinds, shares(e, [p]))),
                   e[p, CELL, "first output"]] for name, p in NAMES.items()})
    r.says("the shares with 16 points; that for ML-DSA is above that for 7681, against the expectation", (
        "With 16 points the ratio is {} to {} for 7681, {} to {} for ML-KEM and {} to {} for ML-DSA. The expectation for ML-DSA was "
        "wrong.", [*span(seven), *span(kem), *span(dsa)], all(larger[:8]), ""))
    terms = {s.width + 2 for s in STAGES.values()}
    r.says("a Horner step is a product with a constant, one term for each bit of the state", (
        "A Horner step is itself a product with a constant and adds one term for each bit.", [], True,
        f"{', '.join(map(str, sorted(terms)))} terms with W = 12, 13, 23: the W + 1 bits of the state and the new coefficient"))
    grown = {(a, b): e[b, CELL, "detector3"] / e[a, CELL, "detector3"] for a, b in (("kem16", "dsa16"), ("kem16", "dsa16c"),
                                                                                    ("kem4", "dsa4"), ("kem4c", "dsa4c"))}
    unit = e["dsa16", CELL, "recomputation"] / e["kem16", CELL, "recomputation"]
    bits = DSA.width / KEM.width
    check, square = grown["kem16", "dsa16"], bits ** 2
    detail = "check: " + ", ".join(f"{b} over {a} {v:.3f}" for (a, b), v in grown.items()) + f"; computing 16 points {unit:.3f}"
    head = "From ML-KEM to ML-DSA, {} to {} bits, the check with three references and no repair "
    r.says("what grows from 12 to 23 bits: the check less than the square of the bits, computing less than the bits", (
        head + "of the first stage of 16 points grows {} times, less than the square of the bits ({}), and the computing of {} points {} "
        "times, less than the bits.", [KEM.width, DSA.width, check, square, 16, unit], check < square and unit < bits, detail), (
        head + "grows {} times, less than the square of the bits ({}), and the computing of {} points {} times, less than the bits.",
        [KEM.width, DSA.width, check, square, 16, unit], check < square and unit < bits, detail))
    products = {p: len(re.findall(r"\w\]? \* \w", code_of(run, p))) for p in sorted(set(MULTIPLIERS.values()))}
    other, barrett = products[MULTIPLIERS["ML-DSA"]], products[MULTIPLIERS["ML-KEM"]]
    r.says("the products in the two multipliers", (
        "The multiplier for 8380417 reduces with shifts and additions, that for 3329 and 7681 by Barrett's method with two more products; "
        "another multiplier or another Horner step would move these shares.", [], other == 1 and barrett == 3,
        f"{other} and {barrett} products in the code"))
    slower = [e[p, CELL, k] / e[p, ZERO, k] for p in STAGES for k in kinds]
    alone = [e[p, CELL, "recomputation"] / e[p, ZERO, "recomputation"] for p in STAGES]
    groups = state["groups"]
    added = [(groups[c.name, CELL, 0]["Combinational"] - groups[c.name, ZERO, 0]["Combinational"])
             / (groups[c.name, CELL, 0]["Total"] - groups[c.name, ZERO, 0]["Total"]) for c in CHECKS]
    r.says("what the delays of the cells add, and where", (
        "With the delays of the cells the check takes {} to {} times the energy of every gate at once, computing {} to {} times, as "
        "glitches in the trees of adders would give.", [*span(slower), *span(alone)], min(added) > 0.9,
        f"{100 * min(added):.1f} to {100 * max(added):.1f} % of what the checks take more is in the combinational cells"))
    r.says("the shares with every gate at once", (
        "With every gate at once the ratios at {} points are {} to {}, {} to {} and {} to {}.",
        [16, *(v for p in (["q7681_16"], ["kem16"], ["dsa16", "dsa16c"]) for v in span(shares(e, p, ZERO)))], True, ""))


def record_polynomials(r, state):
    e, old, whole = state["e"], state["old"], state["whole"]
    kinds = [f"{WAYS[way]}{refs}" for way, refs in ORDER]
    small, kem, dsa = ([source[p, CELL, k] / source[p, CELL, "recomputation"] for p in places for k in kinds]
                       for source, places in ((old, ["q7681_4"]), (e, ["kem4", "kem4c"]), (e, ["dsa4", "dsa4c"])))
    low, high = span(kem + dsa)
    r.says("the shares with 4 points", (
        "**With 4 points the check costs from half as much as computing to a third more**, as in E26.6 for 7681 ({} to {}): {} to {} for "
        "ML-KEM and {} to {} for ML-DSA.", [*span(small), *span(kem), *span(dsa)], abs(low - 1 / 2) < 0.02 and abs(high - 4 / 3) < 0.02,
        ""))
    r.says("what the shares of a polynomial are sums of", (
        "A polynomial in stages, all checks over computing all sub-transforms (`per_polynomial.csv`; sums of the windows of the stages, "
        "not a simulated polynomial; every output right; without the products by a twiddle factor between the stages, the buffers and "
        "the arrays; the last column is the comparison of all first outputs with the inputs, on top):", [], True, ""))
    rows = {}
    for name, label in PLANS:
        entry = [whole[name, label, CELL, way, str(refs)] for way, refs in ORDER]
        rows[f"{name}, {label}"] = [entry[0][0], *(v[4] for v in entry), entry[0][5] - entry[0][4]]
    r.rows("all checks of a polynomial over computing all its sub-transforms", "| polynomial in stages | checks | three references, no "
           "repair | four, no repair | three, repair by trial | four, repair by trial | first outputs, share |", rows)
    a, b = ([source["q7681_16", CELL, k] for k in kinds] for source in (e, old))
    change = [x / y - 1 for x, y in zip(a, b)]
    r.says("the Horner step with a table against that of E26", (
        "**The Horner step with a table in the place of the fold costs what that of E26 costs**: for 7681 with {} points {} and {} nJ "
        "without a repair against {} and {} in E26.2.", [16, *a[:2], *b[:2]], max(map(abs, change)) < 0.03,
        f"the four checks take {100 * min(change):+.1f} to {100 * max(change):+.1f} %"))
    out = {k: state["fold"][k][0] >= state["fold"][k][1] for k in ("ML-KEM", "ML-DSA")}
    detail = "; ".join(f"{k}: next state up to {a}, limit {b}" for k, (a, b) in state["fold"].items())
    r.says("the fold for the other two moduli", (
        "For 3329 the fold would leave its range, and for 8380417 it stays in it but was not built, so for these two moduli the two are "
        "not compared.", [], out["ML-KEM"] and not out["ML-DSA"], detail), (
        "For the other two moduli the fold cannot be built in this form, so there the two cannot be compared.", [], all(out.values()),
        detail))


def record_first_output(r, run, state):
    e, (one, three, four, ntt, *shares) = state["e"], state["first"][(CELL,)]
    zero = state["first"][(ZERO,)][4:]
    r.says("the first output against the checkers and the digital transform of E26.1", (
        "**One dead input line can be seen for {} % of the energy of the check with three references, {} % of that with four** "
        "(`first_output.csv`; one array of {} rows, 7681): {} nJ for each transform against {} and {} nJ of the checkers of E26.1 and "
        "{} nJ of the digital transform, {} %; with every gate at once {} % and {} %.",
        [100 * shares[0], 100 * shares[1], 256, one, three, four, ntt, 100 * shares[2], 100 * zero[0], 100 * zero[1]], True, ""))
    r.says("the area of the first output of 256 points", (
        "The circuit has {} um2.", [state["built"][f"first output, {WHOLE}"][0]], True, ""))
    rows = {c.place: e[c.place, CELL, "first output"] for c in CIRCUITS.values() if c.kind == "first output" and c.stage}
    additions = [v for p, v in rows.items() if STAGES[p].g0 == 1 and STAGES[p].standard is not DSA]
    pieces = {c.place: len(re.findall(r"^  sky130_fd_sc_hd__(?:df|edf)", run.text(c.netlist), re.M)) for c in CIRCUITS.values()
              if c.kind == "first output"}
    cyclic = ("In a cyclic stage it is one modular addition for each input, {} to {} nJ for 7681 and ML-KEM; in the first stage of a "
              "negacyclic transform one Horner step, {} nJ against {} of the check with three references for ML-KEM")
    values = [*span(additions), rows["kem16"], e["kem16", CELL, "detector3"]]
    r.says("the first output of a stage", (cyclic + " with {} points.", [*values, 16], True, f"flip-flops: {pieces}"),
           (cyclic + ".", values, True, f"with 16 points; with 4 points {rows['kem4']:.3f} against "
            f"{e['kem4', CELL, 'detector3']:.3f}"))
    r.says("the cases of the first output", (
        "All {} transforms of inputs with a dead line were rejected and all {} right ones accepted, in the RTL and in the netlist of "
        "every circuit (`first_output_cases.csv`). Only a line at 0 was tried.", [64, 64], state["cases"]
        and min(state["dead lines"]) >= 1, "every first output of the 64 lacks the term of one line"))
    # two lines whose terms cancel: the first output of the array stays right, as the rest of it does not
    rng, blind = np.random.default_rng(2673), []
    for stage in STAGES.values():
        x = rng.integers(1, stage.q, (200, stage.n))
        term = [pow(stage.g0, a, stage.q) for a in range(stage.n)]
        x[:, 3] = -(x[:, 1] * (term[1] * pow(term[3], -1, stage.q) % stage.q)) % stage.q
        dead = x.copy()
        dead[:, [1, 3]] = 0
        y, wrong = x @ stage.matrix.T % stage.q, dead @ stage.matrix.T % stage.q
        blind.append(np.array_equal(x @ np.array(term) % stage.q, wrong[:, 0]) and (y != wrong).any(axis=1).all())
    r.says("several dead lines whose terms add up to 0", (
        "Several dead lines whose inputs, weighted with g0^a, add up to 0 leave the first output as it is and are not seen (E31).", [],
        all(blind) and "when their inputs add up to 0 mod q" in run.text("experiments/E31/E31_protocol.md"),
        f"two such lines in 200 transforms of every stage: {blind.count(True)} of {len(blind)} stages blind"))
    ports = {re.sub(r"\d", "", p) for p in re.findall(r"^  input (?:\[[\d:]+\] )?(\w+);", run.text(CIRCUITS[f"first output, {WHOLE}"]
                                                                                                  .netlist), re.M)}
    r.says("the reading of the inputs is outside the circuit", (
        "The inputs have to be read once more for it, or summed while they are written to the drivers; neither is in the energy.", [],
        ports == {"clk", "rst_n", "begin_t", "x_valid", "x", "y_valid", "y"}, "ports: " + ", ".join(sorted(ports))))


def record_circuits(r, run, state):
    built = state["built"]
    slack = min(v[1] for v in built.values())
    r.says("the clock of the table and the smallest slack", (
        "**Circuits** (`implementation.csv`; area of the cells in um2 and the clock that the slow corner needs in ns; at the typical "
        "corner all meet {} ns, those of ML-DSA {} ns, with a setup slack of {} ns or more):",
        [SEVEN.clock, DSA.clock, slack], state["G3"], ""))
    whats = {"detector3": 0, "detector4": 0, "trial3": 0, "trial4": 0, "recomputation": 0, "first output": 0}
    r.rows("areas and the clock of the slow corner", "| circuit | " + " | ".join(STAGES) + " |\n|" + "---|" * 10,
           {what: [(built[f"{what}, {p}"][0], built[f"{what}, {p}"][6]) for p in STAGES] for what in whats})
    trials = [c.name for c in CHECKS if c.kind == "trial"]
    longest, queued = (max(max(state[k][c]) for c in trials) for k in ("alone", "queued"))
    r.says("the longest verdict", (
        "The longest verdict of a check with a repair that does not wait for the one before it comes {} cycles after the last output ({} "
        "where the outputs follow without a pause), long before the next sub-transform.", [longest, queued], state["G4"]
        and 2 * queued < min(PERIOD.values()), f"the shortest period is {min(PERIOD.values())} cycles"))


def record_limits(r, run, state):
    r.says("what the ratio compares", (
        "**Limits**: the ratio is to computing the sub-transform again with one butterfly in the same flow, not to a published circuit of "
        "either standard.", [], code_of(run, "rtl/E26.2/ntt_small.v").count("modmul_barrett #") == 1, "one multiplier in the unit"))
    r.says("what is not built", (
        "The products by a twiddle factor between the stages, the inverse transforms and the products of ML-KEM in the transformed "
        "domain are not built, so nothing here is the energy of a whole transform.", [],
        {c.kind for c in CIRCUITS.values()} == {"detector", "trial", "recomputation", "first output"}, ""))
    rows = [(x["name"], x["window"], number(x["over_before"])) for x in table(run, f"{E26_3}/energy.csv") if x["over_before"]]
    laid = [v for _, window, v in rows if window != "idle"]
    kinds = [f"{WAYS[way]}{refs}, 16 points" for way, refs in ORDER]
    clean = [v for name, window, v in rows if name in kinds and window == CLEAN]
    unit = [v for name, _, v in rows if name == "recomputation, 16 points"]
    rise = [100 * (v / max(unit) - 1) for v in clean]
    text = "Netlists before place and route; E26.3 finds {} to {} times the energy after it for the circuits of 7681"
    detail = f"16 points: checks without an error {min(clean):.2f} to {max(clean):.2f}, computing {max(unit):.2f} times: the shares would "
    detail += f"rise by {min(rise):.0f} to {max(rise):.0f} %"
    r.says("what the layout adds (E26.3)", (
        text + ", {} to {} for the checks of {} points without an error and {} for computing them, which would raise the shares by about a "
        "fifth.", [*span(laid), *span(clean), 16, max(unit)], 15 < min(rise) and max(rise) < 25, detail), (
        text + ".", span(laid), True, detail))
    stages = [x["case"] for x in table(run, E10_1) if "stage" in x["case"]]
    # the same outputs twice as far apart: what an output takes more, by groups of cells
    c = CIRCUITS[SPARSE]
    dense, sparse = (C.power_rows(run.text(f"work/sim/{c.slug}_{k}_cell_delays/power.txt")) for k in (0, "sparse"))
    period = PERIOD[c.place] * c.clock / 1000
    more = {g: 1e3 * period * (2 * sparse[g][3] - dense[g][3]) for g in dense}
    net = state["clock mW"][c.name] * period
    leaks = 1e3 * period * dense["Total"][2]
    clock = (more.get("Clock", 0) + net) / (more["Total"] + net)
    r.says("the periods of the stages", (
        "The arrays of E10.1 have no stage with the slices and digits of the two standards; the period of a stage is scaled from that of "
        "7681 and changes the energy only by the idle clock.", [], len(stages) == 2 and all("of E29" in v for v in stages)
        and clock > 0.95, f"{SPARSE} with twice the period: {1000 * (more['Total'] + net):.2f} pJ more for each output, "
        f"{100 * clock:.1f} % in the clock net and its gates, leakage {1000 * leaks:.3f} pJ"))
    r.says("the buffers", ("The buffers of the outputs are not built for the other widths.", [],
                           not any("buffer" in c.kind for c in CIRCUITS.values()), ""))
    needed = sum(pow(STAGES["kem16"].g0, a, KEM.q) != 1 for a in range(16)), sum(pow(STAGES["dsa16"].g0, a, DSA.q) != 1
                                                                                  for a in range(16))
    r.says("the products that a first stage would need", (
        "The unit that computes a first stage leaves out the products by g0^a, {} of them with {} points, which it would need.",
        [needed[0], 16], needed[0] == needed[1], ""))


# ---- the check, planted errors -------------------------------------------------------------

def check(run, facts, quiet=False):
    report = C.Report(quiet)
    report.say(f"E26.7 independent check of {run.name}")
    files = expected_files(run, facts)
    missing = [p for p in files if not run.where(p).is_file()]
    report.count("files of the run, its circuits, scripts, netlists and reports, and the tables it reads", len(files), len(missing),
                 ", ".join(missing[:3]))
    if missing:
        return report
    state = {}
    check_plan(report, run, facts, state)
    check_arithmetic(report, run, state)
    check_vectors(report, run, facts, state)
    check_lines(report, run, facts, state)
    check_circuits(report, run, facts, state)
    check_energy(report, run, facts, state)
    check_ratios(report, run, state)
    gates = check_log(report, run, state)
    check_record(report, run, gates, state)
    return report


def plants(run):
    """What I plant, where, how, and a word of the item that must catch it."""
    cell, more, text = D.plant_cell, D.more, D.plant_text
    trial, rtl = CIRCUITS["trial4, dsa16"], run.path("rtl")

    def word(line, q, digits):
        def plant(old):
            lines = old.split("\n")
            value = int(lines[line], 16)
            lines[line] = f"{(value + 1) % q:0{digits}x}"
            return "\n".join(lines), f"line {line + 1}: {value} made {(value + 1) % q}"
        return plant
    return [
        ("a starting value of a first stage", STAGES["kem16"].source, text(r"I2_CONST  1005", lambda m: "I2_CONST  1006"), "R0"),
        ("a value of a table", f"{RTL_FOLDER}/tab_inv_dsa4.hex", word(2, DSA.q, 6), "R0"),
        ("a state of the Horner step", "work/arithmetic/horner_dsa16c/out.txt",
         text(r"^(R \S+ )(\S+)", lambda m: f"{m[1]}{int(m[2], 16) + 1:x}"), "Horner step and reduce_partial"),
        ("a product mod 8380417", "work/arithmetic/multiplier_ML-DSA/out.txt", text(
            r"^R 0000(\d)\d$", lambda m: "R 7fdfff"), "multipliers in simulation"),
        ("an energy of energy.csv", run.path("energy.csv"), cell("energy_each_nJ", more(1e-4, 5), design=trial.name), "energy.csv"),
        ("a slack of implementation.csv", run.path("implementation.csv"), cell("setup_slack_ns", more(1e-3, 4),
                                                                               design="recomputation, kem8"), "implementation.csv"),
        ("a longest verdict of decisions.csv", run.path("decisions.csv"), cell("cycles_to_verdict_max", more(1, 0), design=trial.name,
                                                                               errors=NO_PLACE), "decisions.csv"),
        ("a ratio of each.csv", run.path("each.csv"), cell("check_over_computing", more(3e-4, 4), stage="kem4c", simulation=CELL,
                                                           references="4"), "each.csv"),
        ("a ratio of per_polynomial.csv", run.path("per_polynomial.csv"),
         cell("checks_over_computing", more(3e-4, 4), stages="16 x 16", simulation=CELL), "per_polynomial.csv"),
        ("a share of first_output.csv", run.path("first_output.csv"), cell("over_checker4", more(3e-4, 4), simulation=CELL),
         "first_output.csv"),
        ("a place that a check printed", f"{rtl}/dsa16/trial4_dsa16_decisions_cell_delays.txt",
         text(r"^(C \d+ 1) (\d+) ", lambda m: f"{m[1]} {(int(m[2]) + 1) % 16} "), "dsa16, trial"),
        ("a verdict one cycle later", f"{rtl}/kem8/trial3_kem8_alone_rtl.txt",
         text(r"^(C \d+ 2 0 0) (\d+)$", lambda m: f"{m[1]} {int(m[2]) + 1}"), "kem8, trial"),
        ("a dead line that was accepted", f"{rtl}/kem16/first_output_kem16_cases_zero_delay.txt",
         text(r"^G 70 0", lambda m: "G 70 1"), "kem16, first output"),
        ("a coefficient of the decisions", f"{rtl}/dsa4/decisions_3_all_y.hex", word(700, DSA.q, 6), "dsa4"),
        ("a gate of a netlist", CIRCUITS["detector3, kem16"].netlist,
         text(r"sky130_fd_sc_hd__xor2_1 ", lambda m: "sky130_fd_sc_hd__or2_1 "), "netlists that I map again"),
        ("a power report", f"{OUT}/detector3_dsa4_power_0_cell_delays.txt",
         text(r"^(Total +\S+ +\S+ +\S+ +)(\S+)", lambda m: f"{m[1]}{float(m[2]) * 1.0005:.6e}"), "energy.csv"),
        ("an energy of E26.6", f"{E26_6}/energy.csv", cell("energy_each_nJ", more(1e-3, 5), design="detector3, 4 points",
                                                           simulation=CELL, window=CLEAN), "each.csv"),
        ("a factor of the Record", PROTOCOL, text(r"grows 3\.0 times", lambda m: "grows 3.1 times"), "Record: what grows"),
        ("a cell of a table of the Record", PROTOCOL, text(r"0\.561 nJ, 0\.31", lambda m: "0.561 nJ, 0.32"), "Record: table, energy"),
        ("a word of the Record", PROTOCOL, text(r"less than the square of the bits", lambda m: "as the square of the bits"), "Record"),
        ("a sentence that nothing supports", PROTOCOL, text(r"Only a line at 0 was tried\.", lambda m: m[0] + " No other kind of line "
                                                            "can fail."), "Record: every sentence")]


def selftest(report, run, facts, before):
    report.say("P. planted errors, one at a time, in copies in the work folder")
    for k, (what, path, change, item) in enumerate(plants(run)):
        copy, note = run.planted(path, change, k)
        copy.devices = run.devices
        # the hashes find a change of these files by themselves: they do not count here
        failed = [t for t in check(copy, facts, quiet=True).failed if t not in before and t != HASHES]
        report.count(f"planted {what} ({note}): caught", 1, int(not any(item in t for t in failed)),
                     f"by {len(failed)} items: " + "; ".join(t[:60] for t in failed[:3]))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--run", required=True, help="results/E26.7/<run>")
    parser.add_argument("--work", required=True, help="folder for what I build, empty or of an earlier check")
    parser.add_argument("--reuse", action="store_true", help="keep what the work folder holds where its inputs are the same")
    parser.add_argument("--selftest", action="store_true", help="plant errors in copies")
    options = parser.parse_args()
    work = Path(options.work).resolve()
    folder = Path(options.run).resolve()
    if work.is_dir() and any(work.iterdir()) and not options.reuse:
        parser.error("the work folder is not empty; --reuse keeps what it holds")
    os.chdir(ROOT)
    run = C.Run(folder.relative_to(ROOT), work)
    facts = prepare(run, work, options.reuse)
    report = check(run, facts)
    if options.selftest:
        selftest(report, run, facts, set(report.failed))
    report.total()
    (ROOT / run.path("independent_check.txt")).write_text("\n".join(report.lines) + "\n")
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
