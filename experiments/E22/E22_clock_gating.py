"""E22: does automatic clock gating change the area of the units and of the checker?

The gating pass replaces enable multiplexers in front of registers by an integrated clock
gate. The four units are free-running pipelines without enables; the checker has registers
with enables. The pass needs a yosys version that has `clockgate`; both arms use that version:

    python experiments/E22/E22_clock_gating.py --yosys <program>
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report, runs  # noqa: E402

LIB, GATE = "synth/sky130_fd_sc_hd__tt_025C_1v80.lib", "sky130_fd_sc_hd__dlclkp_1"
SYN, OUT = "synth/E22", "synth/E22/out"
UNIT = "-DQ_MODULUS=7681 -DQ_WIDTH=13 -DACC_W=32 -DPART_W=10"
CHECKER = ('-DQ_MODULUS=7681 -DQ_WIDTH=13 -DN_POINTS=256 -DN_WIDTH=8 -DTAB_INV="rtl/E5.1/tab_inv.hex" '
           '-DTAB_G="rtl/E5.1/tab_g.hex"')
DESIGNS = [(u, UNIT, [f"rtl/E5.1/{u}.v"], "") for u in ("modadd", "modmul_barrett", "shift_accum", "shift_accum_horner")]
DESIGNS += [("protection_top", CHECKER, ["rtl/E5.1/protection.v", "rtl/E5.1/modadd.v", "rtl/E5.1/modmul_const.v",
                                         "rtl/E5.1/modmul_barrett.v"], " -flatten")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--yosys", default="yosys")
    yosys = ap.parse_args().yosys
    run_dir, log = report.start("E22", "clock gating")
    (runs.ROOT / OUT).mkdir(parents=True, exist_ok=True)
    rows = []
    for top, defines, sources, flat in DESIGNS:
        row = {"design": top}
        for gated in (False, True):
            name = f"{top}_{'gated' if gated else 'plain'}"
            script = runs.ROOT / SYN / f"{name}.ys"
            script.write_text(
                f"read_liberty -lib {LIB}\nread_verilog -sv {defines} {' '.join(sources)}\n" +
                (f"hierarchy -check -top {top}\n" if flat else "") + f"synth -top {top}{flat}\n" +
                (f"clockgate -pos {GATE} GATE:CLK:GCLK\n" if gated else "") +
                f"dfflibmap -liberty {LIB}\nabc -liberty {LIB}\nclean\n"
                f"tee -o {OUT}/{name}_stat.txt stat -liberty {LIB}\n"
                f"tee -o {OUT}/{name}_gates.txt select -count t:{GATE}\n", encoding="ascii")
            subprocess.run([yosys, "-q", "-s", f"{SYN}/{name}.ys"], cwd=runs.ROOT, check=True)
            stat = (runs.ROOT / OUT / f"{name}_stat.txt").read_text()
            row["gated_area_um2" if gated else "area_um2"] = re.findall(r"Chip area for .*?: ([\d.]+)", stat)[-1]
        row["clock_gates"] = int((runs.ROOT / OUT / f"{name}_gates.txt").read_text().split()[0])
        rows.append(row)
    report.table(run_dir, "areas", rows, log)
    report.finish(run_dir, log, {"gate": GATE}, __file__)


if __name__ == "__main__":
    main()
