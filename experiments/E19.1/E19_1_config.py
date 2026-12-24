"""Plan of E19.1: the miss probability where events leave the alphabet."""

N, Q = 256, 7681
# case: cell bits, bits per input digit, spread of the drift exponent over that of E1
CASES = {"2-bit cells, 1-bit digits": (2, 1, 1), "2-bit cells, 2-bit digits": (2, 2, 1),
         "2-bit cells, 4-bit digits": (2, 4, 1), "3-bit cells, 1-bit digits": (3, 1, 1),
         "4-bit cells, 4-bit digits": (4, 4, 1), "drift spread x 2": (2, 1, 2),
         "drift spread x 4": (2, 1, 4), "drift spread x 8": (2, 1, 8)}
TAUS = [25, 40, 63, 100, 160, 250]
# times before 25 t0 at which the wider geometries still have few events per transform
EARLY = {"2-bit cells, 2-bit digits": [6, 8, 10, 12], "2-bit cells, 4-bit digits": [1.5, 1.8, 2.5, 3],
         "3-bit cells, 1-bit digits": [8, 10, 12, 15], "4-bit cells, 4-bit digits": [1.08, 1.13, 1.2, 1.3]}
K_STRATA = [(1, 1), (2, 2), (3, 5), (6, 9), (10, 14), (15, 19), (20, 49), (50, 99), (100, 299), (300, 999),
            (1000, 10 ** 9)]
R0_INPUTS = 64              # inputs of the comparison with the converter-level model, every case and time
FIRST_SEED = 19100
INSTANCES = 64
BATCH = 2048                # transforms per case, instance and time
INPUT_SEED = 1911

SMOKE = {"INSTANCES": 3, "BATCH": 512, "R0_INPUTS": 4}
