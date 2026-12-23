# Backspinz design notes

Sources: the pedal's field guide and MIDI manual and three pages of its printed charts (saved in
`briefs/Backspinz-ref/`: `field-guide.txt`, `midi-manual.txt`, `page12.png`, `balance-chart.png`, `page13.png`,
`page19.png`) and one front photo (`photo_front.jpg`). Everything the documents do not give as a number is "our reading"
and is listed here. Nothing is taken from the pedal's firmware or any third-party code.

## Our readings

**Engine.** Everything runs in "ticks": at normal speed one tick is one sample; with HALF on, one tick is two samples
(input averaged over two samples, output linearly interpolated). All delays are counted in buffer samples, so HALF doubles
every time in seconds and drops the old echoes an octave, as the guide describes. The buffer is 2^20 floats per channel.

**TIME.** 15 ms .. 4.19 s, exponential over the knob. Tap tempo sets the time until the knob moves again. MPC SYNC takes
the host tempo, a note value from CLOCK DIV, and folds it by octaves into the 15 ms .. 4.19 s range.

**Voices.** Forward is a plain delay line. The reverse voices read backwards through two heads half a window apart with a
sin-squared crossfade; speed 1 = reverse, 2 = octave up, 0.5 = octave down; the window is chunk / speed, the chunk being TIME
times the OFFSET multiplier. The crossfade shape and the window are our reading (the guide says only that the reverse is
smoothed).

**OFFSET.** Four log-interpolated targets across the knob, as (forward, reverse, octave) multipliers of TIME:
1/1/1; 3/4, 1/2, 1; 1/8, 1, 1/3; 1/64, 1/64, 2. The guide gives the idea (the voices drift to different timings),
and `balance-chart.png` the picture; the numbers are ours.

**BALANCE.** Piecewise-linear over the knob (x = 0, .25, .5, .65, .82, 1): forward 0, 0, 1, 1, 1, 1; reverse 0, 1, 0, 1, .75, 1;
octave 1, 0, 0, .25, .6, 1. Printed ring: min = REV OCT solo, quarter = REV solo, noon = FWD solo, the right half
blends all three up to a full ALL. Read from the chart; the intermediate values are ours.

**FEEDBACK.** The loop signal times the knob (maximum 1.0, bounded) divided by max(1, the sum of the in-loop voice gains),
DC-blocked, soft-limited at 0.8 with a hard ceiling at 1.0. 60 s of maximum feedback stays bounded in seven configurations.
FEED TYPE dip: off = the octave voice is inside the loop; on = it is added after the loop with its own filter.

**FILTER.** One filter in the loop: a low-pass to the left of noon (18 kHz down to 200 Hz), flat across a small dead zone, a
high-pass to the right (20 Hz up to 2.5 kHz). The corner values are ours.

**Modulation.** VIB (a modulated short delay), TREM (square; the MOD TYPE dip chooses a ramp-down instead), FREQ (a
frequency shifter from a Hilbert pair of all-pass chains, verified at -90 degrees across the band). With MOD CTRL on Sync the
rate is a multiple of 1 / TIME; on Free it is 0.05 Hz .. 1.5 kHz. The MOD TYPE dip swaps VIB for a chorus. Depth is a plain
0 .. 1 scale.

**Sequencer.** Four steps. OCT TYPE: Down = forward, octave-down, octave-down, reverse; Both = forward, octave-up,
octave-down, reverse; Up = forward, octave-up, octave-up, reverse. SEQ RATE: eight bands of the knob (x16 .. x1/8 of the
delay time). REST silences a step; SKIP advances past it. FADE TYPE dip: smooth crossfade (default) or instant. RUN steps on
the clock; ENV steps on an envelope-follower trigger with hysteresis (a re-arm band so one note is one step) and starts
from the forward voice.

**Ramp.** A waveform blended between triangle, square, sine, random and smooth random by RAMP WAVE; time 20 s .. 0.1 s; SWEEP
(bottom / top) and POLARITY (forward / reverse) set the direction; BOUNCE goes up and back. Any of TIME, OFFSET, BALANCE,
FILTER and FEED can ride it (the red dips). The pedal's ramp goes through the MIX knob; ours is the RAMP time knob on the HIDDEN tab.

**Freeze.** The buffer copies itself at the latched loop length with the input shut and a smoothed crossfade; the loop
repeats exactly (measured drift 0.07 dB).

