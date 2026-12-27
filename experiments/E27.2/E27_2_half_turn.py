"""E27.2: what does the check with four references give up, and what does it stop, without the pairs of equal values
half a turn apart?

Rule 5 of E27 repairs two errors whose values lie in A. E31 counted that it takes some outputs of an
input line that is dead in one slice for such a pair: the line of an even input adds the same numbers
to outputs i and i + n/2, so its errors repeat after half a turn, s1 = s3 = 0, and a pair of equal
values half a turn apart has the same two zeros. Rule 7 is rule 5 without these pairs. Here I count what
that costs and what it stops: exactly, over every pair of errors and every failure of one input line,
for the transforms of the lattice standards, their inverses and the stages of E29; in the 6 291 456
transforms of E21.1 and E27 and those of E28; in the whole transform in stages with the fitted devices
of E29; and in the circuits of E26 and E26.2, where the rule changes one state.

Usage:  python experiments/E27.2/E27_2_half_turn.py [--smoke] [--resume RUN]
Needs Icarus Verilog, yosys and OpenSTA, with the library files named in synth/README.md, and
results/E28/20261226_0046/records/transforms.npz from the releases of this repository.
"""
import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)] + [str(HERE.parent / d) for d in ("E25", "E27", "E29")]
import E27_2_circuit as circuit  # noqa: E402
import E27_2_config as C  # noqa: E402
import E27_2_exact as X  # noqa: E402
import E27_config as P  # noqa: E402
import E29_config as S  # noqa: E402
from E25_config import TIMES_S  # noqa: E402
from E25_measured_devices import TIMES, calibration, deviations  # noqa: E402
from E29_staged_system import plan  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.decoders import CORRECTED, REJECTED, Decoders, outcomes  # noqa: E402
from pcm_ntt.half_turn import without_half_turn  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import ntt_matrix, stage_matrix  # noqa: E402

ROOT = runs.ROOT
OUTCOME = ("correct_output", "repaired", "rejected", "silent", "wrong_repair", "false_alarm")      # decoders.outcomes


def read_csv(path):
    with open(ROOT / path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save(path, **arrays):
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **arrays)
    tmp.rename(path)


def values_in_A(bits, q):
    inA = np.zeros(q, dtype=bool)
    inA[alphabet(bits, 1, q)] = True
    return inA


# ------------------------------------------------------------------ the exact counts
def exact(run_dir, log):
    """The pairs that rule 7 gives up and every failure of one input line, for every check."""
    path = run_dir / "partial" / "exact.json"
    if not path.exists():
        given, lines, vectors, collapse = [], [], {}, True
        for ck in X.checks():
            collapse &= ck.collapses()
            if C.SMOKE and ck.q > 1 << 16:
                continue
            given.append(X.pairs(ck))
            keep = {f"{C.N}": "cyclic", "16": "stage of 16 points, 1-bit cells"}.get(f"{ck.n}") == ck.name
            rows, seen = X.failed_lines(ck, C.LINE_VECTORS if keep else 0)
            lines += rows
            if keep:
                vectors[f"{ck.n}"] = seen.T.tolist()
            log.info(f"exact counts done: {ck.name}")
        path.write_text(json.dumps({"given": given, "lines": lines, "vectors": vectors, "collapse": collapse}))
    done = json.loads(path.read_text())
    report.table(run_dir, "pairs_given_up", done["given"], log)
    report.table(run_dir, "input_lines", done["lines"], log)
    return done


