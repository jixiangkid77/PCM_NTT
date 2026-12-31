#!/usr/bin/env python3
"""Independent check of E28 (check R3 of the protocol).

I wrote this check from the protocol of E28 and, for the definitions it refers
to, the protocols of E0.1, E21.1 and E27. From the shared modules it takes only
the two drift parameters of E1; the transforms, the slicing, the converter, the
events, the syndromes and the decoders are my own. The plan and the code of
the experiment are not read: config.json gives the numbers the run used.
Run it from the top of the repository:

    python3 -B experiments/E28/independent/e28_check.py --run results/E28/<run>

It prints one line per item (PASS or FAIL) and a total, and writes the same
text to <run>/independent_check.txt. `--items 1,3` runs only some parts and
then writes nothing unless `--out` names a file.

Parts:
 1. config.json against the protocol; the hashes of the files it names, also
    against the log.
 2. the matrices of FIPS 203 and FIPS 204 and the transform of E1 from my own
    code, against the algorithms of the standards; slices, bits, converter,
    references, the top bits of q - 1, and the alphabet of every case, also
    against the single errors in the records.
 3. the pilot: the times of every case by the rule of the protocol from
    pilot.csv, against by_time.csv and the records; the pilot rebuilt from its
    seeds at the times that decide the rule.
 4. outputs rebuilt one by one with my own converter and decoders, from the
    device seeds and the input seeds of the protocol, against the records; the
    sums of events, also by digit, of instance-times rebuilt in full.
 5. every output of the records decoded again by my decoders, every table
    (by_time, pooled, events_by_digit) recounted from the records, the
    bootstrap with my seed and with the seed of the protocol, the limits for
    counts of 0, the gates, the instance files, and the log.
 6. the Record: every number traced to the tables, the records or the log.
"""
import os

for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import argparse  # noqa: E402
import csv  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

TOP = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(TOP / "src"))
from pcm_ntt.crossbar import NU_MEAN, NU_STD  # noqa: E402  drift parameters of E1

# ---------------------------------------------------------------- protocol --
ORDER = ["7681", "ML-KEM", "ML-DSA"]
SPEC = {"7681": dict(q=7681, n=256, slices=7, bits=13),
        "ML-KEM": dict(q=3329, n=128, slices=6, bits=12),
        "ML-DSA": dict(q=8380417, n=256, slices=12, bits=23)}
ROOT_E1 = 5685                      # the root of E1 (E0.1)
LAWS = {"7681": ["uniform", "CBD(2)", "CBD(3)"],
        "ML-KEM": ["uniform", "CBD(2)", "CBD(3)"],
        "ML-DSA": ["uniform", "uniform(2)", "uniform(4)", "uniform(2^17)", "uniform(2^19)"]}
PRESENTATIONS = ["residue", "sign split"]
INSTANCES = {"7681": 64, "ML-KEM": 64, "ML-DSA": 32}
INPUTS = {"7681": 2048, "ML-KEM": 2048, "ML-DSA": 1024}
FIRST_SEED, SEED_STEP = 28000, 1000
INPUT_SEED, BOOT_SEED = 281, 282   # default_rng((281, t, k, j)) for the inputs; the bootstrap
PILOT_SEED, PILOT_INPUTS, PILOT_RANGE = 28999, 256, (0.01, 200.0)
GRID_ENDS, GRID_COUNT = (25, 100000), 19
R0_INPUTS = 4
REPLICATES = 4000
CONVERTER_BITS = {"7681": 10, "ML-KEM": 9, "ML-DSA": 10}
CELL_BITS, DAC_BITS = 2, 1
# outcomes in the order of E27
CORRECT, REPAIRED, REJECTED, SILENT, WRONG_REPAIR, FALSE_ALARM = range(6)
# rules of E27: number of references and what the second step decodes
RULES = [(3, None), (3, None), (3, "A"), (4, None), (4, "any"), (4, "A"), (4, "AA")]

CASES = [(t, law, rep) for t in ORDER for law in LAWS[t] for rep in PRESENTATIONS]
MY_SEED = 2828                      # my own draws (inputs, bootstrap); not the run's


def case_name(case):
    return f"{case[0]} {case[1]} {case[2]}"


def instance_seed(t, k):
    return FIRST_SEED + SEED_STEP * ORDER.index(t) + k


def law_max(t, law):
    """Largest |x| of a law."""
    q = SPEC[t]["q"]
    if law == "uniform":
        return (q - 1) // 2
    m = re.fullmatch(r"uniform\(2\^(\d+)\)", law)
    if m:
        return 2 ** int(m.group(1))
    return int(re.fullmatch(r"(?:CBD|uniform)\((\d+)\)", law).group(1))


def digits_per_pass(t, law, rep):
    return SPEC[t]["bits"] if rep == "residue" else law_max(t, law).bit_length()


def passes(rep):
    return 1 if rep == "residue" else 2


def conversions(t, law, rep):
    s = SPEC[t]
    return s["n"] * s["slices"] * digits_per_pass(t, law, rep) * passes(rep)


# ------------------------------------------------------------- arithmetic --
def powmod(a, e, q):
    a = np.asarray(a, dtype=np.int64) % q
    r = np.ones_like(a)
    while e:
        if e & 1:
            r = r * a % q
        a = a * a % q
        e >>= 1
    return r


def inv(a, q):
    return powmod(a, q - 2, q)


def bitrev(i, k):
    return int(format(i, f"0{k}b")[::-1], 2)


