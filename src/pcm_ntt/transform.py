"""Exact number theoretic transform in integer arithmetic."""
import numpy as np


def bit_len(n):
    return int(n).bit_length()


def prime_factors(m):
    fs, d = set(), 2
    while d * d <= m:
        while m % d == 0:
            fs.add(d)
            m //= d
        d += 1
    if m > 1:
        fs.add(m)
    return fs


def find_nth_root_of_unity(N, q):
    """Primitive N-th root of unity mod q from the smallest base that gives one."""
    assert (q - 1) % N == 0, f"N={N} does not divide q-1={q-1}"
    facs = prime_factors(N)
    for g in range(2, q):
        w = pow(g, (q - 1) // N, q)
        if w == 1:
            continue
        if all(pow(w, N // p, q) != 1 for p in facs):
            return w
    raise RuntimeError("no primitive N-th root of unity found")


def ntt_matrix(N, q, omega):
    """W[j, i] = omega^(i*j) mod q."""
    i = np.arange(N).reshape(1, -1)
    j = np.arange(N).reshape(-1, 1)
    exps = (i * j) % N
    table = np.array([pow(int(omega), int(e), q) for e in range(N)], dtype=np.int64)
    return table[exps]


def ntt_reference(x, W, q):
    """y = (W @ x) mod q in int64; no overflow for the sizes used here."""
    return (W @ x) % q


def stage_matrix(r, q, omega, N):
    """The r-point transform matrix of one stage of an N-point transform."""
    wr = pow(omega, N // r, q)
    return np.array([[pow(wr, (a * b) % r, q) for b in range(r)] for a in range(r)],
                    dtype=np.int64)
