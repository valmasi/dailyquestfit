"""Daily Quest Fit 3D hero character (Phase 2, owner 2026-12-15). Runs on a GitHub runner only.

Builds the reusable character everything else animates:
  * body: MakeHuman base mesh via MPFB2 (CC0 asset), young adult male, athletic macros, tan skin
  * rig: MPFB's Rigify human metarig -> generated Rigify control rig, skin bound to the DEF bones
  * muscles: 14 muscle groups stored as smooth per-vertex masks (attributes m_<group>) on the body;
             the skin shader glows each group by a keyable value node "act_<group>" (0..1)
  * outfit matching the 2D character: teal vest with copper trim + zip, black joggers with copper side stripe,
           teal trainers with copper soles, copper wristbands, dark brown hair. Vest and joggers have an "xray"
           value node (0 = solid, 1 = see-through) for the transparent anatomy layer.
  * checks: turnaround renders, a muscle-map render (front/back) and a deep-squat pose render to check skinning.
Writes character.blend + character.json (groups, vertex counts, bones) to the out dir.

  blender -b --factory-startup --python blender/character.py -- <out_dir> [--quick]
"""
import bpy, bmesh, json, math, os, sys, time, importlib
import numpy as np
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["/tmp/char"]
out = ARGS[0]; QUICK = "--quick" in ARGS; BUILD_ONLY = "--build-only" in ARGS
os.makedirs(out, exist_ok=True)
log = {"blender": bpy.app.version_string, "t": {}}
T0 = time.time()
def lap(k): log["t"][k] = round(time.time() - T0, 1); print(f"[{log['t'][k]:7.1f}s] {k}", flush=True)

import addon_utils
MP = next((m.__name__ for m in addon_utils.modules() if m.__name__.endswith(".mpfb")), "bl_ext.user_default.mpfb")
bpy.ops.wm.read_factory_settings(use_empty=True)
addon_utils.enable("rigify", default_set=True); addon_utils.enable(MP, default_set=True)
HS = importlib.import_module(MP + ".services.humanservice").HumanService
TS = importlib.import_module(MP + ".services.targetservice").TargetService
RS = importlib.import_module(MP + ".services.rigservice").RigService

# ---------------------------------------------------------------- body
macro = TS.get_default_macro_info_dict()
macro.update({"gender": 1.0, "age": 0.5, "muscle": 1.0, "weight": 0.55, "height": 0.5, "proportions": 0.8})
if "race" in macro: macro["race"] = {"african": 0.35, "asian": 0.2, "caucasian": 0.45}
log["macro"] = macro
human = HS.create_human(macro_detail_dict=macro)
TS.bake_targets(human)
# LV.1 body as a shape key on the same mesh: the character can morph from slim beginner to the LV.99 build on camera
lv1_macro = dict(macro); lv1_macro.update({"muscle": 0.3, "weight": 0.35})
lv1 = HS.create_human(macro_detail_dict=lv1_macro); TS.bake_targets(lv1)
lv1_co = [v.co.copy() for v in lv1.data.vertices]
bpy.data.objects.remove(lv1, do_unlink=True)
human.shape_key_add(name="Basis"); kb = human.shape_key_add(name="LV1", from_mix=False)
for i, c in enumerate(lv1_co): kb.data[i].co = c
for p in human.data.polygons: p.use_smooth = True
lap("body")

# ---------------------------------------------------------------- rig
meta = HS.add_builtin_rig(human, "rigify.human", import_weights=True)
rig = RS.generate_rigify_rig(meta, name="DQF.rig")
mod = next(m for m in human.modifiers if m.type == "ARMATURE")
renamed = 0
if mod.object != rig:
    mw = human.matrix_world.copy()
    mod.object = rig; human.parent = rig; human.matrix_world = mw
    for g in human.vertex_groups:
        if not g.name.startswith("DEF-") and ("DEF-" + g.name) in rig.data.bones:
            g.name = "DEF-" + g.name; renamed += 1
meta.hide_render = meta.hide_viewport = True
deform = {b.name for b in rig.data.bones if b.use_deform}
log["rig"] = {"bones": len(rig.data.bones), "deform": len(deform), "renamed_groups": renamed,
              "groups_on_def": sum(g.name in deform for g in human.vertex_groups),
              "controls": sorted(b.name for b in rig.pose.bones if b.name in (
                  "torso", "hips", "chest", "foot_ik.L", "foot_ik.R", "hand_ik.L", "hand_ik.R", "upper_arm_fk.L", "thigh_fk.L"))}
lap("rig")

