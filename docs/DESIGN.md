# RainDropletz design notes

## 3D face (0.2.0, 2026-12-18)

The same face as 0.1.x, made 3D (handbook `pedal-3d-process.md` and `desk-and-margins.md`). Skin only: DSP, parameters,
uid, Knob FX mapping and `Q-Links.json` are unchanged.

| Part | 0.1.x (flat) | 0.2.0 |
|---|---|---|
| Box | turquoise rounded rectangle | die-cast box, gloss turquoise enamel, path traced |
| Knobs | drawn black knurl, chrome cap | fluted black skirt, spun aluminium cap; the white line is a film strip |
| Algorithm drops | drawn drops | domed raindrops in pink bezels; the chosen one is a lit pink render |
| MODE | drawn toggle | chrome mini toggle, bat rendered left and right |
| Footswitches, lamps, jacks | drawn | modelled |
| Rain | printed streaks and drops | the streaks, raised pink pips, and beads of water on the enamel |
| Deck | SHIFT panel beside the pedal | the same panel lying on a butcher-block desk, with margins of wood |

Spin and identity: unchanged (turquoise and pink, RAIN / DROPLETZ, 雨粒の音, ripples round the footswitches, the
Greasy.wtf mark).

Files: `tools/face_geom.py` (positions), `face_paint.py` (the print), `desk_wood.py` (copy of the house asset),
`render_pedal.py` (Blender bake), `make_skin.py` (live parts and the deck), `tools/chassis/` (checked-in results).

To bake again (Blender 5.x; `build_all.py` never needs it):

    python tools/face_paint.py
    python tools/desk_wood.py
    blender -b -P tools/render_pedal.py -- --desk
    blender -b -P tools/render_pedal.py
    blender -b -P tools/render_pedal.py -- --deck

`face_paint.py` needs the Windows font Yu Gothic Bold for the kanji. `desk_albedo.png` / `desk_height.png` (6 MB) are
inputs of the bake only.

Checked on the PC only (previews and validator). Not installed, not seen on an MPC screen.
