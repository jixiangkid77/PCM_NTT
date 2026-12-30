# E29.3 protocol: the transforms in stages with a read noise that is new at every conversion

Plan: `experiments/E29.3/E29_3_config.py`; code: `experiments/E29.3/E29_3_new_noise_in_stages.py`; independent check: `experiments/E29.3/independent/e29_3_check.py`.

## Why
- In E29 and E29.2 the read noise of a cell is one draw that every conversion sees again, and the calibration of every line knows that draw. E31.2 shows for single products that a line calibration loses most of its accuracy when the noise of the later reads is another one, and E25.3 that the misses at two events change. How often a whole transform needs a sub-transform computed again digitally was therefore known for the most favourable case only. Here the noise is new at every conversion, the other limit.

## Definitions
- **Systems**: the cyclic transform of 256 points mod 7681 in two stages of 16 or four of 4 points (E29); the forward transforms of ML-KEM (two times 128 points mod 3329, stages of 16 and 8) and ML-DSA (256 points mod 8 380 417, two stages of 16) of E29.2; and the same two transforms in smaller arrays, ML-KEM in stages of 4, 4 and 8 and ML-DSA in four stages of 4 points. In these the first stage holds the negacyclic matrix of its points and the later ones are cyclic, with digital products between the stages. One array for each stage and instance, 1-bit cells and 1-bit digits.
- **Cells**: the three device fits of E25, at the first read and 1 h, 1 day, 30 days and 1 year after it. The first four systems have the cells, programming errors and drift exponents of E29 and E29.2 (same seeds), so that their results with the noise kept can be set beside these.
- **Noise**: the residual of a conversion is D b plus a normal draw with the variance V b, b the input bits, D the deviations of the cells without noise and V the variances of their noise at this time, both in levels. As in E25.3 a negative conductance is not cut off.
- **Calibrations**, all at the time of the read: `population`, offset and gain from the mean of many cells of both levels; `per line, no noise`, offset and gain of every line fitted to its own cells without noise, what the mean of many reads gives; `per line, one read`, the same fit to one read whose noise does not come back.
- **Inputs**: uniform residues, CBD(2) for ML-KEM and uniform on -2 to 2 for ML-DSA, 128 transforms (polynomials) for each of 64 instances, time and law. Every stage works on right outputs of the one before, which a check delivers unless it has failed; then the transform is counted as wrong.
- **Checks** of every sub-transform: three references with one error to repair, four with rule 7 (E27.2). A rejected sub-transform is computed again digitally. `right_without_recomputing`: share of the transforms in which no sub-transform is rejected or wrong, so that the arrays and the repairs deliver it alone.
- **Tables**: `system.csv` by system, inputs, device, calibration and time, with the events, repairs and sub-transforms computed again of E29 (four references, rule 5) and E29.2 (rule 7) for the noise kept; their per-line calibration knows the noise and stands beside both of this experiment. `summary.csv` by system and calibration.
- **Seeds**: cells as in E29 (`[2900, d, c, r, k, s]`) and E29.2 (`[2920, t, d, c, k, s]`), for the two systems of smaller arrays `[2932, i, d, c, k, s]`, with c = 0 for the population and 1 for both calibrations per line, which share their cells; inputs `[2931, i, d, h, k, l, j]`, noise `[2930, i, d, h, k, l, j]` with system i, device d, calibration h of three, instance k, law l and time j. The noise is drawn for every stage and input digit as one array of single-precision normals, lines (slice by slice) by sub-transforms; the products stand before a stage in the systems of E29 and E29.2 and after it in the two of smaller arrays; in the first four systems the sub-transforms of a stage stand with the first remaining input digit running fastest.

## Predictions and gates
- R0: with the one draw of E25 put back the cells are those of E29 and E29.2 (population, last instance), and the stages give the transform for 64 random inputs.
- G1: no wrong sub-transform passes as clean, with three or four references.
- G2: no wrong transform with four references and rule 7.
- Expected: more events than with the noise kept wherever a line is calibrated, so that systems with 16 rows have most of their sub-transforms computed again; few in arrays of 4 rows. The check itself does not depend on the noise.

## Known before the run
- A short run with 2 instances and 32 transforms each passed R0, G1 and G2 and showed the expectation above: stages of 16 with a sub-transform computed again in nearly every transform, stages of 4 in few of them for `hermes2` and `pcmlike`. After it nothing was changed in the plan.

