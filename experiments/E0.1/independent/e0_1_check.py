"""Independent check of E0.1, from the protocol, the plan and the outputs of a run.

I derive the evaluation points from the standards (FIPS 203: zeta = 17, q = 3329; FIPS 204:
zeta = 1753, q = 8380417) and take w = 5685 and psi = 4055 modulo 7681 as the protocol states; the
forward tables of the cyclic and negacyclic transforms do not depend on that choice, which I show
over all primitive roots. I write the butterflies of FIPS 203 (Algorithms 9 and 10) and FIPS 204
(Algorithms 41 and 42), a radix-2 recursion for the other two transforms and their inverses, the
inverse matrices, schoolbook ring products and the base multiplication of FIPS 203 (Algorithms 11
and 12). I repeat every table by another route: a decoder of my own for every single error;
counting and the identity s0 s2 - s1^2 = a b z_i z_j (u_i - u_j)^2 for the pairs; a sum over the
distance of two outputs for s0 = 0; and for three and four errors a solver that finds, for a pair
of errors and a third output, the only pair with the same syndromes, checked against every pattern
through my decoder for ML-KEM and a sample for the others. I try the decision on random inputs and
errors of my own and trace every number of the Record. No code of the experiment is imported.

    python3 -B experiments/E0.1/independent/e0_1_check.py --run results/E0.1/<run>
"""
import argparse
import csv
import hashlib
import json
import re
import runpy
import sys
from collections import Counter
from datetime import datetime
from functools import lru_cache
from itertools import takewhile
from math import comb, isqrt
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
PLAN = "experiments/E0.1/E0_1_config.py"
PROTOCOL = "experiments/E0.1/E0_1_protocol.md"
P = {k: v for k, v in runpy.run_path(str(ROOT / PLAN)).items() if k.isupper()}
REFS, CELL, DIGIT = P["REFERENCES"], P["CELL_BITS"], P["DAC_BITS"]
SEED = 271828                # inputs and errors of this script; the seed of the plan is not used
TRIES = 2000                 # random errors of each kind for each check
OTHER_INPUTS = 8             # inputs of the transform for each other choice of the root
SAMPLE = 12                  # triples of each kind for the brute force of the limits
W_E1, PSI_E1 = 5685, 4055    # roots modulo 7681 of the cyclic and negacyclic transforms
WORD = {1: "one", 4: "four", 5: "five", 10: "ten"}
COLUMNS = {
    "collapse": "check q points r nonzero_entries position constant input_used",
    "orders": "check ratios_r1_output_order ratios_r1_natural_order ratios_r2_output_order "
              "ratios_r2_natural_order all_outputs_read_once distinct_locators "
              "wrong_against_the_algorithm",
    "decision": "check alphabet single_errors values_per_output repaired pairs s0_equal_0 "
                "undetected taken_as_single",
    "end_to_end": "check inputs clean single_repaired pair_rejected horner_equal "
                  "horner_single_repaired",
    "ring": "transform products wrong_outputs",
    "limits": "transforms positions alphabet triples taken_as_single quadruples silent "
              "share_for_any_values share_taken_as_single share_silent"}
MONTGOMERY = {7681: 2 ** 16, 3329: 2 ** 16, 8380417: 2 ** 32}    # R of the Montgomery form

# Entries printed in the standards (FIPS 203, Appendix A: zetas and 17^(2 BitRev7(i) + 1);
# FIPS 204, Appendix B: zetas[1..15]). I build the tables from bit reversal and compare.
FIPS203_ZETAS = [1, 1729, 2580, 3289, 2642, 630, 1897, 848, 1062, 1919, 193, 797, 2786, 3260, 569,
                 1746]
FIPS203_POINTS = [17, -17, 2761, -2761, 583, -583, 2649, -2649, 1637, -1637, 723, -723, 2288, -2288,
                  1100, -1100]
FIPS204_ZETAS = [4808194, 3765607, 3761513, 5178923, 5496691, 5234739, 5178987, 7778734, 3542485,
                 2682288, 2129892, 3764867, 7375178, 557458, 7159240]


class Report:
    """One line per item; every item counts the compared values and those that differ."""

    def __init__(self):
        self.lines, self.items, self.failed = [], 0, 0

    def say(self, line):
        self.lines.append(line)
        print(line, flush=True)

    def count(self, text, values, differ, may_be_empty=False):
        good = differ == 0 and (values > 0 or may_be_empty)
        self.items, self.failed = self.items + 1, self.failed + (not good)
        self.say(f"  {text:<84s} {values:>10d} values, {differ:>7d} differ  "
                 f"{'PASS' if good else 'FAIL'}")
        return good

    def equal(self, text, mine, theirs):
        try:
            a, b = np.asarray(mine), np.asarray(theirs)
        except ValueError:                   # rows of different lengths
            a, b = np.zeros(len(mine)), np.zeros(len(theirs) + 1)
        if a.shape != b.shape:
            return self.count(text, max(a.size, b.size, 1), max(a.size, b.size, 1))
        return self.count(text, a.size, int(np.count_nonzero(a != b)))


table = lambda path: list(csv.reader(Path(path).read_text().splitlines())) if path.is_file() else []
sha256 = lambda path: hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "-"
strs = lambda *values: [str(v) for v in values]
bitrev = lambda i, bits: int(f"{i:0{bits}b}"[::-1], 2)
is_prime = lambda q: q > 2 and all(q % p for p in range(2, isqrt(q) + 1))
none = lambda v: "none" if int(v) == 0 else group(v)


def group(v):
    """Integers as the Record writes them: groups of three digits from five digits on."""
    return str(int(v)) if abs(int(v)) < 10000 else f"{int(v):,}".replace(",", " ")


def sci(x):
    """Shares and large counts as the Record writes them: 4.6451e-6, 3.4544e11."""
    mantissa, exponent = f"{x:.4e}".split("e")
    return f"{mantissa}e{int(exponent)}"


# ---- arithmetic modulo q -------------------------------------------------------------------

