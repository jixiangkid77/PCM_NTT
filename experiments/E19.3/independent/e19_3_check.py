#!/usr/bin/env python3
"""Independent check of E19.3 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E19.3, with that of E19.2 for the devices and the law of the lines. The array
of 256 rows, the exact intervals and the closed form are those of my check of E19.2, which I import; from
src/pcm_ntt I import only the bootstrap over the instances (deterministic). The two sets of inputs, the
chances of the lines, the law and all counts are mine. Run it from the top of the repository:

    python3 -B experiments/E19.3/independent/e19_3_check.py --run results/E19.3/<run>

It writes <run>/independent_check.txt: one line per item, PASS or FAIL with the numbers, and the total.
`--selftest DIR` plants errors in copies under DIR and shows that the items catch them; it writes nothing
into the run. `--cache DIR` keeps my rebuilt devices for a second start.

What I check:
 A. the run: the plan in the configuration against the protocol, the hashes of the code, the log and its
    tables against the csv files;
 B. some devices of both cases at all their times, with all inputs of both sets: events and lines of both
    sets, wrong outputs and misses of s_0 and s_128 by the number of events;
 C. the law of the lines for these devices, with the chances of the first set and with those of the second:
    an exact programme over (number of events, residue of the sum). The lines are taken by their weight and
    their level; the ways to choose i of them multiply a shift of the residues by i times the value. Nothing
    is a character, and no weight is negative;
 D. the records, and every column of every table from them;
 E. the gate G1;
 F. the Record: its tables cell by cell, every sentence with a number rebuilt from my values, and no number
    may be left over.
"""
import argparse
import csv
import json
import math
import os
import pickle
import re
import shutil
import sys
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "experiments" / "E19.2" / "independent")]

import e19_2_check as before  # noqa: E402
from e19_2_check import Report, compare_table, exact_interval, faults, joined, read_csv, record_tables, sha256  # noqa: E402
from pcm_ntt.stats import ratio_bootstrap  # noqa: E402

# the exact interval of both references together has up to 11.4 million trials
before._log_factorial = np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, 12_000_001)))])

EXP = "E19.3"
PROTOCOL = "experiments/E19.3/E19_3_protocol.md"
Q, N, BITS = 7681, 256, 13
# cell bits, digit bits, times, transforms of each set
CASES = [("4-bit cells, 8-bit digits", 4, 8, [1.005, 1.006, 1.007, 1.008, 1.01, 1.012], 16384),
         ("2-bit cells, 1-bit digits", 2, 1, [40, 63, 100], 32768)]
FIRST_SEED, INPUT_SEED, DEVICES, DRAW, LAST = 19200, 1931, 64, 4096, 149
CLASSES = [(1, 1), (2, 2), (3, 5), (6, 9), (10, 14), (15, 19), (20, 29), (30, 49), (50, 74), (75, 99), (100, 149), (150, None)]
REFERENCES = [0, 128]
SAMPLE = {0: [2, 13, 24, 35, 46, 57], 1: [5, 26, 47]}               # the devices that I rebuild, by case


# ---------------------------------------------------------------- B. devices and inputs
class Array(before.Array):
    """The array of E19.2 with the spread of E1, for any cells and digits."""

    def __init__(self, cell, digit, seed):
        self.cell, self.digit = cell, digit
        self.slices, self.digits, rng = before.count_of(cell), before.count_of(digit), np.random.default_rng(seed)
        self.w = np.concatenate([before.MATRIX >> (cell * s) & ((1 << cell) - 1) for s in range(self.slices)])
        self.nu = np.concatenate([before.NU + before.NU_SPREAD * rng.standard_normal((N, N)) for _ in range(self.slices)])
        self.top = (1 << digit) - 1


