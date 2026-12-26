"""E28: the events and the check when the inputs follow the laws of the lattice standards.

E1 to E27 take every input uniform on [0, q). The forward transforms of ML-KEM and ML-DSA are
applied to small polynomials: centred binomial coefficients (ML-KEM), coefficients uniform in
[-eta, eta] (ML-DSA keys) or in (-gamma1, gamma1] (the masking vector of ML-DSA, gamma1 = 2^17 or
2^19). As residues in [0, q) the negative ones carry the top bits of q - 1, the same for every
small negative input. This experiment runs the transform mod 7681 of E1, the transform of
one half of ML-KEM and the transform of ML-DSA, each on the crossbar model with 2-bit cells and
1-bit digits, with these laws and two ways of presenting an input: its residue in [0, q), and
its sign split into two passes of |x| with as many digits as the law needs.

Usage:  python experiments/E28/E28_input_laws.py [--smoke] [--resume RUN]
"""
import argparse
import copy
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E28_config as C  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.crossbar import PCMCrossbar  # noqa: E402
from pcm_ntt.decoders import Decoders, outcomes  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import bit_len, find_nth_root_of_unity  # noqa: E402

RULES = ("3 references, one error", "3 references, one error in A or A + A", "3 references, two errors in A",
         "4 references, one error", "4 references, two errors", "4 references, two errors in A",
         "4 references, two errors in A or A + A")


# ------------------------------------------------------------------ transforms and inputs
def reverse(i, bits):
    return int(f"{i:0{bits}b}"[::-1], 2)


def points(name):
    """q and the points g_i of the outputs in the order of the standard: output i is sum_j g_i^j x_j."""
    q, n = C.TRANSFORMS[name]
    if name == "7681":
        w = find_nth_root_of_unity(n, q)
        return q, [pow(w, i, q) for i in range(n)]
    root, bits = (17, 7) if name == "ML-KEM" else (1753, 8)
    return q, [pow(root, 2 * reverse(i, bits) + 1, q) for i in range(n)]


def matrix(q, g):
    n = len(g)
    return np.array([[pow(p, j, q) for j in range(n)] for p in g], dtype=np.int64)


# the bounded laws: (smallest, largest) value; uniform(2^17) and uniform(2^19) are (-gamma1, gamma1]
BOUNDS = {"uniform(2)": (-2, 2), "uniform(4)": (-4, 4), "uniform(2^17)": (-(1 << 17) + 1, 1 << 17),
          "uniform(2^19)": (-(1 << 19) + 1, 1 << 19)}


