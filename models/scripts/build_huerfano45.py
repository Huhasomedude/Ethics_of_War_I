"""Huerfano .45 - original fictional .45 ACP semi-automatic (A0.1 revision P2).

Run:  python build_huerfano45.py            (with the `bpy` module)
  or: blender -b --factory-startup -P build_huerfano45.py
Env:  EOW_QUICK=1 for fast low-res iteration, EOW_NORENDER=1 to skip renders.

Design frame used below: f = forward, u = up, w = gun's right, all in millimetres.
The root origin matches the game's viewmodel: bore axis at u = +27, and the trigger/grip land where the
game's own model has them. A0 put the origin 45 mm too far forward; SHIFT corrects that without reshaping.
"""
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy, bmesh
from mathutils import Vector
import eow
sys.path.insert(0, HERE)
import walsen

ASSET = os.path.dirname(HERE)
eow.reset()

S = eow.surface
srgb = eow.srgb
gunmetal = S("gunmetal", srgb("56585b"), 0.36, 1.0, wear=srgb("a9a8a4"), wear_amount=0.75,
             grime=srgb("241d18"), grime_amount=0.45, bump=0.000012)
steel = S("steel", srgb("8f8c86"), 0.27, 1.0, wear=srgb("d8d5cc"), wear_amount=0.5,
          grime=srgb("35271c"), grime_amount=0.45, bump=0.000010, noise_scale=90)
graphite = S("graphite", srgb("3c3d3c"), 0.55, 0.65, wear=srgb("77756f"), wear_amount=0.55,
             grime=srgb("3a2c1f"), grime_amount=0.35, bump=0.00003, bump_scale=1400)
polymer = S("polymer", srgb("3d3229"), 0.72, 0.0, grime=srgb("4a3a2a"), grime_amount=0.4,
            bump=0.00045, bump_scale=750, bevel=0.0008)
brass = S("brass", srgb("a8834a"), 0.3, 1.0, grime=srgb("3c2a14"), grime_amount=0.55, variation=0.18)
oxide = S("oxide", srgb("8a3b1f"), 0.55, 0.2, wear=srgb("9a958c"), wear_amount=0.8, variation=0.2)
walnut = S("walnut", srgb("4a2a17"), 0.48, 0.0, grime=srgb("1c100a"), grime_amount=0.5, variation=0.35,
           noise_scale=160, bump=0.00006, bump_scale=900, bevel=0.0003)
black = S("bore", srgb("050505"), 0.8, 0.0, bevel=0)


SHIFT = 45.0    # mm: design frame -> root frame (see module docstring)


def P(f, u, w=0.0):
    return Vector((-w / 1000, -(f + SHIFT) / 1000, u / 1000))


def finish(ob, bevel=0.6, segments=2, angle=32):
    if bevel:
        m = ob.modifiers.new("bevel", "BEVEL")
        m.width = bevel / 1000
        m.segments = segments
        m.limit_method = "ANGLE"
        m.angle_limit = math.radians(34)
        m.harden_normals = False
        eow.apply_modifiers(ob)
    for p in ob.data.polygons:
        p.use_smooth = True
    ob.data.set_sharp_from_angle(angle=math.radians(angle))
    return ob


def rings(name, loops, mat):
    n = len(loops[0])
    verts = [v for loop in loops for v in loop]
    faces = [list(range(n))[::-1], [(len(loops) - 1) * n + i for i in range(n)]]
    for k in range(len(loops) - 1):
        for i in range(n):
            a, b = k * n + i, k * n + (i + 1) % n
            faces.append([a, b, b + n, a + n])
    return eow.mesh_object(name, verts, faces, mat)


def prism(name, pts, width, mat, w=0.0, bevel=0.8):
    """Extrude a side-view profile [(f,u)...] to `width`, centred on w."""
    loops = [[P(f, u, w + s * width / 2) for f, u in pts] for s in (-1, 1)]
    return finish(rings(name, loops, mat), bevel)


def octa(name, sections, mat, bevel=0.5):
    """Chamfered octagonal loft along f. sections: (f, half_w, u0, u1, chamfer)."""
    loops = []
    for f, hw, u0, u1, c in sections:
        pts = [(hw - c, u1), (hw, u1 - c), (hw, u0 + c), (hw - c, u0),
               (-hw + c, u0), (-hw, u0 + c), (-hw, u1 - c), (-hw + c, u1)]
        loops.append([P(f, u, x) for x, u in pts])
    return finish(rings(name, loops, mat), bevel)


