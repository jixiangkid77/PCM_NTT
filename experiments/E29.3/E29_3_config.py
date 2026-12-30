"""Plan of E29.3: the transforms in stages of E29 and E29.2 with a read noise that is new at every conversion."""

CELL_BITS, DAC_BITS = 1, 1
DEVICES = ["hermes1", "hermes2", "pcmlike"]
# system: input laws; the first four have the arrays and cells of E29 (7681) and E29.2, the last two smaller arrays of their own
SYSTEMS = {"7681, stages of 16": ["uniform"], "7681, stages of 4": ["uniform"],
           "ML-KEM, stages of 16 and 8": ["CBD(2)", "uniform"], "ML-DSA, stages of 16": ["uniform(2)", "uniform"],
           "ML-KEM, stages of 4, 4 and 8": ["CBD(2)", "uniform"], "ML-DSA, stages of 4": ["uniform(2)", "uniform"]}
RADIX = {"7681, stages of 16": 16, "7681, stages of 4": 4}
SMALL = {"ML-KEM, stages of 4, 4 and 8": (4, 4, 8), "ML-DSA, stages of 4": (4, 4, 4, 4)}
# how the converter is set: from the population, or for every line from its own cells, read without noise (the mean of many
# reads) or in one read whose noise the later conversions do not see again
CALIBRATIONS = ["population", "per line, no noise", "per line, one read"]
INSTANCES, BATCH = 64, 128          # devices of E29 and E29.2; transforms (polynomials) per instance, law and time
NOISE_SEED, INPUT_SEED, CELL_SEED = 2930, 2931, 2932

SMOKE = {"INSTANCES": 2, "BATCH": 32}
