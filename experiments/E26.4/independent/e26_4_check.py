#!/usr/bin/env python3
"""Independent check of E26.4 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E26.4, with those of E26, E26.2 and E27.2 for the circuits and their
rules. No code of the experiment is imported, and nothing from src/pcm_ntt: the reader of the netlists, the
simulator, the outputs, the rules and the intervals are mine. Run it from the top of the repository:

    python3 -B experiments/E26.4/independent/e26_4_check.py --run results/E26.4/<run>

Besides numpy it needs Icarus Verilog (iverilog, vvp) and the cell models of the library in synth/cells/
(synth/README.md); the netlists are those that the protocol names, in synth/E26/out, synth/E26.2/out and
synth/E27.2/out. It writes <run>/independent_check.txt: one line per item, PASS or FAIL with the numbers, and
the total. `--selftest DIR` plants errors in copies under DIR and shows that the items catch them; it writes
nothing into the run. `--cache DIR` keeps my simulations for a second start; `--draft` prints and writes nothing.

Two simulators, both others than that of the run:
 - Icarus Verilog with the netlists and the cell models of the library as they are, one gate after the other,
   a real clock and one circuit at a time. An upset is a force: on the output of a flip-flop until its next
   clock edge, on the latch of a clock gate for one edge, on the output of a gate for one cycle.
 - my own: event-driven, a gate is computed only when an input has changed, with thousands of copies of the
   circuit side by side. Its gates come from the Verilog models of the cells, taken apart into gates of two
   inputs, not from the functions of the library file. A copy starts with its upset, from the state without it,
   and leaves the simulation as soon as the rest is known (see `simulate`).
What Icarus repeats are upsets of my samples and of the run, and all verdicts have to be the same, cycle by cycle.

What I check:
 A. the run: its plan, the hashes of the code, the lines of both logs and their tables against the csv files;
 B. the circuits: flip-flops, clock gates and gate outputs counted from the netlists; every cell in both
    simulators over all its inputs;
 C. R0: the verdicts of undisturbed copies against the errors in the outputs, for the outputs of the run, drawn
    again from their seeds, and for outputs of mine; the cycles of every row from those of the run;
 D. single upsets repeated one by one in Icarus Verilog, among them the harmful cases of the second part;
 E. the upsets of the first part again, each with its own output, in my simulator; every count has to be the same.
    All stored bits and clock gates of three circuits; of the check with four references and 256 points all with a
    right output, and with wrong ones those of the registers with most of the harm; all gate outputs of one row;
 F. every column of upsets.csv, all 32 rows, and every register against samples of my own, places, cycles and
    outputs drawn by me: both exact intervals, at a level that holds for all comparisons together, have to meet;
 G. the upsets of the second part again, chosen in the same way; the rows, the registers and the stored bits, and what
    a parity bit on the registers with most of the harm would do;
 H. every column of the tables that follows from others: numbers of upsets, sums, shares, exact intervals;
 I. the gates R0 and G1;
 J. the causes of the harm in the upsets of E and G: which bits, in which cycles, with which verdicts;
 K. the Record (R4): its tables cell by cell, its sentences from my values, and no number may be left over.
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
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
EXP = "E26.4"
PROTOCOL = "experiments/E26.4/E26_4_protocol.md"
CELLS = ("synth/cells/primitives.v", "synth/cells/sky130_fd_sc_hd.v")
CELL = "sky130_fd_sc_hd__"
Q, W, OMEGA = 7681, 13, 5685
# netlist, points, references
CIRCUITS = {
    "checker3, 256 points": ("synth/E26/out/checker3_gated.v", 256, 3),
    "checker4 without half-turn pairs, 256 points": ("synth/E27.2/out/checker4_without_half_turn_pairs_256_points.v", 256, 4),
    "checker3, 16 points": ("synth/E26.2/out/checker3_16_points.v", 16, 3),
    "checker4 without half-turn pairs, 16 points": ("synth/E27.2/out/checker4_without_half_turn_pairs_16_points.v", 16, 4)}
THREE, FOUR, THREE_16, FOUR_16 = CIRCUITS
OUTPUTS = {"no error": 0, "one wrong coefficient": 1, "two wrong coefficients, values in A": 2,
           "eight wrong coefficients, values in A": 8}
STORED, LATCH, GATE = 0, 1, 2
# the registers that I repeat where I leave out others: the counter of the coefficients and its end, the state, the
# verdict, the syndrome that becomes the value, and what the repair of two errors needs
MOST = ("u_stream.count", "u_stream.full", "u_decide.st", "u_decide.idle", "u_decide.valid", "u_decide.t0", "u_decide.root_i",
        "u_decide.root_j", "u_decide.two", "u_decide.ret", "u_decide.bit_i")
# The registers that the Record names for a parity bit (`idle` is the state too). How I simulate it: a single flip always
# changes the parity of its register, so I take every upset of these registers as noticed in its own cycle, before a
# verdict of that cycle is taken. The transform that is hit then counts as rejected, unless its verdict came in an earlier
# cycle. The checker is reset for one cycle, the next one, and simulated on: what comes after is counted, not assumed. The
# parity bits and their logic are not in the netlists, and upsets of theirs are not simulated.
PARITY = tuple(r for r in MOST if r != "u_decide.ret")
UPSETS = ("stored bits", "gate outputs")               # rows of the table; the first holds the clock gates as well
AFTER_VERDICT, WAIT = 40, 400                          # cycles from the longest verdict to the next begin; to the end
RUN_OUTPUTS, RUN_BATCH, RUN_BATCHES = 32, 131072, 4        # outputs of a kind, upsets of a batch, batches of gate outputs
CLEAN, CORRECTED, REJECTED = 0, 1, 2
SAME, SHIFTED, ALARM, NOT_REPAIRED, FALSE_REPAIR, CHANGED, WRONG_REPAIR, PASSED, NONE = range(9)
OUTCOMES = ["same verdict", "same verdict, later or earlier", "right output rejected", "wrong output rejected instead of repaired",
            "rejected output repaired wrongly", "right output changed by a repair", "wrong repair", "wrong output passed as clean",
            "no verdict"]
HARMFUL = (FALSE_REPAIR, CHANGED, WRONG_REPAIR, PASSED)
RUN_SEED, SEED, UNDISTURBED = 2640, 26471, 64
# the second part: its seed, the wrong coefficients of the output before with three and with four references, and the
# cycles after the last coefficient of the last output
NEXT_SEED, HISTORIES, NEXT_WAIT = 2641, ((0, 0), (1, 2), (8, 8)), 439
BEFORE = ("right", "repaired", "rejected")
# my samples: outputs of each kind, with the 32 of the run; upsets of each kind, clock gates among them; upsets that
# Icarus repeats, for every kind of output and of upset. The upsets of the run that I repeat, first and second part:
# all stored bits and clock gates (every), or with wrong outputs only those of the registers above (most)
FULL = {"outputs": 512, "upsets": 8128, "latches": 256, "repeated": {THREE: 8, FOUR: 5, THREE_16: 16, FOUR_16: 16},
        "first": {THREE: "every", FOUR: "most", THREE_16: "every", FOUR_16: "every"},
        "second": {THREE: "every", FOUR: "most", THREE_16: "every", FOUR_16: "every"}, "gates": [(THREE_16, "no error")]}
BATCH = 65536                                          # upsets of the run side by side
STEP = 16                                              # cycles after which a copy may leave my simulation
LEVEL = 1e-3                                           # chance that a right table fails anywhere in E or F
NUM = r"-?\d+(?:\.\d+)?(?:e[+-]?\d+)?"
MASKED = r"\b(?:E\d+(?:\.\d+)?|G\d|R\d|checker\d)\b"      # names with a digit are no numbers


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


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------- intervals
_log_factorial = np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, 1_000_001)))])


def binomial_sum(j, n, p):
    L = _log_factorial
    logs = L[n] - L[j] - L[n - j] + j * math.log(p) + (n - j) * math.log1p(-p)
    top = logs.max()
    return min(1.0, math.exp(top) * float(np.exp(logs - top).sum()))


def exact_interval(k, n, tail=0.025):
    """Clopper-Pearson with `tail` on each side; for a count of 0 the upper limit alone, with both tails."""
    k, n = int(k), int(n)
    if k == 0:
        return 0.0, 1 - (2 * tail) ** (1 / n)
    if k == n:
        return tail ** (1 / n), 1.0
    reach = int(15 * math.sqrt(k + 1)) + 50
    under, over = np.arange(max(0, k - reach), k + 1), np.arange(k, min(n, k + reach) + 1)

    def root(rises, a, b):
        for _ in range(60):
            c = (a + b) / 2
            a, b = (a, c) if rises(c) else (c, b)
        return (a + b) / 2
    lo = root(lambda p: binomial_sum(over, n, p) > tail, k / n * 1e-9, k / n)
    hi = root(lambda p: binomial_sum(under, n, p) < tail, k / n, min(1 - 1e-12, (k + 20 * math.sqrt(k) + 60) / n))
    return lo, hi


def meet(k1, n1, k2, n2, tail):
    a, b = exact_interval(k1, n1, tail), exact_interval(k2, n2, tail)
    return a[0] <= b[1] and b[0] <= a[1]


# ---------------------------------------------------------------- the netlists and the models of their cells
def plain(name):
    return name.replace("\\", "").replace(" ", "")


class Netlist:
    """The cells of a mapped netlist, each with the net at every pin; nets with two names have one root."""

    def __init__(self, path):
        text = (ROOT / path).read_text()
        self.path, self.top = path, re.search(r"^module (\w+)\(", text, re.M).group(1)
        self.width = {plain(name): (int(a), int(b)) if a else None for a, b, name in re.findall(
            r"^\s*(?:wire|input|output)\s+(?:\[(\d+):(\d+)\]\s+)?(\S+)\s*;", text, re.M)}
        self.cells = [(kind, name, {p: plain(n) for p, n in re.findall(r"\.(\w+)\(([^()]*)\)", pins)}) for kind, name, pins in
                      re.findall(r"^\s*" + CELL + r"(\w+)\s+(\S+)\s*\((.*?)^\s*\);", text, re.S | re.M)]
        self.other = {}
        for left, right in re.findall(r"^\s*assign (.*?) = (.*?);", text, re.S | re.M):
            left, right = self.bits(left), self.bits(right)
            assert len(left) == len(right), "an assignment of unequal width"
            self.other.update(zip(left, right))

    def bits(self, e):
        """The single nets of an expression, the first bit first."""
        e = e.strip()
        if e.startswith("{"):
            return [b for part in e[1:-1].split(",") for b in self.bits(part)]
        constant = re.fullmatch(r"(\d+)'([hb])([0-9a-fx]+)", e)
        if constant:
            n, base, digits = constant.groups()
            if base == "h":
                digits = "".join("xxxx" if d == "x" else format(int(d, 16), "04b") for d in digits)
            return ["constant " + c for c in digits.rjust(int(n), "0")[-int(n):]]
        e = plain(e)
        part = re.fullmatch(r"(.*)\[(\d+):(\d+)\]", e)
        if e in self.width:
            if self.width[e] is None:
                return [e]
            name, (a, b) = e, self.width[e]
        elif part:
            name, a, b = part.group(1), int(part.group(2)), int(part.group(3))
        else:
            return [e]
        return [f"{name}[{i}]" for i in range(a, b - 1, -1)]

    def root(self, net):
        while net in self.other:
            net = self.other[net]
        return net


def cell_models(kinds):
    """The functional models of these cells: outputs, and gates in order as (gate, output, inputs)."""
    text = subprocess.run(["iverilog", "-g2012", "-E", "-DFUNCTIONAL", "-o", "/dev/stdout", CELLS[1]], cwd=ROOT, check=True,
                          capture_output=True, text=True).stdout
    models = {}
    for kind, body in re.findall(r"^module " + CELL + r"(\w+) \((.*?)^endmodule", text, re.S | re.M):
        if kind in kinds:
            gates = [(g.replace(CELL, ""), [s.strip() for s in a.split(",")]) for g, a in
                     re.findall(r"^\s*(\S+)\s+\w+\s*\(([^()]*)\)\s*;", body, re.M)]
            models[kind] = (re.findall(r"output (?:wire )?\s*(\w+)", body), re.findall(r"input (?:wire )?\s*(\w+)", body),
                            [(g, out, ins) for g, (out, *ins) in gates])
    assert set(models) == set(kinds)
    return models


AND, XOR = 0, 1


class Gates:
    """Gates of two inputs, each input and the output inverted or not: [kind, a, not a, b, not b, not out]. An
    input is the number of another gate or the name of a net; "0" is the constant."""

    def __init__(self, root=str):
        self.gates, self.root = [], root

    def new(self, kind, a, b):
        self.gates.append([kind, a[0], a[1], b[0], b[1], 0])
        return len(self.gates) - 1, 0

    def tree(self, kind, v):
        while len(v) > 1:
            v = [self.new(kind, v[i], v[i + 1]) if i + 1 < len(v) else v[i] for i in range(0, len(v), 2)]
        return v[0]

    def any_of(self, v):
        n, inverted = self.tree(AND, [(s, 1 - i) for s, i in v])
        return n, 1 - inverted

    def add(self, model, pins):
        """The gates of one cell; returns the gate that is its output, which no other gate of the cell reads."""
        (out,), inputs, parts = model
        first, wire = len(self.gates), {p: (self.root(pins[p]), 0) for p in inputs}

        def inverse(s):
            return s[0], 1 - s[1]
        for part, name, ins in parts:
            v = [wire[i] for i in ins]
            if part in ("and", "nand"):
                r = self.tree(AND, v)
            elif part in ("or", "nor"):
                r = self.any_of(v)
            elif part in ("xor", "xnor"):
                r = self.tree(XOR, v)
            elif part in ("buf", "not"):
                r = v[0]
            elif part in ("udp_mux_2to1", "udp_mux_2to1_N"):
                r = self.any_of([self.tree(AND, [v[0], inverse(v[2])]), self.tree(AND, [v[1], v[2]])])
            elif part == "udp_mux_4to2":
                r = self.any_of([self.tree(AND, [v[k], v[4] if k & 1 else inverse(v[4]), v[5] if k & 2 else inverse(v[5])])
                                 for k in range(4)])
            else:
                raise ValueError(f"no gate {part}")
            wire[name] = inverse(r) if part in ("nand", "nor", "xnor", "not", "udp_mux_2to1_N") else r
        n, inverted = wire[out]
        if isinstance(n, str) or any(n in (g[1], g[3]) for g in self.gates[first:]):
            n, inverted = self.new(XOR, (n, inverted), ("0", 0))[0], 0
        self.gates[n][5] ^= inverted
        return n


# ---------------------------------------------------------------- my simulator
ALL = np.uint64(0xFFFFFFFFFFFFFFFF)


def pack(bits):
    """The last axis, one entry for each copy, as words of 64 bits."""
    packed = np.packbits(bits.astype(np.uint8), axis=-1, bitorder="little")
    return np.frombuffer(packed.tobytes(), np.uint64).reshape(bits.shape[:-1] + (-1,)).copy()


def unpack(rows):
    return np.unpackbits(rows.view(np.uint8), axis=-1, bitorder="little")


class Circuit:
    """A checker as rows of bits: the constant 0, the inputs, the flip-flops, then its gates level by level."""

    def __init__(self, name):
        self.name = name
        self.path, self.n, self.refs = CIRCUITS[name]
        w = pow(OMEGA, 256 // self.n, Q)
        self.weights = np.array([[pow(w, -r * k % self.n, Q) for k in range(self.n)] for r in range(self.refs)])
        net = self.net = Netlist(self.path)
        self.models = cell_models({c[0] for c in net.cells})
        self.ffs = [c for c in net.cells if c[0].startswith("dfxtp")]
        self.latches = [c for c in net.cells if c[0].startswith("dlclkp")]
        self.gates = [c for c in net.cells if not c[0].startswith(("dfxtp", "dlclkp"))]
        self.register = [re.sub(r"\[\d+\]$", "", net.root(p["Q"])) for _, _, p in self.ffs]
        small = Gates(net.root)
        outputs = [small.add(self.models[kind], pins) for kind, _, pins in self.gates]
        driver = {net.root(pins[self.models[kind][0][0]]): g for (kind, _, pins), g in zip(self.gates, outputs)}
        self.inputs = (["rst_n", "begin_t", "y_valid"] + [f"x{r}[{b}]" for r in range(self.refs) for b in range(W)]
                       + [f"y[{b}]" for b in range(W)])
        row = {"0": 0}
        for name in self.inputs + [p["Q"] for _, _, p in self.ffs]:
            row[net.root(name)] = len(row)
        first, n = len(row), len(small.gates)
        source = [[driver.get(s, None) if isinstance(s, str) and s not in row else s for s in (g[1], g[3])] for g in small.gates]
        level, users, missing = np.zeros(n, dtype=int), [[] for _ in range(n)], [0] * n
        for g, pair in enumerate(source):
            for s in pair:
                if not isinstance(s, str):
                    users[s].append(g)
                    missing[g] += 1
        ready, seen = [g for g in range(n) if not missing[g]], 0
        while ready:
            g = ready.pop()
            seen += 1
            for u in users[g]:
                level[u] = max(level[u], level[g] + 1)
                missing[u] -= 1
                if not missing[u]:
                    ready.append(u)
        assert seen == n, "a loop of gates"
        kind = np.array([g[0] for g in small.gates])
        order = np.lexsort((kind, level))
        place = self.place = np.empty(n, dtype=int)
        place[order] = np.arange(n) + first

        def row_of(s):
            return row[s] if isinstance(s, str) else place[s]

        def net_row(name):
            name = net.root(name)
            return row[name] if name in row else place[driver[name]]
        self.rows, self.levels = first + n, []
        for depth in range(level.max() + 1):
            at = order[level[order] == depth]
            a, b = (np.array([row_of(source[g][k]) for g in at]) for k in range(2))
            inverted = [np.where([small.gates[g][k] for g in at], ALL, np.uint64(0))[:, None] for k in (2, 4, 5)]
            self.levels.append((place[at[0]], place[at[-1]] + 1, int((kind[at] == AND).sum()), a, b, *inverted))
        self.gate_row, self.gate_level = place[outputs], level[outputs]
        self.q_row = np.array([net_row(p["Q"]) for _, _, p in self.ffs])
        self.d_row = np.array([net_row(p["D"]) for _, _, p in self.ffs])
        self.enable_row = [net_row(p["GATE"]) for _, _, p in self.latches]
        clocks = [net.root(p["GCLK"]) for _, _, p in self.latches]
        behind = np.array([clocks.index(net.root(p["CLK"])) for _, _, p in self.ffs])
        self.behind = [np.flatnonzero(behind == k) for k in range(len(clocks))]
        self.meet(source, {place[g]: g for g in range(n)}, row)
        two = self.refs == 4
        self.flag_rows = [net_row(f) for f in ["valid", "clean", "corrected", "reject"] + ["two"] * two]
        self.word_rows = [[net_row(f"{w}[{b}]") for b in range(net.width[w][0] + 1)]
                          for w in ["location", "repair_value"] + ["location2", "repair_value2"] * two]
        self.input_row = {i: row[net.root(i)] for i in self.inputs}

    def meet(self, source, gate_at, row):
        """What my simulator takes for granted: the clock of the decision unit depends on its own registers and on
        `full`, and the unit that reads the coefficients depends on the decision unit through `idle` alone."""
        def registers_before(rows):
            seen, stack = set(), list(rows)
            while stack:
                r = stack.pop()
                if r not in seen:
                    seen.add(r)
                    if r in gate_at:
                        stack += [row[s] if isinstance(s, str) else self.place[s] for s in source[gate_at[r]]]
            return {name for q, name in zip(self.q_row, self.register) if q in seen}
        self.read = next(k for k, ffs in enumerate(self.behind) if "u_stream.full" in {self.register[f] for f in ffs})
        self.decide = 1 - self.read
        reading, deciding = ({self.register[f] for f in self.behind[k]} for k in (self.read, self.decide))
        into = registers_before([self.enable_row[self.read], *self.d_row[self.behind[self.read]]])
        self.idle = self.register.index("u_decide.idle")
        self.units = (registers_before([self.enable_row[self.decide]]) & reading, into & deciding)
        assert self.units[0] <= {"u_stream.full"} and self.units[1] <= {"u_decide.idle"} and self.idle in self.behind[self.decide]

    @property
    def elements(self):
        return len(self.ffs) + len(self.latches)


class Reference:
    """Transforms one after the other without an upset: the verdicts, and the flip-flops at the start of every cycle.

    begins: the cycles in which they begin. A copy is given by one number, `pick`, which says what outputs it reads;
    here each transform reads the same output, x[pick] and y[pick]."""

    def __init__(self, c, x, y, begins, end, picks=None):
        self.c, self.x, self.y, self.begins, self.end = c, x, y, begins, end
        picks = np.arange(len(y)) if picks is None else picks
        self.states = np.zeros((end + 1, len(c.ffs), len(picks) // 64), np.uint64)
        events = simulate(c, self, picks, record=True)
        self.count = np.bincount(events[:, 1], minlength=len(picks))
        self.verdicts = np.full((len(picks), max(1, self.count.max(initial=0)), events.shape[1]), -1)
        nth = np.arange(len(events)) - np.searchsorted(events[:, 1], events[:, 1])
        self.verdicts[events[:, 1], nth] = events

    def output(self, pick, transform):
        return pick

    def state(self, t, pick):
        """The flip-flops of these copies at the start of cycle t, one byte each."""
        return unpack(self.states[t])[:, pick]

    def verdicts_of(self, pick):
        return self.verdicts[pick]


def simulate(c, ref, pick, upsets=((), (), (), ()), record=False, answer=False, planted=None):
    """All verdicts of every copy, sorted by copy and cycle: rows of cycle, copy, the flags after valid, and the
    words of the repair.

    ref: what the copies read and when; the coefficients enter from the last to the first in the cycles after a
    begin; x and y keep their last values. upsets: kinds, places, cycles, copies, at most one for a copy; copies
    without one are simulated from the first cycle to the last. The others start shortly before their upset, from
    the state without it, and leave the simulation where the rest is known: if all flip-flops are those of the
    undisturbed copy again; until the decision on the next transform starts, if only the decision unit differs and
    has no clock; for good, if nothing is clocked after the last coefficient. record: fills the states of ref, from
    the reset on. answer: every upset is noticed in its cycle, and the checker is reset in the next one. planted: for
    the self-test, a latch that keeps its wrong value for a cycle more."""
    q_row, width, begins, n, late = c.q_row, 1 + len(c.flag_rows) + len(c.word_rows), ref.begins, c.n, int(answer or planted == "latch")
    reading, deciding = c.behind[c.read], c.behind[c.decide]
    kinds, places, cycles, copies = (np.asarray(u, dtype=int) for u in upsets)
    start, keep, due = np.full(len(pick), -3 if record else 0), np.ones(len(pick), dtype=bool), defaultdict(list)
    start[copies], keep[copies] = cycles, False
    resets = defaultdict(list)
    for u in range(len(cycles)):
        due[int(cycles[u])].append(u)
        if planted == "latch" and kinds[u] == LATCH:
            due[int(cycles[u]) + 1].append(u)
        if answer:
            resets[int(cycles[u]) + 1].append(int(copies[u]))
    order, wakes = np.argsort(start, kind="stable"), [b + n + 1 for b in begins if b + n + 1 < ref.end]
    stops = {start.min()} if record else {*range(start.min(), ref.end, STEP), *wakes, *(w + 4 for w in wakes if w + 4 < ref.end)}
    stops = sorted(t for t in stops if t >= start.min())
    bits, waiting, events = np.arange(W)[:, None], defaultdict(list), [np.zeros((0, width), dtype=int)]
    x_rows = np.array([[c.input_row[f"x{r}[{b}]"] for b in range(W)] for r in range(c.refs)])
    y_rows = np.array([c.input_row[f"y[{b}]"] for b in range(W)])
    copy, state, column = np.zeros(0, dtype=int), np.zeros((len(q_row), 0), np.uint8), np.zeros(len(pick), dtype=int)

    def undisturbed(some, first, end):
        """The verdicts of these copies without an upset in the cycles from first to end - 1."""
        rows = ref.verdicts_of(pick[some]).copy()
        rows[:, :, 1] = some[:, None]
        rows = rows.reshape(-1, width)
        events.append(rows[(rows[:, 0] >= first) & (rows[:, 0] < end)])

    def put(rows, value):
        changed[rows] |= (V[rows] != value).any(axis=-1)
        V[rows] = value

    def words(values):
        """Numbers of the copies as rows of bits; empty places hold 0."""
        return pack(np.pad(values, (0, fill)) >> bits & 1)
    for t0, t1 in zip(stops, stops[1:] + [ref.end]):
        fresh = order[np.searchsorted(start[order], t0):np.searchsorted(start[order], t1)]
        if len(fresh) and not record:
            undisturbed(fresh, 0, t0)
        parts = [(copy, state), (fresh, np.zeros((len(q_row), len(fresh)), np.uint8) if record else ref.state(t0, pick[fresh]))]
        for some, bits_of_unit in waiting.pop(t0, ()):
            parts.append((some, ref.state(t0, pick[some])))
            parts[-1][1][deciding] = bits_of_unit
        copy, state = (np.concatenate(v, axis=-1) for v in zip(*parts))
        if not len(copy):
            continue
        fill = -len(copy) % 64
        size = (len(copy) + fill) // 64
        column[copy] = np.arange(len(copy))
        V, changed = np.zeros((c.rows, size), np.uint64), np.ones(c.rows, dtype=bool)
        V[q_row] = pack(np.pad(state, ((0, 0), (0, fill))))
        none, every = np.zeros(size, np.uint64), np.full(size, ALL)
        pulses = []
        for t in range(t0, t1):
            j = max(0, np.searchsorted(begins, t, side="right") - 1)       # the last transform that has begun
            s = t - begins[j]
            running = every.copy() if t >= 0 else none
            for k in column[resets[t]] if t in resets else ():
                running[k >> 6] ^= np.uint64(1 << int(k & 63))
            put(c.input_row["rst_n"], running)
            put(c.input_row["begin_t"], every if s == 0 else none)
            put(c.input_row["y_valid"], every if 1 <= s <= n else none)
            if s == 0 or t == t0:
                for r in range(c.refs):
                    put(x_rows[r], words(ref.x[ref.output(pick[copy], j), r]))
            if 1 <= s <= n or t == t0 and (s > 0 or j > 0):
                put(y_rows, words(ref.y[ref.output(pick[copy], j if s else j - 1), n - min(s, n) if s else 0]))
            for row, word, bit in pulses:                          # the pulses of the last cycle end
                V[row, word] ^= bit
                changed[row] = True
            pulses, at_level, wrong_enable = [], defaultdict(list), [none.copy() for _ in c.latches]
            for u in due.get(t, ()):
                kind, place, k = kinds[u], places[u], column[copies[u]]
                word, bit = k >> 6, np.uint64(1 << int(k & 63))
                if kind == STORED:
                    V[q_row[place], word] ^= bit
                    changed[q_row[place]] = True
                elif kind == LATCH:
                    wrong_enable[place][word] ^= bit
                else:
                    pulses.append((c.gate_row[place], word, bit))
                    at_level[int(c.gate_level[place])].append(pulses[-1])
            if record and t >= 0:
                ref.states[t] = V[q_row]
            for depth, (i, _, ands, a, b, not_a, not_b, not_out) in enumerate(c.levels if changed.any() or at_level else ()):
                active = np.flatnonzero(changed[a] | changed[b])
                if len(active):
                    k = np.searchsorted(active, ands)
                    A, B = V[a[active]], V[b[active]]
                    A ^= not_a[active]
                    B ^= not_b[active]
                    A[:k] &= B[:k]
                    A[k:] ^= B[k:]
                    A ^= not_out[active]
                    active += i
                    new = np.flatnonzero((A != V[active]).any(axis=1))
                    changed[active[new]] = True
                    V[active[new]] = A[new]
                for row, word, bit in at_level.get(depth, ()):
                    V[row, word] ^= bit
                    changed[row] = True
            if t >= 0 and V[c.flag_rows[0]].any():
                who = np.flatnonzero(unpack(V[c.flag_rows[0]])[:len(copy)])
                events.append(np.column_stack(
                    [np.full(len(who), t), copy[who]] + [unpack(V[r])[who] for r in c.flag_rows[1:]]
                    + [sum(unpack(V[r])[who].astype(int) << k for k, r in enumerate(rows)) for rows in c.word_rows]))
            clocked = [V[c.enable_row[k]] ^ wrong_enable[k] for k in range(len(c.latches))]
            if t == t1 - 1 and not record:
                now, on = unpack(V[q_row])[:, :len(copy)], [unpack(v)[:len(copy)] > 0 for v in clocked]
                other, known = now != ref.state(t, pick[copy]), (start[copy] + late < t) & ~keep[copy]
                same = known & ~other.any(axis=0)
                wake = next((w for w in wakes if w > t), None)
                parked = known & ~same & ~other[reading].any(axis=0) & ~other[c.idle] & ~on[c.decide] & (wake is not None)
                finished = known & ~same & ~on[0] & ~on[1] & (t > begins[-1] + n)
                if same.any():
                    undisturbed(copy[same], t + 1, ref.end)
                if parked.any():
                    waiting[wake].append((copy[parked], now[np.ix_(deciding, parked)]))
            changed[:] = False
            for ffs, clock in zip(c.behind, clocked):              # the clock edge that ends the cycle
                if clock.any():
                    q = V[q_row[ffs]]
                    flips = (q ^ V[c.d_row[ffs]]) & clock
                    V[q_row[ffs]] = q ^ flips
                    changed[q_row[ffs]] = flips.any(axis=1)
        if not record:
            stay = np.flatnonzero(~(same | parked | finished))
            copy, state = copy[stay], unpack(V[q_row])[:, stay]
    events = np.concatenate(events)
    return events[np.lexsort((events[:, 0], events[:, 1]))]


# ---------------------------------------------------------------- the outputs and their verdicts
ALPHABET = np.array(sorted({s * pow(2, k, Q) % Q for k in range(25) for s in (1, -1)}))
IN_A = np.isin(np.arange(Q), ALPHABET)


def with_errors(c, x, y, at, value):
    """Outputs with these errors: the inputs of the references, the outputs, places in increasing order with their
    values, and the syndromes."""
    order = np.argsort(at, axis=1)
    at, value = np.take_along_axis(at, order, axis=1), np.take_along_axis(value, order, axis=1)
    y = y.copy()
    y[np.arange(len(y))[:, None], at] += value
    s = np.stack([(c.weights[r][at] * value).sum(axis=1) % Q for r in range(c.refs)], axis=1)
    return x, y % Q, at, value, s


def draw_as_the_run(c, wrong, rng):
    """32 outputs with uniform inputs, drawn as the protocol says: inputs, then for each output places and values."""
    n, at, value = c.n, [], []
    x = rng.integers(0, Q, (n, RUN_OUTPUTS))
    for _ in range(RUN_OUTPUTS):
        place = rng.choice(n, wrong, replace=False)
        while wrong == 2 and (place[0] - place[1]) % (n // 2) == 0:
            place = rng.choice(n, wrong, replace=False)
        at.append(place)
        value.append(rng.choice(ALPHABET, wrong))
    w = pow(OMEGA, 256 // n, Q)
    transform = np.array([[pow(w, j * k % n, Q) for j in range(n)] for k in range(n)])
    return with_errors(c, x[:c.refs].T, (transform @ x % Q).T, np.array(at, dtype=int), np.array(value, dtype=int))


def outputs_of_mine(c, wrong, count, rng):
    """Uniform transforms: I draw the outputs and take the inputs x_r = n^-1 sum_k w^(-r k) y_k from them."""
    n, y = c.n, rng.integers(0, Q, (count, c.n))
    at = np.argsort(rng.random((count, n)), axis=1)[:, :wrong]
    while wrong == 2 and (opposite := (at[:, 1] - at[:, 0]) % (n // 2) == 0).any():
        at[opposite] = np.argsort(rng.random((opposite.sum(), n)), axis=1)[:, :2]
    return with_errors(c, y @ c.weights.T % Q * pow(n, -1, Q) % Q, y, at, ALPHABET[rng.integers(0, len(ALPHABET), (count, wrong))])


def verdict_of_rule(c, wrong, at, value, s):
    """What the rule makes of these errors, a row for each: verdict, two or not, place and value, second ones.

    The repair of one or two errors is known from the errors. For the others I look for a repair that explains
    the syndromes: one error of any value or, with four references, two values in A at any two places."""
    n, z = c.n, c.weights[1]
    place, out = {int(v): k for k, v in enumerate(z)}, np.zeros((len(s), 6), dtype=int)
    for k in range(len(s)):
        s0, s1, *rest = (int(v) for v in s[k])
        found = []
        if not any(s[k]):
            continue
        if wrong == 1:
            found.append((CORRECTED, 0, at[k, 0], value[k, 0], 0, 0))
        elif wrong == 2 and c.refs == 4:
            found.append((CORRECTED, 1, at[k, 0], value[k, 0], at[k, 1], value[k, 1]))
        else:
            if s0:
                ratio = s1 * pow(s0, -1, Q) % Q
                if ratio in place and all(s0 * pow(ratio, r + 2, Q) % Q == v for r, v in enumerate(rest)):
                    found.append((CORRECTED, 0, place[ratio], s0, 0, 0))
            for a in ALPHABET[IN_A[(s0 - ALPHABET) % Q]].tolist() if c.refs == 4 and (s1 or rest[1]) else ():
                b = (s0 - a) % Q
                other = (s1 - a * z) % Q * pow(b, -1, Q) % Q         # the locator of b for every place of a
                hit = ((a * z * z + b * other * other - rest[0]) % Q == 0) & (
                    (a * z * z % Q * z + b * other * other % Q * other - rest[1]) % Q == 0)
                for i in np.flatnonzero(hit).tolist():
                    if place.get(int(other[i]), -1) > i:
                        found.append((CORRECTED, 1, i, a, place[int(other[i])], b))
        assert len(found) < 2
        out[k] = found[0] if found else (REJECTED, 0, 0, 0, 0, 0)
    return out


def verdicts_of_events(c, events):
    """Flags and words of events in the form of the rule; anything but one kind of verdict is a rejection."""
    clean, corrected, reject = events[:, 2:5].T
    out = np.zeros((len(events), 6), dtype=int)
    if c.refs == 3:
        out[:, 2:4] = events[:, 5:7]
    else:
        out[:, 1:6] = events[:, 5:10]
        out[out[:, 1] == 0, 4:] = 0
    kind = np.where((clean + corrected + reject != 1) | (reject == 1), REJECTED, np.where(clean == 1, CLEAN, CORRECTED))
    out[kind != CORRECTED] = 0
    out[:, 0] = kind
    return out


def effect(got):
    """Verdicts with their repairs brought into one form: none of value 0, no place twice, places in order."""
    got = got.copy()
    two = got[:, 1] == 1
    twice = two & (got[:, 2] == got[:, 4])
    got[twice, 3], got[twice, 5] = (got[twice, 3] + got[twice, 5]) % Q, 0
    turned = two & (got[:, 5] != 0) & ((got[:, 3] == 0) | (got[:, 2] > got[:, 4]))
    got[turned, 2:] = got[turned][:, [4, 5, 2, 3]]
    got[two & (got[:, 5] == 0)] *= np.array([1, 0, 1, 1, 0, 0])
    return got


def outcomes(c, events, count, want, when, first, last):
    """The outcome of every copy from its first verdict in the cycles first to last; want, when: without upset.

    Verdicts are compared by what their repairs do to the output: one of value 0 does nothing, two of the same place
    add up, and their order does not matter. A verdict that does the same but is not in every bit and in time what it
    was counts with the later and earlier ones, and so does the repair of value 0 of a right output."""
    inside = events[(events[:, 0] >= first) & (events[:, 0] <= last)]
    copy, at = np.unique(inside[:, 1], return_index=True)
    got, out = verdicts_of_events(c, inside[at]), np.full(count, NONE, dtype=np.int8)
    want, when = want[copy], when[copy]
    exact = (got == want).all(axis=1) & (inside[at, 0] == when)
    got = effect(got)
    got[(got[:, 0] == CORRECTED) & (got[:, 3] == 0) & (want[:, 0] == CLEAN)] = CLEAN, 0, 0, 0, 0, 0
    wrong = np.select([want[:, 0] == CLEAN, want[:, 0] == CORRECTED], [CHANGED, WRONG_REPAIR], FALSE_REPAIR)
    out[copy] = np.select([exact, (got == want).all(axis=1), got[:, 0] == CLEAN,
                           (got[:, 0] == REJECTED) & (want[:, 0] == CLEAN), got[:, 0] == REJECTED],
                          [SAME, SHIFTED, PASSED, ALARM, NOT_REPAIRED], wrong)
    return out


class Kind:
    """One circuit with one kind of output: the 32 outputs of the run and mine, both without an upset."""

    def __init__(self, c, number, count):
        self.c, self.wrong, mine = c, list(OUTPUTS.values())[number], np.random.default_rng([SEED, c.n, c.refs, number])
        self.rng = np.random.default_rng([RUN_SEED, c.n, c.refs, number])
        theirs = draw_as_the_run(c, self.wrong, self.rng)
        self.x, self.y, at, value, s = (np.concatenate(v) for v in zip(theirs, outputs_of_mine(c, self.wrong, count - RUN_OUTPUTS, mine)))
        self.rule, self.mine = verdict_of_rule(c, self.wrong, at, value, s), mine
        # once alone for the times of the verdicts; the second transform follows the longest one of the run's outputs
        self.when = Reference(c, self.x, self.y, (0,), 2 * c.n + 300 * (c.refs - 1)).verdicts[:, 0, 0]
        self.longest = int(self.when[:RUN_OUTPUTS].max())
        self.second = self.longest + AFTER_VERDICT
        self.ref = Reference(c, self.x, self.y, (0, self.second), self.second + self.longest + WAIT + 1)
        both = self.judge(self.ref.verdicts.reshape(-1, self.ref.verdicts.shape[2]), np.arange(count))
        self.allowed = np.flatnonzero(self.when <= self.longest)
        self.wrong_verdicts = int(np.count_nonzero(both[:, self.allowed].any(axis=0) | (self.ref.count[self.allowed] != 2)))
        self.allowed = self.allowed[self.allowed >= RUN_OUTPUTS]

    def judge(self, events, pick):
        """The outcomes in both spans: the second starts in the cycle of the last coefficient of the second transform."""
        turn = self.second + self.c.n
        return np.stack([outcomes(self.c, events, len(pick), self.rule[pick], self.when[pick] + part * self.second, a, b)
                         for part, (a, b) in enumerate(((0, turn - 1), (turn, self.ref.end)))])


class Neighbours:
    """The second part for one circuit, one kind of output that is hit and one history: an undisturbed output, the
    one that is hit, and a right one, drawn again as the protocol says.

    A copy reads three of 96 outputs; its number is 1024 before + 32 hit + after. The state without an upset is taken
    from 1024 copies, one for each pair of the first two: what the decision unit holds does not depend on the right
    output that comes last, and what the other unit holds is that of the output which it has read last."""

    def __init__(self, c, number, history):
        self.c, self.wrong = c, list(OUTPUTS.values())[number]
        self.rng = np.random.default_rng([NEXT_SEED, c.n, c.refs, number, history])
        kinds = [HISTORIES[history][c.refs == 4], self.wrong, 0]
        drawn = [draw_as_the_run(c, wrong, self.rng) for wrong in kinds]
        self.x, self.y = (np.pad(np.concatenate([d[k] for d in drawn]), ((0, 32), (0, 0))) for k in range(2))
        self.rule = np.concatenate([verdict_of_rule(c, wrong, *d[2:]) for wrong, d in zip(kinds, drawn)])
        alone = Reference(c, self.x, self.y, (0,), 2 * c.n + 300 * (c.refs - 1)).verdicts[:96]
        self.when = alone[:, 0, 0]
        longest = self.when.reshape(3, 32).max(axis=1)
        self.begins = (0, *(int(v) for v in np.cumsum(longest[:2] + AFTER_VERDICT)))
        self.cycles = int(longest[1]) + AFTER_VERDICT
        self.end = self.begins[2] + c.n + NEXT_WAIT + 1
        pairs = np.arange(1024)
        self.ref = NeighbourReference(c, self.x, self.y, self.begins, self.end, 32 * pairs + pairs % 32)
        both = self.judge(self.ref.verdicts.reshape(-1, self.ref.verdicts.shape[2]), 32 * pairs + pairs % 32)
        got = verdicts_of_events(c, self.ref.verdicts[:, 0])
        self.wrong_verdicts = int(np.count_nonzero(both.any(axis=0) | (self.ref.count != 3) | (got != self.rule[pairs // 32]).any(axis=1)))

    def judge(self, events, pick):
        """The outcomes of the transform that is hit and of the one after it, by the spans of the protocol."""
        hit, after = 32 + pick // 32 % 32, 64 + pick % 32
        _, second, third = self.begins
        turn = third + self.c.n
        return np.stack([outcomes(self.c, events, len(pick), self.rule[hit], self.when[hit] + second, second, turn - 1),
                         outcomes(self.c, events, len(pick), self.rule[after], self.when[after] + third, turn, self.end)])

    def upsets(self):
        """Those of the run in its order: element, cycle after the begin, and the number of the copy."""
        place, cycle = (v.ravel() for v in np.indices((self.c.elements, self.cycles)))
        draws = [[self.rng.integers(0, 32, RUN_BATCH) for _ in range(3)] for _ in range(-(-len(place) // RUN_BATCH))]
        before, hit, after = (np.concatenate(v)[:len(place)] for v in zip(*draws))
        return place, cycle, 1024 * before + 32 * hit + after


class NeighbourReference(Reference):
    def output(self, pick, transform):
        return (pick // 1024, 32 + pick // 32 % 32, 64 + pick % 32)[transform]

    def state(self, t, pick):
        every = unpack(self.states[t])
        state = every[:, pick // 32]
        if t > self.begins[2]:                                     # pair 0, k has read output k last
            state[self.c.behind[self.c.read]] = every[self.c.behind[self.c.read]][:, pick % 32]
        return state

    def verdicts_of(self, pick):
        return self.verdicts[pick // 32]


# ---------------------------------------------------------------- Icarus Verilog
BENCH = """`timescale 1ns / 1ps
module bench;
    reg clk = 0, rst_n = 0, begin_t = 0, y_valid = 0, v, clocked, armed;
    reg [12:0] y = 0, @x_list;
    wire ready, valid, clean, corrected, reject, two;
    wire [@top_bit:0] location, location2;
    wire [12:0] repair_value, repair_value2;
    @top DUT (.clk(clk), .rst_n(rst_n), .begin_t(begin_t), @x_ports, .y_valid(y_valid), .y(y), .ready(ready), .valid(valid),
        .clean(clean), .corrected(corrected), .reject(reject), .location(location), .repair_value(repair_value) @more_ports);
    reg [12:0] outputs [0:3*@cases*@n-1], inputs [0:3*@cases*@refs-1];
    integer plan [0:@cases*5-1];                                // kind and cycle of the upset, the later begins, the end
    integer i, j, t, s, kind, at, stop;
    initial begin
        $readmemh("outputs.hex", outputs);
        $readmemh("inputs.hex", inputs);
        $readmemh("plan.hex", plan);
        for (i = 0; i < @cases; i = i + 1) begin
            kind = plan[5*i]; at = plan[5*i+1]; stop = plan[5*i+4]; armed = 0;
            y = 0; j = 0; s = -4;
            for (t = -3; t < stop; t = t + 1) begin
                clk = 1; #2;                                        // the edge that starts cycle t
                if (kind == 2 && t == at + 1) case (i) @release default: ; endcase
                if (kind == 0 && armed) begin                       // written again?
                    case (i) @clock default: clocked = 0; endcase
                    if (clocked) begin case (i) @release default: ; endcase armed = 0; end
                end
                rst_n = t >= 0; s = s + 1;                          // cycle s of transform j
                if (t == plan[5*i+2] || t == plan[5*i+3]) begin j = j + 1; s = 0; end
                if (s == 0 || t == -3) begin @x_set end
                begin_t = s == 0; y_valid = s >= 1 && s <= @n;
                if (y_valid) y = outputs[@n*(3*i + j) + @n - s];
                #3 if (t == at && kind != 1) begin
                    case (i) @take default: ; endcase
                    case (i) @force default: ; endcase armed = 1;
                end
                #5 clk = 0;
                #2 if (kind == 1 && t == at + 1) case (i) @release default: ; endcase
                #1 if (kind == 1 && t == at) begin                  // the latch is open and holds its new value
                    case (i) @take default: ; endcase
                    case (i) @force default: ; endcase
                end
                #6 if (t >= 0 && valid !== 1'b0) $display("V %0d %0d %b %b %b @formats", i, t, clean, corrected, reject @values);
                #1 ;
            end
            if (armed) case (i) @release default: ; endcase
        end
        $finish(0);
    end
endmodule
"""


def bench(c, upsets):
    """The testbench for these upsets (kind, place): what is forced is a wire inside the cell, before its last buffer."""
    wires, cells = [], []
    for kind, place in upsets:
        model, name, _ = (c.ffs, c.latches, c.gates)[kind][place]
        cells.append("DUT." + name + (" " if name.startswith("\\") else ""))
        if kind == LATCH:
            wires.append(cells[-1] + ".m0")
        else:
            (out, *_), _, parts = c.models[model]
            wires.append(cells[-1] + "." + next(ins[0] for part, name, ins in parts if name == out and part == "buf"))
    four = c.refs == 4

    def each(text):
        return "\n".join(f"{i}: " + text.format(w=w, c=k) for i, (w, k) in enumerate(zip(wires, cells)))
    parts = {
        "x_list": ", ".join(f"x{r} = 0" for r in range(c.refs)), "x_ports": ", ".join(f".x{r}(x{r})" for r in range(c.refs)),
        "x_set": " ".join(f"x{r} = inputs[{c.refs}*(3*i + j) + {r}];" for r in range(c.refs)),
        "more_ports": ", .two(two), .location2(location2), .repair_value2(repair_value2)" if four else "",
        "formats": "%b %0d %0d %0d %0d" if four else "%0d %0d",
        "values": (", two" if four else "") + ", location, repair_value" + (", location2, repair_value2" if four else ""),
        "release": each("release {w};"), "take": each("v = {w};"), "force": each("force {w} = ~v;"),
        "clock": "\n".join(f"{i}: clocked = {cells[i]}.CLK === 1'b1;" for i, (kind, _) in enumerate(upsets) if kind == STORED),
        "top_bit": c.n.bit_length() - 2, "top": c.net.top, "cases": len(upsets), "n": c.n, "refs": c.refs}
    return re.sub(r"@([a-z_]+)", lambda m: str(parts[m.group(1)]), BENCH)


def icarus(folder, top, sources, bench_text):
    """What a testbench prints; the models of the library with the delays of their registers, as in E26.2."""
    (folder / "bench.v").write_text(bench_text)
    subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DUNIT_DELAY=#1", "-s", top, "-o", "bench.vvp",
                    *(str(ROOT / s) for s in sources), "bench.v"], cwd=folder, check=True, capture_output=True)
    return subprocess.run(["vvp", "-n", "bench.vvp"], cwd=folder, check=True, capture_output=True, text=True).stdout


def repeat_in_icarus(c, chosen, folder):
    """chosen: (label, kind of upset, place, cycle, transforms, begins, end) with the inputs and the output of two or
    three transforms. The verdicts of each, as lists."""
    folder.mkdir(parents=True, exist_ok=True)

    def words(name, values):
        (folder / name).write_text("\n".join(f"{int(v):x}" for v in np.concatenate([np.ravel(v) for v in values])) + "\n")
    three = [[*q[4], q[4][-1]][:3] for q in chosen]                # after two transforms no third one begins
    words("outputs.hex", [y for q in three for _, y in q])
    words("inputs.hex", [x for q in three for x, _ in q])
    words("plan.hex", [(q[1], q[3], *([*q[5][1:], q[6]][:2]), q[6]) for q in chosen])
    out = icarus(folder, "bench", [*CELLS, c.path], bench(c, [(q[1], q[2]) for q in chosen]))
    seen = [[] for _ in chosen]
    for line in out.splitlines():
        if line.startswith("V "):
            i, *values = line.split()[1:]
            seen[int(i)].append([int(v) if v.isdigit() else v for v in values])       # an x stays a letter
    return seen


def cells_in_icarus(models, folder):
    """Outputs of every cell for all values of its inputs, as Icarus gives them: {cell: string of bits}."""
    folder.mkdir(parents=True, exist_ok=True)
    kinds = sorted(models)
    lines = ["`timescale 1ns / 1ps", "module cells;", "reg [5:0] i; integer k;", f"wire [0:{len(kinds) - 1}] o;"]
    for j, kind in enumerate(kinds):
        (out,), ins, _ = models[kind]
        lines.append(f"{CELL}{kind} u{j} (.{out}(o[{j}]), " + ", ".join(f".{p}(i[{b}])" for b, p in enumerate(ins)) + ");")
    lines += ["initial begin for (k = 0; k < 64; k = k + 1) begin i = k; #5 $display(\"%b\", o); end $finish(0); end", "endmodule"]
    out = icarus(folder, "cells", CELLS, "\n".join(lines) + "\n").split()
    return {kind: "".join(v[j] for v in out) for j, kind in enumerate(kinds)}


