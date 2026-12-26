read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26.1/out/reduce.v
link_design reduce_fold
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_reduce/DUT build/E26.1/sim_reduce_0_cell_delays_edge_0.35ns.vcd
report_power -digits 6
