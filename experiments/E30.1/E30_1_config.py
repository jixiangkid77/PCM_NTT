"""Plan of E30.1: the circuits and the energy of a code on every digit output in front of the four references."""

N, Q, OMEGA = 256, 7681, 5685

# runs that this experiment reads
E10_1_RUN, E26_1_RUN, E26_2_RUN, E27_2_RUN, E30_RUN = (
    "results/E10.1/20261226_0226", "results/E26.1/20261226_1439", "results/E26.2/20261227_0625", "results/E27.2/20261227_1438",
    "results/E30/20261227_0013")

# the two codes of E30 that are decoded after every digit, with their best constants
FAMILIES = ("AN per digit, best A", "ABN per digit, best A")
# part of E30: rows of the array, bits per cell, and for each code the file of its sizes and the cycles of 10 ns between
# two products of its array in NeuroSim
PARTS = {
    "A": {"rows": 256, "bits": 2, "sizes": ("rtl/E30.1/code_an27.v", "rtl/E30.1/code_abn23x5.v"), "period": (1071, 1041)},
    "B": {"rows": 16, "bits": 1, "sizes": ("rtl/E30.1/code_an67.v", "rtl/E30.1/code_abn79x3.v"), "period": (269, 269)},
}
CLOCK_NS = 10
A_INSTANCES, B_INSTANCES = None, None         # those of E30

# windows of the circuits
FRONT_CASES = {"A": 2, "B": 8}                # products through the decoders in a window
# the products of the windows: the error-free array, and arrays of E30 (instance 0) where errors are many
FRONT_WINDOWS = {"A": (("no wrong decision", None), ("63 t0", 63), ("160 t0", 160)),
                 "B": (("no wrong decision", None), ("hermes2, per line, 1 year", ("hermes2", 1, 4)),
                       ("pcmlike, per line, 1 year", ("pcmlike", 1, 4)))}
REDUCED = 8                                   # products through the reduction in a window
CHECKED = 8                                   # products in a window of the decision, one more before and one after
LONG_PERIOD = 300                             # part B: cycles between two products where two errors are repaired (E26.2)
SEED = 3010

# vectors for the comparison of the circuits with the decisions
ALONE_GAP = 600                               # idle cycles after an output, so that no decision waits
VEC_EACH, NET_PER_SET, STREAM_PER_SET, DEVICE_VECTORS, REDUCE_TESTS = 512, 8, 64, 2000, 512
FLAG_PRODUCTS, NET_PRODUCTS = 72, {"A": 8, "B": 96}      # products with flagged outputs, and products of a set for the netlists
CHAINED = {"A": 128, "B": 1024}               # products of E30 through all three circuits

SMOKE = False
SMOKE_SIZES = {"A_INSTANCES": 1, "B_INSTANCES": 1, "FRONT_CASES": {"A": 1, "B": 2}, "REDUCED": 1, "CHECKED": 2, "VEC_EACH": 16,
               "NET_PER_SET": 1, "STREAM_PER_SET": 2, "DEVICE_VECTORS": 64, "REDUCE_TESTS": 64, "FLAG_PRODUCTS": 6,
               "NET_PRODUCTS": {"A": 1, "B": 4}, "CHAINED": {"A": 4, "B": 32}, "SMOKE": True}
