#!/usr/bin/env python3
"""Independent check of E29 (checks R1, R3 and R4 of the protocol).

I wrote this check from the protocol of E29 and, for the definitions it takes
from them, the protocols of E21.1 (rule `all`), E25 (devices, calibrations,
times) and E27 (rule 5), and from E1 the crossbar model as its code states it
(bit slicing, 1-bit input digits, exact rounding of each column sum). The code
of the experiment (E29_staged_system.py, E29_config.py) is neither imported nor
read; config.json gives the numbers the run used. From the repository I import
only:
 - `calibration` and `deviations` of experiments/E25/E25_measured_devices.py,
   which give the deviations of the cells at the generators of the protocol;
 - the device fits of experiments/E25/independent/e25_check.py, for an
   independent build of the same deviations (R1);
 - `TraceModel` and `staged_ntt` of src/pcm_ntt, only to compare my own code
   with them (R1).
The staging, the trace model, the references, the syndromes, the decoders, the
repair, the recomputation, the outcomes and all the counting are my own. Run it
from the top of the repository:

    python3 -B experiments/E29/independent/e29_check.py --run results/E29/<run>

It prints one line per item, PASS or FAIL with the numbers compared (mine /
the run), notes indented below, and a final line `TOTAL  <n> PASS, <m> FAIL`,
and writes the same text to <run>/independent_check.txt when every part runs
on the records. With --partial the instance files of <run>/partial/ stand in
for the records (for a run that is still going). With --plant <folder> I write
copies of the run with one planted error each into <folder> and show that the
check fails on each of them.

Parts:
 1. the run: config.json against the protocol, the hashes of the files it
    names, the log;
 2. R1: the stage matrices, my staging with exact sub-transforms against
    W x mod q, against `staged_ntt` block by block, the twiddle products and
    conversions per transform, the collapsed references; for one instance per
    device, calibration and radix the deviations of every stage against my
    independent build, and the first stage at time 0 through my trace model
    against `TraceModel`, and the whole transform at time 0 without a check
    against the events and erroneous sub-transforms of the records;
 3. R3: my decoders on constructed errors, against a search over the
    corrections they accept; a sample of instances (per device, calibration
    and radix the one with the most events, the one with the most silent
    sub-transforms under s0 alone and the first with a wrong transform under
    three or four references) rebuilt end to end, every scheme and time,
    against every entry of the records;
 4. the records: names, shapes, identities between their entries, and the
    instance files against the records;
 5. system.csv recounted from the records, every column, the bootstrap
    limits in distribution and exactly, the exact limits; the table of the
    log; G1 and G2 against config.json and the log;
 6. R4: every number of the Record traced to system.csv, the records, the log
    or arithmetic, and every number of it within a traced passage;
 7. the trial run of "Known before the run" rebuilt with my code, and every
    statement on it checked.
"""
import os

for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import argparse  # noqa: E402
import csv  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

sys.dont_write_bytecode = True
TOP = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve()

# ------------------------------------------------------------- the protocol --
N, Q, W0 = 256, 7681, 5685
RADICES = [16, 4]
DEVICES = ["hermes1", "hermes2", "pcmlike"]
CALIBRATIONS = ["two-point, population", "two-point, per line"]
TIMES = ["0", "1 h", "1 day", "30 days", "1 year"]          # the five times of E25
TIMES_S = [0.0, 3600.0, 86400.0, 30 * 86400.0, 365 * 86400.0]
INSTANCES, TRANSFORMS = 64, 1024
DEVICE_SEED, INPUT_SEED = 2900, 291
SCHEMES = ["no check", "s0 alone, recompute", "s1 alone, recompute",
           "3 references, repair or recompute", "4 references, repair or recompute"]
OUTCOMES = ["right", "repaired", "recomputed", "false alarm", "silent", "wrong repair"]
RIGHT, REPAIRED, RECOMPUTED, FALSE_ALARM, SILENT, WRONG_REPAIR = range(6)
NO_CHECK, S0_ALONE, S1_ALONE, THREE, FOUR = range(5)
BITS = 13                       # slices of 1-bit cells and 1-bit input digits of a 13-bit value
SINGLE_ARRAY = 256 * 7 * 13     # one array of 256 rows of 2-bit cells: rows x slices x digits
RECORD_NAMES = ["events", "erroneous_blocks", "blocks", "wrong", "recomputed_transforms"]
MY_SEED = 2929                  # my own draws (constructed errors, bootstrap); not the run's
TOL_CDF = 0.01                  # bootstrap: tolerance on the level of a reported percentile
E25_POPULATION = ((2500, 1, 77), 200_000)   # generator and cells of the population means of E25
E25_CODE = "experiments/E25/E25_measured_devices.py"
E25_CHECK = "experiments/E25/independent/e25_check.py"
PROTOCOL = "experiments/E29/E29_protocol.md"


# ------------------------------------------------------------- arithmetic --
def inverse_table(q=Q):
    inv = np.zeros(q, dtype=np.int64)
    inv[1:] = [pow(a, q - 2, q) for a in range(1, q)]
    return inv


INV = inverse_table()


def multiplicative_order(a, q=Q):
    o, e = 1, a % q
    while e != 1:
        e = e * a % q
        o += 1
    return o


def null_space(M, q=Q):
    """Basis (columns) of the vectors x with M x = 0 mod q, by Gauss-Jordan elimination."""
    M = np.array(M, dtype=np.int64) % q
    rows, cols = M.shape
    pivots, row = [], 0
    for col in range(cols):
        if row == rows:
            break
        nz = np.flatnonzero(M[row:, col])
        if nz.size == 0:
            continue
        M[[row, row + nz[0]]] = M[[row + nz[0], row]]
        M[row] = M[row] * pow(int(M[row, col]), q - 2, q) % q
        for other in range(rows):
            if other != row and M[other, col]:
                M[other] = (M[other] - M[other, col] * M[row]) % q
        pivots.append(col)
        row += 1
    free = [c for c in range(cols) if c not in pivots]
    basis = np.zeros((cols, len(free)), dtype=np.int64)
    for n, f in enumerate(free):
        basis[f, n] = 1
        for i, p in enumerate(pivots):
            basis[p, n] = (-M[i, f]) % q
    return basis


def alphabet(q=Q):
    """Values +-2^(s + d) mod q of one event of one level: 1-bit cells of slice s, 1-bit digit d."""
    powers = {pow(2, s + d, q) for s in range(BITS) for d in range(BITS)}
    values = np.array(sorted(powers | {q - p for p in powers}), dtype=np.int64)
    in_a = np.zeros(q, dtype=bool)
    in_a[values] = True
    return values, in_a


A_VALUES, IN_A = alphabet()


