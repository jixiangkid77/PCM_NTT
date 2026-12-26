read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26/out/checker3_gated.v
link_design checker_top
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_stream/DUT build/E26.1/sim_checker3_7_zero_delay_E26.vcd
report_power -digits 6
