"""E30: what a check across the outputs and an arithmetic code on every output do with the same devices.

Two families of schemes protect a product on a bit-sliced array. One adds nothing to the array and
compares sums of all outputs with sums of the inputs: the references of this package, with the
all-one checksum as the classical case. The other codes every output alone: it stores the matrix
times a constant A, so that every output is a multiple of A and the residue names the wrong
decision, or keeps the residues of the matrix in slices of their own. That takes more slices, so
more conversions. I run both on the same drift model or the same fitted devices with the same
inputs, together with a second computation, and count what each delivers: right products, flagged
ones, and wrong ones that pass; then the two together, where the references also solve for the
outputs that a code flags.

Usage:  python experiments/E30/E30_codes_and_checks.py [--smoke] [--resume RUN]
"""
import argparse
import csv
import itertools
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E25")]
import E25_config as D  # noqa: E402
import E30_config as C  # noqa: E402
from E25_measured_devices import TIMES, calibration, deviations  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.checker import Checker  # noqa: E402
from pcm_ntt.crossbar import required_adc_bits, slice_matrix  # noqa: E402
from pcm_ntt.decoders import CLEAN, CORRECTED, REJECTED, Decoders  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import bit_len, find_nth_root_of_unity, ntt_matrix, stage_matrix  # noqa: E402

OMEGA = find_nth_root_of_unity(C.N, C.Q)
RIGHT, REPAIRED, FLAGGED, WRONG = range(4)
OUTCOME = ("right", "repaired", "flagged", "wrong")
CHECKS = ("no check", "all-one checksum", "two references, detection only", "three references", "four references")
TWICE = (f"run twice, inputs times {C.FACTOR}", "a second copy of the array")
THREE, FOUR = CHECKS[3:]
RESIDUE = tuple(f"residue slices mod {m}" for m in C.RESIDUES)
CODED = tuple(f"{family}, {which}" for family in C.FAMILIES for which in C.CONSTANTS)
ALONE = RESIDUE + CODED                                                   # every scheme that looks at one output alone
BEHIND = ("then four references", "then four references that solve flagged outputs")
SCHEMES = CHECKS + TWICE + ALONE + tuple(f"{c}, {b}" for c in ALONE for b in BEHIND)
WINDOWS = {THREE: "checker3", FOUR: "checker4"}
ASKED = (THREE, FOUR) + tuple(f"{c}, {b}" for c in ALONE for b in BEHIND)  # every scheme with a verdict of references
VERDICTS = ("no error", "one wrong coefficient", "two wrong coefficients, values in A",
            "three wrong coefficients, values in A")                      # E26.1: accepted, one repair, two, rejected


# ------------------------------------------------------------------ codes
class Code:
    """A matrix M mod q stored as A B M in slices, and the decoder of its outputs.

    An output is Y = A B y + E with E the sum of level x 2^(cell_bits s + d) over its wrong decisions,
    as integers. The residue of Y mod A is that of E; if it is the residue of one decision that is
    wrong by one level, this value is subtracted. With B the quotient must then be a multiple of B.
    `by_digit`: the same on the sum of every input digit d alone, where the values are 2^(cell_bits s).
    `pairs`: the table also holds the sums of two decisions of one slice that are wrong with one sign.
    `detect`: no table, every residue other than 0 is flagged.
    """

    def __init__(self, q, cell_bits, A, B, by_digit, pairs, detect):
        self.q, self.B, self.cell_bits = q, B, cell_bits
        self.by_digit, self.pairs, self.detect = by_digit, pairs, detect
        self.digits = bit_len(q)                                          # 1-bit input digits
        if A is None:
            A = next(a for a in range(3, 1 << 14, 2) if valid_constant(self, a, B))
        self.A, self.slices = A, slices_for(A * B, q, cell_bits)
        self.table, self.known = np.zeros(A, dtype=np.int64), np.zeros(A, dtype=bool)
        self.known[0] = True
        if not detect:
            v = self.patterns(A, B)
            assert len(np.unique(v % A)) == len(v) and (v % A).all()      # every pattern has a residue of its own
            self.table[v % A], self.known[v % A] = v, True

    def patterns(self, A, B):
        """What the table names: one decision wrong by one level, and the pairs of a slice."""
        S, c = slices_for(A * B, self.q, self.cell_bits), self.cell_bits
        v = {1 << (c * s + (0 if self.by_digit else d)) for s in range(S) for d in range(self.digits)}
        if self.pairs:
            v |= {(1 << (c * s)) * ((1 << a) + (1 << b)) for s in range(S)
                  for a, b in itertools.combinations(range(self.digits), 2)}
        return np.array([sign * x for x in sorted(v) for sign in (1, -1)], dtype=np.int64)

    def decode(self, E):
        """E: errors of the words. Returns the error left in y (an integer) and the words that are flagged."""
        r = E % self.A
        fixed = E - self.table[r]
        flagged = ~self.known[r]
        y = np.where(flagged, 0, fixed) // self.A
        flagged |= y % self.B != 0
        return np.where(flagged, 0, y) // self.B, flagged


