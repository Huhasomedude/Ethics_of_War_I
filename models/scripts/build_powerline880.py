"""Modified Heavy Daisy Powerline 880-HV — multi-pump high-pressure pneumatic rifle.

Classic Powerline 880 DNA (Monte Carlo walnut stock, flat-sided receiver with bolt-action
pellet breech, long tapered barrel with hooded ramp sight, front-hinged fluted pump forend)
upgraded by Walsen Arms Co. into a lethal high-pressure air cannon:
  - Oversized brass-ringed high-pressure plenum cylinder + steel clamps & bypass line
  - Live analog pressure gauge (0-10 pumps) angled toward the shooter's eye (`gauge_needle` node)
  - Ported muzzle air-stripper / harmonic brake + compact brass-ringed scout optic
  - Separate animated nodes: `body`, `pump_arm` (hinges on front fulcrum), `bolt`, `pellet`,
    `gauge_needle`, `trigger`, plus sockets (`socket_muzzle`, `socket_grip_r`, `socket_grip_l`
    on `pump_arm`, `socket_sight_rear`, `socket_sight_front`).

Run:  python3 build_powerline880.py
Outputs (in models/):
  powerline_880.blend, powerline_880.glb, powerline_880.gltf, powerline_880.stats.json
"""
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy, bmesh
from mathutils import Vector, Matrix
from PIL import Image, ImageDraw
import eow, walsen

ASSET = os.path.dirname(HERE)
eow.reset()


def P(f, u, w=0.0):
    """Millimetres in design frame (f=forward, u=up, w=gun's right) -> Blender metres."""
    return Vector((-w / 1000.0, -f / 1000.0, u / 1000.0))


# ------------------------------------------------------------------ PBR materials (crisp, zero muddy bake)
def mat_pbr(name, hexcol, rough, metal, emit=None, emit_str=0.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = eow.srgb(hexcol)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat > 0 and "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = coat
    if emit and emit_str > 0:
        b.inputs["Emission Color"].default_value = eow.srgb(emit)
        b.inputs["Emission Strength"].default_value = emit_str
    return m


M_BLUED    = mat_pbr("M_P880_BluedSteel", "2d3138", 0.28, 0.94)
M_GUNMETAL = mat_pbr("M_P880_Gunmetal",   "4a4e54", 0.36, 0.88)
M_STEEL    = mat_pbr("M_P880_Steel",      "989896", 0.24, 0.96)
M_GRAPHITE = mat_pbr("M_P880_Graphite",   "26282a", 0.52, 0.65)
M_BRASS    = mat_pbr("M_P880_Brass",      "c0954c", 0.27, 0.94)
M_COPPER   = mat_pbr("M_P880_Copper",     "b56a42", 0.32, 0.92)
M_WALNUT   = mat_pbr("M_P880_Walnut",     "542c16", 0.44, 0.0, coat=0.22)
M_WALNUT_D = mat_pbr("M_P880_WalnutDark", "361b0d", 0.54, 0.0)
M_RUBBER   = mat_pbr("M_P880_Rubber",     "1a1918", 0.84, 0.0)
M_OXIDE    = mat_pbr("M_P880_OxideRed",   "a83820", 0.46, 0.20)
M_LEAD     = mat_pbr("M_P880_Lead",       "666970", 0.42, 0.88)
M_LENS     = mat_pbr("M_P880_OpticLens",  "2c789c", 0.08, 0.25, "1f6b8e", 0.45, coat=0.9)
M_BORE     = mat_pbr("M_P880_Bore",       "060607", 0.90, 0.0)
M_INK      = mat_pbr("M_P880_StampInk",   "0d0a07", 0.60, 0.0)
M_BEAD     = mat_pbr("M_P880_FrontBead",  "ff8822", 0.22, 0.1, "ff7711", 2.6)


def make_gauge_material():
    """Paint a crisp high-contrast 0-10 pump pressure dial face."""
    S = 512
    im = Image.new("RGB", (S, S), (235, 226, 204))
    dr = ImageDraw.Draw(im)
    cx = cy = S // 2
    dr.ellipse([8, 8, S - 8, S - 8], fill=(238, 230, 210), outline=(45, 38, 30), width=10)
    dr.ellipse([26, 26, S - 26, S - 26], outline=(110, 96, 78), width=3)

    # Color zones: 0-2 grey (inert), 3-7 green/amber (fireable), 8-10 red (OVERPRESSURE 1-shot!)
    # Angles in degrees clockwise from bottom-left (-225 deg -> +45 deg, 270 deg sweep)
    def ang_deg(pump):
        return 135 + (pump / 10.0) * 270.0

    # Draw thick arc strips using short radial segments
    for step in range(300):
        t = step / 300.0 * 10.0
        a0 = math.radians(ang_deg(t))
        a1 = math.radians(ang_deg(t + 0.05))
        if t < 2.9:
            col = (145, 140, 132)
        elif t < 7.8:
            col = (56, 138, 68)
        else:
            col = (196, 38, 28)
        for r in range(175, 206, 2):
            dr.line([(cx + r * math.cos(a0), cy + r * math.sin(a0)),
                     (cx + r * math.cos(a1), cy + r * math.sin(a1))], fill=col, width=4)

    # Tick marks 0..10
    for p in range(11):
        a = math.radians(ang_deg(p))
        r0 = 152 if p in (0, 3, 5, 10) else 166
        r1 = 212
        col = (180, 28, 20) if p >= 8 else (24, 20, 18)
        dr.line([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)),
                 (cx + r1 * math.cos(a), cy + r1 * math.sin(a))], fill=col, width=8 if p in (0, 3, 10) else 5)
        # Bold dot indicator for 3 (min) and 10 (max)
        if p in (3, 10):
            rr = 132
            dr.ellipse([cx + rr * math.cos(a) - 10, cy + rr * math.sin(a) - 10,
                        cx + rr * math.cos(a) + 10, cy + rr * math.sin(a) + 10],
                       fill=(196, 38, 28) if p == 10 else (48, 128, 60))

    # Inner decorative dial rings & center boss shadow
    dr.ellipse([cx - 95, cy - 95, cx + 95, cy + 95], outline=(160, 148, 128), width=3)
    dr.rectangle([cx - 72, cy + 88, cx + 72, cy + 128], fill=(38, 34, 30))
    dr.rectangle([cx - 64, cy + 96, cx + 64, cy + 120], fill=(185, 140, 68))

    texdir = os.path.join(ASSET, "textures")
    os.makedirs(texdir, exist_ok=True)
    path = os.path.join(texdir, "T_Powerline880_Gauge.png")
    im.save(path, optimize=True)

    m = bpy.data.materials.new("M_P880_GaugeFace")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(path)
    img.pack()
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.35
    bsdf.inputs["Roughness"].default_value = 0.25
    return m


