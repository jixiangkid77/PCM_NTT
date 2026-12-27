read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E30.1/out/reduction_ABN_part_A.v
link_design reduce_code
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_reduce_code/DUT build/E30.1/reduction_ABN_part_A_0_cell_delays.vcd
report_power -digits 6
