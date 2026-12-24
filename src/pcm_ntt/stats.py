"""Intervals used by the experiments."""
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
