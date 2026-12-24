"""Intervals used by the experiments."""
import math

import numpy as np


def ratio_bootstrap(num, den, reps=4000, seed=1, level=0.95):
    """Ratio of sums with a percentile interval that resamples whole instances."""
    num, den = np.asarray(num, float), np.asarray(den, float)
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(num), (reps, len(num)))
    b = num[pick].sum(1) / np.maximum(den[pick].sum(1), 1e-300)
    a = 50 * (1 - level)
    tot = den.sum()
    return (num.sum() / tot if tot else float("nan"),
            float(np.percentile(b, a)), float(np.percentile(b, 100 - a)))


def zero_upper(n, level=0.95):
    """Upper limit of a rate when none was seen in n trials."""
    return 1.0 - (1.0 - level) ** (1.0 / n)


def _betacf(a, b, x):
    """Continued fraction of the incomplete beta function."""
    tiny, c, d = 1e-300, 1.0, 1.0 - (a + b) * x / (a + 1)
    d = 1 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 400):
        for num in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
                    -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1 + num * d
            d = 1 / (d if abs(d) > tiny else tiny)
            c = 1 + num / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1) < 1e-14:
            break
    return h


def beta_cdf(x, a, b):
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lead = np.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * np.log(x) + b * np.log1p(-x))
    if x < (a + 1) / (a + b + 2):
        return float(lead * _betacf(a, b, x) / a)
    return float(1 - lead * _betacf(b, a, 1 - x) / b)


def _beta_quantile(p, a, b):
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if beta_cdf(mid, a, b) < p else (lo, mid)
    return (lo + hi) / 2


def exact_interval(k, n, level=0.95):
    """Clopper-Pearson interval of a binomial proportion k / n; for k = 0 the upper limit only."""
    a = (1 - level) / 2
    if k == 0:
        return 0.0, zero_upper(n, level)
    hi = 1.0 if k == n else _beta_quantile(1 - a, k + 1, n - k)
    return _beta_quantile(a, k, n - k + 1), hi
