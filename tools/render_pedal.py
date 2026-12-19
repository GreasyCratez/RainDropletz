"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --desk] [-- --deck] [-- --dry]
[-- --cpu] [-- --samples=N]
(Blender 5.x), after python tools/face_paint.py and python tools/desk_wood.py.

The normal MPC build uses this script's checked-in results in tools/chassis/:
  pedal.png          the plate, 1280 x 628, RGBA on a transparent film with the pedal's own shadow (make_skin.py lays
                     it over the desk), with tog_mode_<0|1>.png (the MODE toggle's bat left / right) and
                     drop_<0|1|2>.png (each algorithm drop lit), border patches that line up with the plate
  desk.png           (--desk) the butcher-block desk alone under the same lights, the background of every page
  deck_knob.png,     (--deck) the pedal's knob and mini toggle by themselves, for the control deck
  deck_tog_<0|1>.png
  anchors.json       where every live part sits on the screen (written by the plate run and by --deck)
--dry prints where the box lands on the screen and renders nothing (for framing).
All geometry, materials and lighting are original. Positions are in inches (face_geom.py). Same route as Slicez 0.2.0
and Prismz 0.1.1 (handbook references/pedal-3d-process.md, desk-and-margins.md).
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT, DESK, DECK, DRY = ("--%s" % k in ARGS for k in ("draft", "desk", "deck", "dry"))
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628


def arg(name, default):
    return float(next((a.split("=")[1] for a in ARGS if a.startswith("--%s=" % name)), default))


TILT = math.radians(arg("tilt", 12.0))
DIST = arg("dist", 22.0)
SHX = arg("shx", -0.2387)
SHY = arg("shy", 0.0012)
CAMX = arg("camx", 5.4)
KEY = arg("key", 0.9)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else int(arg("samples", 220))
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in () if "--cpu" in ARGS else ("OPTIX", "CUDA", "HIP", "METAL"):     # --cpu: when the GPU is busy
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.film_transparent = not DESK
scene.render.image_settings.color_mode = "RGB" if DESK else "RGBA"
scene.world = bpy.data.worlds.new("Soft studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.43, 0.45, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


def material(name, color, metal=0.0, rough=0.4, coat=0.0, emit=0.0, transmission=0.0, ior=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.06
    if emit:
        p.inputs["Emission Color"].default_value = (*color, 1)
        p.inputs["Emission Strength"].default_value = emit
    if transmission:
        p.inputs["Transmission Weight"].default_value = transmission
    if ior:
        p.inputs["IOR"].default_value = ior
    return m


TEAL_WALL = srgb((32, 150, 143))
PINK = srgb((240, 134, 200))
chrome = material("Chrome", (0.86, 0.86, 0.87), 1.0, 0.09)
nickel = material("Satin nickel", (0.62, 0.62, 0.62), 1.0, 0.30)
black = material("Black knurl", (0.012, 0.012, 0.014), 0.0, 0.30, 0.45)
rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)
pink_enamel = material("Pink enamel", PINK, 0.0, 0.22, 0.8)
drop_dark = material("Drop, unlit", srgb((10, 92, 92)), 0.0, 0.10, 1.0)
drop_lit = material("Drop, lit", srgb((255, 140, 208)), 0.0, 0.14, 1.0, emit=0.42)
lens_off = material("Lamp lens", srgb((110, 22, 30)), 0.0, 0.10, 1.0)
water = material("Water", (0.93, 0.99, 0.99), 0.0, 0.015, 0.0, transmission=1.0, ior=1.33)


def radial_brushed(name, color, rough):
    """Spun metal: anisotropic highlights running round the cap."""
    m = material(name, color, 1.0, rough)
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTangent")
    t.direction_type = "RADIAL"
    t.axis = "Z"
    nt.links.new(t.outputs["Tangent"], p.inputs["Tangent"])
    p.inputs["Anisotropic"].default_value = 0.75
    return m


capmetal = radial_brushed("Spun aluminium", (0.82, 0.82, 0.84), 0.40)


def enamel_top():
    """The turquoise enamel: the print (face.png) on the top, plain teal on the walls, one glossy clear coat."""
    m = material("Turquoise enamel", TEAL_WALL, 0.0, 0.36, 0.34)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Coat Roughness"].default_value = 0.07
    bsdf.inputs["Specular IOR Level"].default_value = 0.25
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(OUT / "face.png"))
    tex.extension = "EXTEND"
    tex.interpolation = "Cubic"
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    rng_ = nt.nodes.new("ShaderNodeMapRange")
    rng_.inputs["From Min"].default_value = 0.55
    rng_.inputs["From Max"].default_value = 0.90
    mixn = nt.nodes.new("ShaderNodeMix")
    mixn.data_type = "RGBA"
    mixn.inputs["A"].default_value = (*TEAL_WALL, 1)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], rng_.inputs["Value"])
    nt.links.new(rng_.outputs["Result"], mixn.inputs["Factor"])
    nt.links.new(tex.outputs["Color"], mixn.inputs["B"])
    nt.links.new(mixn.outputs["Result"], bsdf.inputs["Base Color"])
    return m


