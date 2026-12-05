# RainDropletz manual

RainDropletz is a stereo insert effect for standalone Akai MPCs. It is a Raindrops-style hybrid delay with three
algorithms: modulated delay, pitch-shifted delay, and delay with reverb. This manual is for version 0.1.0.

Not affiliated with or endorsed by the makers of the original hardware.

## Signal flow

1. The input goes to the dry path without change.
2. EFFECT GAIN sets the input level into the delay line.
3. The delay line holds 50 ms to 1 s. When TIME changes, the delay time glides in approximately 60 ms.
4. The delay output goes through a chip-style low-pass filter, then the LOW PASS filter.
5. FEEDBACK sends this signal back into the delay line.
6. In the PITCH algorithm, a pitch shifter follows. POST FEEDBACK sends the shifted signal back into the delay line.
7. In the REVERB algorithm, a reverb follows the delay.
8. The output is: (dry x dry gain + wet x wet gain) x LEVEL. MIX sets the two gains.

The feedback loop has a soft saturator. High FEEDBACK values do not clip hard.

## Pages

The plugin has four pages: PEDAL, SHIFT, DIPS and BENT. PEDAL and SHIFT show the same screen. On PEDAL, the
Q-Links control the pedal face. On SHIFT, the Q-Links control the SHIFT panel. Each Q-Link bank is one row of four
controls, from left to right.

### PEDAL

| Control | Range | Default | Function |
|---|---|---|---|
| TIME | 50 to 1000 ms | 380 ms | Sets the delay time. After a TAP tempo, the display shows "TAP" and the tapped time. |
| MIX | 0 to 100 % | 40 % | Sets the dry / wet balance. 0 % = dry only. 50 % = dry and wet at full level. 100 % = wet only. |
| FEEDBACK | 0 to 100 % | 45 % | Sets the feedback after the delay line. Near 100 %, the repeats continue without end. |
| CONTROL | 0 to 100 % | 45 % | Sets the value that MODE selects (see the table below). |
| ALGORITHM | MOD, PITCH, VERB | MOD | Selects the algorithm. Touch a raindrop button. |
| MODE | 1, 2 | 1 | Selects which value CONTROL sets. |
| ON | Off, On | On | Bypass footswitch. The red LED is on when the effect is on. |
| TAP | - | - | Tap tempo footswitch. Each touch is one tap. |

What CONTROL sets:

| Algorithm | MODE 1 | MODE 2 |
|---|---|---|
| MOD (modulated delay) | LFO rate, 0.05 to 8 Hz | LFO depth, 0 to 9 ms |
| PITCH (pitch-shifted delay) | Interval, -12 to +12 semitones | Shift amount, 0 to 100 % |
| VERB (delay with reverb) | Reverb decay, 0.4 to 16 s | Reverb mix, 0 to 100 % |

CONTROL changes only the value that MODE selects. The other value stays at its last setting. Each algorithm keeps
its own two values. The project saves them.

### SHIFT

| Control | Range | Default | Function |
|---|---|---|---|
| EFFECT GAIN | 0 to 100 % | 50 % | Sets the input level into the delay. 0 % = Off. 50 % = 0 dB. 100 % = +12 dB. |
| POST FB | 0 to 100 % | 0 % | Second feedback stage, after the LOW PASS filter and the pitch shifter. It has no effect in VERB. |
| LOW PASS | 300 Hz to 19.8 kHz, Open | Open | One-pole low-pass filter in the feedback loop. 100 % = Open (filter off). |
| TAP DIV | x1, x2, x3, x4 | x1 | Divides the tapped time. x2 gives two repeats for each tap. |
| LEVEL | -24 to +6 dB | 0 dB | Output level. |
| TAILS | Off, On | Off | On: the repeats continue after ON goes off. Off: the repeats stop with the bypass. |

FEEDBACK and POST FB add together. With both high, the loop can self-oscillate. The saturator keeps the level
limited.

### DIPS

The eight dip switches are not on the original pedal. Each program saves them.

