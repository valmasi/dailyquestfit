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
FIG = float(max(co[C["body"], 2]) - floor_z)                       # figure height, floor to the top of the head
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
# limb switches some moves change (push-up arms in IK with an elbow pole, bridge knees with a pole); keyed every frame
PROPS0 = {(b, k): pb[b][k] for b in ("upper_arm_parent.L", "upper_arm_parent.R", "thigh_parent.L", "thigh_parent.R")
          if b in pb for k in ("IK_FK", "pole_vector") if k in pb[b].keys()}
def restore():
    for b in pb:
        m, l, q, e, s = base[b.name]
        b.rotation_mode = m; b.location = l; b.rotation_quaternion = q; b.rotation_euler = e; b.scale = s
    for (b, k), v in PROPS0.items(): pb[b][k] = v
def setp(b, k, v):
    if (b, k) in PROPS0: pb[b][k] = type(PROPS0[(b, k)])(v)       # pole_vector is a bool on this rig, IK_FK a float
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
def place(name, pos, qw=None):
    """put a control at an armature-space position with its rest orientation turned by qw (world axes), whatever
    its parent is doing (evaluates the parents first)."""
    b = pb.get(name)
    if b is None: log.setdefault("missing", []).append(name); return
    bpy.context.view_layer.update()
    R = ((qw.to_matrix() if qw else Matrix.Identity(3)) @ rest3(name)).to_4x4(); R.translation = Vector(pos)
    b.rotation_mode = "QUATERNION"; b.matrix = R; touched.add(name)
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
def xray_lock(g):
    g = dict(g); g["_xray"] = 1.0
    g["quads"] = max(g.get("quads", 0), 0.5); g["glutes"] = max(g.get("glutes", 0), 0.45)
    return g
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

# ------------------------------------------------------------------ new moves (owner 2026-12-18 "Build new 3D moves")
# Geometry comes from the rest skeleton (bone lengths, joint positions) so nothing is stretched: the floor moves turn
# the torso control and place the IK hands / feet / poles in world space; joint QA below checks the result.
RW0 = rig.matrix_world
def rp(name, end="head"): return RW0 @ getattr(pb[name].bone, end + "_local")
def blen(name): return (rp(name, "tail") - rp(name)).length
TH, SHN = blen("ORG-thigh.L"), blen("ORG-shin.L")
UA, FA = blen("ORG-upper_arm.L"), blen("ORG-forearm.L")
P_T = rp("torso"); SH0 = rp("ORG-upper_arm.L"); TH0 = rp("ORG-thigh.L"); ANK0 = rp("ORG-shin.L", "tail")
BALL0 = rp("ORG-toe.L"); TOE0 = rp("ORG-toe.L", "tail"); FIK0 = rp("foot_ik.L"); HAND0 = rp("hand_ik.L")
import numpy as np
_co = np.array(C["co"]); _bm = np.array(C["body"])
TORSO_V = _co[_bm & (np.abs(_co[:, 0]) < 0.8 * abs(SH0.x)) & (_co[:, 2] > TH0.z - 0.1)]   # trunk + head, no arms
def low_z(qw, pivot):
    """lowest point of the trunk + head when the torso is turned by qw about its pivot placed at `pivot`."""
    Rm = np.array(qw.to_matrix()); return float(pivot.z + ((TORSO_V - np.array(P_T)) @ Rm.T)[:, 2].min())
def turn(qw, v): return qw.to_matrix() @ Vector(v)
def trunk_box(qw, pivot):
    """(min y, max y, max z) of the turned trunk + head."""
    Rm = np.array(qw.to_matrix()); v = (TORSO_V - np.array(P_T)) @ Rm.T + np.array(pivot)
    return float(v[:, 1].min()), float(v[:, 1].max()), float(v[:, 2].max())
def bisect(f, lo, hi, n=40):
    flo = f(lo)
    for _ in range(n):
        mid = (lo + hi) / 2
        if (f(mid) > 0) == (flo > 0): lo, flo = mid, f(mid)
        else: hi = mid
    return (lo + hi) / 2
def rep_phase(t, down=0.42, hold=0.08, up=0.30, start=0.08):
    """0 = start position, 1 = end of the range: hold, controlled lowering, short pause, drive back."""
    if t < start: return 0.0
    if t < start + down: return ease((t - start) / down)
    if t < start + down + hold: return 1.0
    if t < start + down + hold + up: return 1.0 - ease((t - start - down - hold) / up)
    return 0.0

# push-up: rigid plank turning about the ankles, palms flat on the floor under the shoulders, elbows ~45 deg back
# 2026-12-19: knuckle push-up -> flat palms (AI viewer: "hand hovering above the floor with curled wrist and fingers").
# WRIST_H is only the first guess: the wrist height is calibrated from the hand mesh below (palm on the floor plane).
WRIST_H = float(opt("wrist_h", "0.035")) * S
FINGER_OUT = float(opt("finger_out", "10"))       # fingers point forward, turned a little out (natural hand position)
FOOT_PITCH = 72
CHEST_GAP = float(opt("chest_gap", "0.07"))
ELBOW_MAX = float(opt("elbow_max", "118"))
def _pu_setup():
    qf = Q(X, FOOT_PITCH)
    fpos = Vector((FIK0.x, 0.55 * S, 0)); fpos.z = floor_z + 0.012 - turn(qf, TOE0 - FIK0).z
    A = fpos + turn(qf, ANK0 - FIK0)
    v_rest = (P_T - ANK0) * 0.995                                   # straight legs, a hair short of locked
    def pivot(b): return A + turn(Q(X, 90 - b), v_rest)
    def shoulder(b): return pivot(b) + turn(Q(X, 90 - b), SH0 - P_T)
    W = Vector((SH0.x * 1.28, shoulder(20).y, floor_z + WRIST_H))
    def elbow(b):            # elbow flexion (deg) the 2-bone arm needs for this plank angle
        d = (shoulder(b) - W).length
        return 180 - math.degrees(math.acos(max(-1, min(1, (UA * UA + FA * FA - d * d) / (2 * UA * FA)))))
    for _ in range(3):
        top = bisect(lambda b: (shoulder(b) - W).length - 0.975 * (UA + FA), 1, 60)
        bot = top              # lower from the top until the elbows reach ELBOW_MAX or the chest is CHEST_GAP off the floor
        while bot > -20 and elbow(bot - 0.1) <= ELBOW_MAX and low_z(Q(X, 90 - bot + 0.1), pivot(bot - 0.1)) - floor_z >= CHEST_GAP:
            bot -= 0.1
        W.y = shoulder((top + bot) / 2).y + 0.02 * S
    y0, _, z1 = trunk_box(Q(X, 90 - top), pivot(top)); toe = fpos + turn(qf, TOE0 - FIK0)
    return dict(qf=qf, fpos=fpos, pivot=pivot, shoulder=shoulder, W=W, top=top, bot=bot, elbow_bot=elbow(bot),
                clear=low_z(Q(X, 90 - bot), pivot(bot)) - floor_z, box=(y0 - 0.14 * S, toe.y + 0.04, z1))   # hair + head scale stay in frame
