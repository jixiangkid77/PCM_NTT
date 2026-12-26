"""E27.1: which errors with values in the alphabet can the check mistake, transform by transform?

E27 shows for one transform (q = 7681, 256 points) that no five coordinates carry five values of
the alphabet with four zero syndromes, so four references never repair three such errors wrongly.
Here the same enumeration runs for the transforms of ML-KEM and ML-DSA and all inverses, for the
stages of 8 to 128 points and for every prime below 2^15 that has a transform of 256 points.
The counts for three references give the share of triples taken as one error for the small arrays
of E25, whose wrong repairs are simulated again and sorted by the errors behind them.

Usage:  python experiments/E27.1/E27_1_exact_counts.py [--smoke]
"""
import argparse
import csv
import itertools
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E25")]
import E25_config as D  # noqa: E402
import E27_1_config as C  # noqa: E402
from E25_measured_devices import OMEGA, TIMES, calibration, deviations  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.checker import OUTCOME, Checker, judge  # noqa: E402
from pcm_ntt.codewords import Patterns  # noqa: E402
from pcm_ntt.decoders import Decoders, outcomes  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, prime_factors, stage_matrix  # noqa: E402


# ------------------------------------------------------------------ exact counts
def cases():
    """Group, name, q, points z_k and column factors of every check (largest exponent where it is not that of A)."""
    q, N = C.Q, C.N
    w, psi = find_nth_root_of_unity(N, q), find_nth_root_of_unity(2 * N, q)
    down = lambda w, n, q: [pow(w, -k, q) for k in range(n)]  # noqa: E731
    up = lambda w, n, q: [pow(w, k, q) for k in range(n)]  # noqa: E731
    out = [("transform", "cyclic and negacyclic", q, down(w, N, q), None, None),
           ("transform", "ML-KEM, each half", C.ML_KEM, down(289, 128, C.ML_KEM), None, None),
           ("transform", "ML-DSA", C.ML_DSA, down(1753 ** 2 % C.ML_DSA, N, C.ML_DSA), None, None),
           ("transform", "negacyclic, inverse", q, up(w, N, q), up(psi, N, q), None),
           ("transform", "ML-KEM, each half, inverse", C.ML_KEM, up(289, 128, C.ML_KEM), up(17, 128, C.ML_KEM), None),
           ("transform", "ML-DSA, inverse", C.ML_DSA, up(1753 ** 2 % C.ML_DSA, N, C.ML_DSA), up(1753, N, C.ML_DSA), None)]
    out += [("array", f"stage of {n} points", q, down(pow(w, N // n, q), n, q), None, None) for n in C.ARRAYS]
    out += [("alphabet", f"cyclic, exponents to {e}", q, down(w, N, q), None, e) for e in C.WIDER]
    out += [("alphabet", f"negacyclic, inverse, exponents to {e}", q, up(w, N, q), up(psi, N, q), e) for e in C.WIDER]
    for p in range(N + 1, C.MODULI_BELOW, N):
        if prime_factors(p) == {p} and p != q:
            out.append(("modulus", f"cyclic, q = {p}", p, down(find_nth_root_of_unity(N, p), N, p), None, None))
    return out


def order_up_to_sign(q):
    """Smallest h > 0 with 2^h = +-1 mod q."""
    h, v = 1, 2 % q
    while v not in (1, q - 1):
        h, v = h + 1, v * 2 % q
    return h


def count(case):
    """Counts for three and four references. A coordinate set and its shifts are counted together.

    The count by arcs needs the order h of 2 up to sign to exceed twice the span: two values of A are
    then never equal up to sign, and no arc of a ratio of two of them wraps round the circle. A check
    without that is left out.
    """
    group, name, q, z, factors, span = case
    W = q.bit_length()
    largest = span or 2 * (-(-W // 2) - 1) + W - 1
    if order_up_to_sign(q) <= 2 * largest:
        return {"group": group, "check": name, "q": q, "points": len(z)}
    P = Patterns(q, z, factors)
    if span:
        P.span = span
    n, m = P.n, 2 * (P.span + 1)
    four, five = P.four(), P.five()
    triples, quadruples = math.comb(n, 3) * m ** 3, math.comb(n, 4) * m ** 4
    any_value = (n - 3) / (q - 1) ** 2
    return {"group": group, "check": name, "q": q, "points": n, "alphabet": m, "largest_exponent": P.span,
            "triples_taken_as_one": four["triples_taken_as_one"], "share": f"{four['triples_taken_as_one'] / triples:.4e}",
            "share_for_any_values": f"{any_value:.4e}", "ratio": f"{four['triples_taken_as_one'] / triples / any_value:.3f}",
            "silent_quadruples": four["silent_quadruples"], "share_silent": f"{four['silent_quadruples'] / quadruples:.4e}",
            "pairs_in_silent_quadruples": 6 * four["silent_quadruples"], "sets_of_five": five["sets_with_coordinate_0"],
            "ratios_powers_of_2": five["ratios_powers_of_2"], "patterns_of_five": five["patterns_of_five"],
            "smallest_arc_of_five": five["smallest_arc_of_five"], "at_coordinates": five["at_coordinates"]}


# ------------------------------------------------------------------ control
def every_triple(n):
    """Wrong repairs of three references over every triple with values in A at a stage of n points."""
    q = C.Q
    A = alphabet(C.CELL_BITS, C.DAC_BITS, q)
    w = find_nth_root_of_unity(C.N, q)
    chk = Checker(n, q, pow(w, C.N // n, q))
    a = np.array(np.meshgrid(A, A, A, indexing="ij")).reshape(3, -1)
    wrong = 0
    for pos in itertools.combinations(range(n), 3):
        e = np.zeros((n, a.shape[1]), dtype=np.int64)
        e[list(pos)] = a
        wrong += int((judge(e, *chk.decide(chk.syndromes(e)), q) == OUTCOME.index("wrong_repair")).sum())
    return wrong


def control(row, z):
    """Random triples with values in A decoded with three references (one error) and with four (two
    errors with values in A); where a pattern of five exists, its ten triples decoded with four."""
    q, n = row["q"], row["points"]
    A = alphabet(C.CELL_BITS, C.DAC_BITS, q)
    inA = np.zeros(q, dtype=bool)
    inA[A] = True
    dec = Decoders(n, q, pow(int(z[1]), -1, q))
    rng = np.random.default_rng([C.CONTROL_SEED, q, n])
    three = four = 0
    for start in range(0, C.CONTROL_TRIPLES, 20_000):
        size = min(20_000, C.CONTROL_TRIPLES - start)
        e = np.zeros((n, size), dtype=np.int64)
        pos = np.argsort(rng.random((size, n)), axis=1)[:, :3]
        for k in range(3):
            e[pos[:, k], np.arange(size)] = rng.choice(A, size)
        o3 = outcomes(e, *dec.decide(dec.syndromes(e, 3)), q)
        o4 = outcomes(e, *dec.decide(dec.syndromes(e, 4), "peterson", None, inA), q)
        three += int(((o3 == 3) | (o3 == 4)).sum())
        four += int(((o4 == 3) | (o4 == 4)).sum())
    # a triple is repaired wrongly by four references when it lies in a pattern of five, which holds ten;
    # a triple lies in at most one pattern
    four_share = 10 * row["patterns_of_five"] / (math.comb(n, 3) * row["alphabet"] ** 3)
    out = {"check": row["check"], "q": q, "points": n, "random_triples": C.CONTROL_TRIPLES, "three_references_wrong": three,
           "expected": f"{C.CONTROL_TRIPLES * float(row['share']):.2f}", "four_references_wrong": four,
           "four_references_expected": f"{C.CONTROL_TRIPLES * four_share:.2f}", "built_triples": 0, "built_wrong": 0}
    if row["patterns_of_five"]:
        at = [int(v) for v in row["at_coordinates"].split()]
        zz = [int(v) for v in z]
        m = [pow(math.prod((zz[a] - zz[b]) % q for b in at if b != a), -1, q) for a in at]
        c = next(c for c in range(1, q) if all(inA[c * v % q] for v in m))
        sets = list(itertools.combinations(range(5), 3))
        e = np.zeros((n, len(sets)), dtype=np.int64)
        for col, t in enumerate(sets):
            for i in t:
                e[at[i], col] = m[i] * c % q
        got = outcomes(e, *dec.decide(dec.syndromes(e, 4), "peterson", None, inA), q)
        out.update(built_triples=len(sets), built_wrong=int((got == 4).sum()))
    return out


# ------------------------------------------------------------------ small arrays of E25
def risky(miss):
    """Cases and times of E25 with a mean K of 30 or less and outputs of three or more wrong coefficients."""
    out = {}
    for r in miss:
        if r["mean_K"] not in ("", "nan") and float(r["mean_K"]) <= C.MEAN_K and int(r["three_or_more_wrong"]):
            out.setdefault((r["part"], r["calibration"], r["device"], int(r["rows"])), []).append(list(D.TIMES_S).index(r["time"]))
    return out


def e25_case(args):
    """Outputs of three or more wrong coefficients of one case of E25 at the times given, and their wrong repairs.

    `first` is 0 for the instances of E25 (same seeds) and above for new instances (part tag 3). Two
    baselines decode surrogates of every such output: its values at coordinates drawn at random
    (positions), and values drawn for its own coordinates from the law of the values of that row in
    the same case and time (rows); each SURROGATES times.
    """
    part, how, name, rows, times, first, instances, batch = args
    bits, q = D.B_CELL_BITS, D.Q
    model = TraceModel(stage_matrix(rows, q, OMEGA, D.N), q, bits, 1)
    inA = np.zeros(q, dtype=bool)
    inA[alphabet(bits, 1, q)] = True
    chk, cal = Checker(rows, q, pow(OMEGA, D.N // rows, q)), calibration(name, bits)
    tag = [D.SEED, D.MODELS.index(name), bits, rows, "ABC".index(part) if first == 0 else 3]
    keep = {j: [] for j in times}                                     # errors of the outputs with three or more
    law = {j: np.zeros((rows, q), dtype=np.int64) for j in times}     # values by row
    events = {j: 0 for j in times}
    for k in range(first, first + instances):
        rng = np.random.default_rng(tag + [k])
        dev = deviations(model, name, bits, cal, rng, how, np.random.default_rng(tag + [k, 7]))
        for j in range(len(TIMES)):
            for start in range(0, batch, 512):
                size = min(512, batch - start)
                x = rng.integers(0, q, (rows, size))                   # drawn at every time, as in E25
                if j not in keep:
                    continue
                ev = model.run(dev[j], x)
                e = model.output_error(ev, size)
                events[j] += len(ev[0])
                for i in range(rows):
                    law[j][i] += np.bincount(e[i][e[i] != 0], minlength=q)
                keep[j].append(e[:, np.count_nonzero(e, axis=0) >= 3].astype(np.int16))
    rng = np.random.default_rng([C.SURROGATE_SEED, D.MODELS.index(name), rows, first] + times)
    out = []
    for j in times:
        e = np.concatenate(keep[j], axis=1) if keep[j] else np.zeros((rows, 0), dtype=np.int16)
        w = np.count_nonzero(e, axis=0)
        cls = np.where(w == 3, np.where((inA[e] | (e == 0)).all(axis=0), 0, 1), np.where(w == 4, 2, 3))
        cdf = np.cumsum(law[j], axis=1) / np.maximum(law[j].sum(axis=1, keepdims=True), 1)
        real, moved, drawn = np.zeros(4), np.zeros(4), np.zeros(4)
        for start in range(0, e.shape[1], 100_000):
            part_e, c = e[:, start:start + 100_000].astype(np.int64), cls[start:start + 100_000]
            wrong = lambda x: judge(x, *chk.decide(chk.syndromes(x)), q) == OUTCOME.index("wrong_repair")  # noqa: E731
            real += np.bincount(c, weights=wrong(part_e), minlength=4)
            nz = part_e != 0
            for _ in range(C.SURROGATES):
                perm = np.argsort(rng.random(part_e.shape), axis=0)    # each output to its own random coordinates
                moved += np.bincount(c, weights=wrong(np.take_along_axis(part_e, perm, axis=0)), minlength=4)
                d = np.zeros_like(part_e)
                for i in range(rows):
                    m = nz[i]
                    d[i, m] = np.minimum(np.searchsorted(cdf[i], rng.random(m.sum()), side="right"), q - 1)
                drawn += np.bincount(c, weights=wrong(d), minlength=4)
        out.append({"part": part, "calibration": how, "device": name, "rows": rows, "time": list(D.TIMES_S)[j],
                    "instances": f"{first} to {first + instances - 1}", "mean_K": f"{events[j] / (instances * batch):.4g}",
                    **{f"outputs_{c}": int((cls == i).sum()) for i, c in enumerate(CLASSES)},
                    **{f"wrong_{c}": int(real[i]) for i, c in enumerate(CLASSES)},
                    "expected_positions": f"{moved.sum() / C.SURROGATES:.3f}", "expected_rows": f"{drawn.sum() / C.SURROGATES:.3f}",
                    "expected_triples_exact": "",
                    "expected_uniform": f"{sum(uniform(rows, q, i) * (cls == i).sum() for i in range(4)):.4f}",
                    **{f"positions_{c}": moved[i] / C.SURROGATES for i, c in enumerate(CLASSES)},
                    **{f"rows_{c}": drawn[i] / C.SURROGATES for i, c in enumerate(CLASSES)}})
    return out


CLASSES = ("three_in_A", "three_other", "four", "five_or_more")


def uniform(n, q, cls):
    """Chance that three references repair wrongly an output of the class with errors of any values:
    (n - 3)/(q - 1)^2 for three wrong coefficients (E0.1), n (q - 1)/q^3 for four or more (uniform syndromes)."""
    return (n - 3) / (q - 1) ** 2 if cls < 2 else n * (q - 1) / q ** 3


def at_least(k, mean):
    """Chance of k or more events for a Poisson count of this mean."""
    return 1.0 - sum(math.exp(-mean) * mean ** i / math.factorial(i) for i in range(k)) if mean > 0 else float(k == 0)


def summary(rows, share):
    """Totals by array size and over all sizes, for the instances of E25, the new ones and both together,
    from the exact values of every case and time (not from the rounded columns), with the expectations
    by class: errors of any values (uniform), the two baselines, and the exact share for triples in A."""
    q, out = C.Q, []
    groups = (("E25", lambda r: r["instances"].startswith("0 ")), ("new", lambda r: not r["instances"].startswith("0 ")),
              ("together", lambda r: True))
    sizes = sorted({r["rows"] for r in rows})
    for which, pick in groups:
        for n in sizes + ["all"]:
            sel = [r for r in rows if pick(r) and (n == "all" or r["rows"] == n)]
            if not sel:
                continue
            s = lambda k: sum(r[k] for r in sel)  # noqa: E731
            wrong = int(sum(s(f"wrong_{c}") for c in CLASSES))
            outputs = int(sum(s(f"outputs_{c}") for c in CLASSES))
            uni = {c: sum(r[f"outputs_{c}"] * uniform(r["rows"], q, i) for r in sel) for i, c in enumerate(CLASSES)}
            pos = {c: s(f"positions_{c}") for c in CLASSES}
            law = {c: s(f"rows_{c}") for c in CLASSES}
            exact = sum(r["outputs_three_in_A"] * share[r["rows"]] for r in sel)
            other = [c for c in CLASSES if c != "three_in_A"]
            wrong_other = int(sum(s(f"wrong_{c}") for c in other))
            out.append({"instances": which, "rows": f"{sizes[0]} to {sizes[-1]}" if n == "all" else n,
                        "cases_and_times": len(sel), "outputs": outputs, **{f"outputs_{c}": int(s(f"outputs_{c}")) for c in CLASSES},
                        "wrong_repairs": wrong, **{f"wrong_{c}": int(s(f"wrong_{c}")) for c in CLASSES},
                        "expected_uniform": f"{sum(uni.values()):.2f}", "expected_positions": f"{sum(pos.values()):.2f}",
                        "expected_rows": f"{sum(law.values()):.2f}",
                        "chance_uniform": f"{at_least(wrong, sum(uni.values())):.3g}",
                        "chance_positions": f"{at_least(wrong, sum(pos.values())):.3g}",
                        "chance_rows": f"{at_least(wrong, sum(law.values())):.3g}",
                        "three_in_A_expected_uniform": f"{uni['three_in_A']:.2f}",
                        "three_in_A_expected_exact": f"{exact:.2f}",
                        "three_in_A_expected_positions": f"{pos['three_in_A']:.2f}",
                        "three_in_A_expected_rows": f"{law['three_in_A']:.2f}",
                        "chance_three_in_A_exact": f"{at_least(int(s('wrong_three_in_A')), exact):.3g}",
                        "other_classes_wrong": wrong_other,
                        "other_classes_expected_uniform": f"{sum(uni[c] for c in other):.2f}",
                        "other_classes_expected_positions": f"{sum(pos[c] for c in other):.2f}",
                        "other_classes_expected_rows": f"{sum(law[c] for c in other):.2f}",
                        "chance_other_classes_uniform": f"{at_least(wrong_other, sum(uni[c] for c in other)):.3g}",
                        "chance_other_classes_positions": f"{at_least(wrong_other, sum(pos[c] for c in other)):.3g}",
                        "chance_other_classes_rows": f"{at_least(wrong_other, sum(law[c] for c in other)):.3g}"})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E27.1", "_smoke" if a.smoke else "")
    log = runs.get_logger("E27.1", stamp)
    log.info(f"E27.1 run {stamp}: exact counts for the transforms of the standards, smaller arrays and other moduli")
    every = cases()
    with ProcessPoolExecutor(2) as ex:
        counts = []
        for k, r in enumerate(ex.map(count, every), 1):
            counts.append(r)
            log.info(f"counted {k} of {len(every)}: {r['check']}")
        left_out = [r for r in counts if "alphabet" not in r]
        counts = [r for r in counts if "alphabet" in r]
        report.table(run_dir, "counts", counts, log)
        for r in left_out:
            log.info(f"left out, the order of 2 up to sign is not above twice the span: {r['check']}")
        plain = {c[1]: c[3] for c in every if c[4] is None and c[5] is None}
        checked = [control(r, plain[r["check"]]) for r in counts if r["check"] in plain]
        report.table(run_dir, "control", checked, log)
        exhaustive = {n: every_triple(n) for n in C.EXHAUSTIVE}
        log.info("every triple decoded: " + ", ".join(f"{n} points {v}" for n, v in exhaustive.items()))
        with open(report.latest("E25") / "miss.csv", encoding="utf-8") as f:
            todo = risky(list(csv.DictReader(f)))
        jobs = []
        for (part, how, name, n), times in sorted(todo.items()):
            if n not in C.E25_ROWS:
                continue
            inst, batch = (D.B_INSTANCES, D.B_BATCH) if part == "B" else (D.C_INSTANCES, D.C_BATCH)
            jobs.append((part, how, name, n, times, 0, inst, batch))
            jobs.append((part, how, name, n, times, inst, C.NEW_FACTOR * inst, batch))
        jobs.sort(key=lambda a: -a[3] * a[6] * a[7] * len(a[4]))
        rows = []
        for k, r in enumerate(ex.map(e25_case, jobs), 1):
            rows += r
            log.info(f"cases of E25 done: {k} of {len(jobs)}")
    # exact shares of triples with values in A taken as one error, from the counts
    share = {r["points"]: r["triples_taken_as_one"] / (math.comb(r["points"], 3) * r["alphabet"] ** 3)
             for r in counts if r["group"] == "array"}
    for r in rows:
        r["expected_triples_exact"] = f"{r['outputs_three_in_A'] * share[r['rows']]:.4f}"
    rows.sort(key=lambda r: (not r["instances"].startswith("0 "), r["part"], r["calibration"], r["device"], r["rows"],
                             list(D.TIMES_S).index(r["time"])))
    total = summary(rows, share)
    rows = [{k: (f"{v:.3f}" if k.startswith(("positions_", "rows_")) else v) for k, v in r.items()} for r in rows]
    report.table(run_dir, "small_arrays", rows, log)
    report.table(run_dir, "small_arrays_total", total, log)
    e25 = np.load(report.latest("E25") / "records" / "cases.npz")
    same = all(sum(r[f"wrong_{c}"] for c in CLASSES) == int(e25[f"{r['part']}_{r['device']}_{D.B_CELL_BITS}b_{r['rows']}_"
               f"{D.CALIBRATIONS.index(r['calibration'])}__outcome"][:, list(D.TIMES_S).index(r["time"]),
               OUTCOME.index("wrong_repair")].sum()) for r in rows if r["instances"].startswith("0 "))
    log.info(f"wrong repairs at the instances of E25 equal its records (run {report.latest('E25').name}): {same}")
    with open(report.latest("E0.1") / "limits.csv", encoding="utf-8") as f:
        e01 = {r["transforms"]: (int(r["taken_as_single"]), int(r["silent"])) for r in csv.DictReader(f)}
    mine = {r["check"]: (r["triples_taken_as_one"], r["silent_quadruples"]) for r in counts}
    names = {"cyclic, negacyclic": "cyclic and negacyclic", "cyclic, inverse": "cyclic and negacyclic"}
    gates = {"G1_three_references_equal_E0_1": all(mine[names.get(k, k)] == v for k, v in e01.items()),
             "G2_no_pattern_of_five_for_the_standards": all(r["patterns_of_five"] == 0 for r in counts
                                                            if r["group"] in ("transform", "array")),
             "G3_control": all(r["four_references_wrong"] == 0 for r in checked if not r["built_triples"])
             and all(r["built_wrong"] == r["built_triples"] for r in checked),
             "G4_every_triple_decoded": all(exhaustive[n] == next(r["triples_taken_as_one"] for r in counts
                                                                   if r["check"] == f"stage of {n} points") for n in exhaustive),
             "G5_wrong_repairs_equal_E25": same}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / "E27_1_config.py", HERE / "E27_1_exact_counts.py", HERE.parent / "E25" / "E25_config.py",
             HERE.parent / "E25" / "E25_measured_devices.py"] + sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
