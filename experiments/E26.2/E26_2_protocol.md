# E26.2 protocol: the check of a transform in stages, two output buffers, and small signed inputs

Plan: `experiments/E26.2/E26_2_config.py`; code: `experiments/E26.2/E26_2_staged_check.py` (with the flow of `experiments/E26/E26_hardware.py` and `experiments/E26.1/E26_1_cell_delays.py`); circuits: `rtl/E26/`, `rtl/E26.1/` and `rtl/E26.2/`; testbenches: `tb/E26.1/`, `tb/E26.2/`; independent check: `experiments/E26.2/independent/e26_2_check.py`.

## Why
- E26 and E26.1 cost the check of one transform on one array of 256 rows of 2-bit cells. With the fitted devices of E25 that array never gives a right product; E29 runs the transform in two stages of 16 sub-transforms of 16 points on small arrays, each sub-transform with its own verdict, and left the checks without a cost. Here they are built.
- A rejected sub-transform of 16 points is small enough to be computed again digitally at the cost of a few checks. Whether a repair is worth its circuit there is a question of energy, so the check is built in three ways: with the repair of E26, which divides, with a repair that tries the 16 places, and without one.
- E26.1 left three things open for the array of 256 rows: one output buffer is not enough when the array delivers a transform before the last one has been read; the difference of the two passes of a sign split was not costed; and the digital transform it compares with had uniform inputs only.

## Circuits
- **checker3, checker4, 16 points**: `rtl/E26/checker_stream.v` and `checker_stream4.v` with N = 16, w = omega^16 = 7154 (`rtl/E26.2/points16.v`, tables `tab_inv16.hex`, `tab_g16.hex`): three references with one repair (rule `all` of E21.1), four references with one repair or two (rule 5 of E27).
- **trial3, trial4, 16 points** (`rtl/E26.2/trial_stream.v`): the same syndromes, and a repair of one wrong coefficient whose place is tried: after the product tests s0 s2 = s1^2 and, with four references, s0 s3 = s1 s2 the products s0 w^(-i) are compared with s1, one place every cycle; everything else is rejected. E26 divides s1 by s0, an inverse of 24 products. Four references with one repair do not repair an output with two or three wrong coefficients.
- **detector3, detector4, 16 points** (`rtl/E26.2/detector_stream.v`): the same syndromes, and a verdict that is clean when all are zero and rejected otherwise.
- **recomputation, 16 points** (`rtl/E26.2/ntt_small.v`): the sub-transform computed from its inputs with one radix-2 butterfly; one clock gate in front of the unit stops it while there is nothing to compute.
- **buffer, 16 words**: `rtl/E26.1/output_buffer.v` with 16 words. **two buffers** (`rtl/E26.2/output_buffer_pair.v`): two buffers of 256 words that take turns.
- **subtraction of two passes** (`rtl/E26.2/split_subtract.v`): 256 words hold the reduced outputs of the first pass, those of the second are subtracted from them mod q.
- The reduction of E26.1 and the digital transform of E26 are used as they are (their netlists).
- Synthesis, library, corner, clock (10 ns), timing with the ports at the clock edge, the two simulations of every window (every gate at once with inputs 1 ns after the edge; cell delays from the SDF with inputs 0.35 ns after it) and the energy (power report plus the clock net from the input pin, times the window) as in E26.1.

## Windows
- **Checks of 16 points**: 8 sub-transforms of one kind, one more before and one after them, one every 275 cycles (the stage of 16 points of E10.1 takes 43 986 ns for its 16 sub-transforms, 2749 ns each), or every 300 where the decision itself is longer (two errors under four references), so that every window holds as many decisions as sub-transforms; kinds: no error; one wrong coefficient (the 8 at coordinates 3, 5, ... of 1, 3, ..., 15 in turn); two that cancel in s0; two, three and eight with values in A.
- **Recomputation**: 16 sub-transforms, one after the other, and the same 16 with a new one every 275 cycles; the difference is what the unit takes while it waits. **Buffer of 16 words**: 8 sub-transforms with 0, 1 or 2 repairs, one every 275 cycles, written, repaired and read as in E26.1.
- **Two buffers**: 4 transforms, two in each buffer, one every 672 cycles (6715.9 ns, E10.1 with the copies that NeuroSim places) with 0 or 2 repairs, or one every 720 cycles (7204.1 ns, the sign split of E10.1) without a repair; the repairs come 789 cycles after the first write (256 outputs and the longest verdict of the four references in E26, 533 cycles), then 256 reads, while the next transform is being written into the other buffer.
- **Two passes of a sign split**: 8 transforms of CBD(2) inputs, the outputs W |x|+ and W |x|- of the array (integers), one pass every 360 cycles; the reduction of both passes, and the subtraction.
- **Reduction of a stage output**: 64 sub-transforms of 16 outputs (integers), one every 275 cycles.
- **Digital transform**: 4 transforms back to back with CBD(2) and with CBD(3) inputs, given as residues.

