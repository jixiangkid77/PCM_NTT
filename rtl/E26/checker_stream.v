// ---------------------------------------------------------------------------
// checker_stream.v -- check of an N-point transform while its outputs stream
// out, one coefficient per cycle at most
//
// The three syndromes are accumulated side by side in one pass over the outputs,
// which arrive in descending index order:
//     s0 <- s0 + y,   s1 <- s1 * w1 + y,   s2 <- s2 * w2 + y,
// with w_r = omega^(-r). The reference side enters as the starting value: a
// Horner recurrence over N steps multiplies its start by w_r^N = 1, so starting
// from -N * x_r leaves s_r - N * x_r after the last coefficient, and no
// subtraction is needed at the end.
//
// The decision then works on the three syndromes alone:
//     all three zero                    -> clean
//     s0 = 0, another nonzero           -> rejected
//     s0 * s2 != s1^2                   -> rejected: not one wrong coefficient
//     t = s1 / s0 not a power w1^i      -> rejected
//     otherwise                         -> corrected at i, value s0
// For one wrong coefficient e at i, s_r = e * w1^(r i), so s0 * s2 = s1^2. The
// product test therefore takes the place of the last test of the locator of
// rtl/E21.1/protection.v (s2 == s0 * w1^(2 i)) and stops almost every rejected output after
// two multiplications, before the inverse and the search.
//
// The decision unit holds its own copy of the syndromes, so the next transform
// streams in while it works; ready drops only when a finished transform waits
// for a decision unit that is still busy.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef Q_MODULUS
  `define Q_MODULUS 7681
  `define Q_WIDTH   13
`endif
`ifndef N_POINTS
  `define N_POINTS 256
  `define N_WIDTH  8
`endif
`ifndef W1_CONST
  `define W1_CONST 5653    // omega^(-1) mod 7681, omega = 5685
  `define W2_CONST 3449    // omega^(-2)
`endif
`ifndef TAB_INV
  `define TAB_INV "rtl/E5.1/tab_inv.hex"
`endif

// ===========================================================================
// stream_syndromes
//   begin_t : the next transform starts; x0..x2 are its first three inputs
//   y_valid : one output coefficient, in descending index order
//   full    : N coefficients taken, the syndromes wait for the decision unit
// ===========================================================================
module stream_syndromes #(
    parameter integer Q  = `Q_MODULUS,
    parameter integer W  = `Q_WIDTH,
    parameter integer N  = `N_POINTS,
    parameter integer NW = `N_WIDTH,
    parameter integer W1 = `W1_CONST,
    parameter integer W2 = `W2_CONST
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          begin_t,
    input  wire [W-1:0]  x0,
    input  wire [W-1:0]  x1,
    input  wire [W-1:0]  x2,
    input  wire          y_valid,
    input  wire [W-1:0]  y,
    input  wire          take,        // the decision unit takes the syndromes
    output reg           full,
    output wire [W-1:0]  d0,
    output wire [W-1:0]  d1,
    output wire [W-1:0]  d2
);
    reg  [W:0]  s0, s1, s2;
    reg  [NW:0] count;

    // starting values -N * x_r mod Q, below 2^(W+1)
    wire [W:0] v0, v1, v2;
    horner_step #(.Q(Q), .W(W), .C(Q - N)) u_v0 (.a({1'b0, x0}), .y({W{1'b0}}), .r(v0));
    horner_step #(.Q(Q), .W(W), .C(Q - N)) u_v1 (.a({1'b0, x1}), .y({W{1'b0}}), .r(v1));
    horner_step #(.Q(Q), .W(W), .C(Q - N)) u_v2 (.a({1'b0, x2}), .y({W{1'b0}}), .r(v2));

    // one step of each recurrence
    wire [W:0] n0, n1, n2;
    horner_step #(.Q(Q), .W(W), .C(1))  u_s0 (.a(s0), .y(y), .r(n0));
    horner_step #(.Q(Q), .W(W), .C(W1)) u_s1 (.a(s1), .y(y), .r(n1));
    horner_step #(.Q(Q), .W(W), .C(W2)) u_s2 (.a(s2), .y(y), .r(n2));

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

