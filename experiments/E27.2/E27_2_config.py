"""Plan of E27.2: rule 5 without the pairs of equal values half a turn apart (rule 7): what it gives up, what it
stops, and its circuit."""

N, Q, OMEGA = 256, 7681, 5685
ML_KEM, ML_DSA = 3329, 8380417
STAGES = [16, 4]                             # points of a stage mod 7681, 1-bit cells (E29)

# runs that this experiment reads
E31_RUN, E27_RUN, E28_RUN, E29_RUN, E26_RUN, E26_1_RUN, E26_2_RUN, E10_1_RUN = (
    "results/E31/20261227_0327", "results/E27/20261225_0902", "results/E28/20261226_0046", "results/E29/20261225_2249",
    "results/E26/20261225_1425", "results/E26.1/20261226_1439", "results/E26.2/20261227_0625", "results/E10.1/20261226_0226")
RULE_5 = "4 references, two errors in A"     # its name in E27
RULE_5_OF_E28 = 5                            # and its place among the decoders of E28

INSTANCES, STAGED_INSTANCES = None, None     # those of E27 and of E29

# circuits: vectors of the decision unit, and complete outputs for the netlists
EVEN_ANY, EVEN_SEED = 512, 2721              # each kind of syndromes with s1 = s3 = 0 beside the pairs with values in A
LINE_VECTORS = 2000                          # outputs of a failed input line that rule 5 repairs, at most
STREAM_PER_SET, NET_PER_SET = 48, 8          # complete outputs of every set through the RTL and through the netlists
WINDOW_SEED = 2722                           # the window of pairs of equal values half a turn apart
OUT_NAME = {256: "256 points", 16: "16 points"}

SMOKE = False
SMOKE_SIZES = {"INSTANCES": 2, "STAGED_INSTANCES": 2, "EVEN_ANY": 16, "LINE_VECTORS": 64, "STREAM_PER_SET": 2, "NET_PER_SET": 1,
               "SMOKE": True}
