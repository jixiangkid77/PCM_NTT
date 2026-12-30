#!/usr/bin/env python3
"""Independent check of E25.4 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E25.4, with those of E25 for the devices, of E25.2 for the geometries, their
inputs and the counts with the noise kept, and of E25.3 for the noise that is new at every conversion. The report, the
exact intervals, the normal distribution and the fit of a line are those of my check of E25.3, which I import. From
src/pcm_ntt I import the fits of the devices and the bootstrap over the instances (deterministic), from E25
`calibration`, the means of the population, and `deviations`, only to compare my cells with it. The cells of
several bits, the conversions with their noise, both laws and all counts are mine. Run it from the top of the
repository:

    python3 -B experiments/E25.4/independent/e25_4_check.py --run results/E25.4/<run>

It writes <run>/independent_check.txt: one line per item, PASS or FAIL with the numbers, and the total.
`--selftest DIR` plants errors in copies under DIR and shows that the items catch them; it writes nothing
into the run. `--cache DIR` keeps my rebuilt instances for a second start.

What I check:
 A. the run: the plan in the configuration against the protocol, the hashes of the code, the log and its tables
    against the csv files;
 B. the cells of one or two instances of each of the 192 cases: with the read noise of E25 put back they are those
    of E25 for both calibrations, and so is the generator before the inputs;
 C. the same instances at all five times with the noise of the run: a normal number for each line and input, in
    blocks of 512 inputs, digit by digit. Transforms and zero sums by the number of events, events, events of
    more than one level, wrong outputs and misses have to equal the records;
 D. noise of my own, from other seeds, in the combinations of geometry and rows with many transforms with two
    events: counts against the records of the same instances, the events against their expectation for these
    cells and inputs, and the pairs of events that lie in one line;
 E. the laws. Closed form: one draw after the other. Independent decisions: every decision moves the weights of
    (number of events, residue) by its values, one decision after the other, without a character; once with the
    chances over the drawn inputs of the run, and once over all patterns of the inputs, which has no draw. For
    two events on 4 rows also a law that is not in the run: the lines of a digit see the same input values;
 F. the records: counts that must agree with each other, and the counts of E25.2;
 G. every column of every table from the records;
 H. the gates R0 and G1;
 I. the text: the short run, the tables of the Record cell by cell, every sentence with a number rebuilt from my
    values, no number left over, and that the experiments it cites have a Record.
"""
import argparse
import json
import math
import os
import pickle
import re
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "experiments" / "E25"), str(ROOT / "experiments" / "E25.3" / "independent")]

import e25_3_check as before  # noqa: E402
from e25_3_check import (Report, compare_table, edit, edit_cell, exact_interval, faults, fitted, joined, label,  # noqa: E402
                         normal_below, rate, read_csv, record_tables, sha256)
from pcm_ntt.devices import MODELS  # noqa: E402

# the exact intervals have up to 10.3 million trials
before._log_factorial = np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, 11_000_001)))])

EXP = "E25.4"
PROTOCOL = "experiments/E25.4/E25_4_protocol.md"
E25_2_RUN = "20261229_2230"
Q, N, OMEGA, BITS = 7681, 256, 5685, 13
WIDTHS, DIGITS, DEVICES, ROWS = [1, 2, 3, 4], [1, 2, 4, 8], ["hermes1", "hermes2", "pcmlike"], [4, 8]
CALIBRATIONS, TIMES = ["population", "per line"], before.TIMES
CASES = [(c, d, m, n, i) for c in WIDTHS for d in DIGITS for m in DEVICES for n in ROWS for i in range(2)]
SEED, NOISE_SEED, INSTANCES, INPUTS, BLOCK, KM, LAW_TO = 2500, 2540, 64, 2048, 512, 16, 50
CLASSES = [(2, 2), (3, 3), (4, 8), (9, 16), (2, None)]
LEAST_CHANCE, LEAST_COUNT, ENOUGH = 1e-9, 20, 2000
MANY = [(1, 1, 4), (1, 2, 4), (2, 1, 4), (2, 2, 4), (1, 1, 8), (1, 2, 8), (2, 1, 8)]      # cells, digits, rows of section D
ON_FOUR = [g for g in MANY if g[2] == 4]                            # those with the law with common input values
MY_SEED, MINE = 25401, 8                                            # my own noise: seed and instances of every case
TABLES = ["cases", "zero_sums"]


