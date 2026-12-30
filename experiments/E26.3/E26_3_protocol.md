# E26.3 protocol: the circuits of the check placed and routed

Plan: `experiments/E26.3/E26_3_config.py`; code: `experiments/E26.3/E26_3_layout.py` (layout and comparison of the netlists), `experiments/E26.3/E26_3_hardware.py` (timing, energy and sums); independent check: `experiments/E26.3/independent/e26_3_check.py`.

## Why
- E26 to E27.2 give area, timing and energy of the check from netlists: an ideal clock that reaches every flip-flop at once, and wires without capacitance. Both leave out energy, and not in the same proportion for the check, a small block that works all the time, and for the digital transform, whose storage has many flip-flops behind clock gates. A comparison under the same conditions needs the clock tree and the wires of both.

## Definitions
- **Circuits** (15): the netlists of E26, E26.1, E26.2 and E27.2 as they are: the checks of 256 points with three references and with four and rule 7, the reduction, the buffer of 256 words, the digital transform; for the transform in stages of 16 points the checks with a repair by division, with three references and with four and rule 7, the checks without a repair and with a repair by trial, the unit that computes a sub-transform again, the buffer of 16 words; and the two buffers and the subtraction of the path of small signed inputs.
- **Layout**: OpenROAD with the technology files of the platform sky130hd (tracks, power grid, routing layers, extraction rules), the same script and settings for every circuit: a square core that the cells fill to 30 %, power straps, placement with a target density of 0.5, repair of slopes and loads, clock tree, repair of setup and hold, antenna diodes, routing until no violation is left; the global routing plans signals on metal 1 to 5 and clock nets on metal 3 to 5; the detailed routing does not keep to this for the clock and puts most of its wire on metal 1 and 2. The diodes are placed for the global routing. Nets that the detailed routing leaves over the antenna limit of the library are counted (`antenna_violations`): each would take a diode of 2.5 um2 or a change of layer by hand before manufacture. A tree is built for the clock and for every gated clock with more than 20 clock pins, of flip-flops or of clock gates; a smaller one, the 13 flip-flops of a word for instance, is driven by its clock gate alone. Hold is repaired to a slack of 0.25 ns. The low filling is for a router run without tuning; it makes wires longer than a dense layout would have them.
- **The logic must not change**: every cell of the netlist is compared with that of the routed one, its function and what drives each of its inputs, seen through buffers (`logic_differences`). The layout changes sizes and adds buffers, clock buffers and diodes.
- **Timing**: OpenSTA with the extracted wires and the propagated clock at the typical corner (25 degrees C, 1.8 V) and at the slow corner (100 degrees C, 1.60 V), inputs 0.35 ns after the clock edge at the port. `clock_needed_slow_corner`: the period of 10 ns minus the setup slack. `clock_skew_ns` is the size of the largest setup skew between two clock pins and `clock_latency_ns` the later of the two, not the longest latency of the circuit; the inputs come 0.35 ns after the clock edge at the port, so a path from an input to a flip-flop is given the latency of that flip-flop. Pins above the limits of the library are counted at both corners.
- **Energy**: the windows of E26.1, E26.2 and E27.2, the same vectors and cadences, simulated with the routed netlist and the delays of its cells, clock tree and wires (the delay of a wire, at most 0.096 ns, is the mean over the pins behind an output and is added to the paths of the cell; the wires behind the input ports have none), and the power that OpenSTA computes from this activity with the extracted capacitances. The clock net in front of the first clock buffer is added as in E26.1. `before`: the same window from the netlist with the delays of its cells. `wires.csv`: the power of five windows again with the same activity and the wires at 0.707 of their capacitance and resistance, about those of a core filled to 60 %, and without wires.
- **One array** (`one_array.csv`): the energies per transform against the array of E10.1 (222.28 nJ) and against the digital transform, before and with the layout.
- **Transform in stages** (`stages.csv`): check, buffers and computation again of the 32 sub-transforms of E29, from the verdicts of E29 and the windows here, added up as E26.2 and E27.2 do, for the 30 cases of device, calibration and time and the six ways to handle a wrong sub-transform.

- **Whole paths** (`paths.csv`): array, reduction, buffers and check added up against the digital transform with the same inputs, for one array of 256 rows with residues, for CBD(2) in two passes (E26.2: two buffers and a subtraction besides) and for the transform in stages. The array of E10.1 is a model at 1.3 V, the circuits run at 1.8 V, and E10.1 says that the two are not to be added as they stand; so the array is taken as modelled, with its logic (accumulation and other periphery) at 1.8 V, and with its converters at 1.8 V too, factor (1.8/1.3)^2 = 1.92 on the energy.

