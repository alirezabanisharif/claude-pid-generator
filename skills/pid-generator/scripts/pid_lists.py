"""Project lists from the P&ID: line list, instrument index, equipment list,
nozzle schedule, valve list and relief valve list, as one Excel workbook.

They are read from the drawn sheet itself (<name>_model.json), so they always
match the P&ID: no list typed by hand, nothing to keep in sync.

    from pid_lists import write_lists
    write_lists(["sheet-1_model.json", "sheet-2_model.json"], "unit-10_lists.xlsx")

CLI:  python3 pid_lists.py sheet-1_model.json [sheet-2_model.json ...] [-o lists.xlsx]

PIDSheet.save() writes <name>_lists.xlsx next to the sheet. Give several
models (a P&ID set) to get one set of lists for the unit: a line or an
instrument drawn on two sheets gives one row, with both drawing numbers.

The workbook is written with the standard library only (zip + XML), like the
Visio export, and opens in Excel, LibreOffice and Google Sheets.
"""
import json
import os
import re
import sys
import zipfile
from collections import defaultdict
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pid_sheet import COMMODITY_SERVICE, SERVICE_COLORS, LineTagFormat, DEFAULT_TAG_FORMAT

EQUIPMENT_TYPES = {
    "vessel_v": "Vertical vessel", "vessel_h": "Horizontal vessel", "column": "Column",
    "tank": "Tank", "hx": "Heat exchanger", "pump_c": "Centrifugal pump",
    "pump_pd": "Positive displacement pump",
}
INSTRUMENT_KINDS = {
    "discrete": "Discrete", "dcs": "DCS", "sis": "SIS", "plc": "PLC", "computer": "Computer",
}
LOCATIONS = {
    "field": "Field", "central": "Control room", "local": "Local panel",
    "behind": "Control room (behind panel)",
}
VALVE_POSITIONS = {
    "CSO": "Car-sealed open", "CSC": "Car-sealed closed", "LO": "Locked open",
    "LC": "Locked closed", "NO": "Normally open", "NC": "Normally closed",
}
CALLOUT_COLUMNS = (("DES PRESS", "Design pressure"), ("DES TEMP", "Design temperature"),
                   ("SIZE", "Size"))
_CONTROL = ("cv", "onoff", "regulator")


def _size_key(tag):
    m = re.match(r'(\d+)(?:\s(\d)/(\d))?"|(\d)/(\d)"', tag or "")
    if not m:
        return 0.0
    if m.group(4):
        return int(m.group(4)) / int(m.group(5))
    return int(m.group(1)) + (int(m.group(2)) / int(m.group(3)) if m.group(2) else 0)


