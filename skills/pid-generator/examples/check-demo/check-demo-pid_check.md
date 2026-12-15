# P&ID check: Check demo

**5 errors, 6 warnings, 5 info.**

Machine check of the connectivity rules in references/pid-rules.md, on a graph read from the drawing. Each finding needs an engineer's look: an item the reader missed shows up as a false finding, and judgement rules are not checked.

| # | Severity | Rule | Item | Finding | Page |
|---|---|---|---|---|---|
| 1 | error | ID-02 | PI-0203 | tag PI-0203 is used for two different items | 1 |
| 2 | error | PR-03 | gate_valve | isolation valve at PSV-0201 is not locked or car-sealed (LO/CSO on the duty valve, LC/CSC on a spare) | 1 |
| 3 | error | PU-01 | 40-P-0201 | 40-P-0201: no block valve on the suction | 1 |
| 4 | error | PU-02 | 40-P-0201 | 40-P-0201: no check valve on the discharge | 1 |
| 5 | error | UT-01 | NIT | utility connection from NIT has no check valve (backflow into the utility network) | 1 |
| 6 | warning | IS-04 | 40-V-0201 | 40-V-0201: no drain connection drawn | 1 |
| 7 | warning | PU-01 | 40-P-0201 | 40-P-0201: no suction strainer (temporary for commissioning, permanent where solids are expected) | 1 |
| 8 | warning | PU-08 | 40-P-0201 | 40-P-0201: no trip from the low-low level of 40-V-0201 (dry-run protection) | 1 |
| 9 | warning | VL-05 | LV-0201 | LV-0201: no block valves around the control valve and no bypass (it cannot be maintained on line) | 1 |
| 10 | warning | VS-07 | 40-V-0201 | 40-V-0201: no level gauge (LG) | 1 |
| 11 | warning | VS-07 | 40-V-0201 | 40-V-0201: no independent level switch (LSHH/LSLL) separate from the level transmitter; needed where level trips protect the process | 1 |
| 12 | info | DR-09 | FROM FEED | connector 'FROM FEED' goes to 40-DD-01-PR-PID-0003, which is not in this set | 1 |
| 13 | info | DR-09 | TO FLARE KO DRUM | connector 'TO FLARE KO DRUM' goes to 40-DD-02-PR-PID-0004, which is not in this set | 1 |
| 14 | info | DR-09 | TO FLARE | connector 'TO FLARE' goes to 40-DD-02-PR-PID-0004, which is not in this set | 1 |
| 15 | info | DR-09 | TO STORAGE | connector 'TO STORAGE' goes to 40-DD-02-PR-PID-0005, which is not in this set | 1 |
| 16 | info | LN-01 |  | 1 line(s) without a line number (L3) (vent/drain stubs and valve bypasses may go without one) |  |