def cyl(name, f0, f1, r, mat, u=27.0, w=0.0, seg=36, bevel=0.5, r1=None):
    loops = [[P(f, u + rr * math.sin(2 * math.pi * i / seg), w + rr * math.cos(2 * math.pi * i / seg))
              for i in range(seg)] for f, rr in ((f0, r), (f1, r if r1 is None else r1))]
    return finish(rings(name, loops, mat), bevel)


def pin(name, f, u, r, w0, w1, mat, seg=20, bevel=0.4):
    """Cylinder whose axis runs across the gun (screws, pins)."""
    loops = [[P(f + r * math.cos(2 * math.pi * i / seg), u + r * math.sin(2 * math.pi * i / seg), w)
              for i in range(seg)] for w in (w0, w1)]
    return finish(rings(name, loops, mat), bevel)


def cut(ob, cutters, mat=None):
    for c in cutters:
        m = ob.modifiers.new("cut", "BOOLEAN")
        m.object = c
        m.operation = "DIFFERENCE"
        m.solver = "EXACT"
        if mat:
            m.material_mode = "TRANSFER"
        eow.apply_modifiers(ob)
        bpy.data.objects.remove(c)
    for p in ob.data.polygons:
        p.use_smooth = True
    ob.data.set_sharp_from_angle(angle=math.radians(32))
    return ob


def box(name, f0, f1, u0, u1, w0, w1, mat, bevel=0.0, skew=0.0):
    pts = [(f0, u0), (f1, u0), (f1 + skew, u1), (f0 + skew, u1)]
    loops = [[P(f, u, w) for f, u in pts] for w in (w0, w1)]
    return finish(rings(name, loops, mat), bevel)


def screw(parts, name, f, u, side, face, r=3.0):
    """Socket-head screw standing `face` mm from the centreline on side (+1 right, -1 left)."""
    head = pin(name, f, u, r, side * (face - 1.0), side * (face + 1.1), steel)
    hexa = pin(name + "_hex", f, u, r * 0.5, side * (face + 0.2), side * (face + 2.0), black, seg=6, bevel=0)
    cut(head, [hexa])
    parts.append(head)
    parts.append(pin(name + "_floor", f, u, r * 0.52, side * (face - 0.2), side * (face + 0.3), black, seg=6, bevel=0))


body, slide, mag, trig, ham, barrel = [], [], [], [], [], []
slide_marks, body_marks = [], []     # crisp untextured stamps, kept out of the bake

# ---- slide: short heavy breech block, the only large reciprocating mass
s = octa("slide", [(-101, 13.0, 16, 43, 4), (-96, 15.5, 13, 46, 6), (-2, 15.5, 13, 46, 6), (5, 14.0, 14.5, 44.5, 6)], gunmetal, 0.7)
cuts = [box(f"serr{k}{sd}", -90 + k * 7.6, -87 + k * 7.6, 8, 52, sd * 14.4, sd * 20, gunmetal, skew=7)
        for k in range(4) for sd in (-1, 1)]
cuts.append(box("port", -40, -7, 29, 60, 4, 30, black))
cuts.append(box("flat_l", -52, 0, 21, 36, -40, -14.6, gunmetal))
cuts.append(box("topgroove", -70, -44, 44.6, 60, -3, 3, gunmetal))
cut(s, cuts)
slide.append(s)
slide.append(cyl("chamber_hood", -41, -6, 9.6, steel, u=30))
slide.append(box("extractor", -52, -38, 31, 34.5, 14.6, 16.6, steel, 0.4))
# rear sight: two protective ears on a dovetail base
slide.append(prism("rs_base", [(-95, 45), (-76, 45), (-79, 48.5), (-93, 48.5)], 22, graphite))
for sd in (-1, 1):
    slide.append(prism(f"rs_ear{sd}", [(-93, 48), (-82, 48), (-86, 55), (-93, 55)], 5.5, graphite, w=sd * 6.5, bevel=0.6))
# ---- Walsen Arms stamps: geometry from tools/brand/walsen.py
def enamel(name, hexcol, rough, metal):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = srgb(hexcol)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m


