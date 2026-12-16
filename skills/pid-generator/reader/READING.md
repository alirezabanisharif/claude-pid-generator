# Reading an existing P&ID

`pid_read.py` renders the drawing and builds the graph; you do the looking. The
result is one reading file per sheet, `sheets/page_NN.json`, from which
`pid_read.py build` makes `graph.json` for `scripts/pid_check.py`.

The check can only judge what the reading contains. A valve that is drawn but
left out of the reading becomes a false finding; a valve that is added but not
drawn hides a real one. Write down what is drawn, nothing more, nothing less.

## Steps

1. **Prepare.** `python3 reader/pid_read.py prepare drawing.pdf --work W [--pages 3-5] --name "Unit 20"`.
   Give `--pages` when the PDF also holds reports, legends or other drawings:
   read only the P&ID sheets. If a sheet is turned, add `--rotation 90` (clockwise).
   Each page gets `W/pages/page_NN/overview.png` (tile names in red),
   `tiles/r1c1.png ...` (3 x 4 overlapping tiles at full resolution) and
   `hints.json` (tag-like text from the PDF text layer, or OCR when it is installed).
2. **Overview.** Open `overview.png`. Note the title block (drawing number, title,
   revision, status), the main equipment, where lines enter and leave the sheet,
   and any legend note that changes meaning ("greyed = existing", "TYP OF 2").
3. **Every tile, in order.** For each tile with ink, list every tagged item and
   every untagged valve or fitting on the lines, and follow each line to the tile
   edge and on into the next tile. Tiles overlap: record an item once.
4. **Zoom when in doubt:** `python3 reader/pid_read.py crop W --page N --box x0 y0 x1 y1`
   (fractions of the page, origin top left). Small tags, valve symbols, flow
   arrows and position marks (LO, CSO, NC) are worth a crop.
5. **Write the reading file** `W/sheets/page_NN.json` (format below) and save it
   before starting the next sheet.
6. **Build:** `python3 reader/pid_read.py build W`. Fix every error in
   `W/reading_report.md`, look again at every warning, and look up each
   `possible_missed_tag` on the drawing. Build again until clean.
7. **Check:** `python3 scripts/pid_check.py W/graph.json --pdf drawing.pdf --out W/check`.
8. **Score (optional):** when the true content of the drawing is known (a
   drawing made by a tool that keeps the plant model), write it in the same
   format as an answer key and run `python3 reader/pid_read.py score W key.json`.
   `W/score.md` lists the items, connections and signals found, missed and
   added, and how often each confidence level was right.

## Reading file (format pid-reading/1.0)

The reading file is a small, open format that other tools can write and read
too. `pid-reading.schema.json` next to this file describes it; the version is
in every file, and a 1.x reader accepts any 1.x file.

```json
{
  "format": "pid-reading/1.0",
  "source": {"tool": "claude-pid-generator reader", "version": "1.8.0",
             "model": "claude-opus-5-5", "date": "2026-12-16"},
  "page": 1,
  "sheet": {"number": "40-DD-02-PR-PID-0001", "title": "Separator and transfer pump",
            "revision": "A", "status": "issued for review"},
  "items": [
    {"id": "40-V-0201", "type": "equipment", "tag": "40-V-0201", "kind": "pressure_vessel",
     "name": "SEPARATOR", "box": [0.31, 0.27, 0.38, 0.53], "data": {"design_pressure": "10 barg"}},
    {"id": "V1", "type": "valve", "kind": "gate_valve", "position": "LO", "confidence": "likely",
     "box": [0.17, 0.33, 0.18, 0.34]},
    {"id": "LV-0201", "type": "valve", "tag": "LV-0201", "kind": "control_valve", "fail": "FC",
     "box": [0.50, 0.60, 0.52, 0.62]},
    {"id": "PSV-0201", "type": "valve", "tag": "PSV-0201", "kind": "relief_valve",
     "data": {"set": "10 barg"}, "box": [0.32, 0.19, 0.34, 0.21]},
    {"id": "LT-0201", "type": "instrument", "tag": "LT-0201", "location": "field",
     "on": "40-V-0201", "box": [0.42, 0.36, 0.44, 0.38]},
    {"id": "PI-0203", "type": "instrument", "tag": "PI-0203", "location": "field",
     "on": {"line": "L1", "after": "V1"}, "box": [0.22, 0.29, 0.24, 0.31]},
    {"id": "C1", "type": "connector", "direction": "in", "text": "FROM FEED",
     "drawing": "40-DD-01-PR-PID-0003", "zone": "C8", "line": "4\"-P-40201-A1-N", "box": [0.02, 0.32, 0.09, 0.34]},
    {"id": "NIT", "type": "boundary", "text": "NIT", "direction": "source", "box": [0.66, 0.27, 0.68, 0.29]}
  ],
  "lines": [
    {"id": "L1", "number": "4\"-P-40201-A1-N", "from": "C1", "to": "40-V-0201", "via": ["V1"]},
    {"id": "L2", "number": "3\"-P-40204-A1-N", "from": "40-P-0201", "to": "C4", "via": ["V5", "LV-0201"]},
    {"id": "L3", "from": {"line": "L2", "after": "V5"}, "to": "40-V-0201", "via": ["V9"], "confidence": "unsure"}
  ],
  "signals": [
    {"from": "LT-0201", "to": "LIC-0201", "kind": "electric", "purpose": "measure"},
    {"from": "LIC-0201", "to": "LV-0201", "kind": "electric", "purpose": "control"}
  ],
  "unreadable": [{"box": [0.70, 0.80, 0.75, 0.84], "note": "tag under the note, not legible"}],
  "tiles_read": ["r1c1", "r1c2"]
}
```

