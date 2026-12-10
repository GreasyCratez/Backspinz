// back_params.h - Backspinz parameter list and its map onto the three-voice stereo delay pedal's MIDI CCs.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX mapping
// depend on it). Only ever append.
//
// Every knob parameter holds the pedal's own value range (0..127). CC numbers are the pedal's published MIDI chart
// (docs/CC-MAP.md). The pedal counts its three-way toggles 1 / 2 / 3 on the CC (0-1 / 2 / 3+); ours count 0 / 1 / 2.

#pragma once

namespace bsp {

enum P
{
    // --- param 0: LEVEL (ours; the pedal has no level knob, and the host nudges parameter 0 on every load) -----------
    kLevel,
    // --- the pedal face: top row TIME, MIX (RAMP), FEEDBACK; second row OFFSET, BALANCE, FILTER -----------------------
    kTime, kMix, kFeedback, kOffset, kBalance, kFilter,
    // --- the three toggles: MOD CTRL (SYNC OFF FREE), MOD TYPE (VIB TREM FREQ), SEQUENCE (RUN OFF ENV) ------------------
    kModCtrl, kModType, kSequence,
    // --- footswitches: TAP / LOOP, BYPASS, and the two hold functions (FREEZE = hold TAP, HALF = hold BYPASS) ------------
    kTap, kEngage, kFreeze, kHalf,
    kPreset,                                    // the preset toggle: Left / Live / Right
    // --- the pedal's hidden options (hold both footswitches): the knobs' second jobs and the three toggles' -------------
    kRampWave,                                  // under MIX:     ramping waveform
    kModDepth,                                  // under OFFSET:  modulation depth
    kSeqRate,                                   // under TIME:    sequencer rate
    kModRate,                                   // under BALANCE: modulation rate
    kOctType,                                   // under MOD CTRL: octave type (DOWN / BOTH / UP)
    kSeqSpace,                                  // under SEQUENCE: REST / SKIP
    kDryKill,                                   // a power-up hold on the pedal; a switch here
    // --- ours (outboard) ------------------------------------------------------------------------------------------------
    kRamp,                                      // MIX's other job: ramp / bounce time (CC 20)
    kExpression, kExpActive,                    // the virtual expression pedal (CC 100); plugged in or not
    kMidiClock,                                 // follow the MPC's tempo (the pedal's MIDI clock ignore, CC 51)
    kClockDiv,                                  // the delay time as a note value of the MPC's tempo
    // --- dip switches: left bank (ramp / expression targets + modes), right bank (setup) -------------------------------------
    kDipTime, kDipOffset, kDipBalance, kDipFilter, kDipFeed, kDipBounce, kDipSweep, kDipPolarity,
    kDipSwap, kDipMiso, kDipSpread, kDipTrails, kDipLatch, kDipFeedType, kDipFadeType, kDipModType,
    // --- MIDI / presets ----------------------------------------------------------------------------------------------------
    kMidiCh, kSaveL, kSaveR,
    // --- BENT page: circuit bends, all inert while Bend is down ------------------------------------------------------------------
    kBClock, kBRot, kBSlip, kBWarp, kBSag, kBCrush, kBPatch, kBend,
    kNumParams
};

// CC number per parameter (-1 = plugin only, no pedal CC).
constexpr int kCC[kNumParams] = {
    -1,                                         // Level
    14, 15, 16, 17, 18, 19,                     // Time, Mix, Feedback, Offset, Balance, Filter
    21, 22, 23,                                 // Mod Ctrl, Mod Type, Sequence
    93, 102, 105, 106,                          // Tap, Engage, Freeze, Half
    -1,                                         // Preset (PC on the pedal)
    25, 27, 24, 28, 31, 33, 57,                 // Ramp Wave, Mod Depth, Seq Rate, Mod Rate, Oct Type, Seq Space, Dry Kill
    20,                                         // Ramp
    100, -1,                                    // Expression, Exp Active
    51, -1,                                     // MIDI Clock, Clock Div
    61, 62, 63, 64, 65, 66, 67, 68,             // left bank: Time Offset Balance Filter Feed Bounce Sweep Polarity
    71, 72, 73, 74, 75, 76, 77, 78,             // right bank: Swap Miso Spread Trails Latch Feed Type, Fade Type, Mod Type
    -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
};

}  // namespace bsp
