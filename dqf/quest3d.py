"""3D quest Shorts (owner 2026-12-16 "Pilot Shorts now"): Blender move clips + optional Omni cinematic shots.

An episode is pilots/<id>/episode.json (hand-written for the pilot; the writer will fill the same shape later):
  hook    {lines, say, images: {stand_lv1, stand_lv99}, tags?, progress?}     the first frame = the thumbnail
  segs    [{kind: "move", clip, title, num?, sub?, chips?, badge?, callouts?, speed?, say, min?, reps?}
           {kind: "cine", shot: {prompt, seconds, ref}, label?, say?}]          cine = Gemini Omni (cached, usage-billed)
  finale  {title, line?, save, say, cells?: [{clip, label, icon?, color?, note?}], hero?}
Layout: hook >= 1.7 s, each segment long enough for its line, finale >= 3.2 s (line + 1.0 s). Captions are built from the spoken
words (max 4 words / 26 characters per caption) and also written as captions.srt for YouTube.

  python -m dqf.quest3d cine <id>             make the cinematic shots (paid, ~$0.22 per 3 s at 720p; cached)
  python -m dqf.quest3d make <id> [--stills]  narration, layout, frames, audio, final.mp4, thumb.jpg, captions.srt
  python -m dqf.quest3d qa <id>               the 3D pilot QA gate -> qa.json (PASS/FAIL per check)
"""
import argparse, json, re, subprocess, pathlib
from . import core, voice as V, sound, stage

ROOT = core.ROOT
CLIPS = ROOT / "assets/clips"
CINE = ROOT / "assets/cine"
HOOK_MIN, SEG_MIN, SEG_TAIL, FIN_MIN, FIN_TAIL = 1.7, 3.0, 0.9, 3.2, 1.0
# Snap finale (2026-12-18 improvement task): the 3D finale ran max(3.6 s, line + 1.5 s), ~5 s of a ~22 s Short (23%), with a
# 14-word line; insights' "stop doing: lengthy outros" and the rival's ~19 s Shorts. Now the line is <= 9 words (q3writer)
# and the tail 1.0 s, floor 3.2 s: the cells (+0.6 s), save line (+0.8 s) and subscribe tap (sub >= +0.9, tap +0.7) still land.


def finale_len(say_s):
    """seconds from the finale's start to the end of the Short; the spoken line starts at +0.3 s."""
    return round(max(FIN_MIN, say_s + FIN_TAIL), 2)
BANNED = re.compile(r"\b(fat|burn(s|ing)?|slim|lose weight|weight loss|belly|kg|pounds|lbs|tone up|cure|heal|injur\w*|pain|"
                    r"guarantee\w*|in \d+ days|by day \d+|doctor|medical|knee damage|ruin)\b", re.I)


def load(pid):
    """A daily 3D Short lives in episodes/<id> (written by dqf.q3writer), a pilot in pilots/<id>."""
    d = ROOT / "episodes" / pid
    if not (d / "episode.json").exists(): d = ROOT / "pilots" / pid
    return d, json.loads((d / "episode.json").read_text(encoding="utf8"))


def clip_meta(name):
    c = json.loads((CLIPS / name / "clip.json").read_text(encoding="utf8"))
    return {"dir": f"/assets/clips/{name}", "count": c["count"], "fps": c["fps"], "ub": c["ub"], "w": c.get("w", 1000), "h": c.get("h", 880), "anchors": c["anchors"]}


def cine(pid):
    """Generate (or reuse from cache) every cinematic shot and unpack it to WebP frames for the engine."""
    from . import videogen
    d, ep = load(pid)
    for s in ep["segs"]:
        if s["kind"] != "cine": continue
        sh = s["shot"]
        mp4 = videogen.generate(videogen.Shot(prompt=sh["prompt"], seconds=sh.get("seconds", 3), resolution="720p",
                                              images=tuple(ROOT / p for p in sh.get("refs", []))))
        key = mp4.stem; od = CINE / key; od.mkdir(parents=True, exist_ok=True)
        if not (od / "cine.json").exists():
            subprocess.run([stage.FF, "-y", "-loglevel", "error", "-i", str(mp4), "-vf", "fps=30", "-c:v", "libwebp",
                            "-quality", "88", str(od / "f_%03d.webp")], check=True)
            frames = sorted(od.glob("f_*.webp"))
            for i, f in enumerate(frames): f.rename(od / f"f_{i:03d}.webp")      # ffmpeg numbers from 1
            meta = json.loads((videogen.CACHE / f"{key}.json").read_text())
            core.save(od / "cine.json", {"count": len(frames), "fps": 30, "usd": meta["usd"], "model": meta["model"], "key": key})
        s["cine"] = {"dir": f"/assets/cine/{key}", **json.loads((od / "cine.json").read_text())}
    core.save(d / "episode.json", ep)
    return [s.get("cine") for s in ep["segs"] if s["kind"] == "cine"]


