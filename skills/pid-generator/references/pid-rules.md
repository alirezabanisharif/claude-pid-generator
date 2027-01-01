# P&ID development rules

The rulebook behind `scripts/pid_sheet.py`. It condenses how a P&ID is
developed and checked, mainly after M. Toghraei, *Piping and Instrumentation
Diagram Development* (Wiley, 2019; `Ref. §` below = section of that book), with the
symbol and tag conventions of ANSI/ISA-5.1, ISO 10628-2 and ISO 14617, and
piping practice from P. Smith / R. Botermans, *Process Piping Design Handbook*
(Vol. 1-2) and M. L. Nayyar, *Piping Handbook* (7th ed.). All wording here is a
paraphrase for drafting use; follow the client's legend sheet and guidelines
where they differ (Ref. §5.2: codes > client > designer > operator).

Each rule has an ID. `review()` in `pid_sheet.py` checks every rule marked
**[auto]** and prints the ID with the item that breaks it. Rules marked
**[judge]** need engineering judgement: check them while drawing and state
any you could not settle in the response.

---

## 1. Sheet anatomy (Ref. §3, Ref. §4.2)

| ID | Rule |
|---|---|
| SH-01 [auto] | Landscape sheet with a title block and an ownership (logo) block as a minimum; also a revision block, a reference-drawing block and a notes block (Ref. §3.1-3.5). `PIDSheet` draws all five in the right-hand column. |
| SH-02 [auto] | The latest row of the revision block carries the same revision as the title block (Ref. §3.1). |
| SH-03 | The drawing title names the content (e.g. "Flare knock-out drum and pumps"), never an equipment tag, because tags change (Ref. §3.1). |
| SH-04 [auto] | The legend sheet is listed in the reference-drawing block (Ref. §3.3). |
| SH-05 | Anything not yet firm for this revision is clouded and marked HOLD (Ref. §3.5). Use `hold()`. |
| SH-06 [auto] | Notes in the main body are at most three or four words; longer text goes to the notes block and the body carries "NOTE n" next to the item. Every note in the block has a matching "NOTE n" in the body, and the reverse: no stray notes (Ref. §3.5, Ref. §19.3.3). |
| SH-07 | Zone frame (numbered columns, lettered rows) so that items can be referenced by grid. |

## 2. Layout and drafting (Ref. §4.2, Ref. §19.3.1)

| ID | Rule |
|---|---|
| DR-01 | Limit the main equipment per sheet (typically 1-3 items plus their pumps); a crowded P&ID is a defect. Split the system over more sheets instead. |
| DR-02 | Equipment sits roughly on one level and spreads horizontally: an imaginary vertical line should cross at most one equipment symbol. Symbol sizes roughly follow real relative sizes. |
| DR-03 | Flow reads left to right; feeds enter from the left edge, products leave at the right edge. |
| DR-04 [auto] | Every item is connected to something: no "visiting" stream that crosses the sheet without touching an item on it. |
| DR-05 [auto] | Minimise line crossings and changes of direction; where lines must cross, the vertical line breaks for the horizontal one, and an instrument signal breaks for a process line (Ref. §4.2.1, Ref. §19.3.2). |
| DR-12 | Signals short and orderly: functions next to the device they serve; a function that acts far away is repeated as a reference bubble (same tag) beside its final element rather than drawn as a long line around the sheet; no bundles of parallel signal lines. |
| DR-06 [auto] | No symbol or text touches or crosses another (Ref. §19.3.1). The engine's `check()` reports these. |
| DR-07 | Pipe appurtenances (valves, reducers, instruments) sit on horizontal runs where possible, and so do pipe tags (Ref. §19.3.1). |
| DR-08 | No geographic orientation: the P&ID is not a plot plan (Ref. §4.2). |
| DR-09 [auto] | Off-page connectors sit near the sheet edge, mostly horizontal, name the stream, the destination/source and the other drawing number, and pair up across sheets (Ref. §4.2.3, Ref. §19.3.2). |
| DR-10 | Only these fittings are drawn: tees, reducers/enlargers, process flanges, caps, plugs and blinds (Ref. §4.1). Elbows are never drawn. |
| DR-11 | Pipe arrows on every turn of a line that carries flow, pointing the right way; no arrowhead on the inlet of a valve or instrument (Ref. §6.2.1, Ref. §19.3.3). |

