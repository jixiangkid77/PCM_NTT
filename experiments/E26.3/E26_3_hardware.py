"""E26.3: area, timing and energy of the check and of the digital transform with their clock trees and wires.

E26 to E27.2 stop at the netlist: an ideal clock, no wires. Here every circuit of the check, the
digital transform it is compared with and the small blocks beside the array are placed and routed
with one script and one set of settings (`E26_3_layout.py`), the wires are extracted, and the
windows of those experiments are simulated again with the delays of cells, clock tree and wires.
The energies of a protected array and of the transform in stages are added up as before.

Usage:  python experiments/E26.3/E26_3_hardware.py --openroad <program> --platform <folder> [--resume RUN] [--smoke]
Needs OpenROAD and the sky130hd platform of OpenROAD-flow-scripts, Icarus Verilog and OpenSTA (synth/README.md).
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)] + [str(HERE.parent / d) for d in
                                                            ("E27.2", "E26", "E26.1", "E26.2", "E28", "E29", "E25")]
import E26_3_config as C  # noqa: E402
import E26_3_layout as L  # noqa: E402
import E27_2_circuit as E  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402

F, G, H, HC = E.F, E.G, E.H, E.HC
ROOT, SYN, BUILD, SEVEN = runs.ROOT, L.SYN, L.BUILD, C.SEVEN
F.SYN = G.SYN = SYN
F.BUILD = G.BUILD = BUILD
MODE = "cell delays"                          # of the simulators of E26.1 and E26.2: delays from the SDF file
OLD = "checker4"
# the windows of a circuit: from E26.1 (F), E26.2 (G) or E27.2 (E), under the name that the circuit has there
WINDOWS = {"checker3, 256 points": [("F", "checker3")], f"{SEVEN}, 256 points": [("E", f"{SEVEN}, 256 points")],
           "reduction": [("F", "reduce"), ("G", "reduction of a stage output"), ("G", "reduction of two passes")],
           "buffer, 256 words": [("F", "buffer")], "digital transform": [("F", "ntt"), ("G", "digital transform")],
           f"{SEVEN}, 16 points": [("E", f"{SEVEN}, 16 points")]}
CORNERS = {"typical": F.LIB, "slow": F.SLOW_LIB}
ACTIVE = {}                                   # the circuit whose wires the power reports read


def key_of(circuit):
    return re.sub(r"\W+", "_", circuit)


# ------------------------------------------------------------------ timing, delays and power with the wires
def head(circuit, lib):
    key = key_of(circuit)
    return H.STA.format(lib=lib, out=f"{SYN}/out/{key}_routed", top=C.CIRCUITS[circuit][0], period=C.CLOCK_NS) + \
        "set_propagated_clock [all_clocks]\n", f"read_spef {BUILD}/{key}.spef\n"


def with_wire_delays(text):
    """SDF of OpenSTA for Icarus Verilog, which reads no INTERCONNECT entries: the delay of the wire behind an output,
    the mean over the pins it drives, is added to every path of the cell to this output."""
    wires, entry = {}, re.compile(r"\(INTERCONNECT (\S+) \S+ \(([-\d.]+)::[-\d.]+\) \(([-\d.]+)::[-\d.]+\)\)")
    for src, up, down in entry.findall(text):
        m = re.fullmatch(r"(.+)(?<!\\)\.(\w+)", src)
        if m:
            wires.setdefault((m[1], m[2]), []).append((float(up), float(down)))
    mean = {k: tuple(sum(x) / len(v) for x in zip(*v)) for k, v in wires.items()}
    path = re.compile(r"(IOPATH (?:\([^)]*\)|\S+) (\S+)) \(([-\d.]+)::[-\d.]+\) \(([-\d.]+)::[-\d.]+\)")
    out, cell, added = [], None, 0
    for line in text.splitlines():
        if "INTERCONNECT" in line:
            continue
        m = re.search(r"\(INSTANCE (\S*?)\)", line)
        cell = m[1] if m else cell

        def longer(p, cell=cell):
            up, down = mean.get((cell, p[2]), (0.0, 0.0))
            a, b = float(p[3]) + up, float(p[4]) + down
            return f"{p[1]} ({a:.4f}:{a:.4f}:{a:.4f}) ({b:.4f}:{b:.4f}:{b:.4f})"
        new = path.sub(longer, line)
        added += new != line
        out.append(new)
    longest = max((max(v) for v in mean.values()), default=0.0)
    # the entry of the top module held the wires only and is empty now
    top = r" \(CELL\n\s+\(CELLTYPE \"\w+\"\)\n\s+\(INSTANCE\)\n\s+\(DELAY\n\s+\(ABSOLUTE\n\s+\)\n\s+\)\n \)\n"
    text = re.sub(top, "", "\n".join(out) + "\n")
    return text, len(mean), longest


def timing(circuit, log):
    """Slack at both corners with the propagated clock, the clock tree, and the delays for the simulation."""
    key, row = key_of(circuit), {}
    for corner, lib in CORNERS.items():
        first, spef = head(circuit, lib)
        ports = F.PORTS.format(drive=HC.ABC_DRIVE, load=HC.ABC_LOAD).replace("set_input_delay 0 ", f"set_input_delay {C.INPUT_NS} ")
        tail = ("report_worst_slack -max -digits 4\nreport_worst_slack -min -digits 4\nreport_checks -path_delay max -digits 4\n"
                "report_checks -path_delay min -digits 4\nreport_check_types -max_slew -max_capacitance -violators\n"
                "report_clock_skew -digits 4\nreport_net -digits 5 clk\nreport_parasitic_annotation\n")
        if corner == "typical":
            tail += f"write_sdf -divider . -digits 4 {BUILD}/{key}_sta.sdf\n"
        script = f"{SYN}/timing_{key}_{corner}.tcl"
        (ROOT / script).write_text(first + ports + spef + tail, encoding="ascii")
        t = F.sh(["sta", "-no_splash", "-exit", script], f"{SYN}/out/{key}_timing_{corner}.txt")
        get = lambda pat: float(re.findall(pat, t)[0])  # noqa: E731
        low, high = map(float, re.search(r"Total capacitance: ([\d.]+)-([\d.]+)", t).groups())
        slew, cap = t.partition("max slew")[2].partition("max capacitance")[0], t.partition("max capacitance")[2]
        row[corner] = {"setup": get(r"worst slack max (-?[\d.]+)"), "hold": get(r"worst slack min (-?[\d.]+)"),
                       "slew": slew.count("VIOLATED"), "cap": cap.count("VIOLATED"), "clock_pF": (low + high) / 2,
                       "latency": max(abs(float(v)) for v in re.findall(r"(-?[\d.]+) (?:source|target) latency", t) or [0]),
                       "skew": abs(float((re.findall(r"(-?[\d.]+) setup skew", t) or [0])[0]))}
    text, nets, longest = with_wire_delays((ROOT / BUILD / f"{key}_sta.sdf").read_text())
    (ROOT / BUILD / f"{key}_sta.sdf").unlink()
    (ROOT / BUILD / f"{key}.sdf").write_text(text)
    for _, name in WINDOWS.get(circuit, [("G", circuit)]):
        target = ROOT / BUILD / (f"{name}.sdf" if name in ("checker3", "reduce", "buffer", "ntt") else f"{G.key_of(name)}.sdf")
        if target.name != f"{key}.sdf":
            shutil.copyfile(ROOT / BUILD / f"{key}.sdf", target)
    a, b = row["typical"], row["slow"]
    out = {"circuit": circuit, "setup_slack_ns": a["setup"], "hold_slack_ns": a["hold"], "max_transition_violations": a["slew"],
           "max_capacitance_violations": a["cap"], "clock_latency_ns": a["latency"], "clock_skew_ns": a["skew"],
           "clock_needed_slow_corner_ns": round(C.CLOCK_NS - b["setup"], 4), "hold_slack_slow_corner_ns": b["hold"],
           "transition_violations_slow_corner": b["slew"], "capacitance_violations_slow_corner": b["cap"],
           "nets_with_wire_delay": nets, "longest_wire_delay_ns": round(longest, 4),
           "clock_pin_net_mW": round(a["clock_pF"] * 1e-12 * C.VDD ** 2 / (C.CLOCK_NS * 1e-9) * 1e3, 6)}
    log.info(f"timing {out}")
    return out


def power(name, top, netlist, vcd, scope, tag):
    """The power of a window as E26 computes it, with the clock tree and the wires of the layout."""
    circuit = ACTIVE["circuit"]
    first, spef = head(circuit, F.LIB)
    out = f"{SYN}/out/{key_of(circuit)}_power_{G.key_of(name)}_{tag}"
    script = f"{BUILD}/power.tcl"
    (ROOT / script).write_text(first + spef + f"read_vcd -scope {scope}/DUT {vcd}\nreport_power -digits 6\n", encoding="ascii")
    p = F.sh(["sta", "-no_splash", "-exit", script], f"{out}.txt")
    grab = lambda g: float(re.search(rf"^{g}\s+\S+\s+\S+\s+\S+\s+(\S+)", p, re.M).group(1))  # noqa: E731
    got = {g.lower(): grab(g) for g in ("Sequential", "Combinational", "Clock", "Total")}
    for scale in C.WIRE_SCALES if ACTIVE.get("window") in C.WIRE_WINDOWS else []:
        other, wires = f"{BUILD}/{key_of(circuit)}_wires.spef", ""                   # the same activity with shorter wires
        if scale:
            full = (ROOT / BUILD / f"{key_of(circuit)}.spef").read_text()
            (ROOT / other).write_text(full.replace("*C_UNIT 1 PF", f"*C_UNIT {scale} PF").replace("*R_UNIT 1 OHM", f"*R_UNIT {scale} OHM"))
            wires = f"read_spef {other}\n"
        (ROOT / script).write_text(first + wires + f"read_vcd -scope {scope}/DUT {vcd}\nreport_power -digits 6\n", encoding="ascii")
        q = F.sh(["sta", "-no_splash", "-exit", script], f"{out}_wires_{scale}.txt")
        ACTIVE["scaled"][scale] = round(1e3 * float(re.search(r"^Total\s+\S+\s+\S+\s+\S+\s+(\S+)", q, re.M).group(1)), 6)
    return got


F.power = power


# ------------------------------------------------------------------ windows
def windows_of(run_dir, circuit, shared):
    """Every window of a circuit: name of the circuit there, window, cycles between outputs, outputs, and a function that
    simulates it and returns cycles, power and mismatches."""
    rows, (top, _) = [], C.CIRCUITS[circuit]
    netlist = f"{SYN}/out/{key_of(circuit)}_routed.v"
    for group, name in WINDOWS.get(circuit, [("G", circuit)]):
        if group == "F":
            kinds, ntt_args, red, bufs = shared["kinds"], shared["ntt_args"], shared["red"], shared["bufs"]
            for k, (label, tb, _, args, defs, periods, count, want) in enumerate(F.windows(name, kinds, ntt_args, red, bufs)):
                def go(k=k, tb=tb, args=args, defs=defs, count=count, want=want, name=name):
                    text, cycles, pw = F.simulate(run_dir, name, top, netlist, k, tb, args, defs, MODE, "edge", C.INPUT_NS)
                    return cycles, pw, F.check(name, text, count, want)
                rows.append((name, label, periods[1], count, go))
        elif group == "E":
            n = 256 if "256" in name else 16
            for k, (label, period, count, args, defs, want) in enumerate(E.windows(run_dir, n, shared["rules"][n])):
                def go(k=k, args=args, defs=defs, count=count, want=want, name=name):
                    text, cycles, pw = G.simulate(run_dir, name, netlist, str(k), args, defs, MODE)
                    got = H.parse(text, "C", 4, True)[0]
                    return cycles, pw, int(len(got) < count - 1) + int(sum(a != b for a, b in zip(got, list(want))))
                rows.append((name, label, period, count, go))
        else:
            rules = shared["small"]
            for k, w in enumerate(G.checker_windows(run_dir, name, rules) if name in G.REFS else G.other_windows(run_dir, name, rules)):
                def go(k=k, w=w, name=name):
                    text, cycles, pw = G.simulate(run_dir, name, netlist, str(k), w["args"], w["defs"], MODE)
                    return cycles, pw, w["check"](text)
                rows.append((name, w["window"], w["period"], w["count"], go))
    return rows


def before():
    """Energies per output of the same windows with the delays of the cells, before the layout."""
    get = {}
    for r in E.read_csv(f"{C.E26_1_RUN}/energy.csv"):
        if r["simulation"] == MODE and float(r["input_delay_ns"]) == C.INPUT_NS:
            get[r["design"], r["window"]] = float(r["energy_nJ"]) / max(int(r["transforms"]), 1)
    for path in (C.E26_2_RUN, C.E27_2_RUN):
        for r in E.read_csv(f"{path}/energy.csv"):
            if r["simulation"] == MODE:
                get[r["design"], r["window"]] = float(r["energy_nJ"]) / int(r["count"])
    return get


# ------------------------------------------------------------------ a protected array, and the transform in stages
def one_array(energy):
    """The check of the array of 256 rows: energies per transform against the array and against the digital transform."""
    rows_of_array = E.read_csv(f"{C.E10_1_RUN}/per_transform.csv")
    array = float(next(r for r in rows_of_array if r["case"] == "7681, residue")["energy_per_transform_nJ"])
    get = {(r["name"], r["window"]): r for r in energy}
    digital = get["ntt", "transforms back to back"]
    rows = []
    for r in energy:
        if r["name"] in ("checker3", f"{SEVEN}, 256 points", "reduce", "buffer", "ntt") and r["count"]:
            rows.append({"circuit": r["circuit"], "window": r["window"], "before_nJ": r["before_each_nJ"], "layout_nJ": r["energy_each_nJ"],
                         "share_of_array": f"{r['energy_each_nJ'] / array:.4f}",
                         "share_of_digital_before": f"{r['before_each_nJ'] / digital['before_each_nJ']:.4f}",
                         "share_of_digital_layout": f"{r['energy_each_nJ'] / digital['energy_each_nJ']:.4f}", "array_nJ": array})
    return rows


def paths(energy, stages):
    """Array, reduction, buffers and check added up, against the digital transform with the same inputs: the array as it is
    modelled, with its logic at the supply of the circuits, and with its converters at this supply too."""
    parts = {r["case"]: [float(r[f"{k}_per_transform_nJ"]) for k in ("energy", "adc", "accumulation", "other")]
             for r in E.read_csv(f"{C.E10_1_RUN}/per_transform.csv")}
    get, up, rows = {(r["name"], r["window"]): r for r in energy}, (C.VDD / C.ARRAY_VDD) ** 2, []

    def add(path, case, state, tag, blocks, digital):
        whole, adc, accumulation, other = parts[case]
        row = {"path": path, "check": state, "netlist": tag, "blocks_nJ": f"{blocks:.2f}", "digital_transform_nJ": f"{digital:.2f}"}
        for name, array in (("as_modelled", whole), ("logic_at_1.8_V", adc + (accumulation + other) * up), ("all_at_1.8_V", whole * up)):
            row.update({f"array_{name}_nJ": f"{array:.2f}", f"path_{name}_nJ": f"{array + blocks:.2f}",
                        f"{name}_over_digital": f"{(array + blocks) / digital:.3f}"})
        rows.append(row)
    four = f"{SEVEN}, 256 points"
    checks = [("three references, no error", "checker3", "no error, slow"), ("four references, no error", four, "no error, slow"),
              ("four references, one error", four, "one wrong coefficient, slow"),
              ("four references, two errors", four, "two wrong coefficients, values in A, slow")]
    for tag, column in (("before", "before_each_nJ"), ("layout", "energy_each_nJ")):
        e = lambda *k: get[k][column]  # noqa: E731
        for state, name, window in checks:
            n = {"no error": 0, "one error": 1, "two errors": 2}[state.split(", ")[1]]
            add("residues, one array of 256 rows", "7681, residue", state, tag,
                e("reduce", "array outputs at the cadence of the array") + e("buffer", f"{n} repair{'s' if n != 1 else ''} per transform")
                + e(name, window), e("ntt", "transforms back to back"))
        for state, name, window in checks:
            add("CBD(2), two passes on one array of 256 rows", "7681, sign split, CBD(2)", state, tag,
                e("reduction of two passes", "both passes, CBD(2)") + e("subtraction of two passes", "both passes, CBD(2)")
                + e("two buffers", "0 repairs, 720 cycles") + e(name, window),
                e("digital transform", "transforms back to back, CBD(2) residues"))
        for refs, way in ((3, "no repair"), (4, "repair of one by trial")):
            both = [float(s[f"protection_nJ_{tag}"]) + float(s[f"reduction_nJ_{tag}"]) for s in stages
                    if s["references"] == refs and s["way"] == way]
            for what, value in (("least", min(both)), ("most", max(both))):
                add("residues, two stages of 16 points", "stage of 16 points of E29, 1-bit cells", f"{refs} references, {way}, {what}", tag,
                    value, e("ntt", "transforms back to back"))
    return rows


def in_stages(energy):
    """The transform in two stages of 16 sub-transforms with the verdicts of E29: check, buffers and recomputation as E26.2
    and E27.2 add them up, before the layout and with it."""
    get = {(r["name"], r["window"]): r for r in energy}
    given_up = {tuple(r[k] for k in ("device", "calibration", "time")): float(r["given_up_by_rule_7"])
                for r in E.read_csv(f"{C.E27_2_RUN}/system.csv")}
    theirs = {tuple(r[k] for k in ("device", "calibration", "time")): r["rule_7_nJ_cell_delays"]
              for r in E.read_csv(f"{C.E27_2_RUN}/system.csv")}
    verdicts = {tuple(r[k] for k in ("device", "calibration", "time", "scheme")): r
                for r in E.read_csv(f"{C.E29_RUN}/system.csv") if r["radix"] == "16"}
    three, four = "3 references, repair or recompute", "4 references, repair or recompute"
    rows, same, long, blocks = [], True, G.C.STAGE_PERIOD, 32
    for s in E.read_csv(f"{C.E26_2_RUN}/system.csv"):
        case, way, refs = tuple(s[k] for k in ("device", "calibration", "time")), s["way"], int(s["references"])
        what = next(k for k, v in G.WAYS.items() if v == way)
        seven = refs == 4 and what == "checker"
        name = f"{SEVEN}, 16 points" if seven else f"{what}{refs}, 16 points"
        r = verdicts[case + (four if seven else three,)]
        one = float(verdicts[case + (three,)]["repaired_per_transform"])
        fixed, again = float(r["repaired_per_transform"]), float(r["recomputed_per_transform"])
        if what == "detector":
            fixed, again = 0.0, fixed + again
        up = given_up[case] if seven else 0.0
        single, two = min(one, fixed), max(fixed - one, 0.0) - up
        row = {"device": case[0], "calibration": case[1], "time": case[2], "references": refs, "way": way + (", rule 7" if seven else "")}
        for tag, column in (("before", "before_each_nJ"), ("layout", "energy_each_nJ")):
            e = [get[name, k][column] for k in (*G.KINDS, *([E.HALF_TURN] if seven else []))]
            hold = [get["buffer, 16 words", f"{n} repair{'s' if n != 1 else ''}, {long} cycles"][column] for n in range(3)]
            busy, slow = (get["recomputation, 16 points", w] for w in ("one after the other", f"one every {long} cycles"))
            length = busy["cycles"] / busy["count"]
            wait = (slow[column] - busy[column]) / (long - length)
            check = blocks * e[0] + single * (e[1] - e[0]) + two * (e[3] - e[0]) + again * (e[5] - e[0])
            check += up * (e[6] - e[0]) if seven else 0
            buffer = 2 * blocks * hold[0] + single * (hold[1] - hold[0]) + two * (hold[2] - hold[0])
            repeat = (again + up) * busy[column] + (blocks * long - (again + up) * length) * wait
            row.update({f"check_nJ_{tag}": f"{check:.3f}", f"buffers_nJ_{tag}": f"{buffer:.3f}", f"recomputation_nJ_{tag}": f"{repeat:.3f}",
                        f"protection_nJ_{tag}": f"{check + buffer + repeat:.3f}",
                        f"reduction_nJ_{tag}": f"{blocks * get['reduction of a stage output', 'outputs of a stage'][column]:.3f}",
                        f"digital_transform_nJ_{tag}": f"{get['ntt', 'transforms back to back'][column]:.2f}"})
        want = float(theirs[case] if seven else s["protection_nJ_cell_delays"])
        same &= abs(float(row["protection_nJ_before"]) - want) < 0.003 + 1e-5 * want
        row["array_nJ"] = s["array_nJ"]
        rows.append(row)
    return rows, same


# ------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--openroad", required=True)
    ap.add_argument("--platform", required=True)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    ap.add_argument("--layout-only", action="store_true", help="stop after the layouts; go on with --resume")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E26.3", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E26.3", stamp)
    log.info(f"E26.3 run {stamp}{' resumed' if a.resume else ''}: layout of the circuits of E26 to E27.2")
    for d in (BUILD, f"{SYN}/out"):
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    for d in ("rtl", "partial", "records"):
        (run_dir / d).mkdir(exist_ok=True)
    hashes = L.platform(a.platform, log)
    kept = lambda c: run_dir / "partial" / f"{key_of(c)}.json"  # noqa: E731
    state = {c: json.loads(kept(c).read_text()) if kept(c).exists() else {"layout": None, "timing": None, "energy": []} for c in C.CIRCUITS}
    save = lambda c: kept(c).write_text(json.dumps(state[c]))  # noqa: E731
    for c, (top, netlist) in C.CIRCUITS.items():
        if state[c]["layout"] is None:
            state[c]["layout"] = {**L.layout(a.openroad, key_of(c), top, netlist, log), "circuit": c}
            save(c)
    if a.layout_only:
        log.info("layouts done")
        return
    H.mapping_library()
    shared = {"rules": {n: E.rules_of(n, True) for n in (256, 16)}, "small": G.Rules()}
    shared["kinds"], shared["ntt_args"] = H.power_vectors(run_dir, H.Rules())
    shared["red"], _, shared["bufs"] = F.new_vectors(run_dir)
    old = before()
    for c in C.CIRCUITS:
        ACTIVE["circuit"] = c
        if state[c]["timing"] is None or not (ROOT / BUILD / f"{key_of(c)}.sdf").exists():
            state[c]["timing"] = timing(c, log)
            save(c)
        for k, (name, label, period, count, go) in enumerate(windows_of(run_dir, c, shared)):
            if k < len(state[c]["energy"]):
                continue
            ACTIVE.update(window=(name, label), scaled={})
            cycles, pw, wrong = go()
            r = H.energy_row(name, MODE, label, count, cycles, pw, state[c]["timing"]["clock_pin_net_mW"])
            each, was = r["energy_nJ"] / max(count, 1), old[name, label]
            row = {"circuit": c, "name": name, "window": label, "period_cycles": period, "count": count, "cycles": cycles,
                   **{x: r[x] for x in ("power_mW", "sequential_mW", "combinational_mW", "clock_mW", "clock_pin_net_mW", "energy_nJ")},
                   "energy_each_nJ": round(each, 5), "before_each_nJ": round(was, 5), "over_before": f"{each / was:.4f}",
                   "mismatches": wrong, "scaled": {str(k): v for k, v in ACTIVE["scaled"].items()}}
            state[c]["energy"].append(row)
            save(c)
            log.info(f"energy {row}")
    layouts = [state[c]["layout"] for c in C.CIRCUITS]
    times = [state[c]["timing"] for c in C.CIRCUITS]
    energy = [r for c in C.CIRCUITS for r in state[c]["energy"]]
    shorter = [{"circuit": r["circuit"], "window": r["window"], "power_mW": r["power_mW"],
                **{f"power_mW_wires_x_{k}": v for k, v in r["scaled"].items()},
                **{f"over_full_wires_x_{k}": f"{v / r['power_mW']:.4f}" for k, v in r["scaled"].items()}} for r in energy if r["scaled"]]
    tables, same = {"layout": layouts, "timing": times, "energy": [{k: v for k, v in r.items() if k != "scaled"} for r in energy]}, True
    if not a.smoke:
        tables["wires"], tables["one_array"] = shorter, one_array(energy)
        tables["stages"], same = in_stages(energy)
        tables["paths"] = paths(energy, tables["stages"])
    for name, rows in tables.items():
        report.table(run_dir, name, rows, log)
    log.info(f"nets over the antenna limit: {sum(r['antenna_violations'] for r in layouts)} in "
             f"{sum(r['antenna_violations'] > 0 for r in layouts)} of {len(layouts)} circuits")
    gates = {"G1_routed_without_violations": all(r["routing_violations"] == 0 for r in layouts),
             "G2_the_logic_is_that_of_the_netlist": all(r["logic_differences"] == 0 for r in layouts),
             "G3_timing_met_at_the_typical_corner": all(
                 r["setup_slack_ns"] > 0 and r["hold_slack_ns"] >= 0 and r["max_transition_violations"] == 0
                 and r["max_capacitance_violations"] == 0 for r in times),
             "G4_outputs_equal_the_model": all(r["mismatches"] == 0 for r in energy), "R0_sums_of_E26_2_and_E27_2": bool(same)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    for c in C.CIRCUITS:                                               # the layouts and their wires: records of the run
        for ext in ("def", "spef"):
            shutil.copyfile(ROOT / BUILD / f"{key_of(c)}.{ext}", run_dir / "records" / f"{key_of(c)}.{ext}")
    files = [HERE / f for f in ("E26_3_config.py", "E26_3_layout.py", "E26_3_hardware.py")]
    files += [HERE.parent / d / f for d, f in (("E26", "E26_config.py"), ("E26", "E26_hardware.py"), ("E26.1", "E26_1_config.py"),
                                               ("E26.1", "E26_1_cell_delays.py"), ("E26.2", "E26_2_config.py"),
                                               ("E26.2", "E26_2_staged_check.py"), ("E27.2", "E27_2_circuit.py"),
                                               ("E27.2", "E27_2_config.py"))]
    files += sorted((ROOT / "src" / "pcm_ntt").glob("*.py")) + [ROOT / net for _, net in C.CIRCUITS.values()]
    files += [ROOT / f"{SYN}/out/{key_of(c)}_routed.v" for c in C.CIRCUITS] + [ROOT / F.SDF_TOP]
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files,
                     {"gates": gates, "technology_files": hashes})
    shutil.rmtree(run_dir / "partial")
    log.info("done")


if __name__ == "__main__":
    main()