M_GAUGE = make_gauge_material()


# ------------------------------------------------------------------ geometry helpers
def finish(ob, bevel=0.5, seg=2, angle=34):
    if bevel:
        m = ob.modifiers.new("bev", "BEVEL")
        m.width = bevel / 1000.0
        m.segments = seg
        m.limit_method = "ANGLE"
        m.angle_limit = math.radians(35)
        eow.apply_modifiers(ob)
    for p in ob.data.polygons:
        p.use_smooth = True
    ob.data.set_sharp_from_angle(angle=math.radians(angle))
    return ob


def rings(name, loops, mat, cap_ends=True):
    n = len(loops[0])
    verts = [v for lp in loops for v in lp]
    faces = []
    if cap_ends:
        faces.append(list(range(n))[::-1])
        faces.append([(len(loops) - 1) * n + i for i in range(n)])
    for k in range(len(loops) - 1):
        for i in range(n):
            a, b = k * n + i, k * n + (i + 1) % n
            faces.append([a, b, b + n, a + n])
    return eow.mesh_object(name, verts, faces, mat)


def prism(name, pts, width, mat, w=0.0, bevel=0.6):
    loops = [[P(f, u, w + s * width / 2.0) for f, u in pts] for s in (-1, 1)]
    return finish(rings(name, loops, mat), bevel)


def box(name, f0, f1, u0, u1, w0, w1, mat, bevel=0.4, skew=0.0):
    pts = [(f0, u0), (f1, u0), (f1 + skew, u1), (f0 + skew, u1)]
    loops = [[P(f, u, w) for f, u in pts] for w in (w0, w1)]
    return finish(rings(name, loops, mat), bevel)


def octa(name, sections, mat, bevel=0.45):
    loops = []
    for f, hw, u0, u1, c in sections:
        pts = [(hw - c, u1), (hw, u1 - c), (hw, u0 + c), (hw - c, u0),
               (-hw + c, u0), (-hw, u0 + c), (-hw, u1 - c), (-hw + c, u1)]
        loops.append([P(f, u, x) for x, u in pts])
    return finish(rings(name, loops, mat), bevel)


