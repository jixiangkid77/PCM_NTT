"""E1: the bit-sliced crossbar model, its exact point and what drift does to it.

The transform is exact at t0 with the converter width of required_adc_bits and loses
exactness with fewer bits. With a spread of the drift exponent the number of wrong
coefficients grows with time. Uniform errors on one and two coefficients test the
all-one checksum against the bound 1/q.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.crossbar import (NU_MEAN, NU_STD, PCMCrossbar, required_adc_bits,  # noqa: E402
                              slice_matrix)
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix, ntt_reference  # noqa: E402

N, Q, CELL_BITS, DAC_BITS = 256, 7681, 2, 1
TIMES = [1e0, 1e1, 1e2, 1e3, 1e4, 1e5, 1e6, 1e7, 1e8, 1e10]


def main():
    run_dir, log = report.start("E1", "exactness of the crossbar model")
    W = ntt_matrix(N, Q, find_nth_root_of_unity(N, Q))
    slices, Kw = slice_matrix(W, CELL_BITS, Q)
    adc = required_adc_bits(N, CELL_BITS, DAC_BITS)
    x = np.random.default_rng(42).integers(0, Q, size=N).astype(np.int64)
    y = ntt_reference(x, W, Q)
    log.info(f"{Kw} slices, {Q.bit_length()} input digits, {adc} converter bits for exact sums")

    ideal = PCMCrossbar(slices, CELL_BITS, Q, seed=0)
    rows = []
    for drop in range(4):
        got = ideal.cim_ntt(x, adc_bits=adc - drop, t=1.0, dac_bits=DAC_BITS)
        rows.append({"adc_bits": adc - drop, "wrong_coefficients": int(np.sum(got != y))})
    report.table(run_dir, "converter", rows, log)

    chip = PCMCrossbar(slices, CELL_BITS, Q, nu_mean=NU_MEAN, nu_std=NU_STD, seed=1)
    rows = []
    for t in TIMES:
        got = chip.cim_ntt(x, adc_bits=adc, t=t, dac_bits=DAC_BITS)
        s0 = int((got.sum() - N * x[0]) % Q)
        rows.append({"time_t0": f"{t:.0e}", "wrong_coefficients": int(np.sum(got != y)),
                     "checksum_nonzero": s0 != 0})
    report.table(run_dir, "drift", rows, log)

    rng, rows = np.random.default_rng(7), []
    for wrong, trials in ((1, 20000), (2, 200000)):
        missed = 0
        for _ in range(trials):
            e = np.zeros(N, dtype=np.int64)
            pos = rng.choice(N, size=wrong, replace=False)
            e[pos] = rng.integers(1, Q, size=wrong)
            missed += int(e.sum()) % Q == 0
        rows.append({"wrong_coefficients": wrong, "trials": trials, "missed": missed,
                     "rate": f"{missed / trials:.2e}", "one_over_q": f"{1 / Q:.2e}"})
    report.table(run_dir, "uniform_errors", rows, log)
    report.finish(run_dir, log, {"N": N, "Q": Q, "CELL_BITS": CELL_BITS, "DAC_BITS": DAC_BITS,
                                 "NU_MEAN": NU_MEAN, "NU_STD": NU_STD}, __file__)


if __name__ == "__main__":
    main()
