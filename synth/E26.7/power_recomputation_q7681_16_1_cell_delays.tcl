read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26.7/out/recomputation_q7681_16.v
link_design ntt_small
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_small/DUT build/E26.7/recomputation_q7681_16_1_cell_delays.vcd
report_power -digits 6