def cyl(name, f0, f1, r0, mat, u=68.0, w=0.0, seg=24, bevel=0.35, r1=None):
    r1 = r0 if r1 is None else r1
    loops = [[P(f, u + r * math.sin(2 * math.pi * i / seg), w + r * math.cos(2 * math.pi * i / seg))
              for i in range(seg)] for f, r in ((f0, r0), (f1, r1))]
    return finish(rings(name, loops, mat), bevel)


def pin(name, f, u, r, w0, w1, mat, seg=14, bevel=0.25):
    loops = [[P(f + r * math.cos(2 * math.pi * i / seg), u + r * math.sin(2 * math.pi * i / seg), w)
              for i in range(seg)] for w in (w0, w1)]
    return finish(rings(name, loops, mat), bevel)


def tube_between(name, a, b, r, mat, seg=14, bevel=0.0):
    a, b = Vector(a), Vector(b)
    d = b - a
    x = d.orthogonal().normalized()
    y = d.normalized().cross(x)
    loops = [[p + (x * math.cos(2 * math.pi * i / seg) + y * math.sin(2 * math.pi * i / seg)) * (r / 1000.0)
              for i in range(seg)] for p in (a, b)]
    return finish(rings(name, loops, mat), bevel)


def cut(ob, cutters):
    for c in cutters:
        m = ob.modifiers.new("cut", "BOOLEAN")
        m.object = c
        m.operation = "DIFFERENCE"
        m.solver = "EXACT"
        eow.apply_modifiers(ob)
        bpy.data.objects.remove(c)
    for p in ob.data.polygons:
        p.use_smooth = True
    ob.data.set_sharp_from_angle(angle=math.radians(34))
    return ob


def flat_poly(name, pts, side, face, mat, depth=0.32):
    loops = [[P(f, u, side * (face + d)) for f, u in pts] for d in (-0.20, depth)]
    ob = rings(name, loops, mat)
    bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(ob.data); bm.free()
    return ob


def stamp_text(parts, name, text, f, u, cap, side, face, mat=M_INK, max_w=None, weight=0.16):
    lines, w = walsen.text_lines(text)
    k = cap / 6.0
    kx = min(k, max_w / w) if max_w else k
    lines = [[(x * kx / k, y) for x, y in l] for l in lines]
    for i, q in enumerate(walsen.stroke_quads(lines, 6 * weight)):
        parts.append(flat_poly(f"{name}{i}", [(f + side * x * k, u + y * k) for x, y in q], side, face, mat))


def stamp_mark(parts, name, f, u, r, side, face, mat=M_INK):
    for i, poly in enumerate(walsen.mark_polygons()):
        parts.append(flat_poly(f"{name}{i}", [(f + side * x * r, u + y * r) for x, y in poly], side, face, mat))


body, pump_arm, bolt_parts, pellet_parts, needle_parts, trig_parts = [], [], [], [], [], []

# ================================================================== 1. MONTE CARLO WALNUT STOCK
# Sculpted elliptical cross-sections from rubber buttpad (f=-330) through cheek comb & slender wrist into receiver (f=+12)
stock_secs = [
    # (f, u_bot, u_top, half_w, cheek_bias)
    (-322, -74,  48, 20.5, 0.0),
    (-300, -70,  50, 21.5, 0.0),
    (-240, -56,  55, 22.0, 2.5),   # Monte Carlo raised cheek rest
    (-175, -42,  54, 21.0, 3.0),
    (-135, -34,  40, 18.0, 1.0),   # comb drop into grip wrist
    (-95,  -38,  34, 15.8, 0.0),   # slender rifle pistol-grip neck
    (-52,  -46,  42, 16.5, 0.0),   # curved grip swell
    (-15,  -12,  54, 16.8, 0.0),   # receiver mating tang
    ( 12,   12,  62, 16.5, 0.0),
]
loops = []
NSEG = 20
for f, u0, u1, hw, cb in stock_secs:
    um, uh = 0.5 * (u0 + u1), 0.5 * (u1 - u0)
    lp = []
    for i in range(NSEG):
        th = 2.0 * math.pi * i / NSEG
        c, s = math.cos(th), math.sin(th)
        # Superellipse gives crisp rifle-stock flats with rounded comb & toe
        w_ = math.copysign(abs(c) ** 0.78, c) * hw
        # Slight Monte Carlo cheek swell on left side (w < 0)
        if w_ < 0 and s > -0.1:
            w_ -= cb * (0.5 + 0.5 * s)
        u_ = um + math.copysign(abs(s) ** 0.85, s) * uh
        lp.append(P(f, u_, w_))
    loops.append(lp)
body.append(finish(rings("stock_wood", loops, M_WALNUT), 0.6))

