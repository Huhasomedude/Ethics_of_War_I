"""Hollowed Townie - A0.1 revision P2: SDF sculpt -> paint -> bake -> rig -> animate -> GLB.

Run: python build_townie.py   (Env: EOW_QUICK=1, EOW_NORENDER=1, EOW_VIEWS=a,b)
Space: metres, Z up, faces -Y (Babylon +Z). Character's left = +X.
"""
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, Euler, Quaternion
import eow
import sdf
from sdf import V, capsule, chain, ellipsoid, blend, union, noise, fbm, rot, smin, ssub, polyline_distance

ASSET = os.path.dirname(HERE)
QUICK = eow.QUICK
RES = 1.45 if QUICK else 1.0
LOD_SCALE = float(os.environ.get("EOW_LOD_SCALE", "0.34" if os.environ.get("EOW_GAME_LOD") == "1" else "1.0"))
eow.reset()
rng = np.random.default_rng(1877)

# ------------------------------------------------------------------ skeleton (posture is in the rest pose)
J = dict(
    pelvis=(-0.022, 0.012, 0.925), spine=(-0.012, 0.034, 1.050), chest=(0.000, 0.066, 1.195),
    neck=(0.006, 0.004, 1.388), head=(0.012, -0.076, 1.455), crown=(0.026, -0.135, 1.645), jaw=(0.014, -0.090, 1.488),
    clav_L=(0.035, 0.012, 1.370), sh_L=(0.170, -0.006, 1.335), el_L=(0.232, 0.010, 1.068), wr_L=(0.248, -0.072, 0.836), tip_L=(0.250, -0.108, 0.694),
    clav_R=(-0.030, 0.008, 1.355), sh_R=(-0.162, -0.022, 1.296), el_R=(-0.230, -0.028, 1.032), wr_R=(-0.236, -0.112, 0.802), tip_R=(-0.228, -0.155, 0.660),
    hip_L=(0.078, 0.012, 0.895), kn_L=(0.118, -0.048, 0.505), an_L=(0.138, 0.022, 0.095), toe_L=(0.178, -0.135, 0.035),
    hip_R=(-0.122, 0.014, 0.900), kn_R=(-0.112, -0.012, 0.505), an_R=(-0.118, 0.024, 0.095), toe_R=(-0.128, -0.150, 0.035),
)
J = {k: V(*v) for k, v in J.items()}


def mix(a, b, t):
    return J[a] * (1 - t) + J[b] * t


# ------------------------------------------------------------------ head
HC = V(0.016, -0.118, 1.528)                       # head centre
HR = rot(9, 8, -5)                                # chin-up is negative x; tipped forward, rolled


def H(x, y, z):
    """Head-local -> world. Local: x = his left, -y = front, z = up, origin at head centre."""
    return tuple(HC + HR @ V(x, y, z))


def E(c, r, extra=None):
    return ellipsoid(H(*c), r, HR if extra is None else HR @ extra)


def C(a, b, r0, r1=None):
    return capsule(H(*a), H(*b), r0, r1)


skull = E((0, 0.008, 0.022), (0.073, 0.092, 0.083))
face_adds = [
    (E((0, -0.030, -0.012), (0.058, 0.056, 0.064)), 0.020),                         # mid face
    (C((-0.040, -0.074, 0.028), (-0.008, -0.083, 0.024), 0.0105), 0.012),           # brow ridges
    (C((0.008, -0.083, 0.024), (0.040, -0.074, 0.028), 0.0105), 0.012),
    (E((-0.043, -0.057, -0.013), (0.018, 0.022, 0.013)), 0.018),                    # cheekbones
    (E((0.043, -0.057, -0.013), (0.018, 0.022, 0.013)), 0.018),
    (C((0.000, -0.083, 0.008), (0.002, -0.103, -0.028), 0.0065, 0.0085), 0.009),    # nose bridge (slightly bent)
    (E((0.002, -0.099, -0.031), (0.0105, 0.010, 0.0085)), 0.006),
    (E((-0.009, -0.091, -0.033), (0.0075, 0.008, 0.0065)), 0.005),
    (E((0.012, -0.091, -0.033), (0.0075, 0.008, 0.0065)), 0.005),
    (E((0, -0.070, -0.045), (0.030, 0.021, 0.014)), 0.012),                         # upper jaw / muzzle
]
# buccal mass so the hollow cheek does not notch the silhouette
for s in (-1, 1):
    face_adds.append((E((s * 0.033, -0.043, -0.046), (0.019, 0.028, 0.032)), 0.022))
# slack, dropped jaw
for s in (-1, 1):
    face_adds.append((C((s * 0.052, -0.004, -0.030), (s * 0.040, -0.030, -0.078), 0.012, 0.012), 0.016))
    face_adds.append((C((s * 0.040, -0.030, -0.078), (s * 0.012, -0.068, -0.095), 0.011, 0.012), 0.012))
face_adds.append((E((0.001, -0.069, -0.094), (0.022, 0.014, 0.014)), 0.010))        # chin
face_adds.append((C((0, -0.028, -0.060), (0, -0.050, -0.083), 0.014), 0.016))        # mouth floor
# ears
for s in (-1, 1):
    face_adds.append((E((s * 0.074, 0.010, -0.006), (0.0085, 0.019, 0.031), rot(-10, 0, s * -20)), 0.006))
# lips
face_adds.append((chain([H(-0.025, -0.074, -0.058), H(-0.011, -0.090, -0.0485), H(0, -0.089, -0.0505), H(0.011, -0.090, -0.0485),
                         H(0.025, -0.074, -0.056)], [0.0028, 0.0046, 0.0038, 0.0046, 0.0028]), 0.004))
face_adds.append((chain([H(-0.024, -0.070, -0.060), H(-0.012, -0.081, -0.081), H(0.002, -0.084, -0.085), H(0.014, -0.080, -0.080),
                         H(0.024, -0.071, -0.059)], [0.003, 0.0052, 0.0056, 0.0048, 0.003]), 0.004))
EYES = [(-0.0305, -0.0615, 0.0075), (0.0305, -0.0615, 0.0075)]
face_subs = [(E((s * 0.031, -0.082, 0.008), (0.0215, 0.024, 0.0165)), 0.009) for s in (-1, 1)]                    # deep orbits
face_subs += [(E((s * 0.049, -0.074, -0.044), (0.010, 0.016, 0.022), rot(0, s * 18, s * 30)), 0.022) for s in (-1, 1)]  # hollow cheeks
face_subs += [(E((s * 0.082, -0.040, 0.026), (0.010, 0.022, 0.024)), 0.022) for s in (-1, 1)]                     # temples
face_subs += [(E((0.0022, -0.077, -0.0652), (0.0180, 0.028, 0.0112), HR @ rot(0, 6, 0)), 0.006),                                   # open mouth
              (E((s0 := 0.0075, -0.103, -0.0375), (0.0032, 0.0045, 0.0028)), 0.002),
              (E((-0.0050, -0.102, -0.0378), (0.0032, 0.0045, 0.0028)), 0.002)]
face_subs += [(E((s * 0.081, 0.006, -0.004), (0.0045, 0.010, 0.017)), 0.003) for s in (-1, 1)]                    # ear bowls
face_core = blend(skull, face_adds, face_subs)

neck = blend(union([capsule(tuple(J["neck"] + V(0, 0.012, -0.03)), H(0, 0.012, -0.040), 0.072, 0.058),
                    capsule(tuple(J["neck"] + V(0, 0.012, -0.02)), tuple(J["chest"] + V(0, -0.012, 0.075)), 0.066, 0.085)]
                   # trapezius: a sloped base makes the neck read shorter and weight-bearing
                   + [capsule(tuple(J["neck"] + V(s * 0.020, 0.022, 0.030)), tuple(J["neck"] + V(s * 0.098, 0.022, -0.055)), 0.026, 0.030) for s in (-1, 1)], 0.026),
             [(capsule(H(s * 0.052, 0.020, -0.035), tuple(J["neck"] + V(s * 0.020, -0.050, -0.035)), 0.0085, 0.008), 0.010) for s in (-1, 1)]
             + [(capsule(H(0, -0.028, -0.082), tuple(J["neck"] + V(0, -0.035, -0.02)), 0.006, 0.010), 0.014)])