## Decisions
- The checks of 16 points are streamed, one after the other and once more with 600 idle cycles after each, so that no decision waits for the one before it, over: no error (16); one wrong coefficient, every coordinate and value of A (800); 512 each of two that cancel in s0, two, three and eight with values in A, two of any value, all sixteen of any value, and errors on four coordinates with the syndromes of one wrong coefficient at no place, which pass the product tests and are rejected after the last place; and 512 wrong sub-transforms of the devices of E29 (first stage, every device, calibration and time, 4 instances; the device `pcmlike` calibrated per line gives none at the first read), put on other uniform inputs. Verdict, coordinates and values of the RTL are compared with the decisions of the model for all of them, those of the netlist (both simulations) for up to 24 of each set.

## What a transform costs (`system.csv`)
- For every device, calibration and time of E29 with radix 16 the numbers of repaired and of recomputed sub-transforms per transform, times the energies here, for six ways: repair by division, repair of one by trial and no repair, each with three and with four references. Whatever a way does not repair is computed again.
  - Repair by division: the counts of E29 for three and for four references; what four repair beyond three are pairs. Repair of one by trial: the counts of three references for both (the 19 wrong repairs of three references in E29, which four would reject, are in neither count). No repair: every wrong sub-transform is computed again.
  - `check_nJ`: 32 checks without an error, plus for every repaired sub-transform the difference to the window with one wrong coefficient, or with two values in A for a pair, plus for every other wrong one the difference to the window with eight wrong coefficients.
  - `buffers_nJ`: 64 buffers of 16 words, the outputs of a sub-transform until they are read, with their repairs, and its inputs until the verdict, for the recomputation.
  - `recomputation_nJ`: the recomputations, and the unit waiting for the rest of the 32 x 275 cycles.
- Beside it, per transform: the array (380.6 nJ, E10.1), the reduction of the 512 outputs, the 225 products by a twiddle factor at the energy of the multiplier in E5.1, and the digital transform of 256 points of E26.1 in the same simulation.
- **Cadence** (`cadence.csv`): for the arrays of E10.1 (one copy, copies, sign split) and a stage of 16 points, the time from the first output to the longest verdict (begin, outputs, the longest decision that does not wait for another: for 256 points the longest of the decision tests of E26 and one cycle for the stream, here the decisions with idle cycles; for a stage also the recomputation after the longest rejection: 8 cycles more to load the unit from a buffer that gives one word a cycle while it takes two, and the 69 cycles of a transform) and to the last read of a buffer, at 10 ns and at the clock that the slow corner needs, against the time between two outputs.

## Predictions and gates
- G1: the verdicts of RTL and netlists equal the decisions. G2: the outputs of every other circuit equal the model, in RTL and in both simulations. G3: setup and hold are met at the typical corner, no pin above the limits of the library. G4: at the typical corner the longest verdict of every check of 16 points but that of four references with a repair by division, and the recomputation after a rejection, come before the next sub-transform is out. R0: the tables equal w^(-i), w^(-2i) and w^t.
- Expected: at 16 points a repair by division costs more than the recomputation, a repair by trial less.

