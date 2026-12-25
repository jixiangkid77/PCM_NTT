read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26/out/checker4_ungated.v
link_design checker4_top
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_stream4/DUT build/E26/power_checker4_ungated_4.vcd
report_power -digits 6