# scars and Hollowing marks: polylines in head-local space, projected by the paint step
SCARS = [[H(0.018, -0.090, 0.052), H(0.034, -0.082, 0.030), H(0.046, -0.072, -0.008), H(0.050, -0.060, -0.040)],
         [H(-0.050, -0.064, -0.028), H(-0.036, -0.074, -0.050), H(-0.026, -0.078, -0.066)],
         [H(-0.030, -0.078, 0.052), H(-0.008, -0.088, 0.046)]]
ORIGIN = V(-0.040, -0.060, 0.012)


def branch(start, direction, n, step, depth):
    pts = [V(*start)]
    d = V(*direction)
    out = []
    for i in range(n):
        d = d + V(*rng.normal(0, 0.45, 3))
        d /= np.linalg.norm(d)
        pts.append(pts[-1] + d * step)
        if depth and i in (1, 3):
            out += branch(pts[-1], d + V(*rng.normal(0, 0.9, 3)), n - 2, step * 0.85, depth - 1)
    out.append([H(*p) for p in pts])
    return out


HOLLOW = []
for d in ((-0.5, 0.0, -1.0), (-1.0, 0.3, -0.3), (-0.4, 0.2, 0.8), (-0.1, -0.1, -1)):
    HOLLOW += branch(ORIGIN, d, 6, 0.014, 1)


def head_sdf(p):
    d = face_core(p)
    d = smin(d, neck(p), 0.022)
    groove = np.min(np.stack([polyline_distance(p, s) for s in SCARS]), axis=0)
    d = d + 0.0016 * np.exp(-(groove / 0.0022) ** 2)
    d = d + 0.0022 * (fbm(p, 95, 3) - 0.5) * 0.65                                    # irregular, wasted skin
    return d


# ------------------------------------------------------------------ hands
def hand_sdf(side):
    wr, tip = J[f"wr_{side}"], J[f"tip_{side}"]
    s = 1 if side == "L" else -1
    down = (tip - wr) / np.linalg.norm(tip - wr)
    inward = V(-s, 0.0, 0.0)                                      # palm faces the thigh
    inward = inward - down * float(inward @ down)
    inward /= np.linalg.norm(inward)
    front = np.cross(down, inward).astype(np.float32)
    if front[1] > 0:
        front = -front

    def at(d, f=0.0, n=0.0):
        return tuple(wr + down * d + front * f + inward * n)
    parts = [capsule(at(-0.035), at(0.012), 0.0245, 0.023)]
    for i, (off, ln, r) in enumerate(((0.027, 0.074, 0.0100), (0.009, 0.082, 0.0103), (-0.009, 0.076, 0.0099), (-0.026, 0.060, 0.0088))):
        parts.append(capsule(at(0.008, off * 0.45), at(0.070, off), 0.0135, 0.0115))          # metacarpal
        curl = 0.010 + i * 0.004
        k = [at(0.070, off), at(0.070 + ln * 0.45, off * 1.08, curl * 0.45), at(0.070 + ln * 0.76, off * 1.12, curl * 1.25),
             at(0.070 + ln * 0.95, off * 1.13, curl * 2.3)]
        parts.append(chain(k, [r * 1.12, r, r * 0.92, r * 0.72], 0.0018))
    parts.append(chain([at(0.015, 0.022, 0.006), at(0.052, 0.046, 0.016), at(0.080, 0.052, 0.022), at(0.103, 0.050, 0.030)],
                       [0.017, 0.0125, 0.0108, 0.0078], 0.004))
    return union(parts, 0.0055), np.stack([at(d, f, n) for d in (-0.04, 0.17) for f in (-0.06, 0.075) for n in (-0.04, 0.06)])


# ------------------------------------------------------------------ clothing
def noisy(f, amp, scale, seed, stretch=(1, 1, 1)):
    st = V(*stretch)
    return lambda p: f(p) + amp * (fbm(p * st, scale, seed, 3) - 0.5) * 2


def folds(p, centre, axis, amp, freq, reach):
    """Compression wrinkles ringing a joint."""
    c, a = V(*centre), V(*axis)
    a = a / np.linalg.norm(a)
    q = p - c
    t = q @ a
    wob = 4.0 * (fbm(p, 22, 9, 2) - 0.5)
    return amp * np.exp(-(np.linalg.norm(q, axis=1) / reach) ** 2) * np.sin(t * freq + wob)


def sh(a, dx=0.0, dy=0.0, dz=0.0):
    return tuple(J[a] + V(dx, dy, dz))


torso = blend(ellipsoid(sh("chest", 0, -0.008, 0.050), (0.158, 0.106, 0.150), rot(14, 0, 0)), [
    (ellipsoid(sh("chest", 0, 0.026, 0.100), (0.156, 0.108, 0.105), rot(38, 0, 0)), 0.060),     # rounded upper back
    (ellipsoid(sh("spine", 0, -0.012, 0.010), (0.128, 0.094, 0.130)), 0.065),
    (ellipsoid(sh("pelvis", 0, -0.002, 0.020), (0.138, 0.096, 0.100)), 0.055),
    (capsule(sh("neck", 0, 0.022, -0.025), sh("sh_L", -0.022, 0, 0.004), 0.040, 0.050), 0.050),
    (capsule(sh("neck", 0, 0.022, -0.025), sh("sh_R", 0.022, 0, 0.004), 0.040, 0.050), 0.050),
])
arms = {s: union([capsule(sh(f"sh_{s}", 0, 0.002, -0.012), sh(f"el_{s}"), 0.060, 0.043),
                  capsule(sh(f"el_{s}"), tuple(mix(f"el_{s}", f"wr_{s}", 0.90)), 0.045, 0.0345)], 0.012) for s in "LR"}


def sleeve(s):
    def f(p):
        d = arms[s](p)
        d = d + folds(p, J[f"el_{s}"], J[f"wr_{s}"] - J[f"sh_{s}"] + V(0, 0.22, 0), 0.0032, 150, 0.060)
        d = d + folds(p, mix(f"el_{s}", f"wr_{s}", 0.8), J[f"wr_{s}"] - J[f"el_{s}"], 0.0016, 170, 0.045)
        return d
    return f


sleeves = {s: sleeve(s) for s in "LR"}


def zcut(d, zmin):
    return np.maximum(d, zmin - d * 0 - zmin) if False else np.maximum(d, zmin)


def jacket_raw(p):
    d = torso(p) - 0.010
    for s in "LR":
        d = smin(d, sleeves[s](p), 0.028)
    d = d + 0.0065 * (fbm(p * V(1, 1, 0.55), 17, 5, 3) - 0.5) * 2
    d = d + folds(p, sh("spine", 0, -0.09, 0), (0.5, 0, 1), 0.0022, 90, 0.10)
    return d


def jacket_sdf(p):
    d = jacket_raw(p)
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    # open front: a gap that widens toward the collar, hanging unevenly
    half = np.maximum(0.020 + (z - 1.04) * 0.155, 0.012) + 0.008 * np.sin(z * 31)
    gap = np.maximum.reduce([np.abs(x - 0.004 - (z - 1.2) * 0.06) - half, y - 0.0])
    d = ssub(d, gap, 0.006)
    hem = 0.955 + 0.030 * x + 0.012 * (noise(p, 26, 11) - 0.5)
    arm = np.minimum(arms["L"](p), arms["R"](p))
    d = np.where(arm < 0.025, d, np.maximum(d, hem - z))
    for s in "LR":                                                          # cuffs
        a, b = J[f"el_{s}"], J[f"wr_{s}"]
        n = (b - a) / np.linalg.norm(b - a)
        past = (p - mix(f"el_{s}", f"wr_{s}", 0.86)) @ n
        d = np.where((arm < 0.03) & (z < a[2]), np.maximum(d, past), d)
    collar_hole = capsule(sh("neck", 0, 0.015, -0.055), sh("neck", 0, -0.035, 0.12), 0.060, 0.080)
    return ssub(d, collar_hole(p), 0.006)


def jacket_extras():
    ex = []
    for s in (-1, 1):   # folded collar
        ex.append(chain([sh("neck", s * 0.010, 0.078, 0.014), sh("neck", s * 0.070, 0.030, 0.002),
                         sh("neck", s * 0.062, -0.055, -0.040), sh("neck", s * 0.040, -0.093, -0.115)], [0.015, 0.017, 0.015, 0.006], 0.006))
    return union(ex, 0.004)


collar = jacket_extras()


def jacket_full(p):
    return smin(jacket_sdf(p), collar(p), 0.004)


