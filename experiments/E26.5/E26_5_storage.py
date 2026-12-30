"""E26.5: is the check cheap only because the digital transform keeps its words in flip-flops?

The digital transform of E26 to E26.3 holds its 256 words in flip-flops, each word behind a clock
gate, since the flow has no memory macro. A memory could be cheaper, and the check would then take a
larger part of the digital transform. Here the window of E26.1 and E26.3 with transforms back to back
is simulated again, the power of every cell is reported, and the cells are divided by what they do:
the words with their clock gates, their part of the clock tree, the logic that selects and writes a
word and the multiplexers that read one, and the rest, the butterfly and the control. The share of
the check against the rest alone is the bound for any memory, one that costs nothing.

Usage:  python experiments/E26.5/E26_5_storage.py [--only-before]
"""
import argparse
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E26.3")]
import E26_5_config as C  # noqa: E402
import E26_3_hardware as T  # noqa: E402
from E26_3_layout import BUFFER, OUT_PINS, parse  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402

ROOT, F, H, L3 = runs.ROOT, T.F, T.H, T.C
BUILD, SYN = "build/E26.5", "synth/E26.5"
WORD = re.compile(r"u_b[01]\.g_word\[\d+\]")
STORAGE = ("words", "clock gates of the words", "clock tree of the words", "write data", "write select", "read multiplexers", "read select")
REST = ("butterfly, control and ports: registers", "butterfly, control and ports: logic", "clock gates and clock tree of the rest")


# ------------------------------------------------------------------ what a cell does
def divide(netlist):
    """The part of the circuit that every cell belongs to, from the connections alone."""
    cells, outputs, alias = parse(netlist)

    def root(n):
        while n in alias:
            n = alias[n]
        return n
    flop = lambda k: k.startswith("sky130_fd_sc_hd__dfxtp")  # noqa: E731
    gate = lambda k: k.startswith("sky130_fd_sc_hd__dlclkp")  # noqa: E731
    driver, loads = {}, {}
    for name, (kind, pins) in cells.items():
        for p, n in pins.items():
            if p in OUT_PINS:
                driver[root(n)] = name
            elif p not in ("VPWR", "VGND", "VPB", "VNB"):
                loads.setdefault(root(n), []).append((name, p))
    ports = {root(n) for n in outputs}
    of = {}
    for name, (kind, pins) in cells.items():
        if gate(kind):
            of[name] = STORAGE[1] if WORD.search(name) else REST[2]
    for name, (kind, pins) in cells.items():
        if flop(kind):                                                 # the clock of a word comes from its gate, through buffers
            n = root(pins["CLK"])
            while n in driver and BUFFER.match(cells[driver[n]][0]):
                n = root(cells[driver[n]][1]["A"])
            of[name] = STORAGE[0] if n in driver and of.get(driver[n]) == STORAGE[1] else REST[0]
    logic = [n for n, (k, _) in cells.items() if not flop(k) and not gate(k)]
    ends, starts = {}, {}

    def reaches(name):
        """Kinds of pins that the output of a cell of logic reaches through logic."""
        stack = [name]
        while stack:
            c = stack[-1]
            if c in ends:
                stack.pop()
                continue
            out, todo = set(), []
            for p, n in cells[c][1].items():
                if p in OUT_PINS:
                    if root(n) in ports:
                        out.add("port")
                    for load, pin in loads.get(root(n), []):
                        kind = cells[load][0]
                        if flop(kind) or gate(kind):
                            clock = pin in ("CLK",)
                            out.add(("clock " if clock else "data ") + ("word" if of[load] in STORAGE else "rest"))
                        elif load in ends:
                            out |= ends[load]
                        else:
                            todo.append(load)
            if todo:
                stack += todo
            else:
                ends[c] = out
                stack.pop()

    def comes_from(name):
        """Does the output of a cell of logic depend on a word through logic?"""
        stack = [name]
        while stack:
            c = stack[-1]
            if c in starts:
                stack.pop()
                continue
            out, todo = False, []
            for p, n in cells[c][1].items():
                if p not in OUT_PINS and root(n) in driver:
                    d = driver[root(n)]
                    if d in of and d not in logic_set:
                        out |= of[d] == STORAGE[0]
                    elif d in starts:
                        out |= starts[d]
                    else:
                        todo.append(d)
            if todo:
                stack += todo
            else:
                starts[c] = out
                stack.pop()
    logic_set = set(logic)
    for name in logic:
        reaches(name)
        comes_from(name)
    for name in logic:
        to = ends[name]
        if to and all(x.startswith("clock") for x in to):
            of[name] = STORAGE[2] if to == {"clock word"} else REST[2]
        elif to == {"data word"}:                                      # the data inputs of words, or the enables of their clock gates
            pins = set()
            stack, seen = [name], set()
            while stack:
                c = stack.pop()
                if c in seen:
                    continue
                seen.add(c)
                for p, n in cells[c][1].items():
                    if p in OUT_PINS:
                        for load, _ in loads.get(root(n), []):
                            pins.add(of[load]) if load not in logic_set else stack.append(load)
            of[name] = STORAGE[3] if pins == {STORAGE[0]} else STORAGE[4] if pins == {STORAGE[1]} else REST[1]
        elif starts[name] and "data word" not in to:
            of[name] = STORAGE[5]
        else:
            of[name] = REST[1]
    changed = True
    while changed:                                                     # what drives the multiplexers of the read and nothing else
        changed = False
        for name in logic:
            if of[name] == REST[1]:
                on = [of[load] for p, n in cells[name][1].items() if p in OUT_PINS for load, _ in loads.get(root(n), [])]
                port = any(root(n) in ports for p, n in cells[name][1].items() if p in OUT_PINS)
                if on and not port and all(x in STORAGE[5:7] for x in on):
                    of[name], changed = STORAGE[6], True
    clock_pins = [of[load] in STORAGE for load, p in loads.get("clk", []) if load in of]
    return {n: (k, of[n]) for n, (k, _) in cells.items()}, float(np.mean(clock_pins)) if clock_pins else 0.0


