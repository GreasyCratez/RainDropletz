// rd_engine.h - RainDropletz DSP: a Raindrops-style hybrid delay / pitch shifter / reverb.
//
// SPDX-License-Identifier: MIT (all DSP here is written for this project; Freeverb's public-domain comb / allpass
// lengths are used for the reverb)
//
// Signal flow (per channel, stereo in / out):
//
//   in ──┬────────────────────────────────────────────────────────────── DRY (analog path, untouched) ──┐
//        │                                                                                              │
//        └─ x EFFECT GAIN ─(+)─ sat ─ [diffuse] ─► DELAY LINE (50 ms .. 1 s, TIME glides like a chip) ─┐│
//                           ▲                                                                          ││
//                           │        read ◄── LFO (MOD algorithm)  ── lo-fi above 700 ms (S&H + bits) ─┘│
//                           │          │                                                               │
//                           │     chip low-pass ─ LOW PASS (1-pole, SHIFT) ── y ──┬── PITCH SHIFTER ── post
//                           │          │                                          │  (PITCH algorithm)  │
//                           ├── FEEDBACK (main) x y ◄─────────────────────────────┘                     │
//                           └── POST FEEDBACK x post ◄─ (off on REVERB) ─────────────────────────────────┤
//                                                                                                       │
//                     REVERB algorithm: post + input ─► reverb, crossfaded by REVERB MIX ───────► WET ──┤
//                                                                                                       ▼
//                                                                   out = (DRY x dryGain + WET x MIX) x LEVEL
//
// Stereo: the right delay is a little longer than the left (SPREAD dip, the pedal's own stereo offset); PING PONG
// crosses the feedback. MISO feeds both delay lines from the sum of the inputs.
//
// BENT (all inert while Bend is down; own RNG, control-rate maths every 32 samples):
//   Starve  the delay chip's clock sags with the input and drifts: pitch dives, aliasing grit
//   Splash  stray writes of the input into random places of the delay memory: echoes that were never played
//   Drip    the wet output sticks (stutters a short slice) or drops out
//   Puddle  a short resonant comb tuned at random, in the feedback loop: metallic ringing repeats
//   Tear    the read clock wobbles and jumps: warbling, tearing pitch
//   Flood   pushes both feedback stages past unity into the loop's saturation: runaway
//   RAM     word size of the delay memory: 16 / 10 / 6 bit
//
// Realtime: every buffer is allocated in the constructor (sized for 96 kHz); process() allocates nothing.

#pragma once

#include "rd_params.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace rd {

constexpr int kDelayLen = 1 << 18;    // 262144 samples: 2.7 s at 96 kHz (TIME max 1 s, plus Starve / Tear / spread)
constexpr int kDelayMask = kDelayLen - 1;
constexpr int kShiftLen = 1 << 13;    // pitch shifter buffer (85 ms at 96 kHz)
constexpr int kShiftMask = kShiftLen - 1;
constexpr int kCapLen = 1 << 15;      // Drip capture (0.34 s at 96 kHz)
constexpr int kCapMask = kCapLen - 1;
constexpr int kSmallLen = 4096;       // reverb combs / allpasses, Puddle comb
constexpr int kBlock = 32;            // control rate
constexpr int kHann = 1024;
constexpr float kPi = 3.14159265358979f;

inline float clampf(float x, float lo, float hi) { return x < lo ? lo : (x > hi ? hi : x); }

// Rational tanh: smooth, odd, reaches +-1 at +-3. The "hybrid chip" saturation of the loop.
inline float softsat(float x)
{
    x = clampf(x, -3.0f, 3.0f);
    const float x2 = x * x;
    return x * (27.0f + x2) / (27.0f + 9.0f * x2);
}

inline float onePoleCoef(float hz, float fs)
{
    return 1.0f - std::exp(-2.0f * kPi * clampf(hz, 1.0f, 0.49f * fs) / fs);
}

