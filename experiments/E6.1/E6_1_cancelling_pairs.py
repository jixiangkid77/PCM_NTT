"""E6.1: the all-one reference alone cannot see two errors of equal size and opposite sign.

200 000 pairs (+1, -1) at random coordinates, and one to four errors of +-1, checked with
the reference r = 0 and with r = 0 and 1 together.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.checker import Checker  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity  # noqa: E402

N, Q, TRIALS, SEED = 256, 7681, 200000, 42


def main():
    run_dir, log = report.start("E6.1", "pairs that cancel")
    C, rng, rows = Checker(N, Q, find_nth_root_of_unity(N, Q)).C, np.random.default_rng(SEED), []
    for name in ("+1 and -1", "one to four of +-1"):
        one = both = 0
        for _ in range(TRIALS):
            if name == "+1 and -1":
                idx = rng.choice(N, size=2, replace=False)
                val = np.array([1, Q - 1])
            else:
                k = rng.integers(1, 5)
                idx = rng.choice(N, size=k, replace=False)
                val = rng.choice([1, Q - 1], size=k)
            s0, s1 = int(val.sum()) % Q, int(C[1, idx] @ val) % Q
            one += s0 == 0
            both += s0 == 0 and s1 == 0
        rows.append({"errors": name, "trials": TRIALS, "missed_by_r0": one,
                     "missed_by_r0_and_r1": both, "rate_r0": f"{one / TRIALS:.4f}"})
    report.table(run_dir, "missed", rows, log)
    report.finish(run_dir, log, {"N": N, "Q": Q, "TRIALS": TRIALS, "SEED": SEED}, __file__)


if __name__ == "__main__":
    main()
