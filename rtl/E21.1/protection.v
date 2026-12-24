// ---------------------------------------------------------------------------
// protection.v -- check of one N-point transform by three collapsing references
//
// The outputs arrive one per request in descending index order. Three syndromes
// are accumulated one after the other on a shared modular adder, the reference
// side is subtracted, and the locator turns the syndromes into a verdict.
//
// modadd registers its output (one cycle); modmul_const has two stages. A step
// of the recurrence is a multiplication feeding an addition, and each step
// needs the result of the one before, so the steps do not overlap.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef Q_MODULUS
  `define Q_MODULUS 7681
  `define Q_WIDTH   13
`endif
`ifndef N_POINTS
  `define N_POINTS  256
  `define N_WIDTH   8
`endif

// ===========================================================================
// collapse_generator
//   phase A : s0 <- s0 + y                    N unweighted accumulations
//   phase B : s1 <- s1 * w1 + y               N-1 Horner steps, coefficient w1
//   phase C : s2 <- s2 * w2 + y               N-1 Horner steps, coefficient w2
//   phase D : s_r <- s_r - N * x_r            three reference subtractions
// Coefficients arrive in descending index order, which the Horner recurrence
// requires. Each phase owns the shared adder for its duration.
// ===========================================================================
module collapse_generator #(
    parameter integer Q  = `Q_MODULUS,
    parameter integer W  = `Q_WIDTH,
    parameter integer C1 = 5653,          // omega^-1 mod q
    parameter integer C2 = 3449,          // omega^-2 mod q
    parameter integer CN = 256            // N mod q
) (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         clear,
    input  wire [2:0]   phase,
    input  wire         load,             // qualifies coef_in or x_ref
    input  wire [W-1:0] coef_in,
    input  wire [W-1:0] x_ref,
    input  wire [1:0]   ref_sel,
    input  wire         seed,             // first Horner term, no multiply
    output reg  [W-1:0] s0,
    output reg  [W-1:0] s1,
    output reg  [W-1:0] s2
);
    localparam [2:0] PH_A = 3'd1, PH_B = 3'd2, PH_C = 3'd3, PH_D = 3'd4;

    // ---- shared modular adder -------------------------------------------
    reg  [W-1:0] add_a, add_b;
    reg          add_v;
    wire [W-1:0] add_r;
    wire         add_ov;
    modadd #(.Q(Q), .W(W)) u_add (
        .clk(clk), .rst_n(rst_n), .in_valid(add_v),
        .a(add_a), .b(add_b), .r(add_r), .out_valid(add_ov));

    // ---- two constant multipliers, one per Horner coefficient -----------
    reg  [W-1:0] m1_a, m2_a;
    reg          m1_v, m2_v;
    wire [W-1:0] m1_r, m2_r;
    wire         m1_ov, m2_ov;
    modmul_const #(.Q(Q), .W(W), .C(C1)) u_m1 (
        .clk(clk), .rst_n(rst_n), .in_valid(m1_v),
        .a(m1_a), .r(m1_r), .out_valid(m1_ov));
    modmul_const #(.Q(Q), .W(W), .C(C2)) u_m2 (
        .clk(clk), .rst_n(rst_n), .in_valid(m2_v),
        .a(m2_a), .r(m2_r), .out_valid(m2_ov));

    // ---- reference side multiplier, N * x_r -----------------------------
    reg  [W-1:0] y_hold;      // the coefficient waiting for its multiply
    reg  [W-1:0] mn_a;
    reg          mn_v;
    wire [W-1:0] mn_r;
    wire         mn_ov;
    modmul_const #(.Q(Q), .W(W), .C(CN)) u_mn (
        .clk(clk), .rst_n(rst_n), .in_valid(mn_v),
        .a(mn_a), .r(mn_r), .out_valid(mn_ov));

    // ---- destination travels with the data --------------------------------
    // The destination is bound when a transaction enters the adder and moves
    // with it, so the write-back does not depend on the current phase.
    localparam [1:0] DST_S0 = 2'd0, DST_S1 = 2'd1, DST_S2 = 2'd2;

    reg [1:0] add_dst;          // destination presented with add_v
    reg [1:0] dst_p1;           // one stage, matching the adder latency

    // reference side: the destination of a phase D subtraction is decided when
    // x_r enters the multiplier, and carried through its two stages.
    reg [1:0] mn_dst, mn_d1, mn_d2;

    always @(posedge clk) begin
        if (!rst_n || clear) begin
            s0 <= {W{1'b0}}; s1 <= {W{1'b0}}; s2 <= {W{1'b0}};
            add_v <= 1'b0; m1_v <= 1'b0; m2_v <= 1'b0; mn_v <= 1'b0;
            add_a <= {W{1'b0}}; add_b <= {W{1'b0}};
            m1_a <= {W{1'b0}}; m2_a <= {W{1'b0}}; mn_a <= {W{1'b0}};
            add_dst <= DST_S0; dst_p1 <= DST_S0;
            mn_dst <= DST_S0; mn_d1 <= DST_S0; mn_d2 <= DST_S0;
            y_hold <= {W{1'b0}};
        end else begin
            add_v <= 1'b0; m1_v <= 1'b0; m2_v <= 1'b0; mn_v <= 1'b0;
            dst_p1 <= add_dst;              // travels with the adder stage
            mn_d1  <= mn_dst;
            mn_d2  <= mn_d1;

            case (phase)
            // --- unweighted accumulation ------------------------------------
            PH_A: if (load) begin
                add_a <= s0; add_b <= coef_in;
                add_v <= 1'b1; add_dst <= DST_S0;
            end

            // --- Horner with C1 ---------------------------------------------
            PH_B: begin
                if (load && seed) begin
                    add_a <= {W{1'b0}}; add_b <= coef_in;
                    add_v <= 1'b1; add_dst <= DST_S1;
                end else if (load) begin
                    m1_a <= s1; m1_v <= 1'b1;
                    y_hold <= coef_in;
                end
                if (m1_ov) begin
                    add_a <= m1_r; add_b <= y_hold;
                    add_v <= 1'b1; add_dst <= DST_S1;
                end
            end

            PH_C: begin
                if (load && seed) begin
                    add_a <= {W{1'b0}}; add_b <= coef_in;
                    add_v <= 1'b1; add_dst <= DST_S2;
                end else if (load) begin
                    m2_a <= s2; m2_v <= 1'b1;
                    y_hold <= coef_in;
                end
                if (m2_ov) begin
                    add_a <= m2_r; add_b <= y_hold;
                    add_v <= 1'b1; add_dst <= DST_S2;
                end
            end

            // --- reference side ---------------------------------------------
            PH_D: begin
                if (load) begin
                    mn_a <= x_ref; mn_v <= 1'b1;
                    mn_dst <= (ref_sel == 2'd0) ? DST_S0 :
                              (ref_sel == 2'd1) ? DST_S1 : DST_S2;
                end
                if (mn_ov) begin
                    add_b <= (mn_r == {W{1'b0}}) ? {W{1'b0}}
                                                 : (Q[W-1:0] - mn_r);
                    add_v <= 1'b1;
                    add_dst <= mn_d2;
                    case (mn_d2)
                        DST_S0:  add_a <= s0;
                        DST_S1:  add_a <= s1;
                        default: add_a <= s2;
                    endcase
                end
            end
            default: ;
            endcase

            // write-back, steered by the destination that entered with the data
            if (add_ov) begin
                case (dst_p1)
                    DST_S0:  s0 <= add_r;
                    DST_S1:  s1 <= add_r;
                    default: s2 <= add_r;
                endcase
            end
        end
    end
endmodule

// ===========================================================================
// locator
//   s0 = s1 = s2 = 0        -> clean
//   s0 = 0, another nonzero -> rejected: an error is present, but s0 has to be
//                              invertible to locate it
//   i = table(s1 * s0^-1), accepted only if s2 == s0 * omega^(-2 i)
// The inverse is by exponentiation to q-2 using the general multiplier, and it
// runs only when a deviation is present.
// ===========================================================================
module locator #(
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
    output reg  [NW-1:0] location,
    output reg  [W-1:0]  repair_value,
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

    // The general multiplier gives out_valid three cycles after in_valid, and
    // the captured result is readable one cycle later. The inverse s0^(q-2) is
    // a dependent recurrence,
    //     base[k+1] = base[k]^2,   acc[k+1] = acc[k] * base[k] when bit k set,
    // so a launch follows the previous one after four cycles.
    localparam integer TMM     = 3;          // in_valid to out_valid
    localparam integer II_DEP  = TMM + 1;    // dependent launch interval
    localparam integer EXPO    = Q - 2;

    localparam [3:0] IDLE=4'd0, SQ_LAUNCH=4'd1, SQ_WAIT=4'd2,
                     MU_LAUNCH=4'd3, MU_WAIT=4'd4,
                     RT_LAUNCH=4'd5, RT_WAIT=4'd6,
                     SEARCH=4'd7, GD_LAUNCH=4'd8, GD_WAIT=4'd9;

    reg [3:0]    st;
    reg [W-1:0]  acc, base, ratio;
    reg [4:0]    bit_i;
    reg [NW-1:0] idx;
    reg          found;
    reg [3:0]    wait_c;

    reg  [W-1:0] mm_a, mm_b;
    reg          mm_v;
    wire [W-1:0] mm_r;
    wire         mm_ov;
    modmul_barrett #(.Q(Q), .W(W)) u_mm (
        .clk(clk), .rst_n(rst_n), .in_valid(mm_v),
        .a(mm_a), .b(mm_b), .r(mm_r), .out_valid(mm_ov));

    always @(posedge clk) begin
        if (!rst_n) begin
            st <= IDLE; valid <= 1'b0; corrected <= 1'b0; reject <= 1'b0;
            clean <= 1'b0; location <= {NW{1'b0}}; repair_value <= {W{1'b0}};
            mm_v <= 1'b0; acc <= {W{1'b0}}; base <= {W{1'b0}};
            ratio <= {W{1'b0}}; bit_i <= 5'd0; idx <= {NW{1'b0}};
            found <= 1'b0; wait_c <= 4'd0;
        end else begin
            valid <= 1'b0; mm_v <= 1'b0;
            case (st)
            IDLE: begin
                corrected <= 1'b0; reject <= 1'b0; clean <= 1'b0;
                if (start) begin
                    if (s0 == {W{1'b0}}) begin
                        clean  <= (s1 == {W{1'b0}}) && (s2 == {W{1'b0}});
                        reject <= (s1 != {W{1'b0}}) || (s2 != {W{1'b0}});
                        valid  <= 1'b1;
                    end else begin
                        acc   <= {{(W-1){1'b0}}, 1'b1};
                        base  <= s0;
                        bit_i <= 5'd0;
                        // the low bit of q-2 decides whether the first step is
                        // a multiply into acc or straight to the square
                        st    <= EXPO[0] ? MU_LAUNCH : SQ_LAUNCH;
                    end
                end
            end

            // acc <- acc * base, taken only where the exponent bit is set
            MU_LAUNCH: begin
                mm_a <= acc; mm_b <= base; mm_v <= 1'b1;
                wait_c <= II_DEP - 1; st <= MU_WAIT;
            end
            MU_WAIT: begin
                if (wait_c == 0) begin acc <= mm_r; st <= SQ_LAUNCH; end
                else wait_c <= wait_c - 4'd1;
            end

            // base <- base * base, every step
            SQ_LAUNCH: begin
                mm_a <= base; mm_b <= base; mm_v <= 1'b1;
                wait_c <= II_DEP - 1; st <= SQ_WAIT;
            end
            SQ_WAIT: begin
                if (wait_c == 0) begin
                    base  <= mm_r;
                    bit_i <= bit_i + 5'd1;
                    if (bit_i == W - 1) st <= RT_LAUNCH;
                    else st <= EXPO[bit_i + 1] ? MU_LAUNCH : SQ_LAUNCH;
                end else wait_c <= wait_c - 4'd1;
            end

            // ratio <- s1 * acc, with acc now holding the inverse of s0
            RT_LAUNCH: begin
                mm_a <= s1; mm_b <= acc; mm_v <= 1'b1;
                wait_c <= II_DEP - 1; st <= RT_WAIT;
            end
            RT_WAIT: begin
                if (wait_c == 0) begin
                    ratio <= mm_r; found <= 1'b0; idx <= {NW{1'b0}};
                    st <= SEARCH;
                end else wait_c <= wait_c - 4'd1;
            end

            // one table entry per cycle
            SEARCH: begin
                if (tab_inv[idx] == ratio) st <= GD_LAUNCH;
                else if (idx == N - 1) begin
                    reject <= 1'b1; valid <= 1'b1; st <= IDLE;
                end else idx <= idx + 1'b1;
            end

            // the third reference must agree: s2 == s0 * omega^(-2 i)
            GD_LAUNCH: begin
                mm_a <= s0; mm_b <= tab_g[idx]; mm_v <= 1'b1;
                wait_c <= II_DEP - 1; st <= GD_WAIT;
            end
            GD_WAIT: begin
                if (wait_c == 0) begin
                    if (mm_r == s2) begin
                        corrected <= 1'b1; location <= idx; repair_value <= s0;
                    end else begin
                        reject <= 1'b1;
                    end
                    valid <= 1'b1; st <= IDLE;
                end else wait_c <= wait_c - 4'd1;
            end

            default: st <= IDLE;
            endcase
        end
    end
endmodule

// ===========================================================================
// repair -- a located coefficient becomes a reprogram request
// ===========================================================================
module repair #(
    parameter integer W  = `Q_WIDTH,
    parameter integer NW = `N_WIDTH
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          corrected,
    input  wire          valid,
    input  wire [NW-1:0] location,
    input  wire [W-1:0]  repair_value,
    output reg  [NW-1:0] rp_addr,
    output reg  [W-1:0]  rp_delta,
    output reg           rp_req
);
    always @(posedge clk) begin
        if (!rst_n) begin
            rp_addr <= {NW{1'b0}}; rp_delta <= {W{1'b0}}; rp_req <= 1'b0;
        end else begin
            rp_req   <= corrected && valid;
            rp_addr  <= location;
            rp_delta <= repair_value;
        end
    end
endmodule

// ===========================================================================
// scheduler -- phases A to D in order, then the locator.
//
// Each phase issues its loads and waits for its pipeline to drain before the
// next one starts, so every write-back lands in its own phase. The length of a
// phase follows from the latencies of the units and from N.
// busy stays high until the verdict; enable has no effect while it is high.
// ===========================================================================
module scheduler #(
    parameter integer N     = `N_POINTS,
    parameter integer NW    = `N_WIDTH,
    parameter integer TMUL  = 2,          // modmul_const latency
    parameter integer TADD  = 1           // modadd latency
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        enable,
    input  wire        loc_done,          // valid of the locator
    output reg  [2:0]  phase,
    output reg         load,
    output reg         seed,
    output reg  [NW:0] index,
    output reg  [1:0]  ref_sel,
    output reg         clear,
    output reg         loc_start,
    output reg         busy
);
    localparam [2:0] PH_IDLE=3'd0, PH_A=3'd1, PH_B=3'd2, PH_C=3'd3,
                     PH_D=3'd4, PH_E=3'd5, PH_INIT=3'd6, PH_WAIT=3'd7;
    // Every phase accumulates into a register that the next transaction reads.
    // The initiation interval covers the latency of the units, the write-back
    // edge and the edge on which the new value becomes readable; the recurrence
    // needs one more, since its launch is the multiplier input.
    localparam integer II_ACC = TADD + 2;            // unweighted accumulation
    localparam integer II_HOR = TMUL + TADD + 3;     // multiply then accumulate
    localparam integer STEP   = II_HOR;
    // A load is captured on the following edge, which the drain covers too.
    localparam integer DRAIN_A = II_ACC;
    localparam integer DRAIN_M = II_HOR;

    reg [15:0] cnt;      // position within the current step
    reg [15:0] k;        // steps remaining in the current phase
    reg [15:0] drain;    // cycles left to let the pipeline empty
    reg        draining;

    always @(posedge clk) begin
        if (!rst_n) begin
            phase <= PH_IDLE; load <= 1'b0; seed <= 1'b0; clear <= 1'b0;
            loc_start <= 1'b0; busy <= 1'b0; cnt <= 16'd0; k <= 16'd0;
            drain <= 16'd0; draining <= 1'b0;
            ref_sel <= 2'd0; index <= {(NW+1){1'b0}};
        end else begin
            load <= 1'b0; seed <= 1'b0; clear <= 1'b0; loc_start <= 1'b0;

            if (draining) begin
                if (drain == 0) begin
                    draining <= 1'b0;
                    cnt <= 16'd0;
                    case (phase)
                        PH_A: begin phase <= PH_B; k <= N - 1;
                                    index <= N - 1; seed <= 1'b1; load <= 1'b1; end
                        PH_B: begin phase <= PH_C; k <= N - 1;
                                    index <= N - 1; seed <= 1'b1; load <= 1'b1; end
                        PH_C: begin phase <= PH_D; k <= 16'd2;
                                    ref_sel <= 2'd0; load <= 1'b1; end
                        PH_D: phase <= PH_E;
                        default: phase <= PH_IDLE;
                    endcase
                end else drain <= drain - 16'd1;
            end else begin
                case (phase)
                // clear has a cycle of its own, ahead of the first load
                PH_IDLE: if (enable) begin
                    clear <= 1'b1; busy <= 1'b1; phase <= PH_INIT;
                    cnt <= 16'd0;
                end
                PH_INIT: begin
                    phase <= PH_A; k <= N - 1; index <= N - 1; load <= 1'b1;
                    cnt <= 16'd0;
                end
                // coef_in is combinational on index, so index and load are
                // presented on the same edge
                PH_A: begin
                    if (cnt == II_ACC - 1) begin
                        cnt <= 16'd0;
                        if (k == 0) begin draining <= 1'b1; drain <= DRAIN_A; end
                        else begin k <= k - 16'd1; index <= k - 16'd1;
                                   load <= 1'b1; end
                    end else cnt <= cnt + 16'd1;
                end
                PH_B, PH_C: begin
                    if (cnt == STEP - 1) begin
                        cnt <= 16'd0;
                        if (k == 0) begin draining <= 1'b1; drain <= DRAIN_M; end
                        else begin k <= k - 16'd1; index <= k - 16'd1;
                                   load <= 1'b1; end
                    end else cnt <= cnt + 16'd1;
                end
                PH_D: begin
                    if (cnt == STEP - 1) begin
                        cnt <= 16'd0;
                        if (k == 0) begin draining <= 1'b1; drain <= DRAIN_M; end
                        else begin k <= k - 16'd1;
                                   ref_sel <= ref_sel + 2'd1; load <= 1'b1; end
                    end else cnt <= cnt + 16'd1;
                end
                PH_E: begin
                    loc_start <= 1'b1; phase <= PH_WAIT;
                end
                // the locator reads the syndromes until its verdict; clear and
                // enable have to wait for it
                PH_WAIT: if (loc_done) begin
                    busy <= 1'b0; phase <= PH_IDLE;
                end
                default: phase <= PH_IDLE;
                endcase
            end
        end
    end
endmodule

// ===========================================================================
// protection_top
// ===========================================================================
module protection_top #(
    parameter integer Q  = `Q_MODULUS,
    parameter integer W  = `Q_WIDTH,
    parameter integer N  = `N_POINTS,
    parameter integer NW = `N_WIDTH
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          enable,
    input  wire [W-1:0]  coef_in,
    input  wire [W-1:0]  x_ref,
    output wire [NW:0]   index,
    output wire          load,
    output wire [1:0]    ref_sel,
    output wire [NW-1:0] rp_addr,
    output wire [W-1:0]  rp_delta,
    output wire          rp_req,
    output wire          corrected,
    output wire          reject,
    output wire          clean,
    output wire          valid,
    output wire          busy
);
    wire [2:0]   phase;
    wire         seed, clear, loc_start;
    wire [W-1:0] s0, s1, s2, repair_value;
    wire [NW-1:0] location;

    scheduler #(.N(N), .NW(NW)) u_sched (
        .clk(clk), .rst_n(rst_n), .enable(enable), .phase(phase),
        .load(load), .seed(seed), .index(index), .ref_sel(ref_sel),
        .clear(clear), .loc_start(loc_start), .loc_done(valid), .busy(busy));

    collapse_generator #(.Q(Q), .W(W)) u_cg (
        .clk(clk), .rst_n(rst_n), .clear(clear), .phase(phase), .load(load),
        .coef_in(coef_in), .x_ref(x_ref), .ref_sel(ref_sel), .seed(seed),
        .s0(s0), .s1(s1), .s2(s2));

    locator #(.Q(Q), .W(W), .N(N), .NW(NW)) u_loc (
        .clk(clk), .rst_n(rst_n), .start(loc_start),
        .s0(s0), .s1(s1), .s2(s2), .location(location),
        .repair_value(repair_value), .corrected(corrected),
        .reject(reject), .clean(clean), .valid(valid));

    repair #(.W(W), .NW(NW)) u_rep (
        .clk(clk), .rst_n(rst_n), .corrected(corrected), .valid(valid),
        .location(location), .repair_value(repair_value),
        .rp_addr(rp_addr), .rp_delta(rp_delta), .rp_req(rp_req));
endmodule
