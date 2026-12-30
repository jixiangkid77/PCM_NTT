# E19.3 protocol: the law of the lines on inputs it has not seen

Plan: `experiments/E19.3/E19_3_config.py`; code: `experiments/E19.3/E19_3_other_inputs.py`, with the law of `experiments/E19.2/E19_2_early_values.py`; independent check: `experiments/E19.3/independent/e19_3_check.py`.

## Why
- E19.2 explains the misses of s_0 at few events by the law of the lines: every output line gives its value with its own chance, once at most in a transform and independently of the other lines. The chances were counted in the same 4096 transforms as the misses, for one geometry and one reference, and the law was found after the counts. A law that says something about an array has to hold for inputs from which its chances were not taken.

## Definitions
- **Cases**: 4-bit cells with 8-bit digits at 1.005 to 1.012 t0, the six early times of E19.2, and 2-bit cells with 1-bit digits, the geometry of the paper, at 40, 63 and 100 t0; the 64 devices of E19.2 (drift exponents from the seeds 19200 to 19263), 256 rows, q = 7681, uniform inputs.
- **Two sets of inputs** for every device and time, 16 384 transforms each in the first case and 32 768 each in the second: from the first set the chance of every line (output, input digit and slice) and value, the share of its transforms in which the line gives it; from the second set the wrong outputs, the numbers of events K and the misses. Seeds `default_rng([1931, c, k, j, s])` with the place c of the case, device k, place j of the time and set s (0 the chances, 1 the misses), in blocks of 4096.
- **Law of the lines**: as in E19.2, P(sum = 0 | K), a line with several values counting as several; weighted with the wrong outputs of the second set at each K up to 149, device by device and time by time. A line that is never wrong in the first set has the chance 0. For s_128, whose factors are 1 and -1, the values of the odd outputs enter with the other sign.
- **Reported**: misses of s_0 and s_128 against the prediction by K (`by_events.csv`), by time (`by_time.csv`) and over all K up to 149 (`total.csv`); `lines_with_events` in `by_time.csv` counts a line once for each of its values, as the law does; 95 % intervals of the ratio by bootstrap over the devices (4000 replicates), exact binomial intervals of the rate; and the ratio to the same law with the chances of the second set itself, as E19.2 has it.

## Predictions and gates
- G1: over all times and K from 1 to 149 and both references together, count over prediction lies between 0.95 and 1.05 in both cases. The first case is expected to pass: it has the ratio 1.003 in E19.2, and what the law takes from the inputs are only averages of the lines.
- In the second case about 0.7 of the count is known to come from the closed form with equal chances and 0.96 (1/1.040) from the law of independent decisions of E6.6 at K = 2, so the prediction may fall short by a few percent there; the gate is the same.

## Known before the run
- A short run with 4 devices and 4096 transforms in each set: 1.011 (1.000 to 1.023) in the first case, 1.120 (1.024 to 1.197) in the second, where 338 misses were counted.

## Checks
- R3: the independent check rebuilds devices, inputs, events and the law with its own code. R4: every number in the Record traces to the tables, the records or the log.

## Record
- Run `20261230_1221` (12:21 to 15:12 JST): tables in `results/E19.3/20261230_1221/`, log `logs/E19.3/E19.3_20261230_1221.log`. G1 PASS in both cases; it compares the ratio itself with 0.95 to 1.05, and in the second case the interval of the ratio, 1.029 to 1.056, reaches beyond the upper limit. 7258 wrong outputs of the first case have more than 149 events and are not compared; s_0 misses 2 of them and s_128 one (`records/counts.npz`).
- **At a given number of events the law of the lines predicts the misses of inputs that it has not seen** (`total.csv`; over all times and K up to 149; how many transforms have each number of events is taken from the inputs of the misses):

| geometry | reference | wrong outputs | misses counted | predicted | counted over predicted | with the chances of the same inputs |
|---|---|---|---|---|---|---|
| 4-bit cells, 8-bit digits | s_0 | 5 699 710 | 87 396 | 87 251 | 1.002 (0.992 to 1.011) | 0.999 |
| 4-bit cells, 8-bit digits | s_128 | 5 699 710 | 95 275 | 95 306 | 1.000 (0.991 to 1.008) | 0.999 |
| 4-bit cells, 8-bit digits | both | 5 699 710 | 182 671 | 182 558 | 1.001 (0.994 to 1.007) | 0.999 |
| 2-bit cells, 1-bit digits | s_0 | 4 314 629 | 20 161 | 19 422 | 1.038 (1.022 to 1.054) | 1.039 |
| 2-bit cells, 1-bit digits | s_128 | 4 314 629 | 20 560 | 19 638 | 1.047 (1.031 to 1.063) | 1.047 |
| 2-bit cells, 1-bit digits | both | 4 314 629 | 40 721 | 39 061 | 1.043 (1.029 to 1.056) | 1.043 |

  For 4-bit cells with 8-bit digits the prediction is right over the 64 devices to the error of the count: 1.001 (0.994 to 1.007) over 182 671 misses, and s_128, which E19.2 did not try the law on, is as well predicted as s_0. For a single device the ratio is 0.92 to 1.07; the spread over the devices is 1.5 times for s_0 and 1.4 times for s_128 what the counts alone would give (`records/counts.npz`), and how much of this comes from the sampling of the chances in the first set is not separated. The chances of the same inputs give 0.999, no better, so the agreement of E19.2 did not come from using them twice.
