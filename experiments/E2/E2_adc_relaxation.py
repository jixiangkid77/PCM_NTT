"""E2: wrong coefficients per transform when the converter has fewer bits than exactness needs."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.crossbar import PCMCrossbar, required_adc_bits, slice_matrix  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix, ntt_reference  # noqa: E402

N, Q, CELL_BITS, DAC_BITS, INPUTS = 256, 7681, 2, 1, 200


def main():
    run_dir, log = report.start("E2", "converter width below the exact margin")
    W = ntt_matrix(N, Q, find_nth_root_of_unity(N, Q))
    slices, _ = slice_matrix(W, CELL_BITS, Q)
    full = required_adc_bits(N, CELL_BITS, DAC_BITS)
    chip, rng, rows = PCMCrossbar(slices, CELL_BITS, Q, seed=0), np.random.default_rng(123), []
    for bits in range(full, full - 5, -1):
        wrong = []
        for _ in range(INPUTS):
            x = rng.integers(0, Q, size=N).astype(np.int64)
            y = chip.cim_ntt(x, adc_bits=bits, t=1.0, dac_bits=DAC_BITS)
            wrong.append(int(np.sum(y != ntt_reference(x, W, Q))))
        rows.append({"adc_bits": bits, "mean_wrong": f"{np.mean(wrong):.1f}",
                     "p95_wrong": int(np.percentile(wrong, 95)), "max_wrong": max(wrong)})
    report.table(run_dir, "converter", rows, log)
    report.finish(run_dir, log, {"N": N, "Q": Q, "INPUTS": INPUTS}, __file__)


if __name__ == "__main__":
    main()
