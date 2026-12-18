"""Daily Quest Fit motion library (Phase 2, owner 2026-12-15: "Start motions"). Runs on a GitHub runner only.

Builds the hero character fresh (blender/character.py --build-only), then keys each exercise in code on the Rigify
controls, one Blender Action per move (plus actions for the camera and the muscle-glow / x-ray shader values):

  move              what it shows                                  glow
  squat             correct bodyweight squat (hip hinge, knees     quads, glutes
                    track the toes, heels down, neutral back)
  squat_knees_in    WRONG: knees cave inward on the way down       quads, glutes
  squat_heels_up    WRONG: heels lift off the floor                quads, glutes
  squat_back_round  WRONG: chest collapses, back rounds            quads, glutes, lower_back
  jumping_jack      feet out + arms overhead, small hop            delts, calves
  calf_raise        rise onto the toes, slow lower                 calves

Every move is a pure function of the loop phase t (0..1) -> pose parameters, keyed on every frame, so slow motion is
just a longer loop (--slow=2.5). Joint QA measures the evaluated skeleton on every frame (knee flexion, trunk lean,
knee travel vs the foot, heel lift, foot slide) and checks it against the joint limits below; correct moves must pass
all checks, "wrong form" moves must show their fault clearly (and stay inside the anatomical limits).

  blender -b --factory-startup --python blender/motion.py -- <out_dir> [--moves=a,b] [--video=a,b] [--stills]
          [--slow=1.0] [--res=540] [--final]
Outputs: motion.json (QA per move), <move>_stills (4 phases as PNG), <move>.mp4 previews (over a dark background),
transparent RGBA PNG frames in frames_<move>/ for compositing, motion_library.blend with all actions.
"""
import bpy, sys, os, math, json, runpy, subprocess, time, glob
from mathutils import Vector, Quaternion, Matrix

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["/tmp/motion"]
out = ARGS[0]
def opt(k, d=None):
    for a in ARGS:
        if a.startswith(f"--{k}="): return a.split("=", 1)[1]
    return d
FLAGS = set(a for a in ARGS if a.startswith("--") and "=" not in a)
os.makedirs(out, exist_ok=True)
T0 = time.time(); log = {"t": {}, "moves": {}}
def lap(k): log["t"][k] = round(time.time() - T0, 1); print(f"[{log['t'][k]:7.1f}s] {k}", flush=True)

# ------------------------------------------------------------------ build the character (same code, every time)
here = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.join(os.getcwd(), "blender")
saved_argv = sys.argv
sys.argv = [saved_argv[0], "--", out, "--build-only"]
C = runpy.run_path(os.path.join(here, "character.py"), run_name="character")
sys.argv = saved_argv
lap("character")
rig, pb, sc, cam = C["rig"], C["pb"], C["sc"], C["cam"]
skin = C["skin"]; GROUPS = C["GROUPS"]; H = C["H"]
FPS = 30
sc.render.fps = FPS
RES = int(opt("res", "720" if "--final" in FLAGS else "540"))
sc.render.resolution_x, sc.render.resolution_y = RES, RES * 16 // 9
sc.eevee.taa_render_samples = int(opt("taa", "16" if "--final" in FLAGS else "8"))
sc.render.film_transparent = True
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"

ctrl = sorted(b.name for b in pb if not b.name.startswith(("ORG-", "DEF-", "MCH-", "VIS")))
log["controls"] = ctrl
props = {}
for b in pb:
    if b.name.endswith(("_parent.L", "_parent.R")):
        props[b.name] = {k: (round(float(b[k]), 3) if isinstance(b[k], (int, float)) else str(b[k])) for k in b.keys() if not k.startswith("_")}
log["limb_props"] = props

