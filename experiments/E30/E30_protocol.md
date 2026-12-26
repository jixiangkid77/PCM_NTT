# E30 protocol: checks across the outputs and arithmetic codes on every output, on the same devices

Plan: `experiments/E30/E30_config.py`; code: `experiments/E30/E30_codes_and_checks.py`; independent check: `experiments/E30/independent/e30_check.py`.

## Why
- The errors of a bit-sliced product have a few values, plus or minus a power of two. Arithmetic codes use this on every output alone: Feinberg, Wang and Ipek (HPCA 2018) store the matrix times a constant A, and the residue of an output mod A names the position that is wrong. The checks of this package use it across the outputs and leave the array as it is.
- The two differ in what they repair, in what they let through and in what they cost. Here both, a plain checksum and a second computation run on the same devices and inputs, and then the two together.

## Definitions
- **Product**: part A, the transform of 256 points mod 7681 on one array of 256 rows, 2-bit cells, 1-bit digits, drift model of E1, 64 instances, 1024 uniform inputs at 25, 40, 63, 100 and 160 t0 (327 680 products). Part B, one sub-transform of 16 points (the stage matrix of E29) on an array of 16 rows of 1-bit cells with the fitted devices of E25 (`hermes1`, `hermes2`, `pcmlike`; two-point calibration of the population and per line; five times from the first read to one year), 64 instances, 2048 uniform inputs each (3 932 160 products).
- **Seeds**: part A, exponents of instance k from `TraceModel.instance(30000 + k)`, inputs `default_rng([301, k, j]).integers(0, q, (256, 1024))`, j the place of the time; the second copy from `instance(35000 + k)`. Part B, `deviations` of E25 with `rng = default_rng([3000, d, c, k, copy])` and `ref_rng = default_rng([3000, d, c, k, copy, 7])` (d, c the places of device and calibration, copy 0, and 1 for the second copy), inputs `default_rng([301, 3000, d, c, k, j]).integers(0, q, (16, 2048))`. Every scheme that stores another matrix has its own array, drawn with the generators of the plain one, so in part A the low slices of all arrays share their exponents.
- **Checks across the outputs**, on the plain array (7 slices in part A, 13 in part B): `all-one checksum` (s0 = 0 accepts, else flagged: the classical checksum), `two references, detection only` (s0 = s1 = 0 accepts, else flagged), `three references` (rule `all` of E21.1), `four references` (rule 5 of E27: one error, or two errors with values in A, repaired).
- **Second computation**: `run twice, inputs times 21` on the same array: y' = 21 y mod q for all outputs, else the product is flagged. 21 is the smallest factor for which no value of A times it lies in A or is a sum of two values of A, so that one wrong decision in each run, or one in the first and two in one output of the second, cannot agree. (The same inputs twice would find nothing by construction: neither model has noise that changes between two reads; E25 draws the read noise once per cell.) `a second copy of the array` with its own cells, all outputs compared.
- **Residue slices**: the plain array and beside it slices that hold W mod m, m = 3 (one slice in part A, two in part B) and m = 15 (two and four), their exponents continuing the generator of the plain array in the order plain, 3, 15. An output is flagged when the integer sums of the plain slices and of the residue slices differ mod m; nothing is repaired.
- **Codes on every output**: the array stores A B W, entries as integers below A B q, in as many slices as A B (q - 1) needs. An output is the integer Y = A B y + E with E the sum of level x 2^(c s + d) over its wrong decisions (c bits per cell, slice s, input digit d). E mod A is looked up in a table; if it is there, the value of the table is subtracted and the result divided by A; a residue that is not in the table flags the output. With a second factor B the quotient must be a multiple of B, else the output is flagged. The output error is what is left, mod q.
  - `AN per output, detection only`: no table, every residue other than 0 is flagged;
  - `AN per output`: the table holds every decision wrong by one level, +-2^(c s + d);
  - `AN per output, pairs of a slice`: the table also holds +-2^(c s)(2^a + 2^b), two decisions of one slice wrong with one sign, the most frequent pair of an output (E6.5);
  - `ABN per output`: the table of `AN per output` with a factor B;
  - `AN per digit`, `ABN per digit`: the same on the sum over the slices of every input digit alone, before the digits are added; the table holds +-2^(c s).
