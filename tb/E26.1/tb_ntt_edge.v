// ---------------------------------------------------------------------------
// tb_ntt_edge.v -- tb/E26/tb_ntt.v with the inputs at the clock edge.
//   +X=<file>   CASES x N inputs, natural order
//   +VCD=<file> activity from the first input to the end of the last transform
//   +IDLE=<n>   no transform: activity of n cycles after reset
//   +D=<ns>     delay of the inputs after the rising edge of the clock (default 1)
// The input pairs change D after the rising edge, with the outputs of the
// registers; tb/E26/tb_ntt.v changes them half a period after it. The first pair
// of a transform still changes at the falling edge, where the end of the last
// transform is read, and the outputs are read there. Every output comes in the
// same cycle as there.
// Output:  Y <case> <y_0> ... <y_N-1>
//          T <case> <cycles from the first input pair to the last output pair>
//          W <cycles of the whole window>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_ntt_edge;
    localparam W = `Q_WIDTH, N = `N_POINTS;

    reg clk = 0, rst_n = 0, in_valid = 0;
    reg  [W-1:0] in_a = 0, in_b = 0;
    wire [W-1:0] out_a, out_b;
    wire out_valid, busy;

    ntt_top DUT (.clk(clk), .rst_n(rst_n), .in_valid(in_valid), .in_a(in_a), .in_b(in_b),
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
        @(negedge clk);
        if ($value$plusargs("VCD=%s", fv)) begin
            $dumpfile(fv);
            $dumpvars(0, DUT);
        end
        first = cyc;
        if ($value$plusargs("IDLE=%d", m)) begin
            repeat (m) @(negedge clk);
            $display("W %0d", cyc - first);
            $finish(0);
        end
        for (c = 0; c < `CASES; c = c + 1) begin
            t0 = cyc;
            for (m = 0; m < N / 2; m = m + 1) begin
                in_valid = 1; in_a = xmem[c*N + 2*m]; in_b = xmem[c*N + 2*m + 1];
                `STEP
            end
            in_valid = 0;
            @(negedge clk);                   // the outputs are read at the falling edge
            got = 0;
            while (got < N / 2) begin
                if (out_valid) begin
                    ybuf[2*got] = out_a; ybuf[2*got+1] = out_b; got = got + 1;
                end
                @(negedge clk);
            end
            $write("Y %0d", c);
            for (m = 0; m < N; m = m + 1) $write(" %0d", ybuf[m]);
            $write("\n");
            $display("T %0d %0d", c, cyc - t0);
            while (busy || out_valid) @(negedge clk);
        end
        $display("W %0d", cyc - first);
        $finish(0);
    end
endmodule
