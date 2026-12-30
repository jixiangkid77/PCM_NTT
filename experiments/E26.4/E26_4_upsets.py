"""E26.4: what does a single upset inside the checker do?

The check guards the outputs of the array, and nothing guards the check. Here one stored bit of the
checker is flipped, or one gate gives the wrong value in one cycle, and the verdict is compared with
that of the undisturbed circuit: is a wrong output passed, a right one repaired, does a verdict fail
to come, is the next transform hurt? Every flip-flop and every clock gate is upset in every cycle of
a transform, in the netlists of E26 to E27.2. The netlist is simulated cycle by cycle with 64 copies
in every machine word, from the functions that the library gives its cells.

Usage:  python experiments/E26.4/E26_4_upsets.py [--smoke] [--resume RUN]
"""
import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E26.3")]
import E26_4_config as C  # noqa: E402
from E26_3_layout import LIB, OUT_PINS, parse  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.alphabet import alphabet  # noqa: E402
from pcm_ntt.stats import exact_interval  # noqa: E402

ROOT, FULL = runs.ROOT, ~np.uint64(0)
CLEAN, CORRECTED, REJECTED, NONE = range(4)
# outcome of the transform with the upset, against the undisturbed circuit
OUTCOMES = ("same verdict", "same verdict, later or earlier", "right output rejected", "wrong output rejected instead of repaired",
            "rejected output repaired wrongly", "right output changed by a repair", "wrong repair", "wrong output passed as clean",
            "no verdict")                                              # 4 to 7: a wrong output is delivered


# ------------------------------------------------------------------ the netlist as a program over words
def functions():
    """Output functions of the combinational cells of the library as expressions of their input pins."""
    text, out = (ROOT / LIB).read_text(), {}
    for block in re.split(r'\n\s*cell \(', text)[1:]:
        name = re.match(r'"?(\w+)', block)[1]
        pins = re.split(r'\n\s*pin ?\(', block)[1:]
        got = {}
        for p in pins:
            f = re.search(r'\bfunction : "([^"]*)"', p)
            if f:
                got[re.match(r'"?(\w+)', p)[1]] = f[1]
        out[name] = got
    return out


def expression(f, pins):
    """A library function (! & | and brackets) for numpy words; pins: name -> what stands for it."""
    s = re.sub(r"\b(\w+)\b", lambda m: pins[m[1]] if m[1] in pins else m[1], f)
    return s.replace("!", "~").replace("+", "|").replace("*", "&")


