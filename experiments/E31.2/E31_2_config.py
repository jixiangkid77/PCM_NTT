"""Plan of E31.2: how long a calibration of the converter lasts, and what reference cells and the read noise change in it."""

N, Q = 256, 7681
ROWS, CELL_BITS = [16, 8], 1
DEVICES = ["hermes1", "hermes2", "pcmlike"]
INSTANCES, BATCH = 128, 2048                         # 16 rows: arrays and inputs of E31.1; products of each instance and case
TIMES = {"0": 0, "1 h": 1, "1 day": 2, "30 days": 3, "1 year": 4}          # position among the times of E25

# the read noise of a cell: the same draw at the calibration and at the read (as in E25), or another draw at the read
NOISE = ["kept", "new"]
REFERENCE_CELLS = [1, 16, 64, 256]
LINES = ["none", *[f"{k} reference cells" for k in REFERENCE_CELLS], "known"]    # every line calibrated, one factor at the read
ARRAY = ["64 reference cells of each level", "256 reference cells of each level", "population"]    # no line calibrated
# calibration of every line at one time and 25 degrees C, read at the same or a later time, so many kelvin warmer
SAME_TIME = [(t, t, dt) for t in ("0", "1 day", "1 year") for dt in (0.0, 5.0, 30.0)]
LATER = [(a, b, 0.0) for a, b in (("0", "1 h"), ("0", "1 day"), ("1 h", "1 day"), ("1 day", "30 days"), ("1 day", "1 year"),
                                  ("30 days", "1 year"))]
BOTH = [("1 day", "30 days", 5.0), ("1 day", "1 year", 30.0)]
READS = SAME_TIME + LATER + BOTH
CASES = [(a, b, dt, noise, f) for a, b, dt in READS for noise in NOISE
         for f in (LINES if (a, dt) != (b, 0.0) or noise == "new" else ["none"])]
CASES += [("", b, dt, "new", f) for b, dt in dict.fromkeys((b, dt) for _, b, dt in READS) for f in ARRAY]

SEED = 3120                                          # reference cells and the new read noise
E31_1_RUN = "results/E31.1/20261227_1550"
G2_GOOD, G2_LOSS = 0.9, 0.01

SMOKE = {"INSTANCES": 4}
