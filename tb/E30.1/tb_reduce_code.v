// ---------------------------------------------------------------------------
// tb_reduce_code.v -- tb/E26.1/tb_reduce.v for reduce_code: CASES sums at the cadence of the array, the
// N outputs of a transform one per cycle, then nothing until PERIOD cycles have
// passed since its first output.
//   +S=<file>   CASES sums over the digits of the corrected outputs, two's complement, hex
//   +VCD=<file> activity from the first input to the end of the last period
//   +D=<ns>     delay of the inputs after the rising edge of the clock (default 1),
//               with the outputs of the registers of the array that drive them
// Output:  R <r> (one line per result)   W <cycles of the window>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_reduce_code;
    localparam W = `Q_WIDTH;
    reg clk = 0, rst_n = 0, in_valid = 0;
    reg  [`CODE_VW:0] s = 0;
    wire [W-1:0] r;
    wire out_valid;
    reduce_code DUT (.clk(clk), .rst_n(rst_n), .in_valid(in_valid), .s(s), .r(r), .out_valid(out_valid));
    always #5 clk = ~clk;
    real d = 1.0;
    `define STEP begin @(posedge clk); #(d); end
    reg [`CODE_VW:0] smem [0:`CASES-1];
    reg [1023:0] fs, fv;
    integer c, cyc = 0, first, t0, got = 0;
    always @(posedge clk) cyc <= cyc + 1;
    always @(negedge clk) if (out_valid) begin $display("R %0d", r); got = got + 1; end
    initial begin
        if (!$value$plusargs("S=%s", fs)) $finish(0);
        if (!$value$plusargs("D=%f", d)) d = 1.0;
        $readmemh(fs, smem);
        repeat (4) @(posedge clk);
        @(negedge clk); rst_n = 1;
        `STEP
        if ($value$plusargs("VCD=%s", fv)) begin $dumpfile(fv); $dumpvars(0, DUT); end
        first = cyc;
        t0 = cyc;
        for (c = 0; c < `CASES; c = c + 1) begin
            in_valid = 1; s = smem[c]; `STEP
            if ((c + 1) % `N_POINTS == 0) begin
                in_valid = 0;
                while (cyc - t0 < `PERIOD) `STEP
                t0 = cyc;
            end
        end
        in_valid = 0;
        while (got < `CASES) @(negedge clk);
        $display("W %0d", cyc - first);
        $finish(0);
    end
endmodule
