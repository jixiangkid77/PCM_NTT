"""Plan of E27: decoding with the alphabet, and a fourth reference."""

N, Q = 256, 7681
CELL_BITS, DAC_BITS = 2, 1

# the transforms of E21.1: same instances, inputs and times, so the same outputs
FIRST_SEED = 21100
INSTANCES = 256
TAUS = [25, 40, 63, 100, 160, 250]
BATCH = 4096
INPUT_SEED = 211

PAIR_SAMPLE, PAIR_SEED = 100_000, 2701     # pairs with values in A decoded by rule 2, besides every ambiguous one
BOOT_SEED = 2702                           # bootstrap over instances
WEIGHT_CLASSES = [("0", 0, 0), ("1", 1, 1), ("2", 2, 2), ("3", 3, 3), ("4-9", 4, 9), ("10+", 10, 256)]

SMOKE = {"INSTANCES": 4, "BATCH": 512}
