# E6.6 protocol: zero sums by the number of events, the law of that number, and one check alone

Plan: `experiments/E6.6/E6_6_config.py`; code: `experiments/E6.6/E6_6_count_laws.py`, `src/pcm_ntt/events.py`; independent check: `experiments/E6.6/independent/e6_6_check.py`.

## Why
- E7 gives the probability that K contributions sum to zero as a function of K. E6.5 compared laws with complete transforms at each time, where K varies; at a fixed K the comparison has not been made. Here it is, for every K, on the transforms of E6.5 and E21.1.
- E6.5 tested the variance of K inside an instance. A Poisson law says more than that its variance equals its mean: here the whole distribution is tested, its tail is counted, and its effect on the zero sums is computed.
- E7 and E6.5 treat the all-one reference. The same reasoning holds for any linear check with known weights: the finite set of values fixes which pairs of errors it cannot see. Here these pairs, and the triples, are counted exactly for every reference alone.

## Definitions
- **Transforms**: the records of the last formal runs of E6.5 (128 instances, nine times) and E21.1 (256 other instances, six times), 4096 uniform inputs for each instance and time: 4 718 592 + 6 291 456 = 11 010 048 transforms, N = 256, q = 7681, 2-bit cells, 1-bit digits. Nothing is simulated again.
- **K**: number of events (wrong converter decisions) of a transform; every event adds a value of the alphabet A, |A| = 50. **Zero sum**: the K contributions sum to 0 mod q, so s0 = 0. A zero sum with a wrong output is a **miss** of the all-one reference alone; a zero sum with a right output (the events cancel inside the coefficients) is counted in the column `right_outputs`.
- **Laws of P(zero sum | K)**:
  1. `law_uniform_mass`: K independent draws, each value of A equally likely, (1/q) sum_u phi(u)^K;
  2. `law_measured_mass`: the same with the mass of E6.4 (other instances, pooled over its times), the measured mass of E7;
  3. `law_device_mass`: the same with the mass of the instance and time itself, computed from its drift exponents (`events.py`, no fitted quantity);
  4. `law_device_decisions`, for K up to 16: every converter decision c of the instance independent with its own probability p_c and its value v_c. A decision that can be wrong by +1 and by -1 level enters as two. With the odds o_c = p_c / (1 - p_up - p_down), the probability of this error over that of a right decision, P(zero sum | K) is the coefficient of z^K in (1/q) sum_u prod_c (1 + z o_c e(u v_c / q)) over the coefficient of z^K in prod_c (1 + z o_c).
  Laws 3 and 4 are averaged over the instances and times with the number of transforms that each has at this K. Law 4 keeps what law 3 loses: a decision is wrong once at most. Law 3 can draw one decision twice, while in an array the second event of a row and slice is at another digit; `three_events.csv` counts what this adds to law 3 at K = 3. Neither law knows the rows, and neither knows that decisions of one digit share the input bits.
- **Classes of K**: 1 to 16 one by one, 17-20, 21-24, 25-32, 33-48, 49-64, 65 and more; sums over 2-16, 3-16, 4-16, 5-16, 17 and more, 2 and more, 3 and more. By time: K = 2, 3-4, 5-8.
- **Intervals**: 95 %, bootstrap over the 384 instances (4000 replicates), an instance carrying all its transforms (in the tables by time over the 128 or 384 instances of that time, in G5 over the 416 instances of the four data sets; `stats.ratio_bootstrap`, seed 1); the share also with the exact binomial interval, for a count of 0 its one-sided 95 % limit. The ratio of simulated zero sums to those of a law is a paired bootstrap; it is given where the law expects 5 zero sums or more.
- **Law of K**, for each instance and time against the Poisson law of the same mean (instances of both sets together):
  - chi-square of the histogram of K; both tails are joined until they hold an expected number of 5 or more; classes minus 2 degrees of freedom; an instance is tested if it has three classes or more. Rejections at 1 %, and the chi-square summed over the instances divided by the summed degrees of freedom;
  - the same for 2000 sets of Poisson counts with the same means (mean and largest number of rejections; central 99 % range of the ratio; `poisson_larger`: (m + 1)/(2000 + 1) with m the number of sets whose ratio is at least the observed one);
  - median total variation distance to the Poisson law, and the same for the Poisson counts;
  - observed over Poisson numbers of transforms with K = 0, 1, 2 and 3;
  - tail: transforms beyond the smallest k with P(K > k) <= 0.001, against the number the Poisson laws give.
