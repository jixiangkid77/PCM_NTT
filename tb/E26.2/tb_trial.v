// ---------------------------------------------------------------------------
// tb_trial.v -- the check that tries the places on CASES transforms, driven as
// tb/E26.1/tb_stream4_edge.v drives the checkers: the inputs x at the edge of the
// cycle before the begin, the begin at the falling edge while ready is high, the
// coefficients D after the rising edge, from index N-1 down to 0.
//   +Y=<file>   CASES x N output coefficients, natural order within a case
//   +X=<file>   CASES x REFERENCES inputs x0, x1, ...
//   +GAP=<n>    idle cycles after the last coefficient of a transform
//   +VCD=<file> with +WINDOW: activity from the begin of transform 1 to that of transform CASES-1
//   +D=<ns>     delay of the inputs after the rising edge of the clock (default 1)
// Output:  C <case> <0 clean | 1 corrected | 2 rejected> <coordinate> <value>
//            <cycles from the last coefficient to the verdict>
//          W <cycles of the window>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

`ifndef REFERENCES
  `define REFERENCES 4
`endif

module tb_trial;
    localparam W = `Q_WIDTH, N = `N_POINTS, NW = `N_WIDTH, R = `REFERENCES;
    reg clk = 0, rst_n = 0, begin_t = 0, y_valid = 0;
    reg  [W-1:0] x0 = 0, x1 = 0, x2 = 0, x3 = 0, y = 0;
    wire ready, valid, clean, corrected, reject;
    wire [NW-1:0] location;
    wire [W-1:0]  repair_value;
    trial_top DUT (.clk(clk), .rst_n(rst_n), .begin_t(begin_t), .x0(x0), .x1(x1), .x2(x2), .x3(x3), .y_valid(y_valid),
                   .y(y), .ready(ready), .valid(valid), .clean(clean), .corrected(corrected), .reject(reject),
                   .location(location), .repair_value(repair_value));
    always #5 clk = ~clk;
    real d = 1.0;
    `define STEP begin @(posedge clk); #(d); end
    reg [W-1:0] ymem [0:`CASES*N-1];
    reg [W-1:0] xmem [0:`CASES*R-1];
    integer last [0:`CASES-1];
    reg [1023:0] fy, fx, fv;
    integer c, i, k, gap, cyc = 0, first = 0, done = 0, win;
    always @(posedge clk) cyc <= cyc + 1;
    always @(posedge clk) if (rst_n && valid) begin
        if (clean + corrected + reject != 1) $display("X more than one verdict");
        $display("C %0d %0d %0d %0d %0d", done, clean ? 0 : (corrected ? 1 : 2), corrected ? location : 0,
                 corrected ? repair_value : 0, cyc - last[done]);
        done = done + 1;
    end
    initial begin
        if (!$value$plusargs("Y=%s", fy)) $finish(0);
        if (!$value$plusargs("X=%s", fx)) $finish(0);
        if (!$value$plusargs("GAP=%d", gap)) gap = 0;
        if (!$value$plusargs("D=%f", d)) d = 1.0;
        $readmemh(fy, ymem);
        $readmemh(fx, xmem);
        repeat (4) @(posedge clk);
        @(negedge clk); rst_n = 1;
        @(negedge clk);
        win = $test$plusargs("WINDOW");
        for (c = 0; c < `CASES; c = c + 1) begin
            if (c == 0) `STEP
            x0 = xmem[R*c]; x1 = xmem[R*c+1]; x2 = xmem[R*c+2]; if (R == 4) x3 = xmem[R*c+R-1];
            @(negedge clk);
            while (!ready) @(negedge clk);
            if (win && c == 1) begin
                if ($value$plusargs("VCD=%s", fv)) begin $dumpfile(fv); $dumpvars(0, DUT); end
                first = cyc;
            end
            if (win && c == `CASES - 1) begin
                $display("W %0d", cyc - first);
                $finish(0);
            end
            begin_t = 1;
            `STEP begin_t = 0;
            for (i = N - 1; i >= 0; i = i - 1) begin
                y_valid = 1; y = ymem[c*N + i];
                if (i == 0) last[c] = cyc;
                `STEP y_valid = 0;
            end
            for (k = 0; k < gap; k = k + 1) `STEP
        end
        while (done < `CASES) @(negedge clk);
        $finish(0);
    end
endmodule
