read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E5.1/out/modadd_q7681.v
link_design modadd
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_modadd/DUT build/E5.1/modadd_q7681.vcd
report_power -digits 6
