# P&ID generator

**A Claude skill that draws P&IDs the way they are developed in practice, and checks them against the rules.**

![Flare knock-out drum P&ID](examples/flare-ko-drum-pid.png)

*HC flare knock-out drum with 2 x 100 % flare pumps: equipment callouts, line tags once per line, pump suction and discharge typicals, CSO/FP and car-sealed valves, closed drains, shut-down valve, low-low level interlock, notes, reference and utility tables, revision and title blocks. The sheet passes its own rule review with 0 findings. [SVG](examples/flare-ko-drum-pid.svg) · [PDF](examples/flare-ko-drum-pid.pdf) · [Visio](examples/flare-ko-drum-pid.vsdx) · [Review report](examples/flare-ko-drum-pid_review.md) · [Script](examples/build_flare_ko_drum_pid.py)*

The rulebook, [`references/pid-rules.md`](references/pid-rules.md), is built on M. Toghraei, *Piping and Instrumentation Diagram Development* (Wiley, 2019), with ISA-5.1, ISO 10628-2 and the piping handbooks of Smith, Botermans and Nayyar.

- **Sheet anatomy**: zone frame, notes and holds, reference drawings, utility P&IDs, revision block and title block with ownership cell; equipment callouts along the top (static) and bottom (rotating).
- **Piping**: straight runs with inline valves (gate, globe, ball, plug, butterfly, diaphragm, check), reducers (FOT/FOB), strainers, spec breaks, spectacle blinds, orifices, drains and vents; line tags in a configurable anatomy (`6"-FLL-00911-A12NR-E`), written once per line.
- **Typicals**: centrifugal pump suction and discharge, casing vent and drain, control-valve station with blocks, drain and bypass, PSV with FP + CSO valves and outlet spec break.
- **Instruments**: ISA bubbles by location and type (field, control room, local panel, DCS, PLC, SIS, computer), electric, pneumatic and software signals, interlocks.
- **Tidy drawing**: line tags written last in free space, signals kept short with reference bubbles, signal and pipe crossings drawn with breaks, no pipe sticking out past a tee.
- **Review**: everything drawn is also a piping model, so `review()` walks the real connectivity and reports 44 automatic rules by ID: a pump without a check valve, an isolable span without a drain, a control valve without its station or fail position, a pipe piece without a tag or with sizes that do not match its reducer, a missing level gauge, relief device or dry-run trip, stray notes, and every drafting collision.

## Limits

The output is a P&ID drawn to issued-for-design conventions, not an approved document. The review checks drafting and development rules, not the design itself (sizes against the H&MB and data sheets, relief loads, isolation philosophy, HAZOP actions). A qualified engineer must review every drawing before relying on it.

## Credits & license

By Alireza Banisharif. The drawing engine comes from the MIT-licensed pfd-generator (after Scott Duncan's original). P&ID rules paraphrased after M. Toghraei, *Piping and Instrumentation Diagram Development*, Wiley 2019; the book gives the reasoning behind each rule. MIT License.
