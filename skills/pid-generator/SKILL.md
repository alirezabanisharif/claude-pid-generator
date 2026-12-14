---
name: pid-generator
description: Draw a piping and instrumentation diagram (P&ID), conceptual (built on the PFD) or detailed (engineering, IFD/IFC), as editable SVG plus PDF, PNG and Visio with the Python script, developed by industry P&ID development rules (ISA-5.1, ISO 10628) and checked by an automatic rule review; or check an existing P&ID (PDF, vector or scanned) against the same rules and return a red-cloud markup. Covers sheet anatomy, line tags, valves and fittings, spec breaks, vents and drains, pump, control-valve and PSV typicals, ISA instrumentation, signals and interlocks. Use when the user asks for a P&ID, piping and instrumentation diagram, line tags, valve arrangement or instrumentation drawing, or asks to review, check or mark up a P&ID. For process flow diagrams (PFDs) use the pfd-generator skill instead. Not an approved issued-for-construction document: it does not size equipment or relief devices and does not perform hazard analysis.
---

# P&ID generator

Develop a P&ID the way it is developed in practice, then let the code check it.
The rulebook is `references/pid-rules.md` (rule IDs in brackets below): read it
before drawing. Start from `examples/build_flare_ko_drum_pid.py`.

## Non-negotiable output rules

- Deliver the SVG, PDF, PNG and Visio files, the build script, `<name>_review.md`, `<name>_model.json` and `<name>_lists.xlsx` (line list, instrument index, equipment list, nozzle schedule, valve and relief valve lists). `save()` writes them all. For a set of sheets, also run `python3 scripts/pid_lists.py <sheet>_model.json ... -o <unit>_lists.xlsx` to get one set of lists for the unit.
- Fix every review **error**. Fix each **warning** or state in a note why it does not apply.
- Look at the rendered PNG once before delivering: tidy signals, nothing sticking out, no text on lines.
- Generic only: no company house style unless the user supplies it.

## Workflow (`scripts/pid_sheet.py`)

0. **Ask the level first.** Before drawing anything, ask the user which P&ID they want (one question, with these two options):
   - **Conceptual P&ID**: built on the PFD, for review, FEED, a proposal or a small package. Equipment, main lines, main valves, check valves, control loops, interlocks and relief devices; no drains, vents, strainers, reducers, spec breaks or control-valve stations.
   - **Detailed P&ID**: the engineering document an EPC contractor issues (IFD / IFC). Everything, including every drain, vent, spec break, valve station and full line tag.

   If the request already says which (e.g. "from this PFD", "conceptual", "for the proposal" = conceptual; "IFD", "IFC", "for construction", "full detail" = detailed), skip the question and say which level you took. If nobody can answer (a scheduled run), take detailed and say so. Pass the answer as `detail="conceptual"` or `detail="detailed"`; with conceptual, use `status="IFR"`. Write the build script once: on a conceptual sheet the piping-detail items are dropped automatically and the review checks only the rules of that level (rulebook section 14).
1. **Sheet** (SH): `d = PIDSheet(title, dwg_no, rev, sheet, project=, client=, company=, unit=, status="IFD", detail=..., color=None)`. `color` colours the lines by service and fills the equipment as on a PFD, with a LINE COLOURS legend in the notes column; by default it is on for conceptual and off for detailed sheets. The service comes from the line tag's commodity code (LPS steam, LPC condensate, CWS/CWR cooling water, FL/PRV flare, HCD/OD/CD drains; otherwise process liquid); pass `service="gas"` on `run()`/`pipe()` for vapour lines. Title by content, never by equipment tag. Add `revision(...)` rows (the last equals `rev`), `ref_drawing("P&ID symbols and legend", no)`, `utility_pid(code, no)`, `general_note()`, and `note(text)`, which returns "NOTE n" to place with `note_at(x, y, ...)` next to the item. Unfirm items: `hold(box)`.
2. **Equipment** (DR-01..03, ID): 1-3 main items per sheet, on one level, flow left to right; split a bigger system over sheets joined by paired `offpage()` connectors. `vessel_h`, `vessel_v`, `column` (with numbered trays), `tank`, `hx_st` (nozzles also on the channel heads), `pump_c`, `pump_pd`. Give vessels their `levels` (HHLL..LLLL). Spares share the number: P-101A/B. `callout(tag, name, [(label, value)...])` puts static callouts along the top and rotating ones along the bottom; include design P at T, size, sparing (2 x 100%).
3. **Nozzles** (VS-03): `nozzle(eq, side, f, kind=, size=, label=)` for every inlet, outlet, vent, drain, manway, instrument and PSV connection; it returns the flange point to pipe from.
4. **Piping** (LN, VL, IS): `run(start, direction, items, tag=)` draws a straight run with inline items in flow order: `Valve(type, pos="NC|CSO|CSC|LO|LC", fp=)`, `Check()`, `ControlValve(tag, fail)`, `OnOffValve(tag, fail)`, `Regulator(tag, setpoint)`, `Reducer('4"x3"', ecc="FOT", enlarger=, tag=next line tag)`, `Strainer(tag, temporary=)`, `SpecBreak(a, b, tag=)`, `Blind()`, `RO()`, `SteamTrap()`, `FlowElement(loop)`, `Tap("PI", loop)`, `Drain(size, to=)`, `Vent()`, `Tee(name, tag=)`, `Turn(dir)`, `Gap(px)`, `Label("NNF")`. `pipe(a, b, tag=)` routes the connections between nozzles and runs. Each line tag is written once; a new tag after every reducer, spec break or branch. A run that ends on a `Tee` stops at the tee.
5. **Typicals**: `pump_suction()` / `pump_discharge()` item lists (block, strainer, reducer, PI / enlarger, PI, check, drain, block), `pump_vent_drain(pump, to="HCD")`, `cv_station(start, dir, ControlValve(...), line_size, cv_size, tag=)`, `psv(nozzle, tag, set, size, case, spec=(a, b))`, `offpage(p, dir, text, dwg, incoming=, utility=)`.
6. **Instruments** (IN): `instrument_on(nozzle, "LT", "0110")`, `balloon(x, y, func, loop, loc=, kind=, extra="H/L")`, `interlock(x, y, "I-0104")`, `sig(a, b, kind="electric|pneumatic|software")` from sensor to controller to final element (pump motor: `pump["motor"]`; control valve: `run.points["FV-0110"]`). Keep signals short and straight (DR-12): put each DCS/SIS function right above its transmitter, and where a function acts far away (a trip closing a valve, logic starting pumps) repeat its bubble with the same tag beside the final element instead of a long line round the sheet; the review treats bubbles with one tag as one device.
7. **Review and save**: `d.save(path)` writes the line tags last (so they never block a route), breaks signals where they cross pipes and vertical pipes where they cross horizontal ones (DR-05), prints the review (rule ID, severity, item) and writes all files.

