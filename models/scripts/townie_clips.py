"""Animation clips for the Hollowed Townie (A0.1).

Upper body: poses are armature-space rotations (degrees) relative to the parent:
  +X tips FORWARD/DOWN (head, torso, eyes; closes an upper lid); for a hanging limb -X swings it forward.
  +Y rolls toward the character's left.   +Z turns toward the character's left.
Legs: every clip except Death is solved with two-bone IK from ankle targets, so planted feet do not skate.
  Targets are offsets from the rest ankle in armature space (metres): forward is -Y.
Locomotion clips are in place; a planted foot moves backward at exactly `speed` m/s.
Timing follows the game's constants (windup 0.6 s, strike 0.14 s, recover 1.2 s,
hurt 0.35 s, collapse 1.0 s, recognise 0.6 s).
"""
import math
import numpy as np
import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

FPS = 30


def q_local(pb, deg):
    rest = pb.bone.matrix_local.to_quaternion()
    world = Euler([math.radians(a) for a in deg], "XYZ").to_quaternion()
    return rest.inverted() @ world @ rest


def S(t, period, phase=0.0):
    return math.sin(2 * math.pi * (t / period + phase))


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def pulse(t, centre, width):
    return math.exp(-((t - centre) / width) ** 2)


def blink(t, at, down=0.07, up=0.16):
    """0..1 lid closure: shuts fast, reopens slowly."""
    if t < at or t > at + down + up:
        return 0.0
    return ease((t - at) / down) if t < at + down else 1 - ease((t - at - down) / up)


def keys(t, table):
    """Smoothly interpolate [(time, {name: tuple})] at t."""
    if t <= table[0][0]:
        return dict(table[0][1])
    for (t0, a), (t1, b) in zip(table, table[1:]):
        if t <= t1:
            k = ease((t - t0) / (t1 - t0))
            out = {}
            for n in set(a) | set(b):
                va = a.get(n, (0,) * len(b.get(n, (0, 0, 0))))
                vb = b.get(n, (0,) * len(va))
                out[n] = tuple(x + (y - x) * k for x, y in zip(va, vb))
            return out
    return dict(table[-1][1])


def add(*poses):
    out = {}
    for p in poses:
        for n, v in p.items():
            out[n] = tuple(a + b for a, b in zip(out.get(n, (0,) * len(v)), v))
    return out


# Each clip returns (bone rotations, pelvis offset (x,y,z), {"L": (dx,dy,dz,toe_down_deg), "R": ...})
PLANTED = {"L": (0, 0, 0, 0), "R": (0, 0, 0, 0)}


def idle(t):
    T = 4.0
    b = S(t, T / 2)
    sway = S(t, T)
    twitch = pulse(t, 2.65, 0.07)
    shut_l = max(blink(t, 1.20, 0.10, 0.30), blink(t, 3.30))
    shut_r = max(blink(t, 1.32, 0.14, 0.38), blink(t, 3.34))      # the right lid lags
    bones = {"Spine": (1.0 * b, 1.6 * sway, 0), "Chest": (1.6 * b, 0, 0), "Pelvis": (0, 2.2 * sway, 0),
             "Neck": (1.5 * S(t, T, .2), 0, 0),
             "Head": (2.0 * S(t, T, .35), -2.0 * sway + 4 * S(t, T, .1) + 9 * twitch, 5 * S(t, T, .6) - 7 * twitch),
             "Jaw": (2 + 2.5 * S(t, T / 2, .3), 0, 0), "Shoulder.L": (0, -1.5 * b, 0), "Shoulder.R": (0, 1.0 * b, 0),
             "UpperArm.L": (1.5 * S(t, T, .15), -1.5 * sway, 0), "UpperArm.R": (2.0 * S(t, T, .4), -1.5 * sway, 0),
             "Hand.R": (-14 * twitch, 0, 0), "Forearm.L": (-2 + 1.5 * S(t, T, .5), 0, 0),
             "Eye.L": (3 * S(t, T, .7), 0, 7 * ease((t - 0.6) / 0.12) - 12 * ease((t - 2.5) / 0.08) + 5 * ease((t - 3.5) / 0.2)),
             "Eye.R": (3 * S(t, T, .7), 0, 5 * ease((t - 0.62) / 0.12) - 9 * ease((t - 2.52) / 0.08) + 4 * ease((t - 3.5) / 0.2)),
             "Lid.L": (20 * shut_l, 0, 0), "Lid.R": (3 + 17 * shut_r, 0, 0)}
    return bones, (0.024 * sway, 0, -0.018 - 0.006 * abs(sway)), PLANTED