- **The constant A**: `smallest A`, the smallest odd number that gives the patterns of the table different residues, none 0; with a second factor B = 3, as Feinberg et al., and A prime to it. It leaves few residues that can flag anything. A larger A costs nothing as long as the number of slices stays the same, so every code is also run with the `best A`, for the codes with a second factor among all odd A with B = 3, 5 or 7: the one with the same number of slices that leaves the smallest share of the pairs of one slice and one sign wrong, then of the other pairs below, then the smallest A B (`constants.csv`). Feinberg et al. also choose A among all constants of the check bits they allow, by the probability of the errors, and note that two errors in one output are corrected wrongly.
- What these codes are: static tables that hold single wrong decisions (and pairs of a slice). The tables of Feinberg et al. are chosen for the data of an array and fill every residue; their outputs then raise no flag before the test with B. They group several operands under one A, which exact products of 34 bits do not profit from: the fields must lie 34 bits apart, and A grows with the length of the group. Every output is coded alone here, and the overhead here is not that of their design. Decoding after every digit is a stronger variant of my own.
- **Together**: `..., then four references`: the products without a flagged output go through the four references, rule 5; the others stay flagged. `..., then four references that solve flagged outputs`: one or two flagged outputs are unknown errors at known places; they follow from s0 (and s1), and the product is accepted if the other syndromes then vanish. Any four columns of the four references are independent, so with one or two flagged outputs up to four wrong ones, the flagged included, are never accepted wrongly. With more a wrong product passes where its syndromes happen to vanish, about 1 in q^2 = 5.9e7 with two flagged outputs; the run is too small to see this rate.
- **Outcome of a product**: right without a repair, right after a repair, flagged (to be computed again elsewhere), wrong (delivered with an error). One flagged output flags the product. The share of wrong products has a bootstrap interval over the instances (4000 replicates, seed 1) and an exact upper limit (2.5 % in the upper tail, for a count of 0 the one-sided 95 % limit) that takes the products as independent.
- **Outputs left wrong** (`outputs_left_wrong.csv`): the outputs that a code leaves wrong without a flag, by the events in the output (behind residue slices those of the plain slices): one, two of one slice and one sign, two others, three or more.
- **Pairs in one output** (`pairs_in_one_output.csv`): every pair of different decisions of one output, each wrong by one level with either sign: repaired (or no error is left), flagged, or left wrong by every code.
- **Events** (`events_per_product.csv`, `share_of_output_0.csv`): wrong decisions per product of every array, and the share of them in output 0. The first row of the transform is all ones, so its cells are nearly all at level 0 in the plain array; times A B it becomes a row of the digits of A B.
- **Cost** (`cost.csv`): slices, conversions and cells of a product. Part A: the energy of the array of E10.1 (one copy, uniform residues, 222.28 nJ) in proportion to the conversions (E10.1: 9.542 pJ per conversion with 7 slices, 9.875 pJ with the 12 of ML-DSA), and for the schemes with references a verdict without an error and the buffer for its repairs (E26.1). `energy_with_recomputation.csv` takes every verdict at the energy of its kind in E26.1 (zero delay; three references: accepted 3.70, one repair 7.51, rejected 3.79 nJ; four: accepted 5.14, one repair 12.92, two 24.54, rejected 20.72 nJ) and adds the digital transform for every flagged product (64.23 nJ). A product that a code has flagged for good costs the sums of the references alone, as an accepted one; solving for flagged outputs is taken as a repair of two.
- Not counted: the decoders of the codes (a residue, a table and a division for every output, 13 of each for the codes on every digit), which favours the codes. Of the references: a circuit that solves for flagged outputs, and the checks of part B (E26.2). The verdicts of the all-one checksum, of two references, of the residue slices and of the second computations are not priced (0 in the table). Of all schemes: the time until the verdict, and a calibration of every line, which reads every cell and so takes longer with more slices. The array is NeuroSim's model at 1.3 V, the circuits are a library at 1.8 V (E26.1).

