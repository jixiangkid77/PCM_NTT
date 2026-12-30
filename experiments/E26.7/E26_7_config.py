"""Plan of E26.7: the checks for stages of ML-KEM and ML-DSA, and the check of the first output against the inputs."""

# standard: modulus, bits of a coefficient (and digits of an input), primitive 2n-th root of unity zeta, points n, clock in ns,
# clock that abc maps for
STANDARDS = {
    "7681": {"q": 7681, "bits": 13, "root": 5685, "n": 256, "clock_ns": 10, "map_ns": 8},             # root: omega, of order n
    "ML-KEM": {"q": 3329, "bits": 12, "root": 17, "n": 128, "clock_ns": 10, "map_ns": 8},
    "ML-DSA": {"q": 8380417, "bits": 23, "root": 1753, "n": 256, "clock_ns": 15, "map_ns": 12.5},
}
# stage: standard, points, first stage of the negacyclic transform (g_i = zeta^(n/points (2i + 1))) or a cyclic one
STAGES = {
    "q7681_16": ("7681", 16, False),
    "kem16": ("ML-KEM", 16, True), "kem8": ("ML-KEM", 8, False), "kem4": ("ML-KEM", 4, True), "kem4c": ("ML-KEM", 4, False),
    "dsa16": ("ML-DSA", 16, True), "dsa16c": ("ML-DSA", 16, False), "dsa4": ("ML-DSA", 4, True), "dsa4c": ("ML-DSA", 4, False),
}

# time of a sub-transform in the arrays of E10.1 for each input digit of 7681 (13 digits), by the rows of the array
DIGIT_NS = {16: 43986 / 16 / 13, 8: 43986 / 16 / 13, 4: 1758.4 / 13}
WHOLE_PERIOD = 1114                          # cycles of a transform of 256 points in one array (11 140 ns, E10.1)
KINDS = {4: 5, 8: 6, 16: 6}                  # the first so many kinds of output of E26.2: eight wrong coefficients need 8 points
WAYS = ["detector", "trial"]                 # no repair, repair of one by trial
VEC_EACH = 512                               # vectors of each set of decisions, as in E26.2
ROW_CASES, ROW_SEED = 64, 2671               # right transforms for the comparison with the inputs, and as many with a dead input line
ROW_WINDOW = 8

# one polynomial in stages: how many sub-transforms of each stage (ML-KEM transforms its even and its odd coefficients)
PLANS = {
    "ML-KEM": {"16 x 8": {"kem16": 16, "kem8": 32}, "4 x 4 x 8": {"kem4": 64, "kem4c": 64, "kem8": 32}},
    "ML-DSA": {"16 x 16": {"dsa16": 16, "dsa16c": 16}, "4 x 4 x 4 x 4": {"dsa4": 64, "dsa4c": 192}},
}
E26_1_RUN, E26_2_RUN, E26_6_RUN = "results/E26.1/20261226_1439", "results/E26.2/20261227_0625", "results/E26.6/20261230_1358"

SMOKE = {"STAGES": {"kem4": ("ML-KEM", 4, True), "dsa4": ("ML-DSA", 4, True)}, "VEC_EACH": 16, "ROW_CASES": 8}
