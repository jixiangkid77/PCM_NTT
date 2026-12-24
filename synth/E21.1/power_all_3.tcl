read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E21.1/out/protection_all.v
link_design protection_top
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_transaction/DUT build/E21.1/all_3.vcd
report_power -digits 6