## Predictions and gates
- G1: four references deliver no wrong product in either part. Three references can take three or more errors for one (E7.1: 4.65e-6 of the patterns of three errors with values in A, 4.34e-6 with uniform syndromes); their number is reported.
- G2: every code repairs every pattern of its table, and a code without a table flags every single wrong decision.
- G3: every code alone, with either constant, delivers wrong products in part A: two events in one output are frequent (E6.5).
- G4: the same outputs behind four references give no wrong product. G5: nor do they when the references solve for one or two flagged outputs.
- Expected: the codes repair more products than the checks once several outputs are wrong, as each output is repaired alone; solving for flagged outputs repairs more than either.

## Known before the run
- A complete run of an earlier plan, with the smallest constants only, no residue slices, the inputs rotated by one place instead of multiplied, and 250 t0 as a sixth time: G1 to G4 PASS; share of the products of part A delivered wrong by the AN code per output (A = 67) 31 %, by the ABN code 2.5 %, by the AN code per digit (A = 19) 20 %. A trial with larger constants of the same cost lowered these shares by factors of 3 to 12. That made the comparison with the smallest constant unfair to the codes, and the plan was changed to this one.
- Short runs of this plan with 2 instances of each case: G1, G2 and G4 PASS; G3 did not hold there, as the residue slices, which it covered at first, and later one code let nothing wrong pass in so few products. It was limited to the codes.
- A complete run of this plan with B = 3 only, the inputs times 3 and the best A by the share of all pairs together: G1 to G4 PASS. A second factor B = 5 leaves no pair of wrong decisions wrong with A = 23 decoded after every digit, at the same cost, so B was opened to 5 and 7. With the factor 3 the 147 wrong products that both runs agreed on had mostly one wrong decision in the first and two in neighbouring digits in the second, so the factor was changed.

## Checks
- R3: the independent check rebuilds a sample of instances of both parts with its own arrays of the stored matrix, integer outputs, decoders and references, recounts the tables from the records, and enumerates the constants and the pairs in one output from the integers themselves. R4: every number in the Record traces to a table or the log.

## Record
- Run `20261227_0013` (00:13 to 01:55 JST): tables in `results/E30/20261227_0013/`, records `records/instances.npz` (not in the history; they are attached to the releases of this repository), log `logs/E30/E30_20261227_0013.log`. Energies from E10.1 `20261226_0226` and E26.1 `20261226_1439`. G1 to G5 PASS.
- **R3** and **R4** (`experiments/E30/independent/e30_check.py`; `independent_check.txt`): PASS on every item.
- **Constants** (`constants.csv`): the smallest A, the best A of the same number of slices, and the share of the pairs of wrong decisions of one output that each leaves wrong (one slice and one sign / other pairs):

| code | part | slices | smallest A | left wrong | best A (of how many) | left wrong |
|---|---|---|---|---|---|---|
| AN per output, detection only | A | 8 | 3 | 0.5385 / 0.4781 | 7 (3) | 0.0000 / 0.1540 |
| AN per output | A | 10 | 67 | 0.9372 / 0.8609 | 135 (14) | 0.1667 / 0.2598 |
| AN per output, pairs of a slice | A | 13 | 2455 | 0.0000 / 0.1846 | 7841 (631) | 0.0000 / 0.0000 |
| ABN per output | A | 11 | 67 x 3 | 0.1795 / 0.1998 | 175 x 3 (33) | 0.0000 / 0.0193 |
| AN per digit | A | 9 | 19 | 0.0000 / 0.0727 | 27 (3) | 0.0000 / 0.0364 |
| ABN per digit | A | 10 | 23 x 3 | 0.0000 / 0.0195 | 23 x 5 (2) | 0.0000 / 0.0000 |
| AN per output, detection only | B | 15 | 3 | 0.5385 / 0.4768 | 3 (1) | 0.5385 / 0.4768 |
| AN per output | B | 19 | 67 | 0.9366 / 0.8564 | 67 (1) | 0.9366 / 0.8564 |
| AN per output, pairs of a slice | B | 25 | 2455 | 0.0000 / 0.1865 | 3719 (60) | 0.0000 / 0.0296 |
| ABN per output | B | 21 | 67 x 3 | 0.1795 / 0.1956 | 79 x 3 (4) | 0.0476 / 0.1268 |
| AN per digit | B | 19 | 47 | 0.0000 / 0.0566 | 67 (7) | 0.0000 / 0.0375 |
| ABN per digit | B | 21 | 47 x 3 | 0.0000 / 0.0134 | 79 x 3 (13) | 0.0000 / 0.0038 |

