"""Independent check of E26.2, from its protocol, its circuits and the outputs of a run.

I decide every vector of the run again with my own decoder, a search over all corrections that a
rule allows: one wrong coefficient of any value, and in checker4 also two whose values lie in A. I
form the transforms, the reductions, the difference of the two passes and the words read
from the buffers from the input files in rtl/ of the run, and compare all of them with every line
that its testbenches printed. I map the ten new circuits again and compare the netlists line for
line, take their timing and their delays with OpenSTA, and simulate the decision streams and the
windows again from the netlists, in both simulations: my lines must be the run's, my power its
energy.csv. Every table is then formed again from the reports in synth/E26.2/out/ and the tables of
E29, E10.1, E5.1, E26 and E26.1, the gates are taken again, and every number of the Record is
traced. No code and no parameter file of the experiment is imported; how reports are read and tables
compared comes from the independent check of E26.1, the errors of the devices of E29 from its
independent check. With --selftest I plant one error at a time in copies (in the work folder) and
each must be caught.

    python3 -B experiments/E26.2/independent/e26_2_check.py --run results/E26.2/<run> \\
        --work <folder for builds and activity files> [--all] [--reuse] [--selftest]
"""
import argparse
import ast
import importlib.util
import itertools
import json
import math
import os
import re
import shutil
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# how a report is read, a table compared and a number of a Record traced
C = load_module("experiments/E26.1/independent/e26_1_check.py", "e26_1_check")
number, table = C.number, C.table

PROTOCOL = "experiments/E26.2/E26_2_protocol.md"
OUT, SCRIPTS = "synth/E26.2/out", "synth/E26.2"
E5_1 = "results/E5.1/20261224_2157/units.csv"
E10_1 = "results/E10.1/20261226_0226/per_transform.csv"
E10_1_ARRAYS = "results/E10.1/20261226_0226/array.csv"
DEVICES = "src/pcm_ntt/devices.py"
E26_RTL = "results/E26/20261225_1425/rtl.csv"
E26_1_ENERGY = "results/E26.1/20261226_1439/energy.csv"
E26_1_BUILT = "results/E26.1/20261226_1439/implementation.csv"
E29 = "results/E29/20261225_2249/system.csv"
E29_CHECK = "experiments/E29/independent/e29_check.py"