struct Rng
{
    uint32_t s = 0x2545F491u;
    uint32_t next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
    float uni() { return (float)(next() >> 8) * (1.0f / 16777216.0f); }
    float bi() { return uni() * 2.0f - 1.0f; }
};

// 4-point Hermite read, `delay` samples behind write index w.
inline float readHermite(const float* b, int mask, int w, float delay)
{
    const float rp = (float)w - delay;
    const float fl = std::floor(rp);
    const int i = (int)fl;
    const float f = rp - fl;
    const float xm1 = b[(i - 1) & mask], x0 = b[i & mask], x1 = b[(i + 1) & mask], x2 = b[(i + 2) & mask];
    const float c = (x1 - xm1) * 0.5f;
    const float v = x0 - x1;
    const float wv = c + v;
    const float a = wv + v + (x2 - x0) * 0.5f;
    const float bn = wv + a;
    return ((a * f - bn) * f + c) * f + x0;
}

inline float readLinear(const float* b, int mask, int w, float delay)
{
    const float rp = (float)w - delay;
    const float fl = std::floor(rp);
    const int i = (int)fl;
    const float f = rp - fl;
    const float a = b[i & mask], c = b[(i + 1) & mask];
    return a + (c - a) * f;
}

// Freeverb-style lowpass-feedback comb and allpass on fixed 4096-sample buffers.
struct Comb
{
    float buf[kSmallLen];
    int len = 1000, idx = 0;
    float fb = 0.8f, damp = 0.3f, z = 0.0f;
    void clear() { std::memset(buf, 0, sizeof buf); z = 0.0f; idx = 0; }
    float process(float x)
    {
        const float out = buf[idx];
        z = out * (1.0f - damp) + z * damp;
        buf[idx] = x + z * fb;
        if (++idx >= len) idx = 0;
        return out;
    }
};

struct Allpass
{
    float buf[kSmallLen];
    int len = 500, idx = 0;
    float g = 0.5f;
    void clear() { std::memset(buf, 0, sizeof buf); idx = 0; }
    float process(float x)
    {
        const float bo = buf[idx];
        const float y = bo - x;
        buf[idx] = x + bo * g;
        if (++idx >= len) idx = 0;
        return y;
    }
};

struct Reverb
{
    Comb comb[4];
    Allpass ap[2];
    float lastDecay = -1.0f;
    void clear() { for (auto& c : comb) c.clear(); for (auto& a : ap) a.clear(); }
    void configure(float fs, int stereoOffset)
    {
        static const int kC[4] = { 1116, 1188, 1277, 1356 };
        static const int kA[2] = { 556, 441 };
        const float sc = fs / 44100.0f;
        for (int k = 0; k < 4; ++k) comb[k].len = std::min(kSmallLen, std::max(16, (int)((float)(kC[k] + stereoOffset) * sc)));
        for (int k = 0; k < 2; ++k) { ap[k].len = std::min(kSmallLen, std::max(16, (int)((float)(kA[k] + stereoOffset) * sc))); ap[k].g = 0.5f; }
        lastDecay = -1.0f;
    }
    void setDecay(float sec, float fs)   // control rate, only when it changes
    {
        if (sec == lastDecay) return;
        lastDecay = sec;
        for (auto& c : comb) c.fb = std::pow(10.0f, -3.0f * (float)c.len / (sec * fs));
    }
    float process(float x)
    {
        float s = 0.0f;
        for (auto& c : comb) s += c.process(x);
        s = ap[0].process(s);
        return ap[1].process(s);
    }
};

