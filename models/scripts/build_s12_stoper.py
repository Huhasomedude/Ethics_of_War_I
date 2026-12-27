"""Walsen Arms Co. S12 Stoper, P2. Fictional, non-functional game prop.

Rebuilds everything (blend, GLB, textures, Blender previews, silhouettes) from this file + walsen.py.
Design space: f = forward, u = up, s = the weapon's left. Blender = (s, -f, u). Babylon = (-s, u, f).
Origin = primary-hand grip anchor. S12_QUICK=1 for a fast low-resolution build.
"""
import json
import math
import os
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import walsen  # noqa: E402

QUICK = os.environ.get("S12_QUICK") == "1"
TEX = int(os.environ.get("EOW_TEX", 512 if QUICK else 1024))
for d in ("textures", "previews"):
    os.makedirs(os.path.join(ROOT, d), exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 30

PALETTE = {  # sRGB base, roughness, metallic
    "gunmetal": ("55575A", 0.42, 0.90),
    "steel": ("8F8C86", 0.34, 0.95),
    "graphite": ("363836", 0.62, 0.55),
    "walnut": ("4C2814", 0.46, 0.0),
    "brass": ("A8834A", 0.36, 0.92),
    "oxide": ("9A451F", 0.55, 0.15),
    "hull": ("7E3A20", 0.50, 0.0),
    "rubber": ("23211F", 0.85, 0.0),
    "ink": ("17130C", 0.70, 0.1),
}
MATS = {k: bpy.data.materials.new("M_S12_" + k.capitalize()) for k in PALETTE}


def P(f, u, s=0.0):
    return Vector((s, -f, u))


def link(ob, parent=None):
    scene.collection.objects.link(ob)
    if parent:
        bpy.context.view_layer.update()
        ob.parent = parent
        ob.matrix_parent_inverse = Matrix()
        ob.location = ob.location - parent.matrix_world.translation
    return ob


def empty(name, pos, parent=None):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.02
    e.location = pos
    link(e, parent)
    bpy.context.view_layer.update()
    return e


PARTS = {}   # name -> list of (bmesh, material key, bevel width, wood axis or None)


def add(part, bm, mat, bevel=0.0, grain=None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    PARTS.setdefault(part, []).append((bm, mat, bevel, grain))
    return bm


def prism(part, pts, s0, s1, mat, bevel=0.0012, grain=None):
    """Side profile [(f,u)] extruded across the width s0..s1."""
    bm = bmesh.new()
    a = [bm.verts.new(P(f, u, s0)) for f, u in pts]
    b = [bm.verts.new(P(f, u, s1)) for f, u in pts]
    n = len(pts)
    bm.faces.new(a)
    bm.faces.new(b[::-1])
    for i in range(n):
        bm.faces.new((a[i], b[i], b[(i + 1) % n], a[(i + 1) % n]))
    return add(part, bm, mat, bevel, grain)


def loft(part, rings, mat, bevel=0.0, grain=None, cap=True):
    bm = bmesh.new()
    vr = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(vr[0])
    for a, b in zip(vr, vr[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    if cap:
        bm.faces.new(vr[0][::-1])
        bm.faces.new(vr[-1])
    return add(part, bm, mat, bevel, grain)


def frame(d):
    d = d.normalized()
    ref = Vector((1, 0, 0)) if abs(d.x) < 0.9 else Vector((0, 0, 1))
    a = d.cross(ref).normalized()
    return a, d.cross(a).normalized()


def circle(c, d, r, n, phase=0.0):
    a, b = frame(d)
    return [c + (a * math.cos(phase + 2 * math.pi * i / n) + b * math.sin(phase + 2 * math.pi * i / n)) * r for i in range(n)]


def cyl(part, p0, p1, r, mat, n=24, bevel=0.0008, r1=None, phase=0.0):
    d = p1 - p0
    return loft(part, [circle(p0, d, r, n, phase), circle(p1, d, r if r1 is None else r1, n, phase)], mat, bevel)


def tube(part, path, r, mat, n=8):
    """Sweep a circle along a polyline (rods, guard loop, springs)."""
    rings, prev = [], None
    for i, p in enumerate(path):
        d = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        if prev is None:
            a, _ = frame(d)
        else:
            a = (prev - d * prev.dot(d)).normalized()
        prev = a
        b = d.cross(a)
        rings.append([p + (a * math.cos(2 * math.pi * k / n) + b * math.sin(2 * math.pi * k / n)) * r for k in range(n)])
    return loft(part, rings, mat)


def spring(part, f0, f1, u, s, radius, wire, turns, mat="steel"):
    steps = int(turns * 14)
    pts = [P(f0 + (f1 - f0) * i / steps, u + radius * math.sin(i / 14 * 2 * math.pi),
             s + radius * math.cos(i / 14 * 2 * math.pi)) for i in range(steps + 1)]
    tube(part, pts, wire, mat, 6)


def se_ring(c, ax, ay, rx, ry, exp, n=40, flat_top=None):
    """Superellipse cross-section in the plane spanned by ax, ay."""
    out = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x = math.copysign(abs(math.cos(t)) ** (2 / exp), math.cos(t)) * rx
        y = math.copysign(abs(math.sin(t)) ** (2 / exp), math.sin(t)) * ry
        if flat_top is not None:
            y = min(y, flat_top)
        out.append(c + ax * x + ay * y)
    return out


LEFT = Vector((1, 0, 0))
FWD = Vector((0, -1, 0))
UP = Vector((0, 0, 1))

# ------------------------------------------------------------------ receiver
prism("receiver", [(-0.048, 0.040), (-0.048, 0.098), (-0.030, 0.114), (0.160, 0.114), (0.200, 0.108),
                   (0.200, 0.014), (0.176, 0.006), (0.082, 0.006), (0.070, 0.028), (-0.026, 0.028)],
      -0.0235, 0.0235, "gunmetal", 0.0028)
prism("receiver", [(-0.020, 0.112), (-0.020, 0.121), (0.150, 0.121), (0.162, 0.112)], -0.0110, 0.0110, "graphite", 0.0012)
prism("receiver", [(0.040, 0.0830), (0.048, 0.1040), (0.150, 0.1040), (0.150, 0.0830)], -0.0245, -0.0225, "ink", 0.0006)   # port
prism("receiver", [(0.046, 0.0860), (0.052, 0.1010), (0.143, 0.1010), (0.143, 0.0860)], -0.0252, -0.0235, "steel", 0.0006)  # bolt face
prism("receiver", [(0.092, 0.001), (0.092, 0.008), (0.170, 0.008), (0.170, 0.001)], -0.0120, 0.0120, "graphite", 0.001)     # gate
for s in (-1, 1):
    prism("receiver", [(-0.030, 0.0305), (-0.030, 0.0455), (0.182, 0.0455), (0.190, 0.0180), (0.176, 0.0100),
                       (0.088, 0.0100), (0.072, 0.0305)], s * 0.0225, s * 0.0252, "graphite", 0.0009)
for f, u in ((-0.018, 0.038), (0.178, 0.028), (0.186, 0.098), (-0.028, 0.094)):
    for s in (-1, 1):
        cyl("receiver", P(f, u, s * 0.022), P(f, u, s * 0.0268), 0.0046, "steel", 16)
        prism("receiver", [(f - 0.0033, u - 0.0006), (f - 0.0033, u + 0.0006), (f + 0.0033, u + 0.0006), (f + 0.0033, u - 0.0006)],
              s * 0.0265, s * 0.0272, "ink", 0)
for s in (-1, 1):
    cyl("receiver", P(0.078, 0.034, s * 0.004), P(0.078, 0.034, s * 0.0280), 0.0052, "oxide", 16)        # safety
# rear sight: two ears and a notch
for s in (-1, 1):
    prism("sight_rear", [(-0.012, 0.119), (-0.008, 0.146), (0.006, 0.146), (0.016, 0.119)], s * 0.0030, s * 0.0095, "graphite", 0.001)
prism("sight_rear", [(-0.014, 0.117), (-0.014, 0.127), (0.020, 0.127), (0.020, 0.117)], -0.011, 0.011, "graphite", 0.001)

# ------------------------------------------------------------------ barrel, shroud, lower tube
BU, TU, BOLT_U, BOLT_S = 0.096, 0.020, 0.058, 0.031
cyl("barrel", P(0.196, BU), P(0.660, BU), 0.0128, "gunmetal", 28)
for f0, f1, r in ((0.196, 0.232, 0.0175), (0.232, 0.244, 0.0150)):
    cyl("barrel", P(f0, BU), P(f1, BU), r, "steel", 28)
cyl("barrel", P(0.652, BU), P(0.668, BU), 0.0165, "steel", 28)
cyl("barrel", P(0.668, BU), P(0.700, BU), 0.0185, "brass", 8, 0.0014, phase=math.pi / 8)
cyl("barrel", P(0.6995, BU), P(0.7008, BU), 0.0102, "ink", 24, 0)


def shroud(f0, f1, r0, r1, slots):
    """Upper half-sleeve with real through-slots."""
    bm = bmesh.new()
    nf, na = slots * 4 + 1, 12
    fs = [f0]
    seg = (f1 - f0 - 0.020) / slots
    for i in range(slots):
        a = f0 + 0.010 + i * seg
        fs += [a + seg * 0.14, a + seg * 0.86]
    fs.append(f1)
    ang = [math.radians(-8 + 196 * i / na) for i in range(na + 1)]
    grid = [[[bm.verts.new(P(f, BU + r * math.sin(a), r * math.cos(a))) for a in ang] for f in fs] for r in (r0, r1)]

    def hole(i, j):
        return 0 <= i < len(fs) - 1 and i % 2 == 1 and i < 2 * slots and j in (1, 2, 5, 6, 9, 10)

    for i in range(len(fs) - 1):
        for j in range(na):
            if hole(i, j):
                continue
            for k in (0, 1):
                bm.faces.new((grid[k][i][j], grid[k][i + 1][j], grid[k][i + 1][j + 1], grid[k][i][j + 1]))
            for di, dj, e in ((-1, 0, ((i, j), (i, j + 1))), (1, 0, ((i + 1, j), (i + 1, j + 1))),
                              (0, -1, ((i, j), (i + 1, j))), (0, 1, ((i, j + 1), (i + 1, j + 1)))):
                ni, nj = i + di, j + dj
                if ni < 0 or ni >= len(fs) - 1 or nj < 0 or nj >= na or hole(ni, nj):
                    (a1, b1), (a2, b2) = e
                    bm.faces.new((grid[0][a1][b1], grid[0][a2][b2], grid[1][a2][b2], grid[1][a1][b1]))
    add("shroud", bm, "graphite", 0.0005)


shroud(0.250, 0.520, 0.0180, 0.0215, 6)
for f in (0.246, 0.524):
    cyl("shroud", P(f - 0.007, BU), P(f + 0.007, BU), 0.0232, "steel", 28)

cyl("tube", P(0.198, TU), P(0.612, TU), 0.0145, "gunmetal", 28)
cyl("tube", P(0.198, TU), P(0.214, TU), 0.0185, "steel", 28)
cyl("tube", P(0.612, TU), P(0.626, TU), 0.0172, "brass", 28)
cyl("tube", P(0.626, TU), P(0.646, TU), 0.0150, "oxide", 10, 0.0012)

# ------------------------------------------------------------------ rear clamp, side bolts, front head, sprung nuts
HEAD = [(0.562, 0.004), (0.598, 0.004), (0.604, 0.022), (0.592, 0.040), (0.592, 0.046), (0.608, 0.049), (0.608, 0.067),
        (0.592, 0.070), (0.592, 0.078), (0.604, 0.092), (0.598, 0.114), (0.580, 0.122), (0.560, 0.114), (0.554, 0.092),
        (0.566, 0.078), (0.566, 0.070), (0.546, 0.067), (0.546, 0.049), (0.566, 0.046), (0.566, 0.040), (0.554, 0.022)]
prism("front_head", HEAD, -0.0225, 0.0225, "gunmetal", 0.0028)
for s in (-1, 1):
    name = "bolt_l" if s > 0 else "bolt_r"
    cyl("front_head", P(0.548, BOLT_U, s * 0.017), P(0.606, BOLT_U, s * 0.017), 0.0086, "gunmetal", 20)
    cyl("front_head", P(0.548, BOLT_U, s * BOLT_S), P(0.606, BOLT_U, s * BOLT_S), 0.0096, "gunmetal", 20)
    prism("front_head", [(0.550, BOLT_U - 0.008), (0.550, BOLT_U + 0.008), (0.604, BOLT_U + 0.008), (0.604, BOLT_U - 0.008)],
          s * 0.018, s * 0.031, "gunmetal", 0.001)
    prism("receiver", [(0.178, BOLT_U - 0.013), (0.178, BOLT_U + 0.013), (0.212, BOLT_U + 0.010), (0.212, BOLT_U - 0.010)],
          s * 0.020, s * 0.039, "steel", 0.0018)
    cyl(name, P(-0.040, BOLT_U, s * BOLT_S), P(0.668, BOLT_U, s * BOLT_S), 0.0063, "steel", 16)
    for g0 in (-0.022, 0.088, 0.168):     # guides that tie the bolt to the receiver
        prism("receiver", [(g0, BOLT_U - 0.0105), (g0, BOLT_U + 0.0095), (g0 + 0.014, BOLT_U + 0.0095), (g0 + 0.014, BOLT_U - 0.0105)],
              s * 0.0225, s * 0.0345, "gunmetal", 0.0022)
    spring(name, 0.6085, 0.6330, BOLT_U, s * BOLT_S, 0.0090, 0.0019, 4.5)
    cyl(name, P(0.633, BOLT_U, s * BOLT_S), P(0.637, BOLT_U, s * BOLT_S), 0.0122, "brass", 20)
    cyl(name, P(0.637, BOLT_U, s * BOLT_S), P(0.652, BOLT_U, s * BOLT_S), 0.0115, "steel", 6, 0.0012)
    cyl(name, P(-0.052, BOLT_U, s * BOLT_S), P(-0.038, BOLT_U, s * BOLT_S), 0.0108, "steel", 6, 0.0012)
prism("sight_front", [(0.566, 0.118), (0.574, 0.132), (0.588, 0.132), (0.596, 0.118)], -0.0065, 0.0065, "graphite", 0.001)
prism("sight_front", [(0.576, 0.130), (0.580, 0.1445), (0.586, 0.1445), (0.588, 0.130)], -0.0022, 0.0022, "brass", 0.0006)
prism("front_head", [(0.566, 0.006), (0.572, -0.014), (0.590, -0.014), (0.596, 0.006)], -0.004, 0.004, "steel", 0.001)  # sling lug

# ------------------------------------------------------------------ pump (moving)
PUMP_F0, PUMP_F1, TRAVEL = 0.306, 0.462, 0.085
rings = []
for i in range(33):
    t = i / 32
    f = PUMP_F0 + (PUMP_F1 - PUMP_F0) * t
    swell = 1.0 + 0.08 * math.sin(math.pi * t)
    lip = 0.0050 * (math.exp(-((t - 0.02) / 0.06) ** 2) + math.exp(-((t - 0.98) / 0.06) ** 2))
    groove = 0.0020 * max(0.0, math.sin((t - 0.30) / 0.40 * 3 * math.pi)) ** 2 if 0.30 < t < 0.70 else 0.0
    ry = 0.0232 * swell + lip - groove
    rings.append(se_ring(P(f, TU - 0.004), LEFT, UP, 0.0238 * swell + lip * 0.6, ry, 2.7, 40, 0.0245))
loft("pump", rings, "walnut", 0.0, grain=(0.0, -1.0, 0.0))
for f in (PUMP_F0 - 0.004, PUMP_F1 + 0.004):
    loft("pump", [se_ring(P(f + d, TU - 0.004), LEFT, UP, 0.0262, 0.0265, 2.7, 40, 0.0250) for d in (-0.005, 0.005)], "steel", 0.0008)
for s in (-1, 1):
    prism("pump", [(0.196, TU - 0.002), (0.196, TU + 0.006), (0.302, TU + 0.006), (0.302, TU - 0.002)],
          s * 0.0165, s * 0.0200, "steel", 0.0008)
prism("pump", [(0.440, -0.006), (0.446, -0.022), (0.462, -0.024), (0.468, -0.006)], -0.006, 0.006, "oxide", 0.0018)   # hand stop

# ------------------------------------------------------------------ trigger group
guard = [(0.082, 0.008), (0.080, -0.010), (0.072, -0.021), (0.056, -0.026), (0.036, -0.026), (0.020, -0.022), (0.012, -0.014)]
tube("trigger_guard", [P(f, u) for f, u in guard], 0.0034, "gunmetal", 10)
prism("trigger", [(0.043, 0.032), (0.053, 0.032), (0.049, 0.008), (0.050, -0.004), (0.056, -0.014), (0.048, -0.014),
                  (0.040, -0.002), (0.040, 0.012)], -0.0033, 0.0033, "steel", 0.0012)

# ------------------------------------------------------------------ walnut grip: lofted along a curved spine
# (u, f-centre, half depth, half width)
GRIP = [(0.046, 0.013, 0.0270, 0.0150), (0.034, 0.010, 0.0255, 0.0160), (0.022, 0.004, 0.0208, 0.0150),
        (0.010, 0.000, 0.0200, 0.0156), (-0.004, -0.004, 0.0214, 0.0170), (-0.018, -0.009, 0.0218, 0.0178),
        (-0.032, -0.014, 0.0212, 0.0174), (-0.046, -0.020, 0.0206, 0.0164), (-0.060, -0.027, 0.0214, 0.0162),
        (-0.072, -0.033, 0.0236, 0.0170), (-0.078, -0.036, 0.0240, 0.0170)]


def catmull(rows, sub):
    out = []
    for i in range(len(rows) - 1):
        p = [np.array(rows[max(0, min(len(rows) - 1, i + k))]) for k in (-1, 0, 1, 2)]
        for j in range(sub):
            t = j / sub
            out.append(0.5 * (2 * p[1] + (p[2] - p[0]) * t + (2 * p[0] - 5 * p[1] + 4 * p[2] - p[3]) * t * t
                              + (3 * p[1] - p[0] - 3 * p[2] + p[3]) * t ** 3))
    return out + [np.array(rows[-1])]


spine = catmull(GRIP, 4)
rings = []
for i, (u, f, depth, width) in enumerate(spine):
    u2, f2 = spine[min(i + 1, len(spine) - 1)][:2]
    u1, f1 = spine[max(i - 1, 0)][:2]
    down = (P(f2, u2) - P(f1, u1)).normalized()
    fore = LEFT.cross(down).normalized()
    if fore.dot(FWD) < 0:
        fore = -fore
    ring = []
    for k in range(48):
        t = 2 * math.pi * k / 48
        c, s_ = math.cos(t), math.sin(t)
        x = math.copysign(abs(s_) ** 0.82, s_) * width
        y = math.copysign(abs(c) ** 0.90, c) * depth
        if c < 0:
            y *= 1.0 + 0.10 * math.exp(-((u + 0.018) / 0.024) ** 2)     # palm swell on the backstrap
        ring.append(P(f, u) + LEFT * x + fore * y)
    rings.append(ring)
loft("grip", rings, "walnut", 0.0, grain=(0.0, 0.45, -0.89))
cap_u, cap_f = GRIP[-1][0], GRIP[-1][1]
d = (P(GRIP[-1][1], GRIP[-1][0]) - P(GRIP[-2][1], GRIP[-2][0])).normalized()
fore = LEFT.cross(d).normalized()
fore = fore if fore.dot(FWD) > 0 else -fore
loft("grip", [se_ring(P(cap_f, cap_u) + d * k, LEFT, fore, 0.0180, 0.0252, 2.6, 40) for k in (-0.001, 0.008)], "brass", 0.0012)
cyl("grip", P(-0.010, -0.012, -0.015), P(-0.010, -0.012, -0.0192), 0.0085, "brass", 24)   # owner's tally disc
# steel tang that visibly joins walnut to receiver
prism("grip", [(-0.026, 0.042), (-0.020, 0.028), (0.040, 0.028), (0.040, 0.046)], -0.0172, 0.0172, "steel", 0.0022)

# ------------------------------------------------------------------ feed-leg stock: open, two members
cyl("stock", P(-0.044, 0.078), P(-0.070, 0.078), 0.0215, "gunmetal", 28, 0.0016)
cyl("stock", P(-0.070, 0.078), P(-0.086, 0.078), 0.0190, "oxide", 16, 0.0014)
cyl("stock", P(-0.086, 0.078), P(-0.244, 0.078), 0.0125, "gunmetal", 24)
cyl("stock", P(-0.244, 0.078), P(-0.256, 0.078), 0.0165, "brass", 24)
cyl("stock", P(-0.256, 0.078), P(-0.304, 0.078), 0.0075, "steel", 18)
spring("stock", -0.2565, -0.3000, 0.078, 0.0, 0.0125, 0.0022, 5)
tube("stock", [P(-0.036, 0.046), P(-0.056, 0.043), P(-0.088, 0.029), P(-0.270, -0.022), P(-0.306, -0.024)], 0.0072, "gunmetal", 14)
tube("stock", [P(-0.236, 0.075), P(-0.224, -0.008)], 0.0050, "steel", 12)
prism("stock", [(-0.302, -0.042), (-0.320, -0.040), (-0.318, 0.102), (-0.300, 0.106), (-0.294, 0.086), (-0.296, -0.028)],
      -0.0190, 0.0190, "gunmetal", 0.0035)
prism("stock", [(-0.3185, -0.040), (-0.337, -0.032), (-0.338, 0.092), (-0.3175, 0.102)], -0.0200, 0.0200, "rubber", 0.0060)
rings = []
for i in range(21):
    t = i / 20
    f = -0.090 - 0.142 * t
    end = min(1.0, min(t, 1 - t) * 6 + 0.55)
    rings.append(se_ring(P(f, 0.096 + 0.004 * t), LEFT, UP, 0.0205 * end, (0.0125 + 0.003 * t) * end, 2.5, 36))
loft("cheek", rings, "walnut", 0.0, grain=(0.0, -1.0, 0.0))
for f in (-0.108, -0.214):
    cyl("cheek", P(f - 0.006, 0.078), P(f + 0.006, 0.078), 0.0148, "steel", 24)

# ------------------------------------------------------------------ three-shell carrier, right side
prism("carrier", [(0.052, 0.021), (0.052, 0.031), (0.156, 0.031), (0.156, 0.021)], -0.0285, -0.0232, "graphite", 0.0014)
prism("carrier", [(0.052, -0.009), (0.052, -0.002), (0.156, -0.002), (0.156, -0.009)], -0.0285, -0.0232, "graphite", 0.0014)
for i, f in enumerate((0.070, 0.104, 0.138)):
    n = "shell_%02d" % (i + 1)
    s = -0.0372
    cyl(n, P(f, -0.025, s), P(f, -0.022, s), 0.0126, "brass", 24, 0.0006)
    cyl(n, P(f, -0.022, s), P(f, -0.003, s), 0.0116, "brass", 24)
    cyl(n, P(f, -0.003, s), P(f, 0.045, s), 0.0112, "hull", 24)
    cyl(n, P(f, 0.045, s), P(f, 0.051, s), 0.0112, "hull", 24, 0.0006, r1=0.0086)

# ------------------------------------------------------------------ maker's plate (left, player side): pantograph lettering
prism("plate", [(0.026, 0.0745), (0.034, 0.0685), (0.162, 0.0685), (0.170, 0.0745), (0.170, 0.1035), (0.162, 0.1095),
                (0.034, 0.1095), (0.026, 0.1035)], 0.0232, 0.0256, "brass", 0.0007)


def flat(part, pts2d, s, mat):
    """pts2d are (f,u). Seen from the left, forward is screen-left."""
    bm = bmesh.new()
    bm.faces.new([bm.verts.new(P(f, u, s)) for f, u in pts2d])
    bm.normal_update()
    for fc in bm.faces:
        if fc.normal.x < 0:
            fc.normal_flip()
    PARTS.setdefault(part, []).append((bm, mat, 0.0, None))


def engrave(part, text, f_left, u_base, cap, s=0.02575, weight=1.0):
    lines, w = walsen.text_lines(text)
    k = cap / 6
    for q in walsen.stroke_quads(lines, weight):
        flat(part, [(f_left - x * k, u_base + y * k) for x, y in q], s, "ink")
    return w * k


for poly in walsen.mark_polygons():
    flat("plate", [(0.1505 - x * 0.0140, 0.089 + y * 0.0140) for x, y in poly], 0.02575, "ink")
engrave("plate", "S12 STOPER", 0.129, 0.0925, 0.0108)
engrave("plate", "WALSEN ARMS CO.", 0.129, 0.0820, 0.0063)
engrave("plate", "S12-0007", 0.129, 0.0727, 0.0058)
for f, u in ((0.032, 0.089), (0.165, 0.089)):
    cyl("plate", P(f, u, 0.0250), P(f, u, 0.0268), 0.0026, "steel", 12, 0.0004)

# ------------------------------------------------------------------ assemble objects
root = empty("S12Stoper", Vector())
PIVOT = {"pump": P(0.384, TU - 0.004), "trigger": P(0.048, 0.030)}
for i, f in enumerate((0.070, 0.104, 0.138)):
    PIVOT["shell_%02d" % (i + 1)] = P(f, 0.013, -0.0372)

objects, edge_pts, edge_kind = [], [], []
for name, pieces in PARTS.items():
    pivot = PIVOT.get(name, Vector())
    subs = []
    for bm, mat, bevel, grain in pieces:
        bm.normal_update()
        for e in bm.edges:
            if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(34):
                a, b = e.verts[0].co, e.verts[1].co
                for k in range(int((b - a).length / 0.0012) + 2):
                    edge_pts.append(a.lerp(b, min(1, k * 0.0012 / max((b - a).length, 1e-6))))
                    edge_kind.append(1 if e.is_convex else -1)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        me.materials.append(MATS[mat])
        ga = me.attributes.new("grain", "FLOAT_VECTOR", "FACE")
        for item in ga.data:
            item.vector = grain or (0, 0, 0)
        if bevel:
            m = ob.modifiers.new("bevel", "BEVEL")
            m.width, m.segments, m.limit_method, m.angle_limit = bevel, 2, "ANGLE", math.radians(34)
            m.harden_normals = False
            dg = bpy.context.evaluated_depsgraph_get()
            new = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
            ob.modifiers.clear()
            ob.data = new
        subs.append(ob)
    bpy.ops.object.select_all(action="DESELECT")
    for o in subs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = subs[0]
    if len(subs) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = ob.data.name = name
    ob.data.transform(Matrix.Translation(-pivot))
    ob.location = pivot
    ob.parent = root
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    for p in ob.data.polygons:
        p.use_smooth = True
    ob.data.set_sharp_from_angle(angle=math.radians(38))
    objects.append(ob)
bpy.context.view_layer.update()
OBJ = {o.name: o for o in objects}

SOCKETS = [  # name, (f,u,s), parent
    ("socket_grip_r", (0.0, 0.0, 0.0), root),
    ("socket_grip_l", (0.384, TU - 0.026, 0.0), OBJ["pump"]),
    ("socket_muzzle", (0.701, BU, 0.0), root),
    ("socket_eject", (0.095, 0.093, -0.027), root),
    ("socket_magwell", (0.130, -0.001, 0.0), root),
    ("socket_sight_rear", (-0.002, 0.1405, 0.0), root),
    ("socket_sight_front", (0.583, 0.1430, 0.0), root),
    ("socket_trigger", (0.049, 0.000, 0.0), root),
    ("socket_stock", (-0.338, 0.032, 0.0), root),
    ("socket_shell_grab", (0.104, -0.027, -0.0372), root),
]
for name, (f, u, s), parent in SOCKETS:
    empty(name, P(f, u, s), parent)

# ------------------------------------------------------------------ one shared UV atlas
bpy.ops.object.select_all(action="DESELECT")
for o in objects:
    o.data.uv_layers.new(name="UVMap")
    o.select_set(True)
bpy.context.view_layer.objects.active = objects[0]
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(62), island_margin=0.0025)
bpy.ops.object.mode_set(mode="OBJECT")

# ------------------------------------------------------------------ texel buffers
keys = list(PALETTE)
posb = np.zeros((TEX, TEX, 3), np.float32)
nrmb = np.zeros((TEX, TEX, 3), np.float32)
grnb = np.zeros((TEX, TEX, 3), np.float32)
matb = np.full((TEX, TEX), -1, np.int16)
partb = np.full((TEX, TEX), -1, np.int16)
area3d = areauv = 0.0
verts_all, tris_all = [], []
for pi, o in enumerate(objects):
    me = o.data
    mw = np.array(o.matrix_world)
    co = np.array([v.co for v in me.vertices]) @ mw[:3, :3].T + mw[:3, 3]
    base = len(verts_all)
    verts_all += [tuple(c) for c in co]
    uv = np.array([d.uv for d in me.uv_layers.active.data])
    cn = np.array([c.vector for c in me.corner_normals])
    grain = np.array([d.vector for d in me.attributes["grain"].data])
    midx = [keys.index(m.name[6:].lower()) for m in me.materials]
    for p in me.polygons:
        vi = list(p.vertices)
        li = list(p.loop_indices)
        tris_all.append([base + v for v in vi])
        q = uv[li] * TEX - 0.5
        x, y = co[vi], None
        area3d += np.linalg.norm(np.cross(x[1] - x[0], x[2] - x[0])) / 2
        e1, e2 = q[1] - q[0], q[2] - q[0]
        det = e1[0] * e2[1] - e1[1] * e2[0]
        areauv += abs(det) / 2
        if abs(det) < 1e-9:
            continue
        lo = np.clip(np.floor(q.min(0)).astype(int) - 1, 0, TEX - 1)
        hi = np.clip(np.ceil(q.max(0)).astype(int) + 1, 0, TEX - 1)
        gx, gy = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1))
        dx, dy = gx - q[0, 0], gy - q[0, 1]
        b1 = (dx * e2[1] - dy * e2[0]) / det
        b2 = (dy * e1[0] - dx * e1[1]) / det
        b0 = 1 - b1 - b2
        tol = -0.6 / max(math.sqrt(abs(det)), 1)
        m = (b0 >= tol) & (b1 >= tol) & (b2 >= tol)
        if not m.any():
            continue
        w = np.stack([b0[m], b1[m], b2[m]], 1)
        r, c = gy[m], gx[m]
        posb[r, c] = w @ x
        nrmb[r, c] = w @ cn[li]
        grnb[r, c] = grain[p.index]
        matb[r, c] = midx[p.material_index]
        partb[r, c] = pi

cov = matb >= 0
pos = posb[cov].astype(np.float64)
nrm = nrmb[cov].astype(np.float64)
nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
mat = matb[cov]
part = partb[cov]
grain = grnb[cov]
N = len(mat)
px_per_m = math.sqrt(areauv / area3d)
f_, u_, s_ = -pos[:, 1], pos[:, 2], pos[:, 0]

rng = np.random.default_rng(12)
LAT = rng.random((64, 64, 64)).astype(np.float32)


def noise(p, freq):
    q = p * freq
    i = np.floor(q).astype(np.int64)
    t = q - i
    t = t * t * (3 - 2 * t)
    out = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (t[:, 0] if dx else 1 - t[:, 0]) * (t[:, 1] if dy else 1 - t[:, 1]) * (t[:, 2] if dz else 1 - t[:, 2])
                out = out + w * LAT[(i[:, 0] + dx) % 64, (i[:, 1] + dy) % 64, (i[:, 2] + dz) % 64]
    return out


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def hexrgb(h):
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])


