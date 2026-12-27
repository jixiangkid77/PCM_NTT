# E27.2 protocol: four references without the pairs of equal values half a turn apart

Plan: `experiments/E27.2/E27_2_config.py`; code: `experiments/E27.2/E27_2_half_turn.py` (the run), `E27_2_exact.py` (exact counts), `E27_2_circuit.py` (circuits); independent check: `experiments/E27.2/independent/e27_2_check.py`.

## Why
- Rule 5 of E27 (four references) repairs two errors whose values lie in the alphabet A. In E27 to E30 it never repaired wrongly. E31 counted every failure of one input line and found some that rule 5 takes for a pair: a line that is dead in one slice, or in several but not in all, for some values of its input. The pair always had two equal values at outputs i and i + n/2 (in natural order of the outputs).
- The reason: z_(i + n/2) = -z_i, so g^j is the same at both outputs for an even input j. A failed slice of this line then adds the same numbers to outputs i and i + n/2, its error repeats after half a turn, and s1 = s3 = 0, whatever slices fail. Two equal values half a turn apart have the same two zeros. No other pair has them: a z_i + b z_j = 0 and a z_i^3 + b z_j^3 = 0 give z_i^2 = z_j^2, so z_j = -z_i and a = b.
- **Rule 7** (`src/pcm_ntt/half_turn.py`) is rule 5 with every output rejected that has s1 = s3 = 0 and another syndrome that is not 0. Where the column factors are constant, an even line that is dead in some slices is then never repaired. This experiment asks what the rule gives up and what it costs, for every transform and system of the package.

## Definitions
- **Checks** (`E27_2_exact.py`): the cyclic and the negacyclic transform mod 7681 (256 points), one half of ML-KEM (128 points mod 3329) and ML-DSA (256 points mod 8380417), with their outputs in the order of the standard and, for the last two, in natural order as well; the inverses of the four; and the stages of 16 and 4 points of E29. Matrix entries are residues; an inverse x_j = n^(-1) sum_i g_i^(-j) y_i has the locators w^j and the column factors h^j of E0.1 (h^j e_j takes the place of e_j in the syndromes). Slices of 2-bit cells, 1-bit cells for the stages.
- **Pairs given up** (`pairs_given_up.csv`): every pair of outputs with every ordered pair of values of A; those with s1 = s3 = 0.
- **Failures of an input line** (`input_lines.csv`): those of E31, for every check: the line dead in one slice, in several but not in all that hold its weights, in all of these (a set of slices is any set of the slices of the array and counts with all of them, as in E31), or open behind an output (the outputs behind the break get 0) in every slice or in one. The outputs lie along the line in the order of the check. A failure without a weight behind it gives no error and is not counted. The error is x times a fixed vector for the input x = 1 to q - 1: `missed_by_r`, `three_silent`, `four_silent` and `three_wrong_repair` hold for every x; `rule_5_wrong_repair` and `rule_7_wrong_repair` count the failures with at least one x that is repaired wrongly, `..._values` the pairs of a failure and such an x. `half_turn`: those of rule 5 that are equal values half a turn apart. `s1_and_s3_zero`: failures that give s1 = s3 = 0.
- **Transforms** (`transforms.csv`): the 6 291 456 transforms of E21.1 and E27 again (instances 21100 to 21355, inputs `default_rng([211, k, j])`, six times), decided with rule 5 and rule 7; and the transforms of E28 (eleven pairs of a transform and an input law, both presentations), whose records hold the four syndromes and the outcome of rule 5: rule 7 changes a repair into a rejection where s1 = s3 = 0. `expected_for_even_places_and_values`: the pairs repaired by rule 5 times the share of `pairs_given_up.csv`, that of the full alphabet, 1/((n - 1) |A|) (even: every pair of places and every pair of values as often as any other, not the parity of the places).
- **Stages** (`staged.csv`): the whole transform in stages of 16 or 4 points on the fitted devices, E29 again with four references (same arrays and inputs, 64 instances, 1024 transforms each); every sub-transform is repaired or computed again. The errors of every sub-transform also go to rule 7.
- **Circuits** (`implementation.csv`, `decisions.csv`, `energy.csv`): `rtl/E27.2/checker_stream4.v` is `rtl/E26/checker_stream4.v` with one state changed: s1 = s3 = 0 decides at once. It is built for 256 and for 16 points with the flow of E26.1 (library, corners, delays of the cells, inputs at the clock edge). Vectors: those of E26 and of E26.2, every pair of equal values of A half a turn apart, such pairs with values outside A, two different values of A half a turn apart, other syndromes with s1 = s3 = 0, and outputs of failed input lines that rule 5 repairs (at most 2000 for each size): all of them through the decision unit of the old and of the new circuit; complete outputs of every set through the new circuit, RTL and netlist, the netlist with every gate at once and with the delays of its cells. Energy: the windows of E26.1 and E26.2 without the idle one (same outputs), old and new, and one more window of pairs of equal values of A half a turn apart (ten outputs are sent, the window holds eight, as in E26).
- **Protection of the staged transform** (`system.csv`): check, buffers and recomputation of a transform in two stages of 16 points as `system_rows` of E26.2 adds them up, with rule 5 and with rule 7: a pair that rule 7 gives up takes the energy of the window of equal values half a turn apart, a buffer without a repair, and a recomputation instead of a repair.

