"""E5: conversions of a residue number system in the array against bit slicing.

The 256 products of two 13-bit numbers need a dynamic range of 2^34. With moduli of b bits
the array computes ceil(34/b) channels. Without a modulo operation in the analog domain the
converter has to resolve the full sum of each channel; with one it needs b bits. The products
conversions x 2^bits compare the converter effort.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.transform import bit_len  # noqa: E402

N, Q, CELL_BITS, DAC_BITS = 256, 7681, 2, 1


def main():
    run_dir, log = report.start("E5", "residue channels against bit slicing")
    Kw, Kx = -(-bit_len(Q) // CELL_BITS), -(-bit_len(Q) // DAC_BITS)
    adc = bit_len(N * ((1 << CELL_BITS) - 1) * ((1 << DAC_BITS) - 1))
    base = N * Kw * Kx * 2 ** adc
    need = int(np.ceil(np.log2(N * (Q - 1) ** 2 + 1)))
    rows = [{"scheme": "bit slicing", "passes": Kw * Kx, "adc_bits": adc,
             "conversions": N * Kw * Kx, "relative_effort": "1.00"}]
    for analog_modulo in (False, True):
        for b in (3, 4, 5, 6, 8):
            passes = -(-need // b) * -(-b // CELL_BITS) * -(-b // DAC_BITS)
            bits = b if analog_modulo else bit_len(N * ((1 << b) - 1) ** 2)
            rows.append({"scheme": f"{b}-bit moduli" + (", analog modulo" if analog_modulo else ""),
                         "passes": passes, "adc_bits": bits, "conversions": N * passes,
                         "relative_effort": f"{N * passes * 2 ** bits / base:.2f}"})
    log.info(f"dynamic range: 2^{need}")
    report.table(run_dir, "schemes", rows, log)
    report.finish(run_dir, log, {"N": N, "Q": Q}, __file__)


if __name__ == "__main__":
    main()
