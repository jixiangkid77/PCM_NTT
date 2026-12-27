"""Plan of E31.1: the errors of E31 on every fitted device, with sizes taken from the literature."""

N, Q = 256, 7681
K_B = 8.617333262e-5                       # eV/K

# the arrays: rows, bits per cell, devices, times of the read (seconds, as in E25), which cases
ARRAYS = {
    "16 rows, 1-bit cells": {"rows": 16, "bits": 1, "devices": ["hermes1", "hermes2", "pcmlike"],
                             "times": [0.0, 86400.0, 31536000.0], "instances": 256, "batch": 2048, "cases": "all"},
    "32 rows, 1-bit cells": {"rows": 32, "bits": 1, "devices": ["hermes1", "hermes2", "pcmlike"], "times": [0.0, 86400.0],
                             "instances": 128, "batch": 1024, "cases": "wires"},
    "64 rows, 1-bit cells": {"rows": 64, "bits": 1, "devices": ["hermes1", "hermes2", "pcmlike"], "times": [0.0, 86400.0],
                             "instances": 128, "batch": 1024, "cases": "wires"},
    "256 rows, 2-bit cells": {"rows": 256, "bits": 2, "devices": ["drift model of E1"], "times": [160.0],
                              "instances": 128, "batch": 1024, "cases": "large"},
    # what the wire does by itself: cells without any deviation, so one instance says it all
    **{f"{r} rows, {b}-bit cells, ideal": {"rows": r, "bits": b, "devices": ["ideal cells"], "times": [0.0], "instances": 1,
                                           "batch": 1024, "cases": "wire alone"} for b in (1, 2) for r in (16, 32, 64, 128, 256)},
}

# one segment of a line, from cell to cell: 0.35 ohm (Rasch et al., Nat. Commun. 2023), 10 and 100 times that
OHM = [0.35, 3.5, 35.0]
# temperature: G(T) = G(T_0) exp(E_a / k_B (1/T_0 - 1/T)), E_a = 0.2 eV with a spread of 15 meV from cell to cell
# (Giannopoulos et al., IEDM 2018), T_0 = 25 degrees C at the calibration; "off": the temperature is taken for so much less
E_A, E_A_SPREAD, T_0 = 0.2, 0.015, 298.15
STUCK = [1e-4, 1e-3]
TOGETHER = {"ohm": 0.35, "stuck": 1e-5, "kelvin": 5.0, "common": True, "offset": 0.05, "noise": 0.05}
CASES = {
    "none": {},
    **{f"line resistance {r:g} ohm": {"ohm": r} for r in OHM},
    **{f"stuck cells {p:g}": {"stuck": p} for p in STUCK},
    "5 K warmer, common factor known": {"kelvin": 5.0, "common": True},
    "5 K warmer, common factor at 0.2 K less": {"kelvin": 5.0, "common": True, "off": 0.2},
    "5 K warmer, common factor at 0.5 K less": {"kelvin": 5.0, "common": True, "off": 0.5},
    "30 K warmer, common factor known": {"kelvin": 30.0, "common": True},
    "1 K warmer": {"kelvin": 1.0},
    "5 K warmer": {"kelvin": 5.0},
    "converter offset 0.05": {"offset": 0.05},
    "converter offset 0.1": {"offset": 0.1},
    "noise of every read 0.05": {"noise": 0.05},
    "noise of every read 0.1": {"noise": 0.1},
    "dead output line": {"dead_output": True},
    "dead input line of one slice": {"dead_input": True},
    "all together": TOGETHER,
}
# the drift model of E1 has no conductance of its own: cells of 5 uS (Rasch et al.) and of 25 uS (`pcmlike`)
CASE_SETS = {
    "all": CASES,
    "wires": {k: v for k, v in CASES.items() if k == "none" or "ohm" in v and k != "all together"},
    "large": {"none": {}, "line resistance 0.35 ohm, cells of 5 uS": {"ohm": 0.35, "g_max": 5.0},
              "line resistance 0.35 ohm, cells of 25 uS": {"ohm": 0.35, "g_max": 25.0},
              **{k: CASES[k] for k in ("1 K warmer", "5 K warmer, common factor known")}},
    "wire alone": {f"line resistance {r:g} ohm, cells of {g:g} uS": {"ohm": r, "g_max": g} for g in (5.0, 25.0) for r in OHM},
}
SEED, INPUT_SEED, NOISE_SEED = 3110, 3111, 3112
CELLS, ADDED, DEAD = 0, 1, 2              # what the draws of a generator [SEED, ., ...] are for

SMOKE = {"SMOKE_INSTANCES": 4}
SMOKE_INSTANCES = None                     # all
