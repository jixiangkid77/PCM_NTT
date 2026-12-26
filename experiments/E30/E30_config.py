"""Plan of E30: checks across the outputs and arithmetic codes on every output, on the same devices and inputs."""

N, Q = 256, 7681

# Codes on the outputs: (factors B, decoded after every input digit, pairs of a slice named, detection only). The
# constant A comes twice for each: the smallest odd one whose residues tell all patterns of the table apart, with the
# first B, and the one of the same number of slices, so of the same cost, with any of these B, that lets the fewest
# pairs of wrong decisions of one output through.
FAMILIES = {
    "AN per output, detection only": ((1,), False, False, True),
    "AN per output": ((1,), False, False, False),
    "AN per output, pairs of a slice": ((1,), False, True, False),
    "ABN per output": ((3, 5, 7), False, False, False),
    "AN per digit": ((1,), True, False, False),
    "ABN per digit": ((3, 5, 7), True, False, False),
}
CONSTANTS = ("smallest A", "best A")
RESIDUES = [3, 15]                     # moduli of the slices that hold W mod m beside the plain array
SOLVE = 2                              # flagged outputs that four references solve for behind a code

# part A: one array of 256 rows, 2-bit cells, drift model of E1
A_CELL_BITS = 2
A_TAUS = [25, 40, 63, 100, 160]
A_INSTANCES, A_BATCH, A_SEED = 64, 1024, 30000

# part B: arrays of 16 rows, 1-bit cells, the fitted devices of E25; one sub-transform of a stage of E29
B_CELL_BITS, B_ROWS = 1, 16
B_DEVICES = ["hermes1", "hermes2", "pcmlike"]
B_CALIBRATIONS = ["two-point, population", "two-point, per line"]
B_INSTANCES, B_BATCH, B_SEED = 64, 2048, 3000

INPUT_SEED, COPY = 301, 5000           # COPY: offset of the seeds of a second, independent copy of the array
FACTOR = 21                            # the second run of the same array works on the inputs times this factor: the
                                       # smallest for which no error in A becomes one or a sum of two values of A

SMOKE = {"A_INSTANCES": 2, "A_BATCH": 256, "B_INSTANCES": 2, "B_BATCH": 256}
