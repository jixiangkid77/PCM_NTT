// ---------------------------------------------------------------------------
// points_q7681_16.v -- a stage of 16 points of 7681, read before the other sources:
// cyclic, w = 7154, a primitive 16th root of unity mod 7681
// ---------------------------------------------------------------------------
`define Q_MODULUS 7681
`define Q_WIDTH   13
`define N_POINTS  16
`define N_WIDTH   4
`define G0_CONST  1         // g0
`define W1_CONST  7098      // w^(-1)
`define W2_CONST  1925      // w^(-2)
`define W3_CONST  6832      // w^(-3)
`define I0_CONST  7665      // -N g0^r mod Q
`define I1_CONST  7665
`define I2_CONST  7665
`define I3_CONST  7665
`define TAB_INV "rtl/E26.7/tab_inv_q7681_16.hex"
`define TAB_TW_SMALL "rtl/E26.7/tab_tw_q7681_16.hex"
