"""E5.1: area and energy of the arithmetic units and of the checker built from them.

Units: modular adder, Barrett multiplier, multiplier by a constant (w^-1, w^-2 and N), and two
accumulators. Each is checked on 4096 vectors as RTL and as a sky130 netlist; the power of the
netlist comes from its simulated activity at 10 ns. Energy per operation: (internal + switching)
power x 10 ns; "idle" is the same with the clock running and the inputs held. The energy of the
checks follows from the units and the number of operations of one 256-point transform.

The checker (rtl/E5.1/protection.v) is synthesized flat, with its hierarchy and block by block;
its clocks are counted on seven outputs and its power is taken in windows of one check.
Library files: synth/README.md.
"""
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.checker import Checker  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

ROOT = runs.ROOT
N, Q, VECTORS, PERIOD_NS, GROUP = 256, 7681, 4096, 10, 91
SEED, CASE_SEED = 20260724, 20260801
LIB = "synth/sky130_fd_sc_hd__tt_025C_1v80.lib"
CELLS = ["synth/cells/primitives.v", "synth/cells/sky130_fd_sc_hd.v"]
SYN, OUT, BUILD = "synth/E5.1", "synth/E5.1/out", "build/E5.1"
CONSTANTS = {"c1": (5653, []), "c2": (3449, ["-DMC_SECOND"]), "c3": (256, ["-DMC_THIRD"])}
# unit, q, tag, accumulator width, input width, constant
UNITS = [("modmul_const", 7681, "q7681c1", 32, 10, "c1"), ("modmul_const", 7681, "q7681c2", 32, 10, "c2"),
         ("modmul_const", 7681, "q7681c3", 32, 10, "c3")]
UNITS += [(u, q, f"q{q}", 32, 10, None) for q in (7681, 3329)
          for u in ("modadd", "modmul_barrett", "shift_accum", "shift_accum_horner")]
UNITS += [("shift_accum_horner", 7681, "aw16", 16, 3, None), ("shift_accum_horner", 7681, "aw10", 10, 3, None)]
CHECKER = ["rtl/E5.1/protection.v", "rtl/E5.1/modadd.v", "rtl/E5.1/modmul_const.v", "rtl/E5.1/modmul_barrett.v"]
SIZE = ["-DQ_MODULUS=7681", "-DQ_WIDTH=13", "-DN_POINTS=256", "-DN_WIDTH=8",
        '-DTAB_INV="rtl/E5.1/tab_inv.hex"', '-DTAB_G="rtl/E5.1/tab_g.hex"']
WINDOWS = {"total": (0, 2), "clean": (1, 0), "locator": (2, 2), "phase_a": (3, 2), "phase_b": (4, 2), "phase_c": (5, 2)}


def sh(cmd):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"{' '.join(cmd[:3])} ...\n{p.stdout[-1500:]}\n{p.stderr[-1500:]}")
    return p.stdout


def write_hex(path, values, digits):
    path.write_text("".join(f"{int(v):0{digits}x}\n" for v in values), encoding="ascii")


