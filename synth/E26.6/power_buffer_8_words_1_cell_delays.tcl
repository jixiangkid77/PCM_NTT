read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26.6/out/buffer_8_words.v
link_design output_buffer
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_buffer/DUT build/E26.6/buffer_8_words_1_cell_delays.vcd
report_power -digits 6
