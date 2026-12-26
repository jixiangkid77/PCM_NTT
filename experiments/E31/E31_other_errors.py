"""E31: does the check still decide right when the array has errors that the device models leave out?

The events of E1 to E29 come from drift, programming errors and read noise of the cells. Here five
more kinds of errors are put on top of them, one at a time in growing size and all together: cells
stuck at the lowest or the highest level, the resistance of the lines, a temperature that has
changed since the calibration, a fixed offset of every converter, and noise that is fresh in every
conversion. A sixth case is a whole line that gives nothing. For each I count what matters to the
check: events of more than one level, whose values are not in the alphabet A, the wrong products
that one reference alone misses, and the verdicts of three and of four references.

A dead input line is the one error the references cannot see: every row then works on the same
wrong input x', the outputs are the right transform of x', and reference r compares them with x_r
only. The sum of the inputs closes this gap: the first output of a cyclic transform is that sum.
A line that is dead in some of the slices alone, or open behind one of its rows, gives no transform
of any input; I count exactly, for every line, every set of slices, every row and every value of the
input, what the references do with it.

Usage:  python experiments/E31/E31_other_errors.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E25")]
import E31_config as C  # noqa: E402
from E25_measured_devices import TIMES, calibration, deviations  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.checker import Checker  # noqa: E402
from pcm_ntt.decoders import CLEAN, CORRECTED, REJECTED, Decoders, outcomes  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, stage_matrix  # noqa: E402

OMEGA = find_nth_root_of_unity(C.N, C.Q)
OUTCOME = ("right", "repaired", "rejected", "silent", "wrong_repair", "false_alarm")      # decoders.outcomes


def cases():
    """Every error at every size, then all together: (name, {error: size})."""
    out = [(f"{name} {size:g}" if size else name, {name: size} if size else {})
           for name, sizes in C.ERRORS.items() for size in sizes]
    out += [(f"{name}{tail}", {name: 1, "alone": tail != ""}) for name in C.LINES for tail in (", nothing else", "")]
    return out + [("all together", dict(C.TOGETHER))]


class NoisyModel(TraceModel):
    """The trace model with an offset of every output line, a fresh error of every conversion and the range of the converter."""

    def sums(self, x):
        """The right partial sums, one matrix per digit and slice; x: the inputs that every slice sees."""
        return [[(self.slices[s].astype(np.float32) @ ((x[s] >> d) & 1).astype(np.float32)).astype(np.int16)
                 for s in range(self.Kw)] for d in range(self.Kx)]

    def run_with(self, D, x, right, offset, noise, rng):
        out, top = [], (1 << self.adc_bits) - 1
        for d in range(self.Kx):
            for s in range(self.Kw):
                R = D[s] @ ((x[s] >> d) & 1).astype(np.float64) + offset[s][:, None]
                if noise:
                    R = R + noise * rng.standard_normal(R.shape)
                level = np.clip(right[d][s] + np.rint(R), 0, top) - right[d][s]
                row, col = np.nonzero(level)
                if len(row):
                    out.append((col, row, np.full(len(row), s), np.full(len(row), d), level[row, col].astype(np.int64)))
        if not out:
            return tuple(np.zeros(0, dtype=np.int64) for _ in range(5))
        return tuple(np.concatenate(v).astype(np.int64) for v in zip(*out))


def per_line(a, w, keep):
    """The levels a after an offset and a gain of every line, fitted to the targets w of its cells in `keep`.

    A line whose cells all hold one level gives the gain if that level is above 0, else the offset.
    """
    n = keep.sum(axis=1)
    mean, level = (w * keep).sum(axis=1) / n, (a * keep).sum(axis=1) / n
    dw = (w - mean[:, None]) * keep
    var = (dw ** 2).sum(axis=1)
    fit, on = var > 0, mean > 0
    gain = np.where(fit, (dw * (a - level[:, None])).sum(axis=1) / np.where(fit, var, 1),
                    np.where(on, level / np.where(on, mean, 1), 1.0))
    offset = np.where(fit | ~on, level - gain * mean, 0.0)
    return (a - offset[:, None]) / gain[:, None]


def line_response(g, r):
    """Current that input j alone, driven with one level's voltage, sends into the converter of output i.

    g: conductances relative to the highest level (row by cell); r: resistance of one segment of a line
    times that conductance. The driver of an input line is one segment before its first row, the
    converter, a virtual ground, one segment behind the last cell of the output line. This is the whole
    network of resistors, solved row by row: Y takes the voltages of the input lines at a row to the
    currents of its cells, `below` the same for all rows below it, and T passes the voltages of one row
    on to the next. The network is linear, so the current of any input is the sum over its digits.
    """
    rows, n = g.shape
    u, v = np.ones((n + 1, rows)), np.zeros((n + 1, rows))         # the two solutions along an output line
    u[1], v[n - 1] = 1 + r * g[:, 0], 1
    for k in range(1, n):
        u[k + 1] = (2 + r * g[:, k]) * u[k] - u[k - 1]
        v[n - 1 - k] = (2 + r * g[:, n - k]) * v[n - k] - v[n - k + 1]
    one, T, load, below = np.eye(n), np.empty((rows, n, n)), np.empty(g.shape), np.zeros((n, n))
    for i in reversed(range(rows)):
        half = np.triu(np.outer(g[i] * u[:n, i], g[i] * v[:n, i]))
        Y = np.diag(g[i]) - r / u[n, i] * (half + np.triu(half, 1).T)
        load[i] = Y.sum(axis=0)
        T[i] = np.linalg.inv(one + r * (Y + below))
        below = (one - T[i]) / r
    out, V = np.empty(g.shape), one
    for i in range(rows):
        V = T[i] @ V
        out[i] = load[i] @ V
    return out


def base_levels(model, a, k):
    """Levels of the cells of instance k as the converter sees them before a calibration, one matrix per slice."""
    if a["device"] == "drift model of E1":
        D = model.residuals(model.instance(C.SEED * 10 + k), a["time"])
    else:
        t = [i for i, v in enumerate(TIMES) if v == a["time"]][0]
        tag = [C.SEED, a["rows"], k]
        D = deviations(model, a["device"], a["bits"], calibration(a["device"], a["bits"]), np.random.default_rng(tag),
                       "two-point, population", np.random.default_rng(tag + [7]))[t]
    return [w + d for w, d in zip(model.slices, D)]


def lines(model, a, k):
    """The input line j, the output line (row i, slice s) and the slice of the input line that die in instance k."""
    rng = np.random.default_rng([C.SEED, a["rows"], k, 2])
    return tuple(int(rng.integers(n)) for n in (a["rows"], a["rows"], model.Kw, model.Kw))


def with_errors(model, a, levels, errors, k):
    """Deviations after the calibration of every line, the offset of every line, the noise of a read, the largest
    share of its current that a cell loses to the resistance of the lines, and the number of stuck cells."""
    top, D, offset, loss, stuck = (1 << a["bits"]) - 1, [], [], 0.0, 0
    rng = np.random.default_rng([C.SEED, a["rows"], k, 1])
    for w, level in zip(model.slices, levels):
        draw = {name: rng.random(w.shape) if name == "stuck cells" else rng.standard_normal(w.shape)
                for name in ("stuck cells", "temperature")}         # the same draws for every size
        shift = rng.standard_normal(w.shape[0])
        level = level.astype(float).copy()
        p = errors.get("stuck cells", 0.0)
        low, high = draw["stuck cells"] < p / 2, draw["stuck cells"] > 1 - p / 2
        level[low], level[high] = 0, top
        if "line resistance" in errors:
            g = np.maximum(level, 0) / top                         # a cell below level 0 carries no current here
            left = line_response(g, errors["line resistance"])
            level = level + top * (left - g)
            on = (w > 0) & (g > 0)
            loss = max(loss, (1 - left[on] / g[on]).max())
        level = per_line(level, w, ~(low | high))                  # the readout shows the stuck cells
        level = level * (1 + errors.get("temperature", 0.0) * draw["temperature"])   # after the calibration
        stuck += int((low | high).sum())
        D.append(np.zeros(w.shape) if errors.get("alone") else level - w)
        offset.append(errors.get("converter offset", 0.0) * shift)
    if "dead output line" in errors:
        _, i, s, _ = lines(model, a, k)
        D[s][i] = -model.slices[s][i].astype(float)                # the converter reads 0
    return D, offset, errors.get("noise of every read", 0.0), loss, stuck


def delivered(e, verdict, where, value, q):
    """Errors that are left in the outputs after the repairs, and which products are delivered."""
    left = e.copy()
    for i, v in zip(where, value):
        m = np.nonzero((verdict == CORRECTED) & (i >= 0))[0]
        left[i[m], m] = (left[i[m], m] - v[m]) % q
    return left, verdict != REJECTED


def one_instance(args):
    name, k, out = args
    path = Path(out) / f"{list(C.ARRAYS).index(name)}_{k:03d}.npz"
    if path.exists():
        return
    a, q = C.ARRAYS[name], C.Q
    n = a["rows"]
    model = NoisyModel(stage_matrix(n, q, OMEGA, C.N), q, a["bits"], 1)
    w = pow(OMEGA, C.N // n, q)
    chk, dec = Checker(n, q, w), Decoders(n, q, w)
    inA = np.zeros(q, dtype=bool)
    inA[alphabet(a["bits"], 1, q)] = True
    levels = base_levels(model, a, k)
    x = np.random.default_rng([C.INPUT_SEED, n, k]).integers(0, q, (n, a["batch"]))
    rec = {key: [] for key in ("events", "several", "outside", "largest", "wrong", "all_in_A", "weight", "at_least", "silent",
                               "three", "four", "past_sum", "stuck")}
    dead, right, loss = lines(model, a, k), model.sums([x] * model.Kw), []
    for i, (_, errors) in enumerate(cases()):
        D, offset, noise, share, stuck = with_errors(model, a, levels, errors, k)
        lost, seen = np.zeros_like(x), [x] * model.Kw
        lost[dead[0]] = x[dead[0]]
        for s in range(model.Kw) if "dead input line" in errors else [dead[3]] if C.LINES[1] in errors else []:
            seen[s] = x - lost
        ev = model.run_with(D, seen, right if not lost_somewhere(errors) else model.sums(seen), offset, noise,
                            np.random.default_rng([C.NOISE_SEED, n, k, i]))
        e = model.output_error(ev, a["batch"])
        for s, w in enumerate(model.slices):
            if seen[s] is not x:
                e = e - (w.astype(np.int64) << (a["bits"] * s)) @ lost
        e %= q
        S, wrong = dec.syndromes(e, 4), e.any(axis=0)
        loss.append(share)
        rec["stuck"].append(stuck)
        rec["events"].append(len(ev[0]))
        rec["largest"].append(int(np.abs(ev[4]).max(initial=0)))
        rec["several"].append(int((np.abs(ev[4]) > 1).sum()))
        rec["outside"].append(int((~inA[model.values(*ev[2:])]).sum()))
        rec["wrong"].append(int(wrong.sum()))
        rec["all_in_A"].append(int((wrong & ((e == 0) | inA[e]).all(axis=0)).sum()))
        weight = np.count_nonzero(e, axis=0)
        rec["weight"].append(int(weight.sum()))
        rec["at_least"].append([int((weight >= m).sum()) for m in (3, 4, 5)])
        rec["silent"].append([int((wrong & (S[r] == 0)).sum()) for r in range(4)])
        v, i_, val = chk.decide(S[:3], "all")
        three = v, np.stack([i_, np.full_like(i_, -1)]), np.stack([val, np.zeros_like(val)])
        four = dec.decide(S, "peterson", None, inA)
        rec["three"].append(np.bincount(outcomes(e, *three, q), minlength=6))
        rec["four"].append(np.bincount(outcomes(e, *four, q), minlength=6))
        # the first output is the sum of the inputs, so what is left in it is the difference that this test sees
        past = [delivered(e, *decision, q) for decision in (three, four)]
        rec["past_sum"].append([int((out & left.any(axis=0) & (left[0] == 0)).sum()) for left, out in past])
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, dead=np.array(dead), not_zero=np.count_nonzero(x[dead[0]]), loss=np.array(loss),
                        **{key: np.array(v, dtype=np.int64) for key, v in rec.items()})
    tmp.rename(path)


def lost_somewhere(errors):
    """Is an input line dead in this case, in every slice or in one?"""
    return any(name in errors for name in C.LINES[:2])


def input_line_failures(a, model):
    """Every failure of one input line: (what fails, the error of every output for x_j = 1, one column per failure)."""
    n, q = a["rows"], C.Q
    part = np.stack([(v.astype(np.int64) << (a["bits"] * s)) for s, v in enumerate(model.slices)])   # slice, row, line
    sets = ((np.arange(1, 1 << model.Kw)[:, None] >> np.arange(model.Kw)) & 1).astype(np.int64)
    every = (-np.einsum("ts,sij->itj", sets, part) % q)                         # row, set, line
    whole = (every == -model.W[:, None, :] % q).all(axis=0)                     # no weight of the line is left
    some = every.any(axis=0) & ~whole
    one = (sets.sum(axis=1) == 1)[:, None]
    yield "dead in one slice", every[:, some & one]
    yield "dead in several slices, not in all that hold its weights", every[:, some & ~one]
    yield "dead in all slices that hold its weights", every[:, whole]
    behind = np.arange(n)[:, None, None] >= np.arange(1, n)[None, :, None]      # row, first row behind the break, line
    yield "open behind a row, in every slice", (-model.W[:, None, :] % q * behind).reshape(n, -1)
    yield "open behind a row, in one slice", np.concatenate(
        [(-p[:, None, :] % q * behind).reshape(n, -1) for p in part], axis=1)


def exact_verdicts(E, chk, dec, inA):
    """What three and four references do with the errors x_j E, for every x_j from 1 to q - 1.

    A scaled error has scaled syndromes: the places that a decoder names do not change with x_j and the
    values grow with it. So one decision with x_j = 1, two errors of any value allowed, and the number
    of x_j that put both values into A give the count over all x_j.
    """
    q, members, inverse = C.Q, np.nonzero(inA)[0], np.array([0] + [pow(v, -1, C.Q) for v in range(1, C.Q)])
    S = dec.syndromes(E, 4)
    out = {"failures": E.shape[1], **{f"missed_by_{r}": int((S[r] == 0).sum()) for r in range(4)}}
    v, i, value = chk.decide(S[:3], "all")
    left, sent = delivered(E, v, i[None], value[None], q)
    wrong = sent & left.any(axis=0)
    out.update({"three_silent": int((v == CLEAN).sum()), "three_wrong_repair": int((wrong & (v == CORRECTED)).sum()),
                "three_wrong_past_the_input_sum": int((wrong & (left[0] == 0)).sum())})
    v, i, value = dec.decide(S, "peterson")
    left, sent = delivered(E, v, i, value, q)
    wrong = sent & left.any(axis=0)
    two = v == CORRECTED
    two &= i[1] >= 0
    xs = np.where(sent, q - 1, 0)
    xs[two] = inA[members[:, None] * inverse[value[0, two]] % q * value[1, two] % q].sum(axis=0)
    half = two & (i[1] - i[0] == len(E) // 2) & (value[0] == value[1])
    for tag, count in (("four", xs), ("four_no_half_turn", np.where(half, 0, xs))):
        out.update({f"{tag}_silent": int((v == CLEAN).sum()),
                    f"{tag}_wrong_repair": int((wrong & (v == CORRECTED) & (count > 0)).sum()),
                    f"{tag}_wrong_repair_values": int(count[wrong & (v == CORRECTED)].sum()),
                    f"{tag}_wrong_past_the_input_sum": int((wrong & (count > 0) & (left[0] == 0)).sum())})
    return out


def input_lines():
    """Every failure of an input line with every value of its input (`exact_verdicts`)."""
    rows = []
    for name, a in C.ARRAYS.items():
        n = a["rows"]
        model = TraceModel(stage_matrix(n, C.Q, OMEGA, C.N), C.Q, a["bits"], 1)
        w = pow(OMEGA, C.N // n, C.Q)
        chk, dec = Checker(n, C.Q, w), Decoders(n, C.Q, w)
        inA = np.zeros(C.Q, dtype=bool)
        inA[alphabet(a["bits"], 1, C.Q)] = True
        for label, E in input_line_failures(a, model):
            E = E[:, E.any(axis=0)]                                # a line without a weight there gives no error
            total = {}
            for start in range(0, E.shape[1], C.CHUNK):
                for key, v in exact_verdicts(E[:, start:start + C.CHUNK], chk, dec, inA).items():
                    total[key] = total.get(key, 0) + v
            rows.append({"array": name, "input_line": label, **total})
    return rows


def rows_of(name, r):
    a, rows = C.ARRAYS[name], []
    size = len(r["wrong"]) * a["batch"]
    per = np.full(len(r["wrong"]), a["batch"], dtype=float)
    for i, (label, _) in enumerate(cases()):
        t = {k: v[:, i].sum(axis=0) for k, v in r.items() if k not in ("dead", "not_zero", "loss", "largest")}
        wrong = int(t["wrong"])
        share, lo, hi = ratio_bootstrap(r["wrong"][:, i], per)
        row = {"array": name, "errors": label, "products": size, "events_per_product": f"{t['events'] / size:.4g}",
               "events_over_one_level": f"{t['several'] / max(t['events'], 1):.4g}",
               "events_outside_A": f"{t['outside'] / max(t['events'], 1):.4g}", "largest_event": int(r["largest"][:, i].max()),
               "stuck_cells": int(t["stuck"]), "largest_loss_of_a_cell": f"{r['loss'][:, i].max():.3g}", "wrong_products": wrong,
               "wrong_share": f"{share:.4g}", "wrong_lo": f"{lo:.4g}", "wrong_hi": f"{hi:.4g}",
               "wrong_coefficients": f"{t['weight'] / max(wrong, 1):.3g}",
               "all_errors_in_A": f"{t['all_in_A'] / max(wrong, 1):.4f}",
               **{f"products_with_{m}_or_more": int(v) for m, v in zip((3, 4, 5), t["at_least"])}}
        for ref in range(4):
            m = int(t["silent"][ref])
            p, lo, hi = ratio_bootstrap(r["silent"][:, i, ref], r["wrong"][:, i]) if wrong else (float("nan"),) * 3
            row.update({f"missed_by_{ref}": m, f"missed_by_{ref}_times_q": f"{p * C.Q:.3g}" if wrong else "",
                        f"lo_{ref}": f"{lo * C.Q:.3g}" if wrong else "", f"hi_{ref}": f"{hi * C.Q:.3g}" if wrong else ""})
        for tag in ("three", "four"):
            o = dict(zip(OUTCOME, (int(v) for v in t[tag])))
            row.update({f"{tag}_{k}": o[k] for k in OUTCOME[1:]})
            # uniform syndromes: one error of any value at any place, for four references also two with values in A
            n, more, refs = a["rows"], t["at_least"], 3 if tag == "three" else 4
            taken = n * (C.Q - 1) + (n * (n - 1) // 2 * len(alphabet(a["bits"], 1, C.Q)) ** 2 if refs == 4 else 0)
            row[f"{tag}_wrong_repairs_expected"] = f"{more[0] * taken / C.Q ** refs:.3g}"
            row[f"{tag}_silent_expected"] = f"{more[refs - 2] / C.Q ** refs:.3g}"
            row[f"{tag}_delivered_wrong_hi"] = f"{exact_interval(o['silent'] + o['wrong_repair'], size)[1]:.3g}"
            row[f"{tag}_wrong_past_the_input_sum"] = int(t["past_sum"][("three", "four").index(tag)])
        rows.append(row)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for key, v in C.SMOKE.items():
            setattr(C, key, v)
    run_dir, stamp = runs.new_run("E31", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E31", stamp)
    log.info(f"E31 run {stamp}" + (" resumed" if a.resume else "") + ": other errors of the array")
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    count = {name: C.SMOKE_INSTANCES or v["instances"] for name, v in C.ARRAYS.items()}
    jobs = [(name, k, str(part)) for name in C.ARRAYS for k in range(count[name])]
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(one_instance, jobs), 1):
            if n % 32 == 0 or n == len(jobs):
                log.info(f"instances done: {n} of {len(jobs)}")
    rows, records = [], {}
    for i, name in enumerate(C.ARRAYS):
        z = [np.load(part / f"{i}_{k:03d}.npz") for k in range(count[name])]
        r = {key: np.array([v[key] for v in z]) for key in z[0].files}
        records.update({f"{i}_{key}": v for key, v in r.items()})
        rows += rows_of(name, r)
    report.table(run_dir, "errors", rows, log)
    (run_dir / "records").mkdir(exist_ok=True)
    np.savez_compressed(run_dir / "records" / "instances.npz", **records)
    exact = input_lines()
    report.table(run_dir, "input_lines", exact, log)
    others = [r for r in rows if r["errors"] not in ("dead input line", "dead input line, nothing else")]
    place = [label for label, _ in cases()].index("dead input line, nothing else")
    unseen = []                                                    # a dead line j is seen by reference j alone
    for i in range(len(C.ARRAYS)):
        r = {key: records[f"{i}_{key}"] for key in ("dead", "not_zero", "three", "four")}
        unseen += [bool((r[tag][:, place, 3] == np.where(r["dead"][:, 0] >= refs, r["not_zero"], 0)).all())
                   for tag, refs in (("three", 3), ("four", 4))]
    gates = {"G1_no_wrong_product_clean": all(r["three_silent"] == 0 and r["four_silent"] == 0 for r in others),
             "G2_four_references_never_repair_wrongly": all(r["four_wrong_repair"] == 0 for r in others),
             "G3_no_false_alarm": all(r["three_false_alarm"] == 0 and r["four_false_alarm"] == 0 for r in rows),
             "G4_a_dead_input_line_is_seen_by_its_own_reference_only": all(unseen),
             "G5_nothing_wrong_passes_references_and_input_sum": all(r["four_wrong_past_the_input_sum"] == 0 for r in rows),
             "G6_three_references_reject_a_line_dead_in_some_slices": all(
                 r["three_silent"] == 0 and r["three_wrong_repair"] == 0 for r in exact
                 if r["input_line"].startswith(("dead in one", "dead in several"))),
             "G7_the_input_sum_sees_what_three_references_pass_of_a_line_lost_in_every_slice": all(
                 r["three_wrong_past_the_input_sum"] == 0 for r in exact
                 if r["input_line"].endswith(("in all slices that hold its weights", "in every slice")))}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / n for n in ("E31_config.py", "E31_other_errors.py")] + [HERE.parent / "E25" / n for n in
                                                                          ("E25_config.py", "E25_measured_devices.py")]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and not k.startswith("SMOKE")}, files,
                     {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
