"""Plan of E26.6: the check of sub-transforms of 4 and 8 points, with the flow of E26.2."""

SIZES = [4, 8]
PERIODS = {4: 176, 8: 275}                   # cycles between two sub-transforms: 1758.4 ns for 4 points (E10.1); 8 points as for 16 in E26.2
SINGLES = 50                                 # values of the alphabet of 1-bit cells and 1-bit digits, each at every coordinate
KINDS = {4: 5, 8: 6}                         # the first so many kinds of output of E26.2: eight wrong coefficients need 8 points

# the transform of 256 points in stages: sub-transforms of each size
PLANS = {"16 x 16": {16: 32}, "8 x 8 x 4": {8: 64, 4: 64}, "4 x 4 x 4 x 4": {4: 256}}
WAYS = ["detector", "trial"]                 # no repair, repair of one by trial
E10_1_RUN, E26_1_RUN, E26_2_RUN = "results/E10.1/20261226_0226", "results/E26.1/20261226_1439", "results/E26.2/20261227_0625"
ARRAY_CASES = {"16 x 16": "stage of 16 points of E29, 1-bit cells", "4 x 4 x 4 x 4": "stage of 4 points of E29, 1-bit cells"}

SMOKE = {"SIZES": [4]}
