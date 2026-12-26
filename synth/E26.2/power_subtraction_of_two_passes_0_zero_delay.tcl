read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26.2/out/subtraction_of_two_passes.v
link_design split_subtract
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_split/DUT build/E26.2/subtraction_of_two_passes_0_zero_delay.vcd
report_power -digits 6
