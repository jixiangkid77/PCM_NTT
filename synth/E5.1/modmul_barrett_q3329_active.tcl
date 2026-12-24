read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E5.1/out/modmul_barrett_q3329.v
link_design modmul_barrett
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_modmul_barrett/DUT build/E5.1/modmul_barrett_q3329.vcd
report_power -digits 6
