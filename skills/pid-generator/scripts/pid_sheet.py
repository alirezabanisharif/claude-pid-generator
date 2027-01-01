# -*- coding: utf-8 -*-
"""
pid_sheet - piping and instrumentation diagrams (P&IDs) on the pid_engine drawing engine.

Draws a P&ID the way it is developed in practice (ISA-5.1, ISO 10628-2 and
P&ID development practice) and checks it against the rulebook in
references/pid-rules.md:

    from pid_sheet import *
    d = PIDSheet("Flare knock-out drum and pumps", "30-DD-01-PR-PID-0001")
    v = d.vessel_h(300, 300, 520, 120, "30-D-0004", levels={"HHLL": .8, ...})
    out = d.nozzle(v, "bottom", .55, kind="outlet", size='6"')
    p = d.pump_c(700, 800, "30-P-0004A")
    s = d.run(start, "down", [Valve("gate"), Strainer("STR-0007A"), ...],
              tag='6"-FLL-00911-A12NR-E')
    d.pipe(out, s.start)
    ...
    d.review()        # rule check (references/pid-rules.md) + drafting check
    d.save("pid.svg") # SVG + PNG + PDF + VSDX, review_report.md, model.json

Everything that is drawn is also recorded in a small piping model (nodes =
nozzles, valves, fittings, instruments; edges = pipe pieces), so the review
walks the real connectivity: what is between a pump and the next equipment,
which pipe pieces carry which line tag, which signals close a loop.
"""
import math
import re
import json

from pid_engine import PFD, esc, text_width, _overlap, _seg_rect, _shrink, _simplify
from pid_engine import W_MAIN, W_MED
from pid_engine import PROC as C_LIQ, GAS as C_GAS, STEAM as C_STEAM, CW as C_CW

# ----------------------------------------------------------------- style
LINE = "#111111"        # process lines and symbols: P&IDs are black on white
INK = "#111111"
SUB = "#4a5363"
HAIR = "#9aa3af"
RED = "#b91c1c"
HOLD = "#c2410c"
W_MAJ = W_MAIN          # major process line (same weight as routed lines)
W_MIN = W_MED           # minor process: utilities, drains, vents, bypasses
W_SIG = 0.8             # instrument signal
W_SYM = 1.2             # valves, fittings, balloons
W_EQ = 1.5              # equipment outline
FS = 9.5                # standard text size on the sheet (>= 2.4 mm on A3)

_DIRS = {"right": (1, 0), "left": (-1, 0), "down": (0, 1), "up": (0, -1)}

# Line colours by service on a coloured sheet (same palette as the PFD skill).
SERVICE_COLORS = {
    "liquid": (C_LIQ, "Process liquid"),
    "gas": (C_GAS, "Process vapour / gas"),
    "flare": (C_GAS, "Relief / flare"),
    "steam": (C_STEAM, "Steam"),
    "condensate": (C_STEAM, "Condensate"),
    "cw": (C_CW, "Cooling water"),
    "drain": ("#606e84", "Drains / vents"),
    "utility": ("#606e84", "Other utilities"),
}
# commodity code of the line tag -> service
COMMODITY_SERVICE = {
    "LPS": "steam", "MPS": "steam", "HPS": "steam", "LS": "steam", "MS": "steam", "HS": "steam",
    "LPC": "condensate", "MPC": "condensate", "HPC": "condensate", "SC": "condensate",
    "CWS": "cw", "CWR": "cw", "CW": "cw",
    "FL": "flare", "FLG": "flare", "PRV": "flare",
    "HCD": "drain", "OD": "drain", "CD": "drain",
    "N": "utility", "IA": "utility", "PA": "utility", "NG": "utility",
}


def _unit(direction):
    return _DIRS[direction] if isinstance(direction, str) else direction


def _left_normal(d):
    """Normal to the left of travel direction d (screen coordinates)."""
    return (d[1], -d[0])


def _r(p):
    return (round(p[0], 2), round(p[1], 2))


def _frange(a, b, step):
    out, v = [], a
    while v < b - 0.5:
        out.append(v)
        v += step
    return out


def _frange_down(a, b, step):
    out, v = [], a
    while v > b + 0.5:
        out.append(v)
        v -= step
    return out


# ================================================================ line tags
class LineTagFormat:
    """House anatomy of a line tag. Default: size-commodity-seq-class-insulation,
    e.g. 6"-FLL-00911-A12NR-E. order lists the fields as they appear."""

    FIELD_RE = {
        "size": r'(?:\d+(?:\s\d/\d)?|\d/\d)"',
        "commodity": r"[A-Z]{1,5}",
        "seq": r"\d{2,6}",
        "spec": r"[A-Z0-9]{2,7}",
        "insul": r"[A-Z]{1,3}",
        "area": r"[0-9A-Z]{1,4}",
    }

    def __init__(self, order=("size", "commodity", "seq", "spec", "insul"), sep="-",
                 optional=("insul",)):
        self.order, self.sep, self.optional = tuple(order), sep, set(optional)
        parts = []
        for i, f in enumerate(self.order):
            body = f"(?P<{f}>{self.FIELD_RE[f]})"
            lead = re.escape(sep) if i else ""
            parts.append(f"(?:{lead}{body})?" if f in self.optional else lead + body)
        self.rx = re.compile("^" + "".join(parts) + "$")

    def parse(self, tag):
        m = self.rx.match(tag.strip())
        return m.groupdict() if m else None


DEFAULT_TAG_FORMAT = LineTagFormat()


# ================================================================ run elements
class El:
    """An item placed on a straight pipe run by PIDSheet.run()."""
    kind = "el"
    length = 18

    def __init__(self, **kw):
        self.__dict__.update(kw)

    def __repr__(self):
        return f"{self.kind}({getattr(self, 'tag', '') or ''})"


class Gap(El):
    kind = "gap"

    def __init__(self, length=20):
        self.length = length


class Turn(El):
    """Change the run direction ('up', 'down', 'left', 'right')."""
    kind = "turn"
    length = 0

    def __init__(self, direction):
        self.direction = direction


class Valve(El):
    """Manual valve. kind: gate | globe | ball | butterfly | plug | needle |
    diaphragm. pos: None (normally open) | NC | NO | CSO | CSC | LO | LC.
    fp=True writes FP (full port)."""
    kind = "valve"
    length = 18

    def __init__(self, vtype="gate", tag=None, pos=None, size=None, fp=False, label_side=1):
        self.vtype, self.tag, self.pos, self.size, self.fp = vtype, tag, pos, size, fp
        self.label_side = label_side


class Check(El):
    """Check (non-return) valve, ISO 10628 half-filled bow-tie."""
    kind = "check"
    length = 18

    def __init__(self, tag=None, label_side=1):
        self.tag, self.label_side = tag, label_side


class ControlValve(El):
    """Control valve (modulating). tag e.g. 'FV-0110'; fail FC | FO | FL;
    actuator side +1 = left of the flow direction (above a run going right)."""
    kind = "cv"
    length = 20

    def __init__(self, tag, fail, vtype="globe", size=None, actuator=1, station=True):
        self.tag, self.fail, self.vtype, self.size = tag, fail, vtype, size
        self.actuator, self.station = actuator, station


class OnOffValve(El):
    """Switching / shut-off valve (XV, UV, SDV, KV) with a piston actuator."""
    kind = "onoff"
    length = 20

    def __init__(self, tag, fail, vtype="ball", size=None, actuator=1, solenoid=True,
                 fp=False):
        self.tag, self.fail, self.vtype, self.size = tag, fail, vtype, size
        self.actuator, self.solenoid, self.fp = actuator, solenoid, fp


class Regulator(El):
    """Self-acting regulator (PCV, FCV, TCV): set point written beside it."""
    kind = "regulator"
    length = 20

    def __init__(self, tag, setpoint, actuator=1):
        self.tag, self.setpoint, self.actuator = tag, setpoint, actuator


class Reducer(El):
    """Reducer / enlarger. sizes like '4"x3"' (large x small, as written on
    the sheet). ecc = None | 'FOT' | 'FOB'. Increasing the size along the flow
    makes it an enlarger: set enlarger=True. tag = line tag of the pipe after it."""
    kind = "reducer"
    length = 16

    def __init__(self, sizes, ecc=None, enlarger=False, tag=None, label_side=1):
        self.sizes, self.ecc, self.enlarger, self.tag = sizes, ecc, enlarger, tag
        self.label_side = label_side


class Strainer(El):
    """Strainer. temporary=True: temporary (commissioning) strainer,
    otherwise a permanent Y-strainer."""
    kind = "strainer"
    length = 16

    def __init__(self, tag=None, temporary=True, label_side=1):
        self.tag, self.temporary, self.label_side = tag, temporary, label_side


class SpecBreak(El):
    """Piping class change: codes before / after, and the line tag
    of the pipe after it."""
    kind = "specbreak"
    length = 14

    def __init__(self, before, after, tag=None, label_side=1):
        self.before, self.after, self.tag, self.label_side = before, after, tag, label_side


class Flange(El):
    kind = "flange"
    length = 8


class Blind(El):
    """Spectacle blind shown in its normal position: 'open' (ring in line)
    or 'closed' (blank in line)."""
    kind = "blind"
    length = 12

    def __init__(self, normal="open"):
        self.normal = normal


class RO(El):
    kind = "ro"
    length = 12

    def __init__(self, tag=None, label_side=1):
        self.tag, self.label_side = tag, label_side


class FlowElement(El):
    """Orifice plate FE with its transmitter balloon beside the line."""
    kind = "fe"
    length = 12

    def __init__(self, loop, func="FT", side=1, dist=46, loc="field", kind_="discrete"):
        self.loop, self.func, self.side, self.dist = loop, func, side, dist
        self.loc, self.kind_ = loc, kind_


class Tap(El):
    """Instrument on the line (PI, TI, PT, AT ...): a lead to a balloon on
    side +1 (left of flow) or -1. sensor='TW' draws a thermowell tick."""
    kind = "tap"
    length = 14

    def __init__(self, func, loop, side=1, dist=44, loc="field", kind_="discrete",
                 extra=None, sensor=None, lead_along=0):
        self.func, self.loop, self.side, self.dist = func, loop, side, dist
        self.loc, self.kind_, self.extra, self.sensor = loc, kind_, extra, sensor
        self.lead_along = lead_along


class Drain(El):
    """Drain branch: short pipe, block valve, then a cap/blind or an arrow to
    a destination (e.g. 'HCD', 'OD'). side +1/-1 relative to the flow
    direction; on a horizontal run going right, side=-1 points down."""
    kind = "drain"
    length = 14

    def __init__(self, size='3/4"', side=-1, to=None, vtype="gate", pos=None, stub=34):
        self.size, self.side, self.to, self.vtype, self.pos, self.stub = size, side, to, vtype, pos, stub


class Vent(Drain):
    kind = "vent"

    def __init__(self, size='3/4"', side=1, to=None, vtype="gate", pos=None, stub=34):
        super().__init__(size, side, to, vtype, pos, stub)


class SteamTrap(El):
    """Steam trap (ISA: circle with T), on condensate outlets and drip legs (UT-03)."""
    kind = "trap"
    length = 14

    def __init__(self, tag=None, label_side=1):
        self.tag, self.label_side = tag, label_side


class Tee(El):
    """Named branch point; start a branch run at run.points[name]."""
    kind = "tee"
    length = 10

    def __init__(self, name, dot=False, tag=None):
        self.name, self.dot, self.tag = name, dot, tag


class Label(El):
    """Short line remark (<= 4 words): NNF, NO POCKET, SLOPE 1:100..."""
    kind = "label"
    length = 0

    def __init__(self, text, side=1):
        self.text, self.side = text, side


class Arrow(El):
    """Flow arrow on the run."""
    kind = "arrow"
    length = 14


# ================================================================ detail levels
# Two levels of the same document (rulebook section 14):
#   detailed    - engineering P&ID (IFD / IFC): every valve, drain, vent, spec
#                 break, strainer, reducer and full line tag; all rules checked
#   conceptual  - P&ID built on the PFD (IFR / FEED): equipment, main lines,
#                 main valves, control loops, interlocks and relief; piping
#                 detail left out, and the rules about it are not checked
LEVELS = ("detailed", "conceptual")
CONCEPTUAL_SKIPS = ("drain", "vent", "specbreak", "strainer", "flange", "blind", "reducer",
                    "trap")
# rules that belong to the detailed stage only
DETAILED_ONLY = {"LN-01", "LN-02", "LN-03", "LN-04", "LN-05", "IS-03", "PU-01", "PU-03", "UT-06", "VL-01",
                 "VL-05", "PR-03", "PR-04", "HX-01", "IN-07"}


def _keep_in_conceptual(f):
    """Findings that still count on a conceptual P&ID."""
    if f.rule in DETAILED_ONLY:
        return False
    if f.rule == "PU-02" and "block valve" in f.msg:
        return False                       # isolation is detail; the check valve is not
    if f.rule == "VS-03":
        return False                       # vents, drains, manways come at IFD
    return True


class Finding:
    def __init__(self, rule, severity, item, msg):
        self.rule, self.severity, self.item, self.msg = rule, severity, item, msg

    def __str__(self):
        return f"[{self.rule}] {self.severity.upper():7s} {self.item}: {self.msg}"


class RunResult:
    def __init__(self, start, end, path, points, nodes, direction):
        self.start, self.end, self.path, self.points = start, end, path, points
        self.nodes, self.direction = nodes, direction

    def __getitem__(self, k):
        return self.points[k]