class _Sheet:
    """One drawn P&ID, read from its model."""

    def __init__(self, model):
        self.m = model
        self.dwg = model["drawing"].get("number") or "?"
        self.nodes = {n["id"]: n for n in model["nodes"]}
        fmt = model.get("tag_format")
        self.fmt = (LineTagFormat(fmt["order"], fmt["sep"], fmt.get("optional", ()))
                    if fmt else DEFAULT_TAG_FORMAT)
        self.tags_at = defaultdict(set)              # node -> line tags through it
        for p in model["pieces"]:
            for nid in p["nodes"]:
                self.tags_at[nid].update(p["tags"])
        self.pipe = [e for e in model["edges"] if not e["signal"] and "instrument" not in
                     (self.nodes[e["a"]]["kind"], self.nodes[e["b"]]["kind"])]
        self.leads = [e for e in model["edges"] if not e["signal"] and e not in self.pipe]
        self.adj = defaultdict(set)
        for e in self.pipe + self.leads:
            self.adj[e["a"]].add(e["b"])
            self.adj[e["b"]].add(e["a"])
        self.tap_of = {n["inst"]: nid for nid, n in self.nodes.items()
                       if n["kind"] in ("tap", "fe") and n.get("inst")}

    # ---- naming a point of the sheet
    def name(self, nid):
        n = self.nodes[nid]
        k = n["kind"]
        if k == "nozzle":
            return f'{n["owner"]} {n.get("label") or n.get("nkind", "")}'.strip()
        if k == "offpage":
            return f'{n["text"]} ({n["dwg"]})' if n.get("dwg") else n["text"]
        if k in ("psv", "cv", "onoff", "regulator", "strainer", "trap") and n.get("tag"):
            return n["tag"]
        if k == "end":
            return n.get("to") or n.get("role") or "open end"
        if k == "valve":
            return f'{n.get("vtype", "")} valve'.strip()
        return k

    def on(self, nid):
        """What a point sits on: its line tags, else the nearest tagged line
        through the piping (drains, vents, bypasses, pump stubs), else the
        equipment it belongs to."""
        tags = sorted(self.tags_at.get(nid, ()))
        if tags:
            return ", ".join(tags)
        n = self.nodes[nid]
        if n.get("owner"):
            return n["owner"]
        seen, todo = {nid}, [nid]
        for _ in range(12):
            nxt = []
            for a in todo:
                for b in self.adj[a]:
                    if b in seen:
                        continue
                    seen.add(b)
                    if self.tags_at.get(b):
                        return ", ".join(sorted(self.tags_at[b]))
                    if self.nodes[b].get("owner"):
                        return self.nodes[b]["owner"]
                    nxt.append(b)
            todo = nxt
        return ""

    # ---- the lists
    def lines(self):
        out = {}
        for p in self.m["pieces"]:
            for tag in p["tags"]:
                out.setdefault(tag, set()).update(p["nodes"])
        rows = {}
        for tag, ns in out.items():
            es = [e for e in self.pipe if e["a"] in ns and e["b"] in ns]
            ins, outs = defaultdict(int), defaultdict(int)
            for e in es:
                outs[e["a"]] += 1
                ins[e["b"]] += 1
            used = set(ins) | set(outs)

            def end_name(nid):
                n = self.nodes[nid]
                k = n["kind"]
                if k == "end" and (n.get("role") in ("drain", "vent") or not n.get("to")):
                    return None                         # drain / vent branch, not a line end
                if k in ("nozzle", "offpage", "psv", "end") + _CONTROL:
                    return self.name(nid)
                other = sorted(self.tags_at[nid] - {tag})
                if other:
                    return (f"branch of {other[0]}" if k in ("tee", "branch") else
                            f"{other[0]} ({'spec break' if k == 'specbreak' else k})")
                seen, todo = set(ns), [nid]              # look past the end: PSV outlet,
                for _ in range(6):                       # pump nozzle behind a reducer ...
                    nxt = []
                    for a in todo:
                        for m in self.adj[a] - seen:
                            seen.add(m)
                            mk = self.nodes[m]["kind"]
                            if mk in ("nozzle", "offpage", "psv") + _CONTROL:
                                return f"{self.name(m)} outlet" if mk == "psv" else self.name(m)
                            if self.tags_at.get(m, set()) - {tag}:
                                return sorted(self.tags_at[m] - {tag})[0]
                            if mk != "instrument":
                                nxt.append(m)
                    todo = nxt
                return None if k in ("valve", "point") else k

            def ends(first):
                pts = [nid for nid in used if (ins[nid] == 0 if first else outs[nid] == 0)]
                names = [end_name(nid) for nid in sorted(pts, key=lambda i: self.nodes[i]["pos"])]
                return sorted({x for x in names if x})
            valves = sorted(self.name(nid) for nid in used if self.nodes[nid]["kind"] in
                            ("valve", "check") + _CONTROL)
            rows[tag] = {"from": ends(True), "to": ends(False), "valves": len(valves),
                         "offpage": [self.name(nid) for nid in used
                                     if self.nodes[nid]["kind"] == "offpage"]}
        return rows

    def instruments(self):
        conn = {}
        for e in self.leads:                          # impulse line to a pipe or nozzle
            for a, b in ((e["a"], e["b"]), (e["b"], e["a"])):
                if self.nodes[a]["kind"] == "instrument":
                    conn[a] = self.on(b)
        for inst, nid in self.tap_of.items():         # instrument on an inline tap
            conn[inst] = self.on(nid)
        sig = defaultdict(set)
        for s in self.m["signals"]:
            for a, b in ((s["a"], s["b"]), (s["b"], s["a"])):
                t = self.nodes[b].get("tag") or (self.nodes[b].get("owner") and
                                                 f'{self.nodes[b]["owner"]} motor')
                if t:
                    sig[a].add(t)
        rows = []
        for nid, n in self.nodes.items():
            if n["kind"] == "instrument" or n["kind"] in _CONTROL:
                ctl = n["kind"] in _CONTROL
                rows.append({
                    "tag": n.get("tag") or f'{n.get("func")}-{n.get("loop")}',
                    "func": n.get("func", ""), "loop": n.get("loop", ""),
                    "type": ({"cv": "Control valve", "onoff": "On/off valve",
                              "regulator": "Self-acting regulator"}[n["kind"]] if ctl else
                             "Interlock" if n.get("func") == "I" else
                             INSTRUMENT_KINDS.get(n.get("ikind"), n.get("ikind") or "")),
                    "location": "Field" if ctl else LOCATIONS.get(n.get("loc"), n.get("loc") or ""),
                    "on": self.on(nid) if ctl else conn.get(nid, ""),
                    "fail": n.get("fail") or "",
                    "signals": sorted(sig.get(nid, ())),
                })
        return rows

    def equipment(self):
        rows = []
        for tag, e in self.m["equipment"].items():
            c = dict(e.get("callout") or {})
            name = c.pop("NAME", "")
            row = {"tag": tag, "type": EQUIPMENT_TYPES.get(e["kind"], e["kind"]), "name": name}
            for key, col in CALLOUT_COLUMNS:
                row[col] = c.pop(key, "")
            row["other"] = "; ".join(f"{k.title()}: {v}" for k, v in c.items())
            rows.append(row)
        return rows

    def nozzles(self):
        rows = []
        for nid, n in self.nodes.items():
            if n["kind"] == "nozzle":
                rows.append({"eq": n["owner"], "nozzle": n.get("label") or "",
                             "size": n.get("size") or "", "service": n.get("nkind", ""),
                             "side": n.get("side", ""), "line": self.on(nid)
                             if self.tags_at.get(nid) else ""})
        return rows

    def valves(self):
        rows = []
        for nid, n in self.nodes.items():
            if n["kind"] in ("valve", "check"):
                line = self.on(nid)
                inline = bool(self.tags_at.get(nid)) and not n.get("role")
                size = n.get("size") or (line.split('"')[0] + '"' if inline and '"' in line else "")
                rows.append({"tag": n.get("tag") or "", "line": line,
                             "type": "check" if n["kind"] == "check" else n.get("vtype", ""),
                             "size": size, "pos": VALVE_POSITIONS.get(n.get("vpos"), ""),
                             "role": n.get("role") or ""})
        return rows

    def reliefs(self):
        return [{"tag": n.get("tag") or "", "set": n.get("set") or "", "size": n.get("size") or "",
                 "case": n.get("case") or "", "on": self.on(nid)}
                for nid, n in self.nodes.items() if n["kind"] == "psv"]