In the response, list the [judge] rules you decided (isolation philosophy, minimum-flow protection, drain destinations) and say that the design check against PFD, H&MB and data sheets is the engineer's.

## Checking an existing P&ID (`scripts/pid_check.py`)

When the user gives a finished P&ID (theirs, a vendor's, an old revision) and asks to check, review or mark it up, do not draw anything:

1. **Read the drawing into a graph** with the reader in `reader/`: follow `reader/READING.md`. `python3 reader/pid_read.py prepare <drawing.pdf> --work <W> [--pages ...]` renders each P&ID sheet with an overview and tiles; you look at every tile and write one reading file per sheet (`<W>/sheets/page_NN.json`: equipment, valves, instruments, lines in flow order, signals, connectors); `python3 reader/pid_read.py build <W>` makes `<W>/graph.json` and a reading report. Record only what is drawn: a valve you invent hides a real fault, a valve you miss makes a false one.
2. **Run the check:** `python3 scripts/pid_check.py <W>/graph.json --pdf <drawing.pdf> --out <name>`. It writes `<name>_check.md`, `<name>_check.json`, `<name>_markup.pdf` (the original pages with a numbered red cloud at each error, orange at each warning, and a findings list at the end) and a PNG preview per page.
3. **Verify every finding on the drawing** (open the preview, zoom into the cloud). A finding caused by a misread (missed valve, wrong symbol) is fixed in the extraction file, then build and check again. Only real findings go to the user.
4. **Deliver** the markup PDF and the report, with a short summary of the main findings and the limits: connectivity rules only (pumps, control valves, relief valves, vessels, utility tie-ins, instrument loops, duplicate tags), no layout rules, and every finding needs an engineer's review.

The rules run here are the [auto] connectivity rules of the rulebook: PU-01, PU-02, PU-06, PU-08, IN-07, VL-02, VL-05, IN-03, PR-01, PR-03, VS-05, VS-07, IS-04, UT-01, IN-01, IN-02, ID-02, LN-01, DR-04, DR-09. `examples/check-demo/` is a worked example: a test sheet with six faults drawn on purpose, its graph, and the markup the check returns.

## Layout tips

- Leave room: about 60 px between nozzles on a vessel top, and straight stretches of 120 px or more where a line tag must go.
- Put utilities that tie into a vessel on a head nozzle if a top nozzle would cross the main inlet.
- If two pumps share a suction header and a discharge header, one crossing is unavoidable; keep it to one.

## Files

- `scripts/pid_sheet.py`: P&ID sheet, inline items, typicals, instruments, piping model, rule review
- `scripts/pid_engine.py`: drawing engine (routing, QA check, export); a frozen copy of the PFD skill's engine, so this skill does not depend on it
- `references/pid-rules.md`: rulebook (P&ID development practice, ISA-5.1, ISO 10628, piping handbooks)
- `tests/test_pid_rules.py`: one deliberate defect per test, both levels; run `python3 tests/test_pid_rules.py`
- `scripts/pid_lists.py`: project lists (line list, instrument index, equipment list, nozzle schedule, valve and relief valve lists) read from `<name>_model.json`, one sheet or a set, to .xlsx
- `tests/test_lists.py`: every line, instrument, equipment item and valve of the examples is listed; run `python3 tests/test_lists.py`
- `examples/build_flare_ko_drum_pid.py`: one script, both levels (`python3 build_flare_ko_drum_pid.py conceptual`)
- `examples/build_symbol_legend.py`: the P&ID symbols and legend sheet (every symbol with its call, abbreviations, line codes, instrument letters, line colours); open it to look up the call for a symbol
- `reader/pid_read.py` and `reader/READING.md`: renders an existing P&ID for reading, crops, and builds `graph.json` from the reading files
- `scripts/pid_check.py`: checks an existing P&ID from its knowledge graph and marks the findings on the original PDF
- `examples/build_check_demo_pid.py` and `examples/check-demo/`: test sheet with planted faults, its graph and the check result
- `examples/build_ethanol_column_pid.py`: a two-sheet set (column + reboiler + bottoms pumps; condenser + reflux drum + reflux pumps) with paired off-page connectors: the pattern for anything bigger than one sheet

## What this skill does not do

It draws P&IDs and checks them, or existing ones, against drafting and development rules. It does not approve a design: it does not check sizes against the heat and material balance or data sheets, does not size equipment or relief devices, and does not perform hazard analysis. Say so if the user's framing suggests they expect otherwise.
