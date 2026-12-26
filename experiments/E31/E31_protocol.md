# E31 protocol: the check under errors of the array that the device models leave out

Plan: `experiments/E31/E31_config.py`; code: `experiments/E31/E31_other_errors.py`; independent check: `experiments/E31/independent/e31_check.py`.

## Why
- The events of E1 to E24 come from drift, those of E25 and E29 from programming errors, drift and read noise fitted to measurements. An array has other errors: cells that are stuck, the resistance of its lines, a temperature that has changed since the calibration, offsets of the converters and noise that is fresh in every conversion; or a whole line gives nothing. Some of them give events of more than one level, and part of these have values outside the alphabet.
- What the check promises does not use the cause of an error: three references see any one to three wrong coefficients, four any one to four, and one wrong coefficient of any value is repaired. The miss probability of one reference and the repair of two errors with values in A do use the values. This experiment puts the other errors on top of the devices, in growing size, and counts which of these hold.
- One kind of error is outside every check of this form (E0.1, Scope): when an input line fails, all rows work on the same wrong input x', the outputs are the right transform of x', and reference r compares them with x_r alone. It is counted here together with a test that sees it, the sum of the inputs. An input line can also be lost in part, in some of the slices or behind one of its rows; then the slices or the rows do not all work on the same input, the outputs are not the transform of x', and what the references make of it is counted exactly.

## Definitions
- **Arrays**: (a) one array of 256 rows, 2-bit cells, the transform of 256 points mod 7681, drift model of E1 at 160 t0, 128 instances, 1024 uniform inputs; (b) 16 rows, 1-bit cells, one sub-transform of 16 points of E29, device `pcmlike` of E25 one day after programming, 256 instances, 4096 uniform inputs. The inputs of an instance, `default_rng([311, rows, k]).integers(0, q, (rows, products))`, are the same in every case.
- **Levels**: the conductance of a cell in levels, as the converter sees it. (a) w (tau / t0)^(-nu) / (tau / t0)^(-mean nu) with the exponents of `TraceModel.instance(31000 + k)`; (b) `deviations` of E25 with the population calibration, `rng = default_rng([3100, 16, k])` and `ref_rng = default_rng([3100, 16, k, 7])`.
- **Errors on top**, each size a case of its own, the same draws for every size (`rng = default_rng([3100, rows, k, 1])`; for each slice, least significant first: uniform numbers u for every cell, normal numbers z for every cell, normal numbers y for every line):
  - *stuck cells*, share p: cells with u < p/2 at level 0, with u > 1 - p/2 at the highest level. In arrays of phase-change cells 98.4 % to more than 99 % of the unit cells could be programmed (Le Gallo et al., Nat. Electron. 2023), so the sizes go up to 1e-2, just below the 1.6 % of the first figure;
  - *line resistance*, r: resistance of one segment of a line times the conductance of a cell at the highest level. 0.35 ohm between two cells, as Rasch et al., Nat. Commun. 2023, assume, is r = 1.75e-6 for a cell of 200 kohm and 8.75e-6 for one of 40 kohm. The whole network of resistors is solved: every input line has its driver one segment before its first row, every output line its converter, a virtual ground, one segment behind its last cell, and an input digit of 0 holds its line at 0 V. The network is linear in the inputs, so the level of cell (i, j) as the converter sees it is the current that input j alone sends into the converter of output i. A cell below level 0 carries no current in the network; its level is added to what the network gives for it. `largest_loss_of_a_cell`: the largest 1 - (level behind the network) / (level before it) over all instances and all cells whose target and whose level before the network are above 0;
  - then the **calibration**: offset and gain of every output line fitted to its cells by least squares, as `two-point, per line` of E25 with its rule for a line of one level (the gain from its own cells if that level is above 0, else the offset), in every case, the case without other errors included. Stuck cells, which the readout shows, are left out of the fit. `stuck_cells`: the stuck cells of all instances of the array together, those whose target is the level they are stuck at included;
  - *temperature*, s: after the calibration every level is multiplied by 1 + s z. This is the spread between the cells alone; a change that all cells, or all cells of one level, have in common is not modelled. s is not a measured value: it is increased until the array fails;
  - *converter offset*, c levels: c y is added to every conversion of a line, the offset that the calibration leaves;
  - *noise of every read*, v levels: a fresh normal error of standard deviation v is added to every conversion (`default_rng([312, rows, k, place of the case])`, the place among the cases of its array in `errors.csv`, counted from 0; one number for every output and product, slice by slice within every input digit, least significant first);
  - *dead input line*: input j counts as 0 in every row and slice; *dead input line of one slice*: only in slice t, as when every slice has its own array and drivers; *dead output line*: slice s of output i reads 0 (`default_rng([3100, rows, k, 2])`: j, i, s, t in this order). Each once on the device and once on an array without any other error (`nothing else`);
  - *all together*: every error at a small size (`TOGETHER` in the plan), no dead line.
  - The converter gives no code below 0 or above its highest one (1023 with 256 rows, 31 with 16 rows: 10 and 5 bits, as in E1).
