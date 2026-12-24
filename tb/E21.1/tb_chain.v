// ---------------------------------------------------------------------------
// tb_chain.v -- complete transform outputs through the whole checker.
//   +Y=<file>  CASES x N output coefficients     +X=<file>  CASES x 3 inputs
// Output:  C <0 clean | 1 corrected | 2 rejected> <coordinate> <value> <cycles>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_chain;
    localparam W = `Q_WIDTH, N = `N_POINTS, NW = `N_WIDTH;

    reg clk = 0, rst_n = 0, enable = 0;
    wire [NW:0]   index;
    wire [1:0]    ref_sel;
    wire [NW-1:0] rp_addr;
    wire [W-1:0]  rp_delta;
    wire load, corrected, reject, clean, valid, busy, rp_req;

    reg [W-1:0] ymem [0:`CASES*N-1];
    reg [W-1:0] xmem [0:`CASES*3-1];
    reg [1023:0] fy, fx;
    integer c = 0, cyc = 0, t0, kind;

    protection_top DUT (.clk(clk), .rst_n(rst_n), .enable(enable),
        .coef_in(ymem[c*N + index[NW-1:0]]), .x_ref(xmem[c*3 + ref_sel]),
        .index(index), .load(load), .ref_sel(ref_sel), .rp_addr(rp_addr),
        .rp_delta(rp_delta), .rp_req(rp_req), .corrected(corrected),
        .reject(reject), .clean(clean), .valid(valid), .busy(busy));

    always #5 clk = ~clk;
    always @(posedge clk) cyc <= cyc + 1;

    initial begin
        if (!$value$plusargs("Y=%s", fy)) $finish;
        if (!$value$plusargs("X=%s", fx)) $finish;
        $readmemh(fy, ymem);
        $readmemh(fx, xmem);
        repeat (4) @(posedge clk);
        rst_n = 1;
        for (c = 0; c < `CASES; c = c + 1) begin
            @(negedge clk); enable = 1;
            @(negedge clk); enable = 0;
            while (!load) @(negedge clk);
            t0 = cyc;
            while (!valid) @(negedge clk);
            kind = clean ? 0 : (corrected ? 1 : 2);
            if (kind == 1) begin
                while (!rp_req) @(negedge clk);
                $display("C 1 %0d %0d %0d", rp_addr, rp_delta, cyc - t0);
            end else $display("C %0d 0 0 %0d", kind, cyc - t0);
            repeat (3) @(negedge clk);
        end
        $finish;
    end
endmodule
