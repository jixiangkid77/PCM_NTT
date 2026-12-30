// ---------------------------------------------------------------------------
// points_kem8.v -- a stage of 8 points of ML-KEM, read before the other sources:
// cyclic, w = 2580, a primitive 8th root of unity mod 3329
// ---------------------------------------------------------------------------
`define Q_MODULUS 3329
`define Q_WIDTH   12
`define N_POINTS  8
`define N_WIDTH   3
`define G0_CONST  1         // g0
`define W1_CONST  40        // w^(-1)
`define W2_CONST  1600      // w^(-2)
`define W3_CONST  749       // w^(-3)
`define I0_CONST  3321      // -N g0^r mod Q
`define I1_CONST  3321
`define I2_CONST  3321
`define I3_CONST  3321
`define TAB_INV "rtl/E26.7/tab_inv_kem8.hex"
`define TAB_TW_SMALL "rtl/E26.7/tab_tw_kem8.hex"
