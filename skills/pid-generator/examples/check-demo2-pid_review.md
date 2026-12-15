# P&ID review: 50-DD-03-PR-PID-0001 rev A

**Test sheet 2 for the P&ID check: condensate tank, cooler and vent gas blower** (IFR, detailed level). Rules: `references/pid-rules.md` (ISA-5.1, ISO 10628, P&ID development practice).

0 error(s), 14 warning(s).

| Rule | Severity | Item | Finding |
|---|---|---|---|
| DR-09 | warning | connector VENT GAS | off-page connector far from the sheet edge |
| DR-09 | warning | connector OXIDISER | off-page connector far from the sheet edge |
| HX-01 | warning | 50-E-0301 | vents and drains needed on both sides |
| ID-03 | warning | 50-P-0301 | no equipment callout (tag, name, design data) |
| IS-03 | warning | span check -> gate near (482, 710) | isolable span without a drain (or vent) |
| PR-04 | warning | PSV-0302 | no spec break on the PSV outlet side |
| PU-03 | warning | 50-P-0301 | no casing drain (pump_vent_drain()) |
| PU-03 | warning | 50-P-0301 | no casing vent |
| VS-03 | warning | 50-TK-0301 | no manway |
| VS-03 | warning | 50-V-0302 | no vent nozzle |
| VS-03 | warning | 50-V-0302 | no manway |
| VS-05 | warning | 50-TK-0301 | no pressure relief device (or set equipment[tag]['relief'] = 'by ...' to say where it is) |
| VS-07 | warning | 50-TK-0301 | no level gauge (LG) |
| VS-07 | warning | 50-V-0302 | no level gauge (LG) |

## Equipment

- **50-TK-0301** (tank) NAME Condensate tank; DES PRESS ATM; DES TEMP 110 degC; SIZE 3000 ID x 4500 H mm
- **50-P-0301** (pump_c) 
- **50-E-0301** (hx) NAME Condensate cooler; DUTY 450 kW; SHELL CW
- **50-V-0302** (vessel_v) NAME Vent gas KO drum; DES PRESS 3.5 barg; DES TEMP 80 degC

## Line tags

- `1"-LPC-50311-B1-H`
- `1"-LPS-50310-B1-H`
- `2"-VG-50333-A1-N`
- `3"-C-50301-A1-N`
- `3"-C-50303-A1-N`
- `3"-C-50304-A1-N`
- `3"-VG-50334-A1-N`
- `4"-C-50302-A1-N`
- `4"-CWR-50321-A1-N`
- `4"-CWS-50320-A1-N`
- `6"-VG-50330-A1-N`
- `6"-VG-50331-A1-N`
- `6"-VG-50332-A1-N`

## Instruments and valves

- I-0301
- LSLL-0302
- LT-0301
- LT-0303
- PI-0303
- PSV-0302
- XV-0301

Judgement rules (marked [judge] in the rulebook) are not checked here: isolation philosophy, minimum-flow protection, control-valve location, and the design check against PFD, H&MB and data sheets.