// Two-tap rotating-delay pitch shifter, sin^2 crossfaded (the taps' gains always sum to 1).
struct Shifter
{
    float buf[kShiftLen];
    int w = 0;
    float phase = 0.0f;
    float win = 2400.0f;
    void clear() { std::memset(buf, 0, sizeof buf); phase = 0.0f; w = 0; }
    float process(float x, float ratio, const float* hann)
    {
        buf[w & kShiftMask] = x;
        phase += (1.0f - ratio) / win;
        if (phase >= 1.0f) phase -= 1.0f;
        if (phase < 0.0f) phase += 1.0f;
        float p2 = phase + 0.5f;
        if (p2 >= 1.0f) p2 -= 1.0f;
        const float g1 = hann[(int)(phase * (float)kHann)];
        const float g2 = hann[(int)(p2 * (float)kHann)];
        const float y = g1 * readLinear(buf, kShiftMask, w, 1.0f + phase * win) + g2 * readLinear(buf, kShiftMask, w, 1.0f + p2 * win);
        ++w;
        return y;
    }
};

struct Settings
{
    float levelDb = 0.0f;
    float timeMs = 380.0f;          // effective delay time (TIME knob, or tap tempo / TAP DIV)
    float mix = 0.4f;               // 0..1
    float feedback = 0.45f;         // 0..1
    int algo = rdp::kAlgoMod;
    float ctl1 = 0.45f;             // CONTROL's MODE-1 value for this algorithm (0..1)
    float ctl2 = 0.35f;             // CONTROL's MODE-2 value
    bool on = true;
    float effGain = 0.5f;           // 0..1, 0.5 = unity
    float postFb = 0.0f;            // 0..1
    float lowPass = 1.0f;           // 0..1, 1 = open
    bool tails = false;
    bool spread = true, miso = false, lofi = true, dirt = false, quant = false, killDry = false, pingPong = false,
         diffuse = false;
    bool bend = false;
    float bStarve = 0, bSplash = 0, bDrip = 0, bPuddle = 0, bTear = 0, bFlood = 0;   // 0..1
    int bRam = 0;                   // 0 = 16 bit, 1 = 10 bit, 2 = 6 bit
};

class Engine
{
public:
    Engine()
    {
        for (int c = 0; c < 2; ++c) { dl_[c].assign(kDelayLen, 0.0f); cap_[c].assign(kCapLen, 0.0f); }
        for (int i = 0; i <= kHann; ++i)
        {
            const float s = std::sin(kPi * (float)i / (float)kHann);
            hann_[i] = s * s;
        }
        prepare(48000.0f);
    }

    void prepare(float fs)
    {
        fs_ = fs > 1000.0f ? fs : 48000.0f;
        tk_ = 1.0f - std::exp(-1.0f / (0.06f * fs_));       // TIME glide (~60 ms: chip-delay pitch swoop)
        gk_ = 1.0f - std::exp(-1.0f / (0.012f * fs_));      // gain smoothing
        fk_ = 1.0f - std::exp(-1.0f / (0.03f * fs_));       // bend smoothing
        dcR_ = 1.0f - 2.0f * kPi * 18.0f / fs_;
        for (int c = 0; c < 2; ++c)
        {
            rev_[c].configure(fs_, c ? 23 : 0);
            shift_[c].win = std::min((float)(kShiftLen - 8), 0.06f * fs_);
            dapA_[c].len = std::min(kSmallLen, (int)(0.0071f * fs_) + c * 17);
            dapB_[c].len = std::min(kSmallLen, (int)(0.0113f * fs_) + c * 29);
            dapA_[c].g = dapB_[c].g = 0.6f;
        }
        reset();
    }

    void reset()
    {
        clearAudio();
        primed_ = false;
        inG_ = wetG_ = dryG_ = levG_ = levDryG_ = 0.0f;
        ctr_ = 0;
        lfoPhase_ = 0.0f;
        cleared_ = true;
        // bends
        brng_ = Rng();
        starveMul_ = starveT_ = 1.0f;
        sag_ = env_ = 0.0f;
        tearOff_ = tearT_ = 0.0f;
        splashLeft_ = 0;
        stutLeft_ = dropLeft_ = 0;
        dripG_ = 1.0f;
        for (int c = 0; c < 2; ++c) { puddleLen_[c] = puddleT_[c] = 0.006f * fs_ * (1.0f + 0.17f * (float)c); }
    }

