# E19.4 protocol: drift exponents that neighbouring cells have in common

Plan: `experiments/E19.4/E19_4_config.py`; code: `experiments/E19.4/E19_4_common_drift.py`; independent check: `experiments/E19.4/independent/e19_4_check.py`.

## Why
- Every experiment before draws the drift exponent of a cell independently of its neighbours. In an array the exponents can have a part in common along a line or within a region, from the process or from the way the cells were programmed. The law of the lines (E19.2, E19.3), by which a line is wrong with its own chance whatever the others do, rests on independent residuals, and an exponent that an input line has in common makes many outputs wrong together. Whether the misses of one reference and the checks with three and four references keep their properties was not known.

## Definitions
- **Common part**: the normal draw of an exponent is sqrt(1 - r) times a draw of the cell plus sqrt(r) times a draw of its group, so that its variance stays the same and a share r of it is in common. Groups: `output line`, the 256 cells of one output in one slice; `input line`, the cells of one input in all slices; `block`, 16 x 16 cells of one slice. r = 0.1 and 0.5. A part that the whole array has in common is a common factor, which the calibration removes (E31, E31.1, E31.3); it is not counted here.
- **Part A**: the array of E1 (256 rows, 2-bit cells, 1-bit digits, no programming or read noise), 24 instances for each case, four drift scales s (spread of the exponent times ln(t / t0), as in E7.2) chosen for about 1, 5, 20 and 80 events per transform with normal residuals. A part in common makes the residuals of a line add up, so the scale for a given number of events is smaller, and the events are spread less evenly over the lines and instances than normal residuals would be; the mean number of events in the table is the counted one.
- **References**: s_0 and s_128 together, as in E7.2, with 4096 inputs for the chances and 4096 others for the misses.
- **Laws**: `lines` as in E7.2; `digits`, the digits of the inputs independent and everything within a digit as it was seen: P(S = 0) from the product over the digits of the characteristic functions of the part of S that a digit gives, less P(K = 0) from the shares of inputs without an event in each digit. It makes no assumption on the lines.
- **Part B**: single products of 16 and 4 rows mod 7681, 1-bit cells and digits, the three device fits of E25 with their programming noise and drift and a read noise that is new at every conversion, as in E29.3, for the calibrations `population` and `per line, no noise`; half of the variance of the exponent in common, blocks of 4 x 4 cells; 128 instances, 1024 inputs at each of five times. `delivered_right`: right or repaired by four references with rule 7.
- **Checks** of every output: three references with one error to repair, four with rule 7.
- **Seeds**: part A cells `[1941, i, k]`, inputs `[1942, i, k, j, side]` with case i, instance k, scale j and side 0 for the chances, 1 for the misses, the inputs of the drift scales `default_rng(1940)`, 24 of them; part B exponents `[1943, 0, i, n, d, k]`, programming `[1943, 1, n, d, k]`, inputs `[1943, 2, n, d, k, j]`, noise `[1943, 3, i, c, n, d, k, j]` with rows n, device d, calibration c, time j. A generator gives the normals of all cells, slice by slice, then those of the groups; the inputs of part A come in blocks of 1024; the generator of the programming errors gives two arrays for every slice, of which the first is used; the noise is drawn as in E29.3.

## Predictions and gates
- G1: the misses of all cases of part A together are within 10 % of the law of the digits.
- G2: no wrong output passes as clean, with three or four references, in both parts.
- G3: no wrong repair with four references and rule 7.
- Expected: the law of the lines falls short where a part is in common, because the lines of a digit are wrong together when many of its input bits are set.

## Known before the run
- A short run with 2 instances of part A and 4 of part B: the count was 0.93 (0.83 to 1.04) times the law of the digits and 1.38 times the law of the lines; G2 and G3 held. The law of the digits was put into the plan after a first short run had shown the count up to 2.3 times the law of the lines.

## Checks
- R3: the independent check draws the exponents and builds the arrays from the definitions, computes both laws with code of its own and recomputes every table from the records. R4: every number in the Record traces to a table, the records or the log.

