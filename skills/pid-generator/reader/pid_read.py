"""Read an existing P&ID (PDF) into a process graph that pid_check.py can review.

Reading a drawing is split in two:

* this script does the mechanical part: it renders each page at high
  resolution, cuts it into overlapping tiles with a labelled overview, pulls
  candidate tags from the PDF text layer (or OCR, when available), makes
  zoomed crops on request, and finally builds the graph;
* Claude does the visual part: it looks at the overview and every tile and
  writes one reading file per sheet (sheets/page_NN.json) following
  READING.md: equipment, valves and fittings, instruments, lines in flow
  order, signals, off-page connectors and utility/atmosphere ends.

    python3 pid_read.py prepare drawing.pdf --work W [--pages 3-5] [--rotation 90]
    python3 pid_read.py crop W --page 3 --box 0.40 0.20 0.55 0.35
    python3 pid_read.py build W            # -> W/graph.json, W/reading_report.md
    python3 pid_read.py score W key.json   # -> W/score.md: found / missed / added vs an answer key

Reading files follow the pid-reading/1.0 format (READING.md), which other
tools can write and read too.

The graph format is the one pid_check.py reads: typed nodes (Equipment,
Component, Instrument, PipeSegment, OffPageConnector, Boundary) with their
position on the sheet, and edges FLOWS_TO, MEASURES, SIGNAL_TO and TRIPS.
"""
import argparse
import json
import os
import re
import sys
from collections import defaultdict

TILE_ROWS, TILE_COLS, OVERLAP = 3, 4, 0.12
RENDER_LONG = 5600          # px on the long side of the full page render
OVERVIEW_LONG = 2000

EQUIPMENT_KINDS = {
    "vessel", "pressure_vessel", "drum", "column", "tank", "separator", "reactor", "scrubber",
    "heat_exchanger", "air_cooler", "heater", "furnace", "boiler", "centrifugal_pump",
    "positive_displacement_pump", "metering_pump", "pump", "compressor", "blower", "fan",
    "filter", "cyclone", "package", "agitator", "other"}
COMPONENT_KINDS = {
    "gate_valve", "globe_valve", "ball_valve", "butterfly_valve", "plug_valve", "needle_valve",
    "diaphragm_valve", "knife_gate_valve", "manual_valve", "three_way_valve", "check_valve",
    "control_valve", "on_off_valve", "motor_operated_valve", "solenoid_valve", "relief_valve",
    "rupture_disc", "regulator", "reducer", "strainer", "spec_break", "blind", "spectacle_blind",
    "orifice", "flow_element", "drain", "vent", "steam_trap", "sample_point", "flame_arrester",
    "hose", "other"}
LOCKS = {"LO", "LC", "CSO", "CSC"}
OPEN_POS = {"LO", "CSO", "NO"}
CLOSED_POS = {"LC", "CSC", "NC", "NNF"}
VARIABLE = {"A": "analysis", "B": "burner", "C": "conductivity", "D": "density", "E": "voltage",
            "F": "flow", "H": "hand", "I": "current", "J": "power", "K": "time", "L": "level",
            "M": "moisture", "P": "pressure", "Q": "quantity", "R": "radiation", "S": "speed",
            "T": "temperature", "U": "multivariable", "V": "vibration", "W": "weight",
            "X": "unclassified", "Y": "event", "Z": "position"}
TAG_RE = re.compile(r"^(?:\d{1,3}-)?[A-Z]{1,5}-?\d{2,6}[A-Z]?$")


# ------------------------------------------------------------------ prepare
def _pages(spec, n):
    if not spec:
        return list(range(1, n + 1))
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return [p for p in out if 1 <= p <= n]


