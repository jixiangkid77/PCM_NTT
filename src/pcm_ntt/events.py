"""Probability of a wrong converter decision, and of a zero sum, from the device alone.

For one instance and one time the residual of row i, slice s and input digit d is
R = sum_j D_ij x_j with the cell deviations D and the input bits x_j. The inputs are
independent of each other, and so are the low bits of one input uniform on [0, q); the top bits
are not (for q = 7681, digits 9 to 12), since the input stops at q - 1. I treat every bit as
independent, so P(R > 1/2) is the tail of a sum of independent terms (Lugannani-Rice formula,
`tail`). Decisions are then combined as independent but not identically distributed variables
(`zero_sum`).
"""
import math

import numpy as np

_erfc = np.frompyfunc(math.erfc, 1, 1)


def tail(D, b, a, steps=10):
    """P(sum_j D_ij x_j > a) for every row i, x_j independent bits with P(x_j = 1) = b."""
    p = np.zeros(len(D))
    mean, var = b * D.sum(1), b * (1 - b) * (D ** 2).sum(1)
    use = np.nonzero((np.maximum(D, 0).sum(1) > 1.0001 * a) & (a - mean < 8 * np.sqrt(var)))[0]
    if not len(use):
        return p
    D, mean, var = D[use], mean[use], var[use]
    gap = a - mean
    near = np.abs(gap) < 1e-3 * np.sqrt(var)           # the formula is singular at the mean
    t = np.where(near, 1e-3 / np.sqrt(var), gap / var)
    target = np.where(near, mean + 1e-3 * np.sqrt(var), a)
    for _ in range(steps):
        w = b * np.exp(np.clip(t[:, None] * D, -60, 60))
        w = w / (1 - b + w)
        step = ((D * w).sum(1) - target) / (D * D * w * (1 - w)).sum(1)
        t = t - np.clip(step, -0.5 * np.abs(t) - 1, 0.5 * np.abs(t) + 1)
    e = np.exp(np.clip(t[:, None] * D, -60, 60))
    w = b * e / (1 - b + b * e)
    K = np.log1p(b * (e - 1)).sum(1)
    r = np.sign(t) * np.sqrt(np.maximum(2 * (t * target - K), 1e-300))
    v = t * np.sqrt((D * D * w * (1 - w)).sum(1))
    phi = np.exp(-r * r / 2) / math.sqrt(2 * math.pi)
    p[use] = np.clip(0.5 * _erfc(r / math.sqrt(2)).astype(float) + phi * (1 / v - 1 / r), 0, 1)
    return p


def decisions(model, D):
    """P(+1 level) and P(-1 level) of every decision: two arrays (row, slice, digit)."""
    assert model.dac_bits == 1
    x = np.arange(model.q)
    bit = np.array([np.mean(x >> d & 1) for d in range(model.Kx)])
    up, down = (np.zeros((model.N, model.Kw, model.Kx)) for _ in range(2))
    values, group = np.unique(bit.round(3), return_inverse=True)     # digits with the same law
    for g in range(len(values)):
        digits = np.nonzero(group == g)[0]
        for s in range(model.Kw):
            up[:, s, digits] = tail(D[s], bit[digits].mean(), 0.5)[:, None]
            down[:, s, digits] = tail(-D[s], bit[digits].mean(), 0.5)[:, None]
    return up, down


def zero_sum(up, down, cell_bits, q, L=128):
    """P(S = 0 mod q), P(e = 0) and P(no event) for independent decisions.

    S = sum over the exponents e of n_e 2^e with n_e the number of positive minus negative
    events at 2^e. The law of n_e is a product of three-point laws, evaluated on L roots of unity.
    P(e = 0): a row is right without events or with one positive and one negative event at the
    same exponent; more events that cancel in one row are left out.
    """
    N, S, Kx = up.shape
    e = np.add.outer(cell_bits * np.arange(S), np.arange(Kx))
    z = np.exp(2j * np.pi * np.arange(L) / L)
    u = np.arange(q)
    phi = np.ones(q, dtype=complex)
    n = np.fft.fftfreq(L, 1 / L).astype(int)
    for k in range(e.max() + 1):
        a, b = up[:, e == k].ravel(), down[:, e == k].ravel()
        m = (a + b) > 1e-14
        if not m.any():
            continue
        g = np.prod(1 + np.outer(a[m], z - 1) + np.outer(b[m], z.conj() - 1), axis=0)
        law = np.fft.fft(g).real / L                                # law[n mod L] = P(n_e = n)
        w = np.exp(2j * np.pi * (u * pow(2, int(k), q) % q) / q)
        pick = np.abs(law) > 1e-15
        phi *= sum(law[i] * w ** int(n[i]) for i in np.nonzero(pick)[0])
    none = float(np.exp(np.log1p(-(up + down)).sum()))
    # one coefficient is right with events if a positive and a negative event share an exponent
    odds_up, odds_down = up / (1 - up - down), down / (1 - up - down)
    pairs = 0.0
    for k in range(e.max() + 1):
        a, b = odds_up[:, e == k], odds_down[:, e == k]
        pairs = pairs + a.sum(1) * b.sum(1) - (a * b).sum(1)
    return float(phi.real.mean()), none * float(np.exp(np.log1p(pairs).sum())), none