# ---------------------------------------------------------------- staging --
class Staging:
    """Decimation in time for N = r^L, written from the recursion.

    The N-point transform of x is the combination of the r transforms of N / r
    points of the decimated sequences x[j :: r]; recursively, the sub-transforms
    of stage st (0 first) take the sequences with fixed low digits
    n_0 .. n_(L-2-st) of the time index. Before stage st the state V[p, k', b]
    holds, for p = n_0 + ... + r^(L-1-st) n_(L-1-st) and k' = k_0 + ... +
    r^(st-1) k_(st-1), the values of the transforms of the previous stages. A
    sub-transform of stage st is fixed by (low, k') with low the digits below
    j = n_(L-1-st); its input j is V[low + r^(L-1-st) j, k'] times the twiddle
    w_M^(j k'), M = r^(st+1), and its output a becomes V[low, k' + r^st a].
    After the last stage V[0, k] is the coefficient k of the transform.
    """

    def __init__(self, r):
        self.r = r
        self.L = round(math.log(N, r))
        assert r ** self.L == N
        self.wr = pow(W0, N // r, Q)
        self.F = np.array([[pow(self.wr, a * b % r, Q) for b in range(r)] for a in range(r)],
                          dtype=np.int64)
        self.slices = [(self.F >> s) & 1 for s in range(BITS)]      # least significant first
        self.blocks = N // r                                        # sub-transforms per stage
        self.twiddle, self.exponent = [], []
        for st in range(self.L):
            m = N // r ** (st + 1)                                  # w_M = w^(N / M)
            e = np.array([[m * j * k % N for k in range(r ** st)] for j in range(r)],
                         dtype=np.int64)
            self.exponent.append(e)
            self.twiddle.append(np.array([[pow(W0, int(v), Q) for v in row] for row in e],
                                         dtype=np.int64))
        # references: z_k = w_r^(-k); row j weighs output k with z_k^j
        self.z = np.array([pow(self.wr, (-k) % r, Q) for k in range(r)], dtype=np.int64)
        self.Z = np.array([[pow(int(self.z[k]), j, Q) for k in range(r)] for j in range(4)],
                          dtype=np.int64)
        self.where = np.full(Q, -1, dtype=np.int64)
        self.where[self.z] = np.arange(r)
        pairs = [(i, j) for i in range(r) for j in range(i + 1, r)]
        keys = [((int(self.z[i]) + int(self.z[j])) % Q) * Q + int(self.z[i]) * int(self.z[j]) % Q
                for i, j in pairs]
        order = np.argsort(keys)
        self.pair_keys = np.array(keys, dtype=np.int64)[order]
        self.pair_i = np.array([p[0] for p in pairs], dtype=np.int64)[order]
        self.pair_j = np.array([p[1] for p in pairs], dtype=np.int64)[order]

    def twiddle_products(self):
        """Products by a twiddle factor other than 1 per transform."""
        return int(sum(np.count_nonzero(e) * r_low for e, r_low in
                       zip(self.exponent, [self.r ** (self.L - 1 - st) for st in range(self.L)])))

    def conversions(self):
        return self.L * self.blocks * self.r * BITS * BITS

    def start(self, x):
        """State before the first stage from inputs x (N x B)."""
        return x.reshape(N, 1, x.shape[-1])

    def inputs(self, V, st):
        """Twiddled inputs of the sub-transforms of stage st: (r, blocks, B), blocks as (low, k')."""
        r, B = self.r, V.shape[-1]
        U = V.reshape(r, r ** (self.L - 1 - st), r ** st, B)
        if st > 0:
            U = U * self.twiddle[st][:, None, :, None] % Q
        return U.reshape(r, self.blocks, B)

    def outputs(self, Y, st):
        """State after stage st from the outputs (r, blocks, B) of its sub-transforms."""
        r, B = self.r, Y.shape[-1]
        Y = Y.reshape(r, r ** (self.L - 1 - st), r ** st, B).transpose(1, 0, 2, 3)
        return Y.reshape(r ** (self.L - 1 - st), r ** (st + 1), B)

    def product(self, U):
        """Exact sub-transforms: F_r u mod q for U (r, ...)."""
        return np.tensordot(self.F, U, axes=(1, 0)) % Q

    def exact(self, x):
        """All stages with exact sub-transforms; returns the states before every stage and the result."""
        V, states = self.start(x), []
        for st in range(self.L):
            states.append(V)
            V = self.outputs(self.product(self.inputs(V, st)), st)
        return states, V.reshape(N, x.shape[-1])


def ntt_matrix():
    return np.array([[pow(W0, i * j % N, Q) for j in range(N)] for i in range(N)], dtype=np.int64)


# ------------------------------------------------------------ trace model --
WEIGHT = np.array([[pow(2, s + d, Q) for d in range(BITS)] for s in range(BITS)], dtype=np.int64)


def array_errors(D, U):
    """My trace model of one array: output errors and events of the sub-transforms U (r, C).

    The analog sum of output line a, slice s and input digit d is the exact integer
    sum_b F_s[a, b] x_d[b] plus the residual R = sum_b D_s[a, b] x_d[b]; the converter
    rounds it, so its code is wrong by rint(R), an event when that is not 0. An event
    of level L adds L 2^(s + d) mod q to output a. Returns e (r, C) mod q and the
    events per column.
    """
    r, C = U.shape
    bits = ((U[None, :, :] >> np.arange(BITS)[:, None, None]) & 1).astype(np.float64)
    e = np.zeros((r, C), dtype=np.int64)
    events = np.zeros(C, dtype=np.int64)
    for s in range(BITS):
        R = np.matmul(D[s], bits)                                  # (digit, line, column)
        d, a, c = np.nonzero(np.abs(R) > 0.5)
        if d.size == 0:
            continue
        level = np.rint(R[d, a, c]).astype(np.int64)
        keep = level != 0
        d, a, c, level = d[keep], a[keep], c[keep], level[keep]
        np.add.at(e, (a, c), level * WEIGHT[s, d] % Q)
        events += np.bincount(c, minlength=C)
    return e % Q, events


def outside_converter(stg, D, U):
    """Events whose code, exact sum plus level, lies outside 0 .. 2^(log2(r) + 1) - 1: what a
    converter of log2(r) + 1 bits could not give. The trace model has no such bound."""
    top = 2 * stg.r - 1
    bits = ((U[None, :, :] >> np.arange(BITS)[:, None, None]) & 1).astype(np.float64)
    count = 0
    for s in range(BITS):
        R = np.matmul(D[s], bits)
        level = np.rint(R).astype(np.int64)
        if not np.any(level):
            continue
        code = np.matmul(stg.slices[s].astype(np.float64), bits).astype(np.int64) + level
        count += int(np.count_nonzero((level != 0) & ((code < 0) | (code > top))))
    return count


# --------------------------------------------------------------- decoders --
def syndromes(stg, y, u, count):
    """s_j = sum_k z_k^j y_k - r u_j mod q, j < count, from outputs y and twiddled inputs u (r, C).

    sum_k w_r^(-jk) (F_r u)_k = r u_j, so the reference j is r times input j and the
    syndrome is the same weighted sum of the output errors."""
    weighted = stg.Z[:count] @ y % Q
    return (weighted - stg.r * u[:count]) % Q


def decide(stg, scheme, s):
    """Verdicts (0 clean, 1 repair, 2 reject) and the corrections (r, C) of one scheme."""
    C = s.shape[1]
    verdict = np.full(C, 2, dtype=np.int64)
    corr = np.zeros((stg.r, C), dtype=np.int64)
    if scheme == NO_CHECK:
        verdict[:] = 0
        return verdict, corr
    if scheme in (S0_ALONE, S1_ALONE):
        verdict[s[scheme - 1] == 0] = 0
        return verdict, corr
    refs = 3 if scheme == THREE else 4
    s = s[:refs]
    clean = np.all(s == 0, axis=0)
    s0, s1, s2 = s[0], s[1], s[2]
    z = s1 * INV[s0] % Q
    i = stg.where[z]
    one = (s0 != 0) & (i >= 0) & (s2 == z * s1 % Q)
    if refs == 4:
        one &= s[3] == z * s2 % Q
    cols = np.flatnonzero(one & ~clean)
    corr[i[cols], cols] = s0[cols]
    verdict[one] = 1
    if refs == 4:
        s3 = s[3]
        rest = ~clean & ~one
        det = (s0 * s2 - s1 * s1) % Q
        cand = rest & (det != 0)
        di = INV[det]
        sigma1 = (s0 * s3 - s1 * s2) % Q * di % Q
        sigma2 = (s1 * s3 - s2 * s2) % Q * di % Q
        key = sigma1 * Q + sigma2
        at = np.clip(np.searchsorted(stg.pair_keys, key), 0, len(stg.pair_keys) - 1)
        found = cand & (stg.pair_keys[at] == key)
        pi, pj = stg.pair_i[at], stg.pair_j[at]
        zi, zj = stg.z[pi], stg.z[pj]
        yi = (s1 - zj * s0) % Q * INV[(zi - zj) % Q] % Q
        yj = (s0 - yi) % Q
        two = found & IN_A[yi] & IN_A[yj]
        cols = np.flatnonzero(two)
        corr[pi[cols], cols] = yi[cols]
        corr[pj[cols], cols] = yj[cols]
        verdict[two] = 1
    verdict[clean] = 0
    return verdict, corr


# ------------------------------------------------------- the whole system --
def device_inputs(d, c, r, k, j):
    """Inputs of the protocol: default_rng((291, 2900, d, c, r, k, j)).integers(0, q, (256, 1024)),
    column b the inputs of transform b."""
    rng = np.random.default_rng((INPUT_SEED, DEVICE_SEED, d, c, r, k, j))
    return rng.integers(0, Q, (N, TRANSFORMS))


def simulate(stg, D, xs, errors=array_errors):
    """Every scheme on one instance, end to end.

    D[st][j]: the deviations of the array of stage st at time j (13 slices); xs[j]: the
    inputs (N x B) at time j. Returns the entries of the records of the instance.
    The first stage sees the same inputs under every scheme; later stages see the
    outputs of the scheme itself. A transform whose state before a stage equals the
    exact state takes the errors of the exact state, which I compute once per stage
    (the array is the same for every scheme, and the errors depend only on its inputs).
    """
    T, S = len(xs), len(SCHEMES)
    out = {"events": np.zeros(T, dtype=np.int64), "erroneous_blocks": np.zeros(T, dtype=np.int64),
           "blocks": np.zeros((T, S, len(OUTCOMES)), dtype=np.int64),
           "wrong": np.zeros((T, S), dtype=np.int64),
           "recomputed_transforms": np.zeros((T, S), dtype=np.int64)}
    r, nb = stg.r, stg.blocks
    for j, x in enumerate(xs):
        B = x.shape[1]
        exact_states, X = stg.exact(x)
        V = [stg.start(x) for _ in SCHEMES]
        recomputed = np.zeros((S, B), dtype=bool)
        for st in range(stg.L):
            Dj = D[st][j]
            exact_cache = None
            for m in range(S):
                U = stg.inputs(V[m], st)                               # (r, nb, B)
                if st == 0:
                    if m == 0:
                        e0, n0 = errors(Dj, U.reshape(r, -1))
                        e0, n0 = e0.reshape(r, nb, B), n0.reshape(nb, B)
                    e, n = e0, n0
                else:
                    same = np.all(V[m] == exact_states[st], axis=(0, 1))
                    e = np.zeros((r, nb, B), dtype=np.int64)
                    n = np.zeros((nb, B), dtype=np.int64)
                    if same.any():
                        if exact_cache is None:
                            Ue = stg.inputs(exact_states[st], st)
                            ee, ne = errors(Dj, Ue.reshape(r, -1))
                            exact_cache = ee.reshape(r, nb, B), ne.reshape(nb, B)
                        e[:, :, same], n[:, same] = exact_cache[0][:, :, same], exact_cache[1][:, same]
                    if (~same).any():
                        cols = np.flatnonzero(~same)
                        es, ns = errors(Dj, U[:, :, cols].reshape(r, -1))
                        e[:, :, cols], n[:, cols] = es.reshape(r, nb, -1), ns.reshape(nb, -1)
                exact_y = stg.product(U)
                y = (exact_y + e) % Q
                wrong_block = np.any(e != 0, axis=0)                   # (nb, B)
                if m == NO_CHECK:
                    out["events"][j] += int(n.sum())
                    out["erroneous_blocks"][j] += int(np.count_nonzero(wrong_block))
                yc, uc = y.reshape(r, -1), U.reshape(r, -1)
                verdict, corr = decide(stg, m, syndromes(stg, yc, uc, 4))
                verdict, corr = verdict.reshape(nb, B), corr.reshape(r, nb, B)
                fixed = (y - corr) % Q
                right_after = np.all(fixed == exact_y, axis=0)
                code = np.where(verdict == 0, np.where(wrong_block, SILENT, RIGHT),
                                np.where(verdict == 2, np.where(wrong_block, RECOMPUTED, FALSE_ALARM),
                                         np.where(right_after, REPAIRED, WRONG_REPAIR)))
                out["blocks"][j, m] += np.bincount(code.ravel(), minlength=len(OUTCOMES))
                recomputed[m] |= np.any(verdict == 2, axis=0)
                passed = np.where((verdict == 2)[None], exact_y, np.where((verdict == 1)[None], fixed, y))
                V[m] = stg.outputs(passed, st)
        for m in range(S):
            out["wrong"][j, m] = int(np.count_nonzero(np.any(V[m].reshape(N, -1) != X, axis=0)))
            out["recomputed_transforms"][j, m] = int(np.count_nonzero(recomputed[m]))
    return out


def no_check_run(stg, D, x, errors=array_errors):
    """The whole transform without a check at one time: events and erroneous sub-transforms
    of every stage, and the output (N x B). D[st]: the 13 slices of stage st at that time."""
    V, events, erroneous = stg.start(x), [], []
    for st in range(stg.L):
        U = stg.inputs(V, st).reshape(stg.r, -1)
        e, n = errors(D[st], U)
        events.append(int(n.sum()))
        erroneous.append(int(np.count_nonzero(np.any(e != 0, axis=0))))
        V = stg.outputs(((stg.product(U) + e) % Q).reshape(stg.r, stg.blocks, -1), st)
    return events, erroneous, V.reshape(N, -1)


# ---------------------------------------------------------------- helpers --
class Report:
    def __init__(self):
        self.lines, self.npass, self.nfail = [], 0, 0

    def item(self, ok, label, detail=""):
        ok = bool(ok)
        self.npass += ok
        self.nfail += not ok
        line = f"{'PASS' if ok else 'FAIL'}  {label}" + (f": {detail}" if detail else "")
        self.lines.append(line)
        print(line, flush=True)

    def note(self, text):
        line = f"      {text}"
        self.lines.append(line)
        print(line, flush=True)

    def equal(self, label, mine, theirs, extra=""):
        """Item over arrays or lists compared value by value."""
        a, b = np.asarray(mine, dtype=object), np.asarray(theirs, dtype=object)
        if a.shape != b.shape:
            self.item(False, label, f"shapes {a.shape} / {b.shape}" + (f"; {extra}" if extra else ""))
            return False
        differ = int(sum(x != y for x, y in zip(a.ravel(), b.ravel())))
        ok = differ == 0 and a.size > 0
        self.item(ok, label, f"{a.size} values, {differ} differ" + (f"; {extra}" if extra else ""))
        return ok


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def agrees(text, value, sig=None, dec=None):
    """Does the printed text carry the value at the printed precision?"""
    if text is None or text == "" or text.lower() == "nan":
        return value is None or (isinstance(value, float) and math.isnan(value))
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return False
    printed = float(text)
    if (value == 0 or printed == 0) and "." not in text:
        return printed == value
    if dec is None and sig is None:
        mantissa = text.lower().split("e")[0].lstrip("+-")
        digits = mantissa.replace(".", "").lstrip("0")
        exponent = int(text.lower().split("e")[1]) if "e" in text.lower() else 0
        if "." in mantissa:
            dec = len(mantissa.split(".")[1]) - exponent
        else:
            dec = -exponent
        if not digits:
            return value == 0
    tol = 0.5 * 10 ** (-dec) if dec is not None else \
        0.5 * 10 ** (math.floor(math.log10(abs(value))) - sig + 1)
    return abs(printed - value) <= tol * (1 + 1e-9) + 1e-15


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, TOP / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def import_e25():
    """`calibration` and `deviations` of E25, which give the deviations of the cells."""
    for p in (str(TOP / "experiments/E25"), str(TOP / "src")):
        if p not in sys.path:
            sys.path.insert(0, p)
    import E25_measured_devices as e25            # noqa: E402
    return e25


class Slices:
    """What `deviations` of E25 needs from an array: the bit slices of its matrix."""

    def __init__(self, slices):
        self.slices = slices


_CAL = {}


def e25_deviations(e25, d, c, r, k, stg):
    """D[stage][time][slice] from `deviations` of E25 at the generators of the protocol."""
    name = DEVICES[d]
    if name not in _CAL:
        _CAL[name] = e25.calibration(name, 1)
    return [e25.deviations(Slices(stg.slices), name, 1, _CAL[name],
                           np.random.default_rng((DEVICE_SEED, d, c, r, k, s)), CALIBRATIONS[c],
                           np.random.default_rng((DEVICE_SEED, d, c, r, k, s, 7)))
            for s in range(stg.L)]


_MEANS = {}


def my_deviations(fits, d, c, r, k, stg):
    """The same deviations, built with the device fits of the independent check of E25.

    The draws follow the order of E25: for every slice, least significant first, the
    programming noise, the drift exponent and the read noise of its r x r cells; the
    population means come from 200 000 cells of each level drawn in the same order at the
    generator of E25. Conductances are in uS here and relative to g_max in E25; the
    deviations in levels do not depend on that scale."""
    name = DEVICES[d]
    m = fits.MODELS[name]
    if name not in _MEANS:
        seed, cells = E25_POPULATION
        rng = np.random.default_rng(list(seed))
        target = np.repeat(np.array([[0.0], [1.0]]), cells, axis=1) * m["g_max"]
        prog = fits.programmed(m, target, rng.standard_normal(target.shape))
        nu = fits.drift_exponent(m, target, rng.standard_normal(target.shape))
        eta = rng.standard_normal(target.shape)
        _MEANS[name] = np.array([fits.read(m, prog, nu, t, eta).mean(axis=1) for t in TIMES_S]).T
    means = _MEANS[name]
    how = fits.POPULATION if c == 0 else fits.PER_LINE
    out = []
    for s in range(stg.L):
        rng = np.random.default_rng((DEVICE_SEED, d, c, r, k, s))
        per_time = [[] for _ in TIMES_S]
        for w in stg.slices:
            target = w * m["g_max"]
            prog = fits.programmed(m, target, rng.standard_normal(w.shape))
            nu = fits.drift_exponent(m, target, rng.standard_normal(w.shape))
            eta = rng.standard_normal(w.shape)
            for j, t in enumerate(TIMES_S):
                g = fits.read(m, prog, nu, t, eta)
                per_time[j].append(fits.deviations(g, w.astype(float), 1, how, means[:, j]))
        out.append(per_time)
    return out


def instance_name(key):
    d, c, r, k = key
    return f"{DEVICES[d]}_{c}_{r}_{k:03d}"


def parse_name(text):
    device, c, r, k = text.split("_")
    return DEVICES.index(device), int(c), int(r), int(k)


def all_keys():
    return [(d, c, r, k) for d in range(len(DEVICES)) for c in range(len(CALIBRATIONS))
            for r in RADICES for k in range(INSTANCES)]


def load_records(run, partial):
    """{(d, c, r, k): {name: array}} from records/instances.npz, or from partial/ with --partial."""
    records = {}
    if partial:
        for f in sorted((run / "partial").glob("*.npz")):
            with np.load(f) as z:
                records[parse_name(f.stem)] = {n: z[n] for n in z.files}
        return records, None
    raw = {}
    with np.load(run / "records" / "instances.npz") as z:
        for name in z.files:
            prefix, field = name.split("__", 1)
            records.setdefault(parse_name(prefix), {})[field] = z[name]
            raw[name] = prefix
    return records, raw


# ------------------------------------------------------------ 1. the run --
def part_run(rep, run, cfg, log_text, partial, e25):
    rep.note("1. the run")
    if cfg is None:
        rep.note("config.json is not there yet (the run is going): items 1.1 and 1.2 wait for it")
    else:
        conf = cfg.get("config", {})
        found = config_values(conf)
        mine = {"N": N, "q": Q, "w": W0, "radices": RADICES, "devices": DEVICES,
                "calibrations": CALIBRATIONS, "cell bits": 1, "instances": INSTANCES,
                "transforms": TRANSFORMS, "schemes": SCHEMES, "seed": DEVICE_SEED,
                "input seed": INPUT_SEED, "times": TIMES_S}
        bad = [f"{k}: protocol {mine[k]} / config {found[k]}" for k in mine
               if k in found and not same_value(found[k], mine[k])]
        absent = [k for k in mine if k not in found]
        rep.item(not bad and len(found) >= 10, "1.1 config.json against the protocol",
                 (("; ".join(bad) + "; ") if bad else "")
                 + f"{len(found) - len(bad)} of {len(found)} parameters agree ("
                 + ", ".join(k for k in mine if k in found) + ")"
                 + (f"; not in config.json: {', '.join(absent)}" if absent else ""))
        files = cfg.get("files", {})
        present = {f: h for f, h in files.items() if (TOP / f).is_file()}
        differ = [f for f, h in present.items() if sha256(TOP / f) != h]
        needed = [f for f in (E25_CODE, "src/pcm_ntt/traces.py", "src/pcm_ntt/crossbar.py",
                              "src/pcm_ntt/devices.py") if f in files]
        rep.item(not differ and present, "1.2 SHA-256 of the files of the run that are in this tree",
                 f"{len(present)} of {len(files)} files compared, {len(differ)} differ"
                 + (f" ({', '.join(differ)})" if differ else "")
                 + f"; among them the files whose code this check calls: {', '.join(needed) or 'none'}")
    if e25 is not None:
        times = list(e25.C.TIMES_S.values())
        rep.item(same_value(times, TIMES_S) and list(e25.C.TIMES_S) == TIMES
                 and list(e25.C.MODELS) == DEVICES and e25.C.CALIBRATIONS[:2] == CALIBRATIONS
                 and e25.OMEGA == W0,
                 "1.3 the five times, the devices, the two calibrations and the root w of E25, which "
                 "its `deviations` uses, are those of the protocol",
                 f"times {', '.join(e25.C.TIMES_S)} ({', '.join(f'{v:g} s' for v in times)}); w {e25.OMEGA}")
    lines = log_text.splitlines()
    head = lines[0] if lines else ""
    r0 = {r: re.search(rf"R0 radix {r}: \d+ stages give the transform: True", log_text) is not None
          for r in RADICES}
    done = bool(lines) and lines[-1].endswith("] done")
    stamps = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d:\d\d):\d\d JST\]", log_text, re.M)
    if partial:
        rep.item(f"E29 run {run.name}" in head and all(r0.values()),
                 "1.4 the log names the run and has R0 True for both radices",
                 f"{len(lines)} lines, last: {lines[-1][27:] if lines else 'none'}")
    else:
        progress = re.findall(r"instances done: (\d+) of (\d+)", log_text)
        rep.item(f"E29 run {run.name}" in head and all(r0.values()) and done
                 and progress and progress[-1] == (str(len(all_keys())),) * 2,
                 "1.4 the log names the run, has R0 True for both radices, counts all instances done "
                 "and ends with done", f"{len(lines)} lines, from {stamps[0] if stamps else '?'} to "
                 f"{stamps[-1] if stamps else '?'} JST, last count "
                 f"{' of '.join(progress[-1]) if progress else 'none'}")


