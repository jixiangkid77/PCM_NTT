"""E17: wrong transforms against time for radix 256, 16 and 4, and the residual a converter sees.

Four instances and three inputs per time from 1e2 to 1e14 t0. E18 repeats radix 4 with 40 instances.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.crossbar import NU_MEAN, NU_STD, StagedCrossbar, slice_vector, staged_ntt  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix, ntt_reference  # noqa: E402

N, Q, INSTANCES, TRIALS, TIMES = 256, 7681, 4, 3, [1e2, 1e4, 1e6, 1e8, 1e10, 1e12, 1e14]


def main():
    run_dir, log = report.start("E17", "lifetime by radix")
    w = find_nth_root_of_unity(N, Q)
    W, rows, res = ntt_matrix(N, Q, w), [], []
    for r in (256, 16, 4):
        chips = [StagedCrossbar(r, Q, w, N, nu_mean=NU_MEAN, nu_std=NU_STD, seed=7000 + k) for k in range(INSTANCES)]
        row = {"radix": r, "adc_bits": chips[0].adc, "transforms_per_time": INSTANCES * TRIALS}
        for t in TIMES:
            wrong = 0
            for k, xb in enumerate(chips):
                rng = np.random.default_rng(100 + k)
                for _ in range(TRIALS):
                    x = rng.integers(0, Q, size=N).astype(np.int64)
                    wrong += bool((staged_ntt(x, r, Q, w, N, xb, t=t) != ntt_reference(x, W, Q)).any())
            row[f"wrong_at_{t:.0e}"] = wrong
        rows.append(row)
        core = StagedCrossbar(r, Q, w, N, nu_mean=NU_MEAN, nu_std=NU_STD, seed=5000).core
        x = np.random.default_rng(1).integers(0, Q, size=N).astype(np.int64)
        d = slice_vector(x[:r], 1, Q)[0][0]
        R = np.abs(core.Ws[0] * (1e6 ** (-core.nu[0]) / 1e6 ** (-core.nu_mean)) @ d - core.Ws[0] @ d)
        res.append({"radix": r, "mean_residual_levels": f"{R.mean():.4f}", "largest": f"{R.max():.4f}"})
    report.table(run_dir, "wrong_transforms", rows, log)
    report.table(run_dir, "residual_at_1e6", res, log)
    report.finish(run_dir, log, {"N": N, "Q": Q, "INSTANCES": INSTANCES, "TRIALS": TRIALS, "TIMES": TIMES}, __file__)


if __name__ == "__main__":
    main()
