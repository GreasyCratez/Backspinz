# Backspinz

![Backspinz](docs/screenshots/backspinz.png)

A three-voice multidirectional stereo delay effect for Akai MPC standalones: a forward echo, a reverse echo and a
reverse octave echo (up, down, or both in a four-step sequencer), with TIME, MIX, FEEDBACK, OFFSET (four timing
targets), BALANCE, FILTER, vibrato / chorus / tremolo / frequency-shifter modulation, tap tempo, freeze, half speed, a
ramp that can ride any knob, the pedal's hidden options and all 16 dip switches, two preset slots and a circuit-bent
BENT page. Modelled on a boutique multidirectional delay pedal (a GreasyCratez recreation: our own code and our own
art; no brand, logo or text of the original is in the plugin).

- uid `Bksp`, version 0.2.0, effect (stereo in / stereo out), BENT rev GC-62 (prussian-blue board, a boomerang in the copper).
- Needs MPC OS 3.10.1 or later with External Plugin Support on. On the MPC Sample it runs as Knob FX (see below).

## Controls (the pedal's own layout, three vertical strips)

Six knobs in two rows (knob values are the pedal's 0-127 positions): **TIME** (15 ms .. 4.2 s), **MIX (RAMP)**,
**FEEDBACK**, **OFFSET** (a bracket links it to TIME: it picks a second timing for the voices), **BALANCE** (a printed
ring: REV OCT solo, REV, FWD, then ALL), **FILTER** (low-pass left, flat at noon, high-pass right). Three toggles:
**MOD CTRL** Sync / Off / Free, **MOD TYPE** Vib / Trem / Freq, **SEQUENCE** Run / Off / Env. The preset toggle, two
footswitches (**TAP**, **BYPASS**), and our **FREEZE** and **HALF** buttons (on the pedal: hold a footswitch).

## Pages and Q-Links

Five tabs. PEDAL and HIDDEN share the first screen (50 / 50). All Q-Link banks are vertical columns of up to four.

| Tab | Column 1 | Column 2 | Column 3 | Column 4 |
|---|---|---|---|---|
| PEDAL | A: Time, Offset, Mod Ctrl | B: Mix, Balance, Mod Type | C: Feedback, Filter, Sequence | Tap, Preset, Engage, Freeze |
| HIDDEN | D: Seq Rate, Mod Depth, Oct Type | E: Ramp Wave, Mod Rate, Seq Space | F: Level, Ramp, Dry Kill | |
| DIPS | Time, Offset, Balance, Filter | Feed, Bounce, Sweep, Polarity | Swap, Miso, Spread, Trails | Latch, Feed Type, Fade Type, Mod Type |
| MIDI | Expression, Clock Div, MIDI Ch | | | |
| BENT | Clock, Rot, Slip, Warp | Sag, Crush, Patch, Bend | | |

54 parameters. Hidden controls stand where their face twin stands (SEQ RATE under TIME, MOD DEPTH under OFFSET,
RAMP WAVE under MIX, MOD RATE under BALANCE, OCT TYPE / SEQ SPACE / DRY KILL on the toggle row). Ours, not on the pedal:
LEVEL, RAMP time, EXPRESSION + EXP ON, MPC SYNC + CLOCK DIV, SAVE L / SAVE R (hold both footswitches on the pedal), FREEZE / HALF buttons.

## Programs (20)

Init, then Simple Reverse, Multidirectional, Octave Climb, Sub Octave Halo, Four Step Run, Envelope Steps, Falling
Spiral, Chorus Wash, Pluck Echo, Half Speed Lo-Fi, Long Swell, Tape Slap Wobble, Sweeping Offset, Synced Eighths (MPC),
and five "Bent:" programs (Starved Clock, Memory Rot, Slipping Head, Sagging Rail, Cross Wires). None of the programs
freezes or self-oscillates; there are no level-match exemptions.

## Knob FX (MPC Sample)

| | Knob 1 | Knob 2 | Knob 3 |
|---|---|---|---|
| Knobs | Time | Balance | Mix |
| Shift | Feedback | Offset | Filter |

shortName `BACKSPINZ`. Init plays on the Sample with only these six knobs: a forward and reverse blend (BALANCE
at the "Rev+Fwd" blend), 456 ms, 40 % MIX, 50 % feedback, no modulation, no sequencer.

## How it works, and what is measured

See `docs/DESIGN.md` (sources, every "our reading, the manual gives no number") and `docs/CC-MAP.md`. Measured offline by
`tests/dsp_test.cpp`: forward echo at TIME 77 = 456.2 ms (within one sample); the reverse voice correlates 0.98 with the
reversed input; octave voices land within 4 cents of 2x / 0.5x; no sample step over 0.023 with all voices on (no clicks);
the frozen loop repeats exactly and drifts 0.07 dB; half speed doubles every time and drops old echoes an octave;
the sequencer step counts match the rate table; the ENV sequencer steps once per note (6 for 6); the frequency shifter
peaks at 1100.5 / 899.5 Hz for a 1 kHz tone shifted 100 Hz with 47 / 52 dB image rejection; the filter is -52 dB / -24 dB
at the extremes; MIX 0 and bypass are bit-exact; Bend Off is bit-identical to the stock delay; 60 s of maximum feedback
stays bounded in seven configurations.

Level (tools in `briefs/level_check.exe`): default and Init +0.4 dB (pluck) / -1.1 dB (pad) against bypass; programs span
-4.4 .. +1.6 dB; highest peak 0.86.

## CPU and memory

About 0.7 % of one PC core with all voices, modulation, sequencer and ramp on (host_sim: 0.62 % average per block; the MPC
is slower and has not been measured). Memory: one 2^20-float buffer per channel = 8 MB per instance plus small rings,
allocated once in the constructor. Nothing is allocated, locked, logged or read from disk in `process()`.

## Not implemented / honest notes

- SWAP, LATCH and the unused footswitch-hold dips are saved with presets but do nothing (the footswitches are touch buttons that always latch).
- Dry Kill and Trails are plain switches (the pedal sets them with gestures).
- The preset toggle recalls two slots saved from the HIDDEN tab; the pedal's 122-preset MIDI bank is not modelled.
- There is no expression jack: EXPRESSION stands in for it (it moves the ramp's targets, or MIX when none is set).
- MPC SYNC follows the host transport tempo, not a MIDI clock pulse stream.
- A reverse voice cannot sound before it has recorded one window of input, as on the pedal.
- Every timing, curve and sequencer detail the manual does not state is our reading; each is listed in `docs/DESIGN.md`.

## Look

A white satin enclosure, six knobs with a white cap, black line pointer and knurled chrome skirt, the bracket and the
balance ring, three chrome toggles in black bezels, and a Bauhaus collage (mustard block, red and black bars, stripe
blocks, small squares) printed over the lower half, muted a touch. Our spin: the red blob is a record caught
mid-backspin with a counter-clockwise arrow, and the wordmark is "Back / spin + Z" in a geometric rounded sans, with the
Greasy.wtf mark where the maker's mark sits. The balance ring's words (REV OCT, REV, FWD, ALL) are
upright 14 px letters outside the ring, and every on / off pill button (FREEZE, HALF, EXP ON, MPC SYNC, FREE / MPC)
has a lamp at its left end that glows red while it is on. HIDDEN is a graphite panel in the same palette; DIPS, MIDI and
BENT follow the family. The real face's soft shaded red blob, the Z / C coin and several small shapes are drawn more simply (see `docs/DESIGN.md`).

## Status

0.2.0 (the 3D look) tested on the MPC Key 61 (MPC OS 3.11.0.12), 2026-12-22. Not tested on a 64-bit MPC or on the MPC Sample.

0.1.4 tested on the MPC Key 61 (MPC OS 3.11.0.12), 2026-12-20. The Key 61 ran this same build under the version number 0.1.3, before the bump to 0.1.4 (0.1.4 changes only the BENT page's logo).

Tests: `python tools/build_all.py` (DSP tests, validator 0 errors, native + arm32 + arm64, host_sim PASS 20 / 0 / 0).

## Changes

* **0.2.0** (2026-12-22): the pedal and its hidden options are now two real 3D boxes on a wooden desk, with bigger, clearer words. The chosen toggle position lights up and can be touched. Every control is where it was. Sound, parameters, Q-Links unchanged.
* **0.1.4** (2026-12-20): BENT page: the Greasy.wtf mark replaces the old crate logo. Sound, parameters, Q-Links unchanged.
* **0.1.3** (2026-12-12): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.1.2** (2026-12-10): first public release. The status LEDs glow when on and stay dark when off, so a footswitch's
  state reads at a glance (`tools/led_glow.py`). Skin only: sound, parameters and Q-Links unchanged.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez).

## Licence

MIT licence. Copyright (c) 2026 GreasyCratez. No third-party DSP code; Barlow Semi Condensed, Montserrat and Sedgwick Ave (OFL) are used
for the skin art (licences in tools/fonts).