## Checks
- R3: the independent check builds the transforms, the arrays and the checks from the definitions, with noise of its own, and recomputes every table from the records. R4: every number in the Record traces to a table, the records or the log.

## Record
- Run `20261230_2314` (30 December, 23:14, to 31 December, 05:36 JST): tables in `results/E29.3/20261230_2314/`, records `records/instances.npz` (not in the history; they are attached to the releases of this repository), log `logs/E29.3/E29.3_20261230_2314.log`. R0, G1 and G2 PASS.
- **R3** and **R4** (`experiments/E29.3/independent/e29_3_check.py`; `independent_check.txt`): PASS on every item.
- **Four references deliver no wrong transform with this noise either** (`summary.csv`, all inputs, devices, calibrations and times together): of 3 686 400 transforms with 128 082 718 wrong sub-transforms four references with rule 7 deliver none wrong (one-sided 95 % limit 8.1e-7 over all cases together, 4.1e-6 to 8.1e-6 for one system; a count, not a guarantee), three references 35, all by a wrong repair, 31 of them for ML-KEM and 4 for 7681 in stages of 16, all in cases with more than 100 events for each transform. No wrong sub-transform passes as clean. s_0 alone misses 0.15 % of the wrong sub-transforms and delivers 174 050 transforms wrong, 4.7 %.

| system | transforms | wrong sub-transforms | missed by s_0 | wrong transforms with s_0 alone | with three references | with four, rule 7 |
|---|---|---|---|---|---|---|
| 7681, stages of 16 | 368 640 | 10 286 577 | 15 228 | 14 269 | 4 | 0 |
| 7681, stages of 4 | 368 640 | 12 361 869 | 22 647 | 18 004 | 0 | 0 |
| ML-KEM, stages of 16 and 8 | 737 280 | 19 075 421 | 53 112 | 49 785 | 16 | 0 |
| ML-DSA, stages of 16 | 737 280 | 21 753 889 | 8 168 | 7 973 | 0 | 0 |
| ML-KEM, stages of 4, 4 and 8 | 737 280 | 20 175 209 | 54 926 | 48 882 | 15 | 0 |
| ML-DSA, stages of 4 | 737 280 | 44 429 753 | 39 465 | 35 137 | 0 | 0 |

- **With new noise, stages of 16 rows deliver most transforms without the digital unit only in the first hour or with small inputs**: at the first read for `pcmlike`, but not for ML-DSA with the population calibration, and for `hermes2` with lines calibrated without noise mod 7681 and for ML-KEM, there with CBD(2) inputs with every calibration; after a day only for ML-KEM with CBD(2) inputs, for both devices with lines calibrated without noise and for `pcmlike` also with one read. `hermes1` has at least a quarter of its sub-transforms computed again in every case, and more than 99.9 % of them mod 7681 and for ML-DSA. Sub-transforms of one transform that are computed again with four references and rule 7, at the first read / after 1 day / after 1 year (`system.csv`, uniform inputs; the last column of the systems mod 7681 is E29, with rule 5):

