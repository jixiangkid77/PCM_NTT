"""Plan of E26.5: how much of the digital transform is its storage, and the share of the check if storage cost nothing."""

CIRCUIT, NAME, WINDOW = "digital transform", "ntt", "transforms back to back"      # of E26.3 and E26.1
E26_1_NETLIST, E26_1_TOP = "synth/E26/out/ntt_gated.v", "ntt_top"
E26_1_RUN, E26_3_RUN = "results/E26.1/20261226_1439", "results/E26.3/20261229_1815"
CHECKS = {"three references, no error": ("checker3, 256 points", "no error, slow"),
          "three references, one error": ("checker3, 256 points", "one wrong coefficient, slow"),
          "four references, no error": ("checker4 without half-turn pairs, 256 points", "no error, slow"),
          "four references, one error": ("checker4 without half-turn pairs, 256 points", "one wrong coefficient, slow"),
          "four references, two errors": ("checker4 without half-turn pairs, 256 points", "two wrong coefficients, values in A, slow")}

# a published macro of 256 words of 32 bits with one port for reading and writing and one for reading: OpenRAM for sky130,
# github.com/VLSIDA/sky130_sram_macros, commit 965df150c754fe2b3f93a0bd1f9883eb114279b2,
# sky130_sram_1kbyte_1rw1r_32x256_8_TT_1p8V_25C.lib, SHA-256 of the file and the energy that it states for every edge of a clock
MACRO_SHA256 = "f36f91f35700d936c1c82aeaffed0084b938aceed60551588ae9a02cbd706f56"
MACRO_EDGE_PJ = 9.589466
MACROS = 2                                       # one for each bank: a bank reads one word and writes one in every cycle