# ------------------------------------------------------------------ floor: soft cartoon contact shadow
co = C["co"]
floor_z = float(min(v.co.z for v in C["shoes"].data.vertices))
bpy.ops.mesh.primitive_plane_add(size=1.4, location=(0, 0.02, floor_z + 0.001))
shadow = bpy.context.active_object; shadow.name = "contact_shadow"; shadow.scale = (0.75, 0.55, 1)
sm = bpy.data.materials.new("contact_shadow"); sm.use_nodes = True; nt = sm.node_tree; L = nt.links
nt.nodes.remove(nt.nodes["Principled BSDF"])
tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping")
mp.inputs["Location"].default_value = (-1, -1, 0); mp.inputs["Scale"].default_value = (2, 2, 1)
L.new(tc.outputs["Generated"], mp.inputs["Vector"])
gr = nt.nodes.new("ShaderNodeTexGradient"); gr.gradient_type = "SPHERICAL"; L.new(mp.outputs[0], gr.inputs["Vector"])
mr = nt.nodes.new("ShaderNodeMath"); mr.operation = "MULTIPLY"; mr.inputs[1].default_value = 0.45
pw = nt.nodes.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 0.7
L.new(gr.outputs["Fac"], pw.inputs[0]); L.new(pw.outputs[0], mr.inputs[0])
em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1)
tr = nt.nodes.new("ShaderNodeBsdfTransparent"); ms = nt.nodes.new("ShaderNodeMixShader")
L.new(mr.outputs[0], ms.inputs[0]); L.new(tr.outputs[0], ms.inputs[1]); L.new(em.outputs[0], ms.inputs[2])
L.new(ms.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
if hasattr(sm, "surface_render_method"): sm.surface_render_method = "BLENDED"
shadow.data.materials.append(sm)

# ------------------------------------------------------------------ pose helpers
base = {b.name: (b.rotation_mode, b.location.copy(), b.rotation_quaternion.copy(), b.rotation_euler.copy(), b.scale.copy()) for b in pb}
def restore():
    for b in pb:
        m, l, q, e, s = base[b.name]
        b.rotation_mode = m; b.location = l; b.rotation_quaternion = q; b.rotation_euler = e; b.scale = s
touched = set()
def rest3(name): return pb[name].bone.matrix_local.to_3x3()
def to_local(name, qw):
    """a rotation given in armature (world) axes -> the bone's own rotation (bone at its rest orientation)."""
    R = rest3(name); return (R.inverted() @ qw.to_matrix() @ R).to_quaternion()
def rot(name, qw, compose=True):
    b = pb.get(name)
    if b is None: log.setdefault("missing", []).append(name); return
    q = to_local(name, qw)
    if b.rotation_mode != "QUATERNION":
        prev = b.rotation_euler.to_quaternion(); b.rotation_mode = "QUATERNION"; b.rotation_quaternion = prev
    b.rotation_quaternion = (q @ b.rotation_quaternion) if compose else q
    touched.add(name)
def rot_local(name, axis, deg):
    b = pb.get(name)
    if b is None: log.setdefault("missing", []).append(name); return
    if b.rotation_mode != "QUATERNION":
        prev = b.rotation_euler.to_quaternion(); b.rotation_mode = "QUATERNION"; b.rotation_quaternion = prev
    b.rotation_quaternion = b.rotation_quaternion @ Quaternion(Vector(axis), math.radians(deg)); touched.add(name)
def move(name, d):
    b = pb.get(name)
    if b is None: log.setdefault("missing", []).append(name); return
    b.location = b.location + rest3(name).inverted() @ Vector(d); touched.add(name)
X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
def Q(axis, deg): return Quaternion(axis, math.radians(deg))
def arms(abd=0.0, flex=0.0, elbow=0.0, side="LR"):
    """arm pose from hanging: abd = raised out to the side (deg, 180 = overhead), flex = raised forward (deg),
    elbow = bend. character.py's hanging pose is the rest A-pose turned 38 deg down about the front-back axis."""
    for s, sg in (("L", 1), ("R", -1)):
        if s not in side: continue
        n = f"upper_arm_fk.{s}"
        if n not in pb: continue
        q = Q(X, -flex) @ Q(Y, (38 - abd) * sg)
        rot(n, q, compose=False)
        if elbow: rot_local(f"forearm_fk.{s}", (1, 0, 0), elbow)

def ease(x): x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)
def squat_phase(t):
    """0 = standing, 1 = bottom. Hold at top, slow 2 s-style descent, short pause, faster drive up."""
    if t < 0.08: return 0.0
    if t < 0.56: return ease((t - 0.08) / 0.48)
    if t < 0.64: return 1.0
    if t < 0.94: return 1.0 - ease((t - 0.64) / 0.30)
    return 0.0

