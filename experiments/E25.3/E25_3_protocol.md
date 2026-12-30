# E25.3 protocol: the laws of the miss probability with a read noise that is new at every conversion

Plan: `experiments/E25.3/E25_3_config.py`; code: `experiments/E25.3/E25_3_new_noise.py`, with the law of independent decisions of `experiments/E25.1/E25_1_law_on_devices.py` and `src/pcm_ntt/digit_law.py`; independent check: `experiments/E25.3/independent/e25_3_check.py`.

## Why
- In E25, E25.1 and E25.2 the read noise of a cell is one draw for all conversions. A line that is wrong for one digit then sees the same error at the next, so most pairs of events on 4 and 8 rows lie in one line, where they cannot cancel, and the share of zero sums at two events is far below the closed form. The 1/f noise of the cells does stay for the time of a transform to a large part, but not wholly, and other noise does not stay at all. How much of the dependence comes from the noise and how much from the cells is not known from those experiments.

## Definitions
- **Cells and inputs**: part B of E25, the same seeds: `hermes1`, `hermes2`, `pcmlike`; 4, 8, 16 and 32 rows, 128 instances, 2048 uniform inputs at the first read and after 1 h, 1 day, 30 days and 1 year; 1-bit cells, 1-bit digits, 13 slices, 13 digits, q = 7681. The programming error and the drift exponent are those of E25.
- **Read noise**: the same variance as in E25, |G| q(g_p) F(t) for every cell, but drawn anew at every conversion. For given input bits the sum of a line then has a normal error whose variance is the sum of those of its cells with a one, so one normal number is drawn for each line and conversion. E25 clips a conductance at 0. That is left out here: it touches only the lowest level of `pcmlike`. Half of these cells are at 0 after programming and have no noise; the others are about one standard deviation of their noise above 0, so that 9 % to 16 % of their draws would be clipped; this would shift them by 1.9e-4 to 3.0e-4 of a level on average and 1.9e-3 at most, against a noise of 0.004 to 0.005 on average, and the noise is then not exactly normal.
- **Calibration**: `population`, offset and gain from the means of many cells at the time of the read, as in E25; `per line`, offset and gain of every line fitted to its cells without read noise, the limit of a calibration that averages. In E25 the line is fitted with the noise that every conversion then sees, which takes a part of it out; there the per-line rows compare two things at once, the noise that changes and the calibration that does not know it.
- **Event, K, line, zero sum, miss**: as in E25.1. The noise kept (`noise_kept_...`): the counts of E25.1 for the same cells and inputs.
- **Laws of P(zero sum | K)**: `uniform`, the closed form of E7; `decisions`, every decision wrong independently of the others at its own probability, which is now that over the inputs and the noise; `digit` (4 rows), the lines of one digit see the same bits and are independent of each other for given bits, and the digits are independent of each other. The probabilities are taken from the cells: over all bit patterns on 4 and 8 rows, over 16 384 and 4096 drawn patterns on 16 and 32 rows; a level of a line with a probability below 1e-9 is left out. All for K up to 16, in the instances and times with at least one event and at most 50 per transform; beyond 16 events every law is taken as 1/q.
- **Tables**: `by_count.csv` as in E25.1, `pairs.csv` the pairs of events at K = 2 in one line, in one digit or neither, `cases.csv` by device, rows, calibration and time. Intervals: bootstrap over the instances, both calibrations of an instance together where they are summed, and the exact binomial interval of the share.

## Predictions and gates
- R0: with the read noise of E25 put back the deviations of the cells are those of E25 (population calibration), and the inputs follow from the same state of the generator.
- G1: no zero sum at K = 1.
- G2: on 4 rows the zero sums over K = 2 and more are within 10 % of the law with common input bits. It is not certain to pass: few instances hold most zero sums there, and E25.1 found the four highest bits of an input, which this law takes as independent, to matter on 4 rows.
- Expected: fewer pairs in one line, so the share of zero sums at K = 2 rises on 4 and 8 rows towards the law of independent decisions; on 16 and 32 rows, where pairs in one line are few already, it changes little.

## Known before the run
- A short run with 4 instances: at K = 2 a share of 22/q, 120/q, 185/q and 186/q on 4, 8, 16 and 32 rows (0, 22, 117 and 184 with the noise kept), 1.04 (0.96 to 1.11) of the law of independent decisions over all cases, 0.71 on 4 rows.

## Limits
- One draw for all conversions (E25.1) and a new draw at each (here) are the two ends; the noise of a cell between two conversions of one transform lies between them, near the first by the noise law of the models. Uniform inputs; the limits of E25.

