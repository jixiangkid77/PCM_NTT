"""E19.2, second part: why s0 misses more than the closed form with few events, in cells of 4 bits with digits of 8.

The closed form of E7 takes the values of the events as independent and equally likely. Here the
events of the early times of the run are taken again from the same seeds, and the misses are set
against two other laws: the closed form with the values as they are counted in the same instance at
the same time, and a law in which every output line is wrong at most once in a digit, with its own
counted chance and value, independently of the other lines. A test gives every line inputs of its
own: its events are moved to other transforms of the batch. The references beside s0 and s128 are
read from the records of the run.

Usage:  python experiments/E19.2/E19_2_early_values.py --run results/E19.2/<run>
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E19_2_config as C  # noqa: E402
from E19_2_each_configuration import N, NAMES, Q, model_of, stratum, uniform_law  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402

CASE = "4-bit cells, 8-bit digits"
REFS = (0, N // 2)
LINES = 6                                      # the first six early times, up to 1.012 t0, with the law of the lines
HALF = (Q - 1) // 2


def law_of_the_values(mass, K):
    """(1/q) sum_u phi(u)^K for the numbers of events K, contributions independent with the shares of `mass`."""
    phi = np.fft.fft(mass / mass.sum())
    k, at = np.unique(K, return_inverse=True)
    return np.array([(phi ** int(n)).real.mean() for n in k])[at]


def number_of(p, top):
    """P(n of the lines with the chances p are wrong), n = 0, ..., top at most."""
    out = np.ones(1)
    for x in p:
        out = np.convolve(out, [1 - x, x])[:top + 1]
    return out[:np.nonzero(out > 1e-18 * out.max())[0].max() + 1]


def law_of_the_lines(lines, K):
    """P(sum = 0 | K) when each line gives its value with its own chance: the number of wrong lines of each value,
    convolved over the values at every frequency u. lines: {value: chances of its lines}."""
    top, u = int(K.max()), np.arange(HALF + 1)
    total = np.zeros((HALF + 1, top + 1), dtype=complex)
    total[:, 0] = 1
    for v, p in lines.items():
        n = number_of(p, top)
        step = np.exp(-2j * np.pi * (u * (v % Q) % Q) / Q)
        new, turn = np.zeros_like(total), np.ones(HALF + 1, dtype=complex)
        for j, w in enumerate(n):
            new[:, j:] += total[:, :top + 1 - j] * (w * turn)[:, None]
            turn = turn * step
        total = new
    zero = (total[0].real + 2 * total[1:].real.sum(axis=0)) / Q
    return (zero / np.maximum(total[0].real, 1e-300))[K]


def events_of(model, D, x):
    """Levels of every decision, one array of outputs by transforms for each digit and slice, with their weights."""
    for d in range(model.Kx):
        xd = (x >> (model.dac_bits * d) & (1 << model.dac_bits) - 1).astype(np.float64)
        for s in range(model.Kw):
            yield d, int(model.weight[s, d]), np.rint(D[s] @ xd).astype(np.int64)


def outcome(e, K, S):
    """Wrong outputs and misses of both references by the number of events."""
    bad, at = (e % Q != 0).any(axis=0), stratum(K, C.K_STRATA)
    sums = (e.sum(axis=0) % Q, (e[::2].sum(axis=0) - e[1::2].sum(axis=0)) % Q)
    return bad, at, np.bincount(at[bad], minlength=S), [np.bincount(at[bad & (z == 0)], minlength=S) for z in sums]


def one_instance(k):
    model, case, S, T, first = model_of(CASE), NAMES.index(CASE), len(C.K_STRATA), len(C.EARLY[CASE]), len(C.TAUS)
    r = {n: np.zeros((T, S), dtype=np.int64) for n in ("wrong", "missed_0", "missed_1", "own_wrong", "own_missed_0", "own_missed_1")}
    r.update({n: np.zeros((T, S)) for n in ("values_0", "values_1", "lines_0")}, values=np.zeros((T, Q), dtype=np.int64),
             **{n: np.zeros(T, dtype=np.int64) for n in ("lines", "both_signs", "high_digit")})
    nu, B = model.instance(C.FIRST_SEED + k), C.EARLY_BATCH
    for j, tau in enumerate(C.EARLY[CASE]):
        D, rng = model.residuals(nu, float(tau)), np.random.default_rng([C.INPUT_SEED, case, k, first + j])
        x = np.concatenate([rng.integers(0, Q, (N, min(C.CHUNK, B - b))) for b in range(0, B, C.CHUNK)], axis=1)
        move = np.random.default_rng([C.INPUT_SEED, case, k, first + j, 1])
        K, e = np.zeros(B, dtype=np.int64), np.zeros((N, B), dtype=np.int64)
        own_K, own_e, mass, lines = K.copy(), e.copy(), np.zeros((2, Q), dtype=np.int64), {}
        for d, weight, level in events_of(model, D, x):
            v = level * weight
            K += (level != 0).sum(axis=0)
            e += v
            for side in range(2):
                part = v[side::2]
                mass[side] += np.bincount(part[part != 0] % Q, minlength=Q)
            r["high_digit"][j] += (level != 0).sum() * (d > 0)
            r["lines"][j] += (level != 0).any(axis=1).sum()
            r["both_signs"][j] += ((level > 0).any(axis=1) & (level < 0).any(axis=1)).sum()
            if j < LINES:
                for n in np.unique(level[level != 0]):
                    c = (level == n).sum(axis=1)
                    lines.setdefault(int(n) * weight % Q, []).extend(c[c > 0] / B)
                at = (np.arange(B) + move.integers(0, B, (N, 1))) % B             # every line on transforms of its own
                v = np.take_along_axis(v, at, axis=1)
                own_K += (v != 0).sum(axis=0)
                own_e += v
        r["values"][j] = mass.sum(axis=0)
        bad, at, r["wrong"][j], (r["missed_0"][j], r["missed_1"][j]) = outcome(e, K, S)
        if not bad.any():
            continue
        for i, m in enumerate((r["values"][j], mass[0] + mass[1][-np.arange(Q) % Q])):
            r[f"values_{i}"][j] = np.bincount(at[bad], law_of_the_values(m, K[bad]), minlength=S)
        if j < LINES:
            r["lines_0"][j] = np.bincount(at[bad], law_of_the_lines(lines, K[bad]), minlength=S)
            _, _, r["own_wrong"][j], (r["own_missed_0"][j], r["own_missed_1"][j]) = outcome(own_e, own_K, S)
    return r


def rates(r, names, log, run_dir, full):
    """Misses by the number of events: all early times, and the times with the law of the lines."""
    fmt, f3 = lambda p: [f"{v * Q:.3f}" for v in p], lambda p: [f"{v:.4f}" for v in p]  # noqa: E731
    rows, short = [], []
    for a, name in names:
        n = r["wrong"][:, :, a].sum(axis=1)
        if not n.sum():
            continue
        row = {"K": name, "wrong_outputs": int(n.sum()), "uniform_law_at_first_K_times_q": f"{uniform_law(CASE, C.K_STRATA[a][0]):.3f}"}
        for i, ref in enumerate(REFS):
            c, w = r[f"missed_{i}"][:, :, a].sum(axis=1), r[f"values_{i}"][:, :, a].sum(axis=1)
            p, x = fmt(ratio_bootstrap(c, n)), fmt(exact_interval(int(c.sum()), int(n.sum())))
            row.update({f"missed_by_s{ref}": int(c.sum()), f"s{ref}_times_q": p[0], f"lo_s{ref}": p[1], f"hi_s{ref}": p[2],
                        f"exact_lo_s{ref}": x[0], f"exact_hi_s{ref}": x[1],
                        f"law_of_the_values_s{ref}_times_q": f"{w.sum() / n.sum() * Q:.3f}"})
        for what, which in (("odd", np.arange(1, N, 2)), ("other", np.delete(np.arange(N), REFS))):
            p = fmt(ratio_bootstrap(full["missed"][:, :, a][..., which].sum(axis=(1, 2)), n * len(which)))
            row.update({f"{what}_references_times_q": p[0], f"lo_{what}": p[1], f"hi_{what}": p[2]})
        rows.append(row)
        n, c, w, lines = (r[k][:, :LINES, a].sum(axis=1) for k in ("wrong", "missed_0", "values_0", "lines_0"))
        m, own = r["own_wrong"][:, :LINES, a].sum(axis=1), r["own_missed_0"][:, :LINES, a].sum(axis=1)
        if c.sum() == 0:
            continue
        row = {"K": name, "wrong_outputs": int(n.sum()), "missed_by_s0": int(c.sum()), "s0_times_q": fmt([c.sum() / n.sum()])[0]}
        for what, x in (("values", w), ("lines", lines)):
            p = f3(ratio_bootstrap(c, x))
            row.update({f"law_of_the_{what}_times_q": fmt([x.sum() / n.sum()])[0], f"count_over_law_of_the_{what}": p[0],
                        f"lo_{what}": p[1], f"hi_{what}": p[2]})
        rng = np.random.default_rng([C.INPUT_SEED, a])
        pick = rng.integers(0, len(n), (4000, len(n)))
        draws = own[pick].sum(1) / m[pick].sum(1) / (c[pick].sum(1) / n[pick].sum(1))
        row.update({"wrong_outputs_own_inputs": int(m.sum()), "missed_by_s0_own_inputs": int(own.sum()),
                    "s0_times_q_own_inputs": fmt([own.sum() / m.sum()])[0],
                    "own_over_common_inputs": f"{own.sum() / m.sum() / (c.sum() / n.sum()):.4f}",
                    "lo_own": f"{np.quantile(draws, 0.025):.4f}", "hi_own": f"{np.quantile(draws, 0.975):.4f}"})
        short.append(row)
    report.table(run_dir, "early_by_K", rows, log)
    report.table(run_dir, "early_laws", short, log)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    run_dir = Path(ap.parse_args().run).resolve()
    log = runs.get_logger("E19.2", run_dir.name + "_early_values")
    log.info(f"E19.2 values of the events at the early times, run {run_dir.name}")
    model, case, times, first = model_of(CASE), NAMES.index(CASE), C.EARLY[CASE], len(C.TAUS)
    with ProcessPoolExecutor(2) as ex:
        got = list(ex.map(one_instance, range(C.INSTANCES)))
    r = {n: np.array([g[n] for g in got]) for n in got[0]}
    rec = np.load(run_dir / "records" / "counts.npz")
    full = {n: rec[f"case_{case}_{n}"][:, first:] for n in ("wrong", "missed", "events")}
    same = np.array_equal(full["wrong"], r["wrong"]) and np.array_equal(full["events"], r["values"].sum(axis=2))
    same = bool(same and all(np.array_equal(full["missed"][..., ref], r[f"missed_{i}"]) for i, ref in enumerate(REFS)))
    log.info(f"R0 events, wrong outputs and misses of both references equal the records of the run: {same}")

    A, rows = alphabet(model.cell_bits, model.dac_bits, Q), []
    for j, tau in enumerate(times):
        m = r["values"][:, j].sum(axis=0)
        row = {"time_t0": tau, "events": int(m.sum())}
        for p in sorted({model.cell_bits * s + model.dac_bits * d for s in range(model.Kw) for d in range(model.Kx)}):
            row[f"share_2^{p}"] = f"{m[[2 ** p % Q, -2 ** p % Q]].sum() / m.sum():.4f}"
        row.update({"share_outside": f"{1 - m[A].sum() / m.sum():.4f}",
                    "share_in_the_high_digit": f"{r['high_digit'][:, j].sum() / m.sum():.4f}",
                    "lines_with_events": f"{r['lines'][:, j].mean():.1f}", "lines_with_both_signs": f"{r['both_signs'][:, j].mean():.1f}"})
        rows.append(row)
    report.table(run_dir, "early_values", rows, log)
    names = [(a, str(lo) if lo == hi else f"{lo}-{hi}" if hi < 10 ** 9 else f"{lo} and more") for a, (lo, hi) in enumerate(C.K_STRATA)]
    rates(r, names, log, run_dir, full)
    files = [HERE / f for f in ("E19_2_config.py", "E19_2_each_configuration.py", "E19_2_early_values.py")]
    files += [HERE.parent / "E19.1" / "E19_1_outside_the_alphabet.py", *sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))]
    (run_dir / "config_early_values.json").write_text(runs.json.dumps(
        {"config": {"case": CASE, "times": times, "references": REFS, "times_with_the_law_of_the_lines": times[:LINES]},
         "files": {runs.rel(f): runs.sha256(f) for f in files}, "gates": {"R0_same_as_the_records": same}}, indent=2) + "\n",
        encoding="utf-8")
    np.savez_compressed(run_dir / "records" / "early_values.npz", **r)
    log.info("done")


if __name__ == "__main__":
    main()
