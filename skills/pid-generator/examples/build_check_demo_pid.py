# -*- coding: utf-8 -*-
"""Test drawing for pid_check.py: a small P&ID with deliberate mistakes.

A separator with a level-controlled transfer pump, a relief valve and a
nitrogen blanket. Six faults are drawn on purpose, so the checker has
something to find:

  1. pump suction without a block valve            (PU-01)
  2. pump discharge without a check valve          (PU-02)
  3. control valve without block valves or bypass  (VL-05)
  4. relief valve inlet valve not locked open      (PR-03)
  5. nitrogen tie-in without a check valve         (UT-01)
  6. the same tag PI-0203 on two instruments       (ID-02)

    python3 build_check_demo_pid.py

Writes check-demo-pid.pdf (and .svg/.png). Data are illustrative.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from pid_sheet import (PIDSheet, Valve, ControlValve, Gap, Turn, Tap)  # noqa: E402

d = PIDSheet("Test sheet for the P&ID check: separator and transfer pump",
             "40-DD-02-PR-PID-0001", rev="A", sheet="1 of 1",
             project="Check demo", client="Sample client", company="ACME Process Engineering",
             unit="40 test", status="IFR")
d.revision("A", "2026-12-04", "Issued for review", "AB", "MT", "")
d.ref_drawing("P&ID symbols and legend", "10-00-00-PR-PID-1001")
d.utility_pid("NIT", "40-DD-06-PR-PID-0002")

v = d.vessel_v(520, 300, 120, 300, "40-V-0201", levels={"HLL": 0.7, "NLL": 0.5, "LLL": 0.3})
d.callout("40-V-0201", "Separator", [("DES PRESS", "10 barg"), ("DES TEMP", "120 degC"),
                                     ("SIZE", "1500 ID x 4000 T/T mm")], x=360)
feed_n = d.nozzle(v, "left", 0.3, kind="inlet", size='4"', label="N1")
gas_n = d.nozzle(v, "top", 0.7, kind="outlet", size='3"', label="N2")
psv_n = d.nozzle(v, "top", 0.3, kind="process", size='2"', label="N3")
n2_n = d.nozzle(v, "right", 0.12, kind="process", size='1"', label="N4")
lt_n = d.nozzle(v, "right", 0.45, kind="instrument", size='2"', label="N5")
out_n = d.nozzle(v, "bottom", 0.5, kind="outlet", size='4"', label="N6")

# feed from the left
fin = d.offpage((40, feed_n[1]), "right", "FEED", "40-DD-01-PR-PID-0003", incoming=True)
r = d.run(fin, "right", [Gap(120), Valve("gate"), Gap(60), Tap("PI", "0203", side=1, dist=40)],
          tag='4"-P-40201-A1-N', arrow=False, tail=40)
d.pipe(r.end, feed_n)

# gas to the right edge
rg = d.run(gas_n, "up", [Gap(40), Turn("right"), Gap(80), Valve("gate")],
           tag='3"-P-40202-A1-N', arrow=False, tail=600)
d.offpage(rg.end, "right", "FLARE KO DRUM", "40-DD-02-PR-PID-0004")

# (4) relief valve: inlet gate valve not locked open
rp = d.run(psv_n, "up", [Valve("gate")], arrow=False, tail=6, gap=10)
ps = d.psv(rp.end, "PSV-0201", "10 barg", '1"D2"', "BLOCKED OUTLET", outlet="left",
           inlet_valve=False, outlet_valve=False, tail=200)
d.offpage(ps["end"], "left", "FLARE", "40-DD-02-PR-PID-0004")

# (5) nitrogen blanket: block valve only, no check valve
n2 = d.offpage((1140, n2_n[1]), "left", "NIT", utility=True, incoming=True)
rn = d.run(n2, "left", [Gap(60), Valve("globe")], tag='1"-NIT-40210-A1-N', minor=True,
           arrow=False, tail=40)
d.pipe(rn.end, n2_n, minor=True)

# level loop
lt = d.instrument_on(lt_n, "LT", "0201", "right", dist=60)
lic = d.balloon(lt["cx"] + 90, lt["cy"], "LIC", "0201", loc="central", kind="dcs")
d.sig(lt, lic)

# (1) pump suction without block valve
pmp = d.pump_c(700, 900, "40-P-0201", tag_pos="side")
rs = d.run(out_n, "down", [Gap(120)], tag='4"-P-40203-A1-N', arrow=False, tail=10)
d.pipe(rs.end, pmp["suction"])

# (2) discharge without check valve, (3) control valve without blocks or bypass,
# (6) PI-0203 used again on the discharge
rd = d.run(pmp["discharge"], "up",
           [Gap(30), Tap("PI", "0203", side=1, dist=40), Gap(20), Valve("gate"), Gap(40),
            Turn("right"), Gap(120), ControlValve("LV-0201", "FC"), Gap(80)],
           tag='3"-P-40204-A1-N', arrow=False, tail=260)
d.offpage(rd.end, "right", "STORAGE", "40-DD-02-PR-PID-0005")
d.sig(lic, rd.points["LV-0201"])

d.save(os.path.join(HERE, "check-demo-pid.svg"))
