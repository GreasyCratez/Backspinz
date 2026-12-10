# Backspinz CC map

Every plugin value is the pedal's own MIDI value, so a CC chart written for the real pedal works on this plugin's
parameters (MIDI channel 2 by default; the MPC gives effects no MIDI, so this is a map to drive the pedal from an MPC
MIDI track, or to automate Backspinz's parameters with the same numbers). Source: the pedal's MIDI manual (saved in
`briefs/Backspinz-ref/midi-manual.txt`). Parameter index = the plugin's parameter number.

| CC | Parameter (index) | Values | Notes |
|---|---|---|---|
| 14 | Time (1) | 0-127 | |
| 15 | Mix (2) | 0-127 | |
| 16 | Feedback (3) | 0-127 | |
| 17 | Offset (4) | 0-127 | |
| 18 | Balance (5) | 0-127 | |
| 19 | Filter (6) | 0-127 | |
| 20 | Ramp speed (22) | 0-127 | the MIX knob becomes this while ramping on the pedal |
| 21 | Mod Ctrl (7) | Sync 0-1 / Off 2 / Free 3+ | **Plugin 0 / 1 / 2.** The wire has two values for the first position |
| 22 | Mod Type (8) | Vib 0-1 / Trem 2 / Freq 3+ | **Plugin 0 / 1 / 2** |
| 23 | Sequence (9) | Run 0-1 / Off 2 / Env 3+ | **Plugin 0 / 1 / 2** |
| 24 | Seq Rate (17) | 8 bands of 16 | x16, x8, x4, x2, x1, x1/2, x1/4, x1/8 |
| 25 | Ramp Wave (15) | 0-14 / 15-54 / 55-80 / 81-126 / 127 | five shapes; the plugin blends over the same five |
| 27 | Mod Depth (16) | 0-127 | |
| 28 | Mod Rate (18) | 0-127 | |
| 31 | Oct Type (19) | Down 0-1 / Both 2 / Up 3+ | **Plugin 0 / 1 / 2** |
| 33 | Seq Space (20) | Rest 0-1 / Skip 2+ | **Plugin 0 / 1** |
| 51 | MIDI clock (25) | 0 ignore / 1+ follow | Plugin MPC Sync = follow the MPC tempo |
| 57 | Dry Kill (21) | 0 / 1+ | |
| 61-68 | Left dips, left to right (27-34) | 0 / 1+ | Time, Offset, Balance, Filter, Feed, Bounce, Sweep (Bottom 0 / Top 1+), Polarity (Fwd 0 / Rev 1+) |
| 71-78 | Right dips (35-42) | 0 / 1+ | Swap, Miso, Spread, Trails, Latch, Feed Type, Fade Type, Mod Type |
| 93 | Tap tempo (10) | any | a touch of TAP |
| 100 | Expression (23) | 0-127 | |
| 102 | Bypass / Engage (11) | 0 off / 1+ on | |
| 104 | Alt menu | 0 exit / 1+ enter | not needed: the HIDDEN tab is always there |
| 105 | Freeze (12) | 0 / 1+ | hold the left switch on the pedal |
| 106 | Half speed (13) | 0 / 1+ | hold the right switch on the pedal |
| PC | Presets | 1 / 2 = the two preset slots | save: hold both switches (the plugin: SAVE L / R) |

Plugin only (no pedal CC): Level (0), Preset toggle (14), Exp Active (24), Clock Div (26), MIDI Ch (43), Save L / R (44, 45),
and the BENT parameters (46-53).

Off-by-ones to remember: the pedal's three-way toggles are 0-1 / 2 / 3+ on the wire and **0 / 1 / 2 here** (the first
position owns two wire values); the sequencer's REST / SKIP is 0-1 / 2+ on the wire and 0 / 1 here.
