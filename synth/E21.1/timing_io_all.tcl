read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E21.1/out/protection_all.v
link_design protection_top
create_clock -name clk -period 10 [get_ports clk]
set_input_delay 0 -clock clk [delete_from_list [all_inputs] [get_ports clk]]
set_output_delay 0 -clock clk [all_outputs]
report_checks -path_delay max -digits 4
report_worst_slack -max -digits 4
