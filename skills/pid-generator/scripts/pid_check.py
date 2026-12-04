"""Check an existing P&ID against the P&ID development rules.

The drawing is first read into a process graph (graph.json, made by
reader/pid_read.py from the reading files: equipment, components,
instruments, pipe segments and signals, each with its position on the
sheet). This module runs the connectivity rules of references/pid-rules.md
on that graph and marks every finding on a copy of the original PDF with a
numbered cloud.

    python3 pid_check.py W/graph.json --pdf drawing.pdf --out W/check

Writes <out>_check.md (report), <out>_check.json (findings) and, with --pdf,
<out>_markup.pdf plus a PNG preview of each marked page.

Only rules that can be judged from connectivity run here. Layout rules
(crossings, text clashes) belong to sheets drawn with pid_sheet.py. The result
is only as good as the reading of the drawing: items the reader could not see
cannot be checked, and every finding needs an engineer's look.
"""
import argparse
import json
import os
import re
from collections import defaultdict, deque

BLOCK = {"gate_valve", "ball_valve", "plug_valve", "butterfly_valve", "knife_gate_valve",
         "manual_valve", "diaphragm_valve"}
THROTTLE = {"globe_valve", "needle_valve"}
CHECK = {"check_valve"}
RELIEF = {"relief_valve", "rupture_disc"}
AUTO = {"control_valve", "on_off_valve", "motor_operated_valve", "solenoid_valve"}
PUMPS = {"pump", "centrifugal_pump", "positive_displacement_pump", "metering_pump",
         "slurry_pump", "sump_pump"}
PD_PUMPS = {"positive_displacement_pump", "metering_pump"}
VESSELS = {"vessel", "pressure_vessel", "column", "separator", "reactor", "scrubber",
           "tank", "agitated_tank", "drum"}
TANKS = {"tank", "agitated_tank", "pond", "sump", "box"}
LOCKED_OPEN = {"LO", "CSO"}
DRAIN_SINKS = re.compile(r"\b(HCD|OD|CD|CBD|OWS|DRAIN|SEWER|SOW|CWW|AOD|COD)\b", re.I)
VENT_SINKS = re.compile(r"\b(ATM|VENT|FLG|FLARE|HP ?FL|LP ?FL)\b", re.I)
UTILITY_SOURCES = re.compile(r"\b(NIT|N2|IA|PA|UA|LPS|MPS|HPS|STEAM|PW|FW|SW|DW|BFW|UTILITY)\b", re.I)

SEV_ORDER = {"error": 0, "warning": 1, "info": 2}


