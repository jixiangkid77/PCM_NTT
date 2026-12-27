# E30.1 protocol: the circuits and the energy of a code on every digit output in front of the four references

Plan: `experiments/E30.1/E30_1_config.py`; code: `experiments/E30.1/E30_1_code_circuits.py` (the run and the totals), `E30_1_arrays.py` (NeuroSim), `E30_1_outcomes.py` (verdicts), `E30_1_circuit.py` (circuits); circuits `rtl/E30.1/`, testbenches `tb/E30.1/`; independent check: `experiments/E30.1/independent/e30_1_check.py`.

## Why
- E30 compared the references with arithmetic codes on every output, and put the two together: behind a code that is decoded after every input digit, four references that also solve for one or two outputs that the code flags deliver no wrong product and far more right ones than either alone. Its energies took the array in proportion to the conversions, although the stored matrix of a code has other digits and with them other currents, and left out the decoders of the code; both favour the codes. It also left out the reduction of the outputs for every scheme (2.2 nJ here, 3.5 and 3.6 nJ behind a code). The circuit that solves for flagged outputs was not built there, and a solved product was taken as a repair of two, which is more than it takes.
- Here these are built and measured, for the two codes that E30 found best: A = 27, and A = 23 with B = 5, on the array of 256 rows of 2-bit cells (part A); A = 67, and A = 79 with B = 3, on arrays of 16 rows of 1-bit cells, the stages of E29 (part B). The four references decide by rule 7 of E27.2, rule 5 without the pairs of equal values half a turn apart.

