// ---------------------------------------------------------------------------
// tb_protection_top.v -- the whole checker on seven outputs, verdict, coordinate, value
// and the clocks it takes.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

module tb_protection_top;

    localparam integer Q = 7681, W = 13, N = 256, NW = 8;

    reg               clk = 1'b0, rst_n = 1'b0, enable = 1'b0;
    wire [W-1:0]      coef_in, x_ref;
    wire [NW:0]       index;
    wire              load, corrected, reject, clean, valid, busy, rp_req;
    wire [1:0]        ref_sel;
    wire [NW-1:0]     rp_addr;
    wire [W-1:0]      rp_delta;

    reg [W-1:0] ymem [0:N-1];
    reg [W-1:0] xmem [0:3];

    assign coef_in = ymem[index[NW-1:0]];
    assign x_ref   = xmem[ref_sel];

    protection_top #(.Q(Q), .W(W), .N(N), .NW(NW)) DUT (
        .clk(clk), .rst_n(rst_n), .enable(enable),
        .coef_in(coef_in), .x_ref(x_ref), .index(index), .load(load),
        .ref_sel(ref_sel), .rp_addr(rp_addr), .rp_delta(rp_delta),
        .rp_req(rp_req), .corrected(corrected), .reject(reject),
        .clean(clean), .valid(valid), .busy(busy));

    always #5 clk = ~clk;

    reg g_clean, g_corr, g_rej, g_req;
    reg [NW-1:0] g_loc;
    reg [W-1:0]  g_val;
    integer cyc = 0, t0 = 0, errors = 0;
    always @(posedge clk) if (rst_n) cyc = cyc + 1;

`ifdef DUMP_VCD
    initial begin $dumpfile(`VCD_FILE); $dumpvars(0, tb_protection_top.DUT); end
`endif

    task run_case;
        input integer id;
        input integer exp_kind;
        input integer exp_loc;
        input integer exp_val;
        reg [200*8-1:0] yf, xf;
        begin
            $sformat(yf, "%s/case%0d_y.hex", `VECDIR, id);
            $sformat(xf, "%s/case%0d_x.hex", `VECDIR, id);
            $readmemh(yf, ymem);
            $readmemh(xf, xmem);
            @(negedge clk); enable = 1'b1; t0 = cyc;
            @(negedge clk); enable = 1'b0;

            wait (valid == 1'b1);
            @(posedge clk);
            g_clean = clean; g_corr = corrected; g_rej = reject;
            @(posedge clk);
            g_loc = rp_addr; g_val = rp_delta; g_req = rp_req;
            $display("  case%0d  cycles=%0d  clean=%0b corrected=%0b reject=%0b  req=%0b loc=%0d val=%0d",
                     id, cyc - t0, g_clean, g_corr, g_rej, g_req, g_loc, g_val);
            if (exp_kind == 0 && !g_clean) begin
                $display("    MISMATCH expected clean"); errors = errors + 1; end
            if (exp_kind == 1) begin
                if (!g_corr) begin
                    $display("    MISMATCH expected corrected"); errors = errors + 1;
                end else if (!g_req) begin
                    $display("    MISMATCH no repair request"); errors = errors + 1;
                end else if (g_loc !== exp_loc[NW-1:0] || g_val !== exp_val[W-1:0]) begin
                    $display("    MISMATCH loc/val: got %0d/%0d expected %0d/%0d",
                             g_loc, g_val, exp_loc, exp_val);
                    errors = errors + 1;
                end
            end
            if (exp_kind == 2 && !g_rej) begin
                $display("    MISMATCH expected reject"); errors = errors + 1; end
            repeat (4) @(posedge clk);
        end
    endtask

    initial begin
        repeat (4) @(posedge clk);
        rst_n = 1'b1;
        $display("PROTECTION reference implementation, q=%0d N=%0d", Q, N);
        run_case(0, 0,   0,    0);
        run_case(1, 1,   0,  128);
        run_case(2, 1,   1, 1980);
        run_case(3, 1,  37,    1);
        run_case(4, 1, 255, 1912);
        run_case(5, 1,  93, 7553);
        run_case(6, 1, 150, 5701);
        $display("PROTECTION  errors=%0d  %s", errors,
                 (errors == 0) ? "PASS" : "FAIL");
        $finish;
    end

    initial begin
        #4000000;
        $display("PROTECTION  TIMEOUT  errors=%0d  FAIL", errors + 1);
        $finish;
    end
endmodule
