"""Independent check of E26.6, from its protocol, its circuits and the outputs of a run.

I decide every vector of the run again with my own decoder, a search over all places, form the
transforms and the words read from the buffers from the input files, and compare them with every line
that the testbenches printed; the errors of the devices of E29 I draw again from their seeds, for
arrays of 4 and of 8 rows. I map the twelve circuits again and compare the netlists line for line,
take their timing and delays with my own scripts, and simulate windows of every circuit with one test
bench of my own, which is driven by a list of times and values. The switching power I also count
myself, from the changes of every net and the pins behind it. The run tries one wrong coefficient with
all 50 values of A in RTL, but gives the netlists only 24 of these cases; I let the netlists that
repair, and their RTL, decide all of them. Every table is then formed again from the reports and from
E26.1, E26.2 and E10.1, the gates are taken again, and every number of the Record is traced. No code
and no parameter file of the experiment is imported; the bench, the decoder and the reader of
netlists come from the independent check of E26.3, mapping and timing from that of E26.2, how reports
are read and tables compared from that of E26.1. With --selftest I plant one error at a time in
copies (in the work folder) and each must be caught.

    python3 -B experiments/E26.6/independent/e26_6_check.py --run results/E26.6/<run> \\
        --work <empty folder for what I build> [--reuse] [--selftest]

What I check:
 A. the files, the scripts and the constants of the circuits (R0);
 B. the vectors of the windows and of the decisions;
 C. the lines of every simulation (G1, G2) and decisions.csv;
 D. netlists, areas and timing (implementation.csv, G3);
 E. energy.csv from the reports, and my simulations;
 F. each.csv and per_transform.csv;
 G. log and gates;
 H. the Record (R4).
"""
import argparse
import ast
import collections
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


D = load_module("experiments/E26.3/independent/e26_3_check.py", "e26_3_check")       # bench, decoder, netlists
B = load_module("experiments/E26.2/independent/e26_2_check.py", "e26_2_check")       # mapping and timing
C = D.C                                                                              # reports, tables, Record
B.C = C
number, table = C.number, C.table

PROTOCOL = "experiments/E26.6/E26_6_protocol.md"
OUT, SCRIPTS = "synth/E26.6/out", "synth/E26.6"
E10_1 = "results/E10.1/20261226_0226/per_transform.csv"
E26_1, E26_2 = "results/E26.1/20261226_1439", "results/E26.2/20261227_0625"
E26_3, E27_2 = "results/E26.3/20261229_1815", "results/E27.2/20261227_1438"
E29, E5_1 = "results/E29/20261225_2249", "results/E5.1/20261224_2157"
E31_2 = "results/E31.2/20261230_0029"
E29_CHECK, E26_2_CONFIG = "experiments/E29/independent/e29_check.py", f"{E26_2}/config.json"

Q, CLOCK_NS, VDD = 7681, 10, 1.8
SIZES = (4, 8)
PERIOD = {4: 176, 8: 275}                       # cycles between two sub-transforms
AGAIN = {4: 19, 8: 36}                          # cycles of a computation, its outputs included
SOME, EACH, DEVICE_ERRORS = 24, 512, {4: 143, 8: 512}
RTL, ZERO, CELL = "rtl", "zero delay", "cell delays"
BOTH = (ZERO, CELL)
AFTER = {RTL: 1000, ZERO: 1000, CELL: 350}      # ps from a clock edge to the change of an input
TRIED = 50                                      # values of one wrong coefficient that the run takes

CLEAN, ONE, CANCEL, PAIR, THREE, EIGHT = (
    "no error", "one wrong coefficient", "a pair that cancels in s0", "two wrong coefficients, values in A",
    "three wrong coefficients, values in A", "eight wrong coefficients, values in A")
KINDS = {4: [CLEAN, ONE, CANCEL, PAIR, THREE], 8: [CLEAN, ONE, CANCEL, PAIR, THREE, EIGHT]}
SINGLES = "one wrong coefficient, every coordinate and value of A"
NO_PLACE, DEVICES = "syndromes of one error at no place", "wrong outputs of the devices of E29"
ANY, ALL_WRONG = "two wrong coefficients of any value", "wrong in every coefficient, any value"
ONCE = "one after the other"
NONE, TRIAL = "no repair", "repair of one by trial"
WAYS = {NONE: "detector", TRIAL: "trial"}
PLANS = {"16 x 16": {16: 32}, "8 x 8 x 4": {8: 64, 4: 64}, "4 x 4 x 4 x 4": {4: 256}}
ARRAYS = {"16 x 16": "stage of 16 points of E29, 1-bit cells", "4 x 4 x 4 x 4": "stage of 4 points of E29, 1-bit cells"}


def sets_of(n):
    """The sets of decisions for a size, with their numbers."""
    eight = [(EIGHT, EACH)] if n == 8 else []
    return [(CLEAN, 16), (SINGLES, n * TRIED), (CANCEL, EACH), (PAIR, EACH), (THREE, EACH), *eight, (ANY, EACH),
            (ALL_WRONG, EACH), (NO_PLACE, EACH), (DEVICES, DEVICE_ERRORS[n])]


# ---- circuits and simulations --------------------------------------------------------------

def slug(name):
    return name.replace(", ", "_").replace(" ", "_")


class Circuit:
    """A circuit: its size, references, what it does, its sources and its netlist."""

    def __init__(self, kind, n, refs, top, sources):
        self.kind, self.n, self.refs, self.top = kind, n, refs, top
        self.name = f"buffer, {n} words" if kind == "buffer" else f"{kind}{refs or ''}, {n} points"
        self.slug = slug(self.name)
        self.sources = [f"rtl/E26.6/points{n}.v", *sources]
        self.netlist = f"{OUT}/{self.slug}.v"
        self.is_check = refs > 0
        # for the mapping and the timing of the check of E26.2
        B.DESIGNS[self.name] = B.Design(top, self.netlist, "", self.sources, n, refs)


GATE, HORNER, BARRETT = "rtl/E26/clock_gate.v", "rtl/E26/horner_step.v", "rtl/E5.1/modmul_barrett.v"
STREAMS = ["rtl/E26/checker_stream.v", "rtl/E26/checker_stream4.v"]


def all_circuits():
    out = []
    for n in SIZES:
        for kind in ("detector", "trial"):
            for refs in (3, 4):
                three = ["rtl/E26.2/three_references.v"] if refs == 3 else []
                out.append(Circuit(kind, n, refs, f"{kind}_top", [*three, GATE, HORNER, *STREAMS,
                                                                  f"rtl/E26.2/{kind}_stream.v", BARRETT]))
        out.append(Circuit("recomputation", n, 0, "ntt_small", [GATE, "rtl/E26/modsub.v", "rtl/E5.1/modadd.v", BARRETT,
                                                                "rtl/E26.2/ntt_small.v"]))
        out.append(Circuit("buffer", n, 0, "output_buffer", [GATE, "rtl/E26.6/output_buffer.v"]))
    return {c.name: c for c in out}


CIRCUITS = all_circuits()


class Sim:
    """One simulation of the run: a window (k a number) or a stream of decisions (`decisions`, `alone`)."""

    def __init__(self, circuit, k, simulation, label, files, count, period=None):
        self.circuit, self.k, self.simulation, self.label = circuit, k, simulation, label
        self.files, self.count, self.period = files, count, period
        self.stem = f"{circuit.slug}_{k}_{simulation.replace(' ', '_')}"
        self.lines = f"rtl/{circuit.n}_points/{self.stem}.txt"
        self.window, self.power = isinstance(k, int), isinstance(k, int) and simulation != RTL
        tail = f"{k}_{simulation.replace(' ', '_')}"
        self.report, self.script = f"{OUT}/{circuit.slug}_power_{tail}.txt", f"{SCRIPTS}/power_{circuit.slug}_{tail}.tcl"

    def vectors(self, run):
        return [C.words(run, run.path(f"rtl/{self.circuit.n}_points/{f}.hex")) for f in self.files]


def plural(k):
    return f"{k} repair{'' if k == 1 else 's'}"


def all_simulations():
    out = []
    for c in CIRCUITS.values():
        n, period = c.n, PERIOD[c.n]
        if c.is_check:
            whole, some = (sum(f(m) for _, m in sets_of(n)) for f in (int, lambda m: min(m, SOME)))
            for name, simulation, part, count in (("decisions", RTL, "all", whole), ("alone", RTL, "all", whole),
                                                  ("decisions", ZERO, "some", some), ("decisions", CELL, "some", some)):
                out.append(Sim(c, name, simulation, name, [f"decisions_{c.refs}_{part}_{v}" for v in "yx"], count))
            windows = [(kind, [f"window_{c.refs}_{k}_{v}" for v in "yx"], 8, period) for k, kind in enumerate(KINDS[n])]
        elif c.kind == "recomputation":
            windows = [(ONCE, [f"recompute_{n}_0_x"], 16, 0),
                       (f"one every {period} cycles", [f"recompute_{n}_{period}_x"], 16, period)]
        else:
            windows = [(f"{plural(k)}, {period} cycles", [f"buffer_{n}_{k}_{v}" for v in "yf"], 8, period) for k in range(3)]
        for k, (label, files, count, every) in enumerate(windows):
            for simulation in (BOTH if c.is_check else (RTL, *BOTH)):
                out.append(Sim(c, k, simulation, label, files, count, every))
    return out


