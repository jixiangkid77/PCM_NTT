"""Independent check of E26.1, from its protocol and the outputs of a run.

The run keeps the output lines of every simulation in its rtl/. I compare all of them with the
model: the verdicts that E26 printed for its windows, W x mod q for the digital transform and the
reduction (whose inputs I also recover as integer products W x), the written outputs less their
repairs for the buffer; and I compare the lines of each window across its simulations. I simulate
again myself the two new blocks on every window and test, and windows of each design of E26, in
each of their simulations: zero delay with the testbenches of E26, zero delay with the inputs at
the edge, and cell delays with an SDF that I write with OpenSTA and give to Icarus as the protocol
says; my lines must be the run's and my power from OpenSTA its energy.csv. Every table is then
formed again from the reports in synth/E26.1/out/, the tables of E26 and E10.1 and the log, and
every number of the Record is traced. No code of the experiment is imported; the windows of E26
and their vectors come from experiments/E26/E26_hardware.py, its decoder from the independent check
of E26. With --selftest I plant one error at a time in copies (in the work folder) and each must
be caught.

    python3 -B experiments/E26.1/independent/e26_1_check.py --run results/E26.1/<run> \\
        --work <folder for builds and activity files> [--windows ...] [--jobs 2] [--reuse]
        [--selftest]
"""
import argparse
import ast
import csv
import hashlib
import importlib.util
import io
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
PROTOCOL = "experiments/E26.1/E26_1_protocol.md"
PLAN = "experiments/E26.1/E26_1_config.py"
E26_RUN = "results/E26/20261225_1425"
E26_HARDWARE = "experiments/E26/E26_hardware.py"
E26_CHECK = "experiments/E26/independent/e26_check.py"
E10_1 = "results/E10.1/20261226_0226/per_transform.csv"
ARRAY_CASE = "7681, residue"
OUT = "synth/E26.1/out"
SCRIPTS = "synth/E26.1"
TYPICAL = "synth/sky130_fd_sc_hd__tt_025C_1v80.lib"      # 25 C, 1.80 V
SLOW_CORNER = "synth/sky130_fd_sc_hd__ss_100C_1v60.lib"  # ss, 100 C, 1.60 V
MAPPING = "build/E26/sky130_fd_sc_hd__tt_025C_1v80_mapping.lib"
CONSTRAINTS = "synth/E26/abc_constraints.txt"
PRIMITIVES, CELL_MODELS = "synth/cells/primitives.v", "synth/cells/sky130_fd_sc_hd.v"
ANNOTATE = "tb/E26.1/sdf_annotate.v"

N, Q, OMEGA = 256, 7681, 5685
CLOCK_NS, VDD = 10, 1.8
DRIVE, LOAD = "sky130_fd_sc_hd__inv_2", 0.0176
GATE = "sky130_fd_sc_hd__dlclkp_1"
PERIOD, E26_PERIOD = 1114, 781             # cycles per transform: E10.1, and E10 as E26 took it
GAP = PERIOD - 1 - N                       # the begin, 256 coefficients, 857 idle cycles
E26_DELAY, ZERO_DELAY, CELL_DELAY, SENSITIVITY = 5.0, 1.0, 0.35, [0.1, 0.7]
REDUCE_VALUES, REDUCE_TRANSFORMS, REDUCE_SEED, REDUCE_TESTS = 2048, 8, 2611, 512
BUFFER_TRANSFORMS, BUFFER_SEED, BUFFER_WINDOWS = 8, 2612, 3
SIZE = ["-DQ_MODULUS=7681", "-DQ_WIDTH=13", "-DN_POINTS=256", "-DN_WIDTH=8"]
RTL, ZERO, CELL = "rtl", "zero delay", "cell delays"
E26, EDGE = "E26", "edge"
BACK_TO_BACK = "transforms back to back"
IDLE_CYCLES = 1000

# design: top module, netlist, testbench of E26 (None for the new blocks), testbench with the
# inputs at the edge, number of references
DESIGNS = {
    "checker3": ("checker_top", "synth/E26/out/checker3_gated.v", "tb/E26/tb_stream.v",
                 "tb/E26.1/tb_stream_edge.v", 3),
    "checker4": ("checker4_top", "synth/E26/out/checker4_gated.v", "tb/E26/tb_stream4.v",
                 "tb/E26.1/tb_stream4_edge.v", 4),
    "ntt": ("ntt_top", "synth/E26/out/ntt_gated.v", "tb/E26/tb_ntt.v", "tb/E26.1/tb_ntt_edge.v",
            0),
    "reduce": ("reduce_fold", "synth/E26.1/out/reduce.v", None, "tb/E26.1/tb_reduce.v", 0),
    "buffer": ("output_buffer", "synth/E26.1/out/buffer.v", None, "tb/E26.1/tb_buffer.v", 0),
}
FROM_E26, NEW = ["checker3", "checker4", "ntt"], ["reduce", "buffer"]
SOURCES = {"reduce": ["rtl/E26/clock_gate.v", "rtl/E26.1/reduce_fold.v"],
           "buffer": ["rtl/E26/clock_gate.v", "rtl/E26.1/output_buffer.v"]}
# the windows of E26 I simulate again by default: the window without error at the cadence of the
# array (in its five simulations), an idle one, one with two errors back to back, and the
# transforms back to back (the scale of every share)
DEFAULT_WINDOWS = "checker3:no error, slow;checker3:idle;" \
                  "checker4:two wrong coefficients, values in A, fast;ntt:transforms back to back"


class Report:
    """One line per item: what is compared, how many values, how many differ, PASS or FAIL."""

    def __init__(self, quiet=False):
        self.lines, self.failed, self.passed_items, self.quiet = [], [], 0, quiet

    @property
    def passed(self):
        return not self.failed

    def say(self, line):
        self.lines.append(line)
        if not self.quiet:
            print(line, flush=True)

    def count(self, text, values, differ, detail="", may_be_empty=False):
        good = differ == 0 and (values > 0 or may_be_empty)
        if good:
            self.passed_items += 1
        else:
            self.failed.append(text)
        self.say(f"  {text:<92s} {values:>9d} values, {differ:>7d} differ  "
                 f"{'PASS' if good else 'FAIL'}" + (f"  ({detail})" if detail else ""))
        return good

    def equal(self, text, mine, theirs, detail="", may_be_empty=False):
        values, differ, first_ = difference(mine, theirs)
        self.count(text, values, differ, f"{detail}; {first_}" if detail and first_
                   else detail or first_, may_be_empty)
        return differ

    def close(self, text, mine, theirs, tolerance, detail="", relative=False):
        """Numbers that agree within a tolerance (relative to mine with relative=True)."""
        a, b = np.asarray(mine, dtype=float), np.asarray(theirs, dtype=float)
        if a.shape != b.shape:
            size = max(a.size, b.size, 1)
            self.count(text, size, size, f"shapes {a.shape} and {b.shape}")
            return size
        gap = np.abs(a - b)
        limit = np.broadcast_to(np.asarray(tolerance, dtype=float), gap.shape)
        if relative:
            limit = limit * np.abs(a)
        over = ~(gap <= limit)                                   # NaN fails
        differ = int(np.count_nonzero(over))
        if not detail and gap.size:
            share = gap / np.maximum(np.abs(a), 1e-30)
            if differ:
                at = np.unravel_index(int(np.argmax(np.where(over, share, -1))), gap.shape)
                detail = (f"{differ} beyond the tolerance, largest at {tuple(int(i) for i in at)}:"
                          f" mine {a[at]:.7g}, run {b[at]:.7g}")
            else:
                detail = f"largest deviation {gap.max():.2g}"
        self.count(text, a.size, differ, detail)
        return differ

    def total(self):
        self.say(f"TOTAL  {self.passed_items} PASS, {len(self.failed)} FAIL")


def difference(mine, theirs):
    """Values compared, values that differ, and the first difference."""
    a, b = np.asarray(mine, dtype=object), np.asarray(theirs, dtype=object)
    if a.shape != b.shape:
        size = max(a.size, b.size, 1)
        return size, size, f"shapes {a.shape} and {b.shape}"
    unequal = a != b
    differ = int(np.count_nonzero(unequal))
    if not differ:
        return a.size, 0, ""
    at = tuple(int(i) for i in np.argwhere(unequal)[0])
    return a.size, differ, f"first at {at}: mine {a[at]}, run {b[at]}"


# ---- arithmetic modulo q -------------------------------------------------------------------

POWERS = np.array([pow(OMEGA, t, Q) for t in range(N)], dtype=np.int64)
W = POWERS[np.outer(np.arange(N), np.arange(N)) % N]                  # omega^(jk)
W_INVERSE = (np.array([pow(OMEGA, (N - t) % N, Q) for t in range(N)], dtype=np.int64)
             [np.outer(np.arange(N), np.arange(N)) % N] * pow(N, Q - 2, Q) % Q)


# ---- files ---------------------------------------------------------------------------------

class Run:
    """The files of a run and of my simulations, read once; a planted copy reads one of them from
    a copy in the work folder. Paths are relative to the repository; those of my own simulations
    and timing start with 'work/'."""

    def __init__(self, folder, work):
        self.folder, self.work = Path(folder), Path(work)
        self.name = self.folder.name
        self.texts, self.memo, self.copies = {}, {}, {}

    def path(self, name):
        return (self.folder / name).as_posix()

    def where(self, path):
        if path in self.copies:
            return self.copies[path]
        if path.startswith("work/"):
            return self.work / path[5:]
        return ROOT / path

    def exists(self, path):
        return path in self.texts or self.where(path).is_file()

    def text(self, path):
        if path not in self.texts:
            self.texts[path] = self.where(path).read_text()
        return self.texts[path]

    def parsed(self, path, how, parser):
        if (path, how) not in self.memo:
            self.memo[path, how] = parser(self.text(path))
        return self.memo[path, how]

    def planted(self, path, change, number_):
        """A copy of the run in which one file is read from a changed copy in the work folder."""
        copy = Run(self.folder, self.work)
        copy.texts = {k: v for k, v in self.texts.items() if k != path}
        copy.memo = {k: v for k, v in self.memo.items() if k[0] != path}
        copy.copies = dict(self.copies)
        target = self.work / "planted" / str(number_) / path.replace("work/", "mine/", 1)
        target.parent.mkdir(parents=True, exist_ok=True)
        text, note = change(self.text(path))
        target.write_text(text)
        copy.copies[path] = target
        return copy, note


def table(run, path):
    return list(csv.DictReader(io.StringIO(run.text(path))))


def hex_words(text):
    return np.array([int(word, 16) for word in text.split()], dtype=np.int64)


def words(run, path):
    return run.parsed(path, "hex", hex_words)