## Record
- Run `20261231_0358` (03:58 to 05:59 JST): tables in `results/E19.4/20261231_0358/`, records `records/instances.npz` (not in the history; they are attached to the releases of this repository), log `logs/E19.4/E19.4_20261231_0358.log`. G1 to G3 PASS.
- **R3** and **R4** (`experiments/E19.4/independent/e19_4_check.py`; `independent_check.txt`): PASS on every item.
- **The checks keep their properties.** Of 17 645 790 wrong outputs in both parts none passes as clean with three or with four references (one-sided 95 % limit 1.7e-7); four references with rule 7 repair none wrongly, three references 9, 7 in part A and 2 in part B (`one_array.csv`, `small_arrays.csv`).
- **The misses of one reference follow the law of the digits, not that of the lines** (part A; `one_array.csv`, s_0 and s_128 together, all four scales of a case in the last columns): over all cases 10 557 misses are 0.987 (0.962 to 1.009) times the first and 1.33 (1.24 to 1.43) times the second. The cases are compared at about the same number of events, not at the same time: the drift scale for about one event is 0.00596 without a common part and 0.000915 for an output line with 50 %.

| in common | misses, 1/q, by the mean number of events | at two events, 1/q | counted over the law of the lines | over the law of the digits | variance over mean of the number of events, at about 20 | repaired by 3 / 4 references |
|---|---|---|---|---|---|---|
| independent | 64.6 at 1.05; 29.3 at 5.34; 0.703 at 21.1; 1.17 at 83.7 | 217 | 1.05 (0.99 to 1.11) | 0.99 (0.95 to 1.04) | 1.53 | 11 %, 18 % |
| output line, 10 % | 23.1 at 1.25; 29.5 at 5.76; 1.25 at 23.1; 1.21 at 89.7 | 178 | 1.41 (1.11 to 1.78) | 0.91 (0.85 to 0.97) | 4.33 | 16 %, 19 % |
| output line, 50 % | 15.6 at 1.48; 24.9 at 6.54; 7.49 at 21.4; 1.17 at 79.5 | 194 | 2.30 (1.36 to 3.15) | 1.10 (1.04 to 1.15) | 5.7 | 20 %, 22 % |
| input line, 10 % | 50.3 at 1.06; 28.4 at 5.36; 0.899 at 21; 1.17 at 83.1 | 180 | 1.03 (0.95 to 1.11) | 1.00 (0.93 to 1.07) | 2.77 | 11 %, 18 % |
| input line, 50 % | 36.4 at 1.2; 39.9 at 5.78; 10.8 at 22.1; 1.02 at 86.1 | 193 | 1.30 (1.16 to 1.48) | 0.98 (0.94 to 1.03) | 47.1 | 13 %, 21 % |
| block, 10 % | 56.6 at 1.29; 25.4 at 6.24; 1.21 at 24.2; 0.703 at 92.8 | 198 | 1.14 (1.05 to 1.24) | 0.96 (0.91 to 1.01) | 4.69 | 12 %, 18 % |
| block, 50 % | 54 at 0.646; 74.8 at 3.74; 29.7 at 17.8; 1.33 at 80.3 | 352 | 2.07 (1.85 to 2.33) | 0.99 (0.93 to 1.05) | 27.3 | 14 %, 20 % |

  Without a common part the law of the lines is close (E19.2, E19.3), with half of the variance in common along an output line or in a block about half of the misses are outside it. Lines that share exponents, and a line whose residuals add up, are wrong together for the same input bits, which only the law of the digits has. By case the ratio to this law is 0.91 to 1.10; for an output line its interval does not contain 1. It is no closed form: it takes the sums of every digit from 4096 other inputs of the same array, and where the events of a transform lie in one digit it gives what was seen there.