def expected(sim, vectors):
    """What a simulation must give, by my own model: the decisions (verdict, place, value), the
    outputs of the transforms or the words read."""
    c, n = sim.circuit, sim.circuit.n
    if c.is_check:
        out = D.decide(vectors[0].reshape(-1, n), vectors[1].reshape(-1, c.refs), n, c.refs, False)[:, [0, 2, 3]]
        return out if c.kind == "trial" else np.where(out[:, :1] == 0, 0, 2) * np.array([1, 0, 0])
    if c.kind == "recomputation":
        return D.transform(vectors[0].reshape(-1, n), n)
    words = vectors[0].reshape(-1, n).copy()
    for row, pair in zip(words, vectors[1].reshape(-1, 2).tolist()):
        for word in pair:
            if word >> 23 & 1:
                row[word >> 13 & 255] = (row[word >> 13 & 255] - (word & 8191)) % Q
    return words


def drive_of(sim, netlist, vectors):
    """My inputs for a window, and how its outputs are read."""
    c, n = sim.circuit, sim.circuit.n
    D.AFTER = AFTER[sim.simulation]
    if c.is_check:
        return D.stream_drive(netlist, vectors[0].reshape(-1, n), vectors[1].reshape(-1, c.refs), sim.period)
    if c.kind == "recomputation":
        return D.digital_drive(netlist, vectors[0].reshape(-1, n), sim.period or AGAIN[n], True)
    return D.buffer_drive(netlist, vectors[0].reshape(-1, n), vectors[1], sim.period)


# the windows that I simulate again, by both simulations: no error and one wrong coefficient of every
# check, the computations, the buffers
def is_mine(sim):
    return sim.power and (not sim.circuit.is_check or sim.k in (0, 1))


def changes(path):
    """Changes of every net of the circuit in an activity file, bit by bit, and its length (s), at most
    one for a net and an instant, as OpenSTA counts them: with every gate at once a net can change
    more than once before it settles. A change to or from an unknown value counts half."""
    names, count, values, seen, starting = {}, {}, {}, {}, False
    depth, now, first = 0, 0, None
    with open(path) as lines:
        for line in lines:
            if line.startswith("$scope"):
                depth += 1
            elif line.startswith("$upscope"):
                depth -= 1
            elif line.startswith("$var") and depth == 2:
                _, _, width, key, name, *span = line.split()
                high, low = (int(v) for v in span[0].strip("[]").split(":")) if len(span) > 1 else (None, None)
                step = -1 if high is None or high >= low else 1
                names[key] = [(name.lstrip("\\"), None if high is None else high + step * i) for i in range(int(width))]
            elif line.startswith("$enddefinitions"):
                break
        for line in lines:
            mark = line[0]
            if mark == "#":
                now = int(line[1:])
                first = now if first is None else first
            elif line.startswith("$dumpvars"):
                starting = True
            elif line.startswith("$end"):
                starting = False
            elif mark in "01xzb":
                word, key = line[1:].split() if mark == "b" else (mark, line[1:-1])
                bits = names.get(key)
                if bits is None:
                    continue
                if len(word) < len(bits):
                    word = word.rjust(len(bits), "0" if word[0] == "1" else word[0])
                old = values.get(key, word)
                if not starting and old != word:
                    for bit, a, b in zip(bits, old, word):
                        if a != b and seen.get(bit) != now:
                            seen[bit] = now
                            count[bit] = count.get(bit, 0) + (1 if a in "01" and b in "01" else 0.5)
                values[key] = word
    return count, (now - first) * 1e-12


def simulate(sim, stem, drive, netlist, work, power):
    """A simulation with my bench: what it prints and, for a window, the power report and the switching
    power by my own count."""
    c = sim.circuit
    folder, sdf = work / "sim" / stem, work / "sta" / c.slug / "icarus.sdf"
    lines, bench = drive.lines(), drive.bench()
    inputs = [ROOT / s for s in c.sources] if sim.simulation == RTL else [ROOT / c.netlist, ROOT / C.CELL_MODELS]
    inputs += [sdf] if sim.simulation == CELL else []
    same, done, marks = D.same_inputs(folder, inputs, lines + bench + str(drive.window) + str(power))
    if same:
        return
    (folder / "bench.v").write_text(bench)
    (folder / "events.txt").write_text(lines)
    vvp, vcd = folder / "sim.vvp", folder / "activity.vcd"
    how = ["iverilog", "-g2012", "-s", "bench", "-o", str(vvp)]
    models = {RTL: [*C.SIZE, *c.sources], ZERO: ["-DFUNCTIONAL", "-DUNIT_DELAY=#1", C.PRIMITIVES, C.CELL_MODELS, c.netlist],
              CELL: ["-gspecify", C.PRIMITIVES, str(work / "cells_timing.v"), c.netlist]}[sim.simulation]
    C.sh([*how, *models, str(folder / "bench.v")])
    extra = [f"+SDF={sdf}"] if sim.simulation == CELL else []
    out, err = C.sh(["vvp", "-n", str(vvp), *extra, f"+EVENTS={folder}/events.txt", f"+FROM={drive.window[0]}",
                     f"+TO={drive.window[1]}", *([f"+VCD={vcd}"] if power else ["+VCD=/dev/null"])])
    (folder / "out.txt").write_text(out)
    (folder / "messages.txt").write_text("\n".join(
        line for line in (out + err).splitlines() if "SDF" in line and "Cannot find" not in line))
    if power:
        script = folder / "power.tcl"
        script.write_text("\n".join(C.sta_head(C.TYPICAL, c.netlist, c.top, CLOCK_NS) + [
            f"read_vcd -scope bench/DUT {vcd}", "report_activity_annotation", "report_power -digits 6"]) + "\n")
        C.sh(["sta", "-no_splash", "-exit", str(script)], folder / "power.txt")
        counts, seconds = changes(vcd)
        own = D.switching_power(netlist, D.ClockTree(netlist), counts, seconds, {})
        (folder / "switching.json").write_text(json.dumps(own) + "\n")
        vcd.unlink()
    vvp.unlink()
    done.write_text(json.dumps(marks) + "\n")


# ---- what I make before the comparison -----------------------------------------------------

