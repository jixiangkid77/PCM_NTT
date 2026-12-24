"""Plan of E7.1: when the miss probability has converged to 1/q, for storage geometries and moduli."""

Q = 7681
MODULI = [("ML-KEM", 3329), ("this work", 7681), ("Falcon", 12289), ("ML-DSA", 8380417)]
GEOMETRIES = [(c, d) for c in (1, 2, 3, 4) for d in (1, 2, 4, 8)]
TOLERANCES = [0.10, 0.01]
K_MAX = 400
K_SHOWN = [2, 3, 4, 8, 16, 24, 32, 64]

N = 256
WEIGHTS = [4, 6, 10]        # wrong coefficients in the simulated part
SAMPLES = 200_000_000       # outputs per weight
CHUNK = 4_000_000
SEED = 711
DISPERSIONS = [1, 2]        # variance over mean of K: Poisson, and twice as wide

SMOKE = {"SAMPLES": 8_000_000}
