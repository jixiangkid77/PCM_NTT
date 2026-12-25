"""E10.1: area, latency and energy of the array in NeuroSim, with one copy of the matrix.

E10 ran NeuroSim with its floorplan, which fills a tile of 2048 x 2048 cells with eight copies of
the matrix and divides every time of the processing elements by eight. Here the duplication of
processing elements and subarrays is set to one (`one_copy`: six lines of Chip.cpp). With one copy
NeuroSim takes a branch of Tile.cpp that adds, for every processing element of the tile that holds
no part of the matrix, the energy of the last one that does, and always adds the adder tree of the
tile; `one_copy` also corrects that branch, so that it counts the elements that hold the matrix and
adds the tree only when the rows of the matrix span more than one element, as the branch with
copies does. In every case SubArray.cpp takes the shift-adds over the input digits as the ceiling
of the integer quotient of the columns per converter over the cells per weight (1 for 7 slices, 0
for 12); here it is the ceiling of the real quotient, as Tile.cpp writes it (2, 2, 1 and 1 for 6, 7,
12 and 13 slices, where the ratios are 1.33, 1.14, 0.67 and 0.62: an upper count). In every case
HTree.cpp counts the clock periods of a transfer at the 1 GHz with which the tree was set up, not at
the clock that NeuroSim derives from the read; it takes the derived clock here. One line added to
ProcessingUnit.cpp prints the area of one subarray with its periphery.

The settings are written into Param.cpp by this script and recorded, the cell resistance from the
device models of the package. The cases are those of E28: the transform mod 7681, one half of
ML-KEM and ML-DSA, with their inputs as residues or in a sign split (two passes of the digits the
law needs, given to NeuroSim as one input of twice as many digits), and the stages of 16 and 4
points of E29 on 1-bit cells. The weights are the residues of the matrix; every case runs on
INPUTS input vectors drawn from its law. A second table gives the cost of a whole transform: two
halves for ML-KEM, and one array per stage for the stages, each running its sub-transforms one
after the other.

Usage:  python experiments/E10.1/E10_1_array.py --neurosim <checkout of DNN_NeuroSim_V1.3>
"""
import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E10_1_config as C  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.transform import bit_len, find_nth_root_of_unity  # noqa: E402


# ------------------------------------------------------------------ the matrices and laws of E28
def reverse(i, bits):
    return int(f"{i:0{bits}b}"[::-1], 2)


def points(transform, n, q):
    """The points g_i of the outputs in the order of the standard: output i is sum_j g_i^j x_j."""
    if transform == "7681":
        w = find_nth_root_of_unity(n, q)
        return [pow(w, i, q) for i in range(n)]
    root, bits = (17, 7) if transform == "ML-KEM" else (1753, 8)
    return [pow(root, 2 * reverse(i, bits) + 1, q) for i in range(n)]


def matrix(q, g):
    n = len(g)
    return np.array([[pow(p, j, q) for j in range(n)] for p in g], dtype=np.int64)


BOUNDS = {"uniform(2)": (-2, 2), "uniform(4)": (-4, 4), "uniform(2^17)": (-(1 << 17) + 1, 1 << 17)}


