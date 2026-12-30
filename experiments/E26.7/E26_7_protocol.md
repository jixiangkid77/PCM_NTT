# E26.7 protocol: the check of a stage for the moduli of ML-KEM and ML-DSA, and the first output against the inputs

Plan: `experiments/E26.7/E26_7_config.py`; code: `experiments/E26.7/E26_7_standard_moduli.py`, with the flow and the windows of `experiments/E26.2/E26_2_staged_check.py`; circuits: `rtl/E26.7/`, with the decisions of `rtl/E26.2/`; testbenches: `tb/E26.2/`, `tb/E26.7/tb_input_row.v`; independent check: `experiments/E26.7/independent/e26_7_check.py`.

## Why
- E29.2 and E29.3 run the transforms of ML-KEM (3329, 12 bits) and ML-DSA (8380417, 23 bits) in stages with the check, but every checker that E26 to E27.2 and E30.1 build is one for 7681. What a check costs for the two standards was not known from a circuit. More than the width changes: the Horner step of E26 folds the sum with 2^13 mod 7681 = 511, and that fold does not stay in range for 3329 (2^12 mod 3329 = 767); the first stage of a negacyclic transform has rows g_i = zeta^(n/m (2i + 1)) and not powers of one root of unity.
- E31 found one kind of error that no reference sees but that of the line itself: an input line that fails as a whole. It is seen by a comparison of the first output with the same number computed from the inputs. That was counted as n - 1 additions, not built.

## Circuits
- **References of a stage**. The outputs of m points are y_i = sum_a x_a g_i^a, g_i = g0 w^i, w a primitive m-th root of unity; g0 = 1 for a cyclic stage. Weighing with g_i^(-r) gives m x_r, and both sides times g0^r give s_r = sum_i w^(-r i) y_i - m g0^r x_r. The recurrences and the decision are those of the cyclic transform; only the constants of the starting values differ (`rtl/E26.7/stage_syndromes.v`).
- **Horner step for any modulus** (`rtl/E26.7/horner_wide.v`): the step of E26, one term for each bit of the state in a tree of adders, with a table in the place of its fold. The part H of the sum H 2^W + L above bit W has 4 bits (5 for ML-DSA), and the table gives H 2^W mod q; the next state is below q + 2^W.
- **Multiplier of the repair by trial and of the unit that computes**: `rtl/E5.1/modmul_barrett.v` for 3329 and 7681; for 8380417 = 2^23 - 2^13 + 1 three folds with 2^23 = 2^13 - 1 in the same three stages (`rtl/E26.7/modmul_dilithium.v`).
- `horner_wide.v` and `modmul_dilithium.v` keep the module names `horner_step` and `modmul_barrett` of the files they replace in the list of sources, so that the circuits of E26.2 take them unchanged. The second does not reduce by Barrett's method and its widths hold for 8380417 only; the first is good for up to 30 bits, and `reduce_partial` for a modulus above a third of 2^(W + 1), which all three are.
- Built for each stage: the check without a repair (`detector3`, `detector4`), with the repair of one coefficient by trial (`trial3`, `trial4`), the unit that computes a sub-transform with one butterfly (`recomputation`, cyclic; a first stage would need the products by g0^a on top, so the comparison favours computing there), and the comparison of the first output with the inputs (`first output`).
- **First output** (`rtl/E26.7/input_row.v`): y_0 = sum_a x_a g0^a from the last input to the first, one step for each input; one modular addition with g0 = 1, one Horner step otherwise. It is also built for the transform of 256 points mod 7681 on one array.
- Stages: 7681 with 16 points (the stage of E29, for the comparison with the Horner step of E26 in E26.2); ML-KEM with 16 points (first stage, `kem16`) and 8 points (second stage, `kem8`) as in E29.2, and 4 points as in E29.3 (first stage `kem4`, second stage `kem4c`); ML-DSA with 16 and with 4 points (first stage `dsa16`, `dsa4`; the later ones, cyclic, `dsa16c`, `dsa4c`).
- **Clock**: 10 ns for 7681 and ML-KEM as in E26; 15 ns for ML-DSA, whose sums and products of 23 bits do not fit into 10 ns in this flow. The mapping aims at 8 ns and 12.5 ns, since abc knows neither the flip-flops nor the ports. Synthesis, library, corner, the two simulations of every window (every gate at once; delays of the cells) and the energy are those of E26.2, before place and route.

