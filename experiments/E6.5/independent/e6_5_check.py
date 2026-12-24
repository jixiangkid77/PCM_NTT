"""Independent check of E6.5, written from the protocol and the plan alone.

usage: python experiments/E6.5/independent/e6_5_check.py --run results/E6.5/<run>

Nothing of src/pcm_ntt is used. For a subset of the instances I rebuild every
event with my own converter-level model and count the pairs one by one. The
probability of a decision comes from the characteristic function of its
residual, inverted without approximation, and is tested against single
decisions drawn at random. Law 3 multiplies the characteristic functions of all
decisions at every u. All tables and gates are recomputed from the records and
compared with the tables, the log and config.json of the run. The result goes to
the screen and to independent_check.txt in the run directory.
"""
import argparse
import csv
import hashlib
import json
import math
import re
import runpy
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
PLAN = ROOT / "experiments" / "E6.5" / "E6_5_config.py"

N, Q, ROOT_W = 256, 7681, 5685
SLICES, DIGITS = 7, 13
NU, SIGMA_NU = 0.06, 0.0015
FULL_SCALE = 1023
RELATIONS = ["same row and slice", "same row and digit", "same row, other slice and digit",
             "other row, same digit", "other row and digit"]
CLASSES = ["same row and slice, both digits below 9", "same row and slice, both digits 9 to 12"]
GATES = ["G1_alphabet_and_one_level", "G2_events_of_the_device_within_2_percent", "G3_same_row_and_slice",
         "G4_law_4_inside_its_paired_interval"]