def cells_of_mine(models):
    """The same from my gates of two inputs."""
    table = {}
    for kind, model in models.items():
        small, value = Gates(), {p: sum((k >> b & 1) << k for k in range(64)) for b, p in enumerate(model[1])}
        value["0"] = 0
        last, every = small.add(model, {p: p for p in model[1]}), 2 ** 64 - 1
        for g, (what, a, not_a, b, not_b, not_out) in enumerate(small.gates):
            a, b = value[a] ^ every * not_a, value[b] ^ every * not_b
            value[g] = (a & b if what == AND else a ^ b) ^ every * not_out
        table[kind] = "".join(str(value[last] >> k & 1) for k in range(64))
    return table


# ---------------------------------------------------------------- what I simulate before the comparison
def columns_of(both, not_two):
    """The columns of upsets.csv that count upsets, from the outcomes."""
    first, second = np.bincount(both[0], minlength=9), np.bincount(both[1], minlength=9)
    return {**{OUTCOMES[k]: int(first[k]) for k in range(9)}, "harmful": int(first[list(HARMFUL)].sum()),
            "next_transform_harmful": int(second[list(HARMFUL)].sum()), "next_transform_no_verdict": int(second[NONE]),
            "next_transform_rejected": int(second[[ALARM, NOT_REPAIRED]].sum()), "not_two_verdicts": int(np.count_nonzero(not_two))}


