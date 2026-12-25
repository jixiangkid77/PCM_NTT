#!/usr/bin/env python3
"""Independent check of E27 (checks R3 and R4 of the protocol).

I wrote this check from the protocol of E27 and the general setup of the work
alone: it imports nothing from the repository and reads no code of the
experiment (the plan E27_config.py is parsed as data, never executed). Run it
from the top of the repository:

    python3 -B experiments/E27/independent/e27_check.py --run results/E27/<run>

It writes <run>/independent_check.txt, one line per item (ok or FAIL) and the
summary line "R3 independent check: PASS|FAIL".

What I check:
 1. decoders: my own decoders of the seven rules, tested on constructed errors
    (every single error, pairs with values in A, pairs of any value, triples),
    rule 2 against an exhaustive search over all 81 600 000 pairs with values in
    A, rules 0 and 3 against a search over all positions, rule 4 against a search
    over all pairs of positions;
 2. transforms: I rebuild the output errors from the crossbar model (whole
    instances, every transform with two or three wrong coefficients, whose
    values decide the outputs at risk, every transform the records mark as
    accepted wrong or as a single error rejected by rule 1, and a random sample
    of every instance and time), decode them and compare the weights, the flag
    "every wrong value in A" and the seven outcomes with the records
    (--full-instances all rebuilds all 6 291 456, in about an hour);
 3. tables: by_weight, by_time, at_risk and gain recounted from the records,
    with the outputs at risk as I read the protocol's definition, my own
    Clopper-Pearson intervals, my own bootstrap over instances (the plan's
    seed), my own counts of the corrections that can match each output for
    both expected numbers (uniform syndromes, and given the output's own s0
    from the records); the log tables; G1 against the tables of E21.1;
 4. pairs: the ambiguous pairs counted by sorting the syndromes of all pairs with
    values in A, and again from the zero-syndrome patterns, which I enumerate from
    the null vectors of the 3 x 4 Vandermonde systems; every ambiguous pair and a
    random sample of pairs decoded; both baselines of pairs.csv from my own
    counts of the pairs of values of A by their sum;
 5. five coordinates: for all 172 061 505 sets of five coordinates with
    coordinate 0, the null vector of the 4 x 5 system, the sets whose ratios are
    powers of 2 and their smallest arc of exponents, and, by direct trial of every
    factor in A, the patterns of five values of A;
 6. the gates from my own values, against config.json and the log;
 7. every number of the Record traced to my values or to a table.
Memory stays below about 1.5 GB; the default run takes a few minutes.
"""

import argparse
import ast
import csv
import json
import math
import os
import re
import sys
import time

import numpy as np

# ---------------------------------------------------------------- the setup
N, Q, W0 = 256, 7681, 5685
TAUS = [25, 40, 63, 100, 160, 250]
FIRST_SEED, INSTANCES, BATCH, INPUT_SEED = 21100, 256, 4096, 211
SLICES, DIGITS = 7, 13
NU0, NU_SD = 0.06, 0.0015
PAIR_SAMPLE = 100_000
BOOT_REPLICATES = 4000
CLASSES = [("0", 0, 0), ("1", 1, 1), ("2", 2, 2), ("3", 3, 3), ("4-9", 4, 9), ("10+", 10, 256)]
RULES = ["3 references, one error",
         "3 references, one error in A or A + A",
         "3 references, two errors in A",
         "4 references, one error",
         "4 references, two errors",
         "4 references, two errors in A",
         "4 references, two errors in A or A + A"]
OUTCOMES = ["correct_output", "repaired", "rejected", "silent", "wrong_repair", "false_alarm"]
CORRECT, REPAIRED, REJECTED, SILENT, WRONG, FALSE_ALARM = range(6)
DEFAULT_OUT = "independent_check.txt"
GATES = ["G1_rule_0_equals_E21_1", "G2_no_false_alarm_single_errors_repaired",
         "G3_pairs_in_A_repaired_unless_ambiguous", "G4_peterson_repairs_two",
         "G5_no_five_values_of_A_with_zero_syndromes", "G6_nothing_accepted_wrongly_outside_the_outputs_at_risk"]

# ---------------------------------------------------------------- the field
INV = np.zeros(Q, np.int64)
for _x in range(1, Q):
    INV[_x] = pow(_x, Q - 2, Q)
_WINV = pow(W0, Q - 2, Q)
Z = np.array([pow(_WINV, i, Q) for i in range(N)], np.int64)        # z_i = w^(-i)
ZP = np.stack([np.ones(N, np.int64), Z, Z * Z % Q, Z * Z % Q * Z % Q])  # z_i^r, r = 0..3
IDX = -np.ones(Q, np.int64)                                          # position of a root, -1 if none
IDX[Z] = np.arange(N)
A_VALUES = np.array(sorted({pow(2, k, Q) for k in range(25)} | {(-pow(2, k, Q)) % Q for k in range(25)}),
                    np.int64)
IN_A = np.zeros(Q, bool)
IN_A[A_VALUES] = True
IN_AA = IN_A.copy()                                                   # A or A + A
IN_AA[(A_VALUES[:, None] + A_VALUES[None, :]).ravel() % Q] = True
IN_ANY = np.ones(Q, bool)
IN_ANY[0] = False
TRI_I, TRI_J = np.triu_indices(N, 1)                                  # the C(256, 2) pairs, i < j
NPOS = TRI_I.size
DLOG = -np.ones(Q, np.int64)                                          # exponent of x as a power of 2
_x, ORDER2 = 1, 0
while DLOG[_x] < 0:
    DLOG[_x] = ORDER2
    _x, ORDER2 = _x * 2 % Q, ORDER2 + 1


def sp(n):
    """Integers as the Record writes them, with spaces between groups of three."""
    return f"{int(n):,}".replace(",", " ")


def fe(x, digits):
    """1.8007e-4 rather than 1.8007e-04."""
    m, e = f"{x:.{digits}e}".split("e")
    return f"{m}e{int(e)}"


def pct(x):
    return f"{100 * x:.2f} %"


# ---------------------------------------------------------------- decoders
def decode(S, rule, chunk=4096):
    """Decision of a rule for syndromes S (n x 4).

    kind: 0 clean, 1 one error (p1, v1), 2 two errors (p1, v1, p2, v2), -1 rejected."""
    S = np.asarray(S, np.int64)
    n = len(S)
    refs = 3 if rule <= 2 else 4
    kind = np.full(n, -1, np.int8)
    p1, v1, p2, v2 = (np.zeros(n, np.int64) for _ in range(4))
    s0, s1, s2, s3 = S[:, 0], S[:, 1], S[:, 2], S[:, 3]
    clean = np.all(S[:, :refs] == 0, axis=1)
    kind[clean] = 0
    # one error at i with value s0: s_r = s0 z_i^r
    zc = s1 * INV[s0] % Q
    pos = IDX[zc]
    one = ~clean & (s0 != 0) & (pos >= 0) & (s2 == s0 * zc % Q * zc % Q)
    if refs == 4:
        one &= s3 == s0 * zc % Q * zc % Q * zc % Q
    if rule == 1:
        one &= IN_AA[s0]
    kind[one] = 1
    p1[one], v1[one] = pos[one], s0[one]
    if rule in (2, 4, 5, 6):
        rest = np.flatnonzero(kind == -1)
        if rule == 2:
            ok, a1, b1, a2, b2 = pair_search_3(S[rest], IN_A, chunk)
        else:
            allowed = {4: IN_ANY, 5: IN_A, 6: IN_AA}[rule]
            ok, a1, b1, a2, b2 = peterson(S[rest], allowed, chunk)
        r = rest[ok]
        kind[r] = 2
        p1[r], v1[r], p2[r], v2[r] = a1[ok], b1[ok], a2[ok], b2[ok]
    return kind, p1, v1, p2, v2


def pair_search_3(S, allowed, chunk):
    """Three syndromes, two errors with values in `allowed`: for every second
    coordinate j, z_i = (s2 - z_j s1) / (s1 - z_j s0); accepted only if exactly
    one pair i < j with both values allowed explains the syndromes."""
    n = len(S)
    ok = np.zeros(n, bool)
    out = [np.zeros(n, np.int64) for _ in range(4)]
    jj = np.arange(N)[None, :]
    zj = Z[None, :]
    for c0 in range(0, n, chunk):
        s = S[c0:c0 + chunk]
        s0, s1, s2 = s[:, 0:1], s[:, 1:2], s[:, 2:3]
        den = (s1 - zj * s0) % Q
        num = (s2 - zj * s1) % Q
        zi = num * INV[den] % Q
        i = IDX[zi]
        a = den * INV[(zi - zj) % Q] % Q
        b = (s0 - a) % Q
        hit = (den != 0) & (i >= 0) & (i < jj) & allowed[a] & allowed[b]
        cnt = hit.sum(axis=1)
        j = hit.argmax(axis=1)
        rows = np.arange(len(s))
        ok[c0:c0 + chunk] = cnt == 1
        out[0][c0:c0 + chunk] = i[rows, j]
        out[1][c0:c0 + chunk] = a[rows, j]
        out[2][c0:c0 + chunk] = j
        out[3][c0:c0 + chunk] = b[rows, j]
    return ok, out[0], out[1], out[2], out[3]


def peterson(S, allowed, chunk):
    """Four syndromes, two errors: sigma1, sigma2 from s0..s3 (Newton identities
    s_(r+2) = sigma1 s_(r+1) - sigma2 s_r), both roots of x^2 - sigma1 x + sigma2
    among the z_i, values from s0 and s1, both allowed."""
    n = len(S)
    ok = np.zeros(n, bool)
    out = [np.zeros(n, np.int64) for _ in range(4)]
    z2 = ZP[2][None, :]
    for c0 in range(0, n, chunk):
        s = S[c0:c0 + chunk]
        s0, s1, s2, s3 = s[:, 0], s[:, 1], s[:, 2], s[:, 3]
        det = (s0 * s2 - s1 * s1) % Q
        di = INV[det]
        sig1 = (s0 * s3 - s1 * s2) % Q * di % Q
        sig2 = (s1 * s3 - s2 * s2) % Q * di % Q
        lam = (z2 - sig1[:, None] * Z[None, :] + sig2[:, None]) % Q
        root = lam == 0
        cnt = root.sum(axis=1)
        i = root.argmax(axis=1)
        j = N - 1 - root[:, ::-1].argmax(axis=1)
        a = (s1 - Z[j] * s0) % Q * INV[(Z[i] - Z[j]) % Q] % Q
        b = (s0 - a) % Q
        good = (det != 0) & (cnt == 2) & (a != 0) & (b != 0) & allowed[a] & allowed[b]
        ok[c0:c0 + chunk] = good
        out[0][c0:c0 + chunk], out[1][c0:c0 + chunk] = i, a
        out[2][c0:c0 + chunk], out[3][c0:c0 + chunk] = j, b
    return ok, out[0], out[1], out[2], out[3]


def classify(weight, dec, t1, t2):
    """Outcome of a decision against the true error, given by its weight and, for
    weight 1 or 2, by its entries t1 = (p, v) and t2 = (p, v) (t2 = t1 for weight 1)."""
    kind, p1, v1, p2, v2 = dec
    n = len(kind)
    out = np.full(n, -1, np.int8)
    right = weight == 0

    def value_at(p):
        v = np.where(p == t1[0], t1[1], 0)
        return v + np.where((weight == 2) & (p == t2[0]), t2[1], 0)

    out[(kind == 0) & right] = CORRECT
    out[(kind == 0) & ~right] = SILENT
    out[(kind == -1) & ~right] = REJECTED
    out[(kind != 0) & right] = FALSE_ALARM
    corr = (kind >= 1) & ~right
    good = ((kind == 1) & (weight == 1) & (value_at(p1) == v1)) | \
           ((kind == 2) & (weight == 2) & (p1 != p2) & (value_at(p1) == v1) & (value_at(p2) == v2))
    out[corr] = WRONG
    out[corr & good] = REPAIRED
    return out


def correction_syndromes(dec):
    kind, p1, v1, p2, v2 = dec
    s = np.zeros((len(kind), 4), np.int64)
    m1 = kind >= 1
    s[m1] += v1[m1, None] * ZP[:, p1[m1]].T
    m2 = kind == 2
    s[m2] += v2[m2, None] * ZP[:, p2[m2]].T
    return s % Q


def syndromes_sparse(pos, val):
    """Syndromes of errors given as arrays of positions and values (n x m)."""
    s = np.zeros((pos.shape[0], 4), np.int64)
    for m in range(pos.shape[1]):
        s += val[:, m:m + 1] * ZP[:, pos[:, m]].T
    return s % Q


def brute_single(S, refs, chunk=8192):
    """Number of positions i with s_r = s0 z_i^r for r < refs (s0 != 0), by trying every i."""
    cnt = np.zeros(len(S), np.int64)
    for c0 in range(0, len(S), chunk):
        s = S[c0:c0 + chunk]
        h = s[:, 0:1] != 0
        for r in range(1, refs):
            h = h & ((s[:, 0:1] * ZP[r][None, :] % Q) == s[:, r:r + 1])
        cnt[c0:c0 + chunk] = h.sum(axis=1)
    return cnt