# ------------------------------------------------------------------ the window again, with the power of every cell
def windows(run_dir, log, only_before):
    """Simulates the window on both netlists; returns power by cell, the clock net of the input pin and the mismatches."""
    kinds, ntt_args = H.power_vectors(run_dir, H.Rules())
    label, tb, _, args, defs, _, count, want = next(w for w in F.windows(C.NAME, kinds, ntt_args, None, {}) if w[0] == C.WINDOW)
    got = {}

    def power(name, top, netlist, vcd, scope, tag):
        first, spef = state["head"]
        script = f"{SYN}/power_{state['tag']}.tcl"
        (ROOT / script).write_text(first + spef + f"read_vcd -scope {scope}/DUT {vcd}\nreport_power -digits 8\n"
                                   "report_power -instances [get_cells *] -digits 10\n", encoding="ascii")
        text = F.sh(["sta", "-no_splash", "-exit", script], f"{BUILD}/power_{state['tag']}.txt")
        state["total"] = float(re.search(r"^Total\s+\S+\s+\S+\s+\S+\s+(\S+)", text, re.M).group(1))
        text = text.replace("\\[", "[").replace("\\]", "]")              # names as in the netlist
        state["cells"] = {m[2]: float(m[1]) for m in re.finditer(r"^\s*\S+\s+\S+\s+\S+\s+([\d.e+-]+)\s+(\S+)$", text.split("(Watts)")[-1], re.M)}
        return {"total": state["total"], "sequential": 0.0, "combinational": 0.0, "clock": 0.0}
    F.power = power
    for tag in ("before", "layout")[:1 if only_before else 2]:
        state = {"tag": tag}
        F.SYN, F.BUILD = SYN, BUILD
        if tag == "before":
            timing = F.timing(C.NAME, C.E26_1_TOP, C.E26_1_NETLIST, sdf=True)
            netlist, clock_pf = C.E26_1_NETLIST, timing["clock_pin_net_pF"]
            state["head"] = H.STA.format(lib=F.LIB, out=netlist[:-2], top=C.E26_1_TOP, period=L3.CLOCK_NS), ""
        else:
            netlist = f"{T.SYN}/out/{T.key_of(C.CIRCUIT)}_routed.v"
            sdf = ROOT / T.BUILD / f"{C.NAME}.sdf"
            assert sdf.exists(), "the delays of the layout: run E26.3 first"
            (ROOT / BUILD / sdf.name).write_bytes(sdf.read_bytes())
            state["head"] = T.head(C.CIRCUIT, F.LIB)
            row = next(r for r in T.G.read_csv(f"{C.E26_3_RUN}/timing.csv") if r["circuit"] == C.CIRCUIT)
            clock_pf = float(row["clock_pin_net_mW"]) / (L3.VDD ** 2 / (L3.CLOCK_NS * 1e-9) * 1e3 * 1e-12)
        text, cycles, _ = F.simulate(run_dir, C.NAME, C.E26_1_TOP, netlist, 0, tb, args, defs, T.MODE, "edge", L3.INPUT_NS)
        wrong = F.check(C.NAME, text, count, want)
        got[tag] = {"netlist": netlist, "cells": state["cells"], "total_W": state["total"], "cycles": cycles, "count": count, "mismatches": wrong,
                    "clock_pin_W": clock_pf * 1e-12 * L3.VDD ** 2 / (L3.CLOCK_NS * 1e-9)}
        log.info(f"{tag}: {len(state['cells'])} cells, total {state['total'] * 1e3:.6f} mW, sum over the cells "
                 f"{sum(state['cells'].values()) * 1e3:.6f} mW, {cycles} cycles, mismatches {wrong}")
    return got


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only-before", action="store_true", help="the netlist before the layout alone, for a short run")
    a = ap.parse_args()
    run_dir, stamp = runs.new_run("E26.5", "_smoke" if a.only_before else "")
    log = runs.get_logger("E26.5", stamp)
    log.info(f"E26.5 run {stamp}: the storage of the digital transform")
    for d in (BUILD, f"{SYN}/out"):
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    (run_dir / "rtl").mkdir(exist_ok=True)
    H.mapping_library()
    got = windows(run_dir, log, a.only_before)
    theirs = {r["window"]: r for r in T.G.read_csv(f"{C.E26_3_RUN}/energy.csv") if r["circuit"] == C.CIRCUIT and r["name"] == C.NAME}[C.WINDOW]
    parts, digital, same = [], {}, True
    for tag, g in got.items():
        cells, on_words = divide(g["netlist"])
        assert set(cells) == set(g["cells"]), "the report names every cell of the netlist"
        nJ = g["cycles"] * L3.CLOCK_NS / g["count"]                      # W to nJ per transform
        rows = {}
        for name, (_, what) in cells.items():
            n, w = rows.get(what, (0, 0.0))
            rows[what] = n + 1, w + g["cells"][name]
        pin = g["clock_pin_W"]                                         # the net from the clock pin, by the pins that it drives
        whole = (sum(w for _, w in rows.values()) + pin) * nJ
        for what in (*STORAGE, *REST):
            n, w = rows.get(what, (0, 0.0))
            parts.append({"netlist": tag, "part": what, "of": "storage" if what in STORAGE else "rest", "cells": n, "energy_nJ": f"{w * nJ:.3f}",
                          "share": f"{w * nJ / whole:.4f}"})
        parts.append({"netlist": tag, "part": "net of the clock pin", "of": "storage and rest", "cells": 0, "energy_nJ": f"{pin * nJ:.3f}",
                      "share": f"{pin * nJ / whole:.4f}"})
        storage = (sum(rows.get(x, (0, 0.0))[1] for x in STORAGE) + pin * on_words) * nJ
        digital[tag] = whole, storage
        published = float(theirs["before_each_nJ" if tag == "before" else "energy_each_nJ"])
        same &= abs(whole / published - 1) < 1e-4 and g["mismatches"] == 0
        log.info(f"{tag}: {whole:.4f} nJ per transform, {published} in E26.{1 if tag == 'before' else 3}; storage {storage:.4f} nJ")
    energy = {(r["circuit"], r["window"]): r for r in T.G.read_csv(f"{C.E26_3_RUN}/energy.csv")}
    shares, cycles = [], got["before"]["cycles"] / got["before"]["count"]
    for tag, (whole, storage) in digital.items():
        column = "before_each_nJ" if tag == "before" else "energy_each_nJ"
        for name, key in C.CHECKS.items():
            check = float(energy[key][column])
            shares.append({"netlist": tag, "check": name, "check_nJ": f"{check:.2f}", "digital_transform_nJ": f"{whole:.2f}", "storage_nJ": f"{storage:.2f}",
                           "share_of_the_digital_transform": f"{check / whole:.4f}", "share_if_storage_cost_nothing": f"{check / (whole - storage):.4f}"})
    edges = 2 * cycles * C.MACROS * C.MACRO_EDGE_PJ * 1e-3
    macro = [{"storage": f"flip-flops, {tag}", "energy_nJ": f"{storage:.2f}"} for tag, (_, storage) in digital.items()]
    macro += [{"storage": f"{C.MACROS} published macros, one clock running", "energy_nJ": f"{edges:.2f}"},
              {"storage": f"{C.MACROS} published macros, both clocks running", "energy_nJ": f"{2 * edges:.2f}"}]
    for name, rows in (("parts", parts), ("shares", shares), ("storage", macro)):
        report.table(run_dir, name, rows, log)
    gates = {"R0_energies_of_E26_1_and_E26_3": bool(same)}
    log.info(f"R0_energies_of_E26_1_and_E26_3: {'PASS' if same else 'FAIL'}")
    files = [HERE / f for f in ("E26_5_config.py", "E26_5_storage.py")] + [HERE.parent / "E26.3" / f for f in ("E26_3_config.py", "E26_3_hardware.py", "E26_3_layout.py")]
    files += [HERE.parent / d / f for d, f in (("E26", "E26_hardware.py"), ("E26", "E26_config.py"), ("E26.1", "E26_1_cell_delays.py"), ("E26.1", "E26_1_config.py"))]
    files += [ROOT / g["netlist"] for g in got.values()] + [ROOT / f"{C.E26_3_RUN}/{f}.csv" for f in ("energy", "timing")]
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper()}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
