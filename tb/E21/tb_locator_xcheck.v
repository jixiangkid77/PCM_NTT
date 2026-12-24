// ---------------------------------------------------------------------------
// tb_locator_xcheck.v -- the locator against the verdict, coordinate and value of a list
// of cases (+VEC=<file>, one 64-bit word per case).
// ---------------------------------------------------------------------------

`timescale 1ns/1ps

module tb_locator_xcheck;
  localparam N = 256, W = 13, Q = 7681, NW = 8;
  localparam MAXC = 4096;

  reg clk = 0, rst_n = 0, start = 0;
  reg [W-1:0] s0, s1, s2;
  wire [NW-1:0] location;
  wire [W-1:0]  repair_value;
  wire corrected, reject, clean, valid;

  locator #(.Q(Q), .W(W), .N(N), .NW(NW)) DUT (
    .clk(clk), .rst_n(rst_n), .start(start),
    .s0(s0), .s1(s1), .s2(s2), .location(location),
    .repair_value(repair_value), .corrected(corrected),
    .reject(reject), .clean(clean), .valid(valid));

  always #5 clk = ~clk;

  reg [63:0] vec [0:MAXC-1];
  reg [1023:0] vecfile;
  integer c, ncase, nbad, nclean, ncorr, nrej;
  reg [1:0]    e_kind;
  reg [NW-1:0] e_loc;
  reg [W-1:0]  e_val;
  reg [1:0]    g_kind;

  initial begin
    for (c = 0; c < MAXC; c = c + 1) vec[c] = 64'bx;
    if (!$value$plusargs("VEC=%s", vecfile)) vecfile = "vec_xcheck.hex";
    $readmemh(vecfile, vec);

    ncase = 0; nbad = 0; nclean = 0; ncorr = 0; nrej = 0;
    repeat (4) @(posedge clk); rst_n = 1;
    $display("  locator against the model");

    for (c = 0; c < MAXC; c = c + 1) begin
      if (^vec[c] === 1'bx) c = MAXC;
      else begin
        e_kind = vec[c][24:23];
        e_loc  = vec[c][22:15];
        e_val  = vec[c][14:2];

        wait (valid == 0);
        @(negedge clk);
        s0 = vec[c][63:51]; s1 = vec[c][50:38]; s2 = vec[c][37:25];
        start = 1;
        @(negedge clk); start = 0;
        wait (valid == 1); @(posedge clk);

        g_kind = clean ? 2'd0 : (corrected ? 2'd1 : 2'd2);
        ncase = ncase + 1;
        if (g_kind == 2'd0) nclean = nclean + 1;
        if (g_kind == 2'd1) ncorr  = ncorr  + 1;
        if (g_kind == 2'd2) nrej   = nrej   + 1;

        if (g_kind !== e_kind) begin
          nbad = nbad + 1;
          $display("    case %0d VERDICT DIFFERS: model %0d, rtl %0d, s=(%0d,%0d,%0d)",
                   c, e_kind, g_kind, s0, s1, s2);
        end else if (e_kind == 2'd1 &&
                     (location !== e_loc || repair_value !== e_val)) begin
          nbad = nbad + 1;
          $display("    case %0d CORRECTION DIFFERS: model (%0d,%0d), rtl (%0d,%0d)",
                   c, e_loc, e_val, location, repair_value);
        end

        repeat (3) @(posedge clk);
      end
    end

    $display("    %0d cases: %0d clean, %0d corrected, %0d rejected",
             ncase, nclean, ncorr, nrej);
    if (ncase == 0)
      $display("    NO CASES READ. Check the path given by +VEC=");
    else if (nbad == 0)
      $display("    PASS, the circuit and the model agree on every case");
    else
      $display("    FAIL, %0d of %0d cases differ", nbad, ncase);
    $finish;
  end

  initial begin
    #200000000;
    $display("    XCHECK TIMEOUT after %0d cases", ncase);
    $finish;
  end
endmodule
