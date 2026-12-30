// ---------------------------------------------------------------------------
// output_buffer.v -- rtl/E26.1/output_buffer.v for fewer than 16 words: the number of
// groups of words is rounded up, nothing else is changed
//
// The outputs arrive one per cycle in descending index order and are written to
// N words of W bits. Each word has its own clock gate, opened only in the cycle
// that writes it, behind one gate opened in every cycle that writes a word: in
// the other cycles only that gate, the two gates of the repairs and their two
// valid bits see the clock.
// A repair (coordinate i, value v) is not written into the words: the buffer
// keeps up to two repairs of the transform it holds, and a word is read as
// word i - v mod q when a repair names it. Rule 5 of E27 repairs two different
// coordinates, so at most one repair applies to a word (were one word named
// twice, only the first repair would apply). The repairs are cleared by the
// first write of the next transform (index N - 1), so a transform must be read
// before the next one is written.
// The write data reach the words through one buffer per bit and group of 16
// words, so that no data input drives more than 16 cells.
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

module output_buffer #(
    parameter integer Q  = `Q_MODULUS,
    parameter integer W  = `Q_WIDTH,
    parameter integer N  = `N_POINTS,
    parameter integer NW = `N_WIDTH
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          wr_valid,      // one output coefficient
    input  wire [NW-1:0] wr_index,
    input  wire [W-1:0]  wr_data,
    input  wire          fix_valid,     // a repair from the checker
    input  wire [NW-1:0] fix_index,
    input  wire [W-1:0]  fix_value,
    input  wire [NW-1:0] rd_index,      // read port, one word per cycle
    output wire [W-1:0]  rd_data
);
    reg [W-1:0] word [0:N-1];
    localparam integer GROUPS = (N + 15) / 16;
    wire [W*GROUPS-1:0] wd;                     // the write data of group j at bits j W .. j W + W - 1
    wire gclk_w;                                // open in every cycle that writes a word
    clock_gate u_cgw (.clk(clk), .en(wr_valid), .gclk(gclk_w));
    genvar j, b, k;
    generate
        for (j = 0; j < GROUPS; j = j + 1) begin : wb
            for (b = 0; b < W; b = b + 1) begin : bb
`ifdef GATE_CELL
                sky130_fd_sc_hd__buf_4 u_buf (.A(wr_data[b]), .X(wd[j*W + b]));
`else
                assign wd[j*W + b] = wr_data[b];
`endif
            end
        end
        for (k = 0; k < N; k = k + 1) begin : g
            wire hit = wr_valid && wr_index == k;
            wire gclk;
            clock_gate u_cg (.clk(gclk_w), .en(hit), .gclk(gclk));
            always @(posedge gclk)
                if (`GATED_EN(hit)) word[k] <= wd[(k/16)*W +: W];
        end
    endgenerate

    // two repair slots: the first repair of a transform goes to slot 0, the second to slot 1
    wire          clear = wr_valid && wr_index == N - 1;
    reg           v0, v1;
    reg [NW-1:0]  i0, i1;
    reg [W-1:0]   f0, f1;
    wire          take0 = fix_valid && !v0, take1 = fix_valid && v0;
    wire          gclk0, gclk1;
    clock_gate u_cg0 (.clk(clk), .en(take0), .gclk(gclk0));
    clock_gate u_cg1 (.clk(clk), .en(take1), .gclk(gclk1));
    always @(posedge clk) begin                   // synchronous reset, as the checkers of E26
        if (!rst_n) begin v0 <= 1'b0; v1 <= 1'b0; end
        else if (clear) begin v0 <= 1'b0; v1 <= 1'b0; end
        else begin
            if (take0) v0 <= 1'b1;
            if (take1) v1 <= 1'b1;
        end
    end
    always @(posedge gclk0) if (`GATED_EN(take0)) begin i0 <= fix_index; f0 <= fix_value; end
    always @(posedge gclk1) if (`GATED_EN(take1)) begin i1 <= fix_index; f1 <= fix_value; end

    wire [W-1:0] a = word[rd_index];
    wire [W-1:0] d = (v0 && i0 == rd_index) ? f0 : (v1 && i1 == rd_index) ? f1 : {W{1'b0}};
    assign rd_data = (a >= d) ? a - d : a + Q - d;
endmodule
