// ---------------------------------------------------------------------------
// shift_accum.v -- shifted accumulation of partial sums, variable shift
//
//     acc <= acc + (p << sh)
//
// The digital recombination behind the converters: one partial sum per cycle,
// with the weight of its slice and digit applied by a barrel shifter.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

module shift_accum #(
    parameter integer PW = 10,    // partial-sum width (ADC output)
    parameter integer AW = 32,    // accumulator width
    parameter integer SW = 5      // shift-amount width
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          clr,       // clear accumulator between output coords
    input  wire          in_valid,
    input  wire [PW-1:0] p,         // partial sum from the converter
    input  wire [SW-1:0] sh,        // bit-slice weight, 2^sh
    output reg  [AW-1:0] acc
);

    wire [AW-1:0] p_ext     = {{(AW-PW){1'b0}}, p};
    wire [AW-1:0] p_shifted = p_ext << sh;

    // clr starts a new accumulation WITH the current element rather than
    // discarding it, so no cycle is wasted between output coordinates.
    always @(posedge clk) begin
        if (!rst_n)
            acc <= {AW{1'b0}};
        else if (in_valid)
            acc <= (clr ? {AW{1'b0}} : acc) + p_shifted;
    end

endmodule
