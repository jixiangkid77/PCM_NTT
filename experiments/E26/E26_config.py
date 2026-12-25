"""Plan of E26: the check in one pass beside the array, with three and with four references, and a digital
transform under the same flow."""

N, Q, OMEGA = 256, 7681, 5685
CELL_BITS, DAC_BITS = 2, 1

# transforms through the crossbar model, for the vectors
FIRST_SEED = 26100          # instances 26100, 26101, ...
INSTANCES = 8
TAUS = [25, 40, 63, 100, 160, 250]
BATCH = 4096                # transforms per instance and time
INPUT_SEED = 261

# syndromes for the decision; each becomes a complete output with the same syndromes
VEC_PER_CLASS = 300         # per weight class and verdict, from the transforms
VEC_ZERO_S0 = 1000          # wrong outputs whose s0 is 0, from the transforms
VEC_SINGLE = 1024           # one wrong coefficient, every coordinate four times
VEC_PARTIAL = 256           # s0 = 0 with exactly one of s1, s2 nonzero, each kind
VEC_RANDOM = 1024           # uniform syndromes
VEC_PAIRS = 512             # four references: two and three wrong coefficients of each kind
VEC_CORNER = 256            # syndromes for branches that the transforms reach seldom
VEC_SEED = 262
DRIFT_OUTPUTS = 512         # complete outputs of the crossbar model, wrong ones
DRIFT_CORRECT = 64          # and right ones
DRIFT_SEED = 263
NET_PER_SET = 32            # the netlists: vectors spread evenly over each set
NET_DRIFT_WRONG = 48        # and over the wrong and the right outputs of the crossbar model
NET_DRIFT_RIGHT = 16

# cadence of the outputs: (cycles per coefficient, idle cycles after a transform)
FAST = (1, 0)               # one coefficient each cycle, transforms back to back
SLOW = (1, 524)             # the array completes a transform every 781 cycles (its read time);
                            # its outputs are read one per cycle: 1 + 256 + 524 = 781
ARRAY_CSV = "results/E10/20261224_2206/array.csv"
CONVERTER = "sar"
E21_IMPLEMENTATION = "results/E21.1/20261224_2311/implementation.csv"
E21_WEIGHTS = "results/E21.1/20261224_2311/by_weight.csv"   # outputs by number of wrong coefficients
E21_NETLIST = "synth/E21.1/out/protection_all.v"           # for the clock net of that checker

# the digital transform
NTT_CASES = 12
NTT_SEED = 264

# activity for the power
POWER_TRANSFORMS = 8        # transforms of one kind per window of the checker, in steady state:
                            # one transform before the window and one after it are also sent
NTT_POWER = 4               # transforms per window of the digital transform
IDLE_CYCLES = 1000
POWER_SEED = 265
CLOCK_NS = 10
VDD = 1.8                   # for the clock net from the input pin, which the power report leaves out
ABC_DRIVE, ABC_LOAD = "sky130_fd_sc_hd__inv_2", 0.0176      # inputs and outputs for buffering and sizing (pF)

WEIGHT_CLASSES = [("0", 0, 0), ("1", 1, 1), ("2", 2, 2), ("3", 3, 3),
                  ("4-9", 4, 9), ("10+", 10, 256)]

SMOKE = {"INSTANCES": 2, "BATCH": 512, "VEC_PER_CLASS": 10, "VEC_ZERO_S0": 50, "VEC_SINGLE": 256,
         "VEC_PARTIAL": 16, "VEC_RANDOM": 64, "VEC_PAIRS": 16, "DRIFT_OUTPUTS": 32, "DRIFT_CORRECT": 8,
         "VEC_CORNER": 16, "NET_PER_SET": 4, "NET_DRIFT_WRONG": 8, "NET_DRIFT_RIGHT": 4,
         "NTT_CASES": 3, "POWER_TRANSFORMS": 2, "NTT_POWER": 1, "IDLE_CYCLES": 100}
