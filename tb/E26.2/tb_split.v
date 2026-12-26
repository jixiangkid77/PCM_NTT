// ---------------------------------------------------------------------------
// tb_split.v -- the difference of the two passes of a sign split over CASES
// transforms: the N reduced outputs of the first pass one per cycle in
// descending index order, those of the second pass from cycle PERIOD / 2 on.
//   +P=<file>, +M=<file>  CASES x N outputs of the first and of the second pass
//   +VCD=<file> activity from the first output to the end of the last period
//   +D=<ns>     delay of the inputs after the rising edge of the clock (default 1)
// Output:  R <difference> (one line each, in the order of the second pass)   W <cycles of the window>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_split;
    localparam W = `Q_WIDTH, N = `N_POINTS, NW = `N_WIDTH;
    reg clk = 0, rst_n = 0, in_valid = 0, second = 0;
    reg [NW-1:0] index = 0;
    reg [W-1:0] data = 0;
    wire [W-1:0] out;
    wire out_valid;
    split_subtract DUT (.clk(clk), .rst_n(rst_n), .in_valid(in_valid), .second(second), .index(index), .data(data),
                        .out_valid(out_valid), .out(out));
    always #5 clk = ~clk;
    real d = 1.0;
    `define STEP begin @(posedge clk); #(d); end
    reg [W-1:0] pmem [0:`CASES*N-1];
    reg [W-1:0] mmem [0:`CASES*N-1];
    reg [1023:0] fp, fm, fv;
    integer t, c, k;
    always @(negedge clk) if (out_valid) $display("R %0d", out);
    initial begin
        if (!$value$plusargs("P=%s", fp)) $finish(0);
        if (!$value$plusargs("M=%s", fm)) $finish(0);
        if (!$value$plusargs("D=%f", d)) d = 1.0;
        $readmemh(fp, pmem);
        $readmemh(fm, mmem);
        repeat (4) @(posedge clk);
        @(negedge clk); rst_n = 1;
        `STEP
        if ($value$plusargs("VCD=%s", fv)) begin $dumpfile(fv); $dumpvars(0, DUT); end
        for (t = 0; t < `CASES * `PERIOD; t = t + 1) begin
            c = t / `PERIOD; k = t % `PERIOD;
            second = k >= `PERIOD / 2;
            if (second) k = k - `PERIOD / 2;
            in_valid = k < N;
            if (in_valid) begin index = N - 1 - k; data = second ? mmem[c*N + index] : pmem[c*N + index]; end
            `STEP
        end
        $display("W %0d", `CASES * `PERIOD);
        $finish(0);
    end
endmodule
