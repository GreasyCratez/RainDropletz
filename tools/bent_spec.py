"""bent_spec.py - RainDropletz's BENT page: the delay pedal's board after a circuit bender got to it
(drawn by tools/bent_board.py, the family's shared board; this file only says what is on RainDropletz's board).

The board is the hybrid delay: the delay chip U1 on its clock (the CLOCK pot), the delay RAM U2, and the DSP U3 that
does the pitch shifter and the reverb, on crystal Y1. The bends:
  STARVE   a pot hot-glued into the delay chip's clock supply   -> the clock sags with the input: pitch dives, grit
  SPLASH   two brass contacts bridging the input to the RAM bus -> stray writes: echoes that were never played
  DRIP     a loose reed switch in the wet output                -> the repeats stick on a slice, or drop out
  PUDDLE   a coil on an alligator lead across the feedback loop -> a little resonator rings in the repeats
  TEAR     a body contact on the crystal                        -> the read clock wobbles and jumps
  FLOOD    the feedback trimmer cranked past its stop           -> both feedback stages run away into the limiter
  RAM      three RAM word sizes taped above the switch: 16 / 10 / 6 bit
  BEND     the toggle that switches all of it in (down = the stock pedal)
Lagoon solder mask (the pedal's turquoise, gone deep), an umbrella in the copper, REV GC-17.

The lagoon mask and the umbrella are registered here, not in bent_board.py, so that file stays identical in every
plugin (MoodRing's copy is the master).
"""

import math

import bent_board as bb

# ---- RainDropletz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("lagoon", dict(sub=(4, 34, 40), pour=(10, 92, 100), hi=(14, 112, 120), hi2=(30, 146, 150),
                                   hatch=(26, 138, 144), panel=(3, 20, 24), line=(214, 240, 238), dim=(190, 228, 226),
                                   edge=(2, 20, 24), bevel=(26, 120, 126)))

_mascot_mask = bb.mascot_mask


