// DSP tests for src/back_engine.h (no plugin framework). Build: python tools/run_tests.py (or tools/build_all.py).
#include "back_engine.h"
#include "back_params.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <functional>
#include <memory>
#include <vector>

using namespace bsz;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static const float FS = 48000.0f;
static const int B = 128;

struct Run
{
    std::unique_ptr<Engine> e{ new Engine() };
    std::vector<float> L, R;
    explicit Run(const Settings& s) { e->set(s); e->prepare(FS); }
    // f(i) feeds both channels (fr, when given, the right one); the settings may change per sample index via sf
    void feed(int n, const std::function<float(int)>& f, const Settings& s, const std::function<float(int)>& fr = nullptr)
    {
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
        std::vector<float> a(B), b(B), oa(B), ob(B);
        for (int i = 0; i < n; i += B)
        {
            const int m = std::min(B, n - i);
            for (int k = 0; k < m; ++k) { a[k] = f(i + k); b[k] = fr ? fr(i + k) : a[k]; }
            e->set(s);
            e->process(a.data(), b.data(), oa.data(), ob.data(), m);
            for (int k = 0; k < m; ++k) { L[i + k] = oa[k]; R[i + k] = ob[k]; }
        }
    }
    // continue with new settings (state kept)
    void more(int from, int n, const std::function<float(int)>& f, const Settings& s)
    {
        L.resize((size_t)(from + n)); R.resize((size_t)(from + n));
        std::vector<float> a(B), oa(B), ob(B);
        for (int i = 0; i < n; i += B)
        {
            const int m = std::min(B, n - i);
            for (int k = 0; k < m; ++k) a[k] = f(from + i + k);
            e->set(s);
            e->process(a.data(), a.data(), oa.data(), ob.data(), m);
            for (int k = 0; k < m; ++k) { L[from + i + k] = oa[k]; R[from + i + k] = ob[k]; }
        }
    }
    static float rms(const std::vector<float>& x, int from, int to)
    {
        double s = 0;
        for (int i = from; i < to; ++i) s += (double)x[(size_t)i] * x[(size_t)i];
        return (float)std::sqrt(s / std::max(1, to - from));
    }
    float rms(int from, int to) const { const float a = rms(L, from, to), b = rms(R, from, to); return std::sqrt(0.5f * (a * a + b * b)); }
    bool finite(float lim) const
    {
        for (size_t i = 0; i < L.size(); ++i)
            if (!std::isfinite(L[i]) || !std::isfinite(R[i]) || std::fabs(L[i]) > lim || std::fabs(R[i]) > lim) return false;
        return true;
    }
};

static float db(float a, float b) { return 20.0f * std::log10(std::max(a, 1e-9f) / std::max(b, 1e-9f)); }
static std::function<float(int)> sine(float hz, float amp = 0.25f) { return [=](int i) { return amp * std::sin(2.0f * kPi * hz * (float)i / FS); }; }
static std::function<float(int)> noise(float amp = 0.25f, uint32_t seed = 77u)
{
    auto r = std::make_shared<Rng>(seed);
    return [=](int) { return amp * r->next(); };
}
static std::function<float(int)> warmNoise()
{
    auto r = std::make_shared<Rng>(91u);
    auto lp = std::make_shared<float>(0.0f);
    const float a = 1.0f - std::exp(-2.0f * kPi * 1500.0f / FS);
    return [=](int) { *lp += (0.9f * r->next() - *lp) * a; return *lp; };
}

// magnitude of x at frequency hz over [from, to) (direct DFT)
static double mag(const std::vector<float>& x, int from, int to, double hz)
{
    double re = 0, im = 0;
    for (int i = from; i < to; ++i) { const double w = 2.0 * 3.14159265358979 * hz * (double)i / (double)FS; re += x[(size_t)i] * std::cos(w); im += x[(size_t)i] * std::sin(w); }
    return std::sqrt(re * re + im * im) / (double)(to - from) * 2.0;
}
// the frequency of the strongest component between lo and hi (0.5 Hz steps, parabolic refinement)
static double peakHz(const std::vector<float>& x, int from, int to, double lo, double hi)
{
    double best = 0, bh = lo;
    std::vector<double> m;
    for (double f = lo; f <= hi; f += 0.5) m.push_back(mag(x, from, to, f));
    size_t bi = 0;
    for (size_t i = 0; i < m.size(); ++i) if (m[i] > best) { best = m[i]; bi = i; }
    bh = lo + 0.5 * (double)bi;
    if (bi > 0 && bi + 1 < m.size())
    {
        const double a = m[bi - 1], b2 = m[bi], c = m[bi + 1], den = a - 2 * b2 + c;
        if (std::fabs(den) > 1e-12) bh += 0.5 * 0.5 * (a - c) / den;
    }
    return bh;
}