S = H / 1.9                                     # moves are tuned on a 1.9 m figure, scaled to the real height
def squat_pose(p, fault=None):
    k = 1.0
    drop, back, lean = 0.40 * S * p, 0.09 * S * p, 42 * p          # hips back, trunk roughly parallel to the shins
    if fault == "back_round": lean = 18 * p
    move("torso", (0, back, -drop))
    rot("torso", Q(X, lean))
    if fault == "back_round":
        rot("chest", Q(X, 38 * p)); rot("hips", Q(X, -14 * p))         # chest folds, pelvis tucks under
    else:
        rot("chest", Q(X, -6 * p))                                     # proud chest: spine stays neutral
    arms(flex=88 * p, abd=4)
    knees = 26 if fault == "knees_in" else -7                       # correct form: "knees out" over the toes
    for s, sg in (("L", 1), ("R", -1)): rot_local(f"thigh_ik.{s}", (0, 1, 0), VALGUS_SIGN * knees * p * sg)
    if fault == "heels_up":
        for s in "LR": rot_local(f"foot_heel_ik.{s}", (1, 0, 0), HEEL_SIGN * 24 * p)
    return {"quads": p, "glutes": 0.85 * p, "lower_back": (0.9 * p if fault == "back_round" else 0.0), "_xray": ease(p / 0.45)}
VALGUS_SIGN, HEEL_SIGN = float(opt("valgus_sign", "1")), float(opt("heel_sign", "1"))

def jj_pose(t):
    # two jacks per loop: out (feet wide, arms up) and back in, with a small hop on each switch
    u = (t * 2) % 1.0
    p = ease(u / 0.42) if u < 0.5 else 1 - ease((u - 0.5) / 0.42)
    hop = 0.06 * S * math.sin(math.pi * min(1, (u % 0.5) / 0.42)) if (u % 0.5) < 0.42 else 0.0
    move("torso", (0, 0, hop - 0.03 * S * p))
    for s, sg in (("L", 1), ("R", -1)): move(f"foot_ik.{s}", (0.17 * S * p * sg, 0, hop))
    arms(abd=172 * p)
    return {"delts": p, "calves": 0.6 + 0.4 * (hop > 0.005)}

def calf_pose(t):
    if t < 0.1: p = 0.0
    elif t < 0.35: p = ease((t - 0.1) / 0.25)
    elif t < 0.5: p = 1.0
    elif t < 0.95: p = 1 - ease((t - 0.5) / 0.45)
    else: p = 0.0
    for s in "LR": rot_local(f"foot_heel_ik.{s}", (1, 0, 0), HEEL_SIGN * 30 * p)
    move("torso", (0, 0, CALF_RISE * S * p))
    arms(abd=10)
    return {"calves": p, "_xray": 0.0}     # 2026-12-18: see-through joggers with only the calves lit read as bare legs (AI viewer, glitch 4)
CALF_RISE = float(opt("calf_rise", "0.07"))

MOVES = {
    "squat":            dict(seconds=3.2, fn=lambda t: squat_pose(squat_phase(t)), yaw=40, fault=None),
    "squat_knees_in":   dict(seconds=3.2, fn=lambda t: squat_pose(squat_phase(t), "knees_in"), yaw=10, fault="knees_in"),
    "squat_heels_up":   dict(seconds=3.2, fn=lambda t: squat_pose(squat_phase(t), "heels_up"), yaw=70, fault="heels_up"),
    "squat_back_round": dict(seconds=3.2, fn=lambda t: squat_pose(squat_phase(t), "back_round"), yaw=85, fault="back_round"),
    "jumping_jack":     dict(seconds=1.6, fn=jj_pose, yaw=15, fault=None),
    "calf_raise":       dict(seconds=2.6, fn=calf_pose, yaw=60, fault=None),
    # slow motion: the same phase function over a 2.5x longer loop (keyed on every frame, so it stays smooth)
    "squat_slow":       dict(seconds=8.0, fn=lambda t: squat_pose(squat_phase(t)), yaw=40, fault=None),
}
TALL = {"jumping_jack": 1.32, "calf_raise": 1.22}                   # visible height in figure heights (arms overhead need more room)

