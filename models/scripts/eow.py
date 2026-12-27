"""Shared Ethics of War asset-pipeline helpers (Blender 4.5 LTS, bpy only + numpy).

Authoring space: metres, Z up, asset forward = Blender -Y  ->  Babylon +Z.
Asset right = Blender -X  ->  Babylon +X.
"""
import json, math, os
import bpy, bmesh
from mathutils import Vector, Matrix

QUICK = os.environ.get("EOW_QUICK") == "1"


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.unit_settings.system = "METRIC"
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.render.fps = 30


def link(ob, parent=None):
    bpy.context.scene.collection.objects.link(ob)
    if parent:
        ob.parent = parent
    return ob


def empty(name, loc=(0, 0, 0), parent=None, size=0.01):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = size
    link(e)
    if parent:
        e.parent = parent
        bpy.context.view_layer.update()
        e.matrix_parent_inverse = parent.matrix_world.inverted()
    e.location = loc
    return e


def mesh_object(name, verts, faces, mat=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [list(f) for f in faces])
    me.validate()
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    link(ob)
    if mat:
        me.materials.append(mat)
    return ob


def select_only(obs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]


def apply_modifiers(ob):
    select_only([ob])
    for m in list(ob.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)


def join(obs, name):
    select_only(obs)
    if len(obs) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    ob.data.name = name
    return ob


# ---------------------------------------------------------------- materials
def _n(nt, kind, **kw):
    node = nt.nodes.new(kind)
    for k, v in kw.items():
        setattr(node, k, v)
    return node


def srgb(hexstr):
    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return tuple(lin(int(hexstr[i:i + 2], 16) / 255) for i in (0, 2, 4)) + (1.0,)


