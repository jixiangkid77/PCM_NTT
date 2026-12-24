"""Simulation, synthesis, timing and power of the checker for E21.1."""
import re
import subprocess
from pathlib import Path

import numpy as np

import E21_1_config as C
from pcm_ntt import runs
from pcm_ntt.alphabet import alphabet
from pcm_ntt.checker import CLEAN, CORRECTED, REJECTED, VERDICT, judge
from pcm_ntt.traces import TraceModel
from pcm_ntt.transform import ntt_matrix

ROOT = runs.ROOT
UNITS = ["rtl/E5.1/modadd.v", "rtl/E5.1/modmul_const.v", "rtl/E5.1/modmul_barrett.v"]
DESIGNS = {"s0": "rtl/E5.1/protection.v", "all": "rtl/E21.1/protection.v"}
TB = ["tb/E21.1/tb_decision.v", "tb/E21.1/tb_chain.v", "tb/E21.1/tb_transaction.v", "tb/E21.1/tb_back_to_back.v"]
SOURCES = UNITS + list(DESIGNS.values()) + TB + ["rtl/E5.1/tab_inv.hex", "rtl/E5.1/tab_g.hex"]
LIB = "synth/sky130_fd_sc_hd__tt_025C_1v80.lib"
CELLS = ["synth/cells/primitives.v", "synth/cells/sky130_fd_sc_hd.v"]
TABS = ['-DTAB_INV="rtl/E5.1/tab_inv.hex"', '-DTAB_G="rtl/E5.1/tab_g.hex"']
SIZE = ["-DQ_MODULUS=7681", "-DQ_WIDTH=13", "-DN_POINTS=256", "-DN_WIDTH=8"]


def sh(cmd, out=None):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"{' '.join(cmd[:3])} ...\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}")
    if out:
        Path(out).write_text(p.stdout, encoding="utf-8")
    return p.stdout


def write_hex(path, values, width):
    Path(path).write_text("".join(f"{int(v):0{width}x}\n" for v in values), encoding="ascii")


def scratch():
    d = ROOT / "build" / "E21.1"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------ vectors
def partial_errors(chk, rng, n, power):
    """Three wrong coefficients with s0 = 0 and s_power = 0, the third syndrome nonzero."""
    q, out = C.Q, []
    for _ in range(n):
        i = rng.choice(C.N, 3, replace=False)
        z = chk.C[power][i]
        if len(set(z.tolist())) < 3:                # z^2 repeats after N/2 coordinates
            z = None
            while z is None:
                i = rng.choice(C.N, 3, replace=False)
                z = chk.C[power][i]
                z = None if len(set(z.tolist())) < 3 else z
        lam = int(rng.integers(1, q))
        a = [lam * int(z[1] - z[2]) % q, lam * int(z[2] - z[0]) % q, lam * int(z[0] - z[1]) % q]
        e = np.zeros(C.N, dtype=np.int64)
        e[i] = a
        out.append(e)
    return np.array(out).T


def decision_vectors(rec, chk):
    rng = np.random.default_rng(C.VEC_SEED)
    S, src = [], []

    def add(name, s):
        S.append(np.asarray(s, dtype=np.int64).reshape(3, -1))
        src.extend([name] * S[-1].shape[1])

    syn = np.stack([rec["s0"], rec["s1"], rec["s2"]])
    for name, lo, hi in C.WEIGHT_CLASSES:
        for v in (CLEAN, CORRECTED, REJECTED):
            k = np.nonzero((rec["weight"] >= lo) & (rec["weight"] <= hi) &
                           (rec["verdict_all"] == v))[0]
            if len(k):
                add(f"transforms, {name} wrong, {VERDICT[v]}",
                    syn[:, rng.choice(k, min(len(k), C.VEC_PER_CLASS), replace=False)])
    k = np.nonzero((rec["weight"] > 0) & (rec["s0"] == 0))[0]
    add("transforms, wrong with s0 = 0",
        syn[:, rng.choice(k, min(len(k), C.VEC_ZERO_S0), replace=False)])
    A = alphabet(C.CELL_BITS, C.DAC_BITS, C.Q)
    e = np.zeros((C.N, C.VEC_SINGLE), dtype=np.int64)
    e[np.arange(C.VEC_SINGLE) % C.N, np.arange(C.VEC_SINGLE)] = rng.choice(A, C.VEC_SINGLE)
    add("one wrong coefficient", chk.syndromes(e))
    add("s0 = s1 = 0, s2 nonzero", chk.syndromes(partial_errors(chk, rng, C.VEC_PARTIAL, 1)))
    add("s0 = s2 = 0, s1 nonzero", chk.syndromes(partial_errors(chk, rng, C.VEC_PARTIAL, 2)))
    add("uniform syndromes", rng.integers(0, C.Q, (3, C.VEC_RANDOM)))
    return np.concatenate(S, axis=1), src


