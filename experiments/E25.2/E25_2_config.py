"""Plan of E25.2: the storage geometries of E7 on the fitted devices of E25."""

N, Q = 256, 7681
CELL_BITS, DIGIT_BITS = [1, 2, 3, 4], [1, 2, 4, 8]      # the sixteen geometries of E7
DEVICES = ["hermes1", "hermes2", "pcmlike"]
CALIBRATIONS = ["two-point, population", "two-point, per line"]
ROWS = [4, 8]                                           # the sizes on which cells of two bits have few events (E25)
INSTANCES, BATCH = 128, 2048                            # one-bit cells: the instances of E25.1, part B
SEED, PART = 2500, 1                                    # of E25, part B
REFERENCES = 4

K_MAX = 16                                              # laws at every number of events up to this one
CLASSES = [(2, 2), (3, 3), (4, 8), (9, 16), (2, None)]
LAW_TO = 50.0                                           # laws for instances and times with at most this mean K
ENUMERATE_TO = 1 << 16                                  # input patterns of a digit up to which all are taken
PATTERNS = 1 << 16                                      # drawn patterns for each digit beyond that
SMALLEST_LAW = 5                                        # a ratio to a law where it expects at least this many
G2_TOLERANCE = 0.10

SMOKE = {"INSTANCES": 2}
