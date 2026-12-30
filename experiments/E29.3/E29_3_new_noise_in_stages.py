"""E29.3: how do the transforms in stages of small arrays come out when the read noise is new at every conversion?

E29 and E29.2 draw the read noise of a cell once and keep it, and their calibration of every line knows
that draw. Here the cells, their programming and their drift are the same, but every conversion has noise
of its own, and a line is calibrated either from its cells without noise or from one read whose noise does
not come back. Every sub-transform is checked as before, with three references and with four (rule 7).

Usage:  python experiments/E29.3/E29_3_new_noise_in_stages.py [--smoke] [--resume RUN]
"""
import argparse
import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)] + [str(HERE.parent / d) for d in ("E29.2", "E29", "E28", "E27.1", "E31.1", "E31", "E25")]
import E25_config as D  # noqa: E402
import E29_2_config as S2  # noqa: E402
import E29_3_config as C  # noqa: E402
import E29_config as S1  # noqa: E402
from E25_measured_devices import OMEGA, TIMES, calibration, deviations  # noqa: E402
from E28_input_laws import PointDecoders, sample  # noqa: E402
from E29_2_standard_transforms import Stages  # noqa: E402
from E29_staged_system import plan  # noqa: E402
from E31_1_measured_errors import fit_lines  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.decoders import outcomes  # noqa: E402
from pcm_ntt.devices import MODELS  # noqa: E402
from pcm_ntt.half_turn import without_half_turn  # noqa: E402
from pcm_ntt.stats import exact_interval  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402
from pcm_ntt.transform import ntt_matrix, stage_matrix  # noqa: E402

BLOCK = ("right", "repaired", "recomputed", "silent", "wrong_repair", "false_alarm")      # of decoders.outcomes
SCHEMES = ("3 references", "4 references, rule 7")
calibration = lru_cache(None)(calibration)