def simulate(run_dir, rec, chk, log):
    d = run_dir / "rtl"
    d.mkdir(exist_ok=True)
    for name, r in (("tab_inv", 1), ("tab_g", 2)):
        t = [int(v, 16) for v in (ROOT / f"rtl/E5.1/{name}.hex").read_text().split()]
        assert t == chk.C[r].tolist(), name
    rows = []
    S, src = decision_vectors(rec, chk)
    write_hex(d / "syndromes.hex", (S[0] << 26) | (S[1] << 13) | S[2], 10)
    log.info(f"decision vectors: {S.shape[1]}")

    # complete outputs: the transform of x plus an error of each kind
    rng = np.random.default_rng(C.CHAIN_SEED)
    model = TraceModel(ntt_matrix(C.N, C.Q, chk.omega), C.Q, C.CELL_BITS, C.DAC_BITS)
    A, kinds = alphabet(C.CELL_BITS, C.DAC_BITS, C.Q), []
    errs = []
    each = C.CHAIN_CASES // 6
    for kind in ("no error", "one", "pair that cancels in s0", "pair", "s0 = s1 = 0", "drift"):
        for _ in range(each):
            e = np.zeros(C.N, dtype=np.int64)
            i = rng.choice(C.N, 2, replace=False)
            a = int(rng.choice(A))
            if kind == "one":
                e[i[0]] = a
            elif kind == "pair that cancels in s0":
                e[i] = [a, C.Q - a]
            elif kind == "pair":
                e[i] = rng.choice(A, 2)
            elif kind == "s0 = s1 = 0":
                e = partial_errors(chk, rng, 1, 1)[:, 0]
            elif kind == "drift":
                nu = model.instance(int(rng.integers(1 << 30)))
                x1 = rng.integers(0, C.Q, (C.N, 1))
                e = model.output_error(model.run(model.residuals(nu, 100.0), x1), 1)[:, 0]
            errs.append(e)
            kinds.append(kind)
    E = np.array(errs).T
    x = rng.integers(0, C.Q, E.shape)
    y = (model.W @ x + E) % C.Q
    write_hex(d / "chain_y.hex", y.T.ravel(), 4)
    write_hex(d / "chain_x.hex", x[:3].T.ravel(), 4)

    for rule, top in DESIGNS.items():
        vvp = str(scratch() / f"decision_{rule}.vvp")
        sh(["iverilog", "-g2012", *SIZE, *TABS, "-s", "tb_decision", "-o", vvp, top, *UNITS, TB[0]])
        txt = sh(["vvp", "-n", vvp, f"+VEC={runs.rel(d)}/syndromes.hex"], d / f"decision_{rule}.txt")
        assert not any(ln.startswith("X") for ln in txt.splitlines()), "more than one verdict"
        got = np.array([[int(t) for t in ln.split()[1:]] for ln in txt.splitlines()
                        if ln.startswith("V ")])
        want = np.array([chk.decide_one(*map(int, S[:, k]), rule) for k in range(S.shape[1])])
        assert len(got) == S.shape[1]
        bad = (got[:, 0] != want[:, 0]) | ((want[:, 0] == CORRECTED) &
                                           ((got[:, 1] != want[:, 1]) | (got[:, 2] != want[:, 2])))
        for name in dict.fromkeys(src):
            m = np.array([s == name for s in src])
            rows.append({"rule": rule, "test": "decision", "vectors": name, "count": int(m.sum()),
                         **{v: int((got[m, 0] == j).sum()) for j, v in enumerate(VERDICT)},
                         "mismatches": int(bad[m].sum()),
                         "cycles_min": int(got[m, 3].min()), "cycles_max": int(got[m, 3].max())})
        vvp = str(scratch() / f"chain_{rule}.vvp")
        sh(["iverilog", "-g2012", *SIZE, *TABS, f"-DCASES={E.shape[1]}", "-s", "tb_chain",
            "-o", vvp, top, *UNITS, TB[1]])
        txt = sh(["vvp", "-n", vvp, f"+Y={runs.rel(d)}/chain_y.hex", f"+X={runs.rel(d)}/chain_x.hex"],
                 d / f"chain_{rule}.txt")
        got = np.array([[int(t) for t in ln.split()[1:]] for ln in txt.splitlines()
                        if ln.startswith("C ")])
        s = chk.syndromes(E)
        want = np.array([chk.decide_one(*map(int, s[:, k]), rule) for k in range(E.shape[1])])
        assert len(got) == E.shape[1]
        bad = (got[:, 0] != want[:, 0]) | ((want[:, 0] == CORRECTED) &
                                           ((got[:, 1] != want[:, 1]) | (got[:, 2] != want[:, 2])))
        truth = judge(E, got[:, 0], got[:, 1], got[:, 2], C.Q)
        CHAIN[rule] = (want, kinds, E.shape[1])
        for name in dict.fromkeys(kinds):
            m = np.array([k == name for k in kinds])
            rows.append({"rule": rule, "test": "complete output", "vectors": name,
                         "count": int(m.sum()),
                         **{v: int((got[m, 0] == j).sum()) for j, v in enumerate(VERDICT)},
                         "mismatches": int(bad[m].sum()),
                         "cycles_min": int(got[m, 3].min()), "cycles_max": int(got[m, 3].max())})
            if (truth[m] == 3).any():
                log.info(f"rule {rule}, {name}: {int((truth[m] == 3).sum())} wrong outputs returned clean")
        # the next output arrives while a check is running: enable held high, or at random
        vvp = str(scratch() / f"back_{rule}.vvp")
        sh(["iverilog", "-g2012", *SIZE, *TABS, f"-DCASES={E.shape[1]}", "-s", "tb_back_to_back",
            "-o", vvp, top, *UNITS, TB[3]])
        for mode, how in ((0, "enable held high"), (1, "enable at random")):
            txt = sh(["vvp", "-n", vvp, f"+Y={runs.rel(d)}/chain_y.hex", f"+X={runs.rel(d)}/chain_x.hex",
                      f"+MODE={mode}"], d / f"back_to_back_{rule}_{mode}.txt")
            rows.append(compare(rule, "back to back", how, txt, want))
    for r in rows:
        log.info(f"rtl {r}")
    return rows