def caption_chunks(words, max_words=4, max_chars=26):
    out, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or len(" ".join(x["w"] for x in cur + [w])) > max_chars): out.append(cur); cur = []
        cur.append(w)
        if re.search(r"[.!?,:;]$", w["w"]): out.append(cur); cur = []
    if cur: out.append(cur)
    caps = [{"text": " ".join(x["w"] for x in c).strip(" ,;:"), "t0": c[0]["t0"], "t1": c[-1]["t1"] + .12} for c in out]
    for a, b in zip(caps, caps[1:]): a["t1"] = min(a["t1"], b["t0"])
    return caps


def srt(caps, path):
    def ts(x):
        ms = int(round(x * 1000)); return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    path.write_text("\n".join(f"{i + 1}\n{ts(c['t0'])} --> {ts(c['t1'])}\n{c['text']}\n" for i, c in enumerate(caps)), encoding="utf8")


def quest_bar(segs):
    """Progress pips for the quest (one per segment after the hook): [{t0, t1, c}], c = the verdict colour (red for a
    WRONG demo, green for the fix, cyan otherwise). None for a one-segment Short (nothing to count)."""
    bar = [{"t0": s["t0"], "t1": s["t1"], "c": (s.get("badge") or {}).get("color", "cyan")} for s in segs]
    return bar if len(bar) >= 2 else None


def build(pid):
    d, ep = load(pid)
    vo = ep.get("voice", "am_michael")
    parts = [("hook", ep["hook"].get("say"))] + [(f"s{k}", s.get("say")) for k, s in enumerate(ep["segs"])] + [("finale", ep["finale"].get("say"))]
    durs = {k: len(V.say(x, vo)[0]) / V.SR for k, x in parts if x}
    t = round(max(HOOK_MIN, durs.get("hook", 0) + .15), 2); hook_end = t
    at, segs, clips = {"hook": .1}, [], {}
    for k, s in enumerate(ep["segs"]):
        s = dict(s)
        if s["kind"] == "cine":
            if "cine" not in s: raise core.Hold(f"{pid}: run `python -m dqf.quest3d cine {pid}` first")
            L = max(s["cine"]["count"] / 30, durs.get(f"s{k}", 0) + .4)
            s.update({"dir": s["cine"]["dir"], "count": s["cine"]["count"], "fps": 30})
        else:
            c = clips.setdefault(s["clip"], clip_meta(s["clip"]))
            loop = c["count"] / c["fps"] / s.get("speed", 1)
            L = max(s.get("min", SEG_MIN), durs.get(f"s{k}", 0) + SEG_TAIL, s.get("reps", 0) * loop)
        s["t0"], s["t1"] = round(t, 2), round(t + L, 2)
        at[f"s{k}"] = t + s.get("say_at", .2); t += L
        segs.append(s)
    fin = round(t, 2); F = dict(ep["finale"])
    for c in F.get("cells", []): clips.setdefault(c["clip"], clip_meta(c["clip"]))
    if F.get("hero"): clips.setdefault(F["hero"], clip_meta(F["hero"]))
    dur = round(t + finale_len(durs.get("finale", 0)), 2); at["finale"] = fin + .3
    vr = V.speak([{"text": x, "at": at[k]} for k, x in parts if x], d / "voice.wav", voice=vo)
    core.save(d / "voice.json", vr)
    caps = caption_chunks(vr["words"]); srt(caps, d / "captions.srt")
    sub_word = next((w["t0"] for w in vr["words"] if w["t0"] >= fin and w["w"].lower().startswith("subscrib")), fin + 1.2)
    F.update({"t0": fin, "sub": round(min(max(sub_word - .1, fin + .9), dur - 1.6), 2)})
    hk = ep["hook"]
    sp = {"format": "quest3d", "duration": dur, "fps": 30, "images": hk["images"],
          "hook": {"t1": hook_end, "lines": hk["lines"], "progress": hk.get("progress"), "tags": hk.get("tags"),
                   "lv_before": hk.get("lv_before", "LV. 1"), "lv_after": hk.get("lv_after", "LV. 99"), "impact": .06},
          "header": {"series": ep["series"]}, "clips": clips, "segs": segs, "finale": F,
          "qbar": quest_bar(segs), "lines": caps, "captions": [], "flashes": [hook_end + .02]}
    core.save(d / "spec.json", sp)
    return d, ep, sp, vr