def sample(law, q, shape, rng):
    """Signed inputs of a law (uniform: the centred residue of a uniform value); shape is n x B, one input
    vector per column; CBD(eta) draws 2 eta x n x B fair bits."""
    if law == "uniform":
        x = rng.integers(0, q, shape)
        return np.where(x > (q - 1) // 2, x - q, x)
    if law.startswith("CBD"):
        eta = int(law[4:-1])
        bits = rng.integers(0, 2, (2 * eta,) + shape)
        return bits[:eta].sum(axis=0) - bits[eta:].sum(axis=0)
    lo, hi = BOUNDS[law]
    return rng.integers(lo, hi + 1, shape)


def largest(law, q):
    """Largest |x| of a law."""
    if law == "uniform":
        return (q - 1) // 2
    if law.startswith("CBD"):
        return int(law[4:-1])
    return max(-BOUNDS[law][0], BOUNDS[law][1])


def passes(model, law, how):
    """The model of each pass and the digits it takes: one pass of the residue, or two of |x|."""
    assert model.dac_bits == 1                                           # one bit per digit: digits = bits
    if how == "residue":
        return model, model.Kx
    digits = bit_len(largest(law, model.q))
    m = copy.copy(model)
    m.Kx, m.weight = digits, model.weight[:, :digits]
    return m, digits


def alphabet_of(model, digits):
    """A for the slices and the digits in use: +-2^(2s + d) mod q."""
    q = model.q
    v = {pow(2, model.cell_bits * s + model.dac_bits * d, q) for s in range(model.Kw) for d in range(digits)}
    A = np.array(sorted(v | {q - a for a in v}), dtype=np.int64)
    assert len(A) == 2 * len(v)
    return A


class PointDecoders(Decoders):
    """The decoders of E27 with the references c_r[i] = z_i^r, z_i = 1 / g_i, of any distinct points."""

    def __init__(self, q, g):
        z = np.array([pow(p, -1, q) for p in g], dtype=np.int64)
        self.N, self.q = len(z), q
        self.C = np.ones((4, self.N), dtype=np.int64)
        for r in range(1, 4):
            self.C[r] = self.C[r - 1] * z % q
        self.z = self.C[1]
        self.where = np.full(q, -1, dtype=np.int64)
        self.where[self.z] = np.arange(self.N)
        a, e, r = np.arange(q, dtype=np.int64), q - 2, np.ones(q, dtype=np.int64)
        while e:
            if e & 1:
                r = r * a % q
            a, e = a * a % q, e >> 1
        self.inv = r
        self.inv[0] = 0


# ------------------------------------------------------------------ simulation
def errors(model, D, x, law, how):
    """Output errors and events of one batch: e (n by B), K, events over one level, events outside A."""
    q, B = model.q, x.shape[1]
    m, digits = passes(model, law, how)
    A = alphabet_of(model, digits)
    inA = np.zeros(q, dtype=bool)
    inA[A] = True
    if how == "residue":
        parts = [(x % q, 1)]
    else:
        parts = [(np.maximum(x, 0), 1), (np.maximum(-x, 0), -1)]
    e, K, over, outside = np.zeros((model.N, B), dtype=np.int64), np.zeros(B, dtype=np.int64), 0, 0
    by_digit = np.zeros(model.Kx, dtype=np.int64)                        # both passes together
    for xp, sign in parts:
        ev = m.run(D, xp)
        e = (e + sign * m.output_error(ev, B)) % q
        K += np.bincount(ev[0], minlength=B)
        by_digit += np.bincount(ev[3], minlength=model.Kx)[:model.Kx]
        over += int((np.abs(ev[4]) > 1).sum())
        outside += int((~inA[m.values(*ev[2:])]).sum())
    return e, K, over, outside, inA, by_digit


def one_instance(args):
    name, law, how, k, taus, batch, out = args
    path = Path(out) / f"{name}_{law}_{how}_{k:03d}.npz".replace(" ", "_")
    if path.exists():
        return
    q, g = points(name)
    model = TraceModel(matrix(q, g), q, C.CELL_BITS, C.DAC_BITS)
    dec = PointDecoders(q, g)
    seed = C.FIRST_SEED + 1000 * list(C.TRANSFORMS).index(name) + k
    nu = model.instance(seed)
    rec = {key: [] for key in ("tau", "instance", "K", "weight", "in_A", "in_AA", "s0", "s1", "s2", "s3")}
    sums = {"over_one_level": [], "outside_A": [], "events": [], "events_by_digit": []}
    for j, tau in enumerate(taus):
        x = sample(law, q, (model.N, batch), np.random.default_rng([C.INPUT_SEED, list(C.TRANSFORMS).index(name), k, j]))
        e, K, over, outside, inA, by_digit = errors(model, model.residuals(nu, float(tau)), x, law, how)
        A = np.nonzero(inA)[0]
        inAA = inA.copy()
        inAA[np.unique((A[:, None] + A[None, :]) % q)] = True
        S = dec.syndromes(e, 4)
        rec["tau"].append(np.full(batch, tau))
        rec["instance"].append(np.full(batch, k))
        rec["K"].append(K)
        rec["weight"].append(np.count_nonzero(e, axis=0))
        rec["in_A"].append(((e == 0) | inA[e]).all(axis=0))
        rec["in_AA"].append(((e == 0) | inAA[e]).all(axis=0))
        for r in range(4):
            rec[f"s{r}"].append(S[r])
        sums["over_one_level"].append(over)
        sums["outside_A"].append(outside)
        sums["events"].append(int(K.sum()))
        sums["events_by_digit"].append(by_digit)
        allowed = {"single": [None, inAA, None, None, None, None, None], "two": [None, None, "alphabet", None, "peterson",
                   "peterson", "peterson"], "pair": [None, None, inA, None, None, inA, inAA]}
        for n in range(len(RULES)):
            refs = 3 if n < 3 else 4
            v, w, val = dec.decide(S[:refs], allowed["two"][n], allowed=allowed["single"][n], allowed_two=allowed["pair"][n])
            rec.setdefault(f"outcome_{n}", []).append(outcomes(e, v, w, val, q))
    data = {key: np.concatenate(a) for key, a in rec.items()}
    types = {"tau": np.int32, "instance": np.int16, "K": np.int32, "weight": np.int16, "in_A": bool, "in_AA": bool}
    data = {key: a.astype(types.get(key, np.int8 if key.startswith("outcome") else np.int32)) for key, a in data.items()}
    data.update({key: np.array(v, dtype=np.int64) for key, v in sums.items()})
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **data)
    tmp.rename(path)