def prepare(pdf, work, pages=None, rotation=0):
    import pypdfium2 as pdfium
    from PIL import Image, ImageDraw, ImageFont, ImageStat
    Image.MAX_IMAGE_PIXELS = None
    doc = pdfium.PdfDocument(pdf)
    os.makedirs(work, exist_ok=True)
    manifest = {"source": os.path.basename(pdf), "pdf": os.path.abspath(pdf), "rotation": rotation,
                "pages": []}
    for p in _pages(pages, len(doc)):
        page = doc[p - 1]
        w, h = page.get_size()
        tp = page.get_textpage()
        nchars = tp.count_chars()
        kind = "vector_text" if nchars > 20 else "no_text_layer"
        img = page.render(scale=RENDER_LONG / max(w, h), rotation=rotation).to_pil().convert("RGB")
        d = os.path.join(work, "pages", f"page_{p:02d}")
        os.makedirs(os.path.join(d, "tiles"), exist_ok=True)
        img.save(os.path.join(d, "page.png"))
        W, H = img.size
        tiles = []
        tw, th = W / TILE_COLS, H / TILE_ROWS
        for r in range(TILE_ROWS):
            for c in range(TILE_COLS):
                x0 = max(0, c * tw - OVERLAP * tw); x1 = min(W, (c + 1) * tw + OVERLAP * tw)
                y0 = max(0, r * th - OVERLAP * th); y1 = min(H, (r + 1) * th + OVERLAP * th)
                name = f"r{r + 1}c{c + 1}"
                crop = img.crop((int(x0), int(y0), int(x1), int(y1)))
                ink = 1 - ImageStat.Stat(crop.convert("L").resize((64, 64))).mean[0] / 255
                crop.save(os.path.join(d, "tiles", name + ".png"))
                tiles.append({"name": name, "box": [round(x0 / W, 4), round(y0 / H, 4),
                                                    round(x1 / W, 4), round(y1 / H, 4)],
                              "blank": ink < 0.004})
        ov = img.copy()
        ov.thumbnail((OVERVIEW_LONG, OVERVIEW_LONG))
        dr = ImageDraw.Draw(ov)
        ow, oh = ov.size
        try:
            fnt = ImageFont.truetype("DejaVuSans-Bold.ttf", 22)
        except OSError:
            fnt = ImageFont.load_default()
        for t in tiles:
            if t["blank"]:
                continue
            x0, y0 = t["box"][0] * ow, t["box"][1] * oh
            cx, cy = x0 + (t["box"][2] - t["box"][0]) * ow / 2, y0 + (t["box"][3] - t["box"][1]) * oh / 2
            dr.text((cx - 22, cy - 12), t["name"], fill=(220, 30, 30), font=fnt)
        for c in range(1, TILE_COLS):
            dr.line([(c * ow / TILE_COLS, 0), (c * ow / TILE_COLS, oh)], fill=(220, 30, 30), width=1)
        for r in range(1, TILE_ROWS):
            dr.line([(0, r * oh / TILE_ROWS), (ow, r * oh / TILE_ROWS)], fill=(220, 30, 30), width=1)
        ov.save(os.path.join(d, "overview.png"))
        hints = _hints_text(page, w, h, rotation) if kind == "vector_text" else _hints_ocr(img)
        json.dump(hints, open(os.path.join(d, "hints.json"), "w"), indent=1)
        manifest["pages"].append({"page": p, "kind": kind, "size_pt": [round(w, 1), round(h, 1)],
                                  "render_px": [W, H], "tiles": tiles, "hint_tags": len(hints)})
        print(f"page {p}: {kind}, {W}x{H}px, {sum(not t['blank'] for t in tiles)}/{len(tiles)} "
              f"tiles with ink, {len(hints)} tag hints -> {d}")
    json.dump(manifest, open(os.path.join(work, "manifest.json"), "w"), indent=1)
    os.makedirs(os.path.join(work, "sheets"), exist_ok=True)


def _hints_text(page, w, h, rotation):
    """Tag-like words from the PDF text layer, with normalised boxes (upright page)."""
    tp = page.get_textpage()
    text = tp.get_text_range()
    out, seen = [], set()
    for m in re.finditer(r"[A-Z0-9][A-Z0-9\-/\"]{2,}", text):
        word = m.group(0).strip("-")
        if not TAG_RE.match(word) or word in seen:
            continue
        seen.add(word)
        try:
            rects = [tp.get_charbox(i) for i in range(m.start(), m.end())]
            x0 = min(r[0] for r in rects); x1 = max(r[2] for r in rects)
            y0 = min(r[1] for r in rects); y1 = max(r[3] for r in rects)
            box = [x0 / w, 1 - y1 / h, x1 / w, 1 - y0 / h]
            if rotation:
                box = None          # positions are only kept for upright pages
        except Exception:
            box = None
        out.append({"text": word, "box": [round(v, 4) for v in box] if box else None})
    return out