class Cyclic:
    """The transform of 256 points mod 7681 in stages of r points, as in E29."""
    parts = 1

    def __init__(self, r):
        self.q, self.n, self.r = S1.Q, S1.N, r
        self.rev, self.stages = plan(r)
        F, w = stage_matrix(r, self.q, OMEGA, self.n), pow(OMEGA, self.n // r, self.q)
        self.F = [F] * len(self.stages)
        self.points = [[pow(w, i, self.q) for i in range(r)]] * len(self.stages)
        self.models = [TraceModel(F, self.q, C.CELL_BITS, C.DAC_BITS)] * len(self.stages)
        self.twiddles = np.array([pow(OMEGA, e, self.q) for e in range(self.n)], dtype=np.int64)
        self.direct = ntt_matrix(self.n, self.q, OMEGA)

    def inputs(self, x):
        """Inputs of every stage, points by (sub-transform, column), from right outputs of the one before; then the outputs."""
        v, out = x[self.rev], []
        for idx, e in self.stages:
            blk = (v[idx] * self.twiddles[e][:, :, None] % self.q).reshape(self.r, -1)
            out.append(blk)
            v = v.copy()
            v[idx] = (self.F[0] @ blk % self.q).reshape(self.r, idx.shape[1], -1)
        return out, v

    def seeds(self, device, how, k):
        """Seeds of the arrays of E29: its population and its calibration per line have cells of their own."""
        return [[S1.SEED, S1.DEVICES.index(device), min(C.CALIBRATIONS.index(how), 1), self.r, k, s] for s in range(len(self.stages))]


class Standard(Stages):
    """The forward transforms of ML-KEM and ML-DSA in two stages, as in E29.2."""

    def __init__(self, name):
        self.name = name.split(",")[0]
        super().__init__(self.name)
        self.parts = S2.TRANSFORMS[self.name]["parts"]

    def inputs(self, x):
        a = self.first(x)
        b = self.second(self.F[0] @ a % self.q)
        return [a, b], self.result(self.F[1] @ b % self.q)

    def seeds(self, device, how, k):
        t = [S2.SEED, list(S2.TRANSFORMS).index(self.name), S2.DEVICES.index(device), min(C.CALIBRATIONS.index(how), 1), k]
        return [[*t, s] for s in range(2)]


class Small(Standard):
    """The same transforms in stages of more and smaller arrays.

    The first stage is the negacyclic one of E29.2 with r1 points; what is left, cyclic transforms of n / r1 points with the
    root w = zeta^(2 r1), is split again and again: with b = M a + b' and k = k1 + r k' the stage of r points computes
    sum_a u_(M a + b') w^(M a k1), the factors w^(b' k1) follow, and M points with the root w^r are left.
    """

    def __init__(self, name):
        super().__init__(name)
        q, n, zeta, self.radices = self.q, self.n, S2.TRANSFORMS[self.name]["zeta"], C.SMALL[name]
        self.index, root, M = list(C.SYSTEMS).index(name), zeta, n
        self.F, self.points, self.factors = [], [], []
        for i, r in enumerate(self.radices):
            M, odd = M // r, 1 if i == 0 else 0                          # the first stage has the odd powers of zeta
            at = lambda e: pow(root, e, q)  # noqa: B023, E731
            g = [at(M * (2 * k + 1) if odd else M * k) for k in range(r)]
            self.points.append(g)
            self.F.append(np.array([[pow(p, a, q) for a in range(r)] for p in g], dtype=np.int64))
            self.factors.append(np.array([[at(b * (2 * k + 1) if odd else b * k) for k in range(r)] for b in range(M)], dtype=np.int64))
            root = pow(root, 2 * r if odd else r, q)
        self.models = [TraceModel(F, q, C.CELL_BITS, C.DAC_BITS) for F in self.F]

    def inputs(self, x):
        out, v = [], x
        for r, F, factors in zip(self.radices, self.F, self.factors):
            M, rest = len(v) // r, v.shape[1]
            out.append(v.reshape(r, -1))
            y = (F @ out[-1] % self.q).reshape(r, M, rest).transpose(1, 0, 2)
            v = (y * factors[:, :, None] % self.q).reshape(M, -1)
        return out, v.reshape(self.n, -1)

    def seeds(self, device, how, k):
        return [[C.CELL_SEED, self.index, C.DEVICES.index(device), min(C.CALIBRATIONS.index(how), 1), k, s] for s in range(len(self.F))]


@lru_cache(None)
def setup(system):
    s = Cyclic(C.RADIX[system]) if system in C.RADIX else Small(system) if system in C.SMALL else Standard(system)
    inA = np.zeros(s.q, dtype=bool)
    inA[alphabet(C.CELL_BITS, C.DAC_BITS, s.q)] = True
    decoders = {}
    return s, [decoders.setdefault(tuple(g), PointDecoders(s.q, g)) for g in s.points], inA


def cells(model, device, cal, rng, how):
    """Deviations of all lines without read noise and the variance of the noise of a conversion, in levels, and the
    deviations with the one draw of E25: three lists by time, lines (slice, output) by inputs."""
    dev, out = MODELS[device], ([[] for _ in TIMES], [[] for _ in TIMES], [[] for _ in TIMES])
    for w in model.slices:
        g = w.astype(float)
        gp = dev.program(g, rng.standard_normal(g.shape))
        nu, eta = dev.drift_nu(g, rng.standard_normal(g.shape)), rng.standard_normal(g.shape)
        for j, t in enumerate(TIMES):
            rel, lo, hi = (t + dev.t0_s) / dev.t0_s, cal[j][0], cal[j][1]
            G = dev.drifted(gp, nu, rel)
            size = np.abs(G) * dev.q_read(gp) * dev.read_factor(rel)
            one = np.maximum(G + size * eta, 0)
            start, gain = np.full(len(w), lo), np.full(len(w), hi - lo)
            if how != "population":
                start, gain = fit_lines(one if how.endswith("one read") else G, w, np.ones(w.shape, dtype=bool), lo, hi, 1)
            for part, v in zip(out, ((G - start[:, None]) / gain[:, None] - g, (size / gain[:, None]) ** 2, (one - lo) / (hi - lo) - g)):
                part[j].append(v)
    return [[np.concatenate(v) for v in part] for part in out]


def convert(model, D, V, x, rng):
    """Output errors mod q of a batch and the number of wrong decisions; the noise is drawn for every conversion."""
    q, rows = model.q, model.N
    e, events, weight = np.zeros((rows, x.shape[1]), dtype=np.int64), 0, np.repeat(model.weight, rows, axis=0)
    for d in range(model.Kx):
        b = (x >> d & 1).astype(np.float32)
        R = D @ b + np.sqrt(V @ b) * rng.standard_normal((len(D), b.shape[1]), dtype=np.float32)
        line, col = np.nonzero(np.abs(R) > 0.5)
        events += len(line)
        np.add.at(e, (line % rows, col), np.rint(R[line, col]).astype(np.int64) * weight[line, d] % q)
    return e % q, events


def one_instance(args):
    system, device, how, k, out = args
    path = Path(out) / f"{list(C.SYSTEMS).index(system)}_{device}_{C.CALIBRATIONS.index(how)}_{k:03d}.npz"
    if path.exists():
        return
    s, decs, inA = setup(system)
    laws, L, T, G, cal = C.SYSTEMS[system], len(C.SYSTEMS[system]), len(TIMES), len(s.models), calibration(device, C.CELL_BITS)
    arrays = [cells(m, device, cal, np.random.default_rng(t), how) for m, t in zip(s.models, s.seeds(device, how, k))]
    arrays = [[[v.astype(np.float32) for v in part] for part in a[:2]] for a in arrays]
    tag = [list(C.SYSTEMS).index(system), C.DEVICES.index(device), C.CALIBRATIONS.index(how), k]
    rec = {"events": np.zeros((L, T, G), dtype=np.int64), "erroneous": np.zeros((L, T, G), dtype=np.int64),
           "missed_by_s0": np.zeros((L, T, G), dtype=np.int64), "blocks": np.zeros((L, T, G, len(SCHEMES), len(BLOCK)), dtype=np.int64),
           "wrong": np.zeros((L, T, len(SCHEMES) + 2), dtype=np.int64), "without_recomputing": np.zeros((L, T, len(SCHEMES)), dtype=np.int64)}
    for i, law in enumerate(laws):
        for j in range(T):
            x = sample(law, s.q, (s.n, s.parts * C.BATCH), np.random.default_rng([C.INPUT_SEED, *tag, i, j])) % s.q
            noise = np.random.default_rng([C.NOISE_SEED, *tag, i, j])
            bad, again = (np.zeros((len(SCHEMES) + n, s.parts * C.BATCH), dtype=bool) for n in (2, 0))
            for g, into in enumerate(s.inputs(x)[0]):
                e, rec["events"][i, j, g] = convert(s.models[g], arrays[g][0][j], arrays[g][1][j], into, noise)
                S = decs[g].syndromes(e, 4)
                got = [outcomes(e, *decs[g].decide(S[:3]), s.q),
                       outcomes(e, *without_half_turn(S, *decs[g].decide(S, "peterson", None, inA)), s.q)]
                wrong, missed = e.any(axis=0), (S[0] == 0) & e.any(axis=0)
                rec["erroneous"][i, j, g], rec["missed_by_s0"][i, j, g] = wrong.sum(), missed.sum()
                for a, o in enumerate(got):
                    rec["blocks"][i, j, g, a] = np.bincount(o, minlength=len(BLOCK))
                    again[a] |= (o == 2).reshape(-1, s.parts * C.BATCH).any(axis=0)
                for a, m in enumerate([(o == 3) | (o == 4) for o in got] + [wrong, missed]):
                    bad[a] |= m.reshape(-1, s.parts * C.BATCH).any(axis=0)
            whole = lambda m: m.reshape(len(m), s.parts, C.BATCH).any(axis=1)  # noqa: E731
            rec["wrong"][i, j] = whole(bad).sum(axis=1)
            rec["without_recomputing"][i, j] = (~whole(again) & ~whole(bad)[:len(SCHEMES)]).sum(axis=1)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **rec)
    tmp.rename(path)


