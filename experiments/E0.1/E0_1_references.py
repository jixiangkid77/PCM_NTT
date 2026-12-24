"""E0.1: references r = 0, 1, 2 for the transforms of the lattice standards, forward and inverse.

E0 has the reference r = 0 only. Here each transform gets its weights, the constant on the
reference side and the map from the ratio s1/s0 to the coordinate, for the forward transform and
for its inverse. The matrix form is tied to the algorithm of the standard and to the product of
its ring; the decision is tried on every single error and every pair of errors, and on outputs
of the algorithms; the patterns of three and four errors that three references cannot handle
are counted exactly.

Usage:  python experiments/E0.1/E0_1_references.py
"""
import sys
from math import comb
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E0_1_config as C  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity, ntt_matrix  # noqa: E402

ML_KEM, ML_DSA = 3329, 8380417


def reverse(i, bits):
    return int(f"{i:0{bits}b}"[::-1], 2)


def inverse(a, q):
    """a^(q - 2) mod q, elementwise (q below 2^31)."""
    a, r, e = np.asarray(a, dtype=np.int64) % q, None, q - 2
    r = np.ones_like(a)
    while e:
        if e & 1:
            r = r * a % q
        a, e = a * a % q, e >> 1
    return r


# ------------------------------------------------------------------ transforms
class Check:
    """A matrix M (n x n, mod q) and three references c_r with c_r M = const e_position.

    The syndromes of an error e at the outputs of M are s_r = sum_i c_r[i] e_i; one error at i
    gives s1/s0 = c_1[i]/c_0[i] (the locator) and the value s0/c_0[i].
    """

    def __init__(self, name, q, M, c, outputs, inputs, side, natural=None):
        self.name, self.q, self.M, self.n = name, q, M, len(M)
        self.side = side                      # (position, constant) of each reference, from the construction
        self.natural = natural                # forward: h, w and the address of k, for the recurrence of Horner
        self.c = np.array(c, dtype=object)
        self.outputs, self.inputs = list(outputs), list(inputs)    # positions in the vectors of the standard
        c64 = self.c.astype(np.int64)
        self.z = c64[1] * inverse(c64[0], q) % q


def transforms():
    """Forward transforms: name, q, points g_i in output order, input positions, output positions, h, w.

    g_i = h w^k(i): cyclic h = 1, negacyclic h = psi with psi^2 = w; ML-KEM evaluates the even and
    the odd coefficients at 17^(2 br7(i) + 1) (output 2i + half), ML-DSA at 1753^(2 br8(i) + 1).
    """
    q = 7681
    w, psi = find_nth_root_of_unity(256, q), find_nth_root_of_unity(512, q)
    out = [("cyclic", q, [pow(w, i, q) for i in range(256)], range(256), range(256), 1, w),
           ("negacyclic", q, [pow(psi, 2 * i + 1, q) for i in range(256)], range(256), range(256), psi, w)]
    for half in (0, 1):
        out.append((f"ML-KEM, {'odd' if half else 'even'} half", ML_KEM,
                    [pow(17, 2 * reverse(i, 7) + 1, ML_KEM) for i in range(128)],
                    range(half, 256, 2), range(half, 256, 2), 17, 289))
    out.append(("ML-DSA", ML_DSA, [pow(1753, 2 * reverse(i, 8) + 1, ML_DSA) for i in range(256)],
                range(256), range(256), 1753, 1753 ** 2 % ML_DSA))
    return out


def checks():
    """For each transform the forward check and the check of its inverse.

    Forward: W[i, j] = g_i^j, c_r[i] = g_i^(-r), c_r W = n e_r (sum_i g_i^(j - r) = n for j = r).
    Inverse: W^-1[j, i] = n^-1 g_i^(-j); the reference r is row i_r of W, the output with
    g_(i_r) = h w^r, so c_r W^-1 = e_(i_r): the reference side is that input of the inverse.
    """
    forward, backward = [], []
    for name, q, g, inputs, outputs, h, w in transforms():
        n = len(g)
        W = np.array([[pow(p, j, q) for j in range(n)] for p in g], dtype=object)
        address = [g.index(h * pow(w, k, q) % q) for k in range(n)]
        forward.append(Check(name, q, W, [[pow(p, -r, q) for p in g] for r in range(C.REFERENCES)], outputs, inputs,
                             [(r, n) for r in range(C.REFERENCES)], (h, w, address)))
        ninv = pow(n, -1, q)
        V = np.array([[ninv * pow(p, -j, q) % q for p in g] for j in range(n)], dtype=object)
        backward.append(Check(f"{name}, inverse", q, V, [list(W[address[r]]) for r in range(C.REFERENCES)],
                              inputs, outputs, [(address[r], 1) for r in range(C.REFERENCES)]))
    return forward, backward


