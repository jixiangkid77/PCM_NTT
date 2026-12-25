read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E21.1/out/protection_all.v
link_design protection_top
create_clock -name clk -period 10 [get_ports clk]
report_net -digits 5 clk
