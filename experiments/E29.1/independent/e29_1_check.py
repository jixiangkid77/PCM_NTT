#!/usr/bin/env python3
"""Independent check of E29.1 (checks R3 and R4 of the protocol, and the gates G1 to G5).

I wrote this check from the protocol of E29.1 and, for the definitions it takes
from them, the protocols of E29 (stages, devices, calibrations, times, seeds,
inputs), E21.1 (rule `all`), E27 (rule 5) and E27.1 (the baseline `positions`,
the share for errors of any values). The code of the experiment
(E29_1_wrong_repairs.py, E29_1_config.py) is neither imported nor read;
config.json gives the numbers the run used. From the repository I import only:
 - `calibration` and `deviations` of experiments/E25/E25_measured_devices.py,
   which give the deviations of the cells at the generators of E29;
 - `TraceModel` of src/pcm_ntt, the trace model of E1, for the events and the
   output errors of an array on those deviations;
 - `staged_ntt` of src/pcm_ntt, only to compare the order of my sub-transforms
   with it.
The staging, the references, the syndromes, rule `all`, rule 5, the repair,
the recomputation, the classes, the draws of the baseline `positions`, the
enumeration of the triples, the expectations and all the counting are my own.
Run it from the top of the repository:

    python3 -B experiments/E29.1/independent/e29_1_check.py --run results/E29.1/<run>

It prints one line per item, PASS or FAIL with the numbers compared (mine /
the run), notes indented below, and a final line `TOTAL  <n> PASS, <m> FAIL`,
and writes the same text to <run>/independent_check.txt when every part runs.
With --plant <folder> I write copies of the run with one planted error each
into <folder> and show that the check fails on each of them.

Parts:
 1. the run: config.json against the protocol, the hashes of the files it
    names, the log and its tables against the tables of the run;
 2. R3 and G1: the stage of 16 points, my rule `all` and rule 5 on
    constructed errors, the triples at 16 points by enumeration of the
    C(16, 3) x 50^3 patterns against every row of triples_16.csv, the same
    triples by a second route (the kernels of the sets of four coordinates),
    their share, and E27.1;
 3. R3: a sample of instances (every one that holds a wrong repair, and per
    device and calibration instance 0 and the one with the most draws
    repaired wrongly) rebuilt end to end under three references, against the
    instance files of the run (partial/), instances.csv, every field of
    wrong_repairs.csv and the records of E29; the baseline `positions` with
    the draws of the protocol;
 4. the tables: instances.csv against the instance files, classes.csv
    recounted from both, classes_total.csv from the counts and the draws,
    the expectations and the Poisson chances, and every field of
    wrong_repairs.csv from the error it lists;
 5. the gates G1 to G5 against the records of E29 (from the instance files
    and from instances.csv) and E27.1, config.json and the log;
 6. R4: every number of the Record traced to a table, the log or the files of
    E29 and E27.1 it names, and every number of it within a traced passage.
"""
import os

for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import argparse  # noqa: E402
import csv  # noqa: E402
import hashlib  # noqa: E402
import itertools  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from collections import Counter  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

sys.dont_write_bytecode = True
TOP = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve()

# ------------------------------------------------------------- the protocol --
N, Q, W0 = 256, 7681, 5685
R = 16                                  # radix: 2 stages of 16 sub-transforms of 16 points
STAGES = 2
DEVICES = ["hermes1", "hermes2", "pcmlike"]
CALIBRATIONS = ["two-point, population", "two-point, per line"]
TIMES = ["0", "1 h", "1 day", "30 days", "1 year"]
INSTANCES, TRANSFORMS = 64, 1024
DEVICE_SEED, INPUT_SEED = 2900, 291     # generators of E29
DRAW_SEED, DRAWS = 2911, 100            # the draws of the baseline `positions`
SCHEME = "3 references, repair or recompute"
BITS = 13                               # 1-bit cells and 1-bit digits of a 13-bit value
CLASSES = ["two", "three_in_A", "three_other", "four_in_A", "four_other", "five_or_more"]
TWO, THREE_A, THREE_O, FOUR_A, FOUR_O, FIVE = range(6)
DRAWN = [(THREE_A, 3), (THREE_O, 3), (FOUR_A, 4), (FOUR_O, 4)]     # in this order, stage by stage
GROUPS = {"three_or_more": [THREE_A, THREE_O, FOUR_A, FOUR_O, FIVE], "three": [THREE_A, THREE_O],
          "four": [FOUR_A, FOUR_O], "five_or_more": [FIVE], "three_in_A": [THREE_A]}
P_THREE = (R - 3) / (Q - 1) ** 2        # any values, three wrong coefficients (E0.1, E27.1)
P_FOUR = R * (Q - 1) / Q ** 3           # any values, four or more
E29_SCHEME = 3                          # place of `3 references, repair or recompute` in E29
E29_OUTCOMES = ["right", "repaired", "recomputed", "false alarm", "silent", "wrong repair"]
RECOMPUTED, WRONG_REPAIR = 2, 5
PROTOCOL = "experiments/E29.1/E29_1_protocol.md"
E25_CODE = "experiments/E25/E25_measured_devices.py"
MY_SEED = 2919                          # my own draws (constructed errors); not the run's


# ------------------------------------------------------------- arithmetic --
INV = np.zeros(Q, dtype=np.int64)
INV[1:] = [pow(a, Q - 2, Q) for a in range(1, Q)]


def order_of(a):
    o, e = 1, a % Q
    while e != 1:
        e = e * a % Q
        o += 1
    return o


def alphabet():
    """A: +-2^e mod q, e = s + d for 1-bit cells of slice s and 1-bit digits d (0 to 24)."""
    names = {}
    for e in range(2 * BITS - 1):
        names.setdefault(pow(2, e, Q), f"+2^{e}")
        names.setdefault(Q - pow(2, e, Q), f"-2^{e}")
    values = np.array(sorted(names), dtype=np.int64)
    member = np.zeros(Q, dtype=bool)
    member[values] = True
    return values, member, names


