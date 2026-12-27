"""Independent check of E30.1, from its protocol and the outputs of a run.

I store A B W in slices again, draw the cells of E30 and count the wrong decisions of whole instances from
them. A digit output is good or names one decision if it equals 0 or +-2^(c s) mod A B, one number in
place of the two residues of the circuit; flagged outputs and pairs of errors are found by taking away one
place, s_(r+1) - z s_r, as in my check of E27.2. NeuroSim runs again on the six stored matrices, with the
ceiling and with the quotient of its shift-adds (with --neurosim; without it the tables are compared with
its logs only). I map the ten circuits again and let RTL and netlists take vectors of my own: every
residue in every lane, every single decision and every two of an output, lists of flags of every kind,
sums of either sign up to the ends of their width, and for the decision one set for every comparison in
it, in which all the others agree, with all pairs of values of A that have s1 = 0 or s3 = 0 alone. One
simulation holds decoders, reduction and decision at the pace of the array, on products of E30 and on
products whose sums fall below 0. Then I recount every table from the records, the reports, the files of
the run and the runs that it reads, find the right products of its circuits in a row from the digit
outputs alone, simulate windows again, form the totals from my reading of the protocol, and take every
number and claim of the Record. The one set of vectors that the run does not keep, every pair of decisions
through the RTL of the decoders, I count on a set of my own. No code of the experiment or of E30 is
imported, nor src/pcm_ntt/half_turn.py; how a report is read and a number traced comes from the
independent check of E26.1, the corrected sources of NeuroSim from that of E10.1. With --selftest I plant
one error at a time in copies in the work folder and faults in the circuits themselves, and each must be
caught; two tests of the decision and one subtraction can be left out without a change, and I show that
too.

    python3 -B experiments/E30.1/independent/e30_1_check.py --run results/E30.1/<run> \\
        --work <empty folder> [--neurosim <checkout>] [--all] [--reuse] [--selftest]
"""
import argparse
import importlib.util
import itertools
import json
import os
import re
import shutil
import sys
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "experiments/E25")]


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# how a report is read, a table compared and a number of a Record traced
C = load_module("experiments/E26.1/independent/e26_1_check.py", "e26_1_check")
number, table = C.number, C.table

Q, OMEGA, DIGITS = 7681, 5685, 13
NU_MEAN, NU_STD = 0.06, 0.0015                            # the drift model of E1
TAUS = [25, 40, 63, 100, 160]
TIMES = ["0", "1 h", "1 day", "30 days", "1 year"]
DEVICES = ["hermes1", "hermes2", "pcmlike"]
CALIBRATIONS = ["two-point, population", "two-point, per line"]
INSTANCES, BATCH = 64, {"A": 1024, "B": 2048}
CLEAN, CORRECTED, REFUSED = 0, 1, 2
FLAGGED = 1 << 40                                         # in place of a named value

def inverse(x):
    x = np.asarray(x, dtype=np.int64) % Q
    out, e = np.ones_like(x), Q - 2
    while e:
        if e & 1:
            out = out * x % Q
        x, e = x * x % Q, e >> 1
    return out


class Code:
    """The code A B on every digit output of an array with cells of c bits. One wrong decision adds
    +-2^(c s) to a digit output, so an output is good or can be named if it equals one of these values, or
    0, mod A B; `named` holds this value for every residue mod A B, FLAGGED where there is none."""

    def __init__(self, name, a, b, cell_bits):
        self.name, self.a, self.b, self.ab, self.c = name, a, b, a * b, cell_bits
        self.slices = next(n for n in range(1, 40) if 1 << cell_bits * n > self.ab * (Q - 1))
        self.values = [sign << cell_bits * s if sign > 0 else -(1 << cell_bits * s)
                       for s in range(self.slices) for sign in (1, -1)]
        self.named = np.full(self.ab, FLAGGED, dtype=np.int64)
        self.named[0] = 0
        for v in self.values:
            assert self.named[v % self.ab] == FLAGGED
            self.named[v % self.ab] = v
        self.back = pow(self.ab, -1, Q)


class Part:
    """The transform of `rows` points, its references, the plain array and those of the two codes."""

    def __init__(self, name, rows, cell_bits, codes):
        self.name, self.rows, self.c = name, rows, cell_bits
        w = pow(OMEGA, 256 // rows, Q)
        self.w = w
        self.W = np.array([[pow(w, i * j % rows, Q) for j in range(rows)] for i in range(rows)], dtype=np.int64)
        self.back = np.array([[pow(w, -i * j % rows, Q) for j in range(rows)] for i in range(rows)]) * pow(rows, -1, Q) % Q
        self.z = inverse(np.array([pow(w, i, Q) for i in range(rows)]))          # the locators
        self.H = np.array([[pow(int(z), r, Q) for z in self.z] for r in range(4)], dtype=np.int64)
        self.where = np.full(Q, -1, dtype=np.int64)
        self.where[self.z] = np.arange(rows)
        self.plain = next(n for n in range(1, 40) if 1 << cell_bits * n > Q - 1)
        span = cell_bits * (self.plain - 1) + DIGITS - 1
        self.alphabet = np.array(sorted({s * pow(2, e, Q) % Q for e in range(span + 1) for s in (1, -1)}))
        self.in_a = np.zeros(Q, dtype=bool)
        self.in_a[self.alphabet] = True
        self.codes = [Code(n, a, b, cell_bits) for n, a, b in codes]

    def slices_of(self, factor, count):
        """The cells of the array that stores factor W, slice by slice, the lowest first."""
        m = factor * self.W
        cells = [m >> self.c * s & (1 << self.c) - 1 for s in range(count)]
        assert np.array_equal(sum(v << self.c * s for s, v in enumerate(cells)), m)
        return cells

    def syndromes(self, e):
        return (self.H @ (e % Q) % Q).T


PARTS = {"A": Part("A", 256, 2, [("AN", 27, 1), ("ABN", 23, 5)]),
         "B": Part("B", 16, 1, [("AN", 67, 1), ("ABN", 79, 3)])}


# ---- my decisions --------------------------------------------------------------------------------

KINDS = ["accepted", "one repaired", "two repaired", "a pair half a turn apart rejected", "rejected",
         "one place repaired", "one place rejected", "two places repaired", "two places rejected",
         "more than two flags"]


def three_references(s, p):
    """Rule `all` of E21.1 on s_0 to s_2: nothing, one error at a locator, or rejected."""
    out = np.zeros((len(s), 6), dtype=np.int64)
    out[:, 0] = np.where(s[:, :3].any(axis=1), REFUSED, CLEAN)
    f = np.flatnonzero((s[:, 0] != 0) & (s[:, 1] * s[:, 1] % Q == s[:, 0] * s[:, 2] % Q))
    at = p.where[s[f, 1] * inverse(s[f, 0]) % Q]
    f, at = f[at >= 0], at[at >= 0]
    out[f, :4] = np.stack([np.full(len(f), CORRECTED), np.ones(len(f), dtype=np.int64), at, s[f, 0]], axis=1)
    return out


def without_place(s, z):
    """The syndromes s_(r+1) - z s_r, r = 0 to 2: those of the error without the output whose locator is z."""
    return (s[:, 1:] - z * s[:, :3]) % Q


def explained_by_two(s, p, chunk=4096):
    """Every way to explain syndromes by two errors that are not 0: (which, i, j, a, b), i < j. Without
    place j one error at i is left if the next differences grow by z_i."""
    found = [np.zeros((0, 5), dtype=np.int64)]
    for lo in range(0, len(s), chunk):
        t = s[lo:lo + chunk]
        u = [(t[:, r + 1, None] - p.z * t[:, r, None]) % Q for r in range(3)]
        m, j = np.nonzero((u[0] != 0) & (u[1] * u[1] % Q == u[0] * u[2] % Q))
        i = p.where[u[1][m, j] * inverse(u[0][m, j]) % Q]
        keep = (i >= 0) & (i < j)
        m, i, j = m[keep], i[keep], j[keep]
        a = u[0][m, j] * inverse(p.z[i] - p.z[j]) % Q
        b = (t[m, 0] - a) % Q
        found.append(np.stack([lo + m, i, j, a, b], axis=1)[b != 0])
    return np.concatenate(found)


def four_references(s, p, rule=7, flags=None):
    """The decision on (s_0 .. s_3) with the flags (how many, first, second): verdict, corrections, place
    and value of each; and the kind of the verdict."""
    n = len(s)
    out, kind = np.zeros((n, 6), dtype=np.int64), np.zeros(n, dtype=np.int64)
    flags = np.zeros((n, 3), dtype=np.int64) if flags is None else flags
    free = flags[:, 0] == 0
    bad = np.flatnonzero(free & s.any(axis=1))
    out[bad, 0], kind[bad] = REFUSED, 4
    # one error: every syndrome is z times the one before it
    single = three_references(s[bad], p)
    k = np.flatnonzero(single[:, 1] == 1)
    k = k[s[bad[k], 3] == s[bad[k], 2] * p.z[single[k, 2]] % Q]
    out[bad[k]], kind[bad[k]] = single[k], 1
    rest = bad[np.isin(np.arange(len(bad)), k, invert=True)]
    pairs = explained_by_two(s[rest], p)
    pairs = pairs[p.in_a[pairs[:, 3]] & p.in_a[pairs[:, 4]]]
    assert len(np.unique(pairs[:, 0])) == len(pairs)
    f = rest[pairs[:, 0]]
    out[f] = np.stack([np.full(len(f), CORRECTED), np.full(len(f), 2), pairs[:, 1], pairs[:, 3], pairs[:, 2],
                       pairs[:, 4]], axis=1)
    kind[f] = 2
    if rule == 7:
        lost = bad[(s[bad, 1] == 0) & (s[bad, 3] == 0)]
        out[lost], kind[lost] = [REFUSED, 0, 0, 0, 0, 0], 3
    f = np.flatnonzero(flags[:, 0] == 1)                                # s_0 is the error at the place
    fits = ~without_place(s[f], p.z[flags[f, 1]][:, None]).any(axis=1)
    kind[f] = np.where(fits, 5, 6)
    out[f, 0] = np.where(fits, CORRECTED, REFUSED)
    out[f[fits], 1:4] = np.stack([np.ones(fits.sum(), dtype=np.int64), flags[f[fits], 1], s[f[fits], 0]], axis=1)
    f = np.flatnonzero(flags[:, 0] == 2)
    zi, zj = p.z[flags[f, 1]], p.z[flags[f, 2]]
    u = without_place(s[f], zj[:, None])
    fits = (u[:, 1] == u[:, 0] * zi % Q) & (u[:, 2] == u[:, 1] * zi % Q)
    a = u[:, 0] * inverse(zi - zj) % Q
    kind[f] = np.where(fits, 7, 8)
    out[f, 0] = np.where(fits, CORRECTED, REFUSED)
    out[f[fits], 1:] = np.stack([np.full(len(f), 2), flags[f, 1], a, flags[f, 2], (s[f, 0] - a) % Q], axis=1)[fits]
    f = flags[:, 0] > 2
    out[f, 0], kind[f] = REFUSED, 9
    return out, kind


def left_over(e, d):
    """The errors e (outputs by products) after the corrections of the decisions d."""
    e = e % Q
    for k in (0, 1):
        m = np.flatnonzero(d[:, 1] > k)
        e[d[m, 2 + 2 * k], m] = (e[d[m, 2 + 2 * k], m] - d[m, 3 + 2 * k]) % Q
    return e.any(axis=0)


def outcome(d, wrong, touched=False):
    """Right without a repair, right after one, flagged, wrong."""
    refused, repaired = d[:, 0] == REFUSED, (d[:, 0] == CORRECTED) | touched
    return [int(v.sum()) for v in (~refused & ~wrong & ~repaired, ~refused & ~wrong & repaired, refused,
                                   ~refused & wrong)]


# ---- the arrays of E30 again ---------------------------------------------------------------------

def digits_of(x):
    """The input digits, all of digit 0 first: (rows, 13 B)."""
    return np.concatenate([(x >> d & 1).astype(np.float64) for d in range(DIGITS)], axis=1)


def digit_errors(deviations, bits, c):
    """The error of every digit output, sum of level x 2^(c s) over its wrong decisions, (13, rows, B), and
    the number of wrong decisions."""
    total, wrong = np.zeros((bits.shape[0], bits.shape[1]), dtype=np.int64), 0
    for s, dev in enumerate(deviations):
        level = np.rint(dev @ bits).astype(np.int64)
        wrong += int(np.count_nonzero(level))
        total += level << c * s
    return total.reshape(len(total), DIGITS, -1).transpose(1, 0, 2), wrong


WEIGHTS = (1 << np.arange(DIGITS, dtype=np.int64))[:, None, None]


class Decoded:
    """What the decoders of a code make of the digit errors E (13, rows, B): the errors that are left, in the
    sums over the digits as the reduction divides them by A B, and the list of flagged outputs."""

    def __init__(self, E, code):
        named = code.named[E % code.ab]
        self.flag = named == FLAGGED
        self.named = np.where(self.flag, 0, named)
        self.sums = (WEIGHTS * (E - self.named)).sum(axis=0)           # what the sum holds beside A B y
        self.e = self.sums % Q * code.back % Q
        self.touched = (self.named != 0).any(axis=(0, 1))
        self.list = flag_list(self.flag)


def flag_list(flag):
    """How many different outputs have a flag in some digit (3: more than two), the first and the second in
    the order in which the lanes see them: digit by digit, in each the outputs from 0 on."""
    digits, rows, count = flag.shape
    out = np.zeros((count, 3), dtype=np.int64)
    when = np.where(flag.any(axis=0), flag.argmax(axis=0) * rows + np.arange(rows)[:, None], digits * rows)
    order = np.argsort(when, axis=0, kind="stable")[:2]
    n = flag.any(axis=0).sum(axis=0)
    out[:, 0] = np.minimum(n, 3)
    out[:, 1] = np.where(n > 0, order[0], 0)
    out[:, 2] = np.where(n > 1, order[1], 0)
    return out


def schemes(p, plain, coded):
    """Outcomes of the nine schemes, the kinds of verdict of three references and of rule 7 for the plain
    array and both codes; and per code what the references see: s_0 to s_3 and the list of flags."""
    e = (WEIGHTS * plain).sum(axis=0) % Q
    wrong, s = e.any(axis=0), p.syndromes(e)
    d3 = three_references(s, p)
    out = [outcome(d3, left_over(e, d3))]
    kinds3 = [int((d3[:, 0] == v).sum()) for v in (CLEAN, CORRECTED, REFUSED)]
    kinds, seen = [], []
    for rule in (5, 7):
        d, kind = four_references(s, p, rule)
        out.append(outcome(d, left_over(e, d)))
    kinds.append(np.bincount(kind, minlength=10).tolist())
    for code, E in zip(p.codes, coded):
        r = Decoded(E, code)
        flagged, wrong = r.flag.any(axis=(0, 1)), r.e.any(axis=0)
        alone = np.zeros((len(flagged), 6), dtype=np.int64)
        alone[:, 0] = np.where(flagged, REFUSED, CLEAN)
        out.append(outcome(alone, wrong, r.touched))
        s = p.syndromes(r.e)
        for rule in (5, 7):
            d, kind = four_references(s, p, rule, r.list)
            out.append(outcome(d, left_over(r.e, d), r.touched))
        kinds.append(np.bincount(kind, minlength=10).tolist())
        seen.append(np.concatenate([s, r.list], axis=1))
    return np.array(out), np.array(kinds3), np.array(kinds), seen


class Stored:
    """What `deviations` of E25 reads of an array: its slices."""

    def __init__(self, slices):
        self.slices = slices


def arrays_of_instance(p, case, k):
    """The cell deviations of the plain array and of those of the two codes, at the five times."""
    cells = [p.slices_of(1, p.plain)] + [p.slices_of(c.ab, c.slices) for c in p.codes]
    if p.name == "A":
        out = []
        for slices in cells:
            rng = np.random.default_rng(30000 + k)
            nu = [NU_MEAN + NU_STD * rng.standard_normal(w.shape) for w in slices]
            out.append([[w * (tau ** -v / tau ** -NU_MEAN - 1.0) for w, v in zip(slices, nu)]
                        for tau in map(float, TAUS)])
        return out
    import E25_measured_devices as e25
    d, c = case
    cal = e25.calibration(DEVICES[d], 1)
    return [e25.deviations(Stored(slices), DEVICES[d], 1, cal, np.random.default_rng([3000, d, c, k, 0]),
                           CALIBRATIONS[c], np.random.default_rng([3000, d, c, k, 0, 7])) for slices in cells]


def inputs_of_instance(p, case, k, j):
    seed = [301, k, j] if p.name == "A" else [301, 3000, *case, k, j]
    return np.random.default_rng(seed).integers(0, Q, (p.rows, BATCH[p.name]))


def instance(p, case, k):
    """Everything that the records keep of one instance, from the cells on."""
    arrays = arrays_of_instance(p, case, k)
    out = {"outcome": [], "kinds3": [], "kinds": [], "wrong": [], "seen_0": [], "seen_1": []}
    for j in range(5):
        bits = digits_of(inputs_of_instance(p, case, k, j))
        errors = [digit_errors(a[j], bits, p.c) for a in arrays]
        o, k3, kinds, seen = schemes(p, errors[0][0], [e for e, _ in errors[1:]])
        for name, v in zip(out, (o, k3, kinds, [n for _, n in errors], seen[0], seen[1])):
            out[name].append(v)
    return {name: np.array(v) for name, v in out.items()}


# ---- the circuits and their simulations ----------------------------------------------------------

OUT, SCRIPTS = "synth/E30.1/out", "synth/E30.1"
GATE_RTL, SMALL, BARRETT = "rtl/E26/clock_gate.v", "rtl/E26.2/points16.v", "rtl/E5.1/modmul_barrett.v"
CHECKER = "rtl/E30.1/checker_code4.v"
SIZES = {("A", "AN"): "rtl/E30.1/code_an27.v", ("A", "ABN"): "rtl/E30.1/code_abn23x5.v",
         ("B", "AN"): "rtl/E30.1/code_an67.v", ("B", "ABN"): "rtl/E30.1/code_abn79x3.v"}
RTL, ZERO, CELL = "rtl", "zero delay", "cell delays"
SIMULATIONS = (ZERO, CELL)
DELAY = {RTL: 1.0, ZERO: 1.0, CELL: 0.35}
CLOCK_NS, VDD = 10, 1.8
PERIODS = {("A", "AN"): 1071, ("A", "ABN"): 1041, ("B", "AN"): 269, ("B", "ABN"): 269}
LONG = 300                                               # part B, two outputs to repair


class Circuit:
    """A circuit of the run: its sources, netlist, testbench and names."""

    def __init__(self, kind, part, code=None):
        self.kind, self.part, self.code = kind, part, code
        self.name = f"{kind}, {code + ', ' if code else ''}part {part}"
        self.slug = self.name.replace(", ", "_").replace(" ", "_")
        self.netlist = f"{OUT}/{self.slug}.v"
        self.points = PARTS[part].rows
        first = ([SMALL] if part == "B" else [])
        self.sizes = first + ([SIZES[part, code]] if code else [])
        self.read_first = first + [SIZES[part, code or "AN"]]            # the decision reads one too and uses nothing of it
        own = {"decoders": [GATE_RTL, "rtl/E30.1/code_front.v"], "reduction": [GATE_RTL, "rtl/E30.1/reduce_code.v"],
               "decision": [GATE_RTL, "rtl/E26/horner_step.v", "rtl/E27.2/checker_stream4.v", CHECKER, BARRETT]}
        self.sources = own[kind]
        self.top = {"decoders": "code_front", "reduction": "reduce_code", "decision": "checker_code4_top"}[kind]
        self.bench = {"decoders": "tb/E30.1/tb_front.v", "reduction": "tb/E30.1/tb_reduce_code.v",
                      "decision": "tb/E30.1/tb_code4_edge.v"}[kind]

    @property
    def the_code(self):
        return next(c for c in PARTS[self.part].codes if c.name == self.code)


CIRCUITS = {c.slug: c for part in PARTS for c in
            [Circuit(kind, part, code) for code in ("AN", "ABN") for kind in ("decoders", "reduction")]
            + [Circuit("decision", part)]}


def sizes_in(text):
    """The constants of a file of sizes."""
    return {name: int(value) for name, value in re.findall(r"^`define\s+(\w+)\s+(\d+)\b", text, re.M)}


def lanes_and_widths(key):
    s = sizes_in((ROOT / SIZES[key]).read_text())
    return s["CODE_LANES"], s["CODE_YW"], s["CODE_VW"]


def fresh(folder, inputs, how):
    """Whether what I made in a folder still has the same inputs; if not, the folder is emptied."""
    hashes = {re.sub(r"^results/E30\.1/[^/]+/", "run/", os.path.relpath(p, ROOT)): C.sha256_of(Path(p)) for p in inputs}
    hashes["how"] = how
    done = folder / "done.json"
    if done.is_file() and json.loads(done.read_text()) == hashes:
        return True, done, hashes
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    return False, done, hashes


def yosys_script(c, stat, netlist):
    return [f"read_liberty -lib {C.TYPICAL}",
            f"read_verilog -sv {' '.join(C.SIZE)} -DGATE_CELL {' '.join(c.read_first + c.sources)}",
            f"hierarchy -check -top {c.top}", f"synth -top {c.top} -flatten", f"dfflibmap -liberty {C.MAPPING}",
            f"abc -D {CLOCK_NS * 1000} -constr {C.CONSTRAINTS} -liberty {C.MAPPING}", "clean",
            f"tee -o {stat} stat -liberty {C.TYPICAL}", f"write_verilog -noattr {netlist}"]


def my_mapping(c, work):
    folder = work / "map" / c.slug
    same, done, hashes = fresh(folder, [ROOT / p for p in [*c.read_first, *c.sources, C.TYPICAL, C.MAPPING,
                                                                    C.CONSTRAINTS]],
                               "map")
    if not same:
        (folder / "map.ys").write_text("\n".join(yosys_script(c, folder / "stat.txt", folder / "netlist.v")) + "\n")
        C.sh(["yosys", "-q", "-s", str(folder / "map.ys")])
        done.write_text(json.dumps(hashes) + "\n")


TIMING = ["report_worst_slack -max -digits 4", "report_worst_slack -min -digits 4",
          "report_check_types -max_slew -max_capacitance -violators", "report_net -digits 5 clk"]


def my_timing(c, work):
    """Slack at both corners with every port at the clock edge, and the delays of the cells for Icarus: a clock
    gate passes the clock at once, a triple min::max is read as min:min:max."""
    folder = work / "sta" / c.slug
    same, done, hashes = fresh(folder, [ROOT / p for p in (c.netlist, C.TYPICAL, C.SLOW_CORNER)], "sta")
    if same:
        return
    for corner, library in (("typical", C.TYPICAL), ("slow", C.SLOW_CORNER)):
        lines = C.sta_head(library, c.netlist, c.top, CLOCK_NS) + C.ports_at_the_edge() + TIMING
        if corner == "typical":
            lines.append(f"write_sdf -digits 4 -no_timestamp -no_version {folder}/cells.sdf")
        (folder / f"{corner}.tcl").write_text("\n".join(lines) + "\n")
        C.sh(["sta", "-no_splash", "-exit", str(folder / f"{corner}.tcl")], folder / f"{corner}.txt")
    cells = re.split(r"(?=\n \(CELL\n)", (folder / "cells.sdf").read_text())
    cells = [re.sub(r"\(IOPATH CLK GCLK \([^)]*\) \([^)]*\)\)",
                    "(IOPATH CLK GCLK (0.0000::0.0000) (0.0000::0.0000))", cell)
             if f'(CELLTYPE "{C.GATE}")' in cell else cell for cell in cells]
    (folder / "icarus.sdf").write_text(re.sub(r"\((-?[\d.]+)::(-?[\d.]+)\)", r"(\1:\1:\2)", "".join(cells)))
    (folder / "cells.sdf").unlink()
    done.write_text(json.dumps(hashes) + "\n")


def simulate(name, c, simulation, bench, arguments, defines, work, window=False, sources=None, netlist=None,
             keep=r"^[A-Z] "):
    """One simulation of the RTL (`sources` in place of its own) or of the netlist of a circuit: the lines of the
    bench, and the power of a window."""
    folder = work / "sim" / name
    vectors = [Path(a.split("=", 1)[1]) for a in arguments if a.endswith(".hex")]
    netlist = netlist or ROOT / c.netlist
    parts = [ROOT / s for s in (sources or c.sources)] if simulation == RTL else [netlist, ROOT / C.CELL_MODELS]
    sdf = work / "sta" / c.slug / "icarus.sdf"
    inputs = [ROOT / bench, *[ROOT / s for s in c.sizes], *parts, *vectors] + ([sdf] if simulation == CELL else [])
    how = " ".join(a.split("/")[-1] for a in arguments) + f" {sorted(defines.items())} {window}"
    same, done, hashes = fresh(folder, inputs, how)
    if same:
        return folder / "out.txt"
    top, vvp, vcd = Path(bench).stem, folder / "sim.vvp", work / "activity.vcd"
    command = ["iverilog", "-g2012", f"-DQ_MODULUS={Q}", "-DQ_WIDTH=13", *[f"-D{k}={v}" for k, v in defines.items()],
               f"-DN_POINTS={c.points}", f"-DN_WIDTH={c.points.bit_length() - 1}", "-s", top, "-o", str(vvp)]
    sizes = [str(ROOT / s) for s in c.sizes]
    extra = [f"+D={DELAY[simulation]:g}"]
    if simulation == RTL:
        command += [*sizes, *map(str, parts), str(ROOT / bench)]
    elif simulation == ZERO:
        command += ["-DFUNCTIONAL", "-DUNIT_DELAY=#1", *sizes, C.PRIMITIVES, C.CELL_MODELS, str(netlist),
                    str(ROOT / bench)]
    else:
        command += ["-gspecify", f"-DTB={top}", "-s", "sdf_annotate", *sizes, C.PRIMITIVES,
                    str(work / "cells_timing.v"), str(netlist), str(ROOT / bench), C.ANNOTATE]
        extra.append(f"+SDF={sdf}")
    if window:
        extra += [f"+VCD={vcd}"] + (["+WINDOW"] if c.kind == "decision" else [])
    if max(len(a.split("=", 1)[-1]) for a in map(str, arguments + extra)) > 127:
        raise SystemExit("the testbenches read names of files of up to 128 letters: a shorter work folder")
    C.sh(command)
    out, _ = C.sh(["vvp", "-n", str(vvp), *map(str, arguments), *extra])
    vvp.unlink()
    (folder / "out.txt").write_text("\n".join(line for line in out.splitlines() if re.match(keep, line)) + "\n")
    if window:
        script = folder / "power.tcl"
        script.write_text("\n".join(C.sta_head(C.TYPICAL, c.netlist, c.top, CLOCK_NS)
                                    + [f"read_vcd -scope {top}/DUT {vcd}", "report_power -digits 6"]) + "\n")
        C.sh(["sta", "-no_splash", "-exit", str(script)], folder / "power.txt")
        vcd.unlink()
    done.write_text(json.dumps(hashes) + "\n")
    return folder / "out.txt"


def write_words(path, words, digits):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(f"{int(v):0{digits}x}" for v in words) + "\n")


# ---- decoders: my vectors and what a lane has to say ---------------------------------------------

def lane_words(y, lanes, width):
    """Digit outputs (products, 13, rows) as words of one group each, lane 0 in the low bits."""
    y = y.reshape(-1, lanes).astype(object)
    return sum(y[:, k] << width * k for k in range(lanes))


def named_by_a(code):
    """The value that the residue mod A alone names; 0 for no error and where none fits."""
    out = np.zeros(code.a, dtype=np.int64)
    for v in code.values:
        out[v % code.a] = v
    return out


def lane_answers(y, code):
    """Of every digit output: wrong, flag, minus, and the slice named (-1: none). A lane names what the residue
    mod A names even if the residue mod B then raises the flag."""
    named, by_a = code.named[y % code.ab], named_by_a(code)[y % code.a]
    slice_ = np.full(y.shape, -1)
    at = by_a != 0
    slice_[at] = np.round(np.log2(np.abs(by_a[at])) / code.c).astype(np.int64)
    return named != 0, named == FLAGGED, by_a < 0, slice_