def shirt_sdf(p):
    d = torso(p) - 0.0015 + 0.0028 * (fbm(p * V(1.6, 1, 0.5), 34, 21, 3) - 0.5) * 2
    neckhole = capsule(sh("neck", 0, 0.01, -0.05), sh("neck", 0, -0.04, 0.12), 0.053, 0.072)
    d = ssub(d, neckhole(p), 0.004)
    d = np.maximum(d, 0.93 - p[:, 2])
    placket = np.maximum(np.abs(p[:, 0] - 0.004) - 0.010, p[:, 1])
    return d - 0.0022 * (placket < 0)


legs = {s: union([capsule(sh(f"hip_{s}", 0, 0, 0.005), sh(f"kn_{s}"), 0.090, 0.064),
                  capsule(sh(f"kn_{s}"), tuple(mix(f"kn_{s}", f"an_{s}", 0.88)), 0.066, 0.058)], 0.02) for s in "LR"}
hips = ellipsoid(sh("pelvis", 0, 0.002, -0.010), (0.136, 0.096, 0.095))


def trousers_sdf(p):
    d = smin(legs["L"](p), legs["R"](p), 0.012)
    d = smin(d, hips(p), 0.045)
    d = np.maximum(d, p[:, 2] - 0.985)
    d = d + 0.0042 * (fbm(p * V(1, 1, 0.6), 21, 31, 3) - 0.5) * 2
    for s in "LR":
        d = d + folds(p, J[f"kn_{s}"], (0.25, 0.2, 1), 0.0030, 140, 0.070)
        d = d + folds(p, mix(f"kn_{s}", f"an_{s}", 0.82), (0.35, 0, 1), 0.0062, 130, 0.070)
        d = d + folds(p, sh(f"hip_{s}", 0, -0.08, -0.03), (0.6 if s == "L" else -0.6, 0, 1), 0.0030, 190, 0.085)
    return d


def boots_sdf(p):
    d = None
    for s in "LR":
        an, toe = J[f"an_{s}"], J[f"toe_{s}"]
        fwd = V(toe[0] - an[0], toe[1] - an[1], 0)
        fwd /= np.linalg.norm(fwd)
        at = lambda f, z: tuple(V(an[0], an[1], z) + fwd * f)
        b = union([capsule(at(-0.005, 0.195), at(0.0, 0.085), 0.052, 0.050),
                   capsule(at(-0.012, 0.062), at(0.050, 0.055), 0.052, 0.050),
                   capsule(at(0.050, 0.050), at(0.140, 0.043), 0.050, 0.045)], 0.022)
        bd = b(p)
        bd = bd + folds(p, at(0.045, 0.09), tuple(fwd + V(0, 0, 1)), 0.0025, 330, 0.050)
        sole = union([capsule(at(-0.020, 0.020), at(0.150, 0.020), 0.052, 0.050)])(p)
        sole = np.maximum(np.maximum(sole, p[:, 2] - 0.032), 0.002 - p[:, 2])
        bd = np.maximum(bd, 0.026 - p[:, 2])
        bd = np.maximum(bd, p[:, 2] - 0.215)
        foot = smin(bd, sole, 0.003)
        d = foot if d is None else np.minimum(d, foot)
    return d


def belt_sdf(p):
    band = np.abs(p[:, 2] - 0.962 - 0.03 * p[:, 0]) - 0.019
    d = np.maximum(np.abs(trousers_sdf(np.stack([p[:, 0], p[:, 1], np.minimum(p[:, 2], 0.975)], 1)) - 0.004) - 0.0042, band)
    return d


def braces_sdf(p):
    shell = np.abs(shirt_sdf(p) - 0.0035) - 0.0030
    x = p[:, 0] - 0.004
    strap = np.abs(np.abs(x) - (0.050 + np.clip(p[:, 2] - 1.0, 0, 1) * 0.10)) - 0.0125
    return np.maximum.reduce([shell, strap, 0.965 - p[:, 2], p[:, 1] - 0.03])


# ------------------------------------------------------------------ paint
def lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def rgb(h):
    return V(*[int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])


def mixc(c, col, t):
    t = np.clip(t, 0, 1)[:, None]
    return c * (1 - t) + col * t


def base(p, col):
    return np.repeat(rgb(col)[None], len(p), 0)


def ramp(x, a, b):
    return np.clip((x - a) / (b - a), 0, 1)


def near(p, c, r):
    return np.exp(-(np.linalg.norm(p - V(*c), axis=1) / r) ** 2)


def paint_skin(p, head=True):
    c = base(p, "9b8270")
    c = mixc(c, rgb("7c7563"), ramp(fbm(p, 38, 41), 0.44, 0.66))                   # sallow olive patches
    c = mixc(c, rgb("96695c"), ramp(fbm(p, 70, 43), 0.55, 0.72) * 0.8)             # raw blotches
    c = mixc(c, rgb("ab9a86"), ramp(fbm(p, 150, 47), 0.55, 0.75) * 0.4)
    c = mixc(c, rgb("5b4a40"), ramp(noise(p, 420, 49), 0.74, 0.88) * 0.55)         # liver spots, grime pores
    veins = 1 - ramp(np.abs(fbm(p, 52, 53, 3) - 0.5), 0.0, 0.022)
    c = mixc(c, rgb("566070"), veins * ramp(fbm(p, 18, 55), 0.45, 0.62) * 0.55)
    rough = np.full(len(p), 0.58) + 0.2 * (fbm(p, 60, 57) - 0.5)
    if head:
        for ex, ey, ez in EYES:
            c = mixc(c, rgb("4a3138"), near(p, H(ex, ey - 0.012, ez - 0.004), 0.021) * 0.92)
            c = mixc(c, rgb("6e3a38"), near(p, H(ex, ey - 0.012, ez - 0.008), 0.010) * 0.8)
        c = mixc(c, rgb("8b5a52"), near(p, H(0, -0.102, -0.033), 0.016) * 0.8)
        for s in (-1, 1):
            c = mixc(c, rgb("665748"), near(p, H(s * 0.045, -0.072, -0.045), 0.024) * 0.75)
            c = mixc(c, rgb("8a5e56"), near(p, H(s * 0.078, 0.008, -0.004), 0.022) * 0.6)
        lip = np.minimum(polyline_distance(p, [H(-0.025, -0.074, -0.058), H(0, -0.092, -0.051), H(0.025, -0.074, -0.056)]),
                         polyline_distance(p, [H(-0.023, -0.071, -0.062), H(0, -0.086, -0.084), H(0.023, -0.071, -0.062)]))
        c = mixc(c, rgb("684349"), 1 - ramp(lip, 0.004, 0.0075))
        mouth = E((0.0022, -0.072, -0.0655), (0.0190, 0.028, 0.0120))(p)
        c = mixc(c, rgb("1d0c0c"), 1 - ramp(mouth, -0.001, 0.002))
        local = (p - HC) @ HR
        scalp = ramp(local[:, 2] - 0.050 - np.clip(-local[:, 1], 0, 1) * 0.62, -0.006, 0.016) \
            + ramp(local[:, 1], 0.030, 0.062) * ramp(local[:, 2], -0.035, -0.005)
        c = mixc(c, rgb("4c4238"), np.clip(scalp, 0, 1) * (0.25 + 0.55 * ramp(noise(p, 700, 59), 0.40, 0.70)))
        # stubble over the jaw
        jawz = np.exp(-(np.linalg.norm((p - V(*H(0, -0.055, -0.075))) * V(0.8, 1, 1.4), axis=1) / 0.055) ** 2)
        c = mixc(c, rgb("40372f"), ramp(noise(p, 900, 61), 0.55, 0.8) * jawz * 0.85)
        scar = np.min(np.stack([polyline_distance(p, s) for s in SCARS]), axis=0)
        c = mixc(c, rgb("6d3b39"), (1 - ramp(scar, 0.0022, 0.0045)) * 0.75)
        c = mixc(c, rgb("cdb6a6"), 1 - ramp(scar, 0.0006, 0.0019))
        dark = np.min(np.stack([polyline_distance(p, s) for s in HOLLOW]), axis=0)
        fade = np.clip(1.25 - np.linalg.norm(p - V(*H(*ORIGIN)), axis=1) / 0.085, 0, 1)
        c = mixc(c, rgb("27242f"), (1 - ramp(dark, 0.0006, 0.0028)) * fade)
        c = mixc(c, rgb("6c5a66"), (1 - ramp(dark, 0.002, 0.009)) * fade * 0.45)
    else:
        for s in "LR":
            c = mixc(c, rgb("6e4f45"), near(p, J[f"tip_{s}"] * 0.7 + J[f"wr_{s}"] * 0.3, 0.05) * 0.5)
            tipd = np.linalg.norm(p - J[f"tip_{s}"], axis=1)
            c = mixc(c, rgb("2b2420"), (1 - ramp(tipd, 0.028, 0.062)) * ramp(noise(p, 160, 63), 0.35, 0.6))
        c = mixc(c, rgb("4f443a"), ramp(fbm(p, 45, 67), 0.5, 0.68) * 0.7)          # ground-in mine dirt
    return c, rough, np.zeros(len(p))


