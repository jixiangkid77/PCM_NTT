"""Plan of E19.4: drift exponents that neighbouring cells have in common."""

N, Q = 256, 7681
# share of the variance of the exponent that a group of cells has in common; the variance of a cell stays what it was
CASES = [("independent", 0.0), ("output line", 0.1), ("output line", 0.5), ("input line", 0.1), ("input line", 0.5), ("block", 0.1), ("block", 0.5)]
BLOCK = 16                                              # cells on a side of a block; 4 in the arrays of part B

# part A: one array of 256 rows, cells of 2 bits, digits of 1 bit, the drift model of E1
CELL_BITS, DIGIT_BITS = 2, 1
MEANS = [1, 5, 20, 80]                                  # events per transform that the drift scales aim at
INSTANCES, BATCH, CHUNK = 24, 4096, 1024                # inputs for the chances of the lines, and as many others for the misses
SCALE_INPUTS = 24
SCALE_SEED, CELL_SEED, INPUT_SEED = 1940, 1941, 1942
K_STRATA = [(1, 1), (2, 2), (3, 5), (6, 16), (17, 10 ** 9)]

# part B: products of small arrays with the fitted devices, the read noise new at every conversion (E29.3)
B_ROWS, B_DEVICES = [16, 4], ["hermes1", "hermes2", "pcmlike"]
B_CASES = [("independent", 0.0), ("output line", 0.5), ("input line", 0.5), ("block", 0.5)]
B_CALIBRATIONS = ["population", "per line, no noise"]
B_BLOCK, B_INSTANCES, B_BATCH = 4, 128, 1024
B_SEED = 1943
G1_TOLERANCE = 0.10                                     # of the misses over the law of the digits, all cases of part A

SMOKE = {"INSTANCES": 2, "BATCH": 2048, "B_INSTANCES": 4}
