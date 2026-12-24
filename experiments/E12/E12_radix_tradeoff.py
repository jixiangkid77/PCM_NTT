"""E12: converter energy and checking energy against the radix, in units of the digital transform.

Converter energy per conversion: figure of merit x 2^bits, swept from 1 to 50 fJ. Checking: a
collapsing reference for the single stage; a general vector, N multiplications on each side,
for more stages (E11). Unit energies from E5.1.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.transform import bit_len  # noqa: E402

N, CELL_BITS, DAC_BITS, SLICES, DIGITS = 256, 2, 1, 7, 13
MULT, ADD, CONST_MULT = 12.497, 1.366, 3.904                # pJ
FOM = [1, 5, 20, 50]                                        # fJ per conversion step


def main():
    run_dir, log = report.start("E12", "radix, converter and check")
    mults = N // 2 * int(np.log2(N))
    digital = mults * MULT + 2 * mults * ADD
    collapsing, general = N * ADD + CONST_MULT, N * MULT + N * (MULT + ADD)
    log.info(f"digital transform {digital:.1f} pJ, collapsing check {collapsing:.1f} pJ, general check {general:.1f} pJ")
    rows = []
    for r in (256, 16, 4, 2):
        stages = int(round(np.log(N) / np.log(r)))
        bits = bit_len(r * ((1 << CELL_BITS) - 1) * ((1 << DAC_BITS) - 1))
        conv, check = N * stages * SLICES * DIGITS, collapsing if stages == 1 else general
        rows.append({"radix": r, "stages": stages, "adc_bits": bits, "conversions": conv, "check_pJ": f"{check:.1f}",
                     **{f"total_at_{f}_fJ": f"{(conv * 2 ** bits * f * 1e-3 + check) / digital:.2f}" for f in FOM}})
    report.table(run_dir, "radix", rows, log)
    report.finish(run_dir, log, {"N": N, "MULT": MULT, "ADD": ADD, "CONST_MULT": CONST_MULT, "FOM": FOM}, __file__)


if __name__ == "__main__":
    main()