def _join(a, b):
    return sorted(set(a) | set(b))


def build_lists(models):
    """Models (dicts or paths to <name>_model.json) -> {list name: (columns, rows)}."""
    sheets = [_Sheet(json.load(open(m, encoding="utf-8")) if isinstance(m, str) else m)
              for m in models]
    multi = len(sheets) > 1

    lines = {}
    for s in sheets:
        for tag, r in s.lines().items():
            L = lines.setdefault(tag, {"dwgs": [], "from": [], "to": [], "valves": 0,
                                       "parsed": s.fmt.parse(tag)})
            L["dwgs"] = _join(L["dwgs"], [s.dwg])
            L["from"] = _join(L["from"], r["from"])
            L["to"] = _join(L["to"], r["to"])
            L["valves"] += r["valves"]
    line_rows = []
    for tag in sorted(lines, key=lambda t: (lines[t]["parsed"] or {}).get("seq", t)):
        L, p = lines[tag], lines[tag]["parsed"] or {}
        fr, to = L["from"], L["to"]
        if len(L["dwgs"]) > 1:                        # continued on another sheet
            fr = [x for x in fr if not x.endswith(")")] or fr
            to = [x for x in to if not x.endswith(")")] or to
        com = p.get("commodity") or ""
        service = SERVICE_COLORS.get(COMMODITY_SERVICE.get(com), ("", ""))[1] or (
            "Process" if com.startswith("P") else "")
        line_rows.append([tag, p.get("size") or "", com, service, p.get("seq") or "",
                          p.get("spec") or "", p.get("insul") or "", " / ".join(fr), " / ".join(to),
                          L["valves"], ", ".join(L["dwgs"])])

    inst = {}
    for s in sheets:
        for r in s.instruments():
            I = inst.setdefault(r["tag"], dict(r, dwgs=[]))
            I["dwgs"] = _join(I["dwgs"], [s.dwg])
            I["signals"] = _join(I["signals"], r["signals"])
            I["on"] = I["on"] or r["on"]
    inst_rows = [[t, I["func"], I["loop"], I["type"], I["location"], I["on"], I["fail"],
                  ", ".join(I["signals"]), ", ".join(I["dwgs"])]
                 for t, I in sorted(inst.items(), key=lambda kv: (kv[1]["loop"], kv[0]))]

    eq_rows, noz_rows, valve_rows, relief_rows = [], [], [], []
    seen = set()
    for s in sheets:
        for r in s.equipment():
            if r["tag"] in seen:
                continue
            seen.add(r["tag"])
            eq_rows.append([r["tag"], r["type"], r["name"]] +
                           [r[c] for _, c in CALLOUT_COLUMNS] + [r["other"], s.dwg])
        noz_rows += [[r["eq"], r["nozzle"], r["size"], r["service"], r["side"], r["line"], s.dwg]
                     for r in s.nozzles()]
        valve_rows += [[r["tag"], r["type"], r["size"], r["pos"], r["line"], r["role"], s.dwg]
                       for r in s.valves()]
        relief_rows += [[r["tag"], r["set"], r["size"], r["case"], r["on"], s.dwg]
                        for r in s.reliefs()]
    noz_rows.sort(key=lambda r: (r[0], r[1]))
    valve_rows.sort(key=lambda r: (r[4], r[1]))

    dw = "P&IDs" if multi else "P&ID"
    return {
        "Line list": (["Line tag", "Size", "Fluid code", "Service", "Line no.", "Pipe class",
                       "Insulation", "From", "To", "Valves on line", dw], line_rows),
        "Instrument index": (["Tag", "Function", "Loop", "Type", "Location", "Connected to",
                              "Fail position", "Signals to / from", dw], inst_rows),
        "Equipment list": (["Tag", "Type", "Name"] + [c for _, c in CALLOUT_COLUMNS] +
                           ["Other data", "P&ID"], eq_rows),
        "Nozzle schedule": (["Equipment", "Nozzle", "Size", "Service", "Side", "Line", "P&ID"],
                            noz_rows),
        "Valve list": (["Tag", "Type", "Size", "Position", "Line", "Role", "P&ID"], valve_rows),
        "Relief valves": (["Tag", "Set pressure", "Size", "Relieving case", "Protects", "P&ID"],
                          relief_rows),
    }