def times_of(name, law, how):
    """Times of a case: where a pilot instance (not one of the formal instances) has a mean K in PILOT_RANGE,
    with one more time below; the pilot's mean K at every time of the grid."""
    q, g = points(name)
    model = TraceModel(matrix(q, g), q, C.CELL_BITS, C.DAC_BITS)
    nu, lo, hi = model.instance(C.PILOT_SEED), *C.PILOT_RANGE
    x = sample(law, q, (model.N, C.PILOT_INPUTS), np.random.default_rng([C.PILOT_SEED, list(C.TRANSFORMS).index(name)]))
    K = [float(errors(model, model.residuals(nu, float(t)), x, law, how)[1].mean()) for t in C.GRID]
    keep = [j for j, k in enumerate(K) if lo <= k <= hi]
    keep = ([keep[0] - 1] if keep and keep[0] > 0 else []) + keep
    return [C.GRID[j] for j in keep], K


def converter_level(name, law, how, taus):
    """R0: the errors of the trace model against the crossbar model at the converter, a few inputs at every time."""
    q, g = points(name)
    W = matrix(q, g)
    model = TraceModel(W, q, C.CELL_BITS, C.DAC_BITS)
    seed = C.FIRST_SEED + 1000 * list(C.TRANSFORMS).index(name)
    nu, xb = model.instance(seed), PCMCrossbar(model.slices, C.CELL_BITS, q, nu_mean=model.nu_mean, nu_std=model.nu_std, seed=seed)
    compared = wrong = 0
    for j, tau in enumerate(taus):
        x = sample(law, q, (model.N, C.R0_INPUTS), np.random.default_rng([C.INPUT_SEED, 99, j]))
        e = errors(model, model.residuals(nu, float(tau)), x, law, how)[0]
        for c in range(x.shape[1]):
            if how == "residue":
                y = xb.cim_ntt(x[:, c] % q, model.adc_bits, t=tau, dac_bits=C.DAC_BITS)
            else:
                y = xb.cim_ntt(np.maximum(x[:, c], 0), model.adc_bits, t=tau, dac_bits=C.DAC_BITS) \
                    - xb.cim_ntt(np.maximum(-x[:, c], 0), model.adc_bits, t=tau, dac_bits=C.DAC_BITS)
            compared += 1
            wrong += not np.array_equal((y - W @ (x[:, c] % q)) % q, e[:, c])
    return compared, wrong


# ------------------------------------------------------------------ tables
def load(part):
    rec = {}
    for name in C.TRANSFORMS:
        for law in C.LAWS[name]:
            for how in C.REPRESENTATIONS:
                parts = [np.load(part / f"{name}_{law}_{how}_{k:03d}.npz".replace(" ", "_")) for k in range(C.INSTANCES[name])]
                rec[(name, law, how)] = {key: np.concatenate([p[key] for p in parts]) for key in parts[0].files}
    return rec


def rate(r, m, hit):
    """Share of the outputs m with hit, bootstrap over instances."""
    k = r["instance"].astype(np.int64)
    n = int(k.max()) + 1
    return ratio_bootstrap(np.bincount(k[m], weights=hit[m], minlength=n), np.bincount(k[m], minlength=n).astype(float),
                           seed=C.BOOT_SEED)


