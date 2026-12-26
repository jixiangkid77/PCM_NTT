"""Plan of E6.6: zero sums by the number of events, the law of that number, and one check alone."""

N, Q = 256, 7681
CELL_BITS, DAC_BITS = 2, 1

# transforms already simulated: records of the last formal run of each
SETS = [("E6.5", 65000, 128), ("E21.1", 21100, 256)]        # experiment, first seed, instances
BATCH = 4096                                                # transforms per instance and time in both

# numbers of events: one by one, then in classes
COUNTS = [(k, k) for k in range(1, 17)] + [(17, 20), (21, 24), (25, 32), (33, 48), (49, 64), (65, 10 ** 6)]
POOLED = [(2, 16), (3, 16), (4, 16), (5, 16), (17, 10 ** 6), (2, 10 ** 6), (3, 10 ** 6)]
BY_TIME = [(2, 2), (3, 4), (5, 8)]
DECISIONS_TO = 16           # the law with the probability of every decision, up to this number of events
SMALLEST_LAW = 5            # a ratio to a law is given where the law expects at least this many zero sums

LEVEL = 0.01                # of the test of the counts of one instance
SMALLEST_EXPECTED = 5       # classes of the test hold at least this expected number
NULL_REPLICATES = 2000      # sets of Poisson counts with the same means
NULL_SEED = 661
TAIL = 1e-3                 # the tail beyond which the Poisson law leaves at most this share

# one linear check alone
REFERENCES = 4
TOLERANCES = [0.10, 0.01]
K_MAX = 120
G5_REFERENCES = (1, 2)      # weighted references recorded in every data set
ALLOCATIONS = 4000          # random allocations of the missed pairs to the instances
E28_CASES = {"7681": 28000, "ML-KEM": 29000, "ML-DSA": 30000}  # uniform inputs as residues: first seed
E28_INSTANCES = {"7681": 64, "ML-KEM": 64, "ML-DSA": 32}

SMOKE = {"INSTANCES_USED": 6, "NULL_REPLICATES": 10, "ALLOCATIONS": 100}
INSTANCES_USED = None       # all
