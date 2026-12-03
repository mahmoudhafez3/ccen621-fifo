"""Golden model of fifo8_core / tt_um_ccen621_fifo (see src/fifo8_core.v header for the contract)."""
from tbkit import RefModel


class FifoModel(RefModel):
    def __init__(self, depth=4):
        self.depth = depth
        self.reset()

    def reset(self):
        self.q = []
        self.dout = 0
        self.valid = 0
        self.err = 0

    def step(self, inp):
        """inp: dict din, wr, rd, clr. Returns expected outputs after the clock edge."""
        full = len(self.q) == self.depth
        empty = len(self.q) == 0
        rd_ok = inp["rd"] and not empty
        wr_ok = inp["wr"] and (not full or rd_ok)
        overflow = inp["wr"] and full and not inp["rd"]
        underflow = inp["rd"] and empty
        self.valid = 1 if rd_ok else 0
        if rd_ok:
            self.dout = self.q.pop(0)
        if wr_ok:
            self.q.append(inp["din"] & 0xFF)
        if overflow or underflow:
            self.err = 1
        elif inp["clr"]:
            self.err = 0
        n = len(self.q)
        return dict(dout=self.dout, valid=self.valid, err=self.err,
                    full=int(n == self.depth), empty=int(n == 0),
                    almost_full=int(n >= self.depth - 1), count=n)
