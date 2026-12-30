#!/usr/bin/env python3
"""Independent check of E31.3 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E31.3 and that of E31.2. The cells, both read noises, the activation
energies, the reference cells, the fit of a line, the converter, the outputs, the references, the rule of three
references, rule 7 and the outcomes are my own code of the check of E31.2 (e31_2_check.py), here for 4 rows; the
temperature of the reference cells, the scale that is kept at 25 degrees C, the gains, the table, the intervals
and the counts are written here. Run it from the top of the repository:

    python3 -B experiments/E31.3/independent/e31_3_check.py --run results/E31.3/<run>

It writes <run>/independent_check.txt: one line per item, PASS or FAIL with the numbers, and the total.
`--selftest DIR` plants errors in copies under DIR and in my own model and shows that the items catch
them; it writes nothing into the run.

What I check:
 A. the run: plan, hashes of the code, the log and its table against temperature.csv, the records and their sums;
 B. the generators: no two start in the same state; my decisions against the decoders of the repository; on 4
    points the four syndromes determine the error;
 C. R0: the cases at 25 degrees C against the records of E31.2, array by array;
 D. the gain: every array and case from the reference cells rebuilt, and against a large sample of my own cells;
 E. a sample of arrays of every device in all cases: events, wrong products and outcomes; the wrong repairs of
    three references found again;
 F. temperature.csv from the records, with the intervals; G. the gates;
 H. where the losses come from: the same arrays with one activation energy for all cells; the spread in the limits;
 I. the Record: its tables cell by cell, every sentence from my values, and no number may be left over.
"""
import argparse
import csv
import json
import math
import re
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "experiments" / "E31.2" / "independent"))

import e31_2_check as base  # noqa: E402  (it sets one thread and the path of src)
import numpy as np  # noqa: E402
from e31_2_check import (BITS, BOLTZMANN, DEVICES, E_A_SPREAD, FALSE_ALARM, IN_A, INVERSE, MASKED, NUM, POINTS,  # noqa: E402
                         PRODUCTS, Q, REJECTED, REPAIRED, RIGHT, SECONDS, SILENT, T_0, TIMES, WRONG_REPAIR, Report, UpTo,
                         cell_equals, edit, fits_number, growth, joined, read_csv, record_tables, reference_cells, sha256)
from pcm_ntt.decoders import Decoders, outcomes  # noqa: E402
from pcm_ntt.half_turn import without_half_turn  # noqa: E402

PROTOCOL = "experiments/E31.3/E31_3_protocol.md"
E31_2 = "results/E31.2/20261230_0029"
ROWS, INSTANCES, CELLS, SHARED = 4, 512, 64, 128             # SHARED: arrays that E31.2 has too
SIZE = INSTANCES * PRODUCTS
READ = (0, 2, 4)                                              # first read, 1 day, 1 year, as places in TIMES
KELVIN, APART = (-25, 0, 5, 30, 60), (-5, -2, -1, 1, 2, 5)
BESIDE, MANY, KEPT = "reference cells", "population", "reference cells at 25 degrees C"
FITTED = [(0, 0), (2, 2), (2, 4)]                             # lines fitted, read
# a case: lines, calibrated (None: no line), read, kelvin, reference cells apart from the array, offset and gain
CASES = [("no fit", None, b, dt, 0, how) for b in READ for dt in KELVIN for how in (BESIDE, MANY)]
CASES += [("no fit", None, b, 30, apart, BESIDE) for b in READ for apart in APART]
CASES += [("no fit", None, b, dt, 0, KEPT) for b in READ for dt in KELVIN if dt]
CASES += [("fit", a, b, dt, 0, BESIDE) for a, b in FITTED for dt in KELVIN]
AT = {c: i for i, c in enumerate(CASES)}
CHECKS = ("three", "rule_7")
SAMPLE = [0, 1, 40, 77, 100, 127, 128, 170, 200, 255, 300, 333, 400, 450, 500, 511]
CLOSING = "R3 and R4 (`experiments/E31.3/independent/e31_3_check.py`; `independent_check.txt`): PASS on every item."


def label(case):
    lines, a, b, dt, apart, how = case
    return ((f"{TIMES[a]} to " if a is not None else "") + f"{TIMES[b]}, {25 + dt} degrees C, {lines}, {how}"
            + (f", {apart:+d} K" if apart else ""))


# ---------------------------------------------------------------- the model at another temperature
class Arrays(base.Arrays):
    """My arrays of E31.2 with 4 rows, read at another temperature than the reference cells may have."""

    def __init__(self, number):
        super().__init__(ROWS, number)
        # what a planted error replaces
        self.apart_counts, self.kept_scale, self.energies_of_the_reference, self.energies = True, True, True, True

    def scale(self, reference, z, case):
        """What the converters take, and its gain over that of many cells at the temperature of the array."""
        lines, a, b, dt, apart, how = case
        z = z if self.energies_of_the_reference else 0 * z
        if lines == "fit":                                          # one factor, from the cells of the highest level
            now = (reference["new"][b][1, :CELLS] * growth(dt, z[1, :CELLS])).sum()
            factor = float(now / reference["kept"][a][1, :CELLS].sum())
            return factor, factor / float(self.mean[b][1] / self.mean[a][1] * growth(dt))
        low, high = (float(v * growth(dt)) for v in self.mean[b])
        many = high - low
        if how != MANY:
            at = 0 if how == KEPT and self.kept_scale else dt + (apart if self.apart_counts else 0)
            low, high = (float(v) for v in (reference["new"][b][:, :CELLS] * growth(at, z[:, :CELLS])).mean(axis=1))
        return (low, high - low), (high - low) / many

    def at_temperatures(self, k, cases=None):
        """{case: (events, wrong products, outcomes, places)} of array k."""
        g, e = self.cells(k)
        e = e if self.energies else [0 * v for v in e]
        reference, z = reference_cells(ROWS, self.number, k)
        inputs, lines, fits, out = {}, {}, {}, {}
        for case in cases or CASES:
            kind, a, b, dt, _, _ = case
            if b not in inputs:
                inputs[b] = self.inputs(k, b)
            if (b, dt) not in lines:
                lines[b, dt] = [c[b] * growth(dt, v) @ inputs[b]["bits"] for c, v in zip(g["new"], e)]
            s, _ = self.scale(reference, z, case)
            if kind == "fit":
                if a not in fits:
                    fits[a] = [self.fit(c[a], w, a) for c, w in zip(g["kept"], self.slices)]
                y, events = self.convert(lines[b, dt], fits[a], s, inputs[b])
            else:
                y, events = self.convert(lines[b, dt], [s] * BITS, 1.0, inputs[b])
            out[case] = (events, *self.judge(y, inputs[b]))
        return out


# ---------------------------------------------------------------- my long computations
def all_gains(arrays):
    out = np.zeros((len(DEVICES), INSTANCES, len(CASES)))
    for d, a in enumerate(arrays):
        for k in range(INSTANCES):
            reference, z = reference_cells(ROWS, d, k)
            out[d, k] = [a.scale(reference, z, c)[1] for c in CASES]
    return out


