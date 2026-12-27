// ---------------------------------------------------------------------------
// checker_stream4.v -- rtl/E26/checker_stream4.v without the pairs of equal errors
// half a turn apart (rule 7)
//
// Two equal values at i and i + N/2 have locators z and -z, so s1 = s3 = 0 with
// s0 and s2 nonzero, and no other pair gives that. An input line that fails in one
// slice can give the same syndromes with many wrong coefficients. The only change
// is in the state CHECK of decide4: s1 = s3 = 0 decides at once, clean when s0
// and s2 are 0 too and rejected otherwise. E26 rejects the other syndromes with
// s1 = s3 = 0 as well, later: a single error has s1 nonzero.
//
// The syndromes s0..s3 are accumulated as in checker_stream.v, with a fourth
// recurrence s3 <- s3 * w3 + y, w3 = omega^(-3), started from -N * x3.
//
// The decision (rule 7 of E27.2; rule 5 of E27 without its second line):
//   all four syndromes zero                         -> clean
//   s1 = s3 = 0, s0 or s2 not                       -> rejected
//   s0 != 0, s0 s2 = s1^2 and s1 s3 = s2^2          -> one error: t = s1 / s0
//       searched among the omega^(-i); found at i    -> corrected (i, s0)
//       not found                                     -> rejected
//   otherwise, with D = s0 s2 - s1^2:
//       D = 0                                         -> rejected
//       sigma1 = (s0 s3 - s1 s2) / D, sigma2 = (s1 s3 - s2^2) / D; the roots of
//       x^2 - sigma1 x + sigma2 searched among the omega^(-j), one per cycle:
//       other than two roots                          -> rejected
//       roots z_i, z_j (i < j): a = (s1 - z_j s0) / (z_i - z_j), b = s0 - a;
//       a, b both in the alphabet (neither is 0)   -> corrected (i, a), (j, b)
//       otherwise                                     -> rejected
// For two errors a, b at i, j, s_r = a z_i^r + b z_j^r, so D = -a b (z_i - z_j)^2
// is nonzero, and z_i, z_j are the roots of x^2 - (z_i + z_j) x + z_i z_j.
//
// The alphabet is {+-2^k mod Q, k = 0..KMAX}: for 2-bit cells and 1-bit input
// digits KMAX = 24, the largest exponent 2 s + d of a converter decision.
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
`ifndef W3_CONST
  `define W3_CONST 2819    // omega^(-3)
`endif
`ifndef TAB_INV
  `define TAB_INV "rtl/E5.1/tab_inv.hex"
`endif
`ifndef TAB_G
  `define TAB_G "rtl/E5.1/tab_g.hex"
`endif

// ===========================================================================
// stream_syndromes4 -- as stream_syndromes, with four recurrences
// ===========================================================================
module stream_syndromes4 #(
    parameter integer Q  = `Q_MODULUS,
    parameter integer W  = `Q_WIDTH,
    parameter integer N  = `N_POINTS,
    parameter integer NW = `N_WIDTH,
    parameter integer W1 = `W1_CONST,
    parameter integer W2 = `W2_CONST,
    parameter integer W3 = `W3_CONST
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
    horner_step #(.Q(Q), .W(W), .C(Q - N)) u_v0 (.a({1'b0, x0}), .y({W{1'b0}}), .r(v0));
    horner_step #(.Q(Q), .W(W), .C(Q - N)) u_v1 (.a({1'b0, x1}), .y({W{1'b0}}), .r(v1));
    horner_step #(.Q(Q), .W(W), .C(Q - N)) u_v2 (.a({1'b0, x2}), .y({W{1'b0}}), .r(v2));
    horner_step #(.Q(Q), .W(W), .C(Q - N)) u_v3 (.a({1'b0, x3}), .y({W{1'b0}}), .r(v3));

    wire [W:0] n0, n1, n2, n3;
    horner_step #(.Q(Q), .W(W), .C(1))  u_s0 (.a(s0), .y(y), .r(n0));
    horner_step #(.Q(Q), .W(W), .C(W1)) u_s1 (.a(s1), .y(y), .r(n1));
    horner_step #(.Q(Q), .W(W), .C(W2)) u_s2 (.a(s2), .y(y), .r(n2));
    horner_step #(.Q(Q), .W(W), .C(W3)) u_s3 (.a(s3), .y(y), .r(n3));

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