def dirt(c, p, amount, low=None):
    c = mixc(c, rgb("5a4632"), ramp(fbm(p, 14, 71), 0.48, 0.68) * amount)
    c = mixc(c, rgb("17130f"), ramp(fbm(p, 17, 73), 0.52, 0.80) * amount * 0.55)
    if low is not None:
        c = mixc(c, rgb("8a735a"), ramp(low - p[:, 2], -0.12, 0.08) * ramp(fbm(p, 55, 77), 0.35, 0.65))
    return c


def paint_jacket(p):
    c = base(p, "6f5a34")                                                          # waxed duck canvas
    c = mixc(c, rgb("8c7a52"), ramp(fbm(p, 9, 81), 0.48, 0.70))                     # sun-faded
    for s in "LR":
        c = mixc(c, rgb("3f3424"), near(p, J[f"el_{s}"] + V(0, 0.03, 0), 0.050))   # elbow patches
        c = mixc(c, rgb("2e2417"), near(p, mix(f"el_{s}", f"wr_{s}", 0.86), 0.050) * 0.8)
    # chest pockets with flaps
    for x0 in (-0.095, 0.098):
        u, w = np.abs(p[:, 0] - x0), p[:, 2] - 1.225
        front = (p[:, 1] < 0).astype(np.float32)
        box = np.maximum(u - 0.043, np.abs(w) - 0.040)
        c = mixc(c, rgb("2a2114"), (1 - ramp(np.abs(box), 0.001, 0.0035)) * front)
        c = mixc(c, rgb("514126"), ((u < 0.045) & (w > 0.022) & (w < 0.046)).astype(np.float32) * front)
    c = mixc(c, rgb("3b2f1d"), 1 - ramp(np.abs(p[:, 2] - 1.305 - 0.25 * np.abs(p[:, 0])), 0.001, 0.004))   # yoke seam
    c = dirt(c, p, 0.50)
    hem = ramp(1.04 - p[:, 2], 0, 0.08)
    c = mixc(c, rgb("2f261b"), hem * 0.6)
    return c, 0.82 - 0.2 * ramp(fbm(p, 20, 83), 0.55, 0.7), np.zeros(len(p))


def paint_shirt(p):
    c = base(p, "58646c")                                                          # washed-out chambray
    c = mixc(c, rgb("76828a"), ramp(fbm(p * V(1.5, 1, 0.5), 30, 19), 0.50, 0.70) * 0.7)
    c = mixc(c, rgb("414a51"), ramp(noise(p, 480, 23), 0.55, 0.85) * 0.45)
    c = mixc(c, rgb("39424a"), 1 - ramp(np.abs(np.abs(p[:, 0] - 0.004) - 0.011), 0.001, 0.0028))   # placket stitching
    c = dirt(c, p, 0.55)
    for z in np.arange(1.02, 1.36, 0.062):
        c = mixc(c, rgb("c3b59a"), 1 - ramp(np.hypot(p[:, 0] - 0.004, p[:, 2] - z), 0.0045, 0.0065))
    return c, np.full(len(p), 0.9), np.zeros(len(p))


def paint_trousers(p):
    c = base(p, "2f3946")
    for s in "LR":
        c = mixc(c, rgb("6c7580"), near(p, J[f"kn_{s}"] + V(0, -0.055, 0), 0.055) * (0.5 + 0.5 * noise(p, 130, 91)))
        c = mixc(c, rgb("566070"), near(p, mix(f"hip_{s}", f"kn_{s}", 0.5) + V(0, -0.07, 0), 0.085) * 0.55)
    patch = np.maximum(np.abs(p[:, 0] - J["kn_R"][0]) - 0.035, np.abs(p[:, 2] - 0.50) - 0.042)
    front = p[:, 1] < -0.02
    c = mixc(c, rgb("4a3d2b"), ((patch < 0) & front).astype(np.float32))
    c = mixc(c, rgb("b3a27d"), ((np.abs(patch + 0.005) < 0.0016) & front & (np.sin((p[:, 0] + p[:, 2]) * 900) > 0)).astype(np.float32))
    for s in (-1, 1):
        c = mixc(c, rgb("8d7a52"), (1 - ramp(np.abs(p[:, 0] - (J["pelvis"][0] + s * 0.128)), 0.001, 0.003)) * 0.6)
    c = dirt(c, p, 0.75, low=0.30)
    return c, np.full(len(p), 0.88), np.zeros(len(p))


def paint_leather(p):
    c = base(p, "3f2c1e")
    c = mixc(c, rgb("7a5b3c"), ramp(fbm(p, 55, 95), 0.55, 0.75) * 0.7)
    c = mixc(c, rgb("15100c"), (p[:, 2] < 0.034).astype(np.float32))
    c = dirt(c, p, 0.5, low=0.045)
    rough = 0.6 + 0.3 * ramp(0.07 - p[:, 2], 0, 0.04)
    for s in "LR":                                                                 # laces
        an = J[f"an_{s}"]
        for i in range(5):
            y, z = an[1] - 0.045 - i * 0.011, 0.165 - i * 0.017
            for d in (-1, 1):
                seg = [(an[0] - 0.022, y - 0.006, z - d * 0.009), (an[0] + 0.022, y - 0.006, z + d * 0.009)]
                c = mixc(c, rgb("0e0b09"), 1 - ramp(np.hypot((p[:, 0] - an[0]) * 0 + polyline_distance(p * V(1, 0.35, 1), [tuple(V(*q) * V(1, 0.35, 1)) for q in seg]), 0), 0.003, 0.0055))
    return c, rough, np.zeros(len(p))


def paint_belt(p):
    c = base(p, "2b1d13")
    c = mixc(c, rgb("6b4d30"), ramp(fbm(p, 90, 97), 0.55, 0.72) * 0.7)
    buckle = ((np.abs(p[:, 0] - 0.0) < 0.030) & (p[:, 1] < -0.04)).astype(np.float32)
    inner = ((np.abs(p[:, 0]) < 0.019) & (np.abs(p[:, 2] - 0.962) < 0.010)).astype(np.float32)
    c = mixc(c, rgb("9c7b45"), buckle)
    c = mixc(c, rgb("2a2014"), buckle * inner)
    return c, 0.6 - 0.25 * buckle, buckle * 0.9


def paint_braces(p):
    c = base(p, "27231f")
    c = mixc(c, rgb("57503f"), (np.abs(np.abs(p[:, 0] - 0.004) - (0.050 + np.clip(p[:, 2] - 1.0, 0, 1) * 0.10)) < 0.003).astype(np.float32))
    clip = (np.abs(p[:, 2] - 0.995) < 0.016).astype(np.float32)
    c = mixc(c, rgb("8f7444"), clip)
    return dirt(c, p, 0.4), 0.8 - 0.4 * clip, clip


# ------------------------------------------------------------------ mesh building
def make_mesh(name, verts, faces, col=None, rough=None, metal=None):
    ob = eow.mesh_object(name, verts.tolist(), faces.tolist())
    me = ob.data
    if col is not None:
        for attr, data in (("col", lin(np.clip(col, 0, 1))), ("rm", np.stack([rough, metal, rough * 0], 1))):
            a = me.color_attributes.new(attr, "FLOAT_COLOR", "POINT")
            a.data.foreach_set("color", np.concatenate([data, np.ones((len(data), 1))], 1).astype(np.float32).ravel())
    for p in me.polygons:
        p.use_smooth = True
    return ob


