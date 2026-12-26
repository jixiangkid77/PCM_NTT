// ---------------------------------------------------------------------------
// trial_stream.v -- the streaming check with a repair of one coefficient, whose
// place is found by trying the places instead of dividing
//
// The syndromes are those of rtl/E26/checker_stream.v (three references) or
// rtl/E26/checker_stream4.v (four). For one wrong coefficient e at place i,
// s_r = e * w1^(r i), so
//     s0 * s2 = s1^2          and with a fourth reference   s0 * s3 = s1 * s2,
//     s0 * w1^i = s1          for the place i.
// The decision:
//     all syndromes zero              -> clean
//     s0 = 0, another nonzero         -> rejected
//     a product test fails            -> rejected
//     s0 * w1^i = s1 for no place i   -> rejected
//     otherwise                       -> corrected at i, value s0
// rtl/E26/checker_stream.v finds i from s1 / s0, which takes an inverse of 24
// products; with N = 16 places trying them takes N products at most. One general
// multiplier takes a new product every cycle; a result comes four cycles after
// its launch, so up to four places behind the right one are tried in vain.
//
// Four references with one repair never repair an output with two or three wrong
// coefficients (three references: with two).
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef Q_MODULUS
  `define Q_MODULUS 7681
  `define Q_WIDTH   13
`endif
`ifndef N_POINTS
  `define N_POINTS 16
  `define N_WIDTH  4
`endif
`ifndef TAB_INV
  `define TAB_INV "rtl/E26.2/tab_inv16.hex"
`endif
`ifndef REFERENCES
  `define REFERENCES 4
`endif

module decide_trial #(
    parameter integer Q    = `Q_MODULUS,
    parameter integer W    = `Q_WIDTH,
    parameter integer N    = `N_POINTS,
    parameter integer NW   = `N_WIDTH,
    parameter integer REFS = `REFERENCES
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          start,
    input  wire [W-1:0]  s0,
    input  wire [W-1:0]  s1,
    input  wire [W-1:0]  s2,
    input  wire [W-1:0]  s3,             // 0 with three references
    output wire          idle,
    output reg  [NW-1:0] location,
    output reg  [W-1:0]  repair_value,
    output reg           corrected,
    output reg           reject,
    output reg           clean,
    output reg           valid
);
    reg [W-1:0] tab_inv [0:N-1];         // w^(-i)
    initial $readmemh(`TAB_INV, tab_inv);

    localparam integer LAT = 4;          // launch to result
    localparam integer TESTS = 2 * (REFS - 2);              // products of the tests
    localparam [1:0] IDLE = 2'd0, CHECK = 2'd1, TEST = 2'd2, TRY = 2'd3;

    reg [1:0]   st;
    reg [W-1:0] t0, t1, t2, t3;          // own copy of the syndromes
    reg [W-1:0] left;                    // the first product of a test
    reg [NW:0]  k;                       // cycle of TEST, place launched in TRY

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

    wire any = |{t1, t2, t3};
    wire [NW:0] back = k - LAT[NW:0];    // the product whose result is out: number of the test product, or the place

    always @(posedge gclk) begin
        if (!rst_n) begin
            st <= IDLE; valid <= 1'b0; corrected <= 1'b0; reject <= 1'b0; clean <= 1'b0;
            location <= {NW{1'b0}}; repair_value <= {W{1'b0}}; k <= {(NW+1){1'b0}}; left <= {W{1'b0}};
            t0 <= {W{1'b0}}; t1 <= {W{1'b0}}; t2 <= {W{1'b0}}; t3 <= {W{1'b0}};
            mm_a <= {W{1'b0}}; mm_b <= {W{1'b0}}; mm_v <= 1'b0;
        end else if (`GATED_EN(en)) begin
            valid <= 1'b0; mm_v <= 1'b0;
            case (st)
            IDLE: if (start) begin
                t0 <= s0; t1 <= s1; t2 <= s2; t3 <= s3;
                corrected <= 1'b0; reject <= 1'b0; clean <= 1'b0;
                st <= CHECK;
            end
            CHECK: if (t0 == {W{1'b0}}) begin
                clean <= !any; reject <= any; valid <= 1'b1; st <= IDLE;
            end else begin
                k <= {(NW+1){1'b0}}; st <= TEST;
            end
            TEST: begin                  // s0 s2, s1 s1, and with four references s0 s3, s1 s2
                if (k < TESTS) begin
                    mm_v <= 1'b1;
                    mm_a <= k[0] ? t1 : t0;
                    mm_b <= k[1] ? (k[0] ? t2 : t3) : (k[0] ? t1 : t2);
                end
                k <= k + 1'b1;
                if (k >= LAT && !back[0]) left <= mm_r;
                if (k >= LAT && back[0]) begin
                    if (mm_r != left) begin
                        reject <= 1'b1; valid <= 1'b1; st <= IDLE;
                    end else if (back == TESTS - 1) begin
                        k <= {(NW+1){1'b0}}; st <= TRY;
                    end
                end
            end
            TRY: begin                   // s0 w^(-i), one place every cycle
                if (k < N) begin mm_v <= 1'b1; mm_a <= t0; mm_b <= tab_inv[k[NW-1:0]]; end
                if (k >= LAT && mm_r == t1) begin
                    corrected <= 1'b1; location <= back[NW-1:0]; repair_value <= t0;
                    valid <= 1'b1; st <= IDLE;
                end else if (k == N + LAT - 1) begin
                    reject <= 1'b1; valid <= 1'b1; st <= IDLE;
                end else k <= k + 1'b1;
            end
            endcase
        end
    end
endmodule

module trial_top #(
    parameter integer W    = `Q_WIDTH,
    parameter integer NW   = `N_WIDTH,
    parameter integer REFS = `REFERENCES
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          begin_t,
    input  wire [W-1:0]  x0,
    input  wire [W-1:0]  x1,
    input  wire [W-1:0]  x2,
    input  wire [W-1:0]  x3,             // not used with three references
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
    wire full, idle;
    wire take = full && idle;
    wire [W-1:0] d0, d1, d2, d3;
    assign ready = !full || idle;
    generate
        if (REFS == 3) begin : g_three
            stream_syndromes u_stream (.clk(clk), .rst_n(rst_n), .begin_t(begin_t), .x0(x0), .x1(x1), .x2(x2),
                .y_valid(y_valid), .y(y), .take(take), .full(full), .d0(d0), .d1(d1), .d2(d2));
            assign d3 = {W{1'b0}};
        end else begin : g_four
            stream_syndromes4 u_stream (.clk(clk), .rst_n(rst_n), .begin_t(begin_t), .x0(x0), .x1(x1), .x2(x2), .x3(x3),
                .y_valid(y_valid), .y(y), .take(take), .full(full), .d0(d0), .d1(d1), .d2(d2), .d3(d3));
        end
    endgenerate
    decide_trial u_decide (.clk(clk), .rst_n(rst_n), .start(take), .s0(d0), .s1(d1), .s2(d2), .s3(d3), .idle(idle),
        .location(location), .repair_value(repair_value), .corrected(corrected), .reject(reject), .clean(clean),
        .valid(valid));
endmodule
