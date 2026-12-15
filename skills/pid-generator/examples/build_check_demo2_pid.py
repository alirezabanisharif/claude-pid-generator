# -*- coding: utf-8 -*-
"""Second test drawing for pid_check.py: the v1.6 rules.

A condensate tank with a steam coil, a transfer pump, a water cooler and a
trip valve, plus a vent-gas knock-out drum ahead of a blower. Seven faults
are drawn on purpose:

  1. tank level alarms L/LL only: no high alarm or high-high switch  (VS-10)
  2. LL alarm on LT-0301 with no trip or action                      (IN-09)
  3. steam trap without isolation valves                             (UT-06)
  4. cooling-water side of E-0301 can be blocked in, no thermal relief (HX-04)
  5. bypass around trip valve XV-0301 not locked closed              (VL-10)
  6. blower K-0301 has no trip from the knock-out drum high-high level (PU-10)
  7. knock-out drum V-0302 without pressure indication               (VS-09)

    python3 build_check_demo2_pid.py

Writes check-demo2-pid.pdf (and .svg/.png). Data are illustrative.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from pid_sheet import (PIDSheet, Valve, Check, OnOffValve, Strainer, SteamTrap, Gap, Turn,  # noqa: E402
                       Tap, Tee, Drain)

d = PIDSheet("Test sheet 2 for the P&ID check: condensate tank, cooler and vent gas blower",
             "50-DD-03-PR-PID-0001", rev="A", sheet="1 of 1",
             project="Check demo", client="Sample client", company="ACME Process Engineering",
             unit="50 test", status="IFR")
d.revision("A", "2026-12-15", "Issued for review", "AB", "MT", "")
d.ref_drawing("P&ID symbols and legend", "10-00-00-PR-PID-1001")
for u in ("LPS", "LPC", "CWS", "CWR"):
    d.utility_pid(u, "50-DD-06-PR-PID-0002")

# ---------------------------------------------------------------- condensate tank
tk = d.tank(200, 400, 170, 250, "50-TK-0301", levels={"HLL": 0.8, "NLL": 0.55, "LLL": 0.2})
d.callout("50-TK-0301", "Condensate tank", [("DES PRESS", "ATM"), ("DES TEMP", "110 degC"),
                                           ("SIZE", "3000 ID x 4500 H mm")], x=120)
in_n = d.nozzle(tk, "top", 0.3, kind="inlet", size='3"', label="N1")
vent_n = d.nozzle(tk, "top", 0.75, kind="vent", size='3"', label="N2")
coil_in = d.nozzle(tk, "left", 0.72, kind="process", size='1"', label="N3")
coil_out = d.nozzle(tk, "left", 0.9, kind="process", size='1"', label="N4")
lt_n = d.nozzle(tk, "right", 0.35, kind="instrument", size='2"', label="N5")
ls_n = d.nozzle(tk, "right", 0.88, kind="instrument", size='2"', label="N6")
out_n = d.nozzle(tk, "bottom", 0.5, kind="outlet", size='4"', label="N7")
dr_n = d.nozzle(tk, "bottom", 0.15, kind="drain", size='2"', label="N8")

fin = d.offpage((40, 300), "right", "UNIT 40", "40-DD-02-PR-PID-0004", incoming=True)
r = d.run(fin, "right", [Gap(40), Valve("gate"), Gap(40)], tag='3"-C-50301-A1-N', arrow=False,
          tail=10)
d.pipe(r.end, in_n)
rv = d.run(vent_n, "up", [Gap(20)], arrow=False, tail=10)
d.t(rv.end[0] + 6, rv.end[1] + 2, "TO ATM", size=8.5)
d.run(dr_n, "down", [Gap(10), Valve("gate"), Gap(8)], arrow=False, tail=4, minor=True)

# (3) steam coil: trap without isolation valves
ls_in = d.offpage((40, coil_in[1]), "right", "LPS", utility=True, incoming=True)
rs = d.run(ls_in, "right", [Gap(30), Valve("globe")], tag='1"-LPS-50310-B1-H', minor=True,
           arrow=False, tail=10)
d.pipe(rs.end, coil_in, minor=True)
rc = d.run(coil_out, "left", [Gap(30), SteamTrap(), Gap(20)], tag='1"-LPC-50311-B1-H',
           minor=True, arrow=False, tail=30)
d.offpage(rc.end, "left", "LPC", utility=True)

# (1) + (2) level transmitter with L/LL alarms and no action
lt = d.instrument_on(lt_n, "LT", "0301", "right", dist=60, extra="L / LL")
# low-low switch: interlock trips the pump and the trip valve
ls = d.instrument_on(ls_n, "LSLL", "0302", "right", dist=60)
il = d.interlock(ls["cx"] + 110, ls["cy"], "I-0301")
d.sig(ls, il)

# ---------------------------------------------------------------- transfer pump and cooler
pmp = d.pump_c(470, 860, "50-P-0301", tag_pos="side")
ro = d.run(out_n, "down", [Gap(40), Valve("gate"), Gap(10), Strainer()], tag='4"-C-50302-A1-N',
           arrow=False, tail=20)
d.pipe(ro.end, pmp["suction"])
d.sig(il, pmp["motor"])

ex = d.hx_st(640, 720, 200, "50-E-0301", h=44)
d.callout("50-E-0301", "Condensate cooler", [("DUTY", "450 kW"), ("SHELL", "CW")], x=600)
t_in = d.nozzle(ex, "left", 0.5, kind="inlet", size='3"', label="N1")
t_out = d.nozzle(ex, "right", 0.5, kind="outlet", size='3"', label="N2")
s_in = d.nozzle(ex, "bottom", 0.25, kind="inlet", size='4"', label="N3")
s_out = d.nozzle(ex, "top", 0.75, kind="outlet", size='4"', label="N4")

rd = d.run(pmp["discharge"], "up", [Gap(20), Tap("PI", "0303", side=-1, dist=40), Gap(10), Check(),
                                     Gap(10), Valve("gate"), Gap(20), Turn("right")],
           tag='3"-C-50303-A1-N', arrow=False, tail=10)
d.pipe(rd.end, t_in)

# (5) trip valve with a plain gate bypass
rt = d.run(t_out, "right", [Gap(30), Tee("BP1"), Gap(40), OnOffValve("XV-0301", "FC"), Gap(40),
                            Tee("BP2"), Gap(30)], tag='3"-C-50304-A1-N', arrow=False, tail=30)
d.offpage(rt.end, "right", "UNIT 60", "60-DD-01-PR-PID-0001")
rb = d.run(rt.points["BP1"], "down", [Gap(30), Turn("right"), Gap(30), Valve("gate"), Gap(30)],
           arrow=False, tail=4, minor=True)
d.pipe(rb.end, rt.points["BP2"], minor=True)
d.sig(il, rt.points["XV-0301"])

# (4) cooling water with block valves both sides, no thermal relief
cws = d.offpage((560, 960), "right", "CWS", utility=True, incoming=True)
rw = d.run(cws, "right", [Gap(30), Valve("gate")], tag='4"-CWS-50320-A1-N', arrow=False,
           tail=10)
d.pipe(rw.end, s_in)
rr = d.run(s_out, "up", [Gap(20), Valve("gate"), Gap(10), Turn("right"), Gap(30)],
           tag='4"-CWR-50321-A1-N', arrow=False, tail=10)
d.offpage(rr.end, "right", "CWR", utility=True)

# ---------------------------------------------------------------- vent gas KO drum and blower
v = d.vessel_v(820, 230, 100, 220, "50-V-0302", levels={"HLL": 0.45, "LLL": 0.15}, tag_pos="inside")
d.callout("50-V-0302", "Vent gas KO drum", [("DES PRESS", "3.5 barg"), ("DES TEMP", "80 degC")],
          x=700)
g_in = d.nozzle(v, "left", 0.4, kind="inlet", size='6"', label="N1")
g_out = d.nozzle(v, "top", 0.7, kind="outlet", size='6"', label="N2")
psv_n = d.nozzle(v, "top", 0.25, kind="psv", size='2"', label="N3")
lt3_n = d.nozzle(v, "right", 0.8, kind="instrument", size='2"', label="N4")
vd_n = d.nozzle(v, "bottom", 0.5, kind="drain", size='2"', label="N5")

gin = d.offpage((470, g_in[1]), "right", "VENT GAS", "40-DD-02-PR-PID-0004", incoming=True)
rg = d.run(gin, "right", [Gap(20), Valve("butterfly"), Gap(20)], tag='6"-VG-50330-A1-N',
           arrow=False, tail=10)
d.pipe(rg.end, g_in)

# (6) blower with no trip from the drum
bx, by = 1080, 180
d.compressor(bx, by, flow="right", driver="M")
d.t(bx, by - 46, "50-K-0301", size=10.5, anchor="middle", weight="bold")
rgo = d.run(g_out, "up", [Gap(20), Valve("butterfly"), Gap(10)], tag='6"-VG-50331-A1-N',
            arrow=False, tail=4)
d.pipe(rgo.end, (bx - 27, by))
rbo = d.run((bx + 27, by), "right", [Gap(16), Turn("down"), Gap(30)], tag='6"-VG-50332-A1-N',
            arrow=False, tail=4)
d.offpage(rbo.end, "down", "OXIDISER", "70-DD-01-PR-PID-0001")

ps = d.psv(psv_n, "PSV-0302", "3.5 barg", '1"D2"', "FIRE", outlet="left", outlet_valve=False,
           tail=40, inlet_tag='2"-VG-50333-A1-N', outlet_tag='3"-VG-50334-A1-N')
d.t(ps["end"][0] - 4, ps["end"][1] + 3, "TO ATM", size=8.5, anchor="end")
d.instrument_on(lt3_n, "LT", "0303", "right", dist=60, extra="H")
rvd = d.run(vd_n, "down", [Gap(10), Valve("gate"), Gap(10)], arrow=False, tail=4, minor=True)
d.t(rvd.end[0] + 6, rvd.end[1] + 4, "TO OD", size=8.5)

d.save(os.path.join(HERE, "check-demo2-pid.svg"))
