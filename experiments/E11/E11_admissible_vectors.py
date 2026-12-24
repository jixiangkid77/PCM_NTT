"""E11: a collapsing vector cannot check the inner stages of a butterfly network.

An error on wire p after stage l reaches the output as a vector; c detects it if its product
with that vector is nonzero. Vectors that collapse on the matrix give 0 for inner wires,
random vectors for few or none.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity  # noqa: E402

SIZES = [(8, 17), (16, 17), (32, 97), (64, 193)]


def unit_errors(N, q):
    """Output of a unit error on every wire, stage by stage: array (stages + 1, N, N)."""
    w, L = find_nth_root_of_unity(N, q), int(np.log2(N))
    out = np.empty((L + 1, N, N), dtype=np.int64)
    out[L] = np.eye(N, dtype=np.int64)
    for l in range(L - 1, -1, -1):
        m = 1 << l
        for k in range(0, N, 2 * m):
            for j in range(m):
                tw = pow(w, N // (2 * m) * j % N, q)
                a, b = out[l + 1, k + j], out[l + 1, k + j + m]
                out[l, k + j] = (a + b) % q
                out[l, k + j + m] = tw * (a - b) % q
    return out


def main():
    run_dir, log = report.start("E11", "admissible checksum vectors")
    N, q = SIZES[0]
    w, R, rows = find_nth_root_of_unity(N, q), unit_errors(N, q), []
    for r in range(4):
        zero = R @ np.array([pow(w, -r * j % N, q) for j in range(N)]) % q == 0
        rows.append({"vector": f"w^(-{r}j)", "wires": zero.size, "undetected_wires": int(zero.sum()),
                     "at_the_output": int(zero[-1].sum())})
    rng = np.random.default_rng(7)
    for k in range(4):
        zero = R @ rng.integers(1, q, size=N) % q == 0
        rows.append({"vector": f"random {k}", "wires": zero.size, "undetected_wires": int(zero.sum()),
                     "at_the_output": int(zero[-1].sum())})
    report.table(run_dir, "vectors_N8", rows, log)

    rows = []
    for N, q in SIZES:
        R, L = unit_errors(N, q), int(np.log2(N))
        zero = R @ np.ones(N, dtype=np.int64) % q == 0
        rows.append({"N": N, "q": q, "inner_wires": L * N, "undetected_by_the_all_one_vector": int(zero[:L].sum())})
    report.table(run_dir, "sizes", rows, log)

    N, q = SIZES[0]
    R, rng = unit_errors(N, q), np.random.default_rng(20260807)
    good = sum(bool((R @ rng.integers(1, q, size=N) % q).all()) for _ in range(2000))
    log.info(f"random vectors that detect every wire at N = {N}: {good} of 2000")
    report.finish(run_dir, log, {"SIZES": SIZES}, __file__)


if __name__ == "__main__":
    main()