def config_values(conf):
    """The parameters of config.json under the names I compare."""
    out = {}
    lower = {k.lower(): v for k, v in conf.items()}
    for mine, names in (("N", ["n"]), ("q", ["q"]), ("w", ["omega", "w", "root"]),
                        ("radices", ["radices", "radix"]), ("devices", ["models", "devices"]),
                        ("calibrations", ["calibrations"]), ("cell bits", ["cell_bits"]),
                        ("times", ["times_s", "times"]), ("instances", ["instances"]),
                        ("transforms", ["transforms", "batch", "inputs"]), ("schemes", ["schemes"]),
                        ("seed", ["seed", "device_seed"]), ("input seed", ["input_seed", "inputs_seed"])):
        for n in names:
            if n in lower:
                v = lower[n]
                out[mine] = list(v.values()) if isinstance(v, dict) else v
                break
    return out


def same_value(a, b):
    if isinstance(b, list):
        return isinstance(a, (list, tuple)) and len(a) == len(b) and all(same_value(x, y) for x, y in zip(a, b))
    if isinstance(b, float) or isinstance(a, float):
        return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(b)))
    return a == b


# -------------------------------------------------------------- 2. R1 --
class RecordingArray:
    """Stands in for the array of `staged_ntt`: keeps every sub-transform it is given."""

    def __init__(self, stg):
        self.stg, self.calls = stg, []

    def mvm(self, blk, t=1.0):
        self.calls.append(np.array(blk, dtype=np.int64))
        return self.stg.product(np.array(blk, dtype=np.int64)[:, None])[:, 0]


def part_r1(rep, e25, fits, records, keys):
    rep.note("2. R1: staging, references and the first stage")
    sys.path.insert(0, str(TOP / "src"))
    from pcm_ntt.crossbar import staged_ntt  # noqa: E402
    from pcm_ntt.traces import TraceModel  # noqa: E402
    W = ntt_matrix()
    rng = np.random.default_rng(MY_SEED)
    stgs = {r: Staging(r) for r in RADICES}
    detail = []
    ok = multiplicative_order(W0) == N
    for r, stg in stgs.items():
        rebuilt = sum(sl << s for s, sl in enumerate(stg.slices))
        inverse = np.array([[pow(stg.wr, (-a * b) % r, Q) for b in range(r)] for a in range(r)])
        ok &= (multiplicative_order(stg.wr) == r and np.array_equal(rebuilt, stg.F)
               and np.array_equal(stg.F, stg.F.T) and np.all(stg.F < 2 ** BITS)
               and np.array_equal(stg.F @ inverse % Q, r * np.eye(r, dtype=np.int64)))
        detail.append(f"radix {r}: w_r = {stg.wr} of order {multiplicative_order(stg.wr)}")
    rep.item(ok, "2.1 w = 5685 of order 256; F_r[a][b] = w_r^(ab) of order r, symmetric, inverse "
             "r^-1 F_r(w_r^-1), 13 slices of 1-bit cells that add up to F_r",
             "; ".join(detail))

    for r, stg in stgs.items():
        unit = np.eye(N, dtype=np.int64)
        x = rng.integers(0, Q, (N, TRANSFORMS))
        _, got_unit = stg.exact(unit)
        _, got = stg.exact(x)
        bad = int(np.count_nonzero(got_unit != W)) + int(np.count_nonzero(got != W @ x % Q))
        rep.item(bad == 0, f"2.2 radix {r}: {stg.L} stages of {stg.blocks} exact sub-transforms of "
                 f"{r} points give W x mod q",
                 f"the 256 unit vectors (the whole matrix) and {TRANSFORMS} random inputs, "
                 f"{N * (N + TRANSFORMS)} coefficients, {bad} differ")

    for r, stg in stgs.items():
        bad, compared = 0, 0
        for _ in range(4):
            x = rng.integers(0, Q, N)
            array = RecordingArray(stg)
            theirs = staged_ntt(x, r, Q, W0, N, array)
            states, mine = stg.exact(x[:, None])
            for st in range(stg.L):
                calls = array.calls[st * stg.blocks:(st + 1) * stg.blocks]
                mine_blocks = sorted(map(tuple, stg.inputs(states[st], st)[:, :, 0].T.tolist()))
                bad += mine_blocks != sorted(map(tuple, np.array(calls).tolist()))
                compared += 1
            bad += int(np.count_nonzero(theirs != mine[:, 0]))
        rep.item(bad == 0 and len(array.calls) == stg.L * stg.blocks,
                 f"2.3 radix {r}: my staging gives, stage by stage, the twiddled sub-transforms of "
                 "pcm_ntt.crossbar.staged_ntt", f"{compared} stages of 4 inputs, {bad} differ")

    rows = []
    for r, stg in stgs.items():
        rows.append((r, stg.L, stg.blocks, stg.twiddle_products(), stg.conversions()))
    want = {16: (2, 16, 225, 86528), 4: (4, 64, 513, 173056)}
    ok = all(row[1:] == want[row[0]] for row in rows) and SINGLE_ARRAY == 23296
    rep.item(ok, "2.4 stages, sub-transforms per stage, twiddle products other than 1 and conversions "
             "per transform (protocol: 225 and 513; 86 528, 173 056 against 23 296)",
             "; ".join(f"radix {r}: {L} x {b}, {t} products, {c} conversions" for r, L, b, t, c in rows)
             + f"; one array of 256 rows of 2-bit cells {SINGLE_ARRAY}")

    bad = 0
    for r, stg in stgs.items():
        u = rng.integers(0, Q, (r, 4096))
        bad += int(np.count_nonzero(stg.Z[:4] @ stg.product(u) % Q != r * u[:4] % Q))
    rep.item(bad == 0, "2.5 collapsed references: sum_k w_r^(-jk) (F_r u)_k = r u_j, j = 0 to 3, "
             "both radices", f"{2 * 4 * 4096} values, {bad} differ")

    # one instance per device, calibration and radix: k = 0
    dev_diff, dev_values, tm_bad, tm_values, own_bad, rec_bad, clipped = 0.0, 0, 0, 0, 0, [], 0
    lines, events_first = [], []
    for key in keys:
        d, c, r, k = key
        stg = stgs[r]
        D = e25_deviations(e25, d, c, r, k, stg)
        Dm = my_deviations(fits, d, c, r, k, stg)
        for st in range(stg.L):
            for j in range(len(TIMES)):
                for s in range(BITS):
                    dev_diff = max(dev_diff, float(np.max(np.abs(D[st][j][s] - Dm[st][j][s]))))
                    dev_values += D[st][j][s].size
        model = TraceModel(stg.F, Q, 1, 1)
        tm_bad += not all(np.array_equal(a, b) for a, b in zip(model.slices, stg.slices))
        by_time = []
        for j in range(len(TIMES)):
            # the first stage sees the same inputs under every scheme
            U0 = stg.inputs(stg.start(device_inputs(d, c, r, k, j)), 0).reshape(r, -1)
            e_mine, n_mine = array_errors(D[0][j], U0)
            ev = model.run(D[0][j], U0)
            e_tm = model.output_error(ev, U0.shape[1])
            tm_bad += int(np.count_nonzero(e_mine != e_tm)) + int(n_mine.sum() != len(ev[0]))
            tm_values += e_mine.size + 1
            e_own, n_own = array_errors(Dm[0][j], U0)
            own_bad += int(np.count_nonzero(e_own != e_mine)) + int(n_own.sum() != n_mine.sum())
            by_time.append(int(n_mine.sum()))
            clipped += outside_converter(stg, D[0][j], U0)
            if j == 0:
                first = (int(n_mine.sum()), int(np.count_nonzero(np.any(e_mine != 0, axis=0))), U0.shape[1])
        events_first.append(sum(by_time))
        x = device_inputs(d, c, r, k, 0)
        events, erroneous, _ = no_check_run(stg, [D[st][0] for st in range(stg.L)], x)
        rec = records.get(key)
        if rec is not None:
            got = (sum(events), sum(erroneous))
            want = (int(rec["events"][0]), int(rec["erroneous_blocks"][0]))
            if got != want:
                rec_bad.append(f"{instance_name(key)} {got} / {want}")
        lines.append(f"{instance_name(key)}: time 0, first stage {first[0]} events, {first[1]} "
                     f"erroneous of {first[2]}; all stages {sum(events)} events "
                     f"({'+'.join(map(str, events))}), {sum(erroneous)} erroneous; records "
                     + (f"{int(rec['events'][0])}, {int(rec['erroneous_blocks'][0])}" if rec is not None
                        else "not there yet") + f"; first stage at the five times {by_time}")
    rep.item(dev_diff <= 1e-9, f"2.6 deviations of E25 at the generators of the protocol against my build "
             f"with the device fits of the check of E25 ({len(keys)} instances, every stage, slice and time)",
             f"{dev_values} values, largest difference {dev_diff:.2e} levels")
    rep.item(tm_bad == 0, "2.7 first stage at time 0 and at the four later times, my trace model "
             "against pcm_ntt.traces.TraceModel on the same deviations and inputs (slices, events, every "
             "output error)", f"{tm_values} values, {tm_bad} differ; {sum(events_first)} events in all")
    rep.item(own_bad == 0, "2.8 the same first stages from my own build of the deviations: the same "
             "events and output errors", f"{own_bad} differ")
    present = [key for key in keys if key in records]
    rep.item(not rec_bad and len(present) == len(keys),
             "2.9 the whole transform at time 0 without a check, my trace model: events and erroneous "
             "sub-transforms against the records", f"{len(present)} of {len(keys)} instances in the records, "
             f"{len(rec_bad)} differ" + (f": {'; '.join(rec_bad)}" if rec_bad else ""))
    for line in lines:
        rep.note(line)
    rep.note(f"of the {sum(events_first)} events of these first stages, {clipped} have a code outside the "
             "range of a converter of log2(r) + 1 bits; the trace model, as in E1 and E25, has no bound")
    return stgs


# -------------------------------------------------------------- 3. R3 --
def search_tables(stg):
    """Every single error (any value) and every pair with values in A, by their syndromes."""
    r = stg.r
    v = np.arange(1, Q, dtype=np.int64)
    single = []
    for i in range(r):
        s = np.outer(stg.Z[:, i], v) % Q                               # (4, q - 1)
        single.append((s, np.full(v.size, i), v))
    s1 = np.concatenate([t[0] for t in single], axis=1)
    i1 = np.concatenate([t[1] for t in single])
    v1 = np.concatenate([t[2] for t in single])
    a, b = np.meshgrid(A_VALUES, A_VALUES, indexing="ij")
    a, b = a.ravel(), b.ravel()
    pairs = []
    for i in range(r):
        for j in range(i + 1, r):
            s = (np.outer(stg.Z[:, i], a) + np.outer(stg.Z[:, j], b)) % Q
            pairs.append((s, np.full(a.size, i), np.full(a.size, j), a, b))
    s2 = np.concatenate([t[0] for t in pairs], axis=1)
    p = [np.concatenate([t[n] for t in pairs]) for n in range(1, 5)]
    return (s1, i1, v1), (s2, *p)


def key_of(s, refs):
    k = np.zeros(s.shape[1], dtype=np.int64)
    for row in s[:refs]:
        k = k * Q + row
    return k