- **Failures of an input line, exactly** (`input_lines.csv`): for every line j, dead in one slice, in several, or in all slices that hold weights of the line, and for every line open behind a row (the rows behind the break get 0), in every slice or in one. A failure without a weight behind it gives no error and is not counted; a set of slices counts with all its slices, so several sets can give the same error. The error is x_j times a fixed vector mod q, so the places that a decoder names are the same for every x_j and the values grow with it: `missed_by_r` and `silent` hold for every x_j from 1 to 7680, a wrong repair of three references too; four references (rule 5) ask for two values in A, `four_wrong_repair` counts the failures with at least one such x_j and `..._values` the pairs of a failure and an x_j. `..._wrong_past_the_input_sum`: failures whose wrong product the input sum passes, for four references with at least one such x_j. `four_no_half_turn`: the same for rule 5 without the pairs of equal values at two outputs i and i + n/2, whose syndromes s1 and s3 are 0.
- **Event**: a conversion whose code is not the right one; its level is the difference, that is the rounded residual or what the range of the converter leaves of it. With a dead input line the residual is taken against the sum without that input, so the line itself gives no event. `events_over_one_level` and `events_outside_A`: share of the events with |level| > 1, and with a value that is not in A. A level of +-2 is in A, since 2 x 2^e is the next power of two, where 2^(e + 1) is a weight of the array.
- **Counts of a case**: wrong products and their share (bootstrap over the instances, 4000 replicates drawn by `default_rng(1)` for every entry), wrong coefficients of a wrong product, share of the wrong products whose errors all lie in A; wrong products that each reference r = 0 to 3 alone misses, in units of 1/q; the outcomes of three references (rule `all`) and four references (rule 5): repaired, rejected, silent, wrong repair, false alarm; `..._expected`: what uniform syndromes give, silent m/q^R with m the products with R + 1 or more wrong coefficients, wrong repairs m' n (q - 1)/q^3 for three and m' (n (q - 1) + n (n - 1)/2 |A|^2)/q^4 for four references with m' the products with three or more (three references repair no product with two wrongly); the exact upper limit of the products delivered wrong.
- **Input sum**: the first row of the transform is all ones, so the first output is the sum of the inputs mod q. After the repairs it is compared with the sum taken from the inputs themselves, n - 1 additions and no conversion. `wrong_past_the_input_sum`: products that the references deliver wrong and this comparison passes. (A transform without a row of ones would need one more output line of ones.)

## Predictions and gates
Of the cases of `errors.csv` other than a dead input line in every slice:
- G1: three and four references return no wrong product as clean.
- G2: four references make no wrong repair. Three references make some where many products have three wrong coefficients or more; their number is compared with that of uniform syndromes.

Of every case:
- G3: no right product is rejected or changed.
- G4: with a dead input line j and no other error every wrong product is returned as clean, by three references if j >= 3 and by four if j >= 4, and none otherwise: reference j alone sees it.
- G5: nothing that four references deliver wrong passes the input sum.

Of `input_lines.csv`:
- G6: three references reject every line that is dead in some, but not in all, of the slices that hold its weights.
- G7: the input sum sees everything that three references deliver wrong of a line that is dead or open in every slice.
- Four references do take some of these failures for two errors (the first run, below); no gate. The lines drawn for `errors.csv` hold none of them, so G2 and G5 say nothing about them.
- Expected: line resistances from 1e-5 on and 1e-4 stuck cells are too much for the array of 256 rows; the line resistance changes little in the array of 16 rows. A stuck cell gives events of up to three levels in the 2-bit array and of one level in the 1-bit array, more where one line has several. A dead output line is one wrong coefficient and is repaired. A line j >= 3 that is open in every slice right behind its first row is one wrong coefficient of the transform of x': three references repair output 0 to the sum of x', and the input sum sees it.