## Checks
- R3: the independent check rebuilds cells, noise, counts and laws with its own code. R4: every number in the Record traces to the tables, the records or the log.

## Record
- Run `20261230_1226` (12:26 to 14:39 JST): tables in `results/E25.3/20261230_1226/`, log `logs/E25.3/E25.3_20261230_1226.log`. R0, G1 and G2 PASS; R0 covers the calibration of the population only, the fit of the lines without noise and the variances of the noise are left to R3. 19.1 million wrong outputs, 24 952 misses of s_0; laws for 9 280 of 15 360 instances and times.
- **With a read noise that is new at every conversion the events no longer come together in a few lines, and the share of zero sums at two events rises on 4, 8 and 16 rows** (`by_count.csv`; both calibrations together; intervals over the instances; the noise kept: E25.1, the same cells and inputs; each column over its own instances and times with at most 50 events per transform, so the sets differ, and a row over several K also compares two laws of K: on 32 rows 9.3/q against 20.4/q at two events and more is that, not fewer misses at a given K):

| rows | K | noise new: share of zero sums, 1/q | noise kept (E25.1) | over the closed form | over independent decisions | over the law with common bits |
|---|---|---|---|---|---|---|
| 4 | 2 | 83.5 (70.0 to 97.7) | 5.8 | 0.544 (0.455 to 0.636) | 1.190 (1.103 to 1.288) | 1.021 (0.977 to 1.067) |
| 4 | 3 | 4.2 (2.9 to 5.7) | 0.0 | 0.239 (0.166 to 0.322) | 0.957 (0.695 to 1.246) | 0.860 (0.639 to 1.080) |
| 4 | 4-8 | 5.4 (3.5 to 8.1) | 1.7 | 0.598 (0.376 to 0.882) | 1.442 (0.993 to 1.995) | 0.956 (0.753 to 1.175) |
| 4 | 2 and more | 44.0 (36.3 to 52.4) | 2.2 | 0.529 (0.443 to 0.621) | 1.190 (1.098 to 1.291) | 1.014 (0.972 to 1.059) |
| 8 | 2 | 138.6 (133.9 to 143.7) | 51.4 | 0.902 (0.872 to 0.935) | 1.091 (1.062 to 1.122) | – |
| 8 | 3 | 15.6 (14.4 to 16.8) | 3.3 | 0.882 (0.814 to 0.949) | 1.015 (0.940 to 1.092) | – |
| 8 | 4-8 | 6.3 (5.9 to 6.9) | 5.9 | 1.000 (0.922 to 1.080) | 1.132 (1.050 to 1.216) | – |
| 8 | 2 and more | 26.4 (25.1 to 27.9) | 8.0 | 0.909 (0.880 to 0.940) | 1.087 (1.060 to 1.116) | – |
| 16 | 2 | 186.3 (181.9 to 190.7) | 137.5 | 1.213 (1.184 to 1.242) | 1.080 (1.056 to 1.104) | – |
| 16 | 3 | 24.0 (22.4 to 25.7) | 17.2 | 1.357 (1.265 to 1.453) | 1.086 (1.011 to 1.161) | – |
| 16 | 4-8 | 8.1 (7.7 to 8.6) | 6.2 | 1.317 (1.242 to 1.393) | 1.042 (0.984 to 1.100) | – |
| 16 | 2 and more | 22.6 (21.5 to 23.6) | 14.7 | 1.232 (1.204 to 1.260) | 1.078 (1.056 to 1.100) | – |
| 32 | 2 | 186.3 (177.0 to 195.4) | 178.2 | 1.213 (1.152 to 1.272) | 1.016 (0.966 to 1.066) | – |
| 32 | 3 | 24.9 (19.8 to 30.2) | 24.3 | 1.409 (1.120 to 1.706) | 1.032 (0.820 to 1.250) | – |
| 32 | 4-8 | 5.8 (4.9 to 6.8) | 8.1 | 1.427 (1.195 to 1.654) | 1.027 (0.860 to 1.193) | – |
| 32 | 2 and more | 9.3 (8.4 to 10.1) | 20.4 | 1.229 (1.177 to 1.281) | 1.024 (0.981 to 1.068) | – |
| all | 2 | 145.5 (140.8 to 150.4) | 105.1 | 0.947 (0.916 to 0.979) | 1.092 (1.073 to 1.111) | – |
| all | 3 | 17.6 (16.6 to 18.6) | 13.1 | 0.994 (0.937 to 1.053) | 1.051 (0.999 to 1.103) | – |
| all | 4-8 | 7.1 (6.7 to 7.4) | 6.2 | 1.139 (1.082 to 1.196) | 1.084 (1.037 to 1.133) | – |
| all | 2 and more | 22.9 (22.1 to 23.7) | 13.6 | 0.968 (0.937 to 0.998) | 1.088 (1.070 to 1.107) | – |

  At two events the share is 84/q, 139/q, 186/q and 186/q on 4, 8, 16 and 32 rows, against 5.8/q, 51/q, 137/q and 178/q with one draw of the noise for all conversions and 154/q of the closed form. Both calibrations together mix two things on the per-line rows, since the calibration of E25.1 knows the noise. With the calibration of the population alone, where only the noise differs, the shares are 86/q, 147/q, 190/q and 179/q against 5.9/q, 64/q, 135/q and 180/q, and the count is 1.20, 1.15, 1.11 and 0.94 (on 32 rows 0.73 to 1.15) times the law of independent decisions. Over both calibrations it is 1.02 times the law of independent decisions, every one at its own probability, on 32 rows and 1.08 to 1.19 times on smaller arrays. With the noise kept the same law is as near, at the probabilities that the decisions have there: the count is 1.33 (0.00 to 6.82), 1.21, 1.05 and 1.01 times it on 4, 8, 16 and 32 rows (records of E25.1). So the new noise changes the probabilities, which no longer lie in a few lines, and not how far the decisions depend on each other. On 4 rows, where it is furthest off, the law in which the lines of a digit see the same bits gives the count, 1.014 (0.972 to 1.059) times over all K, so on 4 rows what is left is accounted for by the input bits that the lines have in common; on 8 and 16 rows this law was not computed. Over 17 events and more the share is 1.10/q (0.99 to 1.22).
