# E31.3 protocol: arrays of 4 rows at 0 to 85 degrees C

Plan: `experiments/E31.3/E31_3_config.py`; code: `experiments/E31.3/E31_3_temperature.py`, with the arrays, reference cells and reads of `experiments/E31.2/E31_2_reference_cells.py`; independent check: `experiments/E31.3/independent/e31_3_check.py`.

## Why
- In E31.2 the arrays of 4 rows are the only ones that deliver nearly every product one year after programming without a calibration of their lines, but they were read at 25 degrees C only. A conductance grows by about 2.6 % per kelvin at 25 degrees C, and an array has to know its scale to a few percent. Whether 4 rows work at another temperature, and how close to it the reference cells have to be, is not known from E31.1 and E31.2, which change the temperature of 16, 8 and 256 rows only.

## Definitions
- **Arrays**: 1-bit cells, 1-bit digits, 4 rows, q = 7681, the three device fits of E25, 512 arrays of each, the first 128 of them those of the second part of E31.2 with the same reference cells and inputs; 2048 uniform inputs for each case, the same for every case of one array and time. The read noise of cells and reference cells is the draw `new` of E31.2.
- **Temperature**: as in E31.1 and E31.2, a factor exp(E_a/k_B (1/T_0 - 1/T)) on every conductance, E_a = 0.2 eV with a spread of 15 meV from cell to cell; the read at 0, 25, 30, 55 and 85 degrees C (-25 to 60 K against T_0 = 25 degrees C), at the first read, after 1 day and after 1 year of E25.
- **No fit**: one offset and one gain for the whole array, taken from
  - `reference cells`: the mean currents of 64 cells of the lowest and 64 of the highest level, at the moment of the read, beside the array at its temperature, or 1, 2 or 5 K colder or warmer than the array (`reference_cells_apart_K`, array at 55 degrees C);
  - `reference cells at 25 degrees C`: the same cells at the same time, but kept at 25 degrees C whatever the array has: what a scale costs that does not follow the temperature;
  - `population`: the means of many cells and the factor of the mean activation energy, the limit of many cells.
- **Fit**: offset and gain of every line fitted to one read of its cells at 25 degrees C (the draw `kept`), at the first read or after 1 day, read at the same time or, after 1 day, one year later, with the common factor of the 64 reference cells of the highest level beside the array.
- **Checks**: three references with rule `all`, four with rule 7. Delivered right: right products and repaired ones. `arrays_below_half`: arrays that deliver less than half of their products right with rule 7. `gain_over_known_...`: the gain (or factor) over that of the mean of many cells at the temperature of the array, its mean over the arrays and the root of its mean squared distance from 1.

## Predictions and gates
- R0: the cases at 25 degrees C that the second part of E31.2 has too are equal array by array on the first 128 arrays.
- G1: four references pass no wrong product as clean and repair none wrongly, in any case. It cannot fail with 4 rows, where the four syndromes determine the error; it tests the program.
- G2: with the reference cells beside the array the share delivered right at 0 to 85 degrees C is within 0.05 of that at 25 degrees C, for every device and time. The common factor is taken out; what is left is the spread of 15 meV, 1.0 % of a conductance at 5 K, 5.5 % at 30 K and 10 % at 60 K, no longer small against the errors of programming and drift at 60 K, where the gate is most likely to fail.
- Expected: a scale that does not follow the temperature fails at 5 K already, where the conductances are 14 % higher and a sum of 4 is off by half a unit. Reference cells 1 or 2 K off (2 % or 4 % at 55 degrees C) cost little, 5 K off (11 %) much.

## Known before the run
- A short run with 4 arrays of each device: with the reference cells beside the array the wrong products of `pcmlike` after 1 day and 1 year changed with the temperature in single arrays; 5 K off and at 25 degrees C most products were wrong.

## Limits
- Those of E31.1 and E31.2: one mean activation energy at every level and time, drift and read noise that do not change with the temperature, uniform inputs, no rounding of the calibration and of the currents of the reference cells. All cells of an array have one temperature, and so have all reference cells.
- The temperature is that of the read only: the arrays age at 25 degrees C. A year at 85 degrees C, where the drift is faster and the amorphous part of a cell may crystallize, is not among the cases.
- The activation energy, 0.2 eV with a spread of 15 meV, is the value that E31.1 takes from the literature, not one measured on these three devices. With the reference cells beside the array the mean drops out, and only the product of the spread and |1/T_0 - 1/T| acts to first order: a spread of 27 meV at 55 degrees C would do what 15 meV do at 85.

