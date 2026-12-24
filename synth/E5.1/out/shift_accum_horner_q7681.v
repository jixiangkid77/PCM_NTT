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
  output [31:0] acc;
  wire [31:0] acc;
  wire [31:0] base;
  input clk;
  wire clk;
  input clr;
  wire clr;
  input in_valid;
  wire in_valid;
  input [9:0] p;
  wire [9:0] p;
  wire [31:0] p_ext;
  input rst_n;
  wire rst_n;
  sky130_fd_sc_hd__nor2_1 _203_ (
    .A(_101_),
    .B(_105_),
    .Y(_107_)
  );
  sky130_fd_sc_hd__nand2_1 _204_ (
    .A(_101_),
    .B(_105_),
    .Y(_108_)
  );
  sky130_fd_sc_hd__nand2_1 _205_ (
    .A(in_valid),
    .B(_108_),
    .Y(_109_)
  );
  sky130_fd_sc_hd__o22ai_1 _206_ (
    .A1(in_valid),
    .A2(_194_),
    .B1(_107_),
    .B2(_109_),
    .Y(_110_)
  );
  sky130_fd_sc_hd__and2_0 _207_ (
    .A(rst_n),
    .B(_110_),
    .X(_014_)
  );
  sky130_fd_sc_hd__nor2_1 _208_ (
    .A(_194_),
    .B(clr),
    .Y(_111_)
  );
  sky130_fd_sc_hd__nor4_1 _209_ (
    .A(_194_),
    .B(_195_),
    .C(clr),
    .D(_101_),
    .Y(_112_)
  );
  sky130_fd_sc_hd__nand4_1 _210_ (
    .A(_097_),
    .B(_100_),
    .C(_106_),
    .D(_111_),
    .Y(_113_)
  );
  sky130_fd_sc_hd__o21ai_0 _211_ (
    .A1(_107_),
    .A2(_111_),
    .B1(in_valid),
    .Y(_114_)
  );
  sky130_fd_sc_hd__o2bb2ai_1 _212_ (
    .A1_N(_182_),
    .A2_N(acc[15]),
    .B1(_112_),
    .B2(_114_),
    .Y(_115_)
  );
  sky130_fd_sc_hd__and2_0 _213_ (
    .A(rst_n),
    .B(_115_),
    .X(_015_)
  );
  sky130_fd_sc_hd__nand2_1 _214_ (
    .A(acc[15]),
    .B(_200_),
    .Y(_116_)
  );
  sky130_fd_sc_hd__nand3_1 _215_ (
    .A(acc[15]),
    .B(_200_),
    .C(_112_),
    .Y(_117_)
  );
  sky130_fd_sc_hd__a21oi_1 _216_ (
    .A1(_113_),
    .A2(_116_),
    .B1(_182_),
    .Y(_118_)
  );
  sky130_fd_sc_hd__a22o_1 _217_ (
    .A1(_182_),
    .A2(acc[16]),
    .B1(_117_),
    .B2(_118_),
    .X(_119_)
  );
  sky130_fd_sc_hd__and2_0 _218_ (
    .A(rst_n),
    .B(_119_),
    .X(_016_)
  );
  sky130_fd_sc_hd__nand2_1 _219_ (
    .A(acc[16]),
    .B(_200_),
    .Y(_120_)
  );
  sky130_fd_sc_hd__o21ai_0 _220_ (
    .A1(_117_),
    .A2(_120_),
    .B1(in_valid),
    .Y(_121_)
  );
  sky130_fd_sc_hd__a21oi_1 _221_ (
    .A1(_117_),
    .A2(_120_),
    .B1(_121_),
    .Y(_122_)
  );
  sky130_fd_sc_hd__a21oi_1 _222_ (
    .A1(_182_),
    .A2(acc[17]),
    .B1(_122_),
    .Y(_123_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _223_ (
    .A(rst_n),
    .SLEEP(_123_),
    .X(_017_)
  );
  sky130_fd_sc_hd__nand2_1 _224_ (
    .A(acc[17]),
    .B(_200_),
    .Y(_124_)
  );
  sky130_fd_sc_hd__nor4_1 _225_ (
    .A(_113_),
    .B(_116_),
    .C(_120_),
    .D(_124_),
    .Y(_125_)
  );
  sky130_fd_sc_hd__o21ai_0 _226_ (
    .A1(_117_),
    .A2(_120_),
    .B1(_124_),
    .Y(_126_)
  );
  sky130_fd_sc_hd__nand2_1 _227_ (
    .A(in_valid),
    .B(_126_),
    .Y(_127_)
  );
  sky130_fd_sc_hd__o22ai_1 _228_ (
    .A1(in_valid),
    .A2(_193_),
    .B1(_125_),
    .B2(_127_),
    .Y(_128_)
  );
  sky130_fd_sc_hd__and2_0 _229_ (
    .A(rst_n),
    .B(_128_),
    .X(_018_)
  );
  sky130_fd_sc_hd__nor2_1 _230_ (
    .A(_193_),
    .B(clr),
    .Y(_129_)
  );
  sky130_fd_sc_hd__and2_0 _231_ (
    .A(_125_),
    .B(_129_),
    .X(_130_)
  );
  sky130_fd_sc_hd__o21ai_0 _232_ (
    .A1(_125_),
    .A2(_129_),
    .B1(in_valid),
    .Y(_131_)
  );
  sky130_fd_sc_hd__o22ai_1 _233_ (
    .A1(in_valid),
    .A2(_192_),
    .B1(_130_),
    .B2(_131_),
    .Y(_132_)
  );
  sky130_fd_sc_hd__and2_0 _234_ (
    .A(rst_n),
    .B(_132_),
    .X(_019_)
  );
  sky130_fd_sc_hd__nor2_1 _235_ (
    .A(_192_),
    .B(clr),
    .Y(_133_)
  );
  sky130_fd_sc_hd__and3_1 _236_ (
    .A(_125_),
    .B(_129_),
    .C(_133_),
    .X(_134_)
  );
  sky130_fd_sc_hd__o21ai_0 _237_ (
    .A1(_130_),
    .A2(_133_),
    .B1(in_valid),
    .Y(_135_)
  );
  sky130_fd_sc_hd__o22ai_1 _238_ (
    .A1(in_valid),
    .A2(_191_),
    .B1(_134_),
    .B2(_135_),
    .Y(_136_)
  );
  sky130_fd_sc_hd__and2_0 _239_ (
    .A(rst_n),
    .B(_136_),
    .X(_020_)
  );
  sky130_fd_sc_hd__nor2_1 _240_ (
    .A(_191_),
    .B(clr),
    .Y(_137_)
  );
  sky130_fd_sc_hd__and4_1 _241_ (
    .A(_125_),
    .B(_129_),
    .C(_133_),
    .D(_137_),
    .X(_138_)
  );
  sky130_fd_sc_hd__o21ai_0 _242_ (
    .A1(_134_),
    .A2(_137_),
    .B1(in_valid),
    .Y(_139_)
  );
  sky130_fd_sc_hd__o22ai_1 _243_ (
    .A1(in_valid),
    .A2(_190_),
    .B1(_138_),
    .B2(_139_),
    .Y(_140_)
  );
  sky130_fd_sc_hd__and2_0 _244_ (
    .A(rst_n),
    .B(_140_),
    .X(_021_)
  );
  sky130_fd_sc_hd__nor2_1 _245_ (
    .A(_190_),
    .B(clr),
    .Y(_141_)
  );
  sky130_fd_sc_hd__and2_0 _246_ (
    .A(_138_),
    .B(_141_),
    .X(_142_)
  );
  sky130_fd_sc_hd__o21ai_0 _247_ (
    .A1(_138_),
    .A2(_141_),
    .B1(in_valid),
    .Y(_143_)
  );
  sky130_fd_sc_hd__o22ai_1 _248_ (
    .A1(in_valid),
    .A2(_189_),
    .B1(_142_),
    .B2(_143_),
    .Y(_144_)
  );
  sky130_fd_sc_hd__and2_0 _249_ (
    .A(rst_n),
    .B(_144_),
    .X(_022_)
  );
  sky130_fd_sc_hd__nor2_1 _250_ (
    .A(_189_),
    .B(clr),
    .Y(_145_)
  );
  sky130_fd_sc_hd__and3_1 _251_ (
    .A(_138_),
    .B(_141_),
    .C(_145_),
    .X(_146_)
  );
  sky130_fd_sc_hd__o21ai_0 _252_ (
    .A1(_142_),
    .A2(_145_),
    .B1(in_valid),
    .Y(_147_)
  );
  sky130_fd_sc_hd__o22ai_1 _253_ (
    .A1(in_valid),
    .A2(_188_),
    .B1(_146_),
    .B2(_147_),
    .Y(_148_)
  );
  sky130_fd_sc_hd__and2_0 _254_ (
    .A(rst_n),
    .B(_148_),
    .X(_023_)
  );
  sky130_fd_sc_hd__nor2_1 _255_ (
    .A(_188_),
    .B(clr),
    .Y(_149_)
  );
  sky130_fd_sc_hd__and4_1 _256_ (
    .A(_138_),
    .B(_141_),
    .C(_145_),
    .D(_149_),
    .X(_150_)
  );
  sky130_fd_sc_hd__o21ai_0 _257_ (
    .A1(_146_),
    .A2(_149_),
    .B1(in_valid),
    .Y(_151_)
  );
  sky130_fd_sc_hd__o22ai_1 _258_ (
    .A1(in_valid),
    .A2(_187_),
    .B1(_150_),
    .B2(_151_),
    .Y(_152_)
  );
  sky130_fd_sc_hd__and2_0 _259_ (
    .A(rst_n),
    .B(_152_),
    .X(_024_)
  );
  sky130_fd_sc_hd__nor2_1 _260_ (
    .A(_187_),
    .B(clr),
    .Y(_153_)
  );
  sky130_fd_sc_hd__and2_0 _261_ (
    .A(_150_),
    .B(_153_),
    .X(_154_)
  );
  sky130_fd_sc_hd__o21ai_0 _262_ (
    .A1(_150_),
    .A2(_153_),
    .B1(in_valid),
    .Y(_155_)
  );
  sky130_fd_sc_hd__o22ai_1 _263_ (
    .A1(in_valid),
    .A2(_186_),
    .B1(_154_),
    .B2(_155_),
    .Y(_156_)
  );
  sky130_fd_sc_hd__and2_0 _264_ (
    .A(rst_n),
    .B(_156_),
    .X(_025_)
  );
  sky130_fd_sc_hd__nor2_1 _265_ (
    .A(_186_),
    .B(clr),
    .Y(_157_)
  );
  sky130_fd_sc_hd__and3_1 _266_ (
    .A(_150_),
    .B(_153_),
    .C(_157_),
    .X(_158_)
  );
  sky130_fd_sc_hd__o21ai_0 _267_ (
    .A1(_154_),
    .A2(_157_),
    .B1(in_valid),
    .Y(_159_)
  );
  sky130_fd_sc_hd__o22ai_1 _268_ (
    .A1(in_valid),
    .A2(_185_),
    .B1(_158_),
    .B2(_159_),
    .Y(_160_)
  );
  sky130_fd_sc_hd__and2_0 _269_ (
    .A(rst_n),
    .B(_160_),
    .X(_026_)
  );
  sky130_fd_sc_hd__nor2_1 _270_ (
    .A(_185_),
    .B(clr),
    .Y(_161_)
  );
  sky130_fd_sc_hd__and4_1 _271_ (
    .A(_150_),
    .B(_153_),
    .C(_157_),
    .D(_161_),
    .X(_162_)
  );
  sky130_fd_sc_hd__o21ai_0 _272_ (
    .A1(_158_),
    .A2(_161_),
    .B1(in_valid),
    .Y(_163_)
  );
  sky130_fd_sc_hd__o22ai_1 _273_ (
    .A1(in_valid),
    .A2(_184_),
    .B1(_162_),
    .B2(_163_),
    .Y(_164_)
  );
  sky130_fd_sc_hd__and2_0 _274_ (
    .A(rst_n),
    .B(_164_),
    .X(_027_)
  );
  sky130_fd_sc_hd__nor2_1 _275_ (
    .A(_184_),
    .B(clr),
    .Y(_165_)
  );
  sky130_fd_sc_hd__o21ai_0 _276_ (
    .A1(_162_),
    .A2(_165_),
    .B1(in_valid),
    .Y(_166_)
  );
  sky130_fd_sc_hd__a21oi_1 _277_ (
    .A1(_162_),
    .A2(_165_),
    .B1(_166_),
    .Y(_167_)
  );
  sky130_fd_sc_hd__a21oi_1 _278_ (
    .A1(_182_),
    .A2(acc[28]),
    .B1(_167_),
    .Y(_168_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _279_ (
    .A(rst_n),
    .SLEEP(_168_),
    .X(_028_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _280_ (
    .A(acc[28]),
    .SLEEP(clr),
    .X(_169_)
  );
  sky130_fd_sc_hd__nand3_1 _281_ (
    .A(_162_),
    .B(_165_),
    .C(_169_),
    .Y(_170_)
  );
  sky130_fd_sc_hd__a21oi_1 _282_ (
    .A1(_162_),
    .A2(_165_),
    .B1(_169_),
    .Y(_171_)
  );
  sky130_fd_sc_hd__nand2_1 _283_ (
    .A(in_valid),
    .B(_170_),
    .Y(_172_)
  );
  sky130_fd_sc_hd__o22ai_1 _284_ (
    .A1(in_valid),
    .A2(_183_),
    .B1(_171_),
    .B2(_172_),
    .Y(_173_)
  );
  sky130_fd_sc_hd__and2_0 _285_ (
    .A(rst_n),
    .B(_173_),
    .X(_029_)
  );
  sky130_fd_sc_hd__nand2_1 _286_ (
    .A(_182_),
    .B(acc[30]),
    .Y(_174_)
  );
  sky130_fd_sc_hd__nor2_1 _287_ (
    .A(_183_),
    .B(clr),
    .Y(_175_)
  );
  sky130_fd_sc_hd__nand4_1 _288_ (
    .A(_162_),
    .B(_165_),
    .C(_169_),
    .D(_175_),
    .Y(_176_)
  );
  sky130_fd_sc_hd__o21ai_0 _289_ (
    .A1(_183_),
    .A2(clr),
    .B1(_170_),
    .Y(_177_)
  );
  sky130_fd_sc_hd__nand3_1 _290_ (
    .A(in_valid),
    .B(_176_),
    .C(_177_),
    .Y(_178_)
  );
  sky130_fd_sc_hd__a21boi_0 _291_ (
    .A1(_174_),
    .A2(_178_),
    .B1_N(rst_n),
    .Y(_030_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _292_ (
    .A(acc[30]),
    .SLEEP(clr),
    .X(_179_)
  );
  sky130_fd_sc_hd__xnor2_1 _293_ (
    .A(_176_),
    .B(_179_),
    .Y(_180_)
  );
  sky130_fd_sc_hd__mux2i_1 _294_ (
    .A0(acc[31]),
    .A1(_180_),
    .S(in_valid),
    .Y(_181_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _295_ (
    .A(rst_n),
    .SLEEP(_181_),
    .X(_031_)
  );
  sky130_fd_sc_hd__clkinv_1 _296_ (
    .A(in_valid),
    .Y(_182_)
  );
  sky130_fd_sc_hd__clkinv_1 _297_ (
    .A(acc[29]),
    .Y(_183_)
  );
  sky130_fd_sc_hd__clkinv_1 _298_ (
    .A(acc[27]),
    .Y(_184_)
  );
  sky130_fd_sc_hd__clkinv_1 _299_ (
    .A(acc[26]),
    .Y(_185_)
  );
  sky130_fd_sc_hd__clkinv_1 _300_ (
    .A(acc[25]),
    .Y(_186_)
  );
  sky130_fd_sc_hd__clkinv_1 _301_ (
    .A(acc[24]),
    .Y(_187_)
  );
  sky130_fd_sc_hd__clkinv_1 _302_ (
    .A(acc[23]),
    .Y(_188_)
  );
  sky130_fd_sc_hd__clkinv_1 _303_ (
    .A(acc[22]),
    .Y(_189_)
  );
  sky130_fd_sc_hd__clkinv_1 _304_ (
    .A(acc[21]),
    .Y(_190_)
  );
  sky130_fd_sc_hd__clkinv_1 _305_ (
    .A(acc[20]),
    .Y(_191_)
  );
  sky130_fd_sc_hd__clkinv_1 _306_ (
    .A(acc[19]),
    .Y(_192_)
  );
  sky130_fd_sc_hd__clkinv_1 _307_ (
    .A(acc[18]),
    .Y(_193_)
  );
  sky130_fd_sc_hd__clkinv_1 _308_ (
    .A(acc[14]),
    .Y(_194_)
  );
  sky130_fd_sc_hd__clkinv_1 _309_ (
    .A(acc[13]),
    .Y(_195_)
  );
  sky130_fd_sc_hd__clkinv_1 _310_ (
    .A(acc[12]),
    .Y(_196_)
  );
  sky130_fd_sc_hd__clkinv_1 _311_ (
    .A(acc[11]),
    .Y(_197_)
  );
  sky130_fd_sc_hd__clkinv_1 _312_ (
    .A(acc[9]),
    .Y(_198_)
  );
  sky130_fd_sc_hd__clkinv_1 _313_ (
    .A(acc[4]),
    .Y(_199_)
  );
  sky130_fd_sc_hd__clkinv_1 _314_ (
    .A(clr),
    .Y(_200_)
  );
  sky130_fd_sc_hd__mux2i_1 _315_ (
    .A0(acc[0]),
    .A1(p[0]),
    .S(in_valid),
    .Y(_201_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _316_ (
    .A(rst_n),
    .SLEEP(_201_),
    .X(_000_)
  );
  sky130_fd_sc_hd__and3b_1 _317_ (
    .A_N(clr),
    .B(p[1]),
    .C(acc[0]),
    .X(_202_)
  );
  sky130_fd_sc_hd__a21oi_1 _318_ (
    .A1(acc[0]),
    .A2(_200_),
    .B1(p[1]),
    .Y(_032_)
  );
  sky130_fd_sc_hd__lpflow_inputiso1p_1 _319_ (
    .A(_202_),
    .SLEEP(_032_),
    .X(_033_)
  );
  sky130_fd_sc_hd__o21ai_0 _320_ (
    .A1(in_valid),
    .A2(acc[1]),
    .B1(rst_n),
    .Y(_034_)
  );
  sky130_fd_sc_hd__a21oi_1 _321_ (
    .A1(in_valid),
    .A2(_033_),
    .B1(_034_),
    .Y(_001_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _322_ (
    .A(acc[1]),
    .SLEEP(clr),
    .X(_035_)
  );
  sky130_fd_sc_hd__xnor2_1 _323_ (
    .A(p[2]),
    .B(_035_),
    .Y(_036_)
  );
  sky130_fd_sc_hd__xor2_1 _324_ (
    .A(_202_),
    .B(_036_),
    .X(_037_)
  );
  sky130_fd_sc_hd__o21ai_0 _325_ (
    .A1(in_valid),
    .A2(acc[2]),
    .B1(rst_n),
    .Y(_038_)
  );
  sky130_fd_sc_hd__a21oi_1 _326_ (
    .A1(in_valid),
    .A2(_037_),
    .B1(_038_),
    .Y(_002_)
  );
  sky130_fd_sc_hd__maj3_1 _327_ (
    .A(p[2]),
    .B(_202_),
    .C(_035_),
    .X(_039_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _328_ (
    .A(acc[2]),
    .SLEEP(clr),
    .X(_040_)
  );
  sky130_fd_sc_hd__xor2_1 _329_ (
    .A(p[3]),
    .B(_040_),
    .X(_041_)
  );
  sky130_fd_sc_hd__xnor2_1 _330_ (
    .A(_039_),
    .B(_041_),
    .Y(_042_)
  );
  sky130_fd_sc_hd__o21ai_0 _331_ (
    .A1(in_valid),
    .A2(acc[3]),
    .B1(rst_n),
    .Y(_043_)
  );
  sky130_fd_sc_hd__a21oi_1 _332_ (
    .A1(in_valid),
    .A2(_042_),
    .B1(_043_),
    .Y(_003_)
  );
  sky130_fd_sc_hd__maj3_1 _333_ (
    .A(p[3]),
    .B(_039_),
    .C(_040_),
    .X(_044_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _334_ (
    .A(acc[3]),
    .SLEEP(clr),
    .X(_045_)
  );
  sky130_fd_sc_hd__xor2_1 _335_ (
    .A(p[4]),
    .B(_045_),
    .X(_046_)
  );
  sky130_fd_sc_hd__nand2_1 _336_ (
    .A(_044_),
    .B(_046_),
    .Y(_047_)
  );
  sky130_fd_sc_hd__nor2_1 _337_ (
    .A(_044_),
    .B(_046_),
    .Y(_048_)
  );
  sky130_fd_sc_hd__nand2_1 _338_ (
    .A(in_valid),
    .B(_047_),
    .Y(_049_)
  );
  sky130_fd_sc_hd__o22ai_1 _339_ (
    .A1(in_valid),
    .A2(_199_),
    .B1(_048_),
    .B2(_049_),
    .Y(_050_)
  );
  sky130_fd_sc_hd__and2_0 _340_ (
    .A(rst_n),
    .B(_050_),
    .X(_004_)
  );
  sky130_fd_sc_hd__nand2_1 _341_ (
    .A(_182_),
    .B(acc[5]),
    .Y(_051_)
  );
  sky130_fd_sc_hd__maj3_1 _342_ (
    .A(p[4]),
    .B(_044_),
    .C(_045_),
    .X(_052_)
  );
  sky130_fd_sc_hd__nor2_1 _343_ (
    .A(_199_),
    .B(clr),
    .Y(_053_)
  );
  sky130_fd_sc_hd__xnor2_1 _344_ (
    .A(p[5]),
    .B(_053_),
    .Y(_054_)
  );
  sky130_fd_sc_hd__nand2b_1 _345_ (
    .A_N(_054_),
    .B(_052_),
    .Y(_055_)
  );
  sky130_fd_sc_hd__nand2b_1 _346_ (
    .A_N(_052_),
    .B(_054_),
    .Y(_056_)
  );
  sky130_fd_sc_hd__nand3_1 _347_ (
    .A(in_valid),
    .B(_055_),
    .C(_056_),
    .Y(_057_)
  );
  sky130_fd_sc_hd__a21boi_0 _348_ (
    .A1(_051_),
    .A2(_057_),
    .B1_N(rst_n),
    .Y(_005_)
  );
  sky130_fd_sc_hd__nand2_1 _349_ (
    .A(_182_),
    .B(acc[6]),
    .Y(_058_)
  );
  sky130_fd_sc_hd__maj3_1 _350_ (
    .A(p[5]),
    .B(_052_),
    .C(_053_),
    .X(_059_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _351_ (
    .A(acc[5]),
    .SLEEP(clr),
    .X(_060_)
  );
  sky130_fd_sc_hd__xor2_1 _352_ (
    .A(p[6]),
    .B(_060_),
    .X(_061_)
  );
  sky130_fd_sc_hd__a21oi_1 _353_ (
    .A1(_059_),
    .A2(_061_),
    .B1(_182_),
    .Y(_062_)
  );
  sky130_fd_sc_hd__o21ai_0 _354_ (
    .A1(_059_),
    .A2(_061_),
    .B1(_062_),
    .Y(_063_)
  );
  sky130_fd_sc_hd__a21boi_0 _355_ (
    .A1(_058_),
    .A2(_063_),
    .B1_N(rst_n),
    .Y(_006_)
  );
  sky130_fd_sc_hd__nand2_1 _356_ (
    .A(_182_),
    .B(acc[7]),
    .Y(_064_)
  );
  sky130_fd_sc_hd__maj3_1 _357_ (
    .A(p[6]),
    .B(_059_),
    .C(_060_),
    .X(_065_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _358_ (
    .A(acc[6]),
    .SLEEP(clr),
    .X(_066_)
  );
  sky130_fd_sc_hd__xor2_1 _359_ (
    .A(p[7]),
    .B(_066_),
    .X(_067_)
  );
  sky130_fd_sc_hd__a21oi_1 _360_ (
    .A1(_065_),
    .A2(_067_),
    .B1(_182_),
    .Y(_068_)
  );
  sky130_fd_sc_hd__o21ai_0 _361_ (
    .A1(_065_),
    .A2(_067_),
    .B1(_068_),
    .Y(_069_)
  );
  sky130_fd_sc_hd__a21boi_0 _362_ (
    .A1(_064_),
    .A2(_069_),
    .B1_N(rst_n),
    .Y(_007_)
  );
  sky130_fd_sc_hd__nand2_1 _363_ (
    .A(_182_),
    .B(acc[8]),
    .Y(_070_)
  );
  sky130_fd_sc_hd__maj3_1 _364_ (
    .A(p[7]),
    .B(_065_),
    .C(_066_),
    .X(_071_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _365_ (
    .A(acc[7]),
    .SLEEP(clr),
    .X(_072_)
  );
  sky130_fd_sc_hd__nand2_1 _366_ (
    .A(p[8]),
    .B(_072_),
    .Y(_073_)
  );
  sky130_fd_sc_hd__xnor2_1 _367_ (
    .A(p[8]),
    .B(_072_),
    .Y(_074_)
  );
  sky130_fd_sc_hd__nand2b_1 _368_ (
    .A_N(_074_),
    .B(_071_),
    .Y(_075_)
  );
  sky130_fd_sc_hd__nand2b_1 _369_ (
    .A_N(_071_),
    .B(_074_),
    .Y(_076_)
  );
  sky130_fd_sc_hd__nand3_1 _370_ (
    .A(in_valid),
    .B(_075_),
    .C(_076_),
    .Y(_077_)
  );
  sky130_fd_sc_hd__a21boi_0 _371_ (
    .A1(_070_),
    .A2(_077_),
    .B1_N(rst_n),
    .Y(_008_)
  );
  sky130_fd_sc_hd__maj3_1 _372_ (
    .A(p[8]),
    .B(_071_),
    .C(_072_),
    .X(_078_)
  );
  sky130_fd_sc_hd__lpflow_isobufsrc_1 _373_ (
    .A(acc[8]),
    .SLEEP(clr),
    .X(_079_)
  );
  sky130_fd_sc_hd__xnor2_1 _374_ (
    .A(p[9]),
    .B(_079_),
    .Y(_080_)
  );
  sky130_fd_sc_hd__a21oi_1 _375_ (
    .A1(_073_),
    .A2(_075_),
    .B1(_080_),
    .Y(_081_)
  );
  sky130_fd_sc_hd__nand3_1 _376_ (
    .A(_073_),
    .B(_075_),
    .C(_080_),
    .Y(_082_)
  );
  sky130_fd_sc_hd__nand2_1 _377_ (
    .A(in_valid),
    .B(_082_),
    .Y(_083_)
  );
  sky130_fd_sc_hd__o22ai_1 _378_ (
    .A1(in_valid),
    .A2(_198_),
    .B1(_081_),
    .B2(_083_),
    .Y(_084_)
  );
  sky130_fd_sc_hd__and2_0 _379_ (
    .A(rst_n),
    .B(_084_),
    .X(_009_)
  );
  sky130_fd_sc_hd__maj3_1 _380_ (
    .A(p[9]),
    .B(_078_),
    .C(_079_),
    .X(_085_)
  );
  sky130_fd_sc_hd__nor2_1 _381_ (
    .A(_198_),
    .B(clr),
    .Y(_086_)
  );
  sky130_fd_sc_hd__nand2_1 _382_ (
    .A(_085_),
    .B(_086_),
    .Y(_087_)
  );
  sky130_fd_sc_hd__nor2_1 _383_ (
    .A(_085_),
    .B(_086_),
    .Y(_088_)
  );
  sky130_fd_sc_hd__nand2_1 _384_ (
    .A(in_valid),
    .B(_087_),
    .Y(_089_)
  );
  sky130_fd_sc_hd__o2bb2ai_1 _385_ (
    .A1_N(_182_),
    .A2_N(acc[10]),
    .B1(_088_),
    .B2(_089_),
    .Y(_090_)
  );
  sky130_fd_sc_hd__and2_0 _386_ (
    .A(rst_n),
    .B(_090_),
    .X(_010_)
  );
  sky130_fd_sc_hd__nand2_1 _387_ (
    .A(acc[10]),
    .B(_200_),
    .Y(_091_)
  );
  sky130_fd_sc_hd__nor2_1 _388_ (
    .A(_087_),
    .B(_091_),
    .Y(_092_)
  );
  sky130_fd_sc_hd__nand2_1 _389_ (
    .A(_087_),
    .B(_091_),
    .Y(_093_)
  );
  sky130_fd_sc_hd__nand2_1 _390_ (
    .A(in_valid),
    .B(_093_),
    .Y(_094_)
  );
  sky130_fd_sc_hd__o22ai_1 _391_ (
    .A1(in_valid),
    .A2(_197_),
    .B1(_092_),
    .B2(_094_),
    .Y(_095_)
  );
  sky130_fd_sc_hd__and2_0 _392_ (
    .A(rst_n),
    .B(_095_),
    .X(_011_)
  );
  sky130_fd_sc_hd__nor2_1 _393_ (
    .A(_197_),
    .B(clr),
    .Y(_096_)
  );
  sky130_fd_sc_hd__and4b_1 _394_ (
    .A_N(_091_),
    .B(_085_),
    .C(_086_),
    .D(_096_),
    .X(_097_)
  );
  sky130_fd_sc_hd__o21ai_0 _395_ (
    .A1(_092_),
    .A2(_096_),
    .B1(in_valid),
    .Y(_098_)
  );
  sky130_fd_sc_hd__o22ai_1 _396_ (
    .A1(in_valid),
    .A2(_196_),
    .B1(_097_),
    .B2(_098_),
    .Y(_099_)
  );
  sky130_fd_sc_hd__and2_0 _397_ (
    .A(rst_n),
    .B(_099_),
    .X(_012_)
  );
  sky130_fd_sc_hd__nor2_1 _398_ (
    .A(_196_),
    .B(clr),
    .Y(_100_)
  );
  sky130_fd_sc_hd__nand2_1 _399_ (
    .A(_097_),
    .B(_100_),
    .Y(_101_)
  );
  sky130_fd_sc_hd__nor2_1 _400_ (
    .A(_097_),
    .B(_100_),
    .Y(_102_)
  );
  sky130_fd_sc_hd__nand2_1 _401_ (
    .A(in_valid),
    .B(_101_),
    .Y(_103_)
  );
  sky130_fd_sc_hd__o22ai_1 _402_ (
    .A1(in_valid),
    .A2(_195_),
    .B1(_102_),
    .B2(_103_),
    .Y(_104_)
  );
  sky130_fd_sc_hd__and2_0 _403_ (
    .A(rst_n),
    .B(_104_),
    .X(_013_)
  );
  sky130_fd_sc_hd__nand2_1 _404_ (
    .A(acc[13]),
    .B(_200_),
    .Y(_105_)
  );
  sky130_fd_sc_hd__clkinv_1 _405_ (
    .A(_105_),
    .Y(_106_)
  );
  sky130_fd_sc_hd__dfxtp_1 _406_ (
    .CLK(clk),
    .D(_000_),
    .Q(acc[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _407_ (
    .CLK(clk),
    .D(_001_),
    .Q(acc[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _408_ (
    .CLK(clk),
    .D(_002_),
    .Q(acc[2])
  );
  sky130_fd_sc_hd__dfxtp_1 _409_ (
    .CLK(clk),
    .D(_003_),
    .Q(acc[3])
  );
  sky130_fd_sc_hd__dfxtp_1 _410_ (
    .CLK(clk),
    .D(_004_),
    .Q(acc[4])
  );
  sky130_fd_sc_hd__dfxtp_1 _411_ (
    .CLK(clk),
    .D(_005_),
    .Q(acc[5])
  );
  sky130_fd_sc_hd__dfxtp_1 _412_ (
    .CLK(clk),
    .D(_006_),
    .Q(acc[6])
  );
  sky130_fd_sc_hd__dfxtp_1 _413_ (
    .CLK(clk),
    .D(_007_),
    .Q(acc[7])
  );
  sky130_fd_sc_hd__dfxtp_1 _414_ (
    .CLK(clk),
    .D(_008_),
    .Q(acc[8])
  );
  sky130_fd_sc_hd__dfxtp_1 _415_ (
    .CLK(clk),
    .D(_009_),
    .Q(acc[9])
  );
  sky130_fd_sc_hd__dfxtp_1 _416_ (
    .CLK(clk),
    .D(_010_),
    .Q(acc[10])
  );
  sky130_fd_sc_hd__dfxtp_1 _417_ (
    .CLK(clk),
    .D(_011_),
    .Q(acc[11])
  );
  sky130_fd_sc_hd__dfxtp_1 _418_ (
    .CLK(clk),
    .D(_012_),
    .Q(acc[12])
  );
  sky130_fd_sc_hd__dfxtp_1 _419_ (
    .CLK(clk),
    .D(_013_),
    .Q(acc[13])
  );
  sky130_fd_sc_hd__dfxtp_1 _420_ (
    .CLK(clk),
    .D(_014_),
    .Q(acc[14])
  );
  sky130_fd_sc_hd__dfxtp_1 _421_ (
    .CLK(clk),
    .D(_015_),
    .Q(acc[15])
  );
  sky130_fd_sc_hd__dfxtp_1 _422_ (
    .CLK(clk),
    .D(_016_),
    .Q(acc[16])
  );
  sky130_fd_sc_hd__dfxtp_1 _423_ (
    .CLK(clk),
    .D(_017_),
    .Q(acc[17])
  );
  sky130_fd_sc_hd__dfxtp_1 _424_ (
    .CLK(clk),
    .D(_018_),
    .Q(acc[18])
  );
  sky130_fd_sc_hd__dfxtp_1 _425_ (
    .CLK(clk),
    .D(_019_),
    .Q(acc[19])
  );
  sky130_fd_sc_hd__dfxtp_1 _426_ (
    .CLK(clk),
    .D(_020_),
    .Q(acc[20])
  );
  sky130_fd_sc_hd__dfxtp_1 _427_ (
    .CLK(clk),
    .D(_021_),
    .Q(acc[21])
  );
  sky130_fd_sc_hd__dfxtp_1 _428_ (
    .CLK(clk),
    .D(_022_),
    .Q(acc[22])
  );
  sky130_fd_sc_hd__dfxtp_1 _429_ (
    .CLK(clk),
    .D(_023_),
    .Q(acc[23])
  );
  sky130_fd_sc_hd__dfxtp_1 _430_ (
    .CLK(clk),
    .D(_024_),
    .Q(acc[24])
  );
  sky130_fd_sc_hd__dfxtp_1 _431_ (
    .CLK(clk),
    .D(_025_),
    .Q(acc[25])
  );
  sky130_fd_sc_hd__dfxtp_1 _432_ (
    .CLK(clk),
    .D(_026_),
    .Q(acc[26])
  );
  sky130_fd_sc_hd__dfxtp_1 _433_ (
    .CLK(clk),
    .D(_027_),
    .Q(acc[27])
  );
  sky130_fd_sc_hd__dfxtp_1 _434_ (
    .CLK(clk),
    .D(_028_),
    .Q(acc[28])
  );
  sky130_fd_sc_hd__dfxtp_1 _435_ (
    .CLK(clk),
    .D(_029_),
    .Q(acc[29])
  );
  sky130_fd_sc_hd__dfxtp_1 _436_ (
    .CLK(clk),
    .D(_030_),
    .Q(acc[30])
  );
  sky130_fd_sc_hd__dfxtp_1 _437_ (
    .CLK(clk),
    .D(_031_),
    .Q(acc[31])
  );
  assign base[0] = 1'h0;
  assign p_ext = { 22'h000000, p };
endmodule
