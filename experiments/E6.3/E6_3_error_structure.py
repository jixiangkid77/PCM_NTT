"""E6.3: the values that drift adds to the output coefficients.

24 instances, six times from 30 to 100 t0, 30 transforms each. Every converter decision that
is wrong by one level adds +-2^(2s+d) to its coefficient, s the slice and d the input digit.
"""
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

N, Q, INSTANCES, TRIALS, FIRST_SEED, INPUT_SEED = 256, 7681, 24, 30, 5000, 20260730
TIMES = [30, 40, 50, 63, 80, 100]


def main():
    run_dir, log = report.start("E6.3", "structure of the output errors")
    model = TraceModel(ntt_matrix(N, Q, find_nth_root_of_unity(N, Q)), Q)
    A, rng = set(alphabet(2, 1, Q).tolist()), np.random.default_rng(INPUT_SEED)
    values, weights, wrong, pair, silent = Counter(), Counter(), 0, 0, 0
    for k in range(INSTANCES):
        nu = model.instance(FIRST_SEED + k)
        for t in TIMES:
            x = rng.integers(0, Q, size=(TRIALS, N)).T
            e = model.output_error(model.run(model.residuals(nu, float(t)), x), TRIALS)
            for c in range(TRIALS):
                v = e[e[:, c] != 0, c].tolist()
                if not v:
                    continue
                wrong += 1
                weights[len(v)] += 1
                values.update(v)
                pair += any((Q - a) % Q in v for a in v)
                silent += sum(v) % Q == 0
    total = sum(values.values())
    report.table(run_dir, "values", [{"value": v if v <= Q // 2 else v - Q, "count": c, "in_alphabet": v in A}
                                     for v, c in values.most_common()], log)
    report.table(run_dir, "weights", [{"wrong_coefficients": w, "transforms": c}
                                      for w, c in sorted(weights.items())], log)
    report.table(run_dir, "summary", [{
        "wrong_transforms": wrong, "wrong_coefficients": total,
        "coefficients_in_alphabet": f"{sum(c for v, c in values.items() if v in A) / total:.4f}",
        "with_an_opposite_pair": pair, "s0_equal_0": silent}], log)
    report.finish(run_dir, log, {"N": N, "Q": Q, "INSTANCES": INSTANCES, "TRIALS": TRIALS, "TIMES": TIMES,
                                 "FIRST_SEED": FIRST_SEED, "INPUT_SEED": INPUT_SEED}, __file__)


if __name__ == "__main__":
    main()
