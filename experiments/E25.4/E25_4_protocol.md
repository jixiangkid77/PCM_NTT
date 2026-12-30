# E25.4 protocol: the storage geometries on fitted devices with a read noise that is new at every conversion

Plan: `experiments/E25.4/E25_4_config.py`; code: `experiments/E25.4/E25_4_geometries_new_noise.py`; independent check: `experiments/E25.4/independent/e25_4_check.py`.

## Why
- E25.2 finds shares of zero sums at two events between 5.9/q and 412/q in the storage geometries of E7, with one draw of the read noise for all conversions of a cell. E25.3 shows for cells and digits of one bit that a noise that is new at every conversion raises the share on 4 rows from 5.8/q to 84/q, because the events no longer lie in a few lines. The two limits were not known for the other geometries.

## Definitions
- **Cells and inputs**: those of E25.2 (seed `[2500, m, c, n, 1, k]` with device m, cell bits c, rows n, instance k), the first 64 of its 128 instances, sixteen geometries, 4 and 8 rows, three device fits, five times, both calibrations, 2048 inputs for each instance and time.
- **Noise**: the residual of a conversion is D x plus a normal draw with the variance V x^2, x the values of the input digit, D the deviations of the cells without noise and V the variances of their noise at a digit of 1, in levels. The calibration of every line is fitted to its cells without noise. A conductance below 0 is not cut off, as in E25.3.
- **Zero sums**: transforms with S_0 = 0 at K events, whether or not the output is right.
- **Laws**: the closed form of E7 (independent values, equally likely), and independent decisions, each with its own chance for each level up to 2 (higher levels added to it, chances below 1e-9 left out), averaged over 2048 drawn inputs. Laws and counts are compared for instances and times with at most 50 events on average and at least 20 transforms with 2 to 16 events.
- **Tables**: `zero_sums.csv` by geometry, rows and K, with the counts of E25.2 for the same cells and inputs and the noise kept, taken where that experiment has laws; `cases.csv` by geometry, device, rows, calibration and time. Intervals: 4000 bootstrap replicates over instances, the cases with the same cells kept together; `exact` from the count alone.
- **Seeds**: noise `[2540, m, c, n, d, i, k]` with digit bits d and calibration i, a normal number for each line and input, in blocks of 512 inputs, digit by digit; chances `[2540, m, c, n, d, i, k, j]` at time j.

## Predictions and gates
- R0: with the one draw of E25 put back the cells are those of E25.2, and the generator stands where the inputs of E25.2 begin.
- G1: no zero sum with one event.
- Expected: at two events the shares lie closer together than with the noise kept, near those of independent decisions, and none is as low as 5.9/q.

## Known before the run
- A short run with 2 instances: R0 and G1 passed; four cases of geometry and rows had 2000 transforms with two events or more, with shares of 25/q to 193/q. The levels in the law and the smallest count were set after it to shorten the run.

## Checks
- R3: the independent check builds the cells from the device fits, the conversions with noise of its own and the laws with code of its own, and recomputes every table from the records. R4: every number in the Record traces to a table, the records or the log.

## Record
- Run `20261231_0131` (01:31 to 03:11 JST): tables in `results/E25.4/20261231_0131/`, records `records/cases.npz` (not in the history; they are attached to the releases of this repository), log `logs/E25.4/E25.4_20261231_0131.log`. R0 and G1 PASS; R0 covers the population calibration with 1-bit digits.
- **R3** and **R4** (`experiments/E25.4/independent/e25_4_check.py`; `independent_check.txt`): PASS on every item.
- **When the noise is new at every conversion, the share of zero sums at two events is 80/q (60 to 103) to 337/q (279 to 398)** in the seven combinations of geometry and rows with 2000 transforms or more; with the noise kept it is 0.16/q to 254/q in the same 64 instances (`zero_sums.csv`, K = 2, both calibrations and all devices and times together):

| cells, digits (bits) | rows | transforms with two events | zero sums | share, 1/q | noise kept (E25.2, same cells and inputs) | independent decisions | counted over them |
|---|---|---|---|---|---|---|---|
| 1, 1 | 4 | 103 908 | 1 083 | 80 (60 to 103) | 0.164 (0 to 0.583) | 68 | 1.17 (1.03 to 1.32) |
| 1, 2 | 4 | 336 303 | 8 805 | 201 (184 to 221) | 124 (57.2 to 211) | 142 | 1.42 (1.31 to 1.54) |
| 2, 1 | 4 | 251 810 | 4 848 | 148 (140 to 156) | 37.6 (6.84 to 92.3) | 130 | 1.13 (1.09 to 1.18) |
| 2, 2 | 4 | 2 920 | 128 | 337 (279 to 398) | 254 (195 to 323) | 328 | 1.03 (0.85 to 1.22) |
| 1, 1 | 8 | 225 584 | 3 825 | 130 (124 to 136) | 66 (35.6 to 108) | 126 | 1.04 (1.00 to 1.07) |
| 1, 2 | 8 | 45 905 | 1 358 | 227 (215 to 239) | 194 (168 to 224) | 209 | 1.09 (1.03 to 1.15) |
| 2, 1 | 8 | 14 371 | 384 | 205 (186 to 224) | 112 (75.8 to 167) | 180 | 1.14 (1.03 to 1.24) |

  All seven shares are higher than with the noise kept, also when only the instances and times are taken that both experiments keep (`records/cases.npz`). With the noise kept two events of a transform lie in a few lines with a fixed error, and the share depends on which instances are drawn: for cells and digits of one bit on 4 rows it is 0.16/q in these 64 instances and 5.9/q in the 128 of E25.2 (5.8/q against 84/q with new noise in E25.3). With the population calibration alone, where only the noise differs, five of the combinations have 2000 transforms in both experiments; the share is higher in four and not in one, 1-bit cells with 2-bit digits on 8 rows, 171/q against 186/q. The other 25 combinations have fewer than 2000 transforms with two events; two of them are in `zero_sums.csv`, with 109 and 1403.
  This is no range for other arrays. Which combinations reach 2000 transforms depends on the noise itself (1-bit cells with 4-bit digits on 4 rows have 63 377 with the noise kept, at 482/q), and just below that number 3-bit cells with 1-bit digits on 4 rows have 241/q (173 to 321).
