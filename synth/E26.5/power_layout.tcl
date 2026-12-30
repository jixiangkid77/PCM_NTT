read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26.3/out/digital_transform_routed.v
link_design ntt_top
create_clock -name clk -period 10 [get_ports clk]
set_propagated_clock [all_clocks]
read_spef build/E26.3/digital_transform.spef
read_vcd -scope tb_ntt_edge/DUT build/E26.5/sim_ntt_0_cell_delays_edge_0.35ns.vcd
report_power -digits 8
report_power -instances [get_cells *] -digits 10