- **For the 2-bit cells and 1-bit digits of the paper the prediction is 4 % too low**: 1.043 (1.029 to 1.056). This is the size of the difference that E6.6 has at K = 2 between the count and independent decisions, 1.040. The law takes the lines as independent; that the lines of a digit see the same input bits is the likely reason, but it is not separated here (in the first case E19.2 gave every line inputs of its own and found no difference). The closed form with equal values is much further off: at K = 2 it gives 154/q for every array of this geometry, against the 216/q and 220/q counted here.
- **By the number of events** (`by_events.csv`; the misses in 1/q and counted over predicted, where 50 or more are counted):

| K | 4-bit, 8-bit, s_0 | 4-bit, 8-bit, s_128 | 2-bit, 1-bit, s_0 | 2-bit, 1-bit, s_128 |
|---|---|---|---|---|
| 2 | 1374.9, 1.001 (0.987 to 1.015) | 1482.0, 0.991 (0.981 to 1.002) | 216.5, 1.042 (1.024 to 1.059) | 220.4, 1.050 (1.032 to 1.068) |
| 3-5 | 200.3, 1.001 (0.984 to 1.017) | 222.9, 1.008 (0.993 to 1.023) | 19.0, 1.020 (0.979 to 1.060) | 19.8, 1.047 (1.003 to 1.091) |
| 6-9 | 149.5, 1.006 (0.987 to 1.024) | 169.2, 1.017 (0.997 to 1.036) | 3.4, 0.955 (0.866 to 1.052) | 3.5, 0.988 (0.897 to 1.079) |
| 10-14 | 77.8, 0.992 (0.960 to 1.023) | 85.6, 1.017 (0.984 to 1.047) | 1.6, 1.140 (0.956 to 1.334) | 1.2, 0.869 (0.704 to 1.053) |
| 15-19 | 30.6, 1.018 (0.962 to 1.076) | 32.3, 0.982 (0.922 to 1.041) | – | – |
| 20-29 | 23.6, 0.997 (0.953 to 1.040) | 25.8, 1.025 (0.978 to 1.073) | – | – |
| 30-49 | 14.9, 1.029 (0.958 to 1.100) | 15.9, 0.966 (0.892 to 1.044) | – | – |
| 50-74 | 5.5, 0.992 (0.917 to 1.071) | 5.6, 1.030 (0.939 to 1.120) | – | – |
| 75-99 | 3.8, 1.097 (0.925 to 1.271) | 3.4, 0.926 (0.764 to 1.095) | – | – |
| 100-149 | 2.6, 0.989 (0.867 to 1.114) | 2.7, 1.119 (0.981 to 1.271) | – | – |

  In the first case the interval of every class contains 1 for both references; in the second it excludes 1 at K = 2 for both and at 3 to 5 for s_128 (1.003 to 1.091).
- **By time** (`by_time.csv`):

| time, t0 | events per transform | s_0: counted over predicted | s_128 |
|---|---|---|---|
| 1.005 (4-bit, 8-bit) | 0.6549 | 1.004 (0.981 to 1.029) | 0.986 (0.971 to 1.002) |
| 1.006 (4-bit, 8-bit) | 3.822 | 1.001 (0.990 to 1.011) | 1.000 (0.990 to 1.009) |
| 1.007 (4-bit, 8-bit) | 11.77 | 1.004 (0.987 to 1.022) | 1.024 (1.003 to 1.043) |
| 1.008 (4-bit, 8-bit) | 25.4 | 0.992 (0.956 to 1.027) | 0.996 (0.958 to 1.035) |
| 1.01 (4-bit, 8-bit) | 66.4 | 0.997 (0.926 to 1.073) | 1.020 (0.945 to 1.094) |
| 1.012 (4-bit, 8-bit) | 116.4 | 1.004 (0.880 to 1.130) | 1.102 (0.980 to 1.230) |
| 40 (2-bit, 1-bit) | 0.2871 | 1.075 (1.005 to 1.138) | 1.081 (1.020 to 1.144) |
| 63 (2-bit, 1-bit) | 1.969 | 1.039 (1.023 to 1.055) | 1.048 (1.032 to 1.066) |
| 100 (2-bit, 1-bit) | 8.519 | 1.010 (0.971 to 1.045) | 1.015 (0.971 to 1.058) |

  One of the twelve intervals of the first case excludes 1, s_128 at 1.007 t0; in the second case the law is low at 40 and 63 t0, and at 100 t0 the interval contains 1.
- **What this says**: the law of the lines may be used as a prediction for other inputs of the same device at the same time, not for another device. It needs no quantity fitted to the misses, only how often each line gives each wrong value and how many transforms have each number of events; here the first was counted in 16 384 or 32 768 transforms with known inputs and the exact value of every conversion, and the second was taken from the inputs of the misses. Over all K up to 149 and the 64 devices it is right within 1 % for the cells of 4 bits and digits of 8 of E19.2 and about 4 % low for the geometry of the paper; by class of K the intervals are wider.
- **R3** and **R4** (`experiments/E19.3/independent/e19_3_check.py`; `independent_check.txt`): PASS on every item.
