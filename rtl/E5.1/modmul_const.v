// ---------------------------------------------------------------------------
// modmul_const.v -- modular multiplication by a constant over Z_q
//
// The references r = 1, 2 are recurrences whose coefficient is omega^(-1) or
// omega^(-2), and the reference side multiplies by N. The reference r = 0 has
// weights of one and needs no multiplier.
//
// With one operand fixed,
//     a * C = sum over the set bits k of a of (2^k * C),
// and every (2^k * C) mod Q is a constant, so the unit is an adder tree of
// selected constants followed by a short reduction. A Barrett unit needs a
// W x W array, a second one for the quotient, and a reduction from 2W bits.
//
// The tree is bounded by
//     MAXSUM = sum over k of ((2^k * C) mod Q),
// computed at elaboration by a constant function; floor(MAXSUM / Q) fixes the
// number of conditional subtractions, and the generate loop emits as many.
//     Q = 7681, C = omega^(-1) = 5653: MAXSUM = 56422, three subtractions
//     another constant can need another number
//
// Two stages, against three of modmul_barrett:
//   S1: sum <= adder tree over the bits of a
//   S2: r   <= reduce(sum)
//
// Ports
//   clk, a  operand in [0, Q)
//   r       (a * C) mod Q, two clocks after a
//
// Parameters
//   Q, W    modulus and its width
//   C       the constant, in [0, Q)
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef Q_MODULUS
  `define Q_MODULUS 7681
  `define Q_WIDTH   13
`endif

// Default constant omega^(-1) mod 7681 for N = 256; -DC_CONST=<value> selects another.
`ifndef C_CONST
  `define C_CONST 5653
`endif

module modmul_const #(
    parameter integer Q = `Q_MODULUS,   // modulus
    parameter integer W = `Q_WIDTH,     // ceil(log2(Q))
    parameter integer C = `C_CONST      // fixed multiplier coefficient
) (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         in_valid,
    input  wire [W-1:0] a,
    output reg  [W-1:0] r,
    output reg          out_valid
);

    // ---- elaboration-time bound on the adder tree ---------------------------
    function integer maxsum_f;
        input integer q_in;
        input integer w_in;
        input integer c_in;
        integer k, acc, term;
        begin
            acc = 0;
            term = c_in % q_in;
            for (k = 0; k < w_in; k = k + 1) begin
                acc = acc + term;
                term = (term * 2) % q_in;
            end
            maxsum_f = acc;
        end
    endfunction

    function integer clog2_f;
        input integer v;
        integer i;
        begin
            i = 0;
            while ((1 << i) <= v) i = i + 1;
            clog2_f = i;
        end
    endfunction

    localparam integer MAXSUM = maxsum_f(Q, W, C);
    localparam integer SW     = clog2_f(MAXSUM);        // adder tree width
    localparam integer QMAX   = MAXSUM / Q;             // largest quotient
    localparam integer NSUB   = clog2_f(QMAX);          // subtraction stages

    // ---- stage 1 : selected-constant adder tree ----------------------------
    // T[k] = (2^k * C) mod Q, all fixed at elaboration.
    function integer tconst_f;
        input integer q_in;
        input integer c_in;
        input integer k_in;
        integer i, v;
        begin
            v = c_in % q_in;
            for (i = 0; i < k_in; i = i + 1) v = (v * 2) % q_in;
            tconst_f = v;
        end
    endfunction

    wire [SW-1:0] term [0:W-1];
    genvar k;
    generate
        for (k = 0; k < W; k = k + 1) begin : g_term
            assign term[k] = a[k] ? tconst_f(Q, C, k) : {SW{1'b0}};
        end
    endgenerate

    integer  ti;
    reg [SW-1:0] tree_sum;
    always @(*) begin
        tree_sum = {SW{1'b0}};
        for (ti = 0; ti < W; ti = ti + 1) tree_sum = tree_sum + term[ti];
    end

    reg [SW-1:0] sum_s1;
    reg          v_s1;

    // ---- stage 2 : reduction chain, exactly NSUB stages ---------------------
    wire [SW-1:0] red [0:NSUB];
    assign red[0] = sum_s1;
    generate
        for (k = 0; k < NSUB; k = k + 1) begin : g_red
            localparam integer WEIGHT = Q << (NSUB - 1 - k);
            assign red[k+1] = (red[k] >= WEIGHT) ? (red[k] - WEIGHT) : red[k];
        end
    endgenerate

    always @(posedge clk) begin
        if (!rst_n) begin
            sum_s1    <= {SW{1'b0}};
            v_s1      <= 1'b0;
            r         <= {W{1'b0}};
            out_valid <= 1'b0;
        end else begin
            sum_s1    <= tree_sum;
            v_s1      <= in_valid;
            r         <= red[NSUB][W-1:0];
            out_valid <= v_s1;
        end
    end

endmodule