def sculpt(name, f, lo, hi, h, paint, tris):
    verts, quads = sdf.surface_nets(f, V(*lo), V(*hi), h * RES)
    col, rough, metal = paint(verts)
    high = make_mesh(name + "_high", verts, quads, col, rough, metal)
    low = high.copy()
    low.data = high.data.copy()
    low.name = name
    eow.link(low)
    for a in ("col", "rm"):
        low.data.color_attributes.remove(low.data.color_attributes[a])
    # remove specks left by carving
    bm = bmesh.new()
    bm.from_mesh(low.data)
    seen, islands = set(), []
    for v in bm.verts:
        if v in seen:
            continue
        stack, island = [v], []
        seen.add(v)
        while stack:
            x = stack.pop()
            island.append(x)
            for e in x.link_edges:
                o = e.other_vert(x)
                if o not in seen:
                    seen.add(o)
                    stack.append(o)
        islands.append(island)
    big = max(len(i) for i in islands)
    bmesh.ops.delete(bm, geom=[v for i in islands if len(i) < big * 0.04 for v in i], context="VERTS")
    bm.to_mesh(low.data)
    bm.free()
    cur = sum(len(p.vertices) - 2 for p in low.data.polygons)
    m = low.modifiers.new("dec", "DECIMATE")
    m.ratio = min(1.0, max(250, int(tris * LOD_SCALE)) / max(1, cur))
    m.use_collapse_triangulate = True
    eow.apply_modifiers(low)
    for p in low.data.polygons:
        p.use_smooth = True
    print("sculpted", name, len(verts), "->", len(low.data.polygons))
    return low, high


def around(pts, pad):
    a = np.stack([J[p] if isinstance(p, str) else V(*p) for p in pts])
    return a.min(0) - pad, a.max(0) + pad


parts = {}
parts["head"] = sculpt("head", head_sdf, HC - V(0.125, 0.150, 0.285), HC + V(0.115, 0.205, 0.135), 0.0017,
                       lambda p: paint_skin(p, True), 12000)
for s in "LR":
    f, corners = hand_sdf(s)
    parts[f"hand_{s}"] = sculpt(f"hand_{s}", f, corners.min(0), corners.max(0), 0.0021, lambda p: paint_skin(p, False), 3200)
parts["jacket"] = sculpt("jacket", jacket_full, (-0.36, -0.20, 0.79), (0.36, 0.22, 1.52), 0.0048, paint_jacket, 9000)
parts["shirt"] = sculpt("shirt", shirt_sdf, (-0.23, -0.14, 0.91), (0.23, 0.19, 1.46), 0.0042, paint_shirt, 3500)
parts["trousers"] = sculpt("trousers", trousers_sdf, (-0.26, -0.17, 0.13), (0.26, 0.17, 1.0), 0.0048, paint_trousers, 6500)
parts["boots"] = sculpt("boots", boots_sdf, (-0.22, -0.23, -0.004), (0.25, 0.10, 0.23), 0.0034, paint_leather, 3600)
parts["belt"] = sculpt("belt", belt_sdf, (-0.19, -0.14, 0.93), (0.17, 0.14, 1.0), 0.0028, paint_belt, 1400)
parts["braces"] = sculpt("braces", braces_sdf, (-0.19, -0.15, 0.95), (0.19, 0.06, 1.44), 0.0028, paint_braces, 1600)


# ------------------------------------------------------------------ eyes, teeth, hair, tally tag
def sphere(name, c, r, seg=20):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2 + 2, radius=r)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = eow.link(bpy.data.objects.new(name, me))
    me.transform(Matrix.Translation(Vector(c)))
    for p in me.polygons:
        p.use_smooth = True
    return ob


def flat(name, hexcol, rough, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = eow.srgb(hexcol)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m


def with_mat(ob, m):
    ob.data.materials.append(m)
    return ob


sclera, iris, pupil = flat("M_Townie_Sclera", "685d55", 0.18), flat("M_Townie_Iris", "8f9a94", 0.1), flat("M_Townie_Pupil", "14100f", 0.08)
eyes = []
for i, (ex, ey, ez) in enumerate(EYES):
    r = 0.0112
    c = H(ex, ey - 0.0005, ez)
    look = HR @ V(0.06 if i else -0.02, -1.0, -0.16)                      # slightly unfocused gaze
    look /= np.linalg.norm(look)
    eyes.append(with_mat(sphere(f"eye{i}", c, r), sclera))
    eyes.append(with_mat(sphere(f"iris{i}", tuple(V(*c) + look * r * 0.87), 0.0036, 16), iris))
    eyes.append(with_mat(sphere(f"pupil{i}", tuple(V(*c) + look * (r * 0.87 + 0.0030)), 0.0012, 10), pupil))

tooth = flat("M_Townie_Teeth", "6d5a38", 0.4)
gum = flat("M_Townie_Gum", "4a1d1e", 0.4)


def box_teeth(name, upper):
    obs = []
    z = -0.0535 if upper else -0.0800
    for i in range(10):
        if (upper and i == 6) or (not upper and i in (2, 7)):
            continue                                                       # missing teeth
        t = -1 + 2 * (i + 0.5) / 10
        x, y = t * 0.0160, -0.0760 + 0.015 * t * t + (0.0 if upper else 0.0040)
        hgt = 0.0030 + 0.0014 * float(rng.random())
        o = sphere(f"{name}{i}", (0, 0, 0), 1.0, 10)
        M = Matrix.Translation(Vector(H(x, y, z + (-1 if upper else 1) * hgt * 0.5))) @ \
            Matrix([list(map(float, r)) + [0] for r in HR] + [[0, 0, 0, 1]]) @ \
            Matrix.Rotation(float(rng.normal(0, 0.10)), 4, "Y") @ Matrix.Diagonal((0.0019, 0.0022, hgt, 1))
        o.data.transform(M)
        obs.append(with_mat(o, tooth))
    arc = chain([H(t * 0.022, -0.0725 + 0.017 * t * t + (0 if upper else 0.0040), z + (0.003 if upper else -0.003)) for t in (-1, -0.5, 0, 0.5, 1)],
                [0.0036] * 5)
    pts = np.stack([V(*H(x, y, z)) for x in (-0.03, 0.03) for y in (-0.095, -0.05) for z_ in (0,)])
    v, q = sdf.surface_nets(arc, pts.min(0) - 0.012, pts.max(0) + 0.012, 0.0022)
    g = make_mesh(name + "_gum", v, q)
    obs.append(with_mat(g, gum))
    return eow.join(obs, name)


teeth_up, teeth_low = box_teeth("teeth_upper", True), box_teeth("teeth_lower", False)
tongue = sphere("tongue", (0, 0, 0), 1.0, 20)
tongue.data.transform(Matrix.Translation(Vector(H(0.002, -0.061, -0.0785))) @ Matrix.Diagonal((0.0125, 0.020, 0.0042, 1)))
with_mat(tongue, flat("M_Townie_Tongue", "522a2a", 0.38))
teeth_low = eow.join([teeth_low, tongue], "teeth_lower")


def lid(name, ex, ey, ez, upper, droop):
    """Eyelid as a shell around the eyeball, with an almond margin. Painted like the face, so it blends."""
    centre = V(*H(ex, ey - 0.0005, ez))
    out_sign = 1 if ex > 0 else -1
    n_az, n_el = 28, 10
    verts = []
    for j in range(n_el + 1):
        k = j / n_el
        for i in range(n_az + 1):
            az = math.radians(-84 + 168 * i / n_az)
            open_ = max(0.0, 1 - (math.degrees(az) / 58) ** 2)
            cant = -4 + 3.0 * out_sign * math.degrees(az) / 58
            if upper:
                edge = cant + (13 - droop) * open_ ** 0.7
                el = math.radians(edge + (68 - edge) * max(0.0, (k - 0.12) / 0.88))
            else:
                edge = cant - 23 * open_ ** 0.8
                el = math.radians(edge + (-62 - edge) * max(0.0, (k - 0.12) / 0.88))
            fold = 0.0009 * math.sin(math.pi * min(1, k * 2.1)) if upper else 0.0005 * math.sin(math.pi * min(1, k * 2))
            r = 0.0114 if k == 0 else 0.0112 + (0.0017 if upper else 0.0013) + fold - 0.0022 * max(0.0, (k - 0.7) / 0.3)
            d = V(math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))
            verts.append(centre + HR @ (d * r))
    verts = np.stack(verts)
    faces = []
    for j in range(n_el):
        for i in range(n_az):
            a = j * (n_az + 1) + i
            q = (a, a + 1, a + n_az + 2, a + n_az + 1)
            faces.append(q if upper else q[::-1])
    col, rough, metal = paint_skin(verts, True)
    margin = np.zeros(len(verts)); margin[:n_az + 1] = 1.0; margin[n_az + 1:2 * (n_az + 1)] = 0.45
    col = mixc(col, rgb("2f1b1c"), margin)
    lids_shade = np.zeros(len(verts)) + (0.16 if upper else 0.08)
    col = mixc(col, rgb("5a3a3c"), lids_shade)
    low = make_mesh(name, verts, np.array(faces))
    high = make_mesh(name + "_high", verts, np.array(faces), col, rough, metal)
    parts[name] = (low, high)


