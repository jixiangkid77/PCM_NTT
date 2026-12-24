"""Plan of E25: the events and the check with device statistics fitted to measurements."""

N, Q = 256, 7681
MODELS = ["hermes1", "hermes2", "pcmlike"]
CELL_BITS = [1, 2]
ROWS = [4, 8, 16, 32, 64, 128, 256]     # rows of the array: size of the sub-transform
TIMES_S = {"0": 0.0, "1 h": 3600.0, "1 day": 86400.0, "30 days": 2592000.0, "1 year": 31536000.0}

# how the converter maps a read conductance to levels (see the protocol)
CALIBRATIONS = ["two-point, population", "two-point, per line", "two-point, 32 reference cells", "per level"]
REFERENCE_CELLS = 32
# part A: events per sub-transform for every size; the other calibrations up to 64 rows
A_INSTANCES, A_BATCH = 24, 256
A_ROWS_OTHER = [4, 8, 16, 32, 64]
# part B: miss probability and verdicts for the sizes with few events
B_ROWS, B_CELL_BITS = [4, 8, 16, 32, 64], 1
B_INSTANCES, B_BATCH = 128, 2048
B_CALIBRATIONS = ["two-point, population", "two-point, per line"]
# part C: fewer than one event per product, with many more instances
C_CASES = [("hermes1", 4), ("hermes2", 8), ("pcmlike", 16)]
C_INSTANCES, C_BATCH = 1536, 1024
CALIBRATION_CELLS = 200_000
SEED = 2500

SMOKE = {"A_INSTANCES": 4, "A_BATCH": 128, "B_INSTANCES": 6, "B_BATCH": 1024, "C_INSTANCES": 12, "C_BATCH": 256}
