"""E19.1: the miss probability of storage geometries and drift spreads whose events leave the alphabet.

The derivation of the alphabet assumes decisions that are wrong by one level. Where residuals
cross more levels the values leave it, and the return of the miss probability to 1/q has to be
shown for what is really there: by the characteristic sum of the measured values, which holds
for any mass, and by counting, by time and by the number of events K of a transform.

Usage:  python experiments/E19.1/E19_1_outside_the_alphabet.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E19_1_config as C  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.crossbar import NU_STD  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel, matches_crossbar  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

NAMES = list(C.CASES)


def model_of(case):
    cell, dac, spread = C.CASES[case]
    return TraceModel(ntt_matrix(C.N, C.Q, find_nth_root_of_unity(C.N, C.Q)), C.Q, cell, dac, nu_std=spread * NU_STD)


def times_of(case):
    """The six times of every case, then the early ones; the inputs of a time follow its position."""
    return C.TAUS + C.EARLY.get(case, [])


def transforms(model, D, x):
    """Events, output errors and mass of the contributions, without a list of the events."""
    q, B = C.Q, x.shape[1]
    e, K, several = np.zeros((C.N, B), dtype=np.int64), np.zeros(B, dtype=np.int64), 0
    mass, digit = np.zeros(q, dtype=np.int64), (1 << model.dac_bits) - 1
    for d in range(model.Kx):
        xd = (x >> (model.dac_bits * d) & digit).astype(np.float64)
        for s in range(model.Kw):
            level = np.rint(D[s] @ xd).astype(np.int64)
            hit = level != 0
            K += hit.sum(axis=0)
            e += level * model.weight[s, d]
            v, c = np.unique(level[hit], return_counts=True)
            np.add.at(mass, v * model.weight[s, d] % q, c)
            several += int(c[np.abs(v) > 1].sum())
    return K, e % q, mass, several


def one_instance(args):
    case, k, batch, out = args
    path = Path(out) / f"case_{NAMES.index(case)}_instance_{k:03d}.npz"
    if path.exists():
        return
    model, r = model_of(case), {n: [] for n in ("K", "weight", "s0", "mass", "several")}
    nu = model.instance(C.FIRST_SEED + k)
    for j, tau in enumerate(times_of(case)):
        x = np.random.default_rng([C.INPUT_SEED, NAMES.index(case), k, j]).integers(0, C.Q, (C.N, batch))
        K, e, mass, several = transforms(model, model.residuals(nu, float(tau)), x)
        for n, v in (("K", K), ("weight", np.count_nonzero(e, axis=0)), ("s0", e.sum(axis=0) % C.Q),
                     ("mass", mass), ("several", several)):
            r[n].append(v)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **{n: np.array(v) for n, v in r.items()})
    tmp.rename(path)


def check_r0(log):
    """R0: at every case and time, the batch against the list of events of the trace model and
    the output errors against the converter-level model."""
    x = np.random.default_rng([C.INPUT_SEED, 999]).integers(0, C.Q, (C.N, C.R0_INPUTS))
    for case in NAMES:
        model, events = model_of(case), []
        nu = model.instance(C.FIRST_SEED)
        same = True
        for tau in times_of(case):
            D = model.residuals(nu, float(tau))
            ev = model.run(D, x)
            K, e, mass, several = transforms(model, D, x)
            same &= np.array_equal(K, np.bincount(ev[0], minlength=C.R0_INPUTS))
            same &= np.array_equal(e, model.output_error(ev, C.R0_INPUTS))
            same &= np.array_equal(mass, np.bincount(model.values(*ev[2:]), minlength=C.Q))
            same &= several == int((np.abs(ev[4]) > 1).sum())
            same &= matches_crossbar(model, C.FIRST_SEED, float(tau), x)
            events.append(len(ev[0]))
        log.info(f"R0 {case}: batch equals the trace model and the converter-level model at every time, "
                 f"{C.R0_INPUTS} inputs, events compared {' '.join(map(str, events))}: {same}")
        assert same


def simulate(run_dir, log):
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    check_r0(log)
    jobs = [(c, k, C.BATCH, str(part)) for c in NAMES for k in range(C.INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(one_instance, jobs), 1):
            if n % C.INSTANCES == 0:
                log.info(f"cases done: {n // C.INSTANCES} of {len(NAMES)}")
    r = []
    for i in range(len(NAMES)):
        c = {}
        for k in range(C.INSTANCES):
            with np.load(part / f"case_{i}_instance_{k:03d}.npz") as z:
                for n in z.files:
                    c.setdefault(n, []).append(z[n])
        r.append({n: np.array(v) for n, v in c.items()})            # instance, time, ...
    (run_dir / "records").mkdir(exist_ok=True)
    np.savez_compressed(run_dir / "records" / "transforms.npz",
                        **{f"case_{i}_{n}": v for i, c in enumerate(r) for n, v in c.items()})
    return r


# ------------------------------------------------------------------ tables
def law(K, mass):
    """Miss probability for independent draws from the mass, with the distribution of K of these
    transforms (those with K >= 1); K: transforms, mass: counts over the residues."""
    n = mass.sum()
    if not n or not (K > 0).any():
        return float("nan")
    phi = np.fft.fft(mass / n)
    k, c = np.unique(K[K > 0], return_counts=True)
    return float(sum(p * phi ** int(b) for p, b in zip(c / c.sum(), k)).real.mean())


def rates(wrong, silent):
    p, lo, hi = ratio_bootstrap(silent, wrong) if wrong.sum() else (float("nan"),) * 3
    elo, ehi = exact_interval(int(silent.sum()), int(wrong.sum())) if wrong.sum() else (float("nan"),) * 2
    q = C.Q
    return {"wrong_outputs": int(wrong.sum()), "silent": int(silent.sum()), "expected_at_1_over_q": f"{wrong.sum() / q:.1f}",
            "rate_times_q": f"{p * q:.3f}", "lo": f"{lo * q:.3f}", "hi": f"{hi * q:.3f}",
            "exact_lo": f"{elo * q:.3f}", "exact_hi": f"{ehi * q:.3f}"}


def row(name, tau, K, w, s0, mass, several, A, per_instance_mass=None):
    """One line for arrays (instance, transform)."""
    q, n = C.Q, int(mass.sum())
    wrong, silent = (w > 0).sum(1), ((w > 0) & (s0 == 0)).sum(1)
    out = {"case": name, "time_t0": tau, "alphabet": len(A), "transforms": K.size, "events": n,
           "mean_K": f"{K.mean():.2f}", "smallest_K": int(K.min()),
           "wrong_decisions": "",
           "events_over_one_level": f"{several / n:.4f}" if n else "",
           "events_outside": f"{1 - mass[A].sum() / n:.4f}" if n else "",
           "outside_not_over_several": bool(n - mass[A].sum() <= several),
           "distinct_values": int((mass > 0).sum())}
    phi = np.fft.fft(mass / n) if n else np.zeros(q)
    top = float(np.abs(phi[1:]).max())
    out.update({"largest_phi": f"{top:.4f}", "bound_at_smallest_K": f"{(q - 1) * top ** int(K.min()):.2e}",
                "one_mass_law_times_q": f"{law(K.ravel(), mass) * q:.3f}"})
    out.update(rates(wrong, silent))
    # the same law for each instance, with its own mass and K; where every transform has 100
    # events or more it is 1/q to far more digits than any count resolves
    if per_instance_mass is not None and K.min() < 100:
        expected = np.array([law(K[k], per_instance_mass[k]) * wrong[k] for k in range(len(K))])
        ok = np.isfinite(expected)
        p, lo, hi = ratio_bootstrap(silent[ok], expected[ok])
        out.update({"law_per_instance_silent": f"{expected[ok].sum():.1f}", "simulated_over_law_per_instance": f"{p:.3f}",
                    "law_lo": f"{lo:.3f}", "law_hi": f"{hi:.3f}"})
    else:
        out.update({"law_per_instance_silent": "", "simulated_over_law_per_instance": "", "law_lo": "", "law_hi": ""})
    return out


def tables(r):
    by_time, by_k, pooled, high = [], [], [], {}
    for i, case in enumerate(NAMES):
        cell, dac, _ = C.CASES[case]
        A, c, T = alphabet(cell, dac, C.Q), r[i], times_of(case)
        decisions = C.N * model_of(case).weight.size                 # converter decisions of one transform
        for j in np.argsort(T):
            line = row(case, T[j], c["K"][:, j], c["weight"][:, j], c["s0"][:, j], c["mass"][:, j].sum(0),
                       c["several"][:, j].sum(), A, c["mass"][:, j])
            line["wrong_decisions"] = f"{line['events'] / (line['transforms'] * decisions):.4f}"
            by_time.append(line)
        # the times at which no transform has fewer than 100 events
        full = [j for j in range(len(T)) if c["K"][:, j].min() >= 100]
        if full:
            get = lambda n: c[n][:, full].reshape(C.INSTANCES, -1)  # noqa: E731
            line = row(case, ", ".join(f"{T[j]:g}" for j in sorted(full, key=lambda j: T[j])), get("K"), get("weight"),
                       get("s0"), c["mass"][:, full].sum((0, 1)), c["several"][:, full].sum(), A)
            line.pop("wrong_decisions")
            pooled.append(line)
        # by the number of events of a transform, all times of the case
        K, w, s0 = (c[n].reshape(C.INSTANCES, -1) for n in ("K", "weight", "s0"))
        for lo, hi in C.K_STRATA:
            m = (K >= lo) & (K <= hi)
            if not m.any():
                continue
            by_k.append({"case": case, "K_from": lo, "K_to": hi if hi < 10 ** 9 else "", "transforms": int(m.sum()),
                         **rates(((w > 0) & m).sum(1), ((w > 0) & (s0 == 0) & m).sum(1))})
        m = K >= 100
        high[case] = (((w > 0) & m).sum(1), ((w > 0) & (s0 == 0) & m).sum(1))
    tested = [case for case in NAMES if high[case][0].sum() >= 1000]
    level = 1 - 0.05 / len(tested)
    hundred = []
    for case in tested:
        wrong, silent = high[case]
        elo, ehi = exact_interval(int(silent.sum()), int(wrong.sum()), level)
        hundred.append({"case": case, **rates(wrong, silent), "level": f"{level:.4f}",
                        "corrected_lo": f"{elo * C.Q:.3f}", "corrected_hi": f"{ehi * C.Q:.3f}"})
    wrong = sum(high[c][0] for c in tested)
    silent = sum(high[c][1] for c in tested)
    total = [{"cases": len(tested), **rates(wrong, silent)}]
    return by_time, by_k, pooled, hundred, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E19.1", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E19.1", stamp)
    log.info(f"E19.1 run {stamp}" + (" resumed" if a.resume else ""))
    r = simulate(run_dir, log)
    by_time, by_k, pooled, hundred, total = tables(r)
    for name, rows in (("by_time", by_time), ("by_K", by_k), ("hundred_or_more_events_at_every_time", pooled),
                       ("hundred_or_more_events", hundred), ("all_cases", total)):
        keys = list(dict.fromkeys(k for x in rows for k in x))
        report.table(run_dir, name, [{k: x.get(k, "") for k in keys} for x in rows], log)
    inside = lambda x, a, b: float(x[a]) <= 1 <= float(x[b])  # noqa: E731
    gates = {"G1_every_case_at_1_over_q_from_100_events": len(hundred) > 0
             and all(inside(x, "corrected_lo", "corrected_hi") for x in hundred),
             "G2_all_cases_at_1_over_q_from_100_events": inside(total[0], "lo", "hi")}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    full = [x for x in by_time if x["smallest_K"] >= 100]
    log.info(f"largest bound (q - 1) m^K at the smallest K, times with 100 events or more in every transform: "
             f"{max(float(x['bound_at_smallest_K']) for x in full):.1e}")
    log.info(f"events outside the alphabet never more than events over one level: "
             f"{all(x['outside_not_over_several'] for x in by_time)}")
    files = [HERE / "E19_1_config.py", HERE / "E19_1_outside_the_alphabet.py"]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