def one_set(array, rng, size):
    """All transforms of one set: how often every line (digit, slice and output) gives every level, the number of
    events of every transform and its output errors."""
    often, K, wrong, sums = {}, [], [], []
    for _ in range(size // DRAW):
        x = rng.integers(0, Q, (N, DRAW))
        e, k = np.zeros((N, DRAW)), np.zeros(DRAW, dtype=np.int64)
        for d in range(array.digits):
            L = array.levels(array.bits(x, d))
            k += np.count_nonzero(L, axis=0)
            for level in np.unique(L[L != 0]):
                n = np.count_nonzero(L == level, axis=1)
                often[d, int(level)] = often.get((d, int(level)), 0) + n
            for s in range(array.slices):
                e += L[s * N:(s + 1) * N] * np.float32(array.weight(s, d))
        e = np.mod(e, Q)
        K.append(k)
        wrong.append(e.any(axis=0))
        sums.append(np.stack([before.REFERENCES[r].astype(float) @ e % Q for r in REFERENCES]).astype(np.int64))
    lines = [np.zeros(array.slices * N, dtype=bool) for _ in range(array.digits)]
    for (d, _), n in often.items():
        lines[d] |= n > 0
    return dict(often=often, K=np.concatenate(K), wrong=np.concatenate(wrong), sums=np.concatenate(sums, axis=1),
                events=int(sum(v.sum() for v in K)), lines=int(sum(v.sum() for v in lines)),
                values=int(sum(np.count_nonzero(n) for n in often.values())))


# ---------------------------------------------------------------- C. the law of the lines
def law_of_the_lines(array, often, size, reference):
    """P(sum = 0 | K), K = 0 to 149, every line giving each of its values with its own chance, independently of the others.

    The state is the weight of every pair (events so far, residue of the sum). Lines of the same weight 2^e and level l
    move it together: i of them move the residue by i l 2^e and have the elementary symmetric sum of their odds as
    weight. For s_128 the outputs with an odd number have the other sign."""
    even, chance = np.arange(N) % 2 == 0, {}
    for (d, level), n in often.items():
        p = (n / size).reshape(array.slices, N)
        for s in range(array.slices):
            for keep, sign in ((even, 1), (~even, -1 if reference == 128 else 1)):
                some = p[s][keep]
                some = some[some > 0]
                if len(some):
                    chance.setdefault(sign * level * array.weight(s, d) % Q, []).append(some)
    odds = {v: np.concatenate(p) / (1 - np.concatenate(p)) for v, p in chance.items()}
    # a common factor per event takes the largest number of events into the middle of the weights; it cancels in P
    tilt = max(1.0, LAST / sum(o.sum() for o in odds.values()))
    J = np.zeros((LAST + 1, Q))
    J[0, 0] = 1.0
    for value, o in odds.items():
        ways = np.zeros(LAST + 1)
        ways[0] = 1.0
        for x in o * tilt:
            ways[1:] += x * ways[:-1]
        new = ways[0] * J
        for i in range(1, LAST + 1):
            if ways[i] < 1e-17 * ways.max() and i > o.sum() * tilt:
                break
            shift = i * value % Q
            new[i:, shift:] += ways[i] * J[:LAST + 1 - i, :Q - shift]
            if shift:
                new[i:, :shift] += ways[i] * J[:LAST + 1 - i, Q - shift:]
        J = new / new.max()
    every = J.sum(axis=1)
    return np.divide(J[:, 0], every, out=np.zeros(LAST + 1), where=every > 0)


def rebuild(case, device, size=None):
    """The records of one device at all its times; with `size` only the first transforms of each set."""
    _, cell, digit, times, whole = CASES[case]
    size = size or whole
    array, out = Array(cell, digit, FIRST_SEED + device), []
    for j, tau in enumerate(times):
        array.set_time(float(tau))
        first, second = (one_set(array, np.random.default_rng([INPUT_SEED, case, device, j, s]), size) for s in (0, 1))
        at, wrong = before.class_of(second["K"], CLASSES), second["wrong"]
        # a line with several values counts once for each of them, as in the law; `different` are the lines themselves
        r = dict(case=case, device=device, place=j, events=[first["events"], second["events"]],
                 lines=[first["values"], second["values"]], different=[first["lines"], second["lines"]],
                 wrong=np.bincount(at[wrong], minlength=len(CLASSES)),
                 missed=np.stack([np.bincount(at[wrong & (s == 0)], minlength=len(CLASSES)) for s in second["sums"]], axis=1))
        number = np.bincount(np.minimum(second["K"][wrong], LAST + 1), minlength=LAST + 2)[:LAST + 1]
        place = before.class_of(np.arange(LAST + 1), CLASSES)
        for name, chances in (("law", first), ("law_same_inputs", second)):
            law = np.zeros((len(CLASSES), len(REFERENCES)))
            for i, reference in enumerate(REFERENCES):
                P = law_of_the_lines(array, chances["often"], size, reference)
                np.add.at(law[:, i], place[1:], (number * P)[1:])
            r[name] = law
        out.append(r)
    return out


def heavy(cache):
    """My rebuilt devices; with --cache they are read back on a second start."""
    def once(name, work):
        path = Path(cache) / f"{name}.pkl" if cache else None
        if path and path.exists():
            return pickle.loads(path.read_bytes())
        value = work()
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pickle.dumps(value))
        return value
    h = dict(devices=[r for c, devices in SAMPLE.items() for k in devices for r in once(f"device_{c}_{k}", lambda: rebuild(c, k))])
    h["short"] = [[once(f"short_{c}_{k}", lambda: rebuild(c, k, DRAW)) for k in range(4)] for c in range(2)]
    h["closed"] = once("closed", lambda: [before.equal_values(c[1], c[2], 2)[2] for c in CASES])
    return h