ink = enamel("M_Huerfano45_StampInk", "0d0a07", 0.6, 0.0)
paint_fill = enamel("M_Huerfano45_StampFill", "b9b3a4", 0.5, 0.3)


def flat_poly(name, pts, side, face, mat, depth=0.35):
    """Polygon [(f,u)] standing `depth` mm proud of the plane w = side*face."""
    loops = [[P(f, u, side * (face + d)) for f, u in pts] for d in (-0.25, depth)]
    ob = rings(name, loops, mat)
    bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(ob.data); bm.free()
    return ob


def stamp_mark(parts, name, f, u, r, side, face, mat=None):
    mat = mat or ink
    # side = -1 is the gun's left: there, "reading right" runs toward the rear (-f)
    for i, poly in enumerate(walsen.mark_polygons()):
        parts.append(flat_poly(f"{name}{i}", [(f + side * x * r, u + y * r) for x, y in poly], side, face, mat))


def stamp_text(parts, name, text, f, u, cap, side, face, mat=None, max_w=None, weight=0.17):
    """(f,u) is the baseline start as read by the viewer."""
    mat = mat or ink
    lines, w = walsen.text_lines(text)
    k = cap / 6
    kx = min(k, max_w / w) if max_w else k
    lines = [[(x * kx / k, y) for x, y in l] for l in lines]
    for i, q in enumerate(walsen.stroke_quads(lines, 6 * weight)):
        parts.append(flat_poly(f"{name}{i}", [(f + side * x * k, u + y * k) for x, y in q], side, face, mat))


slide.append(box("plate", -54, -3, 22.2, 35.2, -15.4, -14.2, brass, 0.35))
stamp_mark(slide_marks, "plate_mark", -10.0, 28.7, 4.9, -1, 15.4)
stamp_text(slide_marks, "plate_model", "HUERFANO .45", -17.0, 28.6, 4.4, -1, 15.4, max_w=34)
stamp_text(slide_marks, "plate_maker", "WALSEN ARMS CO.", -17.0, 23.9, 2.5, -1, 15.4, max_w=34, weight=0.15)
stamp_text(body_marks, "serial", "H45-0042", -47, -6.4, 3.8, -1, 12.6, mat=paint_fill, max_w=28, weight=0.15)
stamp_text(slide_marks, "cal", "CAL .45 AUTO", -66, 16.8, 3.2, 1, 15.5, mat=paint_fill, max_w=34, weight=0.14)

# ---- fixed front: locking collar, rotating barrel, vented shroud, recoil tube
body.append(cyl("lock_collar", 5.6, 19, 14.2, graphite, bevel=1.2))
for k in range(18):
    a = 2 * math.pi * k / 18
    body.append(cyl(f"knurl{k}", 8, 16.5, 1.25, gunmetal, u=27 + 14.1 * math.sin(a), w=14.1 * math.cos(a), seg=8, bevel=0.3))
br = cyl("barrel", 5, 134, 8.2, steel)
cut(br, [cyl("borecut", 90, 150, 5.73, black, bevel=0)])
barrel.append(br)
barrel.append(cyl("bore_floor", 89, 90.4, 5.9, black, bevel=0))
for k in range(7):   # cut thread behind the shroud
    barrel.append(cyl(f"thread{k}", 31.4 + k * 0.65, 31.75 + k * 0.65, 8.7, steel, bevel=0.1))
for f in (24, 29):
    barrel.append(cyl(f"barrel_band{f}", f, f + 2.4, 9.3, steel))

sh = octa("shroud", [(36, 12.5, 14.5, 39.5, 6.5), (42, 15, 12, 42, 7), (116, 15, 12, 42, 7), (121, 14, 13, 41, 7)], gunmetal, 0.6)
cuts = [cyl("shroud_bore", 20, 140, 11.2, black, bevel=0)]
for k in range(5):   # side vents, raked
    f = 51 + k * 12.5
    cuts.append(box(f"vent{k}", f, f + 6.5, 21.5, 33, -25, 25, gunmetal, 1.4, skew=5))
