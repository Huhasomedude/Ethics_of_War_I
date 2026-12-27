"""Builds Ethics of War weapons 4 through 0 in Blender (.blend, .glb, .gltf in models/).

  4: trinchera_nailer     Pneumatic rail-spike automatic carbine (oscillating striker, side spike mag)
  5: la_veta_lamp         Carbide arc thrower (pressurised brass tank, dual copper Tesla coils, spinning rotor)
  6: spanish_peaks_twins  Twin rock-drill rotary autocannon (two counter-spinning 3-barrel clusters, heat coils)
  7: raton_thumper        Seismic mortar / drum launcher (6-chamber revolving drum, brass elevation sight)
  8: ring_auger           Electromagnetic saw-ring launcher (twin plasma rails, spinning tungsten saw-ring)
  9: kuiper_lance         Cryo beam rifle (triple LN2 vials, frosted radiator fins, spinning focus lens)
  0: vector_state_ray     Spacetime-warping singularity laser (3 emitter prongs, dual gyro rings, gravity core)

Run:  python3 build_arsenal_weapons.py
"""
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy, bmesh
from mathutils import Vector
import eow

ASSET = os.path.dirname(HERE)


def P(f, u, w=0.0):
    return Vector((-w / 1000.0, -f / 1000.0, u / 1000.0))


