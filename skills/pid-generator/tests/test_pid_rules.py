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