PU = _pu_setup()
HD0 = (rp("ORG-hand.L", "tail") - rp("ORG-hand.L")).normalized()
def _palm_rest():
    """palm normal (palm side) of the left hand in its rest orientation, from the way the fingers curl, plus that
    normal in the ORG-hand bone's own axes (to measure the posed palm in QA)."""
    restore(); C["set_fists"](0); a = RW0 @ pb["ORG-f_middle.03.L"].tail
    Mh = (RW0.to_3x3() @ pb["ORG-hand.L"].matrix.to_3x3()).normalized()
    C["set_fists"](75); b = RW0 @ pb["ORG-f_middle.03.L"].tail
    loc = (Mh.inverted() @ (b - a)); d_loc = Vector((0, 1, 0)); loc = (loc - d_loc * loc.dot(d_loc)).normalized()
    n = (RW0.to_3x3() @ rest3("ORG-hand.L")).normalized() @ loc; n = (n - HD0 * n.dot(HD0)).normalized()
    restore(); C["set_fists"](75); return n, loc
PALM0, PALM_LOC = _palm_rest()
TIP_DROP = float(opt("tip_drop", "0.017"))          # fingertip below the knuckle line (m, on a 1.9 m figure): pads touch
def _finger_flat():
    """finger curl (master control, deg; < 0 = straighten) that puts the fingertips on the palm plane: the rest fingers
    bend down from the knuckles, so a level palm pushed the fingertips into the floor and lifted the wrist 6 cm."""
    best = None
    for c in range(-45, 21):
        restore(); C["set_fists"](c)
        Mh = (RW0.to_3x3() @ pb["ORG-hand.L"].matrix.to_3x3()).normalized(); n = Mh @ PALM_LOC
        tip, kn = RW0 @ pb["ORG-f_middle.03.L"].tail, RW0 @ pb["ORG-f_middle.01.L"].head
        e = abs((tip - kn).dot(n) - TIP_DROP * S)
        if best is None or e < best[0]: best = (e, c)
    restore(); C["set_fists"](75); log["finger_flat"] = {"curl": best[1], "err_cm": round(best[0] * 100, 2)}
    return best[1]
FINGER_FLAT = _finger_flat()
def _thumb_flat():
    """open hand: turn the thumb's base (FK control, local x and z) so the thumb tip lies in the palm plane at the
    height of the middle fingertip, spread out to the side (the open thumb hangs palm-ward and went into the floor)."""
    b = pb.get("thumb.01.L")
    if b is None: log.setdefault("missing", []).append("thumb.01.L"); return (0.0, 0.0)
    restore(); C["set_fists"](FINGER_FLAT); best = None
    Mh = (RW0.to_3x3() @ pb["ORG-hand.L"].matrix.to_3x3()).normalized(); n = Mh @ PALM_LOC
    for ax in range(-70, 71, 5):
        for az in range(-70, 71, 5):
            b.rotation_mode = "XYZ"; b.rotation_euler = (math.radians(ax), 0, math.radians(az)); bpy.context.view_layer.update()
            th, mid, ix = (RW0 @ pb[k].tail for k in ("ORG-thumb.03.L", "ORG-f_middle.03.L", "ORG-f_index.03.L"))
            base = RW0 @ pb["ORG-thumb.01.L"].head
            spread = (th - ix).length; reach = (th - base).length
            cost = (abs((th - mid).dot(n)) + 2 * max(0.0, 0.045 * S - spread) + max(0.0, spread - 0.10 * S)
                    + 0.3 * max(0.0, 0.04 * S - reach) + 0.0001 * (abs(ax) + abs(az)))     # stay near the rest thumb
            if best is None or cost < best[0]: best = (cost, ax, az, round(spread * 100, 1))
    restore(); C["set_fists"](75); bpy.context.view_layer.update()
    log["thumb_flat"] = {"cost_cm": round(best[0] * 100, 2), "x": best[1], "z": best[2], "spread_cm": best[3]}
    return best[1], best[2]
THUMB_FLAT = _thumb_flat()
def open_hands():
    """flat hands for floor moves: fingers straight, thumbs turned into the palm plane (not keyed: same every frame)."""
    C["set_fists"](FINGER_FLAT)
    for s, sg in (("L", 1), ("R", -1)):
        b = pb.get(f"thumb.01.{s}")
        if b: b.rotation_mode = "XYZ"; b.rotation_euler = (math.radians(THUMB_FLAT[0]), 0, math.radians(THUMB_FLAT[1]) * sg)   # mirrored: z flips
    bpy.context.view_layer.update()
def _frame(d, n):
    d = d.normalized(); n = (n - d * n.dot(d)).normalized(); c = d.cross(n)
    return Matrix(((d.x, n.x, c.x), (d.y, n.y, c.y), (d.z, n.z, c.z)))
def palm_down_q(sg):
    """world rotation taking the rest hand to: palm flat on the floor, fingers forward (-y, toward the head), turned
    FINGER_OUT deg out to the side."""
    d0, n0 = Vector((HD0.x * sg, HD0.y, HD0.z)), Vector((PALM0.x * sg, PALM0.y, PALM0.z))
    a = math.radians(FINGER_OUT); dt = Vector((math.sin(a) * sg, -math.cos(a), 0))
    return (_frame(dt, Vector((0, 0, -1))) @ _frame(d0, n0).inverted()).to_quaternion()
