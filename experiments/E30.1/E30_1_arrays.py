"""The arrays of the codes in NeuroSim, with the setting, the changes of the source and the inputs of E10.1."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "E10.1")]
import E10_1_array as N  # noqa: E402
import E10_1_config as NC  # noqa: E402
import E30_1_config as C  # noqa: E402
from pcm_ntt import runs  # noqa: E402
from pcm_ntt.transform import bit_len, ntt_matrix, stage_matrix  # noqa: E402


def write_layer(M, factor, key, root):
    """The network table, the weights factor x M and the inputs of E10.1 (`write_layer` there, factor 1)."""
    n, bits = len(M), bit_len(factor * (C.Q - 1))
    (root / "NeuroSIM" / "NetWork.csv").write_text(f"1,1,{n},1,1,{n},0,1\n")
    rec = root / "layer"
    rec.mkdir()
    half = 2 ** (bits - 1)                                      # NeuroSim stores round(2^(b-1) (f + 1))
    with open(rec / "weight.csv", "w") as f:
        for j in range(n):
            f.write(",".join(f"{factor * M[i, j] / half - 1:.9f}" for i in range(n)) + "\n")
    for k in range(NC.INPUTS):
        x = np.random.default_rng([NC.SEED, key, k]).integers(0, C.Q, n)
        (rec / f"input_{k}.csv").write_text("".join(",".join(str(int(v) >> b & 1) for b in range(13)) + "\n" for v in x))
    return bits


IC = r"Chip ic readDynamicEnergy is: (\S+)pJ"
# the shift-adds over the digits per read as the quotient itself: E10.1 takes its ceiling, 2 for 7 slices and 1 for 9 and 10
QUOTIENT = [(old, "((double)numColMuxed/numCellPerSynapse)", times) for old, _, times in N.SHIFT_ADD]


def array(name, part, factor, source, stamp, log, shift_add=N.SHIFT_ADD):
    """One array in NeuroSim: mean energy over the inputs, its parts, latency, clock and area."""
    n, cell_bits = C.PARTS[part]["rows"], C.PARTS[part]["bits"]
    M = ntt_matrix(n, C.Q, C.OMEGA) if n == C.N else stage_matrix(n, C.Q, C.OMEGA, C.N)
    root = runs.ROOT / "build" / "E30.1" / re.sub(r"\W+", "_", name)
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(source, root / "NeuroSIM")
    key = next(i for i, c in enumerate(NC.CASES) if c[1] == ("7681" if n == C.N else f"7681/{n}"))      # the inputs of E10.1
    bits = write_layer(M, factor, key, root)
    adc, r = bit_len(n * ((1 << cell_bits) - 1)), NC.R_ON["pcmlike"]
    settings = {**NC.COMMON, "cellBit": str(cell_bits), "numRowSubArray": str(n), "numColSubArray": str(n),
                "levelOutput": str(2 ** adc), "resistanceOn": f"{r:.6g}", "resistanceOff": f"{r * NC.OFF_OVER_ON:.6g}"}
    p = root / "NeuroSIM" / "Param.cpp"
    text = p.read_bytes().decode()
    for k, v in settings.items():
        text = N.set_param(text, k, v)
    p.write_bytes(text.encode())
    for file, changes in (("ProcessingUnit.cpp", N.AREA), ("SubArray.cpp", shift_add), ("HTree.cpp", N.HTREE)):
        N.edit(root / "NeuroSIM" / file, changes)
    N.one_copy(root / "NeuroSIM")
    make = subprocess.run(["make", "-j2"], cwd=root / "NeuroSIM", capture_output=True, text=True)
    assert make.returncode == 0, make.stderr[-2000:]
    values, texts = [], []
    for i in range(NC.INPUTS):
        out = subprocess.run(["./NeuroSIM/main", "./NeuroSIM/NetWork.csv", str(bits), "13", "./layer/weight.csv",
                              f"./layer/input_{i}.csv"], cwd=root, capture_output=True, text=True)
        assert out.returncode == 0 and "Error" not in out.stdout and "ERROR" not in out.stdout, (out.stdout + out.stderr)[-2000:]
        texts.append(f"======== input {i} ========\n{out.stdout}")
        fields = N.FIELDS | {"ic_energy_pJ": IC}
        values.append({k: float(re.search(pat, out.stdout).group(1)) for k, pat in fields.items()})
    for k in values[0]:                                         # all but the energies is the same for every input
        assert k in (*N.ENERGIES, "ic_energy_pJ") or len({v[k] for v in values}) == 1, (name, k)
    logs = runs.ROOT / "logs" / "E30.1"
    (logs / f"neurosim_{stamp}_{root.name}.log").write_text("".join(texts), encoding="utf-8")
    mean = {k: float(np.mean([v[k] for v in values])) for k in values[0]}
    slices = -(-bits // cell_bits)
    each = 32 if part == "B" else 1                             # sub-transforms of a transform in two stages
    row = {"array": name, "part": part, "rows": n, "bits_per_cell": cell_bits, "factor": factor, "weight_bits": bits,
           "slices": slices, "conversions": n * slices * 13, "energy_nJ": f"{mean['energy_pJ'] / 1e3:.5g}",
           "energy_min_nJ": f"{min(v['energy_pJ'] for v in values) / 1e3:.5g}",
           "energy_max_nJ": f"{max(v['energy_pJ'] for v in values) / 1e3:.5g}",
           "adc_energy_nJ": f"{mean['adc_energy_pJ'] / 1e3:.5g}",
           "accumulation_energy_nJ": f"{mean['accumulation_energy_pJ'] / 1e3:.5g}",
           "other_energy_nJ": f"{mean['other_energy_pJ'] / 1e3:.5g}",
           "of_that_interconnect_nJ": f"{mean['ic_energy_pJ'] / 1e3:.5g}", "tiles": int(mean["tiles"]),
           "leakage_over_a_product_nJ": f"{mean['leakage_uW'] * mean['latency_ns'] / 1e6:.4g}", "latency_ns": f"{mean['latency_ns']:.5g}",
           "clock_ns": f"{mean['clock_ns']:.4g}", "used_subarrays_area_mm2": f"{slices * mean['subarray_area_um2'] / 1e6:.4g}",
           "energy_per_transform_nJ": f"{each * mean['energy_pJ'] / 1e3:.5g}"}
    log.info(f"array {row}")
    return row


def arrays(codes, source, stamp, log):
    """The plain array and the arrays of the codes of both parts; codes: part -> the codes of E30."""
    source = Path(source).resolve() / "Inference_pytorch" / "NeuroSIM"
    commit = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    assert commit == NC.NEUROSIM_COMMIT, f"NeuroSim at {commit}, the plan names {NC.NEUROSIM_COMMIT}"
    changed = subprocess.run(["git", "-C", str(source), "status", "--porcelain", "."], capture_output=True, text=True).stdout
    assert not changed.strip(), "the NeuroSim checkout has local changes"
    rows, quotient = [], []

    def one(name, part, factor):
        rows.append(array(name, part, factor, source, stamp, log))
        quotient.append(array(f"{name}, quotient", part, factor, source, stamp, log, QUOTIENT))
    for part in C.PARTS:
        one(f"plain, part {part}", part, 1)
        for family in C.FAMILIES:
            code = codes[part][family]
            name = f"A = {code.A}" + (f", B = {code.B}" if code.B > 1 else "") + f", part {part}"
            one(name, part, code.A * code.B)
            assert int(rows[-1]["slices"]) == code.slices
    for r, other in zip(rows, quotient):
        r["energy_with_the_quotient_nJ"] = other["energy_nJ"]
        plain = next(p for p in rows if p["part"] == r["part"])
        r["over_plain"] = f"{float(r['energy_nJ']) / float(plain['energy_nJ']):.4f}"
        r["conversions_over_plain"] = f"{r['conversions'] / plain['conversions']:.4f}"
    return rows
