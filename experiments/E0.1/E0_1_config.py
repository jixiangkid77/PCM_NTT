"""Plan of E0.1: three collapsing references for the transforms of the lattice standards."""

REFERENCES = 3
CELL_BITS, DAC_BITS = 2, 1
SEED = 101
RANDOM_INPUTS = 200         # inputs of each transform against its butterfly algorithm
SINGLE_VALUES = 4096        # distinct values per coordinate where q is too large for all of them (q > 2^14)
RING_PRODUCTS = 20          # products f g of each ring, against the product in the transform domain
