"""E23: the alphabet at the output of a stage, for arrays of 256, 16 and 4 rows.

Eight instances and 25 sub-transforms per time. A smaller array sums fewer residuals, so each
radix has its own range of times, the one in which its events appear.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, stage_matrix  # noqa: E402

N, Q, INSTANCES, TRIALS, FIRST_SEED, INPUT_SEED = 256, 7681, 8, 25, 5000, 23000
TIMES = {256: [25, 40, 63, 100, 160, 250], 16: [1e6, 1e7, 1e8, 1e9, 1e10], 4: [1e12, 1e13, 1e14, 1e15]}


def main():
    run_dir, log = report.start("E23", "alphabet at the stage outputs")
    w, A, rng, rows = find_nth_root_of_unity(N, Q), alphabet(2, 1, Q), np.random.default_rng(INPUT_SEED), []
    for r, times in TIMES.items():
        model, mass, n = TraceModel(stage_matrix(r, Q, w, N), Q), np.zeros(Q, dtype=np.int64), 0
        for t in times:
            for k in range(INSTANCES):
                x = rng.integers(0, Q, size=(TRIALS, r)).T
                ev = model.run(model.residuals(model.instance(FIRST_SEED + k), float(t)), x)
                mass += np.bincount(model.values(*ev[2:]), minlength=Q)
                n += TRIALS
        seen = np.nonzero(mass)[0]
        rows.append({"radix": r, "adc_bits": model.adc_bits, "from_t0": f"{times[0]:g}", "to_t0": f"{times[-1]:g}",
                     "sub_transforms": n, "events": int(mass.sum()), "distinct_values": len(seen),
                     "values_outside": len(np.setdiff1d(seen, A))})
    report.table(run_dir, "stages", rows, log)
    report.finish(run_dir, log, {"N": N, "Q": Q, "INSTANCES": INSTANCES, "TRIALS": TRIALS, "TIMES": TIMES,
                                 "FIRST_SEED": FIRST_SEED, "INPUT_SEED": INPUT_SEED}, __file__)


if __name__ == "__main__":
    main()