# ---------------------------------------------------------------- A. the run
def section_run(rep, run, log_path):
    rep.say("A. the run and its files")
    cfg = json.loads((run / "config.json").read_text())
    rep.equal("config.json: SHA-256 of the code against the repository", [(f, sha256(ROOT / f), h) for f, h in cfg["files"].items()])
    c = cfg["config"]
    rep.equal("config.json: the plan of the protocol", [
        ("cases", {n: [t, s, s] for n, _, _, t, s in CASES}, c["CASES"]), ("geometry", {n: [a, b] for n, a, b, _, _ in CASES},
            c["GEOMETRY"]),
        ("devices", DEVICES, c["INSTANCES"]), ("first seed", FIRST_SEED, c["FIRST_SEED"]),
        ("seed of the inputs", INPUT_SEED, c["INPUT_SEED"]),
        ("blocks", DRAW, c["CHUNK"]), ("law up to", LAST, c["K_MAX"]), ("G1", [0.95, 1.05], c["G1_RANGE"]), ("N", N, c["N"]),
        ("q", Q, c["Q"]),
        ("classes of K", [[a, 10 ** 9 if b is None else b] for a, b in CLASSES], c["K_STRATA"])])
    lines = [re.sub(r"^\[[^\]]*\] ?", "", v) for v in log_path.read_text().splitlines()]
    rep.item("log: names the run and ends with 'done'", lines[0].startswith(f"{EXP} run {run.name}") and lines[-1] == "done",
             f"'{lines[0]}', '{lines[-1]}'")
    bad, rows = [], 0
    for name in TABLES:
        at, table = lines.index(name) + 1, read_csv(run / f"{name}.csv")
        for r in [dict(zip(table[0], table[0]))] + table:
            rows += 1
            if lines[at].split() != " ".join(r.values()).split():
                bad.append(f"{name} row {at - lines.index(name) - 1}")
            at += 1
    rep.item("log: its tables equal the csv files", not bad,
             f"{rows} lines, {len(bad)} differ" + ("; " + "; ".join(bad[:6]) if bad else ""))
    return lines


TABLES = ["by_events", "by_time", "total"]
KEYS = {"by_events": ["case", "reference", "K"], "by_time": ["case", "reference", "time_t0"], "total": ["case", "reference"]}


# ---------------------------------------------------------------- B to D. devices, law and records
def section_devices(rep, h, records):
    rep.say("B. rebuilt devices")
    for c, (name, _, _, times, size) in enumerate(CASES):
        mine, bad = [r for r in h["devices"] if r["case"] == c], []
        for r in mine:
            at = r["device"], r["place"]
            bad += [f"device {at[0]} at {times[at[1]]}: {k}" for k in ("events", "lines", "wrong", "missed")
                    if not np.array_equal(records[f"{c}_{k}"][at], r[k])]
        rep.item(f"{name}: devices {', '.join(map(str, SAMPLE[c]))} at {len(times)} times, {size} transforms in each set, equal the "
                 f"records",
                 not bad and len(mine) == len(times) * len(SAMPLE[c]), f"{sum(r['events'][1] for r in mine)} events and "
                 f"{sum(r['wrong'].sum() for r in mine)} wrong outputs in the second set, {sum(r['missed'][:, 0].sum() for r in mine)} and "
                 f"{sum(r['missed'][:, 1].sum() for r in mine)} misses of s_0 and s_128" + ("; " + "; ".join(bad[:6]) if bad else ""))
    rep.say("C. the law of the lines")
    for key, name in (("law", "the first set"), ("law_same_inputs", "the second set")):
        worst, total = 0.0, 0.0
        for r in h["devices"]:
            theirs = records[f"{r['case']}_{key}"][r["device"], r["place"]]
            worst, total = max(worst, float((np.abs(theirs - r[key]) / np.maximum(r[key], 1e-3)).max())), total + r[key].sum()
        rep.item(f"expected misses with the chances of {name}, s_0 and s_128, every class of K", worst < 1e-7,
                 f"{len(h['devices'])} devices and times, {total:.1f} misses, largest relative difference {worst:.0e}")


