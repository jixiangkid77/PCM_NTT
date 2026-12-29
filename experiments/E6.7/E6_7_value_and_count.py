"""E6.7: does the value of an event depend on the number of events of its transform?

The closed form for a random number of events takes this number as independent of the values. In
the pooled traces of E6.5 the mass of the values changes with the number of events, but a pool
over instances and times mixes devices: an instance with many events has its own mass. Here the
two are taken apart, inside one instance at one time and in the pool, from the records of E6.5,
and the effect on the closed form is computed.

Usage:  python experiments/E6.7/E6_7_value_and_count.py [--smoke]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E6_7_config as C  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.events import decisions  # noqa: E402
from pcm_ntt.stats import ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

A = alphabet(C.CELL_BITS, C.DAC_BITS, C.Q)
MINUS = np.searchsorted(A, C.Q - A)
NAMES = [name for name, _, _ in C.CLASSES]


def distance(a, b):
    """Total variation distance of two masses (last axis)."""
    return np.abs(a - b).sum(axis=-1) / 2


def normal(x):
    """Counts as shares along the last axis; no counts, no shares."""
    s = x.sum(axis=-1, keepdims=True)
    return np.divide(x, s, out=np.zeros(np.shape(x)), where=s > 0)


def pair(m):
    """Probability that two independent draws from a mass cancel."""
    return (m * m[..., MINUS]).sum(axis=-1)


# ------------------------------------------------------------------ the law of the device
def given_the_count(up, down, value, k_max):
    """Law of the value of one event of a transform with k events, k = 1, ..., k_max, when every decision is
    wrong independently of the others with its own probability; row k - 1 is the law for k events. Also P(K = k)."""
    p = up + down
    on = p > 0
    odds = (p[on] / (1 - p[on])).ravel()
    e = np.zeros(k_max + 1)                                      # elementary symmetric sums of the odds
    e[0] = 1
    for o in odds:
        e[1:] += o * e[:-1]
    without, out = np.ones(len(odds)), np.zeros((k_max, len(A)))
    for k in range(1, k_max + 1):                                # without: the sums of order k - 1 without decision c
        c = odds * without
        out[k - 1] = sum(np.bincount(v[on], weights=c * (x[on] / p[on]), minlength=len(A)) for v, x in ((value[0], up), (value[1], down)))
        without = e[k] - c
    return normal(out), e * np.exp(np.log1p(-p[on]).sum())


def two_decisions(up, down, value):
    """Probability that the events of a transform with two events cancel: two different decisions, each at its own odds.
    Both signs of one decision exclude each other."""
    p = up + down
    odds = p / (1 - p)
    by_value = sum(np.bincount(v.ravel(), weights=(x / (1 - p)).ravel(), minlength=len(A)) for v, x in zip(value, (up, down)))
    pairs = odds.sum() ** 2 - (odds ** 2).sum()
    return ((by_value * by_value[MINUS]).sum() - 2 * (up * down / (1 - p) ** 2).sum()) / pairs if pairs > 0 else 0.0


def device(args):
    """What the probabilities of the decisions of one instance give at every time: the law of a value for each number of
    events, P(K = k), the expected events by value, two events that cancel, and the sums of squares of the shares of the
    lines (row and slice) and of the decisions."""
    k, taus = args
    model = TraceModel(ntt_matrix(C.N, C.Q, find_nth_root_of_unity(C.N, C.Q)), C.Q, C.CELL_BITS, C.DAC_BITS)
    s, d = np.meshgrid(np.arange(model.Kw), np.arange(model.Kx), indexing="ij")
    value = [np.broadcast_to(np.searchsorted(A, model.values(s, d, np.full(s.shape, g))), (C.N, *s.shape)) for g in (1, -1)]
    nu, out = model.instance(C.FIRST_SEED + k), []
    for tau in taus:
        up, down = decisions(model, model.residuals(nu, float(tau)))
        law, pk = given_the_count(up, down, value, C.LAW_TO)
        events = sum(np.bincount(v.ravel(), weights=x.ravel(), minlength=len(A)) for v, x in zip(value, (up, down)))
        p = up + down
        square = [((x / p.sum()) ** 2).sum() if p.any() else 0.0 for x in (p.sum(axis=2), p)]
        out.append((law, pk, events, two_decisions(up, down, value), *square))
    return [np.array(v) for v in zip(*out)]


def zero_sums(mass):
    """(1/q) sum_u phi(u)^k for k = 1, ..., LAW_TO independent draws from a mass on A."""
    m = np.zeros(C.Q)
    m[A] = mass
    phi, p, out = np.fft.rfft(m).conj(), 1, []
    for _ in range(C.LAW_TO):
        p = p * phi
        out.append((2 * p.real.sum() - p[0].real) / C.Q if mass.any() else 0.0)
    return np.array(out)


def closed_forms(args):
    """P(S = 0 | K = k) of one instance at every time, k up to LAW_TO: with one mass for all k, and with the mass of k."""
    law, own = args
    one = np.array([zero_sums(m) for m in own])
    by_k = np.array([[zero_sums(law[j, k])[k] for k in range(C.LAW_TO)] for j in range(len(own))])
    return one, by_k


def class_laws(law, pk, events, counts):
    """Mass of every class by the law of the device: up to LAW_TO events each number of events with its counted events,
    beyond it all events less those of the smaller numbers."""
    k = np.arange(1, C.LAW_TO + 1)
    out = np.zeros((*events.shape[:2], len(C.CLASSES), len(A)))
    for i, (_, lo, hi) in enumerate(C.CLASSES):
        if hi <= C.LAW_TO:
            out[:, :, i] = normal((counts[..., lo:hi + 1, None] * k[lo - 1:hi, None] * law[:, :, lo - 1:hi]).sum(2))
        else:
            left = events - (pk[..., 1:, None] * k[:, None] * law).sum(2)
            out[:, :, i] = normal(np.where(left.sum(-1, keepdims=True) > 1e-9, np.maximum(left, 0), 0))
    return out


# ------------------------------------------------------------------ tables
def both_sides(mass, i):
    """Events by value of class i and of all other transforms, by instance and time, and where both hold SMALLEST events."""
    here = mass[:, :, i]
    rest = mass.sum(axis=2) - here
    return here, rest, (here.sum(-1) >= C.SMALLEST) & (rest.sum(-1) >= C.SMALLEST)


def law_of_the_rest(mass, laws, i):
    """Mass of all other transforms by the law of the device, every class with its counted events."""
    n = mass.sum(axis=-1)
    return normal(sum(n[:, :, g, None] * laws[:, :, g] for g in range(len(C.CLASSES)) if g != i))


def inside(mass, laws, own, taus, rng):
    """One instance at one time: the values of the transforms of one class against those of all its other transforms."""
    rows = []
    for j, t in enumerate(taus):
        for i, name in enumerate(NAMES):
            here, rest, enough = (v[:, j] for v in both_sides(mass, i))
            use = np.nonzero(enough)[0]
            if not len(use):
                continue
            n1, n2 = here[use].sum(1), rest[use].sum(1)
            mean = lambda x: f"{(x @ n1) / n1.sum():.4f}"  # noqa: E731, B023
            other = law_of_the_rest(mass, laws, i)[use, j]
            row = {"time_t0": t, "events_of_transform": name, "instances": len(use), "events": int(n1.sum()),
                   "distance": mean(distance(normal(here[use]), normal(rest[use])))}
            pooled = normal(here[use] + rest[use])
            for key, a, b in (("independent_draws", pooled, pooled), ("draws_with_the_law", laws[use, j, i], other)):
                drawn = np.zeros((C.REPLICATES, len(use)))
                for c in range(len(use)):
                    x, y = rng.multinomial(n1[c], a[c], C.REPLICATES), rng.multinomial(n2[c], b[c], C.REPLICATES)
                    drawn[:, c] = distance(x / n1[c], y / n2[c])
                average = drawn @ n1 / n1.sum()
                row.update({key: f"{average.mean():.4f}", f"{key}_99_percent": f"{np.percentile(average, 99):.4f}"})
            row.update({"law_of_the_device": mean(distance(laws[use, j, i], own[use, j])),
                        "law_against_the_other_events": mean(distance(laws[use, j, i], other)),
                        "law_largest_instance": f"{distance(laws[use, j, i], own[use, j]).max():.4f}"})
            rows.append(row)
    return rows


def slope(mass, laws, rng):
    """Measured difference between a class and the other events of its instance and time on the difference that the law of
    the device gives: weighted least squares through 0, one slope for each class and for all. 1: the dependence of
    independent decisions, 0: none. The same for events dealt out to the classes at random."""
    def terms(m):
        top, bottom = np.zeros((2, len(m), len(C.CLASSES)))
        share = normal(m.sum(axis=2))
        for i in range(len(C.CLASSES)):
            here, rest, use = both_sides(m, i)
            x = laws[:, :, i] - law_of_the_rest(m, laws, i)
            y = normal(here) - normal(rest)
            n1, n2 = here.sum(-1), rest.sum(-1)
            w = np.where(use, n1 * n2 / np.maximum(n1 + n2, 1), 0)[..., None]
            w = np.divide(w, share, out=np.zeros(share.shape), where=share > 0)
            top[:, i], bottom[:, i] = (w * x * y).sum(axis=(1, 2)), (w * x * x).sum(axis=(1, 2))
        return top, bottom

    top, bottom = terms(mass)
    dealt = []
    for _ in range(C.DEALS):
        m, left = np.zeros_like(mass), mass.sum(axis=2)
        for i in range(len(C.CLASSES)):
            size = mass[:, :, i].sum(-1)
            for a, b in zip(*np.nonzero(size)):
                m[a, b, i] = rng.multivariate_hypergeometric(left[a, b], size[a, b], method="marginals")
            left = left - m[:, :, i]
        x, y = terms(m)
        dealt.append([*(x.sum(0) / y.sum(0)), x.sum() / y.sum()])
    dealt, rows = np.array(dealt), []
    for i, name in enumerate([*NAMES, "all"]):
        at = slice(None) if name == "all" else slice(i, i + 1)
        r, lo, hi = ratio_bootstrap(top[:, at].sum(1), bottom[:, at].sum(1))
        rows.append({"events_of_transform": name, "slope": f"{r:.3f}", "lo": f"{lo:.3f}", "hi": f"{hi:.3f}",
                     "dealt_at_random": f"{dealt[:, i].mean():.3f}", "dealt_smallest": f"{dealt[:, i].min():.3f}",
                     "dealt_largest": f"{dealt[:, i].max():.3f}"})
    return rows


def in_the_pool(mass, rng):
    """All instances and times: the values of one class against the mass that its events would have if each took the
    mass of its own instance and time. `shuffled`: the same distance when the events of every instance and time are
    dealt out to the classes at random, each class keeping its number of events there."""
    all_events = mass.sum(axis=2)
    own, rows = normal(all_events), []
    everything = normal(mass.sum(axis=(0, 1, 2)))
    for i, name in enumerate(NAMES):
        m = mass[:, :, i]
        mixture = normal((m.sum(-1)[..., None] * own).sum(axis=(0, 1)))
        by_time = normal((m.sum(axis=(0, 2))[:, None] * normal(mass.sum(axis=(0, 2)))).sum(0))
        here = normal(m.sum(axis=(0, 1)))
        size, dealt = m.sum(axis=-1), np.zeros((C.REPLICATES, len(A)))
        for a, b in zip(*np.nonzero(size)):
            dealt += rng.multivariate_hypergeometric(all_events[a, b], size[a, b], C.REPLICATES, method="marginals")
        drawn = distance(normal(dealt), mixture)
        rows.append({"events_of_transform": name, "events": int(m.sum()), "distance_to_all_events": f"{distance(here, everything):.4f}",
                     "distance_to_the_masses_of_the_times": f"{distance(here, by_time):.4f}",
                     "distance_to_the_masses_of_the_instances": f"{distance(here, mixture):.5f}",
                     "shuffled": f"{drawn.mean():.5f}", "shuffled_99_percent": f"{np.percentile(drawn, 99):.5f}",
                     "P2": f"{pair(here):.5f}", "P2_times": f"{pair(by_time):.5f}", "P2_instances": f"{pair(mixture):.5f}",
                     "P2_all_events": f"{pair(everything):.5f}"})
    return rows


def signs(m):
    """How equally the two signs of an exponent occur: 1 for equal frequencies, 0 when every exponent has one sign."""
    both = (m + m[..., MINUS]) ** 2                              # every exponent twice
    return (4 * m * m[..., MINUS]).sum(axis=-1) / np.maximum(both.sum(axis=-1), 1e-300)


def pooled_pair(events, pick=None):
    """P2 of the pool of the instances at each time, for the instances themselves or for the resampled ones."""
    return pair(normal(events.sum(axis=0) if pick is None else np.array([events[p].sum(axis=0) for p in pick])))


def through_time(mass, own, lines, taus, rng):
    """P2 of the pool and inside the instances, what stands behind it, and the mass of one instance at one time against
    its mass at the next time."""
    rows, events = [], mass.sum(axis=2)
    n = events.sum(axis=-1)
    boot = pooled_pair(events, np.random.default_rng(1).integers(0, len(n), (4000, len(n))))
    interval = lambda x: [f"{v:.5f}" for v in np.percentile(x, (2.5, 97.5))]  # noqa: E731
    seen = pooled_pair(events)
    for j, t in enumerate(taus):
        p, lo, hi = ratio_bootstrap(n[:, j] * pair(normal(events[:, j])), n[:, j])
        weighted = lambda x: (n[:, j] @ x[:, j]) / n[:, j].sum()  # noqa: E731, B023
        some = own[:, j].any(axis=-1)
        row = {"time_t0": t, "events": int(n[:, j].sum()),
               "share_of_the_13_largest_instances": f"{np.sort(n[:, j])[-13:].sum() / n[:, j].sum():.3f}",
               "P2_of_the_pool": f"{seen[j]:.5f}", "pool_lo": interval(boot[:, j])[0], "pool_hi": interval(boot[:, j])[1],
               "pool_fall_to_the_last_time": f"{seen[j] - seen[-1]:.5f}", "fall_lo": interval(boot[:, j] - boot[:, -1])[0],
               "fall_hi": interval(boot[:, j] - boot[:, -1])[1],
               "P2_inside_the_instances": f"{p:.5f}", "lo": f"{lo:.5f}", "hi": f"{hi:.5f}",
               "P2_by_the_device": f"{weighted(pair(own)):.5f}", "P2_by_the_device_plain_mean": f"{pair(own[some, j]).mean():.5f}",
               "lines": f"{weighted(np.divide(1, lines, out=np.zeros(lines.shape), where=lines > 0)):.1f}",
               "values": f"{weighted(1 / np.maximum((own ** 2).sum(-1), 1e-300)):.1f}", "signs": f"{weighted(signs(own)):.3f}",
               "signs_of_the_pool": f"{signs(normal(events[:, j].sum(0))):.3f}",
               **{k: "" for k in ("instances", "distance_to_the_next_time", "independent_draws", "draws_99_percent")}}
        if j + 1 < len(taus):
            a, b = events[:, j], events[:, j + 1]
            use = np.nonzero((n[:, j] >= C.SMALLEST) & (n[:, j + 1] >= C.SMALLEST))[0]
            if len(use):
                m = normal(normal(a[use]) + normal(b[use]))
                drawn = np.mean([distance(rng.multinomial(x, y, C.REPLICATES) / x, rng.multinomial(z, y, C.REPLICATES) / z)
                                 for x, y, z in zip(n[use, j], m, n[use, j + 1])], axis=0)
                row.update({"instances": len(use), "distance_to_the_next_time": f"{distance(normal(a[use]), normal(b[use])).mean():.4f}",
                            "independent_draws": f"{drawn.mean():.4f}", "draws_99_percent": f"{np.percentile(drawn, 99):.4f}"})
        rows.append(row)
    return rows


def effect(counts, zero, one, by_k, events, taus):
    """The closed form with the counted numbers of events: with the mass of the instance at this time for all of them, with
    the mass that belongs to each, and with the masses of pools; by time (`closed_form`) and by number of events."""
    k = slice(1, C.LAW_TO + 1)
    n, z = counts[..., k], zero[..., k]
    of_time = np.array([zero_sums(m) for m in normal(events.sum(axis=0))])
    of_instance = np.array([zero_sums(m) for m in normal(events.sum(axis=1))])[:, None]
    by_time, by_count = [], []
    for name, at in [(str(t), slice(j, j + 1)) for j, t in enumerate(taus)] + [("all", slice(None))]:
        add = lambda x: (n * x)[:, at].sum(axis=(1, 2))  # noqa: E731, B023
        a, b, seen = add(one), add(by_k), z[:, at].sum(axis=(1, 2))
        if a.sum() == 0:
            continue
        r, lo, hi = ratio_bootstrap(b, a)
        c, c_lo, c_hi = ratio_bootstrap(seen, a)
        here, there = (n * one)[:, at].sum(-1), (n * by_k)[:, at].sum(-1)
        single = there[here >= C.SMALLEST_HERE] / here[here >= C.SMALLEST_HERE]
        by_time.append({"time_t0": name, "transforms": int(n[:, at].sum()), "zero_sums": int(seen.sum()), "one_mass": f"{a.sum():.1f}",
                        "mass_of_the_count": f"{b.sum():.1f}", "ratio": f"{r:.4f}", "lo": f"{lo:.4f}", "hi": f"{hi:.4f}",
                        "instances_with_5": len(single), "smallest_ratio": f"{single.min():.4f}" if len(single) else "",
                        "largest_ratio": f"{single.max():.4f}" if len(single) else "",
                        "counted_over_one_mass": f"{c:.4f}", "counted_lo": f"{c_lo:.4f}", "counted_hi": f"{c_hi:.4f}",
                        "mass_of_the_pool_at_this_time": f"{(n * of_time)[:, at].sum():.1f}",
                        "mass_of_the_instance_over_all_times": f"{(n * of_instance)[:, at].sum():.1f}"})
    for i in range(C.LAW_TO):
        a, b, seen = (n[..., i] * one[..., i]).sum(1), (n[..., i] * by_k[..., i]).sum(1), z[..., i].sum(1)
        c = ratio_bootstrap(seen, a) if a.sum() >= C.SMALLEST_LAW else None
        by_count.append({"events_of_transform": i + 1, "transforms": int(n[..., i].sum()), "zero_sums": int(seen.sum()),
                         "one_mass": f"{abs(a.sum()):.1f}", "mass_of_the_count": f"{abs(b.sum()):.1f}",
                         **dict(zip(("counted_over_one_mass", "lo", "hi"), (f"{x:.3f}" for x in c) if c else ("",) * 3))})
    return by_time, by_count


def two_events(K, mass, cancel, zero, law, own, exact, decisions_square, taus, log):
    """Transforms with two events: how often two events cancel that come from two different transforms with two events, and
    from any two transforms of the same instance and time, with the counted values alone; beside it what the law gives."""
    n2, z2 = (K == 2).sum(-1).astype(float), zero[..., 2]
    two, every = mass[:, :, 1].astype(float), mass.sum(axis=2).astype(float)
    inside_one = (K * (K - 1)).sum(-1).astype(float)             # ordered pairs of events of one transform
    events = every.sum(-1)
    crossed = lambda m, within: (m * m[..., MINUS]).sum(-1) - 2 * within  # noqa: E731
    pairs_two, pairs_all = 4 * n2 * (n2 - 1), events * (events - 1) - inside_one
    use = (pairs_two > 0) & (pairs_all > 0)
    of_two = np.divide(crossed(two, z2), pairs_two, out=np.zeros(n2.shape), where=use)
    of_all = np.divide(crossed(every, cancel), pairs_all, out=np.zeros(n2.shape), where=use)
    w, rows = np.where(use, n2, 0), []
    for name, at in [(str(t), slice(j, j + 1)) for j, t in enumerate(taus)] + [("all", slice(None))]:
        if w[:, at].sum() == 0:
            continue
        add = lambda x, v=n2: (v * x)[:, at].sum(1)  # noqa: E731, B023
        r = ratio_bootstrap(add(of_two, w), add(of_all, w))
        one, count, different = add(pair(own)), add(pair(law[:, :, 1])), add(exact)
        rows.append({"time_t0": name, "transforms": int(n2[:, at].sum()), "zero_sums": int(z2[:, at].sum()), "one_mass": f"{one.sum():.1f}",
                     "mass_of_the_count": f"{count.sum():.1f}", "over_one_mass": f"{count.sum() / one.sum():.4f}",
                     "two_different_decisions": f"{different.sum():.1f}", "decisions_over_one_mass": f"{different.sum() / one.sum():.4f}",
                     "pairs_of_two_event_transforms": f"{add(of_two, w).sum():.1f}",
                     "pairs_of_all_transforms": f"{add(of_all, w).sum():.1f}",
                     "measured_ratio": f"{r[0]:.4f}", "lo": f"{r[1]:.4f}", "hi": f"{r[2]:.4f}",
                     "decisions": f"{n2[:, at].sum() / (n2 * decisions_square)[:, at].sum():.0f}",
                     "mass_moved": f"{add(distance(law[:, :, 1], own)).sum() / n2[:, at].sum():.4f}"})
    a, b = (taus.index(t) for t in C.GROWTH)
    share, p = normal(n2.T).T, pair(own)
    growth = (share[:, b] * p[:, b]).sum() - (share[:, a] * p[:, a]).sum()
    same = [(share[:, x] * (p[:, b] - p[:, a])).sum() / growth for x in (a, b)]
    log.info(f"two events, {C.GROWTH[0]} to {C.GROWTH[1]} t0: the share of zero sums that the masses of the instances give grows by"
             f" {growth:.5f}; part of the masses of the same instances {min(same):.2f} to {max(same):.2f}, the rest from other instances")
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    if ap.parse_args().smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
        run_dir, stamp = runs.new_run("E6.7", "_smoke")
    else:
        run_dir, stamp = runs.new_run("E6.7")
    log = runs.get_logger("E6.7", stamp)
    source = report.latest("E6.5")
    log.info(f"E6.7 run {stamp}: records of E6.5 run {source.name}")
    with np.load(source / "records" / "instances.npz") as z:
        taus = [int(t) for t in z["tau"][0]]
        K, s0, mass, cancel = (z[n][:C.INSTANCES] for n in ("K", "s0", "mass", "cancel"))
    I, T = mass.shape[:2]
    counts, zero = (np.zeros((I, T, C.LAW_TO + 1)) for _ in range(2))
    for i in range(I):
        for j in range(T):
            low = K[i, j] <= C.LAW_TO
            counts[i, j] = np.bincount(K[i, j][low], minlength=C.LAW_TO + 1)
            zero[i, j] = np.bincount(K[i, j][low & (s0[i, j] == 0)], minlength=C.LAW_TO + 1)
    same = all((mass[:, :, i].sum(-1) == np.where((K >= lo) & (K <= hi), K, 0).sum(-1)).all() for i, (_, lo, hi) in enumerate(C.CLASSES))
    log.info(f"{mass.sum()} events of {K.size} transforms; events of every class equal the numbers of events of its transforms: {same}")
    with ProcessPoolExecutor(2) as ex:
        law, pk, events, exact, lines, squares = (np.array(v) for v in zip(*ex.map(device, [(i, taus) for i in range(I)])))
        own = normal(events)
        one, by_k = (np.array(v) for v in zip(*ex.map(closed_forms, zip(law, own), chunksize=4)))
    rng = np.random.default_rng(C.SEED)
    laws = class_laws(law, pk, events, counts)
    by_time, by_count = effect(counts, zero, one, by_k, events, taus)
    tables = {"inside_an_instance": inside(mass, laws, own, taus, rng), "slope": slope(mass, laws, rng), "pool": in_the_pool(mass, rng),
              "through_time": through_time(mass, own, lines, taus, rng), "closed_form": by_time, "closed_form_by_count": by_count,
              "two_events": two_events(K, mass, cancel.sum(axis=-1), zero, law, own, exact, squares, taus, log)}
    for name, rows in tables.items():
        report.table(run_dir, name, rows, log)
    tested = [r for r in tables["closed_form"] if float(r["one_mass"]) >= C.SMALLEST_LAW]
    gates = {"R0_records": bool(same),
             "G1_pool_is_a_mixture_of_instances": all(
                 float(r["distance_to_the_masses_of_the_instances"]) <= C.G1_SHARE * float(r["distance_to_all_events"])
                 for r in tables["pool"]),
             "G2_closed_form_keeps_its_value": all(abs(float(r["ratio"]) - 1) <= C.G2_TOLERANCE for r in tested)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / n for n in ("E6_7_config.py", "E6_7_value_and_count.py")] + sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files,
                     {"gates": gates, "records": f"results/E6.5/{source.name}/records/instances.npz"})
    log.info("done")


if __name__ == "__main__":
    main()
