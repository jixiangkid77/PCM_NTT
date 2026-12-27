// ---------------------------------------------------------------------------
// code_abn79x3.v -- the code A = 79 with B = 3 decoded after every digit, 16 rows
// of 1-bit cells, read after rtl/E26.2/points16.v: 237 W in 21 slices
// ---------------------------------------------------------------------------
`define CODE_A       79
`define CODE_B       3
`define CODE_C       1          // bits per cell
`define CODE_S       21         // slices
`define CODE_YW      26         // bits of a digit output: 31 on every slice
`define CODE_LANES   1
`define CODE_VW      39         // bits of the sum over 13 digits
`define CODE_INVERSE 6968       // 237^(-1) mod 7681
