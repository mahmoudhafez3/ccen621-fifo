# SPDX-License-Identifier: Apache-2.0
# CCEN 621/785 FIFO track: cocotb tests (reference-model scoreboard, directed + seeded random,
# assertions, functional coverage).  Pattern from tbkit, reused unchanged by Project 6.
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge

from tbkit import (GATES, Coverage, Scoreboard, apply_reset, make_rng, sig_int, start_clock)
from fifo_model import FifoModel

OE_EXPECT = 0xC7
HOST_PIN_MASK = 0x38          # uio[3]=write uio[4]=read uio[5]=clear_err: the only pins the host drives

COV = Coverage([
    "empty_to_nonempty", "full_to_nonfull", "overflow_req", "underflow_req",
    "simul_rw_mid", "simul_rw_full", "simul_rw_empty", "almost_full_at_3", "almost_full_at_4",
    "wrap_write_ptr", "wrap_read_ptr", "err_set", "err_clear", "reset_under_load",
    "data_0x80", "data_0xFF", "walking_one", "walking_zero", "random_100plus",
])


def make_env(dut):
    model = FifoModel()
    state = {"prev": None, "wr_total": 0, "rd_total": 0}

    def drive(inp):
        dut.ui_in.value = inp["din"] & 0xFF
        dut.uio_in.value = (inp["wr"] << 3) | (inp["rd"] << 4) | (inp["clr"] << 5)

    def sample():
        u = sig_int(dut.uio_out)
        assert u is not None, "uio_out has X/Z"
        d = sig_int(dut.uo_out)
        assert d is not None, "uo_out has X/Z"
        oe = sig_int(dut.uio_oe)
        assert oe == OE_EXPECT, f"uio_oe={oe} expected {OE_EXPECT:#x}"
        assert (oe & HOST_PIN_MASK) == 0, "host-driven pins must have OE=0 (no contention)"
        out = dict(dout=d, full=u & 1, empty=(u >> 1) & 1, valid=(u >> 2) & 1,
                   err=(u >> 6) & 1, almost_full=(u >> 7) & 1)
        assert (u >> 3) & 7 == 0, "uio_out[5:3] (host-driven pins) must be driven 0"
        if not GATES:
            out["count"] = sig_int(dut.user_project.u_fifo.count)
        else:
            out["count"] = None
        return out

    def invariants(got, exp):
        if got["count"] is not None:
            assert 0 <= got["count"] <= 4, "count out of range"
        assert not (got["full"] and got["empty"]), "full and empty both set"
        if got["empty"]:
            assert got["count"] in (0, None)
        if got["full"]:
            assert got["count"] in (4, None)
        assert got["almost_full"] == (1 if got["full"] or exp["count"] == 3 else 0)

    def on_step(inp, exp):
        p = state["prev"]
        n = exp["count"]
        if p is not None:
            if p["count"] == 0 and n > 0: COV.hit("empty_to_nonempty")
            if p["count"] == 4 and n < 4: COV.hit("full_to_nonfull")
            if inp["wr"] and p["count"] == 4 and not inp["rd"]: COV.hit("overflow_req")
            if inp["rd"] and p["count"] == 0: COV.hit("underflow_req")
            if inp["wr"] and inp["rd"]:
                if p["count"] == 4: COV.hit("simul_rw_full")
                elif p["count"] == 0: COV.hit("simul_rw_empty")
                else: COV.hit("simul_rw_mid")
            if p["err"] and not exp["err"]: COV.hit("err_clear")
            if not p["err"] and exp["err"]: COV.hit("err_set")
        if n == 3: COV.hit("almost_full_at_3")
        if n == 4: COV.hit("almost_full_at_4")
        if inp["wr"] and exp["count"] >= 0:
            state["wr_total"] += 1
            if state["wr_total"] % 4 == 0 and state["wr_total"] > 0: COV.hit("wrap_write_ptr")
        if exp["valid"]:
            state["rd_total"] += 1
            if state["rd_total"] % 4 == 0: COV.hit("wrap_read_ptr")
        state["prev"] = dict(exp)

    sb = Scoreboard(dut, model, drive, sample, invariants, on_step)
    return model, sb, state


