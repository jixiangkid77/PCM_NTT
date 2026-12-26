"""E29.1: which sub-transforms do three references repair wrongly in the stages of E29, and how often should they?

In E29 three references let 19 transforms of radix 16 through wrong, every one by a wrong repair. Here I
run radix 16 again under that scheme, at the seeds of E29, and sort every wrong sub-transform that the
check rejects or repairs wrongly by its number of wrong coefficients and by whether their values all lie
in the alphabet A. Every wrong repair is written out with its coordinates, values and syndromes. Three
baselines give the wrong repairs to expect: errors of any values; for three wrong coefficients with
values in A their exact share at 16 points (the triples of A that three references take as one error,
enumerated here); and `positions` as in E27.1, the values of each sub-transform of three or four wrong
coefficients put at coordinates drawn at random, with the chance for any values beyond four.

Usage:  python experiments/E29.1/E29_1_wrong_repairs.py [--smoke] [--resume RUN]
"""
import argparse
import csv
import itertools
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E29"), str(HERE.parent / "E25")]
import E29_1_config as C  # noqa: E402
import E29_config as P  # noqa: E402
import E29_staged_system as S  # noqa: E402
from E25_measured_devices import TIMES, calibration, deviations  # noqa: E402
import E25_config as D  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet, exponents  # noqa: E402
from pcm_ntt.checker import Checker  # noqa: E402
from pcm_ntt.decoders import CLEAN, CORRECTED, REJECTED  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import ntt_matrix, stage_matrix  # noqa: E402

