"""E25.2: the miss probability in the sixteen storage geometries on devices with fitted statistics.

E7 gives the closed form for two events in sixteen geometries, 154/q to 640/q. E25.1 compared it
with complete transforms on fitted devices for cells and digits of one bit. Here all sixteen
geometries are simulated on small arrays of the same devices: which of them have few events at
all, what share of the transforms with two events has a zero sum, and what the law gives in which
all decisions of a digit see the same input values.

Usage:  python experiments/E25.2/E25_2_geometries.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E25")]
import E25_2_config as C  # noqa: E402
import E25_config  # noqa: E402
from E25_measured_devices import OMEGA, TIMES, calibration, deviations  # noqa: E402
from pcm_ntt import digit_law, report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.checker import Checker  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import stage_matrix  # noqa: E402

Q, KM = C.Q, C.K_MAX
calibration = lru_cache(None)(calibration)


def cases():
    return [(w, d, m, n, how) for w in C.CELL_BITS for d in C.DIGIT_BITS for m in C.DEVICES for n in C.ROWS for how in C.CALIBRATIONS]


@lru_cache(None)
def closed_form(cell_bits, digit_bits):
    """(1/q) sum_u phi(u)^K, K = 0, ..., K_MAX, for the alphabet of a geometry, every value equally likely."""
    m, A = np.zeros(Q), alphabet(cell_bits, digit_bits, Q)
    m[A] = 1 / len(A)
    phi, p, out = np.fft.rfft(m).conj(), np.ones(Q // 2 + 1, dtype=complex), []
    for _ in range(KM + 1):
        out.append((2 * p.real.sum() - p[0].real) / Q)
        p = p * phi
    return np.array(out)


# ------------------------------------------------------------------ law of one instance at one time
@lru_cache(None)
def digit_values(digit_bits, digits):
    """Probability of every value of every digit of a uniform input: digits by values."""
    x = np.arange(Q)
    return np.array([np.bincount(x >> digit_bits * d & (1 << digit_bits) - 1, minlength=1 << digit_bits) for d in range(digits)]) / Q


def law_of_the_digits(lines, weights, cell_bits, digit_bits, digits, k_max, rng):
    """P(S_0 = 0 | K = k) for k up to k_max and P(S_0 = 0 | K > k_max) when all decisions of a digit see the same
    values of the inputs and the digits are independent of each other (`pcm_ntt.digit_law`)."""
    n, top, factors = lines.shape[1], 1 << digit_bits, []
    lines, unit = lines * (top - 1), 1 / (top - 1)               # the module takes inputs from 0 to 1
    p = digit_values(digit_bits, digits)
    if top ** n <= C.ENUMERATE_TO:
        b = np.arange(top ** n)[:, None] // top ** np.arange(n) % top
        K, V, _, _ = digit_law.of_patterns(lines, b * unit, weights, Q)
        kinds, group = np.unique(p.round(12), axis=0, return_inverse=True)
        for g in range(len(kinds)):
            w = np.prod(p[group.ravel() == g][0][b], axis=1)
            G = digit_law.transform(K, V[0], w, Q, k_max)
            factors += [(G, digit_bits * int(d)) for d in np.nonzero(group.ravel() == g)[0]]
    else:
        for d in range(digits):
            b = rng.choice(top, size=(C.PATTERNS, n), p=p[d]) * unit
            K, V, _, _ = digit_law.of_patterns(lines, b, weights, Q)
            factors.append((digit_law.transform(K, V[0], np.full(C.PATTERNS, 1 / C.PATTERNS), Q, k_max), digit_bits * d))
    pk, zero, total = digit_law.combine(factors, Q)
    law = np.divide(zero, pk, out=np.full(k_max + 1, np.nan), where=pk > 1e-15)
    rest = 1 - pk.sum()
    return law, (total - zero.sum()) / rest if rest > 1e-9 else np.nan


# ------------------------------------------------------------------ simulation
def run_case(args):
    cell_bits, digit_bits, name, rows, how, out = args
    path = Path(out) / f"{cell_bits}_{digit_bits}_{name}_{rows}_{C.CALIBRATIONS.index(how)}.npz"
    if path.exists():
        return
    I, T, B = C.INSTANCES, len(TIMES), C.BATCH
    model = TraceModel(stage_matrix(rows, Q, OMEGA, C.N), Q, cell_bits, digit_bits)
    cal, refs = calibration(name, cell_bits), Checker(rows, Q, pow(OMEGA, C.N // rows, Q), C.REFERENCES).C
    weights = np.stack([np.outer([pow(2, cell_bits * s, Q) for s in range(model.Kw)], c).ravel() % Q for c in refs])
    in_alphabet = np.zeros(Q, dtype=bool)
    in_alphabet[alphabet(cell_bits, digit_bits, Q)] = True
    r = {k: np.zeros((I, T, *s)) for k, s in (
        ("n", (KM + 2,)), ("zeros", (KM + 2,)), ("right", (KM + 2,)), ("by_uniform", (KM + 2,)), ("by_digit", (KM + 2,)), ("K", ()),
        ("several", ()), ("outside", ()), ("wrong", ()), ("silent", (C.REFERENCES,)), ("with_law", ()), ("unseen", ()))}
    tag = [C.SEED, E25_config.MODELS.index(name), cell_bits, rows, C.PART]
    for k in range(I):
        rng = np.random.default_rng(tag + [k])
        D = deviations(model, name, cell_bits, cal, rng, how, np.random.default_rng(tag + [k, 7]))
        for j in range(T):
            K, e = np.zeros(B, dtype=np.int64), np.zeros((rows, B), dtype=np.int64)
            for start in range(0, B, 512):                       # as E25, so that the inputs are the same
                size = min(512, B - start)
                ev = model.run(D[j], rng.integers(0, Q, (rows, size)))
                K[start:start + size] = np.bincount(ev[0], minlength=size)
                e[:, start:start + size] = model.output_error(ev, size)
                r["several"][k, j] += (np.abs(ev[4]) > 1).sum()
                r["outside"][k, j] += (~in_alphabet[model.values(*ev[2:])]).sum()
            S, wrong, c = refs @ e % Q, e.any(axis=0), np.minimum(K, KM + 1)
            add = lambda m: np.bincount(c[m], minlength=KM + 2)  # noqa: E731, B023
            r["n"][k, j], r["zeros"][k, j], r["right"][k, j] = add(K >= 0), add(S[0] == 0), add(~wrong)
            r["K"][k, j], r["wrong"][k, j], r["silent"][k, j] = K.sum(), wrong.sum(), ((S == 0) & wrong).sum(axis=1)
            if 0 < K.mean() <= C.LAW_TO:
                n, k_max = r["n"][k, j], int(min(KM, K.max()))
                law, beyond = law_of_the_digits(np.concatenate(D[j]), weights[:1], cell_bits, digit_bits, model.Kx, k_max,
                                                np.random.default_rng(tag + [k, j, digit_bits, 252]))
                r["with_law"][k, j] = 1
                r["by_uniform"][k, j] = n * np.append(closed_form(cell_bits, digit_bits), 1 / Q)
                unseen = np.isnan(law) & (n[:k_max + 1] > 0)     # numbers of events that no drawn pattern gives
                r["unseen"][k, j] = n[:k_max + 1][unseen].sum()
                r["by_digit"][k, j, :k_max + 1] = np.where(n[:k_max + 1] > 0, n[:k_max + 1] * np.nan_to_num(law), 0)
                r["by_digit"][k, j, KM + 1] = n[KM + 1] * beyond if n[KM + 1] else 0
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **r)
    tmp.rename(path)


# ------------------------------------------------------------------ tables
def fmt(x, n=3):
    return "" if x is None or not np.isfinite(x) else f"{round(float(x), n) + 0.0:.{n}f}"


def clusters(items):
    """Sums over cases by instance; the cases that use the same cells (digit widths and calibrations) stay together."""
    groups = {}
    for (w, _, m, n, _), v in items:
        groups[w, m, n] = groups.get((w, m, n), 0) + v
    return np.concatenate(list(groups.values()))


def class_columns(lo, hi):
    return slice(lo, KM + 2) if hi is None else slice(lo, hi + 1)


def label(lo, hi):
    return f"{lo} and more" if hi is None else (str(lo) if lo == hi else f"{lo}-{hi}")


def compare(data):
    """Counted zero sums against both laws, by geometry and number of rows, for the instances and times with laws."""
    rows = []
    groups = [((w, d), n) for n in C.ROWS for w in C.CELL_BITS for d in C.DIGIT_BITS] + [(None, n) for n in C.ROWS]
    for g, n in groups:
        items = [(k, v) for k, v in data.items() if k[3] == n and (g is None or k[:2] == g)]
        get = {x: clusters([(k, (v[x] * v["with_law"][..., None]).sum(axis=1)) for k, v in items])
               for x in ("n", "zeros", "by_uniform", "by_digit")}
        for lo, hi in C.CLASSES:
            at = class_columns(lo, hi)
            t, z, uniform, digit = (get[x][:, at].sum(1) for x in ("n", "zeros", "by_uniform", "by_digit"))
            if not t.sum():
                continue
            share, a, b = ratio_bootstrap(z, t)
            row = {"cell_bits": g[0] if g else "all", "digit_bits": g[1] if g else "all", "rows": n, "K": label(lo, hi),
                   "transforms": int(t.sum()), "zero_sums": int(z.sum()), "instances_with_zero_sums": int(np.count_nonzero(z)),
                   "share_times_q": fmt(share * Q),
                   "lo": fmt(a * Q), "hi": fmt(b * Q), "closed_form_times_q": fmt(uniform.sum() / t.sum() * Q),
                   "digit_law_times_q": fmt(digit.sum() / t.sum() * Q), "law_digit": f"{digit.sum():.1f}"}
            for name, x in (("closed_form", uniform), ("digit_law", digit)):
                ratio = ratio_bootstrap(z, x) if x.sum() >= C.SMALLEST_LAW else (np.nan,) * 3
                row.update({f"over_{name}": fmt(ratio[0]), f"over_{name}_lo": fmt(ratio[1]), f"over_{name}_hi": fmt(ratio[2])})
            enough = digit.sum() >= C.SMALLEST_LAW               # the count alone, if the law is right
            for x, v in zip(("count_lo", "count_hi"), exact_interval(int(z.sum()), int(t.sum()))):
                row[x] = fmt(v * t.sum() / digit.sum()) if enough else ""
            rows.append(row)
    return rows


def geometries(data):
    """Every geometry and number of rows: how many instances and times have few events, and what s_0 misses in all of them."""
    rows = []
    for w in C.CELL_BITS:
        for d in C.DIGIT_BITS:
            for n in C.ROWS:
                items = [(k, v) for k, v in data.items() if k[:2] == (w, d) and k[3] == n]
                flat = {x: np.concatenate([v[x].ravel() for _, v in items]) for x in ("K", "several", "outside", "with_law", "wrong")}
                K, few = flat["K"] / C.BATCH, flat["with_law"] == 1
                missed = clusters([(k, v["silent"][..., 0].sum(1)) for k, v in items])
                q3 = ratio_bootstrap(missed, clusters([(k, v["wrong"].sum(1)) for k, v in items]))
                share = lambda x, m: fmt(flat[x][m].sum() / flat["K"][m].sum(), 4) if flat["K"][m].sum() else ""  # noqa: E731, B023
                rows.append({"cell_bits": w, "digit_bits": d, "rows": n, "converter_bits": converter_bits(w, d, n),
                             "values": len(alphabet(w, d, Q)), "closed_form_at_2_times_q": fmt(closed_form(w, d)[2] * Q, 1),
                             "instances_and_times": len(K), "without_events": int((K == 0).sum()), "up_to_50_events": int(few.sum()),
                             "more": int((K > C.LAW_TO).sum()), "median_events": f"{np.median(K):.4g}",
                             "over_one_level": share("several", K > 0), "outside_the_alphabet": share("outside", K > 0),
                             "outside_where_few": share("outside", few), "wrong_outputs": int(flat["wrong"].sum()),
                             "misses_of_s0": int(missed.sum()), "misses_times_q": fmt(q3[0] * Q), "lo": fmt(q3[1] * Q), "hi": fmt(q3[2] * Q)})
    return rows


def converter_bits(w, d, n):
    """Bits of a converter that resolves every sum of the column."""
    return int(n * ((1 << w) - 1) * ((1 << d) - 1)).bit_length()


def by_case(data):
    """Every geometry, device, size, calibration and time."""
    rows = []
    for (w, d, m, n, how), v in data.items():
        for j, t in enumerate(E25_config.TIMES_S):
            two, zero = v["n"][:, j, 2].sum(), v["zeros"][:, j, 2].sum()
            wrong, s0 = v["wrong"][:, j].sum(), v["silent"][:, j, 0].sum()
            few = v["with_law"][:, j] == 1
            z, law = v["zeros"][few, j, 1:].sum(), v["by_digit"][few, j, 1:].sum()
            rows.append({"cell_bits": w, "digit_bits": d, "device": m, "rows": n, "calibration": how.split(", ")[1], "time": t,
                         "mean_K": f"{v['K'][:, j].mean() / C.BATCH:.4g}", "wrong_outputs": int(wrong), "misses_of_s0": int(s0),
                         "misses_times_q": fmt(s0 / wrong * Q) if wrong else "", "transforms_with_two_events": int(two),
                         "zero_sums_at_two": int(zero),
                         "instances_with_law": int(few.sum()), "zero_sums": int(z), "digit_law": f"{abs(law):.1f}"})
    return rows


def same_as_e25_1(data, log):
    """R0: with cells and digits of one bit, the counts and the law of E25.1 for the same instances."""
    run, ok = report.latest("E25.1"), True
    with np.load(run / "records" / "cases.npz") as z:
        for (w, d, m, n, how), v in data.items():
            if (w, d) != (1, 1):
                continue
            stem = f"B_{m}_{n}_{C.CALIBRATIONS.index(how)}__"
            ok &= all(np.array_equal(v[k], z[stem + k][:C.INSTANCES]) for k in ("n", "zeros", "K", "silent", "wrong"))
            ok &= np.allclose(v["by_digit"][..., 2:], z[stem + "by_digit"][:C.INSTANCES, :, 2:], atol=1e-6)
    log.info(f"compared with the records of E25.1 run {run.name}: {'equal' if ok else 'DIFFERENT'}")
    return bool(ok)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E25.2", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E25.2", stamp)
    log.info(f"E25.2 run {stamp}" + (" resumed" if a.resume else ""))
    assert (report.latest("E25.1") / "records" / "cases.npz").exists(), "the records of E25.1 are needed: attached to the releases"
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    jobs = [(*c, str(part)) for c in cases()]
    with ProcessPoolExecutor(2) as ex:
        for k, _ in enumerate(ex.map(run_case, jobs), 1):
            if k % 12 == 0 or k == len(jobs):
                log.info(f"cases done: {k} of {len(jobs)}")
    data = {}
    for w, d, m, n, how in cases():
        with np.load(part / f"{w}_{d}_{m}_{n}_{C.CALIBRATIONS.index(how)}.npz") as z:
            data[w, d, m, n, how] = {k: z[k] for k in z.files}
    same = same_as_e25_1(data, log)
    tables = {"geometries": geometries(data), "zero_sums": compare(data), "cases": by_case(data)}
    for name, rows in tables.items():
        report.table(run_dir, name, rows, log)
    (run_dir / "records").mkdir(exist_ok=True)
    np.savez_compressed(run_dir / "records" / "cases.npz", **{f"{w}_{d}_{m}_{n}_{C.CALIBRATIONS.index(how)}__{k}": v
                                                              for (w, d, m, n, how), c in data.items() for k, v in c.items()})
    single = sum(int(v["zeros"][..., 1].sum()) for v in data.values())
    unseen = sum(float(v["unseen"].sum()) for v in data.values())
    log.info(f"zero sums with one event: {single}; transforms with a number of events that no drawn pattern gives: {unseen:.0f}")
    pooled = {r["rows"]: float(r["over_digit_law"]) for r in tables["zero_sums"]
              if r["cell_bits"] == "all" and r["K"] == "2 and more" and r["over_digit_law"]}
    log.info(f"counted over the law of the digits, two events and more, by rows: {pooled}")
    gates = {"R0_one_bit_cells_and_digits_as_E25.1": same, "G1_no_zero_sum_with_one_event": single == 0,
             "G2_law_of_the_digits_within_10_percent": all(abs(v - 1) <= C.G2_TOLERANCE for v in pooled.values())}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / n for n in ("E25_2_config.py", "E25_2_geometries.py")]
    files += [HERE.parent / "E25" / n for n in ("E25_config.py", "E25_g1_aihwkit.py", "E25_measured_devices.py")]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py")) + sorted((runs.ROOT / "third_party").rglob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files,
                     {"gates": gates, "zero_sums_with_one_event": single,
                      "over_the_law_of_the_digits": {str(k): v for k, v in pooled.items()}})
    log.info("done")


if __name__ == "__main__":
    main()