def search_decode(stg, tables, scheme, s):
    """Verdicts and corrections by search over the patterns a rule accepts."""
    (s1, i1, v1), (s2, pi, pj, pa, pb) = tables
    C = s.shape[1]
    verdict = np.full(C, 2, dtype=np.int64)
    corr = np.zeros((stg.r, C), dtype=np.int64)
    refs = 3 if scheme == THREE else 4
    clean = np.all(s[:refs] == 0, axis=0)
    keys1 = key_of(s1, refs)
    order = np.argsort(keys1)
    k = key_of(s, refs)
    at = np.clip(np.searchsorted(keys1[order], k), 0, len(order) - 1)
    hit = (keys1[order][at] == k) & ~clean
    if scheme == THREE:
        hit &= s[0] != 0                         # rule `all`: s0 = 0 with another syndrome is rejected
    cols = np.flatnonzero(hit)
    corr[i1[order][at][cols], cols] = v1[order][at][cols]
    verdict[hit] = 1
    if scheme == FOUR:
        keys2 = key_of(s2, 4)
        order2 = np.argsort(keys2)
        at2 = np.clip(np.searchsorted(keys2[order2], k), 0, len(order2) - 1)
        hit2 = (keys2[order2][at2] == k) & ~clean & ~hit
        cols = np.flatnonzero(hit2)
        sel = order2[at2][cols]
        corr[pi[sel], cols] = pa[sel]
        corr[pj[sel], cols] = pb[sel]
        verdict[hit2] = 1
    verdict[clean] = 0
    return verdict, corr


def part_decoders(rep, stgs):
    rep.note("3. R3: decoders and the sample of instances")
    rng = np.random.default_rng((MY_SEED, 3))
    for r, stg in stgs.items():
        tables = search_tables(stg)
        (s1, i1, v1), (s2, pi, pj, pa, pb) = tables
        # every single error and every pair with values in A
        e1 = np.zeros((r, s1.shape[1]), dtype=np.int64)
        e1[i1, np.arange(s1.shape[1])] = v1
        e2 = np.zeros((r, s2.shape[1]), dtype=np.int64)
        e2[pi, np.arange(s2.shape[1])] = pa
        e2[pj, np.arange(s2.shape[1])] = pb
        bad = []
        for label, e in (("single", e1), ("pair in A", e2)):
            s = stg.Z @ e % Q
            for scheme in (S0_ALONE, S1_ALONE, THREE, FOUR):
                verdict, corr = decide(stg, scheme, s)
                if scheme == S0_ALONE:
                    want = np.where(s[0] == 0, 0, 2)
                elif scheme == S1_ALONE:
                    want = np.where(s[1] == 0, 0, 2)
                elif scheme == THREE:
                    want = np.full(e.shape[1], 1 if label == "single" else 2)
                else:
                    want = np.ones(e.shape[1], dtype=np.int64)
                n = int(np.count_nonzero(verdict != want))
                if want.min() == 1:                     # corrections must be the error itself
                    n += int(np.count_nonzero(np.any(corr != e, axis=0) & (want == 1)))
                if n:
                    bad.append(f"{label} {SCHEMES[scheme]}: {n}")
        cancel = int(np.count_nonzero((pa + pb) % Q == 0))
        s0_clean = int(np.count_nonzero((stg.Z[0] @ e2 % Q) == 0))
        rep.item(not bad and cancel == s0_clean,
                 f"3.1 radix {r}: every single error ({e1.shape[1]}) and every pair with values in A "
                 f"({e2.shape[1]}): rule `all` repairs one and rejects every pair, rule 5 repairs both, "
                 "s0 and s1 alone are clean exactly where their syndrome is 0",
                 "; ".join(bad) if bad else
                 f"0 differ; s0 alone is clean on the {s0_clean} pairs b = -a")
        # random patterns of 1 to r errors with values in A, in A + A or uniform
        n = 60000
        weight = rng.integers(1, r + 1, n)
        e = np.zeros((r, n), dtype=np.int64)
        kind = rng.integers(0, 3, n)
        for col in range(n):
            pos = rng.choice(r, weight[col], replace=False)
            if kind[col] == 0:
                vals = rng.choice(A_VALUES, weight[col])
            elif kind[col] == 1:
                vals = (rng.choice(A_VALUES, weight[col]) + rng.choice(A_VALUES, weight[col])) % Q
            else:
                vals = rng.integers(1, Q, weight[col])
            e[pos, col] = vals
        e = e[:, np.any(e != 0, axis=0)]
        # errors that a rule must take for a correction it accepts: such a correction plus a
        # random vector with zero syndromes (none for four references and four points)
        made = []
        for refs, count in ((3, 3000), (4, 3000)):
            kernel = null_space(stg.Z[:refs])
            if kernel.shape[1] == 0:
                continue
            k = kernel @ rng.integers(0, Q, (kernel.shape[1], count)) % Q
            c = np.zeros((r, count), dtype=np.int64)
            pos = np.array([rng.choice(r, 2, replace=False) for _ in range(count)])
            c[pos[:, 0], np.arange(count)] = rng.choice(A_VALUES, count)
            if refs == 4:
                c[pos[:, 1], np.arange(count)] = rng.choice(A_VALUES, count)
            made.append((c + k) % Q)
        e = np.concatenate([e] + made, axis=1)
        s = stg.Z @ e % Q
        bad, accepted = 0, {}
        for scheme in (THREE, FOUR):
            mine = decide(stg, scheme, s)
            theirs = search_decode(stg, tables, scheme, s)
            bad += int(np.count_nonzero(mine[0] != theirs[0]))
            bad += int(np.count_nonzero(np.any(mine[1] != theirs[1], axis=0)))
            accepted[SCHEMES[scheme][:12]] = int(np.count_nonzero(
                (mine[0] == 1) & np.any(mine[1] != e, axis=0)))
        # four references on four points see the whole error: rule 5 can then never repair wrongly
        expected = accepted["3 references"] > 0 and ((accepted["4 references"] > 0) == (r > 4))
        rep.item(bad == 0 and expected,
                 f"3.2 radix {r}: rule `all` and rule 5 equal a search over the corrections they accept, "
                 f"on {e.shape[1]} errors: random ones of 1 to {r} coefficients (values in A, A + A or "
                 "uniform) and corrections plus a vector of zero syndromes",
                 f"{bad} differ (verdicts and corrections); wrong repairs among them: "
                 + ", ".join(f"{k} {v}" for k, v in accepted.items()))


def choose_sample(records):
    """Per device, calibration and radix: the instance with the most events, the one with the most
    silent sub-transforms under s0 alone and the first one with a wrong transform under three or
    four references, where they differ."""
    chosen = []
    for d in range(len(DEVICES)):
        for c in range(len(CALIBRATIONS)):
            for r in RADICES:
                keys = [key for key in records if key[:3] == (d, c, r)]
                if not keys:
                    continue
                pick = [max(keys, key=lambda kk: (int(records[kk]["events"].sum()), -kk[3]))]
                s0 = [kk for kk in keys if records[kk]["blocks"][:, S0_ALONE, SILENT].sum() > 0]
                if s0:
                    pick.append(max(s0, key=lambda kk: (int(records[kk]["blocks"][:, S0_ALONE, SILENT].sum()),
                                                        -kk[3])))
                bad = [kk for kk in keys if records[kk]["wrong"][:, THREE:].sum() > 0]
                if bad:
                    pick.append(min(bad))
                for kk in pick:
                    if kk not in chosen:
                        chosen.append(kk)
    return chosen


def part_sample(rep, e25, stgs, records, sample):
    if not sample:
        rep.note("no instance rebuilt (--sample none)")
        return
    total_bad, total_values, t0 = 0, 0, time.time()
    for key in sample:
        d, c, r, k = key
        stg = stgs[r]
        D = e25_deviations(e25, d, c, r, k, stg)
        xs = [device_inputs(d, c, r, k, j) for j in range(len(TIMES))]
        mine = simulate(stg, D, xs)
        rec = records[key]
        differ, values = {}, 0
        for n in RECORD_NAMES:
            a, b = mine[n], np.asarray(rec[n])
            values += a.size
            differ[n] = a.size if a.shape != b.shape else int(np.count_nonzero(a != b))
        bad = sum(differ.values())
        total_bad += bad
        total_values += values
        b = mine["blocks"]
        rep.item(bad == 0, f"3.3 {instance_name(key)}: every scheme and time rebuilt end to end against "
                 "the records (events, erroneous_blocks, blocks, wrong, recomputed_transforms)",
                 f"{values} values, {bad} differ"
                 + (" (" + ", ".join(f"{n} {v}" for n, v in differ.items() if v) + ")" if bad else "")
                 + f"; events {mine['events'].tolist()}, wrong without a check "
                 f"{mine['wrong'][:, NO_CHECK].tolist()}, silent under s0 alone "
                 f"{b[:, S0_ALONE, SILENT].tolist()}, wrong under s0/s1/3/4 references "
                 f"{mine['wrong'][:, 1:].sum(axis=0).tolist()}")
    rep.item(total_bad == 0 and sample, f"3.4 the sample: {len(sample)} instances rebuilt",
             f"{total_values} values, {total_bad} differ, {time.time() - t0:.0f} s")


# --------------------------------------------------------- 4. the records --
SHAPES = {"events": (len(TIMES),), "erroneous_blocks": (len(TIMES),),
          "blocks": (len(TIMES), len(SCHEMES), len(OUTCOMES)),
          "wrong": (len(TIMES), len(SCHEMES)), "recomputed_transforms": (len(TIMES), len(SCHEMES))}


def per_transform_blocks(r):
    return round(math.log(N, r)) * N // r


def part_records(rep, records, raw, run, partial):
    rep.note("4. the records")
    keys = all_keys()
    present = [k for k in keys if k in records]
    extra = [k for k in records if k not in keys]
    if partial:
        rep.note(f"instance files of partial/: {len(present)} of {len(keys)} instances")
    else:
        names = sorted(raw)
        mine = sorted(f"{instance_name(k)}__{n}" for k in keys for n in RECORD_NAMES)
        rep.equal("4.1 names of records/instances.npz: <device>_<c>_<r>_<k>__<entry> for every "
                  "device, calibration, radix and instance and the five entries", mine, names)
    rep.item(not extra and all(set(records[k]) == set(RECORD_NAMES) for k in present) and present,
             "4.2 every instance has exactly the five entries of the protocol",
             f"{len(present)} instances, {len(extra)} not in the plan")
    bad = sum(np.asarray(records[k][n]).shape != SHAPES[n] for k in present for n in RECORD_NAMES)
    rep.item(bad == 0, "4.3 shapes: events and erroneous_blocks (times), blocks (times x schemes x "
             "outcomes), wrong and recomputed_transforms (times x schemes)",
             f"{len(present) * len(RECORD_NAMES)} arrays, {bad} differ")

    checks = {}

    def add(text, holds):
        holds = np.asarray(holds, dtype=bool)
        values, failed = checks.get(text, (0, 0))
        checks[text] = (values + holds.size, failed + int(np.count_nonzero(~holds)))

    for k in present:
        rec = records[k]
        r = k[2]
        per = per_transform_blocks(r)
        b, w, rt = rec["blocks"], rec["wrong"], rec["recomputed_transforms"]
        ev, eb = rec["events"], rec["erroneous_blocks"]
        rejected = b[..., RECOMPUTED] + b[..., FALSE_ALARM]
        accepted = b[..., SILENT] + b[..., WRONG_REPAIR]
        add("4.4 the outcomes of a time and scheme add up to the sub-transforms of 1024 transforms "
            "(32 or 256 per transform)", b.sum(axis=-1) == TRANSFORMS * per)
        add("4.5 without a check every sub-transform is right or silent, and the silent ones are "
            "the erroneous_blocks", (b[:, NO_CHECK, [REPAIRED, RECOMPUTED, FALSE_ALARM, WRONG_REPAIR]]
                                     .sum(axis=-1) == 0) & (b[:, NO_CHECK, SILENT] == eb))
        add("4.6 no false alarm (an output without error has zero syndromes)", b[..., FALSE_ALARM] == 0)
        add("4.7 one reference never repairs", b[:, [S0_ALONE, S1_ALONE]][..., [REPAIRED, WRONG_REPAIR]] == 0)
        add("4.8 erroneous sub-transforms <= events; no event: every sub-transform right and no "
            "transform wrong or recomputed",
            (eb <= ev) & np.where(ev == 0, (b[..., RIGHT].sum(axis=1) == len(SCHEMES) * TRANSFORMS * per)
                                  & (w.sum(axis=1) == 0) & (rt.sum(axis=1) == 0), True))
        add("4.9 transforms with a recomputation: none without a check; 0 exactly when no "
            "sub-transform is rejected; between rejected / (sub-transforms per transform) and rejected",
            (rt[:, NO_CHECK] == 0) & ((rt == 0) == (rejected == 0))
            & (rt * per >= rejected) & (rt <= np.minimum(rejected, TRANSFORMS)))
        add("4.10 a wrong transform needs a sub-transform accepted wrongly: wrong <= silent + "
            "wrong repairs, and wrong <= 1024", (w <= accepted) & (w <= TRANSFORMS))
    for text, (values, failed) in checks.items():
        rep.item(failed == 0 and values > 0, text, f"{values} values, {failed} fail")
    if not partial and (run / "partial").is_dir():
        files = sorted((run / "partial").glob("*.npz"))
        bad = 0
        for f in files:
            with np.load(f) as z:
                key = parse_name(f.stem)
                bad += key not in records or any(not np.array_equal(z[n], records[key][n]) for n in z.files)
        rep.item(bad == 0, "4.11 the instance files of partial/ equal the records",
                 f"{len(files)} files, {bad} differ")


# ------------------------------------------------------- 5. system.csv --
def bootstrap_shares(wrong, rng, replicates=20000):
    """Shares of wrong transforms of bootstrap replicates over the instances."""
    n = len(wrong)
    pick = rng.integers(0, n, (replicates, n))
    return wrong[pick].sum(axis=1) / (n * TRANSFORMS)


def binomial_cdf(k, n, p):
    """P(X <= k) for X ~ Binomial(n, p), summed in logarithms."""
    i = np.arange(k + 1, dtype=float)
    log_choose = np.concatenate([[0.0], np.cumsum(np.log((n - i[1:] + 1) / i[1:]))])
    terms = log_choose + i * np.log(p) + (n - i) * np.log1p(-p)
    top = terms.max()
    return float(np.exp(top) * np.exp(terms - top).sum())


