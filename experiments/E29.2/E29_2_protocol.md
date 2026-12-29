# E29.2 protocol: the transforms of ML-KEM and ML-DSA and their inverses in stages of small arrays with fitted devices

Plan: `experiments/E29.2/E29_2_config.py`; code: `experiments/E29.2/E29_2_standard_transforms.py`; independent check: `experiments/E29.2/independent/e29_2_check.py`.

## Why
- E29 shows that a transform comes out right on arrays with fitted devices when it runs in stages of small arrays and every sub-transform is checked with four references, for the cyclic transform of 256 points mod 7681 with uniform inputs. The standards FIPS 203 and FIPS 204 use other moduli, 3329 and 8 380 417, negacyclic transforms, of two times 128 points for ML-KEM, and many of their inputs are small. E0.1 derives the references of these transforms, and E28 runs them on one large array with the illustrative drift model. Here both come together, with the inverse transforms.

## Definitions
- **Transforms**: y_k = sum_j x_j zeta^(j (2k + 1)) mod q, k in natural order: ML-KEM q = 3329, zeta = 17, 128 points, for the even and for the odd coefficients of a polynomial (a transform is wrong if one of the two is); ML-DSA q = 8 380 417, zeta = 1753, 256 points. The bit-reversed order of the standards only renames the outputs. **Inverse transforms**: y_k = (1/n) zeta^(-k) sum_j x_j zeta^(-2 j k) mod q, which gives the coefficients back from the outputs in natural order; the same two moduli, 128 points twice and 256 points.
- **Stages**: n = r1 r2, r1 = 16 and r2 = 8 (ML-KEM) or 16 (ML-DSA). With j = r2 a + b and k = k1 + r1 k2 the first stage computes r2 sub-transforms sum_a x_(r2 a + b) zeta^(r2 a (2 k1 + 1)) with one array that holds this 16-point negacyclic matrix, so that the coefficients enter as they are; the outputs are multiplied by zeta^(b (2 k1 + 1)); the second stage computes r1 cyclic sub-transforms with zeta^(2 r1). The inverse has two cyclic stages, with zeta^(-2 r2) and with zeta^(-2 r1), the products by zeta^(-2 b k1) between them and one product by zeta^(-k)/n for every output at the end. One array for each stage, as in E29.
- **Outside the arrays**: the products between the stages (forward 224 for a polynomial of ML-KEM and 240 for one of ML-DSA; inverse 210 and 225, and 256 more at its end), the products of transforms between a forward and an inverse one, the references, the repairs and the sub-transforms computed again are digital and exact. No check of a sub-transform covers a product between the stages or at the end. How many sub-transforms are repaired or computed again depends on the inputs, which are secret in parts of both standards; a constant run time is not treated here. The circuits of E26 to E26.4 are for 7681 only.
- **Arrays**: 1-bit cells, 1-bit digits, 12 slices and 12 digits for 3329, 23 and 23 for 8 380 417; the three device fits of E25 with the calibration of the population and of every output line, five times from the first read to one year, 64 instances.
- **Inputs**: residues mod q; ML-KEM CBD(2) and uniform, ML-DSA uniform on -2 to 2 and uniform on [0, q), both inverses uniform, since their inputs are sums of products of transforms; 512 polynomials for each instance, law and time. The share of ones among the input bits of the first stage orders the laws: CBD(2) 0.14, uniform on -2 to 2 mod 8 380 417 0.30, uniform 0.47 and 0.50. The other small laws of the standards lie between these (CBD(3) 0.18, uniform on -4 to 4 0.38, from the residues of their values), the masks of ML-DSA at the uniform end. The second stage works on the right outputs of the first: under a check they are right unless the check has failed, and then the transform is counted as wrong.
- **Checks** of a sub-transform by the references c_r,i = g_i^(-r) of its own points g_i: three references with one error to repair (rule `all`), four with one error or two with values in the alphabet (rule 5), and the same without equal values half a turn apart (rule 7). A rejected sub-transform is computed again digitally. `wrong_with_s0`: transforms of which s_0 alone passes a wrong sub-transform; `wrong_without_check`: transforms with a wrong sub-transform, a share in `system.csv` and a count in `summary.csv`.
- **Exact patterns** (`patterns.csv`), with the count of E27.1 for the points and the alphabet of each stage (46 values for 3329, 90 for 8 380 417): errors in three coordinates with values in the alphabet that three references take for one error, and patterns of five values with four zero syndromes, which four references would need for a wrong repair of such an error.
- **Tables**: `system.csv` by case, its entries means over 64 instances; `stages.csv` by stage over all devices, calibrations and times: `lo` and `hi` 95 % intervals of `s0_times_q` from 4000 bootstrap replicates over the 384 instances, the five times of an instance kept together; `ones` the share of ones among the input bits at the first read; `rejected_by_rule_5` and `expected_wrong_repair_3` and `_4`, the wrong repairs that rule `all` and rule 5 would make if the syndromes of the sub-transforms that rule 5 rejects were uniform (an upper estimate: those with two wrong coefficients cannot be repaired wrongly). `summary.csv` by transform and inputs, with a row `all` for both inputs of a forward transform: `upper_limit` the upper end of the exact 95 % interval, one-sided where the count is 0, with the transforms taken as independent.
- **Seeds**: arrays `default_rng([2920, t, d, c, k, s])` with transform t (forward ML-KEM 0, ML-DSA 1, inverse 2 and 3), device d, calibration c, instance k and stage s; inputs `default_rng([2921, 2920, t, d, c, k, l, j])` with law l and time j, drawn as an array of n x 512 residues, for ML-KEM n x 1024 with columns b and 512 + b as the two halves of polynomial b.

