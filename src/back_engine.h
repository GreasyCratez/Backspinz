// back_engine.h - Backspinz DSP: a three-voice multidirectional stereo delay (FORWARD, REVERSE, REVERSE OCTAVE),
// modelled on the Chase Bliss x Empress Reverse Mode C, with every face knob on the pedal's own 0..127 values.
//
// SPDX-License-Identifier: MIT
//
// Header-only and free of the plugin framework, so tests/dsp_test.cpp can drive it directly. All DSP is original.
//
// Signal path, per channel (the pedal is true stereo: two buffers, one per side; the same settings run on both):
//
//   in -> (MISO: both sides get the mono sum) -> (half speed: 2-tap average, one tick per two samples)
//      -> write  buf[w] = inGate * in + feedback        (freeze: the buffer copies itself, loop length L, input shut)
//   the three voices read the buffer (all delay times are in buffer samples, so half speed doubles them in seconds):
//      FORWARD         a Hermite tap at  dF = TIME x mF
//      REVERSE         two read heads moving backwards through the buffer. Each head plays a window of C = TIME x mR
//                      source samples, newest first, with a sin^2 crossfade; the heads are half a window apart, so the
//                      weights always add up to 1 and the voice plays "the last chunk, backwards".
//      REVERSE OCTAVE  the same, the heads moving at 2x (up) or 0.5x (down) speed; chunk C = TIME x mO.
//   -> voice levels (BALANCE curve, or the sequencer's step) -> FILTER (LP / HP on the echoes) -> modulation
//      (vibrato / chorus, tremolo square / ramp, frequency shifter up / down) = the loop signal
//   -> feedback = loop signal x FEEDBACK / (sum of the levels in the loop), DC-blocked, soft-limited at 1.0
//      (so the loop can never run away, even with FEEDBACK maxed: it holds, or it melts)
//   -> wet out = loop signal (+ the octave voice when FEED TYPE puts it outside the loop) x level makeup
//   -> mix: dry x cos + wet x sin (MIX 0 is the input bit for bit), bypass fades to the input bit for bit.
//
// OFFSET gives each voice its own multiplier of TIME, interpolated (in log2) between four targets:
//   (fwd, rev, oct):  x1 x1 x1  |  3/4 1/2 x1  |  1/8 x1 1/3  |  1/64 1/64 x2
// BALANCE is a piecewise-linear level curve whose ring reads REV OCT .. REV .. FWD .. ALL.
// The BENT page (CLOCK, ROT, SLIP, WARP, SAG, CRUSH, PATCH) draws from its own random generator and every bend is
// skipped while BEND is down, so the stock output never changes (the tests check it bit for bit).

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <memory>
#include <vector>

namespace bsz {

constexpr float kPi = 3.14159265358979f;
constexpr int kCtl = 16;                         // control block (output samples)
constexpr int kBufBits = 20;
constexpr int kBuf = 1 << kBufBits;              // per channel: 21.8 s at 48 kHz (a delay of 4.19 s x reverse span 2)
constexpr int kMask = kBuf - 1;
constexpr float kMaxTimeSec = 4.19f;
constexpr float kMinTimeSec = 0.015f;
constexpr int kVibBuf = 4096;
constexpr int kVibMask = kVibBuf - 1;
constexpr float kMargin = 4.0f;                  // a reverse head starts this many samples behind the write pointer

// voices
enum Voice { vFwd = 0, vRev = 1, vOctUp = 2, vOctDown = 3 };

// ----------------------------------------------------------------------------------------------------------------
// Value maps (the field guide gives few numbers; see docs/DESIGN.md "Ranges")
// ----------------------------------------------------------------------------------------------------------------
inline float clamp127(float v) { return std::clamp(v, 0.0f, 127.0f); }
inline float n127(float v) { return clamp127(v) / 127.0f; }
inline float timeSec(float v) { return kMinTimeSec * std::pow(kMaxTimeSec / kMinTimeSec, n127(v)); }
inline float levelGain(float v) { const float s = clamp127(v) / 100.0f; return s * s; }       // 100 = unity, 127 = +4.2 dB
inline float fbGain(float v) { const float n = n127(v); return std::min(1.0f, std::pow(n, 1.25f) * 1.015f); }   // 127 = 1.0
inline double rampSec(float v) { return 20.0 * std::pow(0.1 / 20.0, (double)n127(v)); }
inline float modDepthN(float v) { return n127(v); }
inline float modRateHz(float v) { return 0.05f * std::pow(1500.0f / 0.05f, n127(v)); }          // free: 0.05 Hz .. 1.5 kHz
inline float modRateMult(float v) { return std::pow(2.0f, -3.0f + 11.0f * n127(v)); }          // synced: x 1/8 .. x 256 per delay
inline int seqRateIdx(float v) { return std::clamp((int)(clamp127(v) / 16.0f), 0, 7); }
inline float seqRateMult(int idx) { static const float m[8] = { 16, 8, 4, 2, 1, 0.5f, 0.25f, 0.125f }; return m[std::clamp(idx, 0, 7)]; }

// BALANCE: voice levels over the knob (0 .. 1). Left half: REV OCT solo, REV solo, FWD solo, with blends between
// neighbours; right half: all three, shifting their relative levels up to a full ALL.
struct Levels { float f, r, o; };
inline Levels balanceLevels(float v)
{
    static const float X[6] = { 0.0f, 0.25f, 0.5f, 0.65f, 0.82f, 1.0f };
    static const float F[6] = { 0.0f, 0.0f, 1.0f, 1.0f, 1.0f, 1.0f };
    static const float R[6] = { 0.0f, 1.0f, 0.0f, 1.0f, 0.75f, 1.0f };
    static const float O[6] = { 1.0f, 0.0f, 0.0f, 0.25f, 0.6f, 1.0f };
    const float x = n127(v);
    int k = 0;
    while (k < 4 && x > X[k + 1]) ++k;
    const float t = (x - X[k]) / (X[k + 1] - X[k]);
    return { F[k] + (F[k + 1] - F[k]) * t, R[k] + (R[k + 1] - R[k]) * t, O[k] + (O[k + 1] - O[k]) * t };
}

// OFFSET: log2 multipliers of TIME per voice, interpolated between four targets.
struct Mults { float f, r, o; };
inline Mults offsetMults(float v)
{
    static const float LF[4] = { 0.0f, -0.4150375f, -3.0f, -6.0f };   // log2: 1, 3/4, 1/8, 1/64
    static const float LR[4] = { 0.0f, -1.0f, 0.0f, -6.0f };          // 1, 1/2, 1, 1/64
    static const float LO[4] = { 0.0f, 0.0f, -1.5849625f, 1.0f };     // 1, 1, 1/3, 2
    const float x = n127(v) * 3.0f;
    const int k = std::min(2, (int)x);
    const float t = x - (float)k;
    return { std::exp2(LF[k] + (LF[k + 1] - LF[k]) * t), std::exp2(LR[k] + (LR[k + 1] - LR[k]) * t),
             std::exp2(LO[k] + (LO[k + 1] - LO[k]) * t) };
}

// ----------------------------------------------------------------------------------------------------------------
// Small helpers
// ----------------------------------------------------------------------------------------------------------------
struct Rng
{
    uint32_t s = 0x9E3779B9u;
    explicit Rng(uint32_t seed = 0x9E3779B9u) : s(seed ? seed : 1u) {}
    float next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return (float)(s >> 8) * (1.0f / 8388608.0f) - 1.0f; }   // -1..1
    float uni() { return 0.5f * next() + 0.5f; }
};