def same_cells(log):
    """R0: with the one draw of E25 put back the cells are those of E29 and E29.2; and the stages give the transform."""
    ok, right = True, True
    for system in C.SYSTEMS:
        s = setup(system)[0]
        x = np.random.default_rng([C.INPUT_SEED, s.q]).integers(0, s.q, (s.n, 64))
        right &= np.array_equal(s.inputs(x)[1], s.direct @ x % s.q)
        if system in C.SMALL:
            continue                                                   # cells that no other experiment has
        for device in C.DEVICES:
            cal = calibration(device, C.CELL_BITS)
            for m, t in zip(s.models, s.seeds(device, "population", C.INSTANCES - 1)):
                theirs = deviations(m, device, C.CELL_BITS, cal, np.random.default_rng(t), "two-point, population", None)
                mine = cells(m, device, cal, np.random.default_rng(t), "population")[2]
                ok &= all(np.allclose(np.concatenate(a), b, rtol=0, atol=1e-12) for a, b in zip(theirs, mine))
    log.info(f"R0 cells of E29 and E29.2 with the noise kept: {'equal' if ok else 'DIFFERENT'}; stages give the transform: {right}")
    return bool(ok and right)


def kept_noise():
    """Sub-transforms repaired and computed again for each transform in E29 (rule 5) and E29.2 (rule 7), the noise kept."""
    out, how = {}, {"two-point, population": "population", "two-point, per line": "per line"}
    a, b = report.latest("E29"), report.latest("E29.2")
    for r in csv.DictReader((a / "system.csv").open(encoding="utf-8")):
        if r["scheme"].startswith("4 references"):
            out[f"7681, stages of {r['radix']}", "uniform", r["device"], how[r["calibration"]], r["time"]] = (
                r["events_per_transform"], r["repaired_per_transform"], r["recomputed_per_transform"])
    for r in csv.DictReader((b / "system.csv").open(encoding="utf-8")):
        name = next((s for s in C.SYSTEMS if s.split(",")[0] == r["transform"] and s not in C.SMALL), None)
        out[name, r["inputs"], r["device"], r["calibration"], r["time"]] = (
            f"{float(r['events_stage_1']) + float(r['events_stage_2']):.4g}", r["repaired_4 references, rule 7"], r["recomputed_4 references, rule 7"])
    return (a.name, b.name), out


