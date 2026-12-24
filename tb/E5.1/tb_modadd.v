// ---------------------------------------------------------------------------
// tb_modadd.v -- modadd on 4096 vectors; IDLE_MODE keeps the clock running with
// the inputs held, GATE_LEVEL takes the netlist, DUMP_VCD writes the activity.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps
`include "params.vh"

module tb_modadd;

    localparam integer Q = `VEC_Q;
    localparam integer W = `VEC_W;
    localparam integer N = `VEC_N;

    reg              clk = 1'b0;
    reg              rst_n = 1'b0;
    reg              in_valid = 1'b0;
    reg  [W-1:0]     a = {W{1'b0}};
    reg  [W-1:0]     b = {W{1'b0}};
    wire [W-1:0]     r;
    wire             out_valid;

`ifdef GATE_LEVEL
    modadd DUT (
        .clk(clk), .rst_n(rst_n), .in_valid(in_valid),
        .a(a), .b(b), .r(r), .out_valid(out_valid)
    );
`else
    modadd #(.Q(Q), .W(W)) DUT (
        .clk(clk), .rst_n(rst_n), .in_valid(in_valid),
        .a(a), .b(b), .r(r), .out_valid(out_valid)
    );
`endif

    always #5 clk = ~clk;

`ifdef IDLE_MODE
    localparam ACTIVE = 1'b0;
    initial begin
        repeat (N + 20) @(posedge clk);
        $display("%s  IDLE reference run, %0d cycles", "MODADD", N);
        $finish;
    end
`else
    localparam ACTIVE = 1'b1;
`endif

    reg [W-1:0] va [0:N-1];
    reg [W-1:0] vb [0:N-1];
    reg [W-1:0] vr [0:N-1];

    integer in_i  = 0;
    integer out_i = 0;
    integer errors = 0;

    initial begin
        $readmemh(`F_MODADD_A, va);
        $readmemh(`F_MODADD_B, vb);
        $readmemh(`F_MODADD_R, vr);
`ifdef DUMP_VCD
        $dumpfile(`VCD_FILE);
        $dumpvars(0, tb_modadd.DUT);
`endif
        repeat (4) @(posedge clk);
        rst_n = 1'b1;
    end

    always @(posedge clk) begin
        if (ACTIVE && rst_n && in_i < N) begin
            a        <= va[in_i];
            b        <= vb[in_i];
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
                    $display("MISMATCH modadd i=%0d  got=%0d  exp=%0d",
                             out_i, r, vr[out_i]);
                errors <= errors + 1;
            end
            out_i <= out_i + 1;
            if (out_i == N - 1) begin
                #1;
                $display("MODADD  q=%0d  checked=%0d  errors=%0d  %s",
                         Q, N, errors, (errors == 0) ? "PASS" : "FAIL");
                $finish;
            end
        end
    end

    initial begin
        #(20 * (N + 100));
        $display("MODADD  TIMEOUT  out_i=%0d", out_i);
        $finish;
    end

endmodule
