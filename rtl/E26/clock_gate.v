// ---------------------------------------------------------------------------
// clock_gate.v -- integrated clock gate: gclk follows clk in cycles where en
// was high before the rising edge
//
// For synthesis (GATE_CELL defined) it is the library cell; otherwise the same
// function: a latch open while clk is low, and an AND.
// With NO_GATING defined the gate passes clk, and every register keeps its
// enable as a multiplexer instead (macro GATED_EN), so both builds compute the
// same values.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifdef NO_GATING
  `define GATED_EN(e) (e)
`else
  `define GATED_EN(e) 1'b1
`endif

module clock_gate (
    input  wire clk,
    input  wire en,
    output wire gclk
);
`ifdef NO_GATING
    assign gclk = clk;
`elsif GATE_CELL
    sky130_fd_sc_hd__dlclkp_1 u_icg (.GCLK(gclk), .GATE(en), .CLK(clk));
`else
    reg en_l;
    always @(*) if (!clk) en_l = en;
    assign gclk = clk & en_l;
`endif
endmodule