class Graph:
    def __init__(self, g):
        self.raw = g
        self.n = {x["id"]: x for x in g["nodes"]}
        self.succ, self.pred = defaultdict(list), defaultdict(list)
        self.sig_out, self.sig_in = defaultdict(list), defaultdict(list)
        self.measures = defaultdict(list)          # target -> instruments
        self.measured_by = {}                      # instrument -> target
        self.trips = defaultdict(list)
        self.actuates_in = defaultdict(list)
        for e in g["edges"]:
            s, t, ty = e["source"], e["target"], e["type"]
            if ty == "FLOWS_TO":
                self.succ[s].append(t); self.pred[t].append(s)
            elif ty == "SIGNAL_TO":
                self.sig_out[s].append(t); self.sig_in[t].append(s)
            elif ty == "MEASURES":
                self.measures[t].append(s); self.measured_by[s] = t
            elif ty == "TRIPS":
                self.trips[t].append(s)
            elif ty == "ACTUATES":
                self.actuates_in[t].append(s)

    def typ(self, i):
        return self.n.get(i, {}).get("type")

    def kind(self, i):
        return self.n.get(i, {}).get("kind") or ""

    def attr(self, i, k, d=None):
        return (self.n.get(i, {}).get("attributes") or {}).get(k, d)

    def label(self, i):
        x = self.n.get(i, {})
        return x.get("tag") or x.get("label") or i

    def is_stop(self, i):
        return self.typ(i) in ("Equipment", "Boundary", "OffPageConnector")

    def walk(self, start, down=True, max_items=12):
        """Items met along the pipe from start, nearest first, branching at tees,
        until equipment, a boundary or an off-page connector. Returns a list of
        (item, depth) for components and in-line instruments, plus the ends."""
        nxt = self.succ if down else self.pred
        seen, out, ends = {start}, [], []
        q = deque([(v, 1) for v in nxt[start]])
        while q:
            v, d = q.popleft()
            if v in seen:
                continue
            seen.add(v)
            if self.is_stop(v):
                ends.append(v)
                continue
            if self.typ(v) in ("Component", "Instrument"):
                out.append((v, d))
                if len(out) >= max_items:
                    continue
            for w in nxt[v]:
                q.append((w, d + 1))
        return out, ends

    def first_run(self, start, down=True):
        """Items on the run leaving start up to the first tee or end, in order."""
        nxt = self.succ if down else self.pred
        back = self.pred if down else self.succ
        items, v = [], start
        cur = nxt[v]
        while len(cur) == 1:
            v = cur[0]
            if self.is_stop(v):
                break
            if len(back[v]) > 1 and v != start:
                break
            if self.typ(v) in ("Component", "Instrument"):
                items.append(v)
            cur = nxt[v]
        return items

    def bbox(self, i):
        for p in self.n.get(i, {}).get("provenance") or []:
            if p.get("bbox"):
                return p.get("page"), p["bbox"]
        return None, None

    def segment_bbox(self, seg):
        """A pipe segment has no box of its own: use its neighbours."""
        for v in self.pred[seg] + self.succ[seg]:
            pg, b = self.bbox(v)
            if b:
                return pg, b
        return None, None