def against_e31(lines):
    """R1: the counts of E31 for the two arrays it has."""
    names = {"256 rows, 2-bit cells": "cyclic", "16 rows, 1-bit cells": "stage of 16 points, 1-bit cells"}
    keys = {"failures": "failures", **{f"missed_by_{r}": f"missed_by_{r}" for r in range(4)}, "three_silent": "three_silent",
            "three_wrong_repair": "three_wrong_repair", "four_silent": "four_silent", "four_wrong_repair": "rule_5_wrong_repair",
            "four_wrong_repair_values": "rule_5_wrong_repair_values", "four_no_half_turn_wrong_repair": "rule_7_wrong_repair",
            "four_no_half_turn_wrong_repair_values": "rule_7_wrong_repair_values"}
    mine = {(r["check"], r["input_line"].replace("an output", "a row")): r for r in lines}
    theirs = read_csv(f"{C.E31_RUN}/input_lines.csv")
    return len(theirs) == 10 and all(int(r[k]) == mine[names[r["array"]], r["input_line"]][m] for r in theirs
                                     for k, m in keys.items())


# ------------------------------------------------------------------ the transforms of E21.1 and E27, and of E28
def one_instance(args):
    """The transforms of E27, instance k: its instances, inputs and times."""
    k, out = args
    path = Path(out) / f"transforms_{k:03d}.npz"
    if path.exists():
        return
    model, dec = TraceModel(ntt_matrix(C.N, C.Q, C.OMEGA), C.Q, P.CELL_BITS, P.DAC_BITS), Decoders(C.N, C.Q, C.OMEGA)
    inA, nu, rec = values_in_A(P.CELL_BITS, C.Q), model.instance(P.FIRST_SEED + k), {}
    for j, tau in enumerate(P.TAUS):
        x = np.random.default_rng([P.INPUT_SEED, k, j]).integers(0, C.Q, (C.N, P.BATCH))
        e = model.output_error(model.run(model.residuals(nu, float(tau)), x), P.BATCH)
        s = dec.syndromes(e, 4)
        five = dec.decide(s, "peterson", None, inA)
        seven = without_half_turn(s, *five)
        got = {"tau": np.full(P.BATCH, tau), "weight": np.count_nonzero(e, axis=0), "outcome_5": outcomes(e, *five, C.Q),
               "outcome_7": outcomes(e, *seven, C.Q), "pair": five[1][1] >= 0}
        for key, v in got.items():
            rec.setdefault(key, []).append(v)
    save(path, **{key: np.concatenate(v).astype(bool if key == "pair" else np.int16) for key, v in rec.items()})


def row_of(source, case, tau, weight, five, seven, pair, given_up):
    """One line of transforms.csv; given_up: the share of the pairs with values in A that rule 7 gives up."""
    wrong = weight > 0
    o = {f"rule_{n}_{OUTCOME[j]}": int((v[wrong] == j).sum()) for n, v in ((5, five), (7, seven)) for j in (1, 2, 3, 4)}
    repaired = int((pair & (five == 1)).sum())
    return {"source": source, "transform": case, "tau": tau, "outputs": len(weight), "wrong": int(wrong.sum()), **o,
            "false_alarms": int(((five == 5) | (seven == 5)).sum()), "pairs_repaired_by_rule_5": repaired,
            "of_these_rejected_by_rule_7": int((pair & (five == 1) & (seven == 2)).sum()),
            "expected_for_even_places_and_values": f"{repaired * given_up:.3g}",
            "share_repaired_rule_5": f"{o['rule_5_repaired'] / max(wrong.sum(), 1):.6f}",
            "share_repaired_rule_7": f"{o['rule_7_repaired'] / max(wrong.sum(), 1):.6f}"}


