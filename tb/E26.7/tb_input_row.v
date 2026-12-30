// ---------------------------------------------------------------------------
// tb_input_row.v -- the first output from the inputs on CASES transforms: N inputs
// from the last to the first, then the output of the array, a new transform every
// PERIOD cycles.
//   +X=<file>   CASES x N inputs, natural order     +Y=<file>   CASES first outputs
//   +VCD=<file> activity from the first transform to the end of the last one
//   +D=<ns>     delay of the inputs after the rising edge of the clock (default 1)
// Output:  G <case> <1 agree | 0 not>     W <cycles of the window>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_input_row;
    localparam W = `Q_WIDTH, N = `N_POINTS;
    reg clk = 0, rst_n = 0, begin_t = 0, x_valid = 0, y_valid = 0;
    reg  [W-1:0] x = 0, y0 = 0;
    wire valid, good;
    input_row DUT (.clk(clk), .rst_n(rst_n), .begin_t(begin_t), .x_valid(x_valid), .x(x), .y_valid(y_valid), .y0(y0),
                   .valid(valid), .good(good));
    always #5 clk = ~clk;
    real d = 1.0;
    `define STEP begin @(posedge clk); #(d); end
    reg [W-1:0] xmem [0:`CASES*N-1];
    reg [W-1:0] ymem [0:`CASES-1];
    reg [1023:0] fx, fy, fv;
    integer c, i, cyc = 0, t0, first, done = 0;
    always @(posedge clk) cyc <= cyc + 1;
    always @(posedge clk) if (rst_n && valid) begin $display("G %0d %0d", done, good); done = done + 1; end
    initial begin
        if (!$value$plusargs("X=%s", fx)) $finish(0);
        if (!$value$plusargs("Y=%s", fy)) $finish(0);
        if (!$value$plusargs("D=%f", d)) d = 1.0;
        $readmemh(fx, xmem);
        $readmemh(fy, ymem);
        repeat (4) @(posedge clk);
        @(negedge clk); rst_n = 1;
        `STEP
        if ($value$plusargs("VCD=%s", fv)) begin $dumpfile(fv); $dumpvars(0, DUT); end
        first = cyc;
        for (c = 0; c < `CASES; c = c + 1) begin
            t0 = cyc;
            for (i = N - 1; i >= 0; i = i - 1) begin
                begin_t = (i == N - 1); x_valid = 1; x = xmem[c*N + i];
                `STEP
            end
            begin_t = 0; x_valid = 0; y_valid = 1; y0 = ymem[c];
            `STEP y_valid = 0;
            while (cyc - t0 < `PERIOD) `STEP
        end
        while (done < `CASES) `STEP
        $display("W %0d", cyc - first);
        $finish(0);
    end
endmodule