// sin(pi/2 x) for x in 0..1 (polynomial, < 1e-5 error): no transcendental calls in the sample loop.
inline float sinQ(float x)
{
    const float x2 = x * x;
    return x * (1.5707963f - x2 * (0.6459640f - x2 * (0.0796926f - 0.0046817f * x2)));
}

inline float satR(float x)
{
    x = std::clamp(x, -3.0f, 3.0f);
    return x * (27.0f + x * x) / (27.0f + 9.0f * x * x);
}

// Linear below th, then rounds off to a ceiling of 1 (the loop's safety and the output's).
inline float softLimit(float x, float th)
{
    const float a = std::fabs(x);
    if (a <= th) return x;
    const float k = 1.0f - th;
    const float y = th + k * satR((a - th) / k);
    return x < 0.0f ? -y : y;
}

struct BqC { float b0 = 1.0f, b1 = 0.0f, b2 = 0.0f, a1 = 0.0f, a2 = 0.0f; };
struct Bq
{
    float z1 = 0.0f, z2 = 0.0f;
    float run(float x, const BqC& c)
    {
        const float y = c.b0 * x + z1;
        z1 = c.b1 * x - c.a1 * y + z2;
        z2 = c.b2 * x - c.a2 * y;
        return y;
    }
};
inline BqC bqLowpass(float f, float q, float fs)
{
    f = std::clamp(f, 10.0f, 0.45f * fs);
    const float w = 2.0f * kPi * f / fs, c = std::cos(w), al = std::sin(w) / (2.0f * q), a0 = 1.0f + al;
    BqC r; r.b0 = 0.5f * (1.0f - c) / a0; r.b1 = (1.0f - c) / a0; r.b2 = r.b0; r.a1 = -2.0f * c / a0; r.a2 = (1.0f - al) / a0;
    return r;
}
inline BqC bqHighpass(float f, float q, float fs)
{
    f = std::clamp(f, 10.0f, 0.45f * fs);
    const float w = 2.0f * kPi * f / fs, c = std::cos(w), al = std::sin(w) / (2.0f * q), a0 = 1.0f + al;
    BqC r; r.b0 = 0.5f * (1.0f + c) / a0; r.b1 = -(1.0f + c) / a0; r.b2 = r.b0; r.a1 = -2.0f * c / a0; r.a2 = (1.0f - al) / a0;
    return r;
}

struct SmoothRnd
{
    float a = 0.0f, b = 0.0f, ph = 1.0f, inc = 0.0f;
    float step(Rng& r, float lenMin, float lenMax, float rate)
    {
        ph += inc;
        if (ph >= 1.0f)
        {
            ph = std::min(ph - 1.0f, 0.999f);
            a = b; b = r.next();
            inc = 1.0f / (std::max(0.001f, lenMin + (lenMax - lenMin) * r.uni()) * rate);
        }
        const float t = ph;
        return a + (b - a) * t * t * (3.0f - 2.0f * t);
    }
    void reset() { a = b = 0.0f; ph = 1.0f; inc = 0.0f; }
};

struct QuadOsc
{
    float c = 1.0f, s = 0.0f, k1 = 1.0f, k2 = 0.0f;
    void setHz(float hz, float fs) { const float w = 2.0f * kPi * std::min(hz, 0.45f * fs) / fs; k1 = std::cos(w); k2 = std::sin(w); }
    void run()
    {
        const float nc = c * k1 - s * k2, ns = c * k2 + s * k1;
        const float g = 1.5f - 0.5f * (nc * nc + ns * ns);
        c = nc * g; s = ns * g;
    }
};

// 4-point Hermite read of buf at (w - d), d >= 3 samples (never touches index w).
inline float hermite(const float* buf, int w, float d)
{
    const float p = (float)w - d;
    const float fl = std::floor(p);
    const int i = (int)fl;
    const float f = p - fl;
    const float xm = buf[(i - 1) & kMask], x0 = buf[i & kMask], x1 = buf[(i + 1) & kMask], x2 = buf[(i + 2) & kMask];
    const float c1 = 0.5f * (x1 - xm);
    const float c2 = xm - 2.5f * x0 + 2.0f * x1 - 0.5f * x2;
    const float c3 = 0.5f * (x2 - xm) + 1.5f * (x0 - x1);
    return ((c3 * f + c2) * f + c1) * f + x0;
}

