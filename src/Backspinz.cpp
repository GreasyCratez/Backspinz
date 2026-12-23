// Backspinz.cpp - Backspinz: a three-voice multidirectional stereo delay for standalone MPCs (FORWARD, REVERSE and
// REVERSE OCTAVE echoes), modelled on the Chase Bliss x Empress Reverse Mode C, with every face knob on the pedal's own
// 0..127 values, plus our own level, ramp time, expression, MPC tempo sync and a BENT page.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/back_engine.h, the parameter list and CC map in src/back_params.h (both shared with the tests).
// This file feeds the engine and runs what the pedal's microcontroller does: ramping / bounce on the knobs whose
// left-bank dips are on, expression, tap tempo, MPC tempo sync, and the two preset slots of the preset toggle.
//
// Threads: built the MoodRing 0.1.3 / Ghostz way. Backspinz never calls the host (the exception: a short report after a preset pick, see gc_preset_report.h), never writes its own parameters and
// starts no threads:
//   * LEDs are drawn by the skin straight from the footswitch and preset parameters.
//   * TAP and SAVE L/R act on any change of their parameter (each touch flips it).
//   * The preset toggle works like the pedal's: recalling a slot changes the sound, not the knobs. Each stored value
//     plays until its control is moved, then the control takes over (updatePresetHold, audio thread only).
//   * prepare()/reset() can arrive on the UI thread while process() runs (host contract), so they only raise a flag
//     and the engine is reset at the start of the next block, on the audio thread.
//
// MIDI: the MPC gives effects no MIDI and drops plugin MIDI output (SDK host contract), so there is no MIDI code. The
// knob values are the pedal's 0..127 positions; docs/CC-MAP.md shows the CC numbers of the pedal's chart.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "back_engine.h"
#include "back_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>   // std::this_thread::yield only: Backspinz starts no threads
#include <vector>

using namespace bsp;

namespace {
// CLOCK DIV: the delay time as a note value (beats) of the MPC's tempo
const double kDivBeats[9] = { 8.0, 4.0, 2.0, 1.5, 1.0, 0.75, 0.5, 1.0 / 3.0, 0.25 };
}

