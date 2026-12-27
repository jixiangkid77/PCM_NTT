read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E27.2/out/checker4_without_half_turn_pairs_256_points.v
link_design checker4_top
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_stream4_edge/DUT build/E27.2/checker4_without_half_turn_pairs_256_points_4_cell_delays.vcd
report_power -digits 6
