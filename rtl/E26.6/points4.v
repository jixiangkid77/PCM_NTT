// ---------------------------------------------------------------------------
// points4.v -- sizes of a check of 4 points, read before the sources of E26 and
// E26.2: w = omega^64 = 4298 mod 7681, a primitive 4th root of unity
// ---------------------------------------------------------------------------
`define Q_MODULUS 7681
`define Q_WIDTH   13
`define N_POINTS  4
`define N_WIDTH   2
`define W1_CONST  3383        // w^(-1)
`define W2_CONST  7680        // w^(-2)
`define W3_CONST  4298        // w^(-3)
`define TAB_INV   "rtl/E26.6/tab_inv4.hex"
`define TAB_TW_SMALL "rtl/E26.6/tab_tw4.hex"
