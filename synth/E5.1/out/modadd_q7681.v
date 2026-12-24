module modadd(clk, rst_n, in_valid, a, b, r, out_valid);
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
  input [12:0] a;
  wire [12:0] a;
  input [12:0] b;
  wire [12:0] b;
  input clk;
  wire clk;
  input in_valid;
  wire in_valid;
  output out_valid;
  wire out_valid;
  output [12:0] r;
  wire [12:0] r;
  input rst_n;
  wire rst_n;
  sky130_fd_sc_hd__and2_0 _086_ (
    .A(in_valid),
    .B(rst_n),
    .X(_000_)
  );
  sky130_fd_sc_hd__nand2_1 _087_ (
    .A(a[0]),
    .B(b[0]),
    .Y(_032_)
  );
  sky130_fd_sc_hd__xor2_1 _088_ (
    .A(a[0]),
    .B(b[0]),
    .X(_033_)
  );
  sky130_fd_sc_hd__xor2_1 _089_ (
    .A(a[10]),
    .B(b[10]),
    .X(_034_)
  );
  sky130_fd_sc_hd__xor2_1 _090_ (
    .A(a[9]),
    .B(b[9]),
    .X(_035_)
  );
  sky130_fd_sc_hd__xnor2_1 _091_ (
    .A(a[8]),
    .B(b[8]),
    .Y(_036_)
  );
  sky130_fd_sc_hd__xor2_1 _092_ (
    .A(a[7]),
    .B(b[7]),
    .X(_037_)
  );
  sky130_fd_sc_hd__xor2_1 _093_ (
    .A(a[6]),
    .B(b[6]),
    .X(_038_)
  );
  sky130_fd_sc_hd__xor2_1 _094_ (
    .A(a[4]),
    .B(b[4]),
    .X(_039_)
  );
  sky130_fd_sc_hd__xor2_1 _095_ (
    .A(a[2]),
    .B(b[2]),
    .X(_040_)
  );
  sky130_fd_sc_hd__nand2_1 _096_ (
    .A(a[1]),
    .B(b[1]),
    .Y(_041_)
  );
  sky130_fd_sc_hd__nor2_1 _097_ (
    .A(a[1]),
    .B(b[1]),
    .Y(_042_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _098_ (
    .A(_041_),
    .SLEEP(_042_),
    .X(_043_)
  );
  sky130_fd_sc_hd__o21ai_0 _099_ (
    .A1(_032_),
    .A2(_042_),
    .B1(_041_),
    .Y(_044_)
  );
  sky130_fd_sc_hd__maj3_1 _100_ (
    .A(a[2]),
    .B(b[2]),
    .C(_044_),
    .X(_045_)
  );
  sky130_fd_sc_hd__xor2_1 _101_ (
    .A(a[3]),
    .B(b[3]),
    .X(_046_)
  );
  sky130_fd_sc_hd__maj3_1 _102_ (
    .A(a[3]),
    .B(b[3]),
    .C(_045_),
    .X(_047_)
  );
  sky130_fd_sc_hd__maj3_1 _103_ (
    .A(a[4]),
    .B(b[4]),
    .C(_047_),
    .X(_048_)
  );
  sky130_fd_sc_hd__xor2_1 _104_ (
    .A(a[5]),
    .B(b[5]),
    .X(_049_)
  );
  sky130_fd_sc_hd__maj3_1 _105_ (
    .A(a[5]),
    .B(b[5]),
    .C(_048_),
    .X(_050_)
  );
  sky130_fd_sc_hd__maj3_1 _106_ (
    .A(a[6]),
    .B(b[6]),
    .C(_050_),
    .X(_051_)
  );
  sky130_fd_sc_hd__maj3_1 _107_ (
    .A(a[7]),
    .B(b[7]),
    .C(_051_),
    .X(_052_)
  );
  sky130_fd_sc_hd__maj3_1 _108_ (
    .A(a[8]),
    .B(b[8]),
    .C(_052_),
    .X(_053_)
  );
  sky130_fd_sc_hd__maj3_1 _109_ (
    .A(a[9]),
    .B(b[9]),
    .C(_053_),
    .X(_054_)
  );
  sky130_fd_sc_hd__maj3_1 _110_ (
    .A(a[10]),
    .B(b[10]),
    .C(_054_),
    .X(_055_)
  );
  sky130_fd_sc_hd__maj3_1 _111_ (
    .A(a[11]),
    .B(b[11]),
    .C(_055_),
    .X(_056_)
  );
  sky130_fd_sc_hd__nand2_1 _112_ (
    .A(a[12]),
    .B(b[12]),
    .Y(_057_)
  );
  sky130_fd_sc_hd__xor2_1 _113_ (
    .A(a[12]),
    .B(b[12]),
    .X(_058_)
  );
  sky130_fd_sc_hd__nand2_1 _114_ (
    .A(_056_),
    .B(_058_),
    .Y(_059_)
  );
  sky130_fd_sc_hd__xnor2_1 _115_ (
    .A(_056_),
    .B(_058_),
    .Y(_060_)
  );
  sky130_fd_sc_hd__xnor2_1 _116_ (
    .A(_035_),
    .B(_053_),
    .Y(_061_)
  );
  sky130_fd_sc_hd__xnor2_1 _117_ (
    .A(_036_),
    .B(_052_),
    .Y(_062_)
  );
  sky130_fd_sc_hd__xnor2_1 _118_ (
    .A(_037_),
    .B(_051_),
    .Y(_063_)
  );
  sky130_fd_sc_hd__xnor2_1 _119_ (
    .A(_038_),
    .B(_050_),
    .Y(_064_)
  );
  sky130_fd_sc_hd__xnor2_1 _120_ (
    .A(_039_),
    .B(_047_),
    .Y(_065_)
  );
  sky130_fd_sc_hd__xnor2_1 _121_ (
    .A(_032_),
    .B(_043_),
    .Y(_066_)
  );
  sky130_fd_sc_hd__nor2_1 _122_ (
    .A(_033_),
    .B(_066_),
    .Y(_067_)
  );
  sky130_fd_sc_hd__xnor2_1 _123_ (
    .A(_040_),
    .B(_044_),
    .Y(_068_)
  );
  sky130_fd_sc_hd__nand2_1 _124_ (
    .A(_067_),
    .B(_068_),
    .Y(_069_)
  );
  sky130_fd_sc_hd__xnor2_1 _125_ (
    .A(_045_),
    .B(_046_),
    .Y(_070_)
  );
  sky130_fd_sc_hd__nand2_1 _126_ (
    .A(_065_),
    .B(_070_),
    .Y(_071_)
  );
  sky130_fd_sc_hd__xnor2_1 _127_ (
    .A(_048_),
    .B(_049_),
    .Y(_072_)
  );
  sky130_fd_sc_hd__nand2_1 _128_ (
    .A(_064_),
    .B(_072_),
    .Y(_073_)
  );
  sky130_fd_sc_hd__nor3_1 _129_ (
    .A(_069_),
    .B(_071_),
    .C(_073_),
    .Y(_074_)
  );
  sky130_fd_sc_hd__nand2_1 _130_ (
    .A(_063_),
    .B(_074_),
    .Y(_075_)
  );
  sky130_fd_sc_hd__nor2_1 _131_ (
    .A(_062_),
    .B(_075_),
    .Y(_076_)
  );
  sky130_fd_sc_hd__lpflow_inputiso1p_1 _132_ (
    .A(_061_),
    .SLEEP(_076_),
    .X(_077_)
  );
  sky130_fd_sc_hd__xnor2_1 _133_ (
    .A(_034_),
    .B(_054_),
    .Y(_078_)
  );
  sky130_fd_sc_hd__xor2_1 _134_ (
    .A(a[11]),
    .B(b[11]),
    .X(_079_)
  );
  sky130_fd_sc_hd__xnor2_1 _135_ (
    .A(_055_),
    .B(_079_),
    .Y(_080_)
  );
  sky130_fd_sc_hd__lpflow_inputiso1p_1 _136_ (
    .A(_078_),
    .SLEEP(_080_),
    .X(_081_)
  );
  sky130_fd_sc_hd__o311a_1 _137_ (
    .A1(_060_),
    .A2(_077_),
    .A3(_081_),
    .B1(_059_),
    .C1(_057_),
    .X(_082_)
  );
  sky130_fd_sc_hd__xnor2_1 _138_ (
    .A(_033_),
    .B(_082_),
    .Y(_083_)
  );
  sky130_fd_sc_hd__and2_0 _139_ (
    .A(rst_n),
    .B(_083_),
    .X(_001_)
  );
  sky130_fd_sc_hd__o21a_1 _140_ (
    .A1(_033_),
    .A2(_082_),
    .B1(_066_),
    .X(_084_)
  );
  sky130_fd_sc_hd__nor3_1 _141_ (
    .A(_033_),
    .B(_066_),
    .C(_082_),
    .Y(_085_)
  );
  sky130_fd_sc_hd__o21a_1 _142_ (
    .A1(_084_),
    .A2(_085_),
    .B1(rst_n),
    .X(_002_)
  );
  sky130_fd_sc_hd__nor2_1 _143_ (
    .A(_069_),
    .B(_082_),
    .Y(_014_)
  );
  sky130_fd_sc_hd__nor2_1 _144_ (
    .A(_068_),
    .B(_085_),
    .Y(_015_)
  );
  sky130_fd_sc_hd__o21a_1 _145_ (
    .A1(_014_),
    .A2(_015_),
    .B1(rst_n),
    .X(_003_)
  );
  sky130_fd_sc_hd__xnor2_1 _146_ (
    .A(_070_),
    .B(_014_),
    .Y(_016_)
  );
  sky130_fd_sc_hd__and2_0 _147_ (
    .A(rst_n),
    .B(_016_),
    .X(_004_)
  );
  sky130_fd_sc_hd__a21oi_1 _148_ (
    .A1(_070_),
    .A2(_014_),
    .B1(_065_),
    .Y(_017_)
  );
  sky130_fd_sc_hd__nor3_1 _149_ (
    .A(_069_),
    .B(_071_),
    .C(_082_),
    .Y(_018_)
  );
  sky130_fd_sc_hd__o21a_1 _150_ (
    .A1(_017_),
    .A2(_018_),
    .B1(rst_n),
    .X(_005_)
  );
  sky130_fd_sc_hd__xnor2_1 _151_ (
    .A(_072_),
    .B(_018_),
    .Y(_019_)
  );
  sky130_fd_sc_hd__and2_0 _152_ (
    .A(rst_n),
    .B(_019_),
    .X(_006_)
  );
  sky130_fd_sc_hd__a21oi_1 _153_ (
    .A1(_072_),
    .A2(_018_),
    .B1(_064_),
    .Y(_020_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _154_ (
    .A(_074_),
    .SLEEP(_082_),
    .X(_021_)
  );
  sky130_fd_sc_hd__o21a_1 _155_ (
    .A1(_020_),
    .A2(_021_),
    .B1(rst_n),
    .X(_007_)
  );
  sky130_fd_sc_hd__nor2_1 _156_ (
    .A(_075_),
    .B(_082_),
    .Y(_022_)
  );
  sky130_fd_sc_hd__nor2_1 _157_ (
    .A(_063_),
    .B(_021_),
    .Y(_023_)
  );
  sky130_fd_sc_hd__o21a_1 _158_ (
    .A1(_022_),
    .A2(_023_),
    .B1(rst_n),
    .X(_008_)
  );
  sky130_fd_sc_hd__xor2_1 _159_ (
    .A(_062_),
    .B(_022_),
    .X(_024_)
  );
  sky130_fd_sc_hd__and2_0 _160_ (
    .A(rst_n),
    .B(_024_),
    .X(_009_)
  );
  sky130_fd_sc_hd__nor3_1 _161_ (
    .A(_061_),
    .B(_076_),
    .C(_082_),
    .Y(_025_)
  );
  sky130_fd_sc_hd__o21ai_0 _162_ (
    .A1(_076_),
    .A2(_082_),
    .B1(_061_),
    .Y(_026_)
  );
  sky130_fd_sc_hd__nand2_1 _163_ (
    .A(rst_n),
    .B(_026_),
    .Y(_027_)
  );
  sky130_fd_sc_hd__nor2_1 _164_ (
    .A(_025_),
    .B(_027_),
    .Y(_010_)
  );
  sky130_fd_sc_hd__xnor2_1 _165_ (
    .A(_078_),
    .B(_025_),
    .Y(_028_)
  );
  sky130_fd_sc_hd__and2_0 _166_ (
    .A(rst_n),
    .B(_028_),
    .X(_011_)
  );
  sky130_fd_sc_hd__o41ai_1 _167_ (
    .A1(_061_),
    .A2(_076_),
    .A3(_078_),
    .A4(_082_),
    .B1(_080_),
    .Y(_029_)
  );
  sky130_fd_sc_hd__nor4_1 _168_ (
    .A(_061_),
    .B(_076_),
    .C(_081_),
    .D(_082_),
    .Y(_030_)
  );
  sky130_fd_sc_hd__and3b_1 _169_ (
    .A_N(_030_),
    .B(rst_n),
    .C(_029_),
    .X(_012_)
  );
  sky130_fd_sc_hd__xnor2_1 _170_ (
    .A(_060_),
    .B(_030_),
    .Y(_031_)
  );
  sky130_fd_sc_hd__and2_0 _171_ (
    .A(rst_n),
    .B(_031_),
    .X(_013_)
  );
  sky130_fd_sc_hd__dfxtp_1 _172_ (
    .CLK(clk),
    .D(_000_),
    .Q(out_valid)
  );
  sky130_fd_sc_hd__dfxtp_1 _173_ (
    .CLK(clk),
    .D(_001_),
    .Q(r[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _174_ (
    .CLK(clk),
    .D(_002_),
    .Q(r[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _175_ (
    .CLK(clk),
    .D(_003_),
    .Q(r[2])
  );
  sky130_fd_sc_hd__dfxtp_1 _176_ (
    .CLK(clk),
    .D(_004_),
    .Q(r[3])
  );
  sky130_fd_sc_hd__dfxtp_1 _177_ (
    .CLK(clk),
    .D(_005_),
    .Q(r[4])
  );
  sky130_fd_sc_hd__dfxtp_1 _178_ (
    .CLK(clk),
    .D(_006_),
    .Q(r[5])
  );
  sky130_fd_sc_hd__dfxtp_1 _179_ (
    .CLK(clk),
    .D(_007_),
    .Q(r[6])
  );
  sky130_fd_sc_hd__dfxtp_1 _180_ (
    .CLK(clk),
    .D(_008_),
    .Q(r[7])
  );
  sky130_fd_sc_hd__dfxtp_1 _181_ (
    .CLK(clk),
    .D(_009_),
    .Q(r[8])
  );
  sky130_fd_sc_hd__dfxtp_1 _182_ (
    .CLK(clk),
    .D(_010_),
    .Q(r[9])
  );
  sky130_fd_sc_hd__dfxtp_1 _183_ (
    .CLK(clk),
    .D(_011_),
    .Q(r[10])
  );
  sky130_fd_sc_hd__dfxtp_1 _184_ (
    .CLK(clk),
    .D(_012_),
    .Q(r[11])
  );
  sky130_fd_sc_hd__dfxtp_1 _185_ (
    .CLK(clk),
    .D(_013_),
    .Q(r[12])
  );
endmodule