## 3. Identifiers: symbol, tag, name, callout (Ref. §4.3)

| ID | Rule |
|---|---|
| ID-01 [auto] | Every equipment item, package, specialty (SP) item and instrument carries a tag; manual valves may go untagged by company practice (Ref. §4.3.2, Ref. §7.9). |
| ID-02 [auto] | Equipment tags are unique on the sheet and across the set; parallel spares share the number with a suffix: P-0004A / P-0004B (Ref. §4.3.2). |
| ID-03 [auto] | Each main equipment item has a callout: tag and name on the first line, then measurable mechanical data (design P at design T, size, capacity, sparing such as 2 x 100%, trim line tag). Static equipment callouts go along the top of the sheet, rotating equipment callouts along the bottom (Ref. §4.3.4, Ref. §9.7.3, Ref. §10.5.3). |
| ID-04 | Keep technical data on the P&ID to a minimum; sizes are shown only where they cannot be read from the adjacent items (Ref. §4.3.4). |
| ID-05 | Equipment tag inside a large symbol, otherwise directly below it (Ref. §19.3.2). |

## 4. Pipes and line tags (Ref. §6)

| ID | Rule |
|---|---|
| LN-01 [auto] | Every pipe that is pressure tested carries a line tag; short capped/plugged drain or vent stubs and control-valve bypasses may go without one; tubes (instrument, tracing, seal) are never tagged (Ref. §6.2.2, Ref. §6.10). |
| LN-02 [auto] | A line tag runs between two equipment items (or an item and the middle of another pipe). It is written once per sheet, above a horizontal part of the line, near the line's start (Ref. §6.2.2.3). |
| LN-03 [auto] | Tag anatomy, house order configurable: size - commodity code - sequence number - piping class - insulation code, e.g. `6"-FLL-00911-A12NR-E` (Ref. §6.3; ISA/ISO practice). `LineTag` parses and validates it. |
| LN-04 [auto] | A new tag (or a spec-break symbol) wherever size, commodity, piping class or insulation changes (Ref. §6.4). |
| LN-05 [auto] | A piping-class change is shown with a spec-break symbol, by default at a flange or valve, never in the middle of a pipe; the valves at the break belong to the more robust class (Ref. §6.4.1). Downstream of a control valve with a large pressure drop the break goes after the downstream block valve and the bypass valve (Ref. §7.13.1). |
| LN-06 [judge] | Every border crossing is drawn: battery limit, area, building (I/B, O/B), ground (A/G, U/G), vendor/work division (tie-point hexagon) and spec change (Ref. §6.4). |
| LN-07 | Minimum practical process pipe size 2" (gravity lines, rack lines); smaller is tubing or a short stub (Ref. §6.3.4). |
| LN-08 | Backflow: a check valve where reverse flow damages equipment or is likely; two dissimilar checks in series for high pressure or severe consequence; air gap or inverted U where no backflow at all is allowed (Ref. §6.6.1). |
| LN-09 | Special route requirements are written on the line: SLOPE (with direction triangle and %), NO POCKET, FREE DRAINING, MIN. STRAIGHT LENGTH, VERTICAL, "readable from valve" (Ref. §6.7). Slope toward the more tolerant end (KO drum, steam trap). |
| LN-10 | Two-phase lines: no concentric reducers; eccentric FOB for liquid with solids/gas-free, FOT for liquid with gas (Ref. §6.9, Ref. §10.6.1). |
| LN-11 [judge] | Heat tracing and insulation are shown on the line (tag code and/or a short tracer line beside the pipe) (Ref. §6.10, Ref. §19.3.3). |
| LN-12 | NNF (normally no flow) or INTERMITTENT on lines where the flow state could be misread (Ref. §19.3.3). |

## 5. Valves (Ref. §7)