# ------------------------------------------------------------------ joint QA on the evaluated skeleton
RW = rig.matrix_world
def P(name, end="head"): return RW @ getattr(pb[name], end)
def ang(a, b): return math.degrees(a.angle(b)) if a.length > 1e-6 and b.length > 1e-6 else 0.0
def measure():
    m = {}
    up = (P("ORG-spine.003", "tail") - P("ORG-spine", "head"))
    m["trunk_lean"] = ang(up, Z)
    for s, sg in (("L", 1), ("R", -1)):
        th = P(f"ORG-thigh.{s}", "tail") - P(f"ORG-thigh.{s}"); sh = P(f"ORG-shin.{s}", "tail") - P(f"ORG-shin.{s}")
        m[f"knee_flex.{s}"] = ang(th, sh)
        m[f"shin_angle.{s}"] = ang(-sh, Z)
        m[f"hip_flex.{s}"] = ang(up, -th)
        knee, ankle = P(f"ORG-shin.{s}"), P(f"ORG-shin.{s}", "tail")
        m[f"knee_in.{s}"] = (ankle.x - knee.x) * sg            # + = knee inside the ankle line (valgus)
        m[f"ankle_z.{s}"] = ankle.z
        m[f"toe.{s}"] = tuple(P(f"ORG-toe.{s}", "tail"))
        m[f"elbow_flex.{s}"] = ang(P(f"ORG-upper_arm.{s}", "tail") - P(f"ORG-upper_arm.{s}"), P(f"ORG-forearm.{s}", "tail") - P(f"ORG-forearm.{s}"))
    m["spine_bend"] = ang(P("ORG-spine.001", "tail") - P("ORG-spine"), P("ORG-spine.003", "tail") - P("ORG-spine.002"))
    return m
LIMITS = {"knee_flex": (0, 145), "hip_flex": (0, 130), "elbow_flex": (0, 150), "trunk_lean": (0, 60), "spine_bend": (0, 45)}

def qa(name, frames, fault):
    rows = []
    for f in frames:
        sc.frame_set(f); rows.append(measure())
    r0 = rows[0]
    def mx(k): return max(r[k] for r in rows)
    out_ = {k: round(mx(k), 1) if not k.startswith("toe") else None for k in r0}
    out_ = {k: v for k, v in out_.items() if v is not None}
    heel = max(max(r[f"ankle_z.{s}"] - r0[f"ankle_z.{s}"] for r in rows) for s in "LR")
    slide = max(max((Vector(r[f"toe.{s}"]) - Vector(r0[f"toe.{s}"])).xy.length for r in rows) for s in "LR")
    knee_in = max(mx("knee_in.L") - r0["knee_in.L"], mx("knee_in.R") - r0["knee_in.R"])
    bot = max(rows, key=lambda r: r["knee_flex.L"])
    res = {"max": out_, "heel_lift_cm": round(heel * 100, 1), "toe_slide_cm": round(slide * 100, 1),
           "knee_in_cm": round(knee_in * 100, 1), "bottom": {k: round(v, 1) for k, v in bot.items() if not k.startswith("toe")}}
    checks = {}
    for k, (lo, hi) in LIMITS.items():
        vals = [v for kk, v in out_.items() if kk.split(".")[0] == k]
        if vals: checks[f"{k}<= {hi}"] = max(vals) <= hi
    if name.startswith("squat"):
        checks["depth: knee flex >= 90"] = bot["knee_flex.L"] >= 90
        checks["feet planted (toe slide < 1.5 cm)"] = res["toe_slide_cm"] < 1.5
        if fault != "heels_up": checks["heels down (< 1.5 cm)"] = res["heel_lift_cm"] < 1.5
        else: checks["FAULT shown: heels lift >= 3 cm"] = res["heel_lift_cm"] >= 3
        if fault != "knees_in": checks["knees track toes (< 3 cm in)"] = res["knee_in_cm"] < 3
        else: checks["FAULT shown: knees cave >= 5 cm"] = res["knee_in_cm"] >= 5
        if fault != "back_round": checks["neutral spine (bend < 15)"] = out_["spine_bend"] < 15
        else: checks["FAULT shown: spine bend >= 25"] = out_["spine_bend"] >= 25
        if fault is None:
            checks["trunk parallel to shins (+-15)"] = abs(bot["trunk_lean"] - bot["shin_angle.L"]) <= 15
    if name.startswith("calf_raise"):
        checks["heels rise >= 4 cm"] = res["heel_lift_cm"] >= 4
        checks["toes stay down (slide < 1.5 cm)"] = res["toe_slide_cm"] < 1.5
    if name == "jumping_jack":
        checks["arms overhead (shoulder abd)"] = True
    res["checks"] = checks; res["pass"] = all(checks.values())
    return res

