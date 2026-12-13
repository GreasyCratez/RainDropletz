// RainDropletz.cpp - RainDropletz: a Raindrops-style hybrid delay / pitch-shifted delay / reverb insert effect for
// standalone MPCs, with a circuit-bent BENT page.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/rd_engine.h and the parameter list in src/rd_params.h (both shared with the tests). This file
// feeds the engine, runs TAP tempo and the CONTROL knob's per-algorithm memory, and formats values for the screen.
//
// The pedal, and where each part of it is here:
//   TIME, MIX, FEEDBACK, CONTROL   the four knobs (PEDAL tab)
//   MODE toggle                    picks what CONTROL does, per algorithm:
//                                    MOD DELAY    1 = LFO rate      2 = LFO depth
//                                    PITCH DELAY  1 = interval      2 = shift amount
//                                    REVERB       1 = reverb decay  2 = reverb mix
//                                  CONTROL always sets the selected one; the other keeps its last value (it is
//                                  remembered per algorithm and saved with the project).
//   ALGORITHM                      the pedal changes it with both footswitches; here it is a 3-way selector
//   ON footswitch / TAP footswitch bypass, and tap tempo (every touch of TAP is one tap)
//   SHIFT (hold ON on the pedal)   EFFECT GAIN, POST FEEDBACK, LOW PASS, TAP DIV x1..x4, TAILS (SHIFT tab)
//   Dip switches                   RainDropletz's own: the real pedal has none (DIPS tab)
//   BENT                           eight appended parameters, inert while Bend is down (BENT tab)
//
// Threads: no host calls (except one short report after a preset pick, gc_preset_report.h), no threads, and the plugin never writes its own parameters. prepare() and
// reset() only raise flags; the engine is prepared on the audio thread. The CONTROL memory lives in atomics.
//
// MIDI: the MPC gives effects no MIDI, so there is none.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "rd_engine.h"
#include "rd_params.h"

#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

using namespace rdp;

class RainDropletz : public mpc::Plugin
{
public:
    RainDropletz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto pct = [&](const char* id, const char* name, float def) { addParam(floatParam(id, name, 0.0f, 100.0f, def, "%", 0)); };
        addParam(floatParam("level", "Level", -24.0f, 6.0f, -1.0f, "dB", 1));
        // the pedal face
        addParam(logParam("time", "Time", 50.0f, 1000.0f, 380.0f, "ms", 0));
        pct("mix", "Mix", 40.0f);
        pct("feedback", "Feedback", 45.0f);
        pct("control", "Control", 45.0f);
        addParam(choiceParam("mode", "Mode", { "1", "2" }, 0));
        addParam(choiceParam("algo", "Algorithm", { "Mod Delay", "Pitch Delay", "Reverb" }, 0));
        addParam(boolParam("on", "On", true));
        { Param p = boolParam("tap", "Tap", false); p.automatable = false; addParam(p); }
        // SHIFT layer
        pct("effgain", "Effect Gain", 50.0f);
        pct("postfb", "Post Feedback", 0.0f);
        pct("lowpass", "Low Pass", 100.0f);
        addParam(choiceParam("tapdiv", "Tap Div", { "x1", "x2", "x3", "x4" }, 0));
        addParam(boolParam("tails", "Tails", false));
        // dip switches (RainDropletz's own)
        addParam(boolParam("dip_spread", "Spread", true));       // the pedal's stereo offset of the R repeats
        addParam(boolParam("dip_miso", "Miso", false));          // mono in, stereo out
        addParam(boolParam("dip_lofi", "Lo-Fi", true));          // the pedal's dirt above 700 ms
        addParam(boolParam("dip_dirt", "Dirt", false));          // hotter chip saturation in the loop
        addParam(boolParam("dip_quant", "Quantise", false));     // pitch interval in whole semitones
        addParam(boolParam("dip_killdry", "Kill Dry", false));   // wet only (for sends)
        addParam(boolParam("dip_pingpong", "Ping Pong", false)); // feedback crosses L <> R
        addParam(boolParam("dip_diffuse", "Diffuse", false));    // repeats smear into a wash
        // BENT page: circuit bends, inert while Bend is down (the stock pedal, bit for bit)
        pct("b_starve", "Starve", 0.0f);
        pct("b_splash", "Splash", 0.0f);
        pct("b_drip", "Drip", 0.0f);
        pct("b_puddle", "Puddle", 0.0f);
        pct("b_tear", "Tear", 0.0f);
        pct("b_flood", "Flood", 0.0f);
        addParam(choiceParam("b_ram", "RAM", { "16b", "10b", "6b" }, 0));
        addParam(boolParam("b_bend", "Bend", false));
        if (numParams() != kNumParams) mpc::log("RainDropletz: parameter count mismatch");

