"""Batches of transforms through one crossbar instance, with every decision event.

The converter output of an exact integer column sum plus a residual R is wrong by
rint(R), so an event is a residual beyond half a level. Only the residual matrices
are multiplied, which gives the same events as `PCMCrossbar.cim_ntt` for any input
(checked by `matches_crossbar`) at a small part of its cost.
"""
import numpy as np

from .crossbar import NU_MEAN, NU_STD, PCMCrossbar, required_adc_bits, slice_matrix


class TraceModel:
    def __init__(self, W, q, cell_bits=2, dac_bits=1, nu_mean=NU_MEAN, nu_std=NU_STD):
        self.W, self.q, self.N = W, q, W.shape[0]
        self.cell_bits, self.dac_bits = cell_bits, dac_bits
        self.nu_mean, self.nu_std = nu_mean, nu_std
        self.slices, self.Kw = slice_matrix(W, cell_bits, q)
        self.Kx = -(-int(q).bit_length() // dac_bits)
        self.weight = np.array([[pow(2, cell_bits * s + dac_bits * d, q)
                                 for d in range(self.Kx)] for s in range(self.Kw)],
                               dtype=np.int64)
        self.adc_bits = required_adc_bits(self.N, cell_bits, dac_bits)

    def instance(self, seed):
        """The drift exponents of `PCMCrossbar(..., nu_std=nu_std, seed=seed)`."""
        rng = np.random.default_rng(seed)
        return [self.nu_mean + self.nu_std * rng.standard_normal(w.shape)
                for w in self.slices]

    def residuals(self, nu, tau):
        """Cell deviations in levels after compensation, one matrix per slice."""
        return [w * (tau ** (-n) / tau ** (-self.nu_mean) - 1.0)
                for w, n in zip(self.slices, nu)]

    def run(self, D, x):
        """Events of the transforms of the columns of x.

        Returns (col, row, s, d, level), one entry per wrong decision.
        """
        mask = (1 << self.dac_bits) - 1
        out = []
        for d in range(self.Kx):
            xd = ((x >> (self.dac_bits * d)) & mask).astype(np.float64)
            for s in range(self.Kw):
                R = D[s] @ xd
                row, col = np.nonzero(np.abs(R) > 0.5)
                if len(row):
                    lev = np.rint(R[row, col]).astype(np.int64)
                    out.append((col, row, np.full(len(row), s), np.full(len(row), d), lev))
        if not out:
            return tuple(np.zeros(0, dtype=np.int64) for _ in range(5))
        return tuple(np.concatenate(v).astype(np.int64) for v in zip(*out))

    def values(self, s, d, level):
        """Contribution of each event to its output coefficient, mod q."""
        return (level * self.weight[s, d]) % self.q

    def output_error(self, ev, B):
        """N by B matrix of output errors mod q."""
        col, row, s, d, level = ev
        e = np.zeros((self.N, B), dtype=np.int64)
        np.add.at(e, (row, col), self.values(s, d, level))
        return e % self.q


def matches_crossbar(model, seed, tau, x):
    """Output error of the batch against the converter-level model, column by column."""
    xb = PCMCrossbar(model.slices, model.cell_bits, model.q, nu_mean=model.nu_mean,
                     nu_std=model.nu_std, seed=seed)
    e = model.output_error(model.run(model.residuals(model.instance(seed), tau), x), x.shape[1])
    for k in range(x.shape[1]):
        y = xb.cim_ntt(x[:, k], model.adc_bits, t=tau, dac_bits=model.dac_bits)
        if not np.array_equal((y - model.W @ x[:, k]) % model.q, e[:, k]):
            return False
    return True
