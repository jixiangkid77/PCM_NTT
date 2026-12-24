"""E13: an alphabet error on an inner stage spreads over the multiplicative group at the output.

For small transforms every wire and every value of the alphabet is propagated to the output;
the number of distinct nonzero values is counted by stage. The last column, an error at the
output itself, is the single-stage array.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity  # noqa: E402

CASES = [(16, 17), (16, 97), (32, 97), (16, 193), (32, 193)]


def spread(N, q):
    w, L, A = find_nth_root_of_unity(N, q), int(np.log2(N)), alphabet(2, 1, q)
    R, seen = np.eye(N, dtype=np.int64), []
    for l in range(L, -1, -1):
        seen.append(len(np.unique(np.multiply.outer(A, np.unique(R[R != 0])) % q)))
        if l:
            m, S = 1 << (l - 1), np.empty_like(R)
            for k in range(0, N, 2 * m):
                for j in range(m):
                    a, b = R[k + j], R[k + j + m]
                    S[k + j] = (a + b) % q
                    S[k + j + m] = pow(w, N // (2 * m) * j % N, q) * (a - b) % q
            R = S
    return len(A), seen[::-1]


def main():
    run_dir, log = report.start("E13", "alphabet after the stages of a butterfly network")
    rows = []
    for N, q in CASES:
        size, seen = spread(N, q)
        rows.append({"N": N, "q": q, "alphabet": size, "nonzero_residues": q - 1,
                     "values_at_the_output_by_stage": " ".join(map(str, seen))})
    report.table(run_dir, "spread", rows, log)
    report.finish(run_dir, log, {"CASES": CASES}, __file__)


if __name__ == "__main__":
    main()
