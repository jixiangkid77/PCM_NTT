// ---------------------------------------------------------------------------
// points_kem4.v -- a stage of 4 points of ML-KEM, read before the other sources:
// g_i = g0 w^i, g0 = 2580, w = 1729, a primitive 4th root of unity mod 3329
// ---------------------------------------------------------------------------
`define Q_MODULUS 3329
`define Q_WIDTH   12
`define N_POINTS  4
`define N_WIDTH   2
`define G0_CONST  2580      // g0
`define W1_CONST  1600      // w^(-1)
`define W2_CONST  3328      // w^(-2)
`define W3_CONST  1729      // w^(-3)
`define I0_CONST  3325      // -N g0^r mod Q
`define I1_CONST  2996
`define I2_CONST  3071
`define I3_CONST  160
`define TAB_INV "rtl/E26.7/tab_inv_kem4.hex"
`define TAB_TW_SMALL "rtl/E26.7/tab_tw_kem4.hex"