CHAIN = {}


def compare(rule, test, name, txt, want):
    """Verdicts of a run of tb_chain or tb_back_to_back against the decision."""
    got = np.array([[int(t) for t in ln.split()[1:]] for ln in txt.splitlines() if ln.startswith("C ")])
    assert len(got) == len(want) and "X" not in [ln[:1] for ln in txt.splitlines()]
    bad = (got[:, 0] != want[:, 0]) | ((want[:, 0] == CORRECTED) &
                                       ((got[:, 1] != want[:, 1]) | (got[:, 2] != want[:, 2])))
    return {"rule": rule, "test": test, "vectors": name, "count": len(got),
            **{v: int((got[:, 0] == j).sum()) for j, v in enumerate(VERDICT)},
            "mismatches": int(bad.sum()), "cycles_min": int(got[:, 3].min()), "cycles_max": int(got[:, 3].max())}


# ------------------------------------------------------------------ implementation
YS = """read_liberty -lib {lib}
read_verilog -sv {defs} {src}
hierarchy -check -top protection_top
synth -top protection_top -flatten
dfflibmap -liberty {lib}
abc -liberty {lib}
clean
tee -o {out}_stat.txt stat -liberty {lib}
write_verilog -noattr {out}.v
"""
STA = """read_liberty {lib}
read_verilog {out}.v
link_design protection_top
create_clock -name clk -period {period} [get_ports clk]
"""