## Definitions
- **Arrays** (`arrays.csv`): NeuroSim as in E10.1 (commit, settings, corrected files, 40 kOhm cells, the same 8 inputs), one copy of the matrix; the plain matrix again, and A B W with entries below A B q in as many slices as E30 has. Mean energy over the inputs. A transform of part B takes 32 sub-transforms. `energy_with_the_quotient_nJ`: E10.1 counts the shift-adds over the digits per read as the ceiling of 8 over the slices, 2 for 7 slices and 1 for 9 and more; here every array also runs with the quotient itself. `leakage_over_a_product_nJ`: the leakage power that NeuroSim prints times the time of a product; no energy here contains it. `of_that_interconnect_nJ`: the share of the interconnect in the other periphery; `tiles`: the tiles that NeuroSim lays out.
- **Verdicts** (`outcomes.csv`, `verdicts.csv`): the products of E30 again, with its instances, seeds and inputs (part A: 64 instances, 1024 inputs, five times; part B: 64 instances, 2048 inputs, three devices, two calibrations, five times): the plain array with three references, with rule 5 and with rule 7, each code alone, and each code with four references that solve for flagged outputs, by rule 5 and by rule 7. An output with a flag in any digit is flagged. Without a flag rule 7 decides. With one flagged output i its error is taken as unknown, s_r = a z_i^r with a = s0, and with two their errors follow from s0 and s1; the product is accepted if the other syndromes fit. More flagged outputs, or a syndrome that does not fit, reject it. `verdicts.csv` counts every kind of verdict that has an energy of its own; `a pair half a turn apart rejected` counts every product without a flag with s1 = s3 = 0 and s0 or s2 not 0.
- **Decoders** (`rtl/E30.1/code_front.v`): one lane takes one output of one digit per cycle, forms its residues mod A (and B), and where they are not 0 looks for the one decision, wrong by one level, that explains them; it names slice and sign, or flags the output. What it names is one more addition in the adder over the digits that the array has anyway (not priced; there are about as many as wrong decisions). Part A has 3328 digit outputs per product and four lanes, part B 208 per sub-transform and one lane. A list keeps up to two different flagged outputs.
- **Reduction** (`rtl/E30.1/reduce_code.v`): the sum over the digits is A B times the output; it is reduced mod q with constants that hold (A B)^(-1), so dividing by A B costs no step. It takes the sum in two's complement: a decoder that names a decision that was right can bring it below 0.
- **Decision** (`rtl/E30.1/checker_code4.v`): the circuit of E27.2 with the count and the places of flagged outputs as inputs. One flagged output takes three products; two take five products for the test and, where it holds, one inversion and two more products for the values; no search.
- **Flow**: that of E26.1: synthesis, timing at two corners, zero-delay and cell-delay simulation of the netlists with the inputs at the clock edge, power from the activity. The cycles between two products are the time per product of the array of the code in NeuroSim at 10 ns per cycle, rounded down (part A 1071 and 1041, part B 269); in part B two outputs to repair take longer, and that window has 300 cycles (E26.2). A window holds 2 products (part A) or 8 sub-transforms (part B) for the decoders, 8 for the reduction, and 8 in steady state for the decision, which takes the cycles of the first code for both. The windows of the decoders hold products without a wrong decision, products at 63 and at 160 t0 (part A), or sub-transforms of `hermes2` and of `pcmlike` with the levels per line after one year (part B).
- **Vectors** (`tests.csv`, `decisions.csv`): decoders: every single decision and every pair of two decisions of one output, wrong by one level with either sign, on outputs of products with uniform inputs (where a digit output would fall below 0, the least number with its residue); products with none to five outputs that the code flags, each in one to three digits, half of them with the flagged outputs close together, at least two thirds of those with a flag with one in the first or the last digit; and digit outputs of an array of E30 with many errors. Reduction: every single bit, the largest and the smallest sums, and uniform ones of either sign. Decision: outputs without a flag of every kind of E27.2, with a flag at every place (with an error there and without), with two flags (one of them on a right output, too), with one or two flags and one more wrong output, with more flags; outputs that could be repaired with one syndrome changed, every set of syndromes that are 0 with no, one and two flags, and in part A two errors with values in A and s1 = 0 that are not half a turn apart (the independent check adds those with s3 = 0); and products of the arrays of E30. The RTL takes all of them, the netlists some of each set, spread over it. The syndromes, the count of flags and the two places of every output of the decision are in `rtl/decision_part_?_vectors.hex`, seven lines each; the first set of the decoders is too long to keep. Cycles in `decisions.csv`: from the last output to the verdict; in the RTL each decision ends before the next begins, in the netlists the outputs follow one another, so their cycles contain the wait for the decision before.
- **All circuits in a row** (`chain.csv`): products of arrays of E30 with many wrong decisions (part A: 128 at 160 t0, the most; part B: 1024 of `pcmlike` with the levels per line after one year, 22 per sub-transform in the array of the AN code, where `hermes1` calibrated on the population has up to 346; instance 0, with inputs of their own) through the RTL of the decoders, of the reduction and of the decision, each in its own simulation, the files of one being the inputs of the next. What the decoders name is taken off the digit outputs before they are summed over the digits (that sum is not a circuit here), the flags go to the decision, and the verdict and the outputs that it delivers are compared with the model and with the right product. `digit_outputs_with_an_error`: digit outputs that are not the right number; one can hold several wrong decisions.
- **Totals** (`totals.csv`): energy of a transform with every verdict at the energy of its window: array, decoders, reduction of the outputs mod q, check, buffers, and the digital transform (part A) or the digital sub-transform (part B) for every rejected product. The circuits of the schemes without a code come from E26.1 (three references, buffer, reduction, digital transform), E26.2 (part B: the checks with repairs by division, the buffer of 16 words, the reduction of a stage output, the recomputation) and E27.2 (rule 7): their windows at the cadence of the array (the digital transform and the recomputation back to back), with the inputs at the clock edge (0.35 ns after it with the delays of the cells). The array of part B is 32 times `energy_nJ` as `arrays.csv` prints it. A rejection of the references alone takes the window of three wrong coefficients with values in A (part A) or of eight (part B); behind a code the ten windows of the decision stand for the ten verdicts of `verdicts.csv`, in their order. Buffers: one of 256 words in part A; in part B two of 16 words, for the outputs with their repairs and for the inputs until the verdict (E26.2). In part B the unit waits 275 cycles a sub-transform at the power of E26.2 (3.73 / 3.67 uW: the difference of its two windows over the 206 cycles between them), and a recomputation adds 1.475 / 1.649 nJ (1.478 / 1.651 less the waiting during its 69 cycles); in part A the digital transform is counted only while it computes. Zero delay, and with the delays of the cells. The decoders are priced by their window with the most energy in each simulation. A repaired place counts as a repair of the buffer, and a pair half a turn apart takes the window of that name in E27.2 where no code stands in front.
- **Break even** (`break_even.csv`): the energy of one recomputation from which on the code in front of the references takes less than the references alone: the difference of the two totals without their recomputation over the difference of the shares of recomputed products, both without rounding; per sub-transform in part B; empty where the code recomputes no less.

