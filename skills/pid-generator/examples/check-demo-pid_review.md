# P&ID review: 40-DD-02-PR-PID-0001 rev A

**Test sheet for the P&ID check: separator and transfer pump** (IFR, detailed level). Rules: `references/pid-rules.md` (ISA-5.1, ISO 10628, P&ID development practice).

6 error(s), 13 warning(s).

| Rule | Severity | Item | Finding |
|---|---|---|---|
| DR-06 | error | drafting | title column overlaps connector TO FLARE KO DRUM |
| DR-06 | error | drafting | line 12 runs through text '40-V-0201' |
| LN-01 | error | line at 40-V-0201 process | pipe piece has no line tag |
| LN-01 | error | line at connector FLARE | pipe piece has no line tag |
| PU-01 | error | 40-P-0201 | no block valve on the suction |
| PU-02 | error | 40-P-0201 | no check valve on the discharge |
| DR-09 | warning | connector FLARE | off-page connector far from the sheet edge |
| ID-03 | warning | 40-P-0201 | no equipment callout (tag, name, design data) |
| PR-04 | warning | PSV-0201 | no spec break on the PSV outlet side |
| PU-03 | warning | 40-P-0201 | no casing drain (pump_vent_drain()) |
| PU-03 | warning | 40-P-0201 | no casing vent |
| PU-07 | warning | 40-P-0201 | driver has no start/stop or trip signal shown |
| PU-08 | warning | 40-P-0201 | no low-low level trip from 40-V-0201 to the pump driver (dry-run protection) |
| VL-05 | warning | LV-0201 | control valve has no bypass / block-valve station; use cv_station() or set station=False and state why in a note |
| VL-05 | warning | LV-0201 | no block valve downstream of the control valve |
| VS-03 | warning | 40-V-0201 | no vent nozzle |
| VS-03 | warning | 40-V-0201 | no drain nozzle |
| VS-03 | warning | 40-V-0201 | no manway |
| VS-07 | warning | 40-V-0201 | no level gauge (LG) |

## Equipment

- **40-V-0201** (vessel_v) NAME Separator; DES PRESS 10 barg; DES TEMP 120 degC; SIZE 1500 ID x 4000 T/T mm
- **40-P-0201** (pump_c) 

## Line tags

- `1"-NIT-40210-A1-N`
- `3"-P-40202-A1-N`
- `3"-P-40204-A1-N`
- `4"-P-40201-A1-N`
- `4"-P-40203-A1-N`

## Instruments and valves

- LIC-0201
- LT-0201
- LV-0201
- PI-0203
- PSV-0201

Judgement rules (marked [judge] in the rulebook) are not checked here: isolation philosophy, minimum-flow protection, control-valve location, and the design check against PFD, H&MB and data sheets.
