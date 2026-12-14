"""Project lists read from the P&ID (pid_lists.py).

Run:  python3 tests/test_lists.py

On every example sheet, and on the two-sheet ethanol set, it checks that
- every line tag on the sheet has one row in the line list, with a From and a To,
- every instrument, control valve and interlock is in the instrument index,
- every equipment item is in the equipment list,
- a line drawn on two sheets gives one row with both drawing numbers,
- the workbook is a valid .xlsx (zip of well-formed XML, one sheet per list).
"""
import glob
import json
import os
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

from pid_lists import build_lists, write_lists     # noqa: E402

EX = os.path.join(HERE, "..", "examples")


def load(name):
    with open(os.path.join(EX, name), encoding="utf-8") as f:
        return json.load(f)


def test_every_item_is_listed():
    for path in sorted(glob.glob(os.path.join(EX, "*_model.json"))):
        m = load(os.path.basename(path))
        t = build_lists([m])
        line_tags = {e["tag"] for e in m["edges"] if e["tag"]}
        rows = {r[0]: r for r in t["Line list"][1]}
        assert line_tags == set(rows), f"{path}: line list {set(rows) ^ line_tags}"
        for tag, r in rows.items():
            assert r[7] and r[8], f"{path}: {tag} has no From or To"
        inst = {n["tag"] for n in m["nodes"]
                if n["kind"] in ("instrument", "cv", "onoff", "regulator")}
        assert inst == {r[0] for r in t["Instrument index"][1]}, f"{path}: instrument index"
        assert set(m["equipment"]) == {r[0] for r in t["Equipment list"][1]}, f"{path}: equipment"
        n_valves = sum(1 for n in m["nodes"] if n["kind"] in ("valve", "check"))
        assert len(t["Valve list"][1]) == n_valves, f"{path}: valve list"


def test_pid_set_merges_lines_across_sheets():
    t = build_lists([load("ethanol-column-pid-1_model.json"), load("ethanol-column-pid-2_model.json")])
    rows = [r for r in t["Line list"][1] if r[0] == '12"-P-10101-A1-H']
    assert len(rows) == 1, "a line on two sheets must give one row"
    r = rows[0]
    assert r[7] == "C-101 N1" and r[8] == "E-101 N1", (r[7], r[8])
    assert r[10] == "10-DD-01-PR-PID-0001, 10-DD-01-PR-PID-0002", r[10]


def test_line_ends_and_connections():
    t = build_lists([load("ethanol-column-pid-1_model.json")])
    lines = {r[0]: r for r in t["Line list"][1]}
    assert lines['6"-FL-10105-A1'][7] == "PSV-0107 outlet"
    assert lines['4"-LPS-10120-A1-H'][3] == "Steam"
    inst = {r[0]: r for r in t["Instrument index"][1]}
    assert inst["FV-0101"][5] == '4"-P-10100-A1-N' and inst["FV-0101"][6] == "FC"
    assert "P-102A motor" in inst["I-0106"][7]
    psv = t["Relief valves"][1][0]
    assert psv[:2] == ["PSV-0107", "3.5 barg"] and psv[4] == '4"-PRV-10104-A1'


def test_workbook_is_valid_xlsx():
    with tempfile.TemporaryDirectory() as tmp:
        out = write_lists([os.path.join(EX, "flare-ko-drum-pid_model.json")],
                          os.path.join(tmp, "lists.xlsx"))
        with zipfile.ZipFile(out) as z:
            for name in z.namelist():
                if name.endswith((".xml", ".rels")):
                    ET.fromstring(z.read(name))          # raises if not well-formed
            sheets = [n for n in z.namelist() if n.startswith("xl/worksheets/")]
            assert len(sheets) == 6, sheets


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"ok   {name}")