## Predictions and gates
- R0: the two stages without errors give the direct matrix of the standard on 64 random inputs, and the inverse gives them back from the outputs.
- G1: no pattern of five in any stage.
- G2: no wrong transform with four references and rule 7.
- G3: no wrong sub-transform passes as clean under any of the three schemes.
- Expected: with 45 exponents spread over a group of 8 380 416 elements the alphabet of ML-DSA leaves almost no coincidences; three references may repair some outputs with three or more errors wrongly for 3329, whose syndromes are the smallest.

## Known before the run
- A short run with 2 instances and 64 polynomials: R0 and G1 to G3 passed; the exact patterns, which have no random part, were seen: no three values of the alphabet are taken for one error in any stage, unlike in the stages of 16 points mod 7681 (416, E27.1).
- The forward transforms ran first and their results were known when the inverse transforms were added to the plan, with the gates unchanged. The script was extended for them; it gives the instance files of the first part again.

## Checks
- R3: the independent check builds the transforms from the standards, rebuilds instances from the conductances of E25 with its own array, checks and decoders, and recomputes every table from the records. R4: every number in the Record traces to a table, the records or the log.

## Record
- Run `20261229_2257` (22:57 to 00:45 JST, the inverse transforms 02:19 to 03:01): tables in `results/E29.2/20261229_2257/`, log `logs/E29.2/E29.2_20261229_2257.log`; 5 898 240 transforms, 235 929 600 sub-transforms, in 180 cases of transform, inputs, device, calibration and time. R0 and G1 to G3 PASS.
- **No wrong transform with four references** (`summary.csv`), forward or inverse, with rule 5 or rule 7:

| transform | inputs | transforms | with a wrong sub-transform | wrong with s_0 alone | three references | four, rule 5 | four, rule 7 |
|---|---|---|---|---|---|---|---|
| ML-KEM | CBD(2) | 983 040 | 724 899 | 53 234 | 10 | 0 | 0 |
| ML-KEM | uniform | 983 040 | 810 680 | 27 578 | 17 | 0 | 0 |
| ML-DSA | uniform(2) | 983 040 | 900 359 | 13 952 | 0 | 0 | 0 |
| ML-DSA | uniform | 983 040 | 922 327 | 8 016 | 0 | 0 | 0 |
| ML-KEM inverse | uniform | 983 040 | 806 236 | 28 557 | 23 | 0 | 0 |
| ML-DSA inverse | uniform | 983 040 | 907 735 | 7 365 | 0 | 0 | 0 |

  With the transforms taken as independent the upper limit of the rate is 1.0e-6 for each standard and 5.1e-7 for both (95 %, one-sided), 9.1e-5 for one case at one time. The arrays are fewer: none of 1536 pairs of them gives a wrong transform in its 2560 or 5120, so the share of pairs that would is below 2.0e-3 (95 %). In 120 of the 180 cases every transform has a wrong sub-transform. If the syndromes of the sub-transforms that rule 5 rejects were uniform, four references would have made 0.071 wrong repairs in the whole run for ML-KEM and 1.8e-12 for ML-DSA, so none was to be expected.
- **s_0 alone is not enough for either standard** (`summary.csv`, `stages.csv`): with it 109 369 transforms of ML-KEM (3.7 %) and 29 333 of ML-DSA (1.0 %) would have come out wrong, in one case 4708 of 32 768 (ML-KEM with CBD(2), `hermes1`, per line, after 30 days). By inputs and stage, over all devices, calibrations and times, it misses 0.11 % to 0.63 % of the wrong sub-transforms of ML-KEM and 0.027 % to 0.098 % of those of ML-DSA. That is 3.7 to 20.9 times 1/q for the first and 2244 to 8195 times for the second: row by row the share falls 3.9 to 6.4 times while the modulus grows 2517 times; most of what it misses has two wrong coefficients with opposite values of the alphabet (independent check: 1526 of 2009 in the instances built again).

| transform | inputs | stage | sub-transforms | wrong | missed by s_0 | share | times q | wrong repairs, three references | expected |
|---|---|---|---|---|---|---|---|---|---|
| ML-KEM | CBD(2) | 1 (16 points) | 15 728 640 | 7 518 548 | 47 227 | 0.628 % | 20.9 (19.1 to 22.8) | 6 | 6.8 |
| ML-KEM | CBD(2) | 2 (8 points) | 31 457 280 | 9 567 505 | 10 673 | 0.112 % | 3.7 (2.8 to 4.8) | 4 | 4.0 |
| ML-KEM | uniform | 1 (16 points) | 15 728 640 | 11 356 733 | 18 868 | 0.166 % | 5.5 (5.0 to 6.0) | 13 | 14.2 |
| ML-KEM | uniform | 2 (8 points) | 31 457 280 | 9 567 193 | 10 986 | 0.115 % | 3.8 (2.9 to 5.0) | 4 | 4.0 |
| ML-DSA | uniform(2) | 1 (16 points) | 15 728 640 | 10 908 698 | 10 667 | 0.098 % | 8195 (7293 to 9164) | 0 | 2.1e-06 |
| ML-DSA | uniform(2) | 2 (16 points) | 15 728 640 | 12 635 049 | 3 617 | 0.029 % | 2399 (1943 to 2936) | 0 | 2.6e-06 |
| ML-DSA | uniform | 1 (16 points) | 15 728 640 | 13 121 192 | 4 571 | 0.035 % | 2919 (2436 to 3425) | 0 | 2.7e-06 |
| ML-DSA | uniform | 2 (16 points) | 15 728 640 | 12 634 653 | 3 692 | 0.029 % | 2449 (1995 to 2964) | 0 | 2.6e-06 |
| ML-KEM inverse | uniform | 1 (16 points) | 15 728 640 | 10 956 170 | 18 564 | 0.169 % | 5.6 (5.1 to 6.2) | 17 | 13.2 |
| ML-KEM inverse | uniform | 2 (8 points) | 31 457 280 | 9 011 047 | 11 975 | 0.133 % | 4.4 (3.5 to 5.4) | 6 | 3.9 |
| ML-DSA inverse | uniform | 1 (16 points) | 15 728 640 | 12 603 230 | 4 341 | 0.034 % | 2887 (2201 to 3709) | 0 | 2.6e-06 |
| ML-DSA inverse | uniform | 2 (16 points) | 15 728 640 | 12 536 801 | 3 357 | 0.027 % | 2244 (1814 to 2715) | 0 | 2.6e-06 |

