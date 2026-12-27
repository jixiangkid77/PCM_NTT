read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E30.1/out/decoders_ABN_part_B.v
link_design code_front
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_front/DUT build/E30.1/decoders_ABN_part_B_2_cell_delays.vcd
report_power -digits 6
