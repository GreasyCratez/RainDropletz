#!/usr/bin/env python3
"""RainDropletz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

0.2.0: the same pedal made 3D (handbook references/pedal-3d-process.md and desk-and-margins.md). The turquoise box with
pink print is path traced by tools/render_pedal.py (Blender; the print is tools/face_paint.py) and stands on a
butcher-block desk (tools/desk_wood.py) with the SHIFT deck lying beside it. The plates and anchors.json are checked in
under tools/chassis/, so this script needs only Pillow and numpy. Live on the pedal: the four knob pointers (drawn in
each knob top's own plane from the anchors), the value windows, the three raindrop algorithm buttons, the MODE toggle,
the two lamps and the two footswitches. The raindrops are still there: rain printed under the name, beads of water on
the enamel, our kanji 雨粒の音 ("the sound of raindrops").

Four tabs (function keys):
  PEDAL   the pedal. Q-Link row 1 = TIME, MIX, FEEDBACK, CONTROL (the four knobs), row 2 = ON, ALGORITHM, MODE, TAP
          (the bottom strip). Beside it the SHIFT deck (what the pedal keeps under the held ON footswitch).
  SHIFT   the same screen; the Q-Links drive the deck: EFFECT GAIN, POST FB, LOW PASS, TAP DIV / LEVEL, TAILS.
  DIPS    RainDropletz's own dip switches (the original pedal has none), one pink bank of eight, two Q-Link rows of four.
  BENT    the circuit-bent board (tools/bent_board.py, shared by the family; tools/bent_spec.py).

One layout table drives both the TUI.json and the preview renders.

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import random
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, overlay_component)
import bent_board  # noqa: E402
import bent_spec   # noqa: E402

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402  positions on the pedal's face, shared with the painter and the bake

CHASSIS = os.path.join(HERE, "chassis")
with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/rd_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Time", "Mix", "Feedback", "Control", "Mode", "Algorithm", "On", "Tap",
          "Effect Gain", "Post Feedback", "Low Pass", "Tap Div", "Tails",
          "Spread", "Miso", "Lo-Fi", "Dirt", "Quantise", "Kill Dry", "Ping Pong", "Diffuse",
          "Starve", "Splash", "Drip", "Puddle", "Tear", "Flood", "RAM", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Mode": ["1", "2"], "Algorithm": ["Mod Delay", "Pitch Delay", "Reverb"], "Tap Div": ["x1", "x2", "x3", "x4"],
           "RAM": ["16b", "10b", "6b"]}
BOOLS = ["On", "Tap", "Tails", "Spread", "Miso", "Lo-Fi", "Dirt", "Quantise", "Kill Dry", "Ping Pong", "Diffuse", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette: the pedal's turquoise and pink
# ------------------------------------------------------------------------------------------------------------------
TEAL_HI = (58, 184, 174)
TEAL = (34, 160, 152)
TEAL_LO = (20, 124, 120)
INK = (10, 64, 64)               # the small dark print (jack labels)
PINK = (238, 132, 198)
PINK_HI = (252, 176, 218)
PINK_LO = (200, 92, 162)
SH_TOP, SH_BOT = (16, 62, 66), (7, 32, 36)      # SHIFT panel: the turquoise in shadow
SH_LINE = (120, 214, 204)
SH_TEXT = (224, 250, 246)
RED_LED = (255, 58, 52)
W, HT = 1280, 628
SS = 4

MARGIN = 26                      # wood showing round the deck
GAP = 22                         # wood between the pedal and the deck
NAME_DY, PILL_DY, VAL_H = 12, 22, 26
VAL_FONT = 22.0


def _pedal_right():
    """The pedal's right-most solid pixel on the screen, read off the plate."""
    a = np.asarray(Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA"))[..., 3]
    return int(np.where((a > 200).any(axis=0))[0].max())


PX = _pedal_right() + GAP        # the deck beside the pedal
PY = MARGIN
PW, PH = W - MARGIN - PX, HT - 2 * MARGIN
# the deck
SK = ANCH["deck"]["size"]        # the deck knob's strip cell (the pedal's own knob, rendered by itself)
SH_PITCH = (PW - 16) / 4.0
SH_COLS = [int(round(PX + 8 + SH_PITCH * (k + 0.5))) for k in range(4)]
SH_ROW1, SH_ROW2 = 164, 370
CHART_X = SH_COLS[2] - 52


def _homography(src, dst):
    a, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b += [u, v]
    return np.append(np.linalg.solve(np.array(a, float), np.array(b, float)), 1.0).reshape(3, 3)


_HOMO = _homography(((0, 0), (G.FW, 0), (G.FW, G.FH), (0, G.FH)), ANCH["face"])


def scr(u, v):
    """Face units -> screen pixels (the top of the pedal is a plane)."""
    p = _HOMO @ (u, v, 1.0)
    return int(round(p[0] / p[2])), int(round(p[1] / p[2]))


def font(path, size, variation=None):
    f = ImageFont.truetype(path, size)
    if variation:
        f.set_variation_by_name(variation)
    return f


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def text_width(text, fnt, track):
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    return sum(tmp.textlength(ch, font=fnt) for ch in text) + track * (len(text) - 1)


def rotated_text(text, fnt, fill, track=1.5, pad=4):
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    widths = [tmp.textlength(ch, font=fnt) for ch in text]
    total = int(sum(widths) + track * (len(text) - 1)) + 2 * pad
    asc, desc = fnt.getmetrics()
    im = Image.new("RGBA", (total, asc + desc + 2 * pad), (0, 0, 0, 0))
    tracked(ImageDraw.Draw(im), (pad, pad), text, fnt, fill, track, anchor="lt")
    return im.rotate(90, expand=True, resample=Image.BICUBIC)


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def linear(w, h, c1, c2, angle_deg=90):
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    proj = xx * dx + yy * dy
    lo, hi = proj.min(), proj.max()
    t = ((proj - lo) / max(1e-6, hi - lo))[:, :, None]
    c1a, c2a = np.array(c1, np.float32), np.array(c2, np.float32)
    return Image.fromarray(np.clip(c1a + (c2a - c1a) * t + 0.5, 0, 255).astype(np.uint8), "RGB")


class Layer:
    """with Layer(im) as d: ... draws on a transparent layer that is alpha-composited onto im on exit."""

    def __init__(self, im):
        self.im = im
        self.lyr = Image.new("RGBA", im.size, (0, 0, 0, 0))

    def __enter__(self):
        return ImageDraw.Draw(self.lyr)

    def __exit__(self, *a):
        self.im.alpha_composite(self.lyr)


# ------------------------------------------------------------------------------------------------------------------
# Live parts
# ------------------------------------------------------------------------------------------------------------------
def pointer_strip(a_, size, origin, frames=127, sweep=300.0, width=4.2):
    """The knob's white line: along its black shoulder outside the chrome cap, then down the fluted side where that side
    faces the camera. The plane comes from the projected anchor points, so the line turns in the plate's perspective."""
    c = np.array(a_["c"])
    ex, ey, ez = np.array(a_["ex"]) - c, np.array(a_["ey"]) - c, np.array(a_["ez"]) - c
    ox, oy = origin
    big = size * SS
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))

    def px(rho, ang, down=0.0):
        v = c + ex * (rho * math.sin(ang)) + ey * (rho * math.cos(ang)) + ez * down
        return ((v[0] - ox) * SS, (v[1] - oy) * SS)

    wd = width * SS
    white = (250, 250, 250, 255)
    for fi in range(frames):
        ang = math.radians(-sweep / 2 + sweep * fi / (frames - 1))
        im = Image.new("RGBA", (big, big), (255, 255, 255, 0))
        d = ImageDraw.Draw(im)
        facing = -math.cos(ang)
        if facing > 0.02:
            al = int(235 * min(1.0, facing / 0.35))
            d.line([px(0.86, ang), px(0.97, ang, 0.08), px(1.0, ang, 0.30)], fill=(222, 222, 222, al), width=int(wd * 0.8),
                   joint="curve")
        top = [px(G.CAP_K * 1.20, ang), px(0.87, ang)]
        d.line(top, fill=white, width=int(wd))
        for q in top:
            d.ellipse([q[0] - wd / 2, q[1] - wd / 2, q[0] + wd / 2, q[1] + wd / 2], fill=white)
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def deck_knob_strip(frames=127):
    """The deck's knob: the pedal's own, rendered by itself (chassis/deck_knob.png), with the same white line."""
    base = Image.open(os.path.join(CHASSIS, "deck_knob.png")).convert("RGBA").resize((SK, SK), Image.LANCZOS)
    pts = pointer_strip(ANCH["deck"]["knob"], SK, (0, 0), frames)
    strip = Image.new("RGBA", (SK, SK * frames), (0, 0, 0, 0))
    for fi in range(frames):
        im = base.copy()
        im.alpha_composite(frame(pts, fi, frames))
        strip.paste(im, (0, fi * SK))
    return strip


