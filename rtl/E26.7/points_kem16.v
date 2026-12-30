// ---------------------------------------------------------------------------
// points_kem16.v -- a stage of 16 points of ML-KEM, read before the other sources:
// g_i = g0 w^i, g0 = 1062, w = 2642, a primitive 16th root of unity mod 3329
// ---------------------------------------------------------------------------
`define Q_MODULUS 3329
`define Q_WIDTH   12
`define N_POINTS  16
`define N_WIDTH   4
`define G0_CONST  1062      // g0
`define W1_CONST  2481      // w^(-1)
`define W2_CONST  40        // w^(-2)
`define W3_CONST  2699      // w^(-3)
`define I0_CONST  3313      // -N g0^r mod Q
`define I1_CONST  2982
`define I2_CONST  1005
`define I3_CONST  2030
`define TAB_INV "rtl/E26.7/tab_inv_kem16.hex"
`define TAB_TW_SMALL "rtl/E26.7/tab_tw_kem16.hex"