def transforms(part, given, count, log):
    """The transforms of E27 again with both rules, and the records of E28, which hold the four syndromes."""
    share = {r["check"]: r["given_up"] / r["pairs_with_values_in_A"] for r in given}
    rec = {}
    for k in range(count):
        with np.load(part / f"transforms_{k:03d}.npz") as z:
            for key in z.files:
                rec.setdefault(key, []).append(z[key])
    rec = {key: np.concatenate(v) for key, v in rec.items()}
    rows = []
    for t in [*P.TAUS, "all"]:
        m = rec["tau"] == t if t != "all" else np.ones(len(rec["tau"]), dtype=bool)
        rows.append(row_of("E27", "7681, uniform", t, rec["weight"][m], rec["outcome_5"][m], rec["outcome_7"][m], rec["pair"][m],
                           share["cyclic"]))
    log.info("transforms of E27 counted")
    names = {"7681": "cyclic", "ML-KEM": "ML-KEM, each half", "ML-DSA": "ML-DSA"}
    with np.load(ROOT / C.E28_RUN / "records" / "transforms.npz") as z:
        for case in dict.fromkeys(name.rsplit("|", 1)[0] for name in z.files):
            get = lambda key: z[f"{case}|{key}"]  # noqa: E731
            five, s1, s3, s0, s2 = (get(key) for key in (f"outcome_{C.RULE_5_OF_E28}", "s1", "s3", "s0", "s2"))
            taken = np.isin(five, (1, 4))
            # rule 5 took a pair where the four syndromes are not those of one error
            q = {"7681": C.Q, "ML-KEM": C.ML_KEM, "ML-DSA": C.ML_DSA}[case.split("|")[0]]
            s = [v.astype(np.int64) for v in (s0, s1, s2, s3)]
            pair = taken & ((s[0] * s[2] - s[1] * s[1]) % q != 0)
            seven = np.where(taken & (s1 == 0) & (s3 == 0), 2, five)
            rows.append(row_of("E28", ", ".join(case.split("|")), "all", get("weight"), five, seven, pair,
                               share.get(names[case.split("|")[0]], 0.0)))
    return rows


def against_e27(rows, count):
    """R2: the outcomes of rule 5 are those of E27 at every time (by_time.csv), in a run with all its instances."""
    theirs = {r["tau"]: r for r in read_csv(f"{C.E27_RUN}/by_time.csv") if r["rule"] == C.RULE_5}
    mine = [r for r in rows if r["source"] == "E27" and r["tau"] != "all"]
    return count == P.INSTANCES and all(
        [r["wrong"], r["rule_5_repaired"], r["rule_5_rejected"], r["rule_5_wrong_repair"] + r["rule_5_silent"]] ==
        [int(theirs[str(r["tau"])][k]) for k in ("wrong_outputs", "repaired", "rejected", "accepted_wrong")] for r in mine)