class Checker:
    def __init__(self, g):
        self.g = g
        self.findings = []

    def add(self, rule, sev, items, msg):
        items = [i for i in items if i]
        self.findings.append({"rule": rule, "severity": sev, "items": items,
                              "item": self.g.label(items[0]) if items else "", "message": msg})

    # ---------------------------------------------------------------- rules
    def pumps(self):
        g = self.g
        for p, x in g.n.items():
            if x["type"] != "Equipment" or g.kind(p) not in PUMPS:
                continue
            if g.attr(p, "status") in ("future", "demolish"):
                continue
            up, _ = g.walk(p, down=False)
            dn, _ = g.walk(p, down=True)
            upk = [g.kind(i) for i, _ in up]
            dnk = [(i, g.kind(i)) for i, _ in dn]
            if not any(k in BLOCK for k in upk):
                self.add("PU-01", "error", [p], f"{g.label(p)}: no block valve on the suction")
            if not any(k in CHECK for _, k in dnk):
                self.add("PU-02", "error", [p], f"{g.label(p)}: no check valve on the discharge")
            if not any(k in BLOCK for _, k in dnk):
                self.add("PU-02", "error", [p], f"{g.label(p)}: no block valve on the discharge")
            run = [g.kind(i) for i in g.first_run(p)]
            if CHECK & set(run) and BLOCK & set(run):
                ic = min(i for i, k in enumerate(run) if k in CHECK)
                ib = min(i for i, k in enumerate(run) if k in BLOCK)
                if ib < ic:
                    self.add("PU-02", "warning", [p],
                             f"{g.label(p)}: block valve before the check valve on the discharge "
                             "(check valve goes next to the pump)")
            if g.kind(p) in PD_PUMPS and not any(k in RELIEF for _, k in dnk):
                self.add("PU-06", "error", [p], f"{g.label(p)}: positive displacement pump without "
                         "a relief valve on the discharge")
            # pressure gauge on the discharge
            segs = self._segments(p, down=True)
            if not any(g.attr(i, "variable") == "pressure" for s in segs for i in g.measures[s]):
                self.add("IN-07", "warning", [p], f"{g.label(p)}: no pressure gauge/transmitter on the discharge")
            # dry-run protection
            srcs = self._sources(p)
            for v in srcs:
                if g.kind(v) not in VESSELS:
                    continue
                lows = [i for i in g.measures[v] if g.attr(i, "variable") == "level"]
                trips = [i for i in g.trips[p]] + [s for s in g.sig_in[p]]
                if not trips:
                    self.add("PU-08", "warning", [p, v], f"{g.label(p)}: no trip from the low-low level of "
                             f"{g.label(v)} (dry-run protection)")
                elif not lows:
                    self.add("PU-08", "warning", [p, v], f"{g.label(v)} has no level instrument to protect {g.label(p)}")

    def _segments(self, start, down=True):
        nxt = self.g.succ if down else self.g.pred
        out, v, seen = [], start, set()
        q = deque(nxt[start])
        while q:
            v = q.popleft()
            if v in seen or self.g.is_stop(v):
                continue
            seen.add(v)
            if self.g.typ(v) == "PipeSegment":
                out.append(v)
            if len(seen) > 12:
                break
            q.extend(nxt[v])
        return out

    def _sources(self, item):
        _, ends = self.g.walk(item, down=False)
        return [e for e in ends if self.g.typ(e) == "Equipment"]

    def control_valves(self):
        g = self.g
        for v, x in g.n.items():
            if x["type"] != "Component" or g.kind(v) not in AUTO:
                continue
            if not g.attr(v, "fail_position"):
                self.add("VL-02", "warning", [v], f"{g.label(v)}: fail position (FC/FO/FL) not shown")
            if not (g.sig_in[v] or g.actuates_in[v] or g.trips[v]):
                self.add("IN-03", "error", [v], f"{g.label(v)}: automatic valve with no signal from a "
                         "controller or interlock")
            if g.kind(v) != "control_valve":
                continue
            up = g.first_run(v, down=False)
            dn = g.first_run(v, down=True)
            if not any(g.kind(i) in BLOCK for i in up) or not any(g.kind(i) in BLOCK for i in dn):
                # a bypass around the valve also counts as a station with blocks on the legs
                if not self._bypassed(v):
                    self.add("VL-05", "warning", [v], f"{g.label(v)}: no block valves around the control "
                             "valve and no bypass (it cannot be maintained on line)")

    def _bypassed(self, v):
        g = self.g
        ups = set()
        q, seen = deque(g.pred[v]), set()
        while q and len(seen) < 8:
            a = q.popleft()
            if a in seen or g.is_stop(a):
                continue
            seen.add(a); ups.add(a); q.extend(g.pred[a])
        downs = set()
        q, seen = deque(g.succ[v]), set()
        while q and len(seen) < 8:
            a = q.popleft()
            if a in seen or g.is_stop(a):
                continue
            seen.add(a); downs.add(a); q.extend(g.succ[a])
        for a in ups:
            for b in g.succ[a]:
                if b == v or b in ups:
                    continue
                q, seen = deque([b]), set()
                while q and len(seen) < 10:
                    c = q.popleft()
                    if c in seen or c == v or g.is_stop(c):
                        continue
                    if c in downs:
                        return True
                    seen.add(c); q.extend(g.succ[c])
        return False

    def relief(self):
        g = self.g
        psvs = [v for v, x in g.n.items() if x["type"] == "Component" and g.kind(v) in RELIEF]
        for v in psvs:
            if not (g.attr(v, "set") or g.attr(v, "set_pressure")):
                self.add("PR-01", "warning", [v], f"{g.label(v)}: set pressure not shown beside the relief valve")
            spare = any(str(g.attr(i, "lock", "")).upper() in ("LC", "CSC")
                        for i in g.first_run(v, down=False) + g.first_run(v, down=True))
            for i in g.first_run(v, down=False) + g.first_run(v, down=True):
                if g.kind(i) in BLOCK | THROTTLE:
                    lock = str(g.attr(i, "lock", "") or "").upper()
                    if not lock:
                        self.add("PR-03", "error", [i, v], f"isolation valve at {g.label(v)} is not locked or "
                                 "car-sealed (LO/CSO on the duty valve, LC/CSC on a spare)")
                    elif lock in ("LC", "CSC") and not spare:
                        self.add("PR-03", "error", [i, v], f"isolation valve at {g.label(v)} is locked closed")
        # vessels without a relief device on this sheet
        for e, x in g.n.items():
            if x["type"] != "Equipment" or g.kind(e) not in VESSELS or g.kind(e) in TANKS:
                continue
            items, _ = g.walk(e, down=True, max_items=40)
            if not any(g.kind(i) in RELIEF for i, _ in items):
                self.add("VS-05", "warning", [e], f"{g.label(e)}: no pressure relief device drawn "
                         "(add one, or reference the sheet that has it)")

    def vessels(self):
        g = self.g
        for e, x in g.n.items():
            if x["type"] != "Equipment" or g.kind(e) not in VESSELS:
                continue
            levels = [i for i in g.measures[e] if g.attr(i, "variable") == "level"]
            letters = [str(g.attr(i, "isa_letters", "")) for i in levels]
            if levels or g.kind(e) in ("pressure_vessel", "separator", "vessel", "drum", "tank"):
                if not any(l.startswith("LG") for l in letters):
                    self.add("VS-07", "warning", [e], f"{g.label(e)}: no level gauge (LG)")
                if not any(l.startswith("LT") or l.startswith("LIT") for l in letters):
                    self.add("VS-07", "warning", [e], f"{g.label(e)}: no level transmitter")
            trips = [i for i in levels if str(g.attr(i, "isa_letters", "")).startswith(("LS", "LZ"))]
            if levels and not trips and g.kind(e) not in TANKS:
                self.add("VS-07", "warning", [e], f"{g.label(e)}: no independent level switch (LSHH/LSLL) "
                         "separate from the level transmitter; needed where level trips protect the process")
            # drain / vent
            items, ends = g.walk(e, down=True, max_items=40)
            kinds = {g.kind(i) for i, _ in items}
            names = " ".join(g.label(b) for b in ends)
            if "drain" not in kinds and not DRAIN_SINKS.search(names):
                self.add("IS-04", "warning", [e], f"{g.label(e)}: no drain connection drawn")
            if "vent" not in kinds and not VENT_SINKS.search(names):
                self.add("IS-04", "warning", [e], f"{g.label(e)}: no vent connection drawn")

    def utilities(self):
        g = self.g
        for b, x in g.n.items():
            if x["type"] != "Boundary" or not UTILITY_SOURCES.search(g.label(b)):
                continue
            if g.attr(b, "direction") not in (None, "source"):
                continue
            run = []
            for s in g.succ[b]:
                run += g.first_run(b)
            ks = {g.kind(i) for i in run}
            if not ks & CHECK:
                self.add("UT-01", "error", [b], f"utility connection from {g.label(b)} has no check valve "
                         "(backflow into the utility network)")
            if not ks & (BLOCK | THROTTLE):
                self.add("UT-01", "error", [b], f"utility connection from {g.label(b)} has no block valve")

    def instruments(self):
        g = self.g
        for i, x in g.n.items():
            if x["type"] != "Instrument":
                continue
            role = g.attr(i, "role")
            if role == "controller":
                if not g.sig_in[i] and not g.measured_by.get(i):
                    self.add("IN-03", "error", [i], f"{g.label(i)}: controller with no measurement signal in")
                if not g.sig_out[i]:
                    self.add("IN-03", "error", [i], f"{g.label(i)}: controller with no output to a final element")
            if role == "transmitter" and not g.sig_out[i]:
                self.add("IN-03", "warning", [i], f"{g.label(i)}: transmitter whose signal goes nowhere")
            if g.attr(i, "location") == "field" and role in ("transmitter", "switch", "gauge", "indicator") \
                    and i not in g.measured_by and not g.sig_in[i]:
                self.add("IN-02", "warning", [i], f"{g.label(i)}: field instrument not connected to the process")
        # loop numbers that do not match along a measurement signal
        for t, x in g.n.items():
            if x["type"] != "Instrument":
                continue
            num2 = re.findall(r"\d+", g.label(t))
            odd = [i for i in g.sig_in[t] if g.typ(i) == "Instrument"
                   and g.attr(i, "variable") == g.attr(t, "variable")
                   and re.findall(r"\d+", g.label(i)) and num2
                   and re.findall(r"\d+", g.label(i))[-1] != num2[-1]]
            if odd:
                self.add("IN-01", "warning", [t] + odd, f"{' and '.join(g.label(i) for i in odd)} signal to "
                         f"{g.label(t)}: loop numbers differ for the same variable")

    def tags(self):
        g = self.g
        by_tag = defaultdict(list)
        for i, x in g.n.items():
            if x["type"] in ("Equipment", "Instrument", "Component") and x.get("tag"):
                by_tag[re.sub(r"#\d+$", "", x["tag"])].append(i)
        for iss in g.raw.get("issues", []):
            if iss["code"] == "duplicate_tag":
                node = iss.get("node", "")
                base = re.sub(r"#\d+$", "", node)
                self.add("ID-02", "error", [base, node], f"tag {base} is used for two different items")
            elif iss["code"] == "unnumbered_lines":
                self.add("LN-01", "info", [], iss["message"].split(". Re-check")[0]
                         + " (vent/drain stubs and valve bypasses may go without one)")
            elif iss["code"] in ("equipment_not_connected", "component_not_connected"):
                self.add("DR-04", "warning", [iss.get("node")], iss["message"])
            elif iss["code"] == "unmatched_off_page":
                self.add("DR-09", "info", [iss.get("node")], iss["message"])

    def run(self):
        for f in (self.pumps, self.control_valves, self.relief, self.vessels, self.utilities,
                  self.instruments, self.tags):
            f()
        # one finding per rule and item set
        seen, out = set(), []
        for f in self.findings:
            k = (f["rule"], f["message"])
            if k not in seen:
                seen.add(k); out.append(f)
        out.sort(key=lambda f: (SEV_ORDER[f["severity"]], f["rule"]))
        for n, f in enumerate(out, 1):
            f["n"] = n
            pg, b = None, None
            for it in f["items"]:
                pg, b = self.g.bbox(it)
                if b:
                    break
            f["page"], f["bbox"] = pg, b
            f["boxes"] = [bx for bx in (self.g.bbox(it) for it in f["items"]) if bx[1]]
        self.findings = out
        return out