col = np.array([hexrgb(PALETTE[k][0]) for k in keys])[mat]
rough = np.array([PALETTE[k][1] for k in keys])[mat]
metal = np.array([PALETTE[k][2] for k in keys])[mat]
height = np.zeros(N)

n_big, n_mid, n_fine = noise(pos, 22), noise(pos + 3.1, 90), noise(pos + 7.7, 520)
is_ = {k: mat == i for i, k in enumerate(keys)}
metallic = is_["gunmetal"] | is_["steel"] | is_["graphite"] | is_["brass"]

# broad tonal drift and roughness variation: low frequency, not speckle
col *= (1 + (n_big - 0.5) * 0.16 + (n_mid - 0.5) * 0.07)[:, None]
rough += (n_big - 0.5) * 0.20 + (n_mid - 0.5) * 0.12
# machining lines along the bore on turned and milled steel
turned = is_["gunmetal"] | is_["steel"]
lines = noise(np.stack([s_ * 2600, f_ * 45, u_ * 2600], 1), 1.0)
rough[turned] += (lines[turned] - 0.5) * 0.12
col[turned] *= (1 + (lines[turned] - 0.5) * 0.07)[:, None]

# walnut: figure computed in object space, stretched along each part's grain axis
w = is_["walnut"]
g = grain[w].astype(np.float64)
g /= np.linalg.norm(g, axis=1, keepdims=True) + 1e-9
p = pos[w]
along = (p * g).sum(1)
acr = p - g * along[:, None]
warp = noise(np.stack([along * 14, acr[:, 0] * 40, acr[:, 2] * 40], 1), 1.0)
ring = (acr[:, 0] * 0.55 + acr[:, 2] * 0.83 + acr[:, 1] * 0.55) * 330 + warp * 4.2 + along * 9
band = 0.5 + 0.5 * np.sin(ring * 2.0)
fig = noise(np.stack([along * 22, acr[:, 0] * 160, acr[:, 2] * 160], 1), 1.0)
pore = noise(np.stack([along * 190, acr[:, 0] * 1400, acr[:, 2] * 1400], 1), 1.0)
t = np.clip(band ** 2.2 * 0.7 + (fig - 0.5) * 0.9, 0, 1)
col[w] = hexrgb("4C2814") * (1 - t[:, None]) + hexrgb("24120A") * t[:, None]
col[w] *= (1 + 0.28 * smooth(0.55, 0.9, noise(p, 30)))[:, None]
col[w] *= (1 - 0.30 * smooth(0.66, 0.82, pore))[:, None]
rough[w] += 0.16 * smooth(0.66, 0.82, pore) - 0.06 * t
height[w] -= 0.00010 * smooth(0.66, 0.82, pore)


