"""Plan of E26.2: the check of a transform in stages, two output buffers, and small signed inputs, with the flow of
E26.1: inputs at the clock edge, every gate at once and with the delays of the cells."""

N, Q, OMEGA = 256, 7681, 5685
POINTS = 16                                  # a sub-transform of the stages of E29 (radix 16)
CLOCK_NS, VDD = 10, 1.8
EDGE_DELAY_NS = {"zero delay": 1.0, "cell delays": 0.35}      # as in E26.1

# runs that this experiment reads
E10_1_RUN, E26_RUN, E26_1_RUN, E29_RUN, E5_1_RUN = (
    "results/E10.1/20261226_0226", "results/E26/20261225_1425", "results/E26.1/20261226_1439",
    "results/E29/20261225_2249", "results/E5.1/20261224_2157")
STAGE_CASE = "stage of 16 points of E29, 1-bit cells"
ARRAYS = {"one copy": "7681, residue", "copies": "7681, residue, copies as NeuroSim places them",
          "sign split, CBD(2)": "7681, sign split, CBD(2)", "stage of 16 points": STAGE_CASE}

# windows: outputs of one kind, in steady state
STAGE_PERIOD = 275                           # cycles between two sub-transforms of a stage (43 986 ns / 16)
LONG_PERIOD = 300                            # the same where the decision itself takes longer than that: two errors to repair
CHECKED = 8                                  # sub-transforms in a window, one more before it and one after it
KIND_SEED = 2621
RECOMPUTED, RECOMPUTE_SEED = 16, 2622        # sub-transforms computed again, back to back and one every period
BUFFERED, BUFFER_SEED = 8, 2623
PAIR_PERIODS = {672: (0, 2), 720: (0,)}      # cycles per transform, copies (6715.9 ns) and sign split (7204.1 ns): repairs
PAIR_TRANSFORMS = 4                          # two for each of the two buffers
VERDICT = 256 + 533                          # cycles from the first output to the longest verdict (E26, four references)
SPLIT_PERIOD, SPLIT_SEED, NTT_SEED = 720, 2624, 2625
NTT_LAWS, NTT_TRANSFORMS = ["CBD(2)", "CBD(3)"], 4

# vectors for the decisions of the checks of 16 points
VEC_SINGLE, VEC_EACH, VEC_SEED = 16 * 50, 512, 2626           # every coordinate and value of A; the other sets
DEVICE_OUTPUTS, DEVICE_INSTANCES = 512, 4                     # sub-transforms of the devices of E29, wrong ones
NET_PER_SET = 24                                              # vectors of each set for the netlists
ALONE_GAP = 600                                               # idle cycles after an output, so that no decision waits

SMOKE = {"CHECKED": 2, "RECOMPUTED": 2, "BUFFERED": 2, "PAIR_PERIODS": {672: (0,)}, "PAIR_TRANSFORMS": 2,
         "NTT_LAWS": ["CBD(2)"], "NTT_TRANSFORMS": 1,
         "VEC_EACH": 16, "DEVICE_OUTPUTS": 32, "DEVICE_INSTANCES": 1, "NET_PER_SET": 3}