def exact_upper(k, n):
    """For k = 0 the one-sided 95 % upper limit 1 - 0.05^(1/n); otherwise the upper end of the
    Clopper-Pearson 95 % interval (2.5 % in the upper tail)."""
    if k == 0:
        return 1 - 0.05 ** (1 / n)
    if k == n:
        return 1.0
    low, high = math.log(k / n), 0.0                  # in log p; P(X <= k) falls with p
    for _ in range(100):
        middle = (low + high) / 2
        low, high = (middle, high) if binomial_cdf(k, n, math.exp(middle)) > 0.025 else (low, middle)
    return math.exp((low + high) / 2)


def my_system(records, stgs):
    """My rows of system.csv: (radix, device, calibration, time, scheme) -> quantities."""
    rows = {}
    for r in RADICES:
        per = per_transform_blocks(r)
        for d, name in enumerate(DEVICES):
            for c, cal in enumerate(CALIBRATIONS):
                keys = [(d, c, r, k) for k in range(INSTANCES) if (d, c, r, k) in records]
                if not keys:
                    continue
                n = len(keys) * TRANSFORMS
                ev = np.array([records[k]["events"] for k in keys])
                eb = np.array([records[k]["erroneous_blocks"] for k in keys])
                b = np.array([records[k]["blocks"] for k in keys])
                w = np.array([records[k]["wrong"] for k in keys])
                rt = np.array([records[k]["recomputed_transforms"] for k in keys])
                for j, t in enumerate(TIMES):
                    for m, scheme in enumerate(SCHEMES):
                        out = {"instances": len(keys), "transforms": n,
                               "events_per_transform": ev[:, j].sum() / n,
                               "erroneous_per_transform": eb[:, j].sum() / n,
                               "sub_transforms": per}
                        for o, label in enumerate(OUTCOMES):
                            out[f"{label}_per_transform"] = b[:, j, m, o].sum() / n
                            out[f"{label}_count"] = int(b[:, j, m, o].sum())
                        out["recomputed_per_transform_any"] = (b[:, j, m, RECOMPUTED].sum()
                                                               + b[:, j, m, FALSE_ALARM].sum()) / n
                        out["recomputed_transforms"] = int(rt[:, j, m].sum())
                        out["recomputed_share"] = rt[:, j, m].sum() / n
                        out["wrong"] = int(w[:, j, m].sum())
                        out["wrong_share"] = w[:, j, m].sum() / n
                        out["wrong_per_instance"] = w[:, j, m]
                        out["zero_upper"] = 1 - 0.05 ** (1 / n)
                        out["conversions"] = stgs[r].conversions()
                        out["twiddle_products"] = stgs[r].twiddle_products()
                        rows[(r, name, cal, t, scheme)] = out
    return rows


def gates_from_records(records):
    present = [k for k in all_keys() if k in records]
    g1 = bool(present) and all(int(records[k]["wrong"][:, THREE].sum()) == 0 for k in present)
    g2 = bool(present) and all(int(records[k]["wrong"][:, FOUR].sum()) == 0 for k in present)
    return g1, g2


def part_system(rep, run, records, stgs, cfg, log_text, partial, report=True):
    """Part 5 (report) or only my rows and the rows of system.csv for part 6."""
    mine = my_system(records, stgs)
    path = run / "system.csv"
    rows = read_csv(path) if path.is_file() and not partial else None
    if not report:
        return mine, rows
    rep.note("5. system.csv from the records, and the gates")
    g1, g2 = gates_from_records(records)
    wrong3 = sum(v["wrong"] for k, v in mine.items() if k[4] == SCHEMES[THREE])
    wrong4 = sum(v["wrong"] for k, v in mine.items() if k[4] == SCHEMES[FOUR])
    rep.note(f"from the records: G1 {'PASS' if g1 else 'FAIL'} ({wrong3} wrong transforms with three "
             f"references), G2 {'PASS' if g2 else 'FAIL'} ({wrong4} with four)")
    if rows is None:
        rep.note("system.csv is not there yet: the recount waits for the end of the run")
        return mine, rows
    compare_system(rep, rows, mine, log_text)
    gates = (cfg or {}).get("gates", {})
    logged = dict(re.findall(r"^\[[^\]]+\] (G\d_\S+): (PASS|FAIL)$", log_text, re.M))
    for number, value in ((1, g1), (2, g2)):
        name_cfg = [k for k in gates if k.startswith(f"G{number}_")]
        name_log = [k for k in logged if k.startswith(f"G{number}_")]
        stored = gates.get(name_cfg[0]) if name_cfg else None
        written = logged.get(name_log[0]) if name_log else None
        rep.item(stored is value and written == ("PASS" if value else "FAIL"),
                 f"5.{number + 5} G{number} evaluated from the records agrees with config.json and the "
                 f"log (the gate itself: {'PASS' if value else 'FAIL'})",
                 f"mine {'PASS' if value else 'FAIL'}, config.json {stored}, log {written}; wrong "
                 f"transforms with {number + 2} references: {(wrong3, wrong4)[number - 1]}")
    for scheme in (THREE, FOUR):
        where = [f"radix {k[0]} {k[1]} {k[2]} {k[3]}: {v['wrong']} ({v['wrong repair_count']} wrong "
                 f"repairs, {v['silent_count']} silent)" for k, v in mine.items()
                 if k[4] == SCHEMES[scheme] and v["wrong"]]
        rep.note(f"wrong transforms with {SCHEMES[scheme]}: " + ("; ".join(where) or "none"))
    return mine, rows


SYSTEM_KEYS = ["radix", "device", "calibration", "time", "scheme"]
SYSTEM_COUNTS = {"stages": None, "conversions": "conversions", "twiddle_products": "twiddle_products",
                 "transforms": "transforms", "blocks_per_transform": "sub_transforms",
                 "silent_blocks": "silent_count", "wrong_repairs": "wrong repair_count",
                 "wrong_transforms": "wrong"}
SYSTEM_RATES = {"events_per_transform": "events_per_transform",
                "erroneous_blocks_per_transform": "erroneous_per_transform",
                **{f"{o.replace(' ', '_')}_per_transform": f"{o}_per_transform" for o in OUTCOMES},
                "transforms_recomputed_share": "recomputed_share", "wrong_share": "wrong_share"}
SYSTEM_LIMITS = ["wrong_lo", "wrong_hi", "wrong_exact_hi"]
WRONG_COLUMN = "wrong_transforms"
G2_NAME = "G2_no_wrong_transform_with_four_references"
BOOT_PROTOCOL = (4000, 1)        # replicates and generator of the bootstrap of the protocol


def compare_system(rep, rows, mine, log_text):
    """Every column of system.csv from my rows."""
    columns = list(rows[0])
    known = SYSTEM_KEYS + list(SYSTEM_COUNTS) + list(SYSTEM_RATES) + SYSTEM_LIMITS
    unknown = [c for c in columns if c not in known]
    order = [(r, n, cal, t, s) for r in RADICES for n in DEVICES for cal in CALIBRATIONS
             for t in TIMES for s in SCHEMES]
    keys = [(int(row["radix"]), row["device"], row["calibration"], row["time"], row["scheme"])
            for row in rows]
    rep.item(keys == order and not unknown, "5.1 system.csv: one row per radix, device, calibration, "
             "time and scheme, in the order of the plan, and no column I do not recount",
             f"{len(rows)} rows of {len(order)}, {len(columns)} columns"
             + (f"; columns not recounted: {', '.join(unknown)}" if unknown else ""))
    stages = {r: round(math.log(N, r)) for r in RADICES}
    bad, cells = [], 0
    for row, key in zip(rows, keys):
        m = mine.get(key)
        if m is None:
            bad.append(f"{key}: no records")
            continue
        for col, name in SYSTEM_COUNTS.items():
            if col not in row:
                continue
            want = stages[key[0]] if name is None else m[name]
            cells += 1
            if row[col] != str(int(want)):
                bad.append(f"{key} {col} {row[col]} / {want}")
        for col, name in SYSTEM_RATES.items():
            if col not in row:
                continue
            cells += 1
            if not agrees(row[col], float(m[name])):
                bad.append(f"{key} {col} {row[col]} / {float(m[name]):.6g}")
        if "wrong_exact_hi" in row:
            cells += 1
            hi = exact_upper(m["wrong"], m["transforms"])
            if not agrees(row["wrong_exact_hi"], hi):
                bad.append(f"{key} wrong_exact_hi {row['wrong_exact_hi']} / {hi:.6g}")
    rep.item(not bad and cells, "5.2 system.csv: every cell but the bootstrap limits recounted from the "
             "records (counts exactly, rates and shares to the digits printed; wrong_exact_hi: 1 - "
             "0.05^(1/n), n = 65 536, for a count of 0, else the Clopper-Pearson upper limit with 2.5 % in the "
             "tail)",
             f"{cells} cells, {len(bad)} differ" + (f": {'; '.join(bad[:8])}" if bad else ""))

    # a percentile bootstrap over the instances: first against my own bootstrap in distribution,
    # then exactly with the replicates and the generator of the protocol
    rng = np.random.default_rng((MY_SEED, 5))
    values, off = 0, []
    for row, key in zip(rows, keys):
        w = mine[key]["wrong_per_instance"].astype(float)
        boot = bootstrap_shares(w, rng)
        for col, level in (("wrong_lo", 0.025), ("wrong_hi", 0.975)):
            values += 1
            limit = float(row[col])
            unit = half_unit(row[col])
            below = np.mean(boot < limit - unit - 1e-15)
            up_to = np.mean(boot <= limit + unit + 1e-15)
            if not (below <= level + TOL_CDF and up_to >= level - TOL_CDF):
                off.append(f"{key} {col} {row[col]}: {below:.3f} below, {up_to:.3f} up to")
    rep.item(not off, f"5.3 system.csv: wrong_lo and wrong_hi at 2.5 % and 97.5 % of my bootstrap over "
             f"the instances (20 000 replicates, my generator; within +-{TOL_CDF})",
             f"{values} limits, {len(off)} off" + (f": {'; '.join(off[:6])}" if off else ""))
    reps, seed = BOOT_PROTOCOL
    differ = []
    for row, key in zip(rows, keys):
        w = mine[key]["wrong_per_instance"].astype(float)
        pick = np.random.default_rng(seed).integers(0, len(w), (reps, len(w)))
        share = w[pick].sum(axis=1) / (len(w) * TRANSFORMS)
        for col, q in (("wrong_lo", 2.5), ("wrong_hi", 97.5)):
            if not agrees(row[col], float(np.percentile(share, q))):
                differ.append(f"{key} {col}")
    rep.item(not differ, f"5.4 system.csv: wrong_lo and wrong_hi exactly, with {reps} replicates drawn by "
             f"default_rng({seed}) for every row, the 2.5 % and 97.5 % percentiles (protocol)",
             f"{2 * len(rows)} limits, {len(differ)} differ"
             + (f": {', '.join(differ[:6])}" if differ else ""))
    # the log holds the same table
    lines = [re.sub(r"^\[[^\]]+\] ", "", line) for line in log_text.splitlines()]
    start = lines.index("system") if "system" in lines else None
    logged = []
    if start is not None:
        for line in lines[start + 2:]:
            if not line.startswith("  "):
                break
            logged.append(" ".join(line.split()))
    words = [" ".join(" ".join(row[c] for c in columns).split()) for row in rows]
    header = " ".join(lines[start + 1].split()) if start is not None else ""
    rep.item(logged == words and header == " ".join(columns), "5.5 the table system of the log equals "
             "system.csv, cell by cell", f"{len(logged)} rows in the log, {len(words)} in system.csv, "
             f"{sum(a != b for a, b in zip(logged, words)) + abs(len(logged) - len(words))} differ")


def half_unit(text):
    """Half a unit of the last digit printed."""
    mantissa = text.lower().split("e")[0]
    exponent = int(text.lower().split("e")[1]) if "e" in text.lower() else 0
    places = len(mantissa.split(".")[1]) if "." in mantissa else 0
    return 0.5 * 10 ** (exponent - places)


# ------------------------------------------------------------ 6. Record --
NUMBER = r"(?<![\w.^])(\d{1,3}(?: \d{3})+(?:\.\d+)?|\d+(?:\.\d+)?(?:e[-+]?\d+)?)(?![\w])"
# not numbers of the Record: names in backticks, experiments, gates and checks, rules, syndromes,
# exponents and indices of formulas
NOT_NUMBERS = [r"`[^`]*`", r"\bE\d+(?:\.\d+)?\b", r"\b[GR]\d\b", r"\brule \d\b", r"\bs[0-3]\b",
               r"w_4\^\(-1\)", r"q\^3", r"\(q - 1\)", r"k \+ 2"]


def number_spans(text):
    """Positions of the numbers of a text, as the protocol writes them."""
    masked = text
    for pattern in NOT_NUMBERS:
        masked = re.sub(pattern, lambda m: " " * len(m.group(0)), masked)
    return [(m.start(1), m.end(1), m.group(1)) for m in re.finditer(NUMBER, masked)]


def number(text):
    return float(text.replace(" ", ""))


