// ---------------------------------------------------------------------------
// tb_protection_latency.v -- clocks from the first coefficient taken in to the repair
// request, or to clean when there is no error.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps

module tb_protection_latency;

    localparam integer Q = `Q_MODULUS, W = `Q_WIDTH;
    localparam integer N = `N_POINTS,  NW = `N_WIDTH;
    localparam integer NCASE = 7;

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

    protection_top #(.Q(Q), .W(W), .N(N), .NW(NW)) DUT (
        .clk(clk), .rst_n(rst_n), .enable(enable),
        .coef_in(coef_in), .x_ref(x_ref), .index(index), .load(load),
        .ref_sel(ref_sel), .rp_addr(rp_addr), .rp_delta(rp_delta),
        .rp_req(rp_req), .corrected(corrected), .reject(reject),
        .clean(clean), .valid(valid), .busy(busy));

    always #5 clk = ~clk;

    integer cyc;
    always @(posedge clk) if (rst_n) cyc <= cyc + 1;

    integer t_accept, t_stop, seen_accept;
    integer lat_clean, lat_corrected;
    reg [200*8-1:0] yf, xf;

    always @(posedge clk) if (rst_n && load && !seen_accept) begin
        t_accept = cyc;
        seen_accept = 1;
    end

    task measure;
        input integer id;
        input integer expect_clean;
        begin
            $sformat(yf, "%s/case%0d_y.hex", `VECDIR, id);
            $sformat(xf, "%s/case%0d_x.hex", `VECDIR, id);
            $readmemh(yf, ymem);
            $readmemh(xf, xmem);
            seen_accept = 0;
            @(negedge clk); enable = 1'b1;
            @(negedge clk); enable = 1'b0;
            if (expect_clean) begin
                wait (clean == 1'b1);
                @(posedge clk);
                t_stop = cyc;
                lat_clean = t_stop - t_accept;
                $display("  case%0d  clean path      accept@%0d  clean@%0d  latency=%0d cycles",
                         id, t_accept, t_stop, lat_clean);
            end else begin
                wait (rp_req == 1'b1);
                @(posedge clk);
                t_stop = cyc;
                lat_corrected = t_stop - t_accept;
                $display("  case%0d  correction path accept@%0d  rp_req@%0d latency=%0d cycles  loc=%0d",
                         id, t_accept, t_stop, lat_corrected, rp_addr);
            end
            repeat (6) @(posedge clk);
        end
    endtask

    integer c;
    initial begin
        cyc = 0; seen_accept = 0;
        repeat (4) @(posedge clk);
        rst_n = 1'b1;
        $display("LATENCY of the reference implementation, q=%0d N=%0d", Q, N);
        $display("  contract: first accepted input transaction to outcome of that transaction");
        measure(0, 1);
        for (c = 1; c < NCASE; c = c + 1) measure(c, 0);
        $display("  clean path      : %0d cycles", lat_clean);
        $display("  correction path : varies with the located coordinate, see above");
        $finish;
    end

    initial begin
        #20000000;
        $display("  LATENCY TIMEOUT");
        $finish;
    end
endmodule
