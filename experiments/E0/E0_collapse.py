"""E0: does the all-one reference collapse for the transforms used in lattice cryptography?

For c = (1, ..., 1) the reference c.W is computed for the cyclic transform, for the
negacyclic transform and for one 128-point half of the incomplete transform of ML-KEM.
One nonzero entry means that the reference side is one modular multiplication.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

N, Q = 256, 7681


def negacyclic(N, q):
    """W[j, i] = psi^i omega^(ij) with psi of order 2N and omega = psi^2."""
    psi = find_nth_root_of_unity(2 * N, q)
    twist = np.array([pow(psi, i, q) for i in range(N)], dtype=np.int64)
    return ntt_matrix(N, q, pow(psi, 2, q)) * twist % q


def ml_kem_half():
    """The transform of the 128 even (or odd) coefficients, in the output order of FIPS 203."""
    zeta, q = 17, 3329
    assert pow(zeta, 256, q) == 1 and pow(zeta, 128, q) != 1
    br7 = [int(f"{i:07b}"[::-1], 2) for i in range(128)]
    return np.array([[pow(zeta, (2 * br7[i] + 1) * j % 256, q) for j in range(128)]
                     for i in range(128)], dtype=np.int64), q


def main():
    run_dir, log = report.start("E0", "collapse of the all-one reference")
    kem, q_kem = ml_kem_half()
    rows = []
    for name, W, q in (("cyclic", ntt_matrix(N, Q, find_nth_root_of_unity(N, Q)), Q),
                       ("negacyclic", negacyclic(N, Q), Q), ("ML-KEM half", kem, q_kem)):
        cW = W.sum(axis=0) % q
        nz = np.nonzero(cW)[0]
        rows.append({"transform": name, "points": len(W), "q": q, "nonzero_entries": len(nz),
                     "position": int(nz[0]), "value": int(cW[nz[0]]), "collapses": len(nz) == 1})
    report.table(run_dir, "collapse", rows, log)
    report.finish(run_dir, log, {"N": N, "Q": Q}, __file__)


if __name__ == "__main__":
    main()