for k in range(4):   # upper chamfer drillings
    for sd in (-1, 1):
        c = cyl(f"drill{k}{sd}", 0, 1, 2.3, black, seg=16, bevel=0)
        a, b = P(58 + k * 13, 27, 0), P(58 + k * 13, 49, sd * 22)
        d = b - a
        r = 0.0023
        x = d.orthogonal().normalized()
        y = d.normalized().cross(x)
        loops = [[p + (x * math.cos(2 * math.pi * i / 16) + y * math.sin(2 * math.pi * i / 16)) * r for i in range(16)] for p in (a, b)]
        bpy.data.objects.remove(c)
        cuts.append(rings(f"drill{k}{sd}", loops, black))
cut(sh, cuts)
body.append(sh)
# top rib on standoffs
rib = prism("rib", [(38, 44.2), (119, 44.2), (116, 47.6), (42, 47.6)], 8, graphite, bevel=0.5)
body.append(rib)
for f in (42, 61, 80, 99, 114):
    body.append(box(f"standoff{f}", f, f + 4, 41, 44.6, -3, 3, graphite, 0.3))
# muzzle crown + front sight
mz = cyl("muzzle_cap", 119, 133, 14.6, graphite, bevel=1.4)
cut(mz, [cyl("mz_bore", 100, 160, 9.3, black, bevel=0)] +
    [box(f"mz_notch{i}", 126.5, 129.5, u0, u1, -30, 30, graphite) for i, (u0, u1) in enumerate(((35, 39), (15, 19)))])
body.append(mz)
crown = cyl("crown", 130.5, 136, 10.4, brass, bevel=0.8)
cut(crown, [cyl("crown_bore", 100, 160, 8.4, black, bevel=0)])
body.append(crown)
body.append(prism("fs_ramp", [(118, 40.5), (132, 40.5), (129.5, 49), (127, 54), (123.5, 54)], 4.2, graphite, bevel=0.5))
body.append(cyl("fs_bead", 122.6, 126, 1.25, brass, u=53.6, seg=12, bevel=0.3))
# recoil-spring tube (reads like a pneumatic reservoir)
body.append(cyl("tube", 14, 107, 8.6, gunmetal, u=0.5))
body.append(cyl("tube_cap", 107, 118, 9.8, steel, u=0.5, bevel=1.4))
for k in range(16):
    a = 2 * math.pi * k / 16
    body.append(cyl(f"capk{k}", 109.5, 115.5, 0.95, steel, u=0.5 + 9.7 * math.sin(a), w=9.7 * math.cos(a), seg=8, bevel=0.2))
body.append(cyl("tube_plug", 117.5, 120, 4.2, brass, u=0.5, seg=6, bevel=0.5))
for f in (62, 96):   # clamp straps tying tube to shroud
    body.append(octa(f"clamp{f}", [(f, 11.4, -10.2, 14, 6), (f + 8, 11.4, -10.2, 14, 6)], graphite, 0.8))
    for sd in (-1, 1):
        screw(body, f"clampscrew{f}{sd}", f + 4, 8.5, sd, 11.2, 2.6)

# ---- frame / lower receiver
frame = prism("frame", [(-99, 13.5), (44, 13.5), (50, 9), (50, -3), (43, -8), (-46, -8), (-56, -13),
                        (-92, -13), (-101, -2), (-110, 7), (-108, 10.5), (-100, 10)], 25, graphite, bevel=1.5)
cut(frame, [box("frame_relief_l", -20, 36, -3, 7, -30, -11.6, graphite), box("frame_relief_r", -20, 36, -3, 7, 11.6, 30, graphite),
            cyl("tube_seat", 12, 90, 9.2, black, u=0.5, bevel=0)])
body.append(frame)
# exposed trigger bar and its pivot screws (left), takedown lever (left), safety (both)
body.append(prism("trigbar", [(-58, -1), (-24, -1), (-18, 3.5), (8, 3.5), (8, 6), (-19, 6), (-25, 1.8), (-58, 1.8)], 1.8, steel, w=-12.4, bevel=0.3))
for i, (f, u) in enumerate(((-56, 0.4), (6, 4.7))):
    screw(body, f"barscrew{i}", f, u, -1, 13.0, 2.4)
for i, (f, u) in enumerate(((30, 2), (-12, -3.5))):
    screw(body, f"rscrew{i}", f, u, 1, 11.7 if i == 0 else 12.4, 2.8)
