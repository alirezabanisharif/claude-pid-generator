# -*- coding: utf-8 -*-
"""Example P&ID set: ethanol-water distillation column C-101, two sheets.

The P&ID version of the single-column PFD example of the companion PFD skill:

    Feed       10.0 t/h, 20 wt% ethanol, 25 degC, 3 barg
    Distillate 90 wt% ethanol, about 2.2 t/h
    Bottoms    0.1 wt% ethanol (stripped water), about 7.8 t/h
    Reflux     ratio 2.5 (mass); condenser 2.1 MW, reboiler 2.3 MW

One or two main items per sheet (rule DR-01), as on a real job:

    sheet 1  column C-101, reboiler E-102, bottoms pumps P-102A/B
    sheet 2  condenser E-101, reflux drum D-101, reflux pumps P-101A/B

Every line number is used once in the set: only the lines that run from one sheet to the
other (P-10101 overhead vapour, P-10110 reflux) are on both. Sheet 2
has 10102, 10103 and the numbers from 10140 on for itself.
Off-page connectors pair the two sheets (overhead vapour out of sheet 1 into
sheet 2, reflux back). Functions that act far from their transmitter are
repeated as reference bubbles beside the final element (DR-12).

    python3 build_ethanol_column_pid.py             # detailed (engineering, IFD)
    python3 build_ethanol_column_pid.py conceptual  # conceptual (on the PFD, IFR)

Data are illustrative.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from pid_sheet import (PIDSheet, Valve, Check, ControlValve, Tap, FlowElement,  # noqa: E402
                       SteamTrap, Drain, Tee, Gap, Turn, pump_suction, pump_discharge)

DETAIL = sys.argv[1] if len(sys.argv) > 1 else "detailed"
CONCEPT = DETAIL == "conceptual"
SFX = "-conceptual" if CONCEPT else ""
DWG1, DWG2 = "10-DD-01-PR-PID-0001", "10-DD-01-PR-PID-0002"
LEGEND = "10-00-00-PR-PID-1001"


def new_sheet(title, dwg, sheet):
    d = PIDSheet(title, dwg, rev="A" if CONCEPT else "B", sheet=sheet,
                 project="Ethanol recovery unit", client="Sample distillery",
                 company="ACME Process Engineering", unit="10 distillation",
                 status="IFR" if CONCEPT else "IFD", detail=DETAIL)
    d.revision("A", "2026-11-25", "Issued for review", "AB", "MT", "")
    if not CONCEPT:
        d.revision("B", "2026-12-02", "Issued for design", "AB", "MT", "JG")
    d.ref_drawing("P&ID symbols and legend", LEGEND)
    d.ref_drawing("PFD ethanol column", "10-DD-01-PR-PFD-0001")
    d.general_note("Line class A1: carbon steel, 150# RF. Class A2: stainless steel 316L.")
    return d


def plug(d, end, horizontal=False):
    """Blind / cap on a vent or drain valve outlet (run vertical or horizontal)."""
    if horizontal:
        d._ln(end[0] + 3, end[1] - 5, end[0] + 3, end[1] + 5)
        d._ln(end[0], end[1] - 5, end[0], end[1] + 5, w=2.4)
        return
    d._ln(end[0] - 5, end[1] + 3, end[0] + 5, end[1] + 3)
    d._ln(end[0] - 5, end[1], end[0] + 5, end[1], w=2.4)


def pump_pair(d, header, tees, xs, y, prefix, seq, loops, join_tag):
    """Two 2 x 100 % centrifugal pumps from a suction header; B carries the
    common discharge header. Returns the pumps and the discharge runs."""
    pumps, dis = [], {}
    for (sfx, x), tee, (s_seq, d_seq), (pi_s, pi_d) in zip(
            (("A", xs[0]), ("B", xs[1])), tees, seq, loops):
        p = d.pump_c(x, y, f"{prefix}{sfx}", tag_pos="side")
        s = d.run(header.points[tee], "down",
                  pump_suction(f"STR-{prefix.split('-')[1]}{sfx}", reducer='3"x2"', pi_loop=pi_s,
                               pi_side=-1),
                  tag=f'3"-{s_seq}', arrow=False, tail=18)
        d.pipe(s.end, p["suction"])
        items = pump_discharge('1 1/2"x2"', pi_loop=pi_d, tag_after=f'2"-{d_seq}')
        if sfx == "B":
            items += [Gap(4), Tee("j", dot=True, tag=join_tag), Gap(14), Turn("right"), Gap(20)]
        dis[sfx] = (p, items)
        pumps.append(p)
    return pumps, dis


# ====================================================================== sheet 1
d = new_sheet("Ethanol column: column, reboiler and bottoms pumps", DWG1, "1 of 2")
d.utility_pid("LPS", "10-DD-06-PR-PID-0001")
d.utility_pid("LPC", "10-DD-06-PR-PID-0002")
n_lvl = d.note("Column bottom level is held by LIC-0104 on the bottoms flow to the "
               "wastewater treatment.")
n_trip = d.note("Low-low level in the column sump stops both bottoms pumps (I-0106).")

c = d.column(520, 175, 110, 500, "C-101", tag_pos="inside",
             trays=[(0.05, "1"), (0.40, "18 FEED"), (0.58, "22"), (0.76, "30")],
             levels={"HHLL": 0.17, "HLL": 0.135, "NLL": 0.10, "LLL": 0.065, "LLLL": 0.03})
d.equipment["C-101"]["relief"] = "PSV-0107 on the column top"
d.callout("C-101", "Ethanol column",
          [("DES PRESS", "3.5 barg / FV"), ("DES TEMP", "150 degC"),
           ("SIZE", "1200 ID x 18000 T/T mm"), ("TRAYS", "30 valve trays")], x=130)

psv_n = d.nozzle(c, "top", 0.12, kind="psv", size='4"', label="N2")
ovhd = d.nozzle(c, "top", 0.50, kind="outlet", size='12"', label="N1")
if not CONCEPT:
    vent = d.nozzle(c, "left", 0.02, kind="vent", size='2"', label="V")
    mh = d.nozzle(c, "left", 0.20, kind="manway", size='24"', label="MH")
reflux_n = d.nozzle(c, "right", 0.04, kind="inlet", size='3"', label="N4")
feed_n = d.nozzle(c, "left", 0.42, kind="inlet", size='4"', label="N5")
tw = d.nozzle(c, "left", 0.58, kind="instrument", size='1 1/2"', label="TW")
ret_n = d.nozzle(c, "right", 0.80, kind="inlet", size='10"', label="N7")
lt_n = d.nozzle(c, "left", 0.85, kind="instrument", size='2"', label="N8")
lt2_n = d.nozzle(c, "left", 0.95, kind="instrument", size='2"', label="N9")
lg_n = d.nozzle(c, "right", 0.91, kind="instrument", size='2"', label="LG")
if not CONCEPT:
    drn = d.nozzle(c, "bottom", 0.52, kind="drain", size='2"')
bot_n = d.nozzle(c, "bottom", 0.28, kind="outlet", size='4"', label="N10")
reb_n = d.nozzle(c, "bottom", 0.76, kind="outlet", size='8"', label="N11")

# relief to flare (left edge)
ps = d.psv(psv_n, "PSV-0107", "3.5 barg", '3 L 4', "FIRE / CW FAIL", outlet="left",
           spec=("A1", "A1"), inlet_tag='4"-PRV-10104-A1', outlet_tag='6"-FL-10105-A1', tail=80,
           outlet_items=[Gap(30)], outlet_hi_tag='6"-FL-10106-A1')
d.offpage(ps["end"], "left", "FLARE", "10-DD-05-PR-PID-0001")

# overhead vapour to the condenser on sheet 2, PT on the line
r_ov = d.run(ovhd, "up", [Gap(16), Turn("right"), Gap(150), Tap("PT", "0103", side=1, dist=40)],
             tag='12"-P-10101-A1-H', arrow=False, tail=320, service="gas")
d.offpage(r_ov.end, "right", "CONDENSER E-101", DWG2)
pt103 = r_ov.points["PT-0103"]
d.sig(pt103, d.balloon(pt103["cx"] + 62, pt103["cy"], "PI", "0103", loc="central", kind="dcs"))
if not CONCEPT:
    r_v = d.run(vent, "left", [Valve("gate")], minor=True, arrow=False, tail=10, gap=8)
    plug(d, r_v.end, horizontal=True)

# reflux back from sheet 2
rf = d.offpage((1300, reflux_n[1]), "left", "REFLUX P-101A/B", DWG2, incoming=True)
d.pipe(rf, reflux_n, tag='3"-P-10110-A1-N')

# feed: flow loop FT -> FIC -> FV, valve station
fd = d.offpage((40, feed_n[1]), "right", "FEED PREHEATER", "10-DD-02-PR-PID-0001",
               incoming=True)
r_f = d.cv_station(fd, "right", ControlValve("FV-0101", "FC"), '4"', '3"',
                   tag='4"-P-10100-A1-N', before=[FlowElement("0101", side=1, dist=96)],
                   tail=24)
d.pipe(r_f.end, feed_n)
ft = r_f.points["FT-0101"]
fic = d.balloon(ft["cx"] + 70, ft["cy"], "FIC", "0101", loc="central", kind="dcs")
d.sig(ft, fic)
d.sig(fic, r_f.points["FV-0101"])

# tray 22 temperature -> TIC-0102 (repeated beside TV-0102 on the steam)
tt = d.instrument_on(tw, "TT", "0102", "left", dist=50)
tic = d.balloon(tt["cx"] - 70, tt["cy"], "TIC", "0102", loc="central", kind="dcs")
d.sig(tt, tic)

# sump level: control LT-0104 -> LIC-0104; independent LT-0105 -> LSLL-0105 -> I-0106
lt = d.instrument_on(lt_n, "LT", "0104", "left", dist=50)
lic = d.balloon(lt["cx"] - 70, lt["cy"], "LIC", "0104", loc="central", kind="dcs",
                extra="H/L")
d.sig(lt, lic)
lt2 = d.instrument_on(lt2_n, "LT", "0105", "left", dist=50)
lsll = d.balloon(lt2["cx"] - 70, lt2["cy"], "LSLL", "0105", loc="central", kind="sis")
d.sig(lt2, lsll)
sd = d.interlock(lsll["cx"] - 70, lsll["cy"], "I-0106")
d.sig(lsll, sd)
d.instrument_on(lg_n, "LG", "0104", "right", dist=46)

if not CONCEPT:
    r_d = d.run(drn, "down", [Valve("gate", pos="NC", label_side=-1)], minor=True,
                arrow=False, tail=10, gap=8)
    plug(d, r_d.end)

# reboiler E-102: horizontal thermosyphon beside the sump, steam on the tube side
e2 = d.hx_st(740, 612, 170, "E-102", h=44)
d.callout("E-102", "Column reboiler",
          [("DUTY", "2.3 MW"), ("SHELL", "3.5 barg / 150 degC"),
           ("TUBES", "5 barg / 160 degC (LPS)")], x=1000)
d.equipment["E-102"]["relief"] = "shell by PSV-0107 (no isolation); tubes by LPS header PSV"
reb_in = d.nozzle(e2, "bottom", 0.2, kind="inlet", size='8"', label="N1")
reb_out = d.nozzle(e2, "top", 0.2, kind="outlet", size='10"', label="N2")
st_in = d.nozzle(e2, "right", kind="inlet", size='4"', label="N3")
cond = d.nozzle(e2, "right-bottom", kind="drain", size='2"', label="N4")
if not CONCEPT:
    for side_, f_, k_ in (("top", 0.75, "vent"), ("bottom", 0.75, "drain"),
                          ("left-top", 0.5, "vent"), ("left-bottom", 0.5, "drain")):
        q = d.nozzle(e2, side_, f_, kind=k_, size='3/4"')
        rr = d.run(q, "up" if k_ == "vent" else "down", [Valve("gate")], minor=True,
                   arrow=False, tail=8, gap=6)
        plug(d, rr.end)

d.pipe(reb_n, reb_in, tag='8"-P-10106-A1-N', via=[(reb_n[0], 712), (reb_in[0], 712)])
d.pipe(reb_out, ret_n, tag='10"-P-10107-A1-H', service="gas")

# steam in through TV-0102 (TIC-0102 repeated here), condensate through the trap
lps = d.offpage((1300, st_in[1]), "left", "LPS", utility=True, incoming=True)
r_st = d.cv_station(lps, "left", ControlValve("TV-0102", "FC"), '4"', '3"',
                    tag='4"-LPS-10120-A1-H', bypass_side=-1, tail=10)
d.pipe(r_st.end, st_in)
tv = r_st.points["TV-0102"]
tic_ref = d.balloon(tv[0], tv[1] - 80, "TIC", "0102", loc="central", kind="dcs")
d.sig(tic_ref, tv)
r_c = d.run(cond, "down", [Gap(30), Turn("right"), Gap(10), Valve("gate"), SteamTrap(), Gap(6), Drain(), Gap(6), Valve("gate")],
            tag='2"-LPC-10121-A1-H', arrow=False, tail=10)
d.pipe(r_c.end, d.offpage((1220, r_c.end[1]), "right", "LPC", utility=True))

# bottoms: header -> P-102A/B -> LV-0104 -> wastewater treatment
hdr = d.run(bot_n, "down", [Gap(16), Turn("left"), Gap(0), Tee("tB", dot=True), Gap(250),
                             Tee("tA", dot=True)],
            tag='4"-P-10108-A1-N', arrow=False)
pumps, dis = pump_pair(d, hdr, ("tA", "tB"), (365, 625), 1030, "P-102",
                       (("P-10109-A1-N", "P-10111-A1-N"), ("P-10112-A1-N", "P-10113-A1-N")),
                       (("0112A", "0113A"), ("0112B", "0113B")), '3"-P-10114-A1-N')
runs = {}
for sfx in ("A", "B"):
    p, items = dis[sfx]
    runs[sfx] = d.run(p["discharge"], "up", items, arrow=False, tail=6,
                      tag_side=-1 if sfx == "B" else 1)
    d.pump_vent_drain(p, to="OD", tail=10)
d.pipe(runs["A"].end, runs["B"].points["j"], start="up", end="left", arrow=False)
r_b = d.cv_station(runs["B"].end, "right", ControlValve("LV-0104", "FO"), '3"', '2"',
                   bypass_side=-1, drain_side=-1, before=[Gap(190)], tail=10)
d.pipe(r_b.end, d.offpage((1150, r_b.end[1]), "right", "WASTEWATER TREATMENT",
                          "10-DD-04-PR-PID-0001"))
lv = r_b.points["LV-0104"]
lic_ref = d.balloon(lv[0], lv[1] + 96, "LIC", "0104", loc="central", kind="dcs")
d.sig(lic_ref, lv)
d.note_at(lic_ref["cx"] + 22, lic_ref["cy"] + 4, n_lvl)
d.callout("P-102A", "Bottoms pumps P-102A/B",
          [("SPARING", "2 x 100%"), ("CAPACITY", "9 m3/h"), ("DIFF PRESS", "3.0 bar")],
          where="bottom", x=1060)
d.equipment["P-102B"]["callout"] = d.equipment["P-102A"]["callout"]
sd_ref = d.interlock(495, 1128, "I-0106")
for p in pumps:
    d.sig(sd_ref, p["motor"])
d.note_at(sd_ref["cx"] + 24, sd_ref["cy"] + 22, n_trip)
d.save(os.path.join(HERE, f"ethanol-column-pid-1{SFX}.svg"))

# ====================================================================== sheet 2
d = new_sheet("Ethanol column: overhead condenser, reflux drum and reflux pumps", DWG2,
              "2 of 2")
d.utility_pid("CWS", "10-DD-07-PR-PID-0001")
d.utility_pid("CWR", "10-DD-07-PR-PID-0001")
n_split = d.note("Reflux on flow control FIC-0202; distillate to storage on drum level "
                 "LIC-0203.")
n_trip2 = d.note("Low-low level in the reflux drum stops both reflux pumps (I-0205).")
n_pv = d.note("PV-0201 vents inerts to flare; block valves car-sealed open, no bypass.")

# condenser E-101: vapour on the shell side, cooling water in the tubes
e1 = d.hx_st(380, 230, 260, "E-101", h=48)
d.callout("E-101", "Overhead condenser",
          [("DUTY", "2.1 MW"), ("SHELL", "3.5 barg / 150 degC"),
           ("TUBES", "6 barg / 60 degC (CW)")], x=330)
d.equipment["E-101"]["relief"] = "shell by PSV-0107 on C-101 (no isolation); tubes by CW system"
c_in = d.nozzle(e1, "top", 0.2, kind="inlet", size='12"', label="N1")
c_out = d.nozzle(e1, "bottom", 0.8, kind="outlet", size='6"', label="N2")
cws_n = d.nozzle(e1, "left", kind="inlet", size='8"', label="N3")
cwr_n = d.nozzle(e1, "right", kind="outlet", size='8"', label="N4")
if not CONCEPT:
    for side_, f_, k_ in (("top", 0.85, "vent"), ("bottom", 0.15, "drain"),
                          ("left-top", 0.5, "vent"), ("left-bottom", 0.5, "drain")):
        q = d.nozzle(e1, side_, f_, kind=k_, size='3/4"')
        rr = d.run(q, "up" if k_ == "vent" else "down", [Valve("gate")], minor=True,
                   arrow=False, tail=8, gap=6)
        plug(d, rr.end)

ov = d.offpage((40, 150), "right", "C-101 OVERHEAD", DWG1, incoming=True)
d.pipe(ov, c_in, tag='12"-P-10101-A1-H', service="gas")
cws = d.offpage((40, cws_n[1]), "right", "CWS", utility=True, incoming=True)
r_cws = d.run(cws, "right", [Gap(120), Valve("butterfly")], tag='8"-CWS-10130-A1',
              arrow=False, tail=20)
d.pipe(r_cws.end, cws_n)
r_cwr = d.run(cwr_n, "right", [Gap(2), Turn("up"), Gap(20), Valve("butterfly"),
                               Turn("right"), Gap(30), Tap("TI", "0206", side=1, dist=36)],
              tag='8"-CWR-10131-A1', arrow=False, tail=300)
d.offpage(r_cwr.end, "right", "CWR", utility=True)

# reflux drum D-101
dr = d.vessel_h(520, 440, 400, 100, "D-101",
                levels={"HHLL": 0.85, "HLL": 0.72, "NLL": 0.50, "LLL": 0.28, "LLLL": 0.15})
d.equipment["D-101"]["relief"] = "PSV-0107 on C-101 (no isolation between)"
d.callout("D-101", "Reflux drum",
          [("DES PRESS", "3.5 barg / FV"), ("DES TEMP", "150 degC"),
           ("SIZE", "1400 ID x 4200 T/T mm")], x=860)
d_in = d.nozzle(dr, "top", 0.135, kind="inlet", size='6"', label="N1")
d_vent = d.nozzle(dr, "top", 0.45, kind="vent", size='2"', label="N2")
lt3_n = d.nozzle(dr, "top", 0.70, kind="instrument", size='2"', label="N3")
lt4_n = d.nozzle(dr, "top", 0.86, kind="instrument", size='2"', label="N4")
lg3_n = d.nozzle(dr, "right", 0.5, kind="instrument", size='2"', label="LG")
if not CONCEPT:
    d.nozzle(dr, "left", 0.5, kind="manway", size='24"', label="MH")
    drn2 = d.nozzle(dr, "right", 0.88, kind="drain", size='2"')
d_out = d.nozzle(dr, "bottom", 0.30, kind="outlet", size='4"', label="N5")
d.pipe(c_out, d_in, tag='6"-P-10102-A1-N')

# drum pressure: PT on the vent line, PIC-0201 -> PV-0201 to flare; car-sealed
# blocks with a bleed between them, no bypass (note 3)
r_pv = d.run(d_vent, "up", [Gap(74), Turn("right"), Gap(10), Tap("PT", "0201", side=1, dist=40),
                            Valve("gate", pos="CSO", label_side=-1), Drain(side=1),
                            ControlValve("PV-0201", "FO", station=False),
                            Valve("gate", pos="CSO", label_side=-1)],
             tag='2"-P-10103-A1-N', arrow=False, tail=150, service="gas")
d.pipe(r_pv.end, d.offpage((1150, r_pv.end[1]), "right", "FLARE", "10-DD-05-PR-PID-0001"))
pt = r_pv.points["PT-0201"]
pic = d.balloon(pt["cx"], pt["cy"] - 48, "PIC", "0201", loc="central", kind="dcs")
d.sig(pt, pic)
d.sig(pic, r_pv.points["PV-0201"])
d.note_at(r_pv.points["PV-0201"][0] + 40, r_pv.points["PV-0201"][1] - 40, n_pv)

# drum level: LT-0203 -> LIC-0203 (repeated at LV-0203); LT-0204 -> LSLL-0204 -> I-0205
lt3 = d.instrument_on(lt3_n, "LT", "0203", "up", dist=32)
lic3 = d.balloon(lt3["cx"] - 66, lt3["cy"], "LIC", "0203", loc="central", kind="dcs",
                 extra="H/L", extra_pos="left")
d.sig(lt3, lic3)
lt4 = d.instrument_on(lt4_n, "LT", "0204", "up", dist=32)
lsll4 = d.balloon(lt4["cx"] + 66, lt4["cy"], "LSLL", "0204", loc="central", kind="sis")
d.sig(lt4, lsll4)
sd4 = d.interlock(lsll4["cx"] + 70, lsll4["cy"], "I-0205")
d.sig(lsll4, sd4)
d.instrument_on(lg3_n, "LG", "0203", "right", dist=46)
if not CONCEPT:
    r_d2 = d.run(drn2, "right", [Valve("gate", pos="NC", label_side=-1)], minor=True,
                 arrow=False, tail=10, gap=8)
    plug(d, r_d2.end, horizontal=True)

# reflux pumps P-101A/B; B carries the common discharge
hdr2 = d.run(d_out, "down", [Gap(16), Turn("left"), Gap(0), Tee("tB", dot=True), Gap(250),
                              Tee("tA", dot=True)],
             tag='4"-P-10144-A1-N', arrow=False)
pumps2, dis2 = pump_pair(d, hdr2, ("tA", "tB"), (455, 705), 900, "P-101",
                         (("P-10145-A1-N", "P-10146-A1-N"), ("P-10147-A1-N", "P-10148-A1-N")),
                         (("0207A", "0208A"), ("0207B", "0208B")), '3"-P-10149-A1-N')
runs2 = {}
for sfx in ("A", "B"):
    p, items = dis2[sfx]
    if sfx == "B":     # the common header rises, then splits into reflux and distillate
        items = items[:-3] + [Gap(96), Turn("right"), Gap(70), Tee("split", dot=True)]
    runs2[sfx] = d.run(p["discharge"], "up", items, arrow=False, tail=6,
                       tag_side=-1 if sfx == "B" else 1)
    d.pump_vent_drain(p, to="CD", tail=10)
d.pipe(runs2["A"].end, runs2["B"].points["j"], start="up", end="left", arrow=False)
split = runs2["B"].points["split"]

# reflux: FT -> FIC-0202 -> FV-0202, back to the column top (sheet 1)
r_rf = d.cv_station(split, "right", ControlValve("FV-0202", "FC"), '3"', '2"',
                    tag='3"-P-10110-A1-N', bypass_side=-1, drain_side=-1,
                    before=[FlowElement("0202", side=-1, dist=44)], tail=10)
d.pipe(r_rf.end, d.offpage((1150, r_rf.end[1]), "right", "C-101 REFLUX", DWG1))
ft2 = r_rf.points["FT-0202"]
fic2 = d.balloon(ft2["cx"], ft2["cy"] + 52, "FIC", "0202", loc="central", kind="dcs")
d.sig(ft2, fic2)
d.sig(fic2, r_rf.points["FV-0202"])

# distillate: branch down from the split, LV-0203 (LIC-0203 repeated), to storage
r_ds0 = d.run(split, "down", [Gap(250), Turn("right")], tag='2"-P-10151-A1-N',
              arrow=False, tail=4)
r_ds = d.cv_station(r_ds0.end, "right", ControlValve("LV-0203", "FC"), '2"', '1 1/2"',
                    tail=10)
d.pipe(r_ds.end, d.offpage((1150, r_ds.end[1]), "right", "PRODUCT TANK",
                           "10-DD-03-PR-PID-0001"))
lv3 = r_ds.points["LV-0203"]
lic3_ref = d.balloon(lv3[0], lv3[1] - 96, "LIC", "0203", loc="central", kind="dcs")
d.sig(lic3_ref, lv3)
d.note_at(lic3_ref["cx"] + 24, lic3_ref["cy"] + 4, n_split)

d.callout("P-101A", "Reflux pumps P-101A/B",
          [("SPARING", "2 x 100%"), ("CAPACITY", "10 m3/h"), ("DIFF PRESS", "3.5 bar")],
          where="bottom", x=330)
d.equipment["P-101B"]["callout"] = d.equipment["P-101A"]["callout"]
sd4_ref = d.interlock(580, 1010, "I-0205")
for p in pumps2:
    d.sig(sd4_ref, p["motor"])
d.note_at(sd4_ref["cx"] + 24, sd4_ref["cy"] + 22, n_trip2)
d.save(os.path.join(HERE, f"ethanol-column-pid-2{SFX}.svg"))