# pairs of decisions in each relation
DECISION_PAIRS = np.array([N * SLICES * 78, N * 21 * DIGITS, N * 21 * 156,
                           N * (N - 1) // 2 * 49 * DIGITS, N * (N - 1) // 2 * 49 * 156])

W = np.array([[pow(ROOT_W, i * j % N, Q) for j in range(N)] for i in range(N)])
CELLS = np.stack([(W >> (2 * s)) & 3 for s in range(SLICES)]).astype(float)
VALUE = np.array([[pow(2, 2 * s + d, Q) for d in range(DIGITS)] for s in range(SLICES)])
ALPHABET = np.unique(np.concatenate([VALUE.ravel(), Q - VALUE.ravel()]))
# probability that digit d of a uniform input is 1: 3840/7681 or 3585/7681
ONE = np.array([((np.arange(Q) >> d) & 1).mean() for d in range(DIGITS)])
CLASS = (np.arange(DIGITS) >= 9).astype(int)
ONE_OF_CLASS = [ONE[0], ONE[12]]

# The recorded probabilities follow from a saddlepoint formula. Its relative error for 256
# cells is 0.1 to 0.15 % in the sums and always of the same sign, and doubles in a product
# of two probabilities. The limits are a quarter of the margin of gate G2 for sums and a
# tenth of that of gate G3 for products.
SINGLE, PRODUCT = 0.005, 0.01
# Events that cancel inside a coefficient: the recorded P(e=0) agrees with a sum over single
# pairs a, -a in a row. My product over the rows also holds combinations of three and more, such
# as a + a - 2a, and lies a few per cent higher in P(e=0) - P(no event). What counts is the
# effect on law 3; its limit is half a unit in the last printed digit of a rate.
CANCEL_EFFECT, CANCEL_TOTAL = 0.0005, 0.05
# Pairs of opposite signs of the device: a small difference of two large numbers, compared by
# itself. 2 % is a quarter of the half width of the 99 % interval of gate G3 at 1000 pairs. In
# the far tails the relative error of both inversions grows; where a block expects fewer than
# 0.01 pairs I compare the absolute difference in pairs instead.
OPPOSITE, FEW_PAIRS, FEW_LIMIT = 0.02, 0.01, 0.001
# The rejections of Poisson counts are random in the run and in my check; I compare them in
# standard errors of both.
NULL_DRAWS, NULL_LIMIT = 40, 4.0


class Report:
    def __init__(self):
        self.lines, self.good = [], True

    def say(self, text):
        self.lines.append(text)
        print(text, flush=True)

    def item(self, name, result, ok):
        self.good &= bool(ok)
        self.say(f"{name:<90s} {result:<44s} {'ok' if ok else 'FAIL'}")

    def equal(self, name, mine, theirs):
        mine, theirs = np.asarray(mine), np.asarray(theirs)
        if mine.shape != theirs.shape:
            return self.item(name, "shapes differ", False)
        bad = int(np.sum(mine != theirs))
        self.item(name, f"{mine.size} values, {bad} differ", bad == 0)

    def count(self, name, total, bad):
        self.item(name, f"{total} values, {bad} differ", total > 0 and bad == 0)

    def close(self, name, difference, limit):
        d = float(np.max(difference))
        self.item(name, f"largest difference {d:.2e}, limit {limit:.0e}", d <= limit)


# ------------------------------------------------------------------ the model

def exponents(seed):
    rng = np.random.default_rng(seed)
    return np.stack([NU + SIGMA_NU * rng.standard_normal((N, N)) for _ in range(SLICES)])


def simulate(nu, tau, x):
    """Every converter output; returns the list of events (transform, row, slice, digit, level)."""
    common = tau ** (-NU)
    read = CELLS * tau ** (-nu)
    found = []
    for d in range(DIGITS):
        bits = ((x >> d) & 1).astype(float)
        for s in range(SLICES):
            out = np.clip(np.rint(read[s] @ bits / common), 0, FULL_SCALE).astype(np.int64)
            level = out - np.rint(CELLS[s] @ bits).astype(np.int64)
            row, col = np.nonzero(level)
            found.append(np.stack([col, row, np.full_like(col, s), np.full_like(col, d), level[row, col]]))
    ev = np.concatenate(found, axis=1)
    return ev[:, np.argsort(ev[0], kind="stable")]


def count_pairs(ev, batch, chunk=2_000_000):
    """All pairs of events of one transform, one by one: pairs and pairs of the same sign by
    relation; pairs of the same row and slice with both digits below 9 and both 9 to 12; pairs
    of opposite signs at the same exponent 2s + d, in the same digit and in other digits."""
    t, row, s, d, level = ev
    end = np.searchsorted(t, np.arange(batch), side="right")
    later = end[t] - np.arange(t.size) - 1
    pairs, same = np.zeros(5, np.int64), np.zeros(5, np.int64)
    classes, cancel = np.zeros(2, np.int64), np.zeros(2, np.int64)
    cut = np.concatenate([[0], np.cumsum(later)])
    a = 0
    while a < t.size:
        b = max(a + 1, int(np.searchsorted(cut, cut[a] + chunk, side="right")) - 1)
        first = np.repeat(np.arange(a, b), later[a:b])
        second = first + 1 + np.arange(first.size) - np.repeat(cut[a:b] - cut[a], later[a:b])
        r, sl, di = row[first] == row[second], s[first] == s[second], d[first] == d[second]
        kind = np.where(r, np.where(sl, 0, np.where(di, 1, 2)), np.where(di, 3, 4))
        sign = level[first] * level[second] > 0
        pairs += np.bincount(kind, minlength=5)
        same += np.bincount(kind[sign], minlength=5)
        low, high = (d[first] < 9) & (d[second] < 9), (d[first] >= 9) & (d[second] >= 9)
        classes += [np.sum((kind == 0) & low), np.sum((kind == 0) & high)]
        can = (2 * s[first] + d[first] == 2 * s[second] + d[second]) & (level[first] * level[second] < 0)
        cancel += [np.sum(can & di), np.sum(can & ~di)]
        a = b
    return pairs, same, classes, cancel


def deviations(nu, tau):
    return CELLS * (tau ** (-nu) / tau ** (-NU) - 1.0)


def tails(dev, limit=0.5, period=4.0):
    """P(R > limit) and P(R < -limit) of R = sum_j D_j x_j for the rows of dev.

    On a period that contains the whole law of R the density is a Fourier series with the
    characteristic function as coefficients; its integral over each tail is taken term by term.
    The series of a row stops where the characteristic function is below 1e-14.
    Result: [class of digit, sign, row]."""
    dev = dev.reshape(-1, N)
    out = np.zeros((2, 2, len(dev)))
    reach = np.maximum(np.maximum(dev, 0).sum(1), np.maximum(-dev, 0).sum(1))
    rows = np.flatnonzero(reach > limit)            # the others can never leave the limits
    spread = np.sqrt((dev[rows] ** 2).sum(1) * 0.2489)
    order = np.argsort(-spread)
    rows, spread = rows[order], spread[order]
    step = np.exp(2j * np.pi * dev[rows] / period)
    power = np.ones_like(step)
    out[:, :, rows] = (period / 2 - limit) / period
    k = 0
    while True:
        k += 1
        t = 2 * np.pi * k / period
        a = int(np.searchsorted(-spread, -8.1 / t, side="right"))     # rows not yet finished
        if a == len(rows):
            return np.maximum(out, 0.0)
        power[a:] *= step[a:]
        upper = (np.exp(-1j * t * limit) - np.exp(-1j * t * period / 2)) / (1j * t)
        lower = (np.exp(1j * t * period / 2) - np.exp(1j * t * limit)) / (1j * t)
        for c, p in enumerate(ONE_OF_CLASS):
            phi = np.prod((1 - p) + p * power[a:], axis=1)
            out[c, 0, rows[a:]] += 2 / period * (phi * upper).real
            out[c, 1, rows[a:]] += 2 / period * (phi * lower).real


def decision_probabilities(nu, tau):
    """[row, slice, digit, sign] of one instance and time."""
    by_class = tails(deviations(nu, tau)).reshape(2, 2, SLICES, N)
    return by_class[CLASS].transpose(3, 2, 0, 1)


def expected_pairs(p):
    """Sum of p1 p2 over the pairs of decisions of each relation; p is [row, slice, digit]."""
    def half(total, single):
        return (np.sum(total ** 2) - np.sum(single)) / 2
    sq = p ** 2
    row_slice = half(p.sum(2), sq)
    row_digit = half(p.sum(1), sq)
    row = half(p.sum((1, 2)), sq)
    digit = half(p.sum((0, 1)), sq)
    return np.array([row_slice, row_digit, row - row_slice - row_digit, digit - row_digit,
                     half(p.sum(), sq) - row - digit + row_digit])


def expected_details(p):
    """Expected pairs of one transform for independent decisions; p is [row, slice, digit, sign].

    Returns the pairs of the same sign by relation, the pairs of the same row and slice in the two
    digit classes, and the pairs of opposite signs at the same exponent in the same digit and in
    other digits."""
    up, down = p[..., 0], p[..., 1]
    same = expected_pairs(up) + expected_pairs(down)
    either = p.sum(3)

    def row_slice(q):
        return (np.sum(q.sum(2) ** 2) - np.sum(q ** 2)) / 2
    classes = np.array([row_slice(either[:, :, :9]), row_slice(either[:, :, 9:])])
    total_up, total_down = up.sum(0), down.sum(0)                  # [slice, digit]
    same_digit = np.sum(total_up * total_down) - np.sum(up * down)
    exponent = 2 * np.arange(SLICES)[:, None] + np.arange(DIGITS)[None, :]
    other = 0.0
    for e in range(exponent.max() + 1):
        at = exponent == e
        other += total_up[at].sum() * total_down[at].sum() - np.sum(total_up[at] * total_down[at])
    return same, classes, np.array([same_digit, other])


def pair_cancellation(p):
    """P(e = 0) when a row is right only without events or with one positive and one negative
    event at the same exponent; and P(no event)."""
    either = p.sum(3)
    odds = p / (1 - either)[..., None]
    exponent = 2 * np.arange(SLICES)[:, None] + np.arange(DIGITS)[None, :]
    extra = np.zeros(N)
    for e in range(exponent.max() + 1):
        up, down = odds[:, exponent == e, 0], odds[:, exponent == e, 1]
        extra += up.sum(1) * down.sum(1) - (up * down).sum(1)
    none = np.prod(1 - either)
    return none * np.prod(1 + extra), none


def mass_of(p):
    """Expected events per transform for each value of the alphabet."""
    m = np.zeros(Q)
    for s in range(SLICES):
        for d in range(DIGITS):
            m[VALUE[s, d]] += p[:, s, d, 0].sum()
            m[Q - VALUE[s, d]] += p[:, s, d, 1].sum()
    return m[ALPHABET]


def independent_decisions(p):
    """P(S = 0), P(e = 0), P(no event) with all decisions independent.

    phi[row, u] is the product over the 91 decisions of the row; u and q - u are conjugate."""
    u = np.arange(Q // 2 + 1)
    weight = np.where(u == 0, 1.0, 2.0) / Q
    phi = np.ones((N, u.size), complex)
    for s in range(SLICES):
        for d in range(DIGITS):
            angle = 2 * np.pi * (u * VALUE[s, d] % Q) / Q
            up, down = p[:, s, d, 0][:, None], p[:, s, d, 1][:, None]
            phi *= 1 - (up + down) * (1 - np.cos(angle)) + 1j * (up - down) * np.sin(angle)
    zero_sum = np.sum(np.prod(phi, axis=0).real * weight)
    zero_output = np.prod(phi.real @ weight)
    return np.array([zero_sum, zero_output, np.prod(1 - p.sum(3))])


def independent_digits(ev, batch):
    """P(S = 0) and P(no event) with the digits independent and each digit as simulated."""
    phi, none = np.ones(Q, complex), 1.0
    for d in range(DIGITS):
        k = ev[3] == d
        total = np.zeros(batch, np.int64)
        np.add.at(total, ev[0, k], ev[4, k] * VALUE[ev[2, k], d])
        phi *= np.fft.fft(np.bincount(total % Q, minlength=Q) / batch)
        none *= 1 - np.unique(ev[0, k]).size / batch
    return np.array([phi.real.mean(), none])


# ---------------------------------------------------------------- the tables

COLUMNS = {
    "counts": ["time_t0", "mean_K", "smallest_instance", "largest_instance", "variance_over_mean_pooled",
               "median_inside_an_instance", "median_of_the_device", "instances_rejecting_poisson",
               "of_poisson_counts", "instances", "share_of_variance_between", "events", "events_of_the_device",
               "ratio", "lo", "hi"],
    "miss": ["time_t0", "transforms", "mean_K", "wrong_outputs", "silent", "rate", "lo", "hi", "exact_lo",
             "exact_hi", "in_units_of_1_over_q", "rate_given_K_1_or_more", "right_outputs_with_events",
             "of_the_device", "one_mass_poisson_K", "one_mass_measured_K", "device", "device_silent", "digits",
             "simulated_over_device", "device_lo", "device_hi", "simulated_over_digits", "digits_lo",
             "digits_hi"],
    "mass": ["time_t0", "K", "events", "values_seen", "distance_to_all", "of_resampled_instances",
             "distance_to_uniform", "distance_to_the_device", "P2", "lo", "hi"],
    "dependence": ["time_t0", "pair", "pairs", "opposite_sign", "opposite_sign_of_the_device",
                   "over_equal_probabilities", "over_the_device", "lo", "hi"],
    "cancel": ["time_t0", "same_digit", "same_digit_of_the_device", "same_digit_ratio", "same_digit_lo",
               "same_digit_hi", "other_digits", "other_digits_of_the_device", "other_digits_ratio",
               "other_digits_lo", "other_digits_hi"],
}
# columns of a random draw of the run, compared by their own item
ELSEWHERE = {"counts": {"of_poisson_counts"}}


def same_cell(text, value):
    """The printed cell is the value rounded in the format in which it is printed."""
    if value is None:
        return text == ""
    if isinstance(value, str):
        return text == value
    value = float(value)
    if math.isnan(value) or math.isinf(value):
        return text.lower() in ("nan", "inf", "-inf", "")
    if not re.fullmatch(r"-?\d+(\.\d+)?([eE][+-]\d+)?", text):
        return False
    printed = float(text)
    mantissa, _, power = text.lower().partition("e")
    places = len(mantissa.partition(".")[2])
    unit = 10.0 ** -places * (10.0 ** int(power) if power else 1.0)
    return abs(printed - value) <= 0.500001 * unit + 1e-12 * abs(value)


def interval(top, bottom, replicates=4000):
    top, bottom = np.asarray(top, float), np.asarray(bottom, float)
    pick = np.random.default_rng(1).integers(0, top.size, (replicates, top.size))
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.percentile(top[pick].sum(1) / bottom[pick].sum(1), [2.5, 97.5])


def ratio_of(top, bottom):
    with np.errstate(divide="ignore", invalid="ignore"):
        return float(np.sum(top) / np.sum(bottom))


def clopper_pearson(k, n):
    """Exact binomial interval, 2.5 % in each tail; for k = 0 the one-sided 95 % upper limit."""
    k, n = int(k), int(n)
    if k == 0:
        return 0.0, 1 - 0.05 ** (1 / n)
    log_factorial = np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, n + 1)))])

    def at_most(m, p):
        j = np.arange(m + 1)
        log = log_factorial[n] - log_factorial[j] - log_factorial[n - j] + j * np.log(p) + (n - j) * np.log1p(-p)
        top = log.max()
        return min(1.0, math.exp(top) * np.exp(log - top).sum())

    def root(f):
        """p where f(p) = 0.025, for f falling in p."""
        a, b = 0.0, 1.0
        for _ in range(200):
            c = (a + b) / 2
            a, b = (c, b) if f(c) > 0.025 else (a, c)
        return (a + b) / 2
    lo = root(lambda p: at_most(k - 1, p) - 0.95)       # P(X >= k) = 0.025
    hi = 1.0 if k == n else root(lambda p: at_most(k, p))
    return lo, hi


