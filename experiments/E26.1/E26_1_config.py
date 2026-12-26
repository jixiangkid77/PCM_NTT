"""Plan of E26.1: the circuits of E26 and the two blocks the check needs beside the array, with their inputs
at the clock edge, simulated with every gate at once and with the delays of their cells."""

# designs: E26 netlists (gated builds), and two new blocks synthesized as in E26
FROM_E26 = {"checker3": ("checker_top", "synth/E26/out/checker3_gated.v"),
            "checker4": ("checker4_top", "synth/E26/out/checker4_gated.v"),
            "ntt": ("ntt_top", "synth/E26/out/ntt_gated.v")}
NEW = {"reduce": ("reduce_fold", ["rtl/E26/clock_gate.v", "rtl/E26.1/reduce_fold.v"]),
       "buffer": ("output_buffer", ["rtl/E26/clock_gate.v", "rtl/E26.1/output_buffer.v"])}

# the array: one copy for the transform mod 7681 with residues (E10.1); its time per transform sets the cadence
E10_1_RUN, ARRAY_CASE = "results/E10.1/20261226_0226", "7681, residue"
CLOCK_NS, VDD = 10, 1.8
PERIOD = 1114                                # cycles per transform: 11 140 ns at 10 ns

# inputs: D ns after the rising edge, with the outputs of the registers that drive them
EDGE_DELAY_NS = {"zero delay": 1.0,          # registers switch one unit after the edge (E26)
                 "cell delays": 0.35}        # clock to output of the output register of the reduction
SENSITIVITY_NS = (0.1, 0.7)                  # cell delays, the windows without error at the cadence of the array

# activity: the windows of E26 (same vectors), and for the new blocks
REDUCE_VALUES, REDUCE_SEED = 2048, 2611      # eight transforms of array outputs, at the cadence of the array
REDUCE_TESTS = 512                           # 34-bit inputs: every single bit, the largest values, and uniform ones
BUFFER_TRANSFORMS, BUFFER_SEED = 8, 2612     # per window, at the cadence of the array

SMOKE = {"FROM_E26": {k: FROM_E26[k] for k in ("checker3", "ntt")},
         "REDUCE_VALUES": 256, "REDUCE_TESTS": 64, "BUFFER_TRANSFORMS": 2}