- **What the kept noise did** (`pairs.csv`, the two events of the transforms with K = 2):

| rows, calibration | one line: noise new / kept | one digit | neither |
|---|---|---|---|
| 4, population | 43.1 % / 97.7 % | 7.8 % / 1.4 % | 49.1 % / 0.9 % |
| 4, per line | 74.5 % / 100.0 % | 2.5 % / 0.0 % | 23.0 % / 0.0 % |
| 8, population | 21.0 % / 67.8 % | 12.5 % / 7.8 % | 66.5 % / 24.4 % |
| 8, per line | 10.8 % / 93.1 % | 8.6 % / 0.3 % | 80.6 % / 6.6 % |
| 16, population | 7.4 % / 31.0 % | 13.1 % / 10.4 % | 79.5 % / 58.5 % |
| 16, per line | 4.4 % / 25.6 % | 10.0 % / 6.4 % | 85.6 % / 68.1 % |
| 32, population | 2.2 % / 8.8 % | 11.4 % / 11.5 % | 86.5 % / 79.7 % |
| 32, per line | 2.0 % / 5.4 % | 9.6 % / 7.6 % | 88.4 % / 87.0 % |

  Two events of one level in one line have the same weight but for the digit and cannot cancel; none of the 187 791 pairs in one line does. With one draw of the noise a line that is wrong at one digit is mostly wrong at another, and on 4 rows 98 % of the pairs of the population calibration lie in one line; with a new draw 43 % do, and on 8 rows 21 % instead of 68 %. The rest stays in one line because the errors of programming and drift are the same at every conversion.
- **The noise that a calibration of every line had taken out is back** (`cases.csv`). With the calibration of the population the mean number of events is 0.36 to 1.84 times that with the noise kept, wherever that is 0.01 or more; with every line calibrated it grows 1.4 to 36 times (37 cases), most on `hermes2` with 16 rows, from 0.01561 to 0.5662 at the first read and from 0.9369 to 7.823 after one year; E31.2 finds the same direction for a noise that is new at the read.
- **What this says**: the shares of E25.1 and E25.2 at few events belong to a read noise that stays for the whole transform; there the events of a line come together. With a noise that changes at every conversion they come together far less, and the share at two events is 1.02 to 1.19 times that of independent decisions. These are the two limits of the noise; a noise between them was not simulated, and that its shares lie between is expected, not shown. With the calibration of the population the limits at two events are 5.9/q and 86/q on 4 rows, 64/q and 147/q on 8, 135/q and 190/q on 16, and the same within the intervals on 32 (180/q and 179/q). The share rises on 16 rows too, where I had expected little change. No single number, neither 154/q nor another, holds for all arrays, and the closed form is no bound in either limit: it is below the count on 16 and 32 rows here.
- **R3** and **R4** (`experiments/E25.3/independent/e25_3_check.py`; `independent_check.txt`): PASS on every item.