## Predictions and gates
- G1: rule 7 gives up n/2 |A| pairs, all of equal values at opposite locators, where the column factors are constant, and none for the inverses with column factors h^j (h != 1): there equal errors half a turn apart enter with factors h^i and h^(i + n/2), and the ratio of these is not the ratio of two values of A.
- G2: rule 7 repairs no line wrongly that is dead in some or in all of the slices, in any check. For even lines this is certain where the column factors are constant (above); for odd lines and for the inverses it is a count.
- G3: no rule delivers a wrong product or rejects a right one, in the transforms of E27 and E28 and in the stages of E29.
- G4: both circuits decide every vector as their rule. G5: timing met at the typical corner.
- R0: every reference collapses to one input. R1: the counts of E31 for its two arrays. R2, R3: the outcomes of rule 5 are those of E27 at every time and of E29 in every case. R4: the old circuits take the energies of E26.1 and E26.2 again. R5: the protection with rule 5 is that of E26.2. R6: the new source differs from the old one in that state only, comments apart.
- Expected: about 1 pair in 12 750 is given up with 256 outputs mod 7681, 1 in 750 with 16 and 1 in 150 with 4; the circuits differ by less than a few percent, and an output with s1 = s3 = 0 is decided in 2 cycles instead of up to 532.

## Known before the run
- The exact counts, which have no random part, were seen in full while the program was written, and were the reason to add the natural order of the outputs of ML-KEM and ML-DSA: in the order of the standards an input line that is open behind an output in every slice can leave all four syndromes at 0, because the outputs behind the break then make up whole cosets.
- A trial with 2 instances of E27 and of every case of E29, few vectors and shorter windows: G1 to G5, R0, R1 and R6 PASS; R2 to R5 need the full run.

## Record
- Run `20261227_1438` (14:38 to 16:06 JST): tables in `results/E27.2/20261227_1438/`, records `records/instances.npz` (not in the history; they are attached to the releases of this repository), log `logs/E27.2/E27.2_20261227_1438.log`, synthesis and power reports in `synth/E27.2/out/`. G1 to G5 and R0 to R6 PASS.
- **The independent check** (R3 and R4 in the other protocols; here these names are two gates of the run; `experiments/E27.2/independent/e27_2_check.py`, `independent_check.txt`): PASS on every item.
- **What rule 7 gives up** (`pairs_given_up.csv`), complete counts:

| check | pairs given up | of | share |
|---|---|---|---|
| cyclic | 6400 | 81 600 000 | 7.843e-05 |
| negacyclic | 6400 | 81 600 000 | 7.843e-05 |
| ML-KEM, each half | 2816 | 15 735 808 | 0.000179 |
| ML-KEM, each half, outputs in natural order | 2816 | 15 735 808 | 0.000179 |
| ML-DSA | 11 520 | 264 384 000 | 4.357e-05 |
| ML-DSA, outputs in natural order | 11 520 | 264 384 000 | 4.357e-05 |
| cyclic, inverse | 6400 | 81 600 000 | 7.843e-05 |
| negacyclic, inverse | 0 | 81 600 000 | 0 |
| ML-KEM, each half, inverse | 0 | 15 735 808 | 0 |
| ML-DSA, inverse | 0 | 264 384 000 | 0 |
| stage of 16 points, 1-bit cells | 400 | 300 000 | 0.001333 |
| stage of 4 points, 1-bit cells | 100 | 15 000 | 0.006667 |

  Every pair given up is one of equal values at opposite locators, n/2 |A| of them where the column factors are constant; the three inverses with column factors h^j give up none.
- **Failures of one input line** (`input_lines.csv`; failures that are repaired wrongly for at least one value of the input, in brackets the pairs of a failure and such a value; `miss`: all syndromes 0 for every value of the input):

