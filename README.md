# PCM_NTT

Reproduction package for the study of **error detection for an exact number theoretic transform on a phase change memory crossbar**.

A crossbar stores the transform matrix in 2-bit cells and takes the inputs bit by bit, so every converter decision that drift makes wrong adds one of 50 values, plus or minus a power of two mod q, to an output coefficient. The probability that such errors cancel in a checksum is therefore not 1/q. This repository holds the device model, the experiments on this error alphabet, and the register transfer implementation of a check with three collapsing references.

Parameters unless stated otherwise: N = 256, q = 7681, 2 bits per cell, 1 bit per input digit, 10-bit converter, drift exponent N(0.06, 0.0015).

## Repository layout

Every experiment has an id (E0, E1, ...; a decimal marks an extension of an experiment, as E21.1 of E21), and each top-level directory holds one folder per id, so everything about an experiment is found under the same folder name.

```
PCM_NTT/
├── experiments/<id>/    script; where there is a plan (*_config.py), also the protocol with its record
│   └── independent/     independent check, with its own code for the model and every count
├── results/<id>/<run>/  tables and configuration of the run
├── logs/<id>/           log of the run (E10: outputs of the array simulator)
├── rtl/<id>/            design files: E5.1 units and checker, E21.1 checker with the full zero test, E26 checkers in one pass and the digital transform, E26.1 reduction of an array output and output buffer, E26.2 the circuits of 16 points, two buffers and the difference of two passes, E27.2 the check with four references and rule 7, E30.1 a code in front of four references
├── tb/<id>/             testbenches
├── synth/<id>/          yosys and OpenSTA scripts; netlists and reports in out/
├── third_party/         unmodified files of another project that an experiment compares with (E25: aihwkit 1.2.0)
└── src/pcm_ntt/         shared library: transform, crossbar, alphabet, traces, checker, events, digit_law, decoders, half_turn, devices, stats, runs, report
```

`<run>` is the start time of the run (YYYYMMDD_HHMM, JST); a run never overwrites an earlier one. `config.json` holds the parameters and the SHA-256 of the code of the run. After the first runs `src/pcm_ntt/stats.py` got new functions and `src/pcm_ntt/events.py` new comments, nothing else in them changed; older runs hold the hashes of commit 7b6a36b (`stats.py`) and 9537bbb (`events.py`). Records of single transforms (`.npz`) and the layouts of E26.3 (`.def`, `.spef`) are attached to the releases of this repository.

## Experiments

