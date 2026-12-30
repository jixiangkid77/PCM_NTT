"""Independent check of E26.3, from its protocol, its layouts and the outputs of a run.

I read the netlists before and after the layout with my own reader and compare them cell by cell:
what a cell does (its truth table from the library, without the drive strength) and what drives each
of its inputs, seen through buffers. From the DEF of every circuit I follow the wires of every net
from pin to pin, look for wires of two nets that touch, and add up lengths and vias. I time all
circuits at both corners with my own OpenSTA scripts and the extracted wires, and sum the clock to
every flip-flop along its tree. Windows are simulated again with the routed netlists, delays that I
form from the timing, and one test bench of my own for all circuits, which is driven by a list of
times and values; the power comes from the activity by my script, its switching part also from my own
count of the changes of every net, its wires and the pins behind it. The expected outputs of every
window come from my own decoder, transforms and buffers. Every table is then formed again from the
reports, the sums over the transform in stages from the energies and the verdicts of E29, the gates
are taken again, and every number of the Record is traced. No code and no parameter file of the
experiment is imported; how reports are read and tables compared comes from the independent check of
E26.1. The layout itself is not repeated; the DEF and SPEF files are those in the records of the run.
With --selftest I plant one error at a time in copies (in the work folder) and each must be caught.

    python3 -B experiments/E26.3/independent/e26_3_check.py --run results/E26.3/<run> \\
        --work <empty folder for what I build> [--all] [--reuse] [--selftest]

What I check:
 A. the files, the layout scripts (one script for every circuit), the vectors of the windows;
 B. the logic and the cells of every routed netlist (layout.csv, G2);
 C. the wires: every net in one piece and on its pins, no two nets too close, lengths, vias, the
    filling of the core, the counts of the layout reports (layout.csv, G1);
 D. setup, hold, limits, latency and skew at both corners (timing.csv, G3);
 E. the outputs of every window (G4), energy.csv from the power reports, and the energies before;
 F. my simulations: outputs, power and switching power;
 G. one_array.csv, stages.csv and R0;
 H. log and gates;
 I. the Record (R4).
"""
import argparse
import ast
import collections
import importlib.util
import itertools
import json
import math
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


# how a report is read, a table compared and a number of a Record traced
C = load_module("experiments/E26.1/independent/e26_1_check.py", "e26_1_check")
number, table = C.number, C.table

PROTOCOL = "experiments/E26.3/E26_3_protocol.md"
OUT, SCRIPTS, BUILD = "synth/E26.3/out", "synth/E26.3", "build/E26.3"
PLATFORM = f"{BUILD}/platform"
E10_1 = "results/E10.1/20261226_0226/per_transform.csv"
E26_1, E26_2 = "results/E26.1/20261226_1439", "results/E26.2/20261227_0625"
E27_2, E29 = "results/E27.2/20261227_1438", "results/E29/20261225_2249"
E10_1_PROTOCOL = "experiments/E10.1/E10_1_protocol.md"

CLOCK_NS, VDD, EDGE = 10, 1.8, 0.35
ARRAY_VDD = 1.3                                        # the logic of the array in the model of E10.1
N, POINTS, Q, OMEGA, KMAX = 256, 16, 7681, 5685, 24
CADENCE, STAGE, LONG, SPLIT = 1114, 275, 300, 720      # cycles between two outputs
TRANSFORM, ONE_AGAIN = 1286, 69                        # cycles of the two digital transforms
IDLE, VERDICT = 1000, 789
UTILISATION, DENSITY, HOLD_MARGIN = 30, 0.5, 0.25
TREE_ABOVE = 20                                        # clock pins behind a gate with a tree
CELL = "cell delays"
STATES = ("before", "layout")
SHORTER = (0.707, 0.0)                                 # the length of the wires in wires.csv, of that of the layout


# ---- circuits and windows ------------------------------------------------------------------

class Circuit:
    """A circuit: its name in the tables, its top module and the netlist before the layout."""

    def __init__(self, name, top, netlist):
        self.name, self.top, self.netlist = name, top, netlist
        self.slug = slug(name)
        self.routed = f"{OUT}/{self.slug}_routed.v"
        self.script, self.report = f"{SCRIPTS}/layout_{self.slug}.tcl", f"{OUT}/{self.slug}_layout.txt"
        self.timing = {c: f"{OUT}/{self.slug}_timing_{c}.txt" for c in ("typical", "slow")}
        self.spef = self.layout = None                 # in the records of the run, see prepare()


def slug(name):
    return name.replace(", ", "_").replace(" ", "_").replace("-", "_")


C3, C4 = "checker3, 256 points", "checker4 without half-turn pairs, 256 points"
REDUCTION, BUFFER, DIGITAL = "reduction", "buffer, 256 words", "digital transform"
S3, S4 = "checker3, 16 points", "checker4 without half-turn pairs, 16 points"
D3, D4, T3, T4 = (f"{a}, 16 points" for a in ("detector3", "detector4", "trial3", "trial4"))
AGAIN, SMALL = "recomputation, 16 points", "buffer, 16 words"
TWO, SUBTRACT = "two buffers", "subtraction of two passes"
CIRCUITS = {c.name: c for c in (
    Circuit(C3, "checker_top", "synth/E26/out/checker3_gated.v"),
    Circuit(C4, "checker4_top", "synth/E27.2/out/checker4_without_half_turn_pairs_256_points.v"),
    Circuit(REDUCTION, "reduce_fold", "synth/E26.1/out/reduce.v"),
    Circuit(BUFFER, "output_buffer", "synth/E26.1/out/buffer.v"),
    Circuit(DIGITAL, "ntt_top", "synth/E26/out/ntt_gated.v"),
    Circuit(S3, "checker_top", "synth/E26.2/out/checker3_16_points.v"),
    Circuit(S4, "checker4_top", "synth/E27.2/out/checker4_without_half_turn_pairs_16_points.v"),
    Circuit(D3, "detector_top", "synth/E26.2/out/detector3_16_points.v"),
    Circuit(D4, "detector_top", "synth/E26.2/out/detector4_16_points.v"),
    Circuit(T3, "trial_top", "synth/E26.2/out/trial3_16_points.v"),
    Circuit(T4, "trial_top", "synth/E26.2/out/trial4_16_points.v"),
    Circuit(AGAIN, "ntt_small", "synth/E26.2/out/recomputation_16_points.v"),
    Circuit(SMALL, "output_buffer", "synth/E26.2/out/buffer_16_words.v"),
    Circuit(TWO, "output_buffer_pair", "synth/E26.2/out/two_buffers.v"),
    Circuit(SUBTRACT, "split_subtract", "synth/E26.2/out/subtraction_of_two_passes.v"))}
FOUR = (C4, S4, D4, T4)
CHECKS = (C3, C4, S3, S4, D3, D4, T3, T4)
SMALL_ONES = (S3, S4, D3, D4, T3, T4, AGAIN, SMALL)


def points_of(circuit):
    return POINTS if circuit in SMALL_ONES else N


STREAMS = ("stream", "idle")

CLEAN, ONE, CANCEL = "no error", "one wrong coefficient", "a pair that cancels in s0"
APART, ANY = "a pair that does not cancel", "two wrong coefficients of any value"
PAIR, THREE = "two wrong coefficients, values in A", "three wrong coefficients, values in A"
EIGHT, HALF = "eight wrong coefficients, values in A", "equal values half a turn apart"
BACK_TO_BACK = "transforms back to back"
ONCE, SPACED = "one after the other", f"one every {STAGE} cycles"
AT_CADENCE, STAGE_OUT, PASSES = "array outputs at the cadence of the array", "outputs of a stage", "both passes, CBD(2)"


class Window:
    """A window of energy.csv: the circuit, the name and number under which the run keeps it, its
    label, the vectors, the cadence, how often its transform or output is in it, what it does, and
    the table with its energy before the layout."""

    def __init__(self, circuit, name, k, label, files, what, period=None, count=0, source=E26_2):
        self.circuit, self.name, self.k, self.label = circuit, name, k, label
        self.files, self.what, self.period, self.count, self.source = files, what, period, count, source
        tail = f"{k}_cell_delays" + ("_edge_0.35ns" if source == E26_1 else "")
        self.stem = f"{slug(name)}_{tail}"
        self.lines = ("sim_" if source == E26_1 else "") + self.stem + ".txt"
        self.power = f"{OUT}/{slug(circuit)}_power_{self.stem}.txt"

    @property
    def key(self):
        return self.name, self.label

    def shorter(self, k):
        """The power report of the run with the wires at k times their length."""
        return self.power.replace(".txt", f"_wires_{k:g}.txt")


def all_windows():
    out = []

    def checks(circuit, name, rows, source):
        for k, (label, files, period) in enumerate(rows):
            what = "idle" if label == "idle" else "stream"
            out.append(Window(circuit, name, k, label, [f"{files}_{v}" for v in "yx"], what, period,
                              0 if what == "idle" else 8, source))
    slow, fast = CADENCE, N + 1
    checks(C3, "checker3", [
        (f"{CLEAN}, slow", "power_3_0", slow), (f"{CLEAN}, fast", "power_3_0", None),
        (f"{ONE}, slow", "power_3_1", slow), (f"{ONE}, fast", "power_3_1", None),
        (f"{CANCEL}, slow", "power_3_2", slow), (f"{APART}, slow", "power_3_3", slow),
        (f"{THREE}, slow", "power_3_4", slow), ("idle", "power_3_0", None)], E26_1)
    checks(C4, C4, [
        (f"{CLEAN}, slow", "power_4_0", slow), (f"{CLEAN}, fast", "power_4_0", fast),
        (f"{ONE}, slow", "power_4_1", slow), (f"{ONE}, fast", "power_4_1", fast),
        (f"{CANCEL}, slow", "power_4_2", slow), (f"{PAIR}, slow", "power_4_5", slow),
        (f"{PAIR}, fast", "power_4_5", fast), (f"{ANY}, slow", "power_4_6", slow),
        (f"{THREE}, slow", "power_4_4", slow), (f"{HALF}, slow", "window_half_turn_256", slow)], E27_2)
    out.append(Window(REDUCTION, "reduce", 0, AT_CADENCE, ["reduce_s"], "reduce", CADENCE, 8, E26_1))
    out.append(Window(REDUCTION, "reduction of a stage output", 0, STAGE_OUT, ["stage_s"], "reduce", STAGE, 64))
    out.append(Window(REDUCTION, "reduction of two passes", 0, PASSES, ["split_s"], "reduce", SPLIT, 8))
    for k in range(3):
        out.append(Window(BUFFER, "buffer", k, f"{plural(k)} per transform", [f"buffer_{v}_{k}" for v in "yf"],
                          "buffer", CADENCE, 8, E26_1))
    out.append(Window(DIGITAL, "ntt", 0, BACK_TO_BACK, ["power_ntt_x"], "digital", None, 4, E26_1))
    out.append(Window(DIGITAL, "ntt", 1, "idle", ["power_ntt_x"], "idle", None, 0, E26_1))
    for k, law in enumerate(("CBD(2)", "CBD(3)")):
        out.append(Window(DIGITAL, DIGITAL, k, f"{BACK_TO_BACK}, {law} residues", [f"ntt_{k}_x"], "digital", None, 4))
    kinds = [CLEAN, ONE, CANCEL, PAIR, THREE, EIGHT]
    for circuit in (S3, D3, D4, T3, T4):
        refs = 4 if circuit in FOUR else 3
        checks(circuit, circuit, [(kind, f"window_{refs}_{k}", STAGE) for k, kind in enumerate(kinds)], E26_2)
    checks(S4, S4, [(kind, f"window_4_{k}", LONG if k in (2, 3) else STAGE) for k, kind in enumerate(kinds)]
           + [(HALF, "window_half_turn_16", LONG)], E27_2)
    for k, (label, period) in enumerate(((ONCE, 0), (SPACED, STAGE))):
        out.append(Window(AGAIN, AGAIN, k, label, [f"recompute_{period}_x"], "digital", period, 16))
    for k in range(3):
        out.append(Window(SMALL, SMALL, k, f"{plural(k)}, {STAGE} cycles", [f"buffer_16_{k}_{v}" for v in "yf"],
                          "buffer", STAGE, 8))
    for k, (repairs, period) in enumerate(((0, 672), (2, 672), (0, SPLIT))):
        out.append(Window(TWO, TWO, k, f"{plural(repairs)}, {period} cycles",
                          [f"buffer_256_{repairs}_{v}" for v in "yf"], "two buffers", period, 4))
    out.append(Window(SUBTRACT, SUBTRACT, 0, PASSES, ["split_p", "split_m"], "subtract", SPLIT, 8))
    return out


def plural(n):
    return f"{n} repair{'' if n == 1 else 's'}"


# the windows that I simulate again by default: circuit, number of the window under its name; the
# large buffers and the subtraction, with a clock gate for every word, take many minutes each
MINE = {("reduce", 0), ("reduction of a stage output", 0), (D3, 0), (D4, 5), (T3, 1), (T4, 3), (S3, 1), (S4, 6),
        (AGAIN, 0), (AGAIN, 1), (SMALL, 2), ("checker3", 0), (C4, 0), ("ntt", 0)}
# the windows of wires.csv; I take the power of the same activity with shorter wires in all but the buffer
WIRED = {("checker3", 0), (C4, 0), ("reduce", 0), ("buffer", 0), ("ntt", 0)}
# of the digital transform the first of the four transforms in the window, unless all are wanted
FIRST_ONLY = ("ntt", 0)
FIRST_WITHIN = 0.01                            # its energy against the mean of the four


LIBRARY_HEAD = "sky130_fd_sc_hd__"


# ---- the library: areas, functions, capacitances -------------------------------------------

class Cell:
    """A cell of the library: its area, the capacitance (rise, fall) of its inputs, its outputs,
    and what it does, without its drive strength: the truth table of every output over the names of
    the inputs, or the next state and the clock of a flip-flop, or the table of a clock gate."""

    def __init__(self, name, body):
        self.name = name
        self.area = float(re.search(r"\n        area : ([\d.]+)", body)[1])
        self.load, functions = {}, {}
        for part in re.split(r'\n        pin \("', body)[1:]:
            pin = part[:part.index('"')]
            entry = dict(re.findall(r'\n            (\w+) : "?([^";]*)"?;', part))
            if entry["direction"] == "input":
                self.load[pin] = tuple(float(entry[f"{edge}_capacitance"]) for edge in ("rise", "fall"))
            elif entry["direction"] == "output":
                functions[pin] = entry.get("function") or entry.get("state_function", "")
        self.inputs, self.outputs = sorted(self.load), sorted(functions)
        state = re.search(r'\n        (ff|latch|statetable) \(([^)]*)\) \{(.*?)\n        \}', body, re.S)
        self.clock = None
        if state:
            self.what = (state[1], state[2], tuple(sorted(functions.items())),
                         tuple(sorted(re.findall(r'(\w+) : "([^"]*)"', state[3].replace("\\\n", "")))))
            self.clock = "CLK" if "CLK" in self.load else "?"
        else:
            self.what = tuple((pin, table_of(functions[pin], self.inputs)) for pin in self.outputs)
        self.is_buffer = (not state and len(self.inputs) == len(self.outputs) == 1
                          and self.what[0][1] == (False, True))
        self.is_gate = bool(state) and state[1] == "statetable"
        self.is_flop = bool(state) and state[1] == "ff"


def table_of(function, inputs):
    """The truth table of a function of the library over its inputs, in the order of their names."""
    code = compile(re.sub(r"\|", " or ", re.sub(r"&", " and ", function.replace("!", " not "))).strip(),
                   "function", "eval")
    return tuple(bool(eval(code, {}, dict(zip(inputs, values))))
                 for values in itertools.product((0, 1), repeat=len(inputs)))


def read_library(path):
    text = (ROOT / path).read_text()
    cells = {}
    for body in re.split(r'\n    cell \("', text)[1:]:
        name = body[:body.index('"')]
        cells[name] = Cell(name, body)
    return cells


# ---- netlists ------------------------------------------------------------------------------

TOKEN = re.compile(r"\\\S+|[A-Za-z_][\w$]*|\d+'[bh][0-9a-fA-FxzXZ]+|\d+|[^\s]")


class Netlist:
    """Cells, ports and assignments of a flat netlist, bit by bit. A net is (name, index), a scalar
    (name, None), a constant ("constant", 0 or 1)."""

    def __init__(self, text, library):
        self.library = library
        self.cells, self.ports, self.assigned, self.ranges = {}, {}, {}, {}
        tokens = TOKEN.findall(re.sub(r"//[^\n]*|/\*.*?\*/|\(\*.*?\*\)", " ", text, flags=re.S))
        start = tokens.index(";") + 1
        self.top = tokens[1]
        while tokens[start] != "endmodule":
            end = tokens.index(";", start)
            self.statement(tokens[start:end])
            start = end + 1
        self.driver = {}
        for name, (cell, pins) in self.cells.items():
            for pin in library[cell].outputs:
                net = pins.get(pin)
                if net is not None:
                    if net in self.driver:
                        raise ValueError(f"{net} has two drivers")
                    self.driver[net] = (name, pin)
        for direction, bits in self.ports.values():
            if direction == "input":
                for bit in bits:
                    self.driver[bit] = ("input", *bit)
        self.loads = {}
        for name, (cell, pins) in self.cells.items():
            for pin in library[cell].inputs:
                net = pins.get(pin)
                if net is not None:
                    self.loads.setdefault(self.net(net), []).append((name, pin))

    def statement(self, words):
        head = words[0]
        if head in ("wire", "input", "output", "inout"):
            k, span = 1, None
            if words[1] == "[":
                span, k = (int(words[2]), int(words[4])), 6
            for word in words[k:]:
                if word == ",":
                    continue
                name = word.lstrip("\\")
                if span or name not in self.ranges:
                    self.ranges[name] = span
                if head != "wire":
                    self.ports[name] = (head, self.bits([word]))
        elif head == "assign":
            at = words.index("=")
            left, right = self.bits(words[1:at]), self.bits(words[at + 1:])
            if len(left) != len(right):
                raise ValueError(f"an assignment of {len(right)} bits to {len(left)}")
            for a, b in zip(left, right):
                if a in self.assigned:
                    raise ValueError(f"{a} is assigned twice")
                self.assigned[a] = b
        elif head.startswith(LIBRARY_HEAD):
            pins, k = {}, 3
            while k < len(words) - 1:
                if words[k] == ",":
                    k += 1
                    continue
                pin, depth, first = words[k + 1], 1, k + 3
                k = first
                while depth:
                    depth += (words[k] == "(") - (words[k] == ")")
                    k += 1
                bits = self.bits(words[first:k - 1])
                pins[pin] = bits[0] if bits else None
            self.cells[words[1].lstrip("\\")] = head, pins
        else:
            raise ValueError(f"unknown statement {' '.join(words[:4])}")

    def bits(self, words):
        """The bits of an expression, the highest first."""
        out, k = [], 0
        while k < len(words):
            word = words[k]
            if word in "{},":
                k += 1
            elif "'" in word:
                size, digits = word.split("'")
                base = {"b": 2, "h": 16}[digits[0]]
                if re.search("[xzXZ]", digits[1:]):
                    out += [("constant", "x")] * int(size)
                else:
                    value = int(digits[1:], base)
                    out += [("constant", value >> i & 1) for i in range(int(size) - 1, -1, -1)]
                k += 1
            else:
                name = word.lstrip("\\")
                span = self.ranges.get(name)
                if k + 1 < len(words) and words[k + 1] == "[":
                    close = words.index("]", k)
                    inner = words[k + 2:close]
                    high, low = int(inner[0]), int(inner[-1])
                    k = close + 1
                    out += [(name, i) for i in range(high, low - 1, -1)]
                else:
                    out += ([(name, None)] if span is None
                            else [(name, i) for i in range(span[0], span[1] - 1, -1)])
                    k += 1
        return out

    def net(self, bit):
        """The net behind the assignments."""
        while bit in self.assigned:
            bit = self.assigned[bit]
        return bit

    def source(self, bit, through=True):
        """What drives a net: (cell, output), an input port or a constant, seen through buffers."""
        while True:
            if bit is None:
                return ("open",)
            bit = self.net(bit)
            if bit[0] == "constant":
                return bit
            found = self.driver.get(bit)
            if found is None:
                return ("open",)
            if found[0] == "input" or not through:
                return found
            cell, pins = self.cells[found[0]]
            kind = self.library[cell]
            if not kind.is_buffer:
                return ("constant", 1 if kind.what[kind.outputs.index(found[1])][1][0] else 0
                        ) if not kind.inputs else found
            bit = pins.get(kind.inputs[0])

    def of(self, name):
        return self.library[self.cells[name][0]]