- **Part A**, 256 rows (`outcomes.csv`; 65 536 products at each time), share delivered right / share delivered wrong; the rest is flagged:

| scheme | A | extra conversions | 25 t0 | 40 t0 | 63 t0 | 100 t0 | 160 t0 |
|---|---|---|---|---|---|---|---|
| no check | | 0 | 0.9869 / 1.308e-2 | 0.7721 / 0.228 | 0.1736 / 0.826 | 0.0008 / 0.999 | 0.0000 / 1.000 |
| all-one checksum | | 0 | 0.9869 / 0 | 0.7721 / 7.172e-4 | 0.1736 / 7.645e-3 | 0.0008 / 1.282e-3 | 0.0000 / 1.984e-4 |
| two references, detection only | | 0 | 0.9869 / 0 | 0.7721 / 0 | 0.1736 / 0 | 0.0008 / 0 | 0.0000 / 0 |
| three references | | 0 | 1.0000 / 0 | 0.9730 / 0 | 0.4753 / 0 | 0.0063 / 0 | 0.0000 / 0 |
| four references | | 0 | 1.0000 / 0 | 0.9962 / 0 | 0.7037 / 0 | 0.0214 / 0 | 0.0000 / 0 |
| run twice, inputs times 21 | | 100.0 % | 0.9732 / 0 | 0.6055 / 0 | 0.0366 / 0 | 0.0000 / 0 | 0.0000 / 0 |
| a second copy of the array | | 100.0 % | 0.9700 / 0 | 0.5823 / 1.526e-5 | 0.0296 / 1.526e-5 | 0.0000 / 0 | 0.0000 / 0 |
| residue slices mod 3 | | 14.3 % | 0.9869 / 4.578e-5 | 0.7720 / 2.594e-3 | 0.1735 / 1.167e-2 | 0.0008 / 3.204e-4 | 0.0000 / 0 |
| residue slices mod 15 | | 28.6 % | 0.9851 / 0 | 0.7437 / 1.526e-5 | 0.1328 / 1.984e-4 | 0.0003 / 0 | 0.0000 / 0 |
| AN per output, detection only, smallest A | 3 | 14.3 % | 0.9485 / 1.923e-3 | 0.6400 / 1.289e-2 | 0.0851 / 1.068e-2 | 0.0001 / 3.052e-5 | 0.0000 / 0 |
| AN per output, detection only, best A | 7 | 14.3 % | 0.9443 / 6.104e-5 | 0.5898 / 1.343e-3 | 0.0539 / 8.698e-4 | 0.0000 / 0 | 0.0000 / 0 |
| AN per output, smallest A | 67 | 42.9 % | 0.9964 / 3.387e-3 | 0.9586 / 3.888e-2 | 0.7199 / 0.260 | 0.1488 / 0.732 | 0.0007 / 0.600 |
| AN per output, best A | 135 | 42.9 % | 0.9917 / 1.678e-3 | 0.9124 / 2.184e-2 | 0.5770 / 8.916e-2 | 0.0608 / 6.543e-2 | 0.0000 / 6.104e-4 |
| AN per output, pairs of a slice, smallest A | 2455 | 85.7 % | 0.9993 / 1.984e-4 | 0.9772 / 5.127e-3 | 0.8139 / 4.189e-2 | 0.2402 / 0.105 | 0.0011 / 5.386e-3 |
| AN per output, pairs of a slice, best A | 7841 | 85.7 % | 0.9993 / 6.104e-5 | 0.9812 / 1.236e-3 | 0.8559 / 7.385e-3 | 0.3369 / 1.915e-2 | 0.0042 / 1.465e-3 |
| ABN per output, smallest A | 67 x 3 | 57.1 % | 0.9907 / 1.953e-3 | 0.9468 / 1.233e-2 | 0.7132 / 5.527e-2 | 0.1476 / 7.608e-2 | 0.0003 / 1.953e-3 |
| ABN per output, best A | 175 x 3 | 57.1 % | 0.9984 / 6.104e-5 | 0.9627 / 9.308e-4 | 0.6640 / 8.621e-3 | 0.0785 / 8.530e-3 | 0.0001 / 1.526e-5 |
| AN per digit, smallest A | 19 | 28.6 % | 1.0000 / 0 | 0.9999 / 9.155e-5 | 0.9967 / 3.250e-3 | 0.9506 / 4.939e-2 | 0.6656 / 0.334 |
| AN per digit, best A | 27 | 28.6 % | 1.0000 / 0 | 0.9999 / 1.526e-5 | 0.9973 / 1.144e-3 | 0.9585 / 2.107e-2 | 0.7110 / 0.133 |
| ABN per digit, smallest A | 23 x 3 | 42.9 % | 1.0000 / 0 | 0.9999 / 3.052e-5 | 0.9984 / 6.104e-4 | 0.9676 / 1.111e-2 | 0.7356 / 7.791e-2 |
| ABN per digit, best A | 23 x 5 | 42.9 % | 1.0000 / 0 | 0.9992 / 0 | 0.9912 / 0 | 0.9205 / 0 | 0.5830 / 4.272e-4 |