def synthesize(script, out, src):
    (ROOT / script).write_text(YS.format(lib=LIB, out=out, src=" ".join(src),
                                         defs=" ".join(SIZE + TABS)), encoding="ascii")
    sh(["yosys", "-q", "-s", script])
    net = (ROOT / f"{out}.v").read_text().split("\n", 1)
    (ROOT / f"{out}.v").write_text(net[1].lstrip("\n") if net[0].startswith("/*") else "\n".join(net))
    stat = (ROOT / f"{out}_stat.txt").read_text()
    return (float(re.findall(r"Chip area for .*?: ([\d.]+)", stat)[-1]),
            int(re.findall(r"Number of cells:\s+(\d+)", stat)[-1]),
            sum(int(n) for n in re.findall(r"sky130_fd_sc_hd__(?:dfx|edfx|dfr)\w+\s+(\d+)", stat)),
            sum(int(n) for n in re.findall(r"sky130_fd_sc_hd__lpflow\w+\s+(\d+)", stat)))


def timing(script, net, io=False):
    """Worst setup slack and worst path of a netlist at the clock of the plan."""
    head = STA.format(lib=LIB, out=net, period=C.CLOCK_NS)
    if io:                                   # inputs and outputs at the clock edge
        head += "set_input_delay 0 -clock clk [delete_from_list [all_inputs] [get_ports clk]]\n" \
                "set_output_delay 0 -clock clk [all_outputs]\n"
    (ROOT / script).write_text(head + "report_checks -path_delay max -digits 4\nreport_worst_slack -max -digits 4\n",
                               encoding="ascii")
    t = sh(["sta", "-no_splash", "-exit", script], ROOT / script.replace(".tcl", ".txt").replace("synth/E21.1/", "synth/E21.1/out/"))
    return (float(re.findall(r"worst slack (?:max )?(-?[\d.]+)", t)[-1]),
            float(re.findall(r"^\s+(-?[\d.]+)\s+data arrival time", t, re.M)[0]))


