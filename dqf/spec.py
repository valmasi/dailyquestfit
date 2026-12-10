"""Episode -> engine spec: sprite geometry, the timeline, and captions.

An episode (episodes/<id>/episode.json, written by the writer or by hand) says WHAT is shown and said;
this module decides WHEN and WHERE, so every Short follows the same tested layout.
"""
import json
import numpy as np
from PIL import Image
from . import core
from .sprites import exercises


def geometry(ex_id, build="lv99"):
    """Union bounding box of all strip frames and, per frame, the centre of the glowing muscles in the scan."""
    d = core.ROOT / "assets/sprites" / ex_id / build / "strip"
    info = json.loads((d / "strip.json").read_text())
    if "union" in info and "glow" in info: return info
    u = [1e9, 1e9, -1e9, -1e9]; glow = []
    for i in range(info["count"]):
        a = np.asarray(Image.open(d / f"pose_{i:03d}.png"))
        ys, xs = np.nonzero(a[..., 3] > 80)
        u = [min(u[0], xs.min()), min(u[1], ys.min()), max(u[2], xs.max()), max(u[3], ys.max())]
        sp = d / f"scan_{i:03d}.png"
        if sp.exists():
            s = np.asarray(Image.open(sp)).astype(int)
            r, g, b, al = s[..., 0], s[..., 1], s[..., 2], s[..., 3]
            hot = (al > 150) & (r > 200) & (g < 170) & (b < 120) & (r - b > 110)
            yy, xx = np.nonzero(hot)
            glow.append([float(np.median(xx)), float(np.median(yy))] if len(xx) > 200 else None)
    info["union"] = [int(v) for v in u]; info["glow"] = glow
    core.save(d / "strip.json", info)
    return info


FINAL_POP = .5   # seconds the last rep number shows before the outro
HOOK_IMPACT = .06   # kinetic hook (2026-12-10): the punch-in + boom on the first video frames (frame 0 = still thumbnail)
WEB = 0.5   # the engine loads half-size WebP copies: frames are shown at ~0.4x, and full-size PNGs cost ~0.7 GB RAM per worker


def web_copies(ex_id, build="lv99"):
    d = core.ROOT / "assets/sprites" / ex_id / build / "strip"
    w = d / "web"; w.mkdir(exist_ok=True)
    for p in sorted(d.glob("*.png")):
        q = w / (p.stem + ".webp")
        if q.exists() and q.stat().st_mtime > p.stat().st_mtime: continue
        im = Image.open(p); im.resize((round(im.width * WEB), round(im.height * WEB)), Image.LANCZOS).save(q, "WEBP", quality=92, method=4)
    return w


# Boss HP bar (2026-12-06, idea backlog): the reps drain a boss's HP, the last rep shatters the bar. Gamer-only
# villains (lazy habits, not body parts): no body-shaming, no fat or health claims. Max 14 chars to fit the HUD.
BOSSES = ["SOFA GOLEM", "AFK WRAITH", "LAG SPIKE", "SNOOZE DRAGON", "DESK GOBLIN", "COUCH LICH", "SCROLL HYDRA", "IDLE SLIME"]


def boss_name(ep):
    """The episode's own boss (quest.boss) or a stable pick by episode id, so re-renders keep the same boss."""
    b = (ep.get("quest", {}).get("boss") or "").strip().upper()
    if b and len(b) <= 14: return b
    key = str(ep.get("id") or ep.get("title") or "")
    return BOSSES[sum(key.encode()) % len(BOSSES)]


# Achievement toast (2026-12-09, idea backlog): on the QUEST COMPLETE screen a platform-style "ACHIEVEMENT UNLOCKED"
# toast slides in at the top (where the boss bar was) naming the boss just beaten and the real quest number. It rewards
# finishing (end-screen retention), gives a share-worthy moment and repeats the series number (a reason to subscribe).
# Deterministic, no model call; only honest words (the boss is a lazy-habit villain, the number is the real one).
ACH_DELAY = 1.05   # after outro.t0: the boss bar has faded out by then (tracker off at outro.t0 + 1.0)


def achievement(ep, boss=None):
    boss = boss or boss_name(ep)
    title = f"{boss} SLAYER"
    n = ep.get("number"); q = ep.get("quest", {})
    sub = f"Daily Quest #{n} cleared" if n else f"{q.get('reps', 10)}/{q.get('reps', 10)} {q.get('short', 'REPS').title()} cleared"
    return {"title": title, "sub": sub}


