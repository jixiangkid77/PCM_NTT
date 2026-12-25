"""Plan of E10.1: the array of one transform in NeuroSim, one copy of the matrix, for the transforms and input laws of E28."""

NEUROSIM_COMMIT = "388f421204cd97b0b980f79ce92d4b8c6e4c3d44"      # DNN_NeuroSim_V1.3

# settings of Param.cpp shared by every case (name: value as written in the file); cellBit, the subarray,
# the converter levels and the cell resistances are set per case
COMMON = {"technode": "130", "featuresize": "175e-9", "wireWidth": "175", "memcelltype": "2", "operationmode": "2",
          "numColMuxed": "8", "SARADC": "true", "novelMapping": "false", "pipeline": "false"}
# on resistance of a cell (ohm): 1 / g_max of the device models of src/pcm_ntt/devices.py, or NeuroSim's own
# setting; off = 150 x on, the ratio of NeuroSim's own setting (6 kOhm and 900 kOhm)
R_ON = {"pcmlike": 40e3, "hermes1": 96.62e3, "NeuroSim": 6e3}
OFF_OVER_ON = 150

# case: (name, transform, points, q, presentation, input digits of one run (both passes of a sign split), law of the inputs,
#        one copy of the matrix, bits per cell, cell); "7681/16" and "7681/4" are the stages of 16 and 4 points of E29
CASES = [("7681, residue", "7681", 256, 7681, "residue", 13, "uniform", True, 2, "pcmlike"),
         ("7681, residue, copies as NeuroSim places them", "7681", 256, 7681, "residue", 13, "uniform", False, 2, "pcmlike"),
         ("7681, residue, cell of hermes1", "7681", 256, 7681, "residue", 13, "uniform", True, 2, "hermes1"),
         ("7681, residue, NeuroSim's cell", "7681", 256, 7681, "residue", 13, "uniform", True, 2, "NeuroSim"),
         ("7681, residue, CBD(2)", "7681", 256, 7681, "residue", 13, "CBD(2)", True, 2, "pcmlike"),
         ("7681, sign split, CBD(2)", "7681", 256, 7681, "sign split", 4, "CBD(2)", True, 2, "pcmlike"),
         ("ML-KEM half, residue", "ML-KEM", 128, 3329, "residue", 12, "uniform", True, 2, "pcmlike"),
         ("ML-KEM half, residue, CBD(2)", "ML-KEM", 128, 3329, "residue", 12, "CBD(2)", True, 2, "pcmlike"),
         ("ML-KEM half, sign split, CBD(2)", "ML-KEM", 128, 3329, "sign split", 4, "CBD(2)", True, 2, "pcmlike"),
         ("ML-KEM half, sign split, CBD(3)", "ML-KEM", 128, 3329, "sign split", 4, "CBD(3)", True, 2, "pcmlike"),
         ("ML-DSA, residue", "ML-DSA", 256, 8380417, "residue", 23, "uniform", True, 2, "pcmlike"),
         ("ML-DSA, sign split, uniform(2)", "ML-DSA", 256, 8380417, "sign split", 4, "uniform(2)", True, 2, "pcmlike"),
         ("ML-DSA, sign split, uniform(4)", "ML-DSA", 256, 8380417, "sign split", 6, "uniform(4)", True, 2, "pcmlike"),
         ("ML-DSA, sign split, uniform(2^17)", "ML-DSA", 256, 8380417, "sign split", 36, "uniform(2^17)", True, 2, "pcmlike"),
         ("stage of 16 points of E29, 1-bit cells", "7681/16", 16, 7681, "residue", 13, "uniform", True, 1, "pcmlike"),
         ("stage of 4 points of E29, 1-bit cells", "7681/4", 4, 7681, "residue", 13, "uniform", True, 1, "pcmlike"),
         ("ML-DSA, residue, uniform(2)", "ML-DSA", 256, 8380417, "residue", 23, "uniform(2)", True, 2, "pcmlike")]
INPUTS = 8                  # input vectors per case; the table gives the mean and the range of their energies
# a whole transform: arrays (one per stage) and runs of each array per transform; an ML-KEM transform
# is two halves of 128 points on one array, a transform of E29 one array per stage
PER_TRANSFORM = {"7681": (1, 1), "ML-KEM": (1, 2), "ML-DSA": (1, 1), "7681/16": (2, 16), "7681/4": (4, 64)}
SEED = 1010
SMALLEST_SUBARRAY = 16      # NeuroSim cannot lay out the periphery of a subarray of 4 x 4 or 8 x 8 cells
