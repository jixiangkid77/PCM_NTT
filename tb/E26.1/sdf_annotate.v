// ---------------------------------------------------------------------------
// sdf_annotate.v -- a second top level that annotates the delays of the cells
// to the circuit DUT of the testbench TB (a define):  +SDF=<file>
// ---------------------------------------------------------------------------
`timescale 1ns / 1ps

module sdf_annotate;
    reg [1023:0] f;
    initial if ($value$plusargs("SDF=%s", f)) $sdf_annotate(f, `TB.DUT);
endmodule