# Ventilated rubber recoil pad at butt + brass spacer plate
body.append(octa("butt_spacer", [(-326, 20.5, -75, 49, 8.0), (-321, 20.8, -75, 49, 8.0)], M_BRASS, 0.3))
body.append(octa("butt_pad",    [(-342, 19.6, -74, 48, 8.5), (-326, 20.6, -75, 49, 8.5)], M_RUBBER, 1.0))

# Pistol grip lower drop + brass grip cap (gives the iconic curved 880 grip silhouette)
body.append(prism("grip_horn", [(-88, -16), (-20, -10), (-26, -42), (-54, -74), (-78, -68), (-94, -38)], 29.0, M_WALNUT, bevel=4.5))
body.append(prism("grip_cap",  [(-74, -68), (-50, -76), (-47, -81), (-76, -73)], 30.5, M_BRASS, bevel=0.8))
# Brass reinforcement through-bolt across the stock wrist
body.append(pin("wrist_bolt", -22, 34, 4.5, -18.2, 18.2, M_BRASS, seg=14))
body.append(pin("sling_stud", -280, -68, 3.2, -5.0, 5.0, M_STEEL, seg=10))

# ================================================================== 2. FLAT-SIDED RECEIVER & PELLET BREECH
rec = octa("receiver", [
    (-12, 16.2, 18, 82, 3.5),
    (  4, 17.5, 16, 86, 4.0),
    (178, 17.5, 16, 86, 4.0),
    (194, 15.8, 19, 83, 4.0),
], M_BLUED, 0.7)
# Carve classic open bolt-action pellet loading breech trough on top-right
cut(rec, [
    box("breech_slot", 42, 108, 66, 98, -7.5, 22.0, M_BORE, 0.0),
    box("bolt_track",   8,  52, 62, 74,  7.0, 24.0, M_BORE, 0.0),
    box("rec_scallop_l", 18, 168, 25, 42, -22, -16.2, M_BLUED, 0.0),
    box("rec_scallop_r", 18, 168, 25, 42,  16.2, 22, M_BLUED, 0.0),
])
body.append(rec)

# Brass loading trough insert inside the breech so the silver/lead pellet contrasts clearly
body.append(box("breech_tray", 46, 104, 62.5, 67.2, -6.5, 7.0, M_BRASS, 0.3))
# Top dovetail rail along receiver
body.append(prism("dovetail_rail", [(10, 85), (176, 85), (174, 90.5), (12, 90.5)], 14.0, M_GRAPHITE, bevel=0.4))
# Oxide-red crossbolt safety button + receiver assembly hex pins
body.append(pin("safety_btn", 12, 28, 4.6, -19.2, 19.2, M_OXIDE, seg=14, bevel=0.5))
for f_pin, u_pin in ((22, 52), (120, 48), (168, 52), (168, 28)):
    body.append(pin(f"rec_pin_{f_pin}_{u_pin}", f_pin, u_pin, 2.8, -18.0, 18.0, M_STEEL, seg=10))

# Brass Walsen / Daisy Powerline 880-HV maker's plate on the left (player-facing!) side of receiver
body.append(box("maker_plate", 38, 152, 46, 66, -18.3, -17.0, M_BRASS, 0.35))
stamp_mark(body, "mk_", 142.0, 56.0, 6.2, -1, 18.3)
stamp_text(body, "pm_", "POWERLINE 880-HV", 132.0, 56.5, 5.2, -1, 18.3, max_w=88)
stamp_text(body, "pw_", "WALSEN PNEUMATIC WORKS", 132.0, 49.0, 2.9, -1, 18.3, max_w=88, weight=0.14)

# Trigger guard & trigger blade
guard = prism("tguard", [(-18, 18), (52, 18), (56, 8), (48, -18), (38, -24), (-4, -24), (-16, -16), (-22, 6)], 10.5, M_GRAPHITE, bevel=1.8)
cut(guard, [prism("tguard_v", [(-12, 18), (46, 18), (42, -14), (34, -18), (0, -18), (-10, -12)], 24.0, M_GRAPHITE, bevel=1.2)])
body.append(guard)
trig_parts.append(prism("trigger", [(14, 18), (22, 18), (19, 2), (24, -11), (17, -13), (11, 2)], 5.2, M_OXIDE, bevel=0.8))