- **Effect of the law of K**: share of zero sums among the transforms with K >= 1, simulated and from law 3 with (a) the counted distribution of K of each instance, (b) a Poisson K in each instance, (c) a Poisson K in each instance and one mass for all, the masses of the devices weighted by the counted events, (d) one Poisson K with the mean of all instances and this one mass.
- **Onset**: at each time the number of instances with a wrong output and with a miss, and the 5 %, 50 % and 95 % points of the share of wrong outputs over the instances.
- **One check alone**: weights c_i, i < n. A pair is two coordinates i != j with values a, b of A (ordered: n(n - 1)|A|^2 pairs); it is silent if c_i a + c_j b = 0 mod q. A triple is three distinct coordinates with values of A. Both are counted exactly for the references r = 0 to 2 of E0.1 and the fourth, r = 3, of E27, forward (c_i = g_i^-r) and inverse (c_j = g^j with g = h w^r), for the cyclic and the negacyclic transform mod 7681, one half of the ML-KEM transform and the ML-DSA transform, and given in units of 1/q. `ratios_that_cancel`: number of different ratios c_i / c_j (i != j) at which two values of A can cancel. `qP_K`, `K_within_10%`, `K_within_1%`: the law of K independent contributions, coordinate and value uniform, with the character sum of the weighted values c_i a, and the smallest K from which q P stays within the tolerance.
- **Against the transforms**: the outputs of E21.1 (references 0 to 2) and of E28 (references 0 to 3; uniform inputs as residues; 7681, ML-KEM, ML-DSA) with two wrong coefficients from two events: how many each reference alone misses, and the share that the exact pairs give with uniform values, with the values weighted by the mass of the instance and time (`own_mass`), and with the rows kept (`own_rows`): two decisions, each at its own probability, given that they are wrong in different rows, that is the sum of o_c o_d over the pairs of decisions in rows i != j with c_i v_c + c_j v_d = 0, over the same sum without this condition. The mass alone puts both events into rows drawn at random; but some rows of an instance are wrong far more often than others, and which values they add depends on the row. The events of an instance lie in few rows, so the pairs of an instance repeat the same rows; the intervals `lo`, `hi` and those of the ratio to the exact pairs resample instances, the exact binomial interval is given beside them. The outputs with two wrong coefficients from more than two events and those with three or more wrong coefficients are given beside them. All of this is for 2-bit cells and 1-bit digits, alphabets of 50, 44 and 90 values.
- **Misses by instance** (`misses_by_instance.csv`): the references 1 and 2, which all four data sets record and which never miss the same pair, together against both laws of the device: the ratio, and the deviance 2 sum n ln(n / m) between the misses n of the 416 instances and a law m scaled to the same sum. Its distribution comes from 4000 random allocations of the misses with the shares of the law; `allocations_larger` is (m + 1)/(4000 + 1) with m the number of allocations whose deviance is at least the observed one.

