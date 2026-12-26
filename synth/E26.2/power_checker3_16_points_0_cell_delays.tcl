read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26.2/out/checker3_16_points.v
link_design checker_top
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_stream_edge/DUT build/E26.2/checker3_16_points_0_cell_delays.vcd
report_power -digits 6