def part_record(rep, protocol_text, mine, rows, records, log_text, cfg, run):
    rep.note("6. R4: the Record")
    if "## Record" not in protocol_text:
        rep.note("the protocol has no Record yet: nothing to trace")
        return
    record = re.sub(r"\s+", " ", protocol_text.split("## Record", 1)[1]).strip()
    if rows is None or records is None:
        rep.item(False, "6.0 the Record needs system.csv and the records", "not there")
        return
    covered = []
    count = [0]

    def trace(label, snippet, ok, detail=""):
        count[0] += 1
        at = [m.start() for m in re.finditer(re.escape(snippet), record)]
        for a in at:
            covered.append((a, a + len(snippet)))
        rep.item(bool(at) and bool(ok), f"6.{count[0]} {label}",
                 detail + ("" if at else "; passage not found in the Record: " + snippet[:60]))

    def near(written, value):
        return value is not None and agrees(written.replace(" ", ""), float(value))

    table = {(int(r["radix"]), r["device"], r["calibration"], r["time"], r["scheme"]): r for r in rows}
    cal = {"population": CALIBRATIONS[0], "per line": CALIBRATIONS[1]}
    short = {"no check": SCHEMES[0], "s0 alone": SCHEMES[1], "s1 alone": SCHEMES[2],
             "3 references": SCHEMES[3], "4 references": SCHEMES[4]}

    def cell(r, dev, c, t, s, col):
        return table[(r, dev, cal.get(c, c), t, short.get(s, s))][col]

    def total(col, **where):
        out = 0
        for key, row in table.items():
            if all(dict(zip(("radix", "device", "calibration", "time", "scheme"), key))[k] == v
                   for k, v in where.items()):
                out += int(row[col])
        return out

    # the run
    stamps = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d:\d\d):\d\d JST\]", log_text, re.M)
    span = f"({stamps[0]} to {stamps[-1]} JST)" if stamps else "?"
    trace("the run and its times, from the first and the last line of the log",
          f"Run `{run.name}` {span}", True, f"log {span}")
    files = [run / "system.csv", run / "records" / "instances.npz",
             TOP / "logs" / "E29" / f"E29_{run.name}.log"]
    trace("the table, the records and the log it names are there",
          f"`results/E29/{run.name}/system.csv`, records `records/instances.npz`", all(f.is_file() for f in files),
          ", ".join(f.name for f in files))
    trace("R0 true for both radices (log)", "R0 true for both radices",
          all(re.search(rf"R0 radix {r}: \d+ stages give the transform: True", log_text) for r in RADICES))
    n_inst = len([k for k in all_keys() if k in records])
    trace("768 instances (2 radices x 3 devices x 2 calibrations x 64), records",
          "768 instances (2 radices x 3 devices x 2 calibrations x 64)",
          n_inst == 768 == len(RADICES) * len(DEVICES) * len(CALIBRATIONS) * INSTANCES, f"{n_inst} in the records")
    per_scheme = {s: total("transforms", scheme=s) for s in SCHEMES}
    per_radix = {(r, s): total("transforms", radix=r, scheme=s) for r in RADICES for s in SCHEMES}
    trace("1024 transforms per instance and time at 5 times: 3 932 160 per scheme, 1 966 080 per radix "
          "(column transforms)", "1024 transforms per instance and time at 5 times: 3 932 160 transforms "
          "per scheme, 1 966 080 per radix",
          (cfg or {}).get("config", {}).get("BATCH") == 1024 and len(TIMES) == 5
          and set(per_scheme.values()) == {3932160} and set(per_radix.values()) == {1966080},
          f"per scheme {sorted(set(per_scheme.values()))}, per radix and scheme {sorted(set(per_radix.values()))}")
    gates = (cfg or {}).get("gates", {})
    g1, g2 = gates_from_records(records)
    trace("G1 FAIL, G2 PASS (records, config.json, log)", "**G1 FAIL, G2 PASS.**",
          (g1, g2) == (False, True) and list(gates.values()) == [False, True]
          and re.search(r"G1_\S+: FAIL", log_text) and re.search(r"G2_\S+: PASS", log_text))

    # the table of wrong transforms, silent sub-transforms and wrong repairs
    for match in re.finditer(r"\| (16|4) \| ([^|]+?) \| ([\d ]+?) \| ([\d ]+?) \|([^|]*)\|", record):
        r, s, wrong, silent, repairs = match.groups()
        r, repairs = int(r), repairs.strip()
        got = (total("wrong_transforms", radix=r, scheme=short[s]),
               total("silent_blocks", radix=r, scheme=short[s]),
               total("wrong_repairs", radix=r, scheme=short[s]))
        written = (int(wrong.replace(" ", "")), int(silent.replace(" ", "")),
                   None if repairs in ("", "–") else int(repairs.replace(" ", "")))
        ok = got[:2] == written[:2] and (got[2] == written[2] if written[2] is not None
                                         else got[2] == 0 and s in ("no check", "s0 alone", "s1 alone"))
        trace(f"table, radix {r}, {s}: wrong transforms, silent sub-transforms, wrong repairs (sums of "
              "wrong_transforms, silent_blocks, wrong_repairs over devices, calibrations and times)",
              match.group(0), ok,
              f"written {written}, system.csv {got}" + ("; empty for a scheme that never repairs"
                                                          if written[2] is None else ""))
    trace("the header of the table", "(sums over devices, calibrations and times)", True)

    # four references
    four = [table[k] for k in table if k[4] == SCHEMES[FOUR]]
    n16 = sum(int(table[k]["transforms"]) for k in table if k[4] == SCHEMES[FOUR] and k[0] == 16)
    zero = 1 - 0.05 ** (1 / (INSTANCES * TRANSFORMS))
    zero16 = 1 - 0.05 ** (1 / n16)
    trace("four references: no wrong transform in any of the 60 cases and times; with radix 16 none in "
          "1 966 080 transforms, limit 1.52e-06, and 4.57e-05 for one case and time",
          "no wrong transform in any of the 60 cases and times. With radix 16 that is none in 1 966 080 "
          "transforms, a one-sided 95 % limit of 1.52e-06 per transform (4.57e-05 for one case and time)",
          len(four) == 60 and all(r["wrong_transforms"] == "0" for r in four) and n16 == 1966080
          and near("1.52e-06", zero16) and near("4.57e-05", zero)
          and all(r["wrong_exact_hi"] == "4.57e-05" for r in four),
          f"{len(four)} rows, {sum(int(r['wrong_transforms']) for r in four)} wrong; radix 16 {n16} transforms, "
          f"1 - 0.05^(1/n) = {zero16:.4g}; one case and time {zero:.4g}")
    rejected5 = sum(int(rec["blocks"][:, FOUR, RECOMPUTED].sum()) for k, rec in records.items() if k[2] == 16)
    from_table5 = sum(float(r["recomputed_per_transform"]) * int(r["transforms"]) for k, r in table.items()
                      if k[4] == SCHEMES[FOUR] and k[0] == 16)
    rate5 = (16 * (Q - 1) + math.comb(16, 2) * len(A_VALUES) ** 2) / Q ** 4
    trace("uniform syndromes: (n (q - 1) + C(n, 2) 50^2)/q^4 = 1.21e-10 with n = 16, over the 39.78 million "
          "sub-transforms rule 5 rejected with radix 16 (records and table), 0.0048 in all",
          "Uniform syndromes would let (n (q - 1) + C(n, 2) 50^2)/q^4 = 1.21e-10 of the 39.78 million "
          "sub-transforms that rule 5 rejected with radix 16 through, 0.0048 in all: the run bounds the rate "
          "at the limit above and no closer",
          len(A_VALUES) == 50 and near("1.21e-10", rate5) and near("39.78", rejected5 / 1e6)
          and near("39.78", from_table5 / 1e6) and near("0.0048", rate5 * rejected5),
          f"{rate5:.4g}, records {rejected5}, table {from_table5:.6g}, product {rate5 * rejected5:.4g}")
    four4 = [rec["blocks"][:, FOUR] for k, rec in records.items() if k[2] == 4]
    trace("radix 4: four references are the four inputs; the syndromes determine the error (the 4 x 4 "
          "weights are regular) and no repair of the run is wrong",
          "With radix 4 the four references are the four inputs of a sub-transform: the syndromes determine "
          "its error, and a repair that fits them is right",
          null_space(Staging(4).Z).shape[1] == 0 and sum(int(b[:, WRONG_REPAIR].sum()) for b in four4) == 0,
          f"null space of the weights: {null_space(Staging(4).Z).shape[1]} vectors; wrong repairs "
          f"{sum(int(b[:, WRONG_REPAIR].sum()) for b in four4)}, repairs {sum(int(b[:, REPAIRED].sum()) for b in four4)}")

    # three references
    three = {k: table[k] for k in table if k[4] == SCHEMES[THREE]}
    bad_rows = {k: r for k, r in three.items() if int(r["wrong_transforms"]) > 0}
    every = all(int(r["wrong_transforms"]) == int(r["wrong_repairs"]) and r["silent_blocks"] == "0"
                for r in three.values())
    radix16 = [k for k in three if k[0] == 16]
    eb = [float(table[k[:4] + (SCHEMES[NO_CHECK],)]["erroneous_blocks_per_transform"]) for k in bad_rows]
    trace("three references: 19 wrong transforms, each a wrong repair, none silent, all radix 16, in 12 of "
          "30 cases and times, 26.95 to 32 erroneous sub-transforms of 32 there",
          "**Three references**: 19 wrong transforms, every one from a wrong repair and none from a silent "
          "sub-transform, all with radix 16, in 12 of its 30 cases and times, each with 26.95 to 32 "
          "erroneous sub-transforms of 32 per transform",
          sum(int(r["wrong_transforms"]) for r in three.values()) == 19 and every
          and all(k[0] == 16 for k in bad_rows) and len(bad_rows) == 12 and len(radix16) == 30
          and eb and near("26.95", min(eb)) and near("32", max(eb)),
          f"{sum(int(r['wrong_transforms']) for r in three.values())} wrong in {len(bad_rows)} of {len(radix16)}, "
          f"erroneous per transform {min(eb):.4g} to {max(eb):.4g}")
    listed = {("hermes1", "per line", "0"): 1, ("hermes1", "per line", "1 h"): 2,
              ("hermes1", "per line", "1 day"): 3, ("hermes1", "per line", "30 days"): 1,
              ("hermes1", "population", "1 h"): 1, ("hermes1", "population", "30 days"): 1,
              ("hermes2", "population", "0"): 1, ("hermes2", "population", "1 day"): 3,
              ("hermes2", "population", "30 days"): 1, ("pcmlike", "population", "1 h"): 1,
              ("pcmlike", "per line", "30 days"): 2, ("pcmlike", "per line", "1 year"): 2}
    found = {(k[1], [c for c in cal if cal[c] == k[2]][0], k[3]): int(r["wrong_transforms"])
             for k, r in bad_rows.items()}
    trace("three references: the 12 cases and times and their wrong transforms, one by one",
          "`hermes1` per line 1, 2, 3 and 1 at time 0, 1 h, 1 day and 30 days; `hermes1` population 1 each "
          "at 1 h and 30 days; `hermes2` population 1, 3 and 1 at time 0, 1 day and 30 days; `pcmlike` "
          "population 1 at 1 h; `pcmlike` per line 2 each at 30 days and 1 year", found == listed,
          f"{len(found)} in system.csv, {len(listed)} written, "
          f"{sum(found.get(k) != v for k, v in listed.items()) + len(set(found) - set(listed))} differ")
    recomputed = sum(int(b[:, THREE, RECOMPUTED].sum()) for k, rec in records.items() if k[2] == 16
                     for b in [rec["blocks"]])
    from_table = sum(float(r["recomputed_per_transform"]) * int(r["transforms"]) for k, r in three.items()
                     if k[0] == 16)
    alarms = sum(int(rec["blocks"][..., FALSE_ALARM].sum()) for rec in records.values())
    trace("radix 16, three references: 41.39 million recomputed sub-transforms (records, and "
          "recomputed_per_transform x transforms of the table), no false alarm in the run",
          "With radix 16 this scheme recomputed 41.39 million wrong sub-transforms (no false alarm in the run)",
          near("41.39", recomputed / 1e6) and near("41.39", from_table / 1e6) and alarms == 0,
          f"records {recomputed}, table {from_table:.6g}, false alarms {alarms}")
    trace("E29.1 sorts them and the 19 wrong repairs (a pointer, no number)", "E29.1 sorts them and the 19 "
          "wrong repairs by the number and the values of their wrong coefficients", True)

    # without a check
    nc = lambda r, d, c, t, col: cell(r, d, c, t, "no check", col)  # noqa: E731
    trace("without a check, pcmlike per line, radix 16: wrong share 0.001556 at time 0 (0.001572 events per "
          "transform), 0.2276 at 1 h, 1 from 30 days; 1 at every time for hermes1",
          "the share of wrong transforms is 0.001556 for `pcmlike` per line at time 0 with radix 16 "
          "(0.001572 events per transform), 0.2276 at 1 h, and 1 from 30 days; it is 1 at every time for `hermes1`",
          near("0.001556", float(nc(16, "pcmlike", "per line", "0", "wrong_share")))
          and near("0.001572", float(nc(16, "pcmlike", "per line", "0", "events_per_transform")))
          and near("0.2276", float(nc(16, "pcmlike", "per line", "1 h", "wrong_share")))
          and all(float(nc(16, "pcmlike", "per line", t, "wrong_share")) == 1 for t in TIMES[3:])
          and all(float(nc(16, "hermes1", c, t, "wrong_share")) == 1 for c in cal for t in TIMES),
          f"{nc(16, 'pcmlike', 'per line', '0', 'wrong_share')}, "
          f"{nc(16, 'pcmlike', 'per line', '0', 'events_per_transform')}, "
          f"{nc(16, 'pcmlike', 'per line', '1 h', 'wrong_share')}")
    w4 = np.array([rec["wrong"][:, NO_CHECK] for k, rec in records.items() if k[2] == 4])
    trace("radix 4 without a check: an instance with a wrong transform has all 1024 wrong (records, wrong, "
          "scheme 0)", "With radix 4 a wrong array makes every transform of its instance wrong: the instances "
          "with wrong transforms have all 1024 wrong",
          np.all((w4 == 0) | (w4 == TRANSFORMS)), f"{w4.size} instance-times, "
          f"{int(np.count_nonzero((w4 != 0) & (w4 != TRANSFORMS)))} with another count")

    def all_wrong(d, c, t):
        j = TIMES.index(t)
        return sum(int(rec["wrong"][j, NO_CHECK] == TRANSFORMS) for k, rec in records.items()
                   if k[:3] == (DEVICES.index(d), c, 4))

    examples = (all_wrong("hermes2", 0, "1 day"), all_wrong("hermes2", 0, "30 days"),
                all_wrong("hermes1", 0, "1 year"), all_wrong("hermes1", 1, "1 year"))
    trace("radix 4: 2 of 64 instances all wrong for hermes2 population at 1 day and 30 days, 58 of 64 for "
          "hermes1 population at 1 year (none per line)",
          "(for example 2 of 64 for `hermes2` with the population calibration at 1 day and 30 days, 58 of 64 "
          "for `hermes1` with the population calibration at 1 year)", examples == (2, 2, 58, 0), f"{examples}")

    # one reference
    s16 = (total("silent_blocks", radix=16, scheme=SCHEMES[S1_ALONE]),
           total("silent_blocks", radix=16, scheme=SCHEMES[S0_ALONE]))
    trace("one reference, radix 16: silent sub-transforms s1 / s0 alone 8299 / 53 395",
          "with radix 16 s1 alone lets fewer wrong sub-transforms through than s0 alone (8299 against 53 395)",
          s16 == (8299, 53395), f"{s16}")
    s4 = (total("silent_blocks", radix=4, scheme=SCHEMES[S1_ALONE]),
          total("silent_blocks", radix=4, scheme=SCHEMES[S0_ALONE]))
    one = records[(DEVICES.index("pcmlike"), 0, 4, 16)]
    two = records[(DEVICES.index("hermes1"), 0, 4, 41)]
    j1, j0 = TIMES.index("1 year"), TIMES.index("0")
    got = (int(one["blocks"][j1, S1_ALONE, SILENT]), s4[0], int(one["wrong"][j1, S1_ALONE]),
           int(one["wrong"][j1, S0_ALONE]), int(two["blocks"][j0, S0_ALONE, SILENT]), s4[1])
    rest = (s4[0] - got[0], s4[1] - got[4])
    largest = {}
    for scheme in (S1_ALONE, S0_ALONE):
        cells = sorted(((int(rec["blocks"][j, scheme, SILENT]), instance_name(k), TIMES[j])
                        for k, rec in records.items() if k[2] == 4 for j in range(len(TIMES))), reverse=True)
        largest[scheme] = cells[:2]
    trace("one reference, radix 4: pcmlike_0_4_016 at 1 year 23 255 of the 23 858 silent under s1, 1024 wrong "
          "with s1 and none with s0; hermes1_0_4_041 at time 0 1174 of the 2362 of s0; the others 603 and 1188 "
          "(records)",
          "With radix 4 the counts are those of single arrays: one instance (`pcmlike`, population calibration, "
          "instance 16, 1 year) gives 23 255 of the 23 858 silent sub-transforms of s1 and has all 1024 "
          "transforms wrong with s1 alone and none with s0 alone; another (`hermes1`, population calibration, "
          "instance 41, time 0) gives 1174 of the 2362 of s0; the other instances give 603 with s1 and 1188 with s0",
          got == (23255, 23858, 1024, 0, 1174, 2362) and rest == (603, 1188)
          and largest[S1_ALONE][0][1:] == ("pcmlike_0_4_016", "1 year")
          and largest[S0_ALONE][0][1:] == ("hermes1_0_4_041", "0"),
          f"{got}, others {rest}; largest instance-times s1 {largest[S1_ALONE]}, s0 {largest[S0_ALONE]}")
    trace("a line of 4 cells with 1-bit digits sees 2^4 = 16 input patterns",
          "A line of 4 cells sees 16 input patterns", 2 ** 4 == 16 and Staging(4).r == 4, "2^4 = 16")
    stg = Staging(4)
    inv4 = pow(stg.wr, Q - 2, Q)
    weights = [int(v) for v in stg.Z[1]]
    equal = all((weights[k] + weights[k + 2]) % Q == 0 for k in (0, 1))
    opposite = all((weights[i] - weights[j]) % Q != 0 for i in range(4) for j in range(4) if i != j)
    trace("at 4 points the weights of s1 are 1, w_4^(-1), -1, -w_4^(-1); equal errors at k and k + 2 cancel "
          "in s1 and not in s0, opposite errors at two coordinates in s0 and not in s1 (arithmetic)",
          "At 4 points the weights of s1 are 1, w_4^(-1), -1 and -w_4^(-1): equal errors on coordinates k "
          "and k + 2 cancel in s1 and not in s0, opposite errors on two coordinates cancel in s0 and not in s1",
          weights == [1, inv4, Q - 1, Q - inv4] and equal and opposite, f"weights {weights}")

    # recomputation
    share = lambda r, d, c, t, s: float(cell(r, d, c, t, s, "transforms_recomputed_share"))  # noqa: E731
    ones = {(d, c, t, s): share(16, d, c, t, s) for d, cs in (("hermes1", cal), ("hermes2", ["population"]))
            for c in cs for t in TIMES for s in ("3 references", "4 references")}
    not_one = [f"{d} {c} {t} {s} {v:.4f}" for (d, c, t, s), v in ones.items() if v != 1]
    text = {k: cell(16, *k, "transforms_recomputed_share") for k in ones}
    trace("recomputation, radix 16: 1 to four digits at every time for hermes1 (both calibrations) and hermes2 "
          "population, three and four references, except 0.9994 with four references at time 0 for hermes2",
          "with radix 16, 1 at every time (to four digits) for `hermes1` (both calibrations) and `hermes2` with "
          "the population calibration, except 0.9994 with four references at time 0 for the latter",
          all(v == "1.0000" for k, v in text.items() if k != ("hermes2", "population", "0", "4 references"))
          and text[("hermes2", "population", "0", "4 references")] == "0.9994",
          f"{len(ones)} shares, {len(not_one)} not 1" + (f": {'; '.join(not_one)}" if not_one else ""))
    written = [("0", "0", "0"), ("0.0001", "0", "1 h"), ("0.3163", "0.0941", "1 day"), ("1", "0.9977", "30 days")]
    got = [(share(16, "pcmlike", "per line", t, "3 references"), share(16, "pcmlike", "per line", t, "4 references"))
           for _, _, t in written]
    trace("recomputation, radix 16, pcmlike per line, three and four references at time 0, 1 h, 1 day and 30 "
          "days (transforms_recomputed_share)", "for `pcmlike` per line 0 and 0 at time 0, 0.0001 and 0 at 1 h, "
          "0.3163 and 0.0941 at 1 day, 1 and 0.9977 at 30 days",
          all(near(a, x) and near(b, y) for (a, b, _), (x, y) in zip(written, got)), f"table {got}")
    h2 = [(share(16, "hermes2", "per line", t, "3 references"), share(16, "hermes2", "per line", t, "4 references"))
          for t in ("0", "1 year")]
    trace("recomputation, radix 16, hermes2 per line: 0.0036 and 0.0001 at time 0 to 0.913 and 0.6564 at 1 year",
          "for `hermes2` per line 0.0036 and 0.0001 at time 0 to 0.913 and 0.6564 at 1 year",
          near("0.0036", h2[0][0]) and near("0.0001", h2[0][1]) and near("0.913", h2[1][0])
          and near("0.6564", h2[1][1]), f"table {h2}")
    pairs = [(share(*k[:4], "3 references"), share(*k[:4], "4 references"),
              float(cell(*k[:4], "3 references", "repaired_per_transform")),
              float(cell(*k[:4], "4 references", "repaired_per_transform")))
             for k in table if k[4] == SCHEMES[THREE]]
    less = [p for p in pairs if p[1] < p[0]]
    trace("four references never recompute more than three, and repair more where they recompute less",
          "Four references recompute less because they repair two errors with values in A",
          all(p[1] <= p[0] for p in pairs) and all(p[3] > p[2] for p in less),
          f"{len(pairs)} cases and times, {len(less)} with fewer recomputations")
    h1 = [share(4, "hermes1", "population", t, s) for t in TIMES for s in ("3 references", "4 references")]
    rep3 = [float(cell(4, "hermes1", "population", t, "3 references", "repaired_per_transform")) for t in TIMES]
    pc = [share(4, "pcmlike", "population", t, s) for t in TIMES for s in ("3 references", "4 references")]
    rest = [share(*k[:4], s) for k in table if k[4] == SCHEMES[THREE] and k[0] == 4
            and k[1:3] not in (("hermes1", CALIBRATIONS[0]), ("pcmlike", CALIBRATIONS[0]))
            for s in ("3 references", "4 references")]
    trace("recomputation, radix 4: 0.125 to 0.375 for hermes1 population (41.51 to 101.3 repaired per "
          "transform with three references), at most 0.0625 for pcmlike population, 0 elsewhere",
          "With radix 4 the share is 0.125 to 0.375 for `hermes1` with the population calibration (41.51 to "
          "101.3 repaired sub-transforms per transform with three references), at most 0.0625 for `pcmlike` "
          "with the population calibration, and 0 elsewhere",
          near("0.125", min(h1)) and near("0.375", max(h1)) and near("41.51", min(rep3))
          and near("101.3", max(rep3)) and near("0.0625", max(pc)) and all(v == 0 for v in rest),
          f"hermes1 {min(h1):g} to {max(h1):g}, repaired {min(rep3):g} to {max(rep3):g}, pcmlike up to "
          f"{max(pc):g}, {len(rest)} others all 0: {all(v == 0 for v in rest)}")

    # regime
    exact3 = {k: v["recomputed_share"] for k, v in mine.items() if k[4] == SCHEMES[THREE]}
    r16 = {k: v for k, v in exact3.items() if k[0] == 16}
    high = [k for k, v in r16.items() if v > 0.99]
    low = sorted((k[1], k[2], k[3]) for k, v in r16.items() if v <= 0.01)
    mean_recomputed = np.mean([mine[k]["recomputed_per_transform"] for k in r16])
    zero4 = [k for k, v in exact3.items() if k[0] == 4 and v == 0]
    trace("regime, three references: share above 0.99 in 21 of 30 radix-16 cases and times, at most 0.01 in 3 "
          "(pcmlike per line at time 0 and 1 h, hermes2 per line at time 0), 21.05 of 32 recomputed on "
          "average; radix 4 share 0 in 23 of 30 (records)",
          "**Regime**: with three references the share of transforms with a recomputation is above 0.99 in 21 "
          "of the 30 cases and times of radix 16 and at most 0.01 in 3 (`pcmlike` per line at time 0 and 1 h, "
          "`hermes2` per line at time 0); over the 30, 21.05 of the 32 sub-transforms of a transform are "
          "recomputed on average. With radix 4 the share is 0 in 23 of 30",
          len(r16) == 30 and len(high) == 21
          and low == sorted([("pcmlike", CALIBRATIONS[1], "0"), ("pcmlike", CALIBRATIONS[1], "1 h"),
                             ("hermes2", CALIBRATIONS[1], "0")])
          and near("21.05", mean_recomputed) and per_transform_blocks(16) == 32 and len(zero4) == 23
          and len([k for k in exact3 if k[0] == 4]) == 30,
          f"{len(high)} above 0.99, {len(low)} at most 0.01 {low}, mean {mean_recomputed:.4f} of "
          f"{per_transform_blocks(16)}, radix 4 {len(zero4)} at 0")

    # events
    ev = {k: float(r["events_per_transform"]) for k, r in table.items() if k[4] == SCHEMES[NO_CHECK]}
    e16 = {k: v for k, v in ev.items() if k[0] == 16}
    lo, hi = min(e16, key=e16.get), max(e16, key=e16.get)
    trace("events per transform, radix 16: least 0.001572 at pcmlike per line time 0, most 6212 at hermes1 "
          "population 1 year", "with radix 16 from 0.001572 (`pcmlike` per line, time 0) to 6212 (`hermes1` "
          "population, 1 year)", near("0.001572", e16[lo]) and near("6212", e16[hi])
          and lo[1:4] == ("pcmlike", CALIBRATIONS[1], "0") and hi[1:4] == ("hermes1", CALIBRATIONS[0], "1 year"),
          f"{e16[lo]:g} at {lo[1]} {lo[2]} {lo[3]}, {e16[hi]:g} at {hi[1]} {hi[2]} {hi[3]}")
    e4 = lambda d, c: [ev[(4, d, c, t, SCHEMES[0])] for t in TIMES]  # noqa: E731
    trace("events per transform, radix 4: none per line, 183 to 590 for hermes1 population, up to 175 for "
          "pcmlike and 10.1 for hermes2 with the population calibration",
          "with radix 4 none for any device with the per-line calibration, 183 to 590 for `hermes1` with the "
          "population calibration, up to 175 for `pcmlike` and 10.1 for `hermes2` with it",
          all(v == 0 for d in DEVICES for v in e4(d, CALIBRATIONS[1]))
          and near("183", min(e4("hermes1", CALIBRATIONS[0]))) and near("590", max(e4("hermes1", CALIBRATIONS[0])))
          and near("175", max(e4("pcmlike", CALIBRATIONS[0]))) and near("10.1", max(e4("hermes2", CALIBRATIONS[0]))),
          f"hermes1 {min(e4('hermes1', CALIBRATIONS[0])):g} to {max(e4('hermes1', CALIBRATIONS[0])):g}, pcmlike "
          f"up to {max(e4('pcmlike', CALIBRATIONS[0])):g}, hermes2 up to {max(e4('hermes2', CALIBRATIONS[0])):g}")
    cost = {r: {(row["conversions"], row["twiddle_products"]) for k, row in table.items() if k[0] == r}
            for r in RADICES}
    trace("cost: 86 528 conversions and 225 twiddle products with radix 16, 173 056 and 513 with radix 4",
          "86 528 conversions and 225 products by a twiddle factor per transform with radix 16, 173 056 and "
          "513 with radix 4", cost == {16: {("86528", "225")}, 4: {("173056", "513")}}, f"{cost}")

    # every number of the Record lies in a passage traced above
    spans = number_spans(record)
    left = [t for a, b, t in spans if not any(x <= a and b <= y for x, y in covered)]
    rep.item(not left, f"6.{count[0] + 1} every number of the Record lies in a passage traced above",
             f"{len(spans) - len(left)} of {len(spans)} numbers" + (f"; not traced: {', '.join(left)}" if left else ""))