// ===========================================================================
// decide4 -- the decision from four syndromes in [0, Q)
// ===========================================================================
module decide4 #(
    parameter integer Q    = `Q_MODULUS,
    parameter integer W    = `Q_WIDTH,
    parameter integer N    = `N_POINTS,
    parameter integer NW   = `N_WIDTH,
    parameter integer KMAX = 24
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          start,
    input  wire [W-1:0]  s0,
    input  wire [W-1:0]  s1,
    input  wire [W-1:0]  s2,
    input  wire [W-1:0]  s3,
    output wire          idle,
    output reg  [NW-1:0] location,       // first (or only) corrected coordinate
    output reg  [W-1:0]  repair_value,
    output reg  [NW-1:0] location2,      // second coordinate when two
    output reg  [W-1:0]  repair_value2,
    output reg           two,
    output reg           corrected,
    output reg           reject,
    output reg           clean,
    output reg           valid
);
    reg [W-1:0] tab_inv [0:N-1];      // omega^(-i)
    reg [W-1:0] tab_g   [0:N-1];      // omega^(-2i)
    initial begin
        $readmemh(`TAB_INV, tab_inv);
        $readmemh(`TAB_G,   tab_g);
    end

    // a value of the alphabet: +-2^k mod Q for k = 0..KMAX
    function in_alphabet;
        input [W-1:0] v;
        integer k, p;
        begin
            in_alphabet = 1'b0;
            p = 1;
            for (k = 0; k <= KMAX; k = k + 1) begin
                if (v == p[W-1:0] || v == Q - p) in_alphabet = 1'b1;
                p = (p * 2) % Q;
            end
        end
    endfunction

    function [W-1:0] sub_q;               // (a - b) mod Q
        input [W-1:0] a, b;
        begin
            sub_q = (a >= b) ? a - b : a + Q - b;
        end
    endfunction

    localparam integer EXPO = Q - 2;
    localparam [4:0] IDLE=5'd0, CHECK=5'd1, PROD=5'd2, DECIDE=5'd4,
                     SQ_LAUNCH=5'd5, MU_LAUNCH=5'd6, MU_WAIT=5'd7, SQ_WAIT=5'd8,
                     RT_LAUNCH=5'd9, RT_WAIT=5'd10, SEARCH=5'd11,
                     SG_LAUNCH=5'd12, SG_WAIT=5'd13, ROOTS=5'd14, ROOTS_END=5'd15,
                     ZT_WAIT=5'd17, VAL_LAUNCH=5'd18, VAL_WAIT=5'd19, VAL_CHECK=5'd20, PRE=5'd21;
    localparam [1:0] TO_SINGLE = 2'd0, TO_SIGMA = 2'd1, TO_VALUE = 2'd2;

    reg [4:0]    st;
    reg [1:0]    ret;                 // where the inverse returns to
    reg [W-1:0]  t0, t1, t2, t3;
    reg [W-1:0]  p02, p11, p13, p22, p03, p12;
    reg [W-1:0]  acc, base, ratio, sg1, zt0, va, vb, dt;
    reg          one;                 // one error: s0 != 0, s0 s2 = s1^2, s1 s3 = s2^2
    reg [4:0]    bit_i;
    reg [NW-1:0] idx, root_i, root_j;
    reg [1:0]    roots;
    reg [3:0]    kp;                  // launch and read count of the six products
    reg [2:0]    k3;                  // count of the two products of sigma
    reg [2:0]    wait_c;
    // root search pipeline: index of the omega^(-j) in flight; the test is registered at stage 5
    reg [NW-1:0] jd [1:5];
    reg [5:1]    jv;
    reg          rt;                  // the product of stage 4 was a root
    reg [W-1:0]  nsg2;                // -sigma2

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

    // root test of the product in flight: z^2 - sigma1 z + sigma2 = 0
    wire [W-1:0] zz    = tab_g[jd[4]];
    wire         root  = (sub_q(zz, mm_r) == nsg2);
    wire [W-1:0] zi    = tab_inv[root_i];
    wire [W-1:0] zj    = tab_inv[root_j];

    integer k;
    always @(posedge gclk) begin
        if (!rst_n) begin
            st <= IDLE; ret <= TO_SINGLE; valid <= 1'b0; corrected <= 1'b0; reject <= 1'b0;
            clean <= 1'b0; two <= 1'b0; location <= {NW{1'b0}}; repair_value <= {W{1'b0}};
            location2 <= {NW{1'b0}}; repair_value2 <= {W{1'b0}};
            t0 <= 0; t1 <= 0; t2 <= 0; t3 <= 0;
            p02 <= 0; p11 <= 0; p13 <= 0; p22 <= 0; p03 <= 0; p12 <= 0;
            acc <= 0; base <= 0; ratio <= 0; sg1 <= 0; zt0 <= 0; va <= 0; vb <= 0;
            dt <= 0; one <= 1'b0;
            mm_a <= 0; mm_b <= 0; mm_v <= 1'b0;
            bit_i <= 0; idx <= 0; root_i <= 0; root_j <= 0; roots <= 0; kp <= 0; k3 <= 0; wait_c <= 0;
            jv <= 5'd0; rt <= 1'b0; nsg2 <= 0;
            for (k = 1; k <= 5; k = k + 1) jd[k] <= {NW{1'b0}};
        end else if (`GATED_EN(en)) begin
            valid <= 1'b0; mm_v <= 1'b0;
            jv <= {jv[4:1], 1'b0};
            for (k = 2; k <= 5; k = k + 1) jd[k] <= jd[k-1];
            rt <= root;
            case (st)
            IDLE: begin
                if (start) begin
                    t0 <= s0; t1 <= s1; t2 <= s2; t3 <= s3;
                    corrected <= 1'b0; reject <= 1'b0; clean <= 1'b0; two <= 1'b0;
                    st <= CHECK;
                end
            end

            CHECK: begin
                if (t1 == 0 && t3 == 0) begin
                    clean <= (t0 == 0 && t2 == 0); reject <= !(t0 == 0 && t2 == 0);
                    valid <= 1'b1; st <= IDLE;
                end else begin
                    kp <= 4'd0; st <= PROD;
                end
            end
            // six products launched back to back, s0 s2, s1 s1, s1 s3, s2 s2, s0 s3, s1 s2,
            // each read four cycles after its launch
            PROD: begin
                if (kp < 4'd6) begin
                    case (kp)
                        4'd0: begin mm_a <= t0; mm_b <= t2; end
                        4'd1: begin mm_a <= t1; mm_b <= t1; end
                        4'd2: begin mm_a <= t1; mm_b <= t3; end
                        4'd3: begin mm_a <= t2; mm_b <= t2; end
                        4'd4: begin mm_a <= t0; mm_b <= t3; end
                        default: begin mm_a <= t1; mm_b <= t2; end
                    endcase
                    mm_v <= 1'b1;
                end
                case (kp)
                    4'd4: p02 <= mm_r;
                    4'd5: p11 <= mm_r;
                    4'd6: p13 <= mm_r;
                    4'd7: p22 <= mm_r;
                    4'd8: p03 <= mm_r;
                    4'd9: p12 <= mm_r;
                    default: ;
                endcase
                if (kp == 4'd9) st <= PRE;
                kp <= kp + 4'd1;
            end
            // D = s0 s2 - s1^2 and the test of one error, registered before they steer
            PRE: begin
                dt  <= sub_q(p02, p11);
                one <= (t0 != 0) && (p02 == p11) && (p13 == p22);
                st  <= DECIDE;
            end

            DECIDE: begin
                if (one) begin
                    acc <= 1; base <= t0; bit_i <= 0; ret <= TO_SINGLE;
                    st <= EXPO[0] ? MU_LAUNCH : SQ_LAUNCH;
                end else if (dt == 0) begin
                    reject <= 1'b1; valid <= 1'b1; st <= IDLE;
                end else begin
                    acc <= 1; base <= dt; bit_i <= 0; ret <= TO_SIGMA;
                    st <= EXPO[0] ? MU_LAUNCH : SQ_LAUNCH;
                end
            end

            // acc <- base^(q-2), as in decide
            MU_LAUNCH: begin
                mm_a <= acc; mm_b <= base; mm_v <= 1'b1;
                wait_c <= 3'd3; st <= MU_WAIT;
            end
            MU_WAIT: begin
                if (wait_c == 0) begin
                    acc <= mm_r;
                    if (bit_i == W - 1)
                        st <= (ret == TO_SINGLE) ? RT_LAUNCH : (ret == TO_SIGMA) ? SG_LAUNCH : VAL_LAUNCH;
                    else st <= SQ_LAUNCH;
                end else wait_c <= wait_c - 3'd1;
            end
            SQ_LAUNCH: begin
                mm_a <= base; mm_b <= base; mm_v <= 1'b1;
                wait_c <= 3'd3; st <= SQ_WAIT;
            end
            SQ_WAIT: begin
                if (wait_c == 0) begin
                    base  <= mm_r;
                    bit_i <= bit_i + 5'd1;
                    if (EXPO[bit_i + 1]) st <= MU_LAUNCH;
                    else if (bit_i + 1 == W - 1)
                        st <= (ret == TO_SINGLE) ? RT_LAUNCH : (ret == TO_SIGMA) ? SG_LAUNCH : VAL_LAUNCH;
                    else st <= SQ_LAUNCH;
                end else wait_c <= wait_c - 3'd1;
            end

            // ---- one error: ratio s1 / s0 and the search -----------------------
            RT_LAUNCH: begin
                mm_a <= t1; mm_b <= acc; mm_v <= 1'b1;
                wait_c <= 3'd3; st <= RT_WAIT;
            end
            RT_WAIT: begin
                if (wait_c == 0) begin ratio <= mm_r; idx <= 0; st <= SEARCH; end
                else wait_c <= wait_c - 3'd1;
            end
            SEARCH: begin
                if (tab_inv[idx] == ratio) begin
                    corrected <= 1'b1; location <= idx; repair_value <= t0;
                    valid <= 1'b1; st <= IDLE;
                end else if (idx == N - 1) begin
                    reject <= 1'b1; valid <= 1'b1; st <= IDLE;
                end else idx <= idx + 1'b1;
            end

            // ---- two errors: sigma1, sigma2 with acc = 1 / D --------------------
            SG_LAUNCH: begin
                mm_a <= sub_q(p03, p12); mm_b <= acc; mm_v <= 1'b1;   // sigma1
                st <= SG_WAIT; k3 <= 3'd0; wait_c <= 3'd0;
            end
            SG_WAIT: begin
                k3 <= k3 + 3'd1;
                if (k3 == 3'd0) begin mm_a <= sub_q(p13, p22); mm_b <= acc; mm_v <= 1'b1; end // sigma2
                if (k3 == 3'd3) sg1 <= mm_r;
                if (k3 == 3'd4) begin
                    nsg2 <= sub_q({W{1'b0}}, mm_r); idx <= 0; roots <= 0; st <= ROOTS;
                end
            end
            // one product sigma1 * omega^(-j) per cycle; tested four cycles later
            ROOTS: begin
                mm_a <= sg1; mm_b <= tab_inv[idx]; mm_v <= 1'b1;
                jd[1] <= idx; jv[1] <= 1'b1;
                if (idx == N - 1) st <= ROOTS_END;
                else idx <= idx + 1'b1;
            end
            ROOTS_END: begin
                if (jv == 5'd0) begin
                    if (roots == 2'd2) begin
                        mm_a <= tab_inv[root_j]; mm_b <= t0; mm_v <= 1'b1;   // z_j s0
                        wait_c <= 3'd3; st <= ZT_WAIT;
                    end else begin
                        reject <= 1'b1; valid <= 1'b1; st <= IDLE;
                    end
                end
            end
            ZT_WAIT: begin
                if (wait_c == 0) begin
                    zt0 <= mm_r;
                    acc <= 1; base <= sub_q(zi, zj); bit_i <= 0; ret <= TO_VALUE;
                    st <= EXPO[0] ? MU_LAUNCH : SQ_LAUNCH;
                end else wait_c <= wait_c - 3'd1;
            end
            // a = (s1 - z_j s0) / (z_i - z_j), b = s0 - a
            VAL_LAUNCH: begin
                mm_a <= sub_q(t1, zt0); mm_b <= acc; mm_v <= 1'b1;
                wait_c <= 3'd3; st <= VAL_WAIT;
            end
            VAL_WAIT: begin
                if (wait_c == 0) begin
                    va <= mm_r; vb <= sub_q(t0, mm_r); st <= VAL_CHECK;
                end else wait_c <= wait_c - 3'd1;
            end
            VAL_CHECK: begin
                // with D != 0 and two roots neither value is 0; in_alphabet tests the 50 values
                if (in_alphabet(va) && in_alphabet(vb)) begin
                    corrected <= 1'b1; two <= 1'b1;
                    location <= root_i; repair_value <= va;
                    location2 <= root_j; repair_value2 <= vb;
                end else reject <= 1'b1;
                valid <= 1'b1; st <= IDLE;
            end

            default: st <= IDLE;
            endcase

            // roots of the products in flight, in increasing j
            if (jv[5] && rt) begin
                if (roots == 2'd0) root_i <= jd[5];
                else if (roots == 2'd1) root_j <= jd[5];
                if (roots != 2'd3) roots <= roots + 2'd1;
            end
        end
    end
endmodule

// ===========================================================================
// checker4_top
// ===========================================================================
module checker4_top #(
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
    output wire          ready,
    output wire          valid,
    output wire          clean,
    output wire          corrected,
    output wire          two,
    output wire          reject,
    output wire [NW-1:0] location,
    output wire [W-1:0]  repair_value,
    output wire [NW-1:0] location2,
    output wire [W-1:0]  repair_value2
);
    wire          full, idle;
    wire [W-1:0]  d0, d1, d2, d3;
    wire          take = full && idle;

    assign ready = !full || idle;

    stream_syndromes4 #(.Q(Q), .W(W), .N(N), .NW(NW)) u_stream (
        .clk(clk), .rst_n(rst_n), .begin_t(begin_t), .x0(x0), .x1(x1), .x2(x2), .x3(x3),
        .y_valid(y_valid), .y(y), .take(take), .full(full),
        .d0(d0), .d1(d1), .d2(d2), .d3(d3));

    decide4 #(.Q(Q), .W(W), .N(N), .NW(NW)) u_decide (
        .clk(clk), .rst_n(rst_n), .start(take), .s0(d0), .s1(d1), .s2(d2), .s3(d3),
        .idle(idle), .location(location), .repair_value(repair_value),
        .location2(location2), .repair_value2(repair_value2), .two(two),
        .corrected(corrected), .reject(reject), .clean(clean), .valid(valid));
endmodule