## Predictions and gates
- G1: every circuit gives what the model gives, on every vector, in every window and in a row. G2: timing met at the typical corner. G3: four references deliver no wrong product, behind the codes and alone, with rule 5 and rule 7. G4: the lanes take the digit outputs of a product within the time of the array, and in part A the longest verdict comes before the outputs of the next product.
- R0: the sizes in the files of the codes are those of the codes of E30. R1: rule 5 gives the outcomes of E30 in every case. R2: the plain arrays take the energies of E10.1.
- Expected: the arrays of the codes take more than their conversions, by a few percent in part A and more in part B, where the accumulation has a larger share; the decoders take a few percent of the array; the ranking of E30 stays: with a digital transform behind the array the references alone are cheaper while few products are wrong, and the code pays where most are.

## Known before the run
- NeuroSim on the coded matrices with two inputs each: 1.33 and 1.47 times the plain array in part A, 1.61 and 1.85 times in part B, against 1.29, 1.43, 1.46 and 1.62 times the conversions.
- Three runs before this one. The first was complete, without the products with flagged outputs and without the circuits in a row. In the second the circuits in a row met sums below 0, for which the reduction had no sign; it has one now, and the decision has the vectors with one syndrome changed, with syndromes that are 0 and with s1 = 0 besides. The third was complete with these; its break even took the shares from rounded numbers, and it kept fewer files of the tests and no arrays with the quotient. So the energies and the totals were known.
- A trial with one instance of every case, few vectors and short windows. A first version of the decoders passed every corrected output on; it took twice the energy of this one, which only names the errors.

## Record
- Run `20261227_2131` (21:31 to 22:25 JST): tables in `results/E30.1/20261227_2131/`, records `records/instances.npz` (not in the history; they are attached to the releases of this repository), logs in `logs/E30.1/`, synthesis and power reports in `synth/E30.1/out/`. G1 to G4 and R0 to R2 PASS.
- **R3** and **R4** (`experiments/E30.1/independent/e30_1_check.py`; `independent_check.txt`): PASS on every item.
- **Arrays** (`arrays.csv`; part B: a sub-transform, 32 of them make a transform):

| array | slices | conversions | energy of one product or sub-transform (smallest, largest of 8 inputs), nJ | energy per transform, nJ | over plain | conversions over plain | with the quotient, nJ | leakage over a product, nJ | area, mm2 |
|---|---|---|---|---|---|---|---|---|---|
| plain, part A | 7 | 23 296 | 222.28 (220.31, 224.47) | 222.28 | 1.00 | 1.00 | 215.61 | 3.29 | 5.60 |
| A = 27, part A | 9 | 29 952 | 294.66 (291.92, 297.69) | 294.66 | 1.33 | 1.29 | 293.46 | 6.71 | 7.28 |
| A = 23, B = 5, part A | 10 | 33 280 | 327.18 (324.15, 330.60) | 327.18 | 1.47 | 1.43 | 324.69 | 6.71 | 8.12 |
| plain, part B | 13 | 2 704 | 11.89 (11.80, 11.98) | 380.60 | 1.00 | 1.00 | 11.53 | 0.105 | 0.53 |
| A = 67, part B | 19 | 3 952 | 19.21 (19.07, 19.33) | 614.61 | 1.61 | 1.46 | 18.24 | 0.182 | 0.80 |
| A = 79, B = 3, part B | 21 | 4 368 | 22.03 (21.88, 22.17) | 704.92 | 1.85 | 1.62 | 20.81 | 0.191 | 0.90 |

  The stored matrix of a code costs more than its conversions, by 3.1 and 3.0 % in part A and by 10 and 15 % in part B, where the shifts and additions behind the converters take a larger share: for 1.46 and 1.62 times the conversions they take 1.87 and 2.22 times the energy. Two steps of NeuroSim's model are in the figures of part A. It counts two shift-adds over the digits per read for the 7 slices of the plain array and one for 9 and 10, so the accumulation of the codes grows less than their slices (1.19 and 1.38 times); and 9 or 10 subarrays take two tiles where 7 take one, so the interconnect grows from 18.2 nJ to 30.8 and 31.1 nJ, 7.4 and 5.1 nJ more than in proportion. The first step favours the codes, the second the plain array. With the quotient in place of its ceiling the additional slices of the codes would cost 5.5 and 4.2 nJ more in part A and 19.5 and 27.4 nJ less per transform in part B; no code would then take less than the references alone in any case below, and three references would stay the cheapest scheme of part B. With the interconnect in proportion to the subarrays instead, AN would take less than four references at 100 t0 (by 1.5 / 6.6 nJ) and, with the delays of the cells, at 160 t0 (by 4.2 nJ); with both changes, at 100 t0 with the delays of the cells alone (by 1.2 nJ). Against three references neither step changes the order.