def own_cells(arrays, groups=8192, sets=2000):
    """From reference cells of my own: for every device and case with reference cells the mean and the standard deviation of
    the gain, and the mean and the spread of its root mean square distance from 1 in sets of 512 arrays."""
    out, rng = {}, np.random.default_rng([31366, 1])
    pick = rng.integers(0, groups, (sets, INSTANCES))
    for d, a in enumerate(arrays):
        levels = np.repeat([[0.0], [1.0]], groups * CELLS, axis=1)
        draws = [rng.standard_normal(levels.shape) for _ in range(4)]
        kept = {t: base.current(a.model, levels[1:], [v[1:] for v in draws[:3]], SECONDS[t])[0] for t in (0, 2)}
        new = {t: base.current(a.model, levels, [*draws[:2], rng.standard_normal(levels.shape)], SECONDS[t]) for t in READ}
        means = {}
        for case in CASES:
            lines, c, b, dt, apart, how = case
            if how == MANY:
                continue
            at = 0 if how == KEPT else dt + apart
            if (b, at) not in means:
                means[b, at] = (new[b] * growth(at, draws[3])).reshape(2, groups, CELLS).mean(axis=2)
            low, high = means[b, at]
            if lines == "fit":
                g = high / kept[c].reshape(groups, CELLS).mean(axis=1) * a.mean[c][1] / (a.mean[b][1] * growth(dt))
            else:
                g = (high - low) / ((a.mean[b][1] - a.mean[b][0]) * growth(dt))
            some = np.sqrt(((g[pick] - 1) ** 2).mean(axis=1))
            out[d, case] = tuple(float(v) for v in (g.mean(), g.std(), some.mean(), some.std()))
    return out


def one_energy(arrays, instances=24):
    """The arrays of `hermes1`, no fit, population: share delivered right with rule 7 for every array, with the activation
    energies of the run and with the mean one for every cell, at 25, 55 and 85 degrees C and every time."""
    out = {}
    for alike in (False, True):
        a = Arrays(0) if alike else arrays[0]
        a.energies = not alike
        cases = [("no fit", None, b, dt, 0, MANY) for b in READ for dt in (0, 30, 60)]
        got = [a.at_temperatures(k, cases) for k in range(instances)]
        share = [[(g[c][2][1][RIGHT] + g[c][2][1][REPAIRED]) / PRODUCTS for c in cases] for g in got]
        out[alike] = np.array(share).reshape(instances, 3, 3)
    return out


def heavy(records):
    """Everything that does not depend on the files a planted error changes."""
    arrays = [Arrays(d) for d in range(len(DEVICES))]
    h = dict(arrays=arrays, gains=all_gains(arrays), own=own_cells(arrays), alike=one_energy(arrays), sample={}, found={})
    print("      (gains and my own cells done)", flush=True)
    for d, a in enumerate(arrays):
        for k in SAMPLE:
            h["sample"][d, k] = a.at_temperatures(k)
        o = records[d]["outcomes"][:, :, 0, WRONG_REPAIR]
        for k in np.unique(np.nonzero(o)[0]):
            h["found"][d, int(k)] = a.at_temperatures(int(k), [CASES[c] for c in np.flatnonzero(o[k])])
    print("      (sample of arrays done)", flush=True)
    return h


# ---------------------------------------------------------------- the records and my table
def load_records(run):
    with np.load(run / "records" / "arrays.npz") as r:
        return [{k: r[f"{d}_{k}"] for k in ("events", "wrong", "gain", "outcomes")} for d in DEVICES]


def load_e31_2():
    """The records of the second part of E31.2 with 4 rows."""
    with np.load(ROOT / E31_2 / "records" / "fits.npz") as r:
        return [{k: r[f"{ROWS}_{d}_{k}"] for k in ("events", "wrong", "outcomes")} for d in DEVICES]


def bootstrap(counts, sets=4000):
    """2.5 % and 97.5 % points of the share of the products, over the arrays drawn with replacement, for every column of
    `counts`. The draws are those of `pcm_ntt.stats.ratio_bootstrap` (seed 1)."""
    pick = np.random.default_rng(1).integers(0, INSTANCES, (sets, INSTANCES))
    often = np.zeros((sets, INSTANCES))
    np.add.at(often, (np.arange(sets)[:, None], pick), 1)
    return np.percentile(often @ counts / SIZE, [2.5, 97.5], axis=0)


def paired(record, case, other, sets=10000):
    """Mean over the arrays of the share delivered right with rule 7 in `case` less that in `other`, on the same arrays, and
    its 95 % interval from arrays drawn with replacement."""
    good = record["outcomes"][:, :, 1, RIGHT] + record["outcomes"][:, :, 1, REPAIRED]
    gap = (good[:, AT[case]] - good[:, AT[other]]) / PRODUCTS
    ends = np.percentile(gap[np.random.default_rng(31368).integers(0, INSTANCES, (sets, INSTANCES))].mean(axis=1), [2.5, 97.5])
    return float(gap.mean()), float(ends[0]), float(ends[1])


def my_table(records):
    rows = []
    for d, r in zip(DEVICES, records):
        good = r["outcomes"][..., RIGHT] + r["outcomes"][..., REPAIRED]
        ends = [bootstrap(good[:, :, c].astype(float)) for c in (0, 1)]
        for i, case in enumerate(CASES):
            lines, a, b, dt, apart, how = case
            row = {"device": d, "lines": lines, "calibrated": "no" if a is None else TIMES[a], "read": TIMES[b], "kelvin": str(dt),
                   "reference_cells_apart_K": str(apart), "offset_and_gain": how,
                   "gain_over_known_mean": float(r["gain"][:, i].mean()),
                   "gain_over_known_rms_error": math.sqrt(float(((r["gain"][:, i] - 1) ** 2).mean())), "products": SIZE,
                   "events_per_product": int(r["events"][:, i].sum()) / SIZE, "wrong_share": int(r["wrong"][:, i].sum()) / SIZE}
            for c, name in enumerate(CHECKS):
                o = [int(v) for v in r["outcomes"][:, i, c].sum(axis=0)]
                row.update({f"{name}_delivered_right": (o[RIGHT] + o[REPAIRED]) / SIZE, f"{name}_lo": float(ends[c][0, i]),
                            f"{name}_hi": float(ends[c][1, i]), f"{name}_silent": o[SILENT], f"{name}_wrong_repair": o[WRONG_REPAIR]})
            row["arrays_below_half"] = int((2 * good[:, i, 1] < PRODUCTS).sum())
            row.update(wrong=int(r["wrong"][:, i].sum()), case=case)      # not columns of the run
            rows.append(row)
    return rows


