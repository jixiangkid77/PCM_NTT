"""E15: converter and twiddle energy of all ordered factorizations of N = 256 into radices.

A stage of radix r needs log2(r) + 2 converter bits. Energy per conversion: figure of merit
x 2^bits; one digital multiplication per value after the first stage. Unit energies from E5.1.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402

N, SLICES, DIGITS, MULT, ADD, FOM = 256, 7, 13, 12.497, 1.366, [1, 5, 20, 50]


def compositions(n):
    if n == 0:
        return [()]
    return [(a,) + rest for a in range(1, n + 1) for rest in compositions(n - a)]


def main():
    run_dir, log = report.start("E15", "all factorizations into radices")
    space = compositions(8)
    digital = 1024 * MULT + 2048 * ADD

    def total(c, fom):
        converter = sum(N * SLICES * DIGITS * 2 ** (a + 2) * fom * 1e-3 for a in c)
        return (converter + N * (len(c) - 1) * MULT) / digital

    name = {c: " x ".join(str(2 ** a) for a in c) for c in space}
    sums = [sum(2 ** a for a in c) for c in space]
    log.info(f"{len(space)} factorizations; smallest converter term for {sums.count(min(sums))} of them, "
             f"largest / smallest = {max(sums) / min(sums):.0f}")
    rows = []
    for f in FOM:
        best = min(space, key=lambda c: total(c, f))
        rows.append({"fJ_per_step": f, "best": name[best], "total": f"{total(best, f):.2f}",
                     **{f"radix_{r}": f"{total((a,) * (8 // a), f):.2f}" for r, a in ((256, 8), (16, 4), (4, 2), (2, 1))}})
    report.table(run_dir, "best", rows, log)
    report.finish(run_dir, log, {"N": N, "MULT": MULT, "ADD": ADD, "FOM": FOM}, __file__)


if __name__ == "__main__":
    main()
