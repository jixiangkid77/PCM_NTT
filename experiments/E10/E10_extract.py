"""E10, second step: area, latency and energy of the array from the simulator outputs."""
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report, runs  # noqa: E402

N, SLICES, DIGITS, ADC_BITS = 256, 7, 13, 10
FIELDS = {
    "chip_area_mm2": r"Total Chip Area:\s*(\S+)\s*mm\^2", "array_area_mm2": r"Array Area:\s*(\S+)\s*mm\^2",
    "converter_area_mm2": r"ADC Area:\s*(\S+)\s*mm\^2",
    "accumulation_area_mm2": r"Accumulation Area:\s*(\S+)\s*mm\^2",
    "read_latency_ns": r"Chip layer-by-layer readLatency \(per image\) is:\s*(\S+)ns",
    "buffer_latency_ns": r"Chip buffer readLatency is:\s*(\S+)ns",
    "read_energy_pJ": r"Chip total readDynamicEnergy is:\s*(\S+)pJ",
    "converter_energy_pJ": r"ADC .*readDynamicEnergy is :\s*(\S+)pJ",
    "accumulation_energy_pJ": r"Accumulation Circuits.*readDynamicEnergy is :\s*(\S+)pJ",
    "other_energy_pJ": r"Other Peripheries.*readDynamicEnergy is :\s*(\S+)pJ"}


def main():
    run_dir, log = report.start("E10", "area, latency and energy of the array")
    conversions, columns = N * SLICES * DIGITS, {}
    for name in ("flash", "sar"):
        text = (runs.ROOT / "logs" / "E10" / f"neurosim_{name}.log").read_text()
        v = {k: float(re.search("^-* ?" + p, text, re.M).group(1)) for k, p in FIELDS.items()}
        v["converter_share_of_energy"] = round(v["converter_energy_pJ"] / v["read_energy_pJ"], 4)
        v["energy_per_conversion_pJ"] = round(v["converter_energy_pJ"] / conversions, 2)
        v["fJ_per_conversion_step"] = round(v["converter_energy_pJ"] / conversions / 2 ** ADC_BITS * 1e3, 2)
        columns[name] = v
    log.info(f"{conversions} conversions per transform")
    report.table(run_dir, "array", [{"quantity": k, **{n: columns[n][k] for n in columns}}
                                    for k in columns["sar"]], log)
    report.finish(run_dir, log, {"conversions": conversions}, __file__)


if __name__ == "__main__":
    main()
