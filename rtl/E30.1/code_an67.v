// ---------------------------------------------------------------------------
// code_an67.v -- the code A = 67 decoded after every digit, 16 rows of 1-bit
// cells, read after rtl/E26.2/points16.v: 67 W in 19 slices
// ---------------------------------------------------------------------------
`define CODE_A       67
`define CODE_B       1
`define CODE_C       1          // bits per cell
`define CODE_S       19         // slices
`define CODE_YW      24         // bits of a digit output: 31 on every slice
`define CODE_LANES   1
`define CODE_VW      37         // bits of the sum over 13 digits
`define CODE_INVERSE 1605       // 67^(-1) mod 7681
