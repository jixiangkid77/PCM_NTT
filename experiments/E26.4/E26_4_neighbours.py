"""E26.4, second part: the transforms before and after the one that is hit.

In the first part the checker starts from its reset and the same output comes twice. Here the transform
that is hit follows a right output, a repaired one or a rejected one, whose values are still in the
registers of the checker, and a right output comes after it. A verdict that an upset leaves for that
one, or a repair that it calls back from the registers, then does harm which the first part cannot show.
Every flip-flop and every clock gate is upset in every cycle, as in the first part.

Usage:  python experiments/E26.4/E26_4_neighbours.py --run results/E26.4/<run> [--smoke]
"""
import argparse
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE), str(HERE.parent / "E26.3")]
import E26_4_config as C  # noqa: E402
from E26_4_upsets import CLEAN, CORRECTED, FULL, NONE, OUTCOMES, REJECTED, Circuit, bits, outcome, outputs, simulate, unpack  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402

ROOT, SEED, WORKERS = runs.ROOT, 2641, 2
BEFORE = {"right": "no error", "repaired": {3: "one wrong coefficient", 4: "two wrong coefficients, values in A"}, "rejected": "eight wrong coefficients, values in A"}
FIELDS = ("verdict", "location", "value", "location2", "value2", "cycle")