def number_of(width):
    """Slices of cells, or digits, of this width that hold a residue."""
    return -(-BITS // width)


def key_of(case):
    return "_".join(map(str, case)) + "__"


# ---------------------------------------------------------------- B. cells
class Cells:
    """One instance: for every time the deviations in levels without read noise, the variances of the noise at an input
    of 1, and the deviations with the noise of E25; and the generator as it stands before the inputs."""

    def __init__(self, case, k, ends):
        self.c, self.d, device, self.rows, how = case
        m, top, slices = MODELS[device], (1 << self.c) - 1, number_of(self.c)
        F = np.array([[pow(OMEGA, N // self.rows * a * b, Q) for b in range(self.rows)] for a in range(self.rows)])
        self.level = np.concatenate([F >> self.c * s & top for s in range(slices)])
        u, self.rng = self.level / top, np.random.default_rng([SEED, DEVICES.index(device), self.c, self.rows, 1, k])
        draws = np.array([[self.rng.standard_normal((self.rows, self.rows)) for _ in range(3)] for _ in range(slices)])
        xi, zeta, eta = (draws[:, i].reshape(-1, self.rows) for i in range(3))
        programmed = np.maximum(u + m.sigma_prog(u) * xi, 0)
        mean, spread = m.nu_params(u)
        self.D, self.V, self.kept = [], [], []
        for t, (lowest, highest) in zip(TIMES.values(), ends):
            age = (t + m.t0_s) / m.t0_s
            G = programmed * age ** -np.abs(mean + spread * zeta)
            sigma = G * m.q_read(programmed) * math.sqrt(math.log((t + m.t0_s + m.t_read_s) / (2 * m.t_read_s)))
            a, b = fitted(u, G, lowest, highest, how)
            self.D.append(((G - a) / b - u) * top)
            self.V.append((sigma / b * top) ** 2)
            noisy = np.maximum(G + sigma * eta, 0)
            a, b = fitted(u, noisy, lowest, highest, how)
            self.kept.append(((noisy - a) / b - u) * top)

    def inputs(self):
        """The inputs of one time, in the blocks of E25; the times follow each other."""
        return np.concatenate([self.rng.integers(0, Q, (self.rows, BLOCK)) for _ in range(INPUTS // BLOCK)], axis=1)

    def digit(self, x, t):
        return (x >> self.d * t & (1 << self.d) - 1).astype(float)


# ---------------------------------------------------------------- C and D. transforms
def transforms(cells, j, x, rng, pairs=False):
    """Counts of the transforms of x at time j, every conversion with a normal error of its own: D x plus a draw with the
    variance V x^2, one number for each line and input, block by block and digit by digit."""
    rows, lines, digits = cells.rows, len(cells.level), number_of(cells.d)
    K, e, several, found = np.zeros(INPUTS, dtype=np.int64), np.zeros((rows, INPUTS), dtype=np.int64), 0, []
    for start in range(0, INPUTS, BLOCK):
        at = slice(start, start + BLOCK)
        for t in range(digits):
            v = cells.digit(x[:, at], t)
            R = cells.D[j] @ v + np.sqrt(cells.V[j] @ (v * v)) * rng.standard_normal((lines, BLOCK))
            L = np.where(np.abs(R) > 0.5, np.rint(R), 0).astype(np.int64)
            K[at] += np.count_nonzero(L, axis=0)
            several += np.count_nonzero(np.abs(L) > 1)
            for s in range(lines // rows):
                e[:, at] += L[s * rows:(s + 1) * rows] * pow(2, cells.c * s + cells.d * t, Q)
            if pairs:
                line, b = np.nonzero(L)
                found.append(np.stack([b + start, line, np.full(len(line), t)]))
    e %= Q
    place, zero, wrong = np.minimum(K, KM + 1), e.sum(axis=0) % Q == 0, e.any(axis=0)
    out = dict(n=np.bincount(place, minlength=KM + 2), zeros=np.bincount(place[zero], minlength=KM + 2), K=int(K.sum()),
               several=int(several), wrong=int(wrong.sum()), misses=int((zero & wrong).sum()))
    if pairs:
        b, line, _ = np.concatenate(found, axis=1)
        two = np.flatnonzero(K[b] == 2)
        first, second = two[np.argsort(b[two], kind="stable")].reshape(-1, 2).T
        out["one_line"] = int((line[first] == line[second]).sum())
    return out


def chances(D, V, x, weight=None):
    """P(a line is wrong by l levels) over the inputs x (inputs by patterns), l = -2, -1, 1, 2; the last level of each sign
    takes all beyond it. weight: probability of each pattern, or None for drawn ones."""
    mean, sd = D @ x, np.sqrt(V @ (x * x))
    sd = np.where(sd > 0, sd, 1e-12)
    out = {}
    for sign in (1, -1):
        one, two = (normal_below((sign * mean - c) / sd) for c in (0.5, 1.5))
        for level, p in ((sign, one - two), (2 * sign, two)):
            out[level] = p.mean(axis=1) if weight is None else p @ weight
    return out


def expected_events(cells, j, x):
    """Mean and variance of the number of events for these cells and inputs, over the noise alone."""
    mean = var = 0.0
    for t in range(number_of(cells.d)):
        v = cells.digit(x, t)
        m, sd = cells.D[j] @ v, np.sqrt(cells.V[j] @ (v * v))
        sd = np.where(sd > 0, sd, 1e-12)
        p = normal_below((m - 0.5) / sd) + normal_below((-m - 0.5) / sd)
        mean, var = mean + float(p.sum()), var + float((p * (1 - p)).sum())
    return mean, var


# ---------------------------------------------------------------- E. laws
def law_of_decisions(by_digit, c, d, rows):
    """P(sum = 0 | K), K = 0 to 16: J[k, r] is the probability of k events with the sum r. Every line at every digit is one
    decision, right or wrong by -2, -1, 1 or 2 levels with its own chances, and moves J by its values."""
    J = np.zeros((KM + 1, Q))
    J[0, 0] = 1.0
    for t, chance in enumerate(by_digit):
        for line in range(number_of(c) * rows):
            p = {level: v[line] for level, v in chance.items() if v[line] >= LEAST_CHANCE}
            if not p:
                continue
            new, weight = J * (1 - sum(p.values())), pow(2, c * (line // rows) + d * t, Q)
            for level, chance_of_it in p.items():
                r = level * weight % Q
                new[1:, r:] += chance_of_it * J[:-1, :Q - r]
                if r:
                    new[1:, :r] += chance_of_it * J[:-1, Q - r:]
            J = new
    every = J.sum(axis=1)
    return np.divide(J[:, 0], every, out=np.zeros(KM + 1), where=every > 0)


def drawn_chances(cells, j, seed):
    x = np.random.default_rng(seed).integers(0, Q, (cells.rows, INPUTS))
    return [chances(cells.D[j], cells.V[j], cells.digit(x, t)) for t in range(number_of(cells.d))]


def exact_chances(cells, j):
    """The same over all patterns of a digit, each with its probability for uniform inputs."""
    top = 1 << cells.d
    values = np.arange(top ** cells.rows)[None] // top ** np.arange(cells.rows)[:, None] % top
    out = []
    for t in range(number_of(cells.d)):
        share = np.bincount(np.arange(Q) >> cells.d * t & top - 1, minlength=top) / Q
        out.append(chances(cells.D[j], cells.V[j], values.astype(float), np.prod(share[values], axis=0)))
    return out


def two_with_common_inputs(cells, j):
    """P(sum = 0 | two events) when the lines of a digit see the same input values: over all patterns of a digit, the two
    events are either two lines of one digit, wrong for the same pattern, or decisions of two digits, which are
    independent of each other. All other decisions are right."""
    c, d, rows, top = cells.c, cells.d, cells.rows, 1 << cells.d
    values = np.arange(top ** rows)[None] // top ** np.arange(rows)[:, None] % top
    x, one_pattern = values.astype(float), {}
    mean, sd = cells.D[j] @ x, np.sqrt(cells.V[j] @ (x * x))
    sd = np.where(sd > 0, sd, 1e-12)
    for sign in (1, -1):
        one, two = (normal_below((sign * mean - a) / sd) for a in (0.5, 1.5))
        one_pattern[sign], one_pattern[2 * sign] = one - two, two
    right = np.maximum(1 - sum(one_pattern.values()), 1e-12)
    quiet, lines = np.prod(right, axis=0), np.tile(np.arange(len(mean)), 4)
    odds = np.concatenate([p / right for p in one_pattern.values()])                       # line and level by pattern
    value = np.array([level * pow(2, c * (line // rows), Q) % Q for level in one_pattern for line in range(len(mean))])
    use = odds.max(axis=1) > 1e-12
    odds, lines, value = odds[use], lines[use], value[use]
    a, b = np.nonzero(np.triu(((value[:, None] + value[None]) % Q == 0) & (lines[:, None] != lines[None])))
    cancel, by_line = (odds[a] * odds[b]).sum(axis=0), np.zeros((len(mean), odds.shape[1]))
    np.add.at(by_line, lines, odds)
    every = (by_line.sum(axis=0) ** 2 - (by_line ** 2).sum(axis=0)) / 2
    all_pairs = zero = total = 0.0
    before_it = np.zeros(Q)                                        # odds of one event in the digits so far, by residue
    for t in range(number_of(d)):
        share = np.bincount(np.arange(Q) >> d * t & top - 1, minlength=top) / Q
        weight = np.prod(share[values], axis=0) * quiet
        weight = weight / weight.sum()                             # the patterns, given that no decision of this digit is wrong
        single, turned = odds @ weight, value * pow(2, d * t, Q) % Q
        all_pairs += float(every @ weight) + total * float(single.sum())
        zero += float(cancel @ weight) + float(single @ before_it[-turned % Q])
        np.add.at(before_it, turned, single)
        total += float(single.sum())
    return zero / all_pairs


def closed_form(c, d):
    """P(K draws from the equally likely values of one wrong level sum to 0), K = 0 to 16, one draw after the other."""
    values = np.unique([s * pow(2, c * a + d * b, Q) % Q for a in range(number_of(c)) for b in range(number_of(d)) for s in (1, -1)])
    law, out = np.zeros(Q), []
    law[0] = 1.0
    for _ in range(KM + 1):
        out.append(float(law[0]))
        law = sum(np.roll(law, v) for v in values) / len(values)
    return np.array(out)


# ---------------------------------------------------------------- the records and my long computations
def load_records(run):
    with np.load(run / "records" / "cases.npz") as z:
        new = {c: {k: z[key_of(c) + k] for k in ("n", "zeros", "by_uniform", "by_decisions", "K", "wrong", "misses", "with_law", "several")}
               for c in CASES}
    with np.load(ROOT / "results" / "E25.2" / E25_2_RUN / "records" / "cases.npz") as z:
        kept = {c: {k: z[key_of(c) + k][:INSTANCES] for k in ("n", "zeros", "K", "with_law")} for c in CASES}
    return new, kept


def instances_of(case, zeros):
    """The instances of a case that I rebuild: one by the place of the case, and that with the most zero sums at 2 to 16
    events where there are any."""
    first, best = (7 * CASES.index(case) + 3) % INSTANCES, zeros[:, :, 2:KM + 1].sum(axis=(1, 2))
    return list(dict.fromkeys([first] + ([int(np.argmax(best))] if best.any() else [])))


def one_case(case, record, levels):
    """Sections B to E for one case."""
    from E25_config import CALIBRATIONS as CALLED
    from E25_measured_devices import deviations
    c, d, device, rows, how = case
    ends = [(float(v[0]), float(v[-1])) for v in levels]
    tag, out = [DEVICES.index(device), c, rows], dict(case=case, cells=[], rebuilt={}, events=[], mine={}, laws=[])
    for i, k in enumerate(instances_of(case, record["zeros"])):
        cells, other = Cells(case, k, ends), np.random.default_rng([SEED, *tag, 1, k])
        model = SimpleNamespace(slices=[cells.level[s * rows:(s + 1) * rows] for s in range(number_of(c))])
        theirs = deviations(model, device, c, levels, other, CALLED[how], np.random.default_rng(1))
        out["cells"].append((max(float(np.abs(np.concatenate(a) - b).max()) for a, b in zip(theirs, cells.kept)),
                             other.bit_generator.state == cells.rng.bit_generator.state))
        noise = np.random.default_rng([NOISE_SEED, *tag, d, how, k])
        for j in range(len(TIMES)):
            x = cells.inputs()
            out["rebuilt"][k, j] = transforms(cells, j, x, noise)
            out["events"].append((k, j, *expected_events(cells, j, x)))
            if record["with_law"][k, j] and record["n"][k, j, 2:KM + 1].any():
                law = dict(k=k, j=j, drawn=law_of_decisions(drawn_chances(cells, j, [NOISE_SEED, *tag, d, how, k, j]), c, d, rows))
                if d * rows <= 8 and i == 1:
                    law["exact"] = law_of_decisions(exact_chances(cells, j), c, d, rows)
                out["laws"].append(law)
    if (c, d, rows) in MANY:
        for i in range(MINE):
            k = (CASES.index(case) + i * INSTANCES // MINE) % INSTANCES
            cells, noise = Cells(case, k, ends), np.random.default_rng([MY_SEED, CASES.index(case), k])
            for j in range(len(TIMES)):
                x = cells.inputs()
                if record["with_law"][k, j]:
                    out["mine"][k, j] = transforms(cells, j, x, noise, pairs=True)
    return out


def common_inputs(case, record, levels):
    """Zero sums at two events that the law with common input values gives for the counted transforms, by instance."""
    ends, out = [(float(v[0]), float(v[-1])) for v in levels], np.zeros(INSTANCES)
    for k in range(INSTANCES):
        times = [j for j in range(len(TIMES)) if record["with_law"][k, j] and record["n"][k, j, 2]]
        if times:
            cells = Cells(case, k, ends)
            out[k] = sum(record["n"][k, j, 2] * two_with_common_inputs(cells, j) for j in times)
    return out


def heavy(new, cache):
    """My rebuilt instances and laws; with --cache they are read back on a second start."""
    def once(name, work):
        path = Path(cache) / f"{name}.pkl" if cache else None
        if path and path.exists():
            return pickle.loads(path.read_bytes())
        value = work()
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pickle.dumps(value))
        return value

    def means():
        from E25_measured_devices import calibration
        return {(m, c): [np.asarray(v, dtype=float) for v in calibration(m, c)] for m in DEVICES for c in WIDTHS}
    levels = once("levels", means)
    h = dict(cases=[once("case_" + key_of(c).strip("_"), lambda: one_case(c, new[c], levels[c[2], c[0]])) for c in CASES])
    h["common"] = once("common", lambda: {c: common_inputs(c, new[c], levels[c[2], c[0]]) for c in CASES if (c[0], c[1], c[3]) in ON_FOUR})
    h["closed"] = once("closed", lambda: {(c, d): closed_form(c, d) for c in WIDTHS for d in DIGITS})
    return h


# ---------------------------------------------------------------- A. the run
def section_run(rep, run, log_path):
    rep.say("A. the run and its files")
    cfg = json.loads((run / "config.json").read_text())
    rep.equal("config.json: SHA-256 of the code against the repository", [(f, sha256(ROOT / f), h) for f, h in cfg["files"].items()])
    c = cfg["config"]
    rep.equal("config.json: the plan of the protocol", [
        ("cell bits", WIDTHS, c["CELL_BITS"]), ("digit bits", DIGITS, c["DIGIT_BITS"]), ("devices", DEVICES, c["DEVICES"]),
        ("rows", ROWS, c["ROWS"]),
        ("calibrations", [f"two-point, {v}" for v in CALIBRATIONS], c["CALIBRATIONS"]), ("instances", INSTANCES, c["INSTANCES"]),
        ("inputs", INPUTS, c["BATCH"]), ("seed of the cells", SEED, c["SEED"]), ("seed of the noise", NOISE_SEED, c["NOISE_SEED"]),
        ("q", Q, c["Q"]),
        ("largest level", 2, c["LARGEST_LEVEL"]), ("drawn inputs of the law", INPUTS, c["PATTERNS"]),
        ("laws to a mean of", LAW_TO, c["LAW_TO"]),
        ("transforms with 2 to 16 events", LEAST_COUNT, c["SMALLEST_COUNT"]), ("smallest chance", LEAST_CHANCE, c["SMALLEST_CHANCE"]),
        ("transforms with two events", ENOUGH, c["ENOUGH"]), ("classes of K", [list(v) for v in CLASSES], c["CLASSES"])])
    lines = [re.sub(r"^\[[^\]]*\] ?", "", v) for v in log_path.read_text().splitlines()]
    rep.item("log: names the run and ends with 'done'", lines[0] == f"{EXP} run {run.name}" and lines[-1] == "done",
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
    r0 = [v for v in lines if v.startswith("R0 ")]
    rep.item("log: R0, and the counts with the noise kept are those of E25.2", len(r0) == 1 and r0[0].endswith(": equal")
             and any(v.endswith(f"E25.2 run {E25_2_RUN}") for v in lines), "; ".join(r0))


# ---------------------------------------------------------------- B to E. rebuilt instances
def section_rebuilt(rep, h, new):
    rep.say("B. the cells")
    cells = [v for r in h["cases"] for v in r["cells"]]
    rep.item("with the noise put back my cells are those of E25, both calibrations, and the generator stands where E25.2 draws the inputs",
             max(v[0] for v in cells) < 1e-11 and all(v[1] for v in cells), f"{len(cells)} instances of {len(h['cases'])} cases at "
             f"{len(TIMES)} times, largest difference {max(v[0] for v in cells):.0e} of a level")

    rep.say("C. transforms with the noise of the run")
    for rows in ROWS:
        bad, number, events, zero = [], 0, 0, 0
        for r in h["cases"]:
            if r["case"][3] == rows:
                for at, v in r["rebuilt"].items():
                    number, events, zero = number + 1, events + v["K"], zero + int(v["zeros"][2:].sum())
                    bad += [f"{key_of(r['case'])} {at} {k}" for k, x in v.items()
                            if not np.array_equal(np.asarray(x), new[r["case"]][k][at])]
        rep.item(f"{rows} rows: transforms and zero sums by the number of events, events, those of more than one level, wrong outputs "
                 f"and misses "
                 "equal the records", not bad and number > 0, f"{number} instances and times of all 96 cases, {events} events, {zero} "
                 f"zero sums with two events or more, {len(bad)} counts differ" + ("; " + "; ".join(bad[:4]) if bad else ""))

    rep.say("D. the noise itself: expectation, and noise of my own")
    for how, name in enumerate(CALIBRATIONS):
        z = np.array([(new[r["case"]]["K"][k, j] - mean) / math.sqrt(var) for r in h["cases"] if r["case"][4] == how
                      for k, j, mean, var in r["events"] if var > 5])
        rep.item(f"calibration {name}: the events of the records scatter around my expectation for these cells and inputs as they should",
                 abs(z.mean()) < 4 / math.sqrt(len(z)) and abs((z ** 2).mean() - 1) < 4 * math.sqrt(2 / len(z)) and np.abs(z).max() < 5,
                 f"{len(z)} instances and times with a variance above 5: mean of the deviations {z.mean():.3f}, mean square "
                 f"{(z ** 2).mean():.3f}, "
                 f"largest {np.abs(z).max():.1f} standard deviations")
    for g in MANY:
        mine, theirs, number, one_line = [np.zeros(2 * KM + 4) for _ in range(2)] + [0, 0]
        for r in h["cases"]:
            if (*r["case"][:2], r["case"][3]) == g:
                for at, v in r["mine"].items():
                    number, one_line = number + 1, one_line + v["one_line"]
                    mine += np.concatenate([v["n"], v["zeros"]])
                    theirs += np.concatenate([new[r["case"]][k][at] for k in ("n", "zeros")])
        pairs = [(f"{'zero sums' if i else 'transforms'} at {label(a, b)}",
                  *(v[i * (KM + 2) + a:i * (KM + 2) + (KM + 1 if b is None else b) + 1].sum()
                                                                           for v in (mine, theirs)))
                 for i in range(2) for a, b in [(1, 1)] + CLASSES[:4] + [(17, None)]]
        z = {k: (a - b) / math.sqrt(a + b) for k, a, b in pairs if a + b > 0}
        worst = max(z, key=lambda k: abs(z[k]))
        shares = [Q * v[KM + 4] / v[2] for v in (mine, theirs)]
        rep.item(f"{g[0]}-bit cells, {g[1]}-bit digits, {g[2]} rows: my counts agree with those of the same instances within the spread "
                 f"of two counts",
                 abs(z[worst]) < 4 and mine[2] > 100, f"{number} instances and times, {len(z)} counts, largest deviation "
                 f"{abs(z[worst]):.1f} standard deviations ({worst}); at two events {shares[0]:.0f}/q in {mine[2]:.0f} transforms "
                 f"against {shares[1]:.0f}/q in {theirs[2]:.0f}")

    rep.say("E. the laws")
    largest = 0.0
    for case, v in new.items():
        law = np.append(h["closed"][case[:2]], 1 / Q)
        largest = max(largest, float(np.abs(v["by_uniform"] - v["with_law"][..., None] * v["n"] * law)[..., 1:].max()))
    rep.item("closed form, and 1/q beyond 16 events: `by_uniform` of every instance and time of the sixteen geometries", largest < 1e-6,
             f"largest difference {largest:.0e} zero sums")
    worst, number, total, sums = 0.0, 0, 0.0, np.zeros(2)
    for r in h["cases"]:
        for v in r["laws"]:
            rec = new[r["case"]]
            n, theirs = (rec[k][v["k"], v["j"], 2:KM + 1] for k in ("n", "by_decisions"))
            mine = n * v["drawn"][2:]
            some, number, total = mine > 1e-6, number + 1, total + mine.sum()
            if some.any():
                worst = max(worst, float(np.abs(theirs[some] / mine[some] - 1).max()))
            if "exact" in v:
                sums += [theirs.sum(), (n * v["exact"][2:]).sum()]
    rep.item("independent decisions over the drawn inputs of the run: equal to mine at every number of events", worst < 1e-6
             and number > 50,
             f"{number} instances and times, {total:.1f} zero sums at 2 to 16 events, largest relative difference {worst:.0e}")
    rep.item("independent decisions over all patterns of the inputs: the drawn inputs of the run change the sum by less than 2 %",
             abs(sums[0] / sums[1] - 1) < 0.02 and sums[1] > 20,
             f"{sums[0]:.2f} zero sums against {sums[1]:.2f}, a ratio of {sums[0] / sums[1]:.4f}")
    against = common_ratios(h, new)
    rep.item("two events on 4 rows: the law in which the lines of a digit see the same input values gives the count, where independent "
             "decisions give too few", all(v["common"][1] <= 1 <= v["common"][2] for v in against.values())
             and against[1, 2, 4]["decisions"] > 1.3,
             "; ".join(f"{g[0]}, {g[1]} bits {v['zeros']:.0f} zero sums, {v['common'][0]:.3f} ({v['common'][1]:.3f} to "
                       f"{v['common'][2]:.3f}) times this law, {v['decisions']:.3f} times independent decisions" for g,
                       v in against.items()))


def common_ratios(h, new):
    """Counted zero sums at two events over the law with common input values and over independent decisions, by combination."""
    out = {}
    for g in ON_FOUR:
        rows = {}
        for case, law in h["common"].items():
            if (case[0], case[1], case[3]) == g:
                v = new[case]
                counted = [(v[k] * v["with_law"][..., None])[:, :, 2].sum(axis=1) for k in ("zeros", "by_decisions")]
                rows[case[2]] = rows.get(case[2], 0) + np.array([counted[0], law, counted[1]])
        z, common, decisions = np.concatenate(list(rows.values()), axis=1)
        out[g] = dict(zeros=float(z.sum()), common=rate(z, common), decisions=float(z.sum() / decisions.sum()))
    return out


# ---------------------------------------------------------------- F. records
def section_records(rep, new, kept):
    rep.say("F. the records")
    bad, k = [], np.arange(KM + 1)
    for case, v in new.items():
        mean, few = v["K"] / INPUTS, v["n"][..., 2:KM + 1].sum(axis=2)
        least, law = (v["n"][..., :KM + 1] * k).sum(axis=2) + (KM + 1) * v["n"][..., KM + 1], v["with_law"] == 1
        tests = {
            "transforms": (v["n"].sum(axis=2) == INPUTS).all(), "zero sums within the transforms": (v["zeros"] <= v["n"]).all(),
            "without an event": (v["zeros"][..., 0] == v["n"][..., 0]).all(),
            "events": (np.where(v["n"][..., KM + 1] == 0, v["K"] == least, v["K"] >= least)).all(),
            "misses": (v["misses"] <= v["zeros"][..., 1:].sum(axis=2)).all(), "wrong": (v["wrong"] <= INPUTS - v["n"][..., 0]).all(),
            "zero sums with a right output": (v["zeros"][..., 1:].sum(axis=2) - v["misses"] == INPUTS - v["n"][..., 0] - v["wrong"]).all(),
            "with a law": np.array_equal(law, (mean > 0) & (mean <= LAW_TO) & (few >= LEAST_COUNT)),
            "beyond 16": np.allclose((v["by_decisions"][..., KM + 1] - v["n"][..., KM + 1] / Q)[law], 0),
            "no law elsewhere": not v["by_decisions"][~law].any()}
        bad += [f"{case}: {name}" for name, ok in tests.items() if not ok]
    rep.item("counts agree with each other: transforms, events, zero sums, right outputs, misses, and the instances and times with laws",
             not bad, "; ".join(bad[:6]) or f"{len(new)} cases, {len(tests)} relations")
    same = [((c, m, n, i), new[c, d, m, n, i]) for c, d, m, n, i in CASES]
    rep.item("the noise kept: 64 of the 128 instances of E25.2 in every case", all(v["n"].shape == (INSTANCES, len(TIMES), KM + 2)
             and (v["n"].sum(axis=2) == INPUTS).all() for v in kept.values()) and len(same) == len(kept), f"{len(kept)} cases")


# ---------------------------------------------------------------- G. tables from the records
def together(data, key, keep, laws=True):
    """Sums over the times by instance, those with laws alone; the cases with the same cells (cell bits, device and rows) together."""
    groups = {}
    for case, v in data.items():
        if keep(case):
            at = case[0], case[2], case[3]
            groups[at] = groups.get(at, 0) + (v[key] * (v["with_law"][..., None] if laws else 1)).sum(axis=1)
    return np.concatenate(list(groups.values()))


def cut(a, b):
    return slice(a, KM + 2) if b is None else slice(a, b + 1)


def tables(new, kept):
    cases, sums = [], []
    for case, v in new.items():
        for j, t in enumerate(TIMES):
            events, wrong, misses = v["K"][:, j].sum(), int(v["wrong"][:, j].sum()), int(v["misses"][:, j].sum())
            cases.append(dict(cell_bits=case[0], digit_bits=case[1], device=case[2], rows=case[3], calibration=CALIBRATIONS[case[4]],
                              time=t,
                              mean_K=float(events / (INSTANCES * INPUTS)),
                              noise_kept_mean_K=float(kept[case]["K"][:, j].sum() / (INSTANCES * INPUTS)),
                              over_one_level=float(v["several"][:, j].sum() / events) if events else None, wrong_outputs=wrong,
                              misses_of_s0=misses,
                              misses_times_q=Q * misses / wrong if wrong else None, transforms_with_two_events=int(v["n"][:, j, 2].sum()),
                              zero_sums_at_two=int(v["zeros"][:, j, 2].sum()), instances_with_law=int(v["with_law"][:, j].sum())))
    for g, n in [((c, d), n) for n in ROWS for c in WIDTHS for d in DIGITS] + [("all", n) for n in ROWS]:
        def keep(x, g=g, n=n):
            return x[3] == n and (g == "all" or x[:2] == g)
        got = {k: together(new, k, keep) for k in ("n", "zeros", "by_uniform", "by_decisions")}
        old = {k: together(kept, k, keep) for k in ("n", "zeros")}
        for a, b in CLASSES:
            at = cut(a, b)
            t, z, uniform, decisions = (got[k][:, at].sum(axis=1) for k in ("n", "zeros", "by_uniform", "by_decisions"))
            if not t.any():
                continue
            m, y = (old[k][:, at].sum(axis=1) for k in ("n", "zeros"))
            share, exact = [Q * v for v in rate(z, t)], [Q * v for v in exact_interval(z.sum(), t.sum())]
            was = [Q * v for v in rate(y, m)] if m.any() else [None] * 3
            row = dict(cell_bits=g if g == "all" else g[0], digit_bits=g if g == "all" else g[1], rows=n, K=label(a, b),
                       transforms=int(t.sum()),
                       zero_sums=int(z.sum()), share_times_q=share[0], lo=share[1], hi=share[2], exact_lo=exact[0], exact_hi=exact[1],
                       closed_form_times_q=float(Q * uniform.sum() / t.sum()), noise_kept_transforms=int(m.sum()),
                       noise_kept_times_q=was[0],
                       noise_kept_lo=was[1], noise_kept_hi=was[2], decisions_times_q=float(Q * decisions.sum() / t.sum()))
            for name, x in (("closed_form", uniform), ("decisions", decisions)):
                ratio = rate(z, x) if x.sum() >= 5 else (None,) * 3
                row.update({f"over_{name}": ratio[0], f"over_{name}_lo": ratio[1], f"over_{name}_hi": ratio[2]})
            sums.append(row)
    return dict(cases=cases, zero_sums=sums)


KEYS = {"cases": ["cell_bits", "digit_bits", "device", "rows", "calibration", "time"],
        "zero_sums": ["cell_bits", "digit_bits", "rows", "K"]}


# ---------------------------------------------------------------- H. gates
def section_gates(rep, run, log, T, new):
    rep.say("H. the gates")
    at_one = [int(sum(v[k][..., 1].sum() for v in new.values())) for k in ("n", "zeros")]
    in_config = {k.split("_")[0]: v for k, v in json.loads((run / "config.json").read_text())["gates"].items()}
    in_log = {a: b for a, b in re.findall(r"\] ([GR]\d)_\w+: (\w+)$", log, re.M)}
    rep.item("G1: holds for my values, true in config.json and PASS in the log", at_one[1] == 0 and in_config.get("G1") is True
             and in_log.get("G1") == "PASS",
             f"{at_one[0]} transforms with one event, {at_one[1]} zero sums; config.json {in_config.get('G1')}, log {in_log.get('G1')}")
    rep.item("R0 (section B): true in config.json and PASS in the log, and there is no other gate", in_config.get("R0") is True
             and in_log.get("R0") == "PASS"
             and set(in_config) == set(in_log) == {"R0", "G1"}, ", ".join(in_config))
    two = [r["share_times_q"] for r in T["zero_sums"] if r["K"] == "2" and r["cell_bits"] != "all" and r["transforms"] >= ENOUGH]
    line = f"two events, {len(two)} cases with 2000 transforms or more: {min(two):.3f}/q to {max(two):.3f}/q"
    rep.item("log: its line on two events", line in log, line)
    return at_one[1] == 0


# ---------------------------------------------------------------- I. the text
class Bound(float):
    """A number that the text gives as a limit: my value rounded up to the digits shown."""


def differ(tokens, mine):
    bad = []
    for t, v in zip(tokens, mine):
        if isinstance(v, Bound):
            unit = 10.0 ** -len(t.partition(".")[2])
            if not float(v) <= float(t) * (1 + 1e-9) < float(v) + unit:
                bad.append(f"at most {t} against {float(v):.6g}")
        else:
            bad += faults([t], [v])
    return bad if len(tokens) == len(mine) else [f"'{' '.join(tokens)}' against {len(mine)} values"]


def tables_of_the_record(T):
    """For both tables of the Record: the first words of the header, the number of columns that name a row, and the rows."""
    first, second = {}, {}
    for r in T["zero_sums"]:
        if r["cell_bits"] == "all":
            second[str(r["rows"]), r["K"]] = [[r["transforms"]], [r["share_times_q"]], [r["closed_form_times_q"]], [r["decisions_times_q"]],
                                              [r["over_closed_form"], r["over_closed_form_lo"], r["over_closed_form_hi"]],
                                              [r["over_decisions"], r["over_decisions_lo"], r["over_decisions_hi"]],
                                              [r["noise_kept_times_q"]]]
        elif r["K"] == "2" and r["transforms"] >= ENOUGH:
            first[f"{r['cell_bits']}, {r['digit_bits']}", str(r["rows"])] = [
                [r["transforms"]], [r["zero_sums"]], [r["share_times_q"], r["lo"], r["hi"]],
                [r["noise_kept_times_q"], r["noise_kept_lo"], r["noise_kept_hi"]], [r["decisions_times_q"]],
                [r["over_decisions"], r["over_decisions_lo"], r["over_decisions_hi"]]]
    return [(("cells, digits (bits)", "rows", "transforms with two events"), 2, first), (("rows", "K", "transforms"), 2, second)]


def section_text(rep, protocol, sentences, T):
    """R4: tables of the Record cell by cell, sentences from my values, and nothing left over in the Record."""
    rep.say("I. the text (R4)")
    plan, record = protocol.split("## Record", 1)
    known, found = tables_of_the_record(T), record_tables(record)
    rep.item("the Record has its two tables", [t[0][:3] for t in found] == [list(k[0]) for k in known], f"{len(found)} found")
    for (header, rows), (_, names, mine) in zip(found, known):
        bad, cells = [], 0
        if [tuple(r[:names]) for r in rows] != list(mine):
            bad.append(f"rows {[r[:names] for r in rows]}")
        for row in rows:
            for text, values in zip(row[names:], mine.get(tuple(row[:names]), [])):
                cells += 1
                bad += [f"row {' / '.join(row[:names])}: {v}" for v in differ(re.findall(before.NUM, text), values)]
        rep.item(f"table of the Record '{' | '.join(header[:3])} ...'", rows and not bad and cells == (len(header) - names) * len(rows),
                 f"{len(rows)} rows, {cells} cells, {len(bad)} differ" + ("; " + "; ".join(bad[:12]) if bad else ""))

    def mask(text):
        return re.sub(before.MASKED + r"|\bs_0\b|\bS_0\b", lambda m: "#" * len(m.group(0)), joined(text))
    texts = {"plan": joined(plan), "Record": joined("\n".join(v for v in record.splitlines() if not v.strip().startswith("|")))}
    prose = {k: mask(v) for k, v in texts.items()}
    left = np.ones(len(prose["Record"]), bool)
    for part, name, template, values, holds, why, other in sentences:
        if other and re.search(re.escape(mask(other[0])).replace(r"\{\}", f"({before.NUM})"), prose[part]):
            template, values = other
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
        bad = differ(m.groups(), values)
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
    cited, empty = sorted(set(re.findall(r"\bE\d+(?:\.\d+)?\b", texts["Record"])) - {EXP}), []
    for name in cited:
        path = ROOT / "experiments" / name / f"{name.replace('.', '_')}_protocol.md"
        if path.exists() and not re.search(r"## Record\s+\S", path.read_text()):
            empty.append(name)
    rep.item("Record: every experiment that it cites has a Record", not empty,
             f"{', '.join(cited)}" + (f"; without a Record: {', '.join(empty)}" if empty else ""))
    if "R3 and R4" in texts["Record"]:
        rep.item("Record: it says that R3 and R4 PASS on every item, which every item above supports", not rep.failed,
                 f"{rep.passed} PASS, {len(rep.failed)} FAIL before this one")


def statements(run, log, T, h, new, kept, gates_hold):
    """Every sentence with a number that I check, in its order: where it stands, a label, the text with {} for every
    number that I compute, my values for them, whether what it says besides holds, and the numbers behind that."""
    sums, out = {(r["cell_bits"], r["digit_bits"], r["rows"], r["K"]): r for r in T["zero_sums"]}, []

    def say(part, name, text, *values, holds=True, why="", other=None):
        """other: another text for the same sentence, with its values."""
        out.append((part, name, text, list(values), bool(holds), why, other))

    def at_two(data, g, how=None, instances=INSTANCES, laws=True):
        """Share of zero sums at two events in units of 1/q with its interval, and the number of transforms."""
        some = {k: {q: v[q][:instances] for q in ("n", "zeros", "with_law")} for k, v in data.items()
                if (k[0], k[1], k[3]) == g and how in (None, k[4])}
        t, z = (together(some, q, lambda _: True, laws)[:, 2] for q in ("n", "zeros"))
        return [Q * v for v in rate(z, t)] + [int(t.sum())]
    combinations = [(c, d, n) for c in WIDTHS for d in DIGITS for n in ROWS]

    # the plan
    by_calibration = read_csv(ROOT / "results" / "E25.2" / E25_2_RUN / "two_events_by_calibration.csv")
    shares = [float(r["share_times_q"]) for r in by_calibration if int(r["transforms"]) >= 5000]
    say("plan", "what E25.2 finds", "E25.2 finds shares of zero sums at two events between {}/q and {}/q in the storage geometries of E7",
        min(shares), max(shares))
    say("plan", "the law of independent decisions", "independent decisions, each with its own chance for each level up to 2 (higher levels "
        "added to it, chances below 1e-9 left out), averaged over 2048 drawn inputs", why="the configuration has this limit, and the "
        "plan does not name it")
    say("plan", "the order of the draws", "noise `[2540, m, c, n, d, i, k]` with digit bits d and calibration i, a normal number for "
        "each line and input, in blocks of 512 inputs, digit by digit; chances `[2540, m, c, n, d, i, k, j]` at time j", why="with this "
        "order my transforms equal the records (section C); the plan gives the seed and not the order")
    first = [v for v in (at_two(new, g, None, 2, False) for g in combinations) if v[3] >= ENOUGH]
    say("plan", "the short run, as the first two instances of the records", "A short run with 2 instances: R0 and G1 passed; four cases of "
        "geometry and rows had 2000 transforms with two events or more, with shares of {}/q to {}/q.", min(v[0] for v in first),
        max(v[0] for v in first), holds=len(first) == 4)

    # the run and the seven combinations
    clock = re.findall(r"^\[\S+ (\d\d:\d\d):\d\d JST\]", log, re.M)
    say("Record", "the run", f"Run `{run.name}` ({clock[0]} to {clock[-1]} JST): tables in `results/{EXP}/{run.name}/`, records "
        "`records/cases.npz` (not in the history; they are attached to the releases of this repository), log "
        f"`logs/{EXP}/{EXP}_{run.name}.log`. R0 and G1 PASS; R0 covers the population calibration with 1-bit digits.", holds=gates_hold)
    seven = {k[:3]: r for k, r in sums.items() if k[3] == "2" and k[0] != "all" and r["transforms"] >= ENOUGH}
    low, high = (f(seven.values(), key=lambda r: r["share_times_q"]) for f in (min, max))
    old = [r["noise_kept_times_q"] for r in seven.values()]
    say("Record", "two events", "When the noise is new at every conversion, the share of zero sums at two events is {}/q ({} to {}) to "
        "{}/q ({} to {}) in the seven combinations of geometry and rows with 2000 transforms or more; with the noise kept it is {}/q to "
        "{}/q in the same 64 instances (`zero_sums.csv`, K = 2, both calibrations and all devices and times together):",
        *(r[k] for r in (low, high) for k in ("share_times_q", "lo", "hi")), min(old), max(old), holds=len(seven) == 7)
    both = {}
    for g in seven:
        n = np.zeros((2, 2))
        for c in (c for c in CASES if (c[0], c[1], c[3]) == g):
            use = (new[c]["with_law"] * kept[c]["with_law"]) == 1
            n += [[data[c][k][use, 2].sum() for k in ("zeros", "n")] for data in (new, kept)]
        both[g] = Q * n[:, 0] / n[:, 1]
    alone = {g: (at_two(new, g, 0), at_two(kept, g, 0)) for g in combinations}
    alone = {g: v for g, v in alone.items() if v[0][3] >= ENOUGH and v[1][3] >= ENOUGH}
    lower = [g for g, (a, b) in alone.items() if a[0] < b[0]]
    of = {g: sum(r["transforms_with_two_events"] for r in T["cases"]
                 if (r["cell_bits"], r["digit_bits"], r["rows"]) == g) for g in combinations}
    others = {g: v for g, v in of.items() if g not in seven}
    listed = sorted(k[:3] for k in sums if k[0] != "all" and k[3] == "2" and k[:3] not in seven)
    e25_2 = next(r for r in by_calibration if (r["cell_bits"], r["digit_bits"], r["rows"], r["calibration"]) == ("1", "1", "4",
        "population"))
    e25_3 = next(r for r in read_csv(sorted((ROOT / "results" / "E25.3").glob("2*"))[-1] / "by_count.csv")
                 if (r["cases"], r["K"]) == ("4 rows", "2"))
    say("Record", "against the noise kept", "All seven shares are higher than with the noise kept, also when only the instances and "
        "times are taken that both experiments keep (`records/cases.npz`). With the noise kept two events of a transform lie in a few "
        "lines with a fixed error, and the share depends on which instances are drawn: for cells and digits of one bit on 4 rows it is "
        "{}/q in these 64 instances and {}/q in the 128 of E25.2 ({}/q against {}/q with new noise in E25.3). With the population "
        "calibration alone, where only the noise differs, five of the combinations have 2000 transforms in both experiments; the share "
        "is higher in four and not in one, 1-bit cells with 2-bit digits on 8 rows, {}/q against {}/q. The other 25 combinations have "
        "fewer than 2000 transforms with two events; two of them are in `zero_sums.csv`, with {} and {}.",
        seven[1, 1, 4]["noise_kept_times_q"], float(e25_2["share_times_q"]), float(e25_3["noise_kept_share_times_q"]),
        float(e25_3["share_times_q"]), alone[1, 2, 8][0][0], alone[1, 2, 8][1][0], *(sums[*g, "2"]["transforms"] for g in listed),
        holds=all(r["share_times_q"] > r["noise_kept_times_q"] for r in seven.values()) and all(a > b for a, b in both.values())
        and len(alone) == 5
        and lower == [(1, 2, 8)] and len(others) == 25 and max(others.values()) < ENOUGH and len(listed) == 2,
        why="in the instances and times that both keep " + ", ".join(f"{a:.3g}/q against {b:.3g}/q" for a,
                                                                     b in both.values()) + "; population alone "
        + ", ".join(f"{a[0]:.3g}/q against {b[0]:.3g}/q" for a, b in alone.values()))
    lost, near = at_two(kept, (1, 4, 4)), sums[3, 1, 4, "2"]
    say("Record", "no range", "This is no range for other arrays. Which combinations reach 2000 transforms depends on the noise itself "
        "(1-bit cells with 4-bit digits on 4 rows have {} with the noise kept, at {}/q), and just below that number 3-bit cells with "
        "1-bit digits on 4 rows have {}/q ({} to {}).", lost[3], lost[0], near["share_times_q"], near["lo"], near["hi"])

    # both laws
    single = [r for k, r in sums.items() if k[0] != "all"]

    def fails(name):
        return any(r[f"over_{name}"] and not r[f"over_{name}_lo"] <= 1 <= r[f"over_{name}_hi"] for r in single)
    say("Record", "the table of both laws", "Neither law holds for every geometry (all geometries together; the closed form is that of E7, "
        "independent decisions have their own chances):", holds=fails("closed_form") and fails("decisions"))
    pooled = {(n, k): sums["all", "all", n, k] for n in ROWS for k in ("2", "3", "4-8", "9-16", "2 and more")}
    more = {g: r["over_decisions"] for g, r in seven.items()}
    from_three = max(abs(pooled[n, k]["over_closed_form"] - 1) for n in ROWS for k in ("3", "4-8", "9-16"))
    every = max(abs(pooled[n, "2 and more"]["over_closed_form"] - 1) for n in ROWS)
    levels = {g: max(r["over_one_level"] for r in T["cases"] if (r["cell_bits"], r["digit_bits"], r["rows"]) == g
                     and 0 < r["mean_K"] <= LAW_TO)
              for g in seven}
    six = max(v for g, v in levels.items() if g != (2, 2, 4))
    over = ", ".join(f"{100 * (pooled[n, '2']['over_decisions'] - 1):.2f} % on {n} rows" for n in ROWS)
    signs = [{np.sign(pooled[n, k]["over_closed_form"] - 1) for k in ("2", "3", "4-8", "9-16")} for n in ROWS]
    against, seen = common_ratios(h, new), "the lines of a digit see the same input value, which this law leaves out"
    say("Record", "independent decisions at two events", "At two events {} % more zero sums are counted on 4 rows than independent "
        "decisions give, and {} % more on 8; of the seven combinations most for cells of 1 bit with digits of 2 bits on 4 rows, {} %.",
        *(100 * (pooled[n, "2"]["over_decisions"] - 1) for n in ROWS),
        100 * (more[1, 2, 4] - 1), holds=max(more, key=more.get) == (1, 2, 4), why=f"{over}; cells of 3 bits with digits of 1 bit on 4 "
        f"rows have {100 * (near['over_decisions'] - 1):.0f} % more, in {near['transforms']} transforms")
    say("Record", "the reason",
        f"The likely reason is that {seen}; E25.3 shows it for cells and digits of one bit on 4 rows, and here the law of the digits was "
        f"not computed.",
        holds=all(v["common"][1] <= 1 <= v["common"][2] for v in against.values()),
        other=(f"The reason is that {seen}: a law that has it gives the count at two events on 4 "
        "rows, {} ({} to {}), {} ({} to {}), {} ({} to {}) and {} ({} to {}) times it in the first four rows of the table (independent "
        "check).",
        [x for v in against.values() for x in v["common"]]))
    say("Record", "levels, and three events and more", "That levels above 2 are added to level 2 matters little: events over one level "
        "are at most {} % of the events of a case in six of the seven combinations and {} % for 2-bit cells with 2-bit digits on 4 rows "
        "(cases with at most 50 events; events over two levels are not recorded). From three events on the counts are within {} % and at "
        "all K together within {} % of the closed form, but by differences of opposite sign.", 100 * six, 100 * levels[2, 2, 4],
        Bound(100 * from_three), Bound(100 * every),
        holds=all(len(v) == 2 for v in signs), why=f"within {100 * from_three:.1f} % and {100 * every:.1f} %")

    # misses and calibration
    many = [r for r in T["cases"] if r["wrong_outputs"] >= ENOUGH]
    groups = [[r for r in many if a <= r["mean_K"] < b] for a, b in ((0, 1), (1, 5), (5, 10), (10, 20), (20, 40), (40, math.inf))]
    missed = [Q * sum(r["misses_of_s0"] for r in g) / sum(r["wrong_outputs"] for r in g) for g in groups]
    worst = max(many, key=lambda r: r["misses_times_q"])
    say("Record", "what s_0 misses", "What s_0 alone misses of the wrong outputs (`cases.csv`; cases with 2000 wrong outputs or more, by "
        "the mean number of events of a case): {}/q below 1 event, {}/q at 1 to 5, {}/q at 5 to 10, {}/q at 10 to 20, {}/q at 20 to 40 "
        "and {}/q above, at most {}/q in a case (1-bit cells with 2-bit digits, pcmlike, 8 rows, per line, first read, {} events). So "
        "the misses of a case come down to 1/q at a mean of about 20 events; single cases there lie between {}/q and {}/q.", *missed,
        worst["misses_times_q"], worst["mean_K"],
        min(r["misses_times_q"] for r in groups[4]), max(r["misses_times_q"] for r in groups[4]),
        holds=tuple(worst[k] for k in KEYS["cases"]) == (1, 2, "pcmlike", 8, "per line", "0") and all(abs(v - 1) < 0.05 for v in missed[4:])
        and missed[3] > 1.5)

    def growth(calibration, most=math.inf):
        return np.array([r["mean_K"] / r["noise_kept_mean_K"] for r in T["cases"] if r["calibration"] == calibration
                         and 0.05 < r["noise_kept_mean_K"] <= most])
    line, short, population = growth("per line"), growth("per line", 50), growth("population")
    say("Record", "the calibration of the lines", "A line calibration loses part of its use when the noise is new (`cases.csv`): with it "
        "an array has {} times as many events as with the noise kept in the median of the {} cases with more than 0.05 events there ({} "
        "to {}, three quarters below 2.0), in the {} of them with at most 50 events {} times; with the population calibration {} times "
        "({} to {}, {} cases).", float(np.median(line)),
        len(line), float(line.min()), float(line.max()), len(short), float(np.median(short)), float(np.median(population)),
        float(population.min()),
        float(population.max()), len(population), holds=0.75 <= (line < 2).mean() < 0.76)
    few = {(r["cell_bits"], r["digit_bits"], r["rows"]) for r in T["cases"] if r["mean_K"] < 1}
    say("Record", "fewer than one event", "Fewer than one event on average is reached on 8 rows only by cells and digits of one bit, on "
        "4 rows also by 1-bit cells with 2-bit digits and 2-bit cells with 1-bit digits, each at some times.",
        holds=few == {(1, 1, 8), (1, 1, 4), (1, 2, 4), (2, 1, 4)}
        and all(any(r["mean_K"] >= 1 for r in T["cases"] if (r["cell_bits"], r["digit_bits"], r["rows"]) == g) for g in few))
    say("Record", "the limits", "Limits: the two draws are the limits of a noise that changes at some rate between conversions; no "
        "device data of that rate are at hand. One array size of 4 and one of 8 rows; on 16 and 32 rows only cells and digits of one bit "
        "were tried (E25.3).")
    return out


# ---------------------------------------------------------------- errors planted in copies
def selftest(folder, run, log_path, h, new, kept):
    """Every planted error is made in a fresh copy of the run, its log, the protocol or the records, and has to make items
    fail that pass without it."""
    rep = Report()
    rep.say(f"{EXP} self-test of the independent check, copies of {run.name}")

    def results(name, change=None, spoil=None):
        base = folder / name
        shutil.rmtree(base, ignore_errors=True)
        copy = base / run.name
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns("partial", "records"))
        log, protocol, changed, old = base / log_path.name, base / "protocol.md", new, kept
        shutil.copy(log_path, log)
        shutil.copy(ROOT / PROTOCOL, protocol)
        if spoil:
            changed, old = ({c: {k: v.copy() for k, v in d.items()} for c, d in data.items()} for data in (new, kept))
            spoil(changed, old)
        if change:
            change(copy, log, protocol)
        q = Report(quiet=True)
        compare(q, copy, log, protocol, h, changed, old)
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
    case = 1, 2, "pcmlike", 4, 1
    k = instances_of(case, new[case]["zeros"])[-1]

    def one_event(d, _):
        d[case]["K"][k, 4] += 1

    def exchange(d, _):
        a, b = d[1, 2, "hermes1", 4, 0], d[1, 2, "hermes1", 4, 1]
        for q in ("n", "zeros"):
            a[q], b[q] = b[q], a[q]

    def law(d, _):
        d[case]["by_decisions"][k] *= 1.0001

    def shifted(_, old):
        v = old[2, 1, "hermes2", 4, 0]
        v["zeros"] = np.roll(v["zeros"], 1, axis=0)
        v["zeros"][:, :, 2] += v["n"][:, :, 2] // 4
    planted("a_events", "one event more in one instance and time of the records", spoil=one_event)
    planted("b_calibrations", "transforms and zero sums of the two calibrations of one case exchanged", spoil=exchange)
    planted("c_law", "the law of independent decisions of one instance 0.01 % too high in the records", spoil=law)
    planted("d_kept", "a quarter of the transforms with two events counted as zero sums with the noise kept, one case", spoil=shifted)
    planted("e_cell", "one zero sum more at two events in zero_sums.csv", change=lambda c, *_: edit_cell(
        c / "zero_sums.csv", {"cell_bits": "2", "digit_bits": "1", "rows": "8", "K": "2"}, "zero_sums", "385"))
    planted("f_interval", "the exact interval in place of the one over the instances", change=lambda c, *_: edit_cell(
        c / "zero_sums.csv", {"cell_bits": "1", "digit_bits": "2", "rows": "4", "K": "2"}, "lo", "196.977"))
    planted("g_cases", "the events of one case with the noise kept replaced by those with new noise in cases.csv", change=lambda c,
            *_: edit_cell(
        c / "cases.csv", {"cell_bits": "1", "digit_bits": "1", "device": "hermes1", "rows": "4", "calibration": "population", "time": "0"},
        "noise_kept_mean_K", "0.4914"))
    planted("h_gate", "G1 false in config.json", change=lambda c, *_: edit(
        c / "config.json", '"G1_no_zero_sum_with_one_event": true', '"G1_no_zero_sum_with_one_event": false'))
    planted("i_log", "one cell of a table of the log changed", change=lambda c, log, p: edit(log, " 336303 ", " 336330 "))
    planted("j_sentence", "a number of the Record changed", change=lambda c, log,
            p: edit(p, "at most 74/q in a case", "at most 47/q in a case"))
    planted("k_table", "a cell of a table of the Record changed", change=lambda c, log,
            p: edit(p, "| 201 (184 to 221) |", "| 201 (184 to 212) |"))
    planted("l_origin", "a sentence with a number of no origin added to the Record", change=lambda c, log, p: p.write_text(
        p.read_text() + "\n- The largest ratio over the instances is 7.31.\n"))
    rep.total()
    return 0 if not rep.failed else 1


# ---------------------------------------------------------------- main
def compare(rep, run, log_path, protocol, h, new, kept):
    log = log_path.read_text()
    section_run(rep, run, log_path)
    section_rebuilt(rep, h, new)
    section_records(rep, new, kept)
    T = tables(new, kept)
    rep.say("G. the tables from the records")
    for name in TABLES:
        compare_table(rep, name, T[name], read_csv(run / f"{name}.csv"), KEYS[name])
    passed = section_gates(rep, run, log, T, new)
    section_text(rep, protocol.read_text(), statements(run, log, T, h, new, kept, passed), T)


def main():
    ap = argparse.ArgumentParser(description="Independent check of E25.4 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E25.4/<run>")
    ap.add_argument("--cache", help="directory for my rebuilt instances")
    ap.add_argument("--selftest", metavar="DIR", help="plant errors in copies under DIR; nothing is written into the run")
    args = ap.parse_args()
    run = Path(args.run).resolve()
    log_path = ROOT / "logs" / EXP / f"{EXP}_{run.name}.log"
    new, kept = load_records(run)
    h = heavy(new, args.cache)
    if args.selftest:
        return selftest(Path(args.selftest), run, log_path, h, new, kept)
    rep = Report()
    rep.say(f"{EXP} independent check of {run.name}")
    compare(rep, run, log_path, ROOT / PROTOCOL, h, new, kept)
    rep.total()
    (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n", encoding="utf-8")
    return 0 if not rep.failed else 1


if __name__ == "__main__":
    sys.exit(main())
