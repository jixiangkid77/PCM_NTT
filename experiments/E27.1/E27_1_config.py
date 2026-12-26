"""Plan of E27.1: exact counts of the check for the standard transforms, smaller arrays and other moduli."""

CELL_BITS, DAC_BITS = 2, 1
Q, N = 7681, 256
ML_KEM, ML_DSA = 3329, 8380417

ARRAYS = [8, 16, 32, 64, 128]           # points of a stage mod 7681; 4 points have no five coordinates
MODULI_BELOW = 1 << 15                  # primes q with 256 | q - 1 for the cyclic transform of 256 points
WIDER = [25, 26, 27]                    # largest exponent instead of 24, q = 7681

# triples of the counts decoded by rule 0 (three references) and rule 5 (four), as a control
CONTROL_TRIPLES, CONTROL_SEED = 200_000, 27101

EXHAUSTIVE = [8, 16]                    # every triple with values in A decoded by three references

# wrong repairs of the small arrays of E25 where events are few: its instances again, and new ones
MEAN_K = 30                             # cases and times of E25 with a mean K of 30 or less
E25_ROWS = [8, 16, 32, 64]
NEW_FACTOR = 5                          # new instances: five times those of E25
SURROGATES, SURROGATE_SEED = 20, 27102

SMOKE = {"ARRAYS": [8, 16, 32], "MODULI_BELOW": 4000, "WIDER": [], "CONTROL_TRIPLES": 20_000,
         "E25_ROWS": [8], "NEW_FACTOR": 1, "SURROGATES": 2}