**MIX.** Equal power with exact 0 / 1 end stops so MIX 0 and bypass are bit-exact. Level scales both paths. Trails (dip)
lets echoes ring out after bypass; Dry Kill mutes the dry path.

**BENT** (ours, not on the pedal): Clock (starved converter: sample-and-hold on write), Rot (stuck or dropped samples),
Slip (the forward head slips and springs back), Warp (the delay clock wanders), Sag (a hotter loop, lower limiter
threshold), Crush (bit depth), Patch (Stock / Cross: sides swapped / Invert), Bend (master). All of them are skipped while Bend is off.

**Level.** Default Level 106 (+1 dB) because the wet path alone is a touch quiet; Init is within +0.4 / -1.1 dB of bypass.

## Face: real versus ours

| Part | Real face | Ours |
|---|---|---|
| Enclosure | white satin, rounded corners, jacks on the sides, red dip window on the top edge | warm white satin with grain, side jacks, red dip banks on the top edge |
| Knobs | six, chrome skirt, white cap, black pointer | six, knurled chrome skirt, white satin cap, black line pointer (our drawing) |
| TIME / OFFSET bracket | thin black bracket on the left | the same, thin black bracket |
| BALANCE ring | printed arc with rotated words REV OCT / REV / FWD / ALL | an arc with ticks and words set horizontally beside it; ALL zone drawn thicker |
| FILTER marks | tilde either side | tildes either side |
| Collage | mustard block behind DEPTH, red and black bars, stripe blocks, small squares, black / red shapes by the footswitches | the same arrangement, flat shapes, colours muted a touch |
| Toggles | three chrome toggles in black bezels, legends under, MODULATION bracket | three chrome toggles in black bezels, legends under, MODULATION bracket below |
| Blob and wordmark | soft red blob under the big wordmark with a coin | a red record disc with groove arcs, mustard label and a counter-clockwise arrow; "Back" / "spin" and a Z in a mustard disc |
| Maker mark | a small square mark under a yellow band | the Greasy.wtf mark on a mustard strip |
| LEDs, preset toggle, footswitches | three LEDs, a preset toggle, two chrome footswitches | the same; plus our FREEZE and HALF buttons |
| Hidden half | not on the face | graphite panel in the face's palette, each hidden control where its face twin stands |

## 3D face (0.2.0)

PEDAL / HIDDEN is one baked picture: `tools/face3d.py` (artwork and hardware in flat page positions) goes through
`tools/stomp3d/` (Blender) into `tools/chassis/`, which `make_skin.py` reads; a normal build needs no Blender. White satin
box, screen-printed blocks standing a hair proud, a real record (fine grooves, light fanning from the spindle), white
knobs in knurled metal rings. FREEZE, HALF, EXP ON and MPC SYNC are push keys, each with its own small lamp. The toggles'
choices are live words: the chosen one sits in a pill and a touch selects it. Order, places and Q-Links are those of 0.1.4.
The kit's LEDs already glow, so the old `led_glow.py` step is gone from the build. The Greasy.wtf mark replaces the crate.

## Our spin

The backspin: the blob is a record caught mid-backspin, the wordmark is Back / spin + Z, the boomerang is the BENT page's
mascot (a thing that comes back).

## Q-Links, final choice

Vertical columns (`Bank Direction: Column`), all pages. PEDAL frames: A (Time, Offset, Mod Ctrl), B (Mix, Balance,
Mod Type), C (Feedback, Filter, Sequence) and the footswitch strip (Tap, Preset, Engage, Freeze). The "MODULATION" bracket
words sit below the A / B / C frames, the BALANCE ring words sit inside frame B, and all collage lettering (DEPTH, RATE, Back,
spin, GREASYCRATEZ) sits inside one frame or between the frames, so no frame edge crosses lettering. HIDDEN D / E / F cover the hidden knobs
and toggles; our expression and clock knobs and the SAVE buttons on that screen are touch only.

## What still differs

- The real blob is a soft, curvy shape behind the wordmark; ours is a disc and a plate.
- Rotated words round the BALANCE ring; ours are horizontal beside it.
- The real knobs are photographed chrome; ours are drawn with a knurled skirt.
- The pedal's MOD DEPTH / RATE labels are over its toggle row; ours are DEPTH over toggle 1 and RATE over toggle 2 only.
- Nothing is verified on hardware or by ear.
