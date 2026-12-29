"""E31.2: how long does a calibration last, with reference cells and with a read noise that changes?

E25, E29 and E31.1 calibrate every output line at the moment of the read, and E31.1 finds that one
day after programming the temperature of the read has to be known to a few tenths of a kelvin. No
circuit knows it. Here the calibration is older than the read or was made at another temperature,
and the current of a few reference cells beside the array, divided by their current at the
calibration, gives the factor that all cells have in common. The read noise of a cell is the same
at the calibration and at the read, as in E25, or drawn anew at the read. Beside this stands an
array without a calibration of its lines, whose offset and gain come from the reference cells alone.

Usage:  python experiments/E31.2/E31_2_reference_cells.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)] + [str(HERE.parent / d) for d in ("E31.1", "E31", "E25")]
import E31_1_config as P  # noqa: E402
import E31_2_config as C  # noqa: E402
from E25_measured_devices import TIMES, calibration  # noqa: E402
from E31_1_measured_errors import OMEGA, OUTCOME, CountingModel, fit_lines, warmer  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.decoders import Decoders, outcomes  # noqa: E402
from pcm_ntt.devices import MODELS  # noqa: E402
from pcm_ntt.half_turn import without_half_turn  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.transform import stage_matrix  # noqa: E402

CHECKS = ("three", "rule_7")
E31_1_TIMES = P.ARRAYS["16 rows, 1-bit cells"]["times"]
calibration = lru_cache(None)(calibration)


def reads(dev, target, rng, rng_new):
    """Conductance of cells at every time of E25, with the read noise of E25 (one draw for all times) and with a draw of
    its own at every time. The first draws are those of `conductance` in E25, in its order."""
    gp = dev.program(target, rng.standard_normal(target.shape))
    nu, eta, kept, new = dev.drift_nu(target, rng.standard_normal(target.shape)), rng.standard_normal(target.shape), [], []
    for t in TIMES:
        rel = (t + dev.t0_s) / dev.t0_s
        G = dev.drifted(gp, nu, rel)
        kept.append(dev.read(gp, G, rel, eta))
        new.append(dev.read(gp, G, rel, rng_new.standard_normal(target.shape)))
    return kept, new


def arrays(model, device, rows, k):
    """The cells of instance k (16 rows: of E31.1) at every time, for both read noises: conductances (noise, time, slice),
    their activation energies, and the mean conductance of the lowest and the highest level of many cells at every time."""
    d = C.DEVICES.index(device)
    rng, rng_new = np.random.default_rng([P.SEED, P.CELLS, rows, d, k]), np.random.default_rng([C.SEED, 1, rows, d, k])
    cal, G = calibration(device, C.CELL_BITS), {x: [[] for _ in TIMES] for x in C.NOISE}
    for w in model.slices:
        for noise, at in zip(C.NOISE, reads(MODELS[device], w.astype(float), rng, rng_new)):
            for j, g in enumerate(at):
                G[noise][j].append(g)
    rng, xi = np.random.default_rng([P.SEED, P.ADDED, rows, k]), []
    for w in model.slices:                                             # the draws of E31.1 in its order
        rng.random(w.shape)
        xi.append(rng.standard_normal(w.shape))
        rng.standard_normal(w.shape[0])
    return G, xi, [m[0] for m in cal], [m[1] for m in cal]


def reference_cells(device, rows, k):
    """Reference cells of the lowest and the highest level at every time, for both read noises: conductances
    (noise, time, level by cell), and their activation energies."""
    d, m = C.DEVICES.index(device), max(C.REFERENCE_CELLS)
    rng, rng_new = np.random.default_rng([C.SEED, 2, rows, d, k]), np.random.default_rng([C.SEED, 3, rows, d, k])
    target = np.repeat(np.array([[0.0], [1.0]]), m, axis=1)
    return dict(zip(C.NOISE, reads(MODELS[device], target, rng, rng_new))), rng.standard_normal(target.shape)


def one_instance(args):
    rows, device, k, out = args
    path = Path(out) / f"{rows}_{device}_{k:03d}.npz"
    if path.exists():
        return
    q = C.Q
    model = CountingModel(stage_matrix(rows, q, OMEGA, C.N), q, C.CELL_BITS, 1)
    dec = Decoders(rows, q, pow(OMEGA, C.N // rows, q))
    inA = np.zeros(q, dtype=bool)
    inA[alphabet(C.CELL_BITS, 1, q)] = True
    G, xi, lo, hi = arrays(model, device, rows, k)
    ref, ref_xi = reference_cells(device, rows, k)
    fits, inputs = {}, {}
    rec = {"events": np.zeros(len(C.CASES), dtype=np.int64), "wrong": np.zeros(len(C.CASES), dtype=np.int64),
           "factor_error": np.full(len(C.CASES), np.nan), "outcomes": np.zeros((len(C.CASES), len(CHECKS), 6), dtype=np.int64)}
    nothing = [np.zeros(rows) for _ in range(model.Kw)]
    for i, (cal_at, read_at, kelvin, noise, how) in enumerate(C.CASES):
        b = C.TIMES[read_at]
        if b not in inputs:
            # the inputs of E31.1 at its times
            j = E31_1_TIMES.index(TIMES[b]) if TIMES[b] in E31_1_TIMES else 10 + b
            x = np.random.default_rng([P.INPUT_SEED, rows, C.DEVICES.index(device), k, j]).integers(0, q, (rows, C.BATCH))
            inputs[b] = x, model.sums([x] * model.Kw)
        x, right = inputs[b]
        warm = [g * warmer(kelvin, z) for g, z in zip(G[noise][b], xi)]
        if how in C.LINES:                                             # every line fitted to its own cells at the calibration
            a = C.TIMES[cal_at]
            if a not in fits:
                fits[a] = [fit_lines(g, w, np.ones(w.shape, dtype=bool), lo[a], hi[a], 1) for g, w in zip(G["kept"][a], model.slices)]
            known = warmer(kelvin) * (hi[b] / hi[a])                   # what cells of the highest level have in common
            factor = {"none": 1.0, "known": known}.get(how)
            if factor is None:
                m = int(how.split()[0])
                factor = (ref[noise][b][1, :m] * warmer(kelvin, ref_xi[1, :m])).mean() / ref["kept"][a][1, :m].mean()
            rec["factor_error"][i] = factor / known - 1
            D = [(g / factor - start[:, None]) / gain[:, None] - w for g, w, (start, gain) in zip(warm, model.slices, fits[a])]
        else:                                                          # one offset and one gain for the array, at the read
            low, high = lo[b] * warmer(kelvin), hi[b] * warmer(kelvin)
            if how != "population":
                m = int(how.split()[0])
                low, high = (ref[noise][b][:, :m] * warmer(kelvin, ref_xi[:, :m])).mean(axis=1)
            rec["factor_error"][i] = (high - low) / ((hi[b] - lo[b]) * warmer(kelvin)) - 1
            D = [(g - low) / (high - low) - w for g, w in zip(warm, model.slices)]
        e, count = model.errors_with(D, [x] * model.Kw, right, nothing, 0.0, None, inA)
        S = dec.syndromes(e, 4)
        five = dec.decide(S, "peterson", None, inA)
        rec["events"][i], rec["wrong"][i] = count[0], e.any(axis=0).sum()
        for c, found in enumerate((dec.decide(S[:3]), without_half_turn(S, *five))):
            rec["outcomes"][i, c] = np.bincount(outcomes(e, *found, q), minlength=6)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **rec)
    tmp.rename(path)


def compare(device, z, log):
    """R0, 16 rows: the cases of E31.1 again (calibration at the read, and 5 K with the known factor), instance by instance."""
    names = list(P.CASE_SETS["all"])
    with np.load(runs.ROOT / C.E31_1_RUN / "records" / "instances.npz") as r:
        theirs = r[f"0_{C.DEVICES.index(device)}_wrong"][:len(z["wrong"])]      # its first array, 16 rows
    ok = P.ARRAYS["16 rows, 1-bit cells"]["batch"] == C.BATCH
    for j, t in enumerate(("0", "1 day", "1 year")):
        for label, case in (("none", (t, t, 0.0, "kept", "none")), ("5 K warmer, common factor known", (t, t, 5.0, "kept", "known"))):
            a, b = z["wrong"][:, C.CASES.index(case)], theirs[:, j, names.index(label)]
            ok &= np.array_equal(a, b)
            log.info(f"R0 {device}, {t}, {label}: {a.sum()} wrong products, {b.sum()} in E31.1")
    return ok


def table(n, device, z):
    rows, per = [], np.full(len(z["wrong"]), C.BATCH, dtype=float)
    size = int(per.sum())
    for i, (a, b, dt, noise, how) in enumerate(C.CASES):
        row = {"rows": n, "device": device, "lines_calibrated": a or "no", "read": b, "kelvin": f"{dt:g}",
               "read_noise": noise if a else "",
               "factor": how, "factor_error_rms": f"{np.sqrt((z['factor_error'][:, i] ** 2).mean()):.4f}", "products": size,
               "events_per_product": f"{z['events'][:, i].sum() / size:.4g}", "wrong_share": f"{z['wrong'][:, i].sum() / size:.4f}"}
        for c, check in enumerate(CHECKS):
            o = z["outcomes"][:, i, c]
            p, lo, hi = ratio_bootstrap(o[:, 0] + o[:, 1], per)
            s = dict(zip(OUTCOME, o.sum(axis=0)))
            row.update({f"{check}_delivered_right": f"{p:.4f}", f"{check}_lo": f"{lo:.4f}", f"{check}_hi": f"{hi:.4f}",
                        f"{check}_rejected": int(s["rejected"]), f"{check}_silent": int(s["silent"]),
                        f"{check}_wrong_repair": int(s["wrong_repair"])})
        rows.append(row)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E31.2", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E31.2", stamp)
    log.info(f"E31.2 run {stamp}" + (" resumed" if a.resume else ""))
    for d in ("partial", "records"):
        (run_dir / d).mkdir(exist_ok=True)
    part = run_dir / "partial"
    jobs = [(n, d, k, str(part)) for n in C.ROWS for d in C.DEVICES for k in range(C.INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for i, _ in enumerate(ex.map(one_instance, jobs, chunksize=2), 1):
            if i % C.INSTANCES == 0:
                log.info(f"arrays done: {i // C.INSTANCES} of {len(C.ROWS) * len(C.DEVICES)}")
    rows, rec, same = [], {}, True
    for n in C.ROWS:
        for device in C.DEVICES:
            got = [dict(np.load(part / f"{n}_{device}_{k:03d}.npz")) for k in range(C.INSTANCES)]
            z = {name: np.array([g[name] for g in got]) for name in got[0]}
            rec.update({f"{n}_{device}_{name}": v for name, v in z.items()})
            if n == 16:
                same &= compare(device, z, log)
            rows += table(n, device, z)
    report.table(run_dir, "reads", rows, log)
    np.savez_compressed(run_dir / "records" / "instances.npz", **rec)
    find = {tuple(r[k] for k in ("rows", "device", "lines_calibrated", "read", "kelvin", "read_noise", "factor")):
            float(r["rule_7_delivered_right"]) for r in rows}
    loss = {key: v - find[key[:6] + ("64 reference cells",)] for key, v in find.items()
            if key[6] == "known" and key[5] == "kept" and key[4] in ("0", "5") and v >= C.G2_GOOD}
    log.info(f"64 reference cells against the known factor, read noise kept, 0 or 5 K, where that delivers {C.G2_GOOD} or more:"
             f" {len(loss)} cases, largest loss {max(loss.values()):.4f}")
    gates = {"R0_cases_of_E31_1": bool(same),
             "G1_nothing_wrong_passes_four_references": all(r["rule_7_silent"] == 0 and r["rule_7_wrong_repair"] == 0 for r in rows),
             "G2_64_reference_cells_do_as_the_known_factor": max(loss.values()) <= C.G2_LOSS}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    total = sum(r["products"] for r in rows)
    wrong = sum(int(v[:, :].sum()) for name, v in rec.items() if name.endswith("_wrong"))
    log.info(f"{total} products, {wrong} of them wrong; one-sided 95 % limit for a count of 0 among the wrong ones:"
             f" {exact_interval(0, wrong)[1]:.1e}")
    files = [HERE / f for f in ("E31_2_config.py", "E31_2_reference_cells.py")]
    files += [HERE.parent / d / f for d, f in (
        ("E31.1", "E31_1_config.py"), ("E31.1", "E31_1_measured_errors.py"), ("E31", "E31_config.py"), ("E31", "E31_other_errors.py"),
        ("E25", "E25_config.py"), ("E25", "E25_measured_devices.py"))]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
