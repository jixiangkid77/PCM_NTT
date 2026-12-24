// ---------------------------------------------------------------------------
// tb_protection_power.v -- activity of the netlist in one window of a check: total (0),
// clean (1), locator (2) and the three accumulation phases (3 to 5), whose
// boundaries are clock offsets from the first load. IDLE_MODE: clock only.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

`ifndef PWR_A_END
  `define PWR_A_END 772
`endif
`ifndef PWR_B_END
  `define PWR_B_END 2315
`endif
`ifndef PWR_C_END
  `define PWR_C_END 3858
`endif
`ifndef PWR_IDLE_CYCLES
  `define PWR_IDLE_CYCLES 4100
`endif
`ifndef PWR_CASE
  `define PWR_CASE 2
`endif

module tb_protection_power;

    localparam integer Q = `Q_MODULUS, W = `Q_WIDTH;
    localparam integer N = `N_POINTS,  NW = `N_WIDTH;

    reg clk = 1'b0, rst_n = 1'b0, enable = 1'b0;
    wire [W-1:0]  coef_in, x_ref;
    wire [NW:0]   index;
    wire          load, corrected, reject, clean, valid, busy, rp_req;
    wire [1:0]    ref_sel;
    wire [NW-1:0] rp_addr;
    wire [W-1:0]  rp_delta;

    reg [W-1:0] ymem [0:N-1];
    reg [W-1:0] xmem [0:3];
    assign coef_in = ymem[index[NW-1:0]];
    assign x_ref   = xmem[ref_sel];

    protection_top DUT (
        .clk(clk), .rst_n(rst_n), .enable(enable),
        .coef_in(coef_in), .x_ref(x_ref), .index(index), .load(load),
        .ref_sel(ref_sel), .rp_addr(rp_addr), .rp_delta(rp_delta),
        .rp_req(rp_req), .corrected(corrected), .reject(reject),
        .clean(clean), .valid(valid), .busy(busy));

    always #5 clk = ~clk;

    integer cyc, t_accept, t_dump;
    reg accepted, dumping, prev_busy;
    reg [200*8-1:0] yf, xf;

    task start_dump; begin
        if (!dumping) begin
            dumping = 1'b1;
            t_dump  = cyc;
            $dumpfile(`VCD_FILE);
            $dumpvars(0, tb_protection_power.DUT);
            $display("PWR window open  cycle %0d", cyc);
        end
    end endtask

    task stop_dump; begin
        if (dumping) begin
            $dumpoff;

            $display("PWR window close cycle %0d  span %0d cycles",
                     cyc, cyc - t_dump);
        end
        $finish;
    end endtask

`ifdef IDLE_MODE

    initial begin
        cyc = 0; dumping = 0; accepted = 0; t_accept = 0; t_dump = 0;
        repeat (4) @(posedge clk);
        rst_n = 1'b1;
        @(posedge clk);
        start_dump;
        repeat (`PWR_IDLE_CYCLES) @(posedge clk);
        $display("PWR idle run, %0d cycles", `PWR_IDLE_CYCLES);
        stop_dump;
    end
    always @(posedge clk) if (rst_n) cyc <= cyc + 1;
`else
    always @(posedge clk) if (rst_n) begin
        cyc <= cyc + 1;
        prev_busy <= busy;

        if (load && !accepted) begin
            accepted  <= 1'b1;
            t_accept   = cyc;
            if (`PWR_WINDOW == 0 || `PWR_WINDOW == 1 || `PWR_WINDOW == 3)
                start_dump;
        end

        if (accepted) begin
            case (`PWR_WINDOW)
            0: if (rp_req) stop_dump;
            1: if (clean)  stop_dump;
            2: begin
                   if (prev_busy && !busy) start_dump;
                   if (rp_req) stop_dump;
               end
            3: if (cyc - t_accept >= `PWR_A_END) stop_dump;
            4: begin
                   if (cyc - t_accept == `PWR_A_END) start_dump;
                   if (cyc - t_accept >= `PWR_B_END) stop_dump;
               end
            5: begin
                   if (cyc - t_accept == `PWR_B_END) start_dump;
                   if (cyc - t_accept >= `PWR_C_END) stop_dump;
               end
            default: if (rp_req) stop_dump;
            endcase
        end
    end

    initial begin
        cyc = 0; dumping = 0; accepted = 0; t_accept = 0; t_dump = 0;
        prev_busy = 0;
        $sformat(yf, "%s/case%0d_y.hex", `VECDIR, `PWR_CASE);
        $sformat(xf, "%s/case%0d_x.hex", `VECDIR, `PWR_CASE);
        $readmemh(yf, ymem);
        $readmemh(xf, xmem);
        repeat (4) @(posedge clk);
        rst_n = 1'b1;
        @(negedge clk); enable = 1'b1;
        @(negedge clk); enable = 1'b0;
    end
`endif

    initial begin
        #500000;
        $display("PWR TIMEOUT, window never closed");
        $finish;
    end
endmodule
