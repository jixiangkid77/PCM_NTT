"""E14: the transform in stages of radix r on r x r arrays, exact at t0."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.crossbar import StagedCrossbar, staged_ntt  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix, ntt_reference  # noqa: E402

N, Q = 256, 7681


def main():
    run_dir, log = report.start("E14", "staged transform at t0")
    w = find_nth_root_of_unity(N, Q)
    x = np.random.default_rng(42).integers(0, Q, size=N).astype(np.int64)
    y, rows = ntt_reference(x, ntt_matrix(N, Q, w), Q), []
    for r in (256, 16, 4):
        xb = StagedCrossbar(r, Q, w, N, seed=0)
        rows.append({"radix": r, "stages": int(round(np.log(N) / np.log(r))), "adc_bits": xb.adc,
                     "wrong_coefficients": int(np.sum(staged_ntt(x, r, Q, w, N, xb) != y))})
    report.table(run_dir, "exactness", rows, log)
    report.finish(run_dir, log, {"N": N, "Q": Q}, __file__)


if __name__ == "__main__":
    main()
