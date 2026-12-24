// ---------------------------------------------------------------------------
// shift_accum_horner.v -- shifted accumulation of partial sums, fixed shift
//
//     acc <= (acc << S) + p
//
// Slices and digits are taken from the most significant to the least, so the
// shift is a constant and costs wiring only. Two levels cover the bit-sliced
// product: S = 1 over the 13 input digits, S = 2 over the 7 weight slices.
//
// Accumulator width: the weighted sum of 91 passes needs 30 bits (AW = 32); a
// residue channel with an ideal analog modulus needs 10 bits.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef ACC_W
  `define ACC_W  32
`endif
`ifndef PART_W
  `define PART_W 10
`endif

module shift_accum_horner #(
    parameter integer PW = `PART_W,  // partial-sum width (ADC output)
    parameter integer AW = `ACC_W,   // accumulator width
    parameter integer S  = 1     // fixed shift per pass, compile-time constant
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          clr,       // start a new output coordinate
    input  wire          in_valid,
    input  wire [PW-1:0] p,
    output reg  [AW-1:0] acc
);

    wire [AW-1:0] base = clr ? {AW{1'b0}} : (acc << S);
    wire [AW-1:0] p_ext = {{(AW-PW){1'b0}}, p};

    always @(posedge clk) begin
        if (!rst_n)
            acc <= {AW{1'b0}};
        else if (in_valid)
            acc <= base + p_ext;
    end

endmodule
