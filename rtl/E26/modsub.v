// ---------------------------------------------------------------------------
// modsub.v -- modular subtraction over Z_q, registered like modadd
//   r = a >= b ? a - b : a - b + Q          a, b < Q
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef Q_MODULUS
  `define Q_MODULUS 7681
  `define Q_WIDTH   13
`endif

module modsub #(
    parameter integer Q = `Q_MODULUS,
    parameter integer W = `Q_WIDTH
) (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         in_valid,
    input  wire [W-1:0] a,
    input  wire [W-1:0] b,
    output reg  [W-1:0] r,
    output reg          out_valid
);
    wire [W:0] d  = {1'b0, a} - {1'b0, b};
    wire [W:0] dq = d + Q[W:0];

    always @(posedge clk) begin
        if (!rst_n) begin
            r         <= {W{1'b0}};
            out_valid <= 1'b0;
        end else begin
            r         <= (a >= b) ? d[W-1:0] : dq[W-1:0];
            out_valid <= in_valid;
        end
    end
endmodule
