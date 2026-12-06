"""Turn an exercise's cut keyframes into a smooth, aligned frame strip.

1. align: every keyframe is moved (and, for two-contact moves, scaled) so its floor contacts land where
   keyframe 0's are: hands and feet stay planted, standing feet stay put.
2. in-between: dense optical flow (OpenCV DIS) between neighbouring keyframes; each in-between warps both
   neighbours toward time t and cross-fades them, which morphs the limbs instead of ghosting them.
3. the same flow is used for the scan frames (they share the poses), so pose and scan never disagree.

Output: assets/sprites/<ex>/<build>/strip/{pose,scan}_NNN.png on one fixed canvas + strip.json
  (frame count, the anchor on the canvas, and which strip index each keyframe landed on).
"""
import json, sys
import cv2
import numpy as np
from PIL import Image
from . import core
from .sprites import exercises


def _load(d, kind, k):
    return np.asarray(Image.open(d / f"{kind}_{k:02d}.png").convert("RGBA")).astype(np.float32) / 255


def _affine(meta_f, ref_f, kind):
    """2x3 matrix that maps this keyframe onto the reference keyframe's contacts."""
    if kind == "contacts":
        # A push-up/plank body is one rigid line, so head-to-toe length (bbox width) is the honest size cue;
        # the model draws each key at a slightly different zoom. Then pin the feet contact.
        (fx, fy), _ = meta_f["contacts"]
        (rfx, rfy), _ = ref_f["contacts"]
        bw = meta_f["bbox"][2] - meta_f["bbox"][0]; rbw = ref_f["bbox"][2] - ref_f["bbox"][0]
        s = float(np.clip(rbw / bw, 0.8, 1.25))
        return np.array([[s, 0, rfx - s * fx], [0, s, rfy - s * fy]], np.float32)
    ax, ay = meta_f["anchor"]; rx, ry = ref_f["anchor"]
    # standing moves: the planted stance width is the size cue (the model draws each key at its own zoom)
    s = float(np.clip(ref_f.get("feet_w", 1) / max(1.0, meta_f.get("feet_w", 1)), 0.85, 1.18)) if meta_f.get("feet_w") else 1.0
    return np.array([[s, 0, rx - s * ax], [0, s, ry - s * ay]], np.float32)


def _warp_affine(img, M, size):
    return cv2.warpAffine(img, M, size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))


def _gray(rgba):
    """Grey image for flow: the figure over mid grey, so the outline is a strong edge."""
    a = rgba[..., 3:4]
    rgb = rgba[..., :3] * a + 0.5 * (1 - a)
    return (cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY) * 255).astype(np.uint8)


def _flow(a, b):
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_ULTRAFAST)
    dis.setFinestScale(0); dis.setPatchSize(12); dis.setPatchStride(4)
    dis.setGradientDescentIterations(25); dis.setVariationalRefinementIterations(10)
    dis.setVariationalRefinementAlpha(25); dis.setVariationalRefinementDelta(5); dis.setVariationalRefinementGamma(10)
    return dis.calc(_gray(a), _gray(b), None)


def _backwarp(img, flow, t):
    """Sample img at p + t*flow(p): pulls img toward the other keyframe by fraction t."""
    h, w = flow.shape[:2]
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    return cv2.remap(img, gx + flow[..., 0] * t, gy + flow[..., 1] * t, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))


def _premul(x): y = x.copy(); y[..., :3] *= y[..., 3:4]; return y
def _unpremul(x):
    y = x.copy(); a = np.maximum(y[..., 3:4], 1e-4); y[..., :3] = np.clip(y[..., :3] / a, 0, 1); return y


def inbetween(A, B, fAB, fBA, t):
    """Frame at time t in (0,1) between keyframes A and B (premultiplied RGBA)."""
    # backward warping: output pixel p takes A at p + t*flow_BA(p)... approximated with the reverse flows
    wa = _backwarp(A, fBA, t)          # A moved forward by t
    wb = _backwarp(B, fAB, 1 - t)      # B moved back by 1-t
    s = t * t * (3 - 2 * t)            # smoothstep cross-fade: each end stays crisp longer
    return wa * (1 - s) + wb * s


def choose_path(K):
    """Pick the keys to use: start and end always, middle keys only if they make the worst segment better.
    Minimax over paths (n is small, so try every subset), ties go to more keys. Returns (path, errors)."""
    import itertools
    n = len(K)
    E = {(a, b): segment_error(K[a], K[b]) for a, b in itertools.combinations(range(n), 2)}
    best = None
    for r in range(n - 1):
        for mid in itertools.combinations(range(1, n - 1), r):
            path = (0, *mid, n - 1)
            worst = max(E[(a, b)] for a, b in zip(path, path[1:]))
            key = (round(worst, 4), -len(path))
            if best is None or key < best[0]: best = (key, path)
    path = best[1]
    return list(path), [E[(a, b)] for a, b in zip(path, path[1:])]