| system (sub-transforms of a transform) | device | population | per line, no noise | per line, one read | per line with the noise kept (E29, E29.2) |
|---|---|---|---|---|---|
| 7681, stages of 16 (32) | hermes1 | 32.0 / 32.0 / 32.0 | 32.0 / 32.0 / 32.0 | 32.0 / 32.0 / 32.0 | 27.9 / 31.8 / 32.0 |
| 7681, stages of 16 (32) | hermes2 | 21.8 / 31.6 / 32.0 | 0.68 / 10.7 / 31.2 | 24.6 / 31.8 / 32.0 | <0.01 / 0.02 / 1.98 |
| 7681, stages of 16 (32) | pcmlike | 0.05 / 32.0 / 32.0 | 0 / 2.68 / 32.0 | 0.01 / 20.8 / 32.0 | 0 / 0.12 / 30.8 |
| 7681, stages of 4 (256) | hermes1 | 7.40 / 23.5 / 77.2 | 0 / 0.01 / 0.12 | 1.31 / 9.64 / 35.6 | 0 / 0 / 0 |
| 7681, stages of 4 (256) | hermes2 | 0 / <0.01 / 0.06 | 0 / 0 / 0 | 0 / 0.01 / 0.13 | 0 / 0 / 0 |
| 7681, stages of 4 (256) | pcmlike | 0 / <0.01 / 6.02 | 0 / 0 / 0 | 0 / 0 / <0.01 | 0 / 0 / 0 |
| ML-KEM, stages of 16 and 8 (48) | hermes1 | 40.1 / 46.1 / 47.9 | 17.2 / 22.9 / 36.8 | 34.0 / 45.0 / 47.8 | 13.9 / 16.0 / 17.2 |
| ML-KEM, stages of 16 and 8 (48) | hermes2 | 9.80 / 15.7 / 20.4 | 0.23 / 4.58 / 15.4 | 11.0 / 16.0 / 18.8 | 0 / <0.01 / 0.94 |
| ML-KEM, stages of 16 and 8 (48) | pcmlike | 0.01 / 16.9 / 43.1 | 0 / 1.11 / 16.1 | <0.01 / 9.12 / 16.7 | 0 / 0.05 / 15.6 |
| ML-DSA, stages of 16 (32) | hermes1 | 32.0 / 32.0 / 32.0 | 32.0 / 32.0 / 32.0 | 32.0 / 32.0 / 32.0 | 32.0 / 32.0 / 32.0 |
| ML-DSA, stages of 16 (32) | hermes2 | 32.0 / 32.0 / 32.0 | 18.3 / 31.8 / 32.0 | 32.0 / 32.0 / 32.0 | 0.02 / 0.88 / 23.7 |
| ML-DSA, stages of 16 (32) | pcmlike | 3.68 / 32.0 / 32.0 | <0.01 / 27.7 / 32.0 | 0.82 / 32.0 / 32.0 | 0 / 3.85 / 32.0 |
| ML-KEM, stages of 4, 4 and 8 (160) | hermes1 | 29.2 / 42.1 / 67.0 | 1.30 / 7.13 / 20.9 | 17.1 / 32.5 / 48.1 | – |
| ML-KEM, stages of 4, 4 and 8 (160) | hermes2 | 0.01 / 0.11 / 4.98 | 0 / <0.01 / 0.01 | 0.01 / 0.31 / 3.08 | – |
| ML-KEM, stages of 4, 4 and 8 (160) | pcmlike | 0 / 0.81 / 33.6 | 0 / 0 / 0.08 | 0 / <0.01 / 0.62 | – |
| ML-DSA, stages of 4 (256) | hermes1 | 67.4 / 137.6 / 219.3 | 0.13 / 1.38 / 11.1 | 24.1 / 98.9 / 184.4 | – |
| ML-DSA, stages of 4 (256) | hermes2 | <0.01 / 0.03 / 2.51 | 0 / 0 / 0 | <0.01 / 0.07 / 1.64 | – |
| ML-DSA, stages of 4 (256) | pcmlike | 0 / 0.07 / 68.7 | 0 / 0 / <0.01 | 0 / 0 / 0.01 | – |

  For `hermes2` with calibrated lines 10.7 of 32 sub-transforms are computed again after one day and 31 after a year in the transform mod 7681, where the noise kept gave 0.02 and 2.0. A calibration from one read is worse than that of the population for `hermes2` at 16 rows up to a day (10 % to 32 % more events), likely because it adds the noise of that read to every later one; after a year it gives 13 % to 20 % fewer. So the results of E29 and E29.2 with calibrated lines hold only for a noise that the calibration knows; with the population calibration the number of events with the new noise is -30 % to +4 % off that with the noise kept (systems with stages of 16; -36 % to +57 % in stages of 4 mod 7681 where the noise kept gave events).
- **Stages of 4 rows, and of 4, 4 and 8, keep working for two of the three devices up to a day with every calibration, and up to a year with lines calibrated without noise.** Share of the transforms that the arrays and the repairs deliver without a sub-transform computed again (`right_without_recomputing`, rule 7, uniform inputs, the same three times):

