"""Error patterns with zero syndromes whose values all lie in the alphabet.

The syndromes of an error e are s_r = sum_k c_k z_k^r e_k with distinct z_k and column factors c_k
(1 for a forward transform). A pattern on R + 1 coordinates with R zero syndromes is a multiple
of the null vector m_k = 1 / (c_k prod_(l != k) (z_k - z_l)), so its values are fixed up to one
common factor. With 2-bit cells and 1-bit digits the alphabet is {+-2^e, e = 0 to span}: the
values of a pattern can all lie in it if every ratio m_k / m_0 is plus or minus a power of 2 and
the exponents, taken modulo the order h of 2 up to sign, fit in an arc of `span` steps. An arc of
length L leaves 2 (span - L + 1) patterns, the common factor +-2^t with t from 0 to span - L.

All products are sums of discrete logarithms. The points are z_k = w^(+-k), so a shift of the
coordinates multiplies every m_k by the same factor (up to sign where the factors c_k wrap), and it
is enough to enumerate the sets that contain coordinate 0.
"""
import itertools
import math

import numpy as np

from .transform import bit_len, prime_factors


def logarithms(q):
    """Discrete logarithms to a primitive root g: log[g^k] = k."""
    facs = prime_factors(q - 1)
    g = next(g for g in range(2, q) if all(pow(g, (q - 1) // p, q) != 1 for p in facs))
    power = np.ones(1, dtype=np.int64)
    while len(power) < q - 1:                                         # g^0 .. g^(2m - 1) from g^0 .. g^(m - 1)
        power = np.concatenate([power, power * pow(g, len(power), q) % q])[:q - 1]
    log = np.zeros(q, dtype=np.int64)
    log[power] = np.arange(q - 1)
    return log


class Patterns:
    """Zero patterns of one check: points z_k, column factors c_k, modulus q."""

    def __init__(self, q, z, factors=None):
        self.q, self.n = q, len(z)
        z = np.array(z, dtype=np.int64)
        assert len(np.unique(z)) == self.n
        log = logarithms(q)
        self.half = (q - 1) // 2                                      # logarithms up to sign
        two = int(log[2]) % self.half
        self.order = self.half // math.gcd(self.half, two)            # h: smallest h with 2^h = +-1
        self.exponent = np.full(self.half, -1, dtype=np.int64)
        self.exponent[np.arange(self.order, dtype=np.int64) * two % self.half] = np.arange(self.order)
        diff = (z[:, None] - z[None, :]) % q
        self.log_diff = np.where(diff > 0, log[diff], 0) % self.half
        self.log_factor = log[np.array(factors, dtype=np.int64) % q] % self.half if factors is not None \
            else np.zeros(self.n, dtype=np.int64)
        W = bit_len(q)
        self.span = 2 * (-(-W // 2) - 1) + W - 1                      # largest exponent, 2-bit cells and 1-bit digits
        assert self.order > self.span, "two exponents of the alphabet give the same value up to sign"

    def exponents(self, sets):
        """Exponent of m_k / m_0 for every coordinate k of every set (columns), -1 if it is no power of 2."""
        out = []
        for k in range(len(sets)):
            s = self.log_factor[sets[k]].copy()
            for o in range(len(sets)):
                if o != k:
                    s += self.log_diff[sets[k], sets[o]]
            out.append(-s)
        return np.stack([self.exponent[(v - out[0]) % self.half] for v in out])

    def arc(self, e):
        """Length of the shortest arc of the circle of `order` steps that holds the exponents of a column."""
        s = np.sort(e, axis=0)
        return self.order - np.diff(np.concatenate([s, s[:1] + self.order]), axis=0).max(axis=0)

    def count(self, L):
        return int((2 * (self.span - L[L <= self.span] + 1)).sum())

    def four(self):
        """Four coordinates and three references: silent patterns of four, and triples taken as one error."""
        n = self.n
        rest = np.array(list(itertools.combinations(range(1, n), 3)), dtype=np.int64).T
        e = self.exponents([np.zeros(rest.shape[1], dtype=np.int64), *rest])
        ok = (e >= 0).all(axis=0)
        L = self.arc(e[:, ok]) if ok.any() else np.zeros(0, dtype=np.int64)
        silent, triples = self.count(L), 0
        for drop in range(4):
            t = np.delete(e, drop, axis=0)
            if drop == 0:                                             # ratios to another coordinate than 0
                t = self.exponents([rest[0], rest[1], rest[2], np.zeros(rest.shape[1], dtype=np.int64)])[:3]
            good = (t >= 0).all(axis=0)
            triples += self.count(self.arc(t[:, good])) if good.any() else 0
        return {"silent_quadruples": silent * n // 4, "triples_taken_as_one": triples * n // 4,
                "smallest_arc_of_four": int(L.min()) if len(L) else ""}

    def five(self):
        """Five coordinates and four references: patterns with all values in the alphabet."""
        n, found, in_group, sets, smallest, example = self.n, 0, 0, 0, self.order, None
        triples = np.array(list(itertools.combinations(range(n - 1), 3)), dtype=np.int64).T
        for a in range(1, n - 3):
            mine = triples[:, triples[2] < n - 1 - a] + a + 1         # a < b < c < d < n
            for start in range(0, mine.shape[1], 1 << 19):
                b = mine[:, start:start + (1 << 19)]
                size = b.shape[1]
                e = self.exponents([np.zeros(size, dtype=np.int64), np.full(size, a), *b])
                ok = np.nonzero((e >= 0).all(axis=0))[0]
                sets, in_group = sets + size, in_group + len(ok)
                if not len(ok):
                    continue
                L = self.arc(e[:, ok])
                found += self.count(L)
                k = int(L.argmin())
                if L[k] < smallest:
                    smallest, example = int(L[k]), (0, a, *(int(v) for v in b[:, ok[k]]))
        return {"sets_with_coordinate_0": sets, "ratios_powers_of_2": in_group, "patterns_of_five": found * n // 5,
                "smallest_arc_of_five": smallest, "at_coordinates": " ".join(map(str, example)) if example else ""}
