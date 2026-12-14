# Claude P&ID Generator

**A Claude skill that draws P&IDs, conceptual or fully detailed, the way they are developed in practice, and checks them against the rules.**

![Flare knock-out drum P&ID, detailed level](skills/pid-generator/examples/flare-ko-drum-pid.png)

*HC flare knock-out drum with 2 x 100 % flare pumps: equipment callouts, line tags once per line, pump suction and discharge typicals, CSO/FP and car-sealed valves, closed drains, shut-down valve, low-low level interlock, notes, reference and utility tables, revision and title blocks. The sheet passes its own rule review with 0 findings. [SVG](skills/pid-generator/examples/flare-ko-drum-pid.svg) · [PDF](skills/pid-generator/examples/flare-ko-drum-pid.pdf) · [Visio](skills/pid-generator/examples/flare-ko-drum-pid.vsdx) · [Review report](skills/pid-generator/examples/flare-ko-drum-pid_review.md) · [Script](skills/pid-generator/examples/build_flare_ko_drum_pid.py)*

## Two levels: conceptual or detailed

Claude asks first which P&ID you need, and the same build script draws either:

- **Conceptual P&ID**, built on the PFD (review, FEED, proposals, small packages): equipment, main lines, main valves, check valves, control loops, interlocks and relief devices.
- **Detailed P&ID**, the engineering document (IFD / IFC): everything above plus every drain, vent, strainer, reducer, spec break, control-valve station and full line tag.

The review checks only the rules that belong to the chosen level. A conceptual sheet is drawn in colour like the companion PFD skill (lines by service, filled equipment, a line-colour legend); a detailed sheet stays black and white, as issued engineering drawings are. Either can be switched with `color=True / False`.

![Conceptual P&ID, ethanol column sheet 1, in colour](skills/pid-generator/examples/ethanol-column-pid-1-conceptual.png)

*Conceptual P&ID in colour: ethanol column, sheet 1 (`python3 build_ethanol_column_pid.py conceptual`). [PDF](skills/pid-generator/examples/ethanol-column-pid-1-conceptual.pdf) · [Visio](skills/pid-generator/examples/ethanol-column-pid-1-conceptual.vsdx) · [Sheet 2](skills/pid-generator/examples/ethanol-column-pid-2-conceptual.png) · [Flare drum, conceptual](skills/pid-generator/examples/flare-ko-drum-pid-conceptual.png)*

## A two-sheet set: ethanol-water column

The single-column example of the companion PFD skill, developed into a P&ID set the way an engineering contractor would split it: one or two main items per sheet, joined by paired off-page connectors.

![Ethanol column P&ID, sheet 1](skills/pid-generator/examples/ethanol-column-pid-1.png)

*Sheet 1: tray column C-101 with feed flow loop, tray temperature control on the reboiler steam, sump level control and low-low trip, PSV, thermosyphon reboiler E-102 with steam trap, bottoms pumps P-102A/B. [PDF](skills/pid-generator/examples/ethanol-column-pid-1.pdf) · [Visio](skills/pid-generator/examples/ethanol-column-pid-1.vsdx)*

![Ethanol column P&ID, sheet 2](skills/pid-generator/examples/ethanol-column-pid-2.png)

*Sheet 2: overhead condenser E-101 on cooling water, reflux drum D-101 with pressure control to flare, level control on the distillate, reflux flow control, reflux pumps P-101A/B. [PDF](skills/pid-generator/examples/ethanol-column-pid-2.pdf) · [Visio](skills/pid-generator/examples/ethanol-column-pid-2.vsdx) · [Script](skills/pid-generator/examples/build_ethanol_column_pid.py) (both sheets, both levels: `python3 build_ethanol_column_pid.py conceptual`)*

The rulebook, [`references/pid-rules.md`](skills/pid-generator/references/pid-rules.md), follows established P&ID development practice, ISA-5.1, ISO 10628-2 and the piping handbooks of Smith, Botermans and Nayyar.

- **Sheet anatomy**: zone frame, notes and holds, reference drawings, utility P&IDs, revision block and title block with ownership cell; equipment callouts along the top (static) and bottom (rotating).
- **Piping**: straight runs with inline valves (gate, globe, ball, plug, butterfly, diaphragm, check), reducers (FOT/FOB), strainers, spec breaks, spectacle blinds, orifices, drains and vents; line tags in a configurable anatomy (`6"-FLL-00911-A12NR-E`), written once per line.
- **Typicals**: centrifugal pump suction and discharge, casing vent and drain, control-valve station with blocks, drain and bypass, PSV with FP + CSO valves and outlet spec break.
- **Instruments**: ISA bubbles by location and type (field, control room, local panel, DCS, PLC, SIS, computer), electric, pneumatic and software signals, interlocks.
- **Tidy drawing**: line tags written last in free space, signals kept short with reference bubbles, signal and pipe crossings drawn with breaks, no pipe sticking out past a tee.
- **Review**: everything drawn is also a piping model, so `review()` walks the real connectivity and reports 44 automatic rules by ID: a pump without a check valve, an isolable span without a drain, a control valve without its station or fail position, a pipe piece without a tag or with sizes that do not match its reducer, a missing level gauge, relief device or dry-run trip, stray notes, and every drafting collision.