def section_records(rep, records):
    rep.say("D. the records and the tables")
    bad = []
    for c, (name, _, _, times, size) in enumerate(CASES):
        z = {k: records[f"{c}_{k}"] for k in ("wrong", "missed", "law", "law_same_inputs", "events", "lines")}
        tests = {"shapes": z["missed"].shape == (DEVICES, len(times), len(CLASSES), 2),
                 "wrong outputs": (z["wrong"].sum(axis=2) <= size).all(),
                 "misses within the wrong outputs": (z["missed"] <= z["wrong"][..., None]).all(),
                 "one event": not z["missed"][:, :, 0].any(),
                 "expected within the wrong outputs": (z["law"] <= z["wrong"][..., None]).all(), "beyond 149": not z["law"][:, :, -1].any(),
                 "events": (z["events"] >= z["wrong"].sum(axis=2)[..., None] * 0).all()
                 and (z["events"][:, :, 1] >= z["wrong"].sum(axis=2)).all()}
        bad += [f"{name}: {k}" for k, ok in tests.items() if not ok]
    rep.item("shapes, misses and expected misses within the wrong outputs, none with one event, no law beyond 149 events", not bad,
             "; ".join(bad) or f"{len(CASES)} cases")


# ---------------------------------------------------------------- tables from the records
def rate(top, bottom):
    return [float(v) for v in ratio_bootstrap(top, bottom)]


def columns(wrong, missed, law, same, references=1):
    """The columns that the three tables share, from sums by device; `references` that count the same outputs."""
    n, m = int(wrong.sum()), int(missed.sum())
    out = dict(wrong_outputs=n, missed=m, times_q=Q * m / (n * references))
    out["exact_lo"], out["exact_hi"] = (Q * v for v in exact_interval(m, n * references))
    out.update(law_times_q=float(Q * law.sum() / (n * references)), predicted=float(law.sum()))
    ratio = rate(missed, law) if law.sum() > 0 else [None] * 3
    return dict(out, count_over_law=ratio[0], lo=ratio[1], hi=ratio[2],
                count_over_law_of_the_same_inputs=float(m / same.sum()) if same.sum() > 0 else None)


def tables(records):
    by_events, by_time, total = [], [], []
    for c, (name, _, _, times, size) in enumerate(CASES):
        z = {k: records[f"{c}_{k}"] for k in ("wrong", "missed", "law", "law_same_inputs", "events", "lines")}
        parts = [z[k][:, :, :-1] for k in ("missed", "law", "law_same_inputs")]        # up to 149 events
        wrong = z["wrong"][:, :, :-1]
        for i, r in enumerate(REFERENCES):
            for k, (a, b) in enumerate(CLASSES[:-1]):
                if wrong[:, :, k].any():
                    by_events.append(dict(case=name, reference=f"s{r}", K=before.class_name(a, b),
                                          **columns(wrong[:, :, k].sum(axis=1), *(v[:, :, k, i].sum(axis=1) for v in parts))))
            for j, t in enumerate(times):
                by_time.append(dict(case=name, reference=f"s{r}", time_t0=t,
                                    events_per_transform=float(z["events"][:, j, 1].sum() / (DEVICES * size)),
                                    lines_with_events=float(z["lines"][:, j, 1].mean()),
                                    **columns(wrong[:, j].sum(axis=1), *(v[:, j, :, i].sum(axis=1) for v in parts))))
            total.append(dict(case=name, reference=f"s{r}",
                              **columns(wrong.sum(axis=(1, 2)), *(v[..., i].sum(axis=(1, 2)) for v in parts))))
        total.append(dict(case=name, reference="both", **columns(wrong.sum(axis=(1, 2)), *(v.sum(axis=(1, 2, 3)) for v in parts), 2)))
    return dict(by_events=by_events, by_time=by_time, total=total)


# ---------------------------------------------------------------- E. the gate
def section_gate(rep, run, lines, T):
    rep.say("E. the gate")
    both = [r for r in T["total"] if r["reference"] == "both"]
    ok = all(0.95 <= r["count_over_law"] <= 1.05 for r in both)
    in_config = json.loads((run / "config.json").read_text())["gates"]
    in_log = [v for v in lines if re.match(r"G\d", v)]
    rep.item("G1: holds for my values, true in config.json and PASS in the log, and there is no other gate", ok
             and list(in_config.values()) == [True]
             and len(in_log) == 1 and in_log[0].startswith("G1") and in_log[0].endswith(": PASS"),
             "count over prediction, both references, "
             + " and ".join(f"{r['count_over_law']:.4f} ({r['lo']:.4f} to {r['hi']:.4f})" for r in both))
    return ok