## Known before the run
- A first run, `20261226_2342`, with the line resistance to first order, stuck cells inside the fit of their line, no range of the converter, fewer sizes, and the exact count for three references only. Its gates passed; the formula was close at r = 1e-6 only (at 1e-5 and 1e-4 it takes 37 % and 372 % of the current of a cell of the large array, the network 29 % and 85 %), and one stuck cell moved the whole line through the fit. It is not kept. The seeds are the same here, so the cases `nothing else` give the same outcomes again. An exact count after it showed that rule 5 takes some lines that are dead in one slice for two equal errors at outputs i and i + n/2: every line with an even j gives an error that repeats after n/2 outputs.
- Trials of this version with 4 instances of each array: G1 to G7 PASS; the exact count of `input_lines.csv`, which has no random part, was seen in full.

## Record
- Run `20261227_0327` (03:27 to 06:14 JST, interrupted once and resumed): tables in `results/E31/20261227_0327/`, records `records/instances.npz` (not in the history; they are attached to the releases of this repository), log `logs/E31/E31_20261227_0327.log`. G1 to G7 PASS.
- **R3** and **R4** (`experiments/E31/independent/e31_check.py`; `independent_check.txt`): PASS on every item.
- **256 rows, 2-bit cells** (`errors.csv`, 131 072 products of 128 instances in every row; the first row is the device alone, drift at 160 t0 after a calibration of every line):

