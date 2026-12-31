"""Independent check of E21.1, from the protocol, the plan, the RTL and the outputs of a run.

The exact part is repeated with discrete logarithms, a subset of the transforms with a
converter-level model that forms the complete outputs, the tables are derived again from the
records, both circuits are simulated on vectors of this script, and synthesis, timing and power
are repeated. No code of the experiment is imported.

    python -B experiments/E21.1/independent/e21_1_check.py --run results/E21.1/<run>
"""
import argparse
import csv
import hashlib
import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.special import betainc

ROOT = Path(__file__).resolve().parents[3]
PLAN = "experiments/E21.1/E21_1_config.py"
UNITS = ["rtl/E5.1/modadd.v", "rtl/E5.1/modmul_const.v", "rtl/E5.1/modmul_barrett.v"]
CHECKER = {"s0": "rtl/E5.1/protection.v", "all": "rtl/E21.1/protection.v"}
TABLES = {"TAB_INV": "rtl/E5.1/tab_inv.hex", "TAB_G": "rtl/E5.1/tab_g.hex"}
LIBERTY = "synth/sky130_fd_sc_hd__tt_025C_1v80.lib"
# files whose comments changed after the run (README): SHA-256 at the run (commit 9537bbb) and now
LATER_COMMENTS = {"src/pcm_ntt/events.py": (
    "4ebc34582cb6da1de531ef5b0be46be231d06551e0638625692d28654724f276",
    "268eaae394771d8fa5518f4c43dc658fa9bed08295ea03d97a40557b2bcc5227")}
CELLS = ["synth/cells/primitives.v", "synth/cells/sky130_fd_sc_hd.v"]
OUT = "synth/E21.1/out"
RULES = ["s0", "all"]
LETTER = {"decision": "V", "chain": "C", "back_to_back": "C"}   # first letter of a result line
MODES = {0: "enable held high", 1: "enable at random"}

N, Q, OMEGA = 256, 7681, 5685
SLICES, DIGITS = 7, 13                       # 2-bit cells, 1-bit inputs
NU_MEAN, NU_SD = 0.06, 0.0015
CLEAN, CORRECTED, REJECTED = 0, 1, 2
VERDICTS = ["clean", "corrected", "rejected"]
OUTCOMES = ["correct_output", "repaired", "rejected", "silent", "wrong_repair", "false_alarm"]
E51_AREA, E51_SLACK = "37958.9056", "1.5149"

SEED = 90211                                 # vectors of this script


class Report:
    """One line per item; every item counts the compared values and those that differ."""

    def __init__(self):
        self.lines, self.passed = [], True

    def say(self, line):
        self.lines.append(line)
        print(line, flush=True)

    def count(self, text, values, differ, may_be_empty=False):
        good = differ == 0 and (values > 0 or may_be_empty)
        self.passed &= good
        self.say(f"  {text:<78s} {values:>10d} values, {differ:>8d} differ  "
                 f"{'ok' if good else 'FAIL'}")

    def equal(self, text, mine, theirs, may_be_empty=False):
        self.count(text, *difference(mine, theirs), may_be_empty)


def difference(mine, theirs):
    a, b = np.asarray(mine), np.asarray(theirs)
    if a.shape != b.shape:
        size = max(a.size, b.size, 1)
        return size, size
    return a.size, int(np.count_nonzero(a != b))


# ---- arithmetic modulo q -------------------------------------------------------------------

