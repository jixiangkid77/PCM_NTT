"""Plan of E28: the events and the check with the input laws of the lattice standards."""

CELL_BITS, DAC_BITS = 2, 1

# transform: (q, points); the matrices are those of E0.1, outputs in the order of the standard
TRANSFORMS = {"7681": (7681, 256), "ML-KEM": (3329, 128), "ML-DSA": (8380417, 256)}
# input laws of each transform; uniform is the law of E1 to E27
LAWS = {"7681": ["uniform", "CBD(2)", "CBD(3)"],
        "ML-KEM": ["uniform", "CBD(2)", "CBD(3)"],
        "ML-DSA": ["uniform", "uniform(2)", "uniform(4)", "uniform(2^17)", "uniform(2^19)"]}
REPRESENTATIONS = ["residue", "sign split"]

# times since programming (t0): a log grid; each case takes the times at which a pilot instance has a
# mean K from 0.01 to 200, and one more time below
GRID = [25, 40, 63, 100, 160, 250, 400, 630, 1000, 1600, 2500, 4000, 6300, 10000, 16000, 25000, 40000, 63000, 100000]
PILOT_SEED, PILOT_INPUTS, PILOT_RANGE = 28999, 256, (0.01, 200)
INSTANCES = {"7681": 64, "ML-KEM": 64, "ML-DSA": 32}
BATCH = {"7681": 2048, "ML-KEM": 2048, "ML-DSA": 1024}
FIRST_SEED, INPUT_SEED, BOOT_SEED = 28000, 281, 282
R0_INPUTS = 4                 # inputs per case and time compared with the converter-level model

SMOKE = {"INSTANCES": {"7681": 2, "ML-KEM": 2, "ML-DSA": 1}, "BATCH": {"7681": 256, "ML-KEM": 256, "ML-DSA": 128},
         "GRID": [63, 250, 1000, 4000, 16000], "PILOT_INPUTS": 64, "R0_INPUTS": 1}