| errors on top | events per product | over one level | outside A | largest | wrong products | wrong coefficients | s0 alone misses, x 1/q | three references: repaired | rejected | wrong repairs | four: repaired | rejected |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | 0.1394 | 0 | 0 | 1 | 0.1296 | 1.07 | 18.5 (13.3 to 24) | 15 787 | 1202 | 0 | 16 919 | 70 |
| stuck cells 1e-6 | 2.725 | 0.6389 | 0.311 | 3 | 0.4015 | 1.34 | 3.79 (2.31 to 5.71) | 37 583 | 15 042 | 0 | 38 354 | 14 271 |
| stuck cells 1e-5 | 22.28 | 0.6477 | 0.3621 | 4 | 0.9659 | 3.72 | 0.971 (0.489 to 1.52) | 14 874 | 111 727 | 0 | 14 922 | 111 679 |
| stuck cells 0.0001 | 212 | 0.6711 | 0.3417 | 6 | 1.0000 | 31.6 | 1.29 (0.762 to 1.88) | 0 | 131 071 | 1 | 0 | 131 072 |
| stuck cells 0.001 | 2069 | 0.673 | 0.3438 | 10 | 1.0000 | 189 | 1.17 (0.703 to 1.64) | 0 | 131 071 | 1 | 0 | 131 072 |
| stuck cells 0.01 | 1.347e4 | 0.7039 | 0.3553 | 19 | 1.0000 | 256 | 0.82 (0.41 to 1.23) | 0 | 131 072 | 0 | 0 | 131 072 |
| line resistance 1e-6 | 2.628 | 0 | 0 | 1 | 0.8720 | 2.99 | 45.8 (42.3 to 49.4) | 29 160 | 85 141 | 0 | 57 636 | 56 665 |
| line resistance 1e-5 | 8270 | 0.0441 | 0.0003706 | 5 | 1.0000 | 255 | 1.29 (0.762 to 1.88) | 0 | 131 070 | 2 | 0 | 131 072 |
| line resistance 0.0001 | 1.962e4 | 0.7352 | 0.4057 | 36 | 1.0000 | 256 | 0.879 (0.469 to 1.29) | 0 | 131 071 | 1 | 0 | 131 072 |
| line resistance 0.001 | 2.242e4 | 0.9333 | 0.7276 | 418 | 1.0000 | 256 | 0.82 (0.41 to 1.29) | 0 | 131 072 | 0 | 0 | 131 072 |
| temperature 0.002 | 0.471 | 0 | 0 | 1 | 0.3756 | 1.25 | 43.2 (37.6 to 48.8) | 38 555 | 10 673 | 0 | 47 647 | 1581 |
| temperature 0.005 | 17.2 | 0 | 0 | 1 | 1.0000 | 16.1 | 1.29 (0.82 to 1.82) | 1 | 131 071 | 0 | 2 | 131 070 |
| temperature 0.01 | 580.8 | 3.941e-8 | 0 | 2 | 1.0000 | 208 | 1.11 (0.645 to 1.64) | 0 | 131 072 | 0 | 0 | 131 072 |
| temperature 0.02 | 4521 | 0.001899 | 1.721e-7 | 3 | 1.0000 | 255 | 0.996 (0.527 to 1.47) | 0 | 131 072 | 0 | 0 | 131 072 |
| temperature 0.05 | 1.293e4 | 0.2097 | 0.02062 | 7 | 1.0000 | 256 | 0.703 (0.352 to 1.06) | 0 | 131 072 | 0 | 0 | 131 072 |
| temperature 0.1 | 1.765e4 | 0.5191 | 0.1762 | 14 | 1.0000 | 256 | 0.645 (0.293 to 1.05) | 0 | 131 071 | 1 | 0 | 131 072 |
| converter offset 0.05 | 0.7533 | 0 | 0 | 1 | 0.5276 | 1.42 | 61.8 (57 to 66.3) | 46 403 | 22 754 | 0 | 63 737 | 5420 |
| converter offset 0.1 | 14.89 | 0 | 0 | 1 | 1.0000 | 12.7 | 1.47 (0.879 to 2.11) | 1 | 131 070 | 0 | 13 | 131 058 |
| converter offset 0.15 | 143.7 | 0 | 0 | 1 | 1.0000 | 68.9 | 0.645 (0.293 to 0.996) | 0 | 131 072 | 0 | 0 | 131 072 |
| converter offset 0.2 | 608.4 | 0 | 0 | 1 | 1.0000 | 146 | 0.996 (0.527 to 1.52) | 0 | 131 072 | 0 | 0 | 131 072 |
| noise of every read 0.05 | 0.7535 | 0 | 0 | 1 | 0.5288 | 1.42 | 55.7 (51.3 to 60.2) | 46 514 | 22 798 | 0 | 63 903 | 5409 |
| noise of every read 0.1 | 14.86 | 0 | 0 | 1 | 1.0000 | 14.4 | 1.17 (0.703 to 1.76) | 1 | 131 070 | 1 | 6 | 131 066 |
| noise of every read 0.15 | 143.6 | 0 | 0 | 1 | 1.0000 | 109 | 1.35 (0.82 to 1.93) | 0 | 131 070 | 2 | 0 | 131 072 |
| noise of every read 0.2 | 606.3 | 0 | 0 | 1 | 1.0000 | 231 | 0.645 (0.293 to 1.05) | 0 | 131 071 | 1 | 0 | 131 072 |
| all together | 43.41 | 0.3324 | 0.1857 | 4 | 1.0000 | 23.3 | 0.82 (0.469 to 1.23) | 0 | 131 072 | 0 | 0 | 131 072 |

- **16 rows, 1-bit cells** (1 048 576 products of 256 instances in every row; `pcmlike` one day after programming, calibrated per line; one cell of all instances is stuck at 1e-6, without an effect):

