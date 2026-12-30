"""Plan of E7.2: how many events it takes until the misses of one reference reach 1/q, with the values and lines of a device."""

N, Q = 256, 7681
GEOMETRIES = [(c, d) for c in (1, 2, 3, 4) for d in (1, 2, 4, 8)]       # cell bits and digit bits of E7.1
# events per transform that the drift scales aim at; the second list where equal values need more than 20 events (E7.1)
MEANS, MEANS_WIDE = [5, 10, 14, 20, 28, 40, 80], [10, 20, 40, 80, 113, 160, 226, 320, 452, 640]
WIDE = [(3, 8), (4, 4), (4, 8)]
INSTANCES, BATCH, CHUNK = 16, 2048, 1024                                # inputs in which the misses are counted
FIRST_INPUTS = {1: 2048, 2: 4096, 4: 8192, 8: 16384}                    # other inputs, for the chances and the digits, by the digit bits
TOLERANCES = [0.10, 0.01]
K_TOP = 1200                                                            # largest number of events in the laws of the values
SCALE_SEED, FIRST_SEED, INPUT_SEED = 720, 7200, 721
SCALE_INPUTS = 24

# E7_2_counts.py: misses counted with many more inputs for digits of 8 bits, whose events all come from one digit
COUNT_MEANS = {1: [10, 14, 20, 28, 40, 80], 2: [20, 40, 80, 160], 3: [40, 80, 160, 226, 320], 4: [80, 160, 320, 452, 640]}   # by cell bits
COUNT_INPUTS, COUNT_SEED = 262144, 722

# fitted devices, from the records of E25.1 and E25.2: classes of the mean number of events of an array at one time
G1_TOLERANCE = 0.10                                                     # of the misses over the law of the digits, all geometries
SPREAD_WRONG = 200                                                      # wrong outputs that an instance of E21.1 needs to be compared
CLASSES = [(1, 5), (5, 10), (10, 20), (20, 40), (40, 80), (80, 160), (160, 10 ** 9)]

SMOKE = {"COUNT_INPUTS": 4096, "INSTANCES": 2, "GEOMETRIES": [(2, 1), (4, 8)], "BATCH": 2048}
