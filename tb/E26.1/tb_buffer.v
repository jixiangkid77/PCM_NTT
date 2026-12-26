// ---------------------------------------------------------------------------
// tb_buffer.v -- the output buffer over CASES transforms at the cadence of the
// array: N writes in descending index order, then the repairs of the transform,
// then N reads; each transform takes PERIOD cycles.
//   +Y=<file>   CASES x N output coefficients, natural order
//   +F=<file>   CASES x 2 repairs: valid, index, value (one hex word each line)
//   +VCD=<file> activity from the first write to the end of the last period
//   +D=<ns>     delay of the inputs after the rising edge of the clock (default 1)
// Output:  B <case> <word_0> ... <word_N-1>   W <cycles of the window>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_buffer;
    localparam W = `Q_WIDTH, N = `N_POINTS, NW = `N_WIDTH;
    reg clk = 0, rst_n = 0, wr_valid = 0, fix_valid = 0;
    reg [NW-1:0] wr_index = 0, fix_index = 0, rd_index = 0;
    reg [W-1:0] wr_data = 0, fix_value = 0;
    wire [W-1:0] rd_data;
    output_buffer DUT (.clk(clk), .rst_n(rst_n), .wr_valid(wr_valid), .wr_index(wr_index), .wr_data(wr_data),
                       .fix_valid(fix_valid), .fix_index(fix_index), .fix_value(fix_value),
                       .rd_index(rd_index), .rd_data(rd_data));
    always #5 clk = ~clk;
    real d = 1.0;
    `define STEP begin @(posedge clk); #(d); end
    reg [W-1:0] ymem [0:`CASES*N-1];
    reg [23:0]  fmem [0:`CASES*2-1];
    reg [1023:0] fy, ff, fv;
    integer c, m, k, cyc = 0, first, t0;
    always @(posedge clk) cyc <= cyc + 1;
    initial begin
        if (!$value$plusargs("Y=%s", fy)) $finish(0);
        if (!$value$plusargs("F=%s", ff)) $finish(0);
        if (!$value$plusargs("D=%f", d)) d = 1.0;
        $readmemh(fy, ymem);
        $readmemh(ff, fmem);
        repeat (4) @(posedge clk);
        @(negedge clk); rst_n = 1;
        `STEP
        if ($value$plusargs("VCD=%s", fv)) begin $dumpfile(fv); $dumpvars(0, DUT); end
        first = cyc;
        for (c = 0; c < `CASES; c = c + 1) begin
            t0 = cyc;
            for (m = N - 1; m >= 0; m = m - 1) begin
                wr_valid = 1; wr_index = m; wr_data = ymem[c*N + m]; `STEP
            end
            wr_valid = 0;
            for (k = 0; k < 2; k = k + 1) begin
                fix_valid = fmem[c*2 + k][23]; fix_index = fmem[c*2 + k][20:13]; fix_value = fmem[c*2 + k][12:0];
                `STEP
            end
            fix_valid = 0;
            $write("B %0d", c);
            for (m = 0; m < N; m = m + 1) begin rd_index = m; @(posedge clk) $write(" %0d", rd_data); #(d); end
            $write("\n");
            while (cyc - t0 < `PERIOD) `STEP
        end
        $display("W %0d", cyc - first);
        $finish(0);
    end
endmodule
