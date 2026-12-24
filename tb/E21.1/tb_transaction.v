// ---------------------------------------------------------------------------
// tb_transaction.v -- activity of the netlist over one check, from the first
// output coefficient taken in to the verdict (to the repair request if an
// error is corrected).
//   +Y=<file> N outputs   +X=<file> 3 inputs   +VCD=<file>
// Output:  T <verdict> <cycles>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_transaction;
    localparam W = 13, N = 256, NW = 8;

    reg clk = 0, rst_n = 0, enable = 0;
    wire [NW:0]   index;
    wire [1:0]    ref_sel;
    wire [NW-1:0] rp_addr;
    wire [W-1:0]  rp_delta;
    wire load, corrected, reject, clean, valid, busy, rp_req;

    reg [W-1:0] ymem [0:N-1];
    reg [W-1:0] xmem [0:2];
    reg [1023:0] fy, fx, fv;
    integer cyc = 0, t0;

    protection_top DUT (.clk(clk), .rst_n(rst_n), .enable(enable),
        .coef_in(ymem[index[NW-1:0]]), .x_ref(xmem[ref_sel]),
        .index(index), .load(load), .ref_sel(ref_sel), .rp_addr(rp_addr),
        .rp_delta(rp_delta), .rp_req(rp_req), .corrected(corrected),
        .reject(reject), .clean(clean), .valid(valid), .busy(busy));

    always #5 clk = ~clk;
    always @(posedge clk) cyc <= cyc + 1;

    initial begin
        if (!$value$plusargs("Y=%s", fy)) $finish;
        if (!$value$plusargs("X=%s", fx)) $finish;
        if (!$value$plusargs("VCD=%s", fv)) $finish;
        $readmemh(fy, ymem);
        $readmemh(fx, xmem);
        repeat (4) @(posedge clk);
        rst_n = 1;
        @(negedge clk); enable = 1;
        @(negedge clk); enable = 0;
        while (!load) @(negedge clk);
        t0 = cyc;
        $dumpfile(fv);
        $dumpvars(0, tb_transaction.DUT);
        while (!valid) @(negedge clk);
        if (corrected) while (!rp_req) @(negedge clk);
        $dumpoff;
        $display("T %0s %0d", rp_req ? "corrected" : (clean ? "clean" : "rejected"), cyc - t0);
        $finish;
    end
endmodule