// Hilbert pair (Niemitalo's two 4-section allpass chains in z^-2): I = chain A delayed one sample, Q = chain B. Q leads I
// by 90 degrees; up-shift = I cos + Q sin, down-shift = I cos - Q sin.
struct Hilbert
{
    static constexpr int N = 4;
    float ax[N] = {}, ay[N] = {}, bx[N] = {}, by[N] = {};          // delayed in / out per section (z^-2: two taps)
    float ax2[N] = {}, ay2[N] = {}, bx2[N] = {}, by2[N] = {};
    float aLast = 0.0f;
    static const float* ca() { static const float c[N] = { 0.6923878f * 0.6923878f, 0.9360654323f * 0.9360654323f, 0.9882295227f * 0.9882295227f, 0.9987488453f * 0.9987488453f }; return c; }
    static const float* cb() { static const float c[N] = { 0.4021921162f * 0.4021921162f, 0.8561710882f * 0.8561710882f, 0.9722909546f * 0.9722909546f, 0.9952884791f * 0.9952884791f }; return c; }
    void run(float x, float& I, float& Q)
    {
        float a = x, b = x;
        for (int k = 0; k < N; ++k)
        {
            const float ya = ca()[k] * (a + ay2[k]) - ax2[k];      // (c - z^-2) / (1 - c z^-2)
            ax2[k] = ax[k]; ax[k] = a; ay2[k] = ay[k]; ay[k] = ya; a = ya;
            const float yb = cb()[k] * (b + by2[k]) - bx2[k];
            bx2[k] = bx[k]; bx[k] = b; by2[k] = by[k]; by[k] = yb; b = yb;
        }
        I = aLast; aLast = a;
        Q = b;
    }
    void reset() { *this = Hilbert{}; }
};

// ----------------------------------------------------------------------------------------------------------------
// Settings for one block (host rate). Knobs are 0..127 pedal values, after ramping / expression.
// ----------------------------------------------------------------------------------------------------------------
struct Settings
{
    float level = 100, time = 77, mix = 40, feedback = 50, offset = 0, balance = 48, filter = 64;
    double timeSecOverride = 0.0;                    // > 0: tap tempo / MPC tempo sets the delay time (buffer seconds)
    int modCtrl = 1;                                 // 0 SYNC, 1 OFF, 2 FREE
    int modType = 0;                                 // 0 VIB, 1 TREM, 2 FREQ
    bool modAlt = false;                             // MOD TYPE dip: chorus / ramp-down tremolo / shift down
    float modDepth = 64, modRate = 50;
    int sequence = 1;                                // 0 RUN, 1 OFF, 2 ENV
    float seqRate = 70;                              // 0..127 in eight ranges (x16 .. 1/8)
    int octType = 1;                                 // 0 DOWN, 1 BOTH, 2 UP
    bool skip = true;                                // REST / SKIP: skip muted voices (default) or rest on them
    bool fadeSmooth = true;                          // FADE TYPE dip: smooth (default) / instant steps
    bool feedOutside = false;                        // FEED TYPE dip: octave outside the loop
    bool miso = false, spread = false, trails = false, dryKill = false;
    bool freeze = false, half = false, engage = true;
    // BENT page
    bool bend = false;
    float bClock = 0, bRot = 0, bSlip = 0, bWarp = 0, bSag = 0, bCrush = 0;
    int bPatch = 0;                                  // 0 Stock, 1 Cross, 2 Inverted
};

// ----------------------------------------------------------------------------------------------------------------
// Engine
// ----------------------------------------------------------------------------------------------------------------
class Engine
{
public:
    Engine() : bufStore_((size_t)2 * kBuf, 0.0f)
    {
        buf_[0] = bufStore_.data();
        buf_[1] = bufStore_.data() + kBuf;
    }

    void prepare(float fs)
    {
        fs_ = fs > 1000.0f ? std::min(fs, 120000.0f) : 48000.0f;
        halfKey_ = -1;
        reset();
    }

    void reset()
    {
        w_ = 0;
        written_ = 0;
        for (Ch& c : ch_) c.resetState();
        engageG_ = s_.engage ? 1.0f : 0.0f;
        inG_ = s_.engage ? 1.0f : 0.0f;
        wetG_ = dryG_ = 0.0f;
        snapMix_ = true;
        dF_ = dFt_ = 0.0f; cR_ = cRt_ = cO_ = cOt_ = 0.0f;
        snapTimes_ = true;
        for (int i = 0; i < 4; ++i) g_[i] = gt_[i] = 0.0f;
        snapGains_ = true;
        freezeG_ = 1.0f; freezeLen_ = 0;
        seqStep_ = 0; seqPhase_ = 0.0; seqHeld_ = 0;
        envFast_ = envSlow_ = 0.0f; envOpen_ = false; envHold_ = 0; envArmed_ = true;
        lfoPh_ = 0.0;
        halfPhase_ = 0; hx_[0] = hx_[1] = 0.0f; hw_[0] = hw_[1] = hw1_[0] = hw1_[1] = 0.0f;
        brng_ = Rng(0xB0BB1E5u);
        warpRnd_.reset(); warpNow_ = 0.0f; slipT_ = slipNow_ = 0.0f; slipWait_ = 0;
        rotLeft_ = 0; rotWait_ = 0; clockHold_[0] = clockHold_[1] = 0.0f; clockN_ = 0;
        shiftOsc_ = QuadOsc{};
    }

    void set(const Settings& s) { s_ = s; }

