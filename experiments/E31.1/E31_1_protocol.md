# E31.1 protocol: errors with sizes from the literature, on every fitted device

Plan: `experiments/E31.1/E31_1_config.py`; code: `experiments/E31.1/E31_1_measured_errors.py`; independent check: `experiments/E31.1/independent/e31_1_check.py`.

## Why
- E31 puts other errors of an array on top of one device at one time, for the array of 16 rows, and on the drift model of E1 for the array of 256 rows. Its line resistance and its change of temperature are numbers that grow until the array fails. This experiment asks what the sizes that other papers take do, and whether the results hold on the other fitted devices and at other times.
- E31 counted that rule 5 (four references, two errors with values in A) takes some lines that are dead in one slice for two equal errors half a turn apart. Rule 7 (`src/pcm_ntt/half_turn.py`, E27.2) is rule 5 with these pairs rejected. Every case is decided with both.

## Definitions
- **Arrays**: 16 rows of 1-bit cells (one sub-transform of 16 points of E29) on `hermes1`, `hermes2` and `pcmlike` of E25 at the first read, one day and one year after programming, 256 instances, 2048 uniform inputs; 32 and 64 rows of 1-bit cells on the same devices at the first read and after one day, 128 instances, 1024 inputs; 256 rows of 2-bit cells with the drift model of E1 at 160 t0, 128 instances, 1024 inputs. All transforms are the stages `stage_matrix(rows, q, omega, 256)` mod 7681. Besides, 16 to 256 rows of 1-bit and 2-bit cells without any deviation (`ideal`), one instance, 1024 inputs: what the wire does alone. Every slice is an array of its own, rows x rows cells with their own lines and converters.
- **Cases**: every case on 16 rows; no added error and the three line resistances on 32 and 64 rows; no added error, 0.35 ohm, 1 K, and 5 K with the common factor known on 256 rows; the three line resistances on the ideal cells. Sizes: 1e-4 and 1e-3 stuck cells; 1 K and 5 K warmer; 5 K and 30 K with the common factor known, 5 K with the common factor at 0.2 K and at 0.5 K less; 0.05 and 0.1 levels of offset and of noise, as in E31.
- **Cells**: `conductance` of E25 with `default_rng([3110, 0, rows, device, k])`, slice by slice, the same cells at every time; device counted in the order above, 0 for the drift model and the ideal cells. The drift model: `TraceModel.instance(31100 + k)`, levels as in E31. Inputs `default_rng([3111, rows, device, k, time]).integers(0, q, (rows, products))`, the time counted from 0, the same in every case of a time.
- **Errors**, for each instance the same draws in every case, at every time and on every device (`default_rng([3110, 1, rows, k])`; for each slice, least significant first: uniform numbers u and normal numbers z for every cell, normal numbers y for every line):
  - *stuck cells*, share p: cells with u < p/2 have the mean conductance of the lowest level, with u > 1 - p/2 that of the highest level at the time of the read;
  - *line resistance*, R ohm from cell to cell in the input lines and in the output lines, 0.35 ohm as Rasch et al., Nat. Commun. 2023, assume, and 10 and 100 times that. The network of E31 (`line_response`) with the conductances that the cells have at the time of the read, those of the lowest level included, and r = R g_max; g_max of the device is 10.35, 20.7 and 25 uS. The drift model and the ideal cells have none: cells of 5 uS, as Rasch et al. assume, and of 25 uS;
  - then the **calibration** of every line, `two-point, per line` of E25, from its cells without the stuck ones (R0: without an added error the deviations are those of E25);
  - *temperature*, a rise by dT from 25 degrees C after the calibration: every conductance grows by exp(E_a/k_B (1/T_0 - 1/T)) with E_a = 0.2 eV + 0.015 eV z from cell to cell, as Giannopoulos et al., IEDM 2018, take for the simulated crossbar of conventional cells, and with a line resistance the network is solved again with the warmer conductances. `common factor known`: the converter divides by the factor of E_a = 0.2 eV at the true temperature, which needs the temperature and the mean activation energy of the cells. `common factor at 0.2 K less`, `at 0.5 K less`: it divides by the factor of a temperature that much too low;
  - *converter offset* and *noise of every read* as in E31, in levels; noise `default_rng([3112, rows, device, k, time, case])`, `case` the place of the case among those of its array in `errors.csv`, counted from 0;
  - *dead output line* (slice t of output i reads 0) and *dead input line of one slice* (input j counts as 0 in slice s), `default_rng([3110, 2, rows, k])`: j, s, i, t in this order; *all together*: 0.35 ohm, 1e-5 stuck cells, 5 K with the common factor known, offset and noise of 0.05 levels.
