# P&ID check: check-demo2-pid

**1 errors, 9 warnings, 5 info.**

Machine check of the connectivity rules in references/pid-rules.md, on a graph read from the drawing. Each finding needs an engineer's look: an item the reader missed shows up as a false finding, and judgement rules are not checked.

| # | Severity | Rule | Item | Finding | Page |
|---|---|---|---|---|---|
| 1 | error | VL-10 | XV-0301 | XV-0301: bypass around a trip valve is not locked or car-sealed closed (it would defeat the trip) | 1 |
| 2 | warning | HX-04 | 50-E-0301 | 50-E-0301: the cooling-water side can be blocked in and heated, but has no thermal relief valve | 1 |
| 3 | warning | IN-09 | LT-0301 | LT-0301: a high-high or low-low point with no trip or action drawn (say what it stops, or make it an alarm only) | 1 |
| 4 | warning | PU-10 | 50-K-0301 | 50-K-0301: no trip from the high-high level of the knock-out drum 50-V-0302 (liquid carry-over into the machine) | 1 |
| 5 | warning | UT-06 | steam trap | steam trap: steam trap without isolation on both sides (it cannot be changed while the steam user runs) | 1 |
| 6 | warning | VS-07 | 50-TK-0301 | 50-TK-0301: no level gauge (LG) | 1 |
| 7 | warning | VS-07 | 50-V-0302 | 50-V-0302: no level gauge (LG) | 1 |
| 8 | warning | VS-07 | 50-V-0302 | 50-V-0302: no independent level switch (LSHH/LSLL) separate from the level transmitter; needed where level trips protect the process | 1 |
| 9 | warning | VS-09 | 50-V-0302 | 50-V-0302: no pressure indication on the vessel or its vapour line | 1 |
| 10 | warning | VS-10 | 50-TK-0301 | 50-TK-0301: no high level alarm or high-high switch (overfill protection) | 1 |
| 11 | info | DR-09 | FROM UNIT 40 | connector 'FROM UNIT 40' goes to 40-DD-02-PR-PID-0004, which is not in this set | 1 |
| 12 | info | DR-09 | FROM VENT GAS | connector 'FROM VENT GAS' goes to 40-DD-02-PR-PID-0004, which is not in this set | 1 |
| 13 | info | DR-09 | TO UNIT 60 | connector 'TO UNIT 60' goes to 60-DD-01-PR-PID-0001, which is not in this set | 1 |
| 14 | info | DR-09 | TO OXIDISER | connector 'TO OXIDISER' goes to 70-DD-01-PR-PID-0001, which is not in this set | 1 |
| 15 | info | LN-01 |  | 4 line(s) without a line number (L2, L5d, L8, L15) (vent/drain stubs and valve bypasses may go without one) |  |
