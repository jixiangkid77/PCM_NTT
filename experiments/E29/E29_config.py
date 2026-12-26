"""Plan of E29: the whole transform in stages of small arrays, with fitted devices and a check of every sub-transform."""

N, Q = 256, 7681
CELL_BITS = 1                    # E25: only 1-bit cells in small arrays have few events with fitted devices
RADICES = [16, 4]                # 2 stages of 16 x 16 arrays, or 4 stages of 4 x 4
DEVICES = ["hermes1", "hermes2", "pcmlike"]
CALIBRATIONS = ["two-point, population", "two-point, per line"]
# what is done with the outputs of a sub-transform
SCHEMES = ["no check", "s0 alone, recompute", "s1 alone, recompute", "3 references, repair or recompute",
           "4 references, repair or recompute"]
INSTANCES, BATCH = 64, 1024      # one array per stage and instance; transforms per instance and time
SEED, INPUT_SEED = 2900, 291

SMOKE = {"INSTANCES": 2, "BATCH": 128}