def gait(u, speed, period, duty, lift, toe_off, heel):
    """One foot. u in [0,1) from its own heel strike. Returns (dy, dz, toe_down)."""
    half = speed * period * duty / 2
    if u < duty:                                             # stance: constant velocity backward
        k = u / duty
        roll = -heel * (1 - ease(k / 0.18)) + toe_off * ease((k - 0.75) / 0.25)
        return -half + 2 * half * k, 0.035 * ease((k - 0.75) / 0.25) * (toe_off / 40), roll
    k = (u - duty) / (1 - duty)
    m = 2 * half * (1 - duty) / duty                          # match stance velocity at both ends
    h00, h10, h01, h11 = 2*k**3 - 3*k**2 + 1, k**3 - 2*k**2 + k, -2*k**3 + 3*k**2, k**3 - k**2
    y = h00 * half + h10 * m + h01 * -half + h11 * m
    z = lift * math.sin(math.pi * k) ** 1.3 + 0.035 * (toe_off / 40) * (1 - ease(k / 0.35))
    return y, z, toe_off * (1 - ease(k / 0.45)) - heel * ease((k - 0.55) / 0.45)


def shamble(t):
    T, v, duty = 1.0, 1.0, 0.58
    u = (t / T) % 1.0
    ly, lz, lp = gait(u, v, T, duty, 0.085, 26, 14)           # good leg: clears the ground
    ry, rz, rp = gait((u + 0.47) % 1.0, v, T, duty, 0.028, 16, 3)   # bad leg: stiff, barely lifts, late
    over_r = max(0.0, math.cos(2 * math.pi * (u + 0.47 - 0.29)))     # weight on the bad leg
    over_l = max(0.0, math.cos(2 * math.pi * (u - 0.29)))
    twist = S(u, 1.0, 0.25)
    bones = {"Pelvis": (3, 4.0 * over_l - 6.0 * over_r, 7 * twist), "Spine": (8 + 2 * S(u, 0.5), 5 * over_r - 2, -5 * twist),
             "Chest": (7, 4 * over_r - 2 * over_l, -5 * twist), "Neck": (4, 0, 2 * twist),
             "Head": (-11 + 4 * S(u, 0.5, .35), 7 - 5 * over_r, 3 * twist), "Jaw": (6 + 3 * S(u, 0.5, .5), 0, 0),
             "UpperArm.L": (-7 + 11 * S(u, 1, .55), -2, 0), "Forearm.L": (-8 - 6 * S(u, 1, .45), 0, 0),
             "UpperArm.R": (-9 - 8 * S(u, 1, .5), 3 + 4 * over_r, 0), "Forearm.R": (-4 - 6 * S(u, 1, .35), 0, 0),
             "Hand.L": (8 * S(u, 1, .35), 0, 0), "Hand.R": (8 * S(u, 1, .2), 0, 0), "Lid.R": (5, 0, 0)}
    pelvis = (0.034 * over_l - 0.030 * over_r, 0, -0.058 - 0.028 * over_r + 0.012 * over_l)
    return bones, pelvis, {"L": (0, ly, lz, lp), "R": (-0.015, ry, rz, rp)}


