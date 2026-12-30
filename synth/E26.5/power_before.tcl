read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26/out/ntt_gated.v
link_design ntt_top
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_ntt_edge/DUT build/E26.5/sim_ntt_0_cell_delays_edge_0.35ns.vcd
report_power -digits 8
report_power -instances [get_cells *] -digits 10
