"""Rule 5 without the pairs of equal values half a turn apart.

Rule 5 repairs two errors whose values lie in A. Two equal values at outputs i and i + N/2 have
opposite locators, z_i = -z_j, so their syndromes s_1 and s_3 are 0, and no other pair has both at
0. The errors of an input line that is dead in one slice repeat after N/2 outputs and give the same
two zeros, so rule 5 can take them for such a pair. Rule 7 rejects every output with s_1 = s_3 = 0
and another syndrome that is not: it gives up these pairs and nothing else.
"""
import numpy as np

from .decoders import CORRECTED, REJECTED


def without_half_turn(S, verdict, where, value):
    """The decision of rule 5 on the syndromes S (four by B) turned into that of rule 7."""
    drop = (verdict == CORRECTED) & (S[1] == 0) & (S[3] == 0)
    return (np.where(drop, REJECTED, verdict), np.where(drop, -1, where), np.where(drop, 0, value))