def implement(run_dir, chk, log):
    """Area, timing and the energy of one check for both rules."""
    d, syn, rows, spread = run_dir / "rtl", "synth/E21.1", [], []
    (ROOT / syn / "out").mkdir(parents=True, exist_ok=True)
    q, i = C.Q, 37
    x = np.random.default_rng(C.CHAIN_SEED + 1).integers(0, q, C.N)
    y0 = ntt_matrix(C.N, q, chk.omega) @ x % q
    cases = {"no error": {}, "one wrong coefficient": {i: 1}, "a pair that cancels in s0":
             {i: 1, 93: q - 1}, "a pair that does not cancel": {i: 1, 93: 2}}
    for k, e in enumerate(cases.values()):
        y = y0.copy()
        for j, v in e.items():
            y[j] = (y[j] + v) % q
        write_hex(d / f"transaction{k}_y.hex", y, 4)
    write_hex(d / "transaction_x.hex", x[:3], 4)

    # the tool names nets after file and line, and the mapping follows the names:
    # the same code with a header of another length gives the spread of the area
    text = (ROOT / UNITS[1]).read_text(encoding="utf-8")
    body, moved = text[text.index("`timescale"):], []
    for n in C.HEADER_LINES:
        moved.append(scratch() / f"header_{n:02d}" / "modmul_const.v")
        moved[-1].parent.mkdir(exist_ok=True)
        moved[-1].write_text("//\n" * n + body, encoding="utf-8")

    for rule, top in DESIGNS.items():
        out = f"{syn}/out/protection_{rule}"
        area, cells, flops, iso = synthesize(f"{syn}/protection_{rule}.ys", out, [top] + UNITS)
        for n, f in zip(C.HEADER_LINES, moved):
            b = runs.rel(f.parent / rule)
            a = synthesize(f"{b}.ys", b, [top, UNITS[0], runs.rel(f), UNITS[2]])[0]
            s = timing(runs.rel(f.parent / f"{rule}_timing.tcl"), b)
            spread.append({"rule": rule, "header_lines": n, "area_um2": f"{a:.4f}", "setup_slack_ns": f"{s[0]:.4f}"})
        slack, delay = timing(f"{syn}/timing_{rule}.tcl", out)
        io_slack = timing(f"{syn}/timing_io_{rule}.tcl", out, io=True)[0]
        head = STA.format(lib=LIB, out=out, period=C.CLOCK_NS)
        base = {"rule": rule, "area_um2": f"{area:.4f}", "cells": cells, "flip_flops": flops,
                "isolation_cells": iso, "setup_slack_ns": f"{slack:.4f}", "worst_path_ns": f"{delay:.4f}",
                "setup_slack_with_io_ns": f"{io_slack:.4f}"}
        # the netlist on the complete outputs of the RTL test
        want, kinds, cases_n = CHAIN[rule]
        vvp = runs.rel(scratch() / f"gate_chain_{rule}.vvp")
        sh(["iverilog", "-g2012", "-DFUNCTIONAL", *SIZE, f"-DCASES={cases_n}", "-s", "tb_chain", "-o", vvp,
            *CELLS, f"{out}.v", TB[1]])
        txt = sh(["vvp", "-n", vvp, f"+Y={runs.rel(d)}/chain_y.hex", f"+X={runs.rel(d)}/chain_x.hex"],
                 d / f"gate_chain_{rule}.txt")
        GATE.append(compare(rule, "netlist, complete output", "all cases", txt, want))
        for k, name in enumerate(cases):
            vvp, vcd = (runs.rel(scratch() / f"{rule}_{k}.{e}") for e in ("vvp", "vcd"))
            sh(["iverilog", "-g2012", "-DFUNCTIONAL", "-s", "tb_transaction", "-o", vvp,
                *CELLS, f"{out}.v", TB[2]])
            txt = sh(["vvp", "-n", vvp, f"+Y={runs.rel(d)}/transaction{k}_y.hex",
                      f"+X={runs.rel(d)}/transaction_x.hex", f"+VCD={vcd}"])
            verdict, cyc = re.search(r"T (\w+) (\d+)", txt).groups()
            tcl = f"{syn}/power_{rule}_{k}.tcl"
            (ROOT / tcl).write_text(head + f"read_vcd -scope tb_transaction/DUT {vcd}\n"
                                    "report_power -digits 6\n", encoding="ascii")
            p = sh(["sta", "-no_splash", "-exit", tcl], ROOT / f"{out}_power_{k}.txt")
            power = float(re.search(r"^Total\s+\S+\s+\S+\s+\S+\s+(\S+)", p, re.M).group(1))
            seq = float(re.search(r"^Sequential\s+\S+\s+\S+\s+\S+\s+(\S+)", p, re.M).group(1))
            rows.append({**base, "output": name, "verdict": verdict, "cycles": int(cyc),
                         "power_mW": f"{power * 1e3:.6f}", "sequential_share": f"{seq / power:.4f}",
                         "energy_nJ": f"{power * int(cyc) * C.CLOCK_NS:.3f}"})
            (ROOT / vcd).unlink()
            log.info(f"implementation {rows[-1]}")
    for s in spread + GATE:
        log.info(f"mapping {s}" if "header_lines" in s else f"rtl {s}")
    return rows, spread


GATE = []
