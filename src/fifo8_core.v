/*
 * 8-bit x 4-entry synchronous FIFO core (CCEN 621/785 FIFO track)
 * SPDX-License-Identifier: Apache-2.0
 *
 * Contract (one-page spec; every cycle is evaluated at the rising clk edge):
 *   reset (rst_n=0): count=0, wr/rd pointers=0, err=0, dout=0, valid=0.
 *   write  : accepted iff wr_en && (!full || rd_ok)  -> mem[wr_ptr] <= din
 *   read   : accepted iff rd_en && !empty             -> dout <= mem[rd_ptr], valid <= 1 for ONE cycle
 *            dout is registered and holds its last value when no read is accepted.
 *   simultaneous write+read:
 *            - neither full nor empty : both accepted, count unchanged
 *            - full  : read accepted, write accepted into the freed slot, NO error
 *            - empty : read is an UNDERFLOW (err set, nothing read), write accepted
 *   overflow  = wr_en && full && !rd_en   (write dropped, err set)
 *   underflow = rd_en && empty            (read ignored, err set, dout/valid unchanged/0)
 *   err is sticky; clear_err clears it, but an overflow/underflow in the same
 *   cycle as clear_err wins (err stays 1).
 *   full = (count==DEPTH), empty = (count==0), almost_full = (count >= DEPTH-1).
 *   DEPTH must be a power of two (pointers wrap naturally).
 */
`default_nettype none

module fifo8_core #(
    parameter WIDTH = 8,
    parameter DEPTH = 4,
    parameter AW    = 2      // log2(DEPTH)
) (
    input  wire             clk,
    input  wire             rst_n,
    input  wire [WIDTH-1:0] din,
    input  wire             wr_en,
    input  wire             rd_en,
    input  wire             clear_err,
    output reg  [WIDTH-1:0] dout,
    output wire             full,
    output wire             empty,
    output reg              valid,
    output reg              err,
    output wire             almost_full
);

  reg [WIDTH-1:0] mem[0:DEPTH-1];
  reg [AW-1:0]    wr_ptr, rd_ptr;
  reg [AW:0]      count;          // 0..DEPTH

  assign full        = (count == DEPTH);
  assign empty       = (count == 0);
  assign almost_full = (count >= DEPTH - 1);

  wire rd_ok     = rd_en && !empty;
  wire wr_ok     = wr_en && (!full || rd_ok);
  wire overflow  = wr_en && full && !rd_en;
  wire underflow = rd_en && empty;

  always @(posedge clk) begin
    if (!rst_n) begin
      wr_ptr <= 0;
      rd_ptr <= 0;
      count  <= 0;
      dout   <= 0;
      valid  <= 1'b0;
      err    <= 1'b0;
    end else begin
      valid <= rd_ok;
      if (wr_ok) begin
        mem[wr_ptr] <= din;
        wr_ptr      <= wr_ptr + 1'b1;
      end
      if (rd_ok) begin
        dout   <= mem[rd_ptr];
        rd_ptr <= rd_ptr + 1'b1;
      end
      count <= count + {{AW{1'b0}}, wr_ok} - {{AW{1'b0}}, rd_ok};
      if (overflow || underflow) err <= 1'b1;
      else if (clear_err)        err <= 1'b0;
    end
  end

`ifdef FIFO_ASSERT
  // simulation-only invariants (not synthesized)
  always @(posedge clk) if (rst_n) begin
    if (count > DEPTH)              $error("ASSERT count>DEPTH (%0d)", count);
    if (empty && count != 0)        $error("ASSERT empty but count!=0");
    if (full && count != DEPTH)     $error("ASSERT full but count!=DEPTH");
    if (wr_ptr !== (wr_ptr & (DEPTH-1))) $error("ASSERT wr_ptr bound");
  end
`endif
endmodule
