"""Merge the frame chunks rendered by the blender-clips matrix into web-ready move clips (plain Python + Pillow).

  python blender/merge_clips.py <chunks_dir> <out_dir>

<chunks_dir>/clips/<move>/NNNN.png + anchors_KK.json (from every chunk) ->
<out_dir>/<move>/f_NNN.webp (transparent, 1:1 for the Short's arena box) + clip.json:
  {"move", "count", "fps", "w", "h", "ub": [x0, y0, x1, y1] union of the visible pixels, "anchors": [{name: [x, y]}...]}
Fails loudly if any frame of a move is missing, so a half-rendered clip never reaches a Short.
"""
import glob, json, os, sys
from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
report = {}
for md in sorted(glob.glob(os.path.join(src, "clips", "*"))):
    move = os.path.basename(md)
    meta = {}; anchors = {}
    for a in sorted(glob.glob(os.path.join(md, "anchors_*.json"))):
        d = json.load(open(a)); meta = {k: d[k] for k in ("frames", "fps", "w", "h")}
        anchors.update({int(k): v for k, v in d["anchors"].items()})
    n = meta["frames"]
    missing = [f for f in range(1, n + 1) if not os.path.exists(os.path.join(md, f"{f:04d}.png"))]
    if missing: raise SystemExit(f"{move}: {len(missing)} frames missing, e.g. {missing[:5]}")
    od = os.path.join(dst, move); os.makedirs(od, exist_ok=True)
    ub = [10 ** 9, 10 ** 9, -1, -1]; size = 0
    for f in range(1, n + 1):
        im = Image.open(os.path.join(md, f"{f:04d}.png")).convert("RGBA")
        bb = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
        if bb: ub = [min(ub[0], bb[0]), min(ub[1], bb[1]), max(ub[2], bb[2]), max(ub[3], bb[3])]
        p = os.path.join(od, f"f_{f - 1:03d}.webp"); im.save(p, "WEBP", quality=90, method=4); size += os.path.getsize(p)
    # key still for hooks/thumbnails: the deepest point of a squat, mid-move otherwise; cropped to the figure + margin
    kf = max(1, round(n * (0.6 if move.startswith("squat") else 0.45)))
    ki = Image.open(os.path.join(md, f"{kf:04d}.png")).convert("RGBA"); kb = ki.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if kb:
        m = 24; ki.crop((max(0, kb[0] - m), max(0, kb[1] - m), min(ki.width, kb[2] + m), min(ki.height, kb[3] + m))).save(os.path.join(od, "key.png"))
    clip = {"move": move, "count": n, "fps": meta["fps"], "w": meta["w"], "h": meta["h"], "ub": ub,
            "anchors": [anchors[f] for f in range(1, n + 1)]}
    json.dump(clip, open(os.path.join(od, "clip.json"), "w"))
    report[move] = {"frames": n, "mb": round(size / 1e6, 1), "ub": ub}
    print(move, report[move], flush=True)
for h in glob.glob(os.path.join(src, "hook_*.png")):
    Image.open(h).save(os.path.join(dst, os.path.basename(h)))
json.dump(report, open(os.path.join(dst, "report.json"), "w"), indent=1)
