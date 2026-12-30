// ---------------------------------------------------------------------------
// points_dsa4.v -- a stage of 4 points of ML-DSA, read before the other sources:
// g_i = g0 w^i, g0 = 3765607, w = 4808194, a primitive 4th root of unity mod 8380417
// ---------------------------------------------------------------------------
`define Q_MODULUS 8380417
`define Q_WIDTH   23
`define N_POINTS  4
`define N_WIDTH   2
`define G0_CONST  3765607   // g0
`define W1_CONST  3572223   // w^(-1)
`define W2_CONST  8380416   // w^(-2)
`define W3_CONST  4808194   // w^(-3)
`define I0_CONST  8380413   // -N g0^r mod Q
`define I1_CONST  1698406
`define I2_CONST  5908475
`define I3_CONST  1714782
`define TAB_INV "rtl/E26.7/tab_inv_dsa4.hex"
`define TAB_TW_SMALL "rtl/E26.7/tab_tw_dsa4.hex"
