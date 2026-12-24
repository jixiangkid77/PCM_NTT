// ---------------------------------------------------------------------------
// tb_modmul_const.v -- modmul_const on 4096 vectors. The constant is C_CONST; MC_SECOND
// and MC_THIRD select the vectors of the second and third constant. Modes as in
// tb_modadd.v.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps
`include "params.vh"

module tb_modmul_const;

    localparam integer Q = `VEC_Q;
    localparam integer W = `VEC_W;
    localparam integer N = `VEC_N;

    reg              clk = 1'b0;
    reg              rst_n = 1'b0;
    reg              in_valid = 1'b0;
    reg  [W-1:0]     a = {W{1'b0}};
    wire [W-1:0]     r;
    wire             out_valid;

`ifdef GATE_LEVEL
    modmul_const DUT (
        .clk(clk), .rst_n(rst_n), .in_valid(in_valid),
        .a(a), .r(r), .out_valid(out_valid)
    );
`else
    modmul_const #(.Q(Q), .W(W), .C(`C_CONST)) DUT (
        .clk(clk), .rst_n(rst_n), .in_valid(in_valid),
        .a(a), .r(r), .out_valid(out_valid)
    );
`endif

    always #5 clk = ~clk;

`ifdef IDLE_MODE
    localparam ACTIVE = 1'b0;
    initial begin
        repeat (N + 20) @(posedge clk);
        $display("%s  IDLE reference run, %0d cycles", "MCONST", N);
        $finish;
    end
`else
    localparam ACTIVE = 1'b1;
`endif

    reg [W-1:0] va [0:N-1];
    reg [W-1:0] vr [0:N-1];

    integer in_i  = 0;
    integer out_i = 0;
    integer errors = 0;

    initial begin
`ifdef MC_THIRD
        $readmemh(`F_MCONST3_A, va);
        $readmemh(`F_MCONST3_R, vr);
`elsif MC_SECOND
        $readmemh(`F_MCONST2_A, va);
        $readmemh(`F_MCONST2_R, vr);
`else
        $readmemh(`F_MCONST1_A, va);
        $readmemh(`F_MCONST1_R, vr);
`endif
`ifdef DUMP_VCD
        $dumpfile(`VCD_FILE);
        $dumpvars(0, tb_modmul_const.DUT);
`endif
        repeat (4) @(posedge clk);
        rst_n = 1'b1;
    end

    always @(posedge clk) begin
        if (ACTIVE && rst_n && in_i < N) begin
            a        <= va[in_i];
            in_valid <= 1'b1;
            in_i     <= in_i + 1;
        end else begin
            in_valid <= 1'b0;
        end
    end

    always @(posedge clk) begin
        if (rst_n && out_valid) begin
            if (r !== vr[out_i]) begin
                if (errors < 10)
                    $display("MISMATCH mconst i=%0d  a=%0d  got=%0d  exp=%0d",
                             out_i, va[out_i], r, vr[out_i]);
                errors <= errors + 1;
            end
            out_i <= out_i + 1;
            if (out_i == N - 1) begin
                #1;
                $display("MCONST  q=%0d  c=%0d  checked=%0d  errors=%0d  %s",
                         Q, `C_CONST, out_i + 1, errors,
                         (errors == 0) ? "PASS" : "FAIL");
                $finish;
            end
        end
    end

endmodule
