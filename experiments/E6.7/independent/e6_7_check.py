#!/usr/bin/env python3
"""Independent check of E6.7 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E6.7 and that of E6.5, whose records it reads. From
src/pcm_ntt I import the trace model, the transform matrix, the alphabet and the probabilities of
the converter decisions (`events.decisions`, tested in E6.5); the laws, the distances, the random
draws, the pairs and the intervals are mine. Run it from the top of the repository:

    python3 -B experiments/E6.7/independent/e6_7_check.py --run results/E6.7/<run>

It writes <run>/independent_check.txt: one line per item, PASS or FAIL with the numbers, and the
total. `--selftest DIR` plants errors in copies under DIR and shows that the items catch them; it
writes nothing into the run. `--cache DIR` only keeps the laws of the device for a second start.

What I check:
 A. the run: the hashes of the code, the parameters, the tables of the log against the csv files;
 B. the records: two instances at three times simulated again from their seeds, with the values of the
    events by the number of events of their transform and the pairs of two events; R0 for all;
 C. the law of the device. The run takes the elementary symmetric sums of the odds. I add one decision
    after the other to the joint law of the number of events and of one marked event: for each of the
    25 exponents F(k), the chance of k events, and U(k) and V(k), the expected number of positive and
    negative ones among them; the exponents are then joined by convolutions. No odds and no division
    occur. It is held against the direct sums for one and two events and against simulated independent
    decisions;
 D. inside_an_instance and slope; the columns from random draws against the spread of my own draws;
 E. pool, with my own events dealt out at random inside every instance and time;
 F. through_time;
 G. closed_form and closed_form_by_count for every instance and time by convolution of the masses on Z_q,
    without characters: the law of the sum of j draws is built by adding one draw after the other, and
    P(K draws sum to 0) = sum_x P_j(x) P_(K-j)(-x);
 H. two_events: the pairs of events of different transforms counted, as all pairs less those inside one
    transform; two different decisions from the chances of one event of each sign at one exponent;
 I. the gates R0, G1 and G2;
 J. the Record: every sentence rebuilt from my values, with its claims, and no number left over; what the
    protocol says was known before the run. A number has to be my value rounded as it is written; for
    the columns from random draws it is the value of the table.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import shutil
import sys
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.events import decisions  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import ntt_matrix  # noqa: E402

PROTOCOL = "experiments/E6.7/E6_7_protocol.md"
SOURCE = "20261225_0010"                                        # the run of E6.5
RECORDS = f"results/E6.5/{SOURCE}/records/instances.npz"
LAWS_OF_E66 = "results/E6.6/20261226_2115/by_count.csv"         # laws 3 and 4 of E6.6 by number of events
N, Q, BATCH, INSTANCES = 256, 7681, 4096, 128
SEED, INPUT_SEED = 65000, 651                                   # of the instances and of the inputs of E6.5
TIMES = [25, 32, 40, 50, 63, 80, 100, 160, 250]
CLASSES = [("1", 1, 1), ("2", 2, 2), ("3-5", 3, 5), ("6-15", 6, 15), ("16+", 16, None)]
LAST = 15                                                       # largest number of events of the closed form
LEAST = 200                                                     # events on each side of a comparison
RUN_DRAWS, REPLICATES, DEALS = 2000, 4000, 20                   # pairs of draws, bootstrap sets and deals of the run
MY_SEED, MY_DRAWS, MY_DEALS = 67191, 2000, 60                   # my own
EXPECTED, EXPECTED_HERE = 20, 5                                 # zero sums for a comparison: in a row, in one instance and time
TABLES = ["inside_an_instance", "slope", "pool", "through_time", "closed_form", "closed_form_by_count", "two_events"]
A = alphabet(2, 1, Q)
EXPONENT = np.add.outer(2 * np.arange(7), np.arange(13))        # of slice s and digit d
UP = np.array([np.searchsorted(A, pow(2, e, Q)) for e in range(25)])
DOWN = np.array([np.searchsorted(A, Q - pow(2, e, Q)) for e in range(25)])


# ---------------------------------------------------------------- report
class Report:
    def __init__(self, quiet=False):
        self.lines, self.passed, self.failed, self.quiet = [], 0, [], quiet

    def say(self, text):
        self.lines.append(text)
        if not self.quiet:
            print(text, flush=True)

    def item(self, name, ok, numbers=""):
        ok = bool(ok)
        self.passed += ok
        if not ok:
            self.failed.append(name)
        self.say(f"{'PASS' if ok else 'FAIL'}  {name}" + (f": {numbers}" if numbers else ""))
        return ok

    def equal(self, name, pairs):
        """pairs of (label, mine, theirs); every pair has to be equal."""
        bad = [f"{k}: mine {a}, theirs {b}" for k, a, b in pairs if a != b]
        return self.item(name, pairs and not bad, f"{len(pairs)} values, {len(bad)} differ"
                         + ("; " + "; ".join(bad[:6]) if bad else ""))

    def total(self):
        self.say(f"TOTAL  {self.passed} PASS, {len(self.failed)} FAIL")


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def unit(text):
    """The last digit that a number shows."""
    return 10.0 ** -len(text.partition(".")[2])


def cell_equals(text, value, slack=1e-9):
    """The printed cell is my value rounded to the digits it shows."""
    if value is None:
        return text == ""
    if isinstance(value, str):
        return text == value
    if not re.fullmatch(r"-?\d+(\.\d+)?", text):
        return False
    if isinstance(value, (int, np.integer)):
        return text == str(int(value))
    return abs(float(text) - float(value)) <= 0.5 * unit(text) * (1 + 1e-6) + slack


def compare_table(rep, name, mine, theirs, keys, titles, skip=()):
    """Every column of a table. titles: (title, columns) of the items; skip: columns in items of
    their own."""
    where = [tuple(str(r[k]) for k in keys) for r in mine]
    if where != [tuple(r[k] for k in keys) for r in theirs]:
        return rep.item(f"{name}: rows", False, f"mine {len(mine)}, theirs {len(theirs)}, or in another order")
    rep.item(f"{name}: rows and columns", set(theirs[0]) == {c for _, cols in titles for c in cols} | set(skip) | set(keys),
             f"{len(mine)} rows; {len(theirs[0])} columns, each in one of my items")
    for title, cols in titles:
        bad = []
        for a, b in zip(mine, theirs):
            for c in cols:
                if not cell_equals(b[c], a[c]):
                    shown = f"{a[c]:.6g}" if isinstance(a[c], float) else a[c]
                    bad.append(f"{'/'.join(b[k] for k in keys)} {c}: mine {shown}, theirs {b[c] or 'blank'}")
        rep.item(f"{name}: {title}", not bad, f"{', '.join(cols)}; {len(mine) * len(cols)} cells, {len(bad)} differ"
                 + ("; " + "; ".join(bad[:8]) if bad else ""))
    return True


# ---------------------------------------------------------------- small tools
def distance(p, r):
    """Total variation distance along the last axis."""
    return 0.5 * np.abs(p - r).sum(-1)


def shares(n):
    """Counts to shares along the last axis; no events give zeros."""
    s = n.sum(-1, keepdims=True)
    return np.divide(n, s, out=np.zeros(np.shape(n), float), where=s > 0)


def effective(x):
    """1 / sum of the squared shares over all axes but the first: how many carry the sum."""
    return 1 / (shares(x.reshape(len(x), -1)) ** 2).sum(1)


def cancel(p):
    """P2: probability that two independent draws cancel. The alphabet is sorted, so -a is its mirror."""
    return (p * p[..., ::-1]).sum(-1)


def draws(rng, n, p, sets):
    return rng.multinomial(int(n), p / p.sum(), sets) / n


def bootstrap(top, bottom, sets=REPLICATES, seed=1):
    """2.5 % and 97.5 % points of the ratio of sums over instances drawn with replacement, with
    the draws of `pcm_ntt.stats.ratio_bootstrap` (seed 1), so that they can be compared exactly."""
    top, bottom = np.asarray(top, float), np.asarray(bottom, float)
    pick = np.random.default_rng(seed).integers(0, len(top), (sets, len(top)))
    ratio = top[pick].sum(1) / np.maximum(bottom[pick].sum(1), 1e-300)
    return [float(v) for v in np.percentile(ratio, [2.5, 97.5])]


def random_columns(rep, name, theirs, keys, mine, columns):
    """Two columns of the run from RUN_DRAWS random sets against my draws, their mean and their 99 % point. The
    mean may differ from mine by 4 standard errors, and so may the 99 % point, whose standard error is
    sqrt(0.99 x 0.01) / f = 3.73 standard deviations over the root of the number of draws (normal density f
    at this point); both plus the rounding of the table."""
    bad, off, count = [], [0.0], 0
    for r in theirs:
        x = mine.get(tuple(r[k] for k in keys))
        if x is None:
            if r[columns[0]]:
                bad.append(f"{'/'.join(r[k] for k in keys)}: no draws of mine")
            continue
        count += 1
        se = x.std() * math.sqrt(1 / RUN_DRAWS + 1 / len(x))
        for text, value, error in ((r[columns[0]], x.mean(), se), (r[columns[1]], np.percentile(x, 99), 3.73 * se)):
            gap = max(0.0, abs(float(text) - value) - 0.5 * unit(text)) / error
            off.append(gap)
            if gap > 4:
                bad.append(f"{'/'.join(r[k] for k in keys)}: mine {value:.6f}, theirs {text}")
    rep.item(f"{name}: {', '.join(columns)}, from random draws", count and not bad,
             f"{count} rows, my {len(next(iter(mine.values())))} draws each; they differ by at most {max(off):.1f} standard errors "
             f"(4 allowed)" + ("; " + "; ".join(bad[:6]) if bad else ""))


# ---------------------------------------------------------------- the records
def load_records():
    r = np.load(ROOT / RECORDS)
    return {k: r[k] for k in ("tau", "K", "s0", "weight", "outside", "several", "mass", "cancel", "mass_device", "events_device")}


def counts_of(rec):
    """Histogram of K [instance, time, k], events of every class, events by value."""
    K = rec["K"]
    size = int(K.max()) + 1
    hist = np.stack([[np.bincount(K[i, j], minlength=size) for j in range(len(TIMES))] for i in range(len(K))])
    return dict(hist=hist, mass=rec["mass"], events=rec["mass"].sum(3), all=rec["mass"].sum(2))


def class_of(k):
    return 0 if k == 1 else 1 if k == 2 else 2 if k <= 5 else 3 if k <= 15 else 4


def model():
    return TraceModel(ntt_matrix(N, Q, 5685), Q)


# ---------------------------------------------------------------- C. the law of the device
def law_of_the_device(up, down):
    """P(k events) and the expected number of events with every value in the transforms with k events,
    k = 0 to 15, for independent decisions; up and down: chances of a positive and a negative event
    [case, row, slice, digit]. A decision with p = p_up + p_down changes the law of one exponent by
        F'(k) = (1 - p) F(k) + p F(k-1),   U'(k) = (1 - p) U(k) + p U(k-1) + p_up F(k-1),
    and V in the same way with p_down. Third result: P(the two events cancel | two events). Two events
    cancel if one exponent has one of each sign, so R, L and W follow the chances of one positive, of one
    negative and of one event of each sign at an exponent: W' = (1 - p) W + p_down R + p_up L."""
    cases, groups = len(up), EXPONENT.max() + 1
    lists = [(up[:, :, EXPONENT == e].reshape(cases, -1), down[:, :, EXPONENT == e].reshape(cases, -1))
             for e in range(groups)]
    some = [(a + b).max(0) > 0 for a, b in lists]
    longest = max(1, max(int(s.sum()) for s in some))
    a, b = np.zeros((2, longest, cases, groups, 1))
    for e, ((x, y), s) in enumerate(zip(lists, some)):
        a[:s.sum(), :, e, 0], b[:s.sum(), :, e, 0] = x[:, s].T, y[:, s].T
    F = np.zeros((cases, groups, LAST + 1))
    F[:, :, 0] = 1.0
    U, V = np.zeros_like(F), np.zeros_like(F)
    R, L, W = np.zeros((3, cases, groups))
    for x, y in zip(a, b):
        p = x + y
        g, h, stay = x[:, :, 0], y[:, :, 0], 1 - p[:, :, 0]
        R, L, W = stay * R + g * F[:, :, 0], stay * L + h * F[:, :, 0], stay * W + h * R + g * L
        f, u, v = F * (1 - p), U * (1 - p), V * (1 - p)
        f[:, :, 1:] += p * F[:, :, :-1]
        u[:, :, 1:] += p * U[:, :, :-1] + x * F[:, :, :-1]
        v[:, :, 1:] += p * V[:, :, :-1] + y * F[:, :, :-1]
        F, U, V = f, u, v

    def joined_with(x, y):
        z = np.zeros_like(x)
        for k in range(LAST + 1):
            z[:, k:] += x[:, k:k + 1] * y[:, :LAST + 1 - k]
        return z
    none = np.zeros((cases, LAST + 1))
    none[:, 0] = 1.0
    before, after = [none], [none]
    for e in range(groups):
        before.append(joined_with(before[-1], F[:, e]))
        after.append(joined_with(after[-1], F[:, groups - 1 - e]))
    joint, both_signs = np.zeros((cases, LAST + 1, len(A))), np.zeros(cases)
    for e in range(groups):
        others = joined_with(before[e], after[groups - 1 - e])
        joint[:, :, UP[e]] += joined_with(U[:, e], others)
        joint[:, :, DOWN[e]] += joined_with(V[:, e], others)
        both_signs += W[:, e] * others[:, 0]
    P = before[-1]
    return P, joint, np.divide(both_signs, P[:, 2], out=np.zeros(cases), where=P[:, 2] > 0)