    // For tests and the skin
    float forwardDelaySamples() const { return dF_; }
    float reverseChunkSamples() const { return cR_; }
    float octaveChunkSamples() const { return cO_; }
    float timeSamplesNow() const { return tNow_; }
    int seqStep() const { return seqStep_; }
    int seqVoiceNow() const { return seqVoice_; }
    float sampleRateNow() const { return fs_; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        int i = 0;
        while (i < n)
        {
            const int m = std::min(kCtl, n - i);
            control();
            for (int k = 0; k < m; ++k, ++i)
            {
                const float xl = inL[i], xr = inR[i];
                float wl, wr;
                if (!half_)
                {
                    halfPhase_ = 0;
                    tick(xl, xr, wl, wr);
                    hw1_[0] = wl; hw1_[1] = wr;
                    hw_[0] = wl; hw_[1] = wr;
                }
                else
                {
                    // half speed: one tick per two samples, the 2-tap average in, linear interpolation out
                    if (halfPhase_ == 0)
                    {
                        const float il = 0.5f * (hx_[0] + xl), ir = 0.5f * (hx_[1] + xr);
                        hw1_[0] = hw_[0]; hw1_[1] = hw_[1];
                        tick(il, ir, hw_[0], hw_[1]);
                        wl = 0.5f * (hw1_[0] + hw_[0]); wr = 0.5f * (hw1_[1] + hw_[1]);
                        halfPhase_ = 1;
                    }
                    else { wl = hw_[0]; wr = hw_[1]; halfPhase_ = 0; }
                }
                hx_[0] = xl; hx_[1] = xr;
                // dry / wet, bypass (smoothed, snapping so that bypass and MIX 0 are the input bit for bit)
                dryG_ += (dryT_ - dryG_) * mixA_;
                wetG_ += (wetT_ - wetG_) * mixA_;
                if (std::fabs(dryT_ - dryG_) < 1e-6f) dryG_ = dryT_;
                if (std::fabs(wetT_ - wetG_) < 1e-6f) wetG_ = wetT_;
                if (snapMix_) { dryG_ = dryT_; wetG_ = wetT_; }
                float ol = xl * dryG_, or_ = xr * dryG_;
                if (wetG_ != 0.0f) { ol += wl * wetG_; or_ += wr * wetG_; }
                if (dryG_ == 1.0f && wetG_ == 0.0f) { ol = xl; or_ = xr; }
                outL[i] = ol; outR[i] = or_;
            }
            snapMix_ = false;
        }
    }

private:
    struct Rev { float d[2] = { kMargin, kMargin }; float ph[2] = { 0.0f, 0.5f }; bool init = false; };
    struct Ch
    {
        Rev rev[3];                                  // 0 reverse (x1), 1 octave up (x2), 2 octave down (x0.5)
        Bq filt, filtO;
        float fbDc = 0.0f;
        float vib[kVibBuf];
        int vw = 0;
        Hilbert hil;
        float trSm = 1.0f;
        float lpUp = 0.0f;
        void resetState()
        {
            for (Rev& r : rev) r = Rev{};
            // the second head of each voice starts halfway
            filt = Bq{}; filtO = Bq{}; fbDc = 0.0f; vw = 0; hil.reset(); trSm = 1.0f; lpUp = 0.0f;
            std::memset(vib, 0, sizeof vib);
        }
    };

    // ---- reverse voice: two heads, sin^2 crossfade, speed s, window W output ticks ------------------------------------
    float revTick(const float* buf, Rev& r, float W, float s, bool read, int w)
    {
        float out = 0.0f;
        if (!r.init) { r.init = true; r.ph[0] = 0.0f; r.ph[1] = 0.5f; r.d[0] = kMargin; r.d[1] = kMargin + (1.0f + s) * 0.5f * W; }
        const float inc = 1.0f / std::max(8.0f, W);
        const float maxD = (float)std::min(written_ - 4, kBuf - 16);
        for (int h = 0; h < 2; ++h)
        {
            r.ph[h] += inc;
            if (r.ph[h] >= 1.0f) { r.ph[h] -= std::floor(r.ph[h]); r.d[h] = kMargin; }
            else r.d[h] += 1.0f + s;
            if (!read) continue;
            const float p = r.ph[h];
            const float x = 2.0f * std::min(p, 1.0f - p);
            const float sn = sinQ(x);
            const float wgt = sn * sn;
            if (wgt < 1e-6f) continue;
            const float d = r.d[h];
            if (d > maxD) continue;                  // nothing recorded that far back yet
            out += wgt * hermite(buf, w, d);
        }
        return out;
    }