- **Counts of a case** (`errors.csv`): events as in E31, with the range of the converter (codes up to 2^b - 1, b the number of bits of rows times the highest level of a cell: 31, 63 and 127 with 16, 32 and 64 rows of 1-bit cells, 1023 with 256 rows of 2-bit cells); `largest_loss_of_a_cell` before the calibration; wrong products; the outcomes of three references (rule `all`), of rule 5 and of rule 7; share of the products delivered right (bootstrap over the instances; with the one instance of the ideal cells the interval is the value itself); `wrong_repairs_uniform`: products with three or more wrong coefficients times the share of uniform syndromes that the rule takes for a repair, as in E31 (for rule 7 the same number as for rule 5, which it is below by less than 0.2 %).
- **Against E29** (`against_E29.csv`): the share of wrong products and the events of 16 rows without an added error beside those of the sub-transforms of E29 (its `system.csv`, four figures), which come from other cells and inputs.

## Predictions and gates
- R0: above.
- G1: no wrong product is returned as clean, by any of the three decisions.
- G2: rule 7 makes no wrong repair.
- G3: no right product is rejected or changed.
- Expected: a wire of 0.35 ohm changes nothing in 16 rows, on any device and at any time, and is too much for 256 rows of 2-bit cells; a common change of temperature by 1 K after the calibration is too much for 16 rows from one day on if it is not taken out: it is a gain error of 2.6 %, up to 0.42 of a level on top of the deviations of the cells; with the common factor known 5 K do little.

## Known before the run
- A first run, `20261227_1333`, with the same plan but for the cases `common factor at 0.2 K less` and `at 0.5 K less`, with 18 seed lists that each started two generators (among them the cells of `hermes2`, instance 1, and the errors added to that instance), and with the network not solved again for the warmer cells: R0 and G1 to G3 PASS. The expectations above are worded with its results known. It is not kept.
- A trial of this version with 4 instances of each array: R0 and G1 to G3 PASS.

## Record
- Run `20261227_1550` (15:50 to 18:00 JST): tables in `results/E31.1/20261227_1550/`, records `records/instances.npz` (not in the history; they are attached to the releases of this repository), log `logs/E31.1/E31.1_20261227_1550.log`. R0 and G1 to G3 PASS.
- **R3** and **R4** (`experiments/E31.1/independent/e31_1_check.py`; `independent_check.txt`): PASS on every item.
- **16 rows, 1-bit cells** (524 288 products of 256 instances in every case; share of wrong products without a check / share delivered right with four references, rule 7). `hermes1` is shown at the first read; later it delivers at most 0.0057 right in any case (`errors.csv`). The shares in the tables are rounded, also where they read none or all of the products:

| errors on top | hermes1, first read | hermes2, first read | hermes2, one day | hermes2, one year | pcmlike, first read | pcmlike, one day | pcmlike, one year |
|---|---|---|---|---|---|---|---|
| none | 0.9909 / 0.1185 | 0.0168 / 1.0000 | 0.0920 / 0.9993 | 0.5322 / 0.9316 | 1.30e-4 / 1.0000 | 0.2000 / 0.9960 | 0.9990 / 0.0247 |
| line resistance 0.35 ohm | 0.9908 / 0.1186 | 0.0169 / 1.0000 | 0.0921 / 0.9993 | 0.5321 / 0.9316 | 1.32e-4 / 1.0000 | 0.2000 / 0.9960 | 0.9990 / 0.0248 |
| line resistance 3.5 ohm | 0.9907 / 0.1198 | 0.0174 / 1.0000 | 0.0925 / 0.9993 | 0.5304 / 0.9326 | 1.43e-4 / 1.0000 | 0.2001 / 0.9960 | 0.9990 / 0.0253 |
| line resistance 35 ohm | 0.9901 / 0.1242 | 0.0332 / 1.0000 | 0.1223 / 0.9990 | 0.5567 / 0.9228 | 0.0016 / 1.0000 | 0.2253 / 0.9950 | 0.9988 / 0.0271 |
| stuck cells 0.0001 | 0.9924 / 0.1032 | 0.1702 / 0.9787 | 0.2340 / 0.9689 | 0.6077 / 0.8515 | 0.1564 / 0.9805 | 0.3307 / 0.9560 | 0.9992 / 0.0210 |
| stuck cells 0.001 | 0.9986 / 0.0228 | 0.8352 / 0.4708 | 0.8510 / 0.4505 | 0.9267 / 0.3038 | 0.8320 / 0.4767 | 0.8642 / 0.4194 | 0.9999 / 0.0039 |
| 5 K warmer, common factor known | 0.9929 / 0.1015 | 0.0213 / 1.0000 | 0.1103 / 0.9992 | 0.5690 / 0.9156 | 4.50e-4 / 1.0000 | 0.2306 / 0.9940 | 0.9993 / 0.0187 |
| 5 K warmer, common factor at 0.2 K less | 0.9960 / 0.0686 | 0.0335 / 1.0000 | 0.1487 / 0.9983 | 0.6362 / 0.8809 | 9.06e-4 / 1.0000 | 0.2826 / 0.9897 | 0.9996 / 0.0114 |
| 5 K warmer, common factor at 0.5 K less | 0.9997 / 0.0112 | 0.1217 / 0.9993 | 0.3315 / 0.9861 | 0.8400 / 0.6659 | 0.0059 / 1.0000 | 0.5064 / 0.9458 | 1.0000 / 0.0011 |
| 30 K warmer, common factor known | 1.0000 / 0.0000 | 0.8346 / 0.6520 | 0.9496 / 0.3578 | 0.9990 / 0.0265 | 0.4647 / 0.9499 | 0.9822 / 0.1896 | 1.0000 / 0.0000 |
| 1 K warmer | 1.0000 / 0.0000 | 0.6066 / 0.9179 | 0.8663 / 0.6317 | 0.9975 / 0.0514 | 0.1230 / 0.9996 | 0.9491 / 0.3863 | 1.0000 / 0.0000 |
| 5 K warmer | 1.0000 / 0.0000 | 1.0000 / 0.0000 | 1.0000 / 0.0000 | 1.0000 / 0.0000 | 1.0000 / 0.0000 | 1.0000 / 0.0000 | 1.0000 / 0.0000 |
| converter offset 0.05 | 0.9985 / 0.0315 | 0.0518 / 0.9999 | 0.1992 / 0.9964 | 0.7332 / 0.8058 | 9.54e-4 / 1.0000 | 0.3590 / 0.9805 | 0.9999 / 0.0034 |
| converter offset 0.1 | 1.0000 / 0.0001 | 0.4784 / 0.9341 | 0.7732 / 0.7276 | 0.9899 / 0.1266 | 0.0892 / 0.9986 | 0.8905 / 0.5081 | 1.0000 / 0.0000 |
| noise of every read 0.05 | 0.9989 / 0.0287 | 0.0524 / 0.9999 | 0.2028 / 0.9966 | 0.7447 / 0.8056 | 9.00e-4 / 1.0000 | 0.3673 / 0.9821 | 0.9999 / 0.0032 |
| noise of every read 0.1 | 1.0000 / 0.0000 | 0.5937 / 0.9336 | 0.8542 / 0.6850 | 0.9964 / 0.0762 | 0.1289 / 0.9996 | 0.9442 / 0.4356 | 1.0000 / 0.0000 |
| dead output line | 0.9987 / 0.0236 | 0.9036 / 0.9850 | 0.9093 / 0.9191 | 0.9539 / 0.5352 | 0.9022 / 0.9999 | 0.9237 / 0.8338 | 0.9999 / 0.0039 |
| dead input line of one slice | 0.9993 / 0.0109 | 0.9042 / 0.0978 | 0.9102 / 0.0977 | 0.9552 / 0.0898 | 0.9022 / 0.0978 | 0.9170 / 0.0977 | 0.9999 / 0.0017 |
| all together | 0.9999 / 0.0035 | 0.1757 / 0.9967 | 0.4329 / 0.9687 | 0.9125 / 0.5143 | 0.0239 / 0.9997 | 0.6324 / 0.8887 | 1.0000 / 0.0001 |