# ================================================================== 3. RECIPROCATING BOLT & LEAD PELLET
# Pivot of bolt at (f=46, u=71, w=0); slides back along -f when loading!
bolt_parts.append(cyl("bolt_shaft", 18, 60, 5.6, M_STEEL, u=71.0, seg=18, bevel=0.3))
bolt_parts.append(cyl("bolt_probe", 58, 92, 2.6, M_BRASS, u=71.0, seg=14, bevel=0.2))
bolt_parts.append(tube_between("bolt_stem", P(36, 71, 5), P(32, 64, 29), 3.6, M_STEEL, seg=12))
# Classic round knurled brass bolt knob
knob = cyl("bolt_knob", 26, 38, 7.2, M_BRASS, u=63.0, w=32.0, seg=16, bevel=1.8)
bolt_parts.append(knob)

# Lead Diabolo pellet sitting in breech tray (visible while loading!)
pellet_parts.append(cyl("pellet_head", 72, 77, 3.2, M_LEAD, u=68.0, seg=14, bevel=0.6, r1=2.4))
pellet_parts.append(cyl("pellet_waist", 68, 72, 1.9, M_LEAD, u=68.0, seg=14, bevel=0.2, r1=3.0))
pellet_parts.append(cyl("pellet_skirt", 64, 68, 3.4, M_LEAD, u=68.0, seg=14, bevel=0.3, r1=1.9))

# ================================================================== 4. LIVE ANALOG PRESSURE GAUGE (0-10 PUMPS!)
# Placed on left-top flank angled slightly upward/back so the shooter reads every pump directly on the gun!
GF, GU, GW = 134.0, 86.0, -30.5
# Standoff neck from receiver into brass gauge drum
body.append(tube_between("gauge_neck", P(GF, 72, -16), P(GF, GU, GW + 5), 5.2, M_BRASS, seg=12))
# Gauge drum facing -f (toward shooter's eye!) with subtle 12-deg tilt toward right/eye
G_CENTER = P(GF, GU, GW)
# Build gauge drum & dial in local gauge coordinates facing toward shooter (+Y in Blender = -f)
def gauge_pt(rx, ry, depth):
    """rx = right on face (gun's +w), ry = up on face (+u), depth = forward (+f)."""
    # Slight yaw toward shooter's centerline so it reads crisp from hip & ADS
    yaw = math.radians(16)
    f = GF + depth * math.cos(yaw) + rx * math.sin(yaw)
    w = GW - depth * math.sin(yaw) + rx * math.cos(yaw)
    u = GU + ry
    return P(f, u, w)

# Heavy machined brass bezel + dark casing
R_G = 16.5
GSEG = 28
# Hollowed brass gauge housing: solid rear body + proud outer bezel ring leaving the dial recessed inside
g_back = [[gauge_pt(rr * math.cos(2 * math.pi * i / GSEG), rr * math.sin(2 * math.pi * i / GSEG), d) for i in range(GSEG)]
          for d, rr in ((12.0, R_G - 1.5), (10.0, R_G), (-1.4, R_G))]
body.append(finish(rings("gauge_housing", g_back, M_BRASS), 0.25))
g_rim = [[gauge_pt(rr * math.cos(2 * math.pi * i / GSEG), rr * math.sin(2 * math.pi * i / GSEG), d) for i in range(GSEG)]
         for d, rr in ((-1.4, R_G), (-5.6, R_G + 0.8), (-6.4, R_G - 1.6), (-1.8, R_G - 2.0))]
body.append(finish(rings("gauge_bezel_rim", g_rim, M_BRASS, cap_ends=False), 0.2))

# Protective steel cage bar over gauge
body.append(tube_between("gauge_guard_t", gauge_pt(-14, 15, -6), gauge_pt(14, 15, -6), 1.8, M_GRAPHITE, seg=8))
body.append(tube_between("gauge_guard_b", gauge_pt(-14, -15, -6), gauge_pt(14, -15, -6), 1.8, M_GRAPHITE, seg=8))

# Dial face disc with UV mapping directly to T_Powerline880_Gauge.png!
R_FACE = R_G - 2.3
dial_verts = [gauge_pt(0, 0, -2.6)] + [
    gauge_pt(R_FACE * math.cos(2 * math.pi * i / GSEG), R_FACE * math.sin(2 * math.pi * i / GSEG), -2.6)
    for i in range(GSEG)
]
# Face pointing toward shooter (-f): normal points along -depth -> reverse winding if needed
dial_faces = [[0, 1 + (i + 1) % GSEG, 1 + i] for i in range(GSEG)]
dial_ob = eow.mesh_object("gauge_dial", dial_verts, dial_faces, M_GAUGE)
# Ensure normals face shooter (-f -> Blender +Y)
bm = bmesh.new(); bm.from_mesh(dial_ob.data)
uv_lay = bm.loops.layers.uv.new("UVMap")
for f_ in bm.faces:
    if f_.normal.y < 0:
        f_.normal_flip()
    for lp in f_.loops:
        idx = lp.vert.index
        if idx == 0:
            lp[uv_lay].uv = (0.5, 0.5)
        else:
            ang = 2 * math.pi * (idx - 1) / GSEG
            # Map gauge_pt(rx, ry) -> image (u_tex, v_tex)
            lp[uv_lay].uv = (0.5 + 0.48 * math.cos(ang), 0.5 + 0.48 * math.sin(ang))
