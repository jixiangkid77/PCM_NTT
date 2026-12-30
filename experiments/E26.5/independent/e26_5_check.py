"""Independent check of E26.5, from its protocol, the two netlists of the digital transform and the
reports of a run.

I read the netlist and the laid-out circuit with my own reader and divide their cells into the parts
of the protocol by the connections alone: which clock gate stands behind a flip-flop, what a cell
reaches, and what it depends on. The names of the cells serve only to confirm the result. The power
of every cell comes from the reports that the run left in the build folder, which is not in the
repository; their sums are held against the reports of E26.1 and E26.3. With --simulate I need none
of them: I simulate the first of the four transforms with my own bench and delays, before and with
the layout, and take the power of every cell from my own activity. The tables are then formed again,
and every number of the Record is traced. With --macro I read the library file of the published
memory. No code and no parameter file of the experiment is imported; the reader of netlists, the
bench and the timing come from the independent checks of E26.2 and E26.3, how reports are read and
tables compared from that of E26.1. With --selftest I plant one error at a time in copies (in the
work folder) and each must be caught.

    python3 -B experiments/E26.5/independent/e26_5_check.py --run results/E26.5/<run> \\
        --work <folder for what I build> [--simulate] [--reuse] [--macro <library file>] [--selftest]

What I check:
 A. files, scripts, inputs and outputs of the window;
 B. the division of the cells;
 C. parts.csv from the power of every cell (R0);
 D. the same from my own simulations;
 E. shares.csv and storage.csv;
 F. log and gate;
 G. the Record (R4).
"""
import argparse
import collections
import importlib.util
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


D = load_module("experiments/E26.3/independent/e26_3_check.py", "e26_3_check")
B = load_module("experiments/E26.2/independent/e26_2_check.py", "e26_2_check")
C = D.C
number, table = C.number, C.table

PROTOCOL = "experiments/E26.5/E26_5_protocol.md"
SCRIPTS, BUILD = "synth/E26.5", "build/E26.5"
E10_1 = "results/E10.1/20261226_0226/per_transform.csv"
E26_1, E26_3 = "results/E26.1/20261226_1439", "results/E26.3/20261229_1815"
NETLIST, ROUTED = "synth/E26/out/ntt_gated.v", "synth/E26.3/out/digital_transform_routed.v"
TIMING = f"{SCRIPTS}/out/ntt_timing.txt"
WINDOW = "ntt_0_cell_delays_edge_0.35ns"
LINES = f"rtl/sim_{WINDOW}.txt"
STATES = {"before": NETLIST, "layout": ROUTED}
RAW = {s: f"{BUILD}/power_{s}.txt" for s in STATES}
EARLIER = {"before": "synth/E26.1/out/ntt_power_0_cell_delays_edge_0.35ns.txt",
           "layout": f"synth/E26.3/out/digital_transform_power_{WINDOW}.txt"}
SPEF = f"{E26_3}/records/digital_transform.spef"

CLOCK_NS, VDD, Q, N, BITS = 10, 1.8, 7681, 256, 13
TRANSFORM, TRANSFORMS = 1286, 4                         # cycles of a transform, transforms in the window
CYCLES = TRANSFORM * TRANSFORMS
MACROS, EDGE_PJ = 2, 9.589466
NEAR = 0.01                                             # one transform of mine against the mean of the four

WORDS, GATES, TREE = "words", "clock gates of the words", "clock tree of the words"
DATA, SELECT, READ, CHOOSE = "write data", "write select", "read multiplexers", "read select"
REGISTERS, LOGIC = "butterfly, control and ports: registers", "butterfly, control and ports: logic"
OTHER, PIN = "clock gates and clock tree of the rest", "net of the clock pin"
STORAGE, REST = (WORDS, GATES, TREE, DATA, SELECT, READ, CHOOSE), (REGISTERS, LOGIC, OTHER)
PARTS = (*STORAGE, *REST)
GROUPS = {"Sequential": (WORDS, REGISTERS), "Combinational": (DATA, SELECT, READ, CHOOSE, LOGIC), "Clock": (GATES, TREE, OTHER)}
GATE_R0 = "R0_energies_of_E26_1_and_E26_3"

# the rows of shares.csv: the check, its circuit and its window in energy.csv of E26.3
CHECKS = {"three references, no error": (D.C3, f"{D.CLEAN}, slow"), "three references, one error": (D.C3, f"{D.ONE}, slow"),
          "four references, no error": (D.C4, f"{D.CLEAN}, slow"), "four references, one error": (D.C4, f"{D.ONE}, slow"),
          "four references, two errors": (D.C4, f"{D.PAIR}, slow")}


# ---- the division of the cells -------------------------------------------------------------