def upsets_of_the_run(c, kind):
    """The upsets of the run in its order: every flip-flop and then every clock gate in every cycle, with the output
    of each; and its random gate outputs (place, cycle, output)."""
    draws = [(kind.rng.integers(0, kind.second, RUN_BATCH), kind.rng.integers(0, len(c.gates), RUN_BATCH)) for _ in range(RUN_BATCHES)]
    place, cycle = (v.ravel() for v in np.indices((c.elements, kind.second)))
    pick = np.concatenate([kind.rng.integers(0, RUN_OUTPUTS, RUN_BATCH) for _ in range(-(-len(place) // RUN_BATCH))])[:len(place)]
    t, p = (np.concatenate(v) for v in zip(*draws))
    return (place, cycle, pick), (p, t, np.concatenate([kind.rng.integers(0, RUN_OUTPUTS, RUN_BATCH) for _ in range(RUN_BATCHES)]))


def repeat(kind, kinds, place, cycle, pick, all_of_them=False):
    """Outcomes of these upsets, whether there were other than two verdicts, and all verdicts of the harmful ones;
    or, for a single upset, its outcomes and its verdicts. The last value: verdicts whose two repairs name one place."""
    both, parts = np.zeros((2, len(place)), dtype=np.int8), -(-len(place) // BATCH)
    not_two, harmful, one_place = np.zeros(len(place), dtype=bool), {}, np.zeros(len(place), dtype=bool)
    for part in range(parts):
        at = np.arange(part, len(place), parts)                    # every cycle in every part
        events = simulate(kind.c, kind.ref, pick[at], (kinds[at], place[at], cycle[at], np.arange(len(at))))
        both[:, at] = kind.judge(events, pick[at])
        not_two[at] = np.bincount(events[:, 1], minlength=len(at)) != 2
        if kind.c.refs == 4:
            two = events[(events[:, 2:6] == (0, 1, 0, 1)).all(axis=1) & (events[:, 6] == events[:, 8]) & (events[:, 9] != 0)]
            one_place[at[two[:, 1]]] = True
        first = np.searchsorted(events[:, 1], np.arange(len(at) + 1))
        for k in np.flatnonzero(np.isin(both[:, at], HARMFUL).any(axis=0)):
            harmful[int(at[k])] = events[first[k]:first[k + 1]][:, [0, *range(2, events.shape[1])]].tolist()
        if all_of_them:
            return both, events[:, [0, *range(2, events.shape[1])]].tolist()
    return both, not_two, harmful, one_place


def stored_or_latch(c, element):
    kinds = np.where(element < len(c.ffs), STORED, LATCH)
    return kinds, np.where(kinds == LATCH, element - len(c.ffs), element)


def counts_of(outcome, names):
    """Harmful, next right output changed and no verdict any more, for each name that has any."""
    three = (np.isin(outcome[0], HARMFUL), outcome[1] == CHANGED, (outcome == NONE).all(axis=0))
    parts = [Counter(names[v].tolist()) for v in three]
    return {name: tuple(p[name] for p in parts) for name in sorted(set().union(*parts))}


# cases of the second part for Icarus: name, history, kinds of output that is hit, stored bit, outcomes in both spans
CASES = (("the valid flag after a repair, a right output", (1,), (0,), "u_decide.valid", CHANGED, None),
         ("the valid flag after a repair, a wrong output", (1,), (1, 2, 3), "u_decide.valid", (WRONG_REPAIR, FALSE_REPAIR), None),
         ("the valid flag after a right output, a wrong output", (0,), (1, 2, 3), "u_decide.valid", PASSED, None),
         ("a state bit after a repair, a right output", (1,), (0,), "u_decide.st", CHANGED, None),
         ("a state bit after a repair, the right output after it", (1,), (0,), "u_decide.st", None, CHANGED),
         ("the flag of two repairs after two repairs, one error", (1,), (1,), "u_decide.two", WRONG_REPAIR, None),
         ("the idle flip-flop", (0, 1, 2), (0, 1, 2, 3), "u_decide.idle", NONE, NONE),
         ("the lowest bit of the counter, the right output after it", (0, 1, 2), (0,), "u_stream.count[0]", None, CHANGED))


def second_part(c, size, for_icarus):
    """The upsets of the second part again: for every history and kind of output the counts of the tables, and what
    the harmful verdicts are: stored bit, outcomes, whose verdict it is (that of the output before, or for the right
    output after it that of the one that was hit), whether it comes before a right one can, and whether the same verdict
    is still given when a right one can come."""
    bit = np.array([c.net.root(p["Q"]) for _, _, p in c.ffs] + [c.net.root(p["GCLK"]) for _, _, p in c.latches])
    register, found = np.array([re.sub(r"\[\d+\]$", "", b) for b in bit]), {}
    for history in range(len(HISTORIES)):                          # right, repaired, rejected
        for number, output in enumerate(OUTPUTS):
            kind = Neighbours(c, number, history)
            element, cycle, pick = kind.upsets()
            every = size["second"][c.name] == "every" or kind.wrong == 0
            use = np.arange(len(element)) if every else np.flatnonzero(np.isin(register, MOST)[element])
            element, cycle, pick = element[use], cycle[use], pick[use]
            _, second, third = kind.begins
            turn_of_next = third + c.n
            both, _, noted, one_place = repeat(kind, *stored_or_latch(c, element), cycle + second, pick)
            first, after = (np.bincount(b, minlength=9) for b in both)
            harmful, changed = np.isin(both[0], HARMFUL), both[1] == CHANGED
            what, not_before = Counter(), 0
            for k, seen in noted.items():                          # which verdict does the harm, and when
                late = not harmful[k]
                begin, turn = (third, third + c.n) if late else (second, second)
                verdict = next(np.array([v[:1] + [0] + v[1:]]) for v in seen if v[0] >= turn)
                got, old = verdicts_of_events(c, verdict)[0].tolist(), kind.rule[pick[k] // 1024].tolist()
                hit = kind.rule[32 + pick[k] // 32 % 32].tolist()
                same = ("old verdict" if got == old else "repair of the one that was hit" if late and got == hit else
                        "old second repair" if got[1] and got[4:] == old[4:] else "another one")
                # before a right verdict can come; and whether the same one stands there when it can
                early, until = bool(verdict[0, 0] - begin < c.n + 3), kind.end + 1 if late else turn_of_next
                stays = [v for v in seen if begin + c.n + 3 <= v[0] < until][:1]
                again = early and bool(stays) and verdicts_of_events(c, np.array([v[:1] + [0] + v[1:] for v in stays]))[0].tolist() == got
                what[str(bit[element[k]]), int(both[0, k]), int(both[1, k]), same, early, again] += 1
                not_before += harmful[k] and bit[element[k]] == "u_decide.valid" and early and verdict[0, 0] - begin >= c.n
            # the harmful upsets of the registers with a parity bit once more: noticed in their cycle, the checker reset in
            # the next. The transform is rejected unless its verdict was there before, and nothing may harm the next one
            at = np.array([k for k in noted if register[element[k]] in PARITY], dtype=int)
            guarded = Counter()
            if len(at):
                upsets = (*stored_or_latch(c, element[at]), cycle[at] + second, np.arange(len(at)))
                events = simulate(c, kind.ref, pick[at], upsets, answer=True)
                again, moment = kind.judge(events, pick[at]), cycle[at] + second
                hit = events[(events[:, 0] >= second) & (events[:, 0] < turn_of_next)]
                k, place = np.unique(hit[:, 1], return_index=True)
                given = np.zeros(len(at), dtype=bool)                  # a verdict before the upset
                given[k] = hit[place, 0] < moment[k]
                wrong = [next(v[0] for v in noted[q] if v[0] >= (second if harmful[q] else turn_of_next)) for q in at.tolist()]
                guarded = Counter(upsets=len(at), left=int(np.count_nonzero(given & np.isin(again[0], HARMFUL) | (again[1] == CHANGED))),
                                  given=int(given.sum()), at_once=int(np.count_nonzero(np.array(wrong) == moment)),
                                  next_same=int(np.count_nonzero(again[1] <= SHIFTED)))
            # the flip-flop `idle` while a transform is read: no other state is set then, and no verdict comes any more
            at = (bit[element] == "u_decide.idle") & (cycle <= c.n + 1)
            states = [q for q, name in enumerate(c.register) if name == "u_decide.st"]
            silent = (int(at.sum()) == c.n + 2 and bool((both[:, at] == NONE).all())
                      and not kind.ref.states[second + 1:second + c.n][:, states].any())
            found[history, output] = {
                "guarded": guarded, "silent": silent, "valid from the last coefficient on": int(not_before),
                "every": every, "cycles": kind.cycles, "wrong verdicts": kind.wrong_verdicts, "upsets": len(element),
                "columns": {**{OUTCOMES[k]: int(first[k]) for k in range(9)}, "harmful": int(harmful.sum()),
                            "next_right_output_changed": int(changed.sum()), "harmful_in_either": int((harmful | changed).sum()),
                            "next_right_output_rejected": int(after[ALARM]), "next_no_verdict": int(after[NONE]),
                            "no_verdict_any_more": int((both == NONE).all(axis=0).sum())},
                "registers": counts_of(both, register[element]), "bits": counts_of(both, bit[element]), "what": what,
                "one place": int(np.count_nonzero(one_place & (both[0] == SHIFTED)))}
            for label, histories, numbers, name, one, two in CASES:
                if history not in histories or number not in numbers or name.endswith("idle") and history != number % 3:
                    continue
                at = np.flatnonzero((np.char.startswith(bit, name))[element] & (np.isin(both[0], one) if one is not None else True)
                                    & (both[1] == two if two is not None else True))
                if len(at):
                    k = np.random.default_rng([SEED, history, number, len(at)]).choice(at)
                    _, mine = repeat(kind, *stored_or_latch(c, element[[k]]), cycle[[k]] + second, pick[[k]], all_of_them=True)
                    three = [(kind.x[q], kind.y[q]) for q in (kind.ref.output(pick[k], j) for j in range(3))]
                    what_and_where = [int(v[0]) for v in stored_or_latch(c, element[[k]])]
                    for_icarus((label, BEFORE[history], output, str(bit[element[k]])), *what_and_where, int(cycle[k]) + second,
                               three, kind.begins, kind.end, mine)
    return found


def examine(name, size, work, planted=None):
    """The samples of one circuit, and the upsets of the run that I repeat."""
    c = Circuit(name)
    comb = {k: m for k, m in c.models.items() if not k.startswith(("dfxtp", "dlclkp"))}
    bit = [c.net.root(p["Q"]) for _, _, p in c.ffs] + ["clock gate"] * len(c.latches)
    result = {"flip-flops": len(c.ffs), "clock gates": len(c.latches), "gates": len(c.gates), "registers": Counter(c.register),
              "order": c.register, "cells": (cells_in_icarus(comb, work / "cells"), cells_of_mine(comb)), "kinds": {}}
    chosen, mine = [], []

    def for_icarus(label, what, place, cycle, transforms, begins, end, seen):
        chosen.append((label, what, int(place), int(cycle), transforms, begins, end))
        mine.append(seen)
    for number, output in enumerate(OUTPUTS):
        kind = Kind(c, number, size["outputs"])
        rng, n = kind.mine, size["upsets"]
        stored = (n - size["latches"]) // 2                        # stored bits as in the run, clock gates among them
        kinds, place = stored_or_latch(c, rng.integers(0, c.elements, stored))
        rest = n - stored - size["latches"]
        kinds = np.concatenate([kinds, np.full(size["latches"], LATCH), np.full(rest, GATE)])
        place = np.concatenate([place, rng.integers(0, len(c.latches), size["latches"]), rng.integers(0, len(c.gates), rest)])
        cycle, pick = rng.integers(0, kind.second, n), kind.allowed[rng.integers(0, len(kind.allowed), n + UNDISTURBED)]
        events = simulate(c, kind.ref, pick, (kinds, place, cycle, np.arange(n)), planted=planted)
        both, count = kind.judge(events, pick), np.bincount(events[:, 1], minlength=len(pick))
        found = {"cycles": kind.second, "outputs": len(kind.allowed) + RUN_OUTPUTS, "wrong verdicts": kind.wrong_verdicts,
                 "times": (int(kind.when.min()), int(kind.when.max())), "verdicts": Counter(kind.rule[:, 0].tolist()),
                 "undisturbed wrong": int(np.count_nonzero(both[:, n:].any(axis=0) | (count[n:] != 2))),
                 "kinds": kinds, "place": place, "both": both[:, :n], "not_two": count[:n] != 2, "stored": stored}
        result["kinds"][output] = found
        effect = both[:, :n].any(axis=0) | found["not_two"]

        def twice(pick):
            return [(kind.x[pick], kind.y[pick])] * 2, kind.ref.begins, kind.ref.end
        # for Icarus: of every kind of upset half with an effect on a verdict, where there are any, and half at random
        want, first = size["repeated"][name], np.searchsorted(events[:, 1], np.arange(n + 1))
        for what in (STORED, LATCH, GATE):
            of_kind = np.flatnonzero(kinds == what)
            take = list(rng.permutation(of_kind[effect[of_kind]])[:want // 2])
            take += [k for k in rng.permutation(of_kind) if k not in take][:want - len(take)]
            for k in take:
                seen = events[first[k]:first[k + 1]][:, [0, *range(2, events.shape[1])]].tolist()
                for_icarus((output,), what, place[k], cycle[k], *twice(pick[k]), seen)
        # the upsets of the run itself, with its outputs
        if planted:
            continue
        (element, cycle, pick), gates = upsets_of_the_run(c, kind)
        every = size["first"][name] == "every" or kind.wrong == 0
        use = np.arange(len(element)) if every else np.flatnonzero(np.isin(c.register + [""] * len(c.latches), MOST)[element])
        element, cycle, pick = element[use], cycle[use], pick[use]
        both, not_two, harmful, _ = repeat(kind, *stored_or_latch(c, element), cycle, pick)
        found["run"] = {"every": every, "element": element, "both": both, "not_two": not_two, "harmful": [
            (bit[element[k]], int(cycle[k]), int(both[0, k]), int(both[1, k]), seen, kind.rule[pick[k]].tolist(), int(kind.y[pick[k], 0]))
            for k, seen in harmful.items()]}
        for k in rng.permutation(sorted(harmful))[:2]:
            what, where = (int(v[0]) for v in stored_or_latch(c, element[[k]]))
            for_icarus((output, "of the run"), what, where, cycle[k], *twice(pick[k]), harmful[k])
        if (name, output) in size["gates"]:
            both, not_two, _, _ = repeat(kind, np.full(len(gates[0]), GATE), *gates)
            found["run"]["gates"] = columns_of(both, not_two)
        if kind.wrong == 0:                                        # pulses on the cells that take the reset itself
            resets = np.flatnonzero([any(c.net.root(n) == "rst_n" for n in pins.values()) for _, _, pins in c.gates])
            at = np.flatnonzero(np.isin(gates[0], resets))
            both, _, harmful, _ = repeat(kind, np.full(len(at), GATE), *(v[at] for v in gates))
            found["run"]["reset"] = {"cells": len(resets), "upsets": len(at), "changed": [
                (c.gates[gates[0][at[k]]][0], int(gates[1][at[k]]), seen, int(kind.y[gates[2][at[k]], 0]))
                for k, seen in harmful.items() if both[0, k] == CHANGED]}
    if not planted:
        result["second"] = second_part(c, size, for_icarus)
    theirs = repeat_in_icarus(c, chosen, work / "upsets")
    result["repeated"] = [(*q[:4], q[5], a, b) for q, a, b in zip(chosen, mine, theirs)]
    return result


def heavy(circuits, size, work, cache):
    """The samples of all circuits, from the cache where they were made by the same simulator."""
    rule = "# ---------------------------------------------------------------- "
    text = Path(__file__).read_text()
    h, source = {}, text[text.index(rule + "the netlists"):text.index(rule + "A.")]
    for name in circuits:
        key = hashlib.sha256((name + json.dumps(size) + source).encode()).hexdigest()[:12]
        path = Path(cache) / f"{plain(name).replace(',', '_')}_{key}.pkl" if cache else None
        if path and path.is_file():
            h[name] = pickle.loads(path.read_bytes())
            continue
        h[name] = examine(name, size, Path(work) / plain(name).replace(",", "_"))
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pickle.dumps(h[name]))
    return h


# ---------------------------------------------------------------- A. the run
def added_lines(path, wanted):
    """The lines without which a file has this hash, if it only got one block of lines since; else None."""
    lines = path.read_text().splitlines(keepends=True)
    for i in range(len(lines)):
        for j in range(i + 1, len(lines) + 1):
            if hashlib.sha256("".join(lines[:i] + lines[j:]).encode()).hexdigest() == wanted:
                return lines[i:j]


def files_of(rep, name, config):
    """The files that a part of the run hashed, against those of now."""
    changed = {f: h for f, h in config["files"].items() if not (ROOT / f).is_file() or sha256(ROOT / f) != h}
    same = [f for f in config["files"] if f not in changed]
    rep.item(f"{name}: the code of the experiment and the netlists are those that the run hashed",
             not any(f.startswith(("experiments/E26.4/", "synth/")) for f in changed),
             f"{len(same)} of the {len(config['files'])} files have the same SHA-256")
    for f, h in changed.items():
        block = added_lines(ROOT / f, h) if (ROOT / f).is_file() else None
        names = re.findall(r"^([A-Za-z_]\w*) *=", "".join(block or []), re.M)
        code = "".join((ROOT / g).read_text() for g in same if g.startswith(("experiments/E26.3/", "experiments/E26.4/")))
        used = [v for v in names if re.search(rf"\b{v}\b", code)]
        rep.item(f"{name}: {f} is another one now: it only got lines that nothing in this run reads", block and not used,
                 f"{len(block or [])} lines added, they set {', '.join(names)}; used by the hashed code: {used or 'none'}" if block
                 else "more than a block of new lines")


def log_lines(rep, name, log, run, wanted, tables):
    """A log: its first and last line, a line for every row, and its tables as in the csv files."""
    lines = [re.sub(r"^\[[^\]]*\] ?", "", v) for v in log.read_text().splitlines()]
    starts = [v for v in lines if run.name in v]
    rep.item(f"{name} names the run and ends with 'done', at every start", lines[0] == starts[0] and lines[-1] == "done"
             and len(starts) == lines.count("done"), f"'{lines[0]}', '{lines[-1]}', {len(starts)} starts")
    bad = [v for v in wanted if v not in lines]
    for title, table in tables.items():
        places = [k + 1 for k, v in enumerate(lines) if v == title]
        bad += [] if places else [f"no table {title}"]
        for at in places:
            for k, r in enumerate([dict(zip(table[0], table[0]))] + table):
                if at + k >= len(lines) or lines[at + k].split() != " ".join(r.values()).split():
                    bad.append(f"table {title}, line {k}")
    rep.item(f"{name}: its lines and its {len(tables)} tables equal the csv files", not bad,
             f"{len(wanted) + sum(len(t) + 1 for t in tables.values())} lines, {len(bad)} differ" + "".join("; " + b for b in bad[:4]))
    return lines


def second_plan(rep, config):
    plan, kinds = config["config"], list(OUTPUTS)
    rep.equal("config_neighbours.json: the plan of the protocol", [
        ("circuits", {k: [v[0], v[1], v[2]] for k, v in CIRCUITS.items()}, {k: [v[0], *v[2:]] for k, v in plan["CIRCUITS"].items()}),
        ("the netlists are hashed", True, all(v[0] in config["files"] for v in CIRCUITS.values())),
        ("the output before", {b: [list(OUTPUTS.values()).index(w) for w in HISTORIES[k]] for k, b in enumerate(BEFORE)},
         {b: [kinds.index(q[r] if isinstance(q, dict) else q) for r in "34"] for b, q in plan["BEFORE"].items()}),
        ("kinds of output", kinds, plan["KINDS"]), ("outputs of a kind", RUN_OUTPUTS, plan["OUTPUTS"]),
        ("copies", RUN_BATCH, 64 * plan["WORDS"]), ("cycles after the longest verdict", AFTER_VERDICT, plan["WAIT"]),
        ("cycles at the end", WAIT, plan["EXTRA"]), ("seed", NEXT_SEED, plan["SEED"])])
    said = config["gates"]["R0_same_verdicts_as_the_first_part"]
    rep.item("config_neighbours.json: R0, both simulations of the run agree", said == dict.fromkeys(CIRCUITS, True), f"{said}")


def section_run(rep, run, logs, T):
    rep.say("A. the run and its logs")
    config, second = (json.loads((run / f).read_text()) for f in ("config.json", "config_neighbours.json"))
    files_of(rep, "config.json", config)
    files_of(rep, "config_neighbours.json", second)
    plan = config["config"]
    rep.equal("config.json: the plan of the protocol", [
        ("circuits", {k: [v[0], v[1], v[2]] for k, v in CIRCUITS.items()}, {k: [v[0], *v[2:]] for k, v in plan["CIRCUITS"].items()}),
        ("the netlists are hashed", True, all(v[0] in config["files"] for v in CIRCUITS.values())),
        ("kinds of output", list(OUTPUTS), plan["KINDS"]), ("outputs of a kind", RUN_OUTPUTS, plan["OUTPUTS"]),
        ("copies", RUN_BATCH, 64 * plan["WORDS"]), ("batches of gate outputs", RUN_BATCHES, plan["GATE_UPSETS"]),
        ("cycles after the longest verdict", AFTER_VERDICT, plan["WAIT"]), ("cycles at the end", WAIT, plan["EXTRA"]),
        ("seed", RUN_SEED, plan["SEED"]), ("q", Q, plan["Q"]), ("omega", OMEGA, plan["OMEGA"])])
    second_plan(rep, second)
    lines = log_lines(rep, "log", logs[0], run, [
        f"{r['circuit']}, {r['output']}, {r['upset']}: {r['upsets']} upsets, harmful {r['harmful']}, no verdict {r['no verdict']}, "
        f"next transform harmful {r['next_transform_harmful']}" for r in T["upsets"]], {k: T[k] for k in ("upsets", "registers")})
    more = log_lines(rep, "log of the second part", logs[1], run, [
        f"{r['circuit']}, {r['before']} before, {r['output']}: {r['upsets']} upsets, harmful {r['harmful']}, next right output changed "
        f"{r['next_right_output_changed']}, passed as clean {r[OUTCOMES[PASSED]]}, no verdict any more {r['no_verdict_any_more']}"
        for r in T["neighbours"]], {k: T[k] for k in ("neighbours", "neighbours_registers", "neighbours_bits")})
    r0 = [v for v in more if v.startswith("R0")]
    rep.item("log of the second part: R0, both simulations of the run agree in every circuit",
             r0 and all(f"'{c}': True" in v and "False" not in v for v in r0 for c in CIRCUITS), f"{len(r0)} times")
    for name, key, parts in (("upsets", ("circuit", "output", "upset"), (CIRCUITS, OUTPUTS, UPSETS)),
                             ("neighbours", ("circuit", "before", "output"), (CIRCUITS, BEFORE, OUTPUTS))):
        want = [(a, b, c) for a in parts[0] for b in parts[1] for c in parts[2]]
        have = [tuple(r[k] for k in key) for r in T[name]]
        rep.item(f"{name}.csv: one row for every {', '.join(key)}", sorted(have) == sorted(want), f"{len(have)} rows of {len(want)}")
    return lines, config


# ---------------------------------------------------------------- B, C, D: circuits, undisturbed verdicts, Icarus
def section_circuits(rep, h, rows, lines):
    rep.say("B. the circuits")
    for name, r in h.items():
        said = f"{name}: {r['flip-flops']} flip-flops, {r['clock gates']} clock gates, {r['gates']} gate outputs"
        theirs = {(q["upset"], int(q["elements"])) for q in rows if q["circuit"] == name}
        mine = {("stored bits", r["flip-flops"] + r["clock gates"]), ("gate outputs", r["gates"])}
        rep.item(f"{name}: flip-flops, clock gates and gate outputs of the netlist", said in lines and theirs == mine,
                 f"{r['flip-flops']}, {r['clock gates']}, {r['gates']}")
    theirs, mine = ({k: v for r in h.values() for k, v in r["cells"][side].items()} for side in (0, 1))
    bad = [k for k in theirs if theirs[k] != mine[k]]
    rep.item("every cell gives the same output in both simulators, for all values of its inputs", theirs and not bad,
             f"{len(theirs)} cells, {len(bad)} differ {bad or ''}".strip())


def section_undisturbed(rep, h, rows, neighbours):
    rep.say("C. verdicts without an upset (R0)")
    for name, r in h.items():
        kinds = r["kinds"].values()
        rep.item(f"{name}: every output gets the verdict of the rule in both transforms", not any(k["wrong verdicts"] for k in kinds),
                 "; ".join(f"{o}: {k['outputs']} outputs ({k['verdicts'][CLEAN]} clean, {k['verdicts'][CORRECTED]} repaired, "
                           f"{k['verdicts'][REJECTED]} rejected), {k['wrong verdicts']} wrong, after {k['times'][0]} to "
                           f"{k['times'][1]} cycles" for o, k in r["kinds"].items()))
        rep.item(f"{name}: copies without an upset beside upset ones keep both verdicts", not any(k["undisturbed wrong"] for k in kinds),
                 f"{UNDISTURBED} copies for every kind of output, {sum(k['undisturbed wrong'] for k in kinds)} wrong")
        rep.equal(f"{name}: cycles, the longest verdict of the 32 outputs of the run, drawn again, and {AFTER_VERDICT}", [
            (q["output"], r["kinds"][q["output"]]["cycles"], int(q["cycles"])) for q in rows if q["circuit"] == name])
        more = {(BEFORE[k], o): v for (k, o), v in r["second"].items()}
        rep.item(f"{name}, second part: three transforms in a row get the verdicts of the rule",
                 not any(v["wrong verdicts"] for v in more.values()),
                 f"{len(more)} histories and kinds of output, 1024 pairs of the outputs before and hit in each")
        rep.equal(f"{name}, second part: cycles between two begins, from the outputs drawn again", [
            (f"{q['before']} before, {q['output']}", more[q["before"], q["output"]]["cycles"], int(q["cycles"]))
            for q in neighbours if q["circuit"] == name])


WHAT = ("stored bit", "clock gate", "gate output")


def section_repeated(rep, h):
    rep.say("D. single upsets again, one by one, in Icarus Verilog")
    for name, r in h.items():
        first, second = ([q for q in r["repeated"] if (len(q[0]) > 2) == part] for part in (False, True))
        for title, cases in (("every upset", first), ("the cases of the second part", second)):
            count = Counter(q[1] for q in cases)
            bad = [f"{', '.join(label)}, {WHAT[what]} {place} in cycle {cycle}: mine {mine[:3]}, Icarus {theirs[:3]}"
                   for label, what, place, cycle, _, mine, theirs in cases if mine != theirs]
            rep.item(f"{name}: all verdicts of {title} are the same, cycle by cycle", cases and not bad,
                     f"{len(cases)} upsets (" + ", ".join(f"{count[k]} {WHAT[k]}" for k in range(3))
                     + (f"), {sum(len(q[0]) == 2 for q in cases)} of them harmful ones of the run" if cases is first else ")")
                     + f", {len(bad)} differ" + "".join("; " + b for b in bad[:3]))
        for label in dict.fromkeys(q[0][0] for q in second):
            q = next(q for q in second if q[0][0] == label)
            begins = q[4]
            rep.say(f"      {label}: {q[0][3]} in cycle {q[3] - begins[1]} after the begin; verdicts in Icarus (transform, cycle, "
                    "verdict): " + ", ".join(in_words(name, v, begins) for v in q[-1]))


def in_words(name, v, begins):
    """A verdict of Icarus: by the last transform that has begun, with the cycle after its begin."""
    j = max(k for k, b in enumerate(begins) if v[0] >= b)
    two = CIRCUITS[name][2] == 4 and v[4]
    repair = v[5:] if two else v[5:7] if CIRCUITS[name][2] == 4 else v[4:]
    return f"({('before', 'hit', 'after')[j]}, {v[0] - begins[j]}, " + (
        "clean" if v[1] else f"repair {' '.join(map(str, repair))}" if v[2] else "rejected") + ")"


# ---------------------------------------------------------------- E, F: the run's own upsets and my samples against the tables
def row_of(rows, name, output, upset):
    return next(r for r in rows if (r["circuit"], r["output"], r["upset"]) == (name, output, upset))


def section_same(rep, h, rows, registers):
    """The upsets of the run again: every count has to be the same."""
    rep.say("E. the upsets of the first part again, with the outputs of the run, in my simulator")
    for name, r in h.items():
        for output, k in r["kinds"].items():
            if "run" not in k:
                continue
            q, row = k["run"], row_of(rows, name, output, UPSETS[0])
            mine = columns_of(q["both"], q["not_two"])
            if q["every"]:
                rep.equal(f"{name}, {output}, {UPSETS[0]}: all {len(q['element'])} upsets, every column that counts them",
                          [(c, v, int(row[c])) for c, v in mine.items()] + [("upsets", len(q["element"]), int(row["upsets"]))])
            else:
                left = {c: int(row[c]) - v for c, v in mine.items()}
                rep.item(f"{name}, {output}, {UPSETS[0]}: {len(q['element'])} upsets of the registers {', '.join(MOST)}",
                         mine[OUTCOMES[PASSED]] == int(row[OUTCOMES[PASSED]]) and min(left.values()) >= 0,
                         f"wrong output passed as clean {mine[OUTCOMES[PASSED]]}, table {row[OUTCOMES[PASSED]]}; harmful "
                         f"{mine['harmful']} of the {row['harmful']} of all registers; no count above that of the table")
            if "gates" in q:
                gates = row_of(rows, name, output, UPSETS[1])
                rep.equal(f"{name}, {output}, {UPSETS[1]}: all {RUN_BATCHES * RUN_BATCH} upsets, every column that counts them",
                          [(c, v, int(gates[c])) for c, v in q["gates"].items()])
        pairs, some = [], False
        for output, k in r["kinds"].items():
            if "run" in k:
                q = k["run"]
                names = np.array(r["order"] + ["clock gate"] * r["clock gates"])[q["element"]]
                harm = Counter(names[np.isin(q["both"][0], HARMFUL)].tolist())
                table = {t["register"]: int(t["harmful_upsets"]) for t in registers if (t["circuit"], t["output"]) == (name, output)}
                some |= not q["every"]
                pairs += [(f"{output}, {g}", harm[g], table.get(g, 0)) for g in sorted(set(names.tolist()))]
        if pairs:
            rep.equal(f"{name}: registers.csv, harmful upsets of every register" + (" that I repeat" if some else " and clock gate"), pairs)


def section_shares(rep, h, rows):
    rep.say("F. my own samples, with outputs of mine, against the shares of the tables")
    count = len(columns_of(np.zeros((2, 1), dtype=np.int8), np.zeros(1)))
    tail = LEVEL / 2 / (len(h) * len(OUTPUTS) * len(UPSETS) * count)
    for name, r in h.items():
        for output, k in r["kinds"].items():
            for upset in UPSETS:
                row, chosen = row_of(rows, name, output, upset), slice(0, k["stored"]) if upset == UPSETS[0] else k["kinds"] == GATE
                mine, n, total = columns_of(k["both"][:, chosen], k["not_two"][chosen]), len(k["kinds"][chosen]), int(row["upsets"])
                bad = [f"{c}: mine {v} of {n} ({v / n:.5f}), table {row[c]} of {total} ({int(row[c]) / total:.5f})"
                       for c, v in mine.items() if not meet(v, n, int(row[c]), total, tail)]
                lo, hi = exact_interval(mine["harmful"], n)
                shown = [f"{title} {sum(mine[c] for c in of) / n:.4f} / {sum(int(row[c]) for c in of) / total:.4f}" for title, of in (
                    ("same verdict", OUTCOMES[:2]), ("rejected", OUTCOMES[2:4]), ("no verdict", OUTCOMES[8:]),
                    ("next harmful", ["next_transform_harmful"]), ("not two", ["not_two_verdicts"]))]
                rep.item(f"{name}, {output}, {upset}", not bad,
                         f"harmful {mine['harmful']} of {n} ({lo:.5f} to {hi:.5f}), table {float(row['harmful_share']):.5f}; mine / table: "
                         + ", ".join(shown) + f"; {len(mine)} columns, {len(bad)} apart" + "".join("; " + b for b in bad[:4]))


def section_registers(rep, h, rows, registers):
    tail = LEVEL / 2 / sum((len(r["registers"]) + 1) * len(OUTPUTS) for r in h.values())
    for name, r in h.items():
        bad, seen, harm = [], 0, 0
        for output, k in r["kinds"].items():
            table = {t["register"]: int(t["harmful_upsets"]) for t in registers if (t["circuit"], t["output"]) == (name, output)}
            row = row_of(rows, name, output, UPSETS[0])
            harmful, stored, cycles = np.isin(k["both"][0], HARMFUL), k["kinds"] == STORED, int(row["cycles"])
            names = np.where(stored, np.array(r["order"])[np.where(stored, k["place"], 0)], "")
            sets = [(g, names == g, table.get(g, 0), width * cycles) for g, width in r["registers"].items()]
            # what the registers leave of the harmful upsets belongs to the two clock gates
            sets.append(("clock gates", k["kinds"] == LATCH, int(row["harmful"]) - sum(table.values()), r["clock gates"] * cycles))
            for g, at, theirs, total in sets:
                n, hit = int(at.sum()), int(harmful[at].sum())
                seen, harm = seen + (hit > 0), harm + hit
                if not 0 <= theirs <= total or n and not meet(hit, n, theirs, total, tail):
                    bad.append(f"{output}, {g}: mine {hit} of {n}, table {theirs} of {total}")
        rep.item(f"{name}: harmful share of every register and of the clock gates, for every kind of output", not bad,
                 f"{len(r['registers'])} registers; {harm} harmful upsets of mine in {seen} pairs of a register and a kind of output; "
                 f"{len(bad)} apart" + "".join("; " + b for b in bad[:4]))


# ---------------------------------------------------------------- G. the second part
THREE_COUNTS = ("harmful", "next_right_output_changed", "no_verdict_any_more")


def section_second(rep, h, T):
    """The upsets of the second part again: every count of its three tables has to be the same."""
    rep.say("G. the upsets of the second part again, with the outputs of the run, in my simulator")
    for name, r in h.items():
        for history, before in enumerate(BEFORE):
            pairs, most, bad = [], [], 0
            for output in OUTPUTS:
                q = r["second"][history, output]
                row = next(t for t in T["neighbours"] if (t["circuit"], t["before"], t["output"]) == (name, before, output))
                if q["every"]:
                    pairs += [(f"{output}, {c}", v, int(row[c])) for c, v in (*q["columns"].items(), ("upsets", q["upsets"]))]
                else:
                    most.append(f"{output}: {q['upsets']} upsets, harmful {q['columns']['harmful']} of {row['harmful']}, next right output "
                                f"changed {q['columns']['next_right_output_changed']} of {row['next_right_output_changed']}")
                    bad += any(v > int(row[c]) for c, v in q["columns"].items())
                    pairs.append((f"{output}, {OUTCOMES[PASSED]}", q["columns"][OUTCOMES[PASSED]], int(row[OUTCOMES[PASSED]])))
            rep.equal(f"{name}, {before} before: every column that counts upsets, " + (
                "all upsets" if not most else "all upsets of a right output"), pairs)
            if most:
                rep.item(f"{name}, {before} before: the upsets of the registers {', '.join(MOST)}, no count above that of all", not bad,
                         "; ".join(most))
        for table, key, mine in (("neighbours_registers", "register", "registers"), ("neighbours_bits", "stored_bit", "bits")):
            pairs = []
            for (history, output), q in r["second"].items():
                theirs = {t[key]: tuple(int(t[c]) for c in THREE_COUNTS) for t in T[table]
                          if (t["circuit"], t["before"], t["output"]) == (name, BEFORE[history], output)}
                if not q["every"]:
                    theirs = {g: v for g, v in theirs.items() if re.sub(r"\[\d+\]$", "", g) in MOST}
                pairs += [(f"{BEFORE[history]} before, {output}, {g}", q[mine].get(g, (0, 0, 0)), theirs.get(g, (0, 0, 0)))
                          for g in sorted({*q[mine], *theirs})]
            rep.equal(f"{name}: {table}.csv, harmful, next right output changed and no verdict any more", pairs)


# ---------------------------------------------------------------- H. columns that follow from others
def section_columns(rep, h, rows, registers, T):
    rep.say("H. sums, shares and intervals of the tables")
    counts, sums, intervals = [], [], []
    for r in rows:
        label = f"{r['circuit']}, {r['output']}, {r['upset']}"
        v = {k: int(t) for k, t in r.items() if re.fullmatch(r"\d+", t)}
        counts.append((label, v["elements"] * v["cycles"] if r["upset"] == UPSETS[0] else RUN_BATCHES * RUN_BATCH, v["upsets"]))
        sums += [(f"{label}, all outcomes", sum(v[c] for c in OUTCOMES), v["upsets"]),
                 (f"{label}, harmful", sum(v[OUTCOMES[k]] for k in HARMFUL), v["harmful"])]
        # an outcome that this kind of output cannot have
        want = {0: CLEAN, 1: CORRECTED}.get(OUTPUTS[r["output"]], REJECTED)
        if OUTPUTS[r["output"]] == 2 and CIRCUITS[r["circuit"]][2] == 4:
            want = CORRECTED
        never = {CLEAN: (NOT_REPAIRED, FALSE_REPAIR, WRONG_REPAIR, PASSED), CORRECTED: (ALARM, FALSE_REPAIR, CHANGED),
                 REJECTED: (ALARM, NOT_REPAIRED, CHANGED, WRONG_REPAIR)}[want]
        sums += [(f"{label}, {OUTCOMES[k]}", 0, v[OUTCOMES[k]]) for k in never]
        lo, hi = exact_interval(v["harmful"], v["upsets"])
        share = v["harmful"] / v["upsets"]
        intervals += [(f"{label}, {c}", f"{x:.5f}", r[c]) for c, x in (("harmful_share", share), ("lo", lo), ("hi", hi))]
    rep.equal("upsets.csv: upsets = elements times cycles for the stored bits, 4 times 131072 for the gate outputs", counts)
    rep.equal("upsets.csv: outcomes and harmful ones add up, and none is there that its output cannot have", sums)
    rep.equal("upsets.csv: harmful share with the exact interval (95 %, for a count of 0 one-sided)", intervals)
    pairs, cycles = [], {(r["circuit"], r["output"]): int(r["cycles"]) for r in rows if r["upset"] == UPSETS[0]}
    for r in registers:
        label, width = f"{r['circuit']}, {r['output']}, {r['register']}", int(r["bits"])
        if r["circuit"] in h:
            pairs.append((f"{label}, bits", h[r["circuit"]]["registers"].get(r["register"], 0), width))
        share = int(r["harmful_upsets"]) / (width * cycles[r["circuit"], r["output"]])
        pairs.append((f"{label}, share", f"{share:.4f}", r["share_of_its_upsets"]))
    rep.equal("registers.csv: bits of every register, and its share of the bits times the cycles", pairs)
    twice = [k for k, n in Counter((r["circuit"], r["output"], r["register"]) for r in registers).items() if n > 1]
    rep.item("registers.csv: no register twice, none without harm", not twice and all(int(r["harmful_upsets"]) > 0 for r in registers),
             f"{len(registers)} rows")
    pairs, shares, bits = [], [], []
    for r in T["neighbours"]:
        case = (r["circuit"], r["before"], r["output"])
        label, v = ", ".join(case), {k: int(t) for k, t in r.items() if re.fullmatch(r"\d+", t)}
        elements = next(int(q["elements"]) for q in rows if q["circuit"] == r["circuit"] and q["upset"] == UPSETS[0])
        pairs += [(f"{label}, upsets", elements * v["cycles"], v["upsets"]),
                  (f"{label}, outcomes", sum(v[c] for c in OUTCOMES), v["upsets"]),
                  (f"{label}, harmful", sum(v[OUTCOMES[k]] for k in HARMFUL), v["harmful"]),
                  (f"{label}, either", True, max(v["harmful"], v["next_right_output_changed"]) <= v["harmful_in_either"]
                   <= v["harmful"] + v["next_right_output_changed"])]
        shares.append((f"{label}, share", f"{v['harmful_in_either'] / v['upsets']:.5f}", r["share"]))
        for c in THREE_COUNTS:
            for table in ("neighbours_registers", "neighbours_bits"):
                of_case = [q for q in T[table] if (q["circuit"], q["before"], q["output"]) == case]
                bits.append((f"{label}, {table}, {c}", sum(int(q[c]) for q in of_case), v[c]))
    rep.equal("neighbours.csv: upsets = elements times cycles, outcomes, harmful ones, and those in either transform", pairs)
    rep.equal("neighbours.csv: share of the harmful ones in either transform", shares)
    rep.equal("neighbours_registers.csv and neighbours_bits.csv add up to the rows of neighbours.csv", bits)


# ---------------------------------------------------------------- I, J. the gates and the causes
def section_gates(rep, h, rows, config):
    rep.say("I. the gates")
    g1 = all(int(r[OUTCOMES[PASSED]]) == 0 for r in rows if r["output"] == "no error")
    r0 = not any(k["wrong verdicts"] or k["undisturbed wrong"] for c in h.values() for k in c["kinds"].values())
    said = [v for k, v in config["gates"].items() if k.startswith("G1")]
    rep.item("G1: no right output counts as a wrong one passed as clean (by definition), as config.json says", g1 and said == [True],
             f"{sum(r['output'] == 'no error' for r in rows)} rows, config.json {said}")
    rep.item("R0 holds in my simulations", r0)
    return g1 and r0


def repairs_in(c, seen):
    """The repairs of one error among these verdicts: (cycle, place, value)."""
    refs = CIRCUITS[c][2]
    return [(v[0], v[5 if refs == 4 else 4], v[6 if refs == 4 else 5]) for v in seen if v[2] == 1 and not (refs == 4 and v[4])]


def section_causes(rep, h, rows):
    """What the harmful upsets of the run have in common; the Record names these causes."""
    rep.say("J. the causes of the harm, from the upsets of the run")
    facts = {}
    for name, r in h.items():
        n = CIRCUITS[name][1]
        if "run" not in r["kinds"]["no error"]:
            continue
        facts[name] = f = {}
        right = r["kinds"]["no error"]["run"]
        f["right"] = Counter(v[0] for v in right["harmful"])
        early = [all(p == n - 1 and value == (-y0) % Q for _, p, value in repairs_in(name, seen)[:1]) and len(repairs_in(name, seen)) == 1
                 for _, _, _, _, seen, _, y0 in right["harmful"]]
        cycles = [v[1] for v in right["harmful"]]
        ones = [k for k in f["right"] if k == "u_stream.count[0]"]
        f["early"] = all(early) and set(f["right"]) == {"u_stream.count[0]", "u_stream.full"} and f["right"]["u_stream.full"] == 1
        rep.item(f"{name}: a right output is repaired after upsets of the lowest bit of the counter and of the flag that all coefficients "
                 f"are in; the repair is that of an error -y_0 at output {n - 1}", ones and f["early"],
                 ", ".join(f"{k} {v}" for k, v in f["right"].items()) + f"; upset in cycles {min(cycles)} to {max(cycles)}, "
                 f"{sum(early)} of {len(early)} with this repair")
        reset = right["reset"]
        f["reset"] = reset["changed"]
        theirs = int(row_of(rows, name, "no error", UPSETS[1])[OUTCOMES[CHANGED]])
        rep.item(f"{name}: right outputs that a gate output changes in the first span: the cells that take the reset",
                 len(reset["changed"]) == theirs,
                 f"{len(reset['changed'])} of {reset['upsets']} upsets of {reset['cells']} cells, table {theirs}"
                 + "".join(f"; {cell} in cycle {t}, repair (cycle, output, value) {repairs_in(name, seen)}, y_0 = {y0}"
                           for cell, t, seen, y0 in reset["changed"]))
        passed, times, of_state, of_flag, second = {}, [], set(), set(), Counter()
        for output, k in r["kinds"].items():
            if OUTPUTS[output] == 0:
                continue
            bad = [v for v in k["run"]["harmful"] if v[2] == PASSED]
            passed[output] = Counter(v[0] for v in bad)
            times += [v[1] for v in bad if v[0] != "u_stream.full"]
            of_state |= {v[4][0][0] for v in bad if v[0] != "u_stream.full"}
            of_flag |= {(v[1], v[4][0][0]) for v in bad if v[0] == "u_stream.full"}
        for k in r["kinds"].values():
            second += Counter(OUTCOMES[v[3]] for v in k["run"]["harmful"] if v[3] in HARMFUL)
        sets = {tuple(sorted(v.items())) for v in passed.values()}
        state = [b for b in next(iter(passed.values())) if b != "u_stream.full"]
        ends = (min(times, default=-1), max(times, default=-1))
        f["passed"] = (len(sets) == 1 and len(state) == 1 and state[0].startswith("u_decide.st") and of_state == {n + 2}
                       and of_flag == {(0, 2)} and ends == (0, n + 1) and next(iter(passed.values()))["u_stream.full"] == 1)
        rep.item(f"{name}: a wrong output passes after an upset of one bit of the state, in every cycle until the decision starts, with "
                 f"the verdict in cycle {n + 2}, one before the earliest right one; or of that flag at the begin, at once", f["passed"],
                 "; ".join(f"{o}: " + ", ".join(f"{b} {m}" for b, m in v.items()) for o, v in passed.items())
                 + f"; upsets of the state in cycles {ends[0]} to {ends[1]}, verdicts in {sorted(of_state)}; of the flag (upset, "
                 f"verdict) {sorted(of_flag)}")
        f["second"] = second
        rep.say("      harm in the next transform, of the upsets that I repeat: " + ", ".join(f"{k} {v}" for k, v in second.items()))
        first = [(output, v) for output, k in r["kinds"].items() for v in k["run"]["harmful"] if v[2] in HARMFUL]
        f["harm"] = len(first)
        f["before the last coefficient"] = sum(v[4][0][0] <= n for _, v in first)
        f["too early"] = sum(v[4][0][0] < n + 3 for _, v in first)
        t0 = [v for o, v in first if v[0].startswith("u_decide.t0") and o == "one wrong coefficient"]
        repaired = [repairs_in(name, v[4])[:1] for v in t0]
        f["t0"] = len(t0) > 0 and all(q and q[0][2] != v[5][3] for q, v in zip(repaired, t0))
        at_place = sum(bool(q) and q[0][1] == v[5][2] for q, v in zip(repaired, t0))
        rep.say(f"      harm in the first transform with a verdict before the last coefficient {f['before the last coefficient']}, before "
                f"the earliest right verdict {f['too early']}, of {f['harm']}; one error, u_decide.t0: {len(t0)} wrong repairs, {at_place} "
                f"at the right place, all with a wrong value: {f['t0']}")
    return facts


def section_history(rep, h):
    """What the harmful upsets of the second part have in common: which stored bits bring back what."""
    facts = {}
    for name, r in h.items():
        n, f = CIRCUITS[name][1], facts.setdefault(name, {})
        what = {k: q["what"] for k, q in r["second"].items()}

        def of(histories, outputs, bit, first=None, after=None):
            """(number, of them the old verdict or repair, of them before a right verdict can come) of these cases."""
            hits = [(k, m) for (history, output), q in what.items() if history in histories and output in outputs
                    for k, m in q.items() if k[0].startswith(bit) and (first is None or k[1] in first)
                    and (after is None or k[2] == after)]
            return tuple(sum(m for k, m in hits if test(k)) for test in (lambda k: True, lambda k: k[3].startswith("old"), lambda k: k[4]))
        right, one, *_ = OUTPUTS
        wrong = [o for o in OUTPUTS if o != right]
        f["valid, repair"] = of((1,), (right,), "u_decide.valid", (CHANGED,))
        f["valid, wrong"] = of((1,), wrong, "u_decide.valid", HARMFUL)
        f["valid, clean"] = of((0,), wrong, "u_decide.valid", (PASSED,))
        f["state"] = of((1,), (right,), "u_decide.st", (CHANGED,))
        f["state bits"] = sorted({k[0] for k in what[1, right] if k[0].startswith("u_decide.st") and k[1] == CHANGED})
        rep.item(f"{name}: the flag `valid`, flipped before the decision starts, gives the verdict of the output before", f["valid, repair"]
                 == (n + 2,) * 3 and f["valid, clean"] == (3 * (n + 2),) * 3,
                 f"(number, the old verdict, before a right one can come) after a repair, right output {f['valid, repair']}, wrong ones "
                 f"{f['valid, wrong']}; after a right output, wrong ones pass as clean {f['valid, clean']}")
        f["state again"] = sum(m for k, m in what[1, right].items() if k[0].startswith("u_decide.st") and k[1] == CHANGED and k[5])
        rep.item(f"{name}: one bit of the state brings the old repair back to a right output, in the cycle before its verdict and in that "
                 "of its verdict", f["state"] == (n + 2,) * 3 and len(f["state bits"]) == 1 and f["state again"] == n + 2,
                 f"{', '.join(f['state bits'])}: {f['state']}, {f['state again']} of them given twice")
        idle = {k: q["bits"].get("u_decide.idle", (0, 0, 0))[2] for k, q in r["second"].items()}
        f["idle"], f["idle of all"] = idle, {k: q["columns"]["no_verdict_any_more"] for k, q in r["second"].items()}
        rep.item(f"{name}: the flip-flop `idle`, flipped before the decision starts, leaves the circuit without a verdict",
                 min(idle.values()) >= n + 2, "; ".join(
                     f"{BEFORE[k[0]]} before, {k[1]}: {v}" + (f" of {f['idle of all'][k]}" if r["second"][k]["every"] else "")
                     for k, v in idle.items()))
        if CIRCUITS[name][2] == 4:
            f["two"] = {BEFORE[k]: of((k,), (one,), "u_decide.two", (WRONG_REPAIR,)) for k in range(3)}
            rep.item(f"{name}: the flag of two repairs brings back the second repair of the output before", f["two"]["repaired"][0] > 0
                     and f["two"]["repaired"][0] == f["two"]["repaired"][1] and f["two"]["right"][0] == f["two"]["rejected"][0] == 0,
                     "; ".join(f"{k} before: {v[0]} wrong repairs, {v[1]} with the old second one" for k, v in f["two"].items()))
            f["one place"] = sum(q["one place"] for q in r["second"].values())
            rep.say(f"      verdicts that name one output twice and count as the same since the two values add up to the right one: "
                    f"{f['one place']}; the buffer of E26.1 would apply the first alone")
        f["what"] = what
        guarded = Counter()
        for q in r["second"].values():
            guarded.update(q["guarded"])
        rep.item(f"{name}: no harm is left of the upsets of {', '.join(PARITY)}, each taken as noticed in its cycle, with the "
                 "checker reset in the next one",
                 guarded["upsets"] and not guarded["left"], f"{guarded['upsets']} harmful upsets simulated again with the reset, "
                 f"{guarded['left']} left; in {guarded['at_once']} the wrong verdict stands in the cycle of the upset itself; "
                 f"{guarded['given']} came after the right verdict of their transform and would harm the next one alone")
        rep.item(f"{name}: every flip of `idle` while a transform is read leaves no state set and no verdict for good",
                 all(q["silent"] for q in r["second"].values()), f"{sum(q['silent'] for q in r['second'].values())} of {len(what)} cases")
        a, b, d = called_back({name: f})[name]
        rep.say(f"      a rejection of verdicts that come too early misses {a[1]} of {a[0]} old repairs given to the output that is hit, "
                f"{b[1]} of {b[0]} repairs given once more to the right output after it, {d[1]} of {d[0]} wrong outputs passed as clean")
        f["early"] = {k: tuple(sum(m for q, m in v.items() if q[1] in HARMFUL and test(q)) for test in (
            lambda q: q[4], lambda q: q[5], lambda q: True)) for k, v in what.items()}
        rep.say("      harmful verdicts of the transform that is hit that come before a right one can (of them given once more when it "
                "can): " + "; ".join(f"{BEFORE[k[0]]} before, {k[1]}: {a} ({b}) of {total}"
                                     for k, (a, b, total) in f["early"].items() if total))
    return facts


# ---------------------------------------------------------------- K. the Record
def joined(text):
    """One line, no bold marks, the digit groups of a number joined."""
    text = re.sub(r"\s+", " ", text.replace("**", ""))
    return re.sub(r"(?<![\d._])\d{1,3}(?: \d{3})+(?!\d)", lambda m: m.group(0).replace(" ", ""), text)


def fits(text, value):
    """The printed number is my value rounded to the digits it shows."""
    if not re.fullmatch(NUM, text):
        return False
    unit = 10.0 ** -len(text.partition(".")[2])
    return abs(float(text) - float(value)) <= 0.5 * unit * (1 + 1e-9)


def faults(tokens, mine):
    if len(tokens) != len(mine):
        return [f"'{' '.join(tokens)}' against {len(mine)} values"]
    return [f"{t} against {v:.6g}" for t, v in zip(tokens, mine) if not fits(t, v)]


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


def numbers(row):
    """What the Record says of a row of upsets.csv, in the order of its columns."""
    n, v = int(row["upsets"]), {k: int(row[k]) for k in (*OUTCOMES, "harmful", "next_transform_harmful")}

    def of(*kinds):
        return sum(v[OUTCOMES[k]] for k in kinds)
    return {"upsets": n, "verdict as without": 100 * of(SAME, SHIFTED) / n, "rejected": 100 * of(ALARM, NOT_REPAIRED) / n,
            "no verdict": 100 * of(NONE) / n, "repaired wrongly": of(FALSE_REPAIR, CHANGED, WRONG_REPAIR),
            "wrong passed as clean": of(PASSED), "harm in the next transform": v["next_transform_harmful"],
            "harm, share of the upsets": 100 * (v["harmful"] + v["next_transform_harmful"]) / n}


SHORT_NAMES = dict(zip(CIRCUITS, ("three references, 256 points", "four references, 256 points", "three references, 16 points",
                                  "four references, 16 points")))
SHORT_OUTPUTS = dict(zip(OUTPUTS, ("right", "one error", "two", "eight")))

def share_of(row):
    return 100 * int(row["harmful_in_either"]) / int(row["upsets"])


def second_table(T):
    """The third table of the Record: header, and for every row its labels and the values of each cell."""
    header = ["circuit", "output before", "harm, right output hit", "one error", "two", "eight", "right outputs changed (hit; next)",
              "wrong passed as clean, each kind", "no verdict any more, right output hit"]
    rows = []
    for circuit in CIRCUITS:
        for before in BEFORE:
            q = {r["output"]: r for r in T["neighbours"] if (r["circuit"], r["before"]) == (circuit, before)}
            right, *wrong = (q[o] for o in OUTPUTS)
            passed = {int(r[OUTCOMES[PASSED]]) for r in wrong}
            changed = [int(right[OUTCOMES[CHANGED]]), int(right["next_right_output_changed"])]
            rows.append(([SHORT_NAMES[circuit], before], [
                *([share_of(q[o])] for o in OUTPUTS), changed, sorted(passed), [int(right["no_verdict_any_more"])]]))
    return header, rows


def called_back(more):
    """For every circuit: (number, of them too late for the rule on early verdicts) of the old repairs given to the
    output that is hit, of repairs given to the right output after it although they belong to one before, and of the
    wrong outputs passed as clean."""
    out = {}
    for name, f in more.items():
        hit, after, clean = [0, 0], [0, 0], [0, 0]
        for q in f["what"].values():
            for (_, first, _, whose, early, _), m in q.items():
                kind = clean if first == PASSED else hit if first in HARMFUL and whose == "old verdict" else after if (
                    first not in HARMFUL and whose in ("old verdict", "repair of the one that was hit")) else None
                if kind is not None:
                    kind[0] += m
                    kind[1] += m * (not early)
        out[name] = tuple(hit), tuple(after), tuple(clean)
    return out


def definition_of_valid(h):
    """Harmful upsets of the flag `valid` in the second part: all, and those whose verdict comes with the last coefficient
    or after it, which would be left if the span of a transform started there."""
    cases = [q for r in h.values() for q in r["second"].values()]
    return (sum(m for q in cases for k, m in q["what"].items() if k[0] == "u_decide.valid" and k[1] in HARMFUL),
            sum(q["valid from the last coefficient on"] for q in cases))


def record_statements(logs, T, h, facts, more, gates):
    """The sentences of the Record with {} for every number: (label, sentence, my values, whether it holds, why). Of
    two sentences with one label the Record has either."""
    rows, registers, second = T["upsets"], T["registers"], T["neighbours"]
    v = {(r["circuit"], r["output"], r["upset"]): numbers(r) for r in rows}
    stored, gate = ({k[:2]: q for k, q in v.items() if k[2] == upset} for upset in UPSETS)
    right, one, two, eight = OUTPUTS
    harm, share, clean = "repaired wrongly", "harm, share of the upsets", "wrong passed as clean"
    next_harm = "harm in the next transform"
    n, ffs, cs = {c: CIRCUITS[c][1] for c in CIRCUITS}, [h[c]["flip-flops"] for c in CIRCUITS], list(CIRCUITS)
    of_all = list(facts.values())
    clock = []                                                      # first line, first end and, after a second start, last end
    for log in logs:
        lines = log.read_text().splitlines()
        done = [v for v in lines if v.endswith("] done")]
        clock += [re.match(r"\[\d+-\d+-\d+ (\d+):(\d+)", v).groups() for v in dict.fromkeys((lines[0], done[0], done[-1]))]

    def ends(values):
        values = list(values)
        return [min(values), max(values)]
    pulses = [gate[c, right][harm] + gate[c, right][next_harm] for c in cs]
    calm, repaired = ([share_of(r) for r in second if r["output"] == right and (r["before"] == "repaired") == k] for k in (False, True))
    calm += [stored[c, right][share] for c in cs]
    rejected = [stored[c, right]["rejected"] for c in cs] + [
        100 * int(r[OUTCOMES[ALARM]]) / int(r["upsets"]) for r in second if r["output"] == right]
    silent = [stored[k]["no verdict"] for k in stored] + [100 * int(r[OUTCOMES[NONE]]) / int(r["upsets"]) for r in second]
    with_one = [stored[c, one][share] for c in cs] + [share_of(r) for r in second if r["output"] == one]
    passes = {(c, "reset"): {q[clean] for (d, o), q in stored.items() if d == c and o != right} for c in cs}
    for b in BEFORE:
        passes.update({(c, b): {int(r[OUTCOMES[PASSED]]) for r in second if (r["circuit"], r["before"]) == (c, b) and r["output"] != right}
                       for c in cs})
    same = all(passes[c, "reset"] == {n[c] + 3} and passes[c, "right"] == {2 * n[c] + 5} and passes[c, "repaired"] == passes[c, "rejected"]
               == {0} for c in cs) and all(q[clean] == 0 for q in gate.values())
    cycles = {(r["circuit"], r["before"], r["output"]): int(r["cycles"]) for r in second}
    t0 = [100 * float(r["share_of_its_upsets"]) for r in registers if (r["register"], r["output"]) == ("u_decide.t0", one)] + [
        100 * int(r["harmful"]) / (int(r["bits"]) * cycles[r["circuit"], r["before"], one])
        for r in T["neighbours_registers"] if (r["register"], r["output"]) == ("u_decide.t0", one)]

    def carried(names):
        """Percent of the harm of the second part, both transforms, by these registers, for every circuit."""
        return [100 * sum(int(r["harmful"]) + int(r["next_right_output_changed"]) for r in T["neighbours_registers"]
                          if r["circuit"] == c and r["register"] in names)
                / sum(int(r["harmful"]) + int(r["next_right_output_changed"]) for r in second if r["circuit"] == c) for c in cs]
    weak = [sum(w for g, w in h[c]["registers"].items() if g in PARITY) for c in cs]
    guarded = Counter()
    for c in cs:
        for q in h[c]["second"].values():
            guarded.update(q["guarded"])
    # the same number from the tables: harm in the one that is hit and in the next one, less the upsets with both
    of_these = [r for r in T["neighbours_registers"] if r["register"] in PARITY]
    in_hit, in_next = (sum(int(r[k]) for r in of_these) for k in ("harmful", "next_right_output_changed"))
    in_both = sum(int(r["harmful"]) + int(r["next_right_output_changed"]) - int(r["harmful_in_either"]) for r in second)
    parity = (not guarded["left"] and guarded["at_once"] > 0 and in_hit + in_next - in_both <= guarded["upsets"] <= in_hit + in_next)
    parity_why = (f"{guarded['left']} left of {guarded['upsets']} (tables: {in_hit} in the one that is hit, {in_next} in the next one, "
                  f"{in_both} in both); {guarded['at_once']} would be left if the parity counted only from the next cycle on")
    back = called_back(more)
    first_part = {(c, o): stored[c, o][next_harm] for c in cs for o in OUTPUTS}
    after = {(c, o): [int(r["next_right_output_changed"]) for r in second if (r["circuit"], r["output"]) == (c, o)]
             for c in cs for o in OUTPUTS}
    with_repair = [(c, o) for c in cs for o in ((one, two) if CIRCUITS[c][2] == 4 else (one,))]
    larger = {k: min(after[k]) > first_part[k] for k in after if k[1] != right}
    valid_left = max(h[c]["second"][1, right]["valid from the last coefficient on"] for c in cs)
    state_after, state_after_three = ([sum(m for k, m in more[c]["what"][1, right].items() if k[0] in more[c]["state bits"]
                                           and k[1] not in HARMFUL and k[3] == "old verdict") for c in cs if CIRCUITS[c][2] == refs]
                                      for refs in (4, 3))
    lower = [(c, o, b) for c in cs for o in OUTPUTS for b in BEFORE if share_of(next(
        r for r in second if (r["circuit"], r["output"], r["before"]) == (c, o, b))) < stored[c, o][share] - 1e-9]
    needs = "it needs begins so far apart that no verdict of the transform before is still due, {} cycles after it here. Neither is built."
    early_half = "a transform with a verdict before the third cycle after its last coefficient"
    return [
        ("the run", "(first part {}:{} to {}:{}, second part {}:{} to {}:{} JST, its test R0 repeated with the clock gates until {}:{}): "
         "tables",
         [int(t) for pair in clock for t in pair], True, ""),
        ("numbers of upsets, gates",
         "; {} upsets of stored bits and clock gates and {} of gate outputs in the first part, {} of stored bits and clock gates in the "
         "second. R0 PASS in both parts; G1 PASS, by definition.",
         [*(sum(q["upsets"] for q in t.values()) for t in (stored, gate)), sum(int(r["upsets"]) for r in second)], gates, ""),
        ("most upsets", "Most upsets change nothing or cost a computation again; a few do harm.", [],
         all(q[share] < 5 for q in v.values()) and max(with_one) < 5, ""),
        ("what the columns are",
         "First part, from the reset and with the same output twice, stored bits (repaired wrongly: a right output, a rejected one or "
         "the wrong place or value; the harm in the next transform is a repair that comes in its span):", [],
         not any(f["second"].get(OUTCOMES[PASSED]) for f in of_all), ""),
        ("before and after",
         "The transforms before and after matter (second part, stored bits; a right output comes after the one that is hit; the share "
         "of the upsets with harm in either of the two):", [], all(repaired[k] > calm[2 * k] for k in range(len(cs))), ""),
        ("harm in the next one",
         "With a right output next, the harm in the transform after the one that is hit is larger than in the first part, where a late "
         "repair of one output was the right verdict for the same output again.", [], all(larger.values()),
         "; ".join(f"{SHORT_NAMES[c]}, {SHORT_OUTPUTS[o]}: {first_part[c, o]} in the first part, {after[c, o]} in the second"
                   for (c, o), k in larger.items() if not k)),
        ("harm in the next one",
         "With a right output next, the harm in the transform after one that is repaired is larger than in the first part, where a late "
         "repair of one output was the right verdict for the same output again.", [], all(larger[k] for k in with_repair), ""),
        ("right outputs",
         "A right output can be damaged, by a repair that nobody asked for: {} % to {} % of the stored bits after a right or a rejected "
         "output, {} % to {} % after a repaired one, and {} to {} of {} gate outputs.",
         [*ends(calm), *ends(repaired), *ends(pulses), RUN_BATCHES * RUN_BATCH], True, ""),
        ("its causes",
         "The main causes: the lowest bit of the counter of coefficients, flipped while the transform is read, lets the decision start "
         "one coefficient early, and the missing one looks like an error at the output with the highest number ({} or {} upsets, and "
         "one more of the flag that all coefficients are in); and after a repaired output the old repair is still in the registers, and "
         "a flip of the flag `valid`, or of the state bit that gives the repair, delivers it again ({} or {} upsets each;",
         [facts[THREE]["right"]["u_stream.count[0]"], facts[THREE_16]["right"]["u_stream.count[0]"], n[THREE] + 2, n[THREE_16] + 2],
         all(f["early"] for f in of_all) and all(f["valid, repair"] == f["state"] == (n[c] + 2,) * 3 for c, f in more.items()), ""),
        ("the flag `valid`",
         "those of `valid` count here because the verdict comes while the transform is read, and a unit that takes no verdict before "
         "the last coefficient is free of them).", [], valid_left == 0,
         f"{valid_left} of them give their verdict in the cycle of the last coefficient or in the next one, in every circuit"),
        ("the flag `valid`",
         "those of `valid` count here because the verdict comes while the transform is read, and a unit that takes no verdict before "
         "the third cycle after the last coefficient is free of them).", [], all(f["valid, repair"][0] == f["valid, repair"][2]
                                                                             for f in more.values()), ""),
        ("the old repair for the next one",
         "With four references a flip of the same state bit also gives the old repair to the output after the one that is hit ({} "
         "upsets).",
         [max(state_after)], len(set(state_after)) == 1 and not any(state_after_three), f"{state_after}, {state_after_three}"),
        ("rejected right outputs",
         "Between {} % and {} % of the upsets of stored bits reject the right output, over both parts, which costs a computation again.",
         ends(rejected), True, ""),
        ("wrong outputs that pass",
         "A wrong output passes as clean after {} upsets of the stored bits with {} points and {} with {} when the checker comes from "
         "its reset, after {} and {} when a right output came before, the same number for every kind of wrong output, and after none "
         "when a repaired or a rejected one came before or a gate output is hit.",
         [n[THREE] + 3, n[THREE], n[THREE_16] + 3, n[THREE_16], 2 * n[THREE] + 5, 2 * n[THREE_16] + 5], same, f"{passes}"),
        ("which bits let them pass",
         "All but one flip the state bit that gives the verdict clean while the transform is read, or, after a right output, the flag "
         "`valid`, which delivers the old verdict at once.", [], all(f["passed"] for f in of_all)
         and all(f["valid, clean"] == (3 * (n[c] + 2),) * 3 for c, f in more.items()), ""),
        ("when they pass",
         "The decision unit has no clock while a transform is read, so the flipped bit of the state waits until the last coefficient is "
         "in, and the verdict comes one cycle before the earliest right one; it needs syndrome registers that hold 0, as after a reset "
         "or a right output (independent check). The last one is the flag that all coefficients are in, flipped at the begin.", [],
         all(f["passed"] for f in of_all) and same, ""),
        ("repairs", "Repairs are the weak moment: with one error {} % to {} % of the stored bits end in harm.", ends(with_one), True, ""),
        ("the value",
         "waits in its register for the whole search for the place; with one error {} % to {} % of its upsets put a wrong value into "
         "the output.", ends(t0), len(t0) == 4 * len(cs) and all(f["t0"] for f in of_all), ""),
        ("few flip-flops",
         "Few flip-flops carry nearly all of it (`neighbours_registers.csv`): `t0`, the state, the flag `valid`, the counter `bit_i` of "
         "the bits of the inverse, the counter of coefficients with its flag, and with four references the two places `root_i` and "
         "`root_j` and the flag `two` are {} of {}, {} of {}, {} of {} and {} of {} flip-flops of the four circuits and carry {} % to "
         "{} % of the harm of the second part, `t0` alone {} % to {} %.",
         [x for pair in zip(weak, ffs) for x in pair] + ends(carried(PARITY)) + ends(carried(("u_decide.t0",))), True, ""),
        ("a parity bit",
         "A parity bit on each of these registers, or a second copy of the single flags, checked in every cycle, whose error rejects "
         "the transform and resets the checker, turns this part of the harm into rejections: of {} harmful upsets of these registers "
         "none is left when the checker is simulated with it, provided that the parity is checked before the verdict of the same cycle "
         "is taken (independent check).", [guarded["upsets"]], False,
         "number, none left and condition are right, but the parity bits are not in the circuit that I simulate: I take every flip as "
         f"noticed and simulate the reset; {parity_why}"),
        ("a parity bit",
         "A parity bit on each of these registers, or a second copy of the single flags, checked in every cycle, whose error rejects "
         "the transform and resets the checker, turns this part of the harm into rejections: of {} harmful upsets of these registers "
         "none is left when each is taken as noticed in its cycle and the checker is simulated with the reset in the next one, provided "
         "that the parity is checked before the verdict of the same cycle is taken (independent check; the parity bits themselves are "
         "not simulated).", [guarded["upsets"]], parity, parity_why),
        ("verdicts that come too early",
         f"Without any change of the checker, the unit that takes the verdicts can reject {early_half}, which catches the "
         "repairs called back from the registers and the verdicts clean that come too early, but not the harm while an error is repaired "
         f"(independent check); {needs}", [AFTER_VERDICT], not any(q[k][1] for q in back.values() for k in range(3)),
         "too late for it: " + "; ".join(
             f"{SHORT_NAMES[c]}, {a[1]} of {a[0]} old repairs given to the output that is hit, {b[1]} of {b[0]} repairs given to the "
             f"right one after it, {d[1]} of {d[0]} wrong outputs passed" for c, (a, b, d) in back.items())),
        ("verdicts that come too early",
         f"Without any change of the checker, the unit that takes the verdicts can reject {early_half}, which catches the "
         "verdicts clean that come too early and the repairs that a flip of `valid` or of the state bit calls back while a transform is "
         "read, but not the harm while a wrong output is decided, where with four references the old repair can come in time, nor the "
         "early start of the decision, nor a repair that is worked out or given once more and changes the right output after it "
         f"(independent check); {needs}", [AFTER_VERDICT],
         not any(q[2][1] for q in back.values())
         and all(f[k][0] == f[k][2] for f in more.values() for k in ("valid, repair", "valid, wrong", "state")), f"{back}"),
        ("no verdict",
         "A verdict may not come: {} % to {} % of the upsets of stored bits leave a transform without a verdict before the last "
         "coefficient of the next one.", ends(silent), True, ""),
        ("no verdict for good",
         "The unit that takes the verdicts has to count a missing one as a rejection, and to reset the checker: {} of the upsets of the "
         "second part leave it without a verdict for good, among them every flip of the flip-flop `idle` while a transform is read, "
         "after which no state is set.", [sum(int(r["no_verdict_any_more"]) for r in second)],
         all(q["silent"] for c in cs for q in h[c]["second"].values()), ""),
        ("what it says",
         "An upset of the check is no error of the array. It does harm in up to {} % of the cases while an error is repaired; when the "
         "output is right, in up to {} % after a right or rejected output and up to {} % after a repaired one.",
         [max(with_one), max(calm), max(repaired)],
         max(with_one) >= max([share_of(r) for r in second] + [q[share] for q in v.values()]), ""),
        ("the gate outputs",
         "The shares of the gate outputs come from the first part alone, from the reset and with the same output twice, and are "
         "therefore lower bounds.", [], not lower, "with the stored bits the share of the second part is below that of the first in "
         f"{len(lower)} of {len(second)} cases: " + "; ".join(
             f"{SHORT_NAMES[c]}, {SHORT_OUTPUTS[o]}, {b} before" for c, o, b in lower)),
        ("the gate outputs",
         "The shares of the gate outputs come from the first part alone, from the reset and with the same output twice; after a "
         "repaired output they can be higher.", [], all(share_of(r) > stored[r["circuit"], r["output"]][share] for r in second
                                              if r["before"] == "repaired"), ""),
        ("how often",
         "How often harm happens in a transform is the share times the rate of upsets in {} to {} flip-flops and some thousand gates "
         "during one transform.", [min(ffs), max(ffs)], True, "")]


def section_record(rep, protocol, statements, T, h):
    """R4: the tables of the Record cell by cell, its sentences from my values, and nothing left over."""
    rep.say("K. the Record (R4)")
    definitions, record = protocol.split("## Record", 1)
    tables = record_tables(record)
    every, rest = definition_of_valid(h)
    rep.item("Definitions: nearly all the harm of the flag `valid` exists only under the rule for the spans", rest < 0.05 * every
             and "nearly all the harm of the flag `valid` exists only under the rule used here" in joined(definitions),
             f"{every} harmful upsets of `valid`; with a span that starts at the last coefficient {rest} of them would be left, 2 in "
             "every case where the flag does harm")
    rep.item("the Record has its three tables", len(tables) == 3, f"{len(tables)} found")
    for upset, (header, body) in zip(UPSETS, tables):
        mine = [([SHORT_NAMES[r["circuit"]], SHORT_OUTPUTS[r["output"]]], numbers(r)) for r in T["upsets"] if r["upset"] == upset]
        known = header == ["circuit", "output", *mine[0][1]] and [r[:2] for r in body] == [k for k, _ in mine]
        bad = [] if known else ["other rows or columns"]
        for row, (label, values) in zip(body, mine):
            bad += [f"{', '.join(label)}, {column}: {b}" for text, (column, value) in zip(row[2:], values.items())
                    for b in faults(re.findall(NUM, text), [value])]
        rep.item(f"table of the Record, {upset}", not bad, f"{len(body)} rows, {len(body) * len(header)} cells, {len(bad)} differ"
                 + "".join("; " + b for b in bad[:6]))

    header, mine = second_table(T)
    body = tables[2][1] if len(tables) > 2 else []
    bad = [] if body and tables[2][0] == header and [q[:2] for q in body] == [k for k, _ in mine] else ["other rows or columns"]
    for row, (label, cells) in zip(body, mine):
        bad += [f"{', '.join(label)}, {column}: {b}" for text, column, values in zip(row[2:], header[2:], cells)
                for b in faults(re.findall(NUM, text), values)]
    rep.item("table of the Record, second part", not bad, f"{len(body)} rows, {len(body) * len(header)} cells, {len(bad)} differ"
             + "".join("; " + b for b in bad[:6]))

    def mask(text):
        return re.sub(MASKED, lambda m: "#" * len(m.group(0)), joined(text))
    text = joined("\n".join(v for v in record.splitlines() if not v.strip().startswith("|")))
    prose = mask(text)
    left = np.ones(len(prose), bool)
    for label in dict.fromkeys(q[0] for q in statements):
        versions = [(re.search(re.escape(mask(q[1])).replace(r"\{\}", f"({NUM})"), prose), *q[1:]) for q in statements if q[0] == label]
        m, sentence, values, holds, why = next((q for q in versions if q[0]), versions[-1])
        if not m:
            shown = re.sub(r"\{\}", "%s", sentence.replace("%", "%%")) % tuple(f"{v:.4g}" if v < 1000 else f"{v:.0f}" for v in values)
            rep.item(f"Record, {label}", False, f"not in the Record as I find it: '{shown}'"
                     + ("" if holds else f"; it does not hold: {why}"))
            continue
        left[m.start():m.end()] = False
        bad = faults(m.groups(), values)
        if not holds:
            bad.append("the statement does not hold for my values" + (f": {why}" if why else ""))
        rep.item(f"Record, {label}", not bad, f"{len(values)} numbers" + (f" ({', '.join(m.groups())})" if values else "")
                 + "".join("; " + b for b in bad))
    for m in re.finditer(r"`[^`]*`", prose):                       # names of files and registers
        left[m.start():m.end()] = False
    rest = [text[max(0, m.start() - 40):m.end() + 15] for m in re.finditer(NUM, prose) if left[m.start():m.end()].any()]
    rep.item("Record: every other number traces to a table, the records or the log", not rest,
             f"{len(rest)} left" + (": '" + "' | '".join(rest[:20]) + "'" if rest else ""))
    if "R3" in text:
        rep.item("Record: it says that R3 and R4 PASS, which every item above supports", not rep.failed,
                 f"{rep.passed} PASS, {len(rep.failed)} FAIL before this one")


# ---------------------------------------------------------------- errors planted in copies
def edit(path, old, new):
    text = path.read_text()
    assert old in text, f"nothing to change for {old!r}"
    path.write_text(text.replace(old, new, 1))


def edit_cell(path, where, change):
    """Changes the first row of a csv file with these values; change takes the row."""
    rows = read_csv(path)
    row = next(r for r in rows if all(r[k] == v for k, v in where.items()))
    before = dict(row)
    change(row)
    assert row != before
    write_csv(path, rows)


def selftest(folder, run, logs, h):
    """Every planted error is made in a fresh copy of the tables, the log and the protocol, or in my simulator, and
    has to make items fail that pass without it."""
    rep = Report()
    rep.say(f"{EXP} self-test of the independent check, copies of {run.name}")
    folder.mkdir(parents=True, exist_ok=True)

    def results(name, change=None, samples=None):
        base = folder / name
        shutil.rmtree(base, ignore_errors=True)
        copy = base / run.name
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns("partial"))
        own_logs, protocol = [base / log.name for log in logs], base / "protocol.md"
        for log, own in zip(logs, own_logs):
            shutil.copy(log, own)
        shutil.copy(ROOT / PROTOCOL, protocol)
        if change:
            change(copy, own_logs, protocol)
        q = Report(quiet=True)
        compare(q, copy, own_logs, protocol, samples or h)
        return q
    clean = results("unchanged")
    before = {v for v in clean.lines if v.startswith("FAIL")}
    rep.item("the unchanged copy: items that fail also in the run itself, not counted below", True,
             f"{clean.passed} PASS, {len(clean.failed)} FAIL {clean.failed or ''}".strip())

    def planted(name, text, **how):
        q = results(name, **how)
        new = [v[6:] for v in q.lines if v.startswith("FAIL") and v not in before]
        rep.item(f"planted: {text}", new, f"{len(new)} items fail: " + " | ".join(v[:130] for v in new[:4])
                 + (" | ..." if len(new) > 4 else "") if new else "not caught")

    def cell(name, output, upset, **values):
        return lambda copy, *_: edit_cell(copy / "upsets.csv", {"circuit": name, "output": output, "upset": upset}, lambda r: r.update(
            {OUTCOMES[int(k[1:])] if k[1:].isdigit() else k: v if isinstance(v, str) else str(int(r[
                OUTCOMES[int(k[1:])] if k[1:].isdigit() else k]) + v) for k, v in values.items()}))

    def exchanged(copy, *_):
        """Two registers of the same width."""
        for r, new in (("u_decide.t1", "58"), ("u_decide.base", "72")):
            edit_cell(copy / "registers.csv", {"circuit": THREE, "register": r}, lambda t, new=new: t.update(
                harmful_upsets=new, share_of_its_upsets=f"{int(new) / 13 / 683:.4f}"))
    one, right = "one wrong coefficient", "no error"
    moved = {f"o{NOT_REPAIRED}": -9000, f"o{NONE}": 9000}
    planted("a_sum", "one wrong repair more, the sums as they were", change=cell(FOUR, one, UPSETS[0], **{f"o{WRONG_REPAIR}": 1}))
    planted("b_moved", "9000 rejected outputs of the gate outputs counted as no verdict, all sums right",
            change=cell(FOUR, one, UPSETS[1], **moved))
    planted("c_one", "one upset of 59 860 counted as rejected instead of no verdict", change=cell(
        THREE_16, one, UPSETS[0], **{f"o{NOT_REPAIRED}": 1, f"o{NONE}": -1}))
    planted("d_interval", "the upper end of a two-sided interval for a count of 0", change=cell(THREE_16, right, UPSETS[0], hi="0.00021"))
    planted("e_register", "a register with 5 harmful upsets left out", change=lambda copy, *_: write_csv(copy / "registers.csv", [
        r for r in read_csv(copy / "registers.csv") if (r["circuit"], r["register"]) != (THREE_16, "u_decide.idx")]))
    planted("f_log", "a number of verdicts in the log one higher", change=lambda _, own, *__: edit(
        own[0], "no verdict 5539", "no verdict 5540"))
    planted("g_seed", "another seed in config.json", change=lambda copy, *_: edit(copy / "config.json", '"SEED": 2640', '"SEED": 2641'))
    planted("h_cell", "two digits of a cell of the Record exchanged", change=lambda c, o, p: edit(p, "| 3 985 | 259 |", "| 3 958 | 259 |"))
    planted("i_number", "a number of a sentence of the Record changed", change=lambda c, o, p: edit(p, "54 of 570", "45 of 570"))
    planted("r_table", "two digits of a cell of the third table exchanged", change=lambda c, o, p: edit(p, "517; 169", "517; 196"))
    planted("j_sentence", "a sentence with a number of no origin added to the Record", change=lambda c, o, p: p.write_text(
        p.read_text() + "\n- An upset of the output buffer does harm in 7.3 % of the cases.\n"))
    planted("k_exchanged", "two registers with 72 and 58 harmful upsets exchanged", change=exchanged)
    def next_cell(table, where, change):
        return lambda copy, *_: edit_cell(copy / f"{table}.csv", where, change)

    def shifted(column, by):
        return lambda r: r.update({column: str(int(r[column]) + by)})
    after = {"circuit": THREE_16, "before": "repaired", "output": right}
    planted("m_next", "one right output less that is changed after the one that is hit", change=next_cell(
        "neighbours", after, shifted("next_right_output_changed", -1)))
    planted("n_bit", "the harm of the flag `valid` given to `reject`", change=next_cell(
        "neighbours_bits", {**after, "stored_bit": "u_decide.valid"}, lambda r: r.update(stored_bit="u_decide.reject")))
    planted("o_register", "an upset without a verdict any more taken from a register of 256 points", change=next_cell(
        "neighbours_registers", {"circuit": FOUR, "before": "rejected", "output": right, "register": "u_decide.idle"},
        shifted("no_verdict_any_more", -1)))

    def other_history(copy, *_):
        """The rows after a right and after a rejected output exchanged, for one circuit and kind of output."""
        table = read_csv(copy / "neighbours.csv")
        a, b = (next(q for q in table if (q["circuit"], q["before"], q["output"]) == (FOUR_16, k, one)) for k in ("right", "rejected"))
        a["before"], b["before"] = b["before"], a["before"]
        write_csv(copy / "neighbours.csv", table)
    planted("p_history", "two histories of one circuit exchanged in neighbours.csv", change=other_history)
    planted("q_log", "a count in the log of the second part one lower", change=lambda _, own, *__: own[1].write_text(
        own[1].read_text().replace("next right output changed 129", "next right output changed 128")))
    def unnoticed(case):
        """One harmful upset of a register with a parity bit that the reset would leave."""
        second = {k: {**q, "guarded": q["guarded"] + Counter(left=1)} if k == (1, right) else q for k, q in h[case]["second"].items()}
        return {**h, case: {**h[case], "second": second}}
    planted("s_parity", "one repair of a right output that a parity bit would not stop", samples=unnoticed(FOUR_16))
    small = {**FULL, "outputs": 128, "upsets": 448, "latches": 128, "repeated": dict.fromkeys(CIRCUITS, 4)}
    with tempfile.TemporaryDirectory() as work:
        wrong = examine(THREE_16, small, Path(work), planted="latch")
    planted("l_latch", "a clock gate whose latch stays wrong for two edges in my simulator", samples={
        **h, THREE_16: {**h[THREE_16], "repeated": wrong["repeated"] + [q for q in h[THREE_16]["repeated"] if len(q[0]) > 2]}})
    rep.total()
    return 0 if not rep.failed else 1


# ---------------------------------------------------------------- main
TABLES = ("upsets", "registers", "neighbours", "neighbours_registers", "neighbours_bits")


def compare(rep, run, logs, protocol, h):
    T = {name: read_csv(run / f"{name}.csv") for name in TABLES}
    rows, registers = T["upsets"], T["registers"]
    lines, config = section_run(rep, run, logs, T)
    section_circuits(rep, h, rows, lines)
    section_undisturbed(rep, h, rows, T["neighbours"])
    section_repeated(rep, h)
    section_same(rep, h, rows, registers)
    section_shares(rep, h, rows)
    section_registers(rep, h, rows, registers)
    section_second(rep, h, T)
    section_columns(rep, h, rows, registers, T)
    gates = section_gates(rep, h, rows, config)
    facts, more = section_causes(rep, h, rows), section_history(rep, h)
    if set(h) == set(CIRCUITS):
        section_record(rep, Path(protocol).read_text(), record_statements(logs, T, h, facts, more, gates), T, h)


def main():
    ap = argparse.ArgumentParser(description="Independent check of E26.4 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E26.4/<run>")
    ap.add_argument("--cache", help="directory for my simulations")
    ap.add_argument("--circuits", nargs="+", type=int, choices=range(1, 5), help="only these of the four circuits, by number")
    ap.add_argument("--draft", action="store_true", help="print the report and write nothing into the run")
    ap.add_argument("--selftest", metavar="DIR", help="plant errors in copies under DIR; nothing is written into the run")
    args = ap.parse_args()
    run = Path(args.run).resolve()
    logs = [ROOT / "logs" / EXP / f"{EXP}_{run.name}{part}.log" for part in ("", "_neighbours")]
    circuits = [n for i, n in enumerate(CIRCUITS, 1) if not args.circuits or i in args.circuits]
    with tempfile.TemporaryDirectory() as work:
        h = heavy(circuits, FULL, work, args.cache)
    if args.selftest:
        return selftest(Path(args.selftest).resolve(), run, logs, h)
    rep = Report()
    rep.say(f"{EXP} independent check of {run.name}")
    compare(rep, run, logs, ROOT / PROTOCOL, h)
    rep.total()
    if not args.draft and len(circuits) == len(CIRCUITS):
        (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n", encoding="utf-8")
    return 0 if not rep.failed else 1


if __name__ == "__main__":
    sys.exit(main())
