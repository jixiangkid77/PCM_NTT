"""E25: does the structured alphabet occur with device statistics fitted to measurements?

E1 has an illustrative drift spread and no programming or read noise. Here the cells follow
three published fits (HERMES chip with one and two devices per value, and an earlier
statistical model), with programming noise, drift and read noise. Part A maps the number of
events against the rows of the array, the bits per cell and the time; part B measures the miss
probability and the verdicts of the check where events are few.

Usage:  python experiments/E25/E25_measured_devices.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E25_config as C  # noqa: E402
from E25_g1_aihwkit import compare  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.checker import OUTCOME, Checker, judge  # noqa: E402
from pcm_ntt.devices import MODELS  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, stage_matrix  # noqa: E402

OMEGA, TIMES = find_nth_root_of_unity(C.N, C.Q), list(C.TIMES_S.values())


# ------------------------------------------------------------------ devices
def conductance(dev, g, rng):
    """Read conductance of cells with target g (relative to g_max) at every time.

    Programming error, drift exponent and read noise are drawn once per cell and kept for all
    times and inputs: the read noise is 1/f noise accumulated since programming. Time 0 is the
    first read, t0 of the device after programming.
    """
    gp = dev.program(g, rng.standard_normal(g.shape))
    nu, eta = dev.drift_nu(g, rng.standard_normal(g.shape)), rng.standard_normal(g.shape)
    for t in TIMES:
        rel = (t + dev.t0_s) / dev.t0_s
        yield dev.read(gp, dev.drifted(gp, nu, rel), rel, eta)


def calibration(name, bits):
    """Mean conductance of every level at every time, over many cells: levels (time, level)."""
    dev, rng, top = MODELS[name], np.random.default_rng([C.SEED, bits, 77]), (1 << bits) - 1
    levels = np.repeat(np.arange(top + 1)[:, None] / top, C.CALIBRATION_CELLS, axis=1)
    return [g.mean(axis=1) for g in conductance(dev, levels, rng)]


def deviations(model, name, bits, cal, rng, how, ref_rng):
    """Cell deviations in levels, D[time][slice], after the correction of the converter.

    two-point, population: offset and gain from the mean of the lowest and the highest level of
      many cells at the time of the read;
    two-point, per line: offset and gain of each output line fitted to its own cells at the time
      of the read (an exact readout of every cell); a line whose cells all hold one level takes
      from its own cells the gain if that level is above the lowest, else the offset, and the
      other from the population;
    two-point, 32 reference cells: as the first, from 32 cells of each of the two levels of this
      array;
    per level: every level compared with the mean of its own level at the time of the read (a
      diagnostic: a converter sees only the sum of a column).
    """
    dev, top, out = MODELS[name], (1 << bits) - 1, [[] for _ in TIMES]
    ends = [(m[0], m[top]) for m in cal]
    if how == "two-point, 32 reference cells":
        ref = np.repeat(np.array([[0.0], [1.0]]), C.REFERENCE_CELLS, axis=1)
        ends = [tuple(g.mean(axis=1)) for g in conductance(dev, ref, ref_rng)]
    for w in model.slices:
        for j, g in enumerate(conductance(dev, w / top, rng)):
            lo, hi = ends[j]
            d = (g - lo) / (hi - lo) * top - w
            if how == "per level":
                d = (g - cal[j][w]) / ((cal[j][top] - cal[j][0]) / top)
            elif how == "two-point, per line":
                u = w / top
                du = u - u.mean(axis=1, keepdims=True)
                var = (du ** 2).sum(axis=1)
                fit = var > 0                                        # lines with two levels or more
                ul, gl = u.mean(axis=1), g.mean(axis=1)
                on = ul > 0                                          # one level, above the lowest
                b = np.where(fit, (du * (g - gl[:, None])).sum(axis=1) / np.where(fit, var, 1),
                             np.where(on, (gl - lo) / np.where(on, ul, 1), hi - lo))
                a = np.where(fit, gl - b * ul, np.where(on, lo, gl))
                d = (g - a[:, None]) / b[:, None] * top - w
            out[j].append(d)
    return out


# ------------------------------------------------------------------ simulation
def run_case(args):
    part, name, bits, rows, instances, batch, out, how = args
    path = Path(out) / f"{part}_{name}_{bits}b_{rows}_{C.CALIBRATIONS.index(how)}.npz"
    if path.exists():
        return
    model = TraceModel(stage_matrix(rows, C.Q, OMEGA, C.N), C.Q, bits, 1)
    A = alphabet(bits, 1, C.Q)
    inA = np.zeros(C.Q, dtype=bool)
    inA[A] = True
    chk, cal = Checker(rows, C.Q, pow(OMEGA, C.N // rows, C.Q)), calibration(name, bits)
    shape = (instances, len(TIMES))
    r = {k: np.zeros(shape + s, dtype=np.int64) for k, s in
         (("events", ()), ("several", ()), ("outside", ()), ("wrong", ()), ("silent_s0", ()), ("right_with_events", ()),
          ("outcome", (len(OUTCOME),)), ("K", (64,)), ("weight", (rows + 1,)), ("mass", (len(A),)),
          ("silent_by_weight", (rows + 1,)), ("coefficients_in_A", ()))}
    tag = [C.SEED, C.MODELS.index(name), bits, rows, "ABC".index(part)]
    for k in range(instances):
        rng = np.random.default_rng(tag + [k])
        D = deviations(model, name, bits, cal, rng, how, np.random.default_rng(tag + [k, 7]))
        for j in range(len(TIMES)):
            K, e = np.zeros(batch, dtype=np.int64), np.zeros((rows, batch), dtype=np.int64)
            for start in range(0, batch, 512):                       # part of the batch, events can be many
                size = min(512, batch - start)
                x = rng.integers(0, C.Q, (rows, size))
                ev = model.run(D[j], x)
                v = model.values(*ev[2:])
                r["events"][k, j] += len(v)
                r["several"][k, j] += int((np.abs(ev[4]) > 1).sum())
                m = np.bincount(v, minlength=C.Q)
                r["mass"][k, j] += m[A]
                r["outside"][k, j] += int(m.sum() - m[A].sum())
                K[start:start + size] = np.bincount(ev[0], minlength=size)
                e[:, start:start + size] = model.output_error(ev, size)
            w, s = np.count_nonzero(e, axis=0), chk.syndromes(e)
            r["K"][k, j] = np.bincount(np.minimum(K, 63), minlength=64)
            r["weight"][k, j] = np.bincount(w, minlength=rows + 1)
            r["silent_by_weight"][k, j] = np.bincount(w[s[0] == 0], minlength=rows + 1)
            r["coefficients_in_A"][k, j] = int(inA[e[e != 0]].sum())
            r["wrong"][k, j], r["silent_s0"][k, j] = (w > 0).sum(), ((w > 0) & (s[0] == 0)).sum()
            r["right_with_events"][k, j] = ((w == 0) & (K > 0)).sum()
            r["outcome"][k, j] = np.bincount(judge(e, *chk.decide(s), C.Q), minlength=len(OUTCOME))
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **r)
    tmp.rename(path)


def table_a(part):
    """Events of one sub-transform."""
    rows = []
    for how in C.CALIBRATIONS:
        for name in C.MODELS:
            for bits in C.CELL_BITS:
                for n in (C.ROWS if how == C.CALIBRATIONS[0] else C.A_ROWS_OTHER):
                    with np.load(part / f"A_{name}_{bits}b_{n}_{C.CALIBRATIONS.index(how)}.npz") as z:
                        ev, several, outside, w = z["events"], z["several"], z["outside"], z["wrong"]
                    for j, t in enumerate(C.TIMES_S):
                        M, total = C.A_INSTANCES * C.A_BATCH, int(ev[:, j].sum())
                        per = ev[:, j] / C.A_BATCH                       # mean events of each instance
                        rows.append({"calibration": how, "device": name, "cell_bits": bits, "rows": n, "time": t,
                                     "events_per_product": f"{total / M:.4g}",
                                     "standard_error": f"{per.std(ddof=1) / np.sqrt(len(per)):.2g}",
                                     "wrong_products": f"{w[:, j].sum() / M:.4f}",
                                     "over_one_level": f"{several[:, j].sum() / total:.4f}" if total else "",
                                     "outside_alphabet": f"{outside[:, j].sum() / total:.4f}" if total else ""})
    return rows


def miss_rows(part, cases, instances, batch, label):
    """Miss probability of s0 alone, and the outcomes of the check with three references."""
    rows, bits, q = [], C.B_CELL_BITS, C.Q
    A = alphabet(bits, 1, q)
    minus = np.searchsorted(A, q - A)
    for how, name, n in cases:
        with np.load(part / f"{label}_{name}_{bits}b_{n}_{C.CALIBRATIONS.index(how)}.npz") as z:
            z = {k: z[k] for k in z.files}
        for j, t in enumerate(C.TIMES_S):
            M, total, wrong, silent = instances * batch, int(z["events"][:, j].sum()), z["wrong"][:, j], z["silent_s0"][:, j]
            p, lo, hi = ratio_bootstrap(silent, wrong) if wrong.sum() else (float("nan"),) * 3
            elo, ehi = exact_interval(int(silent.sum()), int(wrong.sum())) if wrong.sum() else (float("nan"),) * 2
            m = z["mass"][:, j].sum(0) / max(z["mass"][:, j].sum(), 1)
            out, wt = z["outcome"][:, j].sum(0), z["weight"][:, j].sum(0)
            rate = silent[wrong >= 100] / wrong[wrong >= 100] * q            # instances with 100 wrong outputs or more
            coefficients = int((wt * np.arange(n + 1)).sum())
            two = int(wt[2]) if n >= 2 else 0
            three_or_more = int(wt[3:].sum())
            rows.append({"part": label, "calibration": how, "device": name, "rows": n, "time": t, "mean_K": f"{total / M:.4g}",
                         "outside_alphabet": f"{z['outside'][:, j].sum() / total:.2e}" if total else "",
                         "two_draws_cancel": f"{(m * m[minus]).sum():.4f}", "one_over_A": f"{1 / len(A):.4f}",
                         "wrong_outputs": int(wrong.sum()), "silent_s0": int(silent.sum()),
                         "rate_times_q": f"{p * q:.2f}", "lo": f"{lo * q:.2f}", "hi": f"{hi * q:.2f}",
                         "exact_lo": f"{elo * q:.2f}", "exact_hi": f"{ehi * q:.2f}",
                         "instances_with_100_wrong": int(len(rate)),
                         "instance_median": f"{np.median(rate):.2f}" if len(rate) else "",
                         "instance_90": f"{np.percentile(rate, 90):.2f}" if len(rate) else "",
                         "instance_largest": f"{rate.max():.2f}" if len(rate) else "",
                         "two_wrong": two, "two_wrong_silent_s0": int(z["silent_by_weight"][:, j].sum(0)[2]) if n >= 2 else 0,
                         "wrong_coefficients": coefficients,
                         "coefficients_in_A": f"{z['coefficients_in_A'][:, j].sum() / coefficients:.4f}" if coefficients else "",
                         "three_or_more_wrong": three_or_more, "wrong_repair_expected": f"{three_or_more * n / q ** 2:.2f}",
                         **{k: int(out[i]) for i, k in enumerate(OUTCOME) if k != "correct_output"},
                         "silent_upper_limit": f"{exact_interval(int(out[OUTCOME.index('silent')]), int(wrong.sum()))[1]:.1e}" if wrong.sum() else ""})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E25", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E25", stamp)
    log.info(f"E25 run {stamp}" + (" resumed" if a.resume else ""))
    g1 = compare()
    report.table(run_dir, "devices", g1, log)
    assert not any(r["differ"] for r in g1)
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    jobs = [("A", m, b, n, C.A_INSTANCES, C.A_BATCH, str(part), how) for how in C.CALIBRATIONS for m in C.MODELS
            for b in C.CELL_BITS for n in (C.ROWS if how == C.CALIBRATIONS[0] else C.A_ROWS_OTHER)]
    b_cases = [(how, m, n) for how in C.B_CALIBRATIONS for m in C.MODELS for n in C.B_ROWS]
    jobs += [("B", m, C.B_CELL_BITS, n, C.B_INSTANCES, C.B_BATCH, str(part), how) for how, m, n in b_cases]
    c_cases = [(C.CALIBRATIONS[0], m, n) for m, n in C.C_CASES]
    jobs += [("C", m, C.B_CELL_BITS, n, C.C_INSTANCES, C.C_BATCH, str(part), how) for how, m, n in c_cases]
    with ProcessPoolExecutor(2) as ex:
        for k, _ in enumerate(ex.map(run_case, jobs), 1):
            if k % 10 == 0 or k == len(jobs):
                log.info(f"cases done: {k} of {len(jobs)}")
    events = table_a(part)
    miss = miss_rows(part, b_cases, C.B_INSTANCES, C.B_BATCH, "B") + miss_rows(part, c_cases, C.C_INSTANCES, C.C_BATCH, "C")
    report.table(run_dir, "events", events, log)
    report.table(run_dir, "miss", miss, log)
    # every case in one file, keyed by part, device, cell bits, rows and calibration
    (run_dir / "records").mkdir(exist_ok=True)
    rec = {}
    for f in sorted(part.glob("*.npz")):
        with np.load(f) as z:
            rec.update({f"{f.stem}__{k}": z[k] for k in z.files})
    np.savez_compressed(run_dir / "records" / "cases.npz", **rec)
    big = [x for x in events if x["cell_bits"] == 2 and x["rows"] == 256]
    small = [x for x in miss if x["mean_K"] not in ("", "nan") and float(x["mean_K"]) <= 100 and x["outside_alphabet"]]
    gates = {"G1_devices_equal_the_source": not any(x["differ"] for x in g1),
             "G2_every_product_wrong_at_2_bits_256_rows": all(float(x["wrong_products"]) == 1 for x in big),
             "G3_alphabet_where_events_are_few": all(float(x["outside_alphabet"]) < 1e-3 for x in small),
             "G4_no_wrong_output_clean": all(x["silent"] == 0 for x in miss)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / n for n in ("E25_config.py", "E25_g1_aihwkit.py", "E25_measured_devices.py")]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py")) + sorted((runs.ROOT / "third_party").rglob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