- **Circuits** (`implementation.csv`; typical corner, 10 ns):

| circuit | cell area, um2 | setup slack at 10 ns, ns | clock that the slow corner needs, ns |
|---|---|---|---|
| decoders, AN, part A | 13 017 | 3.99 | 12.3 |
| reduction, AN, part A | 10 645 | 2.10 | 16.5 |
| decoders, ABN, part A | 20 989 | 3.82 | 12.4 |
| reduction, ABN, part A | 11 210 | 1.74 | 17.2 |
| decision, part A | 73 986 | 0.83 | 19.6 |
| decoders, AN, part B | 4 298 | 4.84 | 10.5 |
| reduction, AN, part B | 9 666 | 1.97 | 16.7 |
| decoders, ABN, part B | 5 690 | 3.63 | 12.8 |
| reduction, ABN, part B | 9 793 | 2.59 | 15.4 |
| decision, part B | 62 439 | 1.66 | 17.3 |

- **Every vector is decided as in the model** (`tests.csv`, `decisions.csv`): 1 384 448 and 3 580 928 digit outputs in part A and B through the RTL of the decoders, 563 to 568 sums through that of the reductions, 10 192 and 8 720 outputs through that of the decision, some of each set through the netlists in both simulations (184 and 176 outputs of the decision). All circuits in a row (`chain.csv`), on arrays with many wrong decisions:

| part, code | products | digit outputs with an error | named | sums below 0 | products with a flag | accepted | repaired | rejected | delivered right | delivered wrong |
|---|---|---|---|---|---|---|---|---|---|---|
| A, AN | 128 | 6 416 | 6 392 | 0 | 20 | 96 | 27 | 5 | 123 | 0 |
| A, ABN | 128 | 7 873 | 7 825 | 0 | 39 | 89 | 38 | 1 | 127 | 0 |
| B, AN | 1024 | 21 548 | 20 524 | 5 | 649 | 237 | 499 | 288 | 736 | 0 |
| B, ABN | 1024 | 19 868 | 18 951 | 6 | 623 | 383 | 573 | 68 | 956 | 0 |

  Where a decoder names a decision that was right, the sum of an output can fall below 0; the reduction takes it with its sign.
- **Energy of the circuits** (`energy.csv`), nJ per product of part A or sub-transform of part B, zero delay / with the delays of the cells:

| circuit | window | energy per product or sub-transform, zero delay / cell delays, nJ |
|---|---|---|
| decoders, AN, part A | no wrong decision | 10.33 / 20.61 |
| decoders, AN, part A | 63 t0 | 10.40 / 20.52 |
| decoders, AN, part A | 160 t0 | 10.43 / 20.57 |
| reduction, AN, part A | outputs of products | 3.46 / 6.09 |
| decoders, ABN, part A | no wrong decision | 17.59 / 33.02 |
| decoders, ABN, part A | 63 t0 | 17.50 / 32.82 |
| decoders, ABN, part A | 160 t0 | 17.56 / 32.78 |
| reduction, ABN, part A | outputs of products | 3.59 / 6.44 |
| decoders, AN, part B | no wrong decision | 0.87 / 1.47 |
| decoders, AN, part B | hermes2, per line, 1 year | 0.87 / 1.46 |
| decoders, AN, part B | pcmlike, per line, 1 year | 0.94 / 1.52 |
| reduction, AN, part B | outputs of products | 0.24 / 0.40 |
| decoders, ABN, part B | no wrong decision | 1.14 / 2.17 |
| decoders, ABN, part B | hermes2, per line, 1 year | 1.15 / 2.18 |
| decoders, ABN, part B | pcmlike, per line, 1 year | 1.21 / 2.22 |
| reduction, ABN, part B | outputs of products | 0.24 / 0.37 |