def zone(cf, cu, rf, ru):
    return np.exp(-(((f_ - cf) / rf) ** 2 + ((u_ - cu) / ru) ** 2) ** 2)


# chequering: bordered diamond panels, grip flanks and the lower flanks of the pump
gi = [o.name for o in objects].index("grip")
pi_ = [o.name for o in objects].index("pump")
side = smooth(0.45, 0.75, np.abs(nrm[:, 0]))
grip_axis_f = -0.004 + (u_ + 0.004) * 0.42
panel_g = w & (part == gi) & (np.abs((f_ - grip_axis_f) / 0.0145) ** 4 + np.abs((u_ + 0.028) / 0.036) ** 4 < 1) & (side > 0.3)
panel_p = w & (part == pi_) & (np.abs((f_ - 0.384) / 0.062) ** 6 + np.abs((u_ - 0.008) / 0.0125) ** 6 < 1) & (side > 0.3)
for panel in (panel_g, panel_p):
    a = (f_[panel] + u_[panel] * 0.62) / 0.0030
    b = (f_[panel] - u_[panel] * 0.62) / 0.0030
    dia = np.minimum(np.abs(a - np.round(a)), np.abs(b - np.round(b))) * 2
    height[panel] += 0.00075 * np.clip(dia * 1.7, 0, 1) - 0.0006
    col[panel] *= (0.62 + 0.38 * np.clip(dia * 2.2, 0, 1))[:, None]
    rough[panel] += 0.16