## Windows and decisions
- Checks: 8 sub-transforms of one kind, one in every period; the period is the time that the arrays of E10.1 take for one input digit (211.5 ns with 16 rows, 135.3 ns with 4) times the digits of an input. With 8 points it is that of 16 rows, as in E26.6. The kinds of output are those of E26.2. Computing: 16 sub-transforms one after the other, and one in every period.
- Decisions: the sets of E26.2 (one wrong coefficient at every coordinate with every value of A; 512 of each other set; wrong sub-transforms of the devices of E29 on arrays with the matrix of this stage), RTL in a stream and alone, netlists on up to 24 of each set.
- First output: 64 right transforms and 64 of inputs with one line at 0, on the RTL and the netlist.

## Tables
- `each.csv`: the check of an output without an error, one with one wrong coefficient, computing the sub-transform one after the other, and their ratios; the rows `E26.2` and `E26.6` are those experiments with 7681 and the Horner step of E26.
- `per_polynomial.csv`: all checks of one polynomial, every output right, over computing all its sub-transforms with the unit. ML-KEM transforms its even and its odd coefficients: 16 sub-transforms of 16 and 32 of 8 points, or 128 of 4 and 32 of 8. ML-DSA has 32 of 16 or 256 of 4 points. The products by a twiddle factor between the stages, the buffers and the arrays are left out.
- `first_output.csv`: the comparison of the first output for one array of 256 rows beside the checkers and the digital transform of E26.1.

## Predictions and gates
- R0: the constants and tables of every circuit equal those computed from the standards. G1: every verdict equals the decision. G2: every output equals the model. G3: setup and hold at the typical corner, no pin over the limits of the library. G4: every verdict, a wait for the one before it left out, comes before the outputs of the next sub-transform are due.
- Expected before the first run: the share of the check in computing is no larger for ML-DSA than for 7681, because the multiplier of the unit grows with the square of the bits, and close to that of 7681 for ML-KEM. The first output of 256 points takes one modular addition for each input against three Horner steps for each output, so well below a quarter of the check with three references.

## Known before the run
- Trials of the circuits: two folds with 767 miss 10 ns for 3329 by 1 ns, and at 10 ns no form of the step that was tried works for 8380417. A step that takes the state in digits of 4 bits, with a table of 16 constants for each and carry-save adders, is as large and takes 24 to 36 % more energy with the delays of the cells (`detector3` with 16 points: 0.51 nJ against 0.41 for 3329, 1.58 against 1.16 for 8380417; 0.57 against 0.43 for 7681), so it was not kept.
- A run with that step for the stage of 16 points of 7681, short runs on the stages of 4 points, and a complete run without the cyclic stages `kem4c`, `dsa16c` and `dsa4c`, whose place the first stages of the same size took; the comparison of the first output is much cheaper in a cyclic stage. It showed that the expectation for ML-DSA is wrong: the check takes 0.37 to 0.53 of computing 16 points against 0.27 to 0.42 for 7681. After it the run with all stages was made twice; the second time only a sentence at the head of the script had been corrected, and every table and netlist is the same.

## Checks
- R3: the independent check rebuilds outputs, constants and decisions with its own model, simulates windows of every circuit again and recounts every table from the reports. R4: every number in the Record traces to a table, a report or the log.

## Record
- Run `20261231_0452` (04:52 to 07:05 JST): tables in `results/E26.7/20261231_0452/`, the inputs of the simulations and the output lines in its `rtl/`, netlists and reports in `synth/E26.7/out/`, log `logs/E26.7/E26.7_20261231_0452.log`. R0 and G1 to G4 PASS; 331 368 decisions in the four simulations of the 36 checks with no mismatch. Values with the delays of the cells where nothing else is said.
- **R3** and **R4** (`experiments/E26.7/independent/e26_7_check.py`; `independent_check.txt`): PASS on every item.
- **The check carries over to both moduli, and for ML-DSA it takes a larger share of computing the sub-transform than for 7681, with the multipliers used here** (`each.csv`; energy of one check of an output without an error, and over that of computing the sub-transform):

