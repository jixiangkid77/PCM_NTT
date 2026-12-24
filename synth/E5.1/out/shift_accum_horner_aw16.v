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
  wire _051_;
  wire _052_;
  wire _053_;
  wire _054_;
  wire _055_;
  wire _056_;
  wire _057_;
  wire _058_;
  wire _059_;
  wire _060_;
  wire _061_;
  wire _062_;
  wire _063_;
  wire _064_;
  wire _065_;
  wire _066_;
  wire _067_;
  wire _068_;
  wire _069_;
  wire _070_;
  wire _071_;
  wire _072_;
  wire _073_;
  wire _074_;
  wire _075_;
  wire _076_;
  wire _077_;
  wire _078_;
  wire _079_;
  wire _080_;
  wire _081_;
  wire _082_;
  wire _083_;
  wire _084_;
  wire _085_;
  wire _086_;
  wire _087_;
  wire _088_;
  wire _089_;
  wire _090_;
  output [15:0] acc;
  wire [15:0] acc;
  wire [15:0] base;
  input clk;
  wire clk;
  input clr;
  wire clr;
  input in_valid;
  wire in_valid;
  input [2:0] p;
  wire [2:0] p;
  wire [15:0] p_ext;
  input rst_n;
  wire rst_n;
  sky130_fd_sc_hd__clkinv_1 _091_ (
    .A(in_valid),
    .Y(_040_)
  );
  sky130_fd_sc_hd__clkinv_1 _092_ (
    .A(acc[10]),
    .Y(_041_)
  );
  sky130_fd_sc_hd__clkinv_1 _093_ (
    .A(acc[9]),
    .Y(_042_)
  );
  sky130_fd_sc_hd__clkinv_1 _094_ (
    .A(acc[8]),
    .Y(_043_)
  );
  sky130_fd_sc_hd__clkinv_1 _095_ (
    .A(clr),
    .Y(_044_)
  );
  sky130_fd_sc_hd__mux2i_1 _096_ (
    .A0(acc[0]),
    .A1(p[0]),
    .S(in_valid),
    .Y(_045_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _097_ (
    .A(rst_n),
    .SLEEP(_045_),
    .X(_000_)
  );
  sky130_fd_sc_hd__and3b_1 _098_ (
    .A_N(clr),
    .B(p[1]),
    .C(acc[0]),
    .X(_046_)
  );
  sky130_fd_sc_hd__a21oi_1 _099_ (
    .A1(acc[0]),
    .A2(_044_),
    .B1(p[1]),
    .Y(_047_)
  );
  sky130_fd_sc_hd__lpflow_inputiso1p_1 _100_ (
    .A(_046_),
    .SLEEP(_047_),
    .X(_048_)
  );
  sky130_fd_sc_hd__o21ai_0 _101_ (
    .A1(in_valid),
    .A2(acc[1]),
    .B1(rst_n),
    .Y(_049_)
  );
  sky130_fd_sc_hd__a21oi_1 _102_ (
    .A1(in_valid),
    .A2(_048_),
    .B1(_049_),
    .Y(_001_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _103_ (
    .A(acc[1]),
    .SLEEP(clr),
    .X(_050_)
  );
  sky130_fd_sc_hd__xnor2_1 _104_ (
    .A(p[2]),
    .B(_050_),
    .Y(_051_)
  );
  sky130_fd_sc_hd__xnor2_1 _105_ (
    .A(_046_),
    .B(_051_),
    .Y(_052_)
  );
  sky130_fd_sc_hd__nor2_1 _106_ (
    .A(_040_),
    .B(_052_),
    .Y(_053_)
  );
  sky130_fd_sc_hd__o21ai_0 _107_ (
    .A1(in_valid),
    .A2(acc[2]),
    .B1(rst_n),
    .Y(_054_)
  );
  sky130_fd_sc_hd__nor2_1 _108_ (
    .A(_053_),
    .B(_054_),
    .Y(_002_)
  );
  sky130_fd_sc_hd__maj3_1 _109_ (
    .A(p[2]),
    .B(_046_),
    .C(_050_),
    .X(_055_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _110_ (
    .A(acc[2]),
    .SLEEP(clr),
    .X(_056_)
  );
  sky130_fd_sc_hd__nand2_1 _111_ (
    .A(_055_),
    .B(_056_),
    .Y(_057_)
  );
  sky130_fd_sc_hd__xnor2_1 _112_ (
    .A(_055_),
    .B(_056_),
    .Y(_058_)
  );
  sky130_fd_sc_hd__o21ai_0 _113_ (
    .A1(in_valid),
    .A2(acc[3]),
    .B1(rst_n),
    .Y(_059_)
  );
  sky130_fd_sc_hd__a21oi_1 _114_ (
    .A1(in_valid),
    .A2(_058_),
    .B1(_059_),
    .Y(_003_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _115_ (
    .A(acc[3]),
    .SLEEP(clr),
    .X(_060_)
  );
  sky130_fd_sc_hd__xor2_1 _116_ (
    .A(_057_),
    .B(_060_),
    .X(_061_)
  );
  sky130_fd_sc_hd__o21ai_0 _117_ (
    .A1(in_valid),
    .A2(acc[4]),
    .B1(rst_n),
    .Y(_062_)
  );
  sky130_fd_sc_hd__a21oi_1 _118_ (
    .A1(in_valid),
    .A2(_061_),
    .B1(_062_),
    .Y(_004_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _119_ (
    .A(acc[4]),
    .SLEEP(clr),
    .X(_063_)
  );
  sky130_fd_sc_hd__nand4_1 _120_ (
    .A(_055_),
    .B(_056_),
    .C(_060_),
    .D(_063_),
    .Y(_064_)
  );
  sky130_fd_sc_hd__a31oi_1 _121_ (
    .A1(_055_),
    .A2(_056_),
    .A3(_060_),
    .B1(_063_),
    .Y(_065_)
  );
  sky130_fd_sc_hd__nor2_1 _122_ (
    .A(_040_),
    .B(_065_),
    .Y(_066_)
  );
  sky130_fd_sc_hd__a22oi_1 _123_ (
    .A1(_040_),
    .A2(acc[5]),
    .B1(_064_),
    .B2(_066_),
    .Y(_067_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _124_ (
    .A(rst_n),
    .SLEEP(_067_),
    .X(_005_)
  );
  sky130_fd_sc_hd__nand2_1 _125_ (
    .A(_040_),
    .B(acc[6]),
    .Y(_068_)
  );
  sky130_fd_sc_hd__nand2_1 _126_ (
    .A(acc[5]),
    .B(_044_),
    .Y(_069_)
  );
  sky130_fd_sc_hd__lpflow_inputiso1p_1 _127_ (
    .A(_064_),
    .SLEEP(_069_),
    .X(_070_)
  );
  sky130_fd_sc_hd__nand2_1 _128_ (
    .A(_064_),
    .B(_069_),
    .Y(_071_)
  );
  sky130_fd_sc_hd__nand3_1 _129_ (
    .A(in_valid),
    .B(_070_),
    .C(_071_),
    .Y(_072_)
  );
  sky130_fd_sc_hd__a21boi_0 _130_ (
    .A1(_068_),
    .A2(_072_),
    .B1_N(rst_n),
    .Y(_006_)
  );
  sky130_fd_sc_hd__nand2_1 _131_ (
    .A(acc[6]),
    .B(_044_),
    .Y(_073_)
  );
  sky130_fd_sc_hd__o21ai_0 _132_ (
    .A1(_070_),
    .A2(_073_),
    .B1(in_valid),
    .Y(_074_)
  );
  sky130_fd_sc_hd__a21oi_1 _133_ (
    .A1(_070_),
    .A2(_073_),
    .B1(_074_),
    .Y(_075_)
  );
  sky130_fd_sc_hd__a21oi_1 _134_ (
    .A1(_040_),
    .A2(acc[7]),
    .B1(_075_),
    .Y(_076_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _135_ (
    .A(rst_n),
    .SLEEP(_076_),
    .X(_007_)
  );
  sky130_fd_sc_hd__nand2_1 _136_ (
    .A(acc[7]),
    .B(_044_),
    .Y(_077_)
  );
  sky130_fd_sc_hd__nor4_1 _137_ (
    .A(_064_),
    .B(_069_),
    .C(_073_),
    .D(_077_),
    .Y(_078_)
  );
  sky130_fd_sc_hd__o21ai_0 _138_ (
    .A1(_070_),
    .A2(_073_),
    .B1(_077_),
    .Y(_079_)
  );
  sky130_fd_sc_hd__nand2_1 _139_ (
    .A(in_valid),
    .B(_079_),
    .Y(_080_)
  );
  sky130_fd_sc_hd__o22ai_1 _140_ (
    .A1(in_valid),
    .A2(_043_),
    .B1(_078_),
    .B2(_080_),
    .Y(_081_)
  );
  sky130_fd_sc_hd__and2_0 _141_ (
    .A(rst_n),
    .B(_081_),
    .X(_008_)
  );
  sky130_fd_sc_hd__nor2_1 _142_ (
    .A(_043_),
    .B(clr),
    .Y(_082_)
  );
  sky130_fd_sc_hd__nand2_1 _143_ (
    .A(_078_),
    .B(_082_),
    .Y(_083_)
  );
  sky130_fd_sc_hd__nor2_1 _144_ (
    .A(_078_),
    .B(_082_),
    .Y(_084_)
  );
  sky130_fd_sc_hd__nand2_1 _145_ (
    .A(in_valid),
    .B(_083_),
    .Y(_085_)
  );
  sky130_fd_sc_hd__o22ai_1 _146_ (
    .A1(in_valid),
    .A2(_042_),
    .B1(_084_),
    .B2(_085_),
    .Y(_086_)
  );
  sky130_fd_sc_hd__and2_0 _147_ (
    .A(rst_n),
    .B(_086_),
    .X(_009_)
  );
  sky130_fd_sc_hd__nor2_1 _148_ (
    .A(_042_),
    .B(clr),
    .Y(_087_)
  );
  sky130_fd_sc_hd__nand3_1 _149_ (
    .A(_078_),
    .B(_082_),
    .C(_087_),
    .Y(_088_)
  );
  sky130_fd_sc_hd__o21ai_0 _150_ (
    .A1(_042_),
    .A2(clr),
    .B1(_083_),
    .Y(_089_)
  );
  sky130_fd_sc_hd__nand3_1 _151_ (
    .A(in_valid),
    .B(_088_),
    .C(_089_),
    .Y(_090_)
  );
  sky130_fd_sc_hd__o21ai_0 _152_ (
    .A1(in_valid),
    .A2(_041_),
    .B1(_090_),
    .Y(_016_)
  );
  sky130_fd_sc_hd__and2_0 _153_ (
    .A(rst_n),
    .B(_016_),
    .X(_010_)
  );
  sky130_fd_sc_hd__nand2_1 _154_ (
    .A(_040_),
    .B(acc[11]),
    .Y(_017_)
  );
  sky130_fd_sc_hd__nor2_1 _155_ (
    .A(_041_),
    .B(clr),
    .Y(_018_)
  );
  sky130_fd_sc_hd__nand4_1 _156_ (
    .A(_078_),
    .B(_082_),
    .C(_087_),
    .D(_018_),
    .Y(_019_)
  );
  sky130_fd_sc_hd__o21ai_0 _157_ (
    .A1(_041_),
    .A2(clr),
    .B1(_088_),
    .Y(_020_)
  );
  sky130_fd_sc_hd__nand3_1 _158_ (
    .A(in_valid),
    .B(_019_),
    .C(_020_),
    .Y(_021_)
  );
  sky130_fd_sc_hd__a21boi_0 _159_ (
    .A1(_017_),
    .A2(_021_),
    .B1_N(rst_n),
    .Y(_011_)
  );
  sky130_fd_sc_hd__nand2_1 _160_ (
    .A(acc[11]),
    .B(_044_),
    .Y(_022_)
  );
  sky130_fd_sc_hd__nor2_1 _161_ (
    .A(_019_),
    .B(_022_),
    .Y(_023_)
  );
  sky130_fd_sc_hd__nand2_1 _162_ (
    .A(_019_),
    .B(_022_),
    .Y(_024_)
  );
  sky130_fd_sc_hd__nand2_1 _163_ (
    .A(in_valid),
    .B(_024_),
    .Y(_025_)
  );
  sky130_fd_sc_hd__a2bb2oi_1 _164_ (
    .A1_N(_025_),
    .A2_N(_023_),
    .B1(acc[12]),
    .B2(_040_),
    .Y(_026_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _165_ (
    .A(rst_n),
    .SLEEP(_026_),
    .X(_012_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _166_ (
    .A(acc[13]),
    .SLEEP(in_valid),
    .X(_027_)
  );
  sky130_fd_sc_hd__nand2_1 _167_ (
    .A(acc[12]),
    .B(_044_),
    .Y(_028_)
  );
  sky130_fd_sc_hd__o21ai_0 _168_ (
    .A1(_019_),
    .A2(_022_),
    .B1(_028_),
    .Y(_029_)
  );
  sky130_fd_sc_hd__nand2_1 _169_ (
    .A(in_valid),
    .B(_029_),
    .Y(_030_)
  );
  sky130_fd_sc_hd__a31oi_1 _170_ (
    .A1(acc[12]),
    .A2(_044_),
    .A3(_023_),
    .B1(_030_),
    .Y(_031_)
  );
  sky130_fd_sc_hd__o21a_1 _171_ (
    .A1(_027_),
    .A2(_031_),
    .B1(rst_n),
    .X(_013_)
  );
  sky130_fd_sc_hd__nand2_1 _172_ (
    .A(acc[13]),
    .B(_044_),
    .Y(_032_)
  );
  sky130_fd_sc_hd__nor4_1 _173_ (
    .A(_019_),
    .B(_022_),
    .C(_028_),
    .D(_032_),
    .Y(_033_)
  );
  sky130_fd_sc_hd__o31ai_1 _174_ (
    .A1(_019_),
    .A2(_022_),
    .A3(_028_),
    .B1(_032_),
    .Y(_034_)
  );
  sky130_fd_sc_hd__nand2_1 _175_ (
    .A(in_valid),
    .B(_034_),
    .Y(_035_)
  );
  sky130_fd_sc_hd__o2bb2ai_1 _176_ (
    .A1_N(_040_),
    .A2_N(acc[14]),
    .B1(_033_),
    .B2(_035_),
    .Y(_036_)
  );
  sky130_fd_sc_hd__and2_0 _177_ (
    .A(rst_n),
    .B(_036_),
    .X(_014_)
  );
  sky130_fd_sc_hd__nand2_1 _178_ (
    .A(acc[14]),
    .B(_044_),
    .Y(_037_)
  );
  sky130_fd_sc_hd__xnor2_1 _179_ (
    .A(_033_),
    .B(_037_),
    .Y(_038_)
  );
  sky130_fd_sc_hd__mux2i_1 _180_ (
    .A0(acc[15]),
    .A1(_038_),
    .S(in_valid),
    .Y(_039_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _181_ (
    .A(rst_n),
    .SLEEP(_039_),
    .X(_015_)
  );
  sky130_fd_sc_hd__dfxtp_1 _182_ (
    .CLK(clk),
    .D(_000_),
    .Q(acc[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _183_ (
    .CLK(clk),
    .D(_001_),
    .Q(acc[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _184_ (
    .CLK(clk),
    .D(_002_),
    .Q(acc[2])
  );
  sky130_fd_sc_hd__dfxtp_1 _185_ (
    .CLK(clk),
    .D(_003_),
    .Q(acc[3])
  );
  sky130_fd_sc_hd__dfxtp_1 _186_ (
    .CLK(clk),
    .D(_004_),
    .Q(acc[4])
  );
  sky130_fd_sc_hd__dfxtp_1 _187_ (
    .CLK(clk),
    .D(_005_),
    .Q(acc[5])
  );
  sky130_fd_sc_hd__dfxtp_1 _188_ (
    .CLK(clk),
    .D(_006_),
    .Q(acc[6])
  );
  sky130_fd_sc_hd__dfxtp_1 _189_ (
    .CLK(clk),
    .D(_007_),
    .Q(acc[7])
  );
  sky130_fd_sc_hd__dfxtp_1 _190_ (
    .CLK(clk),
    .D(_008_),
    .Q(acc[8])
  );
  sky130_fd_sc_hd__dfxtp_1 _191_ (
    .CLK(clk),
    .D(_009_),
    .Q(acc[9])
  );
  sky130_fd_sc_hd__dfxtp_1 _192_ (
    .CLK(clk),
    .D(_010_),
    .Q(acc[10])
  );
  sky130_fd_sc_hd__dfxtp_1 _193_ (
    .CLK(clk),
    .D(_011_),
    .Q(acc[11])
  );
  sky130_fd_sc_hd__dfxtp_1 _194_ (
    .CLK(clk),
    .D(_012_),
    .Q(acc[12])
  );
  sky130_fd_sc_hd__dfxtp_1 _195_ (
    .CLK(clk),
    .D(_013_),
    .Q(acc[13])
  );
  sky130_fd_sc_hd__dfxtp_1 _196_ (
    .CLK(clk),
    .D(_014_),
    .Q(acc[14])
  );
  sky130_fd_sc_hd__dfxtp_1 _197_ (
    .CLK(clk),
    .D(_015_),
    .Q(acc[15])
  );
  assign base[0] = 1'h0;
  assign p_ext = { 13'h0000, p };
endmodule