    void set(const Settings& s) { s_ = s; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        int i = 0;
        while (i < n)
        {
            if (ctr_ == 0) control(inL + i, inR + i, std::min(kBlock, n - i));
            const int m = std::min(kBlock - ctr_, n - i);
            for (int j = 0; j < m; ++j, ++i) tick(inL[i], inR[i], outL[i], outR[i]);
            ctr_ = (ctr_ + m) % kBlock;
        }
    }

private:
    void clearAudio()
    {
        for (int c = 0; c < 2; ++c)
        {
            std::fill(dl_[c].begin(), dl_[c].end(), 0.0f);
            std::fill(cap_[c].begin(), cap_[c].end(), 0.0f);
            rev_[c].clear(); shift_[c].clear(); dapA_[c].clear(); dapB_[c].clear(); puddle_[c].clear();
            chipLp_[c] = userLp_[c] = held_[c] = dcX_[c] = dcY_[c] = 0.0f;
            holdCnt_[c] = 0;
        }
        w_ = capW_ = 0;
    }

    // ---- control rate ---------------------------------------------------------------------------------------------
    void control(const float* inL, const float* inR, int m)
    {
        const Settings& s = s_;
        const float tMs = clampf(s.timeMs, 20.0f, 1200.0f);
        tgtT_[0] = tMs * 0.001f * fs_;
        tgtT_[1] = s.spread ? tgtT_[0] * 1.08f + 0.0045f * fs_ : tgtT_[0];
        if (!primed_) { curT_[0] = tgtT_[0]; curT_[1] = tgtT_[1]; }

        lofi_ = s.lofi ? clampf((tMs - 700.0f) / 300.0f, 0.0f, 1.0f) : 0.0f;
        if (s.bend) lofi_ = std::max(lofi_, 0.9f * s.bStarve);
        chipA_ = onePoleCoef(9500.0f * (1.0f - 0.62f * lofi_), fs_);
        userBypass_ = s.lowPass >= 0.995f;
        userA_ = userBypass_ ? 1.0f : onePoleCoef(rdp::lowPassHz(s.lowPass), fs_);
        if (lofi_ > 0.0f)
        {
            holdN_ = std::max(1, (int)std::lround((1.0f + 2.6f * lofi_) * fs_ / 48000.0f));
            const float bits = 15.0f - 7.0f * lofi_;
            crush_ = std::exp2(-bits);
        }
        else { holdN_ = 1; crush_ = 0.0f; }

        fb_ = rdp::feedbackAmt(s.feedback);
        postFb_ = s.algo == rdp::kAlgoVerb ? 0.0f : rdp::postFbAmt(s.postFb);
        if (s.bend && s.bFlood > 0.0f) { fb_ += 0.45f * s.bFlood; if (s.algo != rdp::kAlgoVerb) postFb_ += 0.22f * s.bFlood; }
        effG_ = rdp::effGain(s.effGain);
        drive_ = s.dirt ? 2.6f : 1.0f;

        lfoInc_ = 0.0f; depth_ = 0.0f; ratio_ = 1.0f; amount_ = 0.0f; vmix_ = 0.0f;
        if (s.algo == rdp::kAlgoMod)
        {
            lfoInc_ = rdp::lfoRateHz(s.ctl1) / fs_;
            depth_ = rdp::lfoDepthMs(s.ctl2) * 0.001f * fs_;
        }
        else if (s.algo == rdp::kAlgoPitch)
        {
            ratio_ = std::exp2(rdp::pitchSemis(s.ctl1, s.quant) / 12.0f);
            amount_ = clampf(s.ctl2, 0.0f, 1.0f);
        }
        else
        {
            const float dec = rdp::verbDecaySec(s.ctl1);
            rev_[0].setDecay(dec, fs_);
            rev_[1].setDecay(dec, fs_);
            vmix_ = clampf(s.ctl2, 0.0f, 1.0f);
        }

        const float mx = clampf(s.mix, 0.0f, 1.0f);
        const float wetMix = std::min(1.0f, 2.0f * mx), dryMix = std::min(1.0f, 2.0f * (1.0f - mx));
        inT_ = s.on ? 1.0f : 0.0f;
        dryT_ = s.on ? (s.killDry ? 0.0f : dryMix) : 1.0f;
        wetT_ = (s.on || s.tails) ? wetMix : 0.0f;
        levT_ = std::pow(10.0f, clampf(s.levelDb, -60.0f, 12.0f) / 20.0f);
        // Bypass is transparent: with the pedal off the dry path skips Level (unity); the wet tail keeps it.
        levDryT_ = s.on ? levT_ : 1.0f;
        if (!primed_) { inG_ = inT_; dryG_ = dryT_; wetG_ = wetT_; levG_ = levT_; levDryG_ = levDryT_; primed_ = true; }

        if (s.on || s.tails) cleared_ = false;
        else if (!cleared_ && wetG_ < 1e-5f)   // bypassed without tails and faded out: forget the repeats
        {
            clearAudio();
            cleared_ = true;
        }

        if (s.bend) bendControl(inL, inR, m);
    }

