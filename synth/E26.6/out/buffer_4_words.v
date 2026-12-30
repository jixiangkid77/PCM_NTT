module output_buffer(clk, rst_n, wr_valid, wr_index, wr_data, fix_valid, fix_index, fix_value, rd_index, rd_data);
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
  wire _156_;
  wire _157_;
  wire _158_;
  wire _159_;
  wire _160_;
  wire _161_;
  wire _162_;
  wire _163_;
  wire _164_;
  wire _165_;
  wire _166_;
  wire _167_;
  wire _168_;
  wire _169_;
  wire _170_;
  wire _171_;
  wire _172_;
  wire _173_;
  wire _174_;
  wire _175_;
  wire _176_;
  wire _177_;
  wire _178_;
  wire _179_;
  wire _180_;
  wire _181_;
  wire _182_;
  wire _183_;
  wire _184_;
  wire _185_;
  wire _186_;
  wire _187_;
  wire _188_;
  wire _189_;
  wire _190_;
  wire _191_;
  wire _192_;
  wire _193_;
  wire _194_;
  wire _195_;
  wire _196_;
  wire _197_;
  wire _198_;
  wire _199_;
  wire _200_;
  wire _201_;
  wire _202_;
  wire _203_;
  wire _204_;
  wire _205_;
  wire _206_;
  wire _207_;
  wire _208_;
  wire _209_;
  wire _210_;
  wire _211_;
  wire _212_;
  wire _213_;
  wire _214_;
  wire _215_;
  wire _216_;
  wire _217_;
  wire _218_;
  wire _219_;
  wire _220_;
  wire _221_;
  wire _222_;
  wire _223_;
  wire _224_;
  wire _225_;
  wire _226_;
  wire _227_;
  wire _228_;
  wire _229_;
  wire _230_;
  wire _231_;
  wire _232_;
  wire _233_;
  wire _234_;
  wire _235_;
  wire _236_;
  wire _237_;
  wire _238_;
  wire _239_;
  wire clear;
  input clk;
  wire clk;
  wire [12:0] f0;
  wire [12:0] f1;
  input [1:0] fix_index;
  wire [1:0] fix_index;
  input fix_valid;
  wire fix_valid;
  input [12:0] fix_value;
  wire [12:0] fix_value;
  wire \g[0].gclk ;
  wire \g[0].hit ;
  wire \g[0].u_cg.clk ;
  wire \g[0].u_cg.en ;
  wire \g[0].u_cg.gclk ;
  wire \g[1].gclk ;
  wire \g[1].hit ;
  wire \g[1].u_cg.clk ;
  wire \g[1].u_cg.en ;
  wire \g[1].u_cg.gclk ;
  wire \g[2].gclk ;
  wire \g[2].hit ;
  wire \g[2].u_cg.clk ;
  wire \g[2].u_cg.en ;
  wire \g[2].u_cg.gclk ;
  wire \g[3].gclk ;
  wire \g[3].hit ;
  wire \g[3].u_cg.clk ;
  wire \g[3].u_cg.en ;
  wire \g[3].u_cg.gclk ;
  wire gclk0;
  wire gclk1;
  wire gclk_w;
  wire [1:0] i0;
  wire [1:0] i1;
  output [12:0] rd_data;
  wire [12:0] rd_data;
  input [1:0] rd_index;
  wire [1:0] rd_index;
  input rst_n;
  wire rst_n;
  wire take0;
  wire take1;
  wire \u_cg0.clk ;
  wire \u_cg0.en ;
  wire \u_cg0.gclk ;
  wire \u_cg1.clk ;
  wire \u_cg1.en ;
  wire \u_cg1.gclk ;
  wire \u_cgw.clk ;
  wire \u_cgw.en ;
  wire \u_cgw.gclk ;
  wire v0;
  wire v1;
  wire [12:0] wd;
  wire [12:0] \word[0] ;
  wire [12:0] \word[1] ;
  wire [12:0] \word[2] ;
  wire [12:0] \word[3] ;
  input [12:0] wr_data;
  wire [12:0] wr_data;
  input [1:0] wr_index;
  wire [1:0] wr_index;
  input wr_valid;
  wire wr_valid;
  sky130_fd_sc_hd__and2_0 _240_ (
    .A(v0),
    .B(fix_valid),
    .X(\u_cg1.en )
  );
  sky130_fd_sc_hd__nor2b_1 _241_ (
    .A(v0),
    .B_N(fix_valid),
    .Y(\u_cg0.en )
  );
  sky130_fd_sc_hd__and3_1 _242_ (
    .A(wr_valid),
    .B(wr_index[1]),
    .C(wr_index[0]),
    .X(\g[3].u_cg.en )
  );
  sky130_fd_sc_hd__nor3b_1 _243_ (
    .A(wr_index[1]),
    .B(wr_index[0]),
    .C_N(wr_valid),
    .Y(\g[0].u_cg.en )
  );
  sky130_fd_sc_hd__and3b_1 _244_ (
    .A_N(wr_index[1]),
    .B(wr_index[0]),
    .C(wr_valid),
    .X(\g[1].u_cg.en )
  );
  sky130_fd_sc_hd__nand2_1 _245_ (
    .A(wr_valid),
    .B(wr_index[1]),
    .Y(_002_)
  );
  sky130_fd_sc_hd__nor2_1 _246_ (
    .A(wr_index[0]),
    .B(_002_),
    .Y(\g[2].u_cg.en )
  );
  sky130_fd_sc_hd__xnor2_1 _247_ (
    .A(rd_index[0]),
    .B(i0[0]),
    .Y(_003_)
  );
  sky130_fd_sc_hd__xnor2_1 _248_ (
    .A(rd_index[1]),
    .B(i0[1]),
    .Y(_004_)
  );
  sky130_fd_sc_hd__and3_1 _249_ (
    .A(v0),
    .B(_003_),
    .C(_004_),
    .X(_005_)
  );
  sky130_fd_sc_hd__buf_1 _250_ (
    .A(_005_),
    .X(_006_)
  );
  sky130_fd_sc_hd__nand3_1 _251_ (
    .A(v0),
    .B(_003_),
    .C(_004_),
    .Y(_007_)
  );
  sky130_fd_sc_hd__xnor2_1 _252_ (
    .A(rd_index[0]),
    .B(i1[0]),
    .Y(_008_)
  );
  sky130_fd_sc_hd__xnor2_1 _253_ (
    .A(rd_index[1]),
    .B(i1[1]),
    .Y(_009_)
  );
  sky130_fd_sc_hd__and3_1 _254_ (
    .A(v1),
    .B(_008_),
    .C(_009_),
    .X(_010_)
  );
  sky130_fd_sc_hd__and3_1 _255_ (
    .A(f1[0]),
    .B(_007_),
    .C(_010_),
    .X(_011_)
  );
  sky130_fd_sc_hd__nor2b_1 _256_ (
    .A(rd_index[0]),
    .B_N(rd_index[1]),
    .Y(_012_)
  );
  sky130_fd_sc_hd__nor2_1 _257_ (
    .A(rd_index[1]),
    .B(rd_index[0]),
    .Y(_013_)
  );
  sky130_fd_sc_hd__and2_1 _258_ (
    .A(rd_index[1]),
    .B(rd_index[0]),
    .X(_014_)
  );
  sky130_fd_sc_hd__nor2b_1 _259_ (
    .A(rd_index[1]),
    .B_N(rd_index[0]),
    .Y(_015_)
  );
  sky130_fd_sc_hd__a22o_1 _260_ (
    .A1(\word[3] [0]),
    .A2(_014_),
    .B1(_015_),
    .B2(\word[1] [0]),
    .X(_016_)
  );
  sky130_fd_sc_hd__a221oi_1 _261_ (
    .A1(\word[2] [0]),
    .A2(_012_),
    .B1(_013_),
    .B2(\word[0] [0]),
    .C1(_016_),
    .Y(_017_)
  );
  sky130_fd_sc_hd__a211o_1 _262_ (
    .A1(f0[0]),
    .A2(_006_),
    .B1(_011_),
    .C1(_017_),
    .X(_018_)
  );
  sky130_fd_sc_hd__buf_1 _263_ (
    .A(_006_),
    .X(_019_)
  );
  sky130_fd_sc_hd__a21oi_1 _264_ (
    .A1(f0[0]),
    .A2(_019_),
    .B1(_011_),
    .Y(_020_)
  );
  sky130_fd_sc_hd__nand2b_1 _265_ (
    .A_N(_020_),
    .B(_017_),
    .Y(_021_)
  );
  sky130_fd_sc_hd__nand2_1 _266_ (
    .A(_018_),
    .B(_021_),
    .Y(_022_)
  );
  sky130_fd_sc_hd__buf_1 _267_ (
    .A(_014_),
    .X(_023_)
  );
  sky130_fd_sc_hd__buf_1 _268_ (
    .A(_015_),
    .X(_024_)
  );
  sky130_fd_sc_hd__a22oi_1 _269_ (
    .A1(\word[3] [11]),
    .A2(_023_),
    .B1(_024_),
    .B2(\word[1] [11]),
    .Y(_025_)
  );
  sky130_fd_sc_hd__buf_1 _270_ (
    .A(_012_),
    .X(_026_)
  );
  sky130_fd_sc_hd__nand2_1 _271_ (
    .A(\word[2] [11]),
    .B(_026_),
    .Y(_027_)
  );
  sky130_fd_sc_hd__buf_1 _272_ (
    .A(_013_),
    .X(_028_)
  );
  sky130_fd_sc_hd__nand2_1 _273_ (
    .A(\word[0] [11]),
    .B(_028_),
    .Y(_029_)
  );
  sky130_fd_sc_hd__buf_1 _274_ (
    .A(_010_),
    .X(_030_)
  );
  sky130_fd_sc_hd__a21oi_1 _275_ (
    .A1(f1[11]),
    .A2(_030_),
    .B1(_019_),
    .Y(_031_)
  );
  sky130_fd_sc_hd__buf_1 _276_ (
    .A(_007_),
    .X(_032_)
  );
  sky130_fd_sc_hd__nor2_1 _277_ (
    .A(f0[11]),
    .B(_032_),
    .Y(_033_)
  );
  sky130_fd_sc_hd__nor2_1 _278_ (
    .A(_031_),
    .B(_033_),
    .Y(_034_)
  );
  sky130_fd_sc_hd__nand4_1 _279_ (
    .A(_025_),
    .B(_027_),
    .C(_029_),
    .D(_034_),
    .Y(_035_)
  );
  sky130_fd_sc_hd__inv_1 _280_ (
    .A(_035_),
    .Y(_036_)
  );
  sky130_fd_sc_hd__a31oi_1 _281_ (
    .A1(_025_),
    .A2(_027_),
    .A3(_029_),
    .B1(_034_),
    .Y(_037_)
  );
  sky130_fd_sc_hd__nor2_1 _282_ (
    .A(_036_),
    .B(_037_),
    .Y(_038_)
  );
  sky130_fd_sc_hd__inv_1 _283_ (
    .A(_038_),
    .Y(_039_)
  );
  sky130_fd_sc_hd__a22oi_1 _284_ (
    .A1(\word[3] [10]),
    .A2(_023_),
    .B1(_024_),
    .B2(\word[1] [10]),
    .Y(_040_)
  );
  sky130_fd_sc_hd__nand2_1 _285_ (
    .A(\word[2] [10]),
    .B(_026_),
    .Y(_041_)
  );
  sky130_fd_sc_hd__nand2_1 _286_ (
    .A(\word[0] [10]),
    .B(_028_),
    .Y(_042_)
  );
  sky130_fd_sc_hd__a21oi_1 _287_ (
    .A1(f1[10]),
    .A2(_030_),
    .B1(_019_),
    .Y(_043_)
  );
  sky130_fd_sc_hd__nor2_1 _288_ (
    .A(f0[10]),
    .B(_032_),
    .Y(_044_)
  );
  sky130_fd_sc_hd__nor2_1 _289_ (
    .A(_043_),
    .B(_044_),
    .Y(_045_)
  );
  sky130_fd_sc_hd__nand4_1 _290_ (
    .A(_040_),
    .B(_041_),
    .C(_042_),
    .D(_045_),
    .Y(_046_)
  );
  sky130_fd_sc_hd__a31oi_1 _291_ (
    .A1(_040_),
    .A2(_041_),
    .A3(_042_),
    .B1(_045_),
    .Y(_047_)
  );
  sky130_fd_sc_hd__inv_1 _292_ (
    .A(_047_),
    .Y(_048_)
  );
  sky130_fd_sc_hd__nand2_1 _293_ (
    .A(_046_),
    .B(_048_),
    .Y(_049_)
  );
  sky130_fd_sc_hd__inv_1 _294_ (
    .A(_049_),
    .Y(_050_)
  );
  sky130_fd_sc_hd__nand2_1 _295_ (
    .A(_038_),
    .B(_050_),
    .Y(_051_)
  );
  sky130_fd_sc_hd__a22oi_1 _296_ (
    .A1(\word[3] [9]),
    .A2(_023_),
    .B1(_024_),
    .B2(\word[1] [9]),
    .Y(_052_)
  );
  sky130_fd_sc_hd__nand2_1 _297_ (
    .A(\word[2] [9]),
    .B(_026_),
    .Y(_053_)
  );
  sky130_fd_sc_hd__nand2_1 _298_ (
    .A(\word[0] [9]),
    .B(_028_),
    .Y(_054_)
  );
  sky130_fd_sc_hd__a21oi_1 _299_ (
    .A1(f1[9]),
    .A2(_030_),
    .B1(_019_),
    .Y(_055_)
  );
  sky130_fd_sc_hd__nor2_1 _300_ (
    .A(f0[9]),
    .B(_032_),
    .Y(_056_)
  );
  sky130_fd_sc_hd__nor2_1 _301_ (
    .A(_055_),
    .B(_056_),
    .Y(_057_)
  );
  sky130_fd_sc_hd__nand4_1 _302_ (
    .A(_052_),
    .B(_053_),
    .C(_054_),
    .D(_057_),
    .Y(_058_)
  );
  sky130_fd_sc_hd__a31oi_1 _303_ (
    .A1(_052_),
    .A2(_053_),
    .A3(_054_),
    .B1(_057_),
    .Y(_059_)
  );
  sky130_fd_sc_hd__inv_1 _304_ (
    .A(_059_),
    .Y(_060_)
  );
  sky130_fd_sc_hd__nand2_1 _305_ (
    .A(_058_),
    .B(_060_),
    .Y(_061_)
  );
  sky130_fd_sc_hd__and3_1 _306_ (
    .A(f1[8]),
    .B(_032_),
    .C(_030_),
    .X(_062_)
  );
  sky130_fd_sc_hd__a21oi_1 _307_ (
    .A1(f0[8]),
    .A2(_019_),
    .B1(_062_),
    .Y(_063_)
  );
  sky130_fd_sc_hd__a22o_1 _308_ (
    .A1(\word[3] [8]),
    .A2(_023_),
    .B1(_024_),
    .B2(\word[1] [8]),
    .X(_064_)
  );
  sky130_fd_sc_hd__a221oi_1 _309_ (
    .A1(\word[2] [8]),
    .A2(_026_),
    .B1(_028_),
    .B2(\word[0] [8]),
    .C1(_064_),
    .Y(_065_)
  );
  sky130_fd_sc_hd__nand2b_1 _310_ (
    .A_N(_063_),
    .B(_065_),
    .Y(_066_)
  );
  sky130_fd_sc_hd__nand2b_1 _311_ (
    .A_N(_065_),
    .B(_063_),
    .Y(_067_)
  );
  sky130_fd_sc_hd__nand2_1 _312_ (
    .A(_066_),
    .B(_067_),
    .Y(_068_)
  );
  sky130_fd_sc_hd__nor2_1 _313_ (
    .A(_061_),
    .B(_068_),
    .Y(_069_)
  );
  sky130_fd_sc_hd__a22o_1 _314_ (
    .A1(\word[3] [7]),
    .A2(_023_),
    .B1(_024_),
    .B2(\word[1] [7]),
    .X(_070_)
  );
  sky130_fd_sc_hd__a221oi_1 _315_ (
    .A1(\word[2] [7]),
    .A2(_026_),
    .B1(_028_),
    .B2(\word[0] [7]),
    .C1(_070_),
    .Y(_071_)
  );
  sky130_fd_sc_hd__and3_1 _316_ (
    .A(f1[7]),
    .B(_032_),
    .C(_030_),
    .X(_072_)
  );
  sky130_fd_sc_hd__a21oi_1 _317_ (
    .A1(f0[7]),
    .A2(_019_),
    .B1(_072_),
    .Y(_073_)
  );
  sky130_fd_sc_hd__nor2b_1 _318_ (
    .A(_071_),
    .B_N(_073_),
    .Y(_074_)
  );
  sky130_fd_sc_hd__a22o_1 _319_ (
    .A1(\word[3] [6]),
    .A2(_023_),
    .B1(_024_),
    .B2(\word[1] [6]),
    .X(_075_)
  );
  sky130_fd_sc_hd__a221o_1 _320_ (
    .A1(\word[2] [6]),
    .A2(_026_),
    .B1(_028_),
    .B2(\word[0] [6]),
    .C1(_075_),
    .X(_076_)
  );
  sky130_fd_sc_hd__and3_1 _321_ (
    .A(f1[6]),
    .B(_032_),
    .C(_030_),
    .X(_077_)
  );
  sky130_fd_sc_hd__a21oi_1 _322_ (
    .A1(f0[6]),
    .A2(_019_),
    .B1(_077_),
    .Y(_078_)
  );
  sky130_fd_sc_hd__nand2_1 _323_ (
    .A(_076_),
    .B(_078_),
    .Y(_079_)
  );
  sky130_fd_sc_hd__and3_1 _324_ (
    .A(f1[5]),
    .B(_032_),
    .C(_030_),
    .X(_080_)
  );
  sky130_fd_sc_hd__a21oi_1 _325_ (
    .A1(f0[5]),
    .A2(_019_),
    .B1(_080_),
    .Y(_081_)
  );
  sky130_fd_sc_hd__a22o_1 _326_ (
    .A1(\word[3] [5]),
    .A2(_023_),
    .B1(_024_),
    .B2(\word[1] [5]),
    .X(_082_)
  );
  sky130_fd_sc_hd__a221o_1 _327_ (
    .A1(\word[2] [5]),
    .A2(_026_),
    .B1(_028_),
    .B2(\word[0] [5]),
    .C1(_082_),
    .X(_083_)
  );
  sky130_fd_sc_hd__or2_2 _328_ (
    .A(_081_),
    .B(_083_),
    .X(_084_)
  );
  sky130_fd_sc_hd__nand2_1 _329_ (
    .A(_081_),
    .B(_083_),
    .Y(_085_)
  );
  sky130_fd_sc_hd__nand2_1 _330_ (
    .A(_084_),
    .B(_085_),
    .Y(_086_)
  );
  sky130_fd_sc_hd__and3_1 _331_ (
    .A(f1[4]),
    .B(_032_),
    .C(_030_),
    .X(_087_)
  );
  sky130_fd_sc_hd__a21oi_1 _332_ (
    .A1(f0[4]),
    .A2(_019_),
    .B1(_087_),
    .Y(_088_)
  );
  sky130_fd_sc_hd__a22o_1 _333_ (
    .A1(\word[3] [4]),
    .A2(_023_),
    .B1(_024_),
    .B2(\word[1] [4]),
    .X(_089_)
  );
  sky130_fd_sc_hd__a221oi_1 _334_ (
    .A1(\word[2] [4]),
    .A2(_026_),
    .B1(_028_),
    .B2(\word[0] [4]),
    .C1(_089_),
    .Y(_090_)
  );
  sky130_fd_sc_hd__nand2b_1 _335_ (
    .A_N(_088_),
    .B(_090_),
    .Y(_091_)
  );
  sky130_fd_sc_hd__nand2b_1 _336_ (
    .A_N(_090_),
    .B(_088_),
    .Y(_092_)
  );
  sky130_fd_sc_hd__nand2_1 _337_ (
    .A(_091_),
    .B(_092_),
    .Y(_093_)
  );
  sky130_fd_sc_hd__inv_1 _338_ (
    .A(_093_),
    .Y(_094_)
  );
  sky130_fd_sc_hd__nand3_1 _339_ (
    .A(_084_),
    .B(_085_),
    .C(_094_),
    .Y(_095_)
  );
  sky130_fd_sc_hd__and3_1 _340_ (
    .A(f1[3]),
    .B(_032_),
    .C(_030_),
    .X(_096_)
  );
  sky130_fd_sc_hd__a21oi_1 _341_ (
    .A1(f0[3]),
    .A2(_006_),
    .B1(_096_),
    .Y(_097_)
  );
  sky130_fd_sc_hd__a22o_1 _342_ (
    .A1(\word[3] [3]),
    .A2(_023_),
    .B1(_024_),
    .B2(\word[1] [3]),
    .X(_098_)
  );
  sky130_fd_sc_hd__a221oi_1 _343_ (
    .A1(\word[2] [3]),
    .A2(_026_),
    .B1(_028_),
    .B2(\word[0] [3]),
    .C1(_098_),
    .Y(_099_)
  );
  sky130_fd_sc_hd__xor2_1 _344_ (
    .A(_097_),
    .B(_099_),
    .X(_100_)
  );
  sky130_fd_sc_hd__inv_1 _345_ (
    .A(_100_),
    .Y(_101_)
  );
  sky130_fd_sc_hd__inv_1 _346_ (
    .A(f1[2]),
    .Y(_102_)
  );
  sky130_fd_sc_hd__a31oi_1 _347_ (
    .A1(v0),
    .A2(_003_),
    .A3(_004_),
    .B1(_102_),
    .Y(_103_)
  );
  sky130_fd_sc_hd__a22oi_1 _348_ (
    .A1(f0[2]),
    .A2(_006_),
    .B1(_010_),
    .B2(_103_),
    .Y(_104_)
  );
  sky130_fd_sc_hd__a22o_1 _349_ (
    .A1(\word[3] [2]),
    .A2(_014_),
    .B1(_015_),
    .B2(\word[1] [2]),
    .X(_105_)
  );
  sky130_fd_sc_hd__a221oi_1 _350_ (
    .A1(\word[2] [2]),
    .A2(_012_),
    .B1(_013_),
    .B2(\word[0] [2]),
    .C1(_105_),
    .Y(_106_)
  );
  sky130_fd_sc_hd__xor2_1 _351_ (
    .A(_104_),
    .B(_106_),
    .X(_107_)
  );
  sky130_fd_sc_hd__inv_1 _352_ (
    .A(_107_),
    .Y(_108_)
  );
  sky130_fd_sc_hd__a22o_1 _353_ (
    .A1(\word[3] [1]),
    .A2(_014_),
    .B1(_015_),
    .B2(\word[1] [1]),
    .X(_109_)
  );
  sky130_fd_sc_hd__a221oi_1 _354_ (
    .A1(\word[2] [1]),
    .A2(_012_),
    .B1(_013_),
    .B2(\word[0] [1]),
    .C1(_109_),
    .Y(_110_)
  );
  sky130_fd_sc_hd__inv_1 _355_ (
    .A(f1[1]),
    .Y(_111_)
  );
  sky130_fd_sc_hd__a31oi_1 _356_ (
    .A1(v0),
    .A2(_003_),
    .A3(_004_),
    .B1(_111_),
    .Y(_112_)
  );
  sky130_fd_sc_hd__a22o_1 _357_ (
    .A1(f0[1]),
    .A2(_006_),
    .B1(_010_),
    .B2(_112_),
    .X(_113_)
  );
  sky130_fd_sc_hd__nand2_1 _358_ (
    .A(_110_),
    .B(_113_),
    .Y(_114_)
  );
  sky130_fd_sc_hd__xor2_1 _359_ (
    .A(_110_),
    .B(_113_),
    .X(_115_)
  );
  sky130_fd_sc_hd__nand2_1 _360_ (
    .A(_018_),
    .B(_115_),
    .Y(_116_)
  );
  sky130_fd_sc_hd__nand2_1 _361_ (
    .A(_114_),
    .B(_116_),
    .Y(_117_)
  );
  sky130_fd_sc_hd__nand2b_1 _362_ (
    .A_N(_104_),
    .B(_106_),
    .Y(_118_)
  );
  sky130_fd_sc_hd__nand2b_1 _363_ (
    .A_N(_097_),
    .B(_099_),
    .Y(_119_)
  );
  sky130_fd_sc_hd__o21ai_0 _364_ (
    .A1(_100_),
    .A2(_118_),
    .B1(_119_),
    .Y(_120_)
  );
  sky130_fd_sc_hd__a31oi_1 _365_ (
    .A1(_101_),
    .A2(_108_),
    .A3(_117_),
    .B1(_120_),
    .Y(_121_)
  );
  sky130_fd_sc_hd__o221ai_1 _366_ (
    .A1(_086_),
    .A2(_091_),
    .B1(_095_),
    .B2(_121_),
    .C1(_084_),
    .Y(_122_)
  );
  sky130_fd_sc_hd__nor2_1 _367_ (
    .A(_076_),
    .B(_078_),
    .Y(_123_)
  );
  sky130_fd_sc_hd__a21oi_1 _368_ (
    .A1(_079_),
    .A2(_122_),
    .B1(_123_),
    .Y(_124_)
  );
  sky130_fd_sc_hd__nand2b_1 _369_ (
    .A_N(_073_),
    .B(_071_),
    .Y(_125_)
  );
  sky130_fd_sc_hd__o21ai_0 _370_ (
    .A1(_074_),
    .A2(_124_),
    .B1(_125_),
    .Y(_126_)
  );
  sky130_fd_sc_hd__o21ai_0 _371_ (
    .A1(_059_),
    .A2(_066_),
    .B1(_058_),
    .Y(_127_)
  );
  sky130_fd_sc_hd__a21oi_1 _372_ (
    .A1(_069_),
    .A2(_126_),
    .B1(_127_),
    .Y(_128_)
  );
  sky130_fd_sc_hd__o221ai_1 _373_ (
    .A1(_039_),
    .A2(_046_),
    .B1(_051_),
    .B2(_128_),
    .C1(_035_),
    .Y(_129_)
  );
  sky130_fd_sc_hd__nand2b_1 _374_ (
    .A_N(_071_),
    .B(_073_),
    .Y(_130_)
  );
  sky130_fd_sc_hd__nand2_1 _375_ (
    .A(_125_),
    .B(_130_),
    .Y(_131_)
  );
  sky130_fd_sc_hd__nand2b_1 _376_ (
    .A_N(_123_),
    .B(_079_),
    .Y(_132_)
  );
  sky130_fd_sc_hd__or2_2 _377_ (
    .A(_131_),
    .B(_132_),
    .X(_133_)
  );
  sky130_fd_sc_hd__nor2_1 _378_ (
    .A(_095_),
    .B(_133_),
    .Y(_134_)
  );
  sky130_fd_sc_hd__nand3_1 _379_ (
    .A(_038_),
    .B(_050_),
    .C(_069_),
    .Y(_135_)
  );
  sky130_fd_sc_hd__nor4_1 _380_ (
    .A(_022_),
    .B(_100_),
    .C(_107_),
    .D(_135_),
    .Y(_136_)
  );
  sky130_fd_sc_hd__a22oi_1 _381_ (
    .A1(\word[1] [12]),
    .A2(_024_),
    .B1(_026_),
    .B2(\word[2] [12]),
    .Y(_137_)
  );
  sky130_fd_sc_hd__nand2_1 _382_ (
    .A(\word[3] [12]),
    .B(_023_),
    .Y(_138_)
  );
  sky130_fd_sc_hd__nand2_1 _383_ (
    .A(\word[0] [12]),
    .B(_028_),
    .Y(_139_)
  );
  sky130_fd_sc_hd__a21oi_1 _384_ (
    .A1(f1[12]),
    .A2(_030_),
    .B1(_019_),
    .Y(_140_)
  );
  sky130_fd_sc_hd__nor2_1 _385_ (
    .A(f0[12]),
    .B(_032_),
    .Y(_141_)
  );
  sky130_fd_sc_hd__nor2_1 _386_ (
    .A(_140_),
    .B(_141_),
    .Y(_142_)
  );
  sky130_fd_sc_hd__a31oi_1 _387_ (
    .A1(_137_),
    .A2(_138_),
    .A3(_139_),
    .B1(_142_),
    .Y(_143_)
  );
  sky130_fd_sc_hd__a31oi_1 _388_ (
    .A1(_115_),
    .A2(_134_),
    .A3(_136_),
    .B1(_143_),
    .Y(_144_)
  );
  sky130_fd_sc_hd__nand3_1 _389_ (
    .A(_137_),
    .B(_138_),
    .C(_139_),
    .Y(_145_)
  );
  sky130_fd_sc_hd__nor2b_1 _390_ (
    .A(_145_),
    .B_N(_142_),
    .Y(_146_)
  );
  sky130_fd_sc_hd__a21oi_1 _391_ (
    .A1(_129_),
    .A2(_144_),
    .B1(_146_),
    .Y(_147_)
  );
  sky130_fd_sc_hd__buf_1 _392_ (
    .A(_147_),
    .X(_148_)
  );
  sky130_fd_sc_hd__xnor2_1 _393_ (
    .A(_022_),
    .B(_148_),
    .Y(rd_data[0])
  );
  sky130_fd_sc_hd__buf_1 _394_ (
    .A(_147_),
    .X(_149_)
  );
  sky130_fd_sc_hd__xnor2_1 _395_ (
    .A(_021_),
    .B(_115_),
    .Y(_150_)
  );
  sky130_fd_sc_hd__or2_2 _396_ (
    .A(_018_),
    .B(_115_),
    .X(_151_)
  );
  sky130_fd_sc_hd__a21oi_1 _397_ (
    .A1(_116_),
    .A2(_151_),
    .B1(_147_),
    .Y(_152_)
  );
  sky130_fd_sc_hd__a21oi_1 _398_ (
    .A1(_149_),
    .A2(_150_),
    .B1(_152_),
    .Y(rd_data[1])
  );
  sky130_fd_sc_hd__nor2_1 _399_ (
    .A(_018_),
    .B(_115_),
    .Y(_153_)
  );
  sky130_fd_sc_hd__xnor2_1 _400_ (
    .A(_107_),
    .B(_114_),
    .Y(_154_)
  );
  sky130_fd_sc_hd__xnor2_1 _401_ (
    .A(_153_),
    .B(_154_),
    .Y(_155_)
  );
  sky130_fd_sc_hd__nand2_1 _402_ (
    .A(_021_),
    .B(_115_),
    .Y(_156_)
  );
  sky130_fd_sc_hd__o21ai_0 _403_ (
    .A1(_110_),
    .A2(_113_),
    .B1(_156_),
    .Y(_157_)
  );
  sky130_fd_sc_hd__xnor2_1 _404_ (
    .A(_108_),
    .B(_157_),
    .Y(_158_)
  );
  sky130_fd_sc_hd__mux2i_1 _405_ (
    .A0(_155_),
    .A1(_158_),
    .S(_148_),
    .Y(rd_data[2])
  );
  sky130_fd_sc_hd__nor2b_1 _406_ (
    .A(_106_),
    .B_N(_104_),
    .Y(_159_)
  );
  sky130_fd_sc_hd__a21o_1 _407_ (
    .A1(_108_),
    .A2(_157_),
    .B1(_159_),
    .X(_160_)
  );
  sky130_fd_sc_hd__xnor2_1 _408_ (
    .A(_101_),
    .B(_160_),
    .Y(_161_)
  );
  sky130_fd_sc_hd__maj3_1 _409_ (
    .A(_108_),
    .B(_114_),
    .C(_153_),
    .X(_162_)
  );
  sky130_fd_sc_hd__xor2_1 _410_ (
    .A(_100_),
    .B(_159_),
    .X(_163_)
  );
  sky130_fd_sc_hd__xnor2_1 _411_ (
    .A(_162_),
    .B(_163_),
    .Y(_164_)
  );
  sky130_fd_sc_hd__nor2_1 _412_ (
    .A(_148_),
    .B(_164_),
    .Y(_165_)
  );
  sky130_fd_sc_hd__a21oi_1 _413_ (
    .A1(_149_),
    .A2(_161_),
    .B1(_165_),
    .Y(rd_data[3])
  );
  sky130_fd_sc_hd__nor2b_1 _414_ (
    .A(_099_),
    .B_N(_097_),
    .Y(_166_)
  );
  sky130_fd_sc_hd__a21oi_1 _415_ (
    .A1(_101_),
    .A2(_160_),
    .B1(_166_),
    .Y(_167_)
  );
  sky130_fd_sc_hd__xnor2_1 _416_ (
    .A(_093_),
    .B(_167_),
    .Y(_168_)
  );
  sky130_fd_sc_hd__maj3_1 _417_ (
    .A(_101_),
    .B(_159_),
    .C(_162_),
    .X(_169_)
  );
  sky130_fd_sc_hd__xor2_1 _418_ (
    .A(_093_),
    .B(_166_),
    .X(_170_)
  );
  sky130_fd_sc_hd__xnor2_1 _419_ (
    .A(_169_),
    .B(_170_),
    .Y(_171_)
  );
  sky130_fd_sc_hd__nor2_1 _420_ (
    .A(_148_),
    .B(_171_),
    .Y(_172_)
  );
  sky130_fd_sc_hd__a21oi_1 _421_ (
    .A1(_149_),
    .A2(_168_),
    .B1(_172_),
    .Y(rd_data[4])
  );
  sky130_fd_sc_hd__maj3_1 _422_ (
    .A(_094_),
    .B(_166_),
    .C(_169_),
    .X(_173_)
  );
  sky130_fd_sc_hd__xor2_1 _423_ (
    .A(_086_),
    .B(_092_),
    .X(_174_)
  );
  sky130_fd_sc_hd__xnor2_1 _424_ (
    .A(_173_),
    .B(_174_),
    .Y(_175_)
  );
  sky130_fd_sc_hd__o21ai_0 _425_ (
    .A1(_093_),
    .A2(_167_),
    .B1(_092_),
    .Y(_176_)
  );
  sky130_fd_sc_hd__xnor2_1 _426_ (
    .A(_086_),
    .B(_176_),
    .Y(_177_)
  );
  sky130_fd_sc_hd__nand2_1 _427_ (
    .A(_148_),
    .B(_177_),
    .Y(_178_)
  );
  sky130_fd_sc_hd__o21ai_0 _428_ (
    .A1(_149_),
    .A2(_175_),
    .B1(_178_),
    .Y(rd_data[5])
  );
  sky130_fd_sc_hd__and2_1 _429_ (
    .A(_081_),
    .B(_083_),
    .X(_179_)
  );
  sky130_fd_sc_hd__nor2_1 _430_ (
    .A(_086_),
    .B(_092_),
    .Y(_180_)
  );
  sky130_fd_sc_hd__nor2_1 _431_ (
    .A(_179_),
    .B(_180_),
    .Y(_181_)
  );
  sky130_fd_sc_hd__o21ai_0 _432_ (
    .A1(_095_),
    .A2(_167_),
    .B1(_181_),
    .Y(_182_)
  );
  sky130_fd_sc_hd__xor2_1 _433_ (
    .A(_132_),
    .B(_182_),
    .X(_183_)
  );
  sky130_fd_sc_hd__nand2_1 _434_ (
    .A(_086_),
    .B(_092_),
    .Y(_184_)
  );
  sky130_fd_sc_hd__a21oi_1 _435_ (
    .A1(_173_),
    .A2(_184_),
    .B1(_180_),
    .Y(_185_)
  );
  sky130_fd_sc_hd__xnor2_1 _436_ (
    .A(_179_),
    .B(_132_),
    .Y(_186_)
  );
  sky130_fd_sc_hd__xnor2_1 _437_ (
    .A(_185_),
    .B(_186_),
    .Y(_187_)
  );
  sky130_fd_sc_hd__nor2_1 _438_ (
    .A(_148_),
    .B(_187_),
    .Y(_188_)
  );
  sky130_fd_sc_hd__a21oi_1 _439_ (
    .A1(_149_),
    .A2(_183_),
    .B1(_188_),
    .Y(rd_data[6])
  );
  sky130_fd_sc_hd__inv_1 _440_ (
    .A(_182_),
    .Y(_189_)
  );
  sky130_fd_sc_hd__o21ai_0 _441_ (
    .A1(_132_),
    .A2(_189_),
    .B1(_079_),
    .Y(_190_)
  );
  sky130_fd_sc_hd__xor2_1 _442_ (
    .A(_131_),
    .B(_190_),
    .X(_191_)
  );
  sky130_fd_sc_hd__maj3_1 _443_ (
    .A(_085_),
    .B(_132_),
    .C(_185_),
    .X(_192_)
  );
  sky130_fd_sc_hd__xor2_1 _444_ (
    .A(_079_),
    .B(_131_),
    .X(_193_)
  );
  sky130_fd_sc_hd__xnor2_1 _445_ (
    .A(_192_),
    .B(_193_),
    .Y(_194_)
  );
  sky130_fd_sc_hd__nor2_1 _446_ (
    .A(_148_),
    .B(_194_),
    .Y(_195_)
  );
  sky130_fd_sc_hd__a21oi_1 _447_ (
    .A1(_149_),
    .A2(_191_),
    .B1(_195_),
    .Y(rd_data[7])
  );
  sky130_fd_sc_hd__nor3_1 _448_ (
    .A(_095_),
    .B(_133_),
    .C(_167_),
    .Y(_196_)
  );
  sky130_fd_sc_hd__o22ai_1 _449_ (
    .A1(_079_),
    .A2(_131_),
    .B1(_133_),
    .B2(_181_),
    .Y(_197_)
  );
  sky130_fd_sc_hd__nor3_1 _450_ (
    .A(_074_),
    .B(_196_),
    .C(_197_),
    .Y(_198_)
  );
  sky130_fd_sc_hd__xnor2_1 _451_ (
    .A(_068_),
    .B(_198_),
    .Y(_199_)
  );
  sky130_fd_sc_hd__maj3_1 _452_ (
    .A(_079_),
    .B(_131_),
    .C(_192_),
    .X(_200_)
  );
  sky130_fd_sc_hd__xnor2_1 _453_ (
    .A(_068_),
    .B(_074_),
    .Y(_201_)
  );
  sky130_fd_sc_hd__xnor2_1 _454_ (
    .A(_200_),
    .B(_201_),
    .Y(_202_)
  );
  sky130_fd_sc_hd__nor2_1 _455_ (
    .A(_148_),
    .B(_202_),
    .Y(_203_)
  );
  sky130_fd_sc_hd__a21oi_1 _456_ (
    .A1(_149_),
    .A2(_199_),
    .B1(_203_),
    .Y(rd_data[8])
  );
  sky130_fd_sc_hd__o21ai_0 _457_ (
    .A1(_068_),
    .A2(_198_),
    .B1(_067_),
    .Y(_204_)
  );
  sky130_fd_sc_hd__xor2_1 _458_ (
    .A(_061_),
    .B(_204_),
    .X(_205_)
  );
  sky130_fd_sc_hd__maj3_1 _459_ (
    .A(_068_),
    .B(_130_),
    .C(_200_),
    .X(_206_)
  );
  sky130_fd_sc_hd__a21oi_1 _460_ (
    .A1(_058_),
    .A2(_060_),
    .B1(_067_),
    .Y(_207_)
  );
  sky130_fd_sc_hd__nor2b_1 _461_ (
    .A(_065_),
    .B_N(_063_),
    .Y(_208_)
  );
  sky130_fd_sc_hd__nor2_1 _462_ (
    .A(_061_),
    .B(_208_),
    .Y(_209_)
  );
  sky130_fd_sc_hd__nor2_1 _463_ (
    .A(_207_),
    .B(_209_),
    .Y(_210_)
  );
  sky130_fd_sc_hd__xnor2_1 _464_ (
    .A(_206_),
    .B(_210_),
    .Y(_211_)
  );
  sky130_fd_sc_hd__nor2_1 _465_ (
    .A(_147_),
    .B(_211_),
    .Y(_212_)
  );
  sky130_fd_sc_hd__a21oi_1 _466_ (
    .A1(_149_),
    .A2(_205_),
    .B1(_212_),
    .Y(rd_data[9])
  );
  sky130_fd_sc_hd__a21oi_1 _467_ (
    .A1(_058_),
    .A2(_208_),
    .B1(_059_),
    .Y(_213_)
  );
  sky130_fd_sc_hd__o31ai_1 _468_ (
    .A1(_061_),
    .A2(_068_),
    .A3(_198_),
    .B1(_213_),
    .Y(_214_)
  );
  sky130_fd_sc_hd__xnor2_1 _469_ (
    .A(_050_),
    .B(_214_),
    .Y(_215_)
  );
  sky130_fd_sc_hd__o21bai_1 _470_ (
    .A1(_206_),
    .A2(_209_),
    .B1_N(_207_),
    .Y(_216_)
  );
  sky130_fd_sc_hd__xnor2_1 _471_ (
    .A(_049_),
    .B(_058_),
    .Y(_217_)
  );
  sky130_fd_sc_hd__xnor2_1 _472_ (
    .A(_216_),
    .B(_217_),
    .Y(_218_)
  );
  sky130_fd_sc_hd__nor2_1 _473_ (
    .A(_147_),
    .B(_218_),
    .Y(_219_)
  );
  sky130_fd_sc_hd__a21oi_1 _474_ (
    .A1(_149_),
    .A2(_215_),
    .B1(_219_),
    .Y(rd_data[10])
  );
  sky130_fd_sc_hd__inv_1 _475_ (
    .A(_217_),
    .Y(_220_)
  );
  sky130_fd_sc_hd__and2_1 _476_ (
    .A(_049_),
    .B(_058_),
    .X(_221_)
  );
  sky130_fd_sc_hd__a21o_1 _477_ (
    .A1(_216_),
    .A2(_220_),
    .B1(_221_),
    .X(_222_)
  );
  sky130_fd_sc_hd__xnor2_1 _478_ (
    .A(_038_),
    .B(_046_),
    .Y(_223_)
  );
  sky130_fd_sc_hd__xnor2_1 _479_ (
    .A(_222_),
    .B(_223_),
    .Y(_224_)
  );
  sky130_fd_sc_hd__a21oi_1 _480_ (
    .A1(_050_),
    .A2(_214_),
    .B1(_047_),
    .Y(_225_)
  );
  sky130_fd_sc_hd__xnor2_1 _481_ (
    .A(_038_),
    .B(_225_),
    .Y(_226_)
  );
  sky130_fd_sc_hd__nand2_1 _482_ (
    .A(_148_),
    .B(_226_),
    .Y(_227_)
  );
  sky130_fd_sc_hd__o21ai_0 _483_ (
    .A1(_149_),
    .A2(_224_),
    .B1(_227_),
    .Y(rd_data[11])
  );
  sky130_fd_sc_hd__maj3_1 _484_ (
    .A(_039_),
    .B(_046_),
    .C(_221_),
    .X(_228_)
  );
  sky130_fd_sc_hd__a31oi_1 _485_ (
    .A1(_216_),
    .A2(_220_),
    .A3(_223_),
    .B1(_228_),
    .Y(_229_)
  );
  sky130_fd_sc_hd__xnor2_1 _486_ (
    .A(_145_),
    .B(_142_),
    .Y(_230_)
  );
  sky130_fd_sc_hd__xor2_1 _487_ (
    .A(_035_),
    .B(_230_),
    .X(_231_)
  );
  sky130_fd_sc_hd__xnor2_1 _488_ (
    .A(_229_),
    .B(_231_),
    .Y(_232_)
  );
  sky130_fd_sc_hd__a21oi_1 _489_ (
    .A1(_035_),
    .A2(_047_),
    .B1(_037_),
    .Y(_233_)
  );
  sky130_fd_sc_hd__o21ai_0 _490_ (
    .A1(_051_),
    .A2(_213_),
    .B1(_233_),
    .Y(_234_)
  );
  sky130_fd_sc_hd__o21bai_1 _491_ (
    .A1(_135_),
    .A2(_198_),
    .B1_N(_234_),
    .Y(_235_)
  );
  sky130_fd_sc_hd__xnor2_1 _492_ (
    .A(_230_),
    .B(_235_),
    .Y(_236_)
  );
  sky130_fd_sc_hd__mux2i_1 _493_ (
    .A0(_232_),
    .A1(_236_),
    .S(_148_),
    .Y(rd_data[12])
  );
  sky130_fd_sc_hd__nor2_1 _494_ (
    .A(v0),
    .B(fix_valid),
    .Y(_237_)
  );
  sky130_fd_sc_hd__nand2b_1 _495_ (
    .A_N(\g[3].u_cg.en ),
    .B(rst_n),
    .Y(_238_)
  );
  sky130_fd_sc_hd__nor2_1 _496_ (
    .A(_237_),
    .B(_238_),
    .Y(_000_)
  );
  sky130_fd_sc_hd__nor2_1 _497_ (
    .A(v1),
    .B(\u_cg1.en ),
    .Y(_239_)
  );
  sky130_fd_sc_hd__nor2_1 _498_ (
    .A(_238_),
    .B(_239_),
    .Y(_001_)
  );
  sky130_fd_sc_hd__dfxtp_1 _499_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[0]),
    .Q(\word[3] [0])
  );
  sky130_fd_sc_hd__dfxtp_1 _500_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[1]),
    .Q(\word[3] [1])
  );
  sky130_fd_sc_hd__dfxtp_1 _501_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[2]),
    .Q(\word[3] [2])
  );
  sky130_fd_sc_hd__dfxtp_1 _502_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[3]),
    .Q(\word[3] [3])
  );
  sky130_fd_sc_hd__dfxtp_1 _503_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[4]),
    .Q(\word[3] [4])
  );
  sky130_fd_sc_hd__dfxtp_1 _504_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[5]),
    .Q(\word[3] [5])
  );
  sky130_fd_sc_hd__dfxtp_1 _505_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[6]),
    .Q(\word[3] [6])
  );
  sky130_fd_sc_hd__dfxtp_1 _506_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[7]),
    .Q(\word[3] [7])
  );
  sky130_fd_sc_hd__dfxtp_1 _507_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[8]),
    .Q(\word[3] [8])
  );
  sky130_fd_sc_hd__dfxtp_1 _508_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[9]),
    .Q(\word[3] [9])
  );
  sky130_fd_sc_hd__dfxtp_1 _509_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[10]),
    .Q(\word[3] [10])
  );
  sky130_fd_sc_hd__dfxtp_1 _510_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[11]),
    .Q(\word[3] [11])
  );
  sky130_fd_sc_hd__dfxtp_1 _511_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[12]),
    .Q(\word[3] [12])
  );
  sky130_fd_sc_hd__dfxtp_1 _512_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[0]),
    .Q(\word[2] [0])
  );
  sky130_fd_sc_hd__dfxtp_1 _513_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[1]),
    .Q(\word[2] [1])
  );
  sky130_fd_sc_hd__dfxtp_1 _514_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[2]),
    .Q(\word[2] [2])
  );
  sky130_fd_sc_hd__dfxtp_1 _515_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[3]),
    .Q(\word[2] [3])
  );
  sky130_fd_sc_hd__dfxtp_1 _516_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[4]),
    .Q(\word[2] [4])
  );
  sky130_fd_sc_hd__dfxtp_1 _517_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[5]),
    .Q(\word[2] [5])
  );
  sky130_fd_sc_hd__dfxtp_1 _518_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[6]),
    .Q(\word[2] [6])
  );
  sky130_fd_sc_hd__dfxtp_1 _519_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[7]),
    .Q(\word[2] [7])
  );
  sky130_fd_sc_hd__dfxtp_1 _520_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[8]),
    .Q(\word[2] [8])
  );
  sky130_fd_sc_hd__dfxtp_1 _521_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[9]),
    .Q(\word[2] [9])
  );
  sky130_fd_sc_hd__dfxtp_1 _522_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[10]),
    .Q(\word[2] [10])
  );
  sky130_fd_sc_hd__dfxtp_1 _523_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[11]),
    .Q(\word[2] [11])
  );
  sky130_fd_sc_hd__dfxtp_1 _524_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[12]),
    .Q(\word[2] [12])
  );
  sky130_fd_sc_hd__dfxtp_1 _525_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[0]),
    .Q(\word[1] [0])
  );
  sky130_fd_sc_hd__dfxtp_1 _526_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[1]),
    .Q(\word[1] [1])
  );
  sky130_fd_sc_hd__dfxtp_1 _527_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[2]),
    .Q(\word[1] [2])
  );
  sky130_fd_sc_hd__dfxtp_1 _528_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[3]),
    .Q(\word[1] [3])
  );
  sky130_fd_sc_hd__dfxtp_1 _529_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[4]),
    .Q(\word[1] [4])
  );
  sky130_fd_sc_hd__dfxtp_1 _530_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[5]),
    .Q(\word[1] [5])
  );
  sky130_fd_sc_hd__dfxtp_1 _531_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[6]),
    .Q(\word[1] [6])
  );
  sky130_fd_sc_hd__dfxtp_1 _532_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[7]),
    .Q(\word[1] [7])
  );
  sky130_fd_sc_hd__dfxtp_1 _533_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[8]),
    .Q(\word[1] [8])
  );
  sky130_fd_sc_hd__dfxtp_1 _534_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[9]),
    .Q(\word[1] [9])
  );
  sky130_fd_sc_hd__dfxtp_1 _535_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[10]),
    .Q(\word[1] [10])
  );
  sky130_fd_sc_hd__dfxtp_1 _536_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[11]),
    .Q(\word[1] [11])
  );
  sky130_fd_sc_hd__dfxtp_1 _537_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[12]),
    .Q(\word[1] [12])
  );
  sky130_fd_sc_hd__dfxtp_1 _538_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[0]),
    .Q(\word[0] [0])
  );
  sky130_fd_sc_hd__dfxtp_1 _539_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[1]),
    .Q(\word[0] [1])
  );
  sky130_fd_sc_hd__dfxtp_1 _540_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[2]),
    .Q(\word[0] [2])
  );
  sky130_fd_sc_hd__dfxtp_1 _541_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[3]),
    .Q(\word[0] [3])
  );
  sky130_fd_sc_hd__dfxtp_1 _542_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[4]),
    .Q(\word[0] [4])
  );
  sky130_fd_sc_hd__dfxtp_1 _543_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[5]),
    .Q(\word[0] [5])
  );
  sky130_fd_sc_hd__dfxtp_1 _544_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[6]),
    .Q(\word[0] [6])
  );
  sky130_fd_sc_hd__dfxtp_1 _545_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[7]),
    .Q(\word[0] [7])
  );
  sky130_fd_sc_hd__dfxtp_1 _546_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[8]),
    .Q(\word[0] [8])
  );
  sky130_fd_sc_hd__dfxtp_1 _547_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[9]),
    .Q(\word[0] [9])
  );
  sky130_fd_sc_hd__dfxtp_1 _548_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[10]),
    .Q(\word[0] [10])
  );
  sky130_fd_sc_hd__dfxtp_1 _549_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[11]),
    .Q(\word[0] [11])
  );
  sky130_fd_sc_hd__dfxtp_1 _550_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[12]),
    .Q(\word[0] [12])
  );
  sky130_fd_sc_hd__dfxtp_1 _551_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_index[0]),
    .Q(i1[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _552_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_index[1]),
    .Q(i1[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _553_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[0]),
    .Q(f1[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _554_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[1]),
    .Q(f1[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _555_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[2]),
    .Q(f1[2])
  );
  sky130_fd_sc_hd__dfxtp_1 _556_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[3]),
    .Q(f1[3])
  );
  sky130_fd_sc_hd__dfxtp_1 _557_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[4]),
    .Q(f1[4])
  );
  sky130_fd_sc_hd__dfxtp_1 _558_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[5]),
    .Q(f1[5])
  );
  sky130_fd_sc_hd__dfxtp_1 _559_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[6]),
    .Q(f1[6])
  );
  sky130_fd_sc_hd__dfxtp_1 _560_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[7]),
    .Q(f1[7])
  );
  sky130_fd_sc_hd__dfxtp_1 _561_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[8]),
    .Q(f1[8])
  );
  sky130_fd_sc_hd__dfxtp_1 _562_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[9]),
    .Q(f1[9])
  );
  sky130_fd_sc_hd__dfxtp_1 _563_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[10]),
    .Q(f1[10])
  );
  sky130_fd_sc_hd__dfxtp_1 _564_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[11]),
    .Q(f1[11])
  );
  sky130_fd_sc_hd__dfxtp_1 _565_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[12]),
    .Q(f1[12])
  );
  sky130_fd_sc_hd__dfxtp_1 _566_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_index[0]),
    .Q(i0[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _567_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_index[1]),
    .Q(i0[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _568_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[0]),
    .Q(f0[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _569_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[1]),
    .Q(f0[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _570_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[2]),
    .Q(f0[2])
  );
  sky130_fd_sc_hd__dfxtp_1 _571_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[3]),
    .Q(f0[3])
  );
  sky130_fd_sc_hd__dfxtp_1 _572_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[4]),
    .Q(f0[4])
  );
  sky130_fd_sc_hd__dfxtp_1 _573_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[5]),
    .Q(f0[5])
  );
  sky130_fd_sc_hd__dfxtp_1 _574_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[6]),
    .Q(f0[6])
  );
  sky130_fd_sc_hd__dfxtp_1 _575_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[7]),
    .Q(f0[7])
  );
  sky130_fd_sc_hd__dfxtp_1 _576_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[8]),
    .Q(f0[8])
  );
  sky130_fd_sc_hd__dfxtp_1 _577_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[9]),
    .Q(f0[9])
  );
  sky130_fd_sc_hd__dfxtp_1 _578_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[10]),
    .Q(f0[10])
  );
  sky130_fd_sc_hd__dfxtp_1 _579_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[11]),
    .Q(f0[11])
  );
  sky130_fd_sc_hd__dfxtp_1 _580_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[12]),
    .Q(f0[12])
  );
  sky130_fd_sc_hd__dfxtp_1 _581_ (
    .CLK(clk),
    .D(_000_),
    .Q(v0)
  );
  sky130_fd_sc_hd__dfxtp_1 _582_ (
    .CLK(clk),
    .D(_001_),
    .Q(v1)
  );
  sky130_fd_sc_hd__dlclkp_1 \g[0].u_cg.u_icg  (
    .CLK(\g[0].u_cg.clk ),
    .GATE(\g[0].u_cg.en ),
    .GCLK(\g[0].u_cg.gclk )
  );
  sky130_fd_sc_hd__dlclkp_1 \g[1].u_cg.u_icg  (
    .CLK(\g[0].u_cg.clk ),
    .GATE(\g[1].u_cg.en ),
    .GCLK(\g[1].u_cg.gclk )
  );
  sky130_fd_sc_hd__dlclkp_1 \g[2].u_cg.u_icg  (
    .CLK(\g[0].u_cg.clk ),
    .GATE(\g[2].u_cg.en ),
    .GCLK(\g[2].u_cg.gclk )
  );
  sky130_fd_sc_hd__dlclkp_1 \g[3].u_cg.u_icg  (
    .CLK(\g[0].u_cg.clk ),
    .GATE(\g[3].u_cg.en ),
    .GCLK(\g[3].u_cg.gclk )
  );
  sky130_fd_sc_hd__dlclkp_1 \u_cg0.u_icg  (
    .CLK(clk),
    .GATE(\u_cg0.en ),
    .GCLK(\u_cg0.gclk )
  );
  sky130_fd_sc_hd__dlclkp_1 \u_cg1.u_icg  (
    .CLK(clk),
    .GATE(\u_cg1.en ),
    .GCLK(\u_cg1.gclk )
  );
  sky130_fd_sc_hd__dlclkp_1 \u_cgw.u_icg  (
    .CLK(clk),
    .GATE(wr_valid),
    .GCLK(\g[0].u_cg.clk )
  );
  sky130_fd_sc_hd__buf_4 \wb[0].bb[0].u_buf  (
    .A(wr_data[0]),
    .X(wd[0])
  );
  sky130_fd_sc_hd__buf_4 \wb[0].bb[10].u_buf  (
    .A(wr_data[10]),
    .X(wd[10])
  );
  sky130_fd_sc_hd__buf_4 \wb[0].bb[11].u_buf  (
    .A(wr_data[11]),
    .X(wd[11])
  );
  sky130_fd_sc_hd__buf_4 \wb[0].bb[12].u_buf  (
    .A(wr_data[12]),
    .X(wd[12])
  );
  sky130_fd_sc_hd__buf_4 \wb[0].bb[1].u_buf  (
    .A(wr_data[1]),
    .X(wd[1])
  );
  sky130_fd_sc_hd__buf_4 \wb[0].bb[2].u_buf  (
    .A(wr_data[2]),
    .X(wd[2])
  );
  sky130_fd_sc_hd__buf_4 \wb[0].bb[3].u_buf  (
    .A(wr_data[3]),
    .X(wd[3])
  );
  sky130_fd_sc_hd__buf_4 \wb[0].bb[4].u_buf  (
    .A(wr_data[4]),
    .X(wd[4])
  );
  sky130_fd_sc_hd__buf_4 \wb[0].bb[5].u_buf  (
    .A(wr_data[5]),
    .X(wd[5])
  );
  sky130_fd_sc_hd__buf_4 \wb[0].bb[6].u_buf  (
    .A(wr_data[6]),
    .X(wd[6])
  );
  sky130_fd_sc_hd__buf_4 \wb[0].bb[7].u_buf  (
    .A(wr_data[7]),
    .X(wd[7])
  );
  sky130_fd_sc_hd__buf_4 \wb[0].bb[8].u_buf  (
    .A(wr_data[8]),
    .X(wd[8])
  );
  sky130_fd_sc_hd__buf_4 \wb[0].bb[9].u_buf  (
    .A(wr_data[9]),
    .X(wd[9])
  );
  assign clear = \g[3].u_cg.en ;
  assign \g[0].gclk  = \g[0].u_cg.gclk ;
  assign \g[0].hit  = \g[0].u_cg.en ;
  assign \g[1].gclk  = \g[1].u_cg.gclk ;
  assign \g[1].hit  = \g[1].u_cg.en ;
  assign \g[1].u_cg.clk  = \g[0].u_cg.clk ;
  assign \g[2].gclk  = \g[2].u_cg.gclk ;
  assign \g[2].hit  = \g[2].u_cg.en ;
  assign \g[2].u_cg.clk  = \g[0].u_cg.clk ;
  assign \g[3].gclk  = \g[3].u_cg.gclk ;
  assign \g[3].hit  = \g[3].u_cg.en ;
  assign \g[3].u_cg.clk  = \g[0].u_cg.clk ;
  assign gclk0 = \u_cg0.gclk ;
  assign gclk1 = \u_cg1.gclk ;
  assign gclk_w = \g[0].u_cg.clk ;
  assign take0 = \u_cg0.en ;
  assign take1 = \u_cg1.en ;
  assign \u_cg0.clk  = clk;
  assign \u_cg1.clk  = clk;
  assign \u_cgw.clk  = clk;
  assign \u_cgw.en  = wr_valid;
  assign \u_cgw.gclk  = \g[0].u_cg.clk ;
endmodule
