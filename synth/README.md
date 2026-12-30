# Library files

The synthesis, timing and power steps use the open SkyWater 130 nm library sky130_fd_sc_hd (typical corner, 25 °C, 1.8 V). The files belong to the PDK and are not part of this repository. Copy them from an installed PDK (`libs.ref/sky130_fd_sc_hd/`):

| from the PDK | to |
|---|---|
| `lib/sky130_fd_sc_hd__tt_025C_1v80.lib` | `synth/` |
| `lib/sky130_fd_sc_hd__ss_100C_1v60.lib` (E26, E26.1, E26.2, E26.3, E26.6, E26.7, E27.2 and E30.1, setup at the slow corner) | `synth/` |
| `verilog/primitives.v`, `verilog/sky130_fd_sc_hd.v` | `synth/cells/` |

SHA-256 of the liberty files: `ec0e1067a35c8bf20b11e58d1e8ac53326067e4dac84a125cc1b917a3518d0d9` (typical corner), `9b24f0db3967ac67b4cae1f74bb480fd47922d18d0ed577e3c121739b412c361` (slow corner).

`synth/<experiment>/` holds the yosys and OpenSTA scripts, `synth/<experiment>/out/` the netlists and reports. Every script runs from the top directory of the repository.

The netlists of `synth/E5.1/out/`, `synth/E21.1/out/`, `synth/E26/out/`, `synth/E26.1/out/`, `synth/E26.2/out/`, `synth/E26.6/out/`, `synth/E26.7/out/`, `synth/E27.2/out/` and `synth/E30.1/out/` are those of yosys 0.33 and are reproduced by it byte for byte, except the first line, naming the version, which the scripts leave out; other versions map differently (E22). E22 needs a version with the pass `clockgate`; the reports of `synth/E22/out/` are those of yosys 0.68.

The simulations of E26.1, E26.2, E26.3, E26.6, E26.7, E27.2 and E30.1 with the delays of the cells use the timing models of `synth/cells/sky130_fd_sc_hd.v` (Icarus Verilog with `-gspecify`), which the script copies to `build/<experiment>/` without their timing checks.

The programs of E26, E26.1, E26.2, E26.3, E26.6, E26.7, E27.2 and E30.1 write the library that yosys maps to, without the cells that E26 leaves out, to `build/E26/`. The independent checks of E26.1, E26.2, E26.6, E26.7, E27.2 and E30.1 read it; without a run of these programs it is written by

```
python -c "import sys; sys.path[:0] = ['src', 'experiments/E26']; import E26_hardware as H; H.mapping_library()"
```

## Layouts

E26.3 places and routes the circuits with OpenROAD 2.0-12381-g01bba3695. The technology files are those of the platform `sky130hd` of OpenROAD-flow-scripts, commit f18d8364c46bb0ae678444d3eb4195a6b0f81ba2 (`flow/platforms/sky130hd`): the two LEF files, `make_tracks.tcl`, `setRC.tcl`, `pdn.tcl`, `global_connect.tcl` and `rcx_patterns.rules`. The program copies them to `build/E26.3/platform/`; their SHA-256 are in `config.json` of the run. `synth/E26.3/` holds one script for each circuit, `synth/E26.3/out/` the reports of the layout and the routed netlists; the layouts (DEF) and the extracted wires (SPEF) are records of the run.