# edges: rubbed bright where convex, dirt held where concave
E, K = np.array(edge_pts), np.array(edge_kind)
dv, _ = cKDTree(E[K > 0]).query(pos, distance_upper_bound=0.02, workers=-1)
dc, _ = cKDTree(E[K < 0]).query(pos, distance_upper_bound=0.02, workers=-1) if (K < 0).any() else (np.full(N, 1.0), None)
rub = np.clip(smooth(0.0042, 0.0012, dv) * smooth(0.40, 0.68, noise(pos + 11, 34) * 0.90 + n_fine * 0.10) * 1.1, 0, 1)
for k, bright, r_new, amt in (("gunmetal", "A7A39B", 0.26, 0.85), ("graphite", "85827B", 0.34, 0.75),
                              ("steel", "C2BEB4", 0.22, 0.7), ("brass", "E0BE7C", 0.24, 0.7),
                              ("walnut", "8A5630", 0.36, 0.55), ("oxide", "7E766C", 0.34, 0.8)):
    m = is_[k]
    a = (rub[m] * amt)[:, None]
    col[m] = col[m] * (1 - a) + hexrgb(bright) * a
    rough[m] = rough[m] * (1 - a[:, 0]) + r_new * a[:, 0]
    if k == "oxide":
        metal[m] = metal[m] * (1 - a[:, 0]) + 0.9 * a[:, 0]
