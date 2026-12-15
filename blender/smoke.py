"""Blender cloud smoke test (owner 2026-12-15, Phase 2): runs headless on a GitHub Actions runner, never on the laptop.

Proves the stack before the real character is built:
  1. Rigify is available and generates a control rig from the human metarig
  2. a body follows the rig (rigid capsule mannequin parented to the deform bones, enough for a smoke test)
  3. an exercise is driven by code: a squat = the torso control lowered with the IK feet planted (knees bend by IK)
  4. a "muscle activation" highlight: the thigh capsules' emission is keyed with the squat depth
  5. EEVEE and Cycles (CPU) both render 1080x1920 frames; each frame's time is logged to timing.json

  blender -b --factory-startup --python blender/smoke.py -- <out_dir>
"""
import bpy, json, math, os, sys, time

out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "/tmp/smoke"
os.makedirs(out, exist_ok=True)
log = {"blender": bpy.app.version_string}

bpy.ops.wm.read_factory_settings(use_empty=True)
import addon_utils
addon_utils.enable("rigify", default_set=True, persistent=True)
bpy.ops.object.armature_human_metarig_add()
meta = bpy.context.object
bpy.ops.pose.rigify_generate()
rig = bpy.data.objects.get("rig") or bpy.context.object
log["rig_bones"] = len(rig.data.bones)
log["controls"] = sorted(b.name for b in rig.pose.bones if b.name in ("torso", "foot_ik.L", "foot_ik.R", "hips", "chest"))
meta.hide_render = meta.hide_viewport = True

# --- mannequin: one capsule per DEF bone, parented to the bone
skin = bpy.data.materials.new("skin"); skin.use_nodes = True
skin.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.08, 0.45, 0.5, 1)
hot = bpy.data.materials.new("muscle_hot"); hot.use_nodes = True
bs = hot.node_tree.nodes["Principled BSDF"]
bs.inputs["Base Color"].default_value = (0.9, 0.25, 0.1, 1)
bs.inputs["Emission Color"].default_value = (1.0, 0.35, 0.1, 1)
n = 0
for b in rig.data.bones:
    if not b.name.startswith("DEF-") or b.length < 0.03 or any(k in b.name for k in ("f_", "palm", "breast", "pelvis", "heel")): continue
    r = 0.07 if any(k in b.name for k in ("thigh", "spine")) else 0.05 if any(k in b.name for k in ("shin", "upper_arm")) else 0.035
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=r, depth=b.length)
    cap = bpy.context.object; cap.name = "cap_" + b.name
    cap.parent = rig; cap.parent_type = "BONE"; cap.parent_bone = b.name
    cap.matrix_parent_inverse.identity()
    cap.location = (0, -b.length / 2, 0)        # bone-tail space: centre the capsule on the bone
    cap.rotation_euler = (math.pi / 2, 0, 0)
    cap.data.materials.append(hot if "thigh" in b.name else skin)
    n += 1
log["capsules"] = n

# --- squat: lower the torso control, feet stay planted by IK
pb = rig.pose.bones
sc = bpy.context.scene; sc.frame_start, sc.frame_end = 1, 48
base = pb["torso"].matrix.copy()                 # armature space; move it straight down whatever the bone's axes are
for f, depth in ((1, 0.0), (24, -0.42), (48, 0.0)):
    m = base.copy(); m.translation.z += depth
    pb["torso"].matrix = m; bpy.context.view_layer.update()
    pb["torso"].keyframe_insert("location", frame=f)
    bs.inputs["Emission Strength"].default_value = 0.2 if depth == 0 else 6.0
    bs.inputs["Emission Strength"].keyframe_insert("default_value", frame=f)

# --- camera + lights (three-quarter view, vertical frame)
bpy.ops.object.camera_add(location=(2.6, -3.4, 1.1), rotation=(math.radians(84), 0, math.radians(37)))
sc.camera = bpy.context.object
bpy.ops.object.light_add(type="AREA", location=(2, -2, 3)); bpy.context.object.data.energy = 600
bpy.ops.object.light_add(type="AREA", location=(-2.5, 1, 2)); bpy.context.object.data.energy = 300; bpy.context.object.data.color = (0.25, 0.95, 1)
world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.01, 0.015, 0.03, 1)
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1080, 1920, 100
sc.render.image_settings.file_format = "PNG"; sc.render.film_transparent = False


def timed(engine, frames, tag, **kw):
    sc.render.engine = engine
    for k, v in kw.items(): setattr(sc.cycles, k, v)
    ts = []
    for f in frames:
        sc.frame_set(f); sc.render.filepath = os.path.join(out, f"{tag}_{f:03d}.png")
        t = time.time(); bpy.ops.render.render(write_still=True); ts.append(round(time.time() - t, 2))
    return ts


eevee = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE"
try: log["eevee_s_per_frame"] = timed(eevee, (1, 24), "eevee")
except Exception as e: log["eevee_error"] = str(e)[:300]
try:
    sc.cycles.device = "CPU"
    log["cycles_s_per_frame"] = timed("CYCLES", (1, 24), "cycles", samples=32, use_denoising=True)
except Exception as e: log["cycles_error"] = str(e)[:300]
# a short preview animation (half size EEVEE, every frame) to check the squat motion
try:
    sc.render.resolution_percentage = 50; sc.render.engine = eevee
    sc.render.filepath = os.path.join(out, "anim_"); t = time.time()
    bpy.ops.render.render(animation=True); log["eevee_anim_48f_half_s"] = round(time.time() - t, 1)
except Exception as e: log["anim_error"] = str(e)[:300]
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "smoke.blend"))
json.dump(log, open(os.path.join(out, "timing.json"), "w"), indent=1)
print("SMOKE", json.dumps(log))