| stage | computing, nJ | three references, no repair | four, no repair | three, repair by trial | four, repair by trial | first output against the inputs, nJ |
|---|---|---|---|---|---|---|
| 7681, 16 points | 1.64 | 0.442 nJ, 0.27 | 0.661 nJ, 0.40 | 0.479 nJ, 0.29 | 0.690 nJ, 0.42 | 0.056 |
| ML-KEM, 16 points, first stage | 1.80 | 0.400 nJ, 0.22 | 0.561 nJ, 0.31 | 0.436 nJ, 0.24 | 0.600 nJ, 0.33 | 0.184 |
| ML-KEM, 8 points | 0.71 | 0.217 nJ, 0.31 | 0.336 nJ, 0.47 | 0.252 nJ, 0.35 | 0.373 nJ, 0.52 | 0.031 |
| ML-KEM, 4 points, first stage | 0.28 | 0.145 nJ, 0.51 | 0.199 nJ, 0.71 | 0.173 nJ, 0.62 | 0.231 nJ, 0.82 | 0.052 |
| ML-KEM, 4 points, second stage | 0.28 | 0.144 nJ, 0.51 | 0.200 nJ, 0.71 | 0.175 nJ, 0.62 | 0.235 nJ, 0.83 | 0.019 |
| ML-DSA, 16 points, first stage | 3.21 | 1.193 nJ, 0.37 | 1.659 nJ, 0.52 | 1.243 nJ, 0.39 | 1.715 nJ, 0.53 | 0.583 |
| ML-DSA, 16 points, second stage | 3.21 | 1.170 nJ, 0.36 | 1.633 nJ, 0.51 | 1.211 nJ, 0.38 | 1.676 nJ, 0.52 | 0.088 |
| ML-DSA, 4 points, first stage | 0.47 | 0.401 nJ, 0.85 | 0.577 nJ, 1.22 | 0.447 nJ, 0.94 | 0.627 nJ, 1.33 | 0.168 |
| ML-DSA, 4 points, later stages | 0.47 | 0.397 nJ, 0.84 | 0.557 nJ, 1.18 | 0.440 nJ, 0.93 | 0.595 nJ, 1.26 | 0.032 |

  With 16 points the ratio is 0.27 to 0.42 for 7681, 0.22 to 0.33 for ML-KEM and 0.36 to 0.53 for ML-DSA. The expectation for ML-DSA was wrong. A Horner step is itself a product with a constant and adds one term for each bit. From ML-KEM to ML-DSA, 12 to 23 bits, the check with three references and no repair of the first stage of 16 points grows 3.0 times, less than the square of the bits (3.7), and the computing of 16 points 1.8 times, less than the bits. The multiplier for 8380417 reduces with shifts and additions, that for 3329 and 7681 by Barrett's method with two more products; another multiplier or another Horner step would move these shares. With the delays of the cells the check takes 1.6 to 2.1 times the energy of every gate at once, computing 1.1 to 1.3 times, as glitches in the trees of adders would give. With every gate at once the ratios at 16 points are 0.17 to 0.26, 0.14 to 0.23 and 0.24 to 0.35.
- **With 4 points the check costs from half as much as computing to a third more**, as in E26.6 for 7681 (0.69 to 1.09): 0.51 to 0.83 for ML-KEM and 0.84 to 1.33 for ML-DSA. A polynomial in stages, all checks over computing all sub-transforms (`per_polynomial.csv`; sums of the windows of the stages, not a simulated polynomial; every output right; without the products by a twiddle factor between the stages, the buffers and the arrays; the last column is the comparison of all first outputs with the inputs, on top):

| polynomial in stages | checks | three references, no repair | four, no repair | three, repair by trial | four, repair by trial | first outputs, share |
|---|---|---|---|---|---|---|
| ML-KEM, 16 x 8 | 48 | 0.26 | 0.38 | 0.29 | 0.42 | 0.08 |
| ML-KEM, 4 x 4 x 8 | 160 | 0.43 | 0.62 | 0.52 | 0.71 | 0.09 |
| ML-DSA, 16 x 16 | 32 | 0.37 | 0.51 | 0.38 | 0.53 | 0.10 |
| ML-DSA, 4 x 4 x 4 x 4 | 256 | 0.84 | 1.19 | 0.93 | 1.28 | 0.14 |