def pursue(t):
    T, v, duty = 22 / 30, 2.7, 0.33
    u = (t / T) % 1.0
    ly, lz, lp = gait(u, v, T, duty, 0.19, 38, 6)
    ry, rz, rp = gait((u + 0.5) % 1.0, v, T, duty, 0.10, 30, 0)
    twist = S(u, 1.0, 0.25)
    bob = math.cos(4 * math.pi * (u - 0.17))
    bones = {"Pelvis": (8, 3 * S(u, 1), 9 * twist), "Spine": (15, -3 * S(u, 1), -7 * twist), "Chest": (13, 0, -8 * twist),
             "Neck": (-9, 0, 3 * twist), "Head": (-24 - 3 * bob, 9, 4 * twist), "Jaw": (15 + 6 * S(u, 0.5), 0, 0),
             "UpperArm.L": (-26 + 30 * S(u, 1, .5), -8, 0), "Forearm.L": (-35 - 10 * S(u, 1, .4), 0, 0),
             "UpperArm.R": (-55 - 14 * S(u, 1, .0), 12, 0), "Forearm.R": (-28, 0, 0), "Hand.R": (-20, 0, 0),
             "Lid.L": (-7, 0, 0), "Lid.R": (-4, 0, 0)}
    return bones, (0.018 * S(u, 1), -0.02, -0.108 - 0.02 * bob), {"L": (0, ly, lz, lp), "R": (-0.01, ry, rz, rp)}


def stagger(t, start, dur, value, overshoot=0.0):
    k = ease((t - start) / dur)
    o = overshoot * pulse(t, start + dur, dur * 0.45)
    return tuple(v * (k + o) for v in value)


def detect(t):
    """Head-first recognition: eyes, lids, head, (freeze), neck, chest, hips, hands. 0.6 s."""
    bones = {
        "Eye.L": stagger(t, 0.02, 0.05, (-9, 0, 4)), "Eye.R": stagger(t, 0.03, 0.06, (-9, 0, 2)),
        "Lid.L": stagger(t, 0.05, 0.07, (-11, 0, 0)), "Lid.R": stagger(t, 0.09, 0.08, (-8, 0, 0)),
        "Head": stagger(t, 0.07, 0.11, (-13, -16, 3), 0.28),
        "Jaw": stagger(t, 0.20, 0.16, (6, 0, 0)),
        "Neck": stagger(t, 0.19, 0.14, (-4, -3, 0), 0.15),
        "Chest": stagger(t, 0.29, 0.17, (-9, 0, 0), 0.12), "Spine": stagger(t, 0.34, 0.18, (-4, 0, 0)),
        "Pelvis": stagger(t, 0.38, 0.18, (-2, 0, -4)),
        "Shoulder.L": stagger(t, 0.38, 0.14, (0, -11, 0)), "Shoulder.R": stagger(t, 0.40, 0.14, (0, 8, 0)),
        "UpperArm.R": stagger(t, 0.42, 0.18, (-12, 4, 0)), "Forearm.R": stagger(t, 0.44, 0.16, (-24, 0, 0)),
        "Forearm.L": stagger(t, 0.46, 0.14, (-12, 0, 0)),
        "Hand.L": stagger(t, 0.46, 0.14, (-20, 0, 0)), "Hand.R": stagger(t, 0.48, 0.12, (-18, 0, 0)),
    }
    k = ease((t - 0.34) / 0.22)
    step = ease((t - 0.36) / 0.20)
    feet = {"L": (0, -0.09 * step, 0.04 * math.sin(math.pi * step), 0), "R": (0, 0, 0, 0)}
    return bones, (0.015 * k, -0.035 * k, -0.018 - 0.012 * k), feet


def investigate(t):
    T = 3.2
    look = S(t, T)
    bones = {"Spine": (5 + 2 * S(t, T / 2), 0, 8 * S(t, T, -.09)), "Chest": (5, 0, 9 * S(t, T, -.06)), "Neck": (6, 0, 12 * S(t, T, -.01)),
             "Head": (-10 + 5 * S(t, T / 2, .2), 14 * S(t, T, .2), 22 * S(t, T, .03)), "Jaw": (4 + 4 * S(t, T / 4), 0, 0),
             "Eye.L": (0, 0, 14 * S(t, T, .13)), "Eye.R": (0, 0, 11 * S(t, T, .12)),         # eyes lead the head
             "Lid.L": (20 * blink(t, 1.55) - 4, 0, 0), "Lid.R": (20 * blink(t, 1.60) - 2, 0, 0),
             "Pelvis": (0, 3 * look, 3 * look), "Shoulder.L": (0, -4, 0),
             "UpperArm.R": (-14 - 6 * look, 3, 0), "Forearm.R": (-30 - 10 * S(t, T, .2), 0, 0), "Hand.R": (-10 * S(t, T / 2), 0, 0),
             "UpperArm.L": (-4 * look, 0, 0), "Forearm.L": (-9, 0, 0)}
    return bones, (0.030 * look, -0.012, -0.030), PLANTED


