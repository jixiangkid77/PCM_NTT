"""E31.1: do the results of E31 hold on every fitted device, and with sizes taken from the literature?

E31 puts its errors on one device at one time, takes the line resistance and the change of
temperature as free numbers, and scales them until the array fails. Here the errors sit on the
three fitted devices of E25 at three times after programming. The wire has the 0.35 ohm from
cell to cell of Rasch et al., and ten and a hundred times that, in a network of the conductances
that the cells have at the time of the read. A warmer array follows the activation energy that
Giannopoulos et al. give, without the factor that all cells share taken out, and with it, for the
right temperature and for one that is a little off. Arrays of 16, 32, 64
and 256 rows, and arrays of cells without any deviation, show which size the wire allows. Every
wrong product goes to three references, to rule 5 with four, and to rule 7, which is rule 5
without the pairs of equal values half a turn apart.

Usage:  python experiments/E31.1/E31_1_measured_errors.py [--smoke] [--resume RUN]
"""
import argparse
import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E31"), str(HERE.parent / "E25")]
import E31_1_config as C  # noqa: E402
from E25_measured_devices import TIMES, calibration, conductance, deviations  # noqa: E402
from E31_other_errors import NoisyModel, line_response  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.checker import Checker  # noqa: E402
from pcm_ntt.decoders import Decoders, outcomes  # noqa: E402
from pcm_ntt.devices import MODELS  # noqa: E402
from pcm_ntt.half_turn import without_half_turn  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, stage_matrix  # noqa: E402

OMEGA = find_nth_root_of_unity(C.N, C.Q)
OUTCOME = ("right", "repaired", "rejected", "silent", "wrong_repair", "false_alarm")      # decoders.outcomes
CHECKS = ("three", "rule_5", "rule_7")


class CountingModel(NoisyModel):
    """The model of E31 with the errors added up on the way: an array under a long wire has too many events for a list."""

    def errors_with(self, D, x, right, offset, noise, rng, inA):
        """Errors of the outputs mod q; events, events of more than one level, events with a value outside A."""
        top = (1 << self.adc_bits) - 1
        each = np.arange(-top, top + 1)
        e, count = np.zeros(x[0].shape, dtype=np.int64), np.zeros(3, dtype=np.int64)
        for d in range(self.Kx):
            for s in range(self.Kw):
                R = D[s] @ ((x[s] >> d) & 1).astype(np.float64) + offset[s][:, None]
                if noise:
                    R += noise * rng.standard_normal(R.shape)
                level = np.clip(right[d][s] + np.rint(R), 0, top).astype(np.int64) - right[d][s]
                often = np.bincount(level.ravel() + top, minlength=2 * top + 1)          # how often every level occurs
                often[top] = 0
                if often.any():
                    e += level * int(self.weight[s, d])
                    count += often.sum(), often[np.abs(each) > 1].sum(), often[~inA[self.values(s, d, each)]].sum()
        return e % self.q, count


def warmer(kelvin, xi=0.0):
    """Factor on a conductance after a rise of the temperature; xi: standard normal, one per cell (0: the common factor)."""
    return np.exp((C.E_A + C.E_A_SPREAD * xi) * (1 / C.T_0 - 1 / (C.T_0 + kelvin)) / C.K_B)


def fit_lines(G, w, keep, lo, hi, top):
    """Offset and gain of every line from the cells in `keep`, by the rule `two-point, per line` of E25.

    G: conductances behind the wires, w: target levels, lo and hi: mean conductance of the lowest and the
    highest level of many cells. A line of one level takes the gain from its own cells and the offset
    from lo if that level is above 0, else the offset from its own cells and the gain from lo and hi.
    """
    n, u = keep.sum(axis=1), w / top
    mean, g = (u * keep).sum(axis=1) / n, (G * keep).sum(axis=1) / n
    du = (u - mean[:, None]) * keep
    var = (du ** 2).sum(axis=1)
    fit, on = var > 1e-12, mean > 0
    gain = np.where(fit, (du * (G - g[:, None])).sum(axis=1) / np.where(fit, var, 1),
                    np.where(on, (g - lo) / np.where(on, mean, 1), hi - lo))
    return np.where(fit, g - gain * mean, np.where(on, lo, g)), gain


