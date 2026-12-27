// ---------------------------------------------------------------------------
// code_abn23x5.v -- the code A = 23 with B = 5 decoded after every digit, 256
// rows of 2-bit cells, read before the other sources: 115 W in 10 slices
// ---------------------------------------------------------------------------
`define CODE_A       23
`define CODE_B       5
`define CODE_C       2          // bits per cell
`define CODE_S       10         // slices
`define CODE_YW      29         // bits of a digit output: 1023 on every slice
`define CODE_LANES   4
`define CODE_VW      42         // bits of the sum over 13 digits
`define CODE_INVERSE 1603       // 115^(-1) mod 7681