A_VALUES, IN_A, A_NAME = alphabet()
W16 = pow(W0, N // R, Q)
F16 = np.array([[pow(W16, a * b % R, Q) for b in range(R)] for a in range(R)], dtype=np.int64)
# references: weight of output k in syndrome r is z_k^r, z_k = w_16^(-k); the fourth is c_3[k] = w_16^(-3k)
ZR = np.array([[pow(W16, (-r * k) % R, Q) for k in range(R)] for r in range(4)], dtype=np.int64)
COORD = np.full(Q, -1, dtype=np.int64)
COORD[ZR[1]] = np.arange(R)
# twiddles of the second stage: input b of block j is multiplied by w^(b j)
TWIDDLE = np.array([[pow(W0, b * j % N, Q) for j in range(R)] for b in range(R)], dtype=np.int64)


def written(v):
    """A value as the tables write it: +-2^e for a value of A, else the number."""
    v = int(v) % Q
    return A_NAME.get(v, str(v))


def parse_value(text):
    m = re.fullmatch(r"([+-])2\^(\d+)", text)
    if m:
        p = pow(2, int(m.group(2)), Q)
        return p if m.group(1) == "+" else (Q - p) % Q
    return int(text) % Q


def error_text(e):
    return " ".join(f"{k}:{written(e[k])}" for k in range(R) if e[k])


def parse_error(text):
    e = np.zeros(R, dtype=np.int64)
    for item in text.split():
        k, v = item.split(":")
        e[int(k)] = parse_value(v)
    return e


# ---------------------------------------------------------------- decoders --
def rule_all(s0, s1, s2):
    """Rule `all` of E21.1 on syndrome arrays: clean if s0 = s1 = s2 = 0; one error at the
    coordinate whose root is z = s1 / s0 if s0 != 0 and s2 = z^2 s0, of value s0; else
    rejected (s0 = 0 with another syndrome nonzero among them). Returns clean, repaired,
    the coordinate of the repair."""
    clean = (s0 == 0) & (s1 == 0) & (s2 == 0)
    z = s1 * INV[s0] % Q
    at = COORD[z]
    one = (s0 != 0) & (at >= 0) & (s2 == z * z % Q * s0 % Q)
    return clean, one, np.where(one, at, -1)


PAIRS = [(i, j) for i in range(R) for j in range(i + 1, R)]


def rule_five(S):
    """Rule 5 of E27 on syndromes S (4, C), by search: clean if all four are 0; one error of
    any value at a coordinate if its four syndromes fit; else two errors with values in A at
    a pair of coordinates if they fit; else rejected. Returns the verdict (0 clean, 1 one
    error, 2 two errors, 3 rejected) and the corrections (R, C)."""
    S = np.asarray(S, dtype=np.int64) % Q
    s0, s1, s2, s3 = S
    C = S.shape[1]
    verdict = np.full(C, 3, dtype=np.int64)
    corr = np.zeros((R, C), dtype=np.int64)
    clean = ~np.any(S, axis=0)
    verdict[clean] = 0
    for i in range(R):
        fit = ~clean & (s0 != 0) & np.all(S[1:] == s0 * ZR[1:, i:i + 1] % Q, axis=0)
        verdict[fit] = 1
        corr[i, fit] = s0[fit]
    for i, j in PAIRS:
        a = (s1 - ZR[1, j] * s0) % Q * INV[(ZR[1, i] - ZR[1, j]) % Q] % Q
        b = (s0 - a) % Q
        fit = ((verdict == 3) & IN_A[a] & IN_A[b] & ((a * ZR[2, i] + b * ZR[2, j]) % Q == s2)
               & ((a * ZR[3, i] + b * ZR[3, j]) % Q == s3))
        verdict[fit] = 2
        corr[i, fit] = a[fit]
        corr[j, fit] = b[fit]
    return verdict, corr


def rule_five_word(e):
    """Verdict of rule 5 on one error vector, in words."""
    verdict, corr = rule_five((ZR @ e % Q)[:, None])
    if verdict[0] == 0:
        return "clean"
    if verdict[0] == 3:
        return "rejected"
    return "repaired" if np.array_equal(corr[:, 0], e % Q) else "wrong repair"


def class_of(e):
    """Classes of the columns of e (R, C): -1 for no or one wrong coefficient."""
    wrong = e != 0
    k = wrong.sum(axis=0)
    all_a = (IN_A[e] & wrong).sum(axis=0) == k
    cls = np.full(k.shape, -1, dtype=np.int64)
    cls[k == 2] = TWO
    cls[(k == 3) & all_a] = THREE_A
    cls[(k == 3) & ~all_a] = THREE_O
    cls[(k == 4) & all_a] = FOUR_A
    cls[(k == 4) & ~all_a] = FOUR_O
    cls[k >= 5] = FIVE
    return k, cls


# ---------------------------------------------------------------- staging --
def first_stage(x):
    """Inputs of the 16 sub-transforms of the first stage: block b takes x[16 a + b], a = 0..15.
    Returns (R, R, B) as (input, block, column)."""
    return x.reshape(R, R, x.shape[-1])


def second_stage(Y):
    """Inputs of the second stage from the outputs Y (output, block, column) of the first:
    block j takes output j of every first-stage block b, times w^(b j)."""
    return Y.transpose(1, 0, 2) * TWIDDLE[:, :, None] % Q


def result(Y):
    """The transform from the outputs (output a, block j, column) of the second stage:
    coefficient j + 16 a."""
    return Y.reshape(N, Y.shape[-1])


def exact_transform(x):
    Y = np.tensordot(F16, first_stage(x), axes=(1, 0)) % Q
    Y = np.tensordot(F16, second_stage(Y), axes=(1, 0)) % Q
    return result(Y)


def ntt_matrix():
    return np.array([[pow(W0, i * j % N, Q) for j in range(N)] for i in range(N)], dtype=np.int64)


# ------------------------------------------------------------- an instance --
def import_e25():
    for p in (str(TOP / "experiments/E25"), str(TOP / "src")):
        if p not in sys.path:
            sys.path.insert(0, p)
    import E25_measured_devices as e25            # noqa: E402
    from pcm_ntt.traces import TraceModel         # noqa: E402
    return e25, TraceModel


_CAL = {}


def instance_arrays(e25, model, d, c, k):
    """D[stage][time][slice]: `deviations` of E25 at the generators of E29 (radix 16)."""
    name = DEVICES[d]
    if name not in _CAL:
        _CAL[name] = e25.calibration(name, 1)
    return [e25.deviations(model, name, 1, _CAL[name], np.random.default_rng((DEVICE_SEED, d, c, R, k, s)),
                           CALIBRATIONS[c], np.random.default_rng((DEVICE_SEED, d, c, R, k, s, 7)))
            for s in range(STAGES)]


def instance_inputs(d, c, k, j):
    return np.random.default_rng((INPUT_SEED, DEVICE_SEED, d, c, R, k, j)).integers(0, Q, (N, TRANSFORMS))


DRAW_CHUNK = 10_000                     # sub-transforms per call of the generator (protocol)


def draw_positions(rng, e_cols, kn):
    """Draws of the baseline `positions` for the sub-transforms e_cols (R, n) of one class, in
    their order: in chunks of 10 000 sub-transforms, one call rng.random((100 m, 16)) for a chunk
    of m, rows 100 c to 100 c + 99 for its c-th sub-transform; the i-th value, in the order of its
    coordinates, goes to the coordinate given by the i-th entry of the argsort of its row. Returns
    the draws that rule `all` repairs wrongly (every acceptance of kn >= 3 errors as one is wrong)."""
    n = e_cols.shape[1]
    rows, cols = np.nonzero(e_cols.T)              # by sub-transform, then by coordinate
    values = e_cols.T[rows, cols].reshape(n, kn)
    count = 0
    for start in range(0, n, DRAW_CHUNK):
        v_all = np.repeat(values[start:start + DRAW_CHUNK], DRAWS, axis=0)
        u_all = rng.random((v_all.shape[0], R))
        for a in range(0, v_all.shape[0], 200_000):            # in pieces, to keep the memory small
            v, u = v_all[a:a + 200_000], u_all[a:a + 200_000]
            at = np.argsort(u, axis=1)[:, :kn]
            s = [(ZR[r][at] * v).sum(axis=1) % Q for r in range(3)]
            count += int(np.count_nonzero(rule_all(*s)[1]))
    return count


def rebuild(e25, model, d, c, k, other_order=False):
    """One instance end to end under three references: per time the rejected wrong
    sub-transforms and the wrong repairs by class, the draws repaired wrongly by class, the
    wrong transforms, the six outcomes of E29 and the wrong repairs one by one.

    A rejected sub-transform is recomputed (exact), a repaired one corrected and a clean one
    passed on, so the second stage sees the outputs of this scheme. The draws come from
    default_rng((2911, d, c, k, j)), stage by stage, the classes in the order of DRAWN and the
    sub-transforms of a class by their sub-transform of the stage and, within one, by their
    column of the batch; five or more wrong coefficients take no draws. With other_order I also
    draw them by column of the batch and, within a column, by sub-transform, from a generator of
    the same seed, to show that the order matters."""
    D = instance_arrays(e25, model, d, c, k)
    T = len(TIMES)
    out = {"rejected": np.zeros((T, 6), dtype=np.int64), "wrong_repairs": np.zeros((T, 6), dtype=np.int64),
           "draws": np.zeros((T, 6), dtype=np.int64), "draws_other": np.zeros((T, 6), dtype=np.int64),
           "wrong": np.zeros(T, dtype=np.int64), "outcomes": np.zeros((T, 6), dtype=np.int64),
           "one_rejected": 0, "rows": []}
    for j in range(T):
        x = instance_inputs(d, c, k, j)
        rng = np.random.default_rng((DRAW_SEED, d, c, k, j))
        rng_other = np.random.default_rng((DRAW_SEED, d, c, k, j)) if other_order else None
        U = first_stage(x)
        for st in range(STAGES):
            if st:
                U = second_stage(Y)
            Uf = U.reshape(R, -1)                                   # column block * 1024 + transform
            e = model.output_error(model.run(D[st][j], Uf), Uf.shape[1])
            exact = F16 @ Uf % Q
            y = (exact + e) % Q
            s = (ZR @ y - R * Uf[:4]) % Q                           # collapsed references: 16 u_r
            clean, one, at = rule_all(s[0], s[1], s[2])
            kk, cls = class_of(e)
            wrong = kk > 0
            fixed = y.copy()
            cols = np.flatnonzero(one)
            fixed[at[cols], cols] = (fixed[at[cols], cols] - s[0, cols]) % Q
            right_after = np.all(fixed == exact, axis=0)
            reject = ~clean & ~one
            wrong_repair = one & ~right_after
            for cl in range(6):
                out["rejected"][j, cl] += int(np.count_nonzero(reject & (cls == cl)))
                out["wrong_repairs"][j, cl] += int(np.count_nonzero(wrong_repair & (cls == cl)))
            out["one_rejected"] += int(np.count_nonzero(reject & (kk == 1)))
            outcome = np.where(clean, np.where(wrong, 4, 0),
                               np.where(reject, np.where(wrong, 2, 3), np.where(right_after, 1, 5)))
            out["outcomes"][j] += np.bincount(outcome, minlength=6)
            for col in np.flatnonzero(wrong_repair):
                ec = e[:, col]
                others = [i for i in range(R) if ec[i] and i != at[col]]
                out["rows"].append({
                    "device": DEVICES[d], "calibration": CALIBRATIONS[c], "time": TIMES[j], "instance": str(k),
                    "transform": str(col % TRANSFORMS), "stage": str(st + 1), "sub_transform": str(col // TRANSFORMS),
                    "wrong_coefficients": str(int(kk[col])), "in_A": str(int(np.count_nonzero(IN_A[ec[ec != 0]]))),
                    "coordinates_and_values": error_text(ec), "repaired_at": str(int(at[col])),
                    "value_subtracted": str(int(s[0, col])),
                    "triple_in_A": str(int(len(others) == 3 and all(IN_A[ec[i]] for i in others))),
                    "s0": str(int(s[0, col])), "s1": str(int(s[1, col])), "s2": str(int(s[2, col])),
                    "s3": str(int(s[3, col])), "rule_5": rule_five_word(ec)})
            passed = np.where(reject[None], exact, np.where(one[None], fixed, y))
            Y = passed.reshape(R, R, TRANSFORMS)
            by_block = cls.reshape(R, TRANSFORMS)                   # (block, transform)
            for cl, kn in DRAWN:
                idx = np.flatnonzero(by_block.ravel() == cl)
                if idx.size:
                    out["draws"][j, cl] += draw_positions(rng, e[:, idx], kn)
                if other_order:
                    t = np.flatnonzero(by_block.T.ravel() == cl)    # transform * 16 + block
                    if t.size:
                        out["draws_other"][j, cl] += draw_positions(rng_other, e[:, (t % R) * TRANSFORMS + t // R], kn)
        out["wrong"][j] = int(np.count_nonzero(np.any(result(Y) != exact_transform(x), axis=0)))
    return out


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


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def printed_unit(text):
    """Half a unit of the last digit of a printed number."""
    t = text.lower().replace(" ", "")
    mantissa, _, exponent = t.partition("e")
    places = len(mantissa.split(".")[1]) if "." in mantissa else 0
    return 0.5 * 10 ** ((int(exponent) if exponent else 0) - places)


def agrees(text, value, sig=None):
    """Does the printed text carry the value to the digits printed (or to sig significant
    digits, for a column printed with sig significant digits)?"""
    if text is None or text.strip() == "":
        return value is None
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return False
    printed = float(text.replace(" ", ""))
    tol = printed_unit(text)
    if sig is not None and value != 0:
        tol = min(tol, 0.5 * 10 ** (math.floor(math.log10(abs(value))) - sig + 1))
    return abs(printed - value) <= tol * (1 + 1e-9) + 1e-15


def poisson_tail(k, mean):
    """P(X >= k) for X ~ Poisson(mean), summed from k up."""
    if k <= 0:
        return 1.0
    if mean == 0:
        return 0.0
    log_term = -mean + k * math.log(mean) - math.lgamma(k + 1)
    terms, i = [], k
    while True:
        terms.append(math.exp(log_term))
        i += 1
        log_term += math.log(mean / i)
        if i > k + 50 and terms[-1] < 1e-18 * sum(terms):
            break
    return math.fsum(terms)


def instance_name(d, c, k):
    return f"{DEVICES[d]}_{c}_{k:03d}"


def parse_name(text):
    device, c, k = text.split("_")
    return DEVICES.index(device), int(c), int(k)


def all_keys():
    return [(d, c, k) for d in range(len(DEVICES)) for c in range(len(CALIBRATIONS)) for k in range(INSTANCES)]


def load_partial(run):
    """{(d, c, k): {entry: array}} from the instance files of the run (partial/)."""
    out = {}
    for f in sorted((run / "partial").glob("*.npz")):
        with np.load(f, allow_pickle=False) as z:
            out[parse_name(f.stem)] = {n: z[n] for n in z.files}
    return out


def partial_rows(entry):
    return json.loads(str(entry["rows"])) if "rows" in entry else []


def load_e29(e29_run):
    """{(d, c, k): {entry: array}} for radix 16 from records/instances.npz of E29."""
    out = {}
    with np.load(e29_run / "records" / "instances.npz") as z:
        for name in z.files:
            prefix, field = name.split("__", 1)
            device, c, r, k = prefix.split("_")
            if int(r) == R:
                out.setdefault((DEVICES.index(device), int(c), int(k)), {})[field] = z[name]
    return out


def table_of_log(log_text, name):
    """The rows of a table of the log, whitespace collapsed: header and rows."""
    lines = [re.sub(r"^\[[^\]]+\] ", "", line) for line in log_text.splitlines()]
    if name not in lines:
        return None, []
    start = lines.index(name)
    rows = []
    for line in lines[start + 2:]:
        if not line.startswith("  "):
            break
        rows.append(" ".join(line.split()))
    return " ".join(lines[start + 1].split()), rows


def collapse(row, columns):
    return " ".join(" ".join(str(row[c]) for c in columns).split())


# ------------------------------------------------------------ 1. the run --
def part_run(rep, run, cfg, log_text, tables):
    rep.note("1. the run")
    conf = (cfg or {}).get("config", {})
    want = {"RADIX": R, "SCHEME": SCHEME, "SURROGATES": DRAWS, "SURROGATE_SEED": DRAW_SEED,
            "E29_RUN": "results/E29/20261225_2249"}
    bad = [f"{k}: protocol {v} / config {conf.get(k)}" for k, v in want.items() if conf.get(k) != v]
    rep.item(cfg is not None and not bad, "1.1 config.json against the protocol (radix, scheme, draws per "
             "sub-transform and their generator, the run of E29)",
             ("; ".join(bad) + "; " if bad else "") + f"{len(want) - len(bad)} of {len(want)} agree; "
             f"not in the protocol: {', '.join(k for k in conf if k not in want) or 'none'}")
    files = (cfg or {}).get("files", {})
    present = {f: h for f, h in files.items() if (TOP / f).is_file()}
    differ = [f for f, h in present.items() if sha256(TOP / f) != h]
    needed = [f for f in (E25_CODE, "src/pcm_ntt/traces.py", "src/pcm_ntt/crossbar.py", "src/pcm_ntt/devices.py")
              if f in files]
    rep.item(present and not differ, "1.2 SHA-256 of the files of the run that are in this tree",
             f"{len(present)} of {len(files)} compared, {len(differ)} differ"
             + (f" ({', '.join(differ)})" if differ else "")
             + f"; among them the files whose code this check calls: {', '.join(needed) or 'none'}")
    lines = log_text.splitlines()
    progress = re.findall(r"instances done: (\d+) of (\d+)", log_text)
    n = len(all_keys())
    rep.item(bool(lines) and f"E29.1 run {run.name}" in lines[0] and lines[-1].endswith("] done")
             and bool(progress) and progress[-1] == (str(n), str(n)),
             f"1.3 the log names the run, counts all {n} instances done (3 devices x 2 calibrations x 64) "
             "and ends with done", f"{len(lines)} lines, last count {' of '.join(progress[-1]) if progress else 'none'}")
    differ, compared = [], 0
    for name, (columns, rows) in tables.items():
        header, logged = table_of_log(log_text, name)
        mine = [collapse(row, columns) for row in rows]
        compared += len(rows)
        if header != " ".join(columns) or logged != mine:
            differ.append(f"{name} ({sum(a != b for a, b in zip(logged, mine)) + abs(len(logged) - len(mine))} rows)")
    rep.item(not differ and compared, "1.4 the tables classes, classes_total and wrong_repairs of the log equal "
             "classes.csv, classes_total.csv and wrong_repairs.csv, cell by cell",
             f"{compared} rows, " + (f"differ: {', '.join(differ)}" if differ else "none differs"))


# ------------------------------------------------------ 2. the triples --
def enumerate_triples():
    """Every set of three coordinates with three values of A that rule `all` takes as one
    error, by decoding all C(16, 3) x 50^3 patterns. Returns (coordinates, values, repaired
    at, value subtracted) tuples and the number of patterns decoded."""
    a = A_VALUES
    found, decoded = [], 0
    for i, j, k in itertools.combinations(range(R), 3):
        s = [(ZR[r, i] * a[:, None, None] + ZR[r, j] * a[None, :, None] + ZR[r, k] * a[None, None, :]) % Q
             for r in range(3)]
        _, one, at = rule_all(*s)
        decoded += one.size
        for p, q_, t in zip(*np.nonzero(one)):
            found.append(((i, j, k), (int(a[p]), int(a[q_]), int(a[t])), int(at[p, q_, t]), int(s[0][p, q_, t])))
    return found, decoded


def kernel_triples():
    """The same triples by another route: three values that rule `all` takes as one error at l
    make, with the correction at l, a pattern of four values with three zero syndromes, a
    multiple of m_t = 1 / prod_(o != t) (z_t - z_o) on its four coordinates. For every set of
    four coordinates and every choice of l I count the multiples whose three values off l lie
    in A."""
    z = ZR[1]
    found = []
    for S in itertools.combinations(range(R), 4):
        m = []
        for t in S:
            p = 1
            for o in S:
                if o != t:
                    p = p * (int(z[t]) - int(z[o])) % Q
            m.append(pow(p, Q - 2, Q))
        for li, l in enumerate(S):
            rest = [t for t in range(4) if t != li]
            for a in A_VALUES:
                scale = int(a) * pow(m[rest[0]], Q - 2, Q) % Q
                vals = [scale * m[t] % Q for t in rest]
                if all(IN_A[v] for v in vals):
                    found.append((tuple(S[t] for t in rest), tuple(vals), l, (-scale * m[li]) % Q))
    return found


def family(triples):
    """Is every triple a, -2^12 a, a at j, j + 5, j + 8 (mod 16), taken as one error at j + 3?
    Returns the triples that are not, and the values a per shift j."""
    outside, per_shift = [], {}
    k12 = pow(2, 12, Q)
    for coords, vals, at, _ in triples:
        hit = None
        for j in range(R):
            pos = [j, (j + 5) % R, (j + 8) % R]
            if sorted(pos) == list(coords):
                v = dict(zip(coords, vals))
                a = v[j]
                if v[pos[1]] == (-k12 * a) % Q and v[pos[2]] == a and at == (j + 3) % R:
                    hit = (j, a)
        if hit is None:
            outside.append((coords, vals, at))
        else:
            per_shift.setdefault(hit[0], set()).add(hit[1])
    return outside, per_shift


def part_triples(rep, run, e27_dir, log_text):
    rep.note("2. the stage of 16 points, the decoders and the triples at 16 points")
    x = np.random.default_rng(MY_SEED).integers(0, Q, (N, 256))
    W = ntt_matrix()
    unit_bad = int(np.count_nonzero(exact_transform(np.eye(N, dtype=np.int64)) != W))
    rand_bad = int(np.count_nonzero(exact_transform(x) != W @ x % Q))
    refs_bad = int(np.count_nonzero(ZR @ (F16 @ x[:R] % Q) % Q != R * x[:4] % Q))
    rep.item(order_of(W0) == N and order_of(W16) == R and unit_bad == 0 and rand_bad == 0 and refs_bad == 0,
             "2.1 w = 5685 of order 256, w_16 of order 16; my two stages of 16 exact sub-transforms give W x mod q; "
             "sum_k w_16^(-rk) (F_16 u)_k = 16 u_r for r = 0 to 3",
             f"w_16 = {W16}; the 256 unit vectors and 256 random inputs, {2 * N * N} coefficients, "
             f"{unit_bad + rand_bad} differ; references {4 * 256} values, {refs_bad} differ")
    sys.path.insert(0, str(TOP / "src"))
    from pcm_ntt.crossbar import staged_ntt  # noqa: E402

    class Recording:
        def __init__(self):
            self.calls = []

        def mvm(self, blk, t=1.0):
            self.calls.append(np.array(blk, dtype=np.int64))
            return F16 @ np.array(blk, dtype=np.int64) % Q

    bad = 0
    for col in range(4):
        rec = Recording()
        theirs = staged_ntt(x[:, col], R, Q, W0, N, rec)
        U0 = first_stage(x[:, col:col + 1])
        U1 = second_stage(np.tensordot(F16, U0, axes=(1, 0)) % Q)
        mine = [U0[:, b, 0] for b in range(R)] + [U1[:, b, 0] for b in range(R)]
        bad += len(rec.calls) != 2 * R or any(not np.array_equal(a, b) for a, b in zip(rec.calls, mine))
        bad += int(np.count_nonzero(theirs != exact_transform(x[:, col:col + 1])[:, 0]))
    # the protocol: in the first stage sub-transform b takes the inputs b, b + 16, ..., b + 240; in the
    # second sub-transform j gives the outputs j, j + 16, ..., j + 240
    U0 = first_stage(x)
    Y1 = np.tensordot(F16, second_stage(np.tensordot(F16, U0, axes=(1, 0)) % Q), axes=(1, 0)) % Q
    X = result(Y1)
    words = sum(int(np.count_nonzero(U0[:, b] != x[b::R])) + int(np.count_nonzero(Y1[:, b] != X[b::R]))
                for b in range(R))
    rep.item(bad == 0 and words == 0, "2.2 my sub-transforms, from 0, are those of the protocol (first stage: "
             "sub-transform b takes the inputs b, b + 16, ..., b + 240; second: sub-transform j gives the outputs j, "
             "j + 16, ..., j + 240) and those pcm_ntt.crossbar.staged_ntt gives the array, one by one and in its order",
             f"4 inputs, 2 x 16 sub-transforms each, {bad} differ from staged_ntt; 256 inputs, {words} values differ "
             "from the words of the protocol")

    # rule `all` and rule 5 on constructed errors
    v = np.arange(1, Q, dtype=np.int64)
    singles = np.zeros((R, R * v.size), dtype=np.int64)
    for i in range(R):
        singles[i, i * v.size:(i + 1) * v.size] = v
    aa, bb = np.meshgrid(A_VALUES, A_VALUES, indexing="ij")
    pairs_a = np.zeros((R, len(PAIRS) * aa.size), dtype=np.int64)
    for p, (i, j) in enumerate(PAIRS):
        pairs_a[i, p * aa.size:(p + 1) * aa.size] = aa.ravel()
        pairs_a[j, p * aa.size:(p + 1) * aa.size] = bb.ravel()
    rng = np.random.default_rng((MY_SEED, 2))
    n = 200000
    pick = np.array([rng.choice(R, 2, replace=False) for _ in range(n)])
    pairs_any = np.zeros((R, n), dtype=np.int64)
    pairs_any[pick[:, 0], np.arange(n)] = rng.integers(1, Q, n)
    pairs_any[pick[:, 1], np.arange(n)] = rng.integers(1, Q, n)
    bad = []
    S = ZR @ singles % Q
    _, one, at = rule_all(S[0], S[1], S[2])
    if not (one.all() and np.array_equal(at, np.repeat(np.arange(R), v.size))):
        bad.append("singles")
    for label, e in (("pairs in A", pairs_a), ("pairs of any values", pairs_any)):
        S = ZR @ e % Q
        clean, one, _ = rule_all(S[0], S[1], S[2])
        if clean.any() or one.any():
            bad.append(f"{label}: {int(clean.sum())} clean, {int(one.sum())} repaired")
    rep.item(not bad, "2.3 my rule `all`: every single error (16 x 7680) repaired at its coordinate with its "
             "value; every pair with values in A (120 x 2500) and 200 000 random pairs of any values rejected",
             "; ".join(bad) or "0 differ")
    bad = []
    for label, e, want_two in (("singles", singles, None), ("pairs in A", pairs_a, True),
                               ("pairs of any values", pairs_any, None)):
        verdicts, wrong_fix = [], 0
        for start in range(0, e.shape[1], 40000):
            part = e[:, start:start + 40000]
            verdict, corr = rule_five(ZR @ part % Q)
            verdicts.append(verdict)
            wrong_fix += int(np.count_nonzero(np.any(corr != part, axis=0) & (verdict != 3)))
        verdict = np.concatenate(verdicts)
        if label == "singles":
            ok = np.all(verdict == 1) and wrong_fix == 0
        elif want_two:
            ok = np.all(verdict == 2) and wrong_fix == 0
        else:
            both = IN_A[e].sum(axis=0) == 2
            ok = np.all(verdict[both] == 2) and np.all(verdict[~both] == 3) and wrong_fix == 0
        if not ok:
            bad.append(f"{label}: {np.bincount(verdict, minlength=4).tolist()}, {wrong_fix} corrected wrongly")
    rep.item(not bad, "2.4 my rule 5 (by search over one coordinate and over pairs): every single error "
             "repaired; every pair with values in A repaired; the random pairs repaired exactly when both "
             "values lie in A, else rejected", "; ".join(bad) or "0 differ")

    t0 = time.time()
    mine, decoded = enumerate_triples()
    total = math.comb(R, 3) * len(A_VALUES) ** 3
    rep.note(f"enumeration: {decoded} patterns decoded ({total} = C(16, 3) x 50^3), {len(mine)} taken as one "
             f"error, {time.time() - t0:.0f} s")
    rows = read_csv(run / "triples_16.csv")
    theirs = [(tuple(int(v) for v in r["coordinates"].split()), tuple(parse_value(v) for v in r["values"].split()),
               int(r["repaired_at"]), int(r["value_subtracted"])) for r in rows]
    text_bad = sum(r["values"] != " ".join(written(v) for v in t[1]) for r, t in zip(rows, theirs))
    # my enumeration runs over the sets of coordinates in order and, within one, over the values as
    # residues in order: the order of the protocol
    in_order = theirs == mine
    rep.item(decoded == total and sorted(mine) == sorted(theirs) and len(set(theirs)) == len(theirs) and in_order
             and text_bad == 0 and list(rows[0]) == ["coordinates", "values", "repaired_at", "value_subtracted"],
             "2.5 triples_16.csv: every row against my enumeration (coordinates, values, coordinate repaired, value "
             "subtracted), in the order of the sets of coordinates and then of the values",
             f"mine {len(mine)}, rows {len(theirs)}, {len(set(mine) ^ set(theirs))} differ; in that order: {in_order}; "
             f"values written +-2^e: {len(rows) - text_bad} of {len(rows)}")
    second = kernel_triples()
    rep.item(sorted(second) == sorted(mine), "2.6 the same triples by the kernels of the 1820 sets of four "
             "coordinates (three values of A off the coordinate repaired)",
             f"{len(second)} by kernels, {len(set(second) ^ set(mine))} differ from the enumeration")
    share = len(mine) / total
    logged = re.search(r"taken as one error at 16 points: (\d+), share (\S+)", log_text)
    rep.item(logged is not None and int(logged.group(1)) == len(mine) and agrees(logged.group(2), share),
             "2.7 the share of triples with values in A taken as one error (mine) against the log",
             f"{len(mine)} / {total} = {share:.4e}; log {logged.group(1) + ', ' + logged.group(2) if logged else 'none'}"
             f"; against (n - 3)/(q - 1)^2 = {P_THREE:.4e}, {share / P_THREE:.3f} times")
    outside, per_shift = family(mine)
    rep.item(not outside and len(per_shift) == R and all(len(v) == 26 for v in per_shift.values()),
             "2.8 one family: every triple is a, -2^12 a, a at j, j + 5, j + 8 (mod 16), taken as one error at "
             "j + 3", f"{len(mine) - len(outside)} of {len(mine)}; {len(per_shift)} shifts j with "
             f"{sorted({len(v) for v in per_shift.values()})} values of a each (a = +-2^e, e = 0 to 12)")
    last = sorted(p.name for p in e27_dir.iterdir() if (p / "counts.csv").is_file())[-1]
    e27 = [r for r in read_csv(e27_dir / last / "counts.csv") if r["check"] == "stage of 16 points"]
    count27 = int(e27[0]["triples_taken_as_one"]) if e27 else None
    rep.item(count27 == len(mine) == len(theirs) and agrees(e27[0]["share"], share)
             and agrees(e27[0]["ratio"], share / P_THREE),
             "2.9 G1: the triples at 16 points against E27.1, its last run (counts.csv, stage of 16 points)",
             f"mine {len(mine)}, triples_16.csv {len(theirs)}, E27.1 run {last} {count27} "
             f"(share {e27[0]['share'] if e27 else '?'}, ratio {e27[0]['ratio'] if e27 else '?'})")
    return {"triples": set(mine), "share": share, "count": len(mine), "rows": theirs, "e27": (last, count27),
            "family": (outside, per_shift)}


# ------------------------------------------------------------- 3. sample --
def choose_sample(partial, wrong_rows):
    """Every instance that holds a wrong repair, and per device and calibration instance 0 and
    the instance with the most draws repaired wrongly in `positions` (ties: the lowest)."""
    chosen = []
    for row in wrong_rows:
        key = (DEVICES.index(row["device"]), CALIBRATIONS.index(row["calibration"]), int(row["instance"]))
        if key not in chosen:
            chosen.append(key)
    for d in range(len(DEVICES)):
        for c in range(len(CALIBRATIONS)):
            keys = [kk for kk in partial if kk[:2] == (d, c)]
            picks = [(d, c, 0)]
            if keys:
                picks.append(max(keys, key=lambda kk: (int(np.rint(partial[kk]["positions"] * DRAWS).sum()), -kk[2])))
            for kk in picks:
                if kk not in chosen:
                    chosen.append(kk)
    return chosen


INSTANCE_FIELDS = (["device", "calibration", "instance", "time"] + [f"rejected_{c}" for c in CLASSES]
                   + [f"wrong_{c}" for c in CLASSES] + [f"positions_{c}" for c in CLASSES] + ["wrong_transforms"])


def instance_row(d, c, k, j, rejected, wrong_repairs, draws, wrong):
    """The row of instances.csv for one instance and time, as I would write it: counts by class, the
    draws repaired wrongly / 100 by class to two decimals (none for two and for five or more), the
    wrong transforms."""
    row = {"device": DEVICES[d], "calibration": CALIBRATIONS[c], "instance": str(k), "time": TIMES[j]}
    for cl, name in enumerate(CLASSES):
        row[f"rejected_{name}"] = str(int(rejected[j, cl]))
        row[f"wrong_{name}"] = str(int(wrong_repairs[j, cl]))
    for cl, name in enumerate(CLASSES):
        row[f"positions_{name}"] = f"{int(draws[j, cl]) / DRAWS:.2f}"
    row["wrong_transforms"] = str(int(wrong[j]))
    return row


def read_instances(run):
    """{(d, c, k, j): row} of instances.csv, and its rows in their order."""
    rows = read_csv(run / "instances.csv") if (run / "instances.csv").is_file() else []
    out = {}
    for r in rows:
        out[(DEVICES.index(r["device"]), CALIBRATIONS.index(r["calibration"]), int(r["instance"]),
             TIMES.index(r["time"]))] = r
    return out, rows


ROW_FIELDS = ["device", "calibration", "time", "instance", "transform", "stage", "sub_transform",
              "wrong_coefficients", "in_A", "coordinates_and_values", "repaired_at", "value_subtracted",
              "triple_in_A", "s0", "s1", "s2", "s3", "rule_5"]


def row_key(row):
    return tuple(str(row[f]) for f in ("device", "calibration", "time", "instance", "stage", "sub_transform",
                                       "transform"))


def part_sample(rep, e25, model_class, sample, partial, e29, wrong_rows, instances):
    rep.note("3. R3: the sample of instances, rebuilt end to end under three references")
    rep.note("sample: " + ", ".join(instance_name(*k) for k in sample))
    model = model_class(F16, Q, 1, 1)
    slices_ok = all(np.array_equal(sl, (F16 >> s) & 1) for s, sl in enumerate(model.slices)) and len(model.slices) == BITS
    rep.item(slices_ok, "3.1 the trace model holds F_16 in 13 slices of 1-bit cells, least significant first, "
             "with 13 one-bit digits of the inputs", f"{len(model.slices)} slices")
    csv_rows = {row_key(r): r for r in wrong_rows}
    totals = {n: [0, 0] for n in ("classes", "positions", "wrong", "instances.csv", "records", "rows",
                                  "one wrong coefficient rejected")}
    other_same, other_cells, draws_mine, draws_theirs, draws_other = 0, 0, 0, 0, 0
    found_rows, t0 = set(), time.time()
    for key in sample:
        d, c, k = key
        mine = rebuild(e25, model, d, c, k, other_order=True)
        theirs = partial.get(key)
        rec = e29.get(key)
        diff = {}
        if theirs is None:
            rep.item(False, f"3.2 {instance_name(*key)}", "no instance file in the run")
            continue
        diff["classes"] = (int(np.count_nonzero(mine["rejected"] != theirs["rejected"]))
                           + int(np.count_nonzero(mine["wrong_repairs"] != theirs["wrong_repairs"])), 60)
        their_draws = np.rint(theirs["positions"] * DRAWS).astype(np.int64)
        exact = np.abs(theirs["positions"] - mine["draws"] / DRAWS) <= 1e-9
        diff["positions"] = (int(np.count_nonzero(~exact | (their_draws != mine["draws"]))), 30)
        diff["wrong"] = (int(np.count_nonzero(mine["wrong"] != theirs["wrong"])), 5)
        table_bad = 0
        for j in range(len(TIMES)):
            want = instance_row(d, c, k, j, mine["rejected"], mine["wrong_repairs"], mine["draws"], mine["wrong"])
            got = instances.get((d, c, k, j))
            table_bad += len(INSTANCE_FIELDS) if got is None else sum(got.get(f) != v for f, v in want.items())
        diff["instances.csv"] = (table_bad, len(TIMES) * len(INSTANCE_FIELDS))
        rec_bad = 0
        if rec is not None:
            rec_bad += int(np.count_nonzero(mine["outcomes"] != rec["blocks"][:, E29_SCHEME, :]))
            rec_bad += int(np.count_nonzero(mine["wrong"] != rec["wrong"][:, E29_SCHEME]))
            rec_bad += int(np.count_nonzero(mine["rejected"].sum(axis=1) != rec["blocks"][:, E29_SCHEME, RECOMPUTED]))
            rec_bad += int(np.count_nonzero(mine["wrong_repairs"].sum(axis=1) != rec["blocks"][:, E29_SCHEME, WRONG_REPAIR]))
        diff["records"] = (rec_bad if rec is not None else 1, 45)
        mine_rows = {row_key(r): r for r in mine["rows"]}
        their_rows = {row_key(r): {f: str(v) for f, v in r.items()} for r in partial_rows(theirs)}
        listed = {kk: r for kk, r in csv_rows.items() if (DEVICES.index(kk[0]), CALIBRATIONS.index(kk[1]),
                                                          int(kk[3])) == key}
        row_bad = len(set(mine_rows) ^ set(their_rows)) + len(set(mine_rows) ^ set(listed))
        for kk, r in mine_rows.items():
            for f in ROW_FIELDS:
                row_bad += (kk in their_rows and their_rows[kk].get(f) != r[f]) + (kk in listed and listed[kk].get(f) != r[f])
        found_rows |= set(mine_rows)
        diff["rows"] = (row_bad, max(1, len(mine_rows)) * len(ROW_FIELDS) * 2)
        diff["one wrong coefficient rejected"] = (mine["one_rejected"], 1)
        for n, (b, v) in diff.items():
            totals[n][0] += b
            totals[n][1] += v
        other_same += int(np.count_nonzero(mine["draws_other"] == their_draws))
        other_cells += their_draws.size
        draws_mine += int(mine["draws"].sum())
        draws_theirs += int(their_draws.sum())
        draws_other += int(mine["draws_other"].sum())
        bad = sum(b for b, _ in diff.values())
        rep.item(bad == 0, f"3.2 {instance_name(*key)}: classes of the rejected and of the wrong repairs, draws of "
                 "`positions`, wrong transforms and the wrong repairs one by one against the instance file, "
                 "instances.csv and wrong_repairs.csv; the six outcomes, rejections, wrong repairs and wrong "
                 "transforms against E29",
                 f"{bad} differ (" + ", ".join(f"{n} {b}" for n, (b, _) in diff.items()) + f"); at risk "
                 f"{int((mine['rejected'][:, 1:] + mine['wrong_repairs'][:, 1:]).sum())}, wrong repairs "
                 f"{int(mine['wrong_repairs'].sum())}, draws repaired wrongly {int(mine['draws'].sum())} (run "
                 f"{int(their_draws.sum())}), wrong transforms {mine['wrong'].tolist()}")
    listed_in_sample = {kk for kk in csv_rows if (DEVICES.index(kk[0]), CALIBRATIONS.index(kk[1]), int(kk[3]))
                        in sample}
    all_rows = listed_in_sample == found_rows and len(found_rows) == len(wrong_rows)
    rep.item(all_rows,
             f"3.3 every wrong repair of wrong_repairs.csv rebuilt, all fields ({len(ROW_FIELDS)})",
             f"{len(found_rows)} rebuilt, {len(wrong_rows)} listed, {len(found_rows ^ listed_in_sample)} differ")
    bad = sum(t[0] for t in totals.values())
    rep.item(bad == 0 and sample, f"3.4 the sample: {len(sample)} instances, {len(sample) * len(TIMES)} instances and "
             "times rebuilt", ", ".join(f"{n} {b} of {v} differ" for n, (b, v) in totals.items())
             + f"; {time.time() - t0:.0f} s")
    rep.item(totals["positions"][0] == 0 and draws_mine == draws_theirs,
             "3.5 the baseline `positions` reproduced exactly for the sample, with the draws of the protocol (the "
             "sub-transforms of a class by their sub-transform of the stage and, within one, by their column of the "
             "batch, chunks of 10 000, one call of the generator each)",
             f"{draws_mine} draws repaired wrongly, run {draws_theirs}; {totals['positions'][1]} cells, "
             f"{totals['positions'][0]} differ")
    rep.note(f"drawn by column of the batch first and, within one, by sub-transform (not the order of the "
             f"protocol): {draws_other} draws repaired wrongly, {other_cells - other_same} of {other_cells} cells "
             "differ from the run; the order matters")
    return all_rows


# ------------------------------------------------------------- 4. tables --
FLOATS = ["expected_any_values", "expected_positions", "three_in_A_expected_exact"] + [f"positions_{c}" for c in CLASSES]


def my_classes(partial, share):
    """My rows of classes.csv from the instance files: (device, calibration, time) -> values."""
    rows = {}
    for d, dev in enumerate(DEVICES):
        for c, cal in enumerate(CALIBRATIONS):
            keys = [(d, c, k) for k in range(INSTANCES) if (d, c, k) in partial]
            rej = np.array([partial[kk]["rejected"] for kk in keys])
            wr = np.array([partial[kk]["wrong_repairs"] for kk in keys])
            pos = np.array([partial[kk]["positions"] for kk in keys])
            for j, t in enumerate(TIMES):
                out = {"transforms": len(keys) * TRANSFORMS}
                at = rej[:, j].sum(axis=0) + wr[:, j].sum(axis=0)
                for cl, name in enumerate(CLASSES):
                    out[f"rejected_{name}"] = int(rej[:, j, cl].sum())
                    out[f"wrong_{name}"] = int(wr[:, j, cl].sum())
                    out[f"positions_{name}"] = float(np.rint(pos[:, j, cl] * DRAWS).sum()) / DRAWS
                out["positions_five_or_more"] = at[FIVE] * P_FOUR
                out["expected_any_values"] = (at[THREE_A] + at[THREE_O]) * P_THREE + at[FOUR_A:].sum() * P_FOUR
                out["three_in_A_expected_exact"] = at[THREE_A] * share
                out["expected_positions"] = sum(out[f"positions_{n}"] for n in CLASSES[1:])
                out["at"] = at
                out["raw_positions_two"] = float(pos[:, j, TWO].sum())
                rows[(dev, cal, t)] = out
    return rows


def part_tables(rep, run, partial, share, instances, instance_rows):
    rep.note("4. the tables")
    keys = all_keys()
    names = sorted(instance_name(*k) for k in keys)
    files = sorted(f.stem for f in (run / "partial").glob("*.npz"))
    entries = {"rejected": (5, 6), "wrong_repairs": (5, 6), "positions": (5, 6), "wrong": (5,), "rows": ()}
    shapes = sum(any(partial[k].get(n) is None or partial[k][n].shape != s for n, s in entries.items())
                 for k in partial)
    rep.item(files == names and shapes == 0, "4.1 instance files of the run (partial/): one per device, "
             "calibration and instance, <device>_<c>_<k>, with rejected, wrong_repairs and positions (times x "
             "classes), wrong (times) and rows", f"{len(files)} of {len(names)} files, {shapes} with other entries or shapes")
    order = [(d, c, k, j) for d, c, k in all_keys() for j in range(len(TIMES))]
    got_order = [(DEVICES.index(r["device"]), CALIBRATIONS.index(r["calibration"]), int(r["instance"]),
                  TIMES.index(r["time"])) for r in instance_rows]
    bad, cells = [], 0
    for key in order:
        d, c, k, j = key
        p = partial.get((d, c, k))
        got = instances.get(key)
        if p is None or got is None:
            bad.append(f"{key}: missing")
            continue
        draws = np.rint(p["positions"] * DRAWS).astype(np.int64)
        want = instance_row(d, c, k, j, p["rejected"], p["wrong_repairs"], draws, p["wrong"])
        cells += len(want)
        bad += [f"{instance_name(d, c, k)} {TIMES[j]} {f} {got.get(f)} / {v}" for f, v in want.items() if got.get(f) != v]
    rep.item(got_order == order and instance_rows and list(instance_rows[0]) == INSTANCE_FIELDS and not bad,
             "4.2 instances.csv: one row per device, calibration, instance and time in this order; the rejected and "
             "wrongly repaired sub-transforms by class, positions by class (the draws repaired wrongly / 100, two "
             "decimals; 0 for two and for five or more, which take no draws) and the wrong transforms equal the "
             "instance files", f"{len(instance_rows)} rows of {len(order)}, {cells} cells, {len(bad)} differ"
             + (f": {'; '.join(bad[:4])}" if bad else ""))
    rows = read_csv(run / "classes.csv")
    mine = my_classes(partial, share)
    # the same counts and draws summed from instances.csv
    from_table = {}
    for (d, c, k, j), r in instances.items():
        acc = from_table.setdefault((DEVICES[d], CALIBRATIONS[c], TIMES[j]), Counter())
        for f in INSTANCE_FIELDS[4:]:
            acc[f] += round(float(r[f]) * DRAWS) if f.startswith("positions_") else int(r[f])
    table_bad = 0
    for key, m in mine.items():
        acc = from_table.get(key, Counter())
        for name in CLASSES:
            table_bad += acc[f"rejected_{name}"] != m[f"rejected_{name}"]
            table_bad += acc[f"wrong_{name}"] != m[f"wrong_{name}"]
            if name != "five_or_more":
                table_bad += acc[f"positions_{name}"] != round(m[f"positions_{name}"] * DRAWS)
    order = [(dev, cal, t) for dev in DEVICES for cal in CALIBRATIONS for t in TIMES]
    keys_csv = [(r["device"], r["calibration"], r["time"]) for r in rows]
    bad, cells = [], 0
    for row, key in zip(rows, keys_csv):
        m = mine.get(key)
        if m is None:
            bad.append(f"{key}: no instances")
            continue
        for col, text in row.items():
            if col in ("device", "calibration", "time"):
                continue
            cells += 1
            if col in FLOATS:
                if not agrees(text, float(m[col])):
                    bad.append(f"{key} {col} {text} / {float(m[col]):.6g}")
            elif text != str(m[col]):
                bad.append(f"{key} {col} {text} / {m[col]}")
    two_draws = sum(m["raw_positions_two"] for m in mine.values())
    rep.item(keys_csv == order and not bad and cells and two_draws == 0 and table_bad == 0,
             "4.3 classes.csv: one row per device, calibration and time in the order of the plan; every count the "
             "sum of the instance files and of instances.csv, the expectations recomputed (any values: (n - 3)/(q - "
             "1)^2 for three, n (q - 1)/q^3 for four or more; exact: the share of my enumeration; positions: the draws "
             "/ 100, 0 for two, five or more at the chance for any values), to the digits printed",
             f"{len(rows)} rows, {cells} cells, {len(bad)} differ" + (f": {'; '.join(bad[:6])}" if bad else "")
             + f"; the sums of instances.csv: {table_bad} differ; positions of two wrong coefficients {two_draws:g} "
             "(rule `all` rejects every pair)")
    total = read_csv(run / "classes_total.csv")
    by_csv = {g: {"at": 0, "wrong": 0, "any": 0.0, "pos": 0.0, "pos_rounded": 0.0} for g in GROUPS}
    for row in rows:
        for g, members in GROUPS.items():
            for cl in members:
                name = CLASSES[cl]
                at = int(row[f"rejected_{name}"]) + int(row[f"wrong_{name}"])
                by_csv[g]["at"] += at
                by_csv[g]["wrong"] += int(row[f"wrong_{name}"])
                by_csv[g]["any"] += at * (P_THREE if cl in (THREE_A, THREE_O) else P_FOUR)
                by_csv[g]["pos"] += at * P_FOUR if cl == FIVE else float(row[f"positions_{name}"])
                by_csv[g]["pos_rounded"] += float(row[f"positions_{name}"])
    bad, cells, five_bad, five_cells, rounded = [], 0, [], 0, []
    for row in total:
        g = row["classes"]
        m = by_csv.get(g)
        if m is None:
            bad.append(f"{g}: not a group of the protocol")
            continue
        want = {"sub_transforms_at_risk": str(m["at"]), "wrong_repairs": str(m["wrong"])}
        for col, value in want.items():
            cells += 1
            if row[col] != value:
                bad.append(f"{g} {col} {row[col]} / {value}")
        floats = {"expected_any_values": (m["any"], None), "expected_positions": (m["pos"], None),
                  "chance_any_values": (poisson_tail(m["wrong"], m["any"]), 3),
                  "chance_positions": (poisson_tail(m["wrong"], m["pos"]), 3)}
        if g == "three_in_A":
            floats["expected_exact"] = (m["at"] * share, None)
            floats["chance_exact"] = (poisson_tail(m["wrong"], m["at"] * share), 3)
        for col, (value, sig) in floats.items():
            # the expected positions of a group with five or more wrong coefficients take the chance for
            # any values there; I count them apart
            apart = col == "expected_positions" and FIVE in GROUPS[g]
            if apart:
                five_cells += 1
            else:
                cells += 1
            if not agrees(row[col], value, sig):
                (five_bad if apart else bad).append(f"{g} {col} {row[col]} / {value:.6g}")
                if apart and agrees(row[col], m["pos_rounded"]):
                    rounded.append(g)
        for col in ("expected_exact", "chance_exact"):
            if g != "three_in_A":
                cells += 1
                if row.get(col, "") != "":
                    bad.append(f"{g} {col} {row[col]} / empty")
    rep.item([r["classes"] for r in total] == list(GROUPS) and not bad and cells,
             "4.4 classes_total.csv recounted from the counts and the draws: the groups of the protocol, the "
             "sub-transforms at risk and the wrong repairs exactly, the expectations to the digits printed, the "
             "Poisson chances of as many or more to three significant digits (all cells but the expected positions "
             "of the groups with five or more wrong coefficients)",
             f"{len(total)} rows, {cells} cells, {len(bad)} differ" + (f": {'; '.join(bad)}" if bad else ""))
    rep.item(not five_bad and five_cells, "4.5 classes_total.csv: expected_positions of three_or_more and "
             "five_or_more, with five or more wrong coefficients at the chance for any values from the counts, not "
             "from the rounded entries of classes.csv (protocol), to the digits printed",
             f"{five_cells} cells, {len(five_bad)} differ" + (f": {'; '.join(five_bad)}" if five_bad else "")
             + "; " + ", ".join(f"{g} {next(r['expected_positions'] for r in total if r['classes'] == g)} / "
                                f"{by_csv[g]['pos']:.4f}" for g in ("three_or_more", "five_or_more") if g in by_csv))
    if rounded:
        rep.note("the values written for " + ", ".join(rounded) + " (" + ", ".join(
                 next(r["expected_positions"] for r in total if r["classes"] == g) for g in rounded)
                 + ") are the sums of the entries of classes.csv rounded to four decimals ("
                 + ", ".join(f"{by_csv[g]['pos_rounded']:.4f}" for g in rounded) + "); from the counts they are "
                 + ", ".join(f"{by_csv[g]['pos']:.4f}" for g in rounded) + ", and expected_any_values of five_or_more "
                 f"is written {next(r['expected_any_values'] for r in total if r['classes'] == 'five_or_more')}; the "
                 "chances of as many or more are the same to three digits either way")
    wrong_rows = read_csv(run / "wrong_repairs.csv")
    from_files = [{f: str(v) for f, v in r.items()} for k in sorted(partial) for r in partial_rows(partial[k])]
    same = (sorted(map(row_key, wrong_rows)) == sorted(map(row_key, from_files))
            and all(r == f for r, f in zip(sorted(wrong_rows, key=row_key), sorted(from_files, key=row_key))))
    order_key = lambda r: (DEVICES.index(r["device"]), CALIBRATIONS.index(r["calibration"]),  # noqa: E731
                           int(r["instance"]), TIMES.index(r["time"]), int(r["stage"]), int(r["sub_transform"]))
    keys = [order_key(r) for r in wrong_rows]
    in_order = keys == sorted(keys) and len(set(keys)) == len(keys)
    rep.item(same and in_order and list(wrong_rows[0]) == ROW_FIELDS, "4.6 wrong_repairs.csv: the rows of the "
             "instance files, every field, its columns, and the order of the protocol (device, calibration, "
             "instance, time, stage, sub-transform)", f"{len(wrong_rows)} rows, {len(from_files)} in the instance "
             f"files; in that order: {in_order}")
    bad = []
    for r in wrong_rows:
        e = parse_error(r["coordinates_and_values"])
        s = ZR @ e % Q
        clean, one, at = rule_all(*[np.array([v]) for v in s[:3]])
        others = [i for i in range(R) if e[i] and i != at[0]]
        corrected = e.copy()
        corrected[at[0]] = (corrected[at[0]] - s[0]) % Q
        want = {"wrong_coefficients": str(int(np.count_nonzero(e))), "in_A": str(int(np.count_nonzero(IN_A[e[e != 0]]))),
                "coordinates_and_values": error_text(e), "repaired_at": str(int(at[0])), "value_subtracted": str(int(s[0])),
                "triple_in_A": str(int(len(others) == 3 and all(IN_A[e[i]] for i in others))),
                "s0": str(int(s[0])), "s1": str(int(s[1])), "s2": str(int(s[2])), "s3": str(int(s[3])),
                "rule_5": rule_five_word(e)}
        if not one[0] or not np.any(corrected):
            bad.append(f"{row_key(r)}: not a wrong repair of rule `all`")
        bad += [f"{row_key(r)} {f} {r[f]} / {v}" for f, v in want.items() if r[f] != v]
    rep.item(not bad, "4.7 wrong_repairs.csv from the error each row lists: the count of wrong coefficients and of "
             "values in A, the syndromes s0 to s3 (s3 with c_3[i] = w_16^(-3i)), the coordinate and value of rule "
             "`all`, a wrong output after it, triple_in_A and the verdict of rule 5",
             f"{len(wrong_rows)} rows x 11 fields, {len(bad)} differ" + (f": {'; '.join(bad[:4])}" if bad else ""))
    return rows, total, wrong_rows, mine, by_csv


# -------------------------------------------------------------- 5. gates --
def part_gates(rep, partial, e29, wrong_rows, tr, cfg, log_text, instances):
    rep.note("5. the gates")
    present = [k for k in all_keys() if k in partial and k in e29]
    g = {}
    diff = {2: 0, 3: 0, 4: 0}          # the instance files against the records of E29
    diff_t = {2: 0, 3: 0, 4: 0}        # instances.csv against the records of E29
    for k in present:
        p, rec = partial[k], e29[k]["blocks"][:, E29_SCHEME]
        diff[2] += int(np.count_nonzero(p["wrong_repairs"].sum(axis=1) != rec[:, WRONG_REPAIR]))
        diff[3] += int(np.count_nonzero(p["rejected"].sum(axis=1) != rec[:, RECOMPUTED]))
        diff[4] += int(np.count_nonzero(p["wrong"] != e29[k]["wrong"][:, E29_SCHEME]))
        for j in range(len(TIMES)):
            row = instances.get(k + (j,))
            if row is None:
                for n in diff_t:
                    diff_t[n] += 1
                continue
            diff_t[2] += sum(int(row[f"wrong_{c}"]) for c in CLASSES) != int(rec[j, WRONG_REPAIR])
            diff_t[3] += sum(int(row[f"rejected_{c}"]) for c in CLASSES) != int(rec[j, RECOMPUTED])
            diff_t[4] += int(row["wrong_transforms"]) != int(e29[k]["wrong"][j, E29_SCHEME])
    full = len(present) == len(all_keys())
    g[1] = tr["count"] == tr["e27"][1] == len(tr["rows"])
    for n in (2, 3, 4):
        g[n] = full and diff[n] == 0 and diff_t[n] == 0
    held, missing = 0, []
    for r in wrong_rows:
        if r["triple_in_A"] != "1":
            continue
        e = parse_error(r["coordinates_and_values"])
        at = int(r["repaired_at"])
        coords = tuple(i for i in range(R) if e[i] and i != at)
        vals = tuple(int(e[i]) for i in coords)
        listed = [t for t in tr["rows"] if t[0] == coords and t[1] == vals and t[2] == at]
        mine = [t for t in tr["triples"] if t[0] == coords and t[1] == vals and t[2] == at]
        if listed and mine:
            held += 1
        else:
            missing.append(row_key(r))
    g[5] = not missing
    sums = {n: sum(int(e29[k]["blocks"][:, E29_SCHEME, f].sum()) for k in present)
            for n, f in ((2, WRONG_REPAIR), (3, RECOMPUTED))}
    sums[4] = sum(int(e29[k]["wrong"][:, E29_SCHEME].sum()) for k in present)
    gates = (cfg or {}).get("gates", {})
    logged = dict(re.findall(r"^\[[^\]]+\] (G\d_\S+): (PASS|FAIL)$", log_text, re.M))
    text = {1: f"triples at 16 points: mine {tr['count']}, triples_16.csv {len(tr['rows'])}, E27.1 {tr['e27'][1]}",
            2: f"wrong repairs per instance and time against E29: {len(present) * len(TIMES)} values, {diff[2]} differ "
               f"in the instance files, {diff_t[2]} in instances.csv (E29: {sums[2]} in all)",
            3: f"rejected wrong sub-transforms per instance and time: {len(present) * len(TIMES)} values, {diff[3]} "
               f"differ in the instance files, {diff_t[3]} in instances.csv (E29: {sums[3]} in all)",
            4: f"wrong transforms per instance and time: {len(present) * len(TIMES)} values, {diff[4]} differ in the "
               f"instance files, {diff_t[4]} in instances.csv (E29: {sums[4]} in all)",
            5: f"{held} wrong repairs hold a triple with values in A; each a row of triples_16.csv and of my "
               f"enumeration with the same coordinate repaired; missing {len(missing)}"}
    for n in range(1, 6):
        name_cfg = [k for k in gates if k.startswith(f"G{n}_")]
        name_log = [k for k in logged if k.startswith(f"G{n}_")]
        stored = gates.get(name_cfg[0]) if name_cfg else None
        written_log = logged.get(name_log[0]) if name_log else None
        verdict = "PASS" if g[n] else "FAIL"
        rep.item(g[n] and stored is True and written_log == "PASS",
                 f"5.{n} G{n} from my counts, against config.json and the log (the gate: {verdict})",
                 f"{text[n]}; config.json {stored}, log {written_log}")
    blocks = np.array([e29[k]["blocks"][:, E29_SCHEME] for k in present])
    silent, alarms = int(blocks[..., 4].sum()), int(blocks[..., 3].sum())
    rep.item(full and silent == 0 and alarms == 0, "5.6 E29, radix 16, three references: no silent sub-transform "
             "and no false alarm, so the sub-transforms at risk are the rejected and the wrongly repaired ones "
             "(the definition of the protocol) and every other wrong one is repaired",
             f"{len(present)} instances: silent {silent}, false alarms {alarms}, repaired {int(blocks[..., 1].sum())}, "
             f"rejected {int(blocks[..., 2].sum())}, wrong repairs {int(blocks[..., 5].sum())}")
    return g, sums, held


# ------------------------------------------------------------ 6. Record --
NUMBER = r"(?<![\w.^])(\d{1,3}(?: \d{3})+(?:\.\d+)?|\d+(?:\.\d+)?(?:e[-+]?\d+)?)(?![\w])"
NOT_NUMBERS = [r"`[^`]*`", r"\bE\d+(?:\.\d+)?\b", r"\b[GR]\d\b", r"\brule \d\b", r"-?2\^\d+", r"\bj \+ \d\b",
               r"\bs[0-3]\b"]


def number_spans(text):
    masked = text
    for pattern in NOT_NUMBERS:
        masked = re.sub(pattern, lambda m: " " * len(m.group(0)), masked)
    return [(m.start(1), m.end(1), m.group(1)) for m in re.finditer(NUMBER, masked)]


def number(text):
    return int(text.replace(" ", ""))


def part_record(rep, protocol_text, run, log_text, cfg, tr, classes_rows, total_rows, wrong_rows, partial,
                e29, gates, e29_run, by_csv, done):
    rep.note("6. R4: the Record")
    record = re.sub(r"\s+", " ", protocol_text.split("## Record", 1)[1]).strip() if "## Record" in protocol_text else ""
    covered, count = [], [0]

    def trace(label, snippet, ok, detail=""):
        count[0] += 1
        at = [m.start() for m in re.finditer(re.escape(snippet), record)]
        for a in at:
            covered.append((a, a + len(snippet)))
        rep.item(bool(at) and bool(ok), f"6.{count[0]} {label}",
                 detail + ("" if at else "; passage not found in the Record: " + snippet[:60]))

    def near(text, value):
        return value is not None and agrees(text, float(value))

    stamps = re.findall(r"^\[\d{4}-\d\d-\d\d (\d\d:\d\d):\d\d JST\]", log_text, re.M)
    span = f"({stamps[0]} to {stamps[-1]} JST)" if stamps else "?"
    trace("the run and its times, from the first and the last line of the log", f"Run `{run.name}` {span}", True,
          f"log {span}")
    names = ["instances.csv", "classes.csv", "classes_total.csv", "wrong_repairs.csv", "triples_16.csv"]
    log_file = TOP / "logs" / "E29.1" / f"E29.1_{run.name}.log"
    trace("the tables and the log it names are there",
          f"`results/E29.1/{run.name}/` (" + ", ".join(f"`{n}`" for n in names) + f"), log `logs/E29.1/E29.1_{run.name}.log`",
          all((run / n).is_file() for n in names) and (log_file.is_file() or bool(log_text)), ", ".join(names))
    trace("G1 to G5 PASS (my counts, config.json, log); 416 triples at 16 points as E27.1, its run",
          f"G1 to G5 PASS: {tr['count']} triples at 16 points, as E27.1 (run `{tr['e27'][0]}`)",
          all(gates.values()) and list((cfg or {}).get("gates", {}).values()) == [True] * 5
          and len(re.findall(r"G\d_\S+: PASS", log_text)) == 5 and tr["count"] == tr["e27"][1] == 416,
          f"mine {['PASS' if gates[n] else 'FAIL' for n in range(1, 6)]}, E27.1 run {tr['e27'][0]}: {tr['e27'][1]}")
    trace("G2 to G5 in words, against the records of E29 (part 5)",
          f"the wrong repairs, the rejected wrong sub-transforms and the wrong transforms of every instance and time "
          f"equal those of E29 run `{e29_run.name}`; the triples of the wrong repairs are rows of `triples_16.csv`",
          all(gates[n] for n in (2, 3, 4, 5)) and e29_run.name == "20261225_2249", f"E29 run {e29_run.name}")

    col = lambda name: sum(int(r[name]) for r in classes_rows)  # noqa: E731
    rejected = sum(col(f"rejected_{c}") for c in CLASSES)
    wrong = sum(col(f"wrong_{c}") for c in CLASSES)
    transforms = col("transforms")
    at = {c: col(f"rejected_{c}") + col(f"wrong_{c}") for c in CLASSES}
    trace("radix 16, 1 966 080 transforms; 41 394 260 wrong sub-transforms rejected and 19 repaired wrongly "
          "(classes.csv)", "**The sub-transforms the check was given** (radix 16, 1 966 080 transforms): 41 394 260 "
          "wrong sub-transforms rejected and 19 repaired wrongly",
          (transforms, rejected, wrong) == (1966080, 41394260, 19) and R == 16 and len(wrong_rows) == 19,
          f"transforms {transforms}, rejected {rejected}, wrong repairs {wrong}, rows {len(wrong_rows)}")
    trace("3 181 316 rejected with two wrong coefficients, none repaired wrongly (classes.csv; rule `all` rejects "
          "every pair, part 2)", "Of the rejected, 3 181 316 have two wrong coefficients, which three references "
          "never repair wrongly", col("rejected_two") == 3181316 and col("wrong_two") == 0,
          f"{col('rejected_two')} rejected, {col('wrong_two')} repaired wrongly")
    want = (38212963, 3017480, 937814, 2966212, 547660, 32229271)
    got = (sum(at[c] for c in CLASSES[1:]), at["three_in_A"] + at["three_other"], at["three_in_A"],
           at["four_in_A"] + at["four_other"], at["four_in_A"], at["five_or_more"])
    trace("at risk: 38 212 963, of them 3 017 480 with three (937 814 in A), 2 966 212 with four (547 660 in A), "
          "32 229 271 with five or more (rejected + wrong repairs, classes.csv)",
          "38 212 963 sub-transforms are at risk: 3 017 480 with three wrong coefficients (937 814 with all values "
          "in A), 2 966 212 with four (547 660 with all values in A) and 32 229 271 with five or more",
          got == want, f"{got}")

    counts = [int(r["wrong_coefficients"]) for r in wrong_rows]
    three = [r for r in wrong_rows if r["wrong_coefficients"] == "3"]
    trace("the 19 wrong repairs: 3 to 16 wrong coefficients; 5 with three, all in A; 3 with four; 11 with five or "
          "more (wrong_repairs.csv)", "**The 19 wrong repairs** (`wrong_repairs.csv`) have 3 to 16 wrong "
          "coefficients: 5 have three, all with values in A; 3 have four; 11 have five or more",
          len(wrong_rows) == 19 and (min(counts), max(counts)) == (3, 16) and len(three) == 5
          and all(r["in_A"] == "3" for r in three) and counts.count(4) == 3 and sum(v >= 5 for v in counts) == 11,
          f"{len(wrong_rows)} rows, {min(counts)} to {max(counts)}, three {len(three)}, four {counts.count(4)}, "
          f"five or more {sum(v >= 5 for v in counts)}")
    stages = [r["stage"] for r in wrong_rows]
    trace("nine from the first stage and ten from the second (column stage, 1 the first)",
          "Nine come from the first stage and ten from the second", (stages.count("1"), stages.count("2")) == (9, 10),
          f"stage 1: {stages.count('1')}, stage 2: {stages.count('2')}")
    pair = [r for r in wrong_rows if (r["device"], r["calibration"], r["instance"], r["time"], r["stage"])
            == ("pcmlike", CALIBRATIONS[1], "56", "30 days", "1")]
    errs = [parse_error(r["coordinates_and_values"]) for r in pair]
    # an array: the one of a stage of an instance (programmed once, read at every time)
    per_array = Counter((r["device"], r["calibration"], r["instance"], r["stage"]) for r in wrong_rows)
    # the sign of a value of A is that of its form +-2^e (as a residue -2^e can lie below q/2)
    sign = lambda v: A_NAME[int(v)][0] if IN_A[int(v)] else None  # noqa: E731
    opposite = len(errs) == 2 and all(sign(errs[0][i]) is not None and sign(errs[1][i]) is not None
                                      and sign(errs[0][i]) != sign(errs[1][i]) for i in (1, 9, 14))
    trace("two from one array (pcmlike, per line, instance 56, 30 days, stage 1), two sub-transforms, the same "
          "coordinates 1, 9 and 14, values of opposite sign; every other array gives one",
          "two come from one array (`pcmlike`, per line, instance 56, 30 days, stage 1), in two sub-transforms, at the "
          "same coordinates 1, 9 and 14 with values of opposite sign",
          len(pair) == 2 and len({r["sub_transform"] for r in pair}) == 2
          and all(np.flatnonzero(e).tolist() == [1, 9, 14] for e in errs) and opposite
          and max(per_array.values()) == 2 and list(per_array.values()).count(2) == 1,
          f"{len(pair)} rows: " + "; ".join(f"sub-transform {r['sub_transform']}: {r['coordinates_and_values']}" for r in pair))
    fits = 0
    for r in wrong_rows:
        e = parse_error(r["coordinates_and_values"])
        s = ZR @ e % Q
        i = int(r["repaired_at"])
        fits += int(s[3] == s[0] * ZR[3, i] % Q)
    trace("the fourth syndrome never fits the one error of rule `all` (s3 against s0 z^3); rule 5 (mine) rejects "
          "all 19", "The fourth reference fits one error in none of them: rule 5 rejects all 19",
          fits == 0 and all(rule_five_word(parse_error(r["coordinates_and_values"])) == "rejected" for r in wrong_rows)
          and all(r["rule_5"] == "rejected" for r in wrong_rows), f"{fits} fit; rule 5 of the table: "
          f"{sorted({r['rule_5'] for r in wrong_rows})}")

    total = {r["classes"]: r for r in total_rows}
    labels = {"three or more": "three_or_more", "three": "three", "three, values in A": "three_in_A",
              "four": "four", "five or more": "five_or_more"}
    for m in re.finditer(r"\| (three or more|three|three, values in A|four|five or more) \| ([\d ]+?) \| (\d+) \| "
                         r"(\S+) \((\S+)\) \| (\S+) \((\S+)\) \| ([^|]*)\|", record):
        g = labels[m.group(1)]
        row = total[g]
        exact = m.group(8).strip()
        ok = (number(m.group(2)) == int(row["sub_transforms_at_risk"]) and int(m.group(3)) == int(row["wrong_repairs"])
              and near(m.group(4), float(row["expected_any_values"])) and near(m.group(5), float(row["chance_any_values"]))
              and near(m.group(6), float(row["expected_positions"])) and near(m.group(7), float(row["chance_positions"])))
        if g == "three_in_A":
            e = re.fullmatch(r"(\S+) \((\S+)\)", exact)
            ok = ok and e is not None and near(e.group(1), float(row["expected_exact"])) \
                and near(e.group(2), float(row["chance_exact"]))
        else:
            ok = ok and exact == "" and row["expected_exact"] == ""
        trace(f"table, {m.group(1)}: at risk, found, any values, positions, exact, with their chances "
              "(classes_total.csv)", m.group(0), ok,
              f"table {row['sub_transforms_at_risk']}, {row['wrong_repairs']}, {row['expected_any_values']} "
              f"({row['chance_any_values']}), {row['expected_positions']} ({row['chance_positions']})"
              + (f", {row['expected_exact']} ({row['chance_exact']})" if g == "three_in_A" else ""))
    trace("the header of the table", "**Against the baselines** (`classes_total.csv`; chance of as many or more)", True)
    t = total["three_or_more"]
    trace("in total the wrong repairs exceed errors of any values (chance below 0.01) and agree with `positions` "
          "(chance between 0.05 and 0.95) (classes_total.csv)",
          "The wrong repairs exceed what errors of any values give and agree with `positions`, which keeps the values "
          "of each sub-transform: the excess is the values",
          int(t["wrong_repairs"]) > float(t["expected_any_values"]) and float(t["chance_any_values"]) < 0.01
          and 0.05 < float(t["chance_positions"]) < 0.95,
          f"{t['wrong_repairs']} against {t['expected_any_values']} ({t['chance_any_values']}) and "
          f"{t['expected_positions']} ({t['chance_positions']})")
    trace("the chances take the wrong repairs as independent; an instance shares its arrays, and two of the 19 come "
          "from one array (wrong_repairs.csv, as above)",
          "The chances take the wrong repairs as independent; the sub-transforms of an instance share its arrays, and "
          "two of the 19 come from one array",
          len(wrong_rows) == 19 and max(per_array.values()) == 2 and list(per_array.values()).count(2) == 1,
          f"{len(per_array)} arrays hold the {len(wrong_rows)} wrong repairs, the most in one {max(per_array.values())}")
    draws = sum(int(np.rint(partial[k]["positions"][:, 1:5] * DRAWS).sum()) for k in partial)
    se = math.sqrt(draws) / DRAWS
    base = float(total["three"]["expected_positions"]) + float(total["four"]["expected_positions"])
    trace("886 draws repaired wrongly for three and four wrong coefficients (instance files), standard error "
          "sqrt(886)/100 about 0.3 of 8.86 (classes_total.csv: three + four)",
          "With 100 draws per sub-transform the baseline `positions` of three and four wrong coefficients rests on 886 "
          "draws repaired wrongly (standard error about 0.3 of its 8.86)",
          DRAWS == 100 and draws == 886 and near("0.3", se) and near("8.86", base) and near("8.86", draws / DRAWS),
          f"{draws} draws, standard error {se:.3f}, three + four {base:.2f}")
    outside, per_shift = tr["family"]
    trace("one family: the 416 triples are the 16 shifts of a, -2^12 a, a at j, j + 5, j + 8, one error at j + 3 "
          "(my enumeration and triples_16.csv, part 2)",
          "**One family of triples**: the 416 triples of `triples_16.csv` are the 16 shifts of one pattern, the values "
          "a, -2^12 a and a at the coordinates j, j + 5 and j + 8, taken as one error at j + 3",
          not outside and len(per_shift) == 16 and tr["count"] == 416 and set(tr["rows"]) == tr["triples"],
          f"{tr['count'] - len(outside)} of {tr['count']} in the family, {len(per_shift)} shifts")
    holders = [r for r in wrong_rows if r["triple_in_A"] == "1"]
    fourth_ok = True
    for r in holders:
        e = parse_error(r["coordinates_and_values"])
        at_ = int(r["repaired_at"])
        coords = tuple(i for i in range(R) if e[i] and i != at_)
        js = [j for j in range(R) if sorted([j, (j + 5) % R, (j + 8) % R]) == list(coords)]
        if r["wrong_coefficients"] == "4":
            fourth_ok &= bool(js) and e[at_] != 0 and at_ == (js[0] + 3) % R
    trace("eight wrong repairs hold such a triple: the five of three and the three of four, whose fourth wrong "
          "coefficient is at j + 3 (wrong_repairs.csv, my triples)",
          "Eight of the 19 wrong repairs hold such a triple: the five with three wrong coefficients and the three with "
          "four, whose fourth wrong coefficient is at j + 3",
          len(holders) == 8 and sum(r["wrong_coefficients"] == "3" for r in holders) == 5
          and sum(r["wrong_coefficients"] == "4" for r in holders) == 3 == counts.count(4) and fourth_ok
          and re.search(r"wrong repairs that hold a triple with values in A: 8$", log_text, re.M) is not None,
          f"{len(holders)} hold a triple ({sum(r['wrong_coefficients'] == '3' for r in holders)} of three, "
          f"{sum(r['wrong_coefficients'] == '4' for r in holders)} of four); the log says "
          + (re.search(r"hold a triple with values in A: (\d+)", log_text).group(1)
             if re.search(r"hold a triple with values in A: (\d+)", log_text) else "nothing"))
    # the line on this check: it names this file, and it holds when every item before it passes on a sample
    # that has every wrong repair and instances of every device and calibration
    me = HERE.relative_to(TOP).as_posix()
    pairs = {(d, c) for d, c, _ in done.get("sample", [])}
    trace("R3 and R4: this check, on this run; every item above PASS, the triples by two routes, the sample with "
          "every wrong repair and every device and calibration",
          f"**R3** and **R4** (`{me}`, written from this protocol alone; `independent_check.txt`): PASS on this run. "
          "The check enumerates the triples at 16 points by two routes, rebuilds the instances that hold the wrong "
          "repairs and others of every device and calibration end to end under three references with its own "
          "decoders, recounts the classes, the wrong repairs and the draws of `positions`, recomputes every "
          "expectation and chance, checks the gates against E29's records and E27.1, and traces every number of "
          "this Record",
          rep.nfail == 0 and done.get("routes") == 2 and done.get("all_rows") is True
          and len(pairs) == len(DEVICES) * len(CALIBRATIONS),
          f"{rep.npass} PASS and {rep.nfail} FAIL before this item; sample of {len(done.get('sample', []))} instances "
          f"over {len(pairs)} devices and calibrations, every wrong repair rebuilt: {done.get('all_rows')}")

    spans = number_spans(record)
    left = [t for a, b, t in spans if not any(x <= a and b <= y for x, y in covered)]
    rep.item(record and not left, f"6.{count[0] + 1} every number of the Record lies in a passage traced above",
             f"{len(spans) - len(left)} of {len(spans)} numbers" + (f"; not traced: {', '.join(left)}" if left else ""))

    # numbers of the protocol outside the Record that rest on runs
    why = re.sub(r"\s+", " ", protocol_text)
    r4 = sum(int(rec["blocks"][:, E29_SCHEME, RECOMPUTED].sum()) for rec in e29.get("radix4", {}).values())
    rep.item("26.96 times at 16 points" in why and agrees("26.96", tr["share"] / P_THREE)
             and "19 transforms through wrong" in why and wrong == 19,
             f"6.{count[0] + 2} outside the Record (Why): 19 wrong transforms, 26.96 times the share for any values "
             "at 16 points", f"{wrong} wrong repairs; {tr['share'] / P_THREE:.3f} times")
    bound = r4 * 4 * (Q - 1) / Q ** 3
    rep.item("4.46 million rejected sub-transforms (E29) would give at most 0.30" in why
             and agrees("4.46", r4 / 1e6) and agrees("0.30", bound),
             f"6.{count[0] + 3} outside the Record (Scope): radix 4, sub-transforms rejected by three references in E29 "
             "and n (q - 1)/q^3 with n = 4 over them", f"{r4} rejected (records of E29), {bound:.4f}")
    rounded = {g: by_csv[g]["pos_rounded"] for g in ("three_or_more", "five_or_more")}
    right = {g: by_csv[g]["pos"] for g in ("three_or_more", "five_or_more")}
    rep.item("(17.5997 and 8.7397 where 17.5993 and 8.7393 are right)" in why
             and agrees("17.5997", rounded["three_or_more"]) and agrees("8.7397", rounded["five_or_more"])
             and agrees("17.5993", right["three_or_more"]) and agrees("8.7393", right["five_or_more"])
             and float(total["three_or_more"]["expected_positions"]) == round(right["three_or_more"], 4)
             and float(total["five_or_more"]["expected_positions"]) == round(right["five_or_more"], 4),
             f"6.{count[0] + 4} outside the Record (Known before the run): the rounded entries of classes.csv summed give "
             "17.5997 and 8.7397, the counts and draws 17.5993 and 8.7393, which classes_total.csv now holds",
             f"rounded {rounded['three_or_more']:.4f}, {rounded['five_or_more']:.4f}; from the counts "
             f"{right['three_or_more']:.4f}, {right['five_or_more']:.4f}; classes_total.csv "
             f"{total['three_or_more']['expected_positions']}, {total['five_or_more']['expected_positions']}")


# -------------------------------------------------------- planted errors --
PLANT_SAMPLE = "pcmlike_1_056"


def plant(args):
    """Copies of the run with one planted error each; the check has to fail on every one of
    them with an item that does not fail on the unchanged copy."""
    run = Path(args.run)
    run = (run if run.is_absolute() else TOP / run).resolve()
    log = Path(args.log).resolve() if args.log else TOP / "logs" / "E29.1" / f"E29.1_{run.name}.log"
    protocol = TOP / PROTOCOL
    base = Path(args.plant).resolve()

    def change_csv(path, change):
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

    def one_more_rejected(rows):          # classes.csv: one rejected triple in A more
        row = next(r for r in rows if r["device"] == "hermes2" and r["calibration"] == CALIBRATIONS[1]
                   and r["time"] == "1 day")
        row["rejected_three_in_A"] = str(int(row["rejected_three_in_A"]) + 1)

    def value_changed(rows):              # wrong_repairs.csv: one value of a wrong coefficient
        row = next(r for r in rows if r["instance"] == "56" and r["transform"] == "159")
        row["coordinates_and_values"] = row["coordinates_and_values"].replace("14:-2^23", "14:-2^22")

    def wrong_transform_more(rows):       # instances.csv: one wrong transform more
        row = next(r for r in rows if r["device"] == "pcmlike" and r["calibration"] == CALIBRATIONS[1]
                   and r["instance"] == "56" and r["time"] == "30 days")
        row["wrong_transforms"] = str(int(row["wrong_transforms"]) + 1)

    def triple_moved(rows):               # triples_16.csv: one coordinate repaired changed
        rows[7]["repaired_at"] = str((int(rows[7]["repaired_at"]) + 1) % R)

    def one_more_draw(tree):              # the instance file of the sample: one draw more at 30 days
        path = tree / "partial" / f"{PLANT_SAMPLE}.npz"
        with np.load(path, allow_pickle=False) as z:
            data = {n: z[n].copy() for n in z.files}
        data["positions"][3, THREE_A] += 1 / DRAWS
        np.savez(path, **data)

    plants = [
        ("unchanged", "copy without a planted error", None),
        ("classes", "classes.csv: hermes2 per line 1 day, one rejected sub-transform with three values in A more",
         lambda tree, prot, lg: change_csv(tree / "classes.csv", one_more_rejected)),
        ("wrong_repairs", "wrong_repairs.csv: pcmlike per line, instance 56, transform 159, the value at 14 "
         "-2^23 -> -2^22", lambda tree, prot, lg: change_csv(tree / "wrong_repairs.csv", value_changed)),
        ("instances", "instances.csv: pcmlike per line, instance 56, 30 days, one wrong transform more",
         lambda tree, prot, lg: change_csv(tree / "instances.csv", wrong_transform_more)),
        ("triples", "triples_16.csv: the coordinate repaired of one row moved by one",
         lambda tree, prot, lg: change_csv(tree / "triples_16.csv", triple_moved)),
        ("positions", f"instance file {PLANT_SAMPLE}: one draw repaired wrongly more at 30 days",
         lambda tree, prot, lg: one_more_draw(tree)),
        ("record", "Record: 937 814 with all values in A -> 937 841",
         lambda tree, prot, lg: edit(prot, "(937 814 with all values in A)", "(937 841 with all values in A)")),
        ("log_gate", "log: G3 FAIL",
         lambda tree, prot, lg: edit(lg, "G3_rejections_equal_E29: PASS", "G3_rejections_equal_E29: FAIL")),
    ]
    rep = Report()
    rep.note(f"E29.1 planted errors on copies of run {run.name}; each copy is checked in full with the sample "
             f"{PLANT_SAMPLE}")
    unchanged = set()
    for name, text, change in plants:
        folder = base / name
        if folder.exists():
            shutil.rmtree(folder)
        tree = folder / run.name
        shutil.copytree(run, tree, ignore=shutil.ignore_patterns("independent_check.txt"))
        prot = folder / protocol.name
        lg = folder / log.name
        shutil.copyfile(protocol, prot)
        shutil.copyfile(log, lg)
        if change is not None:
            change(tree, prot, lg)
        command = [sys.executable, "-B", str(HERE), "--run", str(tree), "--log", str(lg), "--protocol", str(prot),
                   "--sample", PLANT_SAMPLE, "--out", str(folder / "check.txt")]
        done = subprocess.run(command, cwd=TOP, capture_output=True, text=True)
        failed = [line for line in done.stdout.splitlines() if line.startswith("FAIL")]
        labels = {line.split(":", 1)[0] for line in failed}
        last = done.stdout.strip().splitlines()[-1] if done.stdout.strip() else "no output: " + done.stderr[-300:]
        if change is None:
            unchanged = labels
            rep.note(f"{text}: {last}; failing items: {', '.join(sorted(labels)) or 'none'}")
            continue
        new = sorted(labels - unchanged)
        rep.item(bool(new) and done.returncode == 1, f"planted: {text}", f"{last}; new failing items: "
                 + ("; ".join(new) if new else "none"))
        shutil.rmtree(tree / "partial")
    total = f"TOTAL  {rep.npass} PASS, {rep.nfail} FAIL"
    rep.lines.append(total)
    print(total, flush=True)
    (base / "planted_errors.txt").write_text("\n".join(rep.lines) + "\n")
    return 0 if rep.nfail == 0 else 1


# ------------------------------------------------------------------ main --
PARTS = [1, 2, 3, 4, 5, 6]


def run_check(args):
    run = Path(args.run)
    if not run.is_absolute():
        run = (Path.cwd() / run) if (Path.cwd() / run).exists() else TOP / run
    run = run.resolve()
    log_path = Path(args.log) if args.log else TOP / "logs" / "E29.1" / f"E29.1_{run.name}.log"
    protocol = Path(args.protocol) if args.protocol else TOP / PROTOCOL
    parts = {int(v) for v in args.parts.split(",") if v.strip()}
    rep = Report()
    rep.note(f"E29.1 independent check of run {run.name}; parts {sorted(parts)}")
    cfg = json.loads((run / "config.json").read_text()) if (run / "config.json").is_file() else None
    log_text = log_path.read_text() if log_path.is_file() else ""
    e29_run = TOP / ((cfg or {}).get("config", {}).get("E29_RUN") or "results/E29/20261225_2249")
    e27_dir = TOP / "results" / "E27.1"
    partial = load_partial(run)
    classes_rows = read_csv(run / "classes.csv")
    total_rows = read_csv(run / "classes_total.csv")
    wrong_rows = read_csv(run / "wrong_repairs.csv")
    e29 = load_e29(e29_run)
    with np.load(e29_run / "records" / "instances.npz") as z:
        e29["radix4"] = {}
        for name in z.files:
            prefix, field = name.split("__", 1)
            if prefix.split("_")[2] == "4" and field == "blocks":
                e29["radix4"][prefix] = {"blocks": z[name]}
    e29_16 = {k: v for k, v in e29.items() if k != "radix4"}
    if 1 in parts:
        tables = {"classes": (list(classes_rows[0]), classes_rows), "classes_total": (list(total_rows[0]), total_rows),
                  "wrong_repairs": (list(wrong_rows[0]), wrong_rows)}
        part_run(rep, run, cfg, log_text, tables)
    instances, instance_rows = read_instances(run)
    done = {}
    tr = part_triples(rep, run, e27_dir, log_text) if parts & {2, 4, 5, 6} else None
    if tr is not None:
        done["routes"] = 2                     # the enumeration and the kernels, items 2.5 and 2.6
    if 3 in parts:
        e25, model_class = import_e25()
        if args.sample == "auto":
            sample = choose_sample(partial, wrong_rows)
        else:
            sample = [parse_name(v) for v in args.sample.split(",") if v.strip()]
        done["all_rows"] = part_sample(rep, e25, model_class, sample, partial, e29_16, wrong_rows, instances)
        done["sample"] = sample
    by_csv = None
    if parts & {4, 6}:
        by_csv = part_tables(rep, run, partial, tr["share"], instances, instance_rows)[4]
    gates = None
    if parts & {5, 6}:
        gates, _, _ = part_gates(rep, partial, e29_16, wrong_rows, tr, cfg, log_text, instances)
    if 6 in parts:
        part_record(rep, protocol.read_text(), run, log_text, cfg, tr, classes_rows, total_rows, wrong_rows, partial,
                    e29, gates, e29_run, by_csv, done)
    total = f"TOTAL  {rep.npass} PASS, {rep.nfail} FAIL"
    rep.lines.append(total)
    print(total, flush=True)
    out = Path(args.out) if args.out else (run / "independent_check.txt" if parts >= set(PARTS)
                                           and args.sample == "auto" else None)
    if out is not None:
        out.write_text("\n".join(rep.lines) + "\n")
    return 0 if rep.nfail == 0 else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", required=True, help="run folder, e.g. results/E29.1/<run>")
    ap.add_argument("--parts", default=",".join(map(str, PARTS)), help="parts to run, e.g. 1,4,5")
    ap.add_argument("--sample", default="auto", help="instances rebuilt in part 3: auto or names like pcmlike_1_056")
    ap.add_argument("--log", help="log of the run (default logs/E29.1/E29.1_<run>.log)")
    ap.add_argument("--protocol", help="protocol (default experiments/E29.1/E29_1_protocol.md)")
    ap.add_argument("--out", help="file for the text (default <run>/independent_check.txt, written only when "
                                  "every part runs on the automatic sample)")
    ap.add_argument("--plant", help="folder for copies of the run with planted errors")
    args = ap.parse_args()
    if args.plant:
        return plant(args)
    return run_check(args)


if __name__ == "__main__":
    raise SystemExit(main())