# ---------------------------------------------------------------- per-vertex data (rest pose, world space)
me = human.data
N = len(me.vertices)
co = np.empty(N * 3); me.vertices.foreach_get("co", co); co = co.reshape(N, 3)
M = np.array(human.matrix_world)
co = co @ M[:3, :3].T + M[:3, 3]
nrm = np.empty(N * 3); me.vertices.foreach_get("normal", nrm); nrm = nrm.reshape(N, 3)
nrm = nrm @ M[:3, :3].T; nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
gname = {g.index: g.name for g in human.vertex_groups}
def family(n):
    n = n[4:]
    if n.startswith("spine"): return n
    for s in (".L", ".R"):
        if s in n: return n[:n.index(s) + 2]
    return n
dom = [""] * N; wts = [dict() for _ in range(N)]
for v in me.vertices:
    fam = {}
    for g in v.groups:
        nm = gname[g.group]; wts[v.index][nm] = g.weight
        if nm in deform: fam[family(nm)] = fam.get(family(nm), 0) + g.weight
    if fam: dom[v.index] = max(fam, key=fam.get)
def in_group(*names, thr=0.5):
    return np.array([sum(w.get(n, 0) for n in names) > thr for w in wts])
body = in_group("body")
RW = np.array(rig.matrix_world)
def bone(name):
    b = rig.data.bones.get(name)
    if b is None: return None
    h = RW @ np.append(np.array(b.head_local), 1); t = RW @ np.append(np.array(b.tail_local), 1)
    return h[:3], t[:3]
def along(i, h, t):
    d = t - h; return float(np.dot(co[i] - h, d) / np.dot(d, d))
z_hip = bone("ORG-thigh.L")[0][2]; z_sh = bone("ORG-upper_arm.L")[0][2]
H = float(co[:, 2].max() - co[:, 2].min())
log["landmarks"] = {"height": round(H, 3), "z_hip": round(z_hip, 3), "z_shoulder": round(z_sh, 3)}

GROUPS = ["pecs", "abs", "obliques", "traps", "lats", "lower_back", "delts", "biceps", "triceps", "forearms",
          "glutes", "quads", "hamstrings", "calves"]
mask = {g: np.zeros(N) for g in GROUPS}
seg = {}
for side in "LR":
    for f in ("thigh", "shin", "upper_arm", "forearm"):
        seg[f"{f}.{side}"] = bone(f"ORG-{f}.{side}")
for i in range(N):
    if not body[i] or not dom[i]: continue
    d = dom[i]; x, y, z = co[i]; nx, ny, nz = nrm[i]; ax = abs(x)
    front, back = ny < -0.25, ny > 0.25
    if d.startswith("spine") or d.startswith("breast") or d.startswith("pelvis") or d.startswith("shoulder"):
        u = (z - z_hip) / (z_sh - z_hip)
        if d.startswith("shoulder") and ax > 0.13: mask["delts"][i] = 1
        elif front and 0.6 < u < 1.0 and 0.015 < ax < 0.2: mask["pecs"][i] = 1
        elif front and 0.1 < u <= 0.6 and ax < 0.065: mask["abs"][i] = 1
        elif ny < 0.15 and 0.05 < u <= 0.62 and ax >= 0.065: mask["obliques"][i] = 1
        elif back and (u > 0.85 or (d.startswith("shoulder") and ax <= 0.13)) and ax < 0.14 and u < 1.25: mask["traps"][i] = 1
        elif back and 0.35 < u <= 0.85 and ax > 0.05: mask["lats"][i] = 1
        elif back and 0.0 < u <= 0.5 and ax <= 0.06: mask["lower_back"][i] = 1
        elif back and -0.25 < u <= 0.05: mask["glutes"][i] = 1
    elif d.startswith("upper_arm"):
        s = seg.get(d); t = along(i, *s) if s else 0.5
        if t < 0.27: mask["delts"][i] = 1
        elif ny < -0.2 and t < 0.92: mask["biceps"][i] = 1
        elif ny > 0.2 and t < 0.92: mask["triceps"][i] = 1
    elif d.startswith("forearm"):
        s = seg.get(d); t = along(i, *s) if s else 0.5
        if t < 0.78: mask["forearms"][i] = 1
    elif d.startswith("thigh"):
        s = seg.get(d); t = along(i, *s) if s else 0.5
        if t < 0.18 and back: mask["glutes"][i] = 1
        elif ny < 0.15 and 0.08 < t < 0.93: mask["quads"][i] = 1
        elif ny > 0.35 and 0.18 < t < 0.9: mask["hamstrings"][i] = 1
    elif d.startswith("shin"):
        s = seg.get(d); t = along(i, *s) if s else 0.5
        if ny > 0.05 and t < 0.68: mask["calves"][i] = 1
