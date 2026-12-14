#!/usr/bin/env python3
"""RainDropletz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The look follows the Raindrops pedal's colours: a turquoise enclosure with pink print, black knurled knobs with chrome
caps in pink arcs, two chrome footswitches with red LEDs. Rain falls from the lettering, ripples spread round the
footswitches, the algorithm buttons are raindrops, and the face carries the kanji 雨粒の音 ("the sound of raindrops").

Four tabs (function keys):
  PEDAL   the pedal face. Q-Link row 1 = TIME, MIX, FEEDBACK, CONTROL (the four knobs), row 2 = ON, ALGORITHM, MODE,
          TAP (the bottom strip). To its right the SHIFT panel (what the pedal keeps under the held ON footswitch).
  SHIFT   the same screen; the Q-Links drive the SHIFT panel: EFFECT GAIN, POST FB, LOW PASS, TAP DIV / LEVEL, TAILS.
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

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, overlay_component)
import bent_board  # noqa: E402
import bent_spec   # noqa: E402

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")
FONT_KANJI = r"C:\Windows\Fonts\YuGothB.ttc"     # baked into the PNG only (like bent_board's Arial Black)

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
BG_TOP, BG_BOT = (12, 26, 30), (4, 10, 12)
W, HT = 1280, 628
SS = 4

FACE_X, SH_X, PANEL_W = 10, 658, 612
NAME_DY, PILL_DY, VAL_H = 10, 22, 22
# face geometry (screen coordinates)
TIME_C, TIME_S = (150, 150), 120
MIX_C = (330, 262)
FB_C = (140, 338)
CTL_C = (520, 338)
KNOB = 96
KANJI_C = (330, 398)
BOT_Y0 = 448                      # bottom strip (Q-Link row 2)
LED_Y = 480
FS_Y, FS = 560, 86
ON_X, TAP_X = 100, 540
ALGO_X = (204, 272, 340)
ALGO_Y, ALGO_W, ALGO_H = 502, 62, 84
MODE_X, MODE_Y = 434, 526
# SHIFT panel
SK = 88
SH_ROW1, SH_ROW2 = 132, 392
SH_COLS = [SH_X + 90 + 144 * k for k in range(4)]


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


def crate_mark(im, x, y, s, col, a=255):
    """Our mark's record crate, filled: two sleeves standing in a slatted crate with a hand hole. Top left at x, y; it
    is 32 x 30 units of s pixels. Drawn at 4 x into a mask and laid on im (RGB or RGBA) in col."""
    k = 4
    u = s * k
    w, h = int(32 * u) + k, int(30 * u) + k
    m = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(m)
    md.rectangle([6 * u, 0, 26 * u, 6 * u], fill=255)                                     # the sleeves
    md.rectangle([2 * u, 4 * u, 30 * u, 10 * u], fill=255)
    md.rectangle([0, 9 * u, 32 * u, 30 * u], fill=255)                                     # the crate
    for j in range(3):
        md.rectangle([3 * u, (13 + j * 6) * u, 29 * u, (14.5 + j * 6) * u], fill=0)         # slats
    md.rounded_rectangle([11 * u, 11 * u, 21 * u, 14 * u], radius=u, fill=0)              # hand hole
    m = m.resize((max(1, w // k), max(1, h // k)), Image.LANCZOS)
    m = m.point(lambda v: v * a // 255)
    pos = (int(round(x)), int(round(y)))
    if im.mode == "RGBA":
        lay = Image.new("RGBA", m.size, tuple(col[:3]) + (0,))
        lay.putalpha(m)
        im.alpha_composite(lay, pos)
    else:
        im.paste(tuple(col[:3]), pos + (pos[0] + m.width, pos[1] + m.height), m)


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


def radial(size, inner, outer, centre=(0.5, 0.5), power=1.0):
    im = Image.new("RGB", (size, size))
    px = im.load()
    cx, cy = centre[0] * size, centre[1] * size
    r = size / 2
    for y in range(size):
        for x in range(size):
            px[x, y] = mix(inner, outer, min(1.0, math.hypot(x - cx, y - cy) / r) ** power)
    return im


def linear(w, h, c1, c2, angle_deg=90):
    im = Image.new("RGB", (w, h))
    px = im.load()
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    proj = [x * dx + y * dy for x, y in ((0, 0), (w, 0), (0, h), (w, h))]
    lo, hi = min(proj), max(proj)
    for y in range(h):
        for x in range(w):
            px[x, y] = mix(c1, c2, (x * dx + y * dy - lo) / (hi - lo))
    return im


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


class Layer:
    """with Layer(im) as d: ... draws on a transparent layer that is alpha-composited onto im on exit."""

    def __init__(self, im):
        self.im = im
        self.lyr = Image.new("RGBA", im.size, (0, 0, 0, 0))

    def __enter__(self):
        return ImageDraw.Draw(self.lyr)

    def __exit__(self, *a):
        self.im.alpha_composite(self.lyr)


def chrome(big, r, cx, cy, light=(245, 245, 248), dark=(120, 118, 124), angle=60):
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    layer.paste(linear(big, big, light, dark, angle), (0, 0), circle_mask(big, r, cx, cy))
    return layer


def drop_path(cx, cy, r, n=48):
    """A raindrop outline: round at the bottom, pointed at the top; (cx, cy) is the centre of the round part."""
    pts = []
    for k in range(n):
        t = 2 * math.pi * k / n
        x = cx + r * 1.08 * math.sin(t) * abs(math.sin(t / 2)) ** 1.2
        y = cy - r * 1.55 * math.cos(t) * (0.55 if math.cos(t) < 0 else 1.0) + r * 0.0
        pts.append((x, y))
    return pts


# ------------------------------------------------------------------------------------------------------------------
# Hardware pieces
# ------------------------------------------------------------------------------------------------------------------
def knob_strip(size, frames=127, sweep=300.0):
    """The pedal's knob: black knurled skirt, brushed chrome cap, a white indicator line on the skirt."""
    big = size * SS
    c, cy = big / 2, big * 0.48
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.07, big * 0.12, big * 0.97, big * 1.0], fill=(0, 20, 20, 150))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(big * 0.035)))
    rim_r = big * 0.45
    skirt = radial(big, (64, 64, 68), (14, 14, 16), centre=(0.38, 0.32), power=0.8)
    base.paste(skirt, (0, 0), circle_mask(big, rim_r, c, cy))
    # knurling: 40 ridges round the skirt, lit from the top left
    with Layer(base) as d:
        for k in range(40):
            a = 2 * math.pi * k / 40
            lit = math.cos(a + 2.3)
            col = (150, 150, 156, int(50 + 70 * max(0, lit))) if lit > -0.2 else (0, 0, 0, 110)
            r0, r1 = rim_r * 0.70, rim_r * 0.995
            d.line([(c + math.cos(a) * r0, cy + math.sin(a) * r0), (c + math.cos(a) * r1, cy + math.sin(a) * r1)], fill=col,
                   width=int(SS * 1.3))
    ImageDraw.Draw(base).ellipse([c - rim_r, cy - rim_r, c + rim_r, cy + rim_r], outline=(0, 0, 0, 255), width=int(SS * 1.2))
    # chrome cap with brushed rings
    cap_r = big * 0.235
    cap = radial(big, (250, 250, 252), (150, 152, 160), centre=(0.42, 0.38), power=1.2)
    base.paste(cap, (0, 0), circle_mask(big, cap_r, c, cy))
    with Layer(base) as d:
        for k in range(6):
            rr = cap_r * (0.2 + 0.13 * k)
            d.ellipse([c - rr, cy - rr, c + rr, cy + rr], outline=(255, 255, 255, 22), width=SS)
        d.ellipse([c - cap_r, cy - cap_r, c + cap_r, cy + cap_r], outline=(90, 90, 98, 255), width=int(SS * 1.1))
        d.arc([c - cap_r * 0.86, cy - cap_r * 0.86, c + cap_r * 0.86, cy + cap_r * 0.86], 200, 300, fill=(255, 255, 255, 170), width=SS * 2)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        ang = math.radians(-90 - sweep / 2 + sweep * v)
        im = base.copy()
        dd = ImageDraw.Draw(im)
        p0 = (c + math.cos(ang) * cap_r * 1.05, cy + math.sin(ang) * cap_r * 1.05)
        p1 = (c + math.cos(ang) * rim_r * 0.94, cy + math.sin(ang) * rim_r * 0.94)
        w_ = big * 0.05
        dd.line([p0, p1], fill=(250, 250, 250, 255), width=int(w_))
        for p in (p0, p1):
            dd.ellipse([p[0] - w_ / 2, p[1] - w_ / 2, p[0] + w_ / 2, p[1] + w_ / 2], fill=(250, 250, 250, 255))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def toggle_strip(size, positions):
    """Mini bat toggle seen from above (chrome nut and bat). positions: -1 left, 1 right per frame."""
    big = size * SS
    c = big / 2
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - big * 0.30 + SS * 2, c - big * 0.30 + SS * 4, c + big * 0.30 + SS * 2, c + big * 0.30 + SS * 4],
                               fill=(0, 20, 20, 120))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(SS * 3)))
    pts = [(c + big * 0.32 * math.cos(math.radians(60 * k + 30)), c + big * 0.32 * math.sin(math.radians(60 * k + 30))) for k in range(6)]
    nut = linear(big, big, (236, 236, 240), (118, 118, 126), 50)
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(pts, fill=255)
    base.paste(nut, (0, 0), m)
    ImageDraw.Draw(base).polygon(pts, outline=(80, 80, 88, 255), width=SS)
    base = Image.alpha_composite(base, chrome(big, big * 0.19, c, c, (214, 214, 220), (84, 84, 92)))
    ImageDraw.Draw(base).ellipse([c - big * 0.12, c - big * 0.12, c + big * 0.12, c + big * 0.12], fill=(30, 30, 34, 255))
    strip = Image.new("RGBA", (size, size * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        im = base.copy()
        dd = ImageDraw.Draw(im)
        tip = (c + pos * big * 0.31, c)
        for k in range(14, 0, -1):
            t = k / 14
            w_ = big * (0.07 + 0.04 * (1 - t))
            px_ = c + (tip[0] - c) * t
            dd.ellipse([px_ - w_, c - w_, px_ + w_, c + w_], fill=rgba(mix((250, 250, 252), (128, 128, 136), 0.25 + 0.5 * (1 - t))))
        dd.ellipse([tip[0] - big * 0.10, tip[1] - big * 0.10, tip[0] + big * 0.10, tip[1] + big * 0.10], fill=(238, 238, 242, 255),
                   outline=(104, 104, 112, 255), width=SS)
        with Layer(im) as d2:
            d2.ellipse([tip[0] - big * 0.05, tip[1] - big * 0.07, tip[0] + big * 0.02, tip[1] - big * 0.01], fill=(255, 255, 255, 210))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def stomp(size, pressed=False):
    """Chrome footswitch from above: dark nut, chrome ring, domed cap."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.04, big * 0.08, big * 0.98, big * 1.0], fill=(0, 20, 20, 150))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    d = ImageDraw.Draw(im)
    pts = [(c + big * 0.47 * math.cos(math.radians(60 * k)), c + big * 0.47 * math.sin(math.radians(60 * k))) for k in range(6)]
    d.polygon(pts, fill=(36, 36, 40, 255))
    im = Image.alpha_composite(im, chrome(big, big * 0.39, c, c, (240, 240, 244), (92, 92, 100)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.39, c - big * 0.39, c + big * 0.39, c + big * 0.39], outline=(64, 64, 72, 255), width=SS)
    capr = big * (0.27 if not pressed else 0.255)
    im = Image.alpha_composite(im, chrome(big, capr, c, c + (SS * 2 if pressed else 0), (254, 254, 255), (136, 136, 146)))
    with Layer(im) as d:
        for k, a in enumerate((0.22, 0.16, 0.10)):
            d.ellipse([c - big * a, c - big * a, c + big * a, c + big * a], outline=(146, 146, 156, 150 - 35 * k), width=SS)
        d.ellipse([c - big * 0.15, c - big * 0.20, c - big * 0.02, c - big * 0.10], fill=(255, 255, 255, 170))
    return downsample(im, size, size)


def led_strip(size, colours):
    big = size * SS
    c = big / 2
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    for fi, col in enumerate(colours):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        if col:
            glow = Image.new("RGBA", (big, big), rgba(col, 0))
            ImageDraw.Draw(glow).ellipse([c - big * 0.48, c - big * 0.48, c + big * 0.48, c + big * 0.48], fill=rgba(col, 160))
            im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.10)))
        im = Image.alpha_composite(im, chrome(big, big * 0.25, c, c, (240, 240, 244), (100, 98, 106)))
        d = ImageDraw.Draw(im)
        d.ellipse([c - big * 0.16, c - big * 0.16, c + big * 0.16, c + big * 0.16], fill=rgba(col if col else (84, 26, 30)))
        if col:
            d.ellipse([c - big * 0.08, c - big * 0.08, c + big * 0.08, c + big * 0.08], fill=rgba(mix(col, (255, 255, 255), 0.6)))
        with Layer(im) as d2:
            d2.ellipse([c - big * 0.10, c - big * 0.12, c - big * 0.01, c - big * 0.05], fill=(255, 255, 255, 150))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def label_button(text, on, w, h, fg, hi_bg, hi_fg=(255, 255, 255), size=15):
    im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if on:
        d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS // 2 - SS, fill=rgba(hi_bg, 240))
    tracked(d, (w * SS / 2, h * SS / 2), text, font(FONT_SEMI, size * SS), rgba(hi_fg if on else fg), track=1.2 * SS)
    return downsample(im, w, h)


def algo_drop(text, on, w, h):
    """The algorithm selector: a raindrop, filled pink when chosen, a pink outline when not."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    cx, r = w * SS / 2, w * SS * 0.40
    cy = h * SS * 0.50
    pts = drop_path(cx, cy, r)
    if on:
        glow = Image.new("RGBA", big.size, rgba(PINK_HI, 0))
        ImageDraw.Draw(glow).polygon(pts, fill=rgba(PINK_HI, 200))
        big = Image.alpha_composite(big, glow.filter(ImageFilter.GaussianBlur(SS * 4)))
    d = ImageDraw.Draw(big)
    if on:
        d.polygon(pts, fill=rgba(PINK))
        # a glint
        with Layer(big) as d2:
            d2.ellipse([cx - r * 0.55, cy - r * 0.15, cx - r * 0.25, cy + r * 0.25], fill=(255, 236, 246, 200))
        col = (40, 20, 40, 255)
    else:
        with Layer(big) as d2:
            d2.polygon(pts, fill=rgba(TEAL_LO, 110))
        d = ImageDraw.Draw(big)
        d.line(pts + [pts[0]], fill=rgba(PINK), width=int(SS * 2.2), joint="curve")
        col = rgba(PINK)
    tracked(d, (cx, cy + r * 0.42), text, font(FONT_SEMI, int(13 * SS)), col, track=SS * 1.0)
    return downsample(big, w, h)


def dip_switch(on, w, h):
    """One slot of the pink dip bank: dark recess, white slider (ON = slider down)."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    bw, bh = w * SS, h * SS
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=SS * 4, fill=rgba(PINK_LO))
    d.rounded_rectangle([SS * 2, SS * 2, bw - SS * 2, bh - SS * 2], radius=SS * 3, fill=(92, 24, 70, 255))
    sh = int(bh * 0.46)
    y0 = bh - SS * 3 - sh if on else SS * 3
    d.rounded_rectangle([SS * 4, y0 + SS * 2, bw - SS * 4, y0 + sh + SS * 2], radius=SS * 3, fill=(64, 14, 48, 255))
    d.rounded_rectangle([SS * 4, y0, bw - SS * 4, y0 + sh], radius=SS * 3, fill=(250, 248, 250, 255))
    for k in range(3):
        yy = y0 + sh * (0.35 + 0.15 * k)
        d.line([(SS * 8, yy), (bw - SS * 8, yy)], fill=(206, 196, 204, 255), width=SS)
    return downsample(big, w, h)


# ------------------------------------------------------------------------------------------------------------------
# Backgrounds
# ------------------------------------------------------------------------------------------------------------------
def enclosure(im, x0, y0, w, h, top, bot, outline, radius=30):
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 3, y0 + 6, x0 + w + 3, y0 + h + 6], radius=radius, fill=(0, 0, 0, 140))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(7)))
    body = linear(w, h, top, bot, 80).convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    im.paste(body, (x0, y0), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=radius, outline=rgba(outline, 210), width=2)
    hl = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(hl).rounded_rectangle([x0 + 3, y0 + 3, x0 + w - 4, y0 + h - 4], radius=radius - 3, outline=(255, 255, 255, 60), width=1)
    im.alpha_composite(hl)
    return m


def pink_arc(layer, cx, cy, size):
    """The printed pink crescent each knob sits in (open at the bottom)."""
    big = Image.new("RGBA", (W * 2, HT * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    ro, ri = size * 0.66 * 2, size * 0.47 * 2
    x, y = cx * 2, cy * 2
    d.pieslice([x - ro, y - ro, x + ro, y + ro], 128, 412, fill=rgba(PINK))
    d.ellipse([x - ri, y - ri, x + ri, y + ri], fill=(0, 0, 0, 0))
    m = Image.new("L", big.size, 255)
    ImageDraw.Draw(m).ellipse([x - ri, y - ri, x + ri, y + ri], fill=0)
    big.putalpha(ImageChops.multiply(big.getchannel("A"), m))
    layer.alpha_composite(big.resize((W, HT), Image.LANCZOS))


def face_art():
    """Print layer for the face (screen-sized RGBA): pink arcs, lettering, rain, kanji, ripples, labels."""
    lyr = Image.new("RGBA", (W, HT), (0, 0, 0, 0))
    for (c, s) in ((TIME_C, TIME_S), (MIX_C, KNOB), (FB_C, KNOB), (CTL_C, KNOB)):
        pink_arc(lyr, c[0], c[1], s)
    S2 = 2
    big = Image.new("RGBA", (W * S2, HT * S2), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    # rain falling out of the lettering: thin streaks and a few drops (calm, sparse)
    rnd = random.Random(7)
    for k in range(26):
        x = rnd.uniform(318, 606)
        y = rnd.uniform(196, 226) if k % 3 else rnd.uniform(226, 246)
        ln = rnd.uniform(6, 16)
        a = rnd.randint(70, 170)
        if 250 < x < 414 and y > 190:
            continue                                    # keep clear of the MIX arc
        d.line([(x * S2, y * S2), ((x - 1.2) * S2, (y + ln) * S2)], fill=rgba(PINK, a), width=S2)
    for (x, y, r) in ((440, 222, 4.2), (548, 236, 3.4), (500, 250, 2.6), (584, 212, 3.0)):
        d.polygon(drop_path(x * S2, y * S2, r * S2, 32), fill=rgba(PINK, 230))
    lyr.alpha_composite(downsample(big, W, HT))
    # ripples round the footswitches: stomps in a puddle. They fade out just inside the bottom Q-Link frame, so the
    # frame never slices through them.
    rip = Image.new("RGBA", (W * S2, HT * S2), rgba(PINK, 0))
    rd_ = ImageDraw.Draw(rip)
    for x in (ON_X, TAP_X):
        for k, rr in enumerate((52, 64, 78)):
            rd_.ellipse([(x - rr) * S2, (FS_Y - rr * 0.92) * S2, (x + rr) * S2, (FS_Y + rr * 0.92) * S2],
                        outline=rgba(PINK, 200 - 55 * k), width=int(S2 * (2.4 - 0.5 * k)))
    rip = downsample(rip, W, HT)
    fx, fy, fw, fh = qrects()["PEDAL"][1]
    keep = Image.new("L", (W, HT), 0)
    ImageDraw.Draw(keep).rounded_rectangle([fx + 12, fy + 12, fx + fw - 12, fy + fh - 12], radius=10, fill=255)
    keep = keep.filter(ImageFilter.GaussianBlur(5))
    rip.putalpha(ImageChops.multiply(rip.getchannel("A"), keep))
    lyr.alpha_composite(rip)
    d = ImageDraw.Draw(lyr)
    # the name: our mark where the maker's logo sits (the crate and GREASYCRATEZ), then RAIN / DROPLETZ, chunky and pink
    mf = font(FONT_MONT, 14, "Bold")
    word = "GREASYCRATEZ"
    tw = sum(d.textlength(ch, font=mf) for ch in word) + 1.6 * (len(word) - 1)
    cs = 0.56                                                       # the crate: 18 x 17 px
    x0 = 462 - (32 * cs + 8 + tw) / 2
    crate_mark(lyr, x0, 86 - 15 * cs - 1, cs, PINK)
    tracked(d, (x0 + 32 * cs + 8 + tw / 2, 87), word, mf, rgba(PINK), track=1.6)
    f1 = font(FONT_MONT, 60, "Black")
    f2 = font(FONT_MONT, 42, "Black")
    tracked(d, (462, 130), "RAIN", f1, rgba(PINK), track=5)
    tracked(d, (462, 174), "DROPLETZ", f2, rgba(PINK), track=1.5)
    # kanji, ours: 雨粒の音 ("the sound of raindrops"), 2 x 2 like the pedal's block
    if os.path.isfile(FONT_KANJI):
        kf = ImageFont.truetype(FONT_KANJI, 40)
        for k, ch in enumerate("雨粒の音"):
            col, row = k % 2, k // 2
            d.text((KANJI_C[0] - 21 + 42 * col, KANJI_C[1] - 21 + 42 * row), ch, font=kf, fill=rgba(PINK), anchor="mm")
    # knob names (pink, as printed)
    lab = font(FONT_SEMI, 21)
    for (c, s, n) in ((TIME_C, TIME_S, "TIME"), (MIX_C, KNOB, "MIX"), (FB_C, KNOB, "FEEDBACK"), (CTL_C, KNOB, "CONTROL")):
        tracked(d, (c[0], c[1] + s // 2 + NAME_DY), n, lab, rgba(PINK), track=2.5)
    # footswitch names, bottom corners like the pedal
    small = font(FONT_SEMI, 18)
    tracked(d, (ON_X + 26, LED_Y), "ON", small, rgba(PINK), track=2, anchor="lm")
    tracked(d, (TAP_X - 26, LED_Y), "TAP", small, rgba(PINK), track=2, anchor="rm")
    # algorithm and mode captions
    cap = font(FONT_SEMI, 14)
    tracked(d, (ALGO_X[1], ALGO_Y - 14), "ALGORITHM", cap, rgba(PINK), track=3)
    tracked(d, (MODE_X, MODE_Y - 40), "MODE", cap, rgba(PINK), track=3)
    return lyr


def jacks(im):
    """Jacks peeking over the top edge and their small dark labels, as on the pedal."""
    d = ImageDraw.Draw(im, "RGBA")
    for x in (FACE_X + 96, FACE_X + 212, FACE_X + 300, FACE_X + 394, FACE_X + 510):
        d.rounded_rectangle([x - 16, 0, x + 16, 10], radius=3, fill=(26, 26, 30, 255))
        d.rectangle([x - 10, 0, x + 10, 3], fill=(120, 120, 128, 255))
    f = font(FONT_SEMI, 11)
    ink = rgba(INK, 230)
    for x, t in ((FACE_X + 96, "L"), (FACE_X + 154, "OUTPUT"), (FACE_X + 212, "R"), (FACE_X + 300, "9VDC"),
                 (FACE_X + 394, "L"), (FACE_X + 452, "INPUT"), (FACE_X + 510, "R")):
        tracked(d, (x, 22), t, f, ink, track=1)
    for x, up in ((FACE_X + 154, True), (FACE_X + 452, False)):
        y0 = 32
        if up:
            d.polygon([(x - 6, y0 + 9), (x + 6, y0 + 9), (x, y0)], fill=ink)
        else:
            d.polygon([(x - 6, y0), (x + 6, y0), (x, y0 + 9)], fill=ink)
    # the power-polarity glyph under 9VDC
    x = FACE_X + 300
    d.ellipse([x - 4, 30, x + 4, 38], outline=ink, width=1)
    d.line([(x - 14, 34), (x - 5, 34)], fill=ink, width=1)
    d.line([(x + 5, 34), (x + 14, 34)], fill=ink, width=1)


def draw_face(im):
    x0, y0, w, h = FACE_X, 6, PANEL_W, HT - 12
    m = enclosure(im, x0, y0, w, h, TEAL_HI, TEAL_LO, (10, 88, 86))
    art = face_art()
    full_m = Image.new("L", im.size, 0)
    full_m.paste(m, (x0, y0))
    art.putalpha(ImageChops.multiply(art.getchannel("A"), full_m))
    im.alpha_composite(art)
    jacks(im)


def draw_shift(im, active):
    x0, y0, w, h = SH_X, 6, PANEL_W, HT - 12
    enclosure(im, x0, y0, w, h, SH_TOP, SH_BOT, SH_LINE)
    title = rotated_text("SHIFT  •  HOLD ON", font(FONT_SEMI, 19), rgba(PINK if active else SH_LINE), track=4)
    im.alpha_composite(title, ((FACE_X + PANEL_W + SH_X) // 2 - title.width // 2, HT // 2 - title.height // 2))
    d = ImageDraw.Draw(im, "RGBA")
    lab = font(FONT_SEMI, 19)
    tiny = font(FONT_MED, 12)
    names = ("EFFECT GAIN", "POST FB", "LOW PASS", "TAP DIV")
    under = ("TIME", "FEEDBACK", "MIX", "CONTROL")
    for k, cx in enumerate(SH_COLS):
        tracked(d, (cx, SH_ROW1 + SK // 2 + NAME_DY), names[k], lab, rgba(SH_TEXT), track=1.5)
        tracked(d, (cx - 66, SH_ROW1 - SK // 2 - 26), "UNDER " + under[k], tiny, rgba(SH_LINE, 160), track=1.2, anchor="lm")
    tracked(d, (SH_COLS[0], SH_ROW2 + SK // 2 + NAME_DY), "LEVEL", lab, rgba(SH_TEXT), track=1.5)
    tracked(d, (SH_COLS[1], SH_ROW2 - 72), "TAILS", font(FONT_SEMI, 16), rgba(SH_LINE), track=2)
    tracked(d, (SH_COLS[0] - 66, SH_ROW2 - SK // 2 - 26), "UNDER THE MODE TOGGLE", tiny, rgba(SH_LINE, 160), track=1.2, anchor="lm")
    for y in (SH_ROW1 + 116, 500):
        for xx in range(SH_X + 30, SH_X + PANEL_W - 30, 9):
            d.ellipse([xx - 1, y, xx + 1, y + 2], fill=rgba(SH_LINE, 60))
    tracked(d, (SH_X + PANEL_W // 2, 28), "THE SHIFT LAYER  -  ALWAYS OPEN HERE", font(FONT_SEMI, 15), rgba(SH_LINE, 200), track=2.5)
    # what CONTROL does: a little chart, MODE 1 / MODE 2 per algorithm
    tx, ty = 978, 300
    hf, cf = font(FONT_SEMI, 14), font(FONT_MED, 14)
    tracked(d, (tx + 120, ty), "CONTROL  BY  MODE", hf, rgba(PINK), track=2.5)
    tracked(d, (tx + 136, ty + 26), "1", hf, rgba(SH_LINE), track=0)
    tracked(d, (tx + 222, ty + 26), "2", hf, rgba(SH_LINE), track=0)
    rows = (("MOD", "LFO RATE", "LFO DEPTH"), ("PITCH", "INTERVAL", "AMOUNT"), ("VERB", "DECAY", "VERB MIX"))
    for k, (a, m1, m2) in enumerate(rows):
        y = ty + 54 + k * 30
        d.polygon(drop_path(tx + 8, y, 6, 24), fill=rgba(PINK))
        d.text((tx + 22, y), a, font=hf, fill=rgba(SH_TEXT), anchor="lm")
        tracked(d, (tx + 136, y), m1, cf, rgba(SH_TEXT, 230), track=1)
        tracked(d, (tx + 222, y), m2, cf, rgba(SH_TEXT, 230), track=1)
    notes = ["CONTROL sets the MODE you pick; the other one keeps its last value.",
             "TAILS on: the repeats ring on after ON switches the pedal off.",
             "TAP DIV multiplies the tapped tempo: x2 = two repeats per tap.",
             "Past 700 ms the repeats turn lo-fi and dirty (the Lo-Fi dip)."]
    for k, t in enumerate(notes):
        d.text((SH_X + 30, 520 + k * 20), t, font=font(FONT_MED, 14), fill=rgba(SH_TEXT, 200))


def draw_pedal_tab(shift_active):
    im = Image.new("RGBA", (W, HT), BG_BOT + (255,))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    draw_face(im)
    draw_shift(im, shift_active)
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
    im = Image.new("RGBA", (W, HT), (0, 0, 0, 255))
    im.alpha_composite(linear(W, HT, mix(TEAL, (0, 0, 0), 0.10), mix(TEAL, (0, 0, 0), 0.62), 90).convert("RGBA"))
    d = ImageDraw.Draw(im, "RGBA")
    # soft rain over the side panel
    rnd = random.Random(3)
    rain = Image.new("RGBA", im.size, (0, 0, 0, 0))
    rd_ = ImageDraw.Draw(rain)
    for _ in range(70):
        x, y = rnd.uniform(0, W), rnd.uniform(0, HT)
        ln = rnd.uniform(8, 22)
        rd_.line([(x, y), (x - 2, y + ln)], fill=(255, 255, 255, rnd.randint(14, 34)), width=1)
    im.alpha_composite(rain)
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (W / 2, 30), "DIP SWITCHES", font(FONT_SEMI, 26), rgba(PINK_HI), track=5)
    tracked(d, (W / 2, 56), "RAINDROPLETZ'S OWN  -  THE ORIGINAL PEDAL HAS NONE  -  SAVED WITH EACH PROGRAM", font(FONT_MED, 14),
            (230, 252, 248, 200), track=2)
    lab = font(FONT_SEMI, 17)
    bx = BLOCK_X
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([bx + 4, DIP_Y - 18 + 8, bx + BLOCK_W + 4, DIP_Y + DIP_H + 40 + 8], radius=10, fill=(0, 10, 10, 150))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
    body = linear(BLOCK_W, DIP_H + 58, PINK_HI, PINK, 90).convert("RGBA")
    m = Image.new("L", body.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, body.size[0] - 1, body.size[1] - 1], radius=10, fill=255)
    im.paste(body, (bx, DIP_Y - 18), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([bx, DIP_Y - 18, bx + BLOCK_W - 1, DIP_Y + DIP_H + 39], radius=10, outline=rgba(PINK_LO), width=2)
    for k in range(8):
        x = dip_x(k)
        tracked(d, (x + DIP_W / 2, DIP_Y - 8), str(k + 1), font(FONT_SEMI, 14), (90, 20, 66, 230), track=0)
        t = rotated_text(DIP_LEGENDS[k], lab, (240, 254, 252, 255), track=1.4)
        im.alpha_composite(t, (int(x + DIP_W / 2 - t.width / 2), DIP_Y - 28 - t.height))
    tracked(d, (bx + BLOCK_W / 2, DIP_Y + DIP_H + 22), "ON", font(FONT_SEMI, 13), (90, 20, 66, 230), track=3)
    d.text((bx - 42, DIP_Y + 6), "OFF", font=font(FONT_SEMI, 15), fill=(240, 254, 252, 255))
    d.text((bx - 36, DIP_Y + DIP_H - 24), "ON", font=font(FONT_SEMI, 15), fill=(240, 254, 252, 255))
    # a drop on each side of the bank
    for x in (bx - 90, bx + BLOCK_W + 90):
        d.polygon(drop_path(x, DIP_Y + 52, 16, 40), fill=rgba(PINK, 220))
        d.ellipse([x - 7, DIP_Y + 50, x - 2, DIP_Y + 58], fill=(255, 236, 246, 200))
    nf, bf = font(FONT_MED, 15), font(FONT_SEMI, 15)
    y0 = DIP_Y + DIP_H + 78
    for i, (k, txt) in enumerate(DIP_NOTES):
        col, row = i // 4, i % 4
        x = 40 + col * 620
        y = y0 + row * 26
        d.text((x, y), k, font=bf, fill=rgba(PINK_HI))
        d.text((x + 96, y), txt, font=nf, fill=(232, 250, 246, 225))
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
TOG = 58


def face_widgets():
    wg = []
    for (p, c, s) in (("Time", TIME_C, TIME_S), ("Mix", MIX_C, KNOB), ("Feedback", FB_C, KNOB), ("Control", CTL_C, KNOB)):
        wg.append(dict(kind="knob", param=p, cx=c[0], cy=c[1], size=s, strip="knob_%d.png" % s, pill=PILL_DY,
                       pw=118 if p in ("Time", "Control") else 96, vcol=(14, 52, 52), pillcol=(255, 255, 255, 120)))
    for k, (t, x) in enumerate(zip(("MOD", "PITCH", "VERB"), ALGO_X)):
        wg.append(dict(kind="legend", param="Algorithm", idx=k, n=3, x=x - ALGO_W // 2, y=ALGO_Y, w=ALGO_W, h=ALGO_H,
                       img="algo_%d" % k, text=t, drop=True))
    wg.append(dict(kind="lever", param="Mode", cx=MODE_X, cy=MODE_Y, strip="tog2.png", frames=2))
    for k, t in enumerate(("1", "2")):
        wg.append(dict(kind="legend", param="Mode", idx=k, n=2, x=MODE_X - 40 + 44 * k, y=MODE_Y + 32, w=36, h=26,
                       img="lg_mode_%d" % k, text=t, fg=PINK, hi=PINK, hfg=(30, 16, 34), size=16))
    for p, x in (("On", ON_X), ("Tap", TAP_X)):
        wg.append(dict(kind="led", param=p, cx=x, cy=LED_Y, size=34, strip="led_red.png", frames=2))
        wg.append(dict(kind="stomp", param=p, cx=x, cy=FS_Y, size=FS))
    # SHIFT panel
    for p, cx in zip(("Effect Gain", "Post Feedback", "Low Pass", "Tap Div"), SH_COLS):
        wg.append(dict(kind="knob", param=p, cx=cx, cy=SH_ROW1, size=SK, strip="knob_%d.png" % SK, pill=PILL_DY, pw=96,
                       vcol=SH_TEXT, pillcol=(255, 255, 255, 26)))
    wg.append(dict(kind="knob", param="Level", cx=SH_COLS[0], cy=SH_ROW2, size=SK, strip="knob_%d.png" % SK, pill=PILL_DY, pw=96,
                   vcol=SH_TEXT, pillcol=(255, 255, 255, 26)))
    wg.append(dict(kind="lever", param="Tails", cx=SH_COLS[1], cy=SH_ROW2 - 6, strip="tog2.png", frames=2))
    for k, t in enumerate(("OFF", "ON")):
        wg.append(dict(kind="legend", param="Tails", idx=k, n=2, x=SH_COLS[1] - 62 + 64 * k, y=SH_ROW2 + 32, w=60, h=26,
                       img="lg_tails_%d" % k, text=t, fg=SH_LINE, hi=PINK, hfg=(30, 16, 34), size=14))
    return wg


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
                entry("value", "Label", label("Value", argb(vcol), 21.0), "%d %d %d %d" % ((w - pw) // 2, size + pill_dy - 1, pw, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts(), children, "00000000"), w, h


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
    bgc = "ff0c1e22"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))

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
            elif k == "lever":
                s = wd.get("size", TOG)
                ch.append(entry(p + " lever", "lever_%s" % wd["strip"].split(".")[0], obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "Yes", "Hide", "Always", remap=remap))
            elif k == "legend":
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", wd["idx"], wd["n"]),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
            elif k == "stomp":
                s = wd["size"]
                # TAP: every touch flips the parameter (= one tap), so its cap never looks latched
                on = "stomp_off.png" if p == "Tap" else "stomp_on.png"
                ch.append(entry(p, "Button", button_data(on, "stomp_off.png", 1, 1),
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
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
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
            if ba[0] < bb_[0] + bb_[2] and bb_[0] < ba[0] + ba[2] and ba[1] < bb_[1] + bb_[3] and bb_[1] < ba[1] + ba[3]:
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
                if cut:
                    errs.append("%s: frame %s cuts %s" % (tab, rect, wd["param"]))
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
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            s = wd["size"]
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * 126)), 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py_ = wd["cy"] - s // 2 + s + wd["pill"]
            tracked(d, (wd["cx"], py_ + VAL_H / 2), DEMO_TEXT.get(p, ""), vf, rgba(wd["vcol"]), track=0.5)
        elif k == "lever":
            s = wd.get("size", TOG)
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * (wd["frames"] - 1))), wd["frames"]),
                               (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "legend":
            on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k == "stomp":
            s = wd["size"]
            im.alpha_composite(assets["stomp_off.png"], (wd["cx"] - s // 2, wd["cy"] - s // 2))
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

    for s in sorted({TIME_S, KNOB, SK}):
        save("knob_%d.png" % s, knob_strip(s))
    save("tog2.png", toggle_strip(TOG, [-1, 1]))
    save("stomp_off.png", stomp(FS))
    save("stomp_on.png", stomp(FS, pressed=True))
    save("led_red.png", led_strip(34, [None, RED_LED]))
    for wd in face_widgets():
        if wd["kind"] == "legend":
            for on in (0, 1):
                if wd.get("drop"):
                    im = algo_drop(wd["text"], on, wd["w"], wd["h"])
                else:
                    im = label_button(wd["text"], on, wd["w"], wd["h"], wd["fg"], wd["hi"], wd["hfg"], wd["size"])
                save(wd["img"] + ("_on.png" if on else "_off.png"), im)
    save("dip_on.png", dip_switch(True, DIP_W, DIP_H))
    save("dip_off.png", dip_switch(False, DIP_W, DIP_H))

    def pill_img(pw, col):
        big = Image.new("RGBA", (pw * SS, VAL_H * SS), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle([0, 0, pw * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=col)
        return downsample(big, pw, VAL_H)

    bg_pedal, bg_shift, bg_dips = draw_pedal_tab(False), draw_pedal_tab(True), draw_dips_tab()
    for bg in (bg_pedal, bg_shift):      # value pills are printed into the backgrounds
        for wd in face_widgets():
            if wd["kind"] == "knob":
                bg.alpha_composite(pill_img(wd["pw"], wd["pillcol"]), (wd["cx"] - wd["pw"] // 2, wd["cy"] - wd["size"] // 2 + wd["size"] + wd["pill"]))
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_shift.png", bg_shift), ("bg_dips.png", bg_dips)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in face_widgets():
        if wd["kind"] == "knob":
            name = cell_name(wd)
            if name not in cell_defs:
                cd, cw, chh = knob_cell_def(wd["strip"], wd["size"], wd["vcol"], wd["pill"], wd["pw"])
                cell_defs[name] = cd
                cell_defs_size[name] = (cw, chh)
        if wd["kind"] == "lever":
            cell_defs["lever_%s" % wd["strip"].split(".")[0]] = lever_def(wd["strip"], wd.get("size", TOG), wd["frames"])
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
