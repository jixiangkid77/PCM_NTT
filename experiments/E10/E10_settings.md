# E10: settings of the array simulation

NeuroSim, inference, one fully connected layer of 256 inputs and 256 outputs (the transform matrix), 13-bit weights and inputs. The two runs differ in the converter model only (`SARADC`).

| setting | value |
|---|---|
| technode, wireWidth | 130 nm, 175 |
| numRowSubArray, numColSubArray | 256, 256 |
| cellBit | 2 |
| levelOutput | 1024 (10-bit converter) |
| numColMuxed | 8 columns share a converter |
| memcelltype | 2, analog nonvolatile memory |
| operationmode | 2, all rows in parallel |
| wl_weight, wl_activate | 13, 13 |

Outputs of the simulator: `logs/E10/neurosim_flash.log`, `logs/E10/neurosim_sar.log`.