| outputs | part A, nJ | part B, nJ |
|---|---|---|
| no error | 5.18 / 9.77 | 0.45 / 0.75 |
| one wrong output | 13.05 / 17.99 | 4.52 / 5.11 |
| two wrong outputs, values in A | 25.07 / 32.27 | 8.74 / 9.67 |
| equal values half a turn apart | 5.18 / 9.78 | 0.45 / 0.75 |
| three wrong outputs, values in A | 20.97 / 27.63 | 5.16 / 5.89 |
| one flag, repaired | 5.43 / 10.06 | 0.67 / 0.99 |
| one flag, rejected | 5.42 / 10.04 | 0.67 / 0.99 |
| two flags, repaired | 9.54 / 14.44 | 4.51 / 5.11 |
| two flags, rejected | 5.66 / 10.31 | 0.88 / 1.23 |
| more than two flags | 5.20 / 9.80 | 0.45 / 0.76 |

  The decoders take 10.4 nJ (AN) and 17.6 nJ (ABN) of a product of part A, 3.5 and 5.4 % of their array, about twice as much with the delays of the cells, whether decisions are wrong or not. To solve for one flagged output costs 0.25 nJ (part A) and 0.22 nJ (part B) more than an output without an error; for two the window takes 9.5 nJ against 25.1 nJ for the search for two unknown ones in part A, 4.5 against 8.7 nJ in part B.
- **Part A**: share of the products delivered right, and energy of a product with everything that stands behind the array (`totals.csv`: decoders, reduction mod q, check, buffers, and the digital transform for every rejected product), zero delay / with the delays of the cells:

| time, t0 | three references: right | four references: right | AN per digit, four references: right | ABN per digit, four references: right | three references: nJ | four references: nJ | AN per digit, four references: nJ | ABN per digit, four references: nJ |
|---|---|---|---|---|---|---|---|---|
| 25 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 234.9 / 239.4 | 236.4 / 242.2 | 320.4 / 338.0 | 360.2 / 383.3 |
| 40 | 0.9730 | 0.9962 | 1.0000 | 1.0000 | 237.4 / 242.3 | 238.7 / 244.6 | 320.4 / 338.0 | 360.2 / 383.3 |
| 63 | 0.4753 | 0.7037 | 1.0000 | 1.0000 | 269.8 / 282.2 | 266.7 / 278.4 | 320.4 / 338.0 | 360.2 / 383.3 |
| 100 | 0.0063 | 0.0214 | 0.9993 | 0.9999 | 298.8 / 318.1 | 314.7 / 337.5 | 320.6 / 338.2 | 360.3 / 383.3 |
| 160 | 0.0000 | 0.0000 | 0.9615 | 0.9818 | 299.2 / 318.6 | 316.1 / 339.2 | 324.1 / 342.4 | 361.8 / 385.2 |

  The digital transform takes 64.2 / 79.2 nJ. **With it behind the array the code does not pay at any of the five times.** At 100 and 160 t0, where almost every product of the plain array is wrong, AN per digit with four references takes 320.6 / 338.2 and 324.1 / 342.4 nJ against 298.8 / 318.1 and 299.2 / 318.6 nJ for three references, 6 to 8 % more, and against 314.7 / 337.5 and 316.1 / 339.2 nJ for four. It comes close to four references: 5.9 and 8.0 nJ more with zero delay, 0.8 and 3.2 nJ with the delays of the cells, less than the glitches of its own decoders (10.2 nJ) and, but for the 8.0 nJ, less than the step of its interconnect to a second tile (7.4 nJ). The expectation above, that the code pays where most products are wrong, is not met. All four schemes take 4.0 to 5.6 times the digital transform there. E30, with the array in proportion to the conversions and without decoders, saw AN within 3 % of three references at these times and below four; that estimate, and E30's energies from which on the code pays, are replaced by these tables.
- **What a recomputation would have to cost** (`break_even.csv`), nJ, zero delay / with the delays of the cells, from which on the code in front of four references takes less energy than the references alone:

| time, t0 | AN, against three | AN, against four | ABN, against three | ABN, against four |
|---|---|---|---|---|
| 25 | 2 801 256 / 3 232 429 | - | 4 105 564 / 4 716 286 | - |
| 40 | 3 142 / 3 628 | 21 412 / 24 459 | 4 618 / 5 306 | 31 805 / 36 282 |
| 63 | 161 / 186 | 245 / 281 | 237 / 272 | 380 / 433 |
| 100 | 86 / 99 | 70 / 80 | 126 / 145 | 111 / 126 |
| 160 | 90 / 104 | 73 / 82 | 128 / 147 | 111 / 126 |

  The row of 25 t0 rests on 2 rejected products of 65 536. From 100 t0 on the code pays where a rejected product costs more than 70 to 90 nJ with zero delay and 80 to 104 nJ with the delays of the cells (AN): more than this digital transform, against four references by 0.8 nJ with the delays of the cells at 100 t0, and less than a second run of the array (222.3 nJ), which helps only after a new calibration or a new writing. What is not priced (Limits) would raise these energies; with the interconnect in proportion to the subarrays (Arrays) those of AN would be 7.4 to 7.7 nJ lower. What the code buys is not energy but right products: at 63 t0 all 65 536 products come out right against a share of 0.7037 with four references alone, at 160 t0 a share of 0.9615 against none. It also buys time: the digital transform takes 12 860 ns (E26.2), more than the 11 140 ns of a product of the plain array, so where every product is rejected one unit behind the references alone does not keep the pace of the array; behind AN it computes 0.07 % (100 t0) and 3.8 % (160 t0) of the products again. Three references, the cheapest scheme in 34 of the 35 cases, are the one of the four that has repaired wrongly after errors of the cells (19 wrong transforms in E29, none in the 4 259 840 products here); after an input line that is open four references do so, too (E27.2).
- **Part B**, a transform in 32 sub-transforms, for the 11 cases in which four references alone deliver at least 1 % right and reject at least 0.1 %:

| device, calibration, time | three references: right | four references: right | AN per digit, four references: right | ABN per digit, four references: right | three references: nJ | four references: nJ | AN per digit, four references: nJ | ABN per digit, four references: nJ |
|---|---|---|---|---|---|---|---|---|
| hermes1, two-point, per line, 0 | 0.0611 | 0.1274 | 0.9311 | 0.9546 | 453.7 / 469.2 | 602.4 / 633.4 | 708.2 / 746.0 | 796.0 / 845.4 |
| hermes1, two-point, per line, 1 h | 0.0218 | 0.0501 | 0.8531 | 0.8845 | 453.5 / 469.1 | 603.3 / 634.6 | 722.6 / 761.7 | 809.6 / 860.1 |
| hermes2, two-point, population, 0 | 0.3099 | 0.4205 | 0.9806 | 0.9846 | 452.6 / 467.8 | 579.9 / 608.0 | 689.6 / 725.9 | 783.9 / 832.2 |
| hermes2, two-point, population, 1 h | 0.1474 | 0.2233 | 0.9418 | 0.9501 | 453.4 / 468.9 | 594.5 / 624.5 | 700.7 / 737.9 | 793.1 / 842.3 |
| hermes2, two-point, population, 1 day | 0.0214 | 0.0388 | 0.7176 | 0.7575 | 453.5 / 469.1 | 602.5 / 633.8 | 730.5 / 770.5 | 819.2 / 870.7 |
| hermes2, two-point, per line, 30 days | 0.9651 | 0.9927 | 1.0000 | 1.0000 | 419.9 / 431.3 | 446.8 / 462.7 | 675.1 / 710.3 | 773.8 / 821.4 |
| hermes2, two-point, per line, 1 year | 0.8277 | 0.9335 | 0.9999 | 0.9999 | 435.2 / 448.2 | 495.8 / 515.7 | 676.8 / 712.1 | 774.3 / 821.9 |
| pcmlike, two-point, population, 1 h | 0.4250 | 0.5453 | 0.9922 | 0.9967 | 450.9 / 465.9 | 566.4 / 593.0 | 686.0 / 722.0 | 778.4 / 826.4 |
| pcmlike, two-point, per line, 1 day | 0.9877 | 0.9977 | 1.0000 | 1.0000 | 413.0 / 423.7 | 429.5 / 444.2 | 674.8 / 709.9 | 773.8 / 821.3 |
| pcmlike, two-point, per line, 30 days | 0.4494 | 0.6332 | 0.9972 | 0.9977 | 449.9 / 464.7 | 566.4 / 592.7 | 682.1 / 717.8 | 777.6 / 825.4 |
| pcmlike, two-point, per line, 1 year | 0.0118 | 0.0307 | 0.8187 | 0.8301 | 453.4 / 469.0 | 603.4 / 634.8 | 726.4 / 765.8 | 816.6 / 867.7 |

  A sub-transform of 16 points computed again takes 1.48 / 1.65 nJ, the search for two errors 8.7 / 9.7 nJ and the search that ends in a rejection 5.2 / 5.9 nJ. So three references with a recomputation are the cheapest of the four schemes in every one of the 30 cases, in both simulations, and the codes are the dearest: their slices add 234 (AN) or 324 nJ to an array of 380.6 nJ to save at most 48 / 53 nJ of recomputation and, against four references, up to 147 / 160 nJ of searches; the smallest distance of a code to four references is 106 / 113 nJ. In 17 of the 30 cases three references reject more than nine sub-transforms in ten: cheapest there means that the digital unit computes the transform. The checks of the references alone are those with repairs by division, which E26.2 found dearer than a repair by trial or none. A code pays from 5.6 nJ per recomputed sub-transform on in the best case (`hermes1`, per line, first read, against four references).