# ------------------------------------------------------------------ the transform in stages
def one_system(args):
    """One instance of E29 with four references (its arrays and inputs): what rule 5 and rule 7 do with every
    sub-transform. Rule 5 repairs or recomputes on the way; the same errors go to rule 7."""
    name, how, r, k, out = args
    path = Path(out) / f"staged_{name}_{S.CALIBRATIONS.index(how)}_{r}_{k:03d}.npz"
    if path.exists():
        return
    q, B = S.Q, S.BATCH
    F = stage_matrix(r, q, C.OMEGA, S.N)
    model, dec, inA = TraceModel(F, q, S.CELL_BITS, 1), Decoders(r, q, pow(C.OMEGA, S.N // r, q)), values_in_A(S.CELL_BITS, q)
    rev, stages = plan(r)
    tw = np.array([pow(C.OMEGA, e, q) for e in range(S.N)], dtype=np.int64)
    tag = [S.SEED, S.DEVICES.index(name), S.CALIBRATIONS.index(how), r, k]
    cal = calibration(name, S.CELL_BITS)
    arrays = [deviations(model, name, S.CELL_BITS, cal, np.random.default_rng(tag + [s]), how,
                         np.random.default_rng(tag + [s, 7])) for s in range(len(stages))]
    W = ntt_matrix(S.N, q, C.OMEGA)
    rec = {key: np.zeros((len(TIMES), 6), dtype=np.int64) for key in ("rule_5", "rule_7")}
    rec.update({key: np.zeros(len(TIMES), dtype=np.int64) for key in ("pairs", "wrong_transforms", "again_5", "again_7")})
    for j in range(len(TIMES)):
        x = np.random.default_rng([S.INPUT_SEED, *tag, j]).integers(0, q, (S.N, B))
        v, again = x[rev], np.zeros((2, B), dtype=bool)
        for st, (idx, e_tw) in enumerate(stages):
            cols = (v[idx] * tw[e_tw][:, :, None] % q).reshape(r, -1)
            e = model.output_error(model.run(arrays[st][j], cols), cols.shape[1])
            s = dec.syndromes(e, 4)
            five = dec.decide(s, "peterson", None, inA)
            seven = without_half_turn(s, *five)
            for n, (key, found) in enumerate((("rule_5", five), ("rule_7", seven))):
                rec[key][j] += np.bincount(outcomes(e, *found, q), minlength=6)
                again[n] |= (found[0] == REJECTED).reshape(-1, B).any(axis=0)
            rec["pairs"][j] += int((five[1][1] >= 0).sum())
            verdict, where, value = five
            fixed, c = (F @ cols + e) % q, np.nonzero(verdict == CORRECTED)[0]
            for t in range(2):
                m = c[where[t, c] >= 0]
                fixed[where[t, m], m] = (fixed[where[t, m], m] - value[t, m]) % q
            fixed[:, verdict == REJECTED] = F @ cols[:, verdict == REJECTED] % q
            v = v.copy()
            v[idx] = fixed.reshape(r, -1, B)
        rec["wrong_transforms"][j] = int((v != W @ x % q).any(axis=0).sum())
        rec["again_5"][j], rec["again_7"][j] = again.sum(axis=1)
    save(path, **rec)


def staged(part, count):
    rows = []
    for r in S.RADICES:
        for name in S.DEVICES:
            for how in S.CALIBRATIONS:
                z = [np.load(part / f"staged_{name}_{S.CALIBRATIONS.index(how)}_{r}_{k:03d}.npz") for k in range(count)]
                a = {key: sum(y[key] for y in z) for key in z[0].files}
                M = count * S.BATCH
                for j, t in enumerate(TIMES_S):
                    five, seven = a["rule_5"][j], a["rule_7"][j]
                    rows.append({"radix": r, "device": name, "calibration": how, "time": t, "transforms": M,
                                 "sub_transforms": int(five.sum()), "wrong": int(five[1:5].sum()),
                                 **{f"rule_{n}_{OUTCOME[i]}": int(v[i]) for n, v in ((5, five), (7, seven)) for i in (1, 2, 3, 4)},
                                 "false_alarms": int(five[5] + seven[5]), "pairs_taken_by_rule_5": int(a["pairs"][j]),
                                 "of_these_rejected_by_rule_7": int(seven[2] - five[2]),
                                 "transforms_with_a_recomputation_rule_5": f"{a['again_5'][j] / M:.4f}",
                                 "transforms_with_a_recomputation_rule_7": f"{a['again_7'][j] / M:.4f}",
                                 "wrong_transforms": int(a["wrong_transforms"][j])})
    return rows


def against_e29(rows, count):
    """R3: rule 5 does with the sub-transforms what E29 has for four references."""
    theirs = {tuple(r[k] for k in ("radix", "device", "calibration", "time")): r for r in read_csv(f"{C.E29_RUN}/system.csv")
              if r["scheme"] == S.SCHEMES[4]}
    ok = count == S.INSTANCES and len(theirs) == len(rows)
    for r in rows if ok else []:
        t, M = theirs[str(r["radix"]), r["device"], r["calibration"], str(r["time"])], r["transforms"]
        ok &= all(f"{r[f'rule_5_{mine}'] / M:.4g}" == t[f"{their}_per_transform"] for mine, their in
                  (("repaired", "repaired"), ("rejected", "recomputed"), ("silent", "silent"), ("wrong_repair", "wrong_repair")))
        ok &= r["transforms_with_a_recomputation_rule_5"] == t["transforms_recomputed_share"]
        ok &= r["wrong_transforms"] == int(t["wrong_transforms"])
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for key, v in C.SMOKE_SIZES.items():
            setattr(C, key, v)
    run_dir, stamp = runs.new_run("E27.2", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E27.2", stamp)
    log.info(f"E27.2 run {stamp}{' resumed' if a.resume else ''}: rule 5 without the pairs of equal values half a turn apart")
    part = run_dir / "partial"
    for d in ("partial", "rtl", "records"):
        (run_dir / d).mkdir(exist_ok=True)
    counts = exact(run_dir, log)
    n27, n29 = C.INSTANCES or P.INSTANCES, C.STAGED_INSTANCES or S.INSTANCES
    systems = [(name, how, r, k, str(part)) for r in S.RADICES for name in S.DEVICES for how in S.CALIBRATIONS
               for k in range(n29)]
    with ProcessPoolExecutor(2) as ex:
        for work, jobs in ((one_instance, [(k, str(part)) for k in range(n27)]), (one_system, systems)):
            for n, _ in enumerate(ex.map(work, jobs), 1):
                if n % 32 == 0 or n == len(jobs):
                    log.info(f"{'transforms of E27' if work is one_instance else 'systems of E29'}: {n} of {len(jobs)}")
    rows, stages = transforms(part, counts["given"], n27, log), staged(part, n29)
    report.table(run_dir, "transforms", rows, log)
    report.table(run_dir, "staged", stages, log)
    np.savez_compressed(run_dir / "records" / "instances.npz", **{
        f"{f.stem}__{key}": v for f in sorted(part.glob("*.npz")) for key, v in np.load(f).items()})
    gates, files = circuit.run(run_dir, counts["vectors"], stages, log)
    dead = [r for r in counts["lines"] if r["input_line"].startswith("dead")]
    constant = [r for r in counts["given"] if r["check"].split(", ")[-1] != "inverse" or r["check"] == "cyclic, inverse"]
    gates = {"G1_rule_7_gives_up_the_equal_values_half_a_turn_apart_and_nothing_else":
             all(r["given_up"] == r["of_equal_values"] == r["with_opposite_locators"] == r["points"] // 2 * r["values_of_A"]
                 for r in constant) and all(r["given_up"] == 0 for r in counts["given"] if r not in constant),
             "G2_rule_7_repairs_no_line_that_is_dead_in_some_slices": all(r["rule_7_wrong_repair"] == 0 for r in dead),
             "G3_no_wrong_product_delivered_and_no_false_alarm": all(
                 r[f"rule_{n}_{k}"] == 0 for r in stages + rows for n in (5, 7) for k in ("silent", "wrong_repair"))
             and all(r["false_alarms"] == 0 for r in stages + rows) and all(r["wrong_transforms"] == 0 for r in stages),
             **gates,
             "R0_every_reference_collapses": counts["collapse"], "R1_the_counts_of_E31": against_e31(counts["lines"]),
             "R2_rule_5_as_in_E27": against_e27(rows, n27), "R3_rule_5_as_in_E29": against_e29(stages, n29)}
    for key, v in gates.items():
        log.info(f"{key}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E27_2_config.py", "E27_2_exact.py", "E27_2_half_turn.py", "E27_2_circuit.py")] + files
    files += [HERE.parent / d / f for d, f in (
        ("E25", "E25_config.py"), ("E25", "E25_measured_devices.py"), ("E27", "E27_config.py"), ("E29", "E29_config.py"),
        ("E29", "E29_staged_system.py"))]
    files += sorted((ROOT / "src" / "pcm_ntt").glob("*.py"))
    files += [ROOT / f for f in (f"{C.E31_RUN}/input_lines.csv", f"{C.E27_RUN}/by_time.csv", f"{C.E29_RUN}/system.csv",
                                 f"{C.E28_RUN}/records/transforms.npz")]
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and not k.startswith("SMOKE")}, files,
                     {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