# ---------------------------------------------------------------- F. the text
def tables_of_the_record(T):
    """For the three tables of the Record: the first words of the header, the number of columns that name a row, and the rows."""
    short = ["4-bit, 8-bit", "2-bit, 1-bit"]
    first = {(r["case"], {"s0": "s_0", "s128": "s_128"}.get(r["reference"], "both")): [
        [r["wrong_outputs"]], [r["missed"]], [r["predicted"]], [r["count_over_law"], r["lo"], r["hi"]],
        [r["count_over_law_of_the_same_inputs"]]] for r in T["total"]}
    second, third = {}, {}
    for r in T["by_events"]:
        if r["K"] != "1" and any(v["missed"] >= 50 for v in T["by_events"] if v["K"] == r["K"]):
            cells = second.setdefault((r["K"],), [[] for _ in range(4)])
            if r["missed"] >= 50:
                at = 2 * [c[0] for c in CASES].index(r["case"]) + ["s0", "s128"].index(r["reference"])
                cells[at] = [r["times_q"], r["count_over_law"], r["lo"], r["hi"]]
    for r in T["by_time"]:
        name = f"{r['time_t0']:g} ({short[[c[0] for c in CASES].index(r['case'])]})"
        row = third.setdefault((name,), [[r["events_per_transform"]]])
        row.append([r["count_over_law"], r["lo"], r["hi"]])
    return [(("geometry", "reference", "wrong outputs"), 2, first), (("K", "4-bit, 8-bit, s_0", "4-bit, 8-bit, s_128"), 1, second),
            (("time, t0", "events per transform", "s_0: counted over predicted"), 1, third)]


def section_text(rep, protocol, sentences, T):
    """R4: tables of the Record cell by cell, sentences from my values, and nothing left over in the Record."""
    rep.say("F. the text (R4)")
    plan, record = protocol.split("## Record", 1)
    known, found = tables_of_the_record(T), record_tables(record)
    rep.item("the Record has its three tables", [t[0][:3] for t in found] == [list(k[0]) for k in known], f"{len(found)} found")
    for (header, rows), (_, names, mine) in zip(found, known):
        bad, cells = [], 0
        if [tuple(r[:names]) for r in rows] != list(mine):
            bad.append(f"rows {[r[:names] for r in rows]}")
        for row in rows:
            for text, values in zip(row[names:], mine.get(tuple(row[:names]), [])):
                cells += 1
                bad += [f"row {' '.join(row[:names])}: {v}" for v in faults(re.findall(before.NUM, text), values)]
        rep.item(f"table of the Record '{' | '.join(header[:3])} ...'", rows and not bad and cells == (len(header) - names) * len(rows),
                 f"{len(rows)} rows, {cells} cells, {len(bad)} differ" + ("; " + "; ".join(bad[:6]) if bad else ""))

    def mask(text):
        return re.sub(before.MASKED, lambda m: "#" * len(m.group(0)), joined(text))
    texts = {"plan": joined(plan), "Record": joined("\n".join(v for v in record.splitlines() if not v.strip().startswith("|")))}
    prose = {k: mask(v) for k, v in texts.items()}
    left = np.ones(len(prose["Record"]), bool)
    for part, name, template, values, holds, why in sentences:
        template, plain = mask(template), texts[part]
        m = re.search(re.escape(template).replace(r"\{\}", f"({before.NUM})"), prose[part])
        if not m:
            at = next((prose[part].find(template[:n]) for n in (60, 40, 25, 12) if template[:n] in prose[part]
                       and "{" not in template[:n]), -1)
            rep.item(f"{part}, {name}", False, "the sentence is not there as I state it" + (f"; my values: {why}" if why else "")
                     + (f"; it reads '{plain[at:at + 240]} ...'" if at >= 0 else ""))
            continue
        if part == "Record":
            left[m.start():m.end()] = False
        bad = faults(m.groups(), values)
        if not holds:
            bad.append("the statement does not hold for my values" + (f": {why}" if why else ""))
        shown = " (" + ", ".join(m.groups()) + ")" if values else ""
        rep.item(f"{part}, {name}", not bad, f"{len(values)} numbers{shown}" + ("; " + "; ".join(bad) if bad else ""))
    for m in re.finditer(r"`[^`]*`", prose["Record"]):             # names of files; the run names are in the first sentence
        left[m.start():m.end()] = False
    rest = [texts["Record"][max(0, m.start() - 40):m.end() + 15] for m in re.finditer(before.NUM, prose["Record"])
            if left[m.start():m.end()].any()]
    rep.item("Record: every other number traces to a table, the records or the log", not rest,
             f"{len(rest)} left" + (": '" + "' | '".join(rest[:20]) + "'" if rest else ""))
    if "R3 and R4" in texts["Record"]:
        rep.item("Record: it says that R3 and R4 PASS on every item, which every item above supports", not rep.failed,
                 f"{rep.passed} PASS, {len(rep.failed)} FAIL before this one")