def chi_square_limit(freedom, z=2.3263478740408408):
    """0.99 quantile in the form of Wilson and Hilferty."""
    c = 2.0 / (9.0 * freedom)
    return freedom * (1 - c + z * np.sqrt(c)) ** 3


def one_mass(mass, chance_of_k):
    """P(sum of K draws = 0 | K >= 1) for draws from one mass on the alphabet."""
    p = mass / mass.sum()
    phi = np.exp(2j * np.pi * (np.outer(np.arange(Q), ALPHABET) % Q) / Q) @ p
    if np.isscalar(chance_of_k):
        value, none = np.exp(chance_of_k * (phi - 1)), np.exp(-chance_of_k)
    else:
        value, none = np.zeros(Q, complex), chance_of_k[0]
        for c in chance_of_k[::-1]:
            value = value * phi + c
    return (value.real.mean() - none) / (1 - none)


def squares_per_transform(r, batch):
    """Sum of p^2 over the decisions of one transform, from the events and pairs of the device."""
    events = r["events_device"] / batch
    return events ** 2 - 2 * r["pairs_device"].sum(2) / batch


def table_counts(r, plan, squares):
    rows, batch = [], plan["BATCH"]
    for j, tau in enumerate(plan["TAUS"]):
        k = r["K"][:, j].astype(float)
        mean, var = k.mean(1), k.var(1, ddof=1)
        some = mean > 0
        ratio = var[some] / mean[some]
        events = r["events_device"][:, j] / batch
        lo, hi = interval(k.sum(1), r["events_device"][:, j])
        rows.append(dict(
            time_t0=tau, mean_K=k.mean(), smallest_instance=mean.min(), largest_instance=mean.max(),
            variance_over_mean_pooled=k.var() / k.mean(), median_inside_an_instance=np.median(ratio),
            median_of_the_device=np.median((events - squares[:, j]) / events),
            instances_rejecting_poisson=np.sum((batch - 1) * ratio > chi_square_limit(batch - 1)),
            instances=len(k), share_of_variance_between=mean.var() / k.var(), events=k.sum(),
            events_of_the_device=r["events_device"][:, j].sum(),
            ratio=k.sum() / r["events_device"][:, j].sum(), lo=lo, hi=hi))
    return rows


