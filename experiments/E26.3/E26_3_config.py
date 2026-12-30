"""Plan of E26.3: the circuits of E26 to E27.2 placed and routed, with their clock trees and wires."""

CLOCK_NS, VDD = 10, 1.8
INPUT_NS = 0.35                              # inputs change this long after the clock edge, as in E26.1

# one floorplan and one set of settings for every circuit
UTILIZATION, DENSITY = 30, 0.5               # percent of the core that the cells fill; target of the placement
ROUTING = {"signal": "met1-met5", "clock": "met3-met5", "adjustment": 0.3}
ITERATIONS = 64                              # passes of the detailed router at most
GATE_DRIVES = 20                             # flip-flops that a clock gate drives without a tree of its own
# hold slack that the repair aims at: more than the negative hold times of the flip-flops, so that data never come before
# the clock, which the simulation, without hold times, would take as the next value
HOLD_MARGIN_NS = 0.25

E26_RUN, E26_1_RUN, E26_2_RUN, E27_2_RUN = (
    "results/E26/20261225_1425", "results/E26.1/20261226_1439", "results/E26.2/20261227_0625", "results/E27.2/20261227_1438")
E29_RUN, E10_1_RUN = "results/E29/20261225_2249", "results/E10.1/20261226_0226"

SEVEN = "checker4 without half-turn pairs"
# circuit: top module, netlist before the layout; the first two groups make up the check of one array and of the
# transform in stages of 16 points, the third the path of small signed inputs
CIRCUITS = {
    "checker3, 256 points": ("checker_top", "synth/E26/out/checker3_gated.v"),
    f"{SEVEN}, 256 points": ("checker4_top", "synth/E27.2/out/checker4_without_half_turn_pairs_256_points.v"),
    "reduction": ("reduce_fold", "synth/E26.1/out/reduce.v"),
    "buffer, 256 words": ("output_buffer", "synth/E26.1/out/buffer.v"),
    "digital transform": ("ntt_top", "synth/E26/out/ntt_gated.v"),
    "checker3, 16 points": ("checker_top", "synth/E26.2/out/checker3_16_points.v"),
    f"{SEVEN}, 16 points": ("checker4_top", "synth/E27.2/out/checker4_without_half_turn_pairs_16_points.v"),
    "detector3, 16 points": ("detector_top", "synth/E26.2/out/detector3_16_points.v"),
    "detector4, 16 points": ("detector_top", "synth/E26.2/out/detector4_16_points.v"),
    "trial3, 16 points": ("trial_top", "synth/E26.2/out/trial3_16_points.v"),
    "trial4, 16 points": ("trial_top", "synth/E26.2/out/trial4_16_points.v"),
    "recomputation, 16 points": ("ntt_small", "synth/E26.2/out/recomputation_16_points.v"),
    "buffer, 16 words": ("output_buffer", "synth/E26.2/out/buffer_16_words.v"),
    "two buffers": ("output_buffer_pair", "synth/E26.2/out/two_buffers.v"),
    "subtraction of two passes": ("split_subtract", "synth/E26.2/out/subtraction_of_two_passes.v"),
}
# share of the wires (length, so capacitance and resistance) with which the power of these windows is computed again: about
# that of a core filled to 60 %, and none
WIRE_SCALES = [0.707, 0]
WIRE_WINDOWS = [("checker3", "no error, slow"), (f"{SEVEN}, 256 points", "no error, slow"),
                ("reduce", "array outputs at the cadence of the array"), ("buffer", "0 repairs per transform"),
                ("ntt", "transforms back to back")]
# supply of the logic in the model of the array and in the library of the circuits
ARRAY_VDD = 1.3
SMOKE = {"CIRCUITS": {k: CIRCUITS[k] for k in ("reduction", "buffer, 16 words")}}
