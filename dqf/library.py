"""Grow the exercise library: one exercise -> keyframes, muscle scan, QA'd keys, tweened strip, web copies.

  python -m dqf.main --library squat        (paid: ~$1-1.5 per exercise, one time)

Steps: draw every keyframe from the character reference (dqf.sprites.build_singles), scan pass over all keys
at once (build_scan), key out the green (cut_singles), regenerate weak in-betweens (tween.improve_keys),
pick the cleanest key path and tween (tween.build), check the range of motion, write web copies.
"""
import json
from . import core, sprites, tween, spec


def build(ex_id, build_name="lv99"):
    ex = sprites.exercises()[ex_id]
    sprites.build_singles(ex_id, build_name)
    sprites.cut_singles(ex_id, build_name)
    rep = tween.improve_keys(ex_id, build_name, tries=2, threshold=.04)
    sprites.build_scan(ex_id, build_name)
    sprites.cut_singles(ex_id, build_name)
    info = tween.build(ex_id, build_name, per_seg=4)
    g = spec.geometry(ex_id, build_name)
    # range of motion: the first and last keys must differ clearly (a "frozen" exercise is useless)
    K = tween._aligned_keys(ex_id, build_name)
    rom = tween.segment_error(K[0], K[-1])
    ok = rom > .004 and sum(1 for c in g["glow"] if c) >= len(g["glow"]) * .8
    core.save(core.ROOT / "assets/sprites" / ex_id / build_name / "library_qa.json",
              {"rom": round(rom, 4), "key_report": rep, "glow_frames": sum(1 for c in g["glow"] if c), "frames": g["count"], "ok": ok})
    core.log(f"library {ex_id}: {'OK' if ok else 'NEEDS REVIEW'} (range of motion {rom:.4f}, ${core.spent['usd']:.2f})")
    if not ok: raise core.Hold(f"{ex_id} sprite set failed library QA (range of motion {rom:.4f}); not used until reviewed")
    spec.web_copies(ex_id, build_name)          # only a passed set gets web copies, so only it can be scheduled
    return info