def base(model, a, device, k):
    """For every time: conductances of the cells (relative to g_max, one matrix per slice), and lo and hi."""
    top = (1 << a["bits"]) - 1
    if device == "ideal cells":
        return [([w / top for w in model.slices], 0.0, 1.0)]
    if device == "drift model of E1":
        nu = model.instance(C.SEED * 10 + k)
        return [([(w + d) / top for w, d in zip(model.slices, model.residuals(nu, t))], 0.0, 1.0) for t in a["times"]]
    rng = np.random.default_rng([C.SEED, C.CELLS, a["rows"], C.ARRAYS["16 rows, 1-bit cells"]["devices"].index(device), k])
    cal, G = calibration(device, a["bits"]), [[] for _ in TIMES]
    for w in model.slices:
        for j, g in enumerate(conductance(MODELS[device], w / top, rng)):
            G[j].append(g)
    return [(G[j], cal[j][0], cal[j][top]) for j, t in enumerate(TIMES) if t in a["times"]]


def lines(model, a, k):
    """The input line and its slice, and the output line (row and slice), that die in instance k."""
    rng = np.random.default_rng([C.SEED, C.DEAD, a["rows"], k])
    return tuple(int(rng.integers(n)) for n in (a["rows"], model.Kw, a["rows"], model.Kw))


def with_errors(model, a, state, case, g_max, dead, k):
    """Deviations of the cells in levels, the offset of every line, the noise of a read, the largest share of its
    current that a cell loses in the wires, the number of stuck cells."""
    (G, lo, hi), top, D, offset, loss, stuck = state, (1 << a["bits"]) - 1, [], [], 0.0, 0
    rng = np.random.default_rng([C.SEED, C.ADDED, a["rows"], k])
    r = case.get("ohm", 0.0) * case.get("g_max", g_max) * 1e-6
    for w, g in zip(model.slices, G):
        u, xi, shift = rng.random(w.shape), rng.standard_normal(w.shape), rng.standard_normal(w.shape[0])
        p = case.get("stuck", 0.0)
        low, high = u < p / 2, u > 1 - p / 2
        g = np.where(low, lo, np.where(high, hi, np.maximum(g, 0)))
        seen = line_response(g, r) if r else g                         # behind the wires
        if r:
            on = (w > 0) & (g > 0)
            loss = max(loss, (1 - seen[on] / g[on]).max())
        start, gain = fit_lines(seen, w, ~(low | high), lo, hi, top)
        if case.get("kelvin"):                                         # every cell, and with it the network
            g = g * warmer(case["kelvin"], xi)
            seen = line_response(g, r) if r else g
            if case.get("common"):
                seen = seen / warmer(case["kelvin"] - case.get("off", 0.0))
        D.append((seen - start[:, None]) / gain[:, None] * top - w)
        offset.append(case.get("offset", 0.0) * shift)
        stuck += int((low | high).sum())
    if case.get("dead_output"):
        D[dead[3]][dead[2]] = -model.slices[dead[3]][dead[2]].astype(float)          # the converter reads 0
    return D, offset, case.get("noise", 0.0), loss, stuck


