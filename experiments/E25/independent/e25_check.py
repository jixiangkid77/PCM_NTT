"""Independent check of E25, from the protocol, the plan, the noise models of aihwkit 1.2.0 and a run.

I implement the three device fits with my own numpy code from the unmodified source files in
third_party/aihwkit_1_2_0_noise, compare my code with those files on shared normal draws (the files
run on a small numpy stand-in for torch that I wrote here), rebuild a subset of the cases (every calibration
of the converter and part C among them) with my own crossbar model and my own calibrations, compare
the statistics with the records, derive every table again from the records, evaluate the four gates
and trace the numbers of the Record. No code of the experiment is imported or read.

    python3 -B experiments/E25/independent/e25_check.py --run results/E25/<run>
"""
import argparse
import csv
import hashlib
import json
import os
import re
import runpy
import sys
import types
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[3]
PLAN = "experiments/E25/E25_config.py"
PROTOCOL = "experiments/E25/E25_protocol.md"
THIRD = "third_party/aihwkit_1_2_0_noise"
SDIST_SHA = "288b00aed52a99f578a2e7ac46fdbf2a9f07e4780c4307eae5827558f1bf2cba"

OUTCOMES = ["correct_output", "repaired", "rejected", "silent", "wrong_repair", "false_alarm"]
DIGITS = 13                                   # 1-bit input digits of a 13-bit input
K_BINS = 64                                   # last bin of the K histogram holds 63 and more
SEED = 25031                                  # draws of this script
Z_LIMIT = 4.0                                 # largest |z| of one statistical comparison
RMS_LIMIT = 1.5                               # largest root mean square of the z of a group
TOL_CDF = 0.01                                # bootstrap: tolerance on the level of a percentile
MIN_INSTANCES = 10                            # instances needed to compare a share or P2
PARTS = ["plan", "devices", "records", "tables", "rebuild", "gates", "record"]


class Report:
    """One line per item; every item counts the compared values and those that differ.

    Items of kind R3 decide the check; items of kind R4 trace the numbers of the Record.
    """

    def __init__(self):
        self.lines = []
        self.passed = {"R3": True, "R4": True}

    def say(self, line):
        self.lines.append(line)
        print(line, flush=True)

    def count(self, text, values, differ, may_be_empty=False, kind="R3"):
        good = differ == 0 and (values > 0 or may_be_empty)
        self.passed[kind] &= bool(good)
        self.say(f"  {text:<84s} {int(values):>9d} values, {int(differ):>7d} differ  "
                 f"{'ok' if good else 'FAIL'}")
        return good

    def equal(self, text, mine, theirs, may_be_empty=False, kind="R3"):
        return self.count(text, *difference(mine, theirs), may_be_empty, kind)


def difference(mine, theirs):
    a, b = np.asarray(mine, dtype=object), np.asarray(theirs, dtype=object)
    if a.shape != b.shape:
        size = max(a.size, b.size, 1)
        return size, size
    return a.size, int(sum(x != y for x, y in zip(a.ravel(), b.ravel())))


