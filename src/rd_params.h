// rd_params.h - RainDropletz parameter list, and the value maps shared by the plugin, the screen and the tests.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, Q-Links and the Knob FX mapping depend on it).
// Only ever append.

#pragma once

#include <cmath>

namespace rdp {

enum P
{
    kLevel,                                    // output level (parameter 0: the host nudges it on load, harmless)
    // --- the pedal face -----------------------------------------------------------------------------------------
    kTime, kMix, kFeedback, kControl,          // the four knobs
    kMode, kAlgo, kOn, kTap,                   // MODE toggle, algorithm, ON footswitch, TAP footswitch
    // --- the SHIFT layer (hold ON on the pedal) -------------------------------------------------------------------
    kEffGain, kPostFb, kLowPass, kTapDiv, kTails,
    // --- dip switches: RainDropletz's own (the real pedal has none), the pedal's behaviour where it has one --------
    kDipSpread, kDipMiso, kDipLofi, kDipDirt, kDipQuant, kDipKillDry, kDipPingPong, kDipDiffuse,
    // --- BENT page: circuit bends, all inert while Bend is down ------------------------------------------------------
    kBStarve, kBSplash, kBDrip, kBPuddle, kBTear, kBFlood, kBRam, kBend,
    kNumParams
};

enum Algo { kAlgoMod = 0, kAlgoPitch = 1, kAlgoVerb = 2 };

// ---- value maps (knob 0..1 -> unit) ---------------------------------------------------------------------------------
inline float lfoRateHz(float c) { return 0.05f * std::pow(160.0f, c); }            // MOD, MODE 1: 0.05 .. 8 Hz
inline float lfoDepthMs(float c) { return 9.0f * c * c; }                           // MOD, MODE 2: 0 .. 9 ms
inline float pitchSemis(float c, bool quant)                                        // PITCH, MODE 1: -12 .. +12 st
{
    const float st = -12.0f + 24.0f * c;
    return quant ? std::floor(st + 0.5f) : st;
}
inline float verbDecaySec(float c) { return 0.4f * std::pow(40.0f, c); }            // VERB, MODE 1: 0.4 .. 16 s
inline float effGain(float c) { return 4.0f * c * c; }                              // 50 % = unity, 100 % = +12 dB
inline float lowPassHz(float c) { return 300.0f * std::pow(66.0f, c); }             // 300 Hz .. 19.8 kHz (100 % = open)
inline float feedbackAmt(float c) { return 1.04f * c; }                             // a hair over unity at the top
inline float postFbAmt(float c) { return 0.92f * c; }

}  // namespace rdp
