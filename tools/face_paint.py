"""The RainDropletz face print (0.2.0): the flat artwork tools/render_pedal.py lays on the 3D box.

    python tools/face_paint.py        writes tools/chassis/face.png (4 px per face unit)

The same design as the 0.1.x flat face: turquoise enamel, pink crescents round the knobs, RAIN / DROPLETZ under the
Greasy.wtf mark, falling rain, our kanji 雨粒の音 ("the sound of raindrops"), ripples round the footswitches.
The kanji are set in the Windows font Yu Gothic Bold and baked here, so the normal build needs no font for them.
"""
import math
import os
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402  the Greasy.wtf mark

S = 4
FONT_SEMI = str(TOOLS / "fonts" / "BarlowSemiCondensed-SemiBold.ttf")
FONT_MONT = str(TOOLS / "fonts" / "Montserrat-VF.ttf")
FONT_KANJI = r"C:\Windows\Fonts\YuGothB.ttc"

TEAL_HI = (52, 174, 165)
TEAL = (32, 152, 145)
INK = (2, 36, 38)
PINK = (240, 134, 200)
PINK_HI = (255, 190, 226)
PINK_DEEP = (132, 52, 104)


def font(path, size, variation=None):
    f = ImageFont.truetype(path, int(round(size * S)))
    if variation:
        f.set_variation_by_name(variation)
    return f


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """xy and track in face units."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * S * (len(text) - 1)
    x, y = xy[0] * S, xy[1] * S
    x -= total / 2 if anchor[0] == "m" else (total if anchor[0] == "r" else 0)
    asc, desc = fnt.getmetrics()
    y -= (asc + desc) / 2 - desc * 0.35
    for ch, w in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w + track * S


def box(*v):
    return [a * S for a in v]


def layer(im):
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    return lay, ImageDraw.Draw(lay)


def pink_arc(im, u, v, r):
    """The printed crescent each knob sits in (open at the bottom)."""
    s = r / 0.45                           # the 0.1.x knob size this arc was drawn for
    ro, ri = s * 0.66, s * 0.475
    big = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.pieslice(box(u - ro, v - ro, u + ro, v + ro), 128, 412, fill=PINK + (255,))
    d.ellipse(box(u - ri, v - ri, u + ri, v + ri), fill=(0, 0, 0, 0))
    # two fine rings in the print: one inside the crescent, one outside it
    d.arc(box(u - ri - 2.6, v - ri - 2.6, u + ri + 2.6, v + ri + 2.6), 130, 410, fill=PINK_HI + (255,), width=int(1.1 * S))
    d.arc(box(u - ro - 4.0, v - ro - 4.0, u + ro + 4.0, v + ro + 4.0), 134, 406, fill=PINK + (170,), width=int(1.2 * S))
    im.alpha_composite(big)


def main():
    w, h = G.FW * S, G.FH * S
    grad = Image.new("RGBA", (1, G.FH))
    for y in range(G.FH):
        t = y / (G.FH - 1)
        grad.putpixel((0, y), tuple(int(round(TEAL_HI[i] + (TEAL[i] - TEAL_HI[i]) * t)) for i in range(3)) + (255,))
    im = grad.resize((w, h), Image.BILINEAR)

    # the pink arcs
    for name, (u, v, r, _) in G.KNOBS.items():
        pink_arc(im, u, v - G.ARC_LIFT, r)

    # rain falling out of the lettering: thin streaks (calm, sparse)
    lay, d = layer(im)
    rnd = random.Random(7)
    for k in range(34):
        x = rnd.uniform(370, 566)
        y = rnd.uniform(180, 212) if k % 3 else rnd.uniform(208, 228)
        ln = rnd.uniform(6, 17)
        a = rnd.randint(80, 190)
        if x < 382 and y > 186:
            continue
        d.line(box(x, y, x - 1.2, y + ln), fill=PINK + (a,), width=int(1.2 * S))
    im.alpha_composite(lay)

    # ripples round the footswitches: stomps in a puddle, fading out inside the bottom Q-Link frame
    rip, d = layer(im)
    for k_u in ("On", "Tap"):
        x, y = G.FS[k_u]
        for k, rr in enumerate((49, 59, 70)):
            d.ellipse(box(x - rr, y - rr * 0.90, x + rr, y + rr * 0.90), outline=PINK + (210 - 58 * k,),
                      width=int((2.4 - 0.5 * k) * S))
    keep = Image.new("L", im.size, 0)
    ImageDraw.Draw(keep).rounded_rectangle(box(24, 436, G.FW - 24, G.FH - 16), radius=14 * S, fill=255)
    keep = keep.filter(ImageFilter.GaussianBlur(4 * S))
    a = Image.composite(rip.getchannel("A"), Image.new("L", im.size, 0), keep)
    rip.putalpha(a)
    im.alpha_composite(rip)

    # jacks' labels along the top edge, small dark print
    d = ImageDraw.Draw(im)
    f = font(FONT_SEMI, 16)
    for x, t in zip(G.JACKS, ("L", "R", "9VDC", "L", "R")):
        tracked(d, (x, 16), t, f, INK, track=1)
    for x, t, up in (((G.JACKS[0] + G.JACKS[1]) / 2, "OUTPUT", True), ((G.JACKS[3] + G.JACKS[4]) / 2, "INPUT", False)):
        tracked(d, (x, 16), t, f, INK, track=1.4)
        y0 = 26
        tri = [(x - 6, y0 + 9), (x + 6, y0 + 9), (x, y0)] if up else [(x - 6, y0), (x + 6, y0), (x, y0 + 9)]
        d.polygon([(px * S, py * S) for px, py in tri], fill=INK)
    x = G.JACKS[2]                      # the power-polarity glyph under 9VDC
    d.ellipse(box(x - 4, 27, x + 4, 35), outline=INK, width=S)
    d.line(box(x - 14, 31, x - 5, 31), fill=INK, width=S)
    d.line(box(x + 5, 31, x + 14, 31), fill=INK, width=S)

    # the name: the Greasy.wtf mark where the maker's logo sits, then RAIN / DROPLETZ, chunky pink with a printed shade
    mw = G.MARK_W
    mh = mw / gc_mark.ASPECT
    gc_mark.stamp(im, (G.MARK_C[0] - mw / 2 + 1.6) * S, (G.MARK_C[1] - mh / 2 + 2.0) * S, mw * S, PINK_DEEP)
    gc_mark.stamp(im, (G.MARK_C[0] - mw / 2) * S, (G.MARK_C[1] - mh / 2) * S, mw * S, PINK_HI)
    d = ImageDraw.Draw(im)
    for text, c, size, track in (("RAIN", G.RAIN_C, 58, 5), ("DROPLETZ", G.DROP_C, 41, 1.5)):
        f = font(FONT_MONT, size, "Black")
        tracked(d, (c[0] + 2.4, c[1] + 3.0), text, f, PINK_DEEP, track=track)
        tracked(d, c, text, f, PINK, track=track)

    # kanji, ours: 雨粒の音, 2 x 2
    if not os.path.isfile(FONT_KANJI):
        sys.exit("face_paint: %s is needed for the kanji" % FONT_KANJI)
    kf = ImageFont.truetype(FONT_KANJI, 38 * S)
    for k, ch in enumerate("雨粒の音"):
        col, row = k % 2, k // 2
        x, y = (G.KANJI_C[0] - 20 + 40 * col) * S, (G.KANJI_C[1] - 20 + 40 * row) * S
        d.text((x + 1.8 * S, y + 2.2 * S), ch, font=kf, fill=PINK_DEEP, anchor="mm")
        d.text((x, y), ch, font=kf, fill=PINK, anchor="mm")

    # knob names and the value windows under them
    lab = font(FONT_SEMI, 22)
    for name, (u, v, r, _) in G.KNOBS.items():
        tracked(d, (u, v + r + G.NAME_DY), name.upper(), lab, (255, 196, 230), track=2.5)
    lay, dl = layer(im)
    for name, (u, v, r, _) in G.KNOBS.items():
        cy, pw, ph = v + r + G.PILL_DY, G.PILL_W[name] - 8, G.PILL_H - 3
        dl.rounded_rectangle(box(u - pw / 2, cy - ph / 2, u + pw / 2, cy + ph / 2), radius=ph / 2 * S,
                             fill=(196, 236, 230, 255), outline=(10, 92, 90, 255), width=int(1.4 * S))
    im.alpha_composite(lay)
    d = ImageDraw.Draw(im)

    # footswitch names, bottom corners like the pedal
    small = font(FONT_SEMI, 20)
    tracked(d, (G.LED_U["On"] + 24, G.LED_V), "ON", small, (255, 196, 230), track=2, anchor="lm")
    tracked(d, (G.LED_U["Tap"] - 24, G.LED_V), "TAP", small, (255, 196, 230), track=2, anchor="rm")
    cap = font(FONT_SEMI, 17)
    tracked(d, (G.ALGO_U[1], G.ALGO_CAP_V), "ALGORITHM", cap, (255, 196, 230), track=3)
    tracked(d, (G.MODE_C[0], G.MODE_CAP_V), "MODE", cap, (255, 196, 230), track=3)

    (TOOLS / "chassis").mkdir(exist_ok=True)
    im.convert("RGB").save(TOOLS / "chassis" / "face.png", optimize=True)
    print("face_paint:", im.size)


if __name__ == "__main__":
    main()
