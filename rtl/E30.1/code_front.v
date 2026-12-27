// ---------------------------------------------------------------------------
// code_front.v -- the decoder of a code on every digit output of the array, in
// front of the references
//
// The array stores A B W. For input digit d, output i is Y = A B y + E with E the
// sum of level x 2^(C s) over its wrong decisions (slice s, C bits per cell). A
// lane takes one Y per cycle:
//   stage 1  the residues of Y mod A (and mod B), each from tables of six bits of
//            Y added up, and three conditional subtractions;
//   stage 2  a residue other than 0: that of one decision wrong by one level,
//            +-2^(C s), names slice and sign; any other, or one mod B that does
//            not fit, flags the output.
// Y itself goes to the adder over the digits that the array has anyway; what a
// lane names is one more addition there, -+2^(C s + d) to the sum of the output.
// Without an error nothing after stage 1 switches. A B is divided out where the
// sum is reduced (reduce_code.v).
// LANES outputs of one digit enter together: lane l holds output LANES g + l of
// group g. Two different outputs with a flag are kept, more are counted as 3; the
// list is cleared by `begin_t`, which comes with the first group of a transform.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef CODE_A
  `define CODE_A 27
  `define CODE_B 1
  `define CODE_C 2          // bits per cell
  `define CODE_S 9          // slices of A B W
  `define CODE_YW 27        // bits of a digit output
  `define CODE_LANES 4
`endif
`ifndef N_WIDTH
  `define N_WIDTH 8
`endif