dirt = smooth(0.0055, 0.0008, dc) * (0.55 + 0.45 * n_mid)
col *= (1 - 0.38 * dirt)[:, None]
rough += 0.14 * dirt
metal *= 1 - 0.25 * dirt

# deliberate contact wear where hands, sling and shells actually touch
touch_wood = np.clip((zone(0.022, -0.012, 0.014, 0.040) + zone(-0.040, -0.030, 0.014, 0.032)) * (part == gi)
                     + zone(0.384, -0.010, 0.060, 0.010) * (part == pi_) + zone(-0.150, 0.114, 0.060, 0.012), 0, 1)
touch_wood *= w * (0.6 + 0.4 * n_mid)
col = col * (1 - 0.34 * touch_wood[:, None]) + hexrgb("8C5A34") * 0.34 * touch_wood[:, None]
rough -= 0.20 * touch_wood
height[panel_g | panel_p] *= 1 - 0.55 * touch_wood[panel_g | panel_p]
touch_metal = np.clip(zone(0.048, 0.000, 0.008, 0.012) + zone(0.130, 0.004, 0.040, 0.006) + zone(0.050, -0.024, 0.026, 0.006)
                      + zone(0.070, 0.008, 0.050, 0.008) * 0.6, 0, 1) * metallic * (0.5 + 0.5 * n_mid)
