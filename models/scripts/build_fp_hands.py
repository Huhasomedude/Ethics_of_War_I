"""First-person Silicon Carbide (SiC) Chassis hand rigs for Ethics of War.

The protagonist is a digital person housed in a sintered silicon-carbide chassis.
Hard-surface faceted SiC ceramic plates, machined titanium clevis hinges, dark
carbon-elastomer grip pads, brass foundry fasteners, and subtle dorsal optical
telemetry strips — zero organic flesh, ~8k triangles total (10x faster than the
old SDF sculpt while looking sharper at 20 cm in first-person and VR).

Run:  python3 build_fp_hands.py            (needs models/huerfano45.blend first)
Env:  EOW_QUICK=1 fast previews, EOW_NORENDER=1 skip previews.

Outputs (in models/):
  fp_hands.blend            rig + SiC hands + pistol bone-parented to prop bones
  fp_hands.glb/.gltf        standalone SiC hands rig (used for weapons 2-0 & VR)
  fp_huerfano45.glb/.gltf   combined SiC hands + Huerfano .45 viewmodel
  fp_hands.rig.json         bones, clips, stats, and hand->weapon grip offsets (VR)
"""
import json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree
import eow

ASSET = os.path.dirname(HERE)
QUICK = eow.QUICK
FPS = 30
eow.reset()
rad = math.radians


def unit(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v


def rot_axis(axis, deg):
    a = unit(axis)
    t = rad(deg)
    c, s = math.cos(t), math.sin(t)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) * c + s * K + (1 - c) * np.outer(a, a)


# ------------------------------------------------------------------ load pistol for BVH grip solver & combined export
with bpy.data.libraries.load(os.path.join(ASSET, "huerfano45.blend"), link=False) as (src, dst):
    dst.objects = list(src.objects)
gun = {}
for ob in dst.objects:
    if ob is not None:
        bpy.context.scene.collection.objects.link(ob)
        gun[ob.name] = ob
for img in bpy.data.images:
    if img.source == "FILE":
        img.filepath = os.path.join(ASSET, "textures", os.path.basename(img.filepath.replace("\\", "/")))
        img.reload()
bpy.context.view_layer.update()
GUN_MESHES = [o for o in gun.values() if o.type == "MESH"]
PIVOT = {k: np.array(gun[k].matrix_world.translation) for k in ("slide", "barrel", "hammer", "trigger", "magazine")}


def bvh_of(objs):
    verts, polys = [], []
    for ob in objs:
        base, mw = len(verts), ob.matrix_world
        verts += [mw @ v.co for v in ob.data.vertices]
        polys += [[base + i for i in p.vertices] for p in ob.data.polygons]
    return BVHTree.FromPolygons(verts, polys)


GUN_BVH = bvh_of(GUN_MESHES)