def build(ep, voice=None):
    """ep: episode dict. voice: {"words": [{"w","t0","t1"}], "duration": s} from dqf.voice (optional)."""
    ex = exercises()[ep["exercise"]]
    g = geometry(ep["exercise"], ep.get("build", "lv99"))
    web_copies(ep["exercise"], ep.get("build", "lv99"))
    u = g["union"]; bw = u[2] - u[0]
    horizontal = bw > (u[3] - u[1]) * 1.3
    scale = (900 / bw) if horizontal else (980 / (u[3] - u[1]))
    # anchor the floor contact (first contact = feet) so the body is centred on screen
    ax, ay = (g["contacts"][0] if g.get("contacts") else g["anchor"])
    cx = 500 + (ax - (u[0] + u[2]) / 2) * scale      # a little left of centre: the right edge has the like/share buttons
    floor = 1250 if horizontal else 1330
    T = ep["timing"]                      # seconds, chosen by the episode builder from the voice
    reps = [[T["reps_start"] + i * T["rep"], T["reps_start"] + (i + 1) * T["rep"]] for i in range(ep["quest"]["reps"])]
    spec = {
        "duration": T["duration"], "fps": core.CFG["video"]["fps"],
        "ex": {"dir": f"/assets/sprites/{ep['exercise']}/{ep.get('build', 'lv99')}/strip/web", "count": g["count"], "ext": "webp",
               "scale": scale / WEB, "cx": cx, "floor": floor, "ux": ax * WEB, "uy": ay * WEB, "ub": [v * WEB for v in u],
               "glow": [[c[0] * WEB, c[1] * WEB] if c else None for c in g["glow"]]},
        "images": ({b: f"/assets/looks/{ep['look']}/{b}.png" for b in ("stand_lv1", "stand_lv99")} if ep.get("look")
                   else {"stand_lv1": "/assets/character/stand_lv1.png", "stand_lv99": "/assets/character/stand_lv99.png"}),
        "hook": {"t1": T["hook_end"], "lines": ep["hook"]["lines"], "lv_before": "LV. 1", "lv_after": "LV. 99", "impact": HOOK_IMPACT,
                 "progress": ex.get("progress")},
        "quest": {"t0": T["hook_end"] + .05, "t1": T["reps_start"] - .1, "objective": ep["quest"]["objective"],
                  "detail": ep["quest"]["detail"], "reward": ep["quest"]["reward"], "penalty": ep["quest"].get("penalty", ""),
                  "short": ep["quest"]["short"], "boss": boss_name(ep)},
        "reps": reps,
        "scan": {"t0": T["scan"][0], "t1": T["scan"][1], "primary": ep["scan"]["primary"], "secondary": ep["scan"].get("secondary", "")},
        "fact": ({"t0": T["fact"][0], "t1": T["fact"][1], "lines": ep["fact"]["lines"], "source": ep["fact"].get("source_short", "")}
                 if ep.get("fact") else None),
        # +0.5 s: the final rep's "10" pop plays before QUEST COMPLETE (at +0.05 the outro cut it off, 2026-12-08);
        # the spoken "Quest complete" still starts at reps_end + OUTRO_GAP (0.3 s), so it lands with the stamp
        "outro": {"t0": reps[-1][1] + FINAL_POP, "xp": ep["outro"]["xp"], "stat": ep["outro"]["stat"], "cta": ep["outro"]["cta"]},
        "flashes": [T["hook_end"] + .05],
        "captions": captions(voice["words"], ep.get("highlight", [])) if voice else [],
    }
    spec["achievement"] = {"t0": round(spec["outro"]["t0"] + ACH_DELAY, 2), **achievement(ep, spec["quest"]["boss"])}
    # the subscribe button appears on the spoken word "subscribe" (and always leaves time for the tap before the loop)
    o = spec["outro"]; words = (voice or {}).get("words", [])
    at = next((w["t0"] for w in words if w["t0"] >= o["t0"] - .2 and w["w"].lower().startswith("subscrib")), o["t0"] + 1.6)
    o["sub"] = round(min(max(at - .1, o["t0"] + 1.0), spec["duration"] - 1.7), 2)
    return spec


def captions(words, highlight=(), max_chars=18, max_words=4):
    """Group timed words into short caption chunks (a new chunk at punctuation or when a chunk is full)."""
    hl = {h.lower() for h in highlight}
    out, cur = [], []
    def flush():
        if cur: out.append({"t0": cur[0]["t0"], "t1": cur[-1]["t1"] + .12, "words": list(cur)}); cur.clear()
    for w in words:
        word = w["w"].strip()
        if not word: continue
        clean = word.strip(".,!?;:\"'").lower()
        n = len(" ".join(x["w"] for x in cur + [w]))
        ends = word[-1] in ".!?"
        # a word that finishes the sentence may stretch the chunk a little: no orphan last words
        if cur and (len(cur) >= max_words or (n > max_chars and not (ends and n <= max_chars + 10))): flush()
        cur.append({"w": word.strip(",;:\""), "t0": w["t0"], "t1": w["t1"], "hl": clean in hl})
        if word[-1] in ".!?": flush()
    flush()
    for a, b in zip(out, out[1:]): a["t1"] = min(a["t1"], b["t0"])
    return out
