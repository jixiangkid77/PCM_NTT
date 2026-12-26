read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26/out/checker4_gated.v
link_design checker4_top
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_stream4_edge/DUT build/E26.1/sim_checker4_4_cell_delays_edge_0.35ns.vcd
report_power -digits 6