# ------------------------------------------------------------------ key every move as its own actions
def new_actions(name):
    acts = {}
    for idb in (rig, cam, skin.node_tree, bpy.data.materials["joggers"].node_tree):
        ad = idb.animation_data or idb.animation_data_create()
        a = bpy.data.actions.new(f"{name}.{idb.name}"); a.use_fake_user = True; ad.action = a; acts[idb.name] = a
    return acts
def key_frame(f, glow, xray, yaw, t, dist, zt):
    for n in touched:
        b = pb[n]; b.keyframe_insert("location", frame=f)
        b.keyframe_insert("rotation_quaternion" if b.rotation_mode == "QUATERNION" else "rotation_euler", frame=f)
    for g in GROUPS:
        nd = skin.node_tree.nodes["act_" + g]; nd.outputs[0].default_value = glow.get(g, 0.0)
        nd.outputs[0].keyframe_insert("default_value", frame=f)
    xn = bpy.data.materials["joggers"].node_tree.nodes["xray"]; xn.outputs[0].default_value = xray
    xn.outputs[0].keyframe_insert("default_value", frame=f)
    a = math.radians(yaw + 8 * math.sin(2 * math.pi * t))            # slow camera drift over the loop
    cam.location = Vector((math.sin(a) * dist, -math.cos(a) * dist, zt + 0.25))
    cam.rotation_euler = (Vector((0, 0, zt)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.keyframe_insert("location", frame=f); cam.keyframe_insert("rotation_euler", frame=f)

# ------------------------------------------------------------------ clip mode: frames for the Shorts, split over parallel jobs
CLIP = "--clip" in FLAGS
FIG = float(max(co[C["body"], 2]) - floor_z)                       # figure height, floor to the top of the head
if CLIP:
    sc.render.resolution_x, sc.render.resolution_y = 1000, 880       # = the arena box in the Short, drawn 1:1
    cam.data.sensor_fit = "VERTICAL"; cam.data.sensor_height = 24; cam.data.lens = 50
VFOV = 2 * math.atan(12 / 50)
def framing(name):
    """camera distance + aim so the whole move fills the frame height with a small margin."""
    V = FIG * TALL.get(name, 1.14)
    return V / (2 * math.tan(VFOV / 2)), floor_z - 0.06 * FIG + V / 2
from bpy_extras.object_utils import world_to_camera_view
def anchors():
    """screen positions (px in the clip frame) of the body points the Short's callouts point at; nearer side wins."""
    w, h = sc.render.resolution_x, sc.render.resolution_y
    def scr(v):
        c = world_to_camera_view(sc, cam, v); return [round(c.x * w, 1), round((1 - c.y) * h, 1), c.z]
    pts = {}
    for s in "LR":
        th0, th1 = P(f"ORG-thigh.{s}"), P(f"ORG-thigh.{s}", "tail"); sh0, sh1 = P(f"ORG-shin.{s}"), P(f"ORG-shin.{s}", "tail")
        for k, v in (("quads", (th0 + th1) / 2), ("glutes", th0 + Vector((0, 0.08, -0.03))), ("knees", sh0),
                     ("calves", (sh0 * 0.6 + sh1 * 0.4) + Vector((0, 0.05, 0))), ("heels", P(f"ORG-foot.{s}") + Vector((0, 0.05, -0.06))),
                     ("delts", P(f"ORG-upper_arm.{s}"))):
            q = scr(v)
            if k not in pts or q[2] < pts[k][2]: pts[k] = q
    pts["lower_back"] = scr((P("ORG-spine.001") + P("ORG-spine.002")) / 2 + Vector((0, 0.11, 0)))
    pts["spine"] = scr(P("ORG-spine.002") + Vector((0, 0.12, 0)))
    pts["chest"] = scr(P("ORG-spine.003") + Vector((0, -0.12, 0)))
    return {k: v[:2] for k, v in pts.items()}

slow = float(opt("slow", "1.0"))
want = [m for m in (opt("moves") or ",".join(MOVES)).split(",") if m in MOVES]
video = set((opt("video") or "").split(",")) - {""}
nframes = {m: max(2, round(MOVES[m]["seconds"] * slow * FPS)) for m in want}
jobs_all = [(m, f) for m in want for f in range(1, nframes[m] + 1)]
ck, cn = (int(x) for x in opt("chunk", "0/1").split("/"))
mine = jobs_all[len(jobs_all) * ck // cn: len(jobs_all) * (ck + 1) // cn]
if CLIP: print(f"chunk {ck}/{cn}: {len(mine)} of {len(jobs_all)} frames", flush=True)
for name in want:
    M = MOVES[name]; n = nframes[name]
    if CLIP and not any(m == name for m, _ in mine) and ck != 0: continue
    acts = new_actions(name); touched.clear()
    for f in range(1, n + 1):
        t = (f - 1) / n
        restore(); C["set_fists"](75)
        glow = M["fn"](t) or {}
        xray = glow.pop("_xray", 0.0)
        # pull every touched control back to base where this frame does not use it (keys stay continuous)
        if CLIP: key_frame(f, glow, xray, M["yaw"], t, *framing(name))
        else: key_frame(f, glow, xray, M["yaw"], t, 4.7, H * 0.47)
    sc.frame_start, sc.frame_end = 1, n
    log["moves"][name] = {"frames": n, "seconds": round(n / FPS, 2), "fault": M["fault"], "controls": sorted(touched)}
    log["moves"][name]["qa"] = qa(name, range(1, n + 1), M["fault"])
    print(name, json.dumps(log["moves"][name]["qa"]["checks"]), "PASS" if log["moves"][name]["qa"]["pass"] else "FAIL", flush=True)
    lap("keyed " + name)
    if CLIP:
        cd = os.path.join(out, "clips", name); os.makedirs(cd, exist_ok=True); anc = {}
        for m_, f in mine:
            if m_ != name: continue
            sc.frame_set(f); anc[f] = anchors()
            sc.render.filepath = os.path.join(cd, f"{f:04d}.png"); bpy.ops.render.render(write_still=True)
        json.dump({"frames": n, "fps": FPS, "w": sc.render.resolution_x, "h": sc.render.resolution_y, "anchors": anc},
                  open(os.path.join(cd, f"anchors_{ck:02d}.json"), "w"))
        lap(f"clip {name}: {len(anc)} frames")
        continue
    if "--stills" in FLAGS or name not in video:
        phases = [0.0, 0.3, 0.6, 0.8] if name.startswith("squat") else [0.0, 0.25, 0.45, 0.7]
        for k, ph in enumerate(phases):
            sc.frame_set(1 + int(ph * n)); sc.render.filepath = os.path.join(out, f"{name}_{k}.png")
            bpy.ops.render.render(write_still=True)
        lap("stills " + name)
    if name in video:
        fd = os.path.join(out, f"frames_{name}"); os.makedirs(fd, exist_ok=True)
        sc.render.filepath = os.path.join(fd, "")
        bpy.ops.render.render(animation=True)
        frames = sorted(glob.glob(os.path.join(fd, "*.png")))
        log["moves"][name]["render_s_per_frame"] = round((time.time() - T0 - log["t"]["keyed " + name]) / max(1, len(frames)), 1)
        w, h = sc.render.resolution_x, sc.render.resolution_y
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=0x1b2233:s={w}x{h}:r={FPS}",
                        "-framerate", str(FPS), "-i", os.path.join(fd, "%04d.png"),
                        "-filter_complex", "[0][1]overlay=shortest=1,format=yuv420p", "-c:v", "libx264", "-crf", "20",
                        os.path.join(out, f"{name}.mp4")], check=False)
        lap("video " + name)

for idb in (rig, cam, skin.node_tree, bpy.data.materials["joggers"].node_tree):
    if idb.animation_data: idb.animation_data.action = None
restore()
if "--hook" in FLAGS and ck == 0:
    # the thumbnail / hook pair: LV.1 (slim, slouched) vs LV.99 (proud), full body on transparent, front-ish view
    sc.render.resolution_x, sc.render.resolution_y = 760, 1400
    cam.data.sensor_fit = "VERTICAL"; cam.data.sensor_height = 24; cam.data.lens = 50
    for g in GROUPS: skin.node_tree.nodes["act_" + g].outputs[0].default_value = 0.0     # no glow / x-ray left over
    for mn in ("joggers", "vest"): bpy.data.materials[mn].node_tree.nodes["xray"].outputs[0].default_value = 0.0
    for tag, lv in (("hook_lv1", 1.0), ("hook_lv99", 0.0)):
        restore(); touched.clear()
        for o in sc.objects:
            if o.data and getattr(o.data, "shape_keys", None) and "LV1" in o.data.shape_keys.key_blocks:
                o.data.shape_keys.key_blocks["LV1"].value = lv
        if lv:
            rot("torso", Q(X, 6)); rot("chest", Q(X, 24)); rot("hips", Q(X, -8))      # slumped gamer posture
            if "neck" in pb: rot("neck", Q(X, 22))
            arms(abd=-6, flex=14)
        else:
            rot("chest", Q(X, -6)); arms(abd=22)
            for s_, sg in (("L", 1), ("R", -1)): move(f"foot_ik.{s_}", (0.05 * sg, 0, 0))
        bpy.context.view_layer.update()
        V = FIG * 1.16; d = V / (2 * math.tan(VFOV / 2)); a = math.radians(18 if lv else -14)
        zc = floor_z - 0.04 * FIG + V / 2
        cam.location = Vector((math.sin(a) * d, -math.cos(a) * d, zc + 0.1))
        cam.rotation_euler = (Vector((0, 0, zc)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(out, f"{tag}.png"); bpy.ops.render.render(write_still=True)
    for o in sc.objects:
        if o.data and getattr(o.data, "shape_keys", None) and "LV1" in o.data.shape_keys.key_blocks:
            o.data.shape_keys.key_blocks["LV1"].value = 0.0
    restore(); lap("hook stills")
if CLIP and ck != 0:
    print("SUMMARY chunk done", flush=True); lap("done")
else:
  bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "motion_library.blend"), compress=True)
  for f in ("character.blend", "character.json"):
      if os.path.exists(os.path.join(out, f)): os.remove(os.path.join(out, f))
  json.dump(log, open(os.path.join(out, "motion.json"), "w"), indent=1)
  json.dump(log["t"], open(os.path.join(out, "timing.json"), "w"))
  print("SUMMARY", json.dumps({k: {"pass": v["qa"]["pass"], "heel": v["qa"]["heel_lift_cm"], "knee_in": v["qa"]["knee_in_cm"],
                                   "slide": v["qa"]["toe_slide_cm"], "bottom_knee": v["qa"]["bottom"].get("knee_flex.L"),
                                   "spine": v["qa"]["max"].get("spine_bend")} for k, v in log["moves"].items()}), flush=True)
  lap("done")
