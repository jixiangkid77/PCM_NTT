"""E6: time until the first wrong transform of a device instance, and what the checksum sees then.

40 instances, 26 times from 1 to 1e5 t0, 12 transforms per time; an instance stops at the
first time with a wrong output.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

N, Q, INSTANCES, PROBES, FIRST_SEED, INPUT_SEED = 256, 7681, 40, 12, 1000, 20260725
TIMES = np.unique(np.round(np.logspace(0, 5, 26)).astype(int))


def main():
    run_dir, log = report.start("E6", "lifetime of exactness")
    model = TraceModel(ntt_matrix(N, Q, find_nth_root_of_unity(N, Q)), Q)
    rng, rows, wrong, silent = np.random.default_rng(INPUT_SEED), [], 0, 0
    for k in range(INSTANCES):
        nu, first = model.instance(FIRST_SEED + k), None
        for t in TIMES:
            x = rng.integers(0, Q, size=(PROBES, N)).T
            e = model.output_error(model.run(model.residuals(nu, float(t)), x), PROBES)
            bad = e.any(axis=0)
            wrong += int(bad.sum())
            silent += int((bad & (e.sum(axis=0) % Q == 0)).sum())
            if bad.any():
                first = int(t)
                break
        rows.append({"instance": k, "first_wrong_time_t0": first})
    report.table(run_dir, "lifetime", rows, log)
    life = [r["first_wrong_time_t0"] for r in rows]
    pct = {f"p{p}": f"{np.percentile(life, p):.0f}" for p in (5, 25, 50, 75, 95)}
    report.table(run_dir, "summary", [{**pct, "wrong_transforms": wrong, "s0_equal_0": silent}], log)
    report.finish(run_dir, log, {"N": N, "Q": Q, "INSTANCES": INSTANCES, "PROBES": PROBES,
                                 "FIRST_SEED": FIRST_SEED, "INPUT_SEED": INPUT_SEED}, __file__)


if __name__ == "__main__":
    main()