- **G1**: four references deliver no wrong product, in part A (200 974 of the 327 680 products are wrong without a check) nor in part B (2 861 471 of 3 932 160); neither do three references here (E29 found 19 wrong repairs of three references in many more sub-transforms).
- **What the codes let through** (G3): every code alone delivers wrong products. An output is judged by one residue, and two wrong decisions can have the residue of another single one. The smallest A leaves little room to see this: A = 67 gives 62 of its 66 residues other than 0 to the table. The best A of the same cost lowers the share delivered wrong at 63 t0 from 0.260 to 8.916e-2 (AN per output), from 5.527e-2 to 8.621e-3 (ABN per output) and from 3.250e-3 to 1.144e-3 (AN per digit). Two codes leave no pair of wrong decisions wrong: A = 7841, whose table also names the pairs of a slice, at 13 slices instead of 7, and A = 23 with B = 5 decoded after every digit, at 10. The outputs these two leave wrong, 22 165 and 45, all hold three events or more (`outputs_left_wrong.csv`). The second is the strongest code here: no wrong product up to 100 t0 and 28 of 65 536 at 160 t0; in part B the best code of its kind, A = 79 with B = 3, delivers 23 445 wrong. The residue slices mod 15 let 14 wrong products of part A through and repair none.
- **What the codes repair**: each output is repaired alone, so several wrong outputs do not stop a code. Decoded after every digit with the best A, AN delivers more right products than four references in part A from 40 t0 on (0.9973 against 0.7037 at 63 t0) and in 18 of the 30 cases and times of part B (fewer in 4). Decoded once per output, ABN with the best A delivers more only at 100 and 160 t0 of part A and in none of the 30 cases of part B (fewer in 21).
- **Part A, the two together**: behind every scheme that looks at one output alone the four references deliver no wrong product (G4). With one or two flagged outputs solved for (G5):

