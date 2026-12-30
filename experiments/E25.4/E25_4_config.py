"""Plan of E25.4: the storage geometries of E25.2 with a read noise that is new at every conversion."""

N, Q = 256, 7681
CELL_BITS, DIGIT_BITS = [1, 2, 3, 4], [1, 2, 4, 8]
DEVICES = ["hermes1", "hermes2", "pcmlike"]
CALIBRATIONS = ["two-point, population", "two-point, per line"]
ROWS = [4, 8]
INSTANCES, BATCH, BLOCK = 64, 2048, 512                 # the first 64 of the 128 instances of E25.2, with their inputs
SEED, PART = 2500, 1                                    # of E25.2: the same cells and inputs
NOISE_SEED = 2540

K_MAX = 16
CLASSES = [(2, 2), (3, 3), (4, 8), (9, 16), (2, None)]
LAW_TO, SMALLEST_COUNT = 50.0, 20                       # laws for instances and times with at most this mean K and at least so many
                                                        # transforms with 2 to 16 events
PATTERNS = 2048                                         # inputs from which the chances of the decisions are taken
LARGEST_LEVEL = 2                                       # the chances of higher levels are added to this one
SMALLEST_CHANCE = 1e-9
SMALLEST_LAW = 5
ENOUGH = 2000                                           # transforms with exactly two events that a geometry needs to be named

SMOKE = {"INSTANCES": 2}
