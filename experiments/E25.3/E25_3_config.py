"""Plan of E25.3: the laws of the miss probability when the read noise is new at every conversion."""

N, Q = 256, 7681
CELL_BITS, DAC_BITS = 1, 1
SEED = 2500                                             # of E25: the same cells and inputs as in its part B
NOISE_SEED = 2530
MODELS = ["hermes1", "hermes2", "pcmlike"]
ROWS = [4, 8, 16, 32]
CALIBRATIONS = ["two-point, population", "two-point, per line"]
INSTANCES, BATCH, BLOCK = 128, 2048, 512

K_MAX = 16
CLASSES = [(2, 2), (3, 3), (4, 8), (9, 16), (2, 16), (17, None), (2, None)]
LAW_TO = 50.0                                           # laws for instances and times with at most this mean K
PATTERNS = {16: 16384, 32: 4096}                        # drawn patterns for the larger arrays; on 4 and 8 rows every pattern is taken
DIGIT_LAW_TO = 4                                        # rows up to which the law with common input bits is taken
SMALLEST_CHANCE = 1e-9                                  # a level of a line below this probability is left out of the laws
SMALLEST_LAW = 5
G2_TOLERANCE = 0.10                                     # of the count over the law with common input bits, 4 rows

SMOKE = {"INSTANCES": 4}