WINDUP = {"Pelvis": (-3, 0, -12), "Spine": (-6, -4, -18), "Chest": (-9, -6, -20), "Neck": (3, 0, 14), "Head": (-6, 9, 26), "Jaw": (16, 0, 0),
          "Shoulder.R": (0, 8, -10), "UpperArm.R": (-102, 14, -40), "Forearm.R": (-52, 0, 0), "Hand.R": (-30, 0, 0),
          "UpperArm.L": (-38, -8, 0), "Forearm.L": (-30, 0, 0), "Lid.L": (-9, 0, 0), "Lid.R": (-7, 0, 0),
          "_pelvis": (-0.035, 0.045, -0.045), "_L": (0, 0, 0, 0)}
STRIKE = {"Pelvis": (6, 0, 6), "Spine": (20, 3, 8), "Chest": (17, 5, 9), "Neck": (-9, 0, -6), "Head": (-19, -5, -12), "Jaw": (24, 0, 0),
          "Shoulder.R": (0, 2, 14), "UpperArm.R": (-82, -4, 8), "Forearm.R": (-12, 0, 0), "Hand.R": (20, 0, 0),
          "UpperArm.L": (22, -14, 0), "Forearm.L": (-24, 0, 0), "Lid.L": (-9, 0, 0), "Lid.R": (-7, 0, 0),
          "_pelvis": (0.03, -0.165, -0.10), "_L": (0.01, -0.33, 0, 0)}
FOLLOW = add(STRIKE, {"Spine": (8, 0, 5), "Chest": (5, 0, 4), "UpperArm.R": (34, 0, 6), "Head": (6, 0, 0)})
ATTACK = [(0.0, {}), (0.20, {k: tuple(v * 0.45 for v in p) for k, p in WINDUP.items()}), (0.56, WINDUP), (0.60, WINDUP),
          (0.74, STRIKE), (0.98, FOLLOW), (1.30, {**FOLLOW, "UpperArm.R": (-30, 0, 4)}), (1.94, {})]


def attack(t):
    pose = keys(t, ATTACK)
    pelvis = list(pose.pop("_pelvis", (0, 0, 0)))
    pelvis[2] -= 0.018
    fx, fy, fz, fp = pose.pop("_L", (0, 0, 0, 0))
    # the front foot leaves the ground for the lunge and again to recover
    lift = 0.07 * math.sin(math.pi * max(0.0, min(1.0, (t - 0.60) / 0.14))) \
        + 0.05 * math.sin(math.pi * max(0.0, min(1.0, (t - 1.30) / 0.55)))
    return pose, tuple(pelvis), {"L": (fx, fy, fz + lift, fp), "R": (0, 0, 0, 14 * ease((t - 0.6) / 0.14) * (1 - ease((t - 1.3) / 0.4)))}


HURT = [(0.0, {}),
        (0.08, {"Spine": (-12, 4, 10), "Chest": (-14, 5, 14), "Neck": (-10, 0, 0), "Head": (-22, -16, -18), "Jaw": (20, 0, 0),
                "Shoulder.L": (0, -14, -14), "UpperArm.L": (18, -24, 0), "Forearm.L": (-40, 0, 0), "UpperArm.R": (8, 14, 0),
                "Pelvis": (-5, 0, 6), "Lid.L": (20, 0, 0), "Lid.R": (20, 0, 0),
                "_pelvis": (-0.02, 0.06, -0.035), "_R": (0, 0.10, 0.04, 12)}),
        (0.16, {"Spine": (-7, 2, 6), "Chest": (-8, 3, 8), "Head": (-10, -9, -10), "Jaw": (12, 0, 0), "UpperArm.L": (10, -14, 0),
                "Forearm.L": (-25, 0, 0), "Lid.L": (12, 0, 0), "Lid.R": (16, 0, 0),
                "_pelvis": (-0.015, 0.05, -0.04), "_R": (0, 0.10, 0, 0)}),
        (0.35, {})]