- **The wire in 16 rows**: 0.35 ohm from cell to cell changes the share delivered right by at most 0.00010, on any device and at any time; a cell loses at most 0.19 % of its current. With 3.5 ohm the largest change is 0.0012, with 35 ohm, where a cell loses up to 17 %, 0.0087; the calibration of every line stands behind the wire and takes back what the cells of a line lose in common.
- **The wire alone**, with cells that do not deviate (share of wrong products behind the calibration of every line; in brackets the largest loss of a cell before it; ohm from cell to cell, conductance of a cell at the highest level):

| array | 0.35 ohm, 5 uS | 3.5 ohm, 5 uS | 35 ohm, 5 uS | 0.35 ohm, 25 uS | 3.5 ohm, 25 uS | 35 ohm, 25 uS |
|---|---|---|---|---|---|---|
| 16 rows, 1-bit cells | 0.0000 (0.0004) | 0.0000 (0.0037) | 0.0000 (0.0358) | 0.0000 (0.0018) | 0.0000 (0.0182) | 0.0000 (0.1601) |
| 32 rows, 1-bit cells | 0.0000 (0.0014) | 0.0000 (0.0139) | 0.0000 (0.1259) | 0.0000 (0.0070) | 0.0000 (0.0664) | 0.8838 (0.4403) |
| 64 rows, 1-bit cells | 0.0000 (0.0056) | 0.0000 (0.0534) | 0.9727 (0.3798) | 0.0000 (0.0273) | 0.1680 (0.2269) | 1.0000 (0.7877) |
| 128 rows, 1-bit cells | 0.0000 (0.0221) | 0.3623 (0.1899) | 1.0000 (0.7444) | 0.0000 (0.1030) | 1.0000 (0.5706) | 1.0000 (0.9547) |
| 256 rows, 1-bit cells | 0.0068 (0.0827) | 1.0000 (0.5058) | 1.0000 (0.9327) | 1.0000 (0.3243) | 1.0000 (0.8622) | 1.0000 (0.9987) |
| 16 rows, 2-bit cells | 0.0000 (0.0003) | 0.0000 (0.0030) | 0.0000 (0.0294) | 0.0000 (0.0015) | 0.0000 (0.0149) | 0.0000 (0.1340) |
| 32 rows, 2-bit cells | 0.0000 (0.0011) | 0.0000 (0.0113) | 0.0000 (0.1045) | 0.0000 (0.0057) | 0.0000 (0.0546) | 1.0000 (0.3878) |
| 64 rows, 2-bit cells | 0.0000 (0.0044) | 0.0000 (0.0424) | 1.0000 (0.3020) | 0.0000 (0.0217) | 0.9619 (0.1798) | 1.0000 (0.7309) |
| 128 rows, 2-bit cells | 0.0000 (0.0172) | 1.0000 (0.1518) | 1.0000 (0.6736) | 0.0439 (0.0813) | 1.0000 (0.4878) | 1.0000 (0.9344) |
| 256 rows, 2-bit cells | 0.2207 (0.0618) | 1.0000 (0.4227) | 1.0000 (0.9176) | 1.0000 (0.2571) | 1.0000 (0.8295) | 1.0000 (0.9915) |

  With 0.35 ohm the wire alone leaves every product right, for every input, up to 128 rows with cells of 5 uS and up to 64 rows with cells of 25 uS, with 1-bit and with 2-bit cells: the deviations of one sign add up to less than half a level on every line. With 128 rows of 1-bit cells of 25 uS none of the 1024 products is wrong either (0 of 1024 bounds the share by 0.0029, one-sided 95 %), but there they add up to 1.16 levels, so an input chosen against the wire is misread. With 256 rows and cells of 5 uS the wire makes 0.0068 (1-bit) and 0.2207 (2-bit) of the products wrong, with cells of 25 uS every one. A wire of ten times that leaves every product right, for every input, up to 64 rows with cells of 5 uS and up to 32 rows with cells of 25 uS.
