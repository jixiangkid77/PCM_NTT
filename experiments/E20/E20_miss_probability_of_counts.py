"""E20: miss probability with the measured number of events and with a Poisson number of the same mean.

P(S = 0) = (1/q) sum_u G(phi(u)), G the generating function of the number of events and phi
the characteristic sum of the mass of E6.4 pooled over the times.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402


def main():
    run_dir, log = report.start("E20", "miss probability of the measured counts")
    d = json.loads((report.latest("E6.4") / "quantities.json").read_text())
    q, mass = d["meta"]["q"], np.zeros(d["meta"]["q"])
    for v, c in d["value_freq"]:
        mass[v] += c
    phi = np.fft.fft(mass / mass.sum())

    def miss(pmf):
        """P(S = 0 | K >= 1) for the probabilities pmf[k]."""
        p = float(np.real(sum(pk * phi ** k for k, pk in enumerate(pmf) if pk > 0).sum())) / q
        return max(0.0, round((p - pmf[0]) / (1 - pmf[0]), 15)) if pmf[0] < 1 else float("nan")

    rows = []
    for r in d["per_time"]:
        lam = r["meanK"]
        if lam == 0:
            continue
        counts = np.zeros(max(k for k, _ in r["K_hist"]) + 1)
        for k, c in r["K_hist"]:
            counts[k] = c
        top = max(len(counts), int(lam + 12 * math.sqrt(lam)) + 12)
        poisson = np.array([math.exp(-lam + k * math.log(lam) - math.lgamma(k + 1)) for k in range(top)])
        a, b = miss(counts / counts.sum()), miss(poisson)
        rows.append({"time_t0": r["t"], "mean_K": f"{lam:.3f}", "variance_over_mean": f"{r['varK'] / lam:.3f}",
                     "miss_measured_K": f"{a:.3e}", "miss_poisson_K": f"{b:.3e}"})
    report.table(run_dir, "miss", rows, log)
    log.info(f"1/q = {1 / q:.3e}")
    report.finish(run_dir, log, {"measured": report.latest("E6.4").name}, __file__)


if __name__ == "__main__":
    main()