| check | dead in some slices | 3 refs repair wrongly | rule 5 | rule 7 | open, every slice | 3 refs miss | 4 refs miss | 3 refs repair wrongly | rule 5 | rule 7 | open, one slice | 3 refs | rule 5 | rule 7 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cyclic | 32 116 | 0 | 141 (7050) | 0 | 65 280 | 0 | 0 | 253 | 261 | 259 | 453 833 | 3 | 10 | 4 |
| negacyclic | 32 130 | 2 | 127 (6350) | 0 | 65 280 | 0 | 0 | 253 | 261 | 259 | 454 635 | 1 | 8 | 4 |
| ML-KEM, each half | 7868 | 0 | 35 (1540) | 0 | 16 256 | 1922 | 1240 | 3969 | 5208 | 3906 | 95 709 | 0 | 332 | 0 |
| ML-KEM, each half, outputs in natural order | 7868 | 0 | 35 (1540) | 0 | 16 256 | 0 | 0 | 125 | 129 | 129 | 96 364 | 2 | 2 | 1 |
| ML-DSA | 1 043 970 | 0 | 5 (450) | 0 | 65 280 | 7938 | 5208 | 16 129 | 21 336 | 16 002 | 777 469 | 0 | 0 | 0 |
| ML-DSA, outputs in natural order | 1 043 970 | 0 | 5 (450) | 0 | 65 280 | 0 | 0 | 253 | 253 | 253 | 779 281 | 0 | 0 | 0 |
| cyclic, inverse | 32 254 | 0 | 169 (8450) | 0 | 65 280 | 0 | 0 | 253 | 261 | 259 | 455 917 | 1 | 2 | 1 |
| negacyclic, inverse | 32 256 | 0 | 0 (0) | 0 | 65 280 | 0 | 0 | 253 | 252 | 252 | 456 171 | 4 | 4 | 4 |
| ML-KEM, each half, inverse | 7936 | 0 | 0 (0) | 0 | 16 256 | 0 | 0 | 125 | 124 | 124 | 97 250 | 3 | 1 | 1 |
| ML-DSA, inverse | 1 048 064 | 0 | 0 (0) | 0 | 65 280 | 0 | 0 | 253 | 252 | 252 | 782 234 | 0 | 0 | 0 |
| stage of 16 points, 1-bit cells | 122 340 | 0 | 34 (1700) | 0 | 240 | 0 | 0 | 13 | 13 | 13 | 2640 | 0 | 0 | 0 |
| stage of 4 points, 1-bit cells | 24 060 | 23 | 0 (0) | 0 | 12 | 0 | 0 | 1 | 0 | 0 | 74 | 0 | 0 | 0 |

  Rule 5 repairs 551 of the failures of lines that are dead in some slices wrongly in the twelve rows (511 different: the two orders of ML-KEM and of ML-DSA hold 35 and 5 twice), all on lines of even inputs, all as equal values half a turn apart, rule 7 none in any of the twelve checks (G2). Where the column factors are constant this is certain for the lines of the even inputs, which give s1 = s3 = 0 whatever slices fail. Three references repair two of these failures wrongly for the negacyclic transform and 23 for the stage of 4 points. At 4 points 4908 of the 24 060 leave one or two wrong outputs. Rule 5 repairs 4208 of them rightly for at least one value of the input: the 46 with one wrong output for every value, 4162 pairs for at most 50 of the 7680 values. Rule 7 repairs 110, the 46 and 64 pairs; the other 4098 pairs are true errors of equal values half a turn apart. Neither repairs one wrongly, since the four references are the four inputs and determine the error: there rule 7 gains nothing and loses these repairs. A line that is dead in every slice that holds its weights stays outside every rule (E31: the references of the inputs 0 to 3 see their own line, no reference sees another).
- **The order of the outputs matters for a line that is open behind an output in every slice.** In the order of the standards, bit-reversed, three references miss 1922 of 16 256 such failures of one half of ML-KEM and 7938 of 65 280 of ML-DSA for every value of the input, four references 1240 and 5208, and rule 7 repairs 3906 and 16 002 wrongly. With the outputs of the same transforms along the line in natural order none is missed, and rule 7 repairs 129 and 253 wrongly. The reason: behind a break at a multiple of 2^m, 2^m consecutive outputs of the bit-reversed order are a coset of the group of order 2^m, over which g^(j - r) sums to 0 unless 2^m divides j - r. A break one or two outputs beside such a place, or behind the first or the second output, leaves one or two wrong outputs of the transform of another input, which rule 5 repairs: 2604 and 10 668 failures as one error and as many as a pair of neighbours of the bit-reversed order, half a turn apart; half of these pairs have equal values, which rule 7 rejects. The rows of an array should therefore hold the outputs in natural order, and the order of the standard is made by the addresses at which they are read; the recurrence of Horner needs the natural order as well (E0.1).
- **The transforms of E27 and E28** (`transforms.csv`, all times together):