# soften the masks along the mesh (neighbour averaging), so glows fade at muscle borders
ed = np.empty(len(me.edges) * 2, dtype=np.int64); me.edges.foreach_get("vertices", ed); ed = ed.reshape(-1, 2)
deg = np.bincount(ed.ravel(), minlength=N).astype(float) + 1
def smooth(a, it=3):
    for _ in range(it):
        s = a.copy(); np.add.at(s, ed[:, 0], a[ed[:, 1]]); np.add.at(s, ed[:, 1], a[ed[:, 0]]); a = s / deg
    return a
counts = {}; soft = {}
for g in GROUPS:
    counts[g] = int(mask[g].sum())
    a = smooth(mask[g]) * body
    soft[g] = a
log["muscle_vertices"] = counts
lap("muscles"); print(json.dumps({k: log[k] for k in ("rig", "landmarks", "muscle_vertices")}), flush=True)

# ---------------------------------------------------------------- materials
def sock(socks, name, typ="RGBA"):
    return next(x for x in socks if x.name == name and x.type == typ)
def mat(name, color, rough=0.5, metal=0.0, sss=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1); b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if sss: b.inputs["Subsurface Weight"].default_value = sss; b.inputs["Subsurface Radius"].default_value = (0.9, 0.45, 0.25)
    return m, b
