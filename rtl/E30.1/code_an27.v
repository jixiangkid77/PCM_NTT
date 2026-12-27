// ---------------------------------------------------------------------------
// code_an27.v -- the code A = 27 decoded after every digit, 256 rows of 2-bit
// cells, read before the other sources: 27 W in 9 slices
// ---------------------------------------------------------------------------
`define CODE_A       27
`define CODE_B       1
`define CODE_C       2          // bits per cell
`define CODE_S       9          // slices
`define CODE_YW      27         // bits of a digit output: 1023 on every slice
`define CODE_LANES   4
`define CODE_VW      40         // bits of the sum over 13 digits
`define CODE_INVERSE 569        // 27^(-1) mod 7681