def tables(part):
    rows, total, rec = [], [], {}
    before = kept_noise()[1]
    for system, laws in C.SYSTEMS.items():
        for device in C.DEVICES:
            for h, how in enumerate(C.CALIBRATIONS):
                got = [dict(np.load(part / f"{list(C.SYSTEMS).index(system)}_{device}_{h}_{k:03d}.npz")) for k in range(C.INSTANCES)]
                z = {n: np.array([g[n] for g in got]) for n in got[0]}
                rec.update({f"{list(C.SYSTEMS).index(system)}_{device}_{h}__{n}": v for n, v in z.items()})
                M = C.INSTANCES * C.BATCH
                for i, law in enumerate(laws):
                    for j, time in enumerate(D.TIMES_S):
                        n = z["blocks"][:, i, j].sum(axis=(0, 1))                     # scheme, outcome
                        row = {"system": system, "inputs": law, "device": device, "calibration": how, "time": time, "transforms": M,
                               "sub_transforms_per_transform": int(n[0].sum()) // M, "events_per_transform": f"{z['events'][:, i, j].sum() / M:.4g}",
                               "erroneous_per_transform": f"{z['erroneous'][:, i, j].sum() / M:.4g}",
                               "wrong_without_check": f"{z['wrong'][:, i, j, 2].sum() / M:.4f}", "wrong_with_s0": int(z["wrong"][:, i, j, 3].sum())}
                        for a, scheme in enumerate(SCHEMES):
                            row.update({f"wrong_{scheme}": int(z["wrong"][:, i, j, a].sum()), f"repaired_{scheme}": f"{n[a, 1] / M:.4g}",
                                        f"recomputed_{scheme}": f"{n[a, 2] / M:.4g}",
                                        f"right_without_recomputing_{scheme}": f"{z['without_recomputing'][:, i, j, a].sum() / M:.4f}"})
                        old = before.get((system, law, device, how.split(",")[0], time), ("",) * 3)
                        row.update(dict(zip(("noise_kept_events", "noise_kept_repaired_4", "noise_kept_recomputed_4"), old)))
                        rows.append(row)
    for system, laws in C.SYSTEMS.items():
        for h, how in [*enumerate(C.CALIBRATIONS), (None, "all")]:
            z = [rec[f"{list(C.SYSTEMS).index(system)}_{d}_{i}__{n}"] for n in ("wrong", "blocks", "erroneous", "missed_by_s0") for d in C.DEVICES
                 for i in (range(len(C.CALIBRATIONS)) if h is None else [h])]
            m = len(z) // 4
            w, b, e, s0 = (np.array(z[a * m:(a + 1) * m]) for a in range(4))
            M = m * C.INSTANCES * len(laws) * len(TIMES) * C.BATCH
            row = {"system": system, "calibration": how, "transforms": M, "sub_transforms": int(b[..., 0, :].sum()), "wrong_sub_transforms": int(e.sum()),
                   "missed_by_s0": int(s0.sum()), "wrong_without_check": int(w[..., 2].sum()), "wrong_with_s0": int(w[..., 3].sum())}
            for a, scheme in enumerate(SCHEMES):
                x = int(w[..., a].sum())
                row.update({f"wrong_{scheme}": x, f"upper_limit_{scheme}": f"{exact_interval(x, M)[1]:.2e}",
                            f"silent_{scheme}": int(b[..., a, 3].sum()), f"wrong_repair_{scheme}": int(b[..., a, 4].sum())})
            total.append(row)
    return rows, total, rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E29.3", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E29.3", stamp)
    log.info(f"E29.3 run {stamp}" + (" resumed" if a.resume else ""))
    ok = same_cells(log)
    log.info("noise kept: E29 run {}, E29.2 run {}".format(*kept_noise()[0]))
    for d in ("partial", "records"):
        (run_dir / d).mkdir(exist_ok=True)
    part = run_dir / "partial"
    cases = [(s, d, h) for s in C.SYSTEMS for d in C.DEVICES for h in C.CALIBRATIONS]
    jobs = [(*c, k, str(part)) for c in cases for k in range(C.INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(one_instance, jobs), 1):
            if n % C.INSTANCES == 0:
                log.info(f"cases done: {n // C.INSTANCES} of {len(cases)}")
    rows, total, rec = tables(part)
    report.table(run_dir, "system", rows, log)
    report.table(run_dir, "summary", total, log)
    np.savez_compressed(run_dir / "records" / "instances.npz", **rec)
    whole = [r for r in total if r["calibration"] == "all"]
    gates = {"R0_cells_and_transform": ok, "G1_no_silent_sub_transform": all(r[f"silent_{x}"] == 0 for r in whole for x in SCHEMES),
             "G2_no_wrong_transform_with_four_references": all(r[f"wrong_{SCHEMES[1]}"] == 0 for r in whole)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E29_3_config.py", "E29_3_new_noise_in_stages.py")]
    files += [HERE.parent / d / f for d, f in (("E25", "E25_config.py"), ("E25", "E25_measured_devices.py"), ("E28", "E28_input_laws.py"),
                                               ("E29", "E29_config.py"), ("E29", "E29_staged_system.py"), ("E29.2", "E29_2_config.py"),
                                               ("E29.2", "E29_2_standard_transforms.py"), ("E31.1", "E31_1_measured_errors.py"))]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