def device_errors(n, seed, instances=4, inputs=512):
    """The errors of wrong sub-transforms of the devices of E29 on arrays of n rows: first stage, every
    device, calibration and time, with the deviations and the trace model of its independent check;
    of the wrong ones of every case the first, then as many as are kept in the order of a permutation."""
    e29 = B.load_module(E29_CHECK, "e29_check")
    stage = object.__new__(e29.Staging)                       # 8 is no root of 256: one stage alone
    w = D.root(n)
    stage.r, stage.L = n, 1
    stage.F = np.array([[pow(w, a * b % n, Q) for b in range(n)] for a in range(n)], dtype=np.int64)
    stage.slices = [stage.F >> k & 1 for k in range(e29.BITS)]
    e25, rng, out = e29.import_e25(), np.random.default_rng([seed, 1]), []
    cases = list(itertools.product(range(3), range(2), range(instances)))
    each = -(-EACH // (len(cases) * len(e29.TIMES))) + 8
    for d, c, k in cases:
        deviations = e29.e25_deviations(e25, d, c, n, k, stage)[0]
        for j in range(len(e29.TIMES)):
            e, _ = e29.array_errors(deviations[j], rng.integers(0, Q, (n, inputs)))
            out.append(e[:, np.flatnonzero(e.any(axis=0))[:each]])
    out = np.concatenate(out, axis=1)
    return out[:, rng.permutation(out.shape[1])[:EACH]].T


def every_single(n, refs):
    """One wrong coefficient at every place with every one of the 50 values of A, on uniform inputs of
    my own: outputs, inputs of the references, and the errors."""
    rng = np.random.default_rng([266, n])
    errors = np.array([(i, v) for i in range(n) for v in D.VALUES.tolist()])
    x = rng.integers(0, Q, (len(errors), n))
    y = D.transform(x, n)
    y[np.arange(len(errors)), errors[:, 0]] = (y[np.arange(len(errors)), errors[:, 0]] + errors[:, 1]) % Q
    return y, x[:, :refs], errors


def prepare(run, work, reuse):
    if not reuse:
        for part in ("map", "sta", "sim", "planted"):
            shutil.rmtree(work / part, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    (work / "cells_timing.v").write_text(C.strip_timing_checks((ROOT / C.CELL_MODELS).read_text())[0])
    library = D.read_library(C.TYPICAL)
    sims = all_simulations()
    for c in CIRCUITS.values():
        B.my_mapping(c.name, work, reuse)
        B.my_timing(c.name, work, reuse)
        print(f"    mapped and timed: {c.name}", file=sys.stderr, flush=True)
    mine = [s for s in sims if is_mine(s)]
    for s in mine:
        netlist = D.netlist_of(run, s.circuit.netlist, library)
        drive, _ = drive_of(s, netlist, s.vectors(run))
        simulate(s, s.stem, drive, netlist, work, True)
    singles = []
    for c in (c for c in CIRCUITS.values() if c.kind == "trial"):
        y, x, _ = every_single(c.n, c.refs)
        for simulation in (RTL, *BOTH):
            s = Sim(c, "singles", simulation, SINGLES, [], len(y), c.n + 1 + 45)        # longer than any verdict
            drive, _ = drive_of(s, D.netlist_of(run, c.netlist, library), [y, x])
            simulate(s, s.stem, drive, D.netlist_of(run, c.netlist, library), work, False)
            singles.append(s)
        print(f"    simulated: {c.name}", file=sys.stderr, flush=True)
    seed = json.loads((ROOT / E26_2_CONFIG).read_text())["config"]["VEC_SEED"]
    return {"library": library, "sims": sims, "mine": mine, "singles": singles,
            "device errors": {n: device_errors(n, seed) for n in SIZES}}


# ---- A: files, scripts, constants ----------------------------------------------------------

TABLES = ["implementation", "decisions", "energy", "each", "per_transform"]
HASHES = "programs, circuits, testbenches and earlier tables have the hashes that the run kept"


def log_name(run):
    return f"logs/E26.6/E26.6_{run.name}.log"


def expected_files(run, facts):
    files = [run.path(f"{t}.csv") for t in TABLES] + [run.path("config.json"), log_name(run), PROTOCOL, E10_1]
    for c in CIRCUITS.values():
        files += [c.netlist, *c.sources, f"{OUT}/{c.slug}_stat.txt", f"{SCRIPTS}/{c.slug}.ys",
                  *(f"{OUT}/{c.slug}_{t}.txt" for t in ("timing", "timing_slow")),
                  *(f"{SCRIPTS}/{t}_{c.slug}.tcl" for t in ("timing", "timing_slow"))]
    for s in facts["sims"]:
        files += [run.path(s.lines), *(run.path(f"rtl/{s.circuit.n}_points/{f}.hex") for f in s.files)]
        files += [s.report, s.script] if s.power else []
    files += [f"{e}/energy.csv" for e in (E26_1, E26_2, E26_3, E27_2)] + [f"{E29}/system.csv", f"{E5_1}/units.csv",
                                                                               f"{E31_2}/fits.csv"]
    return list(dict.fromkeys(files))


def check_plan(report, run, facts, state):
    report.say("A. files, scripts, constants")
    marks = json.loads(run.text(run.path("config.json")))["files"]
    changed = [p for p, v in marks.items() if C.sha256_of(run.where(p)) != v]
    report.count(HASHES, len(marks), len(changed), ", ".join(changed[:3]))
    differ = []
    for c in CIRCUITS.values():
        mine = B.yosys_script(c.name, f"{OUT}/{c.slug}_stat.txt", c.netlist)
        if C.script_lines(run.text(f"{SCRIPTS}/{c.slug}.ys")) != mine:
            differ.append(c.name)
    report.count("the mapping of every circuit is that of E26.2, with these sources", len(CIRCUITS), len(differ),
                 ", ".join(differ[:3]))
    differ, scripts = [], 0
    for c in CIRCUITS.values():
        for corner, library in (("timing", C.TYPICAL), ("timing_slow", C.SLOW_CORNER)):
            lines = C.script_lines(run.text(f"{SCRIPTS}/{corner}_{c.slug}.tcl"))
            wanted = [f"read_liberty {library}", f"read_verilog {c.netlist}", f"link_design {c.top}",
                      f"create_clock -name clk -period {CLOCK_NS} [get_ports clk]", "set_input_delay 0 -clock clk $ins",
                      "set_output_delay 0 -clock clk [all_outputs]", f"set_load {C.LOAD} [all_outputs]"]
            scripts += 1
            differ += [f"{corner} {c.name}"] * any(w not in lines for w in wanted)
    for s in (s for s in facts["sims"] if s.power):
        lines = C.script_lines(run.text(s.script))
        head = C.sta_head(C.TYPICAL, s.circuit.netlist, s.circuit.top, CLOCK_NS)
        scripts += 1
        differ += [s.stem] * (lines[:4] != head or not lines[-2].endswith(f"/{s.stem}.vcd") or len(lines) != 6)
    report.count("the scripts of timing and power: library, netlist, clock of 10 ns, ports at the clock edge, the activity of "
                 "their window", scripts, len(differ), ", ".join(differ[:3]))
    wrong, values = [], 0
    for n in SIZES:
        w = D.root(n)
        text = run.text(f"rtl/E26.6/points{n}.v")
        found = {k: int(v) for k, v in re.findall(r"`define (\w+)\s+(\d+)", text)}
        want = {"Q_MODULUS": Q, "Q_WIDTH": 13, "N_POINTS": n, "N_WIDTH": n.bit_length() - 1,
                **{f"W{r}_CONST": pow(w, -r, Q) for r in (1, 2, 3)}}
        tables = {"inv": [pow(w, -i, Q) for i in range(n)], "tw": [pow(w, i, Q) for i in range(n // 2)]}
        wrong += [f"points{n}.v"] * (found != want or pow(w, n, Q) != 1 or pow(w, n // 2, Q) != Q - 1)
        for name, column in tables.items():
            values += len(column)
            wrong += [f"tab_{name}{n}"] * (C.words(run, f"rtl/E26.6/tab_{name}{n}.hex").tolist() != column)
    report.count("R0: w = omega^(256/n) has order n, the constants are w^(-1), w^(-2), w^(-3), the tables w^(-i) and w^t",
                 values + 14, len(wrong), ", ".join(wrong))
    state["R0"] = not wrong
    old, new = (re.sub(r"//[^\n]*", "", run.text(p)) for p in ("rtl/E26.1/output_buffer.v", "rtl/E26.6/output_buffer.v"))
    new = re.sub(r"\n\s*localparam integer GROUPS = \(N \+ 15\) / 16;", "", new).replace("W*GROUPS-1", "W*(N/16)-1").replace(
        "j < GROUPS", "j < N / 16")
    report.count("output_buffer.v is that of E26.1 with the number of its groups of 16 words rounded up, nothing else", 1,
                 int(new.split() != old.split()))


# ---- B: vectors ----------------------------------------------------------------------------

def syndromes(y, x, n):
    refs = x.shape[1]
    g = np.array([[pow(D.root(n), -r * k % n, Q) for k in range(n)] for r in range(refs)], dtype=np.int64)
    return (y @ g.T - n * x) % Q, g


def given_by(s, g, m, in_a=True):
    """Which rows of syndromes m wrong coefficients at different places can give, with values in A or
    any. For three places the third and its value are tried, and the rest is a pair."""
    refs, n = g.shape
    inverse = D_INVERSE
    out = np.zeros(len(s), dtype=bool)
    if m == 1:
        for i in range(n):
            v = s[:, 0]
            out |= (v != 0) & (s == v[:, None] * g[:, i] % Q).all(axis=1) & (D.IN_VALUES[v] | (not in_a))
        return out
    if m == 2:
        for i, j in itertools.combinations(range(n), 2):
            a = (s[:, 1] - s[:, 0] * g[1, j]) % Q * inverse[(g[1, i] - g[1, j]) % Q] % Q
            b = (s[:, 0] - a) % Q
            good = (a != 0) & (b != 0)
            if in_a:
                good &= D.IN_VALUES[a] & D.IN_VALUES[b]
            for r in range(2, refs):
                good &= (a * g[r, i] + b * g[r, j]) % Q == s[:, r]
            out |= good
        return out
    for i in range(n):
        others = [k for k in range(n) if k != i]
        for v in D.VALUES:
            out |= given_by((s - v * g[:, i]) % Q, g[:, others], 2)
    return out


D_INVERSE = np.array([0] + [pow(v, Q - 2, Q) for v in range(1, Q)], dtype=np.int64)


def of_kind(s, g, kind):
    """Whether every row of syndromes is one of an error of this kind, as far as they show it."""
    wrong = (s != 0).any(axis=1)
    if kind == CLEAN:
        return ~wrong
    if kind in (ONE, SINGLES):
        return given_by(s, g, 1)
    if kind == CANCEL:
        return wrong & (s[:, 0] == 0) & given_by(s, g, 2)
    if kind == PAIR:
        return given_by(s, g, 2)
    if kind == THREE:
        return given_by(s, g, 3)
    if kind == ANY:
        return given_by(s, g, 2, in_a=False)
    if kind == NO_PLACE:
        products = (s[:, 0] * s[:, 2] - s[:, 1] ** 2) % Q == 0
        if s.shape[1] == 4:
            products &= (s[:, 0] * s[:, 3] - s[:, 1] * s[:, 2]) % Q == 0
        return products & (s[:, 0] != 0) & ~given_by(s, g, 1, in_a=False)
    return wrong


def check_vectors(report, run, facts, state):
    report.say("B. the vectors of the windows and of the decisions")
    report.equal("A: {+-2^k mod q, k = 0 .. 24}, 50 values", [50], [len(D.VALUES)])
    kept = sorted(str(p.relative_to(ROOT / run.path("rtl"))) for p in (ROOT / run.path("rtl")).rglob("*") if p.is_file())
    wanted = {s.lines[4:] for s in facts["sims"]} | {f"{s.circuit.n}_points/{f}.hex" for s in facts["sims"] for f in s.files}
    report.equal("rtl/: the inputs and the lines of every simulation of the protocol, no other", sorted(wanted), kept)
    state["tried"] = {}
    for n in SIZES:
        bounds = np.cumsum([0] + [m for _, m in sets_of(n)])
        some = np.cumsum([0] + [min(m, SOME) for _, m in sets_of(n)])
        for refs in (3, 4):
            read = lambda part: [C.words(run, run.path(f"rtl/{n}_points/decisions_{refs}_{part}_{v}.hex")).reshape(-1, k)
                                 for v, k in (("y", n), ("x", refs))]
            (y, x), (y2, x2) = read("all"), read("some")
            s, g = syndromes(y, x, n)
            differ = [f"{kind}: {int((~of_kind(s[a:b], g, kind)).sum())}" for (kind, _), a, b in
                      zip(sets_of(n), bounds, bounds[1:]) if not of_kind(s[a:b], g, kind).all()]
            report.count(f"decisions_{refs}, {n} points: {bounds[-1]} outputs, every one with the syndromes of its set", len(y),
                         len(differ) + int(len(y) != bounds[-1]) + int(max(y.max(), x.max()) >= Q), "; ".join(differ))
            a, b = bounds[1:3]
            places = [int(np.flatnonzero((g * v[0] % Q == v[:, None]).all(axis=0))[0]) for v in s[a:b]]
            pairs = sorted(zip(places, s[a:b, 0].tolist()))
            values = sorted({v for _, v in pairs})
            state["tried"][n] = values
            report.equal(f"decisions_{refs}, {n} points: one wrong coefficient at every place with each of the {TRIED} values "
                         f"of A", sorted(itertools.product(range(n), D.VALUES[:TRIED].tolist())), pairs)
            errors = facts["device errors"][n]
            report.equal(f"decisions_{refs}, {n} points: the last {len(errors)} carry the errors of the devices of E29 on arrays "
                         f"of {n} rows, as I draw them", (errors @ g.T % Q).tolist(), s[bounds[-2]:].tolist(),
                         f"up to {np.count_nonzero(errors, axis=1).max()} wrong coefficients")
            rows, rows2 = np.concatenate([y, x], axis=1), np.concatenate([y2, x2], axis=1)
            outside = abs(len(rows2) - some[-1])
            for a, b, c, d in zip(bounds, bounds[1:], some, some[1:]):
                taken = {tuple(r) for r in rows2[c:d].tolist()}
                outside += len(taken - {tuple(r) for r in rows[a:b].tolist()})
            report.count(f"decisions_{refs}, {n} points: the netlists take up to {SOME} vectors of every set", len(rows2),
                         int(outside))
    bad, values = [], 0
    for sim in (s for s in facts["sims"] if s.window and s.circuit.kind == "detector" and s.simulation == CELL):
        y, x = sim.vectors(run)
        s, g = syndromes(y.reshape(-1, sim.circuit.n), x.reshape(-1, sim.circuit.refs), sim.circuit.n)
        values += len(s)
        if len(s) != 10 or not of_kind(s, g, sim.label).all():
            bad.append(sim.files[0])
    report.count("windows of the checks: ten outputs of their kind, one more before and after the eight", values, len(bad),
                 ", ".join(bad))
    bad = []
    for n in SIZES:
        x = [C.words(run, run.path(f"rtl/{n}_points/recompute_{n}_{p}_x.hex")) for p in (0, PERIOD[n])]
        if len(x[0]) != 16 * n or x[0].max() >= Q or x[0].tolist() != x[1].tolist():
            bad.append(f"recompute_{n}")
        for k in range(3):
            y, f = (C.words(run, run.path(f"rtl/{n}_points/buffer_{n}_{k}_{v}.hex")) for v in "yf")
            f = f.reshape(-1, 2)
            at, valid = f >> 13 & 255, f >> 23 & 1
            if (len(y) != 8 * n or y.max() >= Q or (valid.sum(axis=1) != k).any() or at.max() >= n
                    or ((at[:, 0] == at[:, 1]) & (valid.sum(axis=1) == 2)).any()):
                bad.append(f"buffer_{n}_{k}")
    report.count("computations: the same 16 inputs at both cadences; buffers: 8 outputs with 0, 1 and 2 repairs at different "
                 "places", 8, len(bad), ", ".join(bad))


# ---- C: lines and decisions ----------------------------------------------------------------

def compare(run, sim, text):
    """The lines of a simulation against my model: values, values that differ, outputs that differ as
    the run counts them, the lines."""
    c, n = sim.circuit, sim.circuit.n
    key = run.path(f"rtl/{n}_points/{sim.files[0]}.hex"), ("model", c.kind, c.refs)
    if key not in run.memo:
        run.memo[key] = expected(sim, sim.vectors(run))
    model = run.memo[key]
    if c.is_check:
        found, strange = C.lines_of(text, {"C": 5, "T": 2, "W": 1})
        got = np.array(found["C"], dtype=np.int64).reshape(-1, 5)
        wrong = int((got[:, 1:4] != model[:len(got)]).any(axis=1).sum()) if len(got) <= len(model) else len(got)
        differ = wrong + strange + int((got[:, 0] != np.arange(len(got))).sum())
        if sim.window:
            at = (got[:, 0] - 1) * sim.period + n + got[:, -1]
            inside = int(((at >= 0) & (at < sim.count * sim.period)).sum())
            differ += int(found["W"] != [[sim.count * sim.period]]) + abs(inside - sim.count)
            differ += int(not sim.count <= len(got) <= sim.count + 1)
        else:
            differ += abs(len(got) - sim.count)
            wrong += abs(len(got) - sim.count)
        return got.size, differ, wrong, got
    letter = {"recomputation": "Y", "buffer": "B"}[c.kind]
    found, strange = C.lines_of(text, {letter: n + 1, "T": 2, "W": 1})
    got = np.array(found[letter], dtype=np.int64).reshape(-1, n + 1)
    same = got[:, 1:].shape == model.shape
    wrong = int((got[:, 1:] != model).any(axis=1).sum()) if same else len(model)
    closing = sim.count * (sim.period or AGAIN[n])
    differ = wrong + strange + int(found["W"] != [[closing]]) + int(got[:, 0].tolist() != list(range(len(got))))
    if letter == "Y":
        differ += int(found["T"] != [[k, AGAIN[n] - 1] for k in range(sim.count)])
    return model.size, differ, wrong, got


def check_lines(report, run, facts, state):
    report.say("C. the lines of every simulation of the run against my model; decisions.csv")
    state.update({"G1": True, "G2": True, "lines": {}})
    for c in CIRCUITS.values():
        own = [s for s in facts["sims"] if s.circuit is c]
        values = differ = 0
        bad = []
        for sim in own:
            v, d, wrong, got = compare(run, sim, run.text(run.path(sim.lines)))
            state["lines"][sim.stem] = wrong, got
            values, differ = values + v, differ + d
            bad += [sim.stem] * bool(d)
        groups = {}
        for s in own:
            groups.setdefault((s.k, s.files[0]), []).append(C.result_lines(run.text(run.path(s.lines))))
        differ += sum(g != group[0] for (k, _), group in groups.items() if isinstance(k, int) for g in group[1:])
        what = {"detector": "clean where every syndrome is 0, else rejected", "trial": "one wrong coefficient repaired, any "
                "other error rejected", "recomputation": "w^(jk) x mod q", "buffer": "the words less their repairs"}[c.kind]
        report.count(f"{c.name}: every line of every simulation ({what}); the same lines in the simulations of a window",
                     values, differ, f"{len(own)} simulations" + (f"; {', '.join(bad[:3])}" if bad else ""))
        state["G1" if c.is_check else "G2"] &= not differ
    mine = []
    for c in (c for c in CIRCUITS.values() if c.is_check):
        for name, simulation, label in (("decisions", RTL, "rtl"), ("alone", RTL, "rtl, alone"), ("decisions", ZERO, ZERO),
                                        ("decisions", CELL, CELL)):
            sim = next(s for s in facts["sims"] if s.circuit is c and s.k == name and s.simulation == simulation)
            _, got = state["lines"][sim.stem]
            model = expected_of(run, sim)
            sizes = [m if simulation == RTL else min(m, SOME) for _, m in sets_of(c.n)]
            for (kind, _), a, b in zip(sets_of(c.n), np.cumsum([0] + sizes), np.cumsum(sizes)):
                part = got[a:b]
                if len(part) != b - a:
                    mine.append([])
                    continue
                verdicts = [int((part[:, 1] == v).sum()) for v in (0, 1, 2)]
                rejected = part[part[:, 1] == 2, -1]
                wrong = int((part[:, 1:4] != model[a:b]).any(axis=1).sum())
                mine.append([str(v) for v in (c.n, c.name, label, kind, b - a, *verdicts, wrong, part[:, -1].min(),
                                              part[:, -1].max(), rejected.max() if len(rejected) else 0)])
    rows = [list(r.values()) for r in table(run, run.path("decisions.csv"))]
    report.equal("decisions.csv: every set in every simulation: number, verdicts, mismatches, cycles from the last "
                 "coefficient to the verdict and to the longest rejection", mine, rows, f"{len(rows)} rows")
    state["decisions"] = sum(int(r[4]) for r in mine if r)
    state["mismatches"] = sum(int(r[8]) for r in rows)
    state["G1"] &= not state["mismatches"]


def expected_of(run, sim):
    return run.memo[run.path(f"rtl/{sim.circuit.n}_points/{sim.files[0]}.hex"), ("model", sim.circuit.kind, sim.circuit.refs)]


# ---- D: netlists and timing ----------------------------------------------------------------

BUILT = ["cell_area_um2", "setup_slack_ns", "hold_slack_ns", "max_transition_violations", "max_capacitance_violations",
         "clock_pin_net_mW", "clock_needed_slow_corner_ns"]


def timing_of(typical, slow):
    net, _ = C.clock_net(typical)
    return [C.worst(typical, "max"), C.worst(typical, "min"), *C.violators(typical), net * VDD ** 2 / CLOCK_NS,
            CLOCK_NS - C.worst(slow, "max")]


def check_circuits(report, run, facts, state):
    report.say("D. the circuits: netlists, areas, timing")
    rows = {r["design"]: r for r in table(run, run.path("implementation.csv"))}
    report.equal("implementation.csv: the twelve circuits, their sizes and netlists",
                 [[str(c.n), c.name, c.netlist] for c in CIRCUITS.values()],
                 [[r["points"], r["design"], r["netlist"]] for r in rows.values()])
    differ, reports, mine, theirs, areas, state["slow pins"] = [], [], [], [], [], {}
    for c in CIRCUITS.values():
        own, text = (B.without_head(t) for t in (run.text(f"work/map/{c.slug}/netlist.v"), run.text(c.netlist)))
        if own != text:
            differ.append(c.name)
        netlist = D.netlist_of(run, c.netlist, facts["library"])
        areas.append([sum(netlist.of(n).area for n in netlist.cells)] * 2)
        reports.append([C.stat_area(run.text(f"{OUT}/{c.slug}_stat.txt")),
                        *timing_of(run.text(f"{OUT}/{c.slug}_timing.txt"), run.text(f"{OUT}/{c.slug}_timing_slow.txt"))])
        typical, slow = (run.text(f"work/sta/{c.slug}/{k}.txt") for k in ("typical", "slow"))
        mine.append([areas[-1][0], *timing_of(typical, slow)])
        theirs.append([number(rows.get(c.name, {}).get(k)) for k in BUILT])
        state["slow pins"][c.name] = C.violators(slow)
    report.count("the twelve netlists are those that I map from the sources, line for line", len(CIRCUITS), len(differ),
                 ", ".join(differ[:3]))
    half = [0.5e-4 + 1e-6, *[0.5e-4 + 1e-9] * 2, 0, 0, 0.5e-6 + 1e-9, 0.5e-4 + 1e-9]
    report.close("implementation.csv from the reports of the run (area, slacks, pins above the limits, clock net, the clock of "
                 "the slow corner)", reports, theirs, half)
    report.close("the same from the cells of the netlists with the areas of the library, and from my timing at both corners",
                 mine, theirs, half)
    state["G3"] = all(m[1] >= 0 and m[2] >= 0 and m[3] == m[4] == 0 for m in mine)
    report.count("G3: setup and hold met at the typical corner, no pin above the limits", len(mine),
                 sum(not (m[1] >= 0 and m[2] >= 0 and m[3] == m[4] == 0) for m in mine))
    state["built"], state["clock mW"] = rows, {c: m[5] for c, m in zip(CIRCUITS, mine)}
    above = {k: v for k, v in state["slow pins"].items() if any(v)}
    report.say("    pins above the limits of transition and of capacitance at the slow corner: "
               + ("; ".join(f"{k} {v[0]} and {v[1]}" for k, v in above.items()) or "none"))


# ---- E: energies ---------------------------------------------------------------------------

def check_energy(report, run, facts, state):
    report.say("E. energy.csv from the reports and the lines; my simulations")
    rows = table(run, run.path("energy.csv"))
    sims = [s for s in facts["sims"] if s.power]
    report.equal("energy.csv: every window in both simulations, in the order of the circuits",
                 [[str(s.circuit.n), s.circuit.name, s.simulation, s.label] for s in sims],
                 [[r["points"], r["design"], r["simulation"], r["window"]] for r in rows])
    by = {(r["design"], r["simulation"], r["window"]): r for r in rows}
    frame, mine, theirs, limits, state["energy"] = [], [], [], [], {}
    for s in sims:
        row = by.get((s.circuit.name, s.simulation, s.label), {})
        found, _ = C.lines_of(run.text(run.path(s.lines)), {"W": 1})
        cycles = C.first(found["W"])
        twin = "" if s.circuit.is_check else str(state["lines"][s.stem.replace(s.simulation.replace(" ", "_"), RTL)][0])
        frame.append([[str(s.period), str(s.count), str(cycles), str(state["lines"][s.stem][0]), twin],
                      [row.get(k) for k in ("period_cycles", "count", "cycles", "mismatches", "mismatches_rtl")]])
        power = C.power_of(run.text(s.report))[0]
        whole = C.energy_of(power, state["clock mW"][s.circuit.name], cycles)
        mine.append([power, whole, whole / s.count])
        theirs.append([number(row.get(k)) for k in ("power_mW", "energy_nJ", "energy_each_nJ")])
        window = 0.5e-4 + 1e-6 * cycles * CLOCK_NS / 1000
        limits.append([0.5e-6 + 1e-9, window, window / s.count + 0.5e-5])
        state["energy"][s.circuit.name, s.simulation, s.k] = theirs[-1][2]
    report.equal("energy.csv: cadence, number of outputs, cycles as printed, mismatches in the netlist and in RTL as I count "
                 "them", [f[0] for f in frame], [f[1] for f in frame])
    state["G2"] &= all(r["mismatches"] == "0" and r["mismatches_rtl"] in ("0", "") for r in rows)
    report.close("energy.csv: power of the reports (mW), (power + clock net) x cycles x 10 ns, and for each output (nJ)", mine,
                 theirs, limits)
    wrong, messages, values, power, printed, switched, counted, pins = [], [], 0, [], [], [], [], [0, 0]
    for s in facts["mine"]:
        folder = f"work/sim/{s.stem}"
        vectors = s.vectors(run)
        drive, read = drive_of(s, D.netlist_of(run, s.circuit.netlist, facts["library"]), vectors)
        got, model = read(drive.read(run.text(f"{folder}/out.txt"))), expected(s, vectors)
        if s.circuit.is_check:
            got = got[0][:, [0, 2, 3]]
            good = s.count <= len(got) <= s.count + 1 and np.array_equal(got, model[:len(got)])
        else:
            got = got[:len(model)]
            good = np.array_equal(got, model)
        values += got.size
        wrong += [s.stem] * (not good)
        messages += [s.stem] * bool(run.text(f"{folder}/messages.txt").strip())
        text = run.text(f"{folder}/power.txt")
        found = [int(v) for v in re.findall(r"^(?:vcd|unannotated) +(\d+)", text, re.M)]
        pins = [a + b for a, b in zip(pins, found if len(found) == 2 else [0, 1])]
        row = by.get((s.circuit.name, s.simulation, s.label), {})
        whole = C.power_of(text)[0]
        each = C.energy_of(whole, state["clock mW"][s.circuit.name], drive.window[2]) / s.count
        power.append([whole, each])
        printed.append([number(row.get(k)) for k in ("power_mW", "energy_each_nJ")])
        own, groups = json.loads(run.text(f"{folder}/switching.json")), C.power_rows(text)
        names = "Sequential", "Combinational", "Clock"
        counted.append([own[g] for g in names])
        switched.append([groups[g][1] * 1e3 for g in names])
    report.count("the outputs of my simulations are those of my model", values, len(wrong),
                 f"{len(facts['mine'])} windows of {len({s.circuit.name for s in facts['mine']})} circuits"
                 + (f"; {', '.join(wrong[:3])}" if wrong else ""))
    report.count("every pin of my power reports has its activity from the simulation, and the simulator takes every delay "
                 "without an error", sum(pins), pins[1] + len(messages), ", ".join(messages[:3]))
    exact = [k for k, s in enumerate(facts["mine"]) if s.simulation == CELL]
    # the run rounds the energy of a window to 1e-4 nJ and divides it by the number of outputs
    report.close("my power (mW) and energy of an output (nJ) with the delays of the cells against energy.csv, within 1e-4 and the "
                 "digits of the table", [power[k] for k in exact], [printed[k] for k in exact],
                 [[1e-4 * power[k][0] + 0.5e-6, 1e-4 * power[k][1] + 0.5e-4 / facts["mine"][k].count + 0.5e-5] for k in exact],
                 f"largest relative deviation {D.largest([power[k] for k in exact], [printed[k] for k in exact]):.1e}")
    # what a net does before it settles depends on the order in which the simulator takes the inputs
    loose = [k for k in range(len(power)) if k not in exact]
    report.close("the same with every gate at once, within 0.5 %", [power[k] for k in loose], [printed[k] for k in loose], 5e-3,
                 f"largest relative deviation {D.largest([power[k] for k in loose], [printed[k] for k in loose]):.1e}",
                 relative=True)
    report.close("switching power by my count of the changes of every net and the pins behind it, against my power reports "
                 "(mW)", counted, switched, 1e-3, f"largest relative deviation {D.largest(counted, switched):.1e}",
                 relative=True)
    bad, values = [], 0
    for s in facts["singles"]:
        y, x, errors = every_single(s.circuit.n, s.circuit.refs)
        drive, read = drive_of(s, D.netlist_of(run, s.circuit.netlist, facts["library"]), [y, x])
        got, _ = read(drive.read(run.text(f"work/sim/{s.stem}/out.txt")))
        want = np.column_stack([np.ones(len(errors), dtype=np.int64), errors])
        # the window of my bench ends with the begin of the last output
        values += len(got)
        good = len(errors) - 1 <= len(got) and np.array_equal(got[:, [0, 2, 3]], want[:len(got)])
        bad += [s.stem] * (not good)
    state["all values"] = not bad
    report.count("one wrong coefficient at every place with all 50 values of A: the circuits that repair one repair each, RTL "
                 "and netlists", values, len(bad), ", ".join(bad[:3]) or f"the run gives the netlists {SOME} of these cases")


# ---- F: each.csv and per_transform.csv -----------------------------------------------------

def energies(run, state):
    """The energy of an output (nJ): (points, simulation, what), with 16 points from E26.2."""
    e = {}
    for c in CIRCUITS.values():
        for s in BOTH:
            what = f"{c.kind}{c.refs or ''}"
            e[c.n, s, what] = state["energy"][c.name, s, 0]
            if c.is_check:
                e[c.n, s, what, "one"] = state["energy"][c.name, s, 1]
    for r in table(run, f"{E26_2}/energy.csv"):
        name, _, size = r["design"].partition(", ")
        if size not in ("16 points", "16 words") or name.startswith("checker"):
            continue
        if r["window"] in (CLEAN, ONCE, "0 repairs, 275 cycles"):
            e[16, r["simulation"], name] = number(r["energy_each_nJ"])
        elif r["window"] == ONE:
            e[16, r["simulation"], name, "one"] = number(r["energy_each_nJ"])
    return e


def check_ratios(report, run, state):
    report.say("F. each.csv and per_transform.csv")
    e = state["e"] = energies(run, state)
    each = {}
    for n, s, (way, kind), refs in itertools.product((*SIZES, 16), BOTH, WAYS.items(), (3, 4)):
        check, unit, buffer = e[n, s, f"{kind}{refs}"], e[n, s, "recomputation"], e[n, s, "buffer"]
        each[str(n), s, way, str(refs)] = [check, e[n, s, f"{kind}{refs}", "one"], check / n * 1000, unit, buffer,
                                           check / unit, (check + 2 * buffer) / unit]
    state["each"] = each
    compare_table(report, "each.csv: the check without an error and with one wrong coefficient, for each output, computing, "
                  "buffer, and the check without and with two buffers over computing",
                  table(run, run.path("each.csv")), ["points", "simulation", "way", "references"], each)
    digital = {r["simulation"]: number(r["energy_nJ"]) / number(r["transforms"]) for r in table(run, f"{E26_1}/energy.csv")
               if r["design"] == "ntt" and r["window"] == C.BACK_TO_BACK and r["inputs"] == C.EDGE}
    arrays = {r["case"]: number(r["energy_per_transform_nJ"]) for r in table(run, E10_1)}
    state["digital"], state["arrays"] = digital, {plan: arrays[case] for plan, case in ARRAYS.items()}
    whole = {}
    for (plan, parts), s, (way, kind), refs in itertools.product(PLANS.items(), BOTH, WAYS.items(), (3, 4)):
        checks = sum(m * e[n, s, f"{kind}{refs}"] for n, m in parts.items())
        buffers = sum(2 * m * e[n, s, "buffer"] for n, m in parts.items())
        units = sum(m * e[n, s, "recomputation"] for n, m in parts.items())
        array = state["arrays"].get(plan)
        whole[plan, s, way, str(refs)] = [sum(parts.values()), checks, buffers, units, digital[s], checks / digital[s],
                                          (checks + buffers) / digital[s], array,
                                          None if array is None else (array + checks + buffers) / digital[s]]
    state["whole"] = whole
    compare_table(report, "per_transform.csv: sub-transforms, checks, buffers, computing all of them, the digital transform, "
                  "their ratios, the arrays of E10.1", table(run, run.path("per_transform.csv")),
                  ["stages", "simulation", "way", "references"], whole, sums=(1, 2, 3))
    covered = [sum(np.log2(n) * m * n for n, m in parts.items()) == 8 * 256 and all(m * n % 256 == 0 for n, m in parts.items())
               for parts in PLANS.values()]
    report.count("the sub-transforms of every plan make up a transform of 256 points", len(PLANS), covered.count(False))


def compare_table(report, text, rows, keys, mine, sums=()):
    """A table cell by cell, each to the digits that it prints; an empty cell where I have no value."""
    found = {tuple(r[k] for k in keys): [v for k, v in r.items() if k not in keys] for r in rows}
    values, wrong = 0, [str(k) for k in set(found) ^ set(mine)] + ["rows"] * (len(rows) != len(found))
    for key in found.keys() & mine.keys():
        if len(found[key]) != len(mine[key]):
            wrong.append(f"{key}: columns")
        for k, (printed, want) in enumerate(zip(found[key], mine[key])):
            values += 1
            if want is None:
                good = printed == ""
            else:
                # the energies that I add, up to 512 of them, are rounded to 1e-5 nJ
                slack = 5e-6 * (512 if k in sums else 8) + 2e-5 * abs(want)
                good = abs(number(printed) - want) <= 0.5 * 10 ** -D.decimals(printed) + slack
            wrong += [f"{', '.join(key)}, value {k + 1}: mine {want}, run {printed}"] * (not good)
    report.count(text, values, len(wrong), "; ".join(wrong[:3]))


# ---- G: log and gates ----------------------------------------------------------------------

GATES = ["R0", "G1", "G2", "G3"]


def check_log(report, run, state):
    report.say("G. log and gates")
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
    want = [[c.name, str(2 * sum(m for _, m in sets_of(c.n)) + 2 * sum(min(m, SOME) for _, m in sets_of(c.n))), "0"]
            for c in CIRCUITS.values() if c.is_check]
    report.equal("log: the decisions of every check, no mismatch", want, [list(v) for v in decided])
    logged = {name: value == "PASS" for name, value in re.findall(r"^\[[^\]]*\] ((?:G\d|R0)\w*): (PASS|FAIL)", text, re.M)}
    gates = json.loads(run.text(run.path("config.json"))).get("gates", {})
    for short in GATES:
        full = [n for n in sorted(set(gates) | set(logged)) if re.match(rf"{short}(_|$)", n)]
        name = full[0] if len(full) == 1 else short
        report.equal(f"{name}: this check, the log and config.json", [bool(state.get(short))] * 2,
                     [logged.get(name), gates.get(name)])
    report.equal("log and config.json: these gates and no other", sorted(GATES), sorted({n.split("_")[0] for n in
                                                                                        set(gates) | set(logged)}))
    return {g: bool(state.get(g)) for g in GATES}


# ---- H: the Record (R4) --------------------------------------------------------------------

NUM = r"(\d+(?:\.\d+)?)"
ORDER = [(NONE, 3), (NONE, 4), (TRIAL, 3), (TRIAL, 4)]          # the columns of the tables of the Record


def check_record(report, run, gates, state):
    report.say("H. Record (R4)")
    record = run.text(PROTOCOL).split("## Record", 1)[-1]
    if f"`{run.name}`" not in record:
        report.count("Record: is written for this run", 1, 1)
        return
    own = re.search(r"^- \*\*R3\*\* and \*\*R4\*\* .*$", record, re.M)
    body = record if not own else record[:own.start()] + " " * len(own[0]) + record[own.end():]
    r = D.Record(report, body)
    record_run(r, run, gates, state)
    record_each(r, run, state)
    record_whole(r, run, state)
    record_circuits(r, state)
    record_conclusions(r, run, state)
    record_optional(r, state)
    plain = re.sub(r"`[^`]*`", lambda m: " " * len(m[0]), body)
    numbers_ = list(C.NUMBER.finditer(plain))
    left = [plain[max(0, m.start() - 12):m.end() + 8].replace("\n", " ") for m in numbers_
            if not any(a <= m.start() and m.end() <= b for a, b in r.taken)]
    report.count("Record: every number is checked by an item", len(numbers_), len(left), "; ".join(left[:8]))
    if own:
        says = "(`experiments/E26.6/independent/e26_6_check.py`; `independent_check.txt`): PASS on every item." in own[0]
        report.count("Record: the line on R3 and R4 says what this check finds", 1, int(not says or bool(report.failed)),
                     f"{len(report.failed)} items before this one fail")
    report.say(f"    values half-way between two roundings to the digits of the Record: {len(r.ties)}"
               + (": " + "; ".join(r.ties) if r.ties else ""))


def span(values):
    return [min(values), max(values)]


def record_run(r, run, gates, state):
    times = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d):(\d\d):\d\d JST\]", run.text(log_name(run)), re.M)
    r.numbers("the run, the first and the last line of its log", r"Run `([^`]+)` \((\d\d):(\d\d) to (\d\d):(\d\d) JST\)",
              [run.name, *map(int, times[0]), *map(int, times[-1])])
    r.numbers("the gates and the decisions",
              rf"R0 and G1 to G3 (PASS|FAIL); {D.FIGURE} decisions in the (four) simulations of the (eight) checks (without) a "
              r"mismatch",
              ["PASS" if all(gates.values()) else "FAIL", state["decisions"], "four", "eight",
               "without" if not state["mismatches"] else "with"])


def record_each(r, run, state):
    e, each = state["e"], state["each"]
    ratio = {(n, s): [each[str(n), s, way, str(refs)][5] for way, refs in ORDER] for n in (4, 8, 16) for s in BOTH}
    held = {(n, s): [each[str(n), s, way, str(refs)][6] for way, refs in ORDER] for n in (4, 8, 16) for s in BOTH}
    r.numbers("the heading on 4 points, with the delays of the cells, with every gate at once, and the same with two buffers",
              rf"At (\d) points a check costs {NUM} to {NUM} times what computing the sub-transform costs with the delays of the "
              rf"cells \({NUM} to {NUM} with every gate at once\), and with its (two) buffers {NUM} to {NUM} \({NUM} to {NUM}\)",
              [4, *span(ratio[4, CELL]), *span(ratio[4, ZERO]), "two", *span(held[4, CELL]), *span(held[4, ZERO])])
    rows = {}
    for n in (16, 8, 4):
        rows[str(n)] = [e[n, CELL, "recomputation"],
                        *((e[n, CELL, f"{WAYS[way]}{refs}"], x) for (way, refs), x in zip(ORDER, ratio[n, CELL]))]
    # the table writes `0.433 nJ, 0.26`
    r.text = re.sub(r"(\d) nJ, (0\.\d\d|1\.\d\d) \|", r"\1   , \2 |", r.text)
    r.table("one check of an output without an error, and over computing", "| points | computing, nJ | three references, no "
            "repair | four, no repair | three, repair by trial | four, repair by trial |", rows)
    r.numbers("the ratios at 4 points, with every gate at once, and with two buffers",
              rf"At 4 points the ratio is {NUM} to {NUM} \({NUM} to {NUM} with every gate at once\), and with the (two) buffers "
              rf"that hold outputs and inputs until the verdict {NUM} to {NUM} \({NUM} to {NUM}\)",
              [*span(ratio[4, CELL]), *span(ratio[4, ZERO]), "two", *span(held[4, CELL]), *span(held[4, ZERO])])
    paced = state["energy"]["recomputation, 4 points", CELL, 1]
    periods = {int(x["period_cycles"]) for x in table(run, f"{E26_2}/energy.csv") if x["design"] == "detector3, 16 points" and
               x["window"] == CLEAN}
    sixteen = periods.pop() if len(periods) == 1 else 0
    again = [e[4, CELL, f"{WAYS[way]}{refs}"] / paced for way, refs in ORDER]
    cadence = next(number(x["time_per_transform_ns"]) / int(x["runs_per_array"]) for x in table(run, E10_1)
                   if x["case"] == ARRAYS["4 x 4 x 4 x 4"])
    r.numbers("the period of the array (E10.1), and the ratio with the computing at this period",
              rf"over the period of the array, (\d+) cycles, with its idle clock, the computing back to back; with the computing at "
              rf"the same period, {NUM} nJ, the ratio is {NUM} to {NUM}\.",
              [int(np.ceil(cadence / CLOCK_NS)), paced, *span(again)])
    slower = {k: e[4, CELL, k] / e[4, ZERO, k] for k in ("recomputation", *(f"{WAYS[way]}{refs}" for way, refs in ORDER))}
    alone = slower.pop("recomputation")
    r.numbers("what the delays of the cells add at 4 points", r"add (\d+) % to that of computing at (\d) points", [100 * (alone - 1), 4])
    r.sentence("the delays of the cells nearly double the energy of every check at 4 points",
               "The delays of the cells nearly double the energy of the check", 1.75 <= min(slower.values()) <=
               max(slower.values()) < 2, f"{min(slower.values()):.2f} to {max(slower.values()):.2f} times")
    parts = {k: C.power_rows(run.text(f"{OUT}/{k}_4_points_power_0_cell_delays.txt")) for k in slower}
    before = {k: C.power_rows(run.text(f"{OUT}/{k}_4_points_power_0_zero_delay.txt")) for k in slower}
    share = [(sum(parts[k]["Combinational"][:2]) - sum(before[k]["Combinational"][:2]))
             / (sum(parts[k]["Total"][:2]) - sum(before[k]["Total"][:2])) for k in slower]
    r.sentence("what the delays add is added in the combinational cells", "by glitches in its combinational cells", min(share) > 0.95,
               f"{100 * min(share):.0f} to {100 * max(share):.0f} % of it")
    times = {x["input_delay_ns"] for x in table(run, f"{E26_1}/energy.csv") if x["design"].startswith("checker") and
             x["simulation"] == CELL}
    r.numbers("E26.1 has the check of 256 points with other times of the inputs",
              r"E26\.1 (varies) the time of the inputs for the check of (\d+) points",
              ["varies" if len(times) > 2 else "does not vary", 256])
    r.numbers("the ratios at 8 and at 16 points, and the period of 8 points",
              rf"At (8) points, where the period of (\d+) cycles is that of (\d+) points and not one of an array, it is {NUM} to "
              rf"{NUM} and {NUM} to {NUM}, at (16) {NUM} to {NUM} and {NUM} to {NUM}\.",
              [8, PERIOD[8], 16 if PERIOD[8] == sixteen else -1, *span(ratio[8, CELL]), *span(held[8, CELL]), 16,
               *span(ratio[16, CELL]), *span(held[16, CELL])])
    line = {n: e[n, CELL, "detector3"] for n in (4, 8, 16)}
    slope = (line[16] - line[8]) / 8
    base = line[8] - 8 * slope
    r.numbers("a check with three references for each output", r"One check with three references takes (\d+), (\d+) and (\d+) pJ "
              r"for each output with 16, 8 and 4 points", [line[n] / n * 1000 for n in (16, 8, 4)])
    r.numbers("the straight line through 8 and 16 points, and 4 points against it",
              rf"about (\d+) pJ grow with every output, and {NUM} nJ, the start values of the syndromes among them, are there at "
              rf"any size \({NUM} nJ for 4 points by this line, {NUM} simulated\)",
              [slope * 1000, base, base + 4 * slope, line[4]])
    r.taken += [m.span() for m in re.finditer(r"for each output with 16, 8 and 4 points|At 4 points the ratio|; 16 points "
                                                 r"from E26\.2|nJ for 4 points by this line", r.text)]


def record_whole(r, run, state):
    whole, digital = state["whole"], state["digital"]
    r.numbers("the transform and the digital transform", rf"For a transform of (\d+) points the checks add up\*\*.*?over the "
              rf"digital transform of E26\.1, {NUM} nJ", [256, digital[CELL]])
    rows = {}
    for plan in PLANS:
        entry = [whole[plan, CELL, way, str(refs)] for way, refs in ORDER]
        rows[plan] = [entry[0][0], *((v[5], v[6]) for v in entry),
                      tuple(span([v[8] for v in entry])) if entry[0][8] else "–"]
    r.table("checks alone and with their buffers over the digital transform; with the arrays",
            "| stages | checks | three references, no repair | four, no repair | three, repair by trial | four, repair by trial | "
            "arrays, checks and buffers |", rows)
    four = [whole["4 x 4 x 4 x 4", CELL, way, str(refs)] for way, refs in ORDER]
    r.numbers("four stages of 4 points", rf"In (four) stages of (4) points the (\d+) checks take {NUM} to {NUM} of the digital "
              rf"transform, with their buffers {NUM} to {NUM}, before any array is read; the arrays of these stages take {NUM} "
              rf"nJ, {NUM} times the digital transform",
              ["four", 4, four[0][0], *span([v[5] for v in four]), *span([v[6] for v in four]), four[0][7],
               four[0][7] / digital[CELL]])
    # E29 counts the products between the stages, E5.1 has the energy of one
    products = {x["radix"]: int(x["twiddle_products"]) for x in table(run, f"{E29}/system.csv")}
    one = next(number(x["energy_pJ"]) for x in table(run, f"{E5_1}/units.csv")
               if x["unit"] == "modmul_barrett" and x["q"] == str(Q)) / 1000
    cost = [products[k] for k in ("16", "4")]
    r.sentence("the digital transform of E26.1 holds the products of its own stages: those between the arrays come on one side",
               "What has to be added on both sides, the products between the stages, is left out", False,
               f"{cost[0]} products, {cost[0] * one:.2f} nJ, with two stages of 16 and {cost[1]}, {cost[1] * one:.2f} nJ, with "
               f"four of 4: {cost[0] * one / digital[CELL]:.3f} and {cost[1] * one / digital[CELL]:.3f} of the digital transform, "
               "on the side of the arrays only") if "on both sides, the products" in r.text else r.numbers(
        "the products between the stages (E29), at the energy of a multiplier in E5.1",
        rf"(\d+) with two stages of (16) points and (\d+) with four of (4) \(E29\), {NUM} and {NUM} nJ at the energy of a multiplier "
        rf"in E5\.1, {NUM} and {NUM} of the digital transform",
        [cost[0], "16", cost[1], "4", *(v * one for v in cost), *(v * one / digital[CELL] for v in cost)])


def record_circuits(r, state):
    built = state["built"]
    value = lambda name, k: number(built[name][k])
    r.numbers("the clock of the table", r"at (\d+) ns, typical corner; the clock that the slow corner needs", [CLOCK_NS])
    r.table("areas, slacks and the clock of the slow corner",
            "| circuit | cells, um2 | setup slack, ns | hold slack, ns | slow corner, ns |",
            {c: [value(c, k) for k in ("cell_area_um2", "setup_slack_ns", "hold_slack_ns", "clock_needed_slow_corner_ns")]
             for c in CIRCUITS})


def record_optional(r, state):
    """Sentences that the Record may hold."""
    above = [v for v in state["slow pins"].values() if any(v)]
    words = "no one two three four five six seven eight nine ten eleven twelve".split()
    for what, pattern, mine in (
            ("the pins above the limits at the slow corner",
             r"At the slow corner (\d+) pins of (\w+) of these circuits are above the limit of transition and (\d+) above that of "
             r"capacitance", [sum(v[0] for v in above), words[len(above)], sum(v[1] for v in above)]),
            ("one wrong coefficient repaired by trial at 4 points",
             rf"with one wrong coefficient the repair by trial takes {NUM} and {NUM} nJ at (4) points",
             [*(state["e"][4, CELL, f"trial{k}", "one"] for k in (3, 4)), "4"])):
        if re.search(pattern, r.text):
            r.numbers(what, pattern, mine)


def record_conclusions(r, run, state):
    each, whole = state["each"], state["whole"]
    ratio = {n: [each[str(n), CELL, way, str(refs)][5] for way, refs in ORDER] for n in (4, 8, 16)}
    with_arrays = {plan: [whole[plan, CELL, way, str(refs)][8] for way, refs in ORDER] for plan in ARRAYS}
    kept = collections.defaultdict(list)
    for x in table(run, f"{E31_2}/fits.csv"):
        if x["fit"] == "no fit" and x["read"] == "1 year":
            kept[x["rows"]].append(number(x["rule_7_delivered_right"]))
    r.sentence("E31.2: without a calibration of the lines only 4 rows deliver on every device after a year",
               "of the sizes tried in E31.2 the only ones that keep delivering without a calibration of their lines, with reference cells "
               "read beside them", len(kept) == 3 and all((min(v) > 0.9) == (k == "4") for k, v in kept.items()),
               "; ".join(f"{k} rows {min(v):.3f} to {max(v):.3f}" for k, v in sorted(kept.items(), key=lambda i: int(i[0]))))
    r.sentence("4 rows are no cheaper way: every four stages of 4 points take more than every two of 16",
               "are no cheaper way to a checked transform", min(with_arrays["4 x 4 x 4 x 4"]) > max(with_arrays["16 x 16"]),
               f"{min(with_arrays['4 x 4 x 4 x 4']):.1f} against {max(with_arrays['16 x 16']):.1f} times the digital transform")
    r.numbers("the arrays of 4 rows alone, and the size of the sub-transform",
              rf"the arrays of (\d) rows, .*?as modelled in E10\.1 they alone take {NUM} times the energy of the digital transform",
              [4, state["arrays"]["4 x 4 x 4 x 4"] / state["digital"][CELL]])
    held = [each["4", CELL, way, str(refs)][6] for way, refs in ORDER]
    r.numbers("checking 4 points costs about what computing costs, more with the buffers",
              r"checking a sub-transform of (\d) points costs (about) what computing it costs, (more) with its buffers",
              [4, "about" if 2 / 3 < min(ratio[4]) and max(ratio[4]) < 1.5 else "not", "more" if min(held) > 1 else "less"])
    g = np.array([[pow(D.root(4), -a * b % 4, Q) for b in range(4)] for a in range(4)], dtype=np.int64)
    inverse = np.array([[pow(D.root(4), a * b % 4, Q) for b in range(4)] for a in range(4)], dtype=np.int64)
    r.sentence("four references on 4 points are the whole transform of the errors: it can be inverted",
               "With four references the syndromes there are the whole transform of the errors",
               np.array_equal(g @ inverse % Q, 4 * np.eye(4, dtype=np.int64)))
    old = {(x["design"], x["window"]): number(x["energy_per_transform_nJ"]) for x in table(run, f"{E26_1}/energy.csv")
           if x["simulation"] == CELL and x["input_delay_ns"] == "0.35"}
    seven = next(number(x["energy_each_nJ"]) for x in table(run, f"{E27_2}/energy.csv") if x["simulation"] == CELL and
                 x["design"].startswith("checker4 without") and "256" in x["design"] and x["window"] == "no error, slow")
    r.numbers("the ratios at 16 points and for one array of 256 rows",
              rf"comes with the size of the sub-transform, {NUM} to {NUM} at (\d+) points and {NUM} and {NUM} for one array of "
              r"(\d+) rows \(E26\.1, E27\.2\)",
              [*span(ratio[16]), 16, old["checker3", "no error, slow"] / state["digital"][CELL], seven / state["digital"][CELL],
               256])
    r.sentence("the ratio falls with the size for every check", "The advantage of a check over computing twice comes with the "
               "size of the sub-transform", all(a > b > c for a, b, c in zip(ratio[4], ratio[8], ratio[16])))
    laid = collections.defaultdict(list)
    first = {}
    for x in table(run, f"{E26_3}/energy.csv"):
        name, _, size = x["name"].partition(", ")
        if size in ("16 points", "16 words"):
            kind = "check" if name.startswith(("detector", "trial", "checker")) else name
            laid[kind].append(number(x["over_before"]))
            first.setdefault(name, number(x["energy_each_nJ"]))
    r.numbers("what the layout adds at 16 points (E26.3)", rf"where E26\.3 finds for (\d+) points {NUM} to {NUM} times the energy "
              rf"for the checks, {NUM} times for the recomputation and {NUM} times for the buffer",
              [16, *span(laid["check"]), max(laid["recomputation"]), max(laid["buffer"])])
    grown = [first[f"{WAYS[way]}{refs}"] / first["recomputation"] / x for (way, refs), x in zip(ORDER, ratio[16])]
    clean = [number(x["over_before"]) for x in table(run, f"{E26_3}/energy.csv") if x["window"] == CLEAN and
             x["name"] in [f"{WAYS[way]}{refs}, 16 points" for way, refs in ORDER]]
    r.numbers("the factors of the checks without an error", rf"if the factors held at (\d) points, {NUM} to {NUM} for the checks "
              r"without an error", [4, *span(clean)])
    r.sentence("with these factors the ratios rise by about a fifth", "the ratios would rise by about a fifth",
               len(clean) == 4 and 1.15 <= min(grown) <= max(grown) <= 1.25,
               f"{100 * min(grown) - 100:.0f} to {100 * max(grown) - 100:.0f} %")
    r.numbers("no layout of 4 or 8 points in E26.3", r"No circuit of (4) or (8) points is laid out",
              ["4", "8"] if not any(re.search(r"\b[48] (?:points|words)", x["name"]) for x in
                                    table(run, f"{E26_3}/energy.csv")) else ["-", "-"])
    r.numbers("the supplies of the arrays (E10.1) and of the circuits (the corner of the library)",
              rf"arrays are at {NUM} V and those of the circuits at {NUM} V", [D.ARRAY_VDD, 1.8])
    ports = set()
    for c in CIRCUITS.values():
        if c.is_check:
            ports |= set(re.findall(r"^ +input (?:\[[\d:]+\] )?(\w+);", run.text(c.netlist), re.M))
    r.sentence("the only data that a check takes are inputs x and outputs y", "its references are the inputs",
               {re.sub(r"\d+$", "", p) for p in ports} == {"clk", "rst_n", "begin_t", "x", "y", "y_valid"},
               ", ".join(sorted({re.sub(r"\d+$", "", p) for p in ports})))
    r.numbers("a circuit for 4 points", r"a circuit made for (\d) points, where the factors are (1), (-1) and the fourth roots of "
              r"unity", [D.POINTS // 4, "1", "-1"])
    r.numbers("the array of 8 rows is in no table of E10.1", r"The array of (\d) rows is not costed in E10\.1",
              [8 if not any("8 points" in x["case"] or "8 rows" in x["case"] for x in table(run, E10_1)) else -1])


# ---- the check, planted errors -------------------------------------------------------------

def check(run, facts, quiet=False):
    report = C.Report(quiet)
    report.say(f"E26.6 independent check of {run.name}")
    files = expected_files(run, facts)
    missing = [p for p in files if not run.where(p).is_file()]
    report.count("files of the run, its circuits, scripts, netlists and reports, and the tables it reads", len(files),
                 len(missing), ", ".join(missing[:3]))
    if missing:
        return report
    state = {}
    check_plan(report, run, facts, state)
    check_vectors(report, run, facts, state)
    check_lines(report, run, facts, state)
    check_circuits(report, run, facts, state)
    check_energy(report, run, facts, state)
    check_ratios(report, run, state)
    gates = check_log(report, run, state)
    check_record(report, run, gates, state)
    return report


def plant_word(line, digits=4):
    """One residue of a file of hex words, one more."""
    def plant(text):
        lines = text.split("\n")
        old = int(lines[line], 16)
        lines[line] = f"{(old + 1) % Q:0{digits}x}"
        return "\n".join(lines), f"line {line + 1}: {old} made {(old + 1) % Q}"
    return plant


def plants(run):
    cell, more, text = D.plant_cell, D.more, D.plant_text
    trial, small = CIRCUITS["trial4, 4 points"], CIRCUITS["detector3, 4 points"]
    rtl = run.path("rtl")
    return [("an energy of energy.csv", run.path("energy.csv"), cell("energy_each_nJ", more(1e-3, 5), design=trial.name)),
            ("a slack of implementation.csv", run.path("implementation.csv"),
             cell("hold_slack_ns", more(1e-3, 4), design="buffer, 8 words")),
            ("a longest verdict of decisions.csv", run.path("decisions.csv"),
             cell("cycles_to_verdict_max", more(1, 0), design=trial.name, errors=NO_PLACE)),
            ("a ratio of each.csv", run.path("each.csv"),
             cell("check_over_computing", more(3e-4, 4), points="4", simulation=CELL, references="4")),
            ("a ratio of per_transform.csv", run.path("per_transform.csv"),
             cell("arrays_checks_and_buffers_over_digital_transform", more(2e-3, 3), stages="16 x 16", simulation=CELL)),
            ("a place that a check printed", f"{rtl}/4_points/trial4_4_points_decisions_cell_delays.txt",
             text(r"^(C \d+ 1) (\d) ", lambda m: f"{m[1]} {(int(m[2]) + 1) % 4} ")),
            ("a word read from a buffer", f"{rtl}/8_points/buffer_8_words_2_cell_delays.txt",
             text(r"^(B 3) (\d+) ", lambda m: f"{m[1]} {(int(m[2]) + 1) % Q} ")),
            ("a coefficient of the decisions", f"{rtl}/8_points/decisions_3_all_y.hex", plant_word(1700)),
            ("a constant of the start values", "rtl/E26.6/tab_inv8.hex", plant_word(5)),
            ("a gate of a netlist", small.netlist,
             text(r"sky130_fd_sc_hd__xor2_1 ", lambda m: "sky130_fd_sc_hd__or2_1 ")),
            ("a power report", f"{OUT}/recomputation_4_points_power_0_cell_delays.txt",
             text(r"^(Total +\S+ +\S+ +\S+ +)(\S+)", lambda m: f"{m[1]}{float(m[2]) * 1.0005:.6e}")),
            ("an energy of E26.2", f"{E26_2}/energy.csv",
             cell("energy_each_nJ", more(1e-3, 5), design="detector3, 16 points", simulation=CELL, window=CLEAN)),
            ("a number of the Record", PROTOCOL, text(r"8\.5 times the digital transform", lambda m: "8.6 times the digital transform")),
            ("a ratio in a sentence of the Record", PROTOCOL, text(r"the ratio is 0\.67 to 1\.07", lambda m: m[0][:-1] + "8")),
            ("a cell of a table of the Record", PROTOCOL, text(r"\| 0\.60, 0\.94 \|", lambda m: "| 0.60, 0.95 |"))]


def selftest(report, run, facts, before):
    report.say("P. planted errors, one at a time, in copies in the work folder")
    for k, (what, path, change) in enumerate(plants(run)):
        copy, note = run.planted(path, change, k)
        # the hashes find a change of these files by themselves: they do not count here
        failed = [t for t in check(copy, facts, quiet=True).failed if t not in before and t != HASHES]
        report.count(f"planted {what} ({note}): caught", 1, int(not failed),
                     f"by {len(failed)} items: " + "; ".join(t[:60] for t in failed[:3]))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="results/E26.6/<run>")
    parser.add_argument("--work", required=True, help="folder for netlists, delays and activity")
    parser.add_argument("--reuse", action="store_true",
                        help="take what is in the work folder where its inputs are the same")
    parser.add_argument("--selftest", action="store_true", help="plant one error at a time in copies; each must be caught")
    arguments = parser.parse_args()
    folder, work = Path(arguments.run).resolve(), Path(arguments.work).resolve()
    os.chdir(ROOT)
    folder = Path(os.path.relpath(folder))
    run = C.Run(folder, work)
    facts = prepare(run, work, arguments.reuse)
    report = check(run, facts)
    if arguments.selftest:
        selftest(report, run, facts, set(report.failed))
    report.total()
    (folder / "independent_check.txt").write_text("\n".join(report.lines) + "\n")
    sys.exit(0 if report.passed else 1)


if __name__ == "__main__":
    main()