# ------------------------------------------------------------------ vectors
def unit_vectors(q, aw, pw, d):
    """Operands and results of every unit, and the header that names the files."""
    d.mkdir(parents=True, exist_ok=True)
    w, files, sw, s = int(q - 1).bit_length(), {}, 5, 1

    def put(name, values, bits):
        write_hex(d / f"{name}.hex", values, (bits + 3) // 4)
        files[name] = f"{runs.rel(d)}/{name}.hex"

    rng = np.random.default_rng(SEED)
    for name, op in (("modadd", lambda a, b: (a + b) % q), ("modmul", lambda a, b: a * b % q)):
        a = rng.integers(0, q, size=VECTORS, dtype=np.int64)
        b = rng.integers(0, q, size=VECTORS, dtype=np.int64)
        for k, v in (("a", a), ("b", b), ("r", op(a, b))):
            put(f"{name}_{k}", v, w)
    p = rng.integers(0, 1 << pw, size=VECTORS, dtype=np.int64)
    shift = rng.integers(0, min(1 << sw, aw - pw + 1), size=VECTORS, dtype=np.int64)
    acc, cur = [], 0
    for i in range(VECTORS):
        cur = ((0 if i % GROUP == 0 else cur) + (int(p[i]) << int(shift[i]))) % (1 << aw)
        acc.append(cur)
    put("sa_p", p, pw), put("sa_sh", shift, sw), put("sa_acc", acc, aw)
    p, acc, cur = rng.integers(0, 1 << pw, size=VECTORS, dtype=np.int64), [], 0
    for i in range(VECTORS):
        cur = ((0 if i % GROUP == 0 else cur << s) + int(p[i])) % (1 << aw)
        acc.append(cur)
    put("hn_p", p, pw), put("hn_acc", acc, aw)
    rng = np.random.default_rng(SEED + 1)
    for k, (c, _) in enumerate(CONSTANTS.values(), 1):
        a = rng.integers(0, q, size=VECTORS, dtype=np.int64)
        put(f"mconst{k}_a", a, w), put(f"mconst{k}_r", a * c % q, w)
    sizes = {"Q": q, "W": w, "N": VECTORS, "PW": pw, "AW": aw, "SW": sw, "GROUP": GROUP, "S": s}
    (d / "params.vh").write_text("".join(f"`define VEC_{k} {v}\n" for k, v in sizes.items()) +
                                 "".join(f'`define F_{k.upper()} "{v}"\n' for k, v in files.items()))


def checker_vectors(d):
    """Seven outputs: no error, and one error at a boundary, inside, positive and negative."""
    d.mkdir(parents=True, exist_ok=True)
    chk, rng, syn = Checker(N, Q, find_nth_root_of_unity(N, Q)), np.random.default_rng(CASE_SEED), []
    W, p2 = ntt_matrix(N, Q, chk.omega), {e: pow(2, e, Q) for e in (0, 7, 19, 24)}
    cases = [None, (0, p2[7]), (1, p2[19]), (37, p2[0]), (255, p2[24]), (93, Q - p2[7]), (150, Q - p2[19])]
    for k, c in enumerate(cases):
        x = rng.integers(0, Q, N)
        y = W @ x % Q
        if c:
            y[c[0]] = (y[c[0]] + c[1]) % Q
        write_hex(d / f"case{k}_y.hex", y, 4)
        write_hex(d / f"case{k}_x.hex", x[:3], 4)
        syn += [int((chk.C[r] @ y - N * x[r]) % Q) for r in range(3)]
    write_hex(d / "expected_syn.hex", syn, 4)


# ------------------------------------------------------------------ tools
def synthesize(name, top, sources, defines, flatten=False, stat_top=False):
    """Area of the netlist synth/E5.1/out/<name>.v."""
    out = f"{OUT}/{name}"
    many = len(sources) > 1
    (ROOT / f"{SYN}/{name}.ys").write_text(
        f"read_liberty -lib {LIB}\nread_verilog -sv {' '.join(defines)} {' '.join(sources)}\n" +
        (f"hierarchy -check -top {top}\n" if many else "") +
        f"synth -top {top}{' -flatten' if flatten else ''}\ndfflibmap -liberty {LIB}\nabc -liberty {LIB}\nclean\n"
        f"tee -o {out}_stat.txt stat -liberty {LIB}{' -top ' + top if stat_top else ''}\n"
        f"write_verilog -noattr {out}.v\n", encoding="ascii")
    sh(["yosys", "-q", "-s", f"{SYN}/{name}.ys"])
    head, rest = (ROOT / f"{out}.v").read_text().split("\n", 1)
    (ROOT / f"{out}.v").write_text(rest.lstrip("\n") if head.startswith("/*") else f"{head}\n{rest}")
    return float(re.findall(r"Chip area for .*?: ([\d.]+)", (ROOT / f"{out}_stat.txt").read_text())[-1])


def power(name, top, label, scope=None, vcd=None):
    """Internal, switching, leakage and total power in W."""
    tcl = f"{SYN}/{name}_{label}.tcl"
    (ROOT / tcl).write_text(
        f"read_liberty {LIB}\nread_verilog {OUT}/{name}.v\nlink_design {top}\n"
        f"create_clock -name clk -period {PERIOD_NS} [get_ports clk]\n" +
        (f"read_vcd -scope {scope} {vcd}\n" if vcd else "") + "report_power -digits 6\n", encoding="ascii")
    text = sh(["sta", "-no_splash", "-exit", tcl])
    (ROOT / f"{OUT}/{name}_{label}.txt").write_text(text, encoding="utf-8")
    return [float(v) for v in re.search(r"^Total\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)", text, re.M).groups()]


def simulate(top, sources, defines, include=None):
    vvp = f"{BUILD}/{top}.vvp"
    sh(["iverilog", "-g2012", *(["-I", include] if include else []), *defines, "-s", top, "-o", vvp, *sources])
    return sh(["vvp", "-n", vvp])


# ------------------------------------------------------------------ units and checker
def characterise(unit, q, tag, aw, pw, const, log):
    w, d = int(q - 1).bit_length(), ROOT / BUILD / f"vectors_{q}_{aw}_{pw}"
    if not (d / "params.vh").exists():
        unit_vectors(q, aw, pw, d)
    value, select = CONSTANTS[const] if const else (None, [])
    c = [f"-DC_CONST={value}"] if const else []
    size = [f"-DQ_MODULUS={q}", f"-DQ_WIDTH={w}", f"-DACC_W={aw}", f"-DPART_W={pw}", *c]
    tb, name, inc = f"tb/E5.1/tb_{unit}.v", f"{unit}_{tag}", runs.rel(d)
    checks = [simulate(f"tb_{unit}", [f"rtl/E5.1/{unit}.v", tb], size + select, inc)]
    area, p = synthesize(name, unit, [f"rtl/E5.1/{unit}.v"], size), {}
    for mode, extra in (("active", []), ("idle", ["-DIDLE_MODE"])):
        vcd = f"{BUILD}/{name}.vcd"
        checks.append(simulate(f"tb_{unit}", [*CELLS, f"{OUT}/{name}.v", tb],
                               ["-DFUNCTIONAL", "-DGATE_LEVEL", *c, *select, *extra, "-DDUMP_VCD",
                                f'-DVCD_FILE="{vcd}"'], inc))
        p[mode] = power(name, unit, mode, f"tb_{unit}/DUT", vcd)
        (ROOT / vcd).unlink()
    assert "PASS" in checks[0] and "PASS" in checks[1], name
    total = (p["active"][0] + p["active"][1]) * PERIOD_NS * 1e3            # pJ
    idle = (p["idle"][0] + p["idle"][1]) * PERIOD_NS * 1e3
    row = {"unit": unit, "q": q, "constant": value or "", "accumulator_bits": aw if "accum" in unit else "",
           "area_um2": f"{area:.1f}", "energy_pJ": f"{total:.4f}", "without_idle_pJ": f"{total - idle:.4f}"}
    log.info(f"{name}: RTL and netlist PASS, {row}")
    return row, total, total - idle


def checks_from_units(e, log):
    """Energy of one check with one, two and three references, and of the search."""
    rows = []
    for col, kind in ((0, "total"), (1, "without idle")):
        mul, add = e["modmul_barrett_q7681"][col], e["modadd_q7681"][col]
        c1, c2, cn = (e[f"modmul_const_q7681{c}"][col] for c in ("c1", "c2", "c3"))
        digital = 1024 * mul + 2048 * add
        cost = [N * add + cn, N * add + (N - 1) * c1 + cn, N * add + (N - 1) * c2 + cn]
        for r in range(3):
            v = sum(cost[:r + 1])
            rows.append({"energy": kind, "references": r + 1, "check_pJ": f"{v:.1f}",
                         "digital_transform_pJ": f"{digital:.1f}", "share": f"{v / digital:.4f}"})
        rows.append({"energy": kind, "references": "search", "check_pJ": f"{25 * mul:.1f}",
                     "digital_transform_pJ": f"{digital:.1f}", "share": f"{25 * mul / digital:.4f}"})
    log.info("digital transform: 1024 modular multiplications and 2048 additions")
    return rows


def checker(log):
    d = ROOT / BUILD / "checker"
    checker_vectors(d)
    vec, clocks = f'-DVECDIR="{runs.rel(d)}"', []
    for tb in ("tb_collapse_generator", "tb_locator", "tb_repair", "tb_protection_top"):
        text = simulate(tb, CHECKER + [f"tb/E5.1/{tb}.v"], SIZE + [vec])
        assert "PASS" in text and "FAIL" not in text, tb
        log.info(f"{tb}: PASS")
    for line in simulate("tb_protection_latency", CHECKER + ["tb/E5.1/tb_protection_latency.v"], SIZE + [vec]).splitlines():
        m = re.search(r"case(\d).*latency=(\d+) cycles(?:\s+loc=(\d+))?", line)
        if m:
            clocks.append({"case": int(m[1]), "coordinate": m[3] or "", "clocks": int(m[2])})
    areas = []
    for block in ("scheduler", "collapse_generator", "locator", "repair"):
        areas.append({"block": block, "area_um2": f"{synthesize(f'block_{block}', block, CHECKER, SIZE):.2f}"})
    areas.append({"block": "checker, hierarchy kept",
                  "area_um2": f"{synthesize('protection_hier', 'protection_top', CHECKER, SIZE, stat_top=True):.2f}"})
    areas.append({"block": "checker, flat",
                  "area_um2": f"{synthesize('protection_flat', 'protection_top', CHECKER, SIZE, flatten=True):.2f}"})
    t = f"{SYN}/timing.tcl"
    (ROOT / t).write_text(f"read_liberty {LIB}\nread_verilog {OUT}/protection_flat.v\nlink_design protection_top\n"
                          f"create_clock -name clk -period {PERIOD_NS} [get_ports clk]\n"
                          "report_checks -path_delay max -digits 4\nreport_worst_slack -max -digits 4\n")
    text = sh(["sta", "-no_splash", "-exit", t])
    (ROOT / f"{OUT}/protection_flat_timing.txt").write_text(text, encoding="utf-8")
    log.info(f"worst path {re.search(r'(-?[0-9.]+)\s+data arrival time', text)[1]} ns, setup slack "
             f"{re.findall(r'worst slack (?:max )?(-?[0-9.]+)', text)[-1]} ns")
    windows = []
    for name in ["idle"] + list(WINDOWS):
        vcd = f"{BUILD}/{name}.vcd"
        pick = ["-DIDLE_MODE"] if name == "idle" else [f"-DPWR_WINDOW={WINDOWS[name][0]}", f"-DPWR_CASE={WINDOWS[name][1]}"]
        text = simulate("tb_protection_power", [*CELLS, f"{OUT}/protection_flat.v", "tb/E5.1/tb_protection_power.v"],
                        [*SIZE[:4], vec, "-DFUNCTIONAL", *pick, f'-DVCD_FILE="{vcd}"'])
        p = power("protection_flat", "protection_top", f"power_{name}", "tb_protection_power/DUT", vcd)
        (ROOT / vcd).unlink()
        span = re.search(r"span (\d+) cycles", text)
        windows.append({"window": name, "clocks": int(span[1]) if span else "", "power_mW": f"{p[3] * 1e3:.4f}",
                        "energy_nJ": f"{p[3] * int(span[1]) * PERIOD_NS:.2f}" if span and name != "idle" else ""})
    return clocks, areas, windows


def main():
    run_dir, log = report.start("E5.1", "area and energy of the units and the checker")
    (ROOT / OUT).mkdir(parents=True, exist_ok=True)
    (ROOT / BUILD).mkdir(parents=True, exist_ok=True)
    rows, energy = [], {}
    for u in UNITS:
        row, total, active = characterise(*u, log)
        rows.append(row)
        energy[f"{u[0]}_{u[2]}"] = (total, active)
    report.table(run_dir, "units", rows, log)
    report.table(run_dir, "checks", checks_from_units(energy, log), log)
    clocks, areas, windows = checker(log)
    report.table(run_dir, "clocks", clocks, log)
    report.table(run_dir, "areas", areas, log)
    report.table(run_dir, "windows", windows, log)
    report.finish(run_dir, log, {"N": N, "Q": Q, "VECTORS": VECTORS, "PERIOD_NS": PERIOD_NS, "SEED": SEED,
                                 "CASE_SEED": CASE_SEED}, __file__)


if __name__ == "__main__":
    main()
