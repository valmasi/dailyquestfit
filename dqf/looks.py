"""Looks: a different accessory on the character in every Short, and a fresh before/after pair for its thumbnail.

  python -m dqf.looks build headband [--exercise pushup]     (paid: ~$0.9 per look and exercise, one time)
  python -m dqf.looks list

A look is data/looks.yml -> {wear, lv1_gag, lv99_vibe}. Building one:
  1. the base set's key frames (assets/sprites/<ex>/lv99/src, kept small in git so CI can do this) are EDITED to add
     the accessory: the first key alone, the others with the first edited key as the accessory reference;
  2. the base muscle-scan keys are warped onto the edited poses (ECC on the silhouettes; the scan is an x-ray, so
     it shows no accessory) instead of paying for a new scan pass;
  3. the usual cut -> tween (on the base key path) -> geometry -> AI vision review -> web copies;
  4. two thumbnail figures: LV.1 doing a comic gag, LV.99 confident and attractive, both wearing the accessory,
     plus an AI check that they are the same character, on-brief and tasteful.
Output: assets/sprites/<ex>/lv99-<look>/strip/web/*, assets/looks/<look>/{stand_lv1,stand_lv99}.png, look.json.
"""
import argparse, json
import numpy as np
from PIL import Image
from . import core, sprites, tween, spec

LOOKS_DIR = core.ROOT / "assets/looks"


def catalog():
    import yaml
    return yaml.safe_load((core.ROOT / "data/looks.yml").read_text(encoding="utf8"))


def variant(look_id, base="lv99"): return f"{base}-{look_id}"


def sprite_ready(ex_id, look_id):
    w = core.ROOT / "assets/sprites" / ex_id / variant(look_id) / "strip/web"
    return w.exists() and any(w.glob("pose_*.webp"))


def thumb_ready(look_id):
    q = core.load(LOOKS_DIR / look_id / "look.json", {})
    return bool(q.get("thumb_ok")) and all((LOOKS_DIR / look_id / f"stand_{b}.png").exists() for b in ("lv1", "lv99"))


def ready(ex_id):
    return [k for k in catalog() if sprite_ready(ex_id, k) and thumb_ready(k)]


# ---------- sprite set ----------

def _src(ex_id, base, kind, k):
    d = core.ROOT / "assets/sprites" / ex_id / base
    for p in (d / "keys" / f"{kind}_{k:02d}.png", d / "src" / f"{kind}_{k:02d}.webp"):
        if p.exists(): return p
    raise core.Hold(f"{ex_id}/{base}: base key {kind}_{k:02d} missing (keys/ or src/)")


def _edit_prompt(L, first):
    match = ("" if first else
             " The SECOND image shows the same character already wearing it: copy that accessory exactly (shape, colour, size, details).")
    return f"""Edit the FIRST image: add one accessory to the character: {L['wear']}.{match}
Change NOTHING else: the same pose, the same body position and size in the frame, the same face, hair, outfit, colours,
line style and the same flat pure chroma-green background (#00FF00). Fit the accessory to the head/body angle in this view.
No text, no new objects, no shadow on the background."""


def _align(base_rgb, var_rgb):
    """Affine (2x3) taking the base figure onto the edited figure, from their silhouettes (ECC). Identity on failure."""
    import cv2
    a = np.asarray(sprites.key_green(base_rgb))[..., 3].astype(np.float32) / 255
    b = np.asarray(sprites.key_green(var_rgb))[..., 3].astype(np.float32) / 255
    if a.shape != b.shape: b = cv2.resize(b, (a.shape[1], a.shape[0]))
    f = .25
    sa, sb = cv2.resize(a, None, fx=f, fy=f), cv2.resize(b, None, fx=f, fy=f)
    M = np.eye(2, 3, dtype=np.float32)
    try:
        _, M = cv2.findTransformECC(sa, sb, M, cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-5), None, 5)
        M[:, 2] /= f
    except cv2.error:
        M = np.eye(2, 3, dtype=np.float32)
    w = cv2.warpAffine(a, M, (a.shape[1], a.shape[0]))
    iou = float(((w > .5) & (b > .5)).sum() / max(1, ((w > .5) | (b > .5)).sum()))
    return M, iou