# ------------------------------------------------------------------ algorithms of the standards
def fips203_ntt(f):
    """Algorithm 9 of FIPS 203."""
    f, i, size = [int(v) for v in f], 1, 128
    while size >= 2:
        for start in range(0, 256, 2 * size):
            zeta = pow(17, reverse(i, 7), ML_KEM)
            i += 1
            for j in range(start, start + size):
                t = zeta * f[j + size] % ML_KEM
                f[j + size], f[j] = (f[j] - t) % ML_KEM, (f[j] + t) % ML_KEM
        size //= 2
    return f


def fips203_intt(f):
    """Algorithm 10 of FIPS 203."""
    f, i, size = [int(v) for v in f], 127, 2
    while size <= 128:
        for start in range(0, 256, 2 * size):
            zeta = pow(17, reverse(i, 7), ML_KEM)
            i -= 1
            for j in range(start, start + size):
                t = f[j]
                f[j], f[j + size] = (t + f[j + size]) % ML_KEM, zeta * (f[j + size] - t) % ML_KEM
        size *= 2
    return [v * 3303 % ML_KEM for v in f]


def fips204_ntt(w):
    """Algorithm 41 of FIPS 204."""
    w, m, size = [int(v) for v in w], 0, 128
    while size >= 1:
        for start in range(0, 256, 2 * size):
            m += 1
            z = pow(1753, reverse(m, 8), ML_DSA)
            for j in range(start, start + size):
                t = z * w[j + size] % ML_DSA
                w[j + size], w[j] = (w[j] - t) % ML_DSA, (w[j] + t) % ML_DSA
        size //= 2
    return w


def fips204_intt(w):
    """Algorithm 42 of FIPS 204."""
    w, m, size = [int(v) for v in w], 256, 1
    while size < 256:
        for start in range(0, 256, 2 * size):
            m -= 1
            z = -pow(1753, reverse(m, 8), ML_DSA)
            for j in range(start, start + size):
                t = w[j]
                w[j], w[j + size] = (t + w[j + size]) % ML_DSA, z * (t - w[j + size]) % ML_DSA
        size *= 2
    return [v * 8347681 % ML_DSA for v in w]


def e1_transform(name, x):
    """The transforms mod 7681 as the crossbar of E1 computes them: cyclic, or negacyclic by x_j psi^j."""
    q, w = 7681, find_nth_root_of_unity(256, 7681)
    x = np.asarray(x, dtype=np.int64)
    if name.startswith("negacyclic"):
        psi = find_nth_root_of_unity(512, q)
        x = x * np.array([pow(psi, j, q) for j in range(256)], dtype=np.int64) % q
    return (ntt_matrix(256, q, w) @ x % q).tolist()


def e1_inverse(name, y):
    q, w = 7681, find_nth_root_of_unity(256, 7681)
    x = ntt_matrix(256, q, pow(w, -1, q)) @ np.asarray(y, dtype=np.int64) % q * pow(256, -1, q) % q
    if name.startswith("negacyclic"):
        psi = find_nth_root_of_unity(512, q)
        x = x * np.array([pow(psi, -j, q) for j in range(256)], dtype=np.int64) % q
    return x.tolist()


def standard(T, v):
    """The algorithm of the standard (or of E1) applied to the full vector v of 256 entries; outputs of T."""
    inv = T.name.endswith("inverse")
    if T.name.startswith("ML-KEM"):
        full = fips203_intt(v) if inv else fips203_ntt(v)
    elif T.name.startswith("ML-DSA"):
        full = fips204_intt(v) if inv else fips204_ntt(v)
    else:
        full = e1_inverse(T.name, v) if inv else e1_transform(T.name, v)
    return [full[i] for i in T.outputs], full


def against_standard(T, rng):
    """Wrong outputs of the matrix form against the algorithm: every unit vector, then random inputs.

    For ML-KEM the other half of the output has to stay 0 for a unit vector of this half.
    """
    wrong, other = 0, [i for i in range(256) if i not in T.outputs]
    vectors = [np.eye(256, dtype=np.int64)[j] for j in T.inputs]
    vectors += [rng.integers(0, T.q, 256) for _ in range(C.RANDOM_INPUTS)]
    for k, x in enumerate(vectors):
        y = [int(v) % T.q for v in T.M @ x[T.inputs].astype(object)]
        ref, full = standard(T, x)
        wrong += sum(a != b for a, b in zip(y, ref))
        if k < len(T.inputs):
            wrong += sum(full[i] != 0 for i in other)
    return wrong