Q, R = P.Q, C.RADIX
WR = pow(S.OMEGA, P.N // R, Q)
A = alphabet(P.CELL_BITS, 1, Q)
IN_A = np.zeros(Q, dtype=bool)
IN_A[A] = True
PLUS = {pow(2, e, Q): e for e in exponents(P.CELL_BITS, 1, Q)}       # 2^e mod q -> e for the values of A
MINUS = {(Q - v) % Q: e for v, e in PLUS.items()}
# classes of a wrong sub-transform with two or more wrong coefficients
CLASSES = ("two", "three_in_A", "three_other", "four_in_A", "four_other", "five_or_more")


def classes(e):
    """Class of every column of e (wrong coefficients 2 or more), -1 for fewer."""
    nz = e % Q != 0
    w = nz.sum(axis=0)
    in_a = (IN_A[e % Q] | ~nz).all(axis=0)
    c = np.full(e.shape[1], -1)
    c[w == 2] = 0
    c[(w == 3) & in_a], c[(w == 3) & ~in_a] = 1, 2
    c[(w == 4) & in_a], c[(w == 4) & ~in_a] = 3, 4
    c[w >= 5] = 5
    return c


def shown(v):
    """A value as +-2^e when it lies in A, else as its residue."""
    v = int(v) % Q
    if v in PLUS:
        return f"+2^{PLUS[v]}"
    if v in MINUS:
        return f"-2^{MINUS[v]}"
    return str(v)


def positions(e, rng, chk):
    """Wrong repairs that rule `all` gives on average when the values of each column of e (three or four wrong
    coefficients) are put at coordinates drawn at random, C.SURROGATES draws per column."""
    if e.shape[1] == 0:
        return 0.0
    nz = e % Q != 0
    w = nz.sum(axis=0)
    hits, step = 0, max(1, C.CHUNK // C.SURROGATES)
    for wv in np.unique(w):
        sel = w == wv
        vals = e[:, sel].T[nz[:, sel].T].reshape(-1, wv)            # one row per column, values in coordinate order
        for start in range(0, vals.shape[0], step):
            vv = np.repeat(vals[start:start + step], C.SURROGATES, axis=0)
            where = np.argsort(rng.random((vv.shape[0], R)), axis=1)[:, :wv]
            f = np.zeros((vv.shape[0], R), dtype=np.int64)
            np.put_along_axis(f, where, vv, axis=1)
            verdict, _, _ = chk.decide(chk.syndromes(f.T), "all")
            hits += int((verdict == CORRECTED).sum())
    return hits / C.SURROGATES


def one_instance(args):
    """Radix 16 under three references for one instance at every time, as in E29; the wrong sub-transforms
    rejected and repaired wrongly by class, the baseline `positions`, and the wrong repairs one by one."""
    name, how, k, out = args
    path = Path(out) / f"{name}_{P.CALIBRATIONS.index(how)}_{k:03d}.npz"
    if path.exists():
        return
    q, B, r = Q, P.BATCH, R
    F = stage_matrix(r, q, S.OMEGA, P.N)
    model = TraceModel(F, q, P.CELL_BITS, 1)
    cal = calibration(name, P.CELL_BITS)
    rev, stages = S.plan(r)
    tw = np.array([pow(S.OMEGA, e, q) for e in range(P.N)], dtype=np.int64)
    d, c = P.DEVICES.index(name), P.CALIBRATIONS.index(how)
    tag = [P.SEED, d, c, r, k]
    arrays = [deviations(model, name, P.CELL_BITS, cal, np.random.default_rng(tag + [s]), how,
                         np.random.default_rng(tag + [s, 7])) for s in range(len(stages))]
    schemes = S.schemes_of(r)
    decide, four = schemes[C.SCHEME], schemes[P.SCHEMES[4]]
    chk = Checker(r, q, WR)
    refs = Checker(r, q, WR, references=4)
    W = ntt_matrix(P.N, q, S.OMEGA)
    n_t, n_c = len(TIMES), len(CLASSES)
    rec = {"rejected": np.zeros((n_t, n_c), dtype=np.int64), "wrong_repairs": np.zeros((n_t, n_c), dtype=np.int64),
           "positions": np.zeros((n_t, n_c)), "wrong": np.zeros(n_t, dtype=np.int64)}
    rows = []
    for j in range(n_t):
        x = np.random.default_rng([P.INPUT_SEED, *tag, j]).integers(0, q, (P.N, B))
        exact = W @ x % q
        v = x[rev]
        srng = np.random.default_rng((C.SURROGATE_SEED, d, c, k, j))
        for st, (idx, e_tw) in enumerate(stages):
            blk = v[idx] * tw[e_tw][:, :, None] % q
            cols = blk.reshape(r, -1)
            ev = model.run(arrays[st][j], cols)
            e = model.output_error(ev, cols.shape[1])
            y = (F @ cols + e) % q
            wrong = e.any(axis=0)
            verdict, where, value = decide(e)
            fixed = y.copy()
            cc = np.nonzero(verdict == CORRECTED)[0]
            for t in range(2):
                m = cc[where[t, cc] >= 0]
                fixed[where[t, m], m] = (fixed[where[t, m], m] - value[t, m]) % q
            again = verdict == REJECTED
            fixed[:, again] = F @ cols[:, again] % q
            right = (fixed == F @ cols % q).all(axis=0)
            cls = classes(e)
            rejected = again & wrong
            bad = (verdict == CORRECTED) & ~right
            for i in range(n_c):
                rec["rejected"][j, i] += int((rejected & (cls == i)).sum())
                rec["wrong_repairs"][j, i] += int((bad & (cls == i)).sum())
            for i in (1, 2, 3, 4):                                   # three and four wrong coefficients
                sel = (rejected | bad) & (cls == i)
                rec["positions"][j, i] += positions(e[:, sel], srng, chk)
            for col in np.nonzero(bad)[0]:
                ecol = e[:, col] % q
                coords = np.nonzero(ecol)[0]
                s4 = refs.syndromes(e[:, [col]])[:, 0]
                v5, _, _ = four(e[:, [col]])
                rest = [i for i in coords if i != where[0, col]]
                rows.append({"device": name, "calibration": how, "time": list(D.TIMES_S)[j], "instance": k,
                             "transform": int(col % B), "stage": st + 1, "sub_transform": int(col // B),
                             "wrong_coefficients": len(coords), "in_A": int(IN_A[ecol[coords]].sum()),
                             "coordinates_and_values": " ".join(f"{i}:{shown(ecol[i])}" for i in coords),
                             "repaired_at": int(where[0, col]), "value_subtracted": shown(value[0, col]),
                             "triple_in_A": int(len(rest) == 3 and bool(IN_A[ecol[rest]].all())),
                             "s0": int(s4[0]), "s1": int(s4[1]), "s2": int(s4[2]), "s3": int(s4[3]),
                             "rule_5": {CLEAN: "clean", CORRECTED: "repaired", REJECTED: "rejected"}[int(v5[0])]})
            v = v.copy()
            v[idx] = fixed.reshape(r, -1, B)
        rec["wrong"][j] = int((v != exact).any(axis=0).sum())
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, rows=np.array(json.dumps(rows)), **rec)
    tmp.rename(path)


def triples_in_a(chk):
    """Every triple of coordinates and values in A that rule `all` takes as one error, at R points."""
    vals = np.array(list(itertools.product(A, repeat=3)), dtype=np.int64).T       # 3 x |A|^3
    out = []
    for co in itertools.combinations(range(R), 3):
        e = np.zeros((R, vals.shape[1]), dtype=np.int64)
        e[list(co)] = vals
        verdict, where, value = chk.decide(chk.syndromes(e), "all")
        for b in np.nonzero(verdict == CORRECTED)[0]:
            out.append({"coordinates": " ".join(map(str, co)), "values": " ".join(shown(t) for t in vals[:, b]),
                        "repaired_at": int(where[b]), "value_subtracted": shown(value[b])})
    return out


def chance_at_least(found, mean):
    """Chance of `found` or more for a Poisson count of mean `mean`, taken as exact."""
    if mean <= 0:
        return float(found == 0)
    return max(0.0, 1.0 - sum(math.exp(-mean) * mean ** i / math.factorial(i) for i in range(found)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for key, v in C.SMOKE.items():
            setattr(P, key, v)
    run_dir, stamp = runs.new_run("E29.1", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E29.1", stamp)
    log.info(f"E29.1 run {stamp}" + (" resumed" if a.resume else "") +
             ": the wrong repairs and rejections of three references in the stages of E29")
    chk = Checker(R, Q, WR)
    triples = triples_in_a(chk)
    share = len(triples) / (math.comb(R, 3) * len(A) ** 3)
    log.info(f"triples with values in A taken as one error at {R} points: {len(triples)}, share {share:.4e}")
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    jobs = [(name, how, k, str(part)) for name in P.DEVICES for how in P.CALIBRATIONS for k in range(P.INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for n_done, _ in enumerate(ex.map(one_instance, jobs), 1):
            if n_done % 32 == 0 or n_done == len(jobs):
                log.info(f"instances done: {n_done} of {len(jobs)}")
    any_value = [0.0, (R - 3) / (Q - 1) ** 2, (R - 3) / (Q - 1) ** 2] + [R * (Q - 1) / Q ** 3] * 3
    by_case, repairs, same = [], [], {"wrong_repairs": True, "rejected": True, "wrong_transforms": True}
    pos_total = np.zeros(len(CLASSES))                               # the baseline `positions` before rounding
    by_instance = []
    e29 = None if a.smoke else np.load(runs.ROOT / C.E29_RUN / "records" / "instances.npz")
    s3 = P.SCHEMES.index(C.SCHEME)
    for name in P.DEVICES:
        for how in P.CALIBRATIONS:
            z = [np.load(part / f"{name}_{P.CALIBRATIONS.index(how)}_{k:03d}.npz")
                 for k in range(P.INSTANCES)]
            for k, zk in enumerate(z):
                repairs += json.loads(str(zk["rows"]))
                for j, t in enumerate(D.TIMES_S):
                    by_instance.append({"device": name, "calibration": how, "instance": k, "time": t,
                                        **{f"rejected_{x}": int(zk["rejected"][j, i]) for i, x in enumerate(CLASSES)},
                                        **{f"wrong_{x}": int(zk["wrong_repairs"][j, i]) for i, x in enumerate(CLASSES)},
                                        **{f"positions_{x}": f"{zk['positions'][j, i]:.2f}" for i, x in enumerate(CLASSES)},
                                        "wrong_transforms": int(zk["wrong"][j])})
                if e29 is not None:
                    key = f"{name}_{P.CALIBRATIONS.index(how)}_{R}_{k:03d}__"
                    blocks = e29[key + "blocks"][:, s3]
                    same["wrong_repairs"] &= np.array_equal(zk["wrong_repairs"].sum(axis=1), blocks[:, 5])
                    same["rejected"] &= np.array_equal(zk["rejected"].sum(axis=1), blocks[:, 2])
                    same["wrong_transforms"] &= np.array_equal(zk["wrong"], e29[key + "wrong"][:, s3])
            for j, t in enumerate(D.TIMES_S):
                rej = sum(zk["rejected"][j] for zk in z)
                bad = sum(zk["wrong_repairs"][j] for zk in z)
                pos = sum(zk["positions"][j] for zk in z)
                risk = rej + bad
                pos_total += pos
                e_any = [risk[i] * any_value[i] for i in range(len(CLASSES))]
                e_pos = [pos[i] if i in (1, 2, 3, 4) else e_any[i] for i in range(len(CLASSES))]
                e_exact = risk[1] * share
                by_case.append({"device": name, "calibration": how, "time": t,
                                "transforms": P.INSTANCES * P.BATCH,
                                **{f"rejected_{x}": int(rej[i]) for i, x in enumerate(CLASSES)},
                                **{f"wrong_{x}": int(bad[i]) for i, x in enumerate(CLASSES)},
                                "expected_any_values": f"{sum(e_any):.4f}", "expected_positions": f"{sum(e_pos):.4f}",
                                "three_in_A_expected_exact": f"{e_exact:.4f}",
                                **{f"positions_{x}": f"{e_pos[i]:.4f}" for i, x in enumerate(CLASSES)}})
    total = {"device": "all", "calibration": "all", "time": "all",
             "transforms": sum(x["transforms"] for x in by_case)}
    for key in by_case[0]:
        if key.startswith(("rejected_", "wrong_")):
            total[key] = sum(x[key] for x in by_case)
        elif key.startswith(("expected_", "three_in_A_", "positions_")):
            total[key] = f"{sum(float(x[key]) for x in by_case):.4f}"
    found = sum(total[f"wrong_{x}"] for x in CLASSES)
    total_rows = []
    for label, cls in [("three_or_more", CLASSES[1:]), ("three", CLASSES[1:3]), ("four", CLASSES[3:5]), ("five_or_more", CLASSES[5:])]:
        f = sum(total[f"wrong_{x}"] for x in cls)
        risk = sum(total[f"rejected_{x}"] + total[f"wrong_{x}"] for x in cls)
        e_any = sum(risk_i * any_value[CLASSES.index(x)] for x, risk_i in
                    ((x, total[f"rejected_{x}"] + total[f"wrong_{x}"]) for x in cls))
        e_pos = sum(pos_total[CLASSES.index(x)] if x in CLASSES[1:5] else
                    (total[f"rejected_{x}"] + total[f"wrong_{x}"]) * any_value[CLASSES.index(x)] for x in cls)
        total_rows.append({"classes": label, "sub_transforms_at_risk": risk, "wrong_repairs": f,
                           "expected_any_values": f"{e_any:.4f}", "expected_positions": f"{e_pos:.4f}",
                           "chance_any_values": f"{chance_at_least(f, e_any):.3g}",
                           "chance_positions": f"{chance_at_least(f, e_pos):.3g}"})
    t3 = total["rejected_three_in_A"] + total["wrong_three_in_A"]
    total_rows.append({"classes": "three_in_A", "sub_transforms_at_risk": t3, "wrong_repairs": total["wrong_three_in_A"],
                       "expected_any_values": f"{t3 * any_value[1]:.4f}", "expected_positions": f"{pos_total[1]:.4f}",
                       "chance_any_values": f"{chance_at_least(total['wrong_three_in_A'], t3 * any_value[1]):.3g}",
                       "chance_positions": f"{chance_at_least(total['wrong_three_in_A'], pos_total[1]):.3g}",
                       "expected_exact": f"{t3 * share:.4f}",
                       "chance_exact": f"{chance_at_least(total['wrong_three_in_A'], t3 * share):.3g}"})
    for x in total_rows:
        x.setdefault("expected_exact", "")
        x.setdefault("chance_exact", "")
    runs.save_csv(run_dir / "instances.csv", by_instance)
    report.table(run_dir, "classes", by_case, log)
    report.table(run_dir, "classes_total", total_rows, log)
    runs.save_csv(run_dir / "triples_16.csv", triples)
    if repairs:
        report.table(run_dir, "wrong_repairs", repairs, log)
    log.info(f"wrong repairs: {found}, transforms: {total['transforms']}")
    with open(report.latest("E27.1") / "counts.csv", encoding="utf-8") as f:
        e27_1 = next(int(x["triples_taken_as_one"]) for x in csv.DictReader(f) if x["check"] == f"stage of {R} points")
    log.info(f"E27.1 run {report.latest('E27.1').name}: {e27_1} triples at {R} points")
    known = {(t["coordinates"], t["values"], t["repaired_at"]) for t in triples}
    def triple_of(x):                                                # the three coordinates other than the repaired one
        parts = [p.split(":") for p in x["coordinates_and_values"].split()]
        rest = [(int(i), v) for i, v in parts if int(i) != x["repaired_at"]]
        return (" ".join(str(i) for i, _ in rest), " ".join(v for _, v in rest), x["repaired_at"])
    listed = all(triple_of(x) in known for x in repairs if x["triple_in_A"])
    log.info(f"wrong repairs that hold a triple with values in A: {sum(x['triple_in_A'] for x in repairs)}")
    gates = {"G1_triples_equal_E27_1": len(triples) == e27_1, "G5_triples_of_wrong_repairs_listed": listed}
    if e29 is not None:
        gates.update({"G2_wrong_repairs_equal_E29": same["wrong_repairs"], "G3_rejections_equal_E29": same["rejected"],
                      "G4_wrong_transforms_equal_E29": same["wrong_transforms"]})
    for key, v in gates.items():
        log.info(f"{key}: {'PASS' if v else 'FAIL'}")
    files = [HERE / "E29_1_config.py", HERE / "E29_1_wrong_repairs.py", HERE.parent / "E29" / "E29_config.py",
             HERE.parent / "E29" / "E29_staged_system.py", HERE.parent / "E25" / "E25_config.py",
             HERE.parent / "E25" / "E25_measured_devices.py"] + sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {key: getattr(C, key) for key in dir(C) if key.isupper() and key != "SMOKE"}, files,
                     {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
