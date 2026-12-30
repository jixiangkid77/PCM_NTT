# checker4_without_half_turn_pairs_256_points: floorplan to extracted wires
set P build/E26.3/platform
set_thread_count 2
read_lef $P/sky130_fd_sc_hd.tlef
read_lef $P/sky130_fd_sc_hd_merged.lef
read_liberty synth/sky130_fd_sc_hd__tt_025C_1v80.lib
read_verilog synth/E27.2/out/checker4_without_half_turn_pairs_256_points.v
link_design checker4_top
create_clock -name clk -period 10 [get_ports clk]
set ins [delete_from_list [all_inputs] [get_ports clk]]
set_input_delay 0.35 -clock clk $ins
set_output_delay 0 -clock clk [all_outputs]
set_driving_cell -lib_cell sky130_fd_sc_hd__inv_2 $ins
set_load 0.0176 [all_outputs]
set_dont_use [get_lib_cells {sky130_fd_sc_hd__probe* sky130_fd_sc_hd__lpflow*}]
initialize_floorplan -utilization 30 -aspect_ratio 1 -core_space 10 -site unithd
source $P/make_tracks.tcl
source $P/setRC.tcl
insert_tiecells sky130_fd_sc_hd__conb_1/LO -prefix TIE_ZERO_
insert_tiecells sky130_fd_sc_hd__conb_1/HI -prefix TIE_ONE_
tapcell -distance 14 -tapcell_master sky130_fd_sc_hd__tapvpwrvgnd_1
source $P/global_connect.tcl
source $P/pdn.tcl
pdngen
place_pins -hor_layers met3 -ver_layers met2
set_placement_padding -global -left 1 -right 1
global_placement -density 0.5 -routability_driven -pad_left 1 -pad_right 1
repair_tie_fanout sky130_fd_sc_hd__conb_1/LO
repair_tie_fanout sky130_fd_sc_hd__conb_1/HI
estimate_parasitics -placement
repair_design
detailed_placement
clock_tree_synthesis -clk_nets {clk u_decide.gclk u_stream.gclk} -buf_list {sky130_fd_sc_hd__clkbuf_4 sky130_fd_sc_hd__clkbuf_8} -root_buf sky130_fd_sc_hd__clkbuf_16
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_clock_nets
detailed_placement
estimate_parasitics -placement
repair_timing -setup -skip_pin_swap -skip_gate_cloning
repair_timing -hold -hold_margin 0.25
detailed_placement
check_placement
set_routing_layers -signal met1-met5 -clock met3-met5
set_global_routing_layer_adjustment met1-met5 0.3
global_route -congestion_iterations 100
repair_antennas sky130_fd_sc_hd__diode_2 -iterations 5
check_placement
detailed_route -output_drc build/E26.3/checker4_without_half_turn_pairs_256_points_drc.txt -verbose 1 -bottom_routing_layer met1 -top_routing_layer met5 -droute_end_iter 64
check_antennas
filler_placement {sky130_fd_sc_hd__fill_1 sky130_fd_sc_hd__fill_2 sky130_fd_sc_hd__fill_4 sky130_fd_sc_hd__fill_8}
define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $P/rcx_patterns.rules
write_spef build/E26.3/checker4_without_half_turn_pairs_256_points.spef
write_def build/E26.3/checker4_without_half_turn_pairs_256_points.def
write_verilog -remove_cells {sky130_fd_sc_hd__fill_1 sky130_fd_sc_hd__fill_2 sky130_fd_sc_hd__fill_4 sky130_fd_sc_hd__fill_8 sky130_fd_sc_hd__tapvpwrvgnd_1} synth/E26.3/out/checker4_without_half_turn_pairs_256_points_routed.v
report_design_area
exit