def ring_products(name, rng):
    """NTT(f g) against the product in the transform domain, f g taken mod X^256 - 1 or X^256 + 1."""
    q = {"ML-KEM": ML_KEM, "ML-DSA": ML_DSA}.get(name, 7681)
    sign = -1 if name == "cyclic" else 1                               # X^256 = 1 or -1
    ntt = {"ML-KEM": fips203_ntt, "ML-DSA": fips204_ntt}.get(name, lambda x: e1_transform(name, x))
    wrong = 0
    for _ in range(C.RING_PRODUCTS):
        f, g = rng.integers(0, q, 256), rng.integers(0, q, 256)
        full = np.convolve(f, g) % q
        h = (full[:256] - sign * np.concatenate([full[256:], [0]])) % q
        F, G, H = (np.array(ntt(v), dtype=np.int64) for v in (f, g, h))
        if name == "ML-KEM":                                          # base multiplication, Algorithms 11 and 12
            gamma = np.array([pow(17, 2 * reverse(i, 7) + 1, q) for i in range(128)], dtype=np.int64)
            a0, a1, b0, b1 = F[0::2], F[1::2], G[0::2], G[1::2]
            P = np.empty(256, dtype=np.int64)
            P[0::2], P[1::2] = (a0 * b0 + a1 * b1 % q * gamma) % q, (a0 * b1 + a1 * b0) % q
        else:
            P = F * G % q
        wrong += int((P != H).sum())
    return wrong


# ------------------------------------------------------------------ decision
def decide(T, s0, s1, s2):
    """Coordinate and value of a single error, coordinate -1 where the output is rejected."""
    q, z = T.q, T.z
    order = np.argsort(z)
    t = s1 * inverse(s0, q) % q
    k = np.minimum(np.searchsorted(z[order], t), T.n - 1)
    hit = (s0 != 0) & (z[order][k] == t) & (t * s0 % q * t % q == s2)
    where = np.where(hit, order[k], -1)
    c0 = T.c[0].astype(np.int64)
    return where, s0 * inverse(c0[np.maximum(where, 0)], q) % q


def errors(T, rng):
    """Every single error (all values, or for ML-DSA distinct random values and the alphabet), and
    every pair of outputs with every ordered pair of values of the alphabet."""
    q, c = T.q, T.c.astype(np.int64)
    A = alphabet(C.CELL_BITS, C.DAC_BITS, q)
    v = np.arange(1, q) if q < 1 << 14 else np.union1d(rng.choice(q - 1, C.SINGLE_VALUES, replace=False) + 1, A)
    singles = repaired = 0
    for i in range(T.n):
        where, value = decide(T, v * c[0, i] % q, v * c[1, i] % q, v * c[2, i] % q)
        singles += len(v)
        repaired += int(((where == i) & (value == v)).sum())
    i, j = np.triu_indices(T.n, 1)
    pairs = accepted = undetected = cancelled = 0
    for a in A:
        for b in A:
            s = [(a * c[r, i] + b * c[r, j]) % q for r in range(3)]
            zero = s[0] == 0
            pairs += len(i)
            cancelled += int(zero.sum())
            undetected += int((zero & (s[1] == 0) & (s[2] == 0)).sum())
            accepted += int((decide(T, *s)[0] >= 0).sum())
    return {"alphabet": len(A), "single_errors": singles, "values_per_output": len(v), "repaired": repaired,
            "pairs": pairs, "s0_equal_0": cancelled, "undetected": undetected, "taken_as_single": accepted}


