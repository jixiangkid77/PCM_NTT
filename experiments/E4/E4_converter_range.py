"""E4: two ways to need fewer converter bits: remove the predicted mean, or use smaller stages.

The mean of a column sum follows from the digital sum of the input digits, so only the
deviation from it has to fit the converter range. A stage of radix r sums r cells instead of N.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.crossbar import slice_matrix, slice_vector  # noqa: E402
from pcm_ntt.transform import bit_len, find_nth_root_of_unity, ntt_matrix  # noqa: E402

N, Q, CELL_BITS, DAC_BITS, INPUTS = 256, 7681, 2, 1, 60


def main():
    run_dir, log = report.start("E4", "converter range")
    slices, Kw = slice_matrix(ntt_matrix(N, Q, find_nth_root_of_unity(N, Q)), CELL_BITS, Q)
    rng, raw, dev = np.random.default_rng(7), [], []
    for _ in range(INPUTS):
        digits, Kx = slice_vector(rng.integers(0, Q, size=N).astype(np.int64), DAC_BITS, Q)
        for s in range(Kw):
            for d in range(Kx):
                p = slices[s] @ digits[d]
                raw.append(p)
                dev.append(p - digits[d].sum() * slices[s].mean())
    raw, dev = np.concatenate(raw), np.concatenate(dev)
    log.info(f"column sums: mean {raw.mean():.1f}, deviation {raw.std():.2f}, largest {raw.max()}")
    log.info(f"after removal of the mean: deviation {dev.std():.2f}, largest {np.abs(dev).max():.0f}")
    rows = [{"range": "absolute", "bits": bit_len(int(raw.max())), "inside": "1.000000",
             "outside_per_transform": "0.00"}]
    for k in (6, 5, 4, 3):
        out = np.mean(np.abs(dev) > k * dev.std())
        rows.append({"range": f"mean +- {k} sigma", "bits": bit_len(int(np.ceil(2 * k * dev.std()))),
                     "inside": f"{1 - out:.6f}", "outside_per_transform": f"{out * len(dev) / INPUTS:.2f}"})
    report.table(run_dir, "offset", rows, log)

    digital, rows = N // 2 * int(np.log2(N)), []
    for r in (256, 16, 4, 2):
        stages = int(round(np.log(N) / np.log(r)))
        bits = bit_len(r * ((1 << CELL_BITS) - 1) * ((1 << DAC_BITS) - 1))
        conv = N * stages * Kw * Kx
        rows.append({"radix": r, "stages": stages, "analog_macs": N * r * stages, "adc_bits": bits,
                     "conversions": conv, "conversions_times_levels": conv * 2 ** bits})
    log.info(f"digital transform: {digital} modular multiplications")
    report.table(run_dir, "radix", rows, log)
    report.finish(run_dir, log, {"N": N, "Q": Q, "INPUTS": INPUTS}, __file__)


if __name__ == "__main__":
    main()