body.append(prism("takedown", [(14, 8), (31, 9), (31, 12), (14, 12.5)], 2.4, oxide, w=-13.2, bevel=0.6))
body.append(pin("takedown_hub", 16, 10, 3.4, -11, -15, steel))
for sd in (-1, 1):
    body.append(pin(f"safety_hub{sd}", -72, 5, 4.2, sd * 12, sd * 14.6, gunmetal))
    body.append(prism(f"safety{sd}", [(-72, 2.4), (-57, 4.4), (-57, 8.2), (-72, 8.6)], 2.6, oxide, w=sd * 14.6, bevel=0.8))
# trigger guard: forward-raked loop with rounded corners
guard = prism("guard", [(-48, -6), (20, -6), (23.5, -11), (21.5, -20), (18, -31), (14, -36.5), (8, -38.5), (-34, -38.5),
                        (-41, -36), (-47, -31), (-51, -20), (-52, -10)], 10, graphite, bevel=2.2)
cut(guard, [prism("guard_void", [(-46, -5), (16.5, -5), (15, -18), (12, -29), (8, -33), (3, -34), (-33, -34), (-40, -31), (-44, -24),
                                 (-47, -12)], 30, graphite, bevel=2.0)])
body.append(guard)

# ---- grip: one continuous lofted form (palm swell, beavertail, finger relief), walnut scales, diamond checkering
def interp(u, table):
    if u >= table[0][0]:
        return table[0][1]
    for (u0, a), (u1, b) in zip(table, table[1:]):
        if u >= u1:
            t = (u0 - u) / (u0 - u1)
            return a + (b - a) * t
    return table[-1][1]


FRONT = [(-6, -46), (-14, -52), (-22, -55.5), (-30, -56), (-40, -59.5), (-52, -64.5), (-64, -67.5), (-75, -72), (-88, -75.5),
         (-101, -80.5), (-108, -84)]
BACK = [(-4, -106), (-10, -108.5), (-16, -103), (-24, -103), (-34, -106), (-45, -110.5), (-60, -116), (-78, -120.5),
        (-92, -125), (-103, -129.5), (-108, -128)]
HALF = [(-4, 10.5), (-16, 11.6), (-34, 13.6), (-55, 15.2), (-75, 14.4), (-92, 13.4), (-108, 14.0)]


def surf(u, th, off=0.0):
    """Point on the grip surface. th = 0 front strap, pi/2 gun's right, pi back strap."""
    front, back, hw = interp(u, FRONT), interp(u, BACK), interp(u, HALF)
    mid, half = (front + back) / 2, (front - back) / 2
    c, sn = math.cos(th), math.sin(th)
    f = math.copysign(abs(c) ** (2 / 2.8), c) * (half + off)
    w = math.copysign(abs(sn) ** (2 / 2.4), sn) * (hw + off)
    return mid + f, u, w


levels = [-4 - i * 104 / 40 for i in range(41)]
grip = rings("grip_core", [[P(*surf(u, 2 * math.pi * i / 48)) for i in range(48)] for u in levels], graphite)
finish(grip, 1.2)
cut(grip, [prism("magwell", [(-61, -14), (-90, -14), (-116, -115), (-88, -115)], 17.4, black, bevel=0)])
body.append(grip)


def scale_patch(name, th0, th1, u0, u1, nu, nt, height, mat):
    """Closed curved slab following the grip; `height(a,b,u,f)` is the outer offset in mm."""
    grid_o, grid_i = [], []
    for j in range(nu + 1):
        a = j / nu
        ro, ri = [], []
        for i in range(nt + 1):
            b = i / nt
            # outline narrows toward top and bottom so the scale reads as inlet, not glued on
            pinch = 1 - 0.16 * (abs(a - 0.5) * 2) ** 6
            th = (th0 + th1) / 2 + (b - 0.5) * (th1 - th0) * pinch
            u = u0 + (u1 - u0) * a
            h = height(a, b, u, surf(u, th)[0])
            ro.append(P(*surf(u, th, h)))
            ri.append(P(*surf(u, th, -0.6)))
        grid_o.append(ro)
        grid_i.append(ri)
    verts = [v for row in grid_o for v in row] + [v for row in grid_i for v in row]
    n, base = nt + 1, (nu + 1) * (nt + 1)
    faces = []
    for j in range(nu):
        for i in range(nt):
            q = [j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i]
            faces.append(q)
    edge = [i for i in range(n)] + [j * n + nt for j in range(1, nu + 1)] + [nu * n + i for i in range(nt - 1, -1, -1)] \
        + [j * n for j in range(nu - 1, 0, -1)]
    for k in range(len(edge)):
        a_, b_ = edge[k], edge[(k + 1) % len(edge)]
        faces.append([b_, a_, a_ + base, b_ + base])
    ob = eow.mesh_object(name, verts, faces, mat)
    bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(ob.data); bm.free()
    for p in ob.data.polygons:
        p.use_smooth = True
    ob.data.set_sharp_from_angle(angle=math.radians(38))
    return ob