// ===========================================================================
// decide -- the decision from three syndromes in [0, Q)
// The inverse is by exponentiation to q-2 on the general multiplier, as in the
// locator of rtl/E21.1/protection.v; it runs only when the product test passes.
// ===========================================================================
module decide #(
    parameter integer Q  = `Q_MODULUS,
    parameter integer W  = `Q_WIDTH,
    parameter integer N  = `N_POINTS,
    parameter integer NW = `N_WIDTH
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          start,
    input  wire [W-1:0]  s0,
    input  wire [W-1:0]  s1,
    input  wire [W-1:0]  s2,
    output wire          idle,
    output reg  [NW-1:0] location,
    output reg  [W-1:0]  repair_value,
    output reg           corrected,
    output reg           reject,
    output reg           clean,
    output reg           valid
);
    reg [W-1:0] tab_inv [0:N-1];      // omega^(-i)
    initial $readmemh(`TAB_INV, tab_inv);

    // the general multiplier gives its result four cycles after the launch
    localparam integer II_DEP = 4;
    localparam integer EXPO   = Q - 2;

    localparam [3:0] IDLE=4'd0, CHECK=4'd1, PT_B=4'd2, PT_WAIT=4'd3, PT_CMP=4'd4,
                     SQ_LAUNCH=4'd5, MU_LAUNCH=4'd6, MU_WAIT=4'd7, SQ_WAIT=4'd8,
                     RT_LAUNCH=4'd9, RT_WAIT=4'd10, SEARCH=4'd11;

    reg [3:0]    st;
    reg [W-1:0]  t0, t1, t2;          // own copy of the syndromes
    reg [W-1:0]  acc, base, ratio, p02;
    reg [4:0]    bit_i;
    reg [NW-1:0] idx;
    reg [2:0]    wait_c;

    reg  [W-1:0] mm_a, mm_b;
    reg          mm_v;
    wire [W-1:0] mm_r;
    wire         mm_ov;

    assign idle = (st == IDLE);

    wire en = !rst_n || start || !idle || valid;
    wire gclk;
    clock_gate u_cg (.clk(clk), .en(en), .gclk(gclk));

    modmul_barrett #(.Q(Q), .W(W)) u_mm (
        .clk(gclk), .rst_n(rst_n), .in_valid(mm_v),
        .a(mm_a), .b(mm_b), .r(mm_r), .out_valid(mm_ov));

    always @(posedge gclk) begin
        if (!rst_n) begin
            st <= IDLE; valid <= 1'b0; corrected <= 1'b0; reject <= 1'b0;
            clean <= 1'b0; location <= {NW{1'b0}}; repair_value <= {W{1'b0}};
            t0 <= {W{1'b0}}; t1 <= {W{1'b0}}; t2 <= {W{1'b0}};
            mm_a <= {W{1'b0}}; mm_b <= {W{1'b0}}; mm_v <= 1'b0;
            acc <= {W{1'b0}}; base <= {W{1'b0}}; ratio <= {W{1'b0}}; p02 <= {W{1'b0}};
            bit_i <= 5'd0; idx <= {NW{1'b0}}; wait_c <= 3'd0;
        end else if (`GATED_EN(en)) begin
            valid <= 1'b0; mm_v <= 1'b0;
            case (st)
            IDLE: begin
                if (start) begin
                    t0 <= s0; t1 <= s1; t2 <= s2;
                    corrected <= 1'b0; reject <= 1'b0; clean <= 1'b0;
                    st <= CHECK;
                end
            end

            CHECK: begin
                if (t0 == {W{1'b0}}) begin
                    clean  <= (t1 == {W{1'b0}}) && (t2 == {W{1'b0}});
                    reject <= (t1 != {W{1'b0}}) || (t2 != {W{1'b0}});
                    valid  <= 1'b1; st <= IDLE;
                end else begin
                    mm_a <= t0; mm_b <= t2; mm_v <= 1'b1;   // s0 * s2
                    st <= PT_B;
                end
            end
            PT_B: begin
                mm_a <= t1; mm_b <= t1; mm_v <= 1'b1;       // s1 * s1
                wait_c <= II_DEP - 2; st <= PT_WAIT;
            end
            PT_WAIT: begin                                  // s0 * s2 is ready
                if (wait_c == 0) begin p02 <= mm_r; st <= PT_CMP; end
                else wait_c <= wait_c - 3'd1;
            end
            PT_CMP: begin                                   // s1 * s1 is ready
                if (mm_r != p02) begin
                    reject <= 1'b1; valid <= 1'b1; st <= IDLE;
                end else begin
                    acc <= {{(W-1){1'b0}}, 1'b1}; base <= t0; bit_i <= 5'd0;
                    st <= EXPO[0] ? MU_LAUNCH : SQ_LAUNCH;
                end
            end

            // acc <- acc * base where the exponent bit is set
            MU_LAUNCH: begin
                mm_a <= acc; mm_b <= base; mm_v <= 1'b1;
                wait_c <= II_DEP - 1; st <= MU_WAIT;
            end
            MU_WAIT: begin
                if (wait_c == 0) begin
                    acc <= mm_r;
                    st <= (bit_i == W - 1) ? RT_LAUNCH : SQ_LAUNCH;
                end else wait_c <= wait_c - 3'd1;
            end
            // base <- base * base; the square after the last bit is not needed
            SQ_LAUNCH: begin
                mm_a <= base; mm_b <= base; mm_v <= 1'b1;
                wait_c <= II_DEP - 1; st <= SQ_WAIT;
            end
            SQ_WAIT: begin
                if (wait_c == 0) begin
                    base  <= mm_r;
                    bit_i <= bit_i + 5'd1;
                    if (EXPO[bit_i + 1]) st <= MU_LAUNCH;
                    else if (bit_i + 1 == W - 1) st <= RT_LAUNCH;
                    else st <= SQ_LAUNCH;
                end else wait_c <= wait_c - 3'd1;
            end

            // ratio <- s1 * s0^-1
            RT_LAUNCH: begin
                mm_a <= t1; mm_b <= acc; mm_v <= 1'b1;
                wait_c <= II_DEP - 1; st <= RT_WAIT;
            end
            RT_WAIT: begin
                if (wait_c == 0) begin
                    ratio <= mm_r; idx <= {NW{1'b0}}; st <= SEARCH;
                end else wait_c <= wait_c - 3'd1;
            end

            // one table entry per cycle
            SEARCH: begin
                if (tab_inv[idx] == ratio) begin
                    corrected <= 1'b1; location <= idx; repair_value <= t0;
                    valid <= 1'b1; st <= IDLE;
                end else if (idx == N - 1) begin
                    reject <= 1'b1; valid <= 1'b1; st <= IDLE;
                end else idx <= idx + 1'b1;
            end

            default: st <= IDLE;
            endcase
        end
    end
endmodule

// ===========================================================================
// checker_top
// ===========================================================================
module checker_top #(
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
    output wire          ready,
    output wire          valid,
    output wire          clean,
    output wire          corrected,
    output wire          reject,
    output wire [NW-1:0] location,
    output wire [W-1:0]  repair_value
);
    wire          full, idle;
    wire [W-1:0]  d0, d1, d2;
    wire          take = full && idle;

    // a new transform may begin unless the last one still waits for a decision
    assign ready = !full || idle;

    stream_syndromes #(.Q(Q), .W(W), .N(N), .NW(NW)) u_stream (
        .clk(clk), .rst_n(rst_n), .begin_t(begin_t), .x0(x0), .x1(x1), .x2(x2),
        .y_valid(y_valid), .y(y), .take(take), .full(full), .d0(d0), .d1(d1), .d2(d2));

    decide #(.Q(Q), .W(W), .N(N), .NW(NW)) u_decide (
        .clk(clk), .rst_n(rst_n), .start(take), .s0(d0), .s1(d1), .s2(d2),
        .idle(idle), .location(location), .repair_value(repair_value),
        .corrected(corrected), .reject(reject), .clean(clean), .valid(valid));
endmodule
