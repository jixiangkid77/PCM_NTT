"""E29: does the transform come out right when it runs in stages of small arrays with fitted devices?

E25 shows that with device statistics fitted to measurements a 256-row array of 2-bit cells never
computes a right product, while arrays of 4 to 16 rows of 1-bit cells have few events. Here the
whole transform of 256 points runs in stages on such arrays: radix 16 (2 stages of 16 sub-transforms
on 16 x 16 arrays) or radix 4 (4 stages of 64 sub-transforms on 4 x 4 arrays), one array per
stage, the twiddle factors digital. Every sub-transform is checked by its own collapsing
references, and the system acts on the verdict: a corrected output is repaired, a rejected one is
recomputed digitally (the array would only repeat its errors). Five schemes are run on the same
instances and inputs: no check; one reference, s0 or s1, which only detects; three references
(rule `all` of E21.1) and four references (rule 5 of E27).
The final output is compared with the exact transform.

Usage:  python experiments/E29/E29_staged_system.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E25")]
import E25_config as D  # noqa: E402
import E29_config as C  # noqa: E402
from E25_measured_devices import TIMES, calibration, deviations  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.checker import Checker  # noqa: E402
from pcm_ntt.decoders import CLEAN, CORRECTED, REJECTED, Decoders  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix, stage_matrix  # noqa: E402

OMEGA = find_nth_root_of_unity(C.N, C.Q)
# outcome of a sub-transform: right and clean, repaired, recomputed, right but recomputed (false alarm),
# wrong and clean (silent), wrong after a repair
BLOCK = ("right", "repaired", "recomputed", "false_alarm", "silent", "wrong_repair")


def plan(r):
    """Stages of decimation in time: the input order, and for every stage the blocks (r x blocks of indices)
    and the twiddle exponent of every entry, as in `pcm_ntt.crossbar.staged_ntt`."""
    stages = int(round(np.log(C.N) / np.log(r)))
    rev = np.zeros(C.N, dtype=np.int64)
    for i in range(C.N):
        k, acc = i, 0
        for _ in range(stages):
            acc, k = acc * r + k % r, k // r
        rev[i] = acc
    out, m = [], 1
    for st in range(stages):
        idx, tw = [], []
        for k in range(0, C.N, m * r):
            for j in range(m):
                idx.append([k + j + m * a for a in range(r)])
                tw.append([(C.N // (m * r)) * a * j % C.N if st else 0 for a in range(r)])
        out.append((np.array(idx).T, np.array(tw).T))
        m *= r
    return rev, out


def schemes_of(r):
    q = C.Q
    wr = pow(OMEGA, C.N // r, q)
    chk, dec = Checker(r, q, wr), Decoders(r, q, wr)
    inA = np.zeros(q, dtype=bool)
    inA[alphabet(C.CELL_BITS, 1, q)] = True

    def one(e, r):                                 # one reference detects only: clean or recomputed
        v = np.where(chk.syndromes(e)[r] == 0, CLEAN, REJECTED)
        return v, np.full((2, len(v)), -1), np.zeros((2, len(v)), dtype=np.int64)

    def three(e):
        v, i, val = chk.decide(chk.syndromes(e), "all")
        return v, np.stack([i, np.full_like(i, -1)]), np.stack([val, np.zeros_like(val)])

    def four(e):
        return dec.decide(dec.syndromes(e, 4), "peterson", None, inA)
    return {C.SCHEMES[1]: lambda e: one(e, 0), C.SCHEMES[2]: lambda e: one(e, 1), C.SCHEMES[3]: three,
            C.SCHEMES[4]: four}


def one_instance(args):
    name, how, r, k, out = args
    path = Path(out) / f"{name}_{C.CALIBRATIONS.index(how)}_{r}_{k:03d}.npz"
    if path.exists():
        return
    q, B = C.Q, C.BATCH
    F = stage_matrix(r, q, OMEGA, C.N)
    model = TraceModel(F, q, C.CELL_BITS, 1)
    cal = calibration(name, C.CELL_BITS)
    rev, stages = plan(r)
    tw = np.array([pow(OMEGA, e, q) for e in range(C.N)], dtype=np.int64)
    tag = [C.SEED, C.DEVICES.index(name), C.CALIBRATIONS.index(how), r, k]
    arrays = [deviations(model, name, C.CELL_BITS, cal, np.random.default_rng(tag + [s]), how,
                         np.random.default_rng(tag + [s, 7])) for s in range(len(stages))]
    decide = schemes_of(r)
    W = ntt_matrix(C.N, q, OMEGA)
    n_s, n_t = len(C.SCHEMES), len(TIMES)
    rec = {"blocks": np.zeros((n_t, n_s, len(BLOCK)), dtype=np.int64), "wrong": np.zeros((n_t, n_s), dtype=np.int64),
           "recomputed_transforms": np.zeros((n_t, n_s), dtype=np.int64), "events": np.zeros(n_t, dtype=np.int64),
           "erroneous_blocks": np.zeros(n_t, dtype=np.int64)}
    for j in range(n_t):
        x = np.random.default_rng([C.INPUT_SEED, *tag, j]).integers(0, q, (C.N, B))
        exact = W @ x % q
        for s, scheme in enumerate(C.SCHEMES):
            v = x[rev]
            recomputed = np.zeros(B, dtype=bool)
            for st, (idx, e_tw) in enumerate(stages):
                blk = v[idx] * tw[e_tw][:, :, None] % q                 # r x blocks x B, twiddled inputs
                cols = blk.reshape(r, -1)
                ev = model.run(arrays[st][j], cols)
                e = model.output_error(ev, cols.shape[1])
                if s == 0:
                    rec["events"][j] += len(ev[0])
                    rec["erroneous_blocks"][j] += int(e.any(axis=0).sum())
                y = (F @ cols + e) % q
                wrong = e.any(axis=0)
                if scheme == "no check":
                    o = np.where(wrong, 4, 0)
                else:
                    verdict, where, value = decide[scheme](e)
                    fixed = y.copy()
                    c = np.nonzero(verdict == CORRECTED)[0]
                    for t in range(2):
                        m = c[where[t, c] >= 0]
                        fixed[where[t, m], m] = (fixed[where[t, m], m] - value[t, m]) % q
                    again = verdict == REJECTED
                    fixed[:, again] = F @ cols[:, again] % q             # recomputed digitally
                    right = (fixed == F @ cols % q).all(axis=0)
                    o = np.select([(verdict == 0) & ~wrong,
                                   (verdict == CORRECTED) & right, again & wrong, again & ~wrong,
                                   (verdict == 0) & wrong], [0, 1, 2, 3, 4], 5)
                    y = fixed
                    recomputed |= again.reshape(-1, B).any(axis=0)
                rec["blocks"][j, s] += np.bincount(o, minlength=len(BLOCK))
                v = v.copy()
                v[idx] = y.reshape(r, -1, B)
            rec["wrong"][j, s] = int((v != exact).any(axis=0).sum())
            rec["recomputed_transforms"][j, s] = int(recomputed.sum())
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **rec)
    tmp.rename(path)


def tables(part):
    rows = []
    for r in C.RADICES:
        stages = int(round(np.log(C.N) / np.log(r)))
        blocks = stages * C.N // r
        conversions = stages * (C.N // r) * r * 13 * 13
        twiddles = sum(int((e_tw != 0).sum()) for _, e_tw in plan(r)[1])      # products by a twiddle factor other than 1
        for name in C.DEVICES:
            for how in C.CALIBRATIONS:
                z = [np.load(part / f"{name}_{C.CALIBRATIONS.index(how)}_{r}_{k:03d}.npz") for k in range(C.INSTANCES)]
                for j, t in enumerate(D.TIMES_S):
                    M = C.INSTANCES * C.BATCH
                    ev = sum(int(a["events"][j]) for a in z)
                    for s, scheme in enumerate(C.SCHEMES):
                        b = sum(a["blocks"][j, s] for a in z)
                        w = np.array([a["wrong"][j, s] for a in z])
                        p, lo, hi = ratio_bootstrap(w, np.full(len(w), C.BATCH, dtype=float))
                        elo, ehi = exact_interval(int(w.sum()), M)
                        rows.append({"radix": r, "stages": stages, "conversions": conversions,
                                     "twiddle_products": twiddles, "device": name,
                                     "calibration": how, "time": t, "scheme": scheme, "transforms": M,
                                     "events_per_transform": f"{ev / M:.4g}",
                                     "erroneous_blocks_per_transform": f"{sum(int(a['erroneous_blocks'][j]) for a in z) / M:.4g}",
                                     "blocks_per_transform": blocks,
                                     **{f"{o}_per_transform": f"{b[i] / M:.4g}" for i, o in enumerate(BLOCK)},
                                     "silent_blocks": int(b[4]), "wrong_repairs": int(b[5]),
                                     "transforms_recomputed_share": f"{sum(int(a['recomputed_transforms'][j, s]) for a in z) / M:.4f}",
                                     "wrong_transforms": int(w.sum()), "wrong_share": f"{w.sum() / M:.4g}",
                                     "wrong_lo": f"{lo:.3g}", "wrong_hi": f"{hi:.3g}", "wrong_exact_hi": f"{ehi:.3g}"})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for key, v in C.SMOKE.items():
            setattr(C, key, v)
    run_dir, stamp = runs.new_run("E29", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E29", stamp)
    log.info(f"E29 run {stamp}" + (" resumed" if a.resume else "") + ": the transform in stages of small arrays")
    # R0: the stages compute the transform exactly when no cell deviates
    x = np.random.default_rng(1).integers(0, C.Q, (C.N, 4))
    for r in C.RADICES:
        rev, stages = plan(r)
        F, v = stage_matrix(r, C.Q, OMEGA, C.N), x[rev]
        tw = np.array([pow(OMEGA, e, C.Q) for e in range(C.N)], dtype=np.int64)
        for idx, e_tw in stages:
            blk = v[idx] * tw[e_tw][:, :, None] % C.Q
            v = v.copy()
            v[idx] = (np.einsum("ab,bcd->acd", F, blk) % C.Q)
        ok = np.array_equal(v, ntt_matrix(C.N, C.Q, OMEGA) @ x % C.Q)
        log.info(f"R0 radix {r}: {len(stages)} stages give the transform: {ok}")
        assert ok
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    jobs = [(name, how, r, k, str(part)) for r in C.RADICES for name in C.DEVICES for how in C.CALIBRATIONS
            for k in range(C.INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(one_instance, jobs), 1):
            if n % 64 == 0 or n == len(jobs):
                log.info(f"instances done: {n} of {len(jobs)}")
    rows = tables(part)
    report.table(run_dir, "system", rows, log)
    (run_dir / "records").mkdir(exist_ok=True)
    rec = {}
    for f in sorted(part.glob("*.npz")):
        with np.load(f) as z:
            rec.update({f"{f.stem}__{key}": z[key] for key in z.files})
    np.savez_compressed(run_dir / "records" / "instances.npz", **rec)
    checked = [x for x in rows if x["scheme"] != "no check"]
    gates = {"G1_no_wrong_transform_with_three_references": all(x["wrong_transforms"] == 0 for x in checked
                                                                if x["scheme"].startswith("3 references")),
             "G2_no_wrong_transform_with_four_references": all(x["wrong_transforms"] == 0 for x in checked
                                                               if x["scheme"].startswith("4 references"))}
    for key, v in gates.items():
        log.info(f"{key}: {'PASS' if v else 'FAIL'}")
    files = [HERE / "E29_config.py", HERE / "E29_staged_system.py", HERE.parent / "E25" / "E25_config.py",
             HERE.parent / "E25" / "E25_measured_devices.py"] + sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {key: getattr(C, key) for key in dir(C) if key.isupper() and key != "SMOKE"}, files,
                     {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
