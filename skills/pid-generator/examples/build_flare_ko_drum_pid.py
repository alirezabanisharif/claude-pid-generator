# -*- coding: utf-8 -*-
"""Example P&ID: hydrocarbon flare knock-out drum with two flare pumps.

Modelled on a typical refinery flare KO drum sheet (horizontal drum, 2 x 100 %
centrifugal pumps on level control, low-low level trip, shut-down valve on
the drum outlet) and developed with the rules in references/pid-rules.md:
equipment callouts top/bottom, line tags once per line,
pump suction/discharge typicals, CSO/FP valves, closed drains, interlocks.

The same script draws both levels of the document:

    python3 build_flare_ko_drum_pid.py             # detailed (engineering, IFD)
    python3 build_flare_ko_drum_pid.py conceptual  # conceptual (on the PFD, IFR)

Data are illustrative.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from pid_sheet import (PIDSheet, Valve, Check, OnOffValve, Reducer, Strainer, Tap,  # noqa: E402
                       Drain, Tee, Gap, Turn, Label, pump_suction, pump_discharge)

DETAIL = sys.argv[1] if len(sys.argv) > 1 else "detailed"
CONCEPT = DETAIL == "conceptual"
d = PIDSheet("Flare network: HC flare knock-out drum and flare pumps",
             "30-DD-01-PR-PID-0001", rev="A" if CONCEPT else "B", sheet="3 of 5",
             project="Sulfur recovery unit", client="Sample refinery",
             company="ACME Process Engineering", unit="30 flare",
             status="IFR" if CONCEPT else "IFD", detail=DETAIL)
d.revision("A", "2026-11-20", "Issued for review", "AB", "MT", "")
if not CONCEPT:
    d.revision("B", "2026-12-01", "Issued for design", "AB", "MT", "JG")
d.ref_drawing("P&ID symbols and legend", "30-00-00-PR-PID-1001")
d.ref_drawing("UFD flare (unit 30)", "30-DD-01-PR-UFD-0001")
d.utility_pid("LPS", "30-DD-06-PR-PID-0001")
if not CONCEPT:
    d.utility_pid("HCD", "30-DD-05-PR-PID-0001")
d.general_note("Instrument and piping special item tags read 30-XXXX-XXX.")
if not CONCEPT:
    n_hcd = d.note("All hydrocarbon drains go to the closed HC drain system.")
n_lvl = d.note("At level H the duty pump starts, at HH the standby pump starts; "
               "both stop at level L.")
n_sdv = d.note("Low-low level in the drum closes SDV-0110 and stops both pumps "
               "(interlock I-0104, see cause and effect chart).")

# ------------------------------------------------------------------ drum
v = d.vessel_h(400, 320, 520, 120, "30-D-0004",
               levels={"HHLL": 0.86, "HLL": 0.72, "NLL": 0.45, "LLL": 0.25, "LLLL": 0.14})
d.equipment["30-D-0004"]["relief"] = "open to the flare header (no block valve upstream)"
d.callout("30-D-0004", "HC flare KO drum",
          [("DES PRESS", "7 barg / FV"), ("DES TEMP", "250 degC"),
           ("SIZE", "3000 ID x 9400 T/T mm"), ("TRIM", "TR-FLG-00927-A12NR-PT")],
          x=640)

inlet = d.nozzle(v, "top", 0.16, kind="inlet", size='26"', label="N1")
lps_n = d.nozzle(v, "left", 0.22, kind="process", size='2"', label="N2", length=30)
lt1 = d.nozzle(v, "top", 0.33, kind="instrument", size='3"', label="N3")
lt2 = d.nozzle(v, "top", 0.45, kind="instrument", size='3"', label="N4")
if not CONCEPT:      # vents, drains and manways are detail (rulebook section 14)
    vent = d.nozzle(v, "top", 0.57, kind="vent", size='3"', label="V")
    mh = d.nozzle(v, "top", 0.70, kind="manway", size='24"', label="MH")
gas = d.nozzle(v, "top", 0.86, kind="outlet", size='30"', label="N5")
lg_n = d.nozzle(v, "right", 0.5, kind="instrument", size='2"', label="LG")
tt_n = d.nozzle(v, "left", 0.5, kind="instrument", size='1 1/2"', label="TW")
out = d.nozzle(v, "bottom", 0.50, kind="outlet", size='6"', label="N6")
if not CONCEPT:
    drn = d.nozzle(v, "bottom", 0.82, kind="drain", size='3"', label="D1")

# flare header in (left edge), with the full-bore locked-open valve
hdr = d.offpage((40, 250), "right", "FLARE HEADER", "30-DD-01-PR-PID-0001 SH 1", incoming=True)
r_in = d.run(hdr, "right", [Gap(150), Valve("gate", pos="LO", fp=True)],
             tag='26"-FLG-00907-A12NR-PT', arrow=False, tail=40)
d.pipe(r_in.end, inlet)

# LP steam for steam-out: block, bleed and check valve at the utility tie-in (UT-01)
lps = d.offpage((40, lps_n[1]), "right", "LPS", utility=True, incoming=True)
r_lps = d.run(lps, "right", [Gap(130), Valve("gate"), Drain(side=1), Check()],
              tag='2"-LPS-00616-A62NR-E', minor=True, arrow=False, tail=20)
d.pipe(r_lps.end, lps_n, minor=True)

# vapour to the flare stack (right edge), PT on the line
r_gas = d.run(gas, "up", [Gap(30), Turn("right"), Gap(30), Tap("PT", "0110", side=1, dist=44)],
              tag='30"-FLG-00916-A12NR-PT', arrow=False, tail=250)
d.offpage(r_gas.end, "right", "FLARE STACK", "30-DD-01-PR-PID-0004")
pt110 = r_gas.points["PT-0110"]

# instruments on the drum
# Each transmitter feeds its DCS / SIS function directly above it; the logic
# blocks sit beside them on the same row, so every signal is short and straight.
ROW = 176
lt110 = d.instrument_on(lt1, "LT", "0110", "up", dist=56, extra="RADAR")
lt111 = d.instrument_on(lt2, "LT", "0111", "up", dist=56, extra="RADAR")
li110 = d.balloon(lt110["cx"], ROW, "LI", "0110", loc="central", kind="dcs", extra="H/HH/L",
                  extra_pos="left")
lsll = d.balloon(lt111["cx"], ROW, "LSLL", "0111", loc="central", kind="sis")
sd = d.interlock(lt111["cx"] + 80, ROW, "I-0104")
d.sig(lt110, li110)
d.sig(lt111, lsll)
d.sig(lsll, sd)
d.instrument_on(lg_n, "LG", "0110", "right", dist=50, extra="A/B")
tt = d.instrument_on(tt_n, "TT", "0110", "left", dist=50)
ti = d.balloon(tt["cx"] - 70, tt["cy"], "TI", "0110", loc="central", kind="dcs", extra="H")
d.sig(tt, ti)
d.sig(pt110, d.balloon(pt110["cx"], ROW, "PI", "0110", loc="central", kind="dcs"))
if not CONCEPT:
    r_v = d.run(vent, "up", [Valve("gate")], minor=True, arrow=False, tail=10, gap=8)
    d._ln(r_v.end[0] - 5, r_v.end[1] + 3, r_v.end[0] + 5, r_v.end[1] + 3)
    d._ln(r_v.end[0] - 5, r_v.end[1], r_v.end[0] + 5, r_v.end[1], w=2.4)

    # drum drain to the closed HC drain, car-sealed closed
    r_d = d.run(drn, "down", [Valve("gate", pos="CSC", label_side=-1), Gap(110)],
                tag='3"-HCD-00518-A13SR-UG', minor=True, tail=20, tag_side=-1)
    d.offpage(r_d.end, "down", "HCD", utility=True)
    d.note_at(r_d.end[0] + 18, r_d.end[1] + 24, n_hcd)

# drum outlet: shut-down valve, then the 6" suction header to both pumps
r_out = d.run(out, "down",
              [OnOffValve("SDV-0110", "FC", actuator=1), Gap(50), Turn("left"), Gap(10),
               Tee("tB", dot=True), Gap(250), Tee("tA", dot=True)],
              tag='6"-FLL-00911-A12NR-E', arrow=False)
sdv = r_out.points["SDV-0110"]
d.note_at(sdv[0] - 30, sdv[1] + 4, n_sdv, anchor="end")
# the interlock is repeated beside the valve it closes (same tag = same function)
sd_sdv = d.interlock(sdv[0] + 92, sdv[1], "I-0104")
d.sig(sd_sdv, sdv)

# ------------------------------------------------------------------ pumps
pa = d.pump_c(480, 900, "30-P-0004A", tag_pos="side")
pb = d.pump_c(760, 900, "30-P-0004B", tag_pos="side")
dis = {}
for eq, tee, sfx, seq_s, seq_d in ((pa, "tA", "A", "00912", "00913"),
                                   (pb, "tB", "B", "00914", "00915")):
    s = d.run(r_out.points[tee], "down",
              pump_suction(f"STR-0007{sfx}", reducer='4"x3"', pi_loop=f"0112{sfx}"),
              tag=f'4"-FLL-{seq_s}-A12NR-E', arrow=False, tail=20)
    d.pipe(s.end, eq["suction"])
    items = pump_discharge('2"x3"', pi_loop=f"0113{sfx}", tag_after=f'3"-FLL-{seq_d}-A12NR-E')
    if sfx == "B":     # B carries the common discharge header to the right edge
        items += [Gap(4), Tee("j", dot=True, tag='4"-FLL-00917-A12NR-E'), Gap(30),
                  Turn("right"), Gap(30)]
    dis[sfx] = d.run(eq["discharge"], "up", items, arrow=False, tail=400 if sfx == "B" else 6,
                     tag_side=-1 if sfx == "B" else 1)
    d.pump_vent_drain(eq, to="HCD", tail=10)
d.pipe(dis["A"].end, dis["B"].points["j"], start="up", end="left", arrow=False)
d.offpage(dis["B"].end, "right", "SLOP TANK", "30-DD-05-PR-PID-0002")
d.callout("30-P-0004A", "Flare pumps 30-P-0004A/B",
          [("SPARING", "2 x 100%"), ("CAPACITY", "22 m3/h"), ("DIFF PRESS", "1.8 bar"),
           ("DENSITY", "600/1000 kg/m3")], where="bottom", x=1040)
d.equipment["30-P-0004B"]["callout"] = d.equipment["30-P-0004A"]["callout"]

# ------------------------------------------------------------------ pump control
# Level logic UY-0101 (start/stop on H, HH, L) sits between the pumps, with
# LI-0110 repeated below it. The low-low trip I-0104 acts on each motor itself,
# not through UY-0101: the trip must work when the BPCS has failed.
uy = d.balloon(620, 1026, "UY", "0101", loc="central", kind="plc")
li_ref = d.balloon(620, 1088, "LI", "0110", loc="central", kind="dcs")
d.sig(li_ref, uy)
d.note_at(uy["cx"] + 24, uy["cy"] + 30, n_lvl)
for eq in (pa, pb):
    mx, my = eq["motor"]
    d.sig(uy, (mx, my))
    d.sig(d.interlock(mx - 122, my + 16, "I-0104"), (mx, my))

d.save(os.path.join(HERE, "flare-ko-drum-pid-conceptual.svg" if CONCEPT
                    else "flare-ko-drum-pid.svg"))