def brute_two(S, rows_chunk=48):
    """Number of 2-sparse errors (any nonzero values) with the four syndromes S,
    by trying every pair of positions, and the last one found."""
    zi, zj = Z[TRI_I], Z[TRI_J]
    zi2, zj2, zi3, zj3 = ZP[2][TRI_I], ZP[2][TRI_J], ZP[3][TRI_I], ZP[3][TRI_J]
    dinv = INV[(zi - zj) % Q]
    cnt = np.zeros(len(S), np.int64)
    found = np.zeros((len(S), 4), np.int64)
    for c0 in range(0, len(S), rows_chunk):
        s = S[c0:c0 + rows_chunk]
        s0, s1, s2, s3 = (s[:, r:r + 1] for r in range(4))
        a = (s1 - zj[None, :] * s0) % Q * dinv[None, :] % Q
        b = (s0 - a) % Q
        h = (a != 0) & (b != 0) & ((a * zi2 + b * zj2) % Q == s2) & ((a * zi3 + b * zj3) % Q == s3)
        cnt[c0:c0 + rows_chunk] = h.sum(axis=1)
        k = h.shape[1] - 1 - h[:, ::-1].argmax(axis=1)
        rows = np.arange(len(s))
        found[c0:c0 + rows_chunk] = np.stack([TRI_I[k], a[rows, k], TRI_J[k], b[rows, k]], axis=1)
    return cnt, found


def pair_key(i, j, a, b):
    return ((np.asarray(i, np.int64) * N + j) * Q + a) * Q + b