def sample(law, q, shape, rng):
    """Signed inputs of a law, drawn as in E28 (uniform: the centred residue of a uniform value; CBD(eta):
    2 eta fair bits per coefficient, the first eta summed less the last eta)."""
    if law == "uniform":
        x = rng.integers(0, q, shape)
        return np.where(x > (q - 1) // 2, x - q, x)
    if law.startswith("CBD"):
        eta = int(law[4:-1])
        bits = rng.integers(0, 2, (2 * eta,) + shape)
        return bits[:eta].sum(axis=0) - bits[eta:].sum(axis=0)
    lo, hi = BOUNDS[law]
    return rng.integers(lo, hi + 1, shape)

FIELDS = {"chip_area_um2": r"ChipArea : (\S+)um\^2", "array_area_um2": r"Chip total CIM array : (\S+)um\^2",
          "converter_area_um2": r"Total ADC \(or S/As and precharger for SRAM\) Area on chip : (\S+)um\^2",
          "accumulation_area_um2": r"Total Accumulation Circuits .* on chip : (\S+)um\^2",
          "subarray_area_um2": r"Area of one subarray with its periphery: (\S+)um\^2",
          "clock_ns": r"Chip clock period is: (\S+)ns", "latency_ns": r"Chip layer-by-layer readLatency \(per image\) is: (\S+)ns",
          "energy_pJ": r"Chip total readDynamicEnergy is: (\S+)pJ",
          "adc_energy_pJ": r"ADC \(or S/As and precharger for SRAM\) readDynamicEnergy is : (\S+)pJ",
          "accumulation_energy_pJ": r"Accumulation Circuits .* readDynamicEnergy is : (\S+)pJ",
          "other_energy_pJ": r"Other Peripheries .* readDynamicEnergy is : (\S+)pJ",
          "adc_latency_ns": r"ADC \(or S/As and precharger for SRAM\) readLatency is : (\S+)ns",
          "accumulation_latency_ns": r"Accumulation Circuits .* readLatency is : (\S+)ns",
          "other_latency_ns": r"Other Peripheries .* readLatency is : (\S+)ns",
          "buffer_latency_ns": r"Chip buffer readLatency is: (\S+)ns", "ic_latency_ns": r"Chip ic readLatency is: (\S+)ns",
          "leakage_uW": r"Chip total leakage Power is: (\S+)uW",
          "copies": r"Speed-up of each layer -+\s*layer1: (\S+)", "tiles": r"# of tile used for each layer -+\s*layer1: (\S+)"}
ENERGIES = ("energy_pJ", "adc_energy_pJ", "accumulation_energy_pJ", "other_energy_pJ")


def set_param(text, name, value):
    """Replace the assignment `name = ...;` of the user settings of Param.cpp (one tab deep); it must occur once."""
    new, n = re.subn(rf"(?m)^\t{name} = [^;]*;", f"\t{name} = {value};", text)
    assert n == 1, f"{name}: {n} assignments"
    return new


def edit(path, changes):
    """Apply (old, new, times) to a source file of NeuroSim, keeping its line ends (CRLF or LF); each
    old text must occur exactly `times` times."""
    raw = path.read_bytes().decode()
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    for old, new, times in changes:
        assert text.count(old) == times, f"{path.name}: {old[:60]!r} found {text.count(old)} times"
        text = text.replace(old, new)
    path.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode())


DUPLICATION = [("actualDupRow = floor(numPERow/peForOneMatrixRow)==0? 1:floor(numPERow/peForOneMatrixRow);\n"
                "\t\t\t\tactualDupCol = floor(numPECol/peForOneMatrixCol)==0? 1:floor(numPECol/peForOneMatrixCol);",
                "actualDupRow = 1;\n\t\t\t\tactualDupCol = 1;", 1),
               ("actualDupRow = floor(numSubArrayRow/arrayForOneMatrixRow)==0? 1:floor(numSubArrayRow/arrayForOneMatrixRow);\n"
                "\t\t\t\tactualDupCol = floor(numSubArrayCol/arrayForOneMatrixCol)==0? 1:floor(numSubArrayCol/arrayForOneMatrixCol);",
                "actualDupRow = 1;\n\t\t\t\tactualDupCol = 1;", 2)]

# The branch of Tile.cpp without duplication: the sums over the processing elements go inside the test
# that an element holds part of the matrix, and the adder tree of the tile is added only when the rows
# of the matrix span more than one element.
_ACC = ("accumulationCM->CalculateLatency((int)(numInVector/param->numBitInput)*ceil((double)param->numColMuxed/(double)param->numColPerSynapse), numPE, 0);\n",
        "accumulationCM->CalculatePower((int)(numInVector/param->numBitInput)*ceil((double)param->numColMuxed/(double)param->numColPerSynapse), numPE);\n",
        "*readLatency += accumulationCM->readLatency;\n", "*readDynamicEnergy += accumulationCM->readDynamicEnergy;\n",
        "*coreLatencyAccum += accumulationCM->readLatency;\n", "*coreEnergyAccum += accumulationCM->readDynamicEnergy;\n")
_PE = ("&peLatencyADC, &peLatencyAccum, &peLatencyOther, &peEnergyADC, &peEnergyAccum, &peEnergyOther, CalculateclkFreq, clkPeriod);\n"
       "\t\t\t\t\t}\n"
       "\t\t\t\t\t*readLatency = max(PEreadLatency, (*readLatency));\n")
_END = "\t\t\t\t\t*coreEnergyOther += peEnergyOther;\n\t\t\t\t}\n\t\t\t}\n" + "".join("\t\t\t" + s for s in _ACC) + "\t\t}\n"
TILE = [(_PE, _PE.replace("clkPeriod);\n\t\t\t\t\t}\n", "clkPeriod);\n"), 1),
        (_END, "\t\t\t\t\t*coreEnergyOther += peEnergyOther;\n\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t}\n"
               "\t\t\tif (ceil((double)weightMatrixRow/(double)peSize) > 1) {\n" + "".join("\t\t\t\t" + s for s in _ACC)
               + "\t\t\t}\n\t\t}\n", 1)]
