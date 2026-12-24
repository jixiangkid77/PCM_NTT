// ---------------------------------------------------------------------------
// modmul_barrett.v -- modular multiplication over Z_q by Barrett reduction
//
//     M  = floor(2^(2W) / Q)               (constant)
//     p  = a * b
//     t  = floor(p * M / 2^(2W))
//     r0 = p - t*Q
//     r  = r0 >= Q ? r0 - Q : r0
//
// Over all Q^2 operand pairs the largest r0 is 4865 for Q = 3329 (W = 12) and
// 14261 for Q = 7681 (W = 13), so r0 < 2Q and one conditional subtraction is
// enough.
//
// Three stages, one operation per cycle:
//   S1: p <= a * b
//   S2: t <= (p * M) >> 2W          (p carried forward)
//   S3: r <= reduce(p - t*Q)
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef Q_MODULUS
  `define Q_MODULUS 7681
  `define Q_WIDTH   13
`endif


module modmul_barrett #(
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

    // Barrett constant, fixed at elaboration.
    localparam integer M = (1 << (2*W)) / Q;

    // ---- stage 1 : product -------------------------------------------------
    reg  [2*W-1:0] p_s1;
    reg            v_s1;

    // ---- stage 2 : quotient estimate --------------------------------------
    reg  [2*W-1:0] p_s2;
    reg  [W:0]     t_s2;
    reg            v_s2;

    wire [3*W:0]   pm    = p_s1 * M[W+1:0];
    wire [W:0]     t_nxt = pm[3*W : 2*W];

    // ---- stage 3 : subtract and conditionally reduce ------------------------
    wire [2*W-1:0] tq   = t_s2 * Q[W:0];
    wire [2*W-1:0] diff = p_s2 - tq;          // < 2Q, W+1 bits
    wire [W:0]     r0   = diff[W:0];
    wire           ge_q = (r0 >= Q[W:0]);
    wire [W:0]     r0mq = r0 - Q[W:0];

    always @(posedge clk) begin
        if (!rst_n) begin
            p_s1 <= {(2*W){1'b0}};  v_s1 <= 1'b0;
            p_s2 <= {(2*W){1'b0}};  t_s2 <= {(W+1){1'b0}};  v_s2 <= 1'b0;
            r    <= {W{1'b0}};      out_valid <= 1'b0;
        end else begin
            // S1
            p_s1 <= a * b;
            v_s1 <= in_valid;
            // S2
            p_s2 <= p_s1;
            t_s2 <= t_nxt;
            v_s2 <= v_s1;
            // S3
            r         <= ge_q ? r0mq[W-1:0] : r0[W-1:0];
            out_valid <= v_s2;
        end
    end

endmodule