def silent_parts(r, plan):
    """Silent outputs of the simulation, of law 3 and of law 4, [instance, time]."""
    batch = plan["BATCH"]
    silent = np.sum((r["weight"] > 0) & (r["s0"] == 0), axis=2)
    zero_sum, zero_output, none = np.moveaxis(r["device"], 2, 0)
    digit_sum, digit_none = np.moveaxis(r["digits"], 2, 0)
    digit_output = digit_none + zero_output - none
    return silent, batch * (zero_sum - zero_output), batch * (digit_sum - digit_output)


def table_miss(r, plan):
    rows, batch = [], plan["BATCH"]
    silent_all, law3, law4 = silent_parts(r, plan)
    for j, tau in enumerate(plan["TAUS"]):
        k, wrong, zero = r["K"][:, j], r["weight"][:, j] > 0, r["s0"][:, j] == 0
        silent = wrong & zero
        rate = silent.sum() / wrong.sum()
        lo, hi = interval(silent.sum(1), wrong.sum(1))
        exact_lo, exact_hi = clopper_pearson(silent.sum(), wrong.sum())
        zero_sum, zero_output, none = r["device"][:, j].T
        digit_sum, digit_none = r["digits"][:, j].T
        digit_output = digit_none + zero_output - none
        mass = r["mass"][:, j].sum((0, 1)).astype(float)
        device_lo, device_hi = interval(silent_all[:, j], law3[:, j])
        digits_lo, digits_hi = interval(silent_all[:, j], law4[:, j])
        rows.append(dict(
            time_t0=tau, transforms=k.size, mean_K=k.mean(), wrong_outputs=wrong.sum(), silent=silent.sum(),
            rate=rate, lo=lo, hi=hi, exact_lo=exact_lo, exact_hi=exact_hi, in_units_of_1_over_q=rate * Q,
            rate_given_K_1_or_more=np.sum((k > 0) & zero) / np.sum(k > 0),
            right_outputs_with_events=np.sum((k > 0) & ~wrong), of_the_device=batch * np.sum(zero_output - none),
            one_mass_poisson_K=one_mass(mass, float(k.mean())),
            one_mass_measured_K=one_mass(mass, np.bincount(k.ravel()) / k.size),
            device=np.sum(zero_sum - zero_output) / np.sum(1 - zero_output),
            device_silent=batch * np.sum(zero_sum - zero_output),
            digits=np.sum(digit_sum - digit_output) / np.sum(1 - digit_output),
            simulated_over_device=ratio_of(silent_all[:, j], law3[:, j]), device_lo=device_lo,
            device_hi=device_hi, simulated_over_digits=ratio_of(silent_all[:, j], law4[:, j]),
            digits_lo=digits_lo, digits_hi=digits_hi))
    # all times: an instance carries its transforms of every time
    top, three, four = silent_all.sum(1), law3.sum(1), law4.sum(1)
    device_lo, device_hi = interval(top, three)
    digits_lo, digits_hi = interval(top, four)
    last = {name: None for name in COLUMNS["miss"]}
    last.update(time_t0="all", transforms=r["K"].size, wrong_outputs=np.sum(r["weight"] > 0), silent=top.sum(),
                device_silent=three.sum(), simulated_over_device=ratio_of(top, three), device_lo=device_lo,
                device_hi=device_hi, simulated_over_digits=ratio_of(top, four), digits_lo=digits_lo,
                digits_hi=digits_hi)
    rows.append(last)
    return rows


def table_dependence(r, plan):
    rows = []
    opposite_device = r["pairs_device"] - r["same_sign_device"]
    for j, tau in enumerate(plan["TAUS"]):
        for c, name in enumerate(RELATIONS):
            pairs = r["pairs"][:, j, c]
            lo, hi = interval(pairs, r["pairs_device"][:, j, c])
            rows.append(dict(
                time_t0=tau, pair=name, pairs=pairs.sum(),
                opposite_sign=pairs.sum() - r["same_sign"][:, j, c].sum(),
                opposite_sign_of_the_device=opposite_device[:, j, c].sum(),
                over_equal_probabilities=ratio_of(pairs, r["pairs_uniform"][:, j, c]),
                over_the_device=ratio_of(pairs, r["pairs_device"][:, j, c]), lo=lo, hi=hi))
        for c, name in enumerate(CLASSES):
            pairs, device = r["pairs_classes"][:, j, c], r["pairs_classes_device"][:, j, c]
            lo, hi = interval(pairs, device)
            rows.append(dict(time_t0=tau, pair=name, pairs=pairs.sum(), opposite_sign=None,
                             opposite_sign_of_the_device=None, over_equal_probabilities=None,
                             over_the_device=ratio_of(pairs, device), lo=lo, hi=hi))
    return rows


def table_cancel(r, plan):
    rows = []
    for j, tau in enumerate(plan["TAUS"]):
        row = dict(time_t0=tau)
        for c, name in enumerate(("same_digit", "other_digits")):
            seen, device = r["cancel"][:, j, c], r["cancel_device"][:, j, c]
            lo, hi = interval(seen, device)
            row.update({name: seen.sum(), f"{name}_of_the_device": device.sum(),
                        f"{name}_ratio": ratio_of(seen, device), f"{name}_lo": lo, f"{name}_hi": hi})
        rows.append(row)
    return rows


def table_mass(r, plan):
    n = len(r["K"])
    everything = r["mass"].sum((0, 1, 2)) / r["mass"].sum()
    uniform = np.full(ALPHABET.size, 1 / ALPHABET.size)

    def distance(a, b):
        return 0.5 * np.abs(a - b).sum(-1)

    def row(time, stratum, counts, device):
        pooled = counts.sum(0)
        total = pooled.sum()
        p = pooled / total
        pick = np.random.default_rng(1).integers(0, n, (2000, n))
        again = counts[pick].sum(1).astype(float)
        again /= np.maximum(again.sum(1, keepdims=True), 1)
        lo, hi = np.percentile((again * again[:, ::-1]).sum(1), [2.5, 97.5])
        return dict(time_t0=time, K=stratum, events=total, values_seen=np.sum(pooled > 0),
                    distance_to_all=distance(p, everything), of_resampled_instances=distance(again, p).mean(),
                    distance_to_uniform=distance(p, uniform),
                    distance_to_the_device=None if device is None else distance(p, device / device.sum()),
                    P2=np.sum(p * p[::-1]), lo=lo, hi=hi)

    rows = [row(str(tau), "all", r["mass"][:, j].sum(1), r["mass_device"][:, j].sum(0))
            for j, tau in enumerate(plan["TAUS"])]
    rows += [row("all", name, r["mass"][:, :, c].sum(1), None) for c, (name, _, _) in enumerate(plan["STRATA"])]
    rows.append(row("all", "all", r["mass"].sum((1, 2)), r["mass_device"].sum((0, 1))))
    return rows


