"""Independent check of E19.1, from its protocol, its plan and the outputs of a run.

I read the protocol, the plan, the tables, the records, config.json and the log of the run, and no
code of the experiment. A subset of the transforms is repeated with a converter-level model of my
own, every table is derived again from the records, the gates are evaluated here, and every number
of the Record is traced to my own values, to a table or to the log.

Reading of the model (the general setup of this work):
- y = W x mod q, N = 256, q = 7681, W[i, j] = w^(i j) with w = 5685, x uniform on [0, q).
- W is stored bit-sliced in cells of c bits: slice s holds the base-2^c digit s of every entry
  (S = ceil(13 / c) slices, conductance level L = 0 .. 2^c - 1). The input is applied in digits of
  d bits (G = ceil(13 / d) digits).
- A cell drifts as L tau^(-nu) and is read with the compensation tau^(nu_mean), so it carries
  L tau^(-(nu - nu_mean)); nu = 0.06 + spread * 0.0015 * z with z standard normal per cell, spread
  the factor of the plan (1, 2, 4 or 8). One instance is one draw of all cells.
- The current of every row, slice and digit is converted by rounding; at t0 this is the exact
  column sum. An event is a decision that differs from the exact sum; its level is the difference
  and it adds level * 2^(c s + d k) mod q to the output of that row. The complete output is formed
  from all decisions, and its errors are found against W x mod q.
- Per transform: K events, weight = number of wrong outputs, s0 = (sum_i y_i - N x_0) mod q, which
  is the sum of all event values mod q because the rows of W add up to N at column 0 and to 0
  elsewhere. Per instance and time: the mass counts the event values on the residues, several the
  events of two levels or more. The alphabet is A = {+-2^(c s + d k) mod q}.
- Times of a case: the common times of the plan followed by its early times; the records hold the
  time axis in this order, the tables sort it.
- Streams: z = default_rng(FIRST_SEED + instance).standard_normal((S, N, N)), the same draw for
  every case, and x = default_rng([INPUT_SEED, case, instance, position]).integers(0, q, (N, BATCH)),
  case and position counted from 0 in the order of the plan and of the times of the case. With
  them my model gives the recorded K, weight, s0, mass and several exactly (section C). The 64
  inputs of R0 come from a stream that I do not know, so its counts are traced to the log only.

Statistics (the protocol fixes the replicates of the bootstrap but no seed and no method):
- The bootstrap resamples the 64 instances; an instance keeps all its transforms of a row (all its
  times where times are pooled), and for cases together an instance is resampled jointly in all
  of them, since the cases share the drift draw of an instance. I report my own 4000-replicate
  percentile interval. A recorded endpoint passes when it lies in the range that the 2.5 % (97.5 %)
  quantile of 4000 replicates takes with probability 1 - 6e-5: the quantiles at p -+ 4 sigma of
  the bootstrap distribution, which I estimate with 40000 replicates, sigma^2 = p (1 - p)
  (1 / 4000 + 1 / 40000), widened by the rounding of the table (5e-4).
- The exact interval is Clopper-Pearson with 2.5 % in each tail, from binomial sums of my own, and
  the one-sided 95 % upper limit 1 - 0.05^(1 / n) for a count of 0; the corrected interval of the
  c cases with 100 events or more has (0.05 / c) / 2 in each tail.
- The law of the mass: q P(S = 0) = sum_u phi(u)^K, phi the characteristic function of the mass,
  averaged over the K of the transforms with at least one event. Pooled: the mass and K of all
  instances. Per instance: q P_i from the mass and K of instance i, and the expected silent count
  sum_i P_i wrong_i; the ratio of the silent count to it is bootstrapped in pairs over the
  instances. Terms with |phi(u)|^K below 1e-25 are left out; together they are below
  (q - 1) 1e-25. The bound is (q - 1) m^Kmin in floating point, so it reads 0 below about 1e-320.
- Values of the tables are compared as printed; a value that differs only by the rounding of a
  value at the boundary (half a unit of the last digit) counts as equal.

    python3 -B experiments/E19.1/independent/e19_1_check.py --run results/E19.1/<run>

With --plant <folder>, copies of the run with one planted error each are written to <folder>, the
check is run on each of them with --quick (all of it except the transforms of section C beyond the
instances and times rebuilt completely), and every copy but an unchanged one has to fail.
"""
import argparse
import ast
import csv
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
HERE = "experiments/E19.1/independent/e19_1_check.py"
PLAN = "experiments/E19.1/E19_1_config.py"
PROTOCOL = "experiments/E19.1/E19_1_protocol.md"
CODE = "experiments/E19.1/E19_1_outside_the_alphabet.py"

N, Q, OMEGA = 256, 7681, 5685
BITS = 13                                    # bits of a residue
NU_MEAN, NU_SD = 0.06, 0.0015                # drift exponent of E1 and its spread
REPLICATES, LARGE = 4000, 40000              # bootstrap of the protocol, and my estimate of it
CUT = 1e-25                                  # terms of the law left out
SATURATED = 100                              # events in every transform for the pooled times
WRONG_NEEDED = 1000                          # wrong outputs of a case with K >= 100
SEED = 191191                                # draws of this script
FIELDS = ("K", "weight", "s0", "mass", "several")
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}

W = np.array([[pow(OMEGA, i * j % N, Q) for j in range(N)] for i in range(N)], dtype=np.int64)
W_FLOAT = W.astype(float)


class Report:
    """One line per item; every item counts the compared values and those that differ."""

    def __init__(self):
        self.lines, self.passed, self.items, self.failed = [], True, 0, 0

    def say(self, line):
        self.lines.append(line)
        print(line, flush=True)

    def note(self, line):
        self.say(f"    {line}")

    def count(self, text, values, differ, may_be_empty=False):
        good = differ == 0 and (values > 0 or may_be_empty)
        self.passed &= good
        self.items += 1
        self.failed += not good
        self.say(f"  {text:<86s} {values:>9d} values, {differ:>7d} differ  "
                 f"{'ok' if good else 'FAIL'}")

    def equal(self, text, mine, theirs, may_be_empty=False):
        self.count(text, *difference(mine, theirs), may_be_empty)


def difference(mine, theirs):
    a, b = np.asarray(mine, dtype=object), np.asarray(theirs, dtype=object)
    if a.shape != b.shape:
        size = max(a.size, b.size, 1)
        return size, size
    return a.size, int(np.count_nonzero(a != b))


# ---- plan, cases, alphabet ------------------------------------------------------------------

OPERATIONS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b,
              ast.Mult: lambda a, b: a * b, ast.Pow: lambda a, b: a ** b}


def literal(node):
    """Value of a literal of the plan; numbers may be written with + - * and **."""
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATIONS:
        return OPERATIONS[type(node.op)](literal(node.left), literal(node.right))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -literal(node.operand)
    if isinstance(node, (ast.Tuple, ast.List)):
        values = [literal(e) for e in node.elts]
        return tuple(values) if isinstance(node, ast.Tuple) else values
    if isinstance(node, ast.Dict):
        return {literal(k): literal(v) for k, v in zip(node.keys, node.values)}
    return ast.literal_eval(node)


def read_plan(path):
    """Upper-case assignments of the plan, read as literals."""
    plan = {}
    for node in ast.parse(Path(path).read_text()).body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target, value = node.targets[0], literal(node.value)
        if isinstance(target, ast.Name):
            plan[target.id] = value
        elif isinstance(target, ast.Tuple):
            for name, v in zip(target.elts, value):
                plan[name.id] = v
    return {k: v for k, v in plan.items() if k.isupper()}


