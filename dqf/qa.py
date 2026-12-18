"""Pre-publish QA gate. A Short is uploaded only if every BLOCK check passes.

  python -m dqf.qa 001-pushup          -> episodes/<id>/qa.json, exit 1 on failure

Technical (free): container/codec/size/duration, loudness and peak, silence gaps, black or frozen video,
thumbnail. Speech (free, local): faster-whisper transcript vs the script (word error rate) and caption
timing vs the heard words. Content (free): title/claim rules, facts must come from data/facts.yml with a
verified source. AI viewer (~$0.01): Gemini watches the video and grades the hook, exercise form,
muscle info, glitches and readability.
"""
import json, re, subprocess, sys
import numpy as np
from . import core, stage

BANNED = [r"spot[- ]?reduc", r"melt (your )?(belly|fat)", r"burn (belly|stomach) fat", r"guarantee", r"in \d+ days?\b.*(abs|shred)",
          r"lose \d+ ?(kg|lbs|pounds)", r"cure", r"doctors? hate", r"100% ", r"overnight",
          # body change by a date (2026-12-08): the thumbnail's "Day 30 goal" is about REPS, never the body
          r"\b(in|after|within|by) (\d+|one|two|three|four|five|six|seven|ten|thirty) (days?|weeks?)\b[^.]*\b(muscle|muscles|ripped|jacked|abs|shredded|buff|bigger|body|transform)"]


def probe(p):
    r = subprocess.run([stage.FF, "-hide_banner", "-i", str(p)], capture_output=True, text=True)
    e = r.stderr
    v = re.search(r"Video: (\w+).*?, (\w+)\(?.*?, (\d+)x(\d+).*?, ([\d.]+) fps", e)
    a = re.search(r"Audio: (\w+).*?, (\d+) Hz, (\w+)", e)
    d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", e)
    return {"vcodec": v and v[1], "pix": v and v[2], "w": v and int(v[3]), "h": v and int(v[4]), "fps": v and float(v[5]),
            "acodec": a and a[1], "ar": a and int(a[2]), "ach": a and a[3],
            "dur": d and int(d[1]) * 3600 + int(d[2]) * 60 + float(d[3])}


