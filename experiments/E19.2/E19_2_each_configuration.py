"""E19.2: is 1/q the miss probability where the alphabet fails, for every configuration by itself?

E19.1 counted about a hundred misses for each configuration and showed 1/q only for all of them
together. Part A gives every configuration its own number: more transforms, and beside s0 all 256
references of the form omega^(-r j), each a check of its own, which narrows the interval by more
than ten. Part B takes the boundary that E19.1 leaves out, a transform in stages that is checked
at its last output only: which wrong values inside it a reference sees is counted exactly, and
the misses are counted in the transforms of E29, where every stage has a check of its own.

Usage:  python experiments/E19.2/E19_2_each_configuration.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E19.1"), str(HERE.parent / "E29"), str(HERE.parent / "E25")]
import E19_2_config as C  # noqa: E402
import E25_config as D  # noqa: E402
from E19_1_outside_the_alphabet import transforms  # noqa: E402
import E29_config as S  # noqa: E402
from E25_measured_devices import TIMES, calibration, deviations  # noqa: E402
from E29_staged_system import plan  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.crossbar import NU_STD  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel, matches_crossbar  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix, stage_matrix  # noqa: E402

N, Q = C.N, C.Q
OMEGA = find_nth_root_of_unity(N, Q)
NAMES = list(C.CASES)
W = ntt_matrix(N, Q, OMEGA)
REFS = np.array([[pow(OMEGA, -r * j % N, Q) for j in range(N)] for r in range(N)], dtype=np.float64)


# ------------------------------------------------------------------ part A
def model_of(case):
    cell, dac, spread = C.CASES[case]
    return TraceModel(W, Q, cell, dac, nu_std=spread * NU_STD)


def times_of(case):
    """Times with their number of inputs: those with many events, then the early ones."""
    return [(t, C.BATCH) for t in C.TAUS] + [(t, C.EARLY_BATCH) for t in C.EARLY.get(case, [])]


def stratum(K, strata):
    return np.searchsorted([lo for lo, _ in strata], K, side="right") - 1


def one_instance(args):
    """Wrong outputs and misses of each of the 256 references, by the number of events."""
    case, k, out = args
    path = Path(out) / f"case_{NAMES.index(case)}_instance_{k:03d}.npz"
    if path.exists():
        return
    model, T, S = model_of(case), times_of(case), len(C.K_STRATA)
    A = alphabet(model.cell_bits, model.dac_bits, Q)
    r = {"wrong": np.zeros((len(T), S), dtype=np.int64), "missed": np.zeros((len(T), S, N), dtype=np.int64),
         **{n: np.zeros(len(T), dtype=np.int64) for n in ("events", "outside", "several", "right_with_events", "transforms")},
         "smallest_K": np.full(len(T), 10 ** 9, dtype=np.int64)}
    nu = model.instance(C.FIRST_SEED + k)
    for j, (tau, batch) in enumerate(T):
        D, rng = model.residuals(nu, float(tau)), np.random.default_rng([C.INPUT_SEED, NAMES.index(case), k, j])
        for start in range(0, batch, C.CHUNK):
            size = min(C.CHUNK, batch - start)
            K, e, mass, several = transforms(model, D, rng.integers(0, Q, (N, size)))
            zero = REFS @ e.astype(np.float64) % Q == 0                  # sums below 2^53
            wrong, at = (e != 0).any(axis=0), stratum(K, C.K_STRATA)
            r["wrong"][j] += np.bincount(at[wrong], minlength=S)
            for i in np.unique(at[wrong]):
                r["missed"][j, i] += zero[:, wrong & (at == i)].sum(axis=1)
            r["events"][j] += mass.sum()
            r["outside"][j] += mass.sum() - mass[A].sum()
            r["several"][j] += several
            r["right_with_events"][j] += (~wrong & (K > 0)).sum()
            r["transforms"][j] += size
            r["smallest_K"][j] = min(r["smallest_K"][j], K.min())
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **r)
    tmp.rename(path)


def interval(num, den, scale=1.0):
    p, lo, hi = ratio_bootstrap(num, den)
    return p * scale, lo * scale, hi * scale


def rate(wrong, missed):
    """q times the miss rate of s0 and of the 256 references together; arrays over the instances (and references)."""
    one, allr = interval(missed[:, 0], wrong, Q), interval(missed.sum(axis=1), wrong * N, Q)
    lo, hi = exact_interval(int(missed[:, 0].sum()), int(wrong.sum()))
    each = missed.sum(axis=0) / wrong.sum() * Q
    return {"wrong_outputs": int(wrong.sum()), "missed_by_s0": int(missed[:, 0].sum()), "s0_times_q": f"{one[0]:.3f}", "lo": f"{one[1]:.3f}",
            "hi": f"{one[2]:.3f}", "exact_lo": f"{lo * Q:.3f}", "exact_hi": f"{hi * Q:.3f}", "all_references_times_q": f"{allr[0]:.4f}",
            "all_lo": f"{allr[1]:.4f}", "all_hi": f"{allr[2]:.4f}", "spread_of_the_references": f"{each.std(ddof=1):.3f}",
            "spread_expected": f"{np.sqrt(Q / wrong.sum()):.3f}"}


def uniform_law(case, k):
    """q (1/q) sum_u phi(u)^k with every value of the alphabet equally likely."""
    cell, dac, _ = C.CASES[case]
    m = np.zeros(Q)
    A = alphabet(cell, dac, Q)
    m[A] = 1 / len(A)
    return float((np.fft.fft(m) ** k).real.sum())


def part_a(run_dir, log):
    part = run_dir / "partial"
    x = np.random.default_rng([C.INPUT_SEED, 999]).integers(0, Q, (N, C.R0_INPUTS))
    for case in NAMES:                                                   # R0
        model, same = model_of(case), True
        nu = model.instance(C.FIRST_SEED)
        for tau, _ in times_of(case):
            ev = model.run(model.residuals(nu, float(tau)), x)
            K, e, _, _ = transforms(model, model.residuals(nu, float(tau)), x)
            same &= np.array_equal(K, np.bincount(ev[0], minlength=C.R0_INPUTS)) and np.array_equal(e, model.output_error(ev, C.R0_INPUTS))
            same &= matches_crossbar(model, C.FIRST_SEED, float(tau), x)
        log.info(f"R0 {case}: batch equals the trace model and the converter-level model at every time: {same}")
        assert same
    jobs = [(c, k, str(part)) for c in NAMES for k in range(C.INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(one_instance, jobs), 1):
            if n % C.INSTANCES == 0:
                log.info(f"cases done: {n // C.INSTANCES} of {len(NAMES)}")
    cases, by_time, by_k, rec = [], [], [], {}
    for i, case in enumerate(NAMES):
        got = [dict(np.load(part / f"case_{i}_instance_{k:03d}.npz")) for k in range(C.INSTANCES)]
        r = {n: np.array([g[n] for g in got]) for n in got[0]}
        rec.update({f"case_{i}_{n}": v for n, v in r.items()})
        T, many = times_of(case), np.array([lo >= 100 for lo, _ in C.K_STRATA])
        for j in sorted(range(len(T)), key=lambda j: T[j][0]):
            n = r["events"][:, j].sum()
            if not r["wrong"][:, j].sum():
                continue
            by_time.append({"case": case, "time_t0": T[j][0], "transforms": int(r["transforms"][:, j].sum()),
                            "mean_K": f"{n / r['transforms'][:, j].sum():.4g}", "smallest_K": int(r["smallest_K"][:, j].min()),
                            "events_over_one_level": f"{r['several'][:, j].sum() / n:.4f}", "events_outside": f"{r['outside'][:, j].sum() / n:.4f}",
                            "right_with_events": int(r["right_with_events"][:, j].sum()),
                            **rate(r["wrong"][:, j].sum(1), r["missed"][:, j].sum(1))})
        for a, (lo, hi) in enumerate(C.K_STRATA):
            w = r["wrong"][:, :, a].sum(1)
            if w.sum():
                by_k.append({"case": case, "K": f"{lo} and more" if hi >= 10 ** 9 else (str(lo) if lo == hi else f"{lo}-{hi}"),
                             **rate(w, r["missed"][:, :, a].sum(1)), "uniform_law_at_first_K_times_q": f"{uniform_law(case, lo):.3f}",
                             "at_last_K_times_q": f"{uniform_law(case, hi):.3f}" if hi < 10 ** 9 else ""})
        at = r["wrong"][:, :len(C.TAUS)][:, :, many].sum(axis=(1, 2)), r["missed"][:, :len(C.TAUS)][:, :, many].sum(axis=(1, 2))
        n = r["events"][:, :len(C.TAUS)].sum()
        cases.append({"case": case, "events_outside": f"{r['outside'][:, :len(C.TAUS)].sum() / n:.4f}", **rate(*at)})
    return cases, by_time, by_k, rec


# ------------------------------------------------------------------ part B
def seen_from_outside(r):
    """What a wrong value on each input wire of stage 2, 3, ... of a transform in stages of r points adds to every
    reference at the last output: array (stage, reference, wire), the last entry the output itself (all ones and powers)."""
    _, stages = plan(r)
    F, tw = stage_matrix(r, Q, OMEGA, N), np.array([pow(OMEGA, e, Q) for e in range(N)], dtype=np.int64)
    c = np.array([[pow(OMEGA, -a * j % N, Q) for j in range(N)] for a in range(C.B_REFERENCES)], dtype=np.int64)
    out = [c]                                                           # weights of the outputs of the last stage
    for idx, e in reversed(stages[1:]):
        before = np.zeros_like(c)
        for b in range(idx.shape[1]):
            before[:, idx[:, b]] = (c[:, idx[:, b]] @ F % Q) * tw[e[:, b]][None] % Q
        c = before
        out.append(c)
    return np.array(out[::-1])                                          # stage s: weights of the outputs of stage s


def exact_counts():
    rows = []
    for r in C.COUNTED_RADICES:
        seen = seen_from_outside(r) != 0
        for s in range(len(seen)):
            rows.append({"points_of_a_stage": r, "stage": s + 1, "stages": len(seen), "outputs": N,
                         **{f"seen_by_s{a}": int(seen[s, a].sum()) for a in range(C.B_REFERENCES)},
                         "seen_by_three": int(seen[s, :3].any(axis=0).sum()), "seen_by_four": int(seen[s].any(axis=0).sum())})
        rows.append({"points_of_a_stage": r, "stage": "all", "stages": len(seen), "outputs": N * len(seen),
                     **{f"seen_by_s{a}": int(seen[:, a].sum()) for a in range(C.B_REFERENCES)},
                     "seen_by_three": int(seen[:, :3].any(axis=1).sum()), "seen_by_four": int(seen.any(axis=1).sum())})
    return rows


def staged_instance(args):
    """The transforms of E29 without a check of the stages, checked at the last output: misses by the number of
    events that a reference sees."""
    name, how, r, k, out = args
    path = Path(out) / f"stages_{name}_{S.CALIBRATIONS.index(how)}_{r}_{k:03d}.npz"
    if path.exists():
        return
    F = stage_matrix(r, Q, OMEGA, N)
    model, (rev, stages), cal = TraceModel(F, Q, S.CELL_BITS, 1), plan(r), calibration(name, S.CELL_BITS)
    tw = np.array([pow(OMEGA, e, Q) for e in range(N)], dtype=np.int64)
    weight = seen_from_outside(r)
    T, R, L, B = len(TIMES), C.B_REFERENCES, len(C.SEEN), S.BATCH
    rec = {"wrong": np.zeros((T, R, L), dtype=np.int64), "missed": np.zeros((T, R, L), dtype=np.int64),
           "events": np.zeros((T, len(stages)), dtype=np.int64), "weight": np.zeros((T, N + 1), dtype=np.int64),
           **{n: np.zeros(T, dtype=np.int64) for n in ("wrong_outputs", "missed_by_three", "missed_by_four", "none_seen_by_three",
                                                       "none_seen_by_four", "sum_differs")}}
    tag = [S.SEED, S.DEVICES.index(name), S.CALIBRATIONS.index(how), r, k]
    arrays = [deviations(model, name, S.CELL_BITS, cal, np.random.default_rng(tag + [s]), how, np.random.default_rng(tag + [s, 7]))
              for s in range(len(stages))]
    for j in range(T):
        x = np.random.default_rng([S.INPUT_SEED, *tag, j]).integers(0, Q, (N, B))
        v, K, sums = x[rev], np.zeros((R, B), dtype=np.int64), np.zeros((R, B), dtype=np.int64)
        for s, (idx, e_tw) in enumerate(stages):
            blk = (v[idx] * tw[e_tw][:, :, None] % Q).reshape(r, -1)
            ev = model.run(arrays[s][j], blk)
            col, row, sl, d, lev = ev
            block, b = col // B, col % B
            y = ((F @ blk + model.output_error(ev, blk.shape[1])) % Q).reshape(r, -1, B)
            v = np.empty_like(v)
            v[idx] = y
            rec["events"][j, s] = len(col)
            c = weight[s][:, idx[row, block]]                            # what one unit of each event adds to the references
            for a in range(R):
                K[a] += np.bincount(b[c[a] != 0], minlength=B)
                np.add.at(sums[a], b, c[a] * model.values(sl, d, lev) % Q)
        e = (v - W @ x) % Q
        w, syndromes = np.count_nonzero(e, axis=0), weight[-1] @ e % Q
        rec["sum_differs"][j] = (syndromes != sums % Q).any(axis=0).sum()   # the errors are linear in the events
        wrong, zero = w > 0, syndromes == 0
        rec["wrong_outputs"][j], rec["weight"][j] = wrong.sum(), np.bincount(w, minlength=N + 1)
        for n, m in (("missed_by_three", zero[:3]), ("missed_by_four", zero), ("none_seen_by_three", K[:3] == 0), ("none_seen_by_four", K == 0)):
            rec[n][j] = (wrong & m.all(axis=0)).sum()
        for a in range(R):
            at = stratum(K[a], C.SEEN)
            rec["wrong"][j, a] = np.bincount(at[wrong], minlength=L)
            rec["missed"][j, a] = np.bincount(at[wrong & zero[a]], minlength=L)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **rec)
    tmp.rename(path)


def part_b(run_dir, log):
    part = run_dir / "partial"
    cases = [(r, name, how) for r in C.RADICES for name in S.DEVICES for how in S.CALIBRATIONS]
    jobs = [(name, how, r, k, str(part)) for r, name, how in cases for k in range(C.B_INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(staged_instance, jobs), 1):
            if n % C.B_INSTANCES == 0:
                log.info(f"transforms in stages, cases done: {n // C.B_INSTANCES} of {len(cases)}")
    staged, by_seen, rec, all_z, same = [], [], {}, {}, True
    source = report.latest("E29")
    with np.load(source / "records" / "instances.npz") as e29:
        for r, name, how in cases:
            i = S.CALIBRATIONS.index(how)
            got = [dict(np.load(part / f"stages_{name}_{i}_{r}_{k:03d}.npz")) for k in range(C.B_INSTANCES)]
            z = {n: np.array([g[n] for g in got]) for n in got[0]}
            all_z[r, name, how] = z
            rec.update({f"stages_{name}_{i}_{r}_{n}": v for n, v in z.items()})
            for k in range(C.B_INSTANCES):
                stem = f"{name}_{i}_{r}_{k:03d}__"
                same &= np.array_equal(z["events"][k].sum(axis=1), e29[stem + "events"])
                same &= np.array_equal(z["wrong_outputs"][k], e29[stem + "wrong"][:, 0])
            same &= z["sum_differs"].sum() == 0
            for j, t in enumerate(D.TIMES_S):
                wrong, M = z["wrong_outputs"][:, j], C.B_INSTANCES * S.BATCH
                if not wrong.sum():
                    continue
                row = {"points_of_a_stage": r, "device": name, "calibration": how.split(", ")[1], "time": t, "transforms": M,
                       "mean_K": f"{z['events'][:, j].sum() / M:.4g}", "wrong_outputs": int(wrong.sum())}
                for a in range(2):
                    p = interval(z["missed"][:, j, a].sum(1), wrong)
                    row.update({f"missed_by_s{a}": f"{p[0]:.4f}", f"lo_s{a}": f"{p[1]:.4f}", f"hi_s{a}": f"{p[2]:.4f}"})
                for n in ("three", "four"):
                    p = interval(z[f"missed_by_{n}"][:, j], wrong)
                    row.update({f"missed_by_{n}": f"{p[0]:.2e}", f"lo_{n}": f"{p[1]:.2e}", f"hi_{n}": f"{p[2]:.2e}",
                                f"no_event_seen_by_{n}": f"{z[f'none_seen_by_{n}'][:, j].sum() / wrong.sum():.2e}"})
                staged.append(row)
    log.info(f"R0 events and wrong transforms equal those of E29 run {source.name} without a check, and every syndrome is the "
             f"weighted sum of the events: {same}")
    assert same
    for r in C.RADICES:
        w, m = (np.concatenate([z[n].sum(axis=1) for (q, _, _), z in all_z.items() if q == r]) for n in ("wrong", "missed"))
        for a, (lo, hi) in enumerate(C.SEEN):
            row = {"points_of_a_stage": r, "events_seen": f"{lo} and more" if hi >= 10 ** 9 else (str(lo) if lo == hi else f"{lo}-{hi}")}
            for name, x, y in (("s0", w[:, 0, a], m[:, 0, a]), ("s1_to_s3", w[:, 1:, a].sum(1), m[:, 1:, a].sum(1))):
                p = interval(y, x, Q) if x.sum() else (float("nan"),) * 3
                e = exact_interval(int(y.sum()), int(x.sum())) if x.sum() else (float("nan"),) * 2
                row.update({f"wrong_{name}": int(x.sum()), f"missed_{name}": int(y.sum()), f"{name}_times_q": f"{p[0]:.3f}",
                            f"lo_{name}": f"{p[1]:.3f}", f"hi_{name}": f"{p[2]:.3f}", f"exact_lo_{name}": f"{e[0] * Q:.3f}",
                            f"exact_hi_{name}": f"{e[1] * Q:.3f}"})
            by_seen.append(row)
    return staged, by_seen, rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E19.2", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E19.2", stamp)
    log.info(f"E19.2 run {stamp}" + (" resumed" if a.resume else ""))
    for d in ("partial", "records"):
        (run_dir / d).mkdir(exist_ok=True)
    counts = exact_counts()
    report.table(run_dir, "seen_from_the_last_output", counts, log)
    staged, by_seen, rec_b = part_b(run_dir, log)
    report.table(run_dir, "stages", staged, log)
    report.table(run_dir, "stages_by_events_seen", by_seen, log)
    cases, by_time, by_k, rec_a = part_a(run_dir, log)
    for name, rows in (("configurations", cases), ("by_time", by_time), ("by_K", by_k)):
        report.table(run_dir, name, rows, log)
    np.savez_compressed(run_dir / "records" / "counts.npz", **rec_a, **rec_b)
    within = lambda x, a, b, tol: 1 - tol <= float(x[a]) and float(x[b]) <= 1 + tol  # noqa: E731
    zero = [x for x in by_seen if x["events_seen"] == "0"]
    one = [x for x in by_seen if x["events_seen"] == "1"]
    gates = {"G1_all_references_of_every_configuration_at_1_over_q": all(within(x, "all_lo", "all_hi", C.TOLERANCE_ALL) for x in cases),
             "G2_s0_of_every_configuration_at_1_over_q": all(within(x, "exact_lo", "exact_hi", C.TOLERANCE_ONE) for x in cases),
             "G3_no_event_seen_always_missed_one_seen_never": all(x["missed_s0"] == x["wrong_s0"] and x["missed_s1_to_s3"] == x["wrong_s1_to_s3"]
                                                                  for x in zero) and all(x["missed_s0"] + x["missed_s1_to_s3"] == 0 for x in one)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / n for n in ("E19_2_config.py", "E19_2_each_configuration.py")]
    files += [HERE.parent / "E19.1" / n for n in ("E19_1_config.py", "E19_1_outside_the_alphabet.py")]
    files += [HERE.parent / "E29" / n for n in ("E29_config.py", "E29_staged_system.py")]
    files += [HERE.parent / "E25" / n for n in ("E25_config.py", "E25_g1_aihwkit.py", "E25_measured_devices.py")]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    config = {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}
    runs.save_config(run_dir, config, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