| ID | Rule |
|---|---|
| VL-01 [auto] | Choose blocking (gate, ball, plug, butterfly) or throttling (globe, needle, butterfly, diaphragm, pinch) first, then type by size and service; aggressive or slurry service favours diaphragm/pinch/ball (Ref. §7.2-7.4). The check flags a gate valve used as a control-valve bypass, since a bypass is throttled. |
| VL-02 [auto] | Every automatic valve shows its fail position under the symbol: FC, FO, FL (FL/DO, FL/DC) (Ref. §7.10). Valves on high-energy streams usually FC, on low-energy streams FO; min-flow valves FO. |
| VL-03 [auto] | Manual block valves are taken as NO; write NC (or a filled symbol) only where it differs, and CSO/CSC, LO/LC where a valve must stay in position for safety (Ref. §7.10). |
| VL-04 [auto] | Automatic valve tags: control valve = measured variable + V (FV, LV, PV, TV); on/off = XV/UV (shut-off XV, SDV), time-sequenced KV, hand control HCV; self-acting regulators = xCV (PCV, FCV, TCV, LCV) with the set point written beside them and no bypass (Ref. §7.8, Ref. §7.15). |
| VL-05 [auto] | Control valve station: block valve each side, globe (throttling) bypass with its own block where tight shut-off matters, a drain between the blocks (at least one side), reducer/enlarger if the valve is smaller than the line; omit only by stated philosophy or with a spare control valve in parallel (Ref. §7.13.1, Ref. §19.3.3). |
| VL-06 | Control valve body typically one size smaller than the line, between half the line size and line size (Ref. §7.18). |
| VL-07 | Switching (on/off) valve station: if bypassed, the bypass is a block valve, not a throttling valve (Ref. §7.13.2). |
| VL-08 | Open pipe ends at valves are closed with a blind flange (> 2") or a screwed cap/plug (<= 2") (Ref. §7.17). |
| VL-09 | Not more than one control valve on a liquid-full line (Ref. §13.12/14.4). |
| VL-10 [auto] | A bypass around a trip (on/off safety) valve defeats the trip, so if there is one at all it is locked or car-sealed closed (LC/CSC). |

## 6. Isolation, vents and drains (Ref. §8)

| ID | Rule |
|---|---|
| IS-01 [judge] | Give an item isolation valves when it needs off-line care more often than the plant turnaround, or when it has an installed spare (Ref. §8.7.1). |
| IS-02 [auto] | Isolation goes on every connecting pipe, close to the item. Severity sets the arrangement: block valve; block valve + blind (spectacle/spade, shown in its open position); double block and bleed; block + blind + removable spool. Hazardous, hot, toxic or high-pressure fluids and man-entry items need the more positive types (Ref. §8.7.2-8.7.4). |
| IS-03 [auto] | At least one drain on every pipe span that can be isolated: between two block valves, a block valve and a check valve, a block valve and a relief valve, or a block valve and a reducer (Ref. §8.8.2.1). |
| IS-04 | A vent at every high point and a drain at every low point once the piping model is known; drains point down from the bottom, vents up from the top (Ref. §8.8.2.1). |
| IS-05 | Smallest vent/drain 3/4"; vessel drains by diameter: < 2 m: 1 1/2", 2-4 m: 2", 4-6 m: 3", > 6 m: 4" (Ref. §8.8.2.2, Table 8.6). |
| IS-06 | Closed drain (to a closed drain system, e.g. HCD/OD) for hydrocarbons and toxic fluids; open drain to atmosphere/sewer only for innocent fluids (Ref. §8.10). |

## 7. Containers: vessels and tanks (Ref. §9)

