read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26.2/out/two_buffers.v
link_design output_buffer_pair
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_pair/DUT build/E26.2/two_buffers_1_cell_delays.vcd
report_power -digits 6