| source | transform, law, presentation | wrong outputs | pairs repaired by rule 5 | rejected by rule 7 | expected for even places and values | share repaired, rule 5 | rule 7 |
|---|---|---|---|---|---|---|---|
| E27 | 7681, uniform | 4 286 209 | 274 084 | 34 | 21.5 | 0.192256 | 0.192248 |
| E28 | 7681, uniform, residue | 794 399 | 34 343 | 3 | 2.69 | 0.129537 | 0.129533 |
| E28 | 7681, uniform, sign split | 955 599 | 43 202 | 5 | 3.39 | 0.138002 | 0.137997 |
| E28 | 7681, CBD(2), residue | 1 143 473 | 26 750 | 16 | 2.1 | 0.122965 | 0.122951 |
| E28 | 7681, CBD(2), sign split | 1 623 897 | 77 623 | 36 | 6.09 | 0.127371 | 0.127349 |
| E28 | 7681, CBD(3), residue | 1 079 888 | 21 055 | 8 | 1.65 | 0.119497 | 0.119489 |
| E28 | 7681, CBD(3), sign split | 1 624 122 | 76 977 | 32 | 6.04 | 0.126882 | 0.126862 |
| E28 | ML-KEM, uniform, residue | 1 212 284 | 54 161 | 19 | 9.69 | 0.138275 | 0.138259 |
| E28 | ML-KEM, uniform, sign split | 1 232 830 | 69 693 | 25 | 12.5 | 0.175152 | 0.175132 |
| E28 | ML-KEM, CBD(2), residue | 1 099 070 | 50 816 | 43 | 9.09 | 0.218284 | 0.218245 |
| E28 | ML-KEM, CBD(2), sign split | 848 351 | 131 011 | 103 | 23.4 | 0.408379 | 0.408258 |
| E28 | ML-KEM, CBD(3), residue | 1 197 545 | 39 298 | 26 | 7.03 | 0.181831 | 0.181809 |
| E28 | ML-KEM, CBD(3), sign split | 851 498 | 129 526 | 108 | 23.2 | 0.401995 | 0.401868 |
| E28 | ML-DSA, uniform, residue | 127 614 | 6642 | 0 | 0.289 | 0.163650 | 0.163650 |
| E28 | ML-DSA, uniform, sign split | 175 361 | 8374 | 0 | 0.365 | 0.145015 | 0.145015 |
| E28 | ML-DSA, uniform(2), residue | 130 439 | 5339 | 1 | 0.233 | 0.195026 | 0.195018 |
| E28 | ML-DSA, uniform(2), sign split | 316 648 | 16 126 | 0 | 0.703 | 0.137114 | 0.137114 |
| E28 | ML-DSA, uniform(4), residue | 117 973 | 5733 | 2 | 0.25 | 0.203589 | 0.203572 |
| E28 | ML-DSA, uniform(4), sign split | 302 414 | 14 686 | 1 | 0.64 | 0.133658 | 0.133655 |
| E28 | ML-DSA, uniform(2^17), residue | 124 353 | 5736 | 1 | 0.25 | 0.160728 | 0.160720 |
| E28 | ML-DSA, uniform(2^17), sign split | 171 446 | 8985 | 2 | 0.392 | 0.157070 | 0.157058 |
| E28 | ML-DSA, uniform(2^19), residue | 125 838 | 5754 | 0 | 0.251 | 0.159523 | 0.159523 |
| E28 | ML-DSA, uniform(2^19), sign split | 173 177 | 8689 | 2 | 0.379 | 0.151371 | 0.151360 |

  Neither rule delivers one of the 19 714 428 wrong outputs, and no right one is rejected (G3). Rule 7 gives up at most 0.032 % of the outputs that rule 5 repairs. With uniform inputs mod 7681 and mod 3329 the number is 1.1 to 2.0 times that of even places and values, with the small coefficients of the centred binomial laws 3.7 to 7.6 times, at most 0.085 % of the pairs. The expected number uses the share of the full alphabet. In a sign split these laws have 28 values (7681) and 24 (ML-KEM); with the share of these values the pairs given up are 2.4 to 3.3 times the expected number, against 4.4 to 5.9 times with the full alphabet.