def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def box(name, loc, dims, mat, bevel=0.035, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def link_mesh(name, bm, loc, mat, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for f in me.polygons:
            f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = loc
    scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


def lathe(name, x, y, z0, profile, mat, knurl=0, depth=0.0, seg=240):
    """A turned part from (z, r, knurl weight) rings; knurl > 0 cuts that many fine ribs where the weight is 1."""
    bm = bmesh.new()
    loops = []
    for zf, rf, kw in profile:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            rib = 1.0 - depth * kw * (0.5 - 0.5 * math.cos(knurl * a)) if knurl else 1.0
            loop.append(bm.verts.new((rf * rib * math.cos(a), rf * rib * math.sin(a), zf)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    cap = bm.verts.new((0, 0, profile[-1][0]))
    for i in range(seg):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], cap))
    bm.faces.new(list(reversed(loops[0])))
    return link_mesh(name, bm, (x, y, z0), mat)


def knob(name, x, y, z0, R, h):
    """The pedal's knob: a fluted black skirt with a flat black shoulder (the pointer is drawn on it by the skin) and a
    spun chrome cap. Returns the anchor points of the pointer's plane."""
    cyl(name + " nut", (x, y, z0 + 0.012), R * 0.80, 0.024, nickel, bevel=0.004, n=6)
    zb = z0 + 0.026
    skirt = [(0.0, 0.985 * R, 1.0), (0.03, R, 1.0), (0.70 * h, 0.975 * R, 1.0), (0.82 * h, 0.955 * R, 0.5),
             (0.93 * h, 0.925 * R, 0.0), (0.99 * h, 0.88 * R, 0.0), (h, 0.84 * R, 0.0)]
    lathe(name + " skirt", x, y, zb, skirt, black, knurl=40, depth=0.06)
    rc = R * G.CAP_K
    up = 0.085
    cap = [(0.0, rc * 1.06, 0.0), (0.018, rc * 1.05, 0.0), (0.028, rc, 0.0), (up * 0.72, rc * 0.99, 0.0),
           (up * 0.90, rc * 0.95, 0.0), (up, rc * 0.88, 0.0), (up + 0.006, rc * 0.45, 0.0)]
    lathe(name + " cap", x, y, zb + h - 0.004, cap, capmetal)
    zt = zb + h
    return dict(c=(x, y, zt), ex=(x + R, y, zt), ey=(x, y + R, zt), ez=(x, y, zt - R))


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


def lights():
    area("Key softbox", (-7.5, 4.0, 11), 1200 * KEY, (1.0, 0.97, 0.93), 8, 6)
    area("Front fill", (1.0, -10, 6.5), 340 * KEY, (1.0, 0.98, 0.95), 10, 3)
    area("Right edge", (8, 1, 5), 380 * KEY, (0.86, 0.92, 1.0), 4, 6)
    area("Back strip", (0, 10, 6.5), 360 * KEY, (1.0, 0.92, 0.82), 10, 1.2)
    area("Overhead reflector", (0, 7.0, 19.0), 260 * KEY, (1.0, 0.99, 0.97), 16, 12, aim=(0, 0, 0))


def camera(target, dist, shx=0.0, shy=0.0, ortho=None, res=(SW, SH)):
    bpy.ops.object.camera_add(location=Vector(target) + Vector((0, -math.sin(TILT) * dist, math.cos(TILT) * dist)))
    cam = bpy.context.object
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    if ortho:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = ortho
    else:
        cam.data.type = "PERSP"
        cam.data.lens = 70
    cam.data.shift_x = shx
    cam.data.shift_y = shy
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = res
    bpy.context.view_layer.update()
    return cam


def projector(cam, w, h):
    def pixel(pos):
        v = world_to_camera_view(scene, cam, Vector(pos))
        return [round(w * v.x, 2), round(h * (1 - v.y), 2)]
    return pixel


def read_anchors():
    f = OUT / "anchors.json"
    return json.loads(f.read_text()) if f.exists() else {}


def render(name):
    scene.render.filepath = str(OUT / name)
    bpy.ops.render.render(write_still=True)


def toggle_base(tx, ty, z):
    cyl("Toggle washer", (tx, ty, z + 0.006), 0.155, 0.012, nickel, bevel=0.003)
    cyl("Toggle nut", (tx, ty, z + 0.034), 0.135, 0.046, chrome, bevel=0.008, n=6)
    cyl("Toggle bushing", (tx, ty, z + 0.085), 0.085, 0.064, chrome, bevel=0.010)
    cyl("Toggle well", (tx, ty, z + 0.119), 0.052, 0.006, rubber, bevel=0)


def bat(tx, ty, z, ang):
    """The mini toggle's bat, leaning left (ang < 0) or right (ang > 0)."""
    pivot = Vector((tx, ty, z + 0.10))
    d = Vector((math.sin(ang), 0, math.cos(ang)))
    rot = (0, ang, 0)
    return [cyl("Toggle bat", pivot + 0.17 * d, 0.040, 0.34, chrome, rot, 0.034, 48),
            cyl("Toggle bat root", pivot + 0.015 * d, 0.056, 0.06, chrome, rot, 0.022, 48),
            cyl("Toggle bat tip", pivot + 0.33 * d, 0.052, 0.07, chrome, rot, 0.034, 48)]


# ---- the deck's own parts: the pedal's knob and toggle, by themselves -------------------------------------------
if DECK:
    catcher = box("Shadow floor", (0, 0, -0.05), (30, 30, 0.1), rubber, 0)
    catcher.is_shadow_catcher = True
    lights()
    anchors = read_anchors()
    KPX, KS = 4, 96                  # render at 4x; the strip cell is KS screen px
    R = G.KNOBS["Mix"][2] * G.UNIT
    a = knob("Deck", 0, 0, 0, R, G.KNOBS["Mix"][3])
    ortho = KS / 100.0 * (2 * R) / 0.88          # the knob fills 88 of the 96 px cell
    ortho = 2 * R * KS / 84.0
    cam = camera((0, 0, a["c"][2] * 0.6), 20, ortho=ortho, res=(KS * KPX, KS * KPX))
    pix = projector(cam, KS, KS)
    anchors["deck"] = {"size": KS, "knob": {k: pix(v) for k, v in a.items()}}
    render("deck_knob.png")
    for ob in [o for o in scene.objects if o.name.startswith("Deck")]:
        bpy.data.objects.remove(ob, do_unlink=True)
    TW, TH = 66, 66
    toggle_base(0, 0, 0)
    cam = camera((0, 0, 0.12), 20, ortho=TW / G.FW * G.PED_W, res=(TW * KPX, TH * KPX))
    anchors["deck"]["toggle"] = [TW, TH]
    for pos, ang in enumerate((-0.50, 0.50)):
        objs = bat(0, 0, 0, ang)
        render("deck_tog_%d.png" % pos)
        for o in objs:
            bpy.data.objects.remove(o, do_unlink=True)
    (OUT / "anchors.json").write_text(json.dumps(anchors, indent=1) + "\n")
    sys.exit(0)

# ---- the desk: an oiled butcher-block top (tools/desk_wood.py), also the pedal's shadow catcher ------------------
TABLE_W, TABLE_H, TABLE_CX = 18.0, 10.0, 2.72
wood = bpy.data.materials.new("Butcher block")
wood.use_nodes = True
wn = wood.node_tree
wb = wn.nodes["Principled BSDF"]
wtc = wn.nodes.new("ShaderNodeTexCoord")
wmp = wn.nodes.new("ShaderNodeMapping")
wmp.inputs["Location"].default_value = (0.5 - TABLE_CX / TABLE_W, 0.5, 0)
wmp.inputs["Scale"].default_value = (1.0 / TABLE_W, 1.0 / TABLE_H, 1)
wcol = wn.nodes.new("ShaderNodeTexImage")
wcol.image = bpy.data.images.load(str(OUT / "desk_albedo.png"))
wcol.interpolation = "Cubic"
whgt = wn.nodes.new("ShaderNodeTexImage")
whgt.image = bpy.data.images.load(str(OUT / "desk_height.png"))
whgt.image.colorspace_settings.name = "Non-Color"
wbump = wn.nodes.new("ShaderNodeBump")
wbump.inputs["Strength"].default_value = 0.22
wbump.inputs["Distance"].default_value = 0.012
wrough = wn.nodes.new("ShaderNodeMapRange")
wrough.inputs["To Min"].default_value = 0.68
wrough.inputs["To Max"].default_value = 0.50
wn.links.new(wtc.outputs["Object"], wmp.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], wcol.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], whgt.inputs["Vector"])
wn.links.new(wcol.outputs["Color"], wb.inputs["Base Color"])
wn.links.new(whgt.outputs["Color"], wbump.inputs["Height"])
wn.links.new(wbump.outputs["Normal"], wb.inputs["Normal"])
wn.links.new(whgt.outputs["Color"], wrough.inputs["Value"])
wn.links.new(wrough.outputs["Result"], wb.inputs["Roughness"])
wb.inputs["Coat Weight"].default_value = 0.10
wb.inputs["Coat Roughness"].default_value = 0.34

