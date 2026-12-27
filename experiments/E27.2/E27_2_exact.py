"""Exact counts of E27.2: the pairs that rule 7 gives up, and every failure of one input line, for the transforms of
the lattice standards, their inverses and the stages of E29."""
import numpy as np

import E27_2_config as C
from pcm_ntt.alphabet import alphabet
from pcm_ntt.transform import bit_len, find_nth_root_of_unity


def power(a, e, q):
    """a^e mod q for an array a."""
    a, out = np.asarray(a, dtype=np.int64) % q, np.ones_like(a, dtype=np.int64)
    while e:
        if e & 1:
            out = out * a % q
        a, e = a * a % q, e >> 1
    return out


def reverse(i, bits):
    return int(f"{i:0{bits}b}"[::-1], 2)


class Check:
    """A transform with its four references: matrix M (outputs by inputs), locators z and column factors c, so that
    an error e gives s_r = sum_i c_i z_i^r e_i."""

    def __init__(self, name, q, M, z, c, bits):
        self.name, self.q, self.M, self.bits = name, q, M % q, bits
        self.z, self.c, self.n = np.array(z, dtype=np.int64), np.array(c, dtype=np.int64), len(z)
        self.C = np.stack([self.c * power(self.z, r, q) % q for r in range(4)])
        self.c_inv = power(self.c, q - 2, q)
        self.A = alphabet(bits, 1, q)
        self.inA = np.zeros(q, dtype=bool)
        self.inA[self.A] = True
        self.order = np.argsort(self.z)                                # to look a locator up
        assert len(np.unique(self.z)) == self.n

    def collapses(self):
        """Every reference r is a constant times one input: one entry of c_r M is not 0."""
        return [int(np.count_nonzero(row)) for row in self.C @ self.M % self.q] == [1] * 4

    def slices(self):
        """What every slice of the array adds to M: slice, output, input."""
        mask = (1 << self.bits) - 1
        n = -(-bit_len(self.q) // self.bits)
        return np.stack([((self.M >> (self.bits * s)) & mask) << (self.bits * s) for s in range(n)])

    def place(self, t):
        """Output whose locator is t, -1 if there is none."""
        k = np.minimum(np.searchsorted(self.z[self.order], t), self.n - 1)
        return np.where(self.z[self.order[k]] == t, self.order[k], -1)

    def places(self, S):
        """What rule `all` and four references make of the syndromes S when an error may have any value: the places
        and values (two of them for four references, -1 where unused), and the verdicts 0, 1, 2 of `checker`."""
        q, s = self.q, S.astype(np.int64)
        zero, B = (s == 0), S.shape[1]
        inv = power(s[0], q - 2, q)
        i = self.place(s[1] * inv % q)
        one3 = ~zero[0] & (i >= 0) & (s[0] * s[2] % q == s[1] * s[1] % q)
        one4 = one3 & (s[1] * s[3] % q == s[2] * s[2] % q)
        value = s[0] * self.c_inv[np.maximum(i, 0)] % q
        three = np.where(zero[:3].all(axis=0), 0, np.where(one3, 1, 2)), np.where(one3, i, -1), np.where(one3, value, 0)
        verdict = np.where(zero.all(axis=0), 0, np.where(one4, 1, 2))
        where, val = np.full((2, B), -1), np.zeros((2, B), dtype=np.int64)
        where[0], val[0] = np.where(one4, i, -1), np.where(one4, value, 0)
        det = (s[0] * s[2] - s[1] * s[1]) % q
        rest = np.nonzero((verdict == 2) & (det != 0))[0]
        if len(rest):
            s, d = s[:, rest], power(det[rest], q - 2, q)
            sum_ = (s[0] * s[3] - s[1] * s[2]) % q * d % q
            product = (s[1] * s[3] - s[2] * s[2]) % q * d % q
            root = (self.z * self.z % q - sum_[:, None] * self.z % q + product[:, None]) % q == 0
            two = root.sum(axis=1) == 2
            rest, s, root = rest[two], s[:, two], root[two]
            a = root.argmax(axis=1)
            b = self.n - 1 - root[:, ::-1].argmax(axis=1)
            za, zb = self.z[a], self.z[b]
            fa = (s[1] - zb * s[0]) % q * power((za - zb) % q, q - 2, q) % q
            fb = (s[0] - fa) % q
            where[:, rest] = a, b
            val[:, rest] = fa * self.c_inv[a] % q, fb * self.c_inv[b] % q
            verdict[rest] = 1
        return three, (verdict, where, val)


def checks():
    q, N, KEM, DSA = C.Q, C.N, C.ML_KEM, C.ML_DSA
    w, psi = find_nth_root_of_unity(N, q), find_nth_root_of_unity(2 * N, q)
    assert w == C.OMEGA
    forward = [("cyclic", q, [pow(w, i, q) for i in range(N)]),
               ("negacyclic", q, [pow(psi, 2 * i + 1, q) for i in range(N)]),
               ("ML-KEM, each half", KEM, [pow(17, 2 * reverse(i, 7) + 1, KEM) for i in range(128)]),
               ("ML-KEM, each half, outputs in natural order", KEM, [pow(17, 2 * i + 1, KEM) for i in range(128)]),
               ("ML-DSA", DSA, [pow(1753, 2 * reverse(i, 8) + 1, DSA) for i in range(256)]),
               ("ML-DSA, outputs in natural order", DSA, [pow(1753, 2 * i + 1, DSA) for i in range(256)])]
    out = []
    for name, p, g in forward:
        n = len(g)
        M = np.array([[pow(v, j, p) for j in range(n)] for v in g], dtype=np.int64)
        out.append(Check(name, p, M, [pow(v, -1, p) for v in g], np.ones(n), 2))
    # the inverses: x_j = 1/n sum_i g_i^(-j) y_i with g_i = h r^i; the reference r is the input with the point h r^r
    for name, p, n, r, h in (("cyclic, inverse", q, N, w, 1), ("negacyclic, inverse", q, N, pow(psi, 2, q), psi),
                             ("ML-KEM, each half, inverse", KEM, 128, 17 ** 2, 17),
                             ("ML-DSA, inverse", DSA, 256, pow(1753, 2, DSA), 1753)):
        g = [h * pow(r, i, p) % p for i in range(n)]
        M = np.array([[pow(n, -1, p) * pow(v, -j, p) % p for v in g] for j in range(n)], dtype=np.int64)
        out.append(Check(name, p, M, [pow(r, j, p) for j in range(n)], [pow(h, j, p) for j in range(n)], 2))
    for n in C.STAGES:
        r = pow(w, N // n, q)
        M = np.array([[pow(r, i * j, q) for j in range(n)] for i in range(n)], dtype=np.int64)
        out.append(Check(f"stage of {n} points, 1-bit cells", q, M, [pow(r, -i, q) for i in range(n)], np.ones(n), 1))
    return out


def pairs(ck):
    """Every pair of outputs with every pair of values of A: those with s1 = s3 = 0, which rule 7 rejects."""
    i, j = np.triu_indices(ck.n, 1)
    odd = [[ck.C[r][k][:, None] for k in (i, j)] for r in (1, 3)]
    given_up = same = half = 0
    for a in ck.A:
        zero = np.ones((len(i), len(ck.A)), dtype=bool)
        for ci, cj in odd:
            zero &= (ci * a + cj * ck.A) % ck.q == 0
        p, b = np.nonzero(zero)
        given_up += len(p)
        same += int((ck.A[b] == a).sum())
        half += int(((ck.z[i[p]] + ck.z[j[p]]) % ck.q == 0).sum())
    total = len(i) * len(ck.A) ** 2
    return {"check": ck.name, "q": ck.q, "points": ck.n, "values_of_A": len(ck.A), "pairs_with_values_in_A": total,
            "given_up": given_up, "share": f"{given_up / total:.4g}", "of_equal_values": same, "with_opposite_locators": half}


def failures(ck):
    """The error of every failure of one input line for the input 1: (kind, input line, errors, one column each)."""
    part = ck.slices()                                                 # slice, output, input
    k, n = len(part), ck.n
    sets = ((np.arange(1, 1 << k)[:, None] >> np.arange(k)) & 1).astype(np.int64)
    one = sets.sum(axis=1) == 1
    behind = (np.arange(n)[:, None] >= np.arange(1, n)[None, :])       # output, first output behind the break
    for line in range(n):
        E = -(sets @ part[:, :, line]).T % ck.q                        # output, set
        some = E.any(axis=0)
        whole = (E == (-ck.M[:, line] % ck.q)[:, None]).all(axis=0)    # no weight of the line is left
        yield "dead in one slice", line, E[:, some & ~whole & one]
        yield "dead in several slices, not in all that hold its weights", line, E[:, some & ~whole & ~one]
        yield "dead in all slices that hold its weights", line, E[:, some & whole]
        yield "open behind an output, in every slice", line, (-ck.M[:, line] % ck.q)[:, None] * behind
        E = np.concatenate([(-p[:, line] % ck.q)[:, None] * behind for p in part], axis=1)
        yield "open behind an output, in one slice", line, E


def failed_lines(ck, keep=0):
    """Every failure of an input line with every value x of its input: a failure gives x times a fixed error, so the
    places that a decoder names are the same for every x and the values grow with it. Also up to `keep` outputs that
    rule 5 repairs wrongly though a slice of the line is dead: their errors."""
    q, total, seen = ck.q, {}, []
    for kind, line, E in failures(ck):
        E = E[:, E.any(axis=0)]                                        # a line without a weight there gives no error
        t = total.setdefault(kind, {key: 0 for key in (
            "failures", *(f"missed_by_{r}" for r in range(4)), "three_silent", "three_wrong_repair", "four_silent",
            "rule_5_wrong_repair", "rule_5_wrong_repair_values", "rule_7_wrong_repair", "rule_7_wrong_repair_values",
            "half_turn", "s1_and_s3_zero")})
        if not E.shape[1]:
            continue
        S = ck.C @ E % q
        (v3, i3, a3), (v4, i4, a4) = ck.places(S)
        t["failures"] += E.shape[1]
        for r in range(4):
            t[f"missed_by_{r}"] += int((S[r] == 0).sum())
        cols = np.arange(E.shape[1])
        left = E.copy()
        m = v3 == 1
        left[i3[m], cols[m]] = (left[i3[m], cols[m]] - a3[m]) % q
        t["three_silent"] += int((v3 == 0).sum())
        t["three_wrong_repair"] += int((m & left.any(axis=0)).sum())
        left = E.copy()
        for i, a in zip(i4, a4):
            m = i >= 0
            left[i[m], cols[m]] = (left[i[m], cols[m]] - a[m]) % q
        wrong, two = (v4 == 1) & left.any(axis=0), i4[1] >= 0
        t["four_silent"] += int((v4 == 0).sum())
        # one error is repaired for every x; two need both values in A: x = m / a for a member m, and x b in A
        xs = np.where(v4 == 1, q - 1, 0)
        x = ck.A[:, None] * power(a4[0, two], q - 2, q) % q
        xs[two] = ck.inA[x * a4[1, two] % q].sum(axis=0)
        odd = (S[1] == 0) & (S[3] == 0)
        t["s1_and_s3_zero"] += int(odd.sum())
        for rule, count in (("rule_5", xs), ("rule_7", np.where(two & odd, 0, xs))):
            t[f"{rule}_wrong_repair"] += int((wrong & (count > 0)).sum())
            t[f"{rule}_wrong_repair_values"] += int(count[wrong].sum())
        same = two & ((ck.z[i4[0]] + ck.z[i4[1]]) % q == 0) & (a4[0] == a4[1])
        t["half_turn"] += int((wrong & (xs > 0) & same).sum())
        if keep and kind.startswith("dead"):
            for c in np.nonzero(wrong & (xs > 0) & two)[0]:
                x = ck.A * int(power(a4[0, c:c + 1], q - 2, q)[0]) % q
                seen += [E[:, c] * v % q for v in x[ck.inA[x * a4[1, c] % q]]]
    rows = [{"check": ck.name, "input_line": kind, **t} for kind, t in total.items()]
    if len(seen) > keep:
        seen = [seen[k] for k in np.linspace(0, len(seen) - 1, keep).round().astype(int)]
    return rows, np.array(seen, dtype=np.int64).reshape(-1, ck.n).T