- **The transform in stages** (`staged.csv`, 60 cases): of 1 615 752 pairs that rule 5 repairs in 62 914 560 sub-transforms of 16 points rule 7 gives up 3102 (0.19 %, against 0.13 % of all pairs), of 148 920 in 503 316 480 sub-transforms of 4 points 9340 (6.3 %, against 0.67 %); 9121 of these come from one of the 64 systems of `pcmlike` with the calibration of the population after one year, where rule 5 repairs 9122 pairs (instance 16; 12 082 in all 64): there the output lines 0 and 2 of one array decide wrongly for the same input patterns, in the same slice and by the same level, so their errors are equal. All of them are right repairs of rule 5; at 4 points rule 7 only adds recomputations. They are computed again; the share of transforms with a recomputation grows by at most 0.0010, and every transform comes out right with either rule.
- **The circuit**: one state changes (R6). 70 132 and 70 475 um2 with rule 5 and rule 7 for 256 points, 59 272 and 59 189 um2 for 16. With rule 7 the setup slack at 10 ns is 0.9017 ns for 256 points and 1.1804 ns for 16 (rule 5: 1.0087 and 1.5383), and the slow corner needs 19.2107 and 17.8341 ns (rule 5: 18.7931 and 17.5952); there 32 and 28 pins are above the transition limit of the library, 3 and 3 of them also above the capacitance limit (rule 5: 22 and 33, 2 and 3 of them), none at the typical corner. Every vector is decided as its rule decides (`decisions.csv`: 17 967 syndromes for 256 points and 8548 for 16 through the old and the new decision unit, 1200 and 688 complete outputs through the RTL, 200 and 120 through the netlists in both simulations). The outputs of failed lines add nothing for the decision unit: their syndromes are among those of the equal pairs. The vectors of the run hold no output that rule 7 repairs with only one of s1 and s3 at 0. With 256 outputs such pairs of errors with values in A exist, 10 240 with s1 = 0 (31, 97, 159 or 225 places apart), which a circuit without the test of s3 would reject, and 10 240 with s3 = 0 (53, 75, 181 or 203), which one without the test of s1 would reject. Of the vectors of the run only the 256 with s3 alone not 0 (256 points) tell a circuit without the test of s3 from the right one by its verdicts; none tells one without the test of s1, and none either with 16 points. The independent check lets RTL and netlists (with every gate at once) decide 160 pairs of each kind, outputs with one syndrome changed and every set of syndromes that are 0. An output with s1 = s3 = 0 is decided after 2 cycles instead of up to 532. Energy of an output in nJ, circuit with rule 5 / with rule 7:

| outputs | 256 points, zero delay | 256 points, cell delays | 16 points, zero delay | 16 points, cell delays |
|---|---|---|---|---|
| no error | 5.137 / 5.163 | 9.959 / 9.66 | 0.4384 / 0.4398 | 0.7353 / 0.749 |
| one wrong coefficient | 12.92 / 12.94 | 18.03 / 17.81 | 4.465 / 4.458 | 5.023 / 5.038 |
| two wrong coefficients, values in A | 24.54 / 24.51 | 31.83 / 31.62 | 8.663 / 8.633 | 9.559 / 9.591 |
| three wrong coefficients, values in A | 20.72 / 20.69 | 27.74 / 27.55 | 5.068 / 5.05 | 5.743 / 5.764 |
| equal values half a turn apart | 21.66 / 5.17 | 27.26 / 9.69 | 8.437 / 0.4432 | 9.202 / 0.7508 |

  Apart from the last line the two differ by at most 3.04 % (256 points) and 1.87 % (16 points), in either direction: the synthesis of the changed state moves other gates. The last line is the check alone: a rejected output is computed again, for 1.48 / 1.65 nJ at 16 points (E26.2) and 64.23 / 79.19 nJ at 256 (E26.1), where a pair given up then costs 69.4 nJ against 21.66 nJ for its repair (88.9 against 27.26 nJ with the delays of the cells).
- **Protection of the transform in stages** (`system.csv`): with rule 7 check, buffers and recomputation of a transform take -0.57 to +0.04 nJ against rule 5 in the thirty cases of 16 points, of 22 to 218 nJ with rule 5, and +0.44 to +0.65 nJ with the delays of the cells, of 33 to 246 nJ. Most of it is the difference of the two netlists; the pairs given up themselves change it by at most 0.1 nJ, and downwards, since a repair of two by division costs more than a rejection with its recomputation.
- **Limits**: one line fails at a time. Rule 7 does not help against a line that is open right behind its first output, which leaves one wrong output of the transform of another input, nor against a line that is dead in every slice; the sum of the inputs sees these where the transform has an output that is this sum (E31).
