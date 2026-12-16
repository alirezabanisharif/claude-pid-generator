"""Rule checks of pid_sheet.review(): each test draws a small sheet with one
known defect and asserts the rulebook ID is reported. Run: python3 -m pytest
(or python3 test_pid_rules.py)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
from pid_sheet import (PIDSheet, Valve, Check, ControlValve, Reducer, Strainer, Tap,  # noqa
                       Drain, Gap, LineTagFormat, pump_suction, pump_discharge)


def sheet():
    d = PIDSheet("Test sheet", "T-001", rev="A")
    d.revision("A", "2026-12-01", "Issued for review")
    d.ref_drawing("Legend", "L-001")
    return d


def rules(d):
    return {f.rule for f in d.review(verbose=False)}


def pump_sheet(suction=None, discharge=None, drains=True):
    d = sheet()
    v = d.vessel_h(200, 200, 300, 90, "D-1", levels={"HLL": .8, "LLL": .2})
    out = d.nozzle(v, "bottom", .5, kind="outlet", size='4"')
    p = d.pump_c(450, 600, "P-1")
    s = d.run(out, "down", suction if suction is not None else
              pump_suction("STR-1", pi_loop="001"), tag='4"-PL-001-A1-N', arrow=False)
    d.pipe(s.end, p["suction"])
    d.run(p["discharge"], "up", discharge if discharge is not None else
          pump_discharge(pi_loop="002"), tag='3"-PL-002-A1-N', arrow=False, tail=60)
    if drains:
        d.pump_vent_drain(p)
    return d


def test_good_pump_has_no_pump_errors():
    r = rules(pump_sheet())
    assert not {"PU-01", "PU-02", "PU-03"} & r


def test_missing_check_valve():
    assert "PU-02" in rules(pump_sheet(discharge=[Tap("PI", "002"), Valve("gate")]))


def test_missing_suction_block_valve():
    assert "PU-01" in rules(pump_sheet(suction=[Strainer("STR-1")]))


def test_missing_casing_drain():
    assert "PU-03" in rules(pump_sheet(drains=False))


def test_span_without_drain():
    r = rules(pump_sheet(discharge=[Tap("PI", "002"), Check(), Valve("gate")]))
    assert "IS-03" in r


def test_dry_run_protection_missing():
    assert "PU-08" in rules(pump_sheet())


def test_vessel_trim_missing():
    assert {"VS-03", "VS-05", "VS-07"} <= rules(pump_sheet())


def test_control_valve_rules():
    d = sheet()
    r = d.run((100, 300), "right", [Valve("gate"), ControlValve("FV-100", fail=None)],
              tag='2"-PL-010-A1-N')
    r_ = rules(d)
    assert {"VL-02", "VL-05", "IN-03"} <= r_


def test_cv_station_passes():
    d = sheet()
    d.cv_station((100, 300), "right", ControlValve("FV-100", "FC"), '4"', '3"',
                 tag='4"-PL-010-A1-N')
    r_ = rules(d)
    assert "VL-05" not in r_ and "VL-02" not in r_


def test_line_tag_rules():
    d = sheet()
    d.run((100, 300), "right", [Valve("gate"), Reducer('4"x3"'), Valve("gate")],
          tag="BAD TAG")
    r_ = rules(d)
    assert "LN-03" in r_ and "LN-01" in r_          # bad anatomy, untagged 3" piece


def test_reducer_size_mismatch():
    d = sheet()
    d.run((100, 300), "right", [Valve("gate"), Reducer('6"x2"', tag='3"-PL-011-A1-N'),
                                Valve("gate")], tag='4"-PL-010-A1-N')
    assert "LN-04" in rules(d)


def test_psv_valves_must_be_csofp():
    d = sheet()
    v = d.vessel_v(300, 300, 120, 300, "V-1")
    top = d.nozzle(v, "top", .5, kind="psv", size='2"')
    d.psv(top, "PSV-1", "", '1 D 2', "FIRE", inlet_valve=False,
          outlet_items=[Valve("gate")], outlet_valve=False)
    r_ = rules(d)
    assert "PR-01" in r_ and "PR-03" in r_ and "PR-04" in r_


def test_tag_format_parse():
    f = LineTagFormat()
    assert f.parse('6"-FLL-00911-A12NR-E')["spec"] == "A12NR"
    assert f.parse('3/4"-HCD-00100-A12NR')["insul"] is None
    assert f.parse("6-FLL") is None


def test_stray_note_and_revision():
    d = PIDSheet("Test", "T-2", rev="B")
    d.revision("A", "x", "first")
    d.note("orphan note")
    r_ = rules(d)
    assert {"SH-02", "SH-04", "SH-06"} <= r_


def concept_pump_sheet(discharge):
    d = PIDSheet("Concept", "T-9", rev="A", detail="conceptual")
    d.revision("A", "2026-12-01", "Issued for review")
    d.ref_drawing("Legend", "L-001")
    v = d.vessel_h(200, 200, 300, 90, "D-1", levels={"HLL": .8, "LLL": .2})
    out = d.nozzle(v, "bottom", .5, kind="outlet", size='4"')
    p = d.pump_c(450, 600, "P-1")
    s = d.run(out, "down", pump_suction("STR-1", reducer='4"x3"', pi_loop="001"),
              tag='4"-PL-001-A1-N', arrow=False)
    d.pipe(s.end, p["suction"])
    d.run(p["discharge"], "up", discharge, arrow=False, tail=60)
    d.pump_vent_drain(p)
    return d


def test_conceptual_skips_piping_detail():
    d = concept_pump_sheet(pump_discharge(pi_loop="002"))
    kinds = {n["kind"] for n in d.nodes.values()}
    assert not kinds & {"strainer", "reducer", "branch"}      # no strainer, reducer, drains
    r_ = rules(d)
    assert not {"PU-01", "PU-03", "IS-03", "LN-01", "VS-03"} & r_


def test_conceptual_still_needs_check_valve():
    assert "PU-02" in rules(concept_pump_sheet([Tap("PI", "002"), Valve("gate")]))


def test_conceptual_cv_has_no_station():
    d = PIDSheet("Concept", "T-10", rev="A", detail="conceptual")
    d.cv_station((100, 300), "right", ControlValve("FV-100", "FC"), '4"', '3"',
                 tag='4"-PL-010-A1-N')
    kinds = [n["kind"] for n in d.nodes.values()]
    assert "valve" not in kinds and "cv" in kinds
    assert "VL-05" not in rules(d)


# ------------------------------------------------------------ checking an existing P&ID
def _check_demo():
    import json
    import pid_check
    here = os.path.dirname(os.path.abspath(__file__))
    g = json.load(open(os.path.join(here, "..", "examples", "check-demo", "graph.json")))
    return pid_check.Checker(pid_check.Graph(g)).run()


def test_check_finds_the_planted_faults():
    f = _check_demo()
    found = {(x["rule"], x["severity"]) for x in f}
    for rule in ("PU-01", "PU-02", "PR-03", "UT-01", "ID-02"):
        assert (rule, "error") in found, rule
    assert ("VL-05", "warning") in found


def test_check_no_false_utility_block():
    # the nitrogen tie-in has a globe valve: no "no block valve" finding
    f = _check_demo()
    assert not any(x["rule"] == "UT-01" and "block" in x["message"] for x in f)


def test_check_findings_have_positions():
    f = _check_demo()
    assert all(x["bbox"] for x in f if x["severity"] == "error")



def test_reader_builds_the_demo_graph():
    # the reading file in the demo rebuilds to the same findings
    import json, shutil, tempfile
    sys.path.insert(0, os.path.join(HERE, "..", "reader"))
    import pid_read, pid_check
    w = tempfile.mkdtemp()
    os.makedirs(os.path.join(w, "sheets"))
    shutil.copy(os.path.join(HERE, "..", "examples", "check-demo", "reading_page_01.json"),
                os.path.join(w, "sheets", "page_01.json"))
    json.dump({"source": "check-demo-pid.pdf", "pages": []}, open(os.path.join(w, "manifest.json"), "w"))
    pid_read.Builder(w).build()
    g = json.load(open(os.path.join(w, "graph.json")))
    f = pid_check.Checker(pid_check.Graph(g)).run()
    rules = {(x["rule"], x["severity"]) for x in f}
    for r in ("PU-01", "PU-02", "PR-03", "UT-01", "ID-02"):
        assert (r, "error") in rules, r
    shutil.rmtree(w)


def _mini(nodes, flows, extra=()):
    """A small graph: nodes as (id, type, kind, attributes), flows as id chains."""
    import pid_check
    ns = [{"id": i, "type": t, "kind": k, "label": i, "tag": i, "attributes": dict(a)}
          for i, t, k, a in nodes]
    es = []
    for chain in flows:
        es += [{"source": a, "target": b, "type": "FLOWS_TO", "attributes": {}}
               for a, b in zip(chain, chain[1:])]
    es += [{"source": a, "target": b, "type": t, "attributes": {}} for a, b, t in extra]
    return pid_check.Checker(pid_check.Graph({"nodes": ns, "edges": es, "issues": []})).run()


def _seg(i):
    return (i, "PipeSegment", None, {})


def test_check_trip_valve_bypass_must_be_locked():
    n = [("B1", "Boundary", None, {"direction": "source"}), ("B2", "Boundary", None, {}),
         _seg("S1"), _seg("S2"), _seg("S3"), _seg("S4"),
         ("XV-1", "Component", "on_off_valve", {"fail_position": "FC"}),
         ("HV-1", "Component", "gate_valve", {}),
         ("LSLL-1", "Instrument", "switch", {"isa_letters": "LSLL", "variable": "level"})]
    f = _mini(n, [["B1", "S1", "XV-1", "S2", "B2"], ["S1", "HV-1", "S2"]],
              [("LSLL-1", "XV-1", "TRIPS"), ("LSLL-1", "XV-1", "SIGNAL_TO")])
    assert any(x["rule"] == "VL-10" for x in f)
    n[-2] = ("HV-1", "Component", "gate_valve", {"lock": "CSC"})
    f = _mini(n, [["B1", "S1", "XV-1", "S2", "B2"], ["S1", "HV-1", "S2"]],
              [("LSLL-1", "XV-1", "TRIPS"), ("LSLL-1", "XV-1", "SIGNAL_TO")])
    assert not any(x["rule"] == "VL-10" for x in f)


def test_check_trip_point_with_no_action():
    n = [("V-1", "Equipment", "drum", {}),
         ("LT-1", "Instrument", "transmitter", {"isa_letters": "LT", "variable": "level", "alarms": "L/LL"})]
    f = _mini(n, [], [("LT-1", "V-1", "MEASURES")])
    assert any(x["rule"] == "IN-09" for x in f)


def test_check_tank_overfill():
    n = [("TK-1", "Equipment", "tank", {}),
         ("LT-1", "Instrument", "transmitter", {"isa_letters": "LT", "variable": "level", "alarms": "L"})]
    assert any(x["rule"] == "VS-10" for x in _mini(n, [], [("LT-1", "TK-1", "MEASURES")]))
    n[1][3]["alarms"] = "H/L"
    assert not any(x["rule"] == "VS-10" for x in _mini(n, [], [("LT-1", "TK-1", "MEASURES")]))


def test_check_cooling_water_thermal_relief():
    n = [("CWS", "Boundary", None, {"direction": "source"}), ("CWR", "Boundary", None, {}),
         _seg("S1"), _seg("S2"), ("E-1", "Equipment", "heat_exchanger", {}),
         ("V1", "Component", "gate_valve", {}), ("V2", "Component", "gate_valve", {})]
    f = _mini(n, [["CWS", "S1", "V1", "E-1", "V2", "S2", "CWR"]])
    assert any(x["rule"] == "HX-04" for x in f)
    assert not any(x["rule"] == "UT-01" for x in f)     # a cooling medium is not a utility tie-in


def test_check_written_exception_sets_finding_aside():
    n = [("B1", "Boundary", None, {}), ("B2", "Boundary", None, {}), _seg("S1"), _seg("S2"),
         ("FV-1", "Component", "control_valve", {"fail_position": "FC",
                                                  "exceptions": {"VL-05": "air damper, no isolation"}}),
         ("FIC-1", "Instrument", "controller", {"isa_letters": "FIC", "variable": "flow"})]
    f = _mini(n, [["B1", "S1", "FV-1", "S2", "B2"]], [("FIC-1", "FV-1", "SIGNAL_TO")])
    vl = [x for x in f if x["rule"] == "VL-05"]
    assert vl and vl[0]["severity"] == "info" and "air damper" in vl[0]["message"]


def test_position_switch_is_not_a_controller():
    import pid_check
    assert pid_check.isa_role("ZSC") == "switch"
    assert pid_check.isa_role("LIC") == "controller"
    assert pid_check.isa_role("FY") == "relay"



def test_check_demo2_finds_the_new_faults():
    # second test sheet: seven faults for the v1.6 rules, drawn on purpose
    import json, pid_check
    g = json.load(open(os.path.join(HERE, "..", "examples", "check-demo2", "graph.json")))
    rules = {x["rule"] for x in pid_check.Checker(pid_check.Graph(g)).run()}
    for r in ("VS-10", "IN-09", "UT-06", "HX-04", "VL-10", "PU-10", "VS-09"):
        assert r in rules, r



def test_generator_review_uses_the_graph_rules():
    # the drawn demo 2 sheet: review() finds the same seven faults as the check
    import runpy, io, contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        g = runpy.run_path(os.path.join(HERE, "..", "examples", "build_check_demo2_pid.py"))
    rules = {f.rule for f in g["d"].review(verbose=False)}
    for r in ("VS-10", "IN-09", "UT-06", "HX-04", "VL-10", "PU-10", "VS-09"):
        assert r in rules, r



def _reading_work(tmp, sheet):
    import json
    os.makedirs(os.path.join(tmp, "sheets"), exist_ok=True)
    json.dump({"source": "demo.pdf", "pages": [1]}, open(os.path.join(tmp, "manifest.json"), "w"))
    json.dump(sheet, open(os.path.join(tmp, "sheets", "page_01.json"), "w"))


def test_reading_format_1_0_confidence_zone_source():
    import json, tempfile, pid_read
    demo = json.load(open(os.path.join(HERE, "..", "examples", "check-demo2", "reading_page_01.json")))
    demo["items"][0]["confidence"] = "unsure"
    demo["items"].append({"id": "CX", "type": "connector", "direction": "out", "text": "TO X",
                          "drawing": "D-2", "zone": "C8", "box": [0.9, 0.9, 0.95, 0.92]})
    with tempfile.TemporaryDirectory() as t:
        _reading_work(t, demo)
        pid_read.Builder(t).build()
        g = json.load(open(os.path.join(t, "graph.json")))
        n = {x["id"]: x for x in g["nodes"]}
        assert n[demo["items"][0]["id"]]["attributes"]["confidence"] == "unsure"
        assert any(x["attributes"].get("other_zone") == "C8" for x in g["nodes"])
        assert g["sheets"][0]["source"]["tool"].startswith("claude-pid-generator")
        assert any(i["code"] == "unsure_reading" for i in g["issues"])
        demo["items"][1]["confidence"] = "maybe"
        _reading_work(t, demo)
        pid_read.Builder(t).build()
        g = json.load(open(os.path.join(t, "graph.json")))
        assert any(i["code"] == "bad_confidence" for i in g["issues"])


def test_reading_score_against_answer_key():
    import json, copy, tempfile, pid_read
    key = json.load(open(os.path.join(HERE, "..", "examples", "check-demo2", "reading_page_01.json")))
    r = copy.deepcopy(key)
    r["items"] = [i for i in r["items"] if i["id"] != "PI-0303"]
    r["items"].append({"id": "VX", "type": "valve", "kind": "ball_valve", "box": [0.5, 0.5, 0.51, 0.51]})
    r["signals"] = r["signals"][:2]
    with tempfile.TemporaryDirectory() as t:
        _reading_work(t, r)
        kp = os.path.join(t, "key.json")
        json.dump(key, open(kp, "w"))
        res = pid_read.score(t, kp)["totals"]
        assert res["items"]["missed"] == 1 and res["items"]["added"] == 1
        assert res["signals"]["missed"] == 1 and res["connections"]["missed"] == 0
        perfect = pid_read.score(t, os.path.join(t, "sheets", "page_01.json"))["totals"]
        assert perfect["items"]["recall"] == 1.0 and perfect["connections"]["precision"] == 1.0


if __name__ == "__main__":
    fails = 0
    for k, fn in list(globals().items()):
        if k.startswith("test_"):
            try:
                fn()
                print("ok  ", k)
            except AssertionError:
                fails += 1
                print("FAIL", k)
    sys.exit(fails)
