// ---------------------------------------------------------------------------
// horner_step.v -- one step s <- s * C + y of a Horner recurrence over Z_q
//
// The state is kept below 2^(W+1) and congruent to the true value mod Q; it is
// brought into [0, Q) once, after the last step (reduce_partial below). A step:
//   1. a * C + y as a sum of constants: (2^k * C) mod Q over the set bits k of
//      the state, and y, added in a balanced tree;
//   2. the sum S < 2^(W+4) folded once with 2^W = F mod Q:
//          S = H * 2^W + L  ->  H * F + L,
//      which for Q = 7681 (F = 511) is below 2^(W+1) again.
// The whole step is one combinational path, so the recurrence takes one
// coefficient per cycle.
//
// Ports
//   a   the state, below 2^(W+1)
//   y   the new coefficient, in [0, Q)
//   r   the next state, below 2^(W+1)
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef Q_MODULUS
  `define Q_MODULUS 7681
  `define Q_WIDTH   13
`endif

module horner_step #(
    parameter integer Q = `Q_MODULUS,
    parameter integer W = `Q_WIDTH,
    parameter integer C = 1
) (
    input  wire [W:0]   a,
    input  wire [W-1:0] y,
    output wire [W:0]   r
);
    function integer tconst_f;
        input integer q_in, c_in, k_in;
        integer i, v;
        begin
            v = c_in % q_in;
            for (i = 0; i < k_in; i = i + 1) v = (v * 2) % q_in;
            tconst_f = v;
        end
    endfunction

    localparam integer F      = (1 << W) % Q;      // 2^W mod Q
    localparam integer SW     = W + 4;              // W + 2 terms below Q
    localparam integer LEAVES = 16;                 // W + 2 terms, padded

    wire [SW-1:0] node [0:2*LEAVES-2];
    genvar k;
    generate
        for (k = 0; k < LEAVES; k = k + 1) begin : g_leaf
            if (k <= W)
                assign node[LEAVES-1+k] = a[k] ? tconst_f(Q, C, k) : {SW{1'b0}};
            else if (k == W + 1)
                assign node[LEAVES-1+k] = {{(SW-W){1'b0}}, y};
            else
                assign node[LEAVES-1+k] = {SW{1'b0}};
        end
        // node i is the sum of nodes 2i+1 and 2i+2
        for (k = 0; k < LEAVES - 1; k = k + 1) begin : g_tree
            assign node[k] = node[2*k+1] + node[2*k+2];
        end
    endgenerate

    wire [3:0]  h    = node[0][SW-1:W];
    wire [W:0]  fold = h * F;
    assign r = {1'b0, node[0][W-1:0]} + fold;
endmodule

// ---------------------------------------------------------------------------
// reduce_partial -- a value below 2^(W+1) brought into [0, Q); for Q = 7681 it
// is below 3Q, so two conditional subtractions suffice.
// ---------------------------------------------------------------------------
module reduce_partial #(
    parameter integer Q = `Q_MODULUS,
    parameter integer W = `Q_WIDTH
) (
    input  wire [W:0]   a,
    output wire [W-1:0] r
);
    wire [W:0] a1 = (a  >= 2 * Q) ? a - 2 * Q : a;
    wire [W:0] a2 = (a1 >= Q)     ? a1 - Q    : a1;
    assign r = a2[W-1:0];
endmodule