col = col * (1 - 0.45 * touch_metal[:, None]) + hexrgb("B4AFA6") * 0.45 * touch_metal[:, None]
rough -= 0.14 * touch_metal
# pump stroke polishes the magazine tube; shell heads scuff the receiver flank
tube_i = [o.name for o in objects].index("tube")
polish = ((part == tube_i) & (f_ > 0.215) & (f_ < 0.31)) * (0.35 + 0.65 * smooth(0.45, 0.75, lines))
col = col * (1 - 0.5 * polish[:, None]) + hexrgb("B8B4AA") * 0.5 * polish[:, None]
rough -= 0.18 * polish
scratch = smooth(0.80, 0.88, noise(np.stack([s_ * 900, f_ * 70 + u_ * 260, u_ * 900], 1), 1.0)) * smooth(0.55, 0.75, n_big) * metallic
col += 0.09 * scratch[:, None]
rough -= 0.08 * scratch
# stipple on rubber, fine tooth on parkerised graphite
height[is_["rubber"]] += (noise(pos, 700)[is_["rubber"]] - 0.5) * 0.0005
height[is_["graphite"]] += (noise(pos, 1100)[is_["graphite"]] - 0.5) * 0.00007

# ambient occlusion by ray casting
bvh = BVHTree.FromPolygons(verts_all, tris_all)
# Static surfaces must not remember parts that move or can be hidden, or their shadow stays behind.
MOVABLE = {i for i, o in enumerate(objects) if o.name in ("pump", "trigger") or o.name.startswith("shell_")}
tri_part = [pi for pi, o in enumerate(objects) for _ in o.data.polygons]
bvh_static = BVHTree.FromPolygons(verts_all, [t for t, pi in zip(tris_all, tri_part) if pi not in MOVABLE])
step = 9 if QUICK else 6
idx = np.arange(0, N, step)
dirs = []
for i in range(14):
    z = 1 - (i + 0.5) / 14
    a = i * 2.39996
    dirs.append(Vector((math.sqrt(1 - z * z) * math.cos(a), math.sqrt(1 - z * z) * math.sin(a), math.sqrt(z))))