    // ---- control rate -----------------------------------------------------------------------------------------------
    void control()
    {
        const Settings& s = s_;
        const bool b = s.bend;
        half_ = s.half;
        const float fsb = half_ ? 0.5f * fs_ : fs_;
        if (halfKey_ != (half_ ? 1 : 0))
        {
            halfKey_ = half_ ? 1 : 0;
            mixA_ = 1.0f - std::exp(-1.0f / (0.010f * fs_));
            tA_ = 1.0f - std::exp(-1.0f / (0.060f * fsb));
            dcA_ = 1.0f - std::exp(-2.0f * kPi * 12.0f / fsb);
            envFA_ = 1.0f - std::exp(-1.0f / (0.004f * fsb));
            envRA_ = 1.0f - std::exp(-1.0f / (0.060f * fsb));
            envSA_ = 1.0f - std::exp(-1.0f / (0.300f * fsb));
            trA_ = 1.0f - std::exp(-1.0f / (0.0015f * fsb));
            filtKey_ = -1.0f;
        }
        // ---- time (in buffer samples at the full rate: half speed keeps the count, so it doubles in seconds)
        double tsec = s.timeSecOverride > 0.0 ? std::clamp(s.timeSecOverride, (double)kMinTimeSec, (double)kMaxTimeSec)
                                              : (double)timeSec(s.time);
        float T = (float)(tsec * fs_);
        if (b && s.bWarp > 0.0f)
        {
            const float a = n127(s.bWarp);
            warpNow_ = warpRnd_.step(brng_, 0.25f, 1.6f, fs_ / (float)kCtl);
            T *= 1.0f + 0.05f * a * warpNow_ + 0.004f * a * (brng_.next());
        }
        if (b && s.bSlip > 0.0f) slipStep(n127(s.bSlip));
        else { slipT_ = 0.0f; }
        tNow_ = T;
        const float maxT = (float)(kBuf - 64);
        const Mults mu = offsetMults(s.offset);
        dFt_ = std::clamp(T * mu.f + (b ? slipNow_ * T : 0.0f), 8.0f, std::min(maxT, kMaxTimeSec * fs_ * 1.02f));
        const float cMaxR = maxT * 0.5f, cMaxUp = maxT * 2.0f / 3.0f, cMaxDown = maxT * 0.5f / 1.5f;
        cRt_ = std::clamp(T * mu.r, 32.0f, cMaxR);
        const float cMaxO = s.octType == 2 ? cMaxUp : cMaxDown;
        cOt_ = std::clamp(T * mu.o, 32.0f, cMaxO);
        if (snapTimes_) { dF_ = dFt_; cR_ = cRt_; cO_ = cOt_; snapTimes_ = false; }

        // ---- voice levels: BALANCE, the sequencer's step, the octave type
        const Levels lv = balanceLevels(s.balance);
        float bal[4];
        bal[vFwd] = lv.f; bal[vRev] = lv.r;
        if (s.octType == 2) { bal[vOctUp] = lv.o; bal[vOctDown] = 0.0f; }
        else if (s.octType == 0) { bal[vOctUp] = 0.0f; bal[vOctDown] = lv.o; }
        else { bal[vOctUp] = 0.7071f * lv.o; bal[vOctDown] = 0.7071f * lv.o; }
        float tg[4] = { bal[0], bal[1], bal[2], bal[3] };
        const float balNorm2 = lv.f * lv.f + lv.r * lv.r + lv.o * lv.o;
        wetNorm_ = 1.0f / std::max(1.0f, std::sqrt(balNorm2));
        seqOn_ = s.sequence != 1;
        seqVoice_ = -1;
        if (seqOn_)
        {
            static const int kSeq[3][4] = { { vFwd, vOctDown, vOctDown, vRev },    // OCT TYPE DOWN
                                            { vFwd, vOctUp, vOctDown, vRev },      // BOTH
                                            { vFwd, vOctUp, vOctUp, vRev } };      // UP
            const int* sq = kSeq[std::clamp(s.octType, 0, 2)];
            const float stepLv[4] = { lv.f, lv.r, lv.o, lv.o };                   // a sequenced octave step plays at full level
            auto mutedV = [&](int v) { return stepLv[v] < 0.04f; };
            int st = seqStep_ & 3;
            if (s.skip)
            {
                int tries = 0;
                while (mutedV(sq[st]) && tries < 4) { st = (st + 1) & 3; ++tries; }
                if (tries >= 4) st = -1;
                else seqStep_ = st + (seqStep_ & ~3);
            }
            if (st >= 0) seqVoice_ = sq[st];
            for (int v = 0; v < 4; ++v) tg[v] = (v == seqVoice_) ? stepLv[v] : 0.0f;
        }
        for (int v = 0; v < 4; ++v) gt_[v] = tg[v];
        if (snapGains_) { for (int v = 0; v < 4; ++v) g_[v] = gt_[v]; snapGains_ = false; }
        // step smoothing: instant (a couple of ms) or a smooth fade of a quarter of the step
        {
            const double stepTicks = std::max(8.0, (double)T / (double)seqRateMult(seqRateIdx(s.seqRate)));
            const float tau = seqOn_ ? (s.fadeSmooth ? std::clamp((float)stepTicks * 0.25f / fsb, 0.005f, 0.12f) : 0.002f) : 0.012f;
            gSm_ = 1.0f - std::exp(-1.0f / (tau * fsb));
            seqPeriodTicks_ = stepTicks * (double)(fsb / fs_);
        }
        float loopSum = gt_[vFwd] + gt_[vRev] + (s.feedOutside ? 0.0f : gt_[vOctUp] + gt_[vOctDown]);
        fbDiv_ = 1.0f / std::max(1.0f, loopSum);

        // ---- feedback, mix, level
        fbG_ = fbGain(s.feedback);
        limTh_ = 0.8f;
        fbPol_ = 1.0f;
        if (b)
        {
            if (s.bSag > 0.0f) { const float a = n127(s.bSag); fbG_ *= 1.0f + 0.12f * a; limTh_ = 0.8f - 0.55f * a; }
            if (s.bPatch == 2) fbPol_ = -1.0f;
        }
        const float m = n127(s.mix);
        const float lg = levelGain(s.level);
        float dryT = (m <= 0.0f ? 1.0f : m >= 1.0f ? 0.0f : sinQ(1.0f - m)) * lg;
        float wetT = (m <= 0.0f ? 0.0f : m >= 1.0f ? 1.0f : sinQ(m)) * lg;
        if (s.dryKill) dryT = 0.0f;
        if (!s.engage) { dryT = 1.0f; if (!s.trails) wetT = 0.0f; }     // bypass: the input, bit for bit (trails keep the wet)
        dryT_ = dryT; wetT_ = wetT;
        inGT_ = s.engage ? 1.0f : 0.0f;
        fbGT_ = (s.engage || s.trails) ? 1.0f : 0.0f;
        inA_ = 1.0f - std::exp(-1.0f / (0.012f * fs_));
        freezeT_ = s.freeze ? 0.0f : 1.0f;
        const bool wasFrozen = freezing_;
        freezing_ = s.freeze;
        if (freezing_ && !wasFrozen) freezeLen_ = std::clamp((int)std::lround(dFt_), 64, kBuf / 2);
        // ---- FILTER on the echoes (flat in the middle)
        {
            const float f = n127(s.filter);
            if (f != filtKey_)
            {
                filtKey_ = f;
                if (f < 0.47f) { filtMode_ = 1; filtC_ = bqLowpass(18000.0f * std::pow(200.0f / 18000.0f, (0.47f - f) / 0.47f), 0.707f, fsb); }
                else if (f > 0.53f) { filtMode_ = 2; filtC_ = bqHighpass(20.0f * std::pow(2500.0f / 20.0f, (f - 0.53f) / 0.47f), 0.707f, fsb); }
                else filtMode_ = 0;
            }
        }
        // ---- modulation
        modOn_ = s.modCtrl != 1 && s.modDepth > 0.0f;
        modType_ = s.modType;
        modAlt_ = s.modAlt;
        depthN_ = modDepthN(s.modDepth);
        double hz;
        if (s.modCtrl == 0) hz = (double)modRateMult(s.modRate) * (double)fs_ / (double)std::max(32.0f, T);
        else hz = (double)modRateHz(s.modRate);
        hz = std::min(hz, 1500.0);
        lfoInc_ = hz / (double)fsb;
        if (modOn_ && modType_ == 2)
        {
            const float shiftHz = (float)std::min(hz, 900.0);
            shiftOsc_.setHz(shiftHz, fsb);
        }
        // ---- sequencer's ENV detector keeps running even when the sequencer is off (cheap)
        // ---- BENT
        clockN_ = (b && s.bClock > 0.0f) ? 1 + (int)(11.0f * n127(s.bClock)) : 1;
        rotP_ = (b && s.bRot > 0.0f) ? n127(s.bRot) : 0.0f;
        crushL_ = (b && s.bCrush > 0.0f) ? std::exp2(std::round(15.0f - 11.0f * n127(s.bCrush))) : 0.0f;
        patch_ = b ? s.bPatch : 0;
        bendOn_ = b;
    }

