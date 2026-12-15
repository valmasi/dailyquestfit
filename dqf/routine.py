"""Routine Shorts (owner 2026-12-15: "fundamentally change the Shorts, be aggressive and creative").

The push-up-only format became a multi-move ROUTINE format modelled on @Workout4D's structure (their top Shorts:
a before/after hook, 2-4 different moves in 13-19 s labelled "#1 · 45 sec · x3 sets", low-effort settings like bed,
wall or chair, a series badge, the working muscles glowing), but honest and gamer-flavoured:

  0 - ~1.7 s   hook = the thumbnail (BEFORE LV.1 funny vs AFTER LV.99, reps/rounds goal, minutes a day), spoken hook
  per move     ~3.4 s: "#k MOVE NAME", muscles, time + sets chips, a countdown ring, the character demonstrating
               the move, the muscles lighting up for the second half; a short spoken call-out ("One: dead bugs.")
  finale       ~3.4 s: FULL QUEST 2x2 grid of all moves (screenshot/save it), "SAVE THIS" line, subscribe tap + bell
  loop         dissolve back to the thumbnail

  python -m dqf.routine plan                  show what today's routine would be (free)
  python -m dqf.routine make <episode>        render episodes/<id>/episode.json (format: routine)
"""
import argparse, json, random, subprocess
import yaml
from . import core, spec as SP, stage, voice as V, sound
from .sprites import exercises

HOOK_MIN, MOVE_MIN, MOVE_TAIL, FINALE_MIN = 1.6, 3.3, 1.5, 3.4
SHORT = {"pectoralis major": "CHEST", "triceps brachii": "TRICEPS", "gluteus maximus": "GLUTES", "hamstrings": "HAMSTRINGS",
         "rectus abdominis": "ABS", "transversus abdominis": "DEEP CORE", "erector spinae": "LOWER BACK", "obliques": "OBLIQUES",
         "quadriceps": "QUADS", "calves": "CALVES", "deltoids": "SHOULDERS", "gastrocnemius": "CALVES", "soleus": "CALVES",
         "anterior deltoid": "FRONT DELTS", "lower trapezius": "LOWER TRAPS", "rhomboids": "RHOMBOIDS", "hip flexors": "HIP FLEXORS"}


def themes():
    return yaml.safe_load((core.ROOT / "data/routines.yml").read_text(encoding="utf8"))


def ready_moves():
    """Moves (any exercise, routine or classic) whose sprite strip has web copies."""
    out = []
    for k, v in exercises().items():
        w = core.ROOT / "assets/sprites" / k / "lv99/strip/web"
        if w.exists() and any(w.glob("pose_*.webp")): out.append(k)
    return out


def setting_of(k):
    v = exercises()[k]
    return v.get("setting") or ("floor" if k in ("pushup",) else "standing")


def plan(hist, n_moves=4, rng=random):
    """Theme with enough ready moves, least recently used first; then its moves, least recently used first."""
    ready = ready_moves()
    th = themes()
    last_theme = {e.get("theme"): i for i, e in enumerate(hist) if e.get("theme")}
    used = {}
    for i, e in enumerate(hist):
        for m in e.get("moves", []) or [e.get("exercise")]: used[m] = i
    cands = []
    for tid, t in th.items():
        pool = [m for m in ready if setting_of(m) in t["settings"]]
        if len(pool) >= 3: cands.append((last_theme.get(tid, -1), rng.random(), tid, pool))
    if not cands:      # not enough moves for any theme yet: a mixed "full body" routine from whatever is ready
        if len(ready) < 2: raise core.Hold(f"routine needs at least 2 ready moves (have {ready})")
        tid, pool = "mixed", ready
    else:
        _, _, tid, pool = min(cands)
    pool = sorted(pool, key=lambda m: (used.get(m, -1), rng.random()))[:n_moves]
    rng.shuffle(pool)
    return tid, pool


def move_spec(mid, j):
    ex = exercises()[mid]
    g = SP.geometry(mid, "lv99"); SP.web_copies(mid, "lv99")
    lab = ex.get("label") or {"time": "30 SEC", "sets": "x3"}
    mus = " · ".join(dict.fromkeys(SHORT.get(m, m.upper()) for m in ex["primary"]))
    return {"id": mid, "name": ex["name"], "dir": f"/assets/sprites/{mid}/lv99/strip/web", "count": g["count"], "ext": "webp",
            "ub": [v * SP.WEB for v in g["union"]], "pingpong": bool(g.get("pingpong", True)), "cycle": float(ex.get("cycle", 1.6)),
            "time": lab["time"], "sets": lab["sets"], "muscles": mus, "j": j}