def front_lines(text, lanes, slices):
    """What a simulation of the decoders printed: wrong, flag, minus and slice of every digit output, the lists
    after the products, the cycles; the number of lines of another form."""
    lines = [line for line in text.split("\n") if re.match(r"[A-Z] ", line)]        # not what the simulator says
    y = [line for line in lines if line[:1] == "Y"]
    size = 2 + 3 * (lanes + 1) + lanes * slices
    strange = sum(len(line) != size for line in y) + sum(line[:1] not in ("Y", "F", "W") for line in lines)
    if strange or not y:
        return None, None, [], strange + int(not y)
    a = np.frombuffer("".join(y).encode(), dtype=np.uint8).reshape(len(y), size)
    strange += int(np.count_nonzero((a != 48) & (a != 49)) - len(y) * 5)             # Y and four blanks
    a = a == 49
    bits = [a[:, 2 + k * (lanes + 1):2 + k * (lanes + 1) + lanes][:, ::-1].ravel() for k in range(3)]
    s = a[:, 2 + 3 * (lanes + 1):].reshape(len(y), lanes, slices)[:, ::-1, ::-1].reshape(-1, slices)
    slice_ = np.where(s.any(axis=1), s.argmax(axis=1), -1)
    strange += int((s.sum(axis=1) > 1).sum())
    lists = np.array([[int(v) for v in line.split()[1:]] for line in lines if line[:1] == "F"]).reshape(-1, 3)
    cycles = [int(line.split()[1]) for line in lines if line[:1] == "W"]
    return (*bits, slice_), lists, cycles, strange


def front_mismatches(text, y, code, lanes):
    """Digit outputs and lists of a simulation that are not those of my model."""
    got, lists, cycles, strange = front_lines(text, lanes, code.slices)
    count = y.shape[0]
    if got is None or len(got[0]) != y.size or len(lists) != count:
        return y.size, count, cycles
    want = lane_answers(y.ravel(), code)
    want = (want[0], want[1], want[2], np.where(want[0], want[3], -1))
    bad = np.zeros(y.size, dtype=bool)
    for a, b in zip(got, want):
        bad |= a != b
    mine = flag_list((code.named[y % code.ab] == FLAGGED).transpose(1, 2, 0))
    # places beyond the number of flags are what the registers held before
    used = np.arange(3) <= np.minimum(mine[:, 0], 2)[:, None]
    return int(bad.sum()) + strange, int(((lists != mine) & used).any(axis=1).sum()), cycles


def flagged_error(code, rng):
    """An error of a digit output, two or three decisions wrong by one level, that raises a flag."""
    while True:
        s = rng.choice(code.slices, rng.integers(2, 4), replace=False)
        e = int(sum((1 << code.c * int(k)) * int(rng.choice([-1, 1])) for k in s))
        if code.named[e % code.ab] == FLAGGED:
            return e


def right_digits(p, code, count, rng):
    x = rng.integers(0, Q, (p.rows, count))
    bits = np.stack([x >> d & 1 for d in range(DIGITS)])                   # (13, rows, count)
    return x, (code.ab * np.einsum("ij,djb->bdi", p.W, bits)).astype(np.int64)


EVERY_PAIR = "every single decision and every two decisions of one output, each wrong by one level"
FRONT_SETS = ["digit outputs over the whole width, every residue in every lane",
              "every decision and every two decisions of one digit output", "products with zero to six flagged outputs",
              "two or three outputs with a flag, each of them in three digits",
              "flags in the first and the last group of a product, products after them without any"]


