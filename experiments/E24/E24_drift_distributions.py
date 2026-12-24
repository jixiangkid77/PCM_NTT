"""E24: the alphabet under four distributions of the drift exponent.

normal: the model of E1; wide: four times its spread; lognormal: same mean and spread; bimodal:
20 % of the cells at +5 and 80 % at -1.25 spreads. Ten instances, six times from 25 to 250 t0,
30 transforms each; the compensation uses the mean exponent of the instance.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.crossbar import NU_MEAN, NU_STD  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

N, Q, INSTANCES, TRIALS, SEED, TIMES = 256, 7681, 10, 30, 24000, [25, 40, 63, 100, 160, 250]


def draw(kind, shape, rng):
    if kind == "normal":
        return NU_MEAN + NU_STD * rng.standard_normal(shape)
    if kind == "wide":
        return NU_MEAN + 4 * NU_STD * rng.standard_normal(shape)
    if kind == "lognormal":
        s = np.sqrt(np.log(1 + (NU_STD / NU_MEAN) ** 2))
        return rng.lognormal(np.log(NU_MEAN) - s * s / 2, s, shape)
    return np.where(rng.random(shape) < 0.2, NU_MEAN + 5 * NU_STD, NU_MEAN - 1.25 * NU_STD)


def main():
    run_dir, log = report.start("E24", "alphabet under four drift distributions")
    W, A, rows, base = ntt_matrix(N, Q, find_nth_root_of_unity(N, Q)), alphabet(2, 1, Q), [], None
    for kind in ("normal", "wide", "lognormal", "bimodal"):
        rng, model, mass = np.random.default_rng(SEED), TraceModel(W, Q), np.zeros(Q, dtype=np.int64)
        for _ in range(INSTANCES):
            nu = [draw(kind, w.shape, rng) for w in model.slices]
            model.nu_mean = float(np.mean([n.mean() for n in nu]))
            for t in TIMES:
                x = rng.integers(0, Q, size=(TRIALS, N)).T
                mass += np.bincount(model.values(*model.run(model.residuals(nu, float(t)), x)[2:]), minlength=Q)
        share = mass / mass.sum()
        base = share if base is None else base
        both = (share > 0) & (base > 0)
        seen = np.nonzero(mass)[0]
        rows.append({"distribution": kind, "events": int(mass.sum()),
                     "events_per_transform": f"{mass.sum() / (INSTANCES * TRIALS * len(TIMES)):.2f}",
                     "events_in_alphabet": int(mass[A].sum()), "distinct_values": len(seen),
                     "values_outside": len(np.setdiff1d(seen, A)), "largest_share": f"{share.max():.4f}",
                     "largest_shift_from_normal": f"{np.abs(share - base)[both].max():.4f}"})
    report.table(run_dir, "distributions", rows, log)
    report.finish(run_dir, log, {"N": N, "Q": Q, "INSTANCES": INSTANCES, "TRIALS": TRIALS, "SEED": SEED,
                                 "TIMES": TIMES}, __file__)


if __name__ == "__main__":
    main()