# ---------------------------------------------------------------- A. the run
def section_run(rep, run, log, records):
    rep.say("A. the run and its files")
    cfg = json.loads((run / "config.json").read_text())
    c = cfg["config"]
    rep.equal("config.json: numbers of the protocol", [
        ("points", POINTS, c.get("N")), ("q", Q, c.get("Q")), ("rows", ROWS, c.get("ROWS")), ("bits of a cell", 1, c.get("CELL_BITS")),
        ("devices", DEVICES, c.get("DEVICES")), ("arrays", INSTANCES, c.get("INSTANCES")), ("inputs", PRODUCTS, c.get("BATCH")),
        ("reference cells", CELLS, c.get("CELLS")), ("times", [TIMES[b] for b in READ], list(c.get("TIMES", []))),
        ("kelvin", [float(v) for v in KELVIN], c.get("KELVIN")), ("apart", [float(v) for v in APART], c.get("APART")),
        ("G2", 0.05, c.get("G2_CHANGE")),
        ("cases", [[k, "" if a is None else TIMES[a], TIMES[b], float(dt), float(x), how] for k, a, b, dt, x, how in CASES],
         c.get("CASES"))])
    rep.equal("config.json: SHA-256 of the code of the run against the repository",
              [(f, sha256(ROOT / f), v) for f, v in cfg["files"].items()])
    lines = [re.sub(r"^\[[^\]]*\] ?", "", v) for v in log.splitlines()]
    rep.item("log: names the run and ends with 'done'", lines[0].startswith(f"E31.3 run {run.name}") and lines[-1] == "done",
             f"'{lines[0]}', '{lines[-1]}'")
    table, at = read_csv(run / "temperature.csv"), lines.index("temperature") + 1
    bad = [i for i, r in enumerate([dict(zip(table[0], table[0]))] + table) if lines[at + i].split() != " ".join(r.values()).split()]
    rep.item("log: its table equals temperature.csv", not bad, f"{len(table) + 1} lines, {len(bad)} differ")
    o, w = (np.stack([r[k] for r in records]) for k in ("outcomes", "wrong"))
    rep.item("records: 512 arrays and 75 cases of three devices; the six outcomes add up to 2048 products and hold the wrong ones, "
             "and no right product is rejected or changed",
             o.shape == (3, INSTANCES, len(CASES), 2, 6) and not (o.sum(axis=-1) - PRODUCTS).any()
             and not (o[..., REPAIRED:FALSE_ALARM].sum(axis=-1) - w[..., None]).any() and not o[..., FALSE_ALARM].any(),
             f"{w.size} values")


# ---------------------------------------------------------------- B. generators and decisions
def rank(M):
    """Rank of a matrix mod q."""
    M, r = M.copy() % Q, 0
    for c in range(M.shape[1]):
        p = next((i for i in range(r, len(M)) if M[i, c]), None)
        if p is None:
            continue
        M[[r, p]] = M[[p, r]]
        M[r] = M[r] * INVERSE[M[r, c]] % Q
        for i in range(len(M)):
            if i != r:
                M[i] = (M[i] - M[i, c] * M[r]) % Q
        r += 1
    return r