def by_value(up, down):
    """Sum over the decisions for every value of the alphabet."""
    out = np.zeros((len(up), len(A)))
    for e in range(EXPONENT.max() + 1):
        out[:, UP[e]] += up[:, :, EXPONENT == e].sum((1, 2))
        out[:, DOWN[e]] += down[:, :, EXPONENT == e].sum((1, 2))
    return out


def direct_one_and_two(up, down):
    """Mass of the values given one and given two events by the direct sums: with one event decision c
    is wrong with a weight o_c, with two with o_c (sum of the odds - o_c)."""
    none = 1 - up - down
    a, b = up / none, down / none
    o = a + b
    rest = o.sum((1, 2, 3), keepdims=True) - o
    return shares(by_value(a, b)), shares(by_value(a * rest, b * rest))


def laws_of_all(cache=None):
    """The law of the device for every instance and time."""
    path = Path(cache) / "laws.npz" if cache else None
    if path and path.exists():
        z = np.load(path)
        return {k: z[k] for k in z.files}
    m, out = model(), {k: [] for k in ("P", "joint", "mean", "lines", "wrong", "two", "gap")}
    for i in range(INSTANCES):
        nu = m.instance(SEED + i)
        pairs = [decisions(m, m.residuals(nu, t)) for t in TIMES]
        up, down = np.array([p[0] for p in pairs]), np.array([p[1] for p in pairs])
        P, joint, cancelling = law_of_the_device(up, down)
        one, two = direct_one_and_two(up, down)
        out["P"].append(P)
        out["joint"].append(joint)
        out["mean"].append(by_value(up, down))
        out["lines"].append(effective((up + down).sum(3)))
        out["wrong"].append(effective(up + down))
        out["two"].append(cancelling)
        out["gap"].append([distance(shares(joint[:, 1]), one), distance(shares(joint[:, 2]), two)])
        if (i + 1) % 32 == 0:
            print(f"      (laws of the device: {i + 1} of {INSTANCES} instances)", flush=True)
    out = {k: np.array(v) for k, v in out.items()}
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(path, **out)
    return out


def simulated_decisions(rng, up, down, transforms):
    """K and the value counts by class of transforms whose decisions are independent."""
    p = np.concatenate([up.ravel(), down.ravel()])
    value = np.concatenate([UP[np.broadcast_to(EXPONENT, up.shape)].ravel(), DOWN[np.broadcast_to(EXPONENT, up.shape)].ravel()])
    c = np.repeat(np.arange(len(p)), rng.binomial(transforms, p))
    at = rng.integers(0, transforms, len(c))
    half = len(p) // 2
    while True:                                                 # one decision is wrong once at most in a transform
        key = (c % half) * transforms + at
        order = np.argsort(key, kind="stable")
        again = order[1:][key[order][1:] == key[order][:-1]]
        if not len(again):
            break
        at[again] = rng.integers(0, transforms, len(again))
    K = np.bincount(at, minlength=transforms)
    return K, at, value[c]


# ---------------------------------------------------------------- D. inside an instance
def mass_of_the_classes(c, law):
    """Events by value [instance, time, class, value] that the law of the device gives to the counted
    transforms: k events of every transform with k events are spread by the mass of k events; 16 and
    more take the mass of all events less those of the transforms with up to 15."""
    k = np.arange(c["hist"].shape[2])
    events = c["hist"] * k
    given = shares(law["joint"])
    many = shares(np.maximum(law["mean"] - law["joint"].sum(2), 0))
    out = [np.einsum("ijk,ijka->ija", events[:, :, a:b + 1], given[:, :, a:b + 1]) for _, a, b in CLASSES[:4]]
    return np.stack(out + [events[:, :, 16:].sum(2)[..., None] * many], 2)


def table_inside(c, law, sets=MY_DRAWS):
    """Rows of the table, my draws from the mass of both together, and draws in which each side has
    the mass that the law of the device gives it."""
    rng, rows, random, with_law = np.random.default_rng(MY_SEED), [], {}, {}
    device, whole = mass_of_the_classes(c, law), shares(law["mean"])
    for j, t in enumerate(TIMES):
        for g, (name, _, _) in enumerate(CLASSES):
            n = c["events"][:, j, g]
            rest = c["all"][:, j].sum(1) - n
            use = np.flatnonzero((n >= LEAST) & (rest >= LEAST))
            if not len(use):
                continue
            w = n[use] / n[use].sum()
            here, others = device[use, j, g], device[use, j].sum(1) - device[use, j, g]
            shift = distance(shares(here), whole[use, j])
            rows.append(dict(
                time_t0=t, events_of_transform=name, instances=len(use), events=int(n[use].sum()),
                distance=float(w @ distance(shares(c["mass"][use, j, g]), shares(c["all"][use, j] - c["mass"][use, j, g]))),
                law_of_the_device=float(w @ shift), law_against_the_other_events=float(w @ distance(shares(here), shares(others))),
                law_largest_instance=float(shift.max())))
            if sets:
                x, y = np.zeros(sets), np.zeros(sets)
                for k, (v, i) in enumerate(zip(w, use)):
                    both = shares(c["all"][i, j])
                    x += v * distance(draws(rng, n[i], both, sets), draws(rng, rest[i], both, sets))
                    y += v * distance(draws(rng, n[i], here[k], sets), draws(rng, rest[i], others[k], sets))
                random[(str(t), name)], with_law[(str(t), name)] = x, y
    return rows, random, with_law