def keys_to_pairs(keys):
    b = keys % Q
    a = (keys // Q) % Q
    j = (keys // (Q * Q)) % N
    i = keys // (Q * Q * N)
    return i, j, a, b


def enumerate_pairs_in_A(queries):
    """One pass over all C(256, 2) x 50^2 pairs with values in A (i < j, value a at
    i, b at j). Pairs are grouped by s0 = a + b; inside a group I sort the keys
    (s1, s2): a pair is ambiguous when its key occurs more than once. For every
    query (s0, s1, s2) I count the pairs that give it and, if exactly one does,
    return that pair."""
    ca = np.repeat(A_VALUES, A_VALUES.size)
    cb = np.tile(A_VALUES, A_VALUES.size)
    csum = (ca + cb) % Q
    order = np.argsort(csum, kind="stable")
    sums, starts = np.unique(csum[order], return_index=True)
    bounds = list(starts) + [order.size]
    zi, zj = Z[TRI_I][None, :], Z[TRI_J][None, :]
    zi2, zj2 = ZP[2][TRI_I][None, :], ZP[2][TRI_J][None, :]
    qs0 = queries[:, 0]
    qorder = np.argsort(qs0, kind="stable")
    qsorted = qs0[qorder]
    qcount = np.zeros(len(queries), np.int64)
    qpair = np.zeros((len(queries), 4), np.int64)
    n_patterns, n_amb, n_unique = 0, 0, 0
    unique_by_s0 = np.zeros(Q, np.int64)            # pairs that are not ambiguous, by their s0
    amb_keys = []
    for g, s in enumerate(sums):
        comb = order[bounds[g]:bounds[g + 1]]
        ga, gb = ca[comb][:, None], cb[comb][:, None]
        key = (((ga * zi + gb * zj) % Q) * Q + (ga * zi2 + gb * zj2) % Q).ravel()
        n_patterns += key.size
        uk, first, inv, cnt = np.unique(key, return_index=True, return_inverse=True, return_counts=True)
        n_unique += int((cnt == 1).sum())
        unique_by_s0[s] = int((cnt == 1).sum())
        dup = np.flatnonzero(cnt[inv.ravel()] > 1)
        n_amb += dup.size
        if dup.size:
            ci, pi = dup // NPOS, dup % NPOS
            amb_keys.append(pair_key(TRI_I[pi], TRI_J[pi], ga[ci, 0], gb[ci, 0]))
        lo, hi = np.searchsorted(qsorted, s, "left"), np.searchsorted(qsorted, s, "right")
        if hi > lo:
            qi = qorder[lo:hi]
            qk = queries[qi, 1] * Q + queries[qi, 2]
            p = np.minimum(np.searchsorted(uk, qk), uk.size - 1)
            hitq = uk[p] == qk
            qcount[qi] = np.where(hitq, cnt[p], 0)
            one = hitq & (cnt[p] == 1)
            f = first[p[one]]
            ci, pi = f // NPOS, f % NPOS
            qpair[qi[one]] = np.stack([TRI_I[pi], ga[ci, 0], TRI_J[pi], gb[ci, 0]], axis=1)
    amb = np.sort(np.concatenate(amb_keys)) if amb_keys else np.zeros(0, np.int64)
    return n_patterns, n_amb, n_unique, amb, qcount, qpair, unique_by_s0


def zero_patterns_with_0():
    """Patterns of four values of A at positions 0 < b < c < d with s0 = s1 = s2 = 0.
    For fixed positions the solutions form the line t * u with
    u_k = 1 / prod_(m != k) (x_k - x_m) (divided-difference weights); I keep the
    multiples t * u (t = value at 0, in A) whose other three values are in A."""
    in_ratio = np.zeros(Q, bool)                      # a / a' with a, a' in A
    in_ratio[(A_VALUES[:, None] * INV[A_VALUES][None, :]).ravel() % Q] = True
    found = []
    x0 = Z[0]
    for b in range(1, N - 2):
        c, d = np.triu_indices(N - b - 1, 1)
        c, d = c + b + 1, d + b + 1
        xb, xc, xd = Z[b], Z[c], Z[d]
        p0 = (x0 - xb) % Q * ((x0 - xc) % Q) % Q * ((x0 - xd) % Q) % Q
        pb = (xb - x0) % Q * ((xb - xc) % Q) % Q * ((xb - xd) % Q) % Q
        pc = (xc - x0) % Q * ((xc - xb) % Q) % Q * ((xc - xd) % Q) % Q
        pd = (xd - x0) % Q * ((xd - xb) % Q) % Q * ((xd - xc) % Q) % Q
        rb, rc, rd = p0 * INV[pb] % Q, p0 * INV[pc] % Q, p0 * INV[pd] % Q   # u_k / u_0
        keep = in_ratio[rb] & in_ratio[rc] & in_ratio[rd]
        if not keep.any():
            continue
        c, d, rb, rc, rd = c[keep], d[keep], rb[keep], rc[keep], rd[keep]
        t = A_VALUES[None, :]
        vb, vc, vd = rb[:, None] * t % Q, rc[:, None] * t % Q, rd[:, None] * t % Q
        m = IN_A[vb] & IN_A[vc] & IN_A[vd]
        r, k = np.nonzero(m)
        for row in zip(np.full(r.size, b), c[r], d[r], A_VALUES[k], vb[r, k], vc[r, k], vd[r, k]):
            found.append(tuple(int(v) for v in row))
    return sorted(found)


def ambiguous_from_zero_patterns(rows):
    """Shift every pattern to the 256 positions (values unchanged, s_r times z_s^r),
    keep the distinct patterns, and split each into two pairs in its three ways: the
    pair v|S and the pair -v|S^c have the same three syndromes."""
    P = np.array([[0, r[0], r[1], r[2]] for r in rows], np.int64)
    V = np.array([[r[3], r[4], r[5], r[6]] for r in rows], np.int64)
    shift = np.arange(N)[:, None, None]
    pos = ((P[None] + shift) % N).reshape(-1, 4)
    val = np.broadcast_to(V[None], (N,) + V.shape).reshape(-1, 4)
    o = np.argsort(pos, axis=1)
    pos, val = np.take_along_axis(pos, o, 1), np.take_along_axis(val, o, 1)
    full = np.unique(np.concatenate([pos, val], axis=1), axis=0)
    pos, val = full[:, :4], full[:, 4:]
    keys = []
    for (a, b), (c, d) in [((0, 1), (2, 3)), ((0, 2), (1, 3)), ((0, 3), (1, 2))]:
        keys.append(pair_key(pos[:, a], pos[:, b], val[:, a], val[:, b]))
        keys.append(pair_key(pos[:, c], pos[:, d], (-val[:, c]) % Q, (-val[:, d]) % Q))
    keys = np.concatenate(keys)
    return len(full), keys.size, np.unique(keys)


def five_coordinates(alphabet=A_VALUES):
    """All sets 0 < b < c < d < f of five coordinates with coordinate 0. The
    solutions of s0 = s1 = s2 = s3 = 0 at fixed positions are t * u with
    u_m = 1 / prod_(o != m) (z_m - z_o). I count the sets whose four ratios
    u_m / u_0 are powers of 2, the smallest arc (mod ORDER2 / 2) holding the five
    exponents (0 and those of the ratios), and, by trying every factor t of the
    alphabet, the patterns whose five values t, t u_m / u_0 all lie in it."""
    alph = np.unique(np.asarray(alphabet, np.int64) % Q)
    in_a = np.zeros(Q, bool)
    in_a[alph] = True
    in_sub = DLOG >= 0
    half = ORDER2 // 2
    D = (Z[:, None] - Z[None, :]) % Q

    def prod(*fs):
        p = fs[0]
        for f in fs[1:]:
            p = p * f % Q
        return p
    found, n_sets, n_sub, min_arc = [], 0, 0, half
    for b in range(1, N - 3):
        rest = np.arange(b + 1, N)
        m = rest.size
        for ci in range(m - 2):
            c = rest[ci]
            d, f = np.triu_indices(m - ci - 1, 1)
            d, f = rest[ci + 1 + d], rest[ci + 1 + f]
            n_sets += d.size
            P0 = prod(D[0, b], D[0, c], D[0, d], D[0, f])
            r = []
            for x in "bcdf":
                at = {"0": 0, "b": b, "c": c, "d": d, "f": f}     # d, f: the sets still in the running
                r.append(P0 * INV[prod(*(D[at[x], at[o]] for o in "0bcdf" if o != x))] % Q)
                k = in_sub[r[-1]]
                d, f, P0, r = d[k], f[k], P0[k], [y[k] for y in r]
                if not d.size:
                    break
            if not d.size:
                continue
            n_sub += d.size
            E = np.sort(np.concatenate([np.zeros((d.size, 1), np.int64),
                                        np.stack([DLOG[y] % half for y in r], axis=1)], axis=1), axis=1)
            gaps = np.concatenate([np.diff(E, axis=1), (half - E[:, -1] + E[:, 0])[:, None]], axis=1)
            min_arc = min(min_arc, int((half - gaps.max(axis=1)).min()))
            V = [y[:, None] * alph[None, :] % Q for y in r]
            ok = in_a[V[0]] & in_a[V[1]] & in_a[V[2]] & in_a[V[3]]
            rr, kk = np.nonzero(ok)
            for row in zip(np.full(rr.size, b), np.full(rr.size, c), d[rr], f[rr], alph[kk],
                           *(v[rr, kk] for v in V)):
                found.append(tuple(int(x) for x in row))
    return n_sets, n_sub, min_arc, sorted(found)


# ---------------------------------------------------------------- transforms
def cell_digits():
    pw = np.array([pow(W0, m, Q) for m in range(N)], np.int64)
    ii = np.arange(N)
    Wm = pw[np.outer(ii, ii) % N]                     # W[i, j] = w^(i j)
    return np.stack([(Wm >> (2 * s)) & 3 for s in range(SLICES)]).astype(np.float64)


def instance_nu(k):
    rng = np.random.default_rng(FIRST_SEED + k)
    return [NU0 + NU_SD * rng.standard_normal((N, N)) for _ in range(SLICES)]


def output_errors(L, nus, k, j, cols):
    """Output errors (n x N) and the number of events per coefficient for the
    inputs `cols` of instance k at time index j."""
    tau = float(TAUS[j])
    x = np.random.default_rng([INPUT_SEED, k, j]).integers(0, Q, (N, BATCH))[:, cols]
    n = x.shape[1]
    bits = np.empty((N, DIGITS, n))
    for d in range(DIGITS):
        bits[:, d, :] = (x >> d) & 1
    bits = bits.reshape(N, DIGITS * n)
    e = np.zeros((N, n))
    ev = np.zeros((N, n), np.int64)
    for s in range(SLICES):
        D = L[s] * (tau ** (-nus[s]) / tau ** (-0.06) - 1.0)    # deviation in levels
        R = D @ bits
        np.rint(R, out=R)                # rint(+-0.5) = 0: an event exactly where |R| > 0.5
        R3 = R.reshape(N, DIGITS, n)
        for d in range(DIGITS):
            e += R3[:, d, :] * float(pow(2, 2 * s + d, Q))
        ev += np.count_nonzero(R3, axis=1)
    e = np.mod(e, Q).astype(np.int64).T
    return e, ev.T


def rebuild_and_decode(weight, outs, targeted, full_instances, per_block, seed, log):
    """Rebuild the chosen transforms instance by instance, decode them with the
    seven rules and compare with the records; keep only what later checks need."""
    L = cell_digits()
    rng = np.random.default_rng([seed, 4])
    st = dict(n=0, n_targeted=0, w_bad=0, o_bad=np.zeros(7, np.int64), first_bad=[], acc=np.zeros(7, np.int64),
              bs_bad=0, one0=0, one3=0)
    keep = {k: [] for k in ("gidx", "allA", "s0", "q_S", "q_kind", "q_p1", "q_v1", "q_p2", "q_v2",
                            "w1_v", "w1_ev", "w1_o1", "w2_v", "w2_o", "w2_S",
                            "p4_S", "p4_kind", "p4_corr", "p4_o")}
    t0 = time.time()
    for k in range(INSTANCES):
        nus = instance_nu(k)
        parts = []
        for j in range(len(TAUS)):
            g0 = (k * len(TAUS) + j) * BATCH
            if k in full_instances:
                cols = np.arange(BATCH)
            else:
                cols = np.union1d(np.flatnonzero(targeted[g0:g0 + BATCH]),
                                  np.random.default_rng([seed, k, j]).choice(BATCH, per_block, replace=False))
            if cols.size == 0:
                continue
            e, ev = output_errors(L, nus, k, j, cols)
            nz = e != 0
            w = nz.sum(axis=1)
            first = nz.argmax(axis=1)
            last = N - 1 - nz[:, ::-1].argmax(axis=1)
            rows = np.arange(len(e))
            all_a = np.all(~nz | IN_A[e], axis=1)        # every wrong value in A (true if none is wrong)
            parts.append((g0 + cols, w, e @ ZP.T % Q, first, e[rows, first], last, e[rows, last],
                          np.where(w == 1, ev[rows, first], -1), all_a))
        if not parts:
            continue
        g, w, S, p1, v1, p2, v2, ev1, all_a = (np.concatenate(x) for x in zip(*parts))
        dec = [decode(S, r) for r in range(7)]
        o = np.stack([classify(w, d, (p1, v1), (p2, v2)) for d in dec], axis=1)
        bad = (o != outs[g]) | (w != weight[g])[:, None]
        st["n"] += g.size
        st["n_targeted"] += int(targeted[g].sum())
        st["w_bad"] += int((w != weight[g]).sum())
        st["o_bad"] += (o != outs[g]).sum(axis=0)
        st["first_bad"] += g[bad.any(axis=1)][:3].tolist()
        st["acc"] += np.isin(o, [SILENT, WRONG]).sum(axis=0)
        b3, b4 = brute_single(S, 3), brute_single(S, 4)
        one0, one3 = dec[0][0] == 1, dec[3][0] == 1
        st["bs_bad"] += int((b3 > 1).sum() + (one0 != (b3 == 1)).sum() + (one3 != (b4 == 1)).sum())
        st["one0"] += int(one0.sum())
        st["one3"] += int(one3.sum())
        keep["gidx"].append(g)
        keep["allA"].append(all_a)
        keep["s0"].append(S[:, 0].astype(np.int16))
        s2 = np.flatnonzero((dec[2][0] == -1) | (dec[2][0] == 2))
        keep["q_S"].append(S[s2, :3].astype(np.int16))
        keep["q_kind"].append(dec[2][0][s2])
        for name, arr in zip(("q_p1", "q_v1", "q_p2", "q_v2"), dec[2][1:]):
            keep[name].append(arr[s2].astype(np.int16))
        m1, m2 = w == 1, w == 2
        keep["w1_v"].append(v1[m1].astype(np.int16))
        keep["w1_ev"].append(ev1[m1].astype(np.int16))
        keep["w1_o1"].append(o[m1, 1])
        keep["w2_v"].append(np.stack([v1[m2], v2[m2]], axis=1).astype(np.int16))
        keep["w2_o"].append(o[m2][:, [2, 4, 5, 6]])
        keep["w2_S"].append(S[m2, :3].astype(np.int16))
        s4 = np.flatnonzero((dec[4][0] == -1) | (dec[4][0] == 2))
        p4 = np.union1d(s4[o[s4, 4] == WRONG], rng.choice(s4, min(5, s4.size), replace=False))
        keep["p4_S"].append(S[p4].astype(np.int16))
        keep["p4_kind"].append(dec[4][0][p4])
        keep["p4_corr"].append(np.stack([d[p4] for d in dec[4][1:]], axis=1).astype(np.int16))
        keep["p4_o"].append(o[p4, 4])
        if (k + 1) % 32 == 0:
            log(f"rebuilt and decoded instances: {k + 1} of {INSTANCES} ({time.time() - t0:.0f} s)")
    kept = {name: np.concatenate(v) for name, v in keep.items()}
    return st, kept


# ---------------------------------------------------------------- statistics
_LOG_BINOM = {}


def binom_cdf(k, n, p):
    if k < 0:
        return 0.0
    x = np.arange(k + 1)
    if (k, n) not in _LOG_BINOM:
        _LOG_BINOM[(k, n)] = np.array([math.lgamma(n + 1) - math.lgamma(v + 1) - math.lgamma(n - v + 1) for v in x])
    t = _LOG_BINOM[(k, n)] + x * math.log(p) + (n - x) * math.log1p(-p)
    m = t.max()
    return float(math.exp(m) * np.exp(t - m).sum())


def solve_decreasing(f, target):
    """p with f(p) = target for f decreasing in p, by bisection in log p."""
    lo, hi = math.log(1e-15), math.log(1 - 1e-15)
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if f(math.exp(mid)) > target:
            lo = mid
        else:
            hi = mid
    return math.exp(0.5 * (lo + hi))


def clopper_pearson(k, n):
    """Exact 95 % interval, 2.5 % in each tail; for k = 0 the one-sided upper limit."""
    if k == 0:
        return 0.0, -math.expm1(math.log(0.05) / n)
    lo = solve_decreasing(lambda p: binom_cdf(k - 1, n, p), 0.975)
    hi = 1.0 if k == n else solve_decreasing(lambda p: binom_cdf(k, n, p), 0.025)
    return lo, hi


def boot_interval(num, den, idx):
    """Percentile 95 % interval of sum(num) / sum(den) over replicates of instances."""
    x = num[idx].sum(axis=1) / den[idx].sum(axis=1)
    return np.percentile(x, [2.5, 97.5])


# ---------------------------------------------------------------- reading
def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def plan_values(path):
    """Assignments of the plan, read as literals (the file is not executed)."""
    out = {}
    for node in ast.parse(open(path).read()).body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Tuple):
                    for t, v in zip(tgt.elts, ast.literal_eval(node.value)):
                        out[t.id] = v
                else:
                    out[tgt.id] = ast.literal_eval(node.value)
    return out


def log_sections(lines, names):
    """Rows of the tables printed in the log, split at runs of two or more spaces."""
    out, section = {n: [] for n in names}, None
    for ln in lines:
        body = ln.split("] ", 1)[-1].strip()
        if re.match(r"^[a-z_]+$", body):
            section = body if body in names else None
            continue
        if section and re.match(r"^\d references, ", body):
            out[section].append(re.split(r"\s{2,}", body))
        elif section and not re.match(r"^rule\s", body):
            section = None
    return out


class Num:
    """A number of the Record that must equal x rounded at the precision it is printed with; for a number the
    Record gives as approximate ("about", "some") a relative tolerance rel."""

    def __init__(self, x, rel=0.0):
        self.x = float(x)
        self.rel = rel


def match_fragment(parts, text):
    rx = "".join(re.escape(p) if isinstance(p, str) else r"(-?\d+(?:\.\d+)?(?:e-?\d+)?)" for p in parts)
    nums = [p for p in parts if not isinstance(p, str)]
    for m in re.finditer(rx, text):
        good = True
        for s, p in zip(m.groups(), nums):
            v = float(s)
            mant, _, ex = s.partition("e")
            dec = len(mant.split(".")[1]) if "." in mant else 0
            res = 10.0 ** (-dec + (int(ex) if ex else 0))
            good &= abs(v - p.x) <= max(0.5 * res * (1 + 1e-9) + 1e-15, p.rel * abs(p.x))
        if good:
            return m.start(), m.end()
    return None


# ---------------------------------------------------------------- the check
class Report:
    def __init__(self):
        self.items = []

    def add(self, name, ok, detail):
        self.items.append((name, bool(ok), detail))
        print(f"{'ok  ' if ok else 'FAIL'} {name}: {detail}", flush=True)


def main():
    ap = argparse.ArgumentParser(description="Independent check of E27 (R3, R4).")
    ap.add_argument("--run", required=True, help="results/E27/<run>")
    ap.add_argument("--full-instances", default="0,128,255",
                    help="instances rebuilt for all their transforms (comma list, 'all' or 'none')")
    ap.add_argument("--sample-per-block", type=int, default=32,
                    help="transforms rebuilt at random from every instance and time")
    ap.add_argument("--rebuild-weights", default="2,3",
                    help="numbers of wrong coefficients whose transforms are all rebuilt (comma list or 'none')")
    ap.add_argument("--seed", type=int, default=2727, help="seed of my own random samples")
    ap.add_argument("--out", default=None, help="output file (default <run>/independent_check.txt)")
    args = ap.parse_args()
    run_dir = args.run.rstrip("/")
    run = os.path.basename(run_dir)
    out_path = args.out or os.path.join(run_dir, DEFAULT_OUT)
    fi = args.full_instances.strip().lower()
    full_instances = set(range(INSTANCES)) if fi == "all" else \
        (set() if fi in ("", "none") else {int(v) for v in fi.split(",")})
    rep = Report()
    t_start = time.time()

    def log(msg):
        print(f"  [{time.time() - t_start:6.0f} s] {msg}", flush=True)

    protocol_path = os.path.join("experiments", "E27", "E27_protocol.md")
    plan_path = os.path.join("experiments", "E27", "E27_config.py")
    log_path = os.path.join("logs", "E27", f"E27_{run}.log")
    cfg = json.load(open(os.path.join(run_dir, "config.json")))
    e21_run = cfg.get("rule_0_compared_with", "").split()[-1]
    e21_dir = os.path.join("results", "E21.1", e21_run)
    log_lines = open(log_path).read().splitlines()

    # ------------------------------------------------ 0. setup and plan
    half = ORDER2 // 2
    field_ok = pow(W0, 256, Q) == 1 and pow(W0, 128, Q) == Q - 1 and len(set(Z.tolist())) == N and \
        A_VALUES.size == 50 and all(Q % p for p in range(2, 88)) and ORDER2 == 3840 and pow(2, half, Q) == Q - 1 \
        and np.all(DLOG[Z] >= 0) and int((DLOG[A_VALUES] % half).max()) == 24
    rep.add("setup", field_ok,
            f"q = {Q} prime, w = {W0} of order 256, 256 distinct z_i, |A| = {A_VALUES.size}, A or A + A: "
            f"{int(IN_AA[1:].sum())} nonzero values and 0; 2 has order {ORDER2}, -1 = 2^{half}, every z_i a power "
            f"of 2, the exponents of A mod {half} are 0 to {int((DLOG[A_VALUES] % half).max())}")
    plan = plan_values(plan_path)
    mine = dict(N=N, Q=Q, CELL_BITS=2, DAC_BITS=1, FIRST_SEED=FIRST_SEED, INSTANCES=INSTANCES, TAUS=TAUS,
                BATCH=BATCH, INPUT_SEED=INPUT_SEED, PAIR_SAMPLE=PAIR_SAMPLE,
                WEIGHT_CLASSES=[list(c) for c in CLASSES])
    bad = [k for k, v in mine.items()
           if json.dumps(plan.get(k)) != json.dumps(v) or json.dumps(cfg["config"].get(k)) != json.dumps(v)]
    boot_seed = plan.get("BOOT_SEED")
    if boot_seed is None or cfg["config"].get("BOOT_SEED") != boot_seed:
        bad.append("BOOT_SEED")
    rep.add("plan and config.json", not bad,
            f"plan, config.json and the protocol agree on N, q, seeds, instances, times, batch, pair sample, weight "
            f"classes; bootstrap seed {boot_seed}" if not bad else f"differ: {bad}")

    rec = np.load(os.path.join(run_dir, "records", "outcomes.npz"))
    records = {k: rec[k] for k in rec.files}
    need = {"tau", "instance", "weight", "in_A", "s0"} | {f"outcome_{r}" for r in range(7)}
    weight, tau = records["weight"].astype(np.int64), records["tau"].astype(np.int64)
    inst = records["instance"].astype(np.int64)
    outs = np.stack([records[f"outcome_{r}"].astype(np.int8) for r in range(7)], axis=1)
    ntr = INSTANCES * len(TAUS) * BATCH
    tau_expected = np.tile(np.repeat(np.array(TAUS), BATCH), INSTANCES)
    inst_expected = np.repeat(np.arange(INSTANCES), len(TAUS) * BATCH)
    struct_ok = need <= set(records) and weight.size == ntr and np.array_equal(tau, tau_expected) and \
        np.array_equal(inst, inst_expected) and outs.min() >= 0 and outs.max() <= 5 and weight.min() >= 0 and \
        weight.max() <= N
    rep.add("records", struct_ok,
            f"{weight.size} transforms (256 instances x 6 times x 4096 inputs = {ntr}) with time, instance, weight, "
            f"the flag 'every wrong value in A', s0 and 7 outcomes, in the order instance, time, input; outcome codes in "
            f"0..5")
    in_a = records["in_A"].astype(bool) if "in_A" in records else np.zeros(weight.size, bool)

    # ------------------------------------------------ 1. tables from the records
    cls = np.zeros(ntr, np.int64)
    for c, (_, lo, hi) in enumerate(CLASSES):
        cls[(weight >= lo) & (weight <= hi)] = c
    ti = np.searchsorted(np.array(TAUS), tau)
    wrong = weight > 0
    class_n = np.bincount(cls, minlength=len(CLASSES))
    wrong_t = np.bincount(ti[wrong], minlength=len(TAUS))
    it = inst * len(TAUS) + ti
    wrong_it = np.bincount(it[wrong], minlength=INSTANCES * len(TAUS)).reshape(INSTANCES, len(TAUS)).astype(float)
    counts_w = np.zeros((7, len(CLASSES), 6), np.int64)
    counts_t = np.zeros((7, len(TAUS), 6), np.int64)
    rep_it = []
    for r in range(7):
        o_r = outs[:, r].astype(np.int64)
        counts_w[r] = np.bincount(cls * 6 + o_r, minlength=len(CLASSES) * 6).reshape(len(CLASSES), 6)
        counts_t[r] = np.bincount(ti * 6 + o_r, minlength=len(TAUS) * 6).reshape(len(TAUS), 6)
        rep_it.append(np.bincount(it[o_r == REPAIRED], minlength=INSTANCES * len(TAUS))
                      .reshape(INSTANCES, len(TAUS)).astype(float))
    boot_idx = np.random.default_rng(boot_seed).integers(0, INSTANCES, (BOOT_REPLICATES, INSTANCES))

    # outputs at risk, as I read the Definitions: an output with k wrong coefficients cannot have the syndromes
    # of a correction at c coordinates if k + c <= R (any R columns are independent); rule 2 (R = 3, c = 2) is
    # not at risk at two wrong values in A (G3), rule 5 (R = 4, c = 2) not at three wrong values in A (G5)
    risk = np.zeros((7, ntr), bool)
    risk[0] = risk[1] = risk[4] = risk[6] = weight >= 3
    risk[3] = weight >= 4
    risk[2] = (weight >= 3) | ((weight == 2) & ~in_a)
    risk[5] = (weight >= 4) | ((weight == 3) & ~in_a)
    accepted = np.stack([np.isin(outs[:, r], [SILENT, WRONG]) for r in range(7)])
    risk_w = np.stack([np.bincount(cls[risk[r]], minlength=len(CLASSES)) for r in range(7)])
    risk_t = np.stack([np.bincount(ti[risk[r]], minlength=len(TAUS)) for r in range(7)])
    acc_in_w = np.stack([np.bincount(cls[risk[r] & accepted[r]], minlength=len(CLASSES)) for r in range(7)])
    acc_out = np.array([int((accepted[r] & ~risk[r]).sum()) for r in range(7)])
    acc_in_t = np.stack([np.bincount(ti[risk[r] & accepted[r]], minlength=len(TAUS)) for r in range(7)])

    bw = {}                                   # by_weight, by column name
    for r in range(7):
        for c, (label, _, _) in enumerate(CLASSES):
            k = int(counts_w[r, c, SILENT] + counts_w[r, c, WRONG])
            nr = int(risk_w[r, c])
            lo, hi = clopper_pearson(int(acc_in_w[r, c]), nr) if nr else (None, None)
            row = {"rule": RULES[r], "wrong_coefficients": label, "outputs": str(int(class_n[c])),
                   "accepted_wrong": str(k), "outputs_at_risk": str(nr),
                   "accepted_lo": f"{lo:.2e}" if nr else "", "accepted_hi": f"{hi:.2e}" if nr else ""}
            row.update({o: str(int(counts_w[r, c, i])) for i, o in enumerate(OUTCOMES)})
            bw[(r, c)] = row
    bt = {}
    for r in range(7):
        for t, tv in enumerate(TAUS):
            n = int(wrong_t[t])
            c = counts_t[r, t]
            k = int(c[SILENT] + c[WRONG])
            nr_t = int(risk_t[r, t])
            lo, hi = clopper_pearson(int(acc_in_t[r, t]), nr_t) if nr_t else (None, None)
            blo, bhi = boot_interval(rep_it[r][:, t], wrong_it[:, t], boot_idx)
            corrected = int(c[REPAIRED] + c[WRONG])
            row = {"rule": RULES[r], "tau": str(tv), "wrong_outputs": str(n), "outputs_at_risk": str(int(risk_t[r, t])),
                   "repaired": str(int(c[REPAIRED])),
                   "repaired_share": f"{c[REPAIRED] / n:.4f}", "share_lo": f"{blo:.4f}", "share_hi": f"{bhi:.4f}",
                   "rejected": str(int(c[REJECTED])), "accepted_wrong": str(k),
                   "accepted_lo": f"{lo:.2e}" if nr_t else "", "accepted_hi": f"{hi:.2e}" if nr_t else "",
                   "corrected": str(corrected), "wrong_repair": str(int(c[WRONG])),
                   "wrong_among_corrected": "", "wrong_among_corrected_lo": "", "wrong_among_corrected_hi": ""}
            if corrected:
                wlo, whi = clopper_pearson(int(c[WRONG]), corrected)
                row.update(wrong_among_corrected=f"{c[WRONG] / corrected:.2e}", wrong_among_corrected_lo=f"{wlo:.2e}",
                           wrong_among_corrected_hi=f"{whi:.2e}")
            bt[(r, t)] = row
    gn = {}
    for r in range(1, 7):
        for t, tv in enumerate(TAUS):
            g = rep_it[r][:, t] - rep_it[0][:, t]
            glo, ghi = boot_interval(g, wrong_it[:, t], boot_idx)
            gn[(r, t)] = {"rule": RULES[r], "tau": str(tv),
                          "gain_in_repaired_share":
                              f"{(counts_t[r, t, REPAIRED] - counts_t[0, t, REPAIRED]) / wrong_t[t]:.4f}",
                          "lo": f"{glo:.4f}", "hi": f"{ghi:.4f}"}

    def compare(name, csv_rows, mine_rows, what, skip=()):
        """Compare a table column by column; my rows are dicts in table order."""
        diffs = []
        if len(csv_rows) != len(mine_rows):
            diffs.append(f"{len(csv_rows)} rows, expected {len(mine_rows)}")
        cols = [c for c in (csv_rows[0].keys() if csv_rows else []) if c not in skip]
        unknown = [c for c in cols if mine_rows and c not in mine_rows[0]]
        if unknown:
            diffs.append(f"columns I do not compute: {unknown}")
        for row, m in zip(csv_rows, mine_rows):
            bad_c = [c for c in cols if c in m and row[c] != m[c]]
            if bad_c:
                diffs.append(f"{m['rule']} / {list(m.values())[1]}: " +
                             ", ".join(f"{c} csv {row[c]!r} mine {m[c]!r}" for c in bad_c[:3]))
        rep.add(name, not diffs, what if not diffs else "; ".join(diffs[:3]))
        return not diffs

    EXP_COLS = ("expected_for_uniform_syndromes", "expected_given_s0")
    csv_w = read_csv(os.path.join(run_dir, "by_weight.csv"))
    csv_t = read_csv(os.path.join(run_dir, "by_time.csv"))
    csv_g = read_csv(os.path.join(run_dir, "gain.csv"))
    bw_rows = [bw[(r, c)] for r in range(7) for c in range(len(CLASSES))]
    bt_rows = [bt[(r, t)] for r in range(7) for t in range(len(TAUS))]
    gn_rows = [gn[(r, t)] for r in range(1, 7) for t in range(len(TAUS))]
    compare("by_weight.csv recounted", csv_w, bw_rows,
            f"{len(bw_rows)} rows: outputs, the 6 outcomes, accepted wrong, my outputs at risk and my Clopper-Pearson "
            f"limits over them (blank where none is at risk) equal to my recount (expected numbers below)",
            skip=EXP_COLS)
    compare("by_time.csv recounted", csv_t, bt_rows,
            f"{len(bt_rows)} rows equal to my recount: shares, my bootstrap of the share ({BOOT_REPLICATES} replicates "
            f"of 256 instances drawn with default_rng({boot_seed}).integers, percentiles 2.5 and 97.5), my outputs at "
            f"risk, my Clopper-Pearson limits of accepted wrong over them (blank where none) and of wrong among "
            f"corrected (expected numbers below)", skip=EXP_COLS)
    compare("gain.csv recounted", csv_g, gn_rows,
            f"{len(gn_rows)} rows: difference of repaired shares, rule k minus rule 0, and my bootstrap of it over the "
            f"same replicates of instances")

    # G1 against E21.1
    e21w = [r for r in read_csv(os.path.join(e21_dir, "by_weight.csv")) if r["rule"] == "all"]
    e21t = [r for r in read_csv(os.path.join(e21_dir, "by_time.csv")) if r["rule"] == "all"]
    g1w = len(e21w) == len(CLASSES) and all(
        r["wrong_coefficients"] == CLASSES[c][0] and int(r["transforms"]) == class_n[c] and
        [int(r[o]) for o in OUTCOMES] == [int(v) for v in counts_w[0, c]] for c, r in enumerate(e21w))
    g1t, g1ci = len(e21t) == len(TAUS) + 1, True
    for r in e21t:
        if r["tau"] == "all":
            tot = counts_t[0].sum(axis=0)
            g1t &= int(r["wrong_outputs"]) == int(wrong.sum()) and int(r["repaired"]) == tot[REPAIRED] and \
                int(r["rejected"]) == tot[REJECTED] and int(r["silent"]) == tot[SILENT] and \
                int(r["wrong_repair"]) == tot[WRONG] and int(r["transforms"]) == ntr
            continue
        t = TAUS.index(int(r["tau"]))
        c = counts_t[0, t]
        k = int(c[SILENT] + c[WRONG])
        g1t &= int(r["transforms"]) == int((ti == t).sum()) and int(r["wrong_outputs"]) == wrong_t[t] and \
            int(r["repaired"]) == c[REPAIRED] and int(r["rejected"]) == c[REJECTED] and \
            int(r["silent"]) == c[SILENT] and int(r["wrong_repair"]) == c[WRONG] and int(r["accepted_wrong"]) == k
        lo, hi = clopper_pearson(k, int(wrong_t[t]))
        g1ci &= f"{lo:.4e}" == r["accepted_exact_lo"] and f"{hi:.4e}" == r["accepted_exact_hi"]
    rep.add("G1 rule 0 = rule all of E21.1", g1w and g1t,
            f"against {e21_dir}: by weight {g1w} (6 classes, all outcomes), by time {g1t} "
            f"(transforms, wrong outputs, repaired, rejected, silent, wrong repair, accepted, and the totals)")
    rep.add("intervals against E21.1", g1ci,
            "my Clopper-Pearson limits for rule 0 equal the 5-digit limits of rule all of E21.1 at every time")

    # ------------------------------------------------ 2. decoders on constructed errors
    rng = np.random.default_rng(args.seed)
    queries, qtags = [], []          # syndromes for the exhaustive search over pairs in A

    def add_queries(tag, S, dec2):
        """Rows that rule 2 decides by its pair search (neither clean nor one error)."""
        kind = dec2[0]
        stage = np.flatnonzero((kind == -1) | (kind == 2))
        queries.append(S[stage, :3])
        qtags.append((tag, stage, dec2))

    def check_corrections(S, decs):
        bad = 0
        for r, d in enumerate(decs):
            refs = 3 if r <= 2 else 4
            m = d[0] >= 1
            bad += int(np.any(correction_syndromes(d)[m][:, :refs] != S[m][:, :refs]))
        return bad == 0

    # every single error
    pos = np.repeat(np.arange(N), Q - 1)
    val = np.tile(np.arange(1, Q), N)
    S1 = syndromes_sparse(pos[:, None], val[:, None])
    w1 = np.ones(pos.size, np.int64)
    o_single, d_single = [], []
    for r in range(7):
        d = decode(S1, r)
        d_single.append(d)
        o_single.append(classify(w1, d, (pos, val), (pos, val)))
    allowed1 = IN_AA[val]
    ok_single = all(np.all(o_single[r] == REPAIRED) for r in (0, 2, 3, 4, 5, 6)) and \
        np.all(o_single[1][allowed1] == REPAIRED) and np.all(o_single[1][~allowed1] == REJECTED) and \
        check_corrections(S1, d_single)
    rep.add("decoders: every single error", ok_single,
            f"{pos.size} errors (256 positions x 7680 values): rules 0, 2-6 repair all; rule 1 repairs the "
            f"{int(allowed1.sum())} with values in A or A + A and rejects the other {int((~allowed1).sum())}; "
            f"corrections reproduce the syndromes")
    del S1, o_single, d_single

    # pairs with values in A: a random sample of the 81 600 000
    pick = rng.choice(NPOS * A_VALUES.size ** 2, PAIR_SAMPLE, replace=False)
    pi, ci = pick % NPOS, pick // NPOS
    sa_pos = np.stack([TRI_I[pi], TRI_J[pi]], axis=1)
    sa_val = np.stack([A_VALUES[ci // A_VALUES.size], A_VALUES[ci % A_VALUES.size]], axis=1)
    SA = syndromes_sparse(sa_pos, sa_val)
    w2 = np.full(PAIR_SAMPLE, 2)
    dA = [decode(SA, r) for r in range(7)]
    oA = [classify(w2, d, (sa_pos[:, 0], sa_val[:, 0]), (sa_pos[:, 1], sa_val[:, 1])) for d in dA]
    add_queries("sample", SA, dA[2])
    okA = all(np.all(oA[r] == REJECTED) for r in (0, 1, 3)) and all(np.all(oA[r] == REPAIRED) for r in (4, 5, 6)) \
        and np.all(np.isin(oA[2], [REPAIRED, REJECTED])) and check_corrections(SA, dA)
    rep.add("decoders: pairs with values in A", okA,
            f"{PAIR_SAMPLE} random pairs: rules 0, 1, 3 reject all, rules 4, 5, 6 repair all; rule 2 repairs "
            f"{int((oA[2] == REPAIRED).sum())} and rejects {int((oA[2] == REJECTED).sum())} (checked against "
            f"ambiguity below)")

    # pairs of any value
    npr = 100_000
    pk = rng.choice(NPOS, npr)
    sv_pos = np.stack([TRI_I[pk], TRI_J[pk]], axis=1)
    sv_val = rng.integers(1, Q, (npr, 2))
    SV = syndromes_sparse(sv_pos, sv_val)
    dV = [decode(SV, r) for r in range(7)]
    oV = [classify(np.full(npr, 2), d, (sv_pos[:, 0], sv_val[:, 0]), (sv_pos[:, 1], sv_val[:, 1])) for d in dV]
    add_queries("any pairs", SV, dV[2])
    bothA, bothAA = IN_A[sv_val].all(1), IN_AA[sv_val].all(1)
    okV = all(np.all(oV[r] == REJECTED) for r in (0, 1, 3)) and np.all(oV[4] == REPAIRED) and \
        np.all(oV[5][bothA] == REPAIRED) and np.all(oV[5][~bothA] == REJECTED) and \
        np.all(oV[6][bothAA] == REPAIRED) and np.all(oV[6][~bothAA] == REJECTED) and \
        not np.any(oV[2] == SILENT) and check_corrections(SV, dV)
    rep.add("decoders: pairs of any value", okV,
            f"{npr} random pairs: rule 4 repairs all, rule 5 repairs the {int(bothA.sum())} in A and rejects the "
            f"rest, rule 6 repairs the {int(bothAA.sum())} in A or A + A and rejects the rest, rules 0, 1, 3 reject "
            f"all; rule 2 repairs {int((oV[2] == REPAIRED).sum())}, wrongly {int((oV[2] == WRONG).sum())}")

    # triples
    ntri = 3000
    trip = {}
    for name, values in (("A", lambda m: A_VALUES[rng.integers(0, A_VALUES.size, (m, 3))]),
                         ("any", lambda m: rng.integers(1, Q, (m, 3)))):
        tp = np.sort(np.stack([rng.choice(N, 3, replace=False) for _ in range(ntri)]), axis=1)
        tv = values(ntri)
        ST = syndromes_sparse(tp, tv)
        dT = [decode(ST, r) for r in range(7)]
        oT = [classify(np.full(ntri, 3), d, (tp[:, 0], tv[:, 0]), (tp[:, 1], tv[:, 1])) for d in dT]
        add_queries(f"triples {name}", ST, dT[2])
        trip[name] = oT
        okT = np.all(oT[3] == REJECTED) and all(np.all(np.isin(o, [REJECTED, WRONG])) for o in oT) and \
            check_corrections(ST, dT)
        rep.add(f"decoders: triples, values {name}", okT,
                f"{ntri} random triples: never silent, never repaired, rule 3 rejects all; wrong repairs by rule "
                + ", ".join(f"{r}: {int((oT[r] == WRONG).sum())}" for r in range(7)))
    oTA = trip["A"]
    amb_pairs_3000 = int((oA[2][:3000] == REJECTED).sum())
    known = [(3000 - amb_pairs_3000, 2994), (int((oTA[2] == WRONG).sum()), 5), (int((oTA[4] == WRONG).sum()), 4),
             (int((oTA[5] == WRONG).sum()), 0)]

    def poisson_compatible(a, b):        # two counts from samples of the same size, loose 99.9 % check
        return abs(a - b) <= 3.3 * math.sqrt(a + b + 1)
    rep.add("known before the run (other random samples)",
            all(poisson_compatible(3000 - a, 3000 - b) if b > 100 else poisson_compatible(a, b) for a, b in known),
            f"my samples of 3000: rule 2 repairs {known[0][0]} of 3000 pairs in A (protocol 2994), wrongly "
            f"{known[1][0]} triples (5); rule 4 {known[2][0]} (4); rule 5 {known[3][0]} (0); compatible")

    # ------------------------------------------------ 3. the transforms rebuilt
    log("rebuilding transforms from the crossbar model")
    amb_w2 = (weight == 2) & (outs[:, 5] == REPAIRED) & (outs[:, 2] == REJECTED)
    rw = args.rebuild_weights.strip().lower()
    rebuild_w = [] if rw in ("", "none") else [int(v) for v in rw.split(",")]
    targeted = np.any((outs == SILENT) | (outs == WRONG), axis=1) | ((outs[:, 1] == REJECTED) & (weight == 1)) | \
        amb_w2 | np.isin(weight, rebuild_w)
    st, kp = rebuild_and_decode(weight, outs, targeted, full_instances, args.sample_per_block, args.seed, log)
    queries.append(kp["q_S"].astype(np.int64))
    qtags.append(("transforms", np.arange(kp["q_kind"].size),
                  (kp["q_kind"],) + tuple(kp[n].astype(np.int64) for n in ("q_p1", "q_v1", "q_p2", "q_v2"))))
    n_w2_rebuilt = len(kp["w2_S"])
    queries.append(kp["w2_S"].astype(np.int64))           # counts of pairs in A for the rebuilt pairs
    n_full = len(full_instances) * len(TAUS) * BATCH
    rep.add("transforms rebuilt: weights", st["w_bad"] == 0,
            f"{st['n']} transforms rebuilt ({n_full} of {len(full_instances)} whole instances, all "
            f"{int(targeted.sum())} with {args.rebuild_weights} wrong coefficients, marked accepted wrong, single "
            f"rejected by rule 1 or pair repaired by rule 5 and rejected by rule 2, and {args.sample_per_block} at "
            f"random per instance and time): weights equal to the "
            f"records" if st["w_bad"] == 0 else f"{st['w_bad']} weights differ, first at {st['first_bad'][:3]}")
    o_ok = int(st["o_bad"].sum()) == 0
    rep.add("transforms rebuilt: outcomes", o_ok,
            "my decoders give the recorded outcome of all 7 rules on every rebuilt transform" if o_ok else
            "differ: " + ", ".join(f"rule {r}: {int(st['o_bad'][r])}" for r in range(7)) +
            f"; first at {st['first_bad'][:3]}")
    gidx = kp["gidx"]
    w23 = (weight == 2) | (weight == 3)
    flag_ok = np.array_equal(in_a[gidx], kp["allA"]) and (np.isin(np.flatnonzero(w23), gidx).all() or
                                                          set(rebuild_w) != {2, 3})
    m1, m2 = weight == 1, weight == 2
    flag_all = np.array_equal(in_a[m2], outs[m2, 5] == REPAIRED) and np.all(outs[m1 & in_a, 1] == REPAIRED) and \
        np.all(in_a[weight == 0])
    if "s0" in records:
        s0_rec = records["s0"].astype(np.int64)
        s0_ok = np.array_equal(s0_rec[gidx], kp["s0"].astype(np.int64)) and np.all(s0_rec[weight == 0] == 0) and \
            np.all(s0_rec[weight == 1] != 0)
        rep.add("records s0", s0_ok,
                f"the recorded s0 equals my s0 = sum of the errors mod q on all {gidx.size} rebuilt transforms; 0 for "
                f"every output without wrong coefficients, nonzero for every one with one" if s0_ok else
                f"the recorded s0 differs from mine on {int((s0_rec[gidx] != kp['s0']).sum())} rebuilt transforms, "
                f"first at {gidx[s0_rec[gidx] != kp['s0']][:3].tolist()}")
    rep.add("records in_A", flag_ok and flag_all,
            f"the flag 'every wrong value in A' equals mine on all {gidx.size} rebuilt transforms, among them "
            f"{int(np.isin(gidx, np.flatnonzero(w23)).sum())} of the {int(w23.sum())} with two or three wrong "
            f"coefficients ({int(in_a[m2].sum())} and "
            f"{int(in_a[weight == 3].sum())} flagged); over all records it equals 'rule 5 repairs' at two wrong "
            f"coefficients, implies 'rule 1 repairs' at one, and holds for every output without wrong coefficients"
            if flag_ok and flag_all else f"the flag differs from mine on {int((in_a[gidx] != kp['allA']).sum())} "
            f"rebuilt transforms, first at {gidx[in_a[gidx] != kp['allA']][:3].tolist()}; consistency with the "
            f"outcomes over all records: {flag_all}")
    acc_rec = np.array([int(np.isin(outs[:, r], [SILENT, WRONG]).sum()) for r in range(7)])
    rep.add("accepted wrong outputs rebuilt",
            st["n_targeted"] == int(targeted.sum()) and np.array_equal(st["acc"], acc_rec),
            "every accepted wrong output of every rule rebuilt and decoded the same: " +
            ", ".join(f"rule {r}: {int(st['acc'][r])}" for r in range(7)))
    rep.add("rules 0 and 3 by search over positions", st["bs_bad"] == 0,
            f"on the rebuilt transforms, one error is accepted exactly where one position explains the syndromes "
            f"({st['one0']} with 3, {st['one3']} with 4 references)")

    # rule 1: the single errors it rejects
    vals1, ev1, o1 = kp["w1_v"].astype(np.int64), kp["w1_ev"], kp["w1_o1"]
    rej1 = o1 == REJECTED
    all_rej1 = int(((weight == 1) & (outs[:, 1] == REJECTED)).sum())
    ok_r1 = int(rej1.sum()) == all_rej1 and not IN_AA[vals1[rej1]].any() and IN_AA[vals1[~rej1]].all() \
        and np.all(o1[~rej1] == REPAIRED)
    min_ev = int(ev1[rej1].min()) if rej1.any() else 0
    low_ev = ev1 <= 2
    rep.add("rule 1: rejected single errors", ok_r1,
            f"all {all_rej1} single errors rejected by rule 1 rebuilt: none has its value in A or A + A, each "
            f"coefficient carries {min_ev} or more events; the {int((~rej1).sum())} rebuilt ones it repairs have "
            f"values in the set; of {int(low_ev.sum())} rebuilt coefficients with 1 or 2 events "
            f"{int(IN_AA[vals1[low_ev]].sum())} have values in A or A + A")
    one_ev = ev1 == 1
    rep.add("one event gives a value of A", IN_A[vals1[one_ev]].all(),
            f"{int(one_ev.sum())} rebuilt single errors from one event: values in A for {int(IN_A[vals1[one_ev]].sum())}")

    # weight 2: rule 2 wrong repairs, rules 5 and 6 rejections
    v2pair, o2 = kp["w2_v"].astype(np.int64), kp["w2_o"]           # outcomes of rules 2, 4, 5, 6
    wr2 = o2[:, 0] == WRONG
    rec_wr2 = (weight == 2) & (outs[:, 2] == WRONG)
    ok_w2 = int(wr2.sum()) == int(rec_wr2.sum()) and not IN_A[v2pair[wr2]].all(1).any() and \
        np.all(outs[rec_wr2, 4] == REPAIRED) and np.all(np.isin(outs[rec_wr2, 5], [REPAIRED, REJECTED]))
    r5, r6 = o2[:, 2] == REJECTED, o2[:, 3] == REJECTED
    ok_56 = not IN_A[v2pair[r5]].all(1).any() and IN_A[v2pair[o2[:, 2] == REPAIRED]].all() and \
        not IN_AA[v2pair[r6]].all(1).any() and IN_AA[v2pair[o2[:, 3] == REPAIRED]].all() and \
        np.all(np.isin(o2[:, 2:], [REPAIRED, REJECTED]))
    rep.add("weight 2 rebuilt: reasons", ok_w2 and ok_56,
            f"all {int(wr2.sum())} two-error outputs repaired wrongly by rule 2 rebuilt, none with both values in A, "
            f"each repaired by rule 4 and repaired or rejected by rule 5; of {len(o2)} rebuilt two-error outputs rule 5 "
            f"repairs those with both values in A and rejects the {int(r5.sum())} others, rule 6 likewise with A or "
            f"A + A ({int(r6.sum())} rejected)")

    # rule 4 against a search over all pairs of positions
    cnt2, f2 = brute_two(kp["p4_S"].astype(np.int64))
    k4, corr4 = kp["p4_kind"], kp["p4_corr"].astype(np.int64)
    ok_b4 = np.all(cnt2 <= 1) and np.array_equal(k4 == 2, cnt2 == 1) and \
        np.array_equal(corr4[k4 == 2], f2[cnt2 == 1])
    rep.add("rule 4 by search over pairs of positions", ok_b4,
            f"{k4.size} rebuilt transforms ({int((kp['p4_o'] == WRONG).sum())} wrong repairs): Peterson finds a "
            f"pair exactly where one of the 32 640 pairs of positions explains the four syndromes, the same pair")

    # ------------------------------------------------ 4. pairs with values in A
    log("enumerating all pairs with values in A")
    Qall = np.concatenate(queries)
    n_patterns, n_amb, n_unique, amb_keys, qcount, qpair, unique_by_s0 = enumerate_pairs_in_A(Qall)
    # baselines: a pair can share its three syndromes only with a pair at two other coordinates (fewer
    # coordinates give a nonzero vector on at most three coordinates with three zero syndromes)
    m_v = np.bincount((np.repeat(A_VALUES, A_VALUES.size) + np.tile(A_VALUES, A_VALUES.size)) % Q,
                      minlength=Q).astype(float)                 # pairs of values of A by their sum
    other = math.comb(N - 2, 2)
    expected_random = other * float(A_VALUES.size) ** 2 / float(Q) ** 3
    expected_s0 = float(other * (m_v ** 2).sum() / (float(Q) ** 2 * m_v.sum()))
    c_v = m_v * NPOS                                              # the earlier baseline, over all other pairs
    expected_s0_all = float((c_v * (c_v - 1)).sum() / (float(Q) ** 2 * c_v.sum()))
    n_s0 = int((m_v > 0).sum())
    off = 0
    r2_ok, r2_rows = True, 0
    sample_amb, sample_ok = None, False
    for tag, stage, d in qtags:
        qc, qp = qcount[off:off + stage.size], qpair[off:off + stage.size]
        off += stage.size
        kind = d[0][stage]
        corr = np.stack([d[1][stage], d[2][stage], d[3][stage], d[4][stage]], axis=1)
        r2_ok &= np.array_equal(kind == 2, qc == 1) and np.array_equal(corr[kind == 2], qp[qc == 1])
        r2_rows += stage.size
        if tag == "sample":
            sample_amb = np.zeros(PAIR_SAMPLE, bool)
            sample_amb[stage] = qc >= 2
            sample_ok = bool(np.all(qc >= 1))
    w2_count = qcount[off:off + n_w2_rebuilt]
    rep.add("rule 2 by exhaustive search", r2_ok,
            f"on {r2_rows} syndromes that reach the pair search (constructed and rebuilt), rule 2 corrects exactly "
            f"where one of the {n_patterns} pairs with values in A gives the three syndromes, and that pair")
    # the pairs rule 5 repairs and rule 2 rejects: values in A and ambiguous
    bothA2 = IN_A[v2pair].all(1)
    amb2 = bothA2 & (w2_count >= 2)
    n_amb_w2_rec = int(amb_w2.sum())
    rep_gap = int(counts_w[5, :, REPAIRED].sum() - counts_w[2, :, REPAIRED].sum())
    sub_ok = not np.any((outs[:, 2] == REPAIRED) & (outs[:, 5] != REPAIRED))
    ok722 = np.array_equal(amb2, (o2[:, 0] == REJECTED) & (o2[:, 2] == REPAIRED)) and \
        int(amb2.sum()) == n_amb_w2_rec == rep_gap and sub_ok
    rep.add("rule 5 against rule 2", ok722,
            f"every output rule 2 repairs rule 5 repairs; rule 5 repairs {rep_gap} more, the {n_amb_w2_rec} outputs "
            f"with two wrong coefficients that it repairs and rule 2 rejects; all rebuilt: both values in A and "
            f"another pair with values in A has the same three syndromes for exactly these")

    pc = read_csv(os.path.join(run_dir, "pairs.csv"))[0]
    rep.add("ambiguous pairs, by sorting syndromes",
            n_patterns == NPOS * A_VALUES.size ** 2 and n_amb == amb_keys.size == int(pc["ambiguous"]),
            f"{n_patterns} pairs (C(256, 2) x 50^2); {n_amb} share their three syndromes with another pair "
            f"({n_amb / n_patterns:.4e}; pairs.csv {pc['ambiguous']}), {n_unique} distinct syndromes of the others; "
            f"baselines {expected_random:.4e} (uniform) and {expected_s0:.4e} (uniform given s0, {n_s0} values)")
    zp_rows = zero_patterns_with_0()
    csv_zp = sorted(tuple(int(r[c]) for c in ("b", "c", "d", "value_0", "value_b", "value_c", "value_d"))
                    for r in read_csv(os.path.join(run_dir, "zero_patterns.csv")))
    zp_arr = np.array(zp_rows, np.int64)
    zp_s = syndromes_sparse(np.concatenate([np.zeros((len(zp_arr), 1), np.int64), zp_arr[:, :3]], axis=1),
                            zp_arr[:, 3:]) if len(zp_arr) else np.zeros((0, 4), np.int64)
    zp_sets = len({r[:3] for r in zp_rows})
    rep.add("zero_patterns.csv", zp_rows == csv_zp and np.all(zp_s[:, :3] == 0) and np.all(zp_s[:, 3] != 0),
            f"my enumeration from the null vectors of the 2 731 135 Vandermonde systems: {len(zp_rows)} patterns on "
            f"{zp_sets} sets of coordinates, s0 = s1 = s2 = 0 and s3 != 0 for each; the csv has {len(csv_zp)} rows, "
            f"{'the same' if zp_rows == csv_zp else 'NOT the same'}")
    n_full_pat, n_pair_inst, amb_from_zp = ambiguous_from_zero_patterns(zp_rows)
    same_set = np.array_equal(amb_from_zp, amb_keys)
    rep.add("ambiguous pairs, from the zero patterns", same_set and amb_from_zp.size == n_amb,
            f"{n_full_pat} distinct patterns after the 256 shifts (624 x 256 / 4), {n_pair_inst} pairs from their "
            f"three splits, {amb_from_zp.size} distinct, the same set as by sorting: {same_set}")
    ai, aj, aa, ab = keys_to_pairs(amb_keys)
    SAm = syndromes_sparse(np.stack([ai, aj], 1), np.stack([aa, ab], 1))
    wam = np.full(ai.size, 2)
    o2am = classify(wam, decode(SAm, 2), (ai, aa), (aj, ab))
    o5am = classify(wam, decode(SAm, 5), (ai, aa), (aj, ab))
    amb_rej = int((o2am == REJECTED).sum())
    rep.add("every ambiguous pair decoded", amb_rej == ai.size and np.all(o5am == REPAIRED),
            f"rule 2 rejects {amb_rej} of {ai.size}; with a fourth reference rule 5 repairs "
            f"{int((o5am == REPAIRED).sum())}")
    sample_nonamb = int((~sample_amb).sum())
    s_rep = int((oA[2][~sample_amb] == REPAIRED).sum())
    s_rej = int((oA[2][sample_amb] == REJECTED).sum())
    sample_ok = sample_ok and s_rep == sample_nonamb and s_rej == int(sample_amb.sum())
    rep.add("random sample of pairs decoded", sample_ok,
            f"my sample of {PAIR_SAMPLE}: rule 2 repairs all {sample_nonamb} that are not ambiguous and rejects the "
            f"{int(sample_amb.sum())} ambiguous ones")
    p_amb = n_amb / n_patterns
    mean, sd = PAIR_SAMPLE * (1 - p_amb), math.sqrt(PAIR_SAMPLE * p_amb * (1 - p_amb))
    their_sample = int(pc["sample"])
    mine_p = {"errors": "two, values in A", "patterns": str(n_patterns), "ambiguous": str(n_amb),
              "share_ambiguous": f"{p_amb:.4e}", "expected_for_uniform_syndromes": f"{expected_random:.4e}",
              "expected_given_s0": f"{expected_s0:.4e}", "values_of_s0": str(n_s0), "ambiguous_rejected": str(amb_rej),
              "sample_repaired": str(their_sample)}
    p_diff = [f"{k} csv {pc.get(k)!r} mine {v!r}" for k, v in mine_p.items() if pc.get(k) != v]
    pairs_ok = not p_diff and abs(their_sample - mean) <= 4 * sd
    rep.add("pairs.csv", pairs_ok,
            f"patterns, ambiguous, share, both baselines (C(254, 2) x 50^2 / q^3 = {expected_random:.4e} and "
            f"C(254, 2) sum m_v^2 / (q^2 sum m_v) = {expected_s0:.4e}), values of s0 and ambiguous rejected equal to "
            f"mine; its "
            f"sample of {PAIR_SAMPLE} holds {their_sample} pairs that are not ambiguous, all repaired (their own draw; "
            f"binomially {mean:.0f} +- {sd:.0f} expected, z = {(their_sample - mean) / sd:+.2f})" if pairs_ok else
            "; ".join(p_diff) + f"; sample {their_sample} against {mean:.0f} +- {sd:.0f}")
    log_pairs = [ln for ln in log_lines if "two, values in A" in ln]
    log_zp = [ln for ln in log_lines if "zero-syndrome patterns" in ln]
    lp_ok = bool(log_pairs) and log_pairs[0].split("two, values in A")[1].split() == \
        [v for k, v in pc.items() if k != "errors"] and \
        bool(log_zp) and log_zp[0].rstrip().endswith(f": {len(zp_rows)}")
    rep.add("log pairs", lp_ok, "the pairs line and the count of zero-syndrome patterns in the log equal pairs.csv "
                                "and my enumeration")

    # ------------------------------------------------ 5. five coordinates
    log("enumerating the sets of five coordinates")
    n5_sets, n5_sub, min_arc, five = five_coordinates()
    span_A = int((DLOG[A_VALUES] % half).max() - (DLOG[A_VALUES] % half).min())
    fp = read_csv(os.path.join(run_dir, "five_patterns.csv"))
    five_csv = [fp[0][c] for c in ("sets_with_coordinate_0", "ratios_powers_of_2", "values_in_A",
                                   "smallest_exponent_arc", "exponent_span_of_A")] if fp else []
    mine5 = [str(n5_sets), str(n5_sub), str(len(five)), str(min_arc), str(span_A)]
    rep.add("five_patterns.csv", five_csv == mine5 and n5_sets == math.comb(N - 1, 4),
            f"{n5_sets} sets (C(255, 4)); {n5_sub} with every ratio u_m / u_0 a power of 2, smallest arc of their "
            f"exponents mod {half} {min_arc} against the span {span_A} of A; trying every factor in A directly: "
            f"{len(five)} patterns of five values of A; the csv gives {five_csv}")
    l5 = [ln for ln in log_lines if "five coordinates with coordinate 0" in ln]
    l5_ok = bool(l5) and re.sub(r"^\[[^\]]*\]\s*", "", l5[0]) == \
        f"five coordinates with coordinate 0: {n5_sets}; ratios in the subgroup of 2: {n5_sub}; values in A: " \
        f"{len(five)}; smallest arc of exponents {min_arc} against {span_A}"
    rep.add("log five coordinates", l5_ok, "the five-coordinate line of the log equals my enumeration")
    text = open(protocol_path).read()
    kb = text.split("## Known before the run", 1)[-1].split("## Checks", 1)[0]
    kb_frags = [f"the ambiguous pairs ({sp(n_amb)})", f"(none with values in A, smallest arc {min_arc})",
                f"over all other pairs ({fe(expected_s0_all, 4)})"]
    kb_ok = all(f in kb for f in kb_frags) and len(five) == 0
    defs = text.split("## Definitions", 1)[-1].split("## Predictions", 1)[0]
    conv = ["one error if s0 is an allowed nonzero value",
            "For rule 2 the allowed value pairs of a pair of coordinates are the pairs that are not ambiguous, taken as "
            "their average over all pairs of coordinates, in total and by sum"]
    rep.add("Definitions: conventions of the expected numbers", all(c in defs for c in conv),
            "the Definitions state the two conventions my expected numbers use: a nonzero allowed value for one error "
            "given s0, and rule 2's pairs averaged over all pairs of coordinates, in total and by s0"
            if all(c in defs for c in conv) else "not found: " + " | ".join(c for c in conv if c not in defs))
    rep.add("known before the run (earlier runs)", kb_ok,
            "my values give the protocol's statements: " + "; ".join(kb_frags) if kb_ok else
            "not found as computed: " + " | ".join(f for f in kb_frags if f not in kb))

    # expected accepted wrong outputs (Definitions): an output at risk with k wrong coefficients can share its
    # syndromes with a correction at c coordinates only if k + c > R, and at k + c = R + 1 only with one at other
    # coordinates (N - k coordinates, C(N - k, 2) pairs). Uniform: matching corrections x allowed values / q^R;
    # given s0: matching corrections whose s0 equals the output's / q^(R - 1)
    n_aa = int(IN_AA[1:].sum())
    aa_vals = np.flatnonzero(IN_AA[1:]) + 1
    conv_aa = np.bincount((aa_vals[:, None] + aa_vals[None, :]).ravel() % Q, minlength=Q).astype(float)
    s0_all = records["s0"].astype(np.int64)
    exp_w_u, exp_w_s = np.zeros((7, len(CLASSES))), np.zeros((7, len(CLASSES)))
    exp_t_u, exp_t_s = np.zeros((7, len(TAUS))), np.zeros((7, len(TAUS)))
    for r in range(7):
        idx = np.flatnonzero(risk[r])
        k = weight[idx].astype(float)
        s0r = s0_all[idx]
        Rr = 3 if r <= 2 else 4
        qR, qR1 = float(Q) ** Rr, float(Q) ** (Rr - 1)
        P1 = np.where(k + 1 > Rr, np.where(k + 1 == Rr + 1, N - k, N), 0.0)
        cu = P1 * (n_aa if r == 1 else Q - 1) / qR
        cs = P1 * ((IN_AA[s0r] if r == 1 else True) & (s0r != 0)) / qR1       # one error: a nonzero allowed value
        if r in (2, 4, 5, 6):
            m = np.where(k + 2 == Rr + 1, N - k, N)
            P2 = np.where(k + 2 > Rr, m * (m - 1) / 2, 0.0)
            if r == 2:          # pairs with values in A that are not ambiguous, per pair of coordinates
                v2, M = n_unique / NPOS, unique_by_s0[s0r] / NPOS
            elif r == 4:
                v2, M = float(Q - 1) ** 2, np.where(s0r == 0, Q - 1, Q - 2).astype(float)
            elif r == 5:
                v2, M = float(A_VALUES.size) ** 2, m_v[s0r]
            else:
                v2, M = float(n_aa) ** 2, conv_aa[s0r]
            cu = cu + P2 * v2 / qR
            cs = cs + P2 * M / qR1
        exp_w_u[r] = np.bincount(cls[idx], weights=cu, minlength=len(CLASSES))
        exp_w_s[r] = np.bincount(cls[idx], weights=cs, minlength=len(CLASSES))
        exp_t_u[r] = np.bincount(ti[idx], weights=cu, minlength=len(TAUS))
        exp_t_s[r] = np.bincount(ti[idx], weights=cs, minlength=len(TAUS))
    exp_w = {(r, c): exp_w_u[r, c] for r in range(7) for c in range(len(CLASSES))}
    exp_ws = {(r, c): exp_w_s[r, c] for r in range(7) for c in range(len(CLASSES))}
    for (r, c), row in bw.items():
        row["expected_for_uniform_syndromes"] = f"{exp_w_u[r, c]:.3g}" if risk_w[r, c] else ""
        row["expected_given_s0"] = f"{exp_w_s[r, c]:.3g}" if risk_w[r, c] else ""
    for (r, t), row in bt.items():
        row["expected_for_uniform_syndromes"] = f"{exp_t_u[r, t]:.3g}" if risk_t[r, t] else ""
        row["expected_given_s0"] = f"{exp_t_s[r, t]:.3g}" if risk_t[r, t] else ""
    keys_w, keys_t = ("rule", "wrong_coefficients") + EXP_COLS, ("rule", "tau") + EXP_COLS
    compare("by_weight expected numbers", csv_w, [{k: m[k] for k in keys_w} for m in bw_rows],
            "both expected numbers over the outputs at risk of every rule and class: matching corrections "
            "(singles at N or N - k coordinates, pairs at C(N, 2) or C(N - k, 2)) x allowed values / q^R, and given "
            "the recorded s0 / q^(R - 1) (rule 2: pairs with values in A that are not ambiguous, by their s0, from my "
            "enumeration)", skip=tuple(c for c in csv_w[0] if c not in keys_w))
    compare("by_time expected numbers", csv_t, [{k: m[k] for k in keys_t} for m in bt_rows],
            "both expected numbers over the outputs at risk of every rule and time",
            skip=tuple(c for c in csv_t[0] if c not in keys_t))

    # at_risk.csv: pooled over the outputs at risk of each rule
    ar_rows = []
    exp_u = exp_w_u.sum(axis=1)
    exp_s = exp_w_s.sum(axis=1)
    for r in range(7):
        nr_ = int(risk[r].sum())
        k_in = int((accepted[r] & risk[r]).sum())
        lo, hi = clopper_pearson(k_in, nr_)
        ar_rows.append({"rule": RULES[r], "outputs_at_risk": str(nr_), "accepted_wrong": str(int(accepted[r].sum())),
                        "accepted_outside_risk": str(int(acc_out[r])), "accepted_lo": f"{lo:.2e}",
                        "accepted_hi": f"{hi:.2e}", "expected_for_uniform_syndromes": f"{exp_u[r]:.3g}",
                        "chance_of_one_or_more_uniform": f"{-math.expm1(-exp_u[r]):.3g}",
                        "expected_given_s0": f"{exp_s[r]:.3g}",
                        "chance_of_one_or_more_given_s0": f"{-math.expm1(-exp_s[r]):.3g}"})
    csv_a = read_csv(os.path.join(run_dir, "at_risk.csv"))
    compare("at_risk.csv recounted", csv_a, ar_rows,
            "7 rows: my outputs at risk (" + ", ".join(m["outputs_at_risk"] for m in ar_rows) + "), accepted wrong "
            "inside and outside them, my Clopper-Pearson limits, both expected numbers and chances 1 - exp(-expected)")
    z2 = [(int(counts_w[2, c, SILENT] + counts_w[2, c, WRONG]) - exp_w_s[2, c]) / math.sqrt(exp_w_s[2, c])
          for c in (2, 3, 4, 5)]
    rep.add("rule 2 against the baseline given s0", all(abs(z) <= 3 for z in z2),
            "observed minus expected given s0, in standard deviations of a Poisson count, at 2, 3, 4-9 and 10+ wrong "
            "coefficients: " + ", ".join(f"{z:+.2f}" for z in z2))

    log_t = log_sections(log_lines, ("by_weight", "by_time", "gain", "at_risk"))

    def as_log(rows, cols):
        return [[m[c] for c in cols if m.get(c, "") != ""] for m in rows]
    lw_ok = log_t["by_weight"] == as_log(bw_rows, list(csv_w[0].keys()))
    lt_ok = log_t["by_time"] == as_log(bt_rows, list(csv_t[0].keys()))
    lg_ok = log_t["gain"] == as_log(gn_rows, list(csv_g[0].keys()))
    la_ok = log_t["at_risk"] == as_log(ar_rows, list(csv_a[0].keys()))
    rep.add("log tables", lw_ok and lt_ok and lg_ok and la_ok,
            f"by_weight ({len(log_t['by_weight'])} rows), by_time ({len(log_t['by_time'])}), at_risk "
            f"({len(log_t['at_risk'])}) and gain ({len(log_t['gain'])}) of the log equal to my recount"
            if lw_ok and lt_ok and lg_ok and la_ok else
            f"by_weight equal: {lw_ok}, by_time equal: {lt_ok}, at_risk equal: {la_ok}, gain equal: {lg_ok}")

    # ------------------------------------------------ 6. gates
    n1 = int(class_n[1])
    n2 = int(class_n[2])
    G = {}
    G[GATES[0]] = bool(g1w and g1t)
    G[GATES[1]] = bool(
        all(counts_w[r, :, FALSE_ALARM].sum() == 0 and counts_w[r, 1, SILENT] == 0 for r in range(7)) and
        all(counts_w[r, 1, REPAIRED] == n1 for r in (0, 2, 3, 4, 5, 6)) and
        counts_w[1, 1, REPAIRED] + counts_w[1, 1, REJECTED] == n1 and ok_single)
    G[GATES[2]] = bool(amb_rej == n_amb and sample_ok)
    G[GATES[3]] = bool(
        counts_w[4, 2, REPAIRED] == n2 and all(counts_w[r, 2, SILENT] + counts_w[r, 2, WRONG] == 0 for r in (5, 6))
        and counts_w[5, 2, REPAIRED] + counts_w[5, 2, REJECTED] == n2 and okV)
    G[GATES[4]] = bool(len(five) == 0 and min_arc > span_A and
                       counts_w[5, 3, SILENT] + counts_w[5, 3, WRONG] == 0 and np.all(oTA[5] != WRONG))
    G[GATES[5]] = bool(np.all(acc_out == 0) and o_ok and okA and np.all(oTA[5] != WRONG))
    log_g = {}
    for ln in log_lines:
        m = re.search(r"\] (G\d_\w+): (PASS|FAIL)\s*$", ln)
        if m:
            log_g[m.group(1)] = m.group(2) == "PASS"
    for g, v in G.items():
        rep.add(f"gate {g}", v and cfg["gates"].get(g) is True and log_g.get(g) is True,
                f"mine {'PASS' if v else 'FAIL'}, config.json {cfg['gates'].get(g)}, log "
                f"{'PASS' if log_g.get(g) else log_g.get(g, 'missing')}")
    extra = (set(cfg["gates"]) | set(log_g)) ^ set(G)
    rep.add("gates listed", not extra, f"config.json and the log list exactly the gates I evaluate ({len(G)})"
            if not extra else f"gates I do not evaluate or that are missing: {sorted(extra)}")

    # ------------------------------------------------ 7. the Record
    record = text.split("## Record", 1)[1] if "## Record" in text else ""

    def norm(s):
        return re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", s)
    rtext = norm(record)
    covered_chars = np.zeros(len(rtext), bool)
    tot_w = counts_w.sum(axis=1)                                  # per rule, per outcome, all classes
    tot_t = counts_t.sum(axis=1)
    nwrong = int(wrong.sum())
    times = [ln[1:20] for ln in log_lines if ln.startswith("[")]
    t_first = times[0][11:16] if times else "?"
    t_last = times[-1][11:16] if times else "?"
    all_gates = all(G.values())
    files_ok = all(os.path.exists(os.path.join(run_dir, f)) for f in
                   ("by_weight.csv", "by_time.csv", "at_risk.csv", "gain.csv", "pairs.csv", "five_patterns.csv",
                    "zero_patterns.csv"))
    done = [(i, int(m.group(1))) for i, ln in enumerate(log_lines) for m in [re.search(r"instances done: (\d+) of", ln)]
            if m]
    res_i = next((i for i, ln in enumerate(log_lines) if ln.rstrip().endswith(" resumed")), None)
    k_stop = max([k for i, k in done if res_i is None or i < res_i] or [0])
    eu, es = exp_u, exp_s
    dev2 = max(abs(int(counts_w[2, c, SILENT] + counts_w[2, c, WRONG]) - exp_w_s[2, c]) / exp_w_s[2, c]
               for c in (2, 3, 4, 5))                  # largest relative deviation of rule 2 from the baseline given s0
    t_resume = log_lines[res_i][1:20][11:16] if res_i is not None else "?"
    resumed_ok = res_i is not None and max([k for i, k in done if i > res_i] or [0]) == INSTANCES
    nr = [int(risk[r].sum()) for r in range(7)]
    acc_tot = [int(accepted[r].sum()) for r in range(7)]
    _, hi5 = clopper_pearson(acc_tot[5], nr[5])
    rec_wr2 = (weight == 2) & (outs[:, 2] == WRONG)
    a22 = int(counts_w[2, 2, SILENT] + counts_w[2, 2, WRONG])
    corr_t5 = [int(counts_t[5, t, REPAIRED] + counts_t[5, t, WRONG]) for t in range(len(TAUS))]
    his5 = [fe(clopper_pearson(0, n)[1], 2) if n else "" for n in corr_t5]
    sp2 = lambda r: int(counts_w[r, 2, REPAIRED])
    a2 = [int(counts_w[2, c, SILENT] + counts_w[2, c, WRONG]) for c in (3, 4, 5)]
    late = float(wrong_t[3:].sum() / nwrong)
    T = {tv: t for t, tv in enumerate(TAUS)}

    def shr(r, tv):
        m = bt[(r, T[tv])]
        return f"{m['repaired_share']} ({m['share_lo']} to {m['share_hi']})"

    def gai(r, tv):
        m = gn[(r, T[tv])]
        return f"{m['gain_in_repaired_share']} ({m['lo']} to {m['hi']})"

    def cw(r, tv):
        m = bt[(r, T[tv])]
        return int(m["wrong_repair"]), int(m["corrected"])
    n3_25 = int(((ti == 0) & (weight >= 3)).sum())

    def wac_frag(r, with_late):
        k, n = cw(r, 100)
        s = f"rule {r}, {k} of {sp(n)} at 100 t0 ({fe(k / n, 2)})"
        if with_late == "of the":
            s += f" and all of the {cw(r, 160)[1]} and {cw(r, 250)[1]} corrected at 160 and 250 t0"
        elif with_late:
            s += f" and all {cw(r, 160)[1]} and {cw(r, 250)[1]} at 160 and 250 t0"
        return s
    claims = {
        "run": [
            ([f"Formal run `{run}` ({t_first} to {t_last} JST; stopped with the machine after {k_stop} instances and "
              f"resumed at {t_resume} from the files of the finished instances, as the log shows)"]
             if res_i is not None else [f"Formal run `{run}` ({t_first} to {t_last} JST)"],
             os.path.exists(log_path) and (res_i is None or resumed_ok)),
            (["tables `by_weight.csv`, `by_time.csv`, `at_risk.csv`, `gain.csv`, `pairs.csv`, `five_patterns.csv` and "
              f"`zero_patterns.csv` in `results/E27/{run}/`, log `logs/E27/E27_{run}.log`"], files_ok),
            ([f"G1 to G{len(G)} PASS"], all_gates)],
        "G1": [
            ([f"rule 0 gives the counts of rule `all` of E21.1 run `{e21_run}` by weight and by time exactly: of "
              f"{sp(nwrong)} wrong outputs {sp(tot_w[0, REPAIRED])} repaired, {sp(tot_w[0, REJECTED])} rejected, "
              f"{sp(tot_w[0, WRONG])} repaired wrongly, none silent"], G[GATES[0]] and tot_w[0, SILENT] == 0)],
        "G2 and G4": [
            (["no false alarm and no silent output with one wrong coefficient"],
             all(counts_w[r, :, FALSE_ALARM].sum() == 0 and counts_w[r, 1, SILENT] == 0 for r in range(7))),
            ([f"every rule other than rule 1 repairs all {sp(n1)} outputs with one wrong coefficient, and rule 1 "
              f"repairs {sp(counts_w[1, 1, REPAIRED])} and rejects the {sp(counts_w[1, 1, REJECTED])} whose value lies "
              f"outside A and A + A, which one or two events of one level cannot give"],
             G[GATES[1]] and ok_r1),
            ([f"Rule 4 repairs all {sp(n2)} outputs with two wrong coefficients, rule 5 {sp(sp2(5))} of them "
              f"({pct(sp2(5) / n2)}) and rule 6 {sp(sp2(6))} ({pct(sp2(6) / n2)}), rejecting the rest"],
             G[GATES[3]] and all(counts_w[r, 2, REJECTED] == n2 - sp2(r) for r in (5, 6)))],
        "G3": [
            ([f"of the {sp(n_patterns)} pairs of coordinates with values in A, {sp(n_amb)} ({fe(p_amb, 4)}) are "
              f"ambiguous for rule 2, against {fe(expected_random, 4)} if the three syndromes were uniform and "
              f"{fe(expected_s0, 4)} if s1 and s2 were uniform given s0 ({n_s0} values): the excess over the second "
              f"baseline is a factor ", Num(p_amb / expected_s0)], True),
            ([f"Rule 2 rejects every ambiguous pair and repairs all {sp(their_sample)} pairs of the random sample of "
              f"{sp(PAIR_SAMPLE)} that are not ambiguous"], amb_rej == n_amb and pairs_ok and sample_ok),
            (["four values of A with zero syndromes and coordinate 0 fixed"],
             all(IN_A[np.array(r[3:])].all() for r in zp_rows)),
            ([f"are {len(zp_rows)} patterns on {zp_sets} sets of coordinates"], zp_rows == csv_zp)],
        "G5": [
            ([f"of the {sp(n5_sets)} sets of five coordinates containing coordinate 0, {sp(n5_sub)} have every ratio "
              f"of the kernel a power of 2, and none admits five values of A: the smallest arc of the exponents is "
              f"{min_arc}, against the span {span_A} of A"], len(five) == 0),
            (["Rule 5 therefore never accepts wrongly an output of three wrong coefficients whose values lie in A, "
              "and it decides one and two exactly"], G[GATES[4]] and G[GATES[1]] and G[GATES[3]])],
        "G6": [
            (["no rule accepts wrongly an output outside its outputs at risk"], G[GATES[5]])],
        "accepted wrong": [
            (["(`at_risk.csv`), against the numbers expected for uniform syndromes and given s0:"], True)] + [
            ([f"| {r} | {sp(nr[r])} | {acc_tot[r]} | ", Num(eu[r]), " | ", Num(es[r]), " |"], G[GATES[5]])
            for r in range(7)] + [
            ([f"Rule 5 accepts none, 95 % upper limit {fe(hi5, 2)} per output at risk; one or more would have "
              "appeared with a chance of ", Num(-100 * math.expm1(-eu[5])), " % for uniform syndromes and ",
              Num(-100 * math.expm1(-es[5])), " % given s0, so the run bounds the rate of rule 5 at about ",
              Num(hi5 / (es[5] / nr[5])), " times the rate given s0 and no closer; the baseline given s0 is itself "
              "good to some ", Num(100 * dev2, rel=0.1), " %, as the counts of rule 2 below show"],
             acc_tot[5] == 0 and all(abs(z) <= 3 for z in z2)),
            ([f"Rule 2 exceeds the uniform count where few coefficients are wrong, and the baseline given s0 accounts "
              "for it to within about ", Num(100 * dev2, rel=0.1), f" % (`by_weight.csv`): {a22} of the {sp(risk_w[2, 2])} outputs at risk with two wrong coefficients "
              "against ", Num(exp_w[(2, 2)]), " uniform and ", Num(exp_ws[(2, 2)]), f" given s0, {a2[0]} against ",
              Num(exp_w[(2, 3)]), " and ", Num(exp_ws[(2, 3)]), f" at three, {a2[1]} against ", Num(exp_w[(2, 4)]),
              " and ", Num(exp_ws[(2, 4)]), f" at four to nine, {a2[2]} against ", Num(exp_w[(2, 5)]), " and ",
              Num(exp_ws[(2, 5)]), " at ten or more"],
             a22 > exp_w[(2, 2)] and a2[0] > exp_w[(2, 3)] and a2[1] > exp_w[(2, 4)] and all(abs(z) <= 3 for z in z2)),
            ([f"The {int(rec_wr2.sum())} have two values not both in A while another pair with values in A gives the "
              "same three syndromes; rule 4 repairs them and rule 5 rejects them"],
             ok_w2 and r2_ok and np.all(outs[rec_wr2, 5] == REJECTED) and int(rec_wr2.sum()) == a22)],
        "table": [([f"The rules on all {sp(nwrong)} wrong outputs"], True)] + [
            ([f"| {r}, {RULES[r]} | {sp(tot_w[r, REPAIRED])} | {pct(tot_w[r, REPAIRED] / nwrong)} | "
              f"{int(tot_w[r, SILENT] + tot_w[r, WRONG])} |"], True) for r in range(7)] + [
            ([f"Rule 5 repairs {rep_gap} more outputs than rule 2, the pairs with values in A that rule 2 rejects as "
              "ambiguous"], ok722),
            (["These shares are pooled over the six times; ", Num(100 * late),
              " % of the wrong outputs lie at 100 t0 and later, where almost none can be repaired"],
             max(float(m["repaired_share"]) for m in bt_rows if int(m["tau"]) >= 100) < 0.03)],
        "by time": [
            ([f"rule 0 repairs {shr(0, 25)} of the wrong outputs at 25 t0, {shr(0, 40)} at 40, {shr(0, 63)} at 63 "
              f"and {bt[(0, T[100])]['repaired_share']} at 100"], True),
            ([f"rule 5 gains {gai(5, 25)}, {gai(5, 40)}, {gai(5, 63)} and {gai(5, 100)} at these times, none at 160 "
              "and 250 t0"], all(float(gn[(5, T[tv])]["gain_in_repaired_share"]) == 0 for tv in (160, 250))),
            ([f"At 25 t0 only rule 2 has outputs at risk, {risk_t[2, 0]}, and accepts none; at 40 t0 the outputs at "
              f"risk are {sp(risk_t[0, 1])} for rules 0, 1, 4 and 6, {sp(risk_t[2, 1])} for rule 2, {sp(risk_t[3, 1])} "
              f"for rule 3 and {sp(risk_t[5, 1])} for rule 5"],
             all(risk_t[r, 0] == 0 for r in (0, 1, 3, 4, 5, 6)) and risk_t[2, 0] > 0 and
             counts_t[2, 0, SILENT] + counts_t[2, 0, WRONG] == 0 and
             len({int(risk_t[r, 1]) for r in (0, 1, 4, 6)}) == 1)],
        "wrong among corrected": [
            ([wac_frag(0, "of the")], all(cw(0, tv)[0] == cw(0, tv)[1] for tv in (160, 250))),
            ([wac_frag(2, True)], all(cw(2, tv)[0] == cw(2, tv)[1] for tv in (160, 250))),
            ([wac_frag(4, False)], True),
            ([f"rule 5, none: at 25 t0 it has no output at risk, at 40, 63 and 100 t0 the upper limits are {his5[1]}, "
              f"{his5[2]} and {his5[3]}, and at 160 and 250 t0 it corrects nothing"],
             tot_t[5, WRONG] == 0 and risk_t[5, 0] == 0 and corr_t5[4] == corr_t5[5] == 0 and all(corr_t5[1:4]))],
    }
    for label, frags in claims.items():
        missing = []
        for parts, cond in frags:
            shown = "".join(p if isinstance(p, str) else f"{p.x:.4g}" for p in parts)
            parts = [norm(p) if isinstance(p, str) else p for p in parts]
            where = match_fragment(parts, rtext)
            if where is None or not cond:
                missing.append(shown if where is None else f"(not supported by my values) {shown}")
                continue
            covered_chars[where[0]:where[1]] = True
        rep.add(f"Record {label}", not missing,
                f"{len(frags)} statements traced" if not missing else "not found as computed: " + " | ".join(missing))
    rx_num = r"(?<![\w.])-?\d+(?:\.\d+)?(?:e-?\d+)?"
    untraced = [m.group(0) for m in re.finditer(rx_num, rtext) if not covered_chars[m.start():m.end()].all()]
    rep.add("Record: every number traced", not untraced,
            f"{len(re.findall(rx_num, rtext))} numbers, all inside traced statements (rule 1: fewest events in a "
            f"rejected coefficient {min_ev}; at 25 t0 {n3_25} wrong outputs with three or more wrong coefficients)"
            if not untraced else f"untraced: {untraced}")

    # the Record's line on R3 and R4 names this check and its output and states its verdict: it holds only if
    # every other item passes
    me = os.path.relpath(os.path.abspath(__file__)).replace(os.sep, "/")
    r34 = norm("**R3** and **R4** (`experiments/E27/independent/e27_check.py`, written from this protocol alone, "
               f"without the code of the experiment; `{DEFAULT_OUT}`): PASS on this run. The check decodes with its own "
               "decoders, rebuilds transforms from the crossbar model and compares them with the records, recounts every "
               "table, counts the ambiguous pairs and the five-coordinate sets by other routes, and traces every number "
               "of this Record")
    others_ok = all(ok for _, ok, _ in rep.items)
    rep.add("Record R3 and R4", r34 in rtext and others_ok and me == "experiments/E27/independent/e27_check.py",
            "the line names this check and its output and says PASS, which every other item supports"
            if r34 in rtext and others_ok else
            ("the line is not found as I state it" if r34 not in rtext else
             "the line says PASS but other items of this check fail") + f" (this check: {me})")

    # ------------------------------------------------ output
    ok_all = all(ok for _, ok, _ in rep.items)
    lines = [f"E27 independent check of run {run} (full instances: {args.full_instances}, all transforms with "
             f"{args.rebuild_weights} wrong coefficients, sample per instance and time: {args.sample_per_block}, seed "
             f"{args.seed}; {time.time() - t_start:.0f} s)"]
    lines += [f"{'ok  ' if ok else 'FAIL'} {name}: {detail}" for name, ok, detail in rep.items]
    lines.append(f"R3 independent check: {'PASS' if ok_all else 'FAIL'}")
    with open(out_path, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(lines[-1])
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
