# E26.6 protocol: the check of sub-transforms of 4 and 8 points

Plan: `experiments/E26.6/E26_6_config.py`; code: `experiments/E26.6/E26_6_small_stages.py`, with the flow and the windows of `experiments/E26.2/E26_2_staged_check.py`; circuits: `rtl/E26/`, `rtl/E26.2/` with the sizes of `rtl/E26.6/points4.v` and `points8.v`, and `rtl/E26.6/output_buffer.v`; testbenches: `tb/E26.1/`, `tb/E26.2/`; independent check: `experiments/E26.6/independent/e26_6_check.py`.

## Why
- In E31.2 and E31.3 only arrays of 4 rows, of the sizes tried, keep delivering a year after programming without a calibration of their lines. A transform of 256 points on them takes four stages of 64 sub-transforms, 256 checks instead of the 32 of two stages of 16 points. E26.2 built the checks for 16 points only. The references of a check do not become fewer with the size of the sub-transform, but what the sub-transform costs in digital logic does. How small a stage may be before checking it costs as much as computing it is not known.

## Circuits
- With 4 and with 8 points, w = omega^64 = 4298 and omega^32 = 1213: the check without a repair (`detector3`, `detector4`) and with the repair of one coefficient by trial (`trial3`, `trial4`), three and four references; the unit that computes a sub-transform with one butterfly (`recomputation`); the buffer of the outputs of one sub-transform (`rtl/E26.1/output_buffer.v` with the number of its groups of 16 words rounded up). The RTL is that of E26.2 in every other respect; nothing is made smaller for the special factors of 4 points, neither in the check nor in the unit that computes.
- With four references on 4 points the syndromes are the whole transform of the errors: no wrong output has all of them 0.
- Synthesis, library, corner, clock (10 ns), the two simulations of every window (every gate at once; delays of the cells) and the energy are those of E26.2, before place and route.

## Windows and decisions
- Checks: 8 sub-transforms of one kind, one every 176 cycles with 4 points (1758.4 ns, E10.1) and every 275 with 8, for which E10.1 has no array; kinds as in E26.2, without eight wrong coefficients on 4 points. Recomputation: 16 sub-transforms one after the other and one every 176 or 275 cycles. Buffer: 8 sub-transforms with 0, 1 and 2 repairs.
- Decisions: the sets of E26.2 (one wrong coefficient at every coordinate with each of the 50 values of A; 512 of each other set; wrong sub-transforms of the devices of E29 on arrays of this size), RTL in a stream and alone, netlists on up to 24 of each set.

## Tables
- `each.csv`: for every size, 16 points from E26.2: the check of an output without an error over the energy of computing the sub-transform (`one after the other`), without and with the two buffers that hold outputs and inputs until the verdict.
- `per_transform.csv`: a transform of 256 points in two stages of 16 (32 checks), in stages of 8, 8 and 4 (64 and 64) or in four stages of 4 (256), every output right: checks, buffers, computing all sub-transforms with the same unit, and the digital transform of E26.1; for 16 and 4 points also the arrays of E10.1. The products by a twiddle factor and the reductions between the stages are left out; both are needed with and without a check.

## Predictions and gates
- R0: the tables equal w^(-i) and w^t. G1: every verdict equals the decision. G2: every output equals the model. G3: setup and hold at the typical corner, no pin over the limits of the library.
- Expected: the energy of a check grows with the outputs n and has a part for the start values of the syndromes that does not, that of computing grows with n log n, so the ratio rises towards small n: 0.26 to 0.41 at 16 points (E26.2, delays of the cells), and near 1 at 4 points.

## Known before the run
- A short run on 4 points with 2 sub-transforms in every window: 0.63 and 0.89 of the energy of computing without a repair (three and four references), 0.76 and 1.01 with a repair by trial, with the delays of the cells.

## Checks
- R3: the independent check rebuilds outputs and decisions with its own model, simulates windows of every circuit again and recounts every table from the reports. R4: every number in the Record traces to a table, a report or the log.

## Record
- Run `20261230_1358` (13:58 to 14:10 JST): tables in `results/E26.6/20261230_1358/`, the inputs of the simulations and the output lines in its `rtl/`, netlists and reports in `synth/E26.6/out/`, log `logs/E26.6/E26.6_20261230_1358.log`. R0 and G1 to G3 PASS; 67 064 decisions in the four simulations of the eight checks without a mismatch. Values with the delays of the cells where nothing else is said.
- **At 4 points a check costs 0.7 to 1.1 times what computing the sub-transform costs with the delays of the cells (0.4 to 0.6 with every gate at once), and with its two buffers 1.1 to 1.5 (0.8 to 1.0)** (`each.csv`; energy of one check of an output without an error, and over that of computing the sub-transform; 16 points from E26.2):