def one_instance(args):
    name, device, k, out = args
    a, q = C.ARRAYS[name], C.Q
    path = Path(out) / f"{list(C.ARRAYS).index(name)}_{a['devices'].index(device)}_{k:03d}.npz"
    if path.exists():
        return
    n, cases = a["rows"], C.CASE_SETS[a["cases"]]
    model = CountingModel(stage_matrix(n, q, OMEGA, C.N), q, a["bits"], 1)
    w = pow(OMEGA, C.N // n, q)
    chk, dec, A = Checker(n, q, w), Decoders(n, q, w), alphabet(a["bits"], 1, q)
    inA = np.zeros(q, dtype=bool)
    inA[A] = True
    dead = lines(model, a, k)
    g_max = MODELS[device].g_max_uS if device in MODELS else 0.0
    keys = ("events", "several", "outside", "wrong", "weight", "stuck")
    shape = (len(a["times"]), len(cases))
    rec = {**{key: np.zeros(shape, dtype=np.int64) for key in keys}, "loss": np.zeros(shape),
           "at_least": np.zeros(shape + (3,), dtype=np.int64), "outcomes": np.zeros(shape + (len(CHECKS), 6), dtype=np.int64)}
    for j, state in enumerate(base(model, a, device, k)):
        x = np.random.default_rng([C.INPUT_SEED, n, a["devices"].index(device), k, j]).integers(0, q, (n, a["batch"]))
        right = model.sums([x] * model.Kw)
        for i, case in enumerate(cases.values()):
            D, offset, noise, loss, stuck = with_errors(model, a, state, case, g_max, dead, k)
            seen, sums = [x] * model.Kw, right
            if case.get("dead_input"):
                lost = np.zeros_like(x)
                lost[dead[0]] = x[dead[0]]
                seen[dead[1]] = x - lost
                sums = model.sums(seen)
            e, count = model.errors_with(D, seen, sums, offset, noise, np.random.default_rng(
                [C.NOISE_SEED, n, a["devices"].index(device), k, j, i]), inA)
            if case.get("dead_input"):
                e = (e - (model.slices[dead[1]].astype(np.int64) << (a["bits"] * dead[1])) @ lost) % q
            S, weight = dec.syndromes(e, 4), np.count_nonzero(e, axis=0)
            v, i_, val = chk.decide(S[:3], "all")
            five = dec.decide(S, "peterson", None, inA)
            found = {"three": (v, np.stack([i_, np.full_like(i_, -1)]), np.stack([val, np.zeros_like(val)])),
                     "rule_5": five, "rule_7": without_half_turn(S, *five)}
            for key, value in zip(keys, (*count, (weight > 0).sum(), weight.sum(), stuck)):
                rec[key][j, i] = value
            rec["loss"][j, i] = loss
            rec["at_least"][j, i] = [(weight >= m).sum() for m in (3, 4, 5)]
            for c, check in enumerate(CHECKS):
                rec["outcomes"][j, i, c] = np.bincount(outcomes(e, *found[check], q), minlength=6)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, dead=np.array(dead), **rec)
    tmp.rename(path)