def compare_logic(before, after):
    """Every cell of the first netlist but its buffers against the cell of that name in the second:
    what it does and what drives each of its inputs; the outputs of the circuit; and the cells that
    only the second has, which must be buffers, diodes or constants. The differences, the cells and
    the pins compared, the new cells."""
    differ, cells, pins = [], 0, 0
    for name, (cell, nets) in before.cells.items():
        kind = before.library[cell]
        if kind.is_buffer:
            continue
        cells += 1
        if name not in after.cells or after.of(name).what != kind.what:
            differ.append(name)
            continue
        other = after.cells[name][1]
        for pin in kind.inputs:
            pins += 1
            if before.source(nets.get(pin)) != after.source(other.get(pin)):
                differ.append(f"{name}/{pin}")
    supply = {"VDD", "VSS"}
    ports = {p: v for p, v in after.ports.items() if p not in supply}
    if {p: (d, len(b)) for p, (d, b) in before.ports.items()} != {p: (d, len(b)) for p, (d, b) in ports.items()}:
        differ.append("ports")
    for direction, bits in before.ports.values():
        if direction == "output":
            for bit in bits:
                pins += 1
                if before.source(bit) != after.source(bit):
                    differ.append(f"output {bit}")
    new = [n for n in after.cells if n not in before.cells]
    strange = [n for n in new if not after.of(n).is_buffer and after.of(n).outputs and after.of(n).inputs]
    return differ + strange, cells, pins, new


class ClockTree:
    """The clock network of a netlist: for every clock pin of a flip-flop or a clock gate the way
    back to the clock input, a list of buffers and gates, the nearest first."""

    def __init__(self, netlist, clock=("clk", None)):
        self.netlist, self.clock, self.way = netlist, clock, {}
        self.pins = [(n, "CLK") for n in netlist.cells if netlist.of(n).clock]
        for name, pin in self.pins:
            self.trace(name, pin)
        self.buffers = {c for way in self.way.values() for c in way if netlist.of(c).is_buffer}

    def trace(self, name, pin):
        if name in self.way:
            return self.way[name]
        n = self.netlist
        self.way[name] = [("a loop",)]                     # what the way finds if it comes back here
        found = n.source(n.cells[name][1][pin], through=False)
        if found[0] == "input":
            way = [] if found[1:] == self.clock else [found]
        elif found[0] in n.cells and (n.of(found[0]).is_buffer or n.of(found[0]).is_gate):
            own = "CLK" if n.of(found[0]).is_gate else n.of(found[0]).inputs[0]
            way = [found[0]] + self.trace(found[0], own)
        else:
            way = [found]
        self.way[name] = way
        return way

    def root(self, name):
        """The nearest clock gate behind a clock pin, or the clock input."""
        return next((c for c in self.way[name] if isinstance(c, str) and self.netlist.of(c).is_gate), "clk")

    def root_of_buffer(self, name):
        """The clock gate behind which a buffer of the tree stands, or the clock input."""
        n = self.netlist
        for _ in n.cells:
            found = n.source(n.cells[name][1][n.of(name).inputs[0]], through=False)
            if found[0] == "input":
                return "clk"
            name = found[0]
            if n.of(name).is_gate:
                return name
        return "a loop"

    def reaches_the_input(self):
        return all(isinstance(c, str) for way in self.way.values() for c in way)

    def sinks(self):
        """Clock pins behind the clock input and behind every clock gate, seen through buffers."""
        count = {}
        for name, _ in self.pins:
            count[self.root(name)] = count.get(self.root(name), 0) + 1
        return count


# ---- the layout: DEF and the technology ----------------------------------------------------

LAYERS = ["li1", "met1", "met2", "met3", "met4", "met5"]


class Technology:
    """Width and smallest spacing of the metal layers, the shapes of the vias (um) and the pins of
    the cells, from the LEF files that the layout reads."""

    def __init__(self, technology, cells):
        self.width, self.spacing, self.vias, self.pins, self.size = {}, {}, {}, {}, {}
        for name, body in re.findall(r"^LAYER (\w+)\n(.*?)^END \1", technology, re.M | re.S):
            if name in LAYERS:
                self.width[name] = float(re.search(r"^\s+WIDTH ([\d.]+)", body, re.M)[1])
                self.spacing[name] = float(re.search(r"^\s+WIDTH 0 +([\d.]+)", body, re.M)[1])
        for name, body in re.findall(r"^VIA (\S+) DEFAULT\n(.*?)^END \1", technology, re.M | re.S):
            shapes = {}
            for layer, box in re.findall(r"LAYER (\w+) ;\s+RECT ([-\d. ]+) ;", body):
                if layer in LAYERS:
                    shapes[layer] = [float(v) for v in box.split()]
            self.vias[name] = shapes
        for name, body in re.findall(r"^MACRO (\S+)\n(.*?)^END \1", cells, re.M | re.S):
            self.size[name] = [float(v) for v in re.search(r"SIZE +([\d.]+) +BY +([\d.]+)", body).groups()]
            for pin, inside in re.findall(r"^  PIN (\S+)\n(.*?)^  END \1", body, re.M | re.S):
                boxes = []
                for layer, rects in re.findall(r"LAYER (\w+) ;\n((?:\s+RECT [-\d. ]+ ;\n)+)", inside):
                    boxes += [(layer, [float(v) for v in r.split()]) for r in re.findall(r"RECT ([-\d. ]+) ;", rects)]
                self.pins[name, pin] = boxes


class Layout:
    """The routed circuit as its DEF describes it: the die, the rows, the cells, the ports and the
    wires of every net."""

    def __init__(self, text):
        self.unit = int(re.search(r"^UNITS DISTANCE MICRONS (\d+)", text, re.M)[1])
        self.die = [int(v) for v in re.search(r"^DIEAREA \( (\d+) (\d+) \) \( (\d+) (\d+) \)", text, re.M).groups()]
        rows = [[int(v) for v in r] for r in re.findall(
            r"^ROW \S+ \S+ (\d+) (\d+) \w+ DO (\d+) BY 1 STEP (\d+) 0", text, re.M)]
        self.rows = rows
        part = self.section(text, "COMPONENTS")
        self.cells = {re.sub(r"\\", "", n): (c, int(x), int(y), o) for n, c, x, y, o in re.findall(
            r"^\s*- (\S+) (\S+)[^;]*?(?:PLACED|FIXED) \( (-?\d+) (-?\d+) \) (\w+)", part, re.M)}
        self.ports = {}
        for body in re.split(r"^\s*- ", self.section(text, "PINS"), flags=re.M)[1:]:
            name = re.sub(r"\\", "", body.split()[0])
            place = re.search(r"(?:PLACED|FIXED) \( (-?\d+) (-?\d+) \)", body)
            self.ports[name] = [(layer, [int(v) + int(place[1 + i % 2]) for i, v in enumerate(box)])
                                for layer, *box in re.findall(
                r"LAYER (\w+) \( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \)", body)]
        self.nets = {}
        for body in re.split(r"^\s*- ", self.section(text, "NETS"), flags=re.M)[1:]:
            head, _, route = body.partition("+ ROUTED")
            words = head.split()
            pins = re.findall(r"\( (\S+) (\S+) \)", head)
            self.nets[re.sub(r"\\", "", words[0])] = (
                [(re.sub(r"\\", "", a), re.sub(r"\\", "", b)) for a, b in pins],
                re.search(r"USE (\w+)", head)[1], self.paths(route))

    @staticmethod
    def section(text, name):
        found = re.search(rf"^{name} \d+ ;\n(.*?)^END {name}", text, re.M | re.S)
        return found[1] if found else ""

    @staticmethod
    def paths(route):
        """The wires of a net: a list of paths, each a list of points (layer, x, y) in order."""
        out, words, k = [], route.replace(";", " ").split(), 0
        while k < len(words):
            if words[k] == "NEW":
                k += 1
            layer, path, k = LAYERS.index(words[k]), [], k + 1
            while k < len(words) and words[k] != "NEW":
                if words[k] == "(":
                    end = words.index(")", k)
                    x, y = words[k + 1:k + 3]
                    x = path[-1][1] if x == "*" else int(x)
                    y = path[-1][2] if y == "*" else int(y)
                    path.append((layer, x, y))
                    k = end + 1
                elif words[k] in ("TAPER",):
                    k += 1
                else:                                                             # a via
                    pair = [LAYERS.index("li1" if a == "L" else f"met{b}")
                            for a, b in re.findall(r"([LM])(\d)", words[k].split("_")[0])]
                    layer = pair[0] if pair[1] == layer else pair[1]
                    path.append((layer, *path[-1][1:3], words[k]))
                    k += 1
            out.append(path)
        return out

    def core_um2(self):
        """The area of the rows, and its sides (um)."""
        x0, y0 = min(r[0] for r in self.rows), min(r[1] for r in self.rows)
        x1 = max(r[0] + r[2] * r[3] for r in self.rows)
        y1 = max(r[1] for r in self.rows) + 2720
        wide, high = (x1 - x0) / self.unit, (y1 - y0) / self.unit
        return wide * high, wide, high

    def length_and_vias(self):
        """Wire length (um) on every layer, and the vias."""
        length, vias = [0] * len(LAYERS), 0
        for _, _, paths in self.nets.values():
            for path in paths:
                for a, b in zip(path, path[1:]):
                    if len(b) == 4:
                        vias += 1
                    else:
                        length[b[0]] += abs(a[1] - b[1]) + abs(a[2] - b[2])
        return [v / self.unit for v in length], vias

    def pin_boxes(self, technology, cell, pin):
        """The shapes of a pin in the layout, in database units."""
        if cell == "PIN":
            return self.ports[pin]
        kind, x, y, turned = self.cells[cell]
        wide, high = (round(v * self.unit) for v in technology.size[kind])
        out = []
        for layer, box in technology.pins[kind, pin]:
            x0, y0, x1, y1 = (round(v * self.unit) for v in box)
            if turned in ("S", "FN"):
                x0, x1 = wide - x1, wide - x0
            if turned in ("S", "FS"):
                y0, y1 = high - y1, high - y0
            out.append((layer, [x + x0, y + y0, x + x1, y + y1]))
        return out

    def open_nets(self, technology):
        """Nets that are not one piece of metal, or with a pin that no wire of theirs touches. The
        points of a net are joined along its wires and vias; a point in the middle of another wire
        of the net on the same layer is joined with it."""
        bad = []
        for name, (pins, _, paths) in self.nets.items():
            if not paths:
                if len(pins) > 1:
                    bad.append(f"{name}: no wire")
                continue
            parent = {}

            def find(p):
                while parent[p] != p:
                    parent[p] = parent[parent[p]]
                    p = parent[p]
                return p
            wires = []
            for path in paths:
                last = None
                for point in path:
                    here = point[:3]
                    parent.setdefault(here, here)
                    if last is not None:
                        parent[find(here)] = find(last)
                        if len(point) == 3:
                            wires.append((last, here))
                    last = here
            if len({find(p) for p in parent}) > 1:
                for p in list(parent):
                    for a, b in wires:
                        if (p[0] == a[0] and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
                                and min(a[2], b[2]) <= p[2] <= max(a[2], b[2])):
                            parent[find(p)] = find(a)
            # a pin is one piece of metal: the points on it belong together
            roots = {find(p) for p in parent}
            for cell, pin in pins:
                on = {find(p) for layer, (x0, y0, x1, y1) in self.pin_boxes(technology, cell, pin)
                      for p in parent if LAYERS[p[0]] == layer and x0 <= p[1] <= x1 and y0 <= p[2] <= y1}
                if not on:
                    bad.append(f"{name}: {cell}/{pin}")
                elif len(on) > 1:
                    first = on.pop()
                    for other in on:
                        parent[other] = first
            if len(roots) > 1 and len({find(p) for p in parent}) > 1:
                bad.append(f"{name}: {len({find(p) for p in parent})} pieces")
        return bad

    def shapes(self, technology):
        """Every wire and every pad of a via as a rectangle on its layer, with its net."""
        out = {k: [] for k in range(len(LAYERS))}
        half = [round(technology.width[layer] * self.unit / 2) for layer in LAYERS]
        pads = {via: [(LAYERS.index(layer), [round(v * self.unit) for v in box]) for layer, box in s.items()]
                for via, s in technology.vias.items()}
        for number_, (_, _, paths) in enumerate(self.nets.values()):
            for path in paths:
                for a, b in zip(path, path[1:]):
                    if len(b) == 4:
                        for layer, (x0, y0, x1, y1) in pads[b[3]]:
                            out[layer].append((b[1] + x0, b[2] + y0, b[1] + x1, b[2] + y1, number_))
                    else:
                        h = half[b[0]]
                        out[b[0]].append((min(a[1], b[1]) - h, min(a[2], b[2]) - h, max(a[1], b[1]) + h,
                                          max(a[2], b[2]) + h, number_))
        return out

    def too_close(self, technology, tile=4000):
        """Pairs of rectangles of different nets on one metal layer that are closer than the
        smallest spacing of the layer, and the pairs compared: neighbours in tiles of 4 um."""
        bad, compared, names = [], 0, list(self.nets)
        for layer, boxes in self.shapes(technology).items():
            if layer == 0 or not boxes:
                continue
            b = np.array(boxes, dtype=np.int64)
            gap = round(technology.spacing[LAYERS[layer]] * self.unit)
            lo, hi = (b[:, :2] - gap) // tile, (b[:, 2:4] + gap) // tile
            count = (hi - lo + 1).prod(axis=1)
            index = np.repeat(np.arange(len(b)), count)
            k = np.arange(len(index)) - np.repeat(np.cumsum(count) - count, count)
            wide = (hi - lo + 1)[index, 0]
            key = (lo[index, 0] + k % wide) * 1_000_000 + lo[index, 1] + k // wide
            order = np.argsort(key, kind="stable")
            key, index = key[order], index[order]
            step = 1
            while step < len(key):
                same = key[step:] == key[:-step]
                if not same.any():
                    break
                i, j = index[:-step][same], index[step:][same]
                other = b[i, 4] != b[j, 4]
                i, j = i[other], j[other]
                compared += len(i)
                apart = np.maximum(np.maximum(b[i, :2], b[j, :2]) - np.minimum(b[i, 2:4], b[j, 2:4]), 0)
                near = (apart ** 2).sum(axis=1) < gap ** 2
                bad += [(LAYERS[layer], names[b[p, 4]], names[b[q, 4]]) for p, q in zip(i[near], j[near])]
                step += 1
        return bad, compared


# ---- timing: my scripts, the delays, the clock tree ----------------------------------------

def shorter_wires(text, k):
    """The extracted wires with k times their length: every capacitance and every resistance."""
    text = re.sub(r"^(\*D_NET \S+ )(\S+)$", lambda m: f"{m[1]}{float(m[2]) * k:.6g}", text, flags=re.M)
    return re.sub(r"^(\d+ (?:\S+ )+)(\S+) ?$", lambda m: f"{m[1]}{float(m[2]) * k:.6g}", text, flags=re.M)


def sta_lines(circuit, library, constraints=True, spef=""):
    """Library, netlist, clock, ports and wires; other wires than those of the layout, or None."""
    lines = [f"read_liberty {library}", f"read_verilog {circuit.routed}", f"link_design {circuit.top}",
             f"create_clock -name clk -period {CLOCK_NS} [get_ports clk]", "set_propagated_clock [all_clocks]"]
    if constraints:
        lines += ["set ports [all_inputs]", "set data [delete_from_list $ports [get_ports clk]]",
                  f"set_driving_cell -lib_cell {C.DRIVE} $data", f"set_load {C.LOAD} [all_outputs]",
                  f"set_input_delay {EDGE} -clock clk $data", "set_output_delay 0 -clock clk [all_outputs]"]
    return lines if spef is None else lines + [f"read_spef {spef or circuit.spef}"]


REPORTS = ["report_worst_slack -max -digits 4", "report_worst_slack -min -digits 4",
           "report_check_types -max_slew -max_capacitance -violators", "report_clock_skew -digits 4",
           "report_net -digits 5 clk", "report_parasitic_annotation"]


def my_timing(circuit, work):
    """Both corners with my scripts, and the delays of the typical corner."""
    folder = work / "sta" / circuit.slug
    body = {}
    for corner, library in (("typical", C.TYPICAL), ("slow", C.SLOW_CORNER)):
        body[corner] = sta_lines(circuit, library) + REPORTS
    same, done, marks = same_inputs(folder, [circuit.routed, circuit.spef, C.TYPICAL, C.SLOW_CORNER], str(body))
    if same:
        return
    for corner, lines in body.items():
        if corner == "typical":
            lines = lines + [f"write_sdf -divider . -digits 4 -no_timestamp -no_version {folder}/delays.sdf"]
        script = folder / f"{corner}.tcl"
        script.write_text("\n".join(lines) + "\n")
        C.sh(["sta", "-no_splash", "-exit", str(script)], folder / f"{corner}.txt")
    done.write_text(json.dumps(marks) + "\n")


PAIR_OF_DELAYS = r"\((-?[\d.]+)::(-?[\d.]+)\) \((-?[\d.]+)::(-?[\d.]+)\)"


