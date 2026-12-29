"""Plan of E6.7: does the value of an event depend on the number of events of its transform."""

N, Q = 256, 7681
CELL_BITS, DAC_BITS = 2, 1
# the records of E6.5: 128 instances, nine times, 4096 inputs; values by class of the number of events
FIRST_SEED, INSTANCES, BATCH = 65000, 128, 4096
CLASSES = [("1", 1, 1), ("2", 2, 2), ("3-5", 3, 5), ("6-15", 6, 15), ("16+", 16, 10 ** 9)]
LAW_TO = 15                 # numbers of events for which the device gives the law of a value
SMALLEST = 200              # events that a class and the rest of the same instance and time must hold
REPLICATES = 2000           # independent draws of the same sizes
DEALS = 20                  # deals of the events to the classes at random for the slope
SMALLEST_HERE = 5           # zero sums that an instance at one time must expect for its own ratio
GROWTH = (40, 80)           # times between which the growth at two events is split
SEED = 6700
SMALLEST_LAW = 20           # zero sums that the closed form must expect for the comparison of its two versions
G1_SHARE, G2_TOLERANCE = 0.25, 0.05

SMOKE = {"INSTANCES": 8, "REPLICATES": 100, "DEALS": 3}