## Predictions and gates
- G1, amended during the run: every circuit is routed without a violation of the design rules of the router. Its first form asked for no violation of the antenna rules either. After 13 layouts 8 circuits had 1 to 32 nets over that limit; a repeated routing with diodes at these pins, tried on two circuits, cleared one and left two nets in the other, so the nets over the limit are reported and not gated. The first form fails in 10 of the 15 circuits. No window had been simulated when the gate was changed.
- G2: no difference in the logic.
- G3: setup and hold are met at 10 ns at the typical corner, no pin above the limits of the library.
- G4: every window gives the outputs of the model.
- R0: with the energies before the layout the sums are those of E26.2 and E27.2.
- Expected from the two short runs named below (1.35 to 2.58): energies of 1.3 to 2.6 times those before the layout, more where a block has few flip-flops and little logic. Their ratio to the digital transform, which has the same additions, changes less.

## Known before the run
- E26 to E27.2, a trial of the largest check that ended with 0 violations after 13 passes of the router, and two short runs with the reduction and the buffer of 16 words. In the first of the short runs every gated clock had a tree of its own and hold was repaired to 0: a few outputs were wrong in the simulation, which has no hold times and takes data that arrive just before the clock as the next value. With the margin of 0.25 ns, wider than the negative hold times of the flip-flops, none was; trees behind small clock gates were left out at the same time, for their energy.

## Not covered
- The array and its converters are those of the NeuroSim model of E10.1, 130 nm at 1.3 V, not a layout. No macro for the storage of the digital transform: its words are flip-flops. One extraction corner; energies at the typical corner; one layout for each circuit, so no spread between layouts; no wires between the blocks, and no energy of the nets behind the input ports.

## Checks
- R3: the independent check times and simulates routed netlists with its own scripts, compares the logic with its own reader, and recomputes the sums from the tables. R4: every number in the Record traces to a table, the reports or the log.

## Record
- Run `20261229_1815` (18:15 on 29 December to 09:20 on 30 December JST, continued several times; timing and energies were computed twice, the second time without an empty entry in the delay files, which the simulator reports as a syntax error, and with the tables `wires.csv` and `paths.csv` added: every value of the other tables is the same): tables in `results/E26.3/20261229_1815/`, log `logs/E26.3/E26.3_20261229_1815.log`, scripts, reports and routed netlists in `synth/E26.3/`, layouts and extracted wires (DEF, SPEF) in the records. G1 as amended, G2 to G4 and R0 PASS: 15 circuits with 85 563 cells before and 87 230 after the layout, routed without a violation of the design rules; no difference in the logic of the 80 452 cells that are no buffers; 74 windows, 72 of them with outputs and none of these wrong.
- **The circuits can be laid out at 10 ns at the typical corner** (`layout.csv`, `timing.csv`):

| circuit | cells before | area before, um2 | with the layout | clock buffers | wire, mm | passes of the router | nets over the antenna limit | setup slack, ns | hold slack, ns | clock at the slow corner, ns |
|---|---|---|---|---|---|---|---|---|---|---|
| three references, 256 points | 5 149 | 37 331 | 43 458 | 57 | 152 | 13 | 2 | 0.98 | 0.32 | 18.4 |
| four references, rule 7, 256 points | 10 109 | 70 475 | 84 320 | 93 | 349 | 12 | 2 | 0.51 | 0.33 | 19.8 |
| reduction | 702 | 6 243 | 6 994 | 3 | 18 | 4 | 0 | 4.59 | 0.28 | 10.9 |
| buffer, 256 words | 7 445 | 95 951 | 115 103 | 58 | 440 | 12 | 32 | 0.64 | 0.25 | 18.8 |
| digital transform | 9 762 | 114 491 | 133 857 | 103 | 425 | 12 | 20 | 3.37 | 0.36 | 13.3 |
| three references, 16 points | 4 407 | 33 358 | 38 503 | 57 | 121 | 16 | 1 | 0.65 | 0.27 | 19.2 |
| four references, rule 7, 16 points | 7 968 | 59 189 | 69 922 | 93 | 247 | 10 | 4 | 0.62 | 0.35 | 18.8 |
| three references, no repair, 16 points | 2 115 | 16 276 | 18 688 | 8 | 54 | 5 | 1 | 1.25 | 0.31 | 17.6 |
| four references, no repair, 16 points | 3 028 | 23 377 | 26 791 | 12 | 80 | 5 | 0 | 0.61 | 0.33 | 19.4 |
| three references, repair by trial, 16 points | 4 222 | 31 657 | 35 756 | 25 | 111 | 5 | 0 | 1.20 | 0.38 | 17.7 |
| four references, repair by trial, 16 points | 5 184 | 39 124 | 44 749 | 29 | 145 | 6 | 3 | 1.16 | 0.42 | 17.9 |
| recomputation, 16 points | 3 354 | 27 504 | 33 177 | 54 | 109 | 11 | 0 | 3.25 | 0.27 | 13.7 |
| buffer, 16 words | 690 | 7 949 | 9 717 | 3 | 25 | 11 | 0 | 3.34 | 0.33 | 13.2 |
| two buffers | 14 367 | 190 324 | 229 125 | 113 | 841 | 11 | 25 | 0.85 | 0.32 | 17.6 |
| subtraction of two passes | 7 061 | 94 224 | 114 138 | 52 | 421 | 16 | 15 | 2.35 | 0.27 | 14.7 |

  The area grows by 12 % to 22 %. 105 of 88 636 nets, in ten circuits, are over the antenna limit of the library; this does not change the logic or the simulations, but the gates on such a net can be damaged in manufacture; the diode that each would need adds 0.9 fF to its net. At the slow corner no circuit runs at 10 ns: the checks need 17.6 to 19.8 ns (17.4 to 19.3 before the layout), the large buffers 18.8 and 17.6 (13.5 and 13.4), the digital transform 13.3 (12.9), and 607 pins in 5 circuits are over the limit of the library for the transition and 84 over that for the load.