def feather(im, edge=6.0):
    """Fade a rendered patch into the plate at its border."""
    w, h = im.size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    e = np.minimum(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy))
    a = np.asarray(im.getchannel("A"), np.float32) * np.clip(e / edge, 0, 1)
    out = im.copy()
    out.putalpha(Image.fromarray(a.astype(np.uint8), "L"))
    return out


def mode_strip():
    """MODE: the mini toggle's bat rendered left (1) and right (2), one patch per frame."""
    _, _, w, h = ANCH["toggle"]
    strip = Image.new("RGBA", (MODE_S, MODE_S * 2), (0, 0, 0, 0))
    cut = ((w - MODE_S) // 2, (h - MODE_S) // 2)
    for k in range(2):
        im = Image.open(os.path.join(CHASSIS, "tog_mode_%d.png" % k)).convert("RGBA")
        im = im.crop((cut[0], cut[1], cut[0] + MODE_S, cut[1] + MODE_S))
        strip.paste(feather(im, 3.0), (0, k * MODE_S))
    return strip


def tails_strip():
    """TAILS: the same mini toggle on the deck, rendered by itself."""
    tw, th = ANCH["deck"]["toggle"]
    strip = Image.new("RGBA", (tw, th * 2), (0, 0, 0, 0))
    for k in range(2):
        im = Image.open(os.path.join(CHASSIS, "deck_tog_%d.png" % k)).convert("RGBA")
        strip.paste(im.resize((tw, th), Image.LANCZOS), (0, k * th))
    return strip


def led_strip(size):
    """Frame 0 is clear (the plate's dark lens shows), frame 1 the lit lens with its glow."""
    big = size * SS
    c = big / 2
    strip = Image.new("RGBA", (size, size * 2), (0, 0, 0, 0))
    im = Image.new("RGBA", (big, big), rgba(RED_LED, 0))
    ImageDraw.Draw(im).ellipse([c - big * 0.40, c - big * 0.40, c + big * 0.40, c + big * 0.40], fill=rgba(RED_LED, 170))
    im = im.filter(ImageFilter.GaussianBlur(big * 0.10))
    d = ImageDraw.Draw(im)
    r = G.LED_R * SS
    d.ellipse([c - r, c - r, c + r, c + r], fill=rgba(RED_LED))
    d.ellipse([c - r * 0.55, c - r * 0.60, c + r * 0.45, c + r * 0.40], fill=rgba(mix(RED_LED, (255, 255, 255), 0.55)))
    d.ellipse([c - r * 0.45, c - r * 0.55, c - r * 0.05, c - r * 0.20], fill=(255, 255, 255, 235))
    strip.paste(downsample(im, size, size), (0, size))
    return strip


def drop_text(im, k, lit):
    """MOD / PITCH / VERB across the round part of drop k; im's origin is the drop's patch."""
    x0, y0, w, h = ANCH["drops"][k]
    cx, cy = scr(G.ALGO_U[k], G.ALGO_V + 6)
    cx, cy = cx - x0, cy - y0 - 3                       # the dome stands a little proud of the face
    big = Image.new("RGBA", (w * SS, h * SS), (255, 255, 255, 0))
    d = ImageDraw.Draw(big)
    text = ("MOD", "PITCH", "VERB")[k]
    f = font(FONT_SEMI, 15 * SS)
    if not lit:
        tracked(d, ((cx + 0.6) * SS, (cy + 1.2) * SS), text, f, (0, 20, 22, 230), track=0.6 * SS)
    tracked(d, (cx * SS, cy * SS), text, f, (44, 10, 36, 255) if lit else (255, 226, 244, 255), track=0.6 * SS)
    im.alpha_composite(downsample(big, w, h))


def drop_on(k):
    x0, y0, w, h = ANCH["drops"][k]
    im = feather(Image.open(os.path.join(CHASSIS, "drop_%d.png" % k)).convert("RGBA"), 5.0)
    if im.size != (w, h):
        sys.exit("make_skin: tools/chassis/drop_%d.png does not match anchors.json: bake again" % k)
    drop_text(im, k, True)
    return im


def label_button(text, on, w, h, fg, hi_bg, hi_fg=(255, 255, 255), size=15):
    """A small lamp with a number or word: a dark capsule, lit pink when chosen."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    sh = Image.new("RGBA", big.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([SS * 3, SS * 4, w * SS - SS, h * SS - SS], radius=h * SS // 2, fill=(0, 20, 20, 130))
    big = Image.alpha_composite(big, sh.filter(ImageFilter.GaussianBlur(SS * 1.5)))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS * 2, SS * 2, w * SS - SS * 2, h * SS - SS * 3], radius=h * SS // 2 - SS * 3,
                        fill=rgba(hi_bg) if on else (10, 66, 68, 255), outline=rgba((255, 214, 238) if on else (90, 190, 182)),
                        width=SS)
    tracked(d, (w * SS / 2, h * SS / 2 - SS / 2), text, font(FONT_SEMI, size * SS), rgba(hi_fg if on else fg), track=1.2 * SS)
    return downsample(big, w, h)


def dip_switch(on, w, h):
    """One slot of the pink dip bank: dark recess, white slider (ON = slider down)."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    bw, bh = w * SS, h * SS
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=SS * 4, fill=rgba(PINK_LO))
    d.rounded_rectangle([SS * 2, SS * 2, bw - SS * 2, bh - SS * 2], radius=SS * 3, fill=(92, 24, 70, 255))
    d.rounded_rectangle([SS * 2, SS * 2, bw - SS * 2, SS * 12], radius=SS * 3, fill=(66, 14, 50, 255))     # the lip's shade
    sh = int(bh * 0.46)
    y0 = bh - SS * 6 - sh if on else SS * 4
    d.rounded_rectangle([SS * 5, y0 + SS * 5, bw - SS * 3, y0 + sh + SS * 5], radius=SS * 3, fill=(40, 6, 30, 255))
    body = linear(bw - SS * 8, sh, (255, 255, 255), (206, 198, 206), 90).convert("RGBA")
    m = Image.new("L", body.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, body.width - 1, body.height - 1], radius=SS * 3, fill=255)
    big.paste(body, (SS * 4, y0), m)
    d = ImageDraw.Draw(big)
    for k in range(3):
        yy = y0 + sh * (0.33 + 0.17 * k)
        d.line([(SS * 9, yy), (bw - SS * 9, yy)], fill=(178, 166, 178, 255), width=SS * 2)
        d.line([(SS * 9, yy + SS * 2), (bw - SS * 9, yy + SS * 2)], fill=(255, 255, 255, 255), width=SS)
    return downsample(big, w, h)