| ID | Rule |
|---|---|
| VS-01 [auto] | Tag and callout (tag, name, design P/T including vacuum FV/HV, size ID x T/T, capacity) (Ref. §9.7). |
| VS-02 [auto] | Non-flooded containers show their liquid levels: as many of HHLL, HLL, NLL, LLL, LLLL as are used; alarms and trips reference these levels (Ref. §9.8). |
| VS-03 [auto] | Nozzles: inlet(s), outlet(s), vent, drain, manway (MH/MW), instrument nozzles, PSV, overflow for tanks; spare instrument nozzles 2"-3" (Ref. §9.9). Nozzle positions are schematic, except shell versus roof on tanks. |
| VS-04 | Process nozzles below LLLL where possible; overflow above HHLL; level instruments spanning LLLL..HHLL; a top inlet where the fill line must not stay full of aggressive liquid or the pump cannot work at all levels (Ref. §9.9.2). |
| VS-05 [auto] | Every enclosure that can be over-pressured has a pressure relief device; tanks need pressure and vacuum protection (breather/PVSV) unless designed for full vacuum (Ref. §12.5, Ref. §9.11). |
| VS-06 | Liquid outlets of small vessels may need a vortex breaker (Ref. §9.9.6). |
| VS-07 [auto] | Level: a level gauge (LG) plus a transmitter; independent level switch/transmitter for trips (LSLL/LSHH) separate from the control transmitter (Ref. §13.11, Ref. §16). |
| VS-09 [auto] | A closed vessel shows its pressure: a gauge or transmitter on the vessel or on its vapour line. |
| VS-10 [auto] | A tank that is filled has overfill protection: a high level alarm on the level transmitter, a high-high switch, or an overflow stated as the basis. |
| VS-08 | Elevation that matters (pump NPSH, gravity drain) is written: e.g. "MIN 5000 mm" from grade to bottom tangent (Ref. §19.3.3). |

## 8. Pumps and compressors (Ref. §10)

| ID | Rule |
|---|---|
| PU-01 [auto] | Centrifugal pump suction, in flow order: block valve, strainer (temporary TSS for commissioning, permanent where solids are expected), reducer (never an enlarger on suction; eccentric FOT normally, FOB where solids settle), pressure gauge (Ref. §10.6.1.1). |
| PU-02 [auto] | Centrifugal pump discharge, in flow order: enlarger (never a reducer), pressure gauge, check valve as close to the pump as possible, block valve (Ref. §10.6.1.2). The check valve is mandatory. |
| PU-03 [auto] | Casing vent and drain on every pump; drain to the closed drain system for hazardous fluids (Ref. §8.8, Ref. §19.3.3). |
| PU-04 [auto] | Isolation valves on both sides of every pump that has an installed spare; spares are tagged A/B and the sparing (2 x 100%) is in the callout (Ref. §10.6.6, Ref. §4.3.4). |
| PU-05 [judge] | Minimum-flow protection for centrifugal pumps that can run below about 30-40 % of BEP flow: controlled spillback (FT upstream of the take-off, FV fail open) for large pumps (> ~35 hp), restriction orifice for small (< ~20 hp), none for < 5 hp, VSD, closed loops or a flow loop on the discharge. Take off upstream of the check valve; return to the source vessel (Ref. §10.6.2). |
| PU-06 [auto] | Positive displacement pumps: relief valve on the discharge (returning to suction or source), check valve on the discharge, pulsation dampener for reciprocating pumps (Ref. §10.7). |
| PU-07 [auto] | Driver drawn (M for motor) with its controls: hand switch / start-stop (HS), run status, trips (XS/XSD), VSD where used (Ref. §16.12). |
| PU-08 [judge] | Dry-run protection: low-low level of the source vessel trips the pump(s) (Ref. §15.7, Ref. §16). |
| PU-09 | Seal flush plan (API plan number) shown or referenced to a detail sheet (Ref. §4.4.5, Ref. §10.6). |
| PU-10 [auto] | Compressors and blowers: anti-surge (spillback) loop, suction KO drum, discharge check valve, isolation; auxiliary (lube/seal) systems on detail sheets (Ref. §10.8). The check asks for a trip from the high-high level of the suction knock-out drum. |

## 9. Heat exchangers (Ref. §11)