## Predictions and gates
- G1: with K = 1 there is no zero sum and no right output (one value of A is never 0 mod q).
- G2: law 4 is within 10 % of the simulated zero sums at K = 2 and over K = 2 to 16 and 3 to 16. It misses the shared input bits, which E6.5 found to add 4.2 % to the misses over all times.
- Law 3 is expected high at K = 3: two events in the same row and slice have the same sign and different exponents, and no third value of A cancels such a pair as often as it cancels two independent draws.
- The law of K is expected close to Poisson up to 50 t0 and overdispersed later (the test of the variance in E6.5 rejects 3 of 128 instances at 40 t0 and 5 at 50 t0, where Poisson counts give 1.9 and 1.4); (b) is expected close to (a) at every time, (d) not.
- G3: a reference whose weights are all 1 misses exactly 1/|A| of the pairs.
- G4: for every reference the law of three independent contributions equals the integer count of triples of any coordinates to 1e-6 of its value.
- G5: the number of outputs with two wrong coefficients that the weighted references miss alone, summed over the references 1 and 2 and the four data sets, agrees with the number that independent decisions give when the rows are kept: the paired interval of their ratio over the instances includes 1, and the deviance over the instances lies in the central 99 % range of the random allocations.

## Known before the run
- Trials on the records of E6.5 alone before this plan: zero sums at K = 2 in 2.79 % of the transforms, 1.05 times law 3 with the simulated mass of each instance, and 0.85 times at K = 3; instances that reject the Poisson law at 1 %: 0, 1, 3, 3, 4, 11, 37, 119 and 128 from 25 to 250 t0; pair shares of the four forward references for 7681, ML-KEM and ML-DSA.
- A short run with 6 instances of each set: a first version of the plan had law 3 in G2, which was too high at K = 3 there, and law 4 was added to see whether the pairs in one row and slice explain it.
- A first run of this plan gave the pairs missed by a single reference only exact binomial intervals and the law of the mass: 242 missed by the references 1 to 3 against 271.6. The intervals over the instances and the law that keeps the rows were added after it; with the rows kept an independent recount gave 241.5. G5 was first stated with the law of the mass and held; it was restated with the rows kept when the recount had already given this number, so it is a comparison and no prediction. A later run took reference 3 out of it, because it misses 21 pairs that reference 1 misses too, and added the comparison by instance, the split of law 3 at K = 3, law (c) and 2000 instead of 200 sets of Poisson counts. The other tables are the same.

## Checks
- R3: the independent check rebuilds the tables from the records with its own code: laws 1 to 4 in the space of the sums instead of the characters, the chi-square test, the exact pairs and triples by another enumeration, and draws its own sets of Poisson counts and allocations. R4: every number in the Record traces to a table, the records or the log.

## Record
- Run `20261226_2115` (21:15 to 21:42 JST), no simulation: `results/E6.6/20261226_2115/`, log `logs/E6.6/E6.6_20261226_2115.log`; it reads the records of E6.5 `20261225_0010`, E21.1 `20261224_2311` and E28 `20261226_0046`, and the mass of E6.4 `20261224_2200`. G1 to G5 PASS.
- **R3** and **R4** (`experiments/E6.6/independent/e6_6_check.py`; `independent_check.txt`): PASS on every item.
- **Zero sums by the number of events** (`by_count.csv`, 16 of its 29 rows), share of the transforms with K events, with the 95 % interval over the instances, and the laws; the last two columns are the simulated zero sums over those of laws 3 and 4:

| K | transforms | zero sums | share | interval | x q | law 1, uniform mass | law 2, mass of E6.4 | law 3, mass of the device | law 4, decisions of the device | / law 3 | / law 4 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 018 571 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | | |
| 2 | 600 961 | 16 821 | 2.799e-2 | 2.726e-2 to 2.869e-2 | 215.0 | 2.000e-2 | 2.866e-2 | 2.681e-2 | 2.692e-2 | 1.044 (1.027 to 1.061) | 1.040 (1.023 to 1.056) |
| 3 | 422 838 | 1236 | 2.923e-3 | 2.753e-3 to 3.103e-3 | 22.5 | 2.304e-3 | 3.612e-3 | 3.406e-3 | 2.949e-3 | 0.858 (0.811 to 0.906) | 0.991 (0.939 to 1.045) |
| 4 | 325 513 | 1014 | 3.115e-3 | 2.913e-3 to 3.319e-3 | 23.9 | 1.833e-3 | 3.141e-3 | 2.937e-3 | 2.899e-3 | 1.061 (0.997 to 1.123) | 1.074 (1.010 to 1.138) |
| 5 | 277 890 | 311 | 1.119e-3 | 9.919e-4 to 1.248e-3 | 8.60 | 6.862e-4 | 1.194e-3 | 1.134e-3 | 1.039e-3 | 0.987 (0.877 to 1.100) | 1.077 (0.956 to 1.201) |
| 6 | 252 042 | 207 | 8.213e-4 | 7.088e-4 to 9.409e-4 | 6.31 | 4.597e-4 | 8.128e-4 | 7.748e-4 | 7.459e-4 | 1.060 (0.916 to 1.211) | 1.101 (0.952 to 1.257) |
| 8 | 214 932 | 93 | 4.327e-4 | 3.466e-4 to 5.212e-4 | 3.32 | 2.243e-4 | 3.644e-4 | 3.501e-4 | 3.342e-4 | 1.236 (0.990 to 1.488) | 1.295 (1.036 to 1.558) |
| 12 | 105 720 | 18 | 1.703e-4 | 9.982e-5 to 2.496e-4 | 1.31 | 1.417e-4 | 1.742e-4 | 1.681e-4 | 1.623e-4 | 1.013 (0.594 to 1.485) | 1.049 (0.616 to 1.536) |
| 21-24 | 334 041 | 46 | 1.377e-4 | 9.751e-5 to 1.793e-4 | 1.06 | 1.303e-4 | 1.313e-4 | 1.311e-4 | | 1.050 (0.744 to 1.367) | |
| 25-32 | 640 240 | 85 | 1.328e-4 | 1.045e-4 to 1.610e-4 | 1.02 | 1.302e-4 | 1.304e-4 | 1.303e-4 | | 1.019 (0.802 to 1.235) | |
| 65 and more | 614 722 | 66 | 1.074e-4 | 8.377e-5 to 1.335e-4 | 0.825 | 1.302e-4 | 1.302e-4 | 1.302e-4 | | 0.825 (0.643 to 1.025) | |
| 2-16 | 3 183 028 | 19 976 | 6.276e-3 | 6.095e-3 to 6.455e-3 | 48.2 | 4.444e-3 | 6.496e-3 | 6.086e-3 | 6.027e-3 | 1.031 (1.016 to 1.047) | 1.041 (1.026 to 1.057) |
| 3-16 | 2 582 067 | 3155 | 1.222e-3 | 1.166e-3 to 1.278e-3 | 9.39 | 8.231e-4 | 1.338e-3 | 1.263e-3 | 1.164e-3 | 0.967 (0.931 to 1.003) | 1.050 (1.011 to 1.089) |
| 4-16 | 2 159 229 | 1919 | 8.887e-4 | 8.398e-4 to 9.362e-4 | 6.83 | 5.330e-4 | 8.924e-4 | 8.433e-4 | 8.145e-4 | 1.054 (1.003 to 1.105) | 1.091 (1.038 to 1.143) |
| 5-16 | 1 833 716 | 905 | 4.935e-4 | 4.568e-4 to 5.307e-4 | 3.79 | 3.023e-4 | 4.933e-4 | 4.716e-4 | 4.444e-4 | 1.046 (0.972 to 1.120) | 1.111 (1.031 to 1.189) |
| 17 and more | 3 111 356 | 367 | 1.180e-4 | 1.055e-4 to 1.303e-4 | 0.906 | 1.303e-4 | 1.307e-4 | 1.306e-4 | | 0.903 (0.808 to 0.998) | |