# ---------------------------------------------------------------- .xlsx writer
def _col(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell(ref, v, style=0):
    st = f' s="{style}"' if style else ""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f'<c r="{ref}"{st}><v>{v}</v></c>'
    v = "" if v is None else str(v)
    return (f'<c r="{ref}" t="inlineStr"{st}><is><t xml:space="preserve">{escape(v)}</t></is></c>')


def _sheet_xml(title, columns, rows):
    widths = [max([len(str(c))] + [len(str(r[i])) for r in rows]) for i, c in enumerate(columns)]
    cols = "".join(f'<col min="{i+1}" max="{i+1}" width="{min(max(w + 2, 8), 60)}" customWidth="1"/>'
                   for i, w in enumerate(widths))
    out = [f'<row r="1">{_cell("A1", title, 2)}</row>',
           '<row r="3">' + "".join(_cell(f"{_col(i)}3", c, 1) for i, c in enumerate(columns)) + "</row>"]
    for j, r in enumerate(rows):
        n = j + 4
        out.append(f'<row r="{n}">' + "".join(_cell(f"{_col(i)}{n}", v) for i, v in enumerate(r)) +
                   "</row>")
    last = f"{_col(len(columns) - 1)}{max(3, len(rows) + 3)}"
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="3" topLeftCell="A4" '
            'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
            f'<cols>{cols}</cols><sheetData>{"".join(out)}</sheetData>'
            f'<autoFilter ref="A3:{last}"/></worksheet>')


_STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
           '<fonts count="3"><font><sz val="10"/><name val="Arial"/></font>'
           '<font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Arial"/></font>'
           '<font><b/><sz val="12"/><name val="Arial"/></font></fonts>'
           '<fills count="3"><fill><patternFill patternType="none"/></fill>'
           '<fill><patternFill patternType="gray125"/></fill>'
           '<fill><patternFill patternType="solid"><fgColor rgb="FF1F3A5F"/></patternFill></fill></fills>'
           '<borders count="1"><border/></borders>'
           '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
           '<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
           '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
           '<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
           '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
           '</styleSheet>')


def write_xlsx(path, tables, title=""):
    names = list(tables)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i+1}.xml" ContentType='
                             f'"application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                             for i in range(len(names))) + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                   'relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{escape(n)}" sheetId="{i+1}" r:id="rId{i+1}"/>'
                             for i, n in enumerate(names)) + "</sheets><definedNames>"
                   + "".join(f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">'
                             f"'{escape(n)}'!$A$3:${_col(len(tables[n][0]) - 1)}$"
                             f"{max(3, len(tables[n][1]) + 3)}</definedName>"
                             for i, n in enumerate(names)) + "</definedNames></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i+1}" Type="http://schemas.openxmlformats.org/'
                             f'officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i+1}.xml"/>'
                             for i in range(len(names)))
                   + f'<Relationship Id="rId{len(names)+1}" Type="http://schemas.openxmlformats.org/'
                     'officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml", _STYLES)
        for i, n in enumerate(names):
            cols, rows = tables[n]
            z.writestr(f"xl/worksheets/sheet{i+1}.xml",
                       _sheet_xml(f"{n.upper()}  {title}".strip(), cols, rows))
    return path


def write_lists(models, path):
    """Write the project lists of one P&ID or a P&ID set to an .xlsx workbook."""
    models = list(models) if isinstance(models, (list, tuple)) else [models]
    tables = build_lists(models)
    first = models[0] if isinstance(models[0], dict) else json.load(open(models[0], encoding="utf-8"))
    dwg = first["drawing"]
    title = (f'- {dwg.get("number", "")} rev {dwg.get("rev", "")}' if len(models) == 1
             else f"- {len(models)} P&IDs")
    write_xlsx(path, tables, title)
    counts = ", ".join(f"{len(r)} {n.lower()}" for n, (_, r) in tables.items() if r)
    print(f"Lists: {os.path.basename(path)} ({counts})")
    return path


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Line list, instrument index, equipment list, "
                                             "nozzle schedule and valve lists from P&ID models")
    ap.add_argument("models", nargs="+", help="<name>_model.json files written by PIDSheet.save()")
    ap.add_argument("-o", "--out", help="output .xlsx (default: next to the first model)")
    a = ap.parse_args()
    out = a.out or re.sub(r"_model\.json$", "", a.models[0]) + "_lists.xlsx"
    write_lists(a.models, out)