class Circuit:
    """The cells in order, each net a row of words."""

    def __init__(self, path):
        cells, self.outputs, alias = parse(path)
        lib, self.index = functions(), {}
        self.root = lambda n: self.root(alias[n]) if n in alias else n
        self.flops, self.gates, self.clock_gates, todo = [], [], [], []
        for name, (kind, pins) in cells.items():
            pins = {p: self.root(n) for p, n in pins.items()}
            if kind.startswith("sky130_fd_sc_hd__dfxtp"):
                self.flops.append((name, pins["D"], pins["CLK"], pins["Q"]))
            elif kind.startswith("sky130_fd_sc_hd__dlclkp"):
                self.clock_gates.append((name, pins["GATE"], pins["GCLK"]))
            else:
                for p, n in pins.items():
                    if p in OUT_PINS:
                        ins = {q: v for q, v in pins.items() if q not in OUT_PINS}
                        todo.append((n, lib[kind][p], ins))
        gated = {g for _, _, g in self.clock_gates} | {"clk"}
        known = {q for _, _, _, q in self.flops} | {"1'b0", "1'b1", "1'h0", "1'h1"}
        driven = {n for n, _, _ in todo} | known | gated
        used = {n for _, _, ins in todo for n in ins.values()} | {d for _, d, _, _ in self.flops} | {g for _, g, _ in self.clock_gates}
        self.inputs = sorted(used - driven)
        known |= set(self.inputs)
        while todo:                                                    # each cell after those that drive it
            later = []
            for n, f, ins in todo:
                if all(v in known for v in ins.values()):
                    self.gates.append((n, f, ins))
                    known.add(n)
                else:
                    later.append((n, f, ins))
            assert len(later) < len(todo), "a loop of gates"
            todo = later
        nets = [q for _, _, _, q in self.flops] + self.inputs + [n for n, _, _ in self.gates]
        self.index = {n: i for i, n in enumerate(nets)}
        self.state = len(self.flops)
        at = lambda n: "0" if n in ("1'b0", "1'h0") else "F" if n in ("1'b1", "1'h1") else f"v[{self.index[n]}]"  # noqa: E731
        lines = [f"    v[{self.index[n]}] = {expression(f, {p: at(x) for p, x in ins.items()})}" for n, f, ins in self.gates]
        flipped = [f"{line}\n    if {self.index[n]} in w: v[{self.index[n]}] ^= w[{self.index[n]}]" for line, (n, _, _) in zip(lines, self.gates)]
        space = {}
        exec("def settle(v, F):\n" + "\n".join(lines) + "\ndef settle_with(v, F, w):\n" + "\n".join(flipped), space)
        self.settle, self.settle_with = space["settle"], space["settle_with"]
        gate_of = {g: k for k, (_, _, g) in enumerate(self.clock_gates)}
        self.domain = np.array([gate_of.get(c, -1) for _, _, c, _ in self.flops])
        self.d = np.array([self.index[self.root(d)] for _, d, _, _ in self.flops])
        self.enable = [self.index[g] for _, g, _ in self.clock_gates]

    def bus(self, v, name, width):
        """An output bus as words, bit by bit."""
        return [v[self.index[self.root(f"{name}[{k}]" if width > 1 else name)]] for k in range(width)]