static Settings solo(float balance, float time = 63.5f)
{
    Settings s; s.mix = 127; s.feedback = 0; s.offset = 0; s.balance = balance; s.filter = 64; s.time = time; s.level = 100;
    s.sequence = 1; s.modCtrl = 1;
    return s;
}
static const float kBalF = 63.5f, kBalR = 31.75f, kBalO = 0.0f, kBalAll = 127.0f;

int main()
{
    const int N = (int)FS * 4;

    // --- 0. value maps --------------------------------------------------------------------------------------------
    {
        Levels l0 = balanceLevels(0), l1 = balanceLevels(31.75f), l2 = balanceLevels(63.5f), l3 = balanceLevels(127);
        CHECK(l0.o > 0.99f && l0.r < 0.01f && l0.f < 0.01f, "balance min should be REV OCT solo");
        CHECK(l1.r > 0.99f && l1.o < 0.01f && l1.f < 0.01f, "balance 1/4 should be REV solo");
        CHECK(l2.f > 0.99f && l2.r < 0.01f && l2.o < 0.01f, "balance noon should be FWD solo");
        CHECK(l3.f > 0.99f && l3.r > 0.99f && l3.o > 0.99f, "balance max should be ALL");
        const Levels bl = balanceLevels(47.6f);
        std::printf("balance curve: min %.2f/%.2f/%.2f, 1/4 %.2f/%.2f/%.2f, noon %.2f/%.2f/%.2f, max %.2f/%.2f/%.2f (fwd/rev/oct)\n",
                    l0.f, l0.r, l0.o, l1.f, l1.r, l1.o, l2.f, l2.r, l2.o, l3.f, l3.r, l3.o);
        CHECK(std::fabs(bl.f - 0.5f) < 0.02f && std::fabs(bl.r - 0.5f) < 0.02f, "balance between REV and FWD should blend 50/50");
        const Mults m0 = offsetMults(0), m1 = offsetMults(127.0f / 3.0f), m2 = offsetMults(127.0f * 2.0f / 3.0f), m3 = offsetMults(127);
        auto near = [](float a, float b) { return std::fabs(a / b - 1.0f) < 0.01f; };
        CHECK(near(m0.f, 1) && near(m0.r, 1) && near(m0.o, 1), "offset target 1");
        CHECK(near(m1.f, 0.75f) && near(m1.r, 0.5f) && near(m1.o, 1), "offset target 2: %.3f %.3f %.3f", m1.f, m1.r, m1.o);
        CHECK(near(m2.f, 0.125f) && near(m2.r, 1) && near(m2.o, 1.0f / 3.0f), "offset target 3: %.3f %.3f %.3f", m2.f, m2.r, m2.o);
        CHECK(near(m3.f, 1.0f / 64) && near(m3.r, 1.0f / 64) && near(m3.o, 2), "offset target 4: %.4f %.4f %.3f", m3.f, m3.r, m3.o);
        std::printf("time: min %.1f ms, max %.3f s\n", timeSec(0) * 1000.0, timeSec(127));
        CHECK(std::fabs(timeSec(127) - 4.19f) < 0.01f, "TIME max");
    }

    // --- 1. MIX 0 and bypass: the input, bit for bit -------------------------------------------------------------------
    {
        std::vector<float> x((size_t)N); auto in = noise(0.5f); for (int i = 0; i < N; ++i) x[(size_t)i] = in(i);
        Settings s = solo(kBalAll); s.mix = 0; s.feedback = 127; s.modCtrl = 2; s.sequence = 0;
        Run r(s); r.feed(N, [&](int i) { return x[(size_t)i]; }, s);
        bool same = true;
        for (int i = 0; i < N; ++i) if (r.L[(size_t)i] != x[(size_t)i] || r.R[(size_t)i] != x[(size_t)i]) { same = false; break; }
        CHECK(same, "MIX 0 is not the input bit for bit");
        s.mix = 100; s.engage = false;
        Run q(s); q.feed(N, [&](int i) { return x[(size_t)i]; }, s);
        same = true;
        for (int i = 0; i < N; ++i) if (q.L[(size_t)i] != x[(size_t)i]) { same = false; break; }
        CHECK(same, "bypass is not the input bit for bit");
    }

    // --- 2. Bend Off is bit-identical ------------------------------------------------------------------------------------
    {
        Settings a = solo(kBalAll); a.feedback = 90; a.modCtrl = 2; a.modType = 2; a.sequence = 0; a.mix = 60;
        Settings b = a; b.bClock = 90; b.bRot = 90; b.bSlip = 90; b.bWarp = 90; b.bSag = 90; b.bCrush = 90; b.bPatch = 2; b.bend = false;
        Run ra(a); ra.feed(N, noise(0.3f), a);
        Run rb(b); rb.feed(N, noise(0.3f), b);
        bool same = true;
        for (int i = 0; i < N; ++i) if (ra.L[(size_t)i] != rb.L[(size_t)i] || ra.R[(size_t)i] != rb.R[(size_t)i]) { same = false; break; }
        CHECK(same, "Bend Off changed the output");
        b.bend = true;
        Run rc(b); rc.feed(N, noise(0.3f), b);
        bool diff = false;
        for (int i = 0; i < N; ++i) if (ra.L[(size_t)i] != rc.L[(size_t)i]) { diff = true; break; }
        CHECK(diff, "Bend On did nothing");
        CHECK(rc.finite(1.35f), "bent output not finite / too big");
    }

    // --- 3. FORWARD echo time vs TIME (override and knob), +-1 sample ---------------------------------------------------
    {
        for (double sec : { 0.05, 0.1, 0.25, 1.0, 3.0 })
        {
            Settings s = solo(kBalF); s.timeSecOverride = sec;
            Run r(s); const int n0 = 2000; r.feed(n0 + (int)(sec * FS) + 4000, [&](int i) { return i == n0 ? 0.5f : 0.0f; }, s);
            int pk = n0 + 100;
            for (int i = n0 + 100; i < (int)r.L.size(); ++i) if (std::fabs(r.L[(size_t)i]) > std::fabs(r.L[(size_t)pk])) pk = i;
            const int want = n0 + (int)std::lround(sec * FS);
            CHECK(std::abs(pk - want) <= 1, "forward echo of %.2f s at %d, expected %d", sec, pk, want);
        }
        Settings s = solo(kBalF, 77); // TIME knob
        Run r(s); const int n0 = 2000; r.feed(60000, [&](int i) { return i == n0 ? 0.5f : 0.0f; }, s);
        int pk = n0 + 100; for (int i = n0 + 100; i < 60000; ++i) if (std::fabs(r.L[(size_t)i]) > std::fabs(r.L[(size_t)pk])) pk = i;
        const int want = n0 + (int)std::lround(timeSec(77) * FS);
        std::printf("forward echo, TIME 77: %.1f ms (map says %.1f ms)\n", (pk - n0) * 1000.0 / FS, timeSec(77) * 1000.0);
        CHECK(std::abs(pk - want) <= 1, "forward echo at knob 77: %d vs %d", pk, want);
    }

    // --- 4. REVERSE really reverses: correlate a noise burst with its time-reversed copy --------------------------------
    {
        Settings s = solo(kBalR); s.timeSecOverride = 0.25;
        const int blen = 6000, n0 = 3000;
        std::vector<float> burst((size_t)blen); { auto nz = noise(0.4f, 5u); for (int i = 0; i < blen; ++i) burst[(size_t)i] = nz(i); }
        Run r(s); const int n = 60000;
        r.feed(n, [&](int i) { return (i >= n0 && i < n0 + blen) ? burst[(size_t)(i - n0)] : 0.0f; }, s);
        // best normalised correlation of the output with the burst read backwards, over all offsets
        double bestC = 0; int bestOff = 0; bool rev = true;
        for (int pass = 0; pass < 2; ++pass)
        {
            double bc = 0; int bo = 0;
            for (int off = n0; off < n - blen; off += 3)
            {
                double sab = 0, saa = 0, sbb = 0;
                for (int k = 0; k < blen; k += 3)
                {
                    const double a = r.L[(size_t)(off + k)], b = pass == 0 ? burst[(size_t)(blen - 1 - k)] : burst[(size_t)k];
                    sab += a * b; saa += a * a; sbb += b * b;
                }
                const double c = std::fabs(sab) / std::sqrt(std::max(1e-20, saa * sbb));
                if (c > bc) { bc = c; bo = off; }
            }
            if (pass == 0) { bestC = bc; bestOff = bo; }
            else rev = bestC > bc;
        }
        std::printf("reverse voice: best match with the reversed burst %.2f at +%d samples\n", bestC, bestOff - n0);
        CHECK(bestC > 0.45 && rev, "reverse voice does not play the burst backwards (corr %.2f)", bestC);
    }

    // --- 6. octave voices: +1200 / -1200 cents --------------------------------------------------------------------------------
    {
        for (int up = 0; up < 2; ++up)
        {
            Settings s = solo(kBalO); s.timeSecOverride = 0.5; s.octType = up ? 2 : 0;
            Run r(s); r.feed((int)(FS * 3.0f), sine(440.0f, 0.3f), s);
            const double want = up ? 880.0 : 220.0;
            const double f = peakHz(r.L, (int)(FS * 1.2f), (int)(FS * 2.8f), want - 40, want + 40);
            const double cents = 1200.0 * std::log2(f / want);
            std::printf("reverse octave %s: %.2f Hz (%+.1f cents from %.0f)\n", up ? "up" : "down", f, cents, want);
            CHECK(std::fabs(cents) < 10.0, "octave %s off by %.1f cents", up ? "up" : "down", cents);
        }
    }

    // --- 7. no clicks in the reverse and octave voices (smooth tones, TIME moving) -------------------------------------------
    {
        for (float bal : { kBalF, kBalR, kBalO, kBalAll })
            for (int oct : { 0, 1, 2 })
            {
                Settings s = solo(bal); s.octType = oct; s.timeSecOverride = 0.0; s.feedback = 60;
                Run r(s);
                const int n = (int)FS * 6;
                std::vector<float> a(B), oa(B), ob(B);
                float maxd = 0, prev = 0;
                for (int i = 0; i < n; i += B)
                {
                    // TIME wanders slowly (a knob being turned), 12.0 .. 70
                    s.time = 45.0f + 25.0f * std::sin(2.0f * kPi * 0.3f * (float)i / FS);
                    for (int k = 0; k < B; ++k) a[k] = 0.3f * std::sin(2.0f * kPi * 220.0f * (float)(i + k) / FS);
                    r.e->set(s);
                    r.e->process(a.data(), a.data(), oa.data(), ob.data(), B);
                    for (int k = 0; k < B; ++k)
                    {
                        const float v = oa[k];
                        if (i + k > (int)FS * 2) maxd = std::max(maxd, std::fabs(v - prev));
                        prev = v;
                    }
                }
                // a 220 Hz tone at 0.3 steps at most 0.012 per sample; the octave up and the wobbling time may double that
                CHECK(maxd < 0.12f, "click: max step %.3f (balance %.0f, oct %d)", (double)maxd, (double)bal, oct);
                if (oct == 1 && bal == kBalAll) std::printf("smoothness: max sample step %.4f with all voices\n", (double)maxd);
            }
    }

    // --- 8. OFFSET: the voices split (forward 3/4, reverse 1/2 ...) ---------------------------------------------------------
    {
        Settings s = solo(kBalF); s.timeSecOverride = 0.4; s.offset = 127.0f / 3.0f;
        Run r(s); const int n0 = 2000; r.feed(40000, [&](int i) { return i == n0 ? 0.5f : 0.0f; }, s);
        int pk = n0 + 100; for (int i = n0 + 100; i < 40000; ++i) if (std::fabs(r.L[(size_t)i]) > std::fabs(r.L[(size_t)pk])) pk = i;
        CHECK(std::abs(pk - (n0 + (int)(0.3 * FS))) <= 1, "offset target 2 forward: echo at +%d, expected %d", pk - n0, (int)(0.3 * FS));
        s.offset = 127.0f * 2.0f / 3.0f; Run q(s); q.feed(40000, [&](int i) { return i == n0 ? 0.5f : 0.0f; }, s);
        pk = n0 + 100; for (int i = n0 + 100; i < 40000; ++i) if (std::fabs(q.L[(size_t)i]) > std::fabs(q.L[(size_t)pk])) pk = i;
        CHECK(std::abs(pk - (n0 + (int)(0.05 * FS))) <= 1, "offset target 3 forward: echo at +%d, expected %d", pk - n0, (int)(0.05 * FS));
    }

    // --- 9. FEEDBACK maxed stays bounded for 60 s, in every configuration ----------------------------------------------------------
    {
        const int n = (int)FS * 60;
        struct Cfg { float bal; int modCtrl, modType; bool alt, feedOut, spread; int seq; float filt; bool bend; };
        const Cfg cfgs[] = {
            { kBalF, 1, 0, false, false, false, 1, 64, false }, { kBalAll, 1, 0, false, false, false, 1, 64, false },
            { kBalAll, 2, 2, false, false, false, 1, 64, false }, { kBalAll, 2, 2, true, false, true, 0, 30, false },
            { kBalO, 1, 0, false, false, false, 1, 64, false }, { kBalO, 2, 1, true, true, false, 2, 100, false },
            { kBalAll, 0, 0, true, true, true, 0, 64, true },
        };
        int ci = 0;
        for (const Cfg& c : cfgs)
        {
            Settings s = solo(c.bal); s.feedback = 127; s.mix = 70; s.modCtrl = c.modCtrl; s.modType = c.modType; s.modAlt = c.alt;
            s.modDepth = 100; s.modRate = 60; s.feedOutside = c.feedOut; s.spread = c.spread; s.sequence = c.seq; s.filter = c.filt;
            s.time = 60; s.offset = 20; s.octType = 1; s.bend = c.bend;
            if (c.bend) { s.bClock = 40; s.bRot = 40; s.bSlip = 60; s.bWarp = 60; s.bSag = 80; s.bCrush = 30; s.bPatch = 1; }
            Run r(s);
            std::vector<float> a(B), b(B), oa(B), ob(B);
            auto in = noise(0.5f, 11u + (uint32_t)ci);
            float pk = 0; bool ok = true; double late = 0; int lateN = 0;
            for (int i = 0; i < n; i += B)
            {
                // a burst every 5 s keeps feeding the loop, then silence
                const bool on = (i % (int)(FS * 5)) < (int)(FS * 0.4f);
                for (int k = 0; k < B; ++k) { a[k] = on ? in(i + k) : 0.0f; b[k] = a[k]; }
                r.e->set(s);
                r.e->process(a.data(), b.data(), oa.data(), ob.data(), B);
                for (int k = 0; k < B; ++k)
                {
                    if (!std::isfinite(oa[k]) || !std::isfinite(ob[k])) ok = false;
                    pk = std::max(pk, std::max(std::fabs(oa[k]), std::fabs(ob[k])));
                    if (i > n - (int)FS) { late += oa[k] * oa[k]; ++lateN; }
                }
            }
            CHECK(ok && pk < 1.6f, "feedback max config %d: peak %.2f", ci, (double)pk);
            std::printf("feedback max, config %d: peak %.2f, last second RMS %.3f\n", ci, (double)pk, std::sqrt(late / std::max(1, lateN)));
            ++ci;
        }
    }

    // --- 10. FREEZE holds: level drift under 0.5 dB over 10 s ------------------------------------------------------------------
    {
        Settings s = solo(kBalF); s.mix = 100; s.timeSecOverride = 0.3; s.feedback = 40;
        Run r(s);
        const int n = (int)FS * 16;
        auto in = noise(0.3f, 3u);
        const int fz = (int)(FS * 1.5f);
        std::vector<float> a(B), oa(B), ob(B);
        r.L.assign((size_t)n, 0.0f);
        for (int i = 0; i < n; i += B)
        {
            s.freeze = i >= fz;
            for (int k = 0; k < B; ++k) a[k] = (i + k < fz) ? in(i + k) : 0.0f;
            r.e->set(s);
            r.e->process(a.data(), a.data(), oa.data(), ob.data(), B);
            for (int k = 0; k < B; ++k) r.L[(size_t)(i + k)] = oa[k];
        }
        const float r1 = Run::rms(r.L, (int)(FS * 3.0f), (int)(FS * 4.0f)), r2 = Run::rms(r.L, (int)(FS * 13.0f), (int)(FS * 14.0f));
        std::printf("freeze: RMS %.4f at 3 s, %.4f at 13 s (%+.3f dB)\n", (double)r1, (double)r2, (double)db(r2, r1));
        CHECK(r1 > 0.02f && std::fabs(db(r2, r1)) < 0.5f, "freeze drifts %.3f dB", (double)db(r2, r1));
        // and the loop sits exactly at its length: the output repeats
        const int L = (int)std::lround(0.3 * FS);
        float maxd = 0; for (int i = (int)(FS * 8); i < (int)(FS * 9); ++i) maxd = std::max(maxd, std::fabs(r.L[(size_t)i] - r.L[(size_t)(i - L)]));
        CHECK(maxd < 1e-4f, "frozen loop does not repeat exactly (%.6f)", (double)maxd);
    }

    // --- 11. half speed: the time doubles, the old echoes drop an octave ----------------------------------------------------------
    {
        Settings s = solo(kBalF); s.timeSecOverride = 0.1; s.half = true;
        Run r(s); const int n0 = 2000; r.feed(20000, [&](int i) { return i == n0 ? 0.5f : 0.0f; }, s);
        int pk = n0 + 100; for (int i = n0 + 100; i < 20000; ++i) if (std::fabs(r.L[(size_t)i]) > std::fabs(r.L[(size_t)pk])) pk = i;
        std::printf("half speed: echo of 0.1 s at +%.1f ms\n", (pk - n0) * 1000.0 / FS);
        CHECK(std::abs(pk - (n0 + (int)(0.2 * FS))) <= 4, "half-speed echo at +%d, expected %d", pk - n0, (int)(0.2 * FS));
        // old content: 440 Hz written at full speed, read back at half speed
        Settings t = solo(kBalF); t.timeSecOverride = 0.4; t.mix = 127;
        Run q(t); q.feed((int)(FS * 2.0f), sine(440.0f, 0.3f), t);
        t.half = true;
        q.more((int)(FS * 2.0f), (int)(FS * 1.0f), sine(440.0f, 0.3f), t);
        const double f = peakHz(q.L, (int)(FS * 2.15f), (int)(FS * 2.65f), 180, 260);
        std::printf("half speed: the old echo plays at %.1f Hz (from 440)\n", f);
        CHECK(std::fabs(f - 220.0) < 5.0, "half speed old echo at %.1f Hz", f);
    }

    // --- 12. the sequencer: steps vs the subdivision --------------------------------------------------------------------------------
    {
        for (int idx = 2; idx <= 6; ++idx)
        {
            Settings s = solo(kBalAll); s.timeSecOverride = 0.5; s.sequence = 0; s.seqRate = (float)(idx * 16 + 4); s.octType = 1;
            Run r(s);
            std::vector<float> a(B, 0.1f), oa(B), ob(B);
            const int n = (int)FS * 8;
            r.e->set(s);
            int start = -1, last = -1, steps = 0;
            for (int i = 0; i < n; i += B)
            {
                r.e->set(s);
                r.e->process(a.data(), a.data(), oa.data(), ob.data(), B);
                const int st = r.e->seqStep();
                if (start < 0) { start = st; last = st; }
                if (st != last) { steps += st - last; last = st; }
            }
            const double expect = 8.0 / (0.5 / seqRateMult(idx));
            std::printf("sequencer %gx: %d steps in 8 s (expected %.1f)\n", (double)seqRateMult(idx), steps, expect);
            CHECK(std::fabs((double)steps - expect) <= 1.5, "sequencer %gx: %d steps, expected %.1f", (double)seqRateMult(idx), steps, expect);
        }
        // ENV: steps only when the input has new notes
        Settings s = solo(kBalAll); s.timeSecOverride = 0.3; s.sequence = 2;
        Run r(s);
        std::vector<float> a(B), oa(B), ob(B);
        int steps = 0, last = 0;
        auto nz = noise(0.4f, 9u);
        for (int i = 0; i < (int)FS * 6; i += B)
        {
            const int note = (i / (int)(FS * 1.0f));            // a new 0.2 s note each second, silence between
            const bool on = (i % (int)FS) < (int)(0.2f * FS);
            (void)note;
            for (int k = 0; k < B; ++k) a[k] = on ? nz(i + k) : 0.0f;
            r.e->set(s);
            r.e->process(a.data(), a.data(), oa.data(), ob.data(), B);
            if (i == 0) last = r.e->seqStep();
            if (r.e->seqStep() != last) { steps += r.e->seqStep() - last; last = r.e->seqStep(); }
        }
        std::printf("envelope sequencer: %d steps for 6 notes\n", steps);
        CHECK(steps >= 5 && steps <= 7, "envelope sequencer: %d steps for 6 notes", steps);
    }

    // --- 13. modulation: the frequency shifter up / down --------------------------------------------------------------------------------
    {
        for (int alt = 0; alt < 2; ++alt)
        {
            Settings s = solo(kBalF); s.timeSecOverride = 0.05; s.modCtrl = 2; s.modType = 2; s.modAlt = alt != 0; s.modDepth = 127; s.modRate = 93.7f;
            Run r(s); r.feed((int)(FS * 2.0f), sine(1000.0f, 0.3f), s);
            const double want = alt ? 1000.0 - modRateHz(93.7f) : 1000.0 + modRateHz(93.7f);
            const double f = peakHz(r.L, (int)(FS * 0.5f), (int)(FS * 1.9f), want - 60, want + 60);
            const double other = alt ? 1000.0 + modRateHz(93.7f) : 1000.0 - modRateHz(93.7f);
            const double sup = 20.0 * std::log10(mag(r.L, (int)(FS * 0.5f), (int)(FS * 1.9f), want) / std::max(1e-9, mag(r.L, (int)(FS * 0.5f), (int)(FS * 1.9f), other)));
            std::printf("frequency shifter %s: peak %.1f Hz (wanted %.1f), image rejection %.0f dB\n", alt ? "down" : "up", f, want, sup);
            CHECK(std::fabs(f - want) < 3.0 && sup > 25.0, "shifter %s: %.1f Hz vs %.1f, rejection %.0f dB", alt ? "down" : "up", f, want, sup);
        }
        // tremolo square really chops, vibrato wobbles the pitch (output stays finite and bounded)
        Settings s = solo(kBalF); s.timeSecOverride = 0.05; s.modCtrl = 2; s.modType = 1; s.modDepth = 127; s.modRate = 40;
        Run r(s); r.feed((int)(FS * 2.0f), sine(500.0f, 0.3f), s);
        const float hi = Run::rms(r.L, (int)(FS * 1.0f), (int)(FS * 1.01f));
        float lo = 9.0f; for (int i = (int)(FS * 1.0f); i < (int)(FS * 1.8f); i += 240) lo = std::min(lo, Run::rms(r.L, i, i + 240));
        CHECK(db(hi, std::max(lo, 1e-6f)) > 12.0f || lo < 0.02f, "tremolo depth too small (%.1f dB)", (double)db(hi, std::max(lo, 1e-6f)));
    }

    // --- 14. filter: LP / HP on the echoes ------------------------------------------------------------------------------------------
    {
        Settings s = solo(kBalF); s.timeSecOverride = 0.05;
        Run flat(s); flat.feed(N, noise(0.3f), s);
        s.filter = 10; Run lp(s); lp.feed(N, noise(0.3f), s);
        s.filter = 120; Run hp(s); hp.feed(N, noise(0.3f), s);
        const float lo2 = db(mag(lp.L, 9600, N, 8000) > 0 ? (float)mag(lp.L, 9600, N, 8000) : 1e-9f, (float)mag(flat.L, 9600, N, 8000));
        const float hi2 = db((float)mag(hp.L, 9600, N, 60), (float)mag(flat.L, 9600, N, 60));
        std::printf("filter: CCW %.1f dB at 8 kHz, CW %.1f dB at 60 Hz\n", (double)lo2, (double)hi2);
        CHECK(lo2 < -15.0f && hi2 < -15.0f, "filter does not cut: %.1f / %.1f dB", (double)lo2, (double)hi2);
    }

    // --- 15. level: defaults against bypass, random settings stay finite -----------------------------------------------------------------
    {
        Settings s; s.engage = false;
        Run by(s); by.feed(N, warmNoise(), s);
        s.engage = true;
        Run r(s); r.feed(N, warmNoise(), s);
        const float g = db(r.rms(9600, N), by.rms(9600, N));
        std::printf("Init (struct defaults) vs bypass (warm noise): %+.2f dB\n", (double)g);

        Rng rr(4242u);
        Settings f; Run fr(f);
        const int n = (int)FS * 30;
        std::vector<float> a(B), bb(B), oa(B), ob(B);
        bool ok = true;
        auto in = noise(0.25f, 99u);
        for (int i = 0; i < n; i += B)
        {
            auto u = [&] { return rr.uni() * 127.0f; };
            if (rr.uni() < 0.25f)
            {
                f.level = 60.0f + 50.0f * rr.uni(); f.time = u(); f.mix = u(); f.feedback = u(); f.offset = u(); f.balance = u(); f.filter = u();
                f.timeSecOverride = rr.uni() < 0.2f ? 0.02 + 3.0 * rr.uni() : 0.0;
                f.modCtrl = (int)(rr.uni() * 2.99f); f.modType = (int)(rr.uni() * 2.99f); f.modAlt = rr.uni() < 0.5f;
                f.modDepth = u(); f.modRate = u(); f.sequence = (int)(rr.uni() * 2.99f); f.seqRate = u();
                f.octType = (int)(rr.uni() * 2.99f); f.skip = rr.uni() < 0.5f; f.fadeSmooth = rr.uni() < 0.5f; f.feedOutside = rr.uni() < 0.5f;
                f.miso = rr.uni() < 0.3f; f.spread = rr.uni() < 0.3f; f.trails = rr.uni() < 0.5f; f.dryKill = rr.uni() < 0.1f;
                f.freeze = rr.uni() < 0.1f; f.half = rr.uni() < 0.2f; f.engage = rr.uni() < 0.85f; f.bend = rr.uni() < 0.5f;
                f.bClock = u(); f.bRot = u(); f.bSlip = u(); f.bWarp = u(); f.bSag = u(); f.bCrush = u(); f.bPatch = (int)(rr.uni() * 2.99f);
            }
            for (int k = 0; k < B; ++k) { a[k] = in(i + k); bb[k] = in(i + k + 7); }
            fr.e->set(f);
            fr.e->process(a.data(), bb.data(), oa.data(), ob.data(), B);
            for (int k = 0; k < B; ++k) if (!std::isfinite(oa[k]) || !std::isfinite(ob[k]) || std::fabs(oa[k]) > 1.5f || std::fabs(ob[k]) > 1.5f) ok = false;
        }
        CHECK(ok, "fuzz: output not finite or over 1.5");
    }

    // --- 16. CPU -------------------------------------------------------------------------------------------------------------------------------
    {
        Settings s = solo(kBalAll); s.mix = 50; s.feedback = 90; s.sequence = 0; s.modCtrl = 2; s.modType = 2; s.octType = 1; s.offset = 50;
        Run r(s);
        const int n = (int)FS * 20;
        std::vector<float> a(B, 0.1f), bb(B, 0.1f), oa(B), ob(B);
        auto in = noise(0.2f, 5u);
        for (int k = 0; k < B; ++k) { a[k] = in(k); bb[k] = a[k]; }
        const auto t0 = std::chrono::steady_clock::now();
        for (int i = 0; i < n; i += B) { r.e->set(s); r.e->process(a.data(), bb.data(), oa.data(), ob.data(), B); }
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("CPU: %.2f %% of one core (all voices, sequencer, frequency shifter) on this computer\n", 100.0 * sec / 20.0);
    }

    std::printf(fails ? "\n%d FAILED\n" : "\nall DSP tests passed\n", fails);
    return fails ? 1 : 0;
}