_AREA = ("\t\tarea += subArray->usedArea * (numSubArrayRow*numSubArrayCol) + adderTreeCM->area + bufferInputCM->area"
         " + bufferOutputCM->area;\n")
# the shift-adds over the input digits per read: a real quotient before the ceiling, as in Tile.cpp
SHIFT_ADD = [("ceil(numColMuxed/numCellPerSynapse)", "ceil((double)numColMuxed/numCellPerSynapse)", 6)]
# the periods of a transfer on the H-tree at the clock of the run, not at the 1 GHz of its set-up
HTREE = [("readLatency = ceil(readLatency*clkFreq);", "readLatency = ceil(readLatency*param->clkFreq);", 1)]
AREA = [(_AREA, _AREA + "\t\tstd::cout << \"Area of one subarray with its periphery: \" << subArray->usedArea*1e12"
                        " << \"um^2\" << std::endl;\n", 1)]


def one_copy(root):
    """One copy of every matrix: duplication 1 in Chip.cpp, and the branch of Tile.cpp it then takes corrected."""
    edit(root / "Chip.cpp", DUPLICATION)
    edit(root / "Tile.cpp", TILE)


def write_layer(case, root):
    """Network table, weights (the residues, mapped so that NeuroSim stores each as an integer) and the inputs."""
    name, transform, n, q, presentation, digits, law, single, bits_per_cell, cell = case
    assert {"7681": 7681, "7681/16": 7681, "7681/4": 7681, "ML-KEM": 3329, "ML-DSA": 8380417}[transform] == q
    if "/" in transform:                                       # a stage of n points of the transform of 256, as in E29
        w = pow(find_nth_root_of_unity(256, q), 256 // n, q)
        g = [pow(w, i, q) for i in range(n)]
    else:
        g = points(transform, n, q)
    assert len(g) == n
    W = matrix(q, g)                                           # output i = sum_j W[i, j] x_j
    bits = bit_len(q)
    (root / "NeuroSIM" / "NetWork.csv").write_text(f"1,1,{n},1,1,{n},0,1\n")
    rec = root / "layer"
    rec.mkdir(exist_ok=True)
    half = 2 ** (bits - 1)                                      # NeuroSim stores round(2^(b-1) (f + 1))
    with open(rec / "weight.csv", "w") as f:
        for j in range(n):                                     # one line per input row of the array
            f.write(",".join(f"{W[i, j] / half - 1:.9f}" for i in range(n)) + "\n")
    # the same inputs for cases that differ only in the placement or in the cell: the seed is the index
    # of the first case with the same transform, presentation, digits and law
    key = next(i for i, c in enumerate(C.CASES) if c[1:7] == case[1:7])
    ones = []
    for k in range(C.INPUTS):
        x = sample(law, q, (n,), np.random.default_rng([C.SEED, key, k]))
        if presentation == "residue":                          # the bits of x mod q, least significant first
            assert digits == bits
            d = [[(int(v) % q) >> b & 1 for b in range(bits)] for v in x]
        else:                                                  # digits of max(x, 0), then of max(-x, 0)
            b = digits // 2
            assert bit_len(int(np.abs(x).max())) <= b
            d = [[max(int(v), 0) >> t & 1 for t in range(b)] + [max(-int(v), 0) >> t & 1 for t in range(b)] for v in x]
        with open(rec / f"input_{k}.csv", "w") as f:
            f.writelines(",".join(map(str, r)) + "\n" for r in d)
        ones.append(float(np.mean(d)))
    return bits, ones


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--neurosim", required=True, help="checkout of DNN_NeuroSim_V1.3")
    ap.add_argument("--smoke", action="store_true", help="the first two cases only")
    a = ap.parse_args()
    source = Path(a.neurosim).resolve() / "Inference_pytorch" / "NeuroSIM"
    commit = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    assert commit == C.NEUROSIM_COMMIT, f"NeuroSim at {commit}, the plan names {C.NEUROSIM_COMMIT}"
    changed = subprocess.run(["git", "-C", str(source), "status", "--porcelain", "."], capture_output=True, text=True).stdout
    assert not changed.strip(), "the NeuroSim checkout has local changes"
    run_dir, stamp = runs.new_run("E10.1", "_smoke" if a.smoke else "")
    log = runs.get_logger("E10.1", stamp)
    log.info(f"E10.1 run {stamp}: the array in NeuroSim with one copy of the matrix")
    rows, raw, per_input, logs = [], [], [], runs.ROOT / "logs" / "E10.1"
    logs.mkdir(parents=True, exist_ok=True)
    for k, case in enumerate(C.CASES[:2] if a.smoke else C.CASES):
        name, transform, n, q, presentation, digits, law, single, cell_bits, cell = case
        root = runs.ROOT / "build" / "E10.1" / f"case_{k:02d}"
        shutil.rmtree(root, ignore_errors=True)
        shutil.copytree(source, root / "NeuroSIM")
        bits, ones = write_layer(case, root)
        adc = bit_len(n * ((1 << cell_bits) - 1))
        sub = max(n, C.SMALLEST_SUBARRAY)                                    # subarrays of sub x sub cells
        r_on = C.R_ON[cell]
        settings = {**C.COMMON, "cellBit": str(cell_bits), "numRowSubArray": str(sub), "numColSubArray": str(sub),
                    "levelOutput": str(2 ** adc), "resistanceOn": f"{r_on:.6g}",
                    "resistanceOff": f"{r_on * C.OFF_OVER_ON:.6g}"}
        p = root / "NeuroSIM" / "Param.cpp"
        text = p.read_bytes().decode()
        for key, v in settings.items():
            text = set_param(text, key, v)
        p.write_bytes(text.encode())
        edit(root / "NeuroSIM" / "ProcessingUnit.cpp", AREA)
        edit(root / "NeuroSIM" / "SubArray.cpp", SHIFT_ADD)
        edit(root / "NeuroSIM" / "HTree.cpp", HTREE)
        if single:
            one_copy(root / "NeuroSIM")
        make = subprocess.run(["make", "-j2"], cwd=root / "NeuroSIM", capture_output=True, text=True)
        assert make.returncode == 0, make.stderr[-2000:]
        values, text_log = [], []
        for i in range(C.INPUTS):
            out = subprocess.run(["./NeuroSIM/main", "./NeuroSIM/NetWork.csv", str(bits), str(digits), "./layer/weight.csv",
                                  f"./layer/input_{i}.csv"], cwd=root, capture_output=True, text=True)
            assert out.returncode == 0 and "Error" not in out.stdout and "ERROR" not in out.stdout, \
                (out.stdout + out.stderr)[-2000:]
            text_log.append(f"======== input {i} ========\n{out.stdout}")
            values.append({key: float(re.search(pat, out.stdout).group(1)) for key, pat in FIELDS.items()})
        (logs / f"neurosim_{stamp}_case_{k:02d}.log").write_text("".join(text_log), encoding="utf-8")
        log.info(f"case {k:02d}: NeuroSim given {bits} weight bits and {digits} input digits, {C.INPUTS} inputs")
        for key in FIELDS:                                   # all but the energies is the same for every input
            if key not in ENERGIES:
                assert len({x[key] for x in values}) == 1, (name, key)
        per_input.append([{key: x[key] for key in ENERGIES} for x in values])
        v = dict(values[0])
        for key in ENERGIES:
            v[key] = float(np.mean([x[key] for x in values]))
        e = [x["energy_pJ"] / 1e3 for x in values]
        slices = -(-bits // cell_bits)
        conversions = n * slices * digits
        tile = int(re.search(r"Desired Conventional Mapped Tile Storage Size: (\d+)x", text_log[0]).group(1))
        placed = int(v["tiles"]) * (tile // sub) ** 2                       # subarrays in the tiles
        # subarrays that hold the matrix: n rows, n x slices columns, in every copy
        used = -(-n // sub) * -(-(n * slices) // sub) * (1 if single else int(v["copies"]))
        raw.append({"energy_nJ": v["energy_pJ"] / 1e3, "adc_nJ": v["adc_energy_pJ"] / 1e3,
                    "accumulation_nJ": v["accumulation_energy_pJ"] / 1e3, "other_nJ": v["other_energy_pJ"] / 1e3,
                    "latency_ns": v["latency_ns"], "conversions": conversions,
                    "compute_ns": v["adc_latency_ns"] + v["accumulation_latency_ns"],
                    "area_mm2": used * v["subarray_area_um2"] / 1e6})
        rows.append({"case": name, "points": n, "q": q, "presentation": presentation, "law": law, "cell": cell,
                     "r_on_ohm": f"{r_on:.6g}", "weight_bits": bits, "cell_bits": cell_bits, "slices": slices,
                     "subarray": f"{sub}x{sub}", "input_digits": digits, "converter_bits": adc, "one_copy": single,
                     "copies": int(v["copies"]), "tiles": int(v["tiles"]), "conversions": conversions,
                     "ones_in_input": f"{np.mean(ones):.4f}", "subarrays_placed": placed, "subarrays_used": used,
                     "chip_area_mm2": f"{v['chip_area_um2'] / 1e6:.4g}",
                     "subarray_area_mm2": f"{v['subarray_area_um2'] / 1e6:.4g}",
                     "used_subarrays_area_mm2": f"{used * v['subarray_area_um2'] / 1e6:.4g}",
                     "outside_subarrays_area_mm2": f"{(v['chip_area_um2'] - placed * v['subarray_area_um2']) / 1e6:.4g}",
                     "tile_cell_array_area_mm2": f"{v['array_area_um2'] / 1e6:.4g}",
                     "tile_converter_area_mm2": f"{v['converter_area_um2'] / 1e6:.4g}",
                     "tile_accumulation_area_mm2": f"{v['accumulation_area_um2'] / 1e6:.4g}",
                     "clock_ns": f"{v['clock_ns']:.4g}", "latency_ns": f"{v['latency_ns']:.5g}",
                     "adc_latency_ns": f"{v['adc_latency_ns']:.5g}",
                     "accumulation_latency_ns": f"{v['accumulation_latency_ns']:.5g}",
                     "other_latency_ns": f"{v['other_latency_ns']:.5g}",
                     "buffer_latency_ns": f"{v['buffer_latency_ns']:.5g}", "ic_latency_ns": f"{v['ic_latency_ns']:.5g}",
                     "energy_nJ": f"{v['energy_pJ'] / 1e3:.5g}", "energy_min_nJ": f"{min(e):.5g}",
                     "energy_max_nJ": f"{max(e):.5g}", "adc_energy_nJ": f"{v['adc_energy_pJ'] / 1e3:.5g}",
                     "accumulation_energy_nJ": f"{v['accumulation_energy_pJ'] / 1e3:.5g}",
                     "other_energy_nJ": f"{v['other_energy_pJ'] / 1e3:.5g}",
                     "pJ_per_conversion": f"{v['energy_pJ'] / conversions:.4g}",
                     "adc_pJ_per_conversion": f"{v['adc_energy_pJ'] / conversions:.4g}",
                     "adc_fJ_per_conversion_step": f"{v['adc_energy_pJ'] / conversions / 2 ** adc * 1e3:.4g}",
                     "leakage_uW": f"{v['leakage_uW']:.6g}",
                     "leakage_over_latency_nJ": f"{v['leakage_uW'] * v['latency_ns'] * 1e-6:.4g}",
                     "settings": " ".join(f"{key}={val}" for key, val in settings.items())})
        log.info(f"{name}: {rows[-1]['energy_nJ']} nJ ({rows[-1]['energy_min_nJ']} to {rows[-1]['energy_max_nJ']}), "
                 f"{rows[-1]['latency_ns']} ns, subarrays {rows[-1]['used_subarrays_area_mm2']} mm2")
    report.table(run_dir, "array", rows, log)
    whole = []
    for case, r, x in zip(C.CASES, rows, raw):                   # from the values of the logs, not the rounded table
        arrays, runs_each = C.PER_TRANSFORM[case[1]]
        whole.append({"case": r["case"], "arrays": arrays, "runs_per_array": runs_each,
                      "energy_per_transform_nJ": f"{arrays * runs_each * x['energy_nJ']:.5g}",
                      "adc_per_transform_nJ": f"{arrays * runs_each * x['adc_nJ']:.5g}",
                      "accumulation_per_transform_nJ": f"{arrays * runs_each * x['accumulation_nJ']:.5g}",
                      "other_per_transform_nJ": f"{arrays * runs_each * x['other_nJ']:.5g}",
                      "time_per_transform_ns": f"{runs_each * x['latency_ns']:.5g}",
                      "converters_and_accumulation_ns": f"{runs_each * x['compute_ns']:.5g}",
                      "latency_of_a_transform_ns": f"{arrays * runs_each * x['latency_ns']:.5g}",
                      "conversions_per_transform": arrays * runs_each * x["conversions"],
                      "used_subarrays_area_mm2": f"{arrays * x['area_mm2']:.4g}"})
    report.table(run_dir, "per_transform", whole, log)
    # G1: one copy and the copies of NeuroSim's floorplan convert the same partial sums of the same inputs:
    # every energy that NeuroSim prints is the same, input by input
    g1 = per_input[0] == per_input[1]
    log.info(f"G1_one_copy_takes_the_energy_of_the_copies: {'PASS' if g1 else 'FAIL'}")
    files = [HERE / "E10_1_config.py", HERE / "E10_1_array.py"] + sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper()}, files,
                     {"gates": {"G1_one_copy_takes_the_energy_of_the_copies": g1}})
    log.info("done")


if __name__ == "__main__":
    main()