def layout(case):
    """Cell bits, digit bits, spread, number of slices and of digits."""
    c, d, spread = case
    return c, d, spread, -(-BITS // c), -(-BITS // d)


def powers(case):
    c, d, _, slices, digits = layout(case)
    return np.array([[pow(2, c * s + d * k, Q) for k in range(digits)] for s in range(slices)],
                    dtype=np.int64)


def alphabet(case):
    values = set(powers(case).ravel().tolist())
    return np.array(sorted(values | {Q - v for v in values}), dtype=np.int64)


def inside_of(case):
    inside = np.zeros(Q, dtype=bool)
    inside[alphabet(case)] = True
    return inside


def times_of(config, name):
    """Times of a case in the order of the records: the common times, then the early ones."""
    return list(config["TAUS"]) + list(config.get("EARLY", {}).get(name, []))


def arrays(records, position):
    return [records[f"case_{position}_{f}"] for f in FIELDS]


def sha256(path):
    path = Path(path)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"


def table(path):
    if not Path(path).is_file():
        return []
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


# ---- statistics -----------------------------------------------------------------------------

def binomial_below(k, n, p):
    """P(X <= k) for X binomial(n, p), from the terms C(n, i) p^i (1 - p)^(n - i)."""
    if k < 0:
        return 0.0
    if p <= 0:
        return 1.0
    if p >= 1:
        return 1.0 if k >= n else 0.0
    i = np.arange(k + 1, dtype=float)
    log_choose = np.concatenate([[0.0], np.cumsum(np.log(n - i[:-1]) - np.log(i[:-1] + 1))])
    terms = log_choose + i * np.log(p) + (n - i) * np.log1p(-p)
    top = terms.max()
    return float(np.exp(top) * np.exp(terms - top).sum())


def clopper_pearson(k, n, tail=0.025):
    """Exact interval of k in n with the given tail on each side; for k = 0 the one-sided limit."""
    k, n = int(k), int(n)
    if n == 0:
        return np.nan, np.nan
    if k == 0:
        return 0.0, 1 - (2 * tail) ** (1 / n)

    def solve(rises):
        low, high = 0.0, 1.0
        for _ in range(200):
            middle = (low + high) / 2
            low, high = (middle, high) if rises(middle) else (low, middle)
        return (low + high) / 2

    lower = solve(lambda p: 1 - binomial_below(k - 1, n, p) < tail)    # P(X >= k) = tail
    upper = 1.0 if k == n else solve(lambda p: binomial_below(k, n, p) > tail)
    return lower, upper


class Bootstrap:
    """Resampling of the instances: my 4000-replicate interval and the range of such intervals."""

    def __init__(self, instances, large):
        rng = np.random.default_rng(SEED)
        self.small = rng.integers(0, instances, (REPLICATES, instances))
        self.large = rng.integers(0, instances, (large, instances))
        p = 0.025
        width = 4 * np.sqrt(p * (1 - p) * (1 / REPLICATES + 1 / large))
        self.levels = [p - width, p + width, 1 - p - width, 1 - p + width]

    @staticmethod
    def ratio(numerator, denominator, pick, scale):
        num, den = numerator[pick].sum(axis=1), denominator[pick].sum(axis=1)
        return scale * num / np.where(den > 0, den, 1)

    def __call__(self, numerator, denominator, scale=Q):
        numerator, denominator = np.asarray(numerator), np.asarray(denominator)
        mine = np.percentile(self.ratio(numerator, denominator, self.small, scale), [2.5, 97.5])
        ranges = np.quantile(self.ratio(numerator, denominator, self.large, scale), self.levels)
        return mine, ranges


def law_of_the_mass(mass, k_counts):
    """q P(S = 0) for independent draws from the mass, K distributed as k_counts (K > 0).

    Also q P(S = 0) - 1 by itself (1 + a small number loses it), the largest |phi(u)|, u != 0,
    and the bound of the terms that are left out.
    """
    ks = np.flatnonzero(k_counts)
    if mass.sum() == 0 or len(ks) == 0:
        return np.nan, np.nan, np.nan, 0.0
    p = mass / mass.sum()
    phi = np.conj(np.fft.fft(p))             # phi(u) = sum_v p(v) exp(2 pi i u v / q)
    size = np.abs(phi[1:])
    largest = float(size.max())
    share = k_counts[ks] / k_counts[ks].sum()
    with np.errstate(divide="ignore", under="ignore"):
        keep = 1 + np.flatnonzero(ks[0] * np.log(np.maximum(size, 1e-300)) > np.log(CUT))
    left_out = (Q - 1 - len(keep)) * CUT
    total = 0.0
    if len(keep):
        log_phi = np.log(phi[keep])
        step = max(1, (1 << 21) // len(keep))
        for start in range(0, len(ks), step):
            power = np.exp(np.outer(ks[start:start + step], log_phi))
            total += float((share[start:start + step, None] * power).sum().real)
    return 1.0 + total, total, largest, left_out


def k_counts_of(k):
    counts = np.bincount(np.ravel(k))
    counts[0] = 0
    return counts


def law_per_instance(mass, k, wrong):
    """Expected silent count of every instance: P_i of its own mass and K, times its wrong outputs."""
    expected = np.zeros(len(wrong))
    for i in range(len(wrong)):
        if wrong[i]:
            expected[i] = law_of_the_mass(mass[i], k_counts_of(k[i]))[0] / Q * wrong[i]
    return expected


# ---- C: converter-level model ---------------------------------------------------------------

def exponents(config, instance, case):
    """Drift exponents of all cells of an instance, slices first."""
    _, _, spread, slices, _ = layout(case)
    z = np.random.default_rng(config["FIRST_SEED"] + instance).standard_normal((slices, N, N))
    return NU_MEAN + spread * NU_SD * z


def inputs(config, position, instance, time):
    rng = np.random.default_rng([config["INPUT_SEED"], position, instance, time])
    return rng.integers(0, Q, (N, config["BATCH"]))


def convert(case, nu, tau, x, with_mass=False):
    """Complete outputs of the drifted array for the inputs in the columns of x.

    Returns K, weight, s0 per transform, and for all the columns together the mass, the events of
    two levels or more and the number of outputs where the slices do not recompose W x at t0.
    """
    c, d, _, slices, digits = layout(case)
    columns = x.shape[1]
    # column b * digits + k of the drive is digit k of input b
    drive = np.stack([(x >> (d * k)) & ((1 << d) - 1) for k in range(digits)], axis=2)
    drive = drive.reshape(N, columns * digits).astype(float)
    weights = powers(case)
    total = np.zeros((N, columns), dtype=np.int64)
    at_t0 = np.zeros((N, columns), dtype=np.int64)
    events = np.zeros(columns, dtype=np.int64)
    mass = np.zeros(Q, dtype=np.int64)
    several = 0
    for s in range(slices):
        level = ((W >> (c * s)) & ((1 << c) - 1)).astype(float)
        code = (level * float(tau) ** -(nu[s] - NU_MEAN)) @ drive
        np.rint(code, out=code)              # the decision of the converter
        exact = (level.astype(np.float32) @ drive.astype(np.float32)).astype(float)  # integers
        # outputs from the decisions: sums below 2^53, so the products in floating point are exact
        total += (code.reshape(N, columns, digits) @ weights[s].astype(float)).astype(
            np.int64) % Q
        at_t0 += (exact.reshape(N, columns, digits) @ weights[s].astype(float)).astype(
            np.int64) % Q
        step = (code - exact).astype(np.int32).reshape(N, columns, digits)
        events += np.count_nonzero(step, axis=(0, 2))
        if with_mass:
            hit = np.flatnonzero(step)
            level_of = step.ravel()[hit].astype(np.int64)
            several += int(np.count_nonzero(np.abs(level_of) >= 2))
            mass += np.bincount(level_of * weights[s][hit % digits] % Q, minlength=Q)
            del hit, level_of
        del code, exact, step
    y = total % Q
    wanted = (W_FLOAT @ x.astype(float)).astype(np.int64) % Q
    weight = np.count_nonzero(y != wanted, axis=0)
    s0 = (y.sum(axis=0) - N * x[0]) % Q
    recompose = int(np.count_nonzero(at_t0 % Q != wanted))
    return {"K": events, "weight": weight, "s0": s0}, mass, several, recompose


def complete_units(config, names):
    """Instances and times rebuilt with all their transforms: one per case, and for a case with
    early times one early and one common time."""
    instances, common = config["INSTANCES"], len(config["TAUS"])
    units = []
    for position, name in enumerate(names):
        k = (9 * position + 5) % instances
        count = len(times_of(config, name))
        if count > common:
            units += [(position, k, common + position % (count - common)),
                      (position, (k + 32) % instances, position % common)]
        else:
            units.append((position, k, position % common))
    return units


def check_converter(report, config, names, records, quick):
    report.say("C. transforms with the converter-level model")
    cases = [tuple(config["CASES"][n]) for n in names]
    batch = config["BATCH"]
    fields = ("K", "weight", "s0")

    # instances and times with all their transforms
    units = complete_units(config, names)
    totals = {f: [0, 0] for f in (*fields, "mass", "several", "recompose")}
    early = 0
    for position, k, j in units:
        times = times_of(config, names[position])
        early += j >= len(config["TAUS"])
        mine, mass, several, recompose = convert(cases[position],
                                                 exponents(config, k, cases[position]), times[j],
                                                 inputs(config, position, k, j), with_mass=True)
        stored = dict(zip(FIELDS, arrays(records, position)))
        for f in fields:
            values, differ = difference(mine[f], stored[f][k, j])
            totals[f][0] += values
            totals[f][1] += differ
        totals["mass"][0] += Q
        totals["mass"][1] += int(np.count_nonzero(mass != stored["mass"][k, j]))
        totals["several"][0] += 1
        totals["several"][1] += int(several != stored["several"][k, j])
        totals["recompose"][0] += N * batch
        totals["recompose"][1] += recompose
    label = f"{len(units)} instances and times ({early} early), {batch} transforms each"
    for f in fields:
        report.count(f"{label}: {f}", *totals[f])
    report.count(f"{label}: mass", *totals["mass"])
    report.count(f"{label}: events over one level", *totals["several"])
    report.count("at t0 the slices and digits recompose W x mod q", *totals["recompose"])

    # the spread cases are the devices of the control at time t^spread
    differ = values = 0
    for position, case in enumerate(cases):
        if case[2] == 1 or case[:2] != cases[0][:2]:
            continue
        nu = exponents(config, 2, case)
        z_control = NU_MEAN + (nu - NU_MEAN) / case[2]
        for j, tau in enumerate(times_of(config, names[position])):
            x = inputs(config, position, 2, j)[:, :16]
            mine = convert(cases[0], z_control, float(tau) ** case[2], x)[0]
            stored = dict(zip(FIELDS, arrays(records, position)))
            for f in fields:
                v, dd = difference(mine[f], stored[f][2, j, :16])
                values, differ = values + v, differ + dd
    report.count("spread k at t equals the control's devices at t^k (instance 2, 16 inputs)",
                 values, differ)
    if quick:
        report.note("transforms of other instances and times left out (--quick)")
        return

    # three instances of every case at every time, 32 transforms each
    totals = {f: [0, 0] for f in fields}
    instances = config["INSTANCES"]
    columns = np.unique(np.linspace(0, batch - 1, 32).round().astype(int))
    for position, case in enumerate(cases):
        stored = dict(zip(FIELDS, arrays(records, position)))
        chosen = np.unique((np.linspace(0, instances - 1, 3).round().astype(int) + position)
                           % instances)
        for k in chosen:
            nu = exponents(config, int(k), case)
            for j, tau in enumerate(times_of(config, names[position])):
                mine = convert(case, nu, tau, inputs(config, position, int(k), j)[:, columns])[0]
                for f in fields:
                    v, dd = difference(mine[f], stored[f][k, j, columns])
                    totals[f][0] += v
                    totals[f][1] += dd
    for f in fields:
        report.count(f"{len(cases)} cases, 3 instances, every time, {len(columns)} transforms: {f}",
                     *totals[f])

    # the outcomes that decide the result, one by one
    for title, which in (("silent transforms (s0 = 0, wrong output)",
                          lambda w, s, k: (w > 0) & (s == 0)),
                         ("transforms with events and a correct output",
                          lambda w, s, k: (w == 0) & (k > 0))):
        chosen, available = [], 0
        for position in range(len(cases)):
            k_all, weight, s0 = arrays(records, position)[:3]
            index = np.argwhere(which(weight, s0, k_all))
            available += len(index)
            if len(index) > 12:
                index = index[np.unique(np.linspace(0, len(index) - 1, 12).round().astype(int))]
            chosen += [(position, *map(int, i)) for i in index]
        totals = [0, 0]
        for position, k, j in sorted({c[:3] for c in chosen}):
            cols = np.array([c[3] for c in chosen if c[:3] == (position, k, j)])
            tau = times_of(config, names[position])[j]
            mine = convert(cases[position], exponents(config, k, cases[position]), tau,
                           inputs(config, position, k, j)[:, cols])[0]
            stored = dict(zip(FIELDS, arrays(records, position)))
            for f in fields:
                v, dd = difference(mine[f], stored[f][k, j, cols])
                totals[0] += v
                totals[1] += dd
        report.count(f"{title}, {len(chosen)} of {available}: K, weight, s0", *totals,
                     may_be_empty=True)


# ---- A: plan and files ----------------------------------------------------------------------

def check_plan(report, stored, run, records):
    report.say("A. plan and files")
    plan = read_plan(ROOT / PLAN)
    smoke = plan.pop("SMOKE", {})
    if run.name.endswith("_smoke"):
        plan.update(smoke)
    plan = json.loads(json.dumps(plan))
    config = stored["config"]
    names = sorted(set(plan) | set(config))
    report.equal("parameters of the run against the plan",
                 [json.dumps(plan.get(n), sort_keys=True) for n in names],
                 [json.dumps(config.get(n), sort_keys=True) for n in names])
    report.equal("modulus and length", [Q, N], [config["Q"], config["N"]])
    files = stored["files"]
    here = [f for f in files if (ROOT / f).is_file()]
    report.equal("SHA-256 of the files of the run that are in this tree",
                 [sha256(ROOT / f) for f in here], [files[f] for f in here])
    report.count("the plan is among them", 1, int(PLAN not in here))
    if len(here) < len(files):
        report.note(f"files of the run not in this tree, not compared: {len(files) - len(here)} "
                    f"of {len(files)} (the code of the experiment and its package)")
    text = (ROOT / PROTOCOL).read_text()
    named = re.search(r"Plan: `(\S+)`; code: `(\S+)`; independent check: `(\S+)`", text)
    report.equal("plan, code and check named by the protocol",
                 [PLAN, CODE, HERE], list(named.groups()) if named else ["missing"] * 3)
    report.equal("early times belong to cases of the plan", [True],
                 [set(config.get("EARLY", {})) <= set(config["CASES"])])
    wanted, found = {}, {}
    for position, name in enumerate(config["CASES"]):
        head = (config["INSTANCES"], len(times_of(config, name)))
        for f, shape in zip(FIELDS, (head + (config["BATCH"],),) * 3 + (head + (Q,), head)):
            wanted[f"case_{position}_{f}"] = shape
    for key in sorted(set(wanted) | set(records)):
        found[key] = records[key].shape if key in records else None
    report.equal("keys and shapes of the records", [str(wanted.get(k)) for k in sorted(found)],
                 [str(found[k]) for k in sorted(found)])
    integer = all(np.issubdtype(records[f].dtype, np.integer) for f in records)
    report.count("records are integers", len(records), int(not integer))
    return config


# ---- B: arithmetic and alphabets -------------------------------------------------------------

def check_arithmetic(report, config, names, by_time):
    report.say("B. arithmetic and alphabets")
    report.equal("w is a root of order N", [1, Q - 1], [pow(OMEGA, N, Q), pow(OMEGA, N // 2, Q)])
    report.equal("rows of W add up to N at column 0 and to 0 elsewhere", [N] + [0] * (N - 1),
                 (W.sum(axis=0) % Q).tolist())
    mine, theirs, collide = [], [], 0
    for name in names:
        case = tuple(config["CASES"][name])
        c, d, _, slices, digits = layout(case)
        shifts = {c * s + d * k for s in range(slices) for k in range(digits)}
        size = len(alphabet(case))
        collide += 2 * len(shifts) - size         # +-2^e are distinct for distinct e
        rows = [r for r in by_time if r["case"] == name]
        mine += [str(size)] * len(rows)
        theirs += [r["alphabet"] for r in rows]
    report.equal("alphabet sizes, A = {+-2^(c s + d k) mod q}, against by_time.csv", mine, theirs)
    report.count("the values +-2^(c s + d k) of distinct exponents are distinct", len(names),
                 collide)


# ---- D: identities of the records -----------------------------------------------------------

def check_identities(report, config, names, records):
    report.say("D. identities over all records")
    counts = {}

    def add(label, values, differ):
        old = counts.get(label, (0, 0))
        counts[label] = (old[0] + int(values), old[1] + int(differ))

    for position, name in enumerate(names):
        K, weight, s0, mass, several = arrays(records, position)
        inside = inside_of(tuple(config["CASES"][name]))
        units = several.size
        add("0 <= s0 < q, 0 <= weight <= N, K >= 0", K.size,
            np.count_nonzero((s0 < 0) | (s0 >= Q) | (weight < 0) | (weight > N) | (K < 0)))
        add("weight <= K (an event changes one output)", K.size, np.count_nonzero(weight > K))
        add("no event: no wrong output", np.count_nonzero(K == 0),
            np.count_nonzero(weight[K == 0] != 0))
        add("no wrong output: s0 = 0", np.count_nonzero(weight == 0),
            np.count_nonzero(s0[weight == 0] != 0))
        one = K == 1
        add("one event: one wrong output and s0 != 0", one.sum(),
            np.count_nonzero((weight[one] != 1) | (s0[one] == 0)))
        add("no event carries the value 0 (mass at 0)", units, np.count_nonzero(mass[..., 0]))
        add("events = sum of K = sum of the mass, every instance and time", units,
            np.count_nonzero(K.sum(axis=2) != mass.sum(axis=2)))
        add("events over one level <= events, every instance and time", units,
            np.count_nonzero(several > K.sum(axis=2)))
        add("events outside the alphabet <= events over one level, every instance and time",
            units, np.count_nonzero(mass[..., ~inside].sum(axis=-1) > several))
        # the value of a transform with one event is that event: it is in the mass
        unit = np.broadcast_to(np.arange(units).reshape(several.shape)[..., None], K.shape)
        seen = np.bincount(unit[one] * Q + s0[one], minlength=units * Q).reshape(mass.shape)
        add("s0 of transforms with one event is covered by the mass", mass.size,
            np.count_nonzero(seen > mass))
    for label, (values, differ) in counts.items():
        report.count(label, values, differ)


# ---- E: tables from the records -------------------------------------------------------------

DECIMALS = {"mean_K": 2, "wrong_decisions": 4, "events_over_one_level": 4, "events_outside": 4,
            "largest_phi": 4, "one_mass_law_times_q": 3, "expected_at_1_over_q": 1,
            "rate_times_q": 3, "lo": 3, "hi": 3, "exact_lo": 3, "exact_hi": 3,
            "law_per_instance_silent": 1, "simulated_over_law_per_instance": 3, "law_lo": 3,
            "law_hi": 3, "level": 4, "corrected_lo": 3, "corrected_hi": 3}
EXPONENT = {"bound_at_smallest_K": 2}
WINDOWS = {"lo": ("ranges", 0), "hi": ("ranges", 1), "law_lo": ("law_ranges", 0),
           "law_hi": ("law_ranges", 1)}


def shown(column, value):
    if value is None:
        return ""
    if column in DECIMALS:
        return f"{value:.{DECIMALS[column]}f}"
    if column in EXPONENT:
        return f"{value:.{EXPONENT[column]}e}"
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value))
    if isinstance(value, str):
        return value
    return str(int(value))


def agrees(column, value, text):
    """The printed value is my value as printed, or a rounding of it at the boundary."""
    if shown(column, value) == text:
        return True
    if value is None or text == "":
        return False
    try:
        printed = float(text)
    except ValueError:
        return False
    if column in DECIMALS:
        return abs(printed - value) <= 0.5 * 10 ** -DECIMALS[column] + 1e-9
    if column in EXPONENT and value != 0:
        unit = 10 ** (math.floor(math.log10(abs(value))) - EXPONENT[column])
        return abs(printed - value) <= 0.5 * unit * (1 + 1e-9)
    return False


def rate_row(silent, wrong, bootstrap):
    """Counts, q x rate, bootstrap over the instances and exact interval of per-instance counts."""
    s, w = int(np.sum(silent)), int(np.sum(wrong))
    lo_hi, ranges = bootstrap(silent, wrong)
    exact = clopper_pearson(s, w)
    return {"wrong_outputs": w, "silent": s, "expected_at_1_over_q": w / Q,
            "rate_times_q": Q * s / max(w, 1), "lo": lo_hi[0], "hi": lo_hi[1],
            "exact_lo": Q * exact[0], "exact_hi": Q * exact[1], "ranges": ranges,
            "silent_by_instance": np.asarray(silent), "wrong_by_instance": np.asarray(wrong)}


def mass_row(case, mass, k_counts, events, several, outside, smallest, transforms):
    law, deviation, largest, left_out = law_of_the_mass(mass, k_counts)
    return {"alphabet": len(alphabet(case)), "transforms": transforms, "events": events,
            "mean_K": events / transforms, "smallest_K": smallest,
            "events_over_one_level": several / max(events, 1),
            "events_outside": outside / max(events, 1),
            "outside_not_over_several": bool(outside <= several),
            "distinct_values": int(np.count_nonzero(mass)), "largest_phi": largest,
            "bound_at_smallest_K": (Q - 1) * largest ** smallest,
            "one_mass_law_times_q": law, "deviation": deviation, "left_out": left_out,
            "outside_count": outside, "several_count": several,
            "law_per_instance_silent": None, "simulated_over_law_per_instance": None,
            "law_lo": None, "law_hi": None, "law_ranges": None}


def build_tables(config, names, records, large):
    bootstrap = Bootstrap(config["INSTANCES"], large)
    tables = {"by_time": [], "by_K": [], "at_every_time": [], "hundred": []}
    joint = []
    for position, name in enumerate(names):
        case = tuple(config["CASES"][name])
        _, _, _, slices, digits = layout(case)
        K, weight, s0, mass, several = arrays(records, position)
        times = times_of(config, name)
        order = sorted(range(len(times)), key=lambda j: times[j])
        wrong_t = weight > 0
        silent_t = wrong_t & (s0 == 0)
        wrong, silent = wrong_t.sum(axis=2), silent_t.sum(axis=2)       # instance, time
        events, smallest = K.sum(axis=2), K.min(axis=(0, 2))
        outside = mass[..., ~inside_of(case)].sum(axis=-1)
        for j in order:
            row = mass_row(case, mass[:, j].sum(axis=0), k_counts_of(K[:, j]),
                           int(events[:, j].sum()), int(several[:, j].sum()),
                           int(outside[:, j].sum()), int(smallest[j]), K[:, j].size)
            row.update(rate_row(silent[:, j], wrong[:, j], bootstrap))
            row.update(case=name, time_t0=str(times[j]),
                       wrong_decisions=row["events"] / (row["transforms"] * N * slices * digits))
            if smallest[j] < SATURATED:
                expected = law_per_instance(mass[:, j], K[:, j], wrong[:, j])
                (lo, hi), ranges = bootstrap(silent[:, j], expected, scale=1)
                row.update(law_per_instance_silent=float(expected.sum()),
                           simulated_over_law_per_instance=row["silent"] / expected.sum(),
                           law_lo=lo, law_hi=hi, law_ranges=ranges)
            tables["by_time"].append(row)
        pooled = [j for j in order if smallest[j] >= SATURATED]
        if pooled:
            row = mass_row(case, mass[:, pooled].sum(axis=(0, 1)), k_counts_of(K[:, pooled]),
                           int(events[:, pooled].sum()), int(several[:, pooled].sum()),
                           int(outside[:, pooled].sum()), int(smallest[pooled].min()),
                           K[:, pooled].size)
            row.update(rate_row(silent[:, pooled].sum(axis=1), wrong[:, pooled].sum(axis=1),
                                bootstrap))
            row.update(case=name, time_t0=", ".join(str(times[j]) for j in pooled),
                       times=[times[j] for j in pooled])
            tables["at_every_time"].append(row)
        for low, high in config["K_STRATA"]:
            here = (K >= low) & (K <= high)
            if not here.any():
                continue
            row = rate_row((here & silent_t).sum(axis=(1, 2)), (here & wrong_t).sum(axis=(1, 2)),
                           bootstrap)
            row.update(case=name, K_from=str(low),
                       K_to="" if high >= 10 ** 9 else str(high), transforms=int(here.sum()))
            tables["by_K"].append(row)
        many = K >= SATURATED
        row = rate_row((many & silent_t).sum(axis=(1, 2)), (many & wrong_t).sum(axis=(1, 2)),
                       bootstrap)
        row.update(case=name, transforms=int(many.sum()))
        if row["wrong_outputs"] >= WRONG_NEEDED:
            tables["hundred"].append(row)
            joint.append(row)
        tables.setdefault("with_100_events", {})[name] = row
    c = len(tables["hundred"])
    for row in tables["hundred"]:
        level = 1 - 0.05 / c
        lower, upper = clopper_pearson(row["silent"], row["wrong_outputs"], (1 - level) / 2)
        row.update(level=level, corrected_lo=Q * lower, corrected_hi=Q * upper)
    together = rate_row(np.sum([r["silent_by_instance"] for r in joint], axis=0),
                        np.sum([r["wrong_by_instance"] for r in joint], axis=0), bootstrap)
    together.update(cases=c)
    tables["all_cases"] = [together]
    return tables


def compare_rows(report, name, mine, rows, keys):
    report.equal(f"{name}: rows and their keys", [[shown(k, m[k]) for k in keys] for m in mine],
                 [[r[k] for k in keys] for r in rows])
    if len(mine) != len(rows) or not rows:
        return
    boundary = 0
    for column in [c for c in rows[0] if c not in keys]:
        if column in WINDOWS:
            field, side = WINDOWS[column]
            outside = 0
            for m, r in zip(mine, rows):
                if m[field] is None or r[column] == "":
                    outside += (m[field] is None) != (r[column] == "")
                    continue
                low, high = m[field][2 * side:2 * side + 2]
                outside += not (low - 5e-4 - 1e-9 <= float(r[column]) <= high + 5e-4 + 1e-9)
            report.count(f"{name}: {column} within the range of 4000-replicate intervals",
                         len(rows), outside)
            continue
        differ = sum(not agrees(column, m.get(column), r[column]) for m, r in zip(mine, rows))
        boundary += sum(shown(column, m.get(column)) != r[column] for m, r in zip(mine, rows))
        report.count(f"{name}: {column}", len(rows), differ)
    report.note(f"values that differ as printed but agree up to the rounding at a boundary: "
                f"{boundary}")


def check_tables(report, config, names, records, run, large):
    report.say("E. tables from the records")
    tables = build_tables(config, names, records, large)
    files = {"by_time": "by_time.csv", "by_K": "by_K.csv",
             "at_every_time": "hundred_or_more_events_at_every_time.csv",
             "hundred": "hundred_or_more_events.csv", "all_cases": "all_cases.csv"}
    keys = {"by_time": ("case", "time_t0"), "by_K": ("case", "K_from", "K_to"),
            "at_every_time": ("case", "time_t0"), "hundred": ("case",), "all_cases": ("cases",)}
    printed = [r for f in files.values() for r in table(run / f)]
    report.count("silent <= wrong outputs <= transforms in every row of the tables", len(printed),
                 sum(not int(r["silent"]) <= int(r["wrong_outputs"])
                     <= int(r.get("transforms") or r["wrong_outputs"]) for r in printed))
    for part, file in files.items():
        compare_rows(report, file, tables[part], table(run / file), keys[part])
    together = tables["all_cases"][0]
    report.note(f"my bootstrap of all cases together: {together['rate_times_q']:.3f} "
                f"({together['lo']:.3f} to {together['hi']:.3f}); ranges of the endpoints "
                f"{together['ranges'][0]:.3f}..{together['ranges'][1]:.3f} and "
                f"{together['ranges'][2]:.3f}..{together['ranges'][3]:.3f}")
    left_out = max(r["left_out"] for r in tables["by_time"] + tables["at_every_time"])
    report.note(f"terms left out of the pooled law: below {left_out:.1e} in every row")
    return tables


# ---- F: gates -------------------------------------------------------------------------------

def power(n, ratio, tail):
    """Probability that the exact interval with this tail excludes 1/q at a rate of ratio/q."""
    p, k = 1 / Q, int(n / Q)
    high = k
    while 1 - binomial_below(high - 1, n, p) >= tail:
        high += 1
    low = k
    while low >= 0 and binomial_below(low, n, p) >= tail:
        low -= 1
    return 1 - binomial_below(high - 1, n, ratio / Q) + binomial_below(low, n, ratio / Q)


def evaluate_gates(report, tables, stored):
    report.say("F. gates, evaluated here")
    hundred, together = tables["hundred"], tables["all_cases"][0]
    misses = [r["case"] for r in hundred if not r["corrected_lo"] <= 1 <= r["corrected_hi"]]
    gates = {"G1_every_case_at_1_over_q_from_100_events": bool(hundred) and not misses,
             "G2_all_cases_at_1_over_q_from_100_events": together["cases"] > 0
             and together["lo"] <= 1 <= together["hi"]}
    report.note(f"G1: {len(hundred)} cases, level {1 - 0.05 / max(len(hundred), 1):.4f}, "
                f"{len(misses)} without 1 in the corrected interval")
    report.note(f"G2: 1 in {together['lo']:.3f} to {together['hi']:.3f}; in the narrowest "
                f"plausible interval: {together['ranges'][1] <= 1 <= together['ranges'][2]}")
    if hundred:
        tail = 0.05 / len(hundred) / 2
        found = [power(r["wrong_outputs"], 1.3, tail) for r in hundred]
        report.note(f"G1 finds a rate of 1.3/q in one case with probability {min(found):.2f} to "
                    f"{max(found):.2f} (exact, corrected level); G2 finds 1.11/q in all with "
                    f"{power(together['wrong_outputs'], 1.11, 0.025):.2f} (exact 95 %)")
    saturated = [r for r in tables["by_time"] if r["smallest_K"] >= SATURATED]
    largest = max(r["bound_at_smallest_K"] for r in saturated) if saturated else np.nan
    over = [r for r in tables["by_time"] if r["outside_count"] > r["several_count"]]
    reported = {"largest_bound": largest, "outside_not_over_several": not over}
    report.note(f"reported: largest bound at the smallest K where every transform has "
                f"{SATURATED} events or more {largest:.3g}; times with more events outside the "
                f"alphabet than over one level: {len(over)}")
    for name in sorted(set(gates) | set(stored["gates"])):
        report.equal(f"{name}: mine, config.json", [True, True],
                     [bool(gates.get(name)), stored["gates"].get(name)])
    return gates, reported


# ---- G: log ---------------------------------------------------------------------------------

def log_lines(path):
    lines = []
    for line in Path(path).read_text().splitlines() if Path(path).is_file() else []:
        found = re.match(r"\[(\d{4}-\d\d-\d\d) (\d\d:\d\d):\d\d JST\] (.*)$", line)
        if found:
            lines.append((found[2], found[3]))
    return lines


def r0_lines(texts):
    pattern = (r"R0 (.+): batch equals the trace model and the converter-level model at every "
               r"time, (\d+) inputs, events compared ([\d ]+): (\w+)")
    return [m.groups() for m in (re.fullmatch(pattern, t) for t in texts) if m]


def check_log(report, config, names, run, gates, reported):
    report.say("G. log")
    lines = log_lines(ROOT / "logs/E19.1" / f"E19.1_{run.name}.log")
    texts = [t for _, t in lines]
    report.equal("first line names the run, last line is done",
                 [f"E19.1 run {run.name}", "done"], [texts[0], texts[-1]] if texts else ["", ""])
    r0 = r0_lines(texts)
    report.equal("R0 lines: every case in the order of the plan, inputs, one count per time, True",
                 [[n, str(config["R0_INPUTS"]), len(times_of(config, n)), "True"] for n in names],
                 [[g[0], g[1], len(g[2].split()), g[3]] for g in r0])
    done = [t for t in texts if t.startswith("cases done")]
    report.equal("progress lines", [f"cases done: {i} of {len(names)}"
                                    for i in range(1, len(names) + 1)], done)
    for name in ("by_time", "by_K", "hundred_or_more_events_at_every_time",
                 "hundred_or_more_events", "all_cases"):
        rows = table(run / f"{name}.csv")
        start = texts.index(name) if name in texts else len(texts)
        printed = [" ".join(t.split()) for t in texts[start + 1:start + 2 + len(rows)]]
        wanted = [" ".join(" ".join(rows[0].keys()).split())] if rows else []
        wanted += [" ".join(" ".join(r.values()).split()) for r in rows]
        report.equal(f"table {name} printed in the log equals the csv", wanted, printed)
    gate_lines = dict(re.fullmatch(r"(G\d_\w+): (PASS|FAIL)", t).groups()
                      for t in texts if re.fullmatch(r"G\d_\w+: (PASS|FAIL)", t))
    report.equal("gate lines of the log against my gates",
                 [f"{g}: {'PASS' if v else 'FAIL'}" for g, v in sorted(gates.items())],
                 [f"{g}: {gate_lines.get(g, 'missing')}" for g in sorted(gates)])
    bound = [re.fullmatch(r"largest bound \(q - 1\) m\^K at the smallest K, times with 100 events "
                          r"or more in every transform: (\S+)", t) for t in texts]
    bound = [m[1] for m in bound if m]
    consistent = [re.fullmatch(r"events outside the alphabet never more than events over one "
                               r"level: (\w+)", t) for t in texts]
    consistent = [m[1] for m in consistent if m]
    report.equal("reported lines of the log: largest bound and outside <= several",
                 [f"{reported['largest_bound']:.1e}", str(reported["outside_not_over_several"])],
                 [bound[0] if bound else "missing", consistent[0] if consistent else "missing"])
    return lines


# ---- H: Record ------------------------------------------------------------------------------

def number(text):
    return int(text.replace(" ", ""))


def same(text, value):
    """A number of the protocol equals my value at the precision at which it is written."""
    text = text.strip()
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return False
    if re.fullmatch(r"-?\d+(?: \d{3})*", text):
        return number(text) == round(value)
    if re.fullmatch(r"-?\d+(\.\d+)?e[+-]?\d+", text):
        mantissa = text.split("e")[0]
        digits = len(mantissa.split(".")[1]) if "." in mantissa else 0
        return f"{value:.{digits}e}" == f"{float(text):.{digits}e}"
    decimals = len(text.split(".")[1]) if "." in text else 0
    return f"{value:.{decimals}f}" == text


def first_from(rows):
    """Smallest K_from from which on every stratum has 1 in its exact interval."""
    good = [r["exact_lo"] <= 1 <= r["exact_hi"] for r in rows]
    start = len(rows)
    while start > 0 and good[start - 1]:
        start -= 1
    return int(rows[start]["K_from"]) if start < len(rows) else None


def check_record(report, config, names, tables, gates, reported, lines, run):
    report.say("H. numbers of the protocol and the Record")
    text = re.sub(r"\s+", " ", (ROOT / PROTOCOL).read_text())
    record = text.split("## Record", 1)[1] if "## Record" in text else ""
    results = []

    def claim(label, pattern, judge, where=None):
        found = re.search(pattern, record if where is None else where)
        try:
            good = bool(found) and bool(judge(*found.groups()))
        except (KeyError, IndexError, ValueError, TypeError, ZeroDivisionError):
            good = False
        results.append((label, good))

    geometry = {tuple(config["CASES"][n][:2]): n for n in names if config["CASES"][n][2] == 1}
    control = names[0]
    by_time = {(r["case"], r["time_t0"]): r for r in tables["by_time"]}
    by_k = {(r["case"], r["K_from"]): r for r in tables["by_K"]}
    strata = {n: [r for r in tables["by_K"] if r["case"] == n] for n in names}
    hundred, together = tables["hundred"], tables["all_cases"][0]
    rows = tables["by_time"]
    printed = {(r["case"], r["time_t0"]): r for r in table(run / "by_time.csv")}
    taus = config["TAUS"]
    early = config.get("EARLY", {})
    saturated = [r for r in rows if r["smallest_K"] >= SATURATED]

    def inside(r, low="exact_lo", high="exact_hi"):
        return r[low] <= 1 <= r[high]

    def from_on(name, low):
        return all(inside(r) for r in strata[name] if int(r["K_from"]) >= low)

    # parts
    claim("cases of cells, digits and spread as in the plan, spread of E1",
          r"(\w+) cases: cells and digits of (.+?) bits with the drift spread of E1 \(standard "
          r"deviation (\S+) of the drift exponent\), and \((\d), (\d)\) with (\d), (\d) and (\d) "
          r"times that spread",
          lambda n, pairs, sd, c, d, a, b, e: WORDS[n.lower()] == len(names) and float(sd) == NU_SD
          and [tuple(config["CASES"][x]) for x in names] ==
          [(int(p), int(q), 1) for p, q in re.findall(r"\((\d), (\d)\)", pairs)]
          + [(int(c), int(d), int(f)) for f in (a, b, e)], text)
    two_bit = [n for n in names[1:] if config["CASES"][n][0] == config["CASES"][control][0]]
    claim("the same seeds of the instances in every case; 2-bit cases share the control's cells",
          r"All cases use the same (\d+) seeds of the device instances \((\d+) to (\d+)\), so the "
          r"(\w+) other cases of 2-bit cells have the same cells as the control",
          lambda n, a, b, k: [int(n), int(a), int(b), WORDS[k]] ==
          [config["INSTANCES"], config["FIRST_SEED"], config["FIRST_SEED"] + config["INSTANCES"] - 1,
           len(two_bit)], text)
    spreads = sorted({config["CASES"][n][2] for n in names} - {1})
    claim("the spread cases as the control's devices at t^k",
          r"the three spread cases are the control's devices at (\S+(?: \d{3})?) to (\S+(?: \d{3})?)"
          r" t0, (\S+) to (\S+) t0 and (\S+) to (\S+) t0",
          lambda *v: len(v) == 2 * len(spreads) and all(
              same(v[2 * i], min(taus) ** k) and same(v[2 * i + 1], max(taus) ** k)
              for i, k in enumerate(spreads)), text)
    claim("common and early times as in the plan",
          r"Times: ([\d, and]+?) t0 for every case, and for the wider geometries also earlier times "
          r"at which a transform still has few events: (.+?)\. (\d+) instances, (\d+) uniform "
          r"inputs each per case and time",
          lambda common, rest, i, b: [float(v) for v in re.findall(r"[\d.]+", common)] == taus
          and {geometry[(int(c), int(d))]: [float(v) for v in re.findall(r"[\d.]+", t)]
               for t, c, d in re.findall(r"((?:[\d.]+(?:, | and )?)+) t0 for \((\d), (\d)\)",
                                         rest)} == {n: [float(v) for v in t]
                                                    for n, t in early.items()}
          and [int(i), int(b)] == [config["INSTANCES"], config["BATCH"]], text)
    claim("strata of K as in the plan", r"the rate for K = (.+?) or more\.",
          lambda s: written_strata(s) == [tuple(t) for t in config["K_STRATA"]], text)
    claim("4000 bootstrap replicates", r"bootstrap over the instances \((\d+) replicates\)",
          lambda r: int(r) == REPLICATES, text)
    claim("R0 on the first instance and R0_INPUTS inputs",
          r"R0: at every case and time, on instance (\d+) and (\d+) inputs",
          lambda i, n: [int(i), int(n)] == [config["FIRST_SEED"], config["R0_INPUTS"]], text)

    # power of the gates; my exact limits, so probabilities within 0.02 and rates within 0.01
    tail = 0.05 / max(len(hundred), 1) / 2
    per_case = [power(r["wrong_outputs"], 1.3, tail) for r in hundred]
    needed = [rate_for_power(r["wrong_outputs"], 0.8, tail) for r in hundred]
    claim("power: counts expected per case and in all, 1.3/q per case, 1.10/q in all",
          r"With (\d+) to (\d+) silent outputs expected per case and about (\d+) in all, a rate of "
          r"(\S+)/q in one case is found with a probability of (\S+) to (\S+) at that level \((\S+) "
          r"from (\S+)/q to (\S+)/q\), and (\S+)/q in all with (\S+)\.",
          lambda a, b, n, r, p1, p2, level, r1, r2, ra, pa: all(
              [int(a) <= min(r["expected_at_1_over_q"] for r in hundred) + 5,
               int(b) >= max(r["expected_at_1_over_q"] for r in hundred) - 5,
               abs(int(n) - together["expected_at_1_over_q"]) <= 5, float(r) == 1.3,
               abs(float(p1) - min(per_case)) <= 0.02, abs(float(p2) - max(per_case)) <= 0.02,
               float(level) == 0.8, abs(float(r1) - min(needed)) <= 0.01,
               abs(float(r2) - max(needed)) <= 0.01,
               abs(float(pa) - power(together["wrong_outputs"], float(ra), 0.025)) <= 0.02]), text)
    claim("two-level events in the alphabet: with 1-bit digits except at the largest exponent, "
          "never with wider digits",
          r"(with 1-bit digits a two-level event, 2 x 2\^e, also, except at the largest exponent, "
          r"and with wider digits, whose exponents are 2 or 4 apart, every two-level event leaves "
          r"it)", lambda _: all(two_level_rule(tuple(config["CASES"][n])) for n in names), text)

    # formal run
    times = [t for t, _ in lines]
    claim("run, start and end of the log",
          r"Formal run `(\S+)` \((\d\d:\d\d) to (\d\d:\d\d) JST\)",
          lambda r, a, b: [r, a, b] == [run.name, times[0], times[-1]])
    claim("tables and log named", r"tables in `(\S+?)/?`, log `(\S+)`",
          lambda t, log: Path(t) == run and log == f"logs/E19.1/E19.1_{run.name}.log")
    r0 = r0_lines([t for _, t in lines])
    compared = [int(v) for g in r0 for v in g[2].split()]
    claim("R0 for all cases at every time, range of the events compared",
          r"R0 (PASS) for all (\w+) cases at every time \(([\d ]+?) to ([\d ]+?) events compared\)",
          lambda p, n, a, b: WORDS[n.lower()] == len(names) == len(r0)
          and all(g[3] == "True" for g in r0) and [number(a), number(b)] ==
          [min(compared), max(compared)])
    claim("G1 and G2 pass", r"G1 and G2 (PASS)", lambda p: all(gates.values()))

    # by K
    def rate(name, low):
        return by_k[(name, str(low))]["rate_times_q"]

    first5 = names[:5]
    claim("by K: two events and 3 to 5 events",
          r"a transform with two events misses at (\d+)/q \(control\), (\d+)/q \(2-bit cells, "
          r"2-bit digits\), (\d+)/q \(2, 4\), (\d+)/q \(3, 1\) and (\d+)/q \(4, 4\); with 3 to 5 "
          r"events at (\d+)/q, (\d+)/q, (\d+)/q, (\d+)/q and (\d+)/q\.",
          lambda *v: all(same(a, rate(n, 2)) for a, n in zip(v[:5], first5))
          and all(same(a, rate(n, 3)) for a, n in zip(v[5:], first5)))
    pair = (control, geometry[(3, 1)])
    claim("by K: control, (2, 2), (3, 1) at 1/q in every stratum from 15 on; control and (3, 1) "
          "together at 10 to 14",
          r"From (\d+) events on, the rate of the control, of \(2, 2\) and of \(3, 1\) has 1/q "
          r"inside its exact interval in every stratum \(at (\d+) to (\d+) events the control and "
          r"\(3, 1\) together have (\d+) silent against (\S+)\)",
          lambda low, f, t, s, e: all(from_on(n, int(low)) for n in
                                      (control, geometry[(2, 2)], geometry[(3, 1)]))
          and all(by_k[(n, f)]["K_to"] == t for n in pair)
          and int(s) == sum(by_k[(n, f)]["silent"] for n in pair)
          and same(e, sum(by_k[(n, f)]["expected_at_1_over_q"] for n in pair)))
    wide = geometry[(2, 4)]
    claim("by K: (2, 4) with few transforms from 15 to 49 events, at 1/q from 50 on",
          r"\(2, 4\) has only (\d+) transforms between (\d+) and (\d+) events and is at 1/q from (\d+)"
          r" on \((\S+)/q, (\S+)/q to (\S+)/q, at (\d+) to (\d+)\)",
          lambda n, a, b, low, r, lo, hi, f, t: sum(
              x["transforms"] for x in strata[wide] if int(a) <= int(x["K_from"])
              and x["K_to"] and int(x["K_to"]) <= int(b)) == int(n) and from_on(wide, int(low))
          and same(r, rate(wide, f)) and same(lo, by_k[(wide, f)]["exact_lo"])
          and same(hi, by_k[(wide, f)]["exact_hi"]) and by_k[(wide, f)]["K_to"] == t)
    four = geometry[(4, 4)]
    claim("by K: 4-bit cells with 4-bit digits",
          r"4-bit cells with 4-bit digits need more: (\S+)/q \((\S+) to (\S+)\) at (\d+) to (\d+) "
          r"events, (\S+)/q \((\S+) to (\S+)\) at (\d+) to (\d+), (\S+)/q \((\S+) to (\S+)\) at "
          r"(\d+) to (\d+)",
          lambda *v: not inside(by_k[(four, v[3])]) and all(
              same(v[5 * i], by_k[(four, v[5 * i + 3])]["rate_times_q"])
              and same(v[5 * i + 1], by_k[(four, v[5 * i + 3])]["exact_lo"])
              and same(v[5 * i + 2], by_k[(four, v[5 * i + 3])]["exact_hi"])
              and by_k[(four, v[5 * i + 3])]["K_to"] == v[5 * i + 4] for i in range(3)))
    claim("by K: the cases with 1000 wrong outputs or more at 100 to 299 events together",
          r"The (\w+) cases with (\d+) wrong outputs or more at (\d+) to (\d+) events have together "
          r"(\d+) silent against (\S+), (\S+)/q \(exact (\S+) to (\S+)\)\.",
          lambda n, need, f, t, s, e, r, lo, hi: stratum_together(
              tables["by_K"], int(need), f, t, n, s, e, r, lo, hi))

    # by time
    claim("by time: the first early times of the wider geometries, inside the alphabet",
          r"miss far above 1/q: (\S+)/q at (\S+) t0 for \(2, 2\) \(mean K (\S+)\), (\S+)/q at (\S+)"
          r" t0 for \(2, 4\) \((\S+)\), (\S+)/q at (\S+) t0 for \(3, 1\) \((\S+)\), (\S+)/q at (\S+)"
          r" t0 for \(4, 4\) \((\S+)\); there all events are inside the alphabet",
          lambda *v: all(
              float(v[3 * i + 1]) == min(early[geometry[g]])
              and same(v[3 * i], by_time[(geometry[g], v[3 * i + 1])]["rate_times_q"])
              and same(v[3 * i + 2], by_time[(geometry[g], v[3 * i + 1])]["mean_K"])
              and by_time[(geometry[g], v[3 * i + 1])]["outside_count"] == 0
              for i, g in enumerate([(2, 2), (2, 4), (3, 1), (4, 4)])))
    common = [r for r in rows if float(r["time_t0"]) in taus]
    earlier = [r for r in rows if float(r["time_t0"]) not in taus]
    top = max(earlier, key=lambda r: r["events_outside"])
    claim("by time: where events leave the alphabet, and how many decisions are wrong",
          r"Events outside the alphabet appear only where every transform has hundreds of events: "
          r"up to (\S+) % at (\S+) t0 for \(4, 4\) and up to (\S+) % at the common times, with up "
          r"to (\S+) % of all converter decisions wrong",
          lambda a, t, b, c: min(r["smallest_K"] for r in rows if r["outside_count"] > 0) >= 100
          and same(a, 100 * top["events_outside"]) and top["time_t0"] == t and top["case"] == four
          and same(b, 100 * max(r["events_outside"] for r in common))
          and same(c, 100 * max(r["wrong_decisions"] for r in rows)))

    # law per instance
    low_k = [r for r in rows if r["smallest_K"] < SATURATED]
    excluded = [r for r in low_k if not (float(printed[(r["case"], r["time_t0"])]["law_lo"]) <= 1
                                         <= float(printed[(r["case"], r["time_t0"])]["law_hi"]))]
    degenerate = [r for r in excluded if r["silent"] == 0]
    agreeing = [r for r in low_k if r not in excluded]
    claim("law per instance: ratios with 1 inside, the row without an interval, the exceptions",
          r"agrees with the simulation wherever the smallest K is below (\d+) \(paired ratio (\S+) "
          r"to (\S+) with 1 inside the interval; the control at (\S+) t0 has (\d+) silent against "
          r"(\S+) and no interval\), except at (\S+) t0 for \(4, 4\), (\S+) \((\S+) to (\S+)\), and "
          r"at (\S+) t0 for \(2, 4\), (\S+) \((\S+) to (\S+)\)",
          lambda k, a, b, t0, s0, e0, t1, r1, l1, h1, t2, r2, l2, h2: int(k) == SATURATED
          and same(a, min(r["simulated_over_law_per_instance"] for r in agreeing))
          and same(b, max(r["simulated_over_law_per_instance"] for r in agreeing))
          and [(r["case"], r["time_t0"]) for r in degenerate] == [(control, t0)]
          and same(s0, by_time[(control, t0)]["silent"])
          and same(e0, by_time[(control, t0)]["law_per_instance_silent"])
          and sorted((r["case"], r["time_t0"]) for r in excluded if r not in degenerate)
          == sorted([(four, t1), (wide, t2)])
          and all(same(rr, by_time[(n, t)]["simulated_over_law_per_instance"])
                  and same(ll, float(printed[(n, t)]["law_lo"]))
                  and same(hh, float(printed[(n, t)]["law_hi"]))
                  for n, t, rr, ll, hh in ((four, t1, r1, l1, h1), (wide, t2, r2, l2, h2))))
    claim("law pooled over the instances, control at 40 and 63 t0",
          r"it deviates more for the control, (\S+)/q and (\S+)/q at (\S+) and (\S+) t0 against "
          r"(\S+)/q and (\S+)/q simulated",
          lambda a, b, t1, t2, c, d: same(a, by_time[(control, t1)]["one_mass_law_times_q"])
          and same(b, by_time[(control, t2)]["one_mass_law_times_q"])
          and same(c, by_time[(control, t1)]["rate_times_q"])
          and same(d, by_time[(control, t2)]["rate_times_q"]))

    # bound
    empty = [r for r in rows if r["smallest_K"] == 0]
    few = [r for r in rows if 0 < r["smallest_K"] < SATURATED]
    claim("bound: rows with a transform without events, rows with a smallest K from 1 to 99",
          r"The bound \(q - 1\) m\^K at the smallest K is q - 1 = (\S+) in the (\d+) rows with a "
          r"transform without events and (\S+) to (\S+) in the (\d+) rows with a smallest K from 1 "
          r"to (\d+)\.",
          lambda a, n0, lo, hi, n1, top_k: all(same(a, r["bound_at_smallest_K"]) for r in empty)
          and same(a, Q - 1) and int(n0) == len(empty) and int(n1) == len(few)
          and int(top_k) == SATURATED - 1
          and same(lo, min(r["bound_at_smallest_K"] for r in few))
          and same(hi, max(r["bound_at_smallest_K"] for r in few)))
    claim("bound: rows where every transform has 100 events or more",
          r"In the (\d+) rows where every transform has (\d+) events or more it is at most (\S+) "
          r"except for (\d)-bit cells and digits at (\S+) and (\S+) t0, (\S+) and (\S+) \(m = (\S+)\)",
          lambda n, k, most, c, t1, t2, b1, b2, m: int(n) == len(saturated)
          and int(k) == SATURATED
          and same(most, max(r["bound_at_smallest_K"] for r in saturated
                             if (r["case"], r["time_t0"]) not in ((four, t1), (four, t2))))
          and four == geometry[(int(c), int(c))]
          and same(b1, by_time[(four, t1)]["bound_at_smallest_K"])
          and same(b2, by_time[(four, t2)]["bound_at_smallest_K"])
          and same(m, by_time[(four, t1)]["largest_phi"])
          and same(m, by_time[(four, t2)]["largest_phi"]))

    # G1, G2
    claim("G1: level, silent counts, counts at 1/q, q x rate, corrected interval, control",
          r"exact interval at the level 1 - 0.05/(\d+) = (\S+)\): silent ([\d, and]+?) against "
          r"([\d., and]+?) at 1/q; q x rate (\S+) \((\S+) to (\S+)\), ([\d., and]+?), all intervals "
          r"containing 1\. The control has only (\d+) such transforms\.",
          lambda c, level, s, e, r1, lo, hi, rest, n: int(c) == len(hundred)
          and same(level, 1 - 0.05 / len(hundred))
          and [int(v) for v in re.findall(r"\d+", s)] == [r["silent"] for r in hundred]
          and len(re.findall(r"\d+\.\d+", e)) == len(hundred)
          and all(same(a, r["expected_at_1_over_q"]) for a, r in
                  zip(re.findall(r"\d+\.\d+", e), hundred))
          and all(same(a, r["rate_times_q"]) for a, r in
                  zip([r1] + re.findall(r"\d+\.\d+", rest), hundred))
          and same(lo, hundred[0]["corrected_lo"]) and same(hi, hundred[0]["corrected_hi"])
          and all(r["corrected_lo"] <= 1 <= r["corrected_hi"] for r in hundred)
          and control not in [r["case"] for r in hundred]
          and tables["with_100_events"][control]["transforms"] == int(n))
    claim("G2: cases, silent, wrong, count at 1/q, q x rate and interval",
          r"the (\w+) cases together, (\d+) silent of ([\d ]+?) wrong outputs against (\S+) at "
          r"1/q, q x rate (\S+) \((\S+) to (\S+)\)",
          lambda n, s, w, e, r, lo, hi: all(
              [WORDS[n.lower()] == together["cases"], same(s, together["silent"]),
               number(w) == together["wrong_outputs"], same(e, together["expected_at_1_over_q"]),
               same(r, together["rate_times_q"]),
               same(lo, float(table(run / "all_cases.csv")[0]["lo"])),
               same(hi, float(table(run / "all_cases.csv")[0]["hi"]))]))

    # rows of by_time.csv that exclude 1
    exact_out = [r for r in saturated if not inside(r)]
    boot_out = [r for r in saturated
                if not float(printed[(r["case"], r["time_t0"])]["lo"]) <= 1
                <= float(printed[(r["case"], r["time_t0"])]["hi"])]
    claim("by_time.csv: saturated rows, the one outside its exact interval, the count by chance",
          r"Of the (\d+) rows of `by_time.csv` where every transform has (\d+) events or more, "
          r"(\w+) excludes 1 from its exact 95 % interval, where about (\w+) are expected by "
          r"chance: the (.+?) at (\S+) t0, (\d+) silent against (\S+), (\S+) \(exact (\S+) to (\S+)\)",
          lambda n, k, one, chance, case, t, s, e, r, lo, hi: int(n) == len(saturated)
          and int(k) == SATURATED and WORDS[one] == len(exact_out)
          and [(x["case"], x["time_t0"]) for x in exact_out] == [(case, t)]
          and WORDS[chance] == round(0.05 * len(saturated))
          and same(s, by_time[(case, t)]["silent"])
          and same(e, by_time[(case, t)]["expected_at_1_over_q"])
          and same(r, by_time[(case, t)]["rate_times_q"])
          and same(lo, by_time[(case, t)]["exact_lo"]) and same(hi, by_time[(case, t)]["exact_hi"]))
    claim("by_time.csv: the bootstrap interval excludes 1 also at one more saturated row",
          r"the bootstrap interval, narrower, excludes 1 also for x (\d) at (\S+) t0, (\d+) silent "
          r"against (\S+), (\S+) \((\S+) to (\S+); exact (\S+) to (\S+)\)",
          lambda k, t, s, e, r, lo, hi, elo, ehi: sorted(
              (x["case"], x["time_t0"]) for x in boot_out) == sorted(
              {(x["case"], x["time_t0"]) for x in exact_out} | {(f"drift spread x {k}", t)})
          and same(s, by_time[(f"drift spread x {k}", t)]["silent"])
          and same(e, by_time[(f"drift spread x {k}", t)]["expected_at_1_over_q"])
          and same(r, by_time[(f"drift spread x {k}", t)]["rate_times_q"])
          and same(lo, float(printed[(f"drift spread x {k}", t)]["lo"]))
          and same(hi, float(printed[(f"drift spread x {k}", t)]["hi"]))
          and same(elo, by_time[(f"drift spread x {k}", t)]["exact_lo"])
          and same(ehi, by_time[(f"drift spread x {k}", t)]["exact_hi"])
          and float(hi) - float(lo) < float(ehi) - float(elo))
    claim("outside the alphabet never more than over one level (log)",
          r"(Events outside the alphabet never outnumber the events over one level \(log\))",
          lambda _: reported["outside_not_over_several"])
    for label, good in results:
        report.count(label, 1, int(not good))
    outside = [r for r in rows if not inside(r)]
    report.note(f"rows of by_time.csv whose exact interval excludes 1: {len(outside)} of "
                f"{len(rows)}, {len(exact_out)} of them among the {len(saturated)} rows where every "
                f"transform has {SATURATED} events or more ({0.05 * len(saturated):.1f} by chance)")
    heavy_four = [f"{r['time_t0']} t0: {r['bound_at_smallest_K']:.5g}" for r in saturated
                  if r["case"] == four and r["bound_at_smallest_K"] > 1e-12]
    report.note(f"bound of 4-bit cells and digits where it is not small, unrounded: "
                f"{'; '.join(heavy_four)}")
    report.note(f"power at 1.3/q per case {min(per_case):.3f} to {max(per_case):.3f}; 0.8 from "
                f"{min(needed):.3f}/q to {max(needed):.3f}/q; 1.10/q in all "
                f"{power(together['wrong_outputs'], 1.10, 0.025):.3f} (exact 95 %)")
    report.note("not traced here: the first run named in Known before the run, and the records said to be attached "
                "to the releases")


def rate_for_power(n, wanted, tail):
    """Smallest ratio (to 0.001) at which the exact interval excludes 1/q with that probability."""
    low, high = 1.0, 3.0
    while high - low > 1e-4:
        middle = (low + high) / 2
        low, high = (middle, high) if power(n, middle, tail) < wanted else (low, middle)
    return high


def two_level_rule(case):
    """Two-level values 2 a, a in A, are in A for 1-bit digits except at the largest exponent,
    and never for wider digits."""
    values = alphabet(case)
    inside = inside_of(case)
    doubled = inside[2 * values % Q]
    c, d, _, slices, digits = layout(case)
    top = pow(2, c * (slices - 1) + d * (digits - 1), Q)     # the largest exponent
    if case[1] == 1:
        return int(doubled.sum()) == len(values) - 2 and not doubled[
            np.isin(values, [top, Q - top])].any()
    return not doubled.any()


def stratum_together(rows, need, low, high, count, silent, expected, rate, lo, hi):
    here = [r for r in rows if r["K_from"] == low and r["K_to"] == high
            and r["wrong_outputs"] >= need]
    s = sum(r["silent"] for r in here)
    w = sum(r["wrong_outputs"] for r in here)
    exact = clopper_pearson(s, w)
    return (WORDS[count] == len(here) and int(silent) == s and same(expected, w / Q)
            and same(rate, Q * s / w) and same(lo, Q * exact[0]) and same(hi, Q * exact[1]))


def written_strata(text):
    """Strata as written: "1, 2, 3 to 5, ... and 1000" (or more) for the plan's last stratum."""
    found = [(int(a), int(b or a)) for a, b in re.findall(r"(\d+)(?: to (\d+))?", text)]
    return found[:-1] + [(found[-1][0], 10 ** 9)] if found else []


# ---- planted errors -------------------------------------------------------------------------

def plant(folder, run):
    """Copies of the run with one planted error each; the check has to fail on every one."""
    base = Path(os.path.relpath(Path(folder).resolve(), ROOT)) / "planted"
    records = run / "records/transforms.npz"
    log = Path("logs/E19.1") / f"E19.1_{run.name}.log"
    small = [PROTOCOL, PLAN, HERE, str(log), *(str(run / f) for f in (
        "by_time.csv", "by_K.csv", "hundred_or_more_events.csv",
        "hundred_or_more_events_at_every_time.csv", "all_cases.csv", "config.json"))]
    # every copy starts from one snapshot, so that the copies differ only by their planted error
    snapshot = base / "snapshot"
    if snapshot.exists():
        shutil.rmtree(snapshot)
    for f in [*small, str(records)]:
        (snapshot / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / f, snapshot / f)
    stored = json.loads((snapshot / run / "config.json").read_text())["config"]
    names = list(stored["CASES"])
    units = [u for u in complete_units(stored, names) if u[2] >= len(stored["TAUS"])]

    def edit(path, old, new):
        text = path.read_text()
        if text.count(old) != 1:
            raise SystemExit(f"planting failed: {old!r} not once in {path}")
        path.write_text(text.replace(old, new, 1))

    def change_records(tree, change):
        with np.load(snapshot / records) as archive:
            data = {name: archive[name] for name in archive.files}
        change(data)
        np.savez(tree / records, **data)

    def swapped(a):                           # two transforms of a rebuilt early unit
        position, k, j = units[-1]
        unit = a[f"case_{position}_K"][k, j]
        b = int(np.flatnonzero(unit != unit[0])[0])
        for f in ("K", "weight", "s0"):
            a[f"case_{position}_{f}"][k, j, [0, b]] = a[f"case_{position}_{f}"][k, j, [b, 0]]

    def made_silent(a):                       # a wrong transform at an early time gets s0 = 0
        position, j = 1, len(stored["TAUS"])
        index = np.argwhere((a[f"case_{position}_weight"][:, j] > 0)
                            & (a[f"case_{position}_s0"][:, j] != 0))[0]
        a[f"case_{position}_s0"][index[0], j, index[1]] = 0

    def moved(a):                             # one event of a rebuilt early unit changes value
        position, k, j = units[0]
        mass = a[f"case_{position}_mass"][k, j]
        values = np.flatnonzero(mass)
        mass[values[0]] -= 1
        mass[values[1]] += 1

    plants = [
        ("unchanged", "copy without a planted error", None),
        ("by_K_silent", "by_K.csv: one silent count + 1",
         lambda t: edit(t / run / "by_K.csv", "102004,102004,36,", "102004,102004,37,")),
        ("law_per_instance", "by_time.csv: one expected silent count of the law per instance",
         lambda t: edit(t / run / "by_time.csv", ",1011.0,1.140,", ",1001.0,1.140,")),
        ("law_interval", "by_time.csv: one paired interval of the law moved",
         lambda t: edit(t / run / "by_time.csv", ",1.064,1.002,1.125", ",1.064,0.950,1.125")),
        ("corrected", "hundred_or_more_events.csv: one corrected interval",
         lambda t: edit(t / run / "hundred_or_more_events.csv", "0.9929,0.847,1.382",
                        "0.9929,0.867,1.382")),
        ("bound", "hundred_or_more_events_at_every_time.csv: one bound",
         lambda t: edit(t / run / "hundred_or_more_events_at_every_time.csv", ",3.06e-22,",
                        ",3.06e-21,")),
        ("gate", "config.json: G1 false",
         lambda t: edit(t / run / "config.json",
                        '"G1_every_case_at_1_over_q_from_100_events": true',
                        '"G1_every_case_at_1_over_q_from_100_events": false')),
        ("plan", "plan: one early time changed",
         lambda t: edit(t / PLAN, "[1.08, 1.13, 1.2, 1.3]", "[1.09, 1.13, 1.2, 1.3]")),
        ("log_bound", "log: the reported largest bound",
         lambda t: edit(t / log, "every transform: 2.4e+02", "every transform: 2.4e+01")),
        ("record_by_K", "Record: 772/q -> 771/q for (4, 4) with two events",
         lambda t: edit(t / PROTOCOL, "772/q (4, 4)", "771/q (4, 4)")),
        ("records_swapped", "records: two transforms of a rebuilt early unit swapped",
         lambda t: change_records(t, swapped)),
        ("records_silent", "records: one wrong transform at an early time made silent",
         lambda t: change_records(t, made_silent)),
        ("records_mass", "records: one event of a rebuilt early unit moved to another value",
         lambda t: change_records(t, moved)),
    ]
    report = Report()
    report.say(f"E19.1 planted errors on copies of {run.name}")
    for name, text, change in plants:
        tree = base / name
        if tree.exists():
            shutil.rmtree(tree)
        for f in small:
            (tree / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(snapshot / f, tree / f)
        (tree / records).parent.mkdir(parents=True, exist_ok=True)
        if not name.startswith("records"):
            os.symlink(os.path.relpath(snapshot / records, (tree / records).parent),
                       tree / records)
        if change is not None:
            change(tree)
        command = [sys.executable, "-B", HERE, "--run", str(run), "--quick"]
        done = subprocess.run(command, cwd=tree, capture_output=True, text=True)
        failed = [re.fullmatch(r"\s*(.*?)\s+(\d+) values,\s+(\d+) differ\s+FAIL", line)
                  for line in done.stdout.splitlines()]
        failed = [f"{m[1]}: {m[3]} of {m[2]} differ" for m in failed if m]
        last = done.stdout.strip().splitlines()[-1] if done.stdout.strip() else "no output"
        if change is None:                   # the copy itself gives the verdict of the run
            report.note(f"{text}: {last}, {len(failed)} items fail")
            unchanged = set(failed)
        else:
            new = [f for f in failed if f not in unchanged]
            caught = last == "R3 independent check: FAIL" and done.returncode == 1 and new
            report.count(f"{text}: new failing items", 1, int(not caught))
            for line in new:
                report.note(line)
        if (tree / records).is_file() and not (tree / records).is_symlink():
            (tree / records).unlink()        # the large copy is not kept
    report.say(f"planted errors caught: {report.items - report.failed} of {report.items}")
    (base / "planted_errors.txt").write_text("\n".join(report.lines) + "\n")
    shutil.rmtree(snapshot)                  # the copies keep only their small files
    sys.exit(0 if report.passed else 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="results/E19.1/<run>")
    parser.add_argument("--quick", action="store_true",
                        help="rebuild only the instances and times with all their transforms")
    parser.add_argument("--plant", help="folder for copies of the run with planted errors")
    arguments = parser.parse_args()
    run = Path(arguments.run).resolve()
    folder = Path(arguments.plant).resolve() if arguments.plant else None
    os.chdir(ROOT)
    run = Path(os.path.relpath(run))
    if folder is not None:
        plant(folder, run)
    target = run / "independent_check.txt"
    target.unlink(missing_ok=True)
    stored = json.loads((run / "config.json").read_text())
    with np.load(run / "records/transforms.npz") as archive:
        records = {name: archive[name] for name in archive.files}

    report = Report()
    report.say(f"E19.1 independent check of {run.name}")
    config = check_plan(report, stored, run, records)
    names = list(config["CASES"])
    check_arithmetic(report, config, names, table(run / "by_time.csv"))
    check_converter(report, config, names, records, arguments.quick)
    check_identities(report, config, names, records)
    tables = check_tables(report, config, names, records, run,
                          LARGE // 2 if arguments.quick else LARGE)
    gates, reported = evaluate_gates(report, tables, stored)
    lines = check_log(report, config, names, run, gates, reported)
    check_record(report, config, names, tables, gates, reported, lines, run)
    report.say(f"items: {report.items}, failed: {report.failed}")
    report.say(f"R3 independent check: {'PASS' if report.passed else 'FAIL'}")
    target.write_text("\n".join(report.lines) + "\n")
    sys.exit(0 if report.passed else 1)


if __name__ == "__main__":
    main()
