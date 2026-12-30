"""E19.4: do the misses and the checks change when neighbouring cells have part of their drift exponent in common?

All experiments before draw the exponent of every cell by itself. Here a group of cells, the cells of one
output line, of one input line through all slices, or of a square block, has a tenth or half of the variance in
common. Part A counts the misses of one reference in the array of E1 against two laws, every line for itself and
every digit of the inputs for itself, and the outcomes of the checks with three and four references; part B the
products of small arrays with fitted devices.

Usage:  python experiments/E19.4/E19_4_common_drift.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.special import ndtr

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
sys.path += [str(HERE.parent / d) for d in ("E7.2", "E29.3", "E29.2", "E29", "E28", "E27.1", "E31.1", "E31", "E25")]
import E19_4_config as C  # noqa: E402
import E25_config as D25  # noqa: E402
from E25_measured_devices import OMEGA, TIMES, calibration  # noqa: E402
from E29_3_new_noise_in_stages import cells, convert  # noqa: E402
from E7_2_convergence_on_devices import law_of_the_digits, law_of_the_lines, levels  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.decoders import Decoders, outcomes  # noqa: E402
from pcm_ntt.half_turn import without_half_turn  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix, stage_matrix  # noqa: E402

N, Q = C.N, C.Q
ROOT = find_nth_root_of_unity(N, Q)
SCHEMES = ("3 references", "4 references, rule 7")
calibration = lru_cache(None)(calibration)


def exponents(rng, slices, rows, how, share, block):
    """Standard normal draws, slices by outputs by inputs, of which groups of cells have `share` of the variance in common."""
    own = rng.standard_normal((slices, rows, rows))
    if how == "independent":
        return own
    if how == "output line":
        common = rng.standard_normal((slices, rows, 1))
    elif how == "input line":                                          # one line of inputs runs through all slices
        common = rng.standard_normal((1, 1, rows))
    else:
        common = rng.standard_normal((slices, rows // block, rows // block)).repeat(block, axis=1).repeat(block, axis=2)
    return np.sqrt(1 - share) * own + np.sqrt(share) * common


@lru_cache(None)
def model_and_checks():
    inA = np.zeros(Q, dtype=bool)
    inA[alphabet(C.CELL_BITS, C.DIGIT_BITS, Q)] = True
    return TraceModel(ntt_matrix(N, Q, ROOT), Q, C.CELL_BITS, C.DIGIT_BITS), Decoders(N, Q, ROOT), inA


@lru_cache(None)
def scales(how, share):
    """Drift scales (spread of the exponent times ln(t / t0)) with the wanted mean number of events, for normal residuals."""
    model = model_and_checks()[0]
    x = np.random.default_rng(C.SCALE_SEED).integers(0, Q, (N, C.SCALE_INPUTS))
    v = []
    for w in model.slices:
        for d in range(model.Kx):
            b = (x >> d & 1).astype(np.float64)
            own = (w.astype(float) ** 2) @ b
            if how == "output line":
                own = (1 - share) * own + share * (w @ b) ** 2
            elif how == "block":
                parts = np.stack([w[:, a:a + C.BLOCK] @ b[a:a + C.BLOCK] for a in range(0, N, C.BLOCK)])
                own = (1 - share) * own + share * (parts ** 2).sum(axis=0)
            v.append(own.ravel())                                      # an input line changes nothing for one output
    v, out = np.sqrt(np.concatenate(v)), []
    for mean in C.MEANS:
        lo, hi = 1e-7, 1.0
        for _ in range(60):
            mid = (lo * hi) ** 0.5
            lo, hi = (mid, hi) if (2 * ndtr(-0.5 / (mid * v[v > 0]))).sum() / C.SCALE_INPUTS < mean else (lo, mid)
        out.append(float(f"{hi:.3g}"))
    return out


def verdicts(dec, inA, e):
    S = dec.syndromes(e, 4)
    return S, [outcomes(e, *dec.decide(S[:3]), Q), outcomes(e, *without_half_turn(S, *dec.decide(S, "peterson", None, inA)), Q)]


def part_a(args):
    i, k, out = args
    path = Path(out) / f"A_{i}_{k:03d}.npz"
    if path.exists():
        return
    (how, share), (model, dec, inA), T, S = C.CASES[i], model_and_checks(), len(C.MEANS), len(C.K_STRATA)
    z = exponents(np.random.default_rng([C.CELL_SEED, i, k]), model.Kw, N, how, share, C.BLOCK)
    r = {"events": np.zeros(T, dtype=np.int64), "squares": np.zeros(T, dtype=np.int64), "some": np.zeros(T, dtype=np.int64),
         "wrong": np.zeros((T, S), dtype=np.int64), "missed": np.zeros((T, S, 2), dtype=np.int64), "law": np.zeros((T, 2)),
         "digits": np.zeros((T, 2)), "outcomes": np.zeros((T, 2, 6), dtype=np.int64), "lines_with_events": np.zeros(T, dtype=np.int64)}
    for j, scale in enumerate(scales(how, share)):
        D = [w * np.expm1(-scale * v) for w, v in zip(model.slices, z)]
        rng, p = [np.random.default_rng([C.INPUT_SEED, i, k, j, side]) for side in range(2)], {}
        sums, count = np.zeros((2, model.Kx, C.BATCH), dtype=np.int64), np.zeros((model.Kx, C.BATCH), dtype=np.int64)
        for start in range(0, C.BATCH, C.CHUNK):
            at = slice(start, start + C.CHUNK)
            for s, d, level in levels(model, D, rng[0].integers(0, Q, (N, C.CHUNK))):
                for n in np.unique(level[level != 0]):
                    p[s, d, int(n)] = p.get((s, d, int(n)), 0) + (level == n).sum(axis=1) / C.BATCH
                even, odd = level[::2].sum(axis=0), level[1::2].sum(axis=0)
                sums[0, d, at] += (even + odd) * int(model.weight[s, d])
                sums[1, d, at] += (even - odd) * int(model.weight[s, d])
                count[d, at] += np.count_nonzero(level, axis=0)
        zero, none = law_of_the_lines(model, p) if p else ([0.0, 0.0], 1.0)
        by_digit, nothing = law_of_the_digits(sums, count)
        r["lines_with_events"][j] = sum(np.count_nonzero(c) for c in p.values())
        for _ in range(0, C.BATCH, C.CHUNK):
            K, e = np.zeros(C.CHUNK, dtype=np.int64), np.zeros((N, C.CHUNK), dtype=np.int64)
            for s, d, level in levels(model, D, rng[1].integers(0, Q, (N, C.CHUNK))):
                K += np.count_nonzero(level, axis=0)
                e += level * int(model.weight[s, d])
            e %= Q
            bad, at = e.any(axis=0), np.searchsorted([lo for lo, _ in C.K_STRATA], np.maximum(K, 1), side="right") - 1
            both = e.sum(axis=0) % Q, (e[::2].sum(axis=0) - e[1::2].sum(axis=0)) % Q
            r["events"][j], r["squares"][j], r["some"][j] = r["events"][j] + K.sum(), r["squares"][j] + (K ** 2).sum(), r["some"][j] + (K > 0).sum()
            r["wrong"][j] += np.bincount(at[bad], minlength=S)
            for a, v in enumerate(both):
                r["missed"][j, :, a] += np.bincount(at[bad & (v == 0)], minlength=S)
            for a, o in enumerate(verdicts(dec, inA, e)[1]):
                r["outcomes"][j, a] += np.bincount(o, minlength=6)
        r["law"][j] = [r["some"][j] * (v - none) / (1 - none) if none < 1 else 0 for v in zero]
        r["digits"][j] = [r["some"][j] * (v - nothing) / (1 - nothing) if nothing < 1 else 0 for v in by_digit]
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **r)
    tmp.rename(path)


class Common:
    """A generator for `cells` whose second draw of every slice, the one of the drift exponents, is given."""

    def __init__(self, rng, z):
        self.rng, self.z, self.n = rng, z, 0

    def standard_normal(self, shape):
        s, which = divmod(self.n, 3)
        self.n += 1
        return self.z[s] if which == 1 else self.rng.standard_normal(shape)


def part_b(args):
    rows, device, k, out = args
    path = Path(out) / f"B_{rows}_{device}_{k:03d}.npz"
    if path.exists():
        return
    model, dec = TraceModel(stage_matrix(rows, Q, OMEGA, N), Q, 1, 1), Decoders(rows, Q, pow(OMEGA, N // rows, Q))
    inA, cal = np.zeros(Q, dtype=bool), calibration(device, 1)
    inA[alphabet(1, 1, Q)] = True
    shape = (len(C.B_CASES), len(C.B_CALIBRATIONS), len(TIMES))
    r = {"events": np.zeros(shape, dtype=np.int64), "wrong": np.zeros(shape, dtype=np.int64), "outcomes": np.zeros((*shape, 2, 6), dtype=np.int64)}
    tag = [rows, C.B_DEVICES.index(device), k]
    for i, (how, share) in enumerate(C.B_CASES):
        z = exponents(np.random.default_rng([C.B_SEED, 0, i, *tag]), model.Kw, rows, how, share, C.B_BLOCK)
        for c, fit in enumerate(C.B_CALIBRATIONS):
            D, V, _ = cells(model, device, cal, Common(np.random.default_rng([C.B_SEED, 1, *tag]), z), fit)
            for j in range(len(TIMES)):
                x = np.random.default_rng([C.B_SEED, 2, *tag, j]).integers(0, Q, (rows, C.B_BATCH))
                e, n = convert(model, D[j].astype(np.float32), V[j].astype(np.float32), x, np.random.default_rng([C.B_SEED, 3, i, c, *tag, j]))
                r["events"][i, c, j], r["wrong"][i, c, j] = n, e.any(axis=0).sum()
                for a, o in enumerate(verdicts(dec, inA, e)[1]):
                    r["outcomes"][i, c, j, a] = np.bincount(o, minlength=6)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **r)
    tmp.rename(path)


def tables(part):
    a, b, rec, silent, repairs = [], [], {}, np.zeros(2, dtype=np.int64), np.zeros(2, dtype=np.int64)
    names = [str(lo) if lo == hi else f"{lo}-{hi}" if hi < 10 ** 9 else f"{lo} and more" for lo, hi in C.K_STRATA]
    total = [np.zeros(0) for _ in range(3)]
    for i, (how, share) in enumerate(C.CASES):
        got = [dict(np.load(part / f"A_{i}_{k:03d}.npz")) for k in range(C.INSTANCES)]
        r = {n: np.array([g[n] for g in got]) for n in got[0]}
        rec.update({f"A_{i}__{n}": v for n, v in r.items()})
        for j in [*range(len(C.MEANS)), None]:
            at = slice(None) if j is None else slice(j, j + 1)
            n, c = r["wrong"][:, at].sum(axis=(1, 2)), r["missed"][:, at].sum(axis=(1, 2, 3))
            law, digits = r["law"][:, at].sum(axis=(1, 2)), r["digits"][:, at].sum(axis=(1, 2))
            o, M = r["outcomes"][:, at].sum(axis=(0, 1)), C.INSTANCES * C.BATCH
            p, over, own = ratio_bootstrap(c, 2 * n), ratio_bootstrap(c, law), ratio_bootstrap(c, digits)
            row = {"in_common": how, "share": share, "drift_scale": "all" if j is None else scales(how, share)[j],
                   "mean_events": f"{r['events'][:, at].sum() / M / (len(C.MEANS) if j is None else 1):.4g}",
                   "variance_over_mean": "" if j is None else f"{(r['squares'][:, j].sum() / M - (r['events'][:, j].sum() / M) ** 2) / (r['events'][:, j].sum() / M):.3f}",
                   "within_instances": "" if j is None else f"{(r['squares'][:, j] / C.BATCH - (r['events'][:, j] / C.BATCH) ** 2).mean() / (r['events'][:, j].sum() / M):.3f}",
                   "wrong_outputs": int(n.sum()), "missed": int(c.sum()), "times_q": f"{p[0] * Q:.3f}", "lo": f"{p[1] * Q:.3f}", "hi": f"{p[2] * Q:.3f}",
                   "law_of_the_lines": f"{law.sum():.1f}", "over_law": f"{over[0]:.4f}", "over_lo": f"{over[1]:.4f}", "over_hi": f"{over[2]:.4f}",
                   "law_of_the_digits": f"{digits.sum():.1f}", "over_digits": f"{own[0]:.4f}", "digits_lo": f"{own[1]:.4f}", "digits_hi": f"{own[2]:.4f}"}
            two, z2 = r["wrong"][:, at, 1].sum(), r["missed"][:, at, 1].sum()
            row.update({"wrong_with_two_events": int(two), "missed_with_two_events_times_q": f"{z2 / 2 / two * Q:.2f}" if two else ""})
            for s, scheme in enumerate(SCHEMES):
                row.update({f"repaired_{scheme}": int(o[s, 1]), f"silent_{scheme}": int(o[s, 3]), f"wrong_repair_{scheme}": int(o[s, 4])})
            a.append(row)
        silent, repairs = silent + o[:, 3], repairs + o[:, 4]
        total = [np.append(a_, b_) for a_, b_ in zip(total, (c, law, digits))]
    for rows in C.B_ROWS:
        for device in C.B_DEVICES:
            got = [dict(np.load(part / f"B_{rows}_{device}_{k:03d}.npz")) for k in range(C.B_INSTANCES)]
            r = {n: np.array([g[n] for g in got]) for n in got[0]}
            rec.update({f"B_{rows}_{device}__{n}": v for n, v in r.items()})
            for i, (how, share) in enumerate(C.B_CASES):
                for c, fit in enumerate(C.B_CALIBRATIONS):
                    for j, t in enumerate(D25.TIMES_S):
                        o, M = r["outcomes"][:, i, c, j].sum(axis=0), C.B_INSTANCES * C.B_BATCH
                        right = ratio_bootstrap(r["outcomes"][:, i, c, j, 1, :2].sum(axis=1), np.full(C.B_INSTANCES, C.B_BATCH))
                        row = {"rows": rows, "device": device, "calibration": fit, "in_common": how, "share": share, "time": t,
                               "events_per_product": f"{r['events'][:, i, c, j].sum() / M:.4g}", "wrong_share": f"{r['wrong'][:, i, c, j].sum() / M:.4f}",
                               "delivered_right": f"{right[0]:.4f}", "lo": f"{right[1]:.4f}", "hi": f"{right[2]:.4f}"}
                        for s, scheme in enumerate(SCHEMES):
                            row.update({f"silent_{scheme}": int(o[s, 3]), f"wrong_repair_{scheme}": int(o[s, 4])})
                        b.append(row)
                        silent, repairs = silent + o[:, 3], repairs + o[:, 4]
    return a, b, rec, silent, repairs, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E19.4", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E19.4", stamp)
    log.info(f"E19.4 run {stamp}" + (" resumed" if a.resume else ""))
    for d in ("partial", "records"):
        (run_dir / d).mkdir(exist_ok=True)
    part = run_dir / "partial"
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(part_a, [(i, k, str(part)) for i in range(len(C.CASES)) for k in range(C.INSTANCES)]), 1):
            if n % C.INSTANCES == 0:
                log.info(f"part A, cases done: {n // C.INSTANCES} of {len(C.CASES)}")
        jobs = [(r, d, k, str(part)) for r in C.B_ROWS for d in C.B_DEVICES for k in range(C.B_INSTANCES)]
        for n, _ in enumerate(ex.map(part_b, jobs), 1):
            if n % C.B_INSTANCES == 0:
                log.info(f"part B, cases done: {n // C.B_INSTANCES} of {len(jobs) // C.B_INSTANCES}")
    one, products, rec, silent, repairs, (counted, law, digits) = tables(part)
    report.table(run_dir, "one_array", one, log)
    report.table(run_dir, "small_arrays", products, log)
    np.savez_compressed(run_dir / "records" / "instances.npz", **rec)
    for name, x in (("lines", law), ("digits", digits)):
        p = ratio_bootstrap(counted, x)
        log.info(f"part A: {counted.sum():.0f} misses of both references, law of the {name} {x.sum():.1f}, {p[0]:.4f} ({p[1]:.4f} to {p[2]:.4f})")
    wrong = sum(int(rec[k].sum()) for k in rec if k.endswith("__wrong"))
    log.info(f"wrong outputs {wrong}; silent with three and four references {silent.tolist()} (upper limit {exact_interval(0, wrong)[1]:.1e}), "
             f"wrong repairs {repairs.tolist()}")
    gates = {"G1_law_of_the_digits": bool(abs(p[0] - 1) <= C.G1_TOLERANCE), "G2_no_silent_output": bool(not silent.any()),
             "G3_no_wrong_repair_with_rule_7": bool(repairs[1] == 0)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E19_4_config.py", "E19_4_common_drift.py")]
    files += [HERE.parent / d / f for d, f in (("E7.2", "E7_2_convergence_on_devices.py"), ("E25", "E25_config.py"), ("E25", "E25_measured_devices.py"),
                                               ("E29.3", "E29_3_new_noise_in_stages.py"), ("E31.1", "E31_1_measured_errors.py"))]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