def order_of(a, q):
    """Multiplicative order of a mod a prime q."""
    m, f, p = q - 1, [], 2
    while p * p <= m:
        while m % p == 0:
            f.append(p)
            m //= p
        p += 1
    if m > 1:
        f.append(m)
    o = q - 1
    for p in set(f):
        while o % p == 0 and pow(a, o // p, q) == 1:
            o //= p
    return o


# -------------------------------------------------------------- transforms --
class Transform:
    """Points, matrix, slices, references and lookup tables of one transform."""

    def __init__(self, name):
        s = SPEC[name]
        self.name, self.q, self.n, self.S, self.W_bits = name, s["q"], s["n"], s["slices"], s["bits"]
        q, n = self.q, self.n
        if name == "7681":
            g = [pow(ROOT_E1, i, q) for i in range(n)]
        elif name == "ML-KEM":
            g = [pow(17, 2 * bitrev(i, 7) + 1, q) for i in range(n)]
        else:
            g = [pow(1753, 2 * bitrev(i, 8) + 1, q) for i in range(n)]
        self.g = np.array(g, dtype=np.int64)
        W = np.empty((n, n), dtype=np.int64)
        W[:, 0] = 1
        for j in range(1, n):
            W[:, j] = W[:, j - 1] * self.g % q
        self.W = W
        self.z = inv(self.g, q)                                   # c_1[i] = g_i^-1
        self.zr = np.stack([powmod(self.z, r, q) for r in range(4)])  # c_r
        self.zidx = np.full(q, -1, dtype=np.int32)
        self.zidx[self.z] = np.arange(n, dtype=np.int32)
        self.slices = [(W >> (CELL_BITS * k)) & ((1 << CELL_BITS) - 1) for k in range(self.S)]
        self.adc = (n * ((1 << DAC_BITS) - 1) * ((1 << CELL_BITS) - 1)).bit_length()
        root = np.full(q, -1, dtype=np.int32)
        x = np.arange((q + 1) // 2, dtype=np.int64)
        root[x * x % q] = x
        self.sqrt = root

    def exact(self, xr):
        """W x mod q for rows of residues."""
        return (xr % self.q) @ self.W.T % self.q


class Alphabet:
    """A = {+-2^(2s+d) mod q} over the slices and the digits in use, and A + A."""

    def __init__(self, tr, D):
        q = tr.q
        self.exps = sorted({CELL_BITS * s + d for s in range(tr.S) for d in range(D)})
        p = [pow(2, e, q) for e in self.exps]
        self.values = np.array(sorted(set(p) | {q - v for v in p}), dtype=np.int64)
        self.inA = np.zeros(q, dtype=bool)
        self.inA[self.values] = True
        sums = (self.values[:, None] + self.values[None, :]) % q
        self.inAA = self.inA.copy()
        self.inAA[sums.ravel()] = True
        self.inAA[0] = False
        pa = np.repeat(self.values, self.values.size)
        pb = np.tile(self.values, self.values.size)
        pv = (pa + pb) % q
        o = np.argsort(pv, kind="stable")
        self.pv, self.pa, self.pb = pv[o], pa[o], pb[o]


# ----------------------------------------------------------------- decoders --
def one_error(tr, s, R):
    """One error: s0 != 0, z = s1/s0 a point, s_r = s0 z^r for r < R."""
    q = tr.q
    s0, s1, s2, s3 = s
    ok = s0 != 0
    z = np.where(ok, s1 * inv(np.where(ok, s0, 1), q) % q, 0)
    idx = tr.zidx[z]
    ok &= idx >= 0
    ok &= s2 == z * z % q * s0 % q
    if R == 4:
        ok &= s3 == z * z % q * z % q * s0 % q
    return ok, idx


def pairs_in_A(tr, al, s0, s1, s2):
    """Rule 2: all pairs (i < j) with values a, b in A that give s0, s1, s2.

    I enumerate the value pairs (a, b) with a + b = s0 and solve for the two
    points: a s0 z^2 - 2 a s1 z + s1^2 - b s2 = 0 (linear when s0 = 0)."""
    q, m = tr.q, s0.size
    lo = np.searchsorted(al.pv, s0, "left")
    hi = np.searchsorted(al.pv, s0, "right")
    cnt = hi - lo
    out = np.repeat(np.arange(m), cnt)
    first = np.repeat(lo - np.cumsum(cnt) + cnt, cnt)
    pos = first + np.arange(out.size)
    a, b = al.pa[pos], al.pb[pos]
    t0, t1, t2 = s0[out], s1[out], s2[out]
    roots = []
    nz = t0 != 0
    # s0 != 0: two roots of the quadratic
    c = (t1 * t1 - b * t2 % q) % q * inv(a, q) % q
    disc = (t1 * t1 - t0 * c % q) % q
    r = tr.sqrt[disc].astype(np.int64)
    good = nz & (r >= 0)
    is0 = inv(np.where(nz, t0, 1), q)
    roots.append((good, (t1 + r) % q * is0 % q))
    roots.append((good & (r > 0), (t1 - r) % q * is0 % q))
    # s0 == 0, b = -a: one root
    lin = (~nz) & (t1 != 0)
    zl = (t1 * t1 + a * t2) % q * inv(np.where(lin, 2 * a % q * t1 % q, 1), q) % q
    roots.append((lin, zl))
    ib = inv(b, q)
    sol_out, sol = [], []
    for ok, zi in roots:
        i = tr.zidx[zi]
        zj = (t1 - a * zi % q) % q * ib % q
        j = tr.zidx[zj]
        ok = ok & (i >= 0) & (j >= 0) & (i < j)
        ok &= (a * zi % q * zi % q + b * zj % q * zj % q) % q == t2
        sol_out.append(out[ok])
        sol.append(np.stack([i[ok], a[ok], j[ok], b[ok]]))
    sol_out = np.concatenate(sol_out)
    sol = np.concatenate(sol, axis=1)
    count = np.bincount(sol_out, minlength=m)
    one = np.full((4, m), -1, dtype=np.int64)
    sel = count[sol_out] == 1
    one[:, sol_out[sel]] = sol[:, sel]
    return count, one


def pairs_in_A_by_coordinate(tr, al, s0, s1, s2):
    """Rule 2 as the protocol words it: for every second coordinate j,
    z_i = (s2 - z_j s1) / (s1 - z_j s0). Slow; used on a sample only."""
    q, n = tr.q, tr.n
    count = np.zeros(s0.size, dtype=np.int64)
    for j in range(n):
        zj = tr.z[j]
        den = (s1 - zj * s0) % q
        ok = den != 0
        zi = (s2 - zj * s1) % q * inv(np.where(ok, den, 1), q) % q
        i = tr.zidx[zi]
        ok &= (i >= 0) & (i != j)
        a = den * inv(np.where(ok, (zi - zj) % q, 1), q) % q
        b = (s0 - a) % q
        ok &= al.inA[a] & al.inA[b]
        count += ok
    return count // 2


def two_errors(tr, s):
    """Peterson with four references: sigma1, sigma2, both roots among the points."""
    q = tr.q
    s0, s1, s2, s3 = s
    det = (s0 * s2 - s1 * s1) % q
    ok = det != 0
    idet = inv(np.where(ok, det, 1), q)
    sg1 = (s0 * s3 - s1 * s2) % q * idet % q
    sg2 = (s1 * s3 - s2 * s2) % q * idet % q
    disc = (sg1 * sg1 - 4 * sg2) % q
    r = tr.sqrt[disc].astype(np.int64)
    ok &= r > 0
    h = (q + 1) // 2
    u = (sg1 + r) % q * h % q
    v = (sg1 - r) % q * h % q
    iu, iv = tr.zidx[u], tr.zidx[v]
    ok &= (iu >= 0) & (iv >= 0)
    a = (s1 - v * s0) % q * inv(np.where(ok, (u - v) % q, 1), q) % q
    b = (s0 - a) % q
    ok &= (a != 0) & (b != 0)
    ok &= (a * u % q * u % q + b * v % q * v % q) % q == s2
    ok &= (a * powmod(u, 3, q) % q + b * powmod(v, 3, q) % q) % q == s3
    return ok, np.stack([iu, a, iv, b])


def decode(tr, al, s):
    """All seven rules. Returns per rule: verdict (0 clean, 1 rejected,
    2 corrected), number of corrected coordinates, and the correction."""
    s = [np.asarray(x, dtype=np.int64) % tr.q for x in s]
    m = s[0].size
    nz3 = (s[0] != 0) | (s[1] != 0) | (s[2] != 0)
    nz4 = nz3 | (s[3] != 0)
    ok3, i3 = one_error(tr, s, 3)
    ok4, i4 = one_error(tr, s, 4)
    res = []
    for rule, (R, second) in enumerate(RULES):
        nz, ok1, i1 = (nz3, ok3, i3) if R == 3 else (nz4, ok4, i4)
        if rule == 1:
            ok1 = ok1 & al.inAA[s[0]]
        verdict = np.where(~nz, 0, np.where(ok1, 2, 1)).astype(np.int8)
        c = np.where(ok1 & nz, 1, 0).astype(np.int8)
        corr = np.full((4, m), -1, dtype=np.int64)
        corr[0] = np.where(ok1 & nz, i1, -1)
        corr[1] = np.where(ok1 & nz, s[0], -1)
        if second is not None:
            rest = np.flatnonzero(nz & ~ok1)
            sub = [x[rest] for x in s]
            if second == "A" and R == 3:
                count, sol = pairs_in_A(tr, al, sub[0], sub[1], sub[2])
                ok2 = count == 1
            else:
                ok2, sol = two_errors(tr, sub)
                if second == "A":
                    ok2 &= al.inA[sol[1]] & al.inA[sol[3]]
                elif second == "AA":
                    ok2 &= al.inAA[sol[1]] & al.inAA[sol[3]]
            hit = rest[ok2]
            verdict[hit] = 2
            c[hit] = 2
            corr[:, hit] = sol[:, ok2]
        res.append((verdict, c, corr))
    return res


def outcome_from_records(verdict, c, weight, in_a, rule):
    """The outcome that the records must hold, from the verdict, the number of
    wrong coefficients and whether all wrong values lie in A. A correction at c
    coordinates of an output with k wrong coefficients is right if c = k and
    c + k <= R (any R columns of the syndrome matrix are independent); for rule
    2 and c = k = 2 the pair found is the only pair in A, so it is right exactly
    when the true values lie in A."""
    R = RULES[rule][0]
    w = weight.astype(np.int64)
    cc = c.astype(np.int64)
    right = (cc == w) & ((cc + w <= R) | ((rule == 2) & (cc == 2) & in_a))
    out = np.where(verdict == 0, np.where(w == 0, CORRECT, SILENT),
                   np.where(verdict == 1, np.where(w == 0, FALSE_ALARM, REJECTED),
                            np.where(w == 0, FALSE_ALARM, np.where(right, REPAIRED, WRONG_REPAIR))))
    return out.astype(np.int8)


def outcome_from_error(verdict, c, corr, e):
    """The outcome against the true error vector (my simulation)."""
    m, n = e.shape
    wrong = (e != 0).any(axis=1)
    fix = np.zeros_like(e)
    rows = np.arange(m)
    for p, v in ((0, 1), (2, 3)):
        sel = corr[p] >= 0
        fix[rows[sel], corr[p][sel]] = corr[v][sel]
    right = (fix == e).all(axis=1)
    out = np.where(verdict == 0, np.where(wrong, SILENT, CORRECT),
                   np.where(verdict == 1, np.where(wrong, REJECTED, FALSE_ALARM),
                            np.where(~wrong, FALSE_ALARM, np.where(right, REPAIRED, WRONG_REPAIR))))
    return out.astype(np.int8)


# --------------------------------------------------------------- simulation --
def device(tr, seed):
    """Drift exponents of one instance, drawn as in the crossbar model of E1:
    one normal per cell, slice by slice, from the seed of the instance."""
    rng = np.random.default_rng(seed)
    return [NU_MEAN + NU_STD * rng.standard_normal((tr.n, tr.n)) for _ in range(tr.S)]


def draw_law(tr, law, rng, B):
    """B input vectors of a law as the protocol draws them: an n x B array, one
    input vector per column (CBD(eta): 2 eta x n x B fair bits, the first eta
    summed less the last eta; the uniform laws as integers on their support).
    Returned as B x n, signed (the uniform residue centred)."""
    q, n = tr.q, tr.n
    if law == "uniform":
        r = rng.integers(0, q, size=(n, B))
        x = np.where(r > (q - 1) // 2, r - q, r)
    elif law.startswith("CBD("):
        eta = law_max(tr.name, law)
        bits = rng.integers(0, 2, size=(2 * eta, n, B))
        x = bits[:eta].sum(axis=0) - bits[eta:].sum(axis=0)
    elif law.startswith("uniform(2^"):
        g = law_max(tr.name, law)
        x = rng.integers(-g + 1, g + 1, size=(n, B))
    else:
        eta = law_max(tr.name, law)
        x = rng.integers(-eta, eta + 1, size=(n, B))
    return np.ascontiguousarray(x.T).astype(np.int64)


def protocol_inputs(tr, law, k, j):
    """The inputs of instance k at the j-th time of its case: default_rng((281, t, k, j))."""
    rng = np.random.default_rng((INPUT_SEED, ORDER.index(tr.name), k, j))
    return draw_law(tr, law, rng, INPUTS[tr.name])


def pilot_inputs(tr, law):
    """The pilot's inputs: default_rng((28999, t)), drawn afresh for every case and time."""
    return draw_law(tr, law, np.random.default_rng((PILOT_SEED, ORDER.index(tr.name))), PILOT_INPUTS)


def simulate(tr, nu, law, rep, tau, x, al):
    """My converter model: every column sum of one digit on one slice, the cells
    drifted by tau^-nu, divided by the mean drift tau^-nu_mean and rounded to an
    integer by a converter of tr.adc bits; recombined mod q."""
    q, n, B = tr.q, tr.n, x.shape[0]
    D = digits_per_pass(tr.name, law, rep)
    plan = [(x % q, 1)] if rep == "residue" else [(np.maximum(x, 0), 1), (np.maximum(-x, 0), -1)]
    top = (1 << tr.adc) - 1
    dmean = tau ** (-NU_MEAN)
    y = np.zeros((B, n), dtype=np.int64)
    e_ev = np.zeros((B, n), dtype=np.int64)
    K = np.zeros(B, dtype=np.int64)
    st = dict(events=0, over=0, outside=0, clipped=0, per_row=np.zeros(n, dtype=np.int64),
              per_digit=np.zeros(D, dtype=np.int64))
    for v, sign in plan:
        X = ((v[:, :, None] >> np.arange(D)) & 1).transpose(1, 0, 2).reshape(n, B * D).astype(float)
        for s in range(tr.S):
            Ws = tr.slices[s]
            raw = (Ws * tau ** (-nu[s])) @ X / dmean
            st["clipped"] += int((raw > top + 0.5).sum())
            conv = np.clip(np.rint(raw), 0, top).astype(np.int64)
            exact = np.rint(Ws.astype(float) @ X).astype(np.int64)
            wts = np.array([pow(2, CELL_BITS * s + d, q) for d in range(D)], dtype=np.int64)
            conv3 = conv.reshape(n, B, D)
            diff = (conv - exact).reshape(n, B, D)
            y = (y + sign * (conv3 * wts).sum(-1).T) % q
            e_ev = (e_ev + sign * (diff * wts).sum(-1).T) % q
            ev = diff != 0
            K += ev.sum(axis=(0, 2))
            st["events"] += int(ev.sum())
            st["over"] += int((np.abs(diff) > 1).sum())
            vals = (sign * diff * wts) % q
            st["outside"] += int(((np.abs(diff) == 1) & ~al.inA[vals]).sum())
            st["per_row"] += ev.sum(axis=(1, 2))
            st["per_digit"] += ev.sum(axis=(0, 1))
    e = (y - tr.exact(x)) % q
    st["slicing_ok"] = bool((e == e_ev).all())
    st["wrong_coefficients"] = int((e != 0).sum())
    st["wrong_outside_A"] = int(((e != 0) & ~al.inA[e]).sum())
    weight = (e != 0).sum(axis=1)
    in_a = (al.inA[e] | (e == 0)).all(axis=1)
    in_aa = (al.inAA[e] | (e == 0)).all(axis=1)
    syn = np.stack([e @ tr.zr[r] % q for r in range(4)])
    ref = np.stack([(y @ tr.zr[r] - n * (x[:, r] % q)) % q for r in range(4)])
    st["reference_ok"] = bool((syn == ref).all())
    return dict(K=K, weight=weight, in_A=in_a, in_AA=in_aa, s=syn, e=e, stats=st)


# ------------------------------------------------------------------ helpers --
class Report:
    def __init__(self):
        self.lines, self.npass, self.nfail = [], 0, 0

    def item(self, ok, label, detail=""):
        ok = bool(ok)
        self.npass += ok
        self.nfail += not ok
        line = f"{'PASS' if ok else 'FAIL'}  {label}" + (f": {detail}" if detail else "")
        self.lines.append(line)
        print(line, flush=True)

    def note(self, text):
        line = f"      {text}"
        self.lines.append(line)
        print(line, flush=True)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def agrees(text, value, sig=None, dec=None):
    """Does the printed text carry value at the printed precision?"""
    if text is None or text == "":
        return value is None or (isinstance(value, float) and math.isnan(value))
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return False
    p = float(text)
    if value == 0:
        return p == 0
    if dec is not None:
        tol = 0.5 * 10 ** (-dec)
    else:
        tol = 0.5 * 10 ** (math.floor(math.log10(abs(value))) - sig + 1)
    return abs(p - value) <= tol * 1.001 + 1e-15


def zstat(a, b):
    """Two-sample z of the means of a (mine) and b (records)."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    va, vb = a.var(ddof=1) if a.size > 1 else 0.0, b.var(ddof=1) if b.size > 1 else 0.0
    se = math.sqrt(va / a.size + vb / b.size)
    d = a.mean() - b.mean()
    if se == 0:
        return 0.0 if d == 0 else math.inf
    return d / se


def load_case(z, case):
    key = "|".join(case) + "|"
    names = ["tau", "instance", "K", "weight", "in_A", "in_AA", "s0", "s1", "s2", "s3"] + \
            [f"outcome_{r}" for r in range(7)] + ["over_one_level", "outside_A", "events", "events_by_digit"]
    return {k: z[key + k] for k in names if key + k in z.files}


def case_times_from_pilot(row):
    grid = sorted(int(k[2:]) for k in row if k.startswith("K_"))
    K = {t: float(row[f"K_{t}"]) for t in grid}
    sel = [t for t in grid if PILOT_RANGE[0] <= K[t] <= PILOT_RANGE[1]]
    if sel:
        below = [t for t in grid if t < min(sel)]
        if below:
            sel.append(max(below))
    return sorted(sel), K, grid


# ------------------------------------------------------------------- part 1 --
PATHS = {}


def log_parts(run):
    """The log of a run, cut where a run would be resumed (one part expected)."""
    path = PATHS.get("log") or TOP / "logs" / "E28" / f"E28_{run.name}.log"
    if not path.exists():
        return None, []
    lines = path.read_text().splitlines()
    cut = [0] + [i for i, l in enumerate(lines) if re.search(r"\] E28 run \S+ resumed", l)]
    return path, [lines[a:b] for a, b in zip(cut, cut[1:] + [len(lines)])]


def code_hashes(part):
    for l in part:
        m = re.search(r"\] code: (.*)", l)
        if m:
            return dict(re.findall(r"(\S+) ([0-9a-f]{16})", m.group(1)))
    return {}


def part_config(rep, run, cfg):
    c = cfg["config"]
    rep.item(c.get("TRANSFORMS") == {t: [SPEC[t]["q"], SPEC[t]["n"]] for t in ORDER},
             "1.1 config: transforms", str(c.get("TRANSFORMS")))
    rep.item(c.get("LAWS") == LAWS and c.get("REPRESENTATIONS") == PRESENTATIONS,
             "1.2 config: laws and presentations", f"{sum(len(v) for v in c['LAWS'].values())} laws, "
             f"{c.get('REPRESENTATIONS')}")
    rep.item(c.get("CELL_BITS") == CELL_BITS and c.get("DAC_BITS") == DAC_BITS,
             "1.3 config: 2-bit cells, 1-bit digits")
    g = c.get("GRID", [])
    ratios = [b / a for a, b in zip(g, g[1:])]
    per_decade = (len(g) - 1) / math.log10(g[-1] / g[0]) if len(g) > 1 else 0
    ok = len(g) == GRID_COUNT and g[0] == GRID_ENDS[0] and g[-1] == GRID_ENDS[1] and \
        max(ratios) / min(ratios) < 1.1 and min(ratios) > 1 and abs(per_decade - 5) < 0.5
    rep.item(ok, "1.4 config: log grid of 19 times from 25 to 100 000 t0, about five per decade",
             f"{len(g)} times, {per_decade:.2f} per decade, ratio {min(ratios):.3f} to {max(ratios):.3f}"
             if ratios else "empty")
    ok = c.get("PILOT_SEED") == PILOT_SEED and c.get("PILOT_INPUTS") == PILOT_INPUTS and \
        list(c.get("PILOT_RANGE", [])) == list(PILOT_RANGE)
    rep.item(ok, "1.5 config: pilot seed 28999, 256 inputs, mean K from 0.01 to 200")
    rep.item(c.get("INSTANCES") == INSTANCES and c.get("BATCH") == INPUTS,
             "1.6 config: instances and inputs per time", f"{c.get('INSTANCES')}, {c.get('BATCH')}")
    ok = c.get("FIRST_SEED") == FIRST_SEED and c.get("R0_INPUTS") == R0_INPUTS and \
        c.get("INPUT_SEED") == INPUT_SEED and c.get("BOOT_SEED") == BOOT_SEED
    rep.item(ok, "1.7 config: device seeds 28000 + 1000 t + k, input seed 281, bootstrap seed 282, G1 on "
             "4 inputs", f"FIRST_SEED {c.get('FIRST_SEED')}, INPUT_SEED {c.get('INPUT_SEED')}, BOOT_SEED "
             f"{c.get('BOOT_SEED')}, R0_INPUTS {c.get('R0_INPUTS')}")
    known = {"BATCH", "BOOT_SEED", "CELL_BITS", "DAC_BITS", "FIRST_SEED", "GRID", "INPUT_SEED", "INSTANCES",
             "LAWS", "PILOT_INPUTS", "PILOT_RANGE", "PILOT_SEED", "R0_INPUTS", "REPRESENTATIONS", "TRANSFORMS"}
    extra = sorted(set(c) - known)
    if extra:
        rep.note("in config.json and not in the protocol: " + ", ".join(f"{k} = {c[k]}" for k in extra))
    bad, missing = [], []
    for f, h in cfg["files"].items():
        p = TOP / f
        if not p.exists():
            missing.append(f)
        elif sha256(p) != h:
            bad.append(f)
    rep.item(not bad and not missing, "1.8 hashes of the files named in config.json",
             f"{len(cfg['files'])} files" + (f"; differ: {bad}" if bad else "") +
             (f"; missing: {missing}" if missing else ""))
    path, parts = log_parts(run)
    ok, detail = False, "no log"
    if parts:
        pairs = code_hashes(parts[-1])
        ok = bool(pairs) and set(pairs) == set(cfg["files"]) and \
            all(cfg["files"][f].startswith(h) for f, h in pairs.items())
        detail = f"{path.name}: {len(pairs)} hashes"
        off = sorted(f for f, h in pairs.items() if not cfg["files"].get(f, "").startswith(h))
        if off:
            detail += f"; not those of config.json: {off}"
        if len(parts) > 1:
            ok = False
            detail += f"; the log holds {len(parts)} runs"
    rep.item(ok, "1.9 the log names the files and hashes of config.json", detail)


# ------------------------------------------------------------------- part 2 --
def ntt_fips203(f, q=3329):
    """FIPS 203, Algorithm 9."""
    f = [int(v) % q for v in f]
    i, ln = 1, 128
    while ln >= 2:
        for start in range(0, 256, 2 * ln):
            zeta = pow(17, bitrev(i, 7), q)
            i += 1
            for j in range(start, start + ln):
                t = zeta * f[j + ln] % q
                f[j + ln] = (f[j] - t) % q
                f[j] = (f[j] + t) % q
        ln //= 2
    return f


def ntt_fips204(w, q=8380417):
    """FIPS 204, Algorithm 41."""
    w = [int(v) % q for v in w]
    m, ln = 0, 128
    while ln >= 1:
        start = 0
        while start < 256:
            m += 1
            z = pow(1753, bitrev(m, 8), q)
            for j in range(start, start + ln):
                t = z * w[j + ln] % q
                w[j + ln] = (w[j] - t) % q
                w[j] = (w[j] + t) % q
            start += 2 * ln
        ln //= 2
    return w


def part_matrices(rep, trs):
    rng = np.random.default_rng(MY_SEED)
    # ML-KEM: both halves of Algorithm 9 against the matrix of 128 points
    tr = trs["ML-KEM"]
    bad = 0
    tests = [np.eye(256, dtype=np.int64)[k] for k in range(256)] + \
            [rng.integers(0, tr.q, 256) for _ in range(50)]
    for f in tests:
        fh = np.array(ntt_fips203(f))
        bad += int((fh[0::2] != tr.exact(f[0::2][None])[0]).any() or
                   (fh[1::2] != tr.exact(f[1::2][None])[0]).any())
    o = order_of(17, tr.q)
    rep.item(bad == 0 and o == 256 and len(set(tr.g.tolist())) == 128,
             "2.1 ML-KEM: g_i = 17^(2 br7(i)+1) mod 3329 equals FIPS 203 Algorithm 9 (both halves)",
             f"{len(tests)} inputs, {bad} differ; order of 17 = {o}; 128 distinct points")
    tr = trs["ML-DSA"]
    bad = 0
    tests = [np.eye(256, dtype=np.int64)[k] for k in range(0, 256, 5)] + \
            [rng.integers(0, tr.q, 256) for _ in range(30)]
    for w in tests:
        bad += int((np.array(ntt_fips204(w)) != tr.exact(w[None])[0]).any())
    o = order_of(1753, tr.q)
    rep.item(bad == 0 and o == 512 and len(set(tr.g.tolist())) == 256,
             "2.2 ML-DSA: g_i = 1753^(2 br8(i)+1) mod 8380417 equals FIPS 204 Algorithm 41",
             f"{len(tests)} inputs, {bad} differ; order of 1753 = {o}; 256 distinct points")
    tr = trs["7681"]
    q, n = tr.q, tr.n
    o = order_of(ROOT_E1, q)
    Winv = inv(np.array([n]), q)[0] * powmod(tr.W.T, q - 2, q) % q        # n^-1 w^(-ij)
    eye_ok = bool(((Winv @ tr.W) % q == np.eye(n, dtype=np.int64)).all())
    conv_ok = True
    for _ in range(10):
        a, b = rng.integers(0, q, n), rng.integers(0, q, n)
        cyc = np.array([sum(int(a[j]) * int(b[(k - j) % n]) for j in range(n)) % q for k in range(n)])
        conv_ok &= bool((tr.exact(cyc[None])[0] == tr.exact(a[None])[0] * tr.exact(b[None])[0] % q).all())
    rep.item(o == n and eye_ok and conv_ok,
             "2.3 7681: y_i = sum_j w^(ij) x_j with w = 5685 (E1, E0.1)",
             f"order of w = {o}; inverse n^-1 w^(-ij) exact: {eye_ok}; cyclic convolution theorem "
             f"on 10 pairs: {conv_ok}")
    ok, det = True, []
    for t in ORDER:
        tr = trs[t]
        cw = tr.zr @ tr.W % tr.q
        want = np.zeros_like(cw)
        want[np.arange(4), np.arange(4)] = tr.n
        ok &= bool((cw == want).all())
        det.append(f"{t}: c_r W = {tr.n} e_r for r = 0..3")
    rep.item(ok, "2.4 references c_r[i] = g_i^(-r)", "; ".join(det))
    ok, det = True, []
    for t in ORDER:
        tr = trs[t]
        rec = sum(sl << (CELL_BITS * k) for k, sl in enumerate(tr.slices))
        rowmax = max(int(sl.sum(axis=1).max()) for sl in tr.slices)
        good = (tr.q.bit_length() == SPEC[t]["bits"] and -(-tr.W_bits // CELL_BITS) == SPEC[t]["slices"]
                and bool((rec == tr.W).all()) and all(int(sl.max()) <= 3 for sl in tr.slices)
                and rowmax <= (1 << tr.adc) - 1 and tr.adc == CONVERTER_BITS[t])
        ok &= good
        det.append(f"{t}: {tr.W_bits} bits, {tr.S} slices, converter {tr.adc} bits "
                   f"(largest column sum {rowmax}, bound {tr.n * 3})")
    rep.item(ok, "2.5 slices, bits and converter (7, 6, 12 slices; 13, 12, 23 bits; converters of 10, 9, "
             "10 bits)", "; ".join(det))
    ok, det = True, []
    for case in CASES:
        t, law, rp = case
        tr = trs[t]
        D = digits_per_pass(t, law, rp)
        al = Alphabet(tr, D)
        full = Alphabet(tr, tr.W_bits)
        good = al.values.size == 2 * len(al.exps) and bool(full.inA[al.values].all())
        if rp == "residue":
            good &= al.values.size == 2 * (2 * (tr.S - 1) + tr.W_bits)
        ok &= good
        det.append(f"{case_name(case)} {D} digits |A| {al.values.size}")
    rep.item(ok, "2.6 alphabet of every case (residue: all digits; sign split: the b digits of the law)",
             "; ".join(det[i] for i in range(0, len(det))))


def bit_list(v):
    """The set bits of v, runs written a-b."""
    bits = [b for b in range(v.bit_length()) if v >> b & 1]
    out, i = [], 0
    while i < len(bits):
        j = i
        while j + 1 < len(bits) and bits[j + 1] == bits[j] + 1:
            j += 1
        out.append(f"{bits[i]}" if i == j else f"{bits[i]}-{bits[j]}")
        i = j + 1
    return ",".join(out)


def part_top_bits(rep, trs):
    """The Why: every small negative input -k = q - k carries the bits of q - 1
    above its lowest one (10 to 12 for 7681; 10 and 11 for 3329; 14 to 22 for
    8 380 417); -1 carries that lowest bit as well (9, 8, 13), and -2, -3, ...
    carry low bits in its place. The digits equal for every negative input give
    equal column sums, and the output takes the sum of their values, which lies
    in A + A and not in A."""
    above = {"7681": [10, 11, 12], "ML-KEM": [10, 11], "ML-DSA": list(range(14, 23))}
    lowest = {"7681": 9, "ML-KEM": 8, "ML-DSA": 13}
    ok, det = True, []
    for t in ORDER:
        q = SPEC[t]["q"]
        bits = [b for b in range(q.bit_length()) if (q - 1) >> b & 1]
        low = bits[0]
        small = max(law_max(t, law) for law in LAWS[t] if law != "uniform" and not law.startswith("uniform(2^"))
        good = bits[1:] == above[t] and low == lowest[t]
        good &= all(all((q - k) >> b & 1 for b in bits[1:]) for k in range(1, small + 1))
        good &= all(not (q - k) >> low & 1 and (q - k) % (1 << low) > 0 for k in range(2, small + 1))
        # the sum of the values of the equal digits, on every slice
        al = Alphabet(trs[t], SPEC[t]["bits"])
        sums = [sum(pow(2, CELL_BITS * sl + d, q) for d in bits[1:]) % q for sl in range(SPEC[t]["slices"])]
        in_aa = [bool(al.inAA[v]) and not bool(al.inA[v]) for v in sums]
        good &= all(in_aa)
        ok &= good
        det.append(f"{t}: q - 1 bits {bit_list(q - 1)}, q - 2 bits {bit_list(q - 2)}, q - {small} bits "
                   f"{bit_list(q - small)}; the sum over bits {bit_list(sum(1 << b for b in bits[1:]))} lies in A + A "
                   f"and not in A on {sum(in_aa)} of {len(sums)} slices")
    rep.item(ok, "2.8 the bits of small negative inputs and the sums of the equal digits, as in the Why",
             "; ".join(det))


def part_alphabet_records(rep, trs, z, cases_present):
    """Single errors in the records: located at a point, and their flags 'in A'
    and 'in A or A + A' agree with the alphabet of the case."""
    bad_loc, bad_a, bad_aa, singles, det, narrow = 0, 0, 0, 0, [], 0
    for case in cases_present:
        t, law, rp = case
        tr = trs[t]
        al = Alphabet(tr, digits_per_pass(t, law, rp))
        full = Alphabet(tr, tr.W_bits)
        key = "|".join(case) + "|"
        w = z[key + "weight"]
        m = w == 1
        s = [z[key + f"s{r}"][m].astype(np.int64) for r in range(4)]
        ok4, _ = one_error(tr, s, 4)
        in_a, in_aa = z[key + "in_A"][m], z[key + "in_AA"][m]
        ba = int((in_a != al.inA[s[0]]).sum())
        baa = int((in_aa != al.inAA[s[0]]).sum())
        narrow += int((full.inAA[s[0]] & ~al.inAA[s[0]]).sum())
        bad_loc += int((~ok4).sum())
        bad_a += ba
        bad_aa += baa
        singles += int(m.sum())
        if ba or baa:
            det.append(f"{case_name(case)}: {ba} 'in A' and {baa} 'in A or A + A' flags disagree")
    rep.item(bad_loc == 0 and bad_a == 0 and bad_aa == 0,
             "2.7 single errors of the records against the alphabet of their case",
             f"{singles} outputs with one wrong coefficient; not at a point {bad_loc}; flags disagree "
             f"{bad_a} (A), {bad_aa} (A or A + A); {narrow} of them have a value in A or A + A of the "
             f"residue alphabet but not of their sign split, and are marked by the narrower one"
             + ("; " + "; ".join(det) if det else ""))


# ------------------------------------------------------------------- part 3 --
def part_pilot(rep, trs, pilot, by_time, z, simulate_pilot=True):
    rows = {(r["transform"], r["law"], r["representation"]): r for r in pilot}
    bad, det, times = [], [], {}
    for case in CASES:
        r = rows.get(case)
        if r is None:
            bad.append(f"{case_name(case)} missing")
            continue
        sel, K, grid = case_times_from_pilot(r)
        times[case] = sel
        # a printed value at the edge of the range would leave the rule open
        edge = [t for t in grid if K[t] > 0 and
                any(abs(K[t] - b) <= 0.5 * 10 ** (math.floor(math.log10(K[t])) - 2) for b in PILOT_RANGE)]
        stated = [int(v) for v in r["times"].split()]
        tb = sorted(int(x["tau"]) for x in by_time if (x["transform"], x["law"], x["representation"]) == case)
        tr_ = sorted(np.unique(z["|".join(case) + "|tau"]).tolist()) if z is not None else tb
        if stated != sel or tb != sel or tr_ != sel or edge:
            bad.append(f"{case_name(case)}: rule {sel}, pilot.csv {stated}, by_time {tb}, records {tr_}"
                       + (f", edge {edge}" if edge else ""))
    rep.item(not bad, "3.1 times of every case: mean K of the pilot from 0.01 to 200 and one time below",
             f"{len(CASES)} cases" + ("; " + "; ".join(bad) if bad else "; pilot.csv, by_time.csv and the "
                                      "records agree with the rule"))
    if not simulate_pilot:
        return times
    # the pilot again, from its device seed and its input seed, at the times that
    # decide the rule (the time below, the first and the last taken, the next
    # above) and two more
    det, n, nbad = [], 0, 0
    for case in CASES:
        t, law, rp = case
        r = rows.get(case)
        if r is None:
            continue
        tr = trs[t]
        sel, K, grid = case_times_from_pilot(r)
        taken = [g for g in grid if PILOT_RANGE[0] <= K[g] <= PILOT_RANGE[1]]
        pick = set(sel[:1])
        if taken:
            pick |= {taken[0], taken[-1]}
            above = [g for g in grid if g > taken[-1]]
            if above:
                pick.add(above[0])
        inside = [g for g in grid if 1 <= K[g] <= 300]
        if inside:
            pick |= {inside[0], inside[len(inside) // 2]}
        nu = device(tr, PILOT_SEED)
        al = Alphabet(tr, digits_per_pass(t, law, rp))
        x = pilot_inputs(tr, law)
        for g in sorted(pick):
            k = simulate(tr, nu, law, rp, float(g), x, al)["K"].mean()
            n += 1
            good = agrees(r[f"K_{g}"], float(k), sig=3)
            nbad += not good
            if not good:
                det.append(f"{case_name(case)} {g}: pilot.csv {r[f'K_{g}']}, mine {k:.4g}")
    rep.item(n > 0 and nbad == 0, "3.2 the pilot rebuilt from its seeds (device 28999, inputs default_rng((28999, "
             "t))) at the times that decide the rule and two more",
             f"{n} case-times, {n - nbad} equal to the three digits of pilot.csv"
             + ("; " + "; ".join(det[:6]) if det else ""))
    return times


# ------------------------------------------------------------------- part 4 --
FIELDS = ["K", "weight", "in_A", "in_AA", "s0", "s1", "s2", "s3"] + [f"outcome_{r}" for r in range(7)]
WHOLE = [("7681", "CBD(2)", "sign split"), ("ML-KEM", "CBD(2)", "sign split"), ("ML-DSA", "uniform(2)", "sign split")]


def rebuild(tr, nu, case, tau, x, al, inner_bad):
    """My outputs for the inputs x: the fields of the records, from my converter
    and, for the outcomes, from my decoders against the true errors."""
    t, law, rp = case
    sim = simulate(tr, nu, law, rp, float(tau), x, al)
    st = sim["stats"]
    if not (st["slicing_ok"] and st["reference_ok"]) or st["clipped"] or st["outside"]:
        inner_bad.append(f"{case_name(case)} {tau}: slicing {st['slicing_ok']}, reference side "
                         f"{st['reference_ok']}, clipped {st['clipped']}, one-level events outside A "
                         f"{st['outside']}")
    out = {"K": sim["K"], "weight": sim["weight"], "in_A": sim["in_A"], "in_AA": sim["in_AA"]}
    for r in range(4):
        out[f"s{r}"] = sim["s"][r]
    for r, (v, c, corr) in enumerate(decode(tr, al, list(sim["s"]))):
        true = outcome_from_error(v, c, corr, sim["e"])
        inferred = outcome_from_records(v, c, sim["weight"], sim["in_A"], r)
        if (true != inferred).any():
            inner_bad.append(f"{case_name(case)} {tau} rule {r}: inference differs on {(true != inferred).sum()}")
        out[f"outcome_{r}"] = true
    return out, st


def compare_outputs(mine, rec, idx):
    """Outputs of mine that differ from the records at the rows idx, per field."""
    bad = np.zeros(idx.size, dtype=bool)
    fields = []
    for f in FIELDS:
        d = np.asarray(mine[f]).astype(np.int64) != rec[f][idx].astype(np.int64)
        if d.any():
            fields.append(f)
        bad |= d
    return bad, fields


def part_sample(rep, trs, z, by_time, times):
    """Outputs rebuilt one by one, from the device seeds and the input seeds of
    the protocol, against the records."""
    bt = {(r["transform"], r["law"], r["representation"], int(r["tau"])): r for r in by_time}
    inner_bad, diff, events_info = [], [], []
    n_out, n_bad, n_with_events = 0, 0, 0
    control, sums_bad, sums_n = [], [], 0
    for case in CASES:
        t, law, rp = case
        tr = trs[t]
        al = Alphabet(tr, digits_per_pass(t, law, rp))
        rec = load_case(z, case)
        I = INSTANCES[t]
        tl = times.get(case, [])
        meanK = {tau: float(bt[case + (tau,)]["mean_K"]) for tau in tl if case + (tau,) in bt}
        pick = sorted({min(meanK, key=lambda u: abs(math.log(max(meanK[u], 1e-9) / target)))
                       for target in (0.5, 5, 50)})
        NB = 256 if t != "ML-DSA" else 128
        whole = case in WHOLE
        mid = pick[len(pick) // 2]
        ks = [0, I - 1] + ([1] if whole else [])
        nus = {k: device(tr, instance_seed(t, k)) for k in ks}
        for k in ks:
            for j, tau in enumerate(tl):
                if not (tau in pick or (whole and k == 1)):
                    continue
                x = protocol_inputs(tr, law, k, j)
                full = (whole and k == 1) or (k == 0 and tau == mid)
                nb = x.shape[0] if full else NB
                mine, st = rebuild(tr, nus[k], case, tau, x[:nb], al, inner_bad)
                idx = np.flatnonzero((rec["instance"] == k) & (rec["tau"] == tau))[:nb]
                bad, fields = compare_outputs(mine, rec, idx)
                n_out += nb
                n_bad += int(bad.sum())
                n_with_events += int((mine["K"] > 0).sum())
                if bad.any():
                    diff.append(f"{case_name(case)} k={k} {tau}: {bad.sum()} of {nb} ({', '.join(fields)})")
                if full:
                    # the sums of the instance and time: events, over one level, outside A, by digit
                    at = k * len(tl) + j
                    mine_s = [st["events"], st["over"], st["outside"]]
                    theirs = [int(rec["events"][at]), int(rec["over_one_level"][at]), int(rec["outside_A"][at])]
                    good = mine_s == theirs
                    if "events_by_digit" in rec:
                        # the digits of the residue (13, 12, 23), zero beyond the digits of a sign split
                        pad = np.zeros(tr.W_bits, dtype=np.int64)
                        pad[:st["per_digit"].size] = st["per_digit"]
                        good &= rec["events_by_digit"][at].tolist() == pad.tolist()
                    else:
                        good = False
                    sums_n += 1
                    if not good:
                        sums_bad.append(f"{case_name(case)} k={k} {tau}: mine {mine_s} "
                                        f"{st['per_digit'].tolist()}, records {theirs}")
                if tau in pick and k == 0:
                    events_info.append((case, tau, st, nb))
                # the same inputs through the device of another instance
                if tau == pick[len(pick) // 2] and k == 0 and law == LAWS[t][0] and rp == "residue":
                    other, _ = rebuild(tr, nus[I - 1], case, tau, x[:nb], al, [])
                    obad, _ = compare_outputs(other, rec, idx)
                    ev = (other["K"] > 0) | (rec["K"][idx] > 0)
                    control.append((t, case_name(case), tau, int((~obad & ev).sum()), int(ev.sum())))
    rep.item(not inner_bad, "4.1 my simulation: slicing, reference side, converter range, one-level events in A, "
             "decoders against the true errors",
             f"{n_out} rebuilt outputs; my outcome from (weight, in A, syndromes) equals the outcome from the "
             f"true error for every rule" + ("; " + "; ".join(inner_bad[:5]) if inner_bad else ""))
    rep.item(n_bad == 0 and n_out > 0,
             "4.2 outputs rebuilt one by one from the seeds of the protocol equal the records",
             f"{n_out} outputs ({n_with_events} with events): every case at instance 0 and the last instance "
             f"at three of its times (the first {256} inputs, {128} for ML-DSA, and all inputs of instance 0 at "
             f"the middle time), and every output of instance 1 "
             f"of {', '.join(case_name(c) for c in WHOLE)}; fields K, weight, in A, in A or A + A, s0 to s3 and "
             f"the outcome of each rule; {n_bad} differ" + ("; " + "; ".join(diff[:6]) if diff else ""))
    rep.item(not sums_bad and sums_n > 0,
             "4.3 events, events over one level and outside A and events by digit of every instance and time "
             "rebuilt in full equal the records", f"{sums_n} instance-times (instance 0 at the middle one of the "
             f"three times of every case, and the whole instances above)" + ("; " + "; ".join(sums_bad[:4])
                                                                             if sums_bad else ""))
    rep.item(len(control) == len(ORDER) and all(e > 0 and same < 0.5 * e for *_, same, e in control),
             "4.4 the comparison tells devices apart",
             "the inputs of instance 0 through the device of the last instance: outputs with events equal to "
             "the records " + "; ".join(f"{c} {tau} t0: {same} of {e}" for _, c, tau, same, e in control))
    for case, tau, st, nb in events_info:
        if case == ("7681", "CBD(2)", "residue"):
            pd = st["per_digit"]
            rep.note(f"7681 CBD(2) residue at {tau} t0 (instance 0, {nb} inputs): events at digits "
                     f"{[d for d in range(pd.size) if pd[d]]}, {pd[1:9].sum()} of {pd.sum()} at digits 1 to 8; "
                     f"{st['wrong_outside_A']} of {st['wrong_coefficients']} wrong coefficients outside A")
    return events_info


# ------------------------------------------------------------------- part 5 --
def boot_band(num, den, rng):
    """Percentile bootstrap over instances of sum(num)/sum(den): my 95 % interval
    and the bands in which an independent estimate of each end may fall."""
    I = num.size
    wts = rng.multinomial(I, np.full(I, 1.0 / I), size=REPLICATES)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = (wts @ num) / (wts @ den)
    r = r[np.isfinite(r)]
    if r.size == 0:
        return (math.nan,) * 6
    q = np.quantile(r, [0.0125, 0.025, 0.0375, 0.9625, 0.975, 0.9875])
    return tuple(q)


GROUPS = ["conversions and counts (wrong outputs, silent per reference, accepted wrong per rule)",
          "mean K, wrong share, mean weight, shares in A and in A or A + A",
          "misses of each reference alone times q",
          "repaired shares of every rule",
          "shares of events over one level and outside A"]


def column_group(col):
    if col in ("conversions", "wrong_outputs") or col.startswith(("silent_", "accepted_wrong_")):
        return GROUPS[0]
    if col.startswith("miss_"):
        return GROUPS[2]
    if col.startswith("repaired_"):
        return GROUPS[3]
    if col in ("over_one_level", "outside_A"):
        return GROUPS[4]
    return GROUPS[1]


def boot_exact(num, den):
    """The bootstrap of the protocol: default_rng(282).integers(0, n, (4000, n))
    drawn anew for every interval, n the instances, and the 2.5 % and 97.5 %
    quantiles of sum(num)/sum(den)."""
    I = num.size
    idx = np.random.default_rng(BOOT_SEED).integers(0, I, size=(REPLICATES, I))
    with np.errstate(invalid="ignore", divide="ignore"):
        r = num[idx].sum(axis=1) / den[idx].sum(axis=1)
    return np.nanpercentile(r, [2.5, 97.5])


def in_band(text, lo, hi):
    if text == "":
        return math.isnan(lo)
    p = float(text)
    pad = 0.5 * 10 ** (math.floor(math.log10(abs(p))) - 2) if p else 0.0
    return lo - pad - 1e-12 <= p <= hi + pad + 1e-12


def part_records(rep, trs, z, by_time, pooled, times, cfg, conv_rows, run=None, by_digit=None):
    rng = np.random.default_rng(MY_SEED + 3)
    by_digit = by_digit or []
    ebd = {(r["transform"], r["law"], r["representation"], r["tau"]): r for r in by_digit}
    named = ["transform", "law", "representation", "tau", "events"]
    ebd_col = next((c for c in (by_digit[0].keys() if by_digit else []) if c not in named), None)
    ebd_n, ebd_bad = [0], []
    bt = {(r["transform"], r["law"], r["representation"], r["tau"]): r for r in by_time}
    pl = {(r["transform"], r["law"], r["representation"]): r for r in pooled}
    struct_bad, dec_bad, cmp_bad, boot_bad, ev_bad = [], [], {}, [], []
    g2_bad, g3_bad, g4_bad = [], [], []
    rule2_cross = [0, 0]
    totals = dict(outputs=0, wrong=0, decoded=0)
    cells = {}
    rows_ev, rows_ev_inst0 = 0, 0
    exact_n, exact_bad = 0, []
    cp_n, cp_bad = 0, []
    files_n, files_bad = 0, []
    has_files = run is not None and (run / "partial").is_dir()      # only on the machine of the run
    info = {"inst0": {}, "miss0": {}, "outside": 0, "silent": 0, "meanK": {}, "single_rejected_1": 0,
            "singles": 0, "single_outside_AA": 0, "w3_in_A": 0, "w3_in_A_wrong5": 0, "w3up": 0, "w3up_acc5": 0,
            "rep": {}, "wrong": {},
            "accepted_5": 0}
    for case in CASES:
        t, law, rp = case
        tr = trs[t]
        al = Alphabet(tr, digits_per_pass(t, law, rp))
        rec = load_case(z, case)
        I, B = INSTANCES[t], INPUTS[t]
        tl = times.get(case, [])
        nt = len(tl)
        tau, inst = rec["tau"].astype(np.int64), rec["instance"].astype(np.int64)
        w = rec["weight"].astype(np.int64)
        K = rec["K"].astype(np.int64)
        in_a, in_aa = rec["in_A"], rec["in_AA"]
        s = [rec[f"s{r}"].astype(np.int64) for r in range(4)]
        out = [rec[f"outcome_{r}"] for r in range(7)]
        N = w.size
        totals["outputs"] += N
        # structure of the records
        tix = np.searchsorted(np.array(tl), tau)
        cnt = np.bincount(inst * nt + tix, minlength=I * nt) if nt else np.array([])
        ok = N == I * B * nt and nt > 0 and bool((cnt == B).all()) and set(np.unique(inst)) == set(range(I))
        ok &= bool((w <= K).all())
        ok &= bool(all(((x >= 0) & (x < tr.q)).all() for x in s))
        if not ok:
            struct_bad.append(case_name(case))
        evsum = np.bincount(inst * nt + tix, weights=K, minlength=I * nt).astype(np.int64)
        ev, o1, oa = rec["events"].astype(np.int64), rec["over_one_level"], rec["outside_A"]
        if ev.size != I * nt or not (ev == evsum).all() or (oa > o1).any() or (o1 > ev).any():
            ev_bad.append(case_name(case))
        D = tr.W_bits                    # the digits of the residue; a sign split uses the first b
        bd = rec.get("events_by_digit")
        if bd is None or bd.shape != (I * nt, D) or not (bd.sum(axis=1) == ev).all() or (bd < 0).any() or \
                (bd[:, digits_per_pass(t, law, rp):] != 0).any():
            ev_bad.append(f"{case_name(case)} by digit")
        else:
            # events_by_digit.csv: per case and time, summed over the instances
            for j, tt in enumerate(tl):
                row = ebd.get(case + (str(tt),))
                sums = bd.reshape(I, nt, D)[:, j].sum(axis=0)
                ebd_n[0] += 1
                if row is None:
                    ebd_bad.append(f"{case_name(case)} {tt}: row missing")
                    continue
                got = [int(v) for v in row[ebd_col].split()]
                if int(row["events"]) != int(ev.reshape(I, nt)[:, j].sum()) or got != sums.tolist():
                    ebd_bad.append(f"{case_name(case)} {tt}: table {row['events']} [{row[ebd_col]}], records "
                                   f"{int(ev.reshape(I, nt)[:, j].sum())} {sums.tolist()}")
        # the records of the case are its instance files of partial/, joined in instance order
        names = sorted((run / "partial").glob(f"{t}_{law}_{rp.replace(' ', '_')}_*.npz")) if run else []
        if not has_files:
            pass
        elif len(names) != I:
            files_bad.append(f"{case_name(case)}: {len(names)} files")
        else:
            files_n += I
            pf = [np.load(f) for f in names]
            for f in rec:
                joined = np.concatenate([x[f] for x in pf])
                if joined.shape != rec[f].shape or not (joined == rec[f]).all():
                    files_bad.append(f"{case_name(case)} {f}")
            del pf
        # decode every output again
        dec = decode(tr, al, s)
        totals["decoded"] += N
        for r, (v, c, _) in enumerate(dec):
            mine = outcome_from_records(v, c, w, in_a, r)
            nbad = int((mine != out[r]).sum())
            if nbad:
                dec_bad.append(f"{case_name(case)} rule {r}: {nbad}")
        # rule 2 by the coordinate search of the protocol on a sample
        cand = np.flatnonzero((s[0] | s[1] | s[2]) != 0)
        if cand.size:
            pick = rng.choice(cand, size=min(2000, cand.size), replace=False)
            c1, _ = pairs_in_A(tr, al, s[0][pick], s[1][pick], s[2][pick])
            c2 = pairs_in_A_by_coordinate(tr, al, s[0][pick], s[1][pick], s[2][pick])
            ok1, _ = one_error(tr, [x[pick] for x in s], 3)
            rule2_cross[0] += pick.size
            rule2_cross[1] += int(((c1 != c2) & ~ok1).sum())
        # gates from the records
        wrong = w > 0
        totals["wrong"] += int(wrong.sum())
        allzero = (s[0] == 0) & (s[1] == 0) & (s[2] == 0) & (s[3] == 0)
        for r in range(7):
            if ((~wrong) & (out[r] != CORRECT)).any() or (out[r] == FALSE_ALARM).any():
                g2_bad.append(f"{case_name(case)} rule {r}")
            single = w == 1
            allowed = (out[r][single] == REPAIRED) | ((r == 1) & (out[r][single] == REJECTED))
            if not allowed.all():
                g2_bad.append(f"{case_name(case)} rule {r}: {(~allowed).sum()} single errors")
            if (wrong & (out[r] == SILENT)).any():
                g3_bad.append(f"{case_name(case)} rule {r}")
        if ((~wrong) & ~allzero).any() or (wrong & allzero).any():
            g3_bad.append(f"{case_name(case)}: syndromes and weight disagree")
        if ((w == 3) & in_a & (out[5] == WRONG_REPAIR)).any():
            g4_bad.append(case_name(case))
        # the tables
        conv = conversions(t, law, rp)
        groups = [(str(tt), tau == tt, tix == j) for j, tt in enumerate(tl)] + [("all", None, None)]
        ev2 = ev.reshape(I, nt) if ev.size == I * nt else None
        o12 = o1.reshape(I, nt) if o1.size == I * nt else None
        oa2 = oa.reshape(I, nt) if oa.size == I * nt else None
        for label, m, col in groups:
            row = bt.get(case + (label,)) if label != "all" else pl.get(case)
            if row is None:
                cmp_bad.append(f"{case_name(case)} {label}: row missing")
                continue
            if m is None:
                m = np.ones(N, dtype=bool)
                e_sum, o_sum, a_sum = ev.sum(), o1.sum(), oa.sum()
            else:
                j = tl.index(int(label))
                e_sum, o_sum, a_sum = ev2[:, j].sum(), o12[:, j].sum(), oa2[:, j].sum()
            wm = wrong[m]
            nw = int(wm.sum())
            mine = {"conversions": (conv, "int"), "mean_K": (K[m].mean(), ("sig", 4)),
                    "over_one_level": (o_sum / e_sum if e_sum else math.nan, ("sig", 3)),
                    "outside_A": (a_sum / e_sum if e_sum else math.nan, ("sig", 3)),
                    "wrong_outputs": (nw, "int"), "wrong_share": (nw / m.sum(), ("dec", 4)),
                    "mean_weight": (w[m][wm].mean() if nw else math.nan, ("sig", 3)),
                    "all_wrong_in_A": ((in_a[m] & wm).sum() / nw if nw else math.nan, ("dec", 4)),
                    "all_wrong_in_A_or_AA": ((in_aa[m] & wm).sum() / nw if nw else math.nan, ("dec", 4))}
            per_inst_wrong = np.bincount(inst[m][wm], minlength=I).astype(float)
            for r in range(4):
                miss = wm & (s[r][m] == 0)
                nm = int(miss.sum())
                mine[f"silent_s{r}"] = (nm, "int")
                mine[f"miss_s{r}_times_q"] = (nm / nw * tr.q if nw else math.nan, ("sig", 3))
                per_inst_miss = np.bincount(inst[m][miss], minlength=I).astype(float)
                if r == 0 and label != "all":
                    info["miss0"][case + (int(label),)] = (nm, nw)
                if nw and nm:
                    b = boot_band(per_inst_miss, per_inst_wrong, rng)
                    lo_ok = in_band(row[f"lo_s{r}"], b[0] * tr.q, b[2] * tr.q)
                    hi_ok = in_band(row[f"hi_s{r}"], b[3] * tr.q, b[5] * tr.q)
                    ex = boot_exact(per_inst_miss, per_inst_wrong) * tr.q
                    exact_n += 1
                    if not (agrees(row[f"lo_s{r}"], float(ex[0]), sig=3) and
                            agrees(row[f"hi_s{r}"], float(ex[1]), sig=3)):
                        exact_bad.append(f"{case_name(case)} {label} s{r}: table {row[f'lo_s{r}']} to "
                                         f"{row[f'hi_s{r}']}, seed 282 {ex[0]:.3g} to {ex[1]:.3g}")
                else:
                    b = (math.nan,) * 6
                    lo_ok, hi_ok = True, True
                    if nw:
                        cp_n += 1
                        lim = (1 - 0.05 ** (1 / nw)) * tr.q
                        if not (row[f"lo_s{r}"] == "0" and agrees(row[f"hi_s{r}"], lim, sig=3)):
                            cp_bad.append(f"{case_name(case)} {label} s{r}: table {row[f'lo_s{r}']} to "
                                          f"{row[f'hi_s{r}']}, one-sided limit 0 to {lim:.3g}")
                if not (lo_ok and hi_ok):
                    boot_bad.append(f"{case_name(case)} {label} s{r}: run {row[f'lo_s{r}']} to "
                                    f"{row[f'hi_s{r}']}, mine {b[1] * tr.q:.3g} to {b[4] * tr.q:.3g}")
            for r in range(7):
                o = out[r][m]
                mine[f"repaired_{r}"] = ((o == REPAIRED).sum() / nw if nw else math.nan, ("dec", 4))
                mine[f"accepted_wrong_{r}"] = (int(((o == SILENT) | (o == WRONG_REPAIR)).sum()), "int")
            for colname, (val, kind) in mine.items():
                group = column_group(colname)
                cells[group] = cells.get(group, 0) + 1
                text = row.get(colname)
                if kind == "int":
                    good = text is not None and text != "" and int(float(text)) == int(val)
                elif kind[0] == "sig":
                    good = agrees(text, float(val), sig=kind[1])
                else:
                    good = agrees(text, float(val), dec=kind[1])
                if not good:
                    cmp_bad.setdefault(group, []).append(
                        f"{case_name(case)} {label} {colname}: table {text!r}, records "
                        f"{val if kind == 'int' else format(float(val), '.4g')}")
            if label != "all":
                # the share of instance 0 alone, to tell how a table was made
                e0, o0, a0 = ev2[0, j], o12[0, j], oa2[0, j]
                rows_ev += 1
                rows_ev_inst0 += agrees(row["over_one_level"], o0 / e0 if e0 else math.nan, sig=3) and \
                    agrees(row["outside_A"], a0 / e0 if e0 else math.nan, sig=3)
                info["inst0"][case + (label,)] = (o0 / e0 if e0 else math.nan, a0 / e0 if e0 else math.nan)
        info["outside"] += int(oa.sum())
        info["single_rejected_1"] += int(((w == 1) & (out[1] == REJECTED)).sum())
        info["singles"] += int((w == 1).sum())
        info["single_outside_AA"] += int(((w == 1) & ~in_aa).sum())
        info["w3_in_A"] += int(((w == 3) & in_a).sum())
        info["w3_in_A_wrong5"] += int(((w == 3) & in_a & (out[5] == WRONG_REPAIR)).sum())
        info["w3up"] += int((w >= 3).sum())
        info["w3up_acc5"] += int(((w >= 3) & ((out[5] == SILENT) | (out[5] == WRONG_REPAIR))).sum())
        info["wrong"][case] = int(wrong.sum())
        for j, tt in enumerate(tl):
            mt = tau == tt
            nwt = int((wrong & mt).sum())
            info["rep"][case + (tt,)] = [int(((out[r] == REPAIRED) & mt).sum()) / nwt if nwt else math.nan
                                         for r in range(7)]
        info["accepted_5"] += int((wrong & ((out[5] == SILENT) | (out[5] == WRONG_REPAIR))).sum())
        for j, tt in enumerate(tl):
            info["meanK"][case + (tt,)] = float(K[tau == tt].mean())
        info["silent"] += int(sum((wrong & (o == SILENT)).sum() for o in out))
        del rec, dec, s, out
    rep.item(not struct_bad, "5.1 records: one record per instance, time and input; weight <= K; "
             "syndromes are residues", f"{len(CASES)} cases, {totals['outputs']} outputs"
             + (f"; bad: {struct_bad}" if struct_bad else ""))
    rep.item(not ev_bad, "5.2 records: events per instance and time are the sums of K and of the events by "
             "digit; outside A <= over one level <= events", "events, over_one_level, outside_A, events_by_digit "
             "in instance-major order; events by digit over the digits of the residue, zero beyond the digits of "
             "a sign split"
             + (f"; bad: {ev_bad}" if ev_bad else ""))
    rep.item(not ebd_bad and ebd_n[0] > 0 and ebd_col is not None and len(ebd) == ebd_n[0],
             "5.3 events_by_digit.csv recounted from the records (events, and by digit over both passes)",
             f"{ebd_n[0]} case-times, column {ebd_col!r}; {len(ebd_bad)} differ"
             + ("; " + "; ".join(ebd_bad[:6]) if ebd_bad else "")
             + (f"; the table has {len(ebd)} rows" if len(ebd) != ebd_n[0] else ""))
    rep.item(not dec_bad, "5.4 every output decoded again by my decoders: the outcome of each rule equals "
             "the records", f"{totals['decoded']} outputs x 7 rules" + ("; " + "; ".join(dec_bad[:8])
                                                                        if dec_bad else ""))
    rep.item(rule2_cross[1] == 0, "5.5 rule 2: my value-pair search equals the search over the second "
             "coordinate of the protocol", f"{rule2_cross[0]} outputs, {rule2_cross[1]} differ")
    for num, group in enumerate(GROUPS):
        bad = cmp_bad.get(group, [])
        nb = len(bad)
        detail = f"{cells.get(group, 0)} cells of by_time.csv and pooled.csv; {nb} differ" + \
            ("; " + "; ".join(bad[:10]) if bad else "") + (f"; ... {nb - 10} more" if nb > 10 else "")
        if group == GROUPS[-1] and nb:
            detail += (f"; the shares of instance 0 alone give {rows_ev_inst0} of the {rows_ev} by-time rows "
                       f"of the table (blank where instance 0 has no event), the pooled rows follow all "
                       f"instances")
        rep.item(nb == 0, f"5.{6 + num} recounted from the records: {group}", detail)
    rep.item(not boot_bad, "5.11 bootstrap intervals of the misses times q (4000 replicates over instances; "
             "each end within my 1.25 % to 3.75 % or 96.25 % to 98.75 % quantiles, my own seed)",
             f"{len(boot_bad)} intervals outside" + ("; " + "; ".join(boot_bad[:6]) if boot_bad else ""))
    rep.item(not exact_bad and exact_n > 0, "5.12 the same intervals with the bootstrap seed 282 of the protocol",
             f"{exact_n} intervals with misses, {exact_n - len(exact_bad)} equal to the printed digits"
             + ("; " + "; ".join(exact_bad[:6]) if exact_bad else ""))
    rep.item(not cp_bad and cp_n > 0, "5.13 counts of 0: lo 0 and hi the one-sided 95 % upper limit "
             "(1 - 0.05^(1/m)) q, m the wrong outputs", f"{cp_n} intervals, {cp_n - len(cp_bad)} equal to the "
             f"printed digits" + ("; " + "; ".join(cp_bad[:6]) if cp_bad else ""))
    gates = cfg.get("gates", {})
    g1_bad = []
    cl = {(r["transform"], r["law"], r["representation"]): r for r in conv_rows}
    for case in CASES:
        r = cl.get(case)
        if r is None or int(r["differ"]) != 0 or int(r["inputs_compared"]) != R0_INPUTS * len(times.get(case, [])):
            g1_bad.append(case_name(case))
    mine = {"G1_trace_model_equals_converter_level": not g1_bad,
            "G2_no_false_alarm_single_errors_repaired": not g2_bad,
            "G3_no_wrong_output_clean": not g3_bad,
            "G4_rule_5_never_wrong_on_three_in_A": not g4_bad}
    det = {"G1": g1_bad, "G2": g2_bad, "G3": g3_bad, "G4": g4_bad}
    for num, (k, v) in enumerate(mine.items()):
        g = k[:2]
        stated = gates.get(k)
        rep.item(v and stated is True, f"5.{14 + num} {g} from the tables and records",
                 f"mine {'holds' if v else 'fails'}, config.json {stated}"
                 + (f"; {det[g][:4]}" if det[g] else "")
                 + ("; converter_level.csv: 4 inputs per time, none differs" if g == "G1" and v else ""))
    if has_files:
        rep.item(not files_bad and files_n == sum(INSTANCES[c[0]] for c in CASES),
                 "5.18 the records are the instance files of partial/, joined in instance order",
                 f"{files_n} files, every field equal" if not files_bad else "; ".join(files_bad[:6]))
    else:
        rep.note("5.18 not checked: the instance files of partial/ stay with the machine of the run; the records hold the same fields")
    return info


def parse_log_table(lines, start):
    """A table of the log after the line `start`: right-aligned columns that end
    where their header ends."""
    head = lines[start + 1].split("] ", 1)[1]
    names = [(m.group(0), m.end()) for m in re.finditer(r"\S+", head)]
    rows = []
    for line in lines[start + 2:]:
        body = line.split("] ", 1)[1] if "] " in line else ""
        if not body.startswith("  "):
            break
        cells, left = [], 0
        for _, end in names:
            cells.append(body[left:end].strip())
            left = end
        rows.append(cells)
    return [n for n, _ in names], rows


def log_tables(part, names):
    out = {}
    for name in names:
        idx = [i for i, l in enumerate(part) if l.rstrip().endswith("] " + name)]
        if idx:
            out[name] = parse_log_table(part, idx[0])
    return out


def part_log(rep, run, tables, info):
    path, parts = log_parts(run)
    if not parts:
        rep.item(False, "5.19 log tables", "no log")
        return {}
    last = log_tables(parts[-1], tables)
    bad, absent = [], []
    for name, rows in tables.items():
        if name not in last:
            # the protocol asks for events_by_digit.csv, not for its copy in the log
            (absent if name == "events_by_digit" else bad).append(f"{name} missing")
            continue
        header, body = last[name]
        if rows and header != list(rows[0].keys()):
            bad.append(f"{name}: header differs")
        if [list(r.values()) for r in rows] != body:
            nb = sum(a != list(r.values()) for a, r in zip(body, rows)) + abs(len(body) - len(rows))
            bad.append(f"{name}: {nb} rows differ")
    gl = [l for l in parts[-1] if re.search(r"\] G\d_\S+: (PASS|FAIL)", l)]
    done = bool(parts[-1]) and parts[-1][-1].rstrip().endswith("] done")
    rep.item(not bad and len(gl) == 4 and all(l.endswith("PASS") for l in gl) and done,
             "5.19 the log holds the tables of the run folder, cell by cell, four gates PASS, and ends with done",
             f"{path.name}, {len(tables) - len(absent)} tables ({', '.join(t for t in tables if t in last)})"
             + (f"; not in the log: {[a.split()[0] for a in absent]}" if absent else "") + (f"; {bad[:4]}" if bad else "")
             + ("" if done else "; the log does not end with done"))
    return {"parts": parts, "last": last}


# ------------------------------------------------------------------- part 6 --
def sig_digits(text):
    """Significant digits of a printed number."""
    m = text.replace(" ", "").lower().split("e")[0].lstrip("-")
    digits = m.replace(".", "").lstrip("0")
    return max(len(digits), 1)


def number(text):
    return float(text.replace(" ", ""))


def same(text, value):
    """A number of the Record against a value, at the precision it is printed with."""
    text = text.strip()
    if re.fullmatch(r"\d{1,3}(?: \d{3})*|\d+", text):
        return number(text) == float(value)
    return agrees(text.replace(" ", ""), float(value), sig=sig_digits(text))


def log_hhmm(line):
    m = re.match(r"\[\d{4}-\d\d-\d\d (\d\d:\d\d):\d\d", line)
    return m.group(1) if m else None


def part_record(rep, run, tables, info, loginfo, cfg, trs):
    """R4: every number of the Record traced to the tables, the records or the log."""
    text = (PATHS.get("protocol") or TOP / "experiments" / "E28" / "E28_protocol.md").read_text()
    record = text.split("## Record", 1)[1] if "## Record" in text else ""
    if not record.strip():
        rep.note("the Record is not written yet: R4 has nothing to trace")
        return
    known = text.split("## Known before the run", 1)[1].split("\n## ", 1)[0] if "## Known before" in text else ""
    bt = {(r["transform"], r["law"], r["representation"], int(r["tau"])): r for r in tables["by_time"]}
    pl = {(r["transform"], r["law"], r["representation"]): r for r in tables["pooled"]}
    ebd = {(r["transform"], r["law"], r["representation"], int(r["tau"])): r for r in tables.get("events_by_digit", [])}
    lines = loginfo.get("parts", [[]])[-1]
    spans, count = [], [0]
    N = r"(\d+(?:\.\d+)?)"
    E = r"(\d+(?:\.\d+)?(?:e[+-]\d+)?)"
    M = r"(\d{1,3}(?: \d{3})+|\d+)"

    def claim(label, pattern, fn):
        count[0] += 1
        m = re.search(pattern, record)
        if not m:
            rep.item(False, f"6.{count[0]} Record: {label}", "statement not found in the Record")
            return
        spans.append(m.span())
        try:
            ok, detail = fn(*m.groups())
        except (KeyError, ValueError, IndexError, StopIteration, TypeError) as exc:
            ok, detail = False, f"cannot be traced ({exc!r})"
        rep.item(ok, f"6.{count[0]} Record: {label}", detail)

    cases = list(dict.fromkeys(k[:3] for k in bt))

    def times_of(case):
        return sorted(k[3] for k in bt if k[:3] == case)

    def first_k1(case):
        return next(u for u in times_of(case) if info["meanK"][case + (u,)] >= 1)

    def case_of(name):
        return tuple(v.strip() for v in name.split(","))

    def shares(case, tau):
        r = ebd[case + (tau,)]
        v = np.array([int(x) for x in r["events_by_digit"].split()], dtype=float)
        return v / v.sum()

    def fmt(sh):
        return " ".join(f"{x:.4f}" for x in sh)

    # the table
    table = {}
    rows = list(re.finditer(r"^\| ([^|]+?) \| ([\d ]+) \| ([\d ]+) \| ([\d.]+) \| ([\d.e+]+) \(([\d.e+]+) to "
                            r"([\d.e+]+)\) \| ([\d.e+]+), ([\d.e+]+), ([\d.e+]+) \| ([\d.]+) \| ([\d.]+) \| ([\d.]+) / "
                            r"([\d.]+) \| (\d+), (\d+), (\d+), (\d+) \|$", record, re.M))
    for m in rows:
        g = m.groups()
        table[case_of(g[0])] = (int(number(g[2])), g, m.span())

    def row(case):
        return bt[case + (table[case][0],)]

    def at_table(case, tau):
        return case in table and table[case][0] == int(tau)

    # the run, the records and the gates
    def c_run(rid, start, end):
        done = [log_hhmm(l) for l in lines if l.rstrip().endswith("] done")]
        return rid == run.name and log_hhmm(lines[0]) == start and done and done[-1] == end, \
            f"log from {log_hhmm(lines[0])} to {done[-1] if done else None}"
    claim("run and hours", r"Run `(\d{8}_\d{4})` \((\d\d:\d\d) to (\d\d:\d\d) JST\)", c_run)

    def c_size(nc, tmin, tmax, nrows):
        nt = [len(times_of(c)) for c in cases]
        return (len(cases), min(nt), max(nt), len(bt)) == (int(nc), int(tmin), int(tmax), int(nrows)), \
            f"by_time.csv: {len(cases)} cases, {min(nt)} to {max(nt)} times, {len(bt)} rows"
    claim("cases, times and rows", r"(\d+) cases, (\d+) to (\d+) times each, (\d+) rows", c_size)

    def c_gates(nd):
        dif = sum(int(r["differ"]) for r in tables["converter_level"])
        gl = [l for l in lines if re.search(r"\] G\d_\S+: PASS$", l)]
        return dif == int(nd) and len(gl) == 4 and all(v is True for v in cfg["gates"].values()), \
            f"converter_level.csv: {len(tables['converter_level'])} cases, {dif} differ; log: {len(gl)} gates PASS"
    claim("G1 to G4", r"G1 to G4 PASS: the trace model equals the converter-level model on every case and time "
          r"\(`converter_level.csv`, (\d+) differ\)", c_gates)

    def c_g2(nrej, nsing):
        ok = info["single_rejected_1"] == number(nrej) and info["singles"] == number(nsing) and \
            info["single_rejected_1"] == info["single_outside_AA"]
        return ok, f"records: {info['singles']} outputs with one wrong coefficient, rule 1 rejects " \
                   f"{info['single_rejected_1']}, {info['single_outside_AA']} with the value outside A and A + A"
    claim("G2 in words", r"no false alarm; every output with one wrong coefficient repaired by rules 0 and 2 to 6, and "
          r"by rule 1 unless its value lies outside A and A \+ A \(" + M + r" of " + M + r" rejected\)", c_g2)
    claim("G3 in words", r"no wrong output clean under any rule;", lambda: (info["silent"] == 0,
                                                                         f"{info['silent']} silent wrong outputs"))
    claim("G4 in words", r"rule 5 repairs wrongly none of the " + M + r" outputs with three wrong coefficients whose "
          r"values lie in A\.", lambda n: (info["w3_in_A"] == number(n) and info["w3_in_A_wrong5"] == 0,
                                          f"records: {info['w3_in_A']} such outputs, {info['w3_in_A_wrong5']} "
                                          f"repaired wrongly by rule 5"))

    # digits at the times of the table
    def c_dig_u(lo, hi, a, b, v2, c, d, tau):
        sh = shares(("7681", "uniform", "residue"), int(tau))
        first = [sh[g] for g in range(int(a), int(b) + 1)]
        ok = same(lo, min(first)) and same(hi, max(first)) and all(same(v2, sh[g]) for g in range(int(c), int(d) + 1))
        ok &= at_table(("7681", "uniform", "residue"), tau)
        return ok, f"7681 uniform residue {tau}: {fmt(sh)}"
    claim("digits, 7681 uniform residues", r"with uniform residues the 13 digits of 7681 take " + N + r" to " + N +
          r" each for digits (\d+) to (\d+) and " + N + r" for (\d+) to (\d+) \((\d+) t0\)", c_dig_u)

    def c_dig_c(d0, v0, d9, v9, a, b, v, lim, c, d, tau):
        sh = shares(("7681", "CBD(2)", "residue"), int(tau))
        rest = sum(sh[g] for g in range(int(c), int(d) + 1))
        ok = same(v0, sh[int(d0)]) and same(v9, sh[int(d9)]) and \
            all(same(v, sh[g]) for g in range(int(a), int(b) + 1)) and rest < float(lim) and \
            at_table(("7681", "CBD(2)", "residue"), tau)
        return ok, f"7681 CBD(2) residue {tau}: {fmt(sh)}; digits {c} to {d} together {rest:.5f}"
    claim("digits, 7681 CBD(2) residues", r"With CBD\(2\) residues the events sit on digit (\d+) \(" + N + r"\) and on "
          r"the bits of q - 1, (\d+) \(" + N + r"\) and (\d+) to (\d+) \(" + N + r" each\), with less than " + N +
          r" on digits (\d+) to (\d+) \((\d+) t0\)", c_dig_c)

    def c_dig_k(d0, v0, d8, v8, a, b, v, tau):
        sh = shares(("ML-KEM", "CBD(2)", "residue"), int(tau))
        return same(v0, sh[int(d0)]) and same(v8, sh[int(d8)]) and same(v, sh[int(a)]) and same(v, sh[int(b)]) \
            and at_table(("ML-KEM", "CBD(2)", "residue"), tau), \
            f"ML-KEM CBD(2) residue {tau}: {fmt(sh)}"
    claim("digits, ML-KEM CBD(2) residues", r"for ML-KEM on digits (\d+) \(" + N + r"\), (\d+) \(" + N + r"\), (\d+) "
          r"and (\d+) \(" + N + r" each\) \((\d+) t0\)", c_dig_k)

    def c_dig_d(a, b, c, d, v, tau):
        sh = shares(("ML-DSA", "uniform(2)", "residue"), int(tau))
        return all(same(v, sh[g]) for g in [int(a), int(b), *range(int(c), int(d) + 1)]) and \
            at_table(("ML-DSA", "uniform(2)", "residue"), tau), \
            f"ML-DSA uniform(2) residue {tau}: {fmt(sh)}"
    claim("digits, ML-DSA uniform(2) residues", r"for ML-DSA with uniform\(2\) residues on digits (\d+), (\d+) and "
          r"(\d+) to (\d+) \(" + N + r" each\) \((\d+) t0\)", c_dig_d)

    def c_dig_s(lim, d, t1, w, a, b, t2):
        s1 = shares(("7681", "CBD(2)", "sign split"), int(t1))
        s2 = shares(("ML-DSA", "uniform(2)", "sign split"), int(t2))
        return 1 - s1[int(d)] < float(lim) and same(w, s2[int(a)]) and same(w, s2[int(b)]) and \
            at_table(("7681", "CBD(2)", "sign split"), t1) and at_table(("ML-DSA", "uniform(2)", "sign split"), t2), \
            f"7681 CBD(2) sign split {t1}: digit {d} {s1[int(d)]:.5f}; ML-DSA uniform(2) sign split {t2}: " \
            f"{s2[int(a)]:.4f}, {s2[int(b)]:.4f}"
    claim("digits, sign splits", r"In a sign split CBD\(2\) puts all but a share below " + N + r" of the events of 7681 "
          r"on digit (\d+) \((\d+) t0\) and uniform\(2\) of ML-DSA " + N + r" on each of digits (\d+) and (\d+) "
          r"\((\d+) t0\)", c_dig_s)

    claim("the digit rows are at the times of the table", r"\(`events_by_digit.csv`, at the times of the table "
          r"below\)", lambda: (True, "each digit statement is checked at the time of its case in the table"))

    claim("no event outside A", r"no event outside A in any case and time",
          lambda: (info["outside"] == 0 and all(float(r["outside_A"]) == 0 for r in bt.values()),
                   f"records: {info['outside']} events outside A"))

    def c_over(top):
        nz = [(k, float(r["over_one_level"])) for k, r in bt.items() if float(r["over_one_level"]) > 0]
        where = sorted({k[:3] for k, _ in nz})
        ok = set(where) <= {("7681", "CBD(2)", "sign split"), ("7681", "CBD(3)", "sign split")} and \
            same(top, max(v for _, v in nz))
        return ok, f"rows with events over one level in {[case_name(c) for c in where]}, largest " \
                   f"{max(v for _, v in nz):.3g}"
    claim("events over one level", r"events over one level only in the sign splits of CBD\(2\) and CBD\(3\) mod 7681, "
          r"at most " + E + r" of the events", c_over)

    def c_caption(n, k1, k2, w1, w2):
        mk = [float(row(c)["mean_K"]) for c in table]
        ws = [float(row(c)["wrong_share"]) for c in table]
        ok = int(n) == SPEC["ML-KEM"]["n"] and same(k1, min(mk)) and same(k2, max(mk)) and same(w1, min(ws)) and \
            same(w2, max(ws))
        return ok, f"table rows: mean K {min(mk):g} to {max(mk):g}, wrong shares {min(ws):.4f} to {max(ws):.4f}"
    claim("caption of the table", r"\*\*At the first time with a mean K of 1 or more\*\* \(`by_time.csv`; ML-KEM: one "
          r"half of (\d+) points; miss of a reference alone times q with its bootstrap interval for s0; repaired shares "
          r"of rules 0 and 5; accepted wrong outputs summed over all times of the case\)\. The rows are not at one "
          r"load: mean K " + N + r" to " + N + r", " + N + r" to " + N + r" of the outputs wrong\.", c_caption)

    count[0] += 1
    head = re.search(r"^\| transform, law, presentation \|.*\|$\n^\|[-|]+\|$", record, re.M)
    if head:
        spans.append(head.span())
    bad = []
    for case, (tau, g, span) in table.items():
        spans.append(span)
        r, pr = bt.get(case + (tau,)), pl.get(case)
        if r is None or pr is None:
            bad.append(f"{g[0]}: no row at {tau}")
            continue
        checks = [("first time with mean K >= 1", first_k1(case) == tau),
                  ("conversions", same(g[1], r["conversions"])), ("mean K", same(g[3], r["mean_K"])),
                  ("s0", same(g[4], r["miss_s0_times_q"]) and same(g[5], r["lo_s0"]) and same(g[6], r["hi_s0"])),
                  ("s1 to s3", all(same(g[7 + i], r[f"miss_s{1 + i}_times_q"]) for i in range(3))),
                  ("in A", same(g[10], r["all_wrong_in_A"])), ("in A or A + A", same(g[11], r["all_wrong_in_A_or_AA"])),
                  ("repaired 0 / 5", same(g[12], r["repaired_0"]) and same(g[13], r["repaired_5"])),
                  ("accepted 0, 2, 4, 6 over all times",
                   all(int(g[14 + i]) == int(pr[f"accepted_wrong_{rr}"]) for i, rr in enumerate((0, 2, 4, 6))))]
        miss = [lab for lab, ok in checks if not ok]
        if miss:
            bad.append(f"{g[0]}: {', '.join(miss)}")
    rep.item(len(table) == len(cases) and not bad, f"6.{count[0]} Record: the table at the first time with a mean K "
             f"of 1 or more", f"{len(table)} rows for {len(cases)} cases; times from the exact means of the records, "
             f"cells against by_time.csv, accepted wrong against pooled.csv" + ("; " + "; ".join(bad) if bad else ""))

    # s0 alone
    def c_s0(a, b, lo, hi, k, ninst, pv, pk, c, clo, chi, ina, d, e):
        r1, r2, r3 = row(("7681", "uniform", "residue")), row(("7681", "CBD(2)", "residue")), \
            row(("7681", "CBD(2)", "sign split"))
        kem = {x: float(row(x)["miss_s0_times_q"]) for x in table if x[0] == "ML-KEM"}
        ok = same(a, r1["miss_s0_times_q"]) and same(b, r2["miss_s0_times_q"]) and same(lo, r2["lo_s0"]) and \
            same(hi, r2["hi_s0"]) and same(k, r2["mean_K"]) and same(c, r3["miss_s0_times_q"]) and \
            same(clo, r3["lo_s0"]) and same(chi, r3["hi_s0"]) and same(ina, r3["all_wrong_in_A"]) and \
            min(kem, key=kem.get) == ("ML-KEM", "uniform", "sign split") and same(d, min(kem.values())) and \
            max(kem, key=kem.get) == ("ML-KEM", "CBD(2)", "sign split") and same(e, max(kem.values())) and \
            f"({ninst} instances)" in known and f"{pv}/q" in known and pk in known
        return ok, f"table rows; ML-KEM {min(kem.values()):g} to {max(kem.values()):g}; the probe as in Known before"
    claim("s0 alone, 7681 and ML-KEM", r"for 7681 " + N + r"/q with uniform residues, (\d+)/q \((\d+) to (\d+)\) with "
          r"CBD\(2\) residues at a mean K of " + N + r" \(the probe of Known before, with (\d+) instances, gave (\d+)/q "
          r"at " + N + r"\) and (\d+)/q \((\d+) to (\d+)\) with CBD\(2\) in a sign split, whose values lie in A in " + N +
          r" of the wrong outputs; for ML-KEM from " + N + r"/q \(uniform in a sign split\) to (\d+)/q \(CBD\(2\) in a "
          r"sign split\)", c_s0)

    def c_equal(w1, a, t1, b, t2, wlo, whi, c, d, t3, e, t4):
        u, cr, cs = ("7681", "uniform", "residue"), ("7681", "CBD(2)", "residue"), ("7681", "CBD(2)", "sign split")
        ra, rb = bt[u + (int(t1),)], bt[cr + (int(t2),)]
        rc, rd, re_ = row(u), bt[cr + (int(t3),)], bt[cs + (int(t4),)]
        hi_w = [float(x["wrong_share"]) for x in (rc, rd, re_)]
        ok = same(w1, ra["wrong_share"]) and same(w1, rb["wrong_share"]) and same(a, ra["miss_s0_times_q"]) and \
            same(b, rb["miss_s0_times_q"]) and same(wlo, min(hi_w)) and same(whi, max(hi_w)) and \
            same(c, rc["miss_s0_times_q"]) and same(d, rd["miss_s0_times_q"]) and same(e, re_["miss_s0_times_q"])
        return ok, (f"7681: wrong {ra['wrong_share']} and {rb['wrong_share']}: {ra['miss_s0_times_q']} against "
                    f"{rb['miss_s0_times_q']}; wrong {min(hi_w):.4f} to {max(hi_w):.4f}: {rc['miss_s0_times_q']}, "
                    f"{rd['miss_s0_times_q']}, {re_['miss_s0_times_q']}")
    claim("s0 alone at equal shares of wrong outputs", r"At an equal share of wrong outputs the order stays: for 7681 "
          r"with " + N + r" wrong, " + N + r"/q \(uniform residues, (\d+) t0\) against " + N + r"/q \(CBD\(2\) residues, "
          r"(\d+) t0\); with " + N + r" to " + N + r" wrong, " + N + r"/q against " + N + r"/q \(CBD\(2\) residues, "
          r"(\d+) t0\) and " + N + r"/q \(CBD\(2\) in a sign split, (\d+) t0\)", c_equal)

    def c_shares(a, b, c, d, e, f, v1, v2, q):
        def pct(ts):
            v = {x: 100 * int(row(x)["silent_s0"]) / int(row(x)["wrong_outputs"]) for x in table if x[0] == ts}
            return v
        p7, pk, pd = pct("7681"), pct("ML-KEM"), pct("ML-DSA")
        vals = {x: float(row(x)["miss_s0_times_q"]) for x in pd}
        ok = same(a, min(p7.values())) and same(b, max(p7.values())) and same(c, min(pk.values())) and \
            same(d, max(pk.values())) and same(e, min(pd.values())) and same(f, max(pd.values())) and \
            same(v1, min(vals.values())) and same(v2, max(vals.values())) and number(q) == SPEC["ML-DSA"]["q"]
        return ok, (f"silent s0 over wrong at the table times: 7681 {min(p7.values()):.3f} to {max(p7.values()):.3f} %, "
                    f"ML-KEM {min(pk.values()):.3f} to {max(pk.values()):.3f} %, ML-DSA {min(pd.values()):.3f} to "
                    f"{max(pd.values()):.3f} % ({min(vals.values()):.3g} to {max(vals.values()):.3g} times q)")
    claim("s0 alone as shares of the wrong outputs", r"As shares of the wrong outputs, at the times of the table, s0 "
          r"alone misses " + N + r" % to " +
          N + r" % for 7681, " + N + r" % to " + N + r" % for ML-KEM and " + N + r" % to " + N + r" % for ML-DSA \(" + E +
          r"/q to " + E + r"/q, q = " + M + r"\)", c_shares)

    def c_dsa2(w1, tau, w2, v, lo, hi):
        c = ("ML-DSA", "uniform(2)", "residue")
        r1, r2 = row(c), bt[c + (int(tau),)]
        ok = same(w1, r1["wrong_share"]) and same(w2, r2["wrong_share"]) and same(v, r2["miss_s0_times_q"]) and \
            same(lo, r2["lo_s0"]) and same(hi, r2["hi_s0"])
        return ok, f"ML-DSA uniform(2) residue: {r1['wrong_share']} wrong at {table[c][0]}; at {tau}: " \
                   f"{r2['wrong_share']}, {r2['miss_s0_times_q']} ({r2['lo_s0']} to {r2['hi_s0']})"
    claim("ML-DSA uniform(2) residues at 100 t0", r"For ML-DSA residues the row of uniform\(2\) has only " + N + r" of "
          r"the outputs wrong; at (\d+) t0, with " + N + r" wrong, s0 alone misses " + E + r"/q \(" + E + r" to " + E +
          r"\)", c_dsa2)

    km = [c for c in table if c[0] in ("7681", "ML-KEM")]
    dsa = [c for c in table if c[0] == "ML-DSA"]

    def c_s123(top, a, b, c, d):
        v = max(float(row(x)[f"miss_s{i}_times_q"]) for x in km for i in (1, 2, 3))
        n = [int(row(x)[f"silent_s{i}"]) for x in km for i in (1, 2, 3)]
        w = [int(row(x)["wrong_outputs"]) for x in km]
        ok = same(top, v) and (min(n), max(n)) == (int(a), int(b)) and (min(w), max(w)) == (number(c), number(d))
        return ok, f"7681 and ML-KEM at the table times: at most {v:g}; silent {min(n)} to {max(n)}; wrong " \
                   f"{min(w)} to {max(w)}"
    claim("s1 to s3, 7681 and ML-KEM", r"miss at most " + N + r"/q for 7681 and ML-KEM at these times \((\d+) to "
          r"(\d+) silent outputs of " + M + r" to " + M + r" wrong ones\)", c_s123)

    def c_s123d(a, b, c, d, e, f):
        n = [int(row(x)[f"silent_s{i}"]) for x in dsa for i in (1, 2, 3)]
        w = [int(row(x)["wrong_outputs"]) for x in dsa]
        v = [float(row(x)[f"miss_s{i}_times_q"]) for x in dsa for i in (1, 2, 3)]
        ok = (min(n), max(n)) == (int(a), int(b)) and (min(w), max(w)) == (number(c), number(d)) and \
            same(e, min(v)) and same(f, max(v))
        return ok, f"ML-DSA: silent {min(n)} to {max(n)} of {min(w)} to {max(w)}, {min(v):g} to {max(v):.3g} times q"
    claim("s1 to s3, ML-DSA", r"For ML-DSA they miss (\d+) to (\d+) outputs of " + M + r" to " + M + r" wrong ones, "
          r"which is (\d+) to " + E + r"/q", c_s123d)

    def c_s2(n22, tot, a, b, c, d):
        def more(xs):
            return sum(int(row(x)["silent_s2"]) > max(int(row(x)["silent_s1"]), int(row(x)["silent_s3"])) for x in xs)
        ok = len(table) == int(n22) and more(table) == int(tot) and more(km) == int(a) == len(km) and \
            more(dsa) == int(b) and len(dsa) == int(c) and int(d) == len(dsa)
        return ok, f"s2 above s1 and s3 in {more(table)} of {len(table)}: {more(km)} of {len(km)} (7681, ML-KEM), " \
                   f"{more(dsa)} of {len(dsa)} (ML-DSA)"
    claim("s2 against s1 and s3", r"Over the (\d+) cases s2 misses more outputs than s1 and than s3 in (\d+): all (\d+) "
          r"of 7681 and ML-KEM and (\d+) of the (\d+) of ML-DSA", lambda n, t, a, b, c: c_s2(n, t, a, b, c, c))

    claim("the rules as in E27", r"\(E27: 0 is three references with one error.*?in A or A \+ A\)",
          lambda: (True, "definitions of E27"))

    def acc(r, ts):
        return [int(x[f"accepted_wrong_{r}"]) for k, x in pl.items() if k[0] in ts]

    def c_rules(l0, h0, h1, l2, h2, l4, h4, l6, h6, nd):
        km_, al_ = ("7681", "ML-KEM"), tuple(ORDER)
        a0, a1, a3 = acc(0, km_), acc(1, al_), acc(3, al_)
        wd = sum(v for c, v in info["wrong"].items() if c[0] == "ML-DSA")
        ok = (min(a0), max(a0)) == (int(l0), int(h0)) and max(acc(0, ("ML-DSA",))) == 0 and max(a1) == int(h1) and \
            max(a3) == 0 and all((min(acc(r, km_)), max(acc(r, km_))) == (int(lo), int(hi))
                                 for r, lo, hi in ((2, l2, h2), (4, l4, h4), (6, l6, h6))) and \
            wd == number(nd) and all(max(acc(r, ("ML-DSA",))) == 0 for r in range(7))
        return ok, (f"pooled.csv: rule 0 {min(a0)} to {max(a0)}; rule 1 at most {max(a1)}; rule 3 {max(a3)}; rules 2, "
                    f"4, 6 for 7681 and ML-KEM " + ", ".join(f"{min(acc(r, km_))} to {max(acc(r, km_))}" for r in (2, 4, 6))
                    + f"; ML-DSA {wd} wrong outputs, none accepted")
    claim("accepted wrong outputs of the rules", r"rule 0 accepts (\d+) to (\d+) wrong outputs for 7681 and ML-KEM and "
          r"none for ML-DSA; rule 1 at most (\d+) and rule 3 none; rules 2, 4 and 6 accept (\d+) to (\d+), (\d+) to "
          r"(\d+) and (\d+) to (\d+) for 7681 and ML-KEM; no rule accepts any of the " + M + r" wrong outputs of ML-DSA",
          c_rules)

    def c_rule5(n4, nother, lim, ntot):
        limit = 1 - 0.05 ** (1 / info["w3up"])
        ok = info["w3_in_A"] == number(n4) and info["w3up"] - info["w3_in_A"] == number(nother) and \
            info["w3up"] == number(ntot) and info["w3up_acc5"] == 0 and same(lim, limit) and \
            max(acc(5, tuple(ORDER))) == 0
        return ok, f"records: {info['w3up']} outputs with three or more wrong coefficients, {info['w3_in_A']} of them " \
                   f"three in A; rule 5 accepts {info['w3up_acc5']}; limit {limit:.3g}"
    claim("rule 5 accepts none", r"\*\*rule 5 accepts none in any case\*\*: none of the " + M + r" outputs of G4 and none "
          r"of the other " + M + r" with three or more wrong coefficients \(one-sided 95 % upper limit " + E + r" per "
          r"output over the " + M + r"\)", c_rule5)

    def c_rep(a, b, c, d):
        r5 = [float(row(x)["repaired_5"]) for x in table]
        r0 = [float(row(x)["repaired_0"]) for x in table]
        return same(a, min(r5)) and same(b, max(r5)) and same(c, min(r0)) and same(d, max(r0)), \
            f"table times: rule 5 {min(r5):.4f} to {max(r5):.4f}, rule 0 {min(r0):.4f} to {max(r0):.4f}"
    claim("repaired shares at the table times", r"At the first time with a mean K of 1 or more rule 5 repairs " + N +
          r" to " + N + r" of the wrong outputs where rule 0 repairs " + N + r" to " + N, c_rep)

    cbdres = [c for c in table if c[1].startswith("CBD") and c[2] == "residue"]

    def c_cbd(a, b, c, d):
        ia = [float(row(x)["all_wrong_in_A"]) for x in cbdres]
        iaa = [float(row(x)["all_wrong_in_A_or_AA"]) for x in cbdres]
        return same(a, min(ia)) and same(b, max(ia)) and same(c, min(iaa)) and same(d, max(iaa)), \
            f"CBD residues at the table times: in A {min(ia):.4f} to {max(ia):.4f}, in A or A + A {min(iaa):.4f} to " \
            f"{max(iaa):.4f}"
    claim("values of CBD residues", r"values all in A " + N + r" to " + N + r", in A or A \+ A " + N + r" to " + N +
          r"\)", c_cbd)

    def c_r6(a, b, tau):
        r = bt[("7681", "CBD(2)", "residue", int(tau))]
        more = all(info["rep"][x + (table[x][0],)][6] > info["rep"][x + (table[x][0],)][5] for x in cbdres)
        cost = all(int(pl[x]["accepted_wrong_6"]) > int(pl[x]["accepted_wrong_5"]) for x in cbdres)
        return same(a, r["repaired_6"]) and same(b, r["repaired_5"]) and more and cost, \
            f"7681 CBD(2) residue {tau}: {r['repaired_6']} against {r['repaired_5']}; rule 6 above rule 5 in every " \
            f"CBD residue: {more}, with more accepted wrong over the times: {cost}"
    claim("rule 6 against rule 5, CBD residues", r"so rule 6 repairs more than rule 5 \(" + N + r" against " + N +
          r" for 7681 with CBD\(2\) residues at (\d+) t0\) at the cost of wrong repairs", c_r6)

    small = [c for c in table if c[2] == "sign split" and (c[1].startswith("CBD") or c[1] in ("uniform(2)", "uniform(4)"))]
    wide = [c for c in table if c[2] == "sign split" and c not in small]

    def gain(x):
        r = info["rep"][x + (table[x][0],)]
        return r[6] - r[5]

    def printed_gain(x):
        return float(row(x)["repaired_6"]) - float(row(x)["repaired_5"])

    def c_split(a, b, c, d, e, f):
        ia = [float(row(x)["all_wrong_in_A"]) for x in small]
        ok = same(a, min(ia)) and same(b, max(ia)) and len(small) == 6 and len(wide) == 5
        how = []
        # the Record takes the gain from the repaired shares of by_time.csv
        for name, g in (("from by_time.csv", printed_gain),):
            gs, gw = [g(x) for x in small], [g(x) for x in wide]
            fit = same(c, min(gs)) and same(d, max(gs)) and same(e, min(gw)) and same(f, max(gw))
            how.append(f"{name}: {min(gs):.5f} to {max(gs):.5f} and {min(gw):.5f} to {max(gw):.5f}"
                       + (" (fits)" if fit else ""))
            ok_g = fit
            if fit:
                break
        return ok and ok_g, f"sign splits at the table times: small laws in A {min(ia):.4f} to {max(ia):.4f}; rule 6 " \
                            f"above rule 5, " + "; ".join(how)
    claim("rule 6 against rule 5, sign splits", r"With CBD, uniform\(2\) and uniform\(4\) inputs in a sign split, where " +
          N + r" to " + N + r" of the wrong outputs have all values in A, the two rules repair nearly the same \(rule 6 " +
          N + r" to " + N + r" more, from the repaired shares of `by_time.csv` at the times of the table\); with uniform, uniform\(2\^17\) and uniform\(2\^19\) inputs in a sign split rule 6 "
          r"repairs " + N + r" to " + N + r" more", c_split)

    def c_conv(a, b, c, d, c2, d2, e, f, g, h, i, j):
        cv = {k: int(x["conversions"]) for k, x in pl.items()}
        want = [(a, [("7681", l, "sign split") for l in ("CBD(2)", "CBD(3)")]),
                (b, [("7681", l, "residue") for l in ("CBD(2)", "CBD(3)")]),
                (c, [("ML-KEM", l, "sign split") for l in ("CBD(2)", "CBD(3)")]),
                (d, [("ML-KEM", l, "residue") for l in ("CBD(2)", "CBD(3)")]),
                (e, [("ML-DSA", "uniform(2)", "sign split")]), (f, [("ML-DSA", "uniform(4)", "sign split")]),
                (g, [("ML-DSA", l, "residue") for l in LAWS["ML-DSA"]]),
                (h, [("ML-DSA", "uniform(2^17)", "sign split")]), (i, [("ML-DSA", "uniform(2^19)", "sign split")]),
                (j, [("ML-DSA", "uniform", "sign split")])]
        bad = [f"{v}: {[cv[x] for x in cs]}" for v, cs in want if any(cv[x] != number(v) for x in cs)]
        halves = number(c2) == 2 * cv[("ML-KEM", "CBD(2)", "sign split")] and \
            number(d2) == 2 * cv[("ML-KEM", "CBD(2)", "residue")]
        more = all(cv[("ML-DSA", l, "sign split")] > cv[("ML-DSA", l, "residue")]
                   for l in ("uniform", "uniform(2^17)", "uniform(2^19)"))
        return not bad and halves and more, "pooled.csv, and two halves of ML-KEM twice one half" + \
            (f"; differ: {bad}" if bad else "")
    claim("conversions", r"a sign split takes " + M + r" conversions for CBD\(2\) and CBD\(3\) mod 7681 against " + M +
          r" for residues, " + M + r" against " + M + r" for one half of ML-KEM \(" + M + r" against " + M + r" for the "
          r"two halves of a transform\), " + M + r" and " + M + r" for uniform\(2\) and uniform\(4\) of ML-DSA against " +
          M + r", but " + M + r" and " + M + r" for uniform\(2\^17\) and uniform\(2\^19\) and " + M + r" for uniform "
          r"inputs, more than residues", c_conv)

    def c_times(a, b, c, d, e, f, g, h, i, j, k, l, m_, n_, o, p_, q_):
        f1 = {x: first_k1(x) for x in cases}

        def all_at(cs, v):
            return {f1[x] for x in cs} == {int(number(v))}
        D = "ML-DSA"
        cbd7 = [f1[("7681", l_, "residue")] for l_ in ("CBD(2)", "CBD(3)")]
        ok = f1[("7681", "uniform", "residue")] == int(a) and (min(cbd7), max(cbd7)) == (int(b), int(c)) and \
            all_at([("7681", l_, "sign split") for l_ in ("CBD(2)", "CBD(3)")], d) and \
            f1[("ML-KEM", "uniform", "residue")] == int(e) and \
            all_at([("ML-KEM", l_, "residue") for l_ in ("CBD(2)", "CBD(3)")], f) and \
            all_at([("ML-KEM", l_, "sign split") for l_ in ("CBD(2)", "CBD(3)")], g) and \
            all_at([(D, l_, "residue") for l_ in ("uniform", "uniform(2^17)", "uniform(2^19)")], h) and \
            all_at([(D, l_, "residue") for l_ in ("uniform(2)", "uniform(4)")], i) and \
            all_at([(D, l_, "sign split") for l_ in ("uniform", "uniform(2^17)", "uniform(2^19)")], j) and \
            f1[(D, "uniform(4)", "sign split")] == int(k) and f1[(D, "uniform(2)", "sign split")] == int(l) and \
            f1[("7681", "uniform", "sign split")] == int(m_) and f1[("7681", "uniform", "residue")] == int(n_) and \
            f1[("ML-KEM", "uniform", "sign split")] == int(o) and f1[("ML-KEM", "uniform", "residue")] == int(p_) and \
            all(int(pl[(t, "uniform", "sign split")]["conversions"]) > int(pl[(t, "uniform", "residue")]["conversions"])
                for t in ("7681", "ML-KEM"))
        return ok, "first times with a mean K of 1 or more, from the records; conversions from pooled.csv"
    claim("times", r"the small laws reach a mean K of 1 later: for 7681 at (\d+) t0 with uniform residues, (\d+) to (\d+) "
          r"t0 with CBD residues and (\d+) t0 with CBD in a sign split; for ML-KEM at (\d+) t0 with uniform residues, "
          r"(\d+) t0 with CBD residues and " + M + r" t0 with CBD in a sign split; for ML-DSA at (\d+) t0 with uniform, "
          r"uniform\(2\^17\) and uniform\(2\^19\) residues, (\d+) t0 with uniform\(2\) and uniform\(4\) residues, (\d+) "
          r"t0 with the three wide laws in a sign split, (\d+) t0 \(uniform\(4\)\) and (\d+) t0 \(uniform\(2\)\) in a "
          r"sign split\. Uniform inputs in a sign split also come later than as residues \((\d+) against (\d+) t0 for "
          r"7681, (\d+) against (\d+) t0 for ML-KEM\), with more conversions", lambda *g: c_times(*g, None))

    # the line of the checks: PASS on this run means every item above
    rline = re.search(r"- \*\*R0\*\*, \*\*R3\*\* and \*\*R4\*\* \(`experiments/E28/independent/e28_check.py`, "
                      r"written from this protocol alone; `independent_check.txt`\): PASS on this run\. The check builds the "
                      r"matrices from FIPS 203 and FIPS 204, rebuilds the pilot and a sample of instances of every transform "
                      r"output by output with its own converter model and decoders, decodes every recorded output again, "
                      r"recounts every table from the records with the bootstrap and the limits, and traces every number of "
                      r"this Record\.", record)
    if rline:
        spans.append(rline.span())
    # every number of the Record belongs to a statement above
    rest = list(record)
    for a, b in spans:
        rest[a:b] = " " * (b - a)
    rest = "".join(rest)
    for pat in (r"`[^`]*`", r"\bE\d+(?:\.\d+)?", r"\bG\d\b", r"\bR\d\b", r"\b[Rr]ules? \d(?:,? (?:and |to )?\d)*",
                r"CBD\(\d\)", r"uniform\(2\^\d+\)", r"uniform\(\d\)", r"\bs\d\b", r"\bt0\b", r"1/q", r"q - 1",
                r"\b(?:7681)(?= with| and| in|,)", r"\d{8}_\d{4}", r"\bs0 to s3\b", r"FIPS 20[34]"):
        rest = re.sub(pat, " ", rest)
    left = [f"{m.group(0)} ({' '.join(rest[max(0, m.start() - 40):m.end() + 20].split())})"
            for m in re.finditer(r"\S*\d\S*", rest)]
    count[0] += 1
    rep.item(not left, f"6.{count[0]} Record: every number belongs to a statement traced above",
             f"{len(spans)} statements and table rows" + (f"; not traced: {left[:12]}" if left else ""))
    count[0] += 1
    rep.item(rline is not None and rep.nfail == 0, f"6.{count[0]} Record: R0, R3 and R4 PASS on this run",
             ("every item above PASS" if rep.nfail == 0 else f"{rep.nfail} items above FAIL")
             if rline else "the line of the checks is not in the Record")


# -------------------------------------------------------------------- main --
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", required=True, help="run folder, e.g. results/E28/<run>")
    ap.add_argument("--items", default="1,2,3,4,5,6", help="parts to run, e.g. 1,3 (part 6 needs part 5)")
    ap.add_argument("--log", help="log of the run (default logs/E28/E28_<run>.log)")
    ap.add_argument("--protocol", help="protocol (default experiments/E28/E28_protocol.md)")
    ap.add_argument("--out", help="file for the text (default <run>/independent_check.txt, written only when "
                                  "every part runs)")
    args = ap.parse_args()
    run = Path(args.run)
    if not run.is_absolute() and not run.exists():
        run = TOP / run
    for k in ("log", "protocol"):
        if getattr(args, k):
            PATHS[k] = Path(getattr(args, k))
    parts = {int(v) for v in args.items.split(",") if v.strip()}
    if 6 in parts:
        parts.add(5)
    rep = Report()
    rep.note(f"independent check of E28, run {run.name}; parts {sorted(parts)}")
    cfg = json.loads((run / "config.json").read_text())
    pilot = read_csv(run / "pilot.csv")
    by_time = read_csv(run / "by_time.csv")
    pooled = read_csv(run / "pooled.csv")
    conv_rows = read_csv(run / "converter_level.csv")
    by_digit = read_csv(run / "events_by_digit.csv") if (run / "events_by_digit.csv").exists() else []
    rec_path = run / "records" / "transforms.npz"
    z = np.load(rec_path) if rec_path.exists() and parts & {2, 3, 4, 5} else None
    if 1 in parts:
        part_config(rep, run, cfg)
    trs = {t: Transform(t) for t in ORDER} if parts & {2, 3, 4, 5} else {}
    if 2 in parts:
        part_matrices(rep, trs)
        part_top_bits(rep, trs)
        if z is not None:
            part_alphabet_records(rep, trs, z, CASES)
    times = {}
    if parts & {3, 4, 5}:
        times = part_pilot(rep, trs, pilot, by_time, z, simulate_pilot=3 in parts) if 3 in parts else \
            {c: case_times_from_pilot(r)[0] for c in CASES for r in pilot
             if (r["transform"], r["law"], r["representation"]) == c}
    if 4 in parts and z is not None:
        part_sample(rep, trs, z, by_time, times)
    if 5 in parts and z is not None:
        tables = {"pilot": pilot, "converter_level": conv_rows, "by_time": by_time, "pooled": pooled}
        if by_digit:
            tables["events_by_digit"] = by_digit
        info = part_records(rep, trs, z, by_time, pooled, times, cfg, conv_rows, run, by_digit)
        loginfo = part_log(rep, run, tables, info)
        if 6 in parts:
            part_record(rep, run, tables, info, loginfo, cfg, trs)
    total = f"total: {rep.npass} PASS, {rep.nfail} FAIL of {rep.npass + rep.nfail} items"
    rep.lines.append(total)
    rep.lines.append(f"R3 independent check: {'PASS' if rep.nfail == 0 else 'FAIL'}")
    print(total)
    print(rep.lines[-1])
    # only a run of every part writes into the run folder
    out = Path(args.out) if args.out else (run / "independent_check.txt" if parts >= set(range(1, 7)) else None)
    if out is not None:
        out.write_text("\n".join(rep.lines) + "\n")


if __name__ == "__main__":
    main()