        for (int a = 0; a < 3; ++a) for (int m = 0; m < 2; ++m) ctl_[a][m].store(kCtlDefault[a][m]);
        addPrograms();
        engine_.reset(new rd::Engine());
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = newFs; engine_->prepare((float)fs_); resetPending_.store(false); firstBlock_ = true; }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) { engine_->reset(); firstBlock_ = true; }
        const int n = ctx.numFrames;

        // CONTROL sets the MODE-selected value of the current algorithm; the other one keeps its last value
        const int algo = getInt(kAlgo), mode = getInt(kMode);
        ctl_[algo][mode].store(get(kControl) / 100.0f, std::memory_order_relaxed);

        // TAP: every change of the parameter is one tap. Two taps 80 ms .. 3 s apart set the time (divided by TAP DIV),
        // and it holds until the TIME knob moves.
        sinceTap_ += n;
        const float tapN = getNormalised(kTap);
        if (firstBlock_) { lastTap_ = tapN; lastTime_ = getNormalised(kTime); }
        if (tapN != lastTap_)
        {
            lastTap_ = tapN;
            if (sinceTap_ >= (int64_t)(0.08 * fs_) && sinceTap_ <= (int64_t)(3.0 * fs_))
            {
                tapPeriodMs_ = (float)((double)sinceTap_ * 1000.0 / fs_);
                tapActive_.store(true);
                lastTime_ = getNormalised(kTime);
            }
            sinceTap_ = 0;
        }
        if (getNormalised(kTime) != lastTime_) { lastTime_ = getNormalised(kTime); tapActive_.store(false); }
        if (tapActive_.load(std::memory_order_relaxed))
            tapMs_.store(clampMs(tapPeriodMs_ / (float)(getInt(kTapDiv) + 1)), std::memory_order_relaxed);
        firstBlock_ = false;

        rd::Settings s;
        s.levelDb = get(kLevel);
        s.timeMs = tapActive_.load(std::memory_order_relaxed) ? tapMs_.load(std::memory_order_relaxed) : get(kTime);
        s.mix = get(kMix) / 100.0f;
        s.feedback = get(kFeedback) / 100.0f;
        s.algo = algo;
        s.ctl1 = ctl_[algo][0].load(std::memory_order_relaxed);
        s.ctl2 = ctl_[algo][1].load(std::memory_order_relaxed);
        s.on = getBool(kOn);
        s.effGain = get(kEffGain) / 100.0f;
        s.postFb = get(kPostFb) / 100.0f;
        s.lowPass = get(kLowPass) / 100.0f;
        s.tails = getBool(kTails);
        s.spread = getBool(kDipSpread); s.miso = getBool(kDipMiso); s.lofi = getBool(kDipLofi); s.dirt = getBool(kDipDirt);
        s.quant = getBool(kDipQuant); s.killDry = getBool(kDipKillDry); s.pingPong = getBool(kDipPingPong);
        s.diffuse = getBool(kDipDiffuse);
        s.bend = getBool(kBend);
        s.bStarve = get(kBStarve) / 100.0f; s.bSplash = get(kBSplash) / 100.0f; s.bDrip = get(kBDrip) / 100.0f;
        s.bPuddle = get(kBPuddle) / 100.0f; s.bTear = get(kBTear) / 100.0f; s.bFlood = get(kBFlood) / 100.0f;
        s.bRam = getInt(kBRam);
        engine_->set(s);

        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_->process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        auto put = [&](const char* fmt, double x) { std::snprintf(buf, sizeof buf, fmt, x); out = buf; return true; };
        auto pctOff = [&](float x) { if (x < 0.5f) { out = "Off"; return true; } return put("%.0f %%", (double)x); };
        switch (index)
        {
            case kLevel: return put("%+.1f dB", (double)v);
            case kTime:
            {
                const bool tap = tapActive_.load(std::memory_order_relaxed);
                const float ms = tap ? tapMs_.load(std::memory_order_relaxed) : v;
                if (ms >= 1000.0f) return put(tap ? "TAP %.2f s" : "%.2f s", (double)ms * 0.001);
                return put(tap ? "TAP %.0f ms" : "%.0f ms", (double)ms);
            }
            case kMix: case kFeedback: case kPostFb: return put("%.0f %%", (double)v);
            case kControl:
            {
                const float c = v / 100.0f;
                const int algo = getInt(kAlgo), mode = getInt(kMode);
                if (algo == kAlgoMod)
                    return mode == 0 ? put(lfoRateHz(c) < 1.0f ? "%.2f Hz" : "%.1f Hz", (double)lfoRateHz(c))
                                     : put("%.1f ms", (double)lfoDepthMs(c));
                if (algo == kAlgoPitch)
                {
                    if (mode == 1) return put("%.0f %%", (double)v);
                    const float st = pitchSemis(c, getBool(kDipQuant));
                    return put(getBool(kDipQuant) ? "%+.0f st" : "%+.1f st", (double)st);
                }
                return mode == 0 ? put("%.1f s", (double)verbDecaySec(c)) : put("%.0f %%", (double)v);
            }
            case kEffGain:
            {
                const float g = effGain(v / 100.0f);
                if (g < 0.001f) { out = "Off"; return true; }
                return put("%+.1f dB", 20.0 * std::log10((double)g));
            }
            case kLowPass:
            {
                if (v >= 99.5f) { out = "Open"; return true; }
                const float hz = lowPassHz(v / 100.0f);
                return hz < 1000.0f ? put("%.0f Hz", (double)hz) : put("%.1f kHz", (double)hz * 0.001);
            }
            case kBStarve: case kBSplash: case kBDrip: case kBPuddle: case kBTear: case kBFlood: return pctOff(v);
            case kTap: out = ""; return true;
            default: break;
        }
        return false;
    }

    // ----- CONTROL memory, saved with the project: "RDS1" | 6 x f32 ---------------------------------------------------
    void saveExtraState(std::vector<uint8_t>& out) override
    {
        out.clear();
        const uint32_t magic = kMagic;
        const uint8_t* m = (const uint8_t*)&magic;
        out.insert(out.end(), m, m + 4);
        for (auto& a : ctl_)
            for (auto& c : a)
            {
                const float f = c.load();
                const uint8_t* b = (const uint8_t*)&f;
                out.insert(out.end(), b, b + 4);
            }
    }

    void loadExtraState(const uint8_t* data, size_t size) override
    {
        uint32_t magic = 0;
        if (data == nullptr || size < 4 + 6 * sizeof(float)) return;
        std::memcpy(&magic, data, 4);
        if (magic != kMagic) return;
        size_t pos = 4;
        for (auto& a : ctl_)
            for (auto& c : a)
            {
                float f = 0.0f;
                std::memcpy(&f, data + pos, 4);
                pos += 4;
                if (f >= 0.0f && f <= 1.0f) c.store(f);
            }
    }

