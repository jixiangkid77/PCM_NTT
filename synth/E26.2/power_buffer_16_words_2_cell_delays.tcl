read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26.2/out/buffer_16_words.v
link_design output_buffer
create_clock -name clk -period 10 [get_ports clk]
read_vcd -scope tb_buffer/DUT build/E26.2/buffer_16_words_2_cell_delays.vcd
report_power -digits 6
