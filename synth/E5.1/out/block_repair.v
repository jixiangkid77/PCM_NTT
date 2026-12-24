module repair(clk, rst_n, corrected, valid, location, repair_value, rp_addr, rp_delta, rp_req);
  wire _00_;
  wire _01_;
  wire _02_;
  wire _03_;
  wire _04_;
  wire _05_;
  wire _06_;
  wire _07_;
  wire _08_;
  wire _09_;
  wire _10_;
  wire _11_;
  wire _12_;
  wire _13_;
  wire _14_;
  wire _15_;
  wire _16_;
  wire _17_;
  wire _18_;
  wire _19_;
  wire _20_;
  wire _21_;
  input clk;
  wire clk;
  input corrected;
  wire corrected;
  input [7:0] location;
  wire [7:0] location;
  input [12:0] repair_value;
  wire [12:0] repair_value;
  output [7:0] rp_addr;
  wire [7:0] rp_addr;
  output [12:0] rp_delta;
  wire [12:0] rp_delta;
  output rp_req;
  wire rp_req;
  input rst_n;
  wire rst_n;
  input valid;
  wire valid;
  sky130_fd_sc_hd__and2_0 _22_ (
    .A(repair_value[0]),
    .B(rst_n),
    .X(_00_)
  );
  sky130_fd_sc_hd__and2_0 _23_ (
    .A(rst_n),
    .B(repair_value[1]),
    .X(_01_)
  );
  sky130_fd_sc_hd__and2_0 _24_ (
    .A(rst_n),
    .B(repair_value[2]),
    .X(_02_)
  );
  sky130_fd_sc_hd__and2_0 _25_ (
    .A(rst_n),
    .B(repair_value[3]),
    .X(_03_)
  );
  sky130_fd_sc_hd__and2_0 _26_ (
    .A(rst_n),
    .B(repair_value[4]),
    .X(_04_)
  );
  sky130_fd_sc_hd__and2_0 _27_ (
    .A(rst_n),
    .B(repair_value[5]),
    .X(_05_)
  );
  sky130_fd_sc_hd__and2_0 _28_ (
    .A(rst_n),
    .B(repair_value[6]),
    .X(_06_)
  );
  sky130_fd_sc_hd__and2_0 _29_ (
    .A(rst_n),
    .B(repair_value[7]),
    .X(_07_)
  );
  sky130_fd_sc_hd__and2_0 _30_ (
    .A(rst_n),
    .B(repair_value[8]),
    .X(_08_)
  );
  sky130_fd_sc_hd__and2_0 _31_ (
    .A(rst_n),
    .B(repair_value[9]),
    .X(_09_)
  );
  sky130_fd_sc_hd__and2_0 _32_ (
    .A(rst_n),
    .B(repair_value[10]),
    .X(_10_)
  );
  sky130_fd_sc_hd__and2_0 _33_ (
    .A(rst_n),
    .B(repair_value[11]),
    .X(_11_)
  );
  sky130_fd_sc_hd__and2_0 _34_ (
    .A(rst_n),
    .B(repair_value[12]),
    .X(_12_)
  );
  sky130_fd_sc_hd__and2_0 _35_ (
    .A(rst_n),
    .B(location[0]),
    .X(_13_)
  );
  sky130_fd_sc_hd__and2_0 _36_ (
    .A(rst_n),
    .B(location[1]),
    .X(_14_)
  );
  sky130_fd_sc_hd__and2_0 _37_ (
    .A(rst_n),
    .B(location[2]),
    .X(_15_)
  );
  sky130_fd_sc_hd__and2_0 _38_ (
    .A(rst_n),
    .B(location[3]),
    .X(_16_)
  );
  sky130_fd_sc_hd__and2_0 _39_ (
    .A(rst_n),
    .B(location[4]),
    .X(_17_)
  );
  sky130_fd_sc_hd__and2_0 _40_ (
    .A(rst_n),
    .B(location[5]),
    .X(_18_)
  );
  sky130_fd_sc_hd__and2_0 _41_ (
    .A(rst_n),
    .B(location[6]),
    .X(_19_)
  );
  sky130_fd_sc_hd__and2_0 _42_ (
    .A(rst_n),
    .B(location[7]),
    .X(_20_)
  );
  sky130_fd_sc_hd__and3_1 _43_ (
    .A(valid),
    .B(corrected),
    .C(rst_n),
    .X(_21_)
  );
  sky130_fd_sc_hd__dfxtp_1 _44_ (
    .CLK(clk),
    .D(_00_),
    .Q(rp_delta[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _45_ (
    .CLK(clk),
    .D(_01_),
    .Q(rp_delta[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _46_ (
    .CLK(clk),
    .D(_02_),
    .Q(rp_delta[2])
  );
  sky130_fd_sc_hd__dfxtp_1 _47_ (
    .CLK(clk),
    .D(_03_),
    .Q(rp_delta[3])
  );
  sky130_fd_sc_hd__dfxtp_1 _48_ (
    .CLK(clk),
    .D(_04_),
    .Q(rp_delta[4])
  );
  sky130_fd_sc_hd__dfxtp_1 _49_ (
    .CLK(clk),
    .D(_05_),
    .Q(rp_delta[5])
  );
  sky130_fd_sc_hd__dfxtp_1 _50_ (
    .CLK(clk),
    .D(_06_),
    .Q(rp_delta[6])
  );
  sky130_fd_sc_hd__dfxtp_1 _51_ (
    .CLK(clk),
    .D(_07_),
    .Q(rp_delta[7])
  );
  sky130_fd_sc_hd__dfxtp_1 _52_ (
    .CLK(clk),
    .D(_08_),
    .Q(rp_delta[8])
  );
  sky130_fd_sc_hd__dfxtp_1 _53_ (
    .CLK(clk),
    .D(_09_),
    .Q(rp_delta[9])
  );
  sky130_fd_sc_hd__dfxtp_1 _54_ (
    .CLK(clk),
    .D(_10_),
    .Q(rp_delta[10])
  );
  sky130_fd_sc_hd__dfxtp_1 _55_ (
    .CLK(clk),
    .D(_11_),
    .Q(rp_delta[11])
  );
  sky130_fd_sc_hd__dfxtp_1 _56_ (
    .CLK(clk),
    .D(_12_),
    .Q(rp_delta[12])
  );
  sky130_fd_sc_hd__dfxtp_1 _57_ (
    .CLK(clk),
    .D(_13_),
    .Q(rp_addr[0])
  );
  sky130_fd_sc_hd__dfxtp_1 _58_ (
    .CLK(clk),
    .D(_14_),
    .Q(rp_addr[1])
  );
  sky130_fd_sc_hd__dfxtp_1 _59_ (
    .CLK(clk),
    .D(_15_),
    .Q(rp_addr[2])
  );
  sky130_fd_sc_hd__dfxtp_1 _60_ (
    .CLK(clk),
    .D(_16_),
    .Q(rp_addr[3])
  );
  sky130_fd_sc_hd__dfxtp_1 _61_ (
    .CLK(clk),
    .D(_17_),
    .Q(rp_addr[4])
  );
  sky130_fd_sc_hd__dfxtp_1 _62_ (
    .CLK(clk),
    .D(_18_),
    .Q(rp_addr[5])
  );
  sky130_fd_sc_hd__dfxtp_1 _63_ (
    .CLK(clk),
    .D(_19_),
    .Q(rp_addr[6])
  );
  sky130_fd_sc_hd__dfxtp_1 _64_ (
    .CLK(clk),
    .D(_20_),
    .Q(rp_addr[7])
  );
  sky130_fd_sc_hd__dfxtp_1 _65_ (
    .CLK(clk),
    .D(_21_),
    .Q(rp_req)
  );
endmodule
