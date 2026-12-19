"""RainDropletz face geometry, shared by the painter (face_paint.py), the 3D bake (render_pedal.py) and the skin
(make_skin.py). No dependencies.

Face units: 584 wide x 572 tall, origin top left, about one screen pixel each at the baked camera. The layout is the
0.1.x flat face (612 x 616) scaled into the new box. Model space (Blender): inches, x to the right, y to the back
(top of the pedal), z up, origin under the box's centre.
"""
FW, FH = 584, 572
UNIT = 1.0 / 120.0                   # inches per face unit
PED_W = FW * UNIT                    # 4.87 in
PED_L = FH * UNIT                    # 4.77 in
PED_H = 0.90

# the four knobs: centre (u, v), skirt radius (units), skirt height (inches)
KNOBS = {"Time": (134, 136, 50, 0.40), "Mix": (300, 250, 41, 0.34), "Feedback": (124, 312, 41, 0.34),
         "Control": (488, 312, 41, 0.34)}
CAP_K = 0.53                         # chrome cap radius / skirt radius
ARC_LIFT = 5                         # the pink arcs sit this far above the knob's foot (the standing knob leans up)
NAME_DY, PILL_DY, PILL_H = 13, 38, 28        # below the knob's foot: name centre = R + NAME_DY, value = R + PILL_DY
PILL_W = {"Time": 124, "Mix": 108, "Feedback": 108, "Control": 124}

JACKS = (92, 202, 286, 376, 488)     # back edge: OUT L, OUT R, 9VDC, IN L, IN R

# the name block
MARK_C, MARK_W = (436, 66), 104      # the Greasy.wtf mark: centre, width
RAIN_C, DROP_C = (436, 114), (436, 157)
KANJI_C = (300, 390)

# bottom strip
LED_V = 451
LED_U = {"On": 90, "Tap": 494}
LED_R = 7.5
FS = {"On": (90, 515), "Tap": (494, 515)}
ALGO_U = (186, 250, 314)
ALGO_V, ALGO_R = 500, 25             # centre of each drop's round part, its radius
ALGO_CAP_V = 446
MODE_C = (398, 492)                  # the mini toggle
MODE_CAP_V = 446
MODE_LEG = ((376, 537), (421, 537))  # centres of the "1" and "2" lamps
MODE_LEG_W, MODE_LEG_H = 34, 26

# printed pink drops that the bake raises into enamel pips (u, v, radius)
PIPS = ((420, 205, 5.0), (532, 219, 4.0), (482, 234, 3.2), (558, 197, 3.6))
# beads of water standing on the enamel (u, v, radius)
BEADS = ((390, 196, 7.5), (455, 199, 4.5), (505, 193, 6.0), (398, 236, 3.5), (545, 244, 4.0),
         (41, 224, 7.0), (55, 250, 3.5), (229, 41, 4.5), (556, 408, 6.5), (540, 431, 3.5), (37, 399, 5.0))


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT


def drop_path(cx, cy, r, n=64):
    """A raindrop outline: round at the bottom, pointed at the top; (cx, cy) is the centre of the round part."""
    import math
    pts = []
    for k in range(n):
        t = 2 * math.pi * k / n
        x = cx + r * 1.08 * math.sin(t) * abs(math.sin(t / 2)) ** 1.2
        y = cy - r * 1.55 * math.cos(t) * (0.55 if math.cos(t) < 0 else 1.0)
        pts.append((x, y))
    return pts