| system | device | population | per line, no noise | per line, one read |
|---|---|---|---|---|
| 7681, stages of 16 | hermes1 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| 7681, stages of 16 | hermes2 | 0 / 0 / 0 | 0.507 / 0 / 0 | 0 / 0 / 0 |
| 7681, stages of 16 | pcmlike | 0.949 / 0 / 0 | 1 / 0.097 / 0 | 0.989 / 0 / 0 |
| 7681, stages of 4 | hermes1 | 0.101 / 0.002 / 0 | 1 / 0.993 / 0.890 | 0.647 / 0.107 / 0.001 |
| 7681, stages of 4 | hermes2 | 1 / 1.000 / 0.951 | 1 / 1 / 1 | 1 / 0.995 / 0.943 |
| 7681, stages of 4 | pcmlike | 1 / 0.998 / 0.371 | 1 / 1 / 1 | 1 / 1 / 0.998 |
| ML-KEM, stages of 16 and 8 | hermes1 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| ML-KEM, stages of 16 and 8 | hermes2 | 0 / 0 / 0 | 0.793 / 0.007 / 0 | 0 / 0 / 0 |
| ML-KEM, stages of 16 and 8 | pcmlike | 0.986 / 0 / 0 | 1 / 0.352 / 0 | 0.996 / 0 / 0 |
| ML-DSA, stages of 16 | hermes1 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| ML-DSA, stages of 16 | hermes2 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| ML-DSA, stages of 16 | pcmlike | 0.078 / 0 / 0 | 1.000 / 0 / 0 | 0.506 / 0 / 0 |
| ML-KEM, stages of 4, 4 and 8 | hermes1 | 0 / 0 / 0 | 0.375 / 0.009 / 0 | 0 / 0 / 0 |
| ML-KEM, stages of 4, 4 and 8 | hermes2 | 0.995 / 0.905 / 0.076 | 1 / 1.000 / 0.991 | 0.989 / 0.789 / 0.176 |
| ML-KEM, stages of 4, 4 and 8 | pcmlike | 1 / 0.709 / 0 | 1 / 1 / 0.940 | 1 / 0.999 / 0.698 |
| ML-DSA, stages of 4 | hermes1 | 0 / 0 / 0 | 0.922 / 0.533 / 0.007 | 0.004 / 0 / 0 |
| ML-DSA, stages of 4 | hermes2 | 1.000 / 0.976 / 0.437 | 1 / 1 / 1 | 1.000 / 0.944 / 0.496 |
| ML-DSA, stages of 4 | pcmlike | 1 / 0.954 / 0 | 1 / 1 / 1.000 | 1 / 1 / 0.988 |

  With lines calibrated without noise `hermes2` and `pcmlike` deliver at least 0.939 of the transforms of the three systems of small arrays alone at every time up to a year and with both input laws; with the population calibration at least 0.984 in the first hour and 0.708 after a day, after 30 days 0.43 for `hermes2` and 0.02 for `pcmlike` at the lowest, after a year 0.08 and none; with a calibration from one read 0.18 and 0.70 after a year. Counted by sub-transforms `hermes2` has at most 5 of 160 computed again in any case, `pcmlike` with the population calibration 34 of 160 and 69 of 256 after a year. `hermes1` needs sub-transforms computed again in every system: with calibrated lines 0.12 of 256 after a year mod 7681, 11 of 256 for ML-DSA and 21 of 160 for ML-KEM, whose last stage has 8 rows.
- **Small inputs help where the events are few and most of them in the first stage**: for ML-KEM in stages of 16 and 8 with calibrated lines (without noise) 0.06 instead of 4.58 sub-transforms are computed again for `hermes2` after a day with CBD(2) inputs, and 0.945 of the transforms need none (0.974 for `pcmlike`). In stages of 4, 4 and 8 they change little (7.08 against 7.13 for `hermes1` after a day with lines calibrated without noise). Only the first stage has small inputs, the later ones have residues of any size.
- **What this says**: the staged transform with 16 rows (E29, E29.2) shows that such a system can work for a noise that the calibration knows. With noise that is new at every conversion it still delivers most transforms alone at the first read for `pcmlike` with calibrated lines, and for `hermes2` with lines calibrated without noise mod 7681 and for ML-KEM, and longer for small inputs; later, arrays of 4 rows are needed, which mod 7681 take 8.5 times the energy of the digital transform (E10.1, E26.6), or, after a year, nearly all sub-transforms of uniform residues on 16 rows are computed again digitally. Real devices lie between the two limits; the three fits do not say where.
- **Limits**: the device fits are published statistical models, not measurements of these arrays. One-bit cells and digits; every stage works on right outputs of the one before; the products between the stages are digital and not checked. The noise has no correlation in time or between cells, and a negative conductance is not cut off.
