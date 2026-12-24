"""E3: which checksum vectors collapse on the transform matrix, and the operations they need.

A collapsing vector c has one nonzero entry in c.W, so the reference side is one modular
multiplication instead of N multiply-accumulate operations.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

N, Q = 256, 7681


def main():
    run_dir, log = report.start("E3", "structure of the checksum")
    w = find_nth_root_of_unity(N, Q)
    W = ntt_matrix(N, Q, w)
    rows = []
    for k in (0, 1, 5):
        cW = np.array([pow(w, k * j % N, Q) for j in range(N)], dtype=np.int64) @ W % Q
        nz = np.nonzero(cW)[0]
        rows.append({"weights": "1" if k == 0 else f"w^({k}j)", "nonzero_entries": len(nz),
                     "position": int(nz[0]), "expected": -k % N, "value": int(cW[nz[0]])})
    report.table(run_dir, "collapse", rows, log)

    digital = N // 2 * int(np.log2(N))
    rows = []
    for checks in (2, 8, 16):
        for kind, mults in (("general", checks * 2 * N), ("collapsing", (checks - 1) * N)):
            rows.append({"references": checks, "kind": kind, "modular_multiplications": mults,
                         "share_of_digital_transform": f"{mults / digital:.2f}"})
    log.info(f"digital transform: {digital} modular multiplications")
    report.table(run_dir, "operations", rows, log)
    report.finish(run_dir, log, {"N": N, "Q": Q}, __file__)


if __name__ == "__main__":
    main()