**Header.** `format` is `pid-reading/1.0`. `source` says who made the reading:
the tool and its version, the model, the date; a person who corrects the file
can add `"checked_by"`.

**Confidence.** Any item, line or signal may carry `confidence`: `sure` (read
clearly), `likely` (read, but small or partly hidden), `unsure` (a guess worth
confirming). Words, not numbers: that is what a reader can state honestly.
Leave it out when everything on the sheet is equally clear. Unsure items are
listed in `reading_report.md` so an engineer looks at them first.

**Items.** `id` is unique on the sheet: the tag when there is one, otherwise
`V1`, `V2`, ... `tag` is written exactly as printed; an instrument tag joins
the two lines of the bubble (`LIC` over `0201` is `LIC-0201`). The same tag on
two sheets is one item; the same tag twice on one sheet is reported. `box` is
`[x0, y0, x1, y1]` in fractions of the upright page, from the overview or the
tile boxes in `manifest.json`; approximate is fine, it places the cloud.

| type | fields |
|---|---|
| `equipment` | `kind`: vessel, pressure_vessel, drum, column, tank, separator, reactor, scrubber, heat_exchanger, air_cooler, heater, furnace, boiler, centrifugal_pump, positive_displacement_pump, metering_pump, compressor, blower, fan, filter, cyclone, package, agitator, other; `name`; `data` (design P/T, size) |
| `valve`, `fitting` | `kind`: gate_valve, globe_valve, ball_valve, butterfly_valve, plug_valve, needle_valve, diaphragm_valve, knife_gate_valve, three_way_valve, check_valve, control_valve, on_off_valve, motor_operated_valve, solenoid_valve, relief_valve, rupture_disc, regulator, reducer, strainer, spec_break, blind, spectacle_blind, orifice, flow_element, drain, vent, steam_trap, sample_point, flame_arrester, hose, other; `position` as printed: LO, LC, CSO, CSC, NO, NC, NNF (leave it out when nothing is printed); `fail`: FC, FO, FL for actuated valves; `data` (set pressure, size) |
| `instrument` | `location` from the bubble: field (plain circle), dcs (circle in a square), plc (diamond in a square), sis, local (panel, double line), behind (dashed line); `on`: where it senses, an item id or `{"line": "L1", "after": "V1"}`; `alarms` as printed (H/L, HH) |
| any item | `exception`: a reason written on the drawing or in its notes for breaking a rule on purpose ("air damper, no isolation"); or `exceptions`: `{"VL-05": "reason"}` for named rules only. Copy what the drawing says; never invent one. |
| `connector` | off-page flag: `direction` in/out, `text`, `drawing` (other drawing number), `zone` (grid square on the other drawing, e.g. C8, when printed), `line` |
| `boundary` | a line end that is not another drawing: utility codes (NIT, IA, LPS), ATM, FLG, HCD, a named unit without a drawing number; `direction` source/sink |

**Lines** run from one end to the other in flow order: `from`, `to` and the
items in between in `via`. An end is an item id or a point on another line,
`{"line": "L2", "after": "V5"}` (leave out `after` for the start of that
line). Split a line at every piece of equipment: one line into a pump, a new
line out of it. Branches, bypasses, drains and vents are their own lines. A
control valve, flow element or orifice on the line goes in `via`, not in `on`.

A valved stub that just ends (a drain or vent left open or capped) ends in a
boundary named DRAIN or VENT by where it sits: bottom of an item is a drain,
top is a vent.

**Signals** go from the sensing end to the acting end: transmitter to
controller to valve. `kind`: electric (dashed), pneumatic (double slashes),
software (small circles), capillary, hydraulic, mechanical. `purpose`:
measure, control, trip (interlock or shutdown), alarm, status.

## Before saving

- Every tile with ink is in `tiles_read`; every tag on the sheet is in `items` once.
- Every valve on a line is in exactly one `via`; every line has both ends.
- Every field instrument has `on` or a signal from an inline element.
- Every line that leaves the sheet ends in a connector or a boundary.
- Nothing invented. What cannot be read goes in `unreadable`.