    void bendControl(const float* inL, const float* inR, int m)
    {
        const Settings& s = s_;
        Rng& r = brng_;
        // Starve: an envelope of the input sags the clock (longer delay = pitch dives), plus a slow drift
        float pk = 0.0f;
        for (int j = 0; j < m; ++j) pk = std::max(pk, std::max(std::fabs(inL[j]), std::fabs(inR[j])));
        env_ += (pk - env_) * (pk > env_ ? 0.35f : 0.02f);
        sag_ = clampf(sag_ + r.bi() * 0.02f, 0.0f, 1.0f);
        starveT_ = 1.0f + s.bStarve * (0.3f * sag_ + 1.4f * clampf(env_, 0.0f, 1.0f));
        // Tear: the read clock wanders, and now and then jumps
        if (s.bTear > 0.0f)
        {
            tearT_ = clampf(tearT_ + r.bi() * 0.08f * s.bTear * 0.004f * fs_, -0.006f * fs_, 0.006f * fs_);
            if (r.uni() < 0.012f * s.bTear) tearT_ = r.bi() * s.bTear * 0.006f * fs_;
        }
        else tearT_ = 0.0f;
        // Splash: a stray write burst somewhere in the audible memory
        if (splashLeft_ <= 0 && s.bSplash > 0.0f && r.uni() < 0.005f * s.bSplash)
        {
            splashPos_ = w_ - (int)(r.uni() * curT_[0] * 1.6f) - 64;
            splashLeft_ = (int)((0.02f + 0.09f * r.uni()) * fs_);
            splashG_ = 0.55f + 0.45f * s.bSplash;
        }
        // Drip: the wet output sticks on a short slice, or drops out
        if (stutLeft_ <= 0 && dropLeft_ <= 0 && s.bDrip > 0.0f && r.uni() < 0.006f * s.bDrip)
        {
            if (r.uni() < 0.6f)
            {
                loopLen_ = std::max(64, (int)((0.03f + 0.11f * r.uni()) * fs_));
                loopStart_ = capW_ - loopLen_;
                stutLeft_ = loopLen_ * (2 + (int)(r.uni() * 4.0f));
                stutIdx_ = 0;
            }
            else dropLeft_ = (int)((0.02f + 0.13f * r.uni()) * fs_);
        }
        // Puddle: retune the comb now and then
        if (s.bPuddle > 0.0f && r.uni() < 0.01f)
        {
            const float len = (0.0022f + 0.016f * r.uni()) * fs_;
            puddleT_[0] = len;
            puddleT_[1] = len * (1.0f + 0.13f * r.uni());
        }
        puddleFb_ = 0.5f + 0.42f * s.bPuddle;
        ramStep_ = s.bRam == 0 ? (1.0f / 32768.0f) : (s.bRam == 1 ? (1.0f / 512.0f) : (1.0f / 32.0f));
    }

