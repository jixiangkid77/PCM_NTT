"""E29.2: do the transforms of ML-KEM and ML-DSA come out right in stages of small arrays with fitted devices?

E29 ran the cyclic transform of 256 points mod 7681 with uniform inputs. The standards have other
moduli, negacyclic transforms and, for secrets and noise, small coefficients. Here each half of the
ML-KEM transform runs in stages of 16 and 8 points and the ML-DSA transform in two stages of 16,
forward and inverse, on the arrays and devices of E29. The first stage takes the inputs as they
are: forward its array holds the 16-point negacyclic matrix, so that no product comes before the
arrays, and in the inverse the factors zeta^-j go into the multiplication by 1/n that ends it. Every
sub-transform is checked by the references of its own points.

Usage:  python experiments/E29.2/E29_2_standard_transforms.py [--smoke] [--resume RUN]
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)] + [str(HERE.parent / d) for d in ("E25", "E28", "E27.1")]
import E25_config as D  # noqa: E402
import E29_2_config as C  # noqa: E402
from E25_measured_devices import TIMES, calibration, deviations  # noqa: E402
from E27_1_exact_counts import count  # noqa: E402
from E28_input_laws import PointDecoders, sample  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.decoders import outcomes  # noqa: E402
from pcm_ntt.half_turn import without_half_turn  # noqa: E402
from pcm_ntt.stats import exact_interval, ratio_bootstrap  # noqa: E402
from pcm_ntt.traces import TraceModel  # noqa: E402

# outcome of a sub-transform (decoders.outcomes): right, repaired, rejected and computed again, silent, wrong repair, false alarm
BLOCK = ("right", "repaired", "recomputed", "silent", "wrong_repair", "false_alarm")
SCHEMES = ("3 references", "4 references, rule 5", "4 references, rule 7")
calibration = lru_cache(None)(calibration)


class Stages:
    """A negacyclic transform y_k = sum_j x_j zeta^(j (2k + 1)) of n = r1 r2 points in two stages.

    With j = r2 a + b and k = k1 + r1 k2 the first stage computes, for every b, the sums over a with the
    matrix zeta^(r2 a (2 k1 + 1)), the same for every b; the twiddle factors zeta^(b (2 k1 + 1)) follow, and
    the second stage is the cyclic transform over b with zeta^(2 r1).

    The inverse, y_k = (1/n) zeta^(-k) sum_j x_j zeta^(-2 j k), has two cyclic stages, over a with zeta^(-2 r2) and over
    b with zeta^(-2 r1), the twiddle factors zeta^(-2 b k1) between them, and one product for every output at the end.
    """

    def __init__(self, name):
        t = C.TRANSFORMS[name]
        self.q, self.n, (self.r1, self.r2) = t["q"], t["n"], t["stages"]
        z = lambda e: pow(t["zeta"], e % (2 * self.n), self.q)  # noqa: E731
        r1, r2 = self.r1, self.r2
        self.last = np.ones((self.n, 1), dtype=np.int64)
        if t.get("inverse"):
            over = pow(self.n, -1, self.q)
            self.points = [[z(-2 * r2 * k) for k in range(r1)], [z(-2 * r1 * k) for k in range(r2)]]
            self.F = [np.array([[z(-2 * r2 * a * k) for a in range(r1)] for k in range(r1)], dtype=np.int64),
                      np.array([[z(-2 * r1 * b * k) for b in range(r2)] for k in range(r2)], dtype=np.int64)]
            self.twiddle = np.array([[z(-2 * b * k) for k in range(r1)] for b in range(r2)], dtype=np.int64)
            self.last = np.array([[over * z(-k) % self.q] for k in range(self.n)], dtype=np.int64)
            self.direct = np.array([[over * z(-k * (2 * j + 1)) % self.q for j in range(self.n)] for k in range(self.n)], dtype=np.int64)
            self.models = [TraceModel(F, self.q, C.CELL_BITS, C.DAC_BITS) for F in self.F]
            return
        self.points = [[z(r2 * (2 * k + 1)) for k in range(r1)], [z(2 * r1 * k) for k in range(r2)]]
        self.F = [np.array([[z(r2 * a * (2 * k + 1)) for a in range(r1)] for k in range(r1)], dtype=np.int64),
                  np.array([[z(2 * r1 * b * k) for b in range(r2)] for k in range(r2)], dtype=np.int64)]
        self.twiddle = np.array([[z(b * (2 * k + 1)) for k in range(r1)] for b in range(r2)], dtype=np.int64)       # b, k1
        self.direct = np.array([[z(j * (2 * k + 1)) for j in range(self.n)] for k in range(self.n)], dtype=np.int64)
        self.models = [TraceModel(F, self.q, C.CELL_BITS, C.DAC_BITS) for F in self.F]

    def first(self, x):
        """Inputs of the first stage: r1 by (b, column)."""
        return x.reshape(self.r1, -1)                                   # x[r2 a + b, c] -> row a, column (b, c)

    def second(self, y1):
        """Inputs of the second stage from the outputs of the first: r2 by (k1, column)."""
        B = y1.shape[1] // self.r2
        y = y1.reshape(self.r1, self.r2, B).transpose(1, 0, 2) * self.twiddle[:, :, None] % self.q
        return y.reshape(self.r2, -1)

    def result(self, y2):
        """Outputs in natural order: k = k1 + r1 k2."""
        return y2.reshape(self.n, -1) * self.last % self.q


@lru_cache(None)
def setup(name):
    s = Stages(name)
    inA = np.zeros(s.q, dtype=bool)
    inA[alphabet(C.CELL_BITS, C.DAC_BITS, s.q)] = True
    return s, [PointDecoders(s.q, g) for g in s.points], inA


def verdicts(dec, inA, e):
    """Outcome of every sub-transform under the three schemes, and whether s0 alone misses it."""
    S = dec.syndromes(e, 4)
    three = outcomes(e, *dec.decide(S[:3]), dec.q)
    five = dec.decide(S, "peterson", None, inA)
    return [three, outcomes(e, *five, dec.q), outcomes(e, *without_half_turn(S, *five), dec.q)], (S[0] == 0) & e.any(axis=0)


def one_instance(args):
    name, device, how, k, out = args
    path = Path(out) / f"{name}_{device}_{C.CALIBRATIONS.index(how)}_{k:03d}.npz"
    if path.exists():
        return
    s, decs, inA = setup(name)
    t = C.TRANSFORMS[name]
    cal, laws, parts = calibration(device, C.CELL_BITS), t["laws"], t["parts"]
    tag = [C.SEED, list(C.TRANSFORMS).index(name), C.DEVICES.index(device), C.CALIBRATIONS.index(how), k]
    arrays = [deviations(m, device, C.CELL_BITS, cal, np.random.default_rng(tag + [i]), how, np.random.default_rng(tag + [i, 7]))
              for i, m in enumerate(s.models)]
    L, T = len(laws), len(TIMES)
    rec = {"blocks": np.zeros((L, T, 2, len(SCHEMES), len(BLOCK)), dtype=np.int64), "events": np.zeros((L, T, 2), dtype=np.int64),
           "erroneous": np.zeros((L, T, 2), dtype=np.int64), "missed_by_s0": np.zeros((L, T, 2), dtype=np.int64),
           "wrong": np.zeros((L, T, len(SCHEMES) + 1), dtype=np.int64), "wrong_with_s0": np.zeros((L, T), dtype=np.int64),
           "ones": np.zeros((L, 2), dtype=np.float64)}
    for i, law in enumerate(laws):
        for j in range(T):
            x = sample(law, s.q, (s.n, parts * C.BATCH), np.random.default_rng([C.INPUT_SEED, *tag, i, j])) % s.q
            into = [s.first(x)]
            into.append(s.second(s.F[0] @ into[0] % s.q))                   # the second stage works on right outputs of the first
            bad = np.zeros((len(SCHEMES) + 2, parts * C.BATCH), dtype=bool)
            for g in range(2):
                ev = s.models[g].run(arrays[g][j], into[g])
                e = s.models[g].output_error(ev, into[g].shape[1])
                got, missed = verdicts(decs[g], inA, e)
                rec["events"][i, j, g], rec["erroneous"][i, j, g] = len(ev[0]), e.any(axis=0).sum()
                rec["missed_by_s0"][i, j, g] = missed.sum()
                for a, o in enumerate(got):
                    rec["blocks"][i, j, g, a] = np.bincount(o, minlength=len(BLOCK))
                for a, m in enumerate([(o == 3) | (o == 4) for o in got] + [e.any(axis=0), missed]):
                    bad[a] |= m.reshape(-1, parts * C.BATCH).any(axis=0)
                if j == 0:
                    rec["ones"][i, g] = np.mean([(into[g] >> d & 1).mean() for d in range(s.models[g].Kx)])
            whole = bad.reshape(len(bad), parts, C.BATCH).any(axis=1).sum(axis=1)
            rec["wrong"][i, j], rec["wrong_with_s0"][i, j] = whole[:-1], whole[-1]
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **rec)
    tmp.rename(path)


def exact(log):
    """R0: both stages without errors give the transform; and the patterns of errors that the checks can mistake."""
    rows, ok = [], True
    for name, t in C.TRANSFORMS.items():
        s = setup(name)[0]
        x = np.random.default_rng([C.INPUT_SEED, s.q]).integers(0, s.q, (s.n, 64))
        ok &= np.array_equal(s.result(s.F[1] @ s.second(s.F[0] @ s.first(x) % s.q) % s.q), s.direct @ x % s.q)
        if t.get("inverse"):
            ok &= np.array_equal(s.direct @ (setup(name.split()[0])[0].direct @ x % s.q) % s.q, x)
        span = 2 * (s.q.bit_length() - 1)
        for g, r in enumerate(t["stages"]):
            z = [pow(p, -1, s.q) for p in s.points[g]]
            rows.append(count(("stage", f"{name}, stage {g + 1} of {r} points", s.q, z, None, span)))
    log.info(f"R0 the two stages give the transform for 64 random inputs, and the inverse undoes it: {ok}")
    return ok, rows


def tables(part):
    rows, blocks, rec = [], [], {}
    for name, t in C.TRANSFORMS.items():
        s = setup(name)[0]
        for device in C.DEVICES:
            for how in C.CALIBRATIONS:
                i = C.CALIBRATIONS.index(how)
                got = [dict(np.load(part / f"{name}_{device}_{i}_{k:03d}.npz")) for k in range(C.INSTANCES)]
                z = {n: np.array([g[n] for g in got]) for n in got[0]}
                rec.update({f"{name}_{device}_{i}_{n}": v for n, v in z.items()})
                for a, law in enumerate(t["laws"]):
                    for j, time in enumerate(D.TIMES_S):
                        M = C.INSTANCES * C.BATCH
                        row = {"transform": name, "inputs": law, "device": device, "calibration": how.split(", ")[1], "time": time,
                               "transforms": M, "events_stage_1": f"{z['events'][:, a, j, 0].sum() / M:.4g}",
                               "events_stage_2": f"{z['events'][:, a, j, 1].sum() / M:.4g}",
                               "wrong_without_check": f"{z['wrong'][:, a, j, len(SCHEMES)].sum() / M:.4f}",
                               "wrong_with_s0": int(z["wrong_with_s0"][:, a, j].sum())}
                        for b, scheme in enumerate(SCHEMES):
                            w = z["wrong"][:, a, j, b]
                            n = z["blocks"][:, a, j, :, b].sum(axis=(0, 1))
                            row.update({f"wrong_{scheme}": int(w.sum()), f"repaired_{scheme}": f"{n[1] / M:.4g}",
                                        f"recomputed_{scheme}": f"{n[2] / M:.4g}"})
                        rows.append(row)
        for a, law in enumerate(t["laws"]):
            for g, r in enumerate(t["stages"]):
                z = {n: np.concatenate([rec[f"{name}_{d}_{i}_{n}"] for d in C.DEVICES for i in range(2)])
                     for n in ("blocks", "erroneous", "missed_by_s0", "ones")}
                n, m = z["erroneous"][:, a, :, g].sum(1), z["missed_by_s0"][:, a, :, g].sum(1)
                p = ratio_bootstrap(m, n)
                row = {"transform": name, "inputs": law, "stage": g + 1, "points": r, "ones": f"{z['ones'][:, a, g].mean():.4f}",
                       "sub_transforms": int(z["blocks"][:, a, :, g, 0].sum()), "wrong": int(n.sum()), "missed_by_s0": int(m.sum()),
                       "missed_share": f"{p[0]:.3e}", "s0_times_q": f"{p[0] * s.q:.3f}",
                       "lo": f"{p[1] * s.q:.3f}", "hi": f"{p[2] * s.q:.3f}"}
                for b, scheme in enumerate(SCHEMES):
                    c = z["blocks"][:, a, :, g, b].sum(axis=(0, 1))
                    row.update({f"silent_{scheme}": int(c[3]), f"wrong_repair_{scheme}": int(c[4])})
                # wrong repairs if the syndromes of the outputs that rule 5 rejects were uniform: one error of any value for
                # three references, one of any value or two from the alphabet for four
                rejected, size = int(z["blocks"][:, a, :, g, 1, 2].sum()), len(alphabet(C.CELL_BITS, C.DAC_BITS, s.q))
                one = r * (s.q - 1)
                row.update({"rejected_by_rule_5": rejected, "expected_wrong_repair_3": f"{rejected * one / s.q ** 3:.2e}",
                            "expected_wrong_repair_4": f"{rejected * (one + r * (r - 1) // 2 * size ** 2) / s.q ** 4:.2e}"})
                blocks.append(row)
    return rows, blocks, rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E29.2", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E29.2", stamp)
    log.info(f"E29.2 run {stamp}" + (" resumed" if a.resume else ""))
    ok, patterns = exact(log)
    report.table(run_dir, "patterns", patterns, log)
    for d in ("partial", "records"):
        (run_dir / d).mkdir(exist_ok=True)
    part = run_dir / "partial"
    cases = [(n, d, h) for n in C.TRANSFORMS for d in C.DEVICES for h in C.CALIBRATIONS]
    jobs = [(*c, k, str(part)) for c in cases for k in range(C.INSTANCES)]
    with ProcessPoolExecutor(2) as ex:
        for n, _ in enumerate(ex.map(one_instance, jobs), 1):
            if n % C.INSTANCES == 0:
                log.info(f"cases done: {n // C.INSTANCES} of {len(cases)}")
    rows, blocks, rec = tables(part)
    report.table(run_dir, "system", rows, log)
    report.table(run_dir, "stages", blocks, log)
    np.savez_compressed(run_dir / "records" / "instances.npz", **rec)
    summary = []
    lines = [(n, [law]) for n, v in C.TRANSFORMS.items() for law in v["laws"]] + [(n, v["laws"]) for n, v in C.TRANSFORMS.items()]
    for name, laws in lines:
        some, stages = ([r for r in x if r["transform"] == name and r["inputs"] in laws] for x in (rows, blocks))
        if len(laws) == 1 and len(C.TRANSFORMS[name]["laws"]) == 1 and any(r["transform"] == name for r in summary):
            continue                                                   # one law: the sum is the row itself
        M = sum(r["transforms"] for r in some)
        without = sum(int(rec[f"{name}_{d}_{i}_wrong"][:, C.TRANSFORMS[name]["laws"].index(law), :, len(SCHEMES)].sum())
                      for d in C.DEVICES for i in range(2) for law in laws)
        row = {"transform": name, "inputs": laws[0] if len(laws) == 1 else "all", "transforms": M, "wrong_without_check": without,
               "wrong_with_s0": sum(r["wrong_with_s0"] for r in some)}
        for scheme in SCHEMES:
            w = sum(r[f"wrong_{scheme}"] for r in some)
            row.update({f"wrong_{scheme}": w, f"upper_limit_{scheme}": f"{exact_interval(w, M)[1]:.2e}",
                        f"silent_{scheme}": sum(r[f"silent_{scheme}"] for r in stages)})
        summary.append(row)
    report.table(run_dir, "summary", summary, log)
    gates = {"R0_stages_give_the_transform": bool(ok), "G1_no_pattern_of_five": all(r["patterns_of_five"] == 0 for r in patterns),
             "G2_no_wrong_transform_with_four_references": all(r[f"wrong_{SCHEMES[2]}"] == 0 for r in summary),
             "G3_no_silent_sub_transform": all(r[f"silent_{x}"] == 0 for r in summary for x in SCHEMES)}
    for k, v in gates.items():
        log.info(f"{k}: {'PASS' if v else 'FAIL'}")
    files = [HERE / f for f in ("E29_2_config.py", "E29_2_standard_transforms.py")]
    files += [HERE.parent / d / f for d, f in (("E25", "E25_config.py"), ("E25", "E25_measured_devices.py"), ("E28", "E28_input_laws.py"),
                                               ("E27.1", "E27_1_exact_counts.py"))]
    files += sorted((runs.ROOT / "src" / "pcm_ntt").glob("*.py"))
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
