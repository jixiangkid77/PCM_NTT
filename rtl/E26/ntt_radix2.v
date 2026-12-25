// ---------------------------------------------------------------------------
// ntt_radix2.v -- the digital transform the checker is compared against:
// y_k = sum_j omega^(j k) x_j mod Q, N = 256, one radix-2 butterfly
//
// Decimation in frequency (Gentleman-Sande), in place, inputs in natural order,
// results in bit-reversed positions and read out in natural order:
//     stage s = 0..7, h = N / 2^(s+1), butterfly c = 0..N/2-1 with
//     j = c mod h, u = (c - j) * 2 + j, v = u + h, twiddle omega^(j 2^s),
//     (a, b) <- (a + b, (a - b) * omega^(j 2^s)).
// The memory is two banks of N/2 words; a word at address a lies in bank
// parity(a) at index a >> 1. The two operands of a butterfly differ in one
// address bit, so they are always in different banks, and each bank serves one
// read and one write per cycle. The same holds for two consecutive inputs and
// for the two outputs y[2m], y[2m+1], so loading and reading out move two
// words per cycle.
//
// One butterfly is issued per cycle. A result is written five cycles after its
// operands are read (read register, add/subtract, three multiplier stages); in
// this order of butterflies no operand of a stage is read before the previous
// stage has written it, so the stages follow each other without a pause.
//
// Every storage word has its own clock gate, opened only in the cycle it is
// written; the datapath is clocked while butterflies are in flight.
//
// Phases: IDLE -> LOAD (N/2 cycles) -> COMPUTE (8 x N/2 issues) -> DRAIN (5)
//         -> UNLOAD (N/2 cycles) -> IDLE
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef Q_MODULUS
  `define Q_MODULUS 7681
  `define Q_WIDTH   13
`endif
`ifndef TAB_TW
  `define TAB_TW "rtl/E26/tab_tw.hex"
`endif

// ===========================================================================
// ntt_bank -- N/2 words, one combinational read port, one write port
// ===========================================================================
module ntt_bank #(
    parameter integer W     = `Q_WIDTH,
    parameter integer WORDS = 128,
    parameter integer IW    = 7
) (
    input  wire          clk,
    input  wire          we,
    input  wire [IW-1:0] widx,
    input  wire [W-1:0]  wdata,
    input  wire [IW-1:0] ridx,
    output wire [W-1:0]  rdata
);
    // With clock gates the write data go straight to the D inputs of all words; one
    // buffer per bit and group of 16 words keeps each net to 16 loads. Without them the
    // multiplexers of the enables take that place and the mapping buffers their inputs.
    localparam integer GROUP = 16;
    wire [W*(WORDS/GROUP)-1:0] wgroup;
    wire [W-1:0] word [0:WORDS-1];
    genvar i, b;
    generate
        for (i = 0; i < WORDS / GROUP; i = i + 1) begin : g_group
            for (b = 0; b < W; b = b + 1) begin : g_bit
`ifdef GATE_CELL
                sky130_fd_sc_hd__buf_2 u_buf (.A(wdata[b]), .X(wgroup[i*W + b]));