def _hints_ocr(img):
    try:
        import pytesseract
    except ImportError:
        return []
    small = img.copy()
    small.thumbnail((4000, 4000))
    try:
        data = pytesseract.image_to_data(small, output_type=pytesseract.Output.DICT, config="--psm 11")
    except Exception:
        return []
    W, H = small.size
    out, seen = [], set()
    for i, word in enumerate(data["text"]):
        word = (word or "").strip().upper()
        if TAG_RE.match(word) and word not in seen:
            seen.add(word)
            x, y, w_, h_ = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
            out.append({"text": word, "box": [round(x / W, 4), round(y / H, 4),
                                              round((x + w_) / W, 4), round((y + h_) / H, 4)]})
    return out


def crop(work, page, box, scale_to=2000):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    d = os.path.join(work, "pages", f"page_{page:02d}")
    img = Image.open(os.path.join(d, "page.png"))
    W, H = img.size
    c = img.crop((int(box[0] * W), int(box[1] * H), int(box[2] * W), int(box[3] * H)))
    f = scale_to / max(c.size)
    if f > 1:
        c = c.resize((int(c.width * f), int(c.height * f)), Image.LANCZOS)
    os.makedirs(os.path.join(work, "crops"), exist_ok=True)
    name = os.path.join(work, "crops", f"page_{page:02d}_" + "_".join(f"{v:.2f}" for v in box) + ".png")
    c.save(name)
    print(name)


# ------------------------------------------------------------------ build
def isa(tag):
    """Letters and number of an instrument tag: 'LIC-0201' -> ('LIC', '0201')."""
    m = re.match(r"^(?:\d{1,3}-)?([A-Z]+)-?(\d+)([A-Z]?)", tag or "")
    return (m.group(1), m.group(2)) if m else ("", "")


def instrument_role(letters):
    if not letters:
        return "unknown"
    succ = letters[1:]
    if letters.startswith(("PSV", "PRV", "TSV", "PSE")):
        return "relief_device"
    # a switch first: the C of ZSC or the H of LSHH qualify the switch, they are not a controller
    if succ.startswith("S") or (succ[:1] in "DFQKR" and succ[1:2] == "S"):
        return "switch"
    if succ.endswith("V"):
        return "final_element"
    if succ.endswith("Y"):
        return "relay"
    if "C" in succ:
        return "controller"
    if "S" in succ:
        return "switch"
    if succ.endswith("T"):
        return "transmitter"
    if succ.endswith("E"):
        return "element"
    if "G" in succ:
        return "gauge"
    if "I" in succ or "L" in succ or "A" in succ:
        return "indicator"
    return "other"


FORMAT = "pid-reading/1.0"
CONFIDENCE = ("sure", "likely", "unsure")
READER_VERSION = "1.8.0"


