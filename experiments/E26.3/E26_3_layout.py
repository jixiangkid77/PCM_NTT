"""E26.3, first part: floorplan, placement, clock tree and routing of every circuit.

Every circuit goes through one script with one set of settings: a square core that the cells fill to
30 %, power straps, placement, a clock tree, repair of slopes, setup and hold, antenna diodes, global
and detailed routing, extraction of the wires. The routed netlist must still be the netlist that
went in: `same_logic` compares every cell and what drives each of its pins, through the buffers.
"""
import hashlib
import re
import shutil
import subprocess
from pathlib import Path

import E26_3_config as C
from pcm_ntt import runs

ROOT, SYN, BUILD = runs.ROOT, "synth/E26.3", "build/E26.3"
LIB = "synth/sky130_fd_sc_hd__tt_025C_1v80.lib"
PLATFORM = {"lef/sky130_fd_sc_hd.tlef": "sky130_fd_sc_hd.tlef", "lef/sky130_fd_sc_hd_merged.lef": "sky130_fd_sc_hd_merged.lef",
            "make_tracks.tcl": "make_tracks.tcl", "setRC.tcl": "setRC.tcl", "pdn.tcl": "pdn.tcl",
            "global_connect.tcl": "global_connect.tcl", "rcx_patterns.rules": "rcx_patterns.rules"}
FILL = " ".join(f"sky130_fd_sc_hd__fill_{k}" for k in (1, 2, 4, 8))
SCRIPT = """# {name}: floorplan to extracted wires
set P {build}/platform
set_thread_count 2
read_lef $P/sky130_fd_sc_hd.tlef
read_lef $P/sky130_fd_sc_hd_merged.lef
read_liberty {lib}
read_verilog {netlist}
link_design {top}
create_clock -name clk -period {period} [get_ports clk]
set ins [delete_from_list [all_inputs] [get_ports clk]]
set_input_delay {input_ns} -clock clk $ins
set_output_delay 0 -clock clk [all_outputs]
set_driving_cell -lib_cell sky130_fd_sc_hd__inv_2 $ins
set_load 0.0176 [all_outputs]
set_dont_use [get_lib_cells {{sky130_fd_sc_hd__probe* sky130_fd_sc_hd__lpflow*}}]
initialize_floorplan -utilization {utilization} -aspect_ratio 1 -core_space 10 -site unithd
source $P/make_tracks.tcl
source $P/setRC.tcl
insert_tiecells sky130_fd_sc_hd__conb_1/LO -prefix TIE_ZERO_
insert_tiecells sky130_fd_sc_hd__conb_1/HI -prefix TIE_ONE_
tapcell -distance 14 -tapcell_master sky130_fd_sc_hd__tapvpwrvgnd_1
source $P/global_connect.tcl
source $P/pdn.tcl
pdngen
place_pins -hor_layers met3 -ver_layers met2
set_placement_padding -global -left 1 -right 1
global_placement -density {density} -routability_driven -pad_left 1 -pad_right 1
repair_tie_fanout sky130_fd_sc_hd__conb_1/LO
repair_tie_fanout sky130_fd_sc_hd__conb_1/HI
estimate_parasitics -placement
repair_design
detailed_placement
clock_tree_synthesis -clk_nets {{{clock_nets}}} -buf_list {{sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8}} -root_buf sky130_fd_sc_hd__clkbuf_16
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_clock_nets
detailed_placement
estimate_parasitics -placement
repair_timing -setup -skip_pin_swap -skip_gate_cloning
repair_timing -hold -hold_margin {hold_margin}
detailed_placement
check_placement
set_routing_layers -signal {signal} -clock {clock}
set_global_routing_layer_adjustment met1-met5 {adjustment}
global_route -congestion_iterations 100
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5
check_placement
detailed_route -output_drc {build}/{name}_drc.txt -verbose 1 -bottom_routing_layer met1 -top_routing_layer met5 -droute_end_iter {iterations}
check_antennas
filler_placement {{{fill}}}
define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $P/rcx_patterns.rules
write_spef {build}/{name}.spef
write_def {build}/{name}.def
write_verilog -remove_cells {{{fill} sky130_fd_sc_hd__tapvpwrvgnd_1}} {syn}/out/{name}_routed.v
report_design_area
exit
"""


def platform(folder, log):
    """The technology files of the layout, copied beside the build; their hashes."""
    dest = ROOT / BUILD / "platform"
    dest.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for src, name in PLATFORM.items():
        shutil.copyfile(Path(folder) / src, dest / name)
        hashes[name] = hashlib.sha256((dest / name).read_bytes()).hexdigest()
    log.info("technology files (SHA-256): " + ", ".join(f"{k} {v[:16]}" for k, v in hashes.items()))
    return hashes


