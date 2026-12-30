// ---------------------------------------------------------------------------
// points8.v -- sizes of a check of 8 points, read before the sources of E26 and
// E26.2: w = omega^32 = 1213 mod 7681, a primitive 8th root of unity
// ---------------------------------------------------------------------------
`define Q_MODULUS 7681
`define Q_WIDTH   13
`define N_POINTS  8
`define N_WIDTH   3
`define W1_CONST  1925        // w^(-1)
`define W2_CONST  3383        // w^(-2)
`define W3_CONST  6468        // w^(-3)
`define TAB_INV   "rtl/E26.6/tab_inv8.hex"
`define TAB_TW_SMALL "rtl/E26.6/tab_tw8.hex"