class Delays:
    """The delays of a circuit as OpenSTA writes them: of every wire, from an output or an input port
    to a pin, and of every path through a cell; rise and fall, the smallest and the largest."""

    def __init__(self, text):
        self.text = text
        self.wire, self.cell, self.behind = {}, {}, {}
        for a, b, *v in re.findall(rf"\(INTERCONNECT (\S+) (\S+) {PAIR_OF_DELAYS}\)", text):
            a, b = a.replace("\\", ""), b.replace("\\", "")
            self.wire[b] = a, [float(x) for x in v]
            self.behind.setdefault(a, []).append(self.wire[b][1])
        for name, body in re.findall(r"\(INSTANCE (\S+)\)(.*?)\n \)", text, re.S):
            self.cell[name.replace("\\", "")] = [(i, o, [float(x) for x in v]) for i, o, *v in re.findall(
                rf"\(IOPATH (\S+) (\S+) {PAIR_OF_DELAYS}\)", body)]

    def mean(self, output):
        """Mean delay (rise, fall) of the wires behind an output."""
        rows = self.behind.get(output)
        return [sum(r[k] for r in rows) / len(rows) for k in (0, 2)] if rows else [0.0, 0.0]

    def for_the_simulation(self):
        """The delays as the simulator takes them: the mean delay of the wires behind an output on
        every path of its cell, one number for smallest, typical and largest."""
        out, name = [], None
        for line in self.text.split("\n"):
            if line.startswith(" (CELL") and not line.startswith(" (CELLTYPE"):
                start = len(out)
            found = re.match(r"\s*\(INSTANCE ?(\S*?)\)", line)
            if found:
                name = found[1].replace("\\", "")
            if line.lstrip().startswith("(INTERCONNECT"):
                continue
            found = re.match(rf"(\s*\(IOPATH \S+ (\S+)) {PAIR_OF_DELAYS}\)$", line)
            if found:
                rise, fall = self.mean(f"{name}.{found[2]}")
                a, b = float(found[3]) + rise, float(found[5]) + fall
                line = f"{found[1]} ({a:.4f}:{a:.4f}:{a:.4f}) ({b:.4f}:{b:.4f}:{b:.4f}))"
            out.append(line)
            if line == " )" and name == "":              # the block of the whole circuit holds wires only
                del out[start:]
                name = None
        return "\n".join(out)


def clock_arrivals(netlist, tree, delays):
    """Time of the rising edge at every clock pin after the edge at the clock input (ns), summed over
    the wires, buffers and clock gates on its way; the largest at each step."""
    done = {}

    def at(name, pin):
        key = f"{name}.{pin}"
        if key not in done:
            source, wire = delays.wire[key]
            done[key] = wire[1] + (0.0 if source == "clk" else through(source))
        return done[key]

    def through(output):
        name = output.rsplit(".", 1)[0]
        kind = netlist.of(name)
        pin = "CLK" if kind.is_gate else kind.inputs[0]
        path = next(v for i, _, v in delays.cell[name] if i == pin)
        return at(name, pin) + path[1]
    return {name: at(name, pin) for name, pin in tree.pins}


def skew(netlist, arrival):
    """The largest difference (by its size) of arrival between two clock pins with logic from the
    first, a flip-flop, to the second, a flip-flop or a clock gate, and the two: the earliest and the
    latest start in front of every net are carried through the logic."""
    nothing = ((math.inf, ""), (-math.inf, ""))
    starts = {}

    def of(bit):
        stack = [bit]
        while stack:
            net = stack[-1]
            if net in starts:
                stack.pop()
                continue
            found = netlist.driver.get(net)
            if found is None or found[0] == "input":
                starts[net] = nothing
            elif netlist.of(found[0]).clock:
                starts[net] = ((arrival[found[0]], found[0]),) * 2
            else:
                kind, pins = netlist.of(found[0]), netlist.cells[found[0]][1]
                before = [netlist.net(pins[p]) for p in kind.inputs if pins.get(p) is not None]
                missing = [b for b in before if b not in starts]
                if missing:
                    stack += missing
                    continue
                starts[net] = (min((starts[b][0] for b in before), default=nothing[0]),
                               max((starts[b][1] for b in before), default=nothing[1]))
            stack.pop()
        return starts[bit]
    best = (0.0, "", "")
    for name in arrival:
        kind, pins = netlist.of(name), netlist.cells[name][1]
        for pin in kind.inputs:
            if pin != "CLK" and pins.get(pin) is not None:
                for start, first in of(netlist.net(pins[pin])):
                    if first and abs(start - arrival[name]) > abs(best[0]):
                        best = start - arrival[name], first, name
    return best


def skew_of(text):
    """Arrival at the first and at the second clock pin of the report of the skew, and the skew."""
    found = re.search(r"^ *(-?[\d.]+) source latency (\S+)/CLK \^\n *(-?[\d.]+) target latency (\S+)/CLK \^\n"
                      r".*\n-+\n *(-?[\d.]+) setup skew", text, re.M)
    if not found:
        return np.nan, "", np.nan, "", np.nan
    return float(found[1]), found[2].replace("\\", ""), -float(found[3]), found[4].replace("\\", ""), float(found[5])


# ---- arithmetic of the checks and transforms -----------------------------------------------

VALUES = np.array(sorted({s * pow(2, k, Q) % Q for k in range(KMAX + 1) for s in (1, -1)}))
IN_VALUES = np.zeros(Q, dtype=bool)
IN_VALUES[VALUES] = True


