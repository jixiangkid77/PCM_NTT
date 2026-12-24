"""E18: wrong transforms of the radix-4 arrangement at 1e10 to 1e14 t0, 40 instances, 6 inputs each."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.crossbar import NU_MEAN, NU_STD, StagedCrossbar, staged_ntt  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix, ntt_reference  # noqa: E402

N, Q, INSTANCES, TRIALS, TIMES = 256, 7681, 40, 6, [1e10, 1e12, 1e14]


def main():
    run_dir, log = report.start("E18", "lifetime of radix 4")
    w = find_nth_root_of_unity(N, Q)
    W, rows = ntt_matrix(N, Q, w), []
    for t in TIMES:
        weights = []
        for k in range(INSTANCES):
            xb = StagedCrossbar(4, Q, w, N, nu_mean=NU_MEAN, nu_std=NU_STD, seed=1000 + k)
            rng = np.random.default_rng(20260725 + k)
            for _ in range(TRIALS):
                x = rng.integers(0, Q, size=N).astype(np.int64)
                weights.append(int(np.sum(staged_ntt(x, 4, Q, w, N, xb, t=t) != ntt_reference(x, W, Q))))
        bad = [v for v in weights if v]
        rows.append({"time_t0": f"{t:.0e}", "transforms": len(weights), "wrong": len(bad),
                     "mean_wrong_coefficients": f"{np.mean(bad):.1f}" if bad else "0"})
    report.table(run_dir, "wrong_transforms", rows, log)
    report.finish(run_dir, log, {"N": N, "Q": Q, "INSTANCES": INSTANCES, "TRIALS": TRIALS, "TIMES": TIMES}, __file__)


if __name__ == "__main__":
    main()