- **G1**: none of the 1 018 571 transforms with one event has a zero sum or a right output. 49 transforms with events have a right output, all with K = 2; they are zero sums, so the rate per wrong output at K = 2 is 2.791e-2.
- **G2**: law 4 gives 1.040, 1.041 and 1.050 at K = 2, 2 to 16 and 3 to 16. Two and three events make 90 % of the zero sums up to 16, so the gate holds through them. From four events on the simulation exceeds law 4 by more, 1.091 (1.038 to 1.143) over 4 to 16, and law 3 by 5 %. Law 4 leaves out the input bits that the decisions of one digit share: in E6.5 (`cancel.csv`) the pairs that can cancel are 1.08 to 1.48 times as many as in the device inside one digit and 0.995 to 1.019 times across digits, from 40 t0 on; its misses at 80 and 100 t0 are 1.003 and 0.984 times those of a law that keeps this dependence and 1.041 and 1.077 times those of independent decisions (`miss.csv`). I take the excess to be of this kind; it is not split by digit here.
- At K = 3 law 4 is within the interval, 0.991 (0.939 to 1.045), where law 3 gives 17 % too many zero sums (0.858): 204 of its 1440 draw one decision twice, 2^e + 2^e - 2^(e + 1), which an array cannot do (`three_events.csv`). The pairs in one row and slice, which I had predicted as the reason, law 3 draws as often as law 4.
- The uniform mass gives 71 % of the zero sums at K = 2 and between 52 % and 79 % from K = 3 to 8; the mass of E6.4 gives 1.02 times the simulated share at K = 2, 1.24 times at K = 3 and 0.84 to 1.14 times from K = 4 to 8. From 14 events on every class has 1/q inside its interval; over 17 events or more 367 zero sums in 3 111 356 transforms are 0.906 of 1/q (0.810 to 1.001 over the instances) and 0.903 of law 3 (0.808 to 0.998): at the edge of what 1/q allows, on the low side; the transforms of E28 mod 7681 give 63 in 518 895, 0.933 of 1/q (log).
- **By time** (`by_count_and_time.csv`): with two events the share grows from 2.389e-2 at 40 t0 to 2.962e-2 at 80 t0, as laws 3 and 4 do (2.223e-2 to 2.862e-2 and 2.252e-2 to 2.867e-2): both because the mass of the events of an instance moves with time and because the transforms with two events come from other instances; at a fixed K the share is not a constant of the alphabet. Simulated over law 4: 0.983 to 1.065 at K = 2 from 40 to 100 t0; 0.982 to 1.120 at K = 3 and 4, but 1.295 (1.069 to 1.526) at 50 t0.
- **Law of K** (`law_of_counts.csv`), instances that reject a Poisson law at 1 % and the same number for Poisson counts (mean and largest of 2000 sets); share of these sets with a larger chi-square:

| time (t0) | instances tested | mean K | reject | Poisson counts | chi-square per degree of freedom | 99 % range of Poisson counts | sets with a larger one | median distance | of Poisson counts | tail, observed over Poisson |
|---|---|---|---|---|---|---|---|---|---|---|
| 25 | 25 | 0.0187 | 2 | 0.24 (3) | 1.634 | 0.425 to 1.800 | 0.0150 | 0.0001 | 0.0001 | 1.082 (0.958 to 1.205) |
| 32 | 90 | 0.1047 | 1 | 0.92 (5) | 1.207 | 0.685 to 1.435 | 0.0770 | 0.0012 | 0.0010 | 0.937 (0.782 to 1.091) |
| 40 | 384 | 0.3054 | 5 | 3.94 (12) | 1.066 | 0.871 to 1.132 | 0.1079 | 0.0033 | 0.0032 | 0.967 (0.887 to 1.045) |
| 50 | 128 | 0.9060 | 3 | 1.33 (6) | 1.077 | 0.844 to 1.180 | 0.1124 | 0.0077 | 0.0079 | 1.100 (0.952 to 1.253) |
| 63 | 384 | 2.0706 | 13 | 4.01 (13) | 1.205 | 0.928 to 1.078 | none | 0.0132 | 0.0127 | 1.129 (1.055 to 1.204) |
| 80 | 128 | 4.7977 | 11 | 1.38 (8) | 1.325 | 0.911 to 1.097 | none | 0.0192 | 0.0178 | 1.290 (1.163 to 1.419) |
| 100 | 384 | 8.7832 | 109 | 4.06 (12) | 1.675 | 0.953 to 1.046 | none | 0.0264 | 0.0218 | 1.540 (1.460 to 1.618) |
| 160 | 384 | 26.9168 | 350 | 4.20 (12) | 3.047 | 0.968 to 1.036 | none | 0.0452 | 0.0302 | 2.357 (2.264 to 2.445) |
| 250 | 384 | 61.9046 | 384 | 4.32 (15) | 5.480 | 0.974 to 1.027 | none | 0.0718 | 0.0378 | 3.764 (3.649 to 3.889) |

  At no single time up to 50 t0 (mean K 0.91) is a Poisson law rejected at the 1 % level: the number of rejections and the chi-square lie inside the range of Poisson counts, and the interval of the tail includes 1. But the chi-square is high at all four times, and the four shares of larger ones together have a probability of 0.004 (Fisher's combination): a small deviation from the Poisson law is there before 63 t0, too small to show at one time. From 63 t0 on no set of Poisson counts reaches the chi-square, and the tail holds more transforms than the Poisson laws give. The deviation is small at 63 t0 (the numbers of transforms with 0, 1, 2 and 3 events are 1.0115, 0.9995, 0.9905 and 0.9949 times the Poisson ones, the tail 1.129 times) and grows with time.
- **Effect** (`effect_of_counts.csv`), share of zero sums among the transforms with events:

| time (t0) | simulated | (a) counted K | (b) Poisson K in each instance | (c) as (b), one mass for all | (d) one Poisson K for all |
|---|---|---|---|---|---|
| 25 | 3.506e-4 (1.561e-4 to 5.654e-4) | 2.773e-4 | 2.731e-4 | 9.582e-4 | 2.977e-4 |
| 32 | 1.483e-3 (1.097e-3 to 1.882e-3) | 1.306e-3 | 1.337e-3 | 2.588e-3 | 1.554e-3 |
| 40 | 3.714e-3 (3.433e-3 to 4.007e-3) | 3.483e-3 | 3.467e-3 | 4.830e-3 | 4.095e-3 |
| 50 | 7.533e-3 (7.042e-3 to 8.024e-3) | 7.059e-3 | 7.075e-3 | 8.517e-3 | 8.862e-3 |
| 63 | 9.118e-3 (8.841e-3 to 9.398e-3) | 8.907e-3 | 8.967e-3 | 9.858e-3 | 1.059e-2 |
| 80 | 4.831e-3 (4.388e-3 to 5.296e-3) | 4.758e-3 | 4.734e-3 | 4.991e-3 | 4.476e-3 |
| 100 | 1.089e-3 (9.988e-4 to 1.183e-3) | 1.060e-3 | 1.015e-3 | 1.066e-3 | 7.594e-4 |
| 160 | 1.233e-4 (1.062e-4 to 1.405e-4) | 1.323e-4 | 1.320e-4 | 1.323e-4 | 1.313e-4 |
| 250 | 1.157e-4 (9.855e-5 to 1.335e-4) | 1.302e-4 | 1.302e-4 | 1.302e-4 | 1.302e-4 |

  All four columns use independent draws (law 3). A Poisson K in each instance changes the share by about 4 % at most against the counted K (100 t0), also at the times where the Poisson law itself is rejected. With one mass for all instances the share is 3.5 times that of the counted K at 25 t0, 2.0 times at 32 t0, and 39, 21, 11 and 5 % high from 40 to 80 t0. One Poisson K for all is 18 to 26 % high from 32 to 63 t0 and 28 % low at 100 t0. So the instances have to be kept apart, by their mass early and by their mean at 100 t0; the form of the law inside one hardly matters.
- **Onset** (`onset.csv`): at 25 t0 every one of the 384 instances has a wrong output within 4096 transforms; the share of wrong outputs is 0.977 % for the median instance and 0.244 % to 5.695 % between the 5 % and 95 % points; 10 instances have a miss, one each. At 40 t0 the median is 21.45 % (10.46 % to 51.49 %) and 330 of 384 instances have a miss.
- **G3, G4 and one check alone** (`single_checks.csv`), shares in units of 1/q; references in one row agree in every column of the table:

| transform | reference | different weighted values | silent pairs | silent triples | largest phi | K within 1 % |
|---|---|---|---|---|---|---|
| 7681 | all-one | 50 | 153.6 | 17.7 | 0.6673 | 17 |
| 7681, forward (cyclic and negacyclic) and cyclic inverse | 1 and 3 | 3840 | 1.566 | 1.001 | 0.0210 | 3 |
| 7681, forward (cyclic and negacyclic) and cyclic inverse | 2 | 3200 | 1.807 | 1.004 | 0.0236 | 3 |
| 7681, negacyclic inverse | 0 to 3 | 7680 | 0.4819 | 1.001 | 0.0073 | 3 |
| ML-KEM, forward | all-one | 44 | 75.66 | 4.924 | 0.5772 | 13 |
| ML-KEM, forward | 1 and 3 | 1664 | 1.571 | 0.996 | 0.0317 | 3 |
| ML-KEM, forward | 2 | 1408 | 1.787 | 0.9899 | 0.0370 | 3 |
| ML-KEM, inverse | 0 to 3 | 3328 | 0.4874 | 1.001 | 0.0086 | 3 |
| ML-DSA, forward | all-one | 90 | 9.312e4 | 6070 | 0.8181 | 36 |
| ML-DSA, forward | 1 and 3 | 11 520 | 365.2 | 0.7795 | 0.0374 | 5 |
| ML-DSA, forward | 2 | 5760 | 1095 | 1.968 | 0.0590 | 5 |
| ML-DSA, inverse | 0 to 3 | 23 040 | 0 | 0.9329 | 0.0248 | 5 |

  The all-one reference misses 1/50, 1/44 and 1/90 of the pairs. A weighted reference spreads the alphabet over n |A| products, as far as they differ: for q = 7681 and 3329 pairs are then missed at 0.48 to 1.81 times 1/q, but for ML-DSA, whose modulus is far larger than n |A| = 23 040, the forward references still miss 365 and 1095 times 1/q of the pairs. The weights of the inverse negacyclic transforms are the powers g^0 to g^(n - 1) of one element of order 2n for every r, so no two of them are equal or opposite (forward: a constant times the powers of an element of order n for r = 1 and 3, n/2 for r = 2). No reference of them has all weights 1, their shares of pairs are the lowest, and for ML-DSA no pair with values in A at all is silent in any of the four.
- **G5, against the transforms** (`single_against_transforms.csv`), outputs with two wrong coefficients from two events; shares in units of 1/q with the interval over the instances, what the exact pairs give with uniform values, with the mass of the device and with its rows kept, and the number of misses that the last one gives:

| transforms | reference | outputs | missed | share | uniform values | mass of the device | rows kept | misses, rows kept | missed / rows kept |
|---|---|---|---|---|---|---|---|---|---|
| E21.1, 7681 | all-one | 273 753 | 8539 | 239.6 (233.1 to 245.8) | 153.6 | 210.1 | 231.5 | 8250.9 | 1.035 (1.012 to 1.058) |
| E21.1, 7681 | 1 | 273 753 | 40 | 1.122 (0.7091 to 1.601) | 1.566 | 1.272 | 1.141 | 40.7 | 0.983 (0.670 to 1.334) |
| E21.1, 7681 | 2 | 273 753 | 113 | 3.171 (2.465 to 3.945) | 1.807 | 2.951 | 2.88 | 102.6 | 1.101 (0.901 to 1.316) |
| E28, 7681 | all-one | 34 315 | 1010 | 226.1 (210 to 242.2) | 153.6 | 206.6 | 225.6 | 1008.1 | 1.002 (0.945 to 1.060) |
| E28, 7681 | 1 | 34 315 | 2 | 0.4477 (0 to 1.13) | 1.566 | 1.286 | 1.116 | 5.0 | |
| E28, 7681 | 2 | 34 315 | 5 | 1.119 (0.2246 to 2.06) | 1.807 | 2.961 | 2.107 | 9.4 | 0.531 (0.107 to 1.048) |
| E28, 7681 | 3 | 34 315 | 2 | 0.4477 (0 to 1.13) | 1.566 | 1.286 | 1.071 | 4.8 | |
| E28, ML-KEM | all-one | 54 021 | 2005 | 123.6 (114.6 to 132.2) | 75.66 | 100.3 | 114.4 | 1856.0 | 1.080 (1.032 to 1.128) |
| E28, ML-KEM | 1 | 54 021 | 26 | 1.602 (0.8618 to 2.433) | 1.571 | 1.36 | 1.172 | 19.0 | 1.367 (0.833 to 2.032) |
| E28, ML-KEM | 2 | 54 021 | 30 | 1.849 (1.075 to 2.736) | 1.787 | 3.083 | 2.458 | 39.9 | 0.752 (0.477 to 1.061) |
| E28, ML-KEM | 3 | 54 021 | 24 | 1.479 (0.745 to 2.265) | 1.571 | 1.36 | 1.122 | 18.2 | 1.318 (0.781 to 1.937) |
| E28, ML-DSA | all-one | 6637 | 100 | 1.263e5 (1.009e5 to 1.529e5) | 9.312e4 | 1.091e5 | 1.218e5 | 96.4 | 1.037 (0.830 to 1.258) |
| E28, ML-DSA | 1 | 6637 | 0 | 0 | 365.2 | 606.7 | 480.9 | 0.4 | |
| E28, ML-DSA | 2 | 6637 | 0 | 0 | 1095 | 1641 | 1412 | 1.1 | |
| E28, ML-DSA | 3 | 6637 | 0 | 0 | 365.2 | 606.7 | 480.9 | 0.4 | |

  The references 1 and 2 against both laws of the device (`misses_by_instance.csv`), 416 instances:

| law | missed | expected | missed / expected | deviance over the instances | of random allocations, mean and 99 % range | allocations with a larger one |
|---|---|---|---|---|---|---|
| decisions in two rows (rows kept) | 216 | 218.1 | 0.990 (0.858 to 1.132) | 353.3 | 351.2 (305.7 to 403.5) | 0.4459 |
| mass of the device | 216 | 243.3 | 0.888 (0.747 to 1.044) | 488.0 | 392.9 (349.0 to 437.0) | none of 4000 |

  No fitted quantity enters: the exact pairs of a reference and the drift exponents of an instance give the number of misses, 218.1 against 216, ratio 0.990 (0.858 to 1.132). The sum alone does not decide between the two laws, the instances do: their misses scatter around the law with the rows kept as random allocations do, around the law of the mass they do not. Single references rest on 2 to 113 misses (none for ML-DSA, 0.4 to 1.1 expected). Reference 3 misses 26 pairs in E28, 23.4 expected; 21 of them reference 1 misses too: equal values at two points g and -g are silent for every odd r.
- The all-one reference misses 1.002 to 1.080 times as many pairs as the law with the rows kept gives, and the interval leaves 1 out for E21.1 and ML-KEM: the law ignores that two events of one digit share the input bits (E6.5). The 216 misses of the weighted references cannot show an excess of a few percent.
- 53 060 more outputs of E21.1 have two wrong coefficients from three or more events; the references 0, 1 and 2 miss 13, 3 and 4 of them.
- With three or more wrong coefficients the weighted references miss 0.908 to 1.154 times 1/q for q = 7681 and 0.940 to 1.018 for ML-KEM; the all-one reference misses 2.1 to 4.1 times 1/q for these two moduli and 479 times for ML-DSA (6 of 104 967).