class Builder:
    def __init__(self, work):
        self.work = work
        self.man = json.load(open(os.path.join(work, "manifest.json")))
        self.nodes, self.edges, self.issues = {}, [], []
        self.sheets = []

    # -------------------------------------------------------------- helpers
    def node(self, nid, typ, page, sheet, **kw):
        prov = {"page": page, "sheet": sheet}
        if kw.get("box"):
            prov["bbox"] = kw.pop("box")
        else:
            kw.pop("box", None)
        if nid in self.nodes:                       # same tag on another sheet: merge
            self.nodes[nid]["provenance"].append(prov)
            return nid
        n = {"id": nid, "type": typ, "label": kw.get("tag") or kw.get("name") or (kw.get("kind") or nid).replace("_", " "),
             "provenance": [prov]}
        attrs = kw.pop("attributes", {})
        n.update({k: v for k, v in kw.items() if v not in (None, "")})
        n["attributes"] = {k: v for k, v in attrs.items() if v not in (None, "")}
        self.nodes[nid] = n
        return nid

    def edge(self, s, t, typ, **attrs):
        self.edges.append({"source": s, "target": t, "type": typ, "attributes": attrs})

    def confidence(self, obj, what, page):
        c = obj.get("confidence")
        if c is None:
            return None
        if c not in CONFIDENCE:
            self.issue("error", "bad_confidence", f"{what}: confidence '{c}' is not one of "
                       f"{', '.join(CONFIDENCE)}", page=page)
            return None
        return c

    def issue(self, sev, code, msg, node=None, page=None, box=None):
        i = {"severity": sev, "code": code, "message": msg}
        if node: i["node"] = node
        if page: i["page"] = page
        if box: i["bbox"] = box
        self.issues.append(i)

    # -------------------------------------------------------------- one sheet
    def sheet(self, path):
        s = json.load(open(path, encoding="utf-8"))
        page = s["page"]
        sh = s.get("sheet", {})
        sname = sh.get("number") or f"page {page}"
        fmt = s.get("format")
        if fmt is None:
            self.issue("info", "no_format", f"{os.path.basename(path)}: no \"format\" field, read as "
                       f"{FORMAT}", page=page)
        elif not str(fmt).startswith("pid-reading/1."):
            self.issue("error", "unknown_format", f"{os.path.basename(path)}: format '{fmt}' is not "
                       f"{FORMAT}", page=page)
        entry = {"page": page, **sh}
        if s.get("source"):
            entry["source"] = s["source"]
        self.sheets.append(entry)
        P = f"P{page:02d}."
        ids = {}                                   # local id -> graph id
        seen_tags = {}
        for it in s.get("items", []):
            typ, lid = it.get("type"), it["id"]
            tag = it.get("tag")
            if tag:
                gid = tag
                if tag in seen_tags:                # the same tag twice on one sheet
                    k = 2
                    while f"{tag}#{k}" in self.nodes:
                        k += 1
                    gid = f"{tag}#{k}"
                    self.issue("warning", "duplicate_tag", f"tag {tag} is used for two items on "
                               f"sheet {sname}", node=gid, page=page, box=it.get("box"))
                seen_tags[tag] = lid
            else:
                gid = P + lid
            ids[lid] = gid
            box = it.get("box")
            if typ == "equipment":
                if it.get("kind") not in EQUIPMENT_KINDS:
                    self.issue("warning", "unknown_kind", f"{lid}: equipment kind '{it.get('kind')}'",
                               page=page)
                self.node(gid, "Equipment", page, sname, tag=tag, kind=it.get("kind"), name=it.get("name"),
                          box=box, attributes=dict(it.get("data", {}), status=it.get("status")))
            elif typ in ("valve", "fitting", "component"):
                if it.get("kind") not in COMPONENT_KINDS:
                    self.issue("warning", "unknown_kind", f"{lid}: component kind '{it.get('kind')}'",
                               page=page)
                pos = (it.get("position") or "").upper()
                attrs = dict(it.get("data", {}))
                if pos in LOCKS:
                    attrs["lock"] = pos
                if pos in OPEN_POS:
                    attrs["normal_position"] = "open"
                elif pos in CLOSED_POS:
                    attrs["normal_position"] = "closed"
                    if pos in ("NC", "NNF"):
                        attrs["position_note"] = pos
                attrs["fail_position"] = it.get("fail")
                if tag:
                    letters, num = isa(tag)
                    attrs.update(isa_letters=letters, variable=VARIABLE.get(letters[:1]), loop=num)
                self.node(gid, "Component", page, sname, tag=tag, kind=it.get("kind"), name=it.get("name"),
                          box=box, attributes=attrs)
            elif typ == "instrument":
                letters, num = isa(tag or it.get("function", ""))
                self.node(gid, "Instrument", page, sname, tag=tag, kind=instrument_role(letters), box=box,
                          attributes=dict(it.get("data", {}), isa_letters=letters,
                                          variable=VARIABLE.get(letters[:1]), role=instrument_role(letters),
                                          location=it.get("location", "field"), loop=num,
                                          alarms=it.get("alarms")))
            elif typ == "connector":
                self.node(gid, "OffPageConnector", page, sname, name=it.get("text"), box=box,
                          attributes={"direction": it.get("direction"), "other_drawing": it.get("drawing"),
                                      "other_zone": it.get("zone"), "line_number": it.get("line")})
            elif typ == "boundary":
                gid = "BOUNDARY:" + (it.get("text") or lid).upper()
                ids[lid] = gid
                self.node(gid, "Boundary", page, sname, name=it.get("text") or lid, box=box,
                          attributes={"direction": it.get("direction")})
            else:
                self.issue("error", "unknown_type", f"{lid}: item type '{typ}'", page=page)
            # a reason written on the drawing for breaking a rule on purpose
            gid = ids.get(lid)
            if gid in self.nodes:
                for k in ("exception", "exceptions"):
                    if it.get(k):
                        self.nodes[gid].setdefault("attributes", {})[k] = it[k]
                conf = self.confidence(it, f"item {lid}", page)
                if conf:
                    self.nodes[gid]["attributes"]["confidence"] = conf
                    if conf == "unsure":
                        self.issue("info", "unsure_reading", f"{tag or lid}: read as unsure, confirm on "
                                   "the drawing", node=gid, page=page, box=box)

        # lines -> chains of pipe segments
        segs = {}                                   # line id -> [segment ids]
        lines = {ln["id"]: ln for ln in s.get("lines", [])}
        for lid, ln in lines.items():
            via = ln.get("via", [])
            chain = []
            for k in range(len(via) + 1):
                sid = f"{P}{lid}.{k + 1}"
                self.node(sid, "PipeSegment", page, sname, tag=ln.get("number"),
                          attributes={"line": lid, "line_number": ln.get("number"),
                                      "service": ln.get("service"),
                                      "confidence": self.confidence(ln, f"line {lid}", page) if k == 0
                                      else ln.get("confidence")})
                chain.append(sid)
            segs[lid] = chain
            for k, v in enumerate(via):
                if v not in ids:
                    self.issue("error", "unknown_reference", f"line {lid}: '{v}' is not an item", page=page)
                    continue
                self.edge(chain[k], ids[v], "FLOWS_TO")
                self.edge(ids[v], chain[k + 1], "FLOWS_TO")
        unnumbered = [lid for lid, ln in lines.items() if not ln.get("number")]
        if unnumbered:
            self.issue("info", "unnumbered_lines", f"{len(unnumbered)} line(s) without a line number "
                       f"({', '.join(unnumbered)})", page=page)

        def seg_at(ref):
            ln = ref.get("line")
            if ln not in segs:
                self.issue("error", "unknown_reference", f"no line '{ln}'", page=page)
                return None
            after = ref.get("after")
            via = lines[ln].get("via", [])
            k = via.index(after) + 1 if after in via else 0
            if after and after not in via:
                self.issue("error", "unknown_reference", f"'{after}' is not on line {ln}", page=page)
            return segs[ln][k]

        for lid, ln in lines.items():
            chain = segs[lid]
            for end, first in (("from", True), ("to", False)):
                ref = ln.get(end)
                if isinstance(ref, dict):
                    tgt = seg_at(ref)
                elif ref in ids:
                    tgt = ids[ref]
                else:
                    self.issue("error", "unknown_reference", f"line {lid} {end}: '{ref}'", page=page)
                    tgt = None
                if tgt:
                    if first:
                        self.edge(tgt, chain[0], "FLOWS_TO")
                    else:
                        self.edge(chain[-1], tgt, "FLOWS_TO")

        # instruments: where they sense
        for it in s.get("items", []):
            if it.get("type") != "instrument" or not it.get("on"):
                continue
            on = it["on"]
            tgt = seg_at(on) if isinstance(on, dict) else ids.get(on)
            if tgt:
                self.edge(ids[it["id"]], tgt, "MEASURES")
            else:
                self.issue("error", "unknown_reference", f"{it['id']} on '{on}'", page=page)
        for sg in s.get("signals", []):
            a, b = ids.get(sg["from"]), ids.get(sg["to"])
            if not a or not b:
                self.issue("error", "unknown_reference", f"signal {sg['from']} -> {sg['to']}", page=page)
                continue
            self.edge(a, b, "SIGNAL_TO", kind=sg.get("kind"), purpose=sg.get("purpose"),
                      confidence=self.confidence(sg, f"signal {sg['from']} -> {sg['to']}", page))
            if sg.get("purpose") == "trip":
                self.edge(a, b, "TRIPS")
        for u in s.get("unreadable", []):
            self.issue("info", "unreadable", u.get("note", "unreadable area"), page=page, box=u.get("box"))

        # tags in the text layer / OCR that the reading does not have
        hp = os.path.join(self.work, "pages", f"page_{page:02d}", "hints.json")
        if os.path.exists(hp):
            have = {re.sub(r"[^A-Z0-9]", "", (it.get("tag") or "").upper()) for it in s.get("items", [])}
            miss = [h for h in json.load(open(hp))
                    if re.sub(r"[^A-Z0-9]", "", h["text"]) not in have]
            for h in miss:
                self.issue("info", "possible_missed_tag", f"text '{h['text']}' looks like a tag but is "
                           "not in the reading", page=page, box=h.get("box"))

    # -------------------------------------------------------------- whole set
    def build(self):
        files = sorted(f for f in os.listdir(os.path.join(self.work, "sheets")) if f.endswith(".json"))
        if not files:
            sys.exit("no reading files in sheets/: write sheets/page_NN.json first (READING.md)")
        for f in files:
            self.sheet(os.path.join(self.work, "sheets", f))
        succ, pred = defaultdict(list), defaultdict(list)
        for e in self.edges:
            if e["type"] == "FLOWS_TO":
                succ[e["source"]].append(e["target"]); pred[e["target"]].append(e["source"])
        for nid, n in self.nodes.items():
            if n["type"] in ("Equipment", "Component") and not succ[nid] and not pred[nid] \
                    and n.get("kind") not in ("agitator",):
                p = n["provenance"][0]
                self.issue("warning", f"{n['type'].lower()}_not_connected",
                           f"{n['label']} is not on any line", node=nid, page=p.get("page"), box=p.get("bbox"))
        # off-page connectors: pair them across the set
        drawings = {s.get("number") for s in self.sheets}
        for nid, n in self.nodes.items():
            if n["type"] != "OffPageConnector":
                continue
            other = n["attributes"].get("other_drawing")
            if other not in drawings:
                p = n["provenance"][0]
                self.issue("info", "unmatched_off_page", f"connector '{n.get('name')}' goes to "
                           f"{other or 'an unnamed drawing'}, which is not in this set",
                           node=nid, page=p.get("page"), box=p.get("bbox"))
        g = {"format": "pid-graph/1", "reading_format": FORMAT,
             "generator": f"pid_read.py {READER_VERSION} (claude-pid-generator)",
             "plant": {"name": self.man.get("name") or os.path.splitext(self.man["source"])[0],
                       "source_file": self.man["source"]},
             "sheets": self.sheets, "nodes": list(self.nodes.values()), "edges": self.edges,
             "issues": self.issues}
        json.dump(g, open(os.path.join(self.work, "graph.json"), "w", encoding="utf-8"), indent=1)
        self.report()
        cnt = defaultdict(int)
        for i in self.issues:
            cnt[i["severity"]] += 1
        types = defaultdict(int)
        for n in self.nodes.values():
            types[n["type"]] += 1
        print(f"graph.json: {len(self.nodes)} nodes ({', '.join(f'{k} {v}' for k, v in sorted(types.items()))}), "
              f"{len(self.edges)} edges; reading issues: {cnt['error']} errors, {cnt['warning']} warnings, "
              f"{cnt['info']} info -> reading_report.md")

    def report(self):
        L = ["# Reading report", "",
             "Problems in the reading files (errors must be fixed before the check), and things to "
             "look at again on the drawing.", "",
             "| Severity | Code | Page | Message |", "|---|---|---|---|"]
        order = {"error": 0, "warning": 1, "info": 2}
        for i in sorted(self.issues, key=lambda x: order[x["severity"]]):
            L.append(f"| {i['severity']} | {i['code']} | {i.get('page', '')} | {i['message']} |")
        open(os.path.join(self.work, "reading_report.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")


# ------------------------------------------------------------------ scoring
def _tagkey(t):
    return re.sub(r"[^A-Z0-9]", "", (t or "").upper())


def _center(b):
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) if b and len(b) == 4 else None