def build(ex_id, build_name="lv99", per_seg=5, pad=140, path=None):
    ex = exercises()[ex_id]
    d = core.ROOT / "assets/sprites" / ex_id / build_name
    meta = json.loads((d / "meta.json").read_text())
    n = len(meta["frames"])
    w, h = meta["frames"][0]["w"] + 2 * pad, meta["frames"][0]["h"] + 2 * pad
    kinds = [k for k in ("pose", "scan") if (d / f"{k}_00.png").exists()]
    ref = meta["frames"][0]
    shift = np.array([[0, 0, pad], [0, 0, pad]], np.float32)
    keys = {k: [] for k in kinds}
    for i, f in enumerate(meta["frames"]):
        M = _affine(f, ref, ex["anchor"]) + shift
        for k in kinds:
            keys[k].append(_premul(_warp_affine(_load(d, k, i), M, (w, h))))
    out = d / "strip"; out.mkdir(exist_ok=True)
    for p in out.glob("*.png"): p.unlink()
    if path is None: path, errs = choose_path(keys["pose"])
    else: errs = [segment_error(keys["pose"][a], keys["pose"][b]) for a, b in zip(path, path[1:])]     # a look keeps its base's path
    core.log(f"key path {path}, segment errors {[round(e, 4) for e in errs]}")
    for k in kinds: keys[k] = [keys[k][i] for i in path]
    n = len(path)
    idx, key_at = 0, []
    for i in range(n - 1):
        fAB = _flow(_unpremul(keys["pose"][i]), _unpremul(keys["pose"][i + 1]))
        fBA = _flow(_unpremul(keys["pose"][i + 1]), _unpremul(keys["pose"][i]))
        seg_n = int(np.clip(round(per_seg * errs[i] / 0.003), 2, 10))      # more in-betweens for bigger moves
        steps = [0] + [(j + 1) / (seg_n + 1) for j in range(seg_n)]
        for t in steps:
            if t == 0: key_at.append(idx)
            for k in kinds:
                fr = keys[k][i] if t == 0 else inbetween(keys[k][i], keys[k][i + 1], fAB, fBA, t)
                Image.fromarray((np.clip(_unpremul(fr), 0, 1) * 255).astype(np.uint8), "RGBA").save(out / f"{k}_{idx:03d}.png", optimize=False, compress_level=3)
            idx += 1
    key_at.append(idx)
    for k in kinds:
        Image.fromarray((np.clip(_unpremul(keys[k][-1]), 0, 1) * 255).astype(np.uint8), "RGBA").save(out / f"{k}_{idx:03d}.png", compress_level=3)
    idx += 1
    ax, ay = (ref["contacts"][0] if ex["anchor"] == "contacts" else ref["anchor"])
    info = {"exercise": ex_id, "build": build_name, "count": idx, "w": w, "h": h, "kinds": kinds,
            "keys": key_at, "key_path": path, "segment_error": [round(e, 4) for e in errs], "anchor": [ax + pad, ay + pad], "pingpong": bool(ex.get("pingpong", True)),
            "contacts": [[c[0] + pad, c[1] + pad] for c in ref.get("contacts", [])]}
    core.save(out / "strip.json", info)
    core.log(f"strip {ex_id}/{build_name}: {idx} frames, keys at {key_at}")
    return info


