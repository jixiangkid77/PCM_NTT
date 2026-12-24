"""E6.2: correction of one error and rejection of several with two and with three references.

Four populations: A values of the alphabet, B uniform values, C values and numbers of events
as measured in E6.4, D as C with alternating signs. With two references the locator has no
test of its own result; the third one adds it.
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.checker import Checker  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity  # noqa: E402

N, Q, CELL_BITS, DAC_BITS, TRIALS, SEED = 256, 7681, 2, 1, 200000, 20260730


def main():
    run_dir, log = report.start("E6.2", "two and three references")
    chk, A = Checker(N, Q, find_nth_root_of_unity(N, Q)), alphabet(CELL_BITS, DAC_BITS, Q)
    meas = json.loads((report.latest("E6.4") / "quantities.json").read_text())
    vals = np.array([v for v, _ in meas["value_freq"]], dtype=np.int64)
    pv = np.array([c for _, c in meas["value_freq"]], dtype=float)
    pv /= pv.sum()
    ks = np.array([k for k, _ in meas["K_freq"]], dtype=int)
    pk = np.array([c for _, c in meas["K_freq"]], dtype=float)
    pk /= pk.sum()

    def locate(s, references):
        """Coordinate and value, or None."""
        if s[0] == 0:
            return None
        i = int(chk.where[s[1] * int(chk.inv[s[0]]) % Q])
        if i < 0 or (references == 3 and s[0] * int(chk.C[2, i]) % Q != s[2]):
            return None
        return i, s[0]

    def value(rng, group, size=None):
        if group == "A":
            return rng.choice(A, size=size)
        return rng.integers(1, Q, size=size) if group == "B" else rng.choice(vals, size=size, p=pv)

    single, multi = [], []
    for references in (3, 2):
        rng = np.random.default_rng(SEED)
        for g in "ABCD":
            ok = 0
            for _ in range(TRIALS):
                i = int(rng.integers(0, N))
                v = int(value(rng, g))
                s = [int(chk.C[r, i]) * v % Q for r in range(3)]
                ok += locate(s, references) == (i, v)
            single.append({"references": references, "population": g, "trials": TRIALS, "corrected": ok})
        for g in "ABCD":
            seen = refused = wrong = s0_zero = 0
            for _ in range(TRIALS):
                k = 2 if g in "AB" else min(max(int(rng.choice(ks, p=pk)), 2), N)
                idx = rng.choice(N, size=k, replace=False)
                v = value(rng, g, k)
                if g == "D":
                    v = np.minimum(v, Q - v) * np.where(np.arange(k) % 2 == 0, 1, -1) % Q
                s = [int(a) for a in chk.C[:, idx] @ v % Q]
                s0_zero += s[0] == 0
                if any(s):
                    seen += 1
                    if locate(s, references) is None:
                        refused += 1
                    else:
                        wrong += 1
            multi.append({"references": references, "population": g, "trials": TRIALS,
                          "detected": seen, "rejected": refused, "repaired_wrongly": wrong,
                          "s0_equal_0": s0_zero})
    report.table(run_dir, "one_error", single, log)
    report.table(run_dir, "several_errors", multi, log)
    report.finish(run_dir, log, {"N": N, "Q": Q, "TRIALS": TRIALS, "SEED": SEED,
                                 "measured": report.latest("E6.4").name}, __file__)


if __name__ == "__main__":
    main()
