read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26.1/out/reduce.v
link_design reduce_fold
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_reduce/DUT build/E26.2/reduction_of_a_stage_output_0_cell_delays.vcd
report_power -digits 6