bm.to_mesh(dial_ob.data); bm.free()
body.append(dial_ob)

# Live gauge needle (separate node! Pivot at gauge face center; rotates around its viewing normal)
# Starts pointing at 0 pumps (bottom-left: -135 deg in standard math, which is +135 deg in PIL y-down)
# In gauge_pt(rx, ry): +rx is right, +ry is up. PIL angle 135 deg (y-down) = bottom-left = (-cos45, -sin45)
# Point needle straight UP (+ry = pump 5 mid-dial) in rest pose; Babylon rotates local Y/axis across -135..+135 deg!
needle_pts = [gauge_pt(x, y, -4.2) for x, y in ((-1.4, -3.5), (1.4, -3.5), (0.5, 13.0), (-0.5, 13.0))]
needle_back = [gauge_pt(x, y, -3.2) for x, y in ((-1.4, -3.5), (1.4, -3.5), (0.5, 13.0), (-0.5, 13.0))]
needle_ob = rings("gauge_needle_blade", [needle_back, needle_pts], M_OXIDE)
needle_cap = tube_between("gauge_needle_pin", gauge_pt(0, 0, -2.6), gauge_pt(0, 0, -5.0), 2.6, M_BRASS, seg=12)
needle_parts.extend([needle_ob, needle_cap])

# ================================================================== 5. HIGH-PRESSURE PLENUM, BARREL, MUZZLE BRAKE & OPTIC
# Oversized Walsen pneumatic plenum reservoir beneath barrel (f = 180..418, u = 38)
body.append(cyl("plenum_main", 178, 418, 15.2, M_BLUED, u=38.0, seg=28, bevel=0.5))
body.append(cyl("plenum_cap",  416, 434, 16.4, M_BRASS, u=38.0, seg=24, bevel=1.0))
body.append(cyl("plenum_hex",  433, 441,  8.5, M_STEEL, u=38.0, seg=6,  bevel=0.4))
# Brass machined heat/reinforcement bands along the plenum cylinder
for f_band in (212, 260, 308, 356, 398):
    body.append(cyl(f"plenum_ring_{f_band}", f_band, f_band + 7.5, 16.6, M_BRASS, u=38.0, seg=24, bevel=0.5))
# High-pressure copper/brass transfer pipe looping from plenum back into valve block
body.append(tube_between("hp_pipe_1", P(205, 38, -14), P(192, 34, -20), 3.4, M_COPPER, seg=10))
body.append(tube_between("hp_pipe_2", P(192, 34, -20), P(115, 34, -20), 3.4, M_COPPER, seg=10))
body.append(tube_between("hp_pipe_3", P(115, 34, -20), P(104, 42, -15), 3.4, M_COPPER, seg=10))
for f_nut in (122, 184):
    body.append(cyl(f"hp_nut_{f_nut}", f_nut, f_nut + 7, 5.2, M_BRASS, u=34.0, w=-20.0, seg=6, bevel=0.3))

# Long slender tapered blued-steel Powerline barrel (f = 180..625, u = 68)
bar = cyl("barrel_main", 180, 625, 9.6, M_BLUED, u=68.0, seg=24, bevel=0.3, r1=8.2)
cut(bar, [cyl("bore_cut", 575, 645, 3.8, M_BORE, u=68.0, seg=16, bevel=0.0)])
body.append(bar)
body.append(cyl("bore_floor", 573, 576, 4.0, M_BORE, u=68.0, seg=16, bevel=0.0))

# Heavy steel barrel-to-plenum clamp bands with hex bolts (gives industrial Walsen silhouette!)
for f_cl in (225, 396):
    body.append(octa(f"clamp_{f_cl}", [(f_cl, 17.8, 22, 78, 5.5), (f_cl + 18, 17.8, 22, 78, 5.5)], M_GRAPHITE, 0.7))
    body.append(pin(f"clamp_bolt_{f_cl}", f_cl + 9, 54, 3.2, -19.5, 19.5, M_STEEL, seg=6))