def _match_items(read, key, tol=0.025):
    """Pair reading items with answer-key items: by tag, then untagged items
    of the same type and kind whose box centres are within `tol` of the page."""
    pairs, used = {}, set()
    kt = {_tagkey(k.get("tag")): k["id"] for k in key if k.get("tag")}
    for it in read:
        t = _tagkey(it.get("tag"))
        if t and t in kt and kt[t] not in used:
            pairs[it["id"]] = kt[t]; used.add(kt[t])
    for it in read:
        if it["id"] in pairs or it.get("tag"):
            continue
        c = _center(it.get("box"))
        best, bd = None, tol
        for k in key:
            if k["id"] in used or k.get("tag") or k.get("type") != it.get("type"):
                continue
            if it.get("type") != "boundary" and k.get("kind") != it.get("kind"):
                continue
            if it.get("type") == "boundary" and _tagkey(k.get("text")) != _tagkey(it.get("text")):
                continue
            kc = _center(k.get("box"))
            if c and kc:
                d = max(abs(c[0] - kc[0]), abs(c[1] - kc[1]))
                if d <= bd:
                    best, bd = k["id"], d
        if best:
            pairs[it["id"]] = best; used.add(best)
    return pairs


def _connections(sheet):
    """Directed item-to-item steps along every line (junctions resolved to the
    item just before the branch point)."""
    lines = {ln["id"]: ln for ln in sheet.get("lines", [])}

    def end(ref, first):
        if isinstance(ref, dict):
            ln = lines.get(ref.get("line"))
            if not ln:
                return None
            if ref.get("after"):
                return ref["after"]
            return end(ln.get("from"), True)
        return ref
    out = set()
    for ln in lines.values():
        chain = [end(ln.get("from"), True)] + list(ln.get("via", [])) + [end(ln.get("to"), False)]
        chain = [c for c in chain if c]
        out |= {(a, b) for a, b in zip(chain, chain[1:]) if a != b}
    return out