def poisson_rejections(r, plan):
    """Expected rejections of the variance test on Poisson counts with the mean of each instance,
    and its variance, by time; from my own draws."""
    batch = plan["BATCH"]
    limit = chi_square_limit(batch - 1)
    expected, variance = [], []
    for j in range(len(plan["TAUS"])):
        e = v = 0.0
        for a in range(len(r["K"])):
            mean = r["K"][a, j].mean()
            if mean == 0:
                continue
            draws = np.random.default_rng([66, a, j]).poisson(mean, (NULL_DRAWS, batch)).astype(float)
            m = draws.mean(1)
            with np.errstate(divide="ignore", invalid="ignore"):
                reject = (m > 0) & ((batch - 1) * draws.var(1, ddof=1) / m > limit)
            f = (reject.sum() + 0.5) / (NULL_DRAWS + 1)
            e += reject.mean()
            v += f * (1 - f)
        expected.append(e)
        variance.append(v)
    return np.array(expected), np.array(variance)


# --------------------------------------------------------------- the check

def check_plan(rep, run, config, r):
    plan = {k: v for k, v in runpy.run_path(str(PLAN)).items() if k.isupper()}
    smoke = plan.pop("SMOKE", {})
    if run.name.endswith("_smoke"):
        plan.update(smoke)
    plan = json.loads(json.dumps(plan))
    keys = sorted(set(plan) | set(config["config"]))
    rep.count("A  plan of the run against the plan file", len(keys),
              sum(plan.get(k) != config["config"].get(k) for k in keys))
    bad = 0
    for name, digest in config["files"].items():
        path = ROOT / name
        bad += not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest
    rep.count("A  sha256 of the files of the run", len(config["files"]), bad)
    powers = {pow(ROOT_W, k, Q) for k in range(1, N + 1)}
    good = len(powers) == N and pow(ROOT_W, N, Q) == 1 and (plan["N"], plan["Q"]) == (N, Q)
    rep.item("A  order of the primitive root", f"{len(powers)} different powers", good)
    n, t, b = plan["INSTANCES"], len(plan["TAUS"]), plan["BATCH"]
    shapes = dict(K=(b,), weight=(b,), s0=(b,), outside=(), mass=(5, 50), pairs=(5,), same_sign=(5,),
                  pairs_uniform=(5,), pairs_device=(5,), events_device=(), mass_device=(50,), device=(3,),
                  digits=(2,), several=(), largest_level=(), pairs_classes=(2,), pairs_classes_device=(2,),
                  cancel=(2,), cancel_device=(2,), same_sign_device=(5,), p_squares=())
    wrong = [k for k, s in shapes.items() if k not in r or r[k].shape != (n, t) + s]
    rep.count("A  shapes of the records" + (": " + ", ".join(wrong) if wrong else ""), len(shapes), len(wrong))
    rep.equal("A  times of the records", np.broadcast_to(plan["TAUS"], r["tau"].shape), r["tau"])
    return plan