def _umbrella_mask(kind, x, y, s=1.0):
    """An open umbrella in the rain (RainDropletz's mascot)."""
    if kind != "umbrella":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        ax, ay = T(cx, cy)
        bb._ell(d, ax, ay, rx * s, ry * s, fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    def rect(x0, y0, x1, y1, fill=255):
        (ax, ay), (bx, by) = T(x0, y0), T(x1, y1)
        d.rectangle([bb.P(ax), bb.P(ay), bb.P(bx), bb.P(by)], fill=fill)

    ell(110, 80, 104, 66)                                                   # canopy
    rect(0, 80, 220, 160, 0)                                                # cut it to a dome
    for sx in (37, 110, 183):                                               # scalloped hem
        ell(sx, 82, 36, 12, 0)
    ell(132, 160, 20, 20); ell(132, 160, 12, 12, 0); rect(106, 136, 156, 160, 0)   # the hook
    rect(106, 70, 114, 160)                                                 # shaft
    ell(110, 12, 5, 5)                                                      # tip
    for rx, ry in ((40, -20), (86, -36), (150, -30), (196, -12), (16, 10)):   # rain on it
        poly([(rx, ry - 12), (rx - 6, ry + 2), (rx + 6, ry + 2)])
        ell(rx, ry + 3, 6.2, 6.2)
    for tx in (1, 73, 147, 219):                                            # ribs in gold
        extras.append(([T(110, 16), T(tx, 80)], 2.0))
    for k in range(4):                                                      # a puddle under it
        dots.append((T(70 + k * 26, 176)[0], T(70 + k * 26, 176)[1], (3.2 - abs(k - 1.5) * 0.6) * s))
    return m, extras, dots


bb.mascot_mask = _umbrella_mask

POT = (96, 238)       # CLOCK pot (Starve)
U1 = (250, 318)       # delay chip
U2 = (530, 318)       # delay RAM
U3 = (820, 318)       # DSP: pitch + reverb
Y1 = (820, 222)       # its crystal
REED = (720, 212)     # Drip: the loose reed switch
L1 = (1062, 226)      # Puddle coil
TOUCH = (150, 430)    # Tear: body contact
TRIM = (470, 432)     # Flood: feedback trimmer


def toroid(d, x, y, r=22):
    d.ellipse([bb.P(x - r), bb.P(y - r), bb.P(x + r), bb.P(y + r)], fill=(60, 58, 64), outline=(20, 20, 24), width=bb.PW(1))
    d.ellipse([bb.P(x - r * 0.42), bb.P(y - r * 0.42), bb.P(x + r * 0.42), bb.P(y + r * 0.42)], fill=(14, 14, 16))
    for k in range(22):
        a = math.radians(k * 360 / 22)
        c, s = math.cos(a), math.sin(a)
        d.line(bb.pts([(x + c * r * 0.4, y + s * r * 0.4), (x + c * (r + 1.5), y + s * (r + 1.5))]), fill=(196, 112, 52),
               width=bb.PW(2.2))
    for k in (-1, 1):
        bb.leads(d, (x + k * 8, y + r), (x + k * 8, y + r + 12), 2.2)
        bb.solder_joint(d, x + k * 8, y + r + 12, 4)


def parts(d, lyr):
    _ = lyr
    bb.pot(d, POT[0], POT[1], 24, "CLOCK")
    bb.dip(d, U1[0], U1[1], 16, 150, 52, ["RD-ECHO", "DELAY CHIP"], print_size=14)
    bb.silk_text(d, (U1[0] - 92, U1[1] + 40), "U1", 14)
    bb.electrolytic(d, 370, 214, 14, "C7 100u")
    bb.resistor(d, 330, 400, 386)
    bb.silk_text(d, (352, 360), "R12", 13)
    bb.body_contact(d, 450, 212)
    bb.body_contact(d, 504, 212)
    bb.dip(d, U2[0], U2[1], 28, 170, 52, ["SRAM 256K", "DELAY RAM"], print_size=14)
    bb.silk_text(d, (U2[0] - 102, U2[1] + 40), "U2", 14)
    bb.glass_diode(d, REED[0], REED[1], (196, 226, 230), (150, 150, 150), length=44, height=14)
    bb.silk_text(d, (REED[0] - 26, REED[1] + 14), "SW3 REED", 12)
    bb.dip(d, U3[0], U3[1], 20, 150, 52, ["DSP-3", "PITCH / VERB"], print_size=14)
    bb.silk_text(d, (U3[0] - 92, U3[1] + 40), "U3", 14)
    bb.crystal(d, Y1[0], Y1[1], "24.576")
    bb.silk_text(d, (Y1[0] - 12, Y1[1] - 32), "Y1", 13)
    bb.ceramic(d, Y1[0] + 52, Y1[1] - 4, 9, "22p")
    toroid(d, L1[0], L1[1])
    bb.silk_text(d, (L1[0] - 12, L1[1] + 44), "L1", 13)
    bb.body_contact(d, TOUCH[0], TOUCH[1])
    bb.trimpot(d, TRIM[0], TRIM[1], 28, 130)
    bb.silk_text(d, (TRIM[0] + 20, TRIM[1] - 8), "VR2 FB", 13)
    bb.film_box(d, 300, 446, 44, 20, "47n")


def on_tape(d, lyr):
    _ = lyr
    # RAM: three memory chips taped above the switch, each with fewer legs than the last
    f = bb.sys_font("consolab.ttf", 13)
    for x, label, legs in ((760, "16b", 8), (842, "10b", 5), (924, "6b", 3)):
        x0, x1, y0, y1 = x - 30, x + 30, 446, 470
        d.rectangle([bb.P(x0), bb.P(y0), bb.P(x1), bb.P(y1)], fill=(26, 26, 28), outline=(70, 70, 74), width=bb.PW(1))
        for k in range(legs):
            px = x0 + 6 + k * (x1 - x0 - 12) / max(1, 7)
            d.rectangle([bb.P(px), bb.P(y1), bb.P(px + 3), bb.P(y1 + 5)], fill=(196, 196, 192))
        d.text((bb.P(x), bb.P((y0 + y1) / 2)), label, font=f, fill=(206, 206, 200), anchor="mm")


PRODUCT = "RainDropletz"
TABS = ["PEDAL", "SHIFT", "DIPS", "BENT"]
ACTIVE = 3
DEMO = {"Starve": (0.35, "35 %"), "Splash": (0.5, "50 %"), "Drip": (0.25, "25 %"), "Puddle": (0.0, "Off"),
        "Tear": (0.4, "40 %"), "Flood": (0.6, "60 %"), "RAM": (0.5, ""), "Bend": (1, "")}
PINK = (246, 140, 204)

SPEC = dict(
    mask="lagoon",
    title="RAINDROPLETZ",
    rev="REV GC-17",
    mascot=("umbrella", 1000, 314, 0.52),
    seed=17,
    top=[
        dict(kind="knob", param="Starve", name="Starve", to=(POT[0], 204), pad_dx=POT[0] - 23),
        dict(kind="knob", param="Splash", name="Splash", to=(450, 198), pad_dx=450 - 343),
        dict(kind="knob", param="Drip", name="Drip", to=(REED[0], 200), pad_dx=REED[0] - 663),
        dict(kind="knob", param="Puddle", name="Puddle", to=(L1[0], 202), pad_dx=L1[0] - 983),
    ],
    bottom=[
        dict(kind="knob", param="Tear", name="Tear", to=(TOUCH[0], 444), pad_dx=TOUCH[0] - 23),
        dict(kind="knob", param="Flood", name="Flood", to=(TRIM[0], 448), pad_dx=TRIM[0] - 343),
        dict(kind="seg", param="RAM", name="RAM", options=["16b", "10b", "6b"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(U1[0] + 90, U1[1] - 10), (U2[0] - 100, U1[1] - 10)],                         # delay chip <-> RAM
        [(U1[0] + 90, U1[1] + 8), (U2[0] - 100, U1[1] + 8)],
        [(U2[0] + 100, U2[1] - 10), (U3[0] - 90, U2[1] - 10)],                         # RAM <-> DSP
        [(U2[0] + 100, U2[1] + 8), (U3[0] - 90, U2[1] + 8)],
        [(U3[0], U3[1] - 46), (U3[0], Y1[1] + 12)],                                    # DSP <-> crystal
        [(POT[0] + 24, POT[1] + 10), (140, 290), (U1[0] - 90, 290)],                  # clock pot -> delay chip
        [(U3[0] + 90, U3[1]), (940, U3[1]), (980, 270), (L1[0] - 30, 250)],           # wet out -> feedback coil
        [(TRIM[0], TRIM[1] - 16), (TRIM[0], 360), (U2[0] - 60, 352)],                 # feedback trimmer -> RAM in
    ],
    parts=parts,
    tape=[(842, 458, 262, 44, -0.6, 17)],
    on_tape=on_tape,
    wires=[
        ((POT[0] + 10, POT[1] + 36), (120, 330), (160, 340), (U1[0] - 80, U1[1] + 20), (240, 200, 40)),       # pot into the clock
        ((462, 222), (470, 260), (480, 270), (U2[0] - 70, U2[1] - 30), (236, 236, 236)),                       # splash -> RAM bus
        ((504, 224), (360, 250), (300, 260), (U1[0] + 30, U1[1] - 30), (236, 236, 236)),                       # splash -> chip in
        ((TOUCH[0] + 10, TOUCH[1] - 10), (400, 380), (700, 260), (Y1[0] - 30, Y1[1] + 8), (60, 160, 236)),    # body contact -> crystal
        ((REED[0] + 34, REED[1]), (760, 250), (780, 270), (U3[0] - 40, U3[1] - 30), (236, 236, 236)),         # reed -> DSP out
    ],
    leads=[((L1[0] - 22, L1[1] + 4), (U3[0] + 60, U3[1] - 20), 180, 0, (220, 40, 40), 50)],
    glue=[(POT[0], POT[1] + 4, 30, 24)],
    kapton=[(600, 232, 40, 16, 10, 23)],
    sticker=(1206, 318),
    notes=[
        (124, 146, "starve it", 20, -3),
        (526, 150, "splash", 20, 3, PINK),
        (760, 150, "loose!", 20, -4),
        (1102, 160, "puddle", 20, 4, PINK),
        (40, 386, "lick the clock", 19, -5),
        (520, 452, "let it flood", 19, -3),
        (1120, 448, "flip it", 20, -5),
    ],
    arrows=[[(186, 400), (170, 420), (160, 426)]],
    circles=[(Y1[0], Y1[1], 52, 30)],
    skulls=[(1222, 172, 10)],
    stars=[(40, 186), (1244, 446)],
    tag=(1000, 430),
    legend=(560, 392),
)
