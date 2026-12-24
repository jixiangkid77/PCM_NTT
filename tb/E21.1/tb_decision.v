// ---------------------------------------------------------------------------
// tb_decision.v -- the locator on a list of syndromes, one result line each.
//   +VEC=<file>   one 39-bit word {s0, s1, s2} per line
// Output:  V <0 clean | 1 corrected | 2 rejected> <coordinate> <value> <cycles>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_decision;
    localparam W = `Q_WIDTH, NW = `N_WIDTH, MAXC = 65536;

    reg clk = 0, rst_n = 0, start = 0;
    reg  [W-1:0]  s0 = 0, s1 = 0, s2 = 0;
    wire [NW-1:0] location;
    wire [W-1:0]  repair_value;
    wire corrected, reject, clean, valid;

    locator DUT (.clk(clk), .rst_n(rst_n), .start(start), .s0(s0), .s1(s1), .s2(s2),
        .location(location), .repair_value(repair_value), .corrected(corrected),
        .reject(reject), .clean(clean), .valid(valid));

    always #5 clk = ~clk;

    reg [3*W-1:0] vec [0:MAXC-1];
    reg [1023:0] name;
    integer c, cyc = 0, t0;
    always @(posedge clk) cyc <= cyc + 1;

    initial begin
        for (c = 0; c < MAXC; c = c + 1) vec[c] = {3*W{1'bx}};
        if (!$value$plusargs("VEC=%s", name)) begin $display("no vectors"); $finish; end
        $readmemh(name, vec);
        repeat (4) @(posedge clk);
        rst_n = 1;
        for (c = 0; c < MAXC && (^vec[c] !== 1'bx); c = c + 1) begin
            @(negedge clk); {s0, s1, s2} = vec[c]; start = 1; t0 = cyc;
            @(negedge clk); start = 0;
            while (!valid) @(negedge clk);
            if (clean + corrected + reject != 1) $display("X more than one verdict");
            $display("V %0d %0d %0d %0d", clean ? 0 : (corrected ? 1 : 2),
                     corrected ? location : 0, corrected ? repair_value : 0, cyc - t0);
            @(negedge clk);
        end
        $finish;
    end
endmodule
