"""E21.1: does the check decide correctly?

E21 showed that the circuit takes the decision of the algorithm. This experiment
compares the decision with the error that is really there, for two rules:
  s0   clean when s0 = 0 (the first version of the checker, rtl/E5.1)
  all  clean when s0 = s1 = s2 = 0; s0 = 0 beside a nonzero syndrome is rejected
       (rtl/E21.1, which also keeps busy high until the verdict)

Usage:  python experiments/E21.1/E21_1_decision_rule.py [--smoke] [--resume RUN]
The synthesis step needs the library files named in synth/README.md.
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E21_1_config as C  # noqa: E402
import E21_1_hardware as hw  # noqa: E402
from pcm_ntt import runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.checker import (CLEAN, CORRECTED, FLAGGED as REJ, OUTCOME, REJECTED, REPAIRED,  # noqa: E402
                             RULES, SILENT, WRONG_REPAIR, Checker, judge)
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel, matches_crossbar  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

OMEGA = find_nth_root_of_unity(C.N, C.Q)


# ------------------------------------------------------------------ exact part
def exact(chk, log):
    """Every error of one coefficient, and every pair and triple of coordinates."""
    N, q = C.N, C.Q
    rows = []

    def add(case, errors, rule, counts):
        rows.append({"errors": case, "count": errors, "rule": rule,
                     **{o: int(counts[k]) for k, o in enumerate(OUTCOME)}})

    for rule in RULES:                                 # one coefficient, all values
        tot = np.zeros(6, dtype=np.int64)
        for i in range(N):
            e = np.zeros((N, q - 1), dtype=np.int64)
            e[i] = np.arange(1, q)
            tot += np.bincount(judge(e, *chk.decide(chk.syndromes(e), rule), q), minlength=6)
        add("one coefficient, every coordinate and value", N * (q - 1), rule, tot)

    A = alphabet(C.CELL_BITS, C.DAC_BITS, q)           # two coefficients, all of A x A
    i1, i2 = np.triu_indices(N, 1)
    for rule in RULES:
        tot = np.zeros(6, dtype=np.int64)
        for a in A:
            for b in A:
                s = [(a * chk.C[r][i1] + b * chk.C[r][i2]) % q for r in range(3)]
                v, _, _ = chk.decide(s, rule)
                n = np.bincount(v, minlength=3)
                tot[SILENT] += n[CLEAN]
                tot[2] += n[REJECTED]
                tot[WRONG_REPAIR] += n[CORRECTED]
        add("two coefficients, every pair of coordinates, values in the alphabet",
            len(i1) * len(A) ** 2, rule, tot)

    # s0 s2 - s1^2 = a b (z1 - z2)^2 for any a, b != 0: zero only if z1 = z2
    d2 = (chk.root[i1] - chk.root[i2]) % q
    # three references detect any three coefficients: the 3 by 3 determinants
    det_zero = 0
    for i in range(N - 2):
        jj, kk = np.triu_indices(N - 1 - i, 1)
        z1, z2, z3 = chk.root[i], chk.root[i + 1 + jj], chk.root[i + 1 + kk]
        det = (z2 - z1) % q * ((z3 - z1) % q) % q * ((z3 - z2) % q) % q
        det_zero += int((det == 0).sum())
    log.info(f"pairs of coordinates with equal roots: {int((d2 == 0).sum())} of {len(d2)}")
    log.info(f"triples with a singular 3 by 3 system: {det_zero} of {N * (N - 1) * (N - 2) // 6}")
    return rows, {"pairs_with_equal_roots": int((d2 == 0).sum()),
                  "triples_with_singular_system": det_zero}


# ------------------------------------------------------------------ transforms
def one_instance(args):
    k, taus, batch, out = args
    path = Path(out) / f"instance_{k:03d}.npz"
    if path.exists():
        return k
    model = TraceModel(ntt_matrix(C.N, C.Q, OMEGA), C.Q, C.CELL_BITS, C.DAC_BITS)
    chk = Checker(C.N, C.Q, OMEGA)
    nu = model.instance(C.FIRST_SEED + k)
    rec = {n: [] for n in ("tau", "events", "weight", "s0", "s1", "s2") +
           tuple(f"{p}_{r}" for r in RULES for p in ("verdict", "outcome", "where", "value"))}
    for j, tau in enumerate(taus):
        x = np.random.default_rng([C.INPUT_SEED, k, j]).integers(0, C.Q, (C.N, batch))
        ev = model.run(model.residuals(nu, float(tau)), x)
        e = model.output_error(ev, batch)
        s = chk.syndromes(e)
        rec["tau"].append(np.full(batch, tau))
        rec["events"].append(np.bincount(ev[0], minlength=batch))
        rec["weight"].append(np.count_nonzero(e, axis=0))
        for r in range(3):
            rec[f"s{r}"].append(s[r])
        for rule in RULES:
            v, i, val = chk.decide(s, rule)
            for n, a in (("verdict", v), ("outcome", judge(e, v, i, val, C.Q)),
                         ("where", i), ("value", val)):
                rec[f"{n}_{rule}"].append(a)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **{n: np.concatenate(a).astype(np.int32) for n, a in rec.items()})
    tmp.rename(path)
    return k


def transforms(run_dir, log):
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    model = TraceModel(ntt_matrix(C.N, C.Q, OMEGA), C.Q, C.CELL_BITS, C.DAC_BITS)
    x = np.random.default_rng([C.INPUT_SEED, 999]).integers(0, C.Q, (C.N, 16))
    same = all(matches_crossbar(model, C.FIRST_SEED, float(t), x) for t in C.TAUS)
    log.info(f"R0 batch equals the converter-level model at every time: {same}")
    assert same
    jobs = [(k, C.TAUS, C.BATCH, str(part)) for k in range(C.INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for n, k in enumerate(ex.map(one_instance, jobs), 1):
            if n % 8 == 0 or n == len(jobs):
                log.info(f"instances done: {n} of {len(jobs)}")
    rec = {}
    for k in range(C.INSTANCES):
        with np.load(part / f"instance_{k:03d}.npz") as z:
            for n in z.files:
                rec.setdefault(n, []).append(z[n])
    size = len(rec["tau"][0])
    rec = {n: np.concatenate(a) for n, a in rec.items()}
    rec["instance"] = np.repeat(np.arange(C.INSTANCES), size).astype(np.int32)
    (run_dir / "records").mkdir(exist_ok=True)
    np.savez_compressed(run_dir / "records" / "transforms.npz", **rec)
    return rec


def tables(rec):
    """Outcomes by weight class; rates by time with intervals over instances and exact intervals."""
    A = alphabet(C.CELL_BITS, C.DAC_BITS, C.Q)
    inA = np.zeros(C.Q, dtype=bool)
    inA[A] = True
    by_weight, by_time, values = [], [], []
    # s0 s2 = s1^2 holds for one wrong coefficient: the rejections that these two products would give
    s0, s1, s2 = (rec[f"s{r}"].astype(np.int64) for r in range(3))
    products = (s0 != 0) & ((s0 * s2 - s1 * s1) % C.Q != 0)
    for rule in RULES:
        o = rec[f"outcome_{rule}"]
        for name, lo, hi in C.WEIGHT_CLASSES:
            m = (rec["weight"] >= lo) & (rec["weight"] <= hi)
            n = np.bincount(o[m], minlength=6)
            by_weight.append({"rule": rule, "wrong_coefficients": name, "transforms": int(m.sum()),
                              **{k: int(n[j]) for j, k in enumerate(OUTCOME)},
                              "rejected_by_the_two_products": int((m & products & (o == REJ)).sum())})
        for t in C.TAUS + ["all"]:
            m = np.ones(len(o), bool) if t == "all" else rec["tau"] == t
            wrong, several = m & (rec["weight"] > 0), m & (rec["weight"] > 1)
            row = {"rule": rule, "tau": t, "transforms": int(m.sum()),
                   "with_2_or_more_events": int((m & (rec["events"] > 1)).sum()),
                   "events_but_correct_output": int((m & (rec["events"] > 0) & (rec["weight"] == 0)).sum()),
                   "wrong_outputs": int(wrong.sum()), "with_2_or_more_wrong": int(several.sum())}
            den = np.bincount(rec["instance"][wrong], minlength=C.INSTANCES)
            for j, k in enumerate(OUTCOME[1:5], 1):
                num = np.bincount(rec["instance"][wrong & (o == j)], minlength=C.INSTANCES)
                p, lo, hi = ratio_bootstrap(num, den)
                elo, ehi = exact_interval(int(num.sum()), int(den.sum()))
                row.update({k: int(num.sum()), f"{k}_rate": f"{p:.4e}", f"{k}_lo": f"{lo:.4e}",
                            f"{k}_hi": f"{hi:.4e}", f"{k}_exact_lo": f"{elo:.4e}", f"{k}_exact_hi": f"{ehi:.4e}"})
            accepted = wrong & ((o == SILENT) | (o == WRONG_REPAIR))
            elo, ehi = exact_interval(int(accepted.sum()), int(wrong.sum()))
            row.update({"accepted_wrong": int(accepted.sum()), "accepted_exact_lo": f"{elo:.4e}",
                        "accepted_exact_hi": f"{ehi:.4e}",
                        "silent_per_output_with_2_or_more_wrong_times_q":
                            f"{(several & (o == SILENT)).sum() / max(several.sum(), 1) * C.Q:.2f}"})
            by_time.append(row)
    # what a test of the repair value would cost and save
    double = np.unique((A[:, None] + A[None, :]) % C.Q)
    inAA = inA.copy()
    inAA[double] = True
    for t in C.TAUS + ["all"]:
        m = np.ones(len(rec["tau"]), bool) if t == "all" else rec["tau"] == t
        rep, bad = m & (rec["outcome_all"] == REPAIRED), m & (rec["outcome_all"] == WRONG_REPAIR)
        v = rec["value_all"]
        values.append({"tau": t, "repaired": int(rep.sum()), "value_outside_A": int((rep & ~inA[v]).sum()),
                       "value_outside_A_and_A_plus_A": int((rep & ~inAA[v]).sum()),
                       "repaired_wrongly": int(bad.sum()), "wrong_value_in_A": int((bad & inA[v]).sum()),
                       "wrong_value_in_A_or_A_plus_A": int((bad & inAA[v]).sum())})
    return by_weight, by_time, values


def summary(rec):
    """The numbers of the Record that no table holds."""
    o, w = rec["outcome_all"], rec["weight"]
    many, four = w >= 3, w >= 4
    bad = int((o[many] == WRONG_REPAIR).sum())
    lo, hi = exact_interval(bad, int(many.sum()))
    silent_lo, silent_hi = exact_interval(0, int(four.sum()))
    tau = np.array(C.TAUS)
    return {
        "outputs with three or more wrong coefficients": int(many.sum()),
        "of them repaired wrongly": f"{bad}, {bad / many.sum():.3e} (exact 95 %: {lo:.3e} to {hi:.3e}), "
                                    f"expected at N/q^2: {many.sum() * C.N / C.Q ** 2:.2f}",
        "outputs with four or more wrong coefficients": f"{int(four.sum())}, none returned clean, "
                                                        f"upper limit (95 %) {silent_hi:.2e}",
        "transforms with events and a correct output, by time": " ".join(
            str(int(((rec["tau"] == t) & (rec["events"] > 0) & (w == 0)).sum())) for t in tau),
        "largest share of transforms with events and a correct output": f"{max(((rec['tau'] == t) & (rec['events'] > 0) & (w == 0)).sum() / max(((rec['tau'] == t) & (rec['events'] > 0)).sum(), 1) for t in tau):.2e}",
        "two wrong coefficients silent under rule s0": f"{int(((w == 2) & (rec['outcome_s0'] == SILENT)).sum())} of "
                                                       f"{int((w == 2).sum())}",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E21.1", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E21.1", stamp)
    log.info(f"E21.1 run {stamp}" + (" resumed" if a.resume else ""))
    chk = Checker(C.N, C.Q, OMEGA)

    rows, algebra = exact(chk, log)
    runs.save_csv(run_dir / "exact.csv", rows)
    for r in rows:
        log.info(f"exact {r}")

    rec = transforms(run_dir, log)
    by_weight, by_time, values = tables(rec)
    runs.save_csv(run_dir / "by_weight.csv", by_weight)
    runs.save_csv(run_dir / "by_time.csv", by_time)
    runs.save_csv(run_dir / "repair_values.csv", values)
    for r in by_weight + by_time + values:
        log.info(f"{r}")
    numbers = summary(rec)
    for k, v in numbers.items():
        log.info(f"{k}: {v}")

    rtl = hw.simulate(run_dir, rec, chk, log)
    syn, spread = hw.implement(run_dir, chk, log)
    rtl += hw.GATE
    runs.save_csv(run_dir / "rtl.csv", rtl)
    runs.save_csv(run_dir / "implementation.csv", syn)
    runs.save_csv(run_dir / "mapping.csv", spread)

    gates = {
        "G1_single_always_repaired": all(r["repaired"] == r["count"] for r in rows
                                         if r["errors"].startswith("one")),
        "G2_pairs_always_rejected": all(r["rejected"] == r["count"] for r in rows
                                        if r["errors"].startswith("two") and r["rule"] == "all"),
        "G3_no_equal_roots_no_singular_triple": not any(algebra.values()),
        "G4_no_silent_wrong_output": int(np.sum(rec["outcome_all"] == SILENT)) == 0,
        "G5_circuit_equals_model": all(r["mismatches"] == 0 for r in rtl
                                       if r["test"] != "back to back" or r["rule"] == "all"),
        "G6_setup_met": all(float(r["setup_slack_ns"]) > 0 for r in syn),
    }
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E21_1_config.py", "E21_1_decision_rule.py", "E21_1_hardware.py")]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    files += [runs.ROOT / p for p in hw.SOURCES]
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"},
                     files, {"algebra": algebra, "gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