def section_tools(rep, a):
    rep.say("B. the generators and my decisions on 4 rows")
    lists = [[2500, 1, 77]] + [[3110, 1, ROWS, k] for k in range(INSTANCES)]
    for d in range(len(DEVICES)):
        for k in range(INSTANCES):
            lists += [[3110, 0, ROWS, d, k]] + [[3120, kind, ROWS, d, k] for kind in (1, 2, 3)]
            lists += [[3111, ROWS, d, k, j] for j in (0, 1, 2)]
    states = {tuple(np.random.SeedSequence(v).generate_state(4)) for v in lists}
    rep.item("no two generators of the run start in the same state (cells, energies, new noise, reference cells, inputs)",
             len(states) == len(lists), f"{len(lists)} generators, {len(states)} states")
    rng, A, blocks, every = np.random.default_rng(31367), np.flatnonzero(IN_A), [], np.arange(1, Q)
    for m, values in ((1, every), (2, A), (2, every), (3, A), (3, every), (4, A), (4, every)):
        e = np.zeros((ROWS, 6000), np.int64)
        e[np.argsort(rng.random(e.shape), axis=0)[:m], np.arange(6000)] = rng.choice(values, (m, 6000))
        blocks.append(e)
    twin = np.zeros((ROWS, 2 * len(A)), np.int64)                    # equal errors half a turn apart
    twin[0, :len(A)] = twin[2, :len(A)] = twin[1, len(A):] = twin[3, len(A):] = A
    e = np.hstack([*blocks, twin])
    dec, S = Decoders(ROWS, Q, pow(base.OMEGA, POINTS // ROWS, Q)), a.references @ e % Q
    five = dec.decide(S, "peterson", None, IN_A)
    theirs = [outcomes(e, *dec.decide(S[:3]), Q), outcomes(e, *without_half_turn(S, *five), Q)]
    bad, kinds = [], []
    for (verdict, take), t in zip(a.decide(S), theirs):
        right = ((e - take) % Q == 0).all(axis=0)
        mine = np.where(verdict == 0, SILENT, np.where(verdict == 2, REJECTED, np.where(right, REPAIRED, WRONG_REPAIR)))
        bad.append(int((mine != t).sum()))
        kinds.append([int((mine == v).sum()) for v in (REPAIRED, SILENT, WRONG_REPAIR)])
    rep.item("my decisions against the decoders of the repository, on constructed errors of one to four outputs", bad == [0, 0],
             f"{e.shape[1]} errors, {bad[0]} and {bad[1]} differ (three references, rule 7); repaired, silent and wrongly repaired "
             f"{kinds[0]} and {kinds[1]}")
    rep.item("on 4 points the four syndromes determine the error, so four references cannot pass a wrong product or repair one wrongly",
             rank(a.references) == ROWS and kinds[1][1:] == [0, 0], f"rank {rank(a.references)} of the four references, "
             f"{rank(a.references[:3])} of three")


# ---------------------------------------------------------------- C. the cases of E31.2
def section_e31_2(rep, records, theirs, log):
    rep.say("C. R0: the cases at 25 degrees C that E31.2 has too")
    shared = [(("no fit", None, b, 0, 0, how), ("no fit", None, b, base.GAINS[i])) for b in READ for how, i in ((BESIDE, 0), (MANY, 2))]
    shared.append((("fit", 2, 4, 0, 0, BESIDE), ("one read", 2, 4, base.FACTORS[3])))
    mine, other = [], []
    for r, t in zip(records, theirs):
        for c, q in shared:
            for v, w, i in ((mine, r, AT[c]), (other, t, base.FIT_CASES.index(q))):
                v.append(np.column_stack([w["events"][:SHARED, i], w["wrong"][:SHARED, i], w["outcomes"][:SHARED, i].reshape(SHARED, -1)]))
    ok = rep.same("R0: events, wrong products and outcomes of the first 128 arrays", np.array(mine), np.array(other), f"{len(mine)} cases")
    m = re.search(r"\] R0 (\d+) cases of E31\.2 .*: (\w+)\n", log)
    rep.item("log: the cases of R0", m and (int(m[1]), m[2]) == (len(mine), str(ok)), f"{m and m.groups()}; mine {len(mine)}, {ok}")
    return ok


# ---------------------------------------------------------------- D. the gain
def section_gain(rep, records, h):
    rep.say("D. the gain of the reference cells")
    gains = np.stack([r["gain"] for r in records])
    gap = np.abs(gains - h["gains"])
    rep.item("gain of every array and case, from the reference cells rebuilt", gap.max() < 1e-9,
             f"{gap.size} values, largest difference {gap.max():.1e}, from the last digits of k_B")
    far = {}
    for (d, case), (mean, spread, middle, width) in h["own"].items():
        g = gains[d, :, AT[case]]
        far[d, case, "mean"] = (g.mean() - mean) / (spread / math.sqrt(INSTANCES))
        far[d, case, "rms"] = (math.sqrt(((g - 1) ** 2).mean()) - middle) / width
    worst = max(far, key=lambda k: abs(far[k]))
    rep.item("its mean and its root mean square distance from 1 follow from the statistics of the devices: within 5 standard "
             "deviations of what 512 arrays with my own cells give", abs(far[worst]) < 5,
             f"{len(far)} values, farthest {far[worst]:+.1f} ({DEVICES[worst[0]]}, {label(worst[1])}, {worst[2]}), "
             f"{sum(abs(v) > 2 for v in far.values())} beyond 2")
    many = gains[:, :, [i for i, c in enumerate(CASES) if c[5] == MANY]]
    rep.item("the gain of the population is 1", np.abs(many - 1).max() < 1e-12, f"largest difference {np.abs(many - 1).max():.1e}")
    off = {x: 100 * (growth(30 + x) / growth(30) - 1) for x in APART}
    rep.item("protocol: 2.6 % per kelvin at 25 degrees C, 14 % at 5 K and with it half a unit of a sum of 4; 2 %, 4 % and 11 % for "
             "1, 2 and 5 K at 55 degrees C", cell_equals("2.6", 100 * (growth(1) - 1)) and cell_equals("14", 100 * (growth(5) - 1))
             and ROWS * (growth(5) - 1) > 0.5 and all(cell_equals(t, off[x]) for t, x in (("2", 1), ("4", 2), ("11", 5))),
             f"{100 * (growth(1) - 1):.2f} %, {100 * (growth(5) - 1):.1f} %, {ROWS * (growth(5) - 1):.2f}; "
             + ", ".join(f"{x:+d} K {v:+.1f} %" for x, v in off.items()))


# ---------------------------------------------------------------- E. arrays rebuilt
def section_sample(rep, records, h):
    rep.say("E. arrays rebuilt with my own model")
    for d, r in enumerate(records):
        ks = [k for e, k in h["sample"] if e == d]
        if not ks:
            continue
        got = [h["sample"][d, k] for k in ks]
        at = [AT[c] for c in got[0]]
        text = f"{DEVICES[d]}, {len(ks)} arrays from {min(ks)} to {max(ks)}, {len(at)} cases"
        rep.same(f"{text}: events", [[g[c][0] for c in g] for g in got], r["events"][np.ix_(ks, at)])
        rep.same(f"{text}: wrong products", [[g[c][1] for c in g] for g in got], r["wrong"][np.ix_(ks, at)])
        mine = np.array([[g[c][2] for c in g] for g in got])
        rep.same(f"{text}: outcomes of three references and of rule 7", mine, r["outcomes"][np.ix_(ks, at)],
                 f"{mine[:, :, 1, REPAIRED].sum()} repaired and {mine[:, :, 1, REJECTED].sum()} rejected by rule 7")
    theirs = sum(int(r["outcomes"][:, :, 0, WRONG_REPAIR].sum()) for r in records)
    mine = sum(o[0][WRONG_REPAIR] for cases in h["found"].values() for _, _, o, _ in cases.values())
    rep.item("the wrong repairs of three references, each found again in its array and case", mine == theirs, f"{mine} and {theirs}: "
             + "; ".join(f"{DEVICES[d]}, array {k}, {label(c)}" for (d, k), cases in h["found"].items() for c in cases))


# ---------------------------------------------------------------- F. the table, G. the gates
KEYS = ("device", "lines", "calibrated", "read", "kelvin", "reference_cells_apart_K", "offset_and_gain")
ENDS = ("three_lo", "three_hi", "rule_7_lo", "rule_7_hi")


def section_table(rep, mine, theirs):
    rep.say("F. temperature.csv from the records")
    if len(mine) != len(theirs):
        return rep.item("temperature.csv: rows", False, f"mine {len(mine)}, theirs {len(theirs)}")
    columns = list(theirs[0])
    for title, cols in (("cases, gains, counts and shares", [c for c in columns if c not in ENDS]), ("intervals", list(ENDS))):
        bad = [f"{'/'.join(b[k] for k in KEYS)} {c}: mine {a.get(c)}, theirs {b[c]}"
               for a, b in zip(mine, theirs) for c in cols if c not in a or not cell_equals(b[c], a[c])]
        rep.item(f"temperature.csv: {title}", not bad, f"{len(mine)} rows, {len(cols)} columns ({', '.join(cols)}), "
                 f"{len(mine) * len(cols)} cells, {len(bad)} differ" + "".join(f"; {v}" for v in bad[:5]))


def changes(p, how=BESIDE):
    """No fit: share delivered right against that at 25 degrees C, {(device, read, kelvin): difference}."""
    return {(d, b, dt): p[d, ("no fit", None, b, dt, 0, how)] - p[d, ("no fit", None, b, 0, 0, how)]
            for d in DEVICES for b in READ for dt in KELVIN if dt}


def place(k):
    return f"{k[0]}, {TIMES[k[1]]}, {25 + k[2]} degrees C"


def section_gates(rep, rows, run, log, r0):
    rep.say("G. the gates")
    p = {(r["device"], r["case"]): r["rule_7_delivered_right"] for r in rows}
    change, passed = changes(p), sum(r["rule_7_silent"] + r["rule_7_wrong_repair"] for r in rows)
    over = [k for k, v in change.items() if abs(v) > 0.05]
    gates = {"R0": (r0, "section C"), "G1": (passed == 0, f"{passed} silent or wrongly repaired by rule 7"),
             "G2": (not over, f"{len(over)} of {len(change)} changes above 0.05: "
                    + ", ".join(f"{change[k]:+.4f} ({place(k)})" for k in over))}
    cfg = {k.split("_")[0]: v for k, v in json.loads((run / "config.json").read_text())["gates"].items()}
    in_log = dict(re.findall(r"\] ([RG]\d)_\w+: (\w+)$", log, re.M))
    for k, (ok, numbers) in gates.items():
        rep.item(f"{k} {'holds' if ok else 'does not hold'} for my values; config.json and the log say the same",
                 cfg.get(k) is ok and in_log.get(k) == ("PASS" if ok else "FAIL"),
                 f"{numbers}; config.json {cfg.get(k)}, log {in_log.get(k)}")
    rep.item("config.json and the log have these three gates and no other", set(cfg) == set(in_log) == set(gates))
    products, wrong = sum(r["products"] for r in rows), sum(r["wrong"] for r in rows)
    m = re.search(r"\] (\d+) products, (\d+) of them wrong; one-sided 95 % limit for a count of 0 among them: (\S+)\n", log)
    n = re.search(r"degrees C against 25: (\S+) to (\S+)\n", log)
    rep.item("log: products, wrong products, the limit for a count of 0 among them, and the range of the changes",
             m and int(m[1]) == products and int(m[2]) == wrong and cell_equals(m[3], 1 - 0.05 ** (1 / wrong))
             and n and cell_equals(n[1], min(change.values())) and cell_equals(n[2].lstrip("+"), max(change.values())),
             f"{m and m.groups()}, {n and n.groups()}; mine {products}, {wrong}, {min(change.values()):+.4f} to "
             f"{max(change.values()):+.4f}")
    return {k: v[0] for k, v in gates.items()}


# ---------------------------------------------------------------- H. where the losses come from
def spread_of(dt, spread=E_A_SPREAD):
    """Standard deviation, in percent, that the spread of the activation energy leaves from cell to cell, to first order."""
    return 100 * spread / BOLTZMANN * abs(1 / T_0 - 1 / (T_0 + dt))


def section_energy(rep, records, h):
    rep.say("H. the spread of the activation energies")
    spread, alike = h["alike"][False], h["alike"][True]              # array, read, 25, 55 and 85 degrees C
    at = [[AT["no fit", None, b, dt, 0, MANY] for dt in (0, 30, 60)] for b in READ]
    o = records[0]["outcomes"][:len(spread), :, 1][:, np.array(at)]
    same = np.array_equal((o[..., RIGHT] + o[..., REPAIRED]) / PRODUCTS, spread)
    ok = rep.item("hermes1, no fit, population: with one activation energy for all cells every array delivers the same at 25, 55 and 85 "
                  "degrees C; with the spread of 15 meV it loses", same and np.ptp(alike, axis=2).max() == 0
                  and (spread[:, :, 0].mean(axis=0) > spread[:, :, 2].mean(axis=0)).all(),
                  f"{len(spread)} arrays, 25 and 85 degrees C: " + "; ".join(
                      f"{TIMES[b]} {spread[:, i, 0].mean():.3f} and {spread[:, i, 2].mean():.3f}, one energy {alike[:, i, 0].mean():.3f} "
                      f"and {alike[:, i, 2].mean():.3f}" for i, b in enumerate(READ)))
    equal = 1000 * E_A_SPREAD * spread_of(60) / spread_of(30)
    rep.item("protocol, limits: a spread of 27 meV at 55 degrees C leaves what 15 meV leave at 85", cell_equals("27", equal),
             f"{equal:.2f} meV")
    return ok


# ---------------------------------------------------------------- I. the Record
def record_statements(run, log, rows, records, gates, energy_ok):
    """Every sentence of the Record, in its order: a name, the text with {} for every number that I compute, my values
    for them, whether what it says besides holds, and the numbers behind that."""
    out, two = [], DEVICES[1:]
    p = {(r["device"], r["case"]): r["rule_7_delivered_right"] for r in rows}
    below = {(r["device"], r["case"]): r["arrays_below_half"] for r in rows}
    products, wrong = sum(r["products"] for r in rows), sum(r["wrong"] for r in rows)

    def say(name, text, *values, holds=True, why=""):
        out.append((name, text, list(values), bool(holds), why))

    def no_fit(d, b, dt, apart=0, how=BESIDE):
        return p[d, ("no fit", None, b, dt, apart, how)]

    clock, change = re.findall(r"^\[\S+ (\d\d:\d\d):\d\d JST\]", log, re.M), changes(p)
    say("the run",
        f"Run `{run.name}` ({clock[0]} to {clock[-1]} JST): table `temperature.csv` in `results/E31.3/{run.name}/`, log "
        f"`logs/E31.3/E31.3_{run.name}.log`. R0 and G1 PASS, G2 FAIL. {{}} products, {{}} of them wrong before the check; four "
        "references pass none as clean and repair none wrongly, as they must on {} points, where the four syndromes determine the "
        "error; three pass none and repair {} wrongly.", products, wrong, ROWS, sum(r["three_wrong_repair"] for r in rows),
        holds=gates == {"R0": True, "G1": True, "G2": False} and sum(r["three_silent"] for r in rows) == 0
        and rank(base.Arrays(ROWS, 0).references) == ROWS, why="rank 4 of the four references (section B)")
    widest = max(rows, key=lambda r: r["rule_7_hi"] - r["rule_7_lo"])
    say("what the numbers are",
        "Shares of the products delivered right with four references and rule 7; the rest is rejected and has to be computed again. "
        "The {} % intervals over the {} arrays are at most {} wide.", 95, INSTANCES, UpTo(widest["rule_7_hi"] - widest["rule_7_lo"]),
        holds=gates["G1"], why=f"widest at {widest['device']}, {label(widest['case'])}")

    # the scale from cells beside the array
    mild, hot = ({k: v for k, v in change.items() if (k[2] == 60) is at_85} for at_85 in (False, True))
    say("the headline",
        "From {} to {} °C arrays of {} rows lose little on two of the three devices if their scale comes from cells beside them (at "
        "most {}), more on `hermes1` ({}); at {} °C every device loses.", 0, 55, 4,
        UpTo(max(-v for k, v in mild.items() if k[0] in two)), max(-v for k, v in mild.items() if k[0] == "hermes1"), 85,
        holds=max(hot.values()) < 0, why=f"at 85 degrees C from {-max(hot.values()):.4f} to {-min(hot.values()):.4f}")
    say("the first table",
        "No line calibrated, {} reference cells of each level at the temperature of the array (in brackets the arrays of {} that "
        "deliver less than half of their products), and in the last column a scale that is kept at {} °C while the array is {} K "
        "warmer:", CELLS, INSTANCES, 25, 5)
    ranges = [f(change[k] for k in change if k[2] in dts) for dts in ((5, 30), (-25,), (60,)) for f in (min, max)]
    say("the changes",
        "Against {} °C the change is {} to +{} at {} and {} °C, {} to +{} at {} °C and {} to {} at {} °C.", 25, *ranges[:2], 30, 55,
        *ranges[2:4], 0, *ranges[4:], 85)
    over = {k for k, v in change.items() if abs(v) >= 0.05}
    named = {("hermes1", b, 60) for b in READ} | {("hermes1", 4, -25), ("hermes1", 4, 30), ("pcmlike", 4, 60)}
    say("what is left, and G2",
        "What the reference cells cannot take out is the spread of the activation energy from cell to cell, {} % of a conductance at {} "
        "and at {} °C and {} % at {} °C (the 5.5 % and 10 % of the prediction), so G2, a change below {} everywhere, holds for "
        "`hermes2` only: `hermes1` is over it at {} °C at every time and after one year also at {} and {} °C, `pcmlike` after one year "
        "at {} °C.", spread_of(30), 0, 55, spread_of(60), 85, 0.05, 85, 0, 55, 85,
        holds=over == named and energy_ok and cell_equals("5.3", spread_of(-25)),
        why=f"{spread_of(-25):.2f} %, {spread_of(30):.2f} % and {spread_of(60):.2f} %; {len(over)} changes over 0.05, those that the "
        f"sentence names: {over == named}")
    gain = {(d, b, dt): no_fit(d, b, dt, 0, MANY) - no_fit(d, b, dt) for d in DEVICES for b in READ for dt in KELVIN}
    best, many = max(gain, key=gain.get), {k for k, v in changes(p, MANY).items() if abs(v) >= 0.05}
    say("more reference cells",
        "More reference cells would help little: the means of the population give at most {} more (`hermes1` after one year at {} °C).",
        UpTo(gain[best]), 55, holds=best == ("hermes1", 4, 30),
        why=f"{min(gain.values()):+.3f} at worst; with the population the same changes are over 0.05: {many == over}")

    # a scale that does not follow
    kept = {(d, b, dt): no_fit(d, b, dt, 0, KEPT) for d in DEVICES for b in READ for dt in KELVIN if dt}
    five = [v for k, v in kept.items() if k[2] == 5]
    dear = {(d, b): no_fit(d, b, 5) - kept[d, b, 5] for d in DEVICES for b in READ}
    say("a scale that does not follow",
        "A scale that does not follow the temperature costs {} % of the products or more at {} K and leaves {} to {} of them right, and "
        "none at {}, {} and {} °C.", 100 * min(dear.values()), 5, min(five), max(five), 0, 55, 85,
        holds=max(v for k, v in kept.items() if k[2] != 5) == 0,
        why=f"against reference cells beside the array {min(dear.values()):.4f} to {max(dear.values()):.4f}")
    apart = {(d, b, x): no_fit(d, b, 30, x) - no_fit(d, b, 30) for d in DEVICES for b in READ for x in APART}
    cost = {x: max(-apart[d, b, x] for d in DEVICES for b in READ) for x in APART}
    worst = {x: max(((d, b) for d in DEVICES for b in READ), key=lambda k: -apart[(*k, x)]) for x in APART}
    say("reference cells apart, the headline",
        "The reference cells may be {} K warmer than the array, but not {} K colder. Array at {} °C, reference cells colder or warmer:",
        2, 2, 55, holds=cost[2] < 0.01 and cost[-2] > 0.05, why="largest loss " + ", ".join(
            f"{v:.3f} ({abs(x)} K {'colder' if x < 0 else 'warmer'})" for x, v in cost.items())
        + f"; hermes2 2 K colder {max(-apart['hermes2', b, -2] for b in READ):.3f}")
    say("colder and warmer",
        "Colder reference cells, which make the scale too small and every sum too large, do more harm than warmer ones. Two kelvin "
        "warmer cost at most {} on these devices and times, one kelvin colder up to {} and two up to {} (`hermes1` after one year; "
        "`pcmlike` {}).", UpTo(cost[2]), UpTo(cost[-1]), UpTo(cost[-2]), UpTo(max(-apart["pcmlike", b, -2] for b in READ)),
        holds=all(apart[d, b, -x] <= apart[d, b, x] for d in DEVICES for b in READ for x in (1, 2, 5)) and worst[-2] == ("hermes1", 4))
    year = {(d, x): paired(records[i], ("no fit", None, 4, 30, x, BESIDE), ("no fit", None, 4, 30, 0, BESIDE))
            for i, d in enumerate(DEVICES) for x in (1, 2)}
    say("a warmer scale after one year",
        "After one year warmer reference cells deliver more than cells at the temperature of the array on `pcmlike` ({} at {} K, {} at {} "
        "K) and on `hermes1` at {} K ({}; at {} K the {} are within chance), not on `hermes2`: the scale of the mean of the cells is not "
        "always the best one.", year["pcmlike", 1][0], 1, year["pcmlike", 2][0], 2, 1, year["hermes1", 1][0], 2, year["hermes1", 2][0],
        holds=min(year[k][1] for k in (("pcmlike", 1), ("pcmlike", 2), ("hermes1", 1))) > 0
        and year["hermes1", 2][1] < 0 < year["hermes1", 2][2] and max(year["hermes2", x][0] for x in (1, 2)) <= 0,
        why="95 % intervals of the paired differences: " + ", ".join(
            f"{v:+.4f} ({lo:+.4f} to {hi:+.4f}; {d}, {x} K)" for (d, x), (v, lo, hi) in year.items()))

    # fitted lines
    fit = {(d, a, b, dt): p[d, ("fit", a, b, dt, 0, BESIDE)] for d in DEVICES for a, b in FITTED for dt in KELVIN}
    more = {k: v - no_fit(k[0], k[2], k[3]) for k, v in fit.items()}
    helped = {k for k in more if k[0] == "hermes1" or (k[0] == "pcmlike" and (k[2] == 4 or k[1:] == (2, 2, 60)))}
    cost_2 = ("hermes2", 2, 2, 60)
    small = [v for k, v in more.items() if k not in helped and k != cost_2]
    say("the third table", "Lines fitted once at {} °C and the common factor from the {} reference cells of the highest level:", 25, CELLS)
    say("what the fit does",
        "The fit helps `hermes1` and, after one year or at {} °C after 1 day, `pcmlike`; on `hermes2` it changes little and costs {} at {} "
        "°C after 1 day. At {} °C fitted lines lose too.", 85, -more[cost_2], 85, 85,
        holds=min(more[k] for k in helped) > 0 and max(abs(v) for v in small) < 0.015
        and all(fit[d, a, b, 60] < fit[d, a, b, 0] for d in DEVICES for a, b in FITTED),
        why=f"it helps by {min(more[k] for k in helped):.4f} to {max(more[k] for k in helped):.4f}, costs {-more[cost_2]:.4f} there; the "
        f"others change by {min(small):+.4f} to {max(small):+.4f}")
    say("arrays below half with the fit",
        "Arrays that deliver less than half remain with the fit: {} of {} for `hermes1` fitted after 1 day and read after one year at {} "
        "°C, {} at {} °C.", below["hermes1", ("fit", 2, 4, 0, 0, BESIDE)], INSTANCES, 25,
        below["hermes1", ("fit", 2, 4, 60, 0, BESIDE)], 85)

    # what it says
    warm = (-25, 0, 5, 30)
    share, few = ({d: [v[d, ("no fit", None, 4, dt, 0, BESIDE)] for dt in warm] for d in DEVICES} for v in (p, below))
    close = {(d, x): no_fit(d, 4, 30, x) for d in two for x in (-1, 2)}
    say("what this says",
        "What this says: the statement of E31.2 that {} rows deliver nearly every product after one year without a calibration of their "
        "lines holds from {} to {} °C for `hermes2` ({} and more) and to {} for `pcmlike`, where {} to {} of the {} arrays deliver less "
        "than half, not for `hermes1` ({} to {} after one year, {} to {} such arrays), and only with reference cells that are at most "
        "about {} K colder or {} K warmer than the array (tried at {} °C).", 4, 0, 55, min(share["hermes2"]), min(share["pcmlike"]),
        min(few["pcmlike"]), max(few["pcmlike"]), INSTANCES, min(share["hermes1"]), max(share["hermes1"]), min(few["hermes1"]),
        max(few["hermes1"]), 1, 2, 55, holds=min(close.values()) > 0.88,
        why="at 55 degrees C, after one year: " + ", ".join(f"{v:.3f} ({d}, {x:+d} K)" for (d, x), v in close.items()))
    say("the cost", "It is a statement about right products; what the checks of such small stages cost is in E26.6.",
        holds=(ROOT / "experiments" / "E26.6").is_dir())
    return out


def known_tables(rows):
    """For every table of the Record its header, the first cells of its rows, and a function from these to the other cells:
    the form of a cell and my values."""
    by, names = {(r["device"], r["case"]): r for r in rows}, {"first read": 0, "1 day": 2, "1 year": 4}
    degrees = [f"{25 + dt} °C" for dt in KELVIN]

    def share(d, case):
        return by[d.strip("`"), case]["rule_7_delivered_right"]

    def beside(d, read):
        cells = [by[d.strip("`"), ("no fit", None, names[read], dt, 0, BESIDE)] for dt in KELVIN]
        return [("{} ({})", [r["rule_7_delivered_right"], r["arrays_below_half"]]) for r in cells] + [
            ("{}", [share(d, ("no fit", None, names[read], 5, 0, KEPT))])]

    def apart(d, read):
        return [("{}", [share(d, ("no fit", None, names[read], 30, x, BESIDE))]) for x in (-5, -2, -1, 0, 1, 2, 5)]

    def fitted(d, a, read):
        return [("{}", [share(d, ("fit", names[a], names[read], dt, 0, BESIDE))]) for dt in KELVIN]
    each = [[f"`{d}`", b] for d in DEVICES for b in names]
    once = [("first read", "first read"), ("1 day", "1 day"), ("1 day", "1 year")]
    return [(["device", "read", *degrees, "scale kept at 25 °C, array at 30 °C"], each, beside),
            (["device", "read", "5 K colder", "2 K", "1 K", "the same", "1 K warmer", "2 K", "5 K"], each, apart),
            (["device", "fitted", "read", *degrees], [[f"`{d}`", *v] for d in DEVICES for v in once], fitted)]


def section_record(rep, protocol, statements, tables):
    """R4: the tables cell by cell, the sentences from my values, and nothing left over."""
    rep.say("I. the Record (R4)")
    record = protocol.split("## Record", 1)[1]
    found = record_tables(record)
    rep.item("Record: it has the three tables that I know, in this order", [v[0] for v in found] == [v[0] for v in tables],
             f"{len(found)} and {len(tables)}")
    for (header, body), (_, heads, mine) in zip(found, tables):
        width, bad, cells = len(heads[0]), [], 0
        for row in body:
            who = " ".join(row[:width])
            if row[:width] not in heads or len(row) != len(header):
                bad.append(f"row {who} is not known")
                continue
            for name, text, (form, values) in zip(header[width:], row[width:], mine(*row[:width])):
                cells += len(values)
                shown = re.findall(NUM, text)
                digits = all(re.fullmatch(r"\d\.\d{3}", s) for s, v in zip(shown, values) if isinstance(v, float))
                if re.sub(NUM, "{}", text) != form or not digits:
                    bad.append(f"{who}, {name}: '{text}'")
                bad += [f"{who}, {name}: {s}, mine {v:.5g}" for s, v in zip(shown, values) if not cell_equals(s, v)]
        rep.item(f"Record, table '{' | '.join(header[:4])} ...': every cell, and every row that belongs to it once",
                 not bad and [r[:width] for r in body] == heads, f"{len(body)} rows, {cells} numbers, {len(bad)} differ"
                 + "".join(f"; {v}" for v in bad[:5]))

    def mask(text):
        return re.sub(MASKED, lambda m: "#" * len(m.group(0)), joined(text))
    raw = joined("\n".join(v for v in record.splitlines() if not v.strip().startswith("|")))
    prose, left = mask(raw), np.ones(len(raw), bool)
    for name, template, values, holds, why in statements:
        template = mask(template)
        m = re.search(re.escape(template).replace(r"\{\}", f"({NUM})"), prose)
        if not m:
            at = prose.find(template.split("{}")[0][:60])
            rep.item(f"Record, {name}", False, "the sentence is not in the Record as I state it"
                     + (f"; it reads '{raw[at:at + len(template) + 20]}'" if at >= 0 else ""))
            continue
        left[m.start():m.end()] = False
        bad = [f"{t} against {v:.6g}" for t, v in zip(m.groups(), values) if not fits_number(t, v)]
        if not holds:
            bad.append("the statement does not hold for my values")
        rep.item(f"Record, {name}", not bad, f"{len(values)} numbers" + (f" ({', '.join(m.groups())})" if values else "")
                 + "".join(f"; {v}" for v in bad) + (f"; {why}" if why else ""))
    closing = raw.find("R3 and R4")
    if closing >= 0:                                                 # the last line, once the check has run
        exact = raw[closing:].strip() == CLOSING
        rep.item("Record, R3 and R4: the line says PASS on every item, which every item above supports", exact and not rep.failed,
                 f"{rep.passed} PASS, {len(rep.failed)} FAIL before this one" + ("" if exact else "; its wording is another"))
        left[closing:] = left[closing:] & (not exact)
    rest = [m for m in re.finditer(NUM, prose) if left[m.start():m.end()].any()]
    words = re.sub(r"[\s\-]+", " ", "".join(c if k else " " for c, k in zip(raw, left))).strip()
    rep.item("Record: no sentence and no number is left over", not rest and not re.search(r"\w", words),
             f"{len(rest)} numbers, {len(re.findall(chr(92) + 'w+', words))} words left" + (f": '{words[:200]}'" if words else ""))


# ---------------------------------------------------------------- everything on one run
def compare(rep, run, log_path, protocol_path, h, theirs):
    log, records = log_path.read_text(), load_records(run)
    section_run(rep, run, log, records)
    section_tools(rep, h["arrays"][0])
    r0 = section_e31_2(rep, records, theirs, log)
    section_gain(rep, records, h)
    section_sample(rep, records, h)
    rows = my_table(records)
    section_table(rep, rows, read_csv(run / "temperature.csv"))
    gates = section_gates(rep, rows, run, log, r0)
    energy_ok = section_energy(rep, records, h)
    section_record(rep, protocol_path.read_text(), record_statements(run, log, rows, records, gates, energy_ok),
                   known_tables(rows))


# ---------------------------------------------------------------- errors planted in copies
def edit_cell(run, where, column, change):
    rows = read_csv(run / "temperature.csv")
    row = next(r for r in rows if tuple(r[k] for k in KEYS) == where)
    row[column] = change(row[column])
    with open(run / "temperature.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def edit_records(run, key, change):
    path = run / "records" / "arrays.npz"
    with np.load(path) as r:
        z = {k: r[k].copy() for k in r.files}
    change(z[key])
    np.savez_compressed(path, **z)


def with_model(h, places=((0, 1), (1, 511)), **change):
    """The sample replaced by one array of two devices, with my own model changed. The first one has pairs of equal errors
    half a turn apart in three cases, on which rule 5 and rule 7 differ."""
    out = {}
    for d, k in places:
        a = Arrays(d)
        for name, v in change.items():
            setattr(a, name, v)
        out[d, k] = a.at_temperatures(k)
    return dict(h, sample=out)


MODEL_ERRORS = [
    ("reference cells at the temperature of the array where they are colder or warmer", dict(apart_counts=False)),
    ("a scale that follows the temperature where it is kept at 25 degrees C", dict(kept_scale=False)),
    ("reference cells that all have the mean activation energy", dict(energies_of_the_reference=False)),
    ("rule 5 in place of rule 7", dict(half_turn=False)),
    ("the new noise drawn time by time first, then slice by slice", dict(time_by_time=True))]


def selftest(folder, run, log_path, h, theirs):
    """Every planted error is made in a fresh copy of the run, its log or the protocol, or in my own model, and has to make
    items fail that pass without it."""
    rep = Report()
    rep.say(f"E31.3 self-test of the independent check, copies of {run.name}")

    def results(change=None, mine=h, other=theirs):
        around = folder / "copy"
        shutil.rmtree(around, ignore_errors=True)
        copy, log, protocol = around / run.name, around / "run.log", around / "protocol.md"
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns("independent_check.txt"))
        shutil.copy(log_path, log)
        shutil.copy(ROOT / PROTOCOL, protocol)
        if change:
            change(copy, log, protocol)
        q = Report(quiet=True)
        compare(q, copy, log, protocol, mine, other)
        shutil.rmtree(around)
        return q
    clean = results()
    rep.item("the unchanged copy: items that fail also in the run itself, not counted below", True,
             f"{clean.passed} PASS, {len(clean.failed)} FAIL {clean.failed or ''}".strip())
    before = {v for v in clean.lines if v.startswith("FAIL")}

    def caught(change=None, **how):
        return [v[6:] for v in results(change, **how).lines if v.startswith("FAIL") and v not in before]

    def planted(text, change=None, **how):
        new = caught(change, **how)
        rep.item(f"planted: {text}", new, f"{len(new)} items fail: " + " | ".join(v[:100] for v in new[:4])
                 + (" | ..." if len(new) > 4 else "") if new else "not caught")

    where = ("pcmlike", "no fit", "no", "1 year", "30", "0", BESIDE)
    for text, column in (("a share delivered right", "rule_7_delivered_right"), ("the end of an interval", "rule_7_lo"),
                         ("the error of a gain", "gain_over_known_rms_error")):
        planted(f"one unit in the last digit of {text} in temperature.csv",
                lambda c, *_, column=column: edit_cell(c, where, column, lambda v: f"{float(v) - 1e-4:.4f}"))
    planted("one array more below half in temperature.csv",
            lambda c, *_: edit_cell(c, where, "arrays_below_half", lambda v: str(int(v) + 1)))

    def silent(o):
        at = np.argwhere(o[:, :, 1, REJECTED] > 0)[-1]
        o[at[0], at[1], 1, REJECTED] -= 1
        o[at[0], at[1], 1, SILENT] += 1

    def other_gain(g):
        g[440, AT["no fit", None, 2, 30, -2, BESIDE]] += 1e-6

    def one_event(e):
        e[SAMPLE[-1], AT["fit", 2, 4, 60, 0, BESIDE]] += 1
    planted("one rejected product of the records turned into a silent one", lambda c, *_: edit_records(c, "hermes2_outcomes", silent))
    planted("the gain of one array off by 1e-6 in the records", lambda c, *_: edit_records(c, "pcmlike_gain", other_gain))
    planted("one event more in one array of the sample", lambda c, *_: edit_records(c, "hermes1_events", one_event))
    gate = '"G2_the_temperature_costs_little": '
    planted("G2 true in config.json", lambda c, *_: edit(c / "config.json", gate + "false", gate + "true"))
    planted("the number of cases of R0 in the log", lambda c, log, p: edit(log, "R0 21 cases", "R0 20 cases"))
    planted("a share in a table of the Record, 0.947 to 0.948", lambda c, log, p: edit(p, "| 0.947 (29) |", "| 0.948 (29) |"))
    planted("a number of arrays in a table of the Record, 192 to 191", lambda c, log, p: edit(p, "0.656 (192)", "0.656 (191)"))
    planted("two numbers of sentences, -0.067 to -0.066 and 127 to 126", lambda c, log, p: (
        edit(p, "-0.067 to", "-0.066 to"), edit(p, "127 at 85", "126 at 85")))
    planted("a bound that is too wide, at most 0.004 to 0.006", lambda c, log, p: edit(p, "cost at most 0.004", "cost at most 0.006"))
    planted("a word: G2 PASS", lambda c, log, p: edit(p, "**G2 FAIL**", "**G2 PASS**"))
    planted("a sentence of no origin added to the Record",
            lambda c, log, p: p.write_text(p.read_text().rstrip() + "\n- At 70 degrees C it is about the same.\n"))
    broken = [{k: v.copy() for k, v in r.items()} for r in theirs]
    broken[2]["wrong"][31, base.FIT_CASES.index(("no fit", None, 4, base.GAINS[0]))] += 1
    planted("one wrong product more in one array of E31.2", other=broken)
    new = caught(mine=with_model(h))
    rep.item(f"nothing planted, my model with the two arrays of the next {len(MODEL_ERRORS)} lines: no item fails", not new,
             " | ".join(v[:100] for v in new))
    for text, change in MODEL_ERRORS:
        planted(f"my model: {text}", mine=with_model(h, **change))

    def close(c, log, p):
        if "**R3** and **R4**" not in p.read_text():
            p.write_text(p.read_text().rstrip() + "\n- **R3** and **R4**" + CLOSING[9:] + "\n")
    q = results(close)
    line = next((v for v in q.lines if "Record, R3 and R4" in v), "no such item")
    rep.item("the closing line on R3 and R4 in the Record: it passes if and only if every item before it does",
             line.startswith("PASS") == (not before) and not any("left over" in v for v in q.failed), line[:4] + line[line.rfind(":"):])
    rep.total()
    return 0 if not rep.failed else 1


def main():
    ap = argparse.ArgumentParser(description="Independent check of E31.3 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E31.3/<run>")
    ap.add_argument("--selftest", metavar="DIR", help="plant errors in copies under DIR; nothing is written into the run")
    args = ap.parse_args()
    run = Path(args.run).resolve()
    log_path = ROOT / "logs" / "E31.3" / f"E31.3_{run.name}.log"
    h, theirs = heavy(load_records(run)), load_e31_2()
    if args.selftest:
        return selftest(Path(args.selftest), run, log_path, h, theirs)
    rep = Report()
    rep.say(f"E31.3 independent check of {run.name}")
    compare(rep, run, log_path, ROOT / PROTOCOL, h, theirs)
    rep.total()
    (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n", encoding="utf-8")
    return 0 if not rep.failed else 1


if __name__ == "__main__":
    sys.exit(main())
