// ---------------------------------------------------------------------------
// modadd.v -- modular addition over Z_q
//
// Registered output, one operation per cycle; a, b < Q.
//   s = a + b        (W+1 bits)
//   r = s >= Q ? s - Q : s
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef Q_MODULUS
  `define Q_MODULUS 7681
  `define Q_WIDTH   13
`endif


module modadd #(
    parameter integer Q = `Q_MODULUS,  // modulus
    parameter integer W = `Q_WIDTH     // ceil(log2(Q))
) (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         in_valid,
    input  wire [W-1:0] a,
    input  wire [W-1:0] b,
    output reg  [W-1:0] r,
    output reg          out_valid
);

    wire [W:0] sum      = {1'b0, a} + {1'b0, b};
    wire [W:0] sum_m_q  = sum - Q[W:0];
    wire       ge_q     = (sum >= Q[W:0]);

    always @(posedge clk) begin
        if (!rst_n) begin
            r         <= {W{1'b0}};
            out_valid <= 1'b0;
        end else begin
            r         <= ge_q ? sum_m_q[W-1:0] : sum[W-1:0];
            out_valid <= in_valid;
        end
    end

endmodule
