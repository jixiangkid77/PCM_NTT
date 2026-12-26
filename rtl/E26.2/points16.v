// ---------------------------------------------------------------------------
// points16.v -- sizes of a check of 16 points, read before the sources of E26:
// w = omega^16 = 7154 mod 7681, a primitive 16th root of unity
// ---------------------------------------------------------------------------
`define Q_MODULUS 7681
`define Q_WIDTH   13
`define N_POINTS  16
`define N_WIDTH   4
`define W1_CONST  7098        // w^(-1)
`define W2_CONST  1925        // w^(-2)
`define W3_CONST  6832        // w^(-3)
`define TAB_INV   "rtl/E26.2/tab_inv16.hex"
`define TAB_G     "rtl/E26.2/tab_g16.hex"