def cues(sp):
    c = [{"name": "impact", "t": .06, "g": .9}, {"name": "whoosh", "t": sp["hook"]["t1"] - .2}]
    for s in sp["segs"]:
        c.append({"name": "whoosh", "t": max(0, s["t0"] - .05), "g": .7})
        if s.get("badge"): c.append({"name": "stamp", "t": s["t0"] + s["badge"].get("at", .35), "g": .8})
        if s["kind"] == "move" and s.get("callouts"): c.append({"name": "scan", "t": s["t0"] + .6, "g": .45})
    c += [{"name": "levelup", "t": sp["finale"]["t0"] + .05}, {"name": "chime", "t": sp["finale"]["sub"] + .7}]
    return c


def make(pid, stills_only=False, workers=None):
    d, ep, sp, vr = build(pid)
    bad = stage.audit(sp)
    if bad: raise core.Hold(f"layout audit failed: {bad[:5]}")
    ts = [0, sp["hook"]["t1"] + .4] + [s["t0"] + (s["t1"] - s["t0"]) * .7 for s in sp["segs"]] + [sp["finale"]["t0"] + 1.8]
    stage.stills(sp, ts, d / "stills", scale=.4, sheet=d / "sheet.jpg", cols=len(ts))
    if stills_only: return d / "sheet.jpg"
    silent = stage.frames(sp, d, workers=workers, log=core.log)
    a = sound.mix(sp["duration"], d / "voice.wav", cues(sp), .8, seed=sum(map(ord, pid)) % 1000,
                  intro=sp["hook"]["t1"], outro_at=sp["finale"]["t0"], out_wav=d / "mix.wav")
    core.save(d / "audio.json", a)
    subprocess.run([stage.FF, "-y", "-loglevel", "error", "-i", str(silent), "-i", str(d / "mix.wav"), "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(d / "final.mp4")], check=True)
    silent.unlink(missing_ok=True)
    from .make import thumb
    thumb(sp, d)
    core.log(f"built {d / 'final.mp4'} ({sp['duration']} s)")
    return d / "final.mp4"


def probe(p):
    r = subprocess.run([stage.FF, "-hide_banner", "-i", str(p)], capture_output=True, text=True).stderr
    v = re.search(r"Video: .*?(\d{3,4})x(\d{3,4}).*?([\d.]+) fps", r); dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r)
    return {"w": int(v[1]), "h": int(v[2]), "fps": float(v[3]), "audio": "Audio:" in r,
            "seconds": int(dur[1]) * 3600 + int(dur[2]) * 60 + float(dur[3])} if v and dur else {}


def detect(p, filt):
    r = subprocess.run([stage.FF, "-hide_banner", "-i", str(p), "-vf", filt, "-an", "-f", "null", "-"], capture_output=True, text=True).stderr
    return r


def qa(pid):
    """The 3D pilot QA gate: technical, anatomy, consistency, captions, claims, licensing, cost."""
    d, ep = load(pid)
    sp = json.loads((d / "spec.json").read_text()); vr = json.loads((d / "voice.json").read_text())
    fin = d / "final.mp4"; pr = probe(fin) if fin.exists() else {}
    motion = json.loads((CLIPS / "motion.json").read_text()) if (CLIPS / "motion.json").exists() else {"moves": {}}
    used = sorted(sp["clips"])
    checks = {}
    checks["final.mp4 exists"] = fin.exists()
    checks["1080x1920"] = (pr.get("w"), pr.get("h")) == (1080, 1920)
    checks["30 fps"] = abs(pr.get("fps", 0) - 30) < .01
    checks["Shorts length 15-60 s"] = 15 <= pr.get("seconds", 0) <= 60
    checks["audio track"] = pr.get("audio", False)
    au = json.loads((d / "audio.json").read_text()) if (d / "audio.json").exists() else {}
    checks["loudness -14 LUFS (+-1)"] = abs(au.get("lufs", -99) + 14) <= 1
    checks["layout audit: all text inside the Shorts safe area"] = not stage.audit(sp)
    # anatomy + consistency: every move clip comes from the QA-passed motion library, same character build, all frames
    for m in used:
        base = m.replace("_slow", "")
        q = (motion["moves"].get(m) or motion["moves"].get(base) or {}).get("qa", {})
        checks[f"anatomy QA passed: {m}"] = bool(q.get("pass"))
        n = len(list((CLIPS / m).glob("f_*.webp")))
        checks[f"clip complete: {m} ({n} frames)"] = n == sp["clips"][m]["count"] > 0
    # artefacts: no black frames, no frozen stretches longer than the planned holds
    bl = detect(fin, "blackdetect=d=0.15:pix_th=0.05") if fin.exists() else "x"
    checks["no black frames"] = "black_start" not in bl
    fz = detect(fin, "freezedetect=n=0.001:d=1.6") if fin.exists() else "x"
    checks["no frozen picture > 1.6 s"] = "freeze_start" not in fz
    # captions / narration
    words = vr["words"]; caps = sp["lines"]
    covered = sum(any(c["t0"] - .05 <= w["t0"] <= c["t1"] + .05 for c in caps) for w in words)
    checks["captions cover every spoken word"] = covered == len(words)
    checks["captions short (<= 30 chars)"] = all(len(c["text"]) <= 30 for c in caps)
    checks["captions.srt written"] = (d / "captions.srt").exists()
    checks["narration ends before the video"] = vr["duration"] <= sp["duration"] - .3
    said = " ".join(x for x in [ep.get("title", ""), ep["hook"].get("say")] + [s.get("say") for s in ep["segs"]] + [ep["finale"].get("say")] if x)
    screen = " ".join([l["text"] for l in ep["hook"]["lines"]] + [s.get("title", "") + " " + s.get("sub", "") for s in ep["segs"]]
                      + [ep["finale"].get("title", ""), ep["finale"].get("line", ""), ep["finale"].get("save", "")])
    hits = sorted(set(m.group(0).lower() for m in BANNED.finditer(said + " " + screen)))
    checks[f"monetisation-safe claims (no body-change/medical claims){': ' + ', '.join(hits) if hits else ''}"] = not hits
    # licensing: every asset in the Short is on the licence register
    reg = (ROOT / "docs/3D_PIPELINE.md").read_text(encoding="utf8")
    checks["licences registered (MakeHuman CC0, Blender, Kokoro, fonts, Omni)"] = all(k in reg for k in ("CC0", "Kokoro", "SIL OFL", "Gemini Omni"))
    # cost
    usd = sum(s.get("cine", {}).get("usd", 0) for s in ep["segs"] if s["kind"] == "cine")
    checks[f"recurring cost under $1 (this Short ${usd:.2f})"] = usd < 1.0
    res = {"pilot": pid, "pass": all(checks.values()), "checks": checks, "probe": pr, "audio": au, "usd": round(usd, 3), "clips": used}
    res["passed"] = res["pass"]
    try:                                  # scene starts for dqf.insights (qa.json is committed; spec.json is not)
        from .insights import scene_marks
        res["scenes"] = scene_marks(sp)
    except Exception as e: core.log(f"  scene marks skipped: {str(e)[:120]}")
    core.save(d / "qa.json", res)
    for k, v in checks.items(): print(("PASS " if v else "FAIL ") + k)
    print("QA", "PASSED" if res["pass"] else "FAILED", pid)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["cine", "make", "qa", "spec"]); ap.add_argument("pilot")
    ap.add_argument("--stills", action="store_true"); ap.add_argument("--workers", type=int); a = ap.parse_args()
    if a.cmd == "cine": print(cine(a.pilot))
    elif a.cmd == "make": print(make(a.pilot, a.stills, a.workers))
    elif a.cmd == "spec": print(build(a.pilot)[2]["duration"])
    else: print(qa(a.pilot)["pass"])
