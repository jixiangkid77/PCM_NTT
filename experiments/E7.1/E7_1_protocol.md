# E7.1 protocol: convergence of the miss probability and wrong repairs

Plan: `experiments/E7.1/E7_1_config.py`; code: `experiments/E7.1/E7_1_convergence.py`; independent check: `experiments/E7.1/independent/e7_1_check.py`.

## Why
- E7 gives P(K) for one geometry and shows that it returns to 1/q. How many events that takes depends on the alphabet, so on the storage geometry and the modulus, and needs a stated tolerance.
- Three wrong coefficients can look like one. The rate N/q^2 assumes uniform syndromes; errors from the alphabet at three coordinates are not uniform.

## Part A: convergence
- Uniform mass on the alphabet, phi(u) its characteristic sum, q P(K) = 1 + sum over u != 0 of phi(u)^K; the largest |phi| is taken over u != 0.
- **Masses** (2-bit cells, 1-bit digits, q = 7681): the uniform mass and the measured mass of E6.4 (pooled over its times; 89 % of its events come from 160 and 250 t0; the mass is not symmetric, so phi is complex), each with K Poisson and with K negative binomial of variance twice the mean (E6.4 gives 1.5 to 2.25 from 100 t0 on).
- **K within t**: the smallest K such that |q P(k) - 1| <= t for every k >= K (up to 400), for t = 10 % and 1 %. **Bound**: |q P(K) - 1| <= (q - 1) m^K with m the largest |phi(u)|, so K >= ln((q - 1)/t) / ln(1/m) suffices. **Mean K within t**: the smallest mean of a Poisson (or negative binomial) K from which the miss probability for K >= 1 stays within t of 1/q.
- Sixteen geometries (cells of 1 to 4 bits, digits of 1, 2, 4 and 8 bits) at q = 7681, and q = 3329, 7681, 12289 and 8380417 with 2-bit cells and 1-bit digits. Beyond the bound no K can leave the tolerance, and every bound is at most K_MAX = 400.

## Part B: wrong repairs
- Part B is for the cyclic transform, N = 256, q = 7681, 2-bit cells and 1-bit digits (E0.1 gives the exact limits of the other transforms). The values of the errors of one output are drawn independently.
- A wrong repair takes errors at three or more coordinates for one error v at k: s1/s0 is the locator of k and s0 s2 = s1^2. For three errors a, b, c at i, j, l (k is then outside them) this means that (a, b, c, -v) at (i, j, l, k) has three zero syndromes; the solution is unique up to a factor, so all cases are enumerated: all triples of coordinates, all values of the alphabet, with uniform mass and with the mass of E6.4.
- **Value test**: a repair is accepted only if v lies in the alphabet A (all 50 values, also those the measured mass never gives). Counted beside the plain rule.
- Simulated shares are given with their exact 95 % intervals (Clopper-Pearson), in units of N (q - 1)/q^3, the share for uniform syndromes, and with the value test in units of N |A| / q^3.
- 4, 6 and 10 wrong coefficients: at least 2 x 10^8 simulated outputs each (chunks of 4 x 10^6, outputs with a repeated coordinate dropped), coordinates uniform, values uniform on A; standard error sqrt(count)/outputs.

## Predictions
- With the uniform mass, K within 1 % is 17 for 2-bit cells and 1-bit digits and grows with the largest |phi|; for 4-bit cells and digits of 4 bits or more it is several times larger, so no single K holds for all geometries.
- The larger the modulus, the more events are needed: 1/q falls faster than the alphabet grows, |A| = 4 log2 q - 2 for an odd number of bits and 4 log2 q - 4 for an even one, with log2 q rounded up.
- Wrong repairs approach N/q^2 = 4.34e-6 with growing weight; with the value test N |A| / q^3 = 2.8e-8.

## Gates
- G1: no K found exceeds its bound, for every geometry, modulus and tolerance.
- G2: with uniform mass the exact share of three wrong coefficients taken as one error, times the 3.4544e11 triples and rounded, equals the count of E0.1 (`limits.csv`, 1 604 608), and with the value test four times its silent quadruples (159 744 = 4 x 39 936: each silent quadruple gives four triples taken as one error with a value in A).
- G3, a sanity check: no simulated output with 4, 6 or 10 wrong coefficients is silent (expected 0.007 at 4 from 3.66e-11 of E0.1); the upper limit of the silent share, one-sided 95 % (1 - 0.05^(1/n)), is reported.

