"""Plan of E25.1: the laws of the miss probability on the fitted devices of E25."""

N, Q = 256, 7681
CELL_BITS, DAC_BITS = 1, 1
SEED = 2500                                             # of E25: the same instances and inputs

# parts B and C of E25: label, instances, inputs per instance and time
PARTS = {"B": (128, 2048), "C": (1536, 1024)}
ROWS = [4, 8, 16, 32]                                   # part B, every device and both calibrations
CALIBRATIONS = ["two-point, population", "two-point, per line"]
REFERENCES = 4

K_MAX = 16                                              # laws at every number of events up to this one
CLASSES = [(2, 2), (3, 3), (4, 8), (9, 16), (2, 16), (17, None), (2, None)]
LAW_TO = 50.0                                           # laws for instances and times with at most this mean K
ENUMERATE_TO = 16                                       # rows up to which every input pattern of a digit is taken
PATTERNS = {32: 16384}                                  # drawn patterns for each digit of the larger arrays
HIGH_BITS, JOINT_TO = 4, 8                              # bits of an input that depend on each other; rows up to which their law is taken
JOINT_BY_NUMBER = 4                                     # rows up to which that law is also taken for every number of events
SMALLEST_LAW = 5                                        # a ratio to a law where it expects at least this many
G2_LAW, G2_TOLERANCE = 100, 0.10

SMOKE = {"PARTS": {"B": (4, 2048), "C": (12, 1024)}}
