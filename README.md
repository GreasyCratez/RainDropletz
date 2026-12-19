# RainDropletz

A Raindrops-style delay effect for standalone Akai MPCs. It has three algorithms: modulated delay, pitch-shifted
delay, and delay with reverb.

![RainDropletz on the MPC screen](docs/screenshots/raindropletz.png)

Not affiliated with or endorsed by the makers of the original hardware.

**Status:** 0.2.0 (2026-12-18): a new 3D pedal skin; sound and parameters unchanged. The new skin was tested on the MPC Key 61 (MPC OS 3.11.0.12), 2026-12-19.

0.1.4 (2026-12-16): bypass is transparent: with On off the dry path no longer goes through Level (it was dropping the dry by the program Level, -5..-17 dB); the wet tail keeps Level. Tested on the MPC Key 61 (MPC OS 3.11.0.12) on 2026-12-17.

## Requirements

- MPC OS 3.10.1 or later.
- External plugins on. On the MPC, go to Preferences > Enhancements (Beta). Turn on Enable Enhancements and
  External Plugin Support.

## Install

Use one of these two procedures.

With the OpenMPC Plugin Manager:

1. Find RainDropletz in the Plugin Manager.
2. Install it.

By hand:

1. Download `RainDropletz-<version>-mpc-sdk.zip` from the GitHub release.
2. Extract the zip.
3. Copy the folder `GreasyCratez - VST - RainDropletz` into the `VST2 Plugins` folder of an MPC drive.
4. On the MPC, add RainDropletz as an insert effect.

## MPC Sample (Knob FX)

RainDropletz runs on the MPC Sample as Knob FX. The MPC Sample needs firmware 1.4.0 or later.

1. On the MPC Sample, go to MIDI Config > Dev Enhancements (Beta). Turn on Custom Plug-In Support.
2. From the Project screen, enter SD Card Access mode.
3. Copy the folder `GreasyCratez - VST - RainDropletz` into `VST2 Plugins` at the top level of the microSD card.
4. Eject the card on the computer. Then exit SD Card Access mode.
5. Find RainDropletz at the bottom of the FX Select list.

On the MPC Sample, these six parameters are the full control set:

| Knob | Knob | SHIFT + knob |
|---|---|---|
| 1 | Time | Control |
| 2 | Feedback | Algorithm |
| 3 | Mix | Low Pass |

## Pages and Q-Links

The plugin has four pages. Each Q-Link bank is one row of four controls, from left to right
(Bank Direction "RowTopDown").

PEDAL (the pedal face):

| Bank | Q-Link 1 | Q-Link 2 | Q-Link 3 | Q-Link 4 |
|---|---|---|---|---|
| 1 | Time | Mix | Feedback | Control |
| 2 | On | Algorithm | Mode | Tap |

SHIFT (the panel at the right of the pedal face):

| Bank | Q-Link 1 | Q-Link 2 | Q-Link 3 | Q-Link 4 |
|---|---|---|---|---|
| 1 | Effect Gain | Post Feedback | Low Pass | Tap Div |
| 2 | Level | Tails | - | - |

DIPS:

| Bank | Q-Link 1 | Q-Link 2 | Q-Link 3 | Q-Link 4 |
|---|---|---|---|---|
| 1 | Spread | Miso | Lo-Fi | Dirt |
| 2 | Quantise | Kill Dry | Ping Pong | Diffuse |

BENT:

| Bank | Q-Link 1 | Q-Link 2 | Q-Link 3 | Q-Link 4 |
|---|---|---|---|---|
| 1 | Starve | Splash | Drip | Puddle |
| 2 | Tear | Flood | RAM | Bend |

Program Mode Q-Links:

| Row | Q-Link 1 | Q-Link 2 | Q-Link 3 | Q-Link 4 |
|---|---|---|---|---|
| 1 | Time | Mix | Feedback | Control |
| 2 | Effect Gain | Post Feedback | Low Pass | Level |
| 3 | Algorithm | Mode | On | Tails |
| 4 | Starve | Puddle | Tear | Flood |

The full manual is in [docs/MANUAL.md](docs/MANUAL.md).

## Screens

| PEDAL | SHIFT |
|---|---|
| ![PEDAL](docs/skin-preview/RainDropletz%20-%20PEDAL.png) | ![SHIFT](docs/skin-preview/RainDropletz%20-%20SHIFT.png) |
| **DIPS** | **BENT** |
| ![DIPS](docs/skin-preview/RainDropletz%20-%20DIPS.png) | ![BENT](docs/skin-preview/RainDropletz%20-%20BENT.png) |

## Tested on

From [tested.json](tested.json):

| Version | Device | MPC OS | Date |
|---|---|---|---|
| 0.1.0 | MPC Key 61 (32-bit) | 3.10.1.12 | 2026-12-05 |
| 0.1.1 | MPC Key 61 (32-bit) | 3.10.1.12 | 2026-12-06 |
| 0.2.0 | MPC Key 61 (32-bit) | 3.11.0.12 | 2026-12-19 |

Not tested on a 64-bit MPC or on the MPC Sample.

## Build from source

Put this folder in `<sdk>/plugins/` of Akai's MPC Plugin SDK. Then run `python tools/build_all.py` (Python with Pillow).
The 3D pedal is baked and checked in under `tools/chassis/`, so the build does not need Blender; see
[docs/DESIGN.md](docs/DESIGN.md) to bake it again.
Release steps: [docs/RELEASING.md](docs/RELEASING.md).

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez).

## Licence

MIT. Copyright (c) 2026 GreasyCratez. See [LICENSE](LICENSE).

- All DSP is written for this project. The reverb uses the public-domain comb and allpass lengths of Freeverb.
- Fonts in `tools/fonts/`: Barlow Semi Condensed, Montserrat and Sedgwick Ave, under the SIL Open Font License 1.1.
- "Raindrops" is a trademark of its owner. This project uses the name only to describe the style of the effect.

## Changes

- 0.1.0 (2026-12-05): First release.
- 0.1.1 (2026-12-06): Level-matched: switching it on no longer jumps in volume against the dry signal (default LEVEL -1 dB; LEVEL set in Rising Mist, Cathedral Storm, Neon Rainwash, Bent: Flooded Basement, Bent: Broken Umbrella; Endless Cloudburst left as exempt).
- 0.1.2 (2026-12-12): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
- 0.1.3 (2026-12-14): the Greasy.wtf mark replaces the old logo on the panel. Sound and parameters unchanged.
- 0.1.4 (2026-12-16): bypass is transparent: with On off the dry path no longer goes through Level; the wet tail keeps Level.
- 0.2.0 (2026-12-18): skin only: the pedal as a 3D object on a butcher-block desk, with the SHIFT deck beside it. No parameter, Q-Link or sound change.