- **Larger arrays on the devices**: 32 and 64 rows at the first read (`hermes1`, and all three after one day, deliver at most 0.0057 right without any error on top), and 256 rows:

| array | device | time | errors on top | events per product | wrong products | delivered right, rule 7 |
|---|---|---|---|---|---|---|
| 32 rows | hermes2 | first read | none | 2.793 | 0.9309 | 0.4863 |
| 32 rows | hermes2 | first read | line resistance 0.35 ohm | 2.789 | 0.9307 | 0.4876 |
| 32 rows | hermes2 | first read | line resistance 3.5 ohm | 2.858 | 0.9345 | 0.4701 |
| 32 rows | hermes2 | first read | line resistance 35 ohm | 21.37 | 1.0000 | 0.0000 |
| 32 rows | pcmlike | first read | none | 0.0522 | 0.0503 | 1.0000 |
| 32 rows | pcmlike | first read | line resistance 0.35 ohm | 0.0524 | 0.0504 | 1.0000 |
| 32 rows | pcmlike | first read | line resistance 3.5 ohm | 0.0637 | 0.0608 | 1.0000 |
| 32 rows | pcmlike | first read | line resistance 35 ohm | 12.87 | 0.9994 | 0.0125 |
| 64 rows | hermes2 | first read | none | 145.9 | 1.0000 | 0.0000 |
| 64 rows | hermes2 | first read | line resistance 0.35 ohm | 146.1 | 1.0000 | 0.0000 |
| 64 rows | hermes2 | first read | line resistance 3.5 ohm | 184.5 | 1.0000 | 0.0000 |
| 64 rows | hermes2 | first read | line resistance 35 ohm | 3140 | 1.0000 | 0.0000 |
| 64 rows | pcmlike | first read | none | 11.97 | 1.0000 | 0.0007 |
| 64 rows | pcmlike | first read | line resistance 0.35 ohm | 12.1 | 1.0000 | 0.0007 |
| 64 rows | pcmlike | first read | line resistance 3.5 ohm | 31.93 | 1.0000 | 0.0000 |
| 64 rows | pcmlike | first read | line resistance 35 ohm | 3647 | 1.0000 | 0.0000 |
| 256 rows | drift model of E1 | 160 t0 | none | 0.14 | 0.1303 | 0.9995 |
| 256 rows | drift model of E1 | 160 t0 | line resistance 0.35 ohm, cells of 5 uS | 40.53 | 1.0000 | 0.0003 |
| 256 rows | drift model of E1 | 160 t0 | line resistance 0.35 ohm, cells of 25 uS | 7152 | 1.0000 | 0.0000 |
| 256 rows | drift model of E1 | 160 t0 | 1 K warmer | 2.318e4 | 1.0000 | 0.0000 |
| 256 rows | drift model of E1 | 160 t0 | 5 K warmer, common factor known | 500.4 | 1.0000 | 0.0000 |

  With 0.35 ohm the devices limit the arrays of 32 and 64 rows, not the wire (`pcmlike` with 32 rows at the first read is limited by neither). 3.5 ohm costs `hermes2` with 32 rows another 0.0162, and with 64 rows, where the devices alone leave next to nothing right, it more than doubles the events of `pcmlike` (from 11.97 to 31.93 per product). With 256 rows of 2-bit cells on the drift model the wire of 0.35 ohm is too much with cells of 5 and of 25 uS (r = 1.75e-6 and 8.75e-6; in E31 four references delivered 0.5677 right at r = 1e-6 and nothing at 1e-5); alone, with ideal cells of 5 uS, it leaves 0.7793 right without a check and 0.9023 with rule 7.