for s_, idx in (("R", 0), ("L", 1)):
    ex, ey, ez = EYES[idx]
    lid(f"lidU_{s_}", ex, ey, ez, True, 2.5 if s_ == "R" else 0.0)
    lid(f"lidD_{s_}", ex, ey, ez, False, 0.0)

# thinning, lank hair: tapered ribbons seeded on the skull, falling under gravity
hair_mats = [flat("M_Townie_Hair", "3f352c", 0.6), flat("M_Townie_HairGrey", "7a7167", 0.55)]


def skull_point(theta, phi, inflate=1.02):
    l = V(math.sin(phi) * math.sin(theta) * 0.073, math.sin(phi) * math.cos(theta) * 0.092, math.cos(phi) * 0.083) * inflate
    return V(0, 0.008, 0.022) + l


def sdf_grad(p, e=0.0012):
    g = np.stack([head_sdf(p + V(*o)) - head_sdf(p - V(*o)) for o in ((e, 0, 0), (0, e, 0), (0, 0, e))], 1)
    return g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)


seeds, lengths = [], []
target_n = 1100 if QUICK else 1900
while len(seeds) < target_n:
    theta = float(rng.uniform(-math.pi, math.pi))        # 0 = back of head
    phi = math.acos(float(rng.uniform(-0.45, 1.0)))
    start = skull_point(theta, phi, 1.02)
    frontness = -start[1]
    if start[2] < -0.012 + max(0, frontness) * 1.3 or (frontness > 0.040 and start[2] < 0.078) or (frontness > 0.010 and start[2] > 0.045):
        continue                                          # face / receding hairline
    if start[2] > 0.080 and float(rng.random()) < 0.80:
        continue                                          # thin crown
    if abs(abs(theta) - math.pi / 2) < 0.35 and start[2] < 0.022:
        continue                                          # around ears
    seeds.append(start)
    lank = start[1] > 0.0 and start[2] < 0.075          # longer, hanging hair at sides and back
    lengths.append(float(rng.uniform(0.045, 0.090) if lank else rng.uniform(0.016, 0.040)))
SEG = 4
pos = np.array([H(*q) for q in seeds], np.float32)
step = np.array(lengths, np.float32)[:, None] / SEG
flow = np.array([HR @ V(0.0, 0.35, -0.85) for _ in seeds], np.float32) + rng.normal(0, 0.12, (len(seeds), 3)).astype(np.float32)
pts_all, nrm_all = [], []
for k in range(SEG + 1):
    n = sdf_grad(pos)
    pos = pos - n * (head_sdf(pos)[:, None] - (0.0007 + 0.0016 * k / SEG))
    pts_all.append(pos.copy())
    nrm_all.append(n)
    t = flow - n * np.sum(flow * n, 1, keepdims=True)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    pos = pos + t * step
pts_all, nrm_all = np.stack(pts_all, 1), np.stack(nrm_all, 1)
hair = [[[], []], [[], []]]
for h in range(len(seeds)):
    w = float(rng.uniform(0.00030, 0.00058))
    verts, faces = hair[int(rng.random() < 0.3)]
    base_i = len(verts)
    for k in range(SEG + 1):
        tan = pts_all[h, min(k + 1, SEG)] - pts_all[h, max(k - 1, 0)]
        side = np.cross(tan, nrm_all[h, k])
        side /= max(np.linalg.norm(side), 1e-9)
        half = w * (1 - k / (SEG + 0.7))
        verts += [tuple((pts_all[h, k] - side * half).tolist()), tuple((pts_all[h, k] + side * half).tolist())]
    for k in range(SEG):
        a = base_i + 2 * k
        faces.append((a, a + 1, a + 3, a + 2))
hair_obs = []
for i in range(2):
    ob = eow.mesh_object(f"hair{i}", hair[i][0], hair[i][1])
    for p in ob.data.polygons:
        p.use_smooth = True
    hair_mats[i].use_backface_culling = False
    hair_obs.append(with_mat(ob, hair_mats[i]))
# brows
brow_v, brow_f = [], []
for s in (-1, 1):
    for i in range(70):
        t = float(rng.random())
        p0 = V(s * (0.012 + t * 0.034), -0.0945 + t * t * 0.014, 0.027 + math.sin(t * 2.6) * 0.005 + float(rng.normal(0, 0.0014)))
        p1 = p0 + V(s * 0.007, -0.0006, float(rng.normal(-0.001, 0.002)))
        a = len(brow_v)
        brow_v += [H(*(p0 + V(0, 0, 0.0004))), H(*(p0 - V(0, 0, 0.0004))), H(*p1)]
        brow_f.append((a, a + 1, a + 2))
hair_obs.append(with_mat(eow.mesh_object("brows", brow_v, brow_f), hair_mats[0]))

# brass mine tally tag on a cord: every townsman who went below carried one
tag_m, cord_m = flat("M_Townie_TallyBrass", "a5813f", 0.34, 1.0), flat("M_Townie_Cord", "1c1712", 0.8)
chest_front = lambda x, z: float(min(y for y in np.linspace(-0.2, 0.05, 251) if shirt_sdf(V(x, y, z)[None])[0] < 0))
tz = 1.245
ty = chest_front(0.006, tz) - 0.012
tag = sphere("tag", (0, 0, 0), 1.0, 28)
tag.data.transform(Matrix.Translation((0.006, ty, tz)) @ Matrix.Diagonal((0.017, 0.0022, 0.017, 1)))
with_mat(tag, tag_m)
cu = bpy.data.curves.new("num", "FONT")
cu.body, cu.size, cu.align_x, cu.align_y = "117", 0.015, "CENTER", "CENTER"
num = eow.link(bpy.data.objects.new("num", cu))
num.rotation_euler = (math.radians(90), 0, 0)
num.location = (0.006, ty - 0.0027, tz - 0.001)
eow.select_only([num])
bpy.ops.object.convert(target="MESH")
num = bpy.context.object
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
num.data.materials.clear()
num.data.materials.append(cord_m)
cords = []
for s in (-1, 1):
    pts = [(0.006 + s * 0.008, ty, tz + 0.014)]
    for x, z in ((0.006 + s * 0.028, 1.31), (0.006 + s * 0.048, 1.375)):
        pts.append((x, chest_front(x, z) - 0.005, z))
    pts.append(tuple(J["neck"] + V(s * 0.052, -0.005, -0.012)))
    v, q = sdf.surface_nets(chain(pts, [0.0022] * 4, 0.001), np.array(pts).min(0) - 0.006, np.array(pts).max(0) + 0.006, 0.0018)
    cords.append(with_mat(make_mesh(f"cord{s}", v, q), cord_m))
tag_ob = eow.join([tag, num] + cords, "tally_tag")