- **Neither law holds for every geometry** (all geometries together; the closed form is that of E7, independent decisions have their own chances):

| rows | K | transforms | share, 1/q | closed form | independent decisions | counted over the closed form | counted over the decisions | noise kept, 1/q |
|---|---|---|---|---|---|---|---|---|
| 4 | 2 | 696 453 | 164 | 154 | 128 | 1.07 (1.00 to 1.14) | 1.29 (1.23 to 1.36) | 157 |
| 4 | 3 | 530 187 | 16.1 | 17.5 | 15 | 0.92 (0.85 to 0.98) | 1.07 (1.00 to 1.14) | 7.54 |
| 4 | 4-8 | 1 826 888 | 7.31 | 6.02 | 5.62 | 1.21 (1.12 to 1.32) | 1.30 (1.21 to 1.41) | 22.7 |
| 4 | 9-16 | 2 274 224 | 1.19 | 1.13 | 1.14 | 1.05 (0.94 to 1.17) | 1.04 (0.93 to 1.15) | 3.82 |
| 4 | 2 and more | 10 232 450 | 14 | 13.2 | 11.2 | 1.06 (1.01 to 1.13) | 1.25 (1.20 to 1.32) | 5.56 |
| 8 | 2 | 285 860 | 150 | 154 | 142 | 0.97 (0.94 to 1.01) | 1.06 (1.03 to 1.09) | 133 |
| 8 | 3 | 221 038 | 16 | 17.7 | 16.4 | 0.91 (0.83 to 0.99) | 0.98 (0.90 to 1.06) | 11.9 |
| 8 | 4-8 | 774 126 | 7 | 5.91 | 6.24 | 1.18 (1.09 to 1.28) | 1.12 (1.04 to 1.20) | 8.45 |
| 8 | 9-16 | 915 498 | 1.22 | 1.13 | 1.2 | 1.07 (0.89 to 1.26) | 1.01 (0.84 to 1.19) | 1.15 |
| 8 | 2 and more | 3 827 418 | 14.2 | 14.4 | 13.5 | 0.99 (0.95 to 1.03) | 1.05 (1.03 to 1.08) | 10.6 |

  At two events 29 % more zero sums are counted on 4 rows than independent decisions give, and 6 % more on 8; of the seven combinations most for cells of 1 bit with digits of 2 bits on 4 rows, 42 %. The reason is that the lines of a digit see the same input value, which this law leaves out: a law that has it gives the count at two events on 4 rows, 0.99 (0.94 to 1.04), 1.00 (0.98 to 1.03), 1.02 (0.99 to 1.04) and 0.93 (0.78 to 1.10) times it in the first four rows of the table (independent check). That levels above 2 are added to level 2 matters little: events over one level are at most 1.7 % of the events of a case in six of the seven combinations and 15 % for 2-bit cells with 2-bit digits on 4 rows (cases with at most 50 events; events over two levels are not recorded). From three events on the counts are within 22 % and at all K together within 7 % of the closed form, but by differences of opposite sign.
- **What s_0 alone misses of the wrong outputs** (`cases.csv`; cases with 2000 wrong outputs or more, by the mean number of events of a case): 23/q below 1 event, 40/q at 1 to 5, 13/q at 5 to 10, 2.3/q at 10 to 20, 1.00/q at 20 to 40 and 1.01/q above, at most 74/q in a case (1-bit cells with 2-bit digits, pcmlike, 8 rows, per line, first read, 1.6 events). So the misses of a case come down to 1/q at a mean of about 20 events; single cases there lie between 0.41/q and 1.58/q.
- **A line calibration loses part of its use when the noise is new** (`cases.csv`): with it an array has 1.3 times as many events as with the noise kept in the median of the 451 cases with more than 0.05 events there (1.0 to 20, three quarters below 2.0), in the 257 of them with at most 50 events 1.9 times; with the population calibration 1.00 times (0.72 to 1.3, 471 cases). Fewer than one event on average is reached on 8 rows only by cells and digits of one bit, on 4 rows also by 1-bit cells with 2-bit digits and 2-bit cells with 1-bit digits, each at some times.
- **Limits**: the two draws are the limits of a noise that changes at some rate between conversions; no device data of that rate are at hand. One array size of 4 and one of 8 rows; on 16 and 32 rows only cells and digits of one bit were tried (E25.3).