## Known before the run
- A first run of this plan tested the repair value against the 46 values of the measured mass instead of A. After it were added the masses table (and DISPERSIONS), the intervals in units of N (q - 1)/q^3 instead of N/q^2, the comparison of G2 with the integer counts of `limits.csv`, and G3 became a sanity check. The other numbers are the same.

## Checks
- R3: the independent check computes P(K) by convolution, the exact share by a different enumeration, and repeats a part of the simulation. R4: every number in the Record traces to a table or the log.

## Record
- Formal run `20261225_0205` (02:05 to 02:11 JST): tables in `results/E7.1/20261225_0205/`, log `logs/E7.1/E7.1_20261225_0205.log`; measured mass from E6.4 run `20261224_2200`, counts from E0.1 run `20261225_0100`. G1 to G3 PASS. R3 PASS on every item (`independent_check.txt`).
- **Part A, geometries** (`geometries.csv`), uniform mass: K within 1 % is 17 for 2-bit cells and 1-bit digits (within 10 %: 12; mean of a Poisson K within 1 %: 21.0), 17 to 23 for 13 of the 16 geometries, 32 for 3-bit cells and 8-bit digits, 75 and 117 for 4-bit cells with 4- and 8-bit digits, 4.4 and 6.9 times 17: no single K holds for all geometries. K follows the largest |phi| with exceptions: at 1 %, 2-bit cells with 8-bit digits need 21 at 0.697 and 3-bit cells with 2-bit digits 19 at 0.738; at 10 % there are two such inversions.
- **G1**: every K found is at most its bound, which is 1.8 to 3.5 times larger.
- **Moduli** (`moduli.csv`), 2-bit cells and 1-bit digits: K within 1 % is 13 for ML-KEM (q = 3329), 17 for 7681, 22 for Falcon (12289) and 36 for ML-DSA (8380417); the alphabet has 44, 50, 52 and 90 values, 4 log2 q - 4 or 4 log2 q - 2 as predicted, and q/|A| grows from 75.7 to 93 116.
- **Masses** (`masses.csv`): the measured mass gives no weight to 4 of the 50 values (+-2^23 and +-2^24 mod q); its largest |phi| is 0.733 against 0.667, and K within 10 % and 1 % is 16 and 22 instead of 12 and 17. The mean of K within 1 % is 21.0 (uniform) and 26.0 (measured) for a Poisson K, and 25.1 and 29.8 when the variance of K is twice its mean.
- **G2** (`three_wrong.csv`): three wrong coefficients with values of A are taken as one error in 4.6451e-6 of the patterns with uniform mass, 1.071 N/q^2, the count of E0.1, and in 4.5654e-6 (1.052 N/q^2) with the measured mass. The value test leaves 4.6244e-7 and 3.7393e-7: it removes 90.0 % and 91.8 % of them, still 16.4 times N |A| / q^3 = 2.8246e-8 for the uniform mass.
- **Simulated** (`many_wrong.csv`): of 203 162 456, 203 620 925 and 200 874 636 outputs with 4, 6 and 10 wrong coefficients, 859, 865 and 865 are repaired wrongly, 0.975 (0.910 to 1.042), 0.979 (0.915 to 1.047) and 0.993 (0.927 to 1.061) times N (q - 1)/q^3 = 4.3386e-6, the share for uniform syndromes: at four, six and ten wrong coefficients the share is that of uniform syndromes within its 95 % interval (-9 % to +6 %), while three give 1.071 times. The value test leaves 36, 8 and 7, 6.27 (4.39 to 8.69), 1.39 (0.60 to 2.74) and 1.23 (0.50 to 2.54) times N |A| / q^3: at every weight examined (3, 4, 6 and 10) it removes 90 % or more of the wrong repairs, but at three and four it leaves 16.4 and 6.27 times N |A| / q^3.
- **G3**: no output is silent; the upper limit of the silent share (95 %, one-sided) is 1.5e-8 at each weight.