def tables(rec, times):
    rows, pooled, by_digit = [], [], []
    for (name, law, how), r in rec.items():
        taus = times[(name, law, how)]
        q, n = C.TRANSFORMS[name]
        model_bits = bit_len(q)
        digits = model_bits if how == "residue" else 2 * bit_len(largest(law, q))
        conversions = n * (-(-model_bits // C.CELL_BITS)) * digits
        w = r["weight"].astype(np.int64)
        for t in [*taus, "all"]:
            m = (r["tau"] == t) if t != "all" else np.ones(len(w), dtype=bool)
            wrong = m & (w > 0)
            nw = int(wrong.sum())
            # the sums of events are kept per instance and time, instance after instance
            j = slice(None) if t == "all" else taus.index(t)
            per = lambda key: r[key].reshape(-1, len(taus))[:, j]  # noqa: E731
            ev = int(per("events").sum())
            if t != "all":
                d = r["events_by_digit"].reshape(-1, len(taus), r["events_by_digit"].shape[-1])[:, j].sum(axis=0)
                by_digit.append({"transform": name, "law": law, "representation": how, "tau": t, "events": ev,
                               "events_by_digit": " ".join(str(int(v)) for v in d)})
            row = {"transform": name, "law": law, "representation": how, "tau": t, "conversions": conversions,
                   "mean_K": f"{r['K'][m].mean():.4g}", "over_one_level": f"{per('over_one_level').sum() / ev:.2e}" if ev else "",
                   "outside_A": f"{per('outside_A').sum() / ev:.2e}" if ev else "", "wrong_outputs": nw,
                   "wrong_share": f"{nw / m.sum():.4f}", "mean_weight": f"{w[wrong].mean():.3g}" if nw else "",
                   "all_wrong_in_A": f"{r['in_A'][wrong].mean():.4f}" if nw else "",
                   "all_wrong_in_A_or_AA": f"{r['in_AA'][wrong].mean():.4f}" if nw else ""}
            for ref in range(4):
                silent = r[f"s{ref}"] == 0
                if nw:
                    p, lo, hi = rate(r, wrong, silent.astype(float))
                    k = int((silent & wrong).sum())
                    if k == 0:                                           # the one-sided 95 % upper limit
                        lo, hi = 0.0, exact_interval(0, nw)[1]
                    row[f"miss_s{ref}_times_q"], row[f"lo_s{ref}"], row[f"hi_s{ref}"] = f"{p * q:.3g}", f"{lo * q:.3g}", f"{hi * q:.3g}"
                    row[f"silent_s{ref}"] = k
                else:
                    row.update({f"miss_s{ref}_times_q": "", f"lo_s{ref}": "", f"hi_s{ref}": "", f"silent_s{ref}": 0})
            for k in range(len(RULES)):
                o = r[f"outcome_{k}"]
                row[f"repaired_{k}"] = f"{(o[wrong] == 1).mean():.4f}" if nw else ""
                row[f"accepted_wrong_{k}"] = int(((o == 3) | (o == 4))[m].sum())
            (pooled if t == "all" else rows).append(row)
    return rows, pooled, by_digit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E28", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E28", stamp)
    log.info(f"E28 run {stamp}" + (" resumed" if a.resume else "") + ": the input laws of the lattice standards")
    files = [HERE / "E28_config.py", HERE / "E28_input_laws.py"] + sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    log.info("code: " + ", ".join(f"{runs.rel(f)} {runs.sha256(f)[:16]}" for f in files))
    cases = [(name, law, how) for name in C.TRANSFORMS for law in C.LAWS[name] for how in C.REPRESENTATIONS]
    times, pilot, r0 = {}, [], []
    for name, law, how in cases:
        times[(name, law, how)], K = times_of(name, law, how)
        pilot.append({"transform": name, "law": law, "representation": how,
                      **{f"K_{t:g}": f"{k:.3g}" for t, k in zip(C.GRID, K)},
                      "times": " ".join(f"{t:g}" for t in times[(name, law, how)])})
        compared, wrong = converter_level(name, law, how, times[(name, law, how)])
        r0.append({"transform": name, "law": law, "representation": how, "inputs_compared": compared, "differ": wrong})
    report.table(run_dir, "pilot", pilot, log)
    report.table(run_dir, "converter_level", r0, log)
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    if a.resume:
        log.info(f"instance files present at the start: {len(list(part.glob('*.npz')))}")
    jobs = [(name, law, how, k, times[(name, law, how)], C.BATCH[name], str(part)) for name, law, how in cases
            for k in range(C.INSTANCES[name])]
    jobs.sort(key=lambda j: j[0] != "ML-DSA")                          # the long ones first
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(one_instance, jobs), 1):
            if n % 32 == 0 or n == len(jobs):
                log.info(f"instances done: {n} of {len(jobs)}")
    rec = load(part)
    rows, pooled, by_digit = tables(rec, times)
    report.table(run_dir, "by_time", rows, log)
    report.table(run_dir, "pooled", pooled, log)
    report.table(run_dir, "events_by_digit", by_digit, log)
    (run_dir / "records").mkdir(exist_ok=True)
    np.savez_compressed(run_dir / "records" / "transforms.npz",
                        **{f"{n}|{l}|{h}|{k}": v for (n, l, h), r in rec.items() for k, v in r.items()})
    one = rec
    w1 = lambda r: r["weight"] == 1  # noqa: E731
    gates = {"G1_trace_model_equals_converter_level": all(x["differ"] == 0 for x in r0),
             "G2_no_false_alarm_single_errors_repaired": all((r[f"outcome_{k}"] != 5).all() for r in one.values()
                                                             for k in range(len(RULES)))
             and all((r[f"outcome_{k}"][w1(r)] == 1).all() for r in one.values() for k in (0, 2, 3, 4, 5, 6))
             and all(np.isin(r["outcome_1"][w1(r)], (1, 2)).all() for r in one.values()),
             "G3_no_wrong_output_clean": all((r[f"outcome_{k}"] != 3).all() for r in one.values() for k in range(len(RULES))),
             "G4_rule_5_never_wrong_on_three_in_A": all(
                 (r["outcome_5"][(r["weight"] == 3) & r["in_A"]] != 4).all() for r in one.values())}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