- **The laid-out circuits take 1.3 to 2.6 times the energy, and the share of the check in the digital transform changes little** (`energy.csv`, `one_array.csv`; `before` with the delays of the cells):

| per transform of 256 points | before, nJ | with the layout, nJ | ratio | of the array (222.28 nJ), before | with the layout | of the digital transform, before | with the layout |
|---|---|---|---|---|---|---|---|
| check, three references, no error | 6.85 | 12.81 | 1.87 | 3.1 % | 5.8 % | 8.7 % | 8.0 % |
| check, three references, one error | 10.96 | 20.32 | 1.85 | 4.9 % | 9.1 % | 13.8 % | 12.7 % |
| check, four references and rule 7, no error | 9.66 | 17.88 | 1.85 | 4.3 % | 8.0 % | 12.2 % | 11.2 % |
| check, four references and rule 7, one error | 17.81 | 32.04 | 1.80 | 8.0 % | 14.4 % | 22.5 % | 20.0 % |
| check, four references and rule 7, two errors | 31.62 | 54.60 | 1.73 | 14.2 % | 24.6 % | 39.9 % | 34.1 % |
| reduction | 3.30 | 4.69 | 1.42 | 1.5 % | 2.1 % | 4.2 % | 2.9 % |
| buffer of 256 words | 6.88 | 17.06 | 2.48 | 3.1 % | 7.7 % | 8.7 % | 10.7 % |
| digital transform | 79.19 | 160.01 | 2.02 | 35.6 % | 72.0 % | 100.0 % | 100.0 % |

  The check costs 8.0 % of the digital transform when nothing is wrong, 8.7 % before the layout; with four references 11.2 % and 12.2 %. With the wires at 0.707 of their length these shares are 8.3 % and 11.5 %, without wires 9.1 % and 12.6 % (`wires.csv`): the low filling helps the check a little, since the large transform has the longer wires. Not all of the growth is in the wires: without them the digital transform still takes 9.07 mW against 6.16 mW of its netlist; of the rest, 1.56 mW is in the clock network and 1.36 mW in the logic, whose cells the layout enlarged or added to and whose transitions change with all the delays (independent check). The shares of the other blocks move more, that of the reduction from 4.2 % to 2.9 % and that of the buffer from 8.7 % to 10.7 %. The buffer grows most; 65 % of its growth is its logic with the wires it drives, 0.25 to 0.84 mW, and 35 % the clock network, which was 41 % of its power before and is 37 % now. That small circuits grow more, as expected, holds among the eight checks but not over all circuits: of the two smallest, the reduction grows least (1.35 to 1.95 times, by window) and the buffer of 16 words most (2.57 to 2.58 times). Idle, without a clock gate open, the check of three references takes 9.4 times the energy of before, 0.75 nJ in 1000 cycles, and the digital transform 2.1 times.
- **How far the array is from the digital transform depends on the supply that is taken for it** (`paths.csv`):