- **The Horner step with a table in the place of the fold costs what that of E26 costs**: for 7681 with 16 points 0.442 and 0.661 nJ without a repair against 0.433 and 0.666 in E26.2. For 3329 the fold would leave its range, and for 8380417 it stays in it but was not built, so for these two moduli the two are not compared.
- **One dead input line can be seen for 10 % of the energy of the check with three references, 7 % of that with four** (`first_output.csv`; one array of 256 rows, 7681): 0.69 nJ for each transform against 6.85 and 9.96 nJ of the checkers of E26.1 and 79.2 nJ of the digital transform, 0.9 %; with every gate at once 15 % and 11 %. The circuit has 1 413 um2. In a cyclic stage it is one modular addition for each input, 0.019 to 0.056 nJ for 7681 and ML-KEM; in the first stage of a negacyclic transform one Horner step, 0.184 nJ against 0.400 of the check with three references for ML-KEM with 16 points. All 64 transforms of inputs with a dead line were rejected and all 64 right ones accepted, in the RTL and in the netlist of every circuit (`first_output_cases.csv`). Only a line at 0 was tried. Several dead lines whose inputs, weighted with g0^a, add up to 0 leave the first output as it is and are not seen (E31). The inputs have to be read once more for it, or summed while they are written to the drivers; neither is in the energy.
- **Circuits** (`implementation.csv`; area of the cells in um2 and the clock that the slow corner needs in ns; at the typical corner all meet 10 ns, those of ML-DSA 15 ns, with a setup slack of 1.13 ns or more):

| circuit | q7681_16 | kem16 | kem8 | kem4 | kem4c | dsa16 | dsa16c | dsa4 | dsa4c |
|---|---|---|---|---|---|---|---|---|---|
| detector3 | 16 035; 17.5 | 14 678; 17.2 | 13 458; 17.5 | 14 688; 17.7 | 14 209; 17.7 | 45 416; 25.3 | 40 770; 25.7 | 41 985; 26.1 | 37 888; 26.8 |
| detector4 | 22 452; 17.7 | 20 647; 16.8 | 18 655; 17.1 | 19 768; 17.6 | 19 480; 17.7 | 62 975; 24.9 | 56 120; 25.0 | 59 744; 24.7 | 53 215; 26.7 |
| trial3 | 31 175; 16.9 | 32 975; 16.1 | 30 761; 17.2 | 31 792; 17.5 | 31 124; 17.6 | 78 210; 25.8 | 73 572; 26.7 | 74 039; 26.7 | 69 871; 26.2 |
| trial4 | 38 409; 17.5 | 39 400; 17.5 | 37 171; 17.1 | 37 803; 17.5 | 37 492; 17.5 | 96 619; 26.3 | 89 871; 26.3 | 92 304; 26.7 | 86 025; 25.8 |
| recomputation | 27 504; 12.6 | 29 641; 14.2 | 23 459; 13.1 | 18 687; 13.1 | 18 687; 13.1 | 51 269; 27.3 | 51 269; 27.3 | 28 621; 26.1 | 28 621; 26.1 |
| first output | 1 413; 13.5 | 4 163; 15.7 | 1 321; 12.6 | 4 304; 17.6 | 1 321; 12.6 | 10 989; 24.9 | 2 397; 22.4 | 11 759; 25.4 | 2 397; 22.4 |

  The longest verdict of a check with a repair that does not wait for the one before it comes 31 cycles after the last output (44 where the outputs follow without a pause), long before the next sub-transform.
- **Limits**: the ratio is to computing the sub-transform again with one butterfly in the same flow, not to a published circuit of either standard. The products by a twiddle factor between the stages, the inverse transforms and the products of ML-KEM in the transformed domain are not built, so nothing here is the energy of a whole transform. Netlists before place and route; E26.3 finds 1.3 to 2.6 times the energy after it for the circuits of 7681, 2.0 to 2.1 for the checks of 16 points without an error and 1.7 for computing them, which would raise the shares by about a fifth. The arrays of E10.1 have no stage with the slices and digits of the two standards; the period of a stage is scaled from that of 7681 and changes the energy only by the idle clock. The buffers of the outputs are not built for the other widths. The unit that computes a first stage leaves out the products by g0^a, 15 of them with 16 points, which it would need.