# ------------------------------------------------- 7. the trial of the protocol --
def part_trial(rep, e25, stgs):
    """The trial run of "Known before the run", rebuilt with my code: 2 instances and 128
    transforms per instance and time at the generators of the protocol."""
    rep.note("7. the trial run of the protocol (2 instances, 128 transforms), rebuilt")
    trial = {}
    for r in RADICES:
        stg = stgs[r]
        for d, name in enumerate(DEVICES):
            for c in range(len(CALIBRATIONS)):
                acc = None
                for k in range(2):
                    D = e25_deviations(e25, d, c, r, k, stg)
                    xs = [np.random.default_rng((INPUT_SEED, DEVICE_SEED, d, c, r, k, j)).integers(0, Q, (N, 128))
                          for j in range(len(TIMES))]
                    o = simulate(stg, D, xs)
                    acc = o if acc is None else {n: acc[n] + o[n] for n in o}
                trial[(r, name, c)] = acc
                b = acc["blocks"]
                rep.note(f"radix {r} {name} {CALIBRATIONS[c]}: events per transform "
                         f"{', '.join(f'{v:.4g}' for v in acc['events'] / 256)}; wrong of 256 without a "
                         f"check {acc['wrong'][:, NO_CHECK].tolist()}, s0 alone "
                         f"{acc['wrong'][:, S0_ALONE].tolist()} ({b[:, S0_ALONE, SILENT].tolist()} silent), "
                         f"s1 alone {acc['wrong'][:, S1_ALONE].tolist()} ({b[:, S1_ALONE, SILENT].tolist()} "
                         f"silent), 3 and 4 references {acc['wrong'][:, THREE].tolist()} "
                         f"{acc['wrong'][:, FOUR].tolist()}; with a recomputation under 3 references "
                         f"{acc['recomputed_transforms'][:, THREE].tolist()}")
    h1 = trial[(16, "hermes1", 0)]
    pc = trial[(16, "pcmlike", 0)]
    h2 = trial[(16, "hermes2", 0)]
    checks = {
        "G1 and G2 PASS": all(int(v["wrong"][:, [THREE, FOUR]].sum()) == 0 for v in trial.values()),
        "radix 16 hermes1 population: about 2500 events per transform at time 0": abs(h1["events"][0] / 256 - 2500) <= 25,
        "every sub-transform wrong": bool(np.all(h1["erroneous_blocks"] == 256 * 32)),
        "every transform recomputed under every check": bool(np.all(h1["recomputed_transforms"][:, 1:] == 256)),
        "pcmlike population time 0: 0.70 events per transform": agrees("0.70", pc["events"][0] / 256),
        "117 of 256 wrong without a check": int(pc["wrong"][0, NO_CHECK]) == 117,
        "none with three references, with no recomputation":
            int(pc["wrong"][0, THREE]) == 0 and int(pc["recomputed_transforms"][0, THREE]) == 0,
        "hermes2 population time 0, s0 alone: 41 silent in 36 transforms":
            (int(h2["blocks"][0, S0_ALONE, SILENT]), int(h2["wrong"][0, S0_ALONE])) == (41, 36),
    }
    most = {r: max((int(v["blocks"][j, S1_ALONE, SILENT]), key[1], key[2], TIMES[j], int(v["wrong"][j, S1_ALONE]))
                   for key, v in trial.items() if key[0] == r for j in range(len(TIMES))) for r in RADICES}
    checks["s1 alone at most 4 per case and time with radix 16"] = most[16][0] == 4
    checks["and 8 with radix 4, in 7 transforms, hermes1 population at 30 days"] = \
        most[4] == (8, "hermes1", 0, "30 days", 7)
    events4 = {(key[1], key[2], TIMES[j]) for key, v in trial.items() if key[0] == 4
               for j in range(len(TIMES)) if v["events"][j] > 0}
    checks["radix 4 events: hermes1 population at every time, hermes2 and pcmlike population at 1 year only"] = \
        events4 == {("hermes1", 0, t) for t in TIMES} | {("hermes2", 0, "1 year"), ("pcmlike", 0, "1 year")}
    checks["225 and 513 products by a twiddle factor"] = (stgs[16].twiddle_products(),
                                                        stgs[4].twiddle_products()) == (225, 513)
    failed = [k for k, v in checks.items() if not v]
    rep.item(not failed, "7.1 \"Known before the run\": every statement on the trial run holds in my rebuild",
             f"{len(checks) - len(failed)} of {len(checks)}" + (f"; not: {'; '.join(failed)}" if failed else "")
             + f"; s1 alone at most {most[16][0]} silent ({most[16][1]} {CALIBRATIONS[most[16][2]]} {most[16][3]}) "
             f"with radix 16, {most[4][0]} in {most[4][4]} transforms with radix 4")