occ = np.zeros(len(idx), np.float32)
for k, i in enumerate(idx):
    n = Vector(nrm[i])
    o = Vector(pos[i]) + n * 0.0006
    rot = Vector((0, 0, 1)).rotation_difference(n).to_matrix()
    hits = 0.0
    tree_ = bvh if int(part[i]) in MOVABLE else bvh_static
    for d in dirs:
        hit = tree_.ray_cast(o, rot @ d, 0.035)
        if hit[0] is not None:
            hits += 1 - hit[3] / 0.035
    occ[k] = 1 - hits / len(dirs)
offset = part[:, None] * 10.0
_, near = cKDTree((pos + offset)[idx]).query(pos + offset, k=3, workers=-1)
ao = np.clip(occ[near].mean(1) * 1.08, 0.25, 1)
col *= (0.72 + 0.28 * ao)[:, None]


def image(values, channels, fill=0.0):
    a = np.full((TEX, TEX, channels), fill, np.float32)
    a[cov] = values.reshape(N, channels)
    _, ind = ndimage.distance_transform_edt(~cov, return_indices=True)
    return a[ind[0], ind[1]]


hb = image(height, 1)[..., 0]
dhy, dhx = np.gradient(hb)
# gradients across island borders are meaningless: keep them inside an eroded mask
inner = ndimage.binary_erosion(cov, iterations=1)
nx, ny = -dhx * px_per_m * inner, -dhy * px_per_m * inner
nz = np.ones_like(nx)
ln = np.sqrt(nx * nx + ny * ny + nz * nz)
normal = np.stack([nx / ln, ny / ln, nz / ln], 2) * 0.5 + 0.5


def save(a, name):
    path = os.path.join(ROOT, "textures", name)
    ext = os.path.splitext(name)[1].lower()
    kw = {"quality": 90, "optimize": True} if ext in (".jpg", ".jpeg") else {"optimize": True}
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)[::-1]).save(path, **kw)
    return path


base_p = save(image(np.clip(col, 0, 1), 3), "T_S12_BaseColor.jpg")
orm_p = save(image(np.stack([ao, np.clip(rough, 0.12, 0.95), np.clip(metal, 0, 1)], 1), 3), "T_S12_ORM.jpg")
nrm_p = save(normal, "T_S12_Normal.png")

group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
imgs = {}
for k, path in (("base", base_p), ("orm", orm_p), ("nrm", nrm_p)):
    imgs[k] = bpy.data.images.load(path)
    if k != "base":
        imgs[k].colorspace_settings.name = "Non-Color"
    imgs[k].pack()
shared = bpy.data.materials.new("M_S12_Stoper")
shared.use_nodes = True
nt = shared.node_tree
bsdf = nt.nodes["Principled BSDF"]
def tex(k):
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = imgs[k]
    return n
nt.links.new(tex("base").outputs["Color"], bsdf.inputs["Base Color"])
sep = nt.nodes.new("ShaderNodeSeparateColor")
nt.links.new(tex("orm").outputs["Color"], sep.inputs["Color"])
nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
out = nt.nodes.new("ShaderNodeGroup")
out.node_tree = group
nt.links.new(sep.outputs["Red"], out.inputs["Occlusion"])
nm = nt.nodes.new("ShaderNodeNormalMap")
nt.links.new(tex("nrm").outputs["Color"], nm.inputs["Color"])
nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
for o in objects:
    o.data.materials.clear()
    o.data.materials.append(shared)
    for poly in o.data.polygons:
        poly.material_index = 0
for o in objects:
    o.data.attributes.remove(o.data.attributes["grain"])


# ------------------------------------------------------------------ clips
def clip(ob, name, path, keys_):
    ob.animation_data_create()
    act = bpy.data.actions.new(name)
    ob.animation_data.action = act
    base = getattr(ob, path).copy()
    for frame_, delta in keys_:
        v = base.copy()
        for i, d in delta.items():
            v[i] = base[i] + d
        setattr(ob, path, v)
        ob.keyframe_insert(path, frame=frame_)
    setattr(ob, path, base)
    slot = ob.animation_data.action_slot
    ob.animation_data.action = None
    tr = ob.animation_data.nla_tracks.new()
    tr.name = name
    st = tr.strips.new(name, 0, act)
    if slot:
        st.action_slot = slot


