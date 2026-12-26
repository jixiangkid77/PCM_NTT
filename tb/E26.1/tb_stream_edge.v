// ---------------------------------------------------------------------------
// tb_stream_edge.v -- tb/E26/tb_stream.v with the coefficients at the clock edge.
//   +Y=<file>   CASES x N output coefficients, natural order within a case
//   +X=<file>   CASES x 3 inputs x0, x1, x2
//   +P=<n>      cycles per coefficient (1: one each cycle)
//   +GAP=<n>    idle cycles after the last coefficient of a transform
//   +VCD=<file> activity of the checker from the first begin to the last verdict
//   +WINDOW     with +VCD: activity from the begin of transform 1 to the begin of
//               transform CASES-1, so that the window holds CASES-2 transforms in
//               steady state, each streamed and decided once
//   +IDLE=<n>   no transform: activity of n cycles after reset
//   +D=<ns>     delay of the inputs after the rising edge of the clock (default 1)
// The coefficients change D after the rising edge, with the outputs of the
// registers, so the logic of a cycle settles once; tb/E26/tb_stream.v changes them
// half a period after it. The inputs x of a transform change at the edge of the
// cycle before its begin, since they are read only at the begin; the begin still
// changes at the falling edge, where ready is read. Every verdict comes as many
// cycles after its last coefficient as there.
// Coefficients are sent from index N-1 down to 0; a transform begins only
// while ready is high.
// Output:  C <case> <0 clean | 1 corrected | 2 rejected> <coordinate> <value>
//            <cycles from the last coefficient to the verdict>
//          T <cycles from the first begin to the last verdict> <cycles waited for ready>
//          W <cycles of the window> (with +WINDOW, instead of T)
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_stream_edge;
    localparam W = `Q_WIDTH, N = `N_POINTS, NW = `N_WIDTH;

    reg clk = 0, rst_n = 0, begin_t = 0, y_valid = 0;
    reg  [W-1:0] x0 = 0, x1 = 0, x2 = 0, y = 0;
    wire [NW-1:0] location;
    wire [W-1:0]  repair_value;
    wire ready, valid, clean, corrected, reject;

    checker_top DUT (.clk(clk), .rst_n(rst_n), .begin_t(begin_t), .x0(x0), .x1(x1),
        .x2(x2), .y_valid(y_valid), .y(y), .ready(ready), .valid(valid), .clean(clean),
        .corrected(corrected), .reject(reject), .location(location),
        .repair_value(repair_value));

    always #5 clk = ~clk;
    real d = 1.0;
    `define STEP begin @(posedge clk); #(d); end

    reg [W-1:0] ymem [0:`CASES*N-1];
    reg [W-1:0] xmem [0:`CASES*3-1];
    integer last [0:`CASES-1];
    reg [1023:0] fy, fx, fv;
    integer c, i, k, p, gap, cyc = 0, first, waited = 0, done = 0, win;
    always @(posedge clk) cyc <= cyc + 1;

    // verdicts, in the order of the transforms
    always @(posedge clk) if (rst_n && valid) begin
        if (clean + corrected + reject != 1) $display("X more than one verdict");
        $display("C %0d %0d %0d %0d %0d", done, clean ? 0 : (corrected ? 1 : 2),
                 corrected ? location : 0, corrected ? repair_value : 0, cyc - last[done]);
        done = done + 1;
    end

    initial begin
        if (!$value$plusargs("Y=%s", fy)) $finish(0);
        if (!$value$plusargs("X=%s", fx)) $finish(0);
        if (!$value$plusargs("P=%d", p)) p = 1;
        if (!$value$plusargs("GAP=%d", gap)) gap = 0;
        if (!$value$plusargs("D=%f", d)) d = 1.0;
        $readmemh(fy, ymem);
        $readmemh(fx, xmem);
        repeat (4) @(posedge clk);
        @(negedge clk); rst_n = 1;
        @(negedge clk);
        win = $test$plusargs("WINDOW");
        if ($value$plusargs("VCD=%s", fv) && !win) begin
            $dumpfile(fv);
            $dumpvars(0, DUT);
        end
        first = cyc;
        if ($value$plusargs("IDLE=%d", k)) begin
            repeat (k) @(negedge clk);
            $display("T %0d 0", cyc - first);
            $finish(0);
        end
        for (c = 0; c < `CASES; c = c + 1) begin
            if (c == 0) `STEP
            x0 = xmem[3*c]; x1 = xmem[3*c+1]; x2 = xmem[3*c+2];
            @(negedge clk);                   // from the edge to the falling edge of the same cycle
            while (!ready) begin waited = waited + 1; @(negedge clk); end
            if (win && c == 1) begin
                $dumpfile(fv);
                $dumpvars(0, DUT);
                first = cyc;
            end
            if (win && c == `CASES - 1) begin
                $display("W %0d", cyc - first);
                $dumpflush;
                $finish(0);
            end
            begin_t = 1;
            `STEP begin_t = 0;
            for (i = N - 1; i >= 0; i = i - 1) begin
                y_valid = 1; y = ymem[c*N + i];
                if (i == 0) last[c] = cyc;
                `STEP y_valid = 0;
                for (k = 1; k < p; k = k + 1) `STEP
            end
            for (k = 0; k < gap; k = k + 1) `STEP
        end
        while (done < `CASES) @(negedge clk);
        $display("T %0d %0d", cyc - first, waited);
        $finish(0);
    end
endmodule