    void slipStep(float a)
    {
        const float blocksPerSec = fs_ / (float)kCtl;
        if (slipWait_ > 0) --slipWait_;
        else
        {
            slipT_ = brng_.next() * 0.12f * a;
            slipWait_ = (int)((0.35f + (2.2f - 1.8f * a) * brng_.uni()) * blocksPerSec);
        }
        slipNow_ += (slipT_ - slipNow_) * (1.0f - std::exp(-1.0f / (0.18f * blocksPerSec)));
    }

    // ---- one tick (one buffer sample, both channels) ------------------------------------------------------------------
    void tick(float inl, float inr, float& wetL, float& wetR)
    {
        const Settings& s = s_;
        // smooth the times and gains
        dF_ += (dFt_ - dF_) * tA_; cR_ += (cRt_ - cR_) * tA_; cO_ += (cOt_ - cO_) * tA_;
        for (int v = 0; v < 4; ++v) g_[v] += (gt_[v] - g_[v]) * gSm_;
        inG_ += (inGT_ - inG_) * inA_;
        fbG2_ += (fbGT_ - fbG2_) * inA_;
        freezeG_ += (freezeT_ - freezeG_) * inA_;
        if (inGT_ == 0.0f && inG_ < 1e-5f) inG_ = 0.0f;
        if (fbGT_ == 0.0f && fbG2_ < 1e-5f) fbG2_ = 0.0f;
        if (freezeT_ == 1.0f && freezeG_ > 0.99999f) freezeG_ = 1.0f;
        if (freezeT_ == 0.0f && freezeG_ < 1e-5f) freezeG_ = 0.0f;

        float xin[2] = { inl, inr };
        if (s.miso) xin[0] = xin[1] = 0.5f * (inl + inr);
        // ENV detector on the input: a new note = a rising edge through a hysteresis gate (or a sharp jump over the slow level)
        {
            const float a = std::fabs(0.5f * (xin[0] + xin[1]));
            envFast_ += (a - envFast_) * (a > envFast_ ? envFA_ : envRA_);
            envSlow_ += (a - envSlow_) * envSA_;
            if (envHold_ > 0) --envHold_;
            const int hold = (int)(0.08f * fs_ * (half_ ? 0.5f : 1.0f));
            if (envFast_ < 1.4f * envSlow_ + 0.01f) envArmed_ = true;
            if (!envOpen_)
            {
                if (envFast_ > 0.02f && envHold_ == 0) { envOpen_ = true; envHold_ = hold; envTrig_ = true; envArmed_ = false; }
            }
            else
            {
                if (envFast_ < 0.008f) envOpen_ = false;
                else if (envArmed_ && envFast_ > 2.8f * envSlow_ + 0.03f && envHold_ == 0) { envHold_ = hold; envTrig_ = true; envArmed_ = false; }
            }
        }
        // sequencer clock
        if (seqOn_)
        {
            if (s.sequence == 0)
            {
                seqPhase_ += 1.0 / std::max(8.0, seqPeriodTicks_);
                if (seqPhase_ >= 1.0) { seqPhase_ -= std::floor(seqPhase_); ++seqStep_; }
            }
            else if (envTrig_) ++seqStep_;
        }
        envTrig_ = false;
        lfoPh_ += lfoInc_;
        if (lfoPh_ >= 1.0) lfoPh_ -= std::floor(lfoPh_);
        shiftOsc_.run();

        // the three voices, per channel
        float vF[2], vR[2], vOu[2], vOd[2];
        for (int c = 0; c < 2; ++c)
        {
            Ch& h = ch_[c];
            const float* buf = buf_[c];
            vF[c] = (g_[vFwd] > 1e-4f || gt_[vFwd] > 0.0f) ? readFwd(buf, dF_) : 0.0f;
            vR[c] = revTick(buf, h.rev[0], cR_, 1.0f, g_[vRev] > 1e-4f || gt_[vRev] > 0.0f, w_);
            const float ou = revTick(buf, h.rev[1], cO_ * 0.5f, 2.0f, g_[vOctUp] > 1e-4f || gt_[vOctUp] > 0.0f, w_);
            vOd[c] = revTick(buf, h.rev[2], cO_ * 2.0f, 0.5f, g_[vOctDown] > 1e-4f || gt_[vOctDown] > 0.0f, w_);
            vOu[c] = ou;
            if (g_[vOctUp] > 1e-4f) { h.lpUp += (ou - h.lpUp) * 0.55f; vOu[c] = h.lpUp; }   // tame the 2x read's fold-back
        }
        // SPREAD: forward hard left, reverse hard right (the octave voice stays on its own side)
        if (s.spread)
        {
            const float f = 0.5f * (vF[0] + vF[1]), r = 0.5f * (vR[0] + vR[1]);
            vF[0] = f; vF[1] = 0.0f; vR[0] = 0.0f; vR[1] = r;
        }
        float fbPart[2], inPart[2], out[2];
        for (int c = 0; c < 2; ++c)
        {
            Ch& h = ch_[c];
            const float octs = g_[vOctUp] * vOu[c] + g_[vOctDown] * vOd[c];
            float loopIn = g_[vFwd] * vF[c] + g_[vRev] * vR[c];
            float outer = 0.0f;
            if (s.feedOutside) outer = octs; else loopIn += octs;
            float y = loopIn;
            if (filtMode_ != 0) y = h.filt.run(loopIn, filtC_);
            if (s.feedOutside && filtMode_ != 0) outer = h.filtO.run(outer, filtC_);
            if (modOn_) y = modulate(h, c, y);
            if (crushL_ > 0.0f) y = std::floor(y * crushL_ + 0.5f) / crushL_;
            float fb = y * fbG_ * fbDiv_ * fbPol_;
            h.fbDc += (fb - h.fbDc) * dcA_;
            fbPart[c] = softLimit(fb - h.fbDc, limTh_) * fbG2_;
            inPart[c] = inG_ * xin[c];
            out[c] = (y + outer) * wetNorm_;
        }
        // the write (PATCH bend: the loop crosses over to the other side)
        float wr[2];
        for (int c = 0; c < 2; ++c) wr[c] = inPart[c] + fbPart[patch_ == 1 ? 1 - c : c];
        if (bendOn_)
        {
            for (int c = 0; c < 2; ++c)
            {
                if (clockN_ > 1) { if ((clockCount_ % (unsigned)clockN_) == 0) clockHold_[c] = wr[c]; wr[c] = clockHold_[c]; }
                if (rotP_ > 0.0f && rotLeft_ > 0) wr[c] = rotHold_[c];
            }
            ++clockCount_;
            if (rotLeft_ > 0) --rotLeft_;
            else if (rotP_ > 0.0f)
            {
                const float tr = half_ ? 0.5f : 1.0f;
                if (rotWait_ > 0) --rotWait_;
                else
                {
                    rotLeft_ = 1 + (int)((0.004f + 0.05f * brng_.uni() * rotP_) * fs_ * tr);
                    rotWait_ = (int)((0.05f + (1.8f - 1.7f * rotP_) * brng_.uni()) * fs_ * tr);
                    const bool stuck = brng_.next() > 0.0f;                        // stuck on a sample, or silent
                    rotHold_[0] = stuck ? wr[0] : 0.0f; rotHold_[1] = stuck ? wr[1] : 0.0f;
                }
            }
        }
        if (freezeG_ < 1.0f)
            for (int c = 0; c < 2; ++c)
            {
                const float cp = (written_ > freezeLen_) ? buf_[c][(w_ - freezeLen_) & kMask] : 0.0f;
                wr[c] = freezeG_ * wr[c] + (1.0f - freezeG_) * cp;
            }
        buf_[0][w_] = wr[0]; buf_[1][w_] = wr[1];
        w_ = (w_ + 1) & kMask;
        if (written_ < kBuf) ++written_;
        wetL = softLimit(out[0], 0.9f);
        wetR = softLimit(out[1], 0.9f);
    }

