"""Grow the exercise library: one exercise -> keyframes, muscle scan, QA'd keys, tweened strip, web copies.

  python -m dqf.main --library squat        (paid: ~$1-1.5 per exercise, one time)

Steps: draw every keyframe from the character reference (dqf.sprites.build_singles), scan pass over all keys
at once (build_scan), key out the green (cut_singles), regenerate weak in-betweens (tween.improve_keys),
pick the cleanest key path and tween (tween.build), check the range of motion, write web copies.
"""
import json
from . import core, sprites, tween, spec


def key_ok(path, ex, pose):
    """AI check of ONE keyframe against its pose text (2026-12-15: asked for the top of a glute bridge, the model drew
    a push-up plank; the old checks only ran after the paid scan pass). ~$0.002."""
    import base64, io
    from PIL import Image
    im = Image.open(path).convert("RGB"); im.thumbnail((900, 900))
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=85)
    S, STR, BOOL = core.S, core.STR, core.BOOL
    r, _ = core.ask(core.CFG["models"]["viewer"], [{"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}},
        {"text": f"""Exercise: {ex['name']}. Camera: {ex['view']}.
Expected pose: {pose}
Does the image show ONE character in exactly this pose (body position, which body parts touch the floor, joint angles roughly
right), seen from this camera, with the whole body visible and not cropped? Answer matches and problem (empty if none). {core.UNTRUSTED}"""}],
        schema=S({"matches": BOOL, "problem": STR}))
    return bool(r["matches"]), r.get("problem", "")


def check_keys(ex_id, build_name="lv99", tries=2):
    """Redraw keyframes that do not match their pose text, before anything is spent on the scan pass."""
    ex = sprites.exercises()[ex_id]; d = core.ROOT / "assets/sprites" / ex_id / build_name / "keys"
    for attempt in range(tries + 1):
        bad = []
        for i, pose in enumerate(ex["poses"]):
            ok, why = key_ok(d / f"key_{i:02d}.png", ex, pose)
            if not ok: bad.append(i); core.log(f"  key {i} does not match its pose: {why[:160]}")
        if not bad: return
        if attempt == tries: raise core.Hold(f"{ex_id}: keys {bad} still wrong after {tries} redraws")
        for i in bad:
            p = d / f"key_{i:02d}.png"
            if p.exists(): p.rename(d / f"wrong_{i:02d}_{attempt}.png")
        sprites.build_singles(ex_id, build_name, redo=bad)


def build(ex_id, build_name="lv99"):
    ex = sprites.exercises()[ex_id]
    sprites.build_singles(ex_id, build_name)
    check_keys(ex_id, build_name)
    sprites.cut_singles(ex_id, build_name)
    rep = tween.improve_keys(ex_id, build_name, tries=2, threshold=.04)
    sprites.build_scan(ex_id, build_name)
    sprites.cut_singles(ex_id, build_name)
    info = tween.build(ex_id, build_name, per_seg=4)
    g = spec.geometry(ex_id, build_name)
    # range of motion: the first and last keys must differ clearly (a "frozen" exercise is useless)
    K = tween._aligned_keys(ex_id, build_name)
    rom = tween.segment_error(K[0], K[-1])
    vision = review(ex_id, build_name)
    ok = rom > .004 and sum(1 for c in g["glow"] if c) >= len(g["glow"]) * .8 and vision["pass"]
    core.save(core.ROOT / "assets/sprites" / ex_id / build_name / "library_qa.json",
              {"rom": round(rom, 4), "key_report": rep, "vision": vision, "glow_frames": sum(1 for c in g["glow"] if c), "frames": g["count"], "ok": ok})
    core.log(f"library {ex_id}: {'OK' if ok else 'NEEDS REVIEW'} (range of motion {rom:.4f}, ${core.spent['usd']:.2f})")
    if not ok: raise core.Hold(f"{ex_id} sprite set failed library QA (range of motion {rom:.4f}, vision {vision}); not used until reviewed")
    spec.web_copies(ex_id, build_name)          # only a passed set gets web copies, so only it can be scheduled
    return info


def review(ex_id, build_name="lv99", accessory=None):
    """AI vision check of the keyframes actually used (2026-12-06: the squat set passed the numeric checks but its
    'standing' key was already half-squatting and the camera turned between keys)."""
    import base64, io
    from PIL import Image
    ex = sprites.exercises()[ex_id]
    d = core.ROOT / "assets/sprites" / ex_id / build_name
    info = json.loads((d / "strip" / "strip.json").read_text())
    keys = [Image.open(d / "strip" / f"pose_{i:03d}.png") for i in info["keys"]]
    w = 640; h = round(w * keys[0].height / keys[0].width)
    sheet = Image.new("RGB", (w * len(keys), h), (30, 32, 40))
    for i, k in enumerate(keys):
        bg = Image.new("RGBA", k.size, (30, 32, 40, 255)); bg.alpha_composite(k); sheet.paste(bg.convert("RGB").resize((w, h)), (i * w, 0))
    buf = io.BytesIO(); sheet.save(buf, "JPEG", quality=88); sheet.save(d / "library_review.jpg", quality=88)
    S, STR, BOOL = core.S, core.STR, core.BOOL
    acc = (f" accessory_ok (every frame shows the character wearing {accessory}, the same in every frame, fitted"
           f" naturally to the head/body),") if accessory else ""
    fields = ("start_ok", "end_ok", "same_view", "form_ok", "order_ok") + (("accessory_ok",) if accessory else ())
    prompt = f"""These are the keyframes, left to right, of one rep of a {ex['name']} animation for a fitness channel.
Expected first frame: {ex['poses'][0]}
Expected last frame: {ex['poses'][-1]}
Answer strictly: start_ok (first frame matches the expected start), end_ok (last frame matches the expected end, full range),
same_view (every frame uses the same camera angle and facing direction), form_ok (safe, correct form in every frame),
order_ok (frames progress smoothly from start to end),{acc} notes. {core.UNTRUSTED}"""
    r, _ = core.ask(core.CFG["models"]["viewer"], [{"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}},
                    {"text": prompt}], schema=S({**{k: BOOL for k in fields}, "notes": STR}))
    r["pass"] = all(r[k] for k in fields)
    core.log(f"library vision review {ex_id}: {'PASS' if r['pass'] else 'FAIL'} - {r['notes'][:200]}")
    return r