clip(OBJ["pump"], "S12_Pump", "location",
     [(0, {1: 0}), (2, {1: 0.008}), (8, {1: TRAVEL}), (11, {1: TRAVEL}), (18, {1: -0.002}), (20, {1: 0}), (22, {1: 0})])
clip(OBJ["trigger"], "S12_Trigger", "rotation_euler", [(0, {0: 0}), (3, {0: 0.26}), (5, {0: 0.26}), (10, {0: 0})])
scene.frame_start, scene.frame_end = 0, 22
scene.frame_set(0)
bpy.context.view_layer.update()

# ------------------------------------------------------------------ export
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, "cucharas_stoper.blend"), compress=True)
bpy.ops.export_scene.gltf(
    filepath=os.path.join(ROOT, "cucharas_stoper.glb"), export_format="GLB", export_yup=True,
    export_tangents=True, export_normals=True, export_texcoords=True, export_animations=True,
    export_animation_mode="NLA_TRACKS", export_force_sampling=True, export_cameras=False, export_lights=False,
    export_image_format="AUTO", export_apply=False)
bpy.ops.export_scene.gltf(
    filepath=os.path.join(ROOT, "cucharas_stoper.gltf"), export_format="GLTF_SEPARATE", export_texture_dir="textures",
    export_yup=True, export_tangents=True, export_normals=True, export_texcoords=True, export_animations=True,
    export_animation_mode="NLA_TRACKS", export_force_sampling=True, export_cameras=False, export_lights=False,
    export_image_format="AUTO", export_apply=False)

tri_count = {o.name: len(o.data.polygons) for o in objects}
co = np.array(verts_all)
stats = {
    "triangles": sum(tri_count.values()), "trianglesByPart": tri_count,
    "lengthM": round(float(co[:, 1].max() - co[:, 1].min()), 4),
    "heightM": round(float(co[:, 2].max() - co[:, 2].min()), 4),
    "widthM": round(float(co[:, 0].max() - co[:, 0].min()), 4),
    "textureSize": TEX, "texelsPerMetre": round(px_per_m), "atlasCoverage": round(float(cov.mean()), 3),
    "nodes": [o.name for o in objects],
    "sockets": [{"name": n, "parent": pr.name, "babylon": [round(-s, 4), round(u, 4), round(f, 4)]}
                for n, (f, u, s), pr in SOCKETS],
    "clips": {"S12_Pump": {"seconds": round(22 / 30, 3), "travelM": TRAVEL}, "S12_Trigger": {"seconds": round(10 / 30, 3)}},
}

# ------------------------------------------------------------------ side silhouettes (orthographic, left side)
S = 2400
fmin, fmax, umin = -0.345, 0.710, -0.095
k = S / (fmax - fmin)
H = int(0.26 * k)
sil = Image.new("L", (S, H), 232)
dr = ImageDraw.Draw(sil)
for t in tris_all:
    dr.polygon([((fmax + co[i, 1]) * k, H - (co[i, 2] - umin) * k) for i in t], fill=16)
for width in (1200, 480, 240, 120):
    sil.resize((width, round(H * width / S)), Image.LANCZOS).save(
        os.path.join(ROOT, "previews", "stoper_side_%04dpx.png" % width))
# measured daylight at mid-span: runs of background between barrel, bolt and tube
a = np.array(sil)[:, int((fmax - 0.285) * k)]
dark = a < 128
ys = np.nonzero(dark)[0]
gaps, prev = [], ys[0]
for y in ys[1:]:
    if y - prev > 3:
        gaps.append(round((y - prev - 1) / k * 1000, 1))
    prev = y
stats["sideDaylightGapsMmAtF285"] = gaps
json.dump(stats, open(os.path.join(ROOT, "cucharas_stoper.stats.json"), "w"), indent=2)
print("STATS", json.dumps({k_: stats[k_] for k_ in ("triangles", "lengthM", "atlasCoverage", "sideDaylightGapsMmAtF285")}), flush=True)

# ------------------------------------------------------------------ Blender (Cycles) previews
if os.environ.get("S12_NORENDER") != "1":
    wo = bpy.data.worlds.new("w")
    scene.world = wo
    wo.use_nodes = True
    bg = wo.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.05, 0.055, 0.062, 1)
    c = P(0.18, 0.04)
    for d, energy, size, tint in (((1.0, -0.6, 1.0), 14, 0.8, (1, .93, .84)), ((0.9, 0.6, -0.1), 4, 1.2, (.8, .86, 1)),
                                  ((-0.8, 0.3, 0.9), 12, 0.5, (.86, .9, 1)), ((0.1, -1.0, 0.5), 5, 0.7, (1, 1, 1)),
                                  ((-1.0, -0.4, 0.3), 6, 1.0, (1, .95, .9))):
        ld = bpy.data.lights.new("l", "AREA")
        ld.energy, ld.size, ld.color = energy * 1.7, size, tint
        lo = bpy.data.objects.new("l", ld)
        link(lo)
        lo.location = c + Vector(d).normalized() * 1.4
        lo.rotation_euler = (c - lo.location).to_track_quat("-Z", "Y").to_euler()
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    link(cam)
    scene.camera = cam
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 12 if QUICK else 40
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    for name, d, target, dist, lens, res in (
            ("hero", (0.78, -0.58, 0.25), P(0.19, 0.035), 2.0, 70, (1600, 900)),
            ("side_left", (1, 0, 0.0), P(0.182, 0.035), 2.2, 72, (1600, 600)),
            ("rear_right", (-0.75, 0.62, 0.34), P(0.14, 0.035), 1.9, 70, (1600, 900)),
            ("detail_receiver", (0.9, -0.22, 0.22), P(0.05, 0.035), 0.75, 70, (1400, 900))):
        cam.location = target + Vector(d).normalized() * dist
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = lens
        cam.data.clip_start = 0.02
        scale = 0.6 if QUICK else 1
        scene.render.resolution_x, scene.render.resolution_y = int(res[0] * scale), int(res[1] * scale)
        scene.render.filepath = os.path.join(ROOT, "previews", "stoper_" + name + ".png")
        bpy.ops.render.render(write_still=True)
print("DONE", flush=True)
