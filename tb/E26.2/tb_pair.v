// ---------------------------------------------------------------------------
// tb_pair.v -- the two output buffers over CASES transforms, one every PERIOD
// cycles: transform c is written into buffer c mod 2 in cycles 0 to N-1 of its
// period (descending index), its repairs come VERDICT cycles after its first
// write, and it is read in the N cycles after them, while the next one may
// already be written.
//   +Y=<file>   CASES x N output coefficients, natural order
//   +F=<file>   CASES x 2 repairs: valid, index, value (one hex word each line)
//   +VCD=<file> activity from the first write to the end of the last period,
//               the reads of the last transform included where they end later
//   +D=<ns>     delay of the inputs after the rising edge of the clock (default 1)
// Output:  B <case> <word_0> ... <word_N-1>   W <cycles of the window>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_pair;
    localparam W = `Q_WIDTH, N = `N_POINTS, NW = `N_WIDTH;
    reg clk = 0, rst_n = 0, wr_valid = 0, fix_valid = 0, rd_valid = 0, wr_bank = 0, fix_bank = 0, rd_bank = 0;
    reg [NW-1:0] wr_index = 0, fix_index = 0, rd_index = 0;
    reg [W-1:0] wr_data = 0, fix_value = 0;
    wire [W-1:0] rd_data;
    output_buffer_pair DUT (.clk(clk), .rst_n(rst_n), .wr_bank(wr_bank), .wr_valid(wr_valid), .wr_index(wr_index),
        .wr_data(wr_data), .fix_bank(fix_bank), .fix_valid(fix_valid), .fix_index(fix_index), .fix_value(fix_value),
        .rd_bank(rd_bank), .rd_valid(rd_valid), .rd_index(rd_index), .rd_data(rd_data));
    always #5 clk = ~clk;
    real d = 1.0;
    `define STEP begin @(posedge clk); #(d); end
    reg [W-1:0] ymem [0:`CASES*N-1];
    reg [23:0]  fmem [0:`CASES*2-1];
    reg [1023:0] fy, ff, fv;
    integer t, c, k, r, last;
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
        last = `CASES * `PERIOD;
        if ((`CASES - 1) * `PERIOD + `VERDICT + 2 + N > last) last = (`CASES - 1) * `PERIOD + `VERDICT + 2 + N;
        for (t = 0; t < last; t = t + 1) begin
            c = t / `PERIOD; k = t % `PERIOD;
            wr_valid = c < `CASES && k < N;
            if (wr_valid) begin wr_bank = c % 2; wr_index = N - 1 - k; wr_data = ymem[c*N + N - 1 - k]; end
            r = (t - `VERDICT) / `PERIOD; k = (t - `VERDICT) % `PERIOD;       // the transform that is read
            fix_valid = 0; rd_valid = 0;
            if (t >= `VERDICT && r < `CASES) begin
                if (k < 2) begin
                    fix_valid = fmem[r*2 + k][23]; fix_bank = r % 2;
                    fix_index = fmem[r*2 + k][20:13]; fix_value = fmem[r*2 + k][12:0];
                end else if (k < 2 + N) begin rd_valid = 1; rd_bank = r % 2; rd_index = k - 2; end
            end
            @(posedge clk);
            if (rd_valid) begin
                if (rd_index == 0) $write("B %0d", r);
                $write(" %0d", rd_data);
                if (rd_index == N - 1) $write("\n");
            end
            #(d);
        end
        $display("W %0d", last);
        $finish(0);
    end
endmodule