| id | script | question | run |
|---|---|---|---|
| [E0](experiments/E0) | [`E0_collapse.py`](experiments/E0/E0_collapse.py) | does the all-one reference collapse for the cyclic and the negacyclic transform and for one half of the ML-KEM transform | `20261224_2156`: [tables](results/E0/20261224_2156), [log](logs/E0/E0_20261224_2156.log) |
| [E0.1](experiments/E0.1) | [`E0_1_references.py`](experiments/E0.1/E0_1_references.py) | three references for the cyclic, negacyclic, ML-KEM and ML-DSA transforms and their inverses: collapse, order of the weights, every single error and pair, end to end on the algorithms of the standards, exact limits of three and four errors | `20261225_0100`: [tables](results/E0.1/20261225_0100), [log](logs/E0.1/E0.1_20261225_0100.log) |
| [E1](experiments/E1) | [`E1_exactness_baseline.py`](experiments/E1/E1_exactness_baseline.py) | the bit-sliced crossbar model: exact at t0 with a 10-bit converter, wrong coefficients under drift | `20261224_2156`: [tables](results/E1/20261224_2156), [log](logs/E1/E1_20261224_2156.log) |
| [E2](experiments/E2) | [`E2_adc_relaxation.py`](experiments/E2/E2_adc_relaxation.py) | wrong coefficients with fewer converter bits than exactness needs | `20261224_2156`: [tables](results/E2/20261224_2156), [log](logs/E2/E2_20261224_2156.log) |
| [E3](experiments/E3) | [`E3_checksum_structure.py`](experiments/E3/E3_checksum_structure.py) | which checksum vectors collapse on the transform matrix, and the operations of the check | `20261224_2157`: [tables](results/E3/20261224_2157), [log](logs/E3/E3_20261224_2157.log) |
| [E4](experiments/E4) | [`E4_converter_range.py`](experiments/E4/E4_converter_range.py) | converter range after removal of the predicted mean, and with smaller stages | `20261224_2157`: [tables](results/E4/20261224_2157), [log](logs/E4/E4_20261224_2157.log) |
| [E5](experiments/E5) | [`E5_residue_channels.py`](experiments/E5/E5_residue_channels.py) | conversions of a residue number system in the array against bit slicing | `20261224_2157`: [tables](results/E5/20261224_2157), [log](logs/E5/E5_20261224_2157.log) |
| [E5.1](experiments/E5.1) | [`E5_1_primitive_energy.py`](experiments/E5.1/E5_1_primitive_energy.py) | sky130 area and energy of the arithmetic units and of the checker built from them; RTL and netlists verified on vectors | `20261224_2157`: [tables](results/E5.1/20261224_2157), [log](logs/E5.1/E5.1_20261224_2157.log) |
| [E6](experiments/E6) | [`E6_exactness_lifetime.py`](experiments/E6/E6_exactness_lifetime.py) | time until the first wrong transform, 40 device instances | `20261224_2200`: [tables](results/E6/20261224_2200), [log](logs/E6/E6_20261224_2200.log) |
| [E6.1](experiments/E6.1) | [`E6_1_cancelling_pairs.py`](experiments/E6.1/E6_1_cancelling_pairs.py) | the all-one reference alone misses two errors that cancel | `20261224_2200`: [tables](results/E6.1/20261224_2200), [log](logs/E6.1/E6.1_20261224_2200.log) |
| [E6.2](experiments/E6.2) | [`E6_2_three_references.py`](experiments/E6.2/E6_2_three_references.py) | correction of one error and rejection of several with two and with three references | `20261224_2200`: [tables](results/E6.2/20261224_2200), [log](logs/E6.2/E6.2_20261224_2200.log) |
| [E6.3](experiments/E6.3) | [`E6_3_error_structure.py`](experiments/E6.3/E6_3_error_structure.py) | the values that drift adds to the outputs: signed powers of two mod q | `20261224_2200`: [tables](results/E6.3/20261224_2200), [log](logs/E6.3/E6.3_20261224_2200.log) |
| [E6.4](experiments/E6.4) | [`E6_4_device_quantities.py`](experiments/E6.4/E6_4_device_quantities.py) | number, sign and value of the wrong converter decisions against time; input of E6.2, E7 and E20 | `20261224_2200`: [tables](results/E6.4/20261224_2200), [log](logs/E6.4/E6.4_20261224_2200.log) |
| [E6.5](experiments/E6.5) | [`E6_5_event_dependence.py`](experiments/E6.5/E6_5_event_dependence.py) | dependence of the events of complete transforms and its effect on the miss probability: pairs by position and sign, pairs that can cancel, laws from one mass, from the device and by digit, counts and mass by time | `20261225_0010`: [tables](results/E6.5/20261225_0010), [log](logs/E6.5/E6.5_20261225_0010.log) |
| [E6.6](experiments/E6.6) | [`E6_6_count_laws.py`](experiments/E6.6/E6_6_count_laws.py) | zero sums of the events of complete transforms at every number of events against four laws, the whole distribution of that number against a Poisson law, and the pairs and triples of alphabet errors that one check alone misses, counted exactly for the references of the standard transforms and their inverses; reads the records of E6.5, E21.1 and E28 | `20261226_2115`: [tables](results/E6.6/20261226_2115), [log](logs/E6.6/E6.6_20261226_2115.log) |
| [E6.7](experiments/E6.7) | [`E6_7_value_and_count.py`](experiments/E6.7/E6_7_value_and_count.py) | does the value of an event depend on the number of events of its transform, inside one device instance at one time and in the pool, and what that does to the closed form with a random number of events; reads the records of E6.5 | `20261229_1920`: [tables](results/E6.7/20261229_1920), [log](logs/E6.7/E6.7_20261229_1920.log) |
| [E7](experiments/E7) | [`E7_alphabet_theory.py`](experiments/E7/E7_alphabet_theory.py) | probability that K contributions of the alphabet cancel: closed form, simulation, sixteen storage geometries | `20261224_2201`: [tables](results/E7/20261224_2201), [log](logs/E7/E7_20261224_2201.log) |
| [E7.1](experiments/E7.1) | [`E7_1_convergence.py`](experiments/E7.1/E7_1_convergence.py) | when the miss probability reaches 1/q, for sixteen storage geometries, four moduli and the measured mass; exact and simulated wrong repairs of three and more wrong coefficients, with and without a test of the value | `20261225_0205`: [tables](results/E7.1/20261225_0205), [log](logs/E7.1/E7.1_20261225_0205.log) |
| [E7.2](experiments/E7.2) | [`E7_2_convergence_on_devices.py`](experiments/E7.2/E7_2_convergence_on_devices.py) | after how many events per transform the misses of one reference stay within 10 % or 1 % of 1/q, for the sixteen storage geometries with equal values, the values, the lines and the digits of an instance, against the misses of other inputs; the same on the fitted devices by the mean number of events, and the spread over the instances of E21.1; reads the records of E21.1, E25.1 and E25.2 | `20261231_0144`: [tables](results/E7.2/20261231_0144), [log](logs/E7.2/E7.2_20261231_0144.log) |
| [E10](experiments/E10) | [`E10_extract.py`](experiments/E10/E10_extract.py) | area, latency and energy of the array for one transform, from the simulator NeuroSim, with the copies of the matrix that its floorplan places (E10.1 gives one copy) | `20261224_2206`: [tables](results/E10/20261224_2206), [log](logs/E10/E10_20261224_2206.log) |
| [E10.1](experiments/E10.1) | [`E10_1_array.py`](experiments/E10.1/E10_1_array.py) | the array of one transform in NeuroSim with one copy of the matrix and the cells of the device models: the transforms of ML-KEM and ML-DSA, inputs as residues and in a sign split, the stages of E29; NeuroSim corrected in three files | `20261226_0226`: [tables](results/E10.1/20261226_0226), [log](logs/E10.1/E10.1_20261226_0226.log) |
| [E11](experiments/E11) | [`E11_admissible_vectors.py`](experiments/E11/E11_admissible_vectors.py) | a collapsing vector cannot check the inner stages of a butterfly network | `20261224_2244`: [tables](results/E11/20261224_2244), [log](logs/E11/E11_20261224_2244.log) |
| [E12](experiments/E12) | [`E12_radix_tradeoff.py`](experiments/E12/E12_radix_tradeoff.py) | converter energy and checking energy against the radix | `20261224_2201`: [tables](results/E12/20261224_2201), [log](logs/E12/E12_20261224_2201.log) |
| [E13](experiments/E13) | [`E13_alphabet_after_stages.py`](experiments/E13/E13_alphabet_after_stages.py) | an alphabet error on an inner stage spreads over the multiplicative group at the output | `20261224_2201`: [tables](results/E13/20261224_2201), [log](logs/E13/E13_20261224_2201.log) |
| [E14](experiments/E14) | [`E14_staged_crossbar.py`](experiments/E14/E14_staged_crossbar.py) | the transform in stages of radix 256, 16 and 4 on the crossbar model, exact at t0 | `20261224_2201`: [tables](results/E14/20261224_2201), [log](logs/E14/E14_20261224_2201.log) |
| [E15](experiments/E15) | [`E15_radix_space.py`](experiments/E15/E15_radix_space.py) | converter and twiddle energy of all 128 factorizations of N into radices | `20261224_2201`: [tables](results/E15/20261224_2201), [log](logs/E15/E15_20261224_2201.log) |
| [E16](experiments/E16) | [`E16_staged_error_structure.py`](experiments/E16/E16_staged_error_structure.py) | values of the output errors of a single-stage and a radix-4 transform | `20261224_2201`: [tables](results/E16/20261224_2201), [log](logs/E16/E16_20261224_2201.log) |
| [E17](experiments/E17) | [`E17_lifetime_by_radix.py`](experiments/E17/E17_lifetime_by_radix.py) | wrong transforms against time for radix 256, 16 and 4 | `20261224_2201`: [tables](results/E17/20261224_2201), [log](logs/E17/E17_20261224_2201.log) |
| [E18](experiments/E18) | [`E18_radix4_lifetime.py`](experiments/E18/E18_radix4_lifetime.py) | the radix-4 row of E17 with 40 instances | `20261224_2202`: [tables](results/E18/20261224_2202), [log](logs/E18/E18_20261224_2202.log) |
| [E19](experiments/E19) | [`E19_alphabet_across_geometries.py`](experiments/E19/E19_alphabet_across_geometries.py) | alphabet and cancellation of two events at three storage geometries | `20261224_2201`: [tables](results/E19/20261224_2201), [log](logs/E19/E19_20261224_2201.log) |
| [E19.1](experiments/E19.1) | [`E19_1_outside_the_alphabet.py`](experiments/E19.1/E19_1_outside_the_alphabet.py) | the miss probability where the assumptions behind the alphabet fail: wider cells and digits, two to eight times the spread of the drift exponent, early times with few events; by time and by number of events, against 1/q and against the bound (q - 1) m^K | `20261225_0252`: [tables](results/E19.1/20261225_0252), [log](logs/E19.1/E19.1_20261225_0252.log) |
| [E19.2](experiments/E19.2) | [`E19_2_each_configuration.py`](experiments/E19.2/E19_2_each_configuration.py) | is 1/q the miss probability outside the alphabet for every configuration by itself: wider cells and digits up to 4 and 8 bits, larger drift spreads, with s0 and with all 256 references; and a transform in stages that is checked at its last output only, where most errors inside are out of sight; at few events the misses of s_0 against a law in which every output line is wrong by itself | `20261229_1755`: [tables](results/E19.2/20261229_1755), [log](logs/E19.2/E19.2_20261229_1755.log) |
| [E19.3](experiments/E19.3) | [`E19_3_other_inputs.py`](experiments/E19.3/E19_3_other_inputs.py) | the law of the lines of E19.2 as a prediction: the chances of the lines from one set of inputs, the misses of s_0 and s_128 from another, for 4-bit cells with 8-bit digits and for the 2-bit cells of the paper | `20261230_1221`: [tables](results/E19.3/20261230_1221), [log](logs/E19.3/E19.3_20261230_1221.log) |
| [E19.4](experiments/E19.4) | [`E19_4_common_drift.py`](experiments/E19.4/E19_4_common_drift.py) | drift exponents that the cells of an output line, an input line or a block have partly in common: the misses of one reference against the laws of the lines and of the digits, and the outcomes of the check, on the array of E1 and on small arrays of the fitted devices | `20261231_0358`: [tables](results/E19.4/20261231_0358), [log](logs/E19.4/E19.4_20261231_0358.log) |
| [E20](experiments/E20) | [`E20_miss_probability_of_counts.py`](experiments/E20/E20_miss_probability_of_counts.py) | miss probability with the measured number of events and with a Poisson number of the same mean | `20261224_2201`: [tables](results/E20/20261224_2201), [log](logs/E20/E20_20261224_2201.log) |
| [E21](experiments/E21) | [`E21_rtl_model_comparison.py`](experiments/E21/E21_rtl_model_comparison.py) | the locator circuit against the decision of the algorithm, 800 cases | `20261224_2201`: [tables](results/E21/20261224_2201), [log](logs/E21/E21_20261224_2201.log) |
| [E21.1](experiments/E21.1) | [`E21_1_decision_rule.py`](experiments/E21.1/E21_1_decision_rule.py) | the verdict of the check against the error that is really there, for two decision rules: 6.3 million transforms, all errors of one and two coefficients, RTL, area, timing and energy | `20261224_2311`: [tables](results/E21.1/20261224_2311), [log](logs/E21.1/E21.1_20261224_2311.log) |
| [E22](experiments/E22) | [`E22_clock_gating.py`](experiments/E22/E22_clock_gating.py) | does automatic clock gating change the area of the units and of the checker | `20261224_2206`: [tables](results/E22/20261224_2206), [log](logs/E22/E22_20261224_2206.log) |
| [E23](experiments/E23) | [`E23_alphabet_at_stage_outputs.py`](experiments/E23/E23_alphabet_at_stage_outputs.py) | the alphabet at the output of a stage, for arrays of 256, 16 and 4 rows | `20261224_2201`: [tables](results/E23/20261224_2201), [log](logs/E23/E23_20261224_2201.log) |
| [E24](experiments/E24) | [`E24_drift_distributions.py`](experiments/E24/E24_drift_distributions.py) | the alphabet under four distributions of the drift exponent | `20261224_2201`: [tables](results/E24/20261224_2201), [log](logs/E24/E24_20261224_2201.log) |
| [E25](experiments/E25) | [`E25_measured_devices.py`](experiments/E25/E25_measured_devices.py) | the events and the check with device statistics fitted to measurements (two HERMES fits and an earlier PCM model, as in aihwkit 1.2.0): four converter calibrations, arrays of 4 to 256 rows, 1- and 2-bit cells, up to a year; miss probability of s0 and verdicts of three references where events are few | `20261225_0414`: [tables](results/E25/20261225_0414), [log](logs/E25/E25_20261225_0414.log) |
| [E25.1](experiments/E25.1) | [`E25_1_law_on_devices.py`](experiments/E25.1/E25_1_law_on_devices.py) | the laws of the miss probability at every number of events on the fitted devices of E25: independent contributions, independent decisions, and all decisions of a digit under the same input bits; pairs of events by position, both definitions of a miss, each reference alone | `20261229_2134`: [tables](results/E25.1/20261229_2134), [log](logs/E25.1/E25.1_20261229_2134.log) |
| [E25.2](experiments/E25.2) | [`E25_2_geometries.py`](experiments/E25.2/E25_2_geometries.py) | the sixteen storage geometries of E7 on small arrays of the fitted devices of E25: which of them have few events at all, the zero sums at every number of events against the closed form and the law of the digits, and what s0 misses | `20261229_2230`: [tables](results/E25.2/20261229_2230), [log](logs/E25.2/E25.2_20261229_2230.log) |
| [E25.3](experiments/E25.3) | [`E25_3_new_noise.py`](experiments/E25.3/E25_3_new_noise.py) | the fitted devices of E25 with a read noise that is new at every conversion instead of one draw for all: zero sums at every number of events and pairs of events, against the counts of E25.1, the closed form and independent decisions; reads the records of E25.1 | `20261230_1226`: [tables](results/E25.3/20261230_1226), [log](logs/E25.3/E25.3_20261230_1226.log) |
| [E25.4](experiments/E25.4) | [`E25_4_geometries_new_noise.py`](experiments/E25.4/E25_4_geometries_new_noise.py) | the storage geometries of E25.2 with a read noise that is new at every conversion: zero sums at every number of events against the same cells and inputs with the noise kept, the closed form and independent decisions, and what s0 misses; reads the records of E25.2 | `20261231_0131`: [tables](results/E25.4/20261231_0131), [log](logs/E25.4/E25.4_20261231_0131.log) |
| [E26](experiments/E26) | [`E26_hardware.py`](experiments/E26/E26_hardware.py) | the check in one pass beside the array, with three and with four references, and a digital radix-2 transform built the same way: RTL, netlists, timing at two corners and energy per transform, with and without clock gates (energies with the delays of the cells: E26.1, with the layout: E26.3; the array: E10.1) | `20261225_1425`: [tables](results/E26/20261225_1425), [log](logs/E26/E26_20261225_1425.log) |
| [E26.1](experiments/E26.1) | [`E26_1_cell_delays.py`](experiments/E26.1/E26_1_cell_delays.py) | the circuits of E26 with their inputs at the clock edge, simulated with every gate at once and with the delays of their cells, and the reduction of an array output and the buffer for repairs beside the array; energy against the array of E10.1 | `20261226_1439`: [tables](results/E26.1/20261226_1439), [log](logs/E26.1/E26.1_20261226_1439.log) |
| [E26.2](experiments/E26.2) | [`E26_2_staged_check.py`](experiments/E26.2/E26_2_staged_check.py) | the circuits for a transform in stages of 16 points: checks with and without a repair, the digital recomputation of a sub-transform, buffers, and the cost and the cadence of a whole transform with the verdicts of E29; two output buffers, the difference of two passes and small signed inputs for the array of 256 rows | `20261227_0625`: [tables](results/E26.2/20261227_0625), [log](logs/E26.2/E26.2_20261227_0625.log) |
| [E26.3](experiments/E26.3) | [`E26_3_hardware.py`](experiments/E26.3/E26_3_hardware.py) | the circuits of E26 to E27.2 placed and routed with one set of settings: clock trees, wires, timing at two corners, energies of the check and of the digital transform under the same conditions, and the sums for one array and for the transform in stages | `20261229_1815`: [tables](results/E26.3/20261229_1815), [log](logs/E26.3/E26.3_20261229_1815.log) |
| [E26.4](experiments/E26.4) | [`E26_4_upsets.py`](experiments/E26.4/E26_4_upsets.py) | a single upset inside the checker: every stored bit and every clock gate in every cycle of a transform, and random gate outputs; the values that the transform before leaves in the registers, and the transform after it; right outputs damaged, wrong ones passed, verdicts that do not come | `20261230_0045`: [tables](results/E26.4/20261230_0045), [log](logs/E26.4/E26.4_20261230_0045.log) |
| [E26.5](experiments/E26.5) | [`E26_5_storage.py`](experiments/E26.5/E26_5_storage.py) | how much of the digital transform is its storage, cell by cell, and the share of the check if storage cost nothing: the bound for any memory in the place of the flip-flops | `20261230_1314`: [tables](results/E26.5/20261230_1314), [log](logs/E26.5/E26.5_20261230_1314.log) |
| [E26.6](experiments/E26.6) | [`E26_6_small_stages.py`](experiments/E26.6/E26_6_small_stages.py) | the check of sub-transforms of 4 and 8 points, without a repair and with a repair by trial, against the energy of computing the sub-transform, and what the checks of a transform in such stages cost together | `20261230_1358`: [tables](results/E26.6/20261230_1358), [log](logs/E26.6/E26.6_20261230_1358.log) |
| [E26.7](experiments/E26.7) | [`E26_7_standard_moduli.py`](experiments/E26.7/E26_7_standard_moduli.py) | the check of a stage built for the moduli of ML-KEM and ML-DSA, without a repair and with a repair by trial, against the energy of computing the sub-transform, and the comparison of the first output with the inputs, which sees a dead input line | `20261231_0452`: [tables](results/E26.7/20261231_0452), [log](logs/E26.7/E26.7_20261231_0452.log) |
| [E27](experiments/E27) | [`E27_alphabet_decoding.py`](experiments/E27/E27_alphabet_decoding.py) | decoding with the alphabet and a fourth reference: seven rules on the 6.3 million transforms of E21.1, every pair of errors with values in A, and every set of five coordinates | `20261225_0902`: [tables](results/E27/20261225_0902), [log](logs/E27/E27_20261225_0902.log) |
| [E27.1](experiments/E27.1) | [`E27_1_exact_counts.py`](experiments/E27.1/E27_1_exact_counts.py) | which errors with values in the alphabet the check can mistake, counted exactly: patterns of four and five values with zero syndromes for the transforms of ML-KEM and ML-DSA and their inverses, stages of 8 to 128 points, other moduli and wider alphabets; the wrong repairs of the small arrays of E25 against baselines that keep the values of the errors | `20261226_0315`: [tables](results/E27.1/20261226_0315), [log](logs/E27.1/E27.1_20261226_0315.log) |
| [E27.2](experiments/E27.2) | [`E27_2_half_turn.py`](experiments/E27.2/E27_2_half_turn.py) | four references without the pairs of equal values half a turn apart: what that gives up and which failures of an input line it stops, counted exactly for the transforms of ML-KEM and ML-DSA, their inverses and the stages, in the transforms of E27 and E28 and the systems of E29, and in the circuits of E26 and E26.2 | `20261227_1438`: [tables](results/E27.2/20261227_1438), [log](logs/E27.2/E27.2_20261227_1438.log) |
| [E28](experiments/E28) | [`E28_input_laws.py`](experiments/E28/E28_input_laws.py) | the events and the check with the input laws of ML-KEM and ML-DSA (centred binomial and uniform coefficients), inputs as residues and in a sign split: digits of the events, values in the alphabet, miss probability of each reference alone, the seven rules of E27 | `20261226_0046`: [tables](results/E28/20261226_0046), [log](logs/E28/E28_20261226_0046.log) |
| [E29](experiments/E29) | [`E29_staged_system.py`](experiments/E29/E29_staged_system.py) | the whole transform in stages of 16 and of 4 points on small arrays with the fitted devices of E25, every sub-transform checked and repaired or recomputed: wrong transforms without a check, with one reference, with three and with four references | `20261225_2249`: [tables](results/E29/20261225_2249), [log](logs/E29/E29_20261225_2249.log) |
| [E29.1](experiments/E29.1) | [`E29_1_wrong_repairs.py`](experiments/E29.1/E29_1_wrong_repairs.py) | the wrong repairs of three references in the stages of E29, sorted by the number and the values of the wrong coefficients, against errors of any values, the exact share of triples in the alphabet and random positions | `20261226_0903`: [tables](results/E29.1/20261226_0903), [log](logs/E29.1/E29.1_20261226_0903.log) |
| [E29.2](experiments/E29.2) | [`E29_2_standard_transforms.py`](experiments/E29.2/E29_2_standard_transforms.py) | the transforms of ML-KEM and ML-DSA and their inverses in two stages of small arrays with the fitted devices, small and uniform inputs, every sub-transform checked: wrong transforms with s_0 alone, with three and with four references, sub-transforms computed again, and the exact error patterns of each stage | `20261229_2257`: [tables](results/E29.2/20261229_2257), [log](logs/E29.2/E29.2_20261229_2257.log) |
| [E29.3](experiments/E29.3) | [`E29_3_new_noise_in_stages.py`](experiments/E29.3/E29_3_new_noise_in_stages.py) | the transforms of E29 and E29.2 in stages, and those of ML-KEM and ML-DSA in arrays of 4 and 8 rows, with a read noise that is new at every conversion: wrong transforms, sub-transforms repaired and computed again, and how often the arrays deliver a transform alone | `20261230_2314`: [tables](results/E29.3/20261230_2314), [log](logs/E29.3/E29.3_20261230_2314.log) |
| [E30](experiments/E30) | [`E30_codes_and_checks.py`](experiments/E30/E30_codes_and_checks.py) | checks across the outputs, arithmetic codes on every output, residue slices and a second computation on the same devices and inputs: right products, flagged ones and wrong ones that pass, the codes and the references together, and the energy of each | `20261227_0013`: [tables](results/E30/20261227_0013), [log](logs/E30/E30_20261227_0013.log) |
| [E30.1](experiments/E30.1) | [`E30_1_code_circuits.py`](experiments/E30.1/E30_1_code_circuits.py) | the circuits of a code on every digit output in front of the four references: the arrays of the codes in NeuroSim, decoders, reduction and a decision that solves for flagged outputs, and the energy of a whole transform against the references alone | `20261227_2131`: [tables](results/E30.1/20261227_2131), [log](logs/E30.1/E30.1_20261227_2131.log) |
| [E31](experiments/E31) | [`E31_other_errors.py`](experiments/E31/E31_other_errors.py) | stuck cells, line resistance, temperature, converter offset, read noise and dead lines on top of the devices: which promises of the check hold, every failure of one input line counted exactly, and the sum of the inputs as the test of a dead one | `20261227_0327`: [tables](results/E31/20261227_0327), [log](logs/E31/E31_20261227_0327.log) |
| [E31.1](experiments/E31.1) | [`E31_1_measured_errors.py`](experiments/E31.1/E31_1_measured_errors.py) | the errors of E31 on every fitted device and at three times, with the wire resistance and the activation energy that other papers give: which array sizes a wire allows, what a change of temperature after the calibration does with and without its common part taken out, and four references without the pairs of equal values half a turn apart | `20261227_1550`: [tables](results/E31.1/20261227_1550), [log](logs/E31.1/E31.1_20261227_1550.log) |
| [E31.2](experiments/E31.2) | [`E31_2_reference_cells.py`](experiments/E31.2/E31_2_reference_cells.py) | how long a calibration of the converter lasts, over time and over a change of temperature, on 16, 8 and 4 rows: reference cells give the common factor, the read noise stays or is drawn anew at the read, the calibration carries it or not, and an array whose lines are never calibrated; reads the records of E31.1 | `20261230_0029`: [tables](results/E31.2/20261230_0029), [log](logs/E31.2/E31.2_20261230_0029.log) |
| [E31.3](experiments/E31.3) | [`E31_3_temperature.py`](experiments/E31.3/E31_3_temperature.py) | arrays of 4 rows read at 0 to 85 degrees C, without a calibration of their lines: reference cells beside the array or 1 to 5 K off, a scale that does not follow the temperature, and lines fitted once; reads the records of E31.2 | `20261230_1208`: [tables](results/E31.3/20261230_1208), [log](logs/E31.3/E31.3_20261230_1208.log) |