| Switch | Default | Function |
|---|---|---|
| SPREAD | On | The right repeats come a little after the left repeats (true stereo). |
| MISO | Off | Mono in, stereo out. Both delay lines get the sum of the inputs. |
| LO-FI | On | Repeats longer than 700 ms lose bits and bandwidth. The effect is full at 1 s. |
| DIRT | Off | Adds more saturation in the feedback loop. |
| QUANTISE | Off | Sets the PITCH interval to whole semitones. |
| KILL DRY | Off | Removes the dry signal. Use it on a send / return track. |
| PING PONG | Off | The feedback goes from left to right and back. |
| DIFFUSE | Off | Diffuses the repeats into a soft wash. |

### BENT

The BENT page shows the circuit board of the effect after circuit bending. BEND is the master switch. When BEND is
off, the plugin sounds exactly as without the BENT page (a DSP test checks this, sample for sample). Each bend
knob at 0 % (Off) has no effect.

| Control | Range | Default | Function |
|---|---|---|---|
| STARVE | Off, 1 to 100 % | Off | The delay clock drops with the input level. The pitch falls and the sound gets grit. |
| SPLASH | Off, 1 to 100 % | Off | Writes the input into random places of the delay memory. You hear echoes you did not play. |
| DRIP | Off, 1 to 100 % | Off | The wet output repeats a short slice, or drops out. |
| PUDDLE | Off, 1 to 100 % | Off | A short resonator in the feedback loop. The repeats ring with a metal sound. |
| TEAR | Off, 1 to 100 % | Off | The read clock wobbles and jumps. The pitch warbles. |
| FLOOD | Off, 1 to 100 % | Off | Pushes both feedback stages past unity into the saturator. |
| RAM | 16b, 10b, 6b | 16b | Word size of the delay memory. |
| BEND | Off, On | Off | Turns all bends on or off. |

## Programs

| No. | Name | Algorithm |
|---|---|---|
| 1 | Init | MOD |
| 2 | Soft Rain | MOD |
| 3 | Puddle Slap | MOD |
| 4 | Tin Roof Chorus | MOD |
| 5 | Monsoon Tape | MOD |
| 6 | Drizzle Ping Pong | MOD |
| 7 | Rising Mist | PITCH |
| 8 | Fifth Drizzle | PITCH |
| 9 | Sinking Drops | PITCH |
| 10 | Seasick Gutter | PITCH |
| 11 | Cathedral Storm | VERB |
| 12 | Neon Rainwash | VERB |
| 13 | Endless Cloudburst | VERB |
| 14 | Bent: Flooded Basement | MOD, BEND on |
| 15 | Bent: Leaky Gutter | MOD, BEND on |
| 16 | Bent: Acid Rain | PITCH, BEND on |
| 17 | Bent: Broken Umbrella | VERB, BEND on |

## Procedures

### Set the delay time with TAP

1. Touch TAP two times, at the tempo you want.
2. The time between the two taps (80 ms to 3 s) sets the delay time.
3. Set TAP DIV to divide the tapped time.
4. To stop the tapped time, turn TIME.

### Make a rising shimmer

1. Set ALGORITHM to PITCH.
2. Set MODE to 1. Turn CONTROL to +12 semitones.
3. Set POST FB to approximately 40 %.
4. Set LOW PASS to approximately 70 % to soften the high repeats.

### Use RainDropletz on a send

1. Put RainDropletz on a return track.
2. Set the KILL DRY dip switch to on.
3. Set MIX to 100 %.

### Keep the repeats after a bypass

1. Set TAILS to On.
2. Touch ON to switch the effect off. The repeats fade out naturally.

### Try the bends safely

1. Set FEEDBACK to 50 % or less.
2. Set BEND to On.
3. Turn one bend knob at a time from Off.
4. To go back to the stock sound, set BEND to Off.

## MPC Sample (Knob FX)

| Knob | Knob | SHIFT + knob |
|---|---|---|
| 1 | Time | Control |
| 2 | Feedback | Algorithm |
| 3 | Mix | Low Pass |

## Limits

- The maximum delay time is 1 s.
- Tap tempo accepts taps 80 ms to 3 s apart. The result is limited to 50 ms to 1 s.
- The TAP LED changes state at each tap. It does not flash at the tempo.
- The plugin does not read the MPC tempo.
- Effects on the MPC get no MIDI, so the plugin has no MIDI control.
- The delay, pitch shifter and reverb are original designs. They are not a model of the original circuit.

## CPU

- On a desktop computer (host simulator), the plugin uses approximately 0.3 % of one core.
- CPU on the MPC is not measured. The estimate is a few percent of one core.
