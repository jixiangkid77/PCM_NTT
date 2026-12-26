"""E26.1: the circuits of E26 with their inputs at the clock edge and the delays of their cells, and the two
blocks the check needs beside the array.

The testbenches of E26 change the inputs of a circuit half a period after the clock edge, so in each cycle its
logic switches once after the registers and once more after the inputs; and every gate there switches at once.
Here the inputs change with the outputs of the registers, as they do when registers drive them, and the gated
netlists of E26 (the checkers with three and four references and the digital transform) and two new blocks are
simulated twice: with every gate switching at once, and with the delay of every cell annotated from the timing
that OpenSTA gives the netlist, which adds the glitches of the logic. The windows of E26 are simulated once more
as E26 did, for the comparison with its energies. The two new blocks are the reduction of an array output mod q,
which any user of the array needs, and the buffer that holds the outputs of a transform until its verdict, which
a repair needs. The array of E10.1 sets the cadence, and every energy per transform is set against its energy
and against the digital transform.

Usage:  python experiments/E26.1/E26_1_cell_delays.py [--smoke]
Needs Icarus Verilog, yosys and OpenSTA, with the library files named in synth/README.md.
"""
import argparse
import csv
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E26")]
import E26_1_config as C  # noqa: E402
import E26_config as HC  # noqa: E402
import E26_hardware as H  # noqa: E402
from pcm_ntt import runs  # noqa: E402
from pcm_ntt.transform import ntt_matrix  # noqa: E402

ROOT, SYN, BUILD = runs.ROOT, "synth/E26.1", "build/E26.1"
LIB, SLOW_LIB = H.LIB, H.SLOW_LIB
SDF_TOP = "tb/E26.1/sdf_annotate.v"
TB_NEW = {"reduce": ("tb_reduce", "tb/E26.1/tb_reduce.v"), "buffer": ("tb_buffer", "tb/E26.1/tb_buffer.v")}
TB_EDGE = {"tb_stream": "tb/E26.1/tb_stream_edge.v", "tb_stream4": "tb/E26.1/tb_stream4_edge.v",
           "tb_ntt": "tb/E26.1/tb_ntt_edge.v"}
E26_RUN = "results/E26/20261225_1425"
OUT_KEYS = ("C ", "T ", "W ", "Y ", "R ", "B ")       # the lines a testbench prints for its outputs


def sh(cmd, out=None):
    """Run a tool from the top of the repository; its output without Icarus's notes on the VCD file."""
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"{' '.join(map(str, cmd[:3]))} ...\n{p.stdout[-3000:]}\n{p.stderr[-3000:]}")
    text = "".join(line for line in p.stdout.splitlines(True) if not line.startswith("VCD info:"))
    if out:
        (ROOT / out).write_text(text, encoding="utf-8")
    return text


def timing_models():
    """The cell models of the PDK with their delay paths, for a simulation with the delays of the cells.

    Icarus Verilog does not create the delayed copies of data and clock that the timing checks of
    the flip-flops and latches drive, so those copies would stay unknown: the timing checks are
    left out and every delayed copy is replaced by the signal itself. Delays come from the paths
    of each cell, annotated from the SDF.
    """
    t = (ROOT / "synth/cells/sky130_fd_sc_hd.v").read_text()
    t = re.sub(r"(?m)^\s*\$(setuphold|width|recrem|setup|hold|removal|recovery|period|nochange|skew)\s*\(.*?\)\s*;\s*$", "", t)
    t = re.sub(r"(?m)^\s*wire\s+\w+_delayed\s*;\s*$", "", t)
    t = re.sub(r"\b(\w+?)_delayed\b", r"\1", t)
    t = re.sub(r",\s*notifier\s*,", ", ,", t)
    assert "_delayed" not in t and "$setuphold" not in t
    (ROOT / BUILD / "cells_timing.v").write_text(t)
    return [f"{BUILD}/cells_timing.v", "synth/cells/primitives.v"]