def contact_sheet(ex_id, build_name="lv99", kind="pose", cols=6, scale=0.3):
    d = core.ROOT / "assets/sprites" / ex_id / build_name / "strip"
    info = json.loads((d / "strip.json").read_text())
    ims = [Image.open(d / f"{kind}_{i:03d}.png") for i in range(info["count"])]
    tw, th = int(info["w"] * scale), int(info["h"] * scale)
    rows = -(-len(ims) // cols)
    sh = Image.new("RGBA", (cols * tw, rows * th), (24, 26, 34, 255))
    for i, im in enumerate(ims):
        t = Image.new("RGBA", im.size, (24, 26, 34, 255)); t.alpha_composite(im)
        sh.alpha_composite(t.resize((tw, th)), ((i % cols) * tw, (i // cols) * th))
    p = core.ROOT / "out" / f"strip_{ex_id}_{kind}.jpg"
    sh.convert("RGB").save(p, quality=85)
    return p


if __name__ == "__main__":
    ex = sys.argv[1]; b = sys.argv[2] if len(sys.argv) > 2 else "lv99"
    build(ex, b)
    print(contact_sheet(ex, b, "pose"), contact_sheet(ex, b, "scan"))


# ---------- automatic key QA ----------

def _aligned_keys(ex_id, build_name, pad=140):
    ex = exercises()[ex_id]
    d = core.ROOT / "assets/sprites" / ex_id / build_name
    meta = json.loads((d / "meta.json").read_text())
    ref = meta["frames"][0]
    w, h = ref["w"] + 2 * pad, ref["h"] + 2 * pad
    shift = np.array([[0, 0, pad], [0, 0, pad]], np.float32)
    return [_premul(_warp_affine(_load(d, "pose", i), _affine(f, ref, ex["anchor"]) + shift, (w, h))) for i, f in enumerate(meta["frames"])]


def _small(x, s=0.25):
    g = _gray(_unpremul(x)).astype(np.float32) / 255
    return cv2.resize(np.dstack([g, x[..., 3]]), None, fx=s, fy=s, interpolation=cv2.INTER_AREA)


def segment_error(A, B):
    """How well B is explained by A warped with the flow: low = a clean morph is possible."""
    f = _flow(_unpremul(B), _unpremul(A))          # for each B pixel, where it is in A
    warped = _backwarp(A, f, 1.0)
    return float(np.abs(_small(warped) - _small(B)).mean())


def midness(prev, cand, nxt):
    """Distance of a candidate key from the morph halfway between its neighbours (lower = better in-between)."""
    fAB, fBA = _flow(_unpremul(prev), _unpremul(nxt)), _flow(_unpremul(nxt), _unpremul(prev))
    mid = inbetween(prev, nxt, fAB, fBA, 0.5)
    return float(np.abs(_small(mid) - _small(cand)).mean())


def report(ex_id, build_name="lv99"):
    K = _aligned_keys(ex_id, build_name)
    errs = [round(segment_error(K[i], K[i + 1]), 4) for i in range(len(K) - 1)]
    mids = [round(midness(K[i - 1], K[i], K[i + 1]), 4) for i in range(1, len(K) - 1)]
    return {"segment_error": errs, "midness": mids}


def _prep(img_path, ex, ref, pad=140):
    """Key + align one raw key image exactly as the strip build does."""
    from .sprites import key_green, _largest_blobs, anchor_point, contacts
    rgba = key_green(Image.open(img_path))
    rgba.putalpha(Image.fromarray(_largest_blobs(np.asarray(rgba)[..., 3])))
    ax, ay = anchor_point(rgba, ex["anchor"])
    from .sprites import feet_width
    f = {"anchor": [ax, ay], "bbox": list(rgba.getbbox()), "feet_w": feet_width(rgba)}
    if ex["anchor"] == "contacts": f["contacts"] = contacts(rgba)
    w, h = ref["w"] + 2 * pad, ref["h"] + 2 * pad
    M = _affine(f, ref, ex["anchor"]) + np.array([[0, 0, pad], [0, 0, pad]], np.float32)
    return _premul(_warp_affine(np.asarray(rgba).astype(np.float32) / 255, M, (w, h)))


def improve_keys(ex_id, build_name="lv99", tries=2, threshold=0.03, max_rounds=1):
    """Regenerate any middle key whose midness is above `threshold`: draw `tries` candidates, keep the best."""
    from . import sprites
    ex = exercises()[ex_id]
    d = core.ROOT / "assets/sprites" / ex_id / build_name
    for _ in range(max_rounds):
        rep = report(ex_id, build_name)
        bad = [i + 1 for i, m in enumerate(rep["midness"]) if m > threshold]
        core.log(f"key QA {ex_id}: midness {rep['midness']} -> redo {bad}")
        if not bad: return rep
        meta = json.loads((d / "meta.json").read_text()); ref = meta["frames"][0]
        K = _aligned_keys(ex_id, build_name)
        ref_img = core.ROOT / "assets/character" / ("ref_lv99.png" if build_name == "lv99" else "ref_lv1.png")
        for i in bad:
            best = (rep["midness"][i - 1], None)
            for j in range(tries):
                c = d / "keys" / f"cand_{i:02d}_{j}.png"
                core.image(core.CFG["models"]["image"], sprites._pose_single_prompt(ex, build_name, ex["poses"][i]), refs=[ref_img],
                           aspect=ex.get("key_aspect", "16:9"), size="2K", out=c)
                m = midness(K[i - 1], _prep(c, ex, ref), K[i + 1])
                core.log(f"  key {i} candidate {j}: midness {m:.4f}")
                if m < best[0]: best = (m, c)
            if best[1]:
                import shutil
                k = d / "keys" / f"key_{i:02d}.png"
                if not (d / "keys" / f"old_key_{i:02d}.png").exists(): shutil.copy(k, d / "keys" / f"old_key_{i:02d}.png")
                shutil.copy(best[1], k)
        sprites.cut_singles(ex_id, build_name)
    return report(ex_id, build_name)