def hurt(t):
    pose = keys(t, HURT)
    pelvis = list(pose.pop("_pelvis", (0, 0, 0)))
    pelvis[2] -= 0.018
    rx, ry, rz, rp = pose.pop("_R", (0, 0, 0, 0))
    rz += 0.045 * math.sin(math.pi * max(0.0, min(1.0, (t - 0.16) / 0.18)))     # lift the foot to bring it back
    return pose, tuple(pelvis), {"L": (0, 0, 0, 0), "R": (rx, ry, rz, rp)}


BUCKLE = {"Pelvis": (8, 5, 6), "Spine": (10, 6, 6), "Chest": (8, 8, 0), "Neck": (18, 0, 0), "Head": (22, 16, 6), "Jaw": (18, 0, 0),
          "Thigh.L": (-48, -4, 0), "Shin.L": (92, 0, 0), "Foot.L": (-24, 0, 0), "Thigh.R": (-24, 6, 0), "Shin.R": (66, 0, 0), "Foot.R": (-10, 0, 0),
          "UpperArm.L": (-14, -8, 0), "UpperArm.R": (-8, 12, 0), "Forearm.L": (-20, 0, 0), "Forearm.R": (-14, 0, 0), "Lid.L": (10, 0, 0), "Lid.R": (8, 0, 0)}
KNEES = add(BUCKLE, {"Pelvis": (14, 2, 0), "Spine": (10, 0, 0), "Thigh.L": (-6, 0, 0), "Shin.L": (16, 0, 0), "Thigh.R": (-18, 0, 0),
                     "Shin.R": (30, 0, 0), "UpperArm.L": (-34, -6, 0), "UpperArm.R": (-40, 6, 0)})
# face down: the whole body pitched forward about the pelvis, legs trailing
DOWN = {"Pelvis": (84, 6, 5), "Spine": (3, 3, 4), "Chest": (-1, 3, 0), "Neck": (-10, 0, 8), "Head": (-20, 8, 42), "Jaw": (20, 0, 0),
        "Thigh.L": (-4, -7, 0), "Shin.L": (20, 0, 0), "Foot.L": (58, 0, 0), "Thigh.R": (4, 9, 0), "Shin.R": (5, 0, 0), "Foot.R": (60, 0, 0),
        "Shoulder.L": (0, -8, 0), "UpperArm.L": (-142, -12, 0), "Forearm.L": (-22, 0, 0), "Hand.L": (10, 0, 0),
        "UpperArm.R": (2, 24, 0), "Forearm.R": (-6, 0, 0), "Lid.L": (12, 0, 0), "Lid.R": (7, 0, 0)}
DEATH = [(0.0, {}), (0.14, {"Head": (-18, 8, 0), "Chest": (-10, 0, 0), "Jaw": (16, 0, 0), "Shin.L": (10, 0, 0)}),
         (0.45, BUCKLE), (0.66, KNEES), (1.0, DOWN),
         (1.12, add(DOWN, {"Pelvis": (-4, 0, 0), "Head": (-5, 0, 0)})), (1.4, DOWN)]


def death(t):
    return keys(t, DEATH), None, None           # FK; grounded by the lowest vertex


# name: (seconds, loop, function, ground speed m/s)
CLIPS = {
    "Townie_Idle": (4.0, True, idle, 0.0),
    "Townie_Shamble": (1.0, True, shamble, 1.0),
    "Townie_Pursue": (22 / 30, True, pursue, 2.7),
    "Townie_Detect": (0.6, False, detect, 0.0),
    "Townie_Investigate": (3.2, True, investigate, 0.0),
    "Townie_Attack": (1.94, False, attack, 0.0),
    "Townie_Hurt": (0.35, False, hurt, 0.0),
    "Townie_Death": (1.4, False, death, 0.0),
}


def lowest(meshes):
    dg = bpy.context.evaluated_depsgraph_get()
    low = 1e9
    for m in meshes:
        ev = m.evaluated_get(dg)
        me = ev.to_mesh()
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        low = min(low, float(co[2::3].min()))
        ev.to_mesh_clear()
    return low


def aim(pb, direction):
    """Point a bone along `direction` (armature space) with minimal twist from its rest orientation."""
    rest = pb.bone.matrix_local
    d0 = (pb.bone.tail_local - pb.bone.head_local).normalized()
    q = d0.rotation_difference(direction.normalized()) @ rest.to_quaternion()
    pb.matrix = Matrix.LocRotScale(pb.head.copy(), q, None)
    bpy.context.view_layer.update()