# ================================================================ the sheet
class PIDSheet(PFD):
    """A3-landscape P&ID sheet: zone frame, drawing area on the left,
    and a right-hand column with the notes, holds, reference drawings,
    revision block and title block with the ownership (logo) cell.

    title     drawing name by content, not by equipment tag (SH-03)
    dwg_no    drawing number; sheet e.g. '3 of 5'; rev the current revision
    status    IFR | IFA | IFD | IFC (sets the stamp; IFC removes NOT FOR CONSTRUCTION)
    color     lines coloured by service and equipment filled as on the PFD
              (default: on for conceptual, off for detailed sheets)
    detail    'detailed' (engineering P&ID, IFD/IFC) or 'conceptual' (P&ID built
              on the PFD: main lines, main valves, loops, interlocks, relief).
              Ask the user which one before drawing; see SKILL.md.
    """
    COLW = 330           # right-hand column width
    M = 30               # inner frame margin

    def __init__(self, title, dwg_no, rev="A", sheet="1 of 1", w=1680, h=1188,
                 project=None, client=None, company=None, logo=None, status="IFD",
                 unit=None, tag_format=None, scale="NONE", detail="detailed", color=None):
        if detail not in LEVELS:
            raise ValueError(f"detail must be one of {LEVELS}")
        self.detail = detail
        self.detailed = detail == "detailed"
        # coloured lines and equipment fills: default on for conceptual sheets
        self.color = (not self.detailed) if color is None else bool(color)
        self.services_used = []
        super().__init__(w, h, border=False)
        self.title_, self.dwg_no, self.rev, self.sheet_no = title, dwg_no, rev, sheet
        self.project, self.client, self.company, self.logo_path = project, client, company, logo
        self.status, self.unit, self.scale = status, unit, scale
        self.tag_format = tag_format or DEFAULT_TAG_FORMAT
        # flat, black-on-white symbols: neutralise the PFD gradients (mono sheets)
        if not self.color:
            self.o = [re.sub(r'stop-color="#[0-9a-fA-F]{6}"', 'stop-color="#ffffff"', s)
                      if s.startswith("<linearGradient") or s.startswith("<radialGradient")
                      else s for s in self.o]
        # ---- model
        self.nodes, self.edges = {}, []
        self.equipment, self.instruments, self.signals = {}, {}, []
        self.connectors, self.notes_, self.general_notes = [], [], []
        self.refs, self.utility_refs, self.revs, self.holds = [], [], [], []
        self.tags_placed = []          # (tag, edge index)
        self.callouts = {"top": [], "bottom": []}
        self._run_id = 0
        self._findings = None
        # ---- frame and areas
        m = self.M
        self.area = (m, m, w - m - self.COLW, h - m)       # drawing area
        self._frame()
        self.obstacles.append({"box": (w - m - self.COLW, m, w - m, h - m),
                               "name": "title column", "kind": "furn", "sym": "column",
                               "mounted": False})

    # ------------------------------------------------------------ text helpers
    def t(self, x, y, s, size=FS, anchor="start", weight="normal", fill=INK, internal=False):
        if internal:
            self._depth += 1
        self.txt(x, y, s, size=size, anchor=anchor, weight=weight, fill=fill)
        if internal:
            self._depth -= 1

    def vtxt(self, x, y, s, size=FS, anchor="middle", weight="normal", fill=INK):
        """Text reading bottom-to-top, centred (anchor) on (x, y); x is the
        baseline. Registered for the QA check with its rotated box."""
        tw = text_width(s, size, bold=weight in ("bold", "600"))
        y0 = y + (tw / 2 if anchor == "middle" else 0 if anchor == "start" else tw)
        self.texts.append({"box": (x - 0.74 * size, y0 - tw, x + 0.22 * size, y0),
                           "s": str(s), "internal": self._depth > 0})
        self.add(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
                 f'fill="{fill}" text-anchor="{anchor}" '
                 f'transform="rotate(-90 {x} {y})">{esc(s)}</text>')

    def _ln(self, x1, y1, x2, y2, w=W_SYM, color=LINE, dash=None):
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
                 f'stroke="{color}" stroke-width="{w}"{da}/>')

    def _poly(self, pts, fill="#ffffff", w=W_SYM, close=True, color=LINE):
        d = "M " + " L ".join(f"{x:.2f},{y:.2f}" for x, y in pts) + (" Z" if close else "")
        self.add(f'<path d="{d}" fill="{fill}" stroke="{color}" stroke-width="{w}" '
                 f'stroke-linejoin="miter"/>')

    def _obstacle(self, box, name, kind="inline", **kw):
        o = {"box": tuple(float(v) for v in box), "name": name, "kind": kind,
             "sym": kw.pop("sym", kind), "mounted": False}
        o.update(kw)
        self.obstacles.append(o)
        return o

    # ------------------------------------------------------------ colour helpers
    def line_color(self, service=None, tag=None, minor=False):
        """Colour of a pipe: explicit service, else from the line tag's
        commodity code, else process liquid (drain/vent stubs: drain grey)."""
        if not self.color:
            return LINE
        if service is None and tag:
            parsed = self.tag_format.parse(tag)
            com = parsed.get("commodity") if parsed else None
            if com is None:
                m = re.match(r'^[^-]+-([A-Z]+)-', tag)
                com = m.group(1) if m else None
            service = COMMODITY_SERVICE.get(com, None)
        if service is None:
            service = "drain" if minor else "liquid"
        if service not in SERVICE_COLORS:
            raise ValueError(f"service must be one of {list(SERVICE_COLORS)}")
        if service not in self.services_used:
            self.services_used.append(service)
        return SERVICE_COLORS[service][0]

    def _color_at(self, p):
        """Colour of an already drawn pipe that starts or ends at p."""
        for w_ in reversed(self.wires):
            if w_.get("signal") or w_.get("lead") or "color" not in w_:
                continue
            for q in (w_["pts"][0], w_["pts"][-1]):
                if abs(q[0] - p[0]) + abs(q[1] - p[1]) < 1.5:
                    return w_["color"]
        return None

    def _fill(self, key):
        return f"url(#g_{key})" if self.color else "#ffffff"

    # ------------------------------------------------------------ model helpers
    def _node(self, kind, xy, **attrs):
        nid = len(self.nodes) + 1
        self.nodes[nid] = {"id": nid, "kind": kind, "pos": _r(xy), **attrs}
        return nid

    def node_at(self, p, create=True, tol=1.2):
        best = None
        for nid, n in self.nodes.items():
            dd = abs(n["pos"][0] - p[0]) + abs(n["pos"][1] - p[1])
            if dd <= tol and (best is None or dd < best[0]):
                best = (dd, nid)
        if best:
            return best[1]
        return self._node("point", p) if create else None

    def _edge(self, a, b, run=None, minor=False, signal=False, tag=None):
        self.edges.append({"a": a, "b": b, "run": run, "minor": minor, "signal": signal,
                           "tag": tag})
        return len(self.edges) - 1

    # ------------------------------------------------------------ frame
    def _frame(self):
        w, h, m = self.w, self.h, self.M
        self.add(f'<rect x="14" y="14" width="{w-28}" height="{h-28}" fill="none" '
                 f'stroke="{LINE}" stroke-width="1.6"/>')
        self.add(f'<rect x="{m}" y="{m}" width="{w-2*m}" height="{h-2*m}" fill="none" '
                 f'stroke="{LINE}" stroke-width="1.2"/>')
        ncol, nrow = 16, 8
        self._depth += 1
        for i in range(ncol + 1):
            x = m + (w - 2 * m) * i / ncol
            for y0, y1 in ((14, m), (h - m, h - 14)):
                self._ln(x, y0, x, y1, w=0.8)
            if i < ncol:
                xc = m + (w - 2 * m) * (i + 0.5) / ncol
                for yy in (26, h - 18):
                    self.t(xc, yy, str(i + 1), size=9, anchor="middle", fill=SUB)
        for j in range(nrow + 1):
            y = m + (h - 2 * m) * j / nrow
            for x0, x1 in ((14, m), (w - m, w - 14)):
                self._ln(x0, y, x1, y, w=0.8)
            if j < nrow:
                yc = m + (h - 2 * m) * (j + 0.5) / nrow + 3
                for xx in (22, w - 22):
                    self.t(xx, yc, "ABCDEFGH"[j], size=9, anchor="middle", fill=SUB)
        self._depth -= 1
        x0 = w - m - self.COLW
        self._ln(x0, m, x0, h - m, w=1.2)

    # ------------------------------------------------------------ sheet content
    def note(self, text):
        """Add a numbered note to the notes block; returns 'NOTE n' to write
        next to the item in the body (SH-06)."""
        self.notes_.append(text)
        return f"NOTE {len(self.notes_)}"

    def general_note(self, text):
        self.general_notes.append(text)

    def ref_drawing(self, title, number):
        self.refs.append((title, number))

    def utility_pid(self, code, number):
        self.utility_refs.append((code, number))

    def revision(self, rev, date, desc, by="", chk="", app=""):
        self.revs.append((rev, date, desc, by, chk, app))

    def note_at(self, x, y, n, anchor="start"):
        """Write 'NOTE n' in the body (n = int or the string returned by note())."""
        s = n if isinstance(n, str) else f"NOTE {n}"
        return self.label_clear(x, y, s, size=FS, anchor=anchor, weight="bold")

    def hold(self, box, text="HOLD"):
        """Revision cloud with HOLD (SH-05) around box = (x0, y0, x1, y1)."""
        x0, y0, x1, y1 = box
        r = 9
        pts = []
        for x in _frange(x0, x1, 2 * r):
            pts.append(f"A {r} {r} 0 0 1 {min(x + 2*r, x1):.1f},{y0:.1f}")
        top = " ".join(pts)
        right = " ".join(f"A {r} {r} 0 0 1 {x1:.1f},{min(y + 2*r, y1):.1f}"
                         for y in _frange(y0, y1, 2 * r))
        bot = " ".join(f"A {r} {r} 0 0 1 {max(x - 2*r, x0):.1f},{y1:.1f}"
                       for x in _frange_down(x1, x0, 2 * r))
        left = " ".join(f"A {r} {r} 0 0 1 {x0:.1f},{max(y - 2*r, y0):.1f}"
                        for y in _frange_down(y1, y0, 2 * r))
        self.add(f'<path d="M {x0},{y0} {top} {right} {bot} {left} Z" fill="none" '
                 f'stroke="{HOLD}" stroke-width="1.1"/>')
        self.t(x1 + 4, y0 + 10, text, size=FS, weight="bold", fill=HOLD)
        self.holds.append(text)

    # ------------------------------------------------------------ callouts
    def callout(self, eq_tag, name, data, where=None, x=None):
        """Equipment callout (ID-03): tag and name, then measurable data as
        (label, value) pairs. Static equipment along the top of the sheet,
        rotating equipment along the bottom (where=None picks by type)."""
        eq = self.equipment.get(eq_tag, {})
        if where is None:
            where = "bottom" if eq.get("rotating") else "top"
        box = eq.get("box")
        cx = x if x is not None else ((box[0] + box[2]) / 2 if box else self.area[0] + 200)
        lines = [(f"{k:<10s}: {v}" if k else v) for k, v in data]
        wmax = max([text_width(eq_tag, 11, True), text_width(name, FS)] +
                   [len(s) * 5.4 for s in lines]) + 6
        hgt = 15 + 13 + 12 * len(lines)
        y = self.area[1] + 22 if where == "top" else self.area[3] - hgt - 8
        x0 = cx - wmax / 2
        for (a, b) in self.callouts[where]:
            if x0 < b + 18 and x0 + wmax > a - 18:
                x0 = b + 24
        x0 = max(self.area[0] + 12, min(x0, self.area[2] - wmax - 12))
        self.callouts[where].append((x0, x0 + wmax))
        xc = x0 + wmax / 2
        self._depth += 1              # callout text lives inside the callout's own box
        self.t(xc, y, eq_tag, size=11, anchor="middle", weight="bold")
        tw = text_width(eq_tag, 11, True)
        self._ln(xc - tw / 2, y + 3, xc + tw / 2, y + 3, w=1)
        self.t(xc, y + 15, name.upper(), size=FS, anchor="middle")
        for i, s in enumerate(lines):
            self.add(f'<text x="{x0:.1f}" y="{y + 29 + 12*i:.1f}" font-size="8.8" '
                     f'fill="{INK}" xml:space="preserve" '
                     f'font-family="Consolas, Menlo, monospace">{esc(s)}</text>')
            self.texts.append({"box": (x0, y + 22 + 12 * i, x0 + len(s) * 5.4,
                                       y + 31 + 12 * i), "s": s, "internal": True})
        self._depth -= 1
        self._obstacle((x0 - 4, y - 14, x0 + wmax + 4, y + hgt - 6), f"callout {eq_tag}",
                       kind="furn")
        if eq_tag in self.equipment:
            self.equipment[eq_tag]["callout"] = {"NAME": name, **dict(data)}
        return (x0, y - 14, x0 + wmax, y + hgt)

    # ================================================================ equipment
    def _equip(self, tag, kind, box, geom, rotating=False, sym=None):
        if tag in self.equipment:
            self._dup_tags = getattr(self, "_dup_tags", []) + [tag]
        o = self._obstacle(box, f"{tag} ({kind})", kind="eq", sym=sym or "pid_" + kind)
        eq = {"tag": tag, "kind": kind, "box": o["box"], "geom": geom, "rotating": rotating,
              "callout": None, "levels": {}, "nozzles": [], "_obs": o}
        self.equipment[tag] = eq
        return eq

    def _grow(self, eq, p):
        o = eq["_obs"]
        x0, y0, x1, y1 = o["box"]
        o["box"] = (min(x0, p[0]), min(y0, p[1]), max(x1, p[0]), max(y1, p[1]))
        eq["box"] = o["box"]

    def _eq_tag(self, x, y, tag, size=13):
        self.t(x, y, tag, size=size, anchor="middle", weight="bold")
        tw = text_width(tag, size, True)
        self._ln(x - tw / 2, y + 3, x + tw / 2, y + 3, w=1)

    def vessel_h(self, x, y, w, h, tag, levels=None, tag_pos="inside", boot=None):
        """Horizontal drum with 2:1 heads. levels = {'HHLL': 0.85, 'HLL': .7,
        'NLL': .5, 'LLL': .3, 'LLLL': .15} as fraction of the diameter from the
        bottom (VS-02). Nozzles with nozzle(eq, 'top'|'bottom', f) or
        nozzle(eq, 'left'|'right', f) (f from top to bottom on a head)."""
        hw = h / 4.0
        d = (f"M {x+hw},{y} L {x+w-hw},{y} A {hw} {h/2} 0 0 1 {x+w-hw},{y+h} "
             f"L {x+hw},{y+h} A {hw} {h/2} 0 0 1 {x+hw},{y} Z")
        self.add(f'<path d="{d}" fill="{self._fill('vessel')}" stroke="{LINE}" stroke-width="{W_EQ}"/>')
        for xx in (x + hw, x + w - hw):
            self._ln(xx, y, xx, y + h, w=0.6, color=HAIR)
        eq = self._equip(tag, "vessel_h", (x, y, x + w, y + h),
                         {"x": x, "y": y, "w": w, "h": h, "hw": hw})
        if levels:
            self._levels(eq, levels, x + hw + 6, x + w - hw - 6, y, h)
        if tag_pos == "inside":
            self._eq_tag(x + w / 2, y + h * 0.42, tag)
        return eq

    def vessel_v(self, x, y, w, h, tag, levels=None, tag_pos="below", demister=False,
                 fill="vessel"):
        """Vertical vessel / KO drum / column shell with 2:1 heads."""
        hh = w / 4.0
        d = (f"M {x},{y+hh} A {w/2} {hh} 0 0 1 {x+w},{y+hh} L {x+w},{y+h-hh} "
             f"A {w/2} {hh} 0 0 1 {x},{y+h-hh} Z")
        self.add(f'<path d="{d}" fill="{self._fill(fill)}" stroke="{LINE}" stroke-width="{W_EQ}"/>')
        for yy in (y + hh, y + h - hh):
            self._ln(x, yy, x + w, yy, w=0.6, color=HAIR)
        if demister:
            dy = y + hh + 10
            self.add(f'<rect x="{x+3}" y="{dy}" width="{w-6}" height="8" fill="none" '
                     f'stroke="{LINE}" stroke-width="0.8" stroke-dasharray="3,2"/>')
        eq = self._equip(tag, "vessel_v", (x, y, x + w, y + h),
                         {"x": x, "y": y, "w": w, "h": h, "hh": hh})
        if levels:
            self._levels(eq, levels, x + 6, x + w - 6, y + hh, h - 2 * hh)
        if tag_pos == "inside":
            self._eq_tag(x + w / 2, y + h * 0.5, tag, size=12)
        elif tag_pos == "below":
            self._eq_tag(x + w / 2, y + h + 34, tag, size=12)
        return eq

    def column(self, x, y, w, h, tag, trays=(), levels=None, tag_pos="below"):
        """Tray column: a vertical vessel with the trays that matter drawn and
        numbered (top tray, feed tray, bottom tray, draw-off and instrument
        trays), e.g. trays=[(0.08, "1"), (0.55, "18 FEED"), (0.86, "30")] with
        the fraction measured down the straight shell. levels = sump levels."""
        eq = self.vessel_v(x, y, w, h, tag, levels=levels, tag_pos=tag_pos, fill="column")
        eq["column"] = True
        hh = eq["geom"]["hh"]
        for i, (f, lab) in enumerate(trays):
            yy = y + hh + (h - 2 * hh) * f
            left = i % 2 == 0                        # downcomers alternate sides
            xa, xb = (x, x + w * 0.72) if left else (x + w * 0.28, x + w)
            self._ln(xa, yy, xb, yy, w=1.1)
            dx = x + w * 0.72 if left else x + w * 0.28
            self._ln(dx, yy, dx, yy + 9, w=0.8)     # downcomer lip
            self.t(x + w / 2, yy - 4, lab, size=8, anchor="middle", fill=SUB, internal=True)
        return eq

    def tank(self, x, y, w, h, tag, roof="cone", levels=None):
        """Atmospheric tank: roof 'cone' | 'dome' | 'open'."""
        r = h * 0.1
        if roof == "dome":
            d = f"M {x},{y+r} Q {x+w/2},{y-r*0.6} {x+w},{y+r} L {x+w},{y+h} L {x},{y+h} Z"
        elif roof == "open":
            d = f"M {x},{y+r} L {x},{y+h} L {x+w},{y+h} L {x+w},{y+r}"
        else:
            d = f"M {x},{y+r} L {x+w/2},{y} L {x+w},{y+r} L {x+w},{y+h} L {x},{y+h} Z"
        self.add(f'<path d="{d}" fill="{self._fill('tank')}" stroke="{LINE}" stroke-width="{W_EQ}"/>')
        eq = self._equip(tag, "tank", (x, y, x + w, y + h),
                         {"x": x, "y": y, "w": w, "h": h, "r": r, "roof": roof})
        if levels:
            self._levels(eq, levels, x + 6, x + w - 6, y + r, h - r)
        self._eq_tag(x + w / 2, y + h * 0.45, tag, size=12)
        return eq

    def _levels(self, eq, levels, xa, xb, top, height):
        eq["levels"] = dict(levels)
        for name, f in sorted(levels.items(), key=lambda kv: -kv[1]):
            yy = top + height * (1 - f)
            self._ln(xa, yy, xb - 34, yy, w=0.7, color=SUB, dash="4,3")
            self.t(xb, yy + 3, name, size=8.5, anchor="end", fill=SUB, internal=True)

    def hx_st(self, x, y, w, tag, h=40):
        """Shell-and-tube exchanger, horizontal. Nozzles: 'top'/'bottom' with f
        along the shell (shell side), 'left'/'right' on the channel ends and
        'left-top', 'left-bottom', 'right-top', 'right-bottom' on the channel
        heads (tube side vents, drains, condensate)."""
        ch = h * 0.5
        self.add(f'<rect x="{x+ch}" y="{y}" width="{w-2*ch}" height="{h}" '
                 f'fill="{self._fill("hx")}" stroke="{LINE}" stroke-width="{W_EQ}"/>')
        for xx, sw in ((x + ch, 0), (x + w - ch, 1)):
            self.add(f'<path d="M {xx},{y} A {ch} {h/2} 0 0 {sw} {xx},{y+h} Z" '
                     f'fill="{self._fill("hx")}" stroke="{LINE}" stroke-width="{W_EQ}"/>')
        self._ln(x + ch, y + h * 0.5, x + w - ch, y + h * 0.5, w=0.8, color=SUB)
        eq = self._equip(tag, "hx", (x, y, x + w, y + h),
                         {"x": x, "y": y, "w": w, "h": h, "ch": ch})
        self.t(x + w / 2, y + h + 16, tag, size=10.5, anchor="middle", weight="bold")
        return eq

    def pump_c(self, cx, cy, tag, facing="right", r=17, driver="M", tag_pos="below"):
        """Centrifugal pump, P&ID style: casing circle, tangential discharge
        nozzle rising on the facing side, base, motor (M) below.
        Returns the equipment dict with 'suction', 'discharge', 'motor' points."""
        s_ = 1 if facing == "right" else -1
        self._poly([(cx - r, cy + r + 7), (cx + r, cy + r + 7), (cx, cy + 2)], w=W_EQ)
        self.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{self._fill("rot")}" stroke="{LINE}" '
                 f'stroke-width="{W_EQ}"/>')
        xo, xi = cx + s_ * r, cx + s_ * (r - 9)
        top = cy - r - 12
        self.add(f'<path d="M {xo},{cy} L {xo},{top} L {xi},{top} L {xi},{cy - math.sqrt(max(r*r-(r-9)**2, 0)):.2f}" '
                 f'fill="#ffffff" stroke="{LINE}" stroke-width="{W_EQ}"/>')
        dis = ((xo + xi) / 2, top - 4)
        self._ln(xi - 2 * s_, top, xo + 2 * s_, top, w=W_SYM)
        self._ln(xi - 2 * s_, top - 4, xo + 2 * s_, top - 4, w=W_SYM)
        sx = cx - s_ * (r + 10)
        self._ln(cx - s_ * r, cy, sx, cy, w=W_MAJ)
        self._ln(sx, cy - 5, sx, cy + 5, w=W_SYM)
        suc = (sx, cy)
        mot = None
        if driver:
            my = cy + r + 26
            self._ln(cx, cy + r + 7, cx, my - 10, w=W_SYM)
            self.add(f'<circle cx="{cx}" cy="{my}" r="10" fill="#ffffff" stroke="{LINE}" '
                     f'stroke-width="{W_SYM}"/>')
            self.t(cx, my + 3.5, driver, size=9.5, anchor="middle", weight="bold", internal=True)
            mot = (cx, my + 10)
        bx = (min(cx - r, sx), top - 6, max(cx + r, xo) + 2, mot[1] if mot else cy + r + 8)
        eq = self._equip(tag, "pump_c", bx, {"cx": cx, "cy": cy, "r": r, "facing": facing},
                         rotating=True)
        eq.update({"suction": suc, "discharge": dis, "motor": mot})
        n1 = self._node("nozzle", suc, owner=tag, nkind="suction")
        n2 = self._node("nozzle", dis, owner=tag, nkind="discharge")
        eq["nozzles"] += [n1, n2]
        if mot:
            eq["motor_node"] = self._node("motor", mot, owner=tag)
        if tag_pos == "below":
            self._eq_tag(cx, bx[3] + 16, tag, size=11)
        elif tag_pos == "side":                 # beside the motor, suction side
            tw = text_width(tag, 11, True)
            xx = cx - s_ * (r + 16 + tw / 2)
            self._eq_tag(xx, (mot[1] if mot else cy + r) - 2, tag, size=11)
        return eq

    def compressor(self, cx, cy, tag, flow="right", driver="M", kind="compressor", w=54, h=56,
                   tag_pos="above"):
        """Centrifugal compressor or blower (kind 'compressor' | 'blower'): the
        tapered casing, suction on the wide side, discharge on the narrow side,
        driver below. Returns the equipment dict with 'suction', 'discharge'
        and 'motor' points (PU-10: a suction knock-out drum trips it)."""
        s_ = 1 if flow == "right" else -1
        xi, xo = cx - s_ * w / 2, cx + s_ * w / 2
        self.add(f'<path d="M {xi},{cy-h/2} L {xo},{cy-h/4} L {xo},{cy+h/4} L {xi},{cy+h/2} Z" '
                 f'fill="{self._fill("rot")}" stroke="{LINE}" stroke-width="{W_EQ}" '
                 f'stroke-linejoin="round"/>')
        if driver:
            self._ln(cx, cy + h * 0.36, cx, cy + h / 2 + 16, w=W_SYM)
            self.add(f'<circle cx="{cx}" cy="{cy+h/2+26}" r="10" fill="#ffffff" stroke="{LINE}" '
                     f'stroke-width="{W_SYM}"/>')
            self.t(cx, cy + h / 2 + 29.5, driver, size=9.5, anchor="middle", weight="bold",
                   internal=True)
        suc, dis = (xi, cy), (xo, cy)
        bx = (cx - w / 2 - 2, cy - h / 2 - 2, cx + w / 2 + 2, cy + h / 2 + (36 if driver else 2))
        eq = self._equip(tag, kind, bx, {"cx": cx, "cy": cy, "w": w, "h": h}, rotating=True)
        eq.update({"suction": suc, "discharge": dis, "motor": (cx, bx[3])})
        eq["nozzles"] += [self._node("nozzle", suc, owner=tag, nkind="suction"),
                          self._node("nozzle", dis, owner=tag, nkind="discharge")]
        if driver:
            eq["motor_node"] = self._node("motor", (cx, bx[3]), owner=tag)
        ty = cy - h / 2 - 12 if tag_pos == "above" else bx[3] + 16
        self._eq_tag(cx, ty, tag, size=11)
        return eq

    def pump_pd(self, cx, cy, tag, facing="right", r=17, driver="M", ptype="rotary"):
        """Positive-displacement pump (rotary, reciprocating, metering).
        Suction and discharge are horizontal on either side (PU-06: needs a
        discharge relief valve and a check valve)."""
        s_ = 1 if facing == "right" else -1
        self._poly([(cx - r, cy + r + 7), (cx + r, cy + r + 7), (cx, cy + 2)], w=W_EQ)
        self.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{self._fill("rot")}" stroke="{LINE}" '
                 f'stroke-width="{W_EQ}"/>')
        if ptype == "reciprocating":
            self.add(f'<rect x="{cx-7}" y="{cy-6}" width="14" height="12" fill="none" '
                     f'stroke="{LINE}" stroke-width="{W_SYM}"/>')
        elif ptype == "metering":
            self.add(f'<path d="M {cx-8},{cy} A 8 8 0 0 1 {cx+8},{cy}" fill="none" '
                     f'stroke="{LINE}" stroke-width="{W_SYM}"/>')
            self._ln(cx - 8, cy, cx + 8, cy)
        else:
            for k in (-1, 1):
                self.add(f'<circle cx="{cx + k*5}" cy="{cy}" r="5" fill="none" '
                         f'stroke="{LINE}" stroke-width="{W_SYM}"/>')
        suc = (cx - s_ * (r + 10), cy)
        dis = (cx + s_ * (r + 10), cy)
        for p_, q_ in ((suc, (cx - s_ * r, cy)), (dis, (cx + s_ * r, cy))):
            self._ln(p_[0], p_[1], q_[0], q_[1], w=W_MAJ)
            self._ln(p_[0], cy - 5, p_[0], cy + 5)
        mot = None
        if driver:
            my = cy + r + 26
            self._ln(cx, cy + r + 7, cx, my - 10)
            self.add(f'<circle cx="{cx}" cy="{my}" r="10" fill="#ffffff" stroke="{LINE}" '
                     f'stroke-width="{W_SYM}"/>')
            self.t(cx, my + 3.5, driver, size=9.5, anchor="middle", weight="bold", internal=True)
            mot = (cx, my + 10)
        bx = (min(suc[0], dis[0]), cy - r - 2, max(suc[0], dis[0]), mot[1] if mot else cy + r + 8)
        eq = self._equip(tag, "pump_pd", bx, {"cx": cx, "cy": cy, "r": r}, rotating=True)
        eq.update({"suction": suc, "discharge": dis, "motor": mot})
        eq["nozzles"] += [self._node("nozzle", suc, owner=tag, nkind="suction"),
                          self._node("nozzle", dis, owner=tag, nkind="discharge")]
        if mot:
            eq["motor_node"] = self._node("motor", mot, owner=tag)
        self._eq_tag(cx, bx[3] + 16, tag, size=11)
        return eq

    # ------------------------------------------------------------ nozzles
    def _outline(self, eq, side, f):
        g, k = eq["geom"], eq["kind"]
        if k == "vessel_h":
            x, y, w, h, hw = g["x"], g["y"], g["w"], g["h"], g["hw"]
            if side in ("top", "bottom"):
                return (x + w * f, y if side == "top" else y + h)
            yy = y + h * f
            dx = hw * math.sqrt(max(0.0, 1 - ((yy - y - h / 2) / (h / 2)) ** 2))
            return (x + hw - dx, yy) if side == "left" else (x + w - hw + dx, yy)
        if k == "vessel_v":
            x, y, w, h, hh = g["x"], g["y"], g["w"], g["h"], g["hh"]
            if side in ("left", "right"):
                return (x if side == "left" else x + w, y + h * f)
            xx = x + w * f
            dy = hh * math.sqrt(max(0.0, 1 - ((xx - x - w / 2) / (w / 2)) ** 2))
            return (xx, y + hh - dy) if side == "top" else (xx, y + h - hh + dy)
        if k == "tank":
            x, y, w, h, r = g["x"], g["y"], g["w"], g["h"], g["r"]
            if side in ("left", "right"):
                return (x if side == "left" else x + w, y + h * f)
            xx = x + w * f
            if side == "bottom":
                return (xx, y + h)
            if g["roof"] == "cone":
                return (xx, y + r * abs(xx - x - w / 2) / (w / 2))
            return (xx, y + r * (1 - 0.8 * (1 - ((xx - x - w / 2) / (w / 2)) ** 2)))
        if k == "hx":
            x, y, w, h, ch = g["x"], g["y"], g["w"], g["h"], g["ch"]
            if side in ("left-top", "left-bottom", "right-top", "right-bottom"):
                end, ud = side.split("-")             # nozzle on a channel head
                cx_ = x + ch if end == "left" else x + w - ch
                xx = cx_ - ch * 0.55 if end == "left" else cx_ + ch * 0.55
                dy = (h / 2) * math.sqrt(max(0.0, 1 - ((xx - cx_) / ch) ** 2))
                return (xx, y + h / 2 - dy if ud == "top" else y + h / 2 + dy)
            if side in ("top", "bottom"):
                return (x + ch + (w - 2 * ch) * f, y if side == "top" else y + h)
            return (x, y + h / 2) if side == "left" else (x + w, y + h / 2)
        raise ValueError(f"no nozzles defined for {k}")

    def nozzle(self, eq, side, f=0.5, kind="process", size=None, label=None, length=18,
               flange=True):
        """Nozzle stub on an equipment outline; returns its free end (route or
        run from there). kind: inlet | outlet | vent | drain | manway | psv |
        instrument | process | overflow | spare (VS-03). label e.g. 'N1', 'MH'."""
        p = self._outline(eq, side, f)
        base = side.split("-")[-1]                   # 'left-top' -> 'top'
        d = {"top": (0, -1), "bottom": (0, 1), "left": (-1, 0), "right": (1, 0)}[base]
        q = (p[0] + d[0] * length, p[1] + d[1] * length)
        self._ln(p[0], p[1], q[0], q[1], w=W_MAJ if kind not in ("instrument",) else W_SYM)
        if flange:
            n = _left_normal(d)
            for k in (0, 4):
                c = (q[0] - d[0] * k, q[1] - d[1] * k)
                self._ln(c[0] - n[0] * 5, c[1] - n[1] * 5, c[0] + n[0] * 5, c[1] + n[1] * 5)
        if kind == "manway":
            n = _left_normal(d)
            self._poly([(q[0] - n[0] * 14, q[1] - n[1] * 14), (q[0] + n[0] * 14, q[1] + n[1] * 14),
                        (q[0] + n[0] * 14 + d[0] * 5, q[1] + n[1] * 14 + d[1] * 5),
                        (q[0] - n[0] * 14 + d[0] * 5, q[1] - n[1] * 14 + d[1] * 5)])
        txt = " ".join(s for s in (size, label) if s)
        if txt:
            if base in ("top", "bottom"):
                # beside the flange end, right side first, left if that is taken
                off = 19 if kind == "manway" else 8
                yy = q[1] + 3 if base == "top" else q[1] - 1
                tw = text_width(txt, 8.5)
                placed = False
                for sx in (1, -1):
                    x0 = q[0] + off if sx > 0 else q[0] - off - tw
                    if self._clear((x0, yy - 6.5, x0 + tw, yy + 2)):
                        self.t(q[0] + sx * off, yy, txt, size=8.5, fill=SUB,
                               anchor="start" if sx > 0 else "end")
                        placed = True
                        break
                if not placed:
                    self.t(q[0] + off, yy, txt, size=8.5, fill=SUB)
            else:
                self.t(q[0] + (4 if side == "right" else -4), q[1] + 15, txt, size=8.5,
                       anchor="start" if side == "right" else "end", fill=SUB)
        # the stub gets its own thin keep-out box: the vessel keeps its true outline
        hw_ = 15 if kind == "manway" else 5.5
        if base in ("top", "bottom"):
            nb = (q[0] - hw_, min(p[1], q[1]), q[0] + hw_, max(p[1], q[1]))
        else:
            nb = (min(p[0], q[0]), q[1] - hw_, max(p[0], q[0]), q[1] + hw_)
        self._obstacle(nb, f"{eq['tag']} nozzle {label or kind}", kind="eq", sym="pid_nozzle")
        nid = self._node("nozzle", q, owner=eq["tag"], nkind=kind, size=size, label=label,
                         side=side)
        eq["nozzles"].append(nid)
        return q

    # ================================================================ instruments
    def balloon(self, cx, cy, func, loop, loc="field", kind="discrete", extra=None,
                extra_pos="right", r=None):
        """ISA-5.1 instrument bubble (IN-01, IN-02).
        kind: discrete (circle) | dcs (circle in square, shared display) |
              plc (diamond in square) | sis (diamond in square, SIS/interlock) |
              computer (hexagon)
        loc:  field (no line) | central (line, control room) | local (double
              line, local panel) | behind (dashed line, inaccessible)
        extra: text beside the bubble: alarm letters 'H/L', 'A1', 'SIS'..."""
        r = r or (17 if kind in ("plc", "sis") else
                  15 if len(func) >= 4 or len(loop) >= 5 else 14)
        sq = r
        if kind in ("dcs", "plc", "sis"):
            self.add(f'<rect x="{cx-sq}" y="{cy-sq}" width="{2*sq}" height="{2*sq}" '
                     f'fill="#ffffff" stroke="{LINE}" stroke-width="{W_SYM}"/>')
        if kind in ("plc", "sis"):
            self._poly([(cx, cy - sq), (cx + sq, cy), (cx, cy + sq), (cx - sq, cy)])
        elif kind == "computer":
            k = r * 1.08
            self._poly([(cx - k, cy), (cx - k / 2, cy - k * 0.87), (cx + k / 2, cy - k * 0.87),
                        (cx + k, cy), (cx + k / 2, cy + k * 0.87), (cx - k / 2, cy + k * 0.87)])
        else:
            self.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#ffffff" stroke="{LINE}" '
                     f'stroke-width="{W_SYM}"/>')
        half = r * (0.7 if kind in ("plc", "sis") else 1.0)
        if loc == "central":
            self._ln(cx - half, cy, cx + half, cy, w=0.9)
        elif loc == "local":
            for k in (-1.5, 1.5):
                self._ln(cx - half, cy + k, cx + half, cy + k, w=0.8)
        elif loc == "behind":
            self._ln(cx - half, cy, cx + half, cy, w=0.9, dash="3,2")
        self._depth += 1
        for yy, s_, wt in ((cy - 2.5, func, "bold"), (cy + 9.5, loop, "normal")):
            self.texts.append({"box": (cx - 12, yy - 6.3, cx + 12, yy + 1.9), "s": s_,
                               "internal": True})
            self.add(f'<text x="{cx}" y="{yy}" font-size="8.5" font-weight="{wt}" fill="{INK}" '
                     f'text-anchor="middle" stroke="#ffffff" stroke-width="2.6" '
                     f'paint-order="stroke">{esc(s_)}</text>')
        self._depth -= 1
        if extra:
            if extra_pos == "right":
                self.t(cx + r + 3, cy - r + 8, extra, size=8.5)
            else:
                self.t(cx - r - 3, cy - r + 8, extra, size=8.5, anchor="end")
        tag = f"{func}-{loop}"
        o = self._obstacle((cx - r, cy - r, cx + r, cy + r), f"instrument {tag}", kind="inst")
        nid = self._node("instrument", (cx, cy), tag=tag, func=func, loop=loop, loc=loc, extra=extra,
                         ikind=kind)
        info = {"tag": tag, "func": func, "loop": loop, "loc": loc, "kind": kind,
                "cx": cx, "cy": cy, "r": r, "node": nid, "box": o["box"]}
        self.instruments.setdefault(tag, []).append(info)
        return info

    def instrument_on(self, p, func, loop, direction="up", dist=46, **kw):
        """Instrument connected to a nozzle or pipe point p by a process lead
        (impulse line), the bubble dist px away in `direction`."""
        d = _unit(direction)
        r = kw.get("r") or 14
        c = (p[0] + d[0] * dist, p[1] + d[1] * dist)
        self._lead(p, (c[0] - d[0] * r, c[1] - d[1] * r))
        b = self.balloon(c[0], c[1], func, loop, **kw)
        self._edge(self.node_at(p), b["node"], minor=True)
        return b

    def _lead(self, a, b):
        self.add(f'<line x1="{a[0]:.2f}" y1="{a[1]:.2f}" x2="{b[0]:.2f}" y2="{b[1]:.2f}" '
                 f'stroke="{LINE}" stroke-width="{W_SIG}"/>')
        self.wires.append({"pts": [tuple(a), tuple(b)], "id": len(self.wires) + 1,
                           "lead": True})

    def _port(self, ref, toward):
        """Point on an instrument bubble (or a plain point) facing `toward`."""
        if isinstance(ref, dict) and "cx" in ref:
            cx, cy, r = ref["cx"], ref["cy"], ref["r"]
            dx, dy = toward[0] - cx, toward[1] - cy
            if abs(dx) >= abs(dy):
                return (cx + math.copysign(r, dx), cy)
            return (cx, cy + math.copysign(r, dy))
        return tuple(ref)

    def _ref_node(self, ref):
        if isinstance(ref, dict) and "node" in ref:
            return ref["node"]
        best = None
        for nid, n in self.nodes.items():
            if n["kind"] in ("instrument", "motor", "cv", "onoff", "regulator"):
                dd = math.hypot(n["pos"][0] - ref[0], n["pos"][1] - ref[1])
                if dd < 32 and (best is None or dd < best[0]):
                    best = (dd, nid)
        return best[1] if best else self.node_at(ref)

    def sig(self, a, b, kind="electric", arrow=True, via=None, start=None, end=None,
            label=None):
        """Instrument signal from a to b (IN-03, IN-04), routed automatically.
        a / b: a bubble returned by balloon(), a control-valve actuator tip
        (run.points['FV-0110']), a motor point (pump['motor']) or any point.
        kind: electric (dashed) | pneumatic (//) | software (o) | capillary (x)
        | hydraulic | mechanical. Arrow points into b (the receiver)."""
        pa0 = a if not isinstance(a, dict) else (a["cx"], a["cy"])
        pb0 = b if not isinstance(b, dict) else (b["cx"], b["cy"])
        pa = self._port(a, (via[0] if via else pb0))
        pb = self._port(b, (via[-1] if via else pa0))
        legs = [pa] + [tuple(v) for v in (via or [])] + [pb]
        path = []
        for i in range(len(legs) - 1):
            self._runs = (None, None)
            seg = self._route_leg(legs[i], legs[i + 1], start if i == 0 else None,
                                  end if i == len(legs) - 2 else None)
            path += seg if not path else seg[1:]
        path = _simplify(path)
        d = "M " + " L ".join(f"{x:.2f},{y:.2f}" for x, y in path)
        dash = {"electric": "5,3", "software": None, "pneumatic": None, "capillary": None,
                "hydraulic": "8,2,2,2", "mechanical": None}.get(kind, "5,3")
        da = f' stroke-dasharray="{dash}"' if dash else ""
        m = ""
        if arrow:
            if "__sigarrow" not in self._mk:
                self.add('<defs><marker id="pidSig" viewBox="0 0 10 10" refX="9" refY="5" '
                         'markerUnits="userSpaceOnUse" markerWidth="8" markerHeight="8" '
                         f'orient="auto-start-reverse"><path d="M 0,0 L 10,5 L 0,10 z" '
                         f'fill="{LINE}"/></marker></defs>')
                self._mk = dict(self._mk, __sigarrow="pidSig")
            m = ' marker-end="url(#pidSig)"'
        self.add(f'<path d="{d}" fill="none" stroke="{LINE}" stroke-width="{W_SIG}"{da}{m}/>')
        self._sig_marks(path, kind)
        self.wires.append({"pts": path, "id": len(self.wires) + 1, "signal": True})
        na, nb = self._ref_node(a if isinstance(a, dict) else pa0), \
            self._ref_node(b if isinstance(b, dict) else pb0)
        self.signals.append({"a": na, "b": nb, "kind": kind})
        self._edge(na, nb, signal=True)
        if label:
            (x1, y1), (x2, y2) = max(zip(path, path[1:]),
                                     key=lambda s_: abs(s_[1][0] - s_[0][0]))
            self.t((x1 + x2) / 2, y1 + 13, label, size=8.5, anchor="middle")
        return path

    def _sig_marks(self, path, kind):
        if kind not in ("pneumatic", "software", "capillary"):
            return
        for (x1, y1), (x2, y2) in zip(path, path[1:]):
            L = math.hypot(x2 - x1, y2 - y1)
            if L < 30:
                continue
            ux, uy = (x2 - x1) / L, (y2 - y1) / L
            nx, ny = -uy, ux
            for s_ in _frange(18, L - 12, 36):
                cx, cy = x1 + ux * s_, y1 + uy * s_
                if kind == "pneumatic":
                    for k in (-2.5, 2.5):
                        a = (cx + ux * k - nx * 4 - ux * 2, cy + uy * k - ny * 4 - uy * 2)
                        b = (cx + ux * k + nx * 4 + ux * 2, cy + uy * k + ny * 4 + uy * 2)
                        self._ln(a[0], a[1], b[0], b[1], w=W_SIG)
                elif kind == "software":
                    self.add(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="2.2" fill="#ffffff" '
                             f'stroke="{LINE}" stroke-width="{W_SIG}"/>')
                else:
                    for k in (-1, 1):
                        self._ln(cx - 3, cy - 3 * k, cx + 3, cy + 3 * k, w=W_SIG)

    def interlock(self, cx, cy, number, ref=None, kind="sis"):
        """Interlock / SIF block (IN-08): diamond in square with I-number,
        e.g. interlock(x, y, 'I-0104'); ref = cause & effect reference."""
        func, _, loop = number.partition("-")
        return self.balloon(cx, cy, func or "I", loop or number, kind=kind, loc="central",
                            extra=ref)

    # ================================================================ piping
    def pipe(self, a, b, tag=None, minor=False, arrow=True, start=None, end=None, via=None,
             tag_side=1, service=None):
        """Process line between two points (nozzles, run ends), routed
        automatically. tag = line tag written once on this line (LN-02).
        service (coloured sheets): liquid | gas | flare | steam | condensate |
        cw | drain | utility; default from the tag, else from the run it joins."""
        if service is None and not tag:
            col = self._color_at(a) or self._color_at(b) or self.line_color(None, None, minor)
        else:
            col = self.line_color(service, tag, minor)
        path = self.route(a, b, color=col, arrow=arrow, main=not minor, start=start,
                          end=end, via=via)
        self.wires[-1]["color"] = col
        self._run_id += 1
        rid = self._run_id
        ei = self._edge(self.node_at(a), self.node_at(b), run=rid, minor=minor, tag=tag)
        if tag:
            self._check_tag_syntax(tag)
            self._place_tag(tag, path, [], ei, side=tag_side)
        return path

    def _check_tag_syntax(self, tag):
        pass

    def run(self, start, direction, items, tag=None, minor=False, arrow=True, gap=12,
            tail=22, label_side=1, tag_side=1, service=None):
        """Straight pipe run with inline items (valves, fittings, instruments,
        drains, tees), drawn in flow order from `start`. Use Turn('up') to bend.
        tag = line tag of the first pipe piece (others via Reducer/SpecBreak
        tag=). Returns a RunResult: .start, .end, .points[name] (tees, control
        valve actuator tips by tag, instrument bubbles by 'PI-0112')."""
        if not self.detailed:
            items = [el for el in items if el.kind not in CONCEPTUAL_SKIPS]
        self._run_id += 1
        rid = self._run_id
        d = _unit(direction)
        cur = tuple(start)
        path, place, s_pos = [cur], [], 0.0
        for el in items:
            if isinstance(el, Gap):
                cur = (cur[0] + d[0] * el.length, cur[1] + d[1] * el.length)
                s_pos += el.length
                continue
            if isinstance(el, Turn):
                path.append(cur)
                d = _unit(el.direction)
                continue
            if isinstance(el, (Label, Arrow)):
                c = (cur[0] + d[0] * 8, cur[1] + d[1] * 8)
                place.append((el, c, d, s_pos + 8))
                continue
            g = gap
            c = (cur[0] + d[0] * (g + el.length / 2), cur[1] + d[1] * (g + el.length / 2))
            place.append((el, c, d, s_pos + g + el.length / 2))
            cur = (c[0] + d[0] * el.length / 2, c[1] + d[1] * el.length / 2)
            s_pos += g + el.length
        last = next((el for el in reversed(items) if not isinstance(el, (Label, Arrow))), None)
        if isinstance(last, Tee):
            # a header ends at its last branch: no pipe sticking out past the tee
            tee_c = place[-1][1] if place and place[-1][0] is last else None
            end = tee_c if tee_c else cur
        else:
            end = (cur[0] + d[0] * tail, cur[1] + d[1] * tail)
        path.append(end)
        path = _simplify(path)
        if service is None and not tag:
            col = self._color_at(start) or self.line_color(None, None, minor)
        else:
            col = self.line_color(service, tag, minor)
        self._run_color = col
        self.stream("M " + " L ".join(f"{x:.2f},{y:.2f}" for x, y in path), color=col,
                    arrow=arrow, width=W_MIN if minor else W_MAJ)
        self.wires[-1]["color"] = col
        wid = self.wires[-1]["id"] if self.wires else 0
        points, nodes = {}, []
        prev = self.node_at(start)
        pending_tag = tag
        tag_marks = [(0.0, tag)] if tag else []
        first_edge = None
        for el, c, dd, sp in place:
            nid = self._draw_el(el, c, dd, wid, rid, points, label_side)
            if nid is None:
                continue
            ei = self._edge(prev, nid, run=rid, minor=minor, tag=pending_tag)
            if first_edge is None:
                first_edge = ei
            pending_tag = None
            nodes.append(nid)
            prev = nid
            if isinstance(el, (Reducer, SpecBreak, Tee)) and el.tag:
                pending_tag = el.tag
                tag_marks.append((sp + el.length / 2, el.tag))
        if not (isinstance(last, Tee) and prev == self.node_at(end, create=False)):
            ei = self._edge(prev, self.node_at(end), run=rid, minor=minor, tag=pending_tag)
            if first_edge is None:
                first_edge = ei
        spans = [(sp - el.length / 2 - 6, sp + el.length / 2 + 6) for el, c, dd, sp in place
                 if el.length]
        for k, (s0, tg) in enumerate(tag_marks):
            s1 = tag_marks[k + 1][0] if k + 1 < len(tag_marks) else 1e9
            self._place_tag(tg, path, spans, None, side=tag_side, srange=(s0, s1))
            self.tags_placed.append((tg, rid))
        return RunResult(tuple(start), end, path, points, nodes, d)

    # ------------------------------------------------------------ line tag text
    def _place_tag(self, tag, path, spans, edge_index, side=1, srange=(0, 1e9)):
        """Queue a line tag; finish() writes all tags after every line is drawn,
        so a tag never blocks a later route and no later line runs through it."""
        if edge_index is not None:
            self.tags_placed.append((tag, self.edges[edge_index]["run"]))
        self._tag_queue = getattr(self, "_tag_queue", []) + [(tag, path, spans, side, srange)]

    def _write_tag(self, tag, path, spans, side=1, srange=(0, 1e9)):
        """Write the line tag above a horizontal free stretch of the path (or
        beside a vertical one) inside srange (distance along the path)."""
        size = 9
        tw = text_width(tag, size, True)
        cands = []
        s_acc = 0.0
        for (x1, y1), (x2, y2) in zip(path, path[1:]):
            L = math.hypot(x2 - x1, y2 - y1)
            lo, hi = max(srange[0], s_acc), min(srange[1], s_acc + L)
            # free intervals inside [lo, hi]
            frees = [(lo, hi)]
            for a, b in spans:
                nxt = []
                for u, v in frees:
                    if b <= u or a >= v:
                        nxt.append((u, v))
                    else:
                        if a > u:
                            nxt.append((u, a))
                        if b < v:
                            nxt.append((b, v))
                frees = nxt
            horiz = abs(y2 - y1) < 0.5
            for u, v in frees:
                if v - u < 20:
                    continue
                f0, f1 = (u - s_acc) / L, (v - s_acc) / L
                p0 = (x1 + (x2 - x1) * f0, y1 + (y2 - y1) * f0)
                p1 = (x1 + (x2 - x1) * f1, y1 + (y2 - y1) * f1)
                score = (v - u) - (0 if horiz else 60) + (40 if v - u > tw + 10 else -200)
                cands.append((score, horiz, p0, p1))
            s_acc += L
        cands.sort(key=lambda c: -c[0])
        for score, horiz, p0, p1 in cands:
            mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
            for sd in (side, -side):
                if horiz:
                    y = mid[1] - 6 if sd > 0 else mid[1] + 14
                    box = (mid[0] - tw / 2, y - 7, mid[0] + tw / 2, y + 2)
                else:
                    x = mid[0] - 6 if sd > 0 else mid[0] + 13
                    box = (x - 7, mid[1] - tw / 2, x + 2, mid[1] + tw / 2)
                if self._clear(box):
                    if horiz:
                        self.t(mid[0], y, tag, size=size, anchor="middle", weight="bold")
                    else:
                        self.vtxt(x, mid[1], tag, size=size, weight="bold")
                    return
        # fallback: no clear spot. Use the longest segment inside this tag's
        # stretch of the path and the nearest clear spot, so the tag is never lost.
        if True:
            segs, acc = [], 0.0
            for a_, b_ in zip(path, path[1:]):
                L_ = math.hypot(b_[0] - a_[0], b_[1] - a_[1])
                lo_, hi_ = max(srange[0], acc), min(srange[1], acc + L_)
                if hi_ > lo_ and L_:            # only this tag's own stretch of the segment
                    segs.append(tuple((a_[0] + (b_[0] - a_[0]) * (u - acc) / L_,
                                       a_[1] + (b_[1] - a_[1]) * (u - acc) / L_) for u in (lo_, hi_)))
                acc += L_
            segs = segs or list(zip(path, path[1:]))
            (x1, y1), (x2, y2) = max(segs, key=lambda s_: abs(s_[1][0] - s_[0][0]) * 2 +
                                     abs(s_[1][1] - s_[0][1]))
            if abs(x2 - x1) < 0.5:                      # vertical: write it along the pipe
                mx, my = x1, (y1 + y2) / 2
                tw2 = text_width(tag, size, True)
                for dx in ((-6, 13, -20, 27) if side > 0 else (13, -6, 27, -20)):
                    for dy in (0, -20, 20, -40, 40):
                        box = (mx + dx - 7, my + dy - tw2 / 2, mx + dx + 2, my + dy + tw2 / 2)
                        if self._clear(box):
                            self.vtxt(mx + dx, my + dy, tag, size=size, weight="bold")
                            return
                # no room along the pipe: horizontal tag with a short leader
                ylo, yhi = sorted((y1, y2))
                for yy in [my + k * 12 for k in (0, -1, 1, -2, 2, -3, 3, -4, 4, -5, 5)]:
                    if not ylo + 4 < yy < yhi - 4:
                        continue
                    for sgn in ((1, -1) if side < 0 else (-1, 1)):
                        x0 = mx + sgn * 22
                        box = (x0 if sgn > 0 else x0 - tw2, yy - 4, x0 + tw2 if sgn > 0 else x0,
                               yy + 6)
                        lead_ok = not any(_seg_rect(a_, b_, (min(mx, x0), yy - 0.5,
                                                              max(mx, x0), yy + 0.5))
                                          for w_ in self.wires
                                          for a_, b_ in zip(w_["pts"], w_["pts"][1:])
                                          if not (abs(a_[0] - mx) < 0.6 and abs(b_[0] - mx) < 0.6))
                        if self._clear(box) and lead_ok:
                            self._ln(mx, yy, x0 - sgn * 2, yy, w=W_SIG)
                            self.t(x0, yy + 3.3, tag, size=size, weight="bold",
                                   anchor="start" if sgn > 0 else "end")
                            return
                self.vtxt(mx - 6, my, tag, size=size, weight="bold")
                return
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            tries = [(dx, dy) for dy in (-8, 16, -20, 28, -32, 40) for dx in (0, -40, 40, -80, 80)]
            self.label_clear(mx, my, tag, size=size, anchor="middle", weight="bold", tries=tries)
            return
        if cands:
            p0, p1 = cands[0][2], cands[0][3]
            mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
            if cands[0][1]:
                self.t(mid[0], mid[1] - 6, tag, size=size, anchor="middle", weight="bold")
            else:
                self.vtxt(mid[0] - 6, mid[1], tag, size=size, weight="bold")

    def _clear(self, box, pad=1.5):
        b = (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad)
        if not (self.area[0] + 4 < b[0] and b[2] < self.area[2] - 4 and
                self.area[1] + 4 < b[1] and b[3] < self.area[3] - 4):
            return False
        if any(_overlap(b, o["box"]) for o in self.obstacles):
            return False
        if any(_overlap(b, t_["box"]) for t_ in self.texts if not t_["internal"]):
            return False
        return not any(_seg_rect(a_, b_, b) for w_ in self.wires
                       for a_, b_ in zip(w_["pts"], w_["pts"][1:]))

    def label_clear(self, x, y, s, size=FS, anchor="start", weight="normal", tries=None):
        """Write s near (x, y), nudged to the first spot clear of lines,
        symbols and text."""
        tw = text_width(s, size, weight in ("bold", "600"))
        for dx, dy in (tries or [(0, 0), (0, -10), (0, 10), (10, 0), (-10, 0), (0, -20),
                                 (0, 20), (20, 0), (-20, 0)]):
            xx, yy = x + dx, y + dy
            x0 = xx - (tw if anchor == "end" else tw / 2 if anchor == "middle" else 0)
            if self._clear((x0, yy - 0.74 * size, x0 + tw, yy + 0.22 * size)):
                self.t(xx, yy, s, size=size, anchor=anchor, weight=weight)
                return (xx, yy)
        self.t(x, y, s, size=size, anchor=anchor, weight=weight)
        return (x, y)

    # ------------------------------------------------------------ inline drawing
    @staticmethod
    def _P(c, d, u, v):
        n = _left_normal(d)
        return (c[0] + d[0] * u + n[0] * v, c[1] + d[1] * u + n[1] * v)

    def _bbox(self, pts, pad=1.0):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)

    def _inline_obs(self, pts, name, wid):
        o = self._obstacle(self._bbox(pts), f"inline {name} (line {wid})", kind="inline")
        self._allow(wid, o["name"])
        return o

    def _allow(self, wid, oname):
        self._allowed = getattr(self, "_allowed", set()) | {(wid, oname)}

    def _elabel(self, c, d, side, lines, dist=13, size=8.5, weight="normal"):
        """Stack short labels beside an inline item, on `side` (+1 = left of flow)."""
        lines = [s for s in lines if s]
        if not lines:
            return
        n = _left_normal(d)
        sx, sy = n[0] * side, n[1] * side
        k = len(lines)
        if abs(d[1]) < 0.5:                         # horizontal run
            for i, s in enumerate(lines):
                if sy < 0:
                    y = c[1] - dist - (k - 1 - i) * 11
                else:
                    y = c[1] + dist + 8 + i * 11
                self.t(c[0], y, s, size=size, anchor="middle", weight=weight)
        else:
            anchor = "start" if sx > 0 else "end"
            x = c[0] + sx * dist
            for i, s in enumerate(lines):
                self.t(x, c[1] + 3 + (i - (k - 1) / 2) * 11, s, size=size, anchor=anchor,
                       weight=weight)

    def _valve_body(self, c, d, vtype="gate", filled_down=False, nc=False):
        P = lambda u, v: self._P(c, d, u, v)
        fill1 = LINE if nc else "#ffffff"
        fill2 = LINE if (nc or filled_down) else "#ffffff"
        if vtype == "butterfly":
            self._ln(*P(0, -8), *P(0, 8), w=W_SYM)
            self._poly([P(-7, -7), P(-7, 7), P(7, -7), P(7, 7)], fill="none", close=False)
            pts = [P(-7, -8), P(7, 8)]
        else:
            self._poly([P(-9, -6), P(-9, 6), P(0, 0)], fill=fill1)
            self._poly([P(9, -6), P(9, 6), P(0, 0)], fill=fill2)
            pts = [P(-9, -7), P(9, 7)]
        if vtype == "globe":
            cc = P(0, 0)
            self.add(f'<circle cx="{cc[0]:.2f}" cy="{cc[1]:.2f}" r="3" fill="{LINE}"/>')
        elif vtype == "ball":
            cc = P(0, 0)
            self.add(f'<circle cx="{cc[0]:.2f}" cy="{cc[1]:.2f}" r="4.2" fill="#ffffff" '
                     f'stroke="{LINE}" stroke-width="{W_SYM}"/>')
        elif vtype == "plug":
            self._poly([P(-3, -3), P(3, -3), P(3, 3), P(-3, 3)], fill=LINE)
        elif vtype == "needle":
            self._ln(*P(0, 0), *P(0, 10))
            self._ln(*P(-4, 10), *P(4, 10))
        elif vtype == "diaphragm":
            a, b = P(-7, 6), P(7, 6)
            top = P(0, 12)
            self.add(f'<path d="M {a[0]:.2f},{a[1]:.2f} Q {top[0]:.2f},{top[1]:.2f} '
                     f'{b[0]:.2f},{b[1]:.2f}" fill="none" stroke="{LINE}" stroke-width="{W_SYM}"/>')
        return pts

    def _dome(self, base_c, d, act, r=9):
        pts = []
        for i in range(13):
            a = math.pi * i / 12
            pts.append(self._P(base_c, d, -r * math.cos(a), act * r * math.sin(a)))
        self._poly(pts)

    def _draw_el(self, el, c, d, wid, rid, points, label_side):
        P = lambda u, v: self._P(c, d, u, v)
        k = el.kind
        if k == "valve":
            nc = el.pos in ("NC",)
            pts = self._valve_body(c, d, el.vtype, nc=nc)
            self._inline_obs(pts, f"valve {el.tag or ''}", wid)
            lab = [s for s in (el.tag, el.size, el.pos if el.pos != "NC" or True else None,
                               "FP" if el.fp else None) if s]
            self._elabel(c, d, el.label_side * label_side, [" ".join(lab)] if lab else [])
            return self._node("valve", c, vtype=el.vtype, tag=el.tag, vpos=el.pos, fp=el.fp,
                              size=el.size)
        if k == "check":
            pts = self._valve_body(c, d, "gate", filled_down=True)
            self._inline_obs(pts, "check valve", wid)
            if el.tag:
                self._elabel(c, d, el.label_side * label_side, [el.tag])
            return self._node("check", c, tag=el.tag)
        if k in ("cv", "onoff", "regulator"):
            act = el.actuator
            vt = getattr(el, "vtype", "globe")
            pts = self._valve_body(c, d, vt)
            if k == "cv" or k == "regulator":
                self._ln(*P(0, 0), *P(0, act * 13))
                self._dome(P(0, act * 13), d, act)
                tip = P(0, act * 22)
                if k == "regulator":
                    a1, a2, a3 = P(9, act * 16), P(24, act * 16), P(24, 0)
                    self.add(f'<path d="M {a1[0]:.2f},{a1[1]:.2f} L {a2[0]:.2f},{a2[1]:.2f} '
                             f'L {a3[0]:.2f},{a3[1]:.2f}" fill="none" stroke="{LINE}" '
                             f'stroke-width="{W_SIG}"/>')
            else:
                self._ln(*P(0, 0), *P(0, act * 11))
                self._poly([P(-9, act * 11), P(9, act * 11), P(9, act * 21), P(-9, act * 21)])
                tip = P(0, act * 21)
                if el.solenoid:
                    self._poly([P(11, act * 12), P(19, act * 12), P(19, act * 20), P(11, act * 20)])
                    sc = P(15, act * 16)
                    self.t(sc[0], sc[1] + 2.8, "S", size=7.5, anchor="middle", weight="bold",
                           internal=True)
            self._inline_obs(pts + [tip, P(-10, act * 22), P(20 if k == "onoff" else 10, act * 22)],
                             el.tag, wid)
            # tag + fail beside the actuator, downstream side
            lines = [el.tag, getattr(el, "fail", None),
                     ("SP " + el.setpoint) if k == "regulator" else None,
                     ("FP" if getattr(el, "fp", False) else None)]
            lines = [s for s in lines if s]
            q = P(23 if k == "onoff" else 14, act * 17)
            if abs(d[1]) < 0.5:
                anchor = "start" if d[0] > 0 else "end"
                below = tip[1] > c[1]                 # actuator under the line
                for i, s in enumerate(lines):
                    yy = (q[1] + 2 + i * 10.5) if below else \
                        (q[1] - 3 + i * 10.5 - (len(lines) - 1) * 5)
                    self.t(q[0], yy, s, size=8.5,
                           anchor=anchor, weight="bold" if i == 0 else "normal")
            else:
                n = _left_normal(d)
                anchor = "start" if n[0] * act > 0 else "end"
                for i, s in enumerate(lines):
                    self.t(tip[0] + (6 if anchor == "start" else -6), tip[1] + 14 + i * 10.5,
                           s, size=8.5, anchor=anchor, weight="bold" if i == 0 else "normal")
            points[el.tag] = tip
            func, _, loop = el.tag.partition("-")
            nid = self._node(k, c, tag=el.tag, func=func, loop=loop,
                             fail=getattr(el, "fail", None),
                             station=getattr(el, "station", None),
                             setpoint=getattr(el, "setpoint", None), tip=_r(tip))
            self.instruments.setdefault(el.tag, []).append(
                {"tag": el.tag, "func": func, "loop": loop, "kind": k, "node": nid,
                 "loc": "field", "cx": tip[0], "cy": tip[1], "r": 0})
            return nid
        if k == "reducer":
            big, small = (-8, 8) if not el.enlarger else (8, -8)
            hb, hs = 6.0, 3.5
            if el.ecc and abs(d[1]) < 0.5:
                n = _left_normal(d)
                t_ = -1 if n[1] > 0 else 1          # +t_ = screen-up side
                flat = t_ * 6 if el.ecc == "FOT" else -t_ * 6
                lo_s, hi_s = sorted((flat, flat - math.copysign(7, flat)))
                pts = [P(big, -hb), P(big, hb), P(small, hi_s), P(small, lo_s)]
            else:
                pts = [P(big, -hb), P(big, hb), P(small, hs), P(small, -hs)]
            self._poly(pts)
            self._inline_obs(pts, "reducer", wid)
            self._elabel(c, d, el.label_side * label_side,
                         [" ".join(s for s in (el.sizes, el.ecc) if s)])
            return self._node("reducer", c, sizes=el.sizes, enlarger=el.enlarger, ecc=el.ecc)
        if k == "strainer":
            if el.temporary:
                pts = [P(-4, -8), P(4, -8), P(4, 8), P(-4, 8)]
                self._poly(pts)
                self._ln(*P(-4, -8), *P(4, 8), w=0.8)
            else:
                sd = -1
                pts = [P(-6, 0), P(5, sd * 11), P(9, sd * 7), P(-2, sd * -4)]
                self._ln(*P(-7, -6), *P(-7, 6))
                self._ln(*P(7, -6), *P(7, 6))
                self._poly([P(-3, 0), P(5, sd * 10), P(9, sd * 6), P(1, sd * -4)], fill="#ffffff")
            self._inline_obs(pts, f"strainer {el.tag or ''}", wid)
            if el.tag:
                self._tagbox(c, d, el.label_side * label_side, el.tag)
            return self._node("strainer", c, tag=el.tag, temporary=el.temporary)
        if k == "specbreak":
            a, b = P(0, -10), P(0, 10)
            self._ln(*a, *b, w=1.4)
            self._inline_obs([a, b, P(-3, 0), P(3, 0)], "spec break", wid)
            side = el.label_side * label_side
            if abs(d[1]) < 0.5:
                n = _left_normal(d)
                y = c[1] - 14 if n[1] * side < 0 else c[1] + 22
                up_anchor = "end" if d[0] > 0 else "start"
                dn_anchor = "start" if d[0] > 0 else "end"
                self.t(c[0] - 3 * d[0], y, el.before, size=8.5, anchor=up_anchor)
                self.t(c[0] + 3 * d[0], y, el.after, size=8.5, anchor=dn_anchor)
            else:
                n = _left_normal(d)
                x = c[0] + (13 if n[0] * side > 0 else -13)
                anc = "start" if n[0] * side > 0 else "end"
                self.t(x, c[1] - 3 * d[1] + (0 if d[1] > 0 else 8), el.before, size=8.5, anchor=anc)
                self.t(x, c[1] + 3 * d[1] + (8 if d[1] > 0 else 0), el.after, size=8.5, anchor=anc)
            return self._node("specbreak", c, before=el.before, after=el.after)
        if k == "flange":
            for u in (-2, 2):
                self._ln(*P(u, -6), *P(u, 6))
            return self._node("flange", c)
        if k == "blind":
            ring, blank = (P(0, 0), P(0, 15)) if el.normal == "open" else (P(0, 15), P(0, 0))
            self._ln(*P(0, 4.5), *P(0, 11))
            self.add(f'<circle cx="{ring[0]:.2f}" cy="{ring[1]:.2f}" r="4.5" fill="#ffffff" '
                     f'stroke="{LINE}" stroke-width="{W_SYM}"/>')
            self.add(f'<circle cx="{blank[0]:.2f}" cy="{blank[1]:.2f}" r="4.5" fill="{LINE}"/>')
            self._inline_obs([P(-5, -5), P(5, 20)], "spectacle blind", wid)
            return self._node("blind", c, normal=el.normal)
        if k == "ro":
            for u in (-3, 3):
                self._ln(*P(u, -8), *P(u, 8))
            self._inline_obs([P(-4, -8), P(4, 8)], "RO", wid)
            self._elabel(c, d, el.label_side * label_side, [el.tag or "RO"])
            return self._node("ro", c, tag=el.tag)
        if k in ("fe", "tap"):
            if k == "fe":
                for u in (-2.5, 2.5):
                    self._ln(*P(u, -8), *P(u, 8))
                self._inline_obs([P(-3, -8), P(3, 8)], "FE", wid)
            r = 15 if len(el.func) >= 4 else 14
            bc = P(0, el.side * el.dist)
            self._lead(P(0, el.side * (8 if k == "fe" else 0)), P(0, el.side * (el.dist - r)))
            if getattr(el, "sensor", None) == "TW":
                self._ln(*P(-4, el.side * 5), *P(4, el.side * 5), w=1.4)
            b = self.balloon(bc[0], bc[1], el.func, el.loop, loc=el.loc, kind=el.kind_,
                             extra=getattr(el, "extra", None), r=r)
            points[b["tag"]] = b
            nid = self._node(k, c, inst=b["tag"])
            self._edge(nid, b["node"], minor=True)
            return nid
        if k in ("drain", "vent"):
            n = _left_normal(d)
            bd = (n[0] * el.side, n[1] * el.side)
            vc = (c[0] + bd[0] * 20, c[1] + bd[1] * 20)
            e = (c[0] + bd[0] * el.stub, c[1] + bd[1] * el.stub)
            dcol = self.line_color("drain") if self.color else LINE
            self.stream(f"M {c[0]:.2f},{c[1]:.2f} L {e[0]:.2f},{e[1]:.2f}", color=dcol,
                        arrow=bool(el.to), width=W_MIN)
            self.wires[-1]["color"] = dcol
            bw = self.wires[-1]["id"]
            pts = self._valve_body(vc, bd, el.vtype, nc=(el.pos == "NC"))
            o = self._inline_obs(pts + [e], f"{k} valve", bw)
            if not el.to:                       # blind flange / cap
                q = (e[0] - bd[0] * 3, e[1] - bd[1] * 3)
                m_ = _left_normal(bd)
                self._ln(q[0] - m_[0] * 5, q[1] - m_[1] * 5, q[0] + m_[0] * 5, q[1] + m_[1] * 5)
                self._ln(e[0] - m_[0] * 5, e[1] - m_[1] * 5, e[0] + m_[0] * 5, e[1] + m_[1] * 5,
                         w=2.4)
            else:
                tb = (e[0] + bd[0] * 12, e[1] + bd[1] * 12)
                tw = text_width(el.to, 8.5, True) + 8
                bx = (tb[0] - tw / 2, tb[1] - 8, tb[0] + tw / 2, tb[1] + 8)
                if abs(bd[0]) > 0.5:
                    bx = (tb[0] - (0 if bd[0] > 0 else tw), tb[1] - 8,
                          tb[0] + (tw if bd[0] > 0 else 0), tb[1] + 8)
                self.add(f'<rect x="{bx[0]:.1f}" y="{bx[1]:.1f}" width="{bx[2]-bx[0]:.1f}" '
                         f'height="16" fill="#ffffff" stroke="{LINE}" stroke-width="{W_SYM}"/>')
                self.t((bx[0] + bx[2]) / 2, bx[1] + 11.5, el.to, size=8.5, anchor="middle",
                       weight="bold", internal=True)
                self._obstacle(bx, f"{k} destination {el.to}", kind="conn")
            lab = " ".join(s for s in (el.size, el.pos) if s)
            if lab:
                m_ = d                                   # write along the run direction
                if abs(bd[1]) > 0.5:                     # vertical branch: text right of valve
                    self.t(vc[0] + 9, vc[1] + 3, lab, size=8.5)
                else:
                    self.t(vc[0], vc[1] - 9, lab, size=8.5, anchor="middle")
            bn = self._node("branch", c, role=k)
            vn = self._node("valve", vc, vtype=el.vtype, role=k, vpos=el.pos, size=el.size)
            en = self._node("end", e, role=k, to=el.to)
            self._edge(bn, vn, run=rid, minor=True)
            self._edge(vn, en, run=rid, minor=True)
            return bn
        if k == "trap":
            cc = P(0, 0)
            self.add(f'<circle cx="{cc[0]:.2f}" cy="{cc[1]:.2f}" r="6.5" fill="#ffffff" '
                     f'stroke="{LINE}" stroke-width="{W_SYM}"/>')
            self.t(cc[0], cc[1] + 3.2, "T", size=8.5, anchor="middle", weight="bold",
                   internal=True)
            self._inline_obs([P(-7, -7), P(7, 7)], "steam trap", wid)
            if el.tag:
                self._elabel(c, d, el.label_side * label_side, [el.tag])
            return self._node("trap", c, tag=el.tag)
        if k == "tee":
            if el.dot:
                self.junction(c[0], c[1], color=getattr(self, "_run_color", LINE))
            points[el.name] = c
            return self._node("tee", c, name=el.name, newtag=el.tag)
        if k == "label":
            self._elabel(c, d, el.side, [el.text], dist=8)
            return None
        if k == "arrow":
            self._poly([P(6, 0), P(-5, -4.5), P(-5, 4.5)], fill=LINE, w=0.5)
            return None
        raise ValueError(f"unknown element {k}")

    def _tagbox(self, c, d, side, tag):
        """Boxed tag for specialty items (strainers, SP items) with a leader."""
        n = _left_normal(d)
        tw = text_width(tag, 8.5) + 8
        if abs(d[1]) < 0.5:
            yb = c[1] + n[1] * side * 26
            box = (c[0] - tw / 2, yb - 8, c[0] + tw / 2, yb + 8)
            self._ln(c[0], c[1] + n[1] * side * 9, c[0], yb - n[1] * side * 8, w=W_SIG)
        else:
            xb = c[0] + n[0] * side * 18
            box = (xb if n[0] * side > 0 else xb - tw, c[1] - 8,
                   xb + tw if n[0] * side > 0 else xb, c[1] + 8)
            self._ln(c[0] + n[0] * side * 5, c[1], xb, c[1], w=W_SIG)
        self.add(f'<rect x="{box[0]:.1f}" y="{box[1]:.1f}" width="{box[2]-box[0]:.1f}" '
                 f'height="16" fill="#ffffff" stroke="{LINE}" stroke-width="0.9"/>')
        self.t((box[0] + box[2]) / 2, box[1] + 11.5, tag, size=8.5, anchor="middle",
               internal=True)
        self._obstacle(box, f"tag box {tag}", kind="conn")

    # ================================================================ connectors
    def offpage(self, p, direction, text, dwg=None, incoming=False, utility=False):
        """Off-page connector (DR-09). direction = flow direction; the
        arrow box starts at p and points along the flow. Outgoing: p is the end
        of the line. Incoming: p is near the sheet edge and the returned point
        (the arrow tip) is where the line starts. text = stream / destination (FROM/TO is added), dwg = the
        other drawing number. utility=True draws the small utility-code box
        (LPS, IA, N2...) and expects the drawing in utility_pid()."""
        d = _unit(direction)
        label = text if utility else (("FROM " if incoming else "TO ") + text)
        size = 8.5
        tw = text_width(label, size, True)
        L, hh, tip = (max(tw + 14, 40), 9, 7) if utility else (max(tw + 22, 110), 11, 10)
        horiz = abs(d[1]) < 0.5
        if horiz:
            sgn = d[0]
            xb, xt = p[0], p[0] + sgn * L
            xa = xt - sgn * tip
            pts = [(xb, p[1] - hh), (xa, p[1] - hh), (xt, p[1]), (xa, p[1] + hh), (xb, p[1] + hh)]
            self._poly(pts, w=1.1)
            cx = (xb + xa) / 2
            self.t(cx, p[1] + 3, label, size=size, anchor="middle", weight="bold", internal=True)
            box = self._bbox(pts)
            if dwg:
                self.t(cx, p[1] + hh + 11, dwg, size=8.5, anchor="middle", fill=SUB)
                box = (box[0], box[1], box[2], box[3] + 13)
        else:
            sgn = d[1]
            yb, yt = p[1], p[1] + sgn * L
            ya = yt - sgn * tip
            pts = [(p[0] - hh, yb), (p[0] - hh, ya), (p[0], yt), (p[0] + hh, ya), (p[0] + hh, yb)]
            self._poly(pts, w=1.1)
            cy = (yb + ya) / 2
            self._depth += 1
            self.vtxt(p[0] + 3, cy, label, size=size, weight="bold")
            self._depth -= 1
            box = self._bbox(pts)
            if dwg:
                self.vtxt(p[0] + hh + 11, cy, dwg, size=8.5, fill=SUB)
                box = (box[0], box[1], box[2] + 13, box[3])
        self._obstacle(box, f"connector {label}", kind="conn")
        if incoming:                      # the line starts at the arrow tip
            p = (xt, p[1]) if horiz else (p[0], yt)
        nid = self.node_at(p)
        self.nodes[nid].update({"kind": "offpage", "text": text, "dwg": dwg,
                                "incoming": incoming, "utility": utility})
        self.connectors.append({"node": nid, "text": text, "dwg": dwg, "utility": utility,
                                "pos": _r(p), "incoming": incoming, "box": box})
        return p

    # ================================================================ typicals
    def psv(self, p, tag, set_p, size, case, outlet="right", inlet_valve=True,
            outlet_valve=True, outlet_items=(), outlet_tag=None, inlet_tag=None,
            spec=None, tail=90, label_side=None, outlet_hi_tag=None):
        """Pressure safety valve on a top nozzle p (PR-01..04): inlet block
        valve FP + CSO, angle-body PSV with spring, outlet with optional spec
        break (spec=('A12NR', 'A12NR-LT')) after the FP + CSO outlet block valve.
        outlet_tag is the line after the spec break; the short piece from the PSV to the
        break keeps the inlet class (outlet_hi_tag, else outlet_tag with the class code
        changed to spec[0]).
        Returns {'end': outlet end point, 'body': centre}.
        Conceptual sheets show the PSV and its data only (no valves, no spec break)."""
        if not self.detailed:
            inlet_valve = outlet_valve = False
            spec = None
        # inlet valve label on the side away from the outlet
        items = [Valve("gate", pos="CSO", fp=True, label_side=1 if outlet == "right" else -1)] \
            if inlet_valve else []
        r1 = self.run(p, "up", items, tag=inlet_tag, arrow=False, tail=10, gap=10)
        e1 = r1.end
        s_ = 1 if outlet == "right" else -1
        bc = (e1[0], e1[1] - 12)
        self._poly([(bc[0] - 6, e1[1]), (bc[0] + 6, e1[1]), bc])
        self._poly([(bc[0] + s_ * 12, bc[1] - 6), (bc[0] + s_ * 12, bc[1] + 6), bc])
        zz = " ".join(f"L {bc[0] + (4 if i % 2 else -4)},{bc[1] - 4 - 3 * i}" for i in range(6))
        self.add(f'<path d="M {bc[0]},{bc[1]} {zz} L {bc[0]},{bc[1]-24}" fill="none" '
                 f'stroke="{LINE}" stroke-width="{W_SYM}"/>')
        self._ln(bc[0] - 6, bc[1] - 24, bc[0] + 6, bc[1] - 24)
        self._obstacle((bc[0] - 7, bc[1] - 26, bc[0] + s_ * 12 + (1 if s_ > 0 else -1), e1[1]),
                       f"PSV {tag}", kind="inline")
        lines = [tag, f"SET {set_p}", size, case]
        if label_side is None:          # detailed: away from the outlet; conceptual: over it
            ls = -s_ if self.detailed else s_
        else:
            ls = label_side
        lift = 14 if ls == s_ else 0    # over the outlet line: clear it
        for i, s in enumerate(lines):
            self.t(bc[0] + ls * 12, bc[1] - 30 - lift + i * 10.5, s, size=8.5,
                   anchor="start" if ls > 0 else "end", weight="bold" if i == 0 else "normal")
        o = (bc[0] + s_ * 12, bc[1])
        nid = self._node("psv", bc, tag=tag, set=set_p, size=size, case=case)
        self._edge(self.node_at(e1), nid, run=r1.nodes and self.edges[-1]["run"])
        self._edge(nid, self.node_at(o), minor=False)
        self.instruments.setdefault(tag, []).append(
            {"tag": tag, "func": tag.split("-")[0], "loop": tag.partition("-")[2],
             "kind": "psv", "node": nid, "loc": "field", "cx": bc[0], "cy": bc[1], "r": 0})
        up = 1 if outlet == "right" else -1           # +1 / -1 = above the outlet line
        # PR-04: the outlet block valve and the pipe up to it keep the inlet class. With the
        # valve isolated and its seat passing, that section is closed in at upstream pressure,
        # so the class changes only after the outlet block valve.
        items = list(outlet_items)
        if outlet_valve:
            items.append(Valve("gate", pos="CSO", fp=True, label_side=-up))
        run_tag = outlet_tag
        if spec:
            hi = outlet_hi_tag
            if hi is None and outlet_tag:
                hi = re.sub(re.escape(spec[1]) + r"(?=[^A-Za-z0-9]*$|-[A-Z]{1,2}$)", spec[0], outlet_tag, count=1)
            run_tag = hi
            items.append(SpecBreak(spec[0], spec[1], tag=outlet_tag, label_side=up))
        r2 = self.run(o, outlet, items, tag=run_tag, arrow=False, tail=tail, gap=18)
        return {"end": r2.end, "body": bc, "run": r2}

    def cv_station(self, start, direction, cv, line_size=None, cv_size=None, tag=None,
                   block="gate", bypass="globe", bypass_side=1, drain=True, h=62,
                   before=(), after=(), tail=140, arrow=True, drain_side=None):
        """Control-valve station (VL-05): block valve each side,
        reducer/enlarger to the valve size, drain between the blocks, and a
        throttling bypass with its own valve. cv = ControlValve(...). The
        bypass is drawn on bypass_side (+1 = left of flow, above a run going
        right); drains go to the other side. Returns the RunResult.
        Conceptual sheets show the control valve alone (no blocks, no bypass)."""
        if not self.detailed:
            cv.station = False
            cv.actuator = bypass_side            # same side as on the detailed sheet
            return self.run(start, direction, list(before) + [cv] + list(after), tag=tag,
                            tail=tail, arrow=arrow)
        cv.actuator = bypass_side
        items = list(before) + [Tee("_bpi"), Valve(block)]
        if drain:
            # drains point down; with the bypass below they sit inside the loop
            ds = drain_side if drain_side is not None else -bypass_side
            items += [Drain(side=ds), Gap(22)]
        if line_size and cv_size and line_size != cv_size:
            items.append(Reducer(f"{line_size}x{cv_size}", label_side=-bypass_side))
        items.append(cv)
        if line_size and cv_size and line_size != cv_size:
            items.append(Reducer(f"{cv_size}x{line_size}", enlarger=True, label_side=-bypass_side))
        items += [Valve(block), Tee("_bpo")] + list(after) + [Gap(0)]   # the line runs on
        r = self.run(start, direction, items, tag=tag, tail=tail, arrow=arrow)
        a, b = r.points["_bpi"], r.points["_bpo"]
        d = r.direction if not before and not after else _unit(direction)
        n = _left_normal(_unit(direction))
        A = (a[0] + n[0] * bypass_side * h, a[1] + n[1] * bypass_side * h)
        B = (b[0] + n[0] * bypass_side * h, b[1] + n[1] * bypass_side * h)
        bcol = getattr(self, "_run_color", LINE)          # the bypass is the same line
        for q in (a, b):
            self.junction(q[0], q[1], color=bcol)
        self.stream(f"M {a[0]:.2f},{a[1]:.2f} L {A[0]:.2f},{A[1]:.2f} L {B[0]:.2f},{B[1]:.2f} "
                    f"L {b[0]:.2f},{b[1]:.2f}", color=bcol, arrow=False, width=W_MIN)
        self.wires[-1]["color"] = bcol
        wid = self.wires[-1]["id"]
        mid = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2)
        pts = self._valve_body(mid, _unit(direction), bypass)
        self._inline_obs(pts, "bypass valve", wid)
        bv = self._node("valve", mid, vtype=bypass, role="bypass")
        ta, tb = self.node_at(a), self.node_at(b)
        self._run_id += 1
        self._edge(ta, bv, run=self._run_id, minor=True)
        self._edge(bv, tb, run=self._run_id, minor=True)
        return r

    def pump_vent_drain(self, eq, to="HCD", size='3/4"', vent=True, tail=14):
        """Casing drain (to a closed drain when hazardous) and casing vent on a
        centrifugal pump (PU-03). Not drawn on a conceptual sheet."""
        if not self.detailed:
            return eq
        g = eq["geom"]
        cx, cy, r = g["cx"], g["cy"], g["r"]
        s_ = 1 if g.get("facing", "right") == "right" else -1
        p = (cx + s_ * r * 0.72, cy + r * 0.69)
        nd = self._node("nozzle", p, owner=eq["tag"], nkind="drain")
        eq["nozzles"].append(nd)
        rr = self.run(p, "right" if s_ > 0 else "left",
                      [Gap(24), Turn("down"), Gap(16), Valve("gate", label_side=-s_)],
                      minor=True, arrow=bool(to), tail=tail if to else 12, gap=6)
        self._allow(len(self.wires), eq["_obs"]["name"])
        end = rr.end
        if to:
            tw = text_width(to, 8.5, True) + 8
            bx = (end[0] - tw / 2, end[1] + 2, end[0] + tw / 2, end[1] + 18)
            self.add(f'<rect x="{bx[0]:.1f}" y="{bx[1]:.1f}" width="{tw:.1f}" height="16" '
                     f'fill="#ffffff" stroke="{LINE}" stroke-width="{W_SYM}"/>')
            self.t(end[0], bx[1] + 11.5, to, size=8.5, anchor="middle", weight="bold",
                   internal=True)
            self._obstacle(bx, f"drain destination {to}", kind="conn")
        self.nodes[self.node_at(end)].update({"kind": "end", "role": "drain", "to": to})
        for n_ in rr.nodes:
            if self.nodes[n_]["kind"] == "valve":
                self.nodes[n_]["role"] = "drain"
        if vent:
            q = (cx - s_ * r * 0.72, cy - r * 0.69)
            nv = self._node("nozzle", q, owner=eq["tag"], nkind="vent")
            eq["nozzles"].append(nv)
            rv = self.run(q, "up", [Gap(20), Valve("gate", label_side=s_)], minor=True,
                          arrow=False, tail=10, gap=6)
            self._allow(len(self.wires), eq["_obs"]["name"])
            e = rv.end
            self._ln(e[0] - 5, e[1] + 3, e[0] + 5, e[1] + 3)
            self._ln(e[0] - 5, e[1], e[0] + 5, e[1], w=2.4)
            for n_ in rv.nodes:
                if self.nodes[n_]["kind"] == "valve":
                    self.nodes[n_]["role"] = "vent"
        return eq

    # ================================================================ QA
    def check(self, verbose=True):
        """Drafting check from pid_engine, minus the expected contacts: an inline
        symbol on its own line, a casing drain leaving its pump."""
        issues = super().check(verbose=False)
        allowed = getattr(self, "_allowed", set())
        out = []
        for s in issues:
            mo = re.match(r"(\S+) (?:nozzle .+|\(.+\)) overlaps (\S+) (?:nozzle .+|\(.+\))$", s)
            if mo and mo.group(1) == mo.group(2):
                continue                  # a nozzle stub touching its own equipment
            m = re.match(r"line (\d+) crosses (.+) near", s)
            if m and (int(m.group(1)), m.group(2)) in allowed:
                continue
            if m and m.group(2).startswith("inline ") and \
                    m.group(2).endswith(f"(line {m.group(1)})"):
                continue
            out.append(s)
        crossings = self.crossings()
        if verbose:
            print(f"Drafting check: {len(out)} issue(s), {len(crossings)} line crossing(s)")
            for s in out[:40]:
                print("  -", s)
        self._drafting = out
        return out

    # ================================================================ column blocks
    def _wrap(self, s, size, width, bold=False):
        words, lines, cur = s.split(), [], ""
        for w_ in words:
            t_ = (cur + " " + w_).strip()
            if text_width(t_, size, bold) > width and cur:
                lines.append(cur)
                cur = w_
            else:
                cur = t_
        if cur:
            lines.append(cur)
        return lines

    def _head(self, x0, x1, y, text):
        self.add(f'<rect x="{x0}" y="{y}" width="{x1-x0}" height="18" fill="#ffffff" '
                 f'stroke="{LINE}" stroke-width="1"/>')
        self.t((x0 + x1) / 2, y + 13, text, size=10, anchor="middle", weight="bold",
               internal=True)
        return y + 18

    def finish(self):
        """Draw the right-hand column: notes, holds, reference drawings,
        utility P&IDs, revision block and title block. save() calls it."""
        if getattr(self, "_finished", False):
            return
        self._finished = True
        for args in getattr(self, "_tag_queue", []):
            self._write_tag(*args)
        self._tag_queue = []
        self._signal_breaks()
        w, h, m = self.w, self.h, self.M
        x0, x1 = w - m - self.COLW, w - m
        xi, wi = x0 + 8, self.COLW - 16
        self._depth += 1
        # ---- top: general notes, notes, holds
        y = m
        if self.general_notes:
            y = self._head(x0, x1, y, "GENERAL NOTES") + 14
            for g in self.general_notes:
                for j, ln in enumerate(self._wrap(g, 8.6, wi - 12)):
                    self.t(xi + (0 if j == 0 else 10), y, ("- " if j == 0 else "") + ln, size=8.6)
                    y += 11.5
                y += 3
        y = self._head(x0, x1, y + 4, "NOTES") + 14
        for i, n in enumerate(self.notes_):
            for j, ln in enumerate(self._wrap(n, 8.6, wi - 22)):
                self.t(xi + 18, y, ln, size=8.6)
                if j == 0:
                    self.t(xi, y, f"{i+1}.", size=8.6, weight="bold")
                y += 11.5
            y += 3
        if self.holds:
            y = self._head(x0, x1, y + 4, "HOLDS") + 14
            for i, hd in enumerate(sorted(set(self.holds))):
                self.t(xi, y, f"H{i+1}  {hd}", size=8.6, fill=HOLD)
                y += 12
        if self.color and self.services_used:
            y = self._head(x0, x1, y + 4, "LINE COLOURS") + 14
            rows = {}                                   # one row per colour
            for sv in self.services_used:
                col, lab = SERVICE_COLORS[sv]
                rows.setdefault(col, [])
                if lab not in rows[col]:
                    rows[col].append(lab)
            for col, labs in rows.items():
                self._ln(xi, y - 3.5, xi + 30, y - 3.5, w=W_MAJ, color=col)
                self.t(xi + 40, y, ", ".join(labs), size=8.6)
                y += 14
        self._notes_bottom = y
        # ---- bottom-up: title block, revision block, utility table, references
        tb_h = 170
        ty = h - m - tb_h
        self._title_block(x0, ty, x1, h - m)
        revs = self.revs or [(self.rev, "", f"Issued ({self.status})", "", "", "")]
        rows = max(len(revs), 4)
        rh = 15
        ry = ty - rh * (rows + 1)
        cols = [("REV", 0, 30), ("DATE", 30, 92), ("DESCRIPTION", 92, 220), ("BY", 220, 256),
                ("CHK", 256, 292), ("APP", 292, 314)]
        self.add(f'<rect x="{x0}" y="{ry}" width="{self.COLW}" height="{rh*(rows+1)}" '
                 f'fill="#ffffff" stroke="{LINE}" stroke-width="1"/>')
        for i in range(rows + 1):
            self._ln(x0, ry + rh * i, x1, ry + rh * i, w=0.6)
        for lab, a, b in cols:
            if a:
                self._ln(x0 + a + 8, ry, x0 + a + 8, ty, w=0.6)
            self.t(x0 + a + 11, ty - 4, lab, size=7.8, fill=SUB)
        for i, rv in enumerate(reversed(revs)):          # latest on top of the header
            yy = ty - rh * (i + 2) + 11
            for (lab, a, b), v in zip(cols, rv):
                self.t(x0 + a + 11, yy, str(v)[:24], size=8)
        y_bot = ry
        if self.utility_refs:
            y_bot -= 14 + 15 * len(self.utility_refs) + 18
            yy = self._head(x0, x1, y_bot, "UTILITY P&IDs") + 13
            for code, num in self.utility_refs:
                self.add(f'<rect x="{xi}" y="{yy-10}" width="40" height="14" fill="none" '
                         f'stroke="{LINE}" stroke-width="0.9"/>')
                self.t(xi + 20, yy, code, size=8.5, anchor="middle", weight="bold")
                self.t(xi + 60, yy, num, size=8.5)
                yy += 15
        refs = list(self.refs)
        y_bot -= 14 + 15 * max(len(refs), 1) + 18 + 16
        yy = self._head(x0, x1, y_bot, "REFERENCE DRAWINGS") + 13
        self.t(xi, yy, "TITLE", size=7.8, fill=SUB)
        self.t(xi + 170, yy, "DRAWING NO.", size=7.8, fill=SUB)
        yy += 15
        for title, num in refs:
            self.t(xi, yy, title.upper()[:32], size=8.5)
            self.t(xi + 170, yy, num, size=8.5)
            yy += 15
        self._depth -= 1
        if y_bot < self._notes_bottom + 10:
            print(f"finish: notes ({self._notes_bottom:.0f}) run into the reference block "
                  f"({y_bot:.0f}): shorten notes or move them to a notes sheet")
        # NOT FOR CONSTRUCTION stamp, top right of the drawing area
        if self.status != "IFC":
            sx1 = self.area[2] - 10
            self.add(f'<rect x="{sx1-196}" y="{m+10}" width="196" height="24" fill="none" '
                     f'stroke="{RED}" stroke-width="1.2"/>')
            self._depth += 1
            self.t(sx1 - 98, m + 27, "NOT FOR CONSTRUCTION", size=11, anchor="middle",
                   weight="bold", fill=RED)
            self._depth -= 1

    def _signal_breaks(self, gap=5.0):
        """Where a signal crosses a pipe, interrupt the signal (a short white gap
        either side of the pipe) so the process line reads continuous."""
        pipes = [w_ for w_ in self.wires if not w_.get("signal") and not w_.get("lead")]
        for sw in [w_ for w_ in self.wires if w_.get("signal")]:
            for (a, b) in zip(sw["pts"], sw["pts"][1:]):
                sv = abs(a[0] - b[0]) < 0.5
                for pw in pipes:
                    for (c, d_) in zip(pw["pts"], pw["pts"][1:]):
                        pv = abs(c[0] - d_[0]) < 0.5
                        if sv == pv:
                            continue
                        if sv:
                            x, y = a[0], c[1]
                            ok = min(c[0], d_[0]) + 3 < x < max(c[0], d_[0]) - 3 and \
                                min(a[1], b[1]) + 3 < y < max(a[1], b[1]) - 3
                        else:
                            x, y = c[0], a[1]
                            ok = min(a[0], b[0]) + 3 < x < max(a[0], b[0]) - 3 and \
                                min(c[1], d_[1]) + 3 < y < max(c[1], d_[1]) - 3
                        if not ok:
                            continue
                        pc = pw.get("color", LINE)
                        if sv:
                            self._ln(x, y - gap, x, y + gap, w=3, color="#ffffff")
                            self._ln(x - gap - 1, y, x + gap + 1, y, w=W_MAJ, color=pc)
                        else:
                            self._ln(x - gap, y, x + gap, y, w=3, color="#ffffff")
                            self._ln(x, y - gap - 1, x, y + gap + 1, w=W_MAJ, color=pc)
        # process line over process line: the vertical one breaks (DR-05)
        for i, w1 in enumerate(pipes):
            for w2 in pipes[i + 1:]:
                for (a, b) in zip(w1["pts"], w1["pts"][1:]):
                    for (c, d_) in zip(w2["pts"], w2["pts"][1:]):
                        v1, v2 = abs(a[0] - b[0]) < 0.5, abs(c[0] - d_[0]) < 0.5
                        if v1 == v2:
                            continue
                        (va, vb), (ha, hb) = ((a, b), (c, d_)) if v1 else ((c, d_), (a, b))
                        hcol = (w2 if v1 else w1).get("color", LINE)
                        x, y = va[0], ha[1]
                        if not (min(ha[0], hb[0]) + 3 < x < max(ha[0], hb[0]) - 3 and
                                min(va[1], vb[1]) + 3 < y < max(va[1], vb[1]) - 3):
                            continue
                        self._ln(x, y - 4.5, x, y + 4.5, w=4, color="#ffffff")
                        self._ln(x - 6, y, x + 6, y, w=W_MAJ, color=hcol)

    def _title_block(self, x0, y0, x1, y1):
        self.add(f'<rect x="{x0}" y="{y0}" width="{x1-x0}" height="{y1-y0}" fill="#ffffff" '
                 f'stroke="{LINE}" stroke-width="1.4"/>')
        lw = 100
        self._ln(x0, y0 + 62, x1, y0 + 62, w=0.8)
        self._ln(x0 + lw, y0, x0 + lw, y0 + 62, w=0.8)
        self.logo(x0, y0, lw, 62, path=self.logo_path, company=None)
        self.t(x0 + lw + 8, y0 + 16, (self.company or "ENGINEERING COMPANY").upper(), size=9.5,
               weight="bold")
        if self.client:
            self.t(x0 + lw + 8, y0 + 30, "CLIENT: " + self.client.upper(), size=8.5)
        if self.project:
            self.t(x0 + lw + 8, y0 + 43, "PROJECT: " + self.project.upper()[:34], size=8.5)
        if self.unit:
            self.t(x0 + lw + 8, y0 + 56, "UNIT: " + self.unit.upper(), size=8.5)
        self.t(x0 + 8, y0 + 76, "DRAWING TITLE", size=7.5, fill=SUB)
        self.t((x0 + x1) / 2, y0 + 90, "PIPING AND INSTRUMENTATION DIAGRAM" +
               ("" if self.detailed else " (CONCEPTUAL)"), size=10,
               anchor="middle", weight="bold")
        for i, ln in enumerate(self._wrap(self.title_.upper(), 10, x1 - x0 - 16, bold=True)[:2]):
            self.t((x0 + x1) / 2, y0 + 104 + 12 * i, ln, size=10, anchor="middle", weight="bold")
        ry = y0 + 128
        self._ln(x0, ry, x1, ry, w=0.8)
        fields = [("DWG NO.", self.dwg_no, 0, 168), ("REV", self.rev, 168, 206),
                  ("SHEET", self.sheet_no, 206, 262), ("SCALE", self.scale, 262, 330)]
        for lab, val, a, b in fields:
            if a:
                self._ln(x0 + a, ry, x0 + a, y1, w=0.8)
            self.t(x0 + a + 5, ry + 11, lab, size=7.5, fill=SUB)
            self.t(x0 + a + 5, ry + 30, str(val), size=9.5 if a else 9, weight="bold")

    # ================================================================ review
    BLOCK_TYPES = ("gate", "ball", "plug", "butterfly")
    BREAKERS = ("nozzle", "reducer", "specbreak", "offpage", "end", "psv", "instrument",
                "motor")

    def _adj(self, include_minor=True):
        adj = {nid: [] for nid in self.nodes}
        for i, e in enumerate(self.edges):
            if e["signal"]:
                continue
            ka, kb = self.nodes[e["a"]]["kind"], self.nodes[e["b"]]["kind"]
            if "instrument" in (ka, kb):
                continue
            if not include_minor and e["minor"]:
                continue
            adj[e["a"]].append((e["b"], i))
            adj[e["b"]].append((e["a"], i))
        return adj

    def _pieces(self):
        """Pipe pieces: edges joined through inline items, split at nozzles,
        reducers, spec breaks, relief valves and line ends; a tee joins only
        the edges of the run that passes through it (LN-01..LN-05)."""
        parent = {}

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        def union(i, j):
            parent[find(i)] = find(j)
        pipe_edges = [i for i, e in enumerate(self.edges) if not e["signal"] and
                      "instrument" not in (self.nodes[e["a"]]["kind"], self.nodes[e["b"]]["kind"])]
        for i in pipe_edges:
            parent[i] = i
        inc = {}
        for i in pipe_edges:
            for k in ("a", "b"):
                inc.setdefault(self.edges[i][k], []).append(i)
        for nid, es in inc.items():
            kind = self.nodes[nid]["kind"]
            if kind == "reducer":
                # the reducer pair at a control / on-off valve belongs to the line
                # through the valve station: the line tag runs on through it
                nb = {self.edges[i]["a"] if self.edges[i]["b"] == nid else self.edges[i]["b"]
                      for i in es}
                if any(self.nodes[v]["kind"] in ("cv", "onoff") for v in nb):
                    for i in es[1:]:
                        union(es[0], i)
                    continue
            if kind in self.BREAKERS:
                continue
            if kind == "tee" and self.nodes[nid].get("newtag"):
                continue
            if kind == "tee":
                by_run = {}
                for i in es:
                    by_run.setdefault(self.edges[i]["run"], []).append(i)
                for grp in by_run.values():
                    for i in grp[1:]:
                        union(grp[0], i)
                continue
            for i in es[1:]:
                union(es[0], i)
        groups = {}
        for i in pipe_edges:
            groups.setdefault(find(i), []).append(i)
        return list(groups.values())

    def _describe(self, edge_ids):
        names = []
        for i in edge_ids:
            for k in ("a", "b"):
                n = self.nodes[self.edges[i][k]]
                if n["kind"] == "nozzle":
                    names.append(f"{n['owner']} {n.get('nkind', '')}".strip())
                elif n["kind"] == "offpage":
                    names.append(f"connector {n.get('text')}")
        names = list(dict.fromkeys(names))
        if names:
            return "line at " + " / ".join(names[:3])
        n = self.nodes[self.edges[edge_ids[0]]["a"]]
        return f"line near ({n['pos'][0]:.0f}, {n['pos'][1]:.0f})"

    def _walk(self, start, adj, stop_kinds=("nozzle", "offpage"), max_n=14, first=None):
        """Breadth-first walk from a node along pipes; returns visited nodes in
        order of distance, not crossing other equipment."""
        seen, order, q = {start}, [], [start]
        if first is not None:
            seen.add(first)
            q = [first]
            order.append(first)
        while q and len(order) < max_n:
            nxt = []
            for u in q:
                for v, _ in adj[u]:
                    if v in seen:
                        continue
                    seen.add(v)
                    order.append(v)
                    if self.nodes[v]["kind"] not in stop_kinds:
                        nxt.append(v)
            q = nxt
        return order

    def review(self, verbose=True):
        """Check the drawing against references/pid-rules.md (rules marked
        [auto]) and run the drafting check. Returns a list of Finding."""
        F = []
        add = lambda r, sev, item, msg: F.append(Finding(r, sev, item, msg))
        N = self.nodes
        adj = self._adj()
        # ---------------- sheet (SH)
        if not self.revs:
            add("SH-02", "warning", "revision block", "no revision() rows: add the issue history")
        elif self.revs[-1][0] != self.rev:
            add("SH-02", "error", "revision block",
                f"latest revision {self.revs[-1][0]} differs from title block rev {self.rev}")
        if not any(re.search(r"LEGEND|SYMBOL", t_.upper()) for t_, _ in self.refs):
            add("SH-04", "warning", "reference drawings", "legend sheet not listed")
        body = " ".join(t_["s"] for t_ in self.texts if not t_["internal"])
        used = {int(k) for k in re.findall(r"NOTE (\d+)", body)}
        for k in range(1, len(self.notes_) + 1):
            if k not in used:
                add("SH-06", "warning", f"NOTE {k}", "note in the notes block has no 'NOTE n' "
                    "in the body (stray note)")
        for k in used:
            if k > len(self.notes_):
                add("SH-06", "error", f"NOTE {k}", "body refers to a note that is not in the block")
        # ---------------- identifiers (ID)
        for tg in set(getattr(self, "_dup_tags", [])):
            add("ID-02", "error", tg, "equipment tag used twice")
        for tg, eq in self.equipment.items():
            if eq["kind"] in ("vessel_h", "vessel_v", "tank", "pump_c", "pump_pd", "hx") \
                    and not eq["callout"]:
                add("ID-03", "warning", tg, "no equipment callout (tag, name, design data)")
        # ---------------- lines (LN)
        pieces = self._pieces()
        piece_of = {}
        tag_pieces = {}
        for pi, es in enumerate(pieces):
            for i in es:
                piece_of[i] = pi
            tags = {self.edges[i]["tag"] for i in es if self.edges[i]["tag"]}
            pk = {self.nodes[self.edges[i][k]]["kind"] for i in es for k in ("a", "b")}
            at_nozzle = "nozzle" in pk and pk <= {"nozzle", "reducer", "point", "flange",
                                                  "tap", "fe", "specbreak"}
            # untagged stubs that belong to fittings: a control/on-off valve between its
            # reducers, or a short flange-to-fitting piece (PSV outlet to spec break)
            in_station = pk <= {"reducer", "cv", "onoff", "point", "flange", "tap", "fe"} and \
                bool(pk & {"cv", "onoff"})
            length = sum(abs(self.nodes[self.edges[i]["a"]]["pos"][0] -
                             self.nodes[self.edges[i]["b"]]["pos"][0]) +
                         abs(self.nodes[self.edges[i]["a"]]["pos"][1] -
                             self.nodes[self.edges[i]["b"]]["pos"][1]) for i in es)
            stub = length < 45 and not (pk & {"valve", "check", "cv", "onoff"})
            if not tags and not at_nozzle and not in_station and not stub and \
                    not all(self.edges[i]["minor"] for i in es):
                add("LN-01", "error", self._describe(es), "pipe piece has no line tag")
            if len(tags) > 1:
                add("LN-02", "error", self._describe(es),
                    f"one pipe piece carries several tags: {', '.join(sorted(tags))}")
            for tg in tags:
                tag_pieces.setdefault(tg, []).append(pi)
        for tg, pis in tag_pieces.items():
            if self.tag_format.parse(tg) is None:
                add("LN-03", "error", tg, "line tag does not follow the tag anatomy "
                    f"({'-'.join(self.tag_format.order)})")
            if len(pis) > 1:
                add("LN-02", "warning", tg, f"same line tag on {len(pis)} separate pipe pieces: "
                    "a tag is written once per line; split pieces need their own tags")
        placed = {}
        for tg, rid in self.tags_placed:
            placed[tg] = placed.get(tg, 0) + 1
        for nid, n in N.items():
            if n["kind"] not in ("reducer", "specbreak"):
                continue
            sides = []
            for v, ei in adj[nid]:
                pi = piece_of.get(ei)
                tg = next((self.edges[i]["tag"] for i in pieces[pi] if self.edges[i]["tag"]),
                          None) if pi is not None else None
                sides.append(self.tag_format.parse(tg) if tg else None)
            same_piece = len({piece_of.get(ei) for v, ei in adj[nid]}) == 1
            if len(sides) == 2 and all(sides) and not same_piece:
                a, b = sides
                if n["kind"] == "reducer":
                    sz = set(re.findall(r'(\d+(?:\s\d/\d)?|\d/\d)"', n.get("sizes") or ""))
                    have = {a["size"].rstrip('"'), b["size"].rstrip('"')}
                    if sz and sz != have:
                        add("LN-04", "error", f"reducer {n.get('sizes')}",
                            f"sizes do not match the line tags on its sides ({a['size']} / {b['size']})")
                    if a.get("spec") and b.get("spec") and a["spec"] != b["spec"]:
                        add("LN-05", "error", f"reducer {n.get('sizes')}",
                            f"piping class changes {a['spec']} -> {b['spec']} without a spec-break symbol")
                else:
                    specs = {a.get("spec"), b.get("spec")}
                    if {n["before"], n["after"]} != specs:
                        add("LN-05", "warning", f"spec break {n['before']}/{n['after']}",
                            f"classes in the adjacent line tags are {', '.join(sorted(s for s in specs if s))}")
            elif len(sides) == 2 and n["kind"] == "reducer" and any(sides) and \
                    sides[0] and sides[1] is None:
                pass
        # ---------------- valves (VL, PR)
        for nid, n in N.items():
            k = n["kind"]
            if k in ("cv", "onoff"):
                if n.get("fail") not in ("FC", "FO", "FL", "FL/DO", "FL/DC", "FAI"):
                    add("VL-02", "error", n["tag"], "automatic valve without fail position (FC/FO/FL)")
                f = n.get("func", "")
                if k == "cv" and not re.match(r"^[A-Z][A-Z]?V$", f):
                    add("VL-04", "warning", n["tag"], "control valve tag should be variable + V "
                        "(FV, LV, PV, TV...)")
                if k == "onoff" and not re.match(r"^(XV|UV|KV|HV|SDV|BDV|ESDV|EBV|[A-Z]{1,2}SV|[A-Z]Y?V)$", f):
                    add("VL-04", "warning", n["tag"], "on/off valve tag should be XV, UV, SDV, KV, HV ...")
            if k == "cv" and n.get("station") is not False:
                nb = [v for v, _ in adj[nid]]
                if len(nb) == 2:
                    adj2 = {u: [(v, i) for v, i in vs if v != nid] for u, vs in adj.items()}
                    seen, q, ok = {nb[0]}, [nb[0]], False
                    for _ in range(14):
                        nxt = []
                        for u in q:
                            for v, _ in adj2[u]:
                                if v == nb[1]:
                                    ok = True
                                if v not in seen and N[v]["kind"] not in ("nozzle", "offpage"):
                                    seen.add(v)
                                    nxt.append(v)
                        q = nxt
                    if not ok:
                        add("VL-05", "warning", n["tag"], "control valve has no bypass / block-valve "
                            "station; use cv_station() or set station=False and state why in a note")
                    up = self._walk(nid, adj, max_n=6, first=nb[0])
                    dn = self._walk(nid, adj, max_n=6, first=nb[1])
                    for side_, lst in (("upstream", up), ("downstream", dn)):
                        if not any(N[v]["kind"] == "valve" and N[v].get("vtype") in self.BLOCK_TYPES
                                   and N[v].get("role") not in ("drain", "vent") for v in lst):
                            add("VL-05", "warning", n["tag"], f"no block valve {side_} of the control valve")
            if k == "regulator" and not n.get("setpoint"):
                add("VL-04", "warning", n["tag"], "regulator without set point")
            if k == "psv":
                for key, lab in (("set", "set pressure"), ("size", "size (in x orifice x out)"),
                                 ("case", "governing case")):
                    if not n.get(key):
                        add("PR-01", "error", n["tag"], f"PSV without {lab}")
                near = self._walk(nid, adj, max_n=6)
                for v in near[:4]:
                    vn = N[v]
                    if vn["kind"] == "valve" and vn.get("role") not in ("drain", "vent"):
                        if vn.get("vpos") not in ("CSO", "LO") or not vn.get("fp"):
                            add("PR-03", "error", n["tag"], "block valve at the PSV must be FP and "
                                "CSO (or LO)")
                if not any(N[v]["kind"] == "specbreak" for v in near):
                    add("PR-04", "warning", n["tag"], "no spec break on the PSV outlet side")
                out_n = [e["b"] for e in self.edges if e["a"] == nid and not e.get("signal")]
                if out_n:
                    dn = self._walk(nid, adj, max_n=8, first=out_n[0])
                    blk = [i for i, v in enumerate(dn) if N[v]["kind"] == "valve"
                           and N[v].get("role") not in ("drain", "vent")]
                    brk = [i for i, v in enumerate(dn) if N[v]["kind"] == "specbreak"]
                    if blk and brk and brk[0] < blk[0]:
                        add("PR-04", "error", n["tag"], "spec break between the PSV and its outlet "
                            "block valve: with the PSV isolated and its seat passing, that section "
                            "is closed in at upstream pressure; move the spec break after the outlet "
                            "block valve")
        # ---------------- isolation spans (IS-03)
        bounds = ("check", "psv", "nozzle", "offpage", "end")
        done = set()
        for nid, n in N.items():
            if not (n["kind"] == "check" or (n["kind"] == "valve" and n.get("vtype") in
                                             self.BLOCK_TYPES and n.get("role") is None)):
                continue
            for v0, _ in adj[nid]:
                prev, cur, drained, steps = nid, v0, False, 0
                while steps < 20:
                    steps += 1
                    cn = N[cur]
                    if cn["kind"] == "branch":
                        drained = True
                    is_block = cn["kind"] == "valve" and cn.get("vtype") in self.BLOCK_TYPES \
                        and cn.get("role") is None
                    if is_block or cn["kind"] in bounds or cn["kind"] == "tee":
                        break
                    nxt = [v for v, _ in adj[cur] if v != prev and
                           N[v].get("role") not in ("drain", "vent")]
                    if len(nxt) != 1:
                        cur = None
                        break
                    prev, cur = cur, nxt[0]
                if cur is None:
                    continue
                cn = N[cur]
                is_block = cn["kind"] == "valve" and cn.get("vtype") in self.BLOCK_TYPES \
                    and cn.get("role") is None
                pair = tuple(sorted((nid, cur)))
                if (is_block or cn["kind"] in ("check", "psv")) and not drained \
                        and pair not in done and not (n["kind"] == "check" and cn["kind"] == "check"):
                    done.add(pair)
                    if n["kind"] == "psv" or cn["kind"] == "psv":
                        continue
                    a_, b_ = n.get("tag") or n.get("vtype") or n["kind"], \
                        cn.get("tag") or cn.get("vtype") or cn["kind"]
                    add("IS-03", "warning", f"span {a_} -> {b_} near ({cn['pos'][0]:.0f}, "
                        f"{cn['pos'][1]:.0f})", "isolable span without a drain (or vent)")
        # ---------------- pumps (PU)
        motor_sig = {s_["b"] for s_ in self.signals} | {s_["a"] for s_ in self.signals}
        for tg, eq in self.equipment.items():
            if eq["kind"] not in ("pump_c", "pump_pd"):
                continue
            suc = next(n_ for n_ in eq["nozzles"] if N[n_].get("nkind") == "suction")
            dis = next(n_ for n_ in eq["nozzles"] if N[n_].get("nkind") == "discharge")
            up = [N[v] for v in self._walk(suc, adj, stop_kinds=("nozzle", "offpage", "tee"))]
            dn = [N[v] for v in self._walk(dis, adj, stop_kinds=("nozzle", "offpage", "tee"))]
            if not adj[suc]:
                add("PU-01", "error", tg, "suction not connected")
            elif not any(v["kind"] == "valve" and v.get("vtype") in self.BLOCK_TYPES and
                         v.get("role") is None for v in up):
                add("PU-01", "error", tg, "no block valve on the suction")
            elif eq["kind"] == "pump_c" and not any(v["kind"] == "strainer" for v in up):
                add("PU-01", "warning", tg, "no strainer (temporary or permanent) on the suction")
            if not adj[dis]:
                add("PU-02", "error", tg, "discharge not connected")
            else:
                if not any(v["kind"] == "check" for v in dn):
                    add("PU-02", "error", tg, "no check valve on the discharge")
                if not any(v["kind"] == "valve" and v.get("vtype") in self.BLOCK_TYPES and
                           v.get("role") is None for v in dn):
                    add("PU-02", "error", tg, "no block valve on the discharge")
                insts = [i_ for v in dn if v["kind"] == "tap" for i_ in [v.get("inst", "")]]
                if not any(i_.startswith("P") for i_ in insts):
                    add("IN-07", "warning", tg, "no pressure gauge / indicator on the discharge")
            if eq["kind"] == "pump_pd" and not any(v["kind"] == "psv" for v in dn):
                add("PU-06", "error", tg, "positive displacement pump without discharge relief valve")
            kinds = {N[n_].get("nkind") for n_ in eq["nozzles"]}
            if "drain" not in kinds:
                add("PU-03", "warning", tg, "no casing drain (pump_vent_drain())")
            if "vent" not in kinds and eq["kind"] == "pump_c":
                add("PU-03", "warning", tg, "no casing vent")
            if eq.get("motor_node") and eq["motor_node"] not in motor_sig:
                add("PU-07", "warning", tg, "driver has no start/stop or trip signal shown")
            if re.search(r"[A-Z]$", tg) and eq["callout"] is not None and \
                    not re.search(r"\d\s*[xX]\s*\d+\s*%", " ".join(str(v) for v in eq["callout"].values()) + " " +
                                  " ".join(eq["callout"].keys())):
                base = tg[:-1]
                if any(t2 != tg and t2.startswith(base) for t2 in self.equipment):
                    add("PU-04", "warning", tg, "spare pumps: state the sparing (e.g. 2 x 100%) "
                        "in the callout")
        # ---------------- containers (VS) and exchangers (HX)
        sig_adj = {}
        for s_ in self.signals:
            sig_adj.setdefault(s_["a"], set()).add(s_["b"])
            sig_adj.setdefault(s_["b"], set()).add(s_["a"])
        for lst in self.instruments.values():          # repeated bubbles of one device
            ids = [i_["node"] for i_ in lst]
            for a_ in ids:
                for b_ in ids:
                    if a_ != b_:
                        sig_adj.setdefault(a_, set()).add(b_)
        for tg, eq in self.equipment.items():
            if eq["kind"] not in ("vessel_h", "vessel_v", "tank", "hx"):
                continue
            kinds = [N[n_].get("nkind") for n_ in eq["nozzles"]]
            insts = set()
            for n_ in eq["nozzles"]:
                for e in self.edges:
                    for a_, b_ in ((e["a"], e["b"]), (e["b"], e["a"])):
                        if a_ == n_ and N[b_]["kind"] == "instrument":
                            insts.add(N[b_]["func"])
            if eq["kind"] == "hx":
                if kinds.count("vent") < 2 or kinds.count("drain") < 2:
                    add("HX-01", "warning", tg, "vents and drains needed on both sides")
                continue
            for need, rule in (("vent", "VS-03"), ("drain", "VS-03")):
                if need not in kinds:
                    add(rule, "warning", tg, f"no {need} nozzle")
            if "manway" not in kinds:
                add("VS-03", "warning", tg, "no manway")
            if not eq["levels"]:
                add("VS-02", "warning", tg, "liquid levels (HHLL..LLLL) not shown")
            else:
                if not any(f.startswith("LG") for f in insts):
                    add("VS-07", "warning", tg, "no level gauge (LG)")
                if not any(f.startswith("LT") or f.startswith("LIT") for f in insts):
                    add("VS-07", "warning", tg, "no level transmitter")
            has_psv = False
            for n_ in eq["nozzles"]:
                if any(N[v]["kind"] == "psv" for v in self._walk(n_, adj, max_n=5)):
                    has_psv = True
            if not has_psv and not eq.get("relief"):
                add("VS-05", "warning", tg, "no pressure relief device (or set "
                    "equipment[tag]['relief'] = 'by ...' to say where it is)")
        # ---------------- instruments and loops (IN)
        for tag, lst in self.instruments.items():
            for info in lst:
                f = info["func"]
                if info["kind"] in ("psv", "cv", "onoff", "regulator"):
                    continue
                if not re.match(r"^[A-Z]{1,6}$", f) or not re.match(r"^[0-9]{2,6}[A-Z]?\d?$", info["loop"]):
                    add("IN-01", "warning", tag, "tag should be function letters + loop number")
                ctrl = len(f) >= 2 and "C" in f[1:] and not f.endswith("CV")
                if ctrl and info["kind"] == "discrete" and info["loc"] == "field":
                    add("IN-02", "warning", tag, "controller drawn as a field instrument "
                        "(use kind='dcs' or 'plc')")
                if ctrl:
                    same = {i_["node"] for i_ in lst}
                    ins = [s_ for s_ in self.signals if s_["b"] in same]
                    outs = [s_ for s_ in self.signals if s_["a"] in same]
                    if not ins:
                        add("IN-03", "error", tag, "controller has no measurement signal in")
                    if not outs:
                        add("IN-03", "error", tag, "controller has no output to a final element")
        for nid, n in N.items():
            if n["kind"] in ("cv", "onoff") and not any(s_["b"] == nid for s_ in self.signals):
                add("IN-03", "error", n["tag"], "automatic valve receives no signal")
        # dry-run protection (PU-08): a low-low level trip reaching the pump driver
        for tg, eq in self.equipment.items():
            if eq["kind"] not in ("pump_c", "pump_pd") or not eq.get("motor_node"):
                continue
            suc = next(n_ for n_ in eq["nozzles"] if N[n_].get("nkind") == "suction")
            src = [N[v] for v in self._walk(suc, adj, stop_kinds=("offpage",), max_n=40)
                   if N[v]["kind"] == "nozzle" and N[v].get("owner") != tg]
            vessels = {s_["owner"] for s_ in src if self.equipment.get(s_["owner"], {}).get("levels")}
            if not vessels:
                continue
            lows = [info["node"] for lst in self.instruments.values() for info in lst
                    if info["func"].startswith("L") and ("LL" in info["func"] or
                                                         "LL" in str(info.get("extra", "")))]
            lows += [i_["node"] for lst in self.instruments.values() for i_ in lst
                     if i_["func"] in ("LSLL", "LALL", "LZLL")]
            reach, q = set(lows), list(lows)
            for _ in range(5):
                nxt = []
                for u in q:
                    for v in sig_adj.get(u, ()):
                        if v not in reach:
                            reach.add(v)
                            nxt.append(v)
                q = nxt
            if eq["motor_node"] not in reach:
                add("PU-08", "warning", tg, f"no low-low level trip from {', '.join(sorted(vessels))} "
                    "to the pump driver (dry-run protection)")
        # ---------------- connectors and visiting streams (DR)
        for c in self.connectors:
            bx = c["box"]
            near = min(bx[0] - self.area[0], self.area[2] - bx[2], bx[1] - self.area[1],
                       self.area[3] - bx[3])
            if near > 160 and not c["utility"]:
                add("DR-09", "warning", f"connector {c['text']}", "off-page connector far from "
                    "the sheet edge")
            if not c["utility"] and not c["dwg"]:
                add("DR-09", "warning", f"connector {c['text']}", "no drawing number")
        for es in pieces:
            kinds = [self.nodes[self.edges[i][k]]["kind"] for i in es for k in ("a", "b")]
            if kinds.count("offpage") >= 2 and "nozzle" not in kinds and "tee" not in kinds:
                add("DR-04", "warning", self._describe(es), "visiting stream (touches nothing on "
                    "this sheet)")
        # ---------------- drafting (DR-05/06)
        for s in self.check(verbose=False):
            add("DR-06", "error", "drafting", s)
        # ---------------- rules shared with the drawing check (graph)
        try:
            F += self.graph_findings()
        except Exception as exc:                    # never let the check stop a drawing
            add("DR-04", "warning", "graph check", f"graph rules not run: {exc}")
        if not self.detailed:
            F = [f for f in F if _keep_in_conceptual(f)]
        self._findings = F
        if verbose:
            ne = sum(f.severity == "error" for f in F)
            nw = sum(f.severity == "warning" for f in F)
            print(f"P&ID review ({self.detail}): {ne} error(s), {nw} warning(s), "
                  f"{len(self.crossings())} line crossing(s)  [rules: references/pid-rules.md]")
            for f in sorted(F, key=lambda f: (f.severity != "error", f.rule)):
                print("  ", f)
        return F

    # ================================================================ graph checks
    EQ_KINDS = {"tank": "tank", "vessel_v": "vessel", "vessel_h": "vessel", "column": "column",
                "pump_c": "centrifugal_pump", "pump_pd": "positive_displacement_pump",
                "hx": "heat_exchanger", "compressor": "compressor", "blower": "blower"}
    VALVE_KINDS = {"gate": "gate_valve", "globe": "globe_valve", "ball": "ball_valve",
                   "butterfly": "butterfly_valve", "plug": "plug_valve", "needle": "needle_valve",
                   "diaphragm": "diaphragm_valve"}
    COMP_KINDS = {"check": "check_valve", "cv": "control_valve", "onoff": "on_off_valve",
                  "regulator": "regulator", "psv": "relief_valve", "trap": "steam_trap",
                  "strainer": "strainer", "reducer": "reducer", "blind": "spectacle_blind",
                  "ro": "orifice", "fe": "flow_element"}
    # rules of the drawing check (pid_check.py) that review() takes from the graph
    GRAPH_RULES = {"VL-01", "VL-10", "IN-09", "VS-09", "VS-10", "PU-10", "HX-04", "UT-06", "PR-05"}

    def to_graph(self):
        """The sheet as the process graph pid_check.py reads (graph.json format),
        so a drawn sheet and a checked drawing are judged by the same code."""
        N, nodes, edges = self.nodes, {}, []
        alias = {}

        def put(i, typ, **kw):
            if i not in nodes:
                nodes[i] = {"id": i, "type": typ, "label": kw.pop("label", i), "provenance": [],
                            "attributes": kw.pop("attributes", {}), **kw}
            return i
        for tg, e in self.equipment.items():
            a = {}
            if e.get("relief"):              # a written relief basis answers the relief rules
                a["exceptions"] = {"HX-04": e["relief"], "VS-05": e["relief"]}
            put(tg, "Equipment", tag=tg, kind=self.EQ_KINDS.get(e["kind"], "other"), attributes=a)
        for nid, n in N.items():
            k = n["kind"]
            if k in ("nozzle", "motor") and n.get("owner") in self.equipment:
                alias[nid] = n["owner"]
            elif k == "instrument":
                letters = n.get("func", "")
                var = {"P": "pressure", "T": "temperature", "L": "level", "F": "flow",
                       "A": "analysis"}.get(letters[:1])
                alias[nid] = put(n["tag"], "Instrument", tag=n["tag"], label=n["tag"],
                                 attributes={"isa_letters": letters, "variable": var,
                                             "location": "field" if n.get("loc") == "field" else "dcs",
                                             "alarms": n.get("extra") or "",
                                             "interlock": n.get("ikind") == "sis" and letters == "I"})
            elif k == "offpage":
                lab = n["text"] if n.get("utility") else ("FROM " if n.get("incoming") else "TO ") + n["text"]
                typ = "Boundary" if n.get("utility") else "OffPageConnector"
                alias[nid] = put(f"C{nid}", typ, label=lab, name=lab,
                                 attributes={"direction": "source" if n.get("incoming") else "sink"})
            elif k == "valve":
                role = n.get("role")
                kind = role if role in ("drain", "vent") else \
                    self.VALVE_KINDS.get(n.get("vtype"), "gate_valve")
                a = {"lock": n.get("vpos")} if n.get("vpos") in ("LO", "LC", "CSO", "CSC") else {}
                alias[nid] = put(f"N{nid}", "Component", tag=n.get("tag"), kind=kind,
                                 label=n.get("tag") or kind.replace("_", " "), attributes=a)
            elif k in self.COMP_KINDS:
                a = {}
                if n.get("fail"):
                    a["fail_position"] = n["fail"]
                if n.get("set"):
                    a["set"] = n["set"]
                kind = self.COMP_KINDS[k]
                alias[nid] = put(n.get("tag") or f"N{nid}", "Component", tag=n.get("tag"), kind=kind,
                                 label=n.get("tag") or kind.replace("_", " "), attributes=a)
            elif k == "end":
                nm = (n.get("to") or n.get("role") or "end").upper()
                alias[nid] = put(f"END{nid}", "Boundary", label=nm, name=nm,
                                 attributes={"direction": "sink"})
            else:                                  # point, tee, tap, flange, spec break...
                alias[nid] = put(f"S{nid}", "PipeSegment", attributes={})
                if k == "tap" and n.get("inst"):
                    pass                            # the lead edge below gives MEASURES
        inst = {nid for nid, n in N.items() if n["kind"] == "instrument"}
        for e in self.edges:
            a, b = alias.get(e["a"]), alias.get(e["b"])
            if a is None or b is None or a == b:
                continue
            if e["a"] in inst or e["b"] in inst:   # impulse lead: the instrument senses there
                i, at = (a, b) if e["a"] in inst else (b, a)
                edges.append({"source": i, "target": at, "type": "MEASURES", "attributes": {}})
                continue
            edges.append({"source": a, "target": b, "type": "FLOWS_TO", "attributes": {}})
        for sg in self.signals:
            a, b = alias.get(sg["a"]), alias.get(sg["b"])
            if a is None or b is None or a == b:
                continue
            edges.append({"source": a, "target": b, "type": "SIGNAL_TO", "attributes": {}})
            la = nodes[a]["attributes"].get("isa_letters", "") if a in nodes else ""
            if la == "I" or (len(la) > 1 and la[1] == "S"):
                edges.append({"source": a, "target": b, "type": "TRIPS", "attributes": {}})
        return {"nodes": list(nodes.values()), "edges": edges, "issues": []}

    def graph_findings(self, rules=None):
        """Run the drawing check (pid_check.py) on this sheet's graph and
        return its findings for `rules` (default GRAPH_RULES) as Finding."""
        import pid_check
        rules = self.GRAPH_RULES if rules is None else set(rules)
        g = pid_check.Graph(self.to_graph())
        out = []
        for f in pid_check.Checker(g).run():
            if f["rule"] in rules and f["severity"] != "info":
                item, msg = f["item"] or "sheet", f["message"]
                if msg.startswith(item + ": "):
                    msg = msg[len(item) + 2:]
                out.append(Finding(f["rule"], f["severity"], item, msg))
        return out

    # ================================================================ output
    def report(self, path):
        """Markdown review report: findings by rule, plus the equipment, line
        and instrument lists drawn on the sheet."""
        F = self._findings if self._findings is not None else self.review(verbose=False)
        L = [f"# P&ID review: {self.dwg_no} rev {self.rev}", "",
             f"**{self.title_}** ({self.status}, {self.detail} level). Rules: `references/pid-rules.md` "
             "(ISA-5.1, ISO 10628, P&ID development practice).", "",
             f"{sum(f.severity == 'error' for f in F)} error(s), "
             f"{sum(f.severity == 'warning' for f in F)} warning(s).", ""]
        if F:
            L += ["| Rule | Severity | Item | Finding |", "|---|---|---|---|"]
            for f in sorted(F, key=lambda f: (f.severity != "error", f.rule)):
                L.append(f"| {f.rule} | {f.severity} | {f.item} | {f.msg} |")
        L += ["", "## Equipment", ""]
        for tg, eq in self.equipment.items():
            co = "; ".join(f"{k} {v}".strip() for k, v in (eq["callout"] or {}).items())
            L.append(f"- **{tg}** ({eq['kind']}) {co}")
        L += ["", "## Line tags", ""]
        for tg in sorted({t_ for t_, _ in self.tags_placed}):
            L.append(f"- `{tg}`")
        L += ["", "## Instruments and valves", ""]
        for tg in sorted(self.instruments):
            L.append(f"- {tg}")
        L += ["", "Judgement rules (marked [judge] in the rulebook) are not checked here: "
              "isolation philosophy, minimum-flow protection, control-valve location, "
              "and the design check against PFD, H&MB and data sheets."]
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(L) + "\n")
        return path

    def model(self):
        """The drawn P&ID as data: equipment, nodes, pipe/signal edges, pieces
        with their line tags, instruments and connectors."""
        eqs = {t_: {k: v for k, v in e.items() if not k.startswith("_")}
               for t_, e in self.equipment.items()}
        pieces = []
        for es in self._pieces():
            tags = sorted({self.edges[i]["tag"] for i in es if self.edges[i]["tag"]})
            nodes = sorted({self.edges[i][k] for i in es for k in ("a", "b")})
            pieces.append({"tags": tags, "nodes": nodes})
        return {"format": "pid-model/1",
                "drawing": {"number": self.dwg_no, "rev": self.rev, "title": self.title_,
                            "sheet": self.sheet_no, "status": self.status},
                "equipment": eqs, "nodes": list(self.nodes.values()), "edges": self.edges,
                "pieces": pieces, "signals": self.signals, "connectors": self.connectors,
                "notes": self.notes_, "references": self.refs}

    def save(self, path, formats=("png", "pdf", "vsdx"), paper="A3", dpi=None, qa=True):
        """Finish the sheet, run review() (printed), write the SVG with PNG,
        PDF and Visio next to it, plus <name>_review.md and <name>_model.json."""
        self.finish()
        if qa:
            self.review()
            self.report(re.sub(r"\.svg$", "", path) + "_review.md")
        with open(re.sub(r"\.svg$", "", path) + "_model.json", "w", encoding="utf-8") as fh:
            json.dump(self.model(), fh, indent=1, default=str)
        return super().save(path, formats=formats, paper=paper, dpi=dpi, qa=False)


# ---------------------------------------------------------------- item recipes
def pump_suction(strainer_tag=None, reducer=None, pi_loop=None, block="gate", ecc="FOT",
                 pi_side=1):
    """Centrifugal pump suction in flow order (PU-01): block valve,
    strainer, reducer (eccentric FOT by default), pressure gauge."""
    items = [Valve(block), Strainer(strainer_tag, temporary=True)]
    if reducer:
        items.append(Reducer(reducer, ecc=ecc))
    if pi_loop:
        items.append(Tap("PI", pi_loop, side=pi_side))
    return items


def pump_discharge(enlarger=None, pi_loop=None, block="gate", drain=True, tag_after=None):
    """Centrifugal pump discharge in flow order (PU-02): enlarger,
    pressure gauge, check valve, drain, block valve."""
    items = []
    if enlarger:
        items.append(Reducer(enlarger, enlarger=True, tag=tag_after, label_side=-1))
    if pi_loop:
        items.append(Tap("PI", pi_loop))
    items.append(Check())
    if drain:
        items.append(Drain())
    items.append(Valve(block))
    return items
