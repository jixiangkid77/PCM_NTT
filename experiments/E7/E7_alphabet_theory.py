"""E7: the probability that K contributions of the alphabet add up to 0 mod q.

With phi(u) the characteristic sum of the mass on A, P(K) = (1/q) sum_u phi(u)^K. The closed
form is compared with simulation for a fixed K, for two events with correlated signs and for
a Poisson number of events, and evaluated for sixteen storage geometries.
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pcm_ntt import report  # noqa: E402
from pcm_ntt.alphabet import alphabet, exponents  # noqa: E402

Q, MC, SEED = 7681, 400000, 20260730


def char_sum(values, mass=None):
    h = np.zeros(Q)
    values = np.asarray(values, dtype=np.int64) % Q
    p = np.full(len(values), 1 / len(values)) if mass is None else np.asarray(mass, float) / np.sum(mass)
    np.add.at(h, values, p)
    return np.conj(np.fft.fft(h))


def p_zero(expectation):
    return float(np.real(np.sum(expectation)) / Q)


def main():
    run_dir, log = report.start("E7", "miss probability on the alphabet")
    rng = np.random.default_rng(SEED)
    A = alphabet(2, 1, Q)
    pos = np.array(sorted({pow(2, e, Q) for e in exponents(2, 1, Q)}), dtype=np.int64)
    phi, psi = char_sum(A), char_sum(pos)
    log.info(f"|A| = {len(A)}, largest |phi(u)| for u != 0: {np.abs(phi[1:]).max():.6f}")

    rows = []
    for K in (1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 64):
        p = p_zero(phi ** K)
        sim = f"{np.mean(rng.choice(A, size=(MC, K)).sum(1) % Q == 0):.6f}" if K <= 8 else ""
        rows.append({"K": K, "closed_form": f"{abs(p):.8f}", "in_units_of_1_over_q": f"{abs(p) * Q:.2f}",
                     "simulation": sim})
    report.table(run_dir, "fixed_K", rows, log)

    rows = []
    for rho in (1.0, 0.5, 0.25, 0.0, -0.25, -0.5, -1.0):
        p = p_zero((1 + rho) / 2 * np.real(psi ** 2) + (1 - rho) / 2 * np.abs(psi) ** 2)
        m1, m2 = rng.choice(pos, MC), rng.choice(pos, MC)
        s1 = rng.choice([1, -1], MC)
        s2 = np.where(rng.random(MC) < (1 + rho) / 2, s1, -s1)
        rows.append({"sign_correlation": rho, "closed_form": f"{abs(p):.6f}",
                     "simulation": f"{np.mean((m1 * s1 + m2 * s2) % Q == 0):.6f}"})
    report.table(run_dir, "two_events_correlated", rows, log)

    rows = []
    for lam in (0.5, 1.0, 2.0, 4.0, 8.0):
        p0 = float(np.exp(-lam))
        p = (p_zero(np.exp(lam * (phi - 1))) - p0) / (1 - p0)
        K = rng.poisson(lam, MC)
        S = np.zeros(MC, np.int64)
        for k in range(1, int(K.max()) + 1):
            m = K >= k
            S[m] = (S[m] + rng.choice(A, size=int(m.sum()))) % Q
        rows.append({"mean_K": lam, "closed_form": f"{p:.8f}", "in_units_of_1_over_q": f"{p * Q:.1f}",
                     "simulation": f"{np.mean(S[K >= 1] == 0):.6f}"})
    report.table(run_dir, "poisson_K", rows, log)

    freq = json.loads((report.latest("E6.4") / "quantities.json").read_text())["value_freq"]
    pm = char_sum([v for v, _ in freq], [c for _, c in freq])
    report.table(run_dir, "measured_mass", [
        {"K": K, "closed_form": f"{p_zero(pm ** K):.8f}", "in_units_of_1_over_q": f"{p_zero(pm ** K) * Q:.1f}"}
        for K in (2, 3, 4)], log)

    rows = []
    for cb in (1, 2, 3, 4):
        for db in (1, 2, 4, 8):
            a, e = alphabet(cb, db, Q), exponents(cb, db, Q)
            rows.append({"cell_bits": cb, "dac_bits": db, "gcd": int(np.gcd(cb, db)), "exponents": len(e),
                         "largest_exponent": max(e), "alphabet": len(a), "P_K_2": f"{1 / len(a):.6f}",
                         "in_units_of_1_over_q": f"{Q / len(a):.1f}",
                         "largest_phi": f"{np.abs(char_sum(a)[1:]).max():.4f}"})
    report.table(run_dir, "geometries", rows, log)
    report.finish(run_dir, log, {"Q": Q, "MC": MC, "SEED": SEED, "measured": report.latest("E6.4").name}, __file__)


if __name__ == "__main__":
    main()