| errors on top | events per product | over one level | outside A | largest | wrong products | wrong coefficients | s0 alone misses, x 1/q | three references: repaired | rejected | wrong repairs | four: repaired | rejected |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | 0.2009 | 0 | 0 | 1 | 0.1683 | 1.08 | 10.6 (7.27 to 14.6) | 162 710 | 13 739 | 0 | 173 692 | 2757 |
| stuck cells 1e-6 | 0.2009 | 0 | 0 | 1 | 0.1683 | 1.08 | 10.6 (7.27 to 14.6) | 162 710 | 13 739 | 0 | 173 692 | 2757 |
| stuck cells 1e-5 | 0.2506 | 0 | 0 | 1 | 0.1757 | 1.08 | 10.2 (6.94 to 14.1) | 170 132 | 14 071 | 0 | 181 107 | 3096 |
| stuck cells 0.0001 | 1.295 | 0 | 0 | 1 | 0.2990 | 1.17 | 4.92 (3.03 to 7.4) | 265 762 | 47 802 | 0 | 274 470 | 39 094 |
| stuck cells 0.001 | 10.79 | 1.864e-5 | 0 | 2 | 0.8370 | 2.1 | 1.15 (0.796 to 1.59) | 327 619 | 550 080 | 0 | 329 773 | 547 926 |
| stuck cells 0.01 | 105.1 | 0.01159 | 6.14e-5 | 2 | 1.0000 | 10.6 | 0.93 (0.762 to 1.1) | 0 | 1 048 576 | 0 | 0 | 1 048 576 |
| line resistance 1e-6 | 0.2008 | 0 | 0 | 1 | 0.1682 | 1.08 | 10.6 (7.28 to 14.6) | 162 679 | 13 721 | 0 | 173 644 | 2756 |
| line resistance 1e-5 | 0.2005 | 0 | 0 | 1 | 0.1680 | 1.08 | 10.6 (7.22 to 14.5) | 162 470 | 13 676 | 0 | 173 420 | 2726 |
| line resistance 0.0001 | 0.1983 | 0 | 0 | 1 | 0.1663 | 1.08 | 10.7 (7.55 to 14.4) | 161 019 | 13 319 | 0 | 171 733 | 2605 |
| line resistance 0.001 | 0.2984 | 0 | 0 | 1 | 0.2324 | 1.13 | 11.4 (9.15 to 13.8) | 215 122 | 28 605 | 0 | 236 185 | 7542 |
| temperature 0.002 | 0.2025 | 0 | 0 | 1 | 0.1693 | 1.08 | 9.91 (7.06 to 13.3) | 163 461 | 14 064 | 0 | 174 683 | 2842 |
| temperature 0.005 | 0.2097 | 0 | 0 | 1 | 0.1746 | 1.09 | 10.5 (7.67 to 13.8) | 168 071 | 15 033 | 0 | 180 032 | 3072 |
| temperature 0.01 | 0.2378 | 0 | 0 | 1 | 0.1957 | 1.1 | 13.2 (9.38 to 18) | 186 010 | 19 193 | 0 | 201 219 | 3984 |
| temperature 0.02 | 0.3785 | 0 | 0 | 1 | 0.2918 | 1.16 | 19.5 (15.2 to 24.7) | 260 418 | 45 544 | 0 | 294 498 | 11 464 |
| temperature 0.05 | 3.55 | 0 | 0 | 1 | 0.9485 | 2.81 | 33.5 (31.1 to 35.9) | 178 284 | 816 338 | 1 | 336 519 | 658 104 |
| temperature 0.1 | 62.69 | 8.944e-6 | 0 | 2 | 1.0000 | 14.1 | 0.945 (0.791 to 1.1) | 0 | 1 048 576 | 0 | 0 | 1 048 576 |
| converter offset 0.05 | 0.4471 | 0 | 0 | 1 | 0.3349 | 1.2 | 22.5 (19.3 to 25.8) | 287 758 | 63 443 | 0 | 334 222 | 16 979 |
| converter offset 0.1 | 2.913 | 0 | 0 | 1 | 0.8902 | 2.36 | 38.8 (35.7 to 42.1) | 266 365 | 667 123 | 3 | 430 657 | 502 834 |
| converter offset 0.15 | 19.24 | 0 | 0 | 1 | 1.0000 | 7.25 | 1.47 (1.24 to 1.71) | 706 | 1 047 844 | 0 | 1367 | 1 047 183 |
| converter offset 0.2 | 72.39 | 0 | 0 | 1 | 1.0000 | 12.2 | 0.996 (0.842 to 1.16) | 0 | 1 048 576 | 0 | 0 | 1 048 576 |
| noise of every read 0.05 | 0.4395 | 0 | 0 | 1 | 0.3360 | 1.21 | 26.1 (23.3 to 29.2) | 288 224 | 64 068 | 0 | 337 354 | 14 938 |
| noise of every read 0.1 | 2.959 | 0 | 0 | 1 | 0.9397 | 2.75 | 51 (49.3 to 52.6) | 192 613 | 792 707 | 4 | 413 974 | 571 350 |
| noise of every read 0.15 | 19.38 | 0 | 0 | 1 | 1.0000 | 10.8 | 0.945 (0.784 to 1.11) | 1 | 1 048 575 | 0 | 2 | 1 048 574 |
| noise of every read 0.2 | 72.5 | 1.315e-8 | 0 | 2 | 1.0000 | 15.6 | 1.02 (0.864 to 1.18) | 0 | 1 048 576 | 0 | 0 | 1 048 576 |
| all together | 0.9479 | 0 | 0 | 1 | 0.5670 | 1.45 | 41.8 (39 to 44.5) | 386 099 | 208 464 | 0 | 516 384 | 78 179 |