## Known before the run
- A first complete run: the longest verdict of four references with two errors to repair, 293 cycles after the outputs, is longer than the 275 cycles between two sub-transforms, so its windows held fewer decisions than sub-transforms and its verdict cannot meet G4, which was first stated for every check. The windows of 300 cycles, the decisions with idle cycles and the buffer of the inputs were added after it.
- A second complete run: the protection with a repair by division cost more than the one without a repair in all 30 cases, because the repair takes an inverse. The checks that try the places, the clock gate in front of the recomputation, its waiting time, the errors at no place and the recomputation after a rejection in `cadence.csv` were added after it; a trial had given 0.33 nJ for a repair by trial with three references.
- A third complete run, with the program as it is here but for one window: the recomputation had 16 inputs back to back and only the first 8 of them one every 275 cycles, so the power of the waiting unit held the difference of the inputs, 2.88 / 3.74 uW instead of 3.73 / 3.67. The protection figures there differ from those here by less than 0.08 nJ.
- A short run with 2 sub-transforms per window: four references, zero delay, 0.43 nJ without an error, 4.4 nJ with one and 8.1 nJ with two wrong coefficients; the recomputation 1.5 nJ. The check without a repair was added after it: 0.25 nJ with three and 0.35 nJ with four references.

## Checks
- R3: the independent check rebuilds the expected outputs from the input files with its own model, simulates windows of every circuit again, recounts every table from the reports, and `system.csv` and `cadence.csv` from the tables of E29, E10.1, E26 and E26.1. R4: every number in the Record traces to a table, a report or the log.

## Record
- Run `20261227_0625` (06:25 to 07:54 JST): tables in `results/E26.2/20261227_0625/`, the inputs of the simulations and the output lines of RTL and netlists in its `rtl/`, netlists and reports in `synth/E26.2/out/`, log `logs/E26.2/E26.2_20261227_0625.log`. R0 and G1 to G4 PASS. Values given in pairs: every gate at once / with the delays of the cells.
- **R3** and **R4** (`experiments/E26.2/independent/e26_2_check.py`; `independent_check.txt`): PASS on every item.
- **Circuits** (`implementation.csv`) at 10 ns, typical corner; the clock that the slow corner needs:

| circuit | cells, um2 | setup slack, ns | hold slack, ns | slow corner, ns |
|---|---|---|---|---|
| checker3, 16 points | 33 358 | 0.933 | 0.306 | 19.09 |
| checker4, 16 points | 59 272 | 1.538 | 0.295 | 17.60 |
| detector3, 16 points | 16 276 | 1.277 | 0.202 | 17.98 |
| detector4, 16 points | 23 377 | 0.876 | 0.216 | 19.35 |
| trial3, 16 points | 31 657 | 1.472 | 0.336 | 17.73 |
| trial4, 16 points | 39 124 | 1.325 | 0.258 | 17.95 |
| recomputation, 16 points | 27 504 | 3.911 | 0.222 | 12.65 |
| buffer, 16 words | 7 949 | 4.854 | 0.045 | 10.54 |
| two buffers | 190 324 | 3.288 | 0.163 | 13.36 |
| subtraction of two passes | 94 224 | 4.190 | 0.280 | 11.49 |
| reduction (E26.1) | as there | 4.484 | 0.070 | 11.55 |
| digital transform (E26) | as there | 3.844 | 0.176 | 12.93 |

  A check and a recomputation unit take 43 779 um2 without a repair, 59 160 with a repair by trial and 60 862 with a repair by division (four references: 50 881, 66 628 and 86 776), without the two buffers of 16 words; the digital transform of 256 points takes 114 491 um2 (E26). At the typical corner no pin is above the limits of the library, at the slow corner 128 pins are above the limit of the transition and 12 above that of the load.
- **Decisions** (`decisions.csv`): 61 728 outputs in the four simulations of the six checks, no mismatch. After the last output word the verdict of a decision that waits for no other comes after at most 2 and 2 cycles without a repair (three and four references), 29 and 31 with a repair by trial and 149 and 293 with repairs by division. A trial stops at the place of the error, so one wrong coefficient takes 14 to 29 cycles with three references, against 134 to 149 by division, most of them for the inverse. Two repairs take two inverses and a search over all 16 places.
- **Energy of one check of 16 points** (`energy.csv`), nJ, zero delay / cell delays:

