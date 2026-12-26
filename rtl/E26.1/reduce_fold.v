// ---------------------------------------------------------------------------
// reduce_fold.v -- one output of the array reduced mod q, one per cycle
//
// The array leaves each output coefficient as the shifted sum of its partial
// sums, sum over slices s and digits d of 2^(2s + d) P_(s,d), which is the
// integer sum of 256 products of two residues: below 256 (Q - 1)^2 < 2^34 for
// Q = 7681. I reduce it in the style of rtl/E26/horner_step.v:
//   stage 1  the constants 2^k mod Q over the set bits k >= W, and the low W
//            bits, added in a balanced tree: at most 83 723 < 2^17 for any
//            34-bit input (all bits set);
//   stage 2  that sum t folded once with 2^W = F mod Q (F = 511): t mod 2^W +
//            (t >> W) F, at most 12 790 < 2Q since t >> W is at most 10, then
//            one conditional subtraction.
// Each stage ends in a register, so a result leaves two cycles after its input.
// The registers of each stage have a clock gate opened by the valid bit of their
// input, so between transforms only the two gates and the two valid bits see
// the clock.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef Q_MODULUS
  `define Q_MODULUS 7681
  `define Q_WIDTH   13
`endif

module reduce_fold #(
    parameter integer Q  = `Q_MODULUS,
    parameter integer W  = `Q_WIDTH,
    parameter integer VW = 34                    // width of the array output
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          in_valid,
    input  wire [VW-1:0] s,
    output reg  [W-1:0]  r,
    output reg           out_valid
);
    function integer tconst_f;                   // 2^k mod Q
        input integer k_in;
        integer i, t;
        begin
            t = 1;
            for (i = 0; i < k_in; i = i + 1) t = (t * 2) % Q;
            tconst_f = t;
        end
    endfunction

    localparam integer F      = (1 << W) % Q;
    localparam integer SW     = W + 4;           // the stage-1 sum, below 2^17 for Q = 7681
    localparam integer LEAVES = 32;

    wire [SW-1:0] node [0:2*LEAVES-2];
    genvar k;
    generate
        for (k = 0; k < LEAVES; k = k + 1) begin : g_leaf
            if (k < VW - W)
                assign node[LEAVES-1+k] = s[W+k] ? tconst_f(W + k) : {SW{1'b0}};
            else if (k == VW - W)
                assign node[LEAVES-1+k] = {{(SW-W){1'b0}}, s[W-1:0]};
            else
                assign node[LEAVES-1+k] = {SW{1'b0}};
        end
        // node i is the sum of nodes 2i+1 and 2i+2
        for (k = 0; k < LEAVES - 1; k = k + 1) begin : g_tree
            assign node[k] = node[2*k+1] + node[2*k+2];
        end
    endgenerate

    reg  [SW-1:0] t;                             // stage 1
    reg           ok;
    wire [W+1:0]  u  = {2'b00, t[W-1:0]} + t[SW-1:W] * F;   // below 2Q
    wire [W+1:0]  u1 = (u >= Q) ? u - Q : u;
    wire gclk1, gclk2;
    clock_gate u_cg1 (.clk(clk), .en(in_valid), .gclk(gclk1));
    clock_gate u_cg2 (.clk(clk), .en(ok),       .gclk(gclk2));
    always @(posedge clk) begin                   // synchronous reset, as the checkers of E26
        if (!rst_n) begin ok <= 1'b0; out_valid <= 1'b0; end
        else begin ok <= in_valid; out_valid <= ok; end
    end
    always @(posedge gclk1) if (`GATED_EN(in_valid)) t <= node[0];
    always @(posedge gclk2) if (`GATED_EN(ok)) r <= u1[W-1:0];
endmodule