def mat_pbr(name, hexcol, rough, metal, emit=None, emit_str=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = eow.srgb(hexcol)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit and emit_str > 0:
        b.inputs["Emission Color"].default_value = eow.srgb(emit)
        b.inputs["Emission Strength"].default_value = emit_str
    return m


def palette():
    return dict(
        gun=mat_pbr("M_Gunmetal",   "4b4f56", 0.34, 0.90),
        dark=mat_pbr("M_Graphite",  "25282c", 0.50, 0.70),
        steel=mat_pbr("M_Steel",    "9a9da2", 0.24, 0.96),
        brass=mat_pbr("M_Brass",    "be9248", 0.28, 0.94),
        copper=mat_pbr("M_Copper",  "bd6b3f", 0.30, 0.94),
        oxide=mat_pbr("M_Oxide",    "a63a1e", 0.45, 0.22),
        wood=mat_pbr("M_Walnut",    "4c2814", 0.48, 0.0),
        rubber=mat_pbr("M_Rubber",  "181819", 0.85, 0.0),
        bore=mat_pbr("M_Bore",      "060607", 0.90, 0.0),
        hazard=mat_pbr("M_Hazard",  "d48b1c", 0.45, 0.15),
        frost=mat_pbr("M_Frost",    "cadbe6", 0.35, 0.55),
        titanium=mat_pbr("M_Titan", "202530", 0.26, 0.82),
        amber=mat_pbr("M_GlowAmber",   "ffaa28", 0.18, 0.1, "ff9e1a", 4.5),
        arc=mat_pbr("M_GlowArc",       "55d8ff", 0.15, 0.1, "44d0ff", 5.5),
        heat=mat_pbr("M_GlowHeat",     "ff5822", 0.20, 0.2, "ff4a14", 3.2),
        cryo=mat_pbr("M_GlowCryo",     "66f0ff", 0.12, 0.1, "40e8ff", 5.0),
        void=mat_pbr("M_GlowVoid",     "b45cff", 0.10, 0.1, "9d3dff", 6.5),
        gold_e=mat_pbr("M_GlowGold",   "ffd868", 0.12, 0.2, "ffc840", 5.5),
        emerald=mat_pbr("M_GlowGreen", "46e888", 0.18, 0.1, "32dd78", 3.5),
    )


def finish(ob, bevel=0.45, seg=1, angle=34):
    if bevel:
        m = ob.modifiers.new("bev", "BEVEL")
        m.width = bevel / 1000.0
        m.segments = seg
        m.limit_method = "ANGLE"
        m.angle_limit = math.radians(36)
        eow.apply_modifiers(ob)
    for p in ob.data.polygons:
        p.use_smooth = True
    ob.data.set_sharp_from_angle(angle=math.radians(angle))
    return ob


def rings(name, loops, mat):
    n = len(loops[0])
    verts = [v for lp in loops for v in lp]
    faces = [list(range(n))[::-1], [(len(loops) - 1) * n + i for i in range(n)]]
    for k in range(len(loops) - 1):
        for i in range(n):
            a, b = k * n + i, k * n + (i + 1) % n
            faces.append([a, b, b + n, a + n])
    return eow.mesh_object(name, verts, faces, mat)


def prism(name, pts, width, mat, w=0.0, bevel=0.5):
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


def cyl(name, f0, f1, r0, mat, u=55.0, w=0.0, seg=20, bevel=0.3, r1=None):
    r1 = r0 if r1 is None else r1
    loops = [[P(f, u + r * math.sin(2 * math.pi * i / seg), w + r * math.cos(2 * math.pi * i / seg))
              for i in range(seg)] for f, r in ((f0, r0), (f1, r1))]
    return finish(rings(name, loops, mat), bevel)


def pin(name, f, u, r, w0, w1, mat, seg=14, bevel=0.25):
    loops = [[P(f + r * math.cos(2 * math.pi * i / seg), u + r * math.sin(2 * math.pi * i / seg), w)
              for i in range(seg)] for w in (w0, w1)]
    return finish(rings(name, loops, mat), bevel)


def tube(name, a, b, r, mat, seg=12):
    a, b = Vector(a), Vector(b)
    d = b - a
    x = d.orthogonal().normalized()
    y = d.normalized().cross(x)
    loops = [[p + (x * math.cos(2 * math.pi * i / seg) + y * math.sin(2 * math.pi * i / seg)) * (r / 1000.0)
              for i in range(seg)] for p in (a, b)]
    return finish(rings(name, loops, mat), 0.0)


def torus_ring(name, f, u, w, R, r, mat, axis="f", seg_major=28, seg_minor=10):
    """Ring centered at (f,u,w); axis='f' wraps around forward bore, 'u' vertical, 'w' sideways."""
    loops = []
    for i in range(seg_major):
        th = 2 * math.pi * i / seg_major
        ct, st = math.cos(th), math.sin(th)
        lp = []
        for j in range(seg_minor):
            ph = 2 * math.pi * j / seg_minor
            cp, sp = math.cos(ph), math.sin(ph)
            rr = R + r * cp
            if axis == "f":
                lp.append(P(f + r * sp, u + rr * st, w + rr * ct))
            elif axis == "u":
                lp.append(P(f + rr * ct, u + r * sp, w + rr * st))
            else:
                lp.append(P(f + rr * ct, u + rr * st, w + r * sp))
        loops.append(lp)
    # Close major loop manually
    verts = [v for lp in loops for v in lp]
    faces = []
    for i in range(seg_major):
        ni = (i + 1) % seg_major
        for j in range(seg_minor):
            nj = (j + 1) % seg_minor
            faces.append([i * seg_minor + j, ni * seg_minor + j, ni * seg_minor + nj, i * seg_minor + nj])
    return finish(eow.mesh_object(name, verts, faces, mat), 0.0)


def add_pistol_grip(parts, M, f0=-36, u0=-10):
    parts.append(prism("grip", [(f0, u0 + 26), (f0 + 36, u0 + 26), (f0 + 20, u0 - 78), (f0 - 16, u0 - 74)], 28, M["rubber"], bevel=3.0))
    parts.append(prism("grip_cap", [(f0 - 16, u0 - 74), (f0 + 20, u0 - 78), (f0 + 18, u0 - 85), (f0 - 18, u0 - 80)], 30, M["brass"], bevel=0.6))
    parts.append(prism("tguard", [(f0 + 28, u0 + 24), (f0 + 82, u0 + 24), (f0 + 86, u0 - 8), (f0 + 30, u0 - 8), (f0 + 30, u0 - 1), (f0 + 78, u0 - 1), (f0 + 76, u0 + 18), (f0 + 28, u0 + 18)], 10, M["dark"], bevel=0.6))


def finalize(slug, root_name, groups, sockets, render_hero=False, hero_center=(160, 50, 0), hero_dist=1.05):
    root = eow.empty(root_name)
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
    for sname, (f, u, w), par_key in sockets:
        par = obs[par_key] if par_key else root
        bpy.context.view_layer.update()
        e = eow.empty(sname, parent=par)
        e.matrix_parent_inverse = par.matrix_world.inverted()
        e.location = P(f, u, w)
    eow.export_glb(os.path.join(ASSET, f"{slug}.glb"))
    eow.save_blend(os.path.join(ASSET, f"{slug}.blend"))
    st = eow.stats(list(obs.values()))
    eow.write_json(os.path.join(ASSET, f"{slug}.stats.json"), st)
    print(f"BUILT {slug}:", st, flush=True)
    if render_hero and os.environ.get("EOW_NORENDER") != "1":
        c = P(*hero_center)
        cam = eow.studio(0.45, c)
        out = os.path.join(ASSET, "previews")
        os.makedirs(out, exist_ok=True)
        eow.shot(cam, os.path.join(out, f"{slug}_hero.png"), (0.85, -0.65, 0.35), c, hero_dist, lens=68, res=(1024, 600))


# ================================================================== 4. TRINCHERA NAILER
def build_nailer():
    eow.reset()
    M = palette()
    body, bolt = [], []
    add_pistol_grip(body, M)
    # Chunky industrial Quake nailgun receiver + compact folding wire stock
    body.append(octa("rec", [(-60, 24, 16, 86, 6), (200, 24, 16, 86, 6), (220, 20, 20, 82, 6)], M["gun"], 0.6))
    body.append(prism("stock_arm", [(-210, 42), (-60, 56), (-60, 74), (-210, 62)], 12, M["dark"], bevel=0.6))
    body.append(octa("butt", [(-228, 16, 6, 68, 4), (-208, 16, 6, 68, 4)], M["rubber"], 1.0))
    # Twin side-by-side pneumatic pressure barrels (Quake Super Nailgun DNA!)
    for sd in (-1, 1):
        body.append(cyl(f"pbar_{sd}", 190, 465, 11.5, M["steel"], u=58, w=sd * 14.5, seg=18))
        body.append(cyl(f"bore_{sd}", 458, 467, 6.2, M["bore"], u=58, w=sd * 14.5, seg=12, bevel=0))
        body.append(cyl(f"res_{sd}", 40, 310, 11.0, M["brass"], u=28, w=sd * 22, seg=16))
        body.append(cyl(f"cap_{sd}", 308, 326, 12.2, M["oxide"], u=28, w=sd * 22, seg=16))
    # Barrel clamp yokes + serrated heavy spike muzzle cage
    for f_y in (260, 355, 435):
        body.append(octa(f"yoke_{f_y}", [(f_y, 30, 38, 76, 6), (f_y + 18, 30, 38, 76, 6)], M["dark"], 0.6))
    body.append(prism("top_rail", [(-40, 85), (195, 85), (185, 97), (-30, 97)], 16, M["dark"], bevel=0.5))
    body.append(box("sight_glow", 172, 184, 96, 106, -3, 3, M["amber"], 0.3))
    # Left-side angled box/strip rail-spike magazine with visible steel spikes protruding!
    body.append(box("mag_body", 85, 155, 36, 70, -108, -22, M["oxide"], 0.8))
    body.append(box("mag_cap",  82, 158, 34, 72, -116, -106, M["dark"], 0.5))
    for k in range(5):
        body.append(cyl(f"nail_{k}", 94 + k * 11, 138 + k * 4, 2.2, M["steel"], u=66, w=-36 - k * 12, seg=8, bevel=0))
    # Reciprocating top striker shuttle (`bolt`)
    bolt.append(octa("shuttle", [(20, 18, 72, 92, 4), (110, 18, 72, 92, 4)], M["oxide"], 0.5))
    bolt.append(pin("shuttle_pin", 65, 82, 4.5, -24, 24, M["brass"], seg=12))
    finalize("trinchera_nailer", "TrincheraNailer", {"body": (body, (0, 0, 0)), "bolt": (bolt, (65, 82, 0))}, [
        ("socket_muzzle", (468, 58, 0), None), ("socket_grip_r", (-18, -38, 0), None), ("socket_grip_l", (250, 24, -12), None),
    ])


# ================================================================== 5. LA VETA LAMP (CARBIDE ARC THROWER)
def build_lamp():
    eow.reset()
    M = palette()
    body, rotor = [], []
    add_pistol_grip(body, M)
    # Pressurised industrial miner's brass carbide generator tank mounted underneath!
    body.append(cyl("carbide_tank", 10, 250, 34.0, M["brass"], u=28, seg=24, bevel=1.8))
    for f_b in (38, 125, 215):
        body.append(cyl(f"tank_strap_{f_b}", f_b, f_b + 14, 36.2, M["dark"], u=28, seg=20, bevel=0.5))
    body.append(cyl("tank_dome", 248, 272, 34.0, M["copper"], u=28, seg=20, bevel=0.8, r1=18.0))
    # Upper ceramic/gunmetal arc receiver + glowing cyan pressure tube along left flank
    body.append(octa("housing", [(-95, 26, 48, 108, 8), (220, 28, 48, 108, 8)], M["gun"], 0.7))
    body.append(cyl("plasma_tube", 20, 210, 7.5, M["arc"], u=80, w=-30, seg=14, bevel=0.3))
    body.append(cyl("pilot_gauge", -25, -5, 13.0, M["emerald"], u=92, w=-22, seg=16, bevel=0.4))
    body.append(octa("butt", [(-195, 18, 20, 88, 6), (-92, 22, 42, 96, 6)], M["wood"], 1.2))
    # Twin copper-wound Tesla induction rings & forked tungsten emitter prongs
    body.append(cyl("emitter_core", 215, 440, 12.0, M["dark"], u=78, seg=18))
    for f_c in (245, 305, 365):
        body.append(torus_ring(f"tesla_{f_c}", f_c, 78, 0, 33, 6.2, M["copper"], axis="f", seg_major=24, seg_minor=10))
    for ang in (0, 120, 240):
        a = math.radians(ang)
        u_p, w_p = 78 + 26 * math.sin(a), 26 * math.cos(a)
        body.append(tube(f"prong_{ang}", P(215, u_p, w_p), P(480, 78 + 14 * math.sin(a), 14 * math.cos(a)), 4.6, M["steel"], 10))
        body.append(cyl(f"tip_{ang}", 472, 492, 5.2, M["arc"], u=78 + 14 * math.sin(a), w=14 * math.cos(a), seg=10, r1=1.8))
    # Spinning central arc-exciter rotor (`rotor`)
    rotor.append(cyl("rotor_hub", 390, 448, 16.0, M["arc"], u=78, seg=16))
    for ang in (0, 90, 180, 270):
        a = math.radians(ang)
        rotor.append(tube(f"fin_{ang}", P(418, 78, 0), P(418, 78 + 24 * math.sin(a), 24 * math.cos(a)), 3.2, M["brass"], 8))
    finalize("la_veta_lamp", "LaVetaLamp", {"body": (body, (0, 0, 0)), "rotor": (rotor, (418, 78, 0))}, [
        ("socket_muzzle", (495, 78, 0), None), ("socket_grip_r", (-18, -38, 0), None), ("socket_grip_l", (145, 2, -18), None),
    ])


# ================================================================== 6. SPANISH PEAKS TWINS (TWIN ROTARY DRILL CANNON)
def build_twins():
    eow.reset()
    M = palette()
    body, bar_l, bar_r = [], [], []
    # Heavy cradle housing, twin rear handles, underslung brass ammo drum & carry handle
    body.append(octa("cradle", [(-70, 56, -4, 96, 12), (235, 58, -4, 96, 12)], M["dark"], 0.8))
    body.append(octa("arm_top", [(-40, 46, 92, 114, 8), (195, 46, 92, 114, 8)], M["gun"], 0.6))
    # Carry handle arch
    body.append(tube("carry_1", P(10, 112, 0), P(25, 152, 0), 7.5, M["steel"], 10))
    body.append(tube("carry_2", P(25, 152, 0), P(175, 152, 0), 8.5, M["rubber"], 12))
    body.append(tube("carry_3", P(175, 152, 0), P(190, 112, 0), 7.5, M["steel"], 10))
    # Underslung massive brass ammunition drum
    body.append(pin("drum_mag", 105, -24, 48.0, -56, 56, M["brass"], seg=24, bevel=1.5))
    body.append(pin("drum_hub", 105, -24, 18.0, -61, 61, M["oxide"], seg=16))
    add_pistol_grip(body, M, f0=-58, u0=-16)
    # Glowing heat radiator vents along both flanks
    for sd in (-1, 1):
        for k in range(5):
            body.append(box(f"heat_{sd}_{k}", 25 + k * 34, 46 + k * 34, 34, 62, sd * 56, sd * 62, M["heat"], 0.3))
        # Protective half-shrouds around twin barrel banks
        body.append(octa(f"collar_{sd}", [(230, 32, 18, 86, 10), (262, 32, 18, 86, 10)], M["brass"], 0.6))
    # Two counter-spinning 3-barrel rotary drill clusters (`barrel_l` at w=-30, `barrel_r` at w=+30)
    for target, w_c, tag in ((bar_l, -30.0, "l"), (bar_r, 30.0, "r")):
        target.append(cyl(f"shaft_{tag}", 230, 565, 8.0, M["dark"], u=52, w=w_c, seg=12))
        for f_d in (285, 420, 540):
            target.append(cyl(f"disc_{tag}_{f_d}", f_d, f_d + 14, 24.5, M["gun"], u=52, w=w_c, seg=18, bevel=0.5))
        for k in range(3):
            a = math.radians(k * 120 + (0 if tag == "l" else 60))
            u_b, w_b = 52 + 15.0 * math.sin(a), w_c + 15.0 * math.cos(a)
            target.append(cyl(f"b_{tag}_{k}", 235, 585, 7.2, M["steel"], u=u_b, w=w_b, seg=14, bevel=0.3))
            target.append(cyl(f"bm_{tag}_{k}", 578, 587, 4.2, M["bore"], u=u_b, w=w_b, seg=10, bevel=0))
    finalize("spanish_peaks_twins", "SpanishPeaksTwins", {
        "body": (body, (0, 0, 0)), "barrel_l": (bar_l, (240, 52, -30)), "barrel_r": (bar_r, (240, 52, 30)),
    }, [
        ("socket_muzzle", (590, 52, 0), None), ("socket_grip_r", (-38, -42, 0), None), ("socket_grip_l", (110, 146, -12), None),
    ])


# ================================================================== 7. RATON THUMPER (SEISMIC MORTAR LAUNCHER)
def build_thumper():
    eow.reset()
    M = palette()
    body, drum = [], []
    add_pistol_grip(body, M, f0=-46)
    # Chunky wood buttstock + brass buttplate
    body.append(octa("stock", [(-290, 20, -48, 52, 7), (-105, 19, 8, 66, 6), (-45, 20, 18, 74, 6)], M["wood"], 1.0))
    body.append(octa("bplate", [(-302, 20, -49, 53, 7), (-288, 21, -49, 53, 7)], M["brass"], 0.6))
    # Rear shield & front yoke straddling the big 6-chamber revolving seismic drum!
    body.append(octa("rear_blk", [(-48, 34, 14, 96, 10), (35, 34, 14, 96, 10)], M["gun"], 0.8))
    body.append(octa("front_blk", [(175, 34, 14, 96, 10), (225, 34, 14, 96, 10)], M["gun"], 0.8))
    body.append(prism("top_strap", [(25, 86), (195, 86), (195, 102), (25, 102)], 24, M["dark"], bevel=0.6))
    body.append(prism("bot_strap", [(25, -24), (195, -24), (195, -8), (25, -8)], 24, M["dark"], bevel=0.6))
    # Wide-bore fluted octagonal mortar barrel + brass reinforcing bands + hazard muzzle collar
    body.append(cyl("barrel", 215, 495, 28.5, M["dark"], u=66, seg=12, bevel=0.6))
    body.append(cyl("bore",   475, 498, 21.5, M["bore"], u=66, seg=16, bevel=0))
    body.append(cyl("mband",  458, 486, 32.0, M["hazard"], u=66, seg=16, bevel=0.7))
    body.append(cyl("bcollar", 295, 322, 31.5, M["brass"], u=66, seg=16, bevel=0.6))
    # Flip-up brass ladder quadrant sight
    body.append(prism("quad_l", [(245, 96), (258, 96), (255, 146), (245, 146)], 4, M["brass"], w=-14, bevel=0.3))
    body.append(prism("quad_r", [(245, 96), (258, 96), (255, 146), (245, 146)], 4, M["brass"], w=14, bevel=0.3))
    for u_r in (110, 124, 138):
        body.append(box(f"rung_{u_r}", 246, 254, u_r, u_r + 3.5, -14, 14, M["amber"] if u_r == 124 else M["brass"], 0.2))
    # Vertical foregrip
    body.append(cyl("fgrip", 265, 295, 14.0, M["rubber"], u=28, seg=12))
    body.append(tube("fgrip_bar", P(280, 34, 0), P(280, -34, 0), 13.0, M["wood"], 14))
    # 6-chamber revolving seismic drum (`drum` centered at f=105, u=36)
    drum.append(cyl("drum_core", 38, 172, 26.0, M["dark"], u=36, seg=18))
    for k in range(6):
        a = math.radians(k * 60 + 90)
        u_c, w_c = 36 + 30.0 * math.sin(a), 30.0 * math.cos(a)
        drum.append(cyl(f"ch_{k}", 42, 168, 17.5, M["brass"] if k % 2 == 0 else M["gun"], u=u_c, w=w_c, seg=14, bevel=0.6))
        drum.append(cyl(f"chg_{k}", 156, 172, 12.5, M["oxide"], u=u_c, w=w_c, seg=12, bevel=0.4))
    finalize("raton_thumper", "RatonThumper", {"body": (body, (0, 0, 0)), "drum": (drum, (105, 36, 0))}, [
        ("socket_muzzle", (502, 66, 0), None), ("socket_grip_r", (-26, -42, 0), None), ("socket_grip_l", (280, -10, -8), None),
    ])


# ================================================================== 8. RING AUGER (SAW-RING RICOCHET LAUNCHER)
def build_auger():
    eow.reset()
    M = palette()
    body, ring = [], []
    add_pistol_grip(body, M)
    body.append(octa("rec", [(-125, 28, 18, 84, 7), (155, 32, 18, 84, 7)], M["titanium"], 0.7))
    body.append(octa("stock", [(-255, 18, -14, 62, 6), (-120, 24, 18, 76, 6)], M["dark"], 0.8))
    # Vertical circular ring-hopper magazine under front receiver
    body.append(pin("hopper", 95, 22, 48.0, -16, 16, M["gun"], seg=24, bevel=0.8))
    body.append(pin("hopper_trim", 95, 22, 34.0, -18, 18, M["brass"], seg=18, bevel=0.4))
    # Open twin horizontal magnetic accelerator rails with glowing amber plasma strips!
    for sd in (-1, 1):
        body.append(octa(f"rail_{sd}", [(150, 11, 46, 76, 3), (520, 9, 50, 72, 3)], M["gun"], 0.5))
        # Shift rail outward along w by building via box
        bpy.data.objects.remove(body.pop())
        body.append(box(f"rail_b_{sd}", 145, 515, 48, 74, sd * 34, sd * 52, M["gun"], 0.6))
        body.append(box(f"coil_{sd}",   165, 495, 56, 66, sd * 29, sd * 35, M["amber"], 0.3))
        for k in range(5):
            fk = 185 + k * 70
            body.append(box(f"fin_{sd}_{k}", fk, fk + 22, 44, 78, sd * 48, sd * 60, M["brass"], 0.4))
    # Rear return-catch magnetic funnel arch
    body.append(prism("catch_arch", [(140, 74), (170, 74), (165, 108), (145, 108)], 96, M["dark"], bevel=0.6))
    body.append(box("catch_led", 142, 168, 96, 104, -36, 36, M["amber"], 0.3))
    # Visible spinning notched tungsten saw-ring loaded between the rails (`ring`, centered at f=335, u=61)
    ring.append(torus_ring("saw_rim", 335, 61, 0, 52, 4.5, M["steel"], axis="u", seg_major=28, seg_minor=8))
    ring.append(torus_ring("saw_hot", 335, 61, 0, 58, 2.2, M["amber"], axis="u", seg_major=28, seg_minor=6))
    for k in range(8):
        a = math.radians(k * 45)
        ring.append(tube(f"tooth_{k}", P(335 + 48 * math.cos(a), 61, 48 * math.sin(a)),
                         P(335 + 64 * math.cos(a + 0.14), 61, 64 * math.sin(a + 0.14)), 3.2, M["amber"], 6))
    finalize("ring_auger", "RingAuger", {"body": (body, (0, 0, 0)), "ring": (ring, (335, 61, 0))}, [
        ("socket_muzzle", (525, 61, 0), None), ("socket_grip_r", (-18, -38, 0), None), ("socket_grip_l", (220, 40, -34), None),
    ])


# ================================================================== 9. KUIPER LANCE (CRYO BEAM RIFLE)
def build_kuiper():
    eow.reset()
    M = palette()
    body, lens = [], []
    add_pistol_grip(body, M)
    # Sleek frosted-white & dark-titanium cryogenic chassis
    body.append(octa("stock", [(-300, 17, -34, 48, 6), (-85, 19, 14, 72, 6)], M["frost"], 0.9))
    body.append(octa("butt",  [(-315, 17, -35, 49, 6), (-298, 18, -35, 49, 6)], M["dark"], 0.8))
    body.append(octa("rec",   [(-90, 24, 18, 92, 7), (260, 24, 18, 92, 7)], M["titanium"], 0.7))
    body.append(octa("shroud", [(80, 28, 72, 102, 6), (255, 26, 72, 98, 6)], M["frost"], 0.6))
    # Triple glowing liquid-nitrogen cryo vials along flanks + top cryo chamber
    for sd in (-1, 1):
        for k in range(3):
            fk = 45 + k * 66
            body.append(cyl(f"vial_{sd}_{k}", fk, fk + 50, 9.5, M["cryo"], u=54, w=sd * 28, seg=14, bevel=0.4))
            body.append(cyl(f"vcap_{sd}_{k}", fk - 4, fk + 4, 11.2, M["steel"], u=54, w=sd * 28, seg=14))
            body.append(cyl(f"vcap2_{sd}_{k}", fk + 46, fk + 54, 11.2, M["steel"], u=54, w=sd * 28, seg=14))
    # Long forked cryogenic emitter lance + frosted radiator cooling fins
    body.append(cyl("lance_core", 250, 620, 9.0, M["cryo"], u=66, seg=16))
    for k in range(9):
        fk = 285 + k * 30
        body.append(octa(f"rad_{k}", [(fk, 22, 46, 86, 8), (fk + 7, 22, 46, 86, 8)], M["frost"], 0.3))
    for sd in (-1, 1):
        body.append(tube(f"fork_{sd}", P(255, 66, sd * 24), P(655, 66, sd * 13), 5.2, M["steel"], 10))
        body.append(cyl(f"fork_tip_{sd}", 648, 672, 4.8, M["cryo"], u=66, w=sd * 13, seg=10, r1=1.4))
    # Top holographic cryo optic rail
    body.append(prism("optic", [(10, 98), (165, 98), (155, 122), (20, 122)], 18, M["dark"], bevel=0.6))
    body.append(box("optic_glow", 14, 160, 106, 114, -10, 10, M["cryo"], 0.2))
    # Spinning cryo focus ring (`lens`, centered at f=575, u=66)
    lens.append(torus_ring("focus_ring", 575, 66, 0, 26, 4.2, M["steel"], axis="f", seg_major=24, seg_minor=8))
    for ang in (0, 120, 240):
        a = math.radians(ang)
        lens.append(tube(f"prism_{ang}", P(575, 66 + 24 * math.sin(a), 24 * math.cos(a)),
                         P(596, 66 + 13 * math.sin(a), 13 * math.cos(a)), 3.2, M["cryo"], 8))
    finalize("kuiper_lance", "KuiperLance", {"body": (body, (0, 0, 0)), "lens": (lens, (575, 66, 0))}, [
        ("socket_muzzle", (676, 66, 0), None), ("socket_grip_r", (-18, -38, 0), None), ("socket_grip_l", (230, 14, -8), None),
    ])


# ================================================================== 0. VECTOR STATE RAY (SPACETIME SUPERWEAPON!)
def build_vector_ray():
    eow.reset()
    M = palette()
    body, core, gyro_a, gyro_b = [], [], [], []
    add_pistol_grip(body, M, f0=-56, u0=-16)
    # Massive industrial BFG-class containment chassis
    body.append(octa("hull", [
        (-135, 48, -10, 112, 14),
        ( -40, 58, -14, 122, 16),
        ( 220, 62, -14, 126, 16),
        ( 265, 52,  -4, 118, 16),
    ], M["titanium"], 1.0))
    # Heavy ribbed capacitor banks & glowing violet spacetime cells on both sides!
    for sd in (-1, 1):
        body.append(box(f"cap_frame_{sd}", -20, 205, 16, 94, sd * 56, sd * 72, M["dark"], 0.8))
        for k in range(4):
            fk = 0 + k * 48
            body.append(cyl(f"cell_{sd}_{k}", fk, fk + 34, 11.5, M["void"], u=56, w=sd * 70, seg=14, bevel=0.4))
            body.append(cyl(f"cbr_{sd}_{k}", fk + 33, fk + 40, 12.8, M["brass"], u=56, w=sd * 70, seg=14))
    # Top dorsal telemetry spine + brass heatsink louvers
    body.append(octa("spine", [(-110, 26, 116, 142, 7), (235, 28, 120, 146, 7)], M["gun"], 0.7))
    body.append(box("spine_bus", -85, 215, 142, 149, -6, 6, M["gold_e"], 0.3))
    for k in range(6):
        fk = -65 + k * 44
        body.append(box(f"louver_{k}", fk, fk + 16, 134, 152, -24, 24, M["brass"], 0.4))
    # Front carry/stabilizer loop on left side
    body.append(tube("stab_l1", P(95, 2, -58), P(95, -24, -58), 9.0, M["steel"], 10))
    body.append(tube("stab_l2", P(95, -24, -58), P(225, -24, -58), 10.5, M["rubber"], 12))
    body.append(tube("stab_l3", P(225, -24, -58), P(225, 2, -58), 9.0, M["steel"], 10))

    # Three massive angled emitter prongs extending forward around the floating singularity core!
    for idx, ang in enumerate((90, 210, 330)):
        a = math.radians(ang)
        su, sw = math.sin(a), math.cos(a)
        p0 = P(245, 58 + 50 * su, 50 * sw)
        p1 = P(430, 58 + 74 * su, 74 * sw)
        p2 = P(575, 58 + 44 * su, 44 * sw)
        body.append(tube(f"prong_a_{idx}", p0, p1, 13.0, M["gun"], 10))
        body.append(tube(f"prong_b_{idx}", p1, p2, 10.5, M["steel"], 10))
        body.append(tube(f"prong_g_{idx}", P(275, 58 + 46 * su, 46 * sw), P(555, 58 + 38 * su, 38 * sw), 4.2, M["void"], 8))
        body.append(cyl(f"prong_cap_{idx}", 568, 594, 9.0, M["gold_e"], u=58 + 44 * su, w=44 * sw, seg=12, r1=3.0))

    # Suspended spacetime singularity core (`core` at f=435, u=58, w=0)
    # Build faceted octahedron/icosphere core
    me = bpy.data.meshes.new("singularity_core")
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.026)
    bmesh.ops.translate(bm, verts=bm.verts, vec=P(435, 58, 0))
    bm.to_mesh(me); bm.free()
    me.materials.append(M["void"])
    core_ob = bpy.data.objects.new("singularity_core", me)
    eow.link(core_ob)
    core.append(core_ob)
    core.append(torus_ring("core_halo", 435, 58, 0, 34, 3.2, M["gold_e"], axis="u", seg_major=24, seg_minor=8))

    # Two counter-rotating gyroscopic brass/violet containment rings (`gyro_a`, `gyro_b`)
    gyro_a.append(torus_ring("gyro_outer", 435, 58, 0, 56, 4.6, M["brass"], axis="f", seg_major=32, seg_minor=10))
    gyro_a.append(torus_ring("gyro_outer_e", 435, 58, 0, 51, 2.0, M["void"], axis="f", seg_major=28, seg_minor=6))
    gyro_b.append(torus_ring("gyro_inner", 435, 58, 0, 44, 4.0, M["steel"], axis="w", seg_major=28, seg_minor=8))
    gyro_b.append(torus_ring("gyro_inner_e", 435, 58, 0, 40, 1.8, M["gold_e"], axis="w", seg_major=24, seg_minor=6))

    finalize("vector_state_ray", "VectorStateRay", {
        "body": (body, (0, 0, 0)),
        "core": (core, (435, 58, 0)),
        "gyro_a": (gyro_a, (435, 58, 0)),
        "gyro_b": (gyro_b, (435, 58, 0)),
    }, [
        ("socket_muzzle", (598, 58, 0), None), ("socket_grip_r", (-36, -42, 0), None), ("socket_grip_l", (160, -24, -58), None),
    ], render_hero=True, hero_center=(220, 62, 0), hero_dist=1.35)


if __name__ == "__main__":
    wanted = set(sys.argv[1:]) if len(sys.argv) > 1 else None
    builders = [
        ("trinchera_nailer", build_nailer),
        ("la_veta_lamp", build_lamp),
        ("spanish_peaks_twins", build_twins),
        ("raton_thumper", build_thumper),
        ("ring_auger", build_auger),
        ("kuiper_lance", build_kuiper),
        ("vector_state_ray", build_vector_ray),
    ]
    for slug, fn in builders:
        if not wanted or slug in wanted:
            fn()
    print("ALL ARSENAL WEAPONS COMPLETE", flush=True)
