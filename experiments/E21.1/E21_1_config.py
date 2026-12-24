"""Plan of E21.1: the verdict of the check against the true error."""

N, Q = 256, 7681
CELL_BITS, DAC_BITS = 2, 1

# transforms through the crossbar model
FIRST_SEED = 21100          # instances 21100, 21101, ...
INSTANCES = 256
TAUS = [25, 40, 63, 100, 160, 250]
BATCH = 4096                # transforms per instance and time
INPUT_SEED = 211

# RTL vectors
VEC_PER_CLASS = 300         # per weight class and verdict, from the transforms
VEC_ZERO_S0 = 2000          # wrong outputs whose s0 is 0, from the transforms
VEC_SINGLE = 1024           # one wrong coefficient, every coordinate four times
VEC_PARTIAL = 256           # s0 = 0 with exactly one of s1, s2 nonzero, each kind
VEC_RANDOM = 1024           # uniform syndromes
VEC_SEED = 212
CHAIN_CASES = 60            # complete outputs through the whole checker
CHAIN_SEED = 213

CLOCK_NS = 10
HEADER_LINES = [0, 6, 12, 18, 24, 30]   # length of one file header, for the spread of the area
WEIGHT_CLASSES = [("0", 0, 0), ("1", 1, 1), ("2", 2, 2), ("3", 3, 3),
                  ("4-9", 4, 9), ("10+", 10, 256)]

SMOKE = {"INSTANCES": 4, "BATCH": 512, "VEC_PER_CLASS": 20, "VEC_ZERO_S0": 100,
         "CHAIN_CASES": 12, "HEADER_LINES": [0, 18]}
