"""E6.5: are the wrong decisions of a transform independent, and what does it do to the miss probability?

E7 and E20 treat the K events of a transform as independent draws from one mass on the
alphabet. Here complete transforms are simulated, the dependence is measured by the position of
two events, and the miss probability is compared with laws of increasing detail, the last ones
computed from the drift exponents of the instance without a fitted quantity.

Usage:  python experiments/E6.5/E6_5_event_dependence.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from statistics import NormalDist
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E6_5_config as C  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.events import decisions, zero_sum  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel, matches_crossbar  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

RELATIONS = ("same row and slice", "same row and digit", "same row, other slice and digit",
             "other row, same digit", "other row and digit")
HIGH = 9                      # digits 9 to 12 of an input below q are not independent of each other
DIGIT_CLASSES = ("same row and slice, both digits below 9", "same row and slice, both digits 9 to 12")


def pairs_by_relation(size, group):
    """Pairs of the five relations from the sums over groups: group(keys) gives sum c(c-1)/2."""
    row, digit = group("row"), group("digit")
    row_slice, row_digit = group("row", "slice"), group("row", "digit")
    return np.array([row_slice, row_digit, row - row_slice - row_digit, digit - row_digit,
                     group() - row - digit + row_digit])


def observed_pairs(ev, sign=None):
    """Pairs of events of the same transform, for each relation."""
    col, row, s, d, level = ev
    if sign is not None:
        m = level * sign > 0
        col, row, s, d = col[m], row[m], s[m], d[m]
    fields = {"row": (row, C.N), "slice": (s, 7), "digit": (d, 13)}

    def group(*keys):
        k = col.copy()
        for name in keys:
            v, size = fields[name]
            k = k * size + v
        c = np.unique(k, return_counts=True)[1]
        return int((c * (c - 1) // 2).sum())
    return pairs_by_relation(None, group)


def expected_pairs(p):
    """The same for independent decisions with probabilities p (row, slice, digit), per transform."""
    axis = {"row": 0, "slice": 1, "digit": 2}

    def group(*keys):
        rest = tuple(a for k, a in axis.items() if k not in keys)
        a, b = (p.sum(axis=rest), (p ** 2).sum(axis=rest)) if rest else (p, p ** 2)
        return float(((a ** 2 - b) / 2).sum())
    return pairs_by_relation(None, group)


def subset(ev, m):
    return tuple(a[m] for a in ev)


def cancelling_pairs(ev, batch):
    """Pairs of events with the same exponent and opposite signs: in the same digit, and in all."""
    col, row, s, d, level = ev
    up, down = level > 0, level < 0
    out = []
    for key, size in ((col * 25 + 2 * s + d, batch * 25), ((col * 7 + s) * 13 + d, batch * 7 * 13)):
        out.append(int((np.bincount(key[up], minlength=size) * np.bincount(key[down], minlength=size)).sum()))
    return np.array([out[1], out[0] - out[1]])


def expected_cancelling(up, down):
    """The same for independent decisions, per transform."""
    e = np.add.outer(2 * np.arange(up.shape[1]), np.arange(up.shape[2]))
    both = (up * down).sum(0)                                   # one decision cannot do both
    same = float((up.sum(0) * down.sum(0) - both).sum())
    total = sum(float(up[:, e == k].sum() * down[:, e == k].sum() - both[e == k].sum()) for k in range(e.max() + 1))
    return np.array([same, total - same])


def one_instance(args):
    k, taus, batch, out = args
    path = Path(out) / f"instance_{k:03d}.npz"
    if path.exists():
        return k
    model = TraceModel(ntt_matrix(C.N, C.Q, find_nth_root_of_unity(C.N, C.Q)), C.Q, C.CELL_BITS, C.DAC_BITS)
    A = alphabet(C.CELL_BITS, C.DAC_BITS, C.Q)
    where = np.full(C.Q, -1)
    where[A] = np.arange(len(A))
    nu, r = model.instance(C.FIRST_SEED + k), {}
    add = lambda name, v: r.setdefault(name, []).append(v)  # noqa: E731
    for j, tau in enumerate(taus):
        D = model.residuals(nu, float(tau))
        x = np.random.default_rng([C.INPUT_SEED, k, j]).integers(0, C.Q, (C.N, batch))
        ev = model.run(D, x)
        e, v = model.output_error(ev, batch), model.values(*ev[2:])
        K, s0 = np.bincount(ev[0], minlength=batch), e.sum(axis=0) % C.Q
        add("K", K), add("weight", np.count_nonzero(e, axis=0)), add("s0", s0)
        add("outside", int((where[v] < 0).sum())), add("several", int((np.abs(ev[4]) > 1).sum()))
        add("largest_level", int(np.abs(ev[4]).max()) if len(ev[4]) else 0)
        stratum = np.searchsorted([lo for _, lo, _ in C.STRATA], K[ev[0]], side="right") - 1
        add("mass", np.array([np.bincount(where[v[stratum == i]], minlength=len(A)) for i in range(len(C.STRATA))]))
        pairs, same = observed_pairs(ev), observed_pairs(ev, 1) + observed_pairs(ev, -1)
        add("pairs", pairs), add("same_sign", same)
        add("pairs_classes", np.array([observed_pairs(subset(ev, ev[3] < HIGH))[0], observed_pairs(subset(ev, ev[3] >= HIGH))[0]]))
        add("cancel", cancelling_pairs(ev, batch))
        add("pairs_uniform", expected_pairs(np.full((C.N, model.Kw, model.Kx), len(ev[0]) / (batch * C.N * model.Kw * model.Kx))) * batch)
        up, down = decisions(model, D)
        add("pairs_device", expected_pairs(up + down) * batch)
        add("same_sign_device", (expected_pairs(up) + expected_pairs(down)) * batch)
        add("pairs_classes_device", np.array([expected_pairs((up + down)[:, :, :HIGH])[0],
                                              expected_pairs((up + down)[:, :, HIGH:])[0]]) * batch)
        add("cancel_device", expected_cancelling(up, down) * batch)
        add("events_device", float((up + down).sum() * batch))
        add("p_squares", float(((up + down) ** 2).sum()))
        add("mass_device", np.array([np.bincount(where[model.values(*np.nonzero(q)[1:], np.full((q > 0).sum(), g))],
                                                 weights=q[q > 0], minlength=len(A)) for q, g in ((up, 1), (down, -1))]).sum(0) * batch)
        add("device", np.array(zero_sum(up, down, C.CELL_BITS, C.Q)))
        # digits drawn independently of each other, each from its own simulated sums
        phi, none = np.ones(C.Q, dtype=complex), 1.0
        for d in range(model.Kx):
            m = ev[3] == d
            part = np.zeros(batch, dtype=np.int64)
            np.add.at(part, ev[0][m], v[m])
            phi *= np.fft.fft(np.bincount(part % C.Q, minlength=C.Q) / batch)
            none *= np.mean(np.bincount(ev[0][m], minlength=batch) == 0)
        add("digits", np.array([phi.real.mean(), none]))
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, tau=np.array(taus), **{n: np.array(a) for n, a in r.items()})
    tmp.rename(path)
    return k


def simulate(run_dir, log):
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    model = TraceModel(ntt_matrix(C.N, C.Q, find_nth_root_of_unity(C.N, C.Q)), C.Q, C.CELL_BITS, C.DAC_BITS)
    x = np.random.default_rng([C.INPUT_SEED, 999]).integers(0, C.Q, (C.N, C.R0_INPUTS))
    same = all(matches_crossbar(model, C.FIRST_SEED, float(t), x) for t in C.TAUS)
    nu = model.instance(C.FIRST_SEED)
    events = [len(model.run(model.residuals(nu, float(t)), x)[0]) for t in C.TAUS]
    log.info(f"R0 batch equals the converter-level model at every time, {C.R0_INPUTS} inputs, "
             f"events compared {' '.join(map(str, events))}: {same}")
    assert same
    jobs = [(k, C.TAUS, C.BATCH, str(part)) for k in range(C.INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(one_instance, jobs), 1):
            if n % 8 == 0 or n == len(jobs):
                log.info(f"instances done: {n} of {len(jobs)}")
    r = {}
    for k in range(C.INSTANCES):
        with np.load(part / f"instance_{k:03d}.npz") as z:
            for n in z.files:
                r.setdefault(n, []).append(z[n])
    r = {n: np.array(a) for n, a in r.items()}             # instance, time, ...
    (run_dir / "records").mkdir(exist_ok=True)
    np.savez_compressed(run_dir / "records" / "instances.npz", **r)
    return r


# ------------------------------------------------------------------ tables
def f(x, n=3):
    return f"{x:.{n}e}"


def miss_table(r):
    """Direct rate, and the laws that predict it."""
    M, rows, pooled = C.BATCH, [], []
    A = alphabet(C.CELL_BITS, C.DAC_BITS, C.Q)
    for j, tau in enumerate(C.TAUS):
        K, w, s0 = r["K"][:, j], r["weight"][:, j], r["s0"][:, j]
        wrong, silent = ((w > 0).sum(1)), ((w > 0) & (s0 == 0)).sum(1)
        some, zero = (K > 0).sum(1), ((K > 0) & (s0 == 0)).sum(1)
        p, lo, hi = ratio_bootstrap(silent, wrong)
        elo, ehi = exact_interval(int(silent.sum()), int(wrong.sum()))
        mass = np.zeros(C.Q)
        mass[A] = r["mass"][:, j].sum(axis=(0, 1))
        phi = np.fft.fft(mass / mass.sum())
        pk = np.bincount(K.ravel()) / K.size
        counts = (sum(q * phi ** n for n, q in enumerate(pk)).real.mean() - pk[0]) / (1 - pk[0])
        lam = K.mean()
        poisson = (np.exp(lam * (phi - 1)).real.mean() - np.exp(-lam)) / (1 - np.exp(-lam))
        S, E, none = r["device"][:, j].sum(0)
        dS, dnone = r["digits"][:, j].sum(0)
        cancel = E - none                                 # right outputs with events, from the device
        # paired by instance: simulated silent outputs over the silent outputs that a law gives
        dev = r["device"][:, j]
        law3 = (dev[:, 0] - dev[:, 1]) * M
        law4 = (r["digits"][:, j, 0] - r["digits"][:, j, 1] - (dev[:, 1] - dev[:, 2])) * M
        p3, lo3, hi3 = ratio_bootstrap(silent, law3)
        p4, lo4, hi4 = ratio_bootstrap(silent, law4)
        pooled.append((silent, law3, law4, wrong))
        rows.append({
            "time_t0": tau, "transforms": K.size, "mean_K": f"{lam:.4f}", "wrong_outputs": int(wrong.sum()),
            "silent": int(silent.sum()), "rate": f(p), "lo": f(lo), "hi": f(hi), "exact_lo": f(elo), "exact_hi": f(ehi),
            "in_units_of_1_over_q": f"{p * C.Q:.2f}",
            "rate_given_K_1_or_more": f(zero.sum() / some.sum()),
            "right_outputs_with_events": int((some - wrong).sum()), "of_the_device": f"{cancel * M:.2f}",
            "one_mass_poisson_K": f(poisson), "one_mass_measured_K": f(counts),
            "device": f((S - E) / (C.INSTANCES - E)), "device_silent": f"{(S - E) * M:.1f}",
            "digits": f((dS - dnone - cancel) / (C.INSTANCES - dnone - cancel)),
            "simulated_over_device": f"{p3:.3f}", "device_lo": f"{lo3:.3f}", "device_hi": f"{hi3:.3f}",
            "simulated_over_digits": f"{p4:.3f}", "digits_lo": f"{lo4:.3f}", "digits_hi": f"{hi4:.3f}"})
    # all times: the instance carries its transforms of every time
    silent, law3, law4, wrong = (sum(x[i] for x in pooled) for i in range(4))
    p3, lo3, hi3 = ratio_bootstrap(silent, law3)
    p4, lo4, hi4 = ratio_bootstrap(silent, law4)
    rows.append({"time_t0": "all", "transforms": M * C.INSTANCES * len(C.TAUS), "wrong_outputs": int(wrong.sum()),
                 "silent": int(silent.sum()), "device_silent": f"{law3.sum():.1f}",
                 "simulated_over_device": f"{p3:.3f}", "device_lo": f"{lo3:.3f}", "device_hi": f"{hi3:.3f}",
                 "simulated_over_digits": f"{p4:.3f}", "digits_lo": f"{lo4:.3f}", "digits_hi": f"{hi4:.3f}"})
    return rows


def dependence_table(r):
    rows = []
    for j, tau in enumerate(C.TAUS):
        for i, name in enumerate(RELATIONS):
            n, same = r["pairs"][:, j, i], r["same_sign"][:, j, i]
            uniform, device = r["pairs_uniform"][:, j, i].sum(), r["pairs_device"][:, j, i]
            opposite = device.sum() - r["same_sign_device"][:, j, i].sum()
            p, lo, hi = ratio_bootstrap(n, device)
            rows.append({"time_t0": tau, "pair": name, "pairs": int(n.sum()), "opposite_sign": int((n - same).sum()),
                         "opposite_sign_of_the_device": f"{opposite:.1f}",
                         "over_equal_probabilities": f"{n.sum() / uniform:.2f}",
                         "over_the_device": f"{p:.3f}", "lo": f"{lo:.3f}", "hi": f"{hi:.3f}"})
        for i, name in enumerate(DIGIT_CLASSES):
            n, device = r["pairs_classes"][:, j, i], r["pairs_classes_device"][:, j, i]
            p, lo, hi = ratio_bootstrap(n, device)
            rows.append({"time_t0": tau, "pair": name, "pairs": int(n.sum()),
                         "over_the_device": f"{p:.3f}", "lo": f"{lo:.3f}", "hi": f"{hi:.3f}"})
    return rows


def cancel_table(r):
    """Pairs of events that can cancel in s0: same exponent, opposite signs."""
    rows = []
    for j, tau in enumerate(C.TAUS):
        row = {"time_t0": tau}
        for i, name in enumerate(("same_digit", "other_digits")):
            n, device = r["cancel"][:, j, i], r["cancel_device"][:, j, i]
            p, lo, hi = ratio_bootstrap(n, device)
            row.update({f"{name}": int(n.sum()), f"{name}_of_the_device": f"{device.sum():.1f}",
                        f"{name}_ratio": f"{p:.3f}", f"{name}_lo": f"{lo:.3f}", f"{name}_hi": f"{hi:.3f}"})
        rows.append(row)
    return rows


def mass_table(r):
    A = alphabet(C.CELL_BITS, C.DAC_BITS, C.Q)
    minus = np.searchsorted(A, C.Q - A)
    pooled = r["mass"].sum(axis=(0, 1, 2)) / r["mass"].sum()
    rng = np.random.default_rng(1)
    pick = rng.integers(0, C.INSTANCES, (2000, C.INSTANCES))

    def row(name, stratum, m, model=None):
        """m: instance by value."""
        n = m.sum()
        p = m.sum(0) / n
        b = m[pick].sum(1).astype(float)
        b /= np.maximum(b.sum(1, keepdims=True), 1)
        P2 = (b * b[:, minus]).sum(1)
        sampling = np.abs(b - p).sum(1).mean() / 2            # resampled instances against the mass itself
        return {"time_t0": name, "K": stratum, "events": int(n), "values_seen": int((p > 0).sum()),
                "distance_to_all": f"{np.abs(p - pooled).sum() / 2:.4f}", "of_resampled_instances": f"{sampling:.4f}",
                "distance_to_uniform": f"{np.abs(p - 1 / len(A)).sum() / 2:.4f}",
                "distance_to_the_device": f"{np.abs(p - model.sum(0) / model.sum()).sum() / 2:.4f}" if model is not None else "",
                "P2": f"{(p * p[minus]).sum():.5f}", "lo": f"{np.percentile(P2, 2.5):.5f}", "hi": f"{np.percentile(P2, 97.5):.5f}"}
    rows = [row(t, "all", r["mass"][:, j].sum(1), r["mass_device"][:, j]) for j, t in enumerate(C.TAUS)]
    rows += [row("all", name, r["mass"][:, :, i].sum(1)) for i, (name, _, _) in enumerate(C.STRATA)]
    return rows + [row("all", "all", r["mass"].sum(axis=(1, 2)), r["mass_device"].sum(1))]


def count_table(r):
    """Variance of K inside an instance and between instances, and the events of the device."""
    rows, M = [], C.BATCH
    z = NormalDist().inv_cdf(1 - C.LEVEL)
    rng = np.random.default_rng(2)
    for j, tau in enumerate(C.TAUS):
        K = r["K"][:, j].astype(float)
        mean, var = K.mean(1), K.var(1, ddof=1)
        ok = mean > 0
        stat = (M - 1) * var[ok] / mean[ok]
        n = M - 1
        limit = n * (1 - 2 / (9 * n) + z * np.sqrt(2 / (9 * n))) ** 3      # chi-square, Wilson-Hilferty
        device = r["events_device"][:, j]
        ps, p2 = device / M, r["p_squares"][:, j]
        p, lo, hi = ratio_bootstrap(K.sum(1), device)
        # the test is not exact for small means: rejections of Poisson counts with the same means
        null = np.mean([(((M - 1) * v.var(1, ddof=1) / np.maximum(v.mean(1), 1e-12)) > limit).sum()
                        for v in (rng.poisson(mean[ok][:, None], (int(ok.sum()), M)) for _ in range(C.NULL_REPLICATES))])
        rows.append({"time_t0": tau, "mean_K": f"{K.mean():.4f}", "smallest_instance": f"{mean.min():.4f}",
                     "largest_instance": f"{mean.max():.4f}", "variance_over_mean_pooled": f"{K.var() / K.mean():.3f}",
                     "median_inside_an_instance": f"{np.median(var[ok] / mean[ok]):.3f}",
                     "median_of_the_device": f"{np.median((ps - p2)[ok] / ps[ok]):.3f}",
                     "instances_rejecting_poisson": int((stat > limit).sum()), "of_poisson_counts": f"{null:.1f}",
                     "instances": int(ok.sum()),
                     "share_of_variance_between": f"{mean.var() / K.var():.3f}",
                     "events": int(K.sum()), "events_of_the_device": f"{device.sum():.0f}",
                     "ratio": f"{p:.4f}", "lo": f"{lo:.4f}", "hi": f"{hi:.4f}"})
    return rows


def poisson_interval(n, level=0.99):
    """Central interval of a Poisson count with mean n, by the normal law of its square root."""
    z = NormalDist().inv_cdf(0.5 + level / 2)
    return max(np.sqrt(n) - z / 2, 0) ** 2, (np.sqrt(n) + z / 2) ** 2


def gates(r, tables):
    miss = [row for row in tables["miss"] if row["time_t0"] != "all"]
    same = [row for row in tables["dependence"] if row["pair"] == RELATIONS[0]]
    opposite = sum(row["opposite_sign"] for row in same)
    expected = sum(float(row["opposite_sign_of_the_device"]) for row in same)
    lo, hi = poisson_interval(expected)
    counts = tables["counts"]
    return {"G1_alphabet_and_one_level": int(r["outside"].sum()) == 0 and int(r["largest_level"].max()) == 1,
            "G2_events_of_the_device_within_2_percent": all(abs(float(row["ratio"]) - 1) <= 0.02
                                                            for row in counts if row["time_t0"] >= 40),
            "G3_same_row_and_slice": all(float(row["over_equal_probabilities"]) >= 10 for row in same if row["pairs"] >= 100)
            and lo <= opposite <= hi
            and all(abs(float(row["over_the_device"]) - 1) <= 0.10 for row in same if row["pairs"] >= 1000),
            "G4_law_4_inside_its_paired_interval": sum(float(row["digits_lo"]) <= 1 <= float(row["digits_hi"])
                                                       for row in miss) >= 8}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E6.5", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E6.5", stamp)
    log.info(f"E6.5 run {stamp}" + (" resumed" if a.resume else ""))
    r = simulate(run_dir, log)
    log.info(f"events outside the alphabet: {int(r['outside'].sum())} of {int(r['K'].sum())}; "
             f"events of more than one level: {int(r['several'].sum())}, largest level {int(r['largest_level'].max())}")
    tables = {"miss": miss_table(r), "dependence": dependence_table(r), "cancel": cancel_table(r),
              "mass": mass_table(r), "counts": count_table(r)}
    for name, rows in tables.items():
        keys = list(dict.fromkeys(k for row in rows for k in row))      # rows of a summary lack some columns
        report.table(run_dir, name, [{k: row.get(k, "") for k in keys} for row in rows], log)
    same = [row for row in tables["dependence"] if row["pair"] == RELATIONS[0]]
    expected = sum(float(row["opposite_sign_of_the_device"]) for row in same)
    log.info(f"same row and slice, opposite signs: {sum(row['opposite_sign'] for row in same)}, "
             f"device {expected:.1f}, 99 % interval {' to '.join(f'{v:.1f}' for v in poisson_interval(expected))}")
    g = gates(r, tables)
    for k, v in g.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / n for n in ("E6_5_config.py", "E6_5_event_dependence.py")]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files,
                     {"events_outside": int(r["outside"].sum()), "gates": g})
    log.info("done")


if __name__ == "__main__":
    main()