- **Three references leave 50 wrong transforms, all of ML-KEM**, 1.7e-5 of 2 949 120, each by a wrong repair and 41 of them with the population calibration. Built again from their seeds, 12 of them have three wrong coefficients, at least one with a value outside the alphabet, and 38 have 4 to 16. None of the three schemes passes a wrong sub-transform as clean. Uniform syndromes on every sub-transform that rule 5 rejects would give 46.1 wrong repairs (column `expected`), and 1.5e-5 for ML-DSA. That is an upper estimate: sub-transforms with two wrong coefficients are among those rejected, and three references never repair them wrongly. The 50 are of the size that chance among residues of 12 bits gives; whether the values of the errors add to it, as for 7681 (E29.1), the run does not decide: the stages of 8 points have 14 against 11.9, and three of the 14 come from one pair of arrays.
- **No coincidence of three or five values of the alphabet in the stages** (`patterns.csv`): in none of the eight stages do three references take errors in three coordinates with values in the alphabet for one error, and no pattern of five such values has four zero syndromes; in the stages of 16 points mod 7681 the first occurs 416 times (E27.1).
- **What the array saves** (`system.csv`): share of the transforms with a wrong sub-transform, and sub-transforms per transform that are computed again digitally with rule 7, of 48 for ML-KEM and 32 for ML-DSA; `hermes1` is left out:

