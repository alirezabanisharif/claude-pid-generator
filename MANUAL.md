# P&ID Generator: user manual

## What's new
- **Two levels of P&ID.** The skill first asks which one you want:
  - **Conceptual:** built on the PFD, with main lines, main valves, control loops, interlocks and relief.
  - **Detailed:** the engineering P&ID (IFD / IFC), with every drain, vent, strainer, reducer, spec break, control-valve station and line tag.
- **Colour on conceptual sheets.** Lines are coloured by service (process liquid, vapour, relief, steam, condensate, cooling water, drains), equipment gets PFD-style fills, and a line-colour legend is added. Detailed sheets stay black on white. Switch either with `color=True / False`.
- **Automatic rule review.** Every sheet is checked against P&ID development rules (ISA-5.1, ISO 10628) and gets a review report (`_review.md`) plus a model file (`_model.json`).
- **Check an existing P&ID.** Give Claude a finished P&ID as a PDF (vector or scanned) and ask it to check it. It reads the drawing, runs the connectivity rules (pumps, control valves, relief valves, vessels, utility tie-ins, instrument loops, duplicate tags) and returns the original drawing with a numbered red cloud at each finding. Everything it needs is in the skill; nothing else to install.
- **Project lists from the P&ID.** Each sheet also writes `<name>_lists.xlsx`: line list (with From and To), instrument index, equipment list, nozzle schedule, valve list and relief valves, read from the drawing so they always match it. `scripts/pid_lists.py` merges a P&ID set into one workbook.
- **Symbols and legend sheet.** It shows every symbol with the call that draws it, plus abbreviations, line tag codes, instrument letters and line colours.
- **Examples:**
  - flare knock-out drum, at both levels
  - two-sheet ethanol-water column set, at both levels
- **Four outputs by default:** SVG, PDF, PNG and an editable Microsoft Visio (.vsdx) file, plus the Python script and the project lists in Excel.

## Install
1. Download the repository with Code → Download ZIP (keep it zipped).
2. In Claude, open Plugins → Add → Upload a plugin, drop in the zip and click Upload.
3. Start a new chat and describe your process. Say "conceptual" or "detailed", or Claude will ask.

## Use
- *"Check this P&ID and mark up what is wrong"* (attach the PDF).
- *"Draw a detailed P&ID of a flare knock-out drum with two pumps."*
- *"Make a conceptual P&ID from this PFD"* (attach the PFD).
- Read the review report that comes with each sheet. Fix any errors before issuing.

Draws P&IDs following established P&ID development practice (Toghraei, *Piping and Instrumentation Diagram Development*, 2019), ISA-5.1 and ISO 10628. Engine based on Scott Duncan's MIT-licensed pfd-generator.
