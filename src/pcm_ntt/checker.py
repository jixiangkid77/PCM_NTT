"""Collapsing references and the decision taken from their syndromes.

Reference r weighs output j with omega^(-r j), so that the reference side is
N x_r and an output error e gives the syndrome s_r = sum_j omega^(-r j) e_j.
"""
import numpy as np

CLEAN, CORRECTED, REJECTED = 0, 1, 2
VERDICT = ("clean", "corrected", "rejected")

# "s0": clean when s_0 = 0.  "all": clean when every syndrome is 0, and a zero
# s_0 beside a nonzero syndrome is an error that cannot be located.
RULES = ("s0", "all")


class Checker:
    def __init__(self, N, q, omega, references=3):
        self.N, self.q, self.omega, self.R = N, q, omega, references
        self.C = np.array([[pow(omega, (-r * j) % N, q) for j in range(N)]
                           for r in range(references)], dtype=np.int64)
        self.root = self.C[1]
        self.where = np.full(q, -1, dtype=np.int64)
        self.where[self.root] = np.arange(N)
        self.inv = np.zeros(q, dtype=np.int64)
        self.inv[1:] = [pow(v, q - 2, q) for v in range(1, q)]

    def syndromes(self, e):
        """e: N by B errors. Returns the syndromes, references by B."""
        return (self.C @ e) % self.q

    def decide(self, s, rule="all"):
        """Verdict, coordinate and value for syndromes s (3 by B)."""
        s0, s1, s2 = (np.asarray(v, dtype=np.int64) for v in s[:3])
        t = s1 * self.inv[s0] % self.q
        i = self.where[t]
        ok = (s0 != 0) & (i >= 0) & ((s0 * t % self.q) * t % self.q == s2)
        verdict = np.where(ok, CORRECTED, REJECTED)
        clean = (s0 == 0) if rule == "s0" else (s0 == 0) & (s1 == 0) & (s2 == 0)
        verdict = np.where(clean, CLEAN, verdict)
        return verdict, np.where(ok, i, -1), np.where(ok, s0, 0)

    def decide_one(self, s0, s1, s2, rule="all"):
        """The same decision written as the steps the circuit takes."""
        q, N, w = self.q, self.N, self.omega
        if rule == "s0":
            if s0 == 0:
                return CLEAN, -1, 0
        else:
            if s0 == 0 and s1 == 0 and s2 == 0:
                return CLEAN, -1, 0
            if s0 == 0:
                return REJECTED, -1, 0
        t = s1 * pow(int(s0), q - 2, q) % q
        for i in range(N):
            if pow(w, (-i) % N, q) == t:
                if s0 * pow(w, (-2 * i) % N, q) % q == s2:
                    return CORRECTED, i, int(s0)
                return REJECTED, -1, 0
        return REJECTED, -1, 0


# What a verdict means once the true error is known.
PASS_OK, REPAIRED, FLAGGED, SILENT, WRONG_REPAIR, FALSE_ALARM = range(6)
OUTCOME = ("correct_output", "repaired", "rejected", "silent", "wrong_repair", "false_alarm")


def judge(e, verdict, i, v, q):
    """Outcome of each verdict against the true error e (N by B)."""
    w = np.count_nonzero(e, axis=0)
    B = e.shape[1]
    out = np.empty(B, dtype=np.int64)
    out[(w == 0) & (verdict == CLEAN)] = PASS_OK
    out[(w == 0) & (verdict != CLEAN)] = FALSE_ALARM
    out[(w > 0) & (verdict == CLEAN)] = SILENT
    out[(w > 0) & (verdict == REJECTED)] = FLAGGED
    c = np.nonzero((w > 0) & (verdict == CORRECTED))[0]
    good = (w[c] == 1) & (e[i[c], c] == v[c])
    out[c] = np.where(good, REPAIRED, WRONG_REPAIR)
    return out