| transform | inputs | device, calibration | first read | 1 h | 1 day | 30 days | 1 year |
|---|---|---|---|---|---|---|---|
| ML-KEM | CBD(2) | `hermes2`, per line | 0.008, 0 | 0.024, 0 | 0.096, 0.000153 | 0.414, 0.00629 | 0.733, 0.043 |
| ML-KEM | CBD(2) | `pcmlike`, per line | 0.000, 0 | 0.014, 0 | 0.289, 0.00208 | 0.987, 0.343 | 1.000, 3.37 |
| ML-KEM | CBD(2) | `hermes2`, population | 0.864, 0.171 | 0.943, 0.525 | 0.995, 1.2 | 1.000, 4.07 | 1.000, 8.47 |
| ML-KEM | CBD(2) | `pcmlike`, population | 0.073, 0.000183 | 0.682, 0.253 | 1.000, 3.12 | 1.000, 21.7 | 1.000, 39.6 |
| ML-KEM | uniform | `hermes2`, per line | 0.057, 0 | 0.137, 0 | 0.407, 0.000641 | 0.861, 0.103 | 0.974, 0.94 |
| ML-KEM | uniform | `pcmlike`, per line | 0.000, 0 | 0.068, 0 | 0.714, 0.0452 | 1.000, 6.32 | 1.000, 15.6 |
| ML-KEM | uniform | `hermes2`, population | 1.000, 8.67 | 1.000, 11.9 | 1.000, 15.5 | 1.000, 17.4 | 1.000, 19.1 |
| ML-KEM | uniform | `pcmlike`, population | 0.522, 0.0396 | 1.000, 5.34 | 1.000, 17.2 | 1.000, 27.6 | 1.000, 41.1 |
| ML-DSA | uniform(2) | `hermes2`, per line | 0.549, 0.00488 | 0.731, 0.0197 | 0.969, 0.179 | 1.000, 2.65 | 1.000, 11.3 |
| ML-DSA | uniform(2) | `pcmlike`, per line | 0.000, 0 | 0.289, 0.00696 | 0.998, 1.59 | 1.000, 22.8 | 1.000, 31.1 |
| ML-DSA | uniform(2) | `hermes2`, population | 1.000, 20.4 | 1.000, 22.6 | 1.000, 26.5 | 1.000, 30.2 | 1.000, 31.5 |
| ML-DSA | uniform(2) | `pcmlike`, population | 0.940, 1.49 | 1.000, 18.3 | 1.000, 29.3 | 1.000, 31.9 | 1.000, 32 |
| ML-DSA | uniform | `hermes2`, per line | 0.796, 0.019 | 0.920, 0.0848 | 0.999, 0.881 | 1.000, 9.34 | 1.000, 23.7 |
| ML-DSA | uniform | `pcmlike`, per line | 0.000, 0 | 0.439, 0.00702 | 1.000, 3.85 | 1.000, 31.8 | 1.000, 32 |
| ML-DSA | uniform | `hermes2`, population | 1.000, 31.8 | 1.000, 32 | 1.000, 32 | 1.000, 32 | 1.000, 32 |
| ML-DSA | uniform | `pcmlike`, population | 0.994, 4.82 | 1.000, 31.2 | 1.000, 32 | 1.000, 32 | 1.000, 32 |
| ML-KEM inverse | uniform | `hermes2`, per line | 0.119, 0 | 0.211, 0.000427 | 0.461, 0.00348 | 0.831, 0.0527 | 0.970, 0.41 |
| ML-KEM inverse | uniform | `pcmlike`, per line | 0.000, 0 | 0.063, 0 | 0.569, 0.0206 | 0.999, 3.67 | 1.000, 13.6 |
| ML-KEM inverse | uniform | `hermes2`, population | 0.997, 4.83 | 1.000, 7.89 | 1.000, 13 | 1.000, 16.5 | 1.000, 18.7 |
| ML-KEM inverse | uniform | `pcmlike`, population | 0.392, 0.03 | 0.991, 4.15 | 1.000, 16.4 | 1.000, 25.5 | 1.000, 40.5 |
| ML-DSA inverse | uniform | `hermes2`, per line | 0.583, 0.0105 | 0.793, 0.0573 | 0.977, 0.441 | 1.000, 5.18 | 1.000, 19.2 |
| ML-DSA inverse | uniform | `pcmlike`, per line | 0.005, 0 | 0.364, 0.00464 | 1.000, 2.26 | 1.000, 31.5 | 1.000, 32 |
| ML-DSA inverse | uniform | `hermes2`, population | 1.000, 31.6 | 1.000, 32 | 1.000, 32 | 1.000, 32 | 1.000, 32 |
| ML-DSA inverse | uniform | `pcmlike`, population | 0.980, 1.74 | 1.000, 31.2 | 1.000, 32 | 1.000, 32 | 1.000, 32 |

  All entries are means over 64 instances, which differ widely. With every line calibrated by itself `hermes2` computes less than one sub-transform of 48 again up to one year for ML-KEM, forward and inverse (0.94 at most, 4.4 in the worst instance), and less than one of 32 up to one day for ML-DSA; `pcmlike` the same up to one day for ML-KEM and up to one hour for ML-DSA. ML-DSA has 23 slices and 23 digits, 3.7 times as many conversions as the 12 and 12 of ML-KEM, and forward with uniform inputs 7.8 to 46 times as many events where ML-KEM has any. With the population calibration `hermes2` and `pcmlike` compute less than one of 48 again only for ML-KEM, with small inputs up to one hour, and `pcmlike` also with uniform inputs at the first read; for ML-DSA 20 to 32 of 32 with `hermes2`, and 18 or more with `pcmlike` from one hour on. `hermes1` computes 1.9 to 47 of 48 and 29.6 to 32 of 32 again.
- **The small inputs of ML-KEM help the first stage**: 0.14 of its input bits are ones with CBD(2) and 0.47 with uniform inputs, which gives it 3.3 to 23 times fewer events. An inverse transform has no small inputs; its two cyclic stages have 0.53 to 0.92 times the events of the forward transform with uniform inputs where that has any, except for ML-KEM with `hermes2` per line up to one day, 1.4 to 2.3 times.
- As in E29 the per-line calibration is an exact readout at the time of the read that knows the read noise of the cells; E31.2 has the calibration that does not.
- **R3** and **R4** (`experiments/E29.2/independent/e29_2_check.py`; `independent_check.txt`): PASS on every item.