def check_records(rep, plan, r):
    """Relations that hold for every instance, whatever the model."""
    k, weight, s0, mass = r["K"], r["weight"], r["s0"], r["mass"]
    inside = np.stack([np.where((k >= lo) & (k <= hi), k, 0).sum(2) for _, lo, hi in plan["STRATA"]], axis=2)
    if r["outside"].sum() == 0:
        rep.equal("B  all instances: events of each stratum, K against mass", inside, mass.sum(3))
    else:
        rep.equal("B  all instances: events, K against mass and outside", k.sum(2),
                  mass.sum((2, 3)) + r["outside"])
    rep.equal("B  all instances: pairs against K(K-1)/2", (k * (k - 1) // 2).sum(2), r["pairs"].sum(2))
    one = np.stack([[np.bincount(s0[a, j][k[a, j] == 1], minlength=Q)[ALPHABET] for j in range(k.shape[1])]
                    for a in range(k.shape[0])])
    rep.equal("B  all instances: s0 of transforms with one event against mass", one, mass[:, :, 0])
    impossible = (weight > k) | ((k > 0) & (weight == 0) & (k < 2)) | ((k == 0) & (s0 != 0)) | \
        ((weight == 0) & (s0 != 0)) | ((weight == 1) & (s0 == 0)) | (s0 < 0) | (s0 >= Q)
    rep.count("B  all instances: K, weight and s0 possible together", k.size, int(impossible.sum()))
    opposite = r["pairs"] - r["same_sign"]
    rep.count("B  all instances: pairs of the same sign not above the pairs", r["pairs"].size,
              int(np.sum((r["same_sign"] > r["pairs"]) | (r["same_sign"] < 0))))
    # the classes are part of the first relation; pairs that cancel have opposite signs, in the
    # same digit only in other rows, in other digits only in other slices
    bad = (r["pairs_classes"] < 0).any(2) | (r["pairs_classes"].sum(2) > r["pairs"][:, :, 0]) | \
        (r["cancel"] < 0).any(2) | (r["cancel"][:, :, 0] > opposite[:, :, 3]) | \
        (r["cancel"][:, :, 1] > opposite[:, :, 2] + opposite[:, :, 4])
    rep.count("B  all instances: digit classes and cancelling pairs inside their relations", bad.size,
              int(bad.sum()))
    levels = (r["several"] < 0) | (r["several"] > k.sum(2)) | ((r["largest_level"] > 1) != (r["several"] > 0)) | \
        ((k.sum(2) > 0) & (r["largest_level"] < 1))
    rep.count("B  all instances: events of more than one level and the largest level", levels.size,
              int(levels.sum()))
    pbar = k.sum(2) / (k.shape[2] * N * SLICES * DIGITS)
    mine = pbar[..., None] ** 2 * DECISION_PAIRS * k.shape[2]
    rep.close("B  all instances: pairs with equal probabilities, relative",
              np.abs(mine - r["pairs_uniform"]) / np.maximum(mine, 1e-300), 1e-9)


def check_simulation(rep, plan, r, subset):
    """Events of the subset with my own model, compared value by value."""
    b = plan["BATCH"]
    names = ("K", "weight", "s0", "outside", "several", "largest_level", "mass", "pairs", "same_sign",
             "pairs_classes", "cancel", "digits")
    mine = {name: [] for name in names}
    index = [(a, j) for a in subset for j in range(len(plan["TAUS"]))]
    for a in subset:
        nu = exponents(plan["FIRST_SEED"] + a)
        for j, tau in enumerate(plan["TAUS"]):
            x = np.random.default_rng([plan["INPUT_SEED"], a, j]).integers(0, Q, (N, b))
            ev = simulate(nu, float(tau), x)
            t, row, s, d, level = ev
            k = np.bincount(t, minlength=b)
            value = level * VALUE[s, d] % Q
            e = np.zeros((b, N), np.int64)
            np.add.at(e, (t, row), value)
            e %= Q
            place = np.searchsorted(ALPHABET, value).clip(0, ALPHABET.size - 1)
            known = ALPHABET[place] == value
            stratum = np.select([(k[t] >= lo) & (k[t] <= hi) for _, lo, hi in plan["STRATA"]], range(5))
            mass = np.zeros((5, 50), np.int64)
            np.add.at(mass, (stratum[known], place[known]), 1)
            pairs, same, classes, cancel = count_pairs(ev, b)
            values = (k, np.count_nonzero(e, axis=1), e.sum(1) % Q, np.sum(~known), np.sum(np.abs(level) > 1),
                      int(np.abs(level).max(initial=0)), mass, pairs, same, classes, cancel,
                      independent_digits(ev, b))
            for name, v in zip(names, values):
                mine[name].append(v)
    theirs = {name: np.stack([r[name][i] for i in index]) for name in names}
    where = f"{len(subset)} instance{'s' if len(subset) > 1 else ''}, all times"
    for name, text in (("K", "events per transform"), ("weight", "wrong coefficients per transform"),
                       ("s0", "s0 per transform"), ("outside", "events outside the alphabet"),
                       ("several", "events of more than one level"), ("largest_level", "largest level"),
                       ("mass", "mass by stratum of K"), ("pairs", "pairs by relation"),
                       ("same_sign", "pairs of the same sign by relation"),
                       ("pairs_classes", "same row and slice by digit class"),
                       ("cancel", "cancelling pairs, same digit and other digits")):
        rep.equal(f"B  {where}: {text}", np.stack(mine[name]), theirs[name])
    rep.close(f"D  {where}: law 4, P(S=0) and P(no event)",
              np.abs(np.stack(mine["digits"]) - theirs["digits"]), 1e-12)


def r0_events(plan):
    """Events of the first instance at every time for the inputs of R0, seed (INPUT_SEED, 999)."""
    nu = exponents(plan["FIRST_SEED"])
    x = np.random.default_rng([plan["INPUT_SEED"], 999]).integers(0, Q, (N, plan["R0_INPUTS"]))
    return [int(simulate(nu, float(tau), x).shape[1]) for tau in plan["TAUS"]]


def check_decisions(rep, plan, subset):
    """My probabilities against single decisions drawn at random, 24 rows with large probabilities."""
    times = plan["TAUS"]
    middle = min(range(len(times)), key=lambda j: abs(times[j] - 63))
    instances = (subset + [a for a in range(plan["INSTANCES"]) if a not in subset])[:2]
    vectors, worst = 0, 0.0
    for a in instances:
        nu = exponents(plan["FIRST_SEED"] + a)
        for j in (0, middle, len(times) - 1):
            dev = deviations(nu, float(times[j])).reshape(-1, N)
            p = tails(dev).sum(1)                                   # [class, row]
            rows = np.argsort(-p[0], kind="stable")[:24]
            seen, rng = np.zeros((2, rows.size)), np.random.default_rng([65, a, j])
            for _ in range(20):
                x = rng.integers(0, Q, (N, 5000))
                for d in range(DIGITS):
                    seen[CLASS[d]] += np.sum(np.abs(dev[rows] @ ((x >> d) & 1).astype(float)) > 0.5, axis=1)
            draws = 100_000 * np.array([[9], [4]])
            q = p[:, rows]
            worst = max(worst, np.max(np.abs(seen - draws * q) / np.sqrt(draws * q * (1 - q) + 1)))
            vectors += rows.size * 2
    rep.item(f"C  decisions drawn at random against my inversion, {vectors} probabilities",
             f"largest {worst:.1f} standard errors, limit 5", worst <= 5)


def check_device(rep, plan, r, subset):
    """Recorded device probabilities: subset at all times, every other instance at one time."""
    times, b = plan["TAUS"], plan["BATCH"]
    blocks = [(a, j) for a in range(plan["INSTANCES"]) for j in range(len(times))
              if a in subset or j == a % len(times)]
    names = ("events", "pairs", "same_sign", "classes", "cancel", "squares", "mass", "none", "silent", "wrong")
    diff = {name: [] for name in names}
    cancel, opposite = [], []
    nu, last = None, None

    def relative(mine, theirs):
        mine, theirs = np.atleast_1d(mine), np.atleast_1d(theirs)
        used = mine > 1e-250
        return np.max(np.abs(theirs[used] / mine[used] - 1), initial=0.0) + np.sum(theirs[~used] > 1e-250)
    for a, j in blocks:
        if a != last:
            nu, last = exponents(plan["FIRST_SEED"] + a), a
        p = decision_probabilities(nu, float(times[j]))
        either = p.sum(3)
        law, rec = independent_decisions(p), r["device"][a, j]
        pairs_zero, none = pair_cancellation(p)
        same, classes, cancelling = expected_details(p)
        diff["events"].append(relative(b * either.sum(), r["events_device"][a, j]))
        diff["pairs"].append(relative(b * expected_pairs(either), r["pairs_device"][a, j]))
        diff["same_sign"].append(relative(b * same, r["same_sign_device"][a, j]))
        opposite.append([b * (expected_pairs(either) - same), r["pairs_device"][a, j] - r["same_sign_device"][a, j]])
        diff["classes"].append(relative(b * classes, r["pairs_classes_device"][a, j]))
        diff["cancel"].append(relative(b * cancelling, r["cancel_device"][a, j]))
        diff["squares"].append(relative(np.sum(either ** 2), squares_of(r, b)[a, j]))
        diff["mass"].append(np.abs(b * mass_of(p) - r["mass_device"][a, j]).sum() / (b * either.sum()))
        diff["none"].append(abs(np.log(rec[2]) / np.log(law[2]) - 1))
        diff["silent"].append(abs((rec[0] - rec[1]) / (law[0] - law[1]) - 1))
        diff["wrong"].append(abs((1 - rec[1]) / (1 - law[1]) - 1))
        cancel.append([pairs_zero - none, rec[1] - rec[2], law[0] - law[1], law[1] - law[2]])
    for name, text, limit in (("events", "C  events of the device", SINGLE),
                              ("pairs", "C  pairs of the device, each relation", PRODUCT),
                              ("same_sign", "C  pairs of the same sign of the device, each relation", PRODUCT),
                              ("classes", "C  same row and slice by digit class, device", PRODUCT),
                              ("cancel", "C  cancelling pairs of the device", PRODUCT),
                              ("squares", "C  sum of p^2 of the device", PRODUCT),
                              ("mass", "C  mass of the device, sum of the differences", SINGLE),
                              ("none", "D  law 3: logarithm of P(no event)", SINGLE),
                              ("wrong", "D  law 3: 1 - P(e=0)", SINGLE),
                              ("silent", "D  law 3: P(S=0) - P(e=0)", PRODUCT)):
        rep.close(f"{text}, {len(blocks)} blocks, relative", diff[name], limit)
    mine, theirs = np.moveaxis(np.array(opposite), 1, 0)
    many = mine >= FEW_PAIRS
    rep.close(f"C  opposite signs of the device, {int(many.sum())} relations of blocks with {FEW_PAIRS} pairs "
              "or more, relative", np.abs(theirs[many] / mine[many] - 1), OPPOSITE)
    rep.close(f"C  opposite signs of the device, the other {int((~many).sum())}, absolute in pairs",
              np.abs(theirs[~many] - mine[~many]), FEW_LIMIT)
    rep.say(f"     opposite signs of the device, same row and slice, {len(blocks)} blocks: mine "
            f"{mine[:, 0].sum():.4f}, recorded {theirs[:, 0].sum():.4f} pairs; all blocks recorded "
            f"{(r['pairs_device'][:, :, 0] - r['same_sign_device'][:, :, 0]).sum():.4f}")
    pairs_only, theirs, silent, full = np.array(cancel).T
    rep.close("D  law 3: P(e=0) - P(no event), effect on P(S=0) - P(e=0)",
              np.abs(pairs_only - theirs) / silent, CANCEL_EFFECT)
    rep.close(f"D  law 3: sum of P(e=0) - P(no event), {len(blocks)} blocks, relative",
              abs(theirs.sum() / pairs_only.sum() - 1), CANCEL_TOTAL)
    rep.say(f"     law 3: cancellations of three or more events, left out, change P(S=0) - P(e=0) by at most "
            f"{np.max(np.abs(full - pairs_only) / silent):.1e} (relative)")
    # the whole set: P(no event) and the pairs are two functions of the same probabilities
    events = r["events_device"] / b
    square = np.maximum(squares_per_transform(r, b), 0)
    minus_log = -np.log(r["device"][:, :, 2])
    low, high_side = events + square / 2, events + square         # p <= 0.6
    outside = (minus_log < low * (1 - 1e-9)) | (minus_log > high_side * (1 + 1e-9))
    rep.count("D  all instances: P(no event) between its bounds from events and pairs",
              outside.size, int(outside.sum()))
    rep.close("C  all instances: mass of the device against its events, relative",
              np.abs(r["mass_device"].sum(2) / r["events_device"] - 1), 1e-9)
    rep.close("C  all instances: sum of p^2 against events and pairs of the device, relative",
              np.abs(squares_of(r, b) / squares_per_transform(r, b) - 1), 1e-6)
    # cancelling pairs of the device cannot exceed sum over exponents of U_e D_e, from the mass
    positive = np.isin(ALPHABET, VALUE.ravel())
    exponent = {v: 2 * s + d for s in range(SLICES) for d in range(DIGITS) for v in [VALUE[s, d]]}
    up = np.zeros(r["mass_device"].shape[:2] + (25,))
    down = np.zeros_like(up)
    for c, v in enumerate(ALPHABET):
        if positive[c]:
            up[..., exponent[v]] += r["mass_device"][..., c] / b
        else:
            down[..., exponent[Q - v]] += r["mass_device"][..., c] / b
    bound = b * np.sum(up * down, axis=2)
    opposite = r["pairs_device"] - r["same_sign_device"]
    slack = 1 + 1e-9
    for text, bad in (("same sign not above the pairs", (r["same_sign_device"] > r["pairs_device"] * slack).any(2)),
                      ("classes not above same row and slice",
                       r["pairs_classes_device"].sum(2) > r["pairs_device"][:, :, 0] * slack),
                      ("cancelling, same digit, not above opposite signs of other rows",
                       r["cancel_device"][:, :, 0] > opposite[:, :, 3] * slack),
                      ("cancelling not above sum of U_e D_e from the mass", r["cancel_device"].sum(2) > bound * slack)):
        rep.count(f"C  all instances, device: {text}", bad.size, int(bad.sum()))


def squares_of(r, batch):
    """The recorded sum of p^2 in units of one transform: it is stored either so or times the batch."""
    recorded, mine = r["p_squares"], squares_per_transform(r, batch)
    if np.median(recorded / mine) > batch ** 0.5:
        return recorded / batch
    return recorded


def check_tables(rep, run, plan, r, config):
    tables = {}
    squares = squares_of(r, plan["BATCH"])
    for name, build in (("counts", lambda: table_counts(r, plan, squares)), ("miss", lambda: table_miss(r, plan)),
                        ("dependence", lambda: table_dependence(r, plan)), ("mass", lambda: table_mass(r, plan)),
                        ("cancel", lambda: table_cancel(r, plan))):
        path = run / f"{name}.csv"
        if not path.is_file():
            rep.item(f"E  {name}.csv", "missing", False)
            continue
        mine = build()
        with open(path, newline="") as f:
            printed = list(csv.reader(f))
        head, body = printed[0], printed[1:]
        missing = [c for c in COLUMNS[name] if c not in head]
        unknown = [c for c in head if c not in COLUMNS[name]]
        if missing or unknown or len(body) != len(mine):
            rep.item(f"E  {name}.csv: missing {missing}, unknown {unknown}, rows {len(body)} of {len(mine)}",
                     "columns or rows differ", False)
            continue
        wrong, compared = {}, 0
        for theirs, row in zip(body, mine):
            for column, text in zip(head, theirs):
                if column in ELSEWHERE.get(name, ()):
                    continue
                compared += 1
                if not same_cell(text, row.get(column)):
                    wrong[column] = wrong.get(column, 0) + 1
        rep.count(f"E  {name}.csv" + (": " + ", ".join(wrong) if wrong else ""), compared, sum(wrong.values()))
        tables[name] = (mine, [dict(zip(head, line)) for line in body])
    if "counts" in tables:
        expected, variance = poisson_rejections(r, plan)
        printed = np.array([float(line["of_poisson_counts"]) for line in tables["counts"][1]])
        replicates = plan.get("NULL_REPLICATES", 20)
        z = np.abs(printed - expected) / np.sqrt(variance / NULL_DRAWS + variance / replicates + 1e-12)
        rep.item("E  counts.csv: of_poisson_counts against my own Poisson counts",
                 f"largest {z.max():.1f} standard errors, limit {NULL_LIMIT:.0f}", z.max() <= NULL_LIMIT)
    if "events_outside" in config:
        rep.equal("E  events outside the alphabet, config.json", [int(r["outside"].sum())], [config["events_outside"]])
    return {name: value[0] for name, value in tables.items()}, {name: value[1] for name, value in tables.items()}


def evaluate_gates(r, tables, plan, printed):
    """My evaluation of the four gates, with the numbers behind them. The device's number of
    opposite signs is the sum of the column opposite_sign_of_the_device of dependence.csv."""
    result, text = {}, {}
    result[GATES[0]] = bool(r["outside"].sum() == 0 and r["several"].sum() == 0)
    text[GATES[0]] = (f"events outside the alphabet {int(r['outside'].sum())} of {int(r['K'].sum())}, of more than "
                      f"one level {int(r['several'].sum())}, largest level {int(r['largest_level'].max())}")
    late = [row for row in tables["counts"] if row["time_t0"] >= 40]
    worst = max(late, key=lambda row: abs(row["ratio"] - 1))
    result[GATES[1]] = all(abs(row["ratio"] - 1) <= 0.02 for row in late)
    text[GATES[1]] = f"farthest from 1 from 40 t0 on: {worst['ratio']:.4f} at {worst['time_t0']} t0"
    first = [row for row in tables["dependence"] if row["pair"] == RELATIONS[0]]
    factor = [row["over_equal_probabilities"] for row in first if row["pairs"] >= 100]
    near = [row["over_the_device"] for row in first if row["pairs"] >= 1000]
    seen = int(r["pairs"][:, :, 0].sum() - r["same_sign"][:, :, 0].sum())
    device = sum(float(line["opposite_sign_of_the_device"]) for line in printed["dependence"]
                 if line["pair"] == RELATIONS[0])
    z = 2.5758293035489004
    lo, hi = max(0.0, math.sqrt(device) - z / 2) ** 2, (math.sqrt(device) + z / 2) ** 2
    result[GATES[2]] = bool(all(f >= 10 for f in factor) and lo <= seen <= hi and all(abs(x - 1) <= 0.1 for x in near))
    text[GATES[2]] = (f"factor {min(factor, default=float('nan')):.1f} or more; opposite signs {seen}, device "
                      f"{device:.1f}, 99 % {lo:.1f} to {hi:.1f}; over the device "
                      f"{min(near, default=float('nan')):.3f} to {max(near, default=float('nan')):.3f}")
    rows = [row for row in tables["miss"] if row["time_t0"] != "all"]
    inside = sum(row["digits_lo"] <= 1 <= row["digits_hi"] for row in rows)
    result[GATES[3]] = inside >= 8
    three = sum(row["device_lo"] <= 1 <= row["device_hi"] for row in rows)
    text[GATES[3]] = f"law 4 inside its paired interval at {inside} of {len(rows)} times (law 3 at {three})"
    return result, text, (seen, device, lo, hi)


def read_log(run):
    path = ROOT / "logs" / "E6.5" / f"E6.5_{run.name}.log"
    if not path.is_file():
        path = run / f"E6.5_{run.name}.log"
    return path.read_text() if path.is_file() else None


def check_log(rep, run, plan, r, config, mine, opposite):
    log = read_log(run)
    if log is None:
        rep.item("E  log of the run", "not found", False)
        return
    numbers = r"(-?[\d.]+(?:[eE][+-]?\d+)?)"
    found = re.search(r"R0 batch equals the converter-level model at every time, (\d+) inputs, events compared "
                      r"(.*?): (True|False)", log)
    if found:
        compared = [int(x) for x in re.findall(r"\d+", found.group(2))]
        good = found.group(3) == "True" and int(found.group(1)) == plan.get("R0_INPUTS")
        rep.item("E  log: R0 at every time", f"{found.group(1)} inputs, {found.group(3)}", good)
        rep.equal("E  log: R0 events compared against my own model", r0_events(plan), compared)
    else:
        rep.item("E  log: R0 at every time", "line not found", False)
    found = re.search(r"events outside the alphabet: (\d+) of (\d+); events of more than one level: (\d+), "
                      r"largest level (\d+)", log)
    values = [int(r["outside"].sum()), int(r["K"].sum()), int(r["several"].sum()), int(r["largest_level"].max())]
    rep.item("E  log: events outside the alphabet and of more than one level",
             "found" if found else "line not found", bool(found) and [int(x) for x in found.groups()] == values)
    found = re.search(rf"same row and slice, opposite signs: (\d+), device {numbers}, 99 % interval {numbers} "
                      rf"to {numbers}", log)
    good = bool(found) and int(found.group(1)) == opposite[0] and \
        all(same_cell(found.group(i + 2), opposite[i + 1]) for i in range(3))
    rep.item("E  log: same row and slice, opposite signs and their interval",
             "found" if found else "line not found", good)
    agree = 0
    for name in GATES:
        found = re.search(rf"{name}\W+(PASS|FAIL)", log)
        agree += bool(found) and (found.group(1) == "PASS") == mine[name]
    rep.count("E  log: gates against my evaluation", len(GATES), len(GATES) - agree)
    recorded = config.get("gates", {})
    agree = sum(name in recorded and verdict(recorded[name]) == mine[name] for name in GATES)
    rep.count("E  config.json: gates against my evaluation", len(GATES), len(GATES) - agree)


def verdict(value):
    if isinstance(value, dict):
        value = value.get("pass", value.get("result", value.get("verdict")))
    if isinstance(value, str):
        return value.strip().upper() in ("PASS", "TRUE", "MET")
    return bool(value)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    run = Path(parser.parse_args().run)
    if not run.is_dir():
        run = ROOT / run
    config = json.loads((run / "config.json").read_text())
    with np.load(run / "records" / "instances.npz") as f:
        r = {k: f[k] for k in f.files}

    rep = Report()
    rep.say(f"E6.5 independent check of {run.name}")
    plan = check_plan(rep, run, config, r)
    if rep.good:
        n = plan["INSTANCES"]
        subset = [0, n // 2, n - 1] if n >= 16 else [0]
        check_records(rep, plan, r)
        check_simulation(rep, plan, r, subset)
        check_decisions(rep, plan, subset)
        check_device(rep, plan, r, subset)
        tables, printed = check_tables(rep, run, plan, r, config)
        if {"counts", "dependence", "miss"} <= set(tables):
            mine, text, opposite = evaluate_gates(r, tables, plan, printed)
            check_log(rep, run, plan, r, config, mine, opposite)
            for name in GATES:
                rep.say(f"{name:<42s} {text[name]:<120s} {'PASS' if mine[name] else 'FAIL'}")
    rep.say(f"R3 independent check: {'PASS' if rep.good else 'FAIL'}")
    (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n")
    return 0 if rep.good else 1


if __name__ == "__main__":
    sys.exit(main())