# ---------------------------------------------------------------- outputs
def report(findings, g, path):
    plant = g.raw.get("plant", {})
    cnt = defaultdict(int)
    for f in findings:
        cnt[f["severity"]] += 1
    L = [f"# P&ID check: {plant.get('name', '')}", "",
         f"**{cnt['error']} errors, {cnt['warning']} warnings, {cnt['info']} info.**", "",
         "Machine check of the connectivity rules in references/pid-rules.md, on a graph read "
         "from the drawing. Each finding needs an engineer's look: an item the reader missed "
         "shows up as a false finding, and judgement rules are not checked.", "",
         "| # | Severity | Rule | Item | Finding | Page |", "|---|---|---|---|---|---|"]
    for f in findings:
        L.append(f"| {f['n']} | {f['severity']} | {f['rule']} | {f['item']} | {f['message']} | "
                 f"{f['page'] or ''} |")
    open(path, "w", encoding="utf-8").write("\n".join(L) + "\n")


def cloud_path(c, x0, y0, x1, y1, r):
    """Revision cloud around a rectangle (PDF coordinates, y up)."""
    p = c.beginPath()
    def edge(ax, ay, bx, by, start):
        n = max(1, int(round(((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5 / (2 * r))))
        for k in range(n):
            sx, sy = ax + (bx - ax) * k / n, ay + (by - ay) * k / n
            ex, ey = ax + (bx - ax) * (k + 1) / n, ay + (by - ay) * (k + 1) / n
            cx, cy = (sx + ex) / 2, (sy + ey) / 2
            rr = ((ex - sx) ** 2 + (ey - sy) ** 2) ** 0.5 / 2
            p.arcTo(cx - rr, cy - rr, cx + rr, cy + rr, start, -180)
    p.moveTo(x0, y1)
    edge(x0, y1, x1, y1, 180)      # top, left to right
    edge(x1, y1, x1, y0, 90)       # right, top to bottom
    edge(x1, y0, x0, y0, 0)        # bottom, right to left
    edge(x0, y0, x0, y1, 270)      # left, bottom to top
    c.drawPath(p, stroke=1, fill=0)


def markup(findings, pdf_in, pdf_out, title):
    from pypdf import PdfReader, PdfWriter
    from reportlab.pdfgen import canvas
    from reportlab.lib.colors import Color
    import io
    red, orange = Color(0.86, 0.1, 0.1), Color(0.93, 0.47, 0.0)
    rd = PdfReader(pdf_in)
    wr = PdfWriter()
    by_page = defaultdict(list)
    for f in findings:
        if f["bbox"] and f["page"] and f["severity"] != "info":
            by_page[f["page"]].append(f)
    pages = sorted(by_page) or sorted({f["page"] for f in findings if f["page"]})
    for pg in pages:
        page = rd.pages[pg - 1]
        W, H = float(page.mediabox.width), float(page.mediabox.height)
        rot = (page.get("/Rotate") or 0) % 360
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(W, H))
        if rot:
            # draw in the upright frame, then turn back to the page's own frame
            c.translate(*{90: (W, 0), 180: (W, H), 270: (0, H)}[rot])
            c.rotate(rot)
            W, H = (H, W) if rot in (90, 270) else (W, H)
        r = max(W, H) * 0.0028
        placed, flags = [], []
        for f in by_page[pg]:
            col = red if f["severity"] == "error" else orange
            c.setStrokeColor(col); c.setLineWidth(max(W, H) * 0.0012)
            pad = max(W, H) * 0.006
            first = None
            for bpg, b in f.get("boxes") or [(pg, f["bbox"])]:
                if bpg != pg:
                    continue
                x0, x1 = b[0] * W - pad, b[2] * W + pad
                y0, y1 = H - b[3] * H - pad, H - b[1] * H + pad
                cloud_path(c, x0, y0, x1, y1, r)
                first = first or (x0, y0, x1, y1)
            x0, y0, x1, y1 = first
            # numbered flag, nudged so flags on the same spot do not overlap
            fx, fy = x0 - r * 2.2, y1 + r * 1.2
            while any(abs(fx - a) < r * 6 and abs(fy - bq) < r * 6 for a, bq in placed):
                fx += r * 6.5
            placed.append((fx, fy))
            flags.append((fx, fy, col, f["n"]))
        for fx, fy, col, n in flags:          # flags on top of every cloud
            s = r * 2.4
            c.setFillColor(col); c.setStrokeColor(Color(1, 1, 1)); c.setLineWidth(r * 0.35)
            c.circle(fx, fy, s, stroke=1, fill=1)
            c.setFillColor(Color(1, 1, 1))
            c.setFont("Helvetica-Bold", s * 1.1)
            c.drawCentredString(fx, fy - s * 0.38, str(n))
        # stamp
        ne = sum(1 for f in findings if f["severity"] == "error")
        nw = sum(1 for f in findings if f["severity"] == "warning")
        fs = max(W, H) * 0.0075
        txt = (f"AUTOMATIC P&ID CHECK: {ne} errors, {nw} warnings. "
               "Numbers refer to the findings list at the end.")
        tw = c.stringWidth(txt, "Helvetica-Bold", fs)
        tx, ty = W * 0.05, H * 0.06
        c.setFillColor(Color(1, 1, 1)); c.setStrokeColor(red); c.setLineWidth(fs * 0.12)
        c.rect(tx - fs * 0.5, ty - fs * 0.5, tw + fs, fs * 1.6, stroke=1, fill=1)
        c.setFillColor(red); c.setFont("Helvetica-Bold", fs)
        c.drawString(tx, ty, txt)
        c.save()
        from pypdf import PdfReader as R2
        over = R2(io.BytesIO(buf.getvalue())).pages[0]
        page.merge_page(over)
        wr.add_page(page)
    # findings list
    _findings_pages(wr, findings, title)
    with open(pdf_out, "wb") as fh:
        wr.write(fh)
    return pages


def _findings_pages(wr, findings, title):
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.colors import Color
    from pypdf import PdfReader
    import io, textwrap
    W, H = landscape(A4)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    col = {"error": Color(0.86, 0.1, 0.1), "warning": Color(0.93, 0.47, 0.0), "info": Color(0.2, 0.4, 0.8)}

    def head(y):
        c.setFont("Helvetica-Bold", 15); c.setFillColor(Color(0, 0, 0))
        c.drawString(40, y, f"P&ID check: {title}")
        c.setFont("Helvetica", 8.5); c.setFillColor(Color(0.35, 0.35, 0.35))
        c.drawString(40, y - 15, "Machine check of connectivity rules on a graph read from the drawing. "
                     "Every finding needs an engineer's review before action.")
        y -= 38
        c.setFont("Helvetica-Bold", 9); c.setFillColor(Color(0, 0, 0))
        for x, t in ((40, "#"), (64, "Severity"), (118, "Rule"), (160, "Item"), (280, "Finding"), (W - 70, "Page")):
            c.drawString(x, y, t)
        c.line(40, y - 4, W - 40, y - 4)
        return y - 18

    y = head(H - 45)
    for f in findings:
        lines = textwrap.wrap(f["message"], 105) or [""]
        if y - 12 * len(lines) < 40:
            c.showPage(); y = head(H - 45)
        c.setFont("Helvetica-Bold", 9); c.setFillColor(col[f["severity"]])
        c.drawString(40, y, str(f["n"])); c.drawString(64, y, f["severity"])
        c.setFillColor(Color(0, 0, 0)); c.setFont("Helvetica", 9)
        c.drawString(118, y, f["rule"]); c.drawString(160, y, str(f["item"])[:22])
        for k, ln in enumerate(lines):
            c.drawString(280, y - 12 * k, ln)
        c.drawString(W - 70, y, str(f["page"] or ""))
        y -= 12 * len(lines) + 5
    c.save()
    for p in PdfReader(io.BytesIO(buf.getvalue())).pages:
        wr.add_page(p)


def preview(pdf_out, pages, out_prefix):
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return []
    doc = pdfium.PdfDocument(pdf_out)
    files = []
    for k in range(len(pages)):
        f = f"{out_prefix}_markup_p{pages[k]}.png"
        pg = doc[k]
        pg.render(scale=2400 / max(pg.get_size())).to_pil().save(f)
        files.append(f)
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("graph", help="graph.json, or the work folder that holds it")
    ap.add_argument("--pdf", help="original drawing PDF, to mark up")
    ap.add_argument("--out", default="pid", help="output path prefix")
    a = ap.parse_args()
    gp = a.graph
    if os.path.isdir(gp):
        gp = os.path.join(gp, "graph.json") if os.path.exists(os.path.join(gp, "graph.json")) \
            else os.path.join(gp, "kg", "graph.json")
    g = Graph(json.load(open(gp, encoding="utf-8")))
    findings = Checker(g).run()
    report(findings, g, a.out + "_check.md")
    json.dump(findings, open(a.out + "_check.json", "w"), indent=1)
    cnt = defaultdict(int)
    for f in findings:
        cnt[f["severity"]] += 1
    print(f"{cnt['error']} errors, {cnt['warning']} warnings, {cnt['info']} info -> {a.out}_check.md")
    if a.pdf:
        title = g.raw.get("plant", {}).get("name", "")
        pages = markup(findings, a.pdf, a.out + "_markup.pdf", title)
        for f in preview(a.out + "_markup.pdf", pages, a.out):
            print("preview", f)


if __name__ == "__main__":
    main()