IDLE = dict(din=0, wr=0, rd=0, clr=0)


async def setup(dut, label):
    await start_clock(dut)
    await apply_reset(dut, {"ui_in": 0, "uio_in": 0})
    model, sb, state = make_env(dut)
    state["prev"] = dict(model.step(IDLE))  # model sits in reset-state; DUT is idle at this edge
    await sb.cycle(IDLE)
    dut._log.info(f"== {label} ==")
    return model, sb, state


def w(d): return dict(din=d, wr=1, rd=0, clr=0)
def r(): return dict(din=0, wr=0, rd=1, clr=0)
def wr(d): return dict(din=d, wr=1, rd=1, clr=0)
def clr(): return dict(din=0, wr=0, rd=0, clr=1)


@cocotb.test()
async def test_reset_values(dut):
    await start_clock(dut)
    dut.ena.value = 1; dut.ui_in.value = 0; dut.uio_in.value = 0; dut.rst_n.value = 0
    await ClockCycles(dut.clk, 4)
    await FallingEdge(dut.clk)
    assert sig_int(dut.uo_out) == 0
    u = sig_int(dut.uio_out)
    assert u == 0b00000010, f"reset uio_out={u:#04x}, expected empty only"
    assert sig_int(dut.uio_oe) == OE_EXPECT


@cocotb.test()
async def test_fill_drain_wrap(dut):
    m, sb, _ = await setup(dut, "fill/drain/wrap")
    d = 0x11
    for lap in range(6):
        for i in range(4):
            await sb.cycle(w((d := (d + 0x37) & 0xFF)))
        await sb.cycle(IDLE)
        for i in range(4):
            await sb.cycle(r())
        await sb.cycle(IDLE)
    # staggered occupancy 1..3 so pointers run offset
    for k in range(20):
        await sb.cycle(w(k * 7 & 0xFF)); await sb.cycle(w(k * 5 & 0xFF)); await sb.cycle(r()); await sb.cycle(r())


@cocotb.test()
async def test_overflow_underflow_sticky(dut):
    m, sb, _ = await setup(dut, "over/underrun")
    await sb.cycle(r())                     # underflow on empty
    assert m.err == 1
    await sb.cycle(IDLE); await sb.cycle(IDLE)   # sticky
    await sb.cycle(clr())
    assert m.err == 0
    for v in (1, 2, 3, 4): await sb.cycle(w(v))
    await sb.cycle(w(0xEE))                 # overflow: dropped
    assert m.err == 1 and len(m.q) == 4
    await sb.cycle(clr())                   # clear works with full FIFO
    await sb.cycle(w(0xEF))                 # overflow again; same-cycle clr wins below
    await sb.cycle(dict(din=0xAA, wr=1, rd=0, clr=1))   # overflow + clear same cycle: err stays 1
    assert m.err == 1
    for _ in range(4): await sb.cycle(r())  # data must be 1,2,3,4 (overflow writes dropped)
    await sb.cycle(dict(din=0, wr=0, rd=1, clr=1))      # underflow + clr same cycle: stays 1
    assert m.err == 1


@cocotb.test()
async def test_simultaneous_rw(dut):
    m, sb, _ = await setup(dut, "simultaneous R/W")
    await sb.cycle(wr(0x5A))               # empty: underflow, write accepted
    assert m.err == 1 and len(m.q) == 1
    await sb.cycle(clr())
    await sb.cycle(w(0x01)); await sb.cycle(wr(0x02)); await sb.cycle(wr(0x03))   # mid
    await sb.cycle(w(0x04)); await sb.cycle(w(0x05))
    assert len(m.q) == 4
    e = m.err
    await sb.cycle(wr(0x06))                # full: read frees slot, write accepted, no new error
    assert len(m.q) == 4 and m.err == e
    for _ in range(5): await sb.cycle(r())


