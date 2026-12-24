read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E5.1/out/protection_flat.v
link_design protection_top
create_clock -name clk -period 10 [get_ports clk]
report_checks -path_delay max -digits 4
report_worst_slack -max -digits 4