def end_to_end(T, rng):
    """Outputs of the algorithm, the syndromes from outputs and inputs, then one error and one pair."""
    q, c, side = T.q, T.c.astype(np.int64), T.side
    for r in range(3):
        row = (T.c[r] @ T.M) % q
        assert [k for k in range(T.n) if row[k]] == [side[r][0]] and row[side[r][0]] == side[r][1]
    row = {"check": T.name, "inputs": C.RANDOM_INPUTS, "clean": 0, "single_repaired": 0, "pair_rejected": 0,
           "horner_equal": "", "horner_single_repaired": ""}
    if T.natural:
        row["horner_equal"] = row["horner_single_repaired"] = 0
        h, w, address = T.natural
        step = [pow(w, -r, q) for r in range(3)]
        locator = {pow(w, -k, q): k for k in range(T.n)}

        def horner(out, x):
            """Outputs read at address(k), k = n - 1 down to 0, with the multiplier w^-r: h^r s_r."""
            s = []
            for r in range(3):
                acc = 0
                for k in range(T.n - 1, -1, -1):
                    acc = (acc * step[r] + int(out[address[k]])) % q
                s.append((acc - T.n * pow(h, r, q) * int(x[r])) % q)
            return s
    for _ in range(C.RANDOM_INPUTS):
        v = rng.integers(0, q, 256)
        y, _ = standard(T, v)
        x = v[T.inputs]
        y = np.array(y, dtype=np.int64)
        syn = lambda out: [int((c[r] @ out - side[r][1] * x[side[r][0]]) % q) for r in range(3)]  # noqa: E731
        row["clean"] += syn(y) == [0, 0, 0]
        p, a = int(rng.integers(T.n)), int(rng.integers(1, q))
        bad = y.copy()
        bad[p] = (bad[p] + a) % q
        if T.natural:
            hs, s = horner(bad, x), syn(bad)
            row["horner_equal"] += hs == [s[r] * pow(h, r, q) % q for r in range(3)] and horner(y, x) == [0, 0, 0]
            k = locator.get(hs[1] * pow(hs[0], -1, q) % q) if hs[0] else None
            row["horner_single_repaired"] += k is not None and address[k] == p and hs[0] == a and hs[0] * hs[2] % q == hs[1] ** 2 % q
        where, value = decide(T, *(np.array([s]) for s in syn(bad)))
        if where[0] >= 0:
            bad[where[0]] = (bad[where[0]] - value[0]) % q
        row["single_repaired"] += bool(where[0] == p and np.array_equal(bad, y))
        p1, p2 = rng.choice(T.n, 2, replace=False)
        bad = y.copy()
        bad[p1], bad[p2] = (bad[p1] + rng.integers(1, q)) % q, (bad[p2] + rng.integers(1, q)) % q
        row["pair_rejected"] += bool(decide(T, *(np.array([s]) for s in syn(bad)))[0][0] < 0)
    return row


def limits(q, n, w, h=1):
    """Patterns of three and four errors with values of the alphabet, at the outputs of a forward check.

    The syndromes of the points h w^k differ from those of w^k by a factor h^-r for each r, so the
    zero patterns depend on q, n and w only. A pattern of weight 4 with zero syndromes is a
    multiple of the null vector m_k = 1 / prod_(l != k) (z_k - z_l), z_k = w^-k. Its three values
    at all positions but one are a triple taken as one error at the fourth; all four in the
    alphabet: a silent pattern. Sets with position 0 are enumerated and the sum is scaled by n/4
    (a shift of the positions multiplies the null vector by a constant). For an inverse the value
    at coefficient j enters as e_j h^j (h > 1): the null vector is multiplied by h^-j.
    """
    A = alphabet(C.CELL_BITS, C.DAC_BITS, q)
    inA = np.zeros(q, dtype=bool)
    inA[A] = True
    quotient = np.zeros(q, dtype=bool)                               # rho with a rho in A for some a in A
    quotient[np.unique(A[:, None] * inverse(A, q)[None, :] % q)] = True
    z = inverse(np.array([pow(w, k, q) for k in range(n)], dtype=np.int64), q)
    if h != 1:
        z = inverse(z, q)                                            # the locators of an inverse are w^j
    scale = inverse(np.array([pow(h, k, q) for k in range(n)], dtype=np.int64), q)
    taken = silent = 0
    for b in range(1, n - 2):
        c, d = np.triu_indices(n - 1 - b, 1)
        pos = [np.zeros(len(c), dtype=np.int64), np.full(len(c), b), c + b + 1, d + b + 1]
        m = []
        for k in range(4):
            p = np.ones(len(c), dtype=np.int64)
            for o in range(4):
                if o != k:
                    p = p * ((z[pos[k]] - z[pos[o]]) % q) % q
            m.append(inverse(p, q) * scale[pos[k]] % q)
        for single in range(4):
            rest = [k for k in range(4) if k != single]
            rho = [m[k] * inverse(m[rest[0]], q) % q for k in rest[1:]]
            for s in np.nonzero(quotient[rho[0]] & quotient[rho[1]])[0]:
                ok = inA[A * rho[0][s] % q] & inA[A * rho[1][s] % q]
                taken += int(ok.sum())
                if single == 0:
                    silent += int((ok & inA[A * (m[0][s] * inverse(m[rest[0]][s], q) % q) % q]).sum())
    return {"positions": n, "alphabet": len(A), "triples": comb(n, 3) * len(A) ** 3,
            "taken_as_single": taken * n // 4, "quadruples": comb(n, 4) * len(A) ** 4, "silent": silent * n // 4,
            "share_for_any_values": f"{(n - 3) / (q - 1) ** 2:.4e}"}


