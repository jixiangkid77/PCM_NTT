"""E21: the locator circuit against the decision of the algorithm, case by case.

Four populations of 200 cases: one or two errors, with values of the alphabet or uniform
values. The testbench compares verdict, coordinate and value of rtl/E5.1/protection.v.
"""
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.checker import VERDICT, Checker  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity  # noqa: E402

N, Q, CASES, SEED = 256, 7681, 200, 21000
SOURCES = ["rtl/E5.1/protection.v", "rtl/E5.1/modadd.v", "rtl/E5.1/modmul_const.v",
           "rtl/E5.1/modmul_barrett.v", "tb/E21/tb_locator_xcheck.v"]
DEFINES = ["-DQ_MODULUS=7681", "-DQ_WIDTH=13", "-DN_POINTS=256", "-DN_WIDTH=8",
           '-DTAB_INV="rtl/E5.1/tab_inv.hex"', '-DTAB_G="rtl/E5.1/tab_g.hex"']


def main():
    run_dir, log = report.start("E21", "locator circuit against the algorithm")
    chk, A, rng = Checker(N, Q, find_nth_root_of_unity(N, Q)), alphabet(2, 1, Q), np.random.default_rng(SEED)
    words, rows = [], []
    for values in ("alphabet", "uniform"):
        for errors in (1, 2):
            count = [0, 0, 0]
            for _ in range(CASES):
                e = np.zeros(N, dtype=np.int64)
                for _ in range(errors):
                    i = int(rng.integers(0, N))
                    e[i] += int(rng.choice(A)) if values == "alphabet" else int(rng.integers(1, Q))
                s = [int(v) for v in chk.syndromes(e % Q)]
                verdict, i, v = chk.decide_one(*s, rule="s0")
                count[verdict] += 1
                words.append(s[0] << 51 | s[1] << 38 | s[2] << 25 | verdict << 23 | max(i, 0) << 15 | v << 2)
            rows.append({"values": values, "errors": errors, "cases": CASES, **dict(zip(VERDICT, count))})
    (run_dir / "vectors.hex").write_text("".join(f"{w:016x}\n" for w in words), encoding="ascii")
    report.table(run_dir, "cases", rows, log)

    vvp = runs.ROOT / "build" / "E21" / "locator.vvp"
    vvp.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["iverilog", "-g2012", *DEFINES, "-s", "tb_locator_xcheck", "-o", str(vvp), *SOURCES],
                   cwd=runs.ROOT, check=True)
    out = subprocess.run(["vvp", "-n", str(vvp), f"+VEC={runs.rel(run_dir)}/vectors.hex"], cwd=runs.ROOT,
                         check=True, capture_output=True, text=True).stdout
    (run_dir / "simulation.txt").write_text(out, encoding="utf-8")
    result = [ln.strip() for ln in out.splitlines() if "PASS" in ln or "FAIL" in ln or "cases:" in ln]
    log.info("; ".join(result))
    assert "PASS" in result[-1]
    report.finish(run_dir, log, {"N": N, "Q": Q, "CASES": CASES, "SEED": SEED}, __file__)


if __name__ == "__main__":
    main()