def root(n):
    return pow(OMEGA, 256 // n, Q)


def transform(x, n):
    """x (one input a row) times w^(jk)."""
    power = np.array([pow(root(n), e, Q) for e in range(n)], dtype=np.int64)
    return x @ power[np.outer(np.arange(n), np.arange(n)) % n] % Q


def decide(y, x, n, refs, pairs, half_turn=True):
    """The decision of a check on each output y with the inputs x of its references: verdict (0
    clean, 1 corrected, 2 rejected), corrections, and coordinate and value of each. I search all
    places: one wrong coefficient of any value, and with `pairs` two with values in A; rule 7 gives
    up what has s1 = s3 = 0 and another syndrome."""
    w = root(n)
    g = np.array([[pow(w, (-r * k) % n, Q) for k in range(n)] for r in range(refs)], dtype=np.int64)
    s = (y @ g.T - n * x[:, :refs]) % Q
    inverse = np.array([0] + [pow(v, Q - 2, Q) for v in range(1, Q)], dtype=np.int64)
    out = np.zeros((len(y), 6), dtype=np.int64)
    i, j = np.triu_indices(n, 1)
    for row, v in zip(out, s):
        if not v.any():
            continue
        row[0] = 2
        single = np.flatnonzero((g * v[0] % Q == v[:, None]).all(axis=0)) if v[0] else []
        if len(single):
            row[:4] = 1, 1, single[0], v[0]
        elif pairs and not (half_turn and v[1] == v[3] == 0):
            # e_i + e_j = s0, e_i g_i + e_j g_j = s1
            a = (v[1] - v[0] * g[1, j]) % Q * inverse[(g[1, i] - g[1, j]) % Q] % Q
            b = (v[0] - a) % Q
            good = IN_VALUES[a] & IN_VALUES[b] & (a != 0) & (b != 0)
            for r in (2, 3):
                good &= (a * g[r, i] + b * g[r, j]) % Q == v[r]
            found = np.flatnonzero(good)
            if len(found) > 1:
                raise ValueError("two pairs with the same four syndromes")
            if len(found):
                k = found[0]
                row[:] = 1, 2, i[k], a[k], j[k], b[k]
    return out


# ---- my driver: the inputs of a circuit as a list of times and values ----------------------

BENCH = """`timescale 1ns / 1ps
module bench;
    reg clk = 0;
    reg [{wide}:0] in = 0;
    wire [{out}:0] out;
    {top} DUT (.clk(clk){ports});
    always #5 clk = ~clk;
    reg [2047:0] name;
    reg [{wide}:0] value;
    integer events, at, now = 0, from, to;
    initial if ($value$plusargs("SDF=%s", name)) $sdf_annotate(name, DUT);
    initial begin
        if ($value$plusargs("EVENTS=%s", name)) events = $fopen(name, "r");
        while ($fscanf(events, "%d %h", at, value) == 2) begin
            #((at - now) / 1000.0) in = value;
            now = at;
        end
    end
    always @(posedge clk) $display("O %h", out);
    initial begin
        if (!$value$plusargs("FROM=%d", from) || !$value$plusargs("TO=%d", to)) $finish(0);
        if ($value$plusargs("VCD=%s", name)) $dumpfile(name);
        #(from / 1000.0) $dumpvars(0, DUT);
        #((to - from) / 1000.0) $dumpflush;
        $finish(0);
    end
endmodule
"""
FIRST_EDGE, AFTER = 5000, 350                   # ps: the first rising edge, the inputs after an edge


class Drive:
    """What I put on the inputs of a circuit: (time in ps, port, value), the window whose activity
    counts, and its length in cycles."""

    def __init__(self, netlist):
        ports = {p: v for p, v in netlist.ports.items() if p not in ("VDD", "VSS", "clk")}
        self.inputs = [(p, len(b)) for p, (d, b) in ports.items() if d == "input"]
        self.outputs = [(p, len(b)) for p, (d, b) in ports.items() if d == "output"]
        self.events, self.window = [(40000, "rst_n", 1)], None
        self.top = netlist.top

    def put(self, time_ps, **values):
        self.events += [(time_ps, port, int(v)) for port, v in values.items()]

    def bench(self):
        text, at, parts = [], 0, {}
        for group, bus in ((self.outputs, "out"), (self.inputs, "in")):
            at = 0
            for port, n in reversed(group):
                parts[port] = f", .{port}({bus}[{at + n - 1}:{at}])"
                at += n
            text.append(at)
        return BENCH.format(out=text[0] - 1, wide=text[1] - 1, top=self.top, ports="".join(parts.values()))

    def lines(self):
        now, out = dict.fromkeys((p for p, _ in self.inputs), 0), []
        for time_ps, group in itertools.groupby(sorted(self.events, key=lambda e: e[0]), key=lambda e: e[0]):
            for _, port, value in group:
                if port in now:
                    now[port] = value
            word = 0
            for port, n in self.inputs:
                word = word << n | now[port]
            out.append(f"{time_ps} {word:x}")
        return "\n".join(out) + "\n"

    def read(self, text):
        """The outputs just before every rising edge, a column for every port; x reads as -1."""
        rows = re.findall(r"^O (\S+)", text, re.M)
        out, at = {}, 0
        for port, n in reversed(self.outputs):
            out[port] = np.array([-1 if "x" in r else int(r, 16) >> at & ((1 << n) - 1) for r in rows])
            at += n
        return out


def edge(cycle):
    """The inputs of a cycle: 0.35 ns after its rising edge."""
    return FIRST_EDGE + 1000 * CLOCK_NS * cycle + AFTER


def stream_drive(netlist, y, x, period):
    """A check: the inputs x of a transform one cycle before its begin, the begin at the falling
    edge, then the coefficients from the last index down. The window: from the second begin to the
    last one. Also how I read the verdicts from the outputs."""
    drive, n = Drive(netlist), y.shape[1]
    for c in range(len(y)):
        start = 5 + c * period
        drive.put(edge(start), **{f"x{r}": v for r, v in enumerate(x[c])})
        drive.put(edge(start) - AFTER + 5000, begin_t=1)
        drive.put(edge(start + 1), begin_t=0)
        for k in range(n):
            drive.put(edge(start + 1 + k), y_valid=1, y=y[c, n - 1 - k])
        drive.put(edge(start + 1 + n), y_valid=0)
    falling = FIRST_EDGE + 5000 + 10000 * 5
    drive.window = falling + 10000 * period, falling + 10000 * period * (len(y) - 1), period * (len(y) - 2)

    def verdicts(out):
        """Verdict, corrections, and coordinate and value of each, as decide() gives them; and the
        cycles from the last coefficient of the transform to the verdict."""
        rows = np.flatnonzero(out["valid"] == 1)
        rows = rows[rows > 4]
        got = np.zeros((len(rows), 6), dtype=np.int64)
        got[:, 0] = np.where(out["clean"][rows] == 1, 0, 2)
        if "corrected" in out:
            repaired = out["corrected"][rows] == 1
            pair = repaired & (out["two"][rows] == 1) if "two" in out else 0 * repaired
            got[repaired, 0] = 1
            got[:, 1] = repaired * (1 + pair)
            for k, port in enumerate(("location", "repair_value", "location2", "repair_value2")):
                if port in out:
                    got[:, 2 + k] = np.where(repaired if k < 2 else pair, out[port][rows], 0)
        return got, rows - (5 + np.arange(len(rows)) * period + n) - 1
    return drive, verdicts


def reduce_drive(netlist, s, block, period):
    """The reduction: blocks of inputs, one a cycle, a block every `period` cycles."""
    drive = Drive(netlist)
    blocks = s.reshape(-1, block)
    for b, row in enumerate(blocks):
        start = 4 + b * period
        for k, v in enumerate(row.tolist()):
            drive.put(edge(start + k), in_valid=1, s=v)
        drive.put(edge(start + block), in_valid=0)
    drive.window = edge(4), edge(4 + len(blocks) * period), len(blocks) * period
    return drive, lambda out: out["r"][np.flatnonzero(out["out_valid"] == 1)]


def buffer_drive(netlist, y, repairs, period):
    """The buffer: the words from the last index down, two cycles for repairs, then all reads."""
    drive, n = Drive(netlist), y.shape[1]
    for c in range(len(y)):
        start = 4 + c * period
        for k in range(n):
            drive.put(edge(start + k), wr_valid=1, wr_index=n - 1 - k, wr_data=y[c, n - 1 - k])
        drive.put(edge(start + n), wr_valid=0)
        for k, word in enumerate(repairs[2 * c:2 * c + 2].tolist()):
            drive.put(edge(start + n + k), fix_valid=word >> 23 & 1, fix_index=(word >> 13 & 255) % n,
                      fix_value=word & 8191)
        drive.put(edge(start + n + 2), fix_valid=0)
        for k in range(n):
            drive.put(edge(start + n + 2 + k), rd_index=k)
    drive.window = edge(4), edge(4 + len(y) * period), len(y) * period
    first = np.arange(len(y)) * period + 4 + n + 2
    return drive, lambda out: out["rd_data"][(first[:, None] + 1 + np.arange(n)).ravel()].reshape(-1, n)


def digital_drive(netlist, x, period, small):
    """A digital transform: two inputs a cycle, in natural order. The transform of 256 points takes
    its first pair at the falling edge."""
    drive, n = Drive(netlist), x.shape[1]
    first = 4
    for c in range(len(x)):
        start = first + c * period
        for k in range(n // 2):
            at = edge(start + k) if small or k else edge(start) - AFTER + 5000
            drive.put(at, in_valid=1, in_a=x[c, 2 * k], in_b=x[c, 2 * k + 1])
        drive.put(edge(start + n // 2), in_valid=0, **({"in_a": 0, "in_b": 0} if small else {}))
    begin = edge(first) if small else edge(first) - AFTER + 5000
    drive.window = begin, begin + 10000 * period * len(x), period * len(x)

    def words(out):
        rows = np.flatnonzero(out["out_valid"] == 1)
        return np.column_stack([out["out_a"][rows], out["out_b"][rows]]).reshape(-1, n)
    return drive, words


def drive_of(window, netlist, vectors):
    """My inputs for a window, how its outputs are read, and what they must be."""
    n = points_of(window.circuit)
    if window.what == "stream":
        refs = 4 if window.circuit in FOUR else 3
        y, x = vectors[0].reshape(-1, n), vectors[1].reshape(-1, refs)
        return (*stream_drive(netlist, y, x, window.period), expected(window, vectors))
    if window.what == "reduce":
        block = {AT_CADENCE: N, STAGE_OUT: POINTS, PASSES: N}[window.label]
        return (*reduce_drive(netlist, vectors[0], block, window.period // (2 if window.label == PASSES else 1)),
                expected(window, vectors))
    if window.what == "buffer":
        return (*buffer_drive(netlist, vectors[0].reshape(-1, n), vectors[1], window.period), expected(window, vectors))
    if window.what == "digital":
        period = TRANSFORM if n == N else window.period or ONE_AGAIN
        return (*digital_drive(netlist, vectors[0].reshape(-1, n), period, n == POINTS), expected(window, vectors))
    raise ValueError(f"no driver for {window.key}")


def expected(window, vectors):
    """The outputs of a window from its vectors, by my own model."""
    n = points_of(window.circuit)
    if window.what in STREAMS and window.circuit in CHECKS:
        refs = 4 if window.circuit in FOUR else 3
        out = decide(vectors[0].reshape(-1, n), vectors[1].reshape(-1, refs), n, refs, window.circuit in (C4, S4))
        if window.circuit in (D3, D4):
            out = np.where(out[:, :1] == 0, 0, 2) * np.array([1, 0, 0, 0, 0, 0])
        return out
    if window.what == "reduce":
        return vectors[0] % Q
    if window.what in ("buffer", "two buffers"):
        words = vectors[0].reshape(-1, n).copy()
        for c, pair in enumerate(vectors[1].reshape(-1, 2).tolist()):
            named = set()
            for word in pair:
                index = (word >> 13 & 255) % n
                if word >> 23 & 1 and index not in named:          # named twice, the first repair counts
                    words[c, index] = (words[c, index] - (word & 8191)) % Q
                    named.add(index)
        return words
    if window.what == "subtract":
        first, second = (v.reshape(-1, n) for v in vectors)
        return ((first - second) % Q)[:, ::-1].ravel()
    return transform(vectors[0].reshape(-1, n), n)


def same_inputs(folder, paths, how):
    """Whether what I made in a folder still has the same inputs; if not, the folder is emptied."""
    marks = {re.sub(r"^.*/(?=(rtl|sta|synth|build)/)", "", str(p)): C.sha256_of(Path(p)) for p in paths}
    marks["how"] = how
    done = folder / "done.json"
    if done.is_file() and json.loads(done.read_text()) == marks:
        return True, done, marks
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    return False, done, marks


def simulate(window, stem, drive, netlist, work, shorter=()):
    """A window with the routed netlist and my delays: what the bench prints, the power from the
    activity, and the switching power by my own count; the power of the same activity also with
    shorter wires, k times the length, or with none (0)."""
    circuit = CIRCUITS[window.circuit]
    folder, sdf = work / "sim" / stem, work / "sta" / circuit.slug / "delays.sdf"
    lines, bench = drive.lines(), drive.bench()
    same, done, marks = same_inputs(folder, [circuit.routed, circuit.spef, sdf, C.CELL_MODELS],
                                    lines + bench + str(drive.window) + str(shorter))
    if same:
        return
    (folder / "bench.v").write_text(bench)
    (folder / "events.txt").write_text(lines)
    (folder / "simulator.sdf").write_text(Delays(sdf.read_text()).for_the_simulation())
    vvp, vcd = folder / "sim.vvp", folder / "activity.vcd"
    C.sh(["iverilog", "-g2012", "-gspecify", "-s", "bench", "-o", str(vvp), C.PRIMITIVES,
          str(work / "cells_timing.v"), circuit.routed, str(folder / "bench.v")])
    out, err = C.sh(["vvp", "-n", str(vvp), f"+SDF={folder}/simulator.sdf", f"+EVENTS={folder}/events.txt",
                     f"+FROM={drive.window[0]}", f"+TO={drive.window[1]}", f"+VCD={vcd}"])
    (folder / "messages.txt").write_text("\n".join(
        line for line in (out + err).splitlines() if "SDF" in line and "Cannot find" not in line))
    (folder / "out.txt").write_text(out)
    counts, seconds = toggles(vcd)
    layout, tree, own = Path(circuit.spef).read_text(), ClockTree(netlist), {}
    wires = wire_capacitance(layout)
    for k in (1.0, *shorter):
        name = "power" if k == 1 else f"power_{k:g}"
        spef = "" if k == 1 else None
        if 0 < k < 1:
            spef = folder / "shorter.spef"
            spef.write_text(shorter_wires(layout, k))
        script = folder / f"{name}.tcl"
        script.write_text("\n".join(sta_lines(circuit, C.TYPICAL, constraints=False, spef=spef) + [
            f"read_vcd -scope bench/DUT {vcd}", "report_activity_annotation", "report_power -digits 6"]) + "\n")
        C.sh(["sta", "-no_splash", "-exit", str(script)], folder / f"{name}.txt")
        own[f"{k:g}"] = switching_power(netlist, tree, counts, seconds, {net: v * k for net, v in wires.items()})
        if 0 < k < 1:
            spef.unlink()
    (folder / "switching.json").write_text(json.dumps({"mW": own["1"], "seconds": seconds, "shorter": own}) + "\n")
    vvp.unlink()
    vcd.unlink()
    done.write_text(json.dumps(marks) + "\n")


# ---- the switching power by my own count ---------------------------------------------------

def toggles(path):
    """Changes between 0 and 1 of every net of the circuit in an activity file, bit by bit, and its
    length (s). A change to or from an unknown value counts half, as OpenSTA counts it; the values at
    the start of the file are no changes; the nets inside the cells are left out."""
    names, count, values, depth, unit, stamps, starting = {}, {}, {}, 0, 1.0, [], False
    with open(path) as lines:
        for line in lines:
            if line.startswith("$scope"):
                depth += 1
            elif line.startswith("$upscope"):
                depth -= 1
            elif line.startswith("$var") and depth == 2:
                _, _, width, key, name, *span = line.split()
                names[key] = name.lstrip("\\"), int(width), span[0].strip("[]") if len(span) > 1 else None
            elif line.startswith("$timescale"):
                unit = {"1ps": 1e-12, "1ns": 1e-9}[(line + next(lines)).split()[1]]
            elif line.startswith("$enddefinitions"):
                break
        single, unknown = collections.Counter(), set()
        for line in lines:
            first = line[0]
            if first in "01":
                key = line[1:-1]
                if not starting:
                    single[key] += 0.5 if key in unknown else 1
                unknown.discard(key)
            elif first in "xz":
                if not starting:
                    single[line[1:-1]] += 0.5
                unknown.add(line[1:-1])
            elif first == "#":
                stamps = [stamps[0] if stamps else int(line[1:]), int(line[1:])]
            elif first == "b":
                word, key = line[1:].split()
                if key not in names:
                    continue
                name, width, span = names[key]
                word = word.rjust(width, "0" if word[0] == "1" else word[0])
                if not starting:
                    high, low = (int(v) for v in span.split(":"))
                    step = 1 if high >= low else -1
                    for i, (a, b) in enumerate(zip(values.get(key, word), word)):
                        if a != b:
                            bit = name, high - step * i
                            count[bit] = count.get(bit, 0) + (1 if a in "01" and b in "01" else 0.5)
                values[key] = word
            elif line.startswith("$dumpvars"):
                starting = True
            elif line.startswith("$end"):
                starting = False
    for key, n in single.items():
        if key in names:
            count[names[key][0], None] = n
    return count, (stamps[1] - stamps[0]) * unit


def wire_capacitance(text):
    """The capacitance of the wires of every net (pF), with that to its neighbours."""
    names = dict(re.findall(r"^(\*\d+) (\S+)$", text[text.index("*NAME_MAP"):text.index("*D_NET")], re.M))
    out = {}
    for key, value in re.findall(r"^\*D_NET (\*\d+) (\S+)$", text, re.M):
        name = names[key]
        found = re.fullmatch(r"(.*[^\\])\[(\d+)\]", name)
        bit = (found[1], int(found[2])) if found else (name, None)
        out[bit[0].replace("\\", ""), bit[1]] = float(value)
    return out


def switching_power(netlist, tree, counts, seconds, wires):
    """C V^2 / 2 for every change of the output of a cell, C being the wires behind it and the pins
    they reach (each with the larger of its capacitances for rise and fall, as OpenSTA takes it), in
    mW, for flip-flops, logic and the clock network. The nets behind the input ports but the clock
    apart: no cell of the circuit drives them, and no report counts them."""
    out = {"Sequential": 0.0, "Combinational": 0.0, "Clock": 0.0, "Inputs": 0.0}
    clock = tree.buffers | {n for n in netlist.cells if netlist.of(n).is_gate}
    for net, (name, *_) in netlist.driver.items():
        if net == ("clk", None):
            continue
        load = wires.get(net, 0.0) + sum(max(netlist.of(c).load[p]) for c, p in netlist.loads.get(net, ()))
        kind = ("Inputs" if name == "input" else "Clock" if name in clock
                else "Sequential" if netlist.of(name).clock else "Combinational")
        out[kind] += load * 1e-12 * VDD ** 2 / 2 * counts.get(net, 0) / seconds * 1e3
    return out


# ---- what I make before the comparison -----------------------------------------------------

def content(run, path):
    """A file that I read once and do not keep, as the layouts are large."""
    return run.where(path).read_text()


def seen(run, path, how, maker):
    """What I make of one file, once; a planted copy is read anew."""
    if (path, how) not in run.memo:
        run.memo[path, how] = maker(content(run, path))
    return run.memo[path, how]


def netlist_of(run, path, library):
    return seen(run, path, "netlist", lambda text: Netlist(text, library))


def layout_facts(text, technology):
    """What the wires of a circuit show: see section C."""
    layout = Layout(text)
    length, vias = layout.length_and_vias()
    close, compared = layout.too_close(technology)
    clock = {k: v for k, v in layout.nets.items() if v[1] == "CLOCK"}
    clock_length = [0.0] * len(LAYERS)
    for _, _, paths in clock.values():
        for path in paths:
            for a, b in zip(path, path[1:]):
                if len(b) == 3:
                    clock_length[b[0]] += (abs(a[1] - b[1]) + abs(a[2] - b[2])) / layout.unit
    # the pins of every net, for the comparison with the netlist
    pins = {name: frozenset(p) for name, (p, _, _) in layout.nets.items()}
    kinds = {name: kind for name, (kind, *_) in layout.cells.items()
             if not re.search(r"__(fill|tap|decap)", kind)}
    return {"length": length, "vias": vias, "open": layout.open_nets(technology), "close": close,
            "compared": compared, "nets": len(layout.nets), "routed": sum(bool(p) for _, _, p in layout.nets.values()),
            "die": (layout.die[2] - layout.die[0]) * (layout.die[3] - layout.die[1]) / layout.unit ** 2,
            "core": layout.core_um2(), "clock length": clock_length, "pins": pins, "cells": kinds}


def layout_counts(text):
    """The passes of the detailed routing, the violations after the last one, the nets over the antenna
    limit after it, its wire length and vias."""
    def last(pattern):
        found = re.findall(pattern, text)
        return int(found[-1]) if found else -1
    return {"passes": len(re.findall(r"Start \d+(?:st|nd|rd|th) optimization iteration", text)),
            "violations": last(r"Number of violations = (\d+)"), "antenna": last(r"Found (\d+) net violations"),
            "length": last(r"Total wire length = (\d+) um"), "vias": last(r"Total number of vias = (\d+)")}


def vectors_of(run, window):
    return [C.words(run, run.path(f"rtl/{name}.hex")) for name in window.files]


def my_vectors(run, window, whole):
    """The vectors of a window of mine, the folder of its simulation, and how many outputs it holds."""
    vectors = vectors_of(run, window)
    if whole or (window.name, window.k) != FIRST_ONLY:
        return vectors, window.stem, window.count
    return [v[:points_of(window.circuit)] for v in vectors], window.stem + "_first", 1


def prepare(run, work, everything, reuse):
    """The library, the technology, my timing of all circuits and my simulations."""
    if not reuse and work.exists() and any(work.iterdir()):
        for part in ("sta", "sim", "planted"):
            shutil.rmtree(work / part, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    (work / "cells_timing.v").write_text(C.strip_timing_checks((ROOT / C.CELL_MODELS).read_text())[0])
    library = read_library(C.TYPICAL)
    technology = Technology(*((ROOT / PLATFORM / f).read_text() for f in (
        "sky130_fd_sc_hd.tlef", "sky130_fd_sc_hd_merged.lef")))
    windows = all_windows()
    mine = [w for w in windows if (w.name, w.k) in MINE
            or everything and w.what not in ("idle", "two buffers", "subtract") and w.period]
    for circuit in CIRCUITS.values():
        circuit.layout, circuit.spef = (run.path(f"records/{circuit.slug}.{e}") for e in ("def", "spef"))
        my_timing(circuit, work)
        print(f"    timed: {circuit.name}", file=sys.stderr, flush=True)
    for window in mine:
        netlist = netlist_of(run, CIRCUITS[window.circuit].routed, library)
        vectors, stem, _ = my_vectors(run, window, everything)
        drive, _, _ = drive_of(window, netlist, vectors)
        simulate(window, stem, drive, netlist, work, SHORTER if (window.name, window.k) in WIRED else ())
        print(f"    simulated: {window.name}, {window.label}", file=sys.stderr, flush=True)
    return {"library": library, "technology": technology, "windows": windows, "mine": mine,
            "all": everything}


# ---- A: files, scripts, vectors ------------------------------------------------------------

TABLES = ["layout", "timing", "energy", "one_array", "stages", "wires", "paths"]


def log_name(run):
    return f"logs/E26.3/E26.3_{run.name}.log"


def expected_files(run, facts):
    files = [run.path(f"{t}.csv") for t in TABLES] + [run.path("config.json"), log_name(run), PROTOCOL]
    for c in CIRCUITS.values():
        files += [c.netlist, c.routed, c.script, c.report, *c.timing.values(), c.spef, c.layout]
    for w in facts["windows"]:
        shorter = [w.shorter(k) for k in SHORTER] if (w.name, w.k) in WIRED else []
        files += [run.path(f"rtl/{w.lines}"), w.power, *shorter, *(run.path(f"rtl/{f}.hex") for f in w.files)]
    return list(dict.fromkeys(files + [E10_1, E10_1_PROTOCOL, f"{E27_2}/staged.csv", *(
        f"{e}/{t}.csv" for e in (E26_1, E26_2, E27_2) for t in ("energy", "implementation")), *(
        f"{e}/system.csv" for e in (E26_2, E27_2, E29))]))


def script_of(text, circuit):
    """A layout script without the names of its circuit and of its clock nets."""
    text = text.replace(circuit.netlist, "NETLIST").replace(f"link_design {circuit.top}\n", "link_design TOP\n")
    return re.sub(r"clk_nets \{[^}]*\}", "clk_nets {CLOCKS}", text.replace(circuit.slug, "CIRCUIT"))


def check_plan(report, run, facts):
    report.say("A. files, layout scripts, vectors")
    stored = json.loads(run.text(run.path("config.json")))
    marks = {**stored["files"], **{f"{PLATFORM}/{f}": v for f, v in stored["technology_files"].items()}}
    changed = [p for p, v in marks.items() if C.sha256_of(run.where(p)) != v]
    routed = [c.name for c in CIRCUITS.values() if c.routed not in marks or c.netlist not in marks]
    report.count(HASHES, len(marks), len(changed) + len(routed), ", ".join((changed + routed)[:3]))
    bodies = {c.name: script_of(run.text(c.script), c) for c in CIRCUITS.values()}
    usual = collections.Counter(bodies.values()).most_common(1)[0][0]
    report.count("layout scripts: the same for every circuit, but for its names and its clock nets", len(bodies),
                 sum(b != usual for b in bodies.values()), ", ".join(n for n, b in bodies.items() if b != usual))
    wanted = {"a square core filled to 30 %": f"-utilization {UTILISATION} -aspect_ratio 1 ",
              "placement with a density of 0.5": f"global_placement -density {DENSITY} ",
              "slopes and loads repaired": "\nrepair_design\n", "a clock tree": "\nclock_tree_synthesis ",
              "setup repaired": "\nrepair_timing -setup", "hold repaired to 0.25 ns":
              f"\nrepair_timing -hold -hold_margin {HOLD_MARGIN}\n", "antenna diodes": "\nrepair_antennas ",
              "signals on metal 1 to 5, the clock on 3 to 5": "-signal met1-met5 -clock met3-met5\n",
              "power straps": "\npdngen\n", "extracted wires": "\nwrite_spef "}
    report.count("the settings of the protocol are in the script", len(wanted),
                 sum(v not in usual for v in wanted.values()), ", ".join(k for k, v in wanted.items() if v not in usual))
    bad, trees = [], 0
    for c in CIRCUITS.values():
        netlist = netlist_of(run, c.netlist, facts["library"])
        tree = ClockTree(netlist)
        many = {g for g, n in tree.sinks().items() if n > TREE_ABOVE and g != "clk"}
        named = re.search(r"clk_nets \{([^}]*)\}", run.text(c.script))[1].replace("\\", "").split()
        gates = set()
        for name in named:
            found = re.fullmatch(r"(.*)\[(\d+)\]", name)
            bit = (name, None) if (name, None) in netlist.driver or not found else (found[1], int(found[2]))
            gates.add(netlist.source(bit, through=False)[0])
        trees += len(gates)
        if gates != many | {"input"}:
            bad.append(c.name)
    report.count(f"a clock tree for the clock and for every clock gate with more than {TREE_ABOVE} clock pins "
                 "behind it, for no other", trees, len(bad), ", ".join(bad))
    folders = [f"{e}/rtl" for e in (E26_1, E26_2, E27_2)]
    names = sorted({f for w in facts["windows"] for f in w.files})
    differ = []
    for name in names:
        old = [f"{d}/{name}.hex" for d in folders if (ROOT / d / f"{name}.hex").is_file()]
        if not old or any(run.text(p) != run.text(run.path(f"rtl/{name}.hex")) for p in old):
            differ.append(name)
    report.count("the vectors of the windows are those of E26.1, E26.2 and E27.2", len(names), len(differ),
                 ", ".join(differ[:3]))


# ---- B: the logic --------------------------------------------------------------------------

def rows_by(run, name, *keys):
    return {tuple(r[k] for k in keys) if len(keys) > 1 else r[keys[0]]: r
            for r in table_of_run(run, name)}


def table_of_run(run, name):
    return table(run, run.path(f"{name}.csv"))


def check_logic(report, run, facts, state):
    report.say("B. the logic of every routed netlist against the netlist before the layout; its cells")
    library, rows = facts["library"], rows_by(run, "layout", "circuit")
    report.equal("layout.csv: the 15 circuits of the protocol", sorted(CIRCUITS), sorted(rows))
    mine, theirs, differ, pins, clocks, lost, kinds, sizes = [], [], [], 0, [], 0, collections.Counter(), []
    state["cells"] = {}
    for c in CIRCUITS.values():
        before = netlist_of(run, c.netlist, library)
        after = netlist_of(run, c.routed, library)
        key = c.routed, ("logic", id(before))
        if key not in run.memo:
            run.memo[key] = compare_logic(before, after), ClockTree(before), ClockTree(after)
        (found, compared, seen_, new), old_tree, tree = run.memo[key]
        differ += [f"{c.name}: {d}" for d in found]
        pins += seen_
        # the root of the clock of every flip-flop and clock gate, through the tree
        clocks += [f"{c.name}: {n}" for n, _ in old_tree.pins
                   if n not in tree.way or old_tree.root(n) != tree.root(n)]
        clocks += [f"{c.name}: no way to the clock"] * (not tree.reaches_the_input())
        state["clock pins"] = state.get("clock pins", 0) + len(old_tree.pins)
        lost += sum(n not in after.cells for n in before.cells)
        in_tree = [n for n in new if n in tree.buffers]
        diodes = [n for n in new if not after.of(n).outputs]
        rest = [n for n in new if n not in tree.buffers and after.of(n).outputs]
        kinds.update(after.cells[n][0].removeprefix(LIBRARY_HEAD) for n in rest)
        area = lambda net, names: sum(net.of(n).area for n in names)
        mine.append([len(before.cells), area(before, before.cells), area(after, after.cells), len(in_tree),
                     area(after, in_tree), len(rest), area(after, rest), len(diodes), area(after, diodes), compared,
                     len(found)])
        row = rows.get(c.name, {})
        theirs.append([number(row.get(k)) for k in LOGIC_COLUMNS])
        state["cells"][c.name] = dict(zip(LOGIC_COLUMNS, mine[-1]))
        state["constant cells"] = state.get("constant cells", 0) + sum(not after.of(n).inputs for n in new)
        per_tree = collections.Counter()
        for b in tree.buffers:
            per_tree[tree.root_of_buffer(b)] += 1
        sizes += [(n, c.name, root_) for root_, n in per_tree.items()]
    report.count("G2: every cell but the buffers does the same and every input, every output port is driven by the "
                 "same cell or port", pins, len(differ), ", ".join(differ[:3]))
    report.count("the clock of every flip-flop and clock gate comes through the tree from the same clock gate or "
                 "from the input", state["clock pins"], len(clocks), ", ".join(clocks[:3]))
    report.close("layout.csv: cells and areas before and after, clock buffers, other new cells, diodes and their areas "
                 "(um2), cells compared, differences", mine, theirs, 0.5e-2 + 1e-6)
    state["G2"] = not differ and not clocks
    state["trees"] = sizes
    report.say(f"    new cells outside the clock trees: {dict(kinds.most_common())}; constant cells: "
               f"{state['constant cells']}; cells of the netlists that are gone: {lost}; the smallest clock tree has "
               f"{min(sizes)[0]} buffers, the largest {max(sizes)[0]}")


LOGIC_COLUMNS = ["cells_before", "area_before_um2", "area_um2", "clock_buffers", "clock_buffer_area_um2",
                 "other_new_cells", "other_new_area_um2", "antenna_diodes", "diode_area_um2", "cells_compared",
                 "logic_differences"]


# ---- C: the wires --------------------------------------------------------------------------

def check_wires(report, run, facts, state):
    report.say("C. the wires of every circuit in its DEF, and the counts of its layout report")
    rows = rows_by(run, "layout", "circuit")
    mine, theirs, opens, close, wrong, nets, pairs, pins, state["wires"] = [], [], [], [], [], 0, 0, 0, {}
    for c in CIRCUITS.values():
        w = seen(run, c.layout, "wires", lambda text: layout_facts(text, facts["technology"]))
        counts = seen(run, c.report, "counts", layout_counts)
        state["wires"][c.name] = w, counts
        nets, pairs = nets + w["routed"], pairs + w["compared"]
        opens += [f"{c.name}: {o}" for o in w["open"]]
        close += [f"{c.name}: {o}" for o in w["close"]]
        after = netlist_of(run, c.routed, facts["library"])
        # what the DEF connects is what the netlist connects
        want = {name: kind for name, (kind, _) in after.cells.items()}
        wrong += [f"{c.name}: cells"] * (want != w["cells"])
        joined = {}
        for net, (name, *pin) in after.driver.items():
            if name == "input":
                joined.setdefault(net, set()).add(("PIN", spelled(net)))
            else:
                joined.setdefault(net, set()).add((name, pin[0]))
        for net, loads in after.loads.items():
            joined.setdefault(net, set()).update(loads)
        for direction, bits in after.ports.values():
            if direction == "output":
                for bit in bits:
                    joined.setdefault(after.net(bit), set()).add(("PIN", spelled(bit)))
        theirs_ = {p for p in w["pins"].values() if len(p) > 1}
        ours = {frozenset(p) for p in joined.values() if len(p) > 1}
        pins += sum(map(len, ours))
        wrong += [f"{c.name}: {sorted(p)[:2]}" for p in ours ^ theirs_]
        row = rows.get(c.name, {})
        mine.append([w["die"], sum(w["length"]), w["vias"], counts["passes"], counts["violations"], counts["antenna"],
                     counts["length"], counts["vias"]])
        theirs.append([number(row.get(k)) for k in ("die_um2", "wire_length_um", "vias", "routing_passes",
                                                    "routing_violations", "antenna_violations", "wire_length_um",
                                                    "vias")])
    report.count("the DEF holds the cells of the routed netlist and joins the pins that it joins", pins, len(wrong),
                 ", ".join(wrong[:3]))
    report.count("every net with two or more pins is one piece of metal that lies on each of its pins", nets,
                 len(opens), ", ".join(opens[:3]))
    report.count("no two nets closer than the smallest spacing of the layer (pairs of wires in one tile of 4 um)",
                 pairs, len(close), ", ".join(close[:3]))
    report.close("layout.csv: die (um2), wire length (um), vias as I add them up; passes, violations and nets over the "
                 "antenna limit of the reports, their wire length and vias", mine, theirs,
                 [0.05 + 1e-6, 1.0, 0, 0, 0, 0, 0, 0])
    left = [c for c, (_, n) in state["wires"].items() if n["violations"]]
    report.count("G1: no violation left after the last pass of the router", len(CIRCUITS), len(left), ", ".join(left))
    state["G1"] = not left and not opens and not close
    core = {c: w["core"] for c, (w, _) in state["wires"].items()}
    fill = {k: [state["cells"][c][k] / core[c][0] * 100 for c in CIRCUITS] for k in ("area_before_um2", "area_um2")}
    square = max(abs(v[1] / v[2] - 1) for v in core.values())
    report.count("the cells of every netlist fill 30 to 31 % of its core, which is square within one row",
                 len(CIRCUITS), sum(not 30 <= v < 31 for v in fill["area_before_um2"]) + (square > 0.02))
    state["fill"] = fill
    length = np.sum([w["length"] for w, _ in state["wires"].values()], axis=0)
    clock = np.sum([w["clock length"] for w, _ in state["wires"].values()], axis=0)
    state["clock on 3 to 5"] = clock[3:].sum() / clock.sum()
    antenna = {c: n["antenna"] for c, (_, n) in state["wires"].items()}
    report.say(f"    cells fill {min(fill['area_before_um2']):.1f} to {max(fill['area_before_um2']):.1f} % of the core "
               f"before and {min(fill['area_um2']):.1f} to {max(fill['area_um2']):.1f} % after the layout; share of the "
               f"wires on metal 1 to 5: {', '.join(f'{v:.3f}' for v in length[1:] / length.sum())}; of the clock nets "
               f"{', '.join(f'{v:.3f}' for v in clock[1:] / clock.sum())}; nets over the antenna limit: "
               f"{sum(v > 0 for v in antenna.values())} circuits, {min(v for v in antenna.values() if v)} to "
               f"{max(antenna.values())}, {sum(antenna.values())} in all")


def spelled(bit):
    return bit[0] if bit[1] is None else f"{bit[0]}[{bit[1]}]"


# ---- D: timing -----------------------------------------------------------------------------

TIMING = ["setup_slack_ns", "hold_slack_ns", "max_transition_violations", "max_capacitance_violations",
          "clock_latency_ns", "clock_skew_ns", "clock_needed_slow_corner_ns", "hold_slack_slow_corner_ns",
          "transition_violations_slow_corner", "capacitance_violations_slow_corner", "nets_with_wire_delay",
          "longest_wire_delay_ns", "clock_pin_net_mW"]


def clock_mw(text):
    """The clock net in front of the first buffer: C V^2 f with the mean of its capacitances."""
    return C.clock_net(text)[0] * VDD ** 2 / CLOCK_NS


def timing_of(typical, slow, delays):
    """The columns of timing.csv: as latency the later of the two clock pins of the largest skew."""
    first, _, second, _, difference = skew_of(typical)
    latency, difference = max(first, second), abs(difference)
    behind = [delays.mean(output) for output in delays.behind if "." in output]
    return [C.worst(typical, "max"), C.worst(typical, "min"), *C.violators(typical), latency, difference,
            CLOCK_NS - C.worst(slow, "max"), C.worst(slow, "min"), *C.violators(slow), len(behind),
            max(map(max, behind)), clock_mw(typical)]


def check_timing(report, run, facts, state):
    report.say("D. timing with the extracted wires and the clock through its tree")
    rows = rows_by(run, "timing", "circuit")
    names = list(CIRCUITS)
    report.equal("timing.csv: the 15 circuits", names, [c for c in CIRCUITS if c in rows])
    mine, reports, theirs, paths, sums, state["timing"], state["slow pins"] = [], [], [], [], [], {}, {}
    for name in names:
        c = CIRCUITS[name]
        text = {k: run.text(f"work/sta/{c.slug}/{k}.txt") for k in ("typical", "slow")}
        delays = seen(run, f"work/sta/{c.slug}/delays.sdf", "delays", Delays)
        mine.append(timing_of(text["typical"], text["slow"], delays))
        # the reports of the run, with my delays for the two columns on wires
        reports.append(timing_of(content(run, c.timing["typical"]), content(run, c.timing["slow"]), delays))
        theirs.append([number(rows[name].get(k)) for k in TIMING])
        netlist = netlist_of(run, c.routed, facts["library"])
        key = c.routed, "arrivals"
        if key not in run.memo:
            arrival = clock_arrivals(netlist, ClockTree(netlist), delays)
            run.memo[key] = arrival, skew(netlist, arrival)
        arrival, (own, _, _) = run.memo[key]
        first, a, second, b, difference = skew_of(text["typical"])
        sums.append([arrival[a], arrival[b], abs(own)])
        paths.append([first, second, abs(difference)])
        flops = [v for n, v in arrival.items() if netlist.of(n).is_flop]
        state["timing"][name] = {"latest": max(arrival.values()), "first flop": min(flops), "to a gate":
                                 netlist.of(b).is_gate, "column": max(first, second), "skew": difference,
                                 "longest wire": max(v[k] for o, r in delays.behind.items() if "." in o for v in r
                                                     for k in (1, 3)), "mean wire": mine[-1][11],
                                 "port wire": max(v[k] for o, r in delays.behind.items() if "." not in o for v in r
                                                  for k in (1, 3))}
        state["slow pins"][name] = C.violators(text["slow"])
    half = [0.5e-4 + 1e-9] * 2 + [0, 0] + [0.5e-4 + 1e-9] * 4 + [0, 0, 0, 0.5e-4 + 1e-9, 0.5e-6 + 1e-9]
    report.close("timing.csv from the reports of the run (slacks, pins above the limits, the later clock pin "
                 "of the largest skew, its size, the clock of the slow corner, wires, the clock net at the input)", reports, theirs, half)
    report.close("the same from my timing of every circuit at both corners", mine, theirs, half)
    report.close("latency of the two clock pins of the largest skew, and the skew over all pairs with logic between "
                 "them, summed along the tree from the delays (ns)", sums, paths, 1.6e-4 * 2)
    good = [m[0] >= 0 and m[1] >= 0 and m[2] == m[3] == 0 for m in mine]
    report.count("G3: setup and hold met at 10 ns at the typical corner, no pin above the limits", len(good),
                 good.count(False))
    state["G3"] = all(good) and len(good) == len(CIRCUITS)
    t = state["timing"]
    report.say("    longest latency of a flip-flop, ns (the column clock_latency_ns in brackets): "
               + "; ".join(f"{n} {v['latest']:.4f} ({v['column']:.4f})" for n, v in t.items()))
    report.say(f"    the largest skew ends at a clock gate in {sum(v['to a gate'] for v in t.values())} of {len(t)} "
               f"circuits; longest delay of a wire behind a cell {max(v['longest wire'] for v in t.values()):.4f} ns, "
               f"mean over its pins {max(v['mean wire'] for v in t.values()):.4f}, behind an input port with its driver "
               f"{max(v['port wire'] for v in t.values()):.4f} (not in the simulation)")
    report.say("    pins above the limits of transition and of capacitance at the slow corner: "
               + "; ".join(f"{n} {v[0]} and {v[1]}" for n, v in state["slow pins"].items()))


# ---- E: outputs and energies ---------------------------------------------------------------

def compare_lines(run, window, text):
    """The lines of a window against my model: values compared, values that differ, outputs that differ
    as the run counts them, and the cycles of the window."""
    key = window.files[0], window.circuit, window.what
    if (run.path(f"rtl/{key[0]}.hex"), key) not in run.memo:
        run.memo[run.path(f"rtl/{key[0]}.hex"), key] = expected(window, vectors_of(run, window))
    model = run.memo[run.path(f"rtl/{key[0]}.hex"), key]
    text = "\n".join(line for line in text.splitlines() if "SDF" not in line)
    n = points_of(window.circuit)
    if window.what == "idle":
        found, strange = C.lines_of(text, {"T": 2, "W": 1})
        cycles = C.first(found["T"] or found["W"])
        return 1, strange + (cycles != IDLE), strange, cycles
    if window.circuit in CHECKS:
        width = 8 if window.circuit in (C4, S4) else 5
        found, strange = C.lines_of(text, {"C": width, "W": 1})
        got = np.array(found["C"], dtype=np.int64).reshape(-1, width)
        want = model[:len(got)] if width == 8 else model[:len(got)][:, [0, 2, 3]]
        wrong = int(np.count_nonzero((got[:, 1:-1] != want).any(axis=1)))
        cycles = C.first(found["W"])
        spaced = window.period and window.period > n + 1
        least = window.count - (0 if spaced else 1)
        differ = wrong + strange + int(not least <= len(got) <= window.count + 1)
        differ += int(np.count_nonzero(got[:, 0] != np.arange(len(got))))
        if spaced:
            # the verdicts whose cycle lies between the second begin and the last one
            at = (got[:, 0] - 1) * window.period + n + got[:, -1]
            differ += int(cycles != window.count * window.period)
            differ += abs(int(np.count_nonzero((at >= 0) & (at < cycles))) - window.count)
        return got.size + 1, differ, wrong, cycles
    letter, width = {"reduce": ("R", 1), "subtract": ("R", 1), "buffer": ("B", n + 1), "two buffers": ("B", n + 1),
                     "digital": ("Y", n + 1)}[window.what]
    found, strange = C.lines_of(text, {letter: width, "T": 2, "W": 1})
    got = np.array(found[letter], dtype=np.int64).reshape(-1, width)
    if width == 1:
        got = got.ravel()
        values, wrong, _ = C.difference(model, got)
    else:
        same = model.shape == got[:, 1:].shape and np.array_equal(got[:, 0], np.arange(len(got)))
        wrong = int(np.count_nonzero((model != got[:, 1:]).any(axis=1))) if same else len(model)
        values = model.size
    cycles = C.first(found["W"])
    closing = {"two buffers": (window.count - 1) * (window.period or 0) + VERDICT + 2 + N,
               "digital": window.count * (TRANSFORM if n == N else window.period or ONE_AGAIN)}.get(
        window.what, window.count * (window.period or 0))
    return values + 1, wrong + strange + int(cycles != closing), wrong, cycles


def before_of(run, window):
    """The energy of a window before the layout, with the delays of the cells, from its own table."""
    for row in table(run, f"{window.source}/energy.csv"):
        if window.source == E26_1:
            if (row["design"], row["simulation"], row["inputs"], row["input_delay_ns"], row["window"]) == (
                    window.name, CELL, C.EDGE, str(EDGE), window.label):
                return number(row["energy_nJ"]) / max(number(row["transforms"]), 1)
        elif (row["design"], row["simulation"], row["window"]) == (window.name, CELL, window.label):
            return number(row["energy_each_nJ"])
    return np.nan


GROUPS = ["power_mW", "sequential_mW", "combinational_mW", "clock_mW"]


def check_energy(report, run, facts, state):
    report.say("E. the outputs of every window, and energy.csv from the reports")
    rows = {(r["name"], r["window"]): r for r in table_of_run(run, "energy")}
    windows = facts["windows"]
    report.equal("energy.csv: every window of the protocol, once", sorted(w.key for w in windows),
                 sorted((r["name"], r["window"]) for r in table_of_run(run, "energy")), f"{len(windows)} windows")
    values = differ = 0
    bad, frame, power, energy, limits, notes = [], [], [], [], [], collections.Counter()
    state["energy"], state["power"] = {s: {} for s in STATES}, {}
    for w in windows:
        text = content(run, run.path(f"rtl/{w.lines}"))
        notes.update(re.findall(r"SDF (?:ERROR|WARNING): (?:[^:]*:\d+: )?(.*?)(?: \S+ in scope.*)?$", text, re.M))
        n, d, wrong, cycles = compare_lines(run, w, text)
        values, differ = values + n, differ + d
        bad += [f"{w.name}, {w.label}"] * bool(d)
        row = rows.get(w.key, {})
        frame.append([[w.circuit, str(w.period or ("" if w.period is None else 0)), str(w.count), str(cycles), str(wrong)],
                      [row.get(k) for k in ("circuit", "period_cycles", "count", "cycles", "mismatches")]])
        parts = C.power_of(content(run, w.power))
        clock = clock_mw(content(run, CIRCUITS[w.circuit].timing["typical"]))
        whole = C.energy_of(parts[0], clock, cycles)
        each, old = whole / max(w.count, 1), before_of(run, w)
        state["power"][w.key] = parts
        power.append([[*parts, clock], [number(row.get(k)) for k in GROUPS + ["clock_pin_net_mW"]]])
        energy.append([[whole, each, old, each / old], [number(row.get(k)) for k in (
            "energy_nJ", "energy_each_nJ", "before_each_nJ", "over_before")]])
        # the energy comes from powers rounded to 1e-6 mW, that of an output from the rounded window
        window = 0.5e-4 + 1e-6 * cycles * CLOCK_NS / 1000
        part = window / max(w.count, 1) + 0.5e-5 + 1e-9
        limits.append([window, part, 0.5e-5 + 1e-9, 0.5e-4 + part / old + 1e-6])
        state["energy"]["layout"][w.key], state["energy"]["before"][w.key] = energy[-1][1][1], energy[-1][1][2]
    report.count("G4: the lines of every window against my model (decisions, transforms, reductions, words read), and "
                 "its length", values, differ, f"{len(windows)} windows" + (f"; {', '.join(bad[:3])}" if bad else ""))
    state["G4"] = not differ and all(r.get("mismatches") == "0" for r in rows.values())
    report.equal("energy.csv: circuit, cadence, number of outputs, cycles as printed, mismatches as I count them",
                 [f[0] for f in frame], [f[1] for f in frame])
    report.close("energy.csv: total, sequential, combinational and clock power of the reports, the clock net at the "
                 "input (mW)", [p[0] for p in power], [p[1] for p in power], 0.5e-6 + 1e-9)
    report.close("energy.csv: (power + clock net) x cycles x 10 ns, for each output, before the layout as E26.1, E26.2 "
                 "and E27.2 give it, and the ratio (nJ)", [e[0] for e in energy], [e[1] for e in energy],
                 limits)
    ratio = {w.key: e[1][3] for w, e in zip(windows, energy)}
    busy = {k: v for k, v in ratio.items() if k[1] != "idle"}
    state["ratio"] = ratio
    outside = {k: v for k, v in busy.items() if not 1.3 <= v <= 2.6}
    report.say(f"    with the layout {min(busy.values()):.2f} to {max(busy.values()):.2f} times the energy before; outside "
               f"1.3 to 2.6: {len(outside)} windows "
               + ", ".join(f"{k[0]}, {k[1]} {v:.2f}" for k, v in list(outside.items())[:8]) + "; idle: "
               + ", ".join(f"{k[0]} {v:.2f}" for k, v in ratio.items() if k[1] == "idle"))
    if notes:
        report.say(f"    messages of the simulator on the delays, in the lines the run kept: {dict(notes)}")


# ---- F: my simulations ---------------------------------------------------------------------

def check_mine(report, run, facts, state):
    report.say("F. windows that I drive with my own bench and delays, and their power")
    rows = {(r["name"], r["window"]): r for r in table_of_run(run, "energy")}
    wrong, messages, seen_, power, theirs, switched, printed, pins = [], [], 0, [], [], [], [], [0, 0]
    ports, first = {}, None
    for w in facts["mine"]:
        vectors, stem, count = my_vectors(run, w, facts["all"])
        folder = f"work/sim/{stem}"
        netlist = netlist_of(run, CIRCUITS[w.circuit].routed, facts["library"])
        drive, read, want = drive_of(w, netlist, vectors)
        got = read(drive.read(run.text(f"{folder}/out.txt")))
        if w.what == "stream":
            got, _ = got
            ok = count <= len(got) <= count + 1 and np.array_equal(got, want[:len(got)])
        else:
            got = got[:len(want)]
            ok = np.array_equal(got, want)
        seen_ += got.size
        wrong += [f"{w.name}, {w.label}"] * (not ok)
        messages += [stem] * bool(run.text(f"{folder}/messages.txt").strip())
        text = run.text(f"{folder}/power.txt")
        found = [int(v) for v in re.findall(r"^(?:vcd|unannotated) +(\d+)", text, re.M)]
        pins = [a + b for a, b in zip(pins, found if len(found) == 2 else [0, 1])]
        row = rows.get(w.key, {})
        parts = C.power_of(text)
        clock = clock_mw(run.text(f"work/sta/{CIRCUITS[w.circuit].slug}/typical.txt"))
        each = C.energy_of(parts[0], clock, drive.window[2]) / count
        own = json.loads(run.text(f"{folder}/switching.json"))["mW"]
        ports[f"{w.name}, {w.label}"] = own["Inputs"] / parts[0]
        switched.append([own[g] for g in ("Sequential", "Combinational", "Clock")])
        if count == w.count:
            power.append([*parts, each])
            theirs.append([number(row.get(k)) for k in GROUPS + ["energy_each_nJ"]])
            text = content(run, w.power)
        else:
            first = f"{w.name}, {w.label}", each, number(row.get("energy_each_nJ"))
        groups = C.power_rows(text)
        printed.append([groups[g][1] * 1e3 for g in ("Sequential", "Combinational", "Clock")])
    report.count("the outputs of my simulations are those of my model", seen_, len(wrong),
                 f"{len(facts['mine'])} windows of {len({w.circuit for w in facts['mine']})} circuits"
                 + (f"; {', '.join(wrong[:3])}" if wrong else ""))
    report.count("every pin of the power reports has its activity from the simulation, and the simulator takes every "
                 "delay without an error", sum(pins), pins[1] + len(messages), ", ".join(messages[:3]))
    report.close("my power (total, sequential, combinational, clock, mW) and energy of an output (nJ) against energy.csv",
                 power, theirs, 1e-3, f"largest relative deviation {largest(power, theirs):.1e}", relative=True)
    if first:
        report.close(f"{first[0]}: the energy of the first transform alone against the mean of the window (nJ), within "
                     f"{FIRST_WITHIN * 100:.0f} %", [first[1]], [first[2]], FIRST_WITHIN,
                     f"mine {first[1]:.3f}, run {first[2]:.3f}", relative=True)
    report.close("switching power by my count of the changes of every net, its wires and pins, against the power reports "
                 "(mW)", switched, printed, 1e-3, f"largest relative deviation {largest(switched, printed):.1e}",
                 relative=True)
    state["input nets"], state["shorter"] = ports, {}
    for w in facts["mine"]:
        _, stem, count = my_vectors(run, w, facts["all"])
        if (w.name, w.k) in WIRED:
            # against the power with the wires of the layout, since of the digital transform I have one of four
            power = {k: C.power_of(run.text(f"work/sim/{stem}/{name}.txt"))[0] for k, name in (
                (1.0, "power"), *((k, f"power_{k:g}") for k in SHORTER))}
            state["shorter"][w.key] = {k: power[k] / power[1.0] for k in SHORTER}, count == w.count
            own = json.loads(run.text(f"work/sim/{stem}/switching.json"))["shorter"]
            for k in SHORTER:
                groups = C.power_rows(run.text(f"work/sim/{stem}/power_{k:g}.txt"))
                names = "Sequential", "Combinational", "Clock"
                state.setdefault("shorter counts", []).append(
                    [[own[f"{k:g}"][g] for g in names], [groups[g][1] * 1e3 for g in names]])
    report.say("    the nets behind the input ports, whose charge no report counts, as a share of the power: "
               + "; ".join(f"{k} {v:.3f}" for k, v in ports.items()))


def largest(a, b):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    return float((np.abs(a - b) / np.maximum(np.abs(a), 1e-12)).max()) if a.size else 0.0


# ---- G: against the array and the digital transform; the transform in stages ---------------

DIVISION, TRIAL, NONE = "repair by division", "repair of one by trial", "no repair"
RULE_7 = f"{DIVISION}, rule 7"                       # its name with four references in stages.csv
WAYS = {DIVISION: (S3, S4), TRIAL: (T3, T4), NONE: (D3, D4)}
PARTS = ["check", "buffers", "recomputation", "protection", "share_of_array"]


def verdicts_of_e29(run):
    """For every device, calibration and time of E29 with 16 points: sub-transforms repaired and
    computed again with three and with four references, and the pairs that rule 7 gives up (E27.2),
    each for one transform."""
    out = {}
    for r in table(run, f"{E29}/system.csv"):
        if r["radix"] == "16" and r["scheme"][1:].startswith(" references"):
            case = out.setdefault((r["device"], r["calibration"], r["time"]), {})
            case[int(r["scheme"][0])] = [number(r[f"{c}_per_transform"]) for c in ("repaired", "recomputed")]
    for r in table(run, f"{E27_2}/staged.csv"):
        if r["radix"] == "16":
            out[r["device"], r["calibration"], r["time"]]["given up"] = (
                number(r["of_these_rejected_by_rule_7"]) / number(r["transforms"]))
    return out


def protection(e, way, refs, case, array):
    """Check, buffers and recomputation of the 32 sub-transforms of a transform (nJ), from the
    energies of the windows. What four references repair beyond three is a pair. Without a repair, and
    for what a way does not repair, a wrong sub-transform is computed again; a pair that rule 7 gives
    up is a rejection that takes the window of equal values half a turn apart."""
    name, blocks = WAYS[way][refs - 3], N // POINTS * 2
    one, again = case[3]
    pairs = given_up = 0.0
    if way == NONE:
        one, again = 0.0, one + again
    elif (way, refs) == (DIVISION, 4):
        repaired, again = case[4]
        given_up = case["given up"]
        pairs = repaired - one - given_up
    clean = e[name, CLEAN]
    check = (blocks * clean + one * (e[name, ONE] - clean) + again * (e[name, EIGHT] - clean))
    if name == S4:
        check += pairs * (e[name, PAIR] - clean) + given_up * (e[name, HALF] - clean)
    hold = [e[SMALL, f"{plural(k)}, {STAGE} cycles"] for k in range(3)]
    buffers = 2 * blocks * hold[0] + one * (hold[1] - hold[0]) + pairs * (hold[2] - hold[0])
    rejected = again + given_up
    waiting = (e[AGAIN, SPACED] - e[AGAIN, ONCE]) / (STAGE - ONE_AGAIN)
    unit = rejected * e[AGAIN, ONCE] + (blocks * STAGE - rejected * ONE_AGAIN) * waiting
    whole = check + buffers + unit
    return dict(zip(PARTS, (check, buffers, unit, whole, whole / array)))


def arrays_of(run):
    """The energy of the array for a transform: one of 256 points, and the two stages of 16 (E10.1)."""
    rows = {r["case"]: number(r["energy_per_transform_nJ"]) for r in table(run, E10_1)}
    return rows["7681, residue"], rows["stage of 16 points of E29, 1-bit cells"]


WORDS = ["share_of_array", "share_of_digital", "check", "buffers", "recomputation", "protection", "reduction", "array",
         "digital"]


SUPPLIES = ("as modelled", "logic at 1.8 V", "all at 1.8 V")


def array_at(row, supply):
    """The energy of an array of E10.1 for a transform (nJ): as modelled, with accumulation and other
    logic at the supply of the circuits here, or with its converters there too."""
    whole, converters, *logic = (number(row[f"{c}_per_transform_nJ"]) for c in ("energy", "adc", "accumulation", "other"))
    factor = (VDD / ARRAY_VDD) ** 2
    return {SUPPLIES[0]: whole, SUPPLIES[1]: converters + factor * sum(logic), SUPPLIES[2]: factor * whole}[supply]


ONE_ARRAY, TWO_PASSES = "residues, one array of 256 rows", "CBD(2), two passes on one array of 256 rows"
TWO_STAGES = "residues, two stages of 16 points"
# the check, and the repairs that the buffer behind it takes
CHECKS_OF_PATHS = {"three references, no error": (("checker3", f"{CLEAN}, slow"), 0),
                   "four references, no error": ((C4, f"{CLEAN}, slow"), 0),
                   "four references, one error": ((C4, f"{ONE}, slow"), 1),
                   "four references, two errors": ((C4, f"{PAIR}, slow"), 2)}
WAYS_OF_PATHS = {f"3 references, {NONE}": ("3", NONE), f"4 references, {TRIAL}": ("4", TRIAL)}


def paths_of(run, state):
    """Array and blocks against the digital transform, before and with the layout: residues on one
    array, small signed inputs in two passes, and the stages of 16 points, the cases of E29 that take
    least and most. {(path, check, state): (blocks, digital transform, the array at each supply)}."""
    e, rows = state["energy"], {r["case"]: r for r in table(run, E10_1)}
    two = [("reduction of two passes", PASSES), (SUBTRACT, PASSES), (TWO, f"0 repairs, {SPLIT} cycles")]
    arrays = {path: [array_at(rows[case], supply) for supply in SUPPLIES] for path, case in (
        (ONE_ARRAY, "7681, residue"), (TWO_PASSES, "7681, sign split, CBD(2)"),
        (TWO_STAGES, "stage of 16 points of E29, 1-bit cells"))}
    out = {}
    for s in STATES:
        for check, (key, repairs) in CHECKS_OF_PATHS.items():
            one = [("reduce", AT_CADENCE), ("buffer", f"{plural(repairs)} per transform"), key]
            out[ONE_ARRAY, check, s] = sum(e[s][k] for k in one), state["digital"][s], arrays[ONE_ARRAY]
            out[TWO_PASSES, check, s] = (sum(e[s][k] for k in two) + e[s][key],
                                         e[s][DIGITAL, f"{BACK_TO_BACK}, CBD(2) residues"], arrays[TWO_PASSES])
        for name, way in WAYS_OF_PATHS.items():
            costs = [v[s]["protection"] for k, v in state["stages"].items() if k[3:] == way]
            for end, value in (("least", min(costs)), ("most", max(costs))):
                out[TWO_STAGES, f"{name}, {end}", s] = (state["reduction"][s] + value, state["digital"][s],
                                                        arrays[TWO_STAGES])
    return out


def path_cell(entry, column):
    """A column of paths.csv from the blocks, the digital transform and the arrays of a path."""
    blocks, digital, arrays = entry
    if column in ("blocks_nJ", "digital_transform_nJ"):
        return blocks if column == "blocks_nJ" else digital
    names = "as_modelled", "logic_at_1.8_V", "all_at_1.8_V"
    k = next((i for i, name in enumerate(names) if name in column), None)
    if k is None:
        return None
    return {f"array_{names[k]}_nJ": arrays[k], f"path_{names[k]}_nJ": arrays[k] + blocks,
            f"{names[k]}_over_digital": (arrays[k] + blocks) / digital}.get(column)


def meaning(column):
    """What a column of the sums holds, by its name, and whether before or with the layout."""
    word = next((w for w in WORDS if column.startswith(w)), None)
    if column in ("before_nJ", "layout_nJ"):
        word = "energy"
    return word, "before" if "before" in column else "layout"


def decimals(text):
    return len(text.split(".")[1]) if "." in text else 0


def check_sums(report, run, facts, state):
    report.say("G. one_array.csv, stages.csv and R0")
    array, stages = arrays_of(run)
    report.equal("the array of E10.1: 222.28 nJ for a transform of 256 points, 380.6 nJ in stages", [222.28, 380.6],
                 [array, stages])
    e, cases = state["energy"], verdicts_of_e29(run)
    needed = {(n, k) for pair in WAYS.values() for n in pair for k in (CLEAN, ONE, EIGHT)} | {(AGAIN, ONCE)}
    if any(k not in e["layout"] for k in needed):
        report.count("the windows that the sums need", len(needed), sum(k not in e["layout"] for k in needed))
        return
    mine = {(*case, str(refs), way): {s: protection(e[s], way, refs, found, stages) for s in STATES}
            for case, found in cases.items() for way in WAYS for refs in (3, 4)}
    state["stages"] = mine
    # R0: the sums of E26.2, and of E27.2 for the circuit with rule 7
    old = {(r["device"], r["calibration"], r["time"], r["references"], r["way"]): number(r["protection_nJ_cell_delays"])
           for r in table(run, f"{E26_2}/system.csv")}
    old.update({(r["device"], r["calibration"], r["time"], "4", DIVISION): number(r["rule_7_nJ_cell_delays"])
                for r in table(run, f"{E27_2}/system.csv")})
    differ = report.close("R0: check, buffers and computation again with the energies before the layout are the sums of "
                          "E26.2 and E27.2 (nJ; both print the shares of E29 and the energies rounded)",
                          [mine[k]["before"]["protection"] for k in mine], [old.get(k, np.nan) for k in mine], 2e-3)
    state["R0"] = not differ and len(mine) == 180
    rows = table_of_run(run, "stages")
    digital = {s: e[s].get(("ntt", BACK_TO_BACK), np.nan) for s in STATES}
    # the outputs of the 32 sub-transforms go through the reduction
    reduction = {s: N // POINTS * 2 * e[s]["reduction of a stage output", STAGE_OUT] for s in STATES}
    state["digital"], state["reduction"] = digital, reduction
    for found in mine.values():
        for s in STATES:
            found[s].update({"array": stages, "digital": digital[s], "reduction": reduction[s]})
    named = {(*key[:4], RULE_7 if key[3:] == ("4", DIVISION) else key[4]): v for key, v in mine.items()}
    compare_sums(report, "stages.csv", rows, ["device", "calibration", "time", "references", "way"], named, by_meaning(named))
    shares = {}
    for w in facts["windows"]:
        if points_of(w.circuit) == N and w.source != E26_2 and w.label != "idle":
            shares[w.circuit, w.label] = {s: {
                "share_of_array": e[s][w.key] / array, "share_of_digital": e[s][w.key] / digital[s],
                "energy": e[s][w.key], "array": array} for s in STATES}
    compare_sums(report, "one_array.csv", table_of_run(run, "one_array"), ["circuit", "window"], shares, by_meaning(shares))
    check_shorter(report, run, facts, state)
    paths = state["paths"] = paths_of(run, state)
    compare_sums(report, "paths.csv", table_of_run(run, "paths"), ["path", "check", "netlist"], paths,
                 lambda key, column: path_cell(paths[key], column), rounded=1e-3)


def check_shorter(report, run, facts, state):
    """wires.csv: the power of five windows with the wires at 0.707 of their length and without wires."""
    windows = {(w.circuit, w.label): w for w in facts["windows"] if (w.name, w.k) in WIRED}
    rows = {(r["circuit"], r["window"]): r for r in table_of_run(run, "wires")}
    report.equal("wires.csv: the five windows", sorted(windows), sorted(rows))
    mine, theirs, power = [], [], {}
    for key in windows.keys() & rows.keys():
        w = windows[key]
        power[w.key] = {1.0: state["power"][w.key][0],
                        **{k: C.power_of(content(run, w.shorter(k)))[0] for k in SHORTER}}
        p = power[w.key]
        mine.append([*p.values(), *(p[k] / p[1.0] for k in SHORTER)])
        theirs.append([number(rows[key][c]) for c in (
            "power_mW", *(f"power_mW_wires_x_{k:g}" for k in SHORTER), *(f"over_full_wires_x_{k:g}" for k in SHORTER))])
    report.close("wires.csv: power with the wires of the layout, at 0.707 of their length and without wires from the "
                 "reports (mW), and over the first", mine, theirs, [0.51e-6] * 3 + [0.51e-4] * 2)
    own = state["shorter"]
    keys = [k for k in power if k in own]
    report.close("wires.csv: the two ratios from my power of the same activity with my shorter wires",
                 [[own[k][0][s] for s in SHORTER] for k in keys], [[power[k][s] / power[k][1.0] for s in SHORTER] for k in keys],
                 [[1e-3 if own[k][1] else 1e-2] * 2 for k in keys], f"{len(keys)} of {len(power)} windows")
    counts = state["shorter counts"]
    report.close("switching power with shorter wires and without, by my count, against my power reports (mW)",
                 [c[0] for c in counts], [c[1] for c in counts], 1e-3,
                 f"largest relative deviation {largest([c[0] for c in counts], [c[1] for c in counts]):.1e}", relative=True)
    line = [p[0.0] + SHORTER[0] * (p[1.0] - p[0.0]) for p in power.values()]
    report.close("wires.csv: the power goes with the length of the wires in a straight line, within 0.2 % (mW)", line,
                 [p[SHORTER[0]] for p in power.values()], 2e-3, relative=True)
    state["wired"] = power


def compare_sums(report, name, rows, keys, known, value, rounded=0.0):
    """A table of sums, cell by cell, each to the digits that it prints. `known` are the rows I form,
    value(key, column) my value; a row or a column that I do not know counts as wrong. `rounded`: how
    far a sum may be off because the run adds energies that it has rounded (nJ)."""
    columns = [c for c in rows[0] if c not in keys] if rows else []
    found = {tuple(r[k] for k in keys): r for r in rows}
    unknown = [c for c in columns if value(next(iter(known)), c) is None]
    odd = set(found) ^ set(known)
    report.count(f"{name}: its rows and columns are those I form", len(rows) + len(columns),
                 len(odd) + len(unknown) + len(rows) - len(found), "; ".join(map(str, [*unknown[:3], *list(odd)[:2]])))
    values, wrong = 0, []
    for key in found.keys() & set(known):
        for column in columns:
            want, text = value(key, column), found[key][column]
            if want is None:
                continue
            values += 1
            slack = rounded if column.endswith("_nJ") else rounded / 75           # the smallest digital transform
            if not abs(number(text) - want) <= 0.5 * 10 ** -decimals(text) + slack + 1e-6 * max(1.0, abs(want)):
                wrong.append(f"{', '.join(key)}, {column}: mine {want:.6g}, run {text}")
    report.count(f"{name}: every value from the energies of the windows, E10.1 and E29", values, len(wrong),
                 "; ".join(wrong[:3]))


def by_meaning(mine):
    """The value of a column whose name says what it holds, from {key: {before | layout: {word: value}}}."""
    def value(key, column):
        word, state_ = meaning(column)
        return mine[key][state_].get(word)
    return value


# ---- H: log and gates ----------------------------------------------------------------------

GATES = ["G1", "G2", "G3", "G4", "R0"]


def check_log(report, run, state):
    report.say("H. log and gates")
    text = run.text(log_name(run))
    last = [line for line in text.splitlines() if line.strip()][-1:]
    report.equal("log: ends with done", ["done"], [line.split("] ", 1)[-1] for line in last])
    keys = {"layout": ["circuit"], "timing": ["circuit"], "energy": ["name", "window"]}
    for kind, names in keys.items():
        logged = {}                         # the run was resumed: the last line of a circuit counts
        for entry in re.findall(rf"^\[[^\]]*\] {kind} (\{{.*\}})$", text, re.M):
            row = ast.literal_eval(re.sub(r"np\.\w+\(([^()]*)\)", r"\1", entry))
            row = {k: "" if v is None else str(v) for k, v in row.items()}
            row["circuit"] = {c.slug: c.name for c in CIRCUITS.values()}.get(row["circuit"], row["circuit"])
            logged[tuple(row[n] for n in names)] = row
        rows = table_of_run(run, kind)
        report.equal(f"{kind}.csv equals its last lines in the log",
                     [[logged.get(tuple(r[n] for n in names), {}).get(c, "absent") for c in r] for r in rows],
                     [list(r.values()) for r in rows], f"{len(rows)} rows")
    logged = {name: value == "PASS" for name, value in re.findall(r"^\[[^\]]*\] ((?:G\d|R0)\w*): (PASS|FAIL)", text, re.M)}
    gates = json.loads(run.text(run.path("config.json"))).get("gates", {})
    for short in GATES:
        full = [n for n in sorted(set(gates) | set(logged)) if re.match(rf"{short}(_|$)", n)]
        name = full[0] if len(full) == 1 else short
        report.equal(f"{name}: this check, the log and config.json", [bool(state.get(short))] * 2,
                     [logged.get(name), gates.get(name)])
    return {g: bool(state.get(g)) for g in GATES}


# ---- I: the Record (R4) --------------------------------------------------------------------

FIGURE = r"(\d[\d ]*(?:\.\d+)?)"                 # a number, its thousands apart


class Record(C.Record):
    """The items of E26.1 on a Record, its tables cell by cell, sentences that may be there, and the
    numbers that stand half-way between two roundings of my value."""

    def __init__(self, report, text):
        super().__init__(report, text)
        self.ties = []

    def tie(self, label, printed, mine):
        value = re.sub(r"[ %]", "", printed)
        if isinstance(mine, (int, float)) and re.fullmatch(r"\d+(?:\.\d+)?", value):
            unit = 10.0 ** -decimals(value)
            if abs(abs(float(value) - mine) / unit - 0.5) < 2e-3:
                self.ties.append(f"{label}: {mine:.6g}")

    def numbers(self, label, pattern, mine):
        found = re.search(pattern, self.text)
        for printed, value in zip(found.groups() if found else (), mine):
            self.tie(label, printed, value)
        super().numbers(label, pattern, mine)

    def table(self, label, head, mine):
        """A table of the Record: its head as I expect it, a row for every key of mine, every cell."""
        at = self.text.find(f"\n{head}\n")
        rows = {}
        if at >= 0:
            self.taken.append((at + 1, at + 1 + len(head)))
            at += len(head) + 2
            while self.text[at:at + 1] == "|":
                end = self.text.index("\n", at)
                cells = [c.strip() for c in self.text[at:end].strip("|").split("|")]
                if not set(cells[0]) <= set("-"):
                    rows[cells[0]] = cells[1:]
                    self.taken.append((at, end))
                at = end + 1
        wrong = [f"row {k}" for k in set(rows) ^ set(mine)]
        for key in rows.keys() & mine.keys():
            wrong += [f"{key}: number of cells"] * (len(rows[key]) != len(mine[key]))
            for k, (printed, value) in enumerate(zip(rows[key], mine[key])):
                cells = [printed] if not isinstance(value, tuple) else re.split(" to |, ", printed)
                values = value if isinstance(value, tuple) else (value,)
                good = len(cells) == len(values) and all(C.agrees(re.sub(r" ?%$", "", c), v)
                                                         for c, v in zip(cells, values))
                for c, v in zip(cells, values):
                    self.tie(f"{key}, column {k + 2}", c, v)
                if not good:
                    wrong.append(f"{key}, column {k + 2}: {printed}, mine {', '.join(f'{v:.6g}' for v in values)}")
        self.report.count(f"Record: table, {label}", sum(len(v) for v in mine.values()), len(wrong), "; ".join(wrong[:3]))


def check_record(report, run, facts, gates, state):
    report.say("I. Record (R4)")
    text = run.text(PROTOCOL)
    record = text.split("## Record", 1)[1] if "## Record" in text else ""
    if f"`{run.name}`" not in record:
        report.count("Record: is written for this run", 1, 1)
        return
    own = re.search(r"^- \*\*R3\*\* and \*\*R4\*\* .*$", record, re.M)
    body = record if not own else record[:own.start()] + " " * len(own[0]) + record[own.end():]
    r = Record(report, body)
    record_layout(r, run, facts, gates, state)
    record_energy(r, run, facts, state)
    record_stages(r, state)
    plain = re.sub(r"`[^`]*`", lambda m: " " * len(m[0]), body)
    numbers_ = list(C.NUMBER.finditer(plain))
    left = [plain[max(0, m.start() - 12):m.end() + 8].replace("\n", " ") for m in numbers_
            if not any(a <= m.start() and m.end() <= b for a, b in r.taken)]
    report.count("Record: every number is checked by an item", len(numbers_), len(left), "; ".join(left[:8]))
    if own:
        says = "(`experiments/E26.3/independent/e26_3_check.py`; `independent_check.txt`): PASS on every item." in own[0]
        report.count("Record: the line on R3 and R4 says what this check finds", 1, int(not says or bool(report.failed)),
                     f"{len(report.failed)} items before this one fail")
    report.say(f"    values half-way between two roundings to the digits of the Record: {len(r.ties)}"
               + (": " + "; ".join(r.ties) if r.ties else ""))


ROW_NAMES = {C3: "three references, 256 points", C4: "four references, rule 7, 256 points", S3: "three references, 16 points",
             S4: "four references, rule 7, 16 points", D3: "three references, no repair, 16 points",
             D4: "four references, no repair, 16 points", T3: "three references, repair by trial, 16 points",
             T4: "four references, repair by trial, 16 points"}
COUNTS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "13",
          "14", "15"]


def said_twice(run):
    """Whether every value of the tables is the same each time that the log gives it, and how many
    times it gives the timing and the energies."""
    seen_, times, same = {}, collections.Counter(), True
    text = run.text(log_name(run))
    for kind, entry in re.findall(r"^\[[^\]]*\] (timing|energy) (\{.*\})$", text, re.M):
        row = ast.literal_eval(entry)
        key = kind, row["circuit"], row.get("name"), row.get("window")
        times[key] += 1
        old = seen_.setdefault(key, row)
        same &= all(old[k] == row[k] for k in old.keys() & row.keys() if k != "scaled")
    parts = [re.findall(r"^\[[^\]]*\]  +(\S.*(?:repair by|repair of|no repair).*)$", part, re.M)
             for part in re.split(r"^\[[^\]]*\] done$", text, flags=re.M)]
    parts = [[line for line in p if line.startswith(("hermes", "pcmlike"))] for p in parts]
    parts = [p for p in parts if p]
    return same and all(p == parts[0] and len(p) == 180 for p in parts), min(times.values()), len(parts)


def record_layout(r, run, facts, gates, state):
    lines = run.text(log_name(run)).splitlines()
    stamps = sorted(m.groups() for m in (re.match(r"\[\d{4}-\d\d-(\d\d) (\d\d):(\d\d):\d\d JST\]", x) for x in lines) if m)
    again = sum(" resumed: " in x for x in lines)
    r.numbers("the run, the first and the last line of its log",
              r"Run `([^`]+)` \((\d\d):(\d\d) on (\d+) December to (\d\d):(\d\d) on (\d+) December JST, continued several times",
              [run.name, *(int(stamps[k][i]) for k in (0, -1) for i in (1, 2, 0))])
    same, times, stages = said_twice(run)
    errors = sum("SDF ERROR" in run.text(run.path(f"rtl/{w.lines}")) for w in facts["windows"])
    r.sentence("the run was continued; timing and energies twice, with the same values; no error on the delays is left",
               "timing and energies were computed twice, the second time without an empty entry in the delay files, which the "
               "simulator reports as a syntax error, and with the tables `wires.csv` and `paths.csv` added: every value of the "
               "other tables is the same",
               again >= 3 and same and times >= 2 and not errors,
               f"continued {again} times; every line at least {times} times, the sums of the stages {stages} times")
    cells, wires = state["cells"], state["wires"]
    windows = [w for w in facts["windows"] if w.what != "idle"]
    all_after = sum(v["cells_before"] + v["clock_buffers"] + v["other_new_cells"] + v["antenna_diodes"]
                    for v in cells.values())
    r.numbers("the gates, the circuits and their cells before and after, the cells compared, the windows",
              rf"G1 as amended, G2 to G4 and R0 (PASS|FAIL): (\d+) circuits with {FIGURE} cells before and {FIGURE} after the "
              rf"layout, routed without a violation of the design rules; (no) difference in the logic of the {FIGURE} cells that "
              r"are no buffers; (\d+) windows, (\d+) of them with outputs and (none) of these wrong",
              ["PASS" if all(gates.values()) else "FAIL", len(CIRCUITS), sum(v["cells_before"] for v in cells.values()),
               all_after, "no" if gates["G2"] else "a", sum(v["cells_compared"] for v in cells.values()),
               len(facts["windows"]), len(windows), "none" if gates["G4"] else "some"])
    r.numbers("the clock of the layouts", r"The circuits can be laid out at (\d+) ns at the typical corner",
              [CLOCK_NS if gates["G3"] else -1])
    layout, timing = rows_by(run, "layout", "circuit"), rows_by(run, "timing", "circuit")
    value = lambda rows, name, column: number(rows[name][column])
    slow = {c: value(timing, c, "clock_needed_slow_corner_ns") for c in CIRCUITS}
    r.table("cells, areas, clock buffers, wire, passes, antenna, slacks and the clock of the slow corner",
            "| circuit | cells before | area before, um2 | with the layout | clock buffers | wire, mm | passes of the router | "
            "nets over the antenna limit | setup slack, ns | hold slack, ns | clock at the slow corner, ns |",
            {ROW_NAMES.get(c, c): [
                *(value(layout, c, k) for k in ("cells_before", "area_before_um2", "area_um2", "clock_buffers")),
                value(layout, c, "wire_length_um") / 1000, value(layout, c, "routing_passes"),
                value(layout, c, "antenna_violations"), value(timing, c, "setup_slack_ns"),
                value(timing, c, "hold_slack_ns"), slow[c]] for c in CIRCUITS})
    growth = [(value(layout, c, "area_um2") / value(layout, c, "area_before_um2") - 1) * 100 for c in CIRCUITS]
    r.numbers("the area", r"The area grows by (\d+) % to (\d+) %", [min(growth), max(growth)])
    antenna = {c: n["antenna"] for c, (_, n) in wires.items()}
    r.numbers("nets over the antenna limit", rf"{FIGURE} of {FIGURE} nets, in (\w+) circuits, are over the antenna limit",
              [sum(antenna.values()), sum(w["nets"] for w, _ in wires.values()),
               COUNTS[sum(v > 0 for v in antenna.values())]])
    diode = facts["library"][LIBRARY_HEAD + "diode_2"].load["DIODE"]
    r.numbers("a diode on the net", r"the diode that each would need adds ([\d.]+) fF to its net", [sum(diode) / 2 * 1000])
    # the same netlists before the layout: E26.1, E26.2 and E27.2 give the clock of the slow corner
    old = {row["netlist"]: number(row["clock_needed_slow_corner_ns"]) for e in (E26_1, E26_2, E27_2)
           for row in table(run, f"{e}/implementation.csv")}
    old = {c.name: old[c.netlist] for c in CIRCUITS.values()}
    pins = state["slow pins"].values()
    two = r"([\d.]+) and ([\d.]+)"
    r.numbers("the slow corner with the layout and before: the eight checks, the large buffers in one order, the digital "
              "transform, the pins above the limits",
              r"At the slow corner no circuit runs at (\d+) ns: the checks need ([\d.]+) to ([\d.]+) ns \(([\d.]+) to ([\d.]+) "
              rf"before the layout\), the large buffers {two} \({two}\), the digital transform ([\d.]+) \(([\d.]+)\), and "
              r"(\d+) pins in (\d+) circuits are over the limit of the library for the transition and (\d+) over that for the "
              r"load",
              [CLOCK_NS if min(slow.values()) > CLOCK_NS else -1, *(f(x[c] for c in CHECKS) for x in (slow, old)
                                                                    for f in (min, max)),
               slow[BUFFER], slow[TWO], old[BUFFER], old[TWO], slow[DIGITAL], old[DIGITAL], sum(v[0] for v in pins),
               sum(any(v) for v in pins), sum(v[1] for v in pins)])


def record_energy(r, run, facts, state):
    e, ratio, power = state["energy"], state["ratio"], state["power"]
    array, _ = arrays_of(run)
    busy = [v for k, v in ratio.items() if k[1] != "idle"]
    r.numbers("the energies with the layout over those before, all windows but the idle ones",
              r"(?:take|are) ([\d.]+) to ([\d.]+) times the energy", [min(busy), max(busy)])
    keys = {"check, three references, no error": ("checker3", f"{CLEAN}, slow"),
            "check, three references, one error": ("checker3", f"{ONE}, slow"),
            "check, four references and rule 7, no error": (C4, f"{CLEAN}, slow"),
            "check, four references and rule 7, one error": (C4, f"{ONE}, slow"),
            "check, four references and rule 7, two errors": (C4, f"{PAIR}, slow"),
            "reduction": ("reduce", AT_CADENCE), "buffer of 256 words": ("buffer", "0 repairs per transform"),
            "digital transform": ("ntt", BACK_TO_BACK)}
    digital = state["digital"]
    rows = {name: [e["before"][k], e["layout"][k], e["layout"][k] / e["before"][k],
                   *(e[s][k] / d[s] * 100 for d in ({"before": array, "layout": array}, digital) for s in STATES)]
            for name, k in keys.items()}
    r.table("energies for a transform of 256 points, before and with the layout, of the array and of the digital transform",
            f"| per transform of {N} points | before, nJ | with the layout, nJ | ratio | of the array ({array:.2f} nJ), before | "
            "with the layout | of the digital transform, before | with the layout |", rows)
    # the shares as one_array.csv prints them, with four digits
    shown = {(x["circuit"], x["window"]): x for x in table_of_run(run, "one_array")}
    circuit = {w.key: w.circuit for w in all_windows()}
    for name, k in keys.items():
        for column in ("share_of_array", "share_of_digital_before", "share_of_digital_layout"):
            share = number(shown[circuit[k], k[1]][column]) * 100
            r.tie(f"{name}, {column} as the table prints it", f"{share:.1f}", share)
    three, four = rows["check, three references, no error"], rows["check, four references and rule 7, no error"]
    r.numbers("the check without an error, of the digital transform",
              r"The check costs ([\d.]+) % of the digital transform when nothing is wrong, ([\d.]+) % before the layout; with "
              r"four references ([\d.]+) % and ([\d.]+) %", [three[6], three[5], four[6], four[5]])
    # the shares with shorter wires, the clock net at the input included as in every energy
    energies = {}
    for w in (w for w in all_windows() if w.key in (keys["check, three references, no error"],
                                                    keys["check, four references and rule 7, no error"], ("ntt", BACK_TO_BACK))):
        text = run.text(f"work/sta/{CIRCUITS[w.circuit].slug}/typical.txt")
        net = re.search(r"^Net clk$.*?Pin capacitance: ([\d.]+)-([\d.]+).*?Wire capacitance: ([\d.]+)", text, re.M | re.S)
        low, high, wire = (float(v) for v in net.groups())
        cycles = w.count * (TRANSFORM if w.what == "digital" else w.period)
        energies[w.name] = {k: C.energy_of(state["wired"][w.key][k], ((low + high) / 2 + k * wire) * VDD ** 2 / CLOCK_NS,
                                           cycles) / w.count for k in (1.0, *SHORTER)}
    share = {k: [energies[c][k] / energies["ntt"][k] * 100 for c in ("checker3", C4)] for k in (1.0, *SHORTER)}
    r.numbers("the shares of the checks with shorter wires and without, as the table forms them, with the clock net at the "
              "input", r"With the wires at ([\d.]+) of their length these shares are ([\d.]+) % and ([\d.]+) %, without wires "
              r"([\d.]+) % and ([\d.]+) %", [SHORTER[0], *share[SHORTER[0]], *share[0.0]])
    mean = {c: sum(w["length"]) / w["routed"] for c, (w, _) in state["wires"].items()}
    r.sentence("the low filling helps the check: its nets are shorter than those of the digital transform",
               "the low filling helps the check a little, since the large transform has the longer wires",
               all(mean[c] < mean[DIGITAL] and share[1.0][i] < share[SHORTER[0]][i] < share[0.0][i] for i, c in
                   enumerate((C3, C4))), f"{mean[C3]:.0f} and {mean[C4]:.0f} um a net, digital transform {mean[DIGITAL]:.0f}")
    # the digital transform without wires against its netlist: the energy before over the same time
    last = next(w for w in all_windows() if w.key == ("ntt", BACK_TO_BACK))
    bare = C.power_of(content(run, last.shorter(0)))
    was = e["before"][last.key] * last.count / (last.count * TRANSFORM * CLOCK_NS) * 1000
    r.numbers("the digital transform without wires and its netlist, with the clock net at the input",
              r"without them the digital transform still takes ([\d.]+) mW against ([\d.]+) mW of its netlist", [bare[0], was])
    old = next(x for x in table(run, f"{E26_1}/energy.csv") if (x["design"], x["simulation"], x["window"]) == (
        "ntt", CELL, BACK_TO_BACK))
    logic, clock = bare[2] - number(old["combinational_mW"]), bare[3] - number(old["clock_mW"]) - number(old["clock_pin_net_mW"])
    before, after = (netlist_of(run, p, facts["library"]).cells for p in (CIRCUITS[DIGITAL].netlist, CIRCUITS[DIGITAL].routed))
    resized = sum(after[n][0] != kind for n, (kind, _) in before.items() if n in after)
    r.numbers("of the rest, the clock network with the clock net at the input, and the logic (mW)",
              r"of the rest, ([\d.]+) mW is in the clock network and ([\d.]+) mW in the logic", [clock, logic])
    size = {k: sum(netlist_of(run, p, facts["library"]).of(n).area for n in before if n in after)
            for k, p in (("before", CIRCUITS[DIGITAL].netlist), ("layout", CIRCUITS[DIGITAL].routed))}
    new = state["cells"][DIGITAL]["other_new_cells"]
    r.sentence("the two are all of the rest, and the logic has larger and more cells",
               "in the logic, whose cells the layout enlarged or added to",
               abs(clock + logic - (bare[0] - was)) < 0.02 and size["layout"] > size["before"] and new > 0,
               f"{clock + logic:.2f} of {bare[0] - was:.2f} mW; {resized} cells of another size, together "
               f"{(size['layout'] / size['before'] - 1) * 100:.0f} % larger, {new} new ones beside the clock tree")
    moved = {name: v[6] / v[5] for name, v in rows.items()}
    r.numbers("the shares of reduction and buffer before and with the layout",
              r"The shares of the other blocks move more, that of the reduction from ([\d.]+) % to ([\d.]+) % and that of the "
              r"buffer from ([\d.]+) % to ([\d.]+) %", [rows[k][i] for k in ("reduction", "buffer of 256 words") for i in (5, 6)])
    checks = {name: v for name, v in moved.items() if name.startswith("check")}
    r.sentence("they move more than the shares of every check", "The shares of the other blocks move more",
               all(abs(math.log(moved[k])) > max(abs(math.log(v)) for v in checks.values())
                   for k in ("reduction", "buffer of 256 words")),
               "with the layout over before: " + ", ".join(f"{name} {v:.2f}" for name, v in moved.items()))
    # the buffer: which part of it grows
    total, _, logic, clock = power["buffer", "0 repairs per transform"]
    old = next(x for x in table(run, f"{E26_1}/energy.csv") if (x["design"], x["simulation"], x["window"]) == (
        "buffer", CELL, "0 repairs per transform"))
    was = [number(old[k]) for k in ("power_mW", "combinational_mW", "clock_mW")]
    r.numbers("the growth of the buffer: its logic, its clock network and the share of that",
              r"The buffer grows most; (\d+) % of its growth is its logic with the wires it drives, ([\d.]+) to ([\d.]+) mW, and "
              r"(\d+) % the clock network, which was (\d+) % of its power before and is (\d+) % now",
              [(logic - was[1]) / (total - was[0]) * 100, was[1], logic, (clock - was[2]) / (total - was[0]) * 100,
               was[2] / was[0] * 100, clock / total * 100])
    r.sentence("the buffer grows most of the blocks of the table", "The buffer grows most",
               max(rows, key=lambda name: rows[name][2]) == "buffer of 256 words")
    # size against growth: every circuit with its first window
    area = {c: v["area_before_um2"] for c, v in state["cells"].items()}
    first = {}
    for w in all_windows():
        first.setdefault(w.circuit, ratio[w.key])
    ranks = lambda values: np.argsort(np.argsort(values))
    order = lambda names: float(np.corrcoef(ranks([area[c] for c in names]), ranks([first[c] for c in names]))[0, 1])
    spread = {}
    for w in all_windows():
        if w.label != "idle":
            spread.setdefault(w.circuit, []).append(ratio[w.key])
    r.numbers("the growth of the reduction and of the buffer of 16 words, over their windows",
              r"the reduction grows least \(([\d.]+) to ([\d.]+) times, by window\) and the buffer of (\d+) words most \(([\d.]+) "
              r"to ([\d.]+) times\)",
              [min(spread[REDUCTION]), max(spread[REDUCTION]), POINTS, min(spread[SMALL]), max(spread[SMALL])])
    rest = [c for c in CIRCUITS if c not in (REDUCTION, SMALL)]
    r.sentence("small circuits grow more among the eight checks, not over all circuits; the two smallest are the two ends",
               "That small circuits grow more, as expected, holds among the eight checks but not over all circuits: of the two "
               "smallest, the reduction grows least",
               order(CHECKS) < -0.7 and order(list(CIRCUITS)) > -0.3
               and set(sorted(area, key=area.get)[:2]) == {REDUCTION, SMALL}
               and min(spread[REDUCTION]) < min(min(spread[c]) for c in rest)
               and first[REDUCTION] < min(first[c] for c in rest)
               and min(spread[SMALL]) > max(max(spread[c]) for c in (*rest, REDUCTION)),
               f"correlation of the ranks of area and growth {order(CHECKS):.2f} among the checks, "
               f"{order(list(CIRCUITS)):.2f} over all")
    r.numbers("the idle windows", r"the check of three references takes ([\d.]+) times the energy of before, ([\d.]+) nJ in "
              r"(\d+) cycles, and the digital transform ([\d.]+) times",
              [ratio["checker3", "idle"], e["layout"]["checker3", "idle"], IDLE, ratio["ntt", "idle"]])
    still = [power[name, "idle"][1] for name in ("checker3", "ntt")]
    r.sentence("no clock gate is open in the idle windows: the flip-flops take their leakage only",
               "Idle, without a clock gate open", max(still) < 1e-4, " and ".join(f"{v:.1e}" for v in still) + " mW")
    record_paths(r, run, state)
    r.numbers("the netlists below the laid-out circuits, all windows but the idle ones",
              r"the energies of the netlists of E26 to E27\.2 are (\d+) % to (\d+) % below those of the laid-out circuits",
              [(1 - 1 / min(busy)) * 100, (1 - 1 / max(busy)) * 100])
    falls = [(1 - v) * 100 for v in checks.values()]
    r.numbers("by how much the share of the check falls, over the five rows of the table, and the first of them",
              r"it falls by (\d+) % to (\d+) % of itself, from ([\d.]+) % to ([\d.]+) % with three references and no error",
              [min(falls), max(falls), three[5], three[6]])
    r.sentence("the share of every check falls, by less than the shares of reduction and buffer move",
               "The share of the check in the digital transform changes little with clock trees and wires: it falls",
               all(0 < v for v in falls) and max(falls) / 100 < min(abs(moved[k] - 1) for k in ("reduction",
                                                                                                "buffer of 256 words")))


def record_paths(r, run, state):
    paths, digital = state["paths"], state["digital"]
    cells = lambda entry: [path_cell(entry, f"{name}_over_digital") for name in ("as_modelled", "logic_at_1.8_V", "all_at_1.8_V")]
    rows = {}
    for path, check, s in paths:
        if s == "layout":
            entry = paths[path, check, s]
            # the table shortens the name of the path of two passes
            rows[f"{path.replace('two passes on one array of 256 rows', 'two passes on one array')}; {check}"] = [
                entry[0], entry[1], entry[2][0], *cells(entry), tuple(cells(paths[path, check, "before"]))]
    r.table("the paths over the digital transform, for each supply of the array",
            "| path, check | blocks, nJ | digital transform, nJ | array as modelled | path over digital transform | logic of the "
            f"array at {VDD} V | converters too | from the netlists: as modelled, logic at {VDD} V, all |", rows)
    for row in table_of_run(run, "paths"):
        for column in (c for c in row if c not in ("path", "check", "netlist")):
            if row["netlist"] == "layout" or column.endswith("_over_digital"):
                places = 2 if column.endswith("_over_digital") else 1
                value = number(row[column])
                if not re.search(r"^(path_|array_(logic|all))", column):
                    r.tie(f"paths.csv, {row['path']}, {row['check']}, {row['netlist']}, {column}", f"{value:.{places}f}", value)
    arrays = paths[ONE_ARRAY, "four references, no error", "layout"][2]
    r.numbers("the array alone against the digital transform, with its layout and before",
              r"as modelled it alone takes ([\d.]+) times the energy of the laid-out digital transform, ([\d.]+) times that of its "
              r"netlist", [arrays[0] / digital["layout"], arrays[0] / digital["before"]])
    r.numbers("the array at the supply of the circuits", r"at ([\d.]+) V; with its logic at ([\d.]+) V it takes ([\d.]+) times, "
              r"and with its converters scaled too ([\d.]+) times", [ARRAY_VDD, VDD, *(v / digital["layout"] for v in arrays[1:])])
    model = run.text(E10_1_PROTOCOL)
    read = re.search(r"read at ([\d.]+) V", model)
    r.numbers("the read voltage of the array (E10.1)", r"the current of the columns at the read voltage of ([\d.]+) V",
              [number(read[1]) if read else -1])
    r.sentence("the converters at the supply of the circuits are an upper bound: their part holds the current of the columns and "
               "the word lines (E10.1)", "an upper bound: this part holds the current of the columns",
               "the charging of the word lines, which NeuroSim counts in the ADC part" in model
               and "the cell enters the ADC part through the column current and through the word lines" in model)
    small = [cells(paths[TWO_PASSES, check, "layout"]) for check in CHECKS_OF_PATHS]
    three = r"([\d.]+), ([\d.]+) and (\d+\.\d+)"
    r.numbers("small signed inputs, four references: no error, one and two in every transform, for each supply",
              r"with the check of four references the modelled path takes ([\d.]+) times the energy of the laid-out digital "
              r"transform, ([\d.]+) times with the logic of the array at ([\d.]+) V and at most ([\d.]+) times with its converters "
              rf"too; one repaired error in every transform brings this to {three}, two to {three}",
              [*small[1][:2], VDD, small[1][2], *small[2], *small[3]])
    whole = state["cells"][DIGITAL]["area_um2"] / state["wires"][DIGITAL][0]["core"][0] * 100
    r.numbers("the filling of the core of the laid-out digital transform", r"with cells on (\d+) % of its core", [whole])
    dense = state["wired"]["ntt", BACK_TO_BACK]
    r.numbers("the digital transform with the wires of a denser layout",
              r"a denser layout would lower its side, to ([\d.]+) times the power with the wires at ([\d.]+)",
              [dense[SHORTER[0]] / dense[1.0], SHORTER[0]])
    products = {x["twiddles_nJ"] for x in table(run, f"{E26_2}/system.csv")}
    r.numbers("the products between the stages (E26.2)", r"the ([\d.]+) nJ of the products between them \(E26\.2\)",
              [number(products.pop()) if len(products) == 1 else -1])


def record_stages(r, state):
    mine, digital = state["stages"], state["digital"]
    cases = list(dict.fromkeys(k[:3] for k in mine))
    r.numbers("the stages", r"The transform in stages of (\d+) points\*\* \(`stages\.csv`, (\d+) cases", [POINTS, len(cases)])
    array = next(iter(mine.values()))["layout"]["array"]
    names = {DIVISION: "repair by division", TRIAL: "repair of one by trial", NONE: "no repair"}
    rows = {}
    for way, refs in itertools.product(WAYS, (3, 4)):
        v = {s: [mine[*c, str(refs), way][s]["protection"] for c in cases] for s in STATES}
        ends = {s: (min(x), max(x)) for s, x in v.items()}
        label = f"{COUNTS[refs]} references, {names[way]}" + (", rule 7" if (way, refs) == (DIVISION, 4) else "")
        rows[label] = [ends["before"], ends["layout"], tuple(x / array * 100 for x in ends["layout"]),
                       tuple(x / digital["layout"] * 100 for x in ends["layout"])]
    r.table("check, buffers and computation again over the cases of E29",
            f"| sub-transforms of {POINTS} points: check, buffers, computation again | before, nJ per transform | with the "
            f"layout | of the arrays ({array:.1f} nJ), with the layout | of the digital transform, with the layout |",
            rows)
    best = {s: {c: min((mine[*c, str(refs), way][s]["protection"], way, refs) for way in WAYS for refs in (3, 4))[1:]
                for c in cases} for s in STATES}
    count = collections.Counter(best["layout"].values())
    r.numbers("which way costs least, and in how many cases",
              r"leaving a wrong sub-transform to the computation again costs least in (\d+) cases and the repair of one by trial "
              r"in (\d+), with (three) references",
              [count[NONE, 3], count[TRIAL, 3], "three" if {refs for _, refs in best["layout"].values()} == {3} else "?"])
    r.sentence("the same cases as before the layout, the repair by division in none",
               "the same cases as before the layout; the repair by division never",
               best["before"] == best["layout"] and all(way != DIVISION for way, _ in best["layout"].values()))


HASHES = "programs, netlists before and after the layout and technology files have the hashes that the run kept"


# ---- the check, planted errors -------------------------------------------------------------

def check(run, facts, quiet=False):
    report = C.Report(quiet)
    report.say(f"E26.3 independent check of {run.name}")
    files = expected_files(run, facts)
    missing = [p for p in files if not run.where(p).is_file()]
    report.count("files of the run, its scripts, netlists, layouts and reports, and the tables it reads", len(files),
                 len(missing), ", ".join(missing[:3]))
    if missing:
        return report
    state = {}
    check_plan(report, run, facts)
    check_logic(report, run, facts, state)
    check_wires(report, run, facts, state)
    check_timing(report, run, facts, state)
    check_energy(report, run, facts, state)
    check_mine(report, run, facts, state)
    check_sums(report, run, facts, state)
    gates = check_log(report, run, state)
    check_record(report, run, facts, gates, state)
    return report


def plant_cell(column, change, **where):
    """One cell of a table: the first row in which the named columns have these values."""
    def plant(text):
        def edit(rows):
            head = rows[0]
            k = next(i for i, row in enumerate(rows) if i and all(row[head.index(c)] == v for c, v in where.items()))
            c = head.index(column)
            old, rows[k][c] = rows[k][c], change(rows[k][c])
            return f"row {k}, {column}: {old} made {rows[k][c]}"
        return C.rewrite_csv(text, edit)
    return plant


def more(delta, decimals):
    return lambda text: f"{float(text) + delta:.{decimals}f}"


def plant_text(pattern, change):
    """The first place where a pattern is found, changed."""
    def plant(text):
        found = re.search(pattern, text, re.M)
        new = change(found)
        return text[:found.start()] + new + text[found.end():], f"{found[0][:80].strip()} made {new[:80].strip()}"
    return plant


def plant_other_net(text):
    """An input of the first cell with two inputs, given the net of its other input."""
    found = re.search(r"sky130_fd_sc_hd__nand2_\d (\S+) \(\.A\((\S+)\),\s+\.B\((\S+)\)", text)
    return text[:found.start(2)] + found[3] + text[found.end(2):], f"input A of {found[1]}: {found[2]} made {found[3]}"


def plant_open(text):
    """The wire of a net with one path, cut after its first point."""
    found = re.search(r"\+ ROUTED (li1 \( \d+ \d+ \) L1M1_PR) (M1M2_PR [^;]*?) ;", text[text.index("\nNETS "):])
    at = text.index("\nNETS ")
    return text[:at + found.end(1)] + text[at + found.end(2):], f"cut after {found[1]}"


def plant_short(text):
    """The first long wire on metal 2 of a net, one track to the side with both its vias."""
    at = text.index("\nNETS ")
    found = re.search(r"NEW met2 \( (\d+) (\d+) \) \( \* (\d+) \) M1M2_PR", text[at:])
    x = int(found[1]) + 460
    new = f"NEW met2 ( {x} {found[2]} ) ( * {found[3]} ) M1M2_PR"
    return text[:at + found.start()] + new + text[at + found.end():], f"{found[0]} moved by 0.46 um"


def plants(run, facts):
    window = next(w for w in facts["windows"] if (w.name, w.k) == (T3, 1))
    small, other = CIRCUITS[D3], CIRCUITS[REDUCTION]
    swap = {"nand": "nor", "nor": "nand"}
    return [("a power of energy.csv", run.path("energy.csv"), plant_cell("power_mW", more(1e-5, 6), name=T4)),
            ("a slack of timing.csv", run.path("timing.csv"), plant_cell("hold_slack_ns", more(1e-3, 4), circuit=S3)),
            ("a skew of timing.csv", run.path("timing.csv"), plant_cell("clock_skew_ns", more(1e-3, 4), circuit=TWO)),
            ("a wire length of layout.csv", run.path("layout.csv"),
             plant_cell("wire_length_um", more(2, 0), circuit=DIGITAL)),
            ("a share of one_array.csv", run.path("one_array.csv"),
             plant_cell("share_of_digital_layout", more(2e-4, 4), circuit=BUFFER)),
            ("a sum of stages.csv", run.path("stages.csv"),
             plant_cell("protection_nJ_layout", more(0.01, 3), device="pcmlike", way=RULE_7)),
            (A_GATE, small.routed,
             plant_text(r"sky130_fd_sc_hd__(nand|nor)2_1 ", lambda m: m[0].replace(m[1], swap[m[1]]))),
            ("a net of a routed netlist", other.routed, plant_other_net),
            ("the clock of a flip-flop in a routed netlist", small.routed,
             plant_text(r"\.CLK\(\\clknet_2_0__leaf_g_three\.u_stream\.gclk \)", lambda m: ".CLK(clknet_1_0__leaf_clk)")),
            ("an open wire in a DEF", other.layout, plant_open),
            ("a wire of a DEF in the way of another", small.layout, plant_short),
            ("a violation of a layout report", other.report,
             plant_text(r"Number of violations = 0\.(?![\s\S]*Number of violations)", lambda m: "Number of violations = 1.")),
            ("a value that a check printed", run.path(f"rtl/{window.lines}"),
             plant_text(r"^(C 1 1 \d+) (\d+)", lambda m: f"{m[1]} {(int(m[2]) + 1) % Q}")),
            ("a power report", window.power,
             plant_text(r"^(Total +\S+ +\S+ +\S+ +)(\S+)", lambda m: f"{m[1]}{float(m[2]) * 1.0001:.6e}")),
            ("a verdict of E29", f"{E29}/system.csv",
             plant_cell("recomputed_per_transform", more(0.01, 5), radix="16", device="hermes2", time="1 day",
                        scheme="3 references, repair or recompute")),
            ("a power of wires.csv", run.path("wires.csv"),
             plant_cell("power_mW_wires_x_0.707", more(1e-5, 6), circuit=REDUCTION)),
            ("a ratio of paths.csv", run.path("paths.csv"),
             plant_cell("logic_at_1.8_V_over_digital", more(2e-3, 3), netlist="layout", path=TWO_PASSES)),
            ("a number of the Record", PROTOCOL, plant_text(r"it takes 1\.99 times", lambda m: "it takes 1.98 times")),
            ("a cell of a table of the Record", PROTOCOL, plant_text(r"\| 439\.7|71\.9 to 439\.7", lambda m: "71.9 to 438.7"))]


A_GATE = "a gate of a routed netlist"


def selftest(report, run, facts, before, work):
    report.say("P. planted errors, one at a time, in copies in the work folder")
    for k, (what, path, change) in enumerate(plants(run, facts)):
        copy, note = run.planted(path, change, k)
        # the hashes find every change of a file of the run by themselves: they do not count here
        failed = [t for t in check(copy, facts, quiet=True).failed if t not in before and t != HASHES]
        report.count(f"planted {what} ({note}): caught", 1, int(not failed),
                     f"by {len(failed)} items: " + "; ".join(t[:60] for t in failed[:3]))
        if what == A_GATE:
            planted_gate(report, run, facts, copy.where(path), work)


def planted_gate(report, run, facts, path, work):
    """The same netlist in my simulation of the window without an error: its outputs or its power."""
    window = next(w for w in facts["mine"] if (w.name, w.k) == (D3, 0))
    netlist = Netlist(path.read_text(), facts["library"])
    vectors, stem, _ = my_vectors(run, window, facts["all"])
    drive, read, want = drive_of(window, netlist, vectors)
    circuit = CIRCUITS[D3]
    kept, circuit.routed = circuit.routed, str(path)
    try:
        simulate(window, "planted_gate", drive, netlist, work)
    finally:
        circuit.routed = kept
    got, _ = read(drive.read((work / "sim" / "planted_gate" / "out.txt").read_text()))
    same = np.array_equal(got, want[:len(got)]) and len(got) >= window.count
    power = [C.power_of((work / "sim" / s / "power.txt").read_text())[0] for s in ("planted_gate", stem)]
    report.count("the same gate in my simulation of the window without an error: caught", 1,
                 int(same and abs(power[0] / power[1] - 1) < 1e-3),
                 f"{'the outputs are the same' if same else 'other verdicts'}, power {power[0]:.4f} instead of "
                 f"{power[1]:.4f} mW")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="results/E26.3/<run>")
    parser.add_argument("--work", required=True, help="folder for timing, simulations and activity")
    parser.add_argument("--all", action="store_true", help="simulate all windows that my bench can drive")
    parser.add_argument("--reuse", action="store_true",
                        help="take what is in the work folder where its inputs are the same")
    parser.add_argument("--selftest", action="store_true", help="plant one error at a time in copies; each must be caught")
    arguments = parser.parse_args()
    folder, work = Path(arguments.run).resolve(), Path(arguments.work).resolve()
    os.chdir(ROOT)
    folder = Path(os.path.relpath(folder))
    run = C.Run(folder, work)
    facts = prepare(run, work, arguments.all, arguments.reuse)
    report = check(run, facts)
    if arguments.selftest:
        selftest(report, run, facts, set(report.failed), work)
    report.total()
    (folder / "independent_check.txt").write_text("\n".join(report.lines) + "\n")
    sys.exit(0 if report.passed else 1)


if __name__ == "__main__":
    main()
