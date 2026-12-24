"""The values one converter decision that is wrong by one level adds to an output."""
import numpy as np

from .transform import bit_len


def exponents(cell_bits, dac_bits, q):
    """Exponents e = cell_bits*s + dac_bits*d of the recombination weights 2^e."""
    Kw = -(-bit_len(q) // cell_bits)
    Kx = -(-bit_len(q) // dac_bits)
    return sorted({cell_bits * s + dac_bits * d for s in range(Kw) for d in range(Kx)})


def alphabet(cell_bits, dac_bits, q):
    """A = {+-2^e mod q}, sorted."""
    pos = {pow(2, e, q) for e in exponents(cell_bits, dac_bits, q)}
    return np.array(sorted(pos | {(q - v) % q for v in pos}), dtype=np.int64)
