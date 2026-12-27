"""The two codes of E30 and the plain array again, on the same instances and inputs, with every verdict of the circuits
counted: rule 5 as in E30, and rule 7 of E27.2, which the circuits here have."""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ("E30", "E25")]
import E30_1_config as C  # noqa: E402
import E30_codes_and_checks as E  # noqa: E402
import E30_config as EC  # noqa: E402
from E25_measured_devices import TIMES, calibration, deviations  # noqa: E402
from pcm_ntt.decoders import CLEAN, CORRECTED, REJECTED  # noqa: E402
from pcm_ntt.half_turn import without_half_turn  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import ntt_matrix, stage_matrix  # noqa: E402

OUTCOME = E.OUTCOME                                             # right, repaired, flagged, wrong
# every verdict that has an energy of its own, three references first
KINDS3 = ("accepted", "one repaired", "rejected")
KINDS = ("accepted", "one repaired", "two repaired", "a pair half a turn apart rejected", "rejected",
         "one place repaired", "one place rejected", "two places repaired", "two places rejected", "more than two flags")
SCHEMES = ("three references", "four references, rule 5", "four references, rule 7") + tuple(
    f"{f}, {t}" for f in C.FAMILIES for t in ("alone", "then rule 5, places solved", "then rule 7, places solved"))


def codes():
    return {part: {f: E.codes_of(p["bits"])[0][f] for f in C.FAMILIES} for part, p in C.PARTS.items()}


def matrix(part):
    n = C.PARTS[part]["rows"]
    return ntt_matrix(n, C.Q, C.OMEGA) if n == C.N else stage_matrix(n, C.Q, C.OMEGA, C.N)


def decide(refs, S, flags, first, second):
    """The decision of rtl/E30.1/checker_code4.v on syndromes S (4 by B): verdict, places, values.

    flags: 0, 1, 2 or 3 (more than two) outputs with a flag, at first and second.
    """
    q, z, B = refs.q, refs.root, S.shape[1]
    five = refs.dec.decide(S, "peterson", None, refs.inA)
    v, where, value = without_half_turn(S, *five)
    v = np.where(flags > 0, REJECTED, v)
    where, value = np.where(flags > 0, -1, where), np.where(flags > 0, 0, value)
    s = S.astype(np.int64)
    zi, zj = z[first], z[second]
    one = (flags == 1) & np.logical_and.reduce([(s[r] * zi - s[r + 1]) % q == 0 for r in range(3)])
    total, product = (zi + zj) % q, zi * zj % q
    two = (flags == 2) & np.logical_and.reduce([(total * s[r + 1] - product * s[r] - s[r + 2]) % q == 0 for r in range(2)])
    a = (s[1] - zj * s[0]) % q * refs.inverse[(zi - zj) % q] % q
    v = np.where(one | two, CORRECTED, v)
    where[0], value[0] = np.where(one | two, first, where[0]), np.where(one, s[0], np.where(two, a, value[0]))
    where[1], value[1] = np.where(two, second, where[1]), np.where(two, (s[0] - a) % q, value[1])
    assert v.shape == (B,)
    return v, where, value


def outcome_of(e, found, had, q):
    """Right, repaired, flagged or wrong; had: products in which the code in front has repaired something."""
    v, where, value = found
    left, c = e.copy(), np.nonzero(v == CORRECTED)[0]
    for t in range(2):
        m = c[where[t, c] >= 0]
        left[where[t, m], m] = (left[where[t, m], m] - value[t, m]) % q
    return np.select([v == REJECTED, left.any(axis=0), had | (v == CORRECTED)], [2, 3, 1], 0)


def kind_of(found, flags, S):
    """The place of every verdict in KINDS."""
    v, where, _ = found
    half = (v == REJECTED) & (flags == 0) & (S[1] == 0) & (S[3] == 0)
    one, two, good = flags == 1, flags == 2, v == CORRECTED
    return np.select([flags == 3, two & good, two, one & good, one, half, v == REJECTED, good & (where[1] >= 0), good],
                     [9, 7, 8, 5, 6, 3, 4, 2, 1], 0)


def places(flagged):
    """Flags (0 to 3), and the first and second place, of every product (outputs by products)."""
    count = flagged.sum(axis=0)
    first = flagged.argmax(axis=0)
    second = np.where(count > 1, len(flagged) - 1 - flagged[::-1].argmax(axis=0), first)
    return np.minimum(count, 3), first, second


def batch(M, models, devs, x, refs, mine):
    """Every scheme on one batch: outcomes, verdicts, and what the circuits have to decide."""
    n, B = x.shape
    model, q = models["plain"], C.Q
    e = model.output_error(model.run(devs["plain"], x), B)
    S, none, nothing = refs.dec.syndromes(e, 4), np.zeros(B, dtype=np.int64), np.zeros(B, dtype=bool)
    v, i, a = refs.chk.decide(S[:3], "all")
    three = v, np.stack([i, np.full_like(i, -1)]), np.stack([a, np.zeros_like(a)])
    five = refs.dec.decide(S, "peterson", None, refs.inA)
    seven = decide(refs, S, none, none, none)
    out = [outcome_of(e, f, nothing, q) for f in (three, five, seven)]
    kinds3 = np.bincount(np.select([v == CLEAN, v == CORRECTED], [0, 1], 2), minlength=3)
    kinds, cases = [np.bincount(kind_of(seven, none, S), minlength=len(KINDS))], []
    for family in C.FAMILIES:
        code = mine[family]
        ev = models[family].run(devs[family], x)
        words = E.words(code.cell_bits, ev, n, B, code.digits)
        y, flagged = code.decode(words)
        left, flagged = (y << np.arange(code.digits)).sum(axis=2) % q, flagged.any(axis=2)
        had = words.any(axis=(0, 2))
        alone, _, solved = E.after_code(refs, left, flagged, had)[0]
        flags, first, second = places(flagged)
        S = refs.dec.syndromes(left, 4)
        found = decide(refs, S, flags, first, second)
        # a product that is accepted after a repair counts as repaired, as in E30
        out += [alone, solved, outcome_of(left, found, had, q)]
        k = kind_of(found, flags, S)
        kinds.append(np.bincount(k, minlength=len(KINDS)))
        cases.append((S, flags, first, second, k))
    return np.array([np.bincount(o, minlength=4) for o in out]), kinds3, np.array(kinds), cases