@cocotb.test()
async def test_data_patterns(dut):
    m, sb, _ = await setup(dut, "data patterns")
    for v in (0x80, 0xFF, 0x00, 0x7F, 0xA5, 0x5A):
        await sb.cycle(w(v)); got = await sb.cycle(r())
        assert got["dout"] == v, f"{v:#x} -> {got['dout']:#x}"
        if v == 0x80: COV.hit("data_0x80")
        if v == 0xFF: COV.hit("data_0xFF")
    for b in range(8):                      # walking one then zero, 2 deep so storage is exercised
        v = 1 << b
        await sb.cycle(w(v)); got = await sb.cycle(r()); assert got["dout"] == v
    COV.hit("walking_one")
    for b in range(8):
        v = (~(1 << b)) & 0xFF
        await sb.cycle(w(v)); await sb.cycle(w(v ^ 0xFF))
        g1 = await sb.cycle(r()); g2 = await sb.cycle(r())
        assert (g1["dout"], g2["dout"]) == (v, v ^ 0xFF)
    COV.hit("walking_zero")
    # full-to-empty sweep with distinct bytes
    for v in (0x80, 0x01, 0xFF, 0x7F): await sb.cycle(w(v))
    outs = [(await sb.cycle(r()))["dout"] for _ in range(4)]
    assert outs == [0x80, 0x01, 0xFF, 0x7F]


@cocotb.test()
async def test_reset_under_load(dut):
    m, sb, state = await setup(dut, "reset under load")
    for v in (0xDE, 0xAD, 0xBE): await sb.cycle(w(v))
    await sb.cycle(r())
    await sb.cycle(w(1)); await sb.cycle(w(2)); await sb.cycle(w(3))   # overflow -> err
    assert m.err == 1 and len(m.q) == 4
    await FallingEdge(dut.clk)
    dut.rst_n.value = 0
    dut.uio_in.value = (1 << 3) | (1 << 4)       # hammer write+read during reset
    dut.ui_in.value = 0xFF
    await ClockCycles(dut.clk, 3)
    await FallingEdge(dut.clk)
    assert sig_int(dut.uo_out) == 0 and sig_int(dut.uio_out) == 0b10, "reset must clear everything"
    m.reset(); state["prev"] = dict(m.step(IDLE)) if False else None
    COV.hit("reset_under_load")
    dut.uio_in.value = 0; dut.ui_in.value = 0
    dut.rst_n.value = 1
    m2, sb2, st2 = make_env(dut)
    st2["prev"] = dict(m2.step(IDLE))
    await sb2.cycle(IDLE)
    await sb2.cycle(r())                          # must be empty again (underflow)
    assert m2.err == 1
    await sb2.cycle(clr())
    await sb2.cycle(w(0x42)); got = await sb2.cycle(r()); assert got["dout"] == 0x42


@cocotb.test()
async def test_random_seeded(dut):
    for salt in (1, 2, 3):                          # 3 independent seeded streams, >100 legal txns total
        m, sb, _ = await setup(dut, f"random stream {salt}")
        rng = make_rng(dut, salt)
        legal = 0
        for n in range(700):
            mode = rng.random()
            if mode < 0.05:
                inp = clr()
            else:
                inp = dict(din=rng.randrange(256), wr=int(rng.random() < 0.55),
                           rd=int(rng.random() < 0.5), clr=int(rng.random() < 0.03))
            if len(m.q) == 4 and inp["wr"] and not inp["rd"]:
                if rng.random() < 0.9: inp["wr"] = 0      # mostly legal, some overrun
            if len(m.q) == 0 and inp["rd"]:
                if rng.random() < 0.9: inp["rd"] = 0      # mostly legal, some underrun
            legal += int((inp["wr"] or inp["rd"]) and not (
                (len(m.q) == 4 and inp["wr"] and not inp["rd"]) or (len(m.q) == 0 and inp["rd"])))
            await sb.cycle(inp)
        dut._log.info(f"stream {salt}: {legal} legal transactions, {sb.checks} checks")
        assert legal >= 100
    COV.hit("random_100plus")


@cocotb.test()
async def test_zz_coverage_closure(dut):
    msg = COV.check_closure("coverage.json")
    dut._log.info(msg)