# ------------------------------------------------------------------ the netlist before and after
def cell_areas():
    t = (ROOT / LIB).read_text()
    return {m.group(1): float(m.group(2)) for m in re.finditer(r'cell \("?(\w+)"?\) \{.*?\barea : ([\d.]+)', t, re.S)}


def parse(path):
    """Cells {instance: (kind, {pin: net})}, output ports and aliases of a flat netlist."""
    t = re.sub(r"/\*.*?\*/|//[^\n]*|\(\*.*?\*\)", "", (ROOT / path).read_text(), flags=re.S)
    clean = lambda n: re.sub(r"\s+", "", n).lstrip("\\")  # noqa: E731
    cells = {}
    for kind, name, pins in re.findall(r"\b(sky130_fd_sc_hd__\w+)\s+(\\\S+|\w+)\s*\((.*?)\)\s*;", t, re.S):
        cells[clean(name)] = (kind, {p: clean(n) for p, n in re.findall(r"\.(\w+)\s*\(([^()]*)\)", pins)})
    alias, width = {}, {}
    for side, hi, lo, names in re.findall(r"\b(input|output|wire)\s+(?:wire\s+)?(?:\[(\d+):(\d+)\]\s+)?([^;]+);", t):
        for n in names.split(","):
            if side != "wire" or clean(n) not in width:                  # a port may be declared once more as a wire
                width[clean(n)] = (side, int(hi) if hi else None, int(lo) if lo else None)
    bits = lambda n: ([n] if width.get(n, ("", None))[1] is None  # noqa: E731
                      else [f"{n}[{k}]" for k in range(width[n][1], width[n][2] - 1, -1)])
    for left, right in re.findall(r"\bassign\s+(.+?)\s*=\s*(.+?)\s*;", t, re.S):
        sides = []
        for x in (left, right):
            items = [clean(n) for n in x.strip().strip("{}").split(",")]
            out = []
            for n in items:
                m = re.fullmatch(r"(.+)\[(\d+):(\d+)\]", n)
                c = re.fullmatch(r"(\d+)'b([01x]+)", n) or re.fullmatch(r"(\d+)'h([0-9a-fx]+)", n)
                if m:
                    out += [f"{m[1]}[{k}]" for k in range(int(m[2]), int(m[3]) - 1, -1)]
                elif c:
                    v = int(c[2].replace("x", "0"), 2 if "'b" in n else 16)       # an open bit reads as 0
                    out += [f"1'b{v >> k & 1}" for k in range(int(c[1]) - 1, -1, -1)]
                else:
                    out += bits(n)
            sides.append(out)
        assert len(sides[0]) == len(sides[1]), (left, right)
        alias.update(zip(*sides))
    outputs = [b for n, (side, _, _) in width.items() if side == "output" for b in bits(n)]
    return cells, outputs, alias


BUFFER = re.compile(r"sky130_fd_sc_hd__(buf|clkbuf|bufbuf|dlygate\w+|dlymetal\w+|clkdlybuf\w+|probe\w+)_\d+$")
OUT_PINS = {"X", "Y", "Q", "Q_N", "GCLK", "HI", "LO", "COUT", "SUM", "COUT_N"}
family = lambda kind: re.sub(r"_\d+$", "", kind).replace("clkinvlp", "inv").replace("clkinv", "inv")  # noqa: E731


def drivers(netlist):
    """What drives a net, seen through buffers: an output pin of a cell that is no buffer, a port or a constant."""
    cells, outputs, alias = netlist
    by_net = {net: (name, pin) for name, (_, pins) in cells.items() for pin, net in pins.items() if pin in OUT_PINS}

    def root(net):
        for _ in range(10 ** 4):
            if net in ("1'b0", "1'h0"):
                return "0"
            if net in ("1'b1", "1'h1"):
                return "1"
            if net in by_net:
                name, pin = by_net[net]
                kind, pins = cells[name]
                if BUFFER.match(kind):
                    net = pins["A"]
                    continue
                if family(kind) == "sky130_fd_sc_hd__conb":
                    return "1" if pin == "HI" else "0"
                return f"{name}.{pin}"
            if net in alias:
                net = alias[net]
                continue
            return f"port {net}"
        raise AssertionError(net)
    return cells, outputs, root


