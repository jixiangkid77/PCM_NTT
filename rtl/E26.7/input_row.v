// ---------------------------------------------------------------------------
// input_row.v -- the first output of a transform computed from its inputs, and
// compared with the one that the array gave
//
// The references do not see an input line that fails as a whole: every row then works
// on the same wrong input (E31). The first output is y_0 = sum_a x_a g0^a, with g0 = 1
// for a cyclic transform: the sum of the inputs. It is computed here with one step for
// every input, from the last one to the first, and compared with y_0 after the repairs:
//     s <- s g0 + x_a .
// With g0 = 1 the step is one modular addition; otherwise it is that of a reference.
//
//   begin_t : comes with the first of the N inputs, x_(N-1)
//   x_valid : one input of the transform, in descending index order
//   y_valid : y0 is there; after the last input
//   valid   : one cycle after y_valid; good is 1 if they agree
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef Q_MODULUS
  `define Q_MODULUS 7681
  `define Q_WIDTH   13
`endif
`ifndef G0_CONST
  `define G0_CONST 1
`endif

module input_row #(
    parameter integer Q = `Q_MODULUS,
    parameter integer W = `Q_WIDTH,
    parameter integer G = `G0_CONST
) (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         begin_t,
    input  wire         x_valid,
    input  wire [W-1:0] x,
    input  wire         y_valid,
    input  wire [W-1:0] y0,
    output reg          valid,
    output reg          good
);
    reg  [W:0]   s;                    // below Q with g0 = 1, otherwise below 2^(W+1)
    wire [W:0]   from = begin_t ? {(W+1){1'b0}} : s;
    wire [W:0]   next;
    wire [W-1:0] full;
    generate
        if (G == 1) begin : g_sum
            wire [W:0] t = from + {1'b0, x};
            assign next = (t >= Q) ? t - Q[W:0] : t;
            assign full = s[W-1:0];
        end else begin : g_step
            horner_step #(.Q(Q), .W(W), .C(G)) u_step (.a(from), .y(x), .r(next));
            reduce_partial #(.Q(Q), .W(W)) u_full (.a(s), .r(full));
        end
    endgenerate

    wire en = !rst_n || x_valid || y_valid || valid;
    wire gclk;
    clock_gate u_cg (.clk(clk), .en(en), .gclk(gclk));
    always @(posedge gclk) begin
        if (!rst_n) begin s <= {(W+1){1'b0}}; valid <= 1'b0; good <= 1'b0; end
        else if (`GATED_EN(en)) begin
            if (x_valid) s <= next;
            valid <= y_valid;
            if (y_valid) good <= (y0 == full);
        end
    end
endmodule