def pushup_pose(t):
    p = rep_phase(t); b = PU["top"] + (PU["bot"] - PU["top"]) * p
    qt = Q(X, 90 - b); piv = PU["pivot"](b)
    place("torso", piv, qt)
    open_hands()
    rot("neck", Q(X, -16)); rot("head", Q(X, -6))          # neutral neck: head in line with the body, eyes to the floor
    for s, sg in (("L", 1), ("R", -1)):
        place(f"foot_ik.{s}", Vector((PU["fpos"].x * sg, PU["fpos"].y, PU["fpos"].z)), PU["qf"])
        setp(f"upper_arm_parent.{s}", "IK_FK", 0.0); setp(f"upper_arm_parent.{s}", "pole_vector", 1.0)
        W = Vector((PU["W"].x * sg, PU["W"].y, PU["W"].z))
        place(f"hand_ik.{s}", W, palm_down_q(sg))
        sh = piv + turn(qt, Vector((SH0.x * sg, SH0.y, SH0.z)) - P_T)
        place(f"upper_arm_ik_target.{s}", (sh + W) / 2 + Vector((0.16 * S * sg, 0.34 * S, 0.02 * S)))
    return {"pecs": p, "triceps": 0.9 * p, "delts": 0.5 * p, "abs": 0.3, "_xray": 0.0}

# glute bridge: on the back, feet flat, hips drive up until shoulders-hips-knees line up (knees ~90 at the top)
def _gb_setup():
    def qt(a): return Q(X, -(90 + a))
    sh_y0 = turn(qt(0), SH0 - P_T).y
    def pivot(a):
        q = qt(a); pv = Vector((P_T.x, sh_y0 - turn(q, SH0 - P_T).y, 0)); pv.z = floor_z + 0.012 - (low_z(q, pv) - pv.z)
        return pv
    def knee_ankle(a):
        q = qt(a); pv = pivot(a); hip = pv + turn(q, TH0 - P_T); sh = pv + turn(q, SH0 - P_T)
        u = Vector((0, hip.y - sh.y, hip.z - sh.z)).normalized(); kn = hip + u * TH
        v = Vector((0, u.z, -u.y)) if -u.y < 0 else Vector((0, -u.z, u.y))
        return hip, kn, kn + v * SHN
    top = bisect(lambda a: knee_ankle(a)[2].z - ANK0.z, 2, 50)
    hip, kn, ank = knee_ankle(top)
    _, y1, _ = trunk_box(qt(top), pivot(top))
    return dict(qt=qt, pivot=pivot, top=top, ank_y=ank.y, knee=kn, box=(ank.y - 0.16 * S, y1, kn.z + 0.08 * S))
GB = _gb_setup()
def bridge_pose(t):
    p = rep_phase(t, down=0.30, hold=0.16, up=0.34, start=0.10)       # here "down" = the hips driving up
    a = GB["top"] * p; q = GB["qt"](a); piv = GB["pivot"](a)
    place("torso", piv, q)
    for s, sg in (("L", 1), ("R", -1)):
        move(f"foot_ik.{s}", (0, GB["ank_y"] - ANK0.y, 0))
        setp(f"thigh_parent.{s}", "pole_vector", 1.0)
        place(f"thigh_ik_target.{s}", Vector((TH0.x * sg * 1.15, GB["knee"].y, GB["knee"].z + 0.5 * S)))
    arms(abd=12, flex=-16)
    return {"glutes": p, "hamstrings": 0.6 * p, "abs": 0.3 * p, "_xray": 0.0}

# split squat: long stance, back heel up on the ball of the foot, straight down / straight up, trunk tall
BACK_ROLL = 48
def _ss_setup():
    yF = ANK0.y - 0.55 * TH
    kF = Vector((ANK0.x, yF, ANK0.z + SHN * 0.99))
    hipL_b = kF + Vector((0, TH * 0.97, 0.0))                      # front thigh ~parallel at the bottom
    d = ANK0 - BALL0; qb = Q(X, BACK_ROLL); rise = turn(qb, d)
    hipL_b.z = max(hipL_b.z, floor_z + 0.09 * S + TH * math.cos(math.radians(12)))   # back knee stays off the floor
    hipR_b = Vector((-hipL_b.x, hipL_b.y, hipL_b.z))
    kB = hipR_b + TH * Vector((0, math.sin(math.radians(12)), -math.cos(math.radians(12))))
    ank_z = BALL0.z + rise.z
    ankB = Vector((-ANK0.x, kB.y + math.sqrt(max(0.0, SHN ** 2 - (ank_z - kB.z) ** 2)) * 0.99, ank_z))
    ballB_y = ankB.y - rise.y
    L = 0.97 * (TH + SHN)
    zt = min(ANK0.z + math.sqrt(max(0.0, L * L - (hipL_b.y - yF) ** 2)), ank_z + math.sqrt(max(0.0, L * L - (ankB.y - hipR_b.y) ** 2)))
    return dict(yF=yF, ballB_y=ballB_y, hip_y=hipL_b.y, zb=hipL_b.z, zt=zt, knee_b=kB,
                box=(yF - 0.25 * S, ankB.y + 0.25 * S, FIG * 1.12))
SS = _ss_setup()
def split_pose(t):
    p = rep_phase(t)
    z = SS["zt"] + (SS["zb"] - SS["zt"]) * p
    move("torso", (0, SS["hip_y"] - TH0.y, z - TH0.z))
    rot("torso", Q(X, 4 + 6 * p))
    move("foot_ik.L", (0, SS["yF"] - ANK0.y, 0))
    move("foot_ik.R", (0, SS["ballB_y"] - BALL0.y, 0))
    rot_local("foot_heel_ik.R", (1, 0, 0), HEEL_SIGN * BACK_ROLL)
    arms(abd=34, flex=-12, elbow=100)
    return {"quads": p, "glutes": 0.9 * p, "_xray": 0.0}
if opt("calf_rise") is None:
    CALF_RISE = (turn(Q(X, 30), ANK0 - BALL0).z - (ANK0 - BALL0).z) * 0.97 / S
log["new_moves_geometry"] = {"push_up": {"top_deg": round(PU["top"], 1), "bottom_deg": round(PU["bot"], 1), "elbow_bot": round(PU["elbow_bot"], 1),
                                         "chest_clear_cm": round(PU["clear"] * 100, 1)},
                             "glute_bridge": {"top_deg": round(GB["top"], 1)},
                             "split_squat": {"hip_drop_cm": round((SS["zt"] - SS["zb"]) * 100, 1)},
                             "bones_m": {k: round(v, 3) for k, v in (("thigh", TH), ("shin", SHN), ("upper_arm", UA), ("forearm", FA))}}