- **Rule 7** (`outcomes.csv`): behind AN it delivers 28 of 2 649 316 right products less than rule 5, behind ABN 0 of 2 666 672; alone it delivers 149 of 1 620 265 less. No product comes out wrong with either (G3).
- **Limits: what is not priced.** The sums over the slices and over the digits are those of NeuroSim's model and lie in the energy of every array (its accumulation, 51.2, 60.8 and 70.4 nJ in part A). Not priced are the addition there of what a decoder names, and the sign that the sum then needs; the registers from which the lanes take the digit outputs and the reduction takes the sums (the sums are 7 to 10 bits wider for a code); the leakage of the array (in the table above; per transform 3.3, 5.8 and 6.1 nJ in part B); in part A the digital transform while it waits (1.03 mW in E26.1, 11.0 nJ over the 1071 cycles of a product; behind the references alone it does not wait where every product is rejected) and the inputs of a product until its verdict; in part B a second buffer of 16 words for the search for two errors (E26.2). Each of these weighs on the codes as much as on the references alone, or more.
- **Limits: pace.** The decoders run at 10 ns and four outputs per cycle in part A, one in part B, enough for a product (G4: 832 of 1071 and 1041 cycles, 208 of 269) with the 13 digits spread evenly over it, as the testbench sends them. In part A NeuroSim's converters and shift-adds take 360 ns of the 824 and 801 ns of a digit, less than the 640 ns of four lanes, so an array that hands its digits on at their pace needs eight lanes or registers that hold them; in part B they take 174 ns, more than the 160 ns of the one lane. With A = 23 and B = 5 the next outputs come after 1041 cycles, while the reads of the buffer after the longest verdict end at cycle 1048 (E26.1): a repair of two unknown errors, which no product behind a code needed in part A, would take a second buffer.
- **Limits: models.** The energy of the array is that of NeuroSim's model at 130 nm and 1.3 V, that of the circuits comes from the library at 130 nm and 1.8 V, without wires, as in E26.1. With all logic at 1.3 V, and a clock that it then meets, the circuits and the digital transform would take (1.3/1.8)^2 = 0.52 of their energy, while the additional slices cost what they cost now: from 63 t0 on AN would lie further behind (at 100 t0, zero delay, 46 nJ more than three references instead of 22, and 38 more than four instead of 6); at 25 and 40 t0 its distance to three references would shrink from 85 and 83 to 79 and 78 nJ. In part B the distance of AN to three references would shrink in 29 of the 30 cases; in no case of either part would a code take less than the references alone. The decoders of part B are priced on windows with at most 23.5 digit outputs with an error per sub-transform (188 and 184 in 8), and 13 (AN) and 16 (ABN) of the 30 cases have more wrong decisions than that (E30: up to 346 and 396); this favours the codes. The codes are those that E30 found best among constants of the same number of slices; a constant chosen for the currents of its stored matrix as well could be cheaper.
