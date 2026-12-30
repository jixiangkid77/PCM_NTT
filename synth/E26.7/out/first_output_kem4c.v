module input_row(clk, rst_n, begin_t, x_valid, x, y_valid, y0, valid, good);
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
  wire _091_;
  wire _092_;
  wire _093_;
  wire _094_;
  wire _095_;
  wire _096_;
  wire _097_;
  wire _098_;
  wire _099_;
  wire _100_;
  wire _101_;
  wire _102_;
  wire _103_;
  wire _104_;
  wire _105_;
  wire _106_;
  wire _107_;
  wire _108_;
  wire _109_;
  wire _110_;
  wire _111_;
  wire _112_;
  wire _113_;
  wire _114_;
  wire _115_;
  wire _116_;
  wire _117_;
  wire _118_;
  wire _119_;
  wire _120_;
  wire _121_;
  wire _122_;
  wire _123_;
  wire _124_;
  wire _125_;
  wire _126_;
  wire _127_;
  wire _128_;
  wire _129_;
  wire _130_;
  wire _131_;
  wire _132_;
  wire _133_;
  wire _134_;
  wire _135_;
  wire _136_;
  wire _137_;
  wire _138_;
  wire _139_;
  wire _140_;
  wire _141_;
  wire _142_;
  wire _143_;
  wire _144_;
  wire _145_;
  wire _146_;
  input begin_t;
  wire begin_t;
  input clk;
  wire clk;
  wire en;
  wire [11:0] full;
  wire gclk;
  output good;
  wire good;
  input rst_n;
  wire rst_n;
  wire [12:0] s;
  wire \u_cg.clk ;
  wire \u_cg.en ;
  wire \u_cg.gclk ;
  output valid;
  wire valid;
  input [11:0] x;
  wire [11:0] x;
  input x_valid;
  wire x_valid;
  input [11:0] y0;
  wire [11:0] y0;
  input y_valid;
  wire y_valid;
  sky130_fd_sc_hd__or4b_2 _147_ (
    .A(y_valid),
    .B(x_valid),
    .C(valid),
    .D_N(rst_n),
    .X(\u_cg.en )
  );
  sky130_fd_sc_hd__and3b_1 _148_ (
    .A_N(begin_t),
    .B(x[0]),
    .C(s[0]),
    .X(_108_)
  );
  sky130_fd_sc_hd__buf_1 _149_ (
    .A(begin_t),
    .X(_109_)
  );
  sky130_fd_sc_hd__inv_1 _150_ (
    .A(_109_),
    .Y(_110_)
  );
  sky130_fd_sc_hd__a21oi_1 _151_ (
    .A1(s[0]),
    .A2(_110_),
    .B1(x[0]),
    .Y(_111_)
  );
  sky130_fd_sc_hd__or2_2 _152_ (
    .A(_108_),
    .B(_111_),
    .X(_112_)
  );
  sky130_fd_sc_hd__nor2b_1 _153_ (
    .A(_109_),
    .B_N(s[11]),
    .Y(_113_)
  );
  sky130_fd_sc_hd__inv_1 _154_ (
    .A(s[10]),
    .Y(_114_)
  );
  sky130_fd_sc_hd__nor2_1 _155_ (
    .A(_114_),
    .B(_109_),
    .Y(_115_)
  );
  sky130_fd_sc_hd__nor2b_1 _156_ (
    .A(_109_),
    .B_N(s[9]),
    .Y(_116_)
  );
  sky130_fd_sc_hd__nor2b_1 _157_ (
    .A(_109_),
    .B_N(s[8]),
    .Y(_117_)
  );
  sky130_fd_sc_hd__inv_1 _158_ (
    .A(s[7]),
    .Y(_118_)
  );
  sky130_fd_sc_hd__nor2_1 _159_ (
    .A(_118_),
    .B(_109_),
    .Y(_119_)
  );
  sky130_fd_sc_hd__nor2b_1 _160_ (
    .A(_109_),
    .B_N(s[6]),
    .Y(_120_)
  );
  sky130_fd_sc_hd__inv_1 _161_ (
    .A(s[5]),
    .Y(_121_)
  );
  sky130_fd_sc_hd__nor2_1 _162_ (
    .A(_121_),
    .B(_109_),
    .Y(_122_)
  );
  sky130_fd_sc_hd__nor2b_1 _163_ (
    .A(_109_),
    .B_N(s[4]),
    .Y(_123_)
  );
  sky130_fd_sc_hd__nor2b_1 _164_ (
    .A(begin_t),
    .B_N(s[3]),
    .Y(_124_)
  );
  sky130_fd_sc_hd__inv_1 _165_ (
    .A(s[2]),
    .Y(_125_)
  );
  sky130_fd_sc_hd__nor2_1 _166_ (
    .A(_125_),
    .B(begin_t),
    .Y(_126_)
  );
  sky130_fd_sc_hd__nor2b_1 _167_ (
    .A(begin_t),
    .B_N(s[1]),
    .Y(_127_)
  );
  sky130_fd_sc_hd__maj3_1 _168_ (
    .A(x[1]),
    .B(_108_),
    .C(_127_),
    .X(_128_)
  );
  sky130_fd_sc_hd__maj3_1 _169_ (
    .A(x[2]),
    .B(_126_),
    .C(_128_),
    .X(_129_)
  );
  sky130_fd_sc_hd__maj3_1 _170_ (
    .A(x[3]),
    .B(_124_),
    .C(_129_),
    .X(_130_)
  );
  sky130_fd_sc_hd__maj3_1 _171_ (
    .A(x[4]),
    .B(_123_),
    .C(_130_),
    .X(_131_)
  );
  sky130_fd_sc_hd__maj3_1 _172_ (
    .A(x[5]),
    .B(_122_),
    .C(_131_),
    .X(_132_)
  );
  sky130_fd_sc_hd__maj3_1 _173_ (
    .A(x[6]),
    .B(_120_),
    .C(_132_),
    .X(_133_)
  );
  sky130_fd_sc_hd__maj3_1 _174_ (
    .A(x[7]),
    .B(_119_),
    .C(_133_),
    .X(_134_)
  );
  sky130_fd_sc_hd__maj3_1 _175_ (
    .A(x[8]),
    .B(_117_),
    .C(_134_),
    .X(_135_)
  );
  sky130_fd_sc_hd__maj3_1 _176_ (
    .A(x[9]),
    .B(_116_),
    .C(_135_),
    .X(_136_)
  );
  sky130_fd_sc_hd__maj3_1 _177_ (
    .A(x[10]),
    .B(_115_),
    .C(_136_),
    .X(_137_)
  );
  sky130_fd_sc_hd__maj3_1 _178_ (
    .A(x[11]),
    .B(_113_),
    .C(_137_),
    .X(_138_)
  );
  sky130_fd_sc_hd__nor2b_1 _179_ (
    .A(_109_),
    .B_N(s[12]),
    .Y(_139_)
  );
  sky130_fd_sc_hd__xnor2_1 _180_ (
    .A(_138_),
    .B(_139_),
    .Y(_140_)
  );
  sky130_fd_sc_hd__xnor2_1 _181_ (
    .A(x[11]),
    .B(_113_),
    .Y(_141_)
  );
  sky130_fd_sc_hd__xor2_1 _182_ (
    .A(_137_),
    .B(_141_),
    .X(_142_)
  );
  sky130_fd_sc_hd__xor2_1 _183_ (
    .A(x[10]),
    .B(_115_),
    .X(_143_)
  );
  sky130_fd_sc_hd__xnor2_1 _184_ (
    .A(_143_),
    .B(_136_),
    .Y(_144_)
  );
  sky130_fd_sc_hd__xnor2_1 _185_ (
    .A(x[9]),
    .B(_116_),
    .Y(_145_)
  );
  sky130_fd_sc_hd__xnor2_1 _186_ (
    .A(_145_),
    .B(_135_),
    .Y(_146_)
  );
  sky130_fd_sc_hd__xor2_1 _187_ (
    .A(x[7]),
    .B(_119_),
    .X(_015_)
  );
  sky130_fd_sc_hd__xnor2_1 _188_ (
    .A(_015_),
    .B(_133_),
    .Y(_016_)
  );
  sky130_fd_sc_hd__xor2_1 _189_ (
    .A(x[2]),
    .B(_126_),
    .X(_017_)
  );
  sky130_fd_sc_hd__xnor2_1 _190_ (
    .A(_017_),
    .B(_128_),
    .Y(_018_)
  );
  sky130_fd_sc_hd__xor2_1 _191_ (
    .A(x[1]),
    .B(_127_),
    .X(_019_)
  );
  sky130_fd_sc_hd__xnor2_1 _192_ (
    .A(_108_),
    .B(_019_),
    .Y(_020_)
  );
  sky130_fd_sc_hd__nand3_1 _193_ (
    .A(_112_),
    .B(_018_),
    .C(_020_),
    .Y(_021_)
  );
  sky130_fd_sc_hd__xor2_1 _194_ (
    .A(x[3]),
    .B(_124_),
    .X(_022_)
  );
  sky130_fd_sc_hd__xnor2_1 _195_ (
    .A(_129_),
    .B(_022_),
    .Y(_023_)
  );
  sky130_fd_sc_hd__xor2_1 _196_ (
    .A(x[4]),
    .B(_123_),
    .X(_024_)
  );
  sky130_fd_sc_hd__xnor2_1 _197_ (
    .A(_024_),
    .B(_130_),
    .Y(_025_)
  );
  sky130_fd_sc_hd__nand3b_1 _198_ (
    .A_N(_021_),
    .B(_023_),
    .C(_025_),
    .Y(_026_)
  );
  sky130_fd_sc_hd__xor2_1 _199_ (
    .A(x[5]),
    .B(_122_),
    .X(_027_)
  );
  sky130_fd_sc_hd__xnor2_1 _200_ (
    .A(_131_),
    .B(_027_),
    .Y(_028_)
  );
  sky130_fd_sc_hd__xor2_1 _201_ (
    .A(x[6]),
    .B(_120_),
    .X(_029_)
  );
  sky130_fd_sc_hd__xnor2_1 _202_ (
    .A(_029_),
    .B(_132_),
    .Y(_030_)
  );
  sky130_fd_sc_hd__nand3b_1 _203_ (
    .A_N(_026_),
    .B(_028_),
    .C(_030_),
    .Y(_031_)
  );
  sky130_fd_sc_hd__inv_1 _204_ (
    .A(_031_),
    .Y(_032_)
  );
  sky130_fd_sc_hd__xnor2_1 _205_ (
    .A(x[8]),
    .B(_117_),
    .Y(_033_)
  );
  sky130_fd_sc_hd__xnor2_1 _206_ (
    .A(_033_),
    .B(_134_),
    .Y(_034_)
  );
  sky130_fd_sc_hd__a21boi_0 _207_ (
    .A1(_016_),
    .A2(_032_),
    .B1_N(_034_),
    .Y(_035_)
  );
  sky130_fd_sc_hd__nor2_1 _208_ (
    .A(_146_),
    .B(_035_),
    .Y(_036_)
  );
  sky130_fd_sc_hd__or3_1 _209_ (
    .A(_142_),
    .B(_144_),
    .C(_036_),
    .X(_037_)
  );
  sky130_fd_sc_hd__buf_1 _210_ (
    .A(_037_),
    .X(_038_)
  );
  sky130_fd_sc_hd__nand2_1 _211_ (
    .A(_140_),
    .B(_038_),
    .Y(_039_)
  );
  sky130_fd_sc_hd__xnor2_1 _212_ (
    .A(_112_),
    .B(_039_),
    .Y(_040_)
  );
  sky130_fd_sc_hd__buf_1 _213_ (
    .A(x_valid),
    .X(_041_)
  );
  sky130_fd_sc_hd__mux2i_1 _214_ (
    .A0(s[0]),
    .A1(_040_),
    .S(_041_),
    .Y(_042_)
  );
  sky130_fd_sc_hd__nor2b_1 _215_ (
    .A(_042_),
    .B_N(rst_n),
    .Y(_000_)
  );
  sky130_fd_sc_hd__buf_1 _216_ (
    .A(x_valid),
    .X(_043_)
  );
  sky130_fd_sc_hd__nand2b_1 _217_ (
    .A_N(_043_),
    .B(s[1]),
    .Y(_044_)
  );
  sky130_fd_sc_hd__a21oi_1 _218_ (
    .A1(_112_),
    .A2(_039_),
    .B1(_020_),
    .Y(_045_)
  );
  sky130_fd_sc_hd__nand2_1 _219_ (
    .A(_112_),
    .B(_020_),
    .Y(_046_)
  );
  sky130_fd_sc_hd__a21oi_1 _220_ (
    .A1(_140_),
    .A2(_038_),
    .B1(_046_),
    .Y(_047_)
  );
  sky130_fd_sc_hd__o21ai_0 _221_ (
    .A1(_045_),
    .A2(_047_),
    .B1(_043_),
    .Y(_048_)
  );
  sky130_fd_sc_hd__buf_1 _222_ (
    .A(rst_n),
    .X(_049_)
  );
  sky130_fd_sc_hd__a21boi_0 _223_ (
    .A1(_044_),
    .A2(_048_),
    .B1_N(_049_),
    .Y(_001_)
  );
  sky130_fd_sc_hd__nand2b_1 _224_ (
    .A_N(_043_),
    .B(s[2]),
    .Y(_050_)
  );
  sky130_fd_sc_hd__a21oi_1 _225_ (
    .A1(_140_),
    .A2(_038_),
    .B1(_021_),
    .Y(_051_)
  );
  sky130_fd_sc_hd__nor2_1 _226_ (
    .A(_018_),
    .B(_047_),
    .Y(_052_)
  );
  sky130_fd_sc_hd__o21ai_0 _227_ (
    .A1(_051_),
    .A2(_052_),
    .B1(_043_),
    .Y(_053_)
  );
  sky130_fd_sc_hd__a21boi_0 _228_ (
    .A1(_050_),
    .A2(_053_),
    .B1_N(_049_),
    .Y(_002_)
  );
  sky130_fd_sc_hd__xnor2_1 _229_ (
    .A(_023_),
    .B(_051_),
    .Y(_054_)
  );
  sky130_fd_sc_hd__mux2i_1 _230_ (
    .A0(s[3]),
    .A1(_054_),
    .S(_041_),
    .Y(_055_)
  );
  sky130_fd_sc_hd__nor2b_1 _231_ (
    .A(_055_),
    .B_N(rst_n),
    .Y(_003_)
  );
  sky130_fd_sc_hd__nand2b_1 _232_ (
    .A_N(_041_),
    .B(s[4]),
    .Y(_056_)
  );
  sky130_fd_sc_hd__a21oi_1 _233_ (
    .A1(_023_),
    .A2(_051_),
    .B1(_025_),
    .Y(_057_)
  );
  sky130_fd_sc_hd__a21oi_1 _234_ (
    .A1(_140_),
    .A2(_038_),
    .B1(_026_),
    .Y(_058_)
  );
  sky130_fd_sc_hd__o21ai_0 _235_ (
    .A1(_057_),
    .A2(_058_),
    .B1(_043_),
    .Y(_059_)
  );
  sky130_fd_sc_hd__a21boi_0 _236_ (
    .A1(_056_),
    .A2(_059_),
    .B1_N(_049_),
    .Y(_004_)
  );
  sky130_fd_sc_hd__xnor2_1 _237_ (
    .A(_028_),
    .B(_058_),
    .Y(_060_)
  );
  sky130_fd_sc_hd__mux2i_1 _238_ (
    .A0(s[5]),
    .A1(_060_),
    .S(_041_),
    .Y(_061_)
  );
  sky130_fd_sc_hd__nor2b_1 _239_ (
    .A(_061_),
    .B_N(rst_n),
    .Y(_005_)
  );
  sky130_fd_sc_hd__nand2b_1 _240_ (
    .A_N(_041_),
    .B(s[6]),
    .Y(_062_)
  );
  sky130_fd_sc_hd__a21oi_1 _241_ (
    .A1(_028_),
    .A2(_058_),
    .B1(_030_),
    .Y(_063_)
  );
  sky130_fd_sc_hd__a21oi_1 _242_ (
    .A1(_140_),
    .A2(_038_),
    .B1(_031_),
    .Y(_064_)
  );
  sky130_fd_sc_hd__o21ai_0 _243_ (
    .A1(_063_),
    .A2(_064_),
    .B1(_043_),
    .Y(_065_)
  );
  sky130_fd_sc_hd__a21boi_0 _244_ (
    .A1(_062_),
    .A2(_065_),
    .B1_N(_049_),
    .Y(_006_)
  );
  sky130_fd_sc_hd__xnor2_1 _245_ (
    .A(_016_),
    .B(_064_),
    .Y(_066_)
  );
  sky130_fd_sc_hd__mux2i_1 _246_ (
    .A0(s[7]),
    .A1(_066_),
    .S(_041_),
    .Y(_067_)
  );
  sky130_fd_sc_hd__nor2b_1 _247_ (
    .A(_067_),
    .B_N(rst_n),
    .Y(_007_)
  );
  sky130_fd_sc_hd__nor2b_1 _248_ (
    .A(_041_),
    .B_N(s[8]),
    .Y(_068_)
  );
  sky130_fd_sc_hd__a22oi_1 _249_ (
    .A1(_016_),
    .A2(_032_),
    .B1(_038_),
    .B2(_140_),
    .Y(_069_)
  );
  sky130_fd_sc_hd__o21ai_0 _250_ (
    .A1(_034_),
    .A2(_069_),
    .B1(_043_),
    .Y(_070_)
  );
  sky130_fd_sc_hd__a21oi_1 _251_ (
    .A1(_034_),
    .A2(_069_),
    .B1(_070_),
    .Y(_071_)
  );
  sky130_fd_sc_hd__o21a_1 _252_ (
    .A1(_068_),
    .A2(_071_),
    .B1(_049_),
    .X(_008_)
  );
  sky130_fd_sc_hd__nor2b_1 _253_ (
    .A(_041_),
    .B_N(s[9]),
    .Y(_072_)
  );
  sky130_fd_sc_hd__a21oi_1 _254_ (
    .A1(_140_),
    .A2(_038_),
    .B1(_035_),
    .Y(_073_)
  );
  sky130_fd_sc_hd__o21ai_0 _255_ (
    .A1(_146_),
    .A2(_073_),
    .B1(_043_),
    .Y(_074_)
  );
  sky130_fd_sc_hd__a21oi_1 _256_ (
    .A1(_146_),
    .A2(_073_),
    .B1(_074_),
    .Y(_075_)
  );
  sky130_fd_sc_hd__o21a_1 _257_ (
    .A1(_072_),
    .A2(_075_),
    .B1(_049_),
    .X(_009_)
  );
  sky130_fd_sc_hd__a211o_1 _258_ (
    .A1(_140_),
    .A2(_038_),
    .B1(_036_),
    .C1(_144_),
    .X(_076_)
  );
  sky130_fd_sc_hd__o21ai_0 _259_ (
    .A1(_140_),
    .A2(_036_),
    .B1(_144_),
    .Y(_077_)
  );
  sky130_fd_sc_hd__nand3_1 _260_ (
    .A(_041_),
    .B(_076_),
    .C(_077_),
    .Y(_078_)
  );
  sky130_fd_sc_hd__o21ai_0 _261_ (
    .A1(_043_),
    .A2(_114_),
    .B1(_078_),
    .Y(_079_)
  );
  sky130_fd_sc_hd__and2_0 _262_ (
    .A(_049_),
    .B(_079_),
    .X(_010_)
  );
  sky130_fd_sc_hd__nor2b_1 _263_ (
    .A(x_valid),
    .B_N(s[11]),
    .Y(_080_)
  );
  sky130_fd_sc_hd__nand2_1 _264_ (
    .A(_043_),
    .B(_038_),
    .Y(_081_)
  );
  sky130_fd_sc_hd__a21oi_1 _265_ (
    .A1(_142_),
    .A2(_076_),
    .B1(_081_),
    .Y(_082_)
  );
  sky130_fd_sc_hd__o21a_1 _266_ (
    .A1(_080_),
    .A2(_082_),
    .B1(_049_),
    .X(_011_)
  );
  sky130_fd_sc_hd__nor2b_1 _267_ (
    .A(x_valid),
    .B_N(s[12]),
    .Y(_083_)
  );
  sky130_fd_sc_hd__nor3b_1 _268_ (
    .A(_140_),
    .B(_038_),
    .C_N(_041_),
    .Y(_084_)
  );
  sky130_fd_sc_hd__o21a_1 _269_ (
    .A1(_083_),
    .A2(_084_),
    .B1(_049_),
    .X(_012_)
  );
  sky130_fd_sc_hd__nand2b_1 _270_ (
    .A_N(y_valid),
    .B(good),
    .Y(_085_)
  );
  sky130_fd_sc_hd__inv_1 _271_ (
    .A(y0[3]),
    .Y(_086_)
  );
  sky130_fd_sc_hd__inv_1 _272_ (
    .A(y0[6]),
    .Y(_087_)
  );
  sky130_fd_sc_hd__a222oi_1 _273_ (
    .A1(_125_),
    .A2(y0[2]),
    .B1(_086_),
    .B2(s[3]),
    .C1(s[6]),
    .C2(_087_),
    .Y(_088_)
  );
  sky130_fd_sc_hd__xor2_1 _274_ (
    .A(s[9]),
    .B(y0[9]),
    .X(_089_)
  );
  sky130_fd_sc_hd__inv_1 _275_ (
    .A(y0[8]),
    .Y(_090_)
  );
  sky130_fd_sc_hd__o22ai_1 _276_ (
    .A1(_125_),
    .A2(y0[2]),
    .B1(_090_),
    .B2(s[8]),
    .Y(_091_)
  );
  sky130_fd_sc_hd__inv_1 _277_ (
    .A(y0[0]),
    .Y(_092_)
  );
  sky130_fd_sc_hd__inv_1 _278_ (
    .A(s[1]),
    .Y(_093_)
  );
  sky130_fd_sc_hd__o22ai_1 _279_ (
    .A1(s[0]),
    .A2(_092_),
    .B1(y0[1]),
    .B2(_093_),
    .Y(_094_)
  );
  sky130_fd_sc_hd__o2bb2ai_1 _280_ (
    .A1_N(s[0]),
    .A2_N(_092_),
    .B1(_086_),
    .B2(s[3]),
    .Y(_095_)
  );
  sky130_fd_sc_hd__nor4_1 _281_ (
    .A(_089_),
    .B(_091_),
    .C(_094_),
    .D(_095_),
    .Y(_096_)
  );
  sky130_fd_sc_hd__nor2_1 _282_ (
    .A(_118_),
    .B(y0[7]),
    .Y(_097_)
  );
  sky130_fd_sc_hd__o21ai_0 _283_ (
    .A1(_114_),
    .A2(y0[10]),
    .B1(y_valid),
    .Y(_098_)
  );
  sky130_fd_sc_hd__o2bb2ai_1 _284_ (
    .A1_N(_114_),
    .A2_N(y0[10]),
    .B1(y0[5]),
    .B2(_121_),
    .Y(_099_)
  );
  sky130_fd_sc_hd__a2111oi_0 _285_ (
    .A1(_093_),
    .A2(y0[1]),
    .B1(_097_),
    .C1(_098_),
    .D1(_099_),
    .Y(_100_)
  );
  sky130_fd_sc_hd__inv_1 _286_ (
    .A(y0[4]),
    .Y(_101_)
  );
  sky130_fd_sc_hd__o2bb2ai_1 _287_ (
    .A1_N(s[8]),
    .A2_N(_090_),
    .B1(_101_),
    .B2(s[4]),
    .Y(_102_)
  );
  sky130_fd_sc_hd__xor2_1 _288_ (
    .A(s[11]),
    .B(y0[11]),
    .X(_103_)
  );
  sky130_fd_sc_hd__o2bb2ai_1 _289_ (
    .A1_N(_121_),
    .A2_N(y0[5]),
    .B1(_087_),
    .B2(s[6]),
    .Y(_104_)
  );
  sky130_fd_sc_hd__a22o_1 _290_ (
    .A1(s[4]),
    .A2(_101_),
    .B1(y0[7]),
    .B2(_118_),
    .X(_105_)
  );
  sky130_fd_sc_hd__nor4_1 _291_ (
    .A(_102_),
    .B(_103_),
    .C(_104_),
    .D(_105_),
    .Y(_106_)
  );
  sky130_fd_sc_hd__nand4_1 _292_ (
    .A(_088_),
    .B(_096_),
    .C(_100_),
    .D(_106_),
    .Y(_107_)
  );
  sky130_fd_sc_hd__a21boi_0 _293_ (
    .A1(_085_),
    .A2(_107_),
    .B1_N(_049_),
    .Y(_013_)
  );
  sky130_fd_sc_hd__and2_0 _294_ (
    .A(y_valid),
    .B(rst_n),
    .X(_014_)
  );
  sky130_fd_sc_hd__dfxtp_1 _295_ (
    .CLK(\u_cg.gclk ),
    .D(_000_),
    .Q(s[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _296_ (
    .CLK(\u_cg.gclk ),
    .D(_001_),
    .Q(s[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _297_ (
    .CLK(\u_cg.gclk ),
    .D(_002_),
    .Q(s[2])
  );
  sky130_fd_sc_hd__dfxtp_1 _298_ (
    .CLK(\u_cg.gclk ),
    .D(_003_),
    .Q(s[3])
  );
  sky130_fd_sc_hd__dfxtp_1 _299_ (
    .CLK(\u_cg.gclk ),
    .D(_004_),
    .Q(s[4])
  );
  sky130_fd_sc_hd__dfxtp_1 _300_ (
    .CLK(\u_cg.gclk ),
    .D(_005_),
    .Q(s[5])
  );
  sky130_fd_sc_hd__dfxtp_1 _301_ (
    .CLK(\u_cg.gclk ),
    .D(_006_),
    .Q(s[6])
  );
  sky130_fd_sc_hd__dfxtp_1 _302_ (
    .CLK(\u_cg.gclk ),
    .D(_007_),
    .Q(s[7])
  );
  sky130_fd_sc_hd__dfxtp_1 _303_ (
    .CLK(\u_cg.gclk ),
    .D(_008_),
    .Q(s[8])
  );
  sky130_fd_sc_hd__dfxtp_1 _304_ (
    .CLK(\u_cg.gclk ),
    .D(_009_),
    .Q(s[9])
  );
  sky130_fd_sc_hd__dfxtp_1 _305_ (
    .CLK(\u_cg.gclk ),
    .D(_010_),
    .Q(s[10])
  );
  sky130_fd_sc_hd__dfxtp_1 _306_ (
    .CLK(\u_cg.gclk ),
    .D(_011_),
    .Q(s[11])
  );
  sky130_fd_sc_hd__dfxtp_1 _307_ (
    .CLK(\u_cg.gclk ),
    .D(_012_),
    .Q(s[12])
  );
  sky130_fd_sc_hd__dfxtp_1 _308_ (
    .CLK(\u_cg.gclk ),
    .D(_013_),
    .Q(good)
  );
  sky130_fd_sc_hd__dfxtp_1 _309_ (
    .CLK(\u_cg.gclk ),
    .D(_014_),
    .Q(valid)
  );
  sky130_fd_sc_hd__dlclkp_1 \u_cg.u_icg  (
    .CLK(clk),
    .GATE(\u_cg.en ),
    .GCLK(\u_cg.gclk )
  );
  assign en = \u_cg.en ;
  assign full = s[11:0];
  assign gclk = \u_cg.gclk ;
  assign \u_cg.clk  = clk;
endmodule
