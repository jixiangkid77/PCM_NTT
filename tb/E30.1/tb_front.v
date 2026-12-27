// ---------------------------------------------------------------------------
// tb_front.v -- the decoders of a code at the cadence of the array: for every
// input digit the outputs come LANES at a time, one group per cycle, then nothing
// until the next digit; the digits of a transform are spread over PERIOD cycles.
//   +S=<file>   CASES x 13 x N/LANES words, the outputs of a group in one word,
//               lane 0 in the low bits
//   +VCD=<file> activity from the first group to the end of the last period
//   +D=<ns>     delay of the inputs after the rising edge of the clock (default 1),
//               with the outputs of the registers of the array that drive them
// Output:  Y <wrong> <flag> <minus> <slices named, S bits a lane>, one bit a lane, lane 0 last, for every group
//          (0 where a lane has no error)
//          F <flags> <first> <second>   after every transform
//          W <cycles of the window>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_front;
    localparam LANES = `CODE_LANES, YW = `CODE_YW, NW = `N_WIDTH, S = `CODE_S, G = `N_POINTS / LANES;
    localparam GW = $clog2(G);
    reg clk = 0, rst_n = 0, in_valid = 0, begin_t = 0;
    reg  [GW-1:0] group = 0;
    reg  [LANES*YW-1:0] y = 0;
    wire [LANES-1:0] wrong, flag, minus;
    wire [LANES*S-1:0] slice;
    wire [1:0] flags;
    wire [NW-1:0] first, second;
    wire out_valid;
    code_front DUT (.clk(clk), .rst_n(rst_n), .begin_t(begin_t), .in_valid(in_valid), .group(group), .y(y),
                    .out_valid(out_valid), .wrong(wrong), .slice(slice), .minus(minus), .flag(flag), .flags(flags), .first(first), .second(second));
    always #5 clk = ~clk;
    real dly = 1.0;
    `define STEP begin @(posedge clk); #(dly); end
    reg [LANES*YW-1:0] smem [0:`CASES*13*G-1];
    reg [1023:0] fs, fv;
    integer c, d, g, cyc = 0, start, t0;
    always @(posedge clk) cyc <= cyc + 1;
    // what a lane names counts only where it has an error
    wire [LANES*S-1:0] shown;
    genvar l;
    generate for (l = 0; l < LANES; l = l + 1) begin : g_shown
        assign shown[l*S +: S] = slice[l*S +: S] & {S{wrong[l]}};
    end endgenerate
    always @(negedge clk) if (rst_n && out_valid) $display("Y %b %b %b %b", wrong, flag & wrong, minus & wrong, shown);
    initial begin
        if (!$value$plusargs("S=%s", fs)) $finish(0);
        if (!$value$plusargs("D=%f", dly)) dly = 1.0;
        $readmemh(fs, smem);
        repeat (4) @(posedge clk);
        @(negedge clk); rst_n = 1;
        `STEP
        if ($value$plusargs("VCD=%s", fv)) begin $dumpfile(fv); $dumpvars(0, DUT); end
        start = cyc;
        for (c = 0; c < `CASES; c = c + 1) begin
            t0 = cyc;
            for (d = 0; d < 13; d = d + 1) begin
                while (cyc - t0 < d * `PERIOD / 13) `STEP
                for (g = 0; g < G; g = g + 1) begin
                    in_valid = 1; begin_t = (d == 0 && g == 0); group = g; y = smem[(c * 13 + d) * G + g];
                    `STEP
                end
                in_valid = 0; begin_t = 0;
            end
            while (cyc - t0 < `PERIOD) `STEP
            $display("F %0d %0d %0d", flags, first, second);
        end
        $display("W %0d", cyc - start);
        $finish(0);
    end
endmodule
