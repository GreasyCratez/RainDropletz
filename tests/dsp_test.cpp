// dsp_test.cpp - measuring tests for RainDropletz's engine (rd_engine.h). Exit code 0 = all passed.
//
// SPDX-License-Identifier: MIT

#include "rd_engine.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <memory>
#include <vector>

static int g_fail = 0;
#define CHECK(cond, ...) do { if (!(cond)) { std::printf("FAIL: "); std::printf(__VA_ARGS__); std::printf("\n"); ++g_fail; } \
                              else { std::printf("ok:   "); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static const float kFs = 48000.0f;

struct Stereo { std::vector<float> l, r; };

// A test signal: plucked tones and noise bursts, different on L and R.
static Stereo signal(int n, unsigned seed = 1)
{
    Stereo s{ std::vector<float>((size_t)n), std::vector<float>((size_t)n) };
    rd::Rng r; r.s = seed * 2654435761u + 7;
    for (int i = 0; i < n; ++i)
    {
        const int k = i % 12000;
        const float env = std::exp(-(float)k / 2500.0f);
        const float f = 220.0f * (1.0f + (float)((i / 12000) % 4) * 0.25f);
        s.l[(size_t)i] = 0.5f * env * std::sin(2.0f * rd::kPi * f * (float)i / kFs) + (k < 400 ? 0.2f * r.bi() : 0.0f);
        s.r[(size_t)i] = 0.5f * env * std::sin(2.0f * rd::kPi * f * 1.01f * (float)i / kFs) + (k < 400 ? 0.2f * r.bi() : 0.0f);
    }
    return s;
}

static Stereo render(const rd::Settings& st, const Stereo& in, int block = 128)
{
    auto e = std::make_unique<rd::Engine>();
    e->prepare(kFs);
    e->set(st);
    const int n = (int)in.l.size();
    Stereo out{ std::vector<float>((size_t)n), std::vector<float>((size_t)n) };
    for (int i = 0; i < n; i += block)
    {
        const int m = std::min(block, n - i);
        e->process(in.l.data() + i, in.r.data() + i, out.l.data() + i, out.r.data() + i, m);
    }
    return out;
}

static bool identical(const Stereo& a, const Stereo& b)
{
    for (size_t i = 0; i < a.l.size(); ++i)
        if (a.l[i] != b.l[i] || a.r[i] != b.r[i]) return false;
    return true;
}

static float peakAbs(const std::vector<float>& v, size_t from = 0, size_t to = (size_t)-1)
{
    float p = 0.0f;
    for (size_t i = from; i < std::min(to, v.size()); ++i) p = std::max(p, std::fabs(v[i]));
    return p;
}

static float rms(const std::vector<float>& v, size_t from, size_t to)
{
    double s = 0.0;
    for (size_t i = from; i < to; ++i) s += (double)v[i] * v[i];
    return (float)std::sqrt(s / (double)(to - from));
}

static rd::Settings wetOnly()
{
    rd::Settings s;
    s.mix = 1.0f; s.killDry = true; s.feedback = 0.0f; s.spread = false; s.lofi = true; s.ctl2 = 0.0f;   // no LFO wobble
    return s;
}

int main()
{
    const int n = (int)(kFs * 4.0f);
    const Stereo in = signal(n);

    // 1. Bend down = the stock pedal, bit for bit, whatever the bend knobs say (each algorithm)
    for (int algo = 0; algo < 3; ++algo)
    {
        rd::Settings a; a.algo = algo; a.feedback = 0.6f; a.postFb = 0.4f; a.mix = 0.6f;
        rd::Settings b = a;
        b.bStarve = 0.8f; b.bSplash = 0.9f; b.bDrip = 1.0f; b.bPuddle = 0.7f; b.bTear = 0.6f; b.bFlood = 1.0f; b.bRam = 2;
        CHECK(identical(render(a, in), render(b, in)), "algo %d: Bend down is bit-identical with any bend settings", algo);
        rd::Settings c = b; c.bend = true;
        CHECK(!identical(render(a, in), render(c, in)), "algo %d: Bend up changes the sound", algo);
    }

    // 2. Mix 0: the dry path is untouched (analog dry: out == in exactly)
    {
        rd::Settings s; s.mix = 0.0f;
        const Stereo o = render(s, in);
        CHECK(identical(o, in), "Mix 0 passes the input untouched");
    }

    // 3. Echo timing: an impulse comes back after TIME (L), and later on R with Spread on
    {
        Stereo imp{ std::vector<float>((size_t)n, 0.0f), std::vector<float>((size_t)n, 0.0f) };
        imp.l[100] = imp.r[100] = 1.0f;
        for (float ms : { 50.0f, 380.0f, 690.0f })
        {
            rd::Settings s = wetOnly(); s.timeMs = ms;
            const Stereo o = render(s, imp);
            size_t at = 0; float best = 0.0f;
            for (size_t i = 0; i < o.l.size(); ++i) if (std::fabs(o.l[i]) > best) { best = std::fabs(o.l[i]); at = i; }
            const float got = (float)(at - 100) * 1000.0f / kFs;
            CHECK(std::fabs(got - ms) < 0.5f, "TIME %.0f ms: first echo at %.2f ms", (double)ms, (double)got);
        }
        rd::Settings s = wetOnly(); s.timeMs = 300.0f; s.spread = true;
        const Stereo o = render(s, imp);
        size_t al = 0, ar = 0; float bl = 0, br = 0;
        for (size_t i = 0; i < o.l.size(); ++i)
        {
            if (std::fabs(o.l[i]) > bl) { bl = std::fabs(o.l[i]); al = i; }
            if (std::fabs(o.r[i]) > br) { br = std::fabs(o.r[i]); ar = i; }
        }
        CHECK(ar > al + (size_t)(0.02f * kFs), "Spread: R echo %.1f ms after L", (double)((float)(ar - al) * 1000.0f / kFs));
    }

    // 4. Feedback: repeats decay at about the feedback ratio
    {
        Stereo imp{ std::vector<float>((size_t)n, 0.0f), std::vector<float>((size_t)n, 0.0f) };
        imp.l[100] = imp.r[100] = 0.5f;
        rd::Settings s = wetOnly(); s.timeMs = 200.0f; s.feedback = 0.5f; s.lowPass = 1.0f;
        const Stereo o = render(s, imp);
        const int T = (int)(0.2f * kFs);
        const float e1 = peakAbs(o.l, 100 + T - 200, 100 + T + 200), e2 = peakAbs(o.l, 100 + 2 * T - 200, 100 + 2 * T + 200);
        const float r = e2 / e1;
        CHECK(r > 0.35f && r < 0.6f, "Feedback 50 %%: second repeat / first = %.3f", (double)r);
    }

    // 5. Lo-fi above 700 ms (and only with the dip on)
    {
        rd::Settings s = wetOnly(); s.timeMs = 950.0f; s.feedback = 0.3f;
        rd::Settings t = s; t.lofi = false;
        const Stereo a = render(s, in), b = render(t, in);
        CHECK(!identical(a, b), "Lo-Fi dip changes repeats at 950 ms");
        rd::Settings u = s; u.timeMs = 500.0f; rd::Settings v = u; v.lofi = false;
        CHECK(identical(render(u, in), render(v, in)), "Lo-Fi dip does nothing below 700 ms");
    }

    // 6. Pitch delay: a 440 Hz tone comes back at 880 Hz (+12 st, amount 100 %)
    {
        Stereo sine{ std::vector<float>((size_t)n), std::vector<float>((size_t)n) };
        for (int i = 0; i < n; ++i) sine.l[(size_t)i] = sine.r[(size_t)i] = 0.4f * std::sin(2.0f * rd::kPi * 440.0f * (float)i / kFs);
        for (float st : { 12.0f, 7.0f, -12.0f })
        {
            rd::Settings s = wetOnly(); s.algo = rdp::kAlgoPitch; s.timeMs = 100.0f; s.ctl1 = (st + 12.0f) / 24.0f; s.ctl2 = 1.0f;
            s.lowPass = 1.0f;
            const Stereo o = render(s, sine);
            // zero crossings over 1 s (after the shifter has settled)
            int zc = 0;
            for (size_t i = (size_t)kFs + 1; i < (size_t)(2 * kFs); ++i) if ((o.l[i - 1] < 0.0f) != (o.l[i] < 0.0f)) ++zc;
            const float hz = zc / 2.0f, want = 440.0f * std::exp2(st / 12.0f);
            CHECK(std::fabs(hz - want) < want * 0.02f, "Pitch %+.0f st: %.1f Hz (want %.1f)", (double)st, (double)hz, (double)want);
        }
    }

    // 7. Reverb: a long tail after the input stops, longer with more decay
    {
        Stereo burst{ std::vector<float>((size_t)n, 0.0f), std::vector<float>((size_t)n, 0.0f) };
        rd::Rng r;
        for (int i = 0; i < 4800; ++i) burst.l[(size_t)i] = burst.r[(size_t)i] = 0.4f * r.bi();
        rd::Settings s = wetOnly(); s.algo = rdp::kAlgoVerb; s.timeMs = 120.0f; s.ctl2 = 1.0f;
        s.ctl1 = 0.2f; const float shortT = rms(render(s, burst).l, (size_t)(1.5f * kFs), (size_t)(2.0f * kFs));
        s.ctl1 = 0.8f; const Stereo lo = render(s, burst);
        const float longT = rms(lo.l, (size_t)(1.5f * kFs), (size_t)(2.0f * kFs));
        CHECK(longT > 4.0f * shortT && longT > 1e-3f, "Reverb decay: tail at 1.5 s %.4f (long) vs %.5f (short)", (double)longT, (double)shortT);
        CHECK(peakAbs(lo.l) < 1.5f, "Reverb level sane: peak %.3f", (double)peakAbs(lo.l));
    }

    // 8. Bypass: without tails the repeats stop; with tails they ring on
    {
        Stereo burst{ std::vector<float>((size_t)n, 0.0f), std::vector<float>((size_t)n, 0.0f) };
        for (int i = 0; i < 2400; ++i) burst.l[(size_t)i] = burst.r[(size_t)i] = 0.4f * std::sin(0.05f * (float)i);
        auto e = std::make_unique<rd::Engine>();
        for (int tails = 0; tails < 2; ++tails)
        {
            e->prepare(kFs);
            rd::Settings s; s.mix = 0.5f; s.feedback = 0.7f; s.timeMs = 250.0f; s.tails = tails != 0;
            std::vector<float> ol((size_t)n), orr((size_t)n);
            for (int i = 0; i < n; i += 128)
            {
                s.on = i < (int)(0.3f * kFs);
                e->set(s);
                e->process(burst.l.data() + i, burst.r.data() + i, ol.data() + i, orr.data() + i, std::min(128, n - i));
            }
            const float after = peakAbs(ol, (size_t)(0.6f * kFs), (size_t)(1.5f * kFs));
            if (tails) CHECK(after > 0.02f, "Tails on: repeats ring on after bypass (peak %.3f)", (double)after);
            else CHECK(after < 1e-4f, "Tails off: bypass is silent after the fade (peak %.6f)", (double)after);
        }
    }

    // 9. Torture: everything up, all three algorithms, bends on: finite and bounded
    for (int algo = 0; algo < 3; ++algo)
    {
        rd::Settings s; s.algo = algo; s.feedback = 1.0f; s.postFb = 1.0f; s.mix = 1.0f; s.effGain = 1.0f; s.dirt = true;
        s.diffuse = true; s.pingPong = true; s.ctl1 = 1.0f; s.ctl2 = 1.0f; s.bend = true; s.bFlood = 1.0f; s.bPuddle = 1.0f;
        s.bStarve = 1.0f; s.bSplash = 1.0f; s.bDrip = 1.0f; s.bTear = 1.0f; s.bRam = 1;
        const Stereo o = render(s, in, 37);
        bool finite = true;
        for (size_t i = 0; i < o.l.size(); ++i) if (!std::isfinite(o.l[i]) || !std::isfinite(o.r[i])) finite = false;
        const float pk = std::max(peakAbs(o.l), peakAbs(o.r));
        CHECK(finite && pk < 6.0f, "algo %d torture: finite, peak %.2f", algo, (double)pk);
    }

    // 10. Odd block sizes give the same result as 128 (control rate is block-independent)
    {
        rd::Settings s; s.feedback = 0.5f; s.mix = 0.5f;
        CHECK(identical(render(s, in, 128), render(s, in, 33)), "block size 33 == block size 128");
    }

    // 11. CPU (desktop): x realtime per algorithm, bends on
    for (int algo = 0; algo < 3; ++algo)
    {
        rd::Settings s; s.algo = algo; s.feedback = 0.5f; s.postFb = 0.3f; s.diffuse = true; s.bend = true; s.bPuddle = 0.5f;
        s.bDrip = 0.5f; s.bTear = 0.5f;
        const auto t0 = std::chrono::steady_clock::now();
        const Stereo o = render(s, in);
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("info: algo %d renders 4 s in %.1f ms (%.0fx realtime, out %.3f)\n", algo, sec * 1000.0, 4.0 / sec, (double)o.l[100]);
    }

    std::printf(g_fail ? "\n%d FAILED\n" : "\nall passed\n", g_fail);
    return g_fail ? 1 : 0;
}