SKIN = (0.24, 0.13, 0.075)
# EEVEE allows only ~16 vertex attributes per shader, so the 14 muscle masks + brows are packed 4 to a colour attribute
CHANNELS = GROUPS + ["brow"]
PACK = {c: ("m" + "ABCD"[k // 4], k % 4) for k, c in enumerate(CHANNELS)}
def chan(nt, c, cache):
    an, k = PACK[c]
    if an not in cache:
        a = nt.nodes.new("ShaderNodeAttribute"); a.attribute_name = an
        sp = nt.nodes.new("ShaderNodeSeparateColor"); nt.links.new(a.outputs["Color"], sp.inputs[0])
        cache[an] = (a, sp)
    a, sp = cache[an]
    return a.outputs["Alpha"] if k == 3 else sp.outputs[k]
skin, sb = mat("skin", SKIN, 0.55, sss=0.12)
nt = skin.node_tree; L = nt.links
acc = None; y0 = 600; cache = {}
for k, g in enumerate(GROUPS):
    v = nt.nodes.new("ShaderNodeValue"); v.name = v.label = "act_" + g; v.outputs[0].default_value = 0.0; v.location = (-1100, y0 - 80 * k)
    mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.location = (-700, y0 - 80 * k)
    L.new(chan(nt, g, cache), mul.inputs[0]); L.new(v.outputs[0], mul.inputs[1])
    if acc is None: acc = mul
    else:
        ad = nt.nodes.new("ShaderNodeMath"); ad.operation = "MAXIMUM"; ad.location = (-500, y0 - 80 * k)
        L.new(acc.outputs[0], ad.inputs[0]); L.new(mul.outputs[0], ad.inputs[1]); acc = ad
glow = nt.nodes.new("ShaderNodeValue"); glow.name = glow.label = "glow_strength"; glow.outputs[0].default_value = 4.0
gm = nt.nodes.new("ShaderNodeMath"); gm.operation = "MULTIPLY"; L.new(acc.outputs[0], gm.inputs[0]); L.new(glow.outputs[0], gm.inputs[1])
mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"
bmx = nt.nodes.new("ShaderNodeMix"); bmx.data_type = "RGBA"
sock(bmx.inputs, "A").default_value = (*SKIN, 1); sock(bmx.inputs, "B").default_value = (0.012, 0.007, 0.004, 1)
L.new(chan(nt, "brow", cache), sock(bmx.inputs, "Factor", "VALUE")); L.new(sock(bmx.outputs, "Result"), sock(mix.inputs, "A")); sock(mix.inputs, "B").default_value = (0.95, 0.12, 0.05, 1)
L.new(acc.outputs[0], sock(mix.inputs, "Factor", "VALUE")); L.new(sock(mix.outputs, "Result"), sb.inputs["Base Color"])
sb.inputs["Emission Color"].default_value = (1.0, 0.22, 0.06, 1)
L.new(gm.outputs[0], sb.inputs["Emission Strength"])
human.data.materials.clear(); human.data.materials.append(skin)

# ---------------------------------------------------------------- clothing shaders
# Clothes are generous regions of the skinned body; the exact hems, collar, arm holes, zip and stripe are drawn
# in the shader from each point's REST position (attribute "rest"), so every line is smooth whatever the mesh density.
def node_math(nt, op, a, b=None, c=None):
    n = nt.nodes.new("ShaderNodeMath"); n.operation = op
    for k, v in enumerate((a, b, c)):
        if v is None: continue
        if isinstance(v, (int, float)): n.inputs[k].default_value = v
        else: nt.links.new(v, n.inputs[k])
    return n.outputs[0]
def map_range(nt, v, a0, a1, b0, b1):
    n = nt.nodes.new("ShaderNodeMapRange"); n.clamp = True; nt.links.new(v, n.inputs["Value"])
    n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = a0, a1
    n.inputs["To Min"].default_value, n.inputs["To Max"].default_value = b0, b1
    return n.outputs["Result"]
def cloth_mat(name, base, accent, cut, rough=0.65):
    """cut(nt, x, y, z, attr) -> (keep_socket, accent_socket); keep>0 is cloth, accent>0 uses the accent colour."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; L = nt.links
    out_n = nt.nodes["Material Output"]; b = nt.nodes["Principled BSDF"]; b.inputs["Roughness"].default_value = rough
    ra = nt.nodes.new("ShaderNodeAttribute"); ra.attribute_name = "rest"
    sp = nt.nodes.new("ShaderNodeSeparateXYZ"); L.new(ra.outputs["Vector"], sp.inputs[0])
    keep, acc_ = cut(nt, sp.outputs[0], sp.outputs[1], sp.outputs[2])
    mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"
    sock(mx.inputs, "A").default_value = base; sock(mx.inputs, "B").default_value = accent
    L.new(acc_, sock(mx.inputs, "Factor", "VALUE")); L.new(sock(mx.outputs, "Result"), b.inputs["Base Color"])
    xv = nt.nodes.new("ShaderNodeValue"); xv.name = xv.label = "xray"; xv.outputs[0].default_value = 0.0
    solid = node_math(nt, "MULTIPLY", keep, node_math(nt, "MULTIPLY_ADD", xv.outputs[0], -0.85, 1.0))
    tr = nt.nodes.new("ShaderNodeBsdfTransparent"); ms = nt.nodes.new("ShaderNodeMixShader")
    L.new(solid, ms.inputs[0]); L.new(tr.outputs[0], ms.inputs[1]); L.new(b.outputs[0], ms.inputs[2])
    L.new(ms.outputs[0], out_n.inputs["Surface"])
    if hasattr(m, "surface_render_method"): m.surface_render_method = "DITHERED"
    m.use_backface_culling = True
    return m

# ---------------------------------------------------------------- outfit pieces cut from the body / helper geometry
def piece(name, keep, offset, material, colfn=None, subsurf=1, extra=None):
    """A copy of the skinned body (keeps the rig binding) reduced to the kept vertices and offset outward.
    Stores the rest-pose position of every vertex as attribute "rest" (+ any `extra` per-vertex float attributes)."""
    ob = human.copy(); ob.data = human.data.copy(); ob.name = ob.data.name = name
    bpy.context.scene.collection.objects.link(ob)
    for m in list(ob.modifiers):
        if m.type in ("MASK", "SUBSURF"): ob.modifiers.remove(m)
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not keep[v.index]], context="VERTS")
    bm.to_mesh(ob.data); bm.free()
    for a in [a.name for a in ob.data.attributes if a.name in ("mA", "mB", "mC", "mD")]:
        ob.data.attributes.remove(ob.data.attributes[a])
    idx = np.nonzero(keep)[0]               # original index of each kept vertex (bmesh keeps their order)
    ra = ob.data.attributes.new("rest", "FLOAT_VECTOR", "POINT"); ra.data.foreach_set("vector", co[idx].astype(np.float32).ravel())
    for k, arr in (extra or {}).items():
        a = ob.data.attributes.new(k, "FLOAT", "POINT"); a.data.foreach_set("value", arr[idx].astype(np.float32))
    if offset:
        d = ob.modifiers.new("offset", "DISPLACE"); d.direction = "NORMAL"; d.strength = offset; d.mid_level = 0
    if colfn:
        cols = np.array([colfn(i) for i in idx], dtype=np.float32)
        ca = ob.data.color_attributes.new("col", "FLOAT_COLOR", "POINT"); ca.data.foreach_set("color", cols.ravel())
    ob.data.materials.clear(); ob.data.materials.append(material)
    if subsurf:
        s = ob.modifiers.new("smooth", "SUBSURF"); s.levels = 0; s.render_levels = subsurf
    return ob
TEAL, COPPER, BLACK, HAIR = (0.010, 0.050, 0.058, 1), (0.50, 0.19, 0.055, 1), (0.012, 0.011, 0.011, 1), (0.04, 0.022, 0.012, 1)
zrel = co[:, 2]; ax_ = np.abs(co[:, 0])
torso_dom = np.array([d.startswith(("spine", "breast", "pelvis", "shoulder")) for d in dom])
arm_dom = np.array([d.startswith(("upper_arm", "forearm", "hand", "f_", "thumb", "palm")) for d in dom])
ank = bone("ORG-shin.L")[1][2]
y_mid = float(co[body & torso_dom & (zrel > z_hip + 0.1) & (zrel < z_sh - 0.05), 1].mean())
VEST_BOT, PANTS_TOP, CUFF = z_hip + 0.02, z_hip + 0.05, ank + 0.025
def vest_cut(nt, x, y, z):
    ax = node_math(nt, "ABSOLUTE", x)
    f_bot = node_math(nt, "SUBTRACT", z, VEST_BOT)
    f_arm = node_math(nt, "SUBTRACT", map_range(nt, z, z_sh - 0.16, z_sh + 0.02, 0.17, 0.10), ax)   # tank-top arm holes
    f_top = node_math(nt, "SUBTRACT", map_range(nt, ax, 0.065, 0.085, z_sh + 0.06, z_sh + 0.012), z)  # stand collar
    f = node_math(nt, "MINIMUM", node_math(nt, "MINIMUM", f_bot, f_arm), f_top)
    trim = node_math(nt, "LESS_THAN", f, 0.010)
    zip_ = node_math(nt, "MULTIPLY", node_math(nt, "LESS_THAN", ax, 0.0035), node_math(nt, "LESS_THAN", y, y_mid))
    return node_math(nt, "GREATER_THAN", f, 0.0), node_math(nt, "MAXIMUM", trim, zip_)
vest_region = body & (zrel > z_hip - 0.01) & (zrel < z_sh + 0.09) & (ax_ < 0.2) & ~(arm_dom & (ax_ > 0.155))
vest = piece("vest", vest_region, 0.018, cloth_mat("vest", TEAL, COPPER, vest_cut))
# joggers: continuous angle around each leg's centre line (per 1.5 cm slice) -> the copper side stripe is drawn at angle 0
legs_region = body & ~arm_dom & (zrel > ank - 0.005) & (zrel < z_hip + 0.09)
leg_ang = np.full(N, 3.0)
zb = np.floor(zrel / 0.015).astype(int)
for sgn in (1, -1):
    sel = legs_region & (np.sign(co[:, 0]) == sgn) & (zrel < z_hip - 0.02)
    for b in np.unique(zb[sel]):
        k = sel & (zb == b); c = co[k][:, :2].mean(axis=0)
        leg_ang[k] = np.arctan2(co[k][:, 1] - c[1], (co[k][:, 0] - c[0]) * sgn)
    top = legs_region & (np.sign(co[:, 0]) == sgn) & (zrel >= z_hip - 0.02)      # hips: stripe runs up the outer side
    leg_ang[top] = np.arctan2(co[top, 1] - y_mid, ax_[top])
def pants_cut(nt, x, y, z):
    la = nt.nodes.new("ShaderNodeAttribute"); la.attribute_name = "lang"
    f = node_math(nt, "MINIMUM", node_math(nt, "SUBTRACT", z, CUFF), node_math(nt, "SUBTRACT", PANTS_TOP, z))
    stripe = node_math(nt, "LESS_THAN", node_math(nt, "ABSOLUTE", la.outputs["Fac"]), 0.075)
    return node_math(nt, "GREATER_THAN", f, 0.0), stripe
leg_ang = np.where(leg_ang > 2.9, 3.0, smooth(np.clip(leg_ang, -1.2, 1.2), 4))   # steady stripe line
joggers = piece("joggers", legs_region, 0.014, cloth_mat("joggers", BLACK, COPPER, pants_cut, 0.8), extra={"lang": leg_ang})
# trainers: a rounded shell (convex hull) around each foot, moving rigidly with the foot bone
shoes_me = bpy.data.meshes.new("shoes"); bmS = bmesh.new()
for s_, sgn in (("L", 1), ("R", -1)):
    pts = co[body & (zrel < ank + 0.02) & (np.sign(co[:, 0]) == sgn)]
    vs = [bmS.verts.new(Vector(p)) for p in pts]
    res = bmesh.ops.convex_hull(bmS, input=vs)
    gone = {g for g in res["geom_interior"] + res["geom_unused"] if isinstance(g, bmesh.types.BMVert)}
    bmesh.ops.delete(bmS, geom=list(gone), context="VERTS")
bmS.to_mesh(shoes_me); bmS.free()
shoes = bpy.data.objects.new("shoes", shoes_me); bpy.context.scene.collection.objects.link(shoes)
shoes.parent = rig; shoes.matrix_parent_inverse = rig.matrix_world.inverted()
sco = np.array([v.co[:] for v in shoes_me.vertices])
for s_, sgn in (("L", 1), ("R", -1)):
    g = shoes.vertex_groups.new(name=f"DEF-foot.{s_}"); g.add([int(i) for i in np.nonzero(np.sign(sco[:, 0]) == sgn)[0]], 1.0, "REPLACE")
ra = shoes_me.attributes.new("rest", "FLOAT_VECTOR", "POINT"); ra.data.foreach_set("vector", sco.astype(np.float32).ravel())
am = shoes.modifiers.new("rig", "ARMATURE"); am.object = rig
sh_s = shoes.modifiers.new("smooth", "SUBSURF"); sh_s.levels = 1; sh_s.render_levels = 3
sh_d = shoes.modifiers.new("puff", "DISPLACE"); sh_d.strength = 0.006; sh_d.mid_level = 0
for p_ in shoes_me.polygons: p_.use_smooth = True
def shoe_cut(nt, x, y, z):
    sole = node_math(nt, "LESS_THAN", z, 0.024)
    return node_math(nt, "ADD", 1.0, 0.0), sole
shoes.data.materials.append(cloth_mat("shoes", TEAL, COPPER, shoe_cut, 0.5))
feet_keep = body & (zrel < ank + 0.02)
hm_ = next((m for m in human.modifiers if m.type == "MASK"), None)   # hide the bare feet inside the trainers
if hm_ and hm_.vertex_group and not hm_.invert_vertex_group:
    human.vertex_groups[hm_.vertex_group].remove([int(i) for i in np.nonzero(feet_keep & (co[:, 2] < ank - 0.005))[0]])
# head landmarks from the eye helpers
centres = {}
for s_, gname_ in (("l", "helper-l-eye"), ("r", "helper-r-eye")):
    sel = in_group(gname_); centres[s_] = (co[sel].mean(axis=0), sel)
eye_z = float(np.mean([c[2] for c, _ in centres.values()]))
eye_y = float(np.mean([c[1] for c, _ in centres.values()]))
head = body & (co[:, 2] > eye_z - 0.13) & (np.abs(co[:, 0]) < 0.13)
x, y, z = co[:, 0], co[:, 1], co[:, 2]; ny_ = nrm[:, 1]
face = (ny_ < -0.35) & (z < eye_z + 0.07)
ears = (np.abs(nrm[:, 0]) > 0.55) & (z < eye_z + 0.02) & (y < eye_y + 0.11)
hair_keep = head & ~face & ~ears & ((z > eye_z + 0.04) | ((y > eye_y + 0.075) & (z > eye_z - 0.075)))
log["head"] = {"eye_z": round(eye_z, 3), "hair_verts": int(hair_keep.sum())}
if hair_keep.sum() > 50:
    hm, hb = mat("hair", HAIR[:3], 0.72)
    hn = hm.node_tree; ra_ = hn.nodes.new("ShaderNodeAttribute"); ra_.attribute_name = "rest"   # strand-like bump that sticks to the head
    nz = hn.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 140; nz.inputs["Detail"].default_value = 6
    mp = hn.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.0, 1.0, 0.25)
    bp = hn.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.5
    hn.links.new(ra_.outputs["Vector"], mp.inputs["Vector"]); hn.links.new(mp.outputs[0], nz.inputs["Vector"])
    hn.links.new(nz.outputs["Fac"], bp.inputs["Height"]); hn.links.new(bp.outputs["Normal"], hb.inputs["Normal"])
    hair = piece("hair", hair_keep, 0.010, hm, subsurf=0)
    vg = hair.vertex_groups.new(name="volume")
    for j, i in enumerate(np.nonzero(hair_keep)[0]):
        front = np.clip((eye_y + 0.06 - co[i][1]) / 0.08, 0, 1)        # extra lift at the front: a quiff like the 2D design
        vg.add([j], float(np.clip((co[i][2] - eye_z - 0.02) / 0.09, 0.15, 1.0) * (0.7 + 0.6 * front)), "REPLACE")
    v = hair.modifiers.new("volume", "DISPLACE"); v.direction = "NORMAL"; v.strength = 0.03; v.mid_level = 0; v.vertex_group = "volume"
    tex = bpy.data.textures.new("tufts", "VORONOI"); tex.noise_scale = 0.028
    d = hair.modifiers.new("tufts", "DISPLACE"); d.texture = tex; d.strength = 0.016; d.mid_level = 0.35; d.vertex_group = "volume"
    sm = hair.modifiers.new("soften", "SMOOTH"); sm.factor = 0.6; sm.iterations = 2
    s_ = hair.modifiers.new("smooth", "SUBSURF"); s_.levels = 0; s_.render_levels = 1
# eyebrows painted into the skin (attribute "brow")
brow = np.zeros(N)
for c, _ in centres.values():
    brow[body & (ny_ < -0.45) & (z > c[2] + 0.02) & (z < c[2] + 0.032) & (np.abs(x - c[0]) < 0.026)] = 1
brow = smooth(brow, 1)
soft["brow"] = brow
for k in range(4):
    arr = np.zeros((N, 4), dtype=np.float32)
    for c, (an, j) in PACK.items():
        if an == "m" + "ABCD"[k]: arr[:, j] = soft[c]
    at = me.attributes.new("m" + "ABCD"[k], "FLOAT_COLOR", "POINT"); at.data.foreach_set("color", arr.ravel())
fa = {s: bone(f"ORG-forearm.{s}") for s in "LR"}
def band(i):
    for s, (h, t) in fa.items():
        if dom[i].startswith("forearm") and 0.84 < along(i, h, t) < 0.93: return True
    return False
band_keep = body & np.array([band(i) if dom[i].startswith("forearm") else False for i in range(N)])
bm_, _ = mat("copper", COPPER[:3], 0.3, metal=0.85)
bands = piece("wristbands", band_keep, 0.009, bm_)
eyes = in_group("helper-l-eye", "helper-r-eye")
if eyes.sum() > 20:
    em, eb = mat("eyes", (0.9, 0.9, 0.88), 0.15)
    ca = em.node_tree.nodes.new("ShaderNodeVertexColor"); ca.layer_name = "col"
    em.node_tree.links.new(ca.outputs["Color"], eb.inputs["Base Color"])
    def eye_col(i):
        for c, sel in centres.values():
            if sel[i]:
                d = co[i] - c; d /= np.linalg.norm(d) + 1e-9
                ang = math.acos(max(-1, min(1, -d[1])))
                return (0.01, 0.006, 0.004, 1) if ang < 0.16 else (0.09, 0.045, 0.02, 1) if ang < 0.38 else (0.8, 0.78, 0.75, 1)
        return (0.9, 0.9, 0.9, 1)
    piece("eyes", eyes, 0.0, em, eye_col, subsurf=0)
body_sub = human.modifiers.new("smooth", "SUBSURF"); body_sub.levels = 0; body_sub.render_levels = 1
log["outfit_vertices"] = {"vest": int(vest_region.sum()), "joggers": int(legs_region.sum()), "shoes": len(shoes_me.vertices),
                          "hair": int(hair_keep.sum()), "bands": int(band_keep.sum()), "eyes": int(eyes.sum())}
lap("outfit")

# ---------------------------------------------------------------- stage: lights, camera, world
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE_NEXT"
sc.render.resolution_x, sc.render.resolution_y = (540, 960) if QUICK else (720, 1280)
sc.eevee.taa_render_samples = 16
sc.view_settings.view_transform = "AgX"
try: sc.view_settings.look = "AgX - Punchy"
except Exception: pass
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.03, 0.035, 0.05, 1)
def light(name, kind, loc, energy, color=(1, 1, 1), size=1.0):
    l = bpy.data.lights.new(name, kind); l.energy = energy; l.color = color
    if kind == "AREA": l.size = size
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.location = loc
    d = Vector((0, 0, 1.0)) - Vector(loc); o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler(); return o
light("key", "AREA", (-2.2, -2.8, 2.6), 380, (1, 0.93, 0.85), 2.0)
light("fill", "AREA", (2.6, -2.2, 1.4), 110, (0.8, 0.88, 1), 3.0)
light("rim", "AREA", (1.2, 2.8, 2.4), 380, (0.55, 0.85, 1), 1.5)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 50
def shoot(tag, yaw_deg, z_target=None, dist=4.6, height=None):
    zt = H * 0.52 if z_target is None else z_target
    a = math.radians(yaw_deg); loc = Vector((math.sin(a) * dist, -math.cos(a) * dist, height if height is not None else zt + 0.15))
    cam.location = loc; cam.rotation_euler = (Vector((0, 0, zt)) - loc).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = os.path.join(out, f"{tag}.png"); t = time.time()
    bpy.ops.render.render(write_still=True); log["t"]["render_" + tag] = round(time.time() - t, 1)
    print("rendered", tag, log["t"]["render_" + tag], flush=True)

# a neutral standing pose: arms down from the A-pose (FK upper arms) so the turnaround reads like the 2D character
pb = rig.pose.bones
def set_fk_arms(down_deg):
    for s, sg in (("L", 1), ("R", -1)):
        b = pb.get(f"upper_arm_fk.{s}")
        if b: b.rotation_mode = "XYZ"; b.rotation_euler = (0, 0, 0)
    bpy.context.view_layer.update()
    for s, sg in (("L", 1), ("R", -1)):
        b = pb.get(f"upper_arm_fk.{s}")
        if not b: continue
        # rotate about the world Y axis (front-back), expressed in the bone's local space
        ax = (b.matrix.to_3x3().inverted() @ Vector((0, 1, 0))).normalized()
        from mathutils import Quaternion
        b.rotation_mode = "QUATERNION"; b.rotation_quaternion = Quaternion(ax, math.radians(down_deg) * sg)
    bpy.context.view_layer.update()
for s in "LR":   # arms in FK for posing
    for k in ("upper_arm_parent", "thigh_parent"):
        p = pb.get(f"{k}.{s}")
        if p and "IK_FK" in p and k.startswith("upper_arm"): p["IK_FK"] = 1.0
set_fk_arms(38)
if not BUILD_ONLY:   # check renders (skipped when another script builds the character to animate it)
    for tag, yaw in (("turn_front", 0), ("turn_34", 35), ("turn_side", 90), ("turn_back", 180)):
        shoot(tag, yaw)
        if QUICK and tag == "turn_34": break
    lap("turnaround")
    human.data.shape_keys.key_blocks["LV1"].value = 1.0
    for o in sc.objects:
        if o.data and getattr(o.data, "shape_keys", None) and "LV1" in o.data.shape_keys.key_blocks: o.data.shape_keys.key_blocks["LV1"].value = 1.0
    shoot("lv1_front", 0)
    for o in sc.objects:
        if o.data and getattr(o.data, "shape_keys", None) and "LV1" in o.data.shape_keys.key_blocks: o.data.shape_keys.key_blocks["LV1"].value = 0.0

    # muscle map: every group a distinct colour, outfit hidden
    cols = [(1, .15, .1), (1, .75, .1), (.9, .45, .1), (.2, .6, 1), (.1, .3, .9), (.5, .2, .9), (1, .3, .6), (.2, .9, .3),
            (.1, .7, .5), (.7, .9, .2), (.9, .1, .5), (1, .5, .2), (.3, .2, 1), (.2, .9, .9)]
    mm = bpy.data.materials.new("musclemap"); mm.use_nodes = True; mnt = mm.node_tree
    mb = mnt.nodes["Principled BSDF"]; mb.inputs["Base Color"].default_value = (0.35, 0.33, 0.32, 1)
    prev = None; mcache = {}
    for g, c in zip(GROUPS, cols):
        mx = mnt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; sock(mx.inputs, "B").default_value = (*c, 1)
        if prev is None: sock(mx.inputs, "A").default_value = (0.35, 0.33, 0.32, 1)
        else: mnt.links.new(sock(prev.outputs, "Result"), sock(mx.inputs, "A"))
        mnt.links.new(chan(mnt, g, mcache), sock(mx.inputs, "Factor", "VALUE")); prev = mx
    mnt.links.new(sock(prev.outputs, "Result"), mb.inputs["Base Color"])
    human.data.materials[0] = mm
    dressed = [o for o in sc.objects if o.type == "MESH" and o is not human and o.name in ("vest", "joggers", "shoes", "wristbands")]
    for o in dressed: o.hide_render = True
    shoot("musclemap_front", 0); shoot("musclemap_back", 180)
    human.data.materials[0] = skin
    shoot("face", 15, z_target=eye_z - 0.03, dist=0.9, height=eye_z)
    human.data.materials[0] = skin
    for o in dressed: o.hide_render = False
    lap("musclemap")

    # glow + xray demo: quads and glutes active, joggers see-through
    for g, v in (("quads", 1.0), ("glutes", 0.7)):
        skin.node_tree.nodes["act_" + g].outputs[0].default_value = v
    bpy.data.materials["joggers"].node_tree.nodes["xray"].outputs[0].default_value = 1.0
    # deep squat: lower the torso (IK feet stay planted), lean the chest forward a little
    base = pb["torso"].matrix.copy(); m = base.copy(); m.translation.z -= 0.42; pb["torso"].matrix = m
    if pb.get("chest"): pb["chest"].rotation_mode = "XYZ"; pb["chest"].rotation_euler = (math.radians(22), 0, 0)
    set_fk_arms(-55)
    bpy.context.view_layer.update()
    shoot("squat_34", 40, z_target=H * 0.38, dist=4.0)
    if not QUICK: shoot("squat_side", 90, z_target=H * 0.38, dist=4.0)
    # reset to rest for the saved file
    pb["torso"].matrix = base
    if pb.get("chest"): pb["chest"].rotation_euler = (0, 0, 0)
    for g in GROUPS: skin.node_tree.nodes["act_" + g].outputs[0].default_value = 0.0
    bpy.data.materials["joggers"].node_tree.nodes["xray"].outputs[0].default_value = 0.0
    lap("squat")

human.name = "DQF.body"
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "character.blend"), compress=True)
log["groups"] = GROUPS
json.dump(log, open(os.path.join(out, "character.json"), "w"), indent=1)
json.dump(log["t"], open(os.path.join(out, "timing.json"), "w"))
lap("saved")
print(json.dumps({k: log[k] for k in ("rig", "landmarks", "muscle_vertices", "outfit_vertices")}), flush=True)