`else
                assign wgroup[i*W + b] = wdata[b];
`endif
            end
        end
        for (i = 0; i < WORDS; i = i + 1) begin : g_word
            wire sel = we && (widx == i);
            wire gclk;
            reg  [W-1:0] q;
            clock_gate u_cg (.clk(clk), .en(sel), .gclk(gclk));
            always @(posedge gclk) if (`GATED_EN(sel)) q <= wgroup[(i / GROUP) * W +: W];
            assign word[i] = q;
        end
    endgenerate
    assign rdata = word[ridx];
endmodule

// ===========================================================================
// ntt_top
//   in_valid, in_a, in_b : x[2m], x[2m+1] for m = 0..N/2-1, one pair per cycle
//   out_valid, out_a, out_b : y[2m], y[2m+1] in the same order
// ===========================================================================
module ntt_top #(
    parameter integer Q = `Q_MODULUS,
    parameter integer W = `Q_WIDTH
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
    localparam integer LAT = 5;                    // read to write

    reg [2:0] phase;
    reg [6:0] c;                                   // butterfly, input pair or output pair
    reg [2:0] s;                                   // stage
    reg [2:0] dr;                                  // drain count

    reg [W-1:0] tw [0:127];
    initial $readmemh(`TAB_TW, tw);

    assign busy = (phase != IDLE);

    // ---- issue addresses ---------------------------------------------------
    wire [7:0] h    = 8'd128 >> s;
    wire [6:0] low  = h[6:0] - 7'd1;               // h - 1 below 128; 127 when h = 128
    wire [6:0] lmsk = (s == 3'd0) ? 7'h7f : low;
    wire [7:0] u    = {(c & ~lmsk), 1'b0} | {1'b0, c & lmsk};
    wire [7:0] v    = u | h;
    wire [6:0] t    = (c << s);
    wire       pu   = ^u;                          // bank of u; v is in the other

    // read-out addresses: y[2m] at bitrev(2m) = {0, rev(m)}, y[2m+1] at {1, rev(m)}
    wire [6:0] rv;
    genvar g;
    generate for (g = 0; g < 7; g = g + 1) begin : g_rev
        assign rv[g] = c[6-g];
    end endgenerate
    wire pm = ^c;                                  // parity of 2m and of bitrev(2m)

    // ---- write-back stage, LAT cycles after issue ---------------------------
    reg  [7:0]   pu_u [1:LAT], pu_v [1:LAT];       // address pipeline
    reg  [LAT:1] pv;                               // butterfly in flight
    reg  [W-1:0] a_r, b_r, tw_r, tw_d;
    reg  [W-1:0] sum_d [2:LAT-1];
    wire [W-1:0] sum_a, diff_a, prod;
    wire         v_sum, v_diff, v_prod;
    wire [7:0]   wu = pu_u[LAT], wv = pu_v[LAT];
    wire         wb = pv[LAT];

    // ---- banks ---------------------------------------------------------------
    reg          we0, we1;
    reg  [6:0]   wi0, wi1, ri0, ri1;
    reg  [W-1:0] wd0, wd1;
    wire [W-1:0] rd0, rd1;
    ntt_bank #(.W(W)) u_b0 (.clk(clk), .we(we0), .widx(wi0), .wdata(wd0), .ridx(ri0), .rdata(rd0));
    ntt_bank #(.W(W)) u_b1 (.clk(clk), .we(we1), .widx(wi1), .wdata(wd1), .ridx(ri1), .rdata(rd1));

    always @(*) begin
        we0 = 1'b0; we1 = 1'b0;
        wi0 = 7'd0; wi1 = 7'd0; wd0 = {W{1'b0}}; wd1 = {W{1'b0}};
        ri0 = 7'd0; ri1 = 7'd0;
        if ((phase == IDLE || phase == LOAD) && in_valid) begin
            we0 = 1'b1; we1 = 1'b1; wi0 = c; wi1 = c;
            wd0 = pm ? in_b : in_a;                // x[2m] lies in bank parity(m)
            wd1 = pm ? in_a : in_b;
        end else if (wb) begin
            we0 = 1'b1; we1 = 1'b1;
            if (^wu) begin wi1 = wu[7:1]; wd1 = sum_d[LAT-1]; wi0 = wv[7:1]; wd0 = prod; end
            else     begin wi0 = wu[7:1]; wd0 = sum_d[LAT-1]; wi1 = wv[7:1]; wd1 = prod; end
        end
        if (phase == COMPUTE) begin
            if (pu) begin ri1 = u[7:1]; ri0 = v[7:1]; end
            else    begin ri0 = u[7:1]; ri1 = v[7:1]; end
        end else if (phase == UNLOAD) begin
            if (pm) begin ri1 = {1'b0, rv[6:1]}; ri0 = {1'b1, rv[6:1]}; end
            else    begin ri0 = {1'b0, rv[6:1]}; ri1 = {1'b1, rv[6:1]}; end
        end
    end

    // ---- datapath, clocked while butterflies are in flight -------------------
    wire issue = (phase == COMPUTE);
    wire en_dp = !rst_n || issue || (phase == DRAIN);
    wire gdp;
    clock_gate u_cg_dp (.clk(clk), .en(en_dp), .gclk(gdp));

    modadd         #(.Q(Q), .W(W)) u_add (.clk(gdp), .rst_n(rst_n), .in_valid(pv[1]),
                                          .a(a_r), .b(b_r), .r(sum_a), .out_valid(v_sum));
    modsub         #(.Q(Q), .W(W)) u_sub (.clk(gdp), .rst_n(rst_n), .in_valid(pv[1]),
                                          .a(a_r), .b(b_r), .r(diff_a), .out_valid(v_diff));
    modmul_barrett #(.Q(Q), .W(W)) u_mul (.clk(gdp), .rst_n(rst_n), .in_valid(v_diff),
                                          .a(diff_a), .b(tw_d), .r(prod), .out_valid(v_prod));

    integer k;
    always @(posedge gdp) begin
        if (!rst_n) begin
            pv <= {LAT{1'b0}};
        end else if (`GATED_EN(en_dp)) begin
            // stage 1: operands, twiddle and addresses of the butterfly issued now
            pv[1]   <= issue;
            a_r     <= pu ? rd1 : rd0;
            b_r     <= pu ? rd0 : rd1;
            tw_r    <= tw[t];
            pu_u[1] <= u; pu_v[1] <= v;
            // stage 2: sum and difference; the twiddle follows the difference
            tw_d    <= tw_r;
            for (k = 2; k <= LAT; k = k + 1) begin
                pv[k] <= pv[k-1]; pu_u[k] <= pu_u[k-1]; pu_v[k] <= pu_v[k-1];
            end
            sum_d[2] <= sum_a;
            for (k = 3; k < LAT; k = k + 1) sum_d[k] <= sum_d[k-1];
        end
    end

    // ---- control, clocked outside IDLE -----------------------------------------
    wire en_ctl = !rst_n || busy || in_valid || out_valid;
    wire gctl;
    clock_gate u_cg_ctl (.clk(clk), .en(en_ctl), .gclk(gctl));

    always @(posedge gctl) begin
        if (!rst_n) begin
            phase <= IDLE; c <= 7'd0; s <= 3'd0; dr <= 3'd0;
            out_valid <= 1'b0; out_a <= {W{1'b0}}; out_b <= {W{1'b0}};
        end else if (`GATED_EN(en_ctl)) begin
            out_valid <= 1'b0;
            case (phase)
            IDLE: if (in_valid) begin phase <= LOAD; c <= 7'd1; end
            LOAD: if (in_valid) begin
                c <= c + 7'd1;
                if (c == 7'd127) begin phase <= COMPUTE; s <= 3'd0; end
            end
            COMPUTE: begin
                c <= c + 7'd1;
                if (c == 7'd127) begin
                    s <= s + 3'd1;
                    if (s == 3'd7) begin phase <= DRAIN; dr <= 3'd0; end
                end
            end
            DRAIN: begin
                dr <= dr + 3'd1;
                if (dr == LAT - 1) begin phase <= UNLOAD; c <= 7'd0; end
            end
            UNLOAD: begin
                out_valid <= 1'b1;
                out_a <= pm ? rd1 : rd0;
                out_b <= pm ? rd0 : rd1;
                c <= c + 7'd1;
                if (c == 7'd127) phase <= IDLE;
            end
            default: phase <= IDLE;
            endcase
        end
    end
endmodule