def solve_leg(rig, side, offset):
    dx, dy, dz, toe_down = offset
    thigh, shin, foot = (rig.pose.bones[f"{n}.{side}"] for n in ("Thigh", "Shin", "Foot"))
    target = foot.bone.head_local + Vector((dx, dy, dz))
    l1, l2 = thigh.bone.length, shin.bone.length
    hip = thigh.head.copy()
    d = target - hip
    dist = min(max(d.length, abs(l1 - l2) + 1e-3), l1 + l2 - 1e-4)
    n = d.normalized()
    pole = Vector((0.12 if side == "L" else -0.12, -1, 0))
    pole = (pole - n * pole.dot(n)).normalized()
    ca = max(-1.0, min(1.0, (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)))
    knee = hip + n * (l1 * ca) + pole * (l1 * math.sqrt(1 - ca * ca))
    aim(thigh, knee - hip)
    aim(shin, hip + n * dist - shin.head)
    q = Quaternion((1, 0, 0), math.radians(toe_down)) @ foot.bone.matrix_local.to_quaternion()
    foot.matrix = Matrix.LocRotScale(foot.head.copy(), q, None)
    bpy.context.view_layer.update()
    return max(0.0, d.length - (l1 + l2))            # unreachable remainder, reported


def author(rig, meshes):
    scene = bpy.context.scene
    rig.animation_data_create()
    solid = [m for m in meshes if m.name not in ("hair",)]
    info = {}
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    for name, (seconds, loop, fn, speed) in CLIPS.items():
        act = bpy.data.actions.new(name)
        rig.animation_data.action = None
        frames = round(seconds * FPS)
        previous, baked, short = {}, [], 0.0
        for f in range(frames + 1):
            pose, pelvis_off, feet = fn(0.0 if loop and f == frames else f * seconds / frames)
            for s in "LR":   # the clavicle shares large arm raises, which keeps the shoulder volume
                ux, uy, _ = pose.get(f"UpperArm.{s}", (0, 0, 0))
                if ux < -35 and name != "Townie_Death":
                    cx, cy, cz = pose.get(f"Shoulder.{s}", (0, 0, 0))
                    pose[f"Shoulder.{s}"] = (cx + (ux + 35) * 0.16, cy + (-1 if s == "L" else 1) * -(ux + 35) * 0.14, cz)
            for pb in rig.pose.bones:
                pb.rotation_quaternion = q_local(pb, pose.get(pb.name, (0, 0, 0)))
                pb.location = (0, 0, 0)
            pelvis = rig.pose.bones["Pelvis"]
            inv = pelvis.bone.matrix_local.to_3x3().inverted()
            bpy.context.view_layer.update()
            if pelvis_off is None:
                pelvis.location = inv @ Vector((0, 0, -lowest(solid)))
                bpy.context.view_layer.update()
            else:
                pelvis.location = inv @ Vector(pelvis_off)
                bpy.context.view_layer.update()
                for s in "LR":
                    short = max(short, solve_leg(rig, s, feet[s]))
            snap = {}
            for pb in rig.pose.bones:
                q = pb.rotation_quaternion.copy()
                if pb.name in previous:
                    q.make_compatible(previous[pb.name])
                previous[pb.name] = q
                snap[pb.name] = q
            baked.append((snap, pelvis.location.copy()))
        rig.animation_data.action = act
        for f, (snap, loc) in enumerate(baked):
            for pb in rig.pose.bones:
                if pb.name != "Root":
                    pb.rotation_quaternion = snap[pb.name]
                    pb.keyframe_insert("rotation_quaternion", frame=f)
            rig.pose.bones["Pelvis"].location = loc
            rig.pose.bones["Pelvis"].keyframe_insert("location", frame=f)
        rig.animation_data.action = None
        track = rig.animation_data.nla_tracks.new()
        track.name = name
        track.strips.new(name, 0, act)
        track.mute = True
        info[name] = {"seconds": round(frames / FPS, 3), "loop": loop, "ground_speed_mps": speed,
                      "ik_shortfall_mm": round(short * 1000, 1)}
    return info
