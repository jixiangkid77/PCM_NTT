read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E5.1/out/protection_flat.v
link_design protection_top
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_protection_power/DUT build/E5.1/phase_b.vcd
report_power -digits 6
