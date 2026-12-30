# E7.2 protocol: after how many events the misses of one reference reach 1/q on a device

Plan: `experiments/E7.2/E7_2_config.py`; code: `experiments/E7.2/E7_2_convergence_on_devices.py` and, for digits of 8 bits, `experiments/E7.2/E7_2_counts.py`; independent check: `experiments/E7.2/independent/e7_2_check.py`.

## Why
- E7.1 gives for every storage geometry the number of events from which the probability of a zero sum stays within 10 % or 1 % of 1/q, for contributions that are independent and equally likely. On a device they are not: at early times the events come from the lines and digits with the largest sums, so that some values are much more frequent than others and some lines are wrong much more often than others (E19.2). For 4-bit cells with 8-bit digits E7.1 gives 72 events for 10 %, but 2.6/q to 3.0/q are counted at 100 to 149 events (E19.2, E19.3). The number of events therefore has to be found with the values and the lines of the device, for every geometry.

## Definitions
- **Arrays**: 256 rows and outputs, the transform mod 7681, the drift model of E1 without programming and read noise, all sixteen geometries of E7.1, 16 instances each. A cell of level w deviates by w (exp(-s z) - 1) with z standard normal and s = (spread of the exponent) x ln(t / t0): time and spread enter only through s, the drift scale. For the spread of E1, 0.0015, s = 0.00663 is 83 t0; cells of 1 bit with digits of 1 bit would need more than 10^4 t0 for the same number of events, so that the results are given by the number of events and not by time.
- **Grid**: seven scales that give about 5 to 80 events per transform, or ten that give about 10 to 640 for the three geometries where equal values need more than 20 (3-bit cells with 8-bit digits, 4-bit cells with 4- and 8-bit digits). The scales come from normal residuals and are rounded to three digits; the mean number of events in the tables is counted.
- **References**: s_0 and s_128, whose factors are 1 and 1, -1: the two that see the values of the events without spreading them (E19.2). Both are counted together.
- **Laws** for the share of transforms with events that a reference misses. `uniform`: independent values with equal shares on the alphabet; `values`: independent values with the shares counted in this instance at this scale, as each reference sees them; both at the numbers of events of the transforms in which the misses are counted. `lines`: every line decides by itself in every digit, with its own chances for each level. `digits`: the digits of the inputs are independent, and what happens within one digit, over all lines and slices, is taken as it was seen, input by input: the lines of a digit see the same input bits. The last two give P(S = 0) and P(K = 0), and the share is (P(S = 0) - P(K = 0)) / (1 - P(K = 0)). The chances, the shares and the digits come from first inputs, 2048, 4096, 8192 and 16 384 for digits of 1, 2, 4 and 8 bits; the numbers of events and the misses from 2048 others. An input of 13 bits has two digits of 8 bits, of which the upper one holds 5 bits: nearly all events come from the lower one, and the law of the digits is then no more than a count over 16 384 inputs. Its boundary is not given for these four geometries; they are counted (below). With digits of 1 to 4 bits several digits have events, the law pairs the values of one with those of the others, and its statistical error is small.
- **Boundary**: the mean number of events per transform from which a law stays within 10 % or 1 % of 1/q, between the last point of the grid beyond the tolerance and the next one, interpolated in the logarithms of both (the excess at the next point taken as a tenth of the tolerance at least). `<` and `>`: within the tolerance at every point of the grid, beyond it at the last one. For all instances together with each law, and with the law of the digits for the instances one by one the median and the largest (`inf`: beyond the tolerance at the last point). `K_own_values`: the number of events K from which q P(S = 0 | K) of the values law stays within the tolerance, at the first scale of the grid where that law, for all instances together, is within it (at the last one where it never is), the larger one of both references, median and largest of the instances.
- **Counts for digits of 8 bits** (`counts_digits_of_8_bits.csv`, second part, set up after the first had shown that no law resolves these geometries): the same 16 instances, drift scales aimed at 10 to 80, 20 to 160, 40 to 320 and 80 to 640 events for cells of 1, 2, 3 and 4 bits, 262 144 inputs for each instance and scale. The share of the transforms with events that s_0 and s_128 miss, both counted together, with bootstrap intervals over the instances and exact ones for the count; the mean number of events from which this share is no more than 10 % above 1/q, interpolated as above. The last scale of the 4-bit cells was counted again with 1 048 576 other inputs for each instance, together with a scale aimed at 900 events (`counts_again.csv`), after its first count had turned out low. `counting_error_of_an_instance` is sqrt(q / (2 n)) for n inputs. `config.json` holds the hashes of the first part; the second is tied to its code by the instances that the independent check rebuilds.
- **Fitted devices** (`fitted_devices.csv`, no new simulation): misses of s_0 in the arrays of 4 to 32 rows of E25.1 (part B) and E25.2, by the mean number of events of an array at one time. An array counts once in a class, with all its times there; the 1-bit cells with 1-bit digits of E25.2 are those of E25.1 and are left out.
- **Spread over instances** (`spread_over_instances.csv`, no new simulation): the misses of s_0 in each instance of E21.1 with 200 wrong outputs or more, beside the spread that the counts alone would have; `spread_beyond_counting` is the standard deviation that is left, the root of var(x) - mean(x) q mean(1/w), with x the misses of an instance in 1/q and w its wrong outputs.
- **Seeds**: cells `[7200, c, d, k, slice]`, inputs `[721, c, d, k, j, side]` with cell bits c, digit bits d, instance k, scale j and side 0 for the chances, 1 for the misses; the scales `default_rng(720)`, 24 inputs; the inputs of the second part `[722, c, k, j]`, those of the repetition `[723, 4, k, j]`; all inputs but those of the scales in blocks of 1024.