def statements(run, log, T, h, records, gate):
    """Every sentence with a number that I check, in its order: where it stands, a label, the text with {} for every number
    that I compute, my values for them, whether what it says besides holds, and the numbers behind that."""
    wide, paper = (c[0] for c in CASES)
    total = {(r["case"], r["reference"]): r for r in T["total"]}
    events = {(r["case"], r["reference"], r["K"]): r for r in T["by_events"]}
    out = []

    def say(part, name, text, *values, holds=True, why=""):
        out.append((part, name, text, list(values), bool(holds), why))

    def ratio(r):
        return [r["count_over_law"], r["lo"], r["hi"]]

    def contains(r):
        return r["lo"] <= 1 <= r["hi"]
    e66 = next(r for r in read_csv(sorted((ROOT / "results" / "E6.6").glob("2*"))[-1] / "by_count.csv") if r["K"] == "2")
    independent, uniform = float(e66["over_decisions"]), float(e66["law_uniform_mass"]) / float(e66["share"])

    # the plan
    say("plan", "what is known of the second case", "In the second case about {} of the count is known to come from the closed form with "
        "equal chances and {} (1/{}) from the law of independent decisions of E6.6 at K = 2", uniform, 1 / independent, independent)
    short = []
    for devices in h["short"]:
        m, law = (np.array([sum(r[k][:-1].sum() for r in d) for d in devices]) for k in ("missed", "law"))
        short.append((rate(m, law), int(m.sum())))
    say("plan", "the short run, as the first block of both sets of four devices", "A short run with 4 devices and {} transforms in each "
        "set: {} ({} to {}) in the first case, {} ({} to {}) in the second, where {} misses were counted.", DRAW, *short[0][0],
        *short[1][0], short[1][1])

    # the run
    clock = re.findall(r"^\[\S+ (\d\d:\d\d):\d\d JST\]", log, re.M)
    beyond = records["0_wrong"][:, :, -1].sum(), records["0_missed"][:, :, -1].sum(axis=(0, 1))
    a, b = total[wide, "both"], total[paper, "both"]
    say("Record", "the run", f"Run `{run.name}` ({clock[0]} to {clock[-1]} JST): tables in `results/{EXP}/{run.name}/`, log "
        f"`logs/{EXP}/{EXP}_{run.name}.log`. G1 PASS in both cases; it compares the ratio itself with 0.95 to 1.05, and in the second "
        f"case the "
        "interval of the ratio, {} to {}, reaches beyond the upper limit. {} wrong outputs of the first case have more than 149 events "
        "and are not compared; s_0 misses {} of them and s_128 one (`records/counts.npz`).", b["lo"], b["hi"], int(beyond[0]),
        int(beyond[1][0]),
        holds=gate and b["hi"] > 1.05 and beyond[1][1] == 1 and not records["1_wrong"][:, :, -1].any())
    say("Record", "other inputs", "At a given number of events the law of the lines predicts the misses of inputs that it has not seen "
        "(`total.csv`; over all times and K up to 149; how many transforms have each number of events is taken from the inputs of the "
        "misses):",
        holds=contains(a))
    m, law = (records[k][:, :, :-1].sum(axis=(1, 2)) for k in ("0_missed", "0_law"))                   # device by reference
    single = m.sum(axis=1) / law.sum(axis=1)
    expected = law * m.sum(axis=0) / law.sum(axis=0)
    spread = np.sqrt(((m - expected) ** 2 / expected).sum(axis=0) / (DEVICES - 1))
    say("Record", "the first case", "For 4-bit cells with 8-bit digits the prediction is right over the 64 devices to the error of the "
        "count: {} ({} to {}) over {} misses, and s_128, which E19.2 did not try the law on, is as well predicted as s_0. For a single "
        "device the ratio is {} to {}; the spread over the devices is {} times for s_0 and {} times for s_128 what the counts alone "
        "would give (`records/counts.npz`), and how much of this comes from the sampling of the chances in the first set is not "
        "separated. The chances of the same inputs give {}, no better, so the agreement of E19.2 did not come from using them twice.",
        *ratio(a), a["missed"], float(single.min()), float(single.max()),
        *map(float, spread), a["count_over_law_of_the_same_inputs"], holds=all(contains(total[wide, r]) for r in ("s0", "s128")))
    two = [events[paper, r, "2"] for r in ("s0", "s128")]
    say("Record", "the second case", "For the 2-bit cells and 1-bit digits of the paper the prediction is {} % too low: {} ({} to {}). "
        "This is the size of the difference that E6.6 has at K = 2 between the count and independent decisions, {}. The law takes the "
        "lines as independent; that the lines of a digit see the same input bits is the likely reason, but it is not separated here (in "
        "the first case E19.2 gave every line inputs of its own and found no difference). The closed form with equal values is much "
        "further off: at K = 2 it gives {}/q for every array of this geometry, against the {}/q and {}/q counted here.",
        100 * (1 - 1 / b["count_over_law"]), *ratio(b), independent, Q * h["closed"][1],
        *(r["times_q"] for r in two), holds=not contains(b))
    inside = {k: contains(r) for k, r in events.items() if r["missed"] >= 50}
    say("Record", "the table by the number of events", "By the number of events (`by_events.csv`; the misses in 1/q and counted over "
        "predicted, where 50 or more are counted):")
    say("Record", "by the number of events", "In the first case the interval of every class contains 1 for both references; in the "
        "second it excludes 1 at K = 2 for both and at 3 to 5 for s_128 ({} to {}).", *ratio(events[paper, "s128", "3-5"])[1:],
        holds=[k for k, ok in inside.items() if not ok]
        == [(paper, "s0", "2"), (paper, "s128", "2"), (paper, "s128", "3-5")])
    off = [(r["case"], r["reference"], r["time_t0"]) for r in T["by_time"] if not contains(r)]
    say("Record", "by time", "One of the twelve intervals of the first case excludes 1, s_128 at 1.007 t0; in the second case the law is "
        "low at 40 and 63 t0, and at 100 t0 the interval contains 1.", holds=off == [(wide, "s128", 1.007),
            *((paper, r, t) for r in ("s0", "s128") for t in (40, 63))]
        and sum(r["case"] == wide for r in T["by_time"]) == 12)
    say("Record", "what this says", "What this says: the law of the lines may be used as a prediction for other inputs of the same "
        "device at the same time, not for another device. It needs no quantity fitted to the misses, only how often each line gives each "
        "wrong value and how many transforms have each number of events; here the first was counted in {} or {} transforms with known "
        "inputs and the exact value of every conversion, and the second was taken from the inputs of the misses. Over all K up to 149 "
        "and the 64 devices it is right within 1 % for the cells of 4 bits and digits of 8 of E19.2 and about {} % low for the geometry "
        "of the paper; by class of K the intervals are wider.",
        *(c[4] for c in CASES), 100 * (1 - 1 / b["count_over_law"]),
        holds=all(abs(total[wide, r]["count_over_law"] - 1) < 0.01 for r in ("s0", "s128", "both"))
        and abs(a["lo"] - 1) < 0.01 > abs(a["hi"] - 1))
    values, own = ([float(np.mean([r[k][1] for r in h["devices"] if (r["case"], r["place"]) == (0, 5)])) for k in ("lines", "different")])
    say("plan", "the column of the lines",
        "`lines_with_events` in `by_time.csv` counts a line once for each of its values, as the law does",
        holds=values > own, why=f"in my devices at 1.012 t0 {values:.0f} lines and values, {own:.0f} lines")
    return out


