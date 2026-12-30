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
  wire _147_;
  wire _148_;
  wire _149_;
  wire _150_;
  wire _151_;
  wire _152_;
  wire _153_;
  wire _154_;
  wire _155_;
  input begin_t;
  wire begin_t;
  input clk;
  wire clk;
  wire en;
  wire [12:0] full;
  wire gclk;
  output good;
  wire good;
  input rst_n;
  wire rst_n;
  wire [13:0] s;
  wire \u_cg.clk ;
  wire \u_cg.en ;
  wire \u_cg.gclk ;
  output valid;
  wire valid;
  input [12:0] x;
  wire [12:0] x;
  input x_valid;
  wire x_valid;
  input [12:0] y0;
  wire [12:0] y0;
  input y_valid;
  wire y_valid;
  sky130_fd_sc_hd__or4b_2 _156_ (
    .A(y_valid),
    .B(x_valid),
    .C(valid),
    .D_N(rst_n),
    .X(\u_cg.en )
  );
  sky130_fd_sc_hd__and3b_1 _157_ (
    .A_N(begin_t),
    .B(x[0]),
    .C(s[0]),
    .X(_121_)
  );
  sky130_fd_sc_hd__buf_1 _158_ (
    .A(begin_t),
    .X(_122_)
  );
  sky130_fd_sc_hd__inv_1 _159_ (
    .A(_122_),
    .Y(_123_)
  );
  sky130_fd_sc_hd__a21oi_1 _160_ (
    .A1(s[0]),
    .A2(_123_),
    .B1(x[0]),
    .Y(_124_)
  );
  sky130_fd_sc_hd__or2_2 _161_ (
    .A(_121_),
    .B(_124_),
    .X(_125_)
  );
  sky130_fd_sc_hd__nor2b_1 _162_ (
    .A(_122_),
    .B_N(s[12]),
    .Y(_126_)
  );
  sky130_fd_sc_hd__nor2b_1 _163_ (
    .A(_122_),
    .B_N(s[11]),
    .Y(_127_)
  );
  sky130_fd_sc_hd__nor2b_1 _164_ (
    .A(_122_),
    .B_N(s[10]),
    .Y(_128_)
  );
  sky130_fd_sc_hd__inv_1 _165_ (
    .A(s[9]),
    .Y(_129_)
  );
  sky130_fd_sc_hd__nor2_1 _166_ (
    .A(_129_),
    .B(_122_),
    .Y(_130_)
  );
  sky130_fd_sc_hd__inv_1 _167_ (
    .A(s[8]),
    .Y(_131_)
  );
  sky130_fd_sc_hd__nor2_1 _168_ (
    .A(_131_),
    .B(_122_),
    .Y(_132_)
  );
  sky130_fd_sc_hd__nor2b_1 _169_ (
    .A(_122_),
    .B_N(s[7]),
    .Y(_133_)
  );
  sky130_fd_sc_hd__inv_1 _170_ (
    .A(s[6]),
    .Y(_134_)
  );
  sky130_fd_sc_hd__nor2_1 _171_ (
    .A(_134_),
    .B(_122_),
    .Y(_135_)
  );
  sky130_fd_sc_hd__inv_1 _172_ (
    .A(s[5]),
    .Y(_136_)
  );
  sky130_fd_sc_hd__nor2_1 _173_ (
    .A(_136_),
    .B(_122_),
    .Y(_137_)
  );
  sky130_fd_sc_hd__inv_1 _174_ (
    .A(s[4]),
    .Y(_138_)
  );
  sky130_fd_sc_hd__nor2_1 _175_ (
    .A(_138_),
    .B(begin_t),
    .Y(_139_)
  );
  sky130_fd_sc_hd__inv_1 _176_ (
    .A(s[3]),
    .Y(_140_)
  );
  sky130_fd_sc_hd__nor2_1 _177_ (
    .A(_140_),
    .B(begin_t),
    .Y(_141_)
  );
  sky130_fd_sc_hd__inv_1 _178_ (
    .A(s[2]),
    .Y(_142_)
  );
  sky130_fd_sc_hd__nor2_1 _179_ (
    .A(_142_),
    .B(begin_t),
    .Y(_143_)
  );
  sky130_fd_sc_hd__nor2b_1 _180_ (
    .A(begin_t),
    .B_N(s[1]),
    .Y(_144_)
  );
  sky130_fd_sc_hd__maj3_1 _181_ (
    .A(x[1]),
    .B(_121_),
    .C(_144_),
    .X(_145_)
  );
  sky130_fd_sc_hd__maj3_1 _182_ (
    .A(x[2]),
    .B(_143_),
    .C(_145_),
    .X(_146_)
  );
  sky130_fd_sc_hd__maj3_1 _183_ (
    .A(x[3]),
    .B(_141_),
    .C(_146_),
    .X(_147_)
  );
  sky130_fd_sc_hd__maj3_1 _184_ (
    .A(x[4]),
    .B(_139_),
    .C(_147_),
    .X(_148_)
  );
  sky130_fd_sc_hd__maj3_1 _185_ (
    .A(x[5]),
    .B(_137_),
    .C(_148_),
    .X(_149_)
  );
  sky130_fd_sc_hd__maj3_1 _186_ (
    .A(x[6]),
    .B(_135_),
    .C(_149_),
    .X(_150_)
  );
  sky130_fd_sc_hd__maj3_1 _187_ (
    .A(x[7]),
    .B(_133_),
    .C(_150_),
    .X(_151_)
  );
  sky130_fd_sc_hd__maj3_1 _188_ (
    .A(x[8]),
    .B(_132_),
    .C(_151_),
    .X(_152_)
  );
  sky130_fd_sc_hd__maj3_1 _189_ (
    .A(x[9]),
    .B(_130_),
    .C(_152_),
    .X(_153_)
  );
  sky130_fd_sc_hd__maj3_1 _190_ (
    .A(x[10]),
    .B(_128_),
    .C(_153_),
    .X(_154_)
  );
  sky130_fd_sc_hd__maj3_1 _191_ (
    .A(x[11]),
    .B(_127_),
    .C(_154_),
    .X(_155_)
  );
  sky130_fd_sc_hd__maj3_1 _192_ (
    .A(x[12]),
    .B(_126_),
    .C(_155_),
    .X(_016_)
  );
  sky130_fd_sc_hd__nor2b_1 _193_ (
    .A(_122_),
    .B_N(s[13]),
    .Y(_017_)
  );
  sky130_fd_sc_hd__xnor2_1 _194_ (
    .A(_016_),
    .B(_017_),
    .Y(_018_)
  );
  sky130_fd_sc_hd__xor2_1 _195_ (
    .A(x[12]),
    .B(_126_),
    .X(_019_)
  );
  sky130_fd_sc_hd__xnor2_1 _196_ (
    .A(_155_),
    .B(_019_),
    .Y(_020_)
  );
  sky130_fd_sc_hd__xnor2_1 _197_ (
    .A(x[9]),
    .B(_130_),
    .Y(_021_)
  );
  sky130_fd_sc_hd__xnor2_1 _198_ (
    .A(_021_),
    .B(_152_),
    .Y(_022_)
  );
  sky130_fd_sc_hd__xor2_1 _199_ (
    .A(x[1]),
    .B(_144_),
    .X(_023_)
  );
  sky130_fd_sc_hd__xnor2_1 _200_ (
    .A(_121_),
    .B(_023_),
    .Y(_024_)
  );
  sky130_fd_sc_hd__xor2_1 _201_ (
    .A(x[2]),
    .B(_143_),
    .X(_025_)
  );
  sky130_fd_sc_hd__xnor2_1 _202_ (
    .A(_025_),
    .B(_145_),
    .Y(_026_)
  );
  sky130_fd_sc_hd__nand3_1 _203_ (
    .A(_125_),
    .B(_024_),
    .C(_026_),
    .Y(_027_)
  );
  sky130_fd_sc_hd__xor2_1 _204_ (
    .A(x[3]),
    .B(_141_),
    .X(_028_)
  );
  sky130_fd_sc_hd__xnor2_1 _205_ (
    .A(_146_),
    .B(_028_),
    .Y(_029_)
  );
  sky130_fd_sc_hd__xor2_1 _206_ (
    .A(x[4]),
    .B(_139_),
    .X(_030_)
  );
  sky130_fd_sc_hd__xnor2_1 _207_ (
    .A(_030_),
    .B(_147_),
    .Y(_031_)
  );
  sky130_fd_sc_hd__nand3b_1 _208_ (
    .A_N(_027_),
    .B(_029_),
    .C(_031_),
    .Y(_032_)
  );
  sky130_fd_sc_hd__xor2_1 _209_ (
    .A(x[5]),
    .B(_137_),
    .X(_033_)
  );
  sky130_fd_sc_hd__xnor2_1 _210_ (
    .A(_148_),
    .B(_033_),
    .Y(_034_)
  );
  sky130_fd_sc_hd__xor2_1 _211_ (
    .A(x[6]),
    .B(_135_),
    .X(_035_)
  );
  sky130_fd_sc_hd__xnor2_1 _212_ (
    .A(_035_),
    .B(_149_),
    .Y(_036_)
  );
  sky130_fd_sc_hd__nand3b_1 _213_ (
    .A_N(_032_),
    .B(_034_),
    .C(_036_),
    .Y(_037_)
  );
  sky130_fd_sc_hd__xor2_1 _214_ (
    .A(x[7]),
    .B(_133_),
    .X(_038_)
  );
  sky130_fd_sc_hd__xnor2_1 _215_ (
    .A(_038_),
    .B(_150_),
    .Y(_039_)
  );
  sky130_fd_sc_hd__nand2b_1 _216_ (
    .A_N(_037_),
    .B(_039_),
    .Y(_040_)
  );
  sky130_fd_sc_hd__xor2_1 _217_ (
    .A(x[8]),
    .B(_132_),
    .X(_041_)
  );
  sky130_fd_sc_hd__xnor2_1 _218_ (
    .A(_041_),
    .B(_151_),
    .Y(_042_)
  );
  sky130_fd_sc_hd__nand2b_1 _219_ (
    .A_N(_040_),
    .B(_042_),
    .Y(_043_)
  );
  sky130_fd_sc_hd__nand2_1 _220_ (
    .A(_022_),
    .B(_043_),
    .Y(_044_)
  );
  sky130_fd_sc_hd__xor2_1 _221_ (
    .A(x[10]),
    .B(_128_),
    .X(_045_)
  );
  sky130_fd_sc_hd__xnor2_1 _222_ (
    .A(_045_),
    .B(_153_),
    .Y(_046_)
  );
  sky130_fd_sc_hd__xor2_1 _223_ (
    .A(x[11]),
    .B(_127_),
    .X(_047_)
  );
  sky130_fd_sc_hd__xnor2_1 _224_ (
    .A(_047_),
    .B(_154_),
    .Y(_048_)
  );
  sky130_fd_sc_hd__or2_2 _225_ (
    .A(_046_),
    .B(_048_),
    .X(_049_)
  );
  sky130_fd_sc_hd__or3_1 _226_ (
    .A(_020_),
    .B(_044_),
    .C(_049_),
    .X(_050_)
  );
  sky130_fd_sc_hd__buf_1 _227_ (
    .A(_050_),
    .X(_051_)
  );
  sky130_fd_sc_hd__nand2_1 _228_ (
    .A(_018_),
    .B(_051_),
    .Y(_052_)
  );
  sky130_fd_sc_hd__xnor2_1 _229_ (
    .A(_125_),
    .B(_052_),
    .Y(_053_)
  );
  sky130_fd_sc_hd__buf_1 _230_ (
    .A(x_valid),
    .X(_054_)
  );
  sky130_fd_sc_hd__mux2i_1 _231_ (
    .A0(s[0]),
    .A1(_053_),
    .S(_054_),
    .Y(_055_)
  );
  sky130_fd_sc_hd__nor2b_1 _232_ (
    .A(_055_),
    .B_N(rst_n),
    .Y(_000_)
  );
  sky130_fd_sc_hd__buf_1 _233_ (
    .A(x_valid),
    .X(_056_)
  );
  sky130_fd_sc_hd__nand2b_1 _234_ (
    .A_N(_056_),
    .B(s[1]),
    .Y(_057_)
  );
  sky130_fd_sc_hd__a21oi_1 _235_ (
    .A1(_125_),
    .A2(_052_),
    .B1(_024_),
    .Y(_058_)
  );
  sky130_fd_sc_hd__nand2_1 _236_ (
    .A(_125_),
    .B(_024_),
    .Y(_059_)
  );
  sky130_fd_sc_hd__a21oi_1 _237_ (
    .A1(_018_),
    .A2(_051_),
    .B1(_059_),
    .Y(_060_)
  );
  sky130_fd_sc_hd__o21ai_0 _238_ (
    .A1(_058_),
    .A2(_060_),
    .B1(_056_),
    .Y(_061_)
  );
  sky130_fd_sc_hd__buf_1 _239_ (
    .A(rst_n),
    .X(_062_)
  );
  sky130_fd_sc_hd__a21boi_0 _240_ (
    .A1(_057_),
    .A2(_061_),
    .B1_N(_062_),
    .Y(_001_)
  );
  sky130_fd_sc_hd__a21oi_1 _241_ (
    .A1(_018_),
    .A2(_051_),
    .B1(_027_),
    .Y(_063_)
  );
  sky130_fd_sc_hd__o21bai_1 _242_ (
    .A1(_026_),
    .A2(_060_),
    .B1_N(_063_),
    .Y(_064_)
  );
  sky130_fd_sc_hd__mux2i_1 _243_ (
    .A0(s[2]),
    .A1(_064_),
    .S(_054_),
    .Y(_065_)
  );
  sky130_fd_sc_hd__nor2b_1 _244_ (
    .A(_065_),
    .B_N(rst_n),
    .Y(_002_)
  );
  sky130_fd_sc_hd__xnor2_1 _245_ (
    .A(_029_),
    .B(_063_),
    .Y(_066_)
  );
  sky130_fd_sc_hd__mux2i_1 _246_ (
    .A0(s[3]),
    .A1(_066_),
    .S(_054_),
    .Y(_067_)
  );
  sky130_fd_sc_hd__nor2b_1 _247_ (
    .A(_067_),
    .B_N(rst_n),
    .Y(_003_)
  );
  sky130_fd_sc_hd__nand2b_1 _248_ (
    .A_N(_056_),
    .B(s[4]),
    .Y(_068_)
  );
  sky130_fd_sc_hd__a21oi_1 _249_ (
    .A1(_029_),
    .A2(_063_),
    .B1(_031_),
    .Y(_069_)
  );
  sky130_fd_sc_hd__a21oi_1 _250_ (
    .A1(_018_),
    .A2(_051_),
    .B1(_032_),
    .Y(_070_)
  );
  sky130_fd_sc_hd__o21ai_0 _251_ (
    .A1(_069_),
    .A2(_070_),
    .B1(_056_),
    .Y(_071_)
  );
  sky130_fd_sc_hd__a21boi_0 _252_ (
    .A1(_068_),
    .A2(_071_),
    .B1_N(_062_),
    .Y(_004_)
  );
  sky130_fd_sc_hd__xnor2_1 _253_ (
    .A(_034_),
    .B(_070_),
    .Y(_072_)
  );
  sky130_fd_sc_hd__mux2i_1 _254_ (
    .A0(s[5]),
    .A1(_072_),
    .S(_054_),
    .Y(_073_)
  );
  sky130_fd_sc_hd__nor2b_1 _255_ (
    .A(_073_),
    .B_N(rst_n),
    .Y(_005_)
  );
  sky130_fd_sc_hd__nand2b_1 _256_ (
    .A_N(_056_),
    .B(s[6]),
    .Y(_074_)
  );
  sky130_fd_sc_hd__a21oi_1 _257_ (
    .A1(_034_),
    .A2(_070_),
    .B1(_036_),
    .Y(_075_)
  );
  sky130_fd_sc_hd__a21oi_1 _258_ (
    .A1(_018_),
    .A2(_051_),
    .B1(_037_),
    .Y(_076_)
  );
  sky130_fd_sc_hd__o21ai_0 _259_ (
    .A1(_075_),
    .A2(_076_),
    .B1(_056_),
    .Y(_077_)
  );
  sky130_fd_sc_hd__a21boi_0 _260_ (
    .A1(_074_),
    .A2(_077_),
    .B1_N(_062_),
    .Y(_006_)
  );
  sky130_fd_sc_hd__nand2b_1 _261_ (
    .A_N(_054_),
    .B(s[7]),
    .Y(_078_)
  );
  sky130_fd_sc_hd__a21oi_1 _262_ (
    .A1(_018_),
    .A2(_051_),
    .B1(_040_),
    .Y(_079_)
  );
  sky130_fd_sc_hd__nor2_1 _263_ (
    .A(_039_),
    .B(_076_),
    .Y(_080_)
  );
  sky130_fd_sc_hd__o21ai_0 _264_ (
    .A1(_079_),
    .A2(_080_),
    .B1(_056_),
    .Y(_081_)
  );
  sky130_fd_sc_hd__a21boi_0 _265_ (
    .A1(_078_),
    .A2(_081_),
    .B1_N(_062_),
    .Y(_007_)
  );
  sky130_fd_sc_hd__xnor2_1 _266_ (
    .A(_042_),
    .B(_079_),
    .Y(_082_)
  );
  sky130_fd_sc_hd__mux2i_1 _267_ (
    .A0(s[8]),
    .A1(_082_),
    .S(_054_),
    .Y(_083_)
  );
  sky130_fd_sc_hd__nor2b_1 _268_ (
    .A(_083_),
    .B_N(rst_n),
    .Y(_008_)
  );
  sky130_fd_sc_hd__a21oi_1 _269_ (
    .A1(_043_),
    .A2(_052_),
    .B1(_022_),
    .Y(_084_)
  );
  sky130_fd_sc_hd__a21o_1 _270_ (
    .A1(_018_),
    .A2(_051_),
    .B1(_044_),
    .X(_085_)
  );
  sky130_fd_sc_hd__nand2_1 _271_ (
    .A(_054_),
    .B(_085_),
    .Y(_086_)
  );
  sky130_fd_sc_hd__o22ai_1 _272_ (
    .A1(_056_),
    .A2(_129_),
    .B1(_084_),
    .B2(_086_),
    .Y(_087_)
  );
  sky130_fd_sc_hd__and2_0 _273_ (
    .A(_062_),
    .B(_087_),
    .X(_009_)
  );
  sky130_fd_sc_hd__nand2b_1 _274_ (
    .A_N(_054_),
    .B(s[10]),
    .Y(_088_)
  );
  sky130_fd_sc_hd__nor2_1 _275_ (
    .A(_046_),
    .B(_085_),
    .Y(_089_)
  );
  sky130_fd_sc_hd__nand2_1 _276_ (
    .A(_046_),
    .B(_085_),
    .Y(_090_)
  );
  sky130_fd_sc_hd__nand3b_1 _277_ (
    .A_N(_089_),
    .B(_090_),
    .C(_056_),
    .Y(_091_)
  );
  sky130_fd_sc_hd__a21boi_0 _278_ (
    .A1(_088_),
    .A2(_091_),
    .B1_N(_062_),
    .Y(_010_)
  );
  sky130_fd_sc_hd__nand2b_1 _279_ (
    .A_N(_054_),
    .B(s[11]),
    .Y(_092_)
  );
  sky130_fd_sc_hd__inv_1 _280_ (
    .A(_048_),
    .Y(_093_)
  );
  sky130_fd_sc_hd__o221ai_1 _281_ (
    .A1(_049_),
    .A2(_085_),
    .B1(_089_),
    .B2(_093_),
    .C1(_056_),
    .Y(_094_)
  );
  sky130_fd_sc_hd__a21boi_0 _282_ (
    .A1(_092_),
    .A2(_094_),
    .B1_N(_062_),
    .Y(_011_)
  );
  sky130_fd_sc_hd__a211oi_1 _283_ (
    .A1(_018_),
    .A2(_051_),
    .B1(_049_),
    .C1(_044_),
    .Y(_095_)
  );
  sky130_fd_sc_hd__xnor2_1 _284_ (
    .A(_020_),
    .B(_095_),
    .Y(_096_)
  );
  sky130_fd_sc_hd__mux2i_1 _285_ (
    .A0(s[12]),
    .A1(_096_),
    .S(x_valid),
    .Y(_097_)
  );
  sky130_fd_sc_hd__nor2b_1 _286_ (
    .A(_097_),
    .B_N(rst_n),
    .Y(_012_)
  );
  sky130_fd_sc_hd__nor2b_1 _287_ (
    .A(x_valid),
    .B_N(s[13]),
    .Y(_098_)
  );
  sky130_fd_sc_hd__nor3b_1 _288_ (
    .A(_018_),
    .B(_051_),
    .C_N(_054_),
    .Y(_099_)
  );
  sky130_fd_sc_hd__o21a_1 _289_ (
    .A1(_098_),
    .A2(_099_),
    .B1(_062_),
    .X(_013_)
  );
  sky130_fd_sc_hd__nor2b_1 _290_ (
    .A(y_valid),
    .B_N(good),
    .Y(_100_)
  );
  sky130_fd_sc_hd__a22oi_1 _291_ (
    .A1(_138_),
    .A2(y0[4]),
    .B1(y0[6]),
    .B2(_134_),
    .Y(_101_)
  );
  sky130_fd_sc_hd__inv_1 _292_ (
    .A(y0[10]),
    .Y(_102_)
  );
  sky130_fd_sc_hd__o22ai_1 _293_ (
    .A1(_142_),
    .A2(y0[2]),
    .B1(y0[5]),
    .B2(_136_),
    .Y(_103_)
  );
  sky130_fd_sc_hd__o2bb2ai_1 _294_ (
    .A1_N(_136_),
    .A2_N(y0[5]),
    .B1(y0[6]),
    .B2(_134_),
    .Y(_104_)
  );
  sky130_fd_sc_hd__o22ai_1 _295_ (
    .A1(_138_),
    .A2(y0[4]),
    .B1(_102_),
    .B2(s[10]),
    .Y(_105_)
  );
  sky130_fd_sc_hd__a2111oi_0 _296_ (
    .A1(s[10]),
    .A2(_102_),
    .B1(_103_),
    .C1(_104_),
    .D1(_105_),
    .Y(_106_)
  );
  sky130_fd_sc_hd__inv_1 _297_ (
    .A(y0[12]),
    .Y(_107_)
  );
  sky130_fd_sc_hd__o22ai_1 _298_ (
    .A1(_131_),
    .A2(y0[8]),
    .B1(_107_),
    .B2(s[12]),
    .Y(_108_)
  );
  sky130_fd_sc_hd__xor2_1 _299_ (
    .A(s[11]),
    .B(y0[11]),
    .X(_109_)
  );
  sky130_fd_sc_hd__xor2_1 _300_ (
    .A(s[0]),
    .B(y0[0]),
    .X(_110_)
  );
  sky130_fd_sc_hd__a2111oi_0 _301_ (
    .A1(s[12]),
    .A2(_107_),
    .B1(_108_),
    .C1(_109_),
    .D1(_110_),
    .Y(_111_)
  );
  sky130_fd_sc_hd__nand4_1 _302_ (
    .A(y_valid),
    .B(_101_),
    .C(_106_),
    .D(_111_),
    .Y(_112_)
  );
  sky130_fd_sc_hd__xor2_1 _303_ (
    .A(s[7]),
    .B(y0[7]),
    .X(_113_)
  );
  sky130_fd_sc_hd__inv_1 _304_ (
    .A(s[1]),
    .Y(_114_)
  );
  sky130_fd_sc_hd__o22ai_1 _305_ (
    .A1(_114_),
    .A2(y0[1]),
    .B1(y0[3]),
    .B2(_140_),
    .Y(_115_)
  );
  sky130_fd_sc_hd__a222oi_1 _306_ (
    .A1(_114_),
    .A2(y0[1]),
    .B1(y0[2]),
    .B2(_142_),
    .C1(_140_),
    .C2(y0[3]),
    .Y(_116_)
  );
  sky130_fd_sc_hd__xor2_1 _307_ (
    .A(s[9]),
    .B(y0[9]),
    .X(_117_)
  );
  sky130_fd_sc_hd__a21oi_1 _308_ (
    .A1(_131_),
    .A2(y0[8]),
    .B1(_117_),
    .Y(_118_)
  );
  sky130_fd_sc_hd__nand2_1 _309_ (
    .A(_116_),
    .B(_118_),
    .Y(_119_)
  );
  sky130_fd_sc_hd__nor4_1 _310_ (
    .A(_112_),
    .B(_113_),
    .C(_115_),
    .D(_119_),
    .Y(_120_)
  );
  sky130_fd_sc_hd__o21a_1 _311_ (
    .A1(_100_),
    .A2(_120_),
    .B1(_062_),
    .X(_014_)
  );
  sky130_fd_sc_hd__and2_0 _312_ (
    .A(y_valid),
    .B(_062_),
    .X(_015_)
  );
  sky130_fd_sc_hd__dfxtp_1 _313_ (
    .CLK(\u_cg.gclk ),
    .D(_000_),
    .Q(s[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _314_ (
    .CLK(\u_cg.gclk ),
    .D(_001_),
    .Q(s[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _315_ (
    .CLK(\u_cg.gclk ),
    .D(_002_),
    .Q(s[2])
  );
  sky130_fd_sc_hd__dfxtp_1 _316_ (
    .CLK(\u_cg.gclk ),
    .D(_003_),
    .Q(s[3])
  );
  sky130_fd_sc_hd__dfxtp_1 _317_ (
    .CLK(\u_cg.gclk ),
    .D(_004_),
    .Q(s[4])
  );
  sky130_fd_sc_hd__dfxtp_1 _318_ (
    .CLK(\u_cg.gclk ),
    .D(_005_),
    .Q(s[5])
  );
  sky130_fd_sc_hd__dfxtp_1 _319_ (
    .CLK(\u_cg.gclk ),
    .D(_006_),
    .Q(s[6])
  );
  sky130_fd_sc_hd__dfxtp_1 _320_ (
    .CLK(\u_cg.gclk ),
    .D(_007_),
    .Q(s[7])
  );
  sky130_fd_sc_hd__dfxtp_1 _321_ (
    .CLK(\u_cg.gclk ),
    .D(_008_),
    .Q(s[8])
  );
  sky130_fd_sc_hd__dfxtp_1 _322_ (
    .CLK(\u_cg.gclk ),
    .D(_009_),
    .Q(s[9])
  );
  sky130_fd_sc_hd__dfxtp_1 _323_ (
    .CLK(\u_cg.gclk ),
    .D(_010_),
    .Q(s[10])
  );
  sky130_fd_sc_hd__dfxtp_1 _324_ (
    .CLK(\u_cg.gclk ),
    .D(_011_),
    .Q(s[11])
  );
  sky130_fd_sc_hd__dfxtp_1 _325_ (
    .CLK(\u_cg.gclk ),
    .D(_012_),
    .Q(s[12])
  );
  sky130_fd_sc_hd__dfxtp_1 _326_ (
    .CLK(\u_cg.gclk ),
    .D(_013_),
    .Q(s[13])
  );
  sky130_fd_sc_hd__dfxtp_1 _327_ (
    .CLK(\u_cg.gclk ),
    .D(_014_),
    .Q(good)
  );
  sky130_fd_sc_hd__dfxtp_1 _328_ (
    .CLK(\u_cg.gclk ),
    .D(_015_),
    .Q(valid)
  );
  sky130_fd_sc_hd__dlclkp_1 \u_cg.u_icg  (
    .CLK(clk),
    .GATE(\u_cg.en ),
    .GCLK(\u_cg.gclk )
  );
  assign en = \u_cg.en ;
  assign full = s[12:0];
  assign gclk = \u_cg.gclk ;
  assign \u_cg.clk  = clk;
endmodule