# ------------------------------------------------------------------------------------------------------------------
# Backgrounds
# ------------------------------------------------------------------------------------------------------------------
def desk():
    """Behind everything: the butcher-block desk, lit like the pedal (tools/chassis/desk.png)."""
    im = Image.open(os.path.join(CHASSIS, "desk.png")).convert("RGBA")
    if im.size != (W, HT):
        sys.exit("make_skin: tools/chassis/desk.png must be %dx%d" % (W, HT))
    return im


def sheet(w, h, top, bot, outline, radius=22):
    """A painted panel with a little thickness: the edges away from the key light are in shade."""
    im = linear(w, h, top, bot, 80).convert("RGBA")
    m = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * 2 - 1, h * 2 - 1], radius=radius * 2, fill=255)
    m = m.resize((w, h), Image.LANCZOS)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, outline=rgba(outline, 255), width=2)
    d.rounded_rectangle([3, 3, w - 4, h - 4], radius=radius - 3, outline=(255, 255, 255, 34), width=1)
    lip = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(lip).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, outline=(0, 10, 10, 255), width=3)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    la = np.asarray(lip, np.float32).copy()
    la[..., 3] *= np.clip(np.maximum((xx - (w - 60)) / 60.0, (yy - (h - 60)) / 60.0), 0.0, 1.0) * 0.7
    im = Image.alpha_composite(im, Image.fromarray(la.astype(np.uint8), "RGBA"))
    im.putalpha(m)
    return im