def layout(durs, n):
    """durs: {"hook", "m0".."m{n-1}", "finale"} spoken lengths -> times."""
    T = {"hook_end": round(max(HOOK_MIN, durs["hook"] + .15), 2), "moves": []}
    t = T["hook_end"]
    for k in range(n):
        d = max(MOVE_MIN, durs.get(f"m{k}", 0) + MOVE_TAIL)
        T["moves"].append([round(t, 2), round(t + d, 2)]); t += d
    T["finale"] = round(t, 2)
    T["duration"] = round(t + max(FINALE_MIN, durs.get("finale", 0) + 1.3), 2)
    at = {"hook": .1, "finale": t + .3, **{f"m{k}": T["moves"][k][0] + .12 for k in range(n)}}
    return T, at


def build_spec(ep, vr):
    T = ep["timing"]; moves = []
    for j, mid in enumerate(ep["moves"]):
        m = move_spec(mid, j); m["t0"], m["t1"] = T["moves"][j]; moves.append(m)
    look = ep.get("look")
    images = ({b: f"/assets/looks/{look}/{b}.png" for b in ("stand_lv1", "stand_lv99")} if look
              else {"stand_lv1": "/assets/character/stand_lv1.png", "stand_lv99": "/assets/character/stand_lv99.png"})
    fin = T["finale"]
    lines = [{"text": l["text"], "t0": l["t0"], "t1": l["t1"] + .15} for l in vr["lines"]]
    for a, b in zip(lines, lines[1:]): a["t1"] = min(a["t1"], b["t0"])
    sub_word = next((w["t0"] for w in vr["words"] if w["t0"] >= fin and w["w"].lower().startswith("subscrib")), fin + 1.2)
    return {"format": "routine", "duration": T["duration"], "fps": core.CFG["video"]["fps"], "images": images,
            "hook": {"t1": T["hook_end"], "lines": ep["hook"]["lines"], "lv_before": "LV. 1", "lv_after": "LV. 99",
                     "impact": .06, "progress": ep.get("progress")},
            "routine": {"series": ep["series"], "title": ep["header"], "setting": ep["setting_line"]},
            "moves": moves,
            "finale": {"t0": fin, "line": ep["finale"]["line"], "save": ep["finale"]["save"],
                       "sub": round(min(max(sub_word - .1, fin + .9), T["duration"] - 1.6), 2)},
            "lines": lines, "captions": [], "flashes": [T["hook_end"] + .02]}


def cues(sp):
    c = [{"name": "impact", "t": .06, "g": .9}, {"name": "whoosh", "t": sp["hook"]["t1"] - .2}]
    for m in sp["moves"]:
        c += [{"name": "whoosh", "t": m["t0"] - .05, "g": .7}, {"name": "scan", "t": m["t0"] + (m["t1"] - m["t0"]) * .45, "g": .45}]
    c += [{"name": "levelup", "t": sp["finale"]["t0"] + .05}, {"name": "chime", "t": sp["finale"]["sub"] + .7}]
    return c


def make(ep_id, stills_only=False, workers=None):
    d = core.ROOT / "episodes" / ep_id
    ep = json.loads((d / "episode.json").read_text(encoding="utf8"))
    vo = ep.get("voice", "am_michael"); nar = ep["narration"]; n = len(ep["moves"])
    keys = ["hook"] + [f"m{k}" for k in range(n)] + ["finale"]
    durs = {k: len(V.say(nar[k], vo)[0]) / V.SR for k in keys if nar.get(k)}
    T, at = layout(durs, n); ep["timing"] = T
    core.save(d / "episode.json", ep)
    vr = V.speak([{"text": nar[k], "at": at[k]} for k in keys if nar.get(k)], d / "voice.wav", voice=vo)
    core.save(d / "voice.json", vr)
    sp = build_spec(ep, vr); core.save(d / "spec.json", sp)
    bad = stage.audit(sp)
    if bad: raise core.Hold(f"layout audit failed: {bad[:5]}")
    ts = [0, T["hook_end"] + .5] + [a + (b - a) * .75 for a, b in T["moves"]] + [T["finale"] + 1.6]
    stage.stills(sp, ts, d / "stills", scale=.4, sheet=d / "sheet.jpg", cols=len(ts))
    if stills_only: return d / "sheet.jpg"
    silent = stage.frames(sp, d, workers=workers, log=core.log)
    a = sound.mix(sp["duration"], d / "voice.wav", cues(sp), .8, seed=abs(hash(ep_id)) % 1000,
                  intro=T["hook_end"], outro_at=sp["finale"]["t0"], out_wav=d / "mix.wav")
    core.log(f"audio {a}")
    subprocess.run([stage.FF, "-y", "-loglevel", "error", "-i", str(silent), "-i", str(d / "mix.wav"), "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(d / "final.mp4")], check=True)
    silent.unlink(missing_ok=True)
    from .make import thumb
    thumb(sp, d)
    core.log(f"built {d / 'final.mp4'} ({sp['duration']} s, {n} moves)")
    return d / "final.mp4"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["plan", "make"]); ap.add_argument("episode", nargs="?")
    ap.add_argument("--stills", action="store_true"); ap.add_argument("--workers", type=int); a = ap.parse_args()
    if a.cmd == "plan": print(plan(core.history()), ready_moves())
    else: print(make(a.episode, a.stills, a.workers))
