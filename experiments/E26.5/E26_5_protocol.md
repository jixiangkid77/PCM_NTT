# E26.5 protocol: the storage of the digital transform

Plan: `experiments/E26.5/E26_5_config.py`; code: `experiments/E26.5/E26_5_storage.py`, with the circuits, windows and layout of E26.1 and E26.3; independent check: `experiments/E26.5/independent/e26_5_check.py`.

## Why
- E26 to E26.3 give the energy of the check as a share of a digital transform that keeps its 256 words of 13 bits in flip-flops, since the flow has no memory macro. If a memory were cheaper, the share would be larger than the 8.0 % and 11.2 % of E26.3, and the comparison would flatter the check. No macro of this size with characterised energies was at hand, so the question is turned round: what is the share if storage costs nothing at all?

## Definitions
- **Window**: transforms back to back with uniform inputs, the digital transform of E26 with clock gates (`rtl/E26/ntt_radix2.v`), delays of the cells: the netlist (E26.1) and the laid-out circuit with its extracted wires (E26.3), simulated again; the power report of OpenSTA for every cell.
- **Storage**, by the connections of the netlist alone: the flip-flops whose clock comes from the clock gate of a word (`words`); these gates; the buffers of the clock tree that reach nothing but words and their gates; the logic that reaches nothing but data inputs of words (`write data`) or the enables of their gates (`write select`); the logic that depends on a word and does not lead back to a word without a register between (`read multiplexers`), and the logic that drives nothing but these (`read select`). **Rest**: all other cells: the butterfly with its registers, the control, the ports, their clock gates and clock tree, the four buffers of the tree that they share with the words, and 13 cells that lead both to data inputs and to enables of words (0.13 and 0.32 nJ). An antenna diode does not count as something that a cell reaches. The net of the clock pin is divided by the pins that it drives.
- **Share if storage cost nothing**: the energy of the check of E26.3 (or of E26.1 and E27.2 before the layout) over the rest alone. For the netlist it bounds the share for any memory beside this rest, since addresses, decoders and reads of a memory are not free (a memory with registers at its outputs could also take over the 52 registers behind the read, 3.1 nJ; the shares from the netlist would then be 19.0 % and 26.8 %); with the layout only as far as the clock tree and the wires of the rest would stay as they are.
- **Published macro**, for the order of size only: two of the macros of 256 words of 32 bits that OpenRAM offers for sky130 (source and hash in the config), one for each bank. Their library file states 9.59 pJ for every edge of either clock, the same whether the macro is selected or not, which looks like an estimate of the generator and not like a characterisation. One clock or both running over the cycles of a transform.

## Predictions and gates
- R0: the energies of a transform are those of E26.1 (`before_each_nJ` of E26.3) and E26.3, and every output is right.
- Expected: storage takes about half of the digital transform, so the share of the check at most doubles.

## Checks
- R3: the independent check divides the cells with its own reader of the netlist and adds up the power reports. R4: every number in the Record traces to a table, the log or the results of E26.3.

## Record
- Run `20261230_1314` (13:14 to 13:46 JST): tables in `results/E26.5/20261230_1314/`, scripts in `synth/E26.5/`, log `logs/E26.5/E26.5_20261230_1314.log`. R0 PASS: 79.19 nJ for a transform before and 160.01 nJ with the layout, as in E26.1 and E26.3, every output right.
- **Storage takes 51 % of the digital transform before the layout and 59 % with it** (`parts.csv`): 40.1 and 95.0 nJ.

| part | of | cells, netlist | nJ | cells, layout | nJ |
|---|---|---|---|---|---|
| words | storage | 3 328 | 9.13 | 3 328 | 8.85 |
| clock gates of the words | storage | 256 | 9.05 | 256 | 8.96 |
| clock tree of the words | storage | 0 | 0.00 | 45 | 16.51 |
| write data | storage | 351 | 12.93 | 399 | 43.57 |
| write select | storage | 414 | 0.80 | 414 | 3.58 |
| read multiplexers | storage | 2 115 | 2.63 | 2 115 | 9.11 |
| read select | storage | 689 | 1.09 | 689 | 4.44 |
| butterfly, control and ports: registers | rest | 307 | 17.47 | 307 | 19.55 |
| butterfly, control and ports: logic | rest | 2 300 | 19.53 | 2 328 | 28.09 |
| clock gates and clock tree of the rest | rest | 2 | 2.09 | 60 | 17.09 |
| net of the clock pin | storage and rest | 0 | 4.46 | 0 | 0.26 |

  The words and their clock gates are the smaller part of it. The largest single one with the layout is the write data, 43.6 nJ: every new word goes to the data inputs of all words of its bank, over wires that the netlist does not have, and only one of them opens its clock gate.
- **If storage cost nothing the share of the check would be 20 % and 28 % with this layout of the rest, 18 % and 25 % from the netlists** (`shares.csv`; three and four references, no error; 8.0 % and 11.2 % with the flip-flops and the layout):

| check | netlist: of the digital transform | if storage cost nothing | layout: of the digital transform | if storage cost nothing |
|---|---|---|---|---|
| three references, no error | 8.7 % | 17.5 % | 8.0 % | 19.7 % |
| three references, one error | 13.8 % | 28.0 % | 12.7 % | 31.3 % |
| four references, no error | 12.2 % | 24.7 % | 11.2 % | 27.5 % |
| four references, one error | 22.5 % | 45.5 % | 20.0 % | 49.3 % |
| four references, two errors | 39.9 % | 80.8 % | 34.1 % | 84.0 % |

  With the layout this is not a strict bound: the rest keeps the four clock buffers that it shares with the words, 2.7 nJ, and the 54 behind its own two clock gates, 14.1 nJ (17.1 nJ for its clock network against 2.1 nJ in the netlist, which has no tree), and wires laid in a core that the words fill. Without the shared buffers and the net of the clock pin the shares would be 20.7 % and 28.8 %. With the clock network of the rest at its value in the netlist the shares would be 25.6 % and 35.8 %, which takes away too much, since the registers of the rest need a tree too. The expectation of at most twice the share is met by neither: 2.02 times from the netlists and 2.46 times with the layout. The doubtful cells of the division, the multiplexer in front of the write data and the swap of the two banks after the read, are counted as storage, which makes the shares larger.
  By the number in their library file the two published macros would take 49 nJ with one clock running and 99 nJ with both; the flip-flops take 95 nJ with the layout. The macros hold 32 bits in a word where 13 are needed, and the file gives one value for every edge whether the macro is selected or not; this is no characterisation, and nothing is concluded from it. The generator writes an estimate of the power in mW at 100 MHz into this field; read so, it would be 96 pJ in every cycle and 247 nJ for a transform.
- **Against a digital transform whose storage cost nothing the array is further away too**: the array of 256 rows as modelled (222.28 nJ, 1.3 V), the reduction and the check of four references, with an output buffer that costs nothing either, take 3.8 times the 65.0 nJ of the rest of the laid-out digital transform; 5.3 times with the logic of the array at 1.8 V and at most 6.9 times with its converters too (E26.3: 1.64, 2.24 and 2.91 with flip-flops on both sides). The 65.0 nJ are no circuit that can be built.
- **What this says**: the 8.0 % and 11.2 % of E26.3 hold for a digital transform with flip-flops and have to be given with this condition. With a cheaper memory they grow, towards 20 % and 28 % with this layout of the rest, and to 26 % and 36 % if the rest needed no clock tree at all; with one error to be repaired the shares without storage are 31 % and 49 % with this layout.
- **R3** and **R4** (`experiments/E26.5/independent/e26_5_check.py`; `independent_check.txt`): PASS on every item.
