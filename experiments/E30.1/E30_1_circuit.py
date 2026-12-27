"""The circuits of E30.1: the decoders of a code (code_front.v), the reduction of a coded output (reduce_code.v) and
the decision of the four references that also takes the places of flagged outputs (checker_code4.v), with the flow of
E26.1 and E26.2, on vectors of E30's arrays and on constructed ones."""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ("E26", "E26.1", "E26.2", "E28", "E29", "E25", "E30")]
import E30_1_config as C  # noqa: E402
import E30_1_outcomes as O  # noqa: E402
import E26_1_cell_delays as F  # noqa: E402
import E26_2_staged_check as G  # noqa: E402
import E26_hardware as H  # noqa: E402
import E30_codes_and_checks as E  # noqa: E402
import E30_config as EC  # noqa: E402
from E25_measured_devices import TIMES, calibration, deviations  # noqa: E402
from pcm_ntt import runs  # noqa: E402
from pcm_ntt.checker import CORRECTED, REJECTED  # noqa: E402

ROOT, Q = runs.ROOT, C.Q
F.SYN = G.SYN = "synth/E30.1"                                           # the scripts and reports of the flow go here
F.BUILD = G.BUILD = "build/E30.1"
FRONT, REDUCE, CHECK = "rtl/E30.1/code_front.v", "rtl/E30.1/reduce_code.v", "rtl/E30.1/checker_code4.v"
STREAM, MUL = "rtl/E27.2/checker_stream4.v", H.UNITS[1]
WHAT = ("decoders", "reduction", "decision")
SHORT = {"AN per digit, best A": "AN", "ABN per digit, best A": "ABN"}


def head(part, i):
    """The files with the sizes: of 16 points in part B, and of the code."""
    return ([G.SMALL] if part == "B" else []) + [C.PARTS[part]["sizes"][i]]


def designs():
    """name: (what, part, place of the code); the decision depends on the part alone and takes the first code's period."""
    out = {}
    for part in C.PARTS:
        for i, f in enumerate(C.FAMILIES):
            out[f"decoders, {SHORT[f]}, part {part}"] = ("decoders", part, i)
            out[f"reduction, {SHORT[f]}, part {part}"] = ("reduction", part, i)
        out[f"decision, part {part}"] = ("decision", part, 0)
    return out


def sources(what, part, i):
    pre = head(part, i)
    if what == "decoders":
        return "code_front", pre + [H.BASE[0], FRONT], pre + ["tb/E30.1/tb_front.v"], "tb_front"
    if what == "reduction":
        return "reduce_code", pre + [H.BASE[0], REDUCE], pre + ["tb/E30.1/tb_reduce_code.v"], "tb_reduce_code"
    return "checker_code4_top", pre + H.BASE + [STREAM, CHECK, MUL], pre + ["tb/E30.1/tb_code4_edge.v"], "tb_code4_edge"


for _name, _what in designs().items():
    _top, _src, _tb, _tb_top = sources(*_what)
    G.DESIGNS[_name] = (_top, _src, None, _tb, _tb_top)


def constants_of(part, i, code):
    """R0: the sizes in the file of a code are those of the code of E30."""
    want = {"CODE_A": code.A, "CODE_B": code.B, "CODE_C": code.cell_bits, "CODE_S": code.slices,
            "CODE_INVERSE": pow(code.A * code.B, -1, Q)}
    text = (ROOT / C.PARTS[part]["sizes"][i]).read_text()
    got = {w[1]: int(w[2]) for w in (line.split() for line in text.splitlines()) if w and w[0] == "`define"}
    top = (1 << (C.PARTS[part]["rows"] * ((1 << code.cell_bits) - 1)).bit_length()) - 1        # of a converter
    largest = top * sum(1 << (code.cell_bits * s) for s in range(code.slices))
    named = 1 << (code.cell_bits * (code.slices - 1))                          # what a decoder can take off or add
    return all(got[k] == v for k, v in want.items()) and largest < 1 << got["CODE_YW"] \
        and (largest + named) * ((1 << 13) - 1) < 1 << got["CODE_VW"], got