| output | three: repair by division | three: repair by trial | three: no repair | four: repairs by division | four: repair of one by trial | four: no repair |
|---|---|---|---|---|---|---|
| no error | 0.291 / 0.485 | 0.282 / 0.468 | 0.250 / 0.433 | 0.438 / 0.735 | 0.391 / 0.673 | 0.360 / 0.666 |
| one wrong coefficient | 2.268 / 2.667 | 0.609 / 0.862 | 0.251 / 0.433 | 4.465 / 5.023 | 0.779 / 1.156 | 0.359 / 0.671 |
| a pair that cancels in s0 | 0.290 / 0.483 | 0.282 / 0.464 | 0.248 / 0.427 | 8.599 / 9.446 | 0.389 / 0.667 | 0.355 / 0.656 |
| two wrong coefficients, values in A | 0.371 / 0.580 | 0.367 / 0.569 | 0.246 / 0.424 | 8.663 / 9.559 | 0.507 / 0.824 | 0.355 / 0.659 |
| three wrong coefficients, values in A | 0.374 / 0.588 | 0.370 / 0.575 | 0.250 / 0.431 | 5.068 / 5.743 | 0.506 / 0.826 | 0.355 / 0.660 |
| eight wrong coefficients, values in A | 0.374 / 0.582 | 0.370 / 0.574 | 0.248 / 0.428 | 5.070 / 5.737 | 0.508 / 0.829 | 0.356 / 0.660 |

  With three references a repair by division takes 1.98 / 2.18 nJ more than an output without an error, a repair by trial 0.33 / 0.39 nJ, and the recomputation of the whole sub-transform 1.48 / 1.65 nJ. So at 16 points a repair by division costs more than the recomputation it saves, a repair by trial less than a third of it, with three and with four references. With 256 points it is the other way round: E26.1 gives 3.81 / 4.11 nJ more for a repair with three references, 7.79 / 8.07 nJ for one with four, and 64.23 / 79.19 nJ for the digital transform.
- **The other circuits**, nJ for one sub-transform or transform, zero delay / cell delays:

| circuit | window | nJ |
|---|---|---|
| recomputation | 16 points | 1.478 / 1.651 |
| recomputation | 16 points, one every 275 cycles | 1.486 / 1.659 |
| buffer | 16 words | 0.122 / 0.145 |
| buffer | 16 words, one repair | 0.125 / 0.147 |
| buffer | 16 words, two repairs | 0.128 / 0.149 |
| reduction of a stage output | 16 outputs | 0.170 / 0.230 |
| two buffers | 256 words, every 672 cycles | 6.79 / 7.01 |
| two buffers | the same with two repairs | 6.82 / 7.03 |
| two buffers | 256 words, every 720 cycles | 6.80 / 7.03 |
| subtraction of two passes | 256 outputs of two passes | 7.02 / 7.50 |
| reduction of two passes | 2 x 256 outputs | 2.954 / 3.697 |
| digital transform | CBD(2) inputs | 61.98 / 75.36 |
| digital transform | CBD(3) inputs | 62.58 / 76.41 |

- **What the protection of a transform costs** (`system.csv`), nJ, zero delay / cell delays:

