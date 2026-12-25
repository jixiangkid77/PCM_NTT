"""E27: what the alphabet does for correction, with three and with four references.

The values of the errors are known in advance: a coefficient hit by one event changes by a
value of A. A decoder can therefore refuse a correction whose value lies outside A, and with
three references it can look for two errors with values in A, which no decoder can do for
errors of any value. A fourth reference corrects two errors of any value. The decoders are
compared on the transforms of E21.1 (same instances, inputs and times); the decoder of two
errors with values in A is checked on every such pair with three references, and with four
on every set of five coordinates.

Usage:  python experiments/E27/E27_alphabet_decoding.py [--smoke] [--resume RUN]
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
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E27_config as C  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.decoders import Decoders, outcomes  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

OMEGA = find_nth_root_of_unity(C.N, C.Q)
OUTCOME = ("correct_output", "repaired", "rejected", "silent", "wrong_repair", "false_alarm")


def tables():
    A = alphabet(C.CELL_BITS, C.DAC_BITS, C.Q)
    inA = np.zeros(C.Q, dtype=bool)
    inA[A] = True
    inAA = inA.copy()
    inAA[np.unique((A[:, None] + A[None, :]) % C.Q)] = True
    return A, inA, inAA


def rules():
    """name: (references, decision of two errors, test of a single value, test of two values)."""
    A, inA, inAA = tables()
    return {"3 references, one error": (3, None, None, None),
            "3 references, one error in A or A + A": (3, None, inAA, None),
            "3 references, two errors in A": (3, "alphabet", None, inA),
            "4 references, one error": (4, None, None, None),
            "4 references, two errors": (4, "peterson", None, None),
            "4 references, two errors in A": (4, "peterson", None, inA),
            "4 references, two errors in A or A + A": (4, "peterson", None, inAA)}


def names_of_rules():
    return list(rules())


def one_instance(args):
    k, taus, batch, out = args
    path = Path(out) / f"instance_{k:03d}.npz"
    if path.exists():
        return
    model = TraceModel(ntt_matrix(C.N, C.Q, OMEGA), C.Q, C.CELL_BITS, C.DAC_BITS)
    dec, R, (_, inA, _) = Decoders(C.N, C.Q, OMEGA), rules(), tables()
    nu, rec = model.instance(C.FIRST_SEED + k), {"tau": [], "weight": [], "instance": [], "in_A": [], "s0": []}
    for j, tau in enumerate(taus):
        x = np.random.default_rng([C.INPUT_SEED, k, j]).integers(0, C.Q, (C.N, batch))
        e = model.output_error(model.run(model.residuals(nu, float(tau)), x), batch)
        S = dec.syndromes(e, 4)
        rec["tau"].append(np.full(batch, tau))
        rec["instance"].append(np.full(batch, k))
        rec["weight"].append(np.count_nonzero(e, axis=0))
        rec["s0"].append(S[0])
        rec["in_A"].append(((e == 0) | inA[e % C.Q]).all(axis=0))      # every wrong value lies in A
        for n, (refs, two, one, pair) in enumerate(R.values()):
            v, w, val = dec.decide(S[:refs], two, allowed=one, allowed_two=pair)
            rec.setdefault(f"outcome_{n}", []).append(outcomes(e, v, w, val, C.Q))
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **{n: np.concatenate(a).astype(np.int16) for n, a in rec.items()})
    tmp.rename(path)


def transforms(run_dir, log):
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    jobs = [(k, C.TAUS, C.BATCH, str(part)) for k in range(C.INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(one_instance, jobs), 1):
            if n % 8 == 0 or n == len(jobs):
                log.info(f"instances done: {n} of {len(jobs)}")
    rec = {}
    for k in range(C.INSTANCES):
        with np.load(part / f"instance_{k:03d}.npz") as z:
            for n in z.files:
                rec.setdefault(n, []).append(z[n])
    rec = {n: np.concatenate(a) for n, a in rec.items()}
    (run_dir / "records").mkdir(exist_ok=True)
    np.savez_compressed(run_dir / "records" / "outcomes.npz", **rec)
    return rec


def pair_patterns(log):
    """Two errors with values in A at every pair of coordinates, decoded with three references.

    A pair (i, j, a, b) is ambiguous if another pair with values in A has the same three
    syndromes; their difference is a zero-syndrome pattern of four values of A at four
    coordinates. Such patterns are enumerated with coordinate 0 fixed (a cyclic shift of the
    coordinates multiplies the syndromes of reference r by a power of w): for coordinates
    0 < a < b < c, the null vector of the 3 x 4 system is unique up to a factor.
    """
    A, inA, _ = tables()
    q, z = C.Q, np.array([pow(OMEGA, (-i) % C.N, C.Q) for i in range(C.N)], dtype=np.int64)
    inv = np.zeros(q, dtype=np.int64)
    inv[1:] = [pow(v, q - 2, q) for v in range(1, q)]
    patterns = []
    for a in range(1, C.N - 2):
        b, c = np.triu_indices(C.N - 1 - a, 1)
        b, c = b + a + 1, c + a + 1
        Z = [np.full(len(b), z[0]), np.full(len(b), z[a]), z[b], z[c]]
        n = []
        for m in range(4):
            p = np.ones(len(b), dtype=np.int64)
            for o in range(4):
                if o != m:
                    p = p * ((Z[m] - Z[o]) % q) % q
            n.append(inv[p])
        for t in A:
            v = [t * n[m] % q * inv[n[0]] % q for m in range(4)]
            ok = inA[v[1]] & inA[v[2]] & inA[v[3]]
            for k in np.nonzero(ok)[0]:
                patterns.append((a, int(b[k]), int(c[k]), int(t), int(v[1][k]), int(v[2][k]), int(v[3][k])))
    # every pattern, shifted to all N positions, splits into two pairs in three ways
    ambiguous = set()
    for a, b, c, *v in patterns:
        for s in range(C.N):
            pos = [(0 + s) % C.N, (a + s) % C.N, (b + s) % C.N, (c + s) % C.N]
            val = v           # a shift by s multiplies syndrome r by z_s^r: zero stays zero
            for x, y in ((0, 1), (0, 2), (0, 3)):
                rest = [m for m in range(4) if m not in (x, y)]
                for side in ((x, y), tuple(rest)):
                    i, j = sorted((pos[side[0]], pos[side[1]]))
                    vi = val[side[0]] if pos[side[0]] == i else val[side[1]]
                    vj = val[side[1]] if pos[side[1]] == j else val[side[0]]
                    ambiguous.add((i, j, vi, vj))
    pairs = math.comb(C.N, 2) * len(A) ** 2
    log.info(f"zero-syndrome patterns of four values of A with coordinate 0: {len(patterns)}")
    # the decoder of rule 2 on every ambiguous pair and on a sample of the others
    dec, R = Decoders(C.N, C.Q, OMEGA), rules()
    refs, two, one, allowed = R["3 references, two errors in A"]
    amb = np.array(sorted(ambiguous), dtype=np.int64).reshape(-1, 4)
    rng = np.random.default_rng(C.PAIR_SEED)
    i = rng.integers(0, C.N, C.PAIR_SAMPLE)
    j = (i + rng.integers(1, C.N, C.PAIR_SAMPLE)) % C.N
    sample = np.stack([np.minimum(i, j), np.maximum(i, j), A[rng.integers(0, len(A), C.PAIR_SAMPLE)],
                       A[rng.integers(0, len(A), C.PAIR_SAMPLE)]], axis=1)
    known = {tuple(x) for x in amb.tolist()}
    sample = sample[[tuple(x) not in known for x in sample.tolist()]]
    found = {}
    for name, cases in (("ambiguous", amb), ("sample", sample)):
        found[name] = np.zeros(6, dtype=np.int64)
        for start in range(0, len(cases), 4096):                   # the search over j needs N values per case
            part = cases[start:start + 4096]
            e = np.zeros((C.N, len(part)), dtype=np.int64)
            e[part[:, 0], np.arange(len(part))] = part[:, 2]
            e[part[:, 1], np.arange(len(part))] = part[:, 3]
            v, w, val = dec.decide(dec.syndromes(e, refs), two, allowed=one, allowed_two=allowed)
            found[name] += np.bincount(outcomes(e, v, w, val, C.Q), minlength=6)
    amb_by_sum = np.bincount([(v[2] + v[3]) % q for v in ambiguous], minlength=q)
    # a pair can share its syndromes only with a pair at two other coordinates
    others = math.comb(C.N - 2, 2) * len(A) ** 2
    return [{"errors": "two, values in A", "patterns": pairs, "ambiguous": len(ambiguous),
             "share_ambiguous": f"{len(ambiguous) / pairs:.4e}",
             "expected_for_uniform_syndromes": f"{others / q ** 3:.4e}",
             "ambiguous_rejected": int(found["ambiguous"][2]), "sample": len(sample),
             "sample_repaired": int(found["sample"][1])}], patterns, amb_by_sum


def acceptable(amb_by_sum):
    """The corrections each rule accepts, per coordinate or pair of coordinates.

    For every rule: references R, whether it decodes pairs, the number of values allowed for
    one error and of value pairs allowed for two, and the same split by the value of s0 (one
    error: its value; two errors: the sum of the two). Rule 2 leaves out the ambiguous pairs,
    which it rejects.
    """
    A, inA, inAA = tables()
    q, pairs = C.Q, math.comb(C.N, 2)
    any_value = np.ones(q, dtype=bool)
    any_value[0] = False

    def by_sum(ok):
        v = np.nonzero(ok)[0]
        v = v[v > 0]
        return np.bincount(((v[:, None] + v[None, :]) % q).ravel(), minlength=q).astype(float)

    out = {}
    for name, (refs, two, one, pair) in rules().items():
        single = any_value if one is None else one & any_value
        if two is None:
            sums = np.zeros(q)
        elif pair is None:                         # any two nonzero values: q - 1 pairs sum to 0
            sums = np.full(q, q - 2.0)
            sums[0] = q - 1
        else:
            sums = by_sum(pair)
            if refs == 3:
                sums = sums - amb_by_sum / pairs
        out[name] = {"refs": refs, "two": two is not None, "single": single, "pair_by_sum": sums,
                     "values": int(single.sum()), "value_pairs": float(sums.sum())}
    return out


def chance(acc, rec):
    """Chance of each output to be accepted wrongly if its syndromes were uniform, and if only
    s0 were the output's own and the others uniform.

    An output with k wrong coefficients can share its syndromes only with a correction at c
    coordinates with k + c > R; if k + c = R + 1 the correction lies at other coordinates, so
    N - k coordinates for one error and C(N - k, 2) pairs for two.
    """
    N, q, R = C.N, C.Q, acc["refs"]
    k = rec["weight"].astype(np.int64)
    s0 = rec["s0"].astype(np.int64) % q
    one = np.where(k + 1 > R, np.where(k + 1 == R + 1, N - k, N), 0).astype(float)
    two = np.zeros(len(k))
    if acc["two"]:
        two = np.where(k + 2 > R, np.where(k + 2 == R + 1, (N - k) * (N - k - 1) / 2, N * (N - 1) / 2), 0)
    uniform = (one * acc["values"] + two * acc["value_pairs"]) / q ** R
    given = (one * acc["single"][s0] + two * acc["pair_by_sum"][s0]) / q ** (R - 1)
    return uniform, given


def given_s0_baseline():
    """Share of pairs with values in A expected to be ambiguous if s1 and s2 were uniform given s0.

    A pair with s0 = a + b = v can share its syndromes only with a pair at two other coordinates
    (three references give nonzero syndromes to every pattern of three or fewer coordinates);
    there are C(N - 2, 2) m_v of them with the same s0, m_v the pairs of values of A with sum v,
    and each has the same s1 and s2 with probability 1/q^2.
    """
    A, _, _ = tables()
    q = C.Q
    m = np.bincount(((A[:, None] + A[None, :]) % q).ravel(), minlength=q).astype(np.int64)
    return float(math.comb(C.N - 2, 2) * (m * m).sum() / m.sum() / q ** 2), int((m > 0).sum())


def five_patterns(log):
    """Five coordinates with four zero syndromes and every value in A, coordinate 0 fixed.

    The kernel of the 4 x 5 system is u_m = 1 / prod_{o != m} (z_m - z_o), unique up to a factor;
    values in A exist if every ratio u_m / u_0 is a power of 2 (A lies in the subgroup of 2, of
    order 3840, and -1 = 2^1920) and the exponents mod 1920 fit in an arc of 24, the exponent
    span of A. A cyclic shift multiplies syndrome r by z_s^r, so coordinate 0 can be fixed.
    """
    q, N = C.Q, C.N
    z = np.array([pow(OMEGA, (-i) % N, q) for i in range(N)], dtype=np.int64)
    inv = np.zeros(q, dtype=np.int64)
    inv[1:] = [pow(v, q - 2, q) for v in range(1, q)]
    log2 = np.full(q, -1, dtype=np.int64)
    v = 1
    for e in range(3840):
        log2[v] = e % 1920
        v = v * 2 % q
    assert v == 1 and log2[q - 1] == 0
    A, _, _ = tables()
    ea = np.sort(log2[A])
    span = int(1920 - np.diff(np.concatenate([ea, ea[:1] + 1920])).max())   # 24: A = +-2^0 .. +-2^24
    triples = np.array(list(itertools.combinations(range(N - 1), 3)), dtype=np.int64)
    in_group, fits, smallest = 0, 0, 1920
    for a in range(1, N - 3):
        mine = triples[triples[:, 2] < N - 1 - a] + a + 1          # a < b < c < d < N
        for start in range(0, len(mine), 1 << 19):
            rest = mine[start:start + (1 << 19)]
            Z = [np.full(len(rest), z[0]), np.full(len(rest), z[a]), z[rest[:, 0]], z[rest[:, 1]], z[rest[:, 2]]]
            u = []
            for m in range(5):
                p_ = np.ones(len(rest), dtype=np.int64)
                for o in range(5):
                    if o != m:
                        p_ = p_ * ((Z[m] - Z[o]) % q) % q
                u.append(inv[p_])
            e = np.stack([log2[u[m] * inv[u[0]] % q] for m in range(5)])
            ok = (e >= 0).all(axis=0)
            in_group += int(ok.sum())
            if ok.any():
                s = np.sort(e[:, ok], axis=0)
                gaps = np.diff(np.concatenate([s, s[:1] + 1920]), axis=0)
                arc = 1920 - gaps.max(axis=0)
                fits += int((arc <= span).sum())
                smallest = min(smallest, int(arc.min()))
    log.info(f"five coordinates with coordinate 0: {math.comb(N - 1, 4)}; ratios in the subgroup of 2: {in_group}; "
             f"values in A: {fits}; smallest arc of exponents {smallest} against {span}")
    return {"sets_with_coordinate_0": math.comb(N - 1, 4), "ratios_powers_of_2": in_group,
            "values_in_A": fits, "smallest_exponent_arc": smallest, "exponent_span_of_A": span}


def per_instance(rec, m, values):
    """Sums of `values` over the transforms selected by m, one per instance."""
    return np.bincount(rec["instance"][m], weights=values[m], minlength=C.INSTANCES)


def at_risk(name, acc, rec):
    """Outputs that a rule can accept wrongly; it decides the others exactly.

    Any R columns of the syndrome matrix are independent, so an output with k wrong
    coefficients cannot share the syndromes of a correction at c coordinates if k + c <= R.
    Besides, rule 2 cannot err on two values of A (G3) and rule 5 not on three (G5).
    """
    w, in_A = rec["weight"].astype(np.int64), rec["in_A"].astype(bool)
    m = w + (2 if acc["two"] else 1) > acc["refs"]
    if name == "3 references, two errors in A":
        m &= ~((w == 2) & in_A)
    if name == "4 references, two errors in A":
        m &= ~((w == 3) & in_A)
    return m


def table(rec, acc_all):
    """Accepted wrong outputs by weight, by time and pooled, with the outputs at risk, intervals
    over them and the numbers expected for uniform syndromes and given s0; by time also the
    repaired share (bootstrap over instances) and the wrong among the corrected outputs; gain in
    repaired share of each rule over rule 0, paired by instance."""
    names, rows, by_time, gain, pooled = list(rules()), [], [], [], []
    w = rec["weight"].astype(np.int64)
    base = rec["outcome_0"]
    for n, name in enumerate(names):
        o = rec[f"outcome_{n}"]
        acc = acc_all[name]
        refs = acc["refs"]
        p_uniform, p_given = chance(acc, rec)
        risk = at_risk(name, acc, rec)
        wrong = (o == 3) | (o == 4)
        for cls, lo, hi in C.WEIGHT_CLASSES:
            m = (w >= lo) & (w <= hi)
            c = np.bincount(o[m], minlength=6)
            bad, r = int(c[3] + c[4]), int((m & risk).sum())
            a_lo, a_hi = exact_interval(int((wrong & m & risk).sum()), r) if r else (0.0, 0.0)
            rows.append({"rule": name, "wrong_coefficients": cls, "outputs": int(m.sum()),
                         **{k: int(c[i]) for i, k in enumerate(OUTCOME)},
                         "accepted_wrong": bad, "outputs_at_risk": r,
                         "accepted_lo": f"{a_lo:.2e}" if r else "", "accepted_hi": f"{a_hi:.2e}" if r else "",
                         "expected_for_uniform_syndromes": f"{p_uniform[m & risk].sum():.3g}" if r else "",
                         "expected_given_s0": f"{p_given[m & risk].sum():.3g}" if r else ""})
        r, bad = int(risk.sum()), int((wrong & risk).sum())
        a_lo, a_hi = exact_interval(bad, r)
        eu, eg = p_uniform[risk].sum(), p_given[risk].sum()
        pooled.append({"rule": name, "outputs_at_risk": r, "accepted_wrong": bad,
                       "accepted_outside_risk": int((wrong & ~risk).sum()),
                       "accepted_lo": f"{a_lo:.2e}", "accepted_hi": f"{a_hi:.2e}",
                       "expected_for_uniform_syndromes": f"{eu:.3g}",
                       "chance_of_one_or_more_uniform": f"{-math.expm1(-eu):.3g}",
                       "expected_given_s0": f"{eg:.3g}",
                       "chance_of_one_or_more_given_s0": f"{-math.expm1(-eg):.3g}"})
        for t in C.TAUS:
            m = (rec["tau"] == t) & (w > 0)
            c = np.bincount(o[m], minlength=6)
            bad, r = int(c[3] + c[4]), int((m & risk).sum())
            lo, hi = exact_interval(bad, r) if r else (0.0, 0.0)
            rep = (o == 1).astype(float)
            share, s_lo, s_hi = ratio_bootstrap(per_instance(rec, m, rep), per_instance(rec, m, np.ones(len(o))),
                                                seed=C.BOOT_SEED)
            corrected = int(c[1] + c[4])
            k_lo, k_hi = exact_interval(int(c[4]), corrected) if corrected else (0.0, 0.0)
            by_time.append({"rule": name, "tau": t, "wrong_outputs": int(m.sum()),
                            "outputs_at_risk": int((m & risk).sum()), "repaired": int(c[1]),
                            "repaired_share": f"{share:.4f}", "share_lo": f"{s_lo:.4f}", "share_hi": f"{s_hi:.4f}",
                            "rejected": int(c[2]), "accepted_wrong": bad, "accepted_lo": f"{lo:.2e}" if r else "",
                            "accepted_hi": f"{hi:.2e}" if r else "",
                            "expected_for_uniform_syndromes": f"{p_uniform[m & risk].sum():.3g}" if r else "",
                            "expected_given_s0": f"{p_given[m & risk].sum():.3g}" if r else "",
                            "corrected": corrected, "wrong_repair": int(c[4]),
                            "wrong_among_corrected": f"{c[4] / corrected:.2e}" if corrected else "",
                            "wrong_among_corrected_lo": f"{k_lo:.2e}" if corrected else "",
                            "wrong_among_corrected_hi": f"{k_hi:.2e}" if corrected else ""})
            if n:
                d = (o == 1).astype(float) - (base == 1).astype(float)
                g, g_lo, g_hi = ratio_bootstrap(per_instance(rec, m, d), per_instance(rec, m, np.ones(len(o))),
                                                seed=C.BOOT_SEED)
                gain.append({"rule": name, "tau": t, "gain_in_repaired_share": f"{g:.4f}",
                             "lo": f"{g_lo:.4f}", "hi": f"{g_hi:.4f}"})
    return rows, by_time, gain, pooled


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E27", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E27", stamp)
    log.info(f"E27 run {stamp}" + (" resumed" if a.resume else ""))
    files = [HERE / "E27_config.py", HERE / "E27_alphabet_decoding.py"] + sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    log.info("code: " + ", ".join(f"{runs.rel(f)} {runs.sha256(f)[:16]}" for f in files))
    exact, patterns, amb_by_sum = pair_patterns(log)
    baseline, sums = given_s0_baseline()
    exact[0]["expected_given_s0"] = f"{baseline:.4e}"
    exact[0]["values_of_s0"] = sums
    report.table(run_dir, "pairs", exact, log)
    five = five_patterns(log)
    report.table(run_dir, "five_patterns", [five], log)
    runs.save_csv(run_dir / "zero_patterns.csv",
                  [dict(zip(("b", "c", "d", "value_0", "value_b", "value_c", "value_d"), p)) for p in patterns])
    rec = transforms(run_dir, log)
    acc = acceptable(amb_by_sum)
    assert abs(acc[names_of_rules()[2]]["value_pairs"] * math.comb(C.N, 2)
               - (exact[0]["patterns"] - exact[0]["ambiguous"])) < 1e-3
    by_weight, by_time, gain, pooled = table(rec, acc)
    report.table(run_dir, "by_weight", by_weight, log)
    report.table(run_dir, "at_risk", pooled, log)
    report.table(run_dir, "by_time", by_time, log)
    report.table(run_dir, "gain", gain, log)
    # rule 0 is the rule `all` of E21.1 on the same transforms
    e211 = report.latest("E21.1")
    with open(e211 / "by_weight.csv", encoding="utf-8") as f:
        theirs = [r for r in csv.DictReader(f) if r["rule"] == "all"]
    mine = [r for r in by_weight if r["rule"] == names_of_rules()[0]]
    same_weight = [[int(r[k]) for k in OUTCOME] for r in mine] == [[int(r[k]) for k in OUTCOME] for r in theirs]
    with open(e211 / "by_time.csv", encoding="utf-8") as f:
        theirs = [r for r in csv.DictReader(f) if r["rule"] == "all" and r["tau"] != "all"]
    mine = [r for r in by_time if r["rule"] == names_of_rules()[0]]
    keys = ("wrong_outputs", "repaired", "rejected", "accepted_wrong")
    same_time = [[int(r[k]) for k in keys] for r in mine] == [[int(r[k]) for k in keys] for r in theirs]
    log.info(f"rule 0 against rule all of E21.1 run {e211.name}: by weight {same_weight}, by time {same_time}")
    one_wrong = [r for r in by_weight if r["wrong_coefficients"] == "1"]
    exact = exact[0]
    limited = names_of_rules()[1]                  # the only rule that tests the value of one error
    gates = {"G1_rule_0_equals_E21_1": same_weight and same_time,
             "G2_no_false_alarm_single_errors_repaired": all(r["false_alarm"] == 0 for r in by_weight)
             and all(r["silent"] == 0 and r["repaired"] + r["rejected"] == r["outputs"] for r in one_wrong)
             and all(r["repaired"] == r["outputs"] for r in one_wrong if r["rule"] != limited),
             "G3_pairs_in_A_repaired_unless_ambiguous": exact["ambiguous_rejected"] == exact["ambiguous"]
             and exact["sample_repaired"] == exact["sample"],
             "G4_peterson_repairs_two": all(r["repaired"] == r["outputs"] for r in by_weight
                                           if r["wrong_coefficients"] == "2" and r["rule"] == "4 references, two errors")
             and all(r["repaired"] + r["rejected"] == r["outputs"] and r["silent"] == r["wrong_repair"] == 0
                     for r in by_weight if r["wrong_coefficients"] == "2" and r["rule"].startswith("4 references, two errors")),
             "G5_no_five_values_of_A_with_zero_syndromes": five["values_in_A"] == 0,
             "G6_nothing_accepted_wrongly_outside_the_outputs_at_risk":
             all(r["accepted_outside_risk"] == 0 for r in pooled)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files,
                     {"rule_0_compared_with": f"E21.1 {e211.name}", "gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