def run_on(circuit, n, refs, series, start, upsets, begins, cycles, keep=None):
    """Transforms one after another. series: (y, x, pick) of each, begins: the cycle of each begin, start: the stored bits and
    inputs in the cycle of the first begin, or None for a reset before it; upsets as in `simulate`. The first verdict from the
    begin of the first transform until the cycle before the last coefficient of the next one belongs to it, and so on from
    last coefficient to last coefficient. Returns the verdicts, their number, and the stored bits and inputs in cycle `keep`."""
    copies, nw = len(series[0][2]), {256: 8, 16: 4}[n]
    v = np.zeros((len(circuit.index), copies // 64), dtype=np.uint64)
    fixed = circuit.state + len(circuit.inputs)
    if start is not None:
        v[:fixed] = start
    planes = [([bits(x[r], pick, 13) for r in range(refs)], [bits(y[n - 1 - k], pick, 13) for k in range(n)]) for y, x, pick in series]
    by_cycle, kept = {}, None
    order = np.argsort(upsets[0], kind="stable")
    for c, kind, i, copy in zip(*(u[order] for u in upsets)):
        w = by_cycle.setdefault(int(c), {}).setdefault((int(kind), int(i)), np.zeros(copies // 64, dtype=np.uint64))
        w[copy // 64] ^= np.uint64(1) << np.uint64(copy % 64)

    def set_input(name, value, width=1):
        for k in range(width):
            net = circuit.index.get(circuit.root(f"{name}[{k}]" if width > 1 else name))
            if net is not None:
                v[net] = value[k] if isinstance(value, list) else (FULL if value else 0)
    found = [{k: np.zeros(copies, dtype=np.int64) for k in FIELDS} for _ in series]
    for f in found:
        f["verdict"][:] = NONE
    seen = np.zeros(copies, dtype=np.int64)
    for t in range(-4 if start is None else 0, cycles):
        if t == keep:
            kept = v[:fixed].copy()
        now = max([j for j, b in enumerate(begins) if t >= b], default=None)
        first = -1 if now is None else t - begins[now]
        set_input("rst_n", start is not None or t >= -1)
        set_input("begin_t", first == 0)
        set_input("y_valid", 1 <= first <= n)
        if first == 0:
            for r in range(refs):
                set_input(f"x{r}", planes[now][0][r], 13)
        if 1 <= first <= n:
            set_input("y", planes[now][1][first - 1], 13)
        hit = by_cycle.get(t, {})
        for (kind, i), w in hit.items():
            if kind == 0:
                v[i] ^= w
        circuit.settle(v, FULL)
        valid = unpack(circuit.bus(v, "valid", 1)).astype(bool)
        if valid.any() and t >= 0:
            at = np.nonzero(valid)[0]
            clean, corrected, reject = (unpack(circuit.bus(v, k, 1))[at] for k in ("clean", "corrected", "reject"))
            two = unpack(circuit.bus(v, "two", 1))[at] if refs == 4 else 0 * at
            verdict = np.where(clean + corrected + reject != 1, REJECTED, np.where(clean == 1, CLEAN, np.where(corrected == 1, CORRECTED, REJECTED)))
            fields = {"location": unpack(circuit.bus(v, "location", nw))[at], "value": unpack(circuit.bus(v, "repair_value", 13))[at]}
            if refs == 4:
                fields.update({"location2": unpack(circuit.bus(v, "location2", nw))[at], "value2": unpack(circuit.bus(v, "repair_value2", 13))[at]})
            f = found[max([j for j, b in enumerate(begins) if t >= b + n], default=0)]
            new = f["verdict"][at] == NONE
            p = at[new]
            f["verdict"][p], f["cycle"][p] = verdict[new], t
            for k, val in fields.items():
                right = (verdict[new] == CORRECTED) & ((two[new] == 1) if k.endswith("2") else True)
                f[k][p] = np.where(right, val[new], -1 if k.startswith("location") else 0)
            seen[at] += 1
        clock = [np.array(v[e]) for e in circuit.enable]
        for (kind, i), w in hit.items():
            if kind == 1:
                clock[i] ^= w
        new = v[circuit.d]
        for g in range(-1, len(clock)):
            m = circuit.domain == g
            if m.any():
                old = v[:circuit.state][m]
                v[:circuit.state][m] = new[m] if g < 0 else (new[m] & clock[g]) | (old & ~clock[g])
    return found, seen, kept


NOTHING = tuple(np.zeros(0, dtype=np.int64) for _ in range(4))


def same_as_first_part(name):
    """The same upsets in this simulation, from the reset and with the same output twice, and in that of the first part."""
    path, _, n, refs = C.CIRCUITS[name]
    circuit, copies, rng = Circuit(path), 64 * C.WORDS, np.random.default_rng([SEED, n, refs, 99])
    _, x, y = outputs("one wrong coefficient", n, rng)
    pick, second = rng.integers(0, C.OUTPUTS, copies), 3 * n + 80
    element = rng.integers(0, circuit.state + len(circuit.clock_gates), copies)
    gate = element >= circuit.state
    upsets = (rng.integers(0, second, copies), gate.astype(np.int64), element - gate * circuit.state, np.arange(copies))
    a, seen_a = simulate(circuit, n, refs, y, x, pick, upsets, second, 2 * second + C.EXTRA)
    b, seen_b, _ = run_on(circuit, n, refs, [(y, x, pick)] * 2, None, upsets, [0, second], 2 * second + C.EXTRA)
    return bool((seen_a == seen_b).all() and all((a[j][k] == b[j][k]).all() for j in range(2) for k in FIELDS))


def one_case(args):
    name, k, before, words, kept_outputs = args
    C.WORDS, C.OUTPUTS = words, kept_outputs
    path, _, n, refs = C.CIRCUITS[name]
    circuit, copies, kind = Circuit(path), 64 * C.WORDS, C.KINDS[k]
    rng = np.random.default_rng([SEED, n, refs, k, list(BEFORE).index(before)])
    earlier = BEFORE[before][refs] if isinstance(BEFORE[before], dict) else BEFORE[before]
    _, xa, ya = outputs(earlier, n, rng)
    e, x, y = outputs(kind, n, rng)
    none, xc, yc = outputs("no error", n, rng)
    m = C.OUTPUTS
    every = np.resize(np.arange(m), 64 * max(1, m // 64 + 1))
    # the transform before: undisturbed, its registers and inputs kept from the cycle in which the next one begins
    free, _, _ = run_on(circuit, n, refs, [(ya, xa, every)], None, NOTHING, [0], n + 2000)
    assert (free[0]["verdict"] == {"right": CLEAN, "repaired": CORRECTED, "rejected": REJECTED}[before]).all()
    gap = int(free[0]["cycle"].max()) + C.WAIT
    _, _, kept = run_on(circuit, n, refs, [(ya, xa, every)], None, NOTHING, [0], gap + 1, keep=gap)
    kept = np.unpackbits(kept.view(np.uint8), axis=1, bitorder="little")[:, :m]        # one column for each output
    begin = lambda pick: np.ascontiguousarray(np.packbits(kept[:, pick], axis=1, bitorder="little")).view(np.uint64)  # noqa: E731
    free, _, _ = run_on(circuit, n, refs, [(y, x, every)], begin(every), NOTHING, [0], n + 2000)
    second = int(free[0]["cycle"].max()) + C.WAIT
    cycles = second + n + 40 + C.EXTRA
    free, seen, _ = run_on(circuit, n, refs, [(y, x, every), (yc, xc, every)], begin(every), NOTHING, [0, second], cycles)
    want = {"no error": CLEAN, "eight wrong coefficients, values in A": REJECTED}.get(kind, CORRECTED if refs == 4 or k == 1 else REJECTED)
    assert (seen == 2).all() and (free[0]["verdict"] == want).all() and (free[1]["verdict"] == CLEAN).all()
    ref = [{q: v[:m] for q, v in f.items()} for f in free]
    plan = np.array([(t, a, i) for a, size in ((0, circuit.state), (1, len(circuit.clock_gates))) for i in range(size) for t in range(second)], dtype=np.int64)
    count = [np.zeros(len(OUTCOMES), dtype=np.int64) for _ in range(2)]
    names = [f[3] for f in circuit.flops] + [g[2] for g in circuit.clock_gates]
    harm, lost, both = np.zeros((2, len(names)), dtype=np.int64), np.zeros(len(names), dtype=np.int64), 0
    for s in range(0, len(plan), copies):
        part = plan[s:s + copies]
        pa, pb, pc = (rng.integers(0, m, copies) for _ in range(3))
        found, seen, _ = run_on(circuit, n, refs, [(y, x, pb), (yc, xc, pc)], begin(pa), (part[:, 0], part[:, 1], part[:, 2], np.arange(len(part))), [0, second], cycles)
        use = slice(0, len(part))
        assert (seen[len(part):] == 2).all()
        element = part[:, 2] + np.where(part[:, 1] == 1, circuit.state, 0)
        bad = []
        for j, (pick, errors) in enumerate(((pb, e), (pc, none))):
            o = outcome({q: v[use] for q, v in found[j].items()}, {q: v[pick[use]] for q, v in ref[j].items()}, errors, pick[use])
            count[j] += np.bincount(o, minlength=len(OUTCOMES))
            bad.append((o >= 4) & (o <= 7))
            np.add.at(harm[j], element[bad[j]], 1)
        both += int((bad[0] | bad[1]).sum())
        np.add.at(lost, element[(seen[use] == 0)], 1)
    hit, after = count
    row = {"circuit": name, "before": before, "output": kind, "cycles": second, "upsets": int(hit.sum()), **{o: int(v) for o, v in zip(OUTCOMES, hit)},
           "harmful": int(hit[4:8].sum()), "next_right_output_changed": int(after[5]), "harmful_in_either": both, "share": f"{both / hit.sum():.5f}",
           "next_right_output_rejected": int(after[2]), "next_no_verdict": int(after[8]), "no_verdict_any_more": int(lost.sum())}
    groups = {}
    for i, net in enumerate(names):
        groups.setdefault(re.sub(r"\[\d+\]", "", net), []).append(i)
    registers = [{"circuit": name, "before": before, "output": kind, "register": g, "bits": len(i), "harmful": int(harm[0, i].sum()),
                  "next_right_output_changed": int(harm[1, i].sum()), "no_verdict_any_more": int(lost[i].sum())}
                 for g, i in groups.items() if harm[:, i].sum() + lost[i].sum()]
    single = [{"circuit": name, "before": before, "output": kind, "stored_bit": names[i], "harmful": int(harm[0, i]), "next_right_output_changed": int(harm[1, i]),
               "no_verdict_any_more": int(lost[i])} for i in np.nonzero(harm.sum(0) + lost)[0]]
    return row, registers, single


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    circuits = list(C.CIRCUITS)
    if a.smoke:
        C.WORDS, C.OUTPUTS, circuits = 256, 4, circuits[2:3]
    run_dir = Path(a.run).resolve()
    log = runs.get_logger("E26.4", run_dir.name + "_neighbours")
    log.info(f"E26.4 second part, run {run_dir.name}: what comes before and after the transform that is hit")
    part = run_dir / "partial"
    part.mkdir(exist_ok=True)
    cases = [(c, k, b, C.WORDS, C.OUTPUTS) for c in circuits[::-1] for b in BEFORE for k in range(len(C.KINDS))]
    file = lambda c: part / ("neighbours_" + re.sub(r"\W+", "_", f"{c[0]} {c[2]} {c[1]}") + ".json")  # noqa: E731
    todo = [c for c in cases if a.smoke or not file(c).exists()]
    out = {}
    with ProcessPoolExecutor(WORKERS) as pool:
        equal = dict(zip(circuits, pool.map(same_as_first_part, circuits)))
        log.info(f"R0, the same verdicts as the simulation of the first part on {64 * C.WORDS} upsets of each circuit: {equal}")
        for c, got in zip(todo, pool.map(one_case, todo)):
            out[c] = got
            if not a.smoke:
                file(c).write_text(json.dumps(got))
            r = got[0]
            log.info(f"{c[0]}, {c[2]} before, {r['output']}: {r['upsets']} upsets, harmful {r['harmful']}, next right output changed {r['next_right_output_changed']}, "
                     f"passed as clean {r['wrong output passed as clean']}, no verdict any more {r['no_verdict_any_more']}")
    if a.smoke:
        return
    got = [json.loads(file(c).read_text()) for c in cases]
    order = {c: i for i, c in enumerate(C.CIRCUITS)}
    for i, table in enumerate(("neighbours", "neighbours_registers", "neighbours_bits")):
        rows = [g[0] for g in got] if i == 0 else [r for g in got for r in g[i]]
        report.table(run_dir, table, sorted(rows, key=lambda r: order[r["circuit"]]), log)
    files = [HERE / f for f in ("E26_4_config.py", "E26_4_upsets.py", "E26_4_neighbours.py")] + [HERE.parent / "E26.3" / "E26_3_layout.py"]
    files += sorted((ROOT / "src" / "pcm_ntt").glob("*.py")) + [ROOT / p for p, *_ in C.CIRCUITS.values()]
    config = {"SEED": SEED, "BEFORE": BEFORE, **{k: getattr(C, k) for k in ("OUTPUTS", "WORDS", "WAIT", "EXTRA", "KINDS", "CIRCUITS")}}
    (run_dir / "config_neighbours.json").write_text(json.dumps(
        {"config": config, "files": {runs.rel(f): runs.sha256(f) for f in files}, "gates": {"R0_same_verdicts_as_the_first_part": equal}}, indent=2) + "\n",
        encoding="utf-8")
    log.info("done")


if __name__ == "__main__":
    main()