def slope_on_the_law(c, law):
    """Regression through 0 of the measured difference between a class and the other events of its
    instance on the difference that the law of the device gives, every value weighted with the inverse
    of its share and every instance with n m / (n + m): 1 if the measured masses follow the law, 0 if the
    values do not depend on the number of events. Sums by instance for the bootstrap."""
    device = mass_of_the_classes(c, law)
    top, bottom = np.zeros((INSTANCES, len(CLASSES))), np.zeros((INSTANCES, len(CLASSES)))
    for g in range(len(CLASSES)):
        n, rest = c["events"][:, :, g], c["all"].sum(2) - c["events"][:, :, g]
        use = (n >= LEAST) & (rest >= LEAST)
        x = shares(device[:, :, g]) - shares(device.sum(2) - device[:, :, g])
        y = shares(c["mass"][:, :, g]) - shares(c["all"] - c["mass"][:, :, g])
        p = shares(c["all"])
        inverse = np.divide(1.0, p, out=np.zeros_like(p), where=p > 0)
        h = np.where(use, n * rest / np.maximum(n + rest, 1), 0.0)
        top[:, g], bottom[:, g] = (h * (x * y * inverse).sum(2)).sum(1), (h * (x * x * inverse).sum(2)).sum(1)
    return top, bottom


def table_slope(c, law, sets=MY_DEALS):
    """Slope of every class and of all together with its interval, and the slopes when the events of every
    instance and time are dealt to its classes at random."""
    names = [name for name, _, _ in CLASSES] + ["all"]

    def together(v):
        return np.concatenate([v, v.sum(1, keepdims=True)], 1)

    top, bottom = (together(v) for v in slope_on_the_law(c, law))
    rows = []
    for g, name in enumerate(names):
        lo, hi = bootstrap(top[:, g], bottom[:, g])
        rows.append(dict(events_of_transform=name, slope=float(top[:, g].sum() / bottom[:, g].sum()), lo=lo, hi=hi))
    rng, dealt = np.random.default_rng(MY_SEED + 4), []
    for _ in range(sets):
        mass = np.zeros_like(c["mass"])
        for i, j in zip(*np.nonzero(c["all"].sum(2))):
            left = c["all"][i, j].copy()
            for g in range(len(CLASSES) - 1):
                mass[i, j, g] = rng.multivariate_hypergeometric(left, c["events"][i, j, g], method="marginals")
                left -= mass[i, j, g]
            mass[i, j, -1] = left
        a, b = (together(v) for v in slope_on_the_law(dict(c, mass=mass), law))
        dealt.append(a.sum(0) / b.sum(0))
    return rows, np.array(dealt)


# ---------------------------------------------------------------- E. pool
def table_pool(c, sets=1000):
    """Rows of the table, and the distances when the class draws its events without replacement from all events
    of its instance and time."""
    rng, rows, shuffled = np.random.default_rng(MY_SEED + 1), [], {}
    everything, times, inside = shares(c["all"].sum((0, 1))), shares(c["all"].sum(0)), shares(c["all"])
    for g, (name, _, _) in enumerate(CLASSES):
        n = c["events"][:, :, g]
        p = shares(c["mass"][:, :, g].sum((0, 1)))
        by_time, by_instance = n.sum(0) @ times / n.sum(), np.einsum("ij,ija->a", n, inside) / n.sum()
        rows.append(dict(
            events_of_transform=name, events=int(n.sum()), distance_to_all_events=float(distance(p, everything)),
            distance_to_the_masses_of_the_times=float(distance(p, by_time)),
            distance_to_the_masses_of_the_instances=float(distance(p, by_instance)),
            P2=float(cancel(p)), P2_times=float(cancel(by_time)), P2_instances=float(cancel(by_instance)),
            P2_all_events=float(cancel(everything))))
        if sets:
            total = np.zeros((sets, len(A)))
            for i, j in zip(*np.nonzero(n)):
                total += rng.multivariate_hypergeometric(c["all"][i, j], n[i, j], sets, method="marginals")
            shuffled[(name,)] = distance(total / n.sum(), by_instance)
    return rows, shuffled


# ---------------------------------------------------------------- F. through time
def signs(m):
    """How equally the two signs of an exponent occur: 4 sum m(v) m(-v) / sum (m(v) + m(-v))^2."""
    return 4 * (m * m[..., ::-1]).sum(-1) / ((m + m[..., ::-1]) ** 2).sum(-1)


def table_through_time(c, law, sets=MY_DRAWS):
    rng, rows, random, inside = np.random.default_rng(MY_SEED + 2), [], {}, shares(c["all"])
    events, whole = c["all"].sum(2), shares(law["mean"])
    first = int(((events[:, 0] >= LEAST) & (events[:, 1] >= LEAST)).sum())             # the instances of the first step
    pick = np.random.default_rng(1).integers(0, INSTANCES, (REPLICATES, INSTANCES))
    pools = np.array([cancel(shares(c["all"][pick, j].sum(1))) for j in range(len(TIMES))])
    for j, t in enumerate(TIMES):
        n = events[:, j]
        top = n * cancel(inside[:, j])
        lo, hi = bootstrap(top, n)
        pool, last = shares(c["all"][:, j].sum(0)), shares(c["all"][:, -1].sum(0))
        ends, falls = np.percentile(pools[j], [2.5, 97.5]), np.percentile(pools[j] - pools[-1], [2.5, 97.5])
        row = {"time_t0": t, "events": int(n.sum()), f"share_of_the_{first}_largest_instances": float(np.sort(n)[-first:].sum() / n.sum()),
               "P2_of_the_pool": float(cancel(pool)), "pool_lo": float(ends[0]), "pool_hi": float(ends[1]),
               "pool_fall_to_the_last_time": float(cancel(pool) - cancel(last)), "fall_lo": float(falls[0]), "fall_hi": float(falls[1]),
               "P2_inside_the_instances": float(top.sum() / n.sum()), "lo": lo, "hi": hi,
               "P2_by_the_device": float(np.average(cancel(whole[:, j]), weights=n)),
               "P2_by_the_device_plain_mean": float(cancel(whole[:, j])[n > 0].mean()),
               "lines": float(np.average(law["lines"][:, j], weights=n)), "values": float(np.average(effective(whole[:, j]), weights=n)),
               "signs": float(np.average(signs(whole[:, j]), weights=n)), "signs_of_the_pool": float(signs(pool)),
               "instances": None, "distance_to_the_next_time": None}
        if j + 1 < len(TIMES):
            m = events[:, j + 1]
            use = np.flatnonzero((n >= LEAST) & (m >= LEAST))
            row["instances"] = len(use)
            row["distance_to_the_next_time"] = float(distance(inside[use, j], inside[use, j + 1]).mean())
            if sets:
                x = np.zeros(sets)
                for i in use:
                    both = (inside[i, j] + inside[i, j + 1]) / 2
                    x += distance(draws(rng, n[i], both, sets), draws(rng, m[i], both, sets)) / len(use)
                random[(str(t),)] = x
        rows.append(row)
    return rows, random


