// ---------------------------------------------------------------------------
// ntt_small.v -- digital transform of N = 16 points, y_k = sum_j w^(j k) x_j mod Q,
// to compute a rejected sub-transform again from its inputs
//
// One radix-2 butterfly, decimation in frequency, in place, as in
// rtl/E26/ntt_radix2.v: stage s, h = N / 2^(s+1), (a, b) <- (a + b, (a - b) w^(j 2^s)).
// The storage is one set of N words with two read and two write ports. With
// N / 2 = 8 butterflies per stage a stage would read words that are still in the
// pipeline, so each stage waits for the last result of the one before (LAT
// cycles). Inputs in natural order, two per cycle; outputs y[2m], y[2m+1].
//
// IDLE -> LOAD (N/2) -> LOGN x (COMPUTE (N/2) -> DRAIN (LAT)) -> UNLOAD (N/2)
//
// One clock gate stands in front of all others, open from the first input to the
// last output: most of the time there is nothing to compute.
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
`ifndef TAB_TW_SMALL
  `define TAB_TW_SMALL "rtl/E26.2/tab_tw16.hex"
`endif

module ntt_small #(
    parameter integer Q  = `Q_MODULUS,
    parameter integer W  = `Q_WIDTH,
    parameter integer N  = `N_POINTS,
    parameter integer NW = `N_WIDTH
) (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         in_valid,
    input  wire [W-1:0] in_a,
    input  wire [W-1:0] in_b,
    output reg          out_valid,
    output reg  [W-1:0] out_a,
    output reg  [W-1:0] out_b,
    output wire         busy
);
    localparam [2:0] IDLE = 3'd0, LOAD = 3'd1, COMPUTE = 3'd2, DRAIN = 3'd3, UNLOAD = 3'd4;
    localparam integer LAT = 5, HW = NW - 1;       // read to write; width of a butterfly number

    reg [2:0]    phase;
    reg [HW-1:0] c;                                // butterfly, input pair or output pair
    reg [2:0]    s, dr;                            // stage, drain count

    reg [W-1:0] tw [0:N/2-1];
    initial $readmemh(`TAB_TW_SMALL, tw);

    assign busy = (phase != IDLE);
    wire en_ctl = !rst_n || busy || in_valid || out_valid;
    wire gctl;
    clock_gate u_cg_ctl (.clk(clk), .en(en_ctl), .gclk(gctl));

    // operands of butterfly c of stage s
    wire [NW-1:0] h    = {1'b1, {HW{1'b0}}} >> s;
    wire [HW-1:0] lmsk = h - 1'b1;                 // the bits of c below h
    wire [NW-1:0] u    = {(c & ~lmsk), 1'b0} | {1'b0, c & lmsk};
    wire [NW-1:0] v    = u | h;
    wire [HW-1:0] t    = c << s;

    // read-out: y[2m] lies at {0, rev(m)}, y[2m+1] at {1, rev(m)}
    wire [HW-1:0] rv;
    genvar g;
    generate for (g = 0; g < HW; g = g + 1) begin : g_rev
        assign rv[g] = c[HW-1-g];
    end endgenerate

    reg  [NW-1:0] pu [1:LAT], pv [1:LAT];          // addresses on their way to the write
    reg  [LAT:1]  live;
    reg  [W-1:0]  a_r, b_r, tw_r, tw_d;
    reg  [W-1:0]  sum_d [2:LAT-1];
    wire [W-1:0]  sum_a, diff_a, prod;
    wire          v_sum, v_diff, v_prod;

    wire          load = (phase == IDLE || phase == LOAD) && in_valid;
    wire          we   = load || live[LAT];
    wire [NW-1:0] wa   = load ? {c, 1'b0} : pu[LAT];
    wire [NW-1:0] wb   = load ? {c, 1'b1} : pv[LAT];
    wire [W-1:0]  da   = load ? in_a : sum_d[LAT-1];
    wire [W-1:0]  db   = load ? in_b : prod;

    wire [NW-1:0] ra = (phase == COMPUTE) ? u : (phase == UNLOAD) ? {1'b0, rv} : {NW{1'b0}};
    wire [NW-1:0] rb = (phase == COMPUTE) ? v : (phase == UNLOAD) ? {1'b1, rv} : {NW{1'b0}};
    wire [W-1:0]  word [0:N-1];
    genvar i;
    generate for (i = 0; i < N; i = i + 1) begin : g_word
        wire hit_a = we && wa == i, hit_b = we && wb == i;
        wire gclk;
        reg  [W-1:0] q;
        clock_gate u_cg (.clk(gctl), .en(hit_a || hit_b), .gclk(gclk));
        always @(posedge gclk) if (`GATED_EN(hit_a || hit_b)) q <= hit_a ? da : db;
        assign word[i] = q;
    end endgenerate
    wire [W-1:0] rd_a = word[ra], rd_b = word[rb];

    // datapath, clocked while butterflies are in flight
    wire issue = (phase == COMPUTE);
    wire en_dp = !rst_n || issue || (phase == DRAIN);
    wire gdp;
    clock_gate u_cg_dp (.clk(gctl), .en(en_dp), .gclk(gdp));
    modadd         #(.Q(Q), .W(W)) u_add (.clk(gdp), .rst_n(rst_n), .in_valid(live[1]),
                                          .a(a_r), .b(b_r), .r(sum_a), .out_valid(v_sum));
    modsub         #(.Q(Q), .W(W)) u_sub (.clk(gdp), .rst_n(rst_n), .in_valid(live[1]),
                                          .a(a_r), .b(b_r), .r(diff_a), .out_valid(v_diff));
    modmul_barrett #(.Q(Q), .W(W)) u_mul (.clk(gdp), .rst_n(rst_n), .in_valid(v_diff),
                                          .a(diff_a), .b(tw_d), .r(prod), .out_valid(v_prod));
    integer k;
    always @(posedge gdp) begin
        if (!rst_n) live <= {LAT{1'b0}};
        else if (`GATED_EN(en_dp)) begin
            live[1] <= issue;
            a_r <= rd_a; b_r <= rd_b; tw_r <= tw[t]; tw_d <= tw_r;
            pu[1] <= u; pv[1] <= v;
            for (k = 2; k <= LAT; k = k + 1) begin
                live[k] <= live[k-1]; pu[k] <= pu[k-1]; pv[k] <= pv[k-1];
            end
            sum_d[2] <= sum_a;
            for (k = 3; k < LAT; k = k + 1) sum_d[k] <= sum_d[k-1];
        end
    end

    // control
    always @(posedge gctl) begin
        if (!rst_n) begin
            phase <= IDLE; c <= {HW{1'b0}}; s <= 3'd0; dr <= 3'd0;
            out_valid <= 1'b0; out_a <= {W{1'b0}}; out_b <= {W{1'b0}};
        end else if (`GATED_EN(en_ctl)) begin
            out_valid <= 1'b0;
            case (phase)
            IDLE: if (in_valid) begin phase <= LOAD; c <= c + 1'b1; s <= 3'd0; end
            LOAD: if (in_valid) begin
                c <= c + 1'b1;                     // back to 0 after the last pair
                if (c == N/2 - 1) phase <= COMPUTE;
            end
            COMPUTE: begin
                c <= c + 1'b1;
                if (c == N/2 - 1) begin phase <= DRAIN; dr <= 3'd0; end
            end
            DRAIN: begin
                dr <= dr + 3'd1;
                if (dr == LAT - 1) begin
                    s <= s + 3'd1;
                    phase <= (s == NW - 1) ? UNLOAD : COMPUTE;
                end
            end
            UNLOAD: begin
                out_valid <= 1'b1; out_a <= rd_a; out_b <= rd_b;
                c <= c + 1'b1;
                if (c == N/2 - 1) phase <= IDLE;
            end
            default: phase <= IDLE;
            endcase
        end
    end
endmodule
