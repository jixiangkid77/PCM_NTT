read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E26.3/out/checker4_without_half_turn_pairs_256_points_routed.v
link_design checker4_top
create_clock -name clk -period 10 [get_ports clk]
set_propagated_clock [all_clocks]
set ins [delete_from_list [all_inputs] [get_ports clk]]
set_input_delay 0.35 -clock clk $ins
set_output_delay 0 -clock clk [all_outputs]
set_driving_cell -lib_cell sky130_fd_sc_hd__inv_2 $ins
set_load 0.0176 [all_outputs]
read_spef build/E26.3/checker4_without_half_turn_pairs_256_points.spef
report_worst_slack -max -digits 4
report_worst_slack -min -digits 4
report_checks -path_delay max -digits 4
report_checks -path_delay min -digits 4
report_check_types -max_slew -max_capacitance -violators
report_clock_skew -digits 4
report_net -digits 5 clk
report_parasitic_annotation
write_sdf -divider . -digits 4 build/E26.3/checker4_without_half_turn_pairs_256_points_sta.sdf