def order(a, q):
    """Multiplicative order of a modulo the prime q, from the prime factors of q - 1."""
    k, m, p = q - 1, q - 1, 2
    while m > 1:
        if m % p == 0:
            while m % p == 0:
                m //= p
            while k % p == 0 and pow(a, k // p, q) == 1:
                k //= p
        p += 1
    return k


def powmod(a, e, q):
    """a^e mod q elementwise, by squaring; all products stay below q^2 < 2^47."""
    a = np.asarray(a, dtype=np.int64) % q
    out = np.ones_like(a)
    while e:
        if e & 1:
            out = out * a % q
        a, e = a * a % q, e >> 1
    return out


@lru_cache(maxsize=None)
def inverses(q):
    """1/x mod q for every x (0 for x = 0); int32, so every product with it takes an int64."""
    return powmod(np.arange(q), q - 2, q).astype(np.int32)


# ---- algorithms ----------------------------------------------------------------------------

ZETAS203 = [pow(17, bitrev(i, 7), 3329) for i in range(128)]          # zetas[i] = 17^BitRev7(i)
ZETAS204 = [pow(1753, bitrev(m, 8), 8380417) for m in range(256)]     # zetas[m] = 1753^brv8(m)
GAMMAS203 = np.array([pow(17, 2 * bitrev(i, 7) + 1, 3329) for i in range(128)], dtype=np.int64)


def butterflies(x, q, zetas, last):
    """The loops of FIPS 203, Algorithm 9 (len down to 2) and FIPS 204, Algorithm 41 (len down
    to 1): zetas[1], zetas[2], ... in turn, t = zeta x[j + len], x[j + len] = x[j] - t,
    x[j] = x[j] + t, for every column of x at once."""
    x, k, length = x % q, 0, 128
    while length >= last:
        for start in range(0, 256, 2 * length):
            k += 1
            low, high = slice(start, start + length), slice(start + length, start + 2 * length)
            t = zetas[k] * x[high] % q
            x[high], x[low] = (x[low] - t) % q, (x[low] + t) % q
        length //= 2
    return x


def inverse_butterflies(x, q, zetas, first, factor, fips204_form):
    """The loops of FIPS 203, Algorithm 10 (len from 2, zetas[127] down to zetas[1]) and FIPS 204,
    Algorithm 42 (len from 1, zetas[255] down to zetas[1]): t = x[j], x[j] = t + x[j + len] and
    x[j + len] = zeta (x[j + len] - t), which FIPS 204 writes z = -zetas[m],
    x[j + len] = z (t - x[j + len]); at the end every entry times the factor n^-1."""
    x, k, length = x % q, len(zetas) - 1, first
    while length <= 128:
        for start in range(0, 256, 2 * length):
            low, high = slice(start, start + length), slice(start + length, start + 2 * length)
            t = x[low].copy()
            x[low] = (t + x[high]) % q
            if fips204_form:
                x[high] = (q - zetas[k]) * ((t - x[high]) % q) % q
            else:
                x[high] = zetas[k] * ((x[high] - t) % q) % q
            k -= 1
        length *= 2
    return x * factor % q


fips203 = lambda x: butterflies(x, 3329, ZETAS203, 2)
fips204 = lambda x: butterflies(x, 8380417, ZETAS204, 1)
fips203_inverse = lambda y: inverse_butterflies(y, 3329, ZETAS203, 2, 3303, False)
fips204_inverse = lambda y: inverse_butterflies(y, 8380417, ZETAS204, 1, 8347681, True)


def radix2(x, w, q):
    """y_i = sum_j x_j w^(i j) for every column, by splitting into even and odd j (my own)."""
    n = len(x)
    if n == 1:
        return x % q
    even, odd = radix2(x[0::2], w * w % q, q), radix2(x[1::2], w * w % q, q)
    t = np.array([pow(w, i, q) for i in range(n // 2)], dtype=np.int64)[:, None] * odd % q
    return np.concatenate([(even + t) % q, (even - t) % q])


def schoolbook(f, g, q, sign):
    """f g mod X^256 - sign for every column (sign 1: cyclic, sign -1: X^256 = -1)."""
    c = np.zeros((512, f.shape[1]), dtype=np.int64)
    for i in range(256):
        c[i:i + 256] = (c[i:i + 256] + f[i] * g) % q
    return (c[:256] + sign * c[256:]) % q


def base_multiplication(f, g, q):
    """FIPS 203, Algorithms 11 and 12: (a0 + a1 X)(b0 + b1 X) mod X^2 - 17^(2 BitRev7(i) + 1)."""
    h = np.empty_like(f)
    h[0::2] = (f[0::2] * g[0::2] + f[1::2] * g[1::2] % q * GAMMAS203[:, None]) % q
    h[1::2] = (f[0::2] * g[1::2] + f[1::2] * g[0::2]) % q
    return h


# ---- the ten checks ------------------------------------------------------------------------

def matrix(points, q):
    W = np.ones((len(points), len(points)), dtype=np.int64)
    for j in range(1, len(points)):
        W[:, j] = W[:, j - 1] * points % q
    return W


def coset(points, h, w, q):
    """k_i with g_i = h w^k_i, or -1 where g_i is not in the coset."""
    log = {pow(w, k, q): k for k in range(len(points))}
    return np.array([log.get(int(g) * pow(h, -1, q) % q, -1) for g in points])


def make(name, q, M, c, ref_in, constant, inputs, outputs, algorithm, k, rho):
    """A check: its outputs are M times its inputs, and c_r M = constant e_(ref_in[r]). One error
    a at output i gives s_r = a z_i u_i^r, with z = c_0 and the locator u = c_1 / c_0."""
    inv = inverses(q)
    loc = c[1] * inv[c[0]] % q
    where = np.full(q, -1, dtype=np.int16)
    where[loc] = np.arange(len(M))
    return SimpleNamespace(name=name, q=q, n=len(M), M=M, c=c, ref_in=np.asarray(ref_in),
                           constant=constant, inputs=inputs, outputs=outputs, algorithm=algorithm,
                           k=k, natural=np.argsort(k), rho=rho, loc=loc, scale=c[0],
                           unscale=inv[c[0]].astype(np.int64), where=where)


def forward(name, q, points, h, w, half, algorithm):
    """y_i = sum_j x_j g_i^j with g_i = h w^k_i; references c_r[i] = g_i^(-r), constant n at x_r."""
    points = np.array(points, dtype=np.int64)
    io = np.arange(256) if half is None else np.arange(half, 256, 2)
    c = np.stack([powmod(points, q - 1 - r, q) for r in range(REFS)])
    t = make(name, q, matrix(points, q), c, np.arange(REFS), len(points), io, io, algorithm,
             coset(points, h, w, q), 1)
    t.points, t.h, t.w = points, h, w
    return t


def inverse(f, algorithm):
    """x = W^-1 y with W^-1[j, i] = n^-1 g_i^(-j); reference r is the row of W at the output i_r
    with g = h w^r, so c_r W^-1 = e_(i_r), the constant 1, and z_j = h^j, u_j = w^j."""
    q, n = f.q, f.n
    rows = [int(np.flatnonzero(f.k == r)[0]) for r in range(REFS)]
    M = pow(n, -1, q) * matrix(powmod(f.points, q - 2, q), q).T % q
    t = make(f"{f.name}, inverse", q, M, f.M[rows], rows, 1, f.outputs, f.inputs, algorithm,
             np.arange(n), f.h)
    t.points, t.h, t.w = f.points, f.h, f.w
    return t


def cyclic(w, q=7681):
    f = forward("cyclic", q, [pow(w, i, q) for i in range(256)], 1, w, None,
                lambda x: radix2(x, w, q))
    return f, lambda y: radix2(y, pow(w, -1, q), q) * pow(256, -1, q) % q


def negacyclic(psi, q=7681):
    """Points psi^(2i+1) = psi w^i: the cyclic transform of x_j psi^j with w = psi^2."""
    w = psi * psi % q
    twist = np.array([pow(psi, j, q) for j in range(256)], dtype=np.int64)[:, None]
    untwist = np.array([pow(psi, -j, q) * pow(256, -1, q) % q for j in range(256)])[:, None]
    f = forward("negacyclic", q, [pow(psi, 2 * i + 1, q) for i in range(256)], psi, w, None,
                lambda x: radix2(x * twist % q, w, q))
    return f, lambda y: radix2(y, pow(w, -1, q), q) * untwist % q


def all_checks():
    kem = [pow(17, 2 * bitrev(i, 7) + 1, 3329) for i in range(128)]
    dsa = [pow(1753, 2 * bitrev(i, 8) + 1, 8380417) for i in range(256)]
    pairs = [cyclic(W_E1), negacyclic(PSI_E1),
             (forward("ML-KEM, even half", 3329, kem, 17, 289, 0, fips203), fips203_inverse),
             (forward("ML-KEM, odd half", 3329, kem, 17, 289, 1, fips203), fips203_inverse),
             (forward("ML-DSA", 8380417, dsa, 1753, 1753 ** 2 % 8380417, None, fips204),
              fips204_inverse)]
    return [f for f, _ in pairs] + [inverse(f, a) for f, a in pairs]


def against_algorithm(t, x, units=True):
    """Outputs of the algorithm that differ from the matrix form, on the 256 unit vectors (for a
    half of ML-KEM the inputs of the other half must leave this half at 0) and on the inputs x."""
    expected = np.zeros((t.n, 256), dtype=np.int64)
    expected[:, t.inputs] = t.M
    unit = np.count_nonzero(t.algorithm(np.eye(256, dtype=np.int64))[t.outputs] != expected)
    return (int(unit) if units else 0,
            int(np.count_nonzero(t.algorithm(x)[t.outputs] != t.M @ x[t.inputs] % t.q)))


def rows_of(t, x, units=True):
    """Rows of collapse.csv and orders.csv, and the outputs that differ from the algorithm."""
    q, n, inv = t.q, t.n, inverses(t.q)
    collapse = []
    for r in range(REFS):
        v = t.c[r] @ t.M % q                 # c_r M, for all inputs at once
        at = np.flatnonzero(v)
        p = int(at[0]) if len(at) == 1 else -1
        collapse.append(strs(t.name, q, n, r, len(at), p, v[p] if p >= 0 else 0,
                             t.inputs[p] if p >= 0 else -1))
    ratios = lambda c, seq: len(np.unique(c[seq[1:]] * inv[c[seq[:-1]]] % q))
    counts = [ratios(t.c[r], seq) for r in range(1, REFS) for seq in (np.arange(n), t.natural)]
    wrong = against_algorithm(t, x, units)
    return collapse, strs(t.name, *counts, sorted(t.k.tolist()) == list(range(n)),
                          len(np.unique(t.loc)), sum(wrong)), wrong


def horner(t, x, rng):
    """Natural order: the outputs read at the addresses of k = 0, 1, ... and Horner's rule with the
    multiplier w^-r give n h^r x_r; one error at k gives s1/s0 = w^-k."""
    q, n, cols = t.q, t.n, np.arange(x.shape[1])
    y, address = t.algorithm(x), t.outputs[t.natural]
    k0, a = rng.integers(0, n, len(cols)), rng.integers(1, q, len(cols))
    wrong = y.copy()
    wrong[address[k0], cols] = (wrong[address[k0], cols] + a) % q
    s = {}
    for name, z in (("clean", y), ("error", wrong)):
        for r in range(REFS):
            acc, step = np.zeros(len(cols), dtype=np.int64), pow(t.w, -r, q)
            for k in range(n - 1, -1, -1):
                acc = (acc * step + z[address[k]]) % q
            s[name, r] = (acc - n * pow(t.h, r, q) % q * x[t.inputs[r]]) % q
    clean = sum(int(np.count_nonzero(s["clean", r])) for r in range(REFS))
    locator = s["error", 1] * inverses(q)[s["error", 0]] % q
    return address, clean, int(np.count_nonzero(locator != [pow(t.w, -int(k), q) for k in k0]))


# ---- decision ------------------------------------------------------------------------------

def alphabet(q):
    """Errors +-2^(2s+d) of one level of the cell of slice s at the input digit d, with ceil(b/2)
    slices and b digits for the b bits of q (2-bit cells, 1-bit digits)."""
    bits = q.bit_length()
    slices, digits = -(-bits // CELL), -(-bits // DIGIT)
    exponents = {CELL * s + DIGIT * d for s in range(slices) for d in range(digits)}
    powers = np.array(sorted({pow(2, e, q) for e in exponents}), dtype=np.int64)
    return (np.unique(np.concatenate([powers, q - powers])), powers,
            (bits, slices, digits, len(exponents), max(exponents)))


def members(q, values):
    table_ = np.zeros(q, dtype=bool)
    table_[values] = True
    return table_


def decode(s, t):
    """Verdict (0 clean, 1 one error, 2 rejected), output and value, by my own rule: s0 != 0,
    s0 s2 = s1^2, the locator s1/s0 found in a table of size q, and the value s0 / z_i."""
    q = t.q
    s0, s1, s2 = (np.asarray(v, dtype=np.int64) for v in s)
    at = t.where[s1 * inverses(q)[s0] % q].astype(np.int64)
    single = (s0 != 0) & ((s0 * s2 - s1 * s1) % q == 0) & (at >= 0)
    verdict = np.where((s0 | s1 | s2) == 0, 0, np.where(single, 1, 2))
    return verdict, np.where(single, at, -1), np.where(single, s0 * t.unscale[at] % q, 0)


def singular_triples(t):
    """Triples i < j < k whose matrix [1; u; u^2] has determinant 0, by cofactors."""
    u, q, count = t.loc, t.q, 0
    j, k = np.triu_indices(t.n, 1)
    for i in range(t.n - 2):
        keep = j > i
        a, b, c = u[i], u[j[keep]], u[k[keep]]
        det = (b * (c * c % q) - c * (b * b % q) - a * (c * c % q) + c * (a * a % q)
               + a * (b * b % q) - b * (a * a % q)) % q
        count += int(np.count_nonzero(det == 0))
    return count


def decision_row(report, t, rng):
    """Row of decision.csv: every single error through my decoder; the pairs by counting."""
    q, n = t.q, t.n
    A = alphabet(q)[0]
    if q < 2 ** 14:                          # every nonzero value at every output
        values = np.broadcast_to(np.arange(1, q), (n, q - 1))
    else:                                    # distinct random values, then the alphabet
        member, rows = members(q, A), []
        for row in rng.integers(1, q, (n, 2 * P["SINGLE_VALUES"])):
            row = row[~member[row]]
            rows.append(row[np.sort(np.unique(row, return_index=True)[1])][:P["SINGLE_VALUES"]])
        values = np.concatenate([np.array(rows), np.broadcast_to(A, (n, len(A)))], axis=1)
    report.count(f"{t.name}: values of the single errors distinct at every output", n,
                 sum(len(np.unique(row)) != values.shape[1] for row in values))
    verdict, at, value = decode([values * t.c[r][:, None] % q for r in range(REFS)], t)
    repaired = np.count_nonzero((verdict == 1) & (at == np.arange(n)[:, None]) & (value == values))
    # Pairs: s0 s2 - s1^2 = a b z_i z_j (u_i - u_j)^2, so a pair can be clean or taken as one
    # error only if u_i = u_j or a b z_i z_j = 0. I count both cases; if neither occurs, none is.
    a, b = (v.ravel() for v in np.meshgrid(A, A, indexing="ij"))
    equal = sum(comb(int(m), 2) for m in np.unique(t.loc, return_counts=True)[1])
    zero = int(np.count_nonzero(a * b % q == 0)) + int(np.count_nonzero(t.scale == 0))
    report.count(f"{t.name}: pairs of outputs with equal locators", comb(n, 2), equal)
    report.count(f"{t.name}: alphabet pairs with a b = 0, outputs with z = 0", len(a) + n, zero)
    report.count(f"{t.name}: singular 3 x 3 systems over all triples of outputs", comb(n, 3),
                 singular_triples(t))
    # s0 = 0: z_i = rho^i (rho = 1 forward, h inverse), so a z_i + b z_j = rho^i (a + b rho^d)
    # with d = j - i, which n - d pairs of outputs have; and directly over every pair of outputs
    report.equal(f"{t.name}: z_i = rho^i", [pow(t.rho, i, q) for i in range(n)], t.scale)
    member = members(q, A)
    by_distance = sum((n - d) * int(np.count_nonzero(member[(q - A) * pow(t.rho, d, q) % q]))
                      for d in range(1, n))
    by_pairs = sum(int(np.count_nonzero(np.isin(A[None, :] * t.scale[i + 1:, None] % q,
                                                (q - A) * t.scale[i] % q))) for i in range(n - 1))
    report.equal(f"{t.name}: s0 = 0, by the distance of the outputs and over every pair",
                 [by_distance], [by_pairs])
    if t.rho == 1:
        report.equal(f"{t.name}: value pairs with a + b = 0 are the pairs a, -a",
                     (a + b) % q == 0, b == q - a)
    hidden = 0 if equal == zero == 0 else -1     # -1: not settled this way
    return strs(t.name, len(A), values.size, values.shape[1], repaired, comb(n, 2) * len(A) ** 2,
                by_distance, hidden, hidden)


# ---- random inputs and errors of this script -----------------------------------------------

def horner_syndromes(t, y, x):
    """Forward: the outputs read at the address of the point h w^k for k = n - 1 down to 0,
    acc = acc w^-r + y, and the reference constant n h^r: S_r = h^r s_r."""
    q, S = t.q, []
    for r in range(REFS):
        acc, step = np.zeros(y.shape[1], dtype=np.int64), pow(t.w, -r, q)
        for k in range(t.n - 1, -1, -1):
            acc = (acc * step + y[t.natural[k]]) % q
        S.append((acc - t.n * pow(t.h, r, q) % q * x[t.inputs[r]]) % q)
    return S


def errors(t, rng, count):
    """Random inputs of mine through the algorithm, syndromes from outputs and inputs, and errors
    at distinct random outputs: one, a random pair, a pair that cancels in s0, an alphabet pair
    and a random triple. For the forward checks also the syndromes of Horner's rule."""
    q, n, cols = t.q, t.n, np.arange(count)
    x = rng.integers(0, q, (256, count))
    out = t.algorithm(x)[t.outputs]
    syndromes = lambda y, c=cols, x=x: [(t.c[r] @ y - t.constant * x[t.inputs[t.ref_in[r]], c])
                                        % q for r in range(REFS)]
    picks = np.argsort(rng.random((count, n)), axis=1)[:, :3].T
    value, z, u = rng.integers(1, q, (3, count)), t.scale[picks], t.loc[picks]
    cancel = np.stack([value[0], (q - value[0]) * z[0] % q * t.unscale[picks[1]] % q])
    letters = rng.choice(alphabet(q)[0], (2, count))

    def hit(values):
        y = out.copy()
        for v, p in zip(values, picks):
            y[p, cols] = (y[p, cols] + v) % q
        s = syndromes(y)
        return y, s, decode(s, t)

    result = {"clean": (np.stack(syndromes(out)) == 0).all(axis=0)}
    y, s, (verdict, at, found) = hit(value[:1])
    one_error = y.copy()
    if t.constant != 1:                      # forward: Horner over the addresses of k
        hr = [pow(t.h, r, q) for r in range(REFS)]
        H, H1 = horner_syndromes(t, out, x), horner_syndromes(t, y, x)
        result["horner_equal"] = np.all([(H[r] == hr[r] * c % q) & (H1[r] == hr[r] * d % q) for
                                         r, (c, d) in enumerate(zip(syndromes(out), s))], axis=0)
        by_k = np.full(q, -1, dtype=np.int32)
        by_k[[pow(t.w, -k, q) for k in range(n)]] = np.arange(n)
        k = by_k[H1[1] * inverses(q)[H1[0]] % q]          # locator w^-k, value H_0 = s0
        ok = (H1[0] != 0) & ((H1[0] * H1[2] - H1[1] * H1[1]) % q == 0) & (k >= 0)
        at_k = np.where(ok, t.natural[k], -1)
        fixed = y.copy()
        fixed[at_k[ok], cols[ok]] = (fixed[at_k[ok], cols[ok]] - H1[0][ok]) % q
        result["horner_single"] = (at_k == picks[0]) & (fixed == out).all(axis=0)
    # residues: signed or lazily reduced representatives change nothing; inputs and outputs in
    # Montgomery form (times R) give R s, the same locator and the value R a
    signed = np.where(one_error > q // 2, one_error - q, one_error)
    lazy = one_error + q * rng.integers(0, 2, one_error.shape)
    R = MONTGOMERY[q] % q
    sm = syndromes(one_error * R % q, x=x * R % q)
    vm, am, fm = decode(sm, t)
    result["residues"] = (np.all([(a == c) & (b == c) & (m == R * c % q) for a, b, m, c in
                                  zip(syndromes(signed), syndromes(lazy), sm, s)], axis=0)
                          & (vm == 1) & (am == picks[0]) & (fm == R * value[0] % q))
    fix = np.flatnonzero(verdict == 1)
    y[at[fix], fix] = (y[at[fix], fix] - found[fix]) % q
    result["single"] = (at == picks[0]) & (y == out).all(axis=0)
    _, s, (verdict, _, _) = hit(value[:2])
    result["identity"] = ((s[0] * s[2] - s[1] * s[1]) % q, value[0] * value[1] % q
                          * (z[0] * z[1] % q) % q * ((u[0] - u[1]) ** 2 % q) % q)
    result["pair"] = verdict == 2
    _, s, (verdict, _, _) = hit(cancel)
    result["cancel"] = (s[0] == 0) & (verdict == 2)
    _, s, (verdict, _, _) = hit(letters)
    result["letters"] = (s[0] == 0, (letters[0] * z[0] + letters[1] * z[1]) % q == 0, verdict == 2)
    # a triple taken as one error must be a quadruple with zero syndromes, with a fourth output
    y, _, (verdict, at, found) = hit(value)
    one = np.flatnonzero(verdict == 1)
    y[at[one], one] = (y[at[one], one] - found[one]) % q
    result["triple"] = verdict
    result["fourth"] = ((at[one] != picks[:, one]).all(axis=0)
                        & (np.stack(syndromes(y[:, one], one)) == 0).all(axis=0))
    return result


def input_errors(t, rng):
    """A wrong input coefficient p, the same on every row of the array, gives the output of another
    input: the syndromes see it only where p is the input of a reference."""
    q = t.q
    x = rng.integers(0, q, (256, 1))
    out = t.algorithm((x + np.eye(256, dtype=np.int64)) % q)[t.outputs]
    seen = np.stack([(t.c[r] @ out - t.constant * x[t.inputs[t.ref_in[r]], 0]) % q != 0
                     for r in range(REFS)])
    expected = np.zeros_like(seen)
    expected[np.arange(REFS), t.inputs[t.ref_in]] = True
    return seen, expected


# ---- three and four errors -----------------------------------------------------------------

def solver(t, anchor):
    """Counts per (j, k) of the patterns of alphabet values at (anchor, j, k) taken as one error,
    and of the silent quadruples through (anchor, j, k). For a pair (anchor, j; a, b) with
    syndromes s and a third output k, the only pair (k, m; c, d) with the same syndromes has
    d (u_m - u_k) = s1 - u_k s0 = t1 and d u_m (u_m - u_k) = s2 - u_k s1 = t2: u_m = t2 / t1,
    d = t1 / (u_m - u_k), c = s0 - d. Then (a, b, -c) is taken as one error at m when c is in the
    alphabet, and (a, b, -c, -d) is silent when d is too. At an inverse the value e at output j
    enters as e z_j (z_j = h^j): the solver works on e z and divides by z before the alphabet.
    A pattern and its negative count alike, so a runs over the positive half of the alphabet and
    every pattern found counts twice."""
    q, n, u, inv, where, z = t.q, t.n, t.loc, inverses(t.q), t.where, t.scale
    A, half, _ = alphabet(q)
    member = members(q, A)
    a, b = (v.ravel() for v in np.meshgrid(half, A, indexing="ij"))
    a = a * z[anchor] % q
    taken, silent = np.zeros((n, n), dtype=np.int64), np.zeros((n, n), dtype=np.int64)
    for j in range(n):
        if j == anchor:
            continue
        k = np.setdiff1d(np.arange(n), [anchor, j])
        bj = b * z[j] % q
        s0 = (a + bj) % q
        s1 = (a * u[anchor] + bj * u[j]) % q
        s2 = (a * (u[anchor] ** 2 % q) + bj * (u[j] ** 2 % q)) % q
        t1 = (s1[:, None] - u[k] * s0[:, None]) % q
        t2 = (s2[:, None] - u[k] * s1[:, None]) % q
        um = t2 * inv[t1] % q
        m = where[um]
        p, x = np.nonzero((m >= 0) & (t1 != 0))
        m, um = m[p, x], um[p, x]
        d = t1[p, x] * inv[(um - u[k][x]) % q] % q
        c = (s0[p] - d) % q * t.unscale[k[x]] % q
        d = d * t.unscale[m] % q
        ok = (m != k[x]) & (m != j) & (m != anchor) & member[c]
        np.add.at(taken[j], k[x[ok]], 2)
        np.add.at(silent[j], k[x[ok & member[d]]], 2)
    return taken, silent


def brute_force(t, anchor, pairs):
    """Every pattern of alphabet values at (anchor, j, k) through my decoder: those taken as one
    error, and those whose value is in the alphabet too (one silent quadruple each)."""
    q, u, z = t.q, t.loc, t.scale
    A = alphabet(q)[0]
    member = members(q, A)
    zero, one, two = (A[:, None] * (z * powmod(u, r, q) % q) % q for r in range(3))
    sum3 = lambda m, j, k: ((m[:, anchor][:, None, None] + m[:, j][None, :, None]
                             + m[:, k][None, None, :]) % q).ravel()
    out = []
    for j, k in pairs:
        s0, s1, s2 = sum3(zero, j, k), sum3(one, j, k), sum3(two, j, k)
        hit = np.flatnonzero((s0 * s2 - s1 * s1) % q == 0)
        verdict, _, value = decode([s0[hit], s1[hit], s2[hit]], t)
        out.append([int(np.count_nonzero(verdict == 1)),
                    int(np.count_nonzero((verdict == 1) & member[value]))])
    return out


def any_values(t, i, j, k):
    """Pairs (a, b) of nonzero values at the outputs i and j for which some value at k makes the
    triple be taken as one error (the solver above with values of any kind): (n - 3)(q - 1)."""
    q, u, z, inv, where = t.q, t.loc, t.scale, inverses(t.q), t.where
    zi, zj, ui, uj, uk = (int(v) for v in (z[i], z[j], u[i], u[j], u[k]))
    b, count = np.arange(1, q, dtype=np.int64)[None, :] * zj % q, 0
    for start in range(1, q, 256):
        a = np.arange(start, min(start + 256, q), dtype=np.int64)[:, None] * zi % q
        s0, s1, s2 = (a + b) % q, (a * ui + b * uj) % q, (a * (ui * ui % q) + b * (uj * uj % q)) % q
        t1, t2 = (s1 - uk * s0) % q, (s2 - uk * s1) % q
        m = where[t2 * inv[t1] % q]
        count += int(np.count_nonzero((t1 != 0) & (m >= 0) & (m != i) & (m != j) & (m != k)))
    return count


# ---- log and Record ------------------------------------------------------------------------

def log_table(text, name):
    """The table printed in the log after the line with its name. Its columns are right-aligned,
    so each ends where its name ends in the header (empty cells stay empty), and the table ends
    at the first shorter line."""
    lines = [line.split("] ", 1)[1] for line in text.splitlines() if "] " in line] + [name, ""]
    start = lines.index(name) + 1
    ends = [m.end() for m in re.finditer(r"\S+", lines[start])]
    cut = lambda line: [line[a:b].strip() for a, b in zip([0] + ends[:-1], ends)]
    return [cut(line) for line in takewhile(lambda line: ends and len(line) >= ends[-1],
                                            lines[start:])]


# numbers of a text outside code spans: 4.6451e-6, or integers with groups of three digits after a
# space (1 966 080); digits joined to letters or _ (G1, x_0, s0) are names
numbers = lambda text: re.findall(r"(?<![\w.])\d+\.\d+e-?\d+\b|\b\d+(?: \d{3})*\b",
                                  re.sub(r"`[^`]*`", "", text))


def check_record(report, run, log, mine, gates, checks):
    """Each item is a passage of the Record written from my own results; it must be there."""
    report.say("G. Record of the protocol (R4)")
    record = " ".join((ROOT / PROTOCOL).read_text().split("## Record", 1)[-1].split())
    stamps = [datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
              for s in re.findall(r"^\[(\S+ \S+) JST\]", log, re.M)] or [datetime.min]
    collapse = mine["collapse"][1:]
    orders, decision, ends = ({r[0]: r for r in mine[name][1:]}
                              for name in ("orders", "decision", "end_to_end"))
    ring, limits = mine["ring"][1:], {r[0]: r for r in mine["limits"][1:]}
    n = {r[0]: r[2] for r in collapse}
    forward = [name for name in orders if "inverse" not in name]
    inverse_ = [name for name in orders if "inverse" in name]
    full, half = ({n[f] for f in forward if ("ML-KEM" in f) == kem} for kem in (False, True))
    refs = lambda name, letter: ", ".join(f"{letter}_{r[7]}" for r in collapse if r[0] == name)
    word = lambda v: WORD.get(int(v), str(v))
    cyc, neg, kem, odd, dsa, icyc, ineg, ikem, iodd, idsa = (decision[name] for name in decision)
    fwd_ratio = {f: orders[f][1] for f in forward}
    lim = [limits[label] for label in ("cyclic, negacyclic", "ML-KEM, each half", "ML-DSA")]
    inv = [limits[f"{label}, inverse"] for label in ("cyclic", "negacyclic", "ML-KEM, each half",
                                                     "ML-DSA")]
    share = lambda row, i: sci(int(row[i]) / int(row[i - 1]))
    shared = lambda row, i: "none" if int(row[i]) == 0 else f"{group(row[i])} ({share(row, i)})"
    natural = all(list(t.natural) == list(range(t.n)) for t in checks[5:])
    items = [
        ("run, start and end from the log", run.name == f"{stamps[0]:%Y%m%d_%H%M}",
         f"Formal run `{run.name}` ({stamps[0]:%H:%M} to {stamps[-1]:%H:%M} JST)"),
        ("tables and log of the run", bool(log) and all((run / f"{t}.csv").is_file()
                                                         for t in COLUMNS),
         f"tables in `results/E0.1/{run.name}/`, log `logs/E0.1/E0.1_{run.name}.log`"),
        ("gates", all(gates.values()), f"G1 to G{len(gates)} PASS"),
        ("G1, forward", gates["G1"] and len(full) == len(half) == 1,
         f"for every transform and r = {', '.join(map(str, range(REFS)))}, c_r W has one nonzero "
         f"entry, n ({min(full)}, or {min(half)} for each half of ML-KEM), at the input x_r of "
         f"that transform ({refs('ML-KEM, even half', 'x')} for the even half of ML-KEM, "
         f"{refs('ML-KEM, odd half', 'x')} for the odd half)."),
        ("G1, inverse", gates["G1"] and refs("cyclic, inverse", "y") == refs("negacyclic, inverse",
                                                                             "y"),
         f"For every inverse c_r W^-1 has one entry {collapse[-1][6]}, at the input y_(i_r) with "
         f"the point h w^r: "
         f"{refs('cyclic, inverse', 'y')} for the cyclic and the negacyclic inverse, "
         f"{refs('ML-KEM, even half, inverse', 'y')} for the even half of ML-KEM, "
         f"{refs('ML-KEM, odd half, inverse', 'y')} for the odd half, and "
         f"{refs('ML-DSA, inverse', 'y')} for ML-DSA."),
        ("G2", gates["G2"] and {r[1] for r in ring} == {str(P["RING_PRODUCTS"])},
         f"no output of the matrix form differs from the algorithm, on every unit vector and "
         f"{P['RANDOM_INPUTS']} random inputs, for the {word(len(forward))} transforms and their "
         f"inverses; the {P['RING_PRODUCTS']} ring products of each of the {word(len(ring))} rings "
         f"agree with the product in the transform domain."),
        ("G3, G4", gates["G3"] and gates["G4"] and natural
         and len({v for i in inverse_ for v in orders[i][1:5]}) == 1
         and all(orders[f][1] == orders[f][3] for f in forward)
         and fwd_ratio["cyclic"] == fwd_ratio["negacyclic"]
         and fwd_ratio["ML-KEM, even half"] == fwd_ratio["ML-KEM, odd half"],
         f"n distinct locators for all {word(len(orders))} checks. In output order the weights of "
         f"{' and of '.join(f'r = {r}' for r in range(1, REFS))} have "
         f"{word(fwd_ratio['cyclic'])} ratio for the cyclic and the negacyclic transform, "
         f"{fwd_ratio['ML-KEM, even half']} for ML-KEM and {fwd_ratio['ML-DSA']} for ML-DSA; in "
         f"natural order one ratio for all, with every output read once. The inverses read their "
         f"outputs in natural order, with {word(orders[inverse_[0]][1])} ratio."),
        ("G5, single errors", all(r[2] == r[4] for r in decision.values())
         and [r[1:4] for r in (cyc, neg, kem, odd, dsa)] == [r[1:4] for r in
                                                             (icyc, ineg, ikem, iodd, idsa)]
         and cyc[1:4] == neg[1:4] and kem[1:4] == odd[1:4]
         and int(dsa[3]) == P["SINGLE_VALUES"] + int(dsa[1]),
         f"every single error located and valued, forward and inverse: {group(cyc[2])} for the "
         f"cyclic and "
         f"for the negacyclic transform (all {cyc[3]} values at {n['cyclic']} outputs), "
         f"{group(kem[2])} for each half of ML-KEM (all {kem[3]} values at "
         f"{n['ML-KEM, even half']} outputs), {group(dsa[2])} for ML-DSA ({dsa[3]} values at "
         f"{n['ML-DSA']} outputs: {P['SINGLE_VALUES']} random and the {dsa[1]} of its alphabet; "
         f"for the other values the repair follows from the locator and the identity above)."),
        ("G5, pairs", all(r[7] == r[8] == "0" for r in decision.values())
         and [r[5] for r in (cyc, neg, kem, odd, dsa)] == [r[5] for r in
                                                           (icyc, ineg, ikem, iodd, idsa)]
         and cyc[5] == neg[5] and kem[5] == odd[5],
         f"Every pair of outputs with every ordered pair of values of the alphabet: "
         f"{group(cyc[5])} for the cyclic and for the negacyclic transform, {group(kem[5])} for "
         f"each half of ML-KEM (alphabet of {kem[1]} values) and {group(dsa[5])} for ML-DSA, the "
         f"same numbers for the inverses; none undetected, none taken as a single error."),
        ("G5, s0 = 0", cyc[6] == neg[6] and kem[6] == odd[6] and ikem[6] == iodd[6],
         f"s0 = 0 for {group(cyc[6])}, {group(kem[6])} and {group(dsa[6])} of the forward pairs, "
         f"the pairs a, -a, which the reference r = 0 alone would miss; for the inverses, where "
         f"the values enter with the factor h^j, for {none(icyc[6])} (cyclic), {none(ineg[6])} "
         f"(negacyclic), {none(ikem[6])} (each half of ML-KEM) and {none(idsa[6])} (ML-DSA)."),
        ("G5, end to end", all(r[1:] == [str(P["RANDOM_INPUTS"])] * (4 if "inverse" in name else 6)
                               + ["", ""] * ("inverse" in name) for name, r in ends.items()),
         f"End to end, for all {word(len(ends))} checks and {P['RANDOM_INPUTS']} inputs each: "
         f"every output clean, every single error repaired, every pair rejected; for the "
         f"{word(len(forward))} forward checks the recurrence of Horner gives h^r s_r and the same "
         f"repair on all {P['RANDOM_INPUTS']} inputs."),
        ("limits, forward", True,
         f"of the {sci(int(lim[0][3]))} triples with values of the alphabet at the cyclic or the "
         f"negacyclic transform, {group(lim[0][4])} are taken as one error ({share(lim[0], 4)}, "
         f"against {sci(float(lim[0][7]))} for nonzero values of any kind), and {group(lim[0][6])} of the "
         f"{sci(int(lim[0][5]))} quadruples are silent ({share(lim[0], 6)}); each half of ML-KEM "
         f"{group(lim[1][4])} of {sci(int(lim[1][3]))} ({share(lim[1], 4)}, against "
         f"{sci(float(lim[1][7]))}) and {group(lim[1][6])} of {sci(int(lim[1][5]))} "
         f"({share(lim[1], 6)}); ML-DSA {none(lim[2][4])} of {sci(int(lim[2][3]))} (against "
         f"{sci(float(lim[2][7]))} for nonzero values of any kind) and {none(lim[2][6])} of "
         f"{sci(int(lim[2][5]))}."),
        ("limits, inverses", inv[0][3:] == lim[0][3:] and inv[1][3] == lim[0][3]
         and inv[2][3] == lim[1][3] and inv[3][3] == lim[2][3],
         f"For the inverses: cyclic as forward; negacyclic {shared(inv[1], 4)} and "
         f"{shared(inv[1], 6)}; each half of ML-KEM {shared(inv[2], 4)} and {shared(inv[2], 6)}; "
         f"ML-DSA {shared(inv[3], 4)} and {shared(inv[3], 6)}."),
    ]
    traced = Counter()
    for label, holds, passage in items:
        if not report.count(f"Record, {label}", 1, 0 if holds and passage in record else 1):
            report.say(f"    expected: {passage}")
        traced += Counter(numbers(passage))
    left = Counter(numbers(record)) - traced
    report.count("numbers of the Record not traced by an item above", len(numbers(record)),
                 sum(left.values()))
    if left:
        report.say(f"    not traced: {sorted(left)}")


def check_statements(report, mine):
    """Numbers of the construction and the parts of the protocol, from my own values."""
    report.say("H. statements of the protocol")
    text = " ".join((ROOT / PROTOCOL).read_text().split("## Record", 1)[0].split())
    tops, halves, sizes = [], [], []
    for q in (7681, 3329, 8380417):
        A, _, (_, _, _, kinds, top) = alphabet(q)
        tops.append(top)
        halves.append(order(2, q) // 2)
        sizes.append(len(A))
    items = [
        ("roots modulo 7681", pow(PSI_E1, 2, 7681) == W_E1 and order(W_E1, 7681) == 256
         and order(PSI_E1, 7681) == 512,
         f"Cyclic: h = 1, w = {W_E1} mod 7681 (the root of E1). Negacyclic: h = psi = {PSI_E1} "
         f"with psi^2 = w."),
        ("roots of ML-KEM", order(17, 3329) == 256, f"(h = 17, w = {17 ** 2 % 3329})"),
        ("values of any kind", mine.get("any_values", False),
         "For nonzero values of any kind the share of triples taken as one is (n - 3)/(q - 1)^2"),
        ("alphabet", all(h > t for h, t in zip(halves, tops)),
         f"exponents 0 to {tops[0]} (q = 7681), 0 to {tops[1]} (3329) and 0 to {tops[2]} "
         f"(8380417); the half order of 2 ({', '.join(group(h) for h in halves)}) exceeds the "
         f"largest exponent, so the +-2^e are distinct: {sizes[0]}, {sizes[1]} and {sizes[2]} "
         f"values."),
    ]
    for label, holds, passage in items:
        if not report.count(f"protocol, {label}", 1, 0 if holds and passage in text else 1):
            report.say(f"    expected: {passage}")


# ---- sections ------------------------------------------------------------------------------

def check_plan(report, stored):
    report.say("A. plan and files")
    names = sorted(set(P) | set(stored["config"]))
    report.equal("parameters of the run against the plan", [json.dumps(P.get(k)) for k in names],
                 [json.dumps(stored["config"].get(k)) for k in names])
    report.equal("2-bit cells, 1-bit digits, three references", [2, 1, 3], [CELL, DIGIT, REFS])
    files = stored["files"]
    report.equal("SHA-256 of the plan against config.json", [sha256(ROOT / PLAN)],
                 [files.get(PLAN)])
    here = [f for f in files if f != PLAN and (ROOT / f).is_file()]
    report.count(f"SHA-256 of the other files of the run ({len(files) - 1 - len(here)} not in "
                 f"this tree)", len(here), sum(sha256(ROOT / f) != files[f] for f in here), True)


def check_points(report, rng, mine):
    report.say("B. points, matrices and algorithms")
    checks = all_checks()
    report.count("moduli 7681, 3329, 8380417 are prime", 3,
                 sum(not is_prime(q) for q in (7681, 3329, 8380417)))
    report.equal("orders of w, psi (q = 7681), 17 (q = 3329), 1753 (q = 8380417); psi^2 = w",
                 [256, 512, 256, 512, W_E1], [order(W_E1, 7681), order(PSI_E1, 7681),
                                              order(17, 3329), order(1753, 8380417),
                                              PSI_E1 ** 2 % 7681])
    report.equal("FIPS 203 zetas[0..15] and points 0..15 against Appendix A",
                 ZETAS203[:16] + list(checks[2].points[:16]),
                 FIPS203_ZETAS + [v % 3329 for v in FIPS203_POINTS])
    report.equal("FIPS 204 zetas[1..15] against Appendix B", ZETAS204[1:16], FIPS204_ZETAS)
    report.equal("factors 3303 and 8347681 of Algorithms 10 and 42 are 1/128 and 1/256",
                 [1, 1], [3303 * 128 % 3329, 8347681 * 256 % 8380417])
    bits = {"ML-KEM, even half": 7, "ML-KEM, odd half": 7, "ML-DSA": 8}
    x = {q: rng.integers(0, q, (256, P["RANDOM_INPUTS"])) for q in (7681, 3329, 8380417)}
    mine["collapse"], mine["orders"] = [], []
    for index, t in enumerate(checks):
        q, n = t.q, t.n
        if index < 5:
            b = bits.get(t.name)
            address, clean, located = horner(t, x[q], rng)
            rule = {7: "2 br7(k) + half", 8: "br8(k)", None: "k"}[b]
            report.equal(f"{t.name}: natural order reads the outputs at {rule}",
                         [t.outputs[bitrev(k, b)] if b else k for k in range(n)], address)
            report.count(f"{t.name}: Horner with w^-r gives n h^r x_r, one error the locator w^-k",
                         (REFS + 1) * x[q].shape[1], clean + located)
        else:
            report.equal(f"{t.name}: W^-1 W = I", np.eye(n, dtype=np.int64),
                         t.M @ checks[index - 5].M % q)
        collapse, orders, (units, random_) = rows_of(t, x[q])
        mine["collapse"] += collapse
        mine["orders"].append(orders)
        report.count(f"{t.name}: algorithm against the matrix form, 256 unit vectors", n * 256,
                     units)
        report.count(f"{t.name}: algorithm against the matrix form, {P['RANDOM_INPUTS']} inputs",
                     n * P["RANDOM_INPUTS"], random_)
    # every primitive root w = w0^k (k odd) and every psi = psi0^k (k odd): the forward rows agree
    other = rng.integers(0, 7681, (256, OTHER_INPUTS))
    flat = lambda t: (lambda c, o, _: [v for row in c for v in row] + o)(*rows_of(t, other, False))
    for base, make_, root, powers in ((checks[0], cyclic, W_E1, range(3, 256, 2)),
                                      (checks[1], negacyclic, PSI_E1, range(3, 512, 2))):
        report.equal(f"{base.name}: collapse and orders rows for the other {len(powers)} roots",
                     [flat(make_(pow(root, k, 7681))[0]) for k in powers],
                     [flat(base)] * len(powers))
    # the s0 = 0 count of the negacyclic inverse for every choice of psi (information)
    A, s = alphabet(7681)[0], []
    for m in range(1, 512, 2):
        rho = pow(PSI_E1, m, 7681)
        s.append(sum((256 - d) * int(np.isin((7681 - A) * pow(rho, d, 7681) % 7681, A).sum())
                     for d in range(1, 256)))
    report.say(f"    negacyclic inverse, s0 = 0 over the 256 choices of psi: {min(s)} to {max(s)} "
               f"({len(set(s))} values); {s[0]} for psi = {PSI_E1}")
    # the rings
    mine["ring"] = []
    rings = [("cyclic", 7681, 1, checks[0].algorithm, checks[5].algorithm, None),
             ("negacyclic", 7681, -1, checks[1].algorithm, checks[6].algorithm, None),
             ("ML-KEM", 3329, -1, fips203, fips203_inverse, base_multiplication),
             ("ML-DSA", 8380417, -1, fips204, fips204_inverse, None)]
    for name, q, sign, ntt, back, product in rings:
        f, g = rng.integers(0, q, (2, 256, P["RING_PRODUCTS"]))
        fg = schoolbook(f, g, q, sign)
        domain = product(ntt(f), ntt(g), q) if product else ntt(f) * ntt(g) % q
        mine["ring"].append(strs(name, P["RING_PRODUCTS"], np.count_nonzero(ntt(fg) != domain)))
        report.count(f"ring {name}: inverse of the product in the transform domain against f g",
                     fg.size, int(np.count_nonzero(back(domain) != fg)))
    return checks


def check_decision(report, checks, rng, mine):
    report.say("C. decision")
    for q in (7681, 3329, 8380417):
        A, _, (nbits, slices, digits, kinds, top) = alphabet(q)
        report.say(f"    q = {q}: {nbits} bits, {slices} slices of 2 bits and {digits} digits of "
                   f"1 bit, exponents 2s + d = 0..{top} ({kinds} distinct), half order of 2 "
                   f"{order(2, q) // 2}: {len(A)} values +-2^(2s+d)")
        report.count(f"alphabet of q = {q}: 2 x {kinds} distinct nonzero values", 2 * kinds,
                     2 * kinds - len(A) + int(np.count_nonzero(A == 0)))
    mine["decision"] = [decision_row(report, t, rng) for t in checks]


def check_errors(report, checks, rng, mine):
    report.say("D. random inputs and errors of this script, through the algorithms")
    mine["end_to_end"], taken = [], {}
    for t in checks:
        e = errors(t, rng, P["RANDOM_INPUTS"])
        horner = [e["horner_equal"].sum(), e["horner_single"].sum()] if "horner_equal" in e else [
            "", ""]
        mine["end_to_end"].append(strs(t.name, P["RANDOM_INPUTS"], e["clean"].sum(),
                                       e["single"].sum(), e["pair"].sum(), *horner))
        e = errors(t, rng, TRIES)
        if "horner_equal" in e:
            report.count(f"{t.name}: Horner gives h^r s_r, and w^-k and s0 repair the one error",
                         2 * TRIES, int(np.count_nonzero(~e["horner_equal"])
                                        + np.count_nonzero(~e["horner_single"])))
        report.count(f"{t.name}: signed, lazy and Montgomery representatives (R = "
                     f"{MONTGOMERY[t.q]})", TRIES, int(np.count_nonzero(~e["residues"])))
        report.count(f"{t.name}: no error clean, one random error repaired", 2 * TRIES,
                     int(np.count_nonzero(~e["clean"]) + np.count_nonzero(~e["single"])))
        report.equal(f"{t.name}: random pairs, s0 s2 - s1^2 = a b z_i z_j (u_i - u_j)^2",
                     *e["identity"])
        report.count(f"{t.name}: random pairs and pairs with s0 = 0 rejected", 2 * TRIES,
                     int(np.count_nonzero(~e["pair"]) + np.count_nonzero(~e["cancel"])))
        zero, expected, rejected = e["letters"]
        report.count(f"{t.name}: alphabet pairs, s0 = 0 exactly where a z_i + b z_j = 0, rejected",
                     2 * TRIES,
                     int(np.count_nonzero(zero != expected) + np.count_nonzero(~rejected)))
        report.count(f"{t.name}: random triples, clean", TRIES,
                     int(np.count_nonzero(e["triple"] == 0)))
        taken[t.name] = int(np.count_nonzero(e["triple"] == 1))
        report.count(f"{t.name}: triples taken as one error complete a silent quadruple",
                     taken[t.name], int(np.count_nonzero(~e["fourth"])), True)
        report.equal(f"{t.name}: a wrong input is seen only at the inputs of the references",
                     *input_errors(t, rng))
    report.say("    random triples taken as one error: " + ", ".join(f"{v} ({k})" for k, v in
                                                               taken.items()) + f" of {TRIES}")


def check_limits(report, checks, rng, mine):
    report.say("E. three and four errors")
    totals = {}
    for t in checks:
        taken, silent = solver(t, 0)
        report.count(f"{t.name}: solver counts symmetric in the other two outputs",
                     2 * taken.size, int(np.count_nonzero(taken != taken.T)
                                         + np.count_nonzero(silent != silent.T)))
        upper = [(j, k) for j, k in zip(*np.triu_indices(t.n, 1)) if j > 0]
        if t.name.startswith("ML-KEM, even half"):
            pairs = upper
        else:
            found = [(j, k) for j, k in upper if taken[j, k]]
            pairs = [upper[i] for i in rng.choice(len(upper), SAMPLE, replace=False)]
            pairs += [found[i] for i in rng.choice(len(found), min(SAMPLE, len(found)),
                                                   replace=False)]
        report.equal(f"{t.name}: my decoder on every pattern of {len(pairs)} triples with output 0",
                     brute_force(t, 0, pairs), [[taken[j, k], silent[j, k]] for j, k in pairs])
        T, S = int(taken.sum()), int(silent.sum())
        # each triple with output 0 counts twice and each quadruple six times; by the rotation
        # of the coset every output is in as many, so the totals are n/3 and n/4 times as large
        report.count(f"{t.name}: counts with output 0 give whole totals", 2,
                     int((T * t.n) % 6 != 0) + int((S * t.n) % 24 != 0))
        totals[t.name] = (T * t.n // 6, S * t.n // 24)
    # output 0 is no special output: at an inverse the rotation k -> k + 1 multiplies a value by
    # h, or by h^(1 - n) = -h where it wraps, and the alphabet is closed under the sign
    for t in (checks[2], checks[6], checks[7]):
        other = int(rng.integers(1, t.n))
        taken, silent = solver(t, other)
        report.equal(f"{t.name}: totals with output {other} in place of output 0",
                     [totals[t.name]],
                     [(int(taken.sum()) * t.n // 6, int(silent.sum()) * t.n // 24)])
    report.equal("halves of ML-KEM, cyclic and negacyclic forward, cyclic inverse and forward",
                 [totals[f"ML-KEM, even half{s}"] for s in ("", ", inverse")]
                 + [totals["cyclic"], totals["cyclic"]],
                 [totals[f"ML-KEM, odd half{s}"] for s in ("", ", inverse")]
                 + [totals["negacyclic"], totals["cyclic, inverse"]])
    # values of any kind: for every fourth output the triple is a multiple of one null vector
    for t in (checks[2], checks[7]):
        i, j, k = (int(v) for v in rng.choice(t.n, 3, replace=False))
        good = report.equal(f"{t.name}: value pairs at ({i}, {j}) taken as one error with some "
                            f"value at {k}", [(t.n - 3) * (t.q - 1)], [any_values(t, i, j, k)])
        mine["any_values"] = mine.get("any_values", True) and good
    mine["limits"] = []
    for label, t in (("cyclic, negacyclic", checks[0]), ("ML-KEM, each half", checks[2]),
                     ("ML-DSA", checks[4]), ("cyclic, inverse", checks[5]),
                     ("negacyclic, inverse", checks[6]), ("ML-KEM, each half, inverse", checks[7]),
                     ("ML-DSA, inverse", checks[9])):
        A = alphabet(t.q)[0]
        triples, quadruples = comb(t.n, 3) * len(A) ** 3, comb(t.n, 4) * len(A) ** 4
        taken, silent = totals[t.name]
        mine["limits"].append(strs(label, t.n, len(A), triples, taken, quadruples, silent,
                                   f"{(t.n - 3) / (t.q - 1) ** 2:.4e}", f"{taken / triples:.4e}",
                                   f"{silent / quadruples:.4e}"))


def check_tables(report, checks, mine, run, log):
    report.say("F. tables of the run")
    for name, columns in COLUMNS.items():
        mine[name].insert(0, columns.split())
        report.equal(f"{name}.csv repeated", mine[name], table(run / f"{name}.csv"))
        report.equal(f"{name} table in the log against {name}.csv", log_table(log, name),
                     table(run / f"{name}.csv"))
    collapse, orders, decision, ends = (mine[k][1:] for k in ("collapse", "orders", "decision",
                                                               "end_to_end"))
    constant = {t.name: str(t.constant) for t in checks}
    reference = {(t.name, r): str(t.ref_in[r]) for t in checks for r in range(REFS)}
    return {"G1": all(r[4] == "1" and r[5] == reference[r[0], int(r[3])] and r[6] == constant[r[0]]
                      for r in collapse),
            "G2": all(r[7] == "0" for r in orders) and all(r[2] == "0" for r in mine["ring"][1:]),
            "G3": all(r[6] == str(t.n) for r, t in zip(orders, checks)),
            "G4": all(r[2] == r[4] == "1" and r[5] == "True" for r in orders),
            "G5": all(r[2] == r[4] and r[7] == r[8] == "0" for r in decision)
                  and all(len(set(r[1:])) == 1 if "inverse" not in r[0] else
                          len(set(r[1:5])) == 1 and r[5:] == ["", ""] for r in ends)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="results/E0.1/<run>")
    run = Path(parser.parse_args().run).resolve()
    (run / "independent_check.txt").unlink(missing_ok=True)
    stored = json.loads((run / "config.json").read_text())
    log_path = ROOT / f"logs/E0.1/E0.1_{run.name}.log"
    log = log_path.read_text() if log_path.is_file() else ""
    rng, report, mine = np.random.default_rng(SEED), Report(), {}
    report.say(f"E0.1 independent check of {run.name}")
    check_plan(report, stored)
    checks = check_points(report, rng, mine)
    check_decision(report, checks, rng, mine)
    check_errors(report, checks, rng, mine)
    check_limits(report, checks, rng, mine)
    gates = check_tables(report, checks, mine, run, log)
    check_record(report, run, log, mine, gates, checks)
    check_statements(report, mine)
    report.say("I. gates")
    logged = re.findall(r"\] (G\d_\w+): (PASS|FAIL)$", log, re.M)
    report.equal("gate names in config.json and in the log", sorted(stored["gates"]),
                 sorted(name for name, _ in logged))
    logged = {name.split("_")[0]: verdict for name, verdict in logged}
    flags = {g.split("_")[0]: v for g, v in stored["gates"].items()}
    for name in sorted(set(gates) | set(flags) | set(logged)):
        report.equal(f"{name}: this check, config.json, log", [True] * 3,
                     [gates.get(name), flags.get(name), logged.get(name) == "PASS"])
    passed = report.failed == 0
    report.say(f"{report.items} items, {report.failed} failed")
    report.say(f"R3 independent check: {'PASS' if passed else 'FAIL'}")
    (run / "independent_check.txt").write_text("\n".join(report.lines) + "\n")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