    // ---- audio rate -----------------------------------------------------------------------------------------------
    void tick(float xl, float xr, float& ol, float& orr)
    {
        const Settings& s = s_;
        const bool bend = s.bend;
        inG_ += (inT_ - inG_) * gk_;
        dryG_ += (dryT_ - dryG_) * gk_;
        wetG_ += (wetT_ - wetG_) * gk_;
        levG_ += (levT_ - levG_) * gk_;
        levDryG_ += (levDryT_ - levDryG_) * gk_;
        curT_[0] += (tgtT_[0] - curT_[0]) * tk_;
        curT_[1] += (tgtT_[1] - curT_[1]) * tk_;

        const float dry[2] = { xl, xr };
        float x[2] = { xl, xr };
        if (s.miso) x[0] = x[1] = 0.5f * (xl + xr);

        float mod[2] = { 0.0f, 0.0f };
        if (s.algo == rdp::kAlgoMod)
        {
            lfoPhase_ += lfoInc_;
            if (lfoPhase_ >= 1.0f) lfoPhase_ -= 1.0f;
            for (int c = 0; c < 2; ++c)
            {
                float p = lfoPhase_ + (c ? 0.25f : 0.0f);
                if (p >= 1.0f) p -= 1.0f;
                const float t = 2.0f * p - 1.0f;
                mod[c] = depth_ * 4.0f * t * (1.0f - std::fabs(t));   // parabolic sine
            }
        }
        if (bend)
        {
            starveMul_ += (starveT_ - starveMul_) * fk_;
            tearOff_ += (tearT_ - tearOff_) * fk_;
        }

        float y[2], post[2];
        for (int c = 0; c < 2; ++c)
        {
            float t = curT_[c] + mod[c];
            if (bend) t = t * starveMul_ + tearOff_;
            t = clampf(t, 2.0f, (float)(kDelayLen - 8));
            float d = readHermite(dl_[c].data(), kDelayMask, w_, t);
            if (lofi_ > 0.0f)
            {
                if (++holdCnt_[c] >= holdN_)
                {
                    holdCnt_[c] = 0;
                    held_[c] = std::floor(d / crush_ + 0.5f) * crush_;
                }
                d = held_[c];
            }
            chipLp_[c] += (d - chipLp_[c]) * chipA_;
            float v = chipLp_[c];
            if (!userBypass_) { userLp_[c] += (v - userLp_[c]) * userA_; v = userLp_[c]; }
            if (bend && s.bPuddle > 0.0f)
            {
                puddleLen_[c] += (puddleT_[c] - puddleLen_[c]) * fk_;
                const float o = readLinear(puddle_[c].buf, kSmallLen - 1, puddle_[c].idx, puddleLen_[c]);
                puddle_[c].buf[puddle_[c].idx] = softsat(v + o * puddleFb_);
                puddle_[c].idx = (puddle_[c].idx + 1) & (kSmallLen - 1);
                v += o * 0.75f * s.bPuddle;
            }
            y[c] = v;
            if (s.algo == rdp::kAlgoPitch)
            {
                const float sh = shift_[c].process(v, ratio_, hann_);
                post[c] = v + amount_ * (sh - v);
            }
            else post[c] = v;
        }

        float wet[2];
        for (int c = 0; c < 2; ++c)
        {
            const int src = s.pingPong ? 1 - c : c;
            const float in = x[c] * effG_ * inG_;
            const float sum = in + y[src] * fb_ + post[src] * postFb_;
            float wr = softsat(sum * 0.5f * drive_) * 2.0f / drive_;   // unity for small signals, DIRT saturates sooner
            const float hp = wr - dcX_[c] + dcR_ * dcY_[c];   // keep DC out of the loop
            dcX_[c] = wr; dcY_[c] = hp; wr = hp;
            if (s.diffuse) wr = dapB_[c].process(dapA_[c].process(wr));
            if (bend)
            {
                wr = std::floor(wr / ramStep_ + 0.5f) * ramStep_;
                if (splashLeft_ > 0) dl_[c][(splashPos_) & kDelayMask] += in * splashG_;
            }
            dl_[c][w_] = wr;

            if (s.algo == rdp::kAlgoVerb)
            {
                const float r = rev_[c].process(0.5f * in + 0.5f * post[c]) * 0.3f;
                wet[c] = post[c] * (1.0f - vmix_) + r * vmix_ * 1.6f;
            }
            else wet[c] = post[c];
            wet[c] = softsat(wet[c] * 0.4f) * 2.5f;   // soft ceiling on the wet bus (-0.4 dB at full scale, never above 2.5)
        }

        if (bend)
        {
            if (splashLeft_ > 0) { ++splashPos_; --splashLeft_; }
            for (int c = 0; c < 2; ++c) cap_[c][capW_] = wet[c];
            if (stutLeft_ > 0)
            {
                const int ph = stutIdx_ % loopLen_;
                const float e = clampf((float)std::min(ph, loopLen_ - ph) / 48.0f, 0.0f, 1.0f);
                for (int c = 0; c < 2; ++c) wet[c] = cap_[c][(loopStart_ + ph) & kCapMask] * e;
                ++stutIdx_;
                --stutLeft_;
            }
            dripG_ += ((dropLeft_ > 0 ? 0.0f : 1.0f) - dripG_) * 0.02f;
            if (dropLeft_ > 0) --dropLeft_;
            wet[0] *= dripG_;
            wet[1] *= dripG_;
            capW_ = (capW_ + 1) & kCapMask;
        }

        ol = dry[0] * dryG_ * levDryG_ + wet[0] * wetG_ * levG_;
        orr = dry[1] * dryG_ * levDryG_ + wet[1] * wetG_ * levG_;
        w_ = (w_ + 1) & kDelayMask;
    }

