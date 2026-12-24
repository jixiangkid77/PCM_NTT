// ---------------------------------------------------------------------------
// tb_repair.v -- the repair request: raised with valid only, and without the
// location of an earlier request after a rejection.
// ---------------------------------------------------------------------------

`timescale 1ns/1ps

module tb_repair;
  localparam W=13,NW=8;
  reg clk=0,rst_n=0,corrected=0,valid=0;
  reg [NW-1:0] location=0; reg [W-1:0] repair_value=0;
  wire [NW-1:0] rp_addr; wire [W-1:0] rp_delta; wire rp_req;
  repair #(.W(W),.NW(NW)) DUT(.clk(clk),.rst_n(rst_n),.corrected(corrected),
    .valid(valid),.location(location),.repair_value(repair_value),
    .rp_addr(rp_addr),.rp_delta(rp_delta),.rp_req(rp_req));
  always #5 clk=~clk;
  integer errors;

  task present;
    input integer corr, vld, loc, val;
    input integer want_req, want_loc, want_val;
    input [64*8-1:0] name;
    begin
      @(negedge clk);
      corrected = corr[0]; valid = vld[0];
      location = loc[NW-1:0]; repair_value = val[W-1:0];
      @(negedge clk);
      corrected = 1'b0; valid = 1'b0;
      @(posedge clk);
      $display("    %0s: rp_req=%0b addr=%0d delta=%0d", name, rp_req, rp_addr, rp_delta);
      if (rp_req !== want_req[0]) begin
        $display("      MISMATCH req want %0d", want_req); errors=errors+1; end
      if (want_req && (rp_addr !== want_loc[NW-1:0] || rp_delta !== want_val[W-1:0])) begin
        $display("      MISMATCH addr/delta want %0d/%0d", want_loc, want_val);
        errors=errors+1; end
      repeat(2) @(posedge clk);
    end
  endtask

  initial begin
    errors=0;
    repeat(4) @(posedge clk); rst_n=1;
    $display("  REPAIR contract");
    present(0,1,  0,   0, 0,  0,   0, "clean, no request");
    present(1,1,  0, 128, 1,  0, 128, "corrected at i=0");
    present(1,1,255,1912, 1,255,1912, "corrected at i=255");
    present(1,1, 93,7553, 1, 93,7553, "negative residue");
    present(0,1, 93,7553, 0,  0,   0, "reject, no request");

    present(1,0, 17,  99, 0,  0,   0, "corrected without valid");

    present(0,1,  0,   0, 0,  0,   0, "no residue after reject");
    $display("  REPAIR errors=%0d  %s", errors, (errors==0)?"PASS":"FAIL");
    $finish;
  end
  initial begin #200000; $display("  REPAIR TIMEOUT"); $finish; end
endmodule
