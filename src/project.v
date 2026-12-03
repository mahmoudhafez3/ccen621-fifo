/*
 * Copyright (c) 2026 mahmoudhafez3
 * SPDX-License-Identifier: Apache-2.0
 *
 * CCEN 621/785 FIFO track wrapper. Pin map (FIFO-specific):
 *   ui_in[7:0]  = DIN        uo_out[7:0] = DOUT
 *   uio[0]=full uio[1]=empty uio[2]=valid (out)   uio[3]=write uio[4]=read uio[5]=clear_err (in)
 *   uio[6]=error uio[7]=almost_full (out)         uio_oe = 8'hC7
 */
`default_nettype none

module tt_um_ccen621_fifo (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

  wire [7:0] dout;
  wire full, empty, valid, err, almost_full;

  fifo8_core #(.WIDTH(8), .DEPTH(4), .AW(2)) u_fifo (
      .clk(clk), .rst_n(rst_n),
      .din(ui_in),
      .wr_en(uio_in[3]), .rd_en(uio_in[4]), .clear_err(uio_in[5]),
      .dout(dout), .full(full), .empty(empty), .valid(valid),
      .err(err), .almost_full(almost_full)
  );

  assign uo_out  = dout;
  assign uio_out = {almost_full, err, 3'b000, valid, empty, full};
  assign uio_oe  = 8'b1100_0111;

  wire _unused = &{ena, uio_in[7:6], uio_in[2:0], 1'b0};

endmodule