def _load_sheets(path):
    if os.path.isdir(path):
        sub = os.path.join(path, "sheets") if os.path.isdir(os.path.join(path, "sheets")) else path
        files = sorted(os.path.join(sub, f) for f in os.listdir(sub) if f.endswith(".json"))
    else:
        files = [path]
    out = {}
    for f in files:
        d = json.load(open(f, encoding="utf-8"))
        for sh in (d if isinstance(d, list) else [d]):
            out[sh["page"]] = sh
    return out


def score(work, key_path):
    """Compare the reading in `work` with an answer key in the same format."""
    R, K = _load_sheets(work), _load_sheets(key_path)
    tot = defaultdict(lambda: [0, 0, 0])            # found, missed, added
    detail = []
    for page in sorted(set(R) | set(K)):
        r, k = R.get(page, {}), K.get(page, {})
        ri, ki = r.get("items", []), k.get("items", [])
        pairs = _match_items(ri, ki)
        back = {v: a for a, v in pairs.items()}
        lab = {i["id"]: i.get("tag") or f"{i.get('kind') or i.get('text') or i['type']} ({i['id']})"
               for i in ri + ki}
        missed = [x["id"] for x in ki if x["id"] not in back]
        added = [x["id"] for x in ri if x["id"] not in pairs]
        tot["items"][0] += len(pairs); tot["items"][1] += len(missed); tot["items"][2] += len(added)
        rc = {(pairs.get(a, "?" + a), pairs.get(b, "?" + b)) for a, b in _connections(r)}
        kc = _connections(k)
        tot["connections"][0] += len(rc & kc); tot["connections"][1] += len(kc - rc)
        tot["connections"][2] += len(rc - kc)
        rs = {(pairs.get(x["from"], "?"), pairs.get(x["to"], "?")) for x in r.get("signals", [])}
        ks = {(x["from"], x["to"]) for x in k.get("signals", [])}
        tot["signals"][0] += len(rs & ks); tot["signals"][1] += len(ks - rs); tot["signals"][2] += len(rs - ks)
        conf = defaultdict(lambda: [0, 0])
        for x in ri:
            c = x.get("confidence", "unrated")
            conf[c][0 if x["id"] in pairs else 1] += 1
        detail.append({"page": page,
                       "missed_items": [lab[m] for m in missed], "added_items": [lab[a] for a in added],
                       "missed_connections": sorted(f"{lab.get(a, a)} -> {lab.get(b, b)}" for a, b in kc - rc),
                       "added_connections": sorted(f"{lab.get(a.lstrip('?'), a)} -> {lab.get(b.lstrip('?'), b)}"
                                                   for a, b in rc - kc),
                       "missed_signals": sorted(f"{lab.get(a, a)} -> {lab.get(b, b)}" for a, b in ks - rs),
                       "confidence": {c: {"right": v[0], "wrong": v[1]} for c, v in conf.items()}})

    def pr(f, m, a):
        p = f / (f + a) if f + a else 1.0
        rcl = f / (f + m) if f + m else 1.0
        return round(p, 3), round(rcl, 3)
    res = {"format": "pid-reading-score/1.0", "key": key_path,
           "totals": {k: {"found": v[0], "missed": v[1], "added": v[2],
                          "precision": pr(*v)[0], "recall": pr(*v)[1]} for k, v in tot.items()},
           "pages": detail}
    json.dump(res, open(os.path.join(work, "score.json"), "w", encoding="utf-8"), indent=1)
    L = ["# Reading score", "", f"Answer key: `{key_path}`", "",
         "| | found | missed | added | precision | recall |", "|---|---|---|---|---|---|"]
    for k in ("items", "connections", "signals"):
        t = res["totals"].get(k, {"found": 0, "missed": 0, "added": 0, "precision": 1, "recall": 1})
        L.append(f"| {k} | {t['found']} | {t['missed']} | {t['added']} | {t['precision']:.0%} | {t['recall']:.0%} |")
    for d in detail:
        L += ["", f"## Page {d['page']}", ""]
        for name in ("missed_items", "added_items", "missed_connections", "added_connections", "missed_signals"):
            if d[name]:
                L.append(f"- **{name.replace('_', ' ')}** ({len(d[name])}): " + "; ".join(d[name]))
        if d["confidence"]:
            L.append("- **confidence vs result**: " + "; ".join(
                f"{c}: {v['right']} right, {v['wrong']} not in key" for c, v in d["confidence"].items()))
    open(os.path.join(work, "score.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    t = res["totals"]
    print("score: " + ", ".join(f"{k} {v['found']}/{v['found'] + v['missed']} found, {v['added']} added"
                                for k, v in t.items()) + " -> score.md")
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("prepare"); a.add_argument("pdf"); a.add_argument("--work", required=True)
    a.add_argument("--pages"); a.add_argument("--rotation", type=int, default=0)
    a.add_argument("--name", help="plant or unit name for the report")
    c = sub.add_parser("crop"); c.add_argument("work"); c.add_argument("--page", type=int, required=True)
    c.add_argument("--box", type=float, nargs=4, required=True)
    b = sub.add_parser("build"); b.add_argument("work")
    sc = sub.add_parser("score", help="compare the reading with an answer key in the same format")
    sc.add_argument("work"); sc.add_argument("key", help="answer-key reading file, or a folder of them")
    args = ap.parse_args()
    if args.cmd == "prepare":
        prepare(args.pdf, args.work, args.pages, args.rotation)
        if args.name:
            m = json.load(open(os.path.join(args.work, "manifest.json")))
            m["name"] = args.name
            json.dump(m, open(os.path.join(args.work, "manifest.json"), "w"), indent=1)
    elif args.cmd == "crop":
        crop(args.work, args.page, args.box)
    elif args.cmd == "score":
        score(args.work, args.key)
    else:
        Builder(args.work).build()


if __name__ == "__main__":
    main()