| points | computing, nJ | three references, no repair | four, no repair | three, repair by trial | four, repair by trial |
|---|---|---|---|---|---|
| 16 | 1.65 | 0.433 nJ, 0.26 | 0.666 nJ, 0.40 | 0.468 nJ, 0.28 | 0.673 nJ, 0.41 |
| 8 | 0.67 | 0.258 nJ, 0.39 | 0.359 nJ, 0.54 | 0.292 nJ, 0.44 | 0.389 nJ, 0.58 |
| 4 | 0.27 | 0.185 nJ, 0.69 | 0.256 nJ, 0.95 | 0.222 nJ, 0.82 | 0.294 nJ, 1.09 |

  At 4 points the ratio is 0.69 to 1.09 (0.38 to 0.64 with every gate at once), and with the two buffers that hold outputs and inputs until the verdict 1.08 to 1.48 (0.77 to 1.03). The check is counted over the period of the array, 176 cycles, with its idle clock, the computing back to back; with the computing at the same period, 0.275 nJ, the ratio is 0.67 to 1.07. The delays of the cells nearly double the energy of the check, by glitches in its combinational cells, and add 6 % to that of computing at 4 points, so the ratio depends on them; E26.1 varies the time of the inputs for the check of 256 points. At 8 points, where the period of 275 cycles is that of 16 points and not one of an array, it is 0.39 to 0.58 and 0.66 to 0.86, at 16 0.26 to 0.41 and 0.44 to 0.58. One check with three references takes 27, 32 and 46 pJ for each output with 16, 8 and 4 points: about 22 pJ grow with every output, and 0.08 nJ, the start values of the syndromes among them, are there at any size (0.171 nJ for 4 points by this line, 0.185 simulated).
- **For a transform of 256 points the checks add up** (`per_transform.csv`; every output right; the checks alone, and with their buffers, over the digital transform of E26.1, 79.19 nJ; in the last column with the arrays of E10.1):

| stages | checks | three references, no repair | four, no repair | three, repair by trial | four, repair by trial | arrays, checks and buffers |
|---|---|---|---|---|---|---|
| 16 x 16 | 32 | 0.17, 0.29 | 0.27, 0.39 | 0.19, 0.31 | 0.27, 0.39 | 5.1 to 5.2 |
| 8 x 8 x 4 | 128 | 0.36, 0.59 | 0.50, 0.73 | 0.41, 0.65 | 0.55, 0.78 | – |
| 4 x 4 x 4 x 4 | 256 | 0.60, 0.94 | 0.83, 1.17 | 0.72, 1.06 | 0.95, 1.29 | 9.5 to 9.8 |

  In four stages of 4 points the 256 checks take 0.60 to 0.95 of the digital transform, with their buffers 0.94 to 1.29, before any array is read; the arrays of these stages take 675.55 nJ, 8.5 times the digital transform. The products by a twiddle factor between the stages are left out; they come on top on the side of the arrays only, since the digital transform of E26.1 contains its own: 225 with two stages of 16 points and 513 with four of 4 (E29), 2.81 and 6.41 nJ at the energy of a multiplier in E5.1, 0.04 and 0.08 of the digital transform.
- **Circuits** (`implementation.csv`) at 10 ns, typical corner; the clock that the slow corner needs:

| circuit | cells, um2 | setup slack, ns | hold slack, ns | slow corner, ns |
|---|---|---|---|---|
| detector3, 4 points | 17 596 | 0.71 | 0.20 | 19.6 |
| detector4, 4 points | 24 460 | 0.54 | 0.20 | 19.4 |
| trial3, 4 points | 32 635 | 0.24 | 0.19 | 20.4 |
| trial4, 4 points | 39 076 | 0.29 | 0.19 | 20.0 |
| recomputation, 4 points | 16 149 | 4.54 | 0.20 | 11.3 |
| buffer, 4 words | 3 482 | 5.65 | 0.04 | 8.6 |
| detector3, 8 points | 16 760 | 0.84 | 0.20 | 19.2 |
| detector4, 8 points | 22 957 | 1.18 | 0.20 | 18.0 |
| trial3, 8 points | 31 649 | 1.69 | 0.23 | 17.4 |
| trial4, 8 points | 39 271 | 1.59 | 0.25 | 17.4 |
| recomputation, 8 points | 21 283 | 4.20 | 0.20 | 11.6 |
| buffer, 8 words | 5 019 | 5.43 | 0.04 | 9.4 |

  At the slow corner 61 pins of five of these circuits are above the limit of transition and 6 above that of capacitance.

- **What this says**: the arrays of 4 rows, of the sizes tried in E31.2 the only ones that keep delivering without a calibration of their lines, with reference cells read beside them, are no cheaper way to a checked transform: as modelled in E10.1 they alone take 8.5 times the energy of the digital transform, and with these general circuits and the delays of the cells checking a sub-transform of 4 points costs about what computing it costs, more with its buffers. With four references the syndromes there are the whole transform of the errors, so that check is a second computation. The ratios are those of outputs without an error; with one wrong coefficient the repair by trial takes 0.43 and 0.57 nJ at 4 points (`each.csv`). The advantage of a check over computing twice comes with the size of the sub-transform, 0.26 to 0.41 at 16 points and 0.09 and 0.12 for one array of 256 rows (E26.1, E27.2).
- **Limits**: before place and route, where E26.3 finds for 16 points 1.7 to 2.2 times the energy for the checks, 1.7 times for the recomputation and 2.6 times for the buffer; if the factors held at 4 points, 2.0 to 2.1 for the checks without an error, the ratios would rise by about a fifth. No circuit of 4 or 8 points is laid out. The energies of the arrays are at 1.3 V and those of the circuits at 1.8 V, as in E26.3; the last column of the second table adds them as they stand. The check has no cells of its own in the array: its references are the inputs. The unit that computes is the general one with one butterfly, and the check multiplies by general constants; a circuit made for 4 points, where the factors are 1, -1 and the fourth roots of unity, would make both cheaper. The array of 8 rows is not costed in E10.1.
- **R3** and **R4** (`experiments/E26.6/independent/e26_6_check.py`; `independent_check.txt`): PASS on every item.
