"""Plan of E26.4: what a single upset inside the checker does."""

Q, OMEGA = 7681, 5685
# circuit: netlist, top, points, references
CIRCUITS = {
    "checker3, 256 points": ("synth/E26/out/checker3_gated.v", "checker_top", 256, 3),
    "checker4 without half-turn pairs, 256 points": ("synth/E27.2/out/checker4_without_half_turn_pairs_256_points.v", "checker4_top", 256, 4),
    "checker3, 16 points": ("synth/E26.2/out/checker3_16_points.v", "checker_top", 16, 3),
    "checker4 without half-turn pairs, 16 points": ("synth/E27.2/out/checker4_without_half_turn_pairs_16_points.v", "checker4_top", 16, 4),
}
KINDS = ["no error", "one wrong coefficient", "two wrong coefficients, values in A", "eight wrong coefficients, values in A"]
OUTPUTS = 32                    # different outputs of each kind; an upset takes one of them at random
WORDS = 2048                    # 64 copies of the circuit in a word: 131 072 upsets side by side
WAIT = 40                       # idle cycles between the longest verdict of a kind and the begin of the next transform
EXTRA = 400                     # cycles that a second verdict may be late before it counts as missing
GATE_UPSETS = 4                 # batches of random upsets of gate outputs, for each circuit and kind
SEED = 2640

SMOKE = {"WORDS": 128, "GATE_UPSETS": 1, "CIRCUITS": {k: CIRCUITS[k] for k in list(CIRCUITS)[2:]}, "OUTPUTS": 4}