## Checks
- R3: the independent check rebuilds arrays, reference cells and temperatures with its own code and recomputes the table from the records. R4: every number in the Record traces to the table, the records or the log.

## Record
- Run `20261230_1208` (12:08 to 12:20 JST): table `temperature.csv` in `results/E31.3/20261230_1208/`, log `logs/E31.3/E31.3_20261230_1208.log`. R0 and G1 PASS, **G2 FAIL**. 235 929 600 products, 84 273 106 of them wrong before the check; four references pass none as clean and repair none wrongly, as they must on 4 points, where the four syndromes determine the error; three pass none and repair 2 wrongly.
- Shares of the products delivered right with four references and rule 7; the rest is rejected and has to be computed again. The 95 % intervals over the 512 arrays are at most 0.082 wide.
- **From 0 to 55 °C arrays of 4 rows lose little on two of the three devices if their scale comes from cells beside them (at most 0.042), more on `hermes1` (0.081); at 85 °C every device loses.** No line calibrated, 64 reference cells of each level at the temperature of the array (in brackets the arrays of 512 that deliver less than half of their products), and in the last column a scale that is kept at 25 °C while the array is 5 K warmer:

| device | read | 0 °C | 25 °C | 30 °C | 55 °C | 85 °C | scale kept at 25 °C, array at 30 °C |
|---|---|---|---|---|---|---|---|
| `hermes1` | first read | 0.980 (11) | 0.989 (6) | 0.991 (5) | 0.965 (23) | 0.846 (87) | 0.284 |
| `hermes1` | 1 day | 0.943 (30) | 0.960 (25) | 0.954 (29) | 0.924 (45) | 0.778 (125) | 0.193 |
| `hermes1` | 1 year | 0.836 (96) | 0.903 (56) | 0.903 (57) | 0.823 (103) | 0.656 (192) | 0.161 |
| `hermes2` | first read | 1.000 (0) | 1.000 (0) | 1.000 (0) | 1.000 (0) | 0.989 (6) | 0.758 |
| `hermes2` | 1 day | 0.999 (1) | 1.000 (0) | 1.000 (0) | 1.000 (0) | 0.989 (6) | 0.660 |
| `hermes2` | 1 year | 0.999 (1) | 0.998 (1) | 0.998 (1) | 0.996 (2) | 0.955 (25) | 0.459 |
| `pcmlike` | first read | 1.000 (0) | 1.000 (0) | 1.000 (0) | 1.000 (0) | 0.998 (1) | 0.932 |
| `pcmlike` | 1 day | 0.998 (1) | 1.000 (0) | 1.000 (0) | 0.998 (1) | 0.972 (16) | 0.562 |
| `pcmlike` | 1 year | 0.947 (29) | 0.972 (17) | 0.967 (17) | 0.930 (37) | 0.809 (108) | 0.222 |

  Against 25 °C the change is -0.081 to +0.001 at 30 and 55 °C, -0.067 to +0.000 at 0 °C and -0.247 to -0.002 at 85 °C. What the reference cells cannot take out is the spread of the activation energy from cell to cell, 5.3 % of a conductance at 0 and at 55 °C and 9.8 % at 85 °C (the 5.5 % and 10 % of the prediction), so G2, a change below 0.05 everywhere, holds for `hermes2` only: `hermes1` is over it at 85 °C at every time and after one year also at 0 and 55 °C, `pcmlike` after one year at 85 °C. More reference cells would help little: the means of the population give at most 0.032 more (`hermes1` after one year at 55 °C).
- **A scale that does not follow the temperature costs 7 % of the products or more at 5 K** and leaves 0.16 to 0.93 of them right, and none at 0, 55 and 85 °C.
- **The reference cells may be 2 K warmer than the array, but not 2 K colder.** Array at 55 °C, reference cells colder or warmer:

| device | read | 5 K colder | 2 K | 1 K | the same | 1 K warmer | 2 K | 5 K |
|---|---|---|---|---|---|---|---|---|
| `hermes1` | first read | 0.355 | 0.867 | 0.933 | 0.965 | 0.976 | 0.962 | 0.777 |
| `hermes1` | 1 day | 0.263 | 0.790 | 0.874 | 0.924 | 0.936 | 0.920 | 0.683 |
| `hermes1` | 1 year | 0.213 | 0.670 | 0.774 | 0.823 | 0.859 | 0.831 | 0.570 |
| `hermes2` | first read | 0.773 | 0.997 | 1.000 | 1.000 | 1.000 | 1.000 | 0.978 |
| `hermes2` | 1 day | 0.701 | 0.993 | 0.997 | 1.000 | 1.000 | 1.000 | 0.954 |
| `hermes2` | 1 year | 0.536 | 0.976 | 0.989 | 0.996 | 0.995 | 0.995 | 0.902 |
| `pcmlike` | first read | 0.884 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.997 |
| `pcmlike` | 1 day | 0.631 | 0.979 | 0.994 | 0.998 | 0.998 | 0.998 | 0.937 |
| `pcmlike` | 1 year | 0.320 | 0.796 | 0.894 | 0.930 | 0.950 | 0.962 | 0.740 |

  Colder reference cells, which make the scale too small and every sum too large, do more harm than warmer ones. Two kelvin warmer cost at most 0.004 on these devices and times, one kelvin colder up to 0.050 and two up to 0.153 (`hermes1` after one year; `pcmlike` 0.134). After one year warmer reference cells deliver more than cells at the temperature of the array on `pcmlike` (0.020 at 1 K, 0.031 at 2 K) and on `hermes1` at 1 K (0.036; at 2 K the 0.008 are within chance), not on `hermes2`: the scale of the mean of the cells is not always the best one.
- **Lines fitted once at 25 °C** and the common factor from the 64 reference cells of the highest level:

| device | fitted | read | 0 °C | 25 °C | 30 °C | 55 °C | 85 °C |
|---|---|---|---|---|---|---|---|
| `hermes1` | first read | first read | 0.984 | 0.994 | 0.994 | 0.986 | 0.925 |
| `hermes1` | 1 day | 1 day | 0.974 | 0.985 | 0.987 | 0.959 | 0.827 |
| `hermes1` | 1 day | 1 year | 0.921 | 0.951 | 0.950 | 0.919 | 0.775 |
| `hermes2` | first read | first read | 1.000 | 1.000 | 1.000 | 1.000 | 0.990 |
| `hermes2` | 1 day | 1 day | 1.000 | 1.000 | 1.000 | 1.000 | 0.975 |
| `hermes2` | 1 day | 1 year | 0.999 | 1.000 | 1.000 | 0.997 | 0.966 |
| `pcmlike` | first read | first read | 1.000 | 1.000 | 1.000 | 1.000 | 0.999 |
| `pcmlike` | 1 day | 1 day | 1.000 | 1.000 | 1.000 | 1.000 | 0.994 |
| `pcmlike` | 1 day | 1 year | 0.998 | 1.000 | 1.000 | 1.000 | 0.974 |

  The fit helps `hermes1` and, after one year or at 85 °C after 1 day, `pcmlike`; on `hermes2` it changes little and costs 0.015 at 85 °C after 1 day. At 85 °C fitted lines lose too. Arrays that deliver less than half remain with the fit: 26 of 512 for `hermes1` fitted after 1 day and read after one year at 25 °C, 127 at 85 °C.
- **What this says**: the statement of E31.2 that 4 rows deliver nearly every product after one year without a calibration of their lines holds from 0 to 55 °C for `hermes2` (0.996 and more) and to 0.93 for `pcmlike`, where 17 to 37 of the 512 arrays deliver less than half, not for `hermes1` (0.82 to 0.90 after one year, 56 to 103 such arrays), and only with reference cells that are at most about 1 K colder or 2 K warmer than the array (tried at 55 °C). It is a statement about right products; what the checks of such small stages cost is in E26.6.
- **R3** and **R4** (`experiments/E31.3/independent/e31_3_check.py`; `independent_check.txt`): PASS on every item.