def checkering(a, b, u, f):
    edge = min(a, 1 - a) * 90, min(b, 1 - b) * 30
    base = 0.4 + 1.2 * min(1.0, min(edge) / 2.2)                 # rounded border
    if 0.30 < a < 0.93 and 0.14 < b < 0.86 and abs(a - 0.36) > 0.0:
        tri = lambda x: abs((x % 1.0) - 0.5) * 2
        base += 0.75 * min(tri((u + 0.62 * f) / 4.6), tri((u - 0.62 * f) / 4.6)) - 0.2
    return base


def backstrap_ridges(a, b, u, f):
    return 0.5 + 0.55 * min(1.0, min(a, 1 - a) * 14) + 0.45 * max(0.0, math.sin(u * 2 * math.pi / 3.6)) - 0.2 * (min(b, 1 - b) < 0.08)


rad = math.radians
body.append(scale_patch("backstrap", rad(152), rad(208), -32, -103, 90, 8, backstrap_ridges, polymer))
body.append(scale_patch("frontstrap", rad(-24), rad(24), -44, -100, 72, 8, backstrap_ridges, graphite))
for sd in (-1, 1):
    centre = rad(90) * sd
    body.append(scale_patch(f"panel{sd}", centre - rad(54), centre + rad(54), -14, -101, 96, 30, checkering, walnut))

# medallions: Walsen mark on the left; the owner's mine tally (117) let into the right
def face_at(f, u):
    best = min((surf(u, math.pi / 2 - t / 60) for t in range(-70, 71)), key=lambda q: abs(q[0] - f))
    return best[2]


w_med = face_at(-86, -30) + 1.5
for sd in (-1, 1):
    body.append(pin(f"medallion{sd}", -86, -30, 6.6, sd * (w_med - 2.0), sd * (w_med + 0.6), brass, seg=28, bevel=0.5))
    screw(body, f"gripscrew_b{sd}", -103, -93, sd, face_at(-103, -93) + 1.1, 3.2)
stamp_mark(body_marks, "med_mark", -86, -30, 5.2, -1, w_med + 0.6)
stamp_text(body_marks, "med_tally", "117", -89.9, -32.4, 4.6, 1, w_med + 0.6, max_w=8, weight=0.15)
body.append(pin("lanyard_boss", -125, -109, 4.0, -5, 5, steel))

# ---- magazine (separate node; 7 rounds)
mag.append(prism("mag_body", [(-64, -16), (-89, -16), (-114, -104), (-89, -104)], 15.5, steel, bevel=1.2))
mag.append(prism("mag_base", [(-83.5, -108.2), (-128, -108.2), (-131, -117), (-126, -119), (-86, -119), (-81, -113)], 27, polymer, bevel=1.8))
mag.append(prism("mag_floor", [(-92, -118.6), (-122, -118.6), (-121, -121), (-93, -121)], 18, oxide, bevel=0.6))

# ---- trigger + hammer (separate nodes)
trig.append(prism("trigger", [(-33, -5), (-24, -5), (-26, -13), (-25, -21), (-20, -28), (-23.5, -30), (-30, -24), (-33.5, -15)], 6.5, steel, bevel=1.0))
h = prism("hammer", [(-101, 17), (-99, 27), (-103, 35), (-112, 40), (-118, 37), (-118, 30), (-111, 25), (-108, 16)], 7, gunmetal, bevel=1.0)
cut(h, [pin("ham_hole", -110.5, 32.5, 3.6, -10, 10, black)])
ham.append(h)
ham.append(pin("ham_pin", -104, 16, 3.2, -13.2, 13.2, steel))