# ---------------------------------------------------------------- G. closed form
def zero_sums_of(mass, numbers):
    """P(K independent draws from the mass sum to 0 mod q) for the numbers K, in the space of the sums."""
    use = mass > 0
    p, starts = mass[use], Q - A[use]
    laws = [np.eye(1, Q)[0]]
    for _ in range((max(numbers) + 1) // 2):
        twice = np.concatenate([laws[-1], laws[-1]])
        laws.append(p @ np.lib.stride_tricks.sliding_window_view(twice, Q)[starts])   # row v: shifted by the value v
    back = [np.concatenate([v[:1], v[:0:-1]]) for v in laws]
    return {k: float(laws[k // 2] @ back[k - k // 2]) for k in numbers}


def expected_zero_sums(c, rec, law):
    """Expected zero sums of the counted transforms by instance, time and number of events 0 to 15: with
    the mass of the device for every number (`one`), with the mass of each number (`each`), with the mass
    of all instances at this time and with one mass of the instance over all times. Counted ones beside."""
    h = c["hist"][:, :, :LAST + 1].astype(float)
    h[:, :, 0] = 0
    out = {k: np.zeros(h.shape) for k in ("one", "each", "of_the_time", "over_times")}
    whole, given, every = shares(law["mean"]), shares(law["joint"]), range(1, LAST + 1)
    for j, p in enumerate(shares(law["mean"].sum(0))):
        z = zero_sums_of(p, every)
        out["of_the_time"][:, j, 1:] = h[:, j, 1:] * np.array([z[k] for k in every])
    for i, p in enumerate(shares(law["mean"].sum(1))):
        z = zero_sums_of(p, every)
        out["over_times"][i, :, 1:] = h[i, :, 1:] * np.array([z[k] for k in every])
    near = []
    for i, j in zip(*np.nonzero(h.sum(2))):
        z = zero_sums_of(whole[i, j], range(1, LAST + 2))
        out["one"][i, j, 1:] = h[i, j, 1:] * np.array([z[k] for k in every])
        near.append((c["hist"][i, j, LAST + 1], Q * z[LAST + 1]))
        for k in every:
            if h[i, j, k]:
                out["each"][i, j, k] = h[i, j, k] * zero_sums_of(given[i, j, k], [k])[k]
    zero = rec["s0"] == 0
    out["counted"] = np.stack([((rec["K"] == k) & zero).sum(2) for k in range(LAST + 1)], 2)
    out["counted"][:, :, 0] = 0
    out["transforms"] = h
    out["at_16"] = np.array(near)
    return out


def table_closed(z):
    rows, single = [], z["one"].sum(2)
    ratios = np.divide(z["each"].sum(2), single, out=np.ones_like(single), where=single > 0)
    for j, t in enumerate(TIMES + ["all"]):
        part = {k: (v.sum((1, 2)) if t == "all" else v[:, j].sum(1)) for k, v in z.items() if k != "at_16"}
        if not part["transforms"].sum():
            continue
        some = (slice(None), slice(None)) if t == "all" else (slice(None), j)
        large = ratios[some][single[some] >= EXPECTED_HERE]
        (lo, hi), (low, high) = bootstrap(part["each"], part["one"]), bootstrap(part["counted"], part["one"])
        one = part["one"].sum()
        rows.append(dict(time_t0=t, transforms=int(part["transforms"].sum()), zero_sums=int(part["counted"].sum()),
                         one_mass=float(one), mass_of_the_count=float(part["each"].sum()), ratio=float(part["each"].sum() / one),
                         lo=lo, hi=hi, instances_with_5=int(large.size), smallest_ratio=float(large.min()) if large.size else None,
                         largest_ratio=float(large.max()) if large.size else None, counted_over_one_mass=float(part["counted"].sum() / one),
                         counted_lo=low, counted_hi=high, mass_of_the_pool_at_this_time=float(part["of_the_time"].sum()),
                         mass_of_the_instance_over_all_times=float(part["over_times"].sum())))
    return rows


def table_by_count(z):
    rows = []
    for k in range(1, LAST + 1):
        one, counted = z["one"][:, :, k].sum(1), z["counted"][:, :, k].sum(1)
        row = dict(events_of_transform=k, transforms=int(z["transforms"][:, :, k].sum()), zero_sums=int(counted.sum()),
                   one_mass=float(one.sum()), mass_of_the_count=float(z["each"][:, :, k].sum()),
                   counted_over_one_mass=None, lo=None, hi=None)
        if one.sum() >= EXPECTED:
            row["counted_over_one_mass"] = float(counted.sum() / one.sum())
            row["lo"], row["hi"] = bootstrap(counted, one)
        rows.append(row)
    return rows


# ---------------------------------------------------------------- H. two events
def share_of_pairs(n, cancelling, inside):
    """Share of the ordered pairs of events of different transforms that cancel, from the events by value n
    and the pairs inside one transform (unordered: those that cancel, and all)."""
    size = n.sum(-1).astype(float)
    pairs = size * (size - 1) - 2 * inside
    return np.divide((n * n[..., ::-1]).sum(-1) - 2.0 * cancelling, pairs, out=np.zeros_like(size), where=pairs > 0)


def pairs_of_two_events(c, rec):
    """That share for the transforms with two events and for all transforms, by instance and time."""
    k, two = np.arange(c["hist"].shape[2]), c["hist"][:, :, 2]
    zero = ((rec["K"] == 2) & (rec["s0"] == 0)).sum(2)          # two events with the sum 0 cancel
    return (share_of_pairs(c["mass"][:, :, 1], zero, two),
            share_of_pairs(c["all"], rec["cancel"].sum(2), (c["hist"] * (k * (k - 1) // 2)).sum(2)))


def table_two_events(c, rec, law, z):
    two, whole, given = c["hist"][:, :, 2].astype(float), shares(law["mean"]), shares(law["joint"][:, :, 2])
    of_two, of_all = pairs_of_two_events(c, rec)
    use = np.where(two >= 2, two, 0)                            # a pair of transforms needs two of them
    rows = []
    for j, t in enumerate(TIMES + ["all"]):
        at = slice(None) if t == "all" else slice(j, j + 1)
        w = two[:, at]
        if not w.sum():
            continue
        one, each, apart = ((w * v[:, at]).sum() for v in (cancel(whole), cancel(given), law["two"]))
        a, b = (use[:, at] * of_two[:, at]).sum(1), (use[:, at] * of_all[:, at]).sum(1)
        lo, hi = bootstrap(a, b)
        rows.append(dict(
            time_t0=t, transforms=int(w.sum()), zero_sums=int(z["counted"][:, at, 2].sum()), one_mass=float(one),
            mass_of_the_count=float(each), over_one_mass=float(each / one), two_different_decisions=float(apart),
            decisions_over_one_mass=float(apart / one), pairs_of_two_event_transforms=float(a.sum()),
            pairs_of_all_transforms=float(b.sum()),
            measured_ratio=float(a.sum() / b.sum()), lo=lo, hi=hi, decisions=float(w.sum() / (w / law["wrong"][:, at]).sum()),
            mass_moved=float((w * distance(given[:, at], whole[:, at])).sum() / w.sum())))
    return rows


# ---------------------------------------------------------------- all my numbers
def my_numbers(rec, law):
    c = counts_of(rec)
    inside, independent, with_law = table_inside(c, law)
    slope, dealt = table_slope(c, law)
    pool, shuffled = table_pool(c)
    time, step = table_through_time(c, law)
    z = expected_zero_sums(c, rec, law)
    return dict(c=c, law=law, z=z, independent=independent, with_law=with_law, dealt=dealt, shuffled=shuffled, step=step,
                T=dict(inside_an_instance=inside, slope=slope, pool=pool, through_time=time, closed_form=table_closed(z),
                       closed_form_by_count=table_by_count(z), two_events=table_two_events(c, rec, law, z)))


# ---------------------------------------------------------------- A. the run
def section_run(rep, run, log_path):
    rep.say("A. the run and its files")
    cfg, log = json.loads((run / "config.json").read_text()), log_path.read_text()
    used, others = [], []
    needed = code_of_the_run()
    for f, h in cfg["files"].items():
        (used if f in needed else others).append((f, sha256(ROOT / f) if (ROOT / f).is_file() else "missing", h))
    rep.equal("config.json: SHA-256 of the plan, the code and the modules that it imports, against the repository", used)
    changed = [f for f, a, b in others if a != b]
    if changed:
        rep.say(f"NOTE  config.json also has the hashes of {len(others)} modules that this run does not import; changed since the run: "
                + ", ".join(changed))
    c = cfg["config"]
    rep.equal("config.json: numbers of the protocol",
              [(k, v, c.get(k)) for k, v in PARAMETERS.items()])
    lines = [re.sub(r"^\[[^\]]*\] ?", "", v) for v in log.splitlines()]
    rep.item("log: names the run and its records, and ends with 'done'",
             lines[0] == f"E6.7 run {run.name}: records of E6.5 run {SOURCE}" and lines[-1] == "done",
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


def code_of_the_run():
    """The files of the experiment and the modules of the library that they import, one through the other. I
    read the import statements alone."""
    found, todo = set(), ["experiments/E6.7/E6_7_config.py", "experiments/E6.7/E6_7_value_and_count.py"]
    while todo:
        f = todo.pop()
        if f in found or not (ROOT / f).is_file():
            continue
        found.add(f)
        for module, names in re.findall(r"^from (pcm_ntt|pcm_ntt\.\w+|\.\w*) import ([\w, ]+)", (ROOT / f).read_text(), re.M):
            inner = module.rpartition(".")[2] if "." in module else ""
            todo += [f"src/pcm_ntt/{v.strip()}.py" for v in ([inner] if inner else names.split(","))]
    return found | {"src/pcm_ntt/__init__.py"}


# the numbers of the protocol under the names of the plan
PARAMETERS = {"N": N, "Q": Q, "BATCH": BATCH, "CELL_BITS": 2, "DAC_BITS": 1, "INSTANCES": INSTANCES, "FIRST_SEED": SEED,
              "SMALLEST": LEAST, "REPLICATES": RUN_DRAWS, "DEALS": DEALS, "LAW_TO": LAST, "G1_SHARE": 0.25, "G2_TOLERANCE": 0.05,
              "SMALLEST_LAW": EXPECTED, "SMALLEST_HERE": EXPECTED_HERE, "GROWTH": [40, 80],
              "CLASSES": [[name, a, b or 10 ** 9] for name, a, b in CLASSES]}


# ---------------------------------------------------------------- B. records
def section_records(rep, rec, c, places=(9, 101), at=(4, 5, 6)):
    rep.say("B. the records of E6.5")
    n = rec["K"].shape
    rep.item("size of the records", n == (INSTANCES, len(TIMES), BATCH) and (rec["tau"] == TIMES).all()
             and rec["mass"].shape[2:] == (len(CLASSES), len(A)) and np.prod(n) == 4718592,
             f"{n[0]} instances, {n[1]} times {TIMES[0]} to {TIMES[-1]} t0, {n[2]} inputs, {np.prod(n)} transforms; events "
             f"in {len(CLASSES)} classes and {len(A)} values")
    rep.item("no event outside the alphabet or of more than one level", not rec["outside"].any() and not rec["several"].any(),
             f"{int(rec['outside'].sum())} and {int(rec['several'].sum())}")
    m, bad, events, pairs = model(), dict(K=0, s0=0, mass=0, pairs=0), 0, 0
    of_two, of_all = pairs_of_two_events(c, rec)
    for i in places:
        nu = m.instance(SEED + i)
        for j in at:
            x = np.random.default_rng([INPUT_SEED, i, j]).integers(0, Q, (N, BATCH))
            col, row, s, d, level = m.run(m.residuals(nu, TIMES[j]), x)
            v = m.values(s, d, level)
            K = np.bincount(col, minlength=BATCH)
            mass = np.zeros((len(CLASSES), len(A)), dtype=np.int64)
            for k, a in zip(K[col], np.searchsorted(A, v)):
                mass[class_of(k), a] += 1
            bad["K"] += int((K != rec["K"][i, j]).sum())
            bad["s0"] += int((np.bincount(col, v, BATCH).astype(np.int64) % Q != rec["s0"][i, j]).sum())
            bad["mass"] += int(np.abs(mass - rec["mass"][i, j]).sum())
            events += len(col)
            by_transform = np.zeros((BATCH, len(A)), dtype=np.int64)
            np.add.at(by_transform, (col, np.searchsorted(A, v)), 1)
            for part, share in ((by_transform[K == 2], of_two), (by_transform, of_all)):     # pairs of transforms
                table = part @ part[:, ::-1].T
                size = part.sum(1)
                every = np.outer(size, size)
                np.fill_diagonal(table, 0), np.fill_diagonal(every, 0)
                bad["pairs"] += int(abs(table.sum() / every.sum() - share[i, j]) > 1e-12)
                pairs += int(every.sum())
    rep.item(f"instances {places[0]} and {places[1]} simulated again from their seeds at {', '.join(str(TIMES[j]) for j in at)} t0: "
             "K is the number of events of a transform, the mass counts its events by value in the class of K; the pairs of events of "
             "two different transforms, counted one by one, that cancel", not any(bad.values()) and events > 0,
             f"{len(places) * len(at) * BATCH} transforms, {events} events, {pairs} pairs; differ: K {bad['K']}, sum mod q {bad['s0']}, "
             f"events by class and value {bad['mass']}, shares of the pairs {bad['pairs']}")


# ---------------------------------------------------------------- C. law of the device
def section_law(rep, rec, law):
    rep.say("C. the law of the device")
    recorded = rec["mass_device"] / BATCH
    gap = np.abs(law["mean"] - recorded).max() / recorded.max()
    rep.item("the expected events by value of my decisions are those of E6.5", gap < 1e-9 and np.isclose(
        BATCH * law["mean"].sum(2), rec["events_device"], rtol=1e-9).all(),
        f"{recorded.size} values, largest difference {gap:.1e} of the largest value")
    k = np.arange(LAST + 1)
    loss = np.abs(law["joint"].sum(3) - k * law["P"]).max()
    rep.item("my joint law of the number of events and one marked event: its sum over the values is k P(k)",
             loss < 1e-12 and (law["P"].sum(2) < 1 + 1e-12).all(), f"{law['P'].size} values, largest difference {loss:.1e}")
    rep.item("one and two events: my law against the direct sums over the decisions, o_c and o_c (sum of the odds - o_c)",
             law["gap"].max() < 1e-10, f"{law['gap'].size} masses, largest distance {law['gap'].max():.1e}")

    m, rng, texts, good = model(), np.random.default_rng(MY_SEED + 3), [], True
    for i, j, transforms in ((113, 3, 800_000), (113, 4, 400_000), (107, 6, 200_000)):    # where my law changes most
        up, down = decisions(m, m.residuals(m.instance(SEED + i), TIMES[j]))
        K, at, value = simulated_decisions(rng, up, down, transforms)
        P, joint = law["P"][i, j], law["joint"][i, j]
        chi = sum((np.sum(K == v) - transforms * P[v]) ** 2 / (transforms * P[v]) for v in k if transforms * P[v] > 10)
        df = int((transforms * P > 10).sum())
        whole, blocks = shares(law["mean"][i, j]), 20
        inverse = np.divide(1.0, whole, out=np.zeros_like(whole), where=whole > 0)
        for g, (name, a, b) in enumerate(CLASSES):
            mine = shares(joint[a:b + 1].sum(0) if b else law["mean"][i, j] - joint.sum(0)) - whole
            use = np.isin(K[at], range(a, b + 1)) if b else K[at] >= a
            if use.sum() < 2000:
                continue
            slopes = []
            for part in range(blocks):                          # the difference from the instance, on that of my law
                now = use & (at % blocks == part)
                seen = np.bincount(value[now], minlength=len(A)) / now.sum() - whole
                slopes.append((seen * mine * inverse).sum() / (mine * mine * inverse).sum())
            slope, se = np.mean(slopes), np.std(slopes, ddof=1) / math.sqrt(blocks)
            good &= abs(slope - 1) < 4 * se and se < 0.2
            texts.append(f"{TIMES[j]} t0, {name}: {slope:.3f} +- {se:.3f}")
        good &= chi < df + 4 * math.sqrt(2 * df) + 6
        texts.append(f"{TIMES[j]} t0, chi-square of P(k) {chi:.1f} for {df} numbers k")
        pairs = K == 2                                          # transforms with two events; their values sum to 0 mod q if they cancel
        zero = int((np.bincount(at, A[value], transforms)[pairs].astype(np.int64) % Q == 0).sum())
        expect = pairs.sum() * law["two"][i, j]
        good &= abs(zero - expect) < 4 * math.sqrt(expect)
        texts.append(f"{TIMES[j]} t0, two events that cancel {zero}, my law {expect:.1f}")
    rep.item("independent decisions simulated for instance 113 at 50 and 63 t0 and instance 107 at 100 t0 (8e5, 4e5 and 2e5 transforms): "
             "the change of the mass with the number of events over that of my law (within 4 standard errors of 1), P(k), and two events "
             "that cancel", good, "; ".join(texts))


# ---------------------------------------------------------------- D to H. the tables
def compare_run(rep, run, m, name, keys, titles, random=()):
    """One table of the run against mine; random: (its columns from random draws, my draws)."""
    theirs = read_csv(run / f"{name}.csv")
    if compare_table(rep, name, m["T"][name], theirs, keys, titles, [c for columns, _ in random for c in columns]):
        for columns, mine in random:
            random_columns(rep, name, theirs, keys, mine, columns)


def section_inside(rep, run, m):
    rep.say("D. inside an instance")
    compare_run(rep, run, m, "inside_an_instance", ["time_t0", "events_of_transform"], [
        ("counts and distances", ["instances", "events", "distance"]),
        ("law of the device", ["law_of_the_device", "law_against_the_other_events", "law_largest_instance"])], [
        (["independent_draws", "independent_draws_99_percent"], m["independent"]),
        (["draws_with_the_law", "draws_with_the_law_99_percent"], m["with_law"])])
    dealt = ["dealt_at_random", "dealt_smallest", "dealt_largest"]
    theirs = read_csv(run / "slope.csv")
    if not compare_table(rep, "slope", m["T"]["slope"], theirs, ["events_of_transform"],
                         [("slopes and intervals", ["slope", "lo", "hi"])], dealt):
        return
    # the smallest of DEALS normal values lies between these quantiles in all but 2e-4 of the cases
    rng, bad = np.random.default_rng(MY_SEED + 5), []
    near, far = np.percentile(np.abs(rng.standard_normal((100000, DEALS)).min(1)), [0.01, 99.99])
    for g, r in enumerate(theirs):
        mean, sd = m["dealt"][:, g].mean(), m["dealt"][:, g].std(ddof=1)
        ok = abs(float(r[dealt[0]]) - mean) < 4 * sd * math.sqrt(1 / DEALS + 1 / len(m["dealt"])) + 5e-4
        ok &= near <= (mean - float(r[dealt[1]])) / sd <= far * 1.2 and near <= (float(r[dealt[2]]) - mean) / sd <= far * 1.2
        if not ok:
            bad.append(f"{r['events_of_transform']}: mine {mean:.3f} with a deviation of {sd:.3f}, theirs {[r[k] for k in dealt]}")
    rep.item(f"slope: {', '.join(dealt)}, from {DEALS} deals", not bad,
             f"{len(theirs)} rows, against {len(m['dealt'])} deals of mine; all events together "
             f"{m['dealt'][:, -1].mean():.3f} with a deviation of {m['dealt'][:, -1].std(ddof=1):.3f}"
             + ("; " + "; ".join(bad) if bad else ""))


def section_pool(rep, run, m):
    rep.say("E. the pool")
    compare_run(rep, run, m, "pool", ["events_of_transform"], [
        ("counts and distances", ["events", "distance_to_all_events", "distance_to_the_masses_of_the_times",
                                  "distance_to_the_masses_of_the_instances"]),
        ("P2", ["P2", "P2_times", "P2_instances", "P2_all_events"])], [(["shuffled", "shuffled_99_percent"], m["shuffled"])])


def section_time(rep, run, m):
    rep.say("F. through time")
    largest = next(k for k in m["T"]["through_time"][0] if k.startswith("share_of_the"))
    compare_run(rep, run, m, "through_time", ["time_t0"], [
        ("counts and distances", ["events", largest, "instances", "distance_to_the_next_time"]),
        ("P2 of the pool and its fall", ["P2_of_the_pool", "pool_lo", "pool_hi", "pool_fall_to_the_last_time", "fall_lo", "fall_hi"]),
        ("P2 inside the instances", ["P2_inside_the_instances", "lo", "hi"]),
        ("by the law of the device", ["P2_by_the_device", "P2_by_the_device_plain_mean", "lines", "values", "signs", "signs_of_the_pool"])],
        [(["independent_draws", "draws_99_percent"], m["step"])])


def section_closed(rep, run, m):
    rep.say("G. the closed form, by convolution on Z_q")
    compare_run(rep, run, m, "closed_form", ["time_t0"], [
        ("counts", ["transforms", "zero_sums"]),
        ("expected zero sums and their ratio", ["one_mass", "mass_of_the_count", "ratio", "lo", "hi"]),
        ("single instances and times", ["instances_with_5", "smallest_ratio", "largest_ratio"]),
        ("counted over expected", ["counted_over_one_mass", "counted_lo", "counted_hi"]),
        ("one mass for a pool", ["mass_of_the_pool_at_this_time", "mass_of_the_instance_over_all_times"])])
    compare_run(rep, run, m, "closed_form_by_count", ["events_of_transform"], [
        ("counts", ["transforms", "zero_sums"]), ("expected zero sums", ["one_mass", "mass_of_the_count"]),
        ("counted over expected", ["counted_over_one_mass", "lo", "hi"])])
    w, p = m["z"]["at_16"].T
    p = p[w > 0]
    rep.item("from 16 events on the sum is within about 10 % of 1/q: 16 events, every instance and time with such transforms",
             np.abs(p - 1).max() < 0.11,
             f"{np.average(p, weights=w[w > 0]):.3f} times 1/q over the transforms, {p.min():.3f} to {p.max():.3f}")


def section_two(rep, run, m):
    rep.say("H. two events")
    compare_run(rep, run, m, "two_events", ["time_t0"], [
        ("counts", ["transforms", "zero_sums"]), ("closed form", ["one_mass", "mass_of_the_count", "over_one_mass"]),
        ("two different decisions", ["two_different_decisions", "decisions_over_one_mass", "decisions"]),
        ("pairs of events of different transforms", ["pairs_of_two_event_transforms", "pairs_of_all_transforms", "measured_ratio",
                                                     "lo", "hi"]),
        ("shift of the mass by the law", ["mass_moved"])])


# ---------------------------------------------------------------- I. the gates
def my_gates(rec, m):
    c = m["c"]
    k = np.arange(c["hist"].shape[2])
    sums = np.stack([(c["hist"] * k)[:, :, a:(b + 1 if b else None)].sum(2) for _, a, b in CLASSES], 2)
    pool, closed = m["T"]["pool"], [r for r in m["T"]["closed_form"] if r["time_t0"] != "all"]
    share = [r["distance_to_the_masses_of_the_instances"] / r["distance_to_all_events"] for r in pool]
    used = [r for r in closed if r["one_mass"] >= EXPECTED]
    worst = max(used, key=lambda r: abs(r["ratio"] - 1))
    return {"R0_records": ((sums == c["events"]).all(), f"{sums.size} classes of instance and time, {int((sums != c['events']).sum())} "
                           f"differ; {int(sums.sum())} events"),
            "G1_pool_is_a_mixture_of_instances": (max(share) <= 0.25, f"distances to the masses of the instances over those to all events: "
                                                  f"{', '.join(f'{v:.3f}' for v in share)}; 0.25 allowed"),
            "G2_closed_form_keeps_its_value": (abs(worst["ratio"] - 1) <= 0.05, f"largest change {100 * abs(worst['ratio'] - 1):.2f} % at "
                                               f"{worst['time_t0']} t0, 5 % allowed; {len(used)} times with 20 expected zero sums or more")}


def section_gates(rep, rec, m, log):
    rep.say("I. the gates")
    for name, (holds, numbers) in my_gates(rec, m).items():
        said = re.findall(rf"\] {name}: (\w+)", log)
        rep.item(f"{name}: {'PASS' if holds else 'FAIL'}, and so says the log", said == ["PASS" if holds else "FAIL"] and holds, numbers)


# ---------------------------------------------------------------- J. the Record
NUM = r"-?\d+(?:\.\d+)?"


def joined(text):
    """One line, no bold marks, the digit groups of a number joined."""
    text = re.sub(r"\s+", " ", text.replace("**", ""))
    return re.sub(r"(?<![\d.])\d{1,3}(?: \d{3})+(?!\.?\d)", lambda v: v.group(0).replace(" ", ""), text)


def sentences(run, log, m, T, gates_hold):
    """Every sentence of the Record: a label, its text with {} for every number, my values for them, and its
    claims, each with the reason to give if it does not hold. T: my tables, with the columns from random
    draws as the run has them."""
    inside, slope, pool, time, closed, by_count, two = (T[k] for k in TABLES)
    clock = re.findall(r"^\[\S+ (\d\d:\d\d):\d\d JST\]", log, re.M)
    out = []

    def say(label, text, *values, claims=()):
        out.append((label, text, list(values), [why for ok, why in claims if not ok]))

    def span(rows, k):
        v = [r[k] for r in rows if r[k] is not None]
        return min(v), max(v)

    def row(rows, key):
        return next(r for r in rows if next(iter(r.values())) == key)

    say("the run", f"Run `{run.name}` ({clock[0]} to {clock[-1]} JST), no simulation: tables in `results/E6.7/{run.name}/`, log "
        f"`logs/E6.7/E6.7_{run.name}.log`; it reads the records of E6.5 `{SOURCE}`, {{}} events of {{}} transforms. "
        "R0, G1 and G2 PASS.", int(m["c"]["events"].sum()), int(m["c"]["hist"].sum()), claims=[(gates_hold, "a gate fails")])

    # inside an instance
    def case(r):
        return r["time_t0"], r["events_of_transform"]

    all_slope, dealt = slope[-1], (slope[-1]["dealt_smallest"], slope[-1]["dealt_largest"])
    over = [r for r in inside if r["distance"] > r["independent_draws_99_percent"]]
    say("inside an instance, the distances", "Inside an instance at one time the values hardly depend on the number of events, and the "
        "small dependence follows that of independent decisions (`inside_an_instance.csv`, `slope.csv`): in the {} cases of class and time "
        "the distance between the events of a class and the other events of the same instance is {} to {}, that of independent draws "
        "of the same sizes {} to {}.", len(inside), *span(inside, "distance"), *span(inside, "independent_draws"),
        claims=[(all_slope["lo"] <= 1 <= all_slope["hi"], "the slope is not 1"), (all_slope["lo"] > dealt[1], "the slope may be 0")])
    say("inside an instance, the cases above the draws", "It is above their 99 % point in {} cases (6 to 15 events at 50 and 63 t0, 16 "
        "and more at 100 t0); draws with the masses of the law of the device give {}, {} and {} there against {}, {} and {}, below "
        "their 99 % points.", len(over), *(r["draws_with_the_law"] for r in over), *(r["distance"] for r in over), claims=[
            ([case(r) for r in over] == [(50, "6-15"), (63, "6-15"), (100, "16+")], "other cases are above the point"),
            (all(r["distance"] < r["draws_with_the_law_99_percent"] for r in over), "not below the 99 % points of the law")])
    say("inside an instance, the slope", "The slope of the measured difference on that of the law is {} ({} to {}), against {} to {} for "
        "20 deals of the events at random.", *(all_slope[k] for k in ("slope", "lo", "hi")), *dealt)
    shift = {case(r): r["law_of_the_device"] for r in inside}
    apart = [(63, "6-15"), (100, "16+")]
    most = max(r["law_of_the_device"] for r in inside if r["events"] >= 20000 and case(r) not in apart)
    mean = dict(zip(TIMES, m["c"]["events"].sum((0, 2)) / (INSTANCES * BATCH)))
    first = {name: a for name, a, _ in CLASSES}
    largest = sorted(shift, key=shift.get)[-4:]
    say("inside an instance, the law", "The law moves the mass of a class by at most {} against the mass of its instance ({} to {} against "
        "the other events), most for the classes far above the mean number of events, and by at most {} where the class holds 20000 "
        "events or more, 6 to 15 events at 63 t0 ({}) and 16 and more at 100 t0 ({}) excepted.", max(shift.values()),
        *span(inside, "law_against_the_other_events"), most, *(shift[k] for k in apart), claims=[
            (all(first[name] > 2.5 * mean[t] for t, name in largest), f"the four largest are {largest}"),
            (all(shift[k] > most for k in apart), "the exceptions are none")])
    early = row(two, 25)
    say("inside an instance, one instance and 25 t0", "These are means over the instances; in one instance the shift reaches {}. For two "
        "events at 25 t0, with too few events for this table, it is {} (`two_events.csv`).", max(r["law_largest_instance"] for r in inside),
        early["mass_moved"], claims=[(not any(r["time_t0"] == 25 for r in inside), "25 t0 is in the table")])

    # the pool
    one, many, near = pool[0], pool[-1], "distance_to_the_masses_of_the_instances"
    part = [100 * r[near] / r["distance_to_all_events"] for r in pool]
    say("the pool", "In the pool the mass changes with the number of events because the instances and times change (`pool.csv`): the "
        "events of transforms with one event are {} from the mass of all events, {} from the masses of their times, and {} from the "
        "masses of their instances at each time; events dealt out to the classes at random inside every instance and time give {} on "
        "average and {} at the 99 % point.", *(one[k] for k in (
            "distance_to_all_events", "distance_to_the_masses_of_the_times", near, "shuffled", "shuffled_99_percent")))
    say("the pool, every class", "For the classes up to 15 events the last distance is below this point, so the small dependence above "
        "does not show in the pool; for 16 and more, with {} million events, it is {} against {}.", many["events"] / 1e6, many[near],
        many["shuffled_99_percent"], claims=[
            (all((r[near] < r["shuffled_99_percent"]) == (r is not many) for r in pool), "other classes are above it")])
    say("the pool, the share", "The distance to the masses of the instances is {} % to {} % of that to all events.", min(part), max(part))
    say("the pool, P2", "P2 of the pool falls from {} with one event to {} with 16 and more; the masses of the instances alone give {} "
        "to {}.", *(r[k] for k in ("P2", "P2_instances") for r in (one, many)),
        claims=[(all(a["P2"] > b["P2"] for a, b in zip(pool, pool[1:])), "it does not fall at every step")])

    # through time; an excess over random draws is taken from the digits of the table, both numbers
    steps, start, second, last = time[:-1], time[0], time[1], time[-1]
    more = [100 * (round(r["distance_to_the_next_time"], 4) / r["independent_draws"] - 1) for r in steps]
    say("through time, the distances", "The mass changes with time inside an instance (`through_time.csv`): from one time to the next the "
        "distance is {} to {}. At the first step it is inside the spread of independent draws ({} against a 99 % point of {}, {} "
        "instances); from 32 t0 on it is above their 99 % point at every step, {} % above their mean at the second and {} % to {} % "
        "from 40 t0 on.", *span(steps, "distance_to_the_next_time"), *(start[k] for k in (
            "distance_to_the_next_time", "draws_99_percent", "instances")), more[1], min(more[2:]), max(more[2:]),
        claims=[([r["distance_to_the_next_time"] > r["draws_99_percent"] for r in steps] == [False] + 7 * [True],
                 "other steps are inside")])
    say("through time, P2 of the pool", "P2 of the pool falls from {} ({} to {}) at 25 t0 to {} ({} to {}) at 250 t0, over the same "
        "instances by {} ({} to {}) from 32 t0 on; from 25 t0 on the interval includes 0 ({}, {} to {}).",
        *(r[k] for r in (start, last) for k in ("P2_of_the_pool", "pool_lo", "pool_hi")),
        *(r[k] for r in (second, start) for k in ("pool_fall_to_the_last_time", "fall_lo", "fall_hi")),
        claims=[(start["fall_lo"] < 0 < start["fall_hi"], "the interval from 25 t0 on leaves out 0"),
                (second["fall_lo"] > 0 and all(a["P2_of_the_pool"] > b["P2_of_the_pool"] for a, b in zip(time, time[1:])),
                 "it does not fall")])
    say("through time, P2 inside the instances", "The mean P2 inside the instances rises from {} ({} to {}) to {}.",
        *(start[k] for k in ("P2_inside_the_instances", "lo", "hi")), last["P2_inside_the_instances"])
    say("through time, lines and signs", "At 25 t0 the events of an instance come from few lines, {} as 1/(sum of squared shares) against "
        "{} at 250 t0, and an exponent seldom has both signs: they are balanced to {} against {}, and to {} or {} in the pool "
        "at every time.",
        *(r[k] for k in ("lines", "signs") for r in (start, last)), *span(time, "signs_of_the_pool"))
    say("through time, the weights", "The mean has the events as weights, and {} instances hold {} % of them at 25 t0; the plain mean "
        "over the instances is {} by the law of the device, against {} with these weights.", start["instances"],
        100 * start[f"share_of_the_{start['instances']}_largest_instances"],
        start["P2_by_the_device_plain_mean"], start["P2_by_the_device"])
    p2, w = cancel(shares(m["law"]["mean"])), m["c"]["hist"][:, :, 2]
    at = {(a, b): float(np.average(p2[:, TIMES.index(a)], weights=w[:, TIMES.index(b)])) for a in (40, 80) for b in (40, 80)}
    growth = at[80, 80] - at[40, 40]
    parts = [(at[80, b] - at[40, b]) / growth for b in (40, 80)]
    logged = re.search(rf"grows by ({NUM}); part of the masses of the same instances ({NUM}) to ({NUM}),", log)
    say("through time, K = 2 in E6.6", "In E6.6 the share of zero sums at K = 2 grows with time for this reason and because the transforms "
        "with two events come from other instances later: on the instances of E6.5 the share that the masses of the instances give at "
        "K = 2 grows by {} from 40 to 80 t0, and the masses of the same instances give {} % or {} % of it, as the instances are weighted "
        "at 40 or at 80 t0 (log).", growth, *(100 * v for v in parts), claims=[
            (logged and all(cell_equals(t, v) for t, v in zip(logged.groups(), (growth, *sorted(parts)))), "the log has other values")])

    # the closed form
    total, c = closed[-1], {r["time_t0"]: r for r in closed}
    later = [c[t] for t in TIMES[2:] if t in c and c[t]["one_mass"] >= EXPECTED]
    say("the closed form", "The closed form with one mass for every number of events (`closed_form.csv`, `two_events.csv`): by the law of "
        "the device the mass of each number changes the zero sums by a factor of {} ({} to {}) over all times, {} at 25 t0, where {} "
        "are expected, {} at 32 t0, and {} to {} from 40 t0 on where 20 or more are expected; in one instance at one time by {} to {} "
        "where 5 or more are expected.", *(total[k] for k in ("ratio", "lo", "hi")), c[25]["ratio"], c[25]["one_mass"], c[32]["ratio"],
        *span(later, "ratio"), total["smallest_ratio"], total["largest_ratio"])
    pairs, middle, low = two[-1], row(two, 32), row(two, 80)
    rest, keys = [r for r in two if r["time_t0"] in TIMES[2:]], ("measured_ratio", "lo", "hi", "over_one_mass")
    outside = [r["time_t0"] for r in two if not r["lo"] <= r["over_one_mass"] <= r["hi"]]
    say("the closed form, the measured values", "Over all times the measured values say the same at K = 2, which holds {} of the {} "
        "counted zero sums: two events from two transforms with two events cancel {} ({} to {}) times as often as two events from any two "
        "transforms of the same instance and time, where the law gives {}.", pairs["zero_sums"], total["zero_sums"],
        *(pairs[k] for k in keys), claims=[("all" not in outside, "the interval leaves out the law")])
    say("the closed form, the measured values at one time", "At 32 t0 they give more than the law, {} ({} to {}) against {}, and at 80 t0 "
        "less, {} ({} to {}) against {}; from 40 t0 on the ratio is {} to {}.", *(r[k] for r in (middle, low) for k in keys),
        *span(rest, "measured_ratio"), claims=[(outside == [32, 80], f"the intervals leave out the law at {outside} t0")])
    single = max(abs(total[k] - 1) for k in ("smallest_ratio", "largest_ratio"))
    say("the closed form, the conclusion", "So for the closed form, summed over the instances, the mass of a value can be taken as "
        "independent of K inside each instance and time, to 1 % from 40 t0 on; in a single instance the law changes it by up to {} %.",
        100 * single, claims=[(max(abs(r["ratio"] - 1) for r in later) < 0.01, "the law changes it by more"),
                              (max(abs(r["measured_ratio"] - 1) for r in rest) < 0.01, "the measured ratio is farther from 1")])
    late = row(two, 100)
    say("the closed form, few decisions", "This is not what I expected of the early times: there two events of one transform come from few "
        "decisions, {} and {} at 25 and 32 t0 as 1/(sum of squared shares) against {} at 100 t0, each of which is wrong once at most.",
        *(r["decisions"] for r in (early, middle, late)))
    k2, k3, keys = row(by_count, 2), row(by_count, 3), ("counted_over_one_mass", "lo", "hi")
    laws = next(r for r in read_csv(ROOT / LAWS_OF_E66) if r["K"] == "3")
    say("what the closed form leaves out", "What the closed form leaves out is larger than this: the counted zero sums are {} ({} to {}) "
        "times those with one mass, {} ({} to {}) at K = 2 and {} ({} to {}) at K = 3 (`closed_form_by_count.csv`), since the events of "
        "a transform are different decisions (by the law {} times at K = 2, `two_events.csv`, and {} times at K = 3, law 4 over law 3 in "
        "E6.6) and the decisions of one digit share the input bits (E6.5).",
        *(total[k] for k in ("counted_over_one_mass", "counted_lo", "counted_hi")), *(r[k] for r in (k2, k3) for k in keys),
        pairs["decisions_over_one_mass"], float(laws["law_device_decisions"]) / float(laws["law_device_mass"]),
        claims=[(total["counted_lo"] - 1 > 1 - total["ratio"], "it is not larger")])
    pool_mass, own = "mass_of_the_pool_at_this_time", [c[t] for t in TIMES[:7]]
    say("over a pool", "Over a pool the mass is not one: with the mass of all instances of a time the closed form gives {}, {}, {}, {}, "
        "{}, {} and {} times as many zero sums from 25 to 100 t0, and {} against {} over all times; with one mass of the instance for "
        "all its times {}.", *(r[pool_mass] / r["one_mass"] for r in own), total[pool_mass], total["one_mass"],
        total["mass_of_the_instance_over_all_times"])
    wrong = [f"{r['zero_sums']} at {r['time_t0']} t0 against {r['one_mass']:.1f} and {r[pool_mass]:.1f}" for r in own[:6] + [total]
             if not (r["one_mass"] < r["zero_sums"] < (r["one_mass"] + r[pool_mass]) / 2)]
    after = own[6]
    say("over a pool, the count", "The count, {}, lies between {} and {} and nearer to {}, and so it does at every time from 25 to "
        "80 t0; at 100 t0 it is below both ({} against {} and {}).", total["zero_sums"], total["one_mass"], total[pool_mass],
        total["one_mass"], *(after[k] for k in ("zero_sums", "one_mass", pool_mass)), claims=[
            (not wrong, "not so for " + "; ".join(wrong)),
            (after["zero_sums"] < min(after["one_mass"], after[pool_mass]), "at 100 t0 it is not below both")])
    say("over a pool, the conclusion", "It has to be applied to each instance and time and then averaged.")
    say("the array", "All of this is for the array of E6.5: {} rows, q = {}, 2-bit cells, 1-bit digits, uniform inputs.", N, Q)
    return out


def section_record(rep, protocol, statements, m):
    rep.say("J. the Record (R4)")
    record = joined(protocol.split("## Record", 1)[1])
    left = np.ones(len(record), bool)
    for label, text, values, broken in statements:
        v = re.search(re.escape(text).replace(r"\{\}", f"({NUM})"), record)
        if not v:
            rep.item(f"Record, {label}", False, "the sentence is not in the Record as I state it")
            continue
        left[v.start():v.end()] = False
        bad = [f"{t} against {a:.6g}" for t, a in zip(v.groups(), values) if not cell_equals(t, a)] + broken
        rep.item(f"Record, {label}", not bad, f"{len(values)} numbers" + (f" ({', '.join(v.groups())})" if values else "")
                 + ("; wrong: " + "; ".join(bad) if bad else ""))
    for v in re.finditer(r"`[^`]*`", record):
        left[v.start():v.end()] = False
    says = re.search(r"R3( and R4)? PASS[^.;]*", record)
    if says:
        left[says.start():says.end()] = False
        rep.item("Record: it says that R3 passes, which every item above supports", not rep.failed,
                 f"{rep.passed} PASS, {len(rep.failed)} FAIL before this one")
    words = [v for v in re.finditer(r"[^ ]+", record) if left[v.start():v.end()].any() and re.search(r"[A-Za-z\d]", v.group(0))]
    rest = " ".join(v.group(0) for v in words)
    rep.item("Record: every word and number is in one of these sentences", not words,
             f"{len(words)} left" + (f": '{rest[:300]}'" if words else ""))

    first = {k: v[:8] for k, v in m["c"].items()}
    law = {k: v[:8] for k, v in m["law"].items()}
    rows, _, _ = table_inside(first, law, sets=0)
    shift = [r["law_of_the_device"] for r in rows if r["events_of_transform"] != "16+"]
    one, each = (m["z"][k][:8].sum((0, 2))[:8] for k in ("one", "each"))
    change = 100 * np.abs(each / one - 1).max()
    known = re.search(rf"the law of the device gave distances from ({NUM}) to ({NUM}), and the two closed forms differed by at most "
                      rf"({NUM}) %", joined(protocol))
    rep.item("Known before the run: the law of the device (up to 15 events) and the closed forms of the first 8 instances", known and all(
        cell_equals(t, v) for t, v in zip(known.groups(), (min(shift), max(shift), change))),
        f"{min(shift):.4f} to {max(shift):.4f}, {change:.3f} %"
        + (f"; the protocol: {', '.join(known.groups())}" if known else "; not found"))
    known = re.search(rf"the counted zero sums are ({NUM}) times those of the closed form", joined(protocol))
    ratio = m["T"]["closed_form"][-1]["counted_over_one_mass"]
    rep.item("Known before the run: counted over expected zero sums", known and cell_equals(known.group(1), ratio), f"{ratio:.4f}")


# ---------------------------------------------------------------- all sections
def compare(rep, run, log_path, protocol, rec, m, records=True, law=True):
    log = log_path.read_text()
    section_run(rep, run, log_path)
    if records:
        section_records(rep, rec, m["c"])
    if law:
        section_law(rep, rec, m["law"])
    for section in (section_inside, section_pool, section_time, section_closed, section_two):
        section(rep, run, m)
    section_gates(rep, rec, m, log)
    # for the Record: my tables, with the columns from random draws as the run has them, since my draws are others
    T = {}
    for name in TABLES:
        T[name] = [dict(r) for r in m["T"][name]]
        for a, b in zip(T[name], read_csv(run / f"{name}.csv")):
            a.update({k: float(v) if v else None for k, v in b.items() if k not in a})
    gates = all(v[0] for v in my_gates(rec, m).values())
    section_record(rep, protocol, sentences(run, log, m, T, gates), m)


# ---------------------------------------------------------------- errors planted in copies
def edit(path, old, new):
    text = path.read_text()
    assert old in text, f"nothing to change for {old!r}"
    path.write_text(text.replace(old, new, 1))


def edit_cell(path, where, column, new):
    """Changes one cell of a csv file and says what it was; where: the first row with these values."""
    rows = read_csv(path)
    row = next(r for r in rows if all(r[k] == v for k, v in where.items()))
    row[column] = new(row[column])
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def selftest(folder, run, log_path, rec, m):
    """Every planted error is made in a fresh copy of the run, its log, the protocol, the records or my
    laws, and has to make items fail that pass without it."""
    rep = Report()
    rep.say(f"E6.7 self-test of the independent check, copies of {run.name}")

    def results(name, change=None, rec=rec, m=m, records=False, law=False):
        base = folder / name
        shutil.rmtree(base, ignore_errors=True)
        copy = base / run.name
        shutil.copytree(run, copy)
        log, protocol = base / "run.log", base / "protocol.md"
        shutil.copy(log_path, log)
        shutil.copy(ROOT / PROTOCOL, protocol)
        if change:
            change(copy, log, protocol)
        q = Report(quiet=True)
        compare(q, copy, log, protocol.read_text(), rec, m, records, law)
        return q
    clean = results("unchanged", records=True, law=True)
    rep.say(f"      the unchanged copy: {clean.passed} PASS, {len(clean.failed)} FAIL {clean.failed or ''}".rstrip())

    def planted(name, text, **how):
        q = results(name, **how)
        before = {v for v in clean.lines if v.startswith("FAIL")}
        new = [v[6:] for v in q.lines if v.startswith("FAIL") and v not in before]
        rep.item(f"planted: {text}", new, f"{len(new)} items fail: " + " | ".join(v[:110] for v in new[:4])
                 + (" | ..." if len(new) > 4 else "") if new else "not caught")

    def add(step, digits):
        return lambda v: f"{float(v) + step:.{digits}f}"

    def cell(table, where, column, new):
        return lambda c, *_: edit_cell(c / f"{table}.csv", where, column, new)

    def times(factor, digits):
        return lambda v: f"{factor * float(v):.{digits}f}"

    planted("a_distance", "inside_an_instance: a distance 0.0001 too large (3-5 events, 63 t0)", change=cell(
        "inside_an_instance", {"time_t0": "63", "events_of_transform": "3-5"}, "distance", add(1e-4, 4)))
    planted("b_law", "inside_an_instance: the law against the other events 0.0002 too large (6-15 events, 80 t0)", change=cell(
        "inside_an_instance", {"time_t0": "80", "events_of_transform": "6-15"}, "law_against_the_other_events", add(2e-4, 4)))
    planted("c_draws", "inside_an_instance: independent draws 1 % too small (1 event, 50 t0)", change=cell(
        "inside_an_instance", {"time_t0": "50", "events_of_transform": "1"}, "independent_draws", times(0.99, 4)))
    planted("d_law_draws", "inside_an_instance: draws with the law as if they were independent draws (16+ events, 100 t0)", change=cell(
        "inside_an_instance", {"time_t0": "100", "events_of_transform": "16+"}, "draws_with_the_law", lambda v: "0.0314"))
    planted("e_slope", "slope: 0.002 too large for 3-5 events", change=cell("slope", {"events_of_transform": "3-5"}, "slope", add(2e-3, 3)))
    planted("f_dealt", "slope: a deal at random with a slope of 0.5 for all events", change=cell(
        "slope", {"events_of_transform": "all"}, "dealt_largest", lambda v: "0.500"))
    planted("g_pool", "pool: P2 of the masses of the instances off by 0.00001 (2 events)", change=cell(
        "pool", {"events_of_transform": "2"}, "P2_instances", add(1e-5, 5)))
    planted("h_shuffled", "pool: the 99 % point of the shuffled events 10 % too low (3-5 events)", change=cell(
        "pool", {"events_of_transform": "3-5"}, "shuffled_99_percent", times(0.9, 5)))
    planted("i_fall", "through_time: the lower end of the fall of P2 from 32 t0 off by 0.0001", change=cell(
        "through_time", {"time_t0": "32"}, "fall_lo", add(1e-4, 5)))
    planted("j_lines", "through_time: 0.1 lines too many at 40 t0", change=cell("through_time", {"time_t0": "40"}, "lines", add(0.1, 1)))
    planted("k_closed", "closed_form: 0.4 zero sums more with the mass of each number at 63 t0", change=cell(
        "closed_form", {"time_t0": "63"}, "mass_of_the_count", add(0.4, 1)))
    planted("l_single", "closed_form: the smallest ratio of one instance at 80 t0 off by 0.001", change=cell(
        "closed_form", {"time_t0": "80"}, "smallest_ratio", add(1e-3, 4)))
    planted("m_by_count", "closed_form_by_count: one zero sum more at K = 5", change=cell(
        "closed_form_by_count", {"events_of_transform": "5"}, "zero_sums", lambda v: str(int(v) + 1)))
    planted("n_pairs", "two_events: the measured ratio at 50 t0 off by 0.0003", change=cell(
        "two_events", {"time_t0": "50"}, "measured_ratio", add(3e-4, 4)))
    planted("o_decisions", "two_events: two different decisions 0.2 too many at 80 t0", change=cell(
        "two_events", {"time_t0": "80"}, "two_different_decisions", add(0.2, 1)))
    planted("p_record", "0.0168 written as 0.0186 in the Record", change=lambda c, log, protocol: edit(protocol, "0.0168", "0.0186"))
    planted("q_rounding", "0.853 rounded to 0.86 in the Record", change=lambda c, log, protocol: edit(protocol, "0.853 (", "0.86 ("))
    planted("r_sentence", "a sentence added to the Record", change=lambda c, log, protocol: edit(
        protocol, "R0, G1 and G2 PASS.", "R0, G1 and G2 PASS. The pool has 7 classes."))
    planted("s_gate", "the log says that G2 fails", change=lambda c, log, protocol: edit(
        log, "G2_closed_form_keeps_its_value: PASS", "G2_closed_form_keeps_its_value: FAIL"))

    moved = dict(rec, mass=rec["mass"].copy())                  # one event of instance 9 at 80 t0 in the next class
    a = int(np.argmax(moved["mass"][9, 5, 2]))
    moved["mass"][9, 5, 2, a] -= 1
    moved["mass"][9, 5, 3, a] += 1
    planted("t_records", "one event of the records in the wrong class (instance 9, 80 t0)", rec=moved, m=dict(m, c=counts_of(moved)),
            records=True)

    wrong = dict(m["law"], joint=m["law"]["joint"].copy())      # the mass of the instance for one event, as if K did not matter
    wrong["joint"][:, :, 1] = m["law"]["P"][:, :, 1, None] * shares(m["law"]["mean"])
    rows, _, _ = table_inside(m["c"], wrong, sets=0)
    planted("u_no_dependence", "a law of the device in which one event has the mass of the instance", law=True,
            m=dict(m, law=wrong, T=dict(m["T"], inside_an_instance=rows)))
    rep.total()
    return rep


# ---------------------------------------------------------------- main
def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--run", default=None, help="directory of the run, results/E6.7/<run>")
    p.add_argument("--cache", default=None, help="keeps the laws of the device in this directory")
    p.add_argument("--selftest", default=None, metavar="DIR", help="plants errors in copies under DIR")
    args = p.parse_args()
    folder = ROOT / "results" / "E6.7"
    run = (ROOT / args.run if args.run else sorted(v for v in folder.iterdir() if not v.name.endswith("_smoke"))[-1]).resolve()
    log_path = ROOT / "logs" / "E6.7" / f"E6.7_{run.name}.log"
    rec = load_records()
    m = my_numbers(rec, laws_of_all(args.cache))
    if args.selftest:
        return 0 if not selftest(Path(args.selftest).resolve(), run, log_path, rec, m).failed else 1
    rep = Report()
    rep.say(f"E6.7 independent check of results/E6.7/{run.name}, with the records of E6.5 {SOURCE}")
    compare(rep, run, log_path, (ROOT / PROTOCOL).read_text(encoding="utf-8"), rec, m)
    rep.total()
    (run / "independent_check.txt").write_text("\n".join(rep.lines) + "\n", encoding="utf-8")
    return 0 if not rep.failed else 1


if __name__ == "__main__":
    sys.exit(main())