def table(name, device, z):
    a, rows = C.ARRAYS[name], []
    n, q, pairs = a["rows"], C.Q, len(alphabet(a["bits"], 1, C.Q)) ** 2
    per, size = np.full(len(z["wrong"]), a["batch"], dtype=float), len(z["wrong"]) * a["batch"]
    for j, t in enumerate(a["times"]):
        for i, label in enumerate(C.CASE_SETS[a["cases"]]):
            s = {key: v[:, j, i].sum(axis=0) for key, v in z.items() if key not in ("dead", "loss")}
            wrong, events = int(s["wrong"]), int(s["events"])
            share, lo, hi = ratio_bootstrap(z["wrong"][:, j, i], per)
            row = {"array": name, "device": device, "time_s": f"{t:g}", "errors": label, "products": size,
                   "events_per_product": f"{events / size:.4g}", "events_over_one_level": f"{s['several'] / max(events, 1):.4g}",
                   "events_outside_A": f"{s['outside'] / max(events, 1):.4g}", "stuck_cells": int(s["stuck"]),
                   "largest_loss_of_a_cell": f"{z['loss'][:, j, i].max():.3g}", "wrong_products": wrong,
                   "wrong_share": f"{share:.4g}", "wrong_lo": f"{lo:.4g}", "wrong_hi": f"{hi:.4g}",
                   "wrong_coefficients": f"{s['weight'] / max(wrong, 1):.3g}"}
            for c, check in enumerate(CHECKS):
                o = dict(zip(OUTCOME, (int(v) for v in s["outcomes"][c])))
                good = z["outcomes"][:, j, i, c, 0] + z["outcomes"][:, j, i, c, 1]
                p, lo, hi = ratio_bootstrap(good, per)
                refs = 3 if check == "three" else 4
                taken = n * (q - 1) + (n * (n - 1) // 2 * pairs if refs == 4 else 0)     # one error; two with values in A
                row.update({f"{check}_{key}": o[key] for key in OUTCOME[1:]})
                row.update({f"{check}_delivered_right": f"{p:.4f}", f"{check}_right_lo": f"{lo:.4f}",
                            f"{check}_right_hi": f"{hi:.4f}",
                            f"{check}_delivered_wrong_hi": f"{exact_interval(o['silent'] + o['wrong_repair'], size)[1]:.3g}",
                            f"{check}_wrong_repairs_uniform": f"{s['at_least'][0] * taken / q ** refs:.3g}"})
            rows.append(row)
    return rows


def against_e29(rows):
    """Share of wrong products of 16 rows without an added error, beside the sub-transforms of E29 (other seeds)."""
    with open(report.latest("E29") / "system.csv", encoding="utf-8") as f:
        theirs = {(r["device"], r["time"]): r for r in csv.DictReader(f)
                  if r["radix"] == "16" and r["scheme"] == "no check" and r["calibration"] == "two-point, per line"}
    out = []
    for r in rows:
        if r["array"].startswith("16 rows") and r["errors"] == "none" and r["device"] in MODELS:
            t = theirs[r["device"], {"0": "0", "86400": "1 day", "3.1536e+07": "1 year"}[r["time_s"]]]
            blocks = int(t["blocks_per_transform"])
            out.append({"device": r["device"], "time": t["time"], "wrong_share": r["wrong_share"], "lo": r["wrong_lo"],
                        "hi": r["wrong_hi"], "wrong_share_E29": f"{float(t['erroneous_blocks_per_transform']) / blocks:.4g}",
                        "events_per_product": r["events_per_product"],
                        "events_E29": f"{float(t['events_per_transform']) / blocks:.4g}"})
    return out


def same_as_e25(log):
    """R0: without an added error the deviations are those of E25 with a calibration of every line."""
    worst = 0.0
    a = {**C.ARRAYS["16 rows, 1-bit cells"], "times": list(TIMES)}
    model = NoisyModel(stage_matrix(16, C.Q, OMEGA, C.N), C.Q, 1, 1)
    for d, device in enumerate(a["devices"]):
        rng = np.random.default_rng([C.SEED, C.CELLS, 16, d, 0])
        theirs = deviations(model, device, 1, calibration(device, 1), rng, "two-point, per line", None)
        for state, D in zip(base(model, a, device, 0), theirs):
            mine = with_errors(model, a, state, {}, MODELS[device].g_max_uS, (0, 0, 0, 0), 0)[0]
            worst = max(worst, max(np.abs(m - t).max() for m, t in zip(mine, D)))
    log.info(f"R0: largest difference from the deviations of E25, levels: {worst:.2g}")
    return worst < 1e-9


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for key, v in C.SMOKE.items():
            setattr(C, key, v)
    run_dir, stamp = runs.new_run("E31.1", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E31.1", stamp)
    log.info(f"E31.1 run {stamp}" + (" resumed" if a.resume else "") + ": errors with sizes of the literature, fitted devices")
    r0 = same_as_e25(log)
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    count = {name: min(C.SMOKE_INSTANCES or v["instances"], v["instances"]) for name, v in C.ARRAYS.items()}
    jobs = [(name, device, k, str(part)) for name, v in C.ARRAYS.items() for device in v["devices"] for k in range(count[name])]
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(one_instance, jobs), 1):
            if n % 64 == 0 or n == len(jobs):
                log.info(f"instances done: {n} of {len(jobs)}")
    rows, records = [], {}
    for i, (name, v) in enumerate(C.ARRAYS.items()):
        for d, device in enumerate(v["devices"]):
            z = [np.load(part / f"{i}_{d}_{k:03d}.npz") for k in range(count[name])]
            r = {key: np.array([y[key] for y in z]) for key in z[0].files}
            records.update({f"{i}_{d}_{key}": val for key, val in r.items()})
            rows += table(name, device, r)
    report.table(run_dir, "errors", rows, log)
    report.table(run_dir, "against_E29", against_e29(rows), log)
    (run_dir / "records").mkdir(exist_ok=True)
    np.savez_compressed(run_dir / "records" / "instances.npz", **records)
    gates = {"R0_the_deviations_of_E25_without_an_added_error": r0,
             "G1_no_wrong_product_clean": all(r[f"{c}_silent"] == 0 for r in rows for c in CHECKS),
             "G2_rule_7_never_repairs_wrongly": all(r["rule_7_wrong_repair"] == 0 for r in rows),
             "G3_no_false_alarm": all(r[f"{c}_false_alarm"] == 0 for r in rows for c in CHECKS)}
    for key, v in gates.items():
        log.info(f"{key}: {'PASS' if v else 'FAIL'}")
    files = [HERE / n for n in ("E31_1_config.py", "E31_1_measured_errors.py")]
    files += [HERE.parent / "E31" / n for n in ("E31_config.py", "E31_other_errors.py")]
    files += [HERE.parent / "E25" / n for n in ("E25_config.py", "E25_measured_devices.py")]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and not k.startswith("SMOKE")}, files,
                     {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