# Mid-barrel harmonic stabilizer sleeve (ventilated)
stab = cyl("harmonic_sleeve", 455, 535, 11.8, M_GUNMETAL, u=68.0, seg=20, bevel=0.6)
body.append(stab)
for f_fl in (464, 484, 504, 524):
    body.append(cyl(f"stab_ring_{f_fl}", f_fl, f_fl + 4.5, 12.6, M_BRASS, u=68.0, seg=20, bevel=0.3))

# Ported high-velocity air-stripper muzzle brake + brass crown (f = 612..668)
brake = octa("muzzle_brake", [
    (610, 12.2, 55.8, 80.2, 4.5),
    (616, 13.8, 54.2, 81.8, 5.0),
    (660, 13.8, 54.2, 81.8, 5.0),
    (666, 12.0, 56.0, 80.0, 4.5),
], M_GRAPHITE, 0.5)
b_cuts = [cyl("brake_bore", 595, 680, 6.2, M_BORE, u=68.0, seg=18, bevel=0.0)]
for k in range(3):
    fk = 622 + k * 12.5
    b_cuts.append(box(f"bport_{k}", fk, fk + 7.5, 62, 74, -22, 22, M_BORE, 0.4, skew=3.0))
cut(brake, b_cuts)
body.append(brake)
crown = cyl("muzzle_crown", 663, 672, 9.2, M_BRASS, u=68.0, seg=20, bevel=0.5)
cut(crown, [cyl("crown_bore", 650, 685, 6.2, M_BORE, u=68.0, seg=16, bevel=0.0)])
body.append(crown)

# Classic Daisy hooded ramp front sight + bright fiber/brass bead (f = 574..612)
body.append(prism("fs_ramp", [(572, 76), (608, 76), (604, 93), (593, 93)], 5.2, M_GRAPHITE, bevel=0.4))
hood = cyl("fs_hood", 588, 608, 10.5, M_BLUED, u=91.5, seg=20, bevel=0.3)
cut(hood, [cyl("fs_hood_in", 584, 612, 8.6, M_BORE, u=91.5, seg=20, bevel=0.0)])
body.append(hood)
body.append(cyl("fs_bead", 594, 601, 1.7, M_BEAD, u=91.5, seg=12, bevel=0.3))

# Rear tangent peep sight + compact brass-ringed Walsen Scout Optic on elevated rings
body.append(prism("rs_base", [(175, 84), (206, 84), (202, 94), (178, 94)], 11.0, M_GRAPHITE, bevel=0.4))
for f_rg in (48, 148):
    body.append(prism(f"scope_mount_{f_rg}", [(f_rg - 7, 89), (f_rg + 7, 89), (f_rg + 6, 104), (f_rg - 6, 104)], 15.0, M_GRAPHITE, bevel=0.4))
    body.append(cyl(f"scope_ring_{f_rg}", f_rg - 6, f_rg + 6, 14.5, M_BRASS, u=112.0, seg=20, bevel=0.5))
body.append(cyl("scope_tube", 26, 176, 12.2, M_BLUED, u=112.0, seg=22, bevel=0.3))
body.append(cyl("scope_eye",  -6,  28, 15.5, M_GRAPHITE, u=112.0, seg=22, bevel=0.6, r1=12.6))
body.append(cyl("scope_obj", 174, 214, 12.6, M_GRAPHITE, u=112.0, seg=22, bevel=0.6, r1=16.8))
body.append(cyl("scope_lens_r", -7.2, -5.2, 13.2, M_LENS, u=112.0, seg=20, bevel=0.0))
body.append(cyl("scope_lens_f", 212.5, 215.0, 14.4, M_LENS, u=112.0, seg=20, bevel=0.0))
body.append(cyl("scope_turret", 92, 104, 5.2, M_BRASS, u=126.0, seg=14, bevel=0.4))

# ================================================================== 6. ICONIC FRONT-HINGED PUMP FOREND (`pump_arm`)
# Hinges around front fulcrum pin at (f = 406, u = 22, w = 0) — swings down 65 deg when pumping!
PIV_PUMP = (406.0, 22.0, 0.0)
body.append(pin("pump_fulcrum", 406, 22, 4.4, -20.5, 20.5, M_STEEL, seg=14))
# Steel clevis ears mounted on pump arm around fulcrum
pump_arm.append(octa("pump_hinge_box", [(384, 17.5, 6, 30, 4.5), (414, 17.5, 10, 30, 4.5)], M_GRAPHITE, 0.6))
# Long contoured Daisy 880 fluted pump forend body (f = 186..396)
p_body = octa("pump_forend", [
    (184, 16.5,  2, 26, 6.0),
    (204, 20.5, -6, 28, 7.5),
    (365, 19.5, -5, 28, 7.0),
    (395, 17.0,  4, 28, 6.0),
], M_WALNUT_D, 1.0)
# Deep transverse finger-grip flutes along the bottom & flanks of the pump handle (unmistakable Powerline 880 look!)
p_cuts = [cyl("pump_plenum_cradle", 170, 420, 16.0, M_BORE, u=38.0, seg=24, bevel=0.0)]
for k in range(11):
    fk = 216 + k * 13.5
    p_cuts.append(box(f"pflute_{k}", fk, fk + 5.5, -10, 10, -24, 24, M_WALNUT_D, 0.5))
