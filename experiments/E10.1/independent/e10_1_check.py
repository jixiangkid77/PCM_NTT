#!/usr/bin/env python3
"""Independent check of E10.1 (the array of one transform in NeuroSim), from its protocol.

Run from the repository top:

    python3 -B experiments/E10.1/independent/e10_1_check.py \
        --run results/E10.1/<run> --neurosim <unmodified NeuroSim checkout>

From the protocol alone I rebuild the settings, the source changes, the matrices
and the input laws of the 17 cases, compare them with the NeuroSim copies in
build/E10.1/, parse the eight NeuroSim runs of every case, recompute array.csv,
per_transform.csv and the gate G1, and trace every number of the Record to the
run, to the NeuroSim source at the commit, to a file of the repository that
R4 names or to a library file of synth/README.md, as the Record names them. Each item prints one line with PASS
or FAIL, a total ends the list, and the same text is written to
<run>/independent_check.txt.

Conventions of the protocol and of NeuroSim: a row of weight.csv is one input
line j, a column one output i, so the file holds W[i, j] at row j, column i; a
weight f is read back as round(2^(b-1) (f + 1)). A row of input_k.csv is one
input, a column one digit, least significant digit first.

As the protocol says, the inputs are drawn with numpy's default generator
seeded (1010, key, k): a uniform residue as an integer in [0, q), uniform(eta)
and uniform(2^17) as integers on their support, CBD(eta) as 2 eta fair bits per
coefficient, the first eta summed less the last eta.

NeuroSim prints 6 significant digits. A table entry passes when it is the
rounding of some value within that precision: 4 significant digits for areas,
the clock, the figures per conversion and the leakage energy, 5 for times and
energies, 6 for the leakage power as NeuroSim prints it, 4 decimals for the
share of ones.
"""

import argparse
import ast
import csv
import hashlib
import json
import math
import re
import subprocess
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, ROUND_HALF_UP
from pathlib import Path

import numpy as np

# --------------------------------------------------------------- the protocol

# name: (q, points, bits per cell)
TRANSFORMS = {
    "7681": (7681, 256, 2),
    "ML-KEM": (3329, 128, 2),
    "ML-DSA": (8380417, 256, 2),
    "16 points": (7681, 16, 1),
    "4 points": (7681, 4, 1),
}
SMALLEST_SUBARRAY = 16     # NeuroSim cannot lay out a subarray of 4 x 4 cells
POINTS_OF_A_TRANSFORM = 256
CELLS = {"pcmlike": 40000, "hermes1": 96620, "NeuroSim": 6000}   # on resistance, ohm
OFF_OVER_ON = 150
INPUTS = 8
SEED = 1010

# (transform, presentation, law, one copy, cell), in the order of the protocol
CASES = [
    ("7681", "residue", "uniform", True, "pcmlike"),
    ("7681", "residue", "uniform", False, "pcmlike"),
    ("7681", "residue", "uniform", True, "hermes1"),
    ("7681", "residue", "uniform", True, "NeuroSim"),
    ("7681", "residue", "CBD(2)", True, "pcmlike"),
    ("7681", "sign split", "CBD(2)", True, "pcmlike"),
    ("ML-KEM", "residue", "uniform", True, "pcmlike"),
    ("ML-KEM", "residue", "CBD(2)", True, "pcmlike"),
    ("ML-KEM", "sign split", "CBD(2)", True, "pcmlike"),
    ("ML-KEM", "sign split", "CBD(3)", True, "pcmlike"),
    ("ML-DSA", "residue", "uniform", True, "pcmlike"),
    ("ML-DSA", "sign split", "uniform(2)", True, "pcmlike"),
    ("ML-DSA", "sign split", "uniform(4)", True, "pcmlike"),
    ("ML-DSA", "sign split", "uniform(2^17)", True, "pcmlike"),
    ("16 points", "residue", "uniform", True, "pcmlike"),
    ("4 points", "residue", "uniform", True, "pcmlike"),
    ("ML-DSA", "residue", "uniform(2)", True, "pcmlike"),    # last, the others keep their seeds
]
ONE_COPY, COPIES = 0, 1      # the pair of G1

# settings the script writes into Param.cpp
COMMON = {
    "technode": "130", "featuresize": "175e-9", "wireWidth": "175",
    "memcelltype": "2", "operationmode": "2", "numColMuxed": "8",
    "SARADC": "true", "novelMapping": "false", "pipeline": "false",
}
# settings the protocol names that NeuroSim already has: transistor per cell,
# low-standby-power transistors, its calibration, read at 0.5 V for 10 ns, a
# synchronous run, a quarter of the on resistance in series
KEPT = {"accesstype": "1", "deviceroadmap": "2", "validated": "true",
        "readVoltage": "0.5", "readPulseWidth": "10e-9", "synchronous": "true",
        "resistanceAccess": "resistanceOn*IR_DROP_TOLERANCE"}     # a quarter of the on resistance

CHANGED = {"Param.cpp", "ProcessingUnit.cpp", "SubArray.cpp", "HTree.cpp", "Chip.cpp", "Tile.cpp"}
HTREE = ("readLatency = ceil(readLatency*clkFreq);", "readLatency = ceil(readLatency*param->clkFreq);")
QUOTIENT = ("ceil(numColMuxed/numCellPerSynapse)", "ceil((double)numColMuxed/numCellPerSynapse)")
BUILT = ("main", ".depend", "NetWork.csv")     # what the build and the run add

# significant digits of the tables
SIG4 = {"chip_area_mm2", "subarray_area_mm2", "used_subarrays_area_mm2",
        "outside_subarrays_area_mm2",
        "tile_cell_array_area_mm2", "tile_converter_area_mm2",
        "tile_accumulation_area_mm2", "clock_ns", "pJ_per_conversion",
        "adc_pJ_per_conversion", "adc_fJ_per_conversion_step",
        "leakage_over_latency_nJ"}
SIG6 = {"leakage_uW"}
SIG5 = {"adc_per_transform_nJ", "accumulation_per_transform_nJ", "other_per_transform_nJ",
        "latency_ns", "adc_latency_ns", "accumulation_latency_ns",
        "other_latency_ns", "buffer_latency_ns", "ic_latency_ns", "energy_nJ",
        "energy_min_nJ", "energy_max_nJ", "adc_energy_nJ",
        "accumulation_energy_nJ", "other_energy_nJ", "energy_per_transform_nJ",
        "time_per_transform_ns", "converters_and_accumulation_ns",
        "latency_of_a_transform_ns"}


def law_kind(law):
    """(kind, parameter): ('uniform', None), ('cbd', eta) or ('int', (lo, hi))."""
    if law == "uniform":
        return "uniform", None
    m = re.fullmatch(r"CBD\((\d+)\)", law)
    if m:
        return "cbd", int(m.group(1))
    m = re.fullmatch(r"uniform\((\d+)\^(\d+)\)", law)
    if m:                                   # uniform on (-v, v]
        v = int(m.group(1)) ** int(m.group(2))
        return "int", (-v + 1, v)
    m = re.fullmatch(r"uniform\((\d+)\)", law)
    if m:                                   # uniform on [-eta, eta]
        eta = int(m.group(1))
        return "int", (-eta, eta)
    raise ValueError(f"unknown law {law}")


def largest_magnitude(law):
    kind, par = law_kind(law)
    if kind == "cbd":
        return par
    if kind == "int":
        return max(-par[0], par[1])
    raise ValueError("the sign split needs a signed law")


