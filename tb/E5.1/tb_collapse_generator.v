// ---------------------------------------------------------------------------
// tb_collapse_generator.v -- the three syndromes of seven outputs. Two guards run with
// it: no accumulator is read before the last result is written back, and each
// one changes in its own phase only.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

module tb_collapse_generator;

    localparam integer N = `N_POINTS, W = `Q_WIDTH, Q = `Q_MODULUS, NW = `N_WIDTH;
    localparam integer NCASE = 7;

    reg clk = 1'b0, rst_n = 1'b0, enable = 1'b0;
    wire [NW:0]  index;
    wire         load, seed, clear, loc_start, busy;
    wire [2:0]   phase;
    wire [1:0]   ref_sel;
    wire [W-1:0] s0, s1, s2;

    reg [W-1:0] ymem [0:N-1];
    reg [W-1:0] xmem [0:3];
    reg [W-1:0] esyn [0:NCASE*3-1];

    wire [W-1:0] coef_in = ymem[index[NW-1:0]];
    wire [W-1:0] x_ref   = xmem[ref_sel];

    scheduler #(.N(N), .NW(NW)) u_s (
        .clk(clk), .rst_n(rst_n), .enable(enable), .phase(phase),
        .load(load), .seed(seed), .index(index), .ref_sel(ref_sel),
        .clear(clear), .loc_start(loc_start), .busy(busy));

    collapse_generator #(.Q(Q), .W(W)) DUT (
        .clk(clk), .rst_n(rst_n), .clear(clear), .phase(phase), .load(load),
        .coef_in(coef_in), .x_ref(x_ref), .ref_sel(ref_sel), .seed(seed),
        .s0(s0), .s1(s1), .s2(s2));

    always #5 clk = ~clk;

    integer stale;
    reg pend_add, pend_m1, pend_m2;
    always @(posedge clk) if (rst_n) begin

        if (DUT.add_v && phase == 3'd1) begin
            if (pend_add) stale = stale + 1;
            pend_add <= 1'b1;
        end else if (DUT.add_ov && DUT.dst_p1 == 2'd0) begin
            pend_add <= 1'b0;
        end

        if (DUT.m1_v) begin
            if (pend_m1) stale = stale + 1;
            pend_m1 <= 1'b1;
        end else if (DUT.add_ov && DUT.dst_p1 == 2'd1) begin
            pend_m1 <= 1'b0;
        end
        if (DUT.m2_v) begin
            if (pend_m2) stale = stale + 1;
            pend_m2 <= 1'b1;
        end else if (DUT.add_ov && DUT.dst_p1 == 2'd2) begin
            pend_m2 <= 1'b0;
        end
    end

    integer xphase;
    reg [W-1:0] s0_hold, s1_hold;
    reg [2:0] pph;
    always @(posedge clk) if (rst_n) begin
        pph <= phase;
        if (pph == 3'd1 && phase != 3'd1) s0_hold <= s0;
        if (pph == 3'd2 && phase != 3'd2) s1_hold <= s1;
        if (phase == 3'd2 && pph == 3'd2 && s0 !== s0_hold) xphase = xphase + 1;
        if (phase == 3'd3 && pph == 3'd3 && s1 !== s1_hold) xphase = xphase + 1;
    end

    integer errors, c, t0, cyc;
    always @(posedge clk) if (rst_n) cyc <= cyc + 1;

    reg [200*8-1:0] yf, xf;

    task run_case;
        input integer id;
        begin
            $sformat(yf, "%s/case%0d_y.hex", `VECDIR, id);
            $sformat(xf, "%s/case%0d_x.hex", `VECDIR, id);
            $readmemh(yf, ymem);
            $readmemh(xf, xmem);
            pend_add = 0; pend_m1 = 0; pend_m2 = 0;
            @(negedge clk); enable = 1'b1; t0 = cyc;
            @(negedge clk); enable = 1'b0;
            wait (loc_start == 1'b1);
            repeat (2) @(posedge clk);
            $display("  case%0d  s0=%5d s1=%5d s2=%5d   expect %5d %5d %5d   cycles=%0d",
                     id, s0, s1, s2, esyn[id*3], esyn[id*3+1], esyn[id*3+2],
                     cyc - t0);
            if (s0 !== esyn[id*3] || s1 !== esyn[id*3+1] || s2 !== esyn[id*3+2])
                begin $display("    MISMATCH"); errors = errors + 1; end
            repeat (4) @(posedge clk);
        end
    endtask

    initial begin
        $readmemh({`VECDIR, "/expected_syn.hex"}, esyn);
        errors = 0; stale = 0; xphase = 0; cyc = 0;
        repeat (4) @(posedge clk);
        rst_n = 1'b1;
        $display("COLLAPSE GENERATOR regression, q=%0d N=%0d", Q, N);
        for (c = 0; c < NCASE; c = c + 1) run_case(c);
        $display("  guards: stale-read=%0d  cross-phase=%0d", stale, xphase);
        if (stale != 0 || xphase != 0) errors = errors + 1;
        $display("COLLAPSE  errors=%0d  %s", errors,
                 (errors == 0) ? "PASS" : "FAIL");
        $finish;
    end

    initial begin
        #20000000;
        $display("COLLAPSE  TIMEOUT  FAIL");
        $finish;
    end
endmodule
