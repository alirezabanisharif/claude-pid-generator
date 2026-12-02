# -*- coding: utf-8 -*-
"""P&ID symbols and legend sheet (the "lead sheet" every P&ID set refers to).

Every symbol pid_sheet.py draws, with the call that draws it, plus the
abbreviations, line tag format, instrument letters and line colours.
This is drawing 10-00-00-PR-PID-1001 listed under REFERENCE DRAWINGS on the
example sheets.

    python3 build_symbol_legend.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from pid_sheet import (PIDSheet, Valve, Check, ControlValve, OnOffValve,  # noqa: E402
                       Regulator, Reducer, Strainer, SpecBreak, Flange, Blind, RO,
                       Drain, Vent, SteamTrap, Gap, SERVICE_COLORS, LINE, SUB, HAIR)

d = PIDSheet("P&ID SYMBOLS AND LEGEND", "10-00-00-PR-PID-1001", rev="A",
             project="ETHANOL RECOVERY UNIT", client="SAMPLE DISTILLERY",
             company="ACME PROCESS ENGINEERING", unit="00 GENERAL", status="IFD")

X0, X1 = 52, 1300          # usable width of the drawing area
COL = 124                  # cell width


def head(y, text):
    d.t(X0, y, text, size=10.5, weight="bold")
    d._ln(X0, y + 6, X1, y + 6, w=0.6, color=HAIR)


def caption(cx, y, name, call):
    d.t(cx, y, name, size=8.8, anchor="middle", weight="bold")
    d.t(cx, y + 12, call, size=7.8, anchor="middle", fill=SUB)


def inline(i, y, el, name, call, cap=None):
    """One item on a short horizontal pipe, centred in cell i."""
    cx = X0 + COL * i + COL / 2
    L = getattr(el, "length", 18)
    d.run((cx - L / 2 - 26, y), "right", [Gap(26), el], arrow=False, tail=26)
    caption(cx, cap or y + 36, name, call)


# ------------------------------------------------------------------ valves
y = 70
head(y, "MANUAL VALVES")
y += 42
for i, (vt, name) in enumerate([("gate", "Gate"), ("globe", "Globe"), ("ball", "Ball"),
                                ("butterfly", "Butterfly"), ("plug", "Plug"),
                                ("needle", "Needle"), ("diaphragm", "Diaphragm")]):
    inline(i, y, Valve(vt), name, f"Valve('{vt}')")
inline(7, y, Check(), "Check", "Check()")
inline(8, y, Valve("gate", pos="NC"), "Normally closed", "pos='NC'")
inline(9, y, Valve("gate", pos="CSO"), "Car-sealed open", "pos='CSO'")

# ------------------------------------------------------- actuated and relief
y += 70
head(y, "ACTUATED VALVES, REGULATORS, RELIEF")
y += 62
inline(0, y, ControlValve("FV-0001", "FC"), "Control valve", "ControlValve(tag, 'FC')",
       cap=y + 36)
inline(1, y, ControlValve("PV-0002", "FO", vtype="butterfly"), "Butterfly CV",
       "vtype='butterfly'", cap=y + 36)
inline(2, y, OnOffValve("XV-0003", "FC"), "On/off valve", "OnOffValve(tag, 'FC')",
       cap=y + 36)
inline(3, y, Regulator("PCV-0004", "2 barg"), "Self-acting regulator",
       "Regulator(tag, set)", cap=y + 36)
inline(4, y, SteamTrap(), "Steam trap", "SteamTrap()", cap=y + 36)
cx = X0 + COL * 5.5 + 20
d.psv((cx, y + 12), "PSV-0005", "3.5 barg", '2"', "FIRE", outlet="right",
      inlet_valve=False, outlet_valve=False, tail=40)
caption(cx + 20, y + 36, "Safety valve", "psv(p, tag, set, size, case)")

# ------------------------------------------------------------ piping items
y += 84
head(y, "PIPING ITEMS")
y += 42
inline(0, y, Reducer('4"x3"'), "Reducer", "Reducer('4\"x3\"')")
inline(1, y, Reducer('4"x3"', ecc="FOT"), "Eccentric FOT", "ecc='FOT'")
inline(2, y, Strainer(), "Temp. strainer", "Strainer()")
inline(3, y, Strainer(temporary=False), "Y-strainer", "temporary=False")
inline(4, y, SpecBreak("A1", "A2"), "Spec break", "SpecBreak('A1','A2')")
inline(5, y, Flange(), "Flange pair", "Flange()")
inline(6, y, Blind("open"), "Spectacle, open", "Blind('open')")
inline(7, y, Blind("closed"), "Spectacle, closed", "Blind('closed')")
inline(8, y, RO(), "Restriction orifice", "RO()")
inline(9, y, Drain(side=-1, stub=24), "Drain, capped", "Drain()", cap=y + 56)

# -------------------------------------------------------------- instruments
y += 88
head(y, "INSTRUMENTS (ISA-5.1)")
y += 40
items = [("field", "discrete", "Field mounted", "loc='field'"),
         ("central", "discrete", "Control room", "loc='central'"),
         ("local", "discrete", "Local panel", "loc='local'"),
         ("behind", "discrete", "Behind panel", "loc='behind'"),
         ("central", "dcs", "DCS function", "kind='dcs'"),
         ("central", "plc", "PLC function", "kind='plc'"),
         ("central", "sis", "SIS / interlock", "kind='sis'"),
         ("central", "computer", "Computer function", "kind='computer'")]
funcs = ["PI", "TI", "LI", "PI", "FIC", "XS", "I", "FY"]
for i, (loc, kind, name, call) in enumerate(items):
    cx = X0 + COL * i + COL / 2
    d.balloon(cx, y, funcs[i], f"000{i+1}", loc=loc, kind=kind)
    caption(cx, y + 34, name, call)
cx = X0 + COL * 8 + COL / 2
d.balloon(cx, y, "LIC", "0009", loc="central", kind="dcs", extra="H/L")
caption(cx, y + 34, "With alarms", "extra='H/L'")

# ------------------------------------------------------------- signal lines
y += 72
head(y, "SIGNAL LINES")
y += 30
sigs = [("electric", "Electric", "kind='electric'"),
        ("pneumatic", "Pneumatic", "kind='pneumatic'"),
        ("software", "Software / data link", "kind='software'"),
        ("capillary", "Capillary", "kind='capillary'"),
        ("hydraulic", "Hydraulic", "kind='hydraulic'"),
        ("mechanical", "Mechanical", "kind='mechanical'")]
for i, (k, name, call) in enumerate(sigs):
    x = X0 + 10 + i * 208
    d.sig((x, y), (x + 150, y), kind=k)
    d.t(x, y + 18, name, size=8.8, weight="bold")
    d.t(x, y + 30, f"sig(a, b, {call})", size=7.8, fill=SUB)

# ------------------------------------------------------------- equipment
y += 52
head(y, "EQUIPMENT")
top = y + 26
eq = []
d.vessel_v(X0 + 30, top, 54, 120, "D-001", tag_pos="inside")
caption(X0 + 57, top + 160, "Vertical vessel", "vessel_v()")
d.vessel_h(X0 + 150, top + 34, 140, 54, "D-002", tag_pos="inside")
caption(X0 + 220, top + 160, "Horizontal vessel", "vessel_h()")
d.column(X0 + 350, top - 6, 50, 140, "C-001", trays=[(0.2, "1"), (0.8, "20")], tag_pos="inside")
caption(X0 + 375, top + 160, "Tray column", "column()")
d.tank(X0 + 460, top + 30, 100, 84, "T-001")
caption(X0 + 510, top + 160, "Cone-roof tank", "tank()")
d.hx_st(X0 + 620, top + 50, 150, "E-001")
caption(X0 + 695, top + 160, "Shell and tube", "hx_st()")
d.pump_c(X0 + 860, top + 60, "P-001")
caption(X0 + 860, top + 160, "Centrifugal pump", "pump_c()")
d.pump_pd(X0 + 990, top + 60, "P-002")
caption(X0 + 990, top + 160, "Positive displacement", "pump_pd()")

# ---------------------------------------------------------------- connectors
y = top + 192
head(y, "CONNECTORS AND LINES")
y += 36
d.offpage((X0 + 10, y), "right", "UNIT", dwg="DWG-NO.")
caption(X0 + 75, y + 40, "Off-page, outgoing", "offpage(p, 'right', text)")
d.offpage((X0 + 200, y), "right", "UNIT", dwg="DWG-NO.", incoming=True)
caption(X0 + 265, y + 40, "Off-page, incoming", "incoming=True")
d.offpage((X0 + 390, y), "right", "LPS", utility=True)
caption(X0 + 415, y + 40, "Utility connector", "utility=True")
x = X0 + 520
d._ln(x, y, x + 90, y, w=2.0, color=LINE)
caption(x + 45, y + 40, "Major process line", "run() / pipe()")
x = X0 + 650
d._ln(x, y, x + 90, y, w=1.2, color=LINE)
caption(x + 45, y + 40, "Minor / utility line", "minor=True")
x = X0 + 780
d._ln(x, y, x + 90, y, w=2.0, color=LINE)
d._ln(x + 45, y, x + 45, y + 22, w=2.0, color=LINE)
d.add(f'<circle cx="{x+45}" cy="{y}" r="2.6" fill="{LINE}"/>')
caption(x + 45, y + 40, "Tee (dotted)", "Tee(name, dot=True)")
x = X0 + 910
d._ln(x, y, x + 120, y, w=2.0, color=LINE)
d.t(x + 60, y - 6, '4"-P-10100-A1-N', size=9, anchor="middle", weight="bold")
caption(x + 60, y + 40, "Line tag", "tag='4\"-P-10100-A1-N'")

# -------------------------------------------------------- reference tables
y += 72
head(y, "ABBREVIATIONS AND LINE CODES")
y += 22


def table(x, y, title, rows, w1=46):
    d.t(x, y, title, size=9, weight="bold")
    for j, (a, b) in enumerate(rows):
        yy = y + 13 + j * 11.2
        d.t(x, yy, a, size=8.4, weight="bold")
        d.t(x + w1, yy, b, size=8.4)


table(X0, y, "VALVE POSITION / FAIL ACTION", [
    ("NC", "normally closed"), ("NO", "normally open"), ("CSO", "car-sealed open"),
    ("CSC", "car-sealed closed"), ("LO / LC", "locked open / closed"),
    ("FC", "fail closed"), ("FO", "fail open"), ("FL", "fail last position"),
    ("FP", "full port")])
table(X0 + 240, y, "LINE TAG  size-commodity-number-class-insulation", [
    ('4"', "nominal size"), ("P", "process"), ("LPS / LPC", "LP steam / condensate"),
    ("CWS / CWR", "cooling water supply / return"), ("FL / PRV", "flare / relief"),
    ("HCD / OD", "closed / open drain"), ("A1", "piping class"),
    ("H / N", "heat-conserved / no insulation")], w1=62)
table(X0 + 560, y, "INSTRUMENT LETTERS (first / succeeding)", [
    ("F  L  P  T", "flow, level, pressure, temperature"), ("A  X", "analysis, unclassified"),
    ("I", "indicate"), ("C", "control"), ("T", "transmit"), ("V", "valve, final element"),
    ("S", "switch"), ("H / L", "high / low alarm"), ("HH / LL", "high-high / low-low trip")],
    w1=70)
d.t(X0 + 900, y, "LINE COLOURS (conceptual sheets)", size=9, weight="bold")
rows = {}
for sv, (col, lab) in SERVICE_COLORS.items():
    rows.setdefault(col, []).append(lab)
for j, (col, labs) in enumerate(rows.items()):
    yy = y + 14 + j * 14
    d._ln(X0 + 900, yy - 3.5, X0 + 930, yy - 3.5, w=2.2, color=col)
    d.t(X0 + 940, yy, ", ".join(labs), size=8.4)
d.t(X0 + 900, y + 14 + len(rows) * 14 + 8, "Detailed sheets are black on white.", size=8.4,
    fill=SUB)

# ---------------------------------------------------------------- column
d.general_note("Symbols follow ISA-5.1 and ISO 10628-2. Each symbol is shown with the "
               "pid_sheet.py call that draws it.")
d.general_note("Instrument tag = function letters + loop number (e.g. FIC-0101); "
               "a balloon repeated with the same tag is a reference bubble.")
d.general_note("Line tags are written once per pipe piece, between breakers.")
d.ref_drawing("PFD ETHANOL COLUMN", "10-DD-01-PR-PFD-0001")
d.revision("A", "2026-12-02", "Issued for design", "AB", "MT")

d.save(os.path.join(HERE, "pid-symbol-legend.svg"), qa=False)
print("wrote pid-symbol-legend.*")