H = G.PED_H
bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
catcher = bpy.context.object
catcher.name = "Desk"
catcher.data.materials.append(wood)
catcher.is_shadow_catcher = not DESK

enamel = enamel_top()
box("Die-cast box", (0, 0, H / 2), (G.PED_W, G.PED_L, H), enamel, 0.17, 14)
box("Base plate", (0, 0, 0.012), (G.PED_W - 0.04, G.PED_L - 0.04, 0.05), rubber, 0.01)

# ---- knobs ------------------------------------------------------------------------------------------------------
anchors = {"knobs": {}}
for name, (u, v, r, h) in G.KNOBS.items():
    x, y = G.model_xy(u, v)
    anchors["knobs"][name] = knob(name, x, y, H, r * G.UNIT, h)


# ---- the algorithm selector: three domed raindrops in pink bezels -----------------------------------------------
def drop_loft(name, cu, cv, r, rings, mat, cap=True):
    """Rings of the drop outline, each (scale, z), about the middle of the drop."""
    path = G.drop_path(cu, cv, r, 96)
    mu, mv = cu, cv - r * 0.12
    bm = bmesh.new()
    loops = []
    for s, z in rings:
        loops.append([bm.verts.new((*G.model_xy(mu + (u - mu) * s, mv + (v - mv) * s), z)) for u, v in path])
    n = len(path)
    for la, lb in zip(loops, loops[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((la[i], lb[i], lb[j], la[j]))
    if cap:
        top = bm.verts.new((*G.model_xy(mu, mv), rings[-1][1] + 0.002))
        for i in range(n):
            bm.faces.new((loops[-1][i], top, loops[-1][(i + 1) % n]))
    bm.normal_update()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return link_mesh(name, bm, (0, 0, 0), mat)


DOME = [(1.0, H), (0.99, H + 0.030), (0.93, H + 0.056), (0.82, H + 0.076), (0.62, H + 0.093), (0.36, H + 0.103)]
DROPS = []
for i, u in enumerate(G.ALGO_U):
    drop_loft("Drop bezel %d" % i, u, G.ALGO_V, G.ALGO_R, [(1.20, H), (1.19, H + 0.022), (1.12, H + 0.034), (1.02, H + 0.022)],
              pink_enamel, cap=False)
    DROPS.append(drop_loft("Drop %d" % i, u, G.ALGO_V, G.ALGO_R, DOME, drop_dark))

# enamel pips where the print's little falling drops are
for k, (u, v, r) in enumerate(G.PIPS):
    drop_loft("Pip %d" % k, u, v, r, [(1.0, H), (0.9, H + 0.020), (0.62, H + 0.032), (0.3, H + 0.037)], pink_enamel)

# beads of water standing on the enamel
for k, (u, v, r) in enumerate(G.BEADS):
    x, y = G.model_xy(u, v)
    R = r * G.UNIT
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=5, radius=R)
    for vert in bm.verts:
        z = vert.co.z
        vert.co.z = z * (0.62 if z > 0 else 0.05)
        vert.co.y *= 1.10
    link_mesh("Bead %d" % k, bm, (x, y, H + R * 0.05 + 0.001), water)

# ---- the MODE mini toggle (its bat is rendered per position below) ----------------------------------------------
tx, ty = G.model_xy(*G.MODE_C)
toggle_base(tx, ty, H)

# ---- lamps: a chrome bezel and a dark red lens (the skin lights them) -------------------------------------------
for name, u in G.LED_U.items():
    x, y = G.model_xy(u, G.LED_V)
    r = G.LED_R * G.UNIT
    cyl("Lamp bezel", (x, y, H + 0.018), r * 1.40, 0.036, chrome, bevel=0.012, n=48)
    cyl("Lamp lens", (x, y, H + 0.040), r, 0.040, lens_off, bevel=0.018, n=48)

# ---- footswitches: washer, hex nut, bushing, domed plunger ------------------------------------------------------
FSX = {}
for name, (u, v) in G.FS.items():
    x, y = G.model_xy(u, v)
    FSX[name] = (x, y)
    cyl("Switch washer", (x, y, H + 0.010), 0.355, 0.020, nickel, bevel=0.004)
    o = cyl("Switch nut", (x, y, H + 0.058), 0.345, 0.076, nickel, bevel=0.013, n=6)
    o.rotation_euler = (0, 0, math.radians(8 if name == "On" else 34))
    cyl("Switch collar", (x, y, H + 0.11), 0.265, 0.045, chrome, bevel=0.012)
    cyl("Switch bushing", (x, y, H + 0.16), 0.215, 0.09, chrome, bevel=0.012)
    cyl("Switch plunger", (x, y, H + 0.26), 0.175, 0.16, chrome, bevel=0.060)

# ---- jacks in the back wall -------------------------------------------------------------------------------------
for k, u in enumerate(G.JACKS):
    x = G.model_xy(u, 0)[0]
    yb, z = G.PED_L / 2, H * 0.52
    rot = (math.pi / 2, 0, 0)
    r = 0.17 if k == 2 else 0.22
    cyl("Jack washer", (x, yb + 0.010, z), r * 1.16, 0.020, rubber, rot, bevel=0.004)
    cyl("Jack nut", (x, yb + 0.050, z), r, 0.070, chrome, rot, bevel=0.012, n=6)
    cyl("Jack sleeve", (x, yb + 0.115, z), r * 0.66, 0.080, nickel, rot, bevel=0.012)
    cyl("Jack bore", (x, yb + 0.160, z), r * 0.40, 0.012, rubber, rot, bevel=0)

lights()
cam = camera((CAMX, 0.0, H * 0.55), DIST, SHX, SHY)
pixel = projector(cam, SW, SH)

layout = {"knobs": {k: {n: pixel(p) for n, p in d.items()} for k, d in anchors["knobs"].items()}}
layout["face"] = [pixel((*G.model_xy(u, v), H)) for u, v in ((0, 0), (G.FW, 0), (G.FW, G.FH), (0, G.FH))]
layout["leds"] = {name: pixel((*G.model_xy(u, G.LED_V), H + 0.062)) for name, u in G.LED_U.items()}
layout["footswitch"] = {name: pixel((x, y, H + 0.22)) for name, (x, y) in FSX.items()}
gx, gy = (int(round(v)) for v in pixel((tx, ty, H + 0.22)))
layout["toggle"] = [gx - 33, gy - 33, 66, 66]
layout["drops"] = []
for u in G.ALGO_U:
    pts = [pixel((*G.model_xy(pu, pv), H + 0.04)) for pu, pv in G.drop_path(u, G.ALGO_V, G.ALGO_R * 1.20, 48)]
    x0, y0 = int(min(p[0] for p in pts)) - 7, int(min(p[1] for p in pts)) - 7
    x1, y1 = int(math.ceil(max(p[0] for p in pts))) + 7, int(math.ceil(max(p[1] for p in pts))) + 7
    layout["drops"].append([x0, y0, x1 - x0, y1 - y0])
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
print("BOX", layout["box"], "FACE", layout["face"])
if DRY:
    sys.exit(0)

if DESK:
    for ob in scene.objects:
        if ob.type == "MESH" and ob is not catcher:
            ob.hide_render = True
    render("desk_draft.png" if DRAFT else "desk.png")
    sys.exit(0)

old = read_anchors()
if "deck" in old:
    layout["deck"] = old["deck"]
(OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")


def border(x0, y0, w, h):
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    scene.render.border_min_x = (x0 + 0.01) / SW
    scene.render.border_max_x = (x0 + w + 0.01) / SW
    scene.render.border_min_y = (SH - y0 - h + 0.01) / SH
    scene.render.border_max_y = (SH - y0 + 0.01) / SH


render("pedal_draft.png" if DRAFT else "pedal.png")
if DRAFT:
    bat(tx, ty, H, -0.50)
    DROPS[1].data.materials[0] = drop_lit
    render("pedal_draft_live.png")
    sys.exit(0)

# the MODE toggle in each position, and each drop lit, as patches that line up with the plate
border(*layout["toggle"])
for pos, ang in enumerate((-0.50, 0.50)):
    objs = bat(tx, ty, H, ang)
    render("tog_mode_%d.png" % pos)
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
for i, ob in enumerate(DROPS):
    ob.data.materials[0] = drop_lit
    border(*layout["drops"][i])
    render("drop_%d.png" % i)
    ob.data.materials[0] = drop_dark
