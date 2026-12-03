<!---
Datasheet text for the CCEN 621/785 FIFO track project (tt_um_ccen621_fifo).
--->

## How it works

The design is a synchronous FIFO, 8 bits wide and 4 entries deep, with a registered output and a sticky error flag.
All behaviour is evaluated at the rising edge of `clk` (the Tiny Tapeout design clock, 50 MHz nominal, 20 ns period).

* Write: with `write` (uio[3]) high at a clock edge, `ui[7:0]` is stored if the FIFO is not full (or if a read is accepted in the same cycle).
* Read: with `read` (uio[4]) high at a clock edge and the FIFO not empty, the oldest byte is copied to `uo[7:0]` and `valid` (uio[2]) is high for exactly one cycle. `uo[7:0]` holds its last value when no read is accepted.
* Overflow (write while full, without a read) drops the write and sets the sticky `error` flag (uio[6]). Underflow (read while empty) is ignored and also sets `error`.
* `clear_err` (uio[5]) clears `error`; an overflow or underflow in the same cycle keeps it set.
* `full` (uio[0]) is high at 4 entries, `empty` (uio[1]) at 0 entries, `almost_full` (uio[7]) at 3 or 4 entries.
* `rst_n` low resets the pointers, the count, the output register, `valid` and `error`.

Pin map (matches `info.yaml`, `uio_oe = 8'hC7`):

| Pin | Name | Direction | Meaning |
|---|---|---|---|
| ui[7:0] | DIN7..DIN0 | input | write data |
| uo[7:0] | DOUT7..DOUT0 | output | registered read data |
| uio[0] | full | output | FIFO holds 4 entries |
| uio[1] | empty | output | FIFO holds 0 entries |
| uio[2] | valid | output | a read was accepted in the previous cycle |
| uio[3] | write | input | write request |
| uio[4] | read | input | read request |
| uio[5] | clear_err | input | clear the sticky error flag |
| uio[6] | error | output | overflow or underflow happened since the last clear |
| uio[7] | almost_full | output | 3 or 4 entries |

## How to test

Hardware or testbench procedure (one action per clock cycle, `ena` = 1):

1. Hold `rst_n` low for a few cycles, then release it. Expect `uo` = 0x00, `empty` = 1, all other status bits 0.
2. Put 0xA5 on `ui`, set `write` = 1 for one cycle, then 0x80 on `ui` with `write` = 1 for one more cycle. `empty` goes low.
3. Set `read` = 1 for one cycle: one cycle later `uo` = 0xA5 and `valid` = 1. Set `read` = 1 again: `uo` = 0x80 and `valid` = 1. After that `empty` is 1 again.
4. To see the error flag, read once more while empty (`error` goes high), then pulse `clear_err` for one cycle with no read or write (`error` goes low).
5. To see `full`/`almost_full`, write four bytes without reading, then write a fifth byte: `almost_full` and `full` are high and `error` is set.

Simulation: `cd test && make -B` (RTL, cocotb with Icarus) and `make -B GATES=yes` (gate level, needs the hardened netlist).
The cocotb tests compare every cycle with a reference model and check `uio_oe == 0xC7`, so the host-driven pins uio[3], uio[4], uio[5] are never driven by the design.

## External hardware

None is required. For bring-up a host (microcontroller of the Tiny Tapeout demo board, or a logic analyser plus switches) drives `ui[7:0]` and the three control inputs uio[3], uio[4], uio[5]; LEDs on `uo[7:0]` and uio[0], uio[1], uio[2], uio[6], uio[7] show the result.