- **A mean of about 20 events is no longer enough.** Without a common part the misses are at 1/q from a mean of about 20 events on. With half of the variance in common they are still 7.5/q (2.0 to 15) at 21 events along an output line, 11/q (6 to 16) at 22 along an input line and 30/q (15 to 46) at 18 in a block. The events are spread unevenly over instances and inputs, with a variance of up to 47 times the mean there, so that transforms with few events stay frequent. 86 % to 98 % of these misses come from transforms with fewer than 17 events; those with 17 and more miss 1.5/q (1.0 to 2.2) for an output line, 0.7/q (0.2 to 1.4) for an input line and 1.3/q (0.7 to 2.3) for a block (`records/instances.npz`, exact 95 % intervals). For an output line two of the 24 instances hold 61 % of them, so the rate belongs to these draws. At about 80 events every case is at 0.70/q to 1.33/q, and the interval of each contains 1/q. With a tenth of the variance in common the misses at about 20 events are 0.9/q to 1.25/q.
- **On small arrays with fitted devices a common part changes how often a product is right, not what the checks do** (part B; events of a product and the share delivered right by four references with rule 7; `small_arrays.csv`; left out are rows of 4 with calibrated lines, which deliver at least 0.9991 in every case, `hermes2` on 4 rows after a day, at least 0.9999, and `hermes1` on 16 rows, which delivers none):

| rows | device | calibration | time | independent | output line | input line | block |
|---|---|---|---|---|---|---|---|
| 16 | hermes2 | population | 1 day | 10.3, 0.012 | 19.6, 0.000 | 10.1, 0.014 | 12.2, 0.005 |
| 16 | hermes2 | population | 1 year | 33.7, 0.000 | 93.6, 0.000 | 33.3, 0.000 | 45.7, 0.000 |
| 16 | hermes2 | per line, no noise | 1 day | 2.07, 0.664 | 1.81, 0.731 | 2.05, 0.671 | 2.03, 0.675 |
| 16 | hermes2 | per line, no noise | 1 year | 7.74, 0.025 | 5.35, 0.119 | 7.7, 0.032 | 7.39, 0.033 |
| 16 | pcmlike | population | 1 day | 16.8, 0.001 | 98.6, 0.000 | 17, 0.008 | 29.8, 0.000 |
| 16 | pcmlike | population | 1 year | 115, 0.000 | 357, 0.000 | 117, 0.000 | 165, 0.000 |
| 16 | pcmlike | per line, no noise | 1 day | 0.994, 0.919 | 0.272, 0.997 | 1.04, 0.895 | 0.927, 0.928 |
| 16 | pcmlike | per line, no noise | 1 year | 16.4, 0.000 | 3.46, 0.353 | 16.9, 0.003 | 14.5, 0.001 |
| 4 | hermes1 | population | 1 day | 0.965, 0.920 | 1.02, 0.915 | 0.959, 0.919 | 1.04, 0.904 |
| 4 | hermes1 | population | 1 year | 2.08, 0.733 | 2.38, 0.675 | 2.08, 0.733 | 2.54, 0.645 |
| 4 | hermes2 | population | 1 year | 0.0649, 1.000 | 0.126, 0.998 | 0.0526, 1.000 | 0.145, 0.997 |
| 4 | pcmlike | population | 1 day | 0.0138, 1.000 | 0.102, 0.998 | 0.0177, 1.000 | 0.131, 0.999 |
| 4 | pcmlike | population | 1 year | 0.703, 0.953 | 1.72, 0.859 | 0.679, 0.948 | 1.82, 0.814 |

  A part in common along an output line or in a block costs most where the line is not calibrated: the deviations of a line add up, and `pcmlike` on 16 rows with the population calibration falls after an hour from 0.52 to 0.00 with a part in common along an output line and to 0.22 with blocks. With lines calibrated at the time of the read the calibration takes the common part of an output line away. Since the variance of a cell is kept, half of it is then gone, and the arrays have fewer events than with independent exponents; delivered right are 0.85 against 0.08 for `pcmlike` on 16 rows after 30 days. A part in common along an input line changes the share by at most 0.084. On 4 rows with the population calibration the largest loss is 0.14, `pcmlike` with blocks after a year.
- **What this says**: that wrong values in one to three outputs (one to four with four references) are seen is proven and does not rest on independent cells. For more wrong outputs a miss needs every sum at 0, about 1/q^3 for three references; these outputs cannot test that; they show only that with a common part at most 1.7e-7 of all wrong outputs are missed (95 %). A mean number of events from which one reference misses 1/q does depend on them; such a number (E7.1, E7.2) must be given for the events of a transform, or with the assumption of independent exponents. No measured size of a common part is known to us; 10 % and 50 % are assumptions.
- **Limits**: normal exponents, one part in common at a time; only the exponents have it, not the programming errors or the noise. One geometry in part A.