## Predictions and gates
- G1: the misses of all geometries together are within 10 % of the law of the digits.
- Expected: for geometries with many different values the boundary is a few events above that of equal values; for 4-bit cells with 4- and 8-bit digits, whose alphabet has 14 and 12 values, far above it.

## Known before the run
- Short runs with two instances of 2-bit cells with 1-bit digits and of 4-bit cells with 8-bit digits, after the first of which the grid was made finer.
- A first complete run with the same cells and the same inputs for the misses, but without the law of the digits: 10 002 misses, 1.086 (1.060 to 1.113) times the law of the lines, with the largest differences for digits of 8 bits at 10 to 15 events. The lines of one digit see the same input bits (E6.5), which that law leaves out; so the law of the digits was added, with more first inputs, and the gate set on it. The tables from records were seen.

## Checks
- R3: the independent check builds the arrays from the definitions, rebuilds instances, computes the laws with code of its own and recomputes every table from the records. R4: every number in the Record traces to a table, the records or the log.

## Record
- Run `20261231_0144` (01:44 to 03:58 JST, the second part from 04:03 to 07:15; the tables of both parts were written once more from the same instance files after a change of what they show, at 04:03 and 07:18; the first time the boundary of the counts was taken on both sides of 1/q, 109 events for 3-bit cells and more than 641 for 4-bit cells, for the low last count below; that count was repeated from 07:24 to 07:49): tables in `results/E7.2/20261231_0144/`, records `records/instances.npz`, `records/counts.npz` and `records/again.npz` (not in the history; they are attached to the releases of this repository), log `logs/E7.2/E7.2_20261231_0144.log`. G1 PASS: 10 002 misses in the sixteen geometries, 0.995 (0.972 to 1.017) times the law of the digits. The count is 1.086 (1.060 to 1.113) times the law of the lines, which leaves out that all lines of a digit see the same input bits.
- **R3** and **R4** (`experiments/E7.2/independent/e7_2_check.py`; `independent_check.txt`): PASS on every item.
- **On a device more events are needed than for equal values, 2 to 9 more in twelve geometries and 2.9 to 5.5 times as many for digits of 8 bits with cells of 2 bits and more and for 4-bit cells with 4-bit digits** (`boundaries.csv`; mean number of events per transform from which the misses of one reference stay within 10 % of 1/q, or within 1 %; for digits of 8 bits the number from which the counted misses are no more than 10 % above 1/q, `counts_digits_of_8_bits.csv`). These are positions of each law, for digits of 8 bits of the counts, between two points of the grid, which are 1.3 to 2 times apart (19.0 between 15.7 and 22.2 events for 2-bit cells with 1-bit digits, 144 between 110 and 156 for 4-bit cells with 4-bit digits), not measured numbers:

| cells, digits (bits) | equal values | values of the instance | its lines | its digits | one instance by its digits, median and largest | K of the values law, median and largest | 1 %: equal values | 1 %: digits |
|---|---|---|---|---|---|---|---|---|
| 1, 1 | 17.2 | 19.1 | 18.1 | 18.9 | 17.4, 18.4 | 15, 16 | 23.5 | 26.4 |
| 1, 2 | 17.4 | 20.6 | 18.7 | 20.3 | 19.1, 19.8 | 16, 17 | 24 | 28.1 |
| 1, 4 | 17.9 | 21.3 | 18.1 | 20.1 | 18.6, 21.5 | 16, 18 | 24.3 | 28.3 |
| 1, 8 | 21.3 | 27.9 | 23.1 | counted: 27 | – | 21, 27 | 30.1 | – |
| 2, 1 | 16.7 | 19.2 | 18.3 | 19 | 18.2, 19.2 | 16, 16 | 22.6 | 26.5 |
| 2, 2 | 18.7 | 24.1 | 22.6 | 24 | 22.8, 25.7 | 21, 23 | 24 | 34.3 |
| 2, 4 | 19 | 26.8 | 26 | 27.5 | 23.8, 37.2 | 21, 35 | 25.1 | 43.1 |
| 2, 8 | 20.3 | 65.1 | 75.3 | counted: 86.9 | – | 70, 116 | 27.8 | – |
| 3, 1 | 16.7 | 19.8 | 19.1 | 19.8 | 18.7, 19.4 | 16, 16 | 22.7 | 27.9 |
| 3, 2 | 19.7 | 22.8 | 21.5 | 22.9 | 19.4, 22 | 17, 18 | 27.8 | 32 |
| 3, 4 | 21 | 28.5 | 28.5 | 30.1 | 28.4, 39.6 | 26, 28 | 30 | 47.2 |
| 3, 8 | 24.9 | 112 | 130 | counted: 106 | – | 155, 189 | 36.3 | – |
| 4, 1 | 17.6 | 20.4 | 19.5 | 20.3 | 18.6, 19.1 | 16, 16 | 23.5 | 28.6 |
| 4, 2 | 19.1 | 24.8 | 23.6 | 25.1 | 22.6, 27.6 | 21, 25 | 25.2 | 35.7 |
| 4, 4 | 50 | 105 | 142 | 144 | 162, 241 | 128, 141 | 81.3 | 280 |
| 4, 8 | 74.3 | 290 | 382 | counted: 406 | – | 394, 444 | 120 | – |

  For the 11 geometries with digits of 1 to 4 bits other than 4-bit cells with 4-bit digits it takes 19 to 30 events on average with the digits of the device, against 17 to 21 with equal values, and 26 to 47 for 1 %, against 23 to 30. For the 2-bit cells and 1-bit digits of the paper these are 19 and 26.5 on average. For the events of one transform, with independent values in the shares of the device, they are 16 and 22 to 23 (`K_own_values`); that column holds for narrow digits only, since for 4-bit cells with 8-bit digits E19.2 counts 3.04/q at 100 to 149 events, 1.6 times what independent values in the shares of its array give (1.85/q). With 4-bit cells and 4-bit digits 144 events are needed instead of 50. A single instance can need up to 1.7 times the number for all together, for 1 % up to 1.8 times (4-bit cells and digits both). The counts confirm the law of the digits where the misses are many. At the tolerance itself they are too few to test it: for digits of 1 to 4 bits, where the law lies between 1.05/q and 1.5/q, 166 misses stand against 175 (exact interval of the ratio 0.81 to 1.10).
- **Digits of 8 bits need the most**: about 27, 87, 106 and 406 events for cells of 1, 2, 3 and 4 bits, against 21.3, 20.3, 24.9 and 74.3 with equal values; with the instances resampled these numbers lie in 23 to 40, 65 to 107, 100 to 159 and 335 to 476 (90 %, independent check). Nearly all their events come from the lower digit (`events_of_the_upper_digit`), so the values are few, and all lines see the same digit:

| cells (bits) | mean events | misses of s_0 and s_128 | in 1/q | exact interval |
|---|---|---|---|---|
| 1 | 9.97 | 10 458 | 9.581 (7.150 to 12.386) | 9.398 to 9.766 |
| 1 | 14.13 | 3 483 | 3.189 (2.480 to 4.013) | 3.084 to 3.297 |
| 1 | 19.34 | 1 708 | 1.564 (1.339 to 1.822) | 1.491 to 1.640 |
| 1 | 27.45 | 1 192 | 1.091 (1.018 to 1.173) | 1.030 to 1.155 |
| 1 | 39.66 | 1 138 | 1.042 (0.975 to 1.111) | 0.982 to 1.104 |
| 1 | 79 | 1 108 | 1.015 (0.939 to 1.081) | 0.956 to 1.076 |
| 2 | 19.28 | 4 491 | 4.112 (3.430 to 4.882) | 3.993 to 4.234 |
| 2 | 39.23 | 1 725 | 1.579 (1.405 to 1.756) | 1.506 to 1.656 |
| 2 | 78.53 | 1 231 | 1.127 (1.038 to 1.223) | 1.065 to 1.192 |
| 2 | 159.1 | 1 118 | 1.024 (0.979 to 1.067) | 0.965 to 1.085 |
| 3 | 40.28 | 3 180 | 2.912 (2.574 to 3.286) | 2.811 to 3.015 |
| 3 | 80.69 | 1 581 | 1.448 (1.259 to 1.634) | 1.377 to 1.521 |
| 3 | 160.4 | 1 076 | 0.985 (0.865 to 1.112) | 0.927 to 1.046 |
| 3 | 226.2 | 1 084 | 0.993 (0.898 to 1.095) | 0.934 to 1.053 |
| 3 | 320.2 | 1 111 | 1.017 (0.949 to 1.079) | 0.958 to 1.079 |
| 4 | 80.29 | 4 304 | 3.941 (3.254 to 4.618) | 3.824 to 4.060 |
| 4 | 161.2 | 2 087 | 1.911 (1.666 to 2.150) | 1.830 to 1.995 |
| 4 | 320.5 | 1 423 | 1.303 (1.110 to 1.492) | 1.236 to 1.372 |
| 4 | 452.5 | 1 158 | 1.060 (0.960 to 1.167) | 1.000 to 1.123 |
| 4 | 641.1 | 981 | 0.898 (0.864 to 0.930) | 0.843 to 0.956 |

  The last count is below 1/q by 3.4 standard deviations of a count, and in every one of the 16 instances. This is chance: the same arrays with other inputs, four times as many, have 4 310 misses, 0.987/q (exact interval 0.957 to 1.017), and 1.015/q (0.986 to 1.046) at 898 events (`counts_again.csv`).
- **On the fitted devices the misses are close to 1/q at 20 to 40 events in every group but the wider cells with digits of one bit, also for the geometries that need the most above** (`fitted_devices.csv`; arrays of 4 to 32 rows of E25.1 and E25.2; the mean number of events of an array at one time):