# ------------------------------------------------------------------ SiC chassis PBR materials
def pbr(name, hexcol, rough, metal, emit=None, emit_strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = eow.srgb(hexcol)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit and emit_strength > 0:
        b.inputs["Emission Color"].default_value = eow.srgb(emit)
        b.inputs["Emission Strength"].default_value = emit_strength
    return m


M_SIC       = pbr("M_SiC_Ceramic",   "222730", 0.28, 0.62)          # sintered silicon carbide armor plates
M_SIC_TRIM  = pbr("M_SiC_Plate",     "343c48", 0.23, 0.78)          # chamfered dorsal armor trim
M_TITANIUM  = pbr("M_SiC_Titanium",  "939ba6", 0.25, 0.96)          # machined hinge barrels, pins, actuator rods
M_ELASTOMER = pbr("M_SiC_Joint",     "13161b", 0.76, 0.08)          # carbon-elastomer grip pads & wrist bellows
M_BRASS     = pbr("M_SiC_Brass",     "b88c48", 0.28, 0.92)          # Walsen/Confluence brass contact collars
M_AMBER     = pbr("M_SiC_Telemetry", "ffaa33", 0.20, 0.10, "ffaa33", 3.6)   # optical chassis bus
M_CYAN      = pbr("M_SiC_NodeLED",   "3de8ff", 0.18, 0.10, "3de8ff", 4.5)   # silicon node status pip
ALL_MATS = [M_SIC, M_SIC_TRIM, M_TITANIUM, M_ELASTOMER, M_BRASS, M_AMBER, M_CYAN]
MAT_IDX = {m: i for i, m in enumerate(ALL_MATS)}

# ------------------------------------------------------------------ hand anatomy (right hand; left mirrored)
FINGERS = {
    "Index":  ((-0.0285, 0.0960, 0.0020), -7.0, (0.045, 0.027, 0.024), (0.0102, 0.0092, 0.0084, 0.0074)),
    "Middle": ((-0.0070, 0.1010, 0.0035),  0.0, (0.049, 0.031, 0.025), (0.0104, 0.0094, 0.0086, 0.0076)),
    "Ring":   (( 0.0140, 0.0965, 0.0020),  6.5, (0.045, 0.029, 0.024), (0.0098, 0.0089, 0.0082, 0.0072)),
    "Pinky":  (( 0.0325, 0.0860, -0.0010), 14.0, (0.036, 0.022, 0.022), (0.0089, 0.0081, 0.0074, 0.0066)),
}
THUMB = ((-0.0270, 0.0270, -0.0100), unit((-0.66, 0.70, -0.28)), (0.044, 0.034, 0.030), (0.0124, 0.0110, 0.0098, 0.0084))
ORDER = ("Thumb", "Index", "Middle", "Ring", "Pinky")


def finger_local(name):
    if name == "Thumb":
        base, d, lens, radii = THUMB
        return np.array(base), np.array(d), lens, radii
    base, splay, lens, radii = FINGERS[name]
    a = rad(splay)
    return np.array(base), np.array([math.sin(a), math.cos(a), 0.0]), lens, radii


# ------------------------------------------------------------------ grip frame & BVH wrap solver
AX = unit((0.0, 0.28, -0.96))
FW = unit((0.0, -0.96, -0.28))


def grip_frame(side, phi, cant, anchor_local, anchor_world):
    sgn = 1.0 if side == "R" else -1.0
    X = AX * sgn
    Zb = np.cross(X, FW)
    Y = math.cos(rad(phi)) * FW + math.sin(rad(phi)) * Zb
    R = np.stack([X, Y, np.cross(X, Y)], 1)
    R = rot_axis((1, 0, 0), -cant) @ R
    mir = np.array([sgn, 1, 1])
    return R, np.asarray(anchor_world) - R @ (np.asarray(anchor_local) * mir)


WEB = (-0.040, 0.062, -0.004)
FRAME = {
    "R": grip_frame("R", 22.0, 0.0, WEB, (0.000, 0.049, -0.006)),
    "L": grip_frame("L", 4.0, 20.0, FINGERS["Middle"][0], (0.0340, 0.034, -0.0795)),
}
ELBOW = {"R": unit((-0.40, 0.64, -0.66)), "L": unit((0.79, 0.48, -0.38))}
THUMB_TIP = {"R": ((0.0240, 0.010, 0.0015), (0.45, 0.0, 0.89)), "L": ((0.0290, -0.030, -0.0050), (0.80, 0.0, 0.60))}
SPREAD = {("R", "Index"): 17.0}


def layout(side):
    R, O = FRAME[side]
    sgn = 1.0 if side == "R" else -1.0
    mir = np.array([sgn, 1, 1])
    out = {}
    for name in ORDER:
        base, d, lens, radii = finger_local(name)
        out[name] = dict(base=O + R @ (base * mir), d=R @ (d * mir), n=R[:, 2].copy(), lens=lens, radii=radii)
    th = out["Thumb"]
    tip, nail = THUMB_TIP[side]
    u = unit(np.array(tip) - th["base"])
    axis = np.cross(th["d"], u)
    ang = math.degrees(math.atan2(np.linalg.norm(axis), th["d"] @ u))
    Q = rot_axis(axis, ang) if np.linalg.norm(axis) > 1e-9 else np.eye(3)
    nd = unit(np.array(nail) - (np.array(nail) @ u) * u)
    th["n"] = unit(Q.T @ nd)
    th["aim"] = Q
    for name in FINGERS:
        s = SPREAD.get((side, name), 0.0) * sgn
        out[name]["spread"] = s
        out[name]["d_pose"] = rot_axis(out[name]["n"], s) @ out[name]["d"]
    return out


def chain_points(f, angles, d=None):
    d = f.get("d_pose", f["d"]) if d is None else d
    pts, total = [f["base"]], 0.0
    for L, a in zip(f["lens"], angles):
        total += rad(a)
        pts.append(pts[-1] + L * (d * math.cos(total) - f["n"] * math.sin(total)))
    return pts


def seg_dist(p, a, b):
    ab = b - a
    t = np.clip((p - a) @ ab / (ab @ ab), 0, 1)
    return np.linalg.norm(p - a - t * ab)


def wrap(f, obstacles=(), start=(0, 0, 0), limits=(88, 105, 62), step=2.0, squeeze=0.72):
    ang = list(start)
    def hits(trial, j):
        pts = chain_points(f, trial)
        for k in range(j, 3):
            for t in ((0.5, 0.75, 1.0) if k == j else (0.25, 0.5, 0.75, 1.0)):
                p = pts[k] + (pts[k + 1] - pts[k]) * t
                r = (f["radii"][k] + (f["radii"][k + 1] - f["radii"][k]) * t) * squeeze
                if GUN_BVH.find_nearest(Vector(p))[3] < r:
                    return True
                if any(seg_dist(p, a, b) < r + ro * 0.85 for a, b, ro in obstacles):
                    return True
        return False
    for j in (0, 1, 2, 0, 1, 2):
        while ang[j] + step <= limits[j]:
            trial = list(ang)
            trial[j] += step
            if hits(trial, j):
                break
            ang[j] += step
    return ang


LAY = {s: layout(s) for s in "RL"}


def is_clear(side, obstacles=(), squeeze=0.72):
    for name in FINGERS:
        f = LAY[side][name]
        pts = chain_points(f, (0, 0, 0))
        for k in range(3):
            for t in (0.3, 0.65, 1.0):
                p = pts[k] + (pts[k + 1] - pts[k]) * t
                r = (f["radii"][k] + (f["radii"][k + 1] - f["radii"][k]) * t) * squeeze
                if GUN_BVH.find_nearest(Vector(p))[3] < r or any(seg_dist(p, a, b) < r + ro * 0.85 for a, b, ro in obstacles):
                    return False
    return True


def seat(side, push, obstacles=(), step=0.001, most=30):
    moved = 0
    while not is_clear(side, obstacles) and moved < most:
        R, O = FRAME[side]
        FRAME[side] = (R, O + np.asarray(push) * step)
        LAY[side] = layout(side)
        moved += 1
    return moved


seat("R", FRAME["R"][0][:, 2])
GRIP = {"R": {}, "L": {}}
for name in FINGERS:
    GRIP["R"][name] = wrap(LAY["R"][name], start=(6, 0, 0) if name == "Index" else (0, 0, 0),
                           limits=(60, 95, 50) if name == "Index" else (88, 105, 62))
GRIP["R"]["Index"] = [24, 58, 26]
right_caps = []
for name in FINGERS:
    f = LAY["R"][name]
    pts = chain_points(f, GRIP["R"][name])
    right_caps += [(pts[i], pts[i + 1], f["radii"][i]) for i in range(3)]
seat("L", (1.0, 0.0, 0.0), right_caps)
for name in FINGERS:
    GRIP["L"][name] = wrap(LAY["L"][name], obstacles=right_caps)
THUMB_FLEX = {"R": (6.0, 16.0), "L": (4.0, 10.0)}
MAG_HOLD = {"Index": (28, 52, 28), "Middle": (34, 58, 32), "Ring": (40, 60, 34), "Pinky": (46, 60, 34)}
RIFLE_R = {"Index": (20, 44, 22), "Middle": (60, 88, 30), "Ring": (62, 90, 32), "Pinky": (58, 86, 30)}
RIFLE_L = {"Index": (28, 56, 26), "Middle": (34, 62, 30), "Ring": (38, 66, 32), "Pinky": (42, 68, 32)}


# ------------------------------------------------------------------ hard-surface bmesh chassis builder
class ChassisBuilder:
    """Accumulates sharp hard-surface geometry tagged with (material, bone_name)."""
    def __init__(self):
        self.bm = bmesh.new()
        self.deform = self.bm.verts.layers.deform.new()
        self.groups = {}

    def gid(self, bone):
        if bone not in self.groups:
            self.groups[bone] = len(self.groups)
        return self.groups[bone]

    def _assign(self, verts, faces, mat, bone):
        g = self.gid(bone)
        mi = MAT_IDX[mat]
        for v in verts:
            v[self.deform][g] = 1.0
        for f in faces:
            f.material_index = mi
            f.smooth = False

    def loft(self, loops, mat, bone, cap=True, smooth=False):
        n = len(loops[0])
        vloops = [[self.bm.verts.new(Vector(p)) for p in lp] for lp in loops]
        faces = []
        if cap:
            faces.append(self.bm.faces.new(vloops[0][::-1]))
            faces.append(self.bm.faces.new(vloops[-1]))
        for k in range(len(vloops) - 1):
            for i in range(n):
                j = (i + 1) % n
                faces.append(self.bm.faces.new([vloops[k][i], vloops[k][j], vloops[k + 1][j], vloops[k + 1][i]]))
        all_v = [v for lp in vloops for v in lp]
        self._assign(all_v, faces, mat, bone)
        if smooth:
            for f in faces:
                f.smooth = True
        return faces

    def oct_tube(self, origin, X, Y, Z, sections, mat, bone, smooth=False):
        """Chamfered octagonal loft along Y. sections: (y, hx, hz0, hz1, c)."""
        loops = []
        for y, hx, z0, z1, c in sections:
            pts = [
                (hx - c, z1), (hx, z1 - c), (hx, z0 + c), (hx - c, z0),
                (-hx + c, z0), (-hx, z0 + c), (-hx, z1 - c), (-hx + c, z1),
            ]
            loops.append([origin + X * px + Y * y + Z * pz for px, pz in pts])
        return self.loft(loops, mat, bone, smooth=smooth)

    def cyl(self, a, b, r0, r1, mat, bone, seg=12, smooth=True):
        d = np.asarray(b, float) - np.asarray(a, float)
        L = np.linalg.norm(d)
        if L < 1e-7:
            return
        u = d / L
        ref = np.array([1.0, 0.0, 0.0]) if abs(u[0]) < 0.85 else np.array([0.0, 1.0, 0.0])
        x = unit(np.cross(u, ref))
        y = np.cross(u, x)
        loops = []
        for p, r in ((np.asarray(a, float), r0), (np.asarray(b, float), r1)):
            loops.append([p + (x * math.cos(2 * math.pi * i / seg) + y * math.sin(2 * math.pi * i / seg)) * r for i in range(seg)])
        self.loft(loops, mat, bone, smooth=smooth)

    def box_frame(self, center, X, Y, Z, sx, sy, sz, mat, bone, chamfer=0.0):
        hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
        c = min(chamfer, hx * 0.45, hz * 0.45)
        if c > 1e-5:
            secs = [(-hy, hx, -hz, hz, c), (hy, hx, -hz, hz, c)]
            self.oct_tube(center, X, Y, Z, secs, mat, bone, smooth=False)
        else:
            loops = [[center + X * (sx_ * hx) + Y * (sy_ * hy) + Z * (sz_ * hz)
                      for sx_, sz_ in ((1, 1), (1, -1), (-1, -1), (-1, 1))] for sy_ in (-1, 1)]
            self.loft(loops, mat, bone, smooth=False)

    def build(self, name, rig):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        bmesh.ops.triangulate(self.bm, faces=self.bm.faces)
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in ALL_MATS:
            me.materials.append(m)
        me.set_sharp_from_angle(angle=math.radians(38))
        ob = bpy.data.objects.new(name, me)
        eow.link(ob)
        for bname, idx in sorted(self.groups.items(), key=lambda kv: kv[1]):
            ob.vertex_groups.new(name=bname)
        ob.modifiers.new("Armature", "ARMATURE").object = rig
        ob.parent = rig
        return ob


# ------------------------------------------------------------------ build armature first (exact same 41 bones!)
arm = bpy.data.armatures.new("FPHandsRig")
rig = bpy.data.objects.new("FPHands", arm)
eow.link(rig)
eow.select_only([rig])
bpy.ops.object.mode_set(mode="EDIT")


def add_bone(name, head, tail, parent=None, z=None):
    eb = arm.edit_bones.new(name)
    eb.head, eb.tail = Vector(head), Vector(tail)
    if z is None:
        eb.roll = 0.0
    else:
        eb.align_roll(Vector(z))
    if parent:
        eb.parent = arm.edit_bones[parent]


def prop_bone(name, at, parent):
    add_bone(name, at, np.asarray(at) + np.array([0, 0.03, 0]), parent)


FDIR = {}
prop_bone("Root", (0, 0, 0), None)
prop_bone("Weapon", (0, 0, 0), "Root")
for part, bname in (("slide", "Slide"), ("barrel", "Barrel"), ("hammer", "Hammer"), ("trigger", "Trigger"), ("magazine", "Magazine")):
    prop_bone(bname, PIVOT[part], "Weapon")
for side in "RL":
    R, O = FRAME[side]
    FDIR[side] = unit(0.5 * -R[:, 1] + 0.5 * ELBOW[side])
    add_bone(f"Hand.{side}", O, O + R[:, 1] * 0.045, "Weapon" if side == "R" else "Root", R[:, 2])
    add_bone(f"Forearm.{side}", O, O + FDIR[side] * 0.27, f"Hand.{side}", R[:, 2])
    for name in ORDER:
        f = LAY[side][name]
        pts = chain_points(f, (0, 0, 0), d=f["d"])
        for i in range(3):
            add_bone(f"{name}{i + 1}.{side}", pts[i], pts[i + 1], f"Hand.{side}" if i == 0 else f"{name}{i}.{side}", f["n"])
bpy.ops.object.mode_set(mode="OBJECT")
REST = {b.name: b.matrix_local.copy() for b in arm.bones}


# ------------------------------------------------------------------ construct SiC hands & forearms
def build_sic_hand(side):
    cb = ChassisBuilder()
    R, O = FRAME[side]
    sgn = 1.0 if side == "R" else -1.0
    X = R[:, 0] * sgn     # thumb-side is -X, pinky-side is +X
    Y = R[:, 1]           # toward fingertips
    Z = R[:, 2]           # out of back of hand
    hb = f"Hand.{side}"

    # 1) Main sintered SiC metacarpal carapace (faceted dorsal armor + bevelled sidewalls)
    cb.oct_tube(O, X, Y, Z, [
        (0.008, 0.028, -0.013, 0.014, 0.005),
        (0.024, 0.037, -0.015, 0.017, 0.006),
        (0.058, 0.044, -0.015, 0.018, 0.006),
        (0.088, 0.043, -0.013, 0.017, 0.005),
        (0.097, 0.039, -0.010, 0.014, 0.004),
    ], M_SIC, hb)

    # 2) Raised dorsal SiC chevron plate + optical telemetry spine (amber bus + cyan node pip)
    cb.oct_tube(O, X, Y, Z, [
        (0.022, 0.022, 0.014, 0.0205, 0.003),
        (0.045, 0.029, 0.015, 0.0225, 0.003),
        (0.080, 0.031, 0.014, 0.0210, 0.003),
        (0.091, 0.026, 0.012, 0.0185, 0.002),
    ], M_SIC_TRIM, hb)
    # Recessed amber optical bus along dorsal ridge + twin titanium retaining bridges
    cb.box_frame(O + X * (-0.002) + Y * 0.056 + Z * 0.0220, X, Y, Z, 0.0042, 0.052, 0.0024, M_AMBER, hb, 0.0006)
    cb.box_frame(O + X * (0.011) + Y * 0.042 + Z * 0.0216, X, Y, Z, 0.0048, 0.0048, 0.0026, M_CYAN, hb, 0.0008)
    for y_br in (0.036, 0.072):
        cb.box_frame(O + X * (-0.002) + Y * y_br + Z * 0.0226, X, Y, Z, 0.014, 0.0045, 0.0025, M_TITANIUM, hb, 0.0006)
    # Brass foundry contact plate on outer metacarpal flank
    cb.box_frame(O + X * 0.043 + Y * 0.050 + Z * 0.002, X, Y, Z, 0.0035, 0.028, 0.010, M_BRASS, hb, 0.0008)

    # 3) Dark carbon-elastomer grip pads on palm + thenar cushion (tactile weapon interface)
    cb.oct_tube(O, X, Y, Z, [
        (0.018, 0.024, -0.018, -0.010, 0.004),
        (0.048, 0.036, -0.0195, -0.011, 0.004),
        (0.084, 0.035, -0.0175, -0.010, 0.004),
    ], M_ELASTOMER, hb)
    # Thenar servo mount at thumb base
    cb.oct_tube(O + X * (-0.022) + Y * 0.034 + Z * (-0.008), X, Y, Z, [
        (-0.020, 0.014, -0.010, 0.008, 0.003),
        (0.002,  0.019, -0.012, 0.011, 0.004),
        (0.022,  0.015, -0.009, 0.009, 0.003),
    ], M_SIC, hb)

    # 4) Wrist titanium gimbal collar + dark elastomer bellows
    cb.cyl(O - Y * 0.012, O + Y * 0.010, 0.027, 0.029, M_ELASTOMER, hb, seg=14)
    cb.cyl(O + Y * 0.002, O + Y * 0.012, 0.031, 0.031, M_TITANIUM, hb, seg=16)
    for ang in (0, 90, 180, 270):
        a = rad(ang)
        p = O + Y * 0.007 + (X * math.cos(a) + Z * math.sin(a)) * 0.030
        cb.cyl(p - Y * 0.003, p + Y * 0.003, 0.0038, 0.0038, M_BRASS, hb, seg=8)

    # 5) Articulated SiC fingers (15 bones — rigid mechanical phalanx shells + titanium knuckle hinges)
    for name in ORDER:
        f = LAY[side][name]
        pts = chain_points(f, (0, 0, 0), d=f["d"])
        d = f["d"]
        n = f["n"]
        hinge_ax = unit(np.cross(n, d))   # joint flexion axis
        radii = f["radii"]

        # Knuckle clevis housing on palm at MCP
        mcp = pts[0]
        r0 = radii[0]
        cb.cyl(mcp - hinge_ax * (r0 * 1.15), mcp + hinge_ax * (r0 * 1.15), r0 * 0.88, r0 * 0.88, M_TITANIUM, hb, seg=12)
        cb.cyl(mcp - hinge_ax * (r0 * 1.25), mcp + hinge_ax * (r0 * 1.25), r0 * 0.42, r0 * 0.42, M_BRASS, hb, seg=8)
        if name != "Thumb":
            cb.box_frame(mcp - d * 0.005 + n * (r0 * 0.72), hinge_ax, d, n, r0 * 1.75, 0.016, r0 * 0.78, M_SIC_TRIM, hb, 0.0022)

        for i in range(3):
            bname = f"{name}{i + 1}.{side}"
            p0, p1 = pts[i], pts[i + 1]
            L = float(np.linalg.norm(p1 - p0))
            ra, rb = radii[i], radii[i + 1]

            # Inner dark structural tendon core along bone
            cb.cyl(p0 + d * (L * 0.04), p1 - d * (L * 0.04), ra * 0.68, rb * 0.68, M_ELASTOMER, bname, seg=10)

            # Faceted beveled SiC ceramic dorsal carapace (distinct mechanical armor plate per phalanx)
            if i < 2:
                cb.oct_tube(p0, hinge_ax, d, n, [
                    (L * 0.08, ra * 0.96, -ra * 0.30, ra * 1.02, ra * 0.30),
                    (L * 0.25, ra * 1.02, -ra * 0.22, ra * 1.08, ra * 0.32),
                    (L * 0.78, rb * 1.02, -rb * 0.22, rb * 1.06, rb * 0.30),
                    (L * 0.93, rb * 0.94, -rb * 0.30, rb * 0.98, rb * 0.28),
                ], M_SIC if i == 0 else M_SIC_TRIM, bname)
                # Palmar carbon-elastomer grip pad
                cb.box_frame(p0 + d * (L * 0.50) - n * (ra * 0.62), hinge_ax, d, n, ra * 1.38, L * 0.64, ra * 0.56, M_ELASTOMER, bname, ra * 0.16)
                # Titanium hinge barrel at distal joint (PIP / DIP)
                cb.cyl(p1 - hinge_ax * (rb * 1.08), p1 + hinge_ax * (rb * 1.08), rb * 0.80, rb * 0.80, M_TITANIUM, bname, seg=10)
                cb.cyl(p1 - hinge_ax * (rb * 1.18), p1 + hinge_ax * (rb * 1.18), rb * 0.38, rb * 0.38, M_SIC, bname, seg=8)
            else:
                # Distal phalanx: sleek chamfered tactile SiC sensor tip
                cb.oct_tube(p0, hinge_ax, d, n, [
                    (L * 0.06, ra * 0.96, -ra * 0.42, ra * 0.98, ra * 0.30),
                    (L * 0.58, rb * 0.98, -rb * 0.56, rb * 0.94, ra * 0.30),
                    (L * 0.90, rb * 0.76, -rb * 0.46, rb * 0.66, rb * 0.28),
                    (L * 1.04, rb * 0.44, -rb * 0.22, rb * 0.28, rb * 0.16),
                ], M_SIC_TRIM, bname)
                # Tactile fingertip pad (palmar) + subtle machined fingernail sensor groove (dorsal)
                cb.box_frame(p0 + d * (L * 0.56) - n * (rb * 0.54), hinge_ax, d, n, rb * 1.25, L * 0.58, rb * 0.42, M_ELASTOMER, bname, rb * 0.15)
                cb.box_frame(p0 + d * (L * 0.62) + n * (rb * 0.84), hinge_ax, d, n, rb * 0.95, L * 0.44, rb * 0.20, M_TITANIUM, bname, rb * 0.08)

    return cb.build(f"sic_hand_{side}", rig)


def build_sic_forearm(side):
    cb = ChassisBuilder()
    R, O = FRAME[side]
    fdir = FDIR[side]
    fb = f"Forearm.{side}"
    # Orthonormal basis along forearm (Y = fdir toward elbow, Z = roughly dorsal)
    Y = fdir
    Z = unit(R[:, 2] - (R[:, 2] @ Y) * Y)
    X = np.cross(Y, Z)

    # 1) Dark ribbed wrist bellows cuff
    for k in range(4):
        s0 = 0.004 + k * 0.0095
        cb.cyl(O + Y * s0, O + Y * (s0 + 0.0065), 0.032 + k * 0.0008, 0.032 + k * 0.0008, M_ELASTOMER, fb, seg=14)
    # Titanium clamping flange at cuff rim
    cb.cyl(O + Y * 0.042, O + Y * 0.056, 0.038, 0.040, M_TITANIUM, fb, seg=16)
    cb.cyl(O + Y * 0.045, O + Y * 0.053, 0.0415, 0.0415, M_SIC_TRIM, fb, seg=8, smooth=False)

    # 2) Faceted octagonal Silicon Carbide forearm armor housing
    cb.oct_tube(O, X, Y, Z, [
        (0.050, 0.038, -0.036, 0.038, 0.013),
        (0.070, 0.044, -0.041, 0.043, 0.015),
        (0.165, 0.049, -0.045, 0.047, 0.016),
        (0.280, 0.054, -0.050, 0.052, 0.018),
    ], M_SIC, fb)

    # 3) Dorsal raised SiC cooling cowling + luminous telemetry strips (amber + cyan)
    cb.oct_tube(O, X, Y, Z, [
        (0.058, 0.022, 0.035, 0.047, 0.005),
        (0.080, 0.025, 0.038, 0.050, 0.005),
        (0.240, 0.028, 0.042, 0.055, 0.006),
        (0.265, 0.023, 0.040, 0.050, 0.005),
    ], M_SIC_TRIM, fb)
    cb.box_frame(O + Y * 0.145 + Z * 0.0528, X, Y, Z, 0.0055, 0.130, 0.0030, M_AMBER, fb, 0.0008)
    cb.box_frame(O + Y * 0.072 + Z * 0.0510, X, Y, Z, 0.0140, 0.0065, 0.0032, M_CYAN, fb, 0.0008)
    for y_rib in (0.095, 0.135, 0.175, 0.215):
        cb.box_frame(O + Y * y_rib + Z * 0.0520, X, Y, Z, 0.030, 0.006, 0.004, M_TITANIUM, fb, 0.001)

    # 4) Twin lateral machined titanium hydraulic/servo actuator struts with brass collars
    for sd in (-1, 1):
        p0 = O + X * (sd * 0.042) + Y * 0.048 + Z * 0.006
        p1 = O + X * (sd * 0.051) + Y * 0.255 + Z * 0.008
        cb.cyl(p0, p1, 0.0058, 0.0058, M_TITANIUM, fb, seg=10)
        cb.cyl(p0 + Y * 0.018, p0 + Y * 0.034, 0.0082, 0.0082, M_BRASS, fb, seg=10)
        cb.cyl(p0 + Y * 0.115, p0 + Y * 0.165, 0.0088, 0.0088, M_SIC_TRIM, fb, seg=8, smooth=False)

    return cb.build(f"sic_forearm_{side}", rig)


HAND_OBS = []
for side in "RL":
    HAND_OBS.append(build_sic_hand(side))
    HAND_OBS.append(build_sic_forearm(side))

# ------------------------------------------------------------------ parent pistol parts to prop bones
bpy.context.view_layer.update()


def bone_parent(ob, bname):
    saved = ob.matrix_world.copy()
    ob.parent, ob.parent_type, ob.parent_bone = rig, "BONE", bname
    pm = rig.matrix_world @ rig.pose.bones[bname].matrix @ Matrix.Translation((0, arm.bones[bname].length, 0))
    ob.matrix_parent_inverse = pm.inverted()
    ob.matrix_basis = saved


for oname, bname in (("Huerfano45", "Weapon"), ("slide", "Slide"), ("marks_slide", "Slide"), ("barrel", "Barrel"),
                     ("hammer", "Hammer"), ("trigger", "Trigger"), ("magazine", "Magazine")):
    bone_parent(gun[oname], bname)
bpy.context.view_layer.update()

# ------------------------------------------------------------------ clips & VR poses
QX = lambda deg: Quaternion((1, 0, 0), rad(deg))


def finger_quats(side, curls, thumb_flex=None, thumb_aim=1.0):
    out = {}
    for name in FINGERS:
        a = curls[name]
        f = LAY[side][name]
        out[f"{name}1.{side}"] = Quaternion((0, 0, 1), rad(f["spread"])) @ QX(-a[0])
        out[f"{name}2.{side}"] = QX(-a[1])
        out[f"{name}3.{side}"] = QX(-a[2])
    th = LAY[side]["Thumb"]
    Fm = np.array(REST[f"Thumb1.{side}"].to_3x3())
    local = Matrix((Fm.T @ th["aim"] @ Fm).tolist()).to_quaternion()
    out[f"Thumb1.{side}"] = Quaternion().slerp(local, thumb_aim)
    tf = thumb_flex or THUMB_FLEX[side]
    out[f"Thumb2.{side}"] = QX(-tf[0])
    out[f"Thumb3.{side}"] = QX(-tf[1])
    return out


def lerp_curls(a, b, t):
    return {k: tuple(a[k][i] + (b[k][i] - a[k][i]) * t for i in range(3)) for k in a}


def trs(loc=(0, 0, 0), q=None):
    return Matrix.Translation(Vector(loc)) @ (q or Quaternion()).to_matrix().to_4x4()


def blend_m(A, B, w):
    la, qa, _ = A.decompose()
    lb, qb, _ = B.decompose()
    return trs(la.lerp(lb, w), qa.slerp(qb, w))


def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def ramp(t, a, b):
    return ease((t - a) / (b - a))


AXV = Vector(AX)
MAG_OUT = 0.128
H_SUPPORT = REST["Hand.L"]
H_MAG = trs((0.004, 0.036, -0.088), Quaternion((1, 0, 0), rad(24))) @ REST["Hand.L"]
OPEN = {k: (4, 8, 6) for k in FINGERS}


def frame_pose(weapon=None, slide=0.0, barrel=0.0, hammer=-30.0, trigger=0.0, mag=0.0, dip=None, grab=0.0, away=None,
               pull=0.0, left_open=0.0, right=None, left=None):
    Mw = weapon or Matrix.Identity(4)
    loc, rot = {}, {}
    loc["Weapon"], rot["Weapon"] = Mw.to_translation(), Mw.to_quaternion()
    loc["Slide"] = Vector((0, slide, 0))
    rot["Barrel"] = Quaternion((0, 1, 0), rad(barrel))
    rot["Hammer"] = QX(hammer)
    rot["Trigger"] = QX(trigger)
    carrier = (dip or Matrix.Identity(4)) @ Mw @ Matrix.Translation(AXV * mag)
    Lm = REST["Magazine"].inverted() @ Mw.inverted() @ carrier @ REST["Magazine"]
    loc["Magazine"], rot["Magazine"] = Lm.to_translation(), Lm.to_quaternion()
    hand = blend_m(Mw @ H_SUPPORT, carrier @ H_MAG, grab)
    if away is not None:
        hand = blend_m(hand, away[0] @ hand, away[1])
    Lh = REST["Hand.L"].inverted() @ hand
    loc["Hand.L"], rot["Hand.L"] = Lh.to_translation(), Lh.to_quaternion()
    rc = dict(right or GRIP["R"])
    i = rc["Index"]
    rc["Index"] = (i[0], i[1] + 9 * pull, i[2] + 7 * pull)
    rot.update(finger_quats("R", rc))
    base_l = left or GRIP["L"]
    lc = lerp_curls(lerp_curls(base_l, MAG_HOLD, grab), OPEN, left_open)
    rot.update(finger_quats("L", lc, thumb_flex=(4 + 22 * grab, 10 + 26 * grab), thumb_aim=1.0 - 0.45 * grab))
    return loc, rot


def idle(t):
    w = 2 * math.pi * t / 4.0
    Mw = trs((0, 0, 0.0012 * math.sin(w)), QX(0.24 * math.sin(w + 0.7)) @ Quaternion((0, 1, 0), rad(0.18 * math.sin(w * 0.5))))
    c = lerp_curls(GRIP["R"], {k: (v[0] + 1.0, v[1] + 0.8, v[2]) for k, v in GRIP["R"].items()}, 0.5 + 0.5 * math.sin(w + 1.3))
    return frame_pose(Mw, right=c)


def fire(t):
    kick = (t / 0.034) * math.exp(1 - t / 0.034) if t > 0 else 0.0
    settle = math.sin(math.pi * min(t / 0.36, 1.0)) * math.exp(-t / 0.13)
    k = kick + 0.35 * settle
    Mw = trs((0.0012 * k, 0.019 * k, 0.0075 * k), QX(-7.5 * k) @ Quaternion((0, 1, 0), rad(-1.6 * k)))
    f = t * FPS
    slide = 0.034 * (0.0 if f < 0.5 else 1.0 if f < 1.5 else 0.72 if f < 2.5 else 0.3 if f < 3.5 else 0.0)
    return frame_pose(Mw, slide=slide, barrel=30.0 * slide / 0.034, hammer=0.0 if f < 0.5 else -30.0,
                      trigger=10.0 * (1 - ramp(t, 0.10, 0.24)), pull=1 - ramp(t, 0.10, 0.26))


def reload(t):
    c = ramp(t, 0.0, 0.28) * (1 - ramp(t, 1.34, 1.70))
    slap = math.exp(-((t - 1.24) / 0.035) ** 2)
    q = Quaternion().slerp(Quaternion((0, 1, 0), rad(-34)) @ QX(-17), c) @ QX(-2.5 * slap)
    Mw = trs((0.034 * c, 0.028 * c, 0.036 * c + 0.007 * slap), q)
    grab = ramp(t, 0.05, 0.30) * (1 - ramp(t, 1.30, 1.66))
    mag = MAG_OUT * (ramp(t, 0.32, 0.50) - ramp(t, 1.04, 1.21) ** 2)
    e = ramp(t, 0.46, 0.72) * (1 - ramp(t, 0.80, 1.04))
    dip = Matrix.Translation((0.02 * e, 0.13 * e, -0.31 * e))
    return frame_pose(Mw, mag=max(0.0, mag), dip=dip, grab=grab)


def draw(t):
    u = min(1.0, t / 0.40)
    d = (1 - u) ** 3 - 0.10 * math.sin(math.pi * u) * (1 - u)
    Mw = trs((0.03 * d, 0.12 * d, -0.27 * d), Quaternion().slerp(QX(52) @ Quaternion((0, 1, 0), rad(-22)), min(1.0, max(0.0, d))))
    lag = 1 - ramp(t, 0.12, 0.44)
    return frame_pose(Mw, away=(Matrix.Translation((0.10, 0.07, -0.12)), lag), left_open=lag)


CLIPS = [
    ("Hands_Idle", idle, 4.0, 4, True),
    ("Hands_Fire", fire, 0.40, 1, False),
    ("Hands_Reload", reload, 1.90, 1, False),
    ("Hands_Draw", draw, 0.50, 1, False),
    ("Pose_Grip", lambda t: frame_pose(), 1 / FPS, 1, False),
    ("Pose_RifleGrip", lambda t: frame_pose(right=RIFLE_R, left=RIFLE_L), 1 / FPS, 1, False),
    ("Pose_TriggerPull", lambda t: frame_pose(trigger=10.0, pull=1.0, hammer=0.0), 1 / FPS, 1, False),
    ("Pose_MagazineHold", lambda t: frame_pose(grab=1.0, mag=MAG_OUT), 1 / FPS, 1, False),
]


def apply_pose(pose):
    loc, rot = pose
    for pb in rig.pose.bones:
        pb.location = loc.get(pb.name, Vector((0, 0, 0)))
        pb.rotation_quaternion = rot.get(pb.name, Quaternion())


for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"

# ------------------------------------------------------------------ preview renders
apply_pose(frame_pose())
bpy.context.view_layer.update()
if os.environ.get("EOW_NORENDER") != "1":
    cam = eow.studio(0.22, (0.03, 0.06, -0.04))
    out = os.path.join(ASSET, "previews")
    os.makedirs(out, exist_ok=True)
    views = {
        "firstperson": dict(direction=(0, 1, 0), center=(0.145, 0.0, 0.115), dist=0.33, lens=20),
        "left": dict(direction=(1, 0.25, 0.16), center=(0.0, 0.03, -0.03), dist=0.56, lens=60),
        "right": dict(direction=(-1, 0.25, 0.16), center=(0.0, 0.03, -0.03), dist=0.56, lens=60),
    }
    for vname, v in views.items():
        eow.shot(cam, os.path.join(out, f"fp_hands_{vname}.png"), v["direction"], v["center"], v["dist"], lens=v["lens"], res=(1024, 600))
    for o in list(bpy.data.objects):
        if o.type in ("LIGHT", "CAMERA"):
            bpy.data.objects.remove(o)

# ------------------------------------------------------------------ keyframe clips
rig.animation_data_create()
clip_info = {}
for name, fn, seconds, stride, loop in CLIPS:
    act = bpy.data.actions.new(name)
    rig.animation_data.action = act
    last = int(round(seconds * FPS))
    prev = {}
    for f in list(range(0, last, stride)) + [last]:
        loc, rot = fn(0.0 if loop and f == last else f / FPS)
        for k, q in rot.items():
            if k in prev and prev[k].dot(q) < 0:
                q.negate()
            prev[k] = q.copy()
        apply_pose((loc, rot))
        for pb in rig.pose.bones:
            pb.keyframe_insert("rotation_quaternion", frame=f)
            if pb.name in loc:
                pb.keyframe_insert("location", frame=f)
    slot = rig.animation_data.action_slot
    rig.animation_data.action = None
    track = rig.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 0, act)
    if slot:
        strip.action_slot = slot
    track.mute = True
    clip_info[name] = {"seconds": round(last / FPS, 3), "loop": loop}