N, POINTS, Q, OMEGA = 256, 16, 7681, 5685
OMEGA16 = pow(OMEGA, N // POINTS, Q)
CLOCK_NS, VDD = 10, 1.8
STAGE, LONG, ALONE = 275, 300, 600            # cycles between two sub-transforms; idle cycles
VERDICT = 789                                 # first write of a transform to its repairs
SPLIT = 720                                   # both passes of a sign split
FETCH, AGAIN = 8, 69                          # from a rejection to a recomputation; its cycles
KMAX = 24
RTL, ZERO, CELL = "rtl", "zero delay", "cell delays"
DELAY = {RTL: 1.0, ZERO: 1.0, CELL: 0.35}
BOTH = (ZERO, CELL)

SMALL, THREE = "rtl/E26.2/points16.v", "rtl/E26.2/three_references.v"
GATE_V, HORNER, BARRETT = ("rtl/E26/clock_gate.v", "rtl/E26/horner_step.v",
                           "rtl/E5.1/modmul_barrett.v")
STREAMS = ["rtl/E26/checker_stream.v", "rtl/E26/checker_stream4.v"]
KINDS = ["no error", "one wrong coefficient", "a pair that cancels in s0",
         "two wrong coefficients, values in A", "three wrong coefficients, values in A",
         "eight wrong coefficients, values in A"]
SETS = [("no error", 16), ("one wrong coefficient, every coordinate and value of A", 800),
        ("a pair that cancels in s0", 512), ("two wrong coefficients, values in A", 512),
        ("three wrong coefficients, values in A", 512),
        ("eight wrong coefficients, values in A", 512),
        ("two wrong coefficients of any value", 512),
        ("wrong in every coefficient, any value", 512),
        ("syndromes of one error at no place", 512),
        ("wrong outputs of the devices of E29", 512)]
SOME = 24                                     # vectors of a set that the netlists take
TIMES = {"0": "first read", "1 h": "1 h", "1 day": "1 day", "30 days": "30 days",
         "1 year": "1 year"}


class Design:
    def __init__(self, top, netlist, bench, sources=(), points=N, refs=0):
        self.top, self.netlist, self.bench = top, netlist, bench
        self.sources, self.points, self.refs = list(sources), points, refs

    @property
    def new(self):
        return self.netlist.startswith(OUT)


def new(name, top, bench, sources, points=N, refs=0):
    return Design(top, f"{OUT}/{slug(name)}.v", bench, sources, points, refs)


def slug(name):
    return name.replace(", ", "_").replace(" ", "_")


CHECKER3, CHECKER4 = "checker3, 16 points", "checker4, 16 points"
TRIAL3, TRIAL4 = "trial3, 16 points", "trial4, 16 points"
DETECTOR3, DETECTOR4 = "detector3, 16 points", "detector4, 16 points"
RECOMPUTE, BUFFER = "recomputation, 16 points", "buffer, 16 words"
PAIR, SUBTRACT = "two buffers", "subtraction of two passes"
STAGE_R, PASSES_R = "reduction of a stage output", "reduction of two passes"
DIGITAL = "digital transform"
DESIGNS = {
    CHECKER3: new(CHECKER3, "checker_top", "tb/E26.1/tb_stream_edge.v",
                  [SMALL, GATE_V, HORNER, STREAMS[0], BARRETT], POINTS, 3),
    CHECKER4: new(CHECKER4, "checker4_top", "tb/E26.1/tb_stream4_edge.v",
                  [SMALL, GATE_V, HORNER, STREAMS[1], BARRETT], POINTS, 4),
    DETECTOR3: new(DETECTOR3, "detector_top", "tb/E26.2/tb_detect.v",
                   [SMALL, THREE, GATE_V, HORNER, *STREAMS, "rtl/E26.2/detector_stream.v",
                    BARRETT], POINTS, 3),
    DETECTOR4: new(DETECTOR4, "detector_top", "tb/E26.2/tb_detect.v",
                   [SMALL, GATE_V, HORNER, *STREAMS, "rtl/E26.2/detector_stream.v", BARRETT],
                   POINTS, 4),
    TRIAL3: new(TRIAL3, "trial_top", "tb/E26.2/tb_trial.v",
                [SMALL, THREE, GATE_V, HORNER, *STREAMS, "rtl/E26.2/trial_stream.v", BARRETT],
                POINTS, 3),
    TRIAL4: new(TRIAL4, "trial_top", "tb/E26.2/tb_trial.v",
                [SMALL, GATE_V, HORNER, *STREAMS, "rtl/E26.2/trial_stream.v", BARRETT], POINTS,
                4),
    RECOMPUTE: new(RECOMPUTE, "ntt_small", "tb/E26.2/tb_small.v",
                   [SMALL, GATE_V, "rtl/E26/modsub.v", "rtl/E5.1/modadd.v", BARRETT,
                    "rtl/E26.2/ntt_small.v"], POINTS),
    BUFFER: new(BUFFER, "output_buffer", "tb/E26.1/tb_buffer.v",
                [SMALL, GATE_V, "rtl/E26.1/output_buffer.v"], POINTS),
    PAIR: new(PAIR, "output_buffer_pair", "tb/E26.2/tb_pair.v",
              [GATE_V, "rtl/E26.1/output_buffer.v", "rtl/E26.2/output_buffer_pair.v"]),
    SUBTRACT: new(SUBTRACT, "split_subtract", "tb/E26.2/tb_split.v",
                  [GATE_V, "rtl/E26.2/split_subtract.v"]),
    STAGE_R: Design("reduce_fold", "synth/E26.1/out/reduce.v", "tb/E26.1/tb_reduce.v",
                    points=POINTS),
    PASSES_R: Design("reduce_fold", "synth/E26.1/out/reduce.v", "tb/E26.1/tb_reduce.v"),
    DIGITAL: Design("ntt_top", "synth/E26/out/ntt_gated.v", "tb/E26.1/tb_ntt_edge.v"),
}
CHECKS = [CHECKER3, CHECKER4, DETECTOR3, DETECTOR4, TRIAL3, TRIAL4]
DETECTORS = (DETECTOR3, DETECTOR4)
NEW = [d for d in DESIGNS if DESIGNS[d].new]
ONCE, SPACED = "one after the other", f"one every {STAGE} cycles"
SPLIT_LABEL = "both passes, CBD(2)"
LAWS = ["CBD(2)", "CBD(3)"]
# by default I simulate every window again but five of the six of the two buffers with their 518
# clock gates (each takes many minutes) and the digital transform with CBD(3) inputs
DEFAULT_LEFT_OUT = [(PAIR, 0, CELL), (PAIR, 1, ZERO), (PAIR, 1, CELL), (PAIR, 2, ZERO),
                    (PAIR, 2, CELL), (DIGITAL, 1, ZERO), (DIGITAL, 1, CELL)]


# ---- arithmetic modulo q -------------------------------------------------------------------

def powers(root, n, inverse=False):
    g = pow(root, Q - 2, Q) if inverse else root
    m = np.array([[pow(g, j * k % n, Q) for k in range(n)] for j in range(n)], dtype=np.int64)
    return m * pow(n, Q - 2, Q) % Q if inverse else m


W, W_INVERSE = powers(OMEGA, N), powers(OMEGA, N, True)
F, F_INVERSE = powers(OMEGA16, POINTS), powers(OMEGA16, POINTS, True)
Z = np.array([pow(OMEGA16, (-k) % POINTS, Q) for k in range(POINTS)], dtype=np.int64)
VANDERMONDE = np.array([[pow(int(z), r, Q) for z in Z] for r in range(4)], dtype=np.int64)
ALPHABET = np.array(sorted({s * pow(2, k, Q) % Q for k in range(KMAX + 1) for s in (1, -1)}))
IN_A = np.zeros(Q, dtype=bool)
IN_A[ALPHABET] = True


def inverse_mod(matrix):
    """Inverse of a small matrix mod q by elimination."""
    n = len(matrix)
    m = np.concatenate([np.array(matrix, dtype=np.int64) % Q, np.eye(n, dtype=np.int64)], axis=1)
    for c in range(n):
        p = c + int(np.flatnonzero(m[c:, c])[0])
        m[[c, p]] = m[[p, c]]
        m[c] = m[c] * pow(int(m[c, c]), Q - 2, Q) % Q
        for r in range(n):
            if r != c:
                m[r] = (m[r] - m[r, c] * m[c]) % Q
    return m[:, n:]


def syndromes(y, x, refs):
    """s_r = sum_k w^(-r k) y_k - 16 x_r: zero for y = F x, linear in the error of y."""
    return (y @ VANDERMONDE[:refs].T - POINTS * x[:, :refs]) % Q


_PLACES = {}


def places(m, refs):
    """Every set of m coordinates, with the matrix that takes the first m syndromes to the values
    of an error there, and the one that takes these values to the other syndromes."""
    if (m, refs) not in _PLACES:
        sets = list(itertools.combinations(range(POINTS), m))
        solve = np.array([inverse_mod(VANDERMONDE[:m, list(c)]) for c in sets])
        rest = np.array([VANDERMONDE[m:refs, list(c)] for c in sets])
        _PLACES[m, refs] = np.array(sets), solve, rest
    return _PLACES[m, refs]


def errors_of_weight(s, m):
    """For each vector of syndromes the sets of m coordinates and nonzero values that give it:
    (vector, coordinates, values), one row each."""
    refs = s.shape[1]
    sets, solve, rest = places(m, refs)
    values = np.einsum("cij,vj->vci", solve, s[:, :m]) % Q
    good = (values != 0).all(axis=2)
    if refs > m:
        others = np.einsum("cij,vcj->vci", rest, values) % Q
        good &= (others == s[:, None, m:]).all(axis=2)
    v, c = np.nonzero(good)
    return v, sets[c], values[v, c]


def decide(s, pairs):
    """The decision of a rule on each vector of syndromes: verdict (0 clean, 1 corrected, 2
    rejected), number of corrections, coordinate and value of each. One wrong coefficient of any
    value is repaired (rule `all`, and both checks that try the places); with pairs, as in rule 5,
    also two whose values both lie in A."""
    out = np.zeros((len(s), 6), dtype=np.int64)
    out[:, 0] = 2
    out[(s == 0).all(axis=1)] = 0
    v, at, value = errors_of_weight(s, 1)
    if len(set(v.tolist())) != len(v):
        raise AssertionError("two single errors with the same syndromes")
    out[v, 0], out[v, 1], out[v, 2], out[v, 3] = 1, 1, at[:, 0], value[:, 0]
    if pairs:
        v, at, value = errors_of_weight(s, 2)
        keep = IN_A[value].all(axis=1) & (out[v, 0] == 2)
        v, at, value = v[keep], at[keep], value[keep]
        if len(set(v.tolist())) != len(v):
            raise AssertionError("two pairs with the same four syndromes")
        out[v] = np.stack([np.ones_like(v), np.full_like(v, 2), at[:, 0], value[:, 0], at[:, 1],
                           value[:, 1]], axis=1)
    return out


def buffer_model(y, repairs, points):
    """Each word read as written, less the repair of its coordinate; repairs are words of a valid
    bit, 8 bits of coordinate and 13 of value, two for a transform."""
    y = y.reshape(-1, points).copy()
    for c, pair in enumerate(repairs.reshape(-1, 2).tolist()):
        named = set()
        for entry in pair:
            i, v = (entry >> 13 & 255) % points, entry & 8191
            if entry >> 23 & 1 and i not in named:       # named twice, the first repair applies
                y[c, i] = (y[c, i] - v) % Q
                named.add(i)
    return y


# ---- windows, decision streams and their simulations ---------------------------------------

class Sim:
    """One simulation: the design, its window (k and its name in energy.csv) or its stream of
    decisions ('decisions', 'alone'), the kind of simulation, what its testbench reads."""

    def __init__(self, design, k, simulation, args, cases, label=None, period=None, count=0,
                 defines=()):
        self.design, self.k, self.simulation, self.args = design, k, simulation, list(args)
        self.cases, self.label, self.period, self.count = cases, label, period, count
        self.defines = list(defines)

    @property
    def d(self):
        return DESIGNS[self.design]

    @property
    def name(self):
        return f"{slug(self.design)}_{self.k}_{self.simulation.replace(' ', '_')}"

    @property
    def report(self):
        return f"{OUT}/{slug(self.design)}_power_{self.k}_{self.simulation.replace(' ', '_')}.txt"

    @property
    def script(self):
        return (f"{SCRIPTS}/power_{slug(self.design)}_{self.k}_"
                f"{self.simulation.replace(' ', '_')}.tcl")

    @property
    def bench(self):
        return Path(self.d.bench).stem

    @property
    def power(self):
        return isinstance(self.k, int) and self.simulation != RTL


def plural(n):
    return f"{n} repair{'' if n == 1 else 's'}"


def all_simulations(rtl):
    """The windows of the protocol in the order of energy.csv, and the streams of decisions."""
    windows, streams = [], []

    def window(design, k, label, args, cases, count, period, defines, with_rtl=False):
        for simulation in ((RTL,) if with_rtl else ()) + BOTH:
            windows.append(Sim(design, k, simulation, [f"+{a}={rtl}/{f}" for a, f in args],
                               cases, label, period, count, defines))
    for design in CHECKS:
        refs = DESIGNS[design].refs
        for name, part, gap in (("decisions", "all", 0), ("alone", "all", ALONE)):
            streams.append(Sim(design, name, RTL, [f"+Y={rtl}/decisions_{refs}_{part}_y.hex",
                                                   f"+X={rtl}/decisions_{refs}_{part}_x.hex",
                                                   "+P=1", f"+GAP={gap}"],
                               sum(n for _, n in SETS)))
        for simulation in BOTH:
            streams.append(Sim(design, "decisions", simulation,
                               [f"+Y={rtl}/decisions_{refs}_some_y.hex",
                                f"+X={rtl}/decisions_{refs}_some_x.hex", "+P=1", "+GAP=0"],
                               sum(min(n, SOME) for _, n in SETS)))
        for k, kind in enumerate(KINDS):
            # two errors to repair under four references take longer than 275 cycles
            period = LONG if design == CHECKER4 and k in (2, 3) else STAGE
            for simulation in BOTH:
                windows.append(Sim(design, k, simulation,
                                   [f"+Y={rtl}/window_{refs}_{k}_y.hex",
                                    f"+X={rtl}/window_{refs}_{k}_x.hex", "+P=1",
                                    f"+GAP={period - 1 - POINTS}", "+WINDOW"],
                                   10, kind, period, 8))
    for k, (label, period) in enumerate(((ONCE, 0), (SPACED, STAGE))):
        window(RECOMPUTE, k, label, [("X", f"recompute_{period}_x.hex")], 16, 16, period,
               [f"PERIOD={period}"], True)
    for k in range(3):
        window(BUFFER, k, f"{plural(k)}, {STAGE} cycles",
               [("Y", f"buffer_16_{k}_y.hex"), ("F", f"buffer_16_{k}_f.hex")], 8, 8, STAGE,
               [f"PERIOD={STAGE}"], True)
    for k, (repairs, period) in enumerate(((0, 672), (2, 672), (0, 720))):
        window(PAIR, k, f"{plural(repairs)}, {period} cycles",
               [("Y", f"buffer_256_{repairs}_y.hex"), ("F", f"buffer_256_{repairs}_f.hex")], 4, 4,
               period, [f"PERIOD={period}", f"VERDICT={VERDICT}"], True)
    window(SUBTRACT, 0, SPLIT_LABEL, [("P", "split_p.hex"), ("M", "split_m.hex")], 8, 8, SPLIT,
           [f"PERIOD={SPLIT}"], True)
    window(STAGE_R, 0, "outputs of a stage", [("S", "stage_s.hex")], 64 * POINTS, 64, STAGE,
           [f"PERIOD={STAGE}"])
    window(PASSES_R, 0, SPLIT_LABEL, [("S", "split_s.hex")], 16 * N, 8, SPLIT,
           [f"PERIOD={SPLIT // 2}"])
    for k, law in enumerate(LAWS):
        window(DIGITAL, k, f"transforms back to back, {law} residues", [("X", f"ntt_{k}_x.hex")],
               4, 4, "", [])
    return windows, streams


# ---- my mapping, timing and simulations ----------------------------------------------------

def yosys_script(design, stat, netlist):
    d = DESIGNS[design]
    size = " ".join(C.SIZE)
    return [f"read_liberty -lib {C.TYPICAL}",
            f"read_verilog -sv {size} -DGATE_CELL {' '.join(d.sources)}",
            f"hierarchy -check -top {d.top}", f"synth -top {d.top} -flatten",
            f"dfflibmap -liberty {C.MAPPING}",
            f"abc -D {CLOCK_NS * 1000} -constr {C.CONSTRAINTS} -liberty {C.MAPPING}", "clean",
            f"tee -o {stat} stat -liberty {C.TYPICAL}", f"write_verilog -noattr {netlist}"]


def fresh(folder, files, extra=""):
    """Whether what I made in a folder still has the same inputs; if not, it is made again."""
    hashes = {}
    for p in files:                   # by name: the same vectors in another run are the same inputs
        name = re.sub(r"^results/E26\.2/[^/]+/", "run/", str(p).replace(ROOT.as_posix() + "/", ""))
        hashes[name] = C.sha256_of(Path(p))
    hashes["how"] = extra
    done = folder / "done.json"
    if done.is_file() and json.loads(done.read_text()) == hashes:
        return True, done, hashes
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    return False, done, hashes


def my_mapping(design, work, reuse):
    """The netlist of a new circuit, mapped again from its sources."""
    folder = work / "map" / slug(design)
    script = yosys_script(design, folder / "stat.txt", folder / "netlist.v")
    if not reuse and folder.exists():
        shutil.rmtree(folder)
    same, done, hashes = fresh(folder, [ROOT / s for s in DESIGNS[design].sources]
                               + [ROOT / C.TYPICAL, ROOT / C.MAPPING, ROOT / C.CONSTRAINTS],
                               "\n".join(script).replace(str(work), "work"))
    if same:
        return
    (folder / "map.ys").write_text("\n".join(script) + "\n")
    C.sh(["yosys", "-q", "-s", str(folder / "map.ys")])
    done.write_text(json.dumps(hashes) + "\n")


def my_timing(design, work, reuse):
    """Timing at both corners with every port at the clock edge, and the delays of the cells, those
    of the clock gates from clock to gated clock set to 0, as Icarus reads them."""
    d = DESIGNS[design]
    folder = work / "sta" / slug(design)
    if not reuse and folder.exists():
        shutil.rmtree(folder)
    same, done, hashes = fresh(folder, [ROOT / d.netlist, ROOT / C.TYPICAL, ROOT / C.SLOW_CORNER])
    if same:
        return
    body = ["report_worst_slack -max -digits 4", "report_worst_slack -min -digits 4",
            "report_check_types -max_slew -max_capacitance -violators", "report_net -digits 5 clk"]
    for corner, library in (("typical", C.TYPICAL), ("slow", C.SLOW_CORNER)):
        lines = C.sta_head(library, d.netlist, d.top, CLOCK_NS) + C.ports_at_the_edge() + body
        if corner == "typical":
            lines.append(f"write_sdf -digits 4 -no_timestamp -no_version {folder}/cells.sdf")
        script = folder / f"{corner}.tcl"
        script.write_text("\n".join(lines) + "\n")
        C.sh(["sta", "-no_splash", "-exit", str(script)], folder / f"{corner}.txt")
    cells = re.split(r"(?=\n \(CELL\n)", (folder / "cells.sdf").read_text())
    gates = zeroed = 0
    for i, cell in enumerate(cells):
        if f'(CELLTYPE "{C.GATE}")' in cell:
            cells[i], k = re.subn(r"\(IOPATH CLK GCLK \([^)]*\) \([^)]*\)\)",
                                  "(IOPATH CLK GCLK (0.0000::0.0000) (0.0000::0.0000))", cell)
            gates, zeroed = gates + 1, zeroed + k
    sdf, triples = re.subn(r"\((-?[\d.]+)::(-?[\d.]+)\)", r"(\1:\1:\2)", "".join(cells))
    (folder / "icarus.sdf").write_text(sdf)
    instances = re.findall(r"^\s*sky130_fd_sc_hd__\w+\s+(\S+)\s*\(", (ROOT / d.netlist).read_text(),
                           re.M)
    (folder / "facts.json").write_text(json.dumps(
        {"instances": len(instances), "in SDF": len(re.findall(r'\(CELLTYPE "sky130', sdf)),
         "gates": gates, "zeroed": zeroed, "triples": triples}) + "\n")
    done.write_text(json.dumps(hashes) + "\n")


def simulate(sim, work, reuse):
    """One simulation and, for a window of a netlist, its power."""
    d, folder = sim.d, work / "sim" / sim.name
    sdf = work / "sta" / slug(sim.design) / "icarus.sdf"
    inputs = [ROOT / d.bench] + [ROOT / a.split("=", 1)[1] for a in sim.args if a.endswith(".hex")]
    inputs += [ROOT / s for s in d.sources] if sim.simulation == RTL else [
        ROOT / d.netlist, ROOT / C.CELL_MODELS]
    if sim.simulation == CELL:
        inputs += [sdf, ROOT / C.ANNOTATE]
    defines = [f"-DQ_MODULUS={Q}", "-DQ_WIDTH=13", f"-DN_POINTS={d.points}",
               f"-DN_WIDTH={d.points.bit_length() - 1}", f"-DCASES={sim.cases}"]
    defines += [f"-D{x}" for x in sim.defines] + ([f"-DREFERENCES={d.refs}"] if d.refs else [])
    if not reuse and folder.exists():
        shutil.rmtree(folder)
    same, done, hashes = fresh(folder, inputs, " ".join(defines + [a.split("/")[-1]
                                                                   for a in sim.args]))
    if same:
        return
    vvp, vcd = folder / "sim.vvp", folder / "activity.vcd"
    extra = [f"+D={DELAY[sim.simulation]:g}"]
    if sim.simulation == RTL:
        C.sh(["iverilog", "-g2012", *defines, "-s", sim.bench, "-o", str(vvp), *d.sources, d.bench])
    elif sim.simulation == ZERO:
        C.sh(["iverilog", "-g2012", *defines, "-DFUNCTIONAL", "-DUNIT_DELAY=#1", "-s", sim.bench,
              "-o", str(vvp), C.PRIMITIVES, C.CELL_MODELS, d.netlist, d.bench])
    else:
        C.sh(["iverilog", "-g2012", "-gspecify", *defines, f"-DTB={sim.bench}", "-s", sim.bench,
              "-s", "sdf_annotate", "-o", str(vvp), C.PRIMITIVES, str(work / "cells_timing.v"),
              d.netlist, d.bench, C.ANNOTATE])
        extra.append(f"+SDF={sdf}")
    # two testbenches open their activity file in every window, named or not
    if sim.power or "+WINDOW" in sim.args:
        extra.append(f"+VCD={vcd}")
    out, _ = C.sh(["vvp", "-n", str(vvp), *sim.args, *extra])
    (folder / "out.txt").write_text("\n".join(C.result_lines(out)) + "\n")
    if sim.power:
        script = folder / "power.tcl"
        script.write_text("\n".join(C.sta_head(C.TYPICAL, d.netlist, d.top, CLOCK_NS)
                                    + [f"read_vcd -scope {sim.bench}/DUT {vcd}",
                                       "report_power -digits 6"]) + "\n")
        C.sh(["sta", "-no_splash", "-exit", str(script)], folder / "power.txt")
    vcd.unlink(missing_ok=True)
    vvp.unlink()
    done.write_text(json.dumps(hashes) + "\n")


def prepare(run, work, everything, reuse):
    """My netlists, timing and simulations; the simulations and which of them are mine."""
    work.mkdir(parents=True, exist_ok=True)
    models = C.strip_timing_checks((ROOT / C.CELL_MODELS).read_text())[0]
    if not (work / "cells_timing.v").is_file() or (work / "cells_timing.v").read_text() != models:
        (work / "cells_timing.v").write_text(models)
    windows, streams = all_simulations(run.path("rtl"))
    mine = streams + [s for s in windows if everything or (s.design, s.k, s.simulation)
                      not in DEFAULT_LEFT_OUT]
    for design in NEW:
        my_mapping(design, work, reuse)
    for design in DESIGNS:
        my_timing(design, work, reuse)
    slow = [PAIR, SUBTRACT, DIGITAL]
    for sim in sorted(mine, key=lambda s: (s.design in slow, slow.index(s.design)
                                           if s.design in slow else 0)):
        simulate(sim, work, reuse)
    seed = json.loads(run.text(run.path("config.json")))["config"]["VEC_SEED"]
    return {"windows": windows, "streams": streams, "mine": mine,
            "device errors": device_errors(seed)}


# ---- A: files, plan and tables of constants ------------------------------------------------

def saved(run, sim):
    return run.path(f"rtl/{sim.name}.txt")


def vector_files():
    return ([f"window_{r}_{k}_{v}.hex" for r in (3, 4) for k in range(len(KINDS)) for v in "xy"]
            + [f"decisions_{r}_{part}_{v}.hex" for r in (3, 4) for part in ("all", "some")
               for v in "xy"]
            + [f"buffer_16_{k}_{v}.hex" for k in range(3) for v in "yf"]
            + [f"buffer_256_{k}_{v}.hex" for k in (0, 2) for v in "yf"]
            + ["recompute_0_x.hex", f"recompute_{STAGE}_x.hex", "split_p.hex", "split_m.hex",
               "split_s.hex", "stage_s.hex", "ntt_0_x.hex", "ntt_1_x.hex"])


def log_name(run):
    return f"logs/E26.2/E26.2_{run.name}.log"


def expected_files(run, facts):
    sims = facts["windows"] + facts["streams"]
    files = [run.path(f) for f in ("config.json", "implementation.csv", "energy.csv",
                                   "decisions.csv", "system.csv", "cadence.csv")]
    files += [PROTOCOL, C.PROTOCOL, log_name(run), DEVICES, E5_1, E10_1, E10_1_ARRAYS, E26_RTL,
              E26_1_ENERGY, E26_1_BUILT, E29]
    files += [run.path(f"rtl/{f}") for f in vector_files()] + [saved(run, s) for s in sims]
    files += [p for s in sims if s.power for p in (s.report, s.script)]
    for design, d in DESIGNS.items():
        files += [d.netlist, d.bench, *d.sources, f"{OUT}/{slug(design)}_timing.txt",
                  f"{OUT}/{slug(design)}_timing_slow.txt", f"{SCRIPTS}/timing_{slug(design)}.tcl",
                  f"{SCRIPTS}/timing_slow_{slug(design)}.tcl"]
        if d.new:
            files += [f"{OUT}/{slug(design)}_stat.txt", f"{SCRIPTS}/{slug(design)}.ys"]
    return list(dict.fromkeys(files))


def per_transform(run):
    return {r["case"]: r for r in table(run, E10_1)}


# the arrays of cadence.csv: their case in E10.1 and the transforms between two outputs
ARRAYS = {"one copy": ("7681, residue", 1),
          "copies": ("7681, residue, copies as NeuroSim places them", 1),
          "sign split, CBD(2)": ("7681, sign split, CBD(2)", 1),
          "stage of 16 points": ("stage of 16 points of E29, 1-bit cells", POINTS)}


def between(run, array):
    """Time between two outputs: a transform, or a sub-transform of the stage."""
    case, parts = ARRAYS[array]
    return number(per_transform(run).get(case, {}).get("time_per_transform_ns")) / parts


def e26_longest(run, design):
    """The longest verdict that a checker of E26 can take after its last coefficient: the longest
    decision of its tests of the decision alone, and one cycle to start it."""
    rows = [int(r["latency_max"]) for r in table(run, E26_RTL)
            if r["design"] == design and r["model"] == "RTL" and r["test"] == "decision"]
    return max(rows) + 1 if rows else -1


def check_plan(report, run, stored):
    report.say("A. plan, sources, constants")
    config = stored["config"]
    wanted = {"Q": Q, "N": N, "OMEGA": OMEGA, "POINTS": POINTS, "STAGE_PERIOD": STAGE,
              "LONG_PERIOD": LONG, "ALONE_GAP": ALONE, "VERDICT": VERDICT, "SPLIT_PERIOD": SPLIT,
              "PAIR_PERIODS": {"672": [0, 2], "720": [0]}, "PAIR_TRANSFORMS": 4, "CHECKED": 8,
              "BUFFERED": 8, "RECOMPUTED": 16, "NET_PER_SET": SOME, "VEC_SINGLE": SETS[1][1],
              "VEC_EACH": SETS[2][1], "DEVICE_OUTPUTS": SETS[-1][1], "DEVICE_INSTANCES": 4,
              "NTT_LAWS": LAWS, "NTT_TRANSFORMS": 4, "CLOCK_NS": CLOCK_NS, "VDD": VDD,
              "EDGE_DELAY_NS": {s: DELAY[s] for s in BOTH},
              "ARRAYS": {a: case for a, (case, _) in ARRAYS.items()},
              "STAGE_CASE": ARRAYS["stage of 16 points"][0],
              **{key: Path(p).parent.as_posix() for key, p in (
                  ("E5_1_RUN", E5_1), ("E10_1_RUN", E10_1), ("E26_RUN", E26_RTL),
                  ("E26_1_RUN", E26_1_ENERGY), ("E29_RUN", E29))}}
    report.equal("config.json: sizes, cadences, clock, supply, numbers of vectors, laws, runs of "
                 "the protocol", [json.dumps(v, sort_keys=True) for v in wanted.values()],
                 [json.dumps(config.get(k), sort_keys=True) for k in wanted])
    seeds = sorted(k for k in config if k not in wanted)
    report.count("config.json: nothing else but the seeds of the vectors", len(seeds),
                 sum(not k.endswith("_SEED") for k in seeds), ", ".join(seeds))
    files = stored.get("files", {})
    report.equal("SHA-256 of every file that the run hashed, as it is now",
                 [C.sha256_of(ROOT / p) for p in files], list(files.values()),
                 f"{len(files)} files")
    needed = [p for d in DESIGNS.values() for p in [*d.sources, d.bench]] + [
        C.ANNOTATE, E5_1, E10_1, E26_RTL, E26_1_ENERGY, E26_1_BUILT, E29]
    needed += [d.netlist for d in DESIGNS.values() if not d.new]
    needed = list(dict.fromkeys(needed))
    report.count("the run hashed every source, testbench, netlist and table that it reads",
                 len(needed), sum(p not in files for p in needed),
                 ", ".join(p for p in needed if p not in files))
    points = dict(re.findall(r"^`define (\w+) +(\d+)", run.text(SMALL), re.M))
    names = {"Q_MODULUS": Q, "Q_WIDTH": Q.bit_length(), "N_POINTS": POINTS, "N_WIDTH": 4,
             "W1_CONST": pow(OMEGA16, -1, Q), "W2_CONST": pow(OMEGA16, -2, Q),
             "W3_CONST": pow(OMEGA16, -3, Q)}
    report.equal("points16.v: q, 16 points, w^(-1), w^(-2), w^(-3) for w = omega^16 = 7154, a "
                 "primitive 16th root of unity", [7154, Q - 1, *names.values()],
                 [OMEGA16, pow(OMEGA16, POINTS // 2, Q), *(int(points.get(k, -1)) for k in names)])
    mine = {"inv16": [pow(OMEGA16, -i, Q) for i in range(POINTS)],
            "g16": [pow(OMEGA16, -2 * i, Q) for i in range(POINTS)],
            "tw16": [pow(OMEGA16, t, Q) for t in range(POINTS // 2)]}
    differ = [report.equal(f"R0: tab_{name}.hex", values,
                           C.words(run, f"rtl/E26.2/tab_{name}.hex").tolist())
              for name, values in mine.items()]
    times = {a: between(run, a) for a in ARRAYS}
    report.equal("cadences: 275 cycles cover the 2749 ns between two sub-transforms (43 986 ns for "
                 "16), 672 the 6715.9 ns of the copies, 720 the 7204.1 ns of the sign split to 0.1 "
                 "%, 789 = 256 outputs + the longest verdict of four references in E26 (533)",
                 [43986, 2749, STAGE, 6715.9, 672, 7204.1, SPLIT, 533, VERDICT],
                 [POINTS * times["stage of 16 points"], round(times["stage of 16 points"]),
                  int(-(-times["stage of 16 points"] // CLOCK_NS)), times["copies"],
                  int(-(-times["copies"] // CLOCK_NS)), times["sign split, CBD(2)"],
                  round(times["sign split, CBD(2)"] / CLOCK_NS), e26_longest(run, "checker4"),
                  N + e26_longest(run, "checker4")])
    return not any(differ)


# ---- B: the vectors ------------------------------------------------------------------------

def vectors(run, name):
    return C.words(run, run.path(f"rtl/{name}.hex"))


def stream_vectors(run, sim):
    """Outputs, inputs, syndromes and my decisions of the vectors of a check's simulation."""
    refs, pairs = sim.d.refs, sim.design == CHECKER4
    paths = [a.split("=", 1)[1] for a in sim.args[:2]]
    y, x = (C.words(run, p).reshape(-1, n) for p, n in zip(paths, (POINTS, refs)))
    key = paths[0], f"decided with {hash(x.tobytes())}, pairs {pairs}"
    if key not in run.memo:
        s = syndromes(y, x, refs)
        run.memo[key] = s, decide(s, pairs)
    return (y, x, *run.memo[key])


def device_errors(seed, instances=4, inputs=512):
    """The errors of wrong sub-transforms of the devices of E29 (first stage, every device,
    calibration and time), with the deviations and the trace model of the independent check of
    E29. The protocol does not say which ones are taken; I read that in the code of the experiment
    after my first numbers: of 512 uniform inputs a case and instance, the first wrong ones, then
    512 of all in the order of a permutation. Also the cases that gave no wrong output."""
    e29 = load_module(E29_CHECK, "e29_check")
    e25, stages = e29.import_e25(), e29.Staging(POINTS)
    rng, out, none = np.random.default_rng([seed, 1]), [], {}
    cases = list(itertools.product(range(3), range(2), range(instances)))
    each = -(-SETS[-1][1] // (len(cases) * len(e29.TIMES))) + 8
    for d, c, k in cases:
        deviations = e29.e25_deviations(e25, d, c, POINTS, k, stages)[0]
        for j, time in enumerate(e29.TIMES):
            e, _ = e29.array_errors(deviations[j], rng.integers(0, Q, (POINTS, inputs)))
            wrong = np.flatnonzero(e.any(axis=0))
            out.append(e[:, wrong[:each]])
            case = f"{e29.DEVICES[d]}, {e29.CALIBRATIONS[c].split(', ')[1]}, {TIMES[time]}"
            none[case] = none.get(case, 0) + len(wrong)
    out = np.concatenate(out, axis=1)
    return (out[:, rng.permutation(out.shape[1])[:SETS[-1][1]]].T,
            [case for case, count in none.items() if not count])


def explained(s, m, in_a=True):
    """Which vectors of syndromes m wrong coefficients (with values in A) can give."""
    v, _, value = errors_of_weight(s, m)
    out = np.zeros(len(s), dtype=bool)
    out[v[IN_A[value].all(axis=1)] if in_a else v] = True
    return out


def of_kind(s, kind):
    """Whether each vector of syndromes is one of an error of this kind, as far as the syndromes
    show it: eight or more wrong coefficients only by not being zero, one or two in A."""
    wrong = (s != 0).any(axis=1)
    if kind.startswith("no error"):
        return ~wrong
    if kind.startswith("one wrong"):
        return explained(s, 1)
    if kind.startswith("a pair that cancels"):
        return wrong & (s[:, 0] == 0) & explained(s, 2)
    if kind.startswith("two wrong coefficients, values in A"):
        return explained(s, 2)
    if kind.startswith("three wrong"):
        return explained(s, 3)
    if kind.startswith("eight wrong"):
        return wrong & ~explained(s, 1) & ~explained(s, 2)
    if kind.startswith("syndromes of one error at no place"):
        products = (s[:, 0] * s[:, 2] - s[:, 1] ** 2) % Q == 0
        if s.shape[1] == 4:
            products &= (s[:, 0] * s[:, 3] - s[:, 1] * s[:, 2]) % Q == 0
        return products & (s[:, 0] != 0) & ~explained(s, 1, in_a=False)
    if kind.startswith("two wrong coefficients of any value"):
        return explained(s, 2, in_a=False)
    return wrong


def law_distance(values, eta):
    """Chi-square of centred inputs against CBD(eta), over its 0.999 quantile."""
    chance = np.array([1.0])
    for _ in range(2 * eta):
        chance = np.convolve(chance, [0.5, 0.5])
    counts = np.array([np.count_nonzero(values == v) for v in range(-eta, eta + 1)])
    if counts.sum() != values.size:
        return np.inf
    limit = {2: 18.47, 3: 22.46}[eta]                 # 4 and 6 degrees of freedom
    return float(((counts - values.size * chance) ** 2 / (values.size * chance)).sum() / limit)


def centred(x):
    return np.where(x > Q // 2, x - Q, x)


def check_vectors(report, run, facts):
    report.say("B. the vectors of the windows and of the streams of decisions")
    rtl = run.path("rtl")
    kept = sorted(p.name for p in (ROOT / rtl).iterdir())
    wanted = sorted(vector_files() + [f"{s.name}.txt" for s in facts["windows"] + facts["streams"]])
    report.equal("rtl/: the inputs and the lines of every simulation of the protocol, no other",
                 wanted, kept)
    report.equal("A: {+-2^k mod q, k = 0 .. 24}, 50 values", [50], [len(ALPHABET)])
    bounds = np.cumsum([0] + [n for _, n in SETS])
    some = np.cumsum([0] + [min(n, SOME) for _, n in SETS])
    for refs, design in ((3, CHECKER3), (4, CHECKER4)):
        streams = [s for s in facts["streams"] if s.design == design]
        y, x, s, decided = stream_vectors(run, next(q for q in streams if q.k == "alone"))
        y2, x2, _, _ = stream_vectors(run, next(q for q in streams if q.simulation == ZERO))
        report.equal(f"decisions_{refs}: 16 + 800 + 8 x 512 outputs of 16 residues with "
                     f"{refs} inputs, {some[-1]} of them for the netlists",
                     [bounds[-1], bounds[-1], some[-1], some[-1], 0],
                     [len(y), len(x), len(y2), len(x2), int(max(y.max(), x.max()) >= Q)])
        differ = [f"{kind}: {int(np.count_nonzero(~of_kind(s[a:b], kind)))}"
                  for (kind, _), a, b in zip(SETS, bounds, bounds[1:])
                  if not of_kind(s[a:b], kind).all()]
        report.count(f"decisions_{refs}: the syndromes of every vector are those of an error of "
                     f"its set", len(y), len(differ), "; ".join(differ))
        errors, none = facts["device errors"]
        report.equal(f"decisions_{refs}: the last 512 vectors carry the errors of wrong "
                     f"sub-transforms of the devices of E29, as I rebuild them",
                     (errors @ VANDERMONDE[:refs].T % Q).tolist(), s[bounds[-2]:].tolist(),
                     f"{np.count_nonzero(np.count_nonzero(errors, axis=1) == 1)} with one wrong "
                     f"coefficient, up to {np.count_nonzero(errors, axis=1).max()}; cases without "
                     f"a wrong output in 4 x 512 inputs: {'; '.join(none) or 'none'}")
        single = decided[bounds[1]:bounds[2]]
        report.equal(f"decisions_{refs}: one wrong coefficient at every coordinate with every "
                     f"value of A, once each",
                     sorted([i, int(v)] for i in range(POINTS) for v in ALPHABET),
                     sorted([int(r[2]), int(r[3])] for r in single))
        rows = np.concatenate([y, x], axis=1)
        rows2 = np.concatenate([y2, x2], axis=1)
        outside = 0
        for a, b, c, d in zip(bounds, bounds[1:], some, some[1:]):
            own = {tuple(r) for r in rows[a:b].tolist()}
            taken = {tuple(r) for r in rows2[c:d].tolist()}
            outside += len(taken - own) + (d - c - len(taken))
        report.count(f"decisions_{refs}: the netlists take different vectors of each set, 24 or "
                     f"all 16", len(rows2), outside)
    bad, values = [], 0
    for k, kind in enumerate(KINDS):
        for refs, design in ((3, CHECKER3), (4, CHECKER4)):
            sim = next(q for q in facts["windows"] if q.design == design and q.k == k)
            y, x, s, decided = stream_vectors(run, sim)
            good = of_kind(s, kind)
            if k == 1:
                good &= decided[:, 2] == [1, 3, 5, 7, 9, 11, 13, 15, 1, 3]
            values += len(y)
            if not good.all() or y.shape != (10, POINTS) or x.shape != (10, refs):
                bad.append(f"window_{refs}_{k}")
    report.count("window_<R>_<k>: 1 + 8 + 1 sub-transforms of the kind; one wrong coefficient at "
                 "1, 3, .., 15 in turn, the 8 at 3, 5, .., 15, 1", values, len(bad), ", ".join(bad))
    x = [vectors(run, f"recompute_{period}_x") for period in (0, STAGE)]
    report.equal("recompute_0_x, recompute_275_x: the same 16 inputs of 16 residues",
                 [256, True, *x[0].tolist()], [len(x[0]), bool(x[0].max() < Q), *x[1].tolist()])
    bad = []
    for points, k in [(POINTS, 0), (POINTS, 1), (POINTS, 2), (N, 0), (N, 2)]:
        y, f = vectors(run, f"buffer_{points}_{k}_y"), vectors(run, f"buffer_{points}_{k}_f")
        f = f.reshape(-1, 2)
        valid, at = f >> 23 & 1, f >> 13 & 255
        count = 8 if points == POINTS else 4
        if (len(y) != count * points or len(f) != count or y.max() >= Q or (f & 8191).max() >= Q
                or (valid.sum(axis=1) != k).any() or at.max() >= points
                or ((at[:, 0] == at[:, 1]) & (valid.sum(axis=1) == 2)).any()):
            bad.append(f"buffer_{points}_{k}")
    report.count("buffer_16_<k>, buffer_256_<k>: 8 and 4 transforms, k repairs in each at "
                 "different coordinates, residues", 5, len(bad), ", ".join(bad))
    p, m = vectors(run, "split_p").reshape(-1, N), vectors(run, "split_m").reshape(-1, N)
    s = vectors(run, "split_s").reshape(-1, 2, N)[:, :, ::-1]      # the descending index order
    xp, xm = p @ W_INVERSE.T % Q, m @ W_INVERSE.T % Q
    report.equal("split_s: the integer outputs W |x|+ and W |x|- of 8 transforms, |x|+ and |x|- at "
                 "most 2 and never both nonzero", np.stack([xp @ W.T, xm @ W.T], axis=1).tolist(),
                 s.tolist(), f"largest {int(max(xp.max(), xm.max()))}, both nonzero "
                 f"{int(np.count_nonzero(xp * xm))}")
    report.count("split_p, split_m: x at most 2 in each pass, never in both", xp.size,
                 int(np.count_nonzero((xp > 2) | (xm > 2) | (xp * xm != 0))))
    report.equal("split_p, split_m: the outputs of split_s mod q", (s % Q).tolist(),
                 np.stack([p, m], axis=1).tolist())
    t = vectors(run, "stage_s").reshape(-1, POINTS)
    x = t % Q @ F_INVERSE.T % Q
    report.equal("stage_s: the integer outputs F x of 64 sub-transforms of 16 residues",
                 (x @ F.T).tolist() if len(t) == 64 else [], t.tolist())
    inputs = {f"{law}, ntt_{k}_x": (centred(vectors(run, f"ntt_{k}_x")), int(law[4]), 4)
              for k, law in enumerate(LAWS)}
    inputs["CBD(2), split_p - split_m"] = ((xp - xm).ravel(), 2, 8)
    far = {name: law_distance(v, eta) for name, (v, eta, _) in inputs.items()}
    report.count("inputs of the digital transform and of the sign split: 4, 4 and 8 transforms, "
                 "chi-square against their law below its 0.999 quantile",
                 sum(v.size for v, _, _ in inputs.values()),
                 sum(not (far[n] < 1 and v.size == c * N) for n, (v, _, c) in inputs.items()),
                 ", ".join(f"{n}: {v:.2f} of it" for n, v in far.items()))


# ---- C: the lines of every simulation ------------------------------------------------------

def expected_words(run, sim):
    """What a circuit without a verdict must print: (leading letter, words, closing window)."""
    design = sim.design
    if design == RECOMPUTE:
        x = vectors(run, sim.args[0].split("/")[-1][:-4]).reshape(-1, POINTS)
        return "Y", x @ F.T % Q
    if design == DIGITAL:
        x = vectors(run, f"ntt_{sim.k}_x").reshape(-1, N)
        return "Y", x @ W.T % Q
    if design in (BUFFER, PAIR):
        points = sim.d.points
        names = [a.split("/")[-1][:-4] for a in sim.args]
        return "B", buffer_model(vectors(run, names[0]), vectors(run, names[1]), points)
    if design == SUBTRACT:
        p, m = vectors(run, "split_p").reshape(-1, N), vectors(run, "split_m").reshape(-1, N)
        x = (p - m) @ W_INVERSE.T % Q                       # the signed input of both passes
        return "R", (x @ W.T % Q)[:, ::-1].ravel()          # in the descending index order
    return "R", vectors(run, "stage_s" if design == STAGE_R else "split_s") % Q


def pair_window(sim):
    """The window of the two buffers: every period, or to the last read where that ends later."""
    return max(sim.cases * sim.period, (sim.cases - 1) * sim.period + VERDICT + 2 + N)


def compare(run, sim, text):
    """The lines of one simulation against my model: the values compared, those that differ, the
    decisions, transforms or outputs that differ, as the run counts them, and the lines."""
    if sim.design in CHECKS:
        _, _, _, decided = stream_vectors(run, sim)
        width = 8 if sim.design == CHECKER4 else 5
        found, strange = C.lines_of(text, {"C": width, "T": 2, "W": 1})
        got = np.array(found["C"], dtype=np.int64).reshape(-1, width)
        if sim.design in DETECTORS:
            model = np.zeros((len(decided), 3), dtype=np.int64)
            model[:, 0] = np.where(decided[:, 0] == 0, 0, 2)
        else:
            model = decided if width == 8 else decided[:, [0, 2, 3]]
        n = min(len(got), len(model))
        wrong = int(np.count_nonzero((got[:n, 1:-1] != model[:n]).any(axis=1)))
        differ = wrong + int(np.count_nonzero(got[:n, 0] != np.arange(n))) + strange
        if isinstance(sim.k, int):
            # verdicts whose cycle lies in the window, from the begin of transform 1 on
            cycle = (got[:, 0] - 1) * sim.period + POINTS + got[:, -1]
            inside = int(np.count_nonzero((cycle >= 0) & (cycle < sim.count * sim.period)))
            differ += int(found["W"] != [[sim.count * sim.period]]) + abs(inside - sim.count)
            differ += int(not sim.count <= len(got) <= sim.count + 1)
        else:
            closing = 0 if sim.design in (TRIAL3, TRIAL4) else 1      # tb_trial.v prints none
            differ += abs(len(got) - sim.cases)
            differ += int(len(found["T"]) + len(found["W"]) != closing)
            wrong += abs(len(got) - sim.cases)
            if sim.k == "alone" and found["T"]:
                differ += int(found["T"][0][1] != 0)        # no transform waits
        return got.size + 1, differ, wrong, got
    letter, model = expected_words(run, sim)
    width = 1 if letter == "R" else sim.d.points + 1
    found, strange = C.lines_of(text, {letter: width, "T": 2, "W": 1})
    got = np.array(found[letter], dtype=np.int64).reshape(-1, width)
    if letter == "R":
        values, differ, _ = C.difference(model, got.ravel())
        wrong = differ
    else:
        values, differ, _ = C.difference(model, got[:, 1:])
        differ += C.difference(np.arange(len(model)), got[:, 0])[1]
        wrong = (int(np.count_nonzero((model != got[:, 1:]).any(axis=1)))
                 if model.shape == got[:, 1:].shape else max(len(model), len(got)))
    closing = {RECOMPUTE: sim.cases * (sim.period or AGAIN), DIGITAL: 4 * 1286,
               SUBTRACT: 8 * SPLIT, PASSES_R: 8 * SPLIT, STAGE_R: 64 * STAGE,
               BUFFER: 8 * STAGE}.get(sim.design) or pair_window(sim)
    each = {RECOMPUTE: AGAIN - 1, DIGITAL: 1286}.get(sim.design)
    differ += strange + int(found["W"] != [[closing]])
    differ += int(found["T"] != ([[c, each] for c in range(sim.cases)] if each else []))
    return values + 1, differ, wrong, got


def check_lines(report, run, facts, state):
    report.say("C. the lines of every simulation of the run against my model")
    sims = facts["windows"] + facts["streams"]
    for design in DESIGNS:
        own = [s for s in sims if s.design == design]
        values = differ = 0
        bad = []
        for sim in own:
            v, d, wrong, got = compare(run, sim, run.text(saved(run, sim)))
            state["lines"][sim.name] = wrong, got
            values, differ = values + v, differ + d
            if d:
                bad.append(sim.name)
        text = {CHECKER3: "the decisions of rule all", CHECKER4: "the decisions of rule 5",
                DETECTOR3: "clean where every syndrome is zero, else rejected",
                DETECTOR4: "clean where every syndrome is zero, else rejected",
                TRIAL3: "one wrong coefficient repaired, any other error rejected",
                TRIAL4: "one wrong coefficient repaired, any other error rejected",
                RECOMPUTE: "F x mod q", DIGITAL: "W x mod q", SUBTRACT: "W x mod q of the signed x",
                BUFFER: "the words written less their repairs",
                PAIR: "the words written less their repairs"}.get(design, "the inputs mod q")
        if design in CHECKS:
            text += "; 8 verdicts in every window"
        report.count(f"{design}: every line of every simulation ({text}), and its window", values,
                     differ, f"{len(own)} simulations" + (f"; {', '.join(bad[:3])}" if bad else ""))
        state["G1" if design in CHECKS else "G2"].append(differ)
        groups = {}
        for s in own:
            groups.setdefault((s.k, s.args[0]), []).append(C.result_lines(run.text(saved(run, s))))
        differ = sum(lines != g[0] for g in groups.values() for lines in g[1:])
        report.count(f"{design}: the lines of a window or stream equal in its simulations",
                     sum(len(g) - 1 for g in groups.values()), differ)
        state["G1" if design in CHECKS else "G2"].append(differ)


# ---- D: decisions.csv ----------------------------------------------------------------------

def check_decisions(report, run, facts, state):
    report.say("D. decisions.csv from the lines")
    mine = []
    for design in CHECKS:
        for name, simulation, label in (("decisions", RTL, "rtl"), ("alone", RTL, "rtl, alone"),
                                        ("decisions", ZERO, ZERO), ("decisions", CELL, CELL)):
            sim = next(s for s in facts["streams"] if s.design == design and s.k == name
                       and s.simulation == simulation)
            _, _, _, decided = stream_vectors(run, sim)
            got = state["lines"][sim.name][1]
            sizes = [n if simulation == RTL else min(n, SOME) for _, n in SETS]
            for (kind, _), a, b in zip(SETS, np.cumsum([0] + sizes), np.cumsum(sizes)):
                part, model = got[a:b], decided[a:b]
                if design in DETECTORS:
                    model = np.where(model[:, :1] == 0, [[0, 0, 0]], [[2, 0, 0]])
                elif design != CHECKER4:
                    model = model[:, [0, 2, 3]]
                wrong = (int(np.count_nonzero((part[:, 1:-1] != model).any(axis=1)))
                         if len(part) == len(model) else len(model))
                verdicts = [int(np.count_nonzero(part[:, 1] == v)) for v in (0, 1, 2)]
                rejected = part[part[:, 1] == 2, -1]
                mine.append([design, label, kind, str(b - a), *map(str, verdicts), str(wrong),
                             str(part[:, -1].min()), str(part[:, -1].max()),
                             str(rejected.max() if len(rejected) else 0)] if len(part) else [])
                state["cycles"][design, label, kind] = part[:, -1]
                state["rejections"][design, label, kind] = rejected
    rows = table(run, run.path("decisions.csv"))
    theirs = [list(r.values()) for r in rows]
    report.equal("decisions.csv: every set in every simulation: verdicts, mismatches, cycles from "
                 "the last coefficient to the verdict and to the longest rejection", mine, theirs)
    state["G1"].append(sum(r[7] != "0" for r in mine if r))
    state["decisions"] = sum(int(r[3]) for r in mine if r)
    alone = {d: max(int(v.max()) for (e, label, _), v in state["cycles"].items()
                    if e == d and label == "rtl, alone") for d in CHECKS}
    state["longest"] = alone
    state["longest rejection"] = {
        d: max(int(v.max()) for (e, label, _), v in state["rejections"].items()
               if e == d and label == "rtl, alone" and len(v)) for d in CHECKS}
    waits = [int((state["cycles"][d, s, k][:SOME] < 0).any()) for d, s, k in state["cycles"]]
    report.count("no verdict before the last coefficient", len(waits), sum(waits),
                 "longest decision alone: " + ", ".join(f"{d.split(',')[0]} {v}"
                                                        for d, v in alone.items()))


# ---- E: netlists, timing, scripts ----------------------------------------------------------

def without_head(text):
    """A netlist without the comment lines at its head, which name the tool."""
    lines = text.split("\n")
    while lines and (not lines[0].strip() or lines[0].startswith("/*")):
        lines = lines[1:]
    return lines


COLUMNS = ["netlist", "cell_area_um2", "setup_slack_ns", "hold_slack_ns",
           "max_transition_violations", "max_capacitance_violations", "clock_pin_net_mW",
           "setup_slack_slow_corner_ns", "clock_needed_slow_corner_ns",
           "max_transition_violations_slow_corner", "max_capacitance_violations_slow_corner"]


def clock_net_mw(typical):
    """C V^2 f of the clock net from the input pin."""
    return C.clock_net(typical)[0] * VDD ** 2 / CLOCK_NS


def timing_of(typical, slow):
    """Slack, pins above the limits, power of the clock net from the input pin; at the slow corner
    the slack, the clock needed and the pins above the limits."""
    setup_slow = C.worst(slow, "max")
    return [C.worst(typical, "max"), C.worst(typical, "min"), *C.violators(typical),
            round(clock_net_mw(typical), 6), setup_slow, round(CLOCK_NS - setup_slow, 4),
            *C.violators(slow)]


def mine_text(run, path):
    return run.text(f"work/{path}") if run.exists(f"work/{path}") else ""


def check_implementation(report, run, state):
    report.say("E. netlists, implementation.csv and the scripts")
    for design in NEW:
        mine = without_head(mine_text(run, f"map/{slug(design)}/netlist.v"))
        theirs = without_head(run.text(DESIGNS[design].netlist))
        n = max(len(mine), len(theirs))
        differ = sum(a != b for a, b in zip(mine, theirs)) + abs(len(mine) - len(theirs))
        report.count(f"{design}: my mapping of its sources gives the netlist of the run, line for "
                     f"line", n, differ)
    rows = {r["design"]: r for r in table(run, run.path("implementation.csv"))}
    report.equal("implementation.csv: one row for each of the 13 circuits", list(DESIGNS),
                 list(rows))
    mine, theirs, again, reports = [], [], [], []
    for design, d in DESIGNS.items():
        head = f"{OUT}/{slug(design)}"
        values = timing_of(run.text(f"{head}_timing.txt"), run.text(f"{head}_timing_slow.txt"))
        area = C.stat_area(run.text(f"{head}_stat.txt")) if d.new else None
        row = rows.get(design, {})
        mine.append([d.netlist, "" if area is None else str(area), *map(float, values)])
        theirs.append([row.get("netlist"), row.get("cell_area_um2"),
                       *(number(row.get(c)) for c in COLUMNS[2:])])
        reports.append(values)
        folder = f"sta/{slug(design)}"
        again.append(timing_of(mine_text(run, f"{folder}/typical.txt"),
                               mine_text(run, f"{folder}/slow.txt")))
        state["clock mW"][design] = clock_net_mw(run.text(f"{head}_timing.txt"))
        state["slow clock"][design] = values[6]
    report.equal("implementation.csv: netlist, area, slack, pins above the limits, clock net, slow "
                 "corner, from the reports; no area for the two circuits taken as they are", mine,
                 theirs)
    report.close("my timing of every netlist (ports at the clock edge, both corners) against the "
                 "reports", again, reports, 1e-9)
    e26_1 = {r["design"]: r for r in table(run, E26_1_BUILT)}
    pairs = [(STAGE_R, "reduce"), (PASSES_R, "reduce"), (DIGITAL, "ntt")]
    report.equal("the reduction and the digital transform: the timing of E26.1",
                 [number(e26_1[b].get(c)) for _, b in pairs for c in COLUMNS[2:]],
                 [number(rows.get(a, {}).get(c)) for a, _ in pairs for c in COLUMNS[2:]])
    met = [(v[0] > 0) + (v[1] >= 0) + (v[2] == 0) + (v[3] == 0) for v in reports]
    state["G3"] = all(m == 4 for m in met)
    report.count("G3: setup and hold met, no pin above a transition or capacitance limit, at the "
                 "typical corner", 4 * len(met), 4 * len(met) - sum(met),
                 f"least setup slack {min(v[0] for v in reports):.4f} ns, least hold slack "
                 f"{min(v[1] for v in reports):.4f} ns")
    facts = [json.loads(mine_text(run, f"sta/{slug(d)}/facts.json") or "{}") for d in DESIGNS]
    report.equal("my delays: every cell of a netlist, every clock gate at zero delay from clock to "
                 "gated clock", [[f.get("instances"), f.get("gates")] for f in facts],
                 [[f.get("in SDF"), f.get("zeroed")] for f in facts],
                 f"{sum(f.get('instances', 0) for f in facts)} cells, "
                 f"{sum(f.get('gates', 0) for f in facts)} clock gates")


def check_scripts(report, run, facts):
    body = ["report_checks -path_delay max -digits 4", "report_checks -path_delay min -digits 4",
            "report_worst_slack -max -digits 4", "report_worst_slack -min -digits 4",
            "report_check_types -max_slew -max_capacitance -violators", "report_net -digits 5 clk"]
    lines_, differ = 0, 0
    for design, d in DESIGNS.items():
        for kind, library in (("timing", C.TYPICAL), ("timing_slow", C.SLOW_CORNER)):
            text = run.text(f"{SCRIPTS}/{kind}_{slug(design)}.tcl")
            text = re.sub(r"^set ins (\[.*\])\n", "", text, flags=re.M).replace(
                "$ins", "[delete_from_list [all_inputs] [get_ports clk]]")
            theirs = [l for l in C.script_lines(text) if not l.startswith("write_sdf")]
            wanted = C.sta_head(library, d.netlist, d.top, CLOCK_NS) + C.ports_at_the_edge() + body
            lines_, differ = lines_ + len(wanted), differ + int(theirs != wanted)
            differ += int(("write_sdf" in text) != (kind == "timing"))
    report.count("timing scripts: library of the corner, 10 ns, every port at the clock edge, "
                 "inv_2 at the inputs, 17.6 fF at the outputs; delays at the typical corner",
                 lines_, differ)
    lines_, differ = 0, 0
    for sim in facts["windows"]:
        if sim.power:
            theirs = C.script_lines(run.text(sim.script))
            wanted = C.sta_head(C.TYPICAL, sim.d.netlist, sim.d.top, CLOCK_NS)
            read = [l for l in theirs if l.startswith(f"read_vcd -scope {sim.bench}/DUT ")
                    and l.endswith(f"/{sim.name}.vcd")]
            lines_ += len(wanted) + 2
            differ += int(theirs != wanted + read + ["report_power -digits 6"] or len(read) != 1)
    report.count("power scripts: library, netlist, clock of 10 ns, the activity of the window",
                 lines_, differ)
    lines_, differ = 0, 0
    for design in NEW:
        wanted = yosys_script(design, f"{OUT}/{slug(design)}_stat.txt", DESIGNS[design].netlist)
        lines_ += len(wanted)
        differ += int(C.script_lines(run.text(f"{SCRIPTS}/{slug(design)}.ys")) != wanted)
    report.count("mapping scripts: the sources of the circuit, the flow of E26", lines_, differ)


# ---- F: energy.csv and my simulations ------------------------------------------------------

GROUPS = ["power_mW", "sequential_mW", "combinational_mW", "clock_mW"]


def check_energy(report, run, facts, state):
    report.say("F. energy.csv from the reports and the lines; my simulations")
    rows = table(run, run.path("energy.csv"))
    sims = [s for s in facts["windows"] if s.power]
    report.equal("energy.csv: every window of the protocol in both simulations, in order",
                 [[s.design, s.simulation, s.label] for s in sims],
                 [[r["design"], r["simulation"], r["window"]] for r in rows])
    by = {(r["design"], r["simulation"], r["window"]): r for r in rows}
    power_mine, power_theirs, frame, energy_mine, energy_theirs, sums = [], [], [], [], [], []
    for sim in sims:
        row = by.get((sim.design, sim.simulation, sim.label), {})
        text = run.text(sim.report)
        power = C.power_of(text)
        parts = C.power_rows(text)
        sums.append(abs(sum(v[3] for g, v in parts.items() if g != "Total") / parts["Total"][3]
                        - 1) if "Total" in parts else np.nan)
        clock = state["clock mW"][sim.design]
        power_mine.append([*power, clock])
        power_theirs.append([number(row.get(g)) for g in GROUPS + ["clock_pin_net_mW"]])
        found, _ = C.lines_of(run.text(saved(run, sim)), {"W": 1})
        cycles = C.first(found["W"])
        wrong = state["lines"][sim.name][0]
        twin = next((s for s in facts["windows"] if s.simulation == RTL and s.design == sim.design
                     and s.k == sim.k), None)
        frame.append([[str(sim.period), str(sim.count), str(cycles), str(wrong),
                       str(state["lines"][twin.name][0]) if twin else ""],
                      [row.get(c) for c in ("period_cycles", "count", "cycles", "mismatches",
                                            "mismatches_rtl")]])
        energy_mine.append([C.energy_of(power[0], clock, cycles),
                            number(row.get("energy_nJ")) / sim.count])
        energy_theirs.append([number(row.get("energy_nJ")), number(row.get("energy_each_nJ"))])
        state["energy"][sim.design, sim.k, sim.simulation] = energy_theirs[-1][1]
    report.close("energy.csv: total, sequential, combinational, clock power of the reports and the "
                 "clock net from the input pin (mW)", power_mine, power_theirs, 0.5e-6 + 1e-9)
    report.close("power reports: the groups add up to the total within 5e-5 of it", sums,
                 np.zeros(len(sums)), 5e-5, f"largest {max(sums):.2e}" if sums else "")
    report.equal("energy.csv: period, number of sub-transforms or transforms, cycles as printed, "
                 "mismatches in the netlist and in RTL as I count them", [f[0] for f in frame],
                 [f[1] for f in frame])
    report.close("energy.csv: energy = (power + clock net) x cycles x 10 ns, and over the number "
                 "of sub-transforms or transforms (nJ)", energy_mine, energy_theirs,
                 [0.5e-4 + 1e-9, 0.5e-5 + 1e-9])
    state["table mismatches"] = sum(r.get(c) not in ("0", "") for r in rows
                                    for c in ("mismatches", "mismatches_rtl"))
    lines_differ, power_mine, power_theirs, energies, theirs, rounding = [], [], [], [], [], []
    for sim in facts["mine"]:
        mine = C.result_lines(mine_text(run, f"sim/{sim.name}/out.txt"))
        if not mine or mine != C.result_lines(run.text(saved(run, sim))):
            lines_differ.append(sim.name)
        if sim.power:
            row = by.get((sim.design, sim.simulation, sim.label), {})
            power = C.power_of(mine_text(run, f"sim/{sim.name}/power.txt"))
            power_mine.append(power)
            power_theirs.append([number(row.get(g)) for g in GROUPS])
            found, _ = C.lines_of("\n".join(mine), {"W": 1})
            energies.append(C.energy_of(power[0], state["clock mW"][sim.design],
                                        C.first(found["W"])) / sim.count)
            theirs.append(number(row.get("energy_each_nJ")))
            # the table divides the energy of the window as it prints it, to 1e-4 nJ
            rounding.append(0.5e-4 / sim.count + 0.5e-5 + 1e-9)
    covered = {(s.design, s.simulation) for s in facts["mine"] if s.power} | {(PAIR, CELL)}
    report.count("my simulations print the lines the run kept, line for line", len(facts["mine"]),
                 len(lines_differ), ", ".join(lines_differ[:3]))
    report.count("my simulations: a window of every circuit in both simulations (the two buffers "
                 "at zero delay)", 2 * len(DESIGNS),
                 sum((d, s) not in covered for d in DESIGNS for s in BOTH),
                 f"{sum(s.power for s in facts['mine'])} of {len(sims)} windows")
    report.close("my power of these windows (total, sequential, combinational, clock) against "
                 "energy.csv (mW)", power_mine, power_theirs, 0.5e-6 + 1e-9)
    report.close("my energy of these windows against energy.csv (nJ)", energies, theirs, rounding)
    state["mine differ"] = len(lines_differ)


# ---- G: cadence.csv and system.csv ---------------------------------------------------------

def cadence_rows(run, state):
    """The time from the first output to the last verdict or recomputation and to the last read of
    a buffer, against the time between two outputs, and the buffers that this takes."""
    slow = dict(state["slow clock"])
    slow.update({r["design"]: number(r["clock_needed_slow_corner_ns"])
                 for r in table(run, E26_1_BUILT)})
    cases = [(a, d, slow[d], N, e26_longest(run, d)) for a in list(ARRAYS)[:3]
             for d in ("checker3", "checker4")]
    # an output of the stage that is rejected is computed again after its verdict
    cases += [(list(ARRAYS)[3], d, max(slow[d], slow[RECOMPUTE]), POINTS,
               max(state["longest"][d], state["longest rejection"][d] + FETCH + AGAIN))
              for d in CHECKS]
    out = []
    for array, name, slow_clock, points, cycles in cases:
        gap = between(run, array)
        for corner, clock in (("typical", float(CLOCK_NS)), ("slow", slow_clock)):
            verdict = clock * (1 + points + cycles)
            read = verdict + clock * points
            out.append([array, f"{gap:.1f}", name, corner, f"{clock:.4f}", f"{clock * points:.0f}",
                        str(cycles), f"{verdict:.0f}", str(bool(verdict <= gap)), f"{read:.0f}",
                        str(math.ceil(read / gap))])
    return out


DIVISION, TRIAL, NONE = "repair by division", "repair of one by trial", "no repair"
WAYS = {DIVISION: (CHECKER3, CHECKER4), TRIAL: (TRIAL3, TRIAL4), NONE: DETECTORS}


def system_rows(run, state):
    """The protection of a transform for every device, calibration and time of E29 (radix 16), in
    six ways: a repair by division, a repair of one by trial and no repair, each with three and
    with four references."""
    e29 = [r for r in table(run, E29) if r["radix"] == "16"]
    cases = list(dict.fromkeys((r["device"], r["calibration"], r["time"]) for r in e29))
    outcome = {(r["device"], r["calibration"], r["time"], r["scheme"][0]):
               [number(r[c]) for c in ("repaired_per_transform", "recomputed_per_transform")]
               for r in e29 if r["scheme"][1:].startswith(" references")}
    e26_1 = {r["simulation"]: number(r["energy_per_transform_nJ"]) for r in table(run, E26_1_ENERGY)
             if r["design"] == "ntt" and r["window"] == "transforms back to back"
             and r["inputs"] == "edge"}
    array = number(per_transform(run)[ARRAYS["stage of 16 points"][0]]["energy_per_transform_nJ"])
    product = next(number(r["energy_pJ"]) for r in table(run, E5_1)
                   if r["unit"] == "modmul_barrett" and r["q"] == str(Q))
    e, blocks = state["energy"], 2 * POINTS
    # a cycle of the recomputation while it waits, from its two windows
    waiting = {s: (e[RECOMPUTE, 1, s] - e[RECOMPUTE, 0, s]) / (STAGE - AGAIN) for s in BOTH}
    out = []
    for case, way, refs in itertools.product(cases, WAYS, (3, 4)):
        design = WAYS[way][refs - 3]
        # what three references repair is one wrong coefficient; what four repair beyond that, two
        one, rejected = outcome[*case, "3"]
        repaired = one
        if design == CHECKER4:
            repaired, rejected = outcome[*case, "4"]
        elif way == NONE:
            # as many as with three references: E29 prints four digits, so the two sums differ
            repaired, one, rejected = 0.0, 0.0, one + rejected
        two = repaired - one
        parts = []
        for s in BOTH:
            clean = e[design, 0, s]
            check = blocks * clean + one * (e[design, 1, s] - clean) + rejected * (
                e[design, 5, s] - clean) + (two * (e[design, 3, s] - clean) if two else 0.0)
            # a buffer whose words take one repair or two costs a little more
            hold = [e[BUFFER, k, s] for k in range(3)]
            buffers = (2 * blocks * hold[0] + one * (hold[1] - hold[0]) + two * (hold[2] - hold[0]))
            again = (rejected * e[RECOMPUTE, 0, s]
                     + (blocks * STAGE - rejected * AGAIN) * waiting[s])
            total = check + buffers + again
            parts.append([check, buffers, again, total, total / array, blocks * e[STAGE_R, 0, s],
                          e26_1[s]])
        out.append(([*case, str(refs), way], [repaired, rejected, blocks, *parts[0], *parts[1],
                                              array], [225.0, 225 * product / 1000]))
    return out


SYSTEM = ["check_nJ", "buffers_nJ", "recomputation_nJ", "protection_nJ", "share_of_array",
          "reduction_nJ", "digital_transform_nJ"]


def check_system(report, run, state):
    report.say("G. cadence.csv and system.csv")
    mine = cadence_rows(run, state)
    rows = table(run, run.path("cadence.csv"))
    report.equal("cadence.csv: begin, outputs, the longest verdict or a rejection with its "
                 "recomputation (8 + 69 cycles), the last read of a buffer, against the time "
                 "between two outputs, and the buffers it takes; both corners", mine,
                 [list(r.values()) for r in rows])
    state["cadence"] = mine
    by = {(r[0], r[2], r[3]): r for r in mine}
    stage = list(ARRAYS)[3]
    late = [d for d in CHECKS if d != CHECKER4 and by[stage, d, "typical"][8] != "True"]
    state["G4"] = not late
    report.count("G4: at the typical corner every check of 16 points but checker4 decides, and "
                 "computes a rejected output again, before the next sub-transform is out",
                 len(CHECKS) - 1, len(late), ", ".join(
                     f"{d.split(',')[0]} {by[stage, d, 'typical'][7]} ns" for d in CHECKS)
                 + f" of {between(run, stage):.0f}")
    mine = system_rows(run, state)
    rows = table(run, run.path("system.csv"))
    report.equal("system.csv: 30 cases of E29, each in six ways", [m[0] for m in mine],
                 [[r[c] for c in ("device", "calibration", "time", "references", "way")]
                  for r in rows])
    numbers = [[number(r[c]) for c in ["repaired", "recomputed", "sub_transforms", *SYSTEM,
                                       *(f"{c}_cell_delays" for c in SYSTEM), "array_nJ"]]
               for r in rows]
    half = 0.5e-3 + 1e-6                                      # printed to 1e-3 nJ, shares to 1e-4
    tolerance = np.tile([1.0, 1.0, 1e-9, *[half] * 4, 0.5e-4 + 1e-6, half, 0.5e-2 + 1e-6,
                         *[half] * 4, 0.5e-4 + 1e-6, half, 0.5e-2 + 1e-6, 1e-9], (len(mine), 1))
    tolerance[:, :2] = [[5e-4 * v + 1e-9 for v in m[1][:2]] for m in mine]   # four digits
    report.close("system.csv: sub-transforms repaired and computed again, checks, buffers, "
                 "recomputations with their waiting cycles, their sum, share of the array, "
                 "reduction, digital transform, in both simulations", [m[1] for m in mine], numbers,
                 tolerance)
    waits = [(state["energy"][RECOMPUTE, 1, s] - state["energy"][RECOMPUTE, 0, s])
             / ((STAGE - AGAIN) * CLOCK_NS) * 1e6 for s in BOTH]
    named = re.search(r"instead of ([\d.]+) / ([\d.]+)\. The protection figures",
                      run.text(PROTOCOL))
    report.close("the power of the waiting recomputation, as the protocol names it (uW)", waits,
                 [float(v) for v in named.groups()] if named else [np.nan] * 2, 0.5e-2 + 1e-9,
                 " / ".join(f"{v:.4f}" for v in waits))
    report.close("system.csv: 225 products by a twiddle factor (E29) at the energy of the "
                 "multiplier of E5.1 (nJ)", [m[2] for m in mine],
                 [[number(r["twiddle_products"]), number(r["twiddles_nJ"])] for r in rows],
                 0.5e-3 + 1e-9)
    products = {r["twiddle_products"] for r in table(run, E29) if r["radix"] == "16"}
    report.equal("E29: 225 products by a twiddle factor in a transform of radix 16", ["225"],
                 sorted(products))


# ---- H: log and gates ----------------------------------------------------------------------

GATES = ["G1", "G2", "G3", "G4", "R0"]


def check_log(report, run, stored, state):
    report.say("H. log and gates")
    text = run.text(log_name(run))
    last = [line for line in text.splitlines() if line.strip()][-1:]
    report.equal("log: ends with done", ["done"], [line.split("] ", 1)[-1] for line in last])
    for kind in ("implementation", "energy", "system", "cadence"):
        logged = [ast.literal_eval(re.sub(r"np\.\w+\(([^()]*)\)", r"\1", entry)) for entry in
                  re.findall(rf"^\[[^\]]*\] {kind} (\{{.*\}})$", text, re.M)]
        rows = table(run, run.path(f"{kind}.csv"))
        shown = [{k: "" if v is None else str(v) for k, v in entry.items()} for entry in logged]
        report.equal(f"{kind}.csv equals its lines in the log",
                     [[e.get(c, "absent") for c in r] for e, r in zip(shown, rows)]
                     if len(shown) == len(rows) else [], [list(r.values()) for r in rows],
                     f"{len(rows)} rows")
    decided = re.findall(r"\] decisions (.+): (\d+) outputs, mismatches (\d+)$", text, re.M)
    each = 2 * sum(n for _, n in SETS) + 2 * sum(min(n, SOME) for _, n in SETS)
    report.equal(f"log: {each} decisions of each check, no mismatch",
                 [[d, str(each), "0"] for d in CHECKS], [list(v) for v in decided])
    logged = {name: value == "PASS" for name, value in
              re.findall(r"^\[[^\]]*\] ((?:G\d|R0)_\w+): (PASS|FAIL)$", text, re.M)}
    gates = stored.get("gates", {})
    mine = {"G1": not any(state["G1"]) and not state["table mismatches"] and not
            state["mine differ"], "G2": not any(state["G2"]) and not state["table mismatches"]
            and not state["mine differ"], "G3": state["G3"], "G4": state["G4"], "R0": state["R0"]}
    names = sorted(set(gates) | set(logged))
    for short in GATES:
        full = [n for n in names if n.startswith(f"{short}_")]
        name = full[0] if len(full) == 1 else short
        report.equal(f"{name}: this check, the log and config.json", [True] * 3,
                     [bool(mine[short]), logged.get(name), gates.get(name)])
    report.equal("log and config.json: these five gates and no other", GATES,
                 [n.split("_")[0] for n in names])
    return mine


# ---- I: Record (R4) ------------------------------------------------------------------------

FIGURE = r"(\d[\d ]*(?:\.\d+)?)"                 # a number, its thousands apart


def small_words(run):
    """The share of the words of the digital transform within 64 of 0 mod q after each of its
    eight stages, for the CBD(2) and the CBD(3) inputs of the run."""
    out = []
    for k in range(len(LAWS)):
        x = vectors(run, f"ntt_{k}_x").reshape(-1, N).copy()
        shares = []
        for s in range(8):
            h = N >> (s + 1)
            a = x.reshape(len(x), -1, 2, h)
            top, low = a[:, :, 0], a[:, :, 1]
            twiddle = np.array([pow(OMEGA, j << s, Q) for j in range(h)])
            x = np.stack([(top + low) % Q, (top - low) * twiddle % Q], axis=2).reshape(len(x), N)
            shares.append(float((np.abs(centred(x)) <= 64).mean()))
        order = [int(f"{i:08b}"[::-1], 2) for i in range(N)]
        y = vectors(run, f"ntt_{k}_x").reshape(-1, N) @ W.T % Q
        if not np.array_equal(x[:, order], y):
            raise AssertionError("my butterflies do not give W x")
        out.append(shares)
    return out


def check_record(report, run, gates, state):
    report.say("I. Record (R4)")
    text = run.text(PROTOCOL)
    record = text.split("## Record", 1)[1] if "## Record" in text else ""
    if f"`{run.name}`" not in record:
        report.count("Record: not written for this run yet, not checked", 0, 0, may_be_empty=True)
        return
    own = re.search(r"^- \*\*R3\*\* and \*\*R4\*\* .*$", record, re.M)
    body = record if not own else record[:own.start()] + " " * len(own[0]) + record[own.end():]
    r = C.Record(report, body)
    e = state["energy"]
    both = lambda d, k: [e[d, k, s] for s in BOTH]
    value = lambda row, c: number(row.get(c))
    built = {row["design"]: row for row in table(run, run.path("implementation.csv"))}
    pair = r"(\d+(?:\.\d+)?) / (\d+(?:\.\d+)?)"
    record_circuits(r, run, gates, state, built, value)
    record_energy(r, run, e, both, pair)
    record_protection(r, run, value, pair)
    record_transform(r, run, e, both, value, pair)
    record_cadence(r, run, state)
    plain = re.sub(r"`[^`]*`", lambda m: " " * len(m[0]), body)
    numbers_ = list(C.NUMBER.finditer(plain))
    left = [plain[max(0, m.start() - 12):m.end() + 8].replace("\n", " ") for m in numbers_
            if not any(a <= m.start() and m.end() <= b for a, b in r.taken)]
    report.count("Record: every number is checked by an item", len(numbers_), len(left),
                 "; ".join(left[:8]))
    says = bool(own) and re.search(r"`independent_check\.txt`\): PASS on every item\.$", own[0])
    report.equal("Record: the line on R3 and R4 says what this check finds", [not report.failed],
                 [bool(says)], f"{len(report.failed)} items before this one fail")


def record_circuits(r, run, gates, state, built, value):
    times = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d):(\d\d):\d\d [A-Z]+\]", run.text(log_name(run)),
                       re.M)
    r.numbers("the run, the first and the last line of its log, the gates",
              r"Run `([^`]+)` \((\d\d):(\d\d) to (\d\d):(\d\d) JST\).*? R0 and G1 to G4 "
              r"(PASS|FAIL)\.",
              [run.name, *map(int, times[0]), *map(int, times[-1]),
               "PASS" if all(gates.values()) else "FAIL"])
    r.sentence("rtl/ keeps the inputs and the lines of RTL and netlists",
               "the inputs of the simulations and the output lines of RTL and netlists in its "
               "`rtl/`",
               any(s.endswith(f"_{RTL}") for s in state["lines"]))
    r.numbers("circuits: the clock", r"\(`implementation\.csv`\) at (\d+) ns, typical corner",
              [CLOCK_NS])
    names = {d: re.sub(r"(16)", r"(\1)", re.escape(d).replace(r"\ ", " ").replace(r"\,", ","))
             for d in NEW}
    names.update({STAGE_R: r"(reduction) \(E26\.1\)", DIGITAL: r"(digital) transform \(E26\)",
                  PAIR: r"(two) buffers", SUBTRACT: r"subtraction of (two) passes"})
    first_ = {PAIR: "two", SUBTRACT: "two", STAGE_R: "reduction", DIGITAL: "digital"}
    for design, name in names.items():
        row = built.get(design, {})
        area = value(row, "cell_area_um2") if DESIGNS[design].new else "as there"
        r.numbers(f"circuits, {design}",
                  rf"\| {name} \| (\d[\d ]*|as there) \| ([\d.]+) \| ([\d.]+) \| ([\d.]+) \|",
                  [first_.get(design, POINTS), area,
                   *(value(row, c) for c in ("setup_slack_ns", "hold_slack_ns",
                                             "clock_needed_slow_corner_ns"))])
    area = {d: value(built.get(d, {}), "cell_area_um2") for d in NEW}
    digital = next(number(row["cell_area_um2"]) for row in table(run, E26_1_BUILT)
                   if row["design"] == "ntt")
    r.numbers("the areas of a check with a recomputation, and of the digital transform",
              rf"A check and a recomputation unit take {FIGURE} um2 without a repair, {FIGURE} "
              rf"with a repair by trial and {FIGURE} with a repair by division \(four references: "
              rf"{FIGURE}, {FIGURE} and {FIGURE}\), without the two buffers of (\d+) words; the "
              rf"digital transform of (\d+) points takes {FIGURE} um2 \(E26\)",
              [*(area[d] + area[RECOMPUTE] for d in (DETECTOR3, TRIAL3, CHECKER3, DETECTOR4, TRIAL4,
                                                     CHECKER4)), POINTS, N, digital])
    above = [sum(value(row, f"max_{c}_violations_slow_corner") for row in built.values())
             for c in ("transition", "capacitance")]
    r.numbers("the pins above the limits: none at the typical corner, those at the slow one",
              r"At the typical corner (no) pin is above the limits of the library, at the slow "
              r"corner (\d+) pins are above the limit of the transition and (\d+) above that of "
              r"the load",
              ["no" if not any(value(row, f"max_{c}_violations") for row in built.values()
                               for c in ("transition", "capacitance")) else "a", *above])
    r.numbers("the decisions, their mismatches",
              rf"{FIGURE} outputs in the (four) simulations of the (six) checks, (no) mismatch",
              [state["decisions"], "four", "six", "no" if gates["G1"] else "a"])
    longest = state["longest"]
    r.numbers("the longest verdict of a decision that waits for no other",
              r"the verdict of a decision that waits for no other comes after at most (\d+) and "
              r"(\d+) cycles without a repair \(three and four references\), (\d+) and (\d+) with "
              r"a repair by trial and (\d+) and (\d+) with repairs by division",
              [longest[d] for d in (DETECTOR3, DETECTOR4, TRIAL3, TRIAL4, CHECKER3, CHECKER4)])
    single = {d: state["cycles"][d, "rtl, alone", SETS[1][0]] for d in (TRIAL3, CHECKER3)}
    r.numbers("one wrong coefficient, by trial and by division (three references)",
              r"one wrong coefficient takes (\d+) to (\d+) cycles(?: with three references)?, "
              r"against (\d+) to (\d+) by division, most of them for the inverse",
              [int(f(single[d])) for d in (TRIAL3, CHECKER3) for f in (np.min, np.max)])
    # the inverse as s0^(q-2): 12 squares and a product for each bit set but the first, one more
    # to start; each waits for the one before, five cycles
    products = (Q - 2).bit_length() - 1 + bin(Q - 2).count("1")
    r.sentence("the inverse takes 24 products of five cycles, most of a decision by division",
               "most of them for the inverse",
               products == 24 and 5 * products > single[CHECKER3].max() / 2,
               f"{5 * products} of {single[CHECKER3].min()} to {single[CHECKER3].max()} cycles")
    two = np.concatenate([state["cycles"][CHECKER4, "rtl, alone", SETS[i][0]] for i in (2, 3)])
    r.numbers("two repairs: a search over all places, the same number of cycles for each",
              r"Two repairs take (two) inverses and a search over all (\d+) places",
              ["two" if two.min() == two.max() > 2 * 24 * 5 else "?", POINTS])


def record_energy(r, run, e, both, pair):
    columns = [CHECKER3, TRIAL3, DETECTOR3, CHECKER4, TRIAL4, DETECTOR4]
    r.numbers("the checks of 16 points", r"Energy of one check of (\d+) points", [POINTS])
    for k, kind in enumerate(KINDS):
        r.numbers(f"a check, {kind}", rf"\| {kind} " + rf"\| {pair} " * 6 + r"\|",
                  [v for d in columns for v in both(d, k)])
    more = {(d, s): e[d, 1, s] - e[d, 0, s] for d in columns for s in BOTH}
    r.numbers("what a repair adds with three references, and the recomputation",
              rf"With three references a repair by division takes {pair} nJ more than an output "
              rf"without an error, a repair by trial {pair} nJ, and the recomputation of the whole "
              rf"sub-transform {pair} nJ",
              [*(more[d, s] for d in (CHECKER3, TRIAL3) for s in BOTH), *both(RECOMPUTE, 0)])
    share = {d: max(more[d, s] / e[RECOMPUTE, 0, s] for s in BOTH) for d in columns}
    least = {d: min(more[d, s] / e[RECOMPUTE, 0, s] for s in BOTH) for d in columns}
    r.numbers("at 16 points a repair by division costs more than the recomputation, one by trial "
              "less than a third of it, with three and with four references",
              r"So at (\d+) points a repair by division costs more than the recomputation it "
              r"saves, a repair by trial less than a (third) of it, with three and with four "
              r"references",
              [POINTS, "third" if min(least[CHECKER3], least[CHECKER4]) > 1
               and max(share[TRIAL3], share[TRIAL4]) < 1 / 3 else
               f"{max(share[TRIAL3], share[TRIAL4]):.3f}"])
    big = e26_1_energies(run)
    adds = [big[d, s, "one wrong coefficient, slow"] - big[d, s, "no error, slow"]
            for d in ("checker3", "checker4") for s in BOTH]
    digital = [big["ntt", s, C.BACK_TO_BACK] for s in BOTH]
    r.numbers("a repair and the digital transform at 256 points (E26.1)",
              rf"With (\d+) points it is the other way round: E26\.1 gives {pair} nJ more for a "
              rf"repair with three references, {pair} nJ for one with four, and {pair} nJ for the "
              rf"digital transform",
              [N if max(adds) < min(digital) else np.nan, *adds, *digital])
    others = [("recomputation", r"(\d+) points", [POINTS], RECOMPUTE, 0),
              ("recomputation", r"(\d+) points, one every (\d+) cycles", [POINTS, STAGE], RECOMPUTE,
               1),
              ("buffer", r"(\d+) words", [POINTS], BUFFER, 0),
              ("buffer", r"(\d+) words, (one) repair", [POINTS, "one"], BUFFER, 1),
              ("buffer", r"(\d+) words, (two) repairs", [POINTS, "two"], BUFFER, 2),
              ("reduction of a stage output", r"(\d+) outputs", [POINTS], STAGE_R, 0),
              ("two buffers", r"(\d+) words, every (672) cycles", [N, 672], PAIR, 0),
              ("two buffers", r"the same with (two) repairs", ["two"], PAIR, 1),
              ("two buffers", r"(\d+) words, every (720) cycles", [N, 720], PAIR, 2),
              ("subtraction of two passes", r"(\d+) outputs of (two) passes", [N, "two"], SUBTRACT,
               0),
              ("reduction of two passes", r"(\d) x (\d+) outputs", [2, N], PASSES_R, 0),
              ("digital transform", r"CBD\((2)\) inputs", [2], DIGITAL, 0),
              ("digital transform", r"CBD\((3)\) inputs", [3], DIGITAL, 1)]
    for name, window, first_, design, k in others:
        r.numbers(f"the other circuits, {design}, window {k}",
                  rf"\| {name} \| {window} \| {pair} \|", [*first_, *both(design, k)])


def e26_1_energies(run):
    """Energy per transform of E26.1 with the inputs at the edge, 1 ns and 0.35 ns after it."""
    return {(row["design"], row["simulation"], row["window"]): number(
        row["energy_per_transform_nJ"]) for row in table(run, E26_1_ENERGY)
        if row["inputs"] == "edge" and row["input_delay_ns"] in ("1.0", "0.35")}


def record_protection(r, run, value, pair):
    rows = table(run, run.path("system.csv"))
    ways = [(way, refs) for way in WAYS for refs in "34"]
    costs, wrong = {}, {}
    for row in rows:
        case = row["device"], row["calibration"], row["time"]
        costs.setdefault(case, {})[row["way"], row["references"]] = [
            value(row, "protection_nJ"), value(row, "protection_nJ_cell_delays")]
        if (row["way"], row["references"]) == (DIVISION, "3"):
            wrong[case] = value(row, "repaired") + value(row, "recomputed")
    r.numbers("the head of the table: the sub-transforms, and three and four references",
              r"wrong sub-transforms of (\d+) \| division, (3) \| division, (4) \| trial, (3) \| "
              r"trial, (4) \| no repair, (3) \| no repair, (4) \|", [2 * POINTS, *(3, 4) * 3])
    listed = []
    for case in costs:
        device, calibration, time = case
        kept = calibration.replace("two-point, ", "")
        shown = re.sub(r"\d+", lambda m: f"({m[0]})", TIMES[time])
        pattern = (rf"\| {device}, {kept} \| {shown} \| ([\d.]+) " + rf"\| {pair} " * 6 + r"\|")
        if re.search(pattern, r.text):
            listed.append(case)
            r.numbers(f"the protection, {device}, {kept}, {TIMES[time]}", pattern,
                      [*map(int, re.findall(r"\d+", TIMES[time])), wrong[case],
                       *(v for way in ways for v in costs[case][way])])
    rest = [c for c in costs if c not in listed]
    r.numbers("the cases that are not in the table",
              r"In the other (\d+) cases of E29 at least ([\d.]+) of the (\d+) sub-transforms are "
              r"wrong",
              [len(rest), min((wrong[c] for c in rest), default=np.nan), 2 * POINTS])
    best = [{c: min(ways, key=lambda w: costs[c][w][i]) for c in costs} for i in (0, 1)]
    trial = [c for c in costs if best[0][c] == (TRIAL, "3")]
    none = [c for c in costs if best[0][c] == (NONE, "3")]
    r.numbers("the cheapest way: three references, with a repair by trial or without one",
              r"three references in all (\d+) cases, with a repair by trial in (\d+) of them, "
              r"where ([\d.]+) to ([\d.]+) of the (\d+) sub-transforms are wrong, and without a "
              r"repair in the other (\d+), where nearly none or nearly all are; the (same) with "
              r"both simulations",
              [len(trial) + len(none), len(trial), min(wrong[c] for c in trial),
               max(wrong[c] for c in trial), 2 * POINTS, len(none),
               "same" if best[0] == best[1] else "different"])
    r.sentence("without a repair where nearly none or nearly all are wrong",
               "where nearly none or nearly all are",
               not any(min(wrong[d] for d in trial) <= wrong[c] <= max(wrong[d] for d in trial)
                       for c in none), "wrong of 32: " + ", ".join(
                       f"{v:.4g}" for v in sorted(wrong[c] for c in none)))
    saves = [max(costs[c][NONE, "3"][i] - costs[c][TRIAL, "3"][i] for c in costs) for i in (0, 1)]
    r.numbers("what the repair by trial saves at most",
              rf"The repair saves at most {pair} nJ of a transform", saves)
    spread = lambda way, i: [f(costs[c][way][i] for c in costs) for f in (min, max)]
    array = value(per_transform(run)[ARRAYS["stage of 16 points"][0]], "energy_per_transform_nJ")
    r.numbers("over all cases, three references: by trial, without a repair, by division",
              r"Over all cases the protection with three references takes ([\d.]+) to ([\d.]+) nJ "
              r"\(([\d.]+) to ([\d.]+)\) with a repair by trial, ([\d.]+) to ([\d.]+) nJ "
              r"\(([\d.]+) to ([\d.]+)\) without one and ([\d.]+) to ([\d.]+) nJ \(([\d.]+) to "
              r"([\d.]+)\) with a division, on ([\d.]+) nJ of the array",
              [*(v for way in (TRIAL, NONE, DIVISION) for i in (0, 1)
                 for v in spread((way, "3"), i)), array])
    gap = [[f(costs[c][TRIAL, "4"][i] - costs[c][TRIAL, "3"][i] for c in costs)
            for f in (min, max)] for i in (0, 1)]
    r.numbers("what four references cost more than three with a repair by trial",
              r"with a repair by trial four references take ([\d.]+) to ([\d.]+) nJ \(([\d.]+) to "
              r"([\d.]+) nJ\) more than three", [*gap[0], *gap[1]])
    e29 = {refs: sum(int(row["wrong_repairs"]) for row in table(run, E29)
                     if row["scheme"].startswith(f"{refs} references")) for refs in (3, 4)}
    r.numbers("the wrong repairs of E29",
              r"Three references make wrong repairs, (\d+) in E29, four (none)\.",
              [e29[3], "none" if e29[4] == 0 else "some"])
    # the ways that never repaired wrongly: without a repair, and with four references
    right = [w for w in ways if w[0] == NONE or w[1] == "4"]
    safe = [{c: min(right, key=lambda w: costs[c][w][i]) for c in costs} for i in (0, 1)]
    count = lambda i, way: sum(b == way for b in safe[i].values())
    r.numbers("without a wrong repair: no repair with three references, or a trial with four",
              r"Without a wrong repair the cheapest way is no repair with three references in "
              r"(\d+) \((\d+)\) of the (\d+) cases and a repair by trial with four in (\d+) "
              r"\((\d+)\)",
              [count(0, (NONE, "3")), count(1, (NONE, "3")), len(costs), count(0, (TRIAL, "4")),
               count(1, (TRIAL, "4"))])
    extra = [[costs[c][safe[i][c]][i] - costs[c][TRIAL, "3"][i] for c in trial] for i in (0, 1)]
    r.numbers("what doing without the wrong repairs costs where a trial with three is the cheapest",
              r"where the repair by trial with three references is the cheapest, doing without its "
              r"wrong repairs costs ([\d.]+) to ([\d.]+) nJ \(([\d.]+) to ([\d.]+) nJ\)",
              [f(v) for v in extra for f in (min, max)])


def record_transform(r, run, e, both, value, pair):
    rows = table(run, run.path("system.csv"))
    case = per_transform(run)[ARRAYS["stage of 16 points"][0]]
    array = value(case, "energy_per_transform_nJ")
    big = e26_1_energies(run)
    digital = [big["ntt", s, C.BACK_TO_BACK] for s in BOTH]
    r.numbers("the whole transform in stages: its parts, the digital transform, the array over it",
              rf"the array ([\d.]+) nJ, the reduction of its outputs {pair} nJ, the (\d+) products "
              rf"by a twiddle factor ([\d.]+) nJ, and the protection above\. The digital transform "
              rf"of (\d+) points takes {pair} nJ and {FIGURE} ns, the array alone {pair} times "
              rf"that energy, and {FIGURE} ns",
              [array, *(2 * POINTS * v for v in both(STAGE_R, 0)),
               value(rows[0], "twiddle_products"), value(rows[0], "twiddles_nJ"), N, *digital,
               1286 * CLOCK_NS, *(array / v for v in digital),
               value(case, "time_per_transform_ns")])
    if "from its first input to its last output" in r.text:
        r.numbers("the time of one transform through both stages (E10.1)",
                  rf"\({FIGURE} ns from its first input to its last output\)",
                  [value(case, "latency_of_a_transform_ns")])
    r.sentence("the stages save neither energy nor time against the digital transform",
               "the transform in stages saves neither energy nor time",
               array > max(digital) and value(case, "time_per_transform_ns") > 1286 * CLOCK_NS)
    models = re.search(r"NeuroSim's model of \d+ nm at ([\d.]+) V, the circuits here from the "
                       r"library at ([\d.]+) V", run.text(C.PROTOCOL))
    low, high = (float(v) for v in models.groups()) if models else (np.nan, np.nan)
    scale = (high / low) ** 2
    layout = next(row for row in table(run, E10_1_ARRAYS)
                  if row["case"] == ARRAYS["stage of 16 points"][0])
    devices = run.text(DEVICES)
    reads = sorted({int(v) for v in re.findall(r'DeviceModel\("\w+", [\d.]+, [\d.]+, (\d+)e-9',
                                               devices)})
    ohms = [1e3 / float(v) for v in re.findall(r'DeviceModel\("\w+", ([\d.]+),', devices)]
    periphery = value(case, "accumulation_per_transform_nJ") + value(case,
                                                                     "other_per_transform_nJ")
    r.numbers("why the energy of the array is low: its conversions and its supply",
              r"([\d.]+) nJ is a low value: its conversions take about (\d+) ns, while the "
              r"verdicts of E29 hold for the read times of E25 \((\d+) and (\d+) ns\), and its "
              r"logic runs at ([\d.]+) V; at the ([\d.]+) V of the circuits here its accumulation "
              r"and other periphery would take ([\d.]+) times as much and the array at least (\d+) "
              r"nJ",
              [array, value(layout, "clock_ns"), *reads, low, high, scale,
               value(case, "adc_per_transform_nJ") + scale * periphery])
    r.numbers("the cells of the array: the least resistance of the three devices",
              r"Its cells have (\d+) kohm, the least of the three devices of E29",
              [value(layout, "r_on_ohm") / 1000 if len(ohms) == 3 and
               abs(min(ohms) - value(layout, "r_on_ohm") / 1000) < 0.01 else np.nan])
    split = value(per_transform(run)[ARRAYS["sign split, CBD(2)"][0]], "energy_per_transform_nJ")
    sums = [split + e[PASSES_R, 0, s] + e[SUBTRACT, 0, s] + e[PAIR, 2, s]
            + big["checker4", s, "no error, slow"] for s in BOTH]
    small = both(DIGITAL, 0)
    r.numbers("small signed inputs: one array with a sign split against the digital transform",
              rf"\(CBD\((\d)\), the (two) passes of a sign split on one array of (\d+) rows\): "
              rf"array ([\d.]+) nJ \(E10\.1\), reduction, subtraction, two buffers and the check "
              rf"of four references without an error \(E26\.1\) together {pair} nJ, against {pair} "
              rf"nJ of the digital transform with the same inputs: {pair} times as much, the array "
              rf"alone {pair}",
              [2, "two", N, split, *sums, *small, *(a / b for a, b in zip(sums, small)),
               *(split / b for b in small)])
    r.numbers("small inputs change the digital transform little",
              r"Small inputs change the digital transform little \(([\d.]+) against ([\d.]+) nJ\)",
              [small[0], digital[0]])
    shares = small_words(run)
    r.sentence("a stage multiplies half of the words by a twiddle factor and spreads them",
               "each of its stages multiplies half of its words by a twiddle factor, which spreads "
               "them over all residues", all(b < a for s in shares for a, b in zip(s[:5], s[1:5]))
               and max(s[4] for s in shares) < 0.1,
               "words within 64 of 0 after stages 1 to 8, CBD(2): "
               + ", ".join(f"{100 * v:.0f} %" for v in shares[0])
               + f"; uniform {100 * 129 / Q:.1f} %")
    leaks = {row["case"]: value(row, "leakage_over_latency_nJ") for row in table(run, E10_1_ARRAYS)}
    lost = leaks[ARRAYS["sign split, CBD(2)"][0]]
    r.numbers("not counted: the leakage of the arrays (E10.1), and the sign split with it",
              rf"\(([\d.]+) nJ a transform in stages; ([\d.]+) nJ for the sign split, with which "
              rf"it takes {pair} times the digital transform\)",
              [2 * POINTS * leaks[ARRAYS["stage of 16 points"][0]], lost,
               *((a + lost) / b for a, b in zip(sums, small))])
    held = next(v for (d, s, _), v in big.items() if d == "buffer" and s == ZERO)
    windows = [C.first(C.lines_of(run.text(run.path(f"rtl/{slug(PAIR)}_{k}_{RTL}.txt")),
                                  {"W": 1})[0]["W"]) for k in (0, 1, 2)]
    r.numbers("not counted: a buffer between the stages (E26.1); the windows of the two buffers",
              r"the (\d+) words of registers between the (two) stages \(one buffer of (\d+) words "
              r"takes ([\d.]+) nJ a transform in E26\.1\)",
              [N, "two", N, held])
    r.numbers("the windows of the two buffers, their transforms and cycles",
              r"The windows of the two buffers hold (\d+) transforms and their start and end "
              r"\((\d+) and (\d+) cycles\)", [4, (windows[0], windows[1]), windows[2]])


def record_cadence(r, run, state):
    mine = state["cadence"]
    for row in mine:
        array, gap, design, corner, _, _, _, verdict, in_time, read, buffers = row
        name = design.replace(", 16 points", "")
        shown = re.sub(r"(\d+)", r"(\1)", re.escape(array).replace(r"\ ", " ").replace(r"\,", ","))
        r.numbers(f"cadence, {array}, {name}, {corner}",
                  rf"\| {shown} \| ([\d.]+) \| {name} \| {corner} \| (\d+) \| (yes|no) \| (\d+) \| "
                  rf"(\d+) \|",
                  [*map(int, re.findall(r"\d+", array)), float(gap), int(verdict),
                   "yes" if in_time == "True" else "no", int(read), int(buffers)])
    stage = list(ARRAYS)[3]
    need = {(row[0], row[2], row[3]): int(row[10]) for row in mine}
    in_time = {(row[0], row[2], row[3]): row[8] == "True" for row in mine}
    big = ("checker3", "checker4")
    r.sentence("typical corner: one buffer for one array, two with the copies and the sign split",
               "At the typical corner one buffer is enough for one array; with the copies and with "
               "the sign split two are needed.",
               all(need["one copy", d, "typical"] == 1 for d in big)
               and all(need[a, d, "typical"] == 2 for a in ("copies", "sign split, CBD(2)")
                       for d in big))
    slow = [need[a, d, "slow"] for a in list(ARRAYS)[:3] for d in big]
    r.numbers("slow corner: no verdict of 256 points in time, two or three buffers",
              r"At the slow corner the verdict of (\d+) points comes after the next transform is "
              r"out even with one array, and (two) or (three) buffers are needed",
              [np.nan if any(in_time[a, d, "slow"] for a in list(ARRAYS)[:3] for d in big) else N,
               "two" if min(slow) == 2 else "?", "three" if max(slow) == 3 else "?"])
    kept = [need[stage, d, c] for d in (*DETECTORS, TRIAL3, TRIAL4) for c in ("typical", "slow")]
    r.numbers("the stage: one buffer without a repair and with a repair by trial, at both corners",
              r"In a stage, one buffer of (\d+) words is enough at both corners without a repair "
              r"and with a repair by trial, the recomputation included",
              [POINTS if set(kept) == {1} else np.nan])
    r.sentence("a repair by division with three references needs two buffers at the slow corner",
               "A repair by division with three references needs two at the slow corner;",
               need[stage, CHECKER3, "typical"] == 1 and need[stage, CHECKER3, "slow"] == 2)
    r.sentence("with four references two at the typical and three at the slow corner",
               "with four references it needs two at the typical corner and three at the slow one:",
               need[stage, CHECKER4, "typical"] == 2 and need[stage, CHECKER4, "slow"] == 3)
    r.numbers("four references with a repair by division: a rejected pair and its recomputation",
              r"the verdict and the recomputation of a rejected pair take (\d+) ns already at the "
              r"typical corner, longer than the (\d+) ns between two sub-transforms",
              [CLOCK_NS * (1 + POINTS + int(state["rejections"][
                  CHECKER4, "rtl, alone", "two wrong coefficients of any value"].max()) + FETCH
                  + AGAIN), between(run, stage)])


# ---- the whole check and planted errors ----------------------------------------------------

def check(run, facts, quiet=False):
    report = C.Report(quiet)
    report.say(f"E26.2 independent check of {run.name}")
    expected = expected_files(run, facts)
    missing = [p for p in expected if not run.exists(p)]
    report.count("files of the run, its scripts, netlists and reports, and the tables it reads",
                 len(expected), len(missing), ", ".join(missing[:3]))
    if missing:
        return report
    stored = json.loads(run.text(run.path("config.json")))
    state = {"G1": [], "G2": [], "lines": {}, "cycles": {}, "rejections": {}, "clock mW": {},
             "slow clock": {}, "energy": {}}
    state["R0"] = check_plan(report, run, stored)
    check_vectors(report, run, facts)
    check_lines(report, run, facts, state)
    check_decisions(report, run, facts, state)
    check_implementation(report, run, state)
    check_scripts(report, run, facts)
    check_energy(report, run, facts, state)
    check_system(report, run, state)
    gates = check_log(report, run, stored, state)
    check_record(report, run, gates, state)
    return report


def plant_cell(column, change, **where):
    """One cell of a table: the first row in which the named columns have these values."""
    def plant(text):
        def edit(rows):
            head = rows[0]
            k = next(i for i, row in enumerate(rows) if i and all(
                row[head.index(c)] == v for c, v in where.items()))
            c = head.index(column)
            old, rows[k][c] = rows[k][c], change(rows[k][c])
            return f"row {k}, {column}: {old} made {rows[k][c]}"
        return C.rewrite_csv(text, edit)
    return plant


def more(delta, decimals):
    return lambda text: f"{float(text) + delta:.{decimals}f}"


def plant_word(line, digits=4):
    """One residue of a file of hex words, one more."""
    def plant(text):
        lines = text.split("\n")
        old = int(lines[line], 16)
        lines[line] = f"{(old + 1) % Q:0{digits}x}"
        return "\n".join(lines), f"line {line + 1}: {old} made {(old + 1) % Q}"
    return plant


def plant_coordinate(line, field):
    """A coordinate of the first verdict of a kind that a check printed, the next one."""
    def plant(text):
        lines = text.split("\n")
        k = next(i for i, l in enumerate(lines) if re.match(line, l))
        fields = lines[k].split()
        fields[field], old = str((int(fields[field]) + 1) % POINTS), fields[field]
        lines[k] = " ".join(fields)
        return "\n".join(lines), f"decision {fields[1]}: coordinate {old} made {fields[field]}"
    return plant


def plant_text(old, new_):
    def plant(text):
        at = text.index(old)
        return text[:at] + new_ + text[at + len(old):], f"{old} made {new_}"
    return plant


def plants(run, facts):
    window = next(s for s in facts["windows"] if s.design == RECOMPUTE and s.k == 1
                  and s.simulation == CELL)
    streams = {s.design: s for s in facts["streams"] if s.simulation == CELL}
    return [("a power of energy.csv", run.path("energy.csv"),
             plant_cell("power_mW", more(1e-5, 6), design=DETECTOR3, simulation=CELL)),
            ("a slack of implementation.csv", run.path("implementation.csv"),
             plant_cell("hold_slack_ns", more(1e-4, 4), design=PAIR)),
            ("a longest rejection of decisions.csv", run.path("decisions.csv"),
             plant_cell("cycles_to_rejection_max", more(1, 0), design=TRIAL4,
                        simulation="rtl, alone", errors="syndromes of one error at no place")),
            ("a protection of system.csv", run.path("system.csv"),
             plant_cell("protection_nJ", more(0.002, 3), device="pcmlike", references="4",
                        way=TRIAL)),
            ("a verdict of cadence.csv", run.path("cadence.csv"),
             plant_cell("longest_verdict_ns", more(10, 0), design=CHECKER3, corner="slow")),
            ("a number of buffers of cadence.csv", run.path("cadence.csv"),
             plant_cell("buffers_needed", more(-1, 0), design=CHECKER4, corner="slow")),
            ("a coefficient of a window", run.path("rtl/window_4_3_y.hex"), plant_word(70)),
            ("a repair of a buffer", run.path("rtl/buffer_16_2_f.hex"), C.plant_repair),
            ("an output of the second pass", run.path("rtl/split_m.hex"), plant_word(900)),
            ("a constant of the search", "rtl/E26.2/tab_g16.hex", plant_word(5)),
            ("a coordinate that checker4 printed", saved(run, streams[CHECKER4]),
             plant_coordinate(r"C \d+ 1 2 ", 4)),
            ("a coordinate that trial4 printed", saved(run, streams[TRIAL4]),
             plant_coordinate(r"C \d+ 1 ", 3)),
            ("a power report", window.report, C.plant_report),
            ("a gate of a netlist", DESIGNS[CHECKER3].netlist,
             plant_text("sky130_fd_sc_hd__xor2_1 ", "sky130_fd_sc_hd__or2_1 ")),
            ("a number of the Record", PROTOCOL,
             plant_text("saves at most 11.8 / 12.9 nJ", "saves at most 11.9 / 12.9 nJ"))]


def selftest(report, run, facts, before, work):
    report.say("P. planted errors, one at a time, in copies in the work folder")
    for k, (what, path, change) in enumerate(plants(run, facts)):
        copy, note = run.planted(path, change, k)
        failed = [t for t in check(copy, facts, quiet=True).failed if t not in before]
        report.count(f"planted {what} ({note}): caught", 1, int(not failed),
                     f"by {len(failed)} items: " + "; ".join(t[:60] for t in failed[:3]))
        if path == DESIGNS[CHECKER3].netlist:
            # the same netlist in my simulation of the window with one wrong coefficient
            d, name = DESIGNS[CHECKER3], "planted gate"
            DESIGNS[name] = Design(d.top, str(copy.copies[path]), d.bench, d.sources, d.points,
                                   d.refs)
            window = next(s for s in facts["windows"] if s.design == CHECKER3 and s.k == 1
                          and s.simulation == ZERO)
            sim = Sim(name, "window", ZERO, window.args, window.cases)
            simulate(sim, work, False)
            del DESIGNS[name]
            lines = C.result_lines((work / "sim" / sim.name / "out.txt").read_text())
            theirs = C.result_lines(run.text(saved(run, window)))
            report.count("the same gate in my simulation of the window with one wrong coefficient: "
                         "caught", 1, int(lines == theirs),
                         f"{sum(a != b for a, b in zip(lines, theirs))} of {len(theirs)} lines "
                         f"differ")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="results/E26.2/<run>")
    parser.add_argument("--work", required=True, help="folder for builds, delays and activity")
    parser.add_argument("--all", action="store_true",
                        help="simulate also the windows that I leave out by default")
    parser.add_argument("--reuse", action="store_true",
                        help="take what is in the work folder where its inputs are the same")
    parser.add_argument("--selftest", action="store_true",
                        help="plant one error at a time in copies; each must be caught")
    arguments = parser.parse_args()
    folder, work = Path(arguments.run).resolve(), Path(arguments.work).resolve()
    os.chdir(ROOT)
    folder = Path(os.path.relpath(folder))
    target = folder / "independent_check.txt"
    run = C.Run(folder, work)
    facts = prepare(run, work, arguments.all, arguments.reuse)
    report = check(run, facts)
    if arguments.selftest:
        selftest(report, run, facts, set(report.failed), work)
    report.total()
    target.write_text("\n".join(report.lines) + "\n")
    sys.exit(0 if report.passed else 1)


if __name__ == "__main__":
    main()
