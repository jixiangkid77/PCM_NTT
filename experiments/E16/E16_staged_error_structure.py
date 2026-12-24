"""E16: values of the output errors of a single-stage and a radix-4 transform under drift."""
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.crossbar import NU_MEAN, NU_STD, StagedCrossbar, staged_ntt  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix, ntt_reference  # noqa: E402

N, Q, TIMES, TRIALS, SEED, INPUT_SEED = 256, 7681, [40, 63, 100, 160], 6, 5000, 20260730


def main():
    run_dir, log = report.start("E16", "output errors of a staged transform")
    w = find_nth_root_of_unity(N, Q)
    W, A, rng, rows = ntt_matrix(N, Q, w), set(alphabet(2, 1, Q).tolist()), np.random.default_rng(INPUT_SEED), []
    for r in (256, 4):
        xb = StagedCrossbar(r, Q, w, N, nu_mean=NU_MEAN, nu_std=NU_STD, seed=SEED)
        values, wrong = Counter(), 0
        for t in TIMES:
            for _ in range(TRIALS):
                x = rng.integers(0, Q, size=N).astype(np.int64)
                e = (staged_ntt(x, r, Q, w, N, xb, t=float(t)) - ntt_reference(x, W, Q)) % Q
                wrong += bool(e.any())
                values.update(e[e != 0].tolist())
        n = sum(values.values())
        rows.append({"radix": r, "transforms": len(TIMES) * TRIALS, "wrong_transforms": wrong,
                     "wrong_coefficients": n, "distinct_values": len(values),
                     "in_alphabet": f"{sum(c for v, c in values.items() if v in A) / n:.4f}" if n else ""})
    report.table(run_dir, "values", rows, log)
    report.finish(run_dir, log, {"N": N, "Q": Q, "TIMES": TIMES, "TRIALS": TRIALS, "SEED": SEED,
                                 "INPUT_SEED": INPUT_SEED}, __file__)


if __name__ == "__main__":
    main()