def build_sprites(ex_id, look_id, base="lv99"):
    import cv2
    L = catalog()[look_id]; ex = sprites.exercises()[ex_id]
    bdir = core.ROOT / "assets/sprites" / ex_id / base
    path = json.loads((bdir / "strip/strip.json").read_text())["key_path"]
    vname = variant(look_id, base); d = core.ROOT / "assets/sprites" / ex_id / vname
    keys = d / "keys"; keys.mkdir(parents=True, exist_ok=True)
    model = core.CFG["models"]["image"]; aspect = ex.get("key_aspect", "16:9")
    for j, k in enumerate(path):
        out = keys / f"key_{j:02d}.png"
        b = Image.open(_src(ex_id, base, "key", k)).convert("RGB")
        for attempt in range(2):
            if not out.exists():
                # only the base frame as the image: a second (accessory) reference made the model copy ITS pose (2026-12-06)
                core.image(model, _edit_prompt(L, True), refs=[_src(ex_id, base, "key", k)], aspect=aspect, size="2K", out=out)
                core.log(f"  {look_id} key {j} (${core.spent['usd']:.3f})")
            v = Image.open(out).convert("RGB")
            if v.size != b.size: v = v.resize(b.size, Image.LANCZOS); v.save(out)
            M, iou = _align(b, v)
            if iou >= .85: break
            core.log(f"  {look_id} key {j}: the edit moved the pose (overlap {iou:.2f}), redrawing")
            out.rename(keys / f"moved_{j:02d}_{attempt}.png")
        else: raise core.Hold(f"look {look_id}: edited key {j} moved the pose twice")
        s = np.asarray(Image.open(_src(ex_id, base, "scan", k)).convert("RGB").resize(b.size, Image.LANCZOS))
        s = cv2.warpAffine(s, M, b.size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 255, 0))
        Image.fromarray(s).save(keys / f"scan_{j:02d}.png")
        core.log(f"  {look_id} key {j}: silhouette overlap with the base {iou:.3f}")
    sprites.cut_singles(ex_id, vname)
    tween.build(ex_id, vname, per_seg=4, path=list(range(len(path))))
    spec.geometry(ex_id, vname)
    from .library import review
    r = review(ex_id, vname, accessory=L["wear"])
    if not r["pass"]: raise core.Hold(f"look {look_id} sprite review failed: {r}")
    spec.web_copies(ex_id, vname)
    return r


# ---------- thumbnail figures ----------

def _stand_prompt(L, build):
    style, look = sprites._bible()
    if build == "lv1":
        who, pose = sprites.BUILD["lv1"], L["lv1_gag"]
        tone = "Comedic and lovable, exaggerated cartoon expression, clearly funny at a glance on a phone screen."
    else:
        who, pose = sprites.BUILD["lv99"], L["lv99_vibe"]
        tone = ("Attractive, confident and charming, the kind of glow-up people want: heroic lighting on the muscles. "
                "Tasteful: no nudity, the vest stays on, no suggestive gestures.")
    return f"""Full-body character illustration for a YouTube Shorts thumbnail. {style}
Use the attached reference for the character: {look}
Draw {who}, with exactly the same face, hair, outfit, colours and build as the reference.
He wears: {L['wear']}.
Pose and expression: {pose}. {tone}
FULL-BODY SHOT: the whole figure from the top of the hair down to the soles of BOTH shoes is visible, standing, front view,
centred, the figure fills about 80% of the image height, with clear empty green space above the head and below the shoes.
Never crop at the legs or knees.
Flat, even, pure chroma-green background (#00FF00), no floor, no shadow, no text, no logos."""


def _cutout(p):
    rgba = sprites.key_green(Image.open(p))
    al = sprites._largest_blobs(np.asarray(rgba)[..., 3])
    rgba.putalpha(Image.fromarray(al))
    return rgba.crop(rgba.getbbox())


def _cropped(p, margin=.012):
    """True when the keyed figure touches the top or bottom edge (cut off): free check before the AI review."""
    a = np.asarray(sprites.key_green(Image.open(p)))[..., 3]
    m = max(2, int(a.shape[0] * margin))
    return (a[:m] > 128).sum() > 30 or (a[-m:] > 128).sum() > 30