def same_logic(before, after):
    """Differences between two netlists that are not buffers, sizes, constants or diodes."""
    a, out_a, root_a = drivers(parse(before))
    b, out_b, root_b = drivers(parse(after))
    skip = lambda kind: BUFFER.match(kind) or family(kind).endswith(("__conb", "__diode", "__tapvpwrvgnd"))  # noqa: E731
    left, right = ({n: c for n, c in x.items() if not skip(c[0])} for x in (a, b))
    wrong = sorted(set(left) ^ set(right))
    for n in set(left) & set(right):
        (ka, pa), (kb, pb) = left[n], right[n]
        ins = lambda pins, root: {p: root(v) for p, v in pins.items() if p not in OUT_PINS}  # noqa: E731
        if family(ka) != family(kb) or ins(pa, root_a) != ins(pb, root_b):
            wrong.append(n)
    wrong += [p for p in set(out_a) | set(out_b) if p not in out_a or p not in out_b or root_a(p) != root_b(p)]
    return wrong, len(left)


def clock_nets(netlist):
    """The nets that get a tree: the clock, and the gated clocks with many flip-flops or clock gates. A clock gate
    drives the few flip-flops of a word by itself. The database writes the brackets of a name with a backslash."""
    cells, _, alias = parse(netlist)
    root = lambda n: root(alias[n]) if n in alias else n  # noqa: E731
    sinks = {}
    for kind, pins in cells.values():
        if "CLK" in pins:
            sinks[root(pins["CLK"])] = sinks.get(root(pins["CLK"]), 0) + 1
    return ["clk"] + [re.sub(r"([\[\]])", r"\\\1", n) for n in sorted(sinks) if n != "clk" and sinks[n] > C.GATE_DRIVES]


def layout(openroad, name, top, netlist, log):
    """One circuit through the flow; numbers of the layout."""
    script, out = f"{SYN}/layout_{name}.tcl", f"{SYN}/out/{name}_layout.txt"
    (ROOT / script).write_text(SCRIPT.format(
        name=name, build=BUILD, syn=SYN, lib=LIB, netlist=netlist, top=top, period=C.CLOCK_NS, input_ns=C.INPUT_NS,
        utilization=C.UTILIZATION, density=C.DENSITY, iterations=C.ITERATIONS, fill=FILL, hold_margin=C.HOLD_MARGIN_NS,
        clock_nets=" ".join(clock_nets(netlist)), **C.ROUTING), encoding="ascii")
    p = subprocess.run([openroad, "-exit", "-no_splash", script], cwd=ROOT, capture_output=True, text=True)
    text = p.stdout.replace(str(ROOT) + "/", "")
    if p.returncode:
        raise RuntimeError(f"{name}: {text[-3000:]}\n{p.stderr[-2000:]}")
    # keep the log without the progress lines, times and memory of the router
    kept = [line for line in text.splitlines() if not re.search(r"Completing|elapsed time|memory|cpu time", line)]
    (ROOT / out).write_text("\n".join(kept) + "\n", encoding="utf-8")
    grab = lambda pat, last=True: (re.findall(pat, text) or [""])[-1 if last else 0]  # noqa: E731
    die = [float(v) for v in grab(r"Die area:\s+\( \d+ \d+ \) \( (\d+ \d+) \)").split()]
    areas, cells = cell_areas(), parse(f"{SYN}/out/{name}_routed.v")[0]
    before = parse(netlist)[0]
    size = lambda c: sum(areas[k] for k, _ in c.values())  # noqa: E731
    new = {n: c for n, c in cells.items() if n not in before}
    clock = {n: c for n, c in new.items() if n.startswith("clkbuf")}
    diodes = {n: c for n, c in new.items() if "diode" in c[0]}
    other = {n: c for n, c in new.items() if n not in clock and n not in diodes}
    wrong, compared = same_logic(netlist, f"{SYN}/out/{name}_routed.v")
    row = {"circuit": name, "cells_before": len(before), "area_before_um2": round(size(before), 2), "area_um2": round(size(cells), 2),
           "clock_buffers": len(clock), "clock_buffer_area_um2": round(size(clock), 2), "other_new_cells": len(other),
           "other_new_area_um2": round(size(other), 2), "antenna_diodes": len(diodes), "diode_area_um2": round(size(diodes), 2),
           "die_um2": round(die[0] * die[1] / 1e6, 1), "wire_length_um": int(grab(r"Total wire length = (\d+) um")),
           "vias": int(grab(r"Total number of vias = (\d+)")), "routing_passes": len(re.findall(r"Number of violations = \d+", text)),
           "routing_violations": int(grab(r"Number of violations = (\d+)")),
           "antenna_violations": int(grab(r"Found (\d+) net violations?") or -1),
           "cells_compared": compared, "logic_differences": len(wrong)}
    log.info(f"layout {row}" + (f" first differences: {wrong[:5]}" if wrong else ""))
    return row