# ------------------------------------------------------------------ bake high -> low
def bake_group(names, prefix, size):
    if QUICK:
        size //= 4
    scene = bpy.context.scene
    lows = [parts[n][0] for n in names]
    eow.unwrap(lows, margin=0.004)

    def img(tag, data):
        im = bpy.data.images.new(f"T_{prefix}_{tag}", size, size, alpha=False)
        if data:
            im.colorspace_settings.name = "Non-Color"
        return im
    images = {"BaseColor": img("BaseColor", False), "ORM": img("ORM", True), "Normal": img("Normal", True)}
    ao = img("AO", True)
    target = bpy.data.materials.new(f"bake_{prefix}")
    target.use_nodes = True
    node = target.node_tree.nodes.new("ShaderNodeTexImage")
    target.node_tree.nodes.active = node
    for l in lows:
        l.data.materials.clear()
        l.data.materials.append(target)

    def source(kind, bump, bscale):
        m = bpy.data.materials.new("src")
        m.use_nodes = True
        nt = m.node_tree
        b = nt.nodes["Principled BSDF"]
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        if kind == "Normal":
            tc = nt.nodes.new("ShaderNodeTexCoord")
            nz = nt.nodes.new("ShaderNodeTexNoise")
            nz.inputs["Scale"].default_value = bscale
            bp = nt.nodes.new("ShaderNodeBump")
            bp.inputs["Distance"].default_value = bump
            nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
            nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
            nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
        else:
            at = nt.nodes.new("ShaderNodeAttribute")
            at.attribute_name = "col" if kind == "BaseColor" else "rm"
            em = nt.nodes.new("ShaderNodeEmission")
            if kind == "BaseColor":
                nt.links.new(at.outputs["Color"], em.inputs["Color"])
            else:       # ORM layout: G = roughness, B = metallic
                sep = nt.nodes.new("ShaderNodeSeparateColor")
                com = nt.nodes.new("ShaderNodeCombineColor")
                nt.links.new(at.outputs["Color"], sep.inputs[0])
                nt.links.new(sep.outputs[0], com.inputs[1])
                nt.links.new(sep.outputs[1], com.inputs[2])
                nt.links.new(com.outputs[0], em.inputs["Color"])
            nt.links.new(em.outputs[0], out.inputs["Surface"])
        return m

    detail = {"head": (0.00035, 650), "hand_L": (0.0004, 500), "hand_R": (0.0004, 500), "boots": (0.0006, 380),
              "belt": (0.0005, 500)}
    scene.cycles.samples = 4
    for kind, image in images.items():
        node.image = image
        for i, n in enumerate(names):
            low, high = parts[n]
            high.data.materials.clear()
            high.data.materials.append(source(kind, *detail.get(n, (0.00045, 900))))
            eow.select_only([low])
            high.select_set(True)
            bpy.ops.object.bake(type="NORMAL" if kind == "Normal" else "EMIT", use_selected_to_active=True,
                                cage_extrusion=0.009 if prefix == "Townie_Cloth" else 0.004,
                                max_ray_distance=0.024 if prefix == "Townie_Cloth" else 0.012, margin=8, use_clear=(i == 0))
    for n in parts:
        parts[n][1].hide_render = True
    node.image = ao
    scene.cycles.samples = 24
    if not scene.world:
        scene.world = bpy.data.worlds.new("w")
    scene.world.light_settings.distance = 0.12
    for i, l in enumerate(lows):
        eow.select_only([l])
        bpy.ops.object.bake(type="AO", margin=8, use_clear=(i == 0))
    for n in parts:
        parts[n][1].hide_render = False
    orm = np.empty(size * size * 4, np.float32)
    occ = orm.copy()
    images["ORM"].pixels.foreach_get(orm)
    ao.pixels.foreach_get(occ)
    orm[0::4] = occ[0::4] * 0.7 + 0.3
    images["ORM"].pixels.foreach_set(orm)
    bpy.data.images.remove(ao)
    eow.save_maps(images, prefix, os.path.join(ASSET, "textures"))

    m = bpy.data.materials.new(f"M_{prefix}")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tex = {}
    for tag, im in images.items():
        tex[tag] = nt.nodes.new("ShaderNodeTexImage")
        tex[tag].image = im
    nt.links.new(tex["BaseColor"].outputs["Color"], b.inputs["Base Color"])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tex["ORM"].outputs["Color"], sep.inputs[0])
    nt.links.new(sep.outputs[1], b.inputs["Roughness"])
    nt.links.new(sep.outputs[2], b.inputs["Metallic"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tex["Normal"].outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs[0], b.inputs["Normal"])
    group = bpy.data.node_groups.get("glTF Material Output")
    if not group:
        group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    gn = nt.nodes.new("ShaderNodeGroup")
    gn.node_tree = group
    nt.links.new(sep.outputs[0], gn.inputs["Occlusion"])
    for l in lows:
        l.data.materials.clear()
        l.data.materials.append(m)


bake_group(["head", "hand_L", "hand_R", "lidU_R", "lidD_R", "lidU_L", "lidD_L"], "Townie_Skin", 2048)
bake_group(["jacket", "shirt", "trousers", "boots", "belt", "braces"], "Townie_Cloth", 2048)
for low, high in parts.values():
    bpy.data.objects.remove(high)

# ------------------------------------------------------------------ rig
arm_data = bpy.data.armatures.new("TownieRig")
rig = eow.link(bpy.data.objects.new("TownieRig", arm_data))
eow.select_only([rig])
bpy.ops.object.mode_set(mode="EDIT")
BONES = [("Root", None, (0, 0, 0), (0, 0, 0.12)), ("Pelvis", "Root", "pelvis", "spine"), ("Spine", "Pelvis", "spine", "chest"),
         ("Chest", "Spine", "chest", "neck"), ("Neck", "Chest", "neck", "head"), ("Head", "Neck", "head", "crown"),
         ("Jaw", "Head", "jaw", H(0, -0.072, -0.095))]
for s in "LR":
    BONES += [(f"Shoulder.{s}", "Chest", f"clav_{s}", f"sh_{s}"), (f"UpperArm.{s}", f"Shoulder.{s}", f"sh_{s}", f"el_{s}"),
              (f"Forearm.{s}", f"UpperArm.{s}", f"el_{s}", f"wr_{s}"), (f"Hand.{s}", f"Forearm.{s}", f"wr_{s}", f"tip_{s}"),
              (f"Thigh.{s}", "Pelvis", f"hip_{s}", f"kn_{s}"), (f"Shin.{s}", f"Thigh.{s}", f"kn_{s}", f"an_{s}"),
              (f"Foot.{s}", f"Shin.{s}", f"an_{s}", f"toe_{s}")]
for s_, idx in (("R", 0), ("L", 1)):
    ex, ey, ez = EYES[idx]
    c_ = H(ex, ey - 0.0005, ez)
    BONES += [(f"Eye.{s_}", "Head", c_, tuple(V(*c_) + HR @ V(0, -0.016, 0))),
              (f"Lid.{s_}", "Head", c_, tuple(V(*c_) + HR @ V(0, -0.014, 0.008)))]
ends = {}
for name, parent, a, b in BONES:
    eb = arm_data.edit_bones.new(name)
    a = J[a] if isinstance(a, str) else V(*a)
    b = J[b] if isinstance(b, str) else V(*b)
    eb.head, eb.tail = Vector(a.tolist()), Vector(b.tolist())
    ends[name] = (a, b)
    if parent:
        eb.parent = arm_data.edit_bones[parent]
bpy.ops.object.mode_set(mode="OBJECT")


def verts_of(ob):
    co = np.empty(len(ob.data.vertices) * 3, np.float32)
    ob.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def skin(ob, weights):
    """weights: {bone: (N,) array}; keeps the four strongest and normalises."""
    names = list(weights)
    W = np.stack([weights[n] for n in names], 1)
    if W.shape[1] > 4:
        cut = -np.sort(-W, axis=1)[:, 3:4]
        W = np.where(W >= cut, W, 0)
    W = W / np.maximum(W.sum(1, keepdims=True), 1e-9)
    for j, n in enumerate(names):
        g = ob.vertex_groups.get(n) or ob.vertex_groups.new(name=n)
        for i in np.nonzero(W[:, j] > 0.004)[0]:
            g.add([int(i)], float(W[i, j]), "REPLACE")
    ob.parent = rig
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = rig


def seg_weights(p, bones, sigma=0.028, allow=None):
    D = np.stack([capsule(tuple(ends[b][0]), tuple(ends[b][1]), 0)(p) for b in bones], 1)
    if allow is not None:
        D = np.where(allow, D, 10.0)
    W = np.exp(-(D - D.min(1, keepdims=True)) / sigma)
    return {b: W[:, i] for i, b in enumerate(bones)}


def rigid(ob, bone):
    skin(ob, {bone: np.ones(len(ob.data.vertices), np.float32)})


def smooth_weights(ob, W, iters=10):
    """Laplacian smoothing over mesh edges: removes creases at armpit and shoulder."""
    e = np.empty(len(ob.data.edges) * 2, np.int32)
    ob.data.edges.foreach_get("vertices", e)
    e = e.reshape(-1, 2)
    a = np.concatenate([e[:, 0], e[:, 1]])
    b = np.concatenate([e[:, 1], e[:, 0]])
    deg = np.maximum(np.bincount(a, minlength=len(W)), 1)[:, None]
    for _ in range(iters):
        acc = np.stack([np.bincount(a, weights=W[b, j], minlength=len(W)) for j in range(W.shape[1])], 1)
        W = 0.45 * W + 0.55 * acc / deg
    return W


def upper_body(ob):
    p = verts_of(ob)
    tz_ = torso(p)
    da = {s: arms[s](p) for s in "LR"}
    bones = ["Pelvis", "Spine", "Chest", "Neck", "Shoulder.L", "UpperArm.L", "Forearm.L", "Shoulder.R", "UpperArm.R", "Forearm.R"]
    tw = seg_weights(p, ["Pelvis", "Spine", "Chest"], 0.04)
    tnorm = np.maximum(sum(tw.values()), 1e-9)
    out = {b: np.zeros(len(p), np.float32) for b in bones}
    # how much each vertex belongs to an arm (soft at the armpit and shoulder)
    total_arm = 0
    for s in "LR":
        amount = 1 / (1 + np.exp((da[s] - tz_ + 0.004) / 0.012))
        amount = amount * ramp(np.abs(p[:, 0]), 0.085, 0.15)
        aw = seg_weights(p, [f"Shoulder.{s}", f"UpperArm.{s}", f"Forearm.{s}"], 0.022)
        an = np.maximum(sum(aw.values()), 1e-9)
        for b, w in aw.items():
            out[b] += amount * w / an
        total_arm = total_arm + amount
    rest = np.clip(1 - total_arm, 0, 1)
    for b, w in tw.items():
        out[b] += rest * w / tnorm
    W = smooth_weights(ob, np.stack([out[b] for b in bones], 1))
    skin(ob, {b: W[:, i].astype(np.float32) for i, b in enumerate(bones)})


def lower_body(ob, cloth=True):
    p = verts_of(ob)
    out = {}
    side = ramp(p[:, 0] - J["pelvis"][0], -0.035, 0.035)
    hipness = ramp(p[:, 2], 0.81, 0.93)
    out["Pelvis"] = hipness.copy()
    for s, amt in (("L", side), ("R", 1 - side)):
        knee = ramp(p[:, 2], J[f"kn_{s}"][2] - 0.055, J[f"kn_{s}"][2] + 0.055)
        out[f"Thigh.{s}"] = (1 - hipness) * amt * knee
        out[f"Shin.{s}"] = (1 - hipness) * amt * (1 - knee)
    skin(ob, out)


head_ob = parts["head"][0]
p = verts_of(head_ob)
local = (p - HC) @ HR
jawness = ramp(-local[:, 2], 0.052, 0.066) * ramp(-local[:, 1], 0.010, 0.040) * ramp(local[:, 2], -0.125, -0.108)
headness = ramp(p[:, 2] - (HC[2] - 0.085) + local[:, 1] * 0.0, -0.035, 0.025)
headness = np.maximum(headness, (np.linalg.norm(local, axis=1) < 0.112).astype(np.float32))
low_neck = ramp(J["neck"][2] - p[:, 2], -0.030, 0.015)
skin(head_ob, {"Head": headness * (1 - jawness), "Jaw": headness * jawness,
               "Neck": (1 - headness) * (1 - low_neck) + 1e-4, "Chest": (1 - headness) * low_neck})
for s in "LR":
    ob = parts[f"hand_{s}"][0]
    p = verts_of(ob)
    axis = J[f"tip_{s}"] - J[f"wr_{s}"]
    axis /= np.linalg.norm(axis)
    h_ = ramp((p - J[f"wr_{s}"]) @ axis, -0.015, 0.015)
    skin(ob, {f"Hand.{s}": h_, f"Forearm.{s}": 1 - h_})
for n in ("jacket", "shirt", "braces"):
    upper_body(parts[n][0])
for n in ("trousers", "belt"):
    lower_body(parts[n][0])
boots = parts["boots"][0]
p = verts_of(boots)
w = {}
for s, mask in (("L", p[:, 0] > J["pelvis"][0]), ("R", p[:, 0] <= J["pelvis"][0])):
    up = ramp(p[:, 2], 0.09, 0.16)
    w[f"Foot.{s}"] = mask * (1 - up)
    w[f"Shin.{s}"] = mask * up
skin(boots, w)

# eyes list is [sclera, iris, pupil] for EYES[0] (his right) then EYES[1] (his left)
eye_obs = [eow.join(eyes[:3], "eye_R"), eow.join(eyes[3:], "eye_L")]
hair_ob = eow.join(hair_obs, "hair")
for ob, b in ((eye_obs[0], "Eye.R"), (eye_obs[1], "Eye.L")):
    eow.select_only([ob])
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    rigid(ob, b)
for s_ in "LR":
    rigid(parts[f"lidU_{s_}"][0], f"Lid.{s_}")
    rigid(parts[f"lidD_{s_}"][0], "Head")
for ob, b in ((hair_ob, "Head"), (teeth_up, "Head"), (teeth_low, "Jaw"), (tag_ob, "Chest")):
    eow.select_only([ob])
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    rigid(ob, b)

meshes = [parts[n][0] for n in parts] + eye_obs + [hair_ob, teeth_up, teeth_low, tag_ob]
sys.path.insert(0, HERE)
import townie_clips
clips = townie_clips.author(rig, meshes)

for pb in rig.pose.bones:
    pb.rotation_quaternion = Quaternion()
    pb.location = (0, 0, 0)
rig.animation_data.action = None
for tr in rig.animation_data.nla_tracks:
    tr.mute = True
bpy.context.view_layer.update()
if os.environ.get("EOW_GAME_LOD") == "1":
    # Merge the 19 skinned meshes into 3 draw calls (cloth, skin, details) — preserves every bone weight & clip!
    def merge_skinned(obs, name):
        obs = [o for o in obs if o and o.name in bpy.data.objects]
        if len(obs) <= 1:
            if obs: obs[0].name = name
            return obs[0] if obs else None
        eow.select_only(obs)
        bpy.ops.object.join()
        out = bpy.context.view_layer.objects.active
        out.name = name
        out.data.name = name
        return out
    cloth_ob = merge_skinned([parts[n][0] for n in ("jacket", "shirt", "trousers", "boots", "belt", "braces")], "townie_cloth")
    skin_ob = merge_skinned([parts[n][0] for n in ("head", "hand_L", "hand_R", "lidU_L", "lidU_R", "lidD_L", "lidD_R")], "townie_skin")
    detail_ob = merge_skinned(eye_obs + [hair_ob, teeth_up, teeth_low, tag_ob], "townie_details")
    if detail_ob:
        # Teeth + hair ribbons alone were 20k tris; decimate gently while keeping bone weights intact
        dm = detail_ob.modifiers.new("detail_lod", "DECIMATE")
        dm.ratio = 0.22
        dm.use_collapse_triangulate = True
        eow.select_only([detail_ob])
        bpy.ops.object.modifier_apply(modifier="detail_lod")
    meshes = [o for o in (cloth_ob, skin_ob, detail_ob) if o]
    bpy.context.view_layer.update()
eow.export_glb(os.path.join(ASSET, "hollowed_townie.glb"), animations=True)
eow.save_blend(os.path.join(ASSET, "hollowed_townie.blend"))
st = eow.stats(meshes)
z = np.concatenate([verts_of(m)[:, 2] for m in meshes])
st.update(height_m=round(float(z.max() - z.min()), 3), bones=len(BONES), clips=clips)
eow.write_json(os.path.join(ASSET, "hollowed_townie.stats.json"), st)
print("STATS", st)

# ------------------------------------------------------------------ previews
if os.environ.get("EOW_NORENDER") != "1":
    cam = eow.studio(0.62, (0, 0, 0.9))
    out = os.path.join(ASSET, "previews")
    wanted = os.environ.get("EOW_VIEWS")
    full = dict(center=(0, -0.03, 0.85), dist=5.15, lens=100, res=(800, 1100))
    views = {
        "front": dict(direction=(0, -1, 0.04), **full),
        "side": dict(direction=(1, 0, 0.02), **full),
        "back": dict(direction=(0.25, 1, 0.08), **full),
        "hero": dict(direction=(-0.55, -1, 0.10), **full),
        "face": dict(direction=(0.12, -1, -0.02), center=tuple(HC + V(0, 0, -0.02)), dist=0.95, lens=100, res=(1000, 1000)),
        "face34": dict(direction=(-0.7, -1, 0.05), center=tuple(HC + V(0, 0, -0.02)), dist=0.95, lens=100, res=(1000, 1000)),
        "hand": dict(direction=(1, -0.55, 0.1), center=tuple(J["wr_L"] + V(0, -0.01, -0.07)), dist=0.8, lens=100, res=(800, 800)),
    }
    for name, v in views.items():
        if not wanted or name in wanted.split(","):
            eow.shot(cam, os.path.join(out, "blender_" + name + ".png"), samples=40, **v)