class Division:
    """The cells of a netlist by the definitions of the protocol. `loads` are the pins that a cell
    drives; a diode that protects a gate in manufacture reads nothing and is no load."""

    def __init__(self, netlist):
        n = self.netlist = netlist
        self.tree = D.ClockTree(n)
        behind = self.tree.sinks()
        # a word is a clock gate with as many clock pins behind it as a word has bits
        gates = {g for g, pins in behind.items() if pins == BITS}
        words = {c for c, _ in self.tree.pins if n.of(c).is_flop and self.tree.root(c) in gates}
        self.logic = {c for c in n.cells if not n.of(c).clock and c not in self.tree.buffers}
        ports = {n.net(b) for direction, bits in n.ports.values() if direction == "output" for b in bits}
        self.loads, self.sources = {}, {}
        for name, (_, pins) in n.cells.items():
            nets = [n.net(pins[p]) for p in n.of(name).outputs if pins.get(p) is not None]
            self.loads[name] = [(c, p) for b in nets for c, p in n.loads.get(b, ()) if n.of(c).outputs]
            self.loads[name] += [("a port", b) for b in nets if b in ports]
            self.sources[name] = [n.driver.get(n.net(pins[p]), ("nothing",))[0] for p in n.of(name).inputs
                                  if pins.get(p) is not None]
        data, enable = {(w, "D") for w in words}, {(g, "GATE") for g in gates}
        self.depends = self.closure(lambda c: self.sources[c], lambda c: c in words, any)
        reads = {c for c in self.logic if self.depends[c]}
        back = self.closure(lambda c: [k for k, _ in self.loads[c]], lambda c: c in words or c in gates, any)
        reads -= {c for c in reads if back[c]}
        parts = {WORDS: words, GATES: gates, READ: reads,
                 TREE: self.reach_only(self.tree.buffers, {(w, "CLK") for w in words} | {(g, "CLK") for g in gates}),
                 DATA: self.reach_only(self.logic, data), SELECT: self.reach_only(self.logic, enable),
                 CHOOSE: self.reach_only(self.logic - reads, {(c, p) for c in reads for p in n.of(c).inputs}),
                 REGISTERS: {c for c in n.cells if n.of(c).is_flop} - words}
        self.to_both = self.reach_only(self.logic, data | enable) - parts[DATA] - parts[SELECT]
        clock = {c for c in n.cells if n.of(c).is_gate} | self.tree.buffers
        parts[OTHER] = clock - gates - parts[TREE]
        parts[LOGIC] = self.logic - reads - parts[DATA] - parts[SELECT] - parts[CHOOSE]
        self.parts = parts

    def closure(self, following, ends, how):
        """For every cell of the logic whether any or all of what follows it are ends, or lead to them
        through logic alone."""
        found = {}
        for first in self.logic:
            stack = [first]
            while stack:
                cell = stack[-1]
                if cell in found:
                    stack.pop()
                    continue
                after = following(cell)
                missing = [c for c in after if c in self.logic and c not in found and not ends(c)]
                if missing:
                    stack += missing
                    continue
                found[cell] = bool(after) and how(ends(c) or found.get(c, False) for c in after)
                stack.pop()
        return found

    def reach_only(self, cells, ends):
        """The cells that reach nothing but the pins in `ends`, directly or through each other."""
        found = {c: bool(self.loads[c]) for c in cells}
        changed = True
        while changed:
            changed = False
            for cell in cells:
                if found[cell] and not all(pin in ends or found.get(pin[0], False) for pin in self.loads[cell]):
                    found[cell] = False
                    changed = True
        return {c for c in cells if found[c]}

    def bank(self, cell):
        """The bank of a word or of its clock gate, by the name of the gate."""
        gate = cell if self.netlist.of(cell).is_gate else self.tree.root(cell)
        found = re.match(r"(u_b[01])\.g_word\[(\d+)\]\.", gate)
        return found[1] if found else None

    def banks_behind(self):
        """For every read multiplexer the banks that it depends on."""
        known = {}

        def of(cell):
            if cell in self.parts[WORDS]:
                return frozenset([self.bank(cell)])
            if cell not in self.parts[READ]:
                return frozenset()
            if cell not in known:
                known[cell] = frozenset().union(*map(of, self.sources[cell]))
            return known[cell]
        for cell in self.parts[READ]:
            of(cell)
        return known

    def data_sources(self):
        """What drives the data input of every bit of the words, seen through buffers: {(what drives
        it, bank): number of words}."""
        n = self.netlist
        return collections.Counter((n.source(n.cells[c][1]["D"]), self.bank(c)) for c in self.parts[WORDS])


CELL_POWER = re.compile(r"^ *(-?[\d.]+e[-+]\d+) +(-?[\d.]+e[-+]\d+) +(-?[\d.]+e[-+]\d+) +(-?[\d.]+e[-+]\d+) (\S+)$", re.M)


def cell_powers(text):
    """The power of every cell (mW) of a report with a line for each."""
    return {m[5].replace("\\", ""): float(m[4]) * 1e3 for m in CELL_POWER.finditer(text)}


def energy_nj(mw, cycles=CYCLES, transforms=TRANSFORMS):
    return mw * cycles * CLOCK_NS / 1000 / transforms


# ---- my simulations ------------------------------------------------------------------------

def simulate(state, work, netlist, x):
    """The first transform of the window with my bench and my delays, and the power of every cell."""
    folder = work / state / "sim"
    if state == "before":
        B.my_timing(D.DIGITAL, work / state, True)
        sdf = work / state / "sta" / B.slug(D.DIGITAL) / "icarus.sdf"
        inputs, head = [NETLIST], C.sta_head(C.TYPICAL, NETLIST, "ntt_top", CLOCK_NS)
    else:
        circuit = D.CIRCUITS[D.DIGITAL]
        circuit.spef = SPEF
        D.my_timing(circuit, work / state)
        sdf = work / state / "sta" / circuit.slug / "delays.sdf"
        inputs, head = [ROUTED, SPEF], D.sta_lines(circuit, C.TYPICAL, constraints=False)
    drive, _ = D.digital_drive(netlist, x, TRANSFORM, False)
    lines, bench = drive.lines(), drive.bench()
    same, done, marks = D.same_inputs(folder, [*inputs, sdf, C.CELL_MODELS], lines + bench + str(drive.window))
    if same:
        return
    (folder / "bench.v").write_text(bench)
    (folder / "events.txt").write_text(lines)
    (folder / "cells_timing.v").write_text(C.strip_timing_checks((ROOT / C.CELL_MODELS).read_text())[0])
    if state == "layout":
        (folder / "wires.sdf").write_text(D.Delays(sdf.read_text()).for_the_simulation())
        sdf = folder / "wires.sdf"
    vvp, vcd = folder / "sim.vvp", folder / "activity.vcd"
    C.sh(["iverilog", "-g2012", "-gspecify", "-s", "bench", "-o", str(vvp), C.PRIMITIVES, str(folder / "cells_timing.v"),
          STATES[state], str(folder / "bench.v")])
    out, err = C.sh(["vvp", "-n", str(vvp), f"+SDF={sdf}", f"+EVENTS={folder}/events.txt", f"+FROM={drive.window[0]}",
                     f"+TO={drive.window[1]}", f"+VCD={vcd}"])
    (folder / "out.txt").write_text(out)
    # an instance whose name holds a dot is first not found, then found by its whole name (E26.1)
    (folder / "messages.txt").write_text("\n".join(
        line for line in (out + err).splitlines() if "SDF" in line and "Cannot find" not in line))
    script = folder / "power.tcl"
    script.write_text("\n".join(head + [f"read_vcd -scope bench/DUT {vcd}", "report_activity_annotation", "report_power -digits 8",
                                        "report_power -instances [get_cells *] -digits 10"]) + "\n")
    C.sh(["sta", "-no_splash", "-exit", str(script)], folder / "power.txt")
    counts, _ = D.toggles(vcd)
    gates = {c: counts.get(netlist.net(netlist.cells[c][1]["GCLK"]), 0) for c in netlist.cells if netlist.of(c).is_gate}
    (folder / "gates.json").write_text(json.dumps(gates) + "\n")
    for path in (vvp, vcd, folder / "cells_timing.v"):
        path.unlink()
    done.write_text(json.dumps(marks) + "\n")