    Settings s_;
    float fs_ = 48000.0f;
    std::vector<float> dl_[2], cap_[2];
    float hann_[kHann + 1];
    Reverb rev_[2];
    Shifter shift_[2];
    Allpass dapA_[2], dapB_[2];
    Allpass puddle_[2];   // used as a plain ring buffer (buf + idx)
    int w_ = 0, capW_ = 0, ctr_ = 0;
    bool primed_ = false, cleared_ = true;
    float tk_ = 0, gk_ = 0, fk_ = 0, dcR_ = 0.999f;
    float curT_[2] = { 0, 0 }, tgtT_[2] = { 0, 0 };
    float inG_ = 0, wetG_ = 0, dryG_ = 0, levG_ = 0, inT_ = 0, wetT_ = 0, dryT_ = 0, levT_ = 1, levDryG_ = 0, levDryT_ = 1;
    float lofi_ = 0, chipA_ = 1, userA_ = 1, crush_ = 0;
    bool userBypass_ = true;
    int holdN_ = 1, holdCnt_[2] = { 0, 0 };
    float held_[2] = { 0, 0 }, chipLp_[2] = { 0, 0 }, userLp_[2] = { 0, 0 }, dcX_[2] = { 0, 0 }, dcY_[2] = { 0, 0 };
    float fb_ = 0, postFb_ = 0, effG_ = 1, drive_ = 1;
    float lfoPhase_ = 0, lfoInc_ = 0, depth_ = 0, ratio_ = 1, amount_ = 0, vmix_ = 0;
    // bends
    Rng brng_;
    float starveMul_ = 1, starveT_ = 1, sag_ = 0, env_ = 0, tearOff_ = 0, tearT_ = 0;
    int splashPos_ = 0, splashLeft_ = 0;
    float splashG_ = 0;
    int stutLeft_ = 0, stutIdx_ = 0, loopLen_ = 64, loopStart_ = 0, dropLeft_ = 0;
    float dripG_ = 1;
    float puddleLen_[2] = { 300, 300 }, puddleT_[2] = { 300, 300 }, puddleFb_ = 0.5f, ramStep_ = 1.0f / 32768.0f;
};

}  // namespace rd