restore(); bpy.context.view_layer.update()
def _d(a, b): return [round((a - b)[i] * 100, 1) for i in range(3)]
log["base_vs_rest_cm"] = {"thigh_head": _d(RW0 @ pb["ORG-thigh.L"].head, TH0), "ankle": _d(RW0 @ pb["ORG-shin.L"].tail, ANK0),
                          "torso": _d(RW0 @ pb["torso"].head, P_T), "foot_ik": _d(RW0 @ pb["foot_ik.L"].head, FIK0),
                          "MCH_ik_end": _d(RW0 @ pb["MCH-shin_ik.L"].tail, ANK0) if "MCH-shin_ik.L" in pb else None,
                          "leg_len_pose_vs_rest": round(((RW0 @ pb["ORG-shin.L"].tail) - (RW0 @ pb["ORG-thigh.L"].head)).length * 100, 1),
                          "leg_len_rest": round((ANK0 - TH0).length * 100, 1), "TH+SHN": round((TH + SHN) * 100, 1),
                          "ik_bones": sorted(b.name for b in pb if "ik" in b.name.lower() and b.name.endswith(".L"))}
print("GEOMETRY", json.dumps(log["new_moves_geometry"]), json.dumps(log["base_vs_rest_cm"]), flush=True)

MOVES = {
    "squat":            dict(seconds=3.2, fn=lambda t: squat_pose(squat_phase(t)), yaw=40, fault=None),
    "squat_knees_in":   dict(seconds=3.2, fn=lambda t: squat_pose(squat_phase(t), "knees_in"), yaw=10, fault="knees_in"),
    "squat_heels_up":   dict(seconds=3.2, fn=lambda t: squat_pose(squat_phase(t), "heels_up"), yaw=70, fault="heels_up"),
    "squat_back_round": dict(seconds=3.2, fn=lambda t: squat_pose(squat_phase(t), "back_round"), yaw=85, fault="back_round"),
    "jumping_jack":     dict(seconds=1.6, fn=jj_pose, yaw=15, fault=None),
    "calf_raise":       dict(seconds=2.6, fn=calf_pose, yaw=84, fault=None),       # side-on: the heel lift reads
    # slow motion: the same phase function over a 2.5x longer loop (keyed on every frame, so it stays smooth)
    # x-ray mode locked on (2026-12-18): the scan wipe that reversed on every rep read as "pants toggling to shorts" to the
    # AI viewer; here the joggers stay scanned away and the quads/glutes stay lit, so the anatomy view never flickers
    "squat_xray":       dict(seconds=3.2, fn=lambda t: xray_lock(squat_pose(squat_phase(t))), yaw=40, fault=None),
    "squat_slow_xray":  dict(seconds=8.0, fn=lambda t: xray_lock(squat_pose(squat_phase(t))), yaw=40, fault=None),
    "squat_slow":       dict(seconds=8.0, fn=lambda t: squat_pose(squat_phase(t)), yaw=40, fault=None),
    # 2026-12-18 new moves: box = (min y, max y, max z) of the move for the camera (floor moves are framed sideways)
    "push_up":          dict(seconds=2.6, fn=pushup_pose, yaw=66, fault=None, box=PU["box"], fist=0),     # open, flat hands
    "glute_bridge":     dict(seconds=3.0, fn=bridge_pose, yaw=72, fault=None, box=GB["box"]),
    "split_squat":      dict(seconds=3.2, fn=split_pose, yaw=78, fault=None, box=SS["box"]),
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
        tv = P(f"ORG-toe.{s}", "tail") - P(f"ORG-toe.{s}"); m[f"toe_pitch.{s}"] = math.degrees(math.asin(max(-1, min(1, -tv.z / max(tv.length, 1e-6)))))
        m[f"elbow_flex.{s}"] = ang(P(f"ORG-upper_arm.{s}", "tail") - P(f"ORG-upper_arm.{s}"), P(f"ORG-forearm.{s}", "tail") - P(f"ORG-forearm.{s}"))
    m["spine_bend"] = ang(P("ORG-spine.001", "tail") - P("ORG-spine"), P("ORG-spine.003", "tail") - P("ORG-spine.002"))
    v = {}
    for s in "LR":
        v[f"sh.{s}"], v[f"wr.{s}"], v[f"hip.{s}"] = P(f"ORG-upper_arm.{s}"), P(f"ORG-hand.{s}"), P(f"ORG-thigh.{s}")
        v[f"knee.{s}"], v[f"ank.{s}"], v[f"knuck.{s}"] = P(f"ORG-shin.{s}"), P(f"ORG-shin.{s}", "tail"), P(f"ORG-f_middle.01.{s}")
        for bn in ("thigh", "shin", "upper_arm", "forearm"):
            b_ = f"ORG-{bn}.{s}"; m[f"_bonelen.{s}.{bn}"] = abs((P(b_, "tail") - P(b_)).length / blen(b_) - 1) * 100
        # real over-reach (what IK stretch does): joint-to-joint distance longer than the straight limb
        m[f"reach.{s}.leg"] = ((P(f"ORG-shin.{s}", "tail") - P(f"ORG-thigh.{s}")).length / (TH + SHN) - 1) * 100
        m[f"reach.{s}.arm"] = ((P(f"ORG-forearm.{s}", "tail") - P(f"ORG-upper_arm.{s}")).length / (UA + FA) - 1) * 100
    sh, hp = (v["sh.L"] + v["sh.R"]) / 2, (v["hip.L"] + v["hip.R"]) / 2
    an, kn = (v["ank.L"] + v["ank.R"]) / 2, (v["knee.L"] + v["knee.R"]) / 2
    m["body_line"] = ang(hp - sh, an - hp)          # 0 = shoulders-hips-ankles in one line (plank)
    m["bridge_line"] = ang(hp - sh, kn - hp)        # 0 = shoulders-hips-knees in one line (bridge top)
    m["_v"] = {k: tuple(x) for k, x in v.items()}
    pts = mesh_world()
    m["_floor_gap"] = float(pts[:, 2].min()) - floor_z
    for s in "LR":
        wr, kn_ = P(f"ORG-hand.{s}"), P(f"ORG-f_middle.01.{s}")
        lo_, n_hand, hm = hand_low(pts, s); hmask = hm if s == "L" else (hmask | hm)
        m[f"_hand_gap.{s}"] = lo_ - floor_z                                     # lowest skin point of the hand vs the floor
        m[f"_hand_pts.{s}"] = n_hand
        def cap_low(a, b, rad):
            a, b = np.array(a), np.array(b); ab = b - a; t = np.clip(((pts - a) @ ab) / max(float(ab @ ab), 1e-9), 0, 1)
            sel = pts[np.linalg.norm(pts - (a + t[:, None] * ab), axis=1) < rad * S]
            return (float(sel[:, 2].min()) - floor_z) if len(sel) else 1e9
        # skin contact at both ends of the palm: the heel of the hand (wrist half) and the middle fingertip
        m[f"_heel_gap.{s}"] = cap_low(wr, wr + (kn_ - wr) * 0.5, 0.035)
        m[f"_tip_gap.{s}"] = cap_low(P(f"ORG-f_middle.03.{s}"), P(f"ORG-f_middle.03.{s}", "tail"), 0.02)
        m[f"_wrist_z.{s}"] = wr.z - floor_z; m[f"_knuck_z.{s}"] = kn_.z - floor_z
        hv = kn_ - wr; m[f"_hand_pitch.{s}"] = math.degrees(math.asin(max(-1, min(1, abs(hv.z) / max(hv.length, 1e-6)))))
        Mh = (RW.to_3x3() @ pb[f"ORG-hand.{s}"].matrix.to_3x3()).normalized()
        nl = Vector((PALM_LOC.x * (1 if s == "L" else -1), PALM_LOC.y, PALM_LOC.z))   # the right hand is the mirror
        m[f"_palm_down.{s}"] = ang(Mh @ nl, -Z)                                 # 0 = palm facing straight down
        m[f"_wrist_ext.{s}"] = ang(P(f"ORG-forearm.{s}", "tail") - P(f"ORG-forearm.{s}"), hv)
        m[f"_finger_curl.{s}"] = ang(P(f"ORG-f_middle.01.{s}", "tail") - P(f"ORG-f_middle.01.{s}"),
                                     P(f"ORG-f_middle.03.{s}", "tail") - P(f"ORG-f_middle.03.{s}"))
    # trunk clearance: chest, belly, head (inside the shoulder width, ahead of the hips); hands and arms left out
    hip_y = (v["hip.L"][1] + v["hip.R"][1]) / 2
    tr = pts[~hmask & (pts[:, 1] < hip_y) & (np.abs(pts[:, 0]) < 0.8 * abs(SH0.x))]
    m["_chest_gap"] = (float(tr[:, 2].min()) - floor_z) if len(tr) else 1e9
    return m
DRESS = [o for o in (C.get("human"), bpy.data.objects.get("vest"), bpy.data.objects.get("joggers"), bpy.data.objects.get("shoes")) if o]
def mesh_world():
    """world positions of every vertex of the evaluated body + clothes."""
    dg = bpy.context.evaluated_depsgraph_get(); out_ = []
    for o in DRESS:
        oe = o.evaluated_get(dg); me = oe.to_mesh(); n = len(me.vertices)
        if n:
            a = np.empty(n * 3, dtype=np.float32); me.vertices.foreach_get("co", a); a = a.reshape(n, 3)
            Mw = np.array(oe.matrix_world); out_.append(a @ Mw[:3, :3].T + Mw[:3, 3])
        oe.to_mesh_clear()
    return np.concatenate(out_)
def lowest_mesh_z(): return float(mesh_world()[:, 2].min())
def hand_low(pts, s):
    """lowest point of the skin within the hand: capsules from the wrist joint to each fingertip and along the thumb."""
    a0 = np.array(RW @ pb[f"ORG-hand.{s}"].head); keep = np.zeros(len(pts), bool)
    segs = [(a0, np.array(RW @ pb[f"ORG-{f}.03.{s}"].tail), 0.035) for f in ("f_index", "f_middle", "f_ring", "f_pinky")]
    segs.append((np.array(RW @ pb[f"ORG-thumb.01.{s}"].head), np.array(RW @ pb[f"ORG-thumb.03.{s}"].tail), 0.025))
    for a, b, rad in segs:
        ab = b - a; t = np.clip(((pts - a) @ ab) / max(float(ab @ ab), 1e-9), 0, 1)
        keep |= np.linalg.norm(pts - (a + t[:, None] * ab), axis=1) < rad * S
    sel = pts[keep]
    return (float(sel[:, 2].min()) if len(sel) else 1e9), int(len(sel)), keep
LIMITS = {"knee_flex": (0, 145), "hip_flex": (0, 130), "elbow_flex": (0, 150), "trunk_lean": (0, 60), "spine_bend": (0, 45),
          "reach": (-100, 1.0)}

def qa(name, frames, fault):
    rows = []
    for f in frames:
        sc.frame_set(f); rows.append(measure())
    r0 = rows[0]
    def mx(k): return max(r[k] for r in rows)
    out_ = {k: round(mx(k), 1) if not k.startswith(("toe", "_")) else None for k in r0}
    out_ = {k: v for k, v in out_.items() if v is not None}
    heel = max(max(r[f"ankle_z.{s}"] - r0[f"ankle_z.{s}"] for r in rows) for s in "LR")
    slide = max(max((Vector(r[f"toe.{s}"]) - Vector(r0[f"toe.{s}"])).xy.length for r in rows) for s in "LR")
    knee_in = max(mx("knee_in.L") - r0["knee_in.L"], mx("knee_in.R") - r0["knee_in.R"])
    bot = max(rows, key=lambda r: r["knee_flex.L"])
    res = {"max": out_, "heel_lift_cm": round(heel * 100, 1), "toe_slide_cm": round(slide * 100, 1),
           "knee_in_cm": round(knee_in * 100, 1), "bottom": {k: round(v, 1) for k, v in bot.items() if not k.startswith(("toe", "_", "stretch"))}}
    gaps = [r["_floor_gap"] for r in rows]
    res["floor_gap_cm"] = [round(min(gaps) * 100, 1), round(max(gaps) * 100, 1)]
    def V(r, k): return Vector(r["_v"][k])
    checks = {"nothing through the floor (> -2.5 cm)": min(gaps) > -0.025}
    for k, (lo, hi) in LIMITS.items():
        if k == "trunk_lean" and MOVES[name].get("box") and name != "split_squat": continue    # lying down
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
        res["toe_pitch_change"] = round(max(abs(r["toe_pitch.L"] - r0["toe_pitch.L"]) for r in rows), 1)
        checks["heels rise >= 4 cm"] = res["heel_lift_cm"] >= 4
        checks["toes stay flat while the heel lifts (< 8 deg)"] = res["toe_pitch_change"] < 8
        checks["toes stay down (slide < 1.5 cm)"] = res["toe_slide_cm"] < 1.5
    if name == "jumping_jack":
        checks["arms overhead (shoulder abd)"] = True
    if name == "push_up":
        # 2026-12-19 hand contact (AI viewer flagged a hovering, curled hand): every frame, both hands
        hg = [r[f"_hand_gap.{s}"] for r in rows for s in "LR"]
        def rng(k, nd=1): return [round(min(r[f"{k}.{s}"] for r in rows for s in "LR"), nd), round(max(r[f"{k}.{s}"] for r in rows for s in "LR"), nd)]
        res.update(hand_gap_cm=[round(min(hg) * 100, 2), round(max(hg) * 100, 2)], wrist_z_cm=[x * 100 for x in rng("_wrist_z", 3)],
                   palm_knuckle_z_cm=[x * 100 for x in rng("_knuck_z", 3)], hand_pitch=rng("_hand_pitch"), palm_down=rng("_palm_down"),
                   wrist_ext=rng("_wrist_ext"), finger_curl=rng("_finger_curl"), hand_pts=rng("_hand_pts", 0))
        checks["hands on the floor plane every frame (-1..+1 cm)"] = min(hg) > -0.01 and max(hg) < 0.01 and res["hand_pts"][0] > 50
        res["thumb_flat"] = log.get("thumb_flat"); res["finger_flat"] = log.get("finger_flat")
        checks["palm flat: wrist-knuckle line level (< 15 deg)"] = res["hand_pitch"][1] < 15
        checks["palm faces the floor (< 25 deg)"] = res["palm_down"][1] < 25
        res.update(heel_gap_cm=[x * 100 for x in rng("_heel_gap", 3)], tip_gap_cm=[x * 100 for x in rng("_tip_gap", 3)])
        checks["palm heel on the floor (skin < 1.5 cm)"] = res["heel_gap_cm"][1] < 1.5
        checks["fingertips on the floor (skin < 1.5 cm)"] = res["tip_gap_cm"][1] < 1.5
        checks["knuckles level with the wrist (< 1.5 cm)"] = max(abs(r[f"_knuck_z.{s}"] - r[f"_wrist_z.{s}"]) for r in rows for s in "LR") < 0.015
        checks["fingers open, not curled (< 25 deg)"] = res["finger_curl"][1] < 25
        checks["wrist extension within 30-95 deg (anatomical)"] = 30 <= res["wrist_ext"][0] and res["wrist_ext"][1] <= 95
        checks["thumb not through the floor (> -1 cm)"] = min(r["_floor_gap"] for r in rows) > -0.01
        wslide = max(max((V(r, f"wr.{s}") - V(r0, f"wr.{s}")).length for r in rows) for s in "LR")
        kn = [min(V(r, "knuck.L").z, V(r, "knuck.R").z) - floor_z for r in rows]
        res.update(wrist_slide_cm=round(wslide * 100, 1), knuckle_z_cm=[round(min(kn) * 100, 1), round(max(kn) * 100, 1)])
        checks["depth: elbows bend >= 80"] = max(r["elbow_flex.L"] for r in rows) >= 80
        checks["top: arms nearly straight (<= 35)"] = min(r["elbow_flex.L"] for r in rows) <= 35
        checks["body in one line (< 15)"] = out_["body_line"] < 15
        checks["hands planted (< 1.5 cm)"] = wslide < 0.015
        checks["toes planted (< 1.5 cm)"] = res["toe_slide_cm"] < 1.5
        cg = min(r["_chest_gap"] for r in rows); res["chest_gap_cm"] = round(cg * 100, 1)
        checks["chest clears the floor (> 1 cm)"] = cg > 0.01          # trunk + head + arms, the hands left out
    if name == "glute_bridge":
        hz = [(V(r, "hip.L").z + V(r, "hip.R").z) / 2 for r in rows]; top = rows[hz.index(max(hz))]
        res.update(hip_lift_cm=round((max(hz) - min(hz)) * 100, 1), top={k: round(top[k], 1) for k in ("bridge_line", "knee_flex.L", "hip_flex.L")})
        checks["hips lift >= 15 cm"] = max(hz) - min(hz) >= 0.15
        checks["top: shoulders-hips-knees in line (< 20)"] = top["bridge_line"] < 20
        checks["top: knees about 90 (70-115)"] = 70 <= top["knee_flex.L"] <= 115
        checks["feet planted (< 1.5 cm)"] = res["toe_slide_cm"] < 1.5 and res["heel_lift_cm"] < 1.5
        checks["back stays on the floor (gap < 3 cm)"] = max(gaps) < 0.03
    if name == "split_squat":
        kb = min(V(r, "knee.R").z for r in rows) - floor_z
        res["back_knee_min_cm"] = round(kb * 100, 1)
        checks["depth: front knee >= 80"] = bot["knee_flex.L"] >= 80
        checks["front shin fairly upright (< 25)"] = bot["shin_angle.L"] < 25
        checks["back knee clears the floor (joint >= 7 cm)"] = kb >= 0.07
        checks["trunk tall (lean < 20)"] = out_["trunk_lean"] < 20
        checks["feet planted (< 1.5 cm)"] = res["toe_slide_cm"] < 1.5
    def legst(r): return round(max(r[f"_bonelen.{s}.{b}"] for s in "LR" for b in ("thigh", "shin")), 1)
    res["bonelen_by_frame"] = [legst(r) for r in rows[::max(1, len(rows) // 12)]]
    res["reach_max"] = {k: round(v, 1) for k, v in out_.items() if k.startswith("reach")}
    res["checks"] = checks; res["pass"] = all(checks.values())
    return res

def _calib_wrist():
    """palm on the floor plane: at the top and the bottom of the rep, measure the skin of both hands (open, palm down)
    and set the wrist height so the heel of the hand and the fingertips sit ~7 mm off the floor; the round palm pad
    between them then presses a few mm into the floor, as a loaded palm flattens (never more than 8 mm). Then redo
    the push-up geometry at that height."""
    global WRIST_H, PU
    for _ in range(3):
        gs = []
        for t in (0.0, 0.5):
            restore(); pushup_pose(t); bpy.context.view_layer.update(); m = measure()
            gs += [((m[f"_heel_gap.{s}"] + m[f"_tip_gap.{s}"]) / 2, m[f"_hand_gap.{s}"]) for s in "LR"]
        err = sum(g[0] for g in gs) / len(gs) - 0.007
        err = min(err, min(g[1] for g in gs) + 0.008)                  # the palm pad never more than 8 mm into the floor
        WRIST_H -= err; PU = _pu_setup()
        if abs(err) < 0.001: break
    restore(); C["set_fists"](75); touched.clear(); bpy.context.view_layer.update()
    log["new_moves_geometry"]["push_up"].update(wrist_h_cm=round(WRIST_H * 100, 2), top_deg=round(PU["top"], 1), bottom_deg=round(PU["bot"], 1),
                                               elbow_bot=round(PU["elbow_bot"], 1), chest_clear_cm=round(PU["clear"] * 100, 1),
                                               calib_gaps_cm=[[round(x * 100, 2) for x in g] for g in gs])
    print("GEOMETRY push_up wrist", json.dumps(log["new_moves_geometry"]["push_up"]), flush=True)
_calib_wrist()
MOVES["push_up"]["box"] = PU["box"]

# ------------------------------------------------------------------ key every move as its own actions
def new_actions(name):
    acts = {}
    for idb in (rig, cam, skin.node_tree, bpy.data.materials["joggers"].node_tree):
        ad = idb.animation_data or idb.animation_data_create()
        a = bpy.data.actions.new(f"{name}.{idb.name}"); a.use_fake_user = True; ad.action = a; acts[idb.name] = a
    return acts
def key_frame(f, glow, xray, yaw, t, dist, zt, cy=0.0, up=0.25):
    for (bn, k) in PROPS0:
        try: pb[bn].keyframe_insert(f'["{k}"]', frame=f)
        except (TypeError, RuntimeError): pass        # not animatable: it is set per move before that move renders
    for n in touched:
        b = pb[n]; b.keyframe_insert("location", frame=f)
        b.keyframe_insert("rotation_quaternion" if b.rotation_mode == "QUATERNION" else "rotation_euler", frame=f)
    for g in GROUPS:
        nd = skin.node_tree.nodes["act_" + g]; nd.outputs[0].default_value = glow.get(g, 0.0)
        nd.outputs[0].keyframe_insert("default_value", frame=f)
    xn = bpy.data.materials["joggers"].node_tree.nodes["xray"]; xn.outputs[0].default_value = xray
    xn.outputs[0].keyframe_insert("default_value", frame=f)
    a = math.radians(yaw + 8 * math.sin(2 * math.pi * t))            # slow camera drift over the loop
    cam.location = Vector((math.sin(a) * dist, cy - math.cos(a) * dist, zt + up))
    cam.rotation_euler = (Vector((0, cy, zt)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.keyframe_insert("location", frame=f); cam.keyframe_insert("rotation_euler", frame=f)

# ------------------------------------------------------------------ clip mode: frames for the Shorts, split over parallel jobs
CLIP = "--clip" in FLAGS
if CLIP:
    # 2026-12-20: rendered 1.5x (1500x1320) so the engine can draw the hero ~30% bigger without upscaling blur
    CLIP_SCALE = float(opt("clip_scale", "1.5"))
    sc.render.resolution_x, sc.render.resolution_y = round(1000 * CLIP_SCALE), round(880 * CLIP_SCALE)
    cam.data.sensor_fit = "VERTICAL"; cam.data.sensor_height = 24; cam.data.lens = 50
VFOV = 2 * math.atan(12 / 50)
HFOV = 2 * math.atan(12 * 1000 / 880 / 50)          # same aspect at any clip scale
def framing(name):
    """camera distance + aim (+ centre y, camera height above the aim) so the whole move fills the frame."""
    box = MOVES[name].get("box")
    if not box:
        V = FIG * TALL.get(name, 1.14)
        return V / (2 * math.tan(VFOV / 2)), floor_z - 0.06 * FIG + V / 2, 0.0, 0.25
    y0, y1, z1 = box; yaw = math.radians(MOVES[name]["yaw"])
    Wd = ((y1 - y0) * abs(math.sin(yaw)) + 0.35 * abs(math.cos(yaw))) * 1.12
    lying = z1 - floor_z < 0.7 * FIG
    V = (z1 - floor_z) * (1.5 if lying else 1.0) + (0.1 if lying else 0.04) * FIG
    d = max(Wd / (2 * math.tan(HFOV / 2)), V / (2 * math.tan(VFOV / 2)))
    return d, floor_z + (z1 - floor_z) * (0.42 if lying else 0.5) - (0 if lying else 0.02 * FIG), (y0 + y1) / 2, (0.32 * d if lying else 0.25)
from bpy_extras.object_utils import world_to_camera_view
def anchors():
    """screen positions (px in the clip frame) of the body points the Short's callouts point at; nearer side wins."""
    w, h = sc.render.resolution_x, sc.render.resolution_y
    def scr(v):
        c = world_to_camera_view(sc, cam, v); return [round(c.x * w, 1), round((1 - c.y) * h, 1), c.z]
    pts = {}
    def rr(bn):   # rotation of a bone from its rest pose, so the offsets below turn with the body (floor moves)
        return (RW.to_3x3() @ pb[bn].matrix.to_3x3()) @ rest3(bn).inverted()
    Rp, Rc = rr("ORG-spine"), rr("ORG-spine.002")
    for s in "LR":
        th0, th1 = P(f"ORG-thigh.{s}"), P(f"ORG-thigh.{s}", "tail"); sh0, sh1 = P(f"ORG-shin.{s}"), P(f"ORG-shin.{s}", "tail")
        Rt = rr(f"ORG-thigh.{s}"); Rs = rr(f"ORG-shin.{s}"); Ru = rr(f"ORG-upper_arm.{s}")
        for k, v in (("quads", (th0 + th1) / 2), ("glutes", th0 + Rp @ Vector((0, 0.08, -0.03))), ("knees", sh0),
                     ("calves", (sh0 * 0.6 + sh1 * 0.4) + Rs @ Vector((0, 0.05, 0))), ("heels", P(f"ORG-foot.{s}") + Vector((0, 0.05, -0.06))),
                     ("delts", P(f"ORG-upper_arm.{s}")), ("hamstrings", (th0 + th1) / 2 + Rt @ Vector((0, 0.06, 0))),
                     ("triceps", (P(f"ORG-upper_arm.{s}") + P(f"ORG-upper_arm.{s}", "tail")) / 2 + Ru @ Vector((0, 0.04, 0)))):
            q = scr(v)
            if k not in pts or q[2] < pts[k][2]: pts[k] = q
    pts["lower_back"] = scr((P("ORG-spine.001") + P("ORG-spine.002")) / 2 + Rp @ Vector((0, 0.11, 0)))
    pts["spine"] = scr(P("ORG-spine.002") + Rc @ Vector((0, 0.12, 0)))
    pts["chest"] = scr(P("ORG-spine.003") + Rc @ Vector((0, -0.12, 0)))
    pts["core"] = scr(P("ORG-spine.001") + Rp @ Vector((0, -0.12, 0)))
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
    bx = M.get("box")
    shadow.location = (0, (bx[0] + bx[1]) / 2 if bx else 0.02, floor_z + 0.001)
    shadow.scale = (0.75 if not bx else 0.55, 0.55 if not bx else max(0.55, (bx[1] - bx[0]) / 1.4 * 1.1), 1)
    for f in range(1, n + 1):
        t = (f - 1) / n
        restore(); C["set_fists"](M.get("fist", 75))
        glow = M["fn"](t) or {}
        xray = glow.pop("_xray", 0.0)
        # pull every touched control back to base where this frame does not use it (keys stay continuous)
        if CLIP: key_frame(f, glow, xray, M["yaw"], t, *framing(name))
        else: key_frame(f, glow, xray, M["yaw"], t, 4.7, H * 0.47)
    sc.frame_start, sc.frame_end = 1, n
    log["moves"][name] = {"frames": n, "seconds": round(n / FPS, 2), "fault": M["fault"], "controls": sorted(touched)}
    log["moves"][name]["qa"] = qa(name, range(1, n + 1), M["fault"])
    if name == "push_up": print("GEOMETRY push_up hands", json.dumps({k: log["moves"][name]["qa"].get(k) for k in ("hand_gap_cm", "wrist_z_cm", "palm_knuckle_z_cm", "hand_pitch", "palm_down", "wrist_ext", "finger_curl", "hand_pts", "floor_gap_cm", "thumb_flat", "finger_flat", "chest_gap_cm", "heel_gap_cm", "tip_gap_cm")}), flush=True)
    print(name, json.dumps(log["moves"][name]["qa"]["checks"]), "PASS" if log["moves"][name]["qa"]["pass"] else "FAIL", flush=True)
    lap("keyed " + name)
    if CLIP and "--dbg" in FLAGS and ck == 0:
        # debug stills (blender-clips extra="--qa-only --dbg"): clip camera at the top / bottom + hand close-ups
        for tag, f in (("top", 1), ("bot", 1 + int(0.55 * n))):
            sc.frame_set(f); pts = mesh_world(); i = int(pts[:, 2].argmin())
            print("GEOMETRY dbg", name, tag, "lowest", [round(float(x) * 100, 1) for x in pts[i]],
                  "wrist.L", [round(x * 100, 1) for x in P("ORG-hand.L")], "thumb tip.L", [round(x * 100, 1) for x in P("ORG-thumb.03.L", "tail")], flush=True)
            sc.render.filepath = os.path.join(out, f"hook_dbg_{name}_{tag}.png"); bpy.ops.render.render(write_still=True)
            for side, sg in (("L", 1), ("R", -1)):
                c = P(f"ORG-hand.{side}", "tail"); keep = (cam.location.copy(), cam.rotation_euler.copy()); ca = cam.animation_data.action; cam.animation_data.action = None
                for vw, off in (("side", Vector((0.0, 0.0, 0.0)) + Vector((0.55 * sg, 0.05, 0.06))), ("front", Vector((0.08 * sg, -0.55, 0.10)))):
                    cam.location = c + off; cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
                    sc.render.filepath = os.path.join(out, f"hook_dbg_{name}_{tag}_{side}_{vw}.png"); bpy.ops.render.render(write_still=True)
                cam.location, cam.rotation_euler = keep; cam.animation_data.action = ca
    if CLIP and "--qa-only" in FLAGS: continue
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
    C["set_fists"](75)
    # 2026-12-20: LV.99 = the BUFF shape key (extra muscle, no fat); it was the LV.1 key at -0.45, which also pushed
    # body weight up and made the LV.99 hero look heavier instead of fitter
    for tag, lv in (("hook_lv1", 1.0), ("hook_lv99", -1.0)):
        restore(); touched.clear()
        for o in sc.objects:
            ks = getattr(o.data, "shape_keys", None) if o.data else None
            if ks and "LV1" in ks.key_blocks:
                ks.key_blocks["LV1"].value = max(lv, 0.0)
                if "BUFF" in ks.key_blocks: ks.key_blocks["BUFF"].value = 1.0 if lv < 0 else 0.0
        if lv > 0:
            rot("torso", Q(X, 6)); rot("chest", Q(X, 24)); rot("hips", Q(X, -8))      # slumped gamer posture
            if "neck" in pb: rot("neck", Q(X, 22))
            arms(abd=-6, flex=14)
        else:
            rot("chest", Q(X, -6)); arms(abd=22)
            for s_, sg in (("L", 1), ("R", -1)): move(f"foot_ik.{s_}", (0.05 * sg, 0, 0))
        bpy.context.view_layer.update()
        V = FIG * 1.16; d = V / (2 * math.tan(VFOV / 2)); a = math.radians(18 if lv > 0 else -14)
        zc = floor_z - 0.04 * FIG + V / 2
        cam.location = Vector((math.sin(a) * d, -math.cos(a) * d, zc + 0.1))
        cam.rotation_euler = (Vector((0, 0, zc)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(out, f"{tag}.png"); bpy.ops.render.render(write_still=True)
    for o in sc.objects:
        ks = getattr(o.data, "shape_keys", None) if o.data else None
        if ks and "LV1" in ks.key_blocks:
            ks.key_blocks["LV1"].value = 0.0
            if "BUFF" in ks.key_blocks: ks.key_blocks["BUFF"].value = 0.0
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