def slices_for(factor, q, cell_bits):
    """Slices of factor x m for every m < q."""
    return -(-bit_len(factor * (q - 1)) // cell_bits)


def valid_constant(like, A, B):
    """Whether A names every pattern of the table of a code of this kind with the factor B."""
    r = like.patterns(A, B) % A
    return (B == 1 or A % B > 0) and bool(r.all()) and (like.detect or len(np.unique(r)) == len(r))


@lru_cache(maxsize=None)
def pairs_of(slices, digits, cell_bits, by_digit):
    """Every pair of different decisions of one output, each wrong by one level with either sign.

    Returns the words (pair by word), and whether both are of one slice with one sign.
    """
    s, d = (v.ravel() for v in np.meshgrid(np.arange(slices), np.arange(digits), indexing="ij"))
    i, j = np.triu_indices(slices * digits, 1)
    i, j = np.tile(i, 4), np.tile(j, 4)
    a, b = (np.repeat(v, len(i) // 4) for v in ([1, 1, -1, -1], [1, -1, 1, -1]))
    E = np.zeros((len(i), digits if by_digit else 1), dtype=np.int64)
    k = np.arange(len(i))
    for sign, t in ((a, i), (b, j)):
        np.add.at(E, (k, d[t] if by_digit else 0), sign << (cell_bits * s[t] + (0 if by_digit else d[t])))
    return E, (s[i] == s[j]) & (a == b)


def pair_outcomes(code):
    """What the code makes of these pairs: 0 repaired (or no error is left), 1 flagged, 2 left wrong."""
    E, same = pairs_of(code.slices, code.digits, code.cell_bits, code.by_digit)
    y, flagged = code.decode(E)
    left = (y << np.arange(E.shape[1])).sum(axis=1) % code.q != 0
    return np.where(flagged.any(axis=1), 1, np.where(left, 2, 0)), same


@lru_cache(maxsize=None)
def codes_of(cell_bits):
    """Both constants of every family, and how the best one was found."""
    out, search = {}, []
    for family, (factors, by_digit, pairs, detect) in C.FAMILIES.items():
        small = Code(C.Q, cell_bits, None, factors[0], by_digit, pairs, detect)
        slices, found = small.slices, {}
        for B in factors:
            for A in range(3, (1 << (cell_bits * slices)) // (B * (C.Q - 1)) + 1, 2):
                if slices_for(A * B, C.Q, cell_bits) == slices and valid_constant(small, A, B):
                    code = Code(C.Q, cell_bits, A, B, by_digit, pairs, detect)
                    o, same = pair_outcomes(code)
                    # one slice and one sign first, the most frequent pairs of an output, then the others
                    found[A, B] = (float((o[same] == 2).mean()), float((o[~same] == 2).mean()), A * B)
        best = min(found, key=found.get)
        out[f"{family}, smallest A"] = small
        out[f"{family}, best A"] = Code(C.Q, cell_bits, *best, by_digit, pairs, detect)
        first = found[small.A, small.B]
        search.append({"cell_bits": cell_bits, "family": family, "slices": slices, "constants": len(found),
                       "smallest_A": small.A, "B": small.B, "one_slice_left_wrong": f"{first[0]:.4f}",
                       "others_left_wrong": f"{first[1]:.4f}", "best_A": best[0], "best_B": best[1],
                       "best_one_slice_left_wrong": f"{found[best][0]:.4f}",
                       "best_others_left_wrong": f"{found[best][1]:.4f}"})
    return out, search


class CodedModel(TraceModel):
    """The trace model of a matrix whose entries are stored times A B."""

    def __init__(self, M, code):
        super().__init__(M, code.q, code.cell_bits, 1)
        stored = M * (code.A * code.B)
        self.slices, self.Kw = slice_matrix(stored, code.cell_bits, code.A * code.B * (code.q - 1))
        assert self.Kw == code.slices and self.Kx == code.digits
        assert np.array_equal(sum(w << (code.cell_bits * s) for s, w in enumerate(self.slices)), stored)
        self.adc_bits = required_adc_bits(self.N, code.cell_bits, 1)


class PlainModel(TraceModel):
    """The plain array, followed by slices that hold the residues of its entries mod each m."""

    def __init__(self, M, q, cell_bits):
        super().__init__(M, q, cell_bits, 1)
        self.plain, self.residue = self.Kw, {}
        for m in C.RESIDUES:
            extra, count = slice_matrix(M % m, cell_bits, m - 1)
            self.residue[m] = range(self.Kw, self.Kw + count)
            self.slices, self.Kw = list(self.slices) + list(extra), self.Kw + count

    def split(self, ev):
        """The events of the plain slices, and for every m those of its residue slices, with their place among them."""
        s = ev[2]
        return tuple(v[s < self.plain] for v in ev), {
            m: tuple(v[(s >= r.start) & (s < r.stop)] - (r.start if k == 2 else 0) for k, v in enumerate(ev))
            for m, r in self.residue.items()}


def words(cell_bits, ev, n, B, digits=1):
    """Integer errors of the outputs (n x B x 1), or of the outputs of every digit (n x B x digits)."""
    col, row, s, d, level = ev
    E = np.zeros((n, B, digits), dtype=np.int64)
    np.add.at(E, (row, col, d if digits > 1 else 0), level << (cell_bits * s + (0 if digits > 1 else d)))
    return E


# ------------------------------------------------------------------ checks across the outputs
class References:
    """The references of E21.1 and E27 for a matrix of n points."""

    def __init__(self, n, q, cell_bits):
        w = pow(OMEGA, C.N // n, q)
        self.q, self.chk, self.dec = q, Checker(n, q, w), Decoders(n, q, w)
        self.root = self.chk.root                                         # w^(-i)
        self.inverse = np.array([0] + [pow(v, q - 2, q) for v in range(1, q)], dtype=np.int64)
        self.inA = np.zeros(q, dtype=bool)
        self.inA[alphabet(cell_bits, 1, q)] = True

    def outcome(self, scheme, e):
        """Outcome of every column of errors e; `self.verdict`: clean, one repair, two repairs, rejected."""
        q, wrong = self.q, e.any(axis=0)
        none = np.full((2, e.shape[1]), -1), np.zeros((2, e.shape[1]), dtype=np.int64)
        s = self.chk.syndromes(e)
        if scheme == "no check":
            verdict, where, value = np.full(e.shape[1], CLEAN), *none
        elif scheme == "all-one checksum":
            verdict, where, value = np.where(s[0] == 0, CLEAN, REJECTED), *none
        elif scheme == "two references, detection only":
            verdict, where, value = np.where((s[0] == 0) & (s[1] == 0), CLEAN, REJECTED), *none
        elif scheme == THREE:                                             # rule `all`
            verdict, i, v = self.chk.decide(s, "all")
            where, value = np.stack([i, np.full_like(i, -1)]), np.stack([v, np.zeros_like(v)])
        else:                                                             # rule 5
            verdict, where, value = self.dec.decide(self.dec.syndromes(e, 4), "peterson", None, self.inA)
        left = e.copy()
        c = np.nonzero(verdict == CORRECTED)[0]
        for t in range(2):
            m = c[where[t, c] >= 0]
            left[where[t, m], m] = (left[where[t, m], m] - value[t, m]) % q
        bad = left.any(axis=0)
        self.verdict = np.select([verdict == REJECTED, verdict == CORRECTED], [3, 1 + (where[1] >= 0)], 0)
        assert not (verdict[~wrong] != CLEAN).any()                       # nothing to find, nothing reported
        return np.select([verdict == REJECTED, bad, wrong], [FLAGGED, WRONG, REPAIRED], RIGHT)

    def solve(self, e, flagged):
        """Products with one or two flagged outputs: these are unknowns at known places.

        They follow from s0 (and s1), and the product is accepted if the other syndromes then vanish.
        Up to four wrong outputs, the flagged ones included, a wrong product is never accepted.
        """
        q, s = self.q, self.dec.syndromes(e, 4)
        i = flagged.argmax(axis=0)
        two = flagged.sum(axis=0) == 2
        j = np.where(two, len(e) - 1 - flagged[::-1].argmax(axis=0), 0)
        a, b = self.root[i], self.root[j]
        # one unknown: v = s0.  two: u + v = s0, u a + v b = s1
        v = np.where(two, (s[1] - s[0] * a) % q * self.inverse[(b - a) % q] % q, 0)
        u = (s[0] - v) % q
        rest, pa, pb = np.zeros(e.shape[1], dtype=bool), u, v
        for r in range(4):
            rest |= (s[r] - pa - pb) % q != 0
            pa, pb = pa * a % q, pb * b % q
        left, k = e.copy(), np.arange(e.shape[1])
        left[i, k] = (left[i, k] - u) % q
        left[j[two], k[two]] = (left[j[two], k[two]] - v[two]) % q
        return np.select([rest, left.any(axis=0)], [FLAGGED, WRONG], REPAIRED)


def after_code(refs, e, flagged, had):
    """Outcome of a code alone, with four references on what it delivers, and with four that solve flagged outputs;
    and the verdicts of both. A product that stays flagged costs the sums alone, like one without an error, and
    solving for flagged outputs counts as a repair of two."""
    any_flag, count = flagged.any(axis=0), flagged.sum(axis=0)
    alone = np.select([any_flag, e.any(axis=0), had], [FLAGGED, WRONG, REPAIRED], RIGHT)
    both = refs.outcome(FOUR, e)
    both = np.select([any_flag, (both == RIGHT) & had], [FLAGGED, REPAIRED], both)
    verdict = np.where(any_flag, 0, refs.verdict)
    solved, few = both.copy(), np.nonzero(any_flag & (count <= C.SOLVE))[0]
    if len(few):
        solved[few] = refs.solve(e[:, few], flagged[:, few])
    return (alone, both, solved), (verdict, np.where(any_flag & (count <= C.SOLVE), 2, verdict))


# ------------------------------------------------------------------ simulation
def products(M, arrays, x, second, refs, codes):
    """Outcomes of every scheme on one batch. arrays: name -> (model, deviations); second: those of a copy."""
    n, B = x.shape
    model, dev = arrays["plain"]
    ev, residue = model.split(model.run(dev, x))
    e = model.output_error(ev, B)
    out, wrong, asked = {}, e.any(axis=0), {}
    for s in CHECKS:
        out[s] = refs.outcome(s, e)
        asked[s] = refs.verdict
    base = PlainRun(model)                                                # the plain slices alone
    again = base.error(dev, x * C.FACTOR % C.Q)                           # y' = FACTOR x y
    other = base.error(second, x)
    for name, differ in ((TWICE[0], ((again - C.FACTOR * e) % C.Q).any(axis=0)),
                         (TWICE[1], ((other - e) % C.Q).any(axis=0))):
        out[name] = np.select([differ, wrong], [FLAGGED, WRONG], RIGHT)
    events, first, kept = {"plain": len(ev[0])}, {"plain": int((ev[1] == 0).sum())}, {}

    def note(name, left, flagged, had, mine):
        (out[name], *rest), verdicts = after_code(refs, left, flagged, had)
        out.update({f"{name}, {b}": o for b, o in zip(BEHIND, rest)})
        asked.update({f"{name}, {b}": o for b, o in zip(BEHIND, verdicts)})
        kept[name] = kinds(mine, np.where(flagged, 0, left), n, B)
    E = words(model.cell_bits, ev, n, B)[:, :, 0]
    for m, name in zip(C.RESIDUES, RESIDUE):
        flagged = (E - words(model.cell_bits, residue[m], n, B)[:, :, 0]) % m != 0
        events[name], first[name] = len(ev[0]) + len(residue[m][0]), first["plain"] + int((residue[m][1] == 0).sum())
        note(name, e, flagged, np.zeros(B, dtype=bool), ev)
    done = {}
    for name, code in codes.items():
        key = (code.A, code.B, code.by_digit, code.pairs, code.detect)
        if key in done:                                                   # the best constant can be the smallest
            twin = done[key]
            out.update({name + t: out[twin + t] for t in ("", *(f", {b}" for b in BEHIND))})
            asked.update({f"{name}, {b}": asked[f"{twin}, {b}"] for b in BEHIND})
            events[name], first[name], kept[name] = events[twin], first[twin], kept[twin]
            continue
        done[key] = name
        m, d = arrays[name]
        ev = m.run(d, x)
        events[name], first[name] = len(ev[0]), int((ev[1] == 0).sum())
        E = words(code.cell_bits, ev, n, B, code.digits if code.by_digit else 1)
        y, flagged = code.decode(E)
        left = (y << np.arange(E.shape[2])).sum(axis=2) % C.Q
        note(name, left, flagged.any(axis=2), E.any(axis=(0, 2)), ev)
    return out, asked, events, first, kept


class PlainRun:
    """The plain slices of a PlainModel run alone."""

    def __init__(self, model):
        self.model = model

    def error(self, dev, x):
        m = self.model
        keep, m.Kw = m.Kw, m.plain
        ev = m.run(dev[:m.plain], x)
        m.Kw = keep
        return m.output_error(ev, x.shape[1])


KINDS = ("two events, one slice, one sign", "two events, other", "three events or more")


def kinds(ev, left, n, B):
    """Outputs left wrong without a flag, by the events in the output."""
    col, row, s, _, level = ev
    key = row * B + col
    bad = np.zeros(n * B, dtype=bool)
    bad[np.ravel_multi_index(np.nonzero(left), (n, B))] = True
    m = bad[key]
    count = np.bincount(key[m], minlength=n * B)
    low, high = np.full(n * B, 99), np.full(n * B, -1)
    np.minimum.at(low, key[m], s[m])
    np.maximum.at(high, key[m], s[m])
    sign = np.abs(np.bincount(key[m], weights=np.sign(level[m]), minlength=n * B))
    two = count == 2
    same = two & (low == high) & (sign == 2)
    return np.array([(count == 1).sum(), same.sum(), (two & ~same).sum(), (count > 2).sum()])


def save(path, rec):
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **rec)
    tmp.rename(path)


def collect(rec, j, out, asked, events, first, kept):
    rec["outcome"][j] = [np.bincount(out[s], minlength=4) for s in SCHEMES]
    rec["verdicts"][j] = [np.bincount(asked[s], minlength=4) for s in ASKED]
    rec["events"][j] = [events[a] for a in ("plain", *ALONE)]
    rec["events_of_output_0"][j] = [first[a] for a in ("plain", *ALONE)]
    rec["left_wrong"][j] = [kept[c] for c in ALONE]


def empty(times):
    return {"outcome": np.zeros((times, len(SCHEMES), 4), dtype=np.int64),
            "verdicts": np.zeros((times, len(ASKED), 4), dtype=np.int64),
            "events": np.zeros((times, 1 + len(ALONE)), dtype=np.int64),
            "events_of_output_0": np.zeros((times, 1 + len(ALONE)), dtype=np.int64),
            "left_wrong": np.zeros((times, len(ALONE), 1 + len(KINDS)), dtype=np.int64)}


def models_of(M, cell_bits):
    codes = codes_of(cell_bits)[0]
    return codes, {"plain": PlainModel(M, C.Q, cell_bits), **{c: CodedModel(M, code) for c, code in codes.items()}}


def drift_instance(args):
    """Part A: one instance of the drift model, every scheme on its own array, the same inputs."""
    k, out = args
    path = Path(out) / f"A_{k:03d}.npz"
    if path.exists():
        return
    M = ntt_matrix(C.N, C.Q, OMEGA)
    codes, models = models_of(M, C.A_CELL_BITS)
    nus = {name: m.instance(C.A_SEED + k) for name, m in models.items()}   # the low slices share their exponents
    copy, refs = models["plain"].instance(C.A_SEED + C.COPY + k), References(C.N, C.Q, C.A_CELL_BITS)
    rec = empty(len(C.A_TAUS))
    for j, tau in enumerate(C.A_TAUS):
        x = np.random.default_rng([C.INPUT_SEED, k, j]).integers(0, C.Q, (C.N, C.A_BATCH))
        arrays = {name: (m, m.residuals(nus[name], float(tau))) for name, m in models.items()}
        second = models["plain"].residuals(copy, float(tau))
        collect(rec, j, *products(M, arrays, x, second, refs, codes))
    save(path, rec)


def fitted_instance(args):
    """Part B: one instance of a fitted device, one sub-transform of 16 points, every time of E25."""
    name, how, k, out = args
    d, c = C.B_DEVICES.index(name), C.B_CALIBRATIONS.index(how)
    path = Path(out) / f"B_{name}_{c}_{k:03d}.npz"
    if path.exists():
        return
    M = stage_matrix(C.B_ROWS, C.Q, OMEGA, C.N)
    codes, models = models_of(M, C.B_CELL_BITS)
    cal, tag = calibration(name, C.B_CELL_BITS), [C.B_SEED, d, c, k]

    def build(model, copy):
        return deviations(model, name, C.B_CELL_BITS, cal, np.random.default_rng(tag + [copy]), how,
                          np.random.default_rng(tag + [copy, 7]))
    devs, second = {m: build(model, 0) for m, model in models.items()}, build(models["plain"], 1)
    refs, rec = References(C.B_ROWS, C.Q, C.B_CELL_BITS), empty(len(TIMES))
    for j in range(len(TIMES)):
        x = np.random.default_rng([C.INPUT_SEED, *tag, j]).integers(0, C.Q, (C.B_ROWS, C.B_BATCH))
        arrays = {m: (models[m], devs[m][j]) for m in models}
        collect(rec, j, *products(M, arrays, x, second[j], refs, codes))
    save(path, rec)


def run_one(job):
    (drift_instance if job[0] == "A" else fitted_instance)(job[1:])


# ------------------------------------------------------------------ tables
def outcome_rows(case, rec, batch):
    """One row per scheme of a case at one time. rec: outcomes, instance x scheme x 4."""
    rows, size = [], len(rec) * batch
    for i, s in enumerate(SCHEMES):
        o = rec[:, i]
        total, wrong = o.sum(axis=0), o[:, WRONG]
        p, lo, hi = ratio_bootstrap(wrong, np.full(len(wrong), batch))
        rows.append({**case, "scheme": s, "products": size, **{name: int(total[k]) for k, name in enumerate(OUTCOME)},
                     "delivered_right_share": f"{(total[RIGHT] + total[REPAIRED]) / size:.5f}",
                     "flagged_share": f"{total[FLAGGED] / size:.5f}", "wrong_share": f"{p:.3e}", "wrong_lo": f"{lo:.3e}",
                     "wrong_hi": f"{hi:.3e}", "wrong_exact_hi": f"{exact_interval(int(wrong.sum()), size)[1]:.3e}"})
    return rows


def read(part, stem, instances):
    z = [np.load(part / f"{stem}_{k:03d}.npz") for k in range(instances)]
    return {key: np.array([a[key] for a in z]) for key in z[0].files}


def pooled(rows, keys):
    """Sums over the times (and cases) of a part."""
    out = {}
    for r in rows:
        o = out.setdefault((*(r[k] for k in keys), r["scheme"]), [0] * 5)
        for i, name in enumerate(("products", *OUTCOME)):
            o[i] += r[name]
    return [{**dict(zip((*keys, "scheme"), k)), "products": v[0], **dict(zip(OUTCOME, v[1:])),
             "delivered_right_share": f"{(v[1] + v[2]) / v[0]:.5f}", "flagged_share": f"{v[3] / v[0]:.5f}",
             "wrong_share": f"{v[4] / v[0]:.3e}", "wrong_exact_hi": f"{exact_interval(v[4], v[0])[1]:.3e}"}
            for k, v in out.items()]


def energies():
    """E10.1: the array of one transform. E26.1: the verdicts, the buffer for repairs, the digital transform."""
    with open(report.latest("E10.1") / "array.csv", newline="") as f:
        out = {"array": float(next(r for r in csv.DictReader(f) if r["case"] == "7681, residue")["energy_nJ"])}
    window = {("buffer", "0 repairs per transform"): "buffer", ("ntt", "transforms back to back"): "ntt"}
    window.update({(c, f"{v}, slow"): (c, v) for c in WINDOWS.values() for v in VERDICTS})
    with open(report.latest("E26.1") / "energy.csv", newline="") as f:
        for r in csv.DictReader(f):
            what = window.get((r["design"], r["window"]))
            if what and r["inputs"] == "edge" and r["input_delay_ns"] in ("1.0", "0.35"):
                out[what, r["simulation"]] = float(r["energy_per_transform_nJ"])
    return out


def base_of(scheme):
    """The code in front, and whether references follow."""
    for b in BEHIND:
        if scheme.endswith(f", {b}"):
            return scheme[:-len(b) - 2], FOUR
    return scheme, scheme if scheme in WINDOWS else None


def cost_rows(E):
    """Slices and conversions of every scheme; the array of 256 rows in proportion to the conversions; the checker."""
    rows = []
    for part, bits, n in (("A", C.A_CELL_BITS, C.N), ("B", C.B_CELL_BITS, C.B_ROWS)):
        codes, base = codes_of(bits)[0], -(-bit_len(C.Q) // bits)
        extra = {name: -(-bit_len(m - 1) // bits) for m, name in zip(C.RESIDUES, RESIDUE)}
        for s in SCHEMES:
            front, references = base_of(s)
            code = codes.get(front)
            slices, runs_ = code.slices if code else base + extra.get(front, 0), 2 if s in TWICE else 1
            more = runs_ * slices / base - 1
            row = {"part": part, "scheme": s, "A": code.A if code else "", "B": code.B if code else "",
                   "slices": slices, "conversions": runs_ * n * slices * bit_len(C.Q), "extra_conversions": f"{more:.4f}",
                   "cells": n * n * slices * (2 if s == TWICE[1] else 1), "array_nJ": "", "extra_array_nJ": "",
                   "check_nJ": "", "check_nJ_cell_delays": ""}
            if part == "A":
                row.update({"array_nJ": f"{E['array'] * (1 + more):.2f}", "extra_array_nJ": f"{E['array'] * more:.2f}"})
                if references:
                    row.update({key: f"{E[(WINDOWS[references], VERDICTS[0]), how] + E['buffer', how]:.2f}" for key, how in
                                (("check_nJ", "zero delay"), ("check_nJ_cell_delays", "cell delays"))})
            rows.append(row)
    return rows


def energy_rows(rows, verdicts, cost, E):
    """Part A: energy of a product with the verdicts it takes, every flagged one computed again by the digital transform."""
    out, cost = [], {r["scheme"]: r for r in cost if r["part"] == "A"}
    for r in rows:
        if r["part"] == "A":
            s, check = r["scheme"], 0.0
            again = r["flagged"] / r["products"] * E["ntt", "zero delay"]
            if s in ASKED:
                share = verdicts[C.A_TAUS.index(r["time"])][ASKED.index(s)] / r["products"]
                design = WINDOWS[base_of(s)[1]]
                check = E["buffer", "zero delay"] + sum(share[i] * E[(design, v), "zero delay"]
                                                        for i, v in enumerate(VERDICTS) if share[i])
            array = float(cost[s]["array_nJ"])
            out.append({"time": r["time"], "scheme": s, "array_nJ": cost[s]["array_nJ"],
                        "verdict_and_buffer_nJ": f"{check:.2f}", "recomputation_nJ": f"{again:.2f}",
                        "total_nJ": f"{array + check + again:.2f}",
                        "wrong_share": r["wrong_share"]})
    return out


def pairs_in_one_output():
    """Every pair of wrong decisions of one output, each wrong by one level: what a code makes of it."""
    rows = []
    for part, bits in (("A", C.A_CELL_BITS), ("B", C.B_CELL_BITS)):
        for name, code in codes_of(bits)[0].items():
            o, same = pair_outcomes(code)
            for kind, m in (("one slice, one sign", same), ("other", ~same)):
                n = np.bincount(o[m], minlength=3)
                rows.append({"part": part, "code": name, "A": code.A, "B": code.B, "slices": code.slices, "pair": kind,
                             "pairs": int(n.sum()), "repaired": int(n[0]), "flagged": int(n[1]), "left_wrong": int(n[2]),
                             "left_wrong_share": f"{n[2] / n.sum():.4f}"})
    return rows


def names_every_single(bits):
    """Every pattern of the table of a code is repaired; a code without a table flags every single one."""
    for code in codes_of(bits)[0].values():
        y, flagged = code.decode(code.patterns(code.A, code.B))
        if not flagged.all() if code.detect else y.any() or flagged.any():
            return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for key, v in C.SMOKE.items():
            setattr(C, key, v)
    run_dir, stamp = runs.new_run("E30", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E30", stamp)
    log.info(f"E30 run {stamp}" + (" resumed" if a.resume else "") + ": checks across the outputs and codes on every output")
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    report.table(run_dir, "constants", codes_of(C.A_CELL_BITS)[1] + codes_of(C.B_CELL_BITS)[1], log)
    report.table(run_dir, "pairs_in_one_output", pairs_in_one_output(), log)
    E = energies()
    log.info("energies, nJ: " + "; ".join(f"{k if isinstance(k, str) else ' '.join(map(str, k))} {v}" for k, v in E.items()))
    cost = cost_rows(E)
    report.table(run_dir, "cost", cost, log)
    jobs = [("A", k, str(part)) for k in range(C.A_INSTANCES)]
    jobs += [("B", name, how, k, str(part)) for name in C.B_DEVICES for how in C.B_CALIBRATIONS for k in range(C.B_INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(run_one, jobs), 1):
            if n % 32 == 0 or n == len(jobs):
                log.info(f"instances done: {n} of {len(jobs)}")
    rows, left, events, first, records = [], [], [], [], {}
    drift = {"part": "A", "device": "drift model of E1", "calibration": "mean drift"}
    cases = [(drift, "A", C.A_TAUS, C.A_INSTANCES, C.A_BATCH)]
    cases += [({"part": "B", "device": name, "calibration": how}, f"B_{name}_{c}", list(D.TIMES_S), C.B_INSTANCES, C.B_BATCH)
              for name in C.B_DEVICES for c, how in enumerate(C.B_CALIBRATIONS)]
    for case, stem, times, instances, batch in cases:
        r = read(part, stem, instances)
        records.update({f"{stem}_{key}": v for key, v in r.items()})
        for j, t in enumerate(times):
            rows += outcome_rows({**case, "time": t}, r["outcome"][:, j], batch)
            total, zero = r["events"][:, j].sum(axis=0), r["events_of_output_0"][:, j].sum(axis=0)
            arrays = ("plain", *ALONE)
            events.append({**case, "time": t, **{name: f"{v / (instances * batch):.4g}" for name, v in zip(arrays, total)}})
            first.append({**case, "time": t, **{name: f"{v / max(n, 1):.4f}" for name, n, v in zip(arrays, total, zero)}})
        for i, c in enumerate(ALONE):
            v = r["left_wrong"][:, :, i].sum(axis=(0, 1))
            left.append({**case, "code": c, "outputs_left_wrong": int(v.sum()),
                         **{k: int(x) for k, x in zip(("one event", *KINDS), v)}})
    report.table(run_dir, "outcomes", rows, log)
    report.table(run_dir, "events_per_product", events, log)
    report.table(run_dir, "share_of_output_0", first, log)
    report.table(run_dir, "outputs_left_wrong", left, log)
    report.table(run_dir, "energy_with_recomputation", energy_rows(rows, records["A_verdicts"].sum(axis=0), cost, E), log)
    report.table(run_dir, "pooled", pooled(rows, ("part", "device", "calibration")), log)
    (run_dir / "records").mkdir(exist_ok=True)
    np.savez_compressed(run_dir / "records" / "instances.npz", **records)
    get = {(r["part"], r["scheme"]): r for r in pooled(rows, ("part",))}
    gates = {"G1_four_references_deliver_nothing_wrong": all(get[p, FOUR]["wrong"] == 0 for p in "AB"),
             "G2_codes_repair_the_patterns_they_name": all(names_every_single(bits) for bits in (C.A_CELL_BITS, C.B_CELL_BITS)),
             "G3_every_code_alone_delivers_wrong_products": all(get["A", c]["wrong"] > 0 for c in CODED),
             "G4_none_after_four_references": all(get[p, f"{c}, {BEHIND[0]}"]["wrong"] == 0 for p in "AB" for c in ALONE),
             "G5_none_after_solving": all(get[p, f"{c}, {BEHIND[1]}"]["wrong"] == 0 for p in "AB" for c in ALONE)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / n for n in ("E30_config.py", "E30_codes_and_checks.py")]
    files += [HERE.parent / "E25" / n for n in ("E25_config.py", "E25_measured_devices.py")]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files,
                     {"energies_of": {e: report.latest(e).name for e in ("E10.1", "E26.1")}, "gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