def surface(name, base, rough, metal, *, wear=None, wear_amount=0.0, grime=None, grime_amount=0.0,
            noise_scale=60.0, variation=0.12, bump=0.0, bump_scale=900.0, bevel=0.0006, attr=None):
    """Procedural source material. Baked to textures before export.

    attr: name of a colour attribute that supplies the base colour instead of `base`.
    """
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    L = nt.links.new
    out = _n(nt, "ShaderNodeOutputMaterial")
    bsdf = _n(nt, "ShaderNodeBsdfPrincipled", name="bsdf")
    geo = _n(nt, "ShaderNodeNewGeometry")
    tc = _n(nt, "ShaderNodeTexCoord")

    def noise(scale, detail=6.0, rough_=0.6):
        t = _n(nt, "ShaderNodeTexNoise")
        t.inputs["Scale"].default_value = scale
        t.inputs["Detail"].default_value = detail
        t.inputs["Roughness"].default_value = rough_
        L(tc.outputs["Object"], t.inputs["Vector"])
        return t.outputs["Fac"]

    def math_(op, a, b=None, clamp=False):
        nd = _n(nt, "ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                nd.inputs[i].default_value = v
            else:
                L(v, nd.inputs[i])
        return nd.outputs[0]

    def mix(fac, a, b, blend="MIX"):
        nd = _n(nt, "ShaderNodeMix", data_type="RGBA", blend_type=blend)
        if isinstance(fac, (int, float)):
            nd.inputs[0].default_value = fac
        else:
            L(fac, nd.inputs[0])
        for idx, v in ((6, a), (7, b)):
            if isinstance(v, tuple):
                nd.inputs[idx].default_value = v
            else:
                L(v, nd.inputs[idx])
        return nd.outputs[2]

    def ramp(src, lo, hi):
        return math_("DIVIDE", math_("SUBTRACT", src, lo), hi - lo, clamp=True)

    if attr:
        a = _n(nt, "ShaderNodeAttribute", attribute_name=attr)
        col = a.outputs["Color"]
    else:
        col = base
    # large tonal variation
    v = math_("ADD", math_("MULTIPLY", math_("SUBTRACT", noise(noise_scale), 0.5), variation * 3), 1.0)
    hsv = _n(nt, "ShaderNodeHueSaturation")
    if isinstance(col, tuple):
        hsv.inputs["Color"].default_value = col
    else:
        L(col, hsv.inputs["Color"])
    L(v, hsv.inputs["Value"])
    col = hsv.outputs["Color"]
    r = math_("ADD", math_("MULTIPLY", math_("SUBTRACT", noise(noise_scale * 2.3), 0.5), 0.35), rough, clamp=True)
    mt = metal

    if grime:
        g = math_("MULTIPLY", ramp(noise(noise_scale * 0.55, 10, 0.7), 0.50, 0.66), grime_amount)
        col = mix(g, col, grime)
        r = math_("ADD", r, math_("MULTIPLY", g, 0.3), clamp=True)
        if metal:
            mt = math_("SUBTRACT", metal, math_("MULTIPLY", g, 0.7), clamp=True)
    if wear:
        bv = _n(nt, "ShaderNodeBevel", samples=8)
        bv.inputs["Radius"].default_value = 0.0016
        dot = _n(nt, "ShaderNodeVectorMath", operation="DOT_PRODUCT")
        L(bv.outputs["Normal"], dot.inputs[0])
        L(geo.outputs["Normal"], dot.inputs[1])
        edge = ramp(math_("SUBTRACT", 1.0, dot.outputs["Value"]), 0.015, 0.12)
        breakup = ramp(noise(280, 8, 0.75), 0.42, 0.6)
        scratch = ramp(noise(520, 2, 0.5), 0.70, 0.75)
        w = math_("MULTIPLY", math_("ADD", math_("MULTIPLY", edge, breakup), math_("MULTIPLY", scratch, 0.18), clamp=True), wear_amount)
        col = mix(w, col, wear)
        r = math_("SUBTRACT", r, math_("MULTIPLY", w, 0.18), clamp=True)

    for sock, val in (("Base Color", col), ("Roughness", r), ("Metallic", mt)):
        if isinstance(val, (int, float, tuple)):
            bsdf.inputs[sock].default_value = val
        else:
            L(val, bsdf.inputs[sock])

    normal = None
    if bevel:
        bn = _n(nt, "ShaderNodeBevel", samples=8)
        bn.inputs["Radius"].default_value = bevel
        normal = bn.outputs["Normal"]
    if bump:
        bp = _n(nt, "ShaderNodeBump")
        bp.inputs["Strength"].default_value = 1.0
        bp.inputs["Distance"].default_value = bump
        L(noise(bump_scale, 2, 0.4), bp.inputs["Height"])
        if normal:
            L(normal, bp.inputs["Normal"])
        normal = bp.outputs["Normal"]
    if normal:
        L(normal, bsdf.inputs["Normal"])
    L(bsdf.outputs[0], out.inputs["Surface"])
    m["rm"] = True
    return m


# ---------------------------------------------------------------- UV + bake
def unwrap(obs, margin=0.003):
    select_only(obs)
    for o in obs:
        while o.data.uv_layers:
            o.data.uv_layers.remove(o.data.uv_layers[0])
        o.data.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(62), island_margin=margin)
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(margin=margin)
    bpy.ops.object.mode_set(mode="OBJECT")


