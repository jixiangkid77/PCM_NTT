"""Plan of E31: the events and the check under device and circuit errors that E1 to E29 leave out."""

N, Q = 256, 7681

# the two arrays: rows, bits per cell, and the device whose errors every case starts from
ARRAYS = {
    "256 rows, 2-bit cells": {"rows": 256, "bits": 2, "device": "drift model of E1", "time": 160.0, "instances": 128,
                              "batch": 1024},
    "16 rows, 1-bit cells": {"rows": 16, "bits": 1, "device": "pcmlike", "time": 86400.0, "instances": 256, "batch": 4096},
}

# (error, sizes); every size is a case of its own on top of the device
#   stuck cells          share of the cells stuck, half at the lowest and half at the highest level
#   line resistance      resistance of one segment of a line times the conductance of a cell at the highest level
#   temperature          spread of the change of a cell's conductance since the calibration, relative
#   converter offset     standard deviation of a fixed offset of every output line, in levels
#   noise of every read  standard deviation of a fresh error of every conversion, in levels
ERRORS = {
    "none": [0.0],
    "stuck cells": [1e-6, 1e-5, 1e-4, 1e-3, 1e-2],
    "line resistance": [1e-6, 1e-5, 1e-4, 1e-3],
    "temperature": [0.002, 0.005, 0.01, 0.02, 0.05, 0.1],
    "converter offset": [0.05, 0.1, 0.15, 0.2],
    "noise of every read": [0.05, 0.1, 0.15, 0.2],
}
TOGETHER = {"stuck cells": 1e-5, "line resistance": 1e-6, "temperature": 0.002, "converter offset": 0.05,
            "noise of every read": 0.05}
# a whole line that gives nothing, on an array without any other error and on the device: an input line (its input
# counts as 0 in every row) in every slice or in one of them, or an output line (one slice of one output reads 0)
LINES = ["dead input line", "dead input line of one slice", "dead output line"]
SEED, INPUT_SEED, NOISE_SEED = 3100, 311, 312
CHUNK = 8192                               # failures of an input line decided at once

SMOKE = {"SMOKE_INSTANCES": 4}
SMOKE_INSTANCES = None                     # all
