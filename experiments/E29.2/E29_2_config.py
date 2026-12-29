"""Plan of E29.2: the transforms of ML-KEM and ML-DSA in stages of small arrays with fitted devices."""

CELL_BITS, DAC_BITS = 1, 1
# transform: modulus, points, primitive 2n-th root of unity, points of the two stages, input laws, transforms with these
# points in one polynomial (ML-KEM transforms the even and the odd coefficients by themselves)
TRANSFORMS = {
    "ML-KEM": {"q": 3329, "n": 128, "zeta": 17, "stages": (16, 8), "laws": ["CBD(2)", "uniform"], "parts": 2},
    "ML-DSA": {"q": 8380417, "n": 256, "zeta": 1753, "stages": (16, 16), "laws": ["uniform(2)", "uniform"], "parts": 1},
    # the inverse transforms, whose inputs are products of transforms
    "ML-KEM inverse": {"q": 3329, "n": 128, "zeta": 17, "stages": (16, 8), "laws": ["uniform"], "parts": 2, "inverse": True},
    "ML-DSA inverse": {"q": 8380417, "n": 256, "zeta": 1753, "stages": (16, 16), "laws": ["uniform"], "parts": 1, "inverse": True},
}
DEVICES = ["hermes1", "hermes2", "pcmlike"]
CALIBRATIONS = ["two-point, population", "two-point, per line"]
INSTANCES, BATCH = 64, 512                  # one array for each stage and instance; polynomials per instance, law and time
SEED, INPUT_SEED = 2920, 2921

SMOKE = {"INSTANCES": 2, "BATCH": 64}