def front_vectors(p, code, lanes, width):
    """My digit outputs for the decoders, set by set: (products, 13, rows)."""
    rng = np.random.default_rng([3011, p.rows, code.ab])
    size, out = DIGITS * p.rows, {}
    top = ((1 << p.c) - 1) * p.rows                                       # the largest right level of a column
    most = (1 << int(top).bit_length()) - 1                               # and the largest that the converter gives
    all_most = most * sum(1 << p.c * s for s in range(code.slices))
    # every residue mod A B on every lane three times, then the ends of the range, then uniform values
    r = np.tile(np.repeat(np.arange(code.ab), lanes), 3)
    y = rng.integers(0, (1 << width) // code.ab - 1, len(r)) * code.ab + r
    ends = np.concatenate([np.arange(2 * lanes), all_most - np.arange(2 * lanes), (1 << width) - 1 - np.arange(2 * lanes)])
    y = np.concatenate([y, ends])
    products = -(-len(y) // size) + 1
    out[FRONT_SETS[0]] = np.concatenate([y, rng.integers(0, 1 << width, products * size - len(y))]).reshape(products, DIGITS, -1)
    v = code.values
    e = v + [a + b for a, b in itertools.combinations(v, 2) if a + b] + [2 * a for a in v] + [3 * a for a in v]
    products = -(-len(e) // size)
    _, y = right_digits(p, code, products, rng)
    y = y.reshape(products, -1)
    y[np.unravel_index(np.arange(len(e)), y.shape)] += np.array(e)
    out[FRONT_SETS[1]] = np.maximum(y, 0).reshape(products, DIGITS, -1)
    count = {"A": 126, "B": 1260}[p.name]
    _, y = right_digits(p, code, count, rng)
    for b in range(count):
        n, near = b % 7, b // 7 % 3                    # how many outputs; anywhere, in one group or its neighbour, in one lane
        if near == 0 or lanes == 1 and near == 2:
            places = rng.choice(p.rows, n, replace=False)
        elif near == 1:
            g = int(rng.integers(0, p.rows // lanes - 6 // lanes - 1))
            places = lanes * g + rng.choice(max(2 * lanes, 6), n, replace=False)
        else:
            places = lanes * rng.choice(p.rows // lanes, n, replace=False) + int(rng.integers(lanes))
        for i in places:
            for d in rng.choice(DIGITS, rng.integers(1, 5), replace=False):          # the same output in several digits
                y[b, d, i] = max(y[b, d, i] + flagged_error(code, rng), 0)
    out[FRONT_SETS[2]] = y
    _, y = right_digits(p, code, 24, rng)
    for b in range(24):
        places = rng.choice(p.rows, 2 + (b % 4 == 3), replace=False)
        order = rng.permutation(np.repeat(places, 3))                       # one flag every second digit
        for d, i in zip(range(DIGITS - len(order), DIGITS), order):
            y[b, d, i] = max(y[b, d, i] + flagged_error(code, rng), 0)
    out[FRONT_SETS[3]] = y
    _, y = right_digits(p, code, 32, rng)
    for b in range(32):
        if b % 2 == 0:
            for d, g in ((0, 0), (DIGITS - 1, p.rows // lanes - 1)):
                for lane in range(lanes):
                    if b // 2 >> lane % 4 & 1 or lane == b // 2 % lanes:
                        y[b, d, g * lanes + lane] += flagged_error(code, rng)
    out[FRONT_SETS[4]] = np.maximum(y, 0)
    out[EVERY_PAIR] = every_pair(p, code, rng)
    return out


def every_pair(p, code, rng):
    """One output for every wrong decision and for every two of the slices and digits of an output, of either sign,
    on products with uniform inputs: the first set of the run, with inputs of my own."""
    places = np.arange(code.slices * DIGITS)
    i, j = np.triu_indices(len(places), 1)
    plus = 1 << code.c * (places // DIGITS)
    first = np.concatenate([np.tile(places, 2), np.tile(i, 4)])
    signs = np.repeat([1, -1], len(places)), np.repeat([1, 1, -1, -1], len(i)), np.repeat([1, -1, 1, -1], len(i))
    n, products = len(first), -(-len(first) // p.rows)
    _, y = right_digits(p, code, products, rng)
    E = np.zeros_like(y)
    at = np.arange(n)
    np.add.at(E, (at // p.rows, first % DIGITS, at % p.rows), np.concatenate(signs[:2]) * plus[first])
    at = at[2 * len(places):]
    np.add.at(E, (at // p.rows, np.tile(j, 4) % DIGITS, at % p.rows), signs[2] * plus[np.tile(j, 4)])
    # output 0 is the sum of the inputs, too small for a level less in a high slice: a larger multiple of A B there
    lift = -(-2 * int(plus.max()) // code.ab) * code.ab
    return np.where(y + E < 0, y + lift, y) + E


# ---- reduction: my sums --------------------------------------------------------------------------

def reduction_vectors(p, code, width):
    """Sums in two's complement, width bits and a sign, and what they are divided by A B mod q."""
    rng = np.random.default_rng([3012, p.rows, code.ab])
    edge = 1 << width
    v = [0, 1, -1, edge - 1, -edge, 1 - edge, *(1 << k for k in range(width)), *(-(1 << k) for k in range(width)),
         *(edge - 1 - (1 << k) for k in range(width)), Q, -Q, code.ab, -code.ab, code.ab * Q, -code.ab * Q]
    v += [int(a) * code.ab for a in rng.integers(0, p.rows * (Q - 1) ** 2 + 1, 128)]     # A B y without an error
    v += [int(a) for a in rng.integers(-edge, edge, 256)] + [-int(a) for a in rng.integers(1, 1 << width - 9, 64)]
    # most bits set, so that the first stage of the reduction gives its largest sums
    full = (rng.random((128, width + 1)) < 0.93) @ (1 << np.arange(width + 1))
    v += np.where(full >= edge, full - 2 * edge, full).tolist()
    return np.array(v, dtype=np.int64)


def reduced(v, code):
    return v % Q * code.back % Q


# ---- the decision: my vectors --------------------------------------------------------------------

# the decision unit alone takes four syndromes and the list of flags
DECIDE_BENCH = r"""`timescale 1ns / 1ps
module tb_decide_flags;
    localparam W = `Q_WIDTH, NW = `N_WIDTH;
    reg clk = 0, rst_n = 0, start = 0;
    reg  [W-1:0]  s0 = 0, s1 = 0, s2 = 0, s3 = 0;
    reg  [1:0]    flags = 0;
    reg  [NW-1:0] first = 0, second = 0;
    wire [NW-1:0] location, location2;
    wire [W-1:0]  repair_value, repair_value2;
    wire idle, valid, clean, corrected, reject, two;
    decide_flags DUT (.clk(clk), .rst_n(rst_n), .start(start), .s0(s0), .s1(s1), .s2(s2), .s3(s3), .flags(flags),
        .first(first), .second(second), .idle(idle), .location(location), .repair_value(repair_value),
        .location2(location2), .repair_value2(repair_value2), .two(two), .corrected(corrected), .reject(reject),
        .clean(clean), .valid(valid));
    always #5 clk = ~clk;
    reg [79:0] vec [0:`CASES-1];
    reg [1023:0] name;
    integer c, cyc = 0, t0, products = 0;
    always @(posedge clk) cyc <= cyc + 1;
    always @(negedge clk) if (DUT.mm_v) products = products + 1;
    initial begin
        if (!$value$plusargs("VEC=%s", name)) $finish(0);
        $readmemh(name, vec, 0, `CASES - 1);
        repeat (4) @(posedge clk);
        @(negedge clk); rst_n = 1;
        for (c = 0; c < `CASES; c = c + 1) begin
            @(negedge clk); products = 0;
            {s0, s1, s2, s3} = vec[c][79:28]; flags = vec[c][17:16]; first = vec[c][15:8]; second = vec[c][7:0];
            start = 1;
            @(negedge clk); start = 0; t0 = cyc;
            // the unit has to keep what it took
            s0 = ~s0; s1 = ~s1; s2 = ~s2; s3 = ~s3; flags = ~flags; first = ~first; second = ~second;
            while (!valid && cyc - t0 < 2000) @(negedge clk);
            if (clean + corrected + reject != 1) $display("X more or less than one verdict");
            $display("V %0d %0d %0d %0d %0d %0d %0d", clean ? 0 : (corrected ? 1 : 2), corrected ? (two ? 2 : 1) : 0,
                     corrected ? location : 0, corrected ? repair_value : 0, corrected && two ? location2 : 0,
                     corrected && two ? repair_value2 : 0, cyc - t0);
            $display("P %0d", products);
        end
        $finish(0);
    end
endmodule
"""

# the whole netlist on any four syndromes: its counter of the outputs is held at N - 1, so the first output, 0,
# ends the product. After the begin s_r = -N x_r, after this one step -N x_r w^-r
WHOLE_BENCH = r"""`timescale 1ns / 1ps
module tb_whole_code4;
    localparam W = `Q_WIDTH, N = `N_POINTS, NW = `N_WIDTH;
    reg clk = 0, rst_n = 0, begin_t = 0, y_valid = 0;
    reg  [W-1:0]  x0 = 0, x1 = 0, x2 = 0, x3 = 0, y = 0;
    reg  [1:0]    flags = 0;
    reg  [NW-1:0] first = 0, second = 0;
    wire [NW-1:0] location, location2;
    wire [W-1:0]  repair_value, repair_value2;
    wire ready, valid, clean, corrected, reject, two;
    checker_code4_top DUT (.clk(clk), .rst_n(rst_n), .begin_t(begin_t), .x0(x0), .x1(x1), .x2(x2), .x3(x3),
        .flags(flags), .first(first), .second(second), .y_valid(y_valid), .y(y), .ready(ready), .valid(valid),
        .clean(clean), .corrected(corrected), .two(two), .reject(reject), .location(location),
        .repair_value(repair_value), .location2(location2), .repair_value2(repair_value2));
    always #5 clk = ~clk;
    reg [79:0] vec [0:`CASES-1];
    reg [1023:0] name;
    integer c, cyc = 0, t0;
    always @(posedge clk) cyc <= cyc + 1;
    initial force DUT.\u_stream.count = N - 1;
    initial begin
        if (!$value$plusargs("VEC=%s", name)) $finish(0);
        $readmemh(name, vec, 0, `CASES - 1);
        repeat (4) @(posedge clk);
        @(negedge clk); rst_n = 1;
        for (c = 0; c < `CASES; c = c + 1) begin
            @(negedge clk);
            {x0, x1, x2, x3} = vec[c][79:28]; flags = vec[c][17:16]; first = vec[c][15:8]; second = vec[c][7:0];
            begin_t = 1;
            @(negedge clk); begin_t = 0; y_valid = 1; t0 = cyc; flags = ~flags; first = ~first; second = ~second;
            @(negedge clk); y_valid = 0;
            while (!valid && cyc - t0 < 2000) @(negedge clk);
            if (clean + corrected + reject != 1) $display("X more or less than one verdict");
            $display("V %0d %0d %0d %0d %0d %0d %0d", clean ? 0 : (corrected ? 1 : 2), corrected ? (two ? 2 : 1) : 0,
                     corrected ? location : 0, corrected ? repair_value : 0, corrected && two ? location2 : 0,
                     corrected && two ? repair_value2 : 0, cyc - t0);
        end
        $finish(0);
    end
endmodule
"""


def packed(s, flags):
    """Four residues, the number of flags and two places as one word of 80 bits."""
    return [int(a) << 67 | int(b) << 54 | int(c) << 41 | int(d) << 28 | int(n) << 16 | int(i) << 8 | int(j)
            for (a, b, c, d), (n, i, j) in zip(s, flags)]


def one_syndrome_zero(p, r):
    """Every pair of values of A with s_r = 0, r = 1 or 3, and the other of the two not 0: (i, j, a, b)."""
    i, j = np.triu_indices(p.rows, 1)
    out = []
    for a in p.alphabet:
        b = -a * p.H[r, i] % Q * inverse(p.H[r, j]) % Q
        k = np.flatnonzero(p.in_a[b] & ((a * p.H[4 - r, i] + b * p.H[4 - r, j]) % Q != 0))
        out.append(np.stack([i[k], j[k], np.full(len(k), a), b[k]], axis=1))
    return np.concatenate(out)


def of_errors(p, places, values):
    """Syndromes of errors at the places (n, k) with the values (n, k)."""
    places, values = np.asarray(places), np.asarray(values)
    return np.stack([(p.H[r][places] * values % Q).sum(axis=1) % Q for r in range(4)], axis=1)


ONLY_S1, ONLY_S3 = "pairs with s1 = 0 and s3 not", "pairs with s3 = 0 and s1 not"


def decision_vectors(p):
    """My syndromes and flags for the decision, set by set. In every set that has a comparison in its name all the
    others agree with the verdict that it alone refuses or changes."""
    rng, n, a = np.random.default_rng([3013, p.rows]), p.rows, p.alphabet
    out = {}

    def add(name, s, flags=None):
        """Without a flag, or with one or many, the places that count for nothing are any."""
        s = np.asarray(s, dtype=np.int64) % Q
        list_ = rng.integers(0, n, (len(s), 3))
        list_[:, 0] = 0
        if flags is not None:
            flags = np.asarray(flags)
            list_[:, 0] = flags[:, 0]
            for k in (1, 2):
                used = flags[:, 0] >= k
                list_[used & (flags[:, 0] < 3), k] = flags[used & (flags[:, 0] < 3), k]
            list_[flags[:, 0] == 3, 1:] = flags[flags[:, 0] == 3, 1:]
        out[name] = s, list_

    def two(count):
        return np.argsort(rng.random((count, n)), axis=1)[:, :2]

    def any_(shape):
        return rng.integers(1, Q, shape)

    def chain(z, count):
        """s_r = s_0 z^r."""
        s0 = any_(count)
        return np.stack([s0 * z ** 0 % Q, s0 * z % Q, s0 * z % Q * z % Q, s0 * z % Q * z % Q * z % Q], axis=1)

    def other(v):
        """A value that is not v, column by column."""
        return (v + any_(v.shape)) % Q
    outside = np.setdiff1d(np.arange(1, Q), a)
    no_place = np.setdiff1d(np.arange(1, Q), p.z)
    m = 128
    add("no error", np.zeros((4, 4)))
    at = np.repeat(np.arange(n), 4)
    add("one error at every place", of_errors(p, at[:, None], np.stack([rng.choice(a, n), rng.choice(a, n), any_(n),
                                                                        any_(n)], axis=1).reshape(-1, 1)))
    add("two values of A", of_errors(p, two(m), rng.choice(a, (m, 2))))
    half = np.array([[i, i + n // 2, v, v] for i in range(n // 2) for v in a])
    half = half[spread(len(half), 256)]
    add("equal values of A half a turn apart", of_errors(p, half[:, :2], half[:, 2:]))
    v = rng.choice(outside, (m, 2))
    v[::2, 1] = v[::2, 0]
    add("other values half a turn apart, equal or not", of_errors(p, half[:m, :2], v))
    for r, name in ((1, ONLY_S1), (3, ONLY_S3)):
        v = one_syndrome_zero(p, r)
        add(name, of_errors(p, v[:, :2], v[:, 2:]) if len(v) else np.zeros((0, 4)))
    s = np.zeros((3 * m // 4, 4), dtype=np.int64)
    s[:m // 2, 0], s[m // 4:, 2] = any_(m // 2), any_(m // 2)
    add("s1 = s3 = 0, s0 or s2 or both not", s)
    pairs = two(m)
    add("a value of A and one that is none", of_errors(p, pairs, np.stack([rng.choice(a, m), rng.choice(outside, m)], axis=1)))
    add("three values of A", of_errors(p, np.argsort(rng.random((m, n)), axis=1)[:, :3], rng.choice(a, (m, 3))))
    # one error: s0 s2 = s1^2 and s1 s3 = s2^2, each alone wrong
    z = p.z[rng.integers(0, n, m)]
    s = chain(z, m)
    s[:, 2] = other(s[:, 2])
    s[:, 3] = s[:, 2] * s[:, 2] % Q * inverse(s[:, 1]) % Q
    add("s1 s3 = s2^2 and s1 / s0 a place, s0 s2 not s1^2", s)
    s = chain(z, m)
    s[:, 3] = other(s[:, 3])
    add("s0 s2 = s1^2 and s1 / s0 a place, s1 s3 not s2^2", s)
    add("one ratio of all four, that of no output", chain(rng.choice(no_place, m), m))
    # two errors: values of A at an output and at a locator of no output, so that s0 and s1 are those of a pair
    # of A at this output and the output 0
    i = rng.integers(1, n, m)
    v, zeta = rng.choice(a, (m, 2)), rng.choice(no_place, m)
    s0, s1 = v.sum(axis=1) % Q, (v[:, 0] * p.z[i] + v[:, 1] * p.z[0]) % Q
    beta = (s1 - s0 * p.z[i]) % Q * inverse(zeta - p.z[i]) % Q
    alpha = (s0 - beta) % Q
    s = np.stack([(alpha * power(p.z[i], r) + beta * power(zeta, r)) % Q for r in range(4)], axis=1)
    keep = (alpha != 0) & (beta != 0)
    add("one locator of two is that of no output", s[keep])
    out["one locator of two is that of no output"][1][:, 1:] = 0
    z, b, c = p.z[rng.integers(0, n, m)], any_(m), any_(m)
    add("a double locator", np.stack([(b + c * r) % Q * power(z, r) % Q for r in range(4)], axis=1))
    zs = rng.choice(no_place, (m, 2))
    add("two locators of no output", np.stack([(b * power(zs[:, 0], r) + c * power(zs[:, 1], r)) % Q for r in range(4)], axis=1))
    # one flag
    i = np.repeat(np.arange(n), max(2, 128 // n))
    s = of_errors(p, i[:, None], any_((len(i), 1)))
    s[::4] = 0                                                       # the flagged output was right
    add("one flag at every place, its error or 0", s, np.stack([np.ones(len(i), dtype=np.int64), i, i], axis=1))
    i = rng.integers(0, n, m)
    one = np.stack([np.ones(m, dtype=np.int64), i, i], axis=1)
    z = p.z[i]
    for k in range(3):
        s = chain(z, m)
        s[:, k + 1] = other(s[:, k + 1])
        for r in range(k + 2, 4):
            s[:, r] = s[:, r - 1] * z % Q
        add(f"one flag, s{k + 1} = z s{k} alone does not hold", s, one)
    pairs = two(m)
    s = of_errors(p, pairs, rng.choice(a, (m, 2)))
    add("one flag at another output than the single error of A", of_errors(p, pairs[:, :1], rng.choice(a, (m, 1))),
        np.stack([np.ones(m, dtype=np.int64), pairs[:, 1], pairs[:, 1]], axis=1))
    add("one flag and one more wrong output", s, np.stack([np.ones(m, dtype=np.int64), pairs[:, 0], pairs[:, 0]], axis=1))
    # two flags
    pairs = two(4 * m)
    v = np.concatenate([any_((2 * m, 2)), rng.choice(a, (m, 2)), any_((m, 2))])
    v[-m:-m // 2, 0], v[-m // 2:, 1] = 0, 0
    v[-8:] = 0
    second = np.stack([np.full(4 * m, 2), pairs[:, 0], pairs[:, 1]], axis=1)
    add("two flags, any values, values of A, and 0 at one or both", of_errors(p, pairs, v), second)
    i = rng.integers(0, n // 2, m)
    v = any_(m)
    add("two flags at equal errors half a turn apart", of_errors(p, np.stack([i, i + n // 2], axis=1), np.stack([v, v], axis=1)),
        np.stack([np.full(m, 2), i + n // 2, i], axis=1))
    zi, zj = p.z[pairs[:m, 0]], p.z[pairs[:m, 1]]
    s = of_errors(p, pairs[:m], any_((m, 2)))
    t = s.copy()
    t[:, 2] = other(t[:, 2])
    t[:, 3] = ((zi + zj) * t[:, 2] - zi * zj % Q * t[:, 1]) % Q
    add("two flags, s2 alone does not fit", t, second[:m])
    t = s.copy()
    t[:, 3] = other(t[:, 3])
    add("two flags, s3 alone does not fit", t, second[:m])
    places = np.argsort(rng.random((m, n)), axis=1)[:, :3]
    add("two flags and one more wrong output", of_errors(p, places, rng.choice(a, (m, 3))),
        np.stack([np.full(m, 2), places[:, 0], places[:, 1]], axis=1))
    # more flags: rejected, whatever would fit
    s = of_errors(p, pairs[:m], rng.choice(a, (m, 2)))
    s[:8], s[8:32] = 0, of_errors(p, pairs[8:32, :1], rng.choice(a, (24, 1)))
    add("more than two flags, syndromes that two places or a repair explain", s,
        np.stack([np.full(m, 3), pairs[:m, 0], pairs[:m, 1]], axis=1))
    # every set of syndromes that are 0, with none, one and two flags; uniform syndromes
    kept_ = np.tile(np.arange(16), 24)[:, None] >> np.arange(4) & 1
    count = np.repeat([0, 1, 2], 128)
    pairs = two(384)
    add("every one of the 16 sets of syndromes that are 0, no, one and two flags", any_((384, 4)) * kept_,
        np.stack([count, pairs[:, 0], pairs[:, 1]], axis=1))
    pairs = two(m)
    add("uniform syndromes, any number of flags", rng.integers(0, Q, (m, 4)),
        np.stack([np.arange(m) % 4, pairs[:, 0], pairs[:, 1]], axis=1))
    return out


def power(x, e):
    out = np.ones_like(np.asarray(x, dtype=np.int64))
    for _ in range(e):
        out = out * x % Q
    return out


def spread(count, n):
    return np.unique(np.linspace(0, max(count - 1, 0), min(n, count)).astype(np.int64))


def verdict_lines(text, letter):
    """The verdict lines of a bench as numbers (without the number of the case), and the lines that do not belong
    there."""
    found, strange = C.lines_of(text, {letter: 7 if letter == "V" else 8, "T": 2, "W": 1, "P": 1})
    rows = np.array(found[letter], dtype=np.int64).reshape(-1, 7 if letter == "V" else 8)
    if letter == "C":
        strange += int((rows[:, 0] != np.arange(len(rows))).sum())
        rows = rows[:, 1:]
    return rows, strange, found


def wrong_verdicts(rows, model):
    if len(rows) != len(model):
        return max(len(rows), len(model))
    return int((rows[:, :6] != model).any(axis=1).sum())


# ---- faults planted in the circuits --------------------------------------------------------------

# what is planted, the text of the source, the text in its place, how often it is there, and whether any
# syndromes can show it (two tests of the decision only save time)
FAULTY_DECISIONS = [
    ("without the test of s1 before the search", "t1 == 0 && t3 == 0", "t3 == 0", 1, True),
    ("without the test of s3 before the search", "t1 == 0 && t3 == 0", "t1 == 0", 1, True),
    ("s3 = 0 alone decides, clean only if all are 0", "t1 == 0 && t3 == 0) begin\n" + " " * 20
     + "clean <= (t0 == 0 && t2 == 0); reject <= !(t0 == 0 && t2 == 0);",
     "t3 == 0) begin clean <= (t0 | t1 | t2) == 0; reject <= (t0 | t1 | t2) != 0;", 1, True),
    ("s1 = 0 alone decides, clean only if all are 0", "t1 == 0 && t3 == 0) begin\n" + " " * 20
     + "clean <= (t0 == 0 && t2 == 0); reject <= !(t0 == 0 && t2 == 0);",
     "t1 == 0) begin clean <= (t0 | t2 | t3) == 0; reject <= (t0 | t2 | t3) != 0;", 1, True),
    ("clean without the test of s0", "(t0 == 0 && t2 == 0)", "(t2 == 0)", 2, True),
    ("clean without the test of s2", "(t0 == 0 && t2 == 0)", "(t0 == 0)", 2, True),
    ("one error without s0 s2 = s1^2", "(p02 == p11) && (p13 == p22)", "(p13 == p22)", 1, True),
    ("one error without s1 s3 = s2^2", "(p02 == p11) && (p13 == p22)", "(p02 == p11)", 1, True),
    ("one error without s0 != 0", "(t0 != 0) && (p02", "(p02", 1, False),
    ("no rejection at once where s0 s2 = s1^2", "end else if (dt == 0) begin", "end else if (1'b0) begin", 1, False),
    ("a pair with one place found", "if (roots == 2'd2) begin", "if (roots != 2'd0) begin", 1, True),
    ("a pair without the test of its first value", "in_alphabet(va) && in_alphabet(vb)", "in_alphabet(vb)", 1, True),
    ("a pair without the test of its second value", "in_alphabet(va) && in_alphabet(vb)", "in_alphabet(va)", 1, True),
    ("one flag without the comparison with s1", "if (kp == 4'd4) off <= (mm_r != t1);", "", 1, True),
    ("one flag without the comparison with s2", "if (kp == 4'd5) off <= off || (mm_r != t2);", "", 1, True),
    ("one flag without the comparison with s3", "if (off || mm_r != t3) reject", "if (off) reject", 1, True),
    ("two flags without the comparison with s2", "sub_q(p02, p11) == t2 && ", "", 1, True),
    ("two flags without the comparison with s3", " && sub_q(p13, p22) == t3", "", 1, True),
    ("two flags with values of A only", "fl != 2'd0 || (in_alphabet(va)", "1'b0 || (in_alphabet(va)", 1, True),
    ("more than two flags taken as two", "if (fl == 2'd3) begin", "if (1'b0) begin", 1, True)]

FAULTY_FRONTS = [
    ("without the test of the residue mod B", "flag <= !(|named) || (b1 != eb);", "flag <= !(|named);", "ABN"),
    ("no error where the residue mod A is 0", "ok && (a1 != 0 || b1 != 0)", "ok && (a1 != 0)", "ABN"),
    ("an output with two flags listed twice", "!(n != 2'd0 && f0 == at) && ", "", None),
    ("the second output with two flags counted twice", " && !(n[1] && f1 == at)", "", None),
    ("the list not cleared at the first group", "n = b2 ? 2'd0 : flags;", "n = flags;", None),
    ("the lane left out of the place", "at = g2 * LANES + l;", "at = g2 * LANES;", "lanes"),
    ("the count of the list runs over", "if (n != 2'd3) n = n + 2'd1;", "n = n + 2'd1;", None),
    ("the sign of the top slice lost", "named[k] = 1'b1; below = 1'b1;", "named[k] = 1'b1; below = (k != S - 1);", None)]

FAULTY_REDUCTIONS = [
    ("without the weight of the sign", "weight = (k_in == VW) ? Q - t : t;", "weight = t;"),
    ("the sign left out", "if (k <= VW) assign", "if (k < VW) assign"),
    ("without the subtraction of 2 q", "(u >= 2 * Q) ? u - 2 * Q : u", "u"),
    ("without the subtraction of q", "(u2 >= Q) ? u2 - Q : u2", "u2")]


def faulty_source(path, old, new, times, target):
    text = (ROOT / path).read_text()
    if text.count(old) != times:
        raise AssertionError(f"{path}: {old!r} is there {text.count(old)} times")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text.replace(old, new))
    return target


# ---- all circuits one after the other ------------------------------------------------------------

# one simulation: the digit outputs at the pace of the array through the decoders, their sums over the digits (that
# adder is not a circuit of the run), these through the reduction, its results and the list of the decoders into the
# decision, while the digit outputs of the next products come in. A verdict that is late holds the next begin back
CHAIN_BENCH = r"""`timescale 1ns / 1ps
module tb_chain;
    localparam W = `Q_WIDTH, N = `N_POINTS, NW = `N_WIDTH, LANES = `CODE_LANES, YW = `CODE_YW, S = `CODE_S;
    localparam C = `CODE_C, VW = `CODE_VW, G = N / LANES, GW = $clog2(G), BANKS = 64;
    reg clk = 0, rst_n = 0;
    always #5 clk = ~clk;
    `define STEP begin @(posedge clk); #1; end
    integer cyc = 0;
    always @(posedge clk) cyc <= cyc + 1;

    reg in_valid = 0, begin_f = 0;
    reg  [GW-1:0]       group = 0;
    reg  [LANES*YW-1:0] y = 0;
    wire [LANES-1:0]    wrong, minus, flag;
    wire [LANES*S-1:0]  slice;
    wire [1:0]          flags;
    wire [NW-1:0]       first, second;
    wire                out_valid;
    code_front FRONT (.clk(clk), .rst_n(rst_n), .begin_t(begin_f), .in_valid(in_valid), .group(group), .y(y),
        .out_valid(out_valid), .wrong(wrong), .slice(slice), .minus(minus), .flag(flag), .flags(flags), .first(first),
        .second(second));
    reg          sum_valid = 0;
    reg  [VW:0]  sum = 0;
    wire [W-1:0] r;
    wire         r_valid;
    reduce_code REDUCE (.clk(clk), .rst_n(rst_n), .in_valid(sum_valid), .s(sum), .r(r), .out_valid(r_valid));
    reg          begin_t = 0;
    reg [W-1:0]  x0 = 0, x1 = 0, x2 = 0, x3 = 0;
    reg [1:0]    list_n = 0;
    reg [NW-1:0] list_1 = 0, list_2 = 0;
    wire [NW-1:0] location, location2;
    wire [W-1:0]  repair_value, repair_value2;
    wire ready, valid, clean, corrected, reject, two;
    checker_code4_top DECIDE (.clk(clk), .rst_n(rst_n), .begin_t(begin_t), .x0(x0), .x1(x1), .x2(x2), .x3(x3),
        .flags(list_n), .first(list_1), .second(list_2), .y_valid(r_valid), .y(r), .ready(ready), .valid(valid),
        .clean(clean), .corrected(corrected), .two(two), .reject(reject), .location(location),
        .repair_value(repair_value), .location2(location2), .repair_value2(repair_value2));

    // the sums over the digits: a digit output less what its lane names, unless the lane raises the flag
    reg [LANES*YW-1:0] ymem [0:`CASES*13*G-1];
    reg [15:0]         xmem [0:`CASES*4-1];
    reg signed [VW+4:0] acc [0:BANKS*N-1];
    reg signed [63:0]   term;
    reg [LANES*YW-1:0]  y1, y2;
    integer d0 = 0, d1, d2, g1, g2, c0 = 0, c1, c2, l, k, at;
    reg v1 = 0, v2 = 0, last = 0;
    integer product, produced = 0, done_at [0:`CASES-1];
    reg [2*NW+1:0] list [0:`CASES-1];
    always @(posedge clk) begin
        v1 <= in_valid; v2 <= v1; y1 <= y; y2 <= y1; d1 <= d0; d2 <= d1; g1 <= group; g2 <= g1; c1 <= c0; c2 <= c1;
    end
    always @(negedge clk) if (rst_n) begin
        if (last) begin                                        // one cycle after the last group: the list
            list[product] = {flags, first, second}; done_at[product] = cyc; produced = produced + 1; last = 0;
            $display("F %0d %0d %0d", flags, first, second);
        end
        if (out_valid !== v2) $display("X the decoders are not two cycles behind their inputs");
        if (out_valid) begin
            for (l = 0; l < LANES; l = l + 1) begin
                term = y2[l*YW +: YW];
                if (wrong[l] && !flag[l]) for (k = 0; k < S; k = k + 1) if (slice[l*S+k])
                    term = minus[l] ? term + (64'sd1 << C * k) : term - (64'sd1 << C * k);
                at = (c2 % BANKS) * N + g2 * LANES + l;
                acc[at] = (d2 == 0 ? 64'sd0 : acc[at]) + (term <<< d2);
            end
            if (d2 == 12 && g2 == G - 1) begin last = 1; product = c2; end
        end
    end

    reg [1023:0] fs, fx;
    integer c, d, g, t0;
    initial begin                                              // the array
        if (!$value$plusargs("S=%s", fs)) $finish(0);
        if (!$value$plusargs("X=%s", fx)) $finish(0);
        $readmemh(fs, ymem); $readmemh(fx, xmem);
        repeat (4) @(posedge clk);
        @(negedge clk); rst_n = 1;
        `STEP
        for (c = 0; c < `CASES; c = c + 1) begin
            t0 = cyc;
            for (d = 0; d < 13; d = d + 1) begin
                while (cyc - t0 < d * `PERIOD / 13) `STEP
                for (g = 0; g < G; g = g + 1) begin
                    in_valid = 1; begin_f = (d == 0 && g == 0); group = g; d0 = d; c0 = c;
                    y = ymem[(c * 13 + d) * G + g];
                    `STEP
                end
                in_valid = 0; begin_f = 0;
            end
            while (cyc - t0 < `PERIOD) `STEP
        end
    end

    integer p, i, behind = 0;
    initial begin                                              // reduction and decision, product by product
        for (p = 0; p < `CASES; p = p + 1) begin
            while (produced <= p) @(negedge clk);
            while (!ready) @(negedge clk);
            if (produced - p > behind) behind = produced - p;
            if (produced - p > BANKS - 2) begin $display("X the sums are overwritten"); $finish(0); end
            begin_t = 1; {list_n, list_1, list_2} = list[p];
            x0 = xmem[4*p]; x1 = xmem[4*p+1]; x2 = xmem[4*p+2]; x3 = xmem[4*p+3];
            `STEP begin_t = 0;
            for (i = N - 1; i >= 0; i = i - 1) begin
                sum_valid = 1; sum = acc[(p % BANKS) * N + i][VW:0];
                if (acc[(p % BANKS) * N + i] >= (64'sd1 << VW) || acc[(p % BANKS) * N + i] < -(64'sd1 << VW))
                    $display("X a sum beyond its width");
                `STEP
            end
            sum_valid = 0;
            repeat (3) `STEP
            @(negedge clk);
        end
    end
    integer got = 0;
    always @(negedge clk) if (r_valid) begin                   // the outputs as they are reduced, N - 1 first
        if (got % N == 0) $write("O");
        $write(" %h", r);
        if (got % N == N - 1) $write("\n");
        got = got + 1;
    end
    integer done = 0;
    always @(posedge clk) if (rst_n && valid) begin
        if (clean + corrected + reject != 1) $display("X more or less than one verdict");
        $display("C %0d %0d %0d %0d %0d %0d %0d %0d", done, clean ? 0 : (corrected ? 1 : 2),
                 corrected ? (two ? 2 : 1) : 0, corrected ? location : 0, corrected ? repair_value : 0,
                 corrected && two ? location2 : 0, corrected && two ? repair_value2 : 0, cyc - done_at[done]);
        done = done + 1;
        if (done == `CASES) begin $display("M %0d", behind); #20 $finish(0); end
    end
endmodule
"""


def named_beyond(code):
    """Errors of a digit output that is 0 otherwise, up to four decisions one level too high, for which the lane
    names a decision that is larger than the error: (error, named). The digit output less this is below 0. (With
    A = 27 it takes four: 4^s = 1 mod 3, so two decisions are taken for one too low and three raise a flag.)"""
    ups = [1 << code.c * s for s in range(code.slices)]
    sums = {sum(v) for n in (1, 2, 3, 4) for v in itertools.combinations(ups, n)}
    found = [(e, int(code.named[e % code.ab])) for e in sorted(sums)]
    return [(e, v) for e, v in found if v != FLAGGED and v > e]


def chain_products(p, code, case, k, count, own):
    """Digit outputs and inputs of products of an array of E30, instance k at its last time, and of `own` products
    with inputs that are mostly 0 and errors that take a sum below 0."""
    arrays = arrays_of_instance(p, case, k)
    x = inputs_of_instance(p, case, k, 4)[:, :count]
    n = [c.name for c in p.codes].index(code.name)
    E, _ = digit_errors(arrays[1 + n][4], digits_of(x), p.c)
    rng = np.random.default_rng([3014, p.rows, code.ab])
    few, more = np.zeros((p.rows, own), dtype=np.int64), np.zeros((DIGITS, p.rows, own), dtype=np.int64)
    beyond = named_beyond(code)
    for b in range(own):
        if b % 3:
            few[rng.integers(0, p.rows), b] = 1                  # the outputs are the entries of a column
        below = (code.ab * (p.W @ few[:, b]))[:, None] + (WEIGHTS[:, 0, 0] * (beyond[-1][0] - beyond[-1][1]))
        out, at = np.nonzero(below < 0)
        chosen = []
        for i in rng.permutation(len(out)):
            if at[i] and out[i] not in chosen and len(chosen) < 1 + b % 4:
                chosen.append(out[i])
                e, _ = beyond[-1] if len(chosen) == 1 else beyond[rng.integers(len(beyond))]
                more[at[i], out[i], b] += e
        if b % 5 == 4:
            more[rng.integers(DIGITS), rng.integers(p.rows), b] += abs(flagged_error(code, rng))
    x, E = np.concatenate([x, few], axis=1), np.concatenate([E, more], axis=2)
    bits = np.stack([x >> d & 1 for d in range(DIGITS)])
    y = code.ab * np.einsum("ij,djb->dib", p.W, bits) + E
    assert y.min() >= 0
    return x, y, E


CHAINS = {"A": (None, 41, 48, 24), "B": ((2, 1), 37, 480, 96)}       # case, instance, products of it, of my own


def chain_answers(p, code, x, y, E, text):
    """What the simulation of all circuits gives against my model and against the right product."""
    r = Decoded(E, code)
    right = p.W @ x
    sums = code.ab * right + r.sums
    s = p.syndromes(r.e)
    model, kind = four_references(s, p, 7, r.list)
    lines = text.split("\n")
    rows, strange, _ = verdict_lines("\n".join(line for line in lines if line[:1] in "CX"), "C")
    got = np.array([[int(v, 16) for v in line.split()[1:]] for line in lines if line[:1] == "O"])[:, ::-1].T
    lists = np.array([[int(v) for v in line.split()[1:]] for line in lines if line[:1] == "F"])
    behind = [int(line.split()[1]) for line in lines if line[:1] == "M"]
    count = x.shape[1]
    out = {"products": count, "wrong decisions seen": int((E % code.ab != 0).sum()), "sums below 0": int((sums < 0).sum()),
           "products with a sum below 0": int((sums < 0).any(axis=0).sum()), "kinds": np.bincount(kind, minlength=10).tolist(),
           "strange": strange}
    if got.shape != sums.shape or len(rows) != count or len(lists) != count or len(behind) != 1:
        return {**out, "different": count, "wrong": count, "right": 0}
    used = np.arange(3) <= np.minimum(r.list[:, 0], 2)[:, None]
    bad = (got != sums % Q * code.back % Q).any(axis=0) | (rows[:, :6] != model).any(axis=1)
    bad |= ((lists != r.list) & used).any(axis=1)
    delivered = left_over(got - right, rows)
    refused = rows[:, 0] == REFUSED
    return {**out, "different": int(bad.sum()), "wrong": int((~refused & delivered).sum()),
            "right": int((~refused & ~delivered).sum()), "rejected": int(refused.sum()), "behind": behind[0],
            "longest": int(rows[:, 6].max())}


# ---- the runs that this one reads, and what I compute before the comparison ----------------------

PROTOCOL = "experiments/E30.1/E30_1_protocol.md"
RUNS = {"E10_1_RUN": "results/E10.1/20261226_0226", "E26_1_RUN": "results/E26.1/20261226_1439",
        "E26_2_RUN": "results/E26.2/20261227_0625", "E27_2_RUN": "results/E27.2/20261227_1438",
        "E30_RUN": "results/E30/20261227_0013"}
TABLES = ["arrays", "outcomes", "verdicts", "implementation", "tests", "decisions", "chain", "energy", "totals", "break_even"]
SOME_A, SOME_B = [0, 21, 42, 63], [0, 19, 41, 63]             # instances that I rebuild in each case
CASES = [("A", None)] + [("B", (d, c)) for d in range(3) for c in range(2)]
FRONT_WINDOWS = {"A": [("no wrong decision", None), ("63 t0", 2), ("160 t0", 4)],
                 "B": [("no wrong decision", None), ("hermes2, per line, 1 year", ((1, 1), 4)),
                       ("pcmlike, per line, 1 year", ((2, 1), 4))]}
REDUCTION_WINDOW = "outputs of products"
DECISION_WINDOWS = ["no error", "one wrong output", "two wrong outputs, values in A", "equal values half a turn apart",
                    "three wrong outputs, values in A", "one flag, repaired", "one flag, rejected",
                    "two flags, repaired", "two flags, rejected", "more than two flags"]          # in the order of KINDS
FRONT_PRODUCTS, WINDOW_PRODUCTS = {"A": 2, "B": 8}, 8


def windows_of(c):
    """The windows of a circuit: name and the cycles between two products."""
    if c.kind == "decoders":
        return [(name, PERIODS[c.part, c.code]) for name, _ in FRONT_WINDOWS[c.part]]
    if c.kind == "reduction":
        return [(REDUCTION_WINDOW, PERIODS[c.part, c.code])]
    slow = ("two wrong outputs, values in A", "two flags, repaired") if c.part == "B" else ()
    return [(name, LONG if name in slow else PERIODS[c.part, "AN"]) for name in DECISION_WINDOWS]


def record_name(part, case, k):
    return f"A_{k:03d}" if part == "A" else f"B_{DEVICES[case[0]]}_{case[1]}_{k:03d}"


def kept(work, name, make, reuse):
    """Numbers of mine, kept in the work folder; with --reuse taken from there."""
    path = work / "numbers" / f"{name}.npz"
    if not (reuse and path.is_file()):
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, **make())
    with np.load(path) as z:
        return {k: z[k] for k in z.files}


# NeuroSim on the stored matrices, with the settings and the corrected files of E10.1

ARRAYS = [("plain, part A", "A", 0), ("A = 27, part A", "A", 1), ("A = 23, B = 5, part A", "A", 2),
          ("plain, part B", "B", 0), ("A = 67, part B", "B", 1), ("A = 79, B = 3, part B", "B", 2)]
NEUROSIM_COMMIT = "388f421204cd97b0b980f79ce92d4b8c6e4c3d44"
PRINTED = {"energy": r"Chip total readDynamicEnergy is: (\S+)pJ",
           "adc": r"ADC \(or S/As and precharger for SRAM\) readDynamicEnergy is : (\S+)pJ",
           "accumulation": r"Accumulation Circuits .* readDynamicEnergy is : (\S+)pJ",
           "other": r"Other Peripheries .* readDynamicEnergy is : (\S+)pJ",
           "clock": r"Chip clock period is: (\S+)ns",
           "latency": r"Chip layer-by-layer readLatency \(per image\) is: (\S+)ns",
           "adc_latency": r"ADC \(or S/As and precharger for SRAM\) readLatency is : (\S+)ns",
           "accumulation_latency": r"Accumulation Circuits .* readLatency is : (\S+)ns",
           "area": r"Area of one subarray with its periphery: (\S+)um\^2",
           "interconnect": r"Chip ic readDynamicEnergy is: (\S+)pJ",
           "leakage": r"Chip total leakage Power is: (\S+)uW",
           "tiles": r"# of tile used for each layer -+\s*layer1: (\S+)"}
QUOTIENT = " with the quotient"


def array_of(part, k):
    """The factor and the number of slices of the plain array (k = 0) or of that of a code."""
    p = PARTS[part]
    return (1, p.plain) if k == 0 else (p.codes[k - 1].ab, p.codes[k - 1].slices)


def printed_values(text):
    """The values of one run of NeuroSim."""
    return {name: float(re.search(pattern, text)[1]) for name, pattern in PRINTED.items()}


def neurosim(checkout, part, k, folder, inputs=8):
    """NeuroSim on one stored matrix, one copy, one input vector after the other: its printed values. The corrected
    sources are those that the independent check of E10.1 expects, which count the shift-adds over the digits per read
    as the ceiling of 8 over the slices; then the same with this quotient itself."""
    e10_1 = load_module("experiments/E10.1/independent/e10_1_check.py", "e10_1_check")
    source = e10_1.neurosim_folder(checkout)
    if e10_1.git_head(source)[0] != NEUROSIM_COMMIT:
        raise SystemExit("the checkout of NeuroSim is not at the commit of E10.1")
    p, (factor, slices) = PARTS[part], array_of(part, k)
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(source, folder / "NeuroSIM")
    copy = folder / "NeuroSIM"
    for name, text in (("Chip.cpp", e10_1.expected_chip(source / "Chip.cpp")),
                       ("Tile.cpp", e10_1.expected_tile(source / "Tile.cpp")),
                       ("SubArray.cpp", e10_1.expected_subarray(source / "SubArray.cpp")),
                       ("HTree.cpp", e10_1.expected_htree(source / "HTree.cpp"))):
        (copy / name).write_bytes(text.encode())
    text = (copy / "ProcessingUnit.cpp").read_bytes().decode()
    line = re.search(r"^\t\tarea \+= subArray->usedArea \* .*adderTreeCM->area.*;\r?\n", text, re.M)
    shown = '\t\tstd::cout << "Area of one subarray with its periphery: " << subArray->usedArea*1e12 << "um^2" << std::endl;\n'
    (copy / "ProcessingUnit.cpp").write_bytes((text[:line.end()] + shown + text[line.end():]).encode())
    levels = 1 << int(p.rows * ((1 << p.c) - 1)).bit_length()
    settings = {**e10_1.COMMON, "cellBit": p.c, "numRowSubArray": p.rows, "numColSubArray": p.rows,
                "levelOutput": levels, "resistanceOn": e10_1.CELLS["pcmlike"],
                "resistanceOff": e10_1.CELLS["pcmlike"] * e10_1.OFF_OVER_ON}
    text = (copy / "Param.cpp").read_bytes().decode()
    for name, value in settings.items():
        text, n = re.subn(rf"(?m)^\t{name} = [^;]*;", f"\t{name} = {value};", text)
        if n != 1:
            raise SystemExit(f"NeuroSim: the setting {name} is there {n} times")
    (copy / "Param.cpp").write_bytes(text.encode())
    (copy / "NetWork.csv").write_text(f"1,1,{p.rows},1,1,{p.rows},0,1\n")
    bits = slices * p.c
    (folder / "weight.csv").write_text("\n".join(",".join(
        f"{int(v) / 2 ** (bits - 1) - 1:.12f}" for v in factor * p.W[:, j]) for j in range(p.rows)) + "\n")
    key = {"A": 0, "B": 14}[part]                                            # the case of E10.1 with these inputs
    found = {}
    for suffix in ("", QUOTIENT):
        if suffix:
            text = (copy / "SubArray.cpp").read_bytes().decode()
            ceiling = "ceil((double)numColMuxed/numCellPerSynapse)"
            if text.count(ceiling) != 6:
                raise SystemExit("NeuroSim: not six counts of the shift-adds over the digits")
            (copy / "SubArray.cpp").write_bytes(text.replace(ceiling, "((double)numColMuxed/numCellPerSynapse)").encode())
            (copy / "SubArray.o").unlink()
        C.sh(["make", "-C", str(copy)])
        out = []
        for i in range(inputs):
            x = np.random.default_rng([1010, key, i]).integers(0, Q, p.rows)
            (folder / "input.csv").write_text("\n".join(",".join(str(v >> d & 1) for d in range(DIGITS)) for v in x.tolist())
                                              + "\n")
            text, _ = C.sh([str(copy / "main"), str(copy / "NetWork.csv"), str(bits), str(DIGITS), str(folder / "weight.csv"),
                            str(folder / "input.csv")])
            if "rror" in text.replace("errors", ""):
                raise SystemExit("NeuroSim reports an error")
            out.append(printed_values(text))
        found.update({name + suffix: np.array([v[name] for v in out]) for name in PRINTED})
    shutil.rmtree(copy)
    return found


def few_of(sets, n):
    """The places of up to n vectors of every set, spread over it, in all sets one after the other."""
    ends = np.cumsum([0] + [len(v) for v in sets])
    return np.concatenate([lo + spread(len(v), n) for lo, v in zip(ends, sets) if len(v)])


def all_of(vectors):
    return tuple(np.concatenate([v[k] for v in vectors.values()]) for k in (0, 1))


def complete_outputs(p, s, flags, rng):
    """Whole outputs y and inputs x of products that have these syndromes: x is uniform, and the errors of
    y at four outputs drawn for each product give the syndromes."""
    n, count = p.rows, len(s)
    x = rng.integers(0, Q, (n, count))
    places = np.argsort(rng.random((count, n)), axis=1)[:, :4]
    z = p.z[places]                                                          # Lagrange: sum_k v_k z_k^r = s_r
    y = p.W @ x % Q
    for k in range(4):
        others = [z[:, j] for j in range(4) if j != k]
        a, b, c = others
        top = (s[:, 3] - (a + b + c) * s[:, 2] + (a * b % Q + a * c % Q + b * c % Q) * s[:, 1]
               - a * b % Q * c % Q * s[:, 0]) % Q
        low = (z[:, k] - a) * ((z[:, k] - b) % Q) % Q * ((z[:, k] - c) % Q) % Q
        y[places[:, k], np.arange(count)] += top * inverse(low) % Q
    return (y % Q).T, x[:4].T


def my_circuits(run, work, everything):
    """My mapping, timing, vectors and simulations."""
    if not (work / "cells_timing.v").is_file():
        (work / "cells_timing.v").write_text(C.strip_timing_checks((ROOT / C.CELL_MODELS).read_text())[0])
    benches = {"decide": work / "tb_decide_flags.v", "whole": work / "tb_whole_code4.v", "chain": work / "tb_chain.v"}
    for path, text in zip(benches.values(), (DECIDE_BENCH, WHOLE_BENCH, CHAIN_BENCH)):
        if not path.is_file() or path.read_text() != text:
            path.write_text(text)
    facts = {"work": work, "benches": benches, "front": {}, "reduce": {}, "decide": {}, "chain": {}, "outputs": {},
             "windows": []}
    note = lambda text: print(f"  ... {text}", flush=True)
    for c in CIRCUITS.values():
        my_mapping(c, work)
        my_timing(c, work)
    note("ten circuits mapped again, their timing at both corners")
    for (part, name), sizes in SIZES.items():
        p, short = PARTS[part], f"{part}_{name}"
        code, (lanes, width, sum_width) = next(c for c in p.codes if c.name == name), lanes_and_widths((part, name))
        front, reduction = CIRCUITS[f"decoders_{name}_part_{part}"], CIRCUITS[f"reduction_{name}_part_{part}"]
        sets = front_vectors(p, code, lanes, width)
        y = np.concatenate(list(sets.values()))
        some = few_of(sets.values(), {"A": 2, "B": 24}[part])
        few = few_of(sets.values(), {"A": 24, "B": 60}[part])
        facts["front"][part, name] = sets, y, some, few
        defines = {"PERIOD": DIGITS * (p.rows // lanes + 4)}
        for tag, chosen in (("all", slice(None)), ("some", some), ("few", few)):
            write_words(work / f"vectors/front_{short}_{tag}.hex", lane_words(y[chosen], lanes, width), (lanes * width + 3) // 4)
        for simulation, tag, count in ((RTL, "all", len(y)), (ZERO, "some", len(some)), (CELL, "some", len(some))):
            simulate(f"front_{short}_{simulation[:4]}", front, simulation, front.bench,
                     [f"+S={work}/vectors/front_{short}_{tag}.hex"], {**defines, "CASES": count}, work)
        v = reduction_vectors(p, code, sum_width)
        facts["reduce"][part, name] = v
        write_words(work / f"vectors/reduce_{short}.hex", v % (1 << sum_width + 1), (sum_width + 4) // 4)
        for simulation in (RTL, ZERO, CELL):
            simulate(f"reduce_{short}_{simulation[:4]}", reduction, simulation, reduction.bench,
                     [f"+S={work}/vectors/reduce_{short}.hex"], {"CASES": len(v), "PERIOD": p.rows + 2}, work)
        facts["chain"][part, name] = x, y, _ = chain_products(p, code, *CHAINS[part])
        write_words(work / f"vectors/chain_{short}_s.hex", lane_words(y.transpose(2, 0, 1), lanes, width),
                    (lanes * width + 3) // 4)
        write_words(work / f"vectors/chain_{short}_x.hex", x[:4].T.ravel(), 4)
        chain_simulation(f"chain_{short}", part, name, facts)
        note(f"decoders, reduction and all circuits in a row: part {part}, {name}")
    for part, p in PARTS.items():
        c, vectors = CIRCUITS[f"decision_part_{part}"], decision_vectors(p)
        s, flags = all_of(vectors)
        write_words(work / f"vectors/decide_{part}.hex", packed(s, flags), 20)
        simulate(f"decide_{part}", c, RTL, benches["decide"], [f"+VEC={work}/vectors/decide_{part}.hex"],
                 {"CASES": len(s)}, work)
        few = few_of([v for v, _ in vectors.values()], 40)
        write_words(work / f"vectors/few_{part}.hex", packed(s[few], flags[few]), 20)
        big = [160 if name in (ONLY_S1, ONLY_S3) else 16 for name in vectors]
        ends = np.cumsum([0] + [len(v) for v, _ in vectors.values()])
        some = np.concatenate([lo + spread(len(v), n) for lo, n, (v, _) in zip(ends, big, vectors.values()) if len(v)])
        back = np.array([pow(p.w, r, Q) for r in range(4)])                   # x_r = -s_r w^r / N
        x = -s[some] * back % Q * pow(p.rows, -1, Q) % Q
        write_words(work / f"vectors/whole_{part}.hex", packed(x, flags[some]), 20)
        simulate(f"whole_{part}", c, ZERO, benches["whole"], [f"+VEC={work}/vectors/whole_{part}.hex"],
                 {"CASES": len(some)}, work)
        facts["decide"][part] = vectors, some, few
        rng = np.random.default_rng([3015, p.rows])
        for simulation, each in ((RTL, 12), (ZERO, {"A": 2, "B": 8}[part]), (CELL, {"A": 2, "B": 4}[part])):
            at = few_of([v for v, _ in vectors.values()], each)
            at = at[rng.permutation(len(at))]                                 # one after the other, of any kind
            y, x = complete_outputs(p, s[at], flags[at], rng)
            facts["outputs"][part, simulation] = y, x, flags[at], s[at]
            tag = f"{part}_{simulation[:4]}"
            for name, words in (("y", y.ravel()), ("x", x.ravel()), ("f", flags[at].ravel())):
                write_words(work / f"vectors/outputs_{tag}_{name}.hex", words, 4)
            simulate(f"outputs_{tag}", c, simulation, c.bench,
                     [f"+{name.upper()}={work}/vectors/outputs_{tag}_{name}.hex" for name in "yxf"] + ["+P=1", "+GAP=0"],
                     {"CASES": len(at)}, work)
        note(f"the decision, part {part}: {len(s)} vectors of my own")
    for c in CIRCUITS.values():
        for k in range(len(windows_of(c))):
            if everything or c.kind != "decision" or k in (0, 2, 7, 8):
                for simulation in SIMULATIONS:
                    my_window(run, c, k, simulation, work)
                    facts["windows"].append((c.slug, k, simulation))
    note(f"{len(facts['windows'])} windows simulated again")
    return facts


def chain_simulation(name, part, code, facts, faulty=None):
    """All circuits in one simulation; `faulty` puts a changed source in the place of one."""
    work, whole = facts["work"], Circuit("decision", part)
    whole.sizes = CIRCUITS[f"decoders_{code}_part_{part}"].sizes
    sources = [*whole.sources, "rtl/E30.1/code_front.v", "rtl/E30.1/reduce_code.v"]
    if faulty:
        sources = [faulty[1] if s == faulty[0] else s for s in sources]
    count = facts["chain"][part, code][0].shape[1]
    return simulate(name, whole, RTL, facts["benches"]["chain"],
                    [f"+S={work}/vectors/chain_{part}_{code}_s.hex", f"+X={work}/vectors/chain_{part}_{code}_x.hex"],
                    {"CASES": count, "PERIOD": PERIODS[part, code]}, work, sources=sources)


def window_name(c, k, simulation):
    return f"{c.slug}_{k}_{simulation.replace(' ', '_')}"


def my_window(run, c, k, simulation, work):
    """A window of the run again, from its inputs."""
    rtl, period = ROOT / run.path("rtl"), windows_of(c)[k][1]
    if c.kind == "decision":
        arguments = [f"+{v.upper()}={rtl}/{c.slug}_{k}_{v}.hex" for v in "yxf"] + ["+P=1", f"+GAP={period - 1 - c.points}"]
        defines = {"CASES": WINDOW_PRODUCTS + 2}
    else:
        arguments = [f"+S={rtl}/{c.slug}_{k}.hex"]
        cases = FRONT_PRODUCTS[c.part] if c.kind == "decoders" else WINDOW_PRODUCTS * c.points
        defines = {"CASES": cases, "PERIOD": period}
    simulate(f"window_{window_name(c, k, simulation)}", c, simulation, c.bench, arguments, defines, work, window=True)


def prepare(run, work, everything, reuse, checkout):
    if not reuse and work.is_dir() and any(work.iterdir()):
        raise SystemExit("the work folder is not empty; with --reuse I take what is in it")
    work.mkdir(parents=True, exist_ok=True)
    note = lambda text: print(f"  ... {text}", flush=True)
    facts = {"instances": {}, "neurosim": {}}
    for part, case in CASES:
        for k in range(INSTANCES) if everything else {"A": SOME_A, "B": SOME_B}[part]:
            name = record_name(part, case, k)
            facts["instances"][name] = kept(work, f"instance_{name}", lambda: instance(PARTS[part], case, k), reuse)
    note(f"{len(facts['instances'])} instances rebuilt from their cells")
    for name, part, k in ARRAYS if checkout else []:
        facts["neurosim"][name] = kept(work, f"neurosim_both_{part}_{k}",
                                       lambda: neurosim(checkout, part, k, work / "neurosim"), reuse)
        note(f"NeuroSim: {name}")
    facts.update(my_circuits(run, work, everything))
    return facts


# ---- A: files and plan ---------------------------------------------------------------------------

def log_name(run):
    return f"logs/E30.1/E30.1_{run.name}.log"


def report_of(c, k, simulation):
    return f"{OUT}/{c.slug}_power_{k}_{simulation.replace(' ', '_')}.txt"


def power_script(c, k, simulation):
    return f"{SCRIPTS}/power_{window_name(c, k, simulation)}.tcl"


def saved_files():
    """The inputs of the simulations in rtl/ and the lines of each of them. The first set of the decoders, every pair of
    decisions, is too long to keep; what the netlists took of it is there."""
    names, ends = [], [s.replace(" ", "_") for s in SIMULATIONS]
    for c in CIRCUITS.values():
        kinds = [f"_{v}" for v in "yxf"] if c.kind == "decision" else [""]
        for k in range(len(windows_of(c))):
            names += [f"{c.slug}_{k}{v}.hex" for v in kinds] + [f"{c.slug}_{k}_{s}.txt" for s in ends]
        if c.kind == "decoders":
            names += [f"{c.slug}_{v}{end}" for v in FRONT_FILES[1:] for end in (".hex", "_rtl.txt")]
            names += [f"{c.slug}_{v}_netlist{end}" for v in FRONT_FILES for end in (".hex", *(f"_{s}.txt" for s in ends))]
        elif c.kind == "reduction":
            names += [f"{c.slug}_test{end}" for end in (".hex", "_rtl.txt", *(f"_{s}.txt" for s in ends))]
        else:
            names += [f"{c.slug}_vectors.hex", f"{c.slug}_test_rtl.txt"]
            names += [f"{c.slug}_test_netlist{end}" for end in (*(f"{v}.hex" for v in kinds), *(f"_{s}.txt" for s in ends))]
        names += [f"{c.slug}_chain_{code}_rtl.txt" for code in ([c.code] if c.code else ("AN", "ABN"))]
    return names + [f"chain_{part}_{code}_{v}.hex" for part, code in SIZES for v in ("digits", "sums", "y", "x", "f")]


FRONT_FILES = ["pairs", "flags", "products"]                 # the sets of the decoders, in the order of tests.csv


def expected_files(run):
    files = [run.path(f"{name}.csv") for name in TABLES]
    files += [run.path("config.json"), run.path("records/instances.npz"), PROTOCOL, log_name(run)]
    files += [run.path(f"rtl/{name}") for name in saved_files()] + list(SIZES.values())
    files += [f"logs/E30.1/neurosim_{run.name}_{log_slug(name)}{q}.log" for name, _, _ in ARRAYS for q in ("", "_quotient")]
    for c in CIRCUITS.values():
        files += [c.netlist, f"{OUT}/{c.slug}_timing.txt", f"{OUT}/{c.slug}_timing_slow.txt", f"{OUT}/{c.slug}_stat.txt",
                  f"{SCRIPTS}/{c.slug}.ys", f"{SCRIPTS}/timing_{c.slug}.tcl", f"{SCRIPTS}/timing_slow_{c.slug}.tcl"]
        files += [f(c, k, s) for k in range(len(windows_of(c))) for s in SIMULATIONS for f in (report_of, power_script)]
    return files


def log_slug(name):
    return re.sub(r"\W+", "_", name.replace(" = ", "_"))


def check_plan(report, run, stored):
    report.say("A. files and plan")
    files = expected_files(run)
    missing = [p for p in files if not run.exists(p)]
    report.count("files of the run, its logs, scripts, netlists and reports", len(files), len(missing), ", ".join(missing[:3]))
    others = sorted({p.name for p in (ROOT / run.path("rtl")).iterdir()} - set(saved_files()))
    report.say(f"    rtl/ holds the inputs and lines of the simulations and {len(others)} other files" + (": " if others else "")
               + ", ".join(others[:4]))
    config = stored["config"]
    wanted = {"Q": Q, "N": 256, "OMEGA": OMEGA, "A_INSTANCES": None, "B_INSTANCES": None, "CLOCK_NS": CLOCK_NS,
              "LONG_PERIOD": LONG, "FRONT_CASES": FRONT_PRODUCTS, "CHAINED": {"A": 128, "B": 1024},
              "FAMILIES": ["AN per digit, best A", "ABN per digit, best A"], **RUNS,
              "PARTS": {part: {"rows": p.rows, "bits": p.c, "sizes": [SIZES[part, c.name] for c in p.codes],
                               "period": [PERIODS[part, c.name] for c in p.codes]} for part, p in PARTS.items()}}
    report.equal("config.json: modulus, all instances, codes, files of sizes, cycles between two products, the runs it reads",
                 [json.dumps(v) for v in wanted.values()], [json.dumps(config.get(k, "absent")) for k in wanted])
    hashed = stored["files"]
    report.equal("SHA-256 of every file that the run hashed, as it is now",
                 [C.sha256_of(run.where(p)) for p in hashed], list(hashed.values()), f"{len(hashed)} files")
    needed = list(dict.fromkeys([p for c in CIRCUITS.values() for p in (*c.sizes, *c.sources, c.bench)] + [C.ANNOTATE]
                                + [f"{RUNS[name]}/{table_}.csv" for name, table_ in (
                                    ("E10_1_RUN", "per_transform"), ("E26_1_RUN", "energy"), ("E26_2_RUN", "energy"),
                                    ("E27_2_RUN", "energy"), ("E30_RUN", "outcomes"))]))
    report.count("the run hashed every source, testbench and table that it reads", len(needed),
                 sum(p not in hashed for p in needed), ", ".join(p for p in needed if p not in hashed))


# ---- B: codes, sizes, arrays ---------------------------------------------------------------------

def check_codes(report, run, facts, state):
    report.say("B. the codes, the files of sizes, the arrays")
    mine, theirs, rows = [], [], table(run, f"{RUNS['E30_RUN']}/constants.csv")
    for part, p in PARTS.items():
        for c, family in zip(p.codes, ("AN per digit", "ABN per digit")):
            row = next(r for r in rows if r["family"] == family and int(r["cell_bits"]) == p.c)
            mine.append([c.a, c.b, c.slices])
            theirs.append([int(row["best_A"]), int(row["best_B"]), int(row["slices"])])
    report.equal("A, B and the slices of the four codes: the best constants of E30, as many slices as A B (q - 1) needs",
                 mine, theirs, "; ".join(f"{a} x {b} in {n}" for a, b, n in mine))
    mine, theirs, room, seen = [], [], [], []
    for (part, name), path in SIZES.items():
        p = PARTS[part]
        c = next(v for v in p.codes if v.name == name)
        s = sizes_in(run.text(path))
        most = (1 << int(p.rows * ((1 << p.c) - 1)).bit_length()) - 1       # the highest level of the converter
        digit = most * sum(1 << p.c * k for k in range(c.slices))
        named = max(c.values)
        high, low = (digit + named) * ((1 << DIGITS) - 1), -named * ((1 << DIGITS) - 1)
        mine.append([c.a, c.b, p.c, c.slices, 1, 1, c.back])
        theirs.append([s["CODE_A"], s["CODE_B"], s["CODE_C"], s["CODE_S"], s["CODE_YW"] == digit.bit_length(),
                       high < 1 << s["CODE_VW"] and low >= -(1 << s["CODE_VW"]), s["CODE_INVERSE"]])
        room.append(f"{path.split('/')[-1]}: a digit output up to {digit}, {s['CODE_YW']} bits, a sum from {low} to {high}, "
                    f"{s['CODE_VW']} bits and a sign")
        weights = [c.back * pow(2, k, Q) % Q for k in range(s["CODE_VW"])] + [-c.back * pow(2, s["CODE_VW"], Q) % Q]
        first = np.arange(sum(weights) + 1)
        second = (first & 8191) + (first >> 13) * 511
        seen.append(int(second.max()) < 4 * Q)
        state["never two q", part, name] = int(second.max()) < 2 * Q
        state["lanes", part, name] = s["CODE_LANES"]
    differ = report.equal("the four files of sizes: A, B, bits, slices, a width for every converter output and for every sum of "
                          "either sign, the inverse of A B mod q", mine, theirs, "; ".join(room))
    report.count("reduction: the folded sum of the first stage stays below 4 q for any input", 4, seen.count(False),
                 "below 2 q with " + ", ".join(f"{part} {name}" for part, name in SIZES if state["never two q", part, name])
                 + ", where the subtraction of 2 q never acts")
    report.equal("the points of part B: 16, w^(-1), w^(-2), w^(-3)", [16, 4, *PARTS["B"].z[1:4].tolist()],
                 [sizes_in(run.text(SMALL))[v] for v in ("N_POINTS", "N_WIDTH", "W1_CONST", "W2_CONST", "W3_CONST")])
    state["R0"] = not differ


def check_arrays(report, run, facts, state):
    rows = {r["array"]: r for r in table(run, run.path("arrays.csv"))}
    report.equal("arrays.csv: six arrays", [name for name, _, _ in ARRAYS], list(rows))
    frame, theirs, values, given, over, logs = [], [], [], [], [], {}
    for name, part, k in ARRAYS:
        p, r = PARTS[part], rows[name]
        factor, slices = array_of(part, k)
        p.slices_of(factor, slices)                                  # asserts that the slices hold factor x W
        frame.append([part, p.rows, p.c, factor, int(factor * (Q - 1)).bit_length() if k else 13, slices,
                      p.rows * slices * DIGITS])
        theirs.append([r["part"], *(int(r[c]) for c in ("rows", "bits_per_cell", "factor", "weight_bits", "slices",
                                                        "conversions"))])
        logs[name] = {}
        for suffix in ("", QUOTIENT):
            text = run.text(f"logs/E30.1/neurosim_{run.name}_{log_slug(name)}{'_quotient' if suffix else ''}.log")
            runs = [printed_values(t) for t in re.split(r"=+ input \d+ =+", text)[1:]]
            logs[name].update({v + suffix: np.array([x[v] for x in runs]) for v in PRINTED})
        values.append(array_values(logs[name], p, slices))
        given.append([number(r[c]) for c in ARRAY_COLUMNS])
    report.equal("arrays.csv: rows, bits, factor, bits of a weight, slices, conversions; the slices hold A B W", frame, theirs)
    limits = [[limit * abs(x) for limit, x in zip(DIGITS_OF_COLUMNS, v)] for v in values]
    report.close("arrays.csv: energies, their range, parts, interconnect, tiles, leakage over a product, the energy with the "
                 "quotient, time, clock, area and energy of a transform from the logs of NeuroSim (four or five digits)", values,
                 given,
                 limits, f"{len(ARRAYS)} arrays, 8 inputs each, twice")
    for (name, part, _), v in zip(ARRAYS, values):
        first = values[0 if part == "A" else 3]
        plain = frame[0 if part == "A" else 3]
        r = rows[name]
        over.append([v[0] / first[0] - number(r["over_plain"]), int(r["conversions"]) / plain[6]
                     - number(r["conversions_over_plain"])])
    report.close("arrays.csv: energy and conversions over the plain array", over, np.zeros((6, 2)), 5.1e-5 + 3e-6)
    state["array"] = {name: dict(zip(ARRAY_COLUMNS, v)) for (name, _, _), v in zip(ARRAYS, values)}
    state["array logs"] = logs
    state["array rows"] = rows
    if facts["neurosim"]:
        both = [v + suffix for suffix in ("", QUOTIENT) for v in PRINTED]
        a = [[facts["neurosim"][name][v].tolist() for v in both] for name, _, _ in ARRAYS]
        b = [[logs[name][v].tolist() for v in both] for name, _, _ in ARRAYS]
        report.close("my runs of NeuroSim on the six stored matrices, 8 inputs each, with the ceiling and with the quotient of "
                     "the shift-adds: energies, parts, times, area, leakage, tiles", a, b,
                     1.1e-5, "every value that it prints with six digits", relative=True)
    else:
        report.say("    skipped: NeuroSim is not run again here (no --neurosim); the tables are compared with its logs only")
    ups = [int(np.ceil(8 / array_of(part, k)[1])) for _, part, k in ARRAYS]
    given_up = [v[0] - v[ARRAY_COLUMNS.index("energy_with_the_quotient_nJ")] for v in values]
    report.say("    shift-adds over the digits per read: " + ", ".join(
        f"{name} {up} for {8 / array_of(part, k)[1]:.2f} ({gap:.2f} nJ less with the quotient)"
        for (name, part, k), up, gap in zip(ARRAYS, ups, given_up)))
    plain = {r["case"]: r for r in table(run, f"{RUNS['E10_1_RUN']}/array.csv")}
    old = [number(plain[case]["energy_nJ"]) for case in ("7681, residue", "stage of 16 points of E29, 1-bit cells")]
    whole = {r["case"]: number(r["energy_per_transform_nJ"]) for r in table(run, f"{RUNS['E10_1_RUN']}/per_transform.csv")}
    old += [whole["7681, residue"], whole["stage of 16 points of E29, 1-bit cells"]]
    new = [number(rows[n]["energy_nJ"]) for n in ("plain, part A", "plain, part B")]
    new += [number(rows[n]["energy_per_transform_nJ"]) for n in ("plain, part A", "plain, part B")]
    differ = report.close("R2: the plain arrays take the energies of E10.1, of a run and of a transform (nJ)", old, new, 1e-9,
                          ", ".join(map(str, new)))
    state["R2"] = not differ
    time = [int(state["array"][name]["latency_ns"] / CLOCK_NS + 1e-9) for name, _, k in ARRAYS if k]
    report.equal("the cycles between two products: the time of the array of the code at 10 ns", time, list(PERIODS.values()))
    names = {("A", "AN"): "A = 27, part A", ("A", "ABN"): "A = 23, B = 5, part A", ("B", "AN"): "A = 67, part B",
             ("B", "ABN"): "A = 79, B = 3, part B"}
    used = {key: DIGITS * PARTS[key[0]].rows // state["lanes", *key] for key in SIZES}
    busy = {key: (logs[name]["adc_latency"][0] + logs[name]["accumulation_latency"][0]) / CLOCK_NS for key, name in
            names.items()}
    state["pace"] = used, busy
    report.count("G4: the lanes take the digit outputs of a product within the time of the array", 4,
                 sum(used[key] > PERIODS[key] for key in SIZES),
                 "; ".join(f"{key[0]} {key[1]}: {used[key]} of {PERIODS[key]} cycles, converters and accumulation alone "
                           f"{busy[key]:.0f}" for key in SIZES))
    state["G4 lanes"] = all(used[key] <= PERIODS[key] for key in SIZES)


ARRAY_COLUMNS = ["energy_nJ", "energy_min_nJ", "energy_max_nJ", "adc_energy_nJ", "accumulation_energy_nJ",
                 "other_energy_nJ", "latency_ns", "clock_ns", "energy_per_transform_nJ", "used_subarrays_area_mm2",
                 "of_that_interconnect_nJ", "tiles", "leakage_over_a_product_nJ", "energy_with_the_quotient_nJ"]
DIGITS_OF_COLUMNS = [5.1e-5] * 7 + [5.1e-4, 5.1e-5, 5.1e-4, 5.1e-5, 1e-9, 5.1e-4, 5.1e-5]      # half a unit of the last one
SUBS = {"A": 1, "B": 32}                                                    # products of an array per transform


def array_values(v, p, slices):
    """The columns of arrays.csv from what NeuroSim printed for the 8 inputs; one subarray of rows x rows cells for
    every slice."""
    e = v["energy"] / 1e3
    return [e.mean(), e.min(), e.max(), *(v[k].mean() / 1e3 for k in ("adc", "accumulation", "other")), v["latency"][0],
            v["clock"][0], SUBS[p.name] * e.mean(), slices * v["area"][0] / 1e6, v["interconnect"].mean() / 1e3, v["tiles"][0],
            v["leakage"][0] * v["latency"][0] * 1e-6, v["energy" + QUOTIENT].mean() / 1e3]


# ---- C: outcomes and verdicts --------------------------------------------------------------------

SCHEMES = ["three references", "four references, rule 5", "four references, rule 7"] + [
    f"{code} per digit, best A, {then}" for code in ("AN", "ABN") for then in
    ("alone", "then rule 5, places solved", "then rule 7, places solved")]
PRICED = [SCHEMES[0], SCHEMES[2], SCHEMES[5], SCHEMES[8]]
IN_E30 = [("three references", 0), ("four references", 1), ("AN per digit, best A", 3),
          ("AN per digit, best A, then four references that solve flagged outputs", 4), ("ABN per digit, best A", 6),
          ("ABN per digit, best A, then four references that solve flagged outputs", 7)]


def records(run):
    """The arrays of the records, read once."""
    path = run.path("records/instances.npz")
    if (path, "arrays") not in run.memo:
        with np.load(run.where(path)) as z:
            run.memo[path, "arrays"] = {k: z[k] for k in z.files}
    return run.memo[path, "arrays"]


def head_of(part, case, j):
    if part == "A":
        return ["A", "drift model of E1", "", str(TAUS[j])]
    return ["B", DEVICES[case[0]], CALIBRATIONS[case[1]], TIMES[j]]


def what_flags_leave(rows, p):
    """What the four references know of outputs with one or two flags, whatever stands there: the syndromes without
    these places; of more flags nothing."""
    s, flags = rows[:, :4] % Q, rows[:, 4:]
    out = np.zeros((len(s), 7), dtype=np.int64)
    out[:, 4] = flags[:, 0]
    out[:, :4] = np.where(flags[:, :1] == 0, s, 0)
    one, two = flags[:, 0] == 1, flags[:, 0] == 2
    out[one, 5] = flags[one, 1]
    out[one, :3] = without_place(s[one], p.z[flags[one, 1]][:, None])
    a, b = np.sort(flags[two, 1:], axis=1).T
    u = without_place(s[two], p.z[a][:, None])
    out[two, 5], out[two, 6] = a, b
    out[two, :2] = (u[:, 1:] - p.z[b][:, None] * u[:, :2]) % Q
    return out


def check_outcomes(report, run, facts, state):
    report.say("C. outcomes and verdicts")
    z = records(run)
    values = differ = decided = foreign = 0
    for name, mine in facts["instances"].items():
        for field in ("outcome", "kinds3", "kinds"):
            values, differ = values + mine[field].size, differ + int((mine[field] != z[f"{name}__{field}"]).sum())
        p = PARTS[name[0]]
        for k in (0, 1):
            seen = {tuple(v) for v in np.unique(what_flags_leave(mine[f"seen_{k}"].reshape(-1, 7), p), axis=0).tolist()}
            cases = what_flags_leave(z[f"{name}__cases_{k}"].T, p)
            decided, foreign = decided + len(cases), foreign + sum(tuple(v) not in seen for v in cases.tolist())
    report.count("records: my instances from their cells on: outcomes of nine schemes, kinds of verdict", values, differ,
                 f"{sum(n[0] == 'A' for n in facts['instances'])} instances of part A, "
                 f"{sum(n[0] == 'B' for n in facts['instances'])} of part B, five times each")
    report.count("records: the syndromes and flags that the run kept of these instances are among mine", decided, foreign,
                 "at outputs with a flag but for the flagged places")
    mine, kinds, e30, right5, right7, wrong = [], [], [], [0, 0], [0, 0], 0
    pooled = {}
    for part, case in CASES:
        names = [record_name(part, case, k) for k in range(INSTANCES)]
        o, k3, k4 = (np.array([z[f"{n}__{f}"] for n in names]).sum(axis=0) for f in ("outcome", "kinds3", "kinds"))
        total = INSTANCES * BATCH[part]
        for j in range(5):
            head = head_of(part, case, j)
            for i, scheme in enumerate(SCHEMES):
                v = o[j, i]
                good = f"{(v[0] + v[1]) / total:.5f}"
                mine.append([*head, scheme, total, *v, good, f"{v[3] / total:.3e}"])
                pooled[(*head, scheme)] = v
            for scheme, v in zip(PRICED, [None, *k4[j]]):
                row = [k3[j][0], k3[j][1], "", "", k3[j][2], *[""] * 5] if v is None else v.tolist()
                kinds.append([*head, scheme, total, *row])
                state["kinds"][(*head, scheme)] = [int(x) if x != "" else 0 for x in row]
            for n in (0, 1):
                right5[n] += int(o[j, 4 + 3 * n, :2].sum())
                right7[n] += int(o[j, 5 + 3 * n, :2].sum())
            wrong += int(o[j, [1, 2, 4, 5, 7, 8], 3].sum())
    rows = table(run, run.path("outcomes.csv"))
    report.equal("outcomes.csv from the records: 35 cases, nine schemes", [[str(v) for v in r] for r in mine],
                 [list(r.values()) for r in rows])
    rows = table(run, run.path("verdicts.csv"))
    state["verdicts same"] = 0 == report.equal(
                                               "verdicts.csv from the records: the kinds of verdict of the four schemes that are "
                                               "priced",
                 [[str(v) for v in r] for r in kinds], [list(r.values()) for r in rows])
    e30 = {(r["part"], r["device"], "" if r["part"] == "A" else r["calibration"], r["time"], r["scheme"]): r
           for r in table(run, f"{RUNS['E30_RUN']}/outcomes.csv")}
    a, b = [], []
    for part, case in CASES:
        for j in range(5):
            head = head_of(part, case, j)
            for name, i in IN_E30:
                r = e30[(*head, name)]
                a.append([int(r[c]) for c in ("right", "repaired", "flagged", "wrong")])
                b.append(pooled[(*head, SCHEMES[i])].tolist())
    differ = report.equal("R1: three references, rule 5, the codes alone and rule 5 behind them as in outcomes.csv of E30", a, b,
                          "35 cases")
    state["R1"] = not differ
    state["G3"] = wrong == 0
    report.count("G3: no wrong product behind four references, with rule 5 and rule 7, alone and behind the codes",
                 6 * sum(INSTANCES * BATCH[part] * 5 for part, _ in CASES), wrong)
    state["pooled"], state["right"] = pooled, (right5, right7)
    events = table(run, f"{RUNS['E30_RUN']}/events_per_product.csv")
    most = {part: max((r for r in events if r["part"] == part), key=lambda r: number(r["AN per digit, best A"])) for part in PARTS}
    taken = {"A": ("mean drift", "160"), "B": (CALIBRATIONS[1], "1 year")}
    state["most wrong"] = all((most[part]["calibration"], most[part]["time"]) == taken[part] for part in PARTS)
    label = lambda r: f"{r['device']}, {r['calibration']}"
    b, other = (next(r for r in events if (r["device"], r["calibration"], r["time"]) == (d, *taken["B"]))
                for d in ("pcmlike", "hermes2"))
    column = "AN per digit, best A"
    state["events per product"] = {"A most": (most["A"]["time"], number(most["A"][column])), "B chain": number(b[column]),
                                   "B most": (label(most["B"]), number(most["B"][column]))}
    state["events of part B"] = {short: [number(v[f"{short} per digit, best A"]) for v in events if v["part"] == "B"]
                                 for short in ("AN", "ABN")}
    state["most of the windows"] = number(b["AN per digit, best A"]) > number(other["AN per digit, best A"])
    report.say("    wrong decisions per product of the array of AN in E30: most in part B " + ", ".join(
        most["B"][c] for c in ("device", "calibration", "time", "AN per digit, best A"))
        + f"; pcmlike, per line, 1 year {b['AN per digit, best A']}")
    names = {"three": IN_E30[0][0], "four": IN_E30[1][0], "AN": IN_E30[3][0], "ABN": IN_E30[5][0]}
    state["E30 totals"] = {(short, r["time"]): number(r["total_nJ"]) for r in table(
        run, f"{RUNS['E30_RUN']}/energy_with_recomputation.csv") for short, name in names.items() if r["scheme"] == name}
    turns = [(o5 - o7) for o5, o7 in ((pooled[(*head_of(part, case, j), SCHEMES[1])], pooled[(*head_of(part, case, j), SCHEMES[2])])
                                     for part, case in CASES for j in range(5))]
    report.count("rule 7 turns repairs of rule 5 into rejections and changes nothing else", len(turns),
                 sum(int(d[0] != 0 or d[3] != 0 or d[1] != -d[2] or d[1] < 0) for d in turns),
                 f"{sum(int(d[1]) for d in turns)} products of the plain arrays")


# ---- D: sources, netlists, timing ----------------------------------------------------------------

def without_head(text):
    """A netlist without the comment lines at its head, which name the tool."""
    lines = text.split("\n")
    while lines and (not lines[0].strip() or lines[0].startswith("/*")):
        lines = lines[1:]
    return lines


def mine_text(run, path):
    return run.text(f"work/{path}") if run.exists(f"work/{path}") else ""


def timing_of(typical, slow):
    clock = C.clock_net(typical)[0] * VDD ** 2 / CLOCK_NS
    return [C.worst(typical, "max"), C.worst(typical, "min"), *C.violators(typical), round(clock, 6),
            round(CLOCK_NS - C.worst(slow, "max"), 4)]


def check_implementation(report, run, state):
    report.say("D. netlists and timing")
    lines = differ = 0
    scripts, wanted, mine, again, reports = [], [], [], [], []
    for c in CIRCUITS.values():
        a, b = without_head(mine_text(run, f"map/{c.slug}/netlist.v")), without_head(run.text(c.netlist))
        lines, differ = lines + max(len(a), len(b)), differ + sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b))
        wanted.append(yosys_script(c, f"{OUT}/{c.slug}_stat.txt", c.netlist))
        scripts.append(C.script_lines(run.text(f"{SCRIPTS}/{c.slug}.ys")))
        texts = [run.text(f"{OUT}/{c.slug}_{kind}.txt") for kind in ("timing", "timing_slow")]
        reports.append(timing_of(*texts))
        again.append(timing_of(*(mine_text(run, f"sta/{c.slug}/{corner}.txt") for corner in ("typical", "slow"))))
        mine.append([c.name, c.netlist, C.stat_area(run.text(f"{OUT}/{c.slug}_stat.txt")), *map(float, reports[-1])])
        state["clock mW"][c.slug] = C.clock_net(texts[0])[0] * VDD ** 2 / CLOCK_NS
        state["area", c.slug] = mine[-1][2]
        state["slack", c.slug], state["slow clock", c.slug] = reports[-1][0], reports[-1][5]
    report.count("my mapping of the sources gives the ten netlists of the run, line for line", lines, differ)
    report.equal("the ten mapping scripts have these sources and the flow of E26", wanted, scripts)
    rows = table(run, run.path("implementation.csv"))
    report.equal("implementation.csv: area, slack, pins above the limits, clock net and the clock of the slow corner, from the "
                 "reports", mine, [[r["design"], r["netlist"], *(number(v) for v in list(r.values())[2:])] for r in rows])
    report.close("my timing of the ten netlists, every port at the clock edge, against the reports", again, reports, 1e-9)
    met = [(v[0] > 0) + (v[1] > 0) + (v[2] == 0) + (v[3] == 0) for v in reports]
    state["G2"] = all(m == 4 for m in met)
    report.count("G2: setup and hold met and no pin above a limit at the typical corner", 4 * len(met), 4 * len(met) - sum(met),
                 f"least setup slack {min(v[0] for v in reports):.4f} ns, least hold slack {min(v[1] for v in reports):.4f} ns")


# ---- E: my vectors -------------------------------------------------------------------------------

def check_my_vectors(report, run, facts, state):
    report.say("E. my own vectors through RTL and netlists")
    for (part, name), (sets, y, some, few) in facts["front"].items():
        p, short = PARTS[part], f"{part}_{name}"
        code, lanes = next(c for c in p.codes if c.name == name), state["lanes", part, name]
        flags = code.named[y % code.ab] == FLAGGED
        n = np.bincount(flag_list(flags.transpose(1, 2, 0))[:, 0], minlength=4)
        far = flags.any(axis=1).reshape(len(y), -1, lanes).any(axis=2).sum(axis=1)
        close = flags.any(axis=1).reshape(len(y), -1, lanes).sum(axis=2).max(axis=1)
        for simulation, chosen in ((RTL, slice(None)), (ZERO, some), (CELL, some)):
            bad = front_mismatches(mine_text(run, f"sim/front_{short}_{simulation[:4]}/out.txt"), y[chosen], code, lanes)
            state["G1"].append(sum(bad[:2]))
            detail = ""
            if simulation == RTL:
                detail = (f"every residue mod {code.ab} in every lane, every one and two decisions of a digit output, "
                          f"{int(flags.sum())} flags; products with no, one, two and more flagged outputs: "
                          f"{', '.join(map(str, n))}, {int((far > 1).sum())} of them in two groups or more, "
                          f"{int((close > 1).sum())} with two in one group")
            report.count(f"decoders, {name}, part {part}, {simulation}: every digit output and every list as my decoder",
                         y[chosen].size + len(y[chosen]), sum(bad[:2]), detail)
        v = facts["reduce"][part, name]
        for simulation in (RTL, ZERO, CELL):
            got = [int(line.split()[1]) for line in mine_text(run, f"sim/reduce_{short}_{simulation[:4]}/out.txt").split("\n")
                   if line[:2] == "R "]
            want = reduced(v, code)
            bad = int((np.array(got) != want).sum()) if len(got) == len(want) else len(want)
            state["G1"].append(bad)
            report.count(f"reduction, {name}, part {part}, {simulation}: sums of either sign divided by A B mod q", len(v), bad,
                         f"{int((v < 0).sum())} below 0, from {v.min()} to {v.max()}" if simulation == RTL else "")
    for part, (vectors, some, _) in facts["decide"].items():
        p = PARTS[part]
        s, flags = all_of(vectors)
        model, kind = four_references(s, p, 7, flags)
        rows, strange, found = verdict_lines(mine_text(run, f"sim/decide_{part}/out.txt"), "V")
        wrong = wrong_verdicts(rows, model) + strange
        state["G1"].append(wrong)
        counts = np.bincount(kind, minlength=10)
        report.count(f"decision, part {part}: the decision unit (RTL) decides my vectors as my rule 7", len(s), wrong,
                     "; ".join(f"{n} {name}" for name, n in zip(KINDS, counts)))
        ends = np.cumsum([0] + [len(v) for v, _ in vectors.values()])
        if part == "A":
            sizes = [len(vectors[name][0]) for name in (ONLY_S1, ONLY_S3)]
            report.equal("every pair of values of A with s1 = 0 alone and every one with s3 = 0 alone, 10 240 each: repaired by "
                         "the circuit", [10240, 10240, 0], [*sizes, sum(int((rows[lo:hi, 1] != 2).sum()) for name, lo, hi in zip(
                             vectors, ends, ends[1:]) if name in (ONLY_S1, ONLY_S3))] if len(rows) == len(s) else [0, 0, 1])
        if len(rows) == len(s):
            slow = {KINDS[k]: [int(rows[kind == k, 6].min()), int(rows[kind == k, 6].max())] for k in range(10)
                    if (kind == k).any()}
            state["cycles", part] = slow
            products = np.array(found["P"]).ravel()
            state["products", part] = {k: sorted(set(products[kind == k].tolist())) for k in (5, 6, 7, 8)}
            report.say("    cycles from the syndromes to the verdict: " + "; ".join(
                f"{name} {a}" + (f" to {b}" if b > a else "") for name, (a, b) in slow.items()))
        rows, strange, _ = verdict_lines(mine_text(run, f"sim/whole_{part}/out.txt"), "V")
        wrong = wrong_verdicts(rows, model[some]) + strange
        state["G1"].append(wrong)
        report.count(f"decision, part {part}: the whole netlist decides these syndromes and flags (its counter of the outputs "
                     "held)", len(some), wrong, f"{int((flags[some, 0] > 0).sum())} with a flag" + (
                         "; 160 pairs with s1 = 0 alone and 160 with s3 = 0 alone" if part == "A" else ""))
        for simulation in (RTL, ZERO, CELL):
            y, x, f, wanted = facts["outputs"][part, simulation]
            s2 = (y @ p.H.T - p.rows * x) % Q
            model2, _ = four_references(s2, p, 7, f)
            rows, strange, _ = verdict_lines(mine_text(run, f"sim/outputs_{part}_{simulation[:4]}/out.txt"), "C")
            wrong = wrong_verdicts(rows, model2) + strange + int((s2 != wanted % Q).sum())
            state["G1"].append(wrong)
            report.count(f"decision, part {part}, {simulation}: whole outputs one after the other, their flags with the begin",
                         len(y), wrong)
    for (part, name), (x, y, E) in facts["chain"].items():
        p = PARTS[part]
        code = next(c for c in p.codes if c.name == name)
        a = chain_answers(p, code, x, y, E, mine_text(run, f"sim/chain_{part}_{name}/out.txt"))
        state["chain", part, name] = a
        state["G1"].append(a["different"] + a["strange"] + a["wrong"])
        report.count(f"all circuits in one simulation at the pace of the array, part {part}, {name}", a["products"],
                     a["different"] + a["strange"] + a["wrong"],
                     f"{CHAINS[part][2]} products of instance {CHAINS[part][1]} and {CHAINS[part][3]} of my own; "
                     f"{a['sums below 0']} sums below 0 in {a['products with a sum below 0']} products; delivered right "
                     f"{a['right']}, wrong {a['wrong']}, rejected {a.get('rejected')}; a verdict at most {a.get('longest')} "
                     f"cycles after the last digit")


# ---- F: tests.csv, decisions.csv and chain.csv from the files of the run -------------------------

def digit_outputs(run, path, part, name, lanes, width):
    """Words of a file of the decoders as (products, 13, rows)."""
    key = run.path(path), "digit outputs"
    if key not in run.memo:
        words, mask = [int(w, 16) for w in run.text(run.path(path)).split()], (1 << width) - 1
        run.memo[key] = np.array([[w >> width * k & mask for k in range(lanes)] for w in words],
                                 dtype=np.int64).reshape(-1, DIGITS, PARTS[part].rows)
    return run.memo[key]


TEST_COLUMNS = ["count", "digit_outputs_with_an_error", "flagged", "products", "products_with_a_flag", "mismatches"]


def test_row(text, y, code, lanes):
    """A row of tests.csv from the digit outputs of a set and the lines of a simulation."""
    residue = code.named[y % code.ab]
    flags = (residue == FLAGGED).any(axis=1).any(axis=1)
    return [y.size, int((residue != 0).sum()), int((residue == FLAGGED).sum()), len(y), int(flags.sum()),
            sum(front_mismatches(text, y, code, lanes)[:2])]


def check_tests(report, run, facts, state):
    """tests.csv. The run keeps the vectors of its sets but for the first of the decoders in RTL, every pair of decisions;
    of this one I count a set of my own that holds the same decisions."""
    report.say("F. the vectors of the run")
    rows = {(r["design"], r["simulation"], r["vectors"]): r for r in table(run, run.path("tests.csv"))}
    mine, theirs, taken, foreign, outputs = [], [], 0, 0, {"A": 0, "B": 0}
    sums, sum_theirs, held, sizes, first, first_theirs, few, spans = [], [], [], [], [], [], [], []
    for (part, name) in SIZES:
        c, p = CIRCUITS[f"decoders_{name}_part_{part}"], PARTS[part]
        code, (lanes, width, sum_width) = next(v for v in p.codes if v.name == name), lanes_and_widths((part, name))
        sets = [key[2] for key in rows if key[0] == c.name and key[1] == RTL]
        outputs[part] += sum(int(rows[c.name, RTL, v]["count"]) for v in sets)
        own = facts["front"][part, name][0][EVERY_PAIR]
        residue = code.named[own % code.ab]
        first.append([own.size, int((residue != 0).sum()), int((residue == FLAGGED).sum()), len(own), 0])
        first_theirs.append([int(rows[c.name, RTL, sets[0]][k]) for k in TEST_COLUMNS if k != "products_with_a_flag"])
        whole = {}
        for file, label in zip(FRONT_FILES, sets):
            if file != "pairs":
                y = whole[file] = digit_outputs(run, f"rtl/{c.slug}_{file}.hex", part, name, lanes, width)
                mine.append(test_row(run.text(run.path(f"rtl/{c.slug}_{file}_rtl.txt")), y, code, lanes))
                theirs.append([int(rows[c.name, RTL, label][k]) for k in TEST_COLUMNS])
            y = digit_outputs(run, f"rtl/{c.slug}_{file}_netlist.hex", part, name, lanes, width)
            for simulation in SIMULATIONS:
                text = run.text(run.path(f"rtl/{c.slug}_{file}_netlist_{simulation.replace(' ', '_')}.txt"))
                mine.append(test_row(text, y, code, lanes))
                theirs.append([int(rows[c.name, simulation, label][k]) for k in TEST_COLUMNS])
            taken += len(y)
            if file == "pairs":                               # one or two decisions in every output of a product
                wrong = (code.named[y % code.ab] != 0).sum(axis=1)
                foreign += int(((wrong > 2).any(axis=1)).sum())
            else:
                pool = {v.tobytes() for v in whole[file]}
                foreign += sum(v.tobytes() not in pool for v in y)
        flagged = code.named[whole["flags"] % code.ab] == FLAGGED               # (products, 13, rows)
        digits, places = flagged.sum(axis=1), flagged.any(axis=1)
        number_of = places.sum(axis=1)
        few.append([np.bincount(number_of, minlength=6).tolist(), sorted(set(digits[digits > 0].tolist()))])
        at_ends = (flagged[:, 0].any(axis=1) | flagged[:, -1].any(axis=1))[number_of > 0]
        span = [int(np.ptp(np.flatnonzero(v))) for v in places if v.sum() > 1]
        spans.append(f"{part} {name}: {int(at_ends.sum())} of {len(at_ends)} with a flag in the first or the last digit, "
                     f"{sum(v < 16 for v in span)} of {len(span)} within 16 places")
        c = CIRCUITS[f"reduction_{name}_part_{part}"]
        words = C.words(run, run.path(f"rtl/{c.slug}_test.hex"))
        v = np.where(words >= 1 << sum_width, words - (1 << sum_width + 1), words)
        for simulation in (RTL, *SIMULATIONS):
            got = [int(line.split()[1]) for line in run.text(run.path(
                f"rtl/{c.slug}_test_{simulation.replace(' ', '_')}.txt")).split("\n") if line[:2] == "R "]
            r = [row for key, row in rows.items() if key[:2] == (c.name, simulation)]
            sums.append([len(v), int((np.array(got) != reduced(v, code)).sum()) if len(got) == len(v) else len(v), 1])
            sum_theirs.append([int(r[0]["count"]), int(r[0]["mismatches"]), len(r)])
        have = set(v.tolist())
        held.append([all(1 << k in have for k in range(sum_width)), (1 << sum_width) - 1 in have, -(1 << sum_width) in have,
                     int((v < 0).sum()) > 200])
        sizes.append(len(v))
    report.equal("tests.csv, decoders, every decision and every pair in RTL: digit outputs, those with an error, flags, "
                 "products, no mismatch; my own set of the same decisions", first, first_theirs,
                 "my set goes through the RTL above; the run does not keep the inputs of this one")
    report.equal("tests.csv, decoders, the other sets in RTL and all three in both simulations of the netlists, from their "
                 "inputs and lines", mine, theirs)
    report.count("the products that the netlists took are products of their set in RTL; of the pairs one or two wrong digit "
                 "outputs an output", taken, foreign)
    report.equal("the products with flagged outputs: 12 each with none to five, every one of these in one to three digits",
                 [[[12] * 6, [1, 2, 3]]] * 4, few, "; ".join(spans))
    report.equal("tests.csv, reductions: sums and mismatches in RTL and netlists", sums, sum_theirs)
    report.equal("the sums of the run: every single bit, the largest and the smallest, more than 200 below 0", [[True] * 4] * 4,
                 held)
    state["digit outputs"], state["sums of the run"] = outputs, sizes
    state["G1"] += [m[-1] for m in mine] + [m[1] for m in sums] + [foreign] + [int(r["mismatches"]) for r in rows.values()]


KIND_OF = {"no error": {0}, "one wrong output": {1}, "two wrong outputs, values in A": {2, 3},
           "equal values half a turn apart": {3}, "three wrong outputs, values in A": {4}, "one flag, repaired": {5},
           "one flag, rejected": {6}, "two flags, repaired": {7}, "two flags, rejected": {8}, "more than two flags": {9},
           "one flag at every place": {5}, "two flags, one of the two outputs right": {7},
           "one syndrome changed": {3, 4, 6, 8}, "two wrong outputs, values in A, s1 = 0": {2}}
VERDICT_OF = {0: (0, 0), 1: (1, 1), 2: (1, 2), 3: (2, 0), 4: (2, 0), 5: (1, 1), 6: (2, 0), 7: (1, 2), 8: (2, 0), 9: (2, 0)}


def check_decisions(report, run, state):
    rows, mine = table(run, run.path("decisions.csv")), []
    strange_all = kinds_wrong = decided = foreign = 0
    nets, places, one_zero, wrong = {}, {}, {}, []
    for part, p in PARTS.items():
        c = CIRCUITS[f"decision_part_{part}"]
        own = [r for r in rows if r["design"] == c.name]
        words = C.words(run, run.path(f"rtl/{c.slug}_vectors.hex")).reshape(-1, 7)
        y, x, f = (C.words(run, run.path(f"rtl/{c.slug}_test_netlist_{k}.hex")).reshape(-1, w) for k, w in
                   (("y", p.rows), ("x", 4), ("f", 3)))
        vectors = {RTL: (words[:, :4], words[:, 4:])}
        vectors.update({s: ((y @ p.H.T - p.rows * x) % Q, f) for s in SIMULATIONS})
        known = {tuple(v) for v in used_flags(words).tolist()}
        foreign += sum(tuple(v) not in known for v in used_flags(np.concatenate(vectors[ZERO], axis=1)).tolist())
        state["decisions", part], nets[part] = len(words), len(y)
        for simulation, (s, flags) in vectors.items():
            model, kind = four_references(s, p, 7, flags)
            path = f"rtl/{c.slug}_test_{'' if simulation == RTL else 'netlist_'}{simulation.replace(' ', '_')}.txt"
            got, strange, _ = verdict_lines(run.text(run.path(path)), "C")
            strange_all += strange + abs(len(got) - len(s))
            at = 0
            for r in (r for r in own if r["simulation"] == simulation):
                n = int(r["count"])
                v, m, q = got[at:at + n], model[at:at + n], kind[at:at + n]
                bad = wrong_verdicts(v, m)
                wrong.append(bad)
                kinds_wrong += sum(int(k) not in KIND_OF.get(r["vectors"], range(10)) for k in q)
                mine.append([c.name, simulation, r["vectors"], n, *(int((m[:, 0] == k).sum()) for k in range(3)), bad,
                             int(v[:, 6].min()), int(v[:, 6].max())])
                if simulation == RTL and r["vectors"] == "one flag at every place":
                    places[part] = sorted(set(flags[at:at + n, 1].tolist())), int((s[at:at + n] == 0).all(axis=1).sum())
                decided += n
                at += n
            strange_all += abs(at - len(s))
            if simulation == RTL:
                k = (flags[:, 0] == 0) & (model[:, 1] == 2)
                one_zero[part] = [int((k & (s[:, a] == 0) & (s[:, b] != 0)).sum()) for a, b in ((1, 3), (3, 1))]
    theirs = [[r["design"], r["simulation"], r["vectors"], *(int(r[k]) for k in ("count", "clean", "corrected", "rejected",
                                                                                 "mismatches", "cycles_min", "cycles_max"))]
              for r in rows]
    report.equal("decisions.csv: the verdicts of my rule 7 on the syndromes and flags that the run kept, the lines of RTL and "
                 "netlists against them, their cycles", mine, theirs, f"{decided} decisions")
    report.count("every vector is of the kind of its set, and those of the netlists are among those of the RTL", decided + sum(
        nets.values()), kinds_wrong + strange_all + foreign)
    report.equal("one flag at every place: each of the 256 and 16 outputs", [list(range(p.rows)) for p in PARTS.values()],
                 [places.get(part, [[]])[0] for part in PARTS], "the error is 0 in " + " and ".join(
                     str(places.get(q, [0, 0])[1]) for q in PARTS))
    state["nets"], state["one zero"] = nets, one_zero
    state["three errors tried"], state["four repair wrongly"] = three_errors_taken_for_two(PARTS["A"])
    state["G1"] += [*wrong, strange_all, kinds_wrong, foreign]
    report.say("    repairable pairs with s1 = 0 alone and with s3 = 0 alone among the vectors of the RTL: " + "; ".join(
        f"part {part} {a} and {b}" for part, (a, b) in one_zero.items()))


def three_errors_taken_for_two(p, count=100):
    """Outputs with three errors that rule 7 takes for two: five errors on which no syndrome sees anything are the null
    vector of five columns of H; two of them, with values in A, are what the rule takes away, the others stay."""
    rng, e = np.random.default_rng(301), np.zeros((p.rows, count), dtype=np.int64)
    for b in range(count):
        while True:
            places = rng.permutation(p.rows)[:5]
            z = p.z[places]
            v = [int(np.prod([inverse(z[k:k + 1] - w)[0] for w in np.delete(z, k)], dtype=object) % Q) for k in range(5)]
            fits = [a for a in np.flatnonzero(p.in_a) if a and p.in_a[int(a) * pow(v[0], Q - 2, Q) * v[1] % Q]]
            if fits:
                scale = int(fits[0]) * pow(v[0], Q - 2, Q)
                e[places[2:], b] = [scale * w % Q for w in v[2:]]
                break
    d, _ = four_references(e.T @ p.H.T % Q, p)
    return count, int(((d[:, 0] != REFUSED) & left_over(e, d)).sum())


def used_flags(words):
    """Syndromes and flags of the decision, the places that count for nothing set to 0."""
    out = words.copy()
    out[out[:, 4] < 1, 5] = 0
    out[out[:, 4] < 2, 6] = 0
    out[out[:, 4] > 2, 5:] = 0
    return out


CHAIN_ARRAY = {"A": (None, "160 t0"), "B": ((2, 1), "pcmlike, per line, 1 year")}


def inputs_from_digits(y, named, flag, x4, p, code):
    """The inputs of products from the digit outputs of the array alone, digit by digit: these are W times the 256 or
    16 bits of a digit, so four references of each digit (the bits of x_0 to x_3 are known) correct what the lanes
    left, and W^-1 gives the bits. Bits (13, rows, products) and whether a digit gave bits."""
    n, count = p.rows, len(y)
    out = ((y - named) % Q * code.back % Q).reshape(-1, n)
    bits = np.stack([x4 >> d & 1 for d in range(DIGITS)], axis=1).reshape(-1, 4)
    lists = flag_list(flag.reshape(-1, 1, n).transpose(1, 2, 0))
    d, _ = four_references((out @ p.H.T - n * bits) % Q, p, 5, lists)
    for k in (0, 1):
        m = np.flatnonzero(d[:, 1] > k)
        out[m, d[m, 2 + 2 * k]] = (out[m, d[m, 2 + 2 * k]] - d[m, 3 + 2 * k]) % Q
    x = out @ p.back.T % Q
    known = (x <= 1).all(axis=1)
    return np.where(known[:, None], x, 0).reshape(count, DIGITS, n).transpose(1, 2, 0), known.reshape(count, DIGITS).T


def check_chain(report, run, state):
    rows = table(run, run.path("chain.csv"))
    mine, bad_files, events, truth = [], 0, {}, []
    for (part, name), r in zip(SIZES, rows):
        p, short = PARTS[part], f"chain_{part}_{name}"
        code, (lanes, width, sum_width) = next(c for c in p.codes if c.name == name), lanes_and_widths((part, name))
        words = {v: C.words(run, run.path(f"rtl/{short}_{v}.hex")) for v in ("sums", "y", "x", "f")}
        y = digit_outputs(run, f"rtl/{short}_digits.hex", part, name, lanes, width)
        count = len(y)
        residue = code.named[y % code.ab]
        flag = residue == FLAGGED
        named = np.where(flag, 0, residue)
        sums = ((y - named) << np.arange(DIGITS)[None, :, None]).sum(axis=1)
        given = words["sums"].reshape(count, p.rows)
        given = np.where(given >= 1 << sum_width, given - (1 << sum_width + 1), given)
        out = sums % Q * code.back % Q
        x4, lists = words["x"].reshape(count, 4), flag_list(flag.transpose(1, 2, 0))
        used = np.arange(3) <= np.minimum(lists[:, 0], 2)[:, None]
        bad = (given != sums).any(axis=1) | (words["y"].reshape(count, -1) != out).any(axis=1)
        bad |= ((words["f"].reshape(count, 3) != lists) & used).any(axis=1)
        bad_files += int(bad.sum())
        model, kind = four_references((out @ p.H.T - p.rows * x4) % Q, p, 7, lists)
        slug = f"decoders_{name}_part_{part}"
        wrong = front_mismatches(run.text(run.path(f"rtl/{slug}_chain_{name}_rtl.txt")), y, code, lanes)
        text = run.text(run.path(f"rtl/reduction_{name}_part_{part}_chain_{name}_rtl.txt"))
        got = [int(line.split()[1]) for line in text.split("\n") if line[:2] == "R "]
        differ = sum(wrong[:2]) + (int((np.array(got).reshape(count, -1) != out).sum()) if len(got) == out.size else out.size)
        verdicts, strange, _ = verdict_lines(run.text(run.path(f"rtl/decision_part_{part}_chain_{name}_rtl.txt")), "C")
        differ += wrong_verdicts(verdicts, model) + strange
        # the right product, from the digit outputs and the cells of instance 0
        bits, known = inputs_from_digits(y, named, flag, x4, p, code)
        case, label = CHAIN_ARRAY[part]
        cells = arrays_of_instance(p, case, 0)[1 + p.codes.index(code)][4]
        E, _ = digit_errors(cells, bits.transpose(1, 0, 2).reshape(p.rows, -1).astype(np.float64), p.c)
        exact = y.transpose(1, 2, 0) == code.ab * np.einsum("ij,djb->dib", p.W, bits) + E
        whole = known.all(axis=0) & exact.all(axis=(0, 1))
        x = (bits << np.arange(DIGITS)[:, None, None]).sum(axis=0)
        right = p.W @ x % Q
        delivered = model[:, 0] != REFUSED
        good = ~left_over(out.T - right, model)
        # a product with a digit that I cannot resolve: its delivered output is W x for an x that gives the same digit outputs
        for b in np.flatnonzero(delivered & ~whole):
            v = out[b].copy()
            for k in range(model[b, 1]):
                v[model[b, 2 + 2 * k]] = (v[model[b, 2 + 2 * k]] - model[b, 3 + 2 * k]) % Q
            xb = p.back @ v % Q
            Eb, _ = digit_errors(cells, digits_of(xb[:, None]), p.c)
            bitsb = np.stack([xb >> d & 1 for d in range(DIGITS)])
            good[b] = bool((y[b] == code.ab * (bitsb @ p.W.T) + Eb[:, :, 0]).all()) and (xb[:4] == x4[b]).all()
        whole_x = np.flatnonzero(known.all(axis=0))
        bad_files += int((x[:4, whole_x].T != x4[whole_x]).sum()) + int((known & ~exact.all(axis=1)).sum())
        _, count_events = digit_errors(cells, bits.transpose(1, 0, 2).reshape(p.rows, -1).astype(np.float64)
                                       * known.reshape(1, -1), p.c)
        events[part, name] = count_events, int((~known).sum())
        kinds = np.bincount(kind, minlength=10)
        state["chain kinds", part, name] = kinds
        mine.append([part, name, label, count, int((residue != 0).sum()), int((named != 0).sum()), int((sums < 0).sum()),
                     int((lists[:, 0] > 0).sum()), int((model[:, 0] == CLEAN).sum()), int((model[:, 0] == CORRECTED).sum()),
                     int((model[:, 0] == REFUSED).sum()), int((delivered & good).sum()), int((delivered & ~good).sum()), differ])
        truth.append([int((delivered & good).sum()), int((delivered & ~good).sum())])
    report.count("the files between the circuits: sums, reduced outputs and lists of flags as my model has them; the inputs that "
                 "the digit outputs give, with the cells of instance 0, give every digit output again", sum(m[3] for m in mine),
                 bad_files)
    report.equal("chain.csv: from the digit outputs, the lines of the circuits and the right product",
                 [[str(v) for v in m] for m in mine], [list(r.values()) for r in rows],
                 "the wrong decisions of the cells are " + ", ".join(
                     f"{n}{' and those of ' + str(m) + ' digits more' if m else ''} (part {a} {b})"
                     for (a, b), (n, m) in events.items()))
    state["chain rows"] = {(m[0], m[1]): m for m in mine}
    state["events"] = events
    state["G1"].append(bad_files + sum(m[-1] + m[-2] for m in mine))


# ---- G: energy.csv -------------------------------------------------------------------------------

def window_answers(run, c, k, simulation, text):
    """Cycles of a window and the mismatches of its lines; whether its vectors are of the kind of its name."""
    name, _ = windows_of(c)[k]
    p = PARTS[c.part]
    if c.kind == "decoders":
        lanes, width, _ = lanes_and_widths((c.part, c.code))
        y = digit_outputs(run, f"rtl/{c.slug}_{k}.hex", c.part, c.code, lanes, width)
        bad = front_mismatches(text, y, c.the_code, lanes)
        wrong = int((c.the_code.named[y % c.the_code.ab] != 0).sum())
        return bad[2][0] if bad[2] else -1, sum(bad[:2]), (wrong == 0) == (k == 0) and len(y) == FRONT_PRODUCTS[c.part], wrong
    if c.kind == "reduction":
        v = C.words(run, run.path(f"rtl/{c.slug}_{k}.hex"))
        got = [int(line.split()[1]) for line in text.split("\n") if line[:2] == "R "]
        cycles = [int(line.split()[1]) for line in text.split("\n") if line[:2] == "W "]
        right = len(v) == WINDOW_PRODUCTS * p.rows and not (v % c.the_code.ab).any()
        bad = len(v) if len(got) != len(v) else int((np.array(got) != reduced(v, c.the_code)).sum())
        return cycles[0] if cycles else -1, bad, right, 0
    y, x, f = (C.words(run, run.path(f"rtl/{c.slug}_{k}_{v}.hex")).reshape(-1, w) for v, w in (("y", p.rows), ("x", 4), ("f", 3)))
    model, kind = four_references((y @ p.H.T - p.rows * x) % Q, p, 7, f)
    got, strange, found = verdict_lines(text, "C")
    whole = len(got) in (WINDOW_PRODUCTS, WINDOW_PRODUCTS + 1) and len(y) == WINDOW_PRODUCTS + 2
    bad = int((got[:, :6] != model[:len(got)]).any(axis=1).sum()) if whole else len(y)
    return C.first(found["W"]), bad + strange, (kind == k).all(), 0


GROUPS = ["power_mW", "sequential_mW", "combinational_mW", "clock_mW"]


def check_energy(report, run, facts, state):
    report.say("G. energy.csv")
    rows = table(run, run.path("energy.csv"))
    places = [(c, k, s) for c in CIRCUITS.values() for k in range(len(windows_of(c))) for s in SIMULATIONS]
    counts = {"decoders": FRONT_PRODUCTS, "reduction": {"A": WINDOW_PRODUCTS, "B": WINDOW_PRODUCTS},
              "decision": {"A": WINDOW_PRODUCTS, "B": WINDOW_PRODUCTS}}
    power_mine, power_theirs, frame, energies, theirs, kinds, wrong_in = [], [], [], [], [], [], {}
    by = {(r["design"], r["window"], r["simulation"]): r for r in rows}
    for c, k, simulation in places:
        name, period = windows_of(c)[k]
        r = by.get((c.name, name, simulation), {})
        text = run.text(run.path(f"rtl/{window_name(c, k, simulation)}.txt"))
        cycles, bad, right, wrong = window_answers(run, c, k, simulation, text)
        count = counts[c.kind][c.part]
        frame.append([[c.name, simulation, name, str(period), str(count), str(count * period), str(bad)],
                      [r.get(v) for v in ("design", "simulation", "window", "period_cycles", "count", "cycles", "mismatches")]])
        kinds.append(right and cycles == count * period)
        if c.kind == "decoders":
            wrong_in[c.slug, k] = wrong
        state["G1"].append(bad)
        power_ = C.power_of(run.text(report_of(c, k, simulation)))
        clock = state["clock mW"][c.slug]
        power_mine.append([*power_, clock])
        power_theirs.append([number(r.get(g)) for g in GROUPS + ["clock_pin_net_mW"]])
        total = C.energy_of(power_[0], clock, count * period)
        energies.append([total, number(r.get("energy_nJ")) / count])
        theirs.append([number(r.get("energy_nJ")), number(r.get("energy_each_nJ"))])
        state["energy"][c.slug, k, simulation] = number(r.get("energy_each_nJ"))
    state["wrong in the windows"] = {(c.part, c.code): max(wrong_in[c.slug, k] for k in range(3)) / FRONT_PRODUCTS[c.part]
                                     for c in CIRCUITS.values() if c.kind == "decoders"}
    report.equal("energy.csv: 44 windows in two simulations, their period, products and cycles; mismatches from the lines",
                 [f[0] for f in frame], [f[1] for f in frame] if len(rows) == len(places) else [])
    report.count("the vectors of every window are of the kind of its name", len(kinds), kinds.count(False),
                 "wrong digit outputs in the windows of the decoders: " + ", ".join(
                     f"{c.code} part {c.part} " + "/".join(str(wrong_in[c.slug, k]) for k in range(3)) for c in CIRCUITS.values()
                     if c.kind == "decoders"))
    report.close("energy.csv: total, sequential, combinational and clock power of the reports, the clock net from the input pin "
                 "(mW)", power_mine, power_theirs, 0.5e-6 + 1e-9)
    report.close("energy.csv: energy = (power + clock net) x cycles x 10 ns, and a product's share of it (nJ)", energies, theirs,
                 [0.5e-4 + 1e-9, 0.6e-5 + 1e-9])
    lines_, power_mine, power_theirs, energies, theirs, limits = [], [], [], [], [], []
    for slug, k, simulation in facts["windows"]:
        c, own = CIRCUITS[slug], f"sim/window_{window_name(CIRCUITS[slug], k, simulation)}"
        text = mine_text(run, f"{own}/out.txt")
        if not text or C.result_lines(text) != C.result_lines(run.text(run.path(f"rtl/{window_name(c, k, simulation)}.txt"))):
            lines_.append(own)
        r = by.get((c.name, windows_of(c)[k][0], simulation), {})
        power_mine.append(C.power_of(mine_text(run, f"{own}/power.txt")))
        power_theirs.append([number(r.get(g)) for g in GROUPS])
        count = counts[c.kind][c.part]
        energies.append(C.energy_of(power_mine[-1][0], state["clock mW"][slug], count * windows_of(c)[k][1]) / count)
        theirs.append(number(r.get("energy_each_nJ")))
        limits.append(0.51e-4 / count + 0.6e-5)                            # the table has a share of a rounded energy
    report.count("my simulations of windows, with my delays: the lines that the run kept", len(facts["windows"]), len(lines_),
                 ", ".join(lines_[:3]))
    report.close("my power of these windows against energy.csv (mW)", power_mine, power_theirs, 0.5e-6 + 1e-9)
    report.close("my energy of these windows against energy.csv (nJ)", energies, theirs, limits,
                 f"{len(energies)} windows, from the netlists on")
    differ = 0
    for c, k, simulation in places:
        script = C.script_lines(run.text(power_script(c, k, simulation)))
        head = C.sta_head(C.TYPICAL, c.netlist, c.top, CLOCK_NS)
        differ += int(script[:len(head)] != head or script[-1] != "report_power -digits 6"
                      or not script[-2].startswith(f"read_vcd -scope {Path(c.bench).stem}/DUT ")
                      or not script[-2].endswith(f"/{window_name(c, k, simulation)}.vcd"))
    report.count("the power scripts: library, netlist, clock of 10 ns, the activity of their window", len(places), differ)


# ---- H: totals.csv and break_even.csv ------------------------------------------------------------

def one_of(rows, value, **where):
    found = [number(r[value]) for r in rows if all(r[c] == v for c, v in where.items())]
    if len(found) != 1:
        raise AssertionError(f"{len(found)} rows with {where}")
    return found[0]


def verdict_energies(run, state, part, scheme, simulation):
    """The energy of every kind of verdict (the order of KINDS) of a scheme. The circuits of the schemes without a code
    have the windows of their own experiments; a rejection takes the window with three wrong outputs in part A and that
    with eight in part B (E26.2 adds them up so), and without a code no output has a flag."""
    e26_1, e26_2, e27_2 = (table(run, f"{RUNS[r]}/energy.csv") for r in ("E26_1_RUN", "E26_2_RUN", "E27_2_RUN"))
    if scheme == PRICED[0]:
        if part == "A":
            v = [one_of(e26_1, "energy_per_transform_nJ", design="checker3", simulation=simulation, inputs="edge",
                        input_delay_ns={ZERO: "1.0", CELL: "0.35"}[simulation], window=f"{w}, slow")
                 for w in ("no error", "one wrong coefficient", "three wrong coefficients, values in A")]
        else:
            v = [one_of(e26_2, "energy_each_nJ", design="checker3, 16 points", simulation=simulation, window=w)
                 for w in ("no error", "one wrong coefficient", "eight wrong coefficients, values in A")]
        return [v[0], v[1], np.nan, np.nan, v[2], *[np.nan] * 5]
    if scheme == PRICED[1]:
        design = f"checker4 without half-turn pairs, {PARTS[part].rows} points"
        names = ["no error", "one wrong coefficient", "two wrong coefficients, values in A", "equal values half a turn apart",
                 ("three" if part == "A" else "eight") + " wrong coefficients, values in A"]
        return [one_of(e27_2, "energy_each_nJ", design=design, simulation=simulation, window=w + (", slow" if part == "A" else ""))
                for w in names] + [np.nan] * 5
    return [state["energy"][f"decision_part_{part}", k, simulation] for k in range(10)]


def blocks_beside(run, part, simulation):
    """The energies beside the array and the check: the reduction of a product without a code, a buffer with no, one and
    two repairs, a recomputation, and what its unit takes per cycle while it waits."""
    if part == "A":
        rows = table(run, f"{RUNS['E26_1_RUN']}/energy.csv")
        at = dict(simulation=simulation, inputs="edge", input_delay_ns={ZERO: "1.0", CELL: "0.35"}[simulation])
        get = lambda design, window: one_of(rows, "energy_per_transform_nJ", design=design, window=window, **at)
        return (get("reduce", "array outputs at the cadence of the array"),
                [get("buffer", f"{w} per transform") for w in ("0 repairs", "1 repair", "2 repairs")],
                get("ntt", "transforms back to back"), 0.0)
    rows = table(run, f"{RUNS['E26_2_RUN']}/energy.csv")
    get = lambda design, window: one_of(rows, "energy_each_nJ", design=design, window=window, simulation=simulation)
    one, slow = (get("recomputation, 16 points", w) for w in ("one after the other", "one every 275 cycles"))
    return (get("reduction of a stage output", "outputs of a stage"),
            [get("buffer, 16 words", f"{w}, 275 cycles") for w in ("0 repairs", "1 repair", "2 repairs")], one,
            (slow - one) / (275 - 69))


SHORT = {PRICED[0]: "three", PRICED[1]: "four", PRICED[2]: "AN", PRICED[3]: "ABN"}


def cost_of(run, state, part, scheme, counts, simulation):
    """Energy of a transform: array, decoders, reduction, check, buffers, recomputation; and the rejected share. One buffer
    of 256 words holds the outputs in part A; in part B there are 64 of 16 words, for the outputs and the inputs of
    the 32 sub-transforms, and the unit of the recomputation waits for the rest of 32 x 275 cycles."""
    subs, name = SUBS[part], SHORT[scheme]
    arrays = {"A": ["plain, part A", "A = 27, part A", "A = 23, B = 5, part A"],
              "B": ["plain, part B", "A = 67, part B", "A = 79, B = 3, part B"]}[part]
    reduction, buffer, again, waiting = state["beside"][part, simulation]
    share = np.array(counts, dtype=float) / sum(counts)
    coded = name in ("AN", "ABN")
    array = number(state["array rows"][arrays[("AN", "ABN").index(name) + 1 if coded else 0]]["energy_nJ"]) * subs
    decoders = 0.0
    if coded:
        decoders = subs * max(state["energy"][f"decoders_{name}_part_{part}", k, simulation] for k in range(3))
        reduction = state["energy"][f"reduction_{name}_part_{part}", 0, simulation]
    each = np.where(share > 0, state["verdict energies"][part, scheme, simulation], 0.0)
    rejected = share[[3, 4, 6, 8, 9]].sum()
    held = (64 if part == "B" else 1) * buffer[0] + subs * (share[[1, 5]].sum() * (buffer[1] - buffer[0])
                                                          + share[[2, 7]].sum() * (buffer[2] - buffer[0]))
    recomputed = subs * rejected * again + waiting * (subs * 275 - subs * rejected * 69)
    return [array, decoders, subs * reduction, subs * float((share * each).sum()), held, recomputed], rejected


PARTS_OF_COST = ["array_nJ", "decoders_nJ", "reduction_nJ", "check_nJ", "buffers_nJ", "recomputation_nJ"]


def half_unit(text):
    """Half a unit of the last digit that a number is printed with."""
    found = re.fullmatch(r"-?\d+(?:\.(\d+))?(?:e([-+]?\d+))?", text or "")
    return (0.5 + 1e-6) * 10.0 ** (int(found[2] or 0) - len(found[1] or "")) + 1e-12 if found else 0.0


def check_totals(report, run, state):
    report.say("H. totals.csv and break_even.csv")
    state["beside"] = {(part, s): blocks_beside(run, part, s) for part in PARTS for s in SIMULATIONS}
    state["verdict energies"] = {(part, scheme, s): verdict_energies(run, state, part, scheme, s) for part in PARTS
                                 for scheme in PRICED for s in SIMULATIONS}
    rows = table(run, run.path("totals.csv"))
    heads, mine, theirs, cost = [], [], [], {}
    for part, case in CASES:
        for j in range(5):
            head = head_of(part, case, j)
            for scheme in PRICED:
                counts = state["kinds"][(*head, scheme)]
                both = [cost_of(run, state, part, scheme, counts, s) for s in SIMULATIONS]
                cost[(*head, scheme)] = both
                heads.append([*head, scheme])
                mine.append([both[0][1]] + [v for parts, _ in both for v in (*parts, sum(parts))])
    columns = ["recomputed_share"] + [c + e * (c != "array_nJ") for e in ("", "_cell_delays") for c in (*PARTS_OF_COST, "total_nJ")]
    report.equal("totals.csv: the 35 cases, four schemes each", heads,
                 [[r["part"], r["device"], r["calibration"], r["time"], r["scheme"]] for r in rows])
    theirs = [[number(r[c]) for c in columns] for r in rows]
    limits = [[half_unit(r[c]) for c in columns] for r in rows]
    state["totals same"] = 0 == report.close(
                                             "totals.csv: share of the rejected, array, decoders, reduction, check, buffers, "
                                             "recomputation and their sum, zero delay and cell delays (nJ), to the last digit",
                                             mine, theirs, limits)
    a, b, limits, blank = [], [], [], 0
    rows = table(run, run.path("break_even.csv"))
    k = 0
    state["break even"] = {}
    for part, case in CASES:
        for j in range(5):
            head = head_of(part, case, j)
            for scheme in PRICED[2:]:
                for against in PRICED[:2]:
                    r = rows[k] if k < len(rows) else {}
                    k += 1
                    code, plain = cost[(*head, scheme)], cost[(*head, against)]
                    v = []
                    for s in (0, 1):
                        saved_ = SUBS[part] * (plain[s][1] - code[s][1])
                        extra = sum(code[s][0][:5]) - sum(plain[s][0][:5])
                        v.append(extra / saved_ if saved_ > 0 else np.nan)
                    state["break even"][(*head, scheme, against)] = v
                    given = [r.get("recomputation_of_nJ"), r.get("recomputation_of_nJ_cell_delays")]
                    if [*head, scheme, against] != [r.get(c) for c in ("part", "device", "calibration", "time", "scheme",
                                                                       "against")]:
                        given = ["?", "?"]
                    if np.isnan(v[0]):
                        blank += int(given != ["", ""])
                    else:
                        a.append(v)
                        b.append([number(g) for g in given])
                        limits.append([half_unit(g) for g in given])
    report.close("break_even.csv: what the code in front costs more, over the recomputations that it saves (nJ), to the last digit",
                 a, b, limits, f"{len(a)} pairs of schemes")
    report.count("break_even.csv: no number where the code saves no recomputation, and no other row", len(rows) - len(a),
                 blank + abs(len(rows) - k), may_be_empty=True)
    state["cost"] = cost
    what_the_supply_changes(report, state)


def what_the_supply_changes(report, state):
    """The sums with every circuit outside the array at 1.3 V, (1.3 / 1.8)^2 of its energy, and the array as it is: how far
    the code is above the references then, with zero delay and with the delays of the cells, and from which energy of a
    recomputation on it would pay with zero delay."""
    f, gaps, even = (1.3 / 1.8) ** 2, {}, {}
    for key, both in state["cost"].items():
        *head, scheme = key
        if scheme in PRICED[2:]:
            for against in PRICED[:2]:
                other = state["cost"][(*head, against)]
                gaps[(*head, scheme, against)] = []
                for (a, share), (b, more) in zip(both, other):
                    now, low = sum(a) - sum(b), a[0] - b[0] + f * (sum(a[1:]) - sum(b[1:]))
                    gaps[(*head, scheme, against)].append((now, low))
                (a, share), (b, more) = both[0], other[0]
                if more > share:
                    even[(*head, scheme, against)] = (a[0] - b[0]
                                                      + f * (sum(a[1:5]) - sum(b[1:5]))) / (SUBS[head[0]] * (more - share))
    state["at 1.3 V"], state["break even at 1.3 V"] = gaps, even
    grows = [k for k, v in gaps.items() if v[0][1] > v[0][0]]
    report.say(f"    with every circuit outside the array at 1.3 V the code stays the dearer in "
               f"{sum(low > 0 for v in gaps.values() for _, low in v)} of {2 * len(gaps)} comparisons; with zero delay its "
               f"distance grows in {len(grows)} and shrinks in {len(gaps) - len(grows)}: part A " + ", ".join(
                   f"{k[3]} t0 {SHORT[k[4]]} against {SHORT[k[5]]} {v[0][0]:.1f} to {v[0][1]:.1f} nJ" for k, v in gaps.items()
                   if k[0] == "A" and SHORT[k[4]] == "AN"))


# ---- I: log and gates ----------------------------------------------------------------------------

GATES = ["G1", "G2", "G3", "G4", "R0", "R1", "R2"]


def same_numbers(a, b):
    """Two rows of a table that print the same numbers in another number of digits."""
    def near(x, y):
        try:
            return abs(float(x) - float(y)) <= 1e-5 * max(abs(float(x)), 1e-30) or float(x) == float(y)
        except ValueError:
            return x == y
    return len(a) == len(b) and all(near(x, y) for x, y in zip(a, b))


def check_log(report, run, stored, state):
    report.say("I. log and gates")
    lines_ = [re.sub(r"^\[[^\]]*\] ?", "", line) for line in run.text(log_name(run)).split("\n")]
    bad, seen = [], 0
    for name in TABLES:
        rows = [[re.sub(r"\s+", " ", v) for v in r.values() if v.strip()] for r in table(run, run.path(f"{name}.csv"))]
        at = [k for k, line in enumerate(lines_) if line.strip() == name]
        shown = [re.split(r"  +", line.strip()) for line in lines_[at[-1] + 2:at[-1] + 2 + len(rows)]] if at else []
        seen += sum(map(len, rows))
        same = len(shown) == len(rows) and all(a == b or same_numbers(a, b) for a, b in zip(shown, rows))
        bad += [] if same else [name]
    report.count("log: the ten tables as in their files", seen, len(bad), ", ".join(bad))
    report.equal("log: ends with done", ["done"], [line for line in lines_ if line.strip()][-1:])
    p = PARTS["A"]
    longest = max(int(r["cycles_max"]) for r in table(run, run.path("decisions.csv")) if r["design"] == "decision, part A"
                  and r["simulation"] == RTL)
    state["longest"] = 1 + p.rows + longest, min(PERIODS["A", "AN"], PERIODS["A", "ABN"])
    mine_longest = state["cycles", "A"][KINDS[2]][1] if ("cycles", "A") in state else 0
    report.count("G4: in part A the longest verdict comes before the outputs of the next product", 1,
                 int(state["longest"][0] > state["longest"][1] or 1 + p.rows + mine_longest > state["longest"][1]),
                 f"begin, 256 outputs and {longest} cycles, against {state['longest'][1]}")
    logged = {name: value == "PASS" for line in lines_ for name, value in re.findall(r"^([GR]\d_\w+): (PASS|FAIL)$", line)}
    gates = stored["gates"]
    mine = {"G1": not any(state["G1"]), "G2": state["G2"], "G3": state["G3"],
            "G4": state["G4 lanes"] and state["longest"][0] <= state["longest"][1], "R0": state["R0"], "R1": state["R1"],
            "R2": state["R2"]}
    report.count("G1: no mismatch in the lines of the run nor in my own simulations", len(state["G1"]),
                 sum(v != 0 for v in state["G1"]))
    for short in GATES:
        name = next((v for v in gates if v.startswith(f"{short}_")), short)
        report.equal(f"{name}: this check, the log and config.json", [True] * 3,
                     [bool(mine[short]), logged.get(name), gates.get(name)])
    report.equal("log and config.json: these seven gates and no other", sorted(GATES),
                 sorted({name.split("_")[0] for name in [*gates, *logged]}))
    return mine


# ---- J: Record (R4) ------------------------------------------------------------------------------

FIGURE = r"(\d[\d ]*(?:\.\d+)?)"                 # a number, its thousands apart
PAIR = r"([\d.]+) / ([\d.]+)"
# numbers of names, not of results
NAMES = re.compile(r"`[^`]*`|\b[AB] = \d+|[Rr]ules? [57](?: or rule [57])?|\bmod \d+|\bbelow 0\b|\bnot 0\b|1 slice")


def named(text):
    """The pattern of a cell of the Record with every number of it in a group, and these numbers."""
    parts = re.split(r"(\d+)", text)
    return "".join(f"({part})" if part.isdigit() else re.escape(part) for part in parts), [q for q in parts if q.isdigit()]


class Claims:
    """Items on a text of the protocol: each pattern takes numbers of it, which must be mine as the text rounds them; I
    keep the places of the numbers that an item has taken. A sentence may stand in one of two wordings."""

    def __init__(self, report, run, text, place="Record"):
        self.report, self.run, self.text, self.place, self.taken = report, run, text, place, []

    def numbers(self, label, pattern, mine):
        found = re.search(pattern, self.text)
        if not found:
            self.report.count(f"{self.place}: {label}", max(len(mine), 1), max(len(mine), 1), "not found")
            return
        printed = found.groups()
        self.taken += [found.span(g) for g in range(1, len(printed) + 1)]
        wrong = [f"{a} for {b}" for a, b in zip(printed, mine) if not C.agrees(a, b)]
        self.report.count(f"{self.place}: {label}", max(len(mine), 1), len(wrong) + abs(len(printed) - len(mine)),
                          "; ".join(wrong[:4]))

    def sentence(self, label, phrase, holds, detail=""):
        present = phrase in self.text
        self.report.count(f"{self.place}: {label}", 1, int(not (present and holds)), detail if present else "not found")

    def row(self, label, first, cells, mine):
        """A row of a table: its first cell, the patterns of the others, my values."""
        head, inside = named(first)
        self.numbers(label, r"\| " + head + r" \| " + r" \| ".join(cells) + r" \|", [*inside, *mine])

    def either(self, label, pattern, mine, old, old_holds, new_holds=True):
        """The wording that I ask for, with its numbers; or the old one, which holds or not."""
        if re.search(pattern, self.text):
            if new_holds:
                self.numbers(label, pattern, mine)
            else:
                self.report.count(f"{self.place}: {label}", 1, 1, "the new wording does not hold either")
            return
        at = self.text.find(old)
        if at >= 0:
            self.taken.append((at, at + len(old)))
        self.report.count(f"{self.place}: {label}", 1, int(at < 0 or not old_holds),
                          "" if at >= 0 and old_holds else ("the wording does not hold: " + old[:70] if at >= 0 else "not found"))


def check_record(report, run, gates, state):
    report.say("J. Record")
    text = run.text(PROTOCOL)
    record = text.split("## Record", 1)[1] if "## Record" in text else ""
    if f"`{run.name}`" not in record:
        report.count("Record: not written for this run yet, not checked", 0, 0, may_be_empty=True)
        return
    own = re.search(r"^- \*\*R3\*\* and \*\*R4\*\* .*$", record, re.M)        # the line on this check is written after it
    body = record if not own else record[:own.start()] + " " * len(own[0]) + record[own.end():]
    r = Claims(report, run, body)
    times = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d):(\d\d):\d\d [A-Z]+\]", run.text(log_name(run)), re.M)
    r.numbers("the run, the first and the last line of its log, the gates",
              r"Run `([^`]+)` \((\d\d):(\d\d) to (\d\d):(\d\d) JST\).*? G1 to G4 and R0 to R2 (PASS|FAIL)\.",
              [run.name, *map(int, times[0]), *map(int, times[-1]), "PASS" if all(gates.values()) else "FAIL"])
    record_arrays(r, state)
    record_circuits(r, state)
    record_energy(r, state)
    record_part_a(r, state)
    record_part_b(r, state)
    record_limits(r, state)
    if own and "RESULT_OF_THE_CHECK" not in own[0]:
        says = re.search(r"`independent_check\.txt`\): PASS on every item", own[0])
        report.equal("Record: the line on R3 and R4 says what this check finds", [not report.failed], [bool(says)],
                     f"{len(report.failed)} items before this one fail")
    plain = NAMES.sub(lambda m: " " * len(m[0]), body)
    numbers = list(C.NUMBER.finditer(plain))
    left = [plain[max(0, m.start() - 24):m.end() + 12].replace("\n", " ") for m in numbers
            if not any(a <= m.start() and m.end() <= b for a, b in r.taken)]
    report.count("Record: every number is checked by an item", len(numbers), len(left), "; ".join(left[:8]))


def check_definitions(report, run, state):
    """What the protocol says outside its Record about the arrays, the circuits, the vectors and the sums."""
    r = Claims(report, run, run.text(PROTOCOL).split("## Record", 1)[0], "definitions")
    a, b, cells = PARTS["A"], PARTS["B"], state["array rows"]
    ups = [int(np.ceil(8 / v)) for v in (a.plain, a.codes[0].slices, b.codes[-1].slices)]
    r.numbers("the shift-adds over the digits",
              r"the ceiling of 8 over the slices, (\d) for (\d) slices and (\d) for (\d) and more",
              [ups[0], a.plain, ups[1] if ups[1] == ups[2] else "?", a.codes[0].slices])
    c = [*a.codes, *b.codes]
    r.numbers("the codes and the arrays", r"found best: A = (\d+), and A = (\d+) with B = (\d), on the array of (\d+) rows of "
                                          r"(\d)-bit cells \(part A\); A = (\d+), and A = (\d+) with B = (\d), on arrays of "
                                          r"(\d+) rows of (\d)-bit cells",
              [c[0].a, c[1].a, c[1].b, a.rows, a.c, c[2].a, c[3].a, c[3].b, b.rows, b.c])
    r.numbers("the inputs of NeuroSim, the sub-transforms",
              r"the same (\d) inputs\), one copy of the matrix; .*? A transform of part B takes (\d+) sub-transforms",
              [8, SUBS["B"]])
    r.numbers("the cycles of NeuroSim's time, the windows of the decoders",
              r"in NeuroSim at (\d+) ns per cycle, rounded down .*? products at (\d+) and at (\d+) t0 \(part A\)",
              [CLOCK_NS, *(TAUS[k] for _, k in FRONT_WINDOWS["A"][1:])])
    r.numbers("the products", r"part A: (\d+) instances, (\d+) inputs, five times; part B: (\d+) instances, (\d+) inputs, three "
                              r"devices, two calibrations, five times", [INSTANCES, BATCH["A"], INSTANCES, BATCH["B"]])
    r.numbers("digit outputs of a product", r"Part A has (\d+) digit outputs per product and (four) lanes, part B (\d+) per "
                                            r"sub-transform and (one) lane",
              [DIGITS * a.rows, "four" if state["lanes", "A", "AN"] == 4 else "?", DIGITS * b.rows,
                              "one" if state["lanes", "B", "AN"] == 1 else "?"])
    products = [state["products", part] for part in PARTS]
    inversion = {v[7][0] - v[8][0] - 2 for v in products}
    report.say(f"    products of the decision, counted in its RTL: one flag {products[0][5]}, rejected {products[0][6]}; two "
               f"flags {products[0][7]}, rejected {products[0][8]}")
    three = all(v[5] == v[6] == [3] for v in products)
    five = all(v[8] == [5] and len(v[7]) == 1 for v in products) and inversion == {24}               # an inverse: 24 (E26.2)
    r.numbers("the products of the decision with flags",
              r"One flagged output takes (three) products; two take (five) products for the test and, where it holds, (one) "
              r"inversion and (two) more products for the values",
              ["three" if three else "?", *(("five", "one", "two") if five else "???")])
    r.numbers("the cycles between two products",
              r"\(part A (\d+) and (\d+), part B (\d+)[^)]*\); in part B two outputs to repair take longer, and that window has "
              r"(\d+) cycles", [*list(PERIODS.values())[:2], PERIODS["B", "AN"] if PERIODS["B", "AN"] == PERIODS[
                  "B", "ABN"] else "?", LONG])
    r.numbers("the products of a window", r"A window holds (\d) products \(part A\) or (\d) sub-transforms \(part B\) for the "
                                          r"decoders, (\d) for the reduction, and (\d) in steady state for the decision",
              [FRONT_PRODUCTS["A"], FRONT_PRODUCTS["B"], WINDOW_PRODUCTS,
                                                                        WINDOW_PRODUCTS])
    sums = state["events per product"]
    chain = {part: state["chain rows"][part, "AN"][3] for part in PARTS}
    r.numbers("the arrays of the circuits in a row",
              r"part A: (\d+) at (\d+) t0, the most; part B: (\d+) of `pcmlike` with the levels per line after one year, (\d+) "
              r"per sub-transform[^,]*, where `hermes1` calibrated on the population has up to (\d+)",
              [chain["A"], 160 if sums["A most"][0] == "160" else "?", chain["B"], sums["B chain"], sums["B most"][1]
               if sums["B most"][
                  0] == "hermes1, two-point, population" else np.nan])
    beside = {s: state["beside"]["B", s] for s in SIMULATIONS}
    adds = [beside[s][2] - 69 * beside[s][3] for s in SIMULATIONS]
    waits = [beside[s][3] / CLOCK_NS * 1e6 for s in SIMULATIONS]
    r.numbers("the unit of the recomputation",
              rf"the unit waits (\d+) cycles a sub-transform at the power of E26\.2 \(([\d.]+) / ([\d.]+) uW: the difference of "
              rf"its two windows over the (\d+) cycles between them\), and a recomputation adds {PAIR} nJ \({PAIR} less the "
              rf"waiting during its (\d+) cycles\)",
              [275, *waits, 275 - 69, *adds, *(beside[s][2] for s in SIMULATIONS), 69])
    r.numbers("the delay of the inputs of the windows of E26.1",
              r"with the inputs at the clock edge \(([\d.]+) ns after it with the delays of the cells\)", [0.35])
    r.numbers("the array of part B in the totals", r"The array of part B is (\d+) times `energy_nJ` as `arrays\.csv` prints it",
              [SUBS["B"] if all(abs(SUBS["B"] * number(cells["plain, part B"]["energy_nJ"]) - v[0][0][0]) < 1e-9
                                for k, v in state["cost"].items() if k[0] == "B" and k[4] in PRICED[:2]) else np.nan])
    r.sentence("the windows of a rejection of the references alone",
               "A rejection of the references alone takes the window of three wrong coefficients with values in A (part A) or of "
               "eight (part B)", state["totals same"])
    r.sentence("the ten windows of the decision and the ten verdicts",
               "behind a code the ten windows of the decision stand for the ten verdicts of `verdicts.csv`, in their order",
               state["totals same"] and len(DECISION_WINDOWS) == len(KINDS) == 10)
    r.sentence("the pairs half a turn apart that verdicts.csv counts",
               "`a pair half a turn apart rejected` counts every product without a flag with s1 = s3 = 0 and s0 or s2 not 0",
               state["verdicts same"])
    before = [state["beside"]["A", ZERO][0], *(state["energy"][f"reduction_{code}_part_A", 0, ZERO] for code in ("AN", "ABN"))]
    r.numbers("the reduction that E30 left out",
              r"It also left out the reduction of the outputs for every scheme \(([\d.]+) nJ here, ([\d.]+) and ([\d.]+) nJ "
              r"behind a code\)", before)
    r.numbers("the buffers", r"Buffers: (one) of (\d+) words in part A; in part B (two) of (\d+) words",
              ["one", a.rows, "two", b.rows])
    r.numbers("known before the run: the arrays over the plain ones, there with two inputs",
              r"([\d.]+) and ([\d.]+) times the plain array in part A, ([\d.]+) and ([\d.]+) times in part B, against ([\d.]+), "
              r"([\d.]+), ([\d.]+) and ([\d.]+) times the conversions",
              [number(cells[n][c]) for c in ("over_plain", "conversions_over_plain") for n, _, k in ARRAYS if k])


def record_arrays(r, state):
    rows, arrays = state["array rows"], state["array"]
    for name, _, _ in ARRAYS:
        v, row = arrays[name], rows[name]
        r.row(f"arrays, {name}", name, [r"(\d+)", FIGURE, r"([\d.]+) \(([\d.]+), ([\d.]+)\)", *[r"([\d.]+)"] * 6],
              [row["slices"], int(row["conversions"]), v["energy_nJ"], v["energy_min_nJ"], v["energy_max_nJ"],
               v["energy_per_transform_nJ"], number(row["over_plain"]), number(row["conversions_over_plain"]),
               v["energy_with_the_quotient_nJ"], v["leakage_over_a_product_nJ"], v["used_subarrays_area_mm2"]])
    r.numbers("a transform of part B takes 32 sub-transforms", r"a sub-transform, (\d+) of them make a transform", [SUBS["B"]])
    r.numbers("the range is that of 8 inputs", r"\(smallest, largest of (\d) inputs\)", [8])
    names = [n for n, _, k in ARRAYS if k]
    of = lambda n, c: arrays[n][c]
    plain = {part: f"plain, part {part}" for part in PARTS}
    ratio = lambda n, column: number(rows[n][column])
    more = [100 * (ratio(n, "over_plain") / ratio(n, "conversions_over_plain") - 1) for n in names]
    adds = [of(n, "accumulation_energy_nJ") / of(plain[n[-1]], "accumulation_energy_nJ") for n in names]
    shares = [of(plain[part], "accumulation_energy_nJ") / of(plain[part], "energy_nJ") for part in PARTS]
    r.numbers("more than its conversions; the shifts and additions of part B",
              r"by ([\d.]+) and ([\d.]+) % in part A and by (\d+) and (\d+) % in part B, where the shifts and additions behind "
              r"the converters take a larger share: for ([\d.]+) and ([\d.]+) times the conversions they take ([\d.]+) and "
              r"([\d.]+) times the energy",
              [*more, *(ratio(n, "conversions_over_plain") for n in names[2:]),
               *(adds[2:] if shares[1] > shares[0] else [np.nan] * 2)])
    slices = [PARTS["A"].plain, *(c.slices for c in PARTS["A"].codes)]
    ups = [int(np.ceil(8 / n)) for n in slices]
    r.numbers("the shift-adds over the digits and the accumulation of part A",
              r"It counts (two) shift-adds over the digits per read for the (\d) slices of the plain array and (one) for (\d) "
              r"and (\d+), so the accumulation of the codes grows less than their slices \(([\d.]+) and ([\d.]+) times\)",
              ["two" if ups[0] == 2 else "?", slices[0], "one" if ups[1:] == [1, 1] else "?", *slices[1:],
               *(a if a < n / slices[0] else np.nan for a, n in zip(adds, slices[1:]))])
    wires = [of(n, "of_that_interconnect_nJ") for n in (plain["A"], *names[:2])]
    tiles = [int(of(n, "tiles")) for n in (plain["A"], *names[:2])]
    r.numbers("the tiles and the interconnect of part A",
              r"and (\d) or (\d+) subarrays take (two) tiles where (\d) take (one), so the interconnect grows from ([\d.]+) nJ "
              r"to ([\d.]+) and ([\d.]+) nJ, ([\d.]+) and ([\d.]+) nJ more than in proportion",
              [*slices[1:], "two" if tiles[1:] == [2, 2] else "?", slices[0], "one" if tiles[0] == 1 else "?", *wires,
               *(w - wires[0] * n / slices[0] for w, n in zip(wires[1:], slices[1:]))])
    r.sentence("the first step favours the codes, the second the plain array",
               "The first step favours the codes, the second the plain array",
               ups == [2, 1, 1] and all(w > wires[0] * n / slices[0] for w, n in zip(wires[1:], slices[1:])))
    q = "energy_with_the_quotient_nJ"
    gaps = [SUBS[n[-1]] * ((of(n, q) - of(plain[n[-1]], q)) - (of(n, "energy_nJ") - of(plain[n[-1]], "energy_nJ"))) for n in names]
    state["quotient gaps"] = dict(zip([("A", "AN"), ("A", "ABN"), ("B", "AN"), ("B", "ABN")], gaps))
    # every total with the arrays that have the quotient itself
    turned, cheapest = 0, True
    for *head, scheme in state["cost"]:
        if scheme in PRICED[2:]:
            for i in (0, 1):
                gap = state["quotient gaps"][head[0], SHORT[scheme]]
                turned += sum(total_of(state, head, scheme)[i] + gap < total_of(state, head, other)[i] for other in PRICED[:2])
    for part, case in CASES[1:]:
        for j in range(5):
            v = [total_of(state, head_of(part, case, j), scheme) for scheme in PRICED]
            add = [0, 0, state["quotient gaps"]["B", "AN"], state["quotient gaps"]["B", "ABN"]]
            cheapest &= all(min(range(4), key=lambda k: v[k][i] + add[k]) == 0 for i in (0, 1))
    r.numbers("the additional slices with the quotient",
              r"the additional slices of the codes would cost ([\d.]+) and ([\d.]+) nJ more in part A and ([\d.]+) and ([\d.]+) "
              r"nJ less per transform in part B; (no) code would then take less than the references alone in any case below, and "
              r"three references would stay the cheapest scheme of part B",
              [*gaps[:2], *(-g for g in gaps[2:]), "no" if turned == 0 and cheapest else "?"])
    step = {"AN": wires[1] - wires[0] * slices[1] / slices[0], "ABN": wires[2] - wires[0] * slices[2] / slices[0]}
    state["tile step"] = step
    away = {(j, SHORT[s], SHORT[q], i): total_of(state, head_of("A", None, j), s)[i]
            - total_of(state, head_of("A", None, j), q)[i] - step[SHORT[s]]
            for j in range(5) for s in PRICED[2:] for q in PRICED[:2] for i in (0, 1)}
    both = {k: v + state["quotient gaps"]["A", k[1]] for k, v in away.items()}
    turn = [sorted(k for k, v in x.items() if v < 0) for x in (away, both)]
    right = turn == [[(3, "AN", "four", 0), (3, "AN", "four", 1), (4, "AN", "four", 1)], [(3, "AN", "four", 1)]]
    r.numbers("the interconnect in proportion to the subarrays, alone and with the quotient",
              r"With the interconnect in proportion to the subarrays instead, AN would take less than four references at (\d+) "
              r"t0 \(by ([\d.]+) / ([\d.]+) nJ\) and, with the delays of the cells, at (\d+) t0 \(by ([\d.]+) nJ\); with both "
              r"changes, at (\d+) t0 with the delays of the cells alone \(by ([\d.]+) nJ\)",
              [100 if right else np.nan, *(-away[3, "AN", "four", i] for i in (0, 1)), 160, -away[4, "AN", "four", 1], 100,
               -both[3, "AN", "four", 1]])
    r.sentence("three references stay ahead of the codes without either step",
               "Against three references neither step changes the order",
               all(v > 0 for k, v in [*away.items(), *both.items()] if k[2] == "three"),
               f"the least distance is {min(v for k, v in away.items() if k[2] == 'three'):.1f} nJ")


def record_circuits(r, state):
    for c in CIRCUITS.values():
        r.row(f"circuits, {c.name}", c.name, [FIGURE, r"([\d.]+)", r"([\d.]+)"],
              [state["area", c.slug], state["slack", c.slug], state["slow clock", c.slug]])
    r.numbers("the clock of the table of circuits", r"typical corner, (\d+) ns\)", [CLOCK_NS])
    r.numbers("the clock of its slack", r"setup slack at (\d+) ns, ns", [CLOCK_NS])
    sizes, digits = state["sums of the run"], state["digit outputs"]
    r.numbers("the vectors of the run", rf"{FIGURE} and {FIGURE} digit outputs in part A and B through the RTL of the decoders, "
                                        rf"(\d+) to (\d+) sums through that of the reductions, {FIGURE} and {FIGURE} outputs "
                                        rf"through that of the decision, some of each set through the netlists in both "
                                        rf"simulations \((\d+) and (\d+) outputs of the decision\)",
              [digits["A"], digits["B"], min(sizes), max(sizes), *(state["decisions", part] for part in PARTS),
               *(state["nets"][part] for part in PARTS)])
    r.sentence("every vector is decided as in the model", "Every vector is decided as in the model", not any(state["G1"]))
    counts = {key: n for key, (n, _) in state["events"].items()}
    column = [state["chain rows"][key][4] for key in counts]
    r.sentence("the column of the circuits in a row", "| part, code | products | digit outputs with an error | named |",
               all(a < b for a, b in zip(column, counts.values())), "fewer than the wrong decisions of the cells")
    r.sentence("the arrays of the circuits in a row", "All circuits in a row (`chain.csv`), on arrays with many wrong decisions",
               min(n / state["chain rows"][key][3] for key, n in counts.items()) > 15)
    for (part, name), m in state["chain rows"].items():
        r.row(f"circuits in a row, part {part}, {name}", f"{part}, {name}", [FIGURE] * 10,
              [m[3], m[4], m[5], m[6], m[7], m[8], m[9], m[10], m[11], m[12]])
    r.sentence("a sum below 0", "Where a decoder names a decision that was right, the sum of an output can fall below 0; the "
                                "reduction takes it with its sign",
               all(state["chain", *key]["sums below 0"] > 0 and not state["chain", *key]["different"]
                                             for key in SIZES))


def energy_pairs(state, slug, k):
    return [state["energy"][slug, k, s] for s in SIMULATIONS]


def record_energy(r, state):
    e = state["energy"]
    for c in CIRCUITS.values():
        if c.kind != "decision":
            for k, (name, _) in enumerate(windows_of(c)):
                head, inside = named(c.name)
                window, more = named(name)
                r.numbers(f"energy, {c.name}, {name}", rf"\| {head} \| {window} \| {PAIR} \|",
                          [*inside, *more, *energy_pairs(state, c.slug, k)])
    for k, name in enumerate(DECISION_WINDOWS):
        r.row(f"energy of the decision, {name}", name, [PAIR, PAIR],
              [v for part in PARTS for v in energy_pairs(state, f"decision_part_{part}", k)])
    most = {(code, s): max(e[f"decoders_{code}_part_A", k, s] for k in range(3)) for code in ("AN", "ABN") for s in SIMULATIONS}
    array = [state["array"][n]["energy_nJ"] for n in ("A = 27, part A", "A = 23, B = 5, part A")]
    r.numbers("the decoders and the array", r"The decoders take ([\d.]+) nJ \(AN\) and ([\d.]+) nJ \(ABN\) of a product of part "
                                            r"A, ([\d.]+) and ([\d.]+) % of their array",
              [most["AN", ZERO], most["ABN", ZERO], 100 * most["AN", ZERO] / array[0],
                                          100 * most["ABN", ZERO] / array[1]])
    twice = [most[code, CELL] / most[code, ZERO] for code in ("AN", "ABN")]
    flat = [max(v) / min(v) for v in ([e[f"decoders_{code}_part_A", k, s] for k in range(3)] for code in ("AN", "ABN")
                                      for s in SIMULATIONS)]
    r.sentence("about twice as much with the delays of the cells, whether decisions are wrong or not",
               "about twice as much with the delays of the cells, whether decisions are wrong or not",
               all(1.8 < v < 2.2 for v in twice) and max(flat) < 1.02, f"{twice[0]:.2f} and {twice[1]:.2f} times")
    one = lambda part, k: energy_pairs(state, f"decision_part_{part}", k)[0]
    r.numbers("solving for flagged outputs",
              r"To solve for one flagged output costs ([\d.]+) nJ \(part A\) and ([\d.]+) nJ \(part B\) more than an output "
              r"without an error; for two the window takes ([\d.]+) nJ against ([\d.]+) nJ for the search for two unknown ones "
              r"in part A, ([\d.]+) against ([\d.]+) nJ in part B",
              [*(one(part, 5) - one(part, 0) for part in PARTS), *(one(part, k) for part in PARTS for k in (7, 2))])


def right_share(state, head, scheme):
    v = state["pooled"][(*head, {PRICED[0]: SCHEMES[0], PRICED[1]: SCHEMES[2], PRICED[2]: SCHEMES[5],
                                 PRICED[3]: SCHEMES[8]}[scheme])]
    return (v[0] + v[1]) / v.sum()


def total_of(state, head, scheme):
    return [sum(parts) for parts, _ in state["cost"][(*head, scheme)]]


def record_part_a(r, state):
    heads = [head_of("A", None, j) for j in range(5)]
    three, four, an, abn = PRICED
    for head in heads:
        r.row(f"part A, {head[3]} t0", head[3], [r"([\d.]+)"] * 4 + [PAIR] * 4,
              [*(right_share(state, head, s) for s in PRICED), *(v for s in PRICED for v in total_of(state, head, s))])
    again = [state["beside"]["A", s][2] for s in SIMULATIONS]
    r.numbers("the digital transform", rf"The digital transform takes {PAIR} nJ", again)
    alone = [total_of(state, h, s)[i] - total_of(state, h, q)[i] for h in heads for s in (an, abn) for q in (three, four)
             for i in (0, 1)]
    r.sentence("the code does not pay at any of the five times",
               "With it behind the array the code does not pay at any of the five times",
               min(alone) > 0, f"the least distance is {min(alone):.2f} nJ")
    late = heads[3:]
    both = lambda s: [v for h in late for v in total_of(state, h, s)]
    over = [100 * (a / b - 1) for a, b in zip(both(an), both(three))]
    wrong = min(1 - right_share(state, h, three) for h in late)
    r.numbers("the energies at 100 and 160 t0",
              rf"At (\d+) and (\d+) t0, where almost every product of the plain array is wrong, AN per digit with four "
              rf"references takes {PAIR} and {PAIR} nJ against {PAIR} and {PAIR} nJ for three references, (\d) to (\d) % more, "
              rf"and against {PAIR} and {PAIR} nJ for four",
              [100, 160 if wrong > 0.99 else np.nan, *both(an), *both(three), min(over), max(over), *both(four)])
    close = [a - b for a, b in zip(both(an), both(four))]
    most = [max(state["energy"]["decoders_AN_part_A", k, s] for k in range(3)) for s in SIMULATIONS]
    glitches, step = most[1] - most[0], state["tile step"]["AN"]
    said = (r"It comes close to four references: ([\d.]+) and ([\d.]+) nJ more with zero delay, ([\d.]+) and ([\d.]+) nJ with "
            r"the delays of the cells, less than the glitches of its own decoders \(([\d.]+) nJ\)")
    r.numbers("how close the code comes to four references", said, [close[0], close[2], close[1], close[3], glitches
                                                                    if max(close) < glitches else np.nan])
    r.either("the distance to four references and the step of the interconnect",
             r"less than the glitches of its own decoders \([\d.]+ nJ\) and, but for the ([\d.]+) nJ, less than the step of its "
             r"interconnect to a second tile \(([\d.]+) nJ\)",
             [close[2] if close[2] > step and max(close[0], close[1], close[3]) < step else np.nan, step],
             "less than the glitches of its own decoders (10.2 nJ) and than the step of its interconnect to a second tile (7.4 "
             "nJ)", max(close) < step)
    r.report.say(f"    AN above four references alone: {', '.join(f'{v:.3f}' for v in close)} nJ (100 t0, 100 t0 with cell "
                 f"delays, 160 t0, 160 t0 with cell delays); its interconnect takes {step:.3f} nJ more than in proportion")
    r.sentence("the expectation is not met", "The expectation above, that the code pays where most products are wrong, is not met",
               min(alone) > 0)
    times = [total_of(state, h, s)[i] / again[i] for h in late for s in PRICED for i in (0, 1)]
    r.numbers("the schemes over the digital transform",
              r"All four schemes take ([\d.]+) to ([\d.]+) times the digital transform there",
              [min(times), max(times)])
    e30 = state["E30 totals"]
    near = max(e30["AN", t] / e30["three", t] - 1 for t in ("100", "160"))
    r.numbers("what E30 had", r"saw AN within (\d) % of three references at these times and below four", [3 if near < 0.03 and all(
        e30["AN", t] < e30["four", t] for t in ("100", "160")) else np.nan])
    record_break_even(r, state, heads, again)
    record_what_it_buys(r, state, heads)


def record_break_even(r, state, heads, again):
    three, four, an, abn = PRICED
    even, late = state["break even"], heads[3:]
    order = [(an, three), (an, four), (abn, three), (abn, four)]
    for head in heads:
        v = [even[(*head, *pair)] for pair in order]
        r.row(f"what a recomputation would have to cost, {head[3]} t0", head[3],
              ["-" if np.isnan(x[0]) else rf"{FIGURE} / {FIGURE}" for x in v], [w for x in v if not np.isnan(x[0]) for w in x])
    kinds = state["kinds"][(*heads[0], three)]
    r.numbers("the row of 25 t0", rf"The row of (\d+) t0 rests on (\d+) rejected products of {FIGURE}", [25, kinds[4], sum(kinds)])
    v = [[even[(*h, *pair)][i] for h in late for pair in order[:2]] for i in (0, 1)]
    second = state["array"]["plain, part A"]["energy_nJ"]
    least = even[(*late[0], an, four)][1] - again[1]
    holds = min(v[0]) > again[0] and least > 0 and least == min(x - again[1] for x in v[1]) and max(v[0] + v[1]) < second
    r.numbers("from 100 t0 on", r"From (\d+) t0 on the code pays where a rejected product costs more than (\d+) to (\d+) nJ with "
                                r"zero delay and (\d+) to (\d+) nJ with the delays of the cells \(AN\): more than this digital "
                                r"transform, against four references by ([\d.]+) nJ with the delays of the cells at (\d+) t0, "
                                r"and less than a second run of the array \(([\d.]+) nJ\)",
              [100, min(v[0]), max(v[0]), min(v[1]), max(v[1]), least, 100, second if holds else np.nan])
    lower = min(low for key, low in state["break even at 1.3 V"].items()
                if key in [(*h, *pair) for h in late for pair in order[:2]])
    wire = [state["tile step"]["AN"] / (state["cost"][(*h, q)][0][1] - state["cost"][(*h, an)][0][1]) for h in late
            for q in (three, four)]
    r.either("what would raise and what would lower the energies from which on the code pays",
             r"What is not priced \(Limits\) would raise these energies; with the interconnect in proportion to the subarrays "
             r"\(Arrays\) those of AN would be ([\d.]+) to ([\d.]+) nJ lower",
             [min(wire), max(wire)], "These energies are lower limits: what is not priced weighs on the code (Limits)",
             max(wire) <= 0)
    r.report.say(f"    with all logic outside the array at 1.3 V the code (AN, from 100 t0 on) would pay from {lower:.1f} nJ on, "
                 f"and with the interconnect in proportion from {min(v[0]) - wire[1]:.1f} nJ on, not {min(v[0]):.1f}")


def record_what_it_buys(r, state, heads):
    three, four, an, _ = PRICED
    all_right = state["pooled"][(*heads[2], SCHEMES[5])]
    r.numbers("what the code buys", rf"at (\d+) t0 all {FIGURE} products come out right against a share of ([\d.]+) with four "
                                    rf"references alone, at (\d+) t0 a share of ([\d.]+) against (none)",
              [63, int(all_right[0] + all_right[1]) if all_right[2] == all_right[3] == 0 else np.nan,
               right_share(state, heads[2], four),
               160, right_share(state, heads[4], an), "none" if right_share(state, heads[4], four) == 0 else "?"])
    unit = one_of(table(r.run, f"{RUNS['E26_1_RUN']}/energy.csv"), "cycles", design="ntt", simulation=ZERO, inputs="edge",
                  input_delay_ns="1.0", window="transforms back to back") / 4 * CLOCK_NS
    array = state["array"]["plain, part A"]["latency_ns"]
    share = lambda h, s: state["cost"][(*h, s)][0][1]
    slow = all(share(h, s) * unit > array for h in heads[3:] for s in (three, four)) and all(
        share(h, an) * unit < PERIODS["A", "AN"] * CLOCK_NS for h in heads[3:])
    state["too slow"] = slow
    r.numbers("the pace of the digital transform",
              rf"the digital transform takes {FIGURE} ns \(E26\.2\), more than the {FIGURE} ns of a product of the plain array, "
              rf"so where every product is rejected one unit behind the references alone does not keep the pace of the array; "
              rf"behind AN it computes ([\d.]+) % \((\d+) t0\) and ([\d.]+) % \((\d+) t0\) of the products again",
              [unit, array if unit > array and slow else np.nan, 100 * share(heads[3], an), 100, 100 * share(heads[4], an), 160])
    products = sum(INSTANCES * BATCH[part] * 5 for part, _ in CASES)
    wrong = sum(int(v[3]) for key, v in state["pooled"].items() if key[-1] == SCHEMES[0])
    e29 = sum(round(number(v["wrong_transforms"])) for v in table(r.run, "results/E29/20261225_2249/system.csv")
              if v["scheme"].startswith("3 references"))
    first = min(sum(min(PRICED, key=lambda s: total_of(state, head_of(part, case, j), s)[i]) == three for part, case in CASES
                    for j in range(5)) for i in (0, 1))
    lines_ = {v["input_line"]: int(v["rule_7_wrong_repair"]) for v in table(r.run, f"{RUNS['E27_2_RUN']}/input_lines.csv")
              if v["check"] == "cyclic"}
    open_ = lines_["open behind an output, in every slice"]
    r.either("which schemes have repaired wrongly",
             rf"Three references, the cheapest scheme in (\d+) of the (\d+) cases, are the one of the four that has repaired "
             rf"wrongly after errors of the cells \((\d+) wrong transforms in E29, none in the {FIGURE} products here\); after "
             rf"an input line that is open four references do so, too \(E27\.2\)",
             [first, 35, e29, products if wrong == 0 and open_ > 0 else np.nan],
             "are the one of the four that has repaired wrongly in this package", open_ == 0)
    r.numbers("where three references are the cheapest, what they repair wrongly",
              rf"Three references, the cheapest scheme in (\d+) of the (\d+) cases, are the one of the four that has repaired "
              rf"[^(]*\((\d+) wrong transforms in E29, none in the {FIGURE} products here\)",
              [first, 35, e29, products if wrong == 0 else np.nan])
    r.report.say(f"    rule 7 repairs {open_} of the lines of E27.2 that are open in every slice wrongly for some value of the "
                 f"input (cyclic, 256 points)")
    r.report.say(f"    three references are the cheapest in {first} of 35 cases; of {state['three errors tried']} outputs with "
                 f"three errors of any value rule 7 repairs {state['four repair wrongly']} built for it wrongly: four references "
                 f"cannot rule it out either")


def record_part_b(r, state):
    heads = [head_of(part, case, j) for part, case in CASES if part == "B" for j in range(5)]
    three, four, an, abn = PRICED
    rejected = lambda h, s: state["cost"][(*h, s)][0][1]
    chosen = [h for h in heads if right_share(state, h, four) >= 0.01 and rejected(h, four) >= 0.001]
    for h in chosen:
        r.row(f"part B, {h[1]}, {h[2]}, {h[3]}", f"{h[1]}, {h[2]}, {h[3]}", [r"([\d.]+)"] * 4 + [PAIR] * 4,
              [*(right_share(state, h, s) for s in PRICED), *(v for s in PRICED for v in total_of(state, h, s))])
    r.numbers("the cases of the table of part B",
              r"a transform in (\d+) sub-transforms, for the (\d+) cases in which four references alone deliver at least (\d) % "
              r"right and reject at least ([\d.]+) %",
              [SUBS["B"], len(chosen), 1, 0.1])
    lines = len(re.findall(r"^\| (?:hermes|pcmlike)[^|]*\|", r.text, re.M))
    r.report.count("Record: the table of part B has these cases and no other", len(chosen), abs(lines - len(chosen)))
    beside = [state["beside"]["B", s] for s in SIMULATIONS]
    adds = [v[2] - 69 * v[3] for v in beside]                                 # what a recomputation adds to the waiting unit
    search, refused = (energy_pairs(state, "decision_part_B", k) for k in (2, 4))
    r.numbers("a sub-transform again, the search",
              rf"A sub-transform of (\d+) points computed again takes {PAIR} nJ, the search for two errors {PAIR} nJ and the "
              rf"search that ends in a rejection {PAIR} nJ",
              [16, *adds, *search, *refused])
    order = [[sorted(PRICED, key=lambda s: total_of(state, h, s)[i]) for i in (0, 1)] for h in heads]
    r.numbers("three references are the cheapest of the four schemes in every case of part B",
              r"three references with a recomputation are the cheapest of the four schemes in every one of the (\d+) cases, in "
              r"both simulations",
              [len(heads) if all(o[0] == three for both in order for o in both) else np.nan])
    dear = all(set(o[2:]) == {an, abn} for both in order for o in both)
    base = state["array"]["plain, part B"]["energy_nJ"] * 32
    more = [state["array"][n]["energy_nJ"] * 32 - base for n in ("A = 67, part B", "A = 79, B = 3, part B")]
    column = lambda h, s, i, k: state["cost"][(*h, s)][i][0][k]
    saves = [max(column(h, q, i, 5) - column(h, s, i, 5) for h in heads for s in (an, abn) for q in (three, four)) for i in (0, 1)]
    checks = [max(column(h, four, i, 3) - column(h, s, i, 3) for h in heads for s in (an, abn)) for i in (0, 1)]
    least = [min(total_of(state, h, s)[i] - total_of(state, h, four)[i] for h in heads for s in (an, abn)) for i in (0, 1)]
    # at most 48 / 53: all 32 sub-transforms computed again
    whole = [32 * (v[2] + (275 - 69) * v[3]) for v in beside]
    r.numbers("the codes are the dearest: what the slices add and what they save",
              rf"the codes are the dearest: their slices add (\d+) \(AN\) or (\d+) nJ to an array of ([\d.]+) nJ to save at most "
              rf"{PAIR} nJ of recomputation and, against four references, up to {PAIR} nJ of searches; the smallest distance of "
              rf"a code to four references is {PAIR} nJ",
              [*(more if dear else [np.nan] * 2), base, *(v if a <= v else np.nan for a, v in zip(saves, whole)), *checks, *least])
    r.report.say(f"    part B: of the {whole[0]:.1f} / {whole[1]:.1f} nJ of 32 recomputations a code saves at most "
                 f"{saves[0]:.1f} / {saves[1]:.1f}")
    many = sum(rejected(h, three) > 0.9 for h in heads)
    r.numbers("where three references reject nearly everything",
              r"In (\d+) of the (\d+) cases three references reject more than nine sub-transforms in ten", [many, len(heads)])
    ways = {}
    for v in table(r.run, f"{RUNS['E26_2_RUN']}/system.csv"):
        ways.setdefault((v["references"], v["device"], v["calibration"], v["time"]), {})[v["way"]] = number(v["protection_nJ"])
    dearer = len(ways) == 60 and all(max(v, key=v.get) == "repair by division" and len(v) == 3 for v in ways.values())
    r.sentence("a repair by division is the dearest way of E26.2",
               "are those with repairs by division, which E26.2 found dearer than a repair by trial or none",
               dearer, "with three and with four references in all 30 cases")
    even = {k: v[0] for k, v in state["break even"].items() if k[0] == "B" and not np.isnan(v[0])}
    best = min(even, key=even.get)
    r.numbers("the best case of a code in part B",
              r"A code pays from ([\d.]+) nJ per recomputed sub-transform on in the best case \(`hermes1`, per line, first read, "
              r"against four references\)",
              [even[best] if best[1:4] == ("hermes1", CALIBRATIONS[1], "0") and best[5] == four else np.nan])
    five, seven = state["right"]
    total = [sum(int(v[0] + v[1]) for key, v in state["pooled"].items() if key[-1] == s) for s in SCHEMES[1:3]]
    r.numbers("rule 7 behind the codes and alone",
              rf"behind AN it delivers (\d+) of {FIGURE} right products less than rule 5, behind ABN (\d+) of {FIGURE}; alone it "
              rf"delivers (\d+) of {FIGURE} less",
              [five[0] - seven[0], five[0], five[1] - seven[1], five[1], total[0] - total[1], total[0]])
    r.sentence("no wrong product with either rule", "No product comes out wrong with either (G3)", state["G3"])


def record_limits(r, state):
    arrays, a, b = state["array"], PARTS["A"], PARTS["B"]
    names = {part: [n for n, q, _ in ARRAYS if q == part] for part in PARTS}
    r.numbers("the sums over slices and digits are in the array",
              r"\(its accumulation, ([\d.]+), ([\d.]+) and ([\d.]+) nJ in part A\)",
              [arrays[n]["accumulation_energy_nJ"] for n in names["A"]])
    leak = [32 * arrays[n]["leakage_over_a_product_nJ"] for n in names["B"]]
    r.numbers("the leakage of part B", r"the leakage of the array \(in the table above; per transform ([\d.]+), ([\d.]+) and "
                                       r"([\d.]+) nJ in part B\)", leak)
    wider = [lanes_and_widths((part, code))[2] + 1 - (PARTS[part].rows * (Q - 1) * ((1 << DIGITS) - 1)).bit_length() for part,
             code in SIZES]
    r.numbers("the registers of the sums: the reductions behind a code take more bits than the sums of the plain array have",
              r"\(the sums are (\d+) to (\d+) bits wider for a code\)",
              [min(wider), max(wider)])
    idle = one_of(table(r.run, f"{RUNS['E26_1_RUN']}/energy.csv"), "energy_nJ", design="ntt", simulation=ZERO, inputs="edge",
                  input_delay_ns="1.0",
                  window="idle") / 1000                                                 # nJ per cycle
    r.numbers("the digital transform while it waits",
              r"while it waits \(([\d.]+) mW in E26\.1, ([\d.]+) nJ over the (\d+) cycles of a product; behind the references "
              r"alone it does not wait where every product is rejected\)",
              [idle / CLOCK_NS * 1000, idle * PERIODS["A", "AN"], PERIODS["A", "AN"] if state["too slow"] else np.nan])
    buffers = [v for v in table(r.run, f"{RUNS['E26_2_RUN']}/cadence.csv") if v["array"].startswith("stage of 16")
               and v["design"].startswith("checker4")
               and v["corner"] == "typical"]
    r.numbers("the second buffer of part B", r"in part B a (second) buffer of (\d+) words for the search for two errors \(E26\.2\)",
              ["second" if len(buffers) == 1 and buffers[0]["buffers_needed"] == "2" else "?", b.rows])
    heavier = all(arrays[n]["leakage_over_a_product_nJ"] > arrays[names[part][0]]["leakage_over_a_product_nJ"] for part in PARTS
                  for n in names[part][1:])
    r.sentence("what is not priced weighs on the codes as much or more",
               "Each of these weighs on the codes as much as on the references alone, or more",
               heavier and all(state["cost"][(*key[:4], PRICED[2])][0][1] <= v[0][1] for key, v in state["cost"].items()
                               if key[4] == PRICED[0]),
               "the arrays of the codes leak more, and the digital unit behind them waits more")
    used, busy = state["pace"]
    r.numbers("the lanes and the pace of the array",
              r"The decoders run at (\d+) ns and (four) outputs per cycle in part A, (one) in part B, enough for a product \(G4: "
              r"(\d+) of (\d+) and (\d+) cycles, (\d+) of (\d+)\) with the (\d+) digits spread evenly over it",
              [CLOCK_NS, *({4: "four", 1: "one"}.get(state["lanes", part, "AN"])
                           if state["lanes", part, "AN"] == state["lanes", part, "ABN"] else "?"
                           for part in PARTS), used["A", "AN"], PERIODS["A", "AN"], PERIODS["A", "ABN"], used["B", "AN"],
               PERIODS["B", "AN"], DIGITS])
    digit = {key: 10 * PERIODS[key] / DIGITS for key in SIZES}
    pace = {key: 10 * busy[key] / DIGITS for key in SIZES}
    lanes = {key: 10 * PARTS[key[0]].rows / state["lanes", *key] for key in SIZES}
    need = {key: int(np.ceil(PARTS[key[0]].rows * 10 / v)) for key, v in pace.items()}
    an, abn = ("A", "AN"), ("A", "ABN")
    r.numbers("the pace of the converters and of the lanes in part A",
              r"In part A NeuroSim's converters and shift-adds take (\d+) ns of the (\d+) and (\d+) ns of a digit, less than the "
              r"(\d+) ns of (four) lanes, so an array that hands its digits on at their pace needs (eight) lanes or registers "
              r"that hold them",
              [pace[an] if abs(pace[an] - pace[abn]) < 0.5 else np.nan, digit[an], digit[abn], lanes[an], "four"
               if pace[an] < lanes[an] else "?",
               "eight" if 4 < need[an] <= 8 and 4 < need[abn] <= 8 else "?"])
    narrow = [pace["B", code] for code in ("AN", "ABN")]
    r.numbers("the pace of the converters and of the lane in part B",
              r"in part B they take (\d+) ns, more than the (\d+) ns of the (one) lane",
              [narrow[0] if abs(narrow[0] - narrow[1]) < 0.5 else np.nan, lanes["B", "AN"], "one"
               if min(narrow) > lanes["B", "AN"] else "?"])
    last = 1 + a.rows + 533 + 2 + a.rows                                     # begin, outputs, decision, repairs, reads (E26.1)
    none = all(state["kinds"][(*head_of("A", None, j), s)][2] == 0 for j in range(5) for s in PRICED[2:])
    r.numbers("the buffer of A = 23 with B = 5",
              rf"With A = (\d+) and B = (\d) the next outputs come after (\d+) cycles, while the reads of the buffer after the "
              rf"longest verdict end at cycle (\d+) \(E26\.1\): a repair of two unknown errors, which (no) product behind a code "
              rf"needed in part A, would take a second buffer",
              [23, 5, PERIODS["A", "ABN"], last if last > PERIODS["A", "ABN"] else np.nan, "no" if none else "some"])
    r.numbers("the supplies", r"NeuroSim's model at (\d+) nm and ([\d.]+) V, that of the circuits comes from the library at "
                              r"(\d+) nm and ([\d.]+) V",
              [130, 1.3, 130, VDD])
    gaps = {(k[3], SHORT[k[4]], SHORT[k[5]]): v[0] for k, v in state["at 1.3 V"].items() if k[0] == "A"}
    further = all(low > now for (t, _, _), (now, low) in gaps.items() if t in ("63", "100", "160"))
    r.numbers("all logic at 1.3 V", r"With all logic at ([\d.]+) V, and a clock that it then meets, the circuits and the digital "
                                    r"transform would take \(1\.3/1\.8\)\^2 = ([\d.]+) of their energy, while the additional "
                                    r"slices cost what they cost now: from (\d+) t0 on AN would (?:pay even less|lie further "
                                    r"behind) \(at (\d+) t0, zero delay, (\d+) nJ more than three references instead of (\d+), "
                                    r"and (\d+) more than four instead of (\d+)\); at (\d+) and (\d+) t0 its distance to three "
                                    r"references would shrink from (\d+) and (\d+) to (\d+) and (\d+) nJ",
              [1.3, (1.3 / 1.8) ** 2, 63 if further else np.nan, 100, *gaps["100", "AN", "three"][::-1],
               *gaps["100", "AN", "four"][::-1], 25, 40,
               gaps["25", "AN", "three"][0], gaps["40", "AN", "three"][0], gaps["25", "AN", "three"][1],
               gaps["40", "AN", "three"][1]])
    for m in re.finditer(r"\((1\.3)/(1\.8)\)\^(2)", r.text):
        r.taken += [m.span(g) for g in (1, 2, 3)]
    shrink = {q: sum(low < now for k, v in state["at 1.3 V"].items() for now, low in v[:1] if k[0] == "B" and SHORT[k[4]] == "AN"
                     and SHORT[k[5]] == q)
              for q in ("three", "four")}
    turned = sum(low <= 0 for v in state["at 1.3 V"].values() for _, low in v)
    more = (r"In part B the distance of AN to three references would shrink in (\d+) of the (\d+) cases; in (no) case of either "
            r"part would a code take less than the references alone")
    if re.search(more, r.text):
        r.numbers("all logic at 1.3 V in part B", more, [shrink["three"], 30, "no" if turned == 0 else "some"])
    r.report.say(f"    part B at 1.3 V: the distance of AN to three references shrinks in {shrink['three']} of 30 cases, to four "
                 f"in {shrink['four']}; {turned} of {2 * len(state['at 1.3 V'])} comparisons turn")
    windows, events = state["wrong in the windows"], state["events of part B"]
    most = max(windows["B", code] for code in ("AN", "ABN"))
    over = [sum(v > most for v in events[code]) for code in ("AN", "ABN")]
    r.numbers("the windows of the decoders of part B",
              r"The decoders of part B are priced on windows with at most ([\d.]+) digit outputs with an error per sub-transform "
              r"\((\d+) and (\d+) in (\d)\), and (?:about half|13 \(AN\) and 16 \(ABN\)) of the (\d+) cases have more wrong "
              r"decisions than that \(E30: up to (\d+) and (\d+)\)",
              [most, *(windows["B", code] * FRONT_PRODUCTS["B"] for code in ("AN", "ABN")), FRONT_PRODUCTS["B"],
               30 if all(12 <= v <= 18 for v in over) else np.nan, *(max(events[code]) for code in ("AN", "ABN"))])
    if "13 (AN) and 16 (ABN) of the 30 cases have more wrong decisions" in r.text:
        r.numbers("the cases with more", r"(\d+) \(AN\) and (\d+) \(ABN\) of the 30 cases have more", over)
    r.report.say(f"    {over[0]} (AN) and {over[1]} (ABN) of the 30 cases of part B have more than {most} wrong decisions per "
                 f"sub-transform")


def check(run, facts, quiet=False):
    report = C.Report(quiet)
    report.say(f"E30.1 independent check of {run.name}")
    stored = json.loads(run.text(run.path("config.json")))
    state = {"G1": [], "clock mW": {}, "energy": {}, "kinds": {}}
    check_plan(report, run, stored)
    check_codes(report, run, facts, state)
    check_arrays(report, run, facts, state)
    check_outcomes(report, run, facts, state)
    check_implementation(report, run, state)
    check_my_vectors(report, run, facts, state)
    check_tests(report, run, facts, state)
    check_decisions(report, run, state)
    check_chain(report, run, state)
    check_energy(report, run, facts, state)
    check_totals(report, run, state)
    gates = check_log(report, run, stored, state)
    check_definitions(report, run, state)
    check_record(report, run, gates, state)
    return report, state


# ---- P: planted errors ---------------------------------------------------------------------------

def plant_cell(column, change, **where):
    """One cell of a table: the first row in which the named columns have these values."""
    def plant(text):
        def edit(rows):
            head = rows[0]
            k = next(i for i, row in enumerate(rows) if i and all(row[head.index(c)] == v for c, v in where.items()))
            at = head.index(column)
            old, rows[k][at] = rows[k][at], change(rows[k][at])
            return f"row {k}, {column}: {old} made {rows[k][at]}"
        return C.rewrite_csv(text, edit)
    return plant


def more(delta, decimals=0):
    return lambda text: f"{float(text) + delta:.{decimals}f}"


def plant_text(old, new):
    def plant(text):
        at = text.index(old)
        return text[:at] + new + text[at + len(old):], f"{old} made {new}"
    return plant


def plant_line(start, field):
    """A number of the first line of a simulation that starts like this, one more."""
    def plant(text):
        lines = text.split("\n")
        k = next(i for i, line in enumerate(lines) if line.startswith(start))
        fields = lines[k].split()
        old, fields[field] = fields[field], str(int(fields[field]) + 1)
        lines[k] = " ".join(fields)
        return "\n".join(lines), f"line {k + 1}, {start.strip()}: {old} made {fields[field]}"
    return plant


def plant_bit(line, bit):
    """One bit of one word of a file of inputs."""
    def plant(text):
        lines = text.split("\n")
        old, lines[line] = lines[line], f"{int(lines[line], 16) ^ 1 << bit:0{len(lines[line])}x}"
        return "\n".join(lines), f"line {line + 1}, bit {bit} of {old[-8:]}"
    return plant


def plant_flag(text):
    """The first flag that a lane raised is taken back in the lines of the decoders."""
    lines = text.split("\n")
    k = next(i for i, line in enumerate(lines) if line[:1] == "Y" and "1" in line.split()[2])
    fields = lines[k].split()
    fields[2] = "0" * len(fields[2])
    lines[k] = " ".join(fields)
    return "\n".join(lines), f"line {k + 1}: its flag taken back"


def plant_record(run, name, at, delta, number_):
    """A copy of the run whose file of records has one other number."""
    path = run.path("records/instances.npz")
    copy = C.Run(run.folder, run.work)
    copy.texts, copy.copies = dict(run.texts), dict(run.copies)
    copy.memo = {k: v for k, v in run.memo.items() if k[0] != path}
    arrays = dict(records(run))
    arrays[name] = arrays[name].copy()
    arrays[name][at] += delta
    target = run.work / "planted" / str(number_) / "instances.npz"
    target.parent.mkdir(parents=True, exist_ok=True)
    np.savez(target, **arrays)
    copy.copies[path] = target
    return copy, f"{name}, {at}: {delta:+d}"


def plants(run):
    rtl = lambda name: run.path(f"rtl/{name}")
    gate = "sky130_fd_sc_hd__xor2_1 "
    text = run.text(PROTOCOL)
    last = re.search(r"\| 160 \| 90 / 104 \|", text)
    return [("an outcome in the records", None, ("A_042__outcome", (3, 5, 1), 1)),
            ("a verdict in the records of an instance that I do not rebuild", None, ("B_pcmlike_1_007__kinds", (4, 1, 7), 1)),
            ("an outcome", run.path("outcomes.csv"), plant_cell("repaired", more(1), device="hermes2", time="1 year",
                                                                scheme=SCHEMES[5])),
            ("a kind of verdict", run.path("verdicts.csv"), plant_cell("two places repaired", more(-1), time="160",
                                                                       scheme=PRICED[3])),
            ("an energy of an array", run.path("arrays.csv"), plant_cell("energy_nJ", more(0.02, 2), array="A = 27, part A")),
            ("an energy with the quotient", run.path("arrays.csv"), plant_cell("energy_with_the_quotient_nJ", more(0.02, 2),
                                                                               array="plain, part A")),
            ("a width in a file of sizes", SIZES["B", "AN"], plant_text("`define CODE_VW      37", "`define CODE_VW      36")),
            ("an inverse of A B", SIZES["A", "ABN"], plant_text("1603", "1604")),
            ("a slack", run.path("implementation.csv"), plant_cell("setup_slack_ns", more(1e-4, 4), design="decision, part A")),
            ("a gate of a netlist", CIRCUITS["decision_part_B"].netlist, plant_text(gate, gate.replace("xor2", "or2"))),
            ("a flag that the RTL raised", rtl("decoders_ABN_part_B_flags_rtl.txt"), plant_flag),
            ("a digit output of the tests", rtl("decoders_AN_part_A_flags.hex"), plant_bit(20000, 30)),
            ("flags of a set", run.path("tests.csv"), plant_cell("flagged", more(1), design="decoders, ABN, part A",
                                                                 simulation=CELL)),
            ("a sum of the tests", rtl("reduction_AN_part_B_test.hex"), plant_bit(500, 3)),
            ("a value that a netlist repaired", rtl("decision_part_A_test_netlist_zero_delay.txt"), plant_line("C 9 1 ", 5)),
            ("a syndrome of the RTL", rtl("decision_part_B_vectors.hex"), plant_bit(7 * 1500 + 2, 4)),
            ("the cycles of a verdict", run.path("decisions.csv"), plant_cell("cycles_max", more(1), design="decision, part B",
                                                                              vectors="two flags, repaired")),
            ("a digit output of the circuits in a row", rtl("chain_B_AN_digits.hex"), plant_bit(777, 5)),
            ("a sum between two circuits", rtl("chain_A_ABN_sums.hex"), plant_bit(4321, 0)),
            ("the products delivered right", run.path("chain.csv"), plant_cell("delivered_right", more(1), part="B", code="ABN")),
            ("a power report", report_of(CIRCUITS["decoders_AN_part_A"], 2, ZERO), C.plant_report),
            ("an energy", run.path("energy.csv"), plant_cell("energy_each_nJ", more(2e-5, 5), design="decision, part B",
                                                             window="two flags, rejected")),
            ("a check in the totals", run.path("totals.csv"), plant_cell("check_nJ", more(0.002, 3), part="B", time="30 days",
                                                                         device="pcmlike", calibration=CALIBRATIONS[1],
                                                                         scheme=PRICED[2])),
            ("a break even", run.path("break_even.csv"), plant_cell("recomputation_of_nJ_cell_delays", more(0.2, 1), part="A",
                                                                    time="63", against=PRICED[1])),
            ("a number of the Record", PROTOCOL, plant_text(last[0] if last else "160", "| 160 | 91 / 104 |" if last else "161"))]


def selftest(report, run, facts, before):
    report.say("P. planted errors, one at a time, in copies in the work folder")
    for k, (what, path, change) in enumerate(plants(run)):
        copy, note = plant_record(run, *change, k) if path is None else run.planted(path, change, k)
        # a file that the run hashed would be caught by its hash alone; I ask for another item
        failed = [t for t in check(copy, facts, quiet=True)[0].failed if t not in before
                  and not t.startswith(("SHA-256", "Record: the line on R3"))]
        report.count(f"planted: {what} ({note}): caught", 1, int(not failed),
                     f"by {len(failed)} items: " + "; ".join(t[:70] for t in failed[:3]))
    faulty_circuits(report, facts)


def faulty_circuits(report, facts):
    """Faults of the circuits themselves, in the RTL on my vectors; and one gate of a netlist."""
    work = facts["work"]
    for part, p in PARTS.items():
        c, (vectors, _, few) = CIRCUITS[f"decision_part_{part}"], facts["decide"][part]
        s, flags = (v[few] for v in all_of(vectors))
        model, _ = four_references(s, p, 7, flags)
        names = np.repeat(list(vectors), [min(40, len(v)) for v, _ in vectors.values()])
        for k, (what, old, new, times, visible) in enumerate(FAULTY_DECISIONS):
            source = faulty_source(CHECKER, old, new, times, work / f"faulty/decision_{k}.v")
            out = simulate(f"faulty_{k}_{part}", c, RTL, facts["benches"]["decide"], [f"+VEC={work}/vectors/few_{part}.hex"],
                           {"CASES": len(few)}, work, sources=[source if v == CHECKER else v for v in c.sources])
            rows, strange, _ = verdict_lines(out.read_text(), "V")
            bad = (rows[:, :6] != model[:len(rows)]).any(axis=1)
            # with 16 outputs no two values of A have s1 = 0 or s3 = 0 alone
            expected = visible and not (part == "B" and what.endswith("alone decides, clean only if all are 0"))
            by = [f"{int(bad[names == name].sum())} {name}" for name in dict.fromkeys(names[bad])]
            if expected:
                report.count(f"planted in the decision, part {part}, {what}: caught", 1, int(not bad.any()),
                             f"{int(bad.sum())} of {len(few)} verdicts differ: " + "; ".join(by[:3]))
            else:
                report.count(f"left out of the decision, part {part}, {what}: no verdict changes, by reason", len(few),
                             int(bad.sum()) + strange, "the later tests reject the same" if not visible else
                             "with 16 outputs no pair of A has s1 = 0 alone or s3 = 0 alone")
    for (part, name), (sets, y, _, few) in facts["front"].items():
        p, short = PARTS[part], f"{part}_{name}"
        code, (lanes, width, _) = next(c for c in p.codes if c.name == name), lanes_and_widths((part, name))
        front, reduction = CIRCUITS[f"decoders_{name}_part_{part}"], CIRCUITS[f"reduction_{name}_part_{part}"]
        for k, (what, old, new, only) in enumerate(FAULTY_FRONTS):
            if only == "ABN" and name == "AN" or only == "lanes" and lanes == 1:
                continue
            source = faulty_source("rtl/E30.1/code_front.v", old, new, 1, work / f"faulty/front_{k}.v")
            out = simulate(f"faulty_front_{k}_{short}", front, RTL, front.bench, [f"+S={work}/vectors/front_{short}_few.hex"],
                           {"CASES": len(few), "PERIOD": DIGITS * (p.rows // lanes + 4)}, work, sources=[GATE_RTL, source])
            bad = front_mismatches(out.read_text(), y[few], code, lanes)
            report.count(f"planted in the decoders, {name}, part {part}, {what}: caught", 1, int(not sum(bad[:2])),
                         f"{bad[0]} digit outputs and {bad[1]} of {len(few)} lists differ")
        v = facts["reduce"][part, name]
        for k, (what, old, new) in enumerate(FAULTY_REDUCTIONS):
            source = faulty_source("rtl/E30.1/reduce_code.v", old, new, 1, work / f"faulty/reduce_{k}.v")
            out = simulate(f"faulty_reduce_{k}_{short}", reduction, RTL, reduction.bench, [f"+S={work}/vectors/reduce_{short}.hex"],
                           {"CASES": len(v), "PERIOD": p.rows + 2}, work, sources=[GATE_RTL, source])
            got = np.array([int(line.split()[1]) for line in out.read_text().split("\n") if line[:2] == "R "])
            bad = int((got != reduced(v, code)).sum())
            never = what == "without the subtraction of 2 q" and never_two_q(part, name)
            if never:
                report.count(f"left out of the reduction, {name}, part {part}, the subtraction of 2 q: no result changes, by "
                             f"reason",
                             len(v), bad, "the folded sum stays below 2 q for every input")
            else:
                report.count(f"planted in the reduction, {name}, part {part}, {what}: caught", 1, int(not bad),
                             f"{bad} of {len(v)} results differ")
    for (part, name), (x, y, E) in facts["chain"].items():
        what, old, new = FAULTY_REDUCTIONS[0]
        source = faulty_source("rtl/E30.1/reduce_code.v", old, new, 1, work / "faulty/reduce_0.v")
        out = chain_simulation(f"faulty_chain_{part}_{name}", part, name, facts, ("rtl/E30.1/reduce_code.v", source))
        p = PARTS[part]
        a = chain_answers(p, next(c for c in p.codes if c.name == name), x, y, E, out.read_text())
        report.count(f"planted in the circuits in a row, part {part}, {name}, the reduction {what}: caught", 1,
                     int(a["different"] != a["products with a sum below 0"]),
                     f"in all {a['different']} products with a sum below 0; delivered wrong {a['wrong']}, since the references "
                     f"repair or " "reject what is left")
    c = CIRCUITS["decision_part_B"]
    planted = work / "planted" / str([v[0] for v in plants(facts["run"])].index("a gate of a netlist")) / c.netlist
    vectors, some, _ = facts["decide"]["B"]
    s, flags = (v[some] for v in all_of(vectors))
    out = simulate("faulty_netlist", c, ZERO, facts["benches"]["whole"], [f"+VEC={work}/vectors/whole_B.hex"], {"CASES": len(some)},
                   work, netlist=planted)
    rows, strange, _ = verdict_lines(out.read_text(), "V")
    wrong = wrong_verdicts(rows, four_references(s, PARTS["B"], 7, flags)[0])
    report.count("the changed gate of the netlist in simulation: caught", 1, int(not wrong + strange),
                 f"{wrong} of {len(some)} verdicts differ")


def never_two_q(part, name):
    code, (_, _, width) = next(c for c in PARTS[part].codes if c.name == name), lanes_and_widths((part, name))
    first = np.arange(sum(code.back * pow(2, k, Q) % Q for k in range(width)) + -code.back * pow(2, width, Q) % Q + 1)
    return int(((first & 8191) + (first >> 13) * 511).max()) < 2 * Q


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="results/E30.1/<run>")
    parser.add_argument("--work", required=True, help="an empty folder for my numbers, builds and simulations")
    parser.add_argument("--neurosim", help="a checkout of DNN_NeuroSim_V1.3 at the commit of E10.1, for the six arrays")
    parser.add_argument("--all", action="store_true", help="all instances of the records and all windows")
    parser.add_argument("--reuse", action="store_true", help="take what the work folder already holds")
    parser.add_argument("--selftest", action="store_true", help="plant one error at a time in copies")
    arguments = parser.parse_args()
    folder, work = Path(arguments.run).resolve(), Path(arguments.work).resolve()
    checkout = Path(arguments.neurosim).resolve() if arguments.neurosim else None
    os.chdir(ROOT)
    run = C.Run(Path(os.path.relpath(folder)), work)
    facts = prepare(run, work, arguments.all, arguments.reuse, checkout)
    facts["run"] = run
    report, _ = check(run, facts)
    if arguments.selftest:
        selftest(report, run, facts, set(report.failed))
    report.total()
    (folder / "independent_check.txt").write_text("\n".join(report.lines) + "\n")
    sys.exit(0 if report.passed else 1)


if __name__ == "__main__":
    main()