- **G1 to G3**: in the 58 cases other than an input line that is dead in every slice 21 076 791 products are wrong. Neither three nor four references return one of them as clean (one-sided 95 % limit 1.4e-7, products taken as independent), four references repair none wrongly, and no right product is rejected. Uniform syndromes would give 2.6e-5 silent products with three references, 3.1e-9 with four and 0.068 wrong repairs of four, so the run is too small to see them; it bounds what these errors add to them by the limit above. Three references make 18 wrong repairs against 14.8 of uniform syndromes, and the input sum, which sees output 0 only, passes 13 of them.
- **Which errors the arrays tolerate**: share of the products delivered right with four references. With 256 rows of 2-bit cells 0.8911 at 1e-6 and 0.1480 at 1e-5 stuck cells, 0.5677 at r = 1e-6, 0.9879 with a spread of 0.2 %, 0.9586 and 0.9587 with an offset or a noise of 0.05 levels; at the next size of each, r = 1e-5 included, at most 14 of 131 072 products. With 16 rows of 1-bit cells the line resistance changes little up to r = 1e-4; at 1e-3, where a cell loses up to 19 % of its current and the calibration of the lines takes back most of it, 0.2324 of the products are wrong against 0.1683 without it, and four references deliver 0.9928 right against 0.9974; 0.9891 with a spread of 2 % and 0.3724 with 5 %; 0.9627 and 0.4775 at 1e-4 and 1e-3 stuck cells; 0.9838 and 0.9858 with an offset or a noise of 0.05 levels, 0.5205 and 0.4551 with 0.1, hardly any with 0.15. The line resistance of 0.35 ohm between two cells of 40 kohm (r = 8.75e-6, between two sizes of the run) is too much for the large array and changes nothing visible in the small one.
- **Events outside the alphabet**: in the 2-bit array 64 to 70 % of the events of stuck cells are of more than one level and 31 to 36 % outside A; with r = 1e-5 to 1e-3 4.4 to 93 % and 0.037 to 73 %, with a spread of 5 and 10 % 21 and 52 % and 2.1 and 18 %. In the 1-bit array at most 1.2 % are of two levels, a dead output line apart (91 % of more than one). No gate depends on this, and one wrong coefficient of any value is repaired, a dead output line alone in every product; the repair of two wrong coefficients by four references does: it succeeds in 6.2 % of the products of the 2-bit array that have two at 1e-6 stuck cells and in 99 % at r = 1e-6.
- **One reference alone**: where a wrong product has fewer than 3 wrong coefficients on average, s0 misses 3.79 to 61.8 times 1/q of the wrong products (18.5 and 10.6 with the device alone); an exception are 1e-3 stuck cells in the 1-bit array (1.15), where only 3.4 % of the wrong products have all errors in A. With 3 or more s0 misses 0.65 to 1.47 times 1/q.
- **Dead lines in the simulation**; `delivered wrong` counts what the references return as clean and what they repair to a wrong product:

| array | dead line | wrong products | three references: repaired | rejected | delivered wrong | four: repaired | rejected | delivered wrong | the same with the input sum |
|---|---|---|---|---|---|---|---|---|---|
| 256 rows | input line, nothing else | 131 050 | 0 | 2047 | 129 003 | 0 | 3070 | 127 980 | 0 |
| 256 rows | input line | 131 050 | 0 | 3188 | 127 862 | 0 | 3129 | 127 921 | 0 |
| 256 rows | input line of one slice, nothing else | 131 050 | 0 | 131 050 | 0 | 0 | 131 050 | 0 | 0 |
| 256 rows | input line of one slice | 131 050 | 0 | 131 050 | 0 | 0 | 131 050 | 0 | 0 |
| 256 rows | output line, nothing else | 131 051 | 131 051 | 0 | 0 | 131 051 | 0 | 0 | 0 |
| 256 rows | output line | 131 052 | 114 132 | 16 920 | 0 | 114 234 | 16 818 | 0 | 0 |
| 16 rows | input line, nothing else | 1 048 421 | 0 | 233 433 | 814 988 | 0 | 294 865 | 753 556 | 0 |
| 16 rows | input line | 1 048 446 | 23 | 245 121 | 803 302 | 25 | 297 150 | 751 271 | 0 |
| 16 rows | input line of one slice, nothing else | 925 557 | 0 | 925 557 | 0 | 0 | 925 557 | 0 | 0 |
| 16 rows | input line of one slice | 943 109 | 16 766 | 926 343 | 0 | 17 448 | 925 661 | 0 | 0 |
| 16 rows | output line, nothing else | 970 613 | 970 613 | 0 | 0 | 970 613 | 0 | 0 | 0 |
| 16 rows | output line | 982 108 | 825 752 | 156 356 | 0 | 827 485 | 154 623 | 0 | 0 |

  A dead input line is outside the check, as predicted (G4): the references of the lines 0 to 2, or 0 to 3, see their own line, and without other errors every other product is delivered, as the right transform of a wrong input. The sum of the inputs, 255 or 15 additions, catches all of them (G5).
