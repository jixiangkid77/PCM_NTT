"""Plan of E6.5: dependence of the events and the miss probability of complete transforms."""

N, Q = 256, 7681
CELL_BITS, DAC_BITS = 2, 1

FIRST_SEED = 65000          # instances 65000, 65001, ...
INSTANCES = 128
TAUS = [25, 32, 40, 50, 63, 80, 100, 160, 250]
BATCH = 4096                # transforms per instance and time
INPUT_SEED = 651

STRATA = [("1", 1, 1), ("2", 2, 2), ("3-5", 3, 5), ("6-15", 6, 15), ("16+", 16, 10 ** 9)]
LEVEL = 0.01                # of the test of the variance of K in one instance
R0_INPUTS = 256             # inputs of the comparison with the converter-level model
NULL_REPLICATES = 20        # Poisson counts drawn for the size of the variance test

SMOKE = {"INSTANCES": 4, "BATCH": 1024, "R0_INPUTS": 16}
