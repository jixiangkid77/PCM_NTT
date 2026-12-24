"""Bit-sliced phase change memory crossbar with drift, drift compensation and a converter.

A matrix entry is stored as base-2^cell_bits digits, one array per digit, and an
input is applied one base-2^dac_bits digit at a time. Every column sum is divided
by the mean drift factor and rounded to an integer by the converter.
"""
import numpy as np

from .transform import bit_len, stage_matrix

# Mean and spread of the drift exponent used by E1 to E24. They are illustrative.
NU_MEAN, NU_STD = 0.06, 0.0015


def slice_matrix(W, cell_bits, q):
    """Split each entry of W into base-2^cell_bits digits, least significant first."""
    Kw = -(-bit_len(q) // cell_bits)
    mask = (1 << cell_bits) - 1
    return [(W >> (cell_bits * s)) & mask for s in range(Kw)], Kw


def slice_vector(x, dac_bits, q):
    """Split an input into base-2^dac_bits digits, least significant first."""
    Kx = -(-bit_len(q) // dac_bits)
    mask = (1 << dac_bits) - 1
    return [(x >> (dac_bits * t)) & mask for t in range(Kx)], Kx


def required_adc_bits(N, cell_bits, dac_bits):
    """Converter width that resolves the largest column sum of N cells."""
    return bit_len(N * ((1 << dac_bits) - 1) * ((1 << cell_bits) - 1))


class PCMCrossbar:
    """One programmed instance: a drift exponent per cell, drawn once from `seed`."""

    def __init__(self, Wslices, cell_bits, q, nu_mean=NU_MEAN, nu_std=0.0,
                 prog_sigma=0.0, read_sigma=0.0, seed=0):
        self.Ws = Wslices
        self.cell_bits = cell_bits
        self.q = q
        self.nu_mean = nu_mean
        rng = np.random.default_rng(seed)
        self.nu = [nu_mean + nu_std * rng.standard_normal(w.shape) for w in Wslices]
        self.prog_err = [prog_sigma * rng.standard_normal(w.shape) for w in Wslices]
        self.read_sigma = read_sigma
        self.rng = rng

    def analog_partial(self, xt_step, s, t, adc_bits, t0=1.0):
        """Integer column sums of one input digit on slice s at time t."""
        if t > t0:
            drift = (t / t0) ** (-self.nu[s])
            d_mean = (t / t0) ** (-self.nu_mean)
        else:
            drift = np.ones_like(self.nu[s])
            d_mean = 1.0
        Wt = (self.Ws[s] + self.prog_err[s]) * drift
        raw = Wt @ xt_step.astype(float)
        if self.read_sigma > 0:
            raw = raw + self.read_sigma * self.rng.standard_normal(raw.shape)
        raw = raw / d_mean
        levels = (1 << adc_bits) - 1
        return np.clip(np.rint(raw).astype(np.int64), 0, levels)

    def cim_ntt(self, x, adc_bits, t=1.0, dac_bits=1):
        """The whole product in one analog step per digit pair, recombined mod q."""
        xsteps, Kx = slice_vector(x, dac_bits, self.q)
        acc = np.zeros(x.shape[0], dtype=np.int64)
        for s in range(len(self.Ws)):
            for tstep in range(Kx):
                part = self.analog_partial(xsteps[tstep], s, t, adc_bits)
                acc += part << (self.cell_bits * s + dac_bits * tstep)
        return acc % self.q


class StagedCrossbar:
    """One array holding the r by r matrix of a stage, sliced like the full matrix."""

    def __init__(self, r, q, omega, N, cell_bits=2, dac_bits=1, **kw):
        self.r, self.q, self.cell_bits, self.dac_bits = r, q, cell_bits, dac_bits
        self.slices, self.Kw = slice_matrix(stage_matrix(r, q, omega, N), cell_bits, q)
        self.core = PCMCrossbar(self.slices, cell_bits, q, **kw)
        self.adc = required_adc_bits(r, cell_bits, dac_bits)

    def mvm(self, x, t=1.0):
        """One r-point sub-transform through the array."""
        xs, Kx = slice_vector(x, self.dac_bits, self.q)
        acc = np.zeros(self.r, dtype=np.int64)
        for s in range(len(self.slices)):
            for d in range(Kx):
                acc += self.core.analog_partial(xs[d], s, t, self.adc) \
                       << (self.cell_bits * s + self.dac_bits * d)
        return acc % self.q


def staged_ntt(x, r, q, omega, N, xb, t=1.0):
    """Decimation in time with log_r(N) stages; twiddle factors are digital."""
    stages = int(round(np.log(N) / np.log(r)))
    assert r ** stages == N, "r must be an exact root of N"
    rev = np.zeros(N, dtype=np.int64)
    for i in range(N):
        k, acc = i, 0
        for _ in range(stages):
            acc = acc * r + k % r
            k //= r
        rev[i] = acc
    v = x.astype(np.int64)[rev]
    m = 1
    for st in range(stages):
        for k in range(0, N, m * r):
            for j in range(m):
                blk = np.array([v[k + j + m * a] for a in range(r)], dtype=np.int64)
                if st > 0:
                    blk = np.array([blk[a] * pow(omega, (N // (m * r)) * a * j % N, q) % q
                                    for a in range(r)], dtype=np.int64)
                out = xb.mvm(blk, t=t)
                for a in range(r):
                    v[k + j + m * a] = out[a]
        m *= r
    return v % q