# ------------------------------------------------------------------ timing and power
PORTS = """set ins [delete_from_list [all_inputs] [get_ports clk]]
set_input_delay 0 -clock clk $ins
set_output_delay 0 -clock clk [all_outputs]
set_driving_cell -lib_cell {drive} $ins
set_load {load} [all_outputs]
"""


def timing(name, top, netlist, lib=LIB, tag="", sdf=False):
    """Setup and hold slack with an ideal clock and the ports at the clock edge; pins above a limit of the
    library; the clock net from the input pin; with sdf the delays of every cell for the simulation."""
    out = f"{SYN}/out/{name}"
    head = H.STA.format(lib=lib, out=netlist[:-2], top=top, period=C.CLOCK_NS) + \
        PORTS.format(drive=HC.ABC_DRIVE, load=HC.ABC_LOAD)
    tail = ("report_checks -path_delay max -digits 4\nreport_checks -path_delay min -digits 4\n"
            "report_worst_slack -max -digits 4\nreport_worst_slack -min -digits 4\n"
            "report_check_types -max_slew -max_capacitance -violators\nreport_net -digits 5 clk\n")
    if sdf:
        tail += f"write_sdf -divider . -digits 4 {BUILD}/{name}.sdf\n"
    script = f"{SYN}/timing{tag}_{name}.tcl"
    (ROOT / script).write_text(head + tail, encoding="ascii")
    t = sh(["sta", "-no_splash", "-exit", script], f"{out}_timing{tag}.txt")
    setup = float(re.findall(r"worst slack max (-?[\d.]+)", t)[-1])
    hold = float(re.findall(r"worst slack min (-?[\d.]+)", t)[-1])
    def violators(head):
        if head not in t:
            return 0
        rest = t.split(head, 1)[1]
        for stop in ("max slew", "max capacitance", "Net clk"):
            if stop != head and stop in rest:
                rest = rest.split(stop, 1)[0]
        return rest.count("VIOLATED")
    lo, hi = map(float, re.search(r"Total capacitance: ([\d.]+)-([\d.]+)", t).groups())
    if sdf:                                       # Icarus reads min:typ:max; OpenSTA writes min::max
        p = ROOT / BUILD / f"{name}.sdf"
        text = re.sub(r"\(([-0-9.]+)::([-0-9.]+)\)", r"(\1:\1:\2)", p.read_text())
        # the clock stays ideal, as in the timing: a clock gate passes the clock without delay (without a clock
        # tree a gated clock drives its flip-flops through one cell, late against the data of the others)
        text = re.sub(r'(\(CELLTYPE "sky130_fd_sc_hd__dlclkp_\d+"\).*?)\(IOPATH CLK GCLK [^\n]*\n',
                      r"\1(IOPATH CLK GCLK (0:0:0) (0:0:0))\n", text, flags=re.S)
        p.write_text(text)
    return {"setup": setup, "hold": hold, "slew": violators("max slew"), "cap": violators("max capacitance"),
            "clock_pin_net_pF": (lo + hi) / 2}


def power(name, top, netlist, vcd, scope, tag):
    """Power of a window as E26 computes it: the library, the netlist, the clock and the activity."""
    out = f"{SYN}/out/{name}"
    tcl = f"{SYN}/power_{name}_{tag}.tcl"
    (ROOT / tcl).write_text(H.STA.format(lib=LIB, out=netlist[:-2], top=top, period=C.CLOCK_NS) +
                            f"read_vcd -scope {scope}/DUT {vcd}\nreport_power -digits 6\n", encoding="ascii")
    p = sh(["sta", "-no_splash", "-exit", tcl], f"{out}_power_{tag}.txt")
    grab = lambda g: float(re.search(rf"^{g}\s+\S+\s+\S+\s+\S+\s+(\S+)", p, re.M).group(1))
    return {g.lower(): grab(g) for g in ("Sequential", "Combinational", "Clock", "Total")}