| scheme | A | extra conversions | 25 t0 | 40 t0 | 63 t0 | 100 t0 | 160 t0 |
|---|---|---|---|---|---|---|---|
| residue slices mod 3, four references solve | | 14.3 % | 1.0000 / 0 | 0.9970 / 0 | 0.7215 / 0 | 0.0238 / 0 | 0.0000 / 0 |
| residue slices mod 15, four references solve | | 28.6 % | 1.0000 / 0 | 0.9967 / 0 | 0.6652 / 0 | 0.0102 / 0 | 0.0000 / 0 |
| AN per output, detection only, best A, four references solve | 7 | 14.3 % | 1.0000 / 0 | 0.9828 / 0 | 0.4318 / 0 | 0.0016 / 0 | 0.0000 / 0 |
| AN per output, best A, four references solve | 135 | 42.9 % | 1.0000 / 0 | 0.9992 / 0 | 0.9455 / 0 | 0.3464 / 0 | 0.0012 / 0 |
| AN per output, pairs of a slice, best A, four references solve | 7841 | 85.7 % | 1.0000 / 0 | 1.0000 / 0 | 0.9988 / 0 | 0.8798 / 0 | 0.0866 / 0 |
| ABN per output, best A, four references solve | 175 x 3 | 57.1 % | 1.0000 / 0 | 1.0000 / 0 | 0.9904 / 0 | 0.5169 / 0 | 0.0021 / 0 |
| AN per digit, best A, four references solve | 27 | 28.6 % | 1.0000 / 0 | 1.0000 / 0 | 1.0000 / 0 | 0.9993 / 0 | 0.9615 / 0 |
| ABN per digit, best A, four references solve | 23 x 5 | 42.9 % | 1.0000 / 0 | 1.0000 / 0 | 1.0000 / 0 | 0.9999 / 0 | 0.9818 / 0 |

  The code removes most errors and marks what it cannot name; the references find what it repaired wrongly, and as the places of the marked outputs are known, two of them can be computed from the syndromes. No scheme with four references behind it delivers a wrong product in either part. At 160 t0, where the plain array makes 26.24 wrong decisions per product and none of its products is right, AN per digit with the references delivers 0.9615 right and ABN per digit 0.9818, at 28.6 % and 42.9 % more conversions. Solving behind residue slices or behind a code that only detects gains little or loses: 0.7215 (mod 3), 0.6652 (mod 15) and 0.4318 (A = 7) at 63 t0 against 0.7037 for the four references alone.
- **Part B**, 16 rows (131 072 sub-transforms for each device, calibration and time), share delivered right / wrong, for the 19 cases in which four references deliver at least 1 in 1000 right; the other 11 are in `outcomes.csv`:

| device, calibration | time | no check | four references | ABN per output, best A | AN per digit, best A | AN per digit, best A, four references solve | ABN per digit, best A, four references solve |
|---|---|---|---|---|---|---|---|
| hermes1, per line | first read | 0.0083 | 0.1276 / 0 | 0.0052 / 1.067e-2 | 0.5924 / 0.196 | 0.9311 / 0 | 0.9546 / 0 |
| hermes1, per line | 1 h | 0.0022 | 0.0501 / 0 | 0.0007 / 3.052e-3 | 0.4342 / 0.250 | 0.8531 / 0 | 0.8845 / 0 |
| hermes1, per line | 1 day | 0.0001 | 0.0055 / 0 | 0.0000 / 2.975e-4 | 0.2014 / 0.273 | 0.6236 / 0 | 0.6536 / 0 |
| hermes2, population | first read | 0.0787 | 0.4206 / 0 | 0.0578 / 4.548e-2 | 0.7841 / 9.166e-2 | 0.9806 / 0 | 0.9846 / 0 |
| hermes2, population | 1 h | 0.0308 | 0.2234 / 0 | 0.0150 / 2.389e-2 | 0.6401 / 0.143 | 0.9419 / 0 | 0.9501 / 0 |
| hermes2, population | 1 day | 0.0025 | 0.0388 / 0 | 0.0005 / 3.128e-3 | 0.3097 / 0.233 | 0.7176 / 0 | 0.7575 / 0 |
| hermes2, per line | first read | 0.9840 | 1.0000 / 0 | 0.9955 / 5.112e-4 | 1.0000 / 3.815e-5 | 1.0000 / 0 | 1.0000 / 0 |
| hermes2, per line | 1 h | 0.9687 | 1.0000 / 0 | 0.9891 / 1.495e-3 | 0.9999 / 1.450e-4 | 1.0000 / 0 | 1.0000 / 0 |
| hermes2, per line | 1 day | 0.9137 | 0.9997 / 0 | 0.9519 / 6.393e-3 | 0.9992 / 5.646e-4 | 1.0000 / 0 | 1.0000 / 0 |
| hermes2, per line | 30 days | 0.7332 | 0.9927 / 0 | 0.7892 / 2.897e-2 | 0.9940 / 3.532e-3 | 1.0000 / 0 | 1.0000 / 0 |
| hermes2, per line | 1 year | 0.4634 | 0.9335 / 0 | 0.5036 / 6.403e-2 | 0.9751 / 1.613e-2 | 0.9999 / 0 | 0.9999 / 0 |
| pcmlike, population | first read | 0.8598 | 0.9990 / 0 | 0.8364 / 2.205e-2 | 0.9894 / 3.510e-4 | 1.0000 / 0 | 1.0000 / 0 |
| pcmlike, population | 1 h | 0.1295 | 0.5455 / 0 | 0.1410 / 5.360e-2 | 0.8461 / 7.824e-2 | 0.9922 / 0 | 0.9967 / 0 |
| pcmlike, population | 1 day | 0.0000 | 0.0019 / 0 | 0.0000 / 1.526e-4 | 0.0937 / 0.218 | 0.3960 / 0 | 0.4074 / 0 |
| pcmlike, per line | first read | 1.0000 | 1.0000 / 0 | 1.0000 / 7.629e-6 | 1.0000 / 0 | 1.0000 / 0 | 1.0000 / 0 |
| pcmlike, per line | 1 h | 0.9955 | 1.0000 / 0 | 0.9968 / 4.196e-4 | 1.0000 / 0 | 1.0000 / 0 | 1.0000 / 0 |
| pcmlike, per line | 1 day | 0.8465 | 0.9977 / 0 | 0.8825 / 1.620e-2 | 0.9978 / 1.022e-3 | 1.0000 / 0 | 1.0000 / 0 |
| pcmlike, per line | 30 days | 0.1505 | 0.6335 / 0 | 0.1136 / 6.160e-2 | 0.9053 / 5.252e-2 | 0.9972 / 0 | 0.9977 / 0 |
| pcmlike, per line | 1 year | 0.0013 | 0.0308 / 0 | 0.0001 / 1.274e-3 | 0.3916 / 0.258 | 0.8188 / 0 | 0.8301 / 0 |

  Part B needs 6 more slices for AN per digit (46.2 % more conversions) and 8 for ABN per digit (61.5 %).
