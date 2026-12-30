read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26.7/out/first_output_dsa16c.v
link_design input_row
create_clock -name clk -period 15 [get_ports clk]
read_vcd -scope tb_input_row/DUT build/E26.7/first_output_dsa16c_0_cell_delays.vcd
report_power -digits 6