def main():
    run_dir, log = report.start("E0.1", "three references for the transforms of the standards, forward and inverse")
    rng = np.random.default_rng(C.SEED)
    forward, backward = checks()
    collapse, orders, decision, ends = [], [], [], []
    for T in forward + backward:
        q, n, inv = T.q, T.n, T.name.endswith("inverse")
        for r in range(C.REFERENCES):
            row = (T.c[r] @ T.M) % q                                 # every input at once
            nz = [k for k in range(n) if row[k]]
            collapse.append({"check": T.name, "q": q, "points": n, "r": r, "nonzero_entries": len(nz),
                             "position": nz[0], "constant": int(row[nz[0]]), "input_used": T.inputs[nz[0]]})
        # weights of r = 1 and r = 2 in output order, and in natural order (outputs read at br(k))
        bits = n.bit_length() - 1
        natural = list(range(n)) if inv or not T.name.startswith("ML") else [reverse(k, bits) for k in range(n)]
        o = {"check": T.name}
        for r in (1, 2):
            cw = [int(v) for v in T.c[r]]
            o[f"ratios_r{r}_output_order"] = len({cw[i + 1] * pow(cw[i], -1, q) % q for i in range(n - 1)})
            cn = [cw[i] for i in natural]
            o[f"ratios_r{r}_natural_order"] = len({cn[k + 1] * pow(cn[k], -1, q) % q for k in range(n - 1)})
        o.update({"all_outputs_read_once": sorted(natural) == list(range(n)), "distinct_locators": len(set(T.z.tolist())),
                  "wrong_against_the_algorithm": against_standard(T, rng)})
        orders.append(o)
        decision.append({"check": T.name, **errors(T, rng)})
        ends.append(end_to_end(T, rng))
        log.info(f"{T.name} done")
    ring = [{"transform": name, "products": C.RING_PRODUCTS, "wrong_outputs": ring_products(name, rng)}
            for name in ("cyclic", "negacyclic", "ML-KEM", "ML-DSA")]
    w, psi = find_nth_root_of_unity(256, 7681), find_nth_root_of_unity(512, 7681)
    patterns = [{"transforms": names, **limits(q, n, root, h)} for names, q, n, root, h in
                (("cyclic, negacyclic", 7681, 256, w, 1), ("ML-KEM, each half", ML_KEM, 128, 289, 1),
                 ("ML-DSA", ML_DSA, 256, 1753 ** 2 % ML_DSA, 1), ("cyclic, inverse", 7681, 256, w, 1),
                 ("negacyclic, inverse", 7681, 256, w, psi), ("ML-KEM, each half, inverse", ML_KEM, 128, 289, 17),
                 ("ML-DSA, inverse", ML_DSA, 256, 1753 ** 2 % ML_DSA, 1753))]
    for p in patterns:
        p["share_taken_as_single"] = f"{p['taken_as_single'] / p['triples']:.4e}"
        p["share_silent"] = f"{p['silent'] / p['quadruples']:.4e}"
    for name, rows in (("collapse", collapse), ("orders", orders), ("decision", decision), ("end_to_end", ends),
                       ("ring", ring), ("limits", patterns)):
        report.table(run_dir, name, rows, log)
    sides = [T.side[r] for T in forward + backward for r in range(C.REFERENCES)]
    gates = {"G1_one_nonzero_entry": all(row["nonzero_entries"] == 1 and (row["position"], row["constant"]) == side
                                         for row, side in zip(collapse, sides)),
             "G2_matrix_equals_algorithm_and_ring": all(r["wrong_against_the_algorithm"] == 0 for r in orders)
             and all(r["wrong_outputs"] == 0 for r in ring),
             "G3_locators_distinct": all(r["distinct_locators"] == T.n for r, T in zip(orders, forward + backward)),
             "G4_one_ratio_in_natural_order": all(r["ratios_r1_natural_order"] == r["ratios_r2_natural_order"] == 1
                                                  and r["all_outputs_read_once"] for r in orders),
             "G5_singles_repaired_pairs_rejected": all(r["single_errors"] == r["repaired"] and r["undetected"] == r["taken_as_single"] == 0
                                                       for r in decision)
             and all(r["clean"] == r["single_repaired"] == r["pair_rejected"] == r["inputs"] for r in ends)
             and all(r["horner_equal"] == r["horner_single_repaired"] == r["inputs"] for r in ends if r["horner_equal"] != "")}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / "E0_1_config.py", HERE / "E0_1_references.py"] + sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper()}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