| ID | Rule |
|---|---|
| HX-01 [auto] | Vent (top) and drain (bottom) on each side of the exchanger (shell and tube side, hot and cold side) (Ref. §11.7.1). |
| HX-02 [judge] | Isolation valves where the exchanger must be taken out while the plant runs; bypass only by process need (Ref. §11.7.2). |
| HX-03 | Chemical cleaning connections (2" min) on process nozzles where fouling is expected (Ref. §11.7.3). |
| HX-04 [auto] | Relief on the side that can be blocked in and heated (thermal relief) or over-pressured by tube rupture (Ref. §11.7.4, Ref. §12). |

## 10. Pressure relief devices (Ref. §12)

| ID | Rule |
|---|---|
| PR-01 [auto] | PSV tag plus its data beside it: set pressure, size (inlet x orifice letter x outlet, e.g. 2 D 3), governing case (Ref. §12.13). |
| PR-02 | PSV close to the protected item, installed vertically upward; inlet pipe short (no reduction in relieving flow) (Ref. §12.10). |
| PR-03 [auto] | Isolation valves under or after a PSV must be full port and car-sealed (or locked) open: FP + CSO; a spare PSV has its valves CSO on the duty and CSC on the spare (Ref. §12.14). |
| PR-04 [auto] | A spec break on the PSV outlet side, placed after the outlet block valve: the PSV outlet, the pipe and the outlet block valve keep the inlet class, because an isolated PSV with a passing seat closes that section in at upstream pressure (check also the PSV outlet flange rating, and state the isolation sequence or a key interlock); outlet ties into the top of the relief header; header sloped toward the KO drum, no pockets (Ref. §12.15, Ref. §19.3.3). |
| PR-05 [auto] | Release to atmosphere is labelled "TO ATM" or "TO SAFE LOCATION" (vertical, >= 3 m above platform) (Ref. §12.16). The check flags a relief valve whose outlet is not drawn at all. |
| PR-06 | Tanks: pressure/vacuum relief (PVRV/breather), emergency vent where needed (Ref. §12.17). |

## 11. Instruments and control (Ref. §13-16, ISA-5.1)

| ID | Rule |
|---|---|
| IN-01 [auto] | Tag = function letters + loop number; first letter is the measured/initiating variable (A analysis, F flow, L level, P pressure, T temperature, H hand, S speed, X/U multi/undefined...), the following letters the functions (I indicate, T transmit, C control, A alarm, S switch, V valve, Y relay/compute, E element, G gauge/glass, Z position). All devices of one loop share the loop number (ISA-5.1). |
| IN-02 [auto] | Balloon shows location/type: plain circle = field; line in circle = central control room; double line = local panel/cabinet; dashed line = behind the panel (inaccessible); circle in square = shared display/DCS; diamond in square = PLC/logic (also used for SIS/interlock blocks); hexagon = computer function (Ref. §13.9.3; ISA-5.1). Sensors and transmitters are normally field (no divider); controllers ("brains") are DCS (Ref. §13.11). |
| IN-03 [auto] | Every controller has a measurement in and an output to a final element: sensor -> controller -> final element, signals with arrows; a loop with a missing leg is a defect (Ref. §13.12, Ref. §14.6). |
| IN-04 [auto] | Signal line types: electric dashed; pneumatic line with double slashes; software/data link line with small circles; capillary line with crosses; hydraulic/mechanical as per legend. Signals are thinner than process lines and break where they cross them (Ref. §13.10). |
| IN-05 | Additional information (alarm levels H/HH/L/LL, SIS/BPCS, A/B suffix) beside the balloon, top right or bottom right (Ref. §13.9.4). |
| IN-06 [judge] | Control valve as close as practical to the sensor of the controlled variable; the stream with the strongest effect wins over the quickest; least interference with other loops (Ref. §14.4). Flow is always controlled on pumps (via discharge) (Ref. §15.7). |
| IN-07 | Local gauges on equipment that an operator needs on rounds: PG on pump discharge, TG/PG on exchangers, LG on vessels (Ref. §14.9). |
| IN-09 [auto] | A high-high or low-low alarm or switch does something: it is wired to a trip, an interlock or a final element. If it is only an alarm, call it H or L. |
| IN-08 [auto] | Safety instrumented functions (trips, SDV/XV) are drawn with the SIS/interlock symbol and a reference to the cause and effect chart; interlock numbers are unique (Ref. §16.8). |

## 12. Utilities and ancillaries (Ref. §17-18)

| ID | Rule |
|---|---|
| UT-01 | Utility connections to process carry a check valve and a block valve (and a blind or double block for hazardous process) to prevent backflow into the utility network (Ref. §17.2). |
| UT-02 | Utility lines that enter a sheet end in an off-page connector with the utility code (LPS, LPC, IA, N2, CW, CWR, PW, FW) and the utility P&ID number in a reference table (Ref. §17; seen on the SRU sheet). |
| UT-03 | Steam traps on drip legs at low points of steam lines, strainer upstream unless on a drip leg, isolation for maintenance (Ref. §6.9.1). |
| UT-04 | Sampling points: sample valve (and cooler for hot fluids) or a reference balloon to a sampling detail sheet (Ref. §18.5). |
| UT-06 [auto] | A steam trap station can be isolated on both sides (block valve before, block or check valve after), so the trap can be changed while the steam user runs. |
| UT-05 | Safety showers and eye washers near corrosive or toxic handling, on detail sheets (Ref. §18.2). |

## 13. Review levels (Ref. §19.3)

Run the checks in this order before delivering:

1. **Format check**: nothing touching, flow left to right, no crowding, few bends and crossings, appurtenances on horizontal runs (`check()` + DR rules).
2. **Demonstration-rules check**: title/revision/reference blocks, off-page connectors, symbols per legend, tags complete, one pipe tag per line per sheet, callouts (SH, ID, LN rules).
3. **Technical check**: for each item walk its life cycle (normal, non-routine, start-up, shut-down, maintenance, loss of the item) and confirm vents, drains, isolation, relief, strainers, check valves, fail positions, control-valve stations (VL, IS, VS, PU, HX, PR, IN rules).
4. **Design check**: the P&ID agrees with the PFD, the heat and material balance and the data sheets (sizes, design conditions). Out of scope for the code; say so in the response.

## 14. What each revision must show (Ref. §2, Ref. §19.5)

| Stage | Expected content |
|---|---|
| IFR (issued for review) | Main equipment, main lines, main control loops; detail missing is clouded/HOLD. |
| IFA / IFD (approval / design) | Line tags and classes, all valves, relief devices, instruments, spec breaks; vendor items held. |
| IFC (construction) | Everything: vents, drains, high-point vents/low-point drains from the piping model, vendor data, sizes; no HOLDs. |

### Two levels of detail

These stages fall into two levels of the same document, and `PIDSheet(detail=...)`
draws either one. The user picks the level before drawing.

| | Conceptual (`detail="conceptual"`) | Detailed (`detail="detailed"`, default) |
|---|---|---|
| Built from | the PFD | the conceptual P&ID, data sheets, piping class |
| Stage | IFR, FEED, proposal, small packages | IFD, IFC (EPC engineering) |
| Drawn | equipment and callouts, main lines, main block valves, check valves, control and on/off valves with fail position, PSVs with set pressure, instruments, loops, interlocks, notes, sheet blocks | all of the conceptual content, plus drains, vents, manways, strainers, reducers, spec breaks, blinds, control-valve stations (blocks, drain, bypass), PSV isolation valves (FP + CSO), pump casing vents and drains, full line tags |
| Not checked | LN-01..05, IS-03, PU-01, PU-02 block valves, PU-03, VL-05, PR-03, PR-04, HX-01, VS-03, IN-07 | nothing: every [auto] rule |
| Colour (default) | lines coloured by service, filled equipment, line-colour legend | black on white |

On a conceptual sheet the code drops the piping-detail items silently, so the
same build script can draw both levels. Line tags are optional there; give
them when the line numbers already exist. Vents and drains from the 3D model
and vendor data stay HOLD on a detailed sheet until known.


## Written exceptions in a checked drawing

A rule is sometimes broken on purpose: an air damper has no block valves, an open-vented tote has no drain. When the reading file gives an item `"exception": "<reason>"` (any rule) or `"exceptions": {"VL-05": "<reason>"}` (named rules or rule families such as `"VS"`), the check still lists the finding but lowers it to info and prints the reason, so the reviewer sees both.