## Reproducing

```bash
pip install -r requirements.txt
python experiments/E1/E1_exactness_baseline.py
python experiments/E6.4/E6_4_device_quantities.py      # before E6.2, E7 and E20, which read its last run
python experiments/E19.4/E19_4_common_drift.py            # two hours on two cores, with the programs of E7.2 and E29.3; --resume <run>, --smoke
python experiments/E19.4/independent/e19_4_check.py --run results/E19.4/<run>
python experiments/E7.2/E7_2_convergence_on_devices.py    # two hours on two cores, after E21.1, E25.1 and E25.2; --resume <run>, --smoke
python experiments/E7.2/E7_2_counts.py --run results/E7.2/<run>     # one to three hours; then with --again, half an hour
python experiments/E7.2/independent/e7_2_check.py --run results/E7.2/<run>
python experiments/E26.7/E26_7_standard_moduli.py         # one to two hours, after E26.1, E26.2 and E26.6; --smoke
python experiments/E26.7/independent/e26_7_check.py --run results/E26.7/<run> --work <empty folder>
python experiments/E29.3/E29_3_new_noise_in_stages.py     # three to four hours on two cores, after E29 and E29.2; --resume <run>, --smoke
python experiments/E29.3/independent/e29_3_check.py --run results/E29.3/<run>
python experiments/E25.4/E25_4_geometries_new_noise.py    # one to two hours on two cores, after E25.2; --resume <run>, --smoke
python experiments/E25.4/independent/e25_4_check.py --run results/E25.4/<run>
python experiments/E19.3/E19_3_other_inputs.py            # two to three hours on two cores; --resume <run>, --smoke
python experiments/E19.3/independent/e19_3_check.py --run results/E19.3/<run>
python experiments/E25.3/E25_3_new_noise.py               # one to two hours on two cores, after E25.1; --resume <run>, --smoke
python experiments/E25.3/independent/e25_3_check.py --run results/E25.3/<run>
python experiments/E26.5/E26_5_storage.py                 # a quarter of an hour, after E26.1 and E26.3 in the same build folder
python experiments/E26.5/independent/e26_5_check.py --run results/E26.5/<run> --simulate --work <empty folder>
python experiments/E26.6/E26_6_small_stages.py            # half an hour, after E26.1 and E26.2; --smoke
python experiments/E26.6/independent/e26_6_check.py --run results/E26.6/<run> --work <empty folder>
python experiments/E31.3/E31_3_temperature.py             # a quarter of an hour on two cores, after E31.2; --smoke
python experiments/E31.3/independent/e31_3_check.py --run results/E31.3/<run>
python experiments/E26.4/E26_4_upsets.py                  # about two hours on one core, after E26, E26.2 and E27.2; --resume <run>, --smoke
python experiments/E26.4/E26_4_neighbours.py --run results/E26.4/<run>     # about two hours on two cores
python experiments/E26.4/independent/e26_4_check.py --run results/E26.4/<run>
python experiments/E26.3/E26_3_hardware.py --openroad <program> --platform <sky130hd folder of OpenROAD-flow-scripts>   # about four hours on two cores, after E26, E26.1, E26.2 and E27.2, with the tools below; --resume <run>, --smoke
python experiments/E26.3/independent/e26_3_check.py --run results/E26.3/<run> --work <empty folder>   # reads the .tlef and .lef files of the platform from build/E26.3/platform, where the run copies them
python experiments/E31.2/E31_2_reference_cells.py         # three to four hours on two cores, after E31.1; --resume <run>, --smoke
python experiments/E31.2/E31_2_fits.py --run results/E31.2/<run>     # half an hour
python experiments/E31.2/independent/e31_2_check.py --run results/E31.2/<run>
python experiments/E19.2/E19_2_each_configuration.py      # about two hours on two cores, after E29; --resume <run>, --smoke
python experiments/E19.2/E19_2_early_values.py --run results/E19.2/<run>     # ten minutes
python experiments/E19.2/independent/e19_2_check.py --run results/E19.2/<run>
python experiments/E29.2/E29_2_standard_transforms.py     # two to three hours on two cores; --resume <run>, --smoke
python experiments/E29.2/independent/e29_2_check.py --run results/E29.2/<run>
python experiments/E25.2/E25_2_geometries.py              # one to two hours on two cores, after E25.1; --resume <run>, --smoke
python experiments/E25.2/E25_2_pairs.py --run results/E25.2/<run>     # a few minutes
python experiments/E25.2/independent/e25_2_check.py --run results/E25.2/<run>
python experiments/E25.1/E25_1_law_on_devices.py          # half an hour on two cores, after E25; --resume <run>, --smoke
python experiments/E25.1/independent/e25_1_check.py --run results/E25.1/<run>
python experiments/E6.7/E6_7_value_and_count.py           # five minutes on two cores, after E6.5; --smoke for a short run
python experiments/E6.7/independent/e6_7_check.py --run results/E6.7/<run>
python experiments/E31.1/E31_1_measured_errors.py         # one to two hours on two cores; --resume <run>, --smoke
python experiments/E31.1/independent/e31_1_check.py --run results/E31.1/<run>
python experiments/E27.2/E27_2_half_turn.py               # two to three hours on two cores, after E26 to E29 and E31, with the tools below and the records of E28; --resume <run>, --smoke
python experiments/E27.2/independent/e27_2_check.py --run results/E27.2/<run> --work <empty folder>
python experiments/E30.1/E30_1_code_circuits.py --neurosim <checkout of DNN_NeuroSim_V1.3>   # about an hour on two cores, after E10.1, E26.1, E26.2, E27.2 and E30, with the tools below; --resume <run>, --smoke
python experiments/E30.1/independent/e30_1_check.py --run results/E30.1/<run> --work <empty folder> --neurosim <checkout>
python experiments/E30/E30_codes_and_checks.py            # one to two hours on two cores, after E10.1 and E26.1; --smoke for a short run
python experiments/E30/independent/e30_check.py --run results/E30/<run>
python experiments/E31/E31_other_errors.py                # three hours on two cores; --resume <run> continues an interrupted run, --smoke for a short run
python experiments/E31/independent/e31_check.py --run results/E31/<run>
python experiments/E26.2/E26_2_staged_check.py            # two hours on one core, after E5.1, E10.1, E26, E26.1 and E29, with the tools below; --resume <run>, --smoke
python experiments/E26.2/independent/e26_2_check.py --run results/E26.2/<run> --work <empty folder>
python experiments/E28/E28_input_laws.py                # about six hours on two cores; --smoke for a short run
python experiments/E29/E29_staged_system.py             # about seven hours on two cores; --smoke for a short run
python experiments/E29.1/E29_1_wrong_repairs.py       # half an hour on two cores, after E29; --smoke for a short run
python experiments/E10.1/E10_1_array.py --neurosim <checkout of DNN_NeuroSim_V1.3>   # half an hour on two cores
python experiments/E10.1/independent/e10_1_check.py --run results/E10.1/<run> --neurosim <checkout>   # reads build/E10.1 of that run
python experiments/E26.1/E26_1_cell_delays.py             # 70 minutes on two cores, with the tools below; --smoke for a short run
python experiments/E26.1/independent/e26_1_check.py --run results/E26.1/<run> --work <empty folder>
python experiments/E27.1/E27_1_exact_counts.py           # one to two hours on two cores; --smoke for a short run
python experiments/E27.1/independent/e27_1_check.py --run results/E27.1/<run>
python experiments/E26/E26_hardware.py                  # an hour on two cores, with the tools below; --smoke for a short run
python experiments/E26/independent/e26_check.py --run results/E26/<run>
python experiments/E27/E27_alphabet_decoding.py         # 45 minutes on two cores; --smoke for a short run
python experiments/E27/independent/e27_check.py --run results/E27/<run>
python experiments/E25/E25_measured_devices.py          # 25 minutes on two cores; --smoke for a short run
python experiments/E25/independent/e25_check.py --run results/E25/<run>
python experiments/E19.1/E19_1_outside_the_alphabet.py   # 35 minutes on two cores; --smoke for a short run
python experiments/E19.1/independent/e19_1_check.py --run results/E19.1/<run>
python experiments/E7.1/E7_1_convergence.py           # 6 minutes; --smoke for a short run
python experiments/E7.1/independent/e7_1_check.py --run results/E7.1/<run>
python experiments/E6.5/E6_5_event_dependence.py      # 50 minutes on two cores; --smoke for a short run
python experiments/E6.5/independent/e6_5_check.py --run results/E6.5/<run>
python experiments/E6.6/E6_6_count_laws.py             # half an hour on two cores, after E6.5, E21.1 and E28; --smoke for a short run
python experiments/E6.6/independent/e6_6_check.py --run results/E6.6/<run>
python experiments/E0.1/E0_1_references.py               # 7 minutes
python experiments/E0.1/independent/e0_1_check.py --run results/E0.1/<run>
python experiments/E21.1/E21_1_decision_rule.py        # 50 minutes on two cores; --smoke for a short run
python experiments/E21.1/independent/e21_1_check.py --run results/E21.1/<run>
```