class Backspinz : public mpc::Plugin
{
public:
    Backspinz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, float def) { addParam(floatParam(id, name, 0.0f, 127.0f, def, "", 0)); };
        auto tri = [&](const char* id, const char* name, std::vector<std::string> c, int def) { addParam(choiceParam(id, name, std::move(c), def)); };
        // param 0: LEVEL (ours; the pedal has no level knob, and the host nudges parameter 0 on every load)
        knob("level", "Level", 106);        // output level, square law: 100 = unity, 127 = +4.2 dB (106 = +1 dB: the wet path is a touch quiet)
        // pedal face
        knob("time", "Time", 77);           // 15 ms .. 4.19 s (CC 14); tap tempo / MPC sync override it
        knob("mix", "Mix", 51);             // dry / wet (CC 15); also RAMP on the pedal
        knob("feedback", "Feedback", 64);   // number of echoes, up to a stable infinite loop (CC 16)
        knob("offset", "Offset", 0);        // splits the voices' times through four targets (CC 17)
        knob("balance", "Balance", 48);     // voice levels: REV OCT .. REV .. FWD .. ALL (CC 18)
        knob("filter", "Filter", 64);       // low-pass (CCW) / high-pass (CW) on the echoes, flat at noon (CC 19)
        tri("modctrl", "Mod Ctrl", { "Sync", "Off", "Free" }, 1);       // CC 21: the pedal counts 1 / 2 / 3
        tri("modtype", "Mod Type", { "Vib", "Trem", "Freq" }, 0);       // CC 22
        tri("sequence", "Sequence", { "Run", "Off", "Env" }, 1);        // CC 23
        { Param p = boolParam("tap", "Tap", false); p.automatable = false; addParam(p); }   // TAP footswitch (CC 93)
        addParam(boolParam("engage", "Engage", true));                  // BYPASS footswitch (CC 102)
        addParam(boolParam("freeze", "Freeze", false));                 // hold TAP: capture and repeat this moment (CC 105)
        addParam(boolParam("half", "Half Speed", false));               // hold BYPASS: half sample rate (CC 106)
        tri("preset", "Preset", { "Left", "Live", "Right" }, 1);
        // the pedal's hidden options (hold both footswitches): on the pedal they sit under MIX, OFFSET, TIME, BALANCE
        knob("rampwave", "Ramp Wave", 0);   // triangle, square, sine, random, smooth random, blended (CC 25)
        knob("moddepth", "Mod Depth", 64);  // CC 27
        knob("seqrate", "Seq Rate", 70);    // x16 .. 1/8 of the delay, eight ranges of 16 (CC 24)
        knob("modrate", "Mod Rate", 56);    // CC 28
        tri("octtype", "Oct Type", { "Down", "Both", "Up" }, 1);        // CC 31
        tri("seqspace", "Seq Space", { "Rest", "Skip" }, 1);            // CC 33
        addParam(boolParam("drykill", "Dry Kill", false));              // CC 57: remove the dry signal
        // ours: outside the box
        knob("ramp", "Ramp", 64);           // ramp / bounce time: 20 s .. 0.1 s (MIX's other job on the pedal, CC 20)
        knob("expr", "Expression", 0);      // the virtual expression pedal (CC 100)
        addParam(boolParam("expactive", "Exp Active", false));          // an expression pedal is plugged in
        tri("midiclock", "MPC Sync", { "Free", "MPC" }, 0);             // lock TIME to the MPC's tempo (CC 51 on the pedal)
        tri("clockdiv", "Clock Div", { "2 Bars", "1 Bar", "Half", "Dot Qtr", "Quarter", "Dot 8th", "Eighth", "8th Trip", "16th" }, 4);
        // dip switches: left bank (ramp / expression targets + modes), right bank (setup)
        addParam(boolParam("dip_time", "Ramp Time", false));
        addParam(boolParam("dip_offset", "Ramp Offset", false));
        addParam(boolParam("dip_balance", "Ramp Balance", false));
        addParam(boolParam("dip_filter", "Ramp Filter", false));
        addParam(boolParam("dip_feed", "Ramp Feed", false));
        addParam(boolParam("dip_bounce", "Bounce", false));
        tri("dip_sweep", "Sweep", { "Bottom", "Top" }, 0);
        tri("dip_polarity", "Polarity", { "Forward", "Reverse" }, 0);
        addParam(boolParam("dip_swap", "Swap", false));
        addParam(boolParam("dip_miso", "Miso", false));
        addParam(boolParam("dip_spread", "Spread", false));
        addParam(boolParam("dip_trails", "Trails", false));
        addParam(boolParam("dip_latch", "Latch", false));
        addParam(boolParam("dip_feedtype", "Feed Type", false));
        addParam(boolParam("dip_fadetype", "Fade Type", false));
        addParam(boolParam("dip_modtype", "Mod Type Alt", false));
        // MIDI / presets
        addParam(intParam("midich", "MIDI Ch", 1, 16, 2));
        { Param p = boolParam("savel", "Save Left", false); p.automatable = false; addParam(p); }
        { Param p = boolParam("saver", "Save Right", false); p.automatable = false; addParam(p); }
        // BENT page: circuit bends on the delay board. Plugin-only (no pedal CC); every one is inert while Bend is
        // down (the stock pedal, bit for bit).
        knob("b_clock", "Clock", 0);        // the converter's clock starved: the buffer is written at a lower rate
        knob("b_rot", "Rot", 0);            // memory rot: the buffer sticks on a sample or drops out now and then
        knob("b_slip", "Slip", 0);          // the forward read head slips: the echo sags and springs back
        knob("b_warp", "Warp", 0);          // the delay clock wanders
        knob("b_sag", "Sag", 0);            // the rail sags: a hotter, harder-limited loop
        knob("b_crush", "Crush", 0);        // the converter cut down to a few bits
        tri("b_patch", "Patch", { "Stock", "Cross", "Invert" }, 0);     // the loop's wires: crossed between the sides / inverted
        addParam(boolParam("b_bend", "Bend", false));                   // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Backspinz: parameter count mismatch");

        addPrograms();
        for (int i = 0; i < kNumParams; ++i) { eff_[i].store(getNormalised(i)); held_[i].store(false); }
        for (auto& sl : slots_) { sl.valid.store(false); for (auto& v : sl.v) v.store(0.0f); }
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = newFs; engine_.prepare((float)fs_); resetPending_.store(true); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) audioReset();
        int ready = kStageReady;
        if (stage_.compare_exchange_strong(ready, kStageReading, std::memory_order_acq_rel))
        {
            applyStaged();
            stage_.store(kStageIdle, std::memory_order_release);
        }
        updatePresetHold();

        const int n = ctx.numFrames;
        const double dt = (double)n / fs_;
        sampleCount_ += n;
        bsz::Settings s;
        s.engage = getBool(kEngage);
        s.level = eff(kLevel);
        s.modCtrl = std::clamp(effInt(kModCtrl), 0, 2);
        s.modType = std::clamp(effInt(kModType), 0, 2);
        s.modAlt = effBool(kDipModType);
        s.modDepth = eff(kModDepth); s.modRate = eff(kModRate);
        s.sequence = std::clamp(effInt(kSequence), 0, 2);
        s.seqRate = eff(kSeqRate);
        s.octType = std::clamp(effInt(kOctType), 0, 2);
        s.skip = effInt(kSeqSpace) == 1;
        s.fadeSmooth = !effBool(kDipFadeType);          // the dip's gray (default) label is the smooth fade
        s.feedOutside = effBool(kDipFeedType);          // default (gray) = the octave inside the loop
        s.miso = effBool(kDipMiso); s.spread = effBool(kDipSpread); s.trails = effBool(kDipTrails);
        s.dryKill = effBool(kDryKill);
        s.freeze = getBool(kFreeze); s.half = getBool(kHalf);
        s.bend = effBool(kBend);
        s.bClock = eff(kBClock); s.bRot = eff(kBRot); s.bSlip = eff(kBSlip); s.bWarp = eff(kBWarp);
        s.bSag = eff(kBSag); s.bCrush = eff(kBCrush); s.bPatch = effInt(kBPatch);

        // --- TAP footswitch: every change of Tap is a stomp ---
        const float tapN = getNormalised(kTap);
        if (tapN != lastTapN_) { lastTapN_ = tapN; onTap(); }

        // --- ramping / expression on the knobs whose left-bank dips are on ---
        // With no dips on, MIX is the wet / dry knob; with any target on, the pedal's MIX knob is the ramp time,
        // which here is its own RAMP knob (ours), so MIX keeps mixing.
        float time = eff(kTime), offset = eff(kOffset), balance = eff(kBalance), filter = eff(kFilter), fb = eff(kFeedback), mix = eff(kMix);
        const bool bounce = effBool(kDipBounce);
        if (s.engage && !prevEngage_) ramper_.trigger();
        if (!s.engage && prevEngage_) ramper_.reset();
        prevEngage_ = s.engage;
        const bool targets = effBool(kDipTime) || effBool(kDipOffset) || effBool(kDipBalance) || effBool(kDipFilter) || effBool(kDipFeed);
        const bool top = effInt(kDipSweep) == 1;
        if (timeTapSec_ > 0.0 && eff(kTime) != timeAtTap_) timeTapSec_ = 0.0;      // a knob move takes over from the tap
        if (effBool(kExpActive))
        {
            const float w = eff(kExpression) / 127.0f;
            const bool fwd = effInt(kDipPolarity) == 0;
            if (targets) applyTargets(w, top, fwd, time, offset, balance, filter, fb);
            else mix = bsz::Ramper::apply(mix, w, top, fwd);                        // no dips: the pedal moves MIX
        }
        else if (targets)
        {
            const float w = ramper_.advance(dt, eff(kRamp), eff(kRampWave), bounce, s.engage);
            applyTargets(w, top, !top, time, offset, balance, filter, fb);
        }
        s.time = time; s.offset = offset; s.balance = balance; s.filter = filter; s.feedback = fb; s.mix = mix;

        // --- delay time: MPC tempo, else tap tempo, else the TIME knob ---
        const mpc::Transport& tr = ctx.transport;
        if (effInt(kMidiClock) == 1 && tr.valid && tr.tempoValid && tr.bpm > 20.0 && tr.bpm < 1000.0)
        {
            double sec = kDivBeats[std::clamp(effInt(kClockDiv), 0, 8)] * 60.0 / tr.bpm;
            while (sec > (double)bsz::kMaxTimeSec) sec *= 0.5;
            while (sec < (double)bsz::kMinTimeSec) sec *= 2.0;
            s.timeSecOverride = sec;
        }
        else if (timeTapSec_ > 0.0 && !(targets && effBool(kDipTime)))
            s.timeSecOverride = timeTapSec_;

        engine_.set(s);
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[48];
        const int iv = (int)std::lround(v);
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(x / 127.0f * 100.0f)); return std::string(buf); };
        switch (index)
        {
            case kLevel:
            {
                const float g = bsz::levelGain(v);
                if (g <= 0.0f) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10((double)g));
                out = buf; return true;
            }
            case kTime:
            {
                const float t = bsz::timeSec(v);
                if (t < 1.0f) std::snprintf(buf, sizeof buf, "%d ms", (int)std::lround(t * 1000.0f));
                else std::snprintf(buf, sizeof buf, "%.2f s", (double)t);
                out = buf; return true;
            }
            case kMix: out = iv <= 0 ? "Dry" : iv >= 127 ? "Wet" : pct(v); return true;
            case kFeedback: case kOffset: case kModDepth: case kBClock: case kBRot: case kBSlip: case kBWarp: case kBSag: case kBCrush:
                out = iv <= 0 ? "Off" : pct(v); return true;
            case kBalance:
            {
                const float x = v / 127.0f;
                if (x < 0.06f) out = "Rev Oct";
                else if (x > 0.20f && x < 0.30f) out = "Reverse";
                else if (x > 0.45f && x < 0.55f) out = "Forward";
                else if (x > 0.80f) out = "All";
                else if (x < 0.25f) out = "Oct+Rev";
                else if (x < 0.50f) out = "Rev+Fwd";
                else out = "All+";
                return true;
            }
            case kFilter:
            {
                const float f = v / 127.0f;
                if (f >= 0.47f && f <= 0.53f) { out = "Flat"; return true; }
                if (f < 0.47f) std::snprintf(buf, sizeof buf, "LP %.1f kHz", 18.0 * std::pow(200.0 / 18000.0, (0.47 - f) / 0.47));
                else std::snprintf(buf, sizeof buf, "HP %d Hz", (int)std::lround(20.0 * std::pow(2500.0 / 20.0, (f - 0.53) / 0.47)));
                out = buf; return true;
            }
            case kRampWave:
            {
                static const char* const n5[5] = { "Triangle", "Square", "Sine", "Random", "Smooth Rnd" };
                out = n5[std::clamp((int)std::lround(v / 127.0f * 4.0f), 0, 4)]; return true;
            }
            case kSeqRate:
            {
                static const char* const nm[8] = { "x16", "x8", "x4", "x2", "x1", "1/2", "1/4", "1/8" };
                out = nm[bsz::seqRateIdx(v)]; return true;
            }
            case kModRate:
            {
                if (effInt(kModCtrl) == 0) std::snprintf(buf, sizeof buf, "x%.2g", (double)bsz::modRateMult(v));
                else { const float f = bsz::modRateHz(v); if (f < 1.0f) std::snprintf(buf, sizeof buf, "%.2f Hz", (double)f); else if (f < 100.0f) std::snprintf(buf, sizeof buf, "%.1f Hz", (double)f); else std::snprintf(buf, sizeof buf, "%d Hz", (int)std::lround(f)); }
                out = buf; return true;
            }
            case kRamp:
            {
                const double sec = bsz::rampSec(v);
                std::snprintf(buf, sizeof buf, sec < 1.0 ? "%.2f s" : "%.1f s", sec);
                out = buf; return true;
            }
            case kTap: case kSaveL: case kSaveR: out = ""; return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

    // ----- preset slots: saved with the project ---------------------------------------------------------------
    // "BSP1" | u32 nParams | slot L {u8 valid, f32 x n} | slot R {...} | held {u8 x n} | held values {f32 x n}
    void saveExtraState(std::vector<uint8_t>& out) override
    {
        out.clear();
        auto put = [&](const void* p, size_t n) { const uint8_t* b = (const uint8_t*)p; out.insert(out.end(), b, b + n); };
        const uint32_t magic = kMagic, np = kNumParams;
        put(&magic, 4); put(&np, 4);
        for (const SlotA& sl : slots_)
        {
            const uint8_t valid = sl.valid.load() ? 1 : 0;
            put(&valid, 1);
            for (const auto& v : sl.v) { const float f = v.load(); put(&f, 4); }
        }
        for (const auto& h : held_) { const uint8_t b = h.load() ? 1 : 0; put(&b, 1); }
        for (const auto& e : eff_) { const float f = e.load(); put(&f, 4); }
    }

    void loadExtraState(const uint8_t* data, size_t size) override
    {
        uint32_t magic = 0, np = 0;
        if (data == nullptr || size < 8) return;
        std::memcpy(&magic, data, 4); std::memcpy(&np, data + 4, 4);
        // A state from an older version holds fewer parameters (they are only ever appended): the rest keep theirs.
        if (magic != kMagic || np == 0 || np > (uint32_t)kNumParams) return;
        const size_t slotBytes = 1 + sizeof(float) * np;
        if (size < 8 + 2 * slotBytes + np * (1 + sizeof(float))) return;
        // Take the staging buffer: wait (UI thread, microseconds) while the audio thread is reading a previous one.
        for (;;)
        {
            int st = stage_.load(std::memory_order_acquire);
            if (st != kStageReading && stage_.compare_exchange_weak(st, kStageWriting, std::memory_order_acq_rel)) break;
            std::this_thread::yield();
        }
        size_t pos = 8;
        for (int k = 0; k < 2; ++k)
        {
            staged_.valid[k] = data[pos] != 0; pos += 1;
            for (int i = (int)np; i < kNumParams; ++i) staged_.v[k][i] = getNormalised(i);
            std::memcpy(staged_.v[k], data + pos, sizeof(float) * np); pos += sizeof(float) * np;
        }
        for (int i = 0; i < kNumParams; ++i) staged_.held[i] = i < (int)np && data[pos + i] != 0;
        pos += np;
        for (int i = (int)np; i < kNumParams; ++i) staged_.heldV[i] = getNormalised(i);
        std::memcpy(staged_.heldV, data + pos, sizeof(float) * np);
        stage_.store(kStageReady, std::memory_order_release);   // taken over by the audio thread (applyStaged)
    }