# ------------------------------------------------------------ assemble, UV, bake
root = eow.empty("Huerfano45", size=0.05)
groups = {"body": body, "slide": slide, "barrel": barrel, "magazine": mag, "trigger": trig, "hammer": ham}
pivots = {"body": (0, 0), "slide": (-48, 27), "barrel": (5, 27), "magazine": (-90, -60), "trigger": (-29, -5), "hammer": (-104, 16)}
obs = {k: eow.join(v, k) for k, v in groups.items()}
for o in obs.values():
    eow.select_only([o])
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    tm = o.modifiers.new("tri", "TRIANGULATE")
    tm.keep_custom_normals = True
    eow.apply_modifiers(o)
eow.unwrap(list(obs.values()), margin=0.0025)
eow.bake(list(obs.values()), "Huerfano45", 2048, os.path.join(ASSET, "textures"), "M_Huerfano45")

for k, marks in (("slide", slide_marks), ("body", body_marks)):
    m_ob = eow.join(marks, f"marks_{k}")
    eow.select_only([m_ob])
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    tm = m_ob.modifiers.new("tri", "TRIANGULATE")
    eow.apply_modifiers(m_ob)
    bm = bmesh.new(); bm.from_mesh(m_ob.data); uv = bm.loops.layers.uv.new("UVMap"); bm.to_mesh(m_ob.data); bm.free()
    obs[f"marks_{k}"] = m_ob
    pivots[f"marks_{k}"] = pivots[k]
for k, o in obs.items():
    bpy.context.scene.cursor.location = P(*pivots[k])
    eow.select_only([o])
    bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
    o.parent = root
    o.matrix_parent_inverse.identity()
    o.name = k


def socket(name, f, u, w=0.0, parent=root):
    bpy.context.view_layer.update()
    e = eow.empty(name, parent=parent)
    e.matrix_parent_inverse = parent.matrix_world.inverted()
    e.location = P(f, u, w)
    return e


socket("socket_muzzle", 136, 27)
socket("socket_eject", -23, 40, 17)
socket("socket_grip_r", -88, -45)
socket("socket_grip_l", -70, -55, -14)
socket("socket_magwell", -101, -110)
socket("socket_sight_rear", -90, 53.8)
socket("socket_sight_front", 124, 53.8)
socket("socket_trigger", -29, -18)
socket("socket_slide_grab_l", -84, 30, -15.5, parent=obs["slide"])
socket("socket_slide_grab_r", -84, 30, 15.5, parent=obs["slide"])
socket("socket_mag_grab", -106, -121, parent=obs["magazine"])

eow.export_glb(os.path.join(ASSET, "huerfano45.glb"))
eow.save_blend(os.path.join(ASSET, "huerfano45.blend"))

for k in ("slide", "body"):   # stamps ride with their part
    child, par = obs[f"marks_{k}"], obs[k]
    bpy.context.view_layer.update()
    child.parent = par
    child.matrix_parent_inverse.identity()
    child.location = (0, 0, 0)
st = eow.stats(list(obs.values()))
dims = [o.matrix_world @ Vector(c) for o in obs.values() for c in o.bound_box]
st["dimensions_m"] = {a: round(max(v[i] for v in dims) - min(v[i] for v in dims), 4) for i, a in enumerate(("width", "length", "height"))}
eow.write_json(os.path.join(ASSET, "huerfano45.stats.json"), st)
print("STATS", st)

if os.environ.get("EOW_NORENDER") != "1":
    center = (0, -0.049, -0.028)
    cam = eow.studio(0.16, center)
    out = os.path.join(ASSET, "previews")
    wanted = os.environ.get("EOW_VIEWS")
    views = {
        "hero": dict(direction=(1.0, -0.75, 0.38), dist=0.78, lens=90),
        "left": dict(direction=(1, 0, 0), dist=1.0, ortho=0.30),
        "right": dict(direction=(-1, 0, 0), dist=1.0, ortho=0.30),
        "rear34": dict(direction=(0.8, 1.0, 0.45), dist=1.1, lens=85),
        "muzzle": dict(direction=(0.45, -1.0, 0.18), dist=0.70, lens=85),
        "top": dict(direction=(0.001, 0.0, 1), dist=1.0, ortho=0.30),
    }
    for name, v in views.items():
        if not wanted or name in wanted.split(","):
            eow.shot(cam, os.path.join(out, "blender_" + name + ".png"), center=center, **v)
