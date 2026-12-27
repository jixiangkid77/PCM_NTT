"""The circuits of E27.2: the four-reference checks of E26 (256 points) and E26.2 (16 points) and the same with
rule 7, on the vectors of those experiments and on the syndromes that the rule is about, with the flow of E26.1."""
import csv
import difflib
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ("E26", "E26.1", "E26.2", "E28", "E29", "E25")]
import E27_2_config as C  # noqa: E402
import E26_1_cell_delays as F  # noqa: E402
import E26_2_staged_check as G  # noqa: E402
import E26_hardware as H  # noqa: E402
from pcm_ntt import report, runs  # noqa: E402
from pcm_ntt.checker import CORRECTED, REJECTED  # noqa: E402
from pcm_ntt.half_turn import without_half_turn  # noqa: E402
from pcm_ntt.transform import ntt_matrix  # noqa: E402

ROOT, HC, Q = runs.ROOT, F.HC, C.Q
F.SYN = G.SYN = "synth/E27.2"                                           # the scripts and reports of the flow go here
F.BUILD = G.BUILD = "build/E27.2"
RTL, OLD_RTL, TB = "rtl/E27.2/checker_stream4.v", "rtl/E26/checker_stream4.v", "tb/E26.1/tb_stream4_edge.v"
OLD, NEW = "checker4", "checker4 without half-turn pairs"
CELLS = {256: [], 16: [G.SMALL]}                                        # the sizes of 16 points come first
NETLIST = {256: "synth/E26/out/checker4_gated.v", 16: "synth/E26.2/out/checker4_16_points.v"}
# design: top, sources, netlist of the experiment that built it (None: built here), testbench, its top
DESIGNS = {f"{name}, {C.OUT_NAME[n]}": ("checker4_top", CELLS[n] + H.BASE + [rtl, H.UNITS[1]], net[n], CELLS[n] + [TB],
                                        "tb_stream4_edge")
           for n in (256, 16) for name, rtl, net in ((OLD, OLD_RTL, NETLIST), (NEW, RTL, {256: None, 16: None}))}
G.DESIGNS.update(DESIGNS)
HALF_TURN = "equal values half a turn apart"
CHANGED = {"-                if (t0 == 0 && t1 == 0 && t2 == 0 && t3 == 0) begin",
           "-                    clean <= 1'b1; valid <= 1'b1; st <= IDLE;",
           "+                if (t1 == 0 && t3 == 0) begin",
           "+                    clean <= (t0 == 0 && t2 == 0); reject <= !(t0 == 0 && t2 == 0);",
           "+                    valid <= 1'b1; st <= IDLE;"}


class Large(H.Rules):
    """The decisions of E26, with rule 5 or with rule 7."""
    seven = False

    def decide(self, S, refs):
        found = super().decide(S, refs)
        return without_half_turn(S, *found) if self.seven and refs == 4 else found

    def matrix(self):
        return ntt_matrix(C.N, Q, C.OMEGA)


class Small(G.Rules):
    """The decisions of E26.2 for 16 points, with rule 5 or with rule 7."""
    seven = False

    def decide(self, e, design):
        found = super().decide(e, design)
        return without_half_turn(self.dec.syndromes(e, 4), *found) if self.seven and design.startswith(OLD) else found

    def matrix(self):
        return self.F


def rules_of(n, seven):
    rules = {256: Large, 16: Small}[n]()
    rules.seven = seven
    return rules


def decision(rules, S):
    """Rule 5 or rule 7 on four syndromes."""
    found = rules.dec.decide(S, "peterson", None, rules.inA)
    return without_half_turn(S, *found) if rules.seven else found


def only_the_rule_changed():
    """The new source against that of E26: what differs outside the comments is the state CHECK."""
    old, new = ((ROOT / f).read_text().splitlines() for f in (OLD_RTL, RTL))
    diff = [d for d in difflib.unified_diff(old, new, lineterm="", n=0) if d[0] in "+-" and d[:3] not in ("+++", "---")]
    return {d for d in diff if not d[1:].lstrip().startswith("//")} == CHANGED