# ------------------------------------------------------------------ the decoders
def digit_outputs(part, code, where, count, rng):
    """Outputs of every digit of `count` products on the array of the code: (outputs, products, digits), and their
    errors; where: None for an array without errors, or the case of E30 (instance 0). Products with an output that no
    converter gives (a partial sum below 0) are left out."""
    M, bits = O.matrix(part), C.PARTS[part]["bits"]
    n, model = len(M), E.CodedModel(M, code)
    many = 1 if where is None else 64
    x = rng.integers(0, Q, (n, many * count))
    if where is None:
        words = np.zeros((n, count, 13), dtype=np.int64)
    else:
        if part == "A":
            D = model.residuals(model.instance(EC.A_SEED), float(where))
        else:
            name, c, j = where
            tag = [EC.B_SEED, EC.B_DEVICES.index(name), c, 0]
            D = deviations(model, name, bits, calibration(name, bits), np.random.default_rng(tag + [0]), EC.B_CALIBRATIONS[c],
                           np.random.default_rng(tag + [0, 7]))[j]
        ev = model.run(D, x)
        words = E.words(bits, ev, n, x.shape[1], 13)
    digit = (x[:, :, None] >> np.arange(13)) & 1
    Y = np.einsum("ij,jpd->ipd", M * (code.A * code.B), digit) + words
    good = np.nonzero((Y >= 0).all(axis=(0, 2)))[0][:count]
    assert len(good) == count
    return Y[:, good], words[:, good], x[:, good]