# ---------------------------------------------------------------- errors planted in copies
def selftest(folder, run, log_path, h, records):
    """Every planted error is made in a fresh copy of the run, its log, the protocol or the records, and has to make items
    fail that pass without it."""
    rep = Report()
    rep.say(f"{EXP} self-test of the independent check, copies of {run.name}")

    def results(name, change=None, spoil=None):
        base = folder / name
        shutil.rmtree(base, ignore_errors=True)
        copy = base / run.name
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns("partial", "records"))
        log, protocol, changed = base / log_path.name, base / "protocol.md", records
        shutil.copy(log_path, log)
        shutil.copy(ROOT / PROTOCOL, protocol)
        if spoil:
            changed = {k: v.copy() for k, v in records.items()}
            spoil(changed)
        if change:
            change(copy, log, protocol)
        q = Report(quiet=True)
        compare(q, copy, log, protocol, h, changed)
        return q
    clean = results("unchanged")
    at_first = {v for v in clean.lines if v.startswith("FAIL")}
    rep.item("the unchanged copy: items that fail also in the run itself, not counted below", True,
             f"{clean.passed} PASS, {len(clean.failed)} FAIL {clean.failed or ''}".strip())

    def planted(name, text, **how):
        q = results(name, **how)
        found = [v[6:] for v in q.lines if v.startswith("FAIL") and v not in at_first and "every item above supports" not in v]
        rep.item(f"planted: {text}", found, f"{len(found)} items fail: " + " | ".join(v[:110] for v in found[:4])
                 + (" | ..." if len(found) > 4 else "") if found else "not caught")
    device = SAMPLE[1][1]

    def exchange(z):
        z["0_missed"][SAMPLE[0][2], 1] = z["0_missed"][SAMPLE[0][2], 1][:, ::-1]
    planted("a_sets", "the law with the chances of the same inputs in place of the other ones, one device",
            spoil=lambda z: z["1_law"].__setitem__(
        device, z["1_law_same_inputs"][device]))
    planted("b_references", "the misses of s_0 and s_128 of one device and time exchanged", spoil=exchange)
    planted("c_law", "the expected misses of one device a thousandth too high", spoil=lambda z: z["1_law"].__setitem__(
        (device, 1), 1.001 * z["1_law"][device, 1]))
    planted("d_cell", "one miss more in by_events.csv", change=lambda c, *_: before.edit_cell(
        c / "by_events.csv", {"case": CASES[0][0], "reference": "s128", "K": "15-19"}, "missed", "1517"))
    planted("e_interval", "the interval of s_128 in the row of s_0 in total.csv", change=lambda c, *_: before.edit_cell(
        c / "total.csv", {"case": CASES[1][0], "reference": "s0"}, "lo", "1.0308"))
    planted("f_gate", "G1 false in config.json", change=lambda c, *_: before.edit(
        c / "config.json", '"G1_the_law_predicts_the_count": true', '"G1_the_law_predicts_the_count": false'))
    planted("g_log", "one cell of a table of the log changed", change=lambda c, log, p: before.edit(log, " 87396 ", " 87369 "))
    planted("h_sentence", "two digits of a number of the Record exchanged", change=lambda c, log,
            p: before.edit(p, "over 182 671 misses", "over 182 617 misses"))
    planted("i_table", "a cell of a table of the Record changed", change=lambda c, log,
            p: before.edit(p, "0.988 (0.897 to 1.079)", "0.988 (0.879 to 1.079)"))
    planted("j_origin", "a sentence with a number of no origin added to the Record", change=lambda c, log, p: p.write_text(
        p.read_text() + "\n- The largest ratio over the devices is 7.31.\n"))
    rep.total()
    return 0 if not rep.failed else 1