def frames_gray(p, fps=4, w=108, h=192):
    r = subprocess.run([stage.FF, "-loglevel", "error", "-i", str(p), "-vf", f"fps={fps},scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, h, w).astype(np.float32)


def audio(p, sr=48000, ch=2):
    r = subprocess.run([stage.FF, "-loglevel", "error", "-i", str(p), "-ac", str(ch), "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, ch)


NUM = {str(i): w for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
NUM.update({str(t * 10 + u): (tw + ("-" + NUM[str(u)] if u else "")) for t, tw in zip(range(2, 10), "twenty thirty forty fifty sixty seventy eighty ninety".split()) for u in range(10)})


def _spell(s):
    return re.sub(r"\b\d{1,2}\b", lambda m: NUM.get(m[0], m[0]), s)


def wer(ref, hyp):
    r, h = core.words(_spell(ref).replace("-", " ")), core.words(_spell(hyp).replace("-", " "))
    norm = {"pushups": "push", "ups": "ups"}
    r = [norm.get(x, x) for x in r]; h = [norm.get(x, x) for x in h]
    d = np.arange(len(h) + 1)
    for i, x in enumerate(r, 1):
        prev, d[0] = d.copy(), i
        for j, y in enumerate(h, 1): d[j] = min(prev[j] + 1, d[j - 1] + 1, prev[j - 1] + (x != y))
    return d[len(h)] / max(1, len(r))


def run(ep_id, viewer=True):
    d = core.ROOT / "episodes" / ep_id
    ep = json.loads((d / "episode.json").read_text(encoding="utf8"))
    sp = json.loads((d / "spec.json").read_text(encoding="utf8"))
    vr = json.loads((d / "voice.json").read_text(encoding="utf8"))
    f = d / "final.mp4"
    checks = []
    def check(name, ok, detail="", block=True): checks.append({"name": name, "ok": bool(ok), "detail": detail, "block": block})

    # --- technical
    pr = probe(f)
    check("format 1080x1920 h264 yuv420p", pr["w"] == 1080 and pr["h"] == 1920 and pr["vcodec"] == "h264" and pr["pix"] == "yuv420p", str(pr))
    check("30 fps", abs((pr["fps"] or 0) - 30) < .01, str(pr["fps"]))
    check("duration 12-60 s and matches spec", pr["dur"] and 12 <= pr["dur"] <= 60 and abs(pr["dur"] - sp["duration"]) < .3, f"{pr['dur']:.2f}s vs {sp['duration']}")
    check("audio aac 48 kHz stereo", pr["acodec"] == "aac" and pr["ar"] == 48000 and pr["ach"] == "stereo", str(pr))
    check("file under 60 MB", f.stat().st_size < 60e6, f"{f.stat().st_size / 1e6:.1f} MB")
    st = audio(f)
    import pyloudnorm as pyln
    lufs = pyln.Meter(48000).integrated_loudness(st.astype(np.float64)); peak = 20 * np.log10(np.abs(st).max() + 1e-9)
    a = audio(f, 16000, 1)[:, 0]
    check("loudness -14 LUFS +/-1.5", abs(lufs + 14) <= 1.5, f"{lufs:.1f} LUFS")
    check("peak under -0.5 dBFS", peak < -.5, f"{peak:.2f} dBFS")
    win = 1600; rms = np.sqrt(np.convolve(a ** 2, np.ones(win) / win, mode="valid")[::win])
    silent = (rms < 10 ** (-50 / 20)); longest = 0; run_ = 0
    for s in silent: run_ = run_ + 1 if s else 0; longest = max(longest, run_)
    check("no silence over 1 s", longest * .1 <= 1.0, f"longest {longest * .1:.1f}s")
    G = frames_gray(f)
    lum = G.mean((1, 2))
    check("no black frames", lum.min() > 6, f"min mean luminance {lum.min():.1f}")
    diff = np.abs(np.diff(G, axis=0)).mean((1, 2))
    still = 0; run_ = 0
    for x in diff: run_ = run_ + 1 if x < .15 else 0; still = max(still, run_)
    check("no frozen stretch over 2 s", still / 4 <= 2.0, f"longest still {still / 4:.2f}s")
    first = G[0]
    check("frame 0 is the thumbnail (busy, bright)", first.std() > 30 and lum[0] > 40, f"std {first.std():.0f}, mean {lum[0]:.0f}")
    t = d / "thumb.jpg"
    if t.exists():
        from PIL import Image
        im = Image.open(t)
        check("thumbnail 1080x1920 under 2 MB", im.size == (1080, 1920) and t.stat().st_size < 2e6, f"{im.size}, {t.stat().st_size / 1e3:.0f} kB")
    else: check("thumbnail exists", False)

    # --- layout (engine audit, 6 samples a second)
    bad = stage.audit(sp)
    check("text inside Shorts safe area", not bad, str(bad[:3]))

    # --- speech
    from faster_whisper import WhisperModel
    m = WhisperModel("small.en", device="cpu", compute_type="int8", download_root=str(core.ROOT / "models"))
    segs, _ = m.transcribe(a, language="en", word_timestamps=True, vad_filter=False)
    heard = []; text = []
    for s in segs:
        text.append(s.text)
        heard += [{"w": w.word.strip(), "t0": w.start, "t1": w.end} for w in (s.words or [])]
    script = " ".join(l["text"] for l in vr["lines"])
    e = wer(script, " ".join(text))
    check("speech matches script (WER <= 12%)", e <= .12, f"WER {e:.0%}: heard '{' '.join(text).strip()[:200]}'")
    # caption sync: match words in order, compare start times
    offs = []; j = 0
    cw = [w for c in sp["captions"] for w in c["words"]]
    for w in cw:
        key = re.sub(r"[^a-z0-9]", "", w["w"].lower())
        for k in range(j, min(j + 6, len(heard))):
            if re.sub(r"[^a-z0-9]", "", heard[k]["w"].lower()) == key:
                offs.append(abs(heard[k]["t0"] - w["t0"])); j = k + 1; break
    med = float(np.median(offs)) if offs else 9
    if cw: check("captions in sync with speech (median <= 0.25 s)", med <= .25 and len(offs) >= len(cw) * .7, f"median {med:.2f}s over {len(offs)}/{len(cw)} words")
    else: check("captions in sync with speech (routine: line captions from the voice timings)", True, "no word captions in this format")

    # --- content rules
    title = ep.get("title", "")
    check("title 20-70 chars", 20 <= len(title) <= 70, f"{len(title)}: {title}")
    alltext = " ".join([title, script, json.dumps(ep.get("hook", {})), json.dumps(ep.get("fact", {}))]).lower()
    hits = [b for b in BANNED if re.search(b, alltext)]
    check("no banned or misleading claims", not hits, str(hits))
    facts = _facts()
    fid = (ep.get("fact") or {}).get("id")
    check("fact comes from the verified fact bank", not ep.get("fact") or (fid in facts and facts[fid].get("verified")), f"fact id {fid}")

    # --- AI viewer
    if viewer:
        v = ai_viewer(f, ep)
        ok = v["overall"] >= 75 and v["form_correct"] and v["glitch_severity"] <= 2
        check("AI viewer: overall >= 75, correct form, no bad glitches", ok, json.dumps(v)[:600])
    passed = all(c["ok"] for c in checks if c["block"])
    rep = {"episode": ep_id, "passed": passed, "checks": checks}
    try:                                  # scene starts for dqf.insights (qa.json is committed; spec.json is not)
        from .insights import scene_marks
        rep["scenes"] = scene_marks(sp)
    except Exception as e: core.log(f"  scene marks skipped: {str(e)[:120]}")
    core.save(d / "qa.json", rep)
    for c in checks: print(("PASS " if c["ok"] else "FAIL ") + c["name"] + (f"  [{c['detail']}]" if not c["ok"] or "AI" in c["name"] else ""))
    print("QA", "PASSED" if passed else "FAILED")
    return rep


def _facts():
    import yaml
    p = core.ROOT / "data/facts.yml"
    return yaml.safe_load(p.read_text(encoding="utf8")) if p.exists() else {}


def ai_viewer(f, ep):
    import base64
    S, STR, INT, BOOL, A = core.S, core.STR, core.INT, core.BOOL, core.A
    schema = S({"hook_score": INT, "muscle_info_clear": INT, "form_correct": BOOL, "form_notes": STR, "glitch_severity": INT,
                "glitches": A(STR), "readability": INT, "overall": INT, "fixes": A(STR)})
    prompt = f"""You are a strict quality reviewer for a YouTube Shorts fitness channel for gamers and young people.
Watch this Short ({'routine of these moves: ' + ', '.join(ep['moves']) if ep.get('moves') else 'exercise: ' + ep['exercise']}). Score each 0-100 unless stated:
- hook_score: would a 20-year-old scrolling stop in the first second?
- muscle_info_clear: is it obvious which muscles work and why?
- form_correct (true/false): does the animated character perform the exercise with safe, correct form? Note problems in form_notes.
- glitch_severity 0-5: visual defects (ghost limbs, flicker, cropping, overlapping text, wrong sync). List them in glitches with timestamps.
- readability: can all text be read on a phone?
- overall, and up to 4 concrete fixes.
{ep.get('viewer_note', '')}
{core.UNTRUSTED}"""
    data = base64.b64encode(f.read_bytes()).decode()
    r, _ = core.ask(core.CFG["models"]["viewer"], [{"inlineData": {"mimeType": "video/mp4", "data": data}}, {"text": prompt}], schema=schema)
    return r


if __name__ == "__main__":
    rep = run(sys.argv[1], viewer="--no-viewer" not in sys.argv)
    sys.exit(0 if rep["passed"] else 1)