def prepare(run, work, simulated, reuse):
    if not reuse:
        for part in (*STATES, "planted"):
            shutil.rmtree(work / part, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    library = D.read_library(C.TYPICAL)
    if simulated:
        x = C.words(run, run.path("rtl/power_ntt_x.hex")).reshape(-1, N)[:1]
        for state, path in STATES.items():
            simulate(state, work, D.netlist_of(run, path, library), x)
            print(f"    simulated: {state}", file=sys.stderr, flush=True)
    return {"library": library, "simulated": simulated}


# ---- A: files, scripts, inputs and outputs -------------------------------------------------

HASHES = "config.json: the files named there are unchanged"


def log_name(run):
    return f"logs/E26.5/E26.5_{run.name}.log"


def expected_files(run):
    files = [run.path(f) for f in ("parts.csv", "shares.csv", "storage.csv", "config.json", "rtl/power_ntt_x.hex", LINES)]
    files += [PROTOCOL, log_name(run), NETLIST, ROUTED, TIMING, *EARLIER.values(), C.TYPICAL, E10_1]
    files += [f"{SCRIPTS}/{f}.tcl" for f in ("power_before", "power_layout", "timing_ntt")]
    files += [f"{E26_1}/{f}" for f in ("rtl/power_ntt_x.hex", f"{LINES}", "energy.csv")]
    return files + [f"{E26_3}/{f}.csv" for f in ("energy", "timing", "paths")]


def scripts_expected():
    """The commands of the two power scripts as the protocol describes the flow."""
    def script(path, *more):
        return [f"read_liberty {C.TYPICAL}", f"read_verilog {path}", "link_design ntt_top",
                "create_clock -name clk -period 10 [get_ports clk]", *more,
                f"read_vcd -scope tb_ntt_edge/DUT {BUILD}/sim_{WINDOW}.vcd", "report_power -digits 8",
                "report_power -instances [get_cells *] -digits 10"]
    return {"power_before": script(NETLIST),
            "power_layout": script(ROUTED, "set_propagated_clock [all_clocks]", "read_spef build/E26.3/digital_transform.spef")}


def result_lines(text):
    return [line for line in text.splitlines() if line.strip() and "SDF" not in line]


def check_window(report, run, state):
    report.say("A. files, scripts, inputs and outputs of the window")
    config = json.loads(run.text(run.path("config.json")))
    files = config.get("files", {})
    report.count(HASHES, len(files), sum(C.sha256_of(run.where(p)) != h for p, h in files.items()))
    plan = config.get("config", {})
    report.equal("config.json: the checks, the window, the netlist, the earlier runs and the macros are those of the protocol",
                 [*CHECKS.values(), D.BACK_TO_BACK, NETLIST, E26_1, E26_3, MACROS, EDGE_PJ],
                 [*(tuple(plan.get("CHECKS", {}).get(k, ())) for k in CHECKS), plan.get("WINDOW"), plan.get("E26_1_NETLIST"),
                  plan.get("E26_1_RUN"), plan.get("E26_3_RUN"), plan.get("MACROS"), plan.get("MACRO_EDGE_PJ")])
    want = scripts_expected()
    report.equal("the scripts of the power, before and with the layout", list(want.values()),
                 [C.script_lines(run.text(f"{SCRIPTS}/{name}.tcl")) for name in want])
    timing = C.script_lines(run.text(f"{SCRIPTS}/timing_ntt.tcl"))
    needed = [f"read_verilog {NETLIST}", "set_input_delay 0 -clock clk $ins", "set_output_delay 0 -clock clk [all_outputs]",
              f"set_load {C.LOAD} [all_outputs]", f"set_driving_cell -lib_cell {C.DRIVE} $ins",
              f"write_sdf -divider . -digits 4 {BUILD}/ntt.sdf"]
    report.count("the script of the timing: netlist, ports at the clock edge, delays", len(needed), len(set(needed) - set(timing)))
    x = C.words(run, run.path("rtl/power_ntt_x.hex")).reshape(-1, N)
    report.equal("the inputs are those of E26.1", C.words(run, f"{E26_1}/rtl/power_ntt_x.hex").tolist(), x.ravel().tolist())
    state["x"] = x
    report.count("they are residues, four transforms, and no pattern: every sixteenth of the range is there", x.size,
                 int(np.count_nonzero((x < 0) | (x >= Q)) + (x.shape != (TRANSFORMS, N))
                     + 16 - len(set((x.ravel() * 16 // Q).tolist()))))
    model = D.transform(x, N)
    text = run.text(run.path(LINES))
    found = [[int(v) for v in line.split()[1:]] for line in result_lines(text) if line.startswith("Y ")]
    good = len(found) == TRANSFORMS and all(len(row) == N + 1 for row in found)
    wrong = N * TRANSFORMS if not good else int(np.count_nonzero(np.array(found)[:, 1:] != model))
    report.count("every output that the run kept against my transform", N * TRANSFORMS, wrong)
    state["outputs"] = wrong
    tail = [line.split() for line in result_lines(text) if line[0] in "TW"]
    report.equal("the cycles that it printed: every transform and the window",
                 [["T", str(k), str(TRANSFORM)] for k in range(TRANSFORMS)] + [["W", str(CYCLES)]], tail)
    report.equal("the lines are those of E26.1 for the same window", result_lines(run.text(f"{E26_1}/{LINES}")), result_lines(text),
                 "one file for both simulations: that with the layout, the later one")


# ---- B: the division -----------------------------------------------------------------------

def check_division(report, run, facts, state):
    report.say("B. the cells of the digital transform, divided by the connections")
    rows = table(run, run.path("parts.csv"))
    divided = state["divided"] = {}
    for s, path in STATES.items():
        key = path, "division"
        if key not in run.memo:
            run.memo[key] = Division(D.netlist_of(run, path, facts["library"]))
        d = divided[s] = run.memo[key]
        cells = [c for p in PARTS for c in d.parts[p]]
        report.count(f"{s}: every cell stands in one part", len(d.netlist.cells),
                     len(set(d.netlist.cells) ^ set(cells)) + len(cells) - len(set(cells)))
        report.equal(f"{s}: parts.csv, the cells of every part", [[p, str(len(d.parts[p]))] for p in PARTS] + [[PIN, "0"]],
                     [[r["part"], r["cells"]] for r in rows if r["netlist"] == s])
        named = {c for c in d.netlist.cells if re.search(r"g_word\[\d+\]\.u_cg\.u_icg$", c)}
        words = collections.Counter(d.bank(c) for c in d.parts[WORDS])
        report.equal(f"{s}: the clock gates that I take for those of words carry the names of words, 128 in each bank",
                     [sorted(named), {"u_b0": 128 * BITS, "u_b1": 128 * BITS}], [sorted(d.parts[GATES]), dict(words)])
    report.equal("parts.csv: storage and rest", [["storage"] * len(STORAGE) + ["rest"] * len(REST) + ["storage and rest"]] * 2,
                 [[r["of"] for r in rows if r["netlist"] == s] for s in STATES])
    before, after = divided["before"], divided["layout"]
    moved = [c for p in PARTS for c in before.parts[p] if c not in after.parts[p]]
    report.count("every cell of the netlist stands in the same part with the layout", len(before.netlist.cells), len(moved),
                 ", ".join(moved[:3]))
    new = {p: [c for c in after.parts[p] if c not in before.netlist.cells] for p in PARTS}
    kinds = collections.Counter("diode" if not after.netlist.of(c).outputs else "buffer" if after.netlist.of(c).is_buffer
                                else "other" for cells in new.values() for c in cells)
    report.count("what the layout adds are buffers and diodes", sum(kinds.values()), kinds["other"],
                 "; ".join(f"{p}: {len(c)}" for p, c in new.items() if c) + f"; {kinds['diode']} of them diodes")
    for s, d in divided.items():
        report.say(f"    {s}: {len(d.to_both)} cells lead to data and to enables of words and to nothing else; they stand in the rest")


# ---- C: the energies -----------------------------------------------------------------------

def pin_net_mw(run, s, division, library):
    """C V^2 f of the net at the clock pin: its wires and the mean of rise and fall of its loads."""
    n = division.netlist
    pins = sum(sum(n.of(c).load[p]) / 2 for c, p in n.loads[n.net(("clk", None))])
    wire = wires_of(run).get(("clk", None), 0.0) if s == "layout" else 0.0
    return (pins + wire) * VDD ** 2 / CLOCK_NS


def wires_of(run):
    if run.exists(SPEF):
        return D.seen(run, SPEF, "wires", D.wire_capacitance)
    return {}


def check_parts(report, run, facts, state):
    report.say("C. parts.csv from the power of every cell (R0)")
    rows = {(r["netlist"], r["part"]): r for r in table(run, run.path("parts.csv"))}
    printed = state["parts"] = {k: number(r["energy_nJ"]) for k, r in rows.items()}
    e26_3 = {(r["name"], r["window"]): r for r in table(run, f"{E26_3}/energy.csv")}
    row = e26_3["ntt", D.BACK_TO_BACK]
    earlier = {"before": number(row["before_each_nJ"]), "layout": number(row["energy_each_nJ"])}
    pins = {"before": C.clock_net(run.text(TIMING))[0] * VDD ** 2 / CLOCK_NS,
            "layout": next(number(r["clock_pin_net_mW"]) for r in table(run, f"{E26_3}/timing.csv") if r["circuit"] == D.DIGITAL)}
    state["pin mW"], state["exact"], state["whole"], good = pins, {}, {}, True
    for s, d in state["divided"].items():
        own = pin_net_mw(run, s, d, facts["library"])
        if s == "before" or run.exists(SPEF):
            report.close(f"{s}: the net of the clock pin (mW), my sum over its pins and wires against the timing report", own, pins[s],
                         2e-3, f"{own:.5f} and {pins[s]:.5f}", relative=True)
        old = C.power_rows(run.text(EARLIER[s]))
        table_parts = {p: printed.get((s, p), np.nan) for p in (*PARTS, PIN)}
        report.close(f"{s}: the parts of parts.csv add up to the flip-flops, the logic and the clock network of the report of "
                     f"{'E26.1' if s == 'before' else 'E26.3'} (nJ)", [energy_nj(old[g][3] * 1e3) for g in GROUPS],
                     [sum(table_parts[p] for p in parts) for parts in GROUPS.values()], 3e-3)
        whole = energy_nj(old["Total"][3] * 1e3 + pins[s])
        report.close(f"{s}: with the net of the clock pin they are the energy of a transform of E26.1 and E26.3 (nJ)",
                     [whole, earlier[s]], [sum(table_parts.values())] * 2, 7e-3, f"{earlier[s]:.4f} nJ")
        exact = {p: table_parts[p] for p in PARTS}
        if run.exists(RAW[s]):
            text = run.text(RAW[s])
            power = cell_powers(text)
            report.count(f"{s}: the report has the power of every cell of the netlist and of no other", len(power),
                         len(set(power) ^ set(d.netlist.cells)))
            groups = C.power_rows(text)
            report.close(f"{s}: its groups are those of the earlier report (mW)", [old[g][3] * 1e3 for g in (*GROUPS, "Total")],
                         [groups[g][3] * 1e3 for g in (*GROUPS, "Total")], 3e-6, relative=True)
            report.close(f"{s}: its lines, by my division, add up to its groups (mW)",
                         [sum(power.get(c, 0) for p in parts for c in d.parts[p]) for parts in GROUPS.values()],
                         [groups[g][3] * 1e3 for g in GROUPS], 1e-5, relative=True)
            exact = {p: energy_nj(sum(power.get(c, 0) for c in d.parts[p])) for p in PARTS}
            state.setdefault("power", {})[s] = power
        else:
            report.say(f"    {s}: the report with the power of every cell is not here; my own simulation takes its place")
            if not facts["simulated"]:
                report.count(f"{s}: the power of every cell, from the report of the run or with --simulate", 1, 1, "neither is here")
        exact[PIN] = energy_nj(pins[s])
        total = sum(exact.values())
        good &= abs(total - earlier[s]) < 1e-3 * earlier[s]
        report.close(f"{s}: parts.csv, the energy of every part (nJ)", [exact[p] for p in (*PARTS, PIN)],
                     [table_parts[p] for p in (*PARTS, PIN)], 0.5e-3 + 1e-6)
        report.close(f"{s}: parts.csv, its share", [exact[p] / total for p in (*PARTS, PIN)],
                     [number(rows.get((s, p), {}).get("share")) for p in (*PARTS, PIN)], 0.5e-4 + 1e-7)
        # the net of the clock pin is divided by the pins that it drives
        n = d.netlist
        first = [c for c, _ in n.loads[n.net(("clk", None))]]
        mine = sum(c in d.parts[GATES] or c in d.parts[TREE] or c in d.parts[WORDS] for c in first) / len(first)
        state["whole"][s] = total
        state["exact"][s] = exact
        state.setdefault("storage", {})[s] = sum(exact[p] for p in STORAGE) + mine * exact[PIN]
        state.setdefault("pin share", {})[s] = mine
    state["R0"] = good and not state["outputs"]


# ---- D: my simulations ---------------------------------------------------------------------

def check_mine(report, run, facts, state):
    if not facts["simulated"]:
        return
    report.say("D. the first transform with my own bench and delays, and the power of every cell from my activity")
    wrong, values, pins, messages = 0, 0, [0, 0], 0
    state["pulses"] = {}
    for s, d in state["divided"].items():
        n = d.netlist
        drive, read = D.digital_drive(n, state["x"][:1], TRANSFORM, False)
        got = read(drive.read(run.text(f"work/{s}/sim/out.txt")))
        model = D.transform(state["x"][:1], N)
        values += model.size
        wrong += model.size if got.shape != model.shape else int(np.count_nonzero(got != model))
        messages += bool(run.text(f"work/{s}/sim/messages.txt").strip())
        text = run.text(f"work/{s}/sim/power.txt")
        found = [int(v) for v in re.findall(r"^(?:vcd|unannotated) +(\d+)", text, re.M)]
        pins = [a + b for a, b in zip(pins, found if len(found) == 2 else [0, 1])]
        power = cell_powers(text)
        mine = {p: energy_nj(sum(power.get(c, 0) for c in d.parts[p]), TRANSFORM, 1) for p in PARTS}
        if s not in state.get("power", {}):
            state.setdefault("power", {})[s] = power
        theirs = {p: state["parts"].get((s, p), np.nan) for p in PARTS}
        deviation = {p: mine[p] / theirs[p] - 1 for p in PARTS if theirs[p]}
        report.close(f"{s}: the energy of every part (nJ), one transform of mine against the mean of the four in parts.csv, within "
                     f"{100 * NEAR:g} %", [mine[p] for p in PARTS], [theirs[p] for p in PARTS], [NEAR * mine[p] + 1e-3 for p in PARTS],
                     f"largest deviation {100 * max(deviation.values(), key=abs):+.1f} %, "
                     f"{max(deviation, key=lambda p: abs(deviation[p]))}; "
                     f"all cells {100 * (sum(mine.values()) / sum(theirs.values()) - 1):+.2f} %")
        part = sum(mine[p] for p in STORAGE), sum(theirs[p] for p in STORAGE)
        report.close(f"{s}: storage without the net of the clock pin (nJ), within 1 %", part[0], part[1], 1e-2,
                     f"{part[0]:.2f} and {part[1]:.2f}", relative=True)
        gates = json.loads(run.text(f"work/{s}/sim/gates.json"))
        state["pulses"][s] = collections.Counter()
        for c in d.parts[GATES]:
            state["pulses"][s][d.bank(c)] += gates[c] / 2
    report.count("the outputs of my simulations are those of my transform", values, wrong)
    report.count("every pin has its activity from the simulation, and the simulator takes every delay without an error", sum(pins),
                 pins[1] + messages)
    # N words are loaded and N are written back in each of the eight stages, half of them in each bank
    report.equal("the clock gates of the words open once for every word written, no other gate beside it: pulses in each bank",
                 [{"u_b0": 9 * N / 2, "u_b1": 9 * N / 2}] * 2, [dict(p) for p in state["pulses"].values()])


# ---- E: shares.csv and storage.csv ---------------------------------------------------------

def macro_nj(clocks):
    """The macros with `clocks` of their clocks running over the cycles of a transform, two edges a cycle."""
    return MACROS * clocks * 2 * TRANSFORM * EDGE_PJ / 1000


def check_shares(report, run, facts, state):
    report.say("E. shares.csv and storage.csv")
    energy = {(r["circuit"], r["window"]): r for r in table(run, f"{E26_3}/energy.csv")}
    shares, state["shares"], state["check"] = [], {}, {}
    for s, column in (("before", "before_each_nJ"), ("layout", "energy_each_nJ")):
        whole, storage = state["whole"][s], state["storage"][s]
        for name, key in CHECKS.items():
            e = number(energy.get(key, {}).get(column))
            state["check"][s, name] = e
            state["shares"][s, name] = e / whole, e / (whole - storage)
            shares.append([s, name, e, whole, storage, *state["shares"][s, name]])
    rows = table(run, run.path("shares.csv"))
    report.equal("shares.csv: every check before and with the layout", [r[:2] for r in shares], [[r["netlist"], r["check"]] for r in rows])
    if len(rows) == len(shares):
        columns = ("check_nJ", "digital_transform_nJ", "storage_nJ", "share_of_the_digital_transform", "share_if_storage_cost_nothing")
        limit = [0.5e-2 + 1e-4] * 3 + [0.5e-4 + 5e-6] * 2
        report.close("shares.csv: the check (E26.3, E26.1, E27.2), the transform, its storage (nJ), the share of both",
                     [r[2:] for r in shares],
                     [[number(r[c]) for c in columns] for r in rows], [limit] * len(rows))
    held = [["flip-flops, before", state["storage"]["before"]], ["flip-flops, layout", state["storage"]["layout"]],
            [f"{MACROS} published macros, one clock running", macro_nj(1)],
            [f"{MACROS} published macros, both clocks running", macro_nj(2)]]
    rows = table(run, run.path("storage.csv"))
    report.equal("storage.csv: its rows", [h[0] for h in held], [r["storage"] for r in rows])
    if len(rows) == len(held):
        report.close("storage.csv: its energies (nJ); the macros: edges of a transform x the number of their library file",
                     [h[1] for h in held], [number(r["energy_nJ"]) for r in rows], 0.5e-2 + 1e-4)
    if facts.get("macro"):
        check_macro(report, run, facts["macro"], facts["work"])


def check_macro(report, run, path, work):
    """The library file of the published memory: its units, its number, and what a timing tool makes of it."""
    text = Path(path).read_text()
    plan = json.loads(run.text(run.path("config.json")))["config"]
    report.equal("the library file of the macro has the hash of config.json", plan.get("MACRO_SHA256"), C.sha256_of(Path(path)))
    volt = re.search(r'voltage_unit : "1V"', text) and re.search(r"capacitive_load_unit\(1, pF\)", text)
    values = [float(v) for v in re.findall(r"(?:rise|fall)_power\(scalar\)\{\s*values\(\"([\d.e+-]+)\"\)", text)]
    states = re.findall(r'internal_power\(\)\{\s*when : "([^"]*)"', text)
    report.count("its unit of energy is 1 V x 1 V x 1 pF = 1 pJ, and it gives one number for every edge of both clocks, selected or not",
                 len(values), sum(v != EDGE_PJ for v in values) + int(not volt) + int(len(values) != 2 * len(states))
                 + int({bool(re.search(r"!csb", s)) for s in states} != {True, False}), f"{len(states)} states, {EDGE_PJ} pJ")
    cell = re.search(r"\ncell \((\w+)\)", text)[1]
    folder = work / "macro"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "macro.v").write_text(f"module top(clk, d); input clk, d; {cell} u (.clk0(clk), .csb0(d), .web0(d)); endmodule\n")
    (folder / "macro.tcl").write_text("\n".join([
        f"read_liberty {path}", f"read_verilog {folder}/macro.v", "link_design top",
        f"create_clock -name clk -period {CLOCK_NS} [get_ports clk]", "set_power_activity -input -activity 0",
        "report_power -digits 8"]) + "\n")
    C.sh(["sta", "-no_splash", "-exit", str(folder / "macro.tcl")], folder / "macro.txt")
    internal = C.power_rows((folder / "macro.txt").read_text())["Macro"][0] * 1e3
    report.close("the timing tool reads it so: one clock at 100 MHz takes two edges of this energy in every cycle (mW)",
                 2 * EDGE_PJ / CLOCK_NS, internal, 1e-5, f"{internal:.5f} mW", relative=True)
    # the generator takes 2 x 1.85 of its estimate of the delay as the period, so the file is an estimate
    late = max(float(v) for body in re.findall(r"cell_(?:rise|fall)\(CELL_TABLE\) \{(.*?)\}", text, re.S)
               for v in re.findall(r"\d+\.\d+", body))
    period = max(float(v) for v in re.findall(r'values\("(\d+\.\d+)"\);', text))
    report.say(f"    the shortest period of the file, {period} ns, is {period / late:.2f} times its largest delay, {late} ns")


# ---- F: log and gate -----------------------------------------------------------------------

def check_log(report, run, state):
    report.say("F. log and gate")
    text = run.text(log_name(run))
    lines = [line.split("] ", 1)[-1] for line in text.splitlines() if line.strip()]
    report.equal("log: ends with done", ["done"], lines[-1:])
    for name in ("parts", "shares", "storage"):
        rows = table(run, run.path(f"{name}.csv"))
        start = lines.index(name) if name in lines else len(lines)
        logged = [re.sub(r" +", " ", line).strip() for line in lines[start + 2:start + 2 + len(rows)]]
        report.equal(f"{name}.csv equals its lines in the log", [" ".join(v for v in r.values()) for r in rows],
                     logged, f"{len(rows)} rows")
    found = re.findall(r"\] (before|layout): (\d+) cells, total ([\d.]+) mW, sum over the cells ([\d.]+) mW"
                       r", (\d+) cycles, mismatches (\d+)$",
                       text, re.M)
    want, sums = [], []
    for s, d in state["divided"].items():
        old = C.power_rows(run.text(EARLIER[s]))["Total"][3] * 1e3
        want.append([s, str(len(d.netlist.cells)), str(CYCLES), "0"])
        sums.append([old, old])
    report.equal("log: cells, cycles, mismatches of both simulations", want, [[f[0], f[1], f[4], f[5]] for f in found])
    if len(found) == len(want):
        report.close("log: the total power and the sum over the cells (mW)", sums, [[float(f[2]), float(f[3])] for f in found], 1e-5,
                     relative=True)
    found = re.findall(r"\] (before|layout): ([\d.]+) nJ per transform, ([\d.]+) in E26\.[13]; storage ([\d.]+) nJ$", text, re.M)
    report.close("log: the energy of a transform, that of the earlier run and the storage (nJ)",
                 [[state["whole"][s], state["whole"][s], state["storage"][s]] for s in STATES],
                 [[float(v) for v in f[1:]] for f in found], 2e-3)
    logged = {name: value == "PASS" for name, value in re.findall(r"^\[[^\]]*\] ((?:G\d|R0)\w*): (PASS|FAIL)", text, re.M)}
    gates = json.loads(run.text(run.path("config.json"))).get("gates", {})
    report.equal("R0: this check, the log and config.json, and no other gate", [{GATE_R0: bool(state["R0"])}] * 2, [logged, gates])
    return bool(state["R0"])


# ---- G: the Record (R4) --------------------------------------------------------------------

NUM = r"(\d+(?:\.\d+)?)"


def check_record(report, run, facts, good, state):
    report.say("G. Record (R4)")
    text = run.text(PROTOCOL)
    record = text.split("## Record", 1)[-1]
    if f"`{run.name}`" not in record:
        report.count("Record: is written for this run", 1, 1)
        return
    own = re.search(r"^- \*\*R3\*\* and \*\*R4\*\* .*$", record, re.M)
    body = record if not own else record[:own.start()] + " " * len(own[0]) + record[own.end():]
    r = D.Record(report, body)
    record_parts(r, run, good, state)
    record_shares(r, run, facts, state)
    record_array(r, run, state)
    plain = re.sub(r"`[^`]*`", lambda m: " " * len(m[0]), body)
    numbers_ = list(C.NUMBER.finditer(plain))
    left = [plain[max(0, m.start() - 12):m.end() + 8].replace("\n", " ") for m in numbers_
            if not any(a <= m.start() and m.end() <= b for a, b in r.taken)]
    report.count("Record: every number is checked by an item", len(numbers_), len(left), "; ".join(left[:8]))
    if own:
        says = "(`experiments/E26.5/independent/e26_5_check.py`; `independent_check.txt`): PASS on every item." in own[0]
        report.count("Record: the line on R3 and R4 says what this check finds", 1, int(not says or bool(report.failed)),
                     f"{len(report.failed)} items before this one fail")
    report.say(f"    values half-way between two roundings to the digits of the Record: {len(r.ties)}"
               + (": " + "; ".join(r.ties) if r.ties else ""))


def record_parts(r, run, good, state):
    exact, whole, storage, divided = state["exact"], state["whole"], state["storage"], state["divided"]
    times = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d):(\d\d):\d\d JST\]", run.text(log_name(run)), re.M)
    r.numbers("the run, the first and the last line of its log", r"Run `([^`]+)` \((\d\d):(\d\d) to (\d\d):(\d\d) JST\)",
              [run.name, *map(int, times[0]), *map(int, times[-1])])
    r.numbers("R0", rf"R0 (PASS|FAIL): {NUM} nJ for a transform before and {NUM} nJ with the layout, as in E26\.1 and E26\.3, (every) "
              r"output right", ["PASS" if good else "FAIL", whole["before"], whole["layout"], "every" if not state["outputs"] else "not"])
    r.numbers("the storage of the digital transform", rf"Storage takes (\d+) % of the digital transform before the layout and (\d+) % with "
              rf"it\*\* \(`parts\.csv`\): {NUM} and {NUM} nJ", [*(100 * storage[s] / whole[s] for s in STATES), *storage.values()])
    rows = {}
    for p in (*PARTS, PIN):
        rows[p] = ["storage" if p in STORAGE else "rest" if p in REST else "storage and rest"]
        for s in STATES:
            rows[p] += [len(divided[s].parts[p]) if p != PIN else 0, exact[s][p]]
    r.table("the parts", "| part | of | cells, netlist | nJ | cells, layout | nJ |", rows)
    flat = [(exact[s][WORDS] + exact[s][GATES]) / storage[s] for s in STATES]
    r.sentence("words and their clock gates are the smaller part of the storage",
               "The words and their clock gates are the smaller part of it",
               max(flat) < 0.5, f"{100 * flat[0]:.0f} % and {100 * flat[1]:.0f} %")
    parts = exact["layout"]
    r.numbers("the largest part with the layout", rf"The largest single one with the layout is the (write data), {NUM} nJ",
              [max(PARTS, key=parts.get), parts[DATA]])
    fed = [d.data_sources() for d in divided.values()]
    d = divided["layout"]
    nets = [d.netlist.net(d.netlist.cells[c][1][p]) for c in d.parts[DATA] for p in d.netlist.of(c).outputs]
    wires = wires_of(run)
    detail = ""
    if wires:
        pins = sum(max(d.netlist.of(c).load[p]) for b in nets for c, p in d.netlist.loads.get(b, ()))
        detail = f"; with the layout {sum(wires.get(b, 0) for b in nets):.1f} pF of wires and {pins:.1f} pF of pins on its nets"
    r.sentence("the data of a write reach every word of its bank and no other",
               "every new word goes to the data inputs of all words of its bank",
               all(len(f) == 2 * BITS and set(f.values()) == {N // 2} for f in fed), f"{2 * BITS} bits, {N // 2} words each{detail}")
    if "pulses" in state:
        r.sentence("one clock gate of a bank opens for a write", "only one of them opens its clock gate",
                   all(set(p.values()) == {9 * N / 2} for p in state["pulses"].values()), f"{9 * N} pulses for {9 * N} words written")


def record_shares(r, run, facts, state):
    shares, whole, storage, exact, check = (state[k] for k in ("shares", "whole", "storage", "exact", "check"))
    three, four = "three references, no error", "four references, no error"
    pick = lambda s, k: [100 * shares[s, c][k] for c in (three, four)]
    r.numbers("the heading on the shares",
              rf"If storage cost nothing the share of the check would be (\d+) % and (\d+) % with this layout of "
              rf"the rest, (\d+) % and (\d+) % from the netlists\*\* \(`shares\.csv`; "
              rf"three and four references, no error; {NUM} % and {NUM} % "
              r"with the flip-flops and the layout\)", [*pick("layout", 1), *pick("before", 1), *pick("layout", 0)])
    r.table("the shares",
            "| check | netlist: of the digital transform | if storage cost nothing | layout: of the digital transform | if storage "
            "cost nothing |", {c: [100 * v for s in STATES for v in shares[s, c]] for c in CHECKS})
    rest = {s: whole[s] - storage[s] for s in STATES}
    d = state["divided"]["layout"]
    power = state.get("power", {}).get("layout", {})
    n, buffers = d.netlist, [c for c in d.parts[OTHER] if d.netlist.of(c).is_buffer]
    common = [c for c in buffers if d.tree.root_of_buffer(c) == "clk"]
    behind = [c for c in buffers if c not in common]
    cost = [energy_nj(sum(power.get(c, 0) for c in cells)) for cells in (common, behind)]
    r.numbers("the clock network of the rest", rf"{NUM} nJ for its clock network against {NUM} nJ in the netlist",
              [exact["layout"][OTHER], exact["before"][OTHER]])
    fewer = [100 * check["layout", c] / (rest["layout"] - cost[0] - (1 - state["pin share"]["layout"]) * exact["layout"][PIN])
             for c in (three, four)]
    note = (f"{len(common)} buffers that lead to both, {cost[0]:.2f} nJ; "
            f"{len(behind)} behind the two clock gates of the rest, {cost[1]:.2f} nJ; "
            f"without the former and the net of the clock pin the shares are {fewer[0]:.1f} % and {fewer[1]:.1f} %")
    phrase = "the rest keeps the clock tree that it shares with the words"
    if phrase in r.text:
        r.sentence("the clock network of the rest is a tree that it shares with the words", phrase, cost[0] > cost[1], note)
    else:
        r.numbers("the clock buffers that the rest shares with the words, and those of its own",
                  rf"the (\w+) clock buffers that it shares with the words, {NUM} nJ, and "
                  rf"the (\d+) behind its own two clock gates, {NUM} nJ",
                  ["four" if len(common) == 4 else str(len(common)), cost[0], len(behind), cost[1]])
        r.numbers("the shares without the shared buffers",
                  rf"Without the shared buffers and the net of the clock pin the shares would be {NUM} % "
                  rf"and {NUM} %", fewer)
    bare = rest["layout"] - exact["layout"][OTHER] + exact["before"][OTHER]
    least = [100 * check["layout", c] / bare for c in (three, four)]
    r.numbers("the shares with the clock network of the rest as in the netlist",
              rf"the shares would be {NUM} % and {NUM} %, which takes away too "
              r"much", least)
    r.sentence("the netlist has no clock tree", "since the registers of the rest need a tree too",
               not state["divided"]["before"].tree.buffers and len(state["divided"]["before"].parts[REGISTERS]) > 0)
    r.numbers("the expectation of at most twice the share",
              rf"The expectation of at most (twice) the share is met by (neither): {NUM} times from "
              rf"the netlists and {NUM} times with the layout",
              ["twice", "neither" if min(whole[s] / rest[s] for s in STATES) > 2 else "not neither", *(whole[s] / rest[s] for s in STATES)])
    doubtful = {}
    for s, division in state["divided"].items():
        p, own = state.get("power", {}).get(s, {}), division.netlist
        swap = [c for c, banks in division.banks_behind().items() if len(banks) == 2]
        front = [c for c in division.parts[DATA] if not own.of(c).is_buffer]
        doubtful[s] = [len(swap), energy_nj(sum(p.get(c, 0) for c in swap)), len(front), energy_nj(sum(p.get(c, 0) for c in front))]
    with_them = [100 * check["layout", c] / (rest["layout"] + doubtful["layout"][1] + doubtful["layout"][3]) for c in (three, four)]
    r.sentence("the multiplexer of the write data and the swap of the banks are counted as storage, and the shares are larger by it",
               "The doubtful cells of the division, the multiplexer in front of the write data and "
               "the swap of the two banks after the read, are "
               "counted as storage, which makes the shares larger", all(min(v) > 0 for v in doubtful.values()),
               f"multiplexer {doubtful['before'][3]:.1f} and {doubtful['layout'][3]:.1f} nJ, swap {doubtful['before'][1]:.1f} and "
               f"{doubtful['layout'][1]:.1f} nJ; counted to the rest {with_them[0]:.1f} % and {with_them[1]:.1f} % with the layout")
    for s, division in state["divided"].items():
        n, p = division.netlist, state.get("power", {}).get(s, {})
        after = [c for c in division.parts[REGISTERS] if n.source(n.cells[c][1]["D"])[0] in division.parts[READ]]
        e = energy_nj(sum(p.get(c, 0) for c in after))
        r.report.say(f"    {s}: {len(after)} registers of the rest take what is read from the words, {e:.1f} nJ; "
                     f"as part of the storage they would "
                     f"make the shares {100 * check[s, three] / (rest[s] - e):.1f} % and {100 * check[s, four] / (rest[s] - e):.1f} %")
    r.numbers("the published macros and the flip-flops",
              r"the (two) published macros would take (\d+) nJ with one clock running and (\d+) nJ with "
              r"both; the flip-flops take (\d+) nJ with the layout", ["two", macro_nj(1), macro_nj(2), storage["layout"]])
    pattern = rf"in mW at (\d+) MHz into this field; read so, it would be (\d+) pJ in every cycle and (\d+) nJ for a transform"
    if re.search(pattern, r.text):
        cycle = EDGE_PJ / 100 * 1000
        r.numbers("the number of the macros read as a power in mW", pattern, [100, cycle, MACROS * TRANSFORM * cycle / 1000])
    r.numbers("the words of the macros", r"The macros hold (\d+) bits in a word where (\d+) are needed", [32, BITS])
    r.numbers("the shares of E26.3 at the end", rf"the {NUM} % and {NUM} % of E26\.3 hold for a digital transform with flip-flops",
              pick("layout", 0))
    r.numbers("what a cheaper memory makes of them", r"they grow, towards (\d+) % and (\d+) % with this layout of the rest",
              pick("layout", 1))
    if "if the clock tree of the rest shrank with the storage" in r.text:
        r.numbers("the shares without a tree of the rest",
                  r"to about (\d+) % and (\d+) % if the clock tree of the rest shrank with the storage", least)
    else:
        r.numbers("the shares without a tree of the rest", r"to (\d+) % and (\d+) % if the rest needed no clock tree at all", least)
    r.numbers("the shares with one error",
              r"with one error to be repaired the shares without storage are (\d+) % and (\d+) % with this layout",
              [100 * shares["layout", f"{k} references, one error"][1] for k in ("three", "four")])


def record_array(r, run, state):
    row = next(x for x in table(run, E10_1) if x["case"] == "7681, residue")
    energy = {(x["name"], x["window"]): number(x["energy_each_nJ"]) for x in table(run, f"{E26_3}/energy.csv")}
    blocks = energy["reduce", D.AT_CADENCE] + state["check"]["layout", "four references, no error"]
    rest = state["whole"]["layout"] - state["storage"]["layout"]
    path = {supply: (D.array_at(row, supply) + blocks) / rest for supply in D.SUPPLIES}
    r.numbers("the array against the digital transform without storage",
              rf"the array of (\d+) rows as modelled \({NUM} nJ, {NUM} V\), the reduction and the check of four references, "
              rf"with an output buffer "
              rf"that costs nothing either, take {NUM} times the {NUM} nJ of the rest of the laid-out digital transform; "
              rf"{NUM} times with the logic "
              rf"of the array at {NUM} V and at most {NUM} times with its converters too",
              [N, number(row["energy_per_transform_nJ"]), D.ARRAY_VDD, path[D.SUPPLIES[0]],
               rest, path[D.SUPPLIES[1]], VDD, path[D.SUPPLIES[2]]])
    known = next(x for x in table(run, f"{E26_3}/paths.csv") if x["path"].startswith("residues, one array") and
                 x["check"] == "four references, no error" and x["netlist"] == "layout")
    r.numbers("the same with flip-flops on both sides (paths.csv of E26.3)",
              rf"\(E26\.3: {NUM}, {NUM} and {NUM} with flip-flops on both sides\)",
              [number(known[c]) for c in ("as_modelled_over_digital", "logic_at_1.8_V_over_digital", "all_at_1.8_V_over_digital")])
    r.numbers("the rest once more", rf"The {NUM} nJ are ", [rest])


# ---- the check, planted errors -------------------------------------------------------------

def check(run, facts, quiet=False):
    report = C.Report(quiet)
    report.say(f"E26.5 independent check of {run.name}")
    files = expected_files(run)
    missing = [p for p in files if not run.where(p).is_file()]
    report.count("files of the run, its scripts, the netlists and the earlier tables it reads",
                 len(files), len(missing), ", ".join(missing[:3]))
    if missing:
        return report
    state = {}
    check_window(report, run, state)
    check_division(report, run, facts, state)
    check_parts(report, run, facts, state)
    check_mine(report, run, facts, state)
    check_shares(report, run, facts, state)
    good = check_log(report, run, state)
    check_record(report, run, facts, good, state)
    return report


def plant_clock(text):
    """The clock of a word taken from the gate of the next one."""
    old = "\\u_b0.g_word[5].gclk "
    at = text.index(f".CLK({old}")
    new = old.replace("[5]", "[6]")
    return text[:at] + f".CLK({new}" + text[at + 5 + len(old):], "a flip-flop of word 5 of bank 0 on the clock of word 6"


def plants(run):
    cell, more, text = D.plant_cell, D.more, D.plant_text
    out = [("an energy of parts.csv", run.path("parts.csv"), cell("energy_nJ", more(2e-3, 3), netlist="layout", part=SELECT)),
           ("a number of cells", run.path("parts.csv"), cell("cells", more(1, 0), netlist="before", part=READ)),
           ("a share of parts.csv", run.path("parts.csv"), cell("share", more(2e-4, 4), netlist="before", part=WORDS)),
           ("a share of shares.csv", run.path("shares.csv"), cell("share_if_storage_cost_nothing", more(2e-4, 4), netlist="layout")),
           ("an energy of storage.csv", run.path("storage.csv"), cell("energy_nJ", more(0.02, 2), storage="flip-flops, layout")),
           ("an output of the transform", run.path(LINES), text(r"^(Y 2 )(\d+)", lambda m: f"{m[1]}{(int(m[2]) + 1) % Q}")),
           ("a clock of the netlist", NETLIST, plant_clock),
           ("an energy of E26.3", f"{E26_3}/energy.csv", cell("energy_each_nJ", more(0.05, 5), name="checker3", window=f"{D.CLEAN}, slow")),
           ("a gate in config.json", run.path("config.json"), text(rf'"{GATE_R0}": true', lambda m: m[0].replace("true", "false"))),
           ("a number of the Record", PROTOCOL, text(r"2\.46 times with the layout", lambda m: "2.64 times with the layout")),
           ("a cell of a table of the Record", PROTOCOL, text(r"\| 8\.0 % \| 19\.7 % \|", lambda m: "| 8.0 % | 19.9 % |"))]
    if run.exists(RAW["before"]):
        out.append(("the power of one cell", RAW["before"],
                    text(r"^( *\S+ +\S+ +\S+ +)(\S+)( u_b0\.g_group\\?\[3\\?\]\.g_bit\\?\[4\\?\]\.u_buf)$",
                         lambda m: f"{m[1]}{float(m[2]) * 1.5:.10e}{m[3]}")))
    return out


def selftest(report, run, facts, before):
    report.say("P. planted errors, one at a time, in copies in the work folder")
    for k, (what, path, change) in enumerate(plants(run)):
        copy, note = run.planted(path, change, k)
        # the hashes find a change of these files by themselves: they do not count here
        failed = [t for t in check(copy, facts, quiet=True).failed if t not in before and t != HASHES]
        report.count(f"planted {what} ({' '.join(note.split())}): caught", 1, int(not failed),
                     f"by {len(failed)} items: " + "; ".join(t[:60] for t in failed[:3]))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="results/E26.5/<run>")
    parser.add_argument("--work", required=True, help="folder for delays, activity and copies")
    parser.add_argument("--simulate", action="store_true", help="simulate a transform before and with the layout myself")
    parser.add_argument("--reuse", action="store_true", help="take my simulations in the work folder where their inputs are the same")
    parser.add_argument("--macro", help="the library file of the published memory")
    parser.add_argument("--selftest", action="store_true", help="plant one error at a time in copies; each must be caught")
    arguments = parser.parse_args()
    folder, work = Path(arguments.run).resolve(), Path(arguments.work).resolve()
    macro = Path(arguments.macro).resolve() if arguments.macro else None
    os.chdir(ROOT)
    folder = Path(os.path.relpath(folder))
    run = C.Run(folder, work)
    facts = prepare(run, work, arguments.simulate, arguments.reuse)
    facts.update(macro=macro, work=work)
    report = check(run, facts)
    if arguments.selftest:
        selftest(report, run, facts, set(report.failed))
    report.total()
    (folder / "independent_check.txt").write_text("\n".join(report.lines) + "\n")
    sys.exit(0 if report.passed else 1)


if __name__ == "__main__":
    main()