# ------------------------------------------------------------------ vectors
def vectors(n, rules, lines, log):
    """Syndromes (4 by B) for the decision and the name of the set of each: those of E26 or E26.2, and those with
    s1 = s3 = 0; lines: errors of failed input lines that rule 5 repairs (one row each)."""
    dec, A = rules.dec, np.nonzero(rules.inA)[0]
    if n == 256:
        S, name = H.decision_vectors(H.transforms(rules, log)[0], rules, 4)
        S, name = [S], list(name)
    else:
        e, name = G.decision_errors(rules, log)
        S, name = [dec.syndromes(e, 4)], list(name)
    rng = np.random.default_rng([C.EVEN_SEED, n])

    def add(label, s):
        S.append(np.asarray(s, dtype=np.int64) % Q)
        name.extend([label] * s.shape[1])

    def pair(i, a, b):
        """Values a at i and b at i + n/2."""
        z = dec.C[:4]
        return z[:, i] * a + z[:, i + n // 2] * b
    i, a = (v.ravel() for v in np.meshgrid(np.arange(n // 2), A, indexing="ij"))
    if C.SMOKE:
        i, a = i[::37], a[::37]
    add(f"{HALF_TURN}, every place and value of A", pair(i, a, a))
    others = np.nonzero(~rules.inA)[0][1:]                               # neither 0 nor in A
    k = C.EVEN_ANY
    v = rng.choice(others, k)
    add(f"{HALF_TURN}, not in A", pair(rng.integers(0, n // 2, k), v, v))
    a, b = rng.choice(A, (2, k))
    b = np.where(a == b, Q - b, b)
    add("two different values of A half a turn apart", pair(rng.integers(0, n // 2, k), a, b))
    s = np.zeros((4, k), dtype=np.int64)
    s[[0, 2]] = rng.integers(0, Q, (2, k))
    s[0, :k // 4], s[2, k // 4:k // 2] = 0, 0
    s[0, k // 4:k // 2] += s[0, k // 4:k // 2] == 0
    s[2, :k // 4] += s[2, :k // 4] == 0
    add("s1 = s3 = 0, s0 or s2 not", s)
    add("a failed input line that rule 5 repairs", dec.syndromes(np.array(lines, dtype=np.int64).T, 4))
    return np.concatenate(S, axis=1), np.array(name)


def outputs_with(rules, S, rng):
    """Complete outputs with the syndromes S: the right product plus an error on the first four outputs."""
    e = np.zeros((rules.dec.N, S.shape[1]), dtype=np.int64)
    e[:4] = H.solve_mod(rules.dec.C[:4, :4], S, Q)
    assert (rules.dec.syndromes(e, 4) == S).all()
    x = rng.integers(0, Q, e.shape)
    return (rules.matrix() @ x + e) % Q, x


def some_of(name, per):
    return np.concatenate([np.nonzero(name == s)[0][H.spread(0, int((name == s).sum()), per)] for s in dict.fromkeys(name)])


def rows_of(design, simulation, name, got, want):
    bad, rows = H.mismatches(got, want), []
    for s in dict.fromkeys(name):
        m = name == s
        rows.append({"design": design, "simulation": simulation, "vectors": s, "count": int(m.sum()),
                     "clean": int((got[0][m] == 0).sum()), "corrected": int((got[0][m] == CORRECTED).sum()),
                     "two_corrected": int((m & (got[0] == CORRECTED) & (got[1][1] >= 0)).sum()),
                     "rejected": int((got[0][m] == REJECTED).sum()), "mismatches": int(bad[m].sum()),
                     "cycles_min": int(got[3][m].min()), "cycles_max": int(got[3][m].max())})
    return rows


def decisions(run_dir, design, n, netlist, rules, S, name, log):
    """The decision unit on every vector; for the new circuit also complete outputs through the RTL and through the
    netlist with every gate at once and with the delays of its cells."""
    key, d = G.key_of(design), run_dir / "rtl"
    H.write_hex(d / f"decide_{key}.hex", (int(v) for v in sum(S[r].astype(object) << (13 * (3 - r)) for r in range(4))), 13)
    vvp = H.compile_sim(f"decide_{key}", "tb_decide4", DESIGNS[design][1] + ["tb/E26/tb_decide4.v"], [f"-DCASES={S.shape[1]}"])
    text = F.sh(["vvp", "-n", vvp, f"+VEC={runs.rel(d)}/decide_{key}.hex"], runs.rel(d / f"decide_{key}.txt"))
    rows = rows_of(design, "decision unit, RTL", name, H.parse(text, "V", 4, False), decision(rules, S))
    if rules.seven:
        y, x = outputs_with(rules, S, np.random.default_rng([C.EVEN_SEED, n, 1]))
        for mode, per in (("rtl", C.STREAM_PER_SET), ("zero delay", C.NET_PER_SET), ("cell delays", C.NET_PER_SET)):
            keep = some_of(name, per)
            args = G.outputs(run_dir, f"stream_{n}_{per}", y[:, keep], x[:, keep], 4)
            text, _, _ = G.simulate(run_dir, design, netlist, "decisions", args + ["+P=1", "+GAP=0"], [f"-DCASES={len(keep)}"],
                                    mode, False)
            rows += rows_of(design, f"complete outputs, {mode if mode != 'rtl' else 'RTL'}", name[keep],
                            H.parse(text, "C", 4, True), decision(rules, S[:, keep]))
    log.info(f"decisions {design}: {sum(r['count'] for r in rows)} verdicts, mismatches {sum(r['mismatches'] for r in rows)}")
    return rows


# ------------------------------------------------------------------ energy
def windows(run_dir, n, rules):
    """The windows of E26.1 or E26.2, and one of pairs of equal values half a turn apart: label, cycles between two
    outputs, outputs, arguments, defines, verdicts."""
    if n == 256:
        rows = []
        kinds = H.power_vectors(run_dir, rules)[0]
        for label, _, _, args, defs, periods, count, want in F.windows("checker4", kinds, None, None, None):
            if want is not None:
                rows.append((label, periods[1] or 1 + n, count, args, defs, want))
        T, period = HC.POWER_TRANSFORMS + 2, F.C.PERIOD
    else:
        T, period, rows = G.C.CHECKED + 2, G.C.LONG_PERIOD, []
        for w, kind, k in zip(G.checker_windows(run_dir, "checker4, 16 points", rules), G.KINDS, range(len(G.KINDS))):
            e = G.errors_of(kind, T, rules, np.random.default_rng([G.C.KIND_SEED, k]), spread=True)
            rows.append((kind, w["period"], w["count"], w["args"], w["defs"], rules.decide(e, "checker4, 16 points")[0]))
    rng = np.random.default_rng([C.WINDOW_SEED, n])
    e, at = np.zeros((n, T), dtype=np.int64), np.arange(T)
    i, a = rng.integers(0, n // 2, T), rng.choice(np.nonzero(rules.inA)[0], T)
    e[i, at] = e[i + n // 2, at] = a
    x = rng.integers(0, Q, e.shape)
    args = G.outputs(run_dir, f"window_half_turn_{n}", (rules.matrix() @ x + e) % Q, x, 4)
    rows.append((f"{HALF_TURN}, slow" if n == 256 else HALF_TURN, period, T - 2,
                 args + ["+P=1", f"+GAP={period - 1 - n}", "+WINDOW"], [f"-DCASES={T}"],
                 decision(rules, rules.dec.syndromes(e, 4))[0]))
    return rows


def energies(run_dir, design, n, netlist, rules, clock_mw, done, path, log):
    for k, (label, period, count, args, defs, want) in enumerate(windows(run_dir, n, rules)):
        if k < len(done["windows"]):
            continue
        both = []
        for mode in G.C.EDGE_DELAY_NS:
            text, cycles, pw = G.simulate(run_dir, design, netlist, str(k), args, defs, mode)
            got = H.parse(text, "C", 4, True)[0]
            # the verdict of the last output of the window may come on its closing edge
            wrong = int(len(got) < count - 1) + int((got != np.asarray(want)[:len(got)]).sum())
            r = H.energy_row(design, mode, label, count, cycles, pw, clock_mw)
            both.append({"design": design, "simulation": mode, "window": label, "period_cycles": period, "count": count,
                         "cycles": cycles, **{key: r[key] for key in ("power_mW", "sequential_mW", "combinational_mW", "clock_mW",
                                                                      "clock_pin_net_mW", "energy_nJ")},
                         "energy_each_nJ": round(r["energy_nJ"] / count, 5), "mismatches": wrong})
            log.info(f"energy {both[-1]}")
        done["windows"].append(both)
        G.keep(path, done)


def read_csv(path):
    with open(ROOT / path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def with_reference(energy):
    """The energy of the circuit with rule 5 beside every energy, and R4: that of E26.1 and E26.2 again."""
    mine = {(r["design"], r["simulation"], r["window"]): r["energy_each_nJ"] for r in energy}
    theirs = {(f"{OLD}, {C.OUT_NAME[256]}", r["simulation"], r["window"]): (float(r["energy_per_transform_nJ"]), 4)
              for r in read_csv(f"{C.E26_1_RUN}/energy.csv") if r["design"] == "checker4" and r["inputs"] == "edge"
              and float(r["input_delay_ns"]) == G.C.EDGE_DELAY_NS[r["simulation"]] and r["energy_per_transform_nJ"]}
    theirs.update({(r["design"], r["simulation"], r["window"]): (float(r["energy_each_nJ"]), 5)
                   for r in read_csv(f"{C.E26_2_RUN}/energy.csv") if r["design"] == f"{OLD}, {C.OUT_NAME[16]}"})
    same = all(key in mine and abs(mine[key] - v) < 1.01 * 10 ** -digits for key, (v, digits) in theirs.items())
    for r in energy:
        old = mine[r["design"].replace(NEW, OLD), r["simulation"], r["window"]]
        r["circuit_with_rule_5_nJ"], r["over_rule_5"] = old, f"{r['energy_each_nJ'] / old:.4f}"
    return same


def protection(energy, stages):
    """The transform in two stages of 16 sub-transforms (E29, E26.2) with rule 5 and with rule 7: check, buffers and
    recomputation, as `system_rows` of E26.2 adds them up."""
    theirs = read_csv(f"{C.E26_2_RUN}/energy.csv")
    get = {(r["design"], r["window"], r["simulation"]): float(r["energy_each_nJ"]) for r in theirs}
    work = {(r["window"], r["simulation"]): r for r in theirs if r["design"] == "recomputation, 16 points"}
    mine = {(r["design"], r["window"], r["simulation"]): r["energy_each_nJ"] for r in energy}
    systems = {tuple(r[k] for k in ("device", "calibration", "time")): r for r in read_csv(f"{C.E26_2_RUN}/system.csv")
               if r["references"] == "4" and r["way"] == "repair by division"}
    verdicts = {tuple(r[k] for k in ("device", "calibration", "time", "scheme")): r for r in read_csv(f"{C.E29_RUN}/system.csv")
                if r["radix"] == "16"}
    three, four = "3 references, repair or recompute", "4 references, repair or recompute"
    rows, same, long = [], True, G.C.STAGE_PERIOD
    for s in (s for s in stages if s["radix"] == 16):
        case = (s["device"], s["calibration"], str(s["time"]))
        r, blocks = verdicts[case + (four,)], 32
        fixed, again = float(r["repaired_per_transform"]), float(r["recomputed_per_transform"])
        single = min(float(verdicts[case + (three,)]["repaired_per_transform"]), fixed)
        given_up = s["of_these_rejected_by_rule_7"] / s["transforms"]
        row = {"device": case[0], "calibration": case[1], "time": case[2], "pairs_repaired_by_rule_5": f"{fixed - single:.4g}",
               "given_up_by_rule_7": f"{given_up:.4g}"}
        for mode, tag in (("zero delay", ""), ("cell delays", "_cell_delays")):
            hold = [get["buffer, 16 words", f"{n} repair{'s' if n != 1 else ''}, {long} cycles", mode] for n in range(3)]
            busy, slow = work["one after the other", mode], work[f"one every {long} cycles", mode]
            length, each = int(busy["cycles"]) / int(busy["count"]), float(busy["energy_each_nJ"])
            wait = (float(slow["energy_each_nJ"]) - each) / (long - length)
            for rule, design, up in ((5, OLD, 0.0), (7, NEW, given_up)):
                e = [mine[f"{design}, {C.OUT_NAME[16]}", k, mode] for k in (*G.KINDS, HALF_TURN)]
                two = max(fixed - single, 0.0) - up
                check = blocks * e[0] + single * (e[1] - e[0]) + two * (e[3] - e[0]) + again * (e[5] - e[0]) + up * (e[6] - e[0])
                buffer = 2 * blocks * hold[0] + single * (hold[1] - hold[0]) + two * (hold[2] - hold[0])
                repeat = (again + up) * each + (blocks * long - (again + up) * length) * wait
                row[f"rule_{rule}_nJ{tag}"] = f"{check + buffer + repeat:.3f}"
            same &= abs(float(row[f"rule_5_nJ{tag}"]) - float(systems[case][f"protection_nJ{tag}"])) < 0.0011
        row["array_nJ"] = systems[case]["array_nJ"]
        rows.append(row)
    return rows, same


# ------------------------------------------------------------------
def run(run_dir, lines, stages, log):
    if C.SMOKE:
        for config in (HC, G.C):
            for key, v in config.SMOKE.items():
                setattr(config, key, v)
    for d in (F.BUILD, f"{F.SYN}/out"):
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    H.mapping_library()
    implementation, energy, decided, tested = [], [], [], {}
    area = {f"{OLD}, {C.OUT_NAME[256]}": next(r["area_um2"] for r in read_csv(f"{C.E26_RUN}/implementation.csv")
                                             if r["design"] == "checker4" and r["build"] == "gated"),
            f"{OLD}, {C.OUT_NAME[16]}": next(r["cell_area_um2"] for r in read_csv(f"{C.E26_2_RUN}/implementation.csv")
                                            if r["design"] == f"{OLD}, {C.OUT_NAME[16]}")}
    for design, (top, src, netlist, _, _) in DESIGNS.items():
        n, seven, key = 256 if "256" in design else 16, design.startswith(NEW), G.key_of(design)
        path, rules = run_dir / "partial" / f"circuit_{key}.json", rules_of(n, seven)
        done = G.kept(path)
        if done["implementation"] is None:
            if netlist is None:
                netlist, area[design] = F.synthesize(key, top, src)
            typ = F.timing(key, top, netlist, sdf=True)
            slow = F.timing(key, top, netlist, lib=F.SLOW_LIB, tag="_slow")
            done["clock_mW"] = typ["clock_pin_net_pF"] * 1e-12 * G.C.VDD ** 2 / (G.C.CLOCK_NS * 1e-9) * 1e3
            done["implementation"] = {
                "design": design, "netlist": netlist, "cell_area_um2": float(area[design]), "setup_slack_ns": typ["setup"],
                "hold_slack_ns": typ["hold"], "max_transition_violations": typ["slew"], "max_capacitance_violations": typ["cap"],
                "clock_pin_net_mW": round(done["clock_mW"], 6),
                "clock_needed_slow_corner_ns": round(G.C.CLOCK_NS - slow["setup"], 4)}
            log.info(f"implementation {done['implementation']}")
            G.keep(path, done)
        netlist = done["implementation"]["netlist"]
        if done["decisions"] is None:
            if n not in tested:
                tested[n] = vectors(n, rules_of(n, False), lines[str(n)], log)
            done["decisions"] = decisions(run_dir, design, n, netlist, rules, *tested[n], log)
            G.keep(path, done)
        energies(run_dir, design, n, netlist, rules, done["clock_mW"], done, path, log)
        implementation.append(done["implementation"])
        decided += done["decisions"]
        energy += [row for both in done["windows"] for row in both]
    same_energy = with_reference(energy)
    system, same_system = protection(energy, stages)
    for name, rows in (("implementation", implementation), ("decisions", decided), ("energy", energy), ("system", system)):
        report.table(run_dir, name, rows, log)
    gates = {"G4_the_circuits_decide_as_their_rules": all(r["mismatches"] == 0 for r in decided + energy),
             "G5_timing_met_at_the_typical_corner": all(
                 r["setup_slack_ns"] > 0 and r["hold_slack_ns"] >= 0 and r["max_transition_violations"] == 0
                 and r["max_capacitance_violations"] == 0 for r in implementation),
             "R4_the_circuits_of_E26_and_E26_2_with_their_energies": same_energy,
             "R5_the_protection_of_E26_2_with_rule_5": same_system, "R6_one_state_changed": only_the_rule_changed()}
    files = [HERE.parent / d / f for d, f in (
        ("E26", "E26_config.py"), ("E26", "E26_hardware.py"), ("E26.1", "E26_1_config.py"), ("E26.1", "E26_1_cell_delays.py"),
        ("E26.2", "E26_2_config.py"), ("E26.2", "E26_2_staged_check.py"))]
    sources = {f for _, src, _, tb, _ in DESIGNS.values() for f in src + tb} | {"tb/E26/tb_decide4.v", F.SDF_TOP, H.CONSTR}
    sources |= {r["netlist"] for r in implementation} | {
        f"{C.E26_RUN}/implementation.csv", f"{C.E26_1_RUN}/energy.csv", f"{C.E26_2_RUN}/implementation.csv",
        f"{C.E26_2_RUN}/energy.csv", f"{C.E26_2_RUN}/system.csv"}
    return gates, files + [ROOT / f for f in sorted(sources)]