| arrays of fitted devices | mean events | arrays | wrong outputs | missed by s_0 | in 1/q |
|---|---|---|---|---|---|
| 1-bit cells, 1-bit digits | 1 to 5 | 971 | 2 525 962 | 10 308 | 31.3 (28.8 to 34.4) |
| 1-bit cells, 1-bit digits | 5 to 10 | 756 | 1 986 941 | 1 989 | 7.69 (7.05 to 8.36) |
| 1-bit cells, 1-bit digits | 10 to 20 | 761 | 2 080 694 | 432 | 1.59 (1.44 to 1.77) |
| 1-bit cells, 1-bit digits | 20 to 40 | 520 | 1 384 448 | 176 | 0.976 (0.832 to 1.12) |
| 1-bit cells, 1-bit digits | 40 to 80 | 485 | 1 009 664 | 127 | 0.966 (0.799 to 1.14) |
| 1-bit cells, 1-bit digits | 80 to 160 | 622 | 2 134 016 | 253 | 0.911 (0.803 to 1.02) |
| 1-bit cells, 1-bit digits | 160 and more | 764 | 4 487 168 | 585 | 1 (0.921 to 1.09) |
| other geometries, digits of 1 bit | 1 to 5 | 656 | 1 930 360 | 4 659 | 18.5 (7.68 to 35.3) |
| other geometries, digits of 1 bit | 5 to 10 | 721 | 2 221 974 | 1 562 | 5.4 (3.84 to 7.28) |
| other geometries, digits of 1 bit | 10 to 20 | 1 066 | 3 407 742 | 2 899 | 6.53 (2.72 to 11.7) |
| other geometries, digits of 1 bit | 20 to 40 | 1 521 | 5 718 014 | 1 100 | 1.48 (1.13 to 1.96) |
| other geometries, digits of 1 bit | 40 to 80 | 1 959 | 8 527 872 | 1 146 | 1.03 (0.972 to 1.09) |
| other geometries, digits of 1 bit | 80 to 160 | 2 020 | 8 593 408 | 1 216 | 1.09 (1.02 to 1.15) |
| other geometries, digits of 1 bit | 160 and more | 1 607 | 13 033 472 | 1 700 | 1 (0.953 to 1.05) |
| digits of 2 bits and more | 1 to 5 | 1 033 | 3 822 151 | 27 633 | 55.5 (45.1 to 67.7) |
| digits of 2 bits and more | 5 to 10 | 1 121 | 4 373 409 | 13 861 | 24.3 (21.3 to 27.9) |
| digits of 2 bits and more | 10 to 20 | 1 848 | 8 650 439 | 4 415 | 3.92 (3.49 to 4.4) |
| digits of 2 bits and more | 20 to 40 | 5 560 | 44 171 229 | 5 907 | 1.03 (1 to 1.05) |
| digits of 2 bits and more | 40 to 80 | 6 081 | 52 815 872 | 7 042 | 1.02 (1 to 1.05) |
| digits of 2 bits and more | 80 to 160 | 6 468 | 52 824 064 | 6 863 | 0.998 (0.974 to 1.02) |
| digits of 2 bits and more | 160 and more | 2 239 | 17 481 728 | 2 256 | 0.991 (0.95 to 1.03) |

  With 20 to 40 events on average the misses are at 0.98/q for cells and digits of one bit and at 1.03/q with digits of 2 bits and more; with 10 to 20 events still at 1.6/q and 3.9/q. The other geometries with digits of one bit have 1.48/q (1.13 to 1.96) at 20 to 40 events and 1.03/q above 40. Among those with digits of 2 bits and more, 1-bit cells with 8-bit digits are at 1.17/q (1.07 to 1.28) at 20 to 40 events. The four geometries that need 87 to 406 events above are at 0.99/q (0.95 to 1.02, exact) at 20 to 40 events here, 3 022 misses of 23 470 079 wrong outputs: on these small arrays 78 % of their events are wrong by more than one level (E25.2, `records/cases.npz`), so that the values are many; on the arrays above at most 4 % are at the points of the grid up to those numbers (`levels_above_1`). The numbers for these geometries hold for drift that is small beside a level.
- **Before that number the misses differ from instance to instance** (`spread_over_instances.csv`; the array of E1, records of E21.1):

| time, t0 | instances | misses, 1/q | instances, 5 to 95 % | largest | counting alone, 5 to 95 % | spread beyond counting |
|---|---|---|---|---|---|---|
| 25 | 12 | 3.00 | 0.0 to 15.4 | 27.2 | 0.0 to 26.3 | 0.0 |
| 40 | 256 | 27.06 | 0.0 to 52.5 | 79.2 | 0.0 to 55.3 | 8.7 |
| 63 | 256 | 70.60 | 38.1 to 102.1 | 118.0 | 50.5 to 91.9 | 14.7 |
| 100 | 256 | 8.89 | 0.0 to 24.4 | 37.7 | 1.9 to 16.9 | 6.2 |
| 160 | 256 | 0.83 | 0.0 to 3.8 | 7.5 | 0.0 to 3.8 | 0.0 |
| 250 | 256 | 0.92 | 0.0 to 3.8 | 7.5 | 0.0 to 3.8 | 0.5 |

  At 63 t0, where one reference misses most, 90 % of the instances lie between 38/q and 102/q; the counts alone would spread them over 51/q to 92/q.
- **What this says**: the numbers of E7.1 for equal values are too low for these arrays in all sixteen geometries. For the paper's geometry about 20 events on average bring one reference within 10 % of 1/q and about 27 within 1 %, for independent drift exponents, by the law of the digits; for cells and digits of many bits the number has to be found for the geometry. A mean is a condition on an array; when the events are spread unevenly (exponents with a part in common, E19.4) the number of events of the transform itself decides. What three and four references promise for up to three and four wrong outputs does not rest on a number of events.
- **Limits**: the drift model of E1 without programming and read noise; two references that do not spread the values; 16 instances.