def lay_panel(im, pan, x, y):
    """Lay a panel on the desk: a tight contact shadow and a wider soft one, thrown right and down like the pedal's."""
    a = pan.getchannel("A")
    for dx, dy, blur, alpha in ((2, 3, 2.5, 150), (7, 10, 13, 115)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((18, 10, 4, alpha), (x + dx, y + dy), a)
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(pan, (x, y))


def draw_shift(im, active):
    lay_panel(im, sheet(PW, PH, SH_TOP, SH_BOT, SH_LINE), PX, PY)
    d = ImageDraw.Draw(im, "RGBA")
    mid = PX + PW // 2
    tracked(d, (mid, 48), "SHIFT  •  HOLD ON", font(FONT_SEMI, 26), rgba(PINK if active else SH_LINE), track=5)
    tracked(d, (mid, 71), "THE SHIFT LAYER  -  ALWAYS OPEN HERE", font(FONT_SEMI, 15), rgba(SH_LINE, 205), track=2.5)
    lab = font(FONT_SEMI, 19)
    tiny = font(FONT_MED, 14)
    names = ("EFFECT GAIN", "POST FB", "LOW PASS", "TAP DIV")
    under = ("TIME", "FEEDBACK", "MIX", "CONTROL")
    for k, cx in enumerate(SH_COLS):
        tracked(d, (cx, SH_ROW1 + SK // 2 + NAME_DY), names[k], lab, rgba(SH_TEXT), track=1.2)
        tracked(d, (cx, 94), "UNDER " + under[k], tiny, rgba(SH_LINE, 190), track=1.0)
    tracked(d, (SH_COLS[0], SH_ROW2 + SK // 2 + NAME_DY), "LEVEL", lab, rgba(SH_TEXT), track=1.2)
    tracked(d, (SH_COLS[1], 301), "TAILS", font(FONT_SEMI, 17), rgba(SH_LINE), track=2)
    tracked(d, (SH_COLS[0], 301), "UNDER MODE", tiny, rgba(SH_LINE, 190), track=1.0)
    for y in (288, 490):
        for xx in range(PX + 24, PX + PW - 24, 9):
            d.ellipse([xx - 1, y, xx + 1, y + 2], fill=rgba(SH_LINE, 70))
    # what CONTROL does: a little chart, MODE 1 / MODE 2 per algorithm
    tx, ty = CHART_X, 312
    wide = PX + PW - 16 - tx
    c1, c2 = tx + 56 + (wide - 56) * 0.25, tx + 56 + (wide - 56) * 0.75
    hf, cf = font(FONT_SEMI, 15), font(FONT_MED, 15)
    tracked(d, (tx + wide / 2, ty), "CONTROL  BY  MODE", font(FONT_SEMI, 16), rgba(PINK), track=2.0)
    tracked(d, (c1, ty + 27), "1", hf, rgba(SH_LINE), track=0)
    tracked(d, (c2, ty + 27), "2", hf, rgba(SH_LINE), track=0)
    rows = (("MOD", "LFO RATE", "LFO DEPTH"), ("PITCH", "INTERVAL", "AMOUNT"), ("VERB", "DECAY", "VERB MIX"))
    for k, (a, m1, m2) in enumerate(rows):
        y = ty + 58 + k * 32
        d.line([(tx, y - 16), (tx + wide, y - 16)], fill=rgba(SH_LINE, 45), width=1)
        d.polygon(G.drop_path(tx + 7, y + 1, 5.5, 24), fill=rgba(PINK))
        d.text((tx + 18, y), a, font=hf, fill=rgba(SH_TEXT), anchor="lm")
        tracked(d, (c1, y), m1, cf, rgba(SH_TEXT, 235), track=0.6)
        tracked(d, (c2, y), m2, cf, rgba(SH_TEXT, 235), track=0.6)
    notes = ["CONTROL sets the MODE you pick; the other one keeps its last value.",
             "TAILS on: the repeats ring on after ON switches the pedal off.",
             "TAP DIV multiplies the tapped tempo: x2 = two repeats per tap.",
             "Past 700 ms the repeats turn lo-fi and dirty (the Lo-Fi dip)."]
    for k, t in enumerate(notes):
        d.text((PX + 30, 508 + k * 22), t, font=font(FONT_MED, 16), fill=rgba(SH_TEXT, 215), anchor="lm")


def draw_pedal_tab(shift_active):
    """Desk, the deck with its shadow, then the pedal plate on top (its shadow lies on the desk and the deck's edge)."""
    im = desk()
    draw_shift(im, shift_active)
    plate = Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA")
    if plate.size != (W, HT):
        sys.exit("make_skin: tools/chassis/pedal.png must be %dx%d" % (W, HT))
    im.alpha_composite(plate)
    for k in range(3):                                   # the unlit drops' words
        x0, y0, w, h = ANCH["drops"][k]
        patch = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        drop_text(patch, k, False)
        im.alpha_composite(patch, (x0, y0))
    return im


# --- DIPS ---------------------------------------------------------------------------------------------------------
DIP_W, DIP_H, DIP_PITCH = 58, 112, 72
DIP_Y = 236
DIP_PARAMS = ["Spread", "Miso", "Lo-Fi", "Dirt", "Quantise", "Kill Dry", "Ping Pong", "Diffuse"]
DIP_LEGENDS = ["SPREAD", "MISO", "LO-FI", "DIRT", "QUANTISE", "KILL DRY", "PING PONG", "DIFFUSE"]
BLOCK_W = 8 * DIP_PITCH + 24
BLOCK_X = (W - BLOCK_W) // 2


def dip_x(k):
    return BLOCK_X + 12 + k * DIP_PITCH + (DIP_PITCH - DIP_W) // 2


DIP_NOTES = [
    ("SPREAD", "Right repeats a little later than the left (the pedal's own stereo offset)  - on"),
    ("MISO", "Mono in, stereo out: both delay lines hear the sum of the inputs"),
    ("LO-FI", "Repeats past 700 ms lose bits and bandwidth, as on the pedal  - on"),
    ("DIRT", "Hotter chip saturation in the feedback loop"),
    ("QUANTISE", "PITCH interval in whole semitones (the pedal's is free)"),
    ("KILL DRY", "Wet only, for a send / return"),
    ("PING PONG", "Feedback crosses left <> right"),
    ("DIFFUSE", "Repeats smear into a soft wash"),
]


def draw_dips_tab():
    im = desk()
    pw, ph = W - 2 * MARGIN, HT - 2 * MARGIN
    pan = sheet(pw, ph, mix(TEAL, (0, 0, 0), 0.08), mix(TEAL, (0, 0, 0), 0.58), TEAL_HI)
    # soft rain over the panel
    rnd = random.Random(3)
    rain = Image.new("RGBA", pan.size, (0, 0, 0, 0))
    rd_ = ImageDraw.Draw(rain)
    for _ in range(70):
        x, y = rnd.uniform(6, pw - 6), rnd.uniform(6, ph - 28)
        ln = rnd.uniform(8, 22)
        rd_.line([(x, y), (x - 2, y + ln)], fill=(255, 255, 255, rnd.randint(14, 34)), width=1)
    alpha = pan.getchannel("A")
    pan.alpha_composite(rain)
    pan.putalpha(alpha)
    lay_panel(im, pan, MARGIN, MARGIN)
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (W / 2, 56), "DIP SWITCHES", font(FONT_SEMI, 28), rgba(PINK_HI), track=5)
    tracked(d, (W / 2, 84), "RAINDROPLETZ'S OWN  -  THE ORIGINAL PEDAL HAS NONE  -  SAVED WITH EACH PROGRAM", font(FONT_MED, 15),
            (230, 252, 248, 215), track=2)
    lab = font(FONT_SEMI, 17)
    bx = BLOCK_X
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([bx + 6, DIP_Y - 18 + 10, bx + BLOCK_W + 6, DIP_Y + DIP_H + 40 + 10], radius=10,
                                         fill=(0, 10, 10, 190))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
    body = linear(BLOCK_W, DIP_H + 58, PINK_HI, PINK, 90).convert("RGBA")
    m = Image.new("L", body.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, body.size[0] - 1, body.size[1] - 1], radius=10, fill=255)
    im.paste(body, (bx, DIP_Y - 18), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([bx, DIP_Y - 18, bx + BLOCK_W - 1, DIP_Y + DIP_H + 39], radius=10, outline=rgba(PINK_LO), width=2)
    d.line([(bx + 8, DIP_Y - 16), (bx + BLOCK_W - 8, DIP_Y - 16)], fill=(255, 230, 244, 255), width=2)
    d.line([(bx + 8, DIP_Y + DIP_H + 37), (bx + BLOCK_W - 8, DIP_Y + DIP_H + 37)], fill=(150, 60, 122, 255), width=3)
    for k in range(8):
        x = dip_x(k)
        tracked(d, (x + DIP_W / 2, DIP_Y - 12), str(k + 1), font(FONT_SEMI, 14), (90, 20, 66, 230), track=0)
        t = rotated_text(DIP_LEGENDS[k], lab, (240, 254, 252, 255), track=1.4)
        im.alpha_composite(t, (int(x + DIP_W / 2 - t.width / 2), DIP_Y - 28 - t.height))
    tracked(d, (bx + BLOCK_W / 2, DIP_Y + DIP_H + 22), "ON", font(FONT_SEMI, 13), (90, 20, 66, 230), track=3)
    d.text((bx - 42, DIP_Y + 6), "OFF", font=font(FONT_SEMI, 15), fill=(240, 254, 252, 255))
    d.text((bx - 36, DIP_Y + DIP_H - 24), "ON", font=font(FONT_SEMI, 15), fill=(240, 254, 252, 255))
    # a drop on each side of the bank
    for x in (bx - 90, bx + BLOCK_W + 90):
        d.polygon(G.drop_path(x, DIP_Y + 52, 16, 40), fill=rgba(PINK, 230))
        d.ellipse([x - 7, DIP_Y + 50, x - 2, DIP_Y + 58], fill=(255, 236, 246, 220))
    nf, bf = font(FONT_MED, 16), font(FONT_SEMI, 16)
    y0 = DIP_Y + DIP_H + 88
    for i, (k, txt) in enumerate(DIP_NOTES):
        col, row = i // 4, i % 4
        x = 60 + col * 610
        y = y0 + row * 28
        d.text((x, y), k, font=bf, fill=rgba(PINK_HI))
        d.text((x + 100, y), txt, font=nf, fill=(232, 250, 246, 235))
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
TOG = 66
MODE_S = 54                      # the MODE toggle's cell: its rendered patch trimmed to the bat's reach
HIT = 48                         # the smallest touch cell
FS_HIT = 86


def face_widgets():
    wg = []
    for name in ("Time", "Mix", "Feedback", "Control"):
        u, v, r, _ = G.KNOBS[name]
        cx, cy = (int(round(a)) for a in ANCH["knobs"][name]["c"])
        s = 2 * int(round(r * 1.22))                                 # the pointer's strip
        vx, vy = scr(u, v + r + G.PILL_DY)
        vw = G.PILL_W[name] - 8
        x0 = min(cx - s // 2, vx - vw // 2)
        y0 = cy - s // 2
        x1 = max(cx + s // 2, vx - vw // 2 + vw)
        y1 = max(cy + s // 2, vy - VAL_H // 2 + VAL_H)
        wg.append(dict(kind="face", param=name, x=x0, y=y0, w=x1 - x0, h=y1 - y0, s=s, kx=cx - s // 2 - x0, ky=0,
                       vx=vx - vw // 2 - x0, vy=vy - VAL_H // 2 - y0, vw=vw, vcol=(10, 52, 52),
                       strip="face_%s.png" % name.lower()))
    for k in range(3):
        x, y, w, h = ANCH["drops"][k]
        # the touch cell is the drop itself (the lit picture's soft border is trimmed, so neighbours never overlap)
        wg.append(dict(kind="legend", param="Algorithm", idx=k, n=3, x=x + 3, y=y + 3, w=w - 6, h=h - 6, img="algo_%d" % k))
    tx, ty, tw, th = ANCH["toggle"]
    wg.append(dict(kind="lever", param="Mode", cx=tx + tw // 2, cy=ty + th // 2, size=MODE_S, strip="tog_mode.png", frames=2))
    for k, t in enumerate(("1", "2")):
        cx, cy = scr(*G.MODE_LEG[k])
        wg.append(dict(kind="legend", param="Mode", idx=k, n=2, x=cx - HIT // 2, y=cy - HIT // 2, w=HIT, h=HIT,
                       art=(G.MODE_LEG_W, G.MODE_LEG_H), img="lg_mode_%d" % k, text=t, fg=PINK_HI, hi=PINK, hfg=(30, 16, 34),
                       size=17))
    for p in ("On", "Tap"):
        lx, ly = (int(round(a)) for a in ANCH["leds"][p])
        wg.append(dict(kind="led", param=p, cx=lx, cy=ly, size=34, strip="led_red.png", frames=2))
        fx, fy = (int(round(a)) for a in ANCH["footswitch"][p])
        wg.append(dict(kind="stomp", param=p, cx=fx, cy=fy, size=FS_HIT))
    # SHIFT deck
    for p, cx in zip(("Effect Gain", "Post Feedback", "Low Pass", "Tap Div"), SH_COLS):
        wg.append(dict(kind="knob", param=p, cx=cx, cy=SH_ROW1, size=SK, strip="knob_deck.png", pill=PILL_DY, pw=112,
                       vcol=SH_TEXT, pillcol=(4, 20, 24, 235)))
    wg.append(dict(kind="knob", param="Level", cx=SH_COLS[0], cy=SH_ROW2, size=SK, strip="knob_deck.png", pill=PILL_DY, pw=112,
                   vcol=SH_TEXT, pillcol=(4, 20, 24, 235)))
    wg.append(dict(kind="lever", param="Tails", cx=SH_COLS[1], cy=SH_ROW2 - 10, size=TOG, strip="tog_tails.png", frames=2))
    for k, t in enumerate(("OFF", "ON")):
        wg.append(dict(kind="legend", param="Tails", idx=k, n=2, x=SH_COLS[1] - 62 + 64 * k, y=SH_ROW2 + 31, w=60, h=HIT,
                       art=(60, 30), img="lg_tails_%d" % k, text=t, fg=SH_LINE, hi=PINK, hfg=(30, 16, 34), size=16))
    return wg


def tall_keys(layout):
    """bent_board's layout with its segmented keys in HIT px high cells, centred where they were."""
    def wrapped(ctl, row, col):
        out = layout(ctl, row, col)
        for wd in out:
            if wd["kind"] == "bseg":
                wd["y"] -= (HIT - wd["h"]) // 2
                wd["h"] = HIT
        return out
    return wrapped


def dips_widgets():
    return [dict(kind="dip", param=p, x=dip_x(k), y=DIP_Y, w=DIP_W, h=DIP_H) for k, p in enumerate(DIP_PARAMS)]


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", handle="Data"):
    return Obj([("version", 1),
                ("textStyle", obj(("version", 1),
                                  ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                                  ("colour", colour), ("justification", just), ("case", "Original"))),
                ("type", kind), ("handleName", handle)])


def focus_child(w, h, accent=PINK):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay="knob overlay"):
    return [action("Mouse Down", "Q-Link", "Data", ""), action("Double Click", "Show Overlay", "Data", overlay),
            action("Enter Pressed", "Show Overlay", "Data", overlay)]


def cell_w(size):
    return max(size + 40, 140)


def knob_cell_def(strip, size, vcol, pill_dy, pw):
    w = cell_w(size)
    h = size + pill_dy + VAL_H
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, 127), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(vcol), VAL_FONT), "%d %d %d %d" % ((w - pw) // 2, size + pill_dy, pw, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts(), children, "00000000"), w, h


def face_cell_def(wd):
    """A knob on the pedal: only its pointer line turns, the value sits in the window printed under its name."""
    children = [focus_child(wd["w"], wd["h"]),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d %d %d %d" % (wd["kx"], wd["ky"], wd["s"], wd["s"]),
                      "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(wd["vcol"]), VAL_FONT), "%d %d %d %d" % (wd["vx"], wd["vy"], wd["vw"], VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts(), children, "00000000")


def lever_def(strip, size, frames):
    children = [focus_child(size, size),
                entry("lever", "Knob", knob_filmstrip_data(strip, frames, drag="Horizontal"), "0 0 %d %d" % (size, size),
                      "No", "Show", "Always")]
    return component_definition(acts(), children, "00000000")


cell_defs_size = {}


def cell_name(wd):
    return "knob_%d_%d_%s" % (wd["size"], wd["pw"], argb(wd["vcol"]))


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        cw = cell_w(wd["size"])
        return wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, wd["size"] + wd["pill"] + VAL_H
    if k in ("lever", "stomp", "led"):
        s = wd.get("size", TOG)
        return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s
    return wd["x"], wd["y"], wd["w"], wd["h"]


def rect_around(params, pad=10, widgets=None):
    boxes = [widget_box(wd) for wd in (widgets or face_widgets()) if wd["param"] in params]
    l = min(b[0] for b in boxes) - pad
    t = min(b[1] for b in boxes) - pad
    r = max(b[0] + b[2] for b in boxes) + pad
    b_ = max(b[1] + b[3] for b in boxes) + pad
    return (l, t, r - l, b_ - t)


def qrects():
    """Q-Link rectangles per tab, one per row of four (RowTopDown)."""
    pedal1 = rect_around(("Time", "Mix", "Feedback", "Control"), pad=24)   # wide enough to hold the arcs and the lettering
    l, t, w, h = pedal1
    pedal1 = (l, t + 7, w, h - 7)                                            # clear of the jacks' arrows
    pedal2 = rect_around(("On", "Algorithm", "Mode", "Tap"), pad=6)
    shift1 = rect_around(("Effect Gain", "Post Feedback", "Low Pass", "Tap Div"))
    shift2 = rect_around(("Level", "Tails"))
    dips = []
    for g in range(2):
        x0 = dip_x(4 * g) - 6
        x1 = dip_x(4 * g + 3) + DIP_W + 6
        dips.append((x0, DIP_Y - 6, x1 - x0, DIP_H + 12))
    return {"PEDAL": [pedal1, pedal2], "SHIFT": [shift1, shift2], "DIPS": dips}


def rs(r):
    return "%d %d %d %d" % r


def build_tui(cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff5e4330"                                  # the desk's brown, so a late picture never flashes grey
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), "ff0c1e22")))

    def children_for(widgets):
        ch = []
        for wd in widgets:
            p = wd["param"]
            remap = [("Data", H(p))]
            k = wd["kind"]
            if k == "knob":
                name = cell_name(wd)
                cw, chh = cell_defs_size[name]
                ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, chh), "Yes", "Hide", "Always", remap=remap))
            elif k == "face":
                ch.append(entry(p, "face_%s" % p.lower(), obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % widget_box(wd), "Yes", "Hide", "Always", remap=remap))
            elif k == "lever":
                s = wd["size"]
                ch.append(entry(p + " lever", "lever_%s" % wd["strip"].split(".")[0], obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "Yes", "Hide", "Always", remap=remap))
            elif k == "legend":
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", wd["idx"], wd["n"]),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
            elif k == "stomp":
                s = wd["size"]
                # the switch itself is in the plate; the button over it is clear (the lamp shows the state)
                ch.append(entry(p, "Button", button_data("stomp_blank.png", "stomp_blank.png", 1, 1),
                                "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always", remap=remap))
            elif k == "led":
                s = wd["size"]
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                            ("numFrames", wd["frames"]), ("handleName", "Data"))
                ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always",
                                remap=remap))
            elif k == "dip":
                ch.append(entry(p, "Button", button_data("dip_on.png", "dip_off.png", 1, 1),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        return ch

    q = qrects()
    tabs = []
    for name, fk, bg, widgets in (("PEDAL", 0, "bg_pedal.png", face_widgets()), ("SHIFT", 1, "bg_shift.png", face_widgets()),
                                  ("DIPS", 2, "bg_dips.png", dips_widgets())):
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(widgets), bgc, bg_image=bg)),
                        ("qlinkBoundsData", [rs(r) for r in q[name]])))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 3), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, "ff0c1e22", bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = [obj(("key", H(n)), ("value", list(ch))) for n, ch in CHOICES.items()]
    replacements += [obj(("key", H(n)), ("value", ["Off", "On"])) for n in BOOLS if n != "Tap"]
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def build_qlinks():
    def qmap_rows(rows):
        m = {}
        for r, params in enumerate(rows):
            for c, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                   ("Q-Links", qmap_rows([["Time", "Mix", "Feedback", "Control"], ["On", "Algorithm", "Mode", "Tap"]]))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                   ("Q-Links", qmap_rows([["Effect Gain", "Post Feedback", "Low Pass", "Tap Div"], ["Level", "Tails"]]))),
               obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "RowTopDown"), ("Q-Links", qmap_rows([DIP_PARAMS[:4], DIP_PARAMS[4:]]))),
               obj(("Tab", 4), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                   ("Q-Links", qmap_rows(bent_board.qlink_rows(bent_spec.SPEC))))]
    prog = qmap_rows([["Time", "Mix", "Feedback", "Control"], ["Effect Gain", "Post Feedback", "Low Pass", "Level"],
                      ["Algorithm", "Mode", "On", "Tails"], ["Starve", "Puddle", "Tear", "Flood"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Layout check: nothing overlaps, nothing leaves the page, every Q-Link frame holds only its own row
# ------------------------------------------------------------------------------------------------------------------
def check_layout():
    errs = []
    fw = face_widgets()
    boxes = [(wd, widget_box(wd)) for wd in fw]
    for i, (a, ba) in enumerate(boxes):
        if ba[0] < 0 or ba[1] < 0 or ba[0] + ba[2] > W or ba[1] + ba[3] > HT:
            errs.append("off page: %s %s" % (a["param"], ba))
        for b, bb_ in boxes[i + 1:]:
            if a["kind"] == "led" or b["kind"] == "led":
                continue
            ox = min(ba[0] + ba[2], bb_[0] + bb_[2]) - max(ba[0], bb_[0])
            oy = min(ba[1] + ba[3], bb_[1] + bb_[3]) - max(ba[1], bb_[1])
            if ox > 4 and oy > 4:
                errs.append("overlap: %s %s / %s %s" % (a["param"], ba, b["param"], bb_))
    q = qrects()
    rows = {"PEDAL": [["Time", "Mix", "Feedback", "Control"], ["On", "Algorithm", "Mode", "Tap"]],
            "SHIFT": [["Effect Gain", "Post Feedback", "Low Pass", "Tap Div"], ["Level", "Tails"]]}
    for tab, rr in rows.items():
        for rect, params in zip(q[tab], rr):
            x, y, w, h = rect
            for wd, b in boxes:
                inside = b[0] >= x and b[1] >= y and b[0] + b[2] <= x + w and b[1] + b[3] <= y + h
                cut = b[0] < x + w and x < b[0] + b[2] and b[1] < y + h and y < b[1] + b[3] and not inside
                if wd["param"] in params and not inside:
                    errs.append("%s: %s not inside its Q-Link frame" % (tab, wd["param"]))
                if cut and wd["kind"] != "led":
                    errs.append("%s: frame %s cuts %s %s" % (tab, rect, wd["param"], b))
                if inside and wd["param"] not in params and wd["kind"] != "led":
                    errs.append("%s: %s sits inside another row's frame" % (tab, wd["param"]))
    if errs:
        sys.exit("make_skin layout check:\n  " + "\n  ".join(errs))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 0.8, "Time": 0.6, "Mix": 0.4, "Feedback": 0.45, "Control": 0.45, "Mode": 0, "Algorithm": 1, "On": 1, "Tap": 0,
        "Effect Gain": 0.5, "Post Feedback": 0.3, "Low Pass": 0.8, "Tap Div": 0, "Tails": 1, "Spread": 1, "Lo-Fi": 1, "Diffuse": 1}
DEMO_TEXT = {"Level": "+0.0 dB", "Time": "380 ms", "Mix": "40 %", "Feedback": "45 %", "Control": "+12.0 st",
             "Effect Gain": "+0.0 dB", "Post Feedback": "30 %", "Low Pass": "8.4 kHz", "Tap Div": "x1"}


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    return float(v)


def render_preview(bg, widgets, assets, qrect=None):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 21)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            s = wd["size"]
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * 126)), 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py_ = wd["cy"] - s // 2 + s + wd["pill"]
            tracked(d, (wd["cx"], py_ + VAL_H / 2), DEMO_TEXT.get(p, ""), vf, rgba(wd["vcol"]), track=0.5)
        elif k == "face":
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * 126)), 127), (wd["x"] + wd["kx"], wd["y"] + wd["ky"]))
            tracked(d, (wd["x"] + wd["vx"] + wd["vw"] / 2, wd["y"] + wd["vy"] + VAL_H / 2), DEMO_TEXT.get(p, ""), vf,
                    rgba(wd["vcol"]), track=0.3)
        elif k == "lever":
            s = wd["size"]
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * (wd["frames"] - 1))), wd["frames"]),
                               (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "legend":
            on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k == "led":
            s = wd["size"]
            im.alpha_composite(frame(assets[wd["strip"]], int(DEMO.get(p, 0)), wd["frames"]), (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "dip":
            im.alpha_composite(assets["dip_on.png" if DEMO.get(p, 0) else "dip_off.png"], (wd["x"], wd["y"]))
    for r in (qrect or []):
        x, y, w, h = r
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    check_layout()
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    for wd in face_widgets():
        if wd["kind"] == "face":
            origin = (wd["x"] + wd["kx"], wd["y"] + wd["ky"])
            save(wd["strip"], pointer_strip(ANCH["knobs"][wd["param"]], wd["s"], origin))
    save("knob_deck.png", deck_knob_strip())
    save("tog_mode.png", mode_strip())
    save("tog_tails.png", tails_strip())
    save("stomp_blank.png", Image.new("RGBA", (FS_HIT, FS_HIT), (0, 0, 0, 0)))
    save("led_red.png", led_strip(34))
    for wd in face_widgets():
        if wd["kind"] != "legend":
            continue
        if wd["param"] == "Algorithm":
            save(wd["img"] + "_on.png", drop_on(wd["idx"]).crop((3, 3, 3 + wd["w"], 3 + wd["h"])))
            save(wd["img"] + "_off.png", Image.new("RGBA", (wd["w"], wd["h"]), (0, 0, 0, 0)))
        else:
            for on in (0, 1):
                aw, ah = wd["art"]
                cell = Image.new("RGBA", (wd["w"], wd["h"]), (0, 0, 0, 0))
                cell.alpha_composite(label_button(wd["text"], on, aw, ah, wd["fg"], wd["hi"], wd["hfg"], wd["size"]),
                                     ((wd["w"] - aw) // 2, (wd["h"] - ah) // 2))
                save(wd["img"] + ("_on.png" if on else "_off.png"), cell)
    save("dip_on.png", dip_switch(True, DIP_W, DIP_H))
    save("dip_off.png", dip_switch(False, DIP_W, DIP_H))

    def pill_img(pw, col):
        big = Image.new("RGBA", (pw * SS, VAL_H * SS), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle([0, 0, pw * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=col,
                                              outline=rgba(SH_LINE, 90), width=SS)
        return downsample(big, pw, VAL_H)

    bg_pedal, bg_shift, bg_dips = draw_pedal_tab(False), draw_pedal_tab(True), draw_dips_tab()
    for bg in (bg_pedal, bg_shift):      # the deck's value windows are printed into the backgrounds
        for wd in face_widgets():
            if wd["kind"] == "knob":
                bg.alpha_composite(pill_img(wd["pw"], wd["pillcol"]),
                                   (wd["cx"] - wd["pw"] // 2, wd["cy"] - wd["size"] // 2 + wd["size"] + wd["pill"]))
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_shift.png", bg_shift), ("bg_dips.png", bg_dips)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        if n.startswith("bend_seg_"):
            cell = Image.new("RGBA", (im.width, HIT), (0, 0, 0, 0))
            cell.alpha_composite(im.convert("RGBA"), (0, (HIT - im.height) // 2))
            im = cell
        save(n, im)
    bent_board.control_layout = tall_keys(bent_board.control_layout)      # for the TUI and the preview from here on

    cell_defs = {}
    for wd in face_widgets():
        if wd["kind"] == "knob":
            name = cell_name(wd)
            if name not in cell_defs:
                cd, cw, chh = knob_cell_def(wd["strip"], wd["size"], wd["vcol"], wd["pill"], wd["pw"])
                cell_defs[name] = cd
                cell_defs_size[name] = (cw, chh)
        if wd["kind"] == "face":
            cell_defs["face_%s" % wd["param"].lower()] = face_cell_def(wd)
        if wd["kind"] == "lever":
            cell_defs["lever_%s" % wd["strip"].split(".")[0]] = lever_def(wd["strip"], wd["size"], wd["frames"])
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_tui(cell_defs)) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        q = qrects()
        for name, bg, wg, qr in (("PEDAL", bg_pedal, face_widgets(), q["PEDAL"]), ("SHIFT", bg_shift, face_widgets(), q["SHIFT"]),
                                 ("DIPS", bg_dips, dips_widgets(), q["DIPS"])):
            render_preview(bg, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "RainDropletz - %s.png" % name))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "RainDropletz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