Every other script runs the same way, without arguments, from the top directory of the repository. E17 takes one minute, E18 six, the others less than one, except E5.1 with two.

E5.1, E21 and E22 need Icarus Verilog, E5.1 and E22 yosys, E5.1 OpenSTA, with the library files named in [`synth/README.md`](synth/README.md); E21.1 all three; E26 all three, E26.1 all three, E26.2 all three, E26.5 all three, E26.6 all three, E26.7 all three, E27.2 all three, E30.1 all three. E26.3 needs OpenROAD, OpenSTA and Icarus Verilog, and the technology files of the platform `sky130hd` of OpenROAD-flow-scripts (`--openroad`, `--platform`). E26.4 simulates the netlists itself and needs only the library file of the typical corner; its independent check also needs Icarus Verilog. E22 needs a yosys version with the pass `clockgate`, given by `--yosys`. E10 writes the input of NeuroSim (`E10_make_layer.py`) and reads its output (`E10_extract.py`); the settings are in [`E10_settings.md`](experiments/E10/E10_settings.md).

E10.1 and E30.1 need a checkout of [DNN_NeuroSim_V1.3](https://github.com/neurosim/DNN_NeuroSim_V1.3) at the commit that the protocol of E10.1 names, which the scripts copy, edit and build with its makefile; the short excerpts of NeuroSim's source in `experiments/E10.1/E10_1_array.py` that locate the edits remain under NeuroSim's license (Creative Commons Attribution-NonCommercial 4.0). The script also corrects NeuroSim on the paths these cases take in three files, `Tile.cpp`, `SubArray.cpp` and `HTree.cpp` (see the protocol). Its independent check reads the copies that a run leaves in `build/E10.1/` and the library file `synth/sky130_fd_sc_hd__tt_025C_1v80.lib` (see `synth/README.md`).

Seeds are fixed, so every table is reproduced exactly.

## Scope

The analog side is a device model and an array simulator; no fabricated array is measured. Digital figures are for sky130 at the typical corner; those of E26.3 include the layout, its clock trees and wires, the others are before place and route.

## License

MIT, see [`LICENSE`](LICENSE).
