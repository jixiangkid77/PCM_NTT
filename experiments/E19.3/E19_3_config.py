"""Plan of E19.3: the law of the lines with chances from other inputs than those of the misses."""

N, Q = 256, 7681
# case of E19.2: times in t0, transforms for the chances of the lines, transforms for the misses
CASES = {"4-bit cells, 8-bit digits": ([1.005, 1.006, 1.007, 1.008, 1.01, 1.012], 16384, 16384),
         "2-bit cells, 1-bit digits": ([40, 63, 100], 32768, 32768)}
GEOMETRY = {"4-bit cells, 8-bit digits": (4, 8), "2-bit cells, 1-bit digits": (2, 1)}
INSTANCES, CHUNK = 64, 4096                    # the devices of E19.2
K_STRATA = [(1, 1), (2, 2), (3, 5), (6, 9), (10, 14), (15, 19), (20, 29), (30, 49), (50, 74), (75, 99), (100, 149), (150, 10 ** 9)]
K_MAX = 149                                    # transforms with more events are counted but not compared with the law
FIRST_SEED, INPUT_SEED = 19200, 1931
G1_RANGE = (0.95, 1.05)                        # count over law, both references and all numbers of events together, in both cases

SMOKE = {"INSTANCES": 4, "CASES": {k: (t, 4096, 4096) for k, (t, _, _) in CASES.items()}}