// y mod M, combinational
module residue #(
    parameter integer M  = 27,
    parameter integer MW = 5,
    parameter integer YW = 26
) (
    input  wire [YW-1:0] y,
    output wire [MW-1:0] r
);
    function integer power_of_two;               // 2^k mod M
        input integer k_in;
        integer i, t;
        begin
            t = 1 % M;
            for (i = 0; i < k_in; i = i + 1) t = (t * 2) % M;
            power_of_two = t;
        end
    endfunction

    localparam integer CHUNKS = (YW + 5) / 6;
    localparam integer SW     = MW + 3;          // at most five chunks: below 8 M
    wire [6*CHUNKS-1:0] v = {{(6*CHUNKS-YW){1'b0}}, y};
    wire [SW-1:0] part [0:CHUNKS-1];
    genvar g;
    generate
        for (g = 0; g < CHUNKS; g = g + 1) begin : g_chunk
            reg [MW-1:0] tab [0:63];             // (six bits) x 2^(6 g) mod M
            integer i;
            initial for (i = 0; i < 64; i = i + 1) tab[i] = (i * power_of_two(6 * g)) % M;
            assign part[g] = {3'b000, tab[v[6*g +: 6]]};
        end
    endgenerate
    reg [SW-1:0] t;
    integer k;
    always @* begin
        t = {SW{1'b0}};
        for (k = 0; k < CHUNKS; k = k + 1) t = t + part[k];
        if (t >= 4 * M) t = t - 4 * M;
        if (t >= 2 * M) t = t - 2 * M;
        if (t >= M)     t = t - M;
    end
    assign r = t[MW-1:0];
endmodule

module code_lane #(
    parameter integer A  = `CODE_A,
    parameter integer B  = `CODE_B,
    parameter integer C  = `CODE_C,
    parameter integer S  = `CODE_S,
    parameter integer YW = `CODE_YW
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          in_valid,
    input  wire [YW-1:0] y,
    output reg           wrong,                  // the output of two cycles ago has an error
    output reg  [S-1:0]  slice,                  // the slice that is named, one bit each
    output reg           minus,                  // and the sign of its error
    output reg           flag                    // or no decision explains the residue
);
    localparam integer AW = $clog2(A);
    localparam integer BW = (B > 1) ? $clog2(B) : 1;

    function integer power_mod;                  // 2^k mod m
        input integer k_in, m;
        integer i, t;
        begin
            t = 1 % m;
            for (i = 0; i < k_in; i = i + 1) t = (t * 2) % m;
            power_mod = t;
        end
    endfunction

    wire [AW-1:0] ra;
    residue #(.M(A), .MW(AW), .YW(YW)) u_a (.y(y), .r(ra));
    wire [BW-1:0] rb;
    generate
        if (B > 1) begin : g_b
            residue #(.M(B), .MW(BW), .YW(YW)) u_b (.y(y), .r(rb));
        end else assign rb = 1'b0;
    endgenerate

    reg  [AW-1:0] a1;                            // stage 1
    reg  [BW-1:0] b1;
    reg           ok;

    reg  [S-1:0]  named;
    reg           below;                         // a level too few
    reg  [BW-1:0] eb;                            // the named value mod B
    integer k;
    always @* begin
        named = {S{1'b0}}; below = 1'b0; eb = {BW{1'b0}};
        for (k = 0; k < S; k = k + 1) begin
            if (a1 == power_mod(C * k, A)) begin
                named[k] = 1'b1;
                if (B > 1) eb = eb | power_mod(C * k, B);
            end
            if (a1 == A - power_mod(C * k, A)) begin
                named[k] = 1'b1; below = 1'b1;
                if (B > 1) eb = eb | (B - power_mod(C * k, B)) % B;
            end
        end
    end
    wire error = ok && (a1 != 0 || b1 != 0);

    wire gclk1, gclk2;
    clock_gate u_cg1 (.clk(clk), .en(in_valid), .gclk(gclk1));
    clock_gate u_cg2 (.clk(clk), .en(error),    .gclk(gclk2));
    always @(posedge clk) begin
        if (!rst_n) begin ok <= 1'b0; wrong <= 1'b0; end
        else begin ok <= in_valid; wrong <= error; end
    end
    always @(posedge gclk1) if (`GATED_EN(in_valid)) begin a1 <= ra; b1 <= rb; end
    always @(posedge gclk2) if (`GATED_EN(error)) begin
        slice <= named; minus <= below; flag <= !(|named) || (b1 != eb);
    end
endmodule

module code_front #(
    parameter integer LANES = `CODE_LANES,
    parameter integer YW    = `CODE_YW,
    parameter integer NW    = `N_WIDTH,
    parameter integer S     = `CODE_S,
    parameter integer LW    = (LANES > 1) ? $clog2(LANES) : 0,
    parameter integer GW    = NW - LW
) (
    input  wire                clk,
    input  wire                rst_n,
    input  wire                begin_t,          // with the first group of a transform
    input  wire                in_valid,
    input  wire [GW-1:0]       group,            // the outputs are LANES group + lane
    input  wire [LANES*YW-1:0] y,
    output reg                 out_valid,        // two cycles after in_valid
    output wire [LANES-1:0]    wrong,
    output wire [LANES*S-1:0]  slice,
    output wire [LANES-1:0]    minus,
    output wire [LANES-1:0]    flag,             // of the outputs that are wrong
    output reg  [1:0]          flags,            // different outputs with a flag, 3: more than two
    output reg  [NW-1:0]       first,
    output reg  [NW-1:0]       second
);
    genvar g;
    generate
        for (g = 0; g < LANES; g = g + 1) begin : g_lane
            code_lane u_lane (.clk(clk), .rst_n(rst_n), .in_valid(in_valid), .y(y[g*YW +: YW]), .wrong(wrong[g]),
                              .slice(slice[g*S +: S]), .minus(minus[g]), .flag(flag[g]));
        end
    endgenerate

    // the group and the begin travel with the lanes
    reg [GW-1:0] g1, g2;
    reg          b1, b2, i1;
    wire gclk1, gclk2;
    clock_gate u_cg1 (.clk(clk), .en(in_valid), .gclk(gclk1));
    clock_gate u_cg2 (.clk(clk), .en(i1),       .gclk(gclk2));
    always @(posedge clk) begin
        if (!rst_n) begin i1 <= 1'b0; out_valid <= 1'b0; end
        else begin i1 <= in_valid; out_valid <= i1; end
    end
    always @(posedge gclk1) if (`GATED_EN(in_valid)) begin g1 <= group; b1 <= begin_t; end
    always @(posedge gclk2) if (`GATED_EN(i1)) begin g2 <= g1; b2 <= b1; end

    reg [1:0]    n;
    reg [NW-1:0] f0, f1, at;
    integer l;
    always @* begin
        n = b2 ? 2'd0 : flags; f0 = first; f1 = second;
        for (l = 0; l < LANES; l = l + 1) begin
            at = g2 * LANES + l;
            if (wrong[l] && flag[l] && !(n != 2'd0 && f0 == at) && !(n[1] && f1 == at)) begin
                if (n == 2'd0) f0 = at;
                if (n == 2'd1) f1 = at;
                if (n != 2'd3) n = n + 2'd1;
            end
        end
    end
    wire en = !rst_n || (out_valid && (b2 || (|(wrong & flag))));
    wire gclk3;
    clock_gate u_cg3 (.clk(clk), .en(en), .gclk(gclk3));
    always @(posedge gclk3) begin
        if (!rst_n) begin flags <= 2'd0; first <= {NW{1'b0}}; second <= {NW{1'b0}}; end
        else if (`GATED_EN(en)) begin flags <= n; first <= f0; second <= f1; end
    end
endmodule
