read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E5.1/out/shift_accum_horner_q3329.v
link_design shift_accum_horner
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_shift_accum_horner/DUT build/E5.1/shift_accum_horner_q3329.vcd
report_power -digits 6