def logarithms():
    """Discrete logarithms to a generator of the multiplicative group; the entry of 0 is unused."""
    for g in range(2, Q):
        if all(pow(g, (Q - 1) // p, Q) != 1 for p in (2, 3, 5)):    # q - 1 = 2^9 * 3 * 5
            break
    log = np.zeros(Q, dtype=np.int32)
    value = 1
    for k in range(Q - 1):
        log[value] = k
        value = value * g % Q
    return log


LOG = logarithms()
STEP = (Q - 1) // N                          # the logarithms of the roots are multiples of it
TO_COORDINATE = pow(int(-LOG[OMEGA] // STEP) % N, -1, N)
ROOT_OF = np.array([pow(OMEGA, -i, Q) for i in range(N)], dtype=np.int64)
REFERENCES = np.array([[pow(OMEGA, -r * i, Q) for i in range(N)] for r in range(3)], dtype=np.int64)
W = np.array([[pow(OMEGA, i * j % N, Q) for j in range(N)] for i in range(N)], dtype=np.int64)


def alphabet():
    powers = {pow(2, 2 * s + d, Q) for s in range(SLICES) for d in range(DIGITS)}
    return np.array(sorted(powers | {Q - p for p in powers}), dtype=np.int64)


def decide(s0, s1, s2):
    """Verdicts of both rules, coordinate and value (-1 and 0 unless corrected), root index or -1.

    One error a at coordinate i has syndromes a, a z, a z^2: their logarithms are in arithmetic
    progression and the difference is the logarithm of a root.
    """
    s0, s1, s2 = (np.asarray(s, dtype=np.int64) for s in (s0, s1, s2))
    first = (LOG[s1] - LOG[s0]) % (Q - 1)
    second = (LOG[s2] - LOG[s1]) % (Q - 1)
    located = (s0 != 0) & (s1 != 0) & (first % STEP == 0)
    coordinate = np.where(located, first // STEP * TO_COORDINATE % N, -1)
    single = located & (s2 != 0) & (first == second)
    other = np.where(single, CORRECTED, REJECTED)
    verdict = {"s0": np.where(s0 == 0, CLEAN, other),
               "all": np.where((s0 | s1 | s2) == 0, CLEAN, other)}
    return verdict, np.where(single, coordinate, -1), np.where(single, s0, 0), coordinate


def outcome(verdict, weight, right):
    """Outcome codes; right is true where the corrected output is the exact one."""
    faulty = np.asarray(weight) != 0
    result = np.full(np.shape(verdict), OUTCOMES.index("rejected"))
    result[(verdict == CLEAN) & faulty] = OUTCOMES.index("silent")
    result[(verdict == CLEAN) & ~faulty] = OUTCOMES.index("correct_output")
    result[(verdict == CORRECTED) & faulty & right] = OUTCOMES.index("repaired")
    result[(verdict == CORRECTED) & faulty & ~right] = OUTCOMES.index("wrong_repair")
    result[(verdict != CLEAN) & ~faulty] = OUTCOMES.index("false_alarm")
    return result


def clocks_of_decision(s0, coordinate):
    """Clocks of the locator from its state machine.

    One clock to start. The inverse takes a product per set bit of q - 2 and a square per bit, the
    ratio one more product, five clocks each. The search takes one clock per entry, the last
    product five.
    """
    products = 5 * (bin(Q - 2).count("1") + DIGITS + 1)
    found = 1 + products + coordinate + 1 + 5
    return np.where(np.asarray(s0) == 0, 1, np.where(coordinate >= 0, found, 1 + products + N))


def clocks_before_decision():
    """Clocks from the first coefficient to the start of the locator, from the scheduler."""
    accumulation, recurrence, references = N * 3 + 4, N * 6 + 7, 3 * 6 + 7
    return accumulation + 2 * recurrence + references + 1


# ---- converter-level model -----------------------------------------------------------------

def exponents(seed):
    rng = np.random.default_rng(seed)
    return [NU_MEAN + NU_SD * rng.standard_normal((N, N)) for _ in range(SLICES)]


def outputs(nu, tau, x):
    """Outputs y of the drifted array for the inputs in the columns of x, and decision events."""
    columns = x.shape[1]
    drive = np.concatenate([(x >> d) & 1 for d in range(DIGITS)], axis=1).astype(float)
    total = np.zeros((N, columns), dtype=np.int64)
    events = np.zeros(columns, dtype=np.int64)
    for s in range(SLICES):
        level = ((W >> (2 * s)) & 3).astype(float)
        current = (level * float(tau) ** -nu[s]) @ drive / float(tau) ** -NU_MEAN
        code = np.clip(np.rint(current), 0, 1023)
        wrong = (code != level @ drive).reshape(N, DIGITS, columns)
        events += wrong.sum(axis=(0, 1))
        code = code.astype(np.int64).reshape(N, DIGITS, columns)
        for d in range(DIGITS):
            total += code[:, d] << (2 * s + d)
    return total % Q, events


def transforms(config, k, j, columns, nu=None):
    """All recorded quantities of transforms of instance k at time j, from complete outputs."""
    nu = exponents(config["FIRST_SEED"] + k) if nu is None else nu
    x = np.random.default_rng([config["INPUT_SEED"], k, j]).integers(0, Q, (N, config["BATCH"]))
    x = x[:, columns]
    y, events = outputs(nu, config["TAUS"][j], x)
    exact = W @ x % Q
    weight = np.count_nonzero(y != exact, axis=0)
    s0, s1, s2 = (REFERENCES @ y - N * x[:3]) % Q
    verdict, where, value, _ = decide(s0, s1, s2)
    fixed = y.copy()
    hit = np.flatnonzero(where >= 0)
    fixed[where[hit], hit] = (fixed[where[hit], hit] - value[hit]) % Q
    right = (fixed == exact).all(axis=0)
    result = {"events": events, "weight": weight, "s0": s0, "s1": s1, "s2": s2}
    for rule in RULES:
        result[f"verdict_{rule}"] = verdict[rule]
        result[f"outcome_{rule}"] = outcome(verdict[rule], weight, right)
        result[f"where_{rule}"] = where
        result[f"value_{rule}"] = value
    return result, y, x


# ---- files and tools -----------------------------------------------------------------------

def table(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def sha256(path):
    path = Path(path)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"


def words(path):
    return np.array([int(line, 16) for line in Path(path).read_text().split()], dtype=np.int64)


def tool(*command, cwd=ROOT):
    done = subprocess.run([str(c) for c in command], cwd=cwd, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{command[0]} failed\n{done.stdout[-2000:]}{done.stderr[-2000:]}")
    return done.stdout


def verdict_lines(text, letter):
    """Verdict, coordinate, value and clocks of each result line, and the unexpected lines."""
    found = [line.split()[1:] for line in text.splitlines()
             if re.fullmatch(letter + r" \d+ \d+ \d+ \d+", line)]
    strange = sum(line.startswith(("X", "C ", "V ")) for line in text.splitlines()) - len(found)
    return np.array(found, dtype=np.int64).reshape(-1, 4), strange


def simulate(rule, bench, scratch, cases, netlist=None, **plus):
    """Result lines of the RTL of a rule, or of a netlist without cell delays, on given vectors."""
    macros = {"Q_MODULUS": Q, "Q_WIDTH": 13, "N_POINTS": N, "N_WIDTH": 8, "CASES": cases}
    if netlist is None:
        macros.update({name: f'"{path}"' for name, path in TABLES.items()})
        design = [CHECKER[rule], *UNITS]
    else:
        macros["FUNCTIONAL"] = 1
        design = [netlist, *CELLS]
    tool("iverilog", "-g2012", *(f"-D{k}={v}" for k, v in macros.items()), "-o", scratch / bench,
         f"tb/E21.1/tb_{bench}.v", *design)
    text = tool("vvp", scratch / bench, *(f"+{k}={v}" for k, v in plus.items()))
    return verdict_lines(text, LETTER[bench])


def expected_lines(rule, s0, s1, s2, bench="decision"):
    """Verdict, coordinate, value and clocks that each testbench should print."""
    verdict, where, value, coordinate = decide(s0, s1, s2)
    clocks = clocks_of_decision(s0, coordinate)
    corrected = verdict[rule] == CORRECTED
    if bench == "chain":                     # the repair request comes one clock later
        clocks = clocks + clocks_before_decision() + corrected
    if bench == "back_to_back":              # from one verdict to the next with enable high:
        clocks = clocks + clocks_before_decision() + 3   # end of the wait, clear, first load
    return np.stack([verdict[rule], np.where(corrected, where, 0), value, clocks], axis=1)


def check_back_to_back(report, text, wanted, lines, mode):
    """Verdicts of complete outputs one after the other; the first clock count starts at reset."""
    report.equal(f"{text}: verdict, place, value", wanted[:, :3], lines[:, :3])
    if len(lines) != len(wanted):
        report.count(f"{text}: clocks", len(wanted), len(wanted))
    elif mode == 0:
        report.equal(f"{text}: clocks", wanted[1:, 3], lines[1:, 3])
    else:
        report.count(f"{text}: clocks, none below held high", len(wanted) - 1,
                     int(np.count_nonzero(lines[1:, 3] < wanted[1:, 3])))


def write_words(path, values, digits=4):
    Path(path).write_text("".join(f"{int(v):0{digits}x}\n" for v in np.ravel(values)))


# ---- A: plan and files ---------------------------------------------------------------------

def check_plan(report, stored, run):
    report.say("A. plan and files")
    plan = {k: v for k, v in runpy.run_path(str(ROOT / PLAN)).items() if k.isupper()}
    smoke = plan.pop("SMOKE")
    if run.name.endswith("_smoke"):
        plan.update(smoke)
    plan = json.loads(json.dumps(plan))
    config = stored["config"]
    names = sorted(set(plan) | set(config))
    report.equal("parameters of the run against the plan", [json.dumps(plan.get(n)) for n in names],
                 [json.dumps(config.get(n)) for n in names])
    report.equal("modulus, length, cell and input bits", [Q, N, 2, 1],
                 [config[n] for n in ("Q", "N", "CELL_BITS", "DAC_BITS")])
    files = stored["files"]
    now = {f: sha256(ROOT / f) for f in files}
    for f, earlier in LATER_COMMENTS.items():       # the run used the earlier file; only its comments changed
        if files[f] == earlier[0] and now[f] == earlier[1]:
            now[f] = earlier[0]
    report.equal("SHA-256 of the files of the run", [now[f] for f in files], list(files.values()))
    needed = [PLAN, *CHECKER.values(), *UNITS, *TABLES.values(),
              *(f"tb/E21.1/tb_{b}.v" for b in ("decision", "chain", "transaction", "back_to_back"))]
    report.count("plan, RTL, tables and testbenches are among them", len(needed),
                 sum(f not in files for f in needed))
    listed = re.search(r"\b[0-9a-f]{64}\b", (ROOT / "synth/README.md").read_text())[0]
    report.equal("SHA-256 of the liberty file against synth/README.md", [sha256(ROOT / LIBERTY)],
                 [listed])


# ---- B: exact part -------------------------------------------------------------------------

def check_exact(report, stored, run):
    report.say("B. exact part")
    report.equal("order of the transform root", [1, Q - 1],
                 [pow(OMEGA, N, Q), pow(OMEGA, N // 2, Q)])
    report.equal("tables of the circuit are w^-i and w^-2i", REFERENCES[1:],
                 np.stack([words(ROOT / TABLES[t]) for t in ("TAB_INV", "TAB_G")]))
    values = alphabet()
    report.equal("size of the alphabet", [50], [len(values)])

    tally = {(kind, rule): np.zeros(len(OUTCOMES), dtype=np.int64)
             for kind in ("one", "two") for rule in RULES}
    size = {"one": 0, "two": 0}
    products_vanish = 0

    def add(kind, s, weight, right):
        verdict, where, value, _ = decide(*s)
        for rule in RULES:
            code = outcome(verdict[rule], np.full(verdict[rule].shape, weight), right(where, value))
            tally[kind, rule] += np.bincount(code.ravel(), minlength=len(OUTCOMES))
        size[kind] += s[0].size

    error = np.arange(1, Q)
    first, second = (v.ravel() for v in np.meshgrid(values, values, indexing="ij"))
    for i, z in enumerate(ROOT_OF):
        add("one", (error, error * z % Q, error * (z * z % Q) % Q), 1,
            lambda where, value: (where == i) & (value == error))
        if i == N - 1:
            break
        others = ROOT_OF[i + 1:, None]
        s = (np.broadcast_to((first + second) % Q, (len(others), first.size)),
             (first * z + second * others) % Q,
             (first * (z * z % Q) + second * (others * others % Q)) % Q)
        # a correction changes one coefficient and leaves the other one wrong
        add("two", s, 2, lambda where, value: np.zeros(where.shape, dtype=bool))
        products_vanish += int(np.count_nonzero((s[0] * s[2] - s[1] * s[1]) % Q == 0))

    rows = table(run / "exact.csv")
    for kind, name in (("one", "one wrong coefficient"), ("two", "two wrong coefficients")):
        for rule in RULES:
            mine = [str(size[kind]), *map(str, tally[kind, rule])]
            theirs = [r for r in rows if r["errors"].startswith(kind) and r["rule"] == rule]
            theirs = [r[c] for r in theirs for c in ("count", *OUTCOMES)]
            report.equal(f"exact.csv, {name}, rule {rule}", mine, theirs)
    report.equal("rows of exact.csv", [4], [len(rows)])
    report.count("two wrong coefficients never give s0 s2 = s1^2", size["two"], products_vanish)

    equal_roots = sum(int(np.count_nonzero(ROOT_OF[i + 1:] == ROOT_OF[i])) for i in range(N))
    singular = triples = 0
    j, k = np.triu_indices(N, 1)
    for i in range(N - 2):
        keep = j > i
        a, b, c = ROOT_OF[i], ROOT_OF[j[keep]], ROOT_OF[k[keep]]
        determinant = (b * (c * c % Q) - c * (b * b % Q)
                       - a * (c * c % Q) + c * (a * a % Q)
                       + a * (b * b % Q) - b * (a * a % Q)) % Q
        singular += int(np.count_nonzero(determinant == 0))
        triples += determinant.size
    report.count("roots of two coordinates are distinct", N * (N - 1) // 2, equal_roots)
    report.count("3 x 3 systems of three coordinates are regular", triples, singular)
    report.equal("number of triples", [N * (N - 1) * (N - 2) // 6], [triples])
    report.equal("counts in config.json", [equal_roots, singular],
                 [stored["algebra"][n] for n in ("pairs_with_equal_roots",
                                                 "triples_with_singular_system")])
    return {"G1_single_always_repaired":
                all(tally["one", r][OUTCOMES.index("repaired")] == size["one"] for r in RULES),
            "G2_pairs_always_rejected":
                tally["two", "all"][OUTCOMES.index("rejected")] == size["two"],
            "G3_no_equal_roots_no_singular_triple": equal_roots == 0 and singular == 0}


# ---- C: transforms with the converter-level model ------------------------------------------

FIELDS = ["events", "weight", "s0", "s1", "s2",
          *(f"{f}_{r}" for f in ("verdict", "outcome", "where", "value") for r in RULES)]


def check_transforms(report, config, records, smoke):
    report.say("C. transforms, converter-level model")
    instances, batch, times = config["INSTANCES"], config["BATCH"], len(config["TAUS"])
    chosen = np.unique(np.linspace(0, instances - 1, 2 if smoke else 6).round().astype(int))
    columns = np.unique(np.linspace(0, batch - 1, 128 if smoke else 256).round().astype(int))
    totals = {f: [0, 0] for f in FIELDS}
    pool = []                                # complete outputs for the circuit

    def compare(k, j, columns, nu, counts):
        mine, y, x = transforms(config, k, j, columns, nu)
        index = (k * times + j) * batch + columns
        for f in FIELDS:
            values, differ = difference(mine[f], records[f][index])
            counts[f][0] += values
            counts[f][1] += differ
        pool.append((mine, y.astype(np.int16), x[:3].astype(np.int16)))

    for k in chosen:
        nu = exponents(config["FIRST_SEED"] + int(k))
        for j in range(times):
            compare(int(k), j, columns, nu, totals)
    for f in FIELDS:
        report.count(f"{len(chosen)} instances, {times} times, {len(columns)} inputs: {f}",
                     *totals[f])

    # the rare outcomes decide the result, so I recompute them one by one
    rare = {"wrong repairs": ("outcome_all", "wrong_repair"),
            "silent errors of rule s0": ("outcome_s0", "silent")}
    for name, (field, kind) in rare.items():
        index = np.flatnonzero(records[field] == OUTCOMES.index(kind))
        if len(index) > 64:
            index = index[np.unique(np.linspace(0, len(index) - 1, 64).round().astype(int))]
        counts = {f: [0, 0] for f in FIELDS}
        for group in np.unique(index // batch):
            k, j = divmod(int(group), times)
            compare(k, j, index[index // batch == group] % batch, None, counts)
        report.count(f"{name}, {len(index)} transforms, all fields",
                     sum(c[0] for c in counts.values()), sum(c[1] for c in counts.values()),
                     may_be_empty=True)
    return pool


# ---- D: records and tables -----------------------------------------------------------------

def interval(numerator, denominator):
    n = len(numerator)
    pick = np.random.default_rng(1).integers(0, n, (4000, n))
    ratio = numerator[pick].sum(axis=1) / denominator[pick].sum(axis=1)
    return np.percentile(ratio, [2.5, 97.5])


def exact_interval(k, n):
    """Clopper-Pearson 95 % interval of k events in n; for no event the one-sided upper limit."""
    if k == 0:
        return 0.0, 1 - 0.05 ** (1 / n)

    def root(a, b, target):                  # betainc rises in p from 0 to 1
        low, high = 0.0, 1.0
        for _ in range(80):
            middle = (low + high) / 2
            low, high = (middle, high) if betainc(a, b, middle) < target else (low, middle)
        return (low + high) / 2

    lower = root(k, n - k + 1, 0.025)                             # P(X >= k) = 0.025
    upper = 1.0 if k == n else root(k + 1, n - k, 0.975)          # P(X <= k) = 0.025
    return lower, upper


def check_records(report, config, records, run):
    report.say("D. records and tables")
    instances, batch, taus = config["INSTANCES"], config["BATCH"], config["TAUS"]
    shape = (instances, len(taus), batch)
    total = instances * len(taus) * batch
    report.equal("length of the records", [total] * len(records),
                 [len(v) for v in records.values()])
    order = np.broadcast_to(np.arange(instances)[:, None, None], shape).ravel()
    report.equal("order of the records: instance", order, records["instance"])
    order = np.broadcast_to(np.array(taus)[None, :, None], shape).ravel()
    report.equal("order of the records: time", order, records["tau"])

    weight, events = records["weight"], records["events"]
    s0, s1, s2 = (records[s] for s in ("s0", "s1", "s2"))
    product = np.zeros(total, dtype=bool)
    outcomes = {r: np.zeros(total, dtype=np.int8) for r in RULES}
    differ = {f: 0 for f in FIELDS[5:]}
    for start in range(0, total, 1 << 19):
        part = slice(start, start + (1 << 19))
        a, b, c = (s[part].astype(np.int64) for s in (s0, s1, s2))
        verdict, where, value, _ = decide(a, b, c)
        product[part] = (a != 0) & ((a * c - b * b) % Q != 0)
        for rule in RULES:
            # with one wrong coefficient the syndromes give it back, with more a correction of one
            # coefficient cannot be right
            code = outcome(verdict[rule], weight[part], weight[part] == 1)
            outcomes[rule][part] = code
            for name, mine in (("verdict", verdict[rule]), ("outcome", code),
                               ("where", where), ("value", value)):
                differ[f"{name}_{rule}"] += difference(mine, records[f"{name}_{rule}"][part])[1]
    for f, count in differ.items():
        report.count(f"every transform: {f}", total, count)
    report.count("no more wrong coefficients than events", total,
                 int(np.count_nonzero(weight > events)))
    none = weight == 0
    report.count("no error, no syndrome", int(np.count_nonzero(none)),
                 int(np.count_nonzero((s0[none] | s1[none] | s2[none]) != 0)))

    names = ["transforms", *OUTCOMES, "rejected_by_the_two_products"]
    mine = []
    for rule in RULES:
        for label, low, high in config["WEIGHT_CLASSES"]:
            here = (weight >= low) & (weight <= high)
            code = outcomes[rule][here]
            counts = np.bincount(code, minlength=len(OUTCOMES))
            by_products = np.count_nonzero((code == OUTCOMES.index("rejected")) & product[here])
            mine.append([rule, label, *map(str, [len(code), *counts, by_products])])
    rows = table(run / "by_weight.csv")
    report.equal("by_weight.csv", mine, [[r[c] for c in ("rule", "wrong_coefficients", *names)]
                                         for r in rows])

    faulty = (weight != 0).reshape(shape)
    several = (events >= 2).reshape(shape).sum(axis=2)
    hidden = ((events > 0) & (weight == 0)).reshape(shape).sum(axis=2)
    multiple = (weight >= 2).reshape(shape)
    wrong = faulty.sum(axis=2)
    kinds = ("repaired", "rejected", "silent", "wrong_repair")
    counts_mine, rates_mine, bounds_mine, exact_mine, extra_mine = [], [], [], [], []
    for rule in RULES:
        kind = {k: (outcomes[rule] == OUTCOMES.index(k)).reshape(shape) for k in kinds}
        by_kind = {k: v.sum(axis=2) for k, v in kind.items()}
        for label, pick in [*((str(t), [j]) for j, t in enumerate(taus)),
                            ("all", list(range(len(taus))))]:
            den = wrong[:, pick].sum(axis=1)
            nums = [by_kind[k][:, pick].sum(axis=1) for k in kinds]
            several_wrong = int(multiple[:, pick].sum())
            accepted = int(nums[2].sum() + nums[3].sum())
            counts_mine.append([rule, label, *(str(int(v)) for v in (
                instances * batch * len(pick), several[:, pick].sum(), hidden[:, pick].sum(),
                den.sum(), several_wrong, *(num.sum() for num in nums), accepted))])
            with np.errstate(invalid="ignore", divide="ignore"):
                rates_mine.append([f"{num.sum() / den.sum():.4e}" for num in nums])
                bounds_mine.append([f"{b:.4e}" for num in nums for b in interval(num, den)])
            exact_mine.append([f"{b:.4e}" for k in (*(num.sum() for num in nums), accepted)
                               for b in exact_interval(int(k), int(den.sum()))])
            silent_several = int((kind["silent"][:, pick] & multiple[:, pick]).sum())
            extra_mine.append(f"{silent_several / several_wrong * Q if several_wrong else 0:.2f}")
    rows = table(run / "by_time.csv")
    counts = ("rule", "tau", "transforms", "with_2_or_more_events", "events_but_correct_output",
              "wrong_outputs", "with_2_or_more_wrong", *kinds, "accepted_wrong")
    report.equal("by_time.csv, counts", counts_mine, [[r[c] for c in counts] for r in rows])
    report.equal("by_time.csv, rates", rates_mine, [[r[f"{k}_rate"] for k in kinds] for r in rows])
    report.equal("by_time.csv, 95 % intervals", bounds_mine,
                 [[r[f"{k}_{e}"] for k in kinds for e in ("lo", "hi")] for r in rows])
    report.equal("by_time.csv, exact 95 % intervals", exact_mine,
                 [[r[f"{k}_exact_{e}"] for k in (*kinds, "accepted") for e in ("lo", "hi")]
                  for r in rows])
    report.equal("by_time.csv, silent per output with two or more wrong coefficients, times q",
                 extra_mine, [r["silent_per_output_with_2_or_more_wrong_times_q"] for r in rows])

    # repair values against the alphabet and the sums of two of its values
    values = alphabet()
    pairs = np.unique((values[:, None] + values[None, :]) % Q)
    mine = []
    for label, pick in [*((str(t), records["tau"] == t) for t in taus),
                        ("all", np.ones(total, dtype=bool))]:
        value = records["value_all"][pick]
        code = outcomes["all"][pick]
        single, alphabetic = np.isin(value, values), np.isin(value, pairs)
        right = code == OUTCOMES.index("repaired")
        bad = code == OUTCOMES.index("wrong_repair")
        mine.append([label, *(str(int(np.count_nonzero(v))) for v in (
            right, right & ~single, right & ~single & ~alphabetic,
            bad, bad & single, bad & (single | alphabetic)))])
    columns = ("tau", "repaired", "value_outside_A", "value_outside_A_and_A_plus_A",
               "repaired_wrongly", "wrong_value_in_A", "wrong_value_in_A_or_A_plus_A")
    report.equal("repair_values.csv", mine, [[r[c] for c in columns]
                                              for r in table(run / "repair_values.csv")])

    # summary lines of the log
    log = ROOT / f"logs/E21.1/E21.1_{run.name}.log"
    text = log.read_text() if log.is_file() else ""
    patterns = [r"outputs with three or more wrong coefficients: (\d+)$",
                r"of them repaired wrongly: (\d+), (\S+) \(exact 95 %: (\S+) to (\S+)\), "
                r"expected at N/q\^2: (\S+)$",
                r"outputs with four or more wrong coefficients: (\d+), (.+), "
                r"upper limit \(95 %\) (\S+)$",
                r"transforms with events and a correct output, by time: ([\d ]+)$",
                r"largest share of transforms with events and a correct output: (\S+)$",
                r"two wrong coefficients silent under rule s0: (\d+) of (\d+)$"]
    theirs = []
    for pattern in patterns:
        found = re.search(pattern, text, re.M)
        theirs += list(found.groups()) if found else ["missing"]
    three, four, two = weight >= 3, weight >= 4, weight == 2
    fakes = int(np.count_nonzero(outcomes["all"][three] == OUTCOMES.index("wrong_repair")))
    clean_four = int(np.count_nonzero(outcomes["all"][four] == OUTCOMES.index("silent")))
    hidden_by_time = hidden.sum(axis=0)
    # share among the transforms of that time with at least one event
    with_events_by_time = (events > 0).reshape(shape).sum(axis=2).sum(axis=0)
    mine = [str(int(three.sum())), str(fakes), f"{fakes / three.sum():.3e}",
            *(f"{b:.3e}" for b in exact_interval(fakes, int(three.sum()))),
            f"{three.sum() * N / Q ** 2:.2f}", str(int(four.sum())),
            "none returned clean" if clean_four == 0 else f"{clean_four} returned clean",
            f"{exact_interval(clean_four, int(four.sum()))[1]:.2e}",
            " ".join(str(int(c)) for c in hidden_by_time),
            f"{(hidden_by_time / np.maximum(with_events_by_time, 1)).max():.2e}",
            str(int(np.count_nonzero(outcomes["s0"][two] == OUTCOMES.index("silent")))),
            str(int(two.sum()))]
    report.equal("summary lines of the log", mine, theirs)
    silent = int(np.count_nonzero(outcomes["all"] == OUTCOMES.index("silent")))
    return {"G4_no_silent_wrong_output": silent == 0}


# ---- E: circuit ----------------------------------------------------------------------------

def own_syndromes(rng):
    """Vectors of this script: one, two and three wrong coefficients, near misses, uniform."""
    values = alphabet()
    pack = []

    def add(coordinates, errors):
        z = ROOT_OF[coordinates]
        pack.append(np.stack([(errors * pow_z).sum(axis=1) % Q for pow_z in
                              (np.ones_like(z), z, z * z % Q)], axis=1))

    for _ in range(2):                       # every coordinate, any value
        add(np.arange(N)[:, None], rng.integers(1, Q, (N, 1)))
    pairs = np.array([rng.choice(N, 2, replace=False) for _ in range(600)])
    errors = rng.choice(values, (600, 2))
    errors[:300, 1] = Q - errors[:300, 0]    # half of the pairs cancel in s0
    add(pairs, errors)
    for power in (1, 2):                     # s0 = 0 and s1 = 0, then s0 = 0 and s2 = 0
        triples = np.array([rng.choice(N // 2, 3, replace=False) for _ in range(150)])
        z = ROOT_OF[triples] if power == 1 else ROOT_OF[triples] ** 2 % Q
        null = np.stack([z[:, 1] - z[:, 2], z[:, 2] - z[:, 0], z[:, 0] - z[:, 1]], axis=1)
        add(triples, null * rng.integers(1, Q, (150, 1)) % Q)
    a = rng.integers(1, Q, N)                # right root, wrong s2
    pack.append(np.stack([a, a * ROOT_OF % Q, rng.integers(0, Q, N)], axis=1))
    corner = np.array([[0, 0, 0], [0, 0, 1], [0, 1, 0], [1, 0, 0], [1, 1, 1], [1, 1, 0], [1, 0, 1],
                       [Q - 1, Q - 1, Q - 1], [0, Q - 1, Q - 1]])
    pack += [corner, rng.integers(0, Q, (600, 3))]
    return np.concatenate(pack)


def own_outputs(rng, pool):
    """Complete outputs of the converter-level model, some with errors added by hand."""
    y, x = [], []

    def take(keep, limit):
        for mine, outs, ins in pool:
            for c in np.flatnonzero(keep(mine))[:max(limit, 0)]:
                y.append(outs[:, c].astype(np.int64))
                x.append(ins[:, c].astype(np.int64))
                limit -= 1

    take(lambda m: m["outcome_all"] == OUTCOMES.index("wrong_repair"), 3)
    take(lambda m: m["outcome_s0"] == OUTCOMES.index("silent"), 3)
    take(lambda m: m["weight"] == 1, 3)
    take(lambda m: (m["weight"] == 2) & (m["s0"] != 0), 2)
    take(lambda m: m["weight"] >= 10, 2)
    start = len(y)
    take(lambda m: m["weight"] == 0, 5)
    values = alphabet()
    i, j, k = rng.choice(N, 3, replace=False)
    y[start + 1][i] += int(rng.integers(1, Q))
    a = int(rng.choice(values))
    y[start + 2][[i, j]] += [a, Q - a]
    y[start + 3][[i, j]] += rng.choice(values, 2)
    z = ROOT_OF[[i, j, k]]
    y[start + 4][[i, j, k]] += (z[[1, 2, 0]] - z[[2, 0, 1]]) * a % Q
    return np.array(y) % Q, np.array(x)


def syndromes_of(y, x):
    return (y @ REFERENCES.T - N * x) % Q


def check_circuit(report, config, records, run, pool, scratch):
    report.say("E. circuit")
    rng = np.random.default_rng(SEED)
    vectors = own_syndromes(rng)
    write_words(scratch / "syndromes.hex", vectors @ np.array([1 << 26, 1 << 13, 1]), 10)
    y, x = own_outputs(rng, pool)
    write_words(scratch / "y.hex", y)
    write_words(scratch / "x.hex", x)
    for rule in RULES:
        lines, strange = simulate(rule, "decision", scratch, 1, VEC=scratch / "syndromes.hex")
        report.equal(f"own syndromes through the RTL, rule {rule}: verdict, place, value, clocks",
                     expected_lines(rule, *vectors.T), lines)
        lines, more = simulate(rule, "chain", scratch, len(y), Y=scratch / "y.hex",
                               X=scratch / "x.hex")
        report.equal(f"own complete outputs through the RTL, rule {rule}",
                     expected_lines(rule, *syndromes_of(y, x).T, "chain"), lines)
        report.count(f"own simulations, unexpected lines, rule {rule}", len(vectors) + len(y),
                     strange + more)
    for mode, name in MODES.items():
        lines, strange = simulate("all", "back_to_back", scratch, len(y), Y=scratch / "y.hex",
                                  X=scratch / "x.hex", MODE=mode)
        wanted = expected_lines("all", *syndromes_of(y, x).T, "back_to_back")
        check_back_to_back(report, f"own outputs back to back, rule all, {name}", wanted, lines,
                           mode)
        report.count(f"own outputs back to back, {name}: unexpected lines", len(y), strange)

    # the vectors of the run
    packed = words(run / "rtl/syndromes.hex")
    given = np.stack([packed >> 26, (packed >> 13) & 8191, packed & 8191], axis=1)
    cases = config["CHAIN_CASES"]
    chain_y = words(run / "rtl/chain_y.hex").reshape(cases, N)
    chain_x = words(run / "rtl/chain_x.hex").reshape(cases, 3)
    chain = syndromes_of(chain_y, chain_x)
    tests = {"decision": given, "complete output": chain, "back to back": chain,
             "netlist, complete output": chain}
    files = {"decision": {"VEC": run / "rtl/syndromes.hex"},
             "chain": {"Y": run / "rtl/chain_y.hex", "X": run / "rtl/chain_x.hex"}}
    seen = {}
    for rule in RULES:
        for test, bench in (("decision", "decision"), ("complete output", "chain")):
            text = (run / f"rtl/{bench}_{rule}.txt").read_text()
            lines, strange = verdict_lines(text, LETTER[bench])
            wanted = expected_lines(rule, *tests[test].T, bench)
            report.equal(f"rtl/{bench}_{rule}.txt: verdict, place, value, clocks", wanted, lines)
            report.equal(f"rtl/{bench}_{rule}.txt against a repeated simulation", lines,
                         simulate(rule, bench, scratch, cases, **files[bench])[0])
            report.count(f"rtl/{bench}_{rule}.txt: unexpected lines", len(tests[test]), strange)
            seen[rule, test] = lines
        for mode, name in MODES.items():
            text = (run / f"rtl/back_to_back_{rule}_{mode}.txt").read_text()
            lines, strange = verdict_lines(text, "C")
            report.equal(f"rtl/back_to_back_{rule}_{mode}.txt against a repeated simulation", lines,
                         simulate(rule, "back_to_back", scratch, cases, MODE=mode,
                                  **files["chain"])[0])
            report.count(f"rtl/back_to_back_{rule}_{mode}.txt: unexpected lines", cases, strange)
            if rule == "all":
                check_back_to_back(report, f"rtl/back_to_back_all_{mode}.txt",
                                   expected_lines(rule, *chain.T, "back_to_back"), lines, mode)
            seen[rule, "back to back", name] = lines
        text = (run / f"rtl/gate_chain_{rule}.txt").read_text()
        lines, strange = verdict_lines(text, "C")
        report.equal(f"rtl/gate_chain_{rule}.txt: verdict, place, value, clocks",
                     expected_lines(rule, *chain.T, "chain"), lines)
        report.count(f"rtl/gate_chain_{rule}.txt: unexpected lines", cases, strange)
        seen[rule, "netlist, complete output"] = lines

    # the groups of the table, in the order of the vectors
    rows = table(run / "rtl.csv")
    groups = expected_groups(config, records)
    groups = [[r, *g] for r in RULES for g in groups]
    groups += [[r, "netlist, complete output", "all cases", cases] for r in RULES]
    report.equal("rtl.csv, groups and their sizes", groups,
                 [[r["rule"], r["test"], r["vectors"], int(r["count"])] for r in rows])
    mine, position, content, expected_faults = [], {}, [], 0
    for r in rows:
        key = r["rule"], r["test"], r["vectors"]
        key = key if key in seen else key[:2]
        start = position.get(key, 0)
        part = slice(start, start + int(r["count"]))
        position[key] = part.stop
        lines, s = seen[key][part], tests[r["test"]][part]
        wanted = expected_lines(r["rule"], *s.T)[:, :3]
        mismatches = np.count_nonzero((lines[:, :3] != wanted[:len(lines)]).any(axis=1))
        verdicts = np.bincount(lines[:, 0], minlength=3)
        clocks = lines[:, 3]
        mine.append([str(v) for v in (*verdicts, mismatches, clocks.min(), clocks.max())])
        if key[:2] == ("s0", "back to back"):  # the fault of the first version, not a failure
            expected_faults += mismatches
            mine[-1].append("expected")
        else:
            mine[-1].append(str(mismatches == 0))
        if r["rule"] == "all":
            content.append((len(s), group_differs(config, records, r["vectors"], s)))
    columns = (*VERDICTS, "mismatches", "cycles_min", "cycles_max")
    report.equal("rtl.csv, verdicts, mismatches, clocks", [m[:-1] for m in mine],
                 [[r[c] for c in columns] for r in rows])
    report.count("rule s0 back to back shows the fault of the first version", 1,
                 int(expected_faults == 0))
    report.count("vectors of a group are of the kind that it names", sum(c[0] for c in content),
                 sum(c[1] for c in content))
    report.equal("vectors in the groups", [len(tests[k[1]]) for k in position],
                 list(position.values()))
    gates = {"G5_circuit_equals_model": all(m[-1] != "False" for m in mine)}
    return gates, (y, x)


def expected_groups(config, records):
    weight, verdict = records["weight"], records["verdict_all"]
    groups = []
    for label, low, high in config["WEIGHT_CLASSES"]:
        counts = np.bincount(verdict[(weight >= low) & (weight <= high)], minlength=3)
        sizes = np.minimum(counts, config["VEC_PER_CLASS"])
        groups += [["decision", f"transforms, {label} wrong, {name}", int(size)]
                   for name, size in zip(VERDICTS, sizes) if size]
    zero = int(np.count_nonzero((weight != 0) & (records["s0"] == 0)))
    groups += [["decision", "transforms, wrong with s0 = 0", min(zero, config["VEC_ZERO_S0"])],
               ["decision", "one wrong coefficient", config["VEC_SINGLE"]],
               ["decision", "s0 = s1 = 0, s2 nonzero", config["VEC_PARTIAL"]],
               ["decision", "s0 = s2 = 0, s1 nonzero", config["VEC_PARTIAL"]],
               ["decision", "uniform syndromes", config["VEC_RANDOM"]]]
    groups += [["complete output", name, config["CHAIN_CASES"] // 6] for name in
               ("no error", "one", "pair that cancels in s0", "pair", "s0 = s1 = 0", "drift")]
    return groups + [["back to back", name, config["CHAIN_CASES"]] for name in MODES.values()]


def group_differs(config, records, name, s):
    """Number of syndromes that do not belong to the group."""
    zero = s == 0
    verdict, where, _, _ = decide(*s.T)
    if name == "one wrong coefficient":      # every coordinate equally often
        return int(np.abs(np.bincount(where[where >= 0], minlength=N) - len(s) // N).sum())
    if name in ("s0 = s1 = 0, s2 nonzero", "s0 = s1 = 0"):
        return int(np.count_nonzero(~(zero[:, 0] & zero[:, 1] & ~zero[:, 2])))
    if name == "s0 = s2 = 0, s1 nonzero":
        return int(np.count_nonzero(~(zero[:, 0] & ~zero[:, 1] & zero[:, 2])))
    if name == "pair that cancels in s0":
        return int(np.count_nonzero(~(zero[:, 0] & ~zero[:, 1])))
    if name == "pair":
        return int(np.count_nonzero(zero[:, 0] | (verdict["all"] != REJECTED)))
    if name == "no error":
        return int(np.count_nonzero(~zero.all(axis=1)))
    if name == "one":
        return int(np.count_nonzero(verdict["all"] != CORRECTED))
    weight = records["weight"]
    named = re.fullmatch(r"transforms, (\S+) wrong, (\w+)", name)
    if named:
        low, high = next(c[1:] for c in config["WEIGHT_CLASSES"] if c[0] == named[1])
        of_kind = ((weight >= low) & (weight <= high)
                   & (records["verdict_all"] == VERDICTS.index(named[2])))
    elif name == "transforms, wrong with s0 = 0":
        of_kind = (weight != 0) & (records["s0"] == 0)
    else:                                    # uniform syndromes, outputs of the crossbar model
        return 0
    known = np.zeros(int(of_kind.sum()), dtype=np.int64)
    for r in ("s0", "s1", "s2"):
        known = known * Q + records[r][of_kind]
    return int(np.count_nonzero(~np.isin(s @ np.array([Q * Q, Q, 1]), known)))


# ---- F: implementation ---------------------------------------------------------------------

def synthesis_figures(text):
    area = re.search(r"Chip area for module .*: ([\d.]+)", text)[1]
    cells = re.search(r"Number of cells: +(\d+)", text)[1]
    flops = sum(int(n) for n in re.findall(r"sky130_fd_sc_hd__(?:df|edf|sdf)\w+ +(\d+)", text))
    isolation = sum(int(n) for n in re.findall(r"sky130_fd_sc_hd__lpflow\w+ +(\d+)", text))
    return [f"{float(area):.4f}", cells, str(flops), str(isolation)]


def netlist_text(path):
    """Netlist without the comment that names the tool."""
    text = re.sub(r"/\*.*?\*/", "", Path(path).read_text(), flags=re.S)
    return [line.rstrip() for line in text.splitlines() if line.strip()]


def timing_figures(text):
    slack = re.search(r"worst slack max (-?[\d.]+)", text)[1]
    arrival = re.search(r"([\d.]+) +data arrival time", text)[1]
    return [f"{float(slack):.4f}", f"{float(arrival):.4f}"]


def power_of(text):
    """Total power and the share of the sequential cells."""
    total = float(re.search(r"^Total +\S+ +\S+ +\S+ +(\S+)", text, re.M)[1])
    sequential = float(re.search(r"^Sequential +\S+ +\S+ +\S+ +(\S+)", text, re.M)[1])
    return total, sequential / total


def slack_of(netlist, clock, scratch, io=False):
    """Setup slack and longest path between registers, or also from inputs and to outputs."""
    script = (f"read_liberty {LIBERTY}\nread_verilog {netlist}\nlink_design protection_top\n"
              f"create_clock -name clk -period {clock} [get_ports clk]\n")
    if io:
        script += ("set_input_delay 0 -clock clk [delete_from_list [all_inputs] [get_ports clk]]\n"
                   "set_output_delay 0 -clock clk [all_outputs]\n")
    (scratch / "timing.tcl").write_text(
        script + "report_checks -path_delay max -digits 4\nreport_worst_slack -max -digits 4\n")
    return timing_figures(tool("sta", "-no_splash", "-exit", scratch / "timing.tcl"))


def header_area(rule, lines, clock, scratch):
    """Area and slack when the leading comment of modmul_const.v has so many lines."""
    tree = scratch / f"header_{rule}_{lines}"
    text = (ROOT / UNITS[1]).read_text().split("\n")
    first = next(i for i, line in enumerate(text) if not line.startswith("//"))
    (tree / UNITS[1]).parent.mkdir(parents=True, exist_ok=True)
    (tree / UNITS[1]).write_text("//\n" * lines + "\n".join(text[first:]))
    for name in (*TABLES.values(), LIBERTY, CHECKER[rule], UNITS[0], UNITS[2]):
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        (tree / name).symlink_to(ROOT / name)
    script = (ROOT / f"synth/E21.1/protection_{rule}.ys").read_text().replace(OUT + "/", "")
    (tree / "run.ys").write_text(script)
    tool("yosys", "-q", "run.ys", cwd=tree)
    area = synthesis_figures((tree / f"protection_{rule}_stat.txt").read_text())[0]
    return [area, slack_of(tree / f"protection_{rule}.v", clock, scratch)[0]]


def check_implementation(report, config, run, scratch, own):
    report.say("F. implementation")
    clock = config["CLOCK_NS"]
    rows = table(run / "implementation.csv")
    tags = ["no error", "one wrong coefficient", "a pair that cancels in s0",
            "a pair that does not cancel"]
    y = np.stack([words(run / f"rtl/transaction{i}_y.hex") for i in range(4)])
    x = np.broadcast_to(words(run / "rtl/transaction_x.hex"), (4, 3))
    s = syndromes_of(y, x)
    errors = (y - y[0]) % Q
    report.equal("transactions: wrong coefficients", [0, 1, 2, 2], np.count_nonzero(errors, axis=1))
    report.equal("transactions: the wrong coefficient is at coordinate 37", [37],
                 np.flatnonzero(errors[1]))
    report.equal("transactions: output without an error, pair that cancels, pair that does not",
                 [True, True, False], [not s[0].any(), s[2, 0] == 0, s[3, 0] == 0])

    mine, slack_met = [], []
    for rule in RULES:
        script = (ROOT / f"synth/E21.1/protection_{rule}.ys").read_text()
        report.equal(f"RTL files in the synthesis script, rule {rule}",
                     sorted([CHECKER[rule], *UNITS]),
                     sorted(re.findall(r"\S+\.v\b", script.split("hierarchy")[0])))
        (scratch / f"{rule}.ys").write_text(script.replace(OUT + "/", f"{scratch}/"))
        tool("yosys", "-q", scratch / f"{rule}.ys")
        netlist = scratch / f"protection_{rule}.v"
        figures = synthesis_figures((scratch / f"protection_{rule}_stat.txt").read_text())
        report.equal(f"synthesis repeated, rule {rule}: area, cells, flip-flops, isolation",
                     figures,
                     synthesis_figures((ROOT / OUT / f"protection_{rule}_stat.txt").read_text()))
        report.equal(f"synthesis repeated, rule {rule}: lines of the netlist",
                     netlist_text(netlist), netlist_text(ROOT / OUT / f"protection_{rule}.v"))

        timing = slack_of(netlist, clock, scratch)
        report.equal(f"timing repeated, rule {rule}: slack, longest path", timing,
                     timing_figures((ROOT / OUT / f"timing_{rule}.txt").read_text()))
        with_io = slack_of(netlist, clock, scratch, io=True)
        report.equal(f"timing with inputs and outputs repeated, rule {rule}", with_io,
                     timing_figures((ROOT / OUT / f"timing_io_{rule}.txt").read_text()))
        slack_met += [float(timing[0]) >= 0, float(with_io[0]) >= 0]
        if rule == "s0":
            report.equal("rule s0 has the area and the slack of E5.1", [E51_AREA, E51_SLACK],
                         [figures[0], timing[0]])

        cases = config["CHAIN_CASES"]
        lines = simulate(rule, "chain", scratch, cases, netlist, Y=run / "rtl/chain_y.hex",
                         X=run / "rtl/chain_x.hex")[0]
        report.equal(f"rtl/gate_chain_{rule}.txt against a simulation of this netlist",
                     verdict_lines((run / f"rtl/gate_chain_{rule}.txt").read_text(), "C")[0], lines)
        y, x = own
        lines = simulate(rule, "chain", scratch, len(y), netlist, Y=scratch / "y.hex",
                         X=scratch / "x.hex")[0]
        report.equal(f"own complete outputs through this netlist, rule {rule}",
                     expected_lines(rule, *syndromes_of(y, x).T, "chain"), lines)

        # the netlist of this synthesis, simulated without cell delays
        tool("iverilog", "-g2012", "-DFUNCTIONAL", "-o", scratch / "netlist",
             "tb/E21.1/tb_transaction.v", netlist, *CELLS)
        wanted = expected_lines(rule, *s.T, "chain")
        load = (f"read_liberty {LIBERTY}\nread_verilog {netlist}\nlink_design protection_top\n"
                f"create_clock -name clk -period {clock} [get_ports clk]\n")
        for i, tag in enumerate(tags):
            text = tool("vvp", scratch / "netlist", f"+Y={run / f'rtl/transaction{i}_y.hex'}",
                        f"+X={run / 'rtl/transaction_x.hex'}", f"+VCD={scratch / 'activity.vcd'}")
            verdict, cycles = re.search(r"^T (\w+) (\d+)$", text, re.M).groups()
            report.equal(f"netlist, rule {rule}, {tag}: verdict, clocks",
                         [VERDICTS[wanted[i, 0]], str(wanted[i, 3])], [verdict, cycles])
            (scratch / "power.tcl").write_text(
                load + f"read_vcd -scope tb_transaction/DUT {scratch / 'activity.vcd'}\n"
                "report_power -digits 6\n")
            power, share = power_of(tool("sta", "-no_splash", "-exit", scratch / "power.tcl"))
            stored = power_of((ROOT / OUT / f"protection_{rule}_power_{i}.txt").read_text())
            report.equal(f"power repeated, rule {rule}, {tag}: total, sequential share",
                         [power, share], stored)
            energy = power * int(cycles) * clock
            mine.append([rule, *figures, *timing, with_io[0], tag, verdict, cycles,
                         f"{power * 1e3:.6f}", f"{share:.4f}", f"{energy:.3f}"])
        (scratch / "activity.vcd").unlink()
    columns = ("rule", "area_um2", "cells", "flip_flops", "isolation_cells", "setup_slack_ns",
               "worst_path_ns", "setup_slack_with_io_ns", "output", "verdict", "cycles", "power_mW",
               "sequential_share", "energy_nJ")
    report.equal("implementation.csv", mine, [[r[c] for c in columns] for r in rows])

    rows = table(run / "mapping.csv")
    mine = [[rule, str(n), *header_area(rule, n, clock, scratch)] for rule in RULES
            for n in config["HEADER_LINES"]]
    report.equal("mapping.csv, area and slack with headers of other lengths", mine,
                 [[r[c] for c in ("rule", "header_lines", "area_um2", "setup_slack_ns")]
                  for r in rows])
    return {"G6_setup_met": all(slack_met)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="results/E21.1/<run>")
    run = Path(parser.parse_args().run).resolve()
    os.chdir(ROOT)
    run = Path(os.path.relpath(run))         # the testbenches take file names of 128 characters
    target = run / "independent_check.txt"
    target.unlink(missing_ok=True)
    stored = json.loads((run / "config.json").read_text())
    config = stored["config"]
    with np.load(run / "records/transforms.npz") as archive:
        records = {name: archive[name] for name in archive.files}

    report = Report()
    report.say(f"E21.1 independent check of {run.name}")
    check_plan(report, stored, run)
    gates = check_exact(report, stored, run)
    pool = check_transforms(report, config, records, run.name.endswith("_smoke"))
    gates.update(check_records(report, config, records, run))
    with tempfile.TemporaryDirectory() as folder:
        circuit, own = check_circuit(report, config, records, run, pool, Path(folder))
        gates.update(circuit)
        gates.update(check_implementation(report, config, run, Path(folder), own))
    report.say("gates")
    for name in sorted(set(gates) | set(stored["gates"])):
        report.equal(name, [True, True], [bool(gates.get(name)), stored["gates"].get(name)])
    report.say(f"R3 independent check: {'PASS' if report.passed else 'FAIL'}")
    target.write_text("\n".join(report.lines) + "\n")
    sys.exit(0 if report.passed else 1)


if __name__ == "__main__":
    main()