private:
    static constexpr uint32_t kMagic = 0x31505342;   // "BSP1"
    struct SlotA { std::atomic<bool> valid; std::atomic<float> v[kNumParams]; };
    struct Staged { bool valid[2]; float v[2][kNumParams]; bool held[kNumParams]; float heldV[kNumParams]; };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Backspinz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('B', 'k', 's', 'p');   // == "uid" in plugin.json
        i.version = 2000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;   // the MPC drops plugin MIDI output and gives effects no MIDI (host contract)
        i.wantsMidi = false;
        i.tailSamples = 48000 * 6;   // the echoes ring on after bypass when TRAILS is on
        return i;
    }

    // One stomp on TAP: the last two set the delay time (one tap interval = one delay).
    void onTap()
    {
        const double now = (double)sampleCount_ / fs_;
        const double gap = now - lastTapTime_;
        lastTapTime_ = now;
        if (gap < 0.05 || gap > 4.5) return;                          // the first tap of a new tempo
        timeTapSec_ = std::min(gap, (double)bsz::kMaxTimeSec);
        timeAtTap_ = eff(kTime);
    }

    // Ramp / bounce / expression: move the knobs whose dips are on. rise: the knob moves clockwise as w goes 0 -> 1.
    void applyTargets(float w, bool top, bool rise, float& time, float& offset, float& balance, float& filter, float& fb)
    {
        if (effBool(kDipTime)) time = bsz::Ramper::apply(time, w, top, rise);
        if (effBool(kDipOffset)) offset = bsz::Ramper::apply(offset, w, top, rise);
        if (effBool(kDipBalance)) balance = bsz::Ramper::apply(balance, w, top, rise);
        if (effBool(kDipFilter)) filter = bsz::Ramper::apply(filter, w, top, rise);
        if (effBool(kDipFeed)) fb = bsz::Ramper::apply(fb, w, top, rise);
    }

    // Parameters that a preset slot stores: everything that shapes the sound, not the footswitches, the toggle itself,
    // the save buttons or the MIDI channel.
    static bool inPreset(int i)
    {
        return i != kTap && i != kEngage && i != kFreeze && i != kHalf && i != kPreset && i != kMidiCh && i != kSaveL && i != kSaveR;
    }

    // ----- effective values: the parameters, except where a recalled preset slot still holds them -------------
    float eff(int i) const { return param(i).toPlain(eff_[i].load(std::memory_order_relaxed)); }
    int effInt(int i) const { return (int)std::lround(eff(i)); }
    bool effBool(int i) const { return eff(i) >= 0.5f; }

    // Audio thread only. The preset toggle, the pedal's way: moving it to L or R plays that slot's values without
    // moving any control; each held value is released as soon as its own control is touched. LIVE releases them all.
    void updatePresetHold()
    {
        for (int k = 0; k < 2; ++k)
        {
            const int p = k == 0 ? kSaveL : kSaveR;
            const float sv = getNormalised(p);
            if (sv == lastSave_[k]) continue;
            lastSave_[k] = sv;
            for (int i = 0; i < kNumParams; ++i) slots_[k].v[i].store(inPreset(i) ? eff_[i].load() : 0.0f);
            slots_[k].valid.store(true);
        }
        const int pr = getInt(kPreset);
        if (pr != lastPreset_)
        {
            lastPreset_ = pr;
            const bool recall = pr != 1 && slots_[pr == 0 ? 0 : 1].valid.load();
            for (int i = 0; i < kNumParams; ++i)
            {
                const bool hold = recall && inPreset(i);
                held_[i].store(hold);
                if (hold) { eff_[i].store(slots_[pr == 0 ? 0 : 1].v[i].load()); heldAt_[i] = getNormalised(i); }
            }
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const float cur = getNormalised(i);
            if (held_[i].load(std::memory_order_relaxed))
            {
                if (cur == heldAt_[i]) continue;          // control untouched: the slot keeps playing
                held_[i].store(false, std::memory_order_relaxed);
            }
            eff_[i].store(cur, std::memory_order_relaxed);
        }
    }

    void audioReset()
    {
        engine_.reset();
        ramper_.reset();
        prevEngage_ = getBool(kEngage);
        if (prevEngage_) ramper_.trigger();
        lastTapN_ = getNormalised(kTap);
        lastTapTime_ = -10.0;
        timeTapSec_ = 0.0;
        lastSave_[0] = getNormalised(kSaveL); lastSave_[1] = getNormalised(kSaveR);
        lastPreset_ = getInt(kPreset);           // a loaded or restored toggle position recalls nothing by itself
        for (int i = 0; i < kNumParams; ++i) { held_[i].store(false); eff_[i].store(getNormalised(i)); }
    }

    void applyStaged()
    {
        for (int k = 0; k < 2; ++k)
        {
            for (int i = 0; i < kNumParams; ++i) slots_[k].v[i].store(staged_.v[k][i]);
            slots_[k].valid.store(staged_.valid[k]);
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const bool hold = staged_.held[i] && inPreset(i);
            held_[i].store(hold);
            if (hold) { eff_[i].store(staged_.heldV[i]); heldAt_[i] = getNormalised(i); }
        }
    }

    // ----- factory programs ------------------------------------------------------------------------------------
    // Choice indices: Mod Ctrl 0 Sync / 1 Off / 2 Free, Mod Type 0 Vib / 1 Trem / 2 Freq, Sequence 0 Run / 1 Off / 2 Env,
    // Oct Type 0 Down / 1 Both / 2 Up. Balance 0 = REV OCT, 32 = REV, 64 = FWD, 127 = ALL. Offset 0 / 42 / 85 / 127 = the
    // four targets. Seq Rate 70 = x1 (a step per delay).
    void addPrograms()
    {
        std::vector<float> def((size_t)numParams());
        for (int i = 0; i < numParams(); ++i) def[(size_t)i] = param(i).def;
        struct KV { int p; float v; };
        auto prog = [&](const char* name, std::initializer_list<KV> kv) {
            std::vector<float> v = def;
            for (const KV& x : kv) v[(size_t)x.p] = x.v;
            addProgram(name, v);
        };
        prog("Init", {});                                                       // reverse + forward, ~450 ms: plays with 6 knobs
        prog("Simple Reverse", { { kBalance, 32 }, { kTime, 70 }, { kFeedback, 40 }, { kMix, 70 } });
        prog("Multidirectional", { { kBalance, 127 }, { kTime, 80 }, { kFeedback, 72 }, { kMix, 64 }, { kOffset, 36 } });
        prog("Octave Climb", { { kBalance, 14 }, { kOctType, 2 }, { kTime, 62 }, { kFeedback, 98 }, { kMix, 64 } });
        prog("Sub Octave Halo", { { kBalance, 5 }, { kOctType, 0 }, { kTime, 84 }, { kFeedback, 84 }, { kMix, 60 }, { kFilter, 46 } });
        prog("Four Step Run", { { kBalance, 127 }, { kSequence, 0 }, { kTime, 74 }, { kFeedback, 56 }, { kMix, 64 } });
        prog("Envelope Steps", { { kBalance, 127 }, { kSequence, 2 }, { kTime, 66 }, { kFeedback, 70 }, { kMix, 64 } });
        prog("Falling Spiral", { { kBalance, 63.5f }, { kModCtrl, 2 }, { kModType, 2 }, { kDipModType, 1 }, { kModDepth, 100 }, { kModRate, 50 },
                                 { kTime, 74 }, { kFeedback, 92 }, { kMix, 60 }, { kFilter, 52 } });
        prog("Chorus Wash", { { kBalance, 72 }, { kModCtrl, 2 }, { kModType, 0 }, { kDipModType, 1 }, { kModDepth, 80 }, { kModRate, 34 },
                              { kOffset, 52 }, { kTime, 78 }, { kFeedback, 76 }, { kMix, 64 } });
        prog("Pluck Echo", { { kBalance, 63.5f }, { kModCtrl, 0 }, { kModType, 1 }, { kDipModType, 1 }, { kModDepth, 110 }, { kModRate, 70 },
                             { kTime, 72 }, { kFeedback, 70 }, { kMix, 60 }, { kFilter, 80 } });
        prog("Half Speed Lo-Fi", { { kHalf, 1 }, { kBalance, 56 }, { kTime, 70 }, { kFeedback, 72 }, { kMix, 64 }, { kFilter, 40 } });
        prog("Long Swell", { { kBalance, 127 }, { kOffset, 30 }, { kTime, 112 }, { kFeedback, 100 }, { kMix, 70 }, { kModCtrl, 2 },
                             { kModType, 0 }, { kModDepth, 50 }, { kModRate, 26 }, { kFilter, 46 } });
        prog("Tape Slap Wobble", { { kBalance, 60 }, { kModCtrl, 2 }, { kModType, 0 }, { kModDepth, 70 }, { kModRate, 40 }, { kTime, 40 },
                                   { kFeedback, 44 }, { kMix, 56 } });
        prog("Sweeping Offset", { { kBalance, 127 }, { kDipOffset, 1 }, { kDipBounce, 1 }, { kDipSweep, 0 }, { kRamp, 70 }, { kRampWave, 64 },
                                  { kOffset, 100 }, { kTime, 76 }, { kFeedback, 64 }, { kMix, 64 } });
        prog("Synced Eighths (MPC)", { { kBalance, 127 }, { kMidiClock, 1 }, { kClockDiv, 6 }, { kFeedback, 66 }, { kMix, 64 }, { kSequence, 0 }, { kSeqRate, 56 } });
        // the BENT page
        prog("Bent: Starved Clock", { { kBalance, 72 }, { kTime, 78 }, { kFeedback, 80 }, { kBend, 1 }, { kBClock, 74 } });
        prog("Bent: Memory Rot", { { kBalance, 127 }, { kTime, 80 }, { kFeedback, 84 }, { kBend, 1 }, { kBRot, 80 } });
        prog("Bent: Slipping Head", { { kBalance, 63.5f }, { kTime, 76 }, { kFeedback, 70 }, { kBend, 1 }, { kBSlip, 90 }, { kBWarp, 40 } });
        prog("Bent: Sagging Rail", { { kBalance, 127 }, { kTime, 70 }, { kFeedback, 96 }, { kBend, 1 }, { kBSag, 90 }, { kLevel, 84 } });
        prog("Bent: Cross Wires", { { kBalance, 80 }, { kTime, 72 }, { kFeedback, 84 }, { kBend, 1 }, { kBPatch, 1 }, { kBCrush, 30 } });
    }

    bsz::Engine engine_;
    bsz::Ramper ramper_;
    double fs_ = 48000.0;
    bool prevEngage_ = true;
    // tap tempo
    int64_t sampleCount_ = 0;
    float lastTapN_ = 0.0f;
    double lastTapTime_ = -10.0, timeTapSec_ = 0.0;
    float timeAtTap_ = 0.0f;
    // deferred prepare / reset (set from any thread, done on the audio thread)
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
    // preset slots: written by the audio thread, read by saveExtraState (UI thread)
    SlotA slots_[2];
    std::atomic<float> eff_[kNumParams];
    std::atomic<bool> held_[kNumParams];
    float heldAt_[kNumParams] = {};
    float lastSave_[2] = { 0.0f, 0.0f };
    int lastPreset_ = 1;
    // a loaded state, handed from loadExtraState (UI thread) to the audio thread
    enum { kStageIdle, kStageWriting, kStageReady, kStageReading };
    Staged staged_{};
    std::atomic<int> stage_{ kStageIdle };
};

GC_PLUGIN_ENTRY(Backspinz)
