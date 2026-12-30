// ---------------------------------------------------------------------------
// points_dsa16.v -- a stage of 16 points of ML-DSA, read before the other sources:
// g_i = g0 w^i, g0 = 7778734, w = 5178923, a primitive 16th root of unity mod 8380417
// ---------------------------------------------------------------------------
`define Q_MODULUS 8380417
`define Q_WIDTH   23
`define N_POINTS  16
`define N_WIDTH   4
`define G0_CONST  7778734   // g0
`define W1_CONST  3201430   // w^(-1)
`define W2_CONST  4618904   // w^(-2)
`define W3_CONST  2883726   // w^(-3)
`define I0_CONST  8380401   // -N g0^r mod Q
`define I1_CONST  1246511
`define I2_CONST  941402
`define I3_CONST  6805464
`define TAB_INV "rtl/E26.7/tab_inv_dsa16.hex"
`define TAB_TW_SMALL "rtl/E26.7/tab_tw_dsa16.hex"
