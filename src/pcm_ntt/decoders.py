"""Decoders of the syndromes of three or four collapsing references.

All functions take syndromes S (references by B) and return the verdict (0 clean,
1 corrected, 2 rejected) and the correction as two coordinates and two values (-1 and 0 where
unused). `allowed` is a boolean table over the residues: a value outside it is not accepted
as the value of an error.
"""
import numpy as np

CLEAN, CORRECTED, REJECTED = 0, 1, 2


class Decoders:
    def __init__(self, N, q, omega):
        self.N, self.q = N, q
        self.C = np.array([[pow(omega, (-r * j) % N, q) for j in range(N)] for r in range(4)], dtype=np.int64)
        self.z = self.C[1]
        self.where = np.full(q, -1, dtype=np.int64)
        self.where[self.z] = np.arange(N)
        self.inv = np.zeros(q, dtype=np.int64)
        self.inv[1:] = [pow(v, q - 2, q) for v in range(1, q)]

    def syndromes(self, e, references):
        return self.C[:references] @ e % self.q

    def _result(self, B):
        return (np.full(B, REJECTED), np.full((2, B), -1, dtype=np.int64), np.zeros((2, B), dtype=np.int64))

    def single(self, S, allowed=None):
        """One error at i with value S0: S_r = S0 z_i^r for every reference."""
        q = self.q
        S = [np.asarray(s, dtype=np.int64) for s in S]
        z = S[1] * self.inv[S[0]] % q
        i = self.where[z]
        ok = (S[0] != 0) & (i >= 0)
        p = S[0].copy()
        for r in range(1, len(S)):
            p = p * z % q
            ok &= p == S[r]
        if allowed is not None:
            ok &= allowed[S[0]]
        return ok, i, S[0]

    def decide(self, S, two=None, allowed=None, allowed_two=None):
        """Verdicts of one rule.

        two: None (one error only), "alphabet" (three references: two errors whose values lie in
        allowed_two) or "peterson" (four references: two errors of any value, or of a value in
        allowed_two if it is given).
        """
        q, B = self.q, S.shape[1]
        verdict, where, value = self._result(B)
        zero = ~S.any(axis=0)
        verdict[zero] = CLEAN
        ok, i, v = self.single(S, allowed)
        verdict[ok], where[0, ok], value[0, ok] = CORRECTED, i[ok], v[ok]
        rest = np.nonzero(~zero & ~ok)[0]
        if two is None or not len(rest):
            return verdict, where, value
        found = self._pairs(S[:, rest], two, allowed_two)
        for k, (n, i, j, a, b) in enumerate(zip(*found)):
            if n == 1:
                c = rest[k]
                verdict[c], where[:, c], value[:, c] = CORRECTED, (i, j), (a, b)
        return verdict, where, value

    def _pairs(self, S, two, allowed):
        """Number of solutions with two errors, and the solution where there is one."""
        q, N, z = self.q, self.N, self.z
        s = [np.asarray(x, dtype=np.int64) for x in S]
        B = s[0].shape[0]
        if two == "alphabet":
            # for the second coordinate j: a (z_i - z_j) = s1 - z_j s0 and a z_i (z_i - z_j) = s2 - z_j s1
            den = (s[1][:, None] - z[None, :] * s[0][:, None]) % q
            num = (s[2][:, None] - z[None, :] * s[1][:, None]) % q
            zi = num * self.inv[den] % q
            i = self.where[zi]
            j = np.broadcast_to(np.arange(N), i.shape)
            a = den * self.inv[(zi - z[None, :]) % q] % q
            b = (s[0][:, None] - a) % q
            good = (den != 0) & (i >= 0) & (i != j) & (a != 0) & (b != 0)
            if allowed is not None:
                good &= allowed[a] & allowed[b]
            good &= i < j                                            # each pair once
        else:
            # S_{r+2} = sigma1 S_{r+1} - sigma2 S_r with sigma1 = z_i + z_j, sigma2 = z_i z_j
            det = (s[0] * s[2] - s[1] * s[1]) % q
            d = self.inv[det]
            s1 = (s[0] * s[3] - s[1] * s[2]) % q * d % q
            s2 = (s[1] * s[3] - s[2] * s[2]) % q * d % q
            # z_j is a root of x^2 - sigma1 x + sigma2; z_i = sigma1 - z_j
            root = ((z[None, :] * z[None, :] - s1[:, None] * z[None, :] + s2[:, None]) % q == 0)
            zi = (s1[:, None] - z[None, :]) % q
            i = self.where[zi]
            j = np.broadcast_to(np.arange(N), i.shape)
            a = (s[1][:, None] - z[None, :] * s[0][:, None]) % q * self.inv[(zi - z[None, :]) % q] % q
            b = (s[0][:, None] - a) % q
            good = (det != 0)[:, None] & root & (i >= 0) & (i != j) & (a != 0) & (b != 0) & (i < j)
            if allowed is not None:
                good &= allowed[a] & allowed[b]
        n = good.sum(axis=1)
        k = np.argmax(good, axis=1)
        r = np.arange(B)
        return n, i[r, k], j[r, k], a[r, k], b[r, k]


def outcomes(e, verdict, where, value, q):
    """0 correct output, 1 repaired, 2 rejected, 3 silent, 4 wrong repair, 5 false alarm."""
    w = np.count_nonzero(e, axis=0)
    B = e.shape[1]
    fixed = e.copy()
    c = np.nonzero(verdict == CORRECTED)[0]
    for t in range(2):
        m = c[where[t, c] >= 0]
        fixed[where[t, m], m] = (fixed[where[t, m], m] - value[t, m]) % q
    right = ~fixed.any(axis=0)
    out = np.full(B, 2)
    out[(verdict == CLEAN) & (w == 0)] = 0
    out[(verdict == CLEAN) & (w > 0)] = 3
    out[(verdict != CLEAN) & (w == 0)] = 5
    out[(verdict == CORRECTED) & (w > 0) & right] = 1
    out[(verdict == CORRECTED) & (w > 0) & ~right] = 4
    return out
