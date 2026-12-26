// ---------------------------------------------------------------------------
// split_subtract.v -- the output of a sign split: W |x|+ - W |x|- mod Q
//
// A signed input is given to the array in two passes, its positive part and then
// its negative part. The reduced outputs of the first pass are held in N words;
// those of the second pass come in the same (descending) order, and each is
// taken from the word of its index. Each word has its own clock gate, behind one
// gate opened in the cycles of the first pass, as in rtl/E26.1/output_buffer.v.
// The difference leaves one cycle after the second value.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef Q_MODULUS
  `define Q_MODULUS 7681
  `define Q_WIDTH   13
`endif
`ifndef N_POINTS
  `define N_POINTS 256
  `define N_WIDTH  8
`endif

module split_subtract #(
    parameter integer Q  = `Q_MODULUS,
    parameter integer W  = `Q_WIDTH,
    parameter integer N  = `N_POINTS,
    parameter integer NW = `N_WIDTH
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          in_valid,
    input  wire          second,        // 0: first pass, 1: second pass
    input  wire [NW-1:0] index,
    input  wire [W-1:0]  data,
    output reg           out_valid,
    output reg  [W-1:0]  out
);
    wire first = in_valid && !second, last = in_valid && second;
    reg [W-1:0] word [0:N-1];
    wire [W*(N/16)-1:0] wd;                     // one buffer per bit and group of 16 words
    wire [W-1:0] din = data & {W{first}};       // the second pass does not switch the words' inputs
    wire gclk_w;
    clock_gate u_cgw (.clk(clk), .en(first), .gclk(gclk_w));
    genvar j, b, k;
    generate
        for (j = 0; j < N / 16; j = j + 1) begin : wb
            for (b = 0; b < W; b = b + 1) begin : bb
`ifdef GATE_CELL
                sky130_fd_sc_hd__buf_4 u_buf (.A(din[b]), .X(wd[j*W + b]));
`else
                assign wd[j*W + b] = din[b];
`endif
            end
        end
        for (k = 0; k < N; k = k + 1) begin : g
            wire hit = first && index == k;
            wire gclk;
            clock_gate u_cg (.clk(gclk_w), .en(hit), .gclk(gclk));
            always @(posedge gclk) if (`GATED_EN(hit)) word[k] <= wd[(k/16)*W +: W];
        end
    endgenerate

    wire [W-1:0] a = word[index & {NW{last}}], d = data & {W{last}};
    wire [W-1:0] r = (a >= d) ? a - d : a + Q - d;
    wire en = !rst_n || last || out_valid;
    wire gclk_o;
    clock_gate u_cgo (.clk(clk), .en(en), .gclk(gclk_o));
    always @(posedge gclk_o) begin
        if (!rst_n) begin out_valid <= 1'b0; out <= {W{1'b0}}; end
        else if (`GATED_EN(en)) begin
            out_valid <= last;
            if (last) out <= r;
        end
    end
endmodule