def spec(k):
    """Everything the protocol fixes for case k."""
    transform, pres, law, one, cell = CASES[k]
    q, n, c = TRANSFORMS[transform]
    b = q.bit_length()
    s = {"transform": transform, "presentation": pres, "law": law, "one_copy": one,
         "cell": cell, "r_on": CELLS[cell], "q": q, "n": n, "c": c, "b": b,
         "slices": -(-b // c), "sub": max(n, SMALLEST_SUBARRAY),
         "adc_bits": (n * (2 ** c - 1)).bit_length()}   # ceil(log2(n (2^c - 1) + 1))
    if pres == "residue":
        s["half"], s["digits"] = None, b
    else:
        s["half"] = largest_magnitude(law).bit_length()
        s["digits"] = 2 * s["half"]
    s["key"] = next(i for i, other in enumerate(CASES)
                    if (other[0], other[1], other[2]) == (transform, pres, law))
    if transform in ("16 points", "4 points"):
        stages, m = 0, 1
        while m < POINTS_OF_A_TRANSFORM:
            m, stages = m * n, stages + 1
        assert m == POINTS_OF_A_TRANSFORM
        s["arrays"], s["runs"] = stages, POINTS_OF_A_TRANSFORM // n
    elif transform == "ML-KEM":
        s["arrays"], s["runs"] = 1, 2           # two halves on one array
    else:
        s["arrays"], s["runs"] = 1, 1
    s["settings"] = dict(COMMON, cellBit=str(c), numRowSubArray=str(s["sub"]),
                         numColSubArray=str(s["sub"]), levelOutput=str(2 ** s["adc_bits"]),
                         resistanceOn=str(s["r_on"]),
                         resistanceOff=str(OFF_OVER_ON * s["r_on"]))
    return s


# ------------------------------------------------------------------- matrices

def bitrev(i, k):
    return int(format(i, f"0{k}b")[::-1], 2)


def root_7681():
    """The primitive 256th root of unity mod 7681 from the smallest base."""
    q = 7681
    for a in range(2, q):
        w = pow(a, (q - 1) // 256, q)
        if pow(w, 128, q) != 1:
            return w
    raise ValueError("no root")


def matrix(transform):
    """W[i, j] with output i = sum_j W[i, j] x_j."""
    q, n, _ = TRANSFORMS[transform]
    if transform == "7681":
        w = root_7681()
        g = [pow(w, i, q) for i in range(n)]
    elif transform == "ML-KEM":
        g = [pow(17, 2 * bitrev(i, 7) + 1, q) for i in range(n)]
    elif transform == "ML-DSA":
        g = [pow(1753, 2 * bitrev(i, 8) + 1, q) for i in range(n)]
    else:
        wr = pow(root_7681(), POINTS_OF_A_TRANSFORM // n, q)
        g = [pow(wr, i, q) for i in range(n)]
    g = np.array(g, dtype=np.int64)
    W = np.ones((n, n), dtype=np.int64)
    for j in range(1, n):
        W[:, j] = W[:, j - 1] * g % q
    return W


def draw(s, k):
    """Vector k of case s: residues, or signed values for the sign split."""
    g = np.random.default_rng((SEED, s["key"], k))
    kind, par = law_kind(s["law"])
    n, q = s["n"], s["q"]
    if kind == "uniform":
        return g.integers(0, q, n)
    if kind == "cbd":
        bits = g.integers(0, 2, (2 * par, n))
        x = bits[:par].sum(0) - bits[par:].sum(0)
    else:
        x = g.integers(par[0], par[1] + 1, n)
    return x % q if s["presentation"] == "residue" else x


# ------------------------------------------------------------------ utilities

def lines_with_ends(path):
    return Path(path).read_bytes().decode("utf-8", errors="replace").splitlines(keepends=True)


def body(line):
    return line.rstrip("\r\n")


def csv_tokens(path):
    """Rows of a comma-separated file as NeuroSim splits them: one per line."""
    lines = Path(path).read_text().split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    return [ln.rstrip("\r").split(",") for ln in lines]


def same_value(a, b):
    a, b = str(a).strip(), str(b).strip()
    try:
        return math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=0.0)
    except ValueError:
        return a.lower() == b.lower()


def lognum(s):
    """A NeuroSim number, printed with 6 significant digits: (value, half width)."""
    v = float(s)
    if v == 0:
        return v, 0.0
    return v, 0.5 * 10 ** (math.floor(math.log10(abs(v))) - 5)


def mean_of(pairs):
    return sum(p[0] for p in pairs) / len(pairs), sum(p[1] for p in pairs) / len(pairs)


def plus(*pairs):
    return sum(p[0] for p in pairs), sum(p[1] for p in pairs)


def iv(pair, scale):
    v, h = pair
    return (v - h) * scale, (v + h) * scale


def product(a, b, scale):
    """Interval of a product of two positive printed values."""
    return (a[0] - a[1]) * (b[0] - b[1]) * scale, (a[0] + a[1]) * (b[0] + b[1]) * scale


def fmt(x, sig):
    return f"{x:.{sig}g}"


def rounds_to(text, lo, hi, sig):
    """Whether text is the value of some x in [lo, hi] to sig significant digits."""
    a, b = fmt(lo, sig), fmt(hi, sig)
    if text in (a, b):
        return True
    try:
        t = float(text)
    except ValueError:
        return False
    return float(a) <= t <= float(b) and fmt(t, sig) == text


def chi2_sf(x, df):
    """Upper tail of the chi-square law (regularised incomplete gamma)."""
    a, x = df / 2.0, x / 2.0
    if x <= 0:
        return 1.0
    lead = math.exp(-x + a * math.log(x) - math.lgamma(a))
    if x < a + 1:
        term = total = 1.0 / a
        ap = a
        for _ in range(1000):
            ap += 1
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        return max(0.0, 1.0 - total * lead)
    tiny = 1e-300
    bb = x + 1 - a
    cc, dd = 1 / tiny, 1 / bb
    h = dd
    for i in range(1, 1000):
        an = -i * (i - a)
        bb += 2
        dd = an * dd + bb
        dd = tiny if abs(dd) < tiny else dd
        cc = bb + an / cc
        cc = tiny if abs(cc) < tiny else cc
        dd = 1 / dd
        h *= dd * cc
        if abs(dd * cc - 1) < 1e-15:
            break
    return lead * h


def chi2_test(observed, expected):
    """Pool neighbouring classes until each expects at least 5; (stat, df, p) or None."""
    pools, acc_o, acc_e = [], 0.0, 0.0
    for o, e in zip(observed, expected):
        acc_o, acc_e = acc_o + o, acc_e + e
        if acc_e >= 5:
            pools.append((acc_o, acc_e))
            acc_o, acc_e = 0.0, 0.0
    if acc_e > 0 and pools:
        o, e = pools[-1]
        pools[-1] = (o + acc_o, e + acc_e)
    if len(pools) < 2:
        return None
    stat = sum((o - e) ** 2 / e for o, e in pools)
    df = len(pools) - 1
    return stat, df, chi2_sf(stat, df)


def binned(values, lo, size, n_bins):
    """Counts and expected counts of integers in [lo, lo + size) in equal bins."""
    edges = [lo + -(-i * size // n_bins) for i in range(n_bins + 1)]
    counts = np.histogram(values, bins=np.array(edges) - 0.5)[0]
    widths = np.diff(edges)
    return counts, widths / size * len(values)


P_MIN = 1e-3     # the counts of a law are implausible below this p value


# ------------------------------------------------------------------- the run

class Report:
    def __init__(self):
        self.lines, self.passed, self.failed = [], 0, 0

    def add(self, ok, item, detail=""):
        line = f"{'PASS' if ok else 'FAIL'}  {item}" + (f": {detail}" if detail else "")
        self.lines.append(line)
        print(line, flush=True)
        if ok:
            self.passed += 1
        else:
            self.failed += 1

    def note(self, text):
        line = f"NOTE  {text}"
        self.lines.append(line)
        print(line, flush=True)

    def run(self, item, fn):
        try:
            ok, detail = fn()
        except Exception as exc:                    # a broken file is a failure, not a crash
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        self.add(ok, item, detail)
        return ok


def neurosim_folder(path):
    p = Path(path)
    if (p / "Inference_pytorch" / "NeuroSIM").is_dir():
        return p / "Inference_pytorch" / "NeuroSIM"
    if (p / "Param.cpp").is_file():
        return p
    raise FileNotFoundError(f"no NeuroSIM folder under {path}")


def git_head(folder):
    """(commit, git top) of the checkout holding folder, reading .git directly."""
    for top in [folder] + list(folder.parents)[:4]:
        g = top / ".git"
        if g.is_dir():
            head = (g / "HEAD").read_text().strip()
            if not head.startswith("ref:"):
                return head, top
            ref = head.split(None, 1)[1]
            if (g / ref).is_file():
                return (g / ref).read_text().strip(), top
            packed = g / "packed-refs"
            if packed.is_file():
                for ln in packed.read_text().splitlines():
                    if ln.endswith(" " + ref):
                        return ln.split()[0], top
            return None, top
    return None, None


# ------------------------------------------------------- 1. the source changes

def setting_index(lines, start, end, key):
    pat = re.compile(rf"^\s*{re.escape(key)}\s*=\s*([^;]*);")
    return [i for i in range(start, end) if pat.match(lines[i])]


def check_param(copy, ref, written):
    """The written settings with their values, the kept ones untouched, nothing else."""
    cl, rl = lines_with_ends(copy), lines_with_ends(ref)
    if len(cl) != len(rl):
        return False, f"{len(cl)} lines against {len(rl)} in the checkout"
    start = next(i for i, ln in enumerate(rl) if "Param::Param()" in ln)
    end = next(i for i, ln in enumerate(rl) if "Initialization of parameters NO need to modify" in ln)
    problems, changed = [], set()
    for key, want in list(written.items()) + list(KEPT.items()):
        idx, ridx = setting_index(cl, start, end, key), setting_index(rl, start, end, key)
        if len(idx) != 1 or idx != ridx:
            problems.append(f"{key} found {len(idx)} times")
            continue
        i = idx[0]
        pat = re.compile(rf"^(\s*{re.escape(key)}\s*=\s*)([^;]*)(;.*)$", re.S)
        got = pat.match(cl[i]).group(2)
        if not same_value(got, want):
            problems.append(f"{key} = {got.strip()} (protocol {want})")
        if key in written:
            changed.add(i)
            rm = pat.match(rl[i])
            if rm.group(1) + got + rm.group(3) != cl[i]:
                problems.append(f"line {i + 1} changed beyond the value of {key}")
    other = [i + 1 for i in range(len(rl)) if i not in changed and rl[i] != cl[i]]
    if other:
        problems.append(f"other lines or line ends changed: {other[:8]}")
    if problems:
        return False, "; ".join(problems)
    return True, (f"{len(written)} settings written, {len(KEPT)} kept as the protocol says, "
                  f"nothing else changed, line ends kept")


PRINT = re.compile(r'^\s*std::cout\s*<<\s*"Area of one subarray with its periphery: "\s*<<\s*'
                   r'subArray->usedArea\s*\*\s*1e12\s*<<\s*"um\^2"\s*<<\s*std::endl;\r?\n$')


def check_processing_unit(copy, ref):
    """One line inserted that prints subArray->usedArea, after the area is computed."""
    cl, rl = lines_with_ends(copy), lines_with_ends(ref)
    if len(cl) != len(rl) + 1:
        return False, f"{len(cl) - len(rl)} lines added, not 1"
    i = next((k for k in range(len(rl)) if cl[k] != rl[k]), len(rl))
    if cl[i + 1:] != rl[i:]:
        return False, "more than one line changed"
    line = cl[i]
    if not PRINT.match(line):
        return False, f"line {i + 1} is not the print of the area: {body(line).strip()[:80]}"
    if not line.endswith("\r\n") and rl[0].endswith("\r\n"):
        return False, "line end not CRLF"
    func = next(k for k in range(len(rl)) if rl[k].startswith("vector<double> ProcessingUnitCalculateArea("))
    ret = next(k for k in range(func, len(rl)) if "return areaResults;" in rl[k])
    area = next(k for k in range(func, ret) if "subArray->CalculateArea();" in rl[k])
    if not area < i <= ret:
        return False, f"line {i + 1} not inside ProcessingUnitCalculateArea after the area"
    return True, f"one line at {i + 1} prints subArray->usedArea in um^2, nothing else changed"


DUP = re.compile(r"^(\s*)actualDup(Row|Col) = floor\(.*\)==0\? 1:floor\(.*\);(\r?\n)$")


def expected_chip(ref):
    out, count = [], 0
    for ln in lines_with_ends(ref):
        m = DUP.match(ln)
        if m:
            count += 1
            ln = f"{m.group(1)}actualDup{m.group(2)} = 1;{m.group(3)}"
        out.append(ln)
    if count != 6:
        raise ValueError(f"{count} duplication lines in the checkout, not 6")
    return "".join(out)


def expected_subarray(ref):
    """The six integer quotients of the shift-adds made real ones."""
    text = Path(ref).read_bytes().decode("utf-8", errors="replace")
    if text.count(QUOTIENT[0]) != 6:
        raise ValueError(f"{text.count(QUOTIENT[0])} quotients in the checkout, not 6")
    return text.replace(*QUOTIENT)


def expected_htree(ref):
    """The interconnect counts its clock periods at the clock of the run."""
    text = Path(ref).read_bytes().decode("utf-8", errors="replace")
    if text.count(HTREE[0]) != 1:
        raise ValueError(f"{text.count(HTREE[0])} places in HTree.cpp, not 1")
    return text.replace(*HTREE)


def find_one(lines, start, end, text, strip=False):
    hits = [i for i in range(start, end)
            if (body(lines[i]).strip() == text if strip else text in lines[i])]
    if len(hits) != 1:
        raise ValueError(f"'{text[:50]}' found {len(hits)} times")
    return hits[0]


def expected_tile(ref):
    """The branch without duplication as the protocol corrects it."""
    lines = lines_with_ends(ref)
    branch = find_one(lines, 0, len(lines), "// no duplication --> tell PE to further partition")
    stop = next(i for i in range(branch, len(lines)) if "if(!CalculateclkFreq){" in lines[i])
    test = find_one(lines, branch, stop, "if ( (i*peSize < weightMatrixRow) && (j*peSize < weightMatrixCol) ) {", strip=True)
    call = find_one(lines, test, stop, "ProcessingUnitCalculatePerformance(")
    brace = next(i for i in range(call, stop) if body(lines[i]).strip() == "}")
    last_sum = find_one(lines, brace, stop, "*coreEnergyOther += peEnergyOther;")
    acc = find_one(lines, last_sum, stop, "accumulationCM->CalculateLatency(")
    block = lines[acc:acc + 6]
    wants = ["accumulationCM->CalculateLatency(", "accumulationCM->CalculatePower(",
             "*readLatency += accumulationCM->readLatency;",
             "*readDynamicEnergy += accumulationCM->readDynamicEnergy;",
             "*coreLatencyAccum += accumulationCM->readLatency;",
             "*coreEnergyAccum += accumulationCM->readDynamicEnergy;"]
    if not all(w in ln for w, ln in zip(wants, block)):
        raise ValueError("the adder tree of the branch is not six lines")
    eol = "\r\n" if lines[acc].endswith("\r\n") else "\n"
    indent = re.match(r"\s*", lines[acc]).group(0)
    guard = [f"{indent}if (ceil((double)weightMatrixRow/(double)peSize) > 1) {{{eol}"]
    guard += ["\t" + ln for ln in block] + [f"{indent}}}{eol}"]
    # the sums move inside the test: its closing brace goes after the last sum
    out = (lines[:brace] + lines[brace + 1:last_sum + 1] + [lines[brace]]
           + lines[last_sum + 1:acc] + guard + lines[acc + 6:])
    return "".join(out)


def line_ends(text):
    crlf = text.count("\r\n")
    return "CRLF" if crlf and crlf == text.count("\n") else "LF" if not crlf else "mixed"


def check_exact(copy, expected, what):
    got = Path(copy).read_bytes().decode("utf-8", errors="replace")
    if got == expected:
        return True, what
    ends = ("" if line_ends(got) == line_ends(expected) else
            f"line ends are {line_ends(got)} where the checkout has {line_ends(expected)}")
    if got.replace("\r\n", "\n") == expected.replace("\r\n", "\n"):
        return False, f"the changes as the protocol says, but the {ends}"
    a, b = got.splitlines(), expected.splitlines()
    i = next((k for k in range(min(len(a), len(b))) if a[k] != b[k]), min(len(a), len(b)))
    return False, (f"differs from the expected text at line {i + 1}: "
                   f"{a[i].strip()[:70] if i < len(a) else 'end'}" + (f"; {ends}" if ends else ""))


def check_untouched_sources(build, ref_folder, n_cases):
    problems = []
    ref_names = {p.name for p in ref_folder.iterdir() if p.is_file()}
    for k in range(n_cases):
        folder = build / f"case_{k:02d}" / "NeuroSIM"
        for name in sorted(ref_names - CHANGED):
            p = folder / name
            if not p.is_file() or p.read_bytes() != (ref_folder / name).read_bytes():
                problems.append(f"case {k:02d} {name}")
        extra = [p.name for p in folder.iterdir()
                 if p.is_file() and p.name not in ref_names
                 and not (p.suffix == ".o" or p.name in BUILT)]
        problems += [f"case {k:02d} extra {e}" for e in extra]
    if problems:
        return False, "; ".join(problems[:10])
    return True, f"{n_cases} copies, every file but {', '.join(sorted(CHANGED))} as in the checkout"


def supply_volts(ref_folder):
    """The supplies of NeuroSim's 130 nm technology, for every transistor roadmap."""
    text = "".join(body(ln) + "\n" for ln in lines_with_ends(ref_folder / "Technology.cpp"))
    start = text.index("featureSizeInNano == 130")
    nxt = text.find("featureSizeInNano ==", start + 10)
    block = text[start:nxt if nxt > 0 else None]
    return sorted(set(re.findall(r"vdd\s*=\s*([\d.]+)", block)))


def check_access_transistor(ref_folder, cells):
    """The constants that size the access transistor of a cell, as the source has
    them, and its width in feature sizes for each cell."""
    tech = "".join(body(ln) + "\n" for ln in lines_with_ends(ref_folder / "Technology.cpp"))
    start = tech.index("featureSizeInNano == 130")
    block = tech[start:tech.find("featureSizeInNano ==", start + 10)]
    lp = block[block.index("deviceRoadmap == LSTP"):]
    got = {}
    for key, pat in (("effectiveResistanceMultiplier", r"effectiveResistanceMultiplier\s*=\s*([\d.]+)"),
                     ("vdd", r"\bvdd\s*=\s*([\d.]+)"),
                     ("currentOnNmos[0]", r"currentOnNmos\[0\]\s*=\s*([\d.]+)")):
        got[key] = float(re.search(pat, lp).group(1))
    const = (ref_folder / "constant.h").read_text()
    for key in ("LINEAR_REGION_RATIO", "IR_DROP_TOLERANCE"):
        got[key] = float(re.search(rf"#define\s+{key}\s+([\d.]+)", const).group(1))
    sub = (ref_folder / "SubArray.cpp").read_text()
    formula = (ref_folder / "formula.cpp").read_text()
    param = (ref_folder / "Param.cpp").read_text()
    texts = [
        (sub, "cell.resCellAccess = cell.resistanceOn * IR_DROP_TOLERANCE;"),
        (sub, "cell.widthAccessCMOS = CalculateOnResistance(((tech.featureSize <= 14*1e-9)? 2:1)*tech.featureSize, "
              "NMOS, inputParameter.temperature, tech) * LINEAR_REGION_RATIO / cell.resCellAccess;"),
        (formula, "r = tech.effectiveResistanceMultiplier * tech.vdd / (tech.currentOnNmos[tempIndex] * widthEff);"),
        (param, "temp = 300;"),
    ]
    absent = [txt[:40] for src, txt in texts if txt not in src]
    want = {"effectiveResistanceMultiplier": 1.54, "vdd": 1.3, "currentOnNmos[0]": 300.70,
            "LINEAR_REGION_RATIO": 0.20, "IR_DROP_TOLERANCE": 0.25}
    wrong = [f"{k} {got[k]} (not {v})" for k, v in want.items() if got[k] != v]
    if absent or wrong:
        return False, "; ".join(wrong + [f"no '{a}'" for a in absent])
    # currentOn in uA/um = A/m, the feature size 130 nm, a width in feature sizes
    r_feature = got["effectiveResistanceMultiplier"] * got["vdd"] / (got["currentOnNmos[0]"] * 130e-9)
    widths = {name: r_feature * got["LINEAR_REGION_RATIO"] / (r_on * got["IR_DROP_TOLERANCE"])
              for name, r_on in cells.items()}
    return True, ("130 nm LP: 1.54, 1.3 V, 300.70 uA/um; 0.20 and 0.25 in constant.h; width "
                  + ", ".join(f"{w:.3g} F at {cells[n] / 1e3:g} kOhm" for n, w in widths.items()))


def check_supply(ref_folder):
    vdd = supply_volts(ref_folder)
    return vdd == ["1.3"], f"130 nm technology, vdd {', '.join(vdd)} V"


# ---------------------------------------------------------------- 2. weights

def check_network(path, n):
    rows = [r for r in csv_tokens(path) if any(x.strip() for x in r)]
    want = ["1", "1", str(n), "1", "1", str(n), "0", "1"]
    ok = len(rows) == 1 and [x.strip() for x in rows[0]] == want
    return ok, (f"one layer of {n} inputs and {n} outputs" if ok
                else f"{len(rows)} layer(s): {rows[:2]}")


def neurosim_weights(path, b):
    """The integers NeuroSim makes of weight.csv, and the largest rounding offset."""
    rows = csv_tokens(path)
    widths = {len(r) for r in rows}
    if len(widths) != 1:
        raise ValueError(f"rows of {sorted(widths)} entries")
    f = np.array([[float(x) for x in r] for r in rows])
    top = 2.0 ** b
    newdata = (top - 0.0) / (1.0 - (-1.0)) * (f - 1.0) + top
    value = np.trunc(np.where(newdata >= 0, newdata + 0.5, newdata - 0.5)).astype(np.int64)
    return value, float(np.abs(newdata - value).max())


def check_weights(path, s, W):
    value, offset = neurosim_weights(path, s["b"])
    n = s["n"]
    if value.shape != (n, n):
        return False, f"{value.shape[0]} x {value.shape[1]} entries, not {n} x {n}"
    if value.min() < 0 or value.max() >= 2 ** s["b"]:
        return False, f"values outside {s['b']} bits"
    wrong = int((value != W.T).sum())
    if wrong:
        r, c = np.argwhere(value != W.T)[0]
        hint = " (the file holds W with rows as outputs)" if np.array_equal(value, W) else ""
        return False, (f"{wrong} entries wrong, first at row {r}, column {c}: "
                       f"{value[r, c]} for {W.T[r, c]}{hint}")
    return True, (f"{n} x {n} residues mod {s['q']} exact, row j = input, column i = output; "
                  f"largest rounding offset {offset:.2g}")


# ----------------------------------------------------------------- 3. inputs

def digit_value(bits):
    """Least significant digit first."""
    weights = np.array([1 << i for i in range(bits.shape[1])], dtype=object)
    return np.array([int(np.dot(row.astype(object), weights)) for row in bits], dtype=object)


def read_inputs(path):
    rows = csv_tokens(path)
    widths = {len(r) for r in rows}
    if len(widths) != 1:
        raise ValueError(f"rows of {sorted(widths)} digits")
    a = np.array([[float(x) for x in r] for r in rows])
    if not np.isin(a, (0.0, 1.0)).all():
        raise ValueError("a digit other than 0 or 1")
    return a.astype(np.int64)


def input_values(a, s):
    """The residues or signed values of the rows, and the invalid rows."""
    kind, par = law_kind(s["law"])
    q, bad = s["q"], []
    if s["presentation"] == "residue":
        v = digit_value(a)
        if kind == "uniform":
            return v, [i for i, x in enumerate(v) if x >= q]
        lo, hi = (-par, par) if kind == "cbd" else par
        return v, [i for i, r in enumerate(v) if hi < r < q + lo or r >= q]
    h = s["half"]
    pos, neg = digit_value(a[:, :h]), digit_value(a[:, h:])
    x = pos - neg
    lo, hi = (-par, par) if kind == "cbd" else par
    for i in range(len(x)):
        if (pos[i] and neg[i]) or not lo <= x[i] <= hi:
            bad.append(i)
    return x, bad


def signed(v, s):
    """Residues of a signed law back to their signed values."""
    if s["presentation"] == "residue" and law_kind(s["law"])[0] != "uniform":
        return np.array([r if r <= s["q"] // 2 else r - s["q"] for r in v], dtype=object)
    return v


def law_counts(x, s):
    """Observed and expected counts under the law, and a short summary."""
    kind, par = law_kind(s["law"])
    n = len(x)
    xs = np.array([int(v) for v in x], dtype=np.int64)
    if kind == "cbd":
        support = list(range(-par, par + 1))
        prob = [math.comb(2 * par, v + par) / 4 ** par for v in support]
    elif kind == "int" and par[1] - par[0] <= 20:
        support = list(range(par[0], par[1] + 1))
        prob = [1 / len(support)] * len(support)
    else:
        lo, size = (0, s["q"]) if kind == "uniform" else (par[0], par[1] - par[0] + 1)
        bins = max(2, min(16, n // 16))
        obs, exp = binned(xs, lo, size, bins)
        return obs, exp, f"values {xs.min()} to {xs.max()}, {bins} equal bins {[int(o) for o in obs]}"
    obs = np.array([(xs == v).sum() for v in support])
    exp = np.array(prob) * n
    return obs, exp, "counts " + " ".join(f"{v}:{o}" for v, o in zip(support, obs))


def check_inputs(layer, s):
    """All vectors: shape, validity, the law over the pooled values, the seeds."""
    names = sorted(p.name for p in layer.iterdir() if p.name.startswith("input"))
    want = [f"input_{k}.csv" for k in range(INPUTS)]
    if names != sorted(want):
        return False, f"input files {names}"
    values, problems, reproduced, vectors = [], [], 0, []
    for k in range(INPUTS):
        a = read_inputs(layer / f"input_{k}.csv")
        if a.shape != (s["n"], s["digits"]):
            problems.append(f"input_{k}: {a.shape[0]} x {a.shape[1]}, not {s['n']} x {s['digits']}")
            continue
        x, bad = input_values(a, s)
        if bad:
            both = [i for i in bad if s["presentation"] == "sign split"
                    and a[i, :s["half"]].any() and a[i, s["half"]:].any()]
            what = f"{len(both)} with both halves set, " if both else ""
            problems.append(f"input_{k}: {len(bad)} invalid rows ({what}first row {bad[0]})")
            continue
        vectors.append(a.tobytes())
        values.extend(signed(x, s))
        if np.array_equal(np.array([int(v) for v in x]), draw(s, k)):
            reproduced += 1
    if problems:
        return False, "; ".join(problems[:4])
    if len(set(vectors)) != INPUTS:
        return False, "two of the vectors are the same"
    obs, exp, summary = law_counts(values, s)
    test = chi2_test(obs, exp)
    stat, df, p = test if test else (0.0, 0, 1.0)
    form = "residues" if s["presentation"] == "residue" else f"sign split of {s['half']} digits"
    detail = (f"{INPUTS} x {s['n']} {form}, {s['law']}; {summary}"
              + (f"; chi2 {stat:.1f} on {df} df, p {p:.3g}" if test else "")
              + f"; {reproduced} of {INPUTS} from seeds ({SEED}, {s['key']}, k)")
    return p >= P_MIN and reproduced == INPUTS, detail


def ones_share(layer):
    a = np.concatenate([read_inputs(layer / f"input_{k}.csv").ravel() for k in range(INPUTS)])
    return int(a.sum()), a.size


# --------------------------------------------------------------- 4. the logs

NUM = r"([-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?)"
PARTS = {"adc": r"ADC \(or S/As and precharger for SRAM\)",
         "accum": r"Accumulation Circuits \([^)]*\)",
         "other": r"Other Peripheries \([^)]*\)"}


def after_header(lines, header, pattern):
    i = next(k for k, ln in enumerate(lines) if header in ln)
    for ln in lines[i + 1:]:
        m = re.search(pattern, ln)
        if m:
            return m.group(1)
    raise ValueError(f"nothing after {header}")


def split_runs(path):
    """The NeuroSim runs of one log, by input."""
    text = Path(path).read_text()
    parts = re.split(r"^======== input (\d+) ========\n", text, flags=re.M)
    if parts[0].strip():
        raise ValueError("text before the first input")
    ks = [int(k) for k in parts[1::2]]
    if ks != list(range(INPUTS)):
        raise ValueError(f"runs for inputs {ks}")
    return parts[2::2]


def parse_run(text):
    lines = text.splitlines()
    if "Hardware Performance Done" not in text:
        raise ValueError("run incomplete")
    out = {}
    m = re.search(r"Desired Conventional Mapped Tile Storage Size: (\d+)x(\d+)", text)
    out["tile"] = (int(m.group(1)), int(m.group(2)))
    m = re.search(r"User-defined SubArray Size: (\d+)x(\d+)", text)
    out["sub"] = (int(m.group(1)), int(m.group(2)))
    out["tiles"] = float(after_header(lines, "# of tile used", r"layer1: " + NUM))
    out["copies"] = float(after_header(lines, "Speed-up of each layer", r"layer1: " + NUM))
    out["utilization"] = lognum(after_header(lines, "Utilization of each layer", r"layer1: " + NUM))
    areas = set(re.findall(r"Area of one subarray with its periphery: " + NUM + "um\\^2", text))
    if len(areas) != 1:
        raise ValueError(f"subarray areas {sorted(areas)}")
    out["subarray_area"] = lognum(areas.pop())
    head, summary = text.split("------------------------------ Summary", 1)

    def get(src, pattern):
        m = re.search(pattern, src)
        if not m:
            raise ValueError(f"no line {pattern}")
        return lognum(m.group(1))

    out["chip_area"] = get(summary, r"ChipArea : " + NUM + "um")
    out["array_area"] = get(summary, r"Chip total CIM array : " + NUM + "um")
    out["adc_area"] = get(summary, r"Total ADC \(or S/As and precharger for SRAM\) Area on chip : " + NUM)
    out["accum_area"] = get(summary, r"Total Accumulation Circuits \([^)]*\) on chip : " + NUM)
    out["clock"] = get(summary, r"Chip clock period is: " + NUM + "ns")
    out["latency"] = get(summary, r"Chip layer-by-layer readLatency \(per image\) is: " + NUM + "ns")
    out["energy"] = get(summary, r"Chip total readDynamicEnergy is: " + NUM + "pJ")
    out["buffer_latency"] = get(summary, r"Chip buffer readLatency is: " + NUM + "ns")
    out["ic_latency"] = get(summary, r"Chip ic readLatency is: " + NUM + "ns")
    out["leakage"] = get(summary, r"Chip total leakage Power is: " + NUM + "uW")
    out["energy_text"] = [re.search(r"Chip total readDynamicEnergy is: (\S+)", summary).group(1)]
    for key, label in PARTS.items():
        lat = r"-+ " + label + r" readLatency is : " + NUM + "ns"
        en = r"-+ " + label + r" readDynamicEnergy is : " + NUM + "pJ"
        out[f"{key}_latency"], out[f"{key}_energy"] = get(summary, lat), get(summary, en)
        out["energy_text"].append(re.search(r"-+ " + label + r" readDynamicEnergy is : (\S+)", summary).group(1))
        # one layer: the layer breakdown equals the chip breakdown
        if get(head, lat) != out[f"{key}_latency"] or get(head, en) != out[f"{key}_energy"]:
            raise ValueError(f"layer and chip {key} breakdown differ")
    return out


def parse_case(path):
    """The eight runs of a case: all but the energies must be the same."""
    texts = split_runs(path)
    # the run time of NeuroSim is the machine's, not a result
    keep = [[ln for ln in t.splitlines() if "Energy" not in ln and "Run-time of NeuroSim" not in ln]
            for t in texts]
    differ = [k for k in range(1, INPUTS) if keep[k] != keep[0]]
    if differ:
        line = next(a for a, b in zip(keep[0], keep[differ[0]]) if a != b)
        raise ValueError(f"inputs {differ} differ from input 0 beyond the energies, e.g. '{line[:60]}'")
    runs = [parse_run(t) for t in texts]
    out = dict(runs[0])
    for key in ("energy", "adc_energy", "accum_energy", "other_energy"):
        out[f"{key}_runs"] = [r[key] for r in runs]
        out[key] = mean_of(out[f"{key}_runs"])
    out["energy_texts"] = [r["energy_text"] for r in runs]
    return out


def recompute_row(s, log, ones):
    """Expected array.csv row: {column: exact text} or {column: (lo, hi)}."""
    n, sub = s["n"], s["sub"]
    tile = log["tile"][0]
    tiles, copies = int(log["tiles"]), int(log["copies"])
    placed = tiles * (tile // sub) ** 2
    used = copies * -(-n // sub) * -(-(n * s["slices"]) // sub)
    conv = n * s["slices"] * s["digits"]
    e_runs = log["energy_runs"]
    low = min(e_runs, key=lambda p: p[0])
    high = max(e_runs, key=lambda p: p[0])
    row = {
        "points": str(n), "q": str(s["q"]), "presentation": s["presentation"],
        "law": s["law"], "cell": s["cell"], "r_on_ohm": str(s["r_on"]),
        "weight_bits": str(s["b"]), "cell_bits": str(s["c"]), "slices": str(s["slices"]),
        "subarray": f"{sub}x{sub}", "input_digits": str(s["digits"]),
        "converter_bits": str(s["adc_bits"]), "one_copy": str(s["one_copy"]),
        "copies": str(copies), "tiles": str(tiles), "conversions": str(conv),
        "ones_in_input": f"{ones[0] / ones[1]:.4f}",
        "subarrays_placed": str(placed), "subarrays_used": str(used),
        "chip_area_mm2": iv(log["chip_area"], 1e-6),
        "subarray_area_mm2": iv(log["subarray_area"], 1e-6),
        "used_subarrays_area_mm2": iv(log["subarray_area"], 1e-6 * used),
        "outside_subarrays_area_mm2": ((log["chip_area"][0] - log["chip_area"][1]
                                        - placed * (log["subarray_area"][0] + log["subarray_area"][1])) * 1e-6,
                                       (log["chip_area"][0] + log["chip_area"][1]
                                        - placed * (log["subarray_area"][0] - log["subarray_area"][1])) * 1e-6),
        "tile_cell_array_area_mm2": iv(log["array_area"], 1e-6),
        "tile_converter_area_mm2": iv(log["adc_area"], 1e-6),
        "tile_accumulation_area_mm2": iv(log["accum_area"], 1e-6),
        "clock_ns": iv(log["clock"], 1.0),
        "latency_ns": iv(log["latency"], 1.0),
        "adc_latency_ns": iv(log["adc_latency"], 1.0),
        "accumulation_latency_ns": iv(log["accum_latency"], 1.0),
        "other_latency_ns": iv(log["other_latency"], 1.0),
        "buffer_latency_ns": iv(log["buffer_latency"], 1.0),
        "ic_latency_ns": iv(log["ic_latency"], 1.0),
        "energy_nJ": iv(log["energy"], 1e-3),
        "energy_min_nJ": iv(low, 1e-3),
        "energy_max_nJ": iv(high, 1e-3),
        "adc_energy_nJ": iv(log["adc_energy"], 1e-3),
        "accumulation_energy_nJ": iv(log["accum_energy"], 1e-3),
        "other_energy_nJ": iv(log["other_energy"], 1e-3),
        "pJ_per_conversion": iv(log["energy"], 1.0 / conv),
        "adc_pJ_per_conversion": iv(log["adc_energy"], 1.0 / conv),
        "adc_fJ_per_conversion_step": iv(log["adc_energy"], 1e3 / conv / 2 ** s["adc_bits"]),
        "leakage_uW": iv(log["leakage"], 1.0),
        # uW x ns = fJ
        "leakage_over_latency_nJ": product(log["leakage"], log["latency"], 1e-6),
    }
    return row, {"placed": placed, "used": used, "conv": conv, "tile": tile,
                 "tiles": tiles, "copies": copies}


def sig_of(col):
    if col in SIG4:
        return 4
    if col in SIG5:
        return 5
    if col in SIG6:
        return 6
    raise KeyError(f"no rounding known for {col}")


def compare(expected, got):
    bad = []
    for col, want in expected.items():
        text = got.get(col)
        if text is None:
            bad.append(f"{col} missing")
        elif isinstance(want, str):
            if not (text == want or (col == "r_on_ohm" and same_value(text, want))):
                bad.append(f"{col} {text} (expected {want})")
        else:
            lo, hi = want
            sig = sig_of(col)
            if not rounds_to(text, lo, hi, sig):
                bad.append(f"{col} {text} (from the logs {fmt((lo + hi) / 2, sig)})")
    return bad


def check_array_row(s, log, row, ones):
    exp, aux = recompute_row(s, log, ones)
    bad = compare(exp, row)
    extra = set(row) - set(exp) - {"case", "settings"}
    if extra:
        bad.append(f"columns not checked: {sorted(extra)}")
    if log["sub"] != (s["sub"], s["sub"]):
        bad.append(f"NeuroSim subarray {log['sub']}")
    if s["one_copy"] and aux["copies"] != 1:
        bad.append(f"{aux['copies']} copies for one copy")
    if not s["one_copy"] and aux["copies"] < 2:
        bad.append("one copy where NeuroSim should place copies")
    util = aux["copies"] * s["n"] * s["n"] * s["slices"] / (aux["tiles"] * aux["tile"] ** 2)
    v, h = log["utilization"]
    if abs(util - v) > h + 1e-12:
        bad.append(f"utilization {v} against {util:.6g} for {s['slices']} slices")
    parts_l = [log[f"{p}_latency"] for p in PARTS]
    total, slack = sum(p[0] for p in parts_l), sum(p[1] for p in parts_l) + log["latency"][1]
    if abs(total - log["latency"][0]) > slack:
        bad.append(f"latency parts sum to {total:.6g} ns, total {log['latency'][0]:.6g}")
    for k, runs in enumerate(zip(*[log[f"{p}_energy_runs"] for p in PARTS])):
        total, slack = sum(p[0] for p in runs), sum(p[1] for p in runs) + log["energy_runs"][k][1]
        if abs(total - log["energy_runs"][k][0]) > slack:
            bad.append(f"input {k}: energy parts sum to {total:.6g} pJ")
    settings = dict(kv.split("=", 1) for kv in row.get("settings", "").split())
    if set(settings) != set(s["settings"]) or not all(
            same_value(settings[k], v) for k, v in s["settings"].items()):
        bad.append(f"settings column {row.get('settings')}")
    if bad:
        return False, "; ".join(bad)
    return True, (f"{len(exp)} columns from the {INPUTS} runs; {aux['copies']} copy(ies), "
                  f"{aux['used']} of {aux['placed']} subarrays, {aux['conv']} conversions")


def check_per_transform(s, log, prow):
    a, r = s["arrays"], s["runs"]
    _, aux = recompute_row(s, log, (0, 1))
    exp = {
        "arrays": str(a), "runs_per_array": str(r),
        "energy_per_transform_nJ": iv(log["energy"], 1e-3 * a * r),
        "adc_per_transform_nJ": iv(log["adc_energy"], 1e-3 * a * r),
        "accumulation_per_transform_nJ": iv(log["accum_energy"], 1e-3 * a * r),
        "other_per_transform_nJ": iv(log["other_energy"], 1e-3 * a * r),
        "time_per_transform_ns": iv(log["latency"], r),
        "converters_and_accumulation_ns": iv(plus(log["adc_latency"], log["accum_latency"]), r),
        "latency_of_a_transform_ns": iv(log["latency"], a * r),
        "conversions_per_transform": str(a * r * aux["conv"]),
        "used_subarrays_area_mm2": iv(log["subarray_area"], 1e-6 * a * aux["used"]),
    }
    bad = compare(exp, prow)
    extra = set(prow) - set(exp) - {"case"}
    if extra:
        bad.append(f"columns not checked: {sorted(extra)}")
    if bad:
        return False, "; ".join(bad)
    return True, f"{a} array(s) x {r} run(s), from the unrounded log values"


# --------------------------------------------------------------- 5. the Record

UNITS = {"kΩ": Decimal(1000), "µW": Decimal("1e-6"), "μW": Decimal("1e-6"),
         "nJ": Decimal(1000),      # tables in pJ
         "µm": Decimal(1000), "μm": Decimal(1000)}    # NeuroSim's feature size in nm
# SI factors of the units an arithmetic expression of the Record may carry
SI = {"": 1.0, "V": 1.0, "µA/µm": 1.0, "μA/μm": 1.0, "µm": 1e-6, "μm": 1e-6, "nm": 1e-9,
      "kΩ": 1e3, "Ω": 1.0, "µW": 1e-6, "μW": 1e-6, "ns": 1e-9, "pJ": 1e-12, "µS": 1e-6}
COMPUTED = re.compile(r"\((\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)\)\^(\d+)\s*=\s*(\d+(?:\.\d+)?)")
# a converter power linear in its bits b for (b + 1) ns, as the Record states it
CONVERTER = re.compile(r"\((\d+(?:\.\d+)?) b \+ (\d+(?:\.\d+)?)\) [µμ]W for \(b \+ 1\) ns")


def numbers_of(text):
    pool = set()
    for tok in re.findall(r"\d+(?:\.\d+)?(?:e[-+]?\d+)?", text):
        try:
            pool.add(Decimal(tok))
        except InvalidOperation:
            pass
    return pool


def number_pool(paths):
    pool = set()
    for p in paths:
        pool |= numbers_of(Path(p).read_text())
    return pool


def r4_files(protocol_text):
    """Files of the repository that R4 names as sources of the Record."""
    line = next(ln for ln in protocol_text.splitlines() if ln.lstrip("- ").startswith("R4"))
    return {n for n in re.findall(r"`([^`]*)`", line) if "/" in n and not n.endswith("README.md")}


def source_pool(name, ref_folder, synth, top, allowed):
    """Numbers of a source the Record names: a NeuroSim file at the commit, a
    file of the repository that R4 names, or the voltages of a library file
    named in synth/README.md (with its SHA-256)."""
    p = ref_folder / name
    if p.is_file():
        return number_pool([p]), name
    if name in allowed and (top / name).is_file():
        return number_pool([top / name]), name
    readme = synth / "README.md"
    if not readme.is_file() or name not in readme.read_text():
        return None, None
    libs = sorted(q for q in synth.rglob(name + "*") if q.is_file())
    if not libs:
        raise FileNotFoundError(f"{name} named in synth/README.md but not in synth/")
    lib = libs[0]
    if hashlib.sha256(lib.read_bytes()).hexdigest() not in readme.read_text():
        raise ValueError(f"{lib.name}: SHA-256 not the one of synth/README.md")
    volts = set()
    with open(lib, errors="replace") as f:
        for ln in f:
            if ln.lstrip().startswith("cell ("):
                break                       # the header holds the voltages
            if "nom_voltage" in ln or "voltage_map" in ln:
                volts |= {Decimal(x) for x in re.findall(r"\d+\.\d+", ln)}
    return volts, lib.name


def record_items(protocol_text):
    """The bullets of the Record, a table with the bullet before it, as sentences."""
    rec = protocol_text.split("## Record", 1)[1]
    nxt = rec.find("\n## ")
    rec = rec if nxt < 0 else rec[:nxt]
    items = [it for it in re.split(r"\n(?=- )", rec) if it.strip()]
    return [(it, [s for s in re.split(r"(?<=[.;])\s+", it) if s.strip()]) for it in items]


def expressions(sentence):
    """Arithmetic the Record writes out after a colon in parentheses, as
    "1.54 x 1.3 V / (300.7 µA/µm x 0.13 µm) x 0.2 / 10 kΩ": (text, value)."""
    out = []
    for m in re.finditer(r"\([^()]*?:\s*((?:[^()]|\([^()]*\))+)\)", sentence):
        text = m.group(1).strip()
        if not re.search(r"\s[x/]\s", text):
            continue
        code = []
        for part in re.split(r"(\(|\)|\s+x\s+|\s+/\s+)", text):
            part = part.strip()
            if not part:
                continue
            if part in ("(", ")", "/"):
                code.append(part)
            elif part == "x":
                code.append("*")
            else:
                q = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(\S*)", part)
                if not q or q.group(2) not in SI:
                    code = None
                    break
                code.append(repr(float(q.group(1)) * SI[q.group(2)]))
        if code:
            tree = ast.parse(" ".join(code), mode="eval")
            if all(isinstance(n, (ast.Expression, ast.BinOp, ast.Constant, ast.Mult, ast.Div))
                   for n in ast.walk(tree)):
                out.append((text, Decimal(repr(eval(compile(tree, "<record>", "eval"), {"__builtins__": {}})))))
    return out


def record_tokens(sentence):
    """Numbers as written, with a unit the tables do not use and whether the
    text gives them as a ratio ("times") or a change in per cent; and the
    computed values (a/b)^e = c."""
    computed = [m.groups() for m in COMPUTED.finditer(sentence)]
    t = COMPUTED.sub(lambda m: f" {m.group(1)} , {m.group(2)} ", sentence)
    t = re.sub(r"`[^`]*`", " ", t)
    t = re.sub(r"\b(?:CBD|uniform)\([^)]*\)", " ", t)
    t = re.sub(r"\bE\d+(?:\.\d+)?\b", " ", t)
    t = re.sub(r"\bcase \d+\b", " ", t)
    t = re.sub(r"\b\d{1,2}:\d{2}\b", " ", t)
    kinds = {}
    for m in re.finditer(r"(\d+(?:\.\d+)?)(?:\s+and\s+(\d+(?:\.\d+)?))?\s+times\b", t):
        for g in (1, 2):
            if m.group(g):
                kinds[m.start(g)] = "times"
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*%", t):
        kinds[m.start(1)] = "%"
    out = []
    # a space groups thousands: "14 130"
    for m in re.finditer(r"(?<![\w.^])(\d{1,3}(?: \d{3})+(?!\d|\.\d)|\d+(?:\.\d+)?)(?!\w|\^|\.\d)"
                         r"(\s*(?:kΩ|[µμ]W|[µμ]m\b|V\b|ns\b|nJ\b))?", t):
        out.append((m.group(1).replace(" ", ""), (m.group(2) or "").strip(), kinds.get(m.start(1), "")))
    return out, computed


def traced(tok, unit, pool):
    t = Decimal(tok)
    scales = [Decimal(1)] + ([UNITS[unit]] if unit in UNITS else [])
    if any(t * s in pool for s in scales):
        return True
    digits = len(tok.replace(".", "").lstrip("0"))
    if digits < 3:                      # small numbers must appear as they are
        return False
    quantum = Decimal(1).scaleb(t.as_tuple().exponent)
    for v in pool:
        for s in scales:
            for mode in (ROUND_HALF_EVEN, ROUND_HALF_UP):
                try:
                    if (v / s).quantize(quantum, rounding=mode) == t:
                        return True
                except InvalidOperation:
                    break
    return False


def rounds_as(value, tok):
    quantum = Decimal(1).scaleb(Decimal(tok).as_tuple().exponent)
    try:
        return any(value.quantize(quantum, rounding=m) == Decimal(tok) for m in (ROUND_HALF_EVEN, ROUND_HALF_UP))
    except InvalidOperation:
        return False


def computed_ok(a, b, e, c):
    return rounds_as((Decimal(a) / Decimal(b)) ** int(e), c)


def derived(tok, kind, numbers, near):
    """A ratio or a change in per cent of two numbers of the same bullet, one
    of them from the same sentence."""
    for a in numbers:
        for b in numbers:
            if a == b or b == 0 or (a not in near and b not in near):
                continue
            value = a / b if kind == "times" else (a / b - 1) * 100
            if value > 0 and rounds_as(value, tok):
                return f"{a}/{b}" if kind == "times" else f"{a} against {b}"
    return None


def known_before(protocol_text):
    sec = protocol_text.split("## Known before the run", 1)[1]
    return numbers_of(sec.split("\n## ", 1)[0])


def check_record(protocol_text, run_files, run_id, ref_folder, synth, top, report):
    """R4: every number of the Record in the run's tables or logs, or in a source
    that the same bullet names (NeuroSim at the commit, a file that R4 names, a
    library of synth/README.md, or the protocol's Known before), or computed
    from numbers of the bullet."""
    pool = number_pool(run_files)
    checked, missing, from_sources, computed, cited = 0, [], [], [], []
    known = {}
    allowed = r4_files(protocol_text)
    before = known_before(protocol_text)

    def sources_of(text):
        out = {}
        for name in sorted(set(re.findall(r"`([^`]*)`", text))):
            if name not in known:
                known[name] = source_pool(name, ref_folder, synth, top, allowed)
            numbers, label = known[name]
            if numbers is not None:
                out[label] = numbers
        if "(Known before)" in text:
            out["Known before"] = before
        return out

    for item, sentences in record_items(protocol_text):
        sources = sources_of(item)
        parsed = [(s, *record_tokens(s)) for s in sentences]
        def plain(toks):
            out = []
            for tok, _, kind in toks:
                if not kind and Decimal(tok) not in out:
                    out.append(Decimal(tok))
            return out
        numbers = plain([x for _, toks, _ in parsed for x in toks])
        results = set()
        for s, toks, comp in parsed:
            for a, b, e, c in comp:
                checked += 1
                if computed_ok(a, b, e, c):
                    computed.append(f"({a}/{b})^{e} = {c}")
                    results.add(Decimal(c))
                else:
                    missing.append(f"{c} (({a}/{b})^{e} is {(Decimal(a) / Decimal(b)) ** int(e):.4g})")
        for s, toks, comp in parsed:
            elsewhere = [p for p in re.findall(r"`([^`]*)`", s)
                         if p.startswith("results/") and run_id not in p]
            here = sources_of(s)
            near = plain(toks)
            bits = [int(x) for x in near if x == x.to_integral_value() and 1 <= x <= 64]
            # energies per conversion of the converter the sentence states, in pJ
            energies = {}
            for m in CONVERTER.finditer(s):
                a, c = Decimal(m.group(1)), Decimal(m.group(2))
                energies.update({(a * b + c) * (b + 1) / 1000: f"({m.group(1)} x {b} + {m.group(2)}) uW x {b + 1} ns"
                                 for b in bits})
            written = expressions(s)
            # ratios of levels when the sentence speaks of the levels 2^b
            levels = [Decimal(2) ** b for b in bits] if "2^b" in s else []
            for tok, unit, kind in toks:
                checked += 1
                if len(tok.replace(".", "").lstrip("0")) >= 3:
                    worked = next((x for x, v in written if rounds_as(v, tok)), None)
                    if worked:
                        computed.append(f"{tok} ({worked})")
                        continue
                formula = next((f for e, f in energies.items() if rounds_as(e, tok)), None) \
                    if len(tok.replace(".", "").lstrip("0")) >= 3 else None
                if formula and kind != "times":
                    computed.append(f"{tok} pJ ({formula})")
                    continue
                if kind and Decimal(tok) not in results:
                    # a ratio from the numbers of its sentence; a change in
                    # per cent may take its reference from the bullet
                    pair = (derived(tok, kind, levels, levels) if levels else None) or \
                        derived(tok, kind, near, near) or (
                        derived(tok, kind, numbers, near) if kind == "%" else None)
                    if pair:
                        computed.append(f"{tok}{' %' if kind == '%' else ' times'} ({pair})")
                    else:
                        # a ratio must come out of the numbers it relates
                        missing.append(f"{tok}{' %' if kind == '%' else ' times'}")
                    continue
                if Decimal(tok) in results:
                    computed.append(f"{tok} (computed above)")
                    continue
                # a voltage, power or time that its sentence gives with a source
                # is looked up there first; any other number in the run first
                first = [label for label, nums in here.items()
                         if unit in ("V", "µW", "μW", "ns") and traced(tok, unit, nums)]
                if not first and traced(tok, unit, pool):
                    continue
                hit = first or [label for label, nums in {**sources, **here}.items()
                                if traced(tok, unit, nums)]
                if hit:
                    from_sources.append(f"{tok}{' ' + unit if unit else ''} ({hit[0]})")
                elif elsewhere:
                    checked -= 1
                    cited.append((elsewhere[0], tok))
                else:
                    missing.append(tok + (f" {unit}" if unit else ""))
    in_run = checked - len(missing) - len(from_sources) - len(computed)
    report.add(not missing, "5 Record numbers",
               f"{checked - len(missing)} of {checked} traced: {in_run} in the tables or logs"
               + (f", from the sources named: {', '.join(from_sources)}" if from_sources else "")
               + (f", computed: {', '.join(computed)}" if computed else "")
               + (f"; not traced: {', '.join(missing)}" if missing else ""))
    for path in sorted({p for p, _ in cited}):
        toks = [tok for p, tok in cited if p == path]
        report.note(f"5 Record numbers cited from {path} (not a file of this run, "
                    f"not traced): {', '.join(toks)}")


# ------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", required=True, help="results/E10.1/<run>")
    ap.add_argument("--neurosim", required=True, help="the unmodified NeuroSim checkout")
    ap.add_argument("--build", help="default: build/E10.1 next to results/")
    ap.add_argument("--logs", help="default: logs/E10.1 next to results/")
    ap.add_argument("--protocol", help="default: experiments/E10.1/E10_1_protocol.md")
    ap.add_argument("--synth", help="default: synth/ of the repository, with its README.md")
    args = ap.parse_args()

    run = Path(args.run)
    top = run.resolve().parents[2]
    run_id = run.resolve().name
    build = Path(args.build) if args.build else top / "build" / "E10.1"
    logs = Path(args.logs) if args.logs else top / "logs" / "E10.1"
    protocol = Path(args.protocol) if args.protocol else top / "experiments" / "E10.1" / "E10_1_protocol.md"
    synth = Path(args.synth) if args.synth else top / "synth"
    ref = neurosim_folder(args.neurosim)
    proto_text = protocol.read_text()
    rep = Report()
    print(f"E10.1 independent check of run {run_id}")

    with open(run / "array.csv", newline="") as f:
        arows = list(csv.DictReader(f))
    with open(run / "per_transform.csv", newline="") as f:
        prows = list(csv.DictReader(f))
    specs = [spec(k) for k in range(len(CASES))]
    neurosim_logs = [logs / f"neurosim_{run_id}_case_{k:02d}.log" for k in range(len(CASES))]
    run_log = logs / f"E10.1_{run_id}.log"
    commit = re.search(r"commit ([0-9a-f]{40})", proto_text).group(1)

    # 0. the run as a whole
    def tables():
        names = [r["case"] for r in arows]
        bad = []
        if len(arows) != len(CASES):
            bad.append(f"{len(arows)} rows in array.csv")
        if [r["case"] for r in prows] != names:
            bad.append("the cases of per_transform.csv are not those of array.csv")
        for k, (s, name) in enumerate(zip(specs, names)):
            words = [s["transform"]] + ([s["law"]] if s["law"] != "uniform" else [])
            if s["presentation"] == "sign split":
                words.append("sign split")
            if not s["one_copy"]:
                words.append("copies")
            if s["cell"] != "pcmlike":
                words.append(s["cell"])
            if not all(w in name for w in words) or (s["one_copy"] and "copies" in name):
                bad.append(f"row {k} '{name}' is not {', '.join(words)}")
        return not bad, "; ".join(bad) or f"{len(CASES)} cases in the order of the protocol"
    rep.run("0 tables", tables)

    def config():
        whole = json.loads((run / "config.json").read_text())
        cfg = whole["config"]
        bad = []
        want = {"NEUROSIM_COMMIT": commit, "SEED": SEED, "INPUTS": INPUTS,
                "SMALLEST_SUBARRAY": SMALLEST_SUBARRAY, "OFF_OVER_ON": OFF_OVER_ON}
        bad += [key for key, v in want.items() if cfg.get(key) != v]
        if {k: str(v) for k, v in cfg.get("COMMON", {}).items()} != COMMON:
            bad.append(f"common settings {cfg.get('COMMON')}")
        if {k: float(v) for k, v in cfg.get("R_ON", {}).items()} != {k: float(v) for k, v in CELLS.items()}:
            bad.append(f"cells {cfg.get('R_ON')}")
        cases = cfg.get("CASES", [])
        if len(cases) != len(CASES):
            bad.append(f"{len(cases)} cases")
        for k, (c, s) in enumerate(zip(cases, specs)):
            name, label, n, q, pres, digits, law, one, cbits, cell = c
            if (n, q, pres, digits, law, one, cbits, cell) != (
                    s["n"], s["q"], s["presentation"], s["digits"], s["law"], s["one_copy"], s["c"], s["cell"]):
                bad.append(f"case {k:02d} {c}")
            if name != arows[k]["case"]:
                bad.append(f"case {k:02d} name")
            if cfg.get("PER_TRANSFORM", {}).get(label) != [s["arrays"], s["runs"]]:
                bad.append(f"case {k:02d} arrays and runs {cfg.get('PER_TRANSFORM', {}).get(label)}")
        return not bad, "; ".join(bad) or "cases, cells, settings, seed, inputs, commit, arrays and runs as in the protocol"
    rep.run("0 config.json", config)

    def hashes():
        # the run records the code that made it; I compare the digests only
        files = json.loads((run / "config.json").read_text()).get("files", {})
        bad = [name for name, digest in sorted(files.items())
               if not (top / name).is_file()
               or hashlib.sha256((top / name).read_bytes()).hexdigest() != digest]
        later = {"src/pcm_ntt/digit_law.py", "src/pcm_ntt/half_turn.py"}      # new modules of later experiments
        package = {str(q.relative_to(top)) for q in (top / "src" / "pcm_ntt").glob("*.py")} - later
        want = {"experiments/E10.1/E10_1_config.py", "experiments/E10.1/E10_1_array.py"} | package
        if set(files) != want:
            bad.append(f"files {sorted(set(files) ^ want)} differ from the two of E10.1 and src/pcm_ntt")
        return not bad, "; ".join(bad) or f"{len(files)} SHA-256 as the files: the two of E10.1 and src/pcm_ntt"
    rep.run("0 SHA-256 of config.json", hashes)

    # 1. NeuroSim and the source changes
    def checkout():
        head, gtop = git_head(ref)
        if head != commit:
            return False, f"checkout at {head}, protocol {commit}"
        try:
            st = subprocess.run(["git", "-C", str(gtop), "status", "--porcelain",
                                 "--untracked-files=no", "--", str(ref)],
                                capture_output=True, text=True, timeout=60)
            clean = st.returncode == 0 and not st.stdout.strip()
            return clean, f"at {commit[:12]}" + ("" if clean else f", local changes: {st.stdout[:200]}")
        except (OSError, subprocess.SubprocessError):
            return True, f"at {commit[:12]} (local changes not checked)"
    rep.run("1 NeuroSim checkout", checkout)
    rep.run("1 supply of the technology", lambda: check_supply(ref))
    rep.run("1 access transistor of the cell", lambda: check_access_transistor(ref, CELLS))
    rep.run("1 untouched NeuroSim sources", lambda: check_untouched_sources(build, ref, len(CASES)))
    try:
        chip_text, tile_text = expected_chip(ref / "Chip.cpp"), expected_tile(ref / "Tile.cpp")
        subarray_text = expected_subarray(ref / "SubArray.cpp")
        htree_text = expected_htree(ref / "HTree.cpp")
    except Exception as exc:
        chip_text = tile_text = subarray_text = htree_text = None
        rep.add(False, "1 changed texts in the checkout", f"{type(exc).__name__}: {exc}")
    for k, s in enumerate(specs):
        folder = build / f"case_{k:02d}" / "NeuroSIM"
        rep.run(f"1 case {k:02d} Param.cpp", lambda: check_param(folder / "Param.cpp", ref / "Param.cpp", s["settings"]))
        rep.run(f"1 case {k:02d} ProcessingUnit.cpp",
                lambda: check_processing_unit(folder / "ProcessingUnit.cpp", ref / "ProcessingUnit.cpp"))
        rep.run(f"1 case {k:02d} SubArray.cpp",
                lambda: check_exact(folder / "SubArray.cpp", subarray_text,
                                    "six quotients made real, nothing else changed, line ends kept")
                if subarray_text is not None else (False, "no expected text"))
        rep.run(f"1 case {k:02d} HTree.cpp",
                lambda: check_exact(folder / "HTree.cpp", htree_text,
                                    "clock of the run in its one place, nothing else changed, line ends kept")
                if htree_text is not None else (False, "no expected text"))
        for name, text, what in (("Chip.cpp", chip_text, "six duplication lines set to 1"),
                                 ("Tile.cpp", tile_text, "sums inside the test, adder tree only over several elements")):
            if s["one_copy"]:
                rep.run(f"1 case {k:02d} {name}",
                        lambda: check_exact(folder / name, text, what + ", nothing else changed, line ends kept")
                        if text is not None else (False, "no expected text"))
            else:
                rep.run(f"1 case {k:02d} {name}",
                        lambda: ((folder / name).read_bytes() == (ref / name).read_bytes(), "untouched"))

    # 2. weights and layer
    matrices = {}
    for k, s in enumerate(specs):
        case = build / f"case_{k:02d}"
        rep.run(f"2 case {k:02d} NetWork.csv", lambda: check_network(case / "NeuroSIM" / "NetWork.csv", s["n"]))
        if s["transform"] not in matrices:
            matrices[s["transform"]] = matrix(s["transform"])
        rep.run(f"2 case {k:02d} weight.csv", lambda: check_weights(case / "layer" / "weight.csv", s, matrices[s["transform"]]))

    # 3. inputs
    for k, s in enumerate(specs):
        rep.run(f"3 case {k:02d} inputs", lambda: check_inputs(build / f"case_{k:02d}" / "layer", s))

    def shared_inputs():
        bad, groups = [], {}
        for k, s in enumerate(specs):
            groups.setdefault(s["key"], []).append(k)
        for key, members in groups.items():
            for k in members[1:]:
                for j in range(INPUTS):
                    a = (build / f"case_{key:02d}" / "layer" / f"input_{j}.csv").read_bytes()
                    if (build / f"case_{k:02d}" / "layer" / f"input_{j}.csv").read_bytes() != a:
                        bad.append(f"case {k:02d} input_{j} differs from case {key:02d}")
        shared = [m for m in groups.values() if len(m) > 1]
        return not bad, "; ".join(bad[:6]) or f"cases {shared} take the same {INPUTS} vectors"
    rep.run("3 inputs shared by key", shared_inputs)

    # 4. logs and tables
    def no_errors():
        hits = []
        for p in neurosim_logs + [run_log]:
            for i, ln in enumerate(Path(p).read_text().splitlines()):
                if "error" in ln.lower():
                    hits.append(f"{p.name}:{i + 1}")
        return not hits, "; ".join(hits[:6]) or f"{len(neurosim_logs) + 1} logs, no line with an error"
    rep.run("4 errors in the logs", no_errors)

    parsed = {}
    for k in range(len(CASES)):
        def one(k=k):
            parsed[k] = parse_case(neurosim_logs[k])
            return True, f"{INPUTS} runs, the same but for the energies"
        rep.run(f"4 case {k:02d} log", one)
    for k, s in enumerate(specs):
        def one(k=k, s=s):
            if k not in parsed:
                return False, "log not parsed"
            ones = ones_share(build / f"case_{k:02d}" / "layer")
            return check_array_row(s, parsed[k], arows[k], ones)
        rep.run(f"4 array.csv case {k:02d}", one)
    for k, s in enumerate(specs):
        def one(k=k, s=s):
            if k not in parsed:
                return False, "log not parsed"
            return check_per_transform(s, parsed[k], prows[k])
        rep.run(f"4 per_transform.csv case {k:02d}", one)

    def gate_g1():
        a, b = parsed[ONE_COPY], parsed[COPIES]
        bad = [f"input {k}: {x} against {y}" for k, (x, y) in
               enumerate(zip(a["energy_texts"], b["energy_texts"])) if x != y]
        ok = not bad and specs[ONE_COPY]["one_copy"] and not specs[COPIES]["one_copy"]
        return ok, "; ".join(bad[:3]) or (f"energy and its three parts printed alike for all "
                                          f"{INPUTS} inputs, mean {a['energy'][0] / 1e3:.5g} nJ")
    rep.run("4 G1 one copy takes the energy of the copies", gate_g1)

    def latency_per_digit():
        # the converter time per digit, times the copies that share the work,
        # must agree between cases of one subarray and cell: the digits of the
        # run log reached NeuroSim
        groups = {}
        for k, s in enumerate(specs):
            if k in parsed:
                v, h = parsed[k]["adc_latency"]
                f = parsed[k]["copies"] / s["digits"]
                groups.setdefault((s["sub"], s["adc_bits"], s["c"], s["r_on"]), []).append((k, v * f, h * f))
        bad, seen = [], 0
        for members in groups.values():
            if len(members) < 2:
                continue
            seen += len(members)
            k0, v0, h0 = members[0]
            for k, v, h in members[1:]:
                if abs(v - v0) > h + h0 + 1e-9 * v0:
                    bad.append(f"case {k:02d} {v:.6g} ns per digit, case {k0:02d} {v0:.6g}")
        return not bad, "; ".join(bad) or f"the same in every group of equal subarrays and cells ({seen} cases)"
    rep.run("4 converter time per digit", latency_per_digit)

    def run_log_lines():
        text = Path(run_log).read_text()
        bad = []
        for k, (s, r) in enumerate(zip(specs, arows)):
            given = f"case {k:02d}: NeuroSim given {s['b']} weight bits and {s['digits']} input digits, {INPUTS} inputs"
            if given not in text:
                bad.append(f"case {k:02d} bits, digits or inputs")
            summary = (f"{r['case']}: {r['energy_nJ']} nJ ({r['energy_min_nJ']} to {r['energy_max_nJ']}), "
                       f"{r['latency_ns']} ns, subarrays {r['used_subarrays_area_mm2']} mm2")
            if summary not in text:
                bad.append(f"case {k:02d} summary")
        gates = json.loads((run / "config.json").read_text()).get("gates", {})
        if "G1_one_copy_takes_the_energy_of_the_copies: PASS" not in text or \
                gates.get("G1_one_copy_takes_the_energy_of_the_copies") is not True:
            bad.append("G1 not recorded as PASS")
        if not text.rstrip().endswith("done"):
            bad.append("no end")
        return not bad, "; ".join(bad) or ("weight bits and digits given to NeuroSim as the protocol "
                                           "fixes them, summaries as in array.csv, G1 PASS recorded")
    rep.run("4 run log", run_log_lines)

    # 5. the Record
    try:
        check_record(proto_text, [run / "array.csv", run / "per_transform.csv", run_log] + neurosim_logs,
                     run_id, ref, synth, top, rep)
    except Exception as exc:
        rep.add(False, "5 Record numbers", f"{type(exc).__name__}: {exc}")

    total = f"TOTAL  {rep.passed} PASS, {rep.failed} FAIL"
    print(total)
    rep.lines.append(total)
    (run / "independent_check.txt").write_text(
        f"E10.1 independent check of run {run_id}\n" + "\n".join(rep.lines) + "\n")
    return 0 if rep.failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
