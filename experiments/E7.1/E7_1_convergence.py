"""E7.1: the number of events after which the miss probability is 1/q, and wrong repairs.

Part A, for every storage geometry at q = 7681 and for the moduli of the lattice standards:
q P(K) from the characteristic sums, and the smallest K from which |q P(K) - 1| stays below a
tolerance. Part B: how often three or more wrong coefficients look like a single one, exact for
three coefficients and simulated for more, with and without a test of the repair value.

Usage:  python experiments/E7.1/E7_1_convergence.py [--smoke]
"""
import argparse
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
import E7_1_config as C  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet, exponents  # noqa: E402
from pcm_ntt.checker import Checker  # noqa: E402
from pcm_ntt.stats import exact_interval  # noqa: E402
from pcm_ntt.transform import find_nth_root_of_unity  # noqa: E402


# ------------------------------------------------------------------ part A
def char_sum(q, values, mass):
    """phi(u) for u = 1, ..., (q - 1)/2 of a symmetric mass given on one of each pair +-a."""
    u, phi = np.arange(1, (q + 1) // 2), 0.0
    for a, p in zip(values, mass):
        phi = phi + p * np.cos(2 * np.pi * (u * int(a) % q) / q)
    return phi


def excess(phi, k_max):
    """q P(K) - 1 for K = 1, ..., k_max."""
    out, p = np.empty(k_max), np.ones_like(phi)
    for k in range(k_max):
        p = p * phi
        out[k] = 2 * p.sum()
    return out


def settled(x, tol):
    """Smallest K from which |x| stays at or below tol."""
    bad = np.nonzero(np.abs(x) > tol)[0]
    k = int(bad[-1]) + 2 if len(bad) else 1
    assert k < len(x), "K_MAX too small"
    return k


def poisson_settled(phi, tol):
    """Smallest mean of a Poisson K from which q P(S = 0 | K >= 1) - 1 stays at or below tol."""
    def value(lam):
        p0 = math.exp(-lam)
        return (2 * np.exp(lam * (phi - 1)).sum() + 1 - p0 * (len(phi) * 2 + 1)) / (1 - p0) - 1
    lo, hi = 1e-3, 4.0
    while abs(value(hi)) > tol or abs(value(1.3 * hi)) > tol:
        lo, hi = hi, 1.5 * hi
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if abs(value(mid)) > tol else (lo, mid)
    return hi


def convergence_row(name, q, cell, dac):
    e = exponents(cell, dac, q)
    pos = sorted({pow(2, k, q) for k in e})
    size = len(alphabet(cell, dac, q))
    assert size == 2 * len(pos)
    phi = char_sum(q, pos, np.full(len(pos), 1 / len(pos)))
    x, top = excess(phi, C.K_MAX), float(np.abs(phi).max())
    row = {"modulus": name, "q": q, "cell_bits": cell, "dac_bits": dac, "alphabet": size, "q_over_A": f"{q / size:.1f}",
           "largest_phi": f"{top:.4f}"}
    for tol in C.TOLERANCES:
        row[f"K_within_{tol:.0%}"] = settled(x, tol)
        row[f"bound_{tol:.0%}"] = math.ceil(math.log((q - 1) / tol) / -math.log(top))
        assert row[f"bound_{tol:.0%}"] <= C.K_MAX              # beyond the bound no K can leave the tolerance
        row[f"mean_K_within_{tol:.0%}"] = f"{poisson_settled(phi, tol):.1f}"
    row.update({f"qP_{k}": f"{max(round(x[k - 1] + 1, 9), 0) + 0.0:.4g}" for k in C.K_SHOWN})
    return row


def settled_mean(phi, tol, dispersion):
    """Smallest mean of K from which q P(S = 0 | K >= 1) - 1 stays within tol.

    phi: phi(u) for every u != 0 (complex: the mass need not be symmetric). K is Poisson for
    dispersion 1, otherwise negative binomial with variance = dispersion x mean.
    """
    q = len(phi) + 1

    def pgf(z, lam):
        if dispersion == 1:
            return np.exp(lam * (z - 1))
        return np.exp(-lam / (dispersion - 1) * np.log(1 + (dispersion - 1) * (1 - z)))

    def value(lam):
        p0 = float(pgf(np.zeros(1), lam)[0].real)
        return (pgf(phi, lam).real.sum() + 1 - q * p0) / (1 - p0) - 1
    lo, hi = 1e-3, 4.0
    while abs(value(hi)) > tol or abs(value(1.3 * hi)) > tol:
        lo, hi = hi, 1.5 * hi
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if abs(value(mid)) > tol else (lo, mid)
    return hi


def mass_rows(A, masses):
    """Part A for a mass on A that need not be uniform or symmetric (2-bit cells, 1-bit digits)."""
    rows = []
    for name, mass in masses:
        m = np.zeros(C.Q)
        m[A] = mass
        phi = np.fft.fft(m)[1:]
        x = np.array([(phi ** k).real.sum() for k in range(1, C.K_MAX + 1)])
        top = float(np.abs(phi).max())
        for dispersion in C.DISPERSIONS:
            row = {"mass": name, "values_with_mass": int((mass > 0).sum()), "variance_over_mean_of_K": dispersion,
                   "largest_phi": f"{top:.4f}"}
            for tol in C.TOLERANCES:
                row[f"K_within_{tol:.0%}"] = settled(x, tol)
                row[f"bound_{tol:.0%}"] = math.ceil(math.log((C.Q - 1) / tol) / -math.log(top))
                row[f"mean_K_within_{tol:.0%}"] = f"{settled_mean(phi, tol, dispersion):.1f}"
            rows.append(row)
    return rows


# ------------------------------------------------------------------ part B
def three_wrong(chk, A, mass):
    """Exact share of the outputs with three wrong coefficients that pass as a single error.

    A wrong repair (value v at coordinate k) of errors a, b, c at i, j, l means that the errors
    (a, b, c, -v) have three zero syndromes. The null vector n of the four columns is unique up
    to a factor, so the errors are t n for some t. A shift of all coordinates scales the columns:
    k = 0 stands for all k. Returns the shares without and with the test that v lies in A.
    """
    q, z = chk.q, chk.root
    weight, inA = np.zeros(q), np.zeros(q, dtype=bool)
    weight[A], inA[A] = mass, True
    total = tested = 0.0
    i = np.arange(1, C.N)
    for a in i[:-2]:
        j, l = np.triu_indices(C.N - 1 - a, 1)
        j, l = j + a + 1, l + a + 1
        Z = [np.full(len(j), z[0]), np.full(len(j), z[a]), z[j], z[l]]
        n = []
        for m in range(4):
            p = np.ones(len(j), dtype=np.int64)
            for o in range(4):
                if o != m:
                    p = p * ((Z[m] - Z[o]) % q) % q
            n.append(chk.inv[p])
        r1, r2, r3 = (n[m] * chk.inv[n[1]] % q for m in (2, 3, 0))
        for t in A:
            p = weight[t] * weight[t * r1 % q] * weight[t * r2 % q]
            total += p.sum()
            tested += (p * inA[(q - t * r3 % q) % q]).sum()          # the decoder knows A, not the measured support
    triples = math.comb(C.N, 3)
    return total * C.N / triples, tested * C.N / triples


def many_wrong(chk, A, rng):
    """Simulated share for more wrong coefficients with values of A."""
    rows, q = [], chk.q
    inA = np.zeros(q, dtype=bool)
    inA[A] = True
    expected = C.N * (q - 1) / q ** 3                        # one error of any value at any coordinate
    for w in C.WEIGHTS:
        wrong = tested = silent = n = 0
        while n < C.SAMPLES:
            idx = rng.integers(0, C.N, (w, C.CHUNK), dtype=np.int32)
            s = np.sort(idx, axis=0)
            idx = idx[:, (s[1:] != s[:-1]).all(axis=0)]                # coordinates distinct
            v = A[rng.integers(0, len(A), idx.shape)]
            s0, s1, s2 = (np.sum(v * chk.C[r][idx] % q, axis=0) % q for r in range(3))
            silent += int(((s0 == 0) & (s1 == 0) & (s2 == 0)).sum())
            c = np.nonzero((s0 != 0) & (s0 * s2 % q == s1 * s1 % q))[0]
            c = c[chk.where[s1[c] * chk.inv[s0[c]] % q] >= 0]
            wrong += len(c)
            tested += int(inA[s0[c]].sum())
            n += idx.shape[1]
        lo, hi = exact_interval(wrong, n)
        tlo, thi = exact_interval(tested, n)
        rows.append({"wrong_coefficients": w, "outputs": n, "repaired_wrongly": wrong, "share": f"{wrong / n:.3e}",
                     "standard_error": f"{math.sqrt(wrong) / n:.1e}", "over_uniform_syndromes": f"{wrong / n / expected:.3f}",
                     "lo": f"{lo / expected:.3f}", "hi": f"{hi / expected:.3f}", "with_value_test": tested,
                     "share_with_value_test": f"{tested / n:.2e}",
                     "with_value_test_over_N_A_over_q3": f"{tested / n / (C.N * len(A) / q ** 3):.2f}",
                     "value_test_lo": f"{tlo / (C.N * len(A) / q ** 3):.2f}", "value_test_hi": f"{thi / (C.N * len(A) / q ** 3):.2f}",
                     "silent": silent, "silent_upper_limit": f"{exact_interval(silent, n)[1]:.1e}"})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    if ap.parse_args().smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
        run_dir, stamp = runs.new_run("E7.1", "_smoke")
    else:
        run_dir, stamp = runs.new_run("E7.1")
    log = runs.get_logger("E7.1", stamp)
    log.info(f"E7.1 run {stamp}: convergence and wrong repairs")
    geometries = [convergence_row("this work", C.Q, c, d) for c, d in C.GEOMETRIES]
    moduli = [convergence_row(n, q, 2, 1) for n, q in C.MODULI]
    report.table(run_dir, "geometries", geometries, log)
    report.table(run_dir, "moduli", moduli, log)

    chk, A = Checker(C.N, C.Q, find_nth_root_of_unity(C.N, C.Q)), alphabet(2, 1, C.Q)
    freq = dict(json.loads((report.latest("E6.4") / "quantities.json").read_text())["value_freq"])
    measured = np.array([freq.get(int(a), 0) for a in A], dtype=float)
    rows, exact = [], {}
    for name, mass in (("uniform", np.full(len(A), 1 / len(A))), ("measured", measured / measured.sum())):
        p, tested = exact[name] = three_wrong(chk, A, mass)
        rows.append({"mass": name, "share": f"{p:.4e}", "in_units_of_N_over_q2": f"{p * C.Q ** 2 / C.N:.3f}",
                     "with_value_test": f"{tested:.4e}", "reduction": f"{1 - tested / p:.4f}"})
    report.table(run_dir, "three_wrong", rows, log)
    log.info(f"values of A without measured mass: {', '.join(str(int(a)) for a in A[measured == 0])}")
    masses = mass_rows(A, [("uniform", np.full(len(A), 1 / len(A))), ("measured", measured / measured.sum())])
    report.table(run_dir, "masses", masses, log)
    log.info(f"N/q^2 = {C.N / C.Q ** 2:.4e}; with the value test N |A| / q^3 = {C.N * len(A) / C.Q ** 3:.4e}")
    many = many_wrong(chk, A, np.random.default_rng(C.SEED))
    report.table(run_dir, "many_wrong", many, log)
    # the patterns of three values of A taken as one error, counted exactly in E0.1; a silent
    # quadruple gives four triples taken as one error with a value in A
    e01 = report.latest("E0.1")
    with open(e01 / "limits.csv", encoding="utf-8") as f:
        ref = [x for x in csv.DictReader(f) if x["transforms"] == "cyclic, negacyclic"][0]
    triples = math.comb(C.N, 3) * len(A) ** 3
    uniform = exact["uniform"]
    gates = {"G1_bound_holds": all(int(row[f"K_within_{t:.0%}"]) <= int(row[f"bound_{t:.0%}"])
                                   for row in geometries + moduli + masses for t in C.TOLERANCES),
             "G2_exact_share_equals_the_count": round(uniform[0] * triples) == int(ref["taken_as_single"])
             and round(uniform[1] * triples) == 4 * int(ref["silent"]),
             "G3_no_silent_output": all(row["silent"] == 0 for row in many)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / "E7_1_config.py", HERE / "E7_1_convergence.py"] + sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files,
                     {"measured_mass": report.latest("E6.4").name, "counts_of": f"E0.1 {e01.name}", "gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