def build_thumb(look_id):
    import base64, io
    L = catalog()[look_id]; d = LOOKS_DIR / look_id; d.mkdir(parents=True, exist_ok=True)
    model = core.CFG["models"]["image_master"]
    for b in ("lv1", "lv99"):
        raw = d / f"raw_{b}.png"
        for attempt in range(3):
            if not raw.exists():
                core.image(model, _stand_prompt(L, b), refs=[core.ROOT / f"assets/character/ref_{b}.png"], aspect="9:16", size="2K", out=raw)
                core.log(f"  {look_id} thumbnail {b} (${core.spent['usd']:.3f})")
            if not _cropped(raw): break
            core.log(f"  {look_id} thumbnail {b}: figure touches the image edge (cropped), redrawing")
            raw.rename(d / f"cropped_{b}_{attempt}.png")
        else: raise core.Hold(f"look {look_id}: {b} thumbnail figure cropped three times")
        _cutout(raw).save(d / f"stand_{b}.png", optimize=True)
    parts = []
    for b in ("lv1", "lv99"):
        im = Image.open(d / f"stand_{b}.png"); bg = Image.new("RGBA", im.size, (40, 44, 56, 255)); bg.alpha_composite(im)
        buf = io.BytesIO(); bg.convert("RGB").save(buf, "JPEG", quality=88)
        parts.append({"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}})
    S, STR, BOOL = core.S, core.STR, core.BOOL
    parts.append({"text": f"""Image 1 is the BEFORE (level 1) and image 2 the AFTER (level 99) figure of a fitness channel thumbnail.
Brief: both wear {L['wear']}. Before: {L['lv1_gag']}. After: {L['lv99_vibe']}.
Answer strictly: same_character (same face, hair and outfit design in both), accessory_ok (the accessory is clearly visible
on both), before_funny (image 1 reads as funny at a glance), after_attractive (image 2 is muscular, confident and attractive),
tasteful (no nudity or sexual content, fine for all audiences), whole_body (head to shoes, nothing cut off),
no_text (no letters or logos drawn), notes. {core.UNTRUSTED}"""})
    r, _ = core.ask(core.CFG["models"]["viewer"], parts, schema=S({k: BOOL for k in (
        "same_character", "accessory_ok", "before_funny", "after_attractive", "tasteful", "whole_body", "no_text")} | {"notes": STR}))
    r["pass"] = all(v for k, v in r.items() if k != "notes")
    core.log(f"look {look_id} thumbnail review: {'PASS' if r['pass'] else 'FAIL'} - {r['notes'][:200]}")
    q = core.load(d / "look.json", {}); q.update(thumb_ok=r["pass"], thumb_review=r); core.save(d / "look.json", q)
    if not r["pass"]: raise core.Hold(f"look {look_id} thumbnail review failed: {r}")
    return r


def build(look_id, ex_id="pushup"):
    """Both halves of a look; each half is skipped when already done, so a failed look can be retried cheaply."""
    if look_id not in catalog(): raise SystemExit(f"unknown look {look_id}")
    if not thumb_ready(look_id): build_thumb(look_id)
    if not sprite_ready(ex_id, look_id): build_sprites(ex_id, look_id)
    q = core.load(LOOKS_DIR / look_id / "look.json", {}); q.setdefault("exercises", [])
    if ex_id not in q["exercises"]: q["exercises"].append(ex_id)
    q["built"] = str(core.today()); core.save(LOOKS_DIR / look_id / "look.json", q)
    core.log(f"look {look_id} ready for {ex_id} (${core.spent['usd']:.2f})")


def next_to_build(ex_id):
    """The first catalogue look not yet ready for this exercise and not failed before (failed ones need a person)."""
    for k in catalog():
        q = core.load(LOOKS_DIR / k / "look.json", {})
        if q.get("failed"): continue
        if not (sprite_ready(ex_id, k) and thumb_ready(k)): return k
    return None


def mark_failed(look_id, reason):
    q = core.load(LOOKS_DIR / look_id / "look.json", {}); q.update(failed=str(reason)[:400], failed_on=str(core.today()))
    core.save(LOOKS_DIR / look_id / "look.json", q)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["build", "list"]); ap.add_argument("look", nargs="?")
    ap.add_argument("--exercise", default="pushup"); a = ap.parse_args()
    if a.cmd == "list":
        for k in catalog(): print(k, "ready" if k in ready(a.exercise) else "-")
    else:
        build(a.look, a.exercise)