- **Temperature after the calibration**: with an activation energy of 0.2 eV every conductance grows by 2.6 % per kelvin at 25 degrees C. The change that all cells have in common is a gain error, and it is the larger part by far: 1 K leaves the array of 16 rows at 0.9179 and 0.6317 (`hermes2`, first read and one day), 0.9996 and 0.3863 (`pcmlike`) right, and 5 K leaves nothing on any device. With the common factor taken out, which needs the temperature and the mean activation energy and no new calibration, 5 K cost the array of 16 rows at most 0.0170 of the share; the spread of 15 meV leaves 0.96 % from cell to cell. The array of 256 rows falls from 0.9995 to 0.0000 even then. 30 K, where the spread leaves 5.3 %, are too much for 16 rows one day after programming.
- **How well the temperature must be known**: 5 K with a factor taken for 0.2 K less cost at most 0.0063 of the share where the device alone delivers at least 0.99, and 0.0507 on `hermes2` after one year; for 0.5 K less it is 0.0502 and 0.2656, and with the right factor 0.0020 and 0.0160. A temperature taken too high is not among the cases. So one day after programming an array of 16 rows needs the temperature at the time of the read to about 0.2 K, and after one year closer than that (`hermes2` loses 0.0347 more with 0.2 K less than with the right factor), or a reference column that follows it (not simulated here). The same two factors are those of the right temperature with a mean activation energy taken 3.9 % and 9.9 % too low. Four references reject or repair what a wrong factor spoils.
- **Stuck cells, offset, noise, dead lines** give the picture of E31 on all devices. 1e-4 stuck cells cost 0.0195 to 0.0801 of the share where the device alone delivers at least 0.93, 1e-3 cost 0.5233 to 0.6278. An offset or a noise of 0.05 levels costs at most 0.0154 where the device alone delivers at least 0.99 and up to 0.1259 on `hermes2` after one year; 0.1 levels cost up to 0.5603 and 0.8554. A dead output line is repaired where it is the only error. A dead input line of one slice is not repaired: at the first read of `pcmlike` the products delivered right are exactly those in which the lost input adds nothing, and all others are rejected.
- **G1, G2**: 70 748 232 of the 96 661 504 products of all cases are wrong; the cases of an array share its cells and inputs. No decision returns one of them as clean (one-sided 95 % limit 4.2e-8, products taken as independent), and four references repair none wrongly, by rule 5 or by rule 7. Uniform syndromes would give 1.1e-4 silent products with three references, 1.4e-8 with four and 0.025 wrong repairs with four, so the run is too small to see them. Three references make 28 wrong repairs of 22 products (one product in five cases, two in two cases each), where uniform syndromes would give 20.5.
- **Rule 7** rejects 4596 of the 12 751 462 products that rule 5 repairs, 0.036 %, all of them equal errors at two outputs half a turn apart. In this run every one of these was a right repair, so rule 7 only costs here. It is made for input lines that are dead in some of their slices, which rule 5 can take for such a pair for a few values of the input (E31); with 16 rows of 1-bit cells no line that is dead in one slice is taken so, and neither lines dead in several slices nor a dead line in the array of 256 rows, where E31 counted 7 such lines and slices of 1782, are among the cases. It moves no share delivered right of the arrays on the devices by more than 0.0007. The wire alone gives such pairs more often: 8 of the 1623 products that rule 5 repairs on the ideal cells, 5 of the 131 with 256 rows of 2-bit cells of 5 uS.
- **Against E29** (`against_E29.csv`; its columns of E29 come from the four figures of `system.csv`): without an added error the interval of the share of wrong products holds the share of E29 in seven of the nine cases; in the other two, `hermes1` after one day and `pcmlike` after one year, nearly every product is wrong and the two differ by about 0.001 at most. The cells and inputs are others.
- **Limits**: 0.35 ohm is the value that Rasch et al. assume for their design, 0.2 eV with 15 meV what Giannopoulos et al. take for conventional cells; neither was measured on the devices whose programming and drift the three models describe. I take the resistance in the input lines and in the output lines; the wires of the select lines and the access devices, a voltage drop in the drivers, a temperature that differs across the array, and errors that change while the array computes are not modelled. The cells are linear, one mean activation energy holds at every level, and drift and read noise do not change with the temperature. A stuck cell has the mean conductance of the lowest or the highest level. The common factor is that of the exact mean activation energy, for the temperature that the array is taken to have. Every slice is an array of its own, and every line is calibrated behind its wires.
