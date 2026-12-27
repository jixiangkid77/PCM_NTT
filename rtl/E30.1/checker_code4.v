// ---------------------------------------------------------------------------
// checker_code4.v -- the streaming check with four references behind a code on
// every digit output (code_front.v): rtl/E27.2/checker_stream4.v whose decision
// also takes the places of up to two outputs with a flag
//
//   no flag                                         -> rule 7, as there
//   one flag, at i: the error there is unknown, so
//       s_r = a z_i^r with a = s0                   -> repaired (i, a) if s1, s2, s3 fit
//   two flags, at i and j: a and b follow from s0 and s1
//                                                   -> repaired if s2 and s3 fit
//   more flags, or a syndrome that does not fit     -> rejected
// Four columns of the references are independent, so with one or two flags up to
// four wrong outputs, those with a flag included, are never accepted wrongly.
// The error at a place with a flag may be 0: the repair then changes nothing.
// The module stream_syndromes4 comes from rtl/E27.2/checker_stream4.v.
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
// decide_flags -- the decision from four syndromes in [0, Q) and up to two places
// ===========================================================================
module decide_flags #(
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
    input  wire [1:0]    flags,          // outputs with a flag: 0, 1, 2, or 3 for more
    input  wire [NW-1:0] first,
    input  wire [NW-1:0] second,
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

    function [W-1:0] add_q;               // (a + b) mod Q
        input [W-1:0] a, b;
        reg   [W:0]   t;
        begin
            t = {1'b0, a} + {1'b0, b};
            add_q = (t >= Q) ? t - Q : t;
        end
    endfunction

    localparam integer EXPO = Q - 2;
    localparam [4:0] IDLE=5'd0, CHECK=5'd1, PROD=5'd2, DECIDE=5'd4,
                     SQ_LAUNCH=5'd5, MU_LAUNCH=5'd6, MU_WAIT=5'd7, SQ_WAIT=5'd8,
                     RT_LAUNCH=5'd9, RT_WAIT=5'd10, SEARCH=5'd11,
                     SG_LAUNCH=5'd12, SG_WAIT=5'd13, ROOTS=5'd14, ROOTS_END=5'd15,
                     ZT_WAIT=5'd17, VAL_LAUNCH=5'd18, VAL_WAIT=5'd19, VAL_CHECK=5'd20, PRE=5'd21,
                     ONE_PLACE=5'd22, TWO_PLACES=5'd23;
    localparam [1:0] TO_SINGLE = 2'd0, TO_SIGMA = 2'd1, TO_VALUE = 2'd2;

    reg [4:0]    st;
    reg [1:0]    ret;                 // where the inverse returns to
    reg [W-1:0]  t0, t1, t2, t3;
    reg [W-1:0]  p02, p11, p13, p22, p03, p12;
    reg [W-1:0]  acc, base, ratio, sg1, zt0, va, vb, dt;
    reg          one;                 // one error: s0 != 0, s0 s2 = s1^2, s1 s3 = s2^2
    reg [1:0]    fl;                  // the flags of this output
    reg          off;                 // one place: a syndrome does not fit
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
            dt <= 0; one <= 1'b0; fl <= 2'd0; off <= 1'b0;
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
                    fl <= flags; root_i <= first; root_j <= second; kp <= 4'd0; off <= 1'b0;
                    corrected <= 1'b0; reject <= 1'b0; clean <= 1'b0; two <= 1'b0;
                    st <= CHECK;
                end
            end

            CHECK: begin
                if (fl == 2'd3) begin
                    reject <= 1'b1; valid <= 1'b1; st <= IDLE;
                end else if (fl != 2'd0) begin
                    st <= (fl == 2'd1) ? ONE_PLACE : TWO_PLACES;
                end else if (t1 == 0 && t3 == 0) begin
                    clean <= (t0 == 0 && t2 == 0); reject <= !(t0 == 0 && t2 == 0);
                    valid <= 1'b1; st <= IDLE;
                end else begin
                    kp <= 4'd0; st <= PROD;
                end
            end
            // ---- one output with a flag: s_(r+1) = z_i s_r for r = 0, 1, 2 ------
            ONE_PLACE: begin
                if (kp < 4'd3) begin
                    mm_a <= (kp == 4'd0) ? t0 : (kp == 4'd1) ? t1 : t2; mm_b <= zi; mm_v <= 1'b1;
                end
                if (kp == 4'd4) off <= (mm_r != t1);
                if (kp == 4'd5) off <= off || (mm_r != t2);
                if (kp == 4'd6) begin
                    if (off || mm_r != t3) reject <= 1'b1;
                    else begin corrected <= 1'b1; location <= root_i; repair_value <= t0; end
                    valid <= 1'b1; st <= IDLE;
                end
                kp <= kp + 4'd1;
            end
            // ---- two: s2 = sigma1 s1 - sigma2 s0 and s3 = sigma1 s2 - sigma2 s1 with
            // sigma1 = z_i + z_j, sigma2 = z_i z_j (held in zt0); then the values
            TWO_PLACES: begin
                case (kp)
                    4'd0: begin mm_a <= zi; mm_b <= zj; mm_v <= 1'b1; sg1 <= add_q(zi, zj); end
                    4'd4: zt0 <= mm_r;
                    4'd5: begin mm_a <= sg1; mm_b <= t1; mm_v <= 1'b1; end
                    4'd6: begin mm_a <= zt0; mm_b <= t0; mm_v <= 1'b1; end
                    4'd7: begin mm_a <= sg1; mm_b <= t2; mm_v <= 1'b1; end
                    4'd8: begin mm_a <= zt0; mm_b <= t1; mm_v <= 1'b1; end
                    4'd9:  p02 <= mm_r;
                    4'd10: p11 <= mm_r;
                    4'd11: p13 <= mm_r;
                    4'd12: p22 <= mm_r;
                    default: ;
                endcase
                if (kp == 4'd13) begin
                    if (sub_q(p02, p11) == t2 && sub_q(p13, p22) == t3) begin
                        mm_a <= zj; mm_b <= t0; mm_v <= 1'b1;                // z_j s0
                        wait_c <= 3'd3; st <= ZT_WAIT;
                    end else begin
                        reject <= 1'b1; valid <= 1'b1; st <= IDLE;
                    end
                end
                kp <= kp + 4'd1;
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
                // with D != 0 and two roots neither value is 0; in_alphabet tests the 50 values.
                // At places with a flag any value is taken: s2 and s3 have been tested
                if (fl != 2'd0 || (in_alphabet(va) && in_alphabet(vb))) begin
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
// checker_code4_top -- the flags come with begin_t, as the inputs x0 to x3 do
// ===========================================================================
module checker_code4_top #(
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
    input  wire [1:0]    flags,          // outputs with a flag: 0, 1, 2, or 3 for more
    input  wire [NW-1:0] first,
    input  wire [NW-1:0] second,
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

    // the flags of the transform that streams in
    reg [1:0]    hold;
    reg [NW-1:0] hold1, hold2;
    wire en = !rst_n || begin_t;
    wire gclk;
    clock_gate u_cg (.clk(clk), .en(en), .gclk(gclk));
    always @(posedge gclk) begin
        if (!rst_n) begin hold <= 2'd0; hold1 <= {NW{1'b0}}; hold2 <= {NW{1'b0}}; end
        else if (`GATED_EN(en)) begin hold <= flags; hold1 <= first; hold2 <= second; end
    end

    decide_flags #(.Q(Q), .W(W), .N(N), .NW(NW)) u_decide (
        .clk(clk), .rst_n(rst_n), .start(take), .s0(d0), .s1(d1), .s2(d2), .s3(d3),
        .flags(hold), .first(hold1), .second(hold2),
        .idle(idle), .location(location), .repair_value(repair_value),
        .location2(location2), .repair_value2(repair_value2), .two(two),
        .corrected(corrected), .reject(reject), .clean(clean), .valid(valid));
endmodule