# ------------------------------------------------------------------ outputs with errors
def outputs(kind, n, rng):
    """OUTPUTS transforms: errors, inputs, outputs, and the coordinates of the errors."""
    w = pow(C.OMEGA, 256 // n, C.Q)
    F = np.array([[pow(w, i * j % n, C.Q) for j in range(n)] for i in range(n)], dtype=np.int64)
    x, e = rng.integers(0, C.Q, (n, C.OUTPUTS)), np.zeros((n, C.OUTPUTS), dtype=np.int64)
    A, count = alphabet(2, 1, C.Q), {"no error": 0, "one": 1, "two": 2, "eight": 8}[kind if kind == "no error" else kind.split()[0]]
    for c in range(C.OUTPUTS):
        at = rng.choice(n, count, replace=False)
        while count == 2 and (at[0] - at[1]) % (n // 2) == 0:          # rule 7 rejects equal values half a turn apart
            at = rng.choice(n, count, replace=False)
        e[at, c] = rng.choice(A, count)
    return e, x, (F @ x + e) % C.Q


def bits(values, pick, width):
    """Bit planes of values[pick], one value for each copy of the circuit."""
    v = values[pick]
    return [np.packbits((v >> k & 1).astype(np.uint8), bitorder="little").view(np.uint64) for k in range(width)]


def unpack(planes):
    """The numbers behind bit planes, one for each copy."""
    return sum(np.unpackbits(p.view(np.uint8), bitorder="little").astype(np.int64) << k for k, p in enumerate(planes))


# ------------------------------------------------------------------ one batch of upsets
def simulate(circuit, n, refs, y, x, pick, upsets, second, cycles):
    """Two transforms through all copies; upsets: (cycle, kind, element, copy) with kind 0 a flip-flop, 1 a clock gate,
    2 a gate output. The second transform begins in cycle `second`. Returns for both the verdict, its fields and its
    cycle, and the number of verdicts."""
    copies = len(pick)
    v = np.zeros((len(circuit.index), copies // 64), dtype=np.uint64)
    nw = {256: 8, 16: 4}[n]
    planes = {"x": [[bits(x[r], pick, 13) for r in range(refs)]], "y": [bits(y[n - 1 - k], pick, 13) for k in range(n)]}
    by_cycle = {}
    order = np.argsort(upsets[0], kind="stable")
    for c, kind, i, copy in zip(*(u[order] for u in upsets)):
        w = by_cycle.setdefault(int(c), {}).setdefault((int(kind), int(i)), np.zeros(copies // 64, dtype=np.uint64))
        w[copy // 64] ^= np.uint64(1) << np.uint64(copy % 64)

    def set_input(name, value, width=1):
        for k in range(width):
            net = circuit.index.get(circuit.root(f"{name}[{k}]" if width > 1 else name))
            if net is not None:
                v[net] = value[k] if isinstance(value, list) else (FULL if value else 0)
    found = [{k: np.zeros(copies, dtype=np.int64) for k in ("verdict", "location", "value", "location2", "value2", "cycle")} for _ in range(2)]
    for f in found:
        f["verdict"][:] = NONE
    seen = np.zeros(copies, dtype=np.int64)
    for t in range(-4, cycles):                                        # t = 0: the begin of the first transform
        first = t if t < second else t - second
        busy = 0 <= first
        set_input("rst_n", t >= -1)
        set_input("begin_t", busy and first == 0)
        set_input("y_valid", busy and 1 <= first <= n)
        if busy and first == 0:
            for r in range(refs):
                set_input(f"x{r}", planes["x"][0][r], 13)
        if busy and 1 <= first <= n:
            set_input("y", planes["y"][first - 1], 13)
        hit = by_cycle.get(t, {})
        for (kind, i), w in hit.items():
            if kind == 0:
                v[i] ^= w                                              # the stored bit flips at the start of the cycle
        wires = {circuit.state + len(circuit.inputs) + i: w for (kind, i), w in hit.items() if kind == 2}
        if wires:
            circuit.settle_with(v, FULL, wires)
        else:
            circuit.settle(v, FULL)
        valid = unpack(circuit.bus(v, "valid", 1)).astype(bool)
        if valid.any() and t >= 0:
            at = np.nonzero(valid)[0]
            clean, corrected = (unpack(circuit.bus(v, k, 1))[at] for k in ("clean", "corrected"))
            reject, two = unpack(circuit.bus(v, "reject", 1))[at], (unpack(circuit.bus(v, "two", 1))[at] if refs == 4 else 0 * at)
            several = clean + corrected + reject != 1                  # no or more than one kind of verdict: taken as rejected
            verdict = np.where(several, REJECTED, np.where(clean == 1, CLEAN, np.where(corrected == 1, CORRECTED, REJECTED)))
            fields = {"location": unpack(circuit.bus(v, "location", nw))[at], "value": unpack(circuit.bus(v, "repair_value", 13))[at]}
            if refs == 4:
                fields.update({"location2": unpack(circuit.bus(v, "location2", nw))[at], "value2": unpack(circuit.bus(v, "repair_value2", 13))[at]})
            which = np.where(t >= second + n, 1, 0)                    # a verdict belongs to the transform read last
            f = found[int(which)]
            new = f["verdict"][at] == NONE
            p = at[new]
            f["verdict"][p], f["cycle"][p] = verdict[new], t
            for k, val in fields.items():
                keep = (verdict[new] == CORRECTED) & ((two[new] == 1) if k.endswith("2") else True)
                f[k][p] = np.where(keep, val[new], -1 if k.startswith("location") else 0)
            seen[at] += 1
        clock = [np.array(v[e]) for e in circuit.enable]
        for (kind, i), w in hit.items():
            if kind == 1:
                clock[i] ^= w                                          # the latch of a clock gate holds the wrong enable
        new = v[circuit.d]
        for g in range(-1, len(clock)):
            m = circuit.domain == g
            if m.any():
                if g < 0:
                    v[:circuit.state][m] = new[m]
                else:
                    old = v[:circuit.state][m]
                    v[:circuit.state][m] = (new[m] & clock[g]) | (old & ~clock[g])
    return found, seen


def outcome(f, g, e, pick):
    """The transform with the upset (f) against the undisturbed one (g), the true errors e and the coordinate order."""
    same = np.ones(len(pick), dtype=bool)
    for k in ("verdict", "location", "value", "location2", "value2"):
        same &= f[k] == g[k]
    w = np.count_nonzero(e, axis=0)[pick]
    fixed = np.zeros(len(pick), dtype=bool)                            # what the repair of f leaves is right
    c = np.nonzero(f["verdict"] == CORRECTED)[0]
    left = e[:, pick[c]].copy()
    for a, b in (("location", "value"), ("location2", "value2")):
        on = f[a][c] >= 0
        left[np.minimum(f[a][c][on], len(e) - 1), np.nonzero(on)[0]] -= f[b][c][on]
    fixed[c] = ~(left % C.Q).any(axis=0)
    was_repair = g["verdict"] == CORRECTED
    out = np.full(len(pick), -1)
    rules = [(f["verdict"] == NONE, 8), (same & (f["cycle"] == g["cycle"]), 0), (same, 1), ((f["verdict"] == CLEAN) & (w > 0), 7),
             ((f["verdict"] == CORRECTED) & (w == 0) & ~fixed, 5), ((f["verdict"] == CORRECTED) & (w > 0) & ~fixed & was_repair, 6),
             ((f["verdict"] == CORRECTED) & (w > 0) & ~fixed, 4), ((f["verdict"] == REJECTED) & (w == 0), 2),
             ((f["verdict"] == REJECTED) & was_repair, 3), (np.ones(len(pick), dtype=bool), 1)]
    for m, k in rules:
        out[(out < 0) & m] = k
    return out


def run_circuit(name, log):
    path, _, n, refs = C.CIRCUITS[name]
    circuit = Circuit(path)
    copies, rows, by_register = 64 * C.WORDS, [], []
    log.info(f"{name}: {circuit.state} flip-flops, {len(circuit.clock_gates)} clock gates, {len(circuit.gates)} gate outputs")
    for k, kind in enumerate(C.KINDS):
        rng = np.random.default_rng([C.SEED, n, refs, k])
        e, x, y = outputs(kind, n, rng)
        none = tuple(np.zeros(0, dtype=np.int64) for _ in range(4))
        every = np.resize(np.arange(C.OUTPUTS), 64 * max(1, C.OUTPUTS // 64 + 1))
        far = n + 2000
        free, _ = simulate(circuit, n, refs, y, x, every, none, far, far)
        last = int(free[0]["cycle"].max())
        second = last + C.WAIT
        cycles = second + last + C.EXTRA
        free, seen = simulate(circuit, n, refs, y, x, every, none, second, cycles)
        assert (seen == 2).all() and all((free[0][q] == free[1][q]).all() for q in ("verdict", "location", "value", "location2", "value2"))
        ref = [{q: v[:C.OUTPUTS] for q, v in f.items()} for f in free]
        want = {"no error": CLEAN, "eight wrong coefficients, values in A": REJECTED}.get(kind, CORRECTED if refs == 4 or k == 1 else REJECTED)
        assert (ref[0]["verdict"] == want).all(), (kind, ref[0]["verdict"])
        elements = [(0, i) for i in range(circuit.state)] + [(1, i) for i in range(len(circuit.clock_gates))]
        # from the begin to the last cycle before the next transform begins
        plan = np.array([(t, a, i) for a, i in elements for t in range(second)], dtype=np.int64)
        tests = [("stored bits", plan[s:s + copies]) for s in range(0, len(plan), copies)]
        for _ in range(C.GATE_UPSETS):
            tests.append(("gate outputs", np.stack([rng.integers(0, second, copies), np.full(copies, 2), rng.integers(0, len(circuit.gates), copies)], 1)))
        count = {s: [np.zeros(len(OUTCOMES), dtype=np.int64), np.zeros(len(OUTCOMES), dtype=np.int64), 0] for s in ("stored bits", "gate outputs")}
        harm = np.zeros(circuit.state + len(circuit.clock_gates), dtype=np.int64)
        for s, part in tests:
            pick = rng.integers(0, C.OUTPUTS, copies)
            found, seen = simulate(circuit, n, refs, y, x, pick, (part[:, 0], part[:, 1], part[:, 2], np.arange(len(part))), second, cycles)
            use = slice(0, len(part))
            for j in range(2):
                o = outcome({q: v[use] for q, v in found[j].items()}, {q: v[pick[use]] for q, v in ref[j].items()}, e, pick[use])
                count[s][j] += np.bincount(o, minlength=len(OUTCOMES))
                if j == 0 and s == "stored bits":
                    bad = (o >= 4) & (o <= 7)
                    np.add.at(harm, part[bad, 2] + np.where(part[bad, 1] == 1, circuit.state, 0), 1)
            count[s][2] += int((seen[use] != 2).sum())
            assert (seen[len(part):] == 2).all()                       # copies without an upset stay as they were
        for s, (one, two, extra) in count.items():
            total = int(one.sum())
            bad = int(one[4:8].sum())
            lo, hi = exact_interval(bad, total)
            rows.append({"circuit": name, "output": kind, "upset": s, "elements": len(elements) if s == "stored bits" else len(circuit.gates),
                         "cycles": second, "upsets": total, **{o: int(v) for o, v in zip(OUTCOMES, one)}, "harmful": bad, "harmful_share": f"{bad / total:.5f}",
                         "lo": f"{lo:.5f}", "hi": f"{hi:.5f}", "next_transform_harmful": int(two[4:8].sum()), "next_transform_no_verdict": int(two[8]),
                         "next_transform_rejected": int(two[2] + two[3]), "not_two_verdicts": extra})
            log.info(f"{name}, {kind}, {s}: {total} upsets, harmful {bad}, no verdict {int(one[8])}, next transform harmful {int(two[4:8].sum())}")
        nets = [f[3] for f in circuit.flops] + [g[2] for g in circuit.clock_gates]
        group = lambda s: re.sub(r"\[\d+\]", "", s)  # noqa: E731
        groups = {}
        for i, net in enumerate(nets):
            groups.setdefault(group(net), []).append(i)
        by_register += [{"circuit": name, "output": kind, "register": g, "bits": len(i), "harmful_upsets": int(harm[i].sum()),
                         "share_of_its_upsets": f"{harm[i].sum() / (len(i) * second):.4f}"} for g, i in groups.items() if harm[i].sum()]
    return rows, by_register


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume", default=None, metavar="RUN")
    a = ap.parse_args()
    if a.smoke:
        for k, v in C.SMOKE.items():
            setattr(C, k, v)
    run_dir, stamp = runs.new_run("E26.4", "_smoke" if a.smoke else "", a.resume)
    log = runs.get_logger("E26.4", stamp)
    log.info(f"E26.4 run {stamp}: single upsets inside the checker")
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    rows, registers = [], []
    for name in C.CIRCUITS:
        f = part / (re.sub(r"\W+", "_", name) + ".json")
        if not f.exists():
            f.write_text(json.dumps(run_circuit(name, log)))
        r, b = json.loads(f.read_text())
        rows, registers = rows + r, registers + b
    report.table(run_dir, "upsets", rows, log)
    report.table(run_dir, "registers", registers, log)
    gates = {"G1_no_right_output_passes_wrong_after_a_clean_verdict": all(r["wrong output passed as clean"] == 0 for r in rows if r["output"] == "no error")}
    files = [HERE / f for f in ("E26_4_config.py", "E26_4_upsets.py")] + [HERE.parent / "E26.3" / f for f in ("E26_3_config.py", "E26_3_layout.py")]
    files += sorted((ROOT / "src" / "pcm_ntt").glob("*.py")) + [ROOT / p for p, *_ in C.CIRCUITS.values()]
    runs.save_config(run_dir, {k: getattr(C, k) for k in dir(C) if k.isupper() and k != "SMOKE"}, files, {"gates": gates})
    log.info("done")


if __name__ == "__main__":
    main()