    float readFwd(const float* buf, float d) const
    {
        if (d > (float)(written_ - 4)) return 0.0f;
        return hermite(buf, w_, std::max(3.0f, d));
    }

    // vibrato / chorus / tremolo / frequency shifter on one channel
    float modulate(Ch& h, int c, float x)
    {
        const float ph0 = (float)lfoPh_;
        float ph = ph0 + (c == 1 ? 0.25f : 0.0f);
        ph -= std::floor(ph);
        const float tri = ph < 0.5f ? 4.0f * ph - 1.0f : 3.0f - 4.0f * ph;      // -1..1
        const float dN = depthN_;
        switch (modType_)
        {
            case 0:
            {
                // sine from the triangle (sinQ is a quarter wave: sin(pi/2 t) for the -1..1 triangle t)
                const float t = tri;
                const float sine = t >= 0.0f ? sinQ(t) : -sinQ(-t);
                const float baseMs = modAlt_ ? 12.0f : 7.0f, devMs = (modAlt_ ? 5.0f : 6.0f) * dN * dN;
                const float fsb = half_ ? 0.5f * fs_ : fs_;
                float d = (baseMs + devMs * sine) * 0.001f * fsb;
                d = std::clamp(d, 2.0f, (float)(kVibBuf - 4));
                h.vib[h.vw] = x;
                const float p = (float)h.vw - d;
                const float fl = std::floor(p);
                const int i0 = (int)fl;
                const float fr = p - fl;
                const float v = h.vib[i0 & kVibMask] * (1.0f - fr) + h.vib[(i0 + 1) & kVibMask] * fr;
                h.vw = (h.vw + 1) & kVibMask;
                return modAlt_ ? 0.5f * (x + v) : v;
            }
            case 1:
            {
                float g;
                if (!modAlt_) g = ph < 0.5f ? 1.0f : 1.0f - dN;                  // square
                else g = 1.0f - dN * ph;                                          // ramp down: full at the start, then decays
                h.trSm += (g - h.trSm) * trA_;
                return x * h.trSm;
            }
            default:
            {
                float I, Q;
                h.hil.run(x, I, Q);
                const float cs = shiftOsc_.c, sn2 = shiftOsc_.s;
                const float shifted = modAlt_ ? (I * cs - Q * sn2) : (I * cs + Q * sn2);
                return (1.0f - dN) * I + dN * shifted;                           // I = x, delayed by one sample
            }
        }
    }

