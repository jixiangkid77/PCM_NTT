// ---------------------------------------------------------------------------
// horner_wide.v -- the Horner step of rtl/E26/horner_step.v for any modulus, used
// for those of ML-KEM (3329, W = 12) and ML-DSA (8380417, W = 23)
//
// The state is kept below 2^(W+1) and congruent to the true value mod Q:
//   1. a * C + y as a sum of W + 2 terms below Q, added in a balanced tree, as in
//      rtl/E26/horner_step.v; H 2^W + L.
//   2. rtl/E26/horner_step.v folds with 2^13 mod 7681 = 511, H 511 + L. With 2^12 mod
//      3329 = 767 that leaves up to 12532, above 2^13. H has only 4 or 5 bits, so a
//      table gives T(H) = H 2^W mod Q, and the next state is T(H) + L < Q + 2^W < 2^(W+1).
//
// Ports
//   a   the state, below 2^(W+1)
//   y   the new coefficient, in [0, Q)
//   r   the next state, below 2^(W+1)
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

module horner_step #(
    parameter integer Q = `Q_MODULUS,
    parameter integer W = `Q_WIDTH,
    parameter integer C = 1
) (
    input  wire [W:0]   a,
    input  wire [W-1:0] y,
    output wire [W:0]   r
);
    function [31:0] times_two_to;         // v 2^k mod Q
        input integer v_in, k_in;
        integer i, v;
        begin
            v = v_in % Q;
            for (i = 0; i < k_in; i = i + 1) v = (v * 2) % Q;
            times_two_to = v;
        end
    endfunction

    localparam integer LEAVES = (W + 2 <= 16) ? 16 : 32;     // W + 2 terms, padded
    localparam integer HW     = (W + 2 <= 16) ? 4 : 5;       // bits of H
    localparam integer SW     = W + HW;

    wire [SW-1:0] node [0:2*LEAVES-2];
    genvar k;
    generate
        for (k = 0; k < LEAVES; k = k + 1) begin : g_leaf
            if (k <= W) begin : g_bit
                localparam [31:0] T = times_two_to(C, k);
                assign node[LEAVES-1+k] = a[k] ? T[SW-1:0] : {SW{1'b0}};
            end else if (k == W + 1) begin : g_y
                assign node[LEAVES-1+k] = {{HW{1'b0}}, y};
            end else begin : g_none
                assign node[LEAVES-1+k] = {SW{1'b0}};
            end
        end
        // node i is the sum of nodes 2i+1 and 2i+2
        for (k = 0; k < LEAVES - 1; k = k + 1) begin : g_tree
            assign node[k] = node[2*k+1] + node[2*k+2];
        end
    endgenerate

    wire [W-1:0] high [0:(1<<HW)-1];
    generate
        for (k = 0; k < (1 << HW); k = k + 1) begin : g_high
            localparam [31:0] T = times_two_to(k, W);
            assign high[k] = T[W-1:0];
        end
    endgenerate
    assign r = {1'b0, high[node[0][SW-1:W]]} + {1'b0, node[0][W-1:0]};
endmodule

// a value below 2^(W+1) brought into [0, Q): 2^(W+1) is below 3Q for 3329, 7681 and 8380417
module reduce_partial #(
    parameter integer Q = `Q_MODULUS,
    parameter integer W = `Q_WIDTH
) (
    input  wire [W:0]   a,
    output wire [W-1:0] r
);
    localparam [W:0] Q1 = Q, Q2 = 2 * Q;
    wire [W:0] a1 = (a  >= Q2) ? a - Q2 : a;
    wire [W:0] a2 = (a1 >= Q1) ? a1 - Q1 : a1;
    assign r = a2[W-1:0];
endmodule
