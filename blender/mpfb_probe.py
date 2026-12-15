"""Probe MPFB2 (MakeHuman for Blender) on the GitHub runner (Phase 2, owner 2026-12-15).

MPFB2's code is GPL-3; the base mesh, targets and system assets it ships are CC0 (commercial use OK, no attribution needed).
This script only reports what the installed extension offers, so character.py can be written against the real API:
services and their function signatures, data folders, a default human (verts, vertex groups), adding its Rigify rig,
and a front/side preview render.

  blender -b --factory-startup --python blender/mpfb_probe.py -- <out_dir>
"""
import bpy, inspect, json, os, sys, traceback, importlib, pkgutil

out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "/tmp/probe"
os.makedirs(out, exist_ok=True)
rep = open(os.path.join(out, "probe.txt"), "w")
def say(*a):
    s = " ".join(str(x) for x in a); print(s); rep.write(s + "\n"); rep.flush()

import addon_utils
mods = [m.__name__ for m in addon_utils.modules() if "mpfb" in m.__name__]
say("mpfb modules:", mods)
name = mods[0] if mods else "bl_ext.user_default.mpfb"
try:
    addon_utils.enable(name, default_set=True, persistent=True)
    addon_utils.enable("rigify", default_set=True, persistent=True)
except Exception:
    say(traceback.format_exc())
pkg = importlib.import_module(name)
root = os.path.dirname(pkg.__file__)
say("root:", root)
for d in ("data", os.path.join("data", "targets"), os.path.join("data", "rigs"), os.path.join("data", "rigs", "rigify"),
          os.path.join("data", "skins"), os.path.join("data", "3dobjs"), os.path.join("data", "mesh_metadata")):
    p = os.path.join(root, d)
    if os.path.isdir(p):
        items = sorted(os.listdir(p)); say(f"[{d}] {len(items)}:", items[:60])

svc = importlib.import_module(name + ".services")
for m in pkgutil.iter_modules(svc.__path__):
    try:
        mod = importlib.import_module(f"{name}.services.{m.name}")
    except Exception as e:
        say("!", m.name, e); continue
    for cn, cls in inspect.getmembers(mod, inspect.isclass):
        if cls.__module__ != mod.__name__: continue
        say(f"== {m.name}.{cn}")
        for fn, f in inspect.getmembers(cls, predicate=lambda x: inspect.isfunction(x) or inspect.ismethod(x)):
            if fn.startswith("_"): continue
            try: sig = str(inspect.signature(f))
            except Exception: sig = "(?)"
            doc = (inspect.getdoc(f) or "").split("\n")[0][:110]
            say(f"   {fn}{sig}  # {doc}")

# a default human
res = {}
try:
    from importlib import import_module
    HS = import_module(name + ".services.humanservice").HumanService
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_utils.enable(name, default_set=True); addon_utils.enable("rigify", default_set=True)
    src = inspect.getsource(HS.create_human)
    say("---- create_human source ----\n" + src[:3000])
    human = HS.create_human()
    res["obj"] = human.name; res["verts"] = len(human.data.vertices); res["faces"] = len(human.data.polygons)
    res["vgroups"] = [g.name for g in human.vertex_groups][:200]
    res["shape_keys"] = [k.name for k in (human.data.shape_keys.key_blocks if human.data.shape_keys else [])][:80]
    res["modifiers"] = [(m.name, m.type) for m in human.modifiers]
    res["dims"] = list(human.dimensions)
    say("human:", json.dumps(res)[:4000])
    for fn in ("add_builtin_rig", "add_rigify_rig", "set_character_skin", "add_mhclo_asset"):
        if hasattr(HS, fn): say(f"---- {fn} source ----\n" + inspect.getsource(getattr(HS, fn))[:2500])
    try:
        rig = HS.add_builtin_rig(human, "default", import_weights=True)
        say("rig default:", rig.name, len(rig.data.bones))
    except Exception:
        say("rig default failed:", traceback.format_exc()[-800:])
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "probe_human.blend"))
    # quick preview: front and side
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE_NEXT"; sc.render.resolution_x, sc.render.resolution_y = 540, 960
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
    sun.rotation_euler = (0.8, 0.2, 0.6); sun.data.energy = 3
    import mathutils, math
    h = human.dimensions.z; zc = h * 0.5
    for tag, loc in (("front", (0, -6, zc)), ("side", (6, 0, zc))):
        cam.location = loc
        d = mathutils.Vector((0, 0, zc)) - mathutils.Vector(loc)
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = 70
        sc.render.filepath = os.path.join(out, f"probe_{tag}.png"); bpy.ops.render.render(write_still=True)
except Exception:
    say("human failed:", traceback.format_exc()[-2000:])
json.dump(res, open(os.path.join(out, "timing.json"), "w"))
rep.close()
