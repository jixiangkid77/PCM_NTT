// ---------------------------------------------------------------------------
// detector_stream.v -- the streaming check without a repair: clean when every
// syndrome is zero, otherwise rejected
//
// The syndromes are those of rtl/E26/checker_stream.v (three references) or
// rtl/E26/checker_stream4.v (four). Three references see any one to three wrong
// coefficients, four any one to four. The verdict comes one cycle after the
// syndromes are complete, so an output is held for two cycles at most.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef Q_MODULUS
  `define Q_MODULUS 7681
  `define Q_WIDTH   13
`endif
`ifndef REFERENCES
  `define REFERENCES 4
`endif

module detector_top #(
    parameter integer W    = `Q_WIDTH,
    parameter integer REFS = `REFERENCES
) (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         begin_t,
    input  wire [W-1:0] x0,
    input  wire [W-1:0] x1,
    input  wire [W-1:0] x2,
    input  wire [W-1:0] x3,             // not used with three references
    input  wire         y_valid,
    input  wire [W-1:0] y,
    output reg          valid,
    output reg          clean
);
    wire full;
    wire [W-1:0] d0, d1, d2, d3;
    generate
        if (REFS == 3) begin : g_three
            stream_syndromes u_stream (.clk(clk), .rst_n(rst_n), .begin_t(begin_t), .x0(x0), .x1(x1), .x2(x2),
                .y_valid(y_valid), .y(y), .take(full), .full(full), .d0(d0), .d1(d1), .d2(d2));
            assign d3 = {W{1'b0}};
        end else begin : g_four
            stream_syndromes4 u_stream (.clk(clk), .rst_n(rst_n), .begin_t(begin_t), .x0(x0), .x1(x1), .x2(x2), .x3(x3),
                .y_valid(y_valid), .y(y), .take(full), .full(full), .d0(d0), .d1(d1), .d2(d2), .d3(d3));
        end
    endgenerate

    wire en = !rst_n || full || valid;
    wire gclk;
    clock_gate u_cg (.clk(clk), .en(en), .gclk(gclk));
    always @(posedge gclk) begin
        if (!rst_n) begin valid <= 1'b0; clean <= 1'b0; end
        else if (`GATED_EN(en)) begin
            valid <= full;
            if (full) clean <= ~|{d0, d1, d2, d3};
        end
    end
endmodule
