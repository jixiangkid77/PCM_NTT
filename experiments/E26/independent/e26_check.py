"""Independent check of E26, from the protocol, the plan and the outputs of a run.

The decisions of both rules are repeated with decoders of this script, the syndromes of every
complete output are formed again from its coefficients, the outputs of the crossbar are classified
from their true errors, the digital transform is repeated as a product with the matrix, and every
table of the run is formed again from the simulation outputs, the statistics, timing and power
reports and the tables of E10 and E21.1. No code of the experiment is imported, and nothing is
simulated or synthesised again. With --selftest I plant one error at a time in copies of the run
held in memory, and each must be caught.

    python -B experiments/E26/independent/e26_check.py --run results/E26/<run> [--selftest]
"""
import argparse
import ast
import csv
import hashlib
import io
import json
import os
import re
import runpy
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
PLAN = "experiments/E26/E26_config.py"
TABLES = {"tab_inv": "rtl/E5.1/tab_inv.hex", "tab_g": "rtl/E5.1/tab_g.hex",
          "tab_tw": "rtl/E26/tab_tw.hex"}
OUT = "synth/E26/out"
CONSTRAINTS = "synth/E26/abc_constraints.txt"    # drive and load at the ports for abc
E21_CLOCK = "synth/E26/out/clock_net_E21_1.txt"   # the clock net of the checker of E21.1
SCRIPTS = "synth/E26"                            # written by the run, like its reports
TYPICAL = "synth/sky130_fd_sc_hd__tt_025C_1v80.lib"      # typical corner: 25 C, 1.80 V
SLOW_CORNER = "synth/sky130_fd_sc_hd__ss_100C_1v60.lib"  # slow corner: ss, 100 C, 1.60 V

N, Q, OMEGA = 256, 7681, 5685
CHECKERS = {"checker3": 3, "checker4": 4}    # design and number of references
DESIGNS = [*CHECKERS, "ntt"]
BUILDS = ["gated", "ungated"]
LEVELS = {"RTL": "rtl", "netlist": "netlist"}    # column of rtl.csv, part of the file names
CADENCES = ["slow", "fast"]
CLEAN, CORRECTED, REJECTED = 0, 1, 2
VERDICTS = ["clean", "corrected", "rejected"]
OUTCOMES = ["correct_output", "repaired", "rejected", "silent", "wrong_repair", "false_alarm"]
DRIFT_SETS = ["crossbar model, wrong", "crossbar model, right"]
COUNTS = ["count", "clean", "corrected", "rejected", "two_corrected", "mismatches", "latency_min",
          "latency_max", "cycles", "cycles_waited"]
KEY = ["design", "build", "model", "test", "cadence", "vectors"]

# the activity inputs power_<R>_<k>, numbered as the run numbers them (I read the numbers from the
# inputs and from the verdicts that each window prints), and the windows of each checker
KINDS = ["no error", "one wrong coefficient", "a pair that cancels in s0",
         "a pair that does not cancel", "three wrong coefficients, values in A",
         "two wrong coefficients, values in A", "two wrong coefficients of any value"]
WINDOWS = {"checker3": [(0, "slow"), (0, "fast"), (1, "slow"), (1, "fast"), (2, "slow"),
                        (3, "slow"), (4, "slow")],
           "checker4": [(0, "slow"), (0, "fast"), (1, "slow"), (1, "fast"), (2, "slow"),
                        (5, "slow"), (5, "fast"), (6, "slow"), (4, "slow")]}
# the outputs of E21.1 by number of wrong coefficients, each with the window of its kind
E21_CLASSES = {"0": 0, "1": 1, "2": {"checker3": 3, "checker4": 5}, "3": 4, "4-9": 4, "10+": 4}
NTT_WINDOW = "transforms back to back"
# load, 8 stages of N/2 butterflies, 5 cycles to the last write, the output register, read-out
NTT_LATENCY = N // 2 + 8 * N // 2 + 5 + 1 + N // 2
CLOCK_GATES = {"checker3": 2, "checker4": 2, "ntt": N + 2}  # gated builds; one per storage word,
                                                            # one for the datapath, one for control
LONGEST = {"checker3": 389, "checker4": 533}  # G4 by design: the longest decision and one cycle
WORD_BITS, GROUP_WORDS = 13, 16               # the write data reach each group of 16 words of the
                                              # gated transform through one buffer per bit

# sets of syndromes of a fixed size, and the parameter of the plan that sets it
FIXED_SETS = {"one wrong coefficient": "VEC_SINGLE", "s0 = s1 = 0, s2 nonzero": "VEC_PARTIAL",
              "s0 = s2 = 0, s1 nonzero": "VEC_PARTIAL", "uniform syndromes": "VEC_RANDOM",
              "s0 s2 = s1^2, t no coordinate": "VEC_CORNER"}
FOUR_SETS = {"two wrong coefficients, values in A": "VEC_PAIRS",
             "two wrong coefficients that cancel in s0": "VEC_PAIRS",
             "two wrong coefficients of any value": "VEC_PAIRS",
             "three wrong coefficients, values in A": "VEC_PAIRS",
             "one error in s0 to s2, not in s3": "VEC_CORNER",
             "s0 = s1 = s2 = 0, s3 nonzero": "VEC_CORNER", "a double root": "VEC_CORNER"}


class Report:
    """One line per item: what is compared, how many values, how many differ, PASS or FAIL."""

    def __init__(self, quiet=False):
        self.lines, self.failed, self.items, self.quiet = [], [], 0, quiet

    @property
    def passed(self):
        return not self.failed

    def say(self, line):
        self.lines.append(line)
        if not self.quiet:
            print(line, flush=True)

    def count(self, text, values, differ, detail="", may_be_empty=False):
        good = differ == 0 and (values > 0 or may_be_empty)
        self.items += 1
        if not good:
            self.failed.append(text)
        self.say(f"  {text:<88s} {values:>9d} values, {differ:>7d} differ  "
                 f"{'PASS' if good else 'FAIL'}" + (f"  ({detail})" if detail else ""))

    def equal(self, text, mine, theirs, detail="", may_be_empty=False):
        values, differ, first = difference(mine, theirs)
        self.count(text, values, differ, detail or first, may_be_empty)
        return differ

    def close(self, text, mine, theirs, tolerance, detail=""):
        """Numbers that agree within the rounding of the printed values."""
        a, b = np.asarray(mine, dtype=float), np.asarray(theirs, dtype=float)
        if a.shape != b.shape:
            size = max(a.size, b.size, 1)
            self.count(text, size, size, f"shapes {a.shape} and {b.shape}")
            return size
        gap = np.abs(a - b)
        over = ~(gap <= np.broadcast_to(np.asarray(tolerance, dtype=float), gap.shape))  # NaN fails
        differ = int(np.count_nonzero(over))
        if differ and not detail:
            at = np.unravel_index(int(np.argmax(over)), gap.shape)
            detail = f"first at {tuple(int(i) for i in at)}: mine {a[at]:.7g}, run {b[at]:.7g}"
        elif not detail and gap.size:
            detail = f"largest deviation {gap.max():.2g}"
        self.count(text, a.size, differ, detail)
        return differ

    def same(self, text, arrays):
        """The first of several arrays against each of the others."""
        first, rest = arrays[0], arrays[1:]
        if all(np.shape(a) == np.shape(first) for a in rest):
            self.equal(text, np.stack([first] * len(rest)), np.stack(rest))
        else:
            self.count(text, len(rest), sum(np.shape(a) != np.shape(first) for a in rest),
                       "shapes differ")


def difference(mine, theirs):
    """Values compared, values that differ, and the first difference."""
    a, b = np.asarray(mine), np.asarray(theirs)
    if a.shape != b.shape:
        size = max(a.size, b.size, 1)
        return size, size, f"shapes {a.shape} and {b.shape}"
    unequal = a != b
    differ = int(np.count_nonzero(unequal))
    if not differ:
        return a.size, 0, ""
    at = tuple(int(i) for i in np.argwhere(unequal)[0])
    return a.size, differ, f"first at {at}: mine {a[at]}, run {b[at]}"


# ---- arithmetic modulo q -------------------------------------------------------------------

POWERS = np.array([pow(OMEGA, t, Q) for t in range(N)], dtype=np.int64)      # omega^t
ROOT_OF = POWERS[-np.arange(N) % N]                                         # z_i = omega^-i
ROOT_SQUARED = ROOT_OF * ROOT_OF % Q
REFERENCES = POWERS[-np.outer(np.arange(4), np.arange(N)) % N]              # z_i^r, r < 4
W = POWERS[np.outer(np.arange(N), np.arange(N)) % N]                        # omega^(jk)
INVERSE = np.array([0] + [pow(v, Q - 2, Q) for v in range(1, Q)], dtype=np.int64)
POSITION = np.full(Q, -1, dtype=np.int64)
POSITION[ROOT_OF] = np.arange(N)                                            # i of z_i, else -1
ALPHABET = np.array(sorted({pow(2, k, Q) for k in range(25)}
                          | {Q - pow(2, k, Q) for k in range(25)}))
IN_A = np.zeros(Q, dtype=bool)
IN_A[ALPHABET] = True


def pow_mod(values, exponent):
    out = np.ones_like(values)
    for _ in range(exponent):
        out = out * values % Q
    return out


def syndromes_of(y, x, references):
    """s_r = sum_i z_i^r y_i - N x_r: the outputs of W x drop out and the errors remain."""
    return (y @ REFERENCES[:references].T - N * x) % Q


def locator(s):
    """D = s0 s2 - s1^2, sigma1 = (s0 s3 - s1 s2) / D and sigma2 = (s1 s3 - s2^2) / D (0 when
    D = 0)."""
    s0, s1, s2, s3 = s.T
    d = (s0 * s2 - s1 * s1) % Q
    return (d, (s0 * s3 - s1 * s2) % Q * INVERSE[d] % Q,
            (s1 * s3 - s2 * s2) % Q * INVERSE[d] % Q)


def two_errors(s):
    """Two errors from four syndromes: the roots z_i, z_j (i < j) of x^2 - sigma1 x + sigma2 among
    the omega^-j and the values a, b; pair is false unless D != 0 and there are exactly two
    roots."""
    s0, s1, s2, s3 = s.T
    d, sigma1, sigma2 = locator(s)
    first, last, roots = (np.zeros(len(s), dtype=np.int64) for _ in range(3))
    for start in range(0, len(s), 4096):
        part = slice(start, start + 4096)
        zero = (ROOT_SQUARED[None, :] - sigma1[part, None] * ROOT_OF[None, :]
                + sigma2[part, None]) % Q == 0
        roots[part] = zero.sum(axis=1)
        first[part] = np.argmax(zero, axis=1)
        last[part] = N - 1 - np.argmax(zero[:, ::-1], axis=1)
    pair = (d != 0) & (roots == 2)
    zi, zj = ROOT_OF[first], ROOT_OF[last]
    a = (s1 - zj * s0) % Q * INVERSE[(zi - zj) % Q] % Q
    b = (s0 - a) % Q
    return pair, first, last, a, b


def decide(s, references):
    """Verdict, errors, coordinate, value, second coordinate and value of each syndrome row.

    Three references, rule `all` of E21.1: all zero clean; s0 = 0 with another nonzero, or
    s0 s2 != s1^2, rejected; else t = s1 / s0 among the omega^-i: corrected at i by s0, or rejected.
    Four references, rule 5 of E27: all zero clean; s0 != 0, s0 s2 = s1^2 and s1 s3 = s2^2: one
    error, located as above; otherwise two errors from D, sigma1 and sigma2, corrected only if both
    values are nonzero and in the alphabet {+-2^k mod q, k = 0..24}.
    """
    s = np.asarray(s, dtype=np.int64).reshape(-1, references)
    s0, s1, s2 = s[:, 0], s[:, 1], s[:, 2]
    out = np.zeros((len(s), 6), dtype=np.int64)
    out[:, 0] = REJECTED
    out[~s.any(axis=1), 0] = CLEAN
    where = POSITION[s1 * INVERSE[s0] % Q]
    one = (s0 != 0) & ((s0 * s2 - s1 * s1) % Q == 0)
    if references == 4:
        s3 = s[:, 3]
        one &= (s1 * s3 - s2 * s2) % Q == 0
        pair, i, j, a, b = two_errors(s)
        double = s.any(axis=1) & ~one & pair & (a != 0) & (b != 0) & IN_A[a] & IN_A[b]
        out[double] = np.stack([np.full(len(s), CORRECTED), np.full(len(s), 2), i, a, j, b],
                               axis=1)[double]
    single = one & (where >= 0)
    out[single] = np.stack([np.full(len(s), CORRECTED), np.ones(len(s), dtype=np.int64), where, s0,
                            np.zeros(len(s), dtype=np.int64), np.zeros(len(s), dtype=np.int64)],
                           axis=1)[single]
    return out


def six(fields, references):
    """The fields of a result line in the layout of decide(): three references print verdict,
    coordinate and value only."""
    fields = np.asarray(fields, dtype=np.int64)
    if references == 4:
        return fields.reshape(-1, 6)
    fields = fields.reshape(-1, 3)
    out = np.zeros((len(fields), 6), dtype=np.int64)
    out[:, 0], out[:, 2], out[:, 3] = fields[:, 0], fields[:, 1], fields[:, 2]
    out[:, 1] = fields[:, 0] == CORRECTED
    return out


def outcomes_of(fields, e):
    """Outcome codes of outputs with true errors e (N x outputs) under the given verdicts."""
    n = len(fields)
    correction = np.zeros((N, n), dtype=np.int64)
    corrected = fields[:, 0] == CORRECTED
    inside = (fields[:, 2] < N) & ((fields[:, 1] != 2) | (fields[:, 4] < N))
    one = np.flatnonzero(corrected & inside)
    correction[fields[one, 2], one] = fields[one, 3]
    two = np.flatnonzero(corrected & inside & (fields[:, 1] == 2))
    correction[fields[two, 4], two] = fields[two, 5]
    right = (correction == e).all(axis=0) & inside
    faulty = (e != 0).any(axis=0)
    code = np.full(n, OUTCOMES.index("rejected"))
    code[(fields[:, 0] == CLEAN) & faulty] = OUTCOMES.index("silent")
    code[(fields[:, 0] == CLEAN) & ~faulty] = OUTCOMES.index("correct_output")
    code[corrected & faulty & right] = OUTCOMES.index("repaired")
    code[corrected & faulty & ~right] = OUTCOMES.index("wrong_repair")
    code[(fields[:, 0] != CLEAN) & ~faulty] = OUTCOMES.index("false_alarm")
    return code


