read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26.1/out/buffer.v
link_design output_buffer
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_buffer/DUT build/E26.1/sim_buffer_2_cell_delays_edge_0.35ns.vcd
report_power -digits 6