# ------------------------------------------------------------------ export (.glb, .gltf, .blend)
for pb in rig.pose.bones:
    pb.location, pb.rotation_quaternion = (0, 0, 0), Quaternion()
rig.animation_data.action = None
bpy.context.view_layer.update()

eow.select_only([rig] + HAND_OBS)
eow.export_glb(os.path.join(ASSET, "fp_hands.glb"), animations=True, selection=True)
eow.select_only([rig] + HAND_OBS + list(gun.values()))
eow.export_glb(os.path.join(ASSET, "fp_huerfano45.glb"), animations=True, selection=True)
eow.save_blend(os.path.join(ASSET, "fp_hands.blend"))

st = eow.stats(HAND_OBS)
st.update(
    chassis="Silicon Carbide (SiC) Digital Person Chassis",
    bones=len(arm.bones),
    clips=clip_info,
    grip_curl_deg=GRIP,
    hand_in_weapon_space={s: [[round(x, 5) for x in row] for row in REST[f"Hand.{s}"]] for s in "RL"},
    notes="Hard-surface SiC ceramic plates + titanium clevis hinges + dorsal telemetry strips. "
          "hand_in_weapon_space: 4x4 (Blender axes) of each wrist relative to pistol origin for VR inverse drive.",
)
eow.write_json(os.path.join(ASSET, "fp_hands.rig.json"), st)
print("SIC_HANDS_STATS", json.dumps({k: st[k] for k in ("meshes", "vertices", "triangles", "bones", "chassis")}))
