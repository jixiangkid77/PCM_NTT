"""Plan of E19.2: is 1/q the miss probability outside the alphabet, for every configuration by itself."""

N, Q = 256, 7681

# ---- part A: one array of 256 rows, configurations whose events leave the alphabet
# case: cell bits, bits per input digit, spread of the drift exponent over that of E1
CASES = {"2-bit cells, 2-bit digits": (2, 2, 1), "2-bit cells, 4-bit digits": (2, 4, 1), "3-bit cells, 1-bit digits": (3, 1, 1),
         "4-bit cells, 4-bit digits": (4, 4, 1), "4-bit cells, 8-bit digits": (4, 8, 1), "drift spread x 2": (2, 1, 2),
         "drift spread x 4": (2, 1, 4), "drift spread x 8": (2, 1, 8)}
TAUS = [25, 63, 250]                    # at these times E19.1 has 100 events or more in every transform
INSTANCES, BATCH, CHUNK = 64, 16384, 2048
# times with few events for the geometry that E19.1 does not have
EARLY = {"4-bit cells, 8-bit digits": [1.005, 1.006, 1.007, 1.008, 1.01, 1.012, 1.02, 1.05]}
EARLY_BATCH = 4096
K_STRATA = [(1, 1), (2, 2), (3, 5), (6, 9), (10, 14), (15, 19), (20, 29), (30, 49), (50, 74), (75, 99), (100, 149), (150, 299),
            (300, 999), (1000, 10 ** 9)]
TOLERANCE_ALL, TOLERANCE_ONE = 0.03, 0.20       # of q x rate: the 256 references together, and s0 alone

# ---- part B: the transform in stages on fitted devices, checked at the last output only
RADICES = [16, 4]                       # the arrays, instances and inputs of E29
B_INSTANCES = 64
B_REFERENCES = 4
SEEN = [(0, 0), (1, 1), (2, 2), (3, 5), (6, 9), (10, 19), (20, 49), (50, 10 ** 9)]
COUNTED_RADICES = [2, 4, 16]

R0_INPUTS = 64
FIRST_SEED, INPUT_SEED = 19200, 1921

SMOKE = {"INSTANCES": 4, "BATCH": 2048, "EARLY_BATCH": 1024, "B_INSTANCES": 3, "R0_INPUTS": 4}