| path, check | blocks, nJ | digital transform, nJ | array as modelled | path over digital transform | logic of the array at 1.8 V | converters too | from the netlists: as modelled, logic at 1.8 V, all |
|---|---|---|---|---|---|---|---|
| residues, one array of 256 rows; three references, no error | 34.6 | 160.0 | 222.3 | 1.61 | 2.21 | 2.88 | 3.02, 4.24, 5.60 |
| residues, one array of 256 rows; four references, no error | 39.6 | 160.0 | 222.3 | 1.64 | 2.24 | 2.91 | 3.06, 4.28, 5.63 |
| residues, one array of 256 rows; four references, one error | 53.8 | 160.0 | 222.3 | 1.73 | 2.33 | 3.00 | 3.16, 4.38, 5.74 |
| residues, one array of 256 rows; four references, two errors | 76.3 | 160.0 | 222.3 | 1.87 | 2.47 | 3.14 | 3.33, 4.56, 5.91 |
| CBD(2), two passes on one array; three references, no error | 51.6 | 151.7 | 54.9 | 0.70 | 0.92 | 1.03 | 1.06, 1.49, 1.73 |
| CBD(2), two passes on one array; four references, no error | 56.6 | 151.7 | 54.9 | 0.73 | 0.95 | 1.07 | 1.10, 1.53, 1.77 |
| CBD(2), two passes on one array; four references, one error | 70.8 | 151.7 | 54.9 | 0.83 | 1.04 | 1.16 | 1.21, 1.64, 1.87 |
| CBD(2), two passes on one array; four references, two errors | 93.4 | 151.7 | 54.9 | 0.98 | 1.19 | 1.31 | 1.39, 1.82, 2.06 |
| residues, two stages of 16 points; 3 references, no repair, least | 68.3 | 160.0 | 380.6 | 2.81 | 4.60 | 4.99 | 5.20, 8.82, 9.60 |
| residues, two stages of 16 points; 3 references, no repair, most | 159.0 | 160.0 | 380.6 | 3.37 | 5.16 | 5.55 | 5.86, 9.48, 10.27 |
| residues, two stages of 16 points; 4 references, repair of one by trial, least | 81.8 | 160.0 | 380.6 | 2.89 | 4.68 | 5.07 | 5.29, 8.91, 9.70 |
| residues, two stages of 16 points; 4 references, repair of one by trial, most | 179.3 | 160.0 | 380.6 | 3.50 | 5.29 | 5.68 | 6.02, 9.64, 10.43 |

  The layout brings the array nearer: as modelled it alone takes 1.39 times the energy of the laid-out digital transform, 2.81 times that of its netlist. But the array is a model with wires of its own and without a clock tree or a layout, at 1.3 V; with its logic at 1.8 V it takes 1.99 times, and with its converters scaled too 2.66 times, an upper bound: this part holds the current of the columns at the read voltage of 0.5 V, which does not follow the supply of the logic, beside the word lines, which do. For small signed inputs with the check of four references the modelled path takes 0.73 times the energy of the laid-out digital transform, 0.95 times with the logic of the array at 1.8 V and at most 1.07 times with its converters too; one repaired error in every transform brings this to 0.83, 1.04 and 1.16, two to 0.98, 1.19 and 1.31. The two are of the same order; the digital transform here keeps its words in flip-flops, with cells on 35 % of its core; a denser layout would lower its side, to 0.92 times the power with the wires at 0.707 (`wires.csv`), and a memory macro could. No advantage in energy is claimed from it. The leakage of the array and, for the stages, the 2.81 nJ of the products between them (E26.2) are not in these sums.
- **The transform in stages of 16 points** (`stages.csv`, 30 cases of device, calibration and time with the verdicts of E29):

| sub-transforms of 16 points: check, buffers, computation again | before, nJ per transform | with the layout | of the arrays (380.6 nJ), with the layout | of the digital transform, with the layout |
|---|---|---|---|---|
| three references, repair by division | 25.1 to 81.1 | 56.4 to 152.8 | 15 % to 40 % | 35 % to 95 % |
| four references, repair by division, rule 7 | 33.6 to 246.7 | 71.9 to 439.7 | 19 % to 116 % | 45 % to 275 % |
| three references, repair of one by trial | 24.6 to 80.7 | 55.6 to 150.9 | 15 % to 40 % | 35 % to 94 % |
| four references, repair of one by trial | 31.1 to 88.9 | 67.4 to 165.0 | 18 % to 43 % | 42 % to 103 % |
| three references, no repair | 23.4 to 76.1 | 53.9 to 144.6 | 14 % to 38 % | 34 % to 90 % |
| four references, no repair | 30.9 to 83.5 | 67.2 to 157.7 | 18 % to 41 % | 42 % to 99 % |

  Over the six ways, leaving a wrong sub-transform to the computation again costs least in 20 cases and the repair of one by trial in 10, with three references, the same cases as before the layout; the repair by division never.
- **What this says**: the energies of the netlists of E26 to E27.2 are 26 % to 61 % below those of the laid-out circuits, and this experiment replaces them. The share of the check in the digital transform changes little with clock trees and wires: it falls by 7 % to 15 % of itself, from 8.7 % to 8.0 % with three references and no error.
- **R3** and **R4** (`experiments/E26.3/independent/e26_3_check.py`; `independent_check.txt`): PASS on every item.
