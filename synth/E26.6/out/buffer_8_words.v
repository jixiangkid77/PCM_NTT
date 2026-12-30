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
  wire _240_;
  wire _241_;
  wire _242_;
  wire _243_;
  wire _244_;
  wire _245_;
  wire _246_;
  wire _247_;
  wire _248_;
  wire _249_;
  wire _250_;
  wire _251_;
  wire _252_;
  wire _253_;
  wire _254_;
  wire _255_;
  wire _256_;
  wire _257_;
  wire _258_;
  wire _259_;
  wire _260_;
  wire _261_;
  wire _262_;
  wire _263_;
  wire _264_;
  wire _265_;
  wire _266_;
  wire _267_;
  wire _268_;
  wire _269_;
  wire _270_;
  wire _271_;
  wire _272_;
  wire _273_;
  wire _274_;
  wire _275_;
  wire _276_;
  wire _277_;
  wire clear;
  input clk;
  wire clk;
  wire [12:0] f0;
  wire [12:0] f1;
  input [2:0] fix_index;
  wire [2:0] fix_index;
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
  wire \g[4].gclk ;
  wire \g[4].hit ;
  wire \g[4].u_cg.clk ;
  wire \g[4].u_cg.en ;
  wire \g[4].u_cg.gclk ;
  wire \g[5].gclk ;
  wire \g[5].hit ;
  wire \g[5].u_cg.clk ;
  wire \g[5].u_cg.en ;
  wire \g[5].u_cg.gclk ;
  wire \g[6].gclk ;
  wire \g[6].hit ;
  wire \g[6].u_cg.clk ;
  wire \g[6].u_cg.en ;
  wire \g[6].u_cg.gclk ;
  wire \g[7].gclk ;
  wire \g[7].hit ;
  wire \g[7].u_cg.clk ;
  wire \g[7].u_cg.en ;
  wire \g[7].u_cg.gclk ;
  wire gclk0;
  wire gclk1;
  wire gclk_w;
  wire [2:0] i0;
  wire [2:0] i1;
  output [12:0] rd_data;
  wire [12:0] rd_data;
  input [2:0] rd_index;
  wire [2:0] rd_index;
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
  wire [12:0] \word[4] ;
  wire [12:0] \word[5] ;
  wire [12:0] \word[6] ;
  wire [12:0] \word[7] ;
  input [12:0] wr_data;
  wire [12:0] wr_data;
  input [2:0] wr_index;
  wire [2:0] wr_index;
  input wr_valid;
  wire wr_valid;
  sky130_fd_sc_hd__and2_0 _278_ (
    .A(v0),
    .B(fix_valid),
    .X(\u_cg1.en )
  );
  sky130_fd_sc_hd__nor2b_1 _279_ (
    .A(v0),
    .B_N(fix_valid),
    .Y(\u_cg0.en )
  );
  sky130_fd_sc_hd__nand2_1 _280_ (
    .A(wr_index[1]),
    .B(wr_index[0]),
    .Y(_002_)
  );
  sky130_fd_sc_hd__nand2_1 _281_ (
    .A(wr_valid),
    .B(wr_index[2]),
    .Y(_003_)
  );
  sky130_fd_sc_hd__nor2_1 _282_ (
    .A(_002_),
    .B(_003_),
    .Y(\g[7].u_cg.en )
  );
  sky130_fd_sc_hd__nand2b_1 _283_ (
    .A_N(wr_index[2]),
    .B(wr_valid),
    .Y(_004_)
  );
  sky130_fd_sc_hd__nor3_1 _284_ (
    .A(wr_index[1]),
    .B(wr_index[0]),
    .C(_004_),
    .Y(\g[0].u_cg.en )
  );
  sky130_fd_sc_hd__nand2b_1 _285_ (
    .A_N(wr_index[1]),
    .B(wr_index[0]),
    .Y(_005_)
  );
  sky130_fd_sc_hd__nor2_1 _286_ (
    .A(_004_),
    .B(_005_),
    .Y(\g[1].u_cg.en )
  );
  sky130_fd_sc_hd__nand2b_1 _287_ (
    .A_N(wr_index[0]),
    .B(wr_index[1]),
    .Y(_006_)
  );
  sky130_fd_sc_hd__nor2_1 _288_ (
    .A(_004_),
    .B(_006_),
    .Y(\g[2].u_cg.en )
  );
  sky130_fd_sc_hd__nor2_1 _289_ (
    .A(_002_),
    .B(_004_),
    .Y(\g[3].u_cg.en )
  );
  sky130_fd_sc_hd__nor3_1 _290_ (
    .A(wr_index[1]),
    .B(wr_index[0]),
    .C(_003_),
    .Y(\g[4].u_cg.en )
  );
  sky130_fd_sc_hd__nor2_1 _291_ (
    .A(_003_),
    .B(_005_),
    .Y(\g[5].u_cg.en )
  );
  sky130_fd_sc_hd__nor2_1 _292_ (
    .A(_003_),
    .B(_006_),
    .Y(\g[6].u_cg.en )
  );
  sky130_fd_sc_hd__buf_1 _293_ (
    .A(rd_index[2]),
    .X(_007_)
  );
  sky130_fd_sc_hd__nand2b_1 _294_ (
    .A_N(_007_),
    .B(i1[2]),
    .Y(_008_)
  );
  sky130_fd_sc_hd__nand2b_1 _295_ (
    .A_N(i1[2]),
    .B(rd_index[2]),
    .Y(_009_)
  );
  sky130_fd_sc_hd__and3_1 _296_ (
    .A(v1),
    .B(_008_),
    .C(_009_),
    .X(_010_)
  );
  sky130_fd_sc_hd__xor2_1 _297_ (
    .A(rd_index[0]),
    .B(i1[0]),
    .X(_011_)
  );
  sky130_fd_sc_hd__xor2_1 _298_ (
    .A(rd_index[1]),
    .B(i1[1]),
    .X(_012_)
  );
  sky130_fd_sc_hd__nor2_1 _299_ (
    .A(_011_),
    .B(_012_),
    .Y(_013_)
  );
  sky130_fd_sc_hd__nand2_1 _300_ (
    .A(_010_),
    .B(_013_),
    .Y(_014_)
  );
  sky130_fd_sc_hd__nand2b_1 _301_ (
    .A_N(_007_),
    .B(i0[2]),
    .Y(_015_)
  );
  sky130_fd_sc_hd__nand2b_1 _302_ (
    .A_N(i0[2]),
    .B(_007_),
    .Y(_016_)
  );
  sky130_fd_sc_hd__nand3_1 _303_ (
    .A(v0),
    .B(_015_),
    .C(_016_),
    .Y(_017_)
  );
  sky130_fd_sc_hd__xnor2_1 _304_ (
    .A(rd_index[0]),
    .B(i0[0]),
    .Y(_018_)
  );
  sky130_fd_sc_hd__xnor2_1 _305_ (
    .A(rd_index[1]),
    .B(i0[1]),
    .Y(_019_)
  );
  sky130_fd_sc_hd__nand2_1 _306_ (
    .A(_018_),
    .B(_019_),
    .Y(_020_)
  );
  sky130_fd_sc_hd__o21ai_0 _307_ (
    .A1(_017_),
    .A2(_020_),
    .B1(f1[0]),
    .Y(_021_)
  );
  sky130_fd_sc_hd__nor3_1 _308_ (
    .A(_007_),
    .B(rd_index[1]),
    .C(rd_index[0]),
    .Y(_022_)
  );
  sky130_fd_sc_hd__nand2_1 _309_ (
    .A(\word[0] [0]),
    .B(_022_),
    .Y(_023_)
  );
  sky130_fd_sc_hd__nor3b_1 _310_ (
    .A(_007_),
    .B(rd_index[0]),
    .C_N(rd_index[1]),
    .Y(_024_)
  );
  sky130_fd_sc_hd__and3b_1 _311_ (
    .A_N(rd_index[1]),
    .B(rd_index[0]),
    .C(_007_),
    .X(_025_)
  );
  sky130_fd_sc_hd__a22oi_1 _312_ (
    .A1(\word[2] [0]),
    .A2(_024_),
    .B1(_025_),
    .B2(\word[5] [0]),
    .Y(_026_)
  );
  sky130_fd_sc_hd__and3_1 _313_ (
    .A(_007_),
    .B(rd_index[1]),
    .C(rd_index[0]),
    .X(_027_)
  );
  sky130_fd_sc_hd__and3b_1 _314_ (
    .A_N(rd_index[2]),
    .B(rd_index[1]),
    .C(rd_index[0]),
    .X(_028_)
  );
  sky130_fd_sc_hd__and3b_1 _315_ (
    .A_N(rd_index[0]),
    .B(rd_index[1]),
    .C(_007_),
    .X(_029_)
  );
  sky130_fd_sc_hd__a222oi_1 _316_ (
    .A1(\word[7] [0]),
    .A2(_027_),
    .B1(_028_),
    .B2(\word[3] [0]),
    .C1(_029_),
    .C2(\word[6] [0]),
    .Y(_030_)
  );
  sky130_fd_sc_hd__nor3b_1 _317_ (
    .A(_007_),
    .B(rd_index[1]),
    .C_N(rd_index[0]),
    .Y(_031_)
  );
  sky130_fd_sc_hd__nor3b_1 _318_ (
    .A(rd_index[1]),
    .B(rd_index[0]),
    .C_N(_007_),
    .Y(_032_)
  );
  sky130_fd_sc_hd__a22oi_1 _319_ (
    .A1(\word[1] [0]),
    .A2(_031_),
    .B1(_032_),
    .B2(\word[4] [0]),
    .Y(_033_)
  );
  sky130_fd_sc_hd__nand4_1 _320_ (
    .A(_023_),
    .B(_026_),
    .C(_030_),
    .D(_033_),
    .Y(_034_)
  );
  sky130_fd_sc_hd__and3_1 _321_ (
    .A(v0),
    .B(_015_),
    .C(_016_),
    .X(_035_)
  );
  sky130_fd_sc_hd__and2_1 _322_ (
    .A(_018_),
    .B(_019_),
    .X(_036_)
  );
  sky130_fd_sc_hd__nand3_1 _323_ (
    .A(f0[0]),
    .B(_035_),
    .C(_036_),
    .Y(_037_)
  );
  sky130_fd_sc_hd__o211ai_1 _324_ (
    .A1(_014_),
    .A2(_021_),
    .B1(_034_),
    .C1(_037_),
    .Y(_038_)
  );
  sky130_fd_sc_hd__inv_1 _325_ (
    .A(_038_),
    .Y(_039_)
  );
  sky130_fd_sc_hd__nand2_1 _326_ (
    .A(_035_),
    .B(_036_),
    .Y(_040_)
  );
  sky130_fd_sc_hd__buf_1 _327_ (
    .A(_040_),
    .X(_041_)
  );
  sky130_fd_sc_hd__and2_1 _328_ (
    .A(_010_),
    .B(_013_),
    .X(_042_)
  );
  sky130_fd_sc_hd__buf_1 _329_ (
    .A(_042_),
    .X(_043_)
  );
  sky130_fd_sc_hd__nand3_1 _330_ (
    .A(f1[0]),
    .B(_041_),
    .C(_043_),
    .Y(_044_)
  );
  sky130_fd_sc_hd__a21oi_1 _331_ (
    .A1(_037_),
    .A2(_044_),
    .B1(_034_),
    .Y(_045_)
  );
  sky130_fd_sc_hd__nor2_1 _332_ (
    .A(_039_),
    .B(_045_),
    .Y(_046_)
  );
  sky130_fd_sc_hd__buf_1 _333_ (
    .A(_022_),
    .X(_047_)
  );
  sky130_fd_sc_hd__nand2_1 _334_ (
    .A(\word[0] [12]),
    .B(_047_),
    .Y(_048_)
  );
  sky130_fd_sc_hd__buf_1 _335_ (
    .A(_024_),
    .X(_049_)
  );
  sky130_fd_sc_hd__buf_1 _336_ (
    .A(_025_),
    .X(_050_)
  );
  sky130_fd_sc_hd__a22oi_1 _337_ (
    .A1(\word[2] [12]),
    .A2(_049_),
    .B1(_050_),
    .B2(\word[5] [12]),
    .Y(_051_)
  );
  sky130_fd_sc_hd__buf_1 _338_ (
    .A(_027_),
    .X(_052_)
  );
  sky130_fd_sc_hd__buf_1 _339_ (
    .A(_028_),
    .X(_053_)
  );
  sky130_fd_sc_hd__buf_1 _340_ (
    .A(_029_),
    .X(_054_)
  );
  sky130_fd_sc_hd__a222oi_1 _341_ (
    .A1(\word[7] [12]),
    .A2(_052_),
    .B1(_053_),
    .B2(\word[3] [12]),
    .C1(_054_),
    .C2(\word[6] [12]),
    .Y(_055_)
  );
  sky130_fd_sc_hd__buf_1 _342_ (
    .A(_031_),
    .X(_056_)
  );
  sky130_fd_sc_hd__buf_1 _343_ (
    .A(_032_),
    .X(_057_)
  );
  sky130_fd_sc_hd__a22oi_1 _344_ (
    .A1(\word[1] [12]),
    .A2(_056_),
    .B1(_057_),
    .B2(\word[4] [12]),
    .Y(_058_)
  );
  sky130_fd_sc_hd__nand4_1 _345_ (
    .A(_048_),
    .B(_051_),
    .C(_055_),
    .D(_058_),
    .Y(_059_)
  );
  sky130_fd_sc_hd__nor2_1 _346_ (
    .A(_017_),
    .B(_020_),
    .Y(_060_)
  );
  sky130_fd_sc_hd__buf_1 _347_ (
    .A(_060_),
    .X(_061_)
  );
  sky130_fd_sc_hd__and3_1 _348_ (
    .A(f1[12]),
    .B(_041_),
    .C(_043_),
    .X(_062_)
  );
  sky130_fd_sc_hd__a21oi_1 _349_ (
    .A1(f0[12]),
    .A2(_061_),
    .B1(_062_),
    .Y(_063_)
  );
  sky130_fd_sc_hd__and3_1 _350_ (
    .A(f1[11]),
    .B(_041_),
    .C(_043_),
    .X(_064_)
  );
  sky130_fd_sc_hd__a21oi_1 _351_ (
    .A1(f0[11]),
    .A2(_061_),
    .B1(_064_),
    .Y(_065_)
  );
  sky130_fd_sc_hd__a222oi_1 _352_ (
    .A1(\word[7] [11]),
    .A2(_052_),
    .B1(_056_),
    .B2(\word[1] [11]),
    .C1(_053_),
    .C2(\word[3] [11]),
    .Y(_066_)
  );
  sky130_fd_sc_hd__a22oi_1 _353_ (
    .A1(\word[2] [11]),
    .A2(_049_),
    .B1(_050_),
    .B2(\word[5] [11]),
    .Y(_067_)
  );
  sky130_fd_sc_hd__a22oi_1 _354_ (
    .A1(\word[4] [11]),
    .A2(_057_),
    .B1(_054_),
    .B2(\word[6] [11]),
    .Y(_068_)
  );
  sky130_fd_sc_hd__nand3_1 _355_ (
    .A(_066_),
    .B(_067_),
    .C(_068_),
    .Y(_069_)
  );
  sky130_fd_sc_hd__a21oi_1 _356_ (
    .A1(\word[0] [11]),
    .A2(_047_),
    .B1(_069_),
    .Y(_070_)
  );
  sky130_fd_sc_hd__nor2b_1 _357_ (
    .A(_065_),
    .B_N(_070_),
    .Y(_071_)
  );
  sky130_fd_sc_hd__nand2b_1 _358_ (
    .A_N(_070_),
    .B(_065_),
    .Y(_072_)
  );
  sky130_fd_sc_hd__nand2b_1 _359_ (
    .A_N(_071_),
    .B(_072_),
    .Y(_073_)
  );
  sky130_fd_sc_hd__inv_1 _360_ (
    .A(_073_),
    .Y(_074_)
  );
  sky130_fd_sc_hd__and3_1 _361_ (
    .A(f1[10]),
    .B(_041_),
    .C(_043_),
    .X(_075_)
  );
  sky130_fd_sc_hd__a21oi_1 _362_ (
    .A1(f0[10]),
    .A2(_061_),
    .B1(_075_),
    .Y(_076_)
  );
  sky130_fd_sc_hd__a222oi_1 _363_ (
    .A1(\word[7] [10]),
    .A2(_052_),
    .B1(_056_),
    .B2(\word[1] [10]),
    .C1(_053_),
    .C2(\word[3] [10]),
    .Y(_077_)
  );
  sky130_fd_sc_hd__a22oi_1 _364_ (
    .A1(\word[2] [10]),
    .A2(_049_),
    .B1(_050_),
    .B2(\word[5] [10]),
    .Y(_078_)
  );
  sky130_fd_sc_hd__a22oi_1 _365_ (
    .A1(\word[4] [10]),
    .A2(_057_),
    .B1(_054_),
    .B2(\word[6] [10]),
    .Y(_079_)
  );
  sky130_fd_sc_hd__nand3_1 _366_ (
    .A(_077_),
    .B(_078_),
    .C(_079_),
    .Y(_080_)
  );
  sky130_fd_sc_hd__a21oi_1 _367_ (
    .A1(\word[0] [10]),
    .A2(_047_),
    .B1(_080_),
    .Y(_081_)
  );
  sky130_fd_sc_hd__nor2b_1 _368_ (
    .A(_076_),
    .B_N(_081_),
    .Y(_082_)
  );
  sky130_fd_sc_hd__nor2b_1 _369_ (
    .A(_081_),
    .B_N(_076_),
    .Y(_083_)
  );
  sky130_fd_sc_hd__nor3_1 _370_ (
    .A(_073_),
    .B(_082_),
    .C(_083_),
    .Y(_084_)
  );
  sky130_fd_sc_hd__and3_1 _371_ (
    .A(f1[9]),
    .B(_041_),
    .C(_043_),
    .X(_085_)
  );
  sky130_fd_sc_hd__a21oi_1 _372_ (
    .A1(f0[9]),
    .A2(_061_),
    .B1(_085_),
    .Y(_086_)
  );
  sky130_fd_sc_hd__a222oi_1 _373_ (
    .A1(\word[7] [9]),
    .A2(_052_),
    .B1(_056_),
    .B2(\word[1] [9]),
    .C1(_053_),
    .C2(\word[3] [9]),
    .Y(_087_)
  );
  sky130_fd_sc_hd__a22oi_1 _374_ (
    .A1(\word[2] [9]),
    .A2(_049_),
    .B1(_050_),
    .B2(\word[5] [9]),
    .Y(_088_)
  );
  sky130_fd_sc_hd__a22oi_1 _375_ (
    .A1(\word[4] [9]),
    .A2(_057_),
    .B1(_054_),
    .B2(\word[6] [9]),
    .Y(_089_)
  );
  sky130_fd_sc_hd__nand3_1 _376_ (
    .A(_087_),
    .B(_088_),
    .C(_089_),
    .Y(_090_)
  );
  sky130_fd_sc_hd__a21oi_1 _377_ (
    .A1(\word[0] [9]),
    .A2(_047_),
    .B1(_090_),
    .Y(_091_)
  );
  sky130_fd_sc_hd__nor2b_1 _378_ (
    .A(_086_),
    .B_N(_091_),
    .Y(_092_)
  );
  sky130_fd_sc_hd__nand2b_1 _379_ (
    .A_N(_091_),
    .B(_086_),
    .Y(_093_)
  );
  sky130_fd_sc_hd__nand2b_1 _380_ (
    .A_N(_092_),
    .B(_093_),
    .Y(_094_)
  );
  sky130_fd_sc_hd__a222oi_1 _381_ (
    .A1(\word[7] [8]),
    .A2(_052_),
    .B1(_056_),
    .B2(\word[1] [8]),
    .C1(_053_),
    .C2(\word[3] [8]),
    .Y(_095_)
  );
  sky130_fd_sc_hd__a22oi_1 _382_ (
    .A1(\word[2] [8]),
    .A2(_049_),
    .B1(_050_),
    .B2(\word[5] [8]),
    .Y(_096_)
  );
  sky130_fd_sc_hd__a22oi_1 _383_ (
    .A1(\word[4] [8]),
    .A2(_057_),
    .B1(_054_),
    .B2(\word[6] [8]),
    .Y(_097_)
  );
  sky130_fd_sc_hd__nand3_1 _384_ (
    .A(_095_),
    .B(_096_),
    .C(_097_),
    .Y(_098_)
  );
  sky130_fd_sc_hd__a21oi_1 _385_ (
    .A1(\word[0] [8]),
    .A2(_047_),
    .B1(_098_),
    .Y(_099_)
  );
  sky130_fd_sc_hd__and3_1 _386_ (
    .A(f1[8]),
    .B(_041_),
    .C(_043_),
    .X(_100_)
  );
  sky130_fd_sc_hd__a21oi_1 _387_ (
    .A1(f0[8]),
    .A2(_061_),
    .B1(_100_),
    .Y(_101_)
  );
  sky130_fd_sc_hd__xnor2_1 _388_ (
    .A(_099_),
    .B(_101_),
    .Y(_102_)
  );
  sky130_fd_sc_hd__inv_1 _389_ (
    .A(_102_),
    .Y(_103_)
  );
  sky130_fd_sc_hd__and2_1 _390_ (
    .A(\word[0] [7]),
    .B(_047_),
    .X(_104_)
  );
  sky130_fd_sc_hd__a222oi_1 _391_ (
    .A1(\word[7] [7]),
    .A2(_052_),
    .B1(_056_),
    .B2(\word[1] [7]),
    .C1(_053_),
    .C2(\word[3] [7]),
    .Y(_105_)
  );
  sky130_fd_sc_hd__a22oi_1 _392_ (
    .A1(\word[2] [7]),
    .A2(_049_),
    .B1(_050_),
    .B2(\word[5] [7]),
    .Y(_106_)
  );
  sky130_fd_sc_hd__a22oi_1 _393_ (
    .A1(\word[4] [7]),
    .A2(_057_),
    .B1(_054_),
    .B2(\word[6] [7]),
    .Y(_107_)
  );
  sky130_fd_sc_hd__nand3_1 _394_ (
    .A(_105_),
    .B(_106_),
    .C(_107_),
    .Y(_108_)
  );
  sky130_fd_sc_hd__and3_1 _395_ (
    .A(f1[7]),
    .B(_041_),
    .C(_043_),
    .X(_109_)
  );
  sky130_fd_sc_hd__a21oi_1 _396_ (
    .A1(f0[7]),
    .A2(_061_),
    .B1(_109_),
    .Y(_110_)
  );
  sky130_fd_sc_hd__o21ai_0 _397_ (
    .A1(_104_),
    .A2(_108_),
    .B1(_110_),
    .Y(_111_)
  );
  sky130_fd_sc_hd__a222oi_1 _398_ (
    .A1(\word[7] [6]),
    .A2(_052_),
    .B1(_056_),
    .B2(\word[1] [6]),
    .C1(_053_),
    .C2(\word[3] [6]),
    .Y(_112_)
  );
  sky130_fd_sc_hd__a22oi_1 _399_ (
    .A1(\word[2] [6]),
    .A2(_049_),
    .B1(_050_),
    .B2(\word[5] [6]),
    .Y(_113_)
  );
  sky130_fd_sc_hd__a22oi_1 _400_ (
    .A1(\word[4] [6]),
    .A2(_057_),
    .B1(_054_),
    .B2(\word[6] [6]),
    .Y(_114_)
  );
  sky130_fd_sc_hd__nand3_1 _401_ (
    .A(_112_),
    .B(_113_),
    .C(_114_),
    .Y(_115_)
  );
  sky130_fd_sc_hd__a21oi_1 _402_ (
    .A1(\word[0] [6]),
    .A2(_047_),
    .B1(_115_),
    .Y(_116_)
  );
  sky130_fd_sc_hd__and3_1 _403_ (
    .A(f1[6]),
    .B(_041_),
    .C(_043_),
    .X(_117_)
  );
  sky130_fd_sc_hd__a21oi_1 _404_ (
    .A1(f0[6]),
    .A2(_061_),
    .B1(_117_),
    .Y(_118_)
  );
  sky130_fd_sc_hd__inv_1 _405_ (
    .A(_118_),
    .Y(_119_)
  );
  sky130_fd_sc_hd__a222oi_1 _406_ (
    .A1(\word[7] [3]),
    .A2(_052_),
    .B1(_056_),
    .B2(\word[1] [3]),
    .C1(_053_),
    .C2(\word[3] [3]),
    .Y(_120_)
  );
  sky130_fd_sc_hd__a22oi_1 _407_ (
    .A1(\word[2] [3]),
    .A2(_049_),
    .B1(_050_),
    .B2(\word[5] [3]),
    .Y(_121_)
  );
  sky130_fd_sc_hd__a22oi_1 _408_ (
    .A1(\word[4] [3]),
    .A2(_057_),
    .B1(_054_),
    .B2(\word[6] [3]),
    .Y(_122_)
  );
  sky130_fd_sc_hd__nand3_1 _409_ (
    .A(_120_),
    .B(_121_),
    .C(_122_),
    .Y(_123_)
  );
  sky130_fd_sc_hd__a21oi_1 _410_ (
    .A1(\word[0] [3]),
    .A2(_047_),
    .B1(_123_),
    .Y(_124_)
  );
  sky130_fd_sc_hd__and3_1 _411_ (
    .A(f1[3]),
    .B(_040_),
    .C(_042_),
    .X(_125_)
  );
  sky130_fd_sc_hd__a21oi_1 _412_ (
    .A1(f0[3]),
    .A2(_061_),
    .B1(_125_),
    .Y(_126_)
  );
  sky130_fd_sc_hd__xnor2_1 _413_ (
    .A(_124_),
    .B(_126_),
    .Y(_127_)
  );
  sky130_fd_sc_hd__a222oi_1 _414_ (
    .A1(\word[7] [2]),
    .A2(_027_),
    .B1(_028_),
    .B2(\word[3] [2]),
    .C1(_025_),
    .C2(\word[5] [2]),
    .Y(_128_)
  );
  sky130_fd_sc_hd__a22oi_1 _415_ (
    .A1(\word[4] [2]),
    .A2(_032_),
    .B1(_029_),
    .B2(\word[6] [2]),
    .Y(_129_)
  );
  sky130_fd_sc_hd__a22oi_1 _416_ (
    .A1(\word[1] [2]),
    .A2(_031_),
    .B1(_024_),
    .B2(\word[2] [2]),
    .Y(_130_)
  );
  sky130_fd_sc_hd__nand3_1 _417_ (
    .A(_128_),
    .B(_129_),
    .C(_130_),
    .Y(_131_)
  );
  sky130_fd_sc_hd__a21oi_1 _418_ (
    .A1(\word[0] [2]),
    .A2(_022_),
    .B1(_131_),
    .Y(_132_)
  );
  sky130_fd_sc_hd__and3_1 _419_ (
    .A(f0[2]),
    .B(_035_),
    .C(_036_),
    .X(_133_)
  );
  sky130_fd_sc_hd__a31oi_1 _420_ (
    .A1(f1[2]),
    .A2(_040_),
    .A3(_042_),
    .B1(_133_),
    .Y(_134_)
  );
  sky130_fd_sc_hd__xnor2_1 _421_ (
    .A(_132_),
    .B(_134_),
    .Y(_135_)
  );
  sky130_fd_sc_hd__and3_1 _422_ (
    .A(f1[1]),
    .B(_010_),
    .C(_013_),
    .X(_136_)
  );
  sky130_fd_sc_hd__inv_1 _423_ (
    .A(f0[1]),
    .Y(_137_)
  );
  sky130_fd_sc_hd__nand3_1 _424_ (
    .A(_137_),
    .B(_035_),
    .C(_036_),
    .Y(_138_)
  );
  sky130_fd_sc_hd__nand2_1 _425_ (
    .A(\word[0] [1]),
    .B(_022_),
    .Y(_139_)
  );
  sky130_fd_sc_hd__a22oi_1 _426_ (
    .A1(\word[2] [1]),
    .A2(_024_),
    .B1(_025_),
    .B2(\word[5] [1]),
    .Y(_140_)
  );
  sky130_fd_sc_hd__a222oi_1 _427_ (
    .A1(\word[7] [1]),
    .A2(_027_),
    .B1(_028_),
    .B2(\word[3] [1]),
    .C1(_029_),
    .C2(\word[6] [1]),
    .Y(_141_)
  );
  sky130_fd_sc_hd__a22oi_1 _428_ (
    .A1(\word[1] [1]),
    .A2(_031_),
    .B1(_032_),
    .B2(\word[4] [1]),
    .Y(_142_)
  );
  sky130_fd_sc_hd__and4_1 _429_ (
    .A(_139_),
    .B(_140_),
    .C(_141_),
    .D(_142_),
    .X(_143_)
  );
  sky130_fd_sc_hd__o211ai_1 _430_ (
    .A1(_060_),
    .A2(_136_),
    .B1(_138_),
    .C1(_143_),
    .Y(_144_)
  );
  sky130_fd_sc_hd__nor3_1 _431_ (
    .A(_137_),
    .B(_017_),
    .C(_020_),
    .Y(_145_)
  );
  sky130_fd_sc_hd__a311o_1 _432_ (
    .A1(f1[1]),
    .A2(_040_),
    .A3(_042_),
    .B1(_143_),
    .C1(_145_),
    .X(_146_)
  );
  sky130_fd_sc_hd__nand2_1 _433_ (
    .A(_144_),
    .B(_146_),
    .Y(_147_)
  );
  sky130_fd_sc_hd__o21ai_0 _434_ (
    .A1(_039_),
    .A2(_147_),
    .B1(_144_),
    .Y(_148_)
  );
  sky130_fd_sc_hd__and3_1 _435_ (
    .A(_127_),
    .B(_135_),
    .C(_148_),
    .X(_149_)
  );
  sky130_fd_sc_hd__inv_1 _436_ (
    .A(_124_),
    .Y(_150_)
  );
  sky130_fd_sc_hd__and3_1 _437_ (
    .A(f1[2]),
    .B(_040_),
    .C(_042_),
    .X(_151_)
  );
  sky130_fd_sc_hd__o211ai_1 _438_ (
    .A1(_133_),
    .A2(_151_),
    .B1(_127_),
    .C1(_132_),
    .Y(_152_)
  );
  sky130_fd_sc_hd__o21ai_0 _439_ (
    .A1(_150_),
    .A2(_126_),
    .B1(_152_),
    .Y(_153_)
  );
  sky130_fd_sc_hd__a222oi_1 _440_ (
    .A1(\word[7] [5]),
    .A2(_052_),
    .B1(_056_),
    .B2(\word[1] [5]),
    .C1(_053_),
    .C2(\word[3] [5]),
    .Y(_154_)
  );
  sky130_fd_sc_hd__a22oi_1 _441_ (
    .A1(\word[2] [5]),
    .A2(_049_),
    .B1(_050_),
    .B2(\word[5] [5]),
    .Y(_155_)
  );
  sky130_fd_sc_hd__a22oi_1 _442_ (
    .A1(\word[4] [5]),
    .A2(_057_),
    .B1(_054_),
    .B2(\word[6] [5]),
    .Y(_156_)
  );
  sky130_fd_sc_hd__nand3_1 _443_ (
    .A(_154_),
    .B(_155_),
    .C(_156_),
    .Y(_157_)
  );
  sky130_fd_sc_hd__a21oi_1 _444_ (
    .A1(\word[0] [5]),
    .A2(_047_),
    .B1(_157_),
    .Y(_158_)
  );
  sky130_fd_sc_hd__and3_1 _445_ (
    .A(f1[5]),
    .B(_041_),
    .C(_043_),
    .X(_159_)
  );
  sky130_fd_sc_hd__a21oi_1 _446_ (
    .A1(f0[5]),
    .A2(_061_),
    .B1(_159_),
    .Y(_160_)
  );
  sky130_fd_sc_hd__xnor2_1 _447_ (
    .A(_158_),
    .B(_160_),
    .Y(_161_)
  );
  sky130_fd_sc_hd__a222oi_1 _448_ (
    .A1(\word[7] [4]),
    .A2(_052_),
    .B1(_056_),
    .B2(\word[1] [4]),
    .C1(_053_),
    .C2(\word[3] [4]),
    .Y(_162_)
  );
  sky130_fd_sc_hd__a22oi_1 _449_ (
    .A1(\word[2] [4]),
    .A2(_049_),
    .B1(_050_),
    .B2(\word[5] [4]),
    .Y(_163_)
  );
  sky130_fd_sc_hd__a22oi_1 _450_ (
    .A1(\word[4] [4]),
    .A2(_057_),
    .B1(_054_),
    .B2(\word[6] [4]),
    .Y(_164_)
  );
  sky130_fd_sc_hd__nand3_1 _451_ (
    .A(_162_),
    .B(_163_),
    .C(_164_),
    .Y(_165_)
  );
  sky130_fd_sc_hd__a21oi_1 _452_ (
    .A1(\word[0] [4]),
    .A2(_047_),
    .B1(_165_),
    .Y(_166_)
  );
  sky130_fd_sc_hd__and3_1 _453_ (
    .A(f1[4]),
    .B(_041_),
    .C(_043_),
    .X(_167_)
  );
  sky130_fd_sc_hd__a21oi_1 _454_ (
    .A1(f0[4]),
    .A2(_061_),
    .B1(_167_),
    .Y(_168_)
  );
  sky130_fd_sc_hd__xnor2_1 _455_ (
    .A(_166_),
    .B(_168_),
    .Y(_169_)
  );
  sky130_fd_sc_hd__and2_1 _456_ (
    .A(_161_),
    .B(_169_),
    .X(_170_)
  );
  sky130_fd_sc_hd__o21ai_0 _457_ (
    .A1(_149_),
    .A2(_153_),
    .B1(_170_),
    .Y(_171_)
  );
  sky130_fd_sc_hd__inv_1 _458_ (
    .A(_168_),
    .Y(_172_)
  );
  sky130_fd_sc_hd__inv_1 _459_ (
    .A(_160_),
    .Y(_173_)
  );
  sky130_fd_sc_hd__a32oi_1 _460_ (
    .A1(_161_),
    .A2(_166_),
    .A3(_172_),
    .B1(_173_),
    .B2(_158_),
    .Y(_174_)
  );
  sky130_fd_sc_hd__nor2_1 _461_ (
    .A(_116_),
    .B(_119_),
    .Y(_175_)
  );
  sky130_fd_sc_hd__a21oi_1 _462_ (
    .A1(_171_),
    .A2(_174_),
    .B1(_175_),
    .Y(_176_)
  );
  sky130_fd_sc_hd__a21o_1 _463_ (
    .A1(_116_),
    .A2(_119_),
    .B1(_176_),
    .X(_177_)
  );
  sky130_fd_sc_hd__nor3_1 _464_ (
    .A(_104_),
    .B(_108_),
    .C(_110_),
    .Y(_178_)
  );
  sky130_fd_sc_hd__a21oi_1 _465_ (
    .A1(_111_),
    .A2(_177_),
    .B1(_178_),
    .Y(_179_)
  );
  sky130_fd_sc_hd__inv_1 _466_ (
    .A(_101_),
    .Y(_180_)
  );
  sky130_fd_sc_hd__a31oi_1 _467_ (
    .A1(_093_),
    .A2(_099_),
    .A3(_180_),
    .B1(_092_),
    .Y(_181_)
  );
  sky130_fd_sc_hd__o31ai_1 _468_ (
    .A1(_094_),
    .A2(_103_),
    .A3(_179_),
    .B1(_181_),
    .Y(_182_)
  );
  sky130_fd_sc_hd__a221oi_1 _469_ (
    .A1(_074_),
    .A2(_082_),
    .B1(_084_),
    .B2(_182_),
    .C1(_071_),
    .Y(_183_)
  );
  sky130_fd_sc_hd__nor2b_1 _470_ (
    .A(_178_),
    .B_N(_111_),
    .Y(_184_)
  );
  sky130_fd_sc_hd__xnor2_1 _471_ (
    .A(_116_),
    .B(_118_),
    .Y(_185_)
  );
  sky130_fd_sc_hd__nand3_1 _472_ (
    .A(_170_),
    .B(_184_),
    .C(_185_),
    .Y(_186_)
  );
  sky130_fd_sc_hd__nor2_1 _473_ (
    .A(_094_),
    .B(_103_),
    .Y(_187_)
  );
  sky130_fd_sc_hd__and2_1 _474_ (
    .A(_127_),
    .B(_135_),
    .X(_188_)
  );
  sky130_fd_sc_hd__nand4_1 _475_ (
    .A(_046_),
    .B(_084_),
    .C(_187_),
    .D(_188_),
    .Y(_189_)
  );
  sky130_fd_sc_hd__nand2_1 _476_ (
    .A(_059_),
    .B(_063_),
    .Y(_190_)
  );
  sky130_fd_sc_hd__o31ai_1 _477_ (
    .A1(_147_),
    .A2(_186_),
    .A3(_189_),
    .B1(_190_),
    .Y(_191_)
  );
  sky130_fd_sc_hd__o22ai_1 _478_ (
    .A1(_059_),
    .A2(_063_),
    .B1(_183_),
    .B2(_191_),
    .Y(_192_)
  );
  sky130_fd_sc_hd__buf_1 _479_ (
    .A(_192_),
    .X(_193_)
  );
  sky130_fd_sc_hd__xnor2_1 _480_ (
    .A(_046_),
    .B(_193_),
    .Y(rd_data[0])
  );
  sky130_fd_sc_hd__xnor2_1 _481_ (
    .A(_045_),
    .B(_147_),
    .Y(_194_)
  );
  sky130_fd_sc_hd__xnor2_1 _482_ (
    .A(_039_),
    .B(_147_),
    .Y(_195_)
  );
  sky130_fd_sc_hd__mux2i_1 _483_ (
    .A0(_194_),
    .A1(_195_),
    .S(_193_),
    .Y(rd_data[1])
  );
  sky130_fd_sc_hd__o21ai_0 _484_ (
    .A1(_045_),
    .A2(_147_),
    .B1(_146_),
    .Y(_196_)
  );
  sky130_fd_sc_hd__xnor2_1 _485_ (
    .A(_135_),
    .B(_196_),
    .Y(_197_)
  );
  sky130_fd_sc_hd__a21oi_1 _486_ (
    .A1(_144_),
    .A2(_146_),
    .B1(_038_),
    .Y(_198_)
  );
  sky130_fd_sc_hd__xor2_1 _487_ (
    .A(_135_),
    .B(_144_),
    .X(_199_)
  );
  sky130_fd_sc_hd__xnor2_1 _488_ (
    .A(_198_),
    .B(_199_),
    .Y(_200_)
  );
  sky130_fd_sc_hd__mux2i_1 _489_ (
    .A0(_197_),
    .A1(_200_),
    .S(_193_),
    .Y(rd_data[2])
  );
  sky130_fd_sc_hd__nor3_1 _490_ (
    .A(_132_),
    .B(_133_),
    .C(_151_),
    .Y(_201_)
  );
  sky130_fd_sc_hd__a21oi_1 _491_ (
    .A1(_135_),
    .A2(_196_),
    .B1(_201_),
    .Y(_202_)
  );
  sky130_fd_sc_hd__xor2_1 _492_ (
    .A(_127_),
    .B(_202_),
    .X(_203_)
  );
  sky130_fd_sc_hd__maj3_1 _493_ (
    .A(_135_),
    .B(_144_),
    .C(_198_),
    .X(_204_)
  );
  sky130_fd_sc_hd__xor2_1 _494_ (
    .A(_127_),
    .B(_201_),
    .X(_205_)
  );
  sky130_fd_sc_hd__xnor2_1 _495_ (
    .A(_204_),
    .B(_205_),
    .Y(_206_)
  );
  sky130_fd_sc_hd__mux2i_1 _496_ (
    .A0(_203_),
    .A1(_206_),
    .S(_193_),
    .Y(rd_data[3])
  );
  sky130_fd_sc_hd__nor2_1 _497_ (
    .A(_150_),
    .B(_126_),
    .Y(_207_)
  );
  sky130_fd_sc_hd__and2_1 _498_ (
    .A(_150_),
    .B(_126_),
    .X(_208_)
  );
  sky130_fd_sc_hd__o21bai_1 _499_ (
    .A1(_207_),
    .A2(_202_),
    .B1_N(_208_),
    .Y(_209_)
  );
  sky130_fd_sc_hd__xnor2_1 _500_ (
    .A(_169_),
    .B(_209_),
    .Y(_210_)
  );
  sky130_fd_sc_hd__maj3_1 _501_ (
    .A(_127_),
    .B(_201_),
    .C(_204_),
    .X(_211_)
  );
  sky130_fd_sc_hd__xor2_1 _502_ (
    .A(_169_),
    .B(_208_),
    .X(_212_)
  );
  sky130_fd_sc_hd__xnor2_1 _503_ (
    .A(_211_),
    .B(_212_),
    .Y(_213_)
  );
  sky130_fd_sc_hd__mux2i_1 _504_ (
    .A0(_210_),
    .A1(_213_),
    .S(_193_),
    .Y(rd_data[4])
  );
  sky130_fd_sc_hd__nor2_1 _505_ (
    .A(_166_),
    .B(_172_),
    .Y(_214_)
  );
  sky130_fd_sc_hd__a21oi_1 _506_ (
    .A1(_169_),
    .A2(_209_),
    .B1(_214_),
    .Y(_215_)
  );
  sky130_fd_sc_hd__xor2_1 _507_ (
    .A(_161_),
    .B(_215_),
    .X(_216_)
  );
  sky130_fd_sc_hd__maj3_1 _508_ (
    .A(_169_),
    .B(_208_),
    .C(_211_),
    .X(_217_)
  );
  sky130_fd_sc_hd__xor2_1 _509_ (
    .A(_161_),
    .B(_214_),
    .X(_218_)
  );
  sky130_fd_sc_hd__xnor2_1 _510_ (
    .A(_217_),
    .B(_218_),
    .Y(_219_)
  );
  sky130_fd_sc_hd__mux2i_1 _511_ (
    .A0(_216_),
    .A1(_219_),
    .S(_193_),
    .Y(rd_data[5])
  );
  sky130_fd_sc_hd__nand2b_1 _512_ (
    .A_N(_158_),
    .B(_160_),
    .Y(_220_)
  );
  sky130_fd_sc_hd__nand2_1 _513_ (
    .A(_161_),
    .B(_214_),
    .Y(_221_)
  );
  sky130_fd_sc_hd__nand2_1 _514_ (
    .A(_220_),
    .B(_221_),
    .Y(_222_)
  );
  sky130_fd_sc_hd__a21oi_1 _515_ (
    .A1(_170_),
    .A2(_209_),
    .B1(_222_),
    .Y(_223_)
  );
  sky130_fd_sc_hd__xor2_1 _516_ (
    .A(_185_),
    .B(_223_),
    .X(_224_)
  );
  sky130_fd_sc_hd__maj3_1 _517_ (
    .A(_161_),
    .B(_214_),
    .C(_217_),
    .X(_225_)
  );
  sky130_fd_sc_hd__xnor2_1 _518_ (
    .A(_220_),
    .B(_185_),
    .Y(_226_)
  );
  sky130_fd_sc_hd__xnor2_1 _519_ (
    .A(_225_),
    .B(_226_),
    .Y(_227_)
  );
  sky130_fd_sc_hd__mux2i_1 _520_ (
    .A0(_224_),
    .A1(_227_),
    .S(_193_),
    .Y(rd_data[6])
  );
  sky130_fd_sc_hd__maj3_1 _521_ (
    .A(_116_),
    .B(_119_),
    .C(_223_),
    .X(_228_)
  );
  sky130_fd_sc_hd__xor2_1 _522_ (
    .A(_184_),
    .B(_228_),
    .X(_229_)
  );
  sky130_fd_sc_hd__inv_1 _523_ (
    .A(_220_),
    .Y(_230_)
  );
  sky130_fd_sc_hd__maj3_1 _524_ (
    .A(_230_),
    .B(_185_),
    .C(_225_),
    .X(_231_)
  );
  sky130_fd_sc_hd__or2_2 _525_ (
    .A(_175_),
    .B(_184_),
    .X(_232_)
  );
  sky130_fd_sc_hd__nand2_1 _526_ (
    .A(_175_),
    .B(_184_),
    .Y(_233_)
  );
  sky130_fd_sc_hd__and2_1 _527_ (
    .A(_232_),
    .B(_233_),
    .X(_234_)
  );
  sky130_fd_sc_hd__xnor2_1 _528_ (
    .A(_231_),
    .B(_234_),
    .Y(_235_)
  );
  sky130_fd_sc_hd__mux2i_1 _529_ (
    .A0(_229_),
    .A1(_235_),
    .S(_193_),
    .Y(rd_data[7])
  );
  sky130_fd_sc_hd__nand2b_1 _530_ (
    .A_N(_186_),
    .B(_209_),
    .Y(_236_)
  );
  sky130_fd_sc_hd__nand3_1 _531_ (
    .A(_184_),
    .B(_185_),
    .C(_222_),
    .Y(_237_)
  );
  sky130_fd_sc_hd__nand4_1 _532_ (
    .A(_111_),
    .B(_233_),
    .C(_236_),
    .D(_237_),
    .Y(_238_)
  );
  sky130_fd_sc_hd__xnor2_1 _533_ (
    .A(_102_),
    .B(_238_),
    .Y(_239_)
  );
  sky130_fd_sc_hd__a21boi_0 _534_ (
    .A1(_231_),
    .A2(_232_),
    .B1_N(_233_),
    .Y(_240_)
  );
  sky130_fd_sc_hd__xor2_1 _535_ (
    .A(_102_),
    .B(_111_),
    .X(_241_)
  );
  sky130_fd_sc_hd__xnor2_1 _536_ (
    .A(_240_),
    .B(_241_),
    .Y(_242_)
  );
  sky130_fd_sc_hd__mux2i_1 _537_ (
    .A0(_239_),
    .A1(_242_),
    .S(_193_),
    .Y(rd_data[8])
  );
  sky130_fd_sc_hd__nor2b_1 _538_ (
    .A(_092_),
    .B_N(_093_),
    .Y(_243_)
  );
  sky130_fd_sc_hd__nand2b_1 _539_ (
    .A_N(_099_),
    .B(_101_),
    .Y(_244_)
  );
  sky130_fd_sc_hd__nand2_1 _540_ (
    .A(_102_),
    .B(_238_),
    .Y(_245_)
  );
  sky130_fd_sc_hd__nand2_1 _541_ (
    .A(_244_),
    .B(_245_),
    .Y(_246_)
  );
  sky130_fd_sc_hd__xnor2_1 _542_ (
    .A(_243_),
    .B(_246_),
    .Y(_247_)
  );
  sky130_fd_sc_hd__maj3_1 _543_ (
    .A(_103_),
    .B(_111_),
    .C(_240_),
    .X(_248_)
  );
  sky130_fd_sc_hd__xnor2_1 _544_ (
    .A(_243_),
    .B(_244_),
    .Y(_249_)
  );
  sky130_fd_sc_hd__xnor2_1 _545_ (
    .A(_248_),
    .B(_249_),
    .Y(_250_)
  );
  sky130_fd_sc_hd__mux2i_1 _546_ (
    .A0(_247_),
    .A1(_250_),
    .S(_193_),
    .Y(rd_data[9])
  );
  sky130_fd_sc_hd__nor2_1 _547_ (
    .A(_082_),
    .B(_083_),
    .Y(_251_)
  );
  sky130_fd_sc_hd__o21ai_0 _548_ (
    .A1(_092_),
    .A2(_244_),
    .B1(_093_),
    .Y(_252_)
  );
  sky130_fd_sc_hd__a21oi_1 _549_ (
    .A1(_187_),
    .A2(_238_),
    .B1(_252_),
    .Y(_253_)
  );
  sky130_fd_sc_hd__xor2_1 _550_ (
    .A(_251_),
    .B(_253_),
    .X(_254_)
  );
  sky130_fd_sc_hd__maj3_1 _551_ (
    .A(_243_),
    .B(_244_),
    .C(_248_),
    .X(_255_)
  );
  sky130_fd_sc_hd__nand2_1 _552_ (
    .A(_251_),
    .B(_092_),
    .Y(_256_)
  );
  sky130_fd_sc_hd__or2_2 _553_ (
    .A(_251_),
    .B(_092_),
    .X(_257_)
  );
  sky130_fd_sc_hd__nand2_1 _554_ (
    .A(_256_),
    .B(_257_),
    .Y(_258_)
  );
  sky130_fd_sc_hd__xnor2_1 _555_ (
    .A(_255_),
    .B(_258_),
    .Y(_259_)
  );
  sky130_fd_sc_hd__mux2i_1 _556_ (
    .A0(_254_),
    .A1(_259_),
    .S(_192_),
    .Y(rd_data[10])
  );
  sky130_fd_sc_hd__o21bai_1 _557_ (
    .A1(_082_),
    .A2(_253_),
    .B1_N(_083_),
    .Y(_260_)
  );
  sky130_fd_sc_hd__xnor2_1 _558_ (
    .A(_074_),
    .B(_260_),
    .Y(_261_)
  );
  sky130_fd_sc_hd__o21ai_0 _559_ (
    .A1(_255_),
    .A2(_258_),
    .B1(_257_),
    .Y(_262_)
  );
  sky130_fd_sc_hd__xor2_1 _560_ (
    .A(_073_),
    .B(_082_),
    .X(_263_)
  );
  sky130_fd_sc_hd__xor2_1 _561_ (
    .A(_262_),
    .B(_263_),
    .X(_264_)
  );
  sky130_fd_sc_hd__mux2i_1 _562_ (
    .A0(_261_),
    .A1(_264_),
    .S(_192_),
    .Y(rd_data[11])
  );
  sky130_fd_sc_hd__xor2_1 _563_ (
    .A(_059_),
    .B(_063_),
    .X(_265_)
  );
  sky130_fd_sc_hd__nand2_1 _564_ (
    .A(_084_),
    .B(_252_),
    .Y(_266_)
  );
  sky130_fd_sc_hd__nand2_1 _565_ (
    .A(_074_),
    .B(_083_),
    .Y(_267_)
  );
  sky130_fd_sc_hd__nand3_1 _566_ (
    .A(_072_),
    .B(_266_),
    .C(_267_),
    .Y(_268_)
  );
  sky130_fd_sc_hd__a31oi_1 _567_ (
    .A1(_084_),
    .A2(_187_),
    .A3(_238_),
    .B1(_268_),
    .Y(_269_)
  );
  sky130_fd_sc_hd__xor2_1 _568_ (
    .A(_265_),
    .B(_269_),
    .X(_270_)
  );
  sky130_fd_sc_hd__maj3_1 _569_ (
    .A(_074_),
    .B(_082_),
    .C(_257_),
    .X(_271_)
  );
  sky130_fd_sc_hd__o31ai_1 _570_ (
    .A1(_255_),
    .A2(_258_),
    .A3(_263_),
    .B1(_271_),
    .Y(_272_)
  );
  sky130_fd_sc_hd__xor2_1 _571_ (
    .A(_071_),
    .B(_265_),
    .X(_273_)
  );
  sky130_fd_sc_hd__xnor2_1 _572_ (
    .A(_272_),
    .B(_273_),
    .Y(_274_)
  );
  sky130_fd_sc_hd__mux2i_1 _573_ (
    .A0(_270_),
    .A1(_274_),
    .S(_192_),
    .Y(rd_data[12])
  );
  sky130_fd_sc_hd__nor2_1 _574_ (
    .A(v0),
    .B(fix_valid),
    .Y(_275_)
  );
  sky130_fd_sc_hd__o21ai_0 _575_ (
    .A1(_002_),
    .A2(_003_),
    .B1(rst_n),
    .Y(_276_)
  );
  sky130_fd_sc_hd__nor2_1 _576_ (
    .A(_275_),
    .B(_276_),
    .Y(_000_)
  );
  sky130_fd_sc_hd__nor2_1 _577_ (
    .A(v1),
    .B(\u_cg1.en ),
    .Y(_277_)
  );
  sky130_fd_sc_hd__nor2_1 _578_ (
    .A(_276_),
    .B(_277_),
    .Y(_001_)
  );
  sky130_fd_sc_hd__dfxtp_1 _579_ (
    .CLK(\g[7].u_cg.gclk ),
    .D(wd[0]),
    .Q(\word[7] [0])
  );
  sky130_fd_sc_hd__dfxtp_1 _580_ (
    .CLK(\g[7].u_cg.gclk ),
    .D(wd[1]),
    .Q(\word[7] [1])
  );
  sky130_fd_sc_hd__dfxtp_1 _581_ (
    .CLK(\g[7].u_cg.gclk ),
    .D(wd[2]),
    .Q(\word[7] [2])
  );
  sky130_fd_sc_hd__dfxtp_1 _582_ (
    .CLK(\g[7].u_cg.gclk ),
    .D(wd[3]),
    .Q(\word[7] [3])
  );
  sky130_fd_sc_hd__dfxtp_1 _583_ (
    .CLK(\g[7].u_cg.gclk ),
    .D(wd[4]),
    .Q(\word[7] [4])
  );
  sky130_fd_sc_hd__dfxtp_1 _584_ (
    .CLK(\g[7].u_cg.gclk ),
    .D(wd[5]),
    .Q(\word[7] [5])
  );
  sky130_fd_sc_hd__dfxtp_1 _585_ (
    .CLK(\g[7].u_cg.gclk ),
    .D(wd[6]),
    .Q(\word[7] [6])
  );
  sky130_fd_sc_hd__dfxtp_1 _586_ (
    .CLK(\g[7].u_cg.gclk ),
    .D(wd[7]),
    .Q(\word[7] [7])
  );
  sky130_fd_sc_hd__dfxtp_1 _587_ (
    .CLK(\g[7].u_cg.gclk ),
    .D(wd[8]),
    .Q(\word[7] [8])
  );
  sky130_fd_sc_hd__dfxtp_1 _588_ (
    .CLK(\g[7].u_cg.gclk ),
    .D(wd[9]),
    .Q(\word[7] [9])
  );
  sky130_fd_sc_hd__dfxtp_1 _589_ (
    .CLK(\g[7].u_cg.gclk ),
    .D(wd[10]),
    .Q(\word[7] [10])
  );
  sky130_fd_sc_hd__dfxtp_1 _590_ (
    .CLK(\g[7].u_cg.gclk ),
    .D(wd[11]),
    .Q(\word[7] [11])
  );
  sky130_fd_sc_hd__dfxtp_1 _591_ (
    .CLK(\g[7].u_cg.gclk ),
    .D(wd[12]),
    .Q(\word[7] [12])
  );
  sky130_fd_sc_hd__dfxtp_1 _592_ (
    .CLK(\g[6].u_cg.gclk ),
    .D(wd[0]),
    .Q(\word[6] [0])
  );
  sky130_fd_sc_hd__dfxtp_1 _593_ (
    .CLK(\g[6].u_cg.gclk ),
    .D(wd[1]),
    .Q(\word[6] [1])
  );
  sky130_fd_sc_hd__dfxtp_1 _594_ (
    .CLK(\g[6].u_cg.gclk ),
    .D(wd[2]),
    .Q(\word[6] [2])
  );
  sky130_fd_sc_hd__dfxtp_1 _595_ (
    .CLK(\g[6].u_cg.gclk ),
    .D(wd[3]),
    .Q(\word[6] [3])
  );
  sky130_fd_sc_hd__dfxtp_1 _596_ (
    .CLK(\g[6].u_cg.gclk ),
    .D(wd[4]),
    .Q(\word[6] [4])
  );
  sky130_fd_sc_hd__dfxtp_1 _597_ (
    .CLK(\g[6].u_cg.gclk ),
    .D(wd[5]),
    .Q(\word[6] [5])
  );
  sky130_fd_sc_hd__dfxtp_1 _598_ (
    .CLK(\g[6].u_cg.gclk ),
    .D(wd[6]),
    .Q(\word[6] [6])
  );
  sky130_fd_sc_hd__dfxtp_1 _599_ (
    .CLK(\g[6].u_cg.gclk ),
    .D(wd[7]),
    .Q(\word[6] [7])
  );
  sky130_fd_sc_hd__dfxtp_1 _600_ (
    .CLK(\g[6].u_cg.gclk ),
    .D(wd[8]),
    .Q(\word[6] [8])
  );
  sky130_fd_sc_hd__dfxtp_1 _601_ (
    .CLK(\g[6].u_cg.gclk ),
    .D(wd[9]),
    .Q(\word[6] [9])
  );
  sky130_fd_sc_hd__dfxtp_1 _602_ (
    .CLK(\g[6].u_cg.gclk ),
    .D(wd[10]),
    .Q(\word[6] [10])
  );
  sky130_fd_sc_hd__dfxtp_1 _603_ (
    .CLK(\g[6].u_cg.gclk ),
    .D(wd[11]),
    .Q(\word[6] [11])
  );
  sky130_fd_sc_hd__dfxtp_1 _604_ (
    .CLK(\g[6].u_cg.gclk ),
    .D(wd[12]),
    .Q(\word[6] [12])
  );
  sky130_fd_sc_hd__dfxtp_1 _605_ (
    .CLK(\g[5].u_cg.gclk ),
    .D(wd[0]),
    .Q(\word[5] [0])
  );
  sky130_fd_sc_hd__dfxtp_1 _606_ (
    .CLK(\g[5].u_cg.gclk ),
    .D(wd[1]),
    .Q(\word[5] [1])
  );
  sky130_fd_sc_hd__dfxtp_1 _607_ (
    .CLK(\g[5].u_cg.gclk ),
    .D(wd[2]),
    .Q(\word[5] [2])
  );
  sky130_fd_sc_hd__dfxtp_1 _608_ (
    .CLK(\g[5].u_cg.gclk ),
    .D(wd[3]),
    .Q(\word[5] [3])
  );
  sky130_fd_sc_hd__dfxtp_1 _609_ (
    .CLK(\g[5].u_cg.gclk ),
    .D(wd[4]),
    .Q(\word[5] [4])
  );
  sky130_fd_sc_hd__dfxtp_1 _610_ (
    .CLK(\g[5].u_cg.gclk ),
    .D(wd[5]),
    .Q(\word[5] [5])
  );
  sky130_fd_sc_hd__dfxtp_1 _611_ (
    .CLK(\g[5].u_cg.gclk ),
    .D(wd[6]),
    .Q(\word[5] [6])
  );
  sky130_fd_sc_hd__dfxtp_1 _612_ (
    .CLK(\g[5].u_cg.gclk ),
    .D(wd[7]),
    .Q(\word[5] [7])
  );
  sky130_fd_sc_hd__dfxtp_1 _613_ (
    .CLK(\g[5].u_cg.gclk ),
    .D(wd[8]),
    .Q(\word[5] [8])
  );
  sky130_fd_sc_hd__dfxtp_1 _614_ (
    .CLK(\g[5].u_cg.gclk ),
    .D(wd[9]),
    .Q(\word[5] [9])
  );
  sky130_fd_sc_hd__dfxtp_1 _615_ (
    .CLK(\g[5].u_cg.gclk ),
    .D(wd[10]),
    .Q(\word[5] [10])
  );
  sky130_fd_sc_hd__dfxtp_1 _616_ (
    .CLK(\g[5].u_cg.gclk ),
    .D(wd[11]),
    .Q(\word[5] [11])
  );
  sky130_fd_sc_hd__dfxtp_1 _617_ (
    .CLK(\g[5].u_cg.gclk ),
    .D(wd[12]),
    .Q(\word[5] [12])
  );
  sky130_fd_sc_hd__dfxtp_1 _618_ (
    .CLK(\g[4].u_cg.gclk ),
    .D(wd[0]),
    .Q(\word[4] [0])
  );
  sky130_fd_sc_hd__dfxtp_1 _619_ (
    .CLK(\g[4].u_cg.gclk ),
    .D(wd[1]),
    .Q(\word[4] [1])
  );
  sky130_fd_sc_hd__dfxtp_1 _620_ (
    .CLK(\g[4].u_cg.gclk ),
    .D(wd[2]),
    .Q(\word[4] [2])
  );
  sky130_fd_sc_hd__dfxtp_1 _621_ (
    .CLK(\g[4].u_cg.gclk ),
    .D(wd[3]),
    .Q(\word[4] [3])
  );
  sky130_fd_sc_hd__dfxtp_1 _622_ (
    .CLK(\g[4].u_cg.gclk ),
    .D(wd[4]),
    .Q(\word[4] [4])
  );
  sky130_fd_sc_hd__dfxtp_1 _623_ (
    .CLK(\g[4].u_cg.gclk ),
    .D(wd[5]),
    .Q(\word[4] [5])
  );
  sky130_fd_sc_hd__dfxtp_1 _624_ (
    .CLK(\g[4].u_cg.gclk ),
    .D(wd[6]),
    .Q(\word[4] [6])
  );
  sky130_fd_sc_hd__dfxtp_1 _625_ (
    .CLK(\g[4].u_cg.gclk ),
    .D(wd[7]),
    .Q(\word[4] [7])
  );
  sky130_fd_sc_hd__dfxtp_1 _626_ (
    .CLK(\g[4].u_cg.gclk ),
    .D(wd[8]),
    .Q(\word[4] [8])
  );
  sky130_fd_sc_hd__dfxtp_1 _627_ (
    .CLK(\g[4].u_cg.gclk ),
    .D(wd[9]),
    .Q(\word[4] [9])
  );
  sky130_fd_sc_hd__dfxtp_1 _628_ (
    .CLK(\g[4].u_cg.gclk ),
    .D(wd[10]),
    .Q(\word[4] [10])
  );
  sky130_fd_sc_hd__dfxtp_1 _629_ (
    .CLK(\g[4].u_cg.gclk ),
    .D(wd[11]),
    .Q(\word[4] [11])
  );
  sky130_fd_sc_hd__dfxtp_1 _630_ (
    .CLK(\g[4].u_cg.gclk ),
    .D(wd[12]),
    .Q(\word[4] [12])
  );
  sky130_fd_sc_hd__dfxtp_1 _631_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[0]),
    .Q(\word[3] [0])
  );
  sky130_fd_sc_hd__dfxtp_1 _632_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[1]),
    .Q(\word[3] [1])
  );
  sky130_fd_sc_hd__dfxtp_1 _633_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[2]),
    .Q(\word[3] [2])
  );
  sky130_fd_sc_hd__dfxtp_1 _634_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[3]),
    .Q(\word[3] [3])
  );
  sky130_fd_sc_hd__dfxtp_1 _635_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[4]),
    .Q(\word[3] [4])
  );
  sky130_fd_sc_hd__dfxtp_1 _636_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[5]),
    .Q(\word[3] [5])
  );
  sky130_fd_sc_hd__dfxtp_1 _637_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[6]),
    .Q(\word[3] [6])
  );
  sky130_fd_sc_hd__dfxtp_1 _638_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[7]),
    .Q(\word[3] [7])
  );
  sky130_fd_sc_hd__dfxtp_1 _639_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[8]),
    .Q(\word[3] [8])
  );
  sky130_fd_sc_hd__dfxtp_1 _640_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[9]),
    .Q(\word[3] [9])
  );
  sky130_fd_sc_hd__dfxtp_1 _641_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[10]),
    .Q(\word[3] [10])
  );
  sky130_fd_sc_hd__dfxtp_1 _642_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[11]),
    .Q(\word[3] [11])
  );
  sky130_fd_sc_hd__dfxtp_1 _643_ (
    .CLK(\g[3].u_cg.gclk ),
    .D(wd[12]),
    .Q(\word[3] [12])
  );
  sky130_fd_sc_hd__dfxtp_1 _644_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[0]),
    .Q(\word[2] [0])
  );
  sky130_fd_sc_hd__dfxtp_1 _645_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[1]),
    .Q(\word[2] [1])
  );
  sky130_fd_sc_hd__dfxtp_1 _646_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[2]),
    .Q(\word[2] [2])
  );
  sky130_fd_sc_hd__dfxtp_1 _647_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[3]),
    .Q(\word[2] [3])
  );
  sky130_fd_sc_hd__dfxtp_1 _648_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[4]),
    .Q(\word[2] [4])
  );
  sky130_fd_sc_hd__dfxtp_1 _649_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[5]),
    .Q(\word[2] [5])
  );
  sky130_fd_sc_hd__dfxtp_1 _650_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[6]),
    .Q(\word[2] [6])
  );
  sky130_fd_sc_hd__dfxtp_1 _651_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[7]),
    .Q(\word[2] [7])
  );
  sky130_fd_sc_hd__dfxtp_1 _652_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[8]),
    .Q(\word[2] [8])
  );
  sky130_fd_sc_hd__dfxtp_1 _653_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[9]),
    .Q(\word[2] [9])
  );
  sky130_fd_sc_hd__dfxtp_1 _654_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[10]),
    .Q(\word[2] [10])
  );
  sky130_fd_sc_hd__dfxtp_1 _655_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[11]),
    .Q(\word[2] [11])
  );
  sky130_fd_sc_hd__dfxtp_1 _656_ (
    .CLK(\g[2].u_cg.gclk ),
    .D(wd[12]),
    .Q(\word[2] [12])
  );
  sky130_fd_sc_hd__dfxtp_1 _657_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[0]),
    .Q(\word[1] [0])
  );
  sky130_fd_sc_hd__dfxtp_1 _658_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[1]),
    .Q(\word[1] [1])
  );
  sky130_fd_sc_hd__dfxtp_1 _659_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[2]),
    .Q(\word[1] [2])
  );
  sky130_fd_sc_hd__dfxtp_1 _660_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[3]),
    .Q(\word[1] [3])
  );
  sky130_fd_sc_hd__dfxtp_1 _661_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[4]),
    .Q(\word[1] [4])
  );
  sky130_fd_sc_hd__dfxtp_1 _662_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[5]),
    .Q(\word[1] [5])
  );
  sky130_fd_sc_hd__dfxtp_1 _663_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[6]),
    .Q(\word[1] [6])
  );
  sky130_fd_sc_hd__dfxtp_1 _664_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[7]),
    .Q(\word[1] [7])
  );
  sky130_fd_sc_hd__dfxtp_1 _665_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[8]),
    .Q(\word[1] [8])
  );
  sky130_fd_sc_hd__dfxtp_1 _666_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[9]),
    .Q(\word[1] [9])
  );
  sky130_fd_sc_hd__dfxtp_1 _667_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[10]),
    .Q(\word[1] [10])
  );
  sky130_fd_sc_hd__dfxtp_1 _668_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[11]),
    .Q(\word[1] [11])
  );
  sky130_fd_sc_hd__dfxtp_1 _669_ (
    .CLK(\g[1].u_cg.gclk ),
    .D(wd[12]),
    .Q(\word[1] [12])
  );
  sky130_fd_sc_hd__dfxtp_1 _670_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[0]),
    .Q(\word[0] [0])
  );
  sky130_fd_sc_hd__dfxtp_1 _671_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[1]),
    .Q(\word[0] [1])
  );
  sky130_fd_sc_hd__dfxtp_1 _672_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[2]),
    .Q(\word[0] [2])
  );
  sky130_fd_sc_hd__dfxtp_1 _673_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[3]),
    .Q(\word[0] [3])
  );
  sky130_fd_sc_hd__dfxtp_1 _674_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[4]),
    .Q(\word[0] [4])
  );
  sky130_fd_sc_hd__dfxtp_1 _675_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[5]),
    .Q(\word[0] [5])
  );
  sky130_fd_sc_hd__dfxtp_1 _676_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[6]),
    .Q(\word[0] [6])
  );
  sky130_fd_sc_hd__dfxtp_1 _677_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[7]),
    .Q(\word[0] [7])
  );
  sky130_fd_sc_hd__dfxtp_1 _678_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[8]),
    .Q(\word[0] [8])
  );
  sky130_fd_sc_hd__dfxtp_1 _679_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[9]),
    .Q(\word[0] [9])
  );
  sky130_fd_sc_hd__dfxtp_1 _680_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[10]),
    .Q(\word[0] [10])
  );
  sky130_fd_sc_hd__dfxtp_1 _681_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[11]),
    .Q(\word[0] [11])
  );
  sky130_fd_sc_hd__dfxtp_1 _682_ (
    .CLK(\g[0].u_cg.gclk ),
    .D(wd[12]),
    .Q(\word[0] [12])
  );
  sky130_fd_sc_hd__dfxtp_1 _683_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_index[0]),
    .Q(i1[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _684_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_index[1]),
    .Q(i1[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _685_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_index[2]),
    .Q(i1[2])
  );
  sky130_fd_sc_hd__dfxtp_1 _686_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[0]),
    .Q(f1[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _687_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[1]),
    .Q(f1[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _688_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[2]),
    .Q(f1[2])
  );
  sky130_fd_sc_hd__dfxtp_1 _689_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[3]),
    .Q(f1[3])
  );
  sky130_fd_sc_hd__dfxtp_1 _690_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[4]),
    .Q(f1[4])
  );
  sky130_fd_sc_hd__dfxtp_1 _691_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[5]),
    .Q(f1[5])
  );
  sky130_fd_sc_hd__dfxtp_1 _692_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[6]),
    .Q(f1[6])
  );
  sky130_fd_sc_hd__dfxtp_1 _693_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[7]),
    .Q(f1[7])
  );
  sky130_fd_sc_hd__dfxtp_1 _694_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[8]),
    .Q(f1[8])
  );
  sky130_fd_sc_hd__dfxtp_1 _695_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[9]),
    .Q(f1[9])
  );
  sky130_fd_sc_hd__dfxtp_1 _696_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[10]),
    .Q(f1[10])
  );
  sky130_fd_sc_hd__dfxtp_1 _697_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[11]),
    .Q(f1[11])
  );
  sky130_fd_sc_hd__dfxtp_1 _698_ (
    .CLK(\u_cg1.gclk ),
    .D(fix_value[12]),
    .Q(f1[12])
  );
  sky130_fd_sc_hd__dfxtp_1 _699_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_index[0]),
    .Q(i0[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _700_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_index[1]),
    .Q(i0[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _701_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_index[2]),
    .Q(i0[2])
  );
  sky130_fd_sc_hd__dfxtp_1 _702_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[0]),
    .Q(f0[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _703_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[1]),
    .Q(f0[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _704_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[2]),
    .Q(f0[2])
  );
  sky130_fd_sc_hd__dfxtp_1 _705_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[3]),
    .Q(f0[3])
  );
  sky130_fd_sc_hd__dfxtp_1 _706_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[4]),
    .Q(f0[4])
  );
  sky130_fd_sc_hd__dfxtp_1 _707_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[5]),
    .Q(f0[5])
  );
  sky130_fd_sc_hd__dfxtp_1 _708_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[6]),
    .Q(f0[6])
  );
  sky130_fd_sc_hd__dfxtp_1 _709_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[7]),
    .Q(f0[7])
  );
  sky130_fd_sc_hd__dfxtp_1 _710_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[8]),
    .Q(f0[8])
  );
  sky130_fd_sc_hd__dfxtp_1 _711_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[9]),
    .Q(f0[9])
  );
  sky130_fd_sc_hd__dfxtp_1 _712_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[10]),
    .Q(f0[10])
  );
  sky130_fd_sc_hd__dfxtp_1 _713_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[11]),
    .Q(f0[11])
  );
  sky130_fd_sc_hd__dfxtp_1 _714_ (
    .CLK(\u_cg0.gclk ),
    .D(fix_value[12]),
    .Q(f0[12])
  );
  sky130_fd_sc_hd__dfxtp_1 _715_ (
    .CLK(clk),
    .D(_000_),
    .Q(v0)
  );
  sky130_fd_sc_hd__dfxtp_1 _716_ (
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
  sky130_fd_sc_hd__dlclkp_1 \g[4].u_cg.u_icg  (
    .CLK(\g[0].u_cg.clk ),
    .GATE(\g[4].u_cg.en ),
    .GCLK(\g[4].u_cg.gclk )
  );
  sky130_fd_sc_hd__dlclkp_1 \g[5].u_cg.u_icg  (
    .CLK(\g[0].u_cg.clk ),
    .GATE(\g[5].u_cg.en ),
    .GCLK(\g[5].u_cg.gclk )
  );
  sky130_fd_sc_hd__dlclkp_1 \g[6].u_cg.u_icg  (
    .CLK(\g[0].u_cg.clk ),
    .GATE(\g[6].u_cg.en ),
    .GCLK(\g[6].u_cg.gclk )
  );
  sky130_fd_sc_hd__dlclkp_1 \g[7].u_cg.u_icg  (
    .CLK(\g[0].u_cg.clk ),
    .GATE(\g[7].u_cg.en ),
    .GCLK(\g[7].u_cg.gclk )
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
  assign clear = \g[7].u_cg.en ;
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
  assign \g[4].gclk  = \g[4].u_cg.gclk ;
  assign \g[4].hit  = \g[4].u_cg.en ;
  assign \g[4].u_cg.clk  = \g[0].u_cg.clk ;
  assign \g[5].gclk  = \g[5].u_cg.gclk ;
  assign \g[5].hit  = \g[5].u_cg.en ;
  assign \g[5].u_cg.clk  = \g[0].u_cg.clk ;
  assign \g[6].gclk  = \g[6].u_cg.gclk ;
  assign \g[6].hit  = \g[6].u_cg.en ;
  assign \g[6].u_cg.clk  = \g[0].u_cg.clk ;
  assign \g[7].gclk  = \g[7].u_cg.gclk ;
  assign \g[7].hit  = \g[7].u_cg.en ;
  assign \g[7].u_cg.clk  = \g[0].u_cg.clk ;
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