def sha256_of(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return np.nan


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str((ROOT / path).parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    return module


# ---- windows, tests and their simulations --------------------------------------------------

def delay_text(d):
    return f"{d:g}"


class Sim:
    """One simulation of a window or a test: the design, the number of the window, its label, the
    simulation (rtl, zero delay, cell delays), the inputs (E26 or edge) and their delay after the
    rising edge."""

    def __init__(self, design, k, label, simulation, inputs, delay, args, cases, idle=False,
                 refs=0, kind=None, cadence=None, test=False):
        self.design, self.k, self.label, self.simulation = design, k, label, simulation
        self.inputs, self.delay, self.args, self.cases = inputs, delay, args, cases
        self.idle, self.refs, self.kind, self.cadence, self.test = idle, refs, kind, cadence, test

    @property
    def tail(self):
        return "E26" if self.inputs == E26 else f"edge_{delay_text(self.delay)}ns"

    @property
    def name(self):
        """As the run names the outputs of a simulation, its report and its script."""
        head = (f"{self.design}_test{'' if self.design == 'reduce' else self.k}" if self.test
                else f"{self.design}_{self.k}")
        return f"{head}_{self.simulation.replace(' ', '_')}_{self.tail}"

    @property
    def report(self):
        return (f"{OUT}/{self.design}_power_{self.k}_{self.simulation.replace(' ', '_')}_"
                f"{self.tail}.txt")

    @property
    def script(self):
        return (f"{SCRIPTS}/power_{self.design}_{self.k}_{self.simulation.replace(' ', '_')}_"
                f"{self.tail}.tcl")

    @property
    def bench(self):
        return DESIGNS[self.design][2 if self.inputs == E26 else 3]

    @property
    def top(self):
        return Path(self.bench).stem


def simulations_of(design, k, label, files, cadence, idle, refs, kind, cases, e26_plan):
    """The simulations of one window: zero delay with the inputs of E26 (designs of E26), zero
    delay with the inputs at the edge, cell delays at 0.35 ns, and for the windows without error
    at the cadence of the array also at 0.1 and 0.7 ns."""
    def driven(inputs):
        if idle:
            return files + [f"+IDLE={IDLE_CYCLES}"]
        if cadence is None:                                   # new blocks, the transform
            return files
        gap = (e26_plan.SLOW[1] if inputs == E26 else GAP) if cadence == "slow" else 0
        return files + ["+P=1", f"+GAP={gap}", "+WINDOW"]
    sims = []
    if DESIGNS[design][2]:
        sims.append(Sim(design, k, label, ZERO, E26, E26_DELAY, driven(E26), cases, idle, refs,
                        kind, cadence))
    delays = [(ZERO, ZERO_DELAY), (CELL, CELL_DELAY)]
    if label == "no error, slow":
        delays += [(CELL, d) for d in SENSITIVITY]
    for simulation, d in delays:
        sims.append(Sim(design, k, label, simulation, EDGE, d, driven(EDGE) + [f"+D={d:g}"],
                        cases, idle, refs, kind, cadence))
    return sims


def all_simulations(run_rtl, labels):
    """Every window of the protocol with its simulations, in the order of energy.csv; and the
    tests of the new blocks."""
    hardware = load_module(E26_HARDWARE, "e26_hardware_for_the_check")
    plan = hardware.C
    names = list(dict.fromkeys(k for kinds in hardware.KINDS.values() for k, _ in kinds))
    windows = {}
    for design, kinds in hardware.KINDS.items():
        refs = DESIGNS[design][4]
        rows, k = [], 0
        for kind, cadences in kinds:
            n = names.index(kind)
            files = [f"+Y={run_rtl}/power_{refs}_{n}_y.hex", f"+X={run_rtl}/power_{refs}_{n}_x.hex"]
            for cadence in cadences:
                rows += simulations_of(design, k, f"{kind}, {cadence}", files, cadence, False, refs,
                                       n, plan.POWER_TRANSFORMS + 2, plan)
                k += 1
        zero = [f"+Y={run_rtl}/power_{refs}_0_y.hex", f"+X={run_rtl}/power_{refs}_0_x.hex"]
        rows += simulations_of(design, k, "idle", zero, None, True, refs, 0,
                               plan.POWER_TRANSFORMS + 2, plan)
        windows[design] = rows
    ntt = [f"+X={run_rtl}/power_ntt_x.hex"]
    windows["ntt"] = (simulations_of("ntt", 0, BACK_TO_BACK, ntt, None, False, 0, None,
                                     plan.NTT_POWER, plan)
                      + simulations_of("ntt", 1, "idle", ntt, None, True, 0, None, plan.NTT_POWER,
                                       plan))
    windows["reduce"] = simulations_of("reduce", 0, labels.get(("reduce", 0), "?"),
                                       [f"+S={run_rtl}/reduce_s.hex"], None, False, 0, None,
                                       REDUCE_VALUES, plan)
    windows["buffer"] = [s for k in range(BUFFER_WINDOWS) for s in simulations_of(
        "buffer", k, labels.get(("buffer", k), "?"),
        [f"+Y={run_rtl}/buffer_y_{k}.hex", f"+F={run_rtl}/buffer_f_{k}.hex"], None, False, 0,
        None, BUFFER_TRANSFORMS, plan)]
    tests = [Sim("reduce", 0, "tests", s, EDGE, d, [f"+S={run_rtl}/reduce_test.hex", f"+D={d:g}"],
                 REDUCE_TESTS, test=True)
             for s, d in ((RTL, ZERO_DELAY), (ZERO, ZERO_DELAY), (CELL, CELL_DELAY))]
    tests += [Sim("buffer", k, labels.get(("buffer", k), "?"), RTL, EDGE, ZERO_DELAY,
                  [f"+Y={run_rtl}/buffer_y_{k}.hex", f"+F={run_rtl}/buffer_f_{k}.hex",
                   f"+D={ZERO_DELAY:g}"], BUFFER_TRANSFORMS, test=True)
              for k in range(BUFFER_WINDOWS)]
    return windows, tests, plan, names


def windows_of(sims):
    """The windows of a list of simulations, in order: (k, label) of the first of each."""
    return list(dict.fromkeys((s.k, s.label) for s in sims))


# ---- my timing, delays of the cells, and simulations ---------------------------------------

def sh(cmd, out=None):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"{' '.join(str(c) for c in cmd[:3])} ... failed\n{p.stdout[-1500:]}\n"
                           f"{p.stderr[-1500:]}")
    if out:
        Path(out).write_text(p.stdout)
    return p.stdout, p.stderr


def sta_head(library, netlist, top, period):
    return [f"read_liberty {library}", f"read_verilog {netlist}", f"link_design {top}",
            f"create_clock -name clk -period {period} [get_ports clk]"]


def ports_at_the_edge():
    ins = "[delete_from_list [all_inputs] [get_ports clk]]"
    return [f"set_input_delay 0 -clock clk {ins}", "set_output_delay 0 -clock clk [all_outputs]",
            f"set_driving_cell -lib_cell {DRIVE} {ins}", f"set_load {LOAD} [all_outputs]"]


def my_timing(design, work):
    """Timing of the netlist as the Flow section states it, at both corners; at the typical corner
    also the delays of every cell (SDF)."""
    top, netlist = DESIGNS[design][:2]
    folder = work / "sta"
    folder.mkdir(parents=True, exist_ok=True)
    body = ["report_worst_slack -max -digits 4", "report_worst_slack -min -digits 4",
            "report_check_types -max_slew -max_capacitance -violators", "report_net -digits 5 clk"]
    for corner, library in (("typical", TYPICAL), ("slow", SLOW_CORNER)):
        lines = sta_head(library, netlist, top, CLOCK_NS) + ports_at_the_edge() + body
        if corner == "typical":
            lines.append(f"write_sdf -digits 4 -no_timestamp -no_version {folder}/{design}.sdf")
        script = folder / f"{design}_{corner}.tcl"
        script.write_text("\n".join(lines) + "\n")
        sh(["sta", "-no_splash", "-exit", str(script)], folder / f"{design}_{corner}.txt")


def strip_timing_checks(text):
    """The timing models without their timing checks; the delayed copies of data and clock that
    the checks would drive are tied to the signals themselves, so the delays stay on the paths."""
    checks = re.compile(r"\$(?:setuphold|width|recrem|setup|hold|recovery|removal|period|skew|"
                        r"nochange)\s*\(.*?\)\s*;", re.S)
    removed = len(checks.findall(text))
    text = checks.sub("", text)
    delayed = re.compile(r"^(\s*)wire\s+(\w+)_delayed\s*;", re.M)
    tied = len(delayed.findall(text))
    text = delayed.sub(lambda w: f"{w[1]}wire {w[2]}_delayed;\n{w[1]}assign {w[2]}_delayed = "
                                 f"{w[2]};", text)
    return text, removed, tied


def icarus_delays(design, work, zero_gates=True):
    """The SDF for the simulation with cell delays: the clock gates from clock to gated clock at
    zero delay (the clock stays ideal) and every triple min::max as min:min:max."""
    sdf = (work / "sta" / f"{design}.sdf").read_text()
    zeroed = gates = 0
    out = []
    for cell in re.split(r"(?=\n \(CELL\n)", sdf):
        if f'(CELLTYPE "{GATE}")' in cell:
            gates += 1
            if zero_gates:
                cell, k = re.subn(r"\(IOPATH CLK GCLK \([^)]*\) \([^)]*\)\)",
                                  "(IOPATH CLK GCLK (0.0000::0.0000) (0.0000::0.0000))", cell)
                zeroed += k
        out.append(cell)
    sdf, triples = re.subn(r"\((-?[\d.]+)::(-?[\d.]+)\)", r"(\1:\1:\2)", "".join(out))
    name = f"{design}_icarus.sdf" if zero_gates else f"{design}_gates_kept.sdf"
    (work / "sdf").mkdir(parents=True, exist_ok=True)
    (work / "sdf" / name).write_text(sdf)
    netlist = (ROOT / DESIGNS[design][1]).read_text()
    instances = re.findall(r"^\s*sky130_fd_sc_hd__\w+\s+(\S+)\s*\(", netlist, re.M)
    return {"gates": gates, "zeroed": zeroed, "triples": triples, "instances": len(instances),
            "cells in SDF": len(re.findall(r"\(CELLTYPE \"sky130", sdf)),
            "left min::max": len(re.findall(r"\(-?[\d.]+::-?[\d.]+\)", sdf)),
            "escaped": sorted(i.lstrip("\\") for i in instances if i.startswith("\\"))}


def power_script(path, sim, vcd):
    top, netlist = DESIGNS[sim.design][:2]
    lines = sta_head(TYPICAL, netlist, top, CLOCK_NS) + [f"read_vcd -scope {sim.top}/DUT {vcd}",
                                                         "report_power -digits 6"]
    path.write_text("\n".join(lines) + "\n")


def result_lines(text):
    """The lines a testbench prints, without the messages of the simulator."""
    return [line for line in text.splitlines()
            if line.strip() and re.match(r"^[A-Z] ", line) and not line.startswith(("SDF", "VCD"))]


def simulate(sim, work, reuse, sdf_name=None, vcd_kept=False):
    """One simulation and, for a netlist, its power with the clock of 10 ns. rtl: the sources of
    the block; zero delay: the functional models with one unit from clock to output; cell delays:
    the timing models with my SDF."""
    design = sim.design
    netlist = DESIGNS[design][1]
    key = sim.name + (f"_{Path(sdf_name).stem}" if sdf_name else "")
    folder = work / "sim" / key
    done = folder / "done.json"
    sdf = work / "sdf" / (sdf_name or f"{design}_icarus.sdf")
    # what the simulation reads: a simulation is taken again only if none of it has changed
    inputs = [ROOT / sim.bench, ROOT / CELL_MODELS, ROOT / ANNOTATE]
    inputs += ([ROOT / s for s in SOURCES[design]] if sim.simulation == RTL else [ROOT / netlist])
    inputs += [ROOT / a.split("=", 1)[1] for a in sim.args if a[1:3] in ("Y=", "X=", "S=", "F=")]
    if sim.simulation == CELL:
        inputs.append(sdf)
    hashes = {p.as_posix().replace(ROOT.as_posix(), "", 1): sha256_of(p) for p in inputs}
    hashes["args"] = " ".join(a.split("/")[-1] for a in sim.args)
    if reuse and done.is_file() and json.loads(done.read_text()).get("inputs") == hashes:
        return key
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    defines = SIZE + [f"-DCASES={sim.cases}", f"-DPERIOD={PERIOD}"]
    vvp, vcd = folder / "sim.vvp", folder / "activity.vcd"
    extra = []
    if sim.simulation == RTL:
        sh(["iverilog", "-g2012", *defines, "-s", sim.top, "-o", str(vvp), *SOURCES[design],
            sim.bench])
    elif sim.simulation == ZERO:
        sh(["iverilog", "-g2012", *defines, "-DFUNCTIONAL", "-DUNIT_DELAY=#1", "-s", sim.top,
            "-o", str(vvp), PRIMITIVES, CELL_MODELS, netlist, sim.bench])
    else:
        sh(["iverilog", "-g2012", "-gspecify", *defines, f"-DTB={sim.top}", "-s", sim.top, "-s",
            "sdf_annotate", "-o", str(vvp), PRIMITIVES, str(work / "cells_timing.v"), netlist,
            sim.bench, ANNOTATE])
        extra = [f"+SDF={sdf}"]
    if sim.simulation != RTL:
        extra.append(f"+VCD={vcd}")
    out, err = sh(["vvp", "-n", str(vvp), *sim.args, *extra])
    (folder / "out.txt").write_text("\n".join(result_lines(out)) + "\n")
    notes = [line for line in out.splitlines() + err.splitlines() if line.startswith("SDF")]
    (folder / "sdf_messages.txt").write_text("\n".join(
        re.sub(r"^SDF (\w+): \S+: ", r"SDF \1: ", line) for line in notes) + "\n")
    if sim.simulation != RTL and not vcd_kept:
        script = folder / "power.tcl"
        power_script(script, sim, vcd)
        sh(["sta", "-no_splash", "-exit", str(script)], folder / "power.txt")
        vcd.unlink()
    vvp.unlink()
    done.write_text(json.dumps({"simulation": sim.name, "inputs": hashes}) + "\n")
    return key


# ---- parsing -------------------------------------------------------------------------------

def power_rows(text):
    """Internal, switching, leakage and total power (W) of each group of a power report."""
    return {g: [float(v) for v in values] for g, *values in re.findall(
        r"^(Sequential|Combinational|Clock|Macro|Pad|Total) +(\S+) +(\S+) +(\S+) +(\S+)", text,
        re.M)}


def power_of(text):
    """Total, sequential, combinational and clock power (mW) of a power report."""
    rows = power_rows(text)
    if "Total" not in rows:
        return [np.nan] * 4
    return [rows[g][3] * 1e3 for g in ("Total", "Sequential", "Combinational", "Clock")]


def worst(text, kind):
    found = re.findall(rf"worst slack {kind} (-?[\d.]+)", text)
    return float(found[-1]) if found else np.nan


def violators(text):
    """Pins over the transition limit and over the capacitance limit (report_check_types)."""
    sections, name = {}, None
    for line in text.splitlines():
        if line in ("max slew", "max capacitance", "max fanout") or line.startswith("Net "):
            name = line
            continue
        if name and re.fullmatch(r"\S+\s+-?[\d.]+\s+-?[\d.]+\s+-?[\d.]+ \(VIOLATED\)", line):
            sections.setdefault(name, []).append(line.split()[0])
    return [len(set(sections.get(n, []))) for n in ("max slew", "max capacitance")]


def clock_net(text):
    """Pin capacitance of the net clk from the input pin (pF, the mean of its rise and fall values)
    and its loads."""
    found = re.search(r"^Net clk$.*?Total capacitance: ([\d.]+)(?:-([\d.]+))?.*?"
                      r"Number of loads: +(\d+)", text, re.M | re.S)
    if not found:
        return np.nan, -1
    low, high = float(found[1]), float(found[2] or found[1])
    return (low + high) / 2, int(found[3])


def stat_area(text):
    found = re.findall(r"Chip area for module .*: ([\d.]+)", text)
    return float(found[-1]) if found else np.nan


def stat_cells(text):
    cells = {c: int(n) for c, n in re.findall(r"^\s+(sky130_fd_sc_hd__\w+)\s+(\d+)$", text, re.M)}
    total = re.findall(r"Number of cells:\s+(\d+)", text)
    return cells, int(total[-1]) if total else -1


def connections(text):
    """Cell and the nets of the pins of every instance of a netlist (net names without spaces)."""
    cells = {}
    for cell, name, body in re.findall(r"^\s*sky130_fd_sc_hd__(\w+)\s+(\S+)\s*\(\n(.*?)\n\s*\);",
                                       text, re.M | re.S):
        pins = {pin: net.replace(" ", "")
                for pin, net in re.findall(r"^\s*\.(\w+)\((.*)\),?\s*$", body, re.M)}
        cells[name.lstrip("\\")] = cell, pins
    return cells


def lines_of(text, shapes):
    """Integer fields of the lines of each leading letter, and the number of unexpected lines."""
    found, strange = {letter: [] for letter in shapes}, 0
    for line in result_lines(text):
        head, *rest = line.split()
        if head in shapes and len(rest) == shapes[head] and all(r.isdigit() for r in rest):
            found[head].append([int(r) for r in rest])
        else:
            strange += 1
    return found, strange


def first(lines):
    """The first field of the first of some lines, or -1."""
    return int(lines[0][0]) if lines and lines[0] else -1


def script_lines(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


# ---- A: files and plan ---------------------------------------------------------------------

def saved(run, sim):
    return run.path(f"rtl/sim_{sim.name}.txt")


def expected_files(run, windows, tests):
    rtl = run.path("rtl")
    files = [run.path(f) for f in ("config.json", "implementation.csv", "energy.csv",
                                   "functional.csv", "comparison.csv")]
    files += [PROTOCOL, PLAN, f"logs/E26.1/E26.1_{run.name}.log", E10_1, f"{E26_RUN}/energy.csv",
              f"{E26_RUN}/implementation.csv", f"{E26_RUN}/config.json", TYPICAL, SLOW_CORNER,
              PRIMITIVES, CELL_MODELS, ANNOTATE, CONSTRAINTS]
    files += [f"{rtl}/reduce_s.hex", f"{rtl}/reduce_test.hex"]
    files += [f"{rtl}/buffer_{v}_{k}.hex" for v in "yf" for k in range(BUFFER_WINDOWS)]
    for design in DESIGNS:
        files += [DESIGNS[design][1], DESIGNS[design][3], f"{OUT}/{design}_timing.txt",
                  f"{OUT}/{design}_timing_slow.txt", f"{SCRIPTS}/timing_{design}.tcl",
                  f"{SCRIPTS}/timing_slow_{design}.tcl"]
        if DESIGNS[design][2]:
            files.append(DESIGNS[design][2])
        for sim in windows[design]:
            files += [sim.report, sim.script, saved(run, sim)]
            if design in FROM_E26:
                files.append(f"{E26_RUN}/rtl/power_{design}_gated_{sim.k}.txt")
    files += [saved(run, sim) for sim in tests]
    for design in NEW:
        files += [f"{OUT}/{design}_stat.txt", f"{SCRIPTS}/{design}.ys", *SOURCES[design]]
    for design in FROM_E26:
        files.append(f"synth/E26/out/{design}_gated_stat.txt")
    return list(dict.fromkeys(files))


def check_plan(report, run, stored, plan_values):
    report.say("A. plan, configuration, sources and the cadence of the array")
    config = stored["config"]
    wanted = {"CLOCK_NS": CLOCK_NS, "PERIOD": PERIOD, "VDD": VDD, "REDUCE_SEED": REDUCE_SEED,
              "REDUCE_VALUES": REDUCE_VALUES, "REDUCE_TESTS": REDUCE_TESTS,
              "BUFFER_SEED": BUFFER_SEED, "BUFFER_TRANSFORMS": BUFFER_TRANSFORMS,
              "EDGE_DELAY_NS": {ZERO: ZERO_DELAY, CELL: CELL_DELAY}, "SENSITIVITY_NS": SENSITIVITY,
              "ARRAY_CASE": ARRAY_CASE, "E10_1_RUN": Path(E10_1).parent.as_posix()}
    report.equal("config.json: clock, cadence, supply, seeds, sizes, delays of the inputs and the "
                 "array of the protocol", [json.dumps(v, sort_keys=True) for v in wanted.values()],
                 [json.dumps(config.get(k), sort_keys=True) for k in wanted])
    designs = {d: [DESIGNS[d][0], DESIGNS[d][1]] for d in FROM_E26}
    report.equal("config.json: the gated builds of E26 and their top modules",
                 [json.dumps(designs[d]) for d in FROM_E26],
                 [json.dumps(config.get("FROM_E26", {}).get(d)) for d in FROM_E26])
    report.equal("config.json: the two new blocks, their top modules and sources",
                 [json.dumps([DESIGNS[d][0], SOURCES[d]]) for d in NEW],
                 [json.dumps(config.get("NEW", {}).get(d)) for d in NEW])
    plan = {k: v for k, v in plan_values.items() if k.isupper()}
    smoke = plan.pop("SMOKE", {})
    if run.name.endswith("_smoke"):
        plan.update(smoke)
    plan = json.loads(json.dumps(plan))
    names = sorted(set(plan) | set(config))
    report.equal("config.json against the plan, every parameter",
                 [json.dumps(plan.get(n)) for n in names],
                 [json.dumps(config.get(n)) for n in names])
    files = stored.get("files", {})
    report.equal("SHA-256 of the sources, testbenches and netlists that the run hashed, as they "
                 "are now", [sha256_of(ROOT / p) for p in files], list(files.values()),
                 f"{len(files)} files")
    needed = list(dict.fromkeys([p for d in FROM_E26 for p in DESIGNS[d][1:4]]
                                + [DESIGNS[d][3] for d in NEW]
                                + [s for d in NEW for s in SOURCES[d]] + [ANNOTATE, E10_1]))
    report.count("the run hashed every netlist of E26, source, testbench and the table of E10.1",
                 len(needed), sum(p not in files for p in needed),
                 ", ".join(p for p in needed if p not in files))
    log = run.text(f"logs/E26.1/E26.1_{run.name}.log")
    last = [line for line in log.splitlines() if line.strip()][-1:]
    report.equal("log: ends with done", ["done"], [l.split("] ", 1)[-1] for l in last])
    # the array of E10.1: its energy and time per transform, and the cadence they give
    array = [r for r in table(run, E10_1) if r["case"] == ARRAY_CASE]
    energy = number(array[0]["energy_per_transform_nJ"]) if array else np.nan
    time = number(array[0]["time_per_transform_ns"]) if array else np.nan
    named = re.search(r"array of E10\.1 run (\S+) \((.+)\): ([\d.]+) nJ and ([\d.]+) ns per "
                      r"transform, (\d+) cycles at (\d+) ns$", log, re.M)
    report.equal("E10.1: one copy of 7681 with residues, its energy and time per transform, as the "
                 "log names them; 1114 cycles of 10 ns = the begin, 256 coefficients and 857 idle",
                 [Path(E10_1).parent.name, ARRAY_CASE, energy, time, PERIOD, CLOCK_NS, 222.28,
                  PERIOD, PERIOD],
                 [*(named.groups()[:2] if named else ["missing"] * 2),
                  *(float(v) for v in (named.groups()[2:4] if named else [np.nan] * 2)),
                  *(int(v) for v in (named.groups()[4:] if named else [-1, -1])), energy,
                  round(time / CLOCK_NS), 1 + N + GAP])


# ---- B: the vectors of the windows of E26 (R0) ---------------------------------------------

def check_vectors_of_e26(report, run, windows):
    report.say("B. vectors of the windows of E26 (R0)")
    rtl = run.path("rtl")
    mine = sorted(p.name for p in (ROOT / rtl).glob("power_*.hex"))
    theirs = sorted(p.name for p in (ROOT / E26_RUN / "rtl").glob("power_*.hex"))
    report.equal("power_*.hex: the names of the run's files are those of E26 run "
                 f"{Path(E26_RUN).name}, 29 of them", [len(theirs), *theirs], [len(mine), *mine])
    differ = sum(not run.exists(f"{E26_RUN}/rtl/{n}")
                 or run.text(f"{rtl}/{n}") != run.text(f"{E26_RUN}/rtl/{n}") for n in mine)
    report.count(f"power_*.hex: contents equal those of E26 run {Path(E26_RUN).name}, byte for "
                 f"byte", len(mine), differ)
    used = {a.split("/")[-1] for d in FROM_E26 for s in windows[d] for a in s.args
            if a[1:3] in ("Y=", "X=")}
    report.count("the windows of E26 take their inputs from these files", len(used),
                 len(used - set(mine)), ", ".join(sorted(used - set(mine))))
    return mine == theirs and len(mine) == 29 and differ == 0 and not used - set(mine)


# ---- C: the vectors and the arithmetic of the new blocks -----------------------------------

def buffer_inputs(run, k):
    return (words(run, run.path(f"rtl/buffer_y_{k}.hex")),
            words(run, run.path(f"rtl/buffer_f_{k}.hex")))


def buffer_model(y, f):
    """Each word read as written, less the first repair that names it: word i - v mod q."""
    y = y.reshape(-1, N).copy()
    f = f.reshape(-1, 2)
    for c in range(len(y)):
        named = set()
        for entry in f[c]:
            if entry >> 23 & 1:
                i, v = entry >> 13 & 255, entry & 8191
                if i not in named:
                    y[c, i] = (y[c, i] - v) % Q
                named.add(i)
    return y


def stage_sums():
    """The largest stage-1 sum of the reduction over all 34-bit inputs (every constant and the
    low 13 bits all set), and the largest folded value t mod 2^13 + 511 (t >> 13) up to it."""
    largest = sum(pow(2, k, Q) for k in range(13, 34)) + 8191
    t = np.arange(largest + 1)
    return largest, int(((t & 8191) + 511 * (t >> 13)).max()), int(largest >> 13)


def check_vectors_of_blocks(report, run):
    report.say("C. vectors of the reduction and the buffer, and the arithmetic of the protocol")
    s = words(run, run.path("rtl/reduce_s.hex"))
    report.equal("reduce_s.hex: 2048 array outputs, 8 transforms of 256", [REDUCE_VALUES],
                 [len(s)])
    report.count("reduce_s.hex: every output below 256 (q - 1)^2 < 2^34", len(s),
                 int(np.count_nonzero((s < 0) | (s >= N * (Q - 1) ** 2))))
    blocks = s[:REDUCE_VALUES].reshape(-1, N) if len(s) == REDUCE_VALUES else np.zeros((0, N), int)
    x = (W_INVERSE @ (blocks.T % Q)) % Q
    report.equal("reduce_s.hex: each transform is the integer sum W x of 256 products of two "
                 "residues, in index order", blocks.T, W @ x)
    seeded = np.random.default_rng(REDUCE_SEED).integers(0, Q, (N, REDUCE_TRANSFORMS))
    report.equal(f"reduce_s.hex: x uniform residues of seed {REDUCE_SEED}", seeded, x)
    tests = words(run, run.path("rtl/reduce_test.hex"))
    top = N * (Q - 1) ** 2
    multiple = (top - 1) // Q * Q
    named = ([1 << b for b in range(34)] + [top, top - 1, 2 ** 34 - 1, 2 ** 33 - 1, 2 ** 32 - 1,
                                            Q, Q - 1, 2 * Q - 1, multiple, multiple - 1, 0])
    present = set(tests.tolist())
    report.equal("reduce_test.hex: 512 inputs of 34 bits, the 45 named ones among them, "
                 "467 others", [REDUCE_TESTS, len(named), 0, 467, 0],
                 [len(tests), len(set(named)), sum(v not in present for v in named),
                  len(tests) - len(named), int(np.count_nonzero((tests < 0) | (tests >= 2 ** 34)))])
    largest, folded, high = stage_sums()
    report.equal("reduction: the stage-1 sum at most 83 723 < 2^17; t >> 13 at most 10; the fold "
                 "at most 12 790 < 2q, so one subtraction suffices",
                 [83723, True, 10, 12790, True], [largest, largest < 2 ** 17, high, folded,
                                                   folded < 2 * Q])
    report.equal("buffer: a verdict by 790 cycles after the first output (257 + 533), two cycles "
                 "of repairs, 256 reads: done by 1048 < 1114", [790, 1048, True],
                 [257 + 533, 257 + 533 + 2 + N, 257 + 533 + 2 + N < PERIOD])
    for k in range(BUFFER_WINDOWS):
        y, f = buffer_inputs(run, k)
        report.count(f"buffer_y_{k}.hex: 8 x 256 outputs below q", BUFFER_TRANSFORMS * N,
                     abs(len(y) - BUFFER_TRANSFORMS * N) + int(np.count_nonzero(y >= Q)))
        good = len(f) == 2 * BUFFER_TRANSFORMS
        f2 = f.reshape(-1, 2) if good else np.zeros((BUFFER_TRANSFORMS, 2), dtype=np.int64)
        valid = f2 >> 23 & 1
        index, value = f2 >> 13 & 255, f2 & 8191
        bad = (np.count_nonzero(valid.sum(axis=1) != k) + int(not good)
               + np.count_nonzero(f2 >> 21 & 3) + np.count_nonzero(f2 >> 24)
               + np.count_nonzero((value >= Q) & (valid == 1))
               + np.count_nonzero((index[:, 0] == index[:, 1]) & (valid.sum(axis=1) == 2)))
        report.count(f"buffer_f_{k}.hex: {k} repair{'s' if k != 1 else ''} per transform, two of a "
                     f"transform at different coordinates, values below q", 2 * BUFFER_TRANSFORMS,
                     int(bad), f"{int(valid.sum())} repairs")


# ---- D: the lines of every simulation of the run -------------------------------------------

def expected_of(run, sim, e26_lines):
    """What a simulation must print: (kind of check, model, closing line)."""
    design = sim.design
    if sim.test and design == "reduce":
        s = words(run, run.path("rtl/reduce_test.hex"))
        return "R", s % Q, [len(s) // N * PERIOD]
    if design == "reduce":
        return "R", words(run, run.path("rtl/reduce_s.hex")) % Q, [REDUCE_TRANSFORMS * PERIOD]
    if design == "buffer":
        y, f = buffer_inputs(run, sim.k)
        return "B", buffer_model(y, f), [BUFFER_TRANSFORMS * PERIOD]
    if design == "ntt":
        if sim.idle:
            return "Y", np.zeros((0, N), dtype=np.int64), [IDLE_CYCLES]
        x = words(run, run.path("rtl/power_ntt_x.hex")).reshape(-1, N)
        return "Y", x @ W.T % Q, [len(x) * 1286]
    found, _ = lines_of(e26_lines, {"C": 8 if sim.refs == 4 else 5, "W": 1, "T": 2})
    if sim.idle:
        closing = found["T"][0] if found["T"] else [-2]
    elif sim.inputs == EDGE and sim.cadence == "slow":
        closing = [(sim.cases - 2) * PERIOD]            # 8 transforms in steady state
    else:
        closing = found["W"][0] if found["W"] else [-2]
    return "C", found["C"], closing


def compare_lines(report, label, text, kind, model, closing, refs, decoder=None, run=None,
                  sim=None):
    """The lines of one simulation against the model: the values compared, those that differ
    (a verdict line that differs counts all its fields), and the mismatches as a run counts them:
    verdicts, outputs of the reduction, transforms of the buffer and the transform."""
    shape = {"R": 1, "B": N + 1, "Y": N + 1, "C": 8 if refs == 4 else 5}[kind]
    found, strange = lines_of(text, {kind: shape, "W": 1, "T": 2})
    closing_mine = (found["T"][0] if kind == "C" and sim.idle and found["T"] else
                    found["W"][0] if found["W"] else [-1])
    if kind == "R":
        got = np.array(found["R"], dtype=np.int64).ravel()
        values, differ, _ = difference(model, got)
        wrong = differ
    elif kind in ("B", "Y"):
        got = np.array(found[kind], dtype=np.int64).reshape(-1, N + 1)
        values, differ, _ = difference(model, got[:, 1:])
        wrong = (int(np.count_nonzero((np.asarray(model) != got[:, 1:]).any(axis=1)))
                 if np.shape(model) == got[:, 1:].shape else max(len(model), len(got)))
        differ += difference(np.arange(len(model)), got[:, 0])[1]
        if kind == "Y" and not sim.idle:
            t = [v for line in found["T"] for v in line]
            differ += difference([v for c in range(len(model)) for v in (c, 1286)], t)[1]
    else:
        mine, given = found["C"], model
        n = min(len(mine), len(given))
        # the verdict of the last transform of a window may come on its closing edge
        good = abs(len(mine) - len(given)) <= 1 and mine[:n] == given[:n]
        values, differ = max(len(given), 1) * shape, 0 if good else max(len(given), 1) * shape
        wrong = sum(a != b for a, b in zip(mine, given)) + max(abs(len(mine) - len(given)) - 1, 0)
        if decoder is not None and mine:
            y = words(run, run.path(f"rtl/power_{refs}_{sim.kind}_y.hex")).reshape(-1, N)
            x = words(run, run.path(f"rtl/power_{refs}_{sim.kind}_x.hex")).reshape(-1, refs)
            decided = decoder["decide"](decoder["syndromes_of"](y, x, refs), refs)
            fields = np.array(mine, dtype=np.int64).reshape(-1, shape)
            if refs == 3:
                circuit = np.zeros((len(fields), 6), dtype=np.int64)
                circuit[:, 0], circuit[:, 2] = fields[:, 1], fields[:, 2]
                circuit[:, 3] = fields[:, 3]
                circuit[:, 1] = fields[:, 1] == 1
            else:
                circuit = fields[:, 1:7]
            differ += difference(decided[fields[:, 0]], circuit)[1]
    differ += int(list(closing_mine) != list(closing)) + strange
    return values + 1, differ, wrong


MODELS = {"checker3": "the verdicts of E26 and the decoder of its check",
          "checker4": "the verdicts of E26 and the decoder of its check",
          "ntt": "W x mod q", "reduce": "s mod q",
          "buffer": "the written outputs less their repairs"}


def check_saved_lines(report, run, windows, tests, decoder, state):
    report.say("D. the output lines of every simulation of the run against the model and across "
               "its simulations")
    e26_texts = {(d, s.k): run.text(f"{E26_RUN}/rtl/power_{d}_gated_{s.k}.txt")
                 for d in FROM_E26 for s in windows[d]}
    for design in DESIGNS:
        values = differ = files = 0
        bad = []
        for sim in windows[design]:
            kind, model, closing = expected_of(run, sim, e26_texts.get((design, sim.k), ""))
            v, d, w = compare_lines(report, sim.name, run.text(saved(run, sim)), kind, model,
                                    closing, sim.refs, decoder if kind == "C" else None, run, sim)
            values, differ, files = values + v, differ + d, files + 1
            if d:
                bad.append(sim.name)
            state["lines"][sim.name] = d, w
        state["G1"].append(differ)
        model = MODELS[design]
        report.count(f"{design}: every window in every simulation equals the model ({model}), "
                     f"and its window", values, differ,
                     f"{files} files" + (f"; {', '.join(bad[:3])}" if bad else ""))
        # the lines of a window are the same in every simulation at the edge, and the same as with
        # the inputs of E26 at the same cadence (at the other cadence its verdict lines)
        compared = same = 0
        for k, label in windows_of(windows[design]):
            group = [s for s in windows[design] if s.k == k]
            edge = [result_lines(run.text(saved(run, s))) for s in group if s.inputs == EDGE]
            compared += max(len(edge) - 1, 0)
            same += sum(e == edge[0] for e in edge[1:])
            for s in group:
                if s.inputs != E26:
                    continue
                mine = result_lines(run.text(saved(run, s)))
                compared += 1
                if s.cadence == "slow":
                    # at the other cadence the verdict lines; the verdict of the last transform
                    # may come after the shorter window has closed
                    mine, theirs = ([l for l in mine if l.startswith("C ")],
                                    [l for l in edge[0] if l.startswith("C ")])
                    n = min(len(mine), len(theirs))
                    same += abs(len(mine) - len(theirs)) <= 1 and mine[:n] == theirs[:n]
                    if len(mine) != len(theirs):
                        state["one verdict more"].append(f"{s.design} '{s.label}'")
                else:
                    same += mine == edge[0]
        state["G1"].append(compared - same)
        more = [w for w in state["one verdict more"] if w.startswith(design + " ")]
        report.count(f"{design}: the lines of each window equal in its simulations at the edge, "
                     f"and to those with the inputs of E26 (verdicts only at the other cadence)",
                     compared, compared - same,
                     f"the last verdict after the window at 781 cycles, within it at 1114: "
                     f"{len(more)} windows" if more else "")
    # the tests of the new blocks
    for sim in tests:
        kind, model, closing = expected_of(run, sim, "")
        v, d, _ = compare_lines(report, sim.name, run.text(saved(run, sim)), kind, model, closing,
                                0, sim=sim)
        state["G1"].append(d)
        state["tests"][sim.name] = (v - 1, d)
        report.count(f"test {sim.name}: " + ("R lines equal s mod q" if kind == "R" else
                                              "words read equal those written less their repairs"),
                     v, d)
    names = {s.name for s in tests} | {s.name for d in DESIGNS for s in windows[d]}
    kept = {p.name[4:-4] for p in (ROOT / run.path("rtl")).glob("sim_*.txt")}
    report.equal("rtl/: the lines of every simulation of the protocol, and of no other",
                 sorted(names), sorted(kept))


# ---- E: my simulations ---------------------------------------------------------------------

def sim_text(run, key, name):
    """A file of one of my simulations; empty if the simulation is missing, so its items fail."""
    path = f"work/sim/{key}/{name}"
    return run.text(path) if run.exists(path) else ""


def check_tooling(report, run, facts):
    report.say("E. my delays of the cells and my simulations")
    removed, tied = facts["models"]
    left = len(re.findall(r"\$(?:setuphold|width|recrem)\b", run.text("work/cells_timing.v")))
    report.count("cell models: timing checks left out, the delayed copies (*_delayed) tied to the "
                 "signals themselves", removed + tied, left,
                 f"{removed} checks left out, {tied} delayed copies tied")
    for design, f in sorted(facts["sdf"].items()):
        report.equal(f"{design}: SDF of every cell, clock gates at zero delay from clock to gated "
                     f"clock, no triple min::max left", [f["instances"], f["gates"], 0],
                     [f["cells in SDF"], f["zeroed"], f["left min::max"]],
                     f"{f['instances']} cells, {f['gates']} clock gates, {f['triples']} triples, "
                     f"{len(f['escaped'])} escaped names")
    # Icarus warns that it cannot find an instance whose escaped name holds dots; every warning
    # must name such an instance, and the test below shows that it is annotated all the same
    odd, warned = [], 0
    for key in facts["keys"]:
        if "_cell_delays_" not in key:
            continue
        design = key.split("_")[0]
        heads = {e.split(".")[0] for e in facts["sdf"][design]["escaped"]}
        for line in sim_text(run, key, "sdf_messages.txt").splitlines():
            found = re.fullmatch(r"SDF WARNING: Cannot find (\S+) in scope \S+\.", line)
            warned += 1
            if not found or found[1] not in heads:
                odd.append(line[:80])
    report.count("my simulations with cell delays: the annotator warns only of the instances "
                 "with escaped names", warned, len(odd), "; ".join(odd[:2]))
    # the clock to output of the output register of the reduction, which drives a checker: the
    # delay of the inputs after the edge in the simulation with cell delays
    net = run.parsed(DESIGNS["reduce"][1], "connections", connections)
    outputs = [name for name, (cell, pins) in net.items()
               if cell.startswith("df") and re.fullmatch(r"r\[\d+\]", pins.get("Q", ""))]
    sdf = run.text("work/sta/reduce.sdf")
    delays = []
    for name in outputs:
        found = re.search(rf"\(INSTANCE {re.escape(name)}\)\n\s*\(DELAY\n\s*\(ABSOLUTE\n\s*"
                          rf"\(IOPATH CLK Q \(([\d.]+)::([\d.]+)\) \(([\d.]+)::([\d.]+)\)\)",
                          sdf)
        delays += [float(v) for v in found.groups()] if found else [np.nan]
    report.equal("reduction: the clock to output of the 13 flip-flops of r in my SDF, 0.33 to 0.38 "
                 "ns, around the 0.35 ns of the inputs with cell delays",
                 [13, 0.33, 0.38, True],
                 [len(outputs), round(min(delays), 2), round(max(delays), 2),
                  min(delays) <= CELL_DELAY <= max(delays)])
    test = facts.get("escaped test")
    report.close("Icarus annotates the instances with escaped names after its warning: with its "
                 "delay left in the SDF, u_cg1's gated clock rises that delay after the clock (ns, "
                 "to the 1 ps of the activity file)",
                 [test[0]] if test else [np.nan], [test[1]] if test else [np.nan], 0.5e-3 + 1e-9,
                 f"rises {test[2]} after the clock, its SDF delay {test[0]} ns" if test else "")


def check_my_simulations(report, run, facts, rows, state):
    report.say("F. my simulations against the run's lines and energy.csv")
    by = {(r["design"], r["simulation"], r["inputs"], r["input_delay_ns"], r["window"]): r
          for r in rows}
    groups = ["power_mW", "sequential_mW", "combinational_mW", "clock_mW"]
    lines_differ, compared = [], 0
    for sim in facts["mine"]:
        mine = result_lines(sim_text(run, sim.name, "out.txt"))
        theirs = result_lines(run.text(saved(run, sim))) if run.exists(saved(run, sim)) else []
        compared += 1
        if mine != theirs or not mine:
            lines_differ.append(sim.name)
    report.count("my simulations print the lines the run kept, line for line", compared,
                 len(lines_differ), ", ".join(lines_differ[:3]))
    state["mine differ"] = len(lines_differ)
    for simulation, inputs in ((ZERO, E26), (ZERO, EDGE), (CELL, EDGE)):
        mine, theirs, energies, energies_run = [], [], [], []
        for sim in facts["mine"]:
            if sim.test or sim.simulation != simulation or sim.inputs != inputs:
                continue
            row = by.get(row_key(sim), {})
            power = power_of(sim_text(run, sim.name, "power.txt"))
            mine.append(power)
            theirs.append([number(row.get(g)) for g in groups])
            found, _ = lines_of(sim_text(run, sim.name, "out.txt"), {"W": 1, "T": 2})
            cycles = (found["T"][0][0] if sim.idle and sim.design != "ntt" and found["T"]
                      else first(found["W"]))
            energies.append(energy_of(power[0], state["clock mW"].get(sim.design, np.nan),
                                      cycles))
            energies_run.append(number(row.get("energy_nJ")))
        report.close(f"{simulation}, inputs {inputs}: my power (total, sequential, combinational, "
                     f"clock) against energy.csv (mW)", mine, theirs, 1e-6)
        report.close(f"{simulation}, inputs {inputs}: my energy of each window against energy.csv "
                     f"(nJ)", energies, energies_run, 0.5e-4 + 1e-9)


# ---- G: implementation ---------------------------------------------------------------------

def check_implementation(report, run, state):
    report.say("G. implementation: the reports, my timing and the structure of the new blocks")
    rows = {r["design"]: r for r in table(run, run.path("implementation.csv"))}
    report.equal("implementation.csv: one row per design", sorted(DESIGNS), sorted(rows))
    columns = ["netlist", "cell_area_um2", "setup_slack_ns", "hold_slack_ns",
               "max_transition_violations", "max_capacitance_violations", "clock_pin_net_pF",
               "clock_pin_net_mW", "setup_slack_slow_corner_ns", "clock_needed_slow_corner_ns",
               "max_transition_violations_slow_corner", "max_capacitance_violations_slow_corner"]
    mine, theirs, timings = [], [], {}
    for design in DESIGNS:
        typical = run.text(f"{OUT}/{design}_timing.txt")
        slow = run.text(f"{OUT}/{design}_timing_slow.txt")
        stat = (run.text(f"{OUT}/{design}_stat.txt") if design in NEW
                else run.text(f"synth/E26/out/{design}_gated_stat.txt"))
        capacitance, loads = clock_net(typical)
        setup_slow = worst(slow, "max")
        values = [DESIGNS[design][1], stat_area(stat), worst(typical, "max"), worst(typical, "min"),
                  *violators(typical), round(capacitance, 5),
                  round(capacitance * VDD ** 2 / CLOCK_NS, 6), setup_slow,
                  round(CLOCK_NS - setup_slow, 4), *violators(slow)]
        timings[design] = values
        mine.append([design] + [v if isinstance(v, str) else float(v) for v in values])
        row = rows.get(design, {})
        theirs.append([design] + [row.get(c, "absent") if c == "netlist" else number(row.get(c))
                                  for c in columns])
        state["clock mW"][design] = values[7]
        state["clock loads"][design] = loads
    report.equal("implementation.csv against the statistics and timing reports, every column",
                 mine, theirs)
    mine, theirs = [], []
    for design in DESIGNS:
        typical = run.text(f"work/sta/{design}_typical.txt")
        slow = run.text(f"work/sta/{design}_slow.txt")
        mine.append([worst(typical, "max"), worst(typical, "min"), *violators(typical),
                     clock_net(typical)[0], worst(slow, "max"), *violators(slow)])
        t = timings[design]
        theirs.append([t[2], t[3], t[4], t[5], clock_net(run.text(f"{OUT}/{design}_timing.txt"))[0],
                       t[8], t[10], t[11]])
    report.close("my timing (typical and slow corner, inputs by inv_2 at the edge, 17.6 fF) "
                 "equals the reports: slack, pins over the limits, clock net", mine, theirs, 1e-9)
    g3 = [(t[2] > 0) + (t[3] >= 0) + (t[4] == 0) + (t[5] == 0) for t in timings.values()]
    state["G3"] = all(v == 4 for v in g3)
    report.count("G3: setup slack > 0, hold slack >= 0, no pin over a transition or capacitance "
                 "limit at the typical corner", 4 * len(g3), 4 * len(g3) - sum(g3),
                 ", ".join(f"{d} {t[2]:.4f}/{t[3]:.4f} ns, {t[4]}+{t[5]} pins"
                           for d, t in timings.items()))
    for design in NEW:
        cells, total = stat_cells(run.text(f"{OUT}/{design}_stat.txt"))
        net = run.parsed(DESIGNS[design][1], "connections", connections)
        counted = {}
        for cell, _ in net.values():
            counted[f"sky130_fd_sc_hd__{cell}"] = counted.get(f"sky130_fd_sc_hd__{cell}", 0) + 1
        report.equal(f"{design}: cells of the statistics equal the instances of the netlist",
                     [total, *(cells.get(c, 0) for c in sorted(counted))],
                     [len(net), *(counted[c] for c in sorted(counted))])
        left_out = [c for c in counted if re.search(r"__(lpflow|probe|clk)", c)]
        report.count(f"{design}: no power-intent, probe or clk* cell", len(counted), len(left_out),
                     ", ".join(left_out))
        asynchronous = [c for c in counted if re.search(r"__df(r|s|bb)", c) or "dlrt" in c]
        report.count(f"{design}: no flip-flop with an asynchronous reset or set", len(counted),
                     len(asynchronous), ", ".join(asynchronous))
    check_structure(report, run, state)


def check_structure(report, run, state):
    for design in NEW:
        net = run.parsed(DESIGNS[design][1], "connections", connections)
        gates = {pins.get("GCLK"): pins for cell, pins in net.values() if cell.startswith("dlclkp")}
        behind, on_clock = {}, 0
        for name, (cell, pins) in net.items():
            if cell.startswith(("df", "edf", "sdf")):
                if pins.get("CLK") in gates:
                    behind.setdefault(pins["CLK"], []).append(pins.get("D"))
                elif pins.get("CLK") == "clk":
                    on_clock += 1
        loads = state["clock loads"].get(design, -1)
        on_clock_gates = sum(p.get("CLK") == "clk" for p in gates.values())
        if design == "reduce":
            sizes = sorted(len(v) for v in behind.values())
            report.equal("reduce: two clock gates, before the 13 bits of r and the 17 of the "
                         "stage-1 sum; the two valid bits on the clock; the clock pin drives these "
                         "four", [2, 13, 17, 2, 2, 4], [len(gates), *sizes, on_clock_gates,
                                                         on_clock, loads])
            continue
        # the gate ahead of the word gates: the gate whose gated clock clocks other gates
        ahead = [g for g in gates if sum(p.get("CLK") == g for p in gates.values()) > 0]
        word_gates = [p for p in gates.values() if ahead and p.get("CLK") == ahead[0]]
        words_ = [behind.get(p.get("GCLK"), []) for p in word_gates]
        slots = sorted(len(behind.get(g, [])) for g, p in gates.items()
                       if p.get("CLK") == "clk" and g not in ahead)
        report.equal("buffer: one gate on the clock ahead of 256 word gates, each before 13 "
                     "flip-flops; two gates of the repair slots (8 + 13 flip-flops each); the "
                     "clock pin drives the three gates and the two valid bits",
                     [259, 1, 256, 256, 21, 21, 3, 2, 5],
                     [len(gates), len(ahead), len(word_gates),
                      sum(len(w) == 13 for w in words_), *slots, on_clock_gates, on_clock, loads])
        driver = {}
        for name, (cell, pins) in net.items():
            for pin in ("X", "Y", "Q"):
                if pin in pins:
                    driver[pins[pin]] = (cell, name, pins)
        fed = {}
        for d in (n for ws in words_ for n in ws):
            fed[d] = fed.get(d, 0) + 1
        buffers = [n for n in fed if driver.get(n, ("",))[0] == "buf_4"]
        inputs = {}
        for n in buffers:
            source = driver[n][2].get("A", "")
            inputs[source] = inputs.get(source, 0) + 1
        report.equal("buffer: the 3328 word bits fed by 208 buf_4, each to 16 flip-flops; each of "
                     "the 13 write-data inputs to 16 of them", [256 * 13, 208, 208, 13, 13],
                     [sum(fed.values()), len(buffers), sum(fed[n] == 16 for n in buffers),
                      sum(re.fullmatch(r"wr_data\[\d+\]", s) is not None for s in inputs),
                      sum(c == 16 for s, c in inputs.items() if s.startswith("wr_data"))])
    for design in NEW:
        net = run.parsed(DESIGNS[design][1], "connections", connections)
        ports = {p for p in re.findall(r"^\s*input (?:\[\d+:\d+\] )?(\w+);",
                                       run.text(DESIGNS[design][1]), re.M) if p != "clk"}
        fanout = {}
        for name, (cell, pins) in net.items():
            for pin, n in pins.items():
                if re.sub(r"\[\d+\]$", "", n) in ports:
                    fanout[n] = fanout.get(n, 0) + 1
        over = {n: c for n, c in fanout.items() if c > 16}
        report.count(f"{design}: no input but the clock drives more than 16 cells", len(fanout),
                     len(over), ", ".join(f"{n} {c}" for n, c in sorted(over.items())[:4]) if over
                     else f"largest {max(fanout.values()) if fanout else -1}")


# ---- H: scripts of the run -----------------------------------------------------------------

def check_scripts(report, run, windows):
    report.say("H. scripts of the run against the Flow")
    body = ["report_checks -path_delay max -digits 4", "report_checks -path_delay min -digits 4",
            "report_worst_slack -max -digits 4", "report_worst_slack -min -digits 4",
            "report_check_types -max_slew -max_capacitance -violators", "report_net -digits 5 clk"]
    timing, sdf = [0, 0], [0, 0]
    for design in DESIGNS:
        top, netlist = DESIGNS[design][:2]
        for kind, library in (("timing", TYPICAL), ("timing_slow", SLOW_CORNER)):
            lines = script_lines(run.text(f"{SCRIPTS}/{kind}_{design}.tcl"))
            named = re.search(r"^set (\w+) (\[delete_from_list \[all_inputs\] "
                              r"\[get_ports clk\]\])$", "\n".join(lines), re.M)
            if named:
                lines = [l.replace(f"${named[1]}", named[2]) for l in lines if l != named[0]]
            wanted = sta_head(library, netlist, top, CLOCK_NS) + ports_at_the_edge() + body
            timing[0] += len(wanted)
            timing[1] += sum(w not in lines for w in wanted)
            writes = [l for l in lines if l.startswith("write_sdf")]
            sdf[0] += 1
            sdf[1] += (len(writes) != (1 if kind == "timing" else 0))
            timing[1] += len([l for l in lines
                              if l not in wanted and not l.startswith("write_sdf")])
    report.count("timing scripts: library of the corner, ideal clock of 10 ns, inputs by inv_2 at "
                 "the clock edge, outputs 17.6 fF, slack, limits, clock net", *timing)
    report.count("timing scripts: the SDF written at the typical corner only", *sdf)
    power = [0, 0]
    for design in DESIGNS:
        top, netlist = DESIGNS[design][:2]
        for sim in windows[design]:
            lines = script_lines(run.text(sim.script))
            wanted = sta_head(TYPICAL, netlist, top, CLOCK_NS) + ["report_power -digits 6"]
            vcd = [l for l in lines if l.startswith("read_vcd")]
            power[0] += len(wanted) + 1
            scope = f"read_vcd -scope {sim.top}/DUT "
            power[1] += (sum(w not in lines for w in wanted) + len(lines) - len(wanted) - 1
                         + (len(vcd) != 1 or not vcd[0].startswith(scope)))
    report.count("power scripts: library, netlist, clock of 10 ns, the activity of the window from "
                 "its testbench, report_power", *power)
    warned = sum(re.search(r"vcd period \S+ differs", run.text(s.report)) is not None
                 for d in DESIGNS for s in windows[d])
    report.count("power reports: none warns that the period of the activity differs from the "
                 "clock", sum(len(windows[d]) for d in DESIGNS), warned)
    synthesis = [0, 0]
    for design in NEW:
        top = DESIGNS[design][0]
        lines = script_lines(run.text(f"{SCRIPTS}/{design}.ys"))
        wanted = [f"read_liberty -lib {TYPICAL}",
                  f"read_verilog -sv {' '.join(SIZE)} -DGATE_CELL {' '.join(SOURCES[design])}",
                  f"hierarchy -check -top {top}", f"synth -top {top} -flatten",
                  f"dfflibmap -liberty {MAPPING}",
                  f"abc -D {CLOCK_NS * 1000} -constr {CONSTRAINTS} -liberty {MAPPING}",
                  f"tee -o {OUT}/{design}_stat.txt stat -liberty {TYPICAL}",
                  f"write_verilog -noattr {DESIGNS[design][1]}"]
        synthesis[0] += len(wanted)
        synthesis[1] += sum(w not in lines for w in wanted)
    report.count("synthesis scripts of the new blocks: the flow of E26 (mapping library, abc with "
                 "10 ns and the constraints)", *synthesis)
    report.equal("abc constraints: drive of inv_2 and a load of 17.6 fF",
                 [f"set_driving_cell {DRIVE}", f"set_load {LOAD}"],
                 script_lines(run.text(CONSTRAINTS)))


# ---- I: energy.csv, functional.csv and comparison.csv --------------------------------------

def energy_of(power_mw, clock_mw, cycles):
    """(power + clock net from the input pin) x window x clock: mW x ns = pJ, in nJ."""
    return (power_mw + clock_mw) * cycles * CLOCK_NS / 1000


def row_key(sim):
    return (sim.design, sim.simulation, sim.inputs, str(float(sim.delay)), sim.label)


def check_energy(report, run, windows, tests, state):
    report.say("I. energy.csv, functional.csv and comparison.csv from the reports, the lines, E26 "
               "and E10.1")
    rows = table(run, run.path("energy.csv"))
    sims = [s for d in DESIGNS for s in windows[d]]
    report.equal("energy.csv: every window of the protocol in its simulations, in order",
                 [list(row_key(s)) for s in sims],
                 [[r["design"], r["simulation"], r["inputs"], r["input_delay_ns"], r["window"]]
                  for r in rows])
    by = {(r["design"], r["simulation"], r["inputs"], r["input_delay_ns"], r["window"]): r
          for r in rows}
    groups = ["power_mW", "sequential_mW", "combinational_mW", "clock_mW"]
    power_mine, power_theirs, net, frame, sums = [], [], [], [], []
    energy_mine, energy_theirs, per_mine, per_theirs = [], [], [], []
    ratio_mine, ratio_theirs = [], []
    for sim in sims:
        row = by.get(row_key(sim), {})
        text = run.text(sim.report)
        power = power_of(text)
        power_mine.append([round(p, 6) for p in power])
        power_theirs.append([number(row.get(g)) for g in groups])
        parts = power_rows(text)
        if "Total" in parts:
            sums.append(abs(sum(parts[g][3] for g in parts if g != "Total") - parts["Total"][3])
                        / max(parts["Total"][3], 1e-30))
        clock_mw = state["clock mW"].get(sim.design, np.nan)
        net.append([clock_mw, number(row.get("clock_pin_net_mW"))])
        # transforms, the window from the lines the simulation printed, the cadence
        found, _ = lines_of(run.text(saved(run, sim)), {"W": 1, "T": 2})
        cycles = (found["T"][0][0] if sim.idle and sim.design != "ntt" and found["T"]
                  else first(found["W"]))
        transforms = (0 if sim.idle else 4 if sim.design == "ntt" else 8)
        period = (E26_PERIOD if sim.inputs == E26 else PERIOD) if (
            sim.cadence == "slow" or sim.design in NEW) else ""
        wrong = state["lines"].get(sim.name, (0, -1))[1]
        frame.append([[str(transforms), str(cycles), str(period), str(float(sim.delay)), str(wrong),
                       "" if sim.idle else "a number"],
                      [row.get("transforms"), row.get("cycles"), row.get("period_cycles"),
                       row.get("input_delay_ns"), row.get("mismatches"),
                       "a number" if row.get("energy_per_transform_nJ") else
                       row.get("energy_per_transform_nJ")]])
        energy = energy_of(power[0], clock_mw, cycles)
        energy_mine.append(energy)
        energy_theirs.append(number(row.get("energy_nJ")))
        if transforms:
            per_mine.append(energy / transforms)
            per_theirs.append(number(row.get("energy_per_transform_nJ")))
        # over_zero_delay: for the inputs at the edge, over the zero-delay energy at the edge
        base = by.get((sim.design, ZERO, EDGE, str(ZERO_DELAY), sim.label), {})
        if sim.inputs == EDGE:
            ratio_mine.append(number(row.get("energy_nJ")) / number(base.get("energy_nJ")))
            ratio_theirs.append(number(row.get("over_zero_delay")))
        else:
            frame.append([[""], [row.get("over_zero_delay")]])
    report.close("energy.csv: power, sequential, combinational, clock from the reports (mW)",
                 power_mine, power_theirs, 1e-6 + 1e-12)
    report.close("power reports: the groups add up to the total within 5e-5 of it", sums,
                 np.zeros(len(sums)), 5e-5, f"largest {max(sums):.2e}" if sums else "")
    report.close("energy.csv: clock net from the input pin as implementation.csv (mW)",
                 [n[0] for n in net], [n[1] for n in net], 1e-9)
    report.equal("energy.csv: transforms, window as printed, cycles per transform at the cadence "
                 "(781 for E26's inputs, 1114 at the edge), delay of the inputs, mismatches as I "
                 "count them in the lines; idle without energy per transform, E26 without ratio",
                 [f[0] for f in frame], [f[1] for f in frame])
    report.close("energy.csv: energy = (power + clock net) x window x 10 ns (nJ)", energy_mine,
                 energy_theirs, 0.5e-4 + 1e-9)
    report.close("energy.csv: energy per transform = energy / transforms (nJ)", per_mine,
                 per_theirs, 0.5e-4 + 1e-9)
    report.close("energy.csv: over_zero_delay = energy over the zero-delay energy at the edge",
                 ratio_mine, ratio_theirs, 0.5e-4 + 1e-9)
    mismatches = [number(r.get("mismatches")) for r in rows]
    state["table mismatches"] = int(sum(not (m == 0) for m in mismatches))
    # G2: every window of E26, with its inputs, as in E26 run 20261225_1425
    e26 = {(r["design"], r["window"]): r for r in table(run, f"{E26_RUN}/energy.csv")
           if r["build"] == "gated"}
    columns = ["transforms", "cycles", *groups, "clock_pin_net_mW", "energy_nJ",
               "energy_per_transform_nJ"]
    mine, theirs = [], []
    for sim in sims:
        if sim.inputs == E26:
            mine.append([str(e26.get((sim.design, sim.label), {}).get(c, "absent"))
                         for c in columns])
            theirs.append([str(by.get(row_key(sim), {}).get(c, "absent")) for c in columns])
    differ = report.equal(f"G2: with the inputs of E26, every window as in E26 run "
                          f"{Path(E26_RUN).name} (every column)", mine, theirs)
    state["G2"] = differ == 0 and len(mine) == len(e26)
    # functional.csv: the tests of the new blocks, from the lines they printed
    functional = table(run, run.path("functional.csv"))
    mine, theirs = [], []
    for sim in tests:
        values, differ = state["tests"].get(sim.name, (-1, -1))
        values = REDUCE_TESTS if sim.design == "reduce" else BUFFER_TRANSFORMS * N
        mine.append([sim.design, sim.simulation, str(values), str(differ)])
    theirs = [[r["design"], r["simulation"], r["values"], r["mismatches"]] for r in functional]
    report.equal("functional.csv: the tests of the reduction (rtl, zero delay, cell delays) and "
                 "the buffer's windows in rtl, their values and mismatches from the lines", mine,
                 theirs)
    labels = [r["test"] for r in functional]
    report.equal("functional.csv: the buffer's tests are its windows", [s.label for s in tests
                                                                        if s.design == "buffer"],
                 [l for r, l in zip(functional, labels) if r["design"] == "buffer"])
    # comparison.csv: the simulations at the edge, idle left out
    array = [r for r in table(run, E10_1) if r["case"] == ARRAY_CASE]
    array_nj = number(array[0]["energy_per_transform_nJ"]) if array else np.nan
    compared = table(run, run.path("comparison.csv"))
    keys = [[s.design, s.simulation, str(float(s.delay)), s.label] for s in sims
            if s.inputs == EDGE and not s.idle]
    report.equal("comparison.csv: every window at the edge but idle, in the order of energy.csv",
                 keys, [[r["design"], r["simulation"], r["input_delay_ns"], r["window"]]
                        for r in compared])
    digital = {(r["simulation"], r["input_delay_ns"]): number(r["energy_per_transform_nJ"])
               for r in rows if r["design"] == "ntt" and r["window"] == BACK_TO_BACK
               and r["inputs"] == EDGE}
    mine, theirs, blanks = [], [], [0, 0]
    for r in compared:
        row = by.get((r["design"], r["simulation"], EDGE, r["input_delay_ns"], r["window"]), {})
        e = number(row.get("energy_per_transform_nJ"))
        scale = digital.get((r["simulation"], r["input_delay_ns"]))
        mine.append([e, array_nj, e / array_nj, e / scale if scale else np.nan])
        theirs.append([number(r.get(c)) for c in ("energy_per_transform_nJ", "array_nJ",
                                                  "share_of_array", "share_of_digital_transform")])
        if scale is None:
            blanks[0] += 1
            blanks[1] += r.get("share_of_digital_transform") != ""
            mine[-1][3] = theirs[-1][3] = 0.0
    report.close(f"comparison.csv: energy, array of E10.1 ('{ARRAY_CASE}', {array_nj} nJ), shares "
                 f"of the array and of the digital transform at the same delay", mine, theirs,
                 [1e-9, 1e-9, 0.5e-4 + 1e-9, 0.5e-4 + 1e-9])
    report.count("comparison.csv: no share of the digital transform where it has no simulation at "
                 "that delay", blanks[0], blanks[1], may_be_empty=True)
    return rows


# ---- J: log and gates ----------------------------------------------------------------------

def check_log(report, run, state):
    report.say("J. log and gates")
    text = run.text(f"logs/E26.1/E26.1_{run.name}.log")
    logged = {}
    for kind, entry in re.findall(r"^\[[^\]]*\] (implementation|energy|functional|comparison) "
                                  r"(\{.*\})$", text, re.M):
        entry = re.sub(r"np\.\w+\(([^()]*)\)", r"\1", entry)
        logged.setdefault(f"{kind}.csv", []).append(ast.literal_eval(entry))
    for name in ("implementation.csv", "energy.csv", "functional.csv", "comparison.csv"):
        rows = table(run, run.path(name))
        entries = logged.get(name, [])
        if not entries:
            report.count(f"{name}: not in the log line by line", 0, 0, may_be_empty=True)
            continue
        columns = [c for c in (rows[0] if rows else []) if all(c in e for e in entries)]
        added = [c for c in (rows[0] if rows else []) if c not in columns]
        mine = sorted([r[c] for c in columns] for r in rows)
        theirs = sorted([str(e.get(c, "")) for c in columns] for e in entries)
        report.equal(f"{name} equals its lines in the log", mine, theirs,
                     f"{len(rows)} rows, {len(columns)} columns"
                     + (f"; not logged: {', '.join(added)}" if added else ""))
    found = re.search(r"R0 the (\d+) files of the windows equal those of E26 run (\S+) \((\d+) "
                      r"there\): (\w+)$", text, re.M)
    report.equal("log: R0 line", ["29", Path(E26_RUN).name, "29", str(state["R0"])],
                 list(found.groups()) if found else ["missing"] * 4)
    return {name: value == "PASS" for name, value in
            re.findall(r"^\[[^\]]*\] ((?:G\d|R0)_\w+): (PASS|FAIL)$", text, re.M)}


def check_gates(report, run, stored, logged, state):
    mine = {"G1": not any(state["G1"]) and state["table mismatches"] == 0
                  and not state["mine differ"],
            "G2": state["G2"], "G3": state["G3"], "R0": state["R0"]}
    details = {"G1": f"{sum(1 for d in state['G1'] if d)} of {len(state['G1'])} groups of lines "
                     f"differ; {state['table mismatches']} rows of energy.csv with mismatches",
               "G2": "", "G3": "", "R0": ""}
    gates = stored.get("gates", {})
    names = sorted(set(gates) | set(logged))
    for short in ("G1", "G2", "G3", "R0"):
        full = [n for n in names if n.startswith(short + "_")]
        name = full[0] if full else short
        report.equal(f"{name}: this check, the log and config.json", [True, True, True],
                     [bool(mine[short]), bool(logged.get(name)), bool(gates.get(name))],
                     f"this check {'PASS' if mine[short] else 'FAIL'}, log "
                     f"{'PASS' if logged.get(name) else 'FAIL or missing'}, config.json "
                     f"{gates.get(name)}" + (f"; {details[short]}" if details[short] else ""))
    report.equal("config.json and the log: the gates of the protocol, no other",
                 sorted(f"{g}_" for g in ("G1", "G2", "G3", "R0")),
                 sorted(n.split("_")[0] + "_" for n in names))
    return mine


# ---- K: Record (R4) ------------------------------------------------------------------------

NUMBER = re.compile(r"(?<![\w.^-])(?:\d{1,3}(?: \d{3})+|\d+)(?:\.\d+)?(?![\w]|\.\d)")


def agrees(printed, mine):
    """A number as the Record prints it against mine, rounded as the Record rounds it; words must
    be equal; several values that one number stands for must each round to it."""
    if isinstance(mine, tuple):
        return all(agrees(printed, m) for m in mine)
    if isinstance(mine, str):
        return printed == mine
    value = printed.replace(" ", "")
    if not re.fullmatch(r"\d+(?:\.\d+)?", value):
        return False
    decimals = len(value.split(".")[1]) if "." in value else 0
    return abs(float(value) - float(mine)) <= 0.5 * 10 ** -decimals + 1e-9


class Record:
    """Items on the Record: each pattern takes numbers of the Record, which must equal my values as
    the Record rounds them; I keep the places of the numbers that an item has taken."""

    def __init__(self, report, text):
        self.report, self.text, self.taken = report, text, []

    def numbers(self, label, pattern, mine):
        found = re.search(pattern, self.text)
        if not found:
            self.report.count(f"Record: {label}", len(mine), len(mine), "not found in the Record")
            return
        printed = found.groups()
        self.taken += [found.span(g) for g in range(1, len(printed) + 1)]
        differ = (sum(not agrees(p, m) for p, m in zip(printed, mine))
                  + abs(len(printed) - len(mine)))
        shown = [m if isinstance(m, str) else "/".join(f"{v:.6g}" for v in m)
                 if isinstance(m, tuple) else f"{m:.6g}" for m in mine]
        self.report.count(f"Record: {label}", len(mine), differ, "" if not differ else
                          f"Record {', '.join(printed)}; mine {', '.join(shown)}")

    def sentence(self, label, phrase, holds, detail=""):
        present = phrase in self.text
        self.report.count(f"Record, sentence: {label}", 1, int(not (present and holds)),
                          detail if present else "not found in the Record")


# the rows of the table of the Record: design and window
RECORD_ROWS = {"three references, no error": ("checker3", "no error, slow"),
               "three references, one wrong coefficient": ("checker3",
                                                           "one wrong coefficient, slow"),
               "four references, no error": ("checker4", "no error, slow"),
               "four references, one wrong coefficient": ("checker4",
                                                          "one wrong coefficient, slow"),
               "four references, two wrong coefficients with values in A":
                   ("checker4", "two wrong coefficients, values in A, slow"),
               "reduction": ("reduce", 0), "buffer, no repair": ("buffer", 0),
               "digital transform, back to back": ("ntt", BACK_TO_BACK)}


def interconnect_largest(text):
    """The largest delay of an INTERCONNECT entry of an SDF (ns)."""
    values = [float(v) for line in re.findall(r"^\s*\(INTERCONNECT .*$", text, re.M)
              for v in re.findall(r"(-?\d+\.\d+)", line)]
    return max(values) if values else np.nan


def check_record(report, run, windows, gates):
    report.say("K. Record (R4)")
    text = run.text(PROTOCOL)
    record = text.split("## Record", 1)[1] if "## Record" in text else ""
    if f"`{run.name}`" not in record:
        report.count("Record: not written for this run yet, not checked", 0, 0, may_be_empty=True)
        return None
    own = re.search(r"^- (?:\*\*)?R3(?:\*\*)? and (?:\*\*)?R4.*$", record, re.M)
    body = record if not own else record[:own.start()] + " " * len(own[0]) + record[own.end():]
    r = Record(report, body)
    log = run.text(f"logs/E26.1/E26.1_{run.name}.log")
    times = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d):(\d\d):\d\d [A-Z]+\]", log, re.M)
    built = {row["design"]: row for row in table(run, run.path("implementation.csv"))}
    rows = table(run, run.path("energy.csv"))
    energy = {(row["design"], row["simulation"], row["inputs"], row["input_delay_ns"],
               row["window"]): row for row in rows}
    compared = {(row["design"], row["simulation"], row["input_delay_ns"], row["window"]): row
                for row in table(run, run.path("comparison.csv"))}
    functional = table(run, run.path("functional.csv"))
    e10 = {row["case"]: row for row in table(run, E10_1)}
    array = number(e10.get(ARRAY_CASE, {}).get("energy_per_transform_nJ"))
    value = lambda row, c: number(row.get(c)) if row else np.nan
    label_of = lambda d, w: next(s.label for s in windows[d] if s.k == w) if isinstance(w, int) \
        else w
    zero = lambda d, w: energy.get((d, ZERO, EDGE, str(ZERO_DELAY), label_of(d, w)), {})
    cell = lambda d, w, delay=CELL_DELAY: energy.get((d, CELL, EDGE, str(delay), label_of(d, w)),
                                                     {})
    e26_in = lambda d, w: energy.get((d, ZERO, E26, str(E26_DELAY), label_of(d, w)), {})
    per = lambda row: value(row, "energy_per_transform_nJ")
    share = lambda d, s, delay, w: 100 * value(compared.get((d, s, str(delay), label_of(d, w)), {}),
                                               "share_of_array")
    passed = "PASS" if gates and all(gates.values()) else "FAIL"

    r.numbers("run, its first and last line of the log, G1, G2, G3 and R0",
              r"Run `([^`]+)` \((\d\d):(\d\d) to (\d\d):(\d\d) JST\).*?G1, G2, G3 and R0 "
              r"(PASS|FAIL)",
              [run.name, *map(int, times[0]), *map(int, times[-1]), passed] if times
              else [run.name, -1, -1, -1, -1, passed])
    r.numbers("the files of the windows of E26 (R0)", r"the (\d+) files of the windows equal",
              [len(list((ROOT / run.path("rtl")).glob("power_*.hex")))])
    r.numbers("the array of E10.1: its run, its energy and time per transform",
              r"The array is that of E10\.1 run `([^`]+)`: ([\d.]+) nJ and ([\d ]+) ns per "
              r"transform",
              [Path(E10_1).parent.name, array,
               value(e10.get(ARRAY_CASE, {}), "time_per_transform_ns")])
    # the new blocks and the designs of E26
    reduce_, buffer = built.get("reduce", {}), built.get("buffer", {})
    r.numbers("the new blocks: area, slack, the clock of the slow corner, pins over the limits",
              r"the reduction takes ([\d ]+\.\d+) µm² \(setup slack ([\d.]+) ns, hold ([\d.]+) ns, "
              r"a clock of ([\d.]+) ns at the slow corner\), the buffer ([\d ]+\.\d+) µm² "
              r"\(([\d.]+) ns, ([\d.]+) ns, ([\d.]+) ns; at the slow corner (\d+) pins above the "
              r"transition limit and (\d+) above the capacitance limit, (none) at the typical "
              r"corner\)",
              [*(value(reduce_, c) for c in ("cell_area_um2", "setup_slack_ns", "hold_slack_ns",
                                             "clock_needed_slow_corner_ns")),
               *(value(buffer, c) for c in ("cell_area_um2", "setup_slack_ns", "hold_slack_ns",
                                            "clock_needed_slow_corner_ns",
                                            "max_transition_violations_slow_corner",
                                            "max_capacitance_violations_slow_corner")),
               "none" if value(buffer, "max_transition_violations") == 0
               and value(buffer, "max_capacitance_violations") == 0 else "some"])
    r.numbers("the designs of E26: areas, setup slack with the ports at the edge, checker4 at the "
              "slow corner",
              r"keep the areas of E26 \(([\d ]+\.\d+), ([\d ]+\.\d+) and ([\d ]+\.\d+) µm²\); with "
              r"the inputs and outputs at the clock edge their setup slack is ([\d.]+), ([\d.]+) "
              r"and ([\d.]+) ns; at the slow corner `checker4` has (\d+) pins above the transition "
              r"limit and (\d+) above the capacitance limit",
              [*(value(built.get(d, {}), "cell_area_um2") for d in FROM_E26),
               *(value(built.get(d, {}), "setup_slack_ns") for d in FROM_E26),
               *(value(built.get("checker4", {}), c) for c in
                 ("max_transition_violations_slow_corner",
                  "max_capacitance_violations_slow_corner"))])
    e26 = {row["design"]: row for row in table(run, f"{E26_RUN}/implementation.csv")
           if row["build"] == "gated"}
    r.sentence("the checkers and the transform keep the areas of E26", "keep the areas of E26",
               all(value(built.get(d, {}), "cell_area_um2") == value(e26.get(d, {}), "area_um2")
                   for d in FROM_E26))
    tests = [row for row in functional if row["design"] == "reduce"]
    r.numbers("the tests of the new blocks",
              r"The (\d+) tests of the reduction \(RTL, zero delay, cell delays\) and the buffer's "
              r"windows in RTL give (no) mismatch",
              [(*(value(t, "values") for t in tests),) if tests else -1,
               "no" if functional and all(row["mismatches"] == "0" for row in functional)
               else "a"])
    # the inputs of E26 against the inputs at the edge, back to back
    fast = [(d, s.label) for d in ("checker3", "checker4") for s in windows[d]
            if s.cadence == "fast" and s.inputs == E26]
    ratios = [per(e26_in(d, w)) / per(zero(d, w)) for d, w in fast]
    waves = {d: [per(e26_in(dd, w)) - per(zero(dd, w)) for dd, w in fast if dd == d]
             for d in ("checker3", "checker4")}
    r.numbers("the inputs of E26 against those at the edge, the windows back to back",
              r"a window of a checker takes ([\d.]+) to ([\d.]+) times its energy with the inputs "
              r"at the edge \(without error ([\d.]+) against ([\d.]+) nJ per transform with three "
              r"references, ([\d.]+) against ([\d.]+) nJ with four; the second wave of each cycle "
              r"adds ([\d.]+) nJ and ([\d.]+) to ([\d.]+) nJ per transform in every window\), the "
              r"digital transform ([\d.]+) times \(([\d.]+) against ([\d.]+) nJ\)",
              [min(ratios), max(ratios),
               per(e26_in("checker3", "no error, fast")), per(zero("checker3", "no error, fast")),
               per(e26_in("checker4", "no error, fast")), per(zero("checker4", "no error, fast")),
               tuple(waves["checker3"]), min(waves["checker4"]), max(waves["checker4"]),
               per(e26_in("ntt", BACK_TO_BACK)) / per(zero("ntt", BACK_TO_BACK)),
               per(e26_in("ntt", BACK_TO_BACK)), per(zero("ntt", BACK_TO_BACK))])
    r.sentence("with the inputs of E26 the checkers' energies are those of inputs half a period "
               "after the edge", "The energies of the checkers in E26 are those of inputs half a "
               "period after the edge", E26_DELAY == CLOCK_NS / 2)
    # the table
    r.numbers("table: the windows of the checkers at the cadence of the array, their cycles",
              r"the windows at the cadence of the array, `slow`, (\d+) cycles",
              [(*(value(row, "period_cycles") for row in rows
                  if row["inputs"] == EDGE and row["window"].endswith("slow")),)])
    for name, (design, window) in RECORD_ROWS.items():
        r.numbers(f"table, {name}",
                  rf"\| {re.escape(name)} \| ([\d.]+) \(([\d.]+) %\) \| ([\d.]+) \(([\d.]+) %\) "
                  rf"\| ([\d.]+) \|",
                  [per(zero(design, window)), share(design, ZERO, ZERO_DELAY, window),
                   per(cell(design, window)), share(design, CELL, CELL_DELAY, window),
                   value(cell(design, window), "over_zero_delay")])
    # the ratios of the two simulations and the glitches, over the windows with D = 0.35 ns
    def at_035(design):
        return [(s.label, cell(design, s.label), zero(design, s.label)) for s in windows[design]
                if s.simulation == CELL and s.delay == CELL_DELAY and not s.idle]
    ratio = {d: [(value(c, "over_zero_delay"), w) for w, c, z in at_035(d)] for d in DESIGNS}
    glitch = {d: [100 * (1 - value(z, "energy_nJ") / value(c, "energy_nJ"))
                  for w, c, z in at_035(d)] for d in DESIGNS}
    largest = {d: max(ratio[d])[1] for d in ("checker3", "checker4")}
    r.numbers("the ratio of the two simulations of each design (D = 0.35 ns), the largest without "
              "error",
              r"\(`over_zero_delay`, D = ([\d.]+) ns\) "
              r"lies between ([\d.]+) and ([\d.]+) for the checker with three references and "
              r"between ([\d.]+) and ([\d.]+) with four, the largest (without error); ([\d.]+) for "
              r"the digital transform, ([\d.]+) for the reduction and ([\d.]+) to ([\d.]+) for the "
              r"buffer",
              [CELL_DELAY, min(ratio["checker3"])[0], max(ratio["checker3"])[0],
               min(ratio["checker4"])[0],
               max(ratio["checker4"])[0],
               "without error" if all(w.startswith("no error") for w in largest.values())
               else f"with {', '.join(largest.values())}",
               *(max(ratio[d])[0] for d in ("ntt", "reduce")), min(ratio["buffer"])[0],
               max(ratio["buffer"])[0]])
    r.numbers("the glitches: 1 - zero delay / cell delays over the windows of each checker",
              r"The glitches of the logic are ([\d.]+) % to ([\d.]+) % and ([\d.]+) % to "
              r"([\d.]+) % of a checker's energy with cell delays",
              [min(glitch["checker3"]), max(glitch["checker3"]), min(glitch["checker4"]),
               max(glitch["checker4"])])
    delays = sorted({float(row["input_delay_ns"]) for row in rows
                     if row["simulation"] == CELL and row["window"] == "no error, slow"})
    more = [per(cell(d, "no error, slow", x)) / per(cell(d, "no error, slow")) - 1
            for d in ("checker3", "checker4") for x in SENSITIVITY]
    r.numbers("the other delays of the inputs: the windows without error at the cadence of the "
              "array",
              r"With the inputs ([\d.]+) or ([\d.]+) ns after the edge instead of ([\d.]+) ns the "
              r"windows without error take ([\d.]+) and ([\d.]+) nJ \(three references\) and "
              r"([\d.]+) and ([\d.]+) nJ \(four\), up to ([\d.]+) % more",
              [*(x for x in delays if x != CELL_DELAY), CELL_DELAY,
               *(per(cell(d, "no error, slow", x)) for d in ("checker3", "checker4")
                 for x in SENSITIVITY), 100 * max(more)])
    # a protected array: a checker and the buffer without repairs, at the edge
    sums = {}
    for refs, design in ((4, "checker4"), (3, "checker3")):
        for simulation, row_of in ((ZERO, zero), (CELL, cell)):
            parts = [per(row_of(design, "no error, slow")), per(row_of("buffer", 0))]
            sums[refs, simulation] = parts, sum(parts), 100 * sum(parts) / array
    r.numbers("a protected array, four references: its parts, their sum, its share of the array",
              r"\): ([\d.]+) \+ ([\d.]+) = ([\d.]+) nJ per transform with zero delay, ([\d.]+) % "
              r"of the array, and ([\d.]+) \+ ([\d.]+) = ([\d.]+) nJ with cell delays, ([\d.]+) %",
              [*sums[4, ZERO][0], *sums[4, ZERO][1:], *sums[4, CELL][0], *sums[4, CELL][1:]])
    r.numbers("a protected array, three references: the sums and their shares",
              r"with three references ([\d.]+) nJ \(([\d.]+) %\) and ([\d.]+) nJ \(([\d.]+) %\)",
              [*sums[3, ZERO][1:], *sums[3, CELL][1:]])
    r.numbers("the reduction: its shares of the array",
              r"The reduction, which any user of the array needs, adds ([\d.]+) % and ([\d.]+) %",
              [share("reduce", ZERO, ZERO_DELAY, 0), share("reduce", CELL, CELL_DELAY, 0)])
    digital = [per(zero("ntt", BACK_TO_BACK)), per(cell("ntt", BACK_TO_BACK))]
    r.numbers("the digital transform: energy, share of the array, the array over it",
              r"The digital transform takes ([\d.]+) nJ and ([\d.]+) nJ, ([\d.]+) % and ([\d.]+) % "
              r"of the array: the array takes ([\d.]+) and ([\d.]+) times the energy of the "
              r"digital transform",
              [*digital, share("ntt", ZERO, ZERO_DELAY, BACK_TO_BACK),
               share("ntt", CELL, CELL_DELAY, BACK_TO_BACK), *(array / e for e in digital)])
    copies = e10.get("7681, residue, copies as NeuroSim places them", {})
    split = e10.get("7681, sign split, CBD(2)", {})
    verdict = 257 + 533                       # the latest verdict after the first output
    r.numbers("a second pass through the reduction in place of the buffer; the times of the "
              "copies and the sign split (E10.1)",
              r"a second pass of its outputs through the reduction \(([\d.]+) and ([\d.]+) nJ\) "
              r"could take the place of the buffer\. With the copies of E10\.1 \(([\d.]+) ns per "
              r"transform\) and the sign split \(([\d.]+) ns\) the next outputs come before the "
              r"reads of a late verdict are over",
              [per(zero("reduce", 0)), per(cell("reduce", 0)),
               value(copies, "time_per_transform_ns"), value(split, "time_per_transform_ns")])
    times = [value(row, "time_per_transform_ns") / CLOCK_NS for row in (copies, split)]
    r.sentence("at the cadence of one copy the array holds a transform past its verdict and reads; "
               "with the copies and the sign split the next outputs come before those reads end",
               "the next outputs come before the reads of a late verdict are over",
               verdict + 2 + N < PERIOD and all(c < verdict + 2 + N for c in times),
               f"verdict, repairs and reads by {verdict + 2 + N} < {PERIOD} cycles; the copies and "
               f"the sign split every {times[0]:.0f} and {times[1]:.0f} cycles")
    # the two models: the voltages of the Comparison bullet, the parts of the array of E10.1
    models = re.search(r"NeuroSim's model of (\d+) nm at ([\d.]+) V, the circuits here from the "
                       r"library at ([\d.]+) V", text)
    nm, low, high = (models.groups() if models else ("missing", np.nan, np.nan))
    low, high = float(low), float(high)
    residue = e10.get(ARRAY_CASE, {})
    scale = (high / low) ** 2
    periphery = value(residue, "accumulation_per_transform_nJ") + value(residue,
                                                                       "other_per_transform_nJ")
    at_high = value(residue, "adc_per_transform_nJ") + scale * periphery
    r.numbers("the two models, as the Comparison bullet states them",
              r"NeuroSim's at (\d+) nm and ([\d.]+) V, the circuits' that of the library at "
              r"([\d.]+) V", [nm, low, high])
    r.numbers("the logic at the array's voltage; the periphery of the array at the library's "
              "(E10.1: converters, accumulation, other)",
              r"With the logic at ([\d.]+) V every share would be divided by \(([\d.]+)/([\d.]+)\)"
              r"\^2 = ([\d.]+); with the accumulation and the other periphery of the array at "
              r"([\d.]+) V the array would take at least ([\d.]+) nJ \(E10\.1: ([\d.]+) \+ "
              r"\(([\d.]+)/([\d.]+)\)\^2 x \(([\d.]+) \+ ([\d.]+)\); the word lines in its ADC "
              r"part are not scaled\), ([\d.]+) times as much",
              [low, high, low, scale, high, at_high, value(residue, "adc_per_transform_nJ"), high,
               low, value(residue, "accumulation_per_transform_nJ"),
               value(residue, "other_per_transform_nJ"), at_high / array])
    r.numbers("the array with CBD(2) inputs in a sign split (E10.1)",
              r"With CBD\((\d)\) inputs in a sign split the array takes ([\d.]+) nJ and ([\d.]+) "
              r"ns \(E10\.1\), and every share is ([\d.]+) times as high; the array then takes "
              r"([\d.]+) and ([\d.]+) times the energy of the digital transform, whose window has "
              r"uniform inputs; at that time per transform the next outputs come before a verdict "
              r"that takes (\d+) cycles",
              ["2" if split else "missing", value(split, "energy_per_transform_nJ"),
               value(split, "time_per_transform_ns"),
               array / value(split, "energy_per_transform_nJ"),
               *(value(split, "energy_per_transform_nJ") / e for e in digital), verdict])
    # limits
    r.numbers("the hold slack of the new blocks",
              r"the hold slack of the new blocks with an ideal clock is ([\d.]+) ns \(buffer\) and "
              r"([\d.]+) ns \(reduction\)",
              [value(buffer, "hold_slack_ns"), value(reduce_, "hold_slack_ns")])
    mine = max(interconnect_largest(run.text(f"work/sta/{d}.sdf")) for d in DESIGNS)
    theirs = [f"build/E26.1/{d}.sdf" for d in DESIGNS]
    kept = [interconnect_largest(run.text(p)) for p in theirs if run.exists(p)]
    r.numbers("the largest delay from an input port (INTERCONNECT) in the SDF of the five designs",
              r"The delays from the input ports that Icarus does not apply are at most ([\d.]+) ns "
              r"in the SDF", [(mine, *([max(kept)] if len(kept) == len(theirs) else []))])
    idle = {d: [row for row in rows if row["design"] == d and row["window"] == "idle"]
            for d in FROM_E26}
    checkers = [row for d in ("checker3", "checker4") for row in idle[d]]
    r.numbers("at rest: a checker and the digital transform, in their cells and on their clock "
              "nets from the input pin",
              r"Idle, a checker takes ([\d.]+) mW in its cells and ([\d.]+) mW on its clock net "
              r"from the input pin, the digital transform ([\d.]+) mW and ([\d.]+) mW",
              [tuple(value(row, "power_mW") for row in checkers),
               tuple(value(row, "clock_pin_net_mW") for row in checkers),
               tuple(value(row, "power_mW") for row in idle["ntt"]),
               tuple(value(row, "clock_pin_net_mW") for row in idle["ntt"])])
    # the gate ahead of the word gates: its load of clock pins against the limit of its output
    library = run.text(TYPICAL)
    start = library.find(f'cell ("{GATE}")')
    gate = library[start:library.find("\n    cell (", start + 10)]
    pin_c = re.search(r'pin \("CLK"\)[^}]*?\bcapacitance : ([\d.]+)', gate, re.S)
    limit = re.search(r'pin \("GCLK"\).*?\bmax_capacitance : ([\d.]+)', gate, re.S)
    net = run.parsed(DESIGNS["buffer"][1], "connections", connections)
    gates = {pins.get("GCLK"): pins for cell, pins in net.values() if cell.startswith("dlclkp")}
    loads = max((sum(p.get("CLK") == g for p in gates.values()) for g in gates), default=0)
    load = loads * float(pin_c[1]) if pin_c else np.nan
    r.numbers("the gate ahead of the buffer's word gates: the clock pins it drives",
              r"The gate ahead of the buffer's word gates is one `dlclkp_1` on (\d+) clock pins",
              [loads])
    r.sentence("those clock pins are more than the capacitance limit of its output in the library",
               "more than the capacitance limit of its output in the library",
               bool(limit) and load > float(limit[1]),
               f"{loads} x {pin_c[1] if pin_c else '?'} pF = {load:.3f} pF against "
               f"{limit[1] if limit else '?'} pF")
    # the windows of checker3 at the cadence of the array without a repair
    plain_windows = []
    for s in windows["checker3"]:
        if s.simulation == ZERO and s.inputs == EDGE and s.cadence == "slow":
            found, _ = lines_of(run.text(saved(run, s)), {"C": 5, "W": 1})
            verdicts = {line[1] for line in found["C"]}
            if 1 not in verdicts:
                plain_windows.append((s.label, verdicts))
    r.numbers("the windows of checker3 at the cadence of the array without a repair, zero delay",
              r"each with its own inputs, take ([\d.]+) to ([\d.]+) nJ with zero delay",
              [min(per(zero("checker3", w)) for w, _ in plain_windows),
               max(per(zero("checker3", w)) for w, _ in plain_windows)])
    r.sentence("four windows of checker3 at the cadence of the array without a repair: no error "
               "(clean) and three all rejected", "all rejected",
               len(plain_windows) == 4 and sum(v == {0} for _, v in plain_windows) == 1
               and sum(v == {2} for _, v in plain_windows) == 3,
               "; ".join(f"{w}: {sorted(v)}" for w, v in plain_windows))
    # every number of the Record is taken by an item; names in backquotes are not numbers
    plain = re.sub(r"`[^`]*`", lambda m: " " * len(m[0]), body)
    numbers_ = list(NUMBER.finditer(plain))
    left = [m[0] for m in numbers_ if not any(a <= m.start() and m.end() <= b for a, b in r.taken)]
    report.count("Record: every number is checked by an item", len(numbers_), len(left),
                 ", ".join(left[:6]))
    return own


def check_own_line(report, own, planted):
    """The line of the Record on this check, once written, must state what this check finds: its
    totals with the planted errors, the items on the run (this one among them) and the planted
    errors, all caught."""
    if own is None:
        report.count("Record: line on R3 and R4 not written yet", 0, 0, may_be_empty=True)
        return
    stated = re.search(r"\): (\d+) PASS, (\d+) FAIL: (\d+) items on the run, .*?(\d+) planted "
                       r"errors, (all) caught", own[0])
    items = report.passed_items + len(report.failed) + 1
    mine = [report.passed_items + 1 + planted, len(report.failed), items, planted, "all"]
    report.equal("Record: the line on R3 and R4 states the totals of this check",
                 [str(v) for v in mine], list(stated.groups()) if stated else ["missing"] * 5)


# ---- the whole check -----------------------------------------------------------------------

def check(run, facts, quiet=False):
    report = Report(quiet)
    report.say(f"E26.1 independent check of {run.name}")
    windows, tests = facts["windows"], facts["tests"]
    expected = expected_files(run, windows, tests)
    missing = [p for p in expected if not run.exists(p)]
    report.count("files of the run, the plan, the scripts, the reports, the lines, the log, E26 "
                 "and E10.1", len(expected), len(missing), ", ".join(missing[:3]))
    if missing:
        report.total()
        return report
    stored = json.loads(run.text(run.path("config.json")))
    state = {"G1": [], "G2": False, "G3": False, "R0": False, "lines": {}, "tests": {},
             "one verdict more": [],
             "clock mW": {}, "clock loads": {}, "table mismatches": -1, "mine differ": 0}
    check_plan(report, run, stored, facts["plan"])
    state["R0"] = check_vectors_of_e26(report, run, windows)
    check_vectors_of_blocks(report, run)
    check_saved_lines(report, run, windows, tests, facts["decoder"], state)
    check_tooling(report, run, facts)
    rows = table(run, run.path("energy.csv"))
    check_implementation(report, run, state)
    check_my_simulations(report, run, facts, rows, state)
    check_scripts(report, run, windows)
    check_energy(report, run, windows, tests, state)
    logged = check_log(report, run, state)
    gates = check_gates(report, run, stored, logged, state)
    own = check_record(report, run, windows, gates)
    check_own_line(report, own, len(plants(run, facts)))
    return report


# ---- planted errors ------------------------------------------------------------------------

def rewrite_csv(text, change):
    rows = list(csv.reader(io.StringIO(text)))
    note = change(rows)
    out = io.StringIO()
    csv.writer(out, lineterminator="\r\n" if "\r\n" in text else "\n").writerows(rows)
    return out.getvalue(), note


def plant_cell(design, simulation, column, delta):
    def plant(text):
        def change(rows):
            head = rows[0]
            k = next(i for i, r in enumerate(rows) if r[0] == design and r[1] == simulation)
            c = head.index(column)
            old = rows[k][c]
            rows[k][c] = f"{float(old) + delta:.6g}"
            return f"row {k}, {column}: {old} made {rows[k][c]}"
        return rewrite_csv(text, change)
    return plant


def plant_slack(text):
    def change(rows):
        head = rows[0]
        k = next(i for i, r in enumerate(rows) if r[0] == "reduce")
        c = head.index("setup_slack_ns")
        old = rows[k][c]
        rows[k][c] = f"{float(old) + 0.0001:.4f}"
        return f"reduce setup_slack_ns {old} made {rows[k][c]}"
    return rewrite_csv(text, change)


def plant_repair(text):
    lines = text.split("\n")
    k = next(i for i, line in enumerate(lines) if line and int(line, 16) >> 23 & 1)
    value = int(lines[k], 16)
    new = value & ~8191 | ((value & 8191) + 1) % Q
    lines[k] = f"{new:06x}"
    return "\n".join(lines), f"line {k + 1}: repair value {value & 8191} made {new & 8191}"


def plant_vector(text):
    lines = text.split("\n")
    old = int(lines[300], 16)
    lines[300] = f"{(old + 1) % Q:04x}"
    return "\n".join(lines), f"line 301: {old} made {(old + 1) % Q}"


def plant_line(prefix, at):
    """One value of one line of a simulation's output, one more."""
    def plant(text):
        lines = text.split("\n")
        k = [i for i, line in enumerate(lines) if line.startswith(prefix)][at]
        fields = lines[k].split()
        fields[-1] = str(int(fields[-1]) + 1)
        new = " ".join(fields)
        return "\n".join(lines[:k] + [new] + lines[k + 1:]), f"line {k + 1} made '{new[:40]}'"
    return plant


def plant_test(text):
    def change(rows):
        head = rows[0]
        k = next(i for i, r in enumerate(rows) if r[head.index("design")] == "reduce"
                 and r[head.index("simulation")] == CELL)
        c = head.index("mismatches")
        old = rows[k][c]
        rows[k][c] = str(int(old) + 1)
        return f"row {k}, mismatches: {old} made {rows[k][c]}"
    return rewrite_csv(text, change)


def plant_report(text):
    rows = power_rows(text)
    old = f"{rows['Total'][3]:.6e}"
    new = f"{rows['Total'][3] * 1.001:.6e}"
    lines = text.split("\n")
    k = next(i for i, line in enumerate(lines) if line.startswith("Total "))
    lines[k] = lines[k].replace(old, new, 1)
    return "\n".join(lines), f"total power {old} made {new}"


def plants(run, facts):
    reduce_cell = next(s for s in facts["windows"]["reduce"] if s.simulation == CELL)
    checker = next(s for s in facts["windows"]["checker4"] if s.simulation == CELL)
    return [("a power value of energy.csv", run.path("energy.csv"),
             plant_cell("buffer", CELL, "power_mW", 0.001)),
            ("a repair of the buffer's vectors", run.path("rtl/buffer_f_2.hex"), plant_repair),
            ("a slack of implementation.csv", run.path("implementation.csv"), plant_slack),
            ("a coefficient of a window of E26", run.path("rtl/power_4_2_y.hex"), plant_vector),
            ("a share of comparison.csv", run.path("comparison.csv"),
             plant_cell("checker3", ZERO, "share_of_array", 0.0001)),
            ("an output the run kept of the reduction with cell delays", saved(run, reduce_cell),
             plant_line("R ", 1000)),
            ("a verdict latency the run kept of a checker with cell delays", saved(run, checker),
             plant_line("C ", 2)),
            ("a mismatch count of functional.csv", run.path("functional.csv"), plant_test),
            ("a power report of the reduction", reduce_cell.report, plant_report)]


def selftest(report, run, facts, before):
    report.say("P. planted errors, one at a time, in copies in the work folder")
    for number_, (what, path, change) in enumerate(plants(run, facts)):
        try:
            copy, note = run.planted(path, change, number_)
        except (LookupError, StopIteration, IndexError) as reason:
            report.say(f"  not planted: {what}: {reason}")
            continue
        failed = [t for t in check(copy, facts, quiet=True).failed if t not in before]
        report.count(f"planted {what} ({note}): caught", 1, int(not failed),
                     f"by {len(failed)} items: " + "; ".join(t[:60] for t in failed[:3]))


# ---- main ----------------------------------------------------------------------------------

def escaped_test(work, run):
    """The reduction with cell delays and the delays of its clock gates left in the SDF: the gated
    clock of u_cg1 (an escaped name) must rise its SDF delay after the clock."""
    sdf = (work / "sdf" / "reduce_gates_kept.sdf").read_text()
    delay = float(re.search(r"\(INSTANCE u_cg1\\\.u_icg\)\n\s*\(DELAY\n\s*\(ABSOLUTE\n\s*\(IOPATH "
                            r"CLK GCLK \(([\d.]+):", sdf)[1])
    sim = Sim("reduce", 0, "escaped names", CELL, EDGE, CELL_DELAY,
              [f"+S={run.path('rtl/reduce_s.hex')}", f"+D={CELL_DELAY:g}"], N)
    key = simulate(sim, work, True, sdf_name="reduce_gates_kept.sdf", vcd_kept=True)
    vcd_path = work / "sim" / key / "activity.vcd"
    if not vcd_path.is_file():                           # taken again without its activity
        shutil.rmtree(work / "sim" / key)
        key = simulate(sim, work, True, sdf_name="reduce_gates_kept.sdf", vcd_kept=True)
    vcd = vcd_path.read_text()
    codes = {name: code for code, name in re.findall(r"\$var wire 1 (\S+) (\S+) \$end", vcd)}

    def rises(code):
        t, out, last = 0, [], None
        for line in vcd.split("$enddefinitions", 1)[1].splitlines():
            if line.startswith("#"):
                t = int(line[1:])
            elif line[1:] == code and line[:1] in ("0", "1"):
                if line[0] == "1" and last == "0":
                    out.append(t)
                last = line[0]
        return out
    clock = rises(codes.get("clk", "?"))
    gated = rises(codes.get("\\u_cg1.gclk", "?"))
    after = sorted({g - max(c for c in clock if c <= g) for g in gated}) if gated and clock else []
    return delay, after[0] / 1000 if len(after) == 1 else np.nan, \
        ", ".join(f"{a / 1000:g} ns" for a in after) or "never"


def prepare(run, work, chosen_text, jobs, reuse, simulations=True):
    """My timing, delays and simulations (unless simulations is False: those in the work folder);
    what the check needs to know about them."""
    rtl = run.path("rtl")
    rows = table(run, run.path("energy.csv")) if run.exists(run.path("energy.csv")) else []
    labels = {}
    for design in NEW:
        seen = list(dict.fromkeys(r["window"] for r in rows if r["design"] == design))
        labels.update({(design, k): label for k, label in enumerate(seen)})
    windows, tests, plan, names = all_simulations(rtl, labels)
    chosen = []
    for item in chosen_text.split(";"):
        design, label = item.split(":", 1)
        found = [s for s in windows[design] if s.label == label]
        if not found:
            raise SystemExit(f"no window '{label}' of {design}")
        chosen += found
    mine = windows["reduce"] + windows["buffer"] + tests + chosen
    text, removed, tied = strip_timing_checks((ROOT / CELL_MODELS).read_text())
    work.mkdir(parents=True, exist_ok=True)
    (work / "cells_timing.v").write_text(text)
    sdf = {}
    for design in DESIGNS:
        my_timing(design, work)
        sdf[design] = icarus_delays(design, work)
    icarus_delays("reduce", work, zero_gates=False)
    if simulations:
        with ThreadPoolExecutor(max(1, jobs)) as pool:
            keys = list(pool.map(lambda s: simulate(s, work, reuse), mine))
        test = escaped_test(work, run)
    else:
        keys = [s.name for s in mine]
        test = None
    decoder = runpy.run_path(str(ROOT / E26_CHECK))
    return {"windows": windows, "tests": tests, "labels": labels, "names": names, "mine": mine,
            "keys": keys, "sdf": sdf, "models": (removed, tied), "decoder": decoder,
            "escaped test": test,
            "plan": runpy.run_path(str(ROOT / PLAN)) if (ROOT / PLAN).is_file() else {}}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="results/E26.1/<run>")
    parser.add_argument("--work", required=True, help="folder for builds, delays and activity")
    parser.add_argument("--windows", default=DEFAULT_WINDOWS,
                        help="windows of E26 to simulate again: design:label;design:label")
    parser.add_argument("--jobs", type=int, default=1, help="simulations side by side")
    parser.add_argument("--reuse", action="store_true",
                        help="take simulations already in the work folder")
    parser.add_argument("--selftest", action="store_true",
                        help="plant one error at a time in copies; each must be caught")
    arguments = parser.parse_args()
    folder = Path(arguments.run).resolve()
    work = Path(arguments.work).resolve()
    os.chdir(ROOT)
    folder = Path(os.path.relpath(folder))
    target = folder / "independent_check.txt"
    target.unlink(missing_ok=True)
    run = Run(folder, work)
    facts = prepare(run, work, arguments.windows, arguments.jobs, arguments.reuse)
    report = check(run, facts)
    if arguments.selftest:
        selftest(report, run, facts, set(report.failed))
    report.total()
    target.write_text("\n".join(report.lines) + "\n")
    sys.exit(0 if report.passed else 1)


if __name__ == "__main__":
    main()
