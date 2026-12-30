"""Plan of E31.3: arrays of 4 rows at other temperatures, with and without a fit of their lines."""

N, Q = 256, 7681
ROWS, CELL_BITS = 4, 1
DEVICES = ["hermes1", "hermes2", "pcmlike"]
INSTANCES, BATCH, CELLS = 512, 2048, 64              # arrays (the first 128 are those of E31.2), products of each array and case, reference
                                                     # cells of each level
TIMES = {"0": 0, "1 day": 2, "1 year": 4}            # position among the times of E25
KELVIN = [-25.0, 0.0, 5.0, 30.0, 60.0]               # the read against 25 degrees C: 0, 25, 30, 55 and 85 degrees C
APART = [-5.0, -2.0, -1.0, 1.0, 2.0, 5.0]            # the reference cells against the array

# (lines, calibration, read, temperature of the read, of the reference cells against the array, offset and gain)
CASES = [("no fit", "", t, k, 0.0, how) for t in TIMES for k in KELVIN for how in ("reference cells", "population")]
CASES += [("no fit", "", t, 30.0, d, "reference cells") for t in TIMES for d in APART]
CASES += [("no fit", "", t, k, 0.0, "reference cells at 25 degrees C") for t in TIMES for k in KELVIN if k]
CASES += [("fit", a, b, k, 0.0, "reference cells") for a, b in (("0", "0"), ("1 day", "1 day"), ("1 day", "1 year")) for k in KELVIN]

G2_CHANGE = 0.05                                     # reference cells beside the array: change of the share delivered right against 25 degrees C

SMOKE = {"INSTANCES": 4}