# -------------------------------------------------------- planted errors --
PLANT_SAMPLE = ["hermes2_1_16_000", "pcmlike_1_16_056"]
PLANT_PARTS = "1,3,4,5"


def plant(args):
    """Copies of the run with one planted error each; the check has to fail on every one of them
    with an item that does not fail on the unchanged copy."""
    run = Path(args.run)
    run = (run if run.is_absolute() else TOP / run).resolve()
    log = Path(args.log).resolve() if args.log else TOP / "logs" / "E29" / f"E29_{run.name}.log"
    base = Path(args.plant).resolve()
    snapshot = base / "snapshot" / run.name
    if snapshot.parent.exists():
        shutil.rmtree(snapshot.parent)
    snapshot.mkdir(parents=True)
    for name in ("config.json", "system.csv"):
        shutil.copyfile(run / name, snapshot / name)
    shutil.copytree(run / "records", snapshot / "records")
    if (run / "partial").is_dir():
        shutil.copytree(run / "partial", snapshot / "partial")
    shutil.copyfile(log, base / "snapshot" / log.name)

    def change_records(tree, change):
        path = tree / "records" / "instances.npz"
        with np.load(path) as z:
            data = {n: z[n].copy() for n in z.files}
        change(data)
        np.savez(path, **data)

    def change_table(tree, change):
        path = tree / "system.csv"
        rows = read_csv(path)
        change(rows)
        with open(path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    def edit(path, old, new):
        text = path.read_text()
        assert text.count(old) == 1, f"planting failed: {old!r} not once in {path.name}"
        path.write_text(text.replace(old, new, 1))

    def moved(data):                 # one sub-transform recomputed under s1 alone made silent
        b = data["pcmlike_1_16_056__blocks"]
        j = int(np.flatnonzero(b[:, S1_ALONE, RECOMPUTED] > 0)[0])
        b[j, S1_ALONE, RECOMPUTED] -= 1
        b[j, S1_ALONE, SILENT] += 1

    def one_more_event(data):        # one event more at 1 h
        data["hermes2_1_16_000__events"][1] += 1

    def wrong_without_cause(data):   # a wrong transform with 3 references and nothing accepted wrongly
        name = next(n for n in sorted(data) if n.endswith("__blocks")
                    and data[n][:, THREE, [SILENT, WRONG_REPAIR]].sum() == 0
                    and data[n][:, THREE, RECOMPUTED].sum() > 0)
        data[name.replace("__blocks", "__wrong")][0, THREE] += 1

    def table_wrong(rows):           # a wrong transform with four references in one row of the table
        row = next(r for r in rows if WRONG_COLUMN in r and r[WRONG_COLUMN] == "0"
                   and SCHEMES[FOUR] in r.values())
        row[WRONG_COLUMN] = "1"

    plants = [
        ("unchanged", "copy without a planted error", None),
        ("table_wrong", "system.csv: one wrong transform with four references (0 -> 1)",
         lambda tree: change_table(tree, table_wrong)),
        ("records_moved", "records: pcmlike_1_16_056, s1 alone, one recomputed sub-transform made silent",
         lambda tree: change_records(tree, moved)),
        ("records_event", "records: hermes2_1_16_000, one event more at 1 h",
         lambda tree: change_records(tree, one_more_event)),
        ("records_wrong", "records: a wrong transform with three references where no sub-transform "
         "was accepted wrongly", lambda tree: change_records(tree, wrong_without_cause)),
        ("config_gate", "config.json: G2 turned over",
         lambda tree: edit(tree / "config.json", f'"{G2_NAME}": true', f'"{G2_NAME}": false')),
        ("log_r0", "log: R0 of radix 4 False",
         lambda tree: edit(tree.parent / log.name, "R0 radix 4: 4 stages give the transform: True",
                           "R0 radix 4: 4 stages give the transform: False")),
    ]
    rep = Report()
    rep.note(f"E29 planted errors on copies of run {run.name}; each copy is checked with parts "
             f"{PLANT_PARTS} and the sample {', '.join(PLANT_SAMPLE)}")
    unchanged = set()
    for name, text, change in plants:
        tree = base / name / run.name
        if tree.parent.exists():
            shutil.rmtree(tree.parent)
        shutil.copytree(snapshot, tree)
        shutil.copyfile(base / "snapshot" / log.name, tree.parent / log.name)
        if change is not None:
            change(tree)
        command = [sys.executable, "-B", str(HERE), "--run", str(tree), "--log", str(tree.parent / log.name),
                   "--parts", PLANT_PARTS, "--sample", ",".join(PLANT_SAMPLE),
                   "--out", str(tree.parent / "check.txt")]
        done = subprocess.run(command, cwd=TOP, capture_output=True, text=True)
        failed = [line for line in done.stdout.splitlines() if line.startswith("FAIL")]
        labels = {line.split(":", 1)[0] for line in failed}
        last = done.stdout.strip().splitlines()[-1] if done.stdout.strip() else "no output"
        if change is None:
            unchanged = labels
            rep.note(f"{text}: {last}; failing items: {', '.join(sorted(labels)) or 'none'}")
            continue
        new = sorted(labels - unchanged)
        rep.item(bool(new) and done.returncode == 1, f"planted: {text}", f"{last}; new failing items: "
                 + ("; ".join(new) if new else "none"))
        if (tree / "records").is_dir():
            shutil.rmtree(tree / "records")       # the large copies are not kept
        if (tree / "partial").is_dir():
            shutil.rmtree(tree / "partial")
    shutil.rmtree(base / "snapshot")
    total = f"TOTAL  {rep.npass} PASS, {rep.nfail} FAIL"
    rep.lines.append(total)
    print(total, flush=True)
    (base / "planted_errors.txt").write_text("\n".join(rep.lines) + "\n")
    return 0 if rep.nfail == 0 else 1


# ------------------------------------------------------------------ main --
PARTS = [1, 2, 3, 4, 5, 6, 7]


def run_check(args):
    run = Path(args.run)
    if not run.is_absolute():
        run = (Path.cwd() / run) if (Path.cwd() / run).exists() else TOP / run
    run = run.resolve()
    log_path = Path(args.log) if args.log else TOP / "logs" / "E29" / f"E29_{run.name}.log"
    protocol = Path(args.protocol) if args.protocol else TOP / PROTOCOL
    parts = {int(v) for v in args.parts.split(",") if v.strip()}
    rep = Report()
    rep.note(f"E29 independent check of run {run.name}" + (" (instance files of partial/)" if args.partial
                                                          else "") + f"; parts {sorted(parts)}")
    cfg = json.loads((run / "config.json").read_text()) if (run / "config.json").is_file() else None
    log_text = log_path.read_text() if log_path.is_file() else ""
    records, raw = load_records(run, args.partial)
    e25 = import_e25() if parts & {1, 2, 3, 7} else None
    fits = load_module("e25_independent_check", E25_CHECK) if 2 in parts else None
    if 1 in parts:
        part_run(rep, run, cfg, log_text, args.partial, e25)
    stgs = {r: Staging(r) for r in RADICES}
    if 2 in parts:
        keys = [(d, c, r, 0) for d in range(len(DEVICES)) for c in range(len(CALIBRATIONS))
                for r in RADICES]
        stgs = part_r1(rep, e25, fits, records, keys)
    if 3 in parts:
        part_decoders(rep, stgs)
        if args.sample == "auto":
            sample = choose_sample(records)
        elif args.sample == "none":
            sample = []
        else:
            sample = [parse_name(v) for v in args.sample.split(",") if v.strip()]
        sample = [k for k in sample if k in records]
        rep.note("sample: " + ", ".join(instance_name(k) for k in sample))
        part_sample(rep, e25, stgs, records, sample)
    if 4 in parts:
        part_records(rep, records, raw, run, args.partial)
    mine, rows = None, None
    if parts & {5, 6}:
        mine, rows = part_system(rep, run, records, stgs, cfg, log_text, args.partial, 5 in parts)
    if 6 in parts:
        part_record(rep, protocol.read_text(), mine, rows, records, log_text, cfg, run)
    if 7 in parts:
        part_trial(rep, e25, stgs)
    total = f"TOTAL  {rep.npass} PASS, {rep.nfail} FAIL"
    rep.lines.append(total)
    print(total, flush=True)
    out = Path(args.out) if args.out else (run / "independent_check.txt"
                                           if parts >= set(PARTS) and not args.partial else None)
    if out is not None:
        out.write_text("\n".join(rep.lines) + "\n")
    return 0 if rep.nfail == 0 else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", required=True, help="run folder, e.g. results/E29/<run>")
    ap.add_argument("--partial", action="store_true", help="take the instance files of <run>/partial/")
    ap.add_argument("--parts", default=",".join(map(str, PARTS)), help="parts to run, e.g. 1,4,5")
    ap.add_argument("--sample", default="auto",
                    help="instances rebuilt in part 3: auto, none or names like hermes1_0_16_005")
    ap.add_argument("--log", help="log of the run (default logs/E29/E29_<run>.log)")
    ap.add_argument("--protocol", help="protocol (default experiments/E29/E29_protocol.md)")
    ap.add_argument("--out", help="file for the text (default <run>/independent_check.txt, written "
                                  "only when every part runs on the records)")
    ap.add_argument("--plant", help="folder for copies of the run with planted errors")
    args = ap.parse_args()
    if args.plant:
        return plant(args)
    return run_check(args)


if __name__ == "__main__":
    raise SystemExit(main())