private:
    static constexpr uint32_t kMagic = 0x31534452;   // "RDS1"
    // CONTROL's two values per algorithm before it is first turned: MOD 0.49 Hz / 1.1 ms, PITCH +12 st / 100 %,
    // REVERB 3.0 s / 45 %
    static constexpr float kCtlDefault[3][2] = { { 0.45f, 0.35f }, { 1.0f, 1.0f }, { 0.55f, 0.45f } };

    static float clampMs(float ms) { return ms < 50.0f ? 50.0f : (ms > 1000.0f ? 1000.0f : ms); }

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "RainDropletz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('R', 'n', 'D', 'z');   // == "uid" in plugin.json
        i.version = 1020;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    // ----- factory programs ------------------------------------------------------------------------------------------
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
        auto semis = [](float st) { return (st + 12.0f) / 24.0f * 100.0f; };   // PITCH, MODE 1 knob position
        prog("Init", {});
        // MOD DELAY
        prog("Soft Rain", { { kTime, 320 }, { kMix, 38 }, { kFeedback, 42 }, { kControl, 40 } });
        prog("Puddle Slap", { { kTime, 95 }, { kMix, 34 }, { kFeedback, 18 }, { kControl, 30 }, { kDipSpread, 0 } });
        prog("Tin Roof Chorus", { { kTime, 60 }, { kMix, 50 }, { kFeedback, 20 }, { kMode, 1 }, { kControl, 85 }, { kLowPass, 80 } });
        prog("Monsoon Tape", { { kTime, 900 }, { kMix, 45 }, { kFeedback, 70 }, { kMode, 1 }, { kControl, 45 }, { kDipDirt, 1 } });
        prog("Drizzle Ping Pong", { { kTime, 420 }, { kMix, 42 }, { kFeedback, 55 }, { kDipPingPong, 1 }, { kDipMiso, 1 }, { kLowPass, 72 } });
        // PITCH DELAY
        prog("Rising Mist", { { kAlgo, 1 }, { kTime, 480 }, { kMix, 45 }, { kFeedback, 35 }, { kControl, semis(12) }, { kPostFb, 45 },
                              { kLowPass, 78 }, { kDipDiffuse, 1 }, { kLevel, -17.0f } });
        prog("Fifth Drizzle", { { kAlgo, 1 }, { kTime, 360 }, { kMix, 40 }, { kFeedback, 30 }, { kControl, semis(7) }, { kPostFb, 30 },
                                { kDipQuant, 1 } });
        prog("Sinking Drops", { { kAlgo, 1 }, { kTime, 300 }, { kMix, 45 }, { kFeedback, 25 }, { kControl, semis(-12) }, { kPostFb, 50 } });
        prog("Seasick Gutter", { { kAlgo, 1 }, { kTime, 220 }, { kMix, 50 }, { kFeedback, 55 }, { kControl, semis(-0.6f) }, { kPostFb, 40 } });
        // REVERB
        prog("Cathedral Storm", { { kAlgo, 2 }, { kTime, 520 }, { kMix, 50 }, { kFeedback, 40 }, { kControl, 72 }, { kLevel, -7.0f } });
        prog("Neon Rainwash", { { kAlgo, 2 }, { kTime, 260 }, { kMix, 55 }, { kFeedback, 30 }, { kMode, 1 }, { kControl, 70 },
                                { kDipDiffuse, 1 }, { kLowPass, 70 }, { kLevel, -12.0f } });
        prog("Endless Cloudburst", { { kAlgo, 2 }, { kTime, 760 }, { kMix, 60 }, { kFeedback, 82 }, { kControl, 95 }, { kTails, 1 } });
        // BENT
        prog("Bent: Flooded Basement", { { kTime, 340 }, { kMix, 50 }, { kFeedback, 70 }, { kBend, 1 }, { kBFlood, 55 }, { kBPuddle, 40 },
                                         { kBRam, 1 }, { kLevel, -13.0f } });
        prog("Bent: Leaky Gutter", { { kTime, 280 }, { kMix, 50 }, { kFeedback, 50 }, { kBend, 1 }, { kBDrip, 60 }, { kBSplash, 45 } });
        prog("Bent: Acid Rain", { { kAlgo, 1 }, { kTime, 400 }, { kMix, 50 }, { kFeedback, 40 }, { kControl, semis(7) }, { kPostFb, 30 },
                                  { kBend, 1 }, { kBStarve, 60 }, { kBTear, 40 }, { kBRam, 2 } });
        prog("Bent: Broken Umbrella", { { kAlgo, 2 }, { kTime, 600 }, { kMix, 55 }, { kFeedback, 55 }, { kBend, 1 }, { kBTear, 70 },
                                        { kBDrip, 35 }, { kBStarve, 30 }, { kLevel, -5.0f } });
    }

    std::unique_ptr<rd::Engine> engine_;
    double fs_ = 48000.0;
    std::atomic<double> pendingFs_{ 48000.0 };
    std::atomic<bool> resetPending_{ true };
    std::atomic<float> ctl_[3][2];
    // tap tempo (audio thread; tapMs_ / tapActive_ are read by formatValue)
    int64_t sinceTap_ = 1 << 30;
    float lastTap_ = 0.0f, lastTime_ = -1.0f, tapPeriodMs_ = 380.0f;
    std::atomic<float> tapMs_{ 380.0f };
    std::atomic<bool> tapActive_{ false };
    bool firstBlock_ = true;
};

constexpr float RainDropletz::kCtlDefault[3][2];

GC_PLUGIN_ENTRY(RainDropletz)
