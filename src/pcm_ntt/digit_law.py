"""Law of the events of one array when all its decisions of a digit see the same input bits.

An array reads the inputs digit by digit. In one digit every row and slice sees the same bit
vector b, so the wrong decisions of that digit are a fixed function of b: their number K(b) and
the sum V(b) of their contributions without the weight 2^d of the digit. The same function holds
for every digit, since the cells do not change during a transform. The digits of uniform inputs
are taken as independent of each other, each with its own probability of a one; the bits of one
input are so but for the highest ones. Then

    sum_k z^k P(K = k) E[e(u S / q) | K = k] = prod_d sum_b P_d(b) z^K(b) e(u 2^d V(b) / q),

and nothing is assumed about the decisions of one digit or of one line. For 1-bit digits and an
array of up to 16 rows the sum over b runs over all patterns; for larger arrays I draw patterns.
"""
import numpy as np


def ones(q, digits):
    """Probability of a one in every digit of a uniform input on [0, q)."""
    x = np.arange(q)
    return np.array([np.mean(x >> d & 1) for d in range(digits)])


def all_patterns(n):
    """Every bit vector of n inputs, one per row."""
    return (np.arange(1 << n)[:, None] >> np.arange(n) & 1).astype(np.float64)


def of_patterns(D, b, weights, q, chunk=8192):
    """Events of the bit vectors b (patterns by inputs) in one digit.

    D: cell deviations, lines (rows of all slices one after another) by inputs. weights: what one
    level of each line adds to each sum, mod q (sums by lines). Returns the number of events K, the
    sums V (sums by patterns), the lines that can be wrong at all (the deviations of one sign add up
    to more than half a level) and the level of each of them (patterns by these lines, small integers).
    """
    lines = np.nonzero(np.maximum(np.maximum(D, 0).sum(axis=1), np.maximum(-D, 0).sum(axis=1)) > 0.5)[0]
    level = np.empty((len(b), len(lines)), dtype=np.int16)
    for i in range(0, len(b), chunk):
        R = b[i:i + chunk] @ D[lines].T
        level[i:i + chunk] = np.where(np.abs(R) > 0.5, np.rint(R), 0)
    V = (level.astype(np.float64) @ weights[:, lines].T.astype(np.float64) % q).astype(np.int64).T
    return np.count_nonzero(level, axis=1), V, lines, level


def transform(K, V, w, q, k_max):
    """G[k, u] = sum over the patterns with k events of w e(u V / q), k up to k_max; the last row holds all patterns."""
    G = np.zeros((k_max + 2, q))
    for k in range(k_max + 1):
        m = K == k
        if m.any():
            G[k] = np.bincount(V[m], weights=w[m], minlength=q)
    G[-1] = np.bincount(V, weights=w, minlength=q)
    used = G.any(axis=1)
    out = np.zeros((k_max + 2, q), dtype=complex)
    out[used] = np.fft.fft(G[used], axis=1).conj()
    return out


def combine(factors, q):
    """P(K = k), P(K = k, S = 0) for k up to k_max and P(S = 0) over all k, from one factor per digit.

    factors: (G of `transform`, digit d); the contributions of digit d are 2^d V.
    """
    k_max, u = len(factors[0][0]) - 2, np.arange((q + 1) // 2)
    series = np.zeros((k_max + 1, len(u)), dtype=complex)
    series[0], total = 1, np.ones(len(u), dtype=complex)
    for G, d in factors:
        at = u * pow(2, d, q) % q
        F = G[:, at]
        total = total * F[-1]
        new = np.zeros_like(series)
        for j in np.nonzero(np.abs(F[:-1, 0]) > 0)[0]:
            new[j:] += F[j] * series[:k_max + 1 - j]
        series = new
    zero = lambda v: (2 * v.real.sum(axis=-1) - v[..., 0].real) / q  # noqa: E731
    return series[:, 0].real, zero(series), float(zero(total))