| device, calibration | time | wrong sub-transforms of 32 | division, 3 | division, 4 | trial, 3 | trial, 4 | no repair, 3 | no repair, 4 |
|---|---|---|---|---|---|---|---|---|
| hermes1, per line | first read | 31.69 | 67.5 / 81.1 | 216.7 / 244.5 | 64.7 / 77.9 | 69.1 / 86.1 | 62.8 / 75.5 | 66.3 / 83.0 |
| hermes2, population | first read | 29.15 | 65.9 / 79.2 | 193.2 / 218.1 | 53.8 / 65.9 | 58.4 / 74.2 | 59.1 / 71.4 | 62.6 / 78.8 |
| hermes2, population | 1 h | 31 | 67.3 / 80.9 | 209.2 / 236.0 | 61.0 / 73.9 | 65.5 / 82.1 | 61.8 / 74.4 | 65.3 / 81.8 |
| hermes2, per line | first read | 0.5625 | 18.6 / 26.4 | 24.5 / 35.6 | 17.4 / 24.8 | 20.9 / 31.4 | 17.0 / 24.4 | 20.5 / 31.8 |
| hermes2, per line | 1 h | 1.107 | 19.6 / 27.5 | 26.7 / 37.9 | 17.6 / 25.0 | 21.1 / 31.7 | 17.8 / 25.3 | 21.3 / 32.7 |
| hermes2, per line | 1 day | 2.721 | 22.8 / 31.0 | 33.7 / 45.4 | 18.2 / 25.8 | 21.9 / 32.6 | 20.2 / 27.9 | 23.7 / 35.4 |
| hermes2, per line | 30 days | 8.383 | 33.6 / 43.0 | 60.0 / 73.4 | 21.3 / 29.4 | 25.2 / 36.6 | 28.5 / 37.2 | 32.0 / 44.7 |
| hermes2, per line | 1 year | 16.59 | 48.2 / 59.2 | 105.6 / 122.4 | 28.8 / 37.9 | 33.1 / 45.7 | 40.6 / 50.7 | 44.1 / 58.2 |
| pcmlike, population | first read | 4.254 | 25.7 / 34.2 | 40.6 / 52.7 | 19.1 / 26.8 | 22.8 / 33.7 | 22.4 / 30.4 | 25.9 / 37.9 |
| pcmlike, population | 1 h | 26.94 | 63.5 / 76.4 | 173.9 / 196.9 | 47.3 / 58.6 | 51.9 / 66.9 | 55.8 / 67.7 | 59.3 / 75.2 |
| pcmlike, per line | first read | 0.001572 | 17.5 / 25.1 | 22.2 / 33.1 | 17.2 / 24.6 | 20.7 / 31.1 | 16.2 / 23.4 | 19.7 / 30.9 |
| pcmlike, per line | 1 h | 0.3636 | 18.2 / 25.9 | 23.6 / 34.7 | 17.3 / 24.7 | 20.8 / 31.3 | 16.7 / 24.0 | 20.2 / 31.5 |
| pcmlike, per line | 1 day | 5.978 | 29.1 / 37.9 | 48.3 / 61.0 | 19.8 / 27.7 | 23.6 / 34.7 | 25.0 / 33.3 | 28.5 / 40.7 |
| pcmlike, per line | 30 days | 27.21 | 63.7 / 76.6 | 181.6 / 205.1 | 48.5 / 59.9 | 53.0 / 68.2 | 56.2 / 68.2 | 59.7 / 75.6 |

  In the other 16 cases of E29 at least 31.9 of the 32 sub-transforms are wrong; there the recomputation computes nearly the whole transform digitally. The number of wrong sub-transforms is the sum of the repaired and the recomputed ones in the table of E29.
- **Which way is cheapest**: three references in all 30 cases, with a repair by trial in 10 of them, where 1.11 to 31 of the 32 sub-transforms are wrong, and without a repair in the other 20, where nearly none or nearly all are; the same with both simulations. The repair saves at most 11.8 / 12.9 nJ of a transform. Over all cases the protection with three references takes 17.2 to 67.2 nJ (24.6 to 80.7) with a repair by trial, 16.2 to 63.3 nJ (23.4 to 76.1) without one and 17.5 to 67.5 nJ (25.1 to 81.1) with a division, on 380.6 nJ of the array; with a repair by trial four references take 3.5 to 4.6 nJ (6.6 to 8.3 nJ) more than three. Three references make wrong repairs, 19 in E29, four none. Without a wrong repair the cheapest way is no repair with three references in 24 (27) of the 30 cases and a repair by trial with four in 6 (3); where the repair by trial with three references is the cheapest, doing without its wrong repairs costs 0.2 to 4.6 nJ (0.2 to 8.3 nJ).
- **The whole transform in stages**: the array 380.6 nJ, the reduction of its outputs 5.43 / 7.36 nJ, the 225 products by a twiddle factor 2.81 nJ, and the protection above. The digital transform of 256 points takes 64.23 / 79.19 nJ and 12 860 ns, the array alone 5.9 / 4.8 times that energy, and 43 986 ns between two transforms (87 971 ns from its first input to its last output). On these arrays the transform in stages saves neither energy nor time; what is costed here is the check, not a gain. 380.6 nJ is a low value: its conversions take about 10 ns, while the verdicts of E29 hold for the read times of E25 (250 and 512 ns), and its logic runs at 1.3 V; at the 1.8 V of the circuits here its accumulation and other periphery would take 1.917 times as much and the array at least 667 nJ. Its cells have 40 kohm, the least of the three devices of E29.
- **Small signed inputs** (CBD(2), the two passes of a sign split on one array of 256 rows): array 54.853 nJ (E10.1), reduction, subtraction, two buffers and the check of four references without an error (E26.1) together 76.8 / 83.0 nJ, against 61.98 / 75.36 nJ of the digital transform with the same inputs: 1.24 / 1.10 times as much, the array alone 0.88 / 0.73. Small inputs change the digital transform little (61.98 against 64.23 nJ): each of its stages multiplies half of its words by a twiddle factor, which spreads them over all residues.
- **Cadence** (`cadence.csv`):