- **Every failure of one input line** (`input_lines.csv`, every x_j from 1 to 7680):

| array | input line | failures | s0 alone misses | s1 | s2 | three references: miss | repair wrongly | past the input sum | four: miss | repair wrongly (pairs with an x_j) | past the input sum | without half-turn pairs: repair wrongly | past the input sum |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 256 rows | dead in one slice | 1782 | 0 | 886 | 438 | 0 | 0 | 0 | 0 | 7 (350) | 6 | 0 | 0 |
| 256 rows | dead in several slices, not in all that hold its weights | 30 334 | 0 | 15 104 | 7486 | 0 | 0 | 0 | 0 | 134 (6700) | 65 | 0 | 0 |
| 256 rows | dead in all slices that hold its weights | 326 | 262 | 325 | 325 | 260 | 0 | 0 | 259 | 0 (0) | 0 | 0 | 0 |
| 256 rows | open behind a row, in every slice | 65 280 | 769 | 769 | 769 | 0 | 253 | 0 | 0 | 261 (1 935 690) | 4 | 259 | 2 |
| 256 rows | open behind a row, in one slice | 453 833 | 0 | 1169 | 1753 | 0 | 3 | 3 | 0 | 10 (428) | 10 | 4 | 4 |
| 16 rows | dead in one slice | 187 | 0 | 91 | 51 | 0 | 0 | 0 | 0 | 0 (0) | 0 | 0 | 0 |
| 16 rows | dead in several slices, not in all that hold its weights | 122 153 | 0 | 56 744 | 24 064 | 0 | 0 | 0 | 0 | 34 (1700) | 14 | 0 | 0 |
| 16 rows | dead in all slices that hold its weights | 4366 | 270 | 4365 | 4365 | 268 | 0 | 0 | 267 | 0 (0) | 0 | 0 | 0 |
| 16 rows | open behind a row, in every slice | 240 | 17 | 17 | 17 | 0 | 13 | 0 | 0 | 13 (92 210) | 0 | 13 | 0 |
| 16 rows | open behind a row, in one slice | 2640 | 0 | 155 | 223 | 0 | 0 | 0 | 0 | 0 (0) | 0 | 0 | 0 |

  Three references reject every line that is dead in some of the slices (G6), and s0 alone sees every one of them. A line j >= 3 that is open behind its first row in every slice is repaired to the transform of x', and the input sum sees it (G7); of the 453 833 lines open behind a row in one slice of the 2-bit array three are repaired wrongly for every x_j and pass the input sum, where uniform syndromes would give 1.9. **Four references are weaker here**: rule 5 takes 7 of the 1782 lines and slices of the 2-bit array, each for 50 of the 7680 values of x_j, for two equal errors half a turn apart, and in 6 of the 7 the input sum does not see it. Without these pairs (a rejection when s1 = s3 = 0) rule 5 repairs no line that is dead in some slices wrongly, and gives up 7.8e-5 of the pairs of errors with values in A with 256 outputs, 1.3e-3 with 16. Of the lines open behind a row four references repair 261 and 10 wrongly in the 2-bit array, 252 of them the lines j >= 4 open behind their first row, which the input sum sees; it passes 4 and 10 of these failures, 2 and 4 without the half-turn pairs.
- **Limits**: one line fails at a time. Two dead input lines j, k >= 3 (>= 4 with four references) pass the references and the input sum when their inputs add up to 0 mod q, two exchanged lines of these always. Not modelled: a change of temperature that the cells have in common, converters and cells that are not linear, the access devices, and errors that grow while the array computes.
