// ---------------------------------------------------------------------------
// tb_decide4.v -- the four-reference decision unit on a list of syndromes.
//   +VEC=<file>   CASES words of 52 bits {s0, s1, s2, s3}, one per line
// Output:  V <0 clean | 1 corrected | 2 rejected> <errors corrected> <coordinate> <value>
//            <second coordinate> <second value> <cycles>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_decide4;
    localparam W = `Q_WIDTH, NW = `N_WIDTH;

    reg clk = 0, rst_n = 0, start = 0;
    reg  [W-1:0]  s0 = 0, s1 = 0, s2 = 0, s3 = 0;
    wire [NW-1:0] location, location2;
    wire [W-1:0]  repair_value, repair_value2;
    wire corrected, reject, clean, valid, idle, two;

    decide4 DUT (.clk(clk), .rst_n(rst_n), .start(start), .s0(s0), .s1(s1), .s2(s2), .s3(s3),
        .idle(idle), .location(location), .repair_value(repair_value), .location2(location2),
        .repair_value2(repair_value2), .two(two), .corrected(corrected), .reject(reject),
        .clean(clean), .valid(valid));

    always #5 clk = ~clk;

    reg [4*W-1:0] vec [0:`CASES-1];
    reg [1023:0] name;
    integer c, cyc = 0, t0;
    always @(posedge clk) cyc <= cyc + 1;

    initial begin
        if (!$value$plusargs("VEC=%s", name)) begin $display("no vectors"); $finish(0); end
        $readmemh(name, vec, 0, `CASES - 1);
        repeat (4) @(posedge clk);
        @(negedge clk); rst_n = 1;
        for (c = 0; c < `CASES; c = c + 1) begin
            @(negedge clk); {s0, s1, s2, s3} = vec[c]; start = 1; t0 = cyc;
            @(negedge clk); start = 0;
            while (!valid) @(negedge clk);
            if (clean + corrected + reject != 1) $display("X more than one verdict");
            $display("V %0d %0d %0d %0d %0d %0d %0d", clean ? 0 : (corrected ? 1 : 2),
                     corrected ? (two ? 2 : 1) : 0, corrected ? location : 0, corrected ? repair_value : 0,
                     corrected && two ? location2 : 0, corrected && two ? repair_value2 : 0, cyc - t0);
            @(negedge clk);
        end
        $finish(0);
    end
endmodule