| array | time between two outputs, ns | check | corner | longest verdict, in a stage with the recomputation, ns | in time | last read, ns | buffers |
|---|---|---|---|---|---|---|---|
| one copy | 11140.0 | checker3 | typical | 6460 | yes | 9020 | 1 |
| one copy | 11140.0 | checker3 | slow | 11246 | no | 15703 | 2 |
| one copy | 11140.0 | checker4 | typical | 7900 | yes | 10460 | 1 |
| one copy | 11140.0 | checker4 | slow | 14847 | no | 19658 | 2 |
| copies | 6715.9 | checker3 | typical | 6460 | yes | 9020 | 2 |
| copies | 6715.9 | checker3 | slow | 11246 | no | 15703 | 3 |
| copies | 6715.9 | checker4 | typical | 7900 | no | 10460 | 2 |
| copies | 6715.9 | checker4 | slow | 14847 | no | 19658 | 3 |
| sign split, CBD(2) | 7204.1 | checker3 | typical | 6460 | yes | 9020 | 2 |
| sign split, CBD(2) | 7204.1 | checker3 | slow | 11246 | no | 15703 | 3 |
| sign split, CBD(2) | 7204.1 | checker4 | typical | 7900 | no | 10460 | 2 |
| sign split, CBD(2) | 7204.1 | checker4 | slow | 14847 | no | 19658 | 3 |
| stage of 16 points | 2749.1 | checker3 | typical | 2430 | yes | 2590 | 1 |
| stage of 16 points | 2749.1 | checker3 | slow | 4639 | no | 4944 | 2 |
| stage of 16 points | 2749.1 | checker4 | typical | 3870 | no | 4030 | 2 |
| stage of 16 points | 2749.1 | checker4 | slow | 6809 | no | 7091 | 3 |
| stage of 16 points | 2749.1 | detector3 | typical | 960 | yes | 1120 | 1 |
| stage of 16 points | 2749.1 | detector3 | slow | 1727 | yes | 2014 | 1 |
| stage of 16 points | 2749.1 | detector4 | typical | 960 | yes | 1120 | 1 |
| stage of 16 points | 2749.1 | detector4 | slow | 1858 | yes | 2167 | 1 |
| stage of 16 points | 2749.1 | trial3 | typical | 1230 | yes | 1390 | 1 |
| stage of 16 points | 2749.1 | trial3 | slow | 2181 | yes | 2465 | 1 |
| stage of 16 points | 2749.1 | trial4 | typical | 1250 | yes | 1410 | 1 |
| stage of 16 points | 2749.1 | trial4 | slow | 2244 | yes | 2531 | 1 |

  At the typical corner one buffer is enough for one array; with the copies and with the sign split two are needed. At the slow corner the verdict of 256 points comes after the next transform is out even with one array, and two or three buffers are needed. In a stage, one buffer of 16 words is enough at both corners without a repair and with a repair by trial, the recomputation included. A repair by division with three references needs two at the slow corner; with four references it needs two at the typical corner and three at the slow one: the verdict and the recomputation of a rejected pair take 3870 ns already at the typical corner, longer than the 2749 ns between two sub-transforms (G4 leaves this check out).
- **Not counted**: the 256 words of registers between the two stages (one buffer of 256 words takes 6.7 nJ a transform in E26.1), the control, multiplexers and the table of the twiddle factors; the leakage of the arrays, which E10.1 gives beside its energies (3.35 nJ a transform in stages; 1.83 nJ for the sign split, with which it takes 1.27 / 1.13 times the digital transform); the clock of a twiddle multiplier that is idle; the layout and the clock tree. The windows of the two buffers hold 4 transforms and their start and end (3063 and 3207 cycles).
