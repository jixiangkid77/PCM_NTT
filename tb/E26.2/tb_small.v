// ---------------------------------------------------------------------------
// tb_small.v -- the digital transform of N points on CASES inputs, one after the
// other, a new one every PERIOD cycles (0: as soon as the last one is out).
//   +X=<file>   CASES x N inputs, natural order
//   +VCD=<file> activity from the first input to the end of the last transform
//   +D=<ns>     delay of the inputs after the rising edge of the clock (default 1)
// Output:  Y <case> <y_0> ... <y_N-1>   T <case> <cycles from the first input to the last output>
//          W <cycles of the window>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_small;
    localparam W = `Q_WIDTH, N = `N_POINTS;
    reg clk = 0, rst_n = 0, in_valid = 0;
    reg  [W-1:0] in_a = 0, in_b = 0;
    wire [W-1:0] out_a, out_b;
    wire out_valid, busy;
    ntt_small DUT (.clk(clk), .rst_n(rst_n), .in_valid(in_valid), .in_a(in_a), .in_b(in_b),
                   .out_valid(out_valid), .out_a(out_a), .out_b(out_b), .busy(busy));
    always #5 clk = ~clk;
    real d = 1.0;
    `define STEP begin @(posedge clk); #(d); end
    reg [W-1:0] xmem [0:`CASES*N-1];
    reg [W-1:0] ybuf [0:N-1];
    reg [1023:0] fx, fv;
    integer c, m, cyc = 0, t0, got, first;
    always @(posedge clk) cyc <= cyc + 1;
    initial begin
        if (!$value$plusargs("X=%s", fx)) $finish(0);
        if (!$value$plusargs("D=%f", d)) d = 1.0;
        $readmemh(fx, xmem);
        repeat (4) @(posedge clk);
        @(negedge clk); rst_n = 1;
        `STEP
        if ($value$plusargs("VCD=%s", fv)) begin $dumpfile(fv); $dumpvars(0, DUT); end
        first = cyc;
        for (c = 0; c < `CASES; c = c + 1) begin
            t0 = cyc;
            for (m = 0; m < N / 2; m = m + 1) begin
                in_valid = 1; in_a = xmem[c*N + 2*m]; in_b = xmem[c*N + 2*m + 1];
                `STEP
            end
            in_valid = 0; in_a = 0; in_b = 0;
            got = 0;
            while (got < N / 2) begin
                @(negedge clk);
                if (out_valid) begin
                    ybuf[2*got] = out_a; ybuf[2*got+1] = out_b; got = got + 1;
                end
            end
            $write("Y %0d", c);
            for (m = 0; m < N; m = m + 1) $write(" %0d", ybuf[m]);
            $write("\n");
            $display("T %0d %0d", c, cyc - t0);
            `STEP
            while (cyc - t0 < `PERIOD) `STEP
        end
        $display("W %0d", cyc - first);
        $finish(0);
    end
endmodule
