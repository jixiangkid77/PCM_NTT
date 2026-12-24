// ---------------------------------------------------------------------------
// tb_locator.v -- the locator on known syndromes: none, both boundary coordinates,
// a negative value and a triple without a coordinate.
// ---------------------------------------------------------------------------

`timescale 1ns/1ps

module tb_locator;
  localparam N=256,W=13,Q=7681,NW=8;
  reg clk=0,rst_n=0,start=0;
  reg [W-1:0] s0,s1,s2;
  wire [NW-1:0] location; wire [W-1:0] repair_value;
  wire corrected,reject,clean,valid;
  locator #(.Q(Q),.W(W),.N(N),.NW(NW)) DUT(.clk(clk),.rst_n(rst_n),
    .start(start),.s0(s0),.s1(s1),.s2(s2),.location(location),
    .repair_value(repair_value),.corrected(corrected),.reject(reject),
    .clean(clean),.valid(valid));
  always #5 clk=~clk;
  integer cyc; integer errors; integer t0;
  always @(posedge clk) if(rst_n) cyc<=cyc+1;

  task chk;
    input [W-1:0] a,b,c;
    input integer kind;
    input integer eloc, eval;
    begin
      @(negedge clk); s0=a; s1=b; s2=c; start=1; t0=cyc;
      @(negedge clk); start=0;
      wait(valid==1); @(posedge clk);
      $display("    s=(%0d,%0d,%0d) -> clean=%0b corr=%0b rej=%0b loc=%0d val=%0d  cycles=%0d",
               a,b,c,clean,corrected,reject,location,repair_value,cyc-t0);
      if (kind==0 && !clean) begin $display("      MISMATCH want clean"); errors=errors+1; end
      if (kind==1 && (!corrected || location!==eloc[NW-1:0] || repair_value!==eval[W-1:0]))
        begin $display("      MISMATCH want corrected at %0d val %0d",eloc,eval); errors=errors+1; end
      if (kind==2 && !reject) begin $display("      MISMATCH want reject"); errors=errors+1; end
      repeat(3) @(posedge clk);
    end
  endtask

  initial begin
    cyc=0; errors=0;
    repeat(4) @(posedge clk); rst_n=1;
    $display("  LOCATOR contract");
    chk(13'd0,    13'd0,    13'd0,    0, 0, 0);
    chk(13'd128,  13'd128,  13'd128,  1, 0, 128);
    chk(13'd1980, 13'd1723, 13'd611,  1, 1, 1980);
    chk(13'd1,    13'd2880, 13'd6601, 1, 37, 1);
    chk(13'd1912, 13'd1105, 13'd6548, 1, 255, 1912);
    chk(13'd7553, 13'd3055, 13'd5876, 1, 93, 7553);
    chk(13'd5701, 13'd3504, 13'd5111, 1, 150, 5701);
    chk(13'd1234, 13'd5678, 13'd4321, 2, 0, 0);
    $display("  LOCATOR errors=%0d  %s", errors, (errors==0)?"PASS":"FAIL");
    $finish;
  end
  initial begin #8000000; $display("  LOCATOR TIMEOUT"); $finish; end
endmodule