- **Events** (`events_per_product.csv`, `share_of_output_0.csv`): the arrays of the codes make more wrong decisions than the plain one, 3.16 to 15.0 times at 25 t0 and 1.88 to 4.90 times at 40 t0 for 1.14 to 1.86 times the conversions. The row of ones is one reason: it holds the digits of A B in every cell. At 25 t0 output 0 has 0.5825 of all wrong decisions of the array with A = 67 and B = 3 and 0.5000 with A = 23 and B = 5, but none in the plain array and with A = 23 and B = 3. A constant chosen for this matrix could avoid it; the best A here looks at the pairs alone.
- **Second computation**: it doubles the conversions, flags more products than are wrong (either run may be the wrong one) and repairs none. With the inputs times 21 no wrong product passes in part A and 4 in part B, each with one wrong output in which three or more wrong decisions of the second run add up to 21 times the error of the first; with a second copy of the array 2 and 119 pass, the same error in both, in one output each and once in two.
- **All-one checksum**: 645 and 3484 wrong products pass; two references let none pass.
- **Energy** (`energy_with_recomputation.csv`), part A, nJ per product: array in proportion to the conversions, the verdicts and the buffer of the references, and the digital transform for every flagged product; without the decoders of the codes:

| scheme | 25 t0 | 40 t0 | 63 t0 | 100 t0 | 160 t0 |
|---|---|---|---|---|---|
| three references | 232.7 | 235.2 | 267.6 | 296.6 | 297.0 |
| four references | 234.2 | 236.4 | 264.5 | 312.6 | 313.9 |
| ABN per output, best A, four references solve | 361.2 | 361.8 | 368.0 | 401.5 | 425.3 |
| AN per digit, best A, four references solve | 297.6 | 297.6 | 297.7 | 298.2 | 304.2 |
| ABN per digit, best A, four references solve | 329.4 | 329.4 | 329.5 | 330.9 | 338.3 |

  With a digital transform behind the array the references alone are the cheapest up to 63 t0; at 100 and 160 t0 three references and AN per digit with four lie within 3 % of each other, and both below four references alone, whose rejections cost a search. The code in front of four references pays for its slices where a flagged product costs more than 176 nJ at 63 t0, 50 nJ at 100 t0 and 54 nJ at 160 t0 against four references alone (122, 66 and 72 nJ against three).
- The energy in proportion to the conversions leaves out that the stored matrix of a code has other digits, and with them other currents.
