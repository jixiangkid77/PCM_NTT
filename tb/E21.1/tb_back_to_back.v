// ---------------------------------------------------------------------------
// tb_back_to_back.v -- complete outputs one after the other with enable asserted
// while a check is running: held high (MODE 0) or toggled at random (MODE 1).
//   +Y=<file>  CASES x N outputs   +X=<file>  CASES x 3 inputs   +MODE=<0|1>
// The outputs of the next case are presented from the verdict of the case before.
// Output:  C <0 clean | 1 corrected | 2 rejected> <coordinate> <value> <clocks>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_back_to_back;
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
    integer c = 0, cyc = 0, t0 = 0, kind, mode, seed = 1;

    protection_top DUT (.clk(clk), .rst_n(rst_n), .enable(enable),
        .coef_in(ymem[c*N + index[NW-1:0]]), .x_ref(xmem[c*3 + ref_sel]),
        .index(index), .load(load), .ref_sel(ref_sel), .rp_addr(rp_addr),
        .rp_delta(rp_delta), .rp_req(rp_req), .corrected(corrected),
        .reject(reject), .clean(clean), .valid(valid), .busy(busy));

    always #5 clk = ~clk;
    always @(posedge clk) cyc <= cyc + 1;
    always @(negedge clk) if (rst_n) enable <= (mode == 0) ? 1'b1 : ($random(seed) & 1);

    always @(posedge clk) if (rst_n && valid) begin
        kind = clean ? 0 : (corrected ? 1 : 2);
        $display("C %0d %0d %0d %0d", kind, corrected ? DUT.location : 0,
                 corrected ? DUT.repair_value : 0, cyc - t0);
        t0 = cyc;
        c = c + 1;
        if (c == `CASES) $finish;
    end

    initial begin
        if (!$value$plusargs("Y=%s", fy)) $finish;
        if (!$value$plusargs("X=%s", fx)) $finish;
        if (!$value$plusargs("MODE=%d", mode)) mode = 0;
        $readmemh(fy, ymem);
        $readmemh(fx, xmem);
        repeat (4) @(posedge clk);
        rst_n = 1;
    end

    initial begin
        #(`CASES * 60000 + 1000);
        $display("X timeout");
        $finish;
    end
endmodule
