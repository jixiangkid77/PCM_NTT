"""E19: the alphabet and the cancellation of two events at three storage geometries.

(2, 1), (2, 2) and (4, 4) bits per cell and per input digit; 12 instances, six times from 25
to 250 t0, 40 transforms each. The two-event rate uses transforms with exactly two events in
different coefficients.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.alphabet import alphabet, exponents  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

N, Q, INSTANCES, TRIALS, FIRST_SEED, INPUT_SEED = 256, 7681, 12, 40, 7000, 19000
GEOMETRIES, TIMES = [(2, 1), (2, 2), (4, 4)], [25, 40, 63, 100, 160, 250]


def main():
    run_dir, log = report.start("E19", "alphabet across storage geometries")
    W, rng, rows = ntt_matrix(N, Q, find_nth_root_of_unity(N, Q)), np.random.default_rng(INPUT_SEED), []
    for cb, db in GEOMETRIES:
        model, A = TraceModel(W, Q, cb, db), alphabet(cb, db, Q)
        nus = [model.instance(FIRST_SEED + k) for k in range(INSTANCES)]
        mass, two, cancel = np.zeros(Q, dtype=np.int64), 0, 0
        for t in TIMES:
            for nu in nus:
                x = rng.integers(0, Q, size=(TRIALS, N)).T
                ev = model.run(model.residuals(nu, float(t)), x)
                v = model.values(*ev[2:])
                mass += np.bincount(v, minlength=Q)
                for c in np.nonzero(np.bincount(ev[0], minlength=TRIALS) == 2)[0]:
                    m = ev[0] == c
                    if len(set(ev[1][m].tolist())) == 2:
                        two += 1
                        cancel += int(v[m].sum()) % Q == 0
        seen = np.nonzero(mass)[0]
        rows.append({"cell_bits": cb, "dac_bits": db, "adc_bits": model.adc_bits,
                     "exponents": len(exponents(cb, db, Q)), "alphabet": len(A), "events": int(mass.sum()),
                     "events_in_alphabet": int(mass[A].sum()), "distinct_values": len(seen),
                     "values_outside": len(np.setdiff1d(seen, A)), "two_event_transforms": two,
                     "cancelled": cancel, "rate": f"{cancel / two:.4f}" if two else "", "one_over_A": f"{1 / len(A):.4f}"})
    report.table(run_dir, "geometries", rows, log)
    report.finish(run_dir, log, {"N": N, "Q": Q, "INSTANCES": INSTANCES, "TRIALS": TRIALS, "TIMES": TIMES,
                                 "FIRST_SEED": FIRST_SEED, "INPUT_SEED": INPUT_SEED}, __file__)


if __name__ == "__main__":
    main()
