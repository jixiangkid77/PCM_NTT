// ---------------------------------------------------------------------------
// stage_syndromes.v -- the syndromes of rtl/E26/checker_stream.v (three
// references) and rtl/E26/checker_stream4.v (four) for a stage of ML-KEM or ML-DSA
//
// The outputs of a stage of N points are y_i = sum_a x_a g_i^a with g_i = g0 w^i, w
// a primitive N-th root of unity and g0 = 1 for a cyclic stage. The reference
// g_i^(-r) gives N x_r. Both sides times g0^r:
//     s_r = sum_i w^(-r i) y_i - N g0^r x_r,
// so the recurrences are those of the cyclic transform and only the constants
// I0_CONST ... I3_CONST = -N g0^r mod Q of the starting values differ.
//
//   begin_t : the next sub-transform starts; x0.. are its first inputs
//   y_valid : one output coefficient, in descending index order
//   full    : N coefficients taken, the syndromes wait for the decision
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

module stream_syndromes #(
    parameter integer Q  = `Q_MODULUS,
    parameter integer W  = `Q_WIDTH,
    parameter integer N  = `N_POINTS,
    parameter integer NW = `N_WIDTH
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          begin_t,
    input  wire [W-1:0]  x0,
    input  wire [W-1:0]  x1,
    input  wire [W-1:0]  x2,
    input  wire          y_valid,
    input  wire [W-1:0]  y,
    input  wire          take,
    output reg           full,
    output wire [W-1:0]  d0,
    output wire [W-1:0]  d1,
    output wire [W-1:0]  d2
);
    reg  [W:0]  s0, s1, s2;
    reg  [NW:0] count;

    wire [W:0] v0, v1, v2;
    horner_step #(.Q(Q), .W(W), .C(`I0_CONST)) u_v0 (.a({1'b0, x0}), .y({W{1'b0}}), .r(v0));
    horner_step #(.Q(Q), .W(W), .C(`I1_CONST)) u_v1 (.a({1'b0, x1}), .y({W{1'b0}}), .r(v1));
    horner_step #(.Q(Q), .W(W), .C(`I2_CONST)) u_v2 (.a({1'b0, x2}), .y({W{1'b0}}), .r(v2));

    wire [W:0] n0, n1, n2;
    horner_step #(.Q(Q), .W(W), .C(1))         u_s0 (.a(s0), .y(y), .r(n0));
    horner_step #(.Q(Q), .W(W), .C(`W1_CONST)) u_s1 (.a(s1), .y(y), .r(n1));
    horner_step #(.Q(Q), .W(W), .C(`W2_CONST)) u_s2 (.a(s2), .y(y), .r(n2));

    reduce_partial #(.Q(Q), .W(W)) u_d0 (.a(s0), .r(d0));
    reduce_partial #(.Q(Q), .W(W)) u_d1 (.a(s1), .r(d1));
    reduce_partial #(.Q(Q), .W(W)) u_d2 (.a(s2), .r(d2));

    wire en = !rst_n || begin_t || y_valid || take;
    wire gclk;
    clock_gate u_cg (.clk(clk), .en(en), .gclk(gclk));

    always @(posedge gclk) begin
        if (!rst_n) begin
            s0 <= {(W+1){1'b0}}; s1 <= {(W+1){1'b0}}; s2 <= {(W+1){1'b0}};
            count <= {(NW+1){1'b0}}; full <= 1'b0;
        end else if (`GATED_EN(en)) begin
            if (take) full <= 1'b0;
            if (begin_t) begin
                s0 <= v0; s1 <= v1; s2 <= v2;
                count <= {(NW+1){1'b0}};
            end else if (y_valid) begin
                s0 <= n0; s1 <= n1; s2 <= n2;
                count <= count + 1'b1;
                if (count == N - 1) full <= 1'b1;
            end
        end
    end
endmodule

module stream_syndromes4 #(
    parameter integer Q  = `Q_MODULUS,
    parameter integer W  = `Q_WIDTH,
    parameter integer N  = `N_POINTS,
    parameter integer NW = `N_WIDTH
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          begin_t,
    input  wire [W-1:0]  x0,
    input  wire [W-1:0]  x1,
    input  wire [W-1:0]  x2,
    input  wire [W-1:0]  x3,
    input  wire          y_valid,
    input  wire [W-1:0]  y,
    input  wire          take,
    output reg           full,
    output wire [W-1:0]  d0,
    output wire [W-1:0]  d1,
    output wire [W-1:0]  d2,
    output wire [W-1:0]  d3
);
    reg  [W:0]  s0, s1, s2, s3;
    reg  [NW:0] count;

    wire [W:0] v0, v1, v2, v3;
    horner_step #(.Q(Q), .W(W), .C(`I0_CONST)) u_v0 (.a({1'b0, x0}), .y({W{1'b0}}), .r(v0));
    horner_step #(.Q(Q), .W(W), .C(`I1_CONST)) u_v1 (.a({1'b0, x1}), .y({W{1'b0}}), .r(v1));
    horner_step #(.Q(Q), .W(W), .C(`I2_CONST)) u_v2 (.a({1'b0, x2}), .y({W{1'b0}}), .r(v2));
    horner_step #(.Q(Q), .W(W), .C(`I3_CONST)) u_v3 (.a({1'b0, x3}), .y({W{1'b0}}), .r(v3));

    wire [W:0] n0, n1, n2, n3;
    horner_step #(.Q(Q), .W(W), .C(1))         u_s0 (.a(s0), .y(y), .r(n0));
    horner_step #(.Q(Q), .W(W), .C(`W1_CONST)) u_s1 (.a(s1), .y(y), .r(n1));
    horner_step #(.Q(Q), .W(W), .C(`W2_CONST)) u_s2 (.a(s2), .y(y), .r(n2));
    horner_step #(.Q(Q), .W(W), .C(`W3_CONST)) u_s3 (.a(s3), .y(y), .r(n3));

    reduce_partial #(.Q(Q), .W(W)) u_d0 (.a(s0), .r(d0));
    reduce_partial #(.Q(Q), .W(W)) u_d1 (.a(s1), .r(d1));
    reduce_partial #(.Q(Q), .W(W)) u_d2 (.a(s2), .r(d2));
    reduce_partial #(.Q(Q), .W(W)) u_d3 (.a(s3), .r(d3));

    wire en = !rst_n || begin_t || y_valid || take;
    wire gclk;
    clock_gate u_cg (.clk(clk), .en(en), .gclk(gclk));

    always @(posedge gclk) begin
        if (!rst_n) begin
            s0 <= {(W+1){1'b0}}; s1 <= {(W+1){1'b0}}; s2 <= {(W+1){1'b0}}; s3 <= {(W+1){1'b0}};
            count <= {(NW+1){1'b0}}; full <= 1'b0;
        end else if (`GATED_EN(en)) begin
            if (take) full <= 1'b0;
            if (begin_t) begin
                s0 <= v0; s1 <= v1; s2 <= v2; s3 <= v3;
                count <= {(NW+1){1'b0}};
            end else if (y_valid) begin
                s0 <= n0; s1 <= n1; s2 <= n2; s3 <= n3;
                count <= count + 1'b1;
                if (count == N - 1) full <= 1'b1;
            end
        end
    end
endmodule