def table(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def sha256(path):
    path = Path(path)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"


# ---- arithmetic modulo q -------------------------------------------------------------------

def generator(q):
    factors = [p for p in range(2, q) if (q - 1) % p == 0 and all(p % r for r in range(2, p))]
    return next(g for g in range(2, q) if all(pow(g, (q - 1) // p, q) != 1 for p in factors))


def alphabet(q, bits):
    """Values +-2^(b s + d) mod q of one wrong decision by one level, sorted."""
    slices = -(-(q - 1).bit_length() // bits)
    powers = {pow(2, bits * s + d, q) for s in range(slices) for d in range(DIGITS)}
    return np.array(sorted(powers | {q - p for p in powers}), dtype=np.int64)


def stage_matrix(q, rows):
    """Matrix of an NTT of `rows` points; any primitive root gives the same rows in another order."""
    w = pow(generator(q), (q - 1) // rows, q)
    return np.array([[pow(w, i * j % rows, q) for j in range(rows)] for i in range(rows)],
                    dtype=np.int64), w


# ---- my implementation of the three device fits ------------------------------------------

MODELS = {
    "hermes1": dict(kind="hermes", devices=1, g_max=10.35, t0=200.0, t_read=512e-9, ref=10.35,
                    prog=[0.15781817, 2.32443916, -2.16310839, 0.68841818]),
    "hermes2": dict(kind="hermes", devices=2, g_max=20.7, t0=300.0, t_read=512e-9, ref=20.7,
                    prog=[0.16603222, 4.71806468, -8.48101252, 4.68961419]),
    "pcmlike": dict(kind="pcm", devices=0, g_max=25.0, t0=20.0, t_read=250e-9, ref=25.0,
                    prog=[0.26348, 1.9650, -1.1731]),
}


def programmed(m, target, z):
    """Target plus Gaussian noise whose deviation is a polynomial of target / g_max; no negatives."""
    x = target / m["g_max"]
    sigma = sum(c * x ** k for k, c in enumerate(m["prog"])) * m["g_max"] / m["ref"]
    return np.maximum(target + sigma * z, 0.0)


def drift_exponent(m, target, z):
    """|mean + spread * z|, both functions of the target relative to g_max."""
    x = np.maximum(np.abs(target / m["g_max"]), 1e-7)
    lx = np.log(x)
    if m["kind"] == "pcm":
        mean = np.clip(-0.0155 * lx + 0.0244, 0.049, 0.1)
        spread = np.clip(-0.0125 * lx - 0.0059, 0.008, 0.045)
    else:
        mean = np.where(x < 0.0945, np.clip(-0.0387 * lx - 0.0182, 0.0720, 0.13),
                        -0.0436 * x * x - 0.0126 * x + 0.0736)
        if m["devices"] == 1:
            spread = np.where(x < 0.3039, np.clip(-0.0120 * lx - 0.0023, 0.0124, 0.04),
                              -0.0165 * x * x + 0.0116 * x + 0.0104)
        else:
            spread = np.where(x < 0.3055, np.clip(-0.0117 * lx - 0.0057, 0.0091, 0.04),
                              -0.0118 * x * x + 0.0093 * x + 0.0073)
    return np.abs(mean + spread * z)


def read(m, prog, nu, t_inference, z):
    """Drift from t0 to t0 + t_inference and the 1/f noise accumulated since programming."""
    t = t_inference + m["t0"]
    drifted = prog * (t / m["t0"]) ** (-nu) if t > m["t0"] else prog
    x = np.abs(prog) / m["g_max"]
    with np.errstate(divide="ignore"):
        lx = np.log(x)
    if m["kind"] == "pcm":
        qs = np.minimum(0.0088 / np.maximum(x ** 0.65, 1e-3), 0.2)
    elif m["devices"] == 1:
        qs = np.where(x < 0.1591, np.clip(-0.0078 * lx + 0.0038, 0.0179, 0.04),
                      0.0664 * x ** 3 - 0.1352 * x ** 2 + 0.0768 * x + 0.0088)
    else:
        qs = np.where(x < 0.16, np.clip(-0.0117 * lx - 0.0069, 0.015, 0.04),
                      0.0069 * x ** 3 - 0.0280 * x ** 2 + 0.0211 * x + 0.0123)
    sigma = qs * np.sqrt(np.log((t + m["t_read"]) / (2 * m["t_read"])))
    return np.maximum(drifted + np.abs(drifted) * sigma * z, 0.0)


# ---- the source files on a numpy stand-in for torch ---------------------------------------

class Tensor:
    """The few elementwise operations of torch that the two source files use."""

    __array_ufunc__ = None                    # numpy scalars on the left defer to this class

    def __init__(self, data):
        self.a = np.array(data.a if isinstance(data, Tensor) else data, dtype=float, copy=True)

    @property
    def shape(self):
        return self.a.shape

    def clamp(self, min=None, max=None):      # noqa: A002 - the names of torch
        value = self.a
        if min is not None:
            value = np.maximum(value, min)
        if max is not None:
            value = np.minimum(value, max)
        return Tensor(value)

    def clamp_(self, min=None, max=None):     # noqa: A002
        self.a = self.clamp(min, max).a
        return self

    def __getitem__(self, key):
        return Tensor(self.a[_raw(key)])

    def __setitem__(self, key, value):
        self.a[_raw(key)] = _raw(value)

    def __neg__(self):
        return Tensor(-self.a)

    def numpy(self):
        return self.a


class _Mask(Tensor):
    def __init__(self, data):                 # pylint: disable=super-init-not-called
        self.a = np.asarray(data, dtype=bool)


def _raw(x):
    return x.a if isinstance(x, Tensor) else x


def _operator(function, reflected=False, mask=False):
    def apply(self, other):
        with np.errstate(divide="ignore", invalid="ignore"):
            value = function(_raw(other), self.a) if reflected else function(self.a, _raw(other))
        return _Mask(value) if mask else Tensor(value)
    return apply


for _name, _function in (("add", np.add), ("sub", np.subtract), ("mul", np.multiply),
                         ("truediv", np.true_divide), ("pow", np.power)):
    setattr(Tensor, f"__{_name}__", _operator(_function))
    setattr(Tensor, f"__r{_name}__", _operator(_function, reflected=True))
for _name, _function in (("lt", np.less), ("le", np.less_equal), ("gt", np.greater),
                         ("ge", np.greater_equal)):
    setattr(Tensor, f"__{_name}__", _operator(_function, mask=True))


class Draws:
    """Normal draws handed out in order to randn_like."""

    queue = []

    @classmethod
    def next(cls, like):
        value = cls.queue.pop(0)
        assert value.shape == like.shape, "draws out of order"
        return Tensor(value)


def _log(t):
    with np.errstate(divide="ignore"):
        return Tensor(np.log(t.a))


def _stand_in_modules():
    torch = types.ModuleType("torch")
    torch.Tensor = Tensor
    torch.abs = lambda t: Tensor(np.abs(t.a))
    torch.clamp = lambda t, min=None, max=None: t.clamp(min, max)   # noqa: A002
    torch.log = _log
    torch.randn_like = Draws.next
    torch.zeros_like = lambda t: Tensor(np.zeros(t.shape))
    torch.min = lambda t: Tensor(np.min(t.a))
    torch.max = lambda t: Tensor(np.max(t.a))
    torch.sort = lambda t: (Tensor(np.sort(t.a)),)
    torch.from_numpy = Tensor
    torch.equal = lambda a, b: bool(np.array_equal(a.a, b.a))
    autograd = types.ModuleType("torch.autograd")
    autograd.no_grad = lambda: (lambda function: function)
    torch.autograd = autograd

    class BaseNoiseModel:
        def __init__(self, g_converter=None):
            self.g_converter = g_converter

    class BaseConductanceConverter:
        pass

    class SinglePairConductanceConverter(BaseConductanceConverter):
        def __init__(self, g_max=None, g_min=None):
            self.g_max = 25.0 if g_max is None else g_max   # default of aihwkit 1.2.0
            self.g_min = 0.0 if g_min is None else g_min

    modules = {"torch": torch, "torch.autograd": autograd}
    for name in ("aihwkit", "aihwkit.inference", "aihwkit.inference.noise",
                 "aihwkit.inference.noise.base", "aihwkit.inference.converter",
                 "aihwkit.inference.converter.base", "aihwkit.inference.converter.conductance"):
        modules[name] = types.ModuleType(name)
    modules["aihwkit.inference.noise.base"].BaseNoiseModel = BaseNoiseModel
    modules["aihwkit.inference.converter.base"].BaseConductanceConverter = BaseConductanceConverter
    modules["aihwkit.inference.converter.conductance"].SinglePairConductanceConverter = \
        SinglePairConductanceConverter
    return modules


def load_source(path):
    """Executes one source file with the stand-in modules in place of torch and aihwkit."""
    stand_in = _stand_in_modules()
    saved = {name: sys.modules.get(name) for name in stand_in}
    sys.modules.update(stand_in)
    try:
        module = types.ModuleType(Path(path).stem)
        exec(compile(Path(path).read_text(), str(path), "exec"), module.__dict__)  # noqa: S102
    finally:
        for name, value in saved.items():
            if value is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value
    return module


# ---- my crossbar model --------------------------------------------------------------------

POPULATION, PER_LINE, REFERENCE, PER_LEVEL = range(4)     # order of CALIBRATIONS in the plan


def level_means(m, bits, times, rng, cells):
    """Mean read conductance of every level at each time over `cells` cells, and for the record
    the mean and spread of the deviation in levels after the population calibration."""
    top = 2 ** bits - 1
    reads = []
    for level in range(top + 1):
        target = np.full(cells, level / top * m["g_max"])
        prog = programmed(m, target, rng.standard_normal(cells))
        nu = drift_exponent(m, target, rng.standard_normal(cells))
        z = rng.standard_normal(cells)                   # read noise kept for all times
        reads.append([read(m, prog, nu, t, z) for t in times])
    means = np.array([[r.mean() for r in level] for level in reads])
    gain = (means[top] - means[0]) / top
    stats = {level: [(float(((r - means[0, j]) / gain[j] - level).mean()),
                      float(((r - means[0, j]) / gain[j] - level).std()))
                     for j, r in enumerate(reads[level])] for level in range(top + 1)}
    return means, stats


def deviations(g, levels, top, calibration, means, reference=None):
    """Deviation of every cell in levels after the calibration of the converter at this read.

    means: mean conductance of every level over the population cells at this time; reference:
    reads of the reference cells of the lowest and the highest level of this array.
    """
    low, high = means[0], means[top]
    offset, gain = low, (high - low) / top
    if calibration == PER_LINE:
        # least-squares line through the cells of each output line (the last axis)
        lm = levels.mean(axis=-1, keepdims=True)
        gm = g.mean(axis=-1, keepdims=True)
        spread = ((levels - lm) ** 2).sum(axis=-1, keepdims=True)
        slope = ((levels - lm) * (g - gm)).sum(axis=-1, keepdims=True) / np.where(spread, spread, 1)
        # a line with one level fixes one of the two: at level 0 its own offset with the gain of
        # the population, at a higher level its own gain with the offset of the population
        one_level = spread == 0
        all_low = one_level & (lm == 0)
        gain = np.where(one_level, np.where(all_low, gain, (gm - low) / np.where(lm, lm, 1)),
                        slope)
        offset = np.where(one_level, np.where(all_low, gm, low), gm - slope * lm)
    elif calibration == REFERENCE:
        offset = reference[0].mean()
        gain = (reference[1].mean() - offset) / top
    if calibration == PER_LEVEL:
        return (g - means[levels.astype(int)]) / gain
    return (g - offset) / gain - levels


def simulate(q, m, bits, rows, instances, batch, times, rng, cells, calibration, references=32):
    """Per instance and time the quantities of the records, from my own crossbar and devices."""
    top = 2 ** bits - 1
    slices = -(-(q - 1).bit_length() // bits)
    w_matrix, w = stage_matrix(q, rows)
    levels = np.stack([(w_matrix >> (bits * s)) & top for s in range(slices)]).astype(float)
    weights = np.array([[pow(2, bits * s + d, q) for d in range(DIGITS)] for s in range(slices)],
                       dtype=np.int64)
    values = alphabet(q, bits)
    in_alphabet = np.zeros(q, dtype=bool)
    in_alphabet[values] = True
    inverse_root = pow(w, q - 2, q)
    check_rows = np.array([[pow(inverse_root, r * i, q) for i in range(rows)] for r in range(3)],
                          dtype=np.int64)
    is_root = np.zeros(q, dtype=bool)
    is_root[[pow(inverse_root, i, q) for i in range(rows)]] = True
    inverse = np.array([0] + [pow(a, q - 2, q) for a in range(1, q)], dtype=np.int64)
    means, stats = level_means(m, bits, times, rng, cells)

    shape = (instances, len(times))
    out = {name: np.zeros(shape, dtype=np.int64) for name in
           ("events", "several", "outside", "wrong", "silent_s0", "right_with_events",
            "coefficients_in_A")}
    out["outcome"] = np.zeros(shape + (len(OUTCOMES),), dtype=np.int64)
    out["mass"] = np.zeros(shape + (len(values),), dtype=np.int64)
    out["weight"] = np.zeros(shape + (rows + 1,), dtype=np.int64)
    out["silent_by_weight"] = np.zeros(shape + (rows + 1,), dtype=np.int64)
    shifts = np.arange(DIGITS)[None, :, None]
    for k in range(instances):
        target = levels / top * m["g_max"]
        prog = programmed(m, target, rng.standard_normal(target.shape))
        nu = drift_exponent(m, target, rng.standard_normal(target.shape))
        z = rng.standard_normal(target.shape)            # read noise kept for all times
        if calibration == REFERENCE:
            ref_target = np.repeat([[0.0], [m["g_max"]]], references, axis=1)
            ref_prog = programmed(m, ref_target, rng.standard_normal(ref_target.shape))
            ref_nu = drift_exponent(m, ref_target, rng.standard_normal(ref_target.shape))
            ref_z = rng.standard_normal(ref_target.shape)
        for j, t in enumerate(times):
            g = read(m, prog, nu, t, z)
            reference = read(m, ref_prog, ref_nu, t, ref_z) if calibration == REFERENCE else None
            deviation = deviations(g, levels, top, calibration, means[:, j], reference)
            x = rng.integers(0, q, (rows, batch))
            drive = ((x[:, None, :] >> shifts) & 1).reshape(rows, DIGITS * batch).astype(float)
            # the exact column sum is an integer, so the wrong code is the rounded deviation
            error = np.rint(deviation @ drive).astype(np.int64).reshape(slices, rows, DIGITS,
                                                                       batch)
            s, i, d, b = np.nonzero(error)
            level = error[s, i, d, b]
            value = level * weights[s, d] % q
            known = in_alphabet[value]
            out["events"][k, j] = level.size
            out["several"][k, j] = np.count_nonzero(np.abs(level) >= 2)
            out["outside"][k, j] = np.count_nonzero(~known)
            out["mass"][k, j] = np.bincount(np.searchsorted(values, value[known]),
                                            minlength=len(values))
            events = np.bincount(b, minlength=batch)
            # sums of fewer than 2^40 are exact in double precision
            e = np.bincount(i * batch + b, weights=value, minlength=rows * batch)
            e = e.astype(np.int64).reshape(rows, batch) % q
            weight = np.count_nonzero(e, axis=0)
            wrong = weight > 0
            s0, s1, s2 = check_rows @ e % q
            clean = (s0 == 0) & (s1 == 0) & (s2 == 0)
            single = (s0 != 0) & is_root[s1 * inverse[s0] % q] & ((s0 * s2 - s1 * s1) % q == 0)
            code = np.full(batch, OUTCOMES.index("rejected"))
            code[~wrong] = OUTCOMES.index("correct_output")
            code[~wrong & ~clean] = OUTCOMES.index("false_alarm")
            code[wrong & clean] = OUTCOMES.index("silent")
            code[wrong & single & (weight == 1)] = OUTCOMES.index("repaired")
            code[wrong & single & (weight >= 2)] = OUTCOMES.index("wrong_repair")
            out["outcome"][k, j] = np.bincount(code, minlength=len(OUTCOMES))
            out["wrong"][k, j] = np.count_nonzero(wrong)
            out["silent_s0"][k, j] = np.count_nonzero(wrong & (s0 == 0))
            out["right_with_events"][k, j] = np.count_nonzero((events > 0) & ~wrong)
            out["weight"][k, j] = np.bincount(weight, minlength=rows + 1)
            out["silent_by_weight"][k, j] = np.bincount(weight[s0 == 0], minlength=rows + 1)
            out["coefficients_in_A"][k, j] = np.count_nonzero(in_alphabet[e[e != 0]])
    return out, stats


# ---- statistics ---------------------------------------------------------------------------

def ratio(a, b):
    """Ratio of sums over instances, its standard error from the spread of the instances, and
    the two sums (for the Poisson floor of the error of rare counts in z_value)."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    total = b.sum()
    if total == 0:
        return np.nan, np.nan, 0.0, 0.0
    r = a.sum() / total
    n = len(a)
    se = np.sqrt(n / (n - 1) * ((a - r * b) ** 2).sum()) / total if n > 1 else np.inf
    return r, se, a.sum(), total


def cancel_probability(mass, negative):
    """P2 = sum_a p(a) p(-a) of a mass over the alphabet."""
    total = mass.sum()
    if total == 0:
        return 0.0
    p = mass / total
    return float((p * p[negative]).sum())


def cancel_with_error(mass, negative, rng, replicates=300):
    """P2 of the pooled mass of the instances and its bootstrap standard error over instances."""
    value = cancel_probability(mass.sum(axis=0), negative)
    pick = rng.integers(0, len(mass), (replicates, len(mass)))
    boot = [cancel_probability(mass[p].sum(axis=0), negative) for p in pick]
    return value, float(np.std(boot, ddof=1)), None, None


def z_value(first, second):
    """Difference in units of its standard error.

    For a ratio of counts I take for each side at least the Poisson error of the pooled rate of
    both sides: the spread of the instances says nothing when a count is 0 in every instance.
    """
    (r1, e1, n1, d1), (r2, e2, n2, d2) = first, second
    if np.isnan(r1) or np.isnan(r2):
        return None
    v1, v2 = e1 ** 2, e2 ** 2
    if d1 is not None:
        pooled = (n1 + n2) / (d1 + d2)
        v1, v2 = max(v1, pooled / d1), max(v2, pooled / d2)
    scale = np.sqrt(v1 + v2)
    if scale == 0:
        return 0.0 if r1 == r2 else np.inf
    return (r1 - r2) / scale


def metrics(records, j, negative, rng, batch):
    """The compared quantities of one case at time j, each with its error over instances."""
    events = records["events"][:, j]
    wrong = records["wrong"][:, j]
    weight = records["weight"][:, j]
    coefficients = (weight * np.arange(weight.shape[-1])).sum(axis=-1)
    out = {"events per product": ratio(events, np.full(len(events), batch)),
           "share of wrong products": ratio(wrong, np.full(len(events), batch))}
    # the spread of the instances estimates the error of a share only when enough instances add
    # to its denominator; with one of them the error would come out as 0
    shares = {"share of events over one level": (records["several"][:, j], events),
              "share of events outside the alphabet": (records["outside"][:, j], events),
              "share of wrong outputs repaired": (records["outcome"][:, j, 1], wrong),
              "share of wrong coefficients in the alphabet":
                  (records["coefficients_in_A"][:, j], coefficients),
              "silent under s0 per wrong output": (records["silent_s0"][:, j], wrong)}
    for name, (numerator, denominator) in shares.items():
        if np.count_nonzero(denominator) >= MIN_INSTANCES:
            out[name] = ratio(numerator, denominator)
    # likewise the bootstrap of P2: with a few instances every replicate gives the same value
    if np.count_nonzero(records["mass"][:, j].sum(axis=-1)) >= MIN_INSTANCES:
        out["two draws of the mass cancel"] = cancel_with_error(records["mass"][:, j], negative, rng)
    return out


def binomial_cdf(k, n, p):
    """P(X <= k) for X ~ Binomial(n, p), summed in logarithms."""
    i = np.arange(k + 1, dtype=float)
    log_choose = np.concatenate([[0.0], np.cumsum(np.log((n - i[1:] + 1) / i[1:]))])
    terms = log_choose + i * np.log(p) + (n - i) * np.log1p(-p)
    top = terms.max()
    return float(np.exp(top) * np.exp(terms - top).sum())


def exact_interval(k, n):
    """Clopper-Pearson 95 % interval of k in n; for k = 0 the one-sided 95 % upper limit."""
    if k == 0:
        return 0.0, 1 - 0.05 ** (1 / n)

    def solve(count, target):                # p with P(X <= count) = target; it falls with p
        low, high = -60.0, 0.0               # in log p
        for _ in range(120):
            middle = (low + high) / 2
            low, high = (middle, high) if binomial_cdf(count, n, np.exp(middle)) > target \
                else (low, middle)
        return float(np.exp((low + high) / 2))

    return solve(k - 1, 0.975), 1.0 if k == n else solve(k, 0.025)


# ---- A: plan and files ---------------------------------------------------------------------

def check_plan(report, stored, run):
    report.say("A. plan and files")
    plan = {k: v for k, v in runpy.run_path(PLAN).items() if k.isupper()}
    smoke = plan.pop("SMOKE")
    if run.name.endswith("_smoke"):
        plan.update(smoke)
    plan = json.loads(json.dumps(plan))
    config = stored["config"]
    names = sorted(set(plan) | set(config))
    report.equal("parameters of the run against the plan",
                 [json.dumps(plan.get(n), sort_keys=True) for n in names],
                 [json.dumps(config.get(n), sort_keys=True) for n in names])
    files = stored["files"]
    present = [f for f in files if Path(f).is_file()]
    report.equal("SHA-256 of the files of the run that are in this tree",
                 [sha256(f) for f in present], [files[f] for f in present])
    report.say(f"    files of the run not in this tree, not compared: {len(files) - len(present)}")
    needed = [PLAN, f"{THIRD}/hermes.py", f"{THIRD}/pcm.py", f"{THIRD}/base.py"]
    report.count("plan and the three noise-model files are among them", len(needed),
                 sum(f not in present for f in needed))
    manifest = Path(f"{THIRD}/MANIFEST.md").read_text()
    listed = dict(re.findall(r"^\| (\S+) \| ([0-9a-f]{64}) \|$", manifest, re.M))
    report.equal("SHA-256 of the noise-model files against MANIFEST.md",
                 [sha256(f"{THIRD}/{name}") for name in sorted(listed)],
                 [listed[name] for name in sorted(listed)])
    report.equal("MANIFEST.md names the source distribution of aihwkit 1.2.0",
                 [True, 4], [SDIST_SHA in manifest, len(listed)])
    log = Path(f"logs/E25/E25_{run.name}.log")
    report.equal("log of the run is present and names the run", [True, True],
                 [log.is_file(), log.is_file() and f"E25 run {run.name}" in log.read_text()])


# ---- B: device models ----------------------------------------------------------------------

def check_devices(report, config, run):
    report.say("B. device models: my implementation against the source files")
    hermes = load_source(f"{THIRD}/hermes.py")
    pcm = load_source(f"{THIRD}/pcm.py")
    source = {"hermes1": hermes.HermesNoiseModel(num_devices=1),
              "hermes2": hermes.HermesNoiseModel(num_devices=2),
              "pcmlike": pcm.PCMLikeNoiseModel()}
    mine, theirs = [], []
    for name, model in source.items():
        m = MODELS[name]
        mine += [m["g_max"], m["t0"], m["t_read"], m["ref"], *m["prog"], 1.0, 1.0, 1.0]
        theirs += [model.g_max, model.t_0, model.t_read, model.prog_coeff_g_max_reference,
                   *model.prog_coeff, model.prog_noise_scale, model.read_noise_scale,
                   model.drift_scale]
    report.equal("constants of the three models (g_max, t0, t_read, programming fit, scales)",
                 mine, theirs)

    rng = np.random.default_rng([SEED, 1])
    relative = np.concatenate([[0.0, 1 / 3, 2 / 3, 1.0], np.linspace(0, 1, 1001),
                               10.0 ** np.linspace(-9, -0.3, 200),
                               np.outer([0.0945, 0.3039, 0.3055, 0.1591, 0.16],
                                        [1 - 1e-12, 1, 1 + 1e-12]).ravel()])
    times = [*config["TIMES_S"].values(), 1.0, 1.0e9]
    good = True
    for name, model in source.items():
        m = MODELS[name]
        target = np.repeat(relative * m["g_max"], 16)
        z_prog, z_nu = rng.standard_normal(target.size), rng.standard_normal(target.size)
        z_read = [rng.standard_normal(target.size) for _ in times]
        Draws.queue = [z_prog, z_nu]
        prog_source = model.apply_programming_noise_to_conductance(Tensor(target))
        nu_source = model.generate_drift_coefficients(Tensor(target))
        prog_mine = programmed(m, target, z_prog)
        nu_mine = drift_exponent(m, target, z_nu)
        pairs = [(prog_mine, prog_source.a), (nu_mine, nu_source.a)]
        for t, z in zip(times, z_read):
            Draws.queue = [z]
            read_source = model.apply_drift_noise_to_conductance(Tensor(prog_source),
                                                                 Tensor(nu_source), t)
            pairs.append((read(m, prog_mine, nu_mine, t, z), read_source.a))
        a = np.concatenate([p[0] for p in pairs])
        b = np.concatenate([p[1] for p in pairs])
        differ = np.abs(a - b) > 1e-12 * np.maximum(np.abs(a), np.abs(b))
        good &= report.count(f"{name}: programmed, exponent, read at {len(times)} times "
                             f"({target.size} cells, shared draws)", a.size,
                             int(np.count_nonzero(differ)))
        report.say(f"    {name}: bit-identical {np.count_nonzero(a == b)} of {a.size}, the others "
                   f"within 1e-12 (order of the operations)")
        # the grid must reach both sides of every point where a fit changes its formula or clips
        x, xp = target / m["g_max"], prog_mine / m["g_max"]
        if m["kind"] == "hermes":
            split = (0.3039, 0.1591) if m["devices"] == 1 else (0.3055, 0.16)
            points = [(x, 0.0945), (x, split[0]), (xp, split[1]),
                      (x, np.exp(-(0.13 + 0.0182) / 0.0387))]
        else:
            points = [(x, np.exp((0.0244 - 0.1) / 0.0155)), (x, np.exp((0.0244 - 0.049) / 0.0155)),
                      (x, np.exp(-(0.045 + 0.0059) / 0.0125)), (x, np.exp(-(0.008 + 0.0059) / 0.0125)),
                      (xp, (0.0088 / 0.2) ** (1 / 0.65))]
        sides = [np.count_nonzero(v < p) for v, p in points] + [np.count_nonzero(v > p)
                                                                for v, p in points]
        report.count(f"{name}: cells on both sides of each branch or clip point of the fits",
                     len(sides), sides.count(0))
    rows = table(run / "devices.csv")
    report.equal("devices.csv: models, every value equal (differ 0)",
                 [[n, "0"] for n in config["MODELS"]], [[r["model"], r["differ"]] for r in rows])
    report.say("    devices.csv compares the experiment's own implementation with the source on "
               "its draws; I cannot repeat it without them. Section F tests its outputs instead.")
    return {"G1_mine": bool(good)}


# ---- C: records and their identities -------------------------------------------------------

def case_list(config):
    """(part, device, bits, rows, calibration index, instances, batch) of every case."""
    cases = []
    for c, _ in enumerate(config["CALIBRATIONS"]):
        for name in config["MODELS"]:
            for bits in config["CELL_BITS"]:
                for rows in (config["ROWS"] if c == 0 else config["A_ROWS_OTHER"]):
                    cases.append(("A", name, bits, rows, c, config["A_INSTANCES"],
                                  config["A_BATCH"]))
    for calibration in config["B_CALIBRATIONS"]:
        c = config["CALIBRATIONS"].index(calibration)
        for name in config["MODELS"]:
            for rows in config["B_ROWS"]:
                cases.append(("B", name, config["B_CELL_BITS"], rows, c, config["B_INSTANCES"],
                              config["B_BATCH"]))
    for name, rows in config["C_CASES"]:
        cases.append(("C", name, config["B_CELL_BITS"], rows, 0, config["C_INSTANCES"],
                      config["C_BATCH"]))
    return cases


NAMES = ["events", "several", "outside", "wrong", "silent_s0", "right_with_events", "outcome", "K",
         "weight", "mass", "silent_by_weight", "coefficients_in_A"]


def key(part, name, bits, rows, calibration):
    return f"{part}_{name}_{bits}b_{rows}_{calibration}"


def case(records, *what):
    return {n: records[f"{key(*what)}__{n}"] for n in NAMES}


def check_records(report, config, records):
    report.say("C. records: shapes and identities")
    q, times = config["Q"], len(config["TIMES_S"])
    cases = case_list(config)
    wanted = sorted(f"{key(*c[:5])}__{n}" for c in cases for n in NAMES)
    report.equal("names of the arrays against the plan", wanted, sorted(records))
    shapes_mine, shapes_theirs = [], []
    for part, name, bits, rows, cal, instances, batch in cases:
        size = len(alphabet(q, bits))
        extra = {"outcome": (len(OUTCOMES),), "K": (K_BINS,), "weight": (rows + 1,),
                 "mass": (size,), "silent_by_weight": (rows + 1,)}
        for n in NAMES:
            shapes_mine.append(str((instances, times) + extra.get(n, ())))
            shapes_theirs.append(str(records.get(f"{key(part, name, bits, rows, cal)}__{n}",
                                                 np.zeros(0)).shape))
    report.equal("shapes of the arrays (instances, times, ...)", shapes_mine, shapes_theirs)

    checks = {}

    def add(text, holds):
        values, bad = checks.get(text, (0, 0))
        checks[text] = (values + holds.size, bad + int(np.count_nonzero(~holds)))

    for part, name, bits, rows, cal, instances, batch in cases:
        r = case(records, part, name, bits, rows, cal)
        slices = -(-(q - 1).bit_length() // bits)
        K, weight, outcome, by_weight = r["K"], r["weight"], r["outcome"], r["silent_by_weight"]
        clipped = K[..., -1] > 0
        sum_k = (K * np.arange(K_BINS)).sum(axis=-1)
        coefficients = (weight * np.arange(rows + 1)).sum(axis=-1)
        add("K histogram, weight histogram and outcomes each sum to the batch",
            np.stack([K.sum(-1), weight.sum(-1), outcome.sum(-1)]) == batch)
        add("events = sum of k K(k) where the K histogram is not clipped",
            np.where(clipped, True, sum_k == r["events"]))
        add("events >= sum of k K(k) where it is clipped (last bin 63+)",
            np.where(clipped, r["events"] >= sum_k, True))
        add("products without events: K(0) = batch - wrong - right_with_events",
            K[..., 0] == batch - r["wrong"] - r["right_with_events"])
        add("weight(0) = correct outputs = batch - wrong",
            (weight[..., 0] == batch - r["wrong"]) & (outcome[..., 0] == batch - r["wrong"]))
        add("one wrong coefficient is always repaired: repaired = weight(1)",
            outcome[..., 1] == weight[..., 1])
        add("rejected + silent + wrong repairs = outputs with two or more wrong coefficients",
            outcome[..., 2:5].sum(-1) == weight[..., 2:].sum(-1))
        add("no false alarm", outcome[..., 5] == 0)
        add("silent (three references) <= silent under s0 <= outputs with 2+ wrong",
            (outcome[..., 3] <= r["silent_s0"]) & (r["silent_s0"] <= weight[..., 2:].sum(-1)))
        add("s0 = 0 by weight: bin 0 = weight(0), bin 1 = 0, the rest sum to silent under s0",
            (by_weight[..., 0] == weight[..., 0]) & (by_weight[..., 1] == 0)
            & (by_weight[..., 1:].sum(-1) == r["silent_s0"]))
        add("s0 = 0 by weight <= weight histogram", np.all(by_weight <= weight, axis=-1))
        add("wrong coefficients in the alphabet <= wrong coefficients",
            r["coefficients_in_A"] <= coefficients)
        add("outside the alphabet <= over one level <= events",
            (r["outside"] <= r["several"]) & (r["several"] <= r["events"]))
        add("mass sums to the events inside the alphabet", r["mass"].sum(-1) ==
            r["events"] - r["outside"])
        add("events <= batch x rows x slices x digits",
            r["events"] <= batch * rows * slices * DIGITS)
        add("a product with one event is wrong: wrong >= K(1)", r["wrong"] >= K[..., 1])
        upto = min(rows, K_BINS - 1)
        at_least_w = np.cumsum(weight[..., ::-1], axis=-1)[..., ::-1][..., 1:upto + 1]
        at_least_k = np.cumsum(K[..., ::-1], axis=-1)[..., ::-1][..., 1:upto + 1]
        add("no more wrong coefficients than events: #(weight >= m) <= #(K >= m)",
            at_least_w <= at_least_k)
    for text, (values, bad) in checks.items():
        report.count(text, values, bad)
    # with two levels the per-level calibration is the population calibration
    level = config["CALIBRATIONS"].index("per level")
    same = [np.array_equal(records[f"{key('A', n, 1, rows, level)}__{f}"],
                           records[f"{key('A', n, 1, rows, 0)}__{f}"])
            for n in config["MODELS"] for rows in config["A_ROWS_OTHER"] for f in NAMES]
    report.count("1-bit cells: the records per level equal those of the population", len(same),
                 same.count(False))


# ---- D: tables -----------------------------------------------------------------------------

def events_rows(config, records):
    rows = []
    for part, name, bits, size, cal, instances, batch in case_list(config):
        if part != "A":
            continue
        r = case(records, part, name, bits, size, cal)
        for j, label in enumerate(config["TIMES_S"]):
            events = r["events"][:, j].sum()
            error = (r["events"][:, j] / batch).std(ddof=1) / np.sqrt(instances)
            share = (lambda n: f"{r[n][:, j].sum() / events:.4f}" if events else "")
            rows.append([config["CALIBRATIONS"][cal], name, str(bits), str(size), label,
                         f"{events / (instances * batch):.4g}", f"{error:.2g}",
                         f"{r['wrong'][:, j].sum() / (instances * batch):.4f}",
                         share("several"), share("outside")])
    return rows


def miss_rows(config, records):
    """Rows of miss.csv but the bootstrap limits, and the per-instance counts for the bootstrap."""
    q = config["Q"]
    values = alphabet(q, config["B_CELL_BITS"])
    negative = np.searchsorted(values, (q - values) % q)
    rows, pools = [], []
    for part, name, bits, size, cal, instances, batch in case_list(config):
        if part == "A":
            continue
        r = case(records, part, name, bits, size, cal)
        for j, label in enumerate(config["TIMES_S"]):
            events, wrong = r["events"][:, j].sum(), r["wrong"][:, j].sum()
            silent = r["silent_s0"][:, j].sum()
            outcome = r["outcome"][:, j].sum(axis=0)
            weight = r["weight"][:, j].sum(axis=0)
            coefficients = (weight * np.arange(size + 1)).sum()
            in_a = r["coefficients_in_A"][:, j].sum()
            many = r["wrong"][:, j] >= 100
            per = r["silent_s0"][many, j] / r["wrong"][many, j] * q
            lo, hi = exact_interval(int(silent), int(wrong)) if wrong else (np.nan, np.nan)
            three = weight[3:].sum()
            limit = 1 - 0.05 ** (1 / wrong) if wrong else np.nan
            if wrong and outcome[OUTCOMES.index("silent")]:
                limit = exact_interval(int(outcome[OUTCOMES.index("silent")]), int(wrong))[1]
            stat = (lambda f: f"{f(per):.2f}" if per.size else "")
            rows.append([part, config["CALIBRATIONS"][cal], name, str(size), label,
                         f"{events / (instances * batch):.4g}",
                         f"{r['outside'][:, j].sum() / events:.2e}" if events else "",
                         f"{cancel_probability(r['mass'][:, j].sum(axis=0), negative):.4f}",
                         f"{1 / len(values):.4f}", str(wrong), str(silent),
                         f"{silent / wrong * q:.2f}" if wrong else "nan",
                         f"{lo * q:.2f}", f"{hi * q:.2f}", str(int(many.sum())),
                         stat(np.median), stat(lambda v: np.percentile(v, 90)), stat(np.max),
                         str(weight[2]), str(r["silent_by_weight"][:, j, 2].sum()),
                         str(coefficients), f"{in_a / coefficients:.4f}" if coefficients else "",
                         str(three), f"{three * size / q ** 2:.2f}",
                         *(str(outcome[OUTCOMES.index(k)]) for k in
                           ("repaired", "rejected", "silent", "wrong_repair", "false_alarm")),
                         f"{limit:.1e}" if wrong else ""])
            pools.append((r["silent_s0"][:, j], r["wrong"][:, j]))
    return rows, pools


MISS_COLUMNS = ["part", "calibration", "device", "rows", "time", "mean_K", "outside_alphabet",
                "two_draws_cancel", "one_over_A", "wrong_outputs", "silent_s0", "rate_times_q",
                "exact_lo", "exact_hi", "instances_with_100_wrong", "instance_median",
                "instance_90", "instance_largest", "two_wrong", "two_wrong_silent_s0",
                "wrong_coefficients", "coefficients_in_A", "three_or_more_wrong",
                "wrong_repair_expected", "repaired", "rejected", "silent", "wrong_repair",
                "false_alarm", "silent_upper_limit"]


def log_blocks(text):
    """Rows of the tables of the log, as lists of words, by the line that starts each block."""
    lines = [re.sub(r"^\[[^\]]+\] ", "", line) for line in text.splitlines()]
    blocks, current = {}, None
    for line in lines:
        if line in ("devices", "events", "miss"):
            current = blocks.setdefault(line, [])
        elif current is not None and line.startswith(" "):
            current.append(line.split())
        else:
            current = None
    return {k: v[1:] for k, v in blocks.items()}


def bootstrap(silent, wrong, q, rng, replicates, chunk=2000):
    """q x (silent under s0) / (wrong outputs) of bootstrap replicates over instances.

    A replicate without a wrong output has no rate and is left out. It occurs only where no
    output is silent, so leaving it out or counting it as 0 gives the same limits (0).
    """
    n, result = len(wrong), []
    for start in range(0, replicates, chunk):
        pick = rng.integers(0, n, (min(chunk, replicates - start), n)).astype(np.int32)
        w = wrong[pick].sum(axis=1)
        result.append(silent[pick].sum(axis=1)[w > 0] / w[w > 0] * q)
    return np.concatenate(result)


def check_tables(report, config, records, run, text):
    report.say("D. tables from the records")
    q = config["Q"]
    columns = list(table(run / "events.csv")[0])
    report.equal("events.csv: every row and column", events_rows(config, records),
                 [[r[c] for c in columns] for r in table(run / "events.csv")])
    mine, pools = miss_rows(config, records)
    rows = table(run / "miss.csv")
    report.equal("miss.csv: every column but the bootstrap limits", mine,
                 [[r[c] for c in MISS_COLUMNS] for r in rows])

    # the seed of the bootstrap is not stated: I check the reported limits in distribution
    rng = np.random.default_rng([SEED, 2])
    bad = values = 0
    for (silent, wrong), row in zip(pools, rows):
        boot = bootstrap(silent, wrong, q, rng, 20000)
        for column, level in (("lo", 0.025), ("hi", 0.975)):
            values += 1
            if row[column] == "nan" or boot.size == 0:
                bad += not (row[column] == "nan" and boot.size == 0)
                continue
            limit = float(row[column])
            below = np.mean(boot < limit - 0.005 - 1e-9)
            up_to = np.mean(boot <= limit + 0.005 + 1e-9)
            bad += not (below <= level + TOL_CDF and up_to >= level - TOL_CDF)
    report.count(f"miss.csv: lo and hi at 2.5 % and 97.5 % of my bootstrap over instances "
                 f"(+-{TOL_CDF})", values, bad)

    blocks = log_blocks(text)
    for name in ("devices", "events", "miss"):
        csv_rows = table(run / f"{name}.csv")
        words = [" ".join(" ".join(r.values()).split()) for r in csv_rows]
        report.equal(f"log, table {name} against {name}.csv", words,
                     [" ".join(w) for w in blocks.get(name, [])])


# ---- E and F: statistics of independent instances ------------------------------------------

def compare_groups(report, title, pairs):
    """pairs: (quantity, z). One item per quantity: the count beyond Z_LIMIT and the RMS."""
    by_metric = {}
    for metric, z in pairs:
        if z is not None:
            by_metric.setdefault(metric, []).append(z)
    for metric, zs in by_metric.items():
        zs = np.array(zs)
        finite = zs[np.isfinite(zs)]
        rms = float(np.sqrt(np.mean(finite ** 2))) if finite.size else 0.0
        beyond = int(np.count_nonzero(~(np.abs(zs) <= Z_LIMIT))) + int(rms > RMS_LIMIT)
        report.count(f"{title}: {metric} (|z| <= {Z_LIMIT:g}, rms {rms:.2f})", zs.size, beyond)


def check_parts_agree(report, config, records):
    report.say("E. parts against each other (same devices and calibration, independent instances)")
    q = config["Q"]
    values = alphabet(q, 1)
    negative = np.searchsorted(values, (q - values) % q)
    rng = np.random.default_rng([SEED, 3])
    pairs = []
    couples = [(("A", n, 1, rows, config["CALIBRATIONS"].index(c)),
                ("B", n, 1, rows, config["CALIBRATIONS"].index(c)))
               for c in config["B_CALIBRATIONS"] for n in config["MODELS"]
               for rows in config["B_ROWS"]]
    couples += [(("B", n, 1, rows, 0), ("C", n, 1, rows, 0)) for n, rows in config["C_CASES"]]
    for first, second in couples:
        a, b = case(records, *first), case(records, *second)
        for j in range(len(config["TIMES_S"])):
            ma = metrics(a, j, negative, rng, config[f"{first[0]}_BATCH"])
            mb = metrics(b, j, negative, rng, config[f"{second[0]}_BATCH"])
            pairs += [(m, z_value(ma[m], mb[m])) for m in ma if m in mb]
    compare_groups(report, "A against B, B against C", pairs)


REBUILD = [  # bits, rows, calibration index, part, instances, batch, devices (None: all three)
    (1, 8, 0, "B", 128, 256, None), (1, 16, 0, "B", 128, 256, None), (1, 32, 0, "B", 48, 256, None),
    (2, 4, 0, "A", 48, 256, None), (2, 8, 0, "A", 48, 256, None),
    (1, 8, 1, "B", 128, 256, None), (1, 16, 1, "B", 128, 256, None), (1, 32, 1, "B", 48, 256, None),
    (2, 8, 1, "A", 48, 256, None),
    (1, 8, 2, "A", 48, 256, None), (1, 16, 2, "A", 48, 256, None), (2, 4, 2, "A", 48, 256, None),
    (2, 4, 3, "A", 48, 256, None), (2, 8, 3, "A", 48, 256, None),
    (1, 4, 0, "C", 768, 128, ("hermes1",)), (1, 16, 0, "C", 192, 256, ("pcmlike",))]


def check_rebuild(report, config, records, rebuild=REBUILD):
    report.say("F. rebuild with my devices, calibrations and crossbar model, against the records")
    q = config["Q"]
    times = list(config["TIMES_S"].values())
    pairs, info = [], {}
    for c, (bits, rows, cal, part, instances, batch, devices) in enumerate(rebuild):
        values = alphabet(q, bits)
        negative = np.searchsorted(values, (q - values) % q)
        for d, name in enumerate(config["MODELS"]):
            if devices is not None and name not in devices:
                continue
            rng = np.random.default_rng([SEED, 10, c, d])
            mine, stats = simulate(q, MODELS[name], bits, rows, instances, batch, times, rng,
                                   config["CALIBRATION_CELLS"], cal, config["REFERENCE_CELLS"])
            info.setdefault((bits, name), stats)
            theirs = case(records, part, name, bits, rows, cal)
            line, miss = [], []
            for j in range(len(times)):
                ours = metrics(mine, j, negative, rng, batch)
                recorded = metrics(theirs, j, negative, rng, config[f"{part}_BATCH"])
                pairs += [(m, z_value(ours[m], recorded[m])) for m in ours if m in recorded]
                line.append(f"{ours['events per product'][0]:.3g}/"
                            f"{recorded['events per product'][0]:.3g}")
                rate = [ratio(r["silent_s0"][:, j], r["wrong"][:, j])[0] * q for r in (mine, theirs)]
                miss.append(f"{rate[0]:.3g}/{rate[1]:.3g}")
            report.say(f"    {part} {name} {bits}-bit {rows:>2d} rows, {config['CALIBRATIONS'][cal]}"
                       f", mine/recorded, events per product: " + "  ".join(line))
            report.say(f"{'':>30s}q x silent under s0 per wrong output: " + "  ".join(miss))
    compare_groups(report, "rebuild against the records", pairs)
    report.say("    my devices after the population calibration, deviation in levels "
               "(mean, standard deviation) at the five times:")
    for (bits, name), stats in sorted(info.items()):
        for level, values in stats.items():
            report.say(f"      {name} {bits}-bit level {level}: " +
                       "  ".join(f"{m:+.4f} {s:.4f}" for m, s in values))


# ---- G: gates ------------------------------------------------------------------------------

def evaluate_gates(config, records, run, own):
    devices = table(run / "devices.csv")
    g1 = (len(devices) == len(config["MODELS"])
          and all(int(r["differ"]) == 0 and int(r["values"]) > 0 for r in devices))
    if own is not None:
        g1 &= own
    g2 = all(np.all(records[f"{key('A', n, 2, 256, 0)}__wrong"] == config["A_BATCH"])
             for n in config["MODELS"])
    g3, g4 = True, True
    for part, name, bits, rows, cal, instances, batch in case_list(config):
        if part == "A":
            continue
        r = case(records, part, name, bits, rows, cal)
        events = r["events"].sum(axis=0)
        mean_k = events / (instances * batch)
        share = r["outside"].sum(axis=0) / np.maximum(events, 1)
        g3 &= bool(np.all((share < 1e-3) | (mean_k > 100) | (events == 0)))
        g4 &= bool(r["outcome"][..., OUTCOMES.index("silent")].sum() == 0)
    return {"G1_devices_equal_the_source": bool(g1),
            "G2_every_product_wrong_at_2_bits_256_rows": bool(g2),
            "G3_alphabet_where_events_are_few": bool(g3),
            "G4_no_wrong_output_clean": bool(g4)}


def check_gates(report, gates, stored, text):
    report.say("G. gates")
    logged = dict(re.findall(r"^\[[^\]]+\] (G\d_\w+): (PASS|FAIL)$", text, re.M))
    for name in sorted(set(gates) | set(stored["gates"]) | set(logged)):
        report.equal(f"{name}: mine, config.json, log", [True, True, "PASS"],
                     [gates.get(name), stored["gates"].get(name), logged.get(name)])


# ---- H: the Record -------------------------------------------------------------------------

def record_text():
    text = Path(PROTOCOL).read_text()
    return re.sub(r"\s+", " ", text.split("## Record", 1)[1])


def check_record(report, config, records, run, text, gates):
    report.say("H. numbers of the Record (R4)")
    record = record_text()
    q = config["Q"]
    times = list(config["TIMES_S"])
    cal = {c: i for i, c in enumerate(config["CALIBRATIONS"])}
    line = cal["two-point, per line"]
    a_rate = {}
    for part, name, bits, rows, c, instances, batch in case_list(config):
        if part == "A":
            r = case(records, part, name, bits, rows, c)
            for j, t in enumerate(times):
                a_rate[name, bits, rows, c, t] = r["events"][:, j].sum() / (instances * batch)
    miss = {}
    for row in miss_rows(config, records)[0]:
        miss[row[0], row[1], row[2], int(row[3]), row[4]] = dict(zip(MISS_COLUMNS, row))
    miss_csv = {(r["part"], r["calibration"], r["device"], int(r["rows"]), r["time"]): r
                for r in table(run / "miss.csv")}
    full = {}                                # unrounded quantities of parts B and C
    for part, name, bits, rows, c, instances, batch in case_list(config):
        if part != "A":
            r = case(records, part, name, bits, rows, c)
            for j, t in enumerate(times):
                full[part, config["CALIBRATIONS"][c], name, rows, t] = dict(
                    K=r["events"][:, j].sum() / (instances * batch), r=r, j=j, rows=rows,
                    products=instances * batch)

    def places(value):
        return len(repr(value).split(".")[1]) if "." in repr(value) else 0

    def trace(text, written, value, tolerance, snippet):
        good = snippet in record and value is not None and abs(written - value) <= tolerance + 1e-12
        shown = "missing" if value is None else f"{value:.6g}"
        report.count(f"{text} (computed {shown})", 1, int(not good), kind="R4")

    def near(text, written, value, snippet):
        """A written number against an unrounded value, to the last digit written."""
        trace(text, written, value, 0.5 * 10 ** -places(written), snippet)

    def holds(text, condition, snippet):
        report.count(text, 1, int(not (snippet in record and condition)), kind="R4")

    stamps = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d:\d\d):\d\d JST\]", text, re.M)
    holds(f"run {run.name} from {stamps[0] if stamps else '?'} to "
          f"{stamps[-1] if stamps else '?'} JST",
          bool(stamps) and f"({stamps[0]} to {stamps[-1]} JST)" in record, f"`{run.name}`")
    holds("G1 to G4 PASS", all(gates.values()) and len(gates) == 4, "G1 to G4 PASS")
    devices = table(run / "devices.csv")
    holds("G1: 294 336 values per device, none differs",
          all(r["values"] == "294336" and r["differ"] == "0" for r in devices)
          and len(devices) == 3, "294 336 values per device compared, none differs")

    # part A, 2-bit cells, 256 rows, population
    big = {(n, t): a_rate[n, 2, 256, 0, t] for n in config["MODELS"] for t in times}
    least = min(big, key=big.get)
    trace("A, 2-bit, 256 rows: least events per product, at pcmlike t = 0", 1.69e4,
          big[least] if least == ("pcmlike", "0") else None, 50, "from 1.69e4 events per product "
          "(pcmlike, t = 0)")
    snippet = ("to 2.31e4 (hermes2 from 1 h on, hermes1 at 1 h and 1 day) and 2.32e4 (hermes1 "
               "from 30 days)")
    for name, labels, written in (("hermes2", times[1:], 2.31e4), ("hermes1", times[1:3], 2.31e4),
                                  ("hermes1", times[3:], 2.32e4)):
        for t in labels:
            trace(f"A, 2-bit, 256 rows, {name} at {t}", written, big[name, t], 50, snippet)
    trace("A, 2-bit, 256 rows: most events per product of all", 2.32e4, max(big.values()), 50,
          snippet)
    holds("A, 2-bit, 256 rows: every product wrong (G2)",
          gates["G2_every_product_wrong_at_2_bits_256_rows"], "every product is wrong")

    def share(name, field, t, rows=256, bits=2, c=0):
        r = case(records, "A", name, bits, rows, c)
        j = times.index(t)
        return r[field][:, j].sum() / r["events"][:, j].sum() * 100

    for name, over, out in (("pcmlike", 41, 10), ("hermes2", 51, 16), ("hermes1", 69, 32)):
        near(f"A, 2-bit, 256 rows, t = 0, {name}: % over one level", over,
             share(name, "several", "0"), f"{over} % ({name})")
        near(f"A, 2-bit, 256 rows, t = 0, {name}: % outside the alphabet", out,
             share(name, "outside", "0"), "10 %, 16 % and 32 % outside")
    near("A, 2-bit, 256 rows, by 30 days: largest % outside", 93,
         max(share(n, "outside", t) for n in config["MODELS"] for t in times[:4]),
         "by 30 days up to 93 % are outside")

    # part A, 1-bit cells
    for t, written, snippet in (
            ("0", {("hermes1", 4): 0.56, ("hermes1", 8): 9.2, ("hermes2", 4): "none",
                   ("hermes2", 8): 0.09, ("hermes2", 16): 4.3, ("pcmlike", 4): "none",
                   ("pcmlike", 8): "none", ("pcmlike", 16): 0.17, ("pcmlike", 32): 9.3},
             "hermes1 0.56 at 4 rows and 9.2 at 8 rows; hermes2 none at 4 rows, 0.09 at 8 and "
             "4.3 at 16; pcmlike none at 4 and 8 rows, 0.17 at 16 and 9.3 at 32"),
            ("1 year", {("hermes1", 4): 2.6, ("hermes1", 8): 24, ("hermes2", 4): 0,
                        ("hermes2", 8): 2.4, ("hermes2", 16): 33, ("pcmlike", 4): 0.39,
                        ("pcmlike", 8): 11, ("pcmlike", 16): 111, ("pcmlike", 32): 750},
             "After a year: hermes1 2.6 and 24, hermes2 0, 2.4 and 33, pcmlike 0.39, 11, 111 "
             "and 750")):
        for (name, rows), value in written.items():
            computed = a_rate[name, 1, rows, 0, t]
            if value == "none":
                holds(f"A, 1-bit, t = {t}, {name} {rows} rows: no event (computed {computed:.4g})",
                      computed == 0, snippet)
            else:
                near(f"A, 1-bit, t = {t}, {name} {rows} rows", value, computed, snippet)
    snippet = ("in part B (128 instances), hermes1 has a mean K of 0.084 at 8 rows and 6.0 at 16 "
               "(population 8.1 and 90), hermes2 0.016 at 16 rows and 2.8 at 32 (3.8 and 80), "
               "pcmlike 0.050 at 32 rows and 11.9 at 64 (9.4 and 230)")
    # 90, 80 and 230 are written to two significant digits
    for name, rows, fitted, population, tolerance in (
            ("hermes1", 8, 0.084, 8.1, 0.05), ("hermes1", 16, 6.0, 90, 5),
            ("hermes2", 16, 0.016, 3.8, 0.05), ("hermes2", 32, 2.8, 80, 5),
            ("pcmlike", 32, 0.050, 9.4, 0.05), ("pcmlike", 64, 11.9, 230, 5)):
        k_line = ("B", "two-point, per line", name, rows, "0")
        near(f"B, t = 0, per line, {name} {rows} rows: mean K", fitted, full[k_line]["K"], snippet)
        trace(f"B, t = 0, population, {name} {rows} rows: mean K", population,
              full[("B", "two-point, population", name, rows, "0")]["K"], tolerance, snippet)
    reference = cal["two-point, 32 reference cells"]
    snippet = "hermes1 at 8 rows 14.6, hermes2 at 16 rows 7.0, pcmlike at 32 rows 25"
    for name, rows, value in (("hermes1", 8, 14.6), ("hermes2", 16, 7.0), ("pcmlike", 32, 25)):
        near(f"A, 1-bit, t = 0, 32 reference cells, {name} {rows} rows", value,
             a_rate[name, 1, rows, reference, "0"], snippet)
    more = [a_rate[n, 1, r, reference, "0"] > a_rate[n, 1, r, 0, "0"]
            for n, r in (("hermes1", 8), ("hermes2", 16), ("pcmlike", 32))]
    every = [a_rate[k[:3] + (reference, k[4])] >= a_rate[k] for k in a_rate
             if k[3] == 0 and k[2] in config["A_ROWS_OTHER"] and a_rate[k] > 0]
    holds(f"A, 32 reference cells: more events than the population in the three examples (and "
          f"in {sum(every)} of {len(every)} cases and times with events)", all(more),
          "more events than with the population")
    level = cal["per level"]
    for name, values in (("hermes1", (24.9, 92.6, 24.9, 26.0)), ("hermes2", (5.3, 78.1, 5.3, 12.3))):
        computed = (a_rate[name, 2, 4, 0, "0"], a_rate[name, 2, 4, 0, "1 year"],
                    a_rate[name, 2, 4, level, "0"], a_rate[name, 2, 4, level, "1 year"])
        for label, w, c in zip(("population, t = 0", "population, 1 year", "per level, t = 0",
                                "per level, 1 year"), values, computed):
            near(f"A, 2-bit, 4 rows, {name}, {label}", w, c, f"{name} at 4 rows")
    same = all(np.array_equal(records[f"{key('A', n, 1, rows, level)}__{f}"],
                              records[f"{key('A', n, 1, rows, 0)}__{f}"])
               for n in config["MODELS"] for rows in config["A_ROWS_OTHER"] for f in NAMES)
    holds("A, 1-bit: per level equals the population", same,
          "With 1-bit cells it equals the population calibration")
    few_a = [k for k in a_rate if a_rate[k] < 100]
    outside_a = sum(int(case(records, "A", *k[:4])["outside"][:, times.index(k[4])].sum())
                    for k in few_a)
    holds(f"A: no event outside the alphabet where a product has fewer than 100 events (computed "
          f"{outside_a} in {len(few_a)} cases and times, both cell widths, every calibration)",
          outside_a == 0, "none where a product has fewer than 100 events")

    # parts B and C
    with_wrong = {k: v for k, v in miss.items() if int(v["wrong_outputs"]) > 0}
    few = {k: v for k, v in with_wrong.items() if full[k]["K"] <= 100}
    trace("B and C: cases and times with wrong outputs", 143, len(with_wrong), 0, "of 143 cases")
    trace("B and C: of them with a mean K of 100 or less", 90, len(few), 0, "90 have a mean K")
    top = max(few, key=lambda k: float(few[k]["outside_alphabet"] or 0))
    trace("B and C: largest share outside the alphabet there", 7.7e-7,
          float(few[top]["outside_alphabet"]), 0.05e-7, "7.7e-7")
    holds(f"B and C: it is hermes1, 16 rows, population, t = 0 (computed {top[2]}, {top[3]} rows, "
          f"{top[1]}, {top[4]})", top[1:] == ("two-point, population", "hermes1", 16, "0"),
          "(hermes1, 16 rows, population, t = 0")
    near("B and C: mean K there", 89.6, full[top]["K"], "K = 89.6)")
    values = alphabet(q, 1)
    negative = np.searchsorted(values, (q - values) % q)
    p2 = {k: cancel_probability(full[k]["r"]["mass"][:, full[k]["j"]].sum(axis=0), negative)
          for k in with_wrong}
    trace("B and C: least P2", 0, min(p2.values()), 0, "between 0 and 0.039")
    near("B and C: largest P2", 0.039, max(p2.values()), "between 0 and 0.039")
    trace("B and C: P2 = 0 (no pair a, -a in the mass)", 3,
          sum(v == 0 for v in p2.values()), 0, "(0 in three cases")
    in_a = [float(v["coefficients_in_A"]) * 100 for k, v in with_wrong.items() if full[k]["K"] <= 10]
    near("B and C, mean K 10 or less: least % of wrong coefficients in the alphabet", 13,
         min(in_a), "13 % to 100 %")
    near("B and C, mean K 10 or less: largest %", 100, max(in_a), "13 % to 100 %")

    window = {k: v for k, v in with_wrong.items() if 1 <= full[k]["K"] <= 50}
    rates = {k: float(v["rate_times_q"]) for k, v in window.items()}
    trace("miss: cases and times with a mean K from 1 to 50", 40, len(window), 0, "in the 40 cases")
    trace("miss: least q x rate among them", 0, min(rates.values()), 0.005, "from 0 to 60/q")
    near("miss: largest q x rate among them", 60, max(rates.values()), "from 0 to 60/q")
    examples = [(("B", "two-point, per line", "pcmlike", 32, "1 h"), "1.8", 1673, 213335, 60.24,
                 56.91, 63.50, "1673 of 213 335, 60.24/q (56.91 to 63.50)"),
                (("B", "two-point, per line", "hermes2", 32, "0"), "2.8", None, None, 53.64, 50.81,
                 56.49, "53.64/q (50.81 to 56.49)"),
                (("B", "two-point, per line", "pcmlike", 16, "30 days"), "2.4", None, None, 45.27,
                 41.55, 49.14, "45.27/q (41.55 to 49.14)"),
                (("C", "two-point, population", "pcmlike", 16, "1 h"), "2.9", 5458, 1335627, 31.39,
                 29.69, 33.07, "5458 of 1 335 627, 31.39/q (29.69 to 33.07)"),
                (("C", "two-point, population", "hermes1", 4, "0"), "0.61", None, None, 0.95, 0.05,
                 2.59, "(K = 0.61) 0.95/q (0.05 to 2.59)"),
                (("C", "two-point, population", "hermes2", 8, "0"), "0.10", None, None, 5.92, 0.50,
                 16.78, "(K = 0.10) 5.92/q (0.50 to 16.78)"),
                (("C", "two-point, population", "pcmlike", 16, "0"), "0.18", None, None, 8.81, 6.30,
                 12.03, "(K = 0.18) 8.81/q (6.30 to 12.03)")]
    for k, k_value, silent, wrong, rate, lo, hi, snippet in examples:
        v, c = miss[k], miss_csv[k]
        label = f"miss: {k[0]} {k[2]} {k[3]} rows {k[1]} {k[4]}"
        trace(f"{label}: mean K", float(k_value), full[k]["K"],
              0.5 * 10 ** -len(k_value.split(".")[1]), f"K = {k_value}")
        if silent is not None:
            trace(f"{label}: silent under s0", silent, int(v["silent_s0"]), 0, snippet)
            trace(f"{label}: wrong outputs", wrong, int(v["wrong_outputs"]), 0, snippet)
        trace(f"{label}: q x rate", rate, float(v["rate_times_q"]), 0.005, snippet)
        # the bootstrap limits come from the table; my check of them is in section D
        trace(f"{label}: bootstrap lo of the table", lo, float(c["lo"]), 0.005, snippet)
        trace(f"{label}: bootstrap hi of the table", hi, float(c["hi"]), 0.005, snippet)
    ranked = sorted(rates, key=rates.get, reverse=True)
    holds("miss: the first three listed are the three largest rates",
          ranked[:3] == [e[0] for e in examples[:3]], "The largest:")
    same_b = ("B", "two-point, population", "pcmlike", 16, "1 h")
    holds(f"miss: the fourth largest is the part-B case of the part-C example (computed "
          f"{ranked[3][0]} {ranked[3][2]} {ranked[3][3]} {ranked[3][1]} {ranked[3][4]})",
          ranked[3] == same_b, "the same case as in part B")
    trace("miss: that part-B case, q x rate", 32.14, float(miss[same_b]["rate_times_q"]), 0.005,
          "the same case as in part B, 32.14/q")
    for t, k_value, rate, lo, hi, snippet in (
            ("30 days", "0.37", 15.63, 10.17, 22.18, "15.63/q (10.17 to 22.18) at 30 days (K = 0.37)"),
            ("1 year", "0.94", 39.35, 32.76, 47.32, "39.35/q (32.76 to 47.32) after a year (K = 0.94")):
        k = ("B", "two-point, per line", "hermes2", 16, t)
        label = f"miss: B hermes2 16 rows per line {t}"
        near(f"{label}: mean K", float(k_value), full[k]["K"], f"K = {k_value}")
        trace(f"{label}: q x rate", rate, float(miss[k]["rate_times_q"]), 0.005, snippet)
        trace(f"{label}: bootstrap lo of the table", lo, float(miss_csv[k]["lo"]), 0.005, snippet)
        trace(f"{label}: bootstrap hi of the table", hi, float(miss_csv[k]["hi"]), 0.005, snippet)
    k = ("B", "two-point, per line", "hermes2", 16, "1 year")
    near("miss: B hermes2 16 rows per line 1 year: % of products wrong", 55,
         int(miss[k]["wrong_outputs"]) / full[k]["products"] * 100, "55 % of the products wrong")
    four = [e[0] for e in examples[:4]]
    wrong_share = [int(miss[k]["wrong_outputs"]) / full[k]["products"] * 100 for k in four]
    rejected = [int(miss[k]["rejected"]) / int(miss[k]["wrong_outputs"]) * 100 for k in four]
    others = [int(miss[k]["repaired"]) / (int(miss[k]["wrong_outputs"]) - int(miss[k]["rejected"]))
              for k in four]
    near("miss, the four cases: least % of products wrong", 81, min(wrong_share), "81 % to 93 %")
    near("miss, the four cases: most % of products wrong", 93, max(wrong_share), "81 % to 93 %")
    near("miss, the four cases: least % of wrong outputs rejected", 60, min(rejected),
         "60 % to 79 %")
    near("miss, the four cases: most % rejected", 79, max(rejected), "60 % to 79 %")
    holds(f"miss, the four cases: almost all the others repaired (computed least "
          f"{min(others):.5f})", min(others) > 0.999, "almost all the others repaired")
    below = [k for k in with_wrong if full[k]["K"] < 1]
    most = [full[k]["r"]["weight"][:, full[k]["j"], 1].sum() / int(with_wrong[k]["wrong_outputs"])
            for k in below]
    holds(f"miss: below one event per product most wrong outputs have one wrong coefficient "
          f"(computed least {min(most):.1%} over {len(below)} cases and times)",
          min(most) > 0.5, "most wrong outputs have one wrong coefficient")

    spread = {k: v for k, v in with_wrong.items() if v["instance_90"]}
    k90 = max(spread, key=lambda k: float(spread[k]["instance_90"]))
    near(f"instances: largest 90th percentile", 86, float(spread[k90]["instance_90"]),
         "reaches 86/q")
    holds(f"instances: it is pcmlike at 32 rows per line at 1 h (computed {k90[0]} {k90[2]} "
          f"{k90[3]} {k90[1]} {k90[4]})",
          k90 == ("B", "two-point, per line", "pcmlike", 32, "1 h"), "(pcmlike at 32 rows per line")
    kmax = max(spread, key=lambda k: float(spread[k]["instance_largest"]))
    near("instances: largest instance", 2595, float(spread[kmax]["instance_largest"]), "2595/q")
    holds(f"instances: it is hermes1 4 rows 30 days in C with 604 such instances, median 0 "
          f"(computed {kmax[0]} {kmax[2]} {kmax[3]} {kmax[4]}, "
          f"{spread[kmax]['instances_with_100_wrong']}, {spread[kmax]['instance_median']})",
          kmax == ("C", "two-point, population", "hermes1", 4, "30 days")
          and spread[kmax]["instances_with_100_wrong"] == "604"
          and float(spread[kmax]["instance_median"]) == 0, "604 such instances, median 0")

    large = {k: v for k, v in with_wrong.items() if full[k]["K"] >= 50}
    out_boot = [k for k in large if not float(miss_csv[k]["lo"]) <= 1 <= float(miss_csv[k]["hi"])]
    out_exact = [k for k in out_boot if not float(large[k]["exact_lo"]) <= 1
                 <= float(large[k]["exact_hi"])]
    trace("1/q: cases and times with a mean K of 50 or more", 59, len(large), 0, "In the 59 cases")
    trace("1/q outside the bootstrap interval of the table", 5, len(out_boot), 0,
          "outside the bootstrap interval in 5")
    rates_out = [float(large[k]["rate_times_q"]) for k in out_boot]
    trace("1/q outside: least rate", 0.62, min(rates_out, default=None), 0.005, "(0.62/q to 1.44/q")
    trace("1/q outside: largest rate", 1.44, max(rates_out, default=None), 0.005,
          "(0.62/q to 1.44/q")
    trace("of them also outside the exact interval", 4, len(out_exact), 0,
          "4 of them also outside the exact interval")
    near("about 3 expected at 95 %", 3, 0.05 * len(large), "about 3 being expected")

    two = sum(int(v["two_wrong"]) for v in miss.values())
    two_silent = sum(int(v["two_wrong_silent_s0"]) for v in miss.values())
    trace("outputs with two wrong coefficients", 2223005, two, 0, "2 223 005")
    trace("of them missed by s0", 20676, two_silent, 0, "20 676")
    trace("share missed", 9.3e-3, two_silent / two, 0.05e-3, "(9.3e-3")
    near("share missed, times q", 71, two_silent / two * q, "71/q)")

    wrong = sum(int(v["wrong_outputs"]) for v in miss.values())
    count = {c: sum(int(v[c]) for v in miss.values()) for c in
             ("repaired", "rejected", "silent", "wrong_repair", "false_alarm")}
    trace("rule all: wrong outputs of parts B and C", 34747481, wrong, 0, "34 747 481")
    holds("rule all: none clean (G4)", count["silent"] == 0 and gates["G4_no_wrong_output_clean"],
          "none is clean (G4)")
    trace("rule all: repaired", 6090767, count["repaired"], 0, "6 090 767 are repaired")
    trace("rule all: rejected", 28656690, count["rejected"], 0, "28 656 690 rejected")
    trace("rule all: repaired wrongly", 24, count["wrong_repair"], 0, "24 repaired wrongly")
    expected = sum(full[k]["r"]["weight"][:, full[k]["j"], 3:].sum() * full[k]["rows"] / q ** 2
                   for k in full)
    near("rule all: wrong repairs expected for uniform syndromes (unrounded sum)", 15.3, expected,
         "against 15.3 expected")
    holds("rule all: no false alarm", count["false_alarm"] == 0, "no false alarm")
    for label, pick, written, wanted, snippet in (
            ("mean K of 30 or less", lambda k: full[k]["K"] <= 30, 10, 2.5,
             "with a mean K of 30 or less, 10 wrong repairs against 2.5 expected"),
            ("mean K above 100", lambda k: full[k]["K"] > 100, 12, 11.6,
             "above 100 events, 12 against 11.6")):
        keys = [k for k in full if pick(k)]
        trace(f"rule all, {label}: wrong repairs", written,
              sum(int(miss[k]["wrong_repair"]) for k in keys), 0, snippet)
        near(f"rule all, {label}: expected", wanted,
             sum(full[k]["r"]["weight"][:, full[k]["j"], 3:].sum() * full[k]["rows"] / q ** 2
                 for k in keys), snippet)
        if written == 10:
            trace(f"rule all, {label}: outputs with three or more wrong coefficients", 7821494,
                  sum(int(full[k]["r"]["weight"][:, full[k]["j"], 3:].sum()) for k in keys), 0,
                  "(7 821 494 outputs")
    holds("silent_upper_limit of miss.csv is over all wrong outputs of a case (recomputed so in D)",
          True, "is over all wrong outputs of a case")
    four_or_more = sum(int(full[k]["r"]["weight"][:, full[k]["j"], 4:].sum()) for k in full)
    trace("rule all: outputs with four or more wrong coefficients", 25064537, four_or_more, 0,
          "25 064 537")
    trace("rule all: 95 % upper limit of the silent share over them", 1.2e-7,
          1 - 0.05 ** (1 / four_or_more), 0.05e-7, "is 1.2e-7")


# ---- main ----------------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="results/E25/<run>")
    parser.add_argument("--parts", default=",".join(PARTS),
                        help="comma-separated subset of " + ",".join(PARTS) + " (default: all)")
    arguments = parser.parse_args()
    parts = [p for p in arguments.parts.split(",") if p]
    if any(p not in PARTS for p in parts):
        raise SystemExit(f"unknown part; choose from {','.join(PARTS)}")
    run = Path(arguments.run).resolve()
    os.chdir(ROOT)
    run = Path(os.path.relpath(run))
    complete = parts == PARTS
    target = run / "independent_check.txt"
    if complete:
        target.unlink(missing_ok=True)
    stored = json.loads((run / "config.json").read_text())
    config = stored["config"]
    with np.load(run / "records/cases.npz") as archive:
        records = {name: archive[name] for name in archive.files}
    log = Path(f"logs/E25/E25_{run.name}.log")
    text = log.read_text() if log.is_file() else ""

    report = Report()
    report.say(f"E25 independent check of {run.name}")
    if "plan" in parts:
        check_plan(report, stored, run)
    own = check_devices(report, config, run)["G1_mine"] if "devices" in parts else None
    if "records" in parts:
        check_records(report, config, records)
    if "tables" in parts:
        check_tables(report, config, records, run, text)
    if "rebuild" in parts:
        check_parts_agree(report, config, records)
        check_rebuild(report, config, records)
    gates = evaluate_gates(config, records, run, own)
    if "gates" in parts:
        check_gates(report, gates, stored, text)
    if "record" in parts:
        check_record(report, config, records, run, text, gates)
        report.say(f"R4 numbers of the Record: {'PASS' if report.passed['R4'] else 'FAIL'}")
    verdict = "PASS" if report.passed["R3"] else "FAIL"
    if complete:
        report.say(f"R3 independent check: {verdict}")
        target.write_text("\n".join(report.lines) + "\n")
    else:
        report.say(f"partial check ({','.join(parts)}): {verdict}")
    sys.exit(0 if all(report.passed.values()) else 1)


if __name__ == "__main__":
    main()
