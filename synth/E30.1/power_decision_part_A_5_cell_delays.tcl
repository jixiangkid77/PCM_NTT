read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E30.1/out/decision_part_A.v
link_design checker_code4_top
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_code4_edge/DUT build/E30.1/decision_part_A_5_cell_delays.vcd
report_power -digits 6