def front_words(Y, lanes, width):
    """The words of the testbench: product, digit, group; lane 0 in the low bits."""
    n, B, digits = Y.shape
    g = Y.transpose(1, 2, 0).reshape(B * digits * (n // lanes), lanes)
    return [sum(int(v) << (width * lane) for lane, v in enumerate(row)) for row in g]


def front_model(code, words):
    """What the decoders give: the error that they name in every output of a digit, the flags, and the count and the
    places of the flagged outputs of every product."""
    _, flagged = code.decode(words)
    return np.where(flagged, 0, code.table[words % code.A]), flagged, O.places(flagged.any(axis=2))


def front_read(text, code, shape, lanes):
    """What the testbench of the decoders prints: named errors and flags (outputs, products, digits), and the list of
    flagged outputs of every product; None where it is not complete."""
    n, B, digits = shape
    bits = ("".join(line.split()[1:]) for line in text.splitlines() if line.startswith("Y "))
    lines = np.array([[int(v) for v in line] for line in bits], dtype=bool)
    lists = np.array([[int(v) for v in line.split()[1:]] for line in text.splitlines() if line.startswith("F ")])
    if lines.shape != (n * B * digits // lanes, lanes * (3 + code.slices)) or len(lists) != B:
        return None
    wrong, flag, minus = (lines[:, k * lanes:(k + 1) * lanes][:, ::-1] for k in range(3))
    slices = lines[:, 3 * lanes:].reshape(-1, lanes, code.slices)[:, ::-1, ::-1]
    value = (slices * (1 << (code.cell_bits * np.arange(code.slices)))).sum(axis=2) * np.where(minus, -1, 1)
    order = lambda a: a.reshape(B, digits, n).transpose(2, 0, 1)  # noqa: E731
    return order(np.where(wrong & ~flag, value, 0)), order(wrong & flag), lists


def front_mismatches(text, code, words, lanes):
    """The testbench against the model: every error that is named or flagged, and the list of every product."""
    named, flagged, (count, first, second) = front_model(code, words)
    got = front_read(text, code, words.shape, lanes)
    if got is None:
        return words.size
    bad = int((got[0] != named).sum()) + int((got[1] != flagged).sum())
    for (k, a, b), c, i, j in zip(got[2], count, first, second):
        bad += int(k != c or (c == 1 and a != i) or (c == 2 and {a, b} != {i, j}))
    return bad


def pair_products(part, code):
    """Every single decision and every pair of two decisions of one output, each wrong by one level, as errors of the
    outputs of products: (outputs, products, digits)."""
    single = np.zeros((2 * code.slices * 13, 13), dtype=np.int64)
    k = np.arange(len(single))
    single[k, k % 13] = (1 - 2 * (k // 13 % 2)) << (code.cell_bits * (k // 26))
    rows = np.concatenate([single, E.pairs_of(code.slices, 13, code.cell_bits, True)[0]])
    if C.SMOKE:
        rows = rows[::97]
    n = C.PARTS[part]["rows"]
    rows = np.concatenate([rows, np.zeros((-len(rows) % n, 13), dtype=np.int64)])
    return rows.reshape(-1, n, 13).transpose(1, 0, 2)


def flag_products(part, code, count, rng):
    """Errors of products with none to five outputs that the code flags, each in one to three digits, often in one
    group of lanes and in the first and the last digit."""
    n, words = C.PARTS[part]["rows"], np.zeros((C.PARTS[part]["rows"], count, 13), dtype=np.int64)
    pairs = E.pairs_of(code.slices, 13, code.cell_bits, True)[0]
    pairs = pairs[np.count_nonzero(pairs, axis=1) == 1].sum(axis=1)              # two decisions of one digit
    pairs = pairs[code.decode(pairs)[1]]
    for c in range(count):
        some = c % 6
        near = int(rng.integers(0, n - 8)) + np.arange(8)
        for k in rng.choice(near if c // 6 % 2 else n, some, replace=False):
            digits = rng.choice(13, int(rng.integers(1, 4)), replace=False)
            digits[0] = (0, 12, digits[0])[c // 12 % 3]
            words[k, c, digits] = rng.choice(pairs, len(digits))
    return words


def with_errors(part, code, words, rng):
    """Outputs of every digit of products with uniform inputs, with the errors `words`; an output that would fall below
    0 gets a multiple of A B more."""
    n, B = words.shape[:2]
    x = rng.integers(0, Q, (n, B))
    Y = np.einsum("ij,jpd->ipd", O.matrix(part) * (code.A * code.B), (x[:, :, None] >> np.arange(13)) & 1) + words
    return Y + np.maximum(0, -(Y // (code.A * code.B))) * code.A * code.B


def front(run_dir, design, part, i, code, sizes, netlist, energy, tests, log):
    lanes, width, period = sizes["CODE_LANES"], sizes["CODE_YW"], C.PARTS[part]["period"][i]
    digits = -(-lanes * width // 4)

    def go(tag, Y, words, mode, power):
        path = G.save_hex(run_dir, f"{G.key_of(design)}_{tag}", front_words(Y, lanes, width), digits)
        text, cycles, pw = G.simulate(run_dir, design, netlist, tag, [f"+S={path}"],
                                      [f"-DCASES={Y.shape[1]}", f"-DPERIOD={period}"], mode, power)
        return front_mismatches(text, code, words, lanes), cycles, pw
    rng = np.random.default_rng([C.SEED, i, 1])
    errors, flags = pair_products(part, code), flag_products(part, code, C.FLAG_PRODUCTS, rng)
    vectors = {"every decision and every pair of decisions of an output": (with_errors(part, code, errors, rng), errors),
               "products with up to five flagged outputs": (with_errors(part, code, flags, rng), flags)}
    where = C.FRONT_WINDOWS[part][-1]
    Yd, wd, _ = digit_outputs(part, code, where[1], 8 * C.FRONT_CASES[part], np.random.default_rng([C.SEED, i, 2]))
    vectors[f"products of an array of E30, {where[0]}"] = (Yd, wd)
    for (name, (Y, words)), tag in zip(vectors.items(), ("pairs", "flags", "products")):
        for mode in ("rtl", "zero delay", "cell delays"):
            keep = np.arange(Y.shape[1]) if mode == "rtl" else H.spread(0, Y.shape[1], C.NET_PRODUCTS[part])
            tag_ = f"{tag}{'' if mode == 'rtl' else '_netlist'}"
            bad, _, _ = go(tag_, Y[:, keep], words[:, keep], mode, False)
            if tag_ == "pairs":                       # too much to keep; the list is complete and made here
                for f in (run_dir / "rtl").glob(f"{G.key_of(design)}_pairs*"):
                    f.unlink()
            _, flagged, (count, _, _) = front_model(code, words[:, keep])
            tests.append({"design": design, "simulation": mode, "vectors": name, "count": int(Y[:, keep].size),
                          "digit_outputs_with_an_error": int((words[:, keep] != 0).sum()), "flagged": int(flagged.sum()),
                          "products": len(keep), "products_with_a_flag": int((count > 0).sum()), "mismatches": bad})
            log.info(f"test {tests[-1]}")
    for k, (label, where) in enumerate(C.FRONT_WINDOWS[part]):
        Y, words, _ = digit_outputs(part, code, where, C.FRONT_CASES[part], np.random.default_rng([C.SEED, i, 3, k]))
        for mode in G.C.EDGE_DELAY_NS:
            bad, cycles, pw = go(str(k), Y, words, mode, True)
            energy.append((label, C.FRONT_CASES[part], period, mode, cycles, pw, bad))


# ------------------------------------------------------------------ the reduction
def two_s(values, VW):
    """Sums as the reduction takes them: VW bits and a sign in two's complement."""
    return [int(v) & ((1 << (VW + 1)) - 1) for v in values]


def reduction(run_dir, design, part, i, code, sizes, netlist, energy, tests, log):
    n, period, VW = C.PARTS[part]["rows"], C.PARTS[part]["period"][i], sizes["CODE_VW"]
    M, factor, inverse, digits = O.matrix(part), code.A * code.B, sizes["CODE_INVERSE"], VW // 4 + 1

    def go(tag, s, mode, power):
        path = G.save_hex(run_dir, f"{G.key_of(design)}_{tag}", two_s(s, VW), digits)
        text, cycles, pw = G.simulate(run_dir, design, netlist, tag, [f"+S={path}"],
                                      [f"-DCASES={len(s)}", f"-DPERIOD={period}"], mode, power)
        got = G.numbers(text, "R", 0).ravel()
        want = np.array([int(v) * inverse % Q for v in s])
        return int(len(got) != len(want)) or int((got != want).sum()), cycles, pw
    rng = np.random.default_rng([C.SEED, i, 4])
    top = (1 << VW) - 1
    tests_ = [1 << k for k in range(VW)] + [top, top - 1, 0, Q, Q - 1, factor, factor * (Q - 1), factor * n * (Q - 1) ** 2]
    tests_ += [-1, -Q, -factor, -((1 << 13) - 1) << (code.cell_bits * (code.slices - 1)), -top, -top - 1]
    tests_ += [int(v) for v in rng.integers(-top - 1, top + 1, C.REDUCE_TESTS, dtype=np.int64)]
    for mode in ("rtl", "zero delay", "cell delays"):
        bad, _, _ = go("test", tests_, mode, False)
        tests.append({"design": design, "simulation": mode,
                      "vectors": "every single bit, the largest and the smallest sums, uniform ones", "count": len(tests_),
                      "digit_outputs_with_an_error": "", "flagged": "", "products": "", "products_with_a_flag": "",
                      "mismatches": bad})
        log.info(f"test {tests[-1]}")
    x = rng.integers(0, Q, (n, C.REDUCED))
    s = [int(v) for v in (factor * (M @ x)).T.ravel()]
    for mode in G.C.EDGE_DELAY_NS:
        bad, cycles, pw = go("0", s, mode, True)
        energy.append(("outputs of products", C.REDUCED, period, mode, cycles, pw, bad))


# ------------------------------------------------------------------ the decision
WINDOWS = ("no error", "one wrong output", "two wrong outputs, values in A", "equal values half a turn apart",
           "three wrong outputs, values in A", "one flag, repaired", "one flag, rejected", "two flags, repaired",
           "two flags, rejected", "more than two flags")          # in the order of KINDS


def errors_of(kind, T, n, A, rng, spread=False):
    """T errors (n by T) and flags of one kind."""
    e, flags, at = np.zeros((n, T), dtype=np.int64), np.zeros(T, dtype=np.int64), np.zeros((2, T), dtype=np.int64)
    k = WINDOWS.index(kind)
    for c in range(T):
        i = rng.choice(n, 5, replace=False)
        if k == 1 and spread:
            i[0] = (2 * c + 1) * n // (2 * T)
        weight = (0, 1, 2, 2, 3)[k] if k < 5 else 0
        e[i[:weight], c] = rng.choice(A, weight)
        if k == 3:
            i[0] %= n // 2
            e[:, c] = 0
            e[[i[0], i[0] + n // 2], c] = rng.choice(A)
        if k in (5, 6):
            flags[c], at[:, c] = 1, i[0]
            e[i[0], c] = rng.integers(1, Q)
        if k in (7, 8):
            i[:2] = np.sort(i[:2])
            flags[c], at[:, c] = 2, i[:2]
            e[i[:2], c] = rng.integers(1, Q, 2)
        if k in (6, 8):
            e[i[2], c] = rng.choice(A)
        if k == 9:
            flags[c], at[:, c] = 3, np.sort(i[:2])
            e[i[:3], c] = rng.integers(1, Q, 3)
    return e, flags, at


def outputs(rules, S, rng):
    """Complete outputs with the syndromes S, the error on the first four outputs, and the inputs."""
    n = len(rules.root)
    e = np.zeros((n, S.shape[1]), dtype=np.int64)
    e[:4] = H.solve_mod(rules.dec.C[:4, :4], S, Q)
    x = rng.integers(0, Q, e.shape)
    return (O.matrix("A" if n == C.N else "B") @ x + e) % Q, x


def decision_vectors(part, rules, cases, rng):
    """Syndromes, flags and places, and the name of the set of each."""
    n, A = len(rules.root), np.nonzero(rules.inA)[0]
    S, flags, at, name = [], [], [], []

    def add(label, s, f, a):
        S.append(s), flags.append(f), at.append(a)
        name.extend([label] * s.shape[1])
    for kind in WINDOWS:
        e, f, a = errors_of(kind, C.VEC_EACH, n, A, rng)
        add(kind, rules.dec.syndromes(e, 4), f, a)
    e, f, a = errors_of("one flag, repaired", 4 * n if not C.SMOKE else n, n, A, rng)
    k = np.arange(e.shape[1])
    e[:], a[:] = 0, k % n
    e[k % n, k] = np.where(k < n, 0, rng.integers(1, Q, len(k)))         # every place, first with no error there
    add("one flag at every place", rules.dec.syndromes(e, 4), f, a)
    e, f, a = errors_of("two flags, repaired", C.VEC_EACH, n, A, rng)
    e[a[0], np.arange(e.shape[1])] = 0
    add("two flags, one of the two outputs right", rules.dec.syndromes(e, 4), f, a)
    # every comparison of the circuit on its own: what can be repaired, with one syndrome changed
    each = [errors_of(WINDOWS[j], C.VEC_EACH // 4, n, A, rng) for j in (1, 2, 5, 7)]
    e, f, a = (np.concatenate([v[m] for v in each], axis=-1) for m in range(3))
    s, k = rules.dec.syndromes(e, 4), np.arange(e.shape[1])
    s[k % 4, k] = (s[k % 4, k] + rng.integers(1, Q, len(k))) % Q
    add("one syndrome changed", s, f, a)
    s, k = rng.integers(1, Q, (4, C.VEC_EACH)), np.arange(C.VEC_EACH)
    f, a = k // 16 % 3, np.sort(np.argsort(rng.random((n, len(k))), axis=0)[:2], axis=0)
    add("every set of syndromes that are 0", np.where(k // 2 ** np.arange(4)[:, None] % 2, 0, s), f, np.where(f > 0, a, 0))
    # two errors with s1 = 0 that are not half a turn apart: v_j z_j = -v_i z_i with both values in A
    i, j, v = (g.ravel() for g in np.meshgrid(np.arange(n), np.arange(n), A, indexing="ij"))
    u = Q - v * rules.root[i] % Q * rules.root[(-j) % n] % Q
    m = np.nonzero((i < j) & (j - i != n // 2) & rules.inA[u])[0]
    if len(m):
        m = rng.permutation(m)[:C.VEC_EACH]
        e, k = np.zeros((n, len(m)), dtype=np.int64), np.arange(len(m))
        e[i[m], k], e[j[m], k] = v[m], u[m]
        add("two wrong outputs, values in A, s1 = 0", rules.dec.syndromes(e, 4), *np.zeros((1, len(m)), dtype=np.int64),
            np.zeros((2, len(m)), dtype=np.int64))
    take = rng.permutation(cases.shape[1])[:C.DEVICE_VECTORS]
    add("products of the arrays of E30", cases[:4, take], cases[4, take], cases[5:7, take])
    return (np.concatenate(S, axis=1).astype(np.int64), np.concatenate(flags).astype(np.int64),
            np.concatenate(at, axis=1).astype(np.int64), np.array(name))


def decision(run_dir, design, part, cases, netlist, energy, tests, log):
    n, p = C.PARTS[part]["rows"], C.PARTS[part]
    rules = E.References(n, Q, p["bits"])
    A = np.nonzero(rules.inA)[0]

    def go(tag, S, flags, at, gap, extra, mode, power):
        y, x = outputs(rules, S, np.random.default_rng([C.SEED, 5]))
        args = G.outputs(run_dir, f"{G.key_of(design)}_{tag}", y, x, 4)
        args.append(f"+F={G.save_hex(run_dir, f'{G.key_of(design)}_{tag}_f', np.stack([flags, *at]).T, 4)}")
        text, cycles, pw = G.simulate(run_dir, design, netlist, tag, args + ["+P=1", f"+GAP={gap}"] + extra,
                                      [f"-DCASES={S.shape[1]}"], mode, power)
        return H.parse(text, "C", 4, True), cycles, pw
    S, flags, at, name = decision_vectors(part, rules, cases, np.random.default_rng([C.SEED, 6, n]))
    want = O.decide(rules, S, flags, *at)
    # the outputs themselves follow from these (outputs() above); those of the RTL are too many to keep
    G.save_hex(run_dir, f"{G.key_of(design)}_vectors", np.stack([*S, flags, *at]).T, 4)
    for mode, per in (("rtl", C.STREAM_PER_SET), ("zero delay", C.NET_PER_SET), ("cell delays", C.NET_PER_SET)):
        # of the products of E30 eight times as many
        keep = np.concatenate([np.nonzero(name == s)[0][H.spread(0, int((name == s).sum()), per * (1 + 7 * s.startswith("prod")))]
                               for s in dict.fromkeys(name)])
        if mode == "rtl" and not C.SMOKE:
            keep = np.arange(len(name))
        # the RTL gets every output alone, so that no decision waits for the one before it; the netlist one after the other
        tag = "test" if mode == "rtl" else "test_netlist"
        got, _, _ = go(tag, S[:, keep], flags[keep], at[:, keep], C.ALONE_GAP if mode == "rtl" else 0, [], mode, False)
        if mode == "rtl":
            for f in (run_dir / "rtl").glob(f"{G.key_of(design)}_test_*.hex"):
                f.unlink()
        assert len(got[0]) == len(keep)
        bad = H.mismatches(got, tuple(v[..., keep] for v in want))
        for s in dict.fromkeys(name):
            m = name[keep] == s
            tests.append({"design": design, "simulation": mode, "vectors": s, "count": int(m.sum()),
                          "clean": int((got[0][m] == 0).sum()), "corrected": int((got[0][m] == CORRECTED).sum()),
                          "rejected": int((got[0][m] == REJECTED).sum()), "mismatches": int(bad[m].sum()),
                          "cycles_min": int(got[3][m].min()), "cycles_max": int(got[3][m].max())})
        log.info(f"decisions {design}, {mode}: {len(keep)} outputs, mismatches {int(bad.sum())}")
    T = C.CHECKED + 2
    for k, kind in enumerate(WINDOWS):
        e, f, a = errors_of(kind, T, n, A, np.random.default_rng([C.SEED, 7, k]), spread=True)
        S = rules.dec.syndromes(e, 4)
        want = O.decide(rules, S, f, *a)[0]
        long = part == "B" and kind in (WINDOWS[2], WINDOWS[7])
        period = C.LONG_PERIOD if long else p["period"][0]
        for mode in G.C.EDGE_DELAY_NS:
            got, cycles, pw = go(str(k), S, f, a, period - 1 - n, ["+WINDOW"], mode, True)
            # the verdict of the last product of the window may come on its closing edge
            bad = int(len(got[0]) < C.CHECKED - 1) + int((got[0] != want[:len(got[0])]).sum())
            energy.append((kind, C.CHECKED, period, mode, cycles, pw, bad))


# ------------------------------------------------------------------ all of them, one after the other
def chain(run_dir, part, i, code, sizes, log):
    """Products of an array of E30 with many errors through the RTL of the decoders, the reduction and the decision: the
    sum of an output over the digits is corrected by what the decoders name, the flags go to the decision, and what it
    delivers is compared with the right product."""
    n, lanes, period = C.PARTS[part]["rows"], sizes["CODE_LANES"], C.PARTS[part]["period"][i]
    short, where = SHORT[C.FAMILIES[i]], C.FRONT_WINDOWS[part][-1]
    refs = E.References(n, Q, C.PARTS[part]["bits"])
    Y, words, x = digit_outputs(part, code, where[1], C.CHAINED[part], np.random.default_rng([C.SEED, i, 8]))
    B = Y.shape[1]

    def go(design, args, defs):
        return G.simulate(run_dir, design, None, f"chain_{short}", args, defs, "rtl", False)[0]
    name = f"decoders, {short}, part {part}"
    path = G.save_hex(run_dir, f"chain_{part}_{short}_digits", front_words(Y, lanes, sizes["CODE_YW"]),
                      -(-lanes * sizes["CODE_YW"] // 4))
    named, _, lists = front_read(go(name, [f"+S={path}"], [f"-DCASES={B}", f"-DPERIOD={period}"]), code, Y.shape, lanes)
    s = ((Y - named) << np.arange(13)).sum(axis=2)
    VW = sizes["CODE_VW"]
    path = G.save_hex(run_dir, f"chain_{part}_{short}_sums", two_s(s.T.ravel(), VW), VW // 4 + 1)
    text = go(f"reduction, {short}, part {part}", [f"+S={path}"], [f"-DCASES={s.size}", f"-DPERIOD={period}"])
    y = G.numbers(text, "R", 0).reshape(B, n).T
    args = G.outputs(run_dir, f"chain_{part}_{short}", y, x, 4)
    args.append(f"+F={G.save_hex(run_dir, f'chain_{part}_{short}_f', lists, 4)}")
    text = go(f"decision, part {part}", args + ["+P=1", "+GAP=0"], [f"-DCASES={B}"])
    v, places, values, _ = H.parse(text, "C", 4, True)
    right, left = O.matrix(part) @ x % Q, y.copy()
    for at, value in zip(places, values):
        m = np.nonzero((v == CORRECTED) & (at >= 0))[0]
        left[at[m], m] = (left[at[m], m] - value[m]) % Q
    good = (left == right).all(axis=0)
    # the model on the same products
    e, flagged = code.decode(words)
    e = (e << np.arange(13)).sum(axis=2) % Q
    flags, first, second = O.places(flagged.any(axis=2))
    want = O.outcome_of(e, O.decide(refs, refs.dec.syndromes(e, 4), flags, first, second), np.zeros(B, dtype=bool), Q)
    got = np.select([v == REJECTED, ~good, v == CORRECTED], [2, 3, 1], 0)
    row = {"part": part, "code": short, "array": where[0], "products": B, "digit_outputs_with_an_error": int((words != 0).sum()),
           "named_by_the_decoders": int((named != 0).sum()), "sums_below_0": int((s < 0).sum()),
           "products_with_a_flag": int((lists[:, 0] > 0).sum()),
           **{f"decision_{k}": int((got == j).sum()) for j, k in enumerate(("accepted", "repaired", "rejected"))},
           "delivered_right": int((good & (v != REJECTED)).sum()), "delivered_wrong": int((got == 3).sum()),
           "different_from_the_model": int((got != want).sum())}
    log.info(f"chain {row}")
    return row


# ------------------------------------------------------------------
def run(run_dir, codes, part_dir, log):
    if C.SMOKE:
        for key, v in G.C.SMOKE.items():
            setattr(G.C, key, v)
    for d in (F.BUILD, f"{F.SYN}/out"):
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    H.mapping_library()
    implementation, energies, tests, decided, r0 = [], [], [], [], True
    for design, (what, part, i) in designs().items():
        path = part_dir / f"circuit_{G.key_of(design)}.json"
        code = codes[part][C.FAMILIES[i]]
        ok, sizes = constants_of(part, i, code)
        r0 &= ok
        done = G.kept(path)
        if done["implementation"] is None:
            top, src = G.DESIGNS[design][:2]
            netlist, area = F.synthesize(G.key_of(design), top, src)
            typ = F.timing(G.key_of(design), top, netlist, sdf=True)
            slow = F.timing(G.key_of(design), top, netlist, lib=F.SLOW_LIB, tag="_slow")
            clock_mw = typ["clock_pin_net_pF"] * 1e-12 * G.C.VDD ** 2 / (C.CLOCK_NS * 1e-9) * 1e3
            row = {"design": design, "netlist": netlist, "cell_area_um2": area, "setup_slack_ns": typ["setup"],
                   "hold_slack_ns": typ["hold"], "max_transition_violations": typ["slew"],
                   "max_capacitance_violations": typ["cap"], "clock_pin_net_mW": round(clock_mw, 6),
                   "clock_needed_slow_corner_ns": round(C.CLOCK_NS - slow["setup"], 4)}
            log.info(f"implementation {row}")
            energy, mine = [], []
            if what == "decoders":
                front(run_dir, design, part, i, code, sizes, netlist, energy, mine, log)
            elif what == "reduction":
                reduction(run_dir, design, part, i, code, sizes, netlist, energy, mine, log)
            else:
                stems = sorted(part_dir.glob(f"{part}_*.npz"))
                cases = np.concatenate([np.load(f)[key] for f in stems for key in ("cases_0", "cases_1")], axis=1)
                decision(run_dir, design, part, cases, netlist, energy, mine, log)
            rows = []
            for label, count, period, mode, cycles, pw, bad in energy:
                r = H.energy_row(design, mode, label, count, cycles, pw, clock_mw)
                rows.append({"design": design, "simulation": mode, "window": label, "period_cycles": period, "count": count,
                             "cycles": cycles, **{k: r[k] for k in ("power_mW", "sequential_mW", "combinational_mW", "clock_mW",
                                                                    "clock_pin_net_mW", "energy_nJ")},
                             "energy_each_nJ": round(r["energy_nJ"] / count, 5), "mismatches": int(bad)})
                log.info(f"energy {rows[-1]}")
            done = {"implementation": row, "decisions": mine, "windows": rows}
            G.keep(path, done)
        implementation.append(done["implementation"])
        (decided if what == "decision" else tests).extend(done["decisions"])
        energies += done["windows"]
    chains = [chain(run_dir, part, i, codes[part][f], constants_of(part, i, codes[part][f])[1], log)
              for part in C.PARTS for i, f in enumerate(C.FAMILIES)]
    return implementation, energies, tests, decided, chains, r0


def files():
    """Every source of the circuits, their testbenches and the programs of the flow."""
    out = {f for name in designs() for f in G.DESIGNS[name][1] + G.DESIGNS[name][3]} | {F.SDF_TOP, H.CONSTR}
    programs = (("E26", "E26_config.py"), ("E26", "E26_hardware.py"), ("E26.1", "E26_1_config.py"),
                ("E26.1", "E26_1_cell_delays.py"), ("E26.2", "E26_2_config.py"), ("E26.2", "E26_2_staged_check.py"))
    return [HERE.parent / d / f for d, f in programs] + [ROOT / f for f in sorted(out)]
