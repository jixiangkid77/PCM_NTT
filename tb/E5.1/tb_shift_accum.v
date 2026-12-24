// ---------------------------------------------------------------------------
// tb_shift_accum.v -- shift_accum on 4096 vectors, cleared every GROUP elements;
// modes as in tb_modadd.v.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps
`include "params.vh"

module tb_shift_accum;

    localparam integer PW    = `VEC_PW;
    localparam integer AW    = `VEC_AW;
    localparam integer SW    = `VEC_SW;
    localparam integer N     = `VEC_N;
    localparam integer GROUP = `VEC_GROUP;

    reg               clk = 1'b0;
    reg               rst_n = 1'b0;
    reg               clr = 1'b0;
    reg               in_valid = 1'b0;
    reg  [PW-1:0]     p = {PW{1'b0}};
    reg  [SW-1:0]     sh = {SW{1'b0}};
    wire [AW-1:0]     acc;

`ifdef GATE_LEVEL
    shift_accum DUT (
        .clk(clk), .rst_n(rst_n), .clr(clr), .in_valid(in_valid),
        .p(p), .sh(sh), .acc(acc)
    );
`else
    shift_accum #(.PW(PW), .AW(AW), .SW(SW)) DUT (
        .clk(clk), .rst_n(rst_n), .clr(clr), .in_valid(in_valid),
        .p(p), .sh(sh), .acc(acc)
    );
`endif

    always #5 clk = ~clk;

`ifdef IDLE_MODE
    localparam ACTIVE = 1'b0;
    initial begin
        repeat (N + 20) @(posedge clk);
        $display("%s  IDLE reference run, %0d cycles", "SHIFTACC", N);
        $finish;
    end
`else
    localparam ACTIVE = 1'b1;
`endif

    reg [PW-1:0] vp   [0:N-1];
    reg [SW-1:0] vsh  [0:N-1];
    reg [AW-1:0] vacc [0:N-1];

    integer in_i   = 0;
    integer chk_i  = 0;
    integer errors = 0;
    reg     in_valid_d = 1'b0;

    initial begin
        $readmemh(`F_SA_P,   vp);
        $readmemh(`F_SA_SH,  vsh);
        $readmemh(`F_SA_ACC, vacc);
`ifdef DUMP_VCD
        $dumpfile(`VCD_FILE);
        $dumpvars(0, tb_shift_accum.DUT);
`endif
        repeat (4) @(posedge clk);
        rst_n = 1'b1;
    end

    always @(posedge clk) begin
        if (ACTIVE && rst_n && in_i < N) begin
            p        <= vp[in_i];
            sh       <= vsh[in_i];
            clr      <= ((in_i % GROUP) == 0);
            in_valid <= 1'b1;
            in_i     <= in_i + 1;
        end else begin
            in_valid <= 1'b0;
            clr      <= 1'b0;
        end
    end

    always @(posedge clk) begin
        in_valid_d <= in_valid;
        if (rst_n && in_valid_d) begin
            if (acc !== vacc[chk_i]) begin
                if (errors < 10)
                    $display("MISMATCH sa i=%0d  got=%h  exp=%h",
                             chk_i, acc, vacc[chk_i]);
                errors <= errors + 1;
            end
            chk_i <= chk_i + 1;
            if (chk_i == N - 1) begin
                #1;
                $display("SHIFTACC  checked=%0d  errors=%0d  %s",
                         N, errors, (errors == 0) ? "PASS" : "FAIL");
                $finish;
            end
        end
    end

    initial begin
        #(20 * (N + 200));
        $display("SHIFTACC  TIMEOUT  chk_i=%0d", chk_i);
        $finish;
    end

endmodule
