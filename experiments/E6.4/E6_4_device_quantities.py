"""E6.4: number, sign and value of the wrong converter decisions against time.

K is the number of wrong decisions (row, slice, digit) of one transform. 16 instances, eight
times from 10 to 250 t0, 60 transforms each. quantities.json is the input of E6.2, E7 and E20.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.crossbar import NU_MEAN, NU_STD  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

N, Q, INSTANCES, TRIALS, FIRST_SEED, INPUT_SEED = 256, 7681, 16, 60, 6000, 20260730
TIMES = [10, 16, 25, 40, 63, 100, 160, 250]


def main():
    run_dir, log = report.start("E6.4", "device quantities")
    model = TraceModel(ntt_matrix(N, Q, find_nth_root_of_unity(N, Q)), Q)
    A, rng = set(alphabet(2, 1, Q).tolist()), np.random.default_rng(INPUT_SEED)
    nus = [model.instance(FIRST_SEED + k) for k in range(INSTANCES)]
    mass, counts, same, pairs, per_time, rows = Counter(), Counter(), Counter(), Counter(), [], []
    for t in TIMES:
        hist, inside, events, wrong, silent, weight = Counter(), 0, 0, 0, 0, 0
        for nu in nus:
            x = rng.integers(0, Q, size=(TRIALS, N)).T
            ev = model.run(model.residuals(nu, float(t)), x)
            v = model.values(*ev[2:]).tolist()
            mass.update(v)
            events += len(v)
            inside += sum(a in A for a in v)
            K = np.bincount(ev[0], minlength=TRIALS)
            up = np.bincount(ev[0][ev[4] > 0], minlength=TRIALS)
            hist.update(K.tolist())
            for k, u in zip(K.tolist(), up.tolist()):
                if k > 1:
                    same[k] += (u * (u - 1) + (k - u) * (k - u - 1)) // 2
                    pairs[k] += k * (k - 1) // 2
            e = model.output_error(ev, TRIALS)
            w = np.count_nonzero(e, axis=0)
            wrong += int((w > 0).sum())
            weight += int(w.sum())
            silent += int(((w > 0) & (e.sum(axis=0) % Q == 0)).sum())
        n = INSTANCES * TRIALS
        mean = sum(k * c for k, c in hist.items()) / n
        var = sum((k - mean) ** 2 * c for k, c in hist.items()) / n
        counts.update(hist)
        per_time.append({"t": t, "meanK": mean, "varK": var, "K_hist": sorted(hist.items())})
        rows.append({"time_t0": t, "transforms": n, "mean_K": f"{mean:.3f}", "var_K": f"{var:.3f}",
                     "P_K_0": f"{hist[0] / n:.3f}", "events": events, "events_in_alphabet": inside,
                     "wrong_transforms": wrong, "mean_weight": f"{weight / max(wrong, 1):.2f}",
                     "s0_equal_0": silent})
    report.table(run_dir, "by_time", rows, log)
    report.table(run_dir, "sign_pairs", [{"K": k, "pairs": pairs[k], "same_sign": same[k]}
                                         for k in sorted(pairs)], log)
    total = sum(mass.values())
    freq = sorted(((int(v), int(c)) for v, c in mass.items()), key=lambda a: -a[1])
    report.table(run_dir, "mass", [{"value": v if v <= Q // 2 else v - Q, "events": c,
                                    "share": f"{c / total:.4f}", "in_alphabet": v in A} for v, c in freq], log)
    log.info(f"{total} events, {len(mass)} values, {sum(c for v, c in freq if v in A)} events in the alphabet")
    p = same[2] / pairs[2]
    log.info(f"sign correlation at K = 2: {2 * p - 1:+.4f} +- {1.96 * 2 * (p * (1 - p) / pairs[2]) ** .5:.4f} "
             f"(95 %), {pairs[2]} transforms")
    meta = {"q": Q, "instances": INSTANCES, "trials": TRIALS, "times": TIMES}
    (run_dir / "quantities.json").write_text(json.dumps(
        {"meta": meta, "value_freq": freq, "K_freq": sorted(counts.items()), "per_time": per_time},
        indent=1) + "\n", encoding="utf-8")
    report.finish(run_dir, log, {**meta, "N": N, "NU_MEAN": NU_MEAN, "NU_STD": NU_STD,
                                 "FIRST_SEED": FIRST_SEED, "INPUT_SEED": INPUT_SEED}, __file__)


if __name__ == "__main__":
    main()