def bake(obs, prefix, size, texdir, matname):
    """Bake procedural materials of `obs` (sharing one UV atlas) into PBR maps and
    replace them with a single glTF-friendly material."""
    if QUICK:
        size //= 4
    size = int(os.environ.get("EOW_TEX", size))   # sandbox override: explicit bake resolution
    scene = bpy.context.scene
    mats = {s.material for o in obs for s in o.material_slots if s.material}

    def image(tag, data):
        im = bpy.data.images.new(f"T_{prefix}_{tag}", size, size, alpha=False)
        if data:
            im.colorspace_settings.name = "Non-Color"
        return im

    images = {"BaseColor": image("BaseColor", False), "ORM": image("ORM", True), "Normal": image("Normal", True)}
    ao = image("AO", True)

    def target(im):
        for m in mats:
            nt = m.node_tree
            node = nt.nodes.get("baketarget") or nt.nodes.new("ShaderNodeTexImage")
            node.name = "baketarget"
            node.image = im
            nt.nodes.active = node

    def run(kind, im, samples):
        target(im)
        scene.cycles.samples = samples
        for i, o in enumerate(obs):
            select_only([o])
            bpy.ops.object.bake(type=kind, use_clear=(i == 0), margin=8)

    def emit_from(fn):
        restore = []
        for m in mats:
            nt = m.node_tree
            bsdf = nt.nodes["bsdf"]
            out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
            em = nt.nodes.new("ShaderNodeEmission")
            fn(nt, bsdf, em)
            nt.links.new(em.outputs[0], out.inputs["Surface"])
            restore.append((nt, bsdf, out, em))
        return restore

    def undo(restore):
        for nt, bsdf, out, em in restore:
            nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
            nt.nodes.remove(em)

    def source(nt, sock, dest):
        if sock.is_linked:
            nt.links.new(sock.links[0].from_socket, dest)
        else:
            v = sock.default_value
            dest.default_value = v if hasattr(v, "__len__") else (v if dest.type == "VALUE" else (v, v, v, 1))

    r = emit_from(lambda nt, b, em: source(nt, b.inputs["Base Color"], em.inputs["Color"]))
    run("EMIT", images["BaseColor"], 8)
    undo(r)

    def rm(nt, b, em):
        c = nt.nodes.new("ShaderNodeCombineColor")
        source(nt, b.inputs["Roughness"], c.inputs[1])
        source(nt, b.inputs["Metallic"], c.inputs[2])
        nt.links.new(c.outputs[0], em.inputs["Color"])

    r = emit_from(rm)
    run("EMIT", images["ORM"], 8)
    undo(r)
    run("NORMAL", images["Normal"], 8)
    if not scene.world:
        scene.world = bpy.data.worlds.new("w")
    scene.world.light_settings.distance = 0.05
    run("AO", ao, 24)

    import numpy as np
    orm = np.empty(size * size * 4, np.float32)
    occ = np.empty(size * size * 4, np.float32)
    images["ORM"].pixels.foreach_get(orm)
    ao.pixels.foreach_get(occ)
    orm[0::4] = np.clip(occ[0::4], 0, 1) * 0.75 + 0.25
    images["ORM"].pixels.foreach_set(orm)
    bpy.data.images.remove(ao)

    os.makedirs(texdir, exist_ok=True)
    save_maps(images, prefix, texdir)

    m = bpy.data.materials.new(matname)
    m.use_nodes = True
    nt = m.node_tree
    L = nt.links.new
    bsdf = nt.nodes["Principled BSDF"]

    def tex(im):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = im
        return t

    L(tex(images["BaseColor"]).outputs["Color"], bsdf.inputs["Base Color"])
    ormt = tex(images["ORM"])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    L(ormt.outputs["Color"], sep.inputs[0])
    L(sep.outputs[1], bsdf.inputs["Roughness"])
    L(sep.outputs[2], bsdf.inputs["Metallic"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    L(tex(images["Normal"]).outputs["Color"], nm.inputs["Color"])
    L(nm.outputs[0], bsdf.inputs["Normal"])
    group = bpy.data.node_groups.get("glTF Material Output")
    if not group:
        group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    gn = nt.nodes.new("ShaderNodeGroup")
    gn.node_tree = group
    L(sep.outputs[0], gn.inputs["Occlusion"])
    for o in obs:
        o.data.materials.clear()
        o.data.materials.append(m)
        for p in o.data.polygons:
            p.material_index = 0
    return m


def save_maps(images, prefix, texdir):
    """Normals stay lossless PNG; colour and ORM are high-quality JPEG."""
    os.makedirs(texdir, exist_ok=True)
    for tag, im in images.items():
        fmt, ext = ("PNG", "png") if tag == "Normal" else ("JPEG", "jpg")
        im.filepath_raw = os.path.join(texdir, f"T_{prefix}_{tag}.{ext}")
        im.file_format = fmt
        im.save(quality=92)
        im.source = "FILE"
        im.reload()


def save_blend(path):
    """Save with textures referenced by relative path, not packed."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)


def export_glb(path, animations=False, selection=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", export_yup=True, export_texcoords=True, export_normals=True,
        export_tangents=True, export_materials="EXPORT", export_image_format="AUTO", export_skins=True,
        export_animations=animations, export_animation_mode="ACTIONS", export_force_sampling=True,
        export_anim_slide_to_zero=True, export_cameras=False, export_lights=False, export_apply=False,
        use_selection=selection)
    # Ethics of War sandbox addition: a human-readable .gltf (+ .bin, shared textures/) beside every .glb
    bpy.ops.export_scene.gltf(
        filepath=os.path.splitext(path)[0] + ".gltf", export_format="GLTF_SEPARATE", export_texture_dir="textures",
        export_yup=True, export_texcoords=True, export_normals=True,
        export_tangents=True, export_materials="EXPORT", export_image_format="AUTO", export_skins=True,
        export_animations=animations, export_animation_mode="ACTIONS", export_force_sampling=True,
        export_anim_slide_to_zero=True, export_cameras=False, export_lights=False, export_apply=False,
        use_selection=selection)


def stats(obs):
    tris = verts = 0
    for o in obs:
        o.data.calc_loop_triangles()
        tris += len(o.data.loop_triangles)
        verts += len(o.data.vertices)
    return {"meshes": len(obs), "vertices": verts, "triangles": tris}


def write_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


# ---------------------------------------------------------------- studio renders
def studio(radius, center, bg="44484d"):
    s = bpy.context.scene
    w = s.world or bpy.data.worlds.new("w")
    s.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = srgb(bg)
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
    c = Vector(center)
    lights = []
    for name, d, energy, col, size in (
            ("key", (1.0, -0.8, 1.1), 40, (1.0, 0.93, 0.84), 1.0),
            ("fill", (-1.1, -0.9, 0.2), 16, (0.78, 0.85, 1.0), 1.6),
            ("rim", (-0.5, 1.0, 0.9), 40, (0.85, 0.9, 1.0), 0.6),
            ("top", (0.0, 0.1, 1.6), 18, (1, 1, 1), 1.4),
            ("side", (1.5, 0.3, 0.1), 12, (1.0, 0.96, 0.92), 1.2)):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy * (radius * 3) ** 2
        ld.color = col
        ld.size = size * radius * 3
        o = bpy.data.objects.new(name, ld)
        link(o)
        o.location = c + Vector(d).normalized() * radius * 5
        o.rotation_euler = (c - o.location).to_track_quat("-Z", "Y").to_euler()
        lights.append(o)
    cam = bpy.data.cameras.new("cam")
    co = bpy.data.objects.new("cam", cam)
    link(co)
    s.camera = co
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    return co


def shot(cam, path, direction, center, dist, lens=85, ortho=None, res=(1200, 800), samples=48):
    s = bpy.context.scene
    c = Vector(center)
    cam.location = c + Vector(direction).normalized() * dist
    cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_start = 0.01
    if ortho:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = ortho
    else:
        cam.data.type = "PERSP"
        cam.data.lens = lens
    s.render.resolution_x, s.render.resolution_y = (res[0] // 2, res[1] // 2) if QUICK else res
    s.cycles.samples = 16 if QUICK else samples
    s.cycles.use_denoising = True
    s.render.image_settings.file_format = "PNG"
    s.render.filepath = path
    bpy.ops.render.render(write_still=True)