def sample(cases, rng, each=8):
    """A few products of every kind of verdict: syndromes, flags and places."""
    keep = []
    for S, flags, first, second, k in cases:
        at = np.concatenate([rng.permutation(np.nonzero(k == j)[0])[:each] for j in range(len(KINDS))])
        keep.append(np.concatenate([S[:, at], [flags[at], first[at], second[at]]]))
    return keep


def one_instance(job):
    """Part A: (A, k, out). Part B: (B, device, calibration, k, out). The seeds are those of E30."""
    part, *case, k, out = job
    name = f"{part}_{k:03d}" if part == "A" else f"{part}_{case[0]}_{case[1]}_{k:03d}"
    path = Path(out) / f"{name}.npz"
    if path.exists():
        return
    M, bits, mine = matrix(part), C.PARTS[part]["bits"], codes()[part]
    models = {"plain": TraceModel(M, C.Q, bits, 1), **{f: E.CodedModel(M, code) for f, code in mine.items()}}
    refs = E.References(len(M), C.Q, bits)
    if part == "A":
        nus = {f: m.instance(EC.A_SEED + k) for f, m in models.items()}
        times, size, tag = EC.A_TAUS, EC.A_BATCH, [k]
        devs = lambda j: {f: m.residuals(nus[f], float(times[j])) for f, m in models.items()}  # noqa: E731
    else:
        d, c = EC.B_DEVICES.index(case[0]), case[1]
        times, size, tag = TIMES, EC.B_BATCH, [EC.B_SEED, d, c, k]
        cal = calibration(case[0], bits)
        built = {f: deviations(m, case[0], bits, cal, np.random.default_rng(tag + [0]), EC.B_CALIBRATIONS[c],
                               np.random.default_rng(tag + [0, 7])) for f, m in models.items()}
        devs = lambda j: {f: built[f][j] for f in models}  # noqa: E731
    rec = {"outcome": [], "kinds3": [], "kinds": []}
    keep, rng = [[] for _ in C.FAMILIES], np.random.default_rng([C.SEED, *tag, 9])
    for j in range(len(times)):
        x = np.random.default_rng([EC.INPUT_SEED, *tag, j]).integers(0, C.Q, (len(M), size))
        o, k3, ks, cases = batch(M, models, devs(j), x, refs, mine)
        for key, v in zip(rec, (o, k3, ks)):
            rec[key].append(v)
        for i, v in enumerate(sample(cases, rng)):
            keep[i].append(v)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **{key: np.array(v) for key, v in rec.items()},
                        **{f"cases_{i}": np.concatenate(v, axis=1) for i, v in enumerate(keep)})
    tmp.rename(path)


def jobs(part_dir):
    a, b = C.A_INSTANCES or EC.A_INSTANCES, C.B_INSTANCES or EC.B_INSTANCES
    return [("A", k, str(part_dir)) for k in range(a)] + [
        ("B", d, c, k, str(part_dir)) for d in EC.B_DEVICES for c in range(len(EC.B_CALIBRATIONS)) for k in range(b)]


def cases():
    """Every case of the tables: part, device, calibration, time, stem of its files, place of the time."""
    out = [("A", "drift model of E1", "", f"{t}", "A", j) for j, t in enumerate(EC.A_TAUS)]
    labels = list(E.D.TIMES_S)
    return out + [("B", d, how, t, f"B_{d}_{c}", j) for d in EC.B_DEVICES for c, how in enumerate(EC.B_CALIBRATIONS)
                  for j, t in enumerate(labels)]


def tables(part_dir):
    """outcomes and verdicts of every case and scheme."""
    read, outcomes, verdicts = {}, [], []
    for part, device, how, t, stem, j in cases():
        if stem not in read:
            z = [np.load(f) for f in sorted(part_dir.glob(f"{stem}_[0-9][0-9][0-9].npz"))]
            read[stem] = {key: sum(y[key] for y in z) for key in ("outcome", "kinds3", "kinds")}
        r, head = read[stem], {"part": part, "device": device, "calibration": how, "time": t}
        size = int(r["outcome"][j][0].sum())
        for s, o in zip(SCHEMES, r["outcome"][j]):
            outcomes.append({**head, "scheme": s, "products": size, **{k: int(v) for k, v in zip(OUTCOME, o)},
                             "delivered_right_share": f"{(o[0] + o[1]) / size:.5f}", "wrong_share": f"{o[3] / size:.3e}"})
        verdicts.append({**head, "scheme": SCHEMES[0], "products": size, **{k: "" for k in KINDS},
                         **{k: int(v) for k, v in zip(KINDS3, r["kinds3"][j])}})
        for s, o in zip((SCHEMES[2], *(f"{f}, then rule 7, places solved" for f in C.FAMILIES)), r["kinds"][j]):
            verdicts.append({**head, "scheme": s, "products": size, **{k: int(v) for k, v in zip(KINDS, o)}})
    return outcomes, verdicts
