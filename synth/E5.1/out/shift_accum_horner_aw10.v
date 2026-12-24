module shift_accum_horner(clk, rst_n, clr, in_valid, p, acc);
  wire _000_;
  wire _001_;
  wire _002_;
  wire _003_;
  wire _004_;
  wire _005_;
  wire _006_;
  wire _007_;
  wire _008_;
  wire _009_;
  wire _010_;
  wire _011_;
  wire _012_;
  wire _013_;
  wire _014_;
  wire _015_;
  wire _016_;
  wire _017_;
  wire _018_;
  wire _019_;
  wire _020_;
  wire _021_;
  wire _022_;
  wire _023_;
  wire _024_;
  wire _025_;
  wire _026_;
  wire _027_;
  wire _028_;
  wire _029_;
  wire _030_;
  wire _031_;
  wire _032_;
  wire _033_;
  wire _034_;
  wire _035_;
  wire _036_;
  wire _037_;
  wire _038_;
  wire _039_;
  wire _040_;
  wire _041_;
  wire _042_;
  wire _043_;
  wire _044_;
  wire _045_;
  wire _046_;
  wire _047_;
  wire _048_;
  wire _049_;
  wire _050_;
  output [9:0] acc;
  wire [9:0] acc;
  wire [9:0] base;
  input clk;
  wire clk;
  input clr;
  wire clr;
  input in_valid;
  wire in_valid;
  input [2:0] p;
  wire [2:0] p;
  wire [9:0] p_ext;
  input rst_n;
  wire rst_n;
  sky130_fd_sc_hd__clkinv_1 _051_ (
    .A(clr),
    .Y(_010_)
  );
  sky130_fd_sc_hd__mux2i_1 _052_ (
    .A0(acc[0]),
    .A1(p[0]),
    .S(in_valid),
    .Y(_011_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _053_ (
    .A(rst_n),
    .SLEEP(_011_),
    .X(_000_)
  );
  sky130_fd_sc_hd__and3b_1 _054_ (
    .A_N(clr),
    .B(p[1]),
    .C(acc[0]),
    .X(_012_)
  );
  sky130_fd_sc_hd__a21oi_1 _055_ (
    .A1(acc[0]),
    .A2(_010_),
    .B1(p[1]),
    .Y(_013_)
  );
  sky130_fd_sc_hd__lpflow_inputiso1p_1 _056_ (
    .A(_012_),
    .SLEEP(_013_),
    .X(_014_)
  );
  sky130_fd_sc_hd__o21ai_0 _057_ (
    .A1(in_valid),
    .A2(acc[1]),
    .B1(rst_n),
    .Y(_015_)
  );
  sky130_fd_sc_hd__a21oi_1 _058_ (
    .A1(in_valid),
    .A2(_014_),
    .B1(_015_),
    .Y(_001_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _059_ (
    .A(acc[1]),
    .SLEEP(clr),
    .X(_016_)
  );
  sky130_fd_sc_hd__xor2_1 _060_ (
    .A(p[2]),
    .B(_016_),
    .X(_017_)
  );
  sky130_fd_sc_hd__xnor2_1 _061_ (
    .A(_012_),
    .B(_017_),
    .Y(_018_)
  );
  sky130_fd_sc_hd__o21ai_0 _062_ (
    .A1(in_valid),
    .A2(acc[2]),
    .B1(rst_n),
    .Y(_019_)
  );
  sky130_fd_sc_hd__a21oi_1 _063_ (
    .A1(in_valid),
    .A2(_018_),
    .B1(_019_),
    .Y(_002_)
  );
  sky130_fd_sc_hd__maj3_1 _064_ (
    .A(p[2]),
    .B(_012_),
    .C(_016_),
    .X(_020_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _065_ (
    .A(acc[2]),
    .SLEEP(clr),
    .X(_021_)
  );
  sky130_fd_sc_hd__nand2_1 _066_ (
    .A(_020_),
    .B(_021_),
    .Y(_022_)
  );
  sky130_fd_sc_hd__xnor2_1 _067_ (
    .A(_020_),
    .B(_021_),
    .Y(_023_)
  );
  sky130_fd_sc_hd__o21ai_0 _068_ (
    .A1(in_valid),
    .A2(acc[3]),
    .B1(rst_n),
    .Y(_024_)
  );
  sky130_fd_sc_hd__a21oi_1 _069_ (
    .A1(in_valid),
    .A2(_023_),
    .B1(_024_),
    .Y(_003_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _070_ (
    .A(acc[3]),
    .SLEEP(clr),
    .X(_025_)
  );
  sky130_fd_sc_hd__xor2_1 _071_ (
    .A(_022_),
    .B(_025_),
    .X(_026_)
  );
  sky130_fd_sc_hd__o21ai_0 _072_ (
    .A1(in_valid),
    .A2(acc[4]),
    .B1(rst_n),
    .Y(_027_)
  );
  sky130_fd_sc_hd__a21oi_1 _073_ (
    .A1(in_valid),
    .A2(_026_),
    .B1(_027_),
    .Y(_004_)
  );
  sky130_fd_sc_hd__nand2b_1 _074_ (
    .A_N(in_valid),
    .B(acc[5]),
    .Y(_028_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _075_ (
    .A(acc[4]),
    .SLEEP(clr),
    .X(_029_)
  );
  sky130_fd_sc_hd__nand4_1 _076_ (
    .A(_020_),
    .B(_021_),
    .C(_025_),
    .D(_029_),
    .Y(_030_)
  );
  sky130_fd_sc_hd__a31oi_1 _077_ (
    .A1(_020_),
    .A2(_021_),
    .A3(_025_),
    .B1(_029_),
    .Y(_031_)
  );
  sky130_fd_sc_hd__nand3b_1 _078_ (
    .A_N(_031_),
    .B(in_valid),
    .C(_030_),
    .Y(_032_)
  );
  sky130_fd_sc_hd__a21boi_0 _079_ (
    .A1(_028_),
    .A2(_032_),
    .B1_N(rst_n),
    .Y(_005_)
  );
  sky130_fd_sc_hd__nand2b_1 _080_ (
    .A_N(in_valid),
    .B(acc[6]),
    .Y(_033_)
  );
  sky130_fd_sc_hd__nand2_1 _081_ (
    .A(acc[5]),
    .B(_010_),
    .Y(_034_)
  );
  sky130_fd_sc_hd__lpflow_inputiso1p_1 _082_ (
    .A(_030_),
    .SLEEP(_034_),
    .X(_035_)
  );
  sky130_fd_sc_hd__nand2_1 _083_ (
    .A(_030_),
    .B(_034_),
    .Y(_036_)
  );
  sky130_fd_sc_hd__nand3_1 _084_ (
    .A(in_valid),
    .B(_035_),
    .C(_036_),
    .Y(_037_)
  );
  sky130_fd_sc_hd__a21boi_0 _085_ (
    .A1(_033_),
    .A2(_037_),
    .B1_N(rst_n),
    .Y(_006_)
  );
  sky130_fd_sc_hd__nand2b_1 _086_ (
    .A_N(in_valid),
    .B(acc[7]),
    .Y(_038_)
  );
  sky130_fd_sc_hd__nand2_1 _087_ (
    .A(acc[6]),
    .B(_010_),
    .Y(_039_)
  );
  sky130_fd_sc_hd__or3_1 _088_ (
    .A(_030_),
    .B(_034_),
    .C(_039_),
    .X(_040_)
  );
  sky130_fd_sc_hd__nand2_1 _089_ (
    .A(_035_),
    .B(_039_),
    .Y(_041_)
  );
  sky130_fd_sc_hd__nand3_1 _090_ (
    .A(in_valid),
    .B(_040_),
    .C(_041_),
    .Y(_042_)
  );
  sky130_fd_sc_hd__a21boi_0 _091_ (
    .A1(_038_),
    .A2(_042_),
    .B1_N(rst_n),
    .Y(_007_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _092_ (
    .A(acc[8]),
    .SLEEP(in_valid),
    .X(_043_)
  );
  sky130_fd_sc_hd__nand2_1 _093_ (
    .A(acc[7]),
    .B(_010_),
    .Y(_044_)
  );
  sky130_fd_sc_hd__nor4_1 _094_ (
    .A(_030_),
    .B(_034_),
    .C(_039_),
    .D(_044_),
    .Y(_045_)
  );
  sky130_fd_sc_hd__o21ai_0 _095_ (
    .A1(_040_),
    .A2(_044_),
    .B1(in_valid),
    .Y(_046_)
  );
  sky130_fd_sc_hd__a21oi_1 _096_ (
    .A1(_040_),
    .A2(_044_),
    .B1(_046_),
    .Y(_047_)
  );
  sky130_fd_sc_hd__o21a_1 _097_ (
    .A1(_043_),
    .A2(_047_),
    .B1(rst_n),
    .X(_008_)
  );
  sky130_fd_sc_hd__nand2_1 _098_ (
    .A(acc[8]),
    .B(_010_),
    .Y(_048_)
  );
  sky130_fd_sc_hd__xnor2_1 _099_ (
    .A(_045_),
    .B(_048_),
    .Y(_049_)
  );
  sky130_fd_sc_hd__mux2i_1 _100_ (
    .A0(acc[9]),
    .A1(_049_),
    .S(in_valid),
    .Y(_050_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _101_ (
    .A(rst_n),
    .SLEEP(_050_),
    .X(_009_)
  );
  sky130_fd_sc_hd__dfxtp_1 _102_ (
    .CLK(clk),
    .D(_000_),
    .Q(acc[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _103_ (
    .CLK(clk),
    .D(_001_),
    .Q(acc[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _104_ (
    .CLK(clk),
    .D(_002_),
    .Q(acc[2])
  );
  sky130_fd_sc_hd__dfxtp_1 _105_ (
    .CLK(clk),
    .D(_003_),
    .Q(acc[3])
  );
  sky130_fd_sc_hd__dfxtp_1 _106_ (
    .CLK(clk),
    .D(_004_),
    .Q(acc[4])
  );
  sky130_fd_sc_hd__dfxtp_1 _107_ (
    .CLK(clk),
    .D(_005_),
    .Q(acc[5])
  );
  sky130_fd_sc_hd__dfxtp_1 _108_ (
    .CLK(clk),
    .D(_006_),
    .Q(acc[6])
  );
  sky130_fd_sc_hd__dfxtp_1 _109_ (
    .CLK(clk),
    .D(_007_),
    .Q(acc[7])
  );
  sky130_fd_sc_hd__dfxtp_1 _110_ (
    .CLK(clk),
    .D(_008_),
    .Q(acc[8])
  );
  sky130_fd_sc_hd__dfxtp_1 _111_ (
    .CLK(clk),
    .D(_009_),
    .Q(acc[9])
  );
  assign base[0] = 1'h0;
  assign p_ext = { 7'h00, p };
endmodule
