// ---------------------------------------------------------------------------
// reduce_code.v -- one output of a coded array reduced mod q and divided by A B
//
// The sum of an output over the digits, with the corrections that code_front.v
// names, is A B times the integer sum of its products. As rtl/E26.1/reduce_fold.v, but
// every bit k adds the constant 2^k (A B)^(-1) mod Q, so the division costs no
// step of its own. Where a decoder names a decision that was right, the sum can fall
// below 0, so it comes in two's complement, and its sign adds -2^VW (A B)^(-1) mod Q:
//   stage 1  these constants over the set bits, added in a tree;
//   stage 2  that sum t folded once with 2^W = F mod Q, t mod 2^W + (t >> W) F,
//            then conditional subtractions of 2 Q and Q.
// An output with a flag keeps its errors, and the sum is then no multiple of
// A B; the result is the right output plus an error, which the references find.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef Q_MODULUS
  `define Q_MODULUS 7681
  `define Q_WIDTH   13
`endif
`ifndef CODE_VW
  `define CODE_VW 40          // bits of the sum without its sign
  `define CODE_INVERSE 569    // (A B)^(-1) mod Q, here for A B = 27
`endif

module reduce_code #(
    parameter integer Q       = `Q_MODULUS,
    parameter integer W       = `Q_WIDTH,
    parameter integer VW      = `CODE_VW,
    parameter integer INVERSE = `CODE_INVERSE
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          in_valid,
    input  wire [VW:0]   s,
    output reg  [W-1:0]  r,
    output reg           out_valid
);
    function integer weight;                     // +-2^k (A B)^(-1) mod Q
        input integer k_in;
        integer i, t;
        begin
            t = INVERSE;
            for (i = 0; i < k_in; i = i + 1) t = (t * 2) % Q;
            weight = (k_in == VW) ? Q - t : t;   // the sign
        end
    endfunction

    localparam integer F      = (1 << W) % Q;
    localparam integer SW     = W + 6;           // the stage-1 sum: at most 64 constants below 2^13
    localparam integer LEAVES = 64;

    wire [SW-1:0] node [0:2*LEAVES-2];
    genvar k;
    generate
        for (k = 0; k < LEAVES; k = k + 1) begin : g_leaf
            if (k <= VW) assign node[LEAVES-1+k] = s[k] ? weight(k) : {SW{1'b0}};
            else         assign node[LEAVES-1+k] = {SW{1'b0}};
        end
        for (k = 0; k < LEAVES - 1; k = k + 1) begin : g_tree
            assign node[k] = node[2*k+1] + node[2*k+2];
        end
    endgenerate

    reg  [SW-1:0] t;                             // stage 1
    reg           ok;
    // t >> W is at most 40 for the widths used here, so u is below 2^13 + 40 x 511 < 4 Q
    wire [W+2:0]  u  = {3'b000, t[W-1:0]} + t[SW-1:W] * F;
    wire [W+2:0]  u2 = (u >= 2 * Q) ? u - 2 * Q : u;
    wire [W+2:0]  u1 = (u2 >= Q) ? u2 - Q : u2;
    wire gclk1, gclk2;
    clock_gate u_cg1 (.clk(clk), .en(in_valid), .gclk(gclk1));
    clock_gate u_cg2 (.clk(clk), .en(ok),       .gclk(gclk2));
    always @(posedge clk) begin
        if (!rst_n) begin ok <= 1'b0; out_valid <= 1'b0; end
        else begin ok <= in_valid; out_valid <= ok; end
    end
    always @(posedge gclk1) if (`GATED_EN(in_valid)) t <= node[0];
    always @(posedge gclk2) if (`GATED_EN(ok)) r <= u1[W-1:0];
endmodule