## Project lists from the P&ID

Every sheet also writes its lists to an Excel workbook (`<name>_lists.xlsx`), read from the drawn sheet itself. So they always match the P&ID, with nothing typed twice:

| List | What it holds |
|---|---|
| Line list | line tag split into size, fluid code, service, number, pipe class and insulation; From and To (equipment nozzle, off-page connector, PSV outlet or the line it branches from); valves on the line |
| Instrument index | tag, function, loop, type (DCS, SIS, PLC, discrete, control valve, interlock), location, the line or equipment it is on, fail position, signals to and from |
| Equipment list | tag, type, name, design pressure and temperature, size and the other callout data |
| Nozzle schedule | every nozzle of every item: size, service, side and the line it connects |
| Valve list | type, size, locked or car-sealed position, line, role (drain, vent, bypass) |
| Relief valves | set pressure, size, relieving case and what each one protects |

For a P&ID set, `python3 scripts/pid_lists.py sheet-1_model.json sheet-2_model.json -o unit_lists.xlsx` merges the sheets: a line or an instrument drawn on two sheets gives one row, with both drawing numbers. The workbook is written with the standard library only, like the Visio file. Example: [ethanol column set](skills/pid-generator/examples/ethanol-column-pid_lists.xlsx) · [flare KO drum](skills/pid-generator/examples/flare-ko-drum-pid_lists.xlsx).

## Symbol legend

![P&ID symbols and legend](skills/pid-generator/examples/pid-symbol-legend.png)

*The lead sheet of the set: every symbol the skill draws, with the call that draws it, plus valve positions, line tag codes, instrument letters and line colours (`python3 build_symbol_legend.py`). [PDF](skills/pid-generator/examples/pid-symbol-legend.pdf) · [Visio](skills/pid-generator/examples/pid-symbol-legend.vsdx)*

## Check an existing P&ID

Give it a finished P&ID as a PDF, vector or scanned, and ask Claude to check it. Claude reads the drawing into a process graph with the skill's own reader (`reader/pid_read.py`): the page is rendered and tiled, Claude reads every tile and writes down the equipment, valves, instruments, lines in flow order and signals, and the reader builds the graph. `pid_check.py` then runs the rulebook's connectivity rules on that graph: pump block and check valves, control-valve stations, locked-open relief isolation, vessel relief, level gauges and trips, vents and drains, utility tie-ins, instrument loops and duplicate tags. Every finding comes back as a numbered red cloud on a copy of the original PDF, with a findings list at the end.

![Red-cloud markup of a test sheet](skills/pid-generator/examples/check-demo/check-demo-pid_markup_p1.png)

*A test sheet with six faults drawn on purpose; the check finds all six (`examples/check-demo/`). [Markup PDF](skills/pid-generator/examples/check-demo/check-demo-pid_markup.pdf) · [Report](skills/pid-generator/examples/check-demo/check-demo-pid_check.md)*

The check is only as good as the reading of the drawing: a missed valve shows up as a false finding, so Claude verifies each cloud on the drawing before reporting it. Layout rules are not checked on someone else's drawing.

## Install

Step-by-step guide with example prompts: [MANUAL.md](MANUAL.md).

**Claude.ai or the Claude desktop app:** download `skills/pid-generator` as a folder (or the repository zip), zip that folder, and upload it under Settings, Capabilities, Skills.

**Claude Code:**

```bash
/plugin marketplace add alirezabanisharif/claude-pid-generator
/plugin install pid-generator@claude-pid-generator
```

Then describe the system: *"Draw a P&ID for a horizontal KO drum with two 2 x 100% pumps on level control, low-low level trip and a shut-down valve on the outlet."*

## Repository layout

```text
.claude-plugin/                     Claude Code plugin listing
skills/pid-generator/
  SKILL.md                          Drawing and checking workflow
  references/pid-rules.md           P&ID development and review rulebook
  scripts/                          pid_sheet.py, pid_engine.py, pid_check.py, pid_lists.py, requirements.txt
  reader/                           P&ID reader for the check: pid_read.py, READING.md
  examples/                         Example sheets, check demo and the scripts that drew them
  tests/                            Rule-review, check and list tests
```

For process flow diagrams, see the companion skill [claude-pfd-generator](https://github.com/alirezabanisharif/claude-pfd-generator).

## Limits

The output is a P&ID drawn to issued-for-design conventions, not an approved document. The review checks drafting and development rules, not the design itself (sizes against the H&MB and data sheets, relief loads, isolation philosophy, HAZOP actions). A qualified engineer must review every drawing before relying on it.

## Credits & license

By Alireza Banisharif. The drawing engine comes from the MIT-licensed pfd-generator (after Scott Duncan's original). P&ID rules paraphrased after M. Toghraei, *Piping and Instrumentation Diagram Development*, Wiley 2019; the book gives the reasoning behind each rule. MIT License.
