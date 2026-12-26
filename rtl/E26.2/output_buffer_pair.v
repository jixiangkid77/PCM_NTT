// ---------------------------------------------------------------------------
// output_buffer_pair.v -- two output buffers that take turns, for an array that
// delivers the next transform before the last one has been read
//
// A transform is written into one buffer (rtl/E26.1/output_buffer.v) while the
// repairs of the one before are applied to the other and its words are read.
// wr_bank, fix_bank and rd_bank name the buffer of each access. The inputs of
// the buffer that is not named are held at zero, so its write data and its read
// multiplexer do not switch.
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

module output_buffer_pair #(
    parameter integer W  = `Q_WIDTH,
    parameter integer NW = `N_WIDTH
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          wr_bank,
    input  wire          wr_valid,
    input  wire [NW-1:0] wr_index,
    input  wire [W-1:0]  wr_data,
    input  wire          fix_bank,
    input  wire          fix_valid,
    input  wire [NW-1:0] fix_index,
    input  wire [W-1:0]  fix_value,
    input  wire          rd_bank,
    input  wire          rd_valid,
    input  wire [NW-1:0] rd_index,
    output wire [W-1:0]  rd_data
);
    wire [W-1:0] out [0:1];
    genvar b;
    generate for (b = 0; b < 2; b = b + 1) begin : g_bank
        wire wr = wr_valid && wr_bank == b, fix = fix_valid && fix_bank == b, rd = rd_valid && rd_bank == b;
        output_buffer u_buf (.clk(clk), .rst_n(rst_n), .wr_valid(wr), .wr_index(wr_index & {NW{wr}}),
            .wr_data(wr_data & {W{wr}}), .fix_valid(fix), .fix_index(fix_index & {NW{fix}}),
            .fix_value(fix_value & {W{fix}}), .rd_index(rd_index & {NW{rd}}), .rd_data(out[b]));
    end endgenerate
    assign rd_data = rd_bank ? out[1] : out[0];
endmodule
