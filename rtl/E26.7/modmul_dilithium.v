// ---------------------------------------------------------------------------
// modmul_dilithium.v -- multiplication mod Q = 8380417 = 2^23 - 2^13 + 1, with the
// name, the ports and the three stages of rtl/E5.1/modmul_barrett.v
//
// 2^23 = 2^13 - 1 mod Q, so a number H 2^23 + L is folded to H (2^13 - 1) + L. A
// product below 2^46 falls below 2^36 + 2^23, then below 2^26 + 2^23 and, the third
// time, below 2 Q, where one conditional subtraction ends it.
//   S1: p  <= a * b
//   S2: f2 <= p folded twice
//   S3: r  <= the third fold and the subtraction
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

module modmul_barrett #(
    parameter integer Q = 8380417,
    parameter integer W = 23
) (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         in_valid,
    input  wire [W-1:0] a,
    input  wire [W-1:0] b,
    output reg  [W-1:0] r,
    output reg          out_valid
);
    reg  [45:0] p;
    reg  [27:0] f2;
    reg         v1, v2;

    wire [36:0] f1   = {1'b0, p[45:23], 13'b0} - {14'b0, p[45:23]} + {14'b0, p[22:0]};
    wire [27:0] next = {1'b0, f1[36:23], 13'b0} - {14'b0, f1[36:23]} + {5'b0, f1[22:0]};
    wire [24:0] f3   = {7'b0, f2[27:23], 13'b0} - {20'b0, f2[27:23]} + {2'b0, f2[22:0]};
    wire [24:0] less = f3 - Q[24:0];

    always @(posedge clk) begin
        if (!rst_n) begin
            p <= 46'b0; f2 <= 28'b0; v1 <= 1'b0; v2 <= 1'b0; r <= {W{1'b0}}; out_valid <= 1'b0;
        end else begin
            p         <= a * b;
            v1        <= in_valid;
            f2        <= next;
            v2        <= v1;
            r         <= (f3 >= Q[24:0]) ? less[W-1:0] : f3[W-1:0];
            out_valid <= v2;
        end
    end
endmodule