cut(p_body, p_cuts)
pump_arm.append(p_body)

# Side walnut inlays + brass grip bolts on pump arm + heavy forged steel compression linkage arms
for sd in (-1, 1):
    pump_arm.append(box(f"pump_rail_{sd}", 208, 378, 12, 21, sd * 18.2, sd * 21.4, M_WALNUT, 0.7))
    pump_arm.append(tube_between(f"pump_link_{sd}", P(332, 18, sd * 17.5), P(248, 34, sd * 15.5), 3.0, M_STEEL, seg=10))
    pump_arm.append(pin(f"pump_lpin_{sd}", 332, 18, 3.8, sd * 15.5, sd * 21.5, M_BRASS, seg=10))
pump_arm.append(prism("pump_front_hook", [(368, -5), (392, -5), (396, 8), (376, 8)], 28.0, M_RUBBER, bevel=1.5))

# ================================================================== ASSEMBLE HIERARCHY & SOCKETS
root = eow.empty("Powerline880")
groups = {
    "body": (body, (0, 0, 0)),
    "pump_arm": (pump_arm, PIV_PUMP),
    "bolt": (bolt_parts, (46, 71, 0)),
    "pellet": (pellet_parts, (70, 68, 0)),
    "gauge_needle": (needle_parts, (GF - 3.5, GU, GW)),
    "trigger": (trig_parts, (18, 14, 0)),
}
obs = {}
for k, (parts_list, piv) in groups.items():
    o = eow.join(parts_list, k)
    eow.select_only([o])
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    tm = o.modifiers.new("tri", "TRIANGULATE")
    tm.keep_custom_normals = True
    eow.apply_modifiers(o)
    bpy.context.scene.cursor.location = P(*piv)
    eow.select_only([o])
    bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
    o.parent = root
    o.matrix_parent_inverse.identity()
    obs[k] = o


def socket(name, f, u, w=0.0, parent=root):
    bpy.context.view_layer.update()
    e = eow.empty(name, parent=parent)
    e.matrix_parent_inverse = parent.matrix_world.inverted()
    e.location = P(f, u, w)
    return e


socket("socket_muzzle", 674, 68)
socket("socket_grip_r", -42, -26)
socket("socket_grip_l", 285, 6, -4, parent=obs["pump_arm"])
socket("socket_sight_rear", 18, 112)
socket("socket_sight_front", 598, 91.5)
socket("socket_trigger", 18, 2)
socket("socket_breech", 72, 70, 4)

# Export .glb, .gltf, .blend
eow.export_glb(os.path.join(ASSET, "powerline_880.glb"))
eow.save_blend(os.path.join(ASSET, "powerline_880.blend"))

st = eow.stats(list(obs.values()))
dims = [o.matrix_world @ Vector(c) for o in obs.values() for c in o.bound_box]
st["dimensions_m"] = {a: round(max(v[i] for v in dims) - min(v[i] for v in dims), 4) for i, a in enumerate(("width", "length", "height"))}
eow.write_json(os.path.join(ASSET, "powerline_880.stats.json"), st)
print("POWERLINE_STATS", st)

if os.environ.get("EOW_NORENDER") != "1":
    center = P(170, 42, 0)
    cam = eow.studio(0.55, center)
    out = os.path.join(ASSET, "previews")
    os.makedirs(out, exist_ok=True)
    views = {
        "hero": dict(direction=(0.9, -0.55, 0.35), dist=1.35, lens=72),
        "left": dict(direction=(1.0, 0.0, 0.04), dist=1.6, lens=80),
        "gauge": dict(direction=(0.55, 0.85, 0.35), center=P(105, 72, -10), dist=0.38, lens=70),
    }
    for vname, v in views.items():
        c_ = v.pop("center", center)
        eow.shot(cam, os.path.join(out, f"powerline880_{vname}.png"), center=c_, res=(1024, 600), **v)