# ---- files ---------------------------------------------------------------------------------

class Run:
    """The files of a run, read once; a planted copy replaces the text of one of them."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.name = self.folder.name
        self.texts, self.memo, self.records = {}, {}, None

    def path(self, name):
        return str(self.folder / name)

    def exists(self, path):
        return path in self.texts or (ROOT / path).is_file()

    def text(self, path):
        if path not in self.texts:
            self.texts[path] = (ROOT / path).read_text()
        return self.texts[path]

    def parsed(self, path, how, parser):
        if (path, how) not in self.memo:
            self.memo[path, how] = parser(self.text(path))
        return self.memo[path, how]

    def crossbar(self):
        if self.records is None:
            with np.load(ROOT / self.path("records/crossbar_outputs.npz")) as archive:
                self.records = {name: archive[name].astype(np.int64) for name in archive.files}
        return self.records

    def planted(self, path, change):
        copy = Run(self.folder)
        copy.texts = dict(self.texts)
        copy.memo = {k: v for k, v in self.memo.items() if k[0] != path}
        copy.records = self.records
        copy.texts[path], note = change(self.text(path))
        return copy, note


def table(run, path):
    return list(csv.DictReader(io.StringIO(run.text(path))))


def hex_words(text):
    return np.array([int(word, 16) for word in text.split()], dtype=np.int64)


def words(run, path, width=None):
    values = run.parsed(path, "hex", hex_words)
    return values if width is None else values.reshape(-1, width)


def packed_syndromes(run, path, references):
    """Syndrome words {s0, s1, ...}, 13 bits each, s0 in the highest bits."""
    packed = words(run, path)
    shifts = 13 * np.arange(references - 1, -1, -1)
    return (packed[:, None] >> shifts[None, :]) & 8191


def result_lines(run, path, shapes):
    """Integer fields of the lines of each leading letter, and the number of unexpected lines;
    the closing line of the simulator is skipped."""
    def parse(text):
        found, strange = {letter: [] for letter in shapes}, 0
        for line in text.splitlines():
            if not line.strip() or "$finish" in line:
                continue
            head, *rest = line.split()
            if head in shapes and len(rest) == shapes[head] and all(r.isdigit() for r in rest):
                found[head].append([int(r) for r in rest])
            else:
                strange += 1
        return ({k: np.array(v, dtype=np.int64).reshape(-1, shapes[k]) for k, v in found.items()},
                strange)
    return run.parsed(path, "lines " + json.dumps(shapes, sort_keys=True), parse)


def sha256(path):
    path = ROOT / path
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"


def expected_files(run):
    rtl = run.path("rtl")
    files = [run.path(f) for f in ("config.json", "rtl.csv", "outcomes.csv", "implementation.csv",
                                   "energy.csv", "comparison.csv", "records/crossbar_outputs.npz")]
    files += [PLAN, *TABLES.values(), CONSTRAINTS, E21_CLOCK, f"{SCRIPTS}/clock_net_E21_1.tcl",
              f"logs/E26/E26_{run.name}.log"]
    for design, references in CHECKERS.items():
        files += [f"{rtl}/{design}_{f}" for f in ("syndromes.hex", "sets.txt", "vectors_y.hex",
                                                   "vectors_x.hex", "drift_y.hex", "drift_x.hex",
                                                   "netlist_sets.txt", "netlist_vectors_y.hex",
                                                   "netlist_vectors_x.hex", "netlist_drift_y.hex",
                                                   "netlist_drift_x.hex")]
        files += [f"{rtl}/power_{references}_{kind}_{v}.hex" for kind, _ in WINDOWS[design]
                  for v in "xy"]
        for build in BUILDS:
            files.append(f"{rtl}/decide_{design}_{build}.txt")
            for level in LEVELS.values():
                files.append(f"{rtl}/stream_vectors_{design}_{level}_{build}.txt")
                files += [f"{rtl}/stream_drift_{design}_{level}_{build}_{c}.txt" for c in CADENCES]
    files += [f"{rtl}/ntt_x.hex", f"{rtl}/power_ntt_x.hex"]
    files += [f"{rtl}/ntt_{level}_{build}.txt" for level in LEVELS.values() for build in BUILDS]
    for design in DESIGNS:
        windows = len(WINDOWS.get(design, [None])) + 1
        for build in BUILDS:
            files += [f"{OUT}/{design}_{build}{f}" for f in (".v", "_stat.txt")]
            files += [f"{OUT}/timing{io_}_{design}_{build}.txt" for io_ in ("", "_io", "_slow_io")]
            files += [f"{SCRIPTS}/timing{io_}_{design}_{build}.tcl"
                      for io_ in ("", "_io", "_slow_io")]
            files += [f"{SCRIPTS}/{design}_{build}.ys"]
            files += [f"{SCRIPTS}/power_{design}_{build}_{k}.tcl" for k in range(windows)]
            files += [f"{OUT}/power_{design}_{build}_{k}.txt" for k in range(windows)]
            files += [f"{rtl}/power_{design}_{build}_{k}.txt" for k in range(windows)]
    return list(dict.fromkeys(files))


# ---- A: plan and tables --------------------------------------------------------------------

def check_plan(report, run, stored):
    report.say("A. plan and tables (R0)")
    plan = {k: v for k, v in runpy.run_path(str(ROOT / PLAN)).items() if k.isupper()}
    smoke = plan.pop("SMOKE")
    if run.name.endswith("_smoke"):
        plan.update(smoke)
    plan = json.loads(json.dumps(plan))
    config = stored["config"]
    names = sorted(set(plan) | set(config))
    report.equal("parameters of the run against the plan", [json.dumps(plan.get(n)) for n in names],
                 [json.dumps(config.get(n)) for n in names])
    report.equal("length, modulus and root", [N, Q, OMEGA],
                 [config[n] for n in ("N", "Q", "OMEGA")])
    report.equal("omega has order N: omega^N = 1, omega^(N/2) = q - 1", [1, Q - 1],
                 [pow(OMEGA, N, Q), pow(OMEGA, N // 2, Q)])
    hashed = [PLAN, *TABLES.values(), config["ARRAY_CSV"], config["E21_IMPLEMENTATION"],
              config["E21_WEIGHTS"], config["E21_NETLIST"]]
    report.equal("SHA-256 of the plan, the tables, the array of E10 and the tables and netlist of "
                 "E21.1 against config.json", [sha256(p) for p in hashed],
                 [stored["files"].get(p, "absent") for p in hashed])
    constraints = run.text(CONSTRAINTS)
    report.equal("abc_constraints.txt: drive and load of the plan",
                 [config["ABC_DRIVE"], float(config["ABC_LOAD"])],
                 [*(re.findall(r"^set_driving_cell (\S+)$", constraints, re.M) or ["absent"]),
                  *(float(v) for v in re.findall(r"^set_load (\S+)$", constraints, re.M))])
    tables = {name: words(run, path) for name, path in TABLES.items()}
    report.equal("tab_inv.hex = omega^-i, i < N", ROOT_OF, tables["tab_inv"])
    report.equal("tab_g.hex = omega^-2i, i < N", ROOT_SQUARED, tables["tab_g"])
    report.equal("tab_tw.hex = omega^t, t < N/2", POWERS[:N // 2], tables["tab_tw"])
    report.equal("size of the alphabet {+-2^k mod q, k = 0..24}", [50], [len(ALPHABET)])
    return all(np.array_equal(a, b) for a, b in ((ROOT_OF, tables["tab_inv"]),
                                                 (ROOT_SQUARED, tables["tab_g"]),
                                                 (POWERS[:N // 2], tables["tab_tw"])))


# ---- B: decision unit ----------------------------------------------------------------------

def tally(names, circuit, latency, mine, cycles="", waited=""):
    """Rows of rtl.csv by set, in the order of the sets, from the lines a simulation printed."""
    names, rows = np.asarray(names), {}
    if not (len(names) == len(circuit) == len(mine) == len(latency)):
        return rows
    for name in dict.fromkeys(names.tolist()):
        pick = names == name
        verdict = circuit[pick, 0]
        values = [np.count_nonzero(pick), *(np.count_nonzero(verdict == v) for v in range(3)),
                  np.count_nonzero((verdict == CORRECTED) & (circuit[pick, 1] == 2)),
                  np.count_nonzero((circuit[pick] != mine[pick]).any(axis=1)),
                  latency[pick].min(), latency[pick].max()]
        rows[name] = [str(int(v)) for v in values] + [str(cycles), str(waited)]
    return rows


def set_sizes(config, references, names):
    """Sets checked and the problems of their names and sizes against the plan."""
    sizes = {}
    for name in names:
        sizes[name] = sizes.get(name, 0) + 1
    fixed = {name: config[key] for name, key in
             {**FIXED_SETS, **(FOUR_SETS if references == 4 else {})}.items()}
    labels = [c[0] for c in config["WEIGHT_CLASSES"]]
    problems = []
    for name, size in sizes.items():
        named = re.fullmatch(r"transforms, (\S+) wrong, (\w+)", name)
        if name in fixed:
            good = size == fixed[name]
        elif named:
            good = named[1] in labels and named[2] in VERDICTS and size <= config["VEC_PER_CLASS"]
        elif name == "transforms, wrong with s0 = 0":
            good = size <= config["VEC_ZERO_S0"]
        else:
            good = False
        if not good:
            problems.append(f"{name}: {size}")
    problems += [f"{name}: missing" for name in fixed if name not in sizes]
    return len(sizes) + sum(name not in sizes for name in fixed), problems


def set_kinds(references, s, names, mine):
    """Syndromes checked and those that are not of the kind that their set names, where the kind
    can be read from the syndromes; one wrong coefficient must also cover every coordinate
    equally."""
    names, zero = np.asarray(names), s == 0
    pair, _, _, a, b = two_errors(s) if references == 4 else (None,) * 5
    checked = bad = 0
    for name in dict.fromkeys(names.tolist()):
        pick = names == name
        named = re.fullmatch(r"transforms, (\S+) wrong, (\w+)", name)
        if named:
            good = mine[pick, 0] == VERDICTS.index(named[2])
            if named[1] == "0":
                good &= zero[pick].all(axis=1)
        elif name == "transforms, wrong with s0 = 0":
            good = zero[pick, 0]
        elif name == "one wrong coefficient":
            good = (mine[pick, 0] == CORRECTED) & (mine[pick, 1] == 1) & IN_A[mine[pick, 3]]
            spread = np.bincount(mine[pick][good, 2], minlength=N)
            bad += int(np.abs(spread - np.count_nonzero(pick) // N).sum())
        elif name == "s0 = s1 = 0, s2 nonzero":
            good = zero[pick, 0] & zero[pick, 1] & ~zero[pick, 2]
        elif name == "s0 = s2 = 0, s1 nonzero":
            good = zero[pick, 0] & ~zero[pick, 1] & zero[pick, 2]
        elif references == 4 and name == "two wrong coefficients, values in A":
            good = pair[pick] & IN_A[a[pick]] & IN_A[b[pick]] & (a[pick] != 0) & (b[pick] != 0)
        elif references == 4 and name == "two wrong coefficients that cancel in s0":
            good = zero[pick, 0] & pair[pick] & ((a[pick] + b[pick]) % Q == 0) & IN_A[a[pick]]
        elif references == 4 and name == "two wrong coefficients of any value":
            good = pair[pick] & (a[pick] != 0) & (b[pick] != 0)
        elif name == "s0 s2 = s1^2, t no coordinate":   # s_r = s0 t^r, t no omega^-i
            here = s[pick]
            t = here[:, 1] * INVERSE[here[:, 0]] % Q
            good = (here[:, 0] != 0) & (POSITION[t] < 0)
            for r in range(2, references):
                good &= here[:, r] == here[:, 0] * pow_mod(t, r) % Q
        elif references == 4 and name == "one error in s0 to s2, not in s3":
            here = s[pick]
            t = here[:, 1] * INVERSE[here[:, 0]] % Q
            good = ((here[:, 0] != 0) & ((here[:, 0] * here[:, 2] - here[:, 1] ** 2) % Q == 0)
                    & (POSITION[t] >= 0) & (here[:, 3] != here[:, 0] * pow_mod(t, 3) % Q))
        elif references == 4 and name == "s0 = s1 = s2 = 0, s3 nonzero":
            good = zero[pick, :3].all(axis=1) & ~zero[pick, 3]
        elif references == 4 and name == "a double root":   # s_(r+2) = 2 z s_(r+1) - z^2 s_r
            here = s[pick]
            d, sigma1, _ = locator(here)
            z = sigma1 * INVERSE[2] % Q
            good = (d != 0) & (POSITION[z] >= 0)
            for r in range(2):
                good &= here[:, r + 2] == (2 * z * here[:, r + 1] - z * z % Q * here[:, r]) % Q
        else:                                # uniform syndromes, three wrong coefficients
            continue
        checked += len(good)
        bad += int(np.count_nonzero(~good))
    return checked, bad


def check_decision(report, run, config, state):
    report.say("B. decision unit on the syndromes")
    for design, references in CHECKERS.items():
        s = packed_syndromes(run, run.path(f"rtl/{design}_syndromes.hex"), references)
        names = run.text(run.path(f"rtl/{design}_sets.txt")).splitlines()
        report.equal(f"{design}: one set name per syndrome word", [len(s)], [len(names)])
        report.count(f"{design}: syndromes below q", s.size, int(np.count_nonzero(s >= Q)))
        mine = decide(s, references)
        sets, problems = set_sizes(config, references, names)
        report.count(f"{design}: sets of syndromes and their sizes against the plan", sets,
                     len(problems), ", ".join(problems[:3]))
        report.count(f"{design}: syndromes are of the kind that their set names",
                     *set_kinds(references, s, names, mine))
        lines = {}
        for build in BUILDS:
            path = run.path(f"rtl/decide_{design}_{build}.txt")
            found, strange = result_lines(run, path, {"V": 7 if references == 4 else 4})
            circuit, cycles = six(found["V"][:, :-1], references), found["V"][:, -1]
            name = f"decide_{design}_{build}.txt"
            state["G1"].append(report.equal(
                f"{name}: verdict, coordinates, values against my decoder", mine, circuit))
            report.count(f"{name}: unexpected lines", len(s), strange)
            lines[build] = found["V"]
            for vectors, row in tally(names, circuit, cycles, mine).items():
                state["rtl"][design, build, "RTL", "decision", "", vectors] = row
        report.equal(f"{design}: both builds print the same lines, cycles included",
                     lines["gated"], lines["ungated"])


# ---- C: whole checker on complete outputs --------------------------------------------------

def stream_file(report, run, path, references, mine, state):
    """Lines of a simulation of the whole checker: the fields in the layout of decide(), the
    latencies, and the total and waited cycles of its T line."""
    found, strange = result_lines(run, path, {"C": 8 if references == 4 else 5, "T": 2})
    lines, total = found["C"], found["T"]
    name = Path(path).name
    report.equal(f"{name}: transforms in order", np.arange(len(mine)), lines[:, 0])
    circuit = six(lines[:, 1:-1], references)
    state["G1"].append(report.equal(f"{name}: verdict, coordinates, values against my decoder",
                                    mine, circuit))
    report.count(f"{name}: unexpected lines, one T line", len(mine) + 1,
                 strange + abs(len(total) - 1))
    cycles, waited = (total[0] if len(total) else ("", ""))
    return circuit, lines[:, -1], cycles, waited, lines


def spread(n, k):
    """k of n places spread evenly, the first and the last among them (all of them if k >= n)."""
    return np.unique(np.linspace(0, n - 1, min(n, k)).round()).astype(np.int64)


def spread_over_each_set(names, per_set):
    """Indices of per_set entries of each set, spread evenly over it, in the order of the file."""
    names = np.asarray(names)
    parts = [where[spread(len(where), per_set)] for where in
             (np.flatnonzero(names == name) for name in dict.fromkeys(names.tolist()))]
    return np.sort(np.concatenate(parts)) if parts else np.zeros(0, dtype=np.int64)


def netlist_part(config):
    """Outputs of the crossbar that the netlists take, spread evenly over the wrong and over the
    right ones."""
    wrong, right = config["DRIFT_OUTPUTS"], config["DRIFT_CORRECT"]
    return np.concatenate([spread(wrong, config["NET_DRIFT_WRONG"]),
                           wrong + spread(right, config["NET_DRIFT_RIGHT"])])


def check_outputs(report, run, config, state):
    """The RTL takes every complete output; a netlist simulates only a few hundred cycles a second,
    so the netlists take the first NET_PER_SET of each set and a part of the crossbar outputs."""
    report.say("C. whole checker on complete outputs")
    wrong, right = config["DRIFT_OUTPUTS"], config["DRIFT_CORRECT"]
    per_set, part = config["NET_PER_SET"], netlist_part(config)
    state["netlist part"] = part
    for design, references in CHECKERS.items():
        rtl = run.path("rtl")
        given = packed_syndromes(run, f"{rtl}/{design}_syndromes.hex", references)
        names = np.array(run.text(f"{rtl}/{design}_sets.txt").splitlines())
        y = words(run, f"{rtl}/{design}_vectors_y.hex", N)
        x = words(run, f"{rtl}/{design}_vectors_x.hex", references)
        report.count(f"{design}_vectors: coefficients and inputs below q", y.size + x.size,
                     int(np.count_nonzero(y >= Q) + np.count_nonzero(x >= Q)))
        s = syndromes_of(y, x, references) if len(y) == len(x) else np.zeros((0, references))
        report.equal(f"{design}_vectors: sum z_i^r y_i - N x_r equals the syndrome words", given, s)
        mine = decide(s, references)

        # the inputs of the netlists: the same y and x as the full files, the first of each set
        pick = spread_over_each_set(names, per_set) if len(names) == len(y) else np.zeros(0, int)
        state["netlist vectors"][design] = len(pick)
        report.equal(f"{design}_netlist_sets.txt: {per_set} of each set, spread evenly",
                     names[pick].tolist(),
                     run.text(f"{rtl}/{design}_netlist_sets.txt").splitlines())
        report.equal(f"{design}_netlist_vectors: y and x of those outputs",
                     np.concatenate([y[pick].ravel(), x[pick].ravel()]),
                     np.concatenate([words(run, f"{rtl}/{design}_netlist_vectors_{v}.hex")
                                     for v in "yx"]))
        inputs = {"RTL": (names, mine), "netlist": (names[pick], mine[pick])}
        for form, level in LEVELS.items():
            these, expected = inputs[form]
            seen = []
            for build in BUILDS:
                path = f"{rtl}/stream_vectors_{design}_{level}_{build}.txt"
                circuit, latency, cycles, waited, lines = stream_file(report, run, path, references,
                                                                      expected, state)
                seen.append(np.concatenate([lines.ravel(), [cycles, waited]]).astype(str))
                for vectors, row in tally(these, circuit, latency, expected, cycles,
                                          waited).items():
                    state["rtl"][design, build, form, "stream", "fast", vectors] = row
            report.same(f"stream_vectors_{design}, {form}: both builds print the same lines", seen)

        y = words(run, f"{rtl}/{design}_drift_y.hex", N)
        x = words(run, f"{rtl}/{design}_drift_x.hex", references)
        report.equal(f"{design}_drift: outputs of the crossbar", [wrong + right], [len(y)])
        s = syndromes_of(y, x, references) if len(y) == len(x) else np.zeros((0, references))
        mine = decide(s, references)
        names = np.array([DRIFT_SETS[0]] * wrong + [DRIFT_SETS[1]] * right)
        report.equal(f"{design}_netlist_drift: y and x of {config['NET_DRIFT_WRONG']} wrong and "
                     f"{config['NET_DRIFT_RIGHT']} right outputs, spread evenly",
                     np.concatenate([y[part].ravel(), x[part].ravel()])
                     if len(y) == len(x) == wrong + right else [],
                     np.concatenate([words(run, f"{rtl}/{design}_netlist_drift_{v}.hex")
                                     for v in "yx"]))
        inputs = {"RTL": (np.arange(wrong + right), names, mine),
                  "netlist": (part, names[part], mine[part] if len(mine) else mine)}
        verdicts, slow_latency = {}, {}
        for cadence in CADENCES:
            for form, level in LEVELS.items():
                columns, these, expected = inputs[form]
                seen = []
                for build in BUILDS:
                    path = f"{rtl}/stream_drift_{design}_{level}_{build}_{cadence}.txt"
                    circuit, latency, cycles, waited, lines = stream_file(report, run, path,
                                                                          references, expected,
                                                                          state)
                    state["drift"][design, build, form, cadence] = circuit, columns
                    seen.append(np.concatenate([lines.ravel(), [cycles, waited]]).astype(str))
                    verdicts.setdefault((form, build), []).append(circuit)
                    for vectors, row in tally(these, circuit, latency, expected, cycles,
                                              waited).items():
                        state["rtl"][design, build, form, "stream", cadence, vectors] = row
                    if cadence != "slow":
                        continue
                    # the cadence of the array: a transform every 1 + 256 + 524 = 781 cycles; no
                    # transform waits, and every verdict comes within a period
                    slot = 1 + config["SLOW"][0] * N + config["SLOW"][1]
                    longest = int(latency.max()) if len(latency) else slot
                    state["G4"].append((str(waited) != "0" or longest >= slot, longest, waited))
                    state["slot"] = slot
                    report.equal(f"{Path(path).name}: {slot} cycles per transform, none "
                                 f"waited", [str(len(lines) * slot), "0"],
                                 [str(cycles), str(waited)])
                    slow_latency[form, build] = latency
                report.same(f"stream_drift_{design}, {form}, {cadence}: both builds print the "
                            f"same lines", seen)
        # with no waiting a latency depends on its own output only, so a netlist at the cadence
        # of the array must give the latencies of the RTL for the same outputs
        rtl_latency = slow_latency.get(("RTL", "gated"), np.zeros(0, dtype=np.int64))
        report.same(f"stream_drift_{design}, slow: netlists give the latencies of the RTL",
                    [rtl_latency[part] if len(rtl_latency) == wrong + right else np.zeros(0),
                     *(slow_latency.get(("netlist", b), np.zeros(0)) for b in BUILDS)])
        # G4 by design: the longest decision of the decision units and one cycle, and no verdict
        # at the cadence of the array later than that
        longest = max(int(result_lines(run, f"{rtl}/decide_{design}_{build}.txt",
                                       {"V": 7 if references == 4 else 4})[0]["V"][:, -1].max())
                      for build in BUILDS)
        latest = max(int(v.max()) for v in slow_latency.values() if len(v))
        report.equal(f"{design}: by design at most {LONGEST[design]} cycles (the longest decision "
                     f"and one), and no verdict later at the cadence of the array",
                     [LONGEST[design], "none later"],
                     [longest + 1, "none later" if latest <= LONGEST[design] else str(latest)])
        report.same(f"stream_drift_{design}: both cadences give the same verdicts",
                    [np.concatenate([np.ravel(v[i]) for v in verdicts.values()]).astype(str)
                     for i in range(len(CADENCES))])


def compare_rows(report, text, rows, mine, columns, pick):
    """Rows of a table, keyed, against mine; a missing or an extra row fails."""
    theirs = {tuple(r[c] for c in KEY): [r[c] for c in columns] for r in rows if pick(r)}
    mine = {k: v for k, v in mine.items() if pick(dict(zip(KEY, k)))}
    keys = sorted(set(theirs) | set(mine))
    report.equal(text, [list(k) + mine.get(k, ["absent"] * len(columns)) for k in keys],
                 [list(k) + theirs.get(k, ["absent"] * len(columns)) for k in keys])


# ---- D: outputs of the crossbar ------------------------------------------------------------

def check_crossbar(report, run, config, state):
    report.say("D. outputs of the crossbar")
    records = run.crossbar()
    e, x = records["e"], records["x"]
    wrong, right = config["DRIFT_OUTPUTS"], config["DRIFT_CORRECT"]
    report.equal("records/crossbar_outputs.npz: shapes of e and x", [N, wrong + right] * 2,
                 [*e.shape, *x.shape])
    report.equal(f"first {wrong} outputs wrong, then {right} right",
                 [True] * wrong + [False] * right, (e != 0).any(axis=0))
    report.count("errors and inputs below q", e.size + x.size,
                 int(np.count_nonzero((e < 0) | (e >= Q)) + np.count_nonzero((x < 0) | (x >= Q))))
    exact = W @ x % Q
    rows = table(run, run.path("outcomes.csv"))
    mine_rows, theirs_rows = [], []
    for design, references in CHECKERS.items():
        y = words(run, run.path(f"rtl/{design}_drift_y.hex"), N)
        given = words(run, run.path(f"rtl/{design}_drift_x.hex"), references)
        report.equal(f"{design}_drift_y.hex = W x + e mod q", ((exact + e) % Q).T, y)
        report.equal(f"{design}_drift_x.hex = x_0 .. x_{references - 1}", x[:references].T, given)
        s = (REFERENCES[:references] @ e % Q).T
        report.equal(f"{design}: syndromes of e equal those of the complete outputs", s,
                     syndromes_of(y, given, references) if len(y) == len(given) else [])
        mine = outcomes_of(decide(s, references), e)
        same = 0
        for (name, build, form, cadence), (circuit, columns) in state["drift"].items():
            if name != design:
                continue
            # the netlists take a part of the outputs, and their rows count that part
            code = (outcomes_of(circuit, e[:, columns]) if len(circuit) == len(columns)
                    else np.full(1, -1))
            same += int(np.array_equal(code, mine[columns]))
            mine_rows.append([design, build, form, cadence, *(str(int(np.count_nonzero(code == k)))
                                                              for k in range(len(OUTCOMES)))])
        report.count(f"{design}: my decoder gives the outcomes of every simulation", 8, 8 - same)
        counts = np.bincount(mine, minlength=len(OUTCOMES))
        state["outcomes"][design] = dict(zip(OUTCOMES, counts.tolist()))
    theirs_rows = [[r[c] for c in ("design", "build", "model", "cadence", *OUTCOMES)] for r in rows]
    report.equal("outcomes.csv from the simulations and the true errors", sorted(mine_rows),
                 sorted(theirs_rows))


# ---- E: digital transform ------------------------------------------------------------------

def check_transform(report, run, config, state):
    report.say("E. digital transform")
    x = words(run, run.path("rtl/ntt_x.hex"), N)
    cases = config["NTT_CASES"]
    report.equal("inputs: cases of the plan", [cases], [len(x)])
    report.count("inputs below q", x.size, int(np.count_nonzero(x >= Q)))
    report.equal("inputs: a unit vector, then all q - 1", [1, 1, True],
                 [np.count_nonzero(x[0]), x[0].max(), bool((x[1] == Q - 1).all())]
                 if len(x) > 1 else [])
    exact = x @ W.T % Q                     # y_k = sum_j omega^(jk) x_j
    for form, level in LEVELS.items():
        for build in BUILDS:
            path = run.path(f"rtl/ntt_{level}_{build}.txt")
            found, strange = result_lines(run, path, {"Y": N + 1, "T": 2, "W": 1})
            out, done = found["Y"], found["T"]
            name = f"ntt_{level}_{build}.txt"
            report.equal(f"{name}: cases in order, outputs and latencies",
                         np.concatenate([np.arange(cases)] * 2), np.concatenate([out[:, 0],
                                                                                 done[:, 0]]))
            differ = report.equal(f"{name}: outputs against W x mod q", exact, out[:, 1:])
            state["G2"].append(differ)
            report.count(f"{name}: unexpected lines, one W line", len(x) + 1,
                         strange + abs(len(found["W"]) - 1))
            bad = (int(np.count_nonzero((exact != out[:, 1:]).any(axis=1)))
                   if exact.shape == out[:, 1:].shape else cases)
            latency = done[:, 1] if len(done) else np.zeros(1, dtype=np.int64)
            report.equal(f"{name}: latency 128 + 8 x 128 + 5 + 1 + 128 cycles",
                         [NTT_LATENCY] * cases, done[:, 1])
            state["rtl"]["ntt", build, form, "transform", "", "inputs"] = [
                str(len(out)), "", "", "", "", str(bad), str(latency.min()), str(latency.max()),
                "", ""]
            if len(found["W"]) and len(done):
                state["period"][build, form] = found["W"][0, 0] / max(len(done), 1)


# ---- F: implementation ---------------------------------------------------------------------

def stat_figures(text):
    area = float(re.search(r"Chip area for module .*: ([\d.]+)", text)[1])
    cells = int(re.search(r"Number of cells: +(\d+)", text)[1])
    flops = sum(int(n) for n in re.findall(r"sky130_fd_sc_hd__(?:df|edf|sdf)\w* +(\d+)", text))
    gates = sum(int(n) for n in re.findall(r"sky130_fd_sc_hd__dlclkp\w* +(\d+)", text))
    intent = sum(int(n) for n in re.findall(r"sky130_fd_sc_hd__(?:lpflow|probe)\w* +(\d+)", text))
    return [area, cells, flops, gates, intent]


def netlist_counts(text):
    """Cells, flip-flops, clock gates and power-intent cells, counted from the instances."""
    cells = re.findall(r"^\s*sky130_fd_sc_hd__(\w+)\s+\S+\s*\(", text, re.M)
    return [len(cells), sum(c.startswith(("df", "edf", "sdf")) for c in cells),
            sum(c.startswith("dlclkp") for c in cells),
            sum(c.startswith(("lpflow", "probe")) for c in cells)]


def timing_figures(text):
    """Worst setup slack, worst hold slack and the arrival time of the longest path."""
    setup = float(re.search(r"worst slack max (-?[\d.]+)", text)[1])
    hold = float(re.search(r"worst slack min (-?[\d.]+)", text)[1])
    arrival = float(re.search(r"Path Type: max.*?(-?[\d.]+) +data arrival time", text, re.S)[1])
    return setup, hold, arrival


def violators(text):
    """Pins over the transition limit and over the capacitance limit, from report_check_types."""
    sections, name = {}, None
    for line in text.splitlines():
        if line in ("max slew", "max capacitance", "max fanout") or line.startswith("Net "):
            name = line
            continue
        if name and re.fullmatch(r"\S+\s+-?[\d.]+\s+-?[\d.]+\s+-?[\d.]+ \(VIOLATED\)", line):
            sections.setdefault(name, []).append(line.split()[0])
    return [len(set(sections.get(n, []))) for n in ("max slew", "max capacitance")]


def clock_net(text):
    """Pin capacitance of the net clk from the input pin (pF, the mean of its rise and fall values)
    and the number of its loads."""
    found = re.search(r"^Net clk$.*?Total capacitance: ([\d.]+)(?:-([\d.]+))?.*?"
                      r"Number of loads: +(\d+)", text, re.M | re.S)
    if not found:
        return np.nan, -1
    low, high = float(found[1]), float(found[2] or found[1])
    return (low + high) / 2, int(found[3])


def check_implementation(report, run, config, state):
    report.say("F. implementation")
    listed = table(run, run.path("implementation.csv"))
    rows = {(r["design"], r["build"]): r for r in listed}
    columns = ["area_um2", "cells", "flip_flops", "clock_gates", "power_intent_cells",
               "setup_slack_ns", "hold_slack_ns", "worst_path_ns", "setup_slack_with_io_ns",
               "hold_slack_with_io_ns", "max_transition_violations", "max_capacitance_violations",
               "setup_slack_slow_corner_ns", "clock_needed_slow_corner_ns",
               "max_transition_violations_slow_corner", "max_capacitance_violations_slow_corner"]
    mine, theirs, gates, flops, slacks = [], [], [], {}, []
    net_mine, net_theirs, loads, over = [], [], [], []
    for design in DESIGNS:
        for build in BUILDS:
            stat = stat_figures(run.text(f"{OUT}/{design}_{build}_stat.txt"))
            net = run.parsed(f"{OUT}/{design}_{build}.v", "counts", netlist_counts)
            report.equal(f"{design} {build}: cells, flip-flops, clock gates, power-intent cells of "
                         f"the netlist", stat[1:], net)
            setup, hold, arrival = timing_figures(run.text(f"{OUT}/timing_{design}_{build}.txt"))
            with_io_text = run.text(f"{OUT}/timing_io_{design}_{build}.txt")
            io_setup, with_io, _ = timing_figures(with_io_text)
            slacks.append((setup, hold, io_setup, with_io))
            limits = violators(with_io_text)
            # setup at the slow corner, as the clock that the netlist would need there
            slow_text = run.text(f"{OUT}/timing_slow_io_{design}_{build}.txt")
            slow_setup = timing_figures(slow_text)[0]
            needed = round(config["CLOCK_NS"] - slow_setup, 4)
            mine.append([design, build, *(str(float(v)) for v in
                                          (*stat, setup, hold, arrival, io_setup, with_io,
                                           *limits, slow_setup, needed, *violators(slow_text)))])
            row = rows.get((design, build), {})
            theirs.append([design, build, *(str(float(row[c])) if c in row else "absent"
                                             for c in columns)])
            if any(limits):
                over.append(f"{design} {build}: {limits[0]} transition, {limits[1]} capacitance")
            # the clock net from the input pin: C V^2 f, C in pF and the period in ns give mW
            capacitance, load = clock_net(with_io_text)
            net_mine.append([capacitance, capacitance * config["VDD"] ** 2 / config["CLOCK_NS"]])
            net_theirs.append([row.get("clock_pin_net_pF", "absent"),
                               row.get("clock_pin_net_mW", "absent")])
            loads.append([load, stat[3] if build == "gated" else stat[2]])
            state["clock net"][design, build] = net_mine[-1][1]
            gates.append([stat[3], CLOCK_GATES[design] if build == "gated" else 0])
            flops.setdefault(design, []).append(stat[2])
    report.equal("implementation.csv against the statistics and timing reports", mine, theirs,
                 "violations of the limits: " + ("; ".join(over) if over else "none")
                 if mine == theirs else "")
    report.count("implementation.csv: clock net from the input pin (pF, mW = C V^2 f) as printed",
                 2 * len(net_mine), sum(not agrees(p, m) for row, printed in
                                        zip(net_mine, net_theirs) for m, p in zip(row, printed)))
    report.equal("the clock pin drives the clock gates, or without them every flip-flop",
                 [l[1] for l in loads], [l[0] for l in loads])
    report.equal("rows of implementation.csv", [len(DESIGNS) * len(BUILDS)], [len(rows)])
    report.equal("clock gates as the Designs section counts them", [g[1] for g in gates],
                 [g[0] for g in gates])
    report.equal("both builds have the same flip-flops", [f[0] for f in flops.values()],
                 [f[1] for f in flops.values()])
    log = run.text(f"logs/E26/E26_{run.name}.log")
    found = re.search(r"mapping library: (\d+) of (\d+) cells; without (.+)$", log, re.M)
    left = found[3].split(", ") if found else []
    kind = lambda c: re.fullmatch(r"sky130_fd_sc_hd__(lpflow|probe|clk)\w*", c)
    report.equal("mapping library: left out the 36 power-intent and probe cells and the clk* "
                 "cells, and nothing else (log)",
                 [len(left), 36, len(left)],
                 [int(found[2]) - int(found[1]) if found else -1,
                  sum(bool(kind(c)) and kind(c)[1] != "clk" for c in left),
                  sum(bool(kind(c)) for c in left)])
    used = set()
    for design in DESIGNS:
        for build in BUILDS:
            cells = run.parsed(f"{OUT}/{design}_{build}.v", "connections", connections)
            used |= {f"sky130_fd_sc_hd__{c}" for c, _ in cells.values()}
    report.count("no netlist takes a cell that the mapping leaves out", len(used),
                 len(used & set(left)), ", ".join(sorted(used & set(left))[:3]))
    # the write data of the gated transform: one buffer per bit for each group of 16 words; the
    # storage flip-flops are those behind the clock gates of 13 flip-flops, one gate a word
    cells = run.parsed(f"{OUT}/ntt_gated.v", "connections", connections)
    gates = {pins.get("GCLK") for cell, pins in cells.values() if cell.startswith("dlclkp")}
    flop = lambda cell: cell.startswith(("df", "edf", "sdf"))
    behind = {}
    for name, (cell, pins) in cells.items():
        if flop(cell) and pins.get("CLK") in gates:
            behind.setdefault(pins["CLK"], []).append(pins.get("D"))
    storage = [d for loads in behind.values() if len(loads) == WORD_BITS for d in loads]
    driver = {}
    for name, (cell, pins) in cells.items():
        for pin in ("X", "Y", "Q"):
            if pin in pins:
                driver[pins[pin]] = cell
    fed = {}
    for net in storage:
        fed[net] = fed.get(net, 0) + 1
    buffers = 2 * (N // 2 // GROUP_WORDS) * WORD_BITS      # banks x groups x bits
    state["write buffers"] = (len(fed) if all(driver.get(n) == "buf_2" for n in fed)
                              and all(count == GROUP_WORDS for count in fed.values()) else -1)
    report.equal("gated transform: the storage words, one buffer per bit and group of 16 words, "
                 "each to 16 flip-flops",
                 [N * WORD_BITS, buffers, buffers, buffers],
                 [len(storage), len(fed), sum(driver.get(n) == "buf_2" for n in fed),
                  sum(count == GROUP_WORDS for count in fed.values())])
    # G3: setup > 0 and hold >= 0 in all six netlists, both between registers and with the data
    # inputs and outputs at the clock edge
    smallest = np.array(slacks).min(axis=0)
    state["G3"] = all(s[0] > 0 and s[2] > 0 and s[1] >= 0 and s[3] >= 0 for s in slacks)
    report.count("setup slack > 0 and hold slack >= 0, six netlists, also with inputs and outputs",
                 4 * len(slacks),
                 sum((s[0] <= 0) + (s[2] <= 0) + (s[1] < 0) + (s[3] < 0) for s in slacks),
                 f"smallest setup {smallest[0]:.4f} and {smallest[2]:.4f} ns, "
                 f"hold {smallest[1]:.4f} and {smallest[3]:.4f} ns")


def script_lines(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


def check_scripts(report, run, config, stored):
    """The synthesis, timing and power scripts that the run wrote, against the Flow section."""
    clock, hashed = config["CLOCK_NS"], set(stored["files"])
    mapping = "build/E26/" + Path(TYPICAL).stem + "_mapping.lib"
    load = f"set_load {config['ABC_LOAD']} [all_outputs]"
    inputs = "[delete_from_list [all_inputs] [get_ports clk]]"
    head = lambda netlist, top, library=TYPICAL: [
        f"read_liberty {library}", f"read_verilog {netlist}", f"link_design {top}",
        f"create_clock -name clk -period {clock} [get_ports clk]"]
    with_io = [f"set_input_delay 0 -clock clk {inputs}",
               "set_output_delay 0 -clock clk [all_outputs]",
               f"set_driving_cell -lib_cell {config['ABC_DRIVE']} {inputs}", load]
    checks = ["report_checks -path_delay max -digits 4", "report_checks -path_delay min -digits 4",
              "report_worst_slack -max -digits 4", "report_worst_slack -min -digits 4"]
    limits = ["report_check_types -max_slew -max_capacitance -violators",
              "report_net -digits 5 clk"]
    synthesis, timing, power, reset = [0, 0], [0, 0], [0, 0], [0, 0]
    sources = set()
    for design in DESIGNS:
        windows = len(WINDOWS.get(design, [None])) + 1
        for build in BUILDS:
            name = f"{design}_{build}"
            netlist = f"{OUT}/{name}.v"
            module = re.search(r"^module (\w+)\((.*?)\);", run.text(netlist), re.M)
            top, ports = (module[1], module[2].replace(" ", "").split(",")) if module else ("?", [])
            # synthesis: the macros of the build, the sources hashed by the run, a delay target of
            # the clock, the drive and load of abc_constraints.txt, the mapping library
            lines = script_lines(run.text(f"{SCRIPTS}/{name}.ys"))
            read = next((l for l in lines if l.startswith("read_verilog")), "")
            files = [w for w in read.split()[1:] if not w.startswith("-")]
            sources |= set(files)
            macros = {"Q_MODULUS": Q, "Q_WIDTH": 13, "N_POINTS": N, "N_WIDTH": 8}
            wanted = [f"read_liberty -lib {TYPICAL}", f"hierarchy -check -top {top}",
                      f"synth -top {top} -flatten", f"dfflibmap -liberty {mapping}",
                      f"abc -D {clock * 1000} -constr {CONSTRAINTS} -liberty {mapping}",
                      f"tee -o {OUT}/{name}_stat.txt stat -liberty {TYPICAL}",
                      f"write_verilog -noattr {netlist}"]
            flags = {f"-D{k}={v}" for k, v in macros.items()}
            flags.add("-DGATE_CELL" if build == "gated" else "-DNO_GATING")
            given = {w for w in read.split() if w.startswith("-D")}
            synthesis[0] += len(wanted) + len(flags) + len(files)
            synthesis[1] += (sum(w not in lines for w in wanted) + len(flags ^ given)
                             + sum(f not in hashed for f in files))
            # timing between registers, with the ports at the clock edge, and at the slow corner
            for kind, library, body in (("", TYPICAL, checks), ("_io", TYPICAL,
                                                                with_io + checks + limits),
                                        ("_slow_io", SLOW_CORNER, with_io + checks + limits)):
                lines = script_lines(run.text(f"{SCRIPTS}/timing{kind}_{name}.tcl"))
                wanted = head(netlist, top, library) + body
                timing[0] += len(wanted)
                timing[1] += sum(w not in lines for w in wanted) + (len(lines) != len(wanted))
            # the reset is a port, so it is among the inputs with a delay and a drive
            reset[0] += 1
            reset[1] += "rst_n" not in ports
            for k in range(windows):
                lines = script_lines(run.text(f"{SCRIPTS}/power_{name}_{k}.tcl"))
                bench = "tb_ntt" if design == "ntt" else ("tb_stream4" if design == "checker4"
                                                          else "tb_stream")
                wanted = head(netlist, top) + [
                    f"read_vcd -scope {bench}/DUT build/E26/power_{name}_{k}.vcd",
                    "report_power -digits 6"]
                power[0] += len(wanted)
                power[1] += sum(w not in lines for w in wanted) + (len(lines) != len(wanted))
    report.count("synthesis scripts: macros of the build, hashed sources, abc with a delay target "
                 "of the clock and the constraints", *synthesis)
    report.count("timing scripts: typical and slow corner, every input but clk with a delay and "
                 "the drive of inv_2, outputs with 17.6 fF", *timing)
    report.count("the reset is an input of every netlist, so it is timed with the other inputs",
                 *reset)
    report.count("power scripts: the netlist and the activity of each window", *power)
    lines = script_lines(run.text(f"{SCRIPTS}/clock_net_E21_1.tcl"))
    wanted = head(config["E21_NETLIST"], "protection_top") + ["report_net -digits 5 clk"]
    report.count("clock net of the checker of E21.1: its netlist at the typical corner",
                 len(wanted), sum(w not in lines for w in wanted) + (len(lines) != len(wanted)))


# ---- G: energy and comparison --------------------------------------------------------------

def power_groups(text):
    """Total power of each group of a power report, in watts."""
    return {g: float(v) for g, v in re.findall(
        r"^(Sequential|Combinational|Clock|Macro|Pad|Total) +\S+ +\S+ +\S+ +(\S+)", text, re.M)}


def activity_kind(references, kind, s, verdict):
    """True for each transform of an activity input that is of the kind of its window."""
    if kind == 0:
        return ~s.any(axis=1)
    if kind == 1:
        return (verdict[:, 0] == CORRECTED) & (verdict[:, 1] == 1) & IN_A[verdict[:, 3]]
    if kind == 4:                            # three errors: no rule takes them for one or two
        return verdict[:, 0] == REJECTED
    if references == 3:                      # three syndromes: a pair is told apart by s0 alone
        return {2: (s[:, 0] == 0) & (s[:, 1] != 0),
                3: (s[:, 0] != 0) & ((s[:, 0] * s[:, 2] - s[:, 1] ** 2) % Q != 0)}.get(
                    kind, np.zeros(len(s), dtype=bool))
    pair, _, _, a, b = two_errors(s)
    if kind == 2:                            # a and q - a, a in A
        return pair & ((a + b) % Q == 0) & IN_A[a]
    if kind == 5:
        return pair & IN_A[a] & IN_A[b]
    if kind == 6:                            # values drawn uniformly, not both in A
        return pair & ~(IN_A[a] & IN_A[b]) & (a != 0) & (b != 0)
    return np.zeros(len(s), dtype=bool)


def check_energy(report, run, config, state):
    report.say("G. energy and comparison")
    clock, rows = config["CLOCK_NS"], table(run, run.path("energy.csv"))
    names = {d: [f"{KINDS[k]}, {c}" for k, c in WINDOWS[d]] + ["idle"] for d in CHECKERS}
    names["ntt"] = [NTT_WINDOW, "idle"]
    windows = [[d, b, w] for d in DESIGNS for b in BUILDS for w in sorted(names[d])]
    report.equal("energy.csv: the windows of the protocol", windows,
                 sorted([r["design"], r["build"], r["window"]] for r in rows))
    kind_of = {f"{KINDS[k]}, {c}": k for d in CHECKERS for k, c in WINDOWS[d]}
    transforms_per_file = config["POWER_TRANSFORMS"] + 2      # one before the window, one after
    inputs = {}
    for design, references in CHECKERS.items():
        for kind in dict.fromkeys(k for k, _ in WINDOWS[design]):
            y = words(run, run.path(f"rtl/power_{references}_{kind}_y.hex"), N)
            x = words(run, run.path(f"rtl/power_{references}_{kind}_x.hex"), references)
            s = syndromes_of(y, x, references) if len(y) == len(x) else np.zeros((0, references))
            inputs[design, kind] = s, decide(s, references)

    power_mine, power_theirs, sums, energy_mine, energy_theirs, frame = [], [], [], [], [], []
    per_mine, per_theirs, net_mine, net_theirs = [], [], [], []
    verdicts = [0, 0, 0]                     # values, values that differ, unexpected lines
    outputs = [0, 0]
    for design in DESIGNS:
        references = CHECKERS.get(design)
        for build in BUILDS:
            group = [r for r in rows if r["design"] == design and r["build"] == build]
            for k, row in enumerate(group):
                path = f"{OUT}/power_{design}_{build}_{k}.txt"
                groups = power_groups(run.text(path)) if run.exists(path) else {}
                if "Total" not in groups:
                    groups = {g: np.nan for g in ("Total", "Sequential", "Combinational", "Clock")}
                power_mine.append([groups[g] * 1e3 for g in
                                   ("Total", "Sequential", "Combinational", "Clock")])
                power_theirs.append([float(row[c]) for c in
                                     ("power_mW", "sequential_mW", "combinational_mW", "clock_mW")])
                sums.append([groups["Total"], sum(v for g, v in groups.items() if g != "Total")])
                net = state["clock net"].get((design, build), np.nan)
                net_mine.append(net)
                net_theirs.append(float(row.get("clock_pin_net_mW") or "nan"))
                # the window as the simulation of the netlist printed it
                shapes = ({"C": 8 if references == 4 else 5, "T": 2, "W": 1} if references
                          else {"Y": N + 1, "T": 2, "W": 1})
                found, strange = result_lines(run, run.path(f"rtl/power_{design}_{build}_{k}.txt"),
                                              shapes)
                verdicts[2] += strange
                idle = row["window"] == "idle"
                if idle and references:
                    length = int(found["T"][0, 0]) if len(found["T"]) else -1
                else:
                    length = int(found["W"][0, 0]) if len(found["W"]) else -1
                transforms, cycles = int(row["transforms"]), int(row["cycles"])
                # (power of the report + clock net from the input pin) x window; mW x ns = pJ
                energy = (groups["Total"] * 1e3 + net) * length * clock / 1000
                energy_mine.append(energy)
                energy_theirs.append(float(row["energy_nJ"]))
                printed = [row["transforms"], row["cycles"], row["energy_per_transform_nJ"]]
                if idle:
                    frame.append([["0", str(config["IDLE_CYCLES"]), "", str(length)],
                                  [*printed, row["cycles"]]])
                    continue
                per_mine.append(energy / transforms if transforms else np.nan)
                per_theirs.append(float(row["energy_per_transform_nJ"] or "nan"))
                if not references:
                    # transforms back to back, from the first input to the last output
                    frame.append([[str(config["NTT_POWER"]), str(config["NTT_POWER"] * NTT_LATENCY),
                                   "-", str(length)], [*printed[:2], "-", row["cycles"]]])
                    x = words(run, run.path("rtl/power_ntt_x.hex"), N)
                    exact = x @ W.T % Q
                    got = found["Y"][:, 1:]
                    outputs[0] += exact.size
                    outputs[1] += (difference(exact, got)[1]
                                   + difference([NTT_LATENCY] * len(x), found["T"][:, 1])[1])
                    continue
                # in steady state the window runs from the begin of the first of its transforms
                # to the begin of the one after them: a period of the cadence each at the cadence
                # of the array, at least 1 + 256 cycles each back to back
                slow = row["window"].endswith("slow")
                pace = config["SLOW"] if slow else config["FAST"]
                slot = 1 + pace[0] * N + pace[1]
                least = config["POWER_TRANSFORMS"] * slot
                bound = str(least) if slow else f">= {least}"
                frame.append([[str(config["POWER_TRANSFORMS"]), bound, "-", str(length)],
                              [printed[0], row["cycles"] if slow or cycles < least else bound, "-",
                               row["cycles"]]])
                # the verdicts that came before the end of the window, from the transform before
                # it on: when the decisions set the pace back to back, the verdict of the last
                # decision of the window comes just after its end, and that of the transform after
                # the window comes in it only when the decisions are short
                s, mine = inputs.get((design, kind_of.get(row["window"])), (np.zeros((0, 1)),) * 2)
                lines = found["C"]
                n = len(lines)
                good = (config["POWER_TRANSFORMS"] - 1 <= n <= config["POWER_TRANSFORMS"] + 1
                        and n <= len(mine))
                verdicts[0] += 6 * max(n, 1)
                verdicts[1] += (difference(np.arange(n), lines[:, 0])[1]
                                + difference(mine[:n], six(lines[:, 1:-1], references))[1]
                                if good else 6 * max(n, 1))
    report.close("energy.csv: power, sequential, combinational, clock against the reports (mW)",
                 power_mine, power_theirs, 1e-6)
    # the split of energy.csv is the groups of the power report, whose sum differs from its total
    # by rounding, about 1e-5 of it; I allow 5e-5 and print the largest share
    sums = np.array(sums)
    share = np.abs(sums[:, 1] - sums[:, 0]) / np.maximum(np.abs(sums[:, 0]), 1e-30)
    report.close("power reports: the groups add up to the total within 5e-5 of it", share,
                 np.zeros_like(share), 5e-5, f"largest {np.nanmax(share):.2e} of the total"
                 if len(share) else "")
    report.close("energy.csv: clock net from the input pin, as in implementation.csv (mW)",
                 net_mine, net_theirs, 1e-6)
    report.close("energy.csv: energy = (power + clock net) x window x clock (nJ)", energy_mine,
                 energy_theirs, 1e-4)
    report.close("energy.csv: energy per transform = energy / transforms (nJ)", per_mine,
                 per_theirs, 1e-4)
    report.equal("energy.csv: transforms and window of the simulations; idle as the plan",
                 [f[0] for f in frame], [f[1] for f in frame])
    report.count("windows of the checkers: verdicts against my decoder (netlists)", verdicts[0],
                 verdicts[1])
    report.count("windows: unexpected lines", len(rows), verdicts[2])
    report.count("window of the digital transform: outputs against W x mod q, 1286 cycles each",
                 outputs[0], outputs[1])
    state["G1"].append(verdicts[1])
    state["G2"].append(outputs[1])
    state["window verdicts"] = verdicts[1]

    # the activity inputs: in steady state one transform before the window and one after. The
    # single errors lie at coordinates spread evenly (the search takes a cycle each) over the
    # decisions in the window, which are those of its own transforms 1..P at the cadence of the
    # array and those of the transforms 0..P-1 back to back: so transforms 0..P-1 carry the spread
    # coordinates and transform P the first of them again; the last one is free
    checked = bad = 0
    places = np.linspace(N / (2 * config["POWER_TRANSFORMS"]),
                         N - N / (2 * config["POWER_TRANSFORMS"]),
                         config["POWER_TRANSFORMS"]).round().astype(np.int64)
    for (design, kind), (s, mine) in inputs.items():
        checked += transforms_per_file
        if len(s) != transforms_per_file:
            bad += transforms_per_file
            continue
        bad += int(np.count_nonzero(~activity_kind(CHECKERS[design], kind, s, mine)))
        if kind == 1:
            back_to_back = mine[:len(places), 2]
            at_the_array = np.sort(mine[1:len(places) + 1, 2])
            checked += 2 * len(places)
            bad += difference(places, back_to_back)[1] + difference(places, at_the_array)[1]
    report.count("activity inputs: transforms of their kind; single errors at "
                 f"{places[0]}, ..., {places[-1]} on the decisions of a window, at the cadence of "
                 "the array and back to back", checked, bad)
    activity = words(run, run.path("rtl/power_ntt_x.hex"))
    report.equal("activity input of the digital transform: inputs below q",
                 [config["NTT_POWER"] * N, 0],
                 [activity.size, int(np.count_nonzero(activity >= Q))])

    # comparison.csv from energy.csv, the array of E10 and the checker of E21.1: each row over the
    # array and over the digital transform of the same build; the array against the gated
    # transform, the checker of E21.1, built without clock gates, against the ungated one
    array = {r["quantity"]: float(r[config["CONVERTER"]]) for r in table(run, config["ARRAY_CSV"])}
    earlier = [r for r in table(run, config["E21_IMPLEMENTATION"])
               if r["rule"] == "all" and r["output"] == "no error"]
    array_energy = array["read_energy_pJ"] / 1000
    digital = {r["build"]: float(r["energy_per_transform_nJ"]) for r in rows if r["design"] == "ntt"
               and r["window"] == NTT_WINDOW}
    # cycles, energy, the energies it is set against, and the rounding of cycles and energy
    mine = {("array (E10)", ""): [array["read_latency_ns"] / clock, array_energy, array_energy,
                                  digital.get("gated", np.nan), 0.05, 1e-9]}
    # the checker of E21.1 with its clock net from the input pin: C V^2 a cycle, over its cycles
    capacitance, load = clock_net(run.text(E21_CLOCK))
    if earlier:
        cycles = float(earlier[0]["cycles"])
        mine["checker of E21.1, no error", "ungated"] = [
            cycles,
            float(earlier[0]["energy_nJ"]) + capacitance * config["VDD"] ** 2 * cycles / 1000,
            array_energy, digital.get("ungated", np.nan), 0, 1e-4]
    flops = run.parsed(config["E21_NETLIST"], "counts", netlist_counts)[1]
    report.equal("clock net of the checker of E21.1: its loads are the flip-flops of its netlist "
                 "and of its table", [flops, flops],
                 [load, int(earlier[0]["flip_flops"]) if earlier else -1])
    weights = {r["wrong_coefficients"]: int(r["transforms"])
               for r in table(run, config["E21_WEIGHTS"]) if r["rule"] == "all"}
    report.equal("by_weight.csv of E21.1, rule all: the classes of the plan",
                 sorted(c[0] for c in config["WEIGHT_CLASSES"]), sorted(weights))
    for build in BUILDS:
        for design in DESIGNS:
            here = {r["window"]: r for r in rows if r["design"] == design and r["build"] == build
                    and r["window"] != "idle"}
            for window, r in here.items():
                part = "digital transform" if design == "ntt" else f"{design}, {window}"
                mine[part, build] = [int(r["cycles"]) / int(r["transforms"]),
                                     float(r["energy_per_transform_nJ"]), array_energy,
                                     digital.get(build, np.nan), 0, 1e-9]
            if design == "ntt":
                continue
            # over the outputs of E21.1: each class of wrong coefficients with its window
            total = cycles = energy = 0
            for label, count in weights.items():
                kind = E21_CLASSES[label]
                kind = kind[design] if isinstance(kind, dict) else kind
                r = here.get(f"{KINDS[kind]}, slow")
                if r is None:
                    total = np.nan
                    break
                total += count
                cycles += count * int(r["cycles"]) / int(r["transforms"])
                energy += count * float(r["energy_per_transform_nJ"])
            mine[f"{design}, the outputs of E21.1, slow", build] = [
                cycles / total, energy / total, array_energy, digital.get(build, np.nan), 1e-9,
                1e-4]
    theirs = {(r["part"], r["build"]): r for r in table(run, run.path("comparison.csv"))}
    keys = sorted(set(mine) | set(theirs))
    report.equal("comparison.csv: parts and builds", [list(k) for k in keys if k in mine],
                 [list(k) for k in keys if k in theirs])
    keys = [k for k in keys if k in mine and k in theirs]
    values, printed, tolerance = [], [], []
    for k in keys:
        cycles, energy, whole, transform, rounding, energy_rounding = mine[k]
        share = [energy / whole, energy / transform]
        values.append([cycles, energy, *share])
        printed.append([float(theirs[k][c]) for c in ("cycles_per_transform",
                                                      "energy_per_transform_nJ", "share_of_array",
                                                      "share_of_digital_transform")])
        # shares within their last digit and the rounding of the printed energies they divide
        tolerance.append([rounding + 1e-9, energy_rounding,
                          *(1e-6 + v * ((0.5e-4 + energy_rounding) / energy + 0.5e-4 / d)
                            for v, d in zip(share, (whole, transform)))])
    report.close("comparison.csv: cycles, energy and the two shares", values, printed, tolerance)


# ---- H: log --------------------------------------------------------------------------------

def check_log(report, run, config, state, tables_good):
    report.say("H. log")
    text = run.text(f"logs/E26/E26_{run.name}.log")
    logged = {}
    for kind, entry in re.findall(r"^\[[^\]]*\] (rtl|netlist|implementation|energy|comparison) "
                                  r"(\{.*\})$", text, re.M):
        entry = ast.literal_eval(entry)
        name = {"rtl": "rtl.csv", "netlist": "rtl.csv"}.get(kind, f"{kind}.csv")
        if kind in ("rtl", "netlist") and "test" not in entry:
            name = "outcomes.csv"
        logged.setdefault(name, []).append(entry)
    for name in ("rtl.csv", "outcomes.csv", "implementation.csv", "energy.csv", "comparison.csv"):
        rows = table(run, run.path(name))
        columns = list(rows[0]) if rows else []
        theirs = sorted([str(e.get(c, "")) for c in columns] for e in logged.get(name, []))
        report.equal(f"{name} equals its lines in the log", sorted([r[c] for c in columns]
                                                                    for r in rows), theirs)
    found = re.search(r"transforms: (\d+), wrong: (\d+)$", text, re.M)
    report.equal("log: transforms of the crossbar, instances x times x batch",
                 [config["INSTANCES"] * len(config["TAUS"]) * config["BATCH"]],
                 [int(found[1]) if found else -1])
    mine, theirs = [], []
    for design, references in CHECKERS.items():
        for form in LEVELS:
            found = re.search(rf"{design}, {form}: vectors (\d+); crossbar outputs (\d+)$", text,
                              re.M)
            mine += ([len(words(run, run.path(f"rtl/{design}_syndromes.hex"))),
                      config["DRIFT_OUTPUTS"] + config["DRIFT_CORRECT"]] if form == "RTL" else
                     [state["netlist vectors"].get(design, -1), len(state["netlist part"])])
            theirs += [int(found[1]), int(found[2])] if found else [-1, -1]
    report.equal("log: vectors and outputs of the crossbar of each checker, RTL and netlist",
                 mine, theirs)
    found = re.search(r"R0 tables of omega\^\(-i\), omega\^\(-2i\) and omega\^t: (\w+)$", text,
                      re.M)
    report.equal("log: R0 line of the tables", [True, "True"],
                 [tables_good, found[1] if found else "missing"])
    return {name: value == "PASS" for name, value in
            re.findall(r"^\[[^\]]*\] (G\d_\w+): (PASS|FAIL)$", text, re.M)}


# ---- I: Record (R4) ------------------------------------------------------------------------

PROTOCOL = "experiments/E26/E26_protocol.md"
LABELS = {"checker3": "three references", "checker4": "four references", "ntt": "digital transform"}
NUMBER = re.compile(r"(?<![\w.^-])(?:\d{1,3}(?: \d{3})+|\d+)(?:\.\d+)?(?![\w]|\.\d)")


class Near:
    """A value that the Record rounds to a step coarser than its last digit (areas to 100 um^2)."""

    def __init__(self, value, step):
        self.value, self.step = value, step

    def __format__(self, spec):
        return format(self.value, spec)


class Each(tuple):
    """Several values that one number of the Record stands for; each must round to it."""

    def __format__(self, spec):
        return "/".join(format(v, spec) for v in self)


def agrees(printed, mine):
    """A number as the Record prints it against mine, rounded as the Record rounds it; words and
    labels must be equal."""
    if isinstance(mine, Each):
        return all(agrees(printed, v) for v in mine)
    if isinstance(mine, Near):
        value = printed.replace(" ", "")
        return (re.fullmatch(r"\d+(?:\.\d+)?", value) is not None
                and abs(float(value) - mine.value) <= mine.step / 2 + 1e-9)
    if isinstance(mine, str):
        return printed == mine
    value = printed.replace(" ", "")
    if not re.fullmatch(r"\d+(?:\.\d+)?", value):
        return False
    decimals = len(value.split(".")[1]) if "." in value else 0
    return abs(float(value) - float(mine)) <= 0.5 * 10 ** -decimals + 1e-9


class Record:
    """Items on the Record: each pattern takes numbers of the Record, which must equal my values as
    the Record rounds them; I keep the places of the numbers that an item has taken."""

    def __init__(self, report, text):
        self.report, self.text, self.taken = report, text, []

    def numbers(self, label, pattern, mine):
        found = re.search(pattern, self.text)
        if not found:
            self.report.count(f"Record: {label}", len(mine), len(mine), "not found in the Record")
            return
        printed = found.groups()
        self.taken += [found.span(g) for g in range(1, len(printed) + 1)]
        differ = (sum(not agrees(p, m) for p, m in zip(printed, mine))
                  + abs(len(printed) - len(mine)))
        shown = [m if isinstance(m, str) else f"{m:.6g}" for m in mine]
        self.report.count(f"Record: {label}", len(mine), differ, "" if not differ else
                          f"Record {', '.join(printed)}; mine {', '.join(shown)}")

    def sentence(self, label, phrase, holds, detail=""):
        present = phrase in self.text
        self.report.count(f"Record, sentence: {label}", 1, int(not (present and holds)),
                          detail if present else "not found in the Record")


def one(values):
    """The value that all of them share, or None."""
    values = list(values)
    return values[0] if values and all(v == values[0] for v in values) else None


def connections(text):
    """Cell and the nets of the pins of every instance of a netlist (net names without spaces)."""
    cells = {}
    for cell, name, body in re.findall(r"^\s*sky130_fd_sc_hd__(\w+)\s+(\S+)\s*\(\n(.*?)\n\s*\);",
                                       text, re.M | re.S):
        pins = {pin: net.replace(" ", "")
                for pin, net in re.findall(r"^\s*\.(\w+)\((.*)\),?\s*$", body, re.M)}
        cells[name.lstrip("\\")] = cell, pins
    return cells


def check_record(report, run, config, state, gates):
    report.say("I. Record (R4)")
    text = run.text(PROTOCOL).split("## Record", 1)[-1] if "## Record" in run.text(PROTOCOL) else ""
    if f"run `{run.name}`" not in text:
        report.count("Record: not of this run, not checked", 0, 0, may_be_empty=True)
        return None
    own = re.search(r"^- .*\*\*R3\*\* and \*\*R4\*\*.*$", text, re.M)
    body = text if not own else text[:own.start()] + " " * len(own[0]) + text[own.end():]
    record = Record(report, body)
    if own and "**R0**" in own[0]:
        log = run.text(f"logs/E26/E26_{run.name}.log")
        lines = re.findall(r"^\[[^\]]*\] R0 (tables of .*|batch equals .*): (\w+)$", log, re.M)
        report.count("Record, sentence: R0, the tables and the batch of the crossbar as the log "
                     "shows", 3, (len(lines) != 2) + sum(v != "True" for _, v in lines)
                     + (not state.get("tables")), f"log: {', '.join(v for _, v in lines)}")
    rtl = run.path("rtl")
    log = run.text(f"logs/E26/E26_{run.name}.log")
    times = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d):(\d\d):\d\d [A-Z]+\]", log, re.M)
    rows = table(run, run.path("rtl.csv"))
    outcomes = table(run, run.path("outcomes.csv"))
    built = {(r["design"], r["build"]): r for r in table(run, run.path("implementation.csv"))}
    energy = table(run, run.path("energy.csv"))
    compared = {(r["part"], r["build"]): r for r in table(run, run.path("comparison.csv"))}
    array = {r["quantity"]: float(r[config["CONVERTER"]]) for r in table(run, config["ARRAY_CSV"])}
    words_of = {d: len(words(run, f"{rtl}/{d}_syndromes.hex")) for d in CHECKERS}
    drift = config["DRIFT_OUTPUTS"] + config["DRIFT_CORRECT"]
    passed = "PASS" if gates and all(gates.values()) else "FAIL"
    value = lambda r, c: float(r.get(c) or "nan")

    record.numbers("run, its first and last line of the log, G1 to G4",
                   r"Formal run `([^`]+)` \((\d\d):(\d\d) to (\d\d):(\d\d) JST\)[^\n]*"
                   r"G1 to G4 (PASS|FAIL)",
                   [run.name, *map(int, times[0]), *map(int, times[-1]), passed]
                   if times else [run.name] + [-1] * 4 + [passed])

    # vectors
    names = {d: run.text(f"{rtl}/{d}_sets.txt").splitlines() for d in CHECKERS}
    zero = {d: names[d].count("transforms, wrong with s0 = 0") for d in CHECKERS}
    wrong = re.search(r"transforms: (\d+), wrong: (\d+)$", log, re.M)
    all_taken = one(zero.values()) if one(zero.values()) is not None and \
        one(zero.values()) < config["VEC_ZERO_S0"] else -1
    record.numbers("syndromes of each checker, each a complete output",
                   r"\*\*Vectors\*\*: (\d+) sets of syndromes for the checker with three "
                   r"references and (\d+) for four, each also as a complete output",
                   [words_of[d] if len(words(run, f"{rtl}/{d}_vectors_y.hex")) == words_of[d] * N
                    else -1 for d in CHECKERS])
    record.numbers("wrong transforms (log), those with s0 = 0, all taken (below the plan's limit)",
                   r"the ([\d ]+) wrong transforms have (\d+) with s0 = (0), all taken",
                   [int(wrong[2]) if wrong else -1, all_taken, 0])
    record.numbers("crossbar outputs; the part of the netlists",
                   r"(\d+) outputs of the crossbar model\. The netlists take (\d+) and (\d+) of "
                   r"the complete outputs and (\d+) of the crossbar outputs",
                   [drift, *(state["netlist vectors"].get(d, -1) for d in CHECKERS),
                    len(state["netlist part"])])

    # G1, G2
    record.numbers("G1: no mismatch; outputs back to back and at the cadence of the array",
                   r"\*\*G1\*\* \(`rtl.csv`\): (no) mismatch[^\n]*on (\d+) and (\d+) outputs "
                   r"back to back and on the (\d+) crossbar outputs at the cadence of the array",
                   ["no" if gates.get("G1_verdicts_equal_the_decision")
                    and all(r["mismatches"] == "0" for r in rows) else "a",
                    *(words_of[d] + drift for d in CHECKERS), drift])
    record.sentence("G1 holds for the verdicts of every activity window",
                    "and the verdicts of every activity window", state.get("window verdicts") == 0,
                    f"{state.get('window verdicts')} values differ")
    transform = [r for r in rows if r["design"] == "ntt"]
    latency = one([r["latency_min"] for r in transform] + [r["latency_max"] for r in transform])
    record.numbers("G2: inputs and cycles of the digital transform",
                   r"\*\*G2\*\*: the digital transform equals W x mod q on all (\d+) inputs in RTL "
                   r"and in both netlists, (\d+) cycles each",
                   [one(int(r["count"]) for r in transform) or -1, int(latency) if latency else -1])

    # G3: slack, and the pins over the limits
    slack = {k: {c: value(r, c) for c in ("setup_slack_ns", "hold_slack_ns",
                                          "setup_slack_with_io_ns", "hold_slack_with_io_ns")}
             for k, r in built.items()}
    low = min(slack, key=lambda k: slack[k]["setup_slack_ns"])
    high = max(slack, key=lambda k: slack[k]["setup_slack_ns"])
    column = lambda c: [s[c] for s in slack.values()]
    record.numbers("G3: setup and hold slack, where they are smallest and largest",
                   r"setup slack between registers ([\d.]+) ns \(([a-z ]+), (gated|ungated)\) to "
                   r"([\d.]+) ns \(([a-z ]+), (gated|ungated)\), and ([\d.]+) ns or more with "
                   r"every input, the reset among them, and every output at the clock edge; hold "
                   r"slack ([\d.]+) to ([\d.]+) ns between registers and ([\d.]+) to ([\d.]+) ns "
                   r"with inputs and outputs",
                   [slack[low]["setup_slack_ns"], LABELS[low[0]], low[1],
                    slack[high]["setup_slack_ns"], LABELS[high[0]], high[1],
                    min(column("setup_slack_with_io_ns")), min(column("hold_slack_ns")),
                    max(column("hold_slack_ns")), min(column("hold_slack_with_io_ns")),
                    max(column("hold_slack_with_io_ns"))])
    pins = {}
    for design in DESIGNS:
        for build in BUILDS:
            sections, name = {}, None
            for line in run.text(f"{OUT}/timing_io_{design}_{build}.txt").splitlines():
                if line in ("max slew", "max capacitance", "max fanout") or line.startswith("Net "):
                    name = line
                elif name and line.endswith("(VIOLATED)"):
                    sections.setdefault(name, set()).add(line.split()[0])
            pins[design, build] = sections.get("max slew", set()), sections.get("max capacitance",
                                                                                set())
    over = sum(len(a) + len(b) for a, b in pins.values())
    record.sentence("at the typical corner no pin of any netlist over a transition or capacitance "
                    "limit", "At the typical corner no pin of any netlist exceeds a transition or "
                    "capacitance limit", over == 0, f"{over} pins over a limit")
    # the slow corner: the clock that each netlist needs there, its pins over the limits, and
    # whether a checker keeps pace with the array (still 7.81 us a transform) at that clock
    needed = {k: value(r, "clock_needed_slow_corner_ns") for k, r in built.items()}
    slew = {k: value(r, "max_transition_violations_slow_corner") for k, r in built.items()}
    capacity = {k: value(r, "max_capacitance_violations_slow_corner") for k, r in built.items()}
    record.numbers("slow corner: the clocks the netlists need, and their pins over the limits",
                   r"\*\*Slow corner\*\* \(`implementation.csv`\): the netlists need a clock "
                   r"of ([\d.]+) ns \(three references\), ([\d.]+) and ([\d.]+) ns \(four, "
                   r"ungated and gated\) and ([\d.]+) and ([\d.]+) ns \(digital transform, gated "
                   r"and ungated\) instead of (\d+) ns, and there the checkers with four "
                   r"references have (\d+) \(gated\) and (\d+) \(ungated\) pins above the "
                   r"transition limit and (\d+) "
                   r"above the capacitance limit, the ungated one with three references (\d+) "
                   r"above the transition limit\.",
                   [Each(needed["checker3", b] for b in BUILDS), needed["checker4", "ungated"],
                    needed["checker4", "gated"], needed["ntt", "gated"], needed["ntt", "ungated"],
                    config["CLOCK_NS"], slew["checker4", "gated"], slew["checker4", "ungated"],
                    Each(capacity["checker4", b] for b in BUILDS), slew["checker3", "ungated"]])
    named = {("checker4", "gated"), ("checker4", "ungated"), ("checker3", "ungated")}
    rest = sum(slew[k] + capacity[k] for k in built if k not in named)
    rest += capacity.get(("checker3", "ungated"), 0)
    record.sentence("slow corner: no other netlist has a pin over a limit",
                    "the ungated one with three references", rest == 0,
                    f"{rest:.0f} other pins over a limit")

    # G4: the stream files at the two cadences
    def streams(design, cadence):
        references = CHECKERS[design]
        for form, level in LEVELS.items():
            for build in BUILDS:
                found, _ = result_lines(run, f"{rtl}/stream_drift_{design}_{level}_{build}_"
                                             f"{cadence}.txt",
                                        {"C": 8 if references == 4 else 5, "T": 2})
                yield found
    longest = {d: max(int(f["C"][:, -1].max()) for f in streams(d, "slow")) for d in CHECKERS}
    waited = {c: [int(f["T"][0, 1]) for d in CHECKERS for f in streams(d, c)] for c in CADENCES}
    record.sentence("at the cadence of the array no output waits",
                    "at the cadence of the array no output waits", not any(waited["slow"]),
                    f"cycles waited {sorted(set(waited['slow']))}")
    record.numbers("G4: the latest verdict at the cadence of the array, against its period",
                   r"at most (\d+) cycles \(three references\) and (\d+) cycles \(four\) after the "
                   r"last coefficient of its transform, against (\d+)\.",
                   [longest["checker3"], longest["checker4"], state.get("slot", -1)])
    # back to back: the decision length past which the next transform waits, from the decision
    # units of both builds and the streams of the RTL, whose vectors are those of the decisions
    decisions, shortest_wait, longest_free = {}, [], []
    for design, references in CHECKERS.items():
        given = packed_syndromes(run, f"{rtl}/{design}_syndromes.hex", references)
        for build in BUILDS:
            found, _ = result_lines(run, f"{rtl}/decide_{design}_{build}.txt",
                                    {"V": 7 if references == 4 else 4})
            fields, cycles = six(found["V"][:, :-1], references), found["V"][:, -1]
            decisions[design, build] = fields, cycles, given
            stream, _ = result_lines(run, f"{rtl}/stream_vectors_{design}_rtl_{build}.txt",
                                     {"C": 8 if references == 4 else 5, "T": 2})
            if len(stream["C"]) != len(cycles) or not len(cycles):
                shortest_wait.append(-1)
                continue
            wait = stream["C"][:, -1] - (cycles + 1)     # a verdict comes a cycle after
            free = np.r_[True, wait[:-1] == 0]           # the one before did not wait itself
            before = np.r_[0, cycles[:-1]]
            waits = free & (wait > 0)
            shortest_wait.append(int(before[waits].min()) if waits.any() else -1)
            longest_free.append(int(before[free & (wait == 0)].max()))
    edge = one(shortest_wait)
    threshold = edge - 1 if edge and edge > 0 and max(longest_free) < edge else -1
    record.numbers("G4: back to back, the decisions that make the next transform wait",
                   r"a decision longer than (\d+) cycles \((\d+) \+ (\d+), the cadence back to "
                   r"back\) makes the next transform wait",
                   [threshold, 1, config["FAST"][0] * N + config["FAST"][1]])

    # keeping pace at the slow corner: a stream of 1 + 256 cycles and a decision must each take
    # less than the array's 7.81 us at the clock that the netlist needs there
    period = array["read_latency_ns"]
    longest = {d: max(int(c.max()) for (name, _), (f, c, s) in decisions.items() if name == d) + 1
               for d in CHECKERS}
    shorter = max(int(c[c < longest["checker4"] - 1].max())
                  for (name, _), (f, c, s) in decisions.items() if name == "checker4") + 1
    clock3 = max(needed["checker3", b] for b in BUILDS)
    clock4 = max(needed["checker4", b] for b in BUILDS)
    stream = 1 + config["FAST"][0] * N
    record.numbers("slow corner: the checkers against the array at the clock they need there",
                   r"With the array still at ([\d.]+) µs per transform, the checker with three "
                   r"references would keep pace at ([\d.]+) ns \(reading (\d+) cycles takes "
                   r"([\d.]+) µs, its longest decision of (\d+) cycles ([\d.]+) µs\); the one "
                   r"with four would not after a decision of two errors \((\d+) cycles, "
                   r"([\d.]+) µs at ([\d.]+) ns\)",
                   [period / 1000, clock3, stream, stream * clock3 / 1000, longest["checker3"],
                    longest["checker3"] * clock3 / 1000, longest["checker4"],
                    longest["checker4"] * clock4 / 1000, clock4])
    record.sentence("slow corner: three references keep pace; four fall behind after two errors "
                    "and catch up only on shorter decisions",
                    "would catch up only on shorter decisions",
                    max(stream, longest["checker3"]) * clock3 < period
                    and longest["checker4"] * clock4 > period and stream * clock4 < period
                    and shorter * clock4 < period,
                    f"three references {max(stream, longest['checker3']) * clock3:.0f} ns, four "
                    f"{longest['checker4'] * clock4:.0f} ns after two errors and "
                    f"{shorter * clock4:.0f} ns after the longest other decision ({shorter} "
                    f"cycles), against {period:.0f} ns")

    # cycles of a decision by verdict, from the decision units of both builds
    def span(design, pick):
        chosen = np.concatenate([c[pick(f, s)] for (d, _), (f, c, s) in decisions.items()
                                 if d == design])
        return (int(chosen.min()), int(chosen.max())) if len(chosen) else (-1, -1)

    def no_coordinate(f, s):                 # s0 s2 = s1^2 with t = s1 / s0 no omega^-i
        t = s[:, 1] * INVERSE[s[:, 0]] % Q
        return ((s[:, 0] != 0) & ((s[:, 0] * s[:, 2] - s[:, 1] ** 2) % Q == 0)
                & (POSITION[t] < 0))
    single = lambda lo_hi: lo_hi[0] if lo_hi[0] == lo_hi[1] else -1
    c3_rejected = span("checker3", lambda f, s: (f[:, 0] == REJECTED) & ~no_coordinate(f, s))
    c3_far = span("checker3", lambda f, s: (f[:, 0] == REJECTED) & no_coordinate(f, s))
    record.numbers("cycles of a decision by verdict",
                   r"three references, clean (\d+), rejected (\d+) to (\d+) and, when the ratio t "
                   r"is no coordinate, (\d+), corrected (\d+) to (\d+); four references, clean "
                   r"(\d+), one error corrected (\d+) to (\d+), two errors corrected (\d+), "
                   r"rejected (\d+) to (\d+)\.",
                   [single(span("checker3", lambda f, s: f[:, 0] == CLEAN)), *c3_rejected,
                    single(c3_far), *span("checker3", lambda f, s: f[:, 0] == CORRECTED),
                    single(span("checker4", lambda f, s: f[:, 0] == CLEAN)),
                    *span("checker4", lambda f, s: (f[:, 0] == CORRECTED) & (f[:, 1] == 1)),
                    single(span("checker4", lambda f, s: (f[:, 0] == CORRECTED) & (f[:, 1] == 2))),
                    *span("checker4", lambda f, s: f[:, 0] == REJECTED)])

    # circuits
    for design in DESIGNS:
        for build in BUILDS:
            r = built.get((design, build), {})
            label = (fr"checker, ({CHECKERS[design]}) references" if design in CHECKERS
                     else "digital transform")
            record.numbers(f"circuits: {design} {build} (areas to 100 um^2)",
                           rf"\| {label} \| {build} \| ([\d ]+) \| ([\d ]+) \| ([\d ]+) "
                           rf"\| (\d+) \|",
                           [*([CHECKERS[design]] if design in CHECKERS else []),
                            Near(value(r, "area_um2"), 100),
                            *(value(r, c) for c in ("cells", "flip_flops", "clock_gates"))])
    gated, ungated = built.get(("ntt", "gated"), {}), built.get(("ntt", "ungated"), {})
    record.numbers("area of the digital transform with and without clock gates; its write buffers",
                   r"The gated digital transform has (\d+) % less area: the (\d+) clock gates of "
                   r"the storage words take the place of the multiplexers that hold the words, and "
                   r"it adds (\d+) write buffers\.",
                   [100 * (1 - value(gated, "area_um2") / value(ungated, "area_um2")),
                    value(gated, "clock_gates") - 2, state.get("write buffers", -1)])
    extra = value(ungated, "cells") - value(gated, "cells")
    record.sentence("the clock gates of the storage words take the place of the multiplexers that "
                    "hold the words (at least one more cell per storage bit without them)",
                    "take the place of the multiplexers that hold the words", extra >= N * 13,
                    f"{extra:.0f} more cells without clock gates for {N * 13} storage bits")

    # energy per transform, gated, at the cadence of the array
    def per(design, window, build="gated"):
        part = "digital transform" if design == "ntt" else f"{design}, {window}"
        return value(compared.get((part, build), {}), "energy_per_transform_nJ")
    record.numbers("energy table: its windows, its columns",
                   r"windows of (\d+) transforms in steady state[^\n]*\n\n\s*\| kind \| (\d) "
                   r"references \(nJ\) \| (\d) references \(nJ\) \|",
                   [one(int(r["transforms"]) for r in energy if r["design"] in CHECKERS
                        and r["window"] != "idle") or -1, 3, 4])
    kinds = {d: [KINDS[k] for k, c in WINDOWS[d] if c == "slow"] for d in CHECKERS}
    labels = {"two wrong coefficients of any value": "two wrong coefficients of other values"}
    for kind in [*KINDS, "the outputs of E21.1"]:
        record.numbers(f"energy table: {kind}",
                       rf"\| {re.escape(labels.get(kind, kind))} \| *([\d.]*) *\| *([\d.]*) *\|",
                       [per(d, f"{kind}, slow") if kind in kinds[d] or "E21.1" in kind else ""
                        for d in CHECKERS])
    array_energy = array["read_energy_pJ"] / 1000
    digital = per("ntt", "")
    windows = {d: [per(d, f"{k}, slow") for k in kinds[d]] for d in CHECKERS}
    whole = {d: per(d, "the outputs of E21.1, slow") for d in CHECKERS}
    for name, against, pattern in (
            ("array", array_energy,
             r"Against the array, ([\d.]+) nJ per transform: ([\d.]+) % to ([\d.]+) % with three "
             r"references and ([\d.]+) % to ([\d.]+) % with four, ([\d.]+) % and ([\d.]+) % over "
             r"the outputs of E21\.1\."),
            ("gated digital transform", digital,
             r"Against the gated digital transform, ([\d.]+) nJ: ([\d.]+) % to ([\d.]+) % and "
             r"([\d.]+) % to ([\d.]+) %, ([\d.]+) % and ([\d.]+) % over the outputs of E21\.1\.")):
        record.numbers(f"shares of the {name}, recomputed from comparison.csv", pattern,
                       [against, *(100 * f(windows[d]) / against for d in CHECKERS
                                   for f in (min, max)),
                        *(100 * whole[d] / against for d in CHECKERS)])
    back = {r["build"]: r for r in energy if r["design"] == "ntt" and r["window"] == NTT_WINDOW}
    record.numbers("the digital transform: storage and power back to back",
                   r"\((\d+) of its (\d+) flip-flops hold the storage; back to back it draws "
                   r"([\d.]+) mW sequential, ([\d.]+) mW combinational, ([\d.]+) mW in its clock "
                   r"gates and ([\d.]+) mW on the clock net from the input pin\)",
                   [N * 13, value(gated, "flip_flops"),
                    *(value(back.get("gated", {}), c) for c in
                      ("sequential_mW", "combinational_mW", "clock_mW", "clock_pin_net_mW"))])
    record.numbers("the array against the digital transform (the area ratio to tens)",
                   r"The array takes about (\d+) times its energy and its chip about (\d+) times "
                   r"its cell area \(([\d.]+) mm² against ([\d.]+) mm²\), and finishes a transform "
                   r"in ([\d.]+) µs against ([\d.]+) µs\.",
                   [array_energy / digital,
                    Near(array["chip_area_mm2"] / (value(gated, "area_um2") / 1e6), 10),
                    array["chip_area_mm2"], value(gated, "area_um2") / 1e6,
                    array["read_latency_ns"] / 1000, NTT_LATENCY * config["CLOCK_NS"] / 1000])
    earlier = compared.get(("checker of E21.1, no error", "ungated"), {})
    of_e21 = [r for r in table(run, config["E21_IMPLEMENTATION"])
              if r["rule"] == "all" and r["output"] == "no error"]
    record.numbers("the checker of E21.1 with and without its clock net, and the checker with "
                   "three references without gates",
                   r"The checker of E21\.1, built without clock gates, takes ([\d.]+) nJ and (\d+) "
                   r"cycles for a transform without error with its clock net from the input pin "
                   r"\(([\d.]+) nJ without\); the checker with three references takes ([\d.]+) nJ "
                   r"without clock gates\.",
                   [value(earlier, "energy_per_transform_nJ"),
                    value(earlier, "cycles_per_transform"),
                    value(of_e21[0], "energy_nJ") if of_e21 else -1,
                    per("checker3", "no error, slow", "ungated")])

    # clock gates, rest and the clock net
    record.numbers("without clock gates, per transform without error",
                   r"without them a transform without error costs ([\d.]+) nJ \(three references\) "
                   r"and ([\d.]+) nJ \(four\) instead of ([\d.]+) and ([\d.]+), and a digital "
                   r"transform ([\d.]+) nJ instead of ([\d.]+)\.",
                   [per("checker3", "no error, slow", "ungated"),
                    per("checker4", "no error, slow", "ungated"),
                    per("checker3", "no error, slow"), per("checker4", "no error, slow"),
                    per("ntt", "", "ungated"), digital])
    idle = {(r["design"], r["build"]): r for r in energy if r["window"] == "idle"}
    rest = lambda d, b, c="power_mW": value(idle.get((d, b), {}), c)
    record.numbers("at rest after reset, and the clock net from the input pin",
                   r"At rest \(`energy.csv`, (\d+) cycles after reset\) the gated checkers take "
                   r"([\d.]+) mW and ([\d.]+) mW on the clock net from the input pin, the ungated "
                   r"ones ([\d.]+) and ([\d.]+) mW and ([\d.]+) and ([\d.]+) mW; the digital "
                   r"transform ([\d.]+) mW in its clock gates and ([\d.]+) mW on that net gated, "
                   r"([\d.]+) and ([\d.]+) mW ungated \(`implementation.csv`: ([\d.]+) pF and "
                   r"([\d.]+) pF on the net\)",
                   [one(int(r["cycles"]) for r in idle.values()) or -1,
                    Each(rest(d, "gated") for d in CHECKERS),
                    Each(rest(d, "gated", "clock_pin_net_mW") for d in CHECKERS),
                    rest("checker3", "ungated"), rest("checker4", "ungated"),
                    rest("checker3", "ungated", "clock_pin_net_mW"),
                    rest("checker4", "ungated", "clock_pin_net_mW"),
                    rest("ntt", "gated", "clock_mW"), rest("ntt", "gated", "clock_pin_net_mW"),
                    rest("ntt", "ungated"), rest("ntt", "ungated", "clock_pin_net_mW"),
                    value(gated, "clock_pin_net_pF"), value(ungated, "clock_pin_net_pF")])
    share = rest("ntt", "gated", "clock_mW") / rest("ntt", "gated")
    record.sentence("at rest the gated digital transform draws its power in its clock gates",
                    "mW in its clock gates and", share > 0.99, f"clock {share:.4%} of the power")

    # crossbar outputs
    def outcome(design, form, column):
        return one(int(r[column]) for r in outcomes if r["design"] == design
                   and r["model"] == form)
    harmless = sum(int(r[c]) for r in outcomes for c in ("silent", "wrong_repair", "false_alarm"))
    record.numbers("outcomes of the crossbar outputs in RTL",
                   r"\(`outcomes.csv`, (\d+) wrong and (\d+) right\): three references (\d+) "
                   r"repaired and (\d+) rejected, four references (\d+) repaired and (\d+) "
                   r"rejected; the (\d+) right outputs clean; (none) silent, repaired wrongly or a "
                   r"false alarm",
                   [config["DRIFT_OUTPUTS"], config["DRIFT_CORRECT"],
                    *(outcome(d, "RTL", c) for d in CHECKERS for c in ("repaired", "rejected")),
                    one(outcome(d, "RTL", "correct_output") for d in CHECKERS),
                    "none" if harmless == 0 else str(harmless)])
    record.numbers("outcomes of the crossbar outputs in the netlists",
                   r"The netlists on their (\d+) wrong and (\d+) right: (\d+) repaired and (\d+) "
                   r"rejected \(three references\), (\d+) and (\d+) \(four\), (\d+) clean",
                   [config["NET_DRIFT_WRONG"], config["NET_DRIFT_RIGHT"],
                    *(outcome(d, "netlist", c) for d in CHECKERS for c in ("repaired", "rejected")),
                    one(outcome(d, "netlist", "correct_output") for d in CHECKERS)])
    record.numbers("records of the crossbar outputs",
                   r"errors and inputs of the (\d+) crossbar outputs",
                   [run.crossbar()["e"].shape[1]])

    # every number of the Record is taken by an item; names in backquotes are not numbers
    plain = re.sub(r"`[^`]*`", lambda m: " " * len(m[0]), body)
    numbers = [m for m in NUMBER.finditer(plain)]
    left = [m[0] for m in numbers if not any(a <= m.start() and m.end() <= b
                                             for a, b in record.taken)]
    report.count("Record: every number is checked by an item", len(numbers), len(left),
                 ", ".join(left[:6]))
    return own


def check_own_line(report, own):
    """The line of the Record on this check, once written, must state what this check finds."""
    if own is None:
        report.count("Record: line on R3 and R4 not written yet", 0, 0, may_be_empty=True)
        return
    stated = re.search(r": (PASS|FAIL) on this run", own[0])
    items = re.search(r"(\d+) items", own[0])
    mine = ["PASS" if report.passed else "FAIL"] + ([str(report.items + 1)] if items else [])
    report.equal("Record: the line on R3 and R4 states the result of this check", mine,
                 [stated[1] if stated else "missing"] + ([items[1]] if items else []))


# ---- the whole check -----------------------------------------------------------------------

def check(run, quiet=False):
    report = Report(quiet)
    report.say(f"E26 independent check of {run.name}")
    expected = expected_files(run)
    missing = [p for p in expected if not run.exists(p)]
    report.count("files of the run, the plan, the tables, the reports and the log", len(expected),
                 len(missing), ", ".join(Path(p).name for p in missing[:3]))
    if missing:
        report.say(f"R3 and R4 independent check: FAIL ({report.items} items, "
                   f"{len(report.failed)} failed)")
        return report
    stored = json.loads(run.text(run.path("config.json")))
    config = stored["config"]
    state = {"G1": [], "G2": [], "G3": False, "G4": [], "rtl": {}, "drift": {}, "outcomes": {},
             "period": {}, "netlist vectors": {}, "netlist part": [], "clock net": {}}
    tables_good = check_plan(report, run, stored)
    state["tables"] = tables_good
    check_decision(report, run, config, state)
    check_outputs(report, run, config, state)
    rows = table(run, run.path("rtl.csv"))
    for test in ("decision", "stream"):
        compare_rows(report, f"rtl.csv, test {test}: rows, counts, mismatches, latencies, cycles",
                     rows, state["rtl"], COUNTS, lambda r, t=test: r["test"] == t)
    check_crossbar(report, run, config, state)
    check_transform(report, run, config, state)
    compare_rows(report, "rtl.csv, test transform: rows, count, mismatches, latencies", rows,
                 state["rtl"], COUNTS, lambda r: r["test"] == "transform")
    report.equal("rtl.csv: no other rows", [len(state["rtl"])], [len(rows)])
    check_implementation(report, run, config, state)
    check_scripts(report, run, config, stored)
    check_energy(report, run, config, state)
    logged = check_log(report, run, config, state, tables_good)

    report.say("gates")
    checker_rows = [r for r in rows if r["design"] in CHECKERS]
    slow = state["G4"]
    mine = {"G1_verdicts_equal_the_decision": bool(state["G1"]) and not any(state["G1"])
                and all(r["mismatches"] == "0" for r in checker_rows),
            "G2_transform_equals_the_matrix": len(state["G2"]) == 5 and not any(state["G2"])
                and all(r["mismatches"] == "0" for r in rows if r["design"] == "ntt"),
            "G3_timing_met": state["G3"],
            "G4_check_keeps_pace_with_the_array": len(slow) == 2 * 4
                and not any(s[0] for s in slow)}
    details = {"G1_verdicts_equal_the_decision": f"{sum(state['G1'])} lines differ in "
                                                 f"{len(state['G1'])} files",
               "G2_transform_equals_the_matrix": f"{sum(state['G2'])} outputs differ in "
                                                 f"{len(state['G2'])} files",
               "G3_timing_met": "",
               "G4_check_keeps_pace_with_the_array":
                   f"longest latency at the slow cadence {max([s[1] for s in slow] or [-1])} < "
                   f"{state.get('slot')} cycles, waited {sorted({str(s[2]) for s in slow})}"}
    for name in sorted(set(mine) | set(logged) | set(stored["gates"])):
        report.equal(name, [True, True, True],
                     [bool(mine.get(name)), bool(logged.get(name)),
                      bool(stored["gates"].get(name))],
                     f"this check {'PASS' if mine.get(name) else 'FAIL'}, log "
                     f"{'PASS' if logged.get(name) else 'FAIL or missing'}, config.json "
                     f"{stored['gates'].get(name)}" + (f"; {details[name]}" if details.get(name)
                                                       else ""))
    own = check_record(report, run, config, state, mine)
    check_own_line(report, own)
    report.say(f"R3 and R4 independent check: {'PASS' if report.passed else 'FAIL'} "
               f"({report.items} items, {len(report.failed)} failed)")
    return report


# ---- planted errors ------------------------------------------------------------------------

def plant_verdict(text):
    lines = text.split("\n")
    k = next(i for i, line in enumerate(lines) if line.startswith("V 1 "))
    lines[k] = "V 2 " + lines[k][4:]
    return "\n".join(lines), f"line {k + 1}: verdict 1 made 2"


def rewrite_csv(text, change):
    rows = list(csv.reader(io.StringIO(text)))
    note = change(rows)
    out = io.StringIO()
    csv.writer(out, lineterminator="\r\n" if "\r\n" in text else "\n").writerows(rows)
    return out.getvalue(), note


def plant_count(text):
    def change(rows):
        head = rows[0]
        k = next(i for i, r in enumerate(rows) if r[head.index("test")] == "stream"
                 and r[head.index("model")] == "netlist")
        c = head.index("rejected")
        rows[k][c] = str(int(rows[k][c]) + 1)
        return f"row {k}: rejected {int(rows[k][c]) - 1} made {rows[k][c]}"
    return rewrite_csv(text, change)


def plant_power(text):
    def change(rows):
        head = rows[0]
        k = next(i for i, r in enumerate(rows) if r[head.index("design")] == "checker4"
                 and r[head.index("window")] != "idle")
        c = head.index("power_mW")
        old = rows[k][c]
        rows[k][c] = str(round(float(old) + 0.001, 6))
        return f"row {k}: power_mW {old} made {rows[k][c]}"
    return rewrite_csv(text, change)


def plant_output(text):
    lines = text.split("\n")
    k = [i for i, line in enumerate(lines) if line.startswith("Y ")][-1]
    fields = lines[k].split()
    fields[18] = str((int(fields[18]) + 1) % Q)          # y_16 of the last case
    lines[k] = " ".join(fields)
    return "\n".join(lines), f"line {k + 1}: y_16 of case {fields[1]} made {fields[18]}"


def plant_in_record(pattern, change):
    """A number of the Record, the first that the pattern finds, changed."""
    def plant(text):
        head, record = text.split("## Record", 1)
        found = re.search(pattern, record)
        if not found:
            raise LookupError("no such number in the Record")
        new = change(found[1])
        record = record[:found.start(1)] + new + record[found.end(1):]
        return head + "## Record" + record, f"'{found[0]}': {found[1]} made {new}"
    return plant


def one_more_in_the_last_digit(printed):
    decimals = len(printed.split(".")[1]) if "." in printed else 0
    return f"{float(printed) + 10 ** -decimals:.{decimals}f}"


PLANTS = [("a verdict", "rtl/decide_checker4_gated.txt", plant_verdict),
          ("a count", "rtl.csv", plant_count),
          ("a power value", "energy.csv", plant_power),
          ("a transform output", "rtl/ntt_netlist_ungated.txt", plant_output),
          ("a share in the Record", PROTOCOL,
           plant_in_record(r"(\d+\.\d+) %", one_more_in_the_last_digit)),
          ("a count in the Record", PROTOCOL,
           plant_in_record(r"(\d+) repaired", one_more_in_the_last_digit))]


def selftest(run):
    """Each planted error must make items fail that pass on the run as it is."""
    before = set(check(run, quiet=True).failed)
    lines, caught = ["E26 independent check, planted errors in copies of " + run.name], True
    if before:
        lines.append(f"  items that fail already on the run as it is, not counted: {len(before)}")
    for what, name, change in PLANTS:
        try:
            copy, note = run.planted(name if name == PROTOCOL else run.path(name), change)
        except LookupError as reason:        # the Record is not written yet
            lines.append(f"  not planted: {what} in {name}: {reason}")
            continue
        failed = [text for text in check(copy, quiet=True).failed if text not in before]
        caught &= bool(failed)
        lines.append(f"  planted {what} in {name} ({note}): caught by {len(failed)} items  "
                     f"{'PASS' if failed else 'FAIL'}")
        lines += [f"      {text}" for text in failed]
    lines.append(f"selftest: {'PASS' if caught else 'FAIL'}")
    print("\n".join(lines), flush=True)
    return lines, caught


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="results/E26/<run>")
    parser.add_argument("--selftest", action="store_true",
                        help="plant one error at a time in copies held in memory; each must be "
                             "caught")
    arguments = parser.parse_args()
    folder = Path(arguments.run).resolve()
    os.chdir(ROOT)
    folder = Path(os.path.relpath(folder))
    target = folder / "independent_check.txt"
    target.unlink(missing_ok=True)
    run = Run(folder)
    report = check(run)
    target.write_text("\n".join(report.lines) + "\n")
    passed = report.passed
    if arguments.selftest:
        lines, caught = selftest(run)
        (folder / "independent_selftest.txt").write_text("\n".join(lines) + "\n")
        passed &= caught
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