# ------------------------------------------------------------------ new blocks
def synthesize(name, top, src):
    """The new blocks through the flow of E26 (its mapping library, abc with the delay target)."""
    out = f"{SYN}/out/{name}"
    script = f"{SYN}/{name}.ys"
    (ROOT / script).write_text(H.YS.format(lib=LIB, maplib=H.MAPLIB, out=out, src=" ".join(src), top=top,
                                           defs=" ".join(H.SIZE + ["-DGATE_CELL"]), delay=int(C.CLOCK_NS * 1000),
                                           constr=H.CONSTR), encoding="ascii")
    sh(["yosys", "-q", "-s", script])
    net = (ROOT / f"{out}.v").read_text().split("\n", 1)
    (ROOT / f"{out}.v").write_text(net[1].lstrip("\n") if net[0].startswith("/*") else "\n".join(net))
    stat = (ROOT / f"{out}_stat.txt").read_text()
    return f"{out}.v", float(re.findall(r"Chip area for .*?: ([\d.]+)", stat)[-1])


def new_vectors(run_dir):
    """Array outputs before reduction (W x over the integers), 34-bit inputs that test the reduction, and
    outputs with repairs for the buffer."""
    d, q = run_dir / "rtl", HC.Q
    rng = np.random.default_rng(C.REDUCE_SEED)
    W = ntt_matrix(HC.N, q, HC.OMEGA)
    x = rng.integers(0, q, (HC.N, C.REDUCE_VALUES // HC.N))
    s = (W @ x).T.ravel()                                       # unreduced, at most 256 (q - 1)^2
    H.write_hex(d / "reduce_s.hex", s, 9)
    top = 256 * (q - 1) ** 2
    corner = [1 << k for k in range(34)] + [top, top - 1, (1 << 34) - 1, (1 << 33) - 1, (1 << 32) - 1, q, q - 1,
                                            2 * q - 1, (top // q) * q, (top // q) * q - 1, 0]
    test = np.r_[corner, rng.integers(0, 1 << 34, C.REDUCE_TESTS - len(corner), dtype=np.int64)]
    H.write_hex(d / "reduce_test.hex", test, 9)
    rng = np.random.default_rng(C.BUFFER_SEED)
    bufs = {}
    for k, repairs in enumerate((0, 1, 2)):
        y = (W @ rng.integers(0, q, (HC.N, C.BUFFER_TRANSFORMS))) % q
        F, want = [], y.T.copy()
        for c in range(C.BUFFER_TRANSFORMS):
            where = rng.choice(HC.N, 2, replace=False)
            for j in range(2):
                v, val = int(j < repairs), int(rng.integers(1, q))
                F.append((v << 23) | (int(where[j]) << 13) | val)
                if v:
                    want[c, where[j]] = (want[c, where[j]] - val) % q
        H.write_hex(d / f"buffer_y_{k}.hex", y.T.ravel(), 4)
        H.write_hex(d / f"buffer_f_{k}.hex", F, 6)
        bufs[repairs] = ([f"+Y={runs.rel(d)}/buffer_y_{k}.hex", f"+F={runs.rel(d)}/buffer_f_{k}.hex"], want)
    red = ([f"+S={runs.rel(d)}/reduce_s.hex"], s % q)
    red_test = ([f"+S={runs.rel(d)}/reduce_test.hex"], test % q)
    return red, red_test, bufs


# ------------------------------------------------------------------ windows
def windows(design, kinds, ntt_args, red, bufs):
    """label, tb, plusargs with the cadence of E26, plusargs with the cadence of the array of E10.1, defines,
    cycles per transform at those two cadences, transforms in the window, what the outputs must be."""
    gap = C.PERIOD - 1 - HC.N * HC.SLOW[0]          # the begin, the coefficients, then idle cycles
    if design in H.CHECKERS:
        c = H.CHECKERS[design]
        tb, refs = Path(c["stream"]).stem, c["refs"]
        defs = [f"-DCASES={HC.POWER_TRANSFORMS + 2}"]
        rows = []
        for k, cads in H.KINDS[design]:
            for cad in cads:
                p, g = getattr(HC, cad.upper())
                base = kinds[k][refs][0] + [f"+P={p}"]
                rows.append((f"{k}, {cad}", tb, base + [f"+GAP={g}", "+WINDOW"],
                             base + [f"+GAP={gap if cad == 'slow' else g}", "+WINDOW"], defs,
                             (1 + HC.N * p + g, C.PERIOD) if cad == "slow" else ("", ""),
                             HC.POWER_TRANSFORMS, kinds[k][refs][1]))
        idle = kinds["no error"][refs][0] + [f"+IDLE={HC.IDLE_CYCLES}"]
        rows.append(("idle", tb, idle, idle, defs, ("", ""), 0, None))
        return rows
    if design == "ntt":
        x = np.array([int(v, 16) for v in (ROOT / ntt_args[0][3:]).read_text().split()]).reshape(HC.NTT_POWER, HC.N)
        want = (ntt_matrix(HC.N, HC.Q, HC.OMEGA) @ x.T % HC.Q).T
        defs = [f"-DCASES={HC.NTT_POWER}"]
        idle = ntt_args + [f"+IDLE={HC.IDLE_CYCLES}"]
        return [("transforms back to back", "tb_ntt", ntt_args, ntt_args, defs, ("", ""), HC.NTT_POWER, want),
                ("idle", "tb_ntt", idle, idle, defs, ("", ""), 0, None)]
    tb = TB_NEW[design][0]
    defs = [f"-DPERIOD={C.PERIOD}"]
    if design == "reduce":
        return [("array outputs at the cadence of the array", tb, None, red[0], defs + [f"-DCASES={C.REDUCE_VALUES}"],
                 ("", C.PERIOD), C.REDUCE_VALUES // HC.N, red[1])]
    return [(f"{k} repair{'s' if k != 1 else ''} per transform", tb, None, bufs[k][0],
             defs + [f"-DCASES={C.BUFFER_TRANSFORMS}"], ("", C.PERIOD), C.BUFFER_TRANSFORMS, bufs[k][1]) for k in bufs]


def check(design, txt, count, want):
    """Mismatches of a window against the model."""
    if want is None:
        return 0
    if design in H.CHECKERS:
        got = list(H.parse(txt, "C", H.CHECKERS[design]["refs"], True)[0])
        # the verdict of the last decision in the window may come on its closing edge
        return int(len(got) < count - 1) + int(sum(a != b for a, b in zip(got, list(want))))
    if design == "ntt":
        got = np.array([[int(v) for v in line.split()[2:]] for line in txt.splitlines() if line.startswith("Y ")])
        return int(got.shape != want.shape) or int((got != want).sum())
    if design == "reduce":
        got = [int(line.split()[1]) for line in txt.splitlines() if line.startswith("R ")]
        return int(len(got) != len(want)) or int(sum(a != int(b) for a, b in zip(got, want)))
    got = np.array([[int(v) for v in line.split()[2:]] for line in txt.splitlines() if line.startswith("B ")])
    return int(got.shape != want.shape) or int((got != want).sum())


def out_lines(txt):
    return [line for line in txt.splitlines() if line.startswith(OUT_KEYS)]


def simulate(run_dir, design, top, netlist, k, tb, args, defs, mode, inputs, d, power_too=True):
    """One window of a netlist (or of the RTL): with every gate at once, or with the delays of its cells; the
    inputs as E26 sets them (half a period after the edge) or d ns after the rising edge."""
    tag = f"{k}_{mode.replace(' ', '_')}_{inputs}" + (f"_{d:g}ns" if inputs == "edge" else "")
    vvp, vcd = f"{BUILD}/sim_{design}_{tag}.vvp", f"{BUILD}/sim_{design}_{tag}.vcd"
    if design in TB_NEW:
        src, top_tb = TB_NEW[design][1], tb
    elif inputs == "edge":
        src, top_tb = TB_EDGE[tb], f"{tb}_edge"
    else:
        src, top_tb = (H.CHECKERS[design]["stream"] if design in H.CHECKERS else H.NTT_TB), tb
    if mode == "rtl":
        cmd = [*H.SIZE, *defs, "-s", top_tb, *C.NEW[design][1], src]
    elif mode == "zero delay":
        cmd = [*H.GATE_SIM, *H.SIZE, *defs, "-s", top_tb, *H.CELLS, netlist, src]
    else:
        cmd = ["-gspecify", f"-DTB={top_tb}", *H.SIZE, *defs, "-s", top_tb, "-s", "sdf_annotate",
               *timing_models()[::-1], netlist, src, SDF_TOP]
        args = args + [f"+SDF={BUILD}/{design}.sdf"]
    sh(["iverilog", "-g2012", "-o", vvp, *cmd])
    plus = [f"+D={d}"] if inputs == "edge" else []
    txt = sh(["vvp", "-n", vvp, *args, *plus] + ([f"+VCD={vcd}"] if power_too else []),
             runs.rel(run_dir / "rtl" / f"sim_{design}_{tag}.txt"))
    (ROOT / vvp).unlink()
    if not power_too:
        return txt, None, None
    # a checker reports T for its idle window and W for the others; the other testbenches W
    key = "T" if tb in ("tb_stream", "tb_stream4") and "+IDLE" in " ".join(args) else "W"
    cycles = int(re.search(rf"^{key} (\d+)", txt, re.M).group(1))
    pw = power(design, top, netlist, vcd, top_tb, tag)
    (ROOT / vcd).unlink()
    return txt, cycles, pw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    if a.smoke:
        for key, v in C.SMOKE.items():
            setattr(C, key, v)
        for key, v in HC.SMOKE.items():
            setattr(HC, key, v)
    run_dir, stamp = runs.new_run("E26.1", "_smoke" if a.smoke else "")
    log = runs.get_logger("E26.1", stamp)
    log.info(f"E26.1 run {stamp}: the circuits of E26 and two blocks beside the array, inputs at the clock edge, "
             f"with the delays of their cells")
    (ROOT / BUILD).mkdir(parents=True, exist_ok=True)
    (ROOT / SYN / "out").mkdir(parents=True, exist_ok=True)
    (run_dir / "rtl").mkdir(exist_ok=True)
    # the array of E10.1: energy and time of one transform
    with open(ROOT / C.E10_1_RUN / "per_transform.csv", encoding="utf-8") as f:
        arr = next(r for r in csv.DictReader(f) if r["case"] == C.ARRAY_CASE)
    array, array_ns = float(arr["energy_per_transform_nJ"]), float(arr["time_per_transform_ns"])
    assert array_ns == C.PERIOD * C.CLOCK_NS, (array_ns, C.PERIOD)
    log.info(f"array of E10.1 run {Path(C.E10_1_RUN).name} ({C.ARRAY_CASE}): {array} nJ and {array_ns} ns per "
             f"transform, {C.PERIOD} cycles at {C.CLOCK_NS} ns")
    total, dropped = H.mapping_library()
    rules = H.Rules()
    kinds, ntt_args = H.power_vectors(run_dir, rules)
    # the windows of E26: the same complete outputs as its formal run (its rtl/ is in the records of E26)
    mine = sorted((run_dir / "rtl").glob("power_*.hex"))
    theirs = sorted((ROOT / E26_RUN / "rtl").glob("power_*.hex"))
    same = bool(mine) and [f.name for f in mine] == [f.name for f in theirs] and \
        all(f.read_bytes() == g.read_bytes() for f, g in zip(mine, theirs))
    log.info(f"R0 the {len(mine)} files of the windows equal those of E26 run {Path(E26_RUN).name} "
             f"({len(theirs)} there): {same}")
    red, red_test, bufs = new_vectors(run_dir)
    with open(ROOT / E26_RUN / "implementation.csv", encoding="utf-8") as f:
        e26_area = {r["design"]: float(r["area_um2"]) for r in csv.DictReader(f) if r["build"] == "gated"}
    with open(ROOT / E26_RUN / "energy.csv", encoding="utf-8") as f:
        e26_energy = {(r["design"], r["window"]): r["energy_nJ"] for r in csv.DictReader(f) if r["build"] == "gated"}

    designs = {k: (top, path, e26_area[k]) for k, (top, path) in C.FROM_E26.items()}
    for k, (top, src) in C.NEW.items():
        net, area = synthesize(k, top, src)
        designs[k] = (top, net, area)
    impl, energy, functional, same_energy, lines = [], [], [], [], []
    for design, (top, netlist, area) in designs.items():
        typ = timing(design, top, netlist, sdf=True)
        slow = timing(design, top, netlist, lib=SLOW_LIB, tag="_slow")
        clk_mw = typ["clock_pin_net_pF"] * 1e-12 * C.VDD ** 2 / (C.CLOCK_NS * 1e-9) * 1e3
        impl.append({"design": design, "netlist": netlist, "cell_area_um2": area,
                     "setup_slack_ns": typ["setup"], "hold_slack_ns": typ["hold"],
                     "max_transition_violations": typ["slew"], "max_capacitance_violations": typ["cap"],
                     "clock_pin_net_pF": round(typ["clock_pin_net_pF"], 5), "clock_pin_net_mW": round(clk_mw, 6),
                     "setup_slack_slow_corner_ns": slow["setup"],
                     "clock_needed_slow_corner_ns": round(C.CLOCK_NS - slow["setup"], 4),
                     "max_transition_violations_slow_corner": slow["slew"],
                     "max_capacitance_violations_slow_corner": slow["cap"]})
        log.info(f"implementation {impl[-1]}")
        for k, (label, tb, args26, args, defs, periods, count, want) in enumerate(windows(design, kinds, ntt_args,
                                                                                            red, bufs)):
            runs_of = [("zero delay", "E26", None, args26, periods[0])] if args26 else []
            runs_of += [(m, "edge", C.EDGE_DELAY_NS[m], args, periods[1]) for m in ("zero delay", "cell delays")]
            if design in H.CHECKERS and label == "no error, slow":
                runs_of += [("cell delays", "edge", d, args, periods[1]) for d in C.SENSITIVITY_NS]
            out = {}
            for mode, inputs, d, plus, period in runs_of:
                txt, cycles, pw = simulate(run_dir, design, top, netlist, k, tb, plus, defs, mode, inputs, d)
                row = H.energy_row(design, mode, label, count, cycles, pw, impl[-1]["clock_pin_net_mW"])
                row = {"design": design, "simulation": row.pop("build"), "inputs": inputs,
                       "input_delay_ns": d if inputs == "edge" else C.CLOCK_NS / 2, "window": row.pop("window"),
                       "period_cycles": period, **{key: v for key, v in row.items() if key != "design"},
                       "mismatches": check(design, txt, count, want)}
                energy.append(row)
                log.info(f"energy {row}")
                out[(mode, inputs, d)] = out_lines(txt)
                if inputs == "E26" and (design, label) in e26_energy:
                    same_energy.append(f"{row['energy_nJ']}" == f"{float(e26_energy[(design, label)])}")
            # the output lines of a window are the same in every simulation with the inputs at the edge, and with
            # the inputs of E26 at the same cadence; at another cadence its verdict lines are the same
            ref = out[("zero delay", "edge", C.EDGE_DELAY_NS["zero delay"])]
            for (mode, inputs, d), got in out.items():
                if inputs == "edge" or not periods[0]:
                    ok = got == ref
                else:
                    a_, b_ = [x for x in got if x.startswith("C ")], [x for x in ref if x.startswith("C ")]
                    ok = bool(a_) and a_ == b_[:len(a_)]
                lines.append(ok)
                if not ok:
                    log.info(f"lines differ: {design} {label} {mode} {inputs} {d}")
        if design == "reduce":
            for mode in ("rtl", "zero delay", "cell delays"):
                txt, _, _ = simulate(run_dir, design, top, netlist, "test", "tb_reduce", red_test[0],
                                     [f"-DPERIOD={C.PERIOD}", f"-DCASES={len(red_test[1])}"], mode, "edge",
                                     C.EDGE_DELAY_NS.get(mode, 1.0), power_too=False)
                functional.append({"design": design, "test": "34-bit inputs: every single bit, the largest values, "
                                   "uniform ones", "simulation": mode, "values": len(red_test[1]),
                                   "mismatches": check(design, txt, 0, red_test[1])})
                log.info(f"functional {functional[-1]}")
        if design == "buffer":
            for k, n in enumerate(bufs):
                txt, _, _ = simulate(run_dir, design, top, netlist, f"test{k}", "tb_buffer", bufs[n][0],
                                     [f"-DPERIOD={C.PERIOD}", f"-DCASES={C.BUFFER_TRANSFORMS}"], "rtl", "edge", 1.0,
                                     power_too=False)
                functional.append({"design": design, "test": f"{n} repair{'s' if n != 1 else ''} per transform",
                                   "simulation": "rtl", "values": C.BUFFER_TRANSFORMS * HC.N,
                                   "mismatches": check(design, txt, 0, bufs[n][1])})
                log.info(f"functional {functional[-1]}")
    zero = {(r["design"], r["window"]): r for r in energy if r["simulation"] == "zero delay" and r["inputs"] == "edge"}
    for r in energy:
        z = zero[(r["design"], r["window"])]
        r["over_zero_delay"] = f"{r['energy_nJ'] / z['energy_nJ']:.4f}" if r["inputs"] == "edge" and z["energy_nJ"] else ""
    runs.save_csv(run_dir / "implementation.csv", impl)
    runs.save_csv(run_dir / "energy.csv", energy)
    runs.save_csv(run_dir / "functional.csv", functional)
    # every energy per transform with the inputs at the edge against the array and against the digital transform
    # of the same simulation
    digital = {(r["simulation"], r["input_delay_ns"]): r["energy_per_transform_nJ"] for r in energy
               if r["design"] == "ntt" and r["window"] == "transforms back to back" and r["inputs"] == "edge"}
    comparison = [{"design": r["design"], "simulation": r["simulation"], "input_delay_ns": r["input_delay_ns"],
                   "window": r["window"], "energy_per_transform_nJ": r["energy_per_transform_nJ"], "array_nJ": array,
                   "share_of_array": f"{r['energy_per_transform_nJ'] / array:.4f}",
                   "share_of_digital_transform": f"{r['energy_per_transform_nJ'] / digital[key]:.4f}"
                   if (key := (r["simulation"], r["input_delay_ns"])) in digital else ""}
                  for r in energy if r["energy_per_transform_nJ"] != "" and r["inputs"] == "edge"]
    runs.save_csv(run_dir / "comparison.csv", comparison)
    gates = {"G1_outputs_equal_the_model_and_across_simulations": all(r["mismatches"] == 0 for r in energy)
             and all(r["mismatches"] == 0 for r in functional) and bool(lines) and all(lines),
             "G2_energies_with_the_inputs_of_E26_equal_E26": bool(same_energy) and all(same_energy),
             "G3_timing_met_at_the_typical_corner": all(r["setup_slack_ns"] > 0 and r["hold_slack_ns"] >= 0
                                                        and r["max_transition_violations"] == 0
                                                        and r["max_capacitance_violations"] == 0 for r in impl),
             "R0_windows_of_E26": same}
    if a.smoke:
        gates.pop("G2_energies_with_the_inputs_of_E26_equal_E26")
        gates.pop("R0_windows_of_E26")
    for key, v in gates.items():
        log.info(f"{key}: {'PASS' if v else 'FAIL'}")
    code = [HERE / f for f in ("E26_1_config.py", "E26_1_cell_delays.py")] + [HERE.parent / "E26" / f for f in
                                                                              ("E26_config.py", "E26_hardware.py")]
    code += sorted((ROOT / "src" / "pcm_ntt").glob("*.py"))
    code += [ROOT / p for p in ["rtl/E26/clock_gate.v", "rtl/E26.1/reduce_fold.v", "rtl/E26.1/output_buffer.v",
                                TB_NEW["reduce"][1], TB_NEW["buffer"][1], *TB_EDGE.values(), H.CHECKERS["checker3"]["stream"],
                                H.CHECKERS["checker4"]["stream"], H.NTT_TB, SDF_TOP, H.CONSTR,
                                f"{C.E10_1_RUN}/per_transform.csv"] + [path for _, path in C.FROM_E26.values()]]
    runs.save_config(run_dir, {key: getattr(C, key) for key in dir(C) if key.isupper() and key != "SMOKE"}, code,
                     {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