# ---------------------------------------------------------------- main
def compare(rep, run, log_path, protocol, h, records):
    lines = section_run(rep, run, log_path)
    section_devices(rep, h, records)
    section_records(rep, records)
    T = tables(records)
    for name in TABLES:
        compare_table(rep, name, T[name], read_csv(run / f"{name}.csv"), KEYS[name])
    gate = section_gate(rep, run, lines, T)
    section_text(rep, protocol.read_text(), statements(run, log_path.read_text(), T, h, records, gate), T)


def main():
    ap = argparse.ArgumentParser(description="Independent check of E19.3 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E19.3/<run>")
    ap.add_argument("--cache", help="directory for my rebuilt devices")
    ap.add_argument("--selftest", metavar="DIR", help="plant errors in copies under DIR; nothing is written into the run")
    args = ap.parse_args()
    run = Path(args.run).resolve()
    log_path = ROOT / "logs" / EXP / f"{EXP}_{run.name}.log"
    with np.load(run / "records" / "counts.npz") as z:
        records = {k: z[k] for k in z.files}
    h = heavy(args.cache)
    if args.selftest:
        return selftest(Path(args.selftest), run, log_path, h, records)
    rep = Report()
    rep.say(f"{EXP} independent check of {run.name}")
    compare(rep, run, log_path, ROOT / PROTOCOL, h, records)
    rep.total()
    (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n", encoding="utf-8")
    return 0 if not rep.failed else 1


if __name__ == "__main__":
    sys.exit(main())