    float fs_ = 48000.0f;
    Settings s_;
    std::vector<float> bufStore_;
    float* buf_[2] = { nullptr, nullptr };
    Ch ch_[2];
    int w_ = 0, written_ = 0;
    bool half_ = false;
    int halfKey_ = -1, halfPhase_ = 0;
    float hx_[2] = { 0, 0 }, hw_[2] = { 0, 0 }, hw1_[2] = { 0, 0 };
    // time and gains
    float tNow_ = 0.0f;
    float dF_ = 0, dFt_ = 0, cR_ = 0, cRt_ = 0, cO_ = 0, cOt_ = 0;
    bool snapTimes_ = true, snapGains_ = true, snapMix_ = true;
    float g_[4] = {}, gt_[4] = {};
    float tA_ = 0.001f, gSm_ = 0.001f, mixA_ = 0.001f, inA_ = 0.001f, dcA_ = 0.001f;
    float wetNorm_ = 1.0f, fbDiv_ = 1.0f, fbG_ = 0.0f, limTh_ = 0.8f, fbPol_ = 1.0f;
    float dryG_ = 0.0f, wetG_ = 0.0f, dryT_ = 1.0f, wetT_ = 0.0f;
    float engageG_ = 1.0f, inG_ = 1.0f, inGT_ = 1.0f, fbG2_ = 1.0f, fbGT_ = 1.0f;
    float freezeG_ = 1.0f, freezeT_ = 1.0f;
    bool freezing_ = false;
    int freezeLen_ = 0;
    // filter
    BqC filtC_;
    int filtMode_ = 0;
    float filtKey_ = -1.0f;
    // modulation
    bool modOn_ = false, modAlt_ = false;
    int modType_ = 0;
    float depthN_ = 0.0f, trA_ = 0.01f;
    double lfoPh_ = 0.0, lfoInc_ = 0.0;
    QuadOsc shiftOsc_;
    // sequencer
    bool seqOn_ = false;
    int seqStep_ = 0, seqVoice_ = -1, seqHeld_ = 0;
    double seqPhase_ = 0.0, seqPeriodTicks_ = 48000.0;
    float envFast_ = 0.0f, envSlow_ = 0.0f, envFA_ = 0.1f, envRA_ = 0.001f, envSA_ = 0.0001f;
    bool envOpen_ = false, envTrig_ = false, envArmed_ = true;
    int envHold_ = 0;
    // BENT
    bool bendOn_ = false;
    Rng brng_{ 0xB0BB1E5u };
    SmoothRnd warpRnd_;
    float warpNow_ = 0.0f, slipT_ = 0.0f, slipNow_ = 0.0f;
    int slipWait_ = 0;
    int rotLeft_ = 0, rotWait_ = 0;
    float rotHold_[2] = {}, rotP_ = 0.0f, clockHold_[2] = {}, crushL_ = 0.0f;
    int clockN_ = 1, patch_ = 0;
    unsigned clockCount_ = 0;
};

// ----------------------------------------------------------------------------------------------------------------
// Ramping (BOUNCE) and expression: moves the knobs whose left-bank dip switches are on, over the range SWEEP picks.
// RAMPING WAVEFORM (hidden): triangle, square, sine, random, smooth random, blended between neighbours.
// ----------------------------------------------------------------------------------------------------------------
class Ramper
{
public:
    void trigger() { rampPos_ = 0.0; phase_ = 0.0; }
    void reset() { phase_ = 0.0; rampPos_ = 0.0; rnd_ = Rng(0x5EEDu); rA_ = rB_ = 0.0f; lastCell_ = -1; }

    // wave position 0..1 for the bounce at phase ph (0..1), blended by the waveform knob
    float wave(float ph, float knob)
    {
        const float x = std::clamp(knob, 0.0f, 127.0f) / 127.0f * 4.0f;           // 0 tri, 1 square, 2 sine, 3 random, 4 smooth rnd
        const int k = std::min(3, (int)x);
        const float t = x - (float)k;
        return shape(k, ph) * (1.0f - t) + shape(k + 1, ph) * t;
    }
    float shape(int k, float ph)
    {
        const float tri = ph < 0.5f ? 2.0f * ph : 2.0f - 2.0f * ph;
        switch (k)
        {
            case 0: return tri;
            case 1: return ph < 0.5f ? 0.0f : 1.0f;
            case 2: { const float t = tri; const float s = sinQ(t); return s * s; }
            case 3: stepRnd(ph, 8); return rB_;
            default: { stepRnd(ph, 8); const float f = ph * 8.0f - std::floor(ph * 8.0f); return rA_ + (rB_ - rA_) * f * f * (3.0f - 2.0f * f); }
        }
    }

    float advance(double dt, float rampKnob, float waveKnob, bool bounce, bool running)
    {
        const double half = rampSec(rampKnob);
        if (!bounce)
        {
            if (running && rampPos_ < 1.0) rampPos_ = std::min(1.0, rampPos_ + dt / half);
            return (float)rampPos_;
        }
        if (running)
        {
            phase_ += dt / (2.0 * half);
            phase_ -= std::floor(phase_);
        }
        return wave((float)phase_, waveKnob);
    }

    static float apply(float knob, float w, bool sweepTop, bool rise)
    {
        const float lo = sweepTop ? knob : 0.0f, hi = sweepTop ? 127.0f : knob;
        return rise ? lo + (hi - lo) * w : hi - (hi - lo) * w;
    }

private:
    void stepRnd(float ph, int cells)
    {
        const int cell = (int)(ph * (float)cells);
        if (cell != lastCell_) { lastCell_ = cell; rA_ = rB_; rB_ = rnd_.uni(); }
    }
    double phase_ = 0.0, rampPos_ = 0.0;
    Rng rnd_{ 0x5EEDu };
    float rA_ = 0.0f, rB_ = 0.0f;
    int lastCell_ = -1;
};

}  // namespace bsz
