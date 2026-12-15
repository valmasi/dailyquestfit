"""Build an exercise's sprite set from Gemini image sheets.

  pose sheet  : the character doing the move, N keyframes in a grid, flat green background
  scan sheet  : the SAME sheet redrawn as an anatomy figure with the working muscles glowing
  frames      : each cell cut out (green keyed to alpha), aligned on the anchor, saved as PNG

Run:  python -m dqf.sprites pushup [--build lv99|lv1] [--model image|image_master] [--only cut]
Output: assets/sprites/<exercise>/<build>/{pose_sheet.png, scan_sheet.png, pose_00.png.., scan_00.png.., meta.json}
"""
import argparse, json, re
import numpy as np
from PIL import Image, ImageFilter
from . import core

EX = None


def exercises():
    global EX
    if EX is None:
        import yaml
        EX = yaml.safe_load((core.ROOT / "data/exercises.yml").read_text(encoding="utf8"))
        mv = core.ROOT / "data/moves.yml"          # routine moves (2026-12-15 overhaul): same keys, merged in
        if mv.exists(): EX.update({k: {**v, "routine": True} for k, v in (yaml.safe_load(mv.read_text(encoding="utf8")) or {}).items()})
    return EX


def _bible():
    doc = (core.ROOT / "docs/CHARACTER.md").read_text(encoding="utf8")
    style = re.search(r"STYLE: (.*?)\n\n", doc, re.S)[1].replace("\n", " ")
    look = re.search(r"LOOK: (.*?)\n\nTwo builds", doc, re.S)[1].replace("\n", " ")
    return style, look


BUILD = {"lv99": "the RIGHT figure in the reference (level 99: broad shoulders, big round deltoids, thick arms, V-taper, athletic legs)",
         "lv1": "the LEFT figure in the reference (level 1: lean, narrow shoulders, thin arms)"}


def pose_prompt(ex, build):
    style, look = _bible()
    cols, rows = ex["layout"]
    if "poses" in ex:
        cells = "\n".join(f"  Panel {i + 1}: {p}" for i, p in enumerate(ex["poses"]))
    else:   # evenly spaced steps from start to end: an animator's key + breakdown drawings
        n = cols * rows
        cells = (f"  Panel 1: {ex['start']}\n  Panel {n}: {ex['end']}\n"
                 f"  Panels 2 to {n - 1}: evenly spaced steps of ONE smooth movement from panel 1 to panel {n}: {ex['between']}. "
                 f"Each panel differs from the previous one only a little, like frames of an animation.")
    order = "left to right" if rows == 1 else "left to right, top row first"
    return f"""Animation keyframe sheet for a fitness game. {style}
Use the attached reference for the character: {look}
Draw {BUILD[build]}, with exactly the same face, hair, outfit, colours and build as the reference.
Layout: a clean grid of {cols} columns x {rows} rows = {cols * rows} equal panels, {order}, NO borders, NO gutters drawn, NO numbers, NO text.
Every panel: the same character, the same camera, the same zoom and the same position on the ground, so the panels
can be played as a smooth animation. View: {ex['view']}. Whole body inside each panel with a small margin; nothing cropped.
Exercise: {ex['name']}, with textbook-correct form.
{cells}
Flat, even, pure chroma-green background (#00FF00) in every panel, no floor, no shadows, no props unless the exercise needs them."""


def scan_prompt(ex):
    return f"""Redraw this exact image as an anatomy "muscle scan" for a fitness game.
Keep EVERYTHING identical: the same grid, the same poses, the same positions, outlines, scale and camera in every panel.
Change only the figure's surface: show it as a stylised anatomical muscle figure (an ecorche anatomy model: visible
muscle bellies and fibre lines, no clothes, no skin), muscles in a cool dark slate-blue with subtle cyan rim light,
tendons pale. The muscles working in this exercise GLOW bright hot red-orange with a soft light bloom:
{ex['scan_glow']}. Everything else stays dark slate-blue. Keep the hair as a dark simple shape and the face simple.
Anatomically correct muscle shapes. Flat pure chroma-green background (#00FF00), no text, no labels."""


# ---------- cutting ----------

def key_green(im):
    """Green-screen key with soft edge and spill removal. Background colour is measured from the borders."""
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    h, w, _ = a.shape
    border = np.concatenate([a[:4].reshape(-1, 3), a[-4:].reshape(-1, 3), a[:, :4].reshape(-1, 3), a[:, -4:].reshape(-1, 3)])
    bg = np.median(border, 0)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    # greenness: how far green rises above the other channels, compared with the background's
    gness = g - np.maximum(r, b)
    bg_g = bg[1] - max(bg[0], bg[2])
    dist = np.linalg.norm(a - bg, axis=2)
    alpha = np.clip((bg_g * 0.85 - gness) / (bg_g * 0.5), 0, 1)          # 0 where as green as the background
    alpha = np.maximum(alpha, np.clip((dist - 60) / 50, 0, 1))             # anything far from the bg colour stays
    # despill: pull green down to the larger of red/blue where green dominates
    spill = np.clip(gness, 0, None)
    a[..., 1] = np.where(spill > 0, g - spill * np.clip(1.2 - alpha * 0.5, 0, 1), g)
    m = Image.fromarray((alpha * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(3))
    out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")
    out.putalpha(m)
    return out


def _largest_blobs(alpha, keep=0.02):
    """Remove small stray specks: keep connected components bigger than `keep` of the biggest."""
    import cv2
    n, lab, st, _ = cv2.connectedComponentsWithStats((alpha > 40).astype(np.uint8), 8)
    if n <= 2: return alpha
    big = st[1:, cv2.CC_STAT_AREA].max()
    ok = np.zeros(n, bool); ok[1:] = st[1:, cv2.CC_STAT_AREA] >= big * keep
    return np.where(ok[lab], alpha, 0).astype(alpha.dtype)


def cells(sheet, cols, rows, inset=14):
    """Cut the grid. `inset` trims panel edges, where the model sometimes draws divider lines."""
    w, h = sheet.size
    for j in range(rows):
        for i in range(cols):
            x0, y0 = round(i * w / cols), round(j * h / rows)
            x1, y1 = round((i + 1) * w / cols), round((j + 1) * h / rows)
            yield sheet.crop((x0 + (inset if i else 0), y0 + (inset if j else 0),
                              x1 - (inset if i < cols - 1 else 0), y1 - (inset if j < rows - 1 else 0)))


def contacts(rgba):
    """Floor contacts of a horizontal pose (push-up, plank): the two clusters in the lowest strip.
    Returns ((feet_x, y), (hands_x, y)) with feet = the cluster farther from the head."""
    a = np.asarray(rgba)[..., 3]
    ys, xs = np.nonzero(a > 100)
    bottom = ys.max()
    low = ys > bottom - (bottom - ys.min()) * 0.12
    lx = np.sort(xs[low]); gaps = np.diff(lx); k = gaps.argmax()
    left, right = lx[:k + 1], lx[k + 1:]
    head_x = xs[ys < ys.min() + 20].mean()
    cl = [(float(np.median(left)), float(ys[low][np.isin(xs[low], left)].max())),
          (float(np.median(right)), float(ys[low][np.isin(xs[low], right)].max()))]
    return (cl[0], cl[1]) if abs(head_x - cl[0][0]) > abs(head_x - cl[1][0]) else (cl[1], cl[0])


def feet_width(rgba):
    """Width of the lowest 5% of the figure (the planted feet): a size cue that stays constant in standing moves."""
    a = np.asarray(rgba)[..., 3]
    ys, xs = np.nonzero(a > 100)
    if not len(ys): return 0.0
    low = ys > ys.max() - (ys.max() - ys.min()) * .05
    return float(xs[low].max() - xs[low].min())


def anchor_point(rgba, kind):
    a = np.asarray(rgba)[..., 3]
    ys, xs = np.nonzero(a > 100)
    if len(ys) == 0: return (rgba.width / 2, rgba.height)
    bottom = ys.max()
    low = ys > bottom - max(8, (bottom - ys.min()) * 0.06)         # the lowest strip of the body (feet)
    if kind == "feet_right": return (xs[low].max(), bottom)
    if kind == "feet_left": return (xs[low].min(), bottom)
    return ((xs[low].min() + xs[low].max()) / 2, bottom)            # feet_center


def cut(ex_id, build):
    ex = exercises()[ex_id]
    d = core.ROOT / "assets/sprites" / ex_id / build
    cols, rows = ex["layout"]
    meta = {"exercise": ex_id, "build": build, "frames": []}
    for kind in ("pose", "scan"):
        p = d / f"{kind}_sheet.png"
        if not p.exists(): continue
        sheet = Image.open(p)
        for k, c in enumerate(cells(sheet, cols, rows)):
            rgba = key_green(c)
            al = _largest_blobs(np.asarray(rgba)[..., 3])
            rgba.putalpha(Image.fromarray(al))
            ax, ay = anchor_point(rgba, ex["anchor"])
            bb = rgba.getbbox()
            rgba.save(d / f"{kind}_{k:02d}.png")
            if kind == "pose":
                f = {"w": rgba.width, "h": rgba.height, "anchor": [float(ax), float(ay)], "bbox": list(bb or (0, 0, 0, 0))}
                if ex["anchor"] == "contacts": f["contacts"] = contacts(rgba)
                meta["frames"].append(f)
    # the scan frames reuse the pose frames' anchors (same layout); record scan anchors to measure drift
    drift = []
    for k, f in enumerate(meta["frames"]):
        s = d / f"scan_{k:02d}.png"
        if s.exists():
            sx, sy = anchor_point(Image.open(s), ex["anchor"])
            drift.append(round(float(np.hypot(sx - f["anchor"][0], sy - f["anchor"][1])), 1))
    meta["scan_drift_px"] = drift
    core.save(d / "meta.json", meta)
    core.log(f"cut {ex_id}/{build}: {len(meta['frames'])} frames, scan drift {drift}")
    return meta


def build_sheets(ex_id, build, model_key="image", only=None):
    ex = exercises()[ex_id]
    d = core.ROOT / "assets/sprites" / ex_id / build
    d.mkdir(parents=True, exist_ok=True)
    m = core.CFG["models"][model_key]
    ref = core.ROOT / "assets/character" / ("ref_lv99.png" if build == "lv99" else "ref_lv1.png")
    if only in (None, "pose"):
        core.image(m, pose_prompt(ex, build), refs=[ref], aspect=ex["aspect"], size=ex.get("size", "4K"), out=d / "pose_sheet.png")
        core.log(f"pose sheet done (${core.spent['usd']:.3f})")
    if only in (None, "pose", "scan"):
        core.image(m, scan_prompt(ex), refs=[d / "pose_sheet.png"], aspect=ex["aspect"], size=ex.get("size", "4K"), out=d / "scan_sheet.png")
        core.log(f"scan sheet done (${core.spent['usd']:.3f})")
    return cut(ex_id, build)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("exercise"); ap.add_argument("--build", default="lv99")
    ap.add_argument("--model", default="image"); ap.add_argument("--only", choices=["pose", "scan", "cut"])
    a = ap.parse_args()
    if a.only == "cut": cut(a.exercise, a.build)
    else: build_sheets(a.exercise, a.build, a.model, a.only)


# ---------- key + in-between mode (v2) ----------
# Image models cannot space N animation frames evenly in one sheet (2026-12-06 test: 7 near-identical panels,
# then a jump). So: draw the two extreme poses as single images, then ask for the exact midpoint of two
# given frames, recursively. Every in-between sees both neighbours, so spacing and planted contacts hold.

def _single_prompt(ex, build, which):
    style, look = _bible()
    return f"""One animation keyframe for a fitness game. {style}
Use the attached reference for the character: {look}
Draw {BUILD[build]}, with exactly the same face, hair, outfit, colours and build as the reference.
View: {ex['view']}. Whole body in frame, centred, with a margin; nothing cropped.
Pose: {ex[which]}. Textbook-correct form.
Flat, even, pure chroma-green background (#00FF00), no floor line, no shadow, no text."""


def _end_prompt(ex):
    return f"""This is one frame of an animation. Draw the NEXT key pose of the same animation.
Keep IDENTICAL: the character, art style, line weight, colours, camera, zoom, framing, and the exact positions of the
parts that stay planted on the floor ({ex.get('fixed', 'hands and feet')}).
New pose: {ex['end']}.
Flat pure chroma-green background (#00FF00), no text."""


def _mid_prompt(ex):
    return f"""Image 1 and image 2 are two frames of the same animation of a {ex['name']}.
Draw the single frame EXACTLY HALFWAY between them in time: every joint angle halfway between image 1 and image 2.
Keep IDENTICAL to both: the character, art style, line weight, colours, camera, zoom, framing, and the positions of
the planted parts ({ex.get('fixed', 'hands and feet')}). Same flat chroma-green background (#00FF00), no text."""


def build_keys(ex_id, build="lv99", depth=2, model_key="image"):
    """depth 2 -> 5 frames (0, .25, .5, .75, 1); depth 3 -> 9 frames."""
    from PIL import Image as _I
    ex = exercises()[ex_id]
    d = core.ROOT / "assets/sprites" / ex_id / build
    k = d / "keys"; k.mkdir(parents=True, exist_ok=True)
    m = core.CFG["models"][model_key]
    ref = core.ROOT / "assets/character" / ("ref_lv99.png" if build == "lv99" else "ref_lv1.png")
    n = 2 ** depth
    path = lambda i: k / f"key_{i * 1000 // n:04d}.png"       # named by thousandths of the movement
    if not path(0).exists():
        core.image(m, _single_prompt(ex, build, "start"), refs=[ref], aspect=ex.get("key_aspect", "16:9"), size="2K", out=path(0))
        core.log(f"  key start (${core.spent['usd']:.3f})")
    if not path(n).exists():
        core.image(m, _end_prompt(ex), refs=[path(0)], aspect=ex.get("key_aspect", "16:9"), size="2K", out=path(n))
        core.log(f"  key end (${core.spent['usd']:.3f})")
    step = n
    while step > 1:
        h = step // 2
        for a in range(0, n, step):
            if not path(a + h).exists():
                core.image(m, _mid_prompt(ex), refs=[path(a), path(a + step)], aspect=ex.get("key_aspect", "16:9"), size="2K", out=path(a + h))
                core.log(f"  in-between {a + h}/{n} (${core.spent['usd']:.3f})")
        step = h
    # assemble the frames into one sheet for the scan pass (one sheet keeps the scan look consistent)
    frames = [path(i) for i in range(n + 1)]
    cols = 1 if ex.get("key_aspect", "16:9") == "16:9" else len(frames)
    ims = [_I.open(f).convert("RGB") for f in frames]
    fw, fh = ims[0].size
    rows = -(-len(ims) // cols)
    sheet = _I.new("RGB", (fw * cols, fh * rows), (0, 255, 0))
    for i, im in enumerate(ims):
        sheet.paste(im.resize((fw, fh)), ((i % cols) * fw, (i // cols) * fh))
    sheet.save(d / "pose_sheet.png")
    ex_layout = [cols, rows]
    core.save(d / "layout.json", {"layout": ex_layout, "frames": len(frames)})
    return d, ex_layout


# ---------- singles mode (v3, current) ----------

def _pose_single_prompt(ex, build, pose):
    style, look = _bible()
    return f"""One animation keyframe for a fitness game. {style}
Use the attached reference for the character: {look}
Draw {BUILD[build]}, with exactly the same face, hair, outfit, colours and build as the reference.
View: {ex['view']}. Whole body in frame with a margin, nothing cropped.
Pose: {pose}. Textbook-correct form.
Flat, even, pure chroma-green background (#00FF00), no floor line, no shadow, no text."""


def build_singles(ex_id, build="lv99", model_key="image", redo=()):
    """Every keyframe drawn independently (in parallel), then stacked into the pose sheet used by the scan pass."""
    from concurrent.futures import ThreadPoolExecutor
    from PIL import Image as _I
    ex = exercises()[ex_id]
    d = core.ROOT / "assets/sprites" / ex_id / build
    k = d / "keys"; k.mkdir(parents=True, exist_ok=True)
    m = core.CFG["models"][model_key]
    ref = core.ROOT / "assets/character" / ("ref_lv99.png" if build == "lv99" else "ref_lv1.png")
    poses = ex["poses"]
    def one(i):
        out = k / f"key_{i:02d}.png"
        if out.exists() and i not in redo: return
        core.image(m, _pose_single_prompt(ex, build, poses[i]), refs=[ref], aspect=ex.get("key_aspect", "16:9"), size="2K", out=out)
        core.log(f"  key {i} (${core.spent['usd']:.3f})")
    with ThreadPoolExecutor(3) as x: list(x.map(one, range(len(poses))))
    ims = [_I.open(k / f"key_{i:02d}.png").convert("RGB") for i in range(len(poses))]
    fw, fh = ims[0].size
    cols = 1 if fw > fh else len(ims)
    rows = -(-len(ims) // cols)
    sheet = _I.new("RGB", (fw * cols, fh * rows), (0, 255, 0))
    for i, im in enumerate(ims): sheet.paste(im.resize((fw, fh)), ((i % cols) * fw, (i // cols) * fh))
    sheet.save(d / "pose_sheet.png")
    core.save(d / "layout.json", {"layout": [cols, rows], "frames": len(ims)})


ASPECTS = {"1:1": 1, "2:3": 2 / 3, "3:2": 1.5, "3:4": .75, "4:3": 4 / 3, "4:5": .8, "5:4": 1.25, "9:16": 9 / 16, "16:9": 16 / 9, "21:9": 21 / 9}


def _grid(frames, cell_w, cell_h):
    """Lay frames out in the grid whose padded canvas best fits a supported aspect. Returns (canvas, rects, aspect)."""
    from PIL import Image as _I
    n = len(frames); best = None
    for cols in range(1, n + 1):
        rows = -(-n // cols)
        r = cols * cell_w / (rows * cell_h)
        for name, a in ASPECTS.items():
            if a < r: continue                         # canvas must be at least as tall as the grid needs
            waste = a / r
            if best is None or waste < best[0]: best = (waste, cols, rows, name, a)
    _, cols, rows, name, a = best
    W = cols * cell_w; H = round(W / a)
    pad = (H - rows * cell_h) // 2
    canvas = _I.new("RGB", (W, H), (0, 255, 0)); rects = []
    for i, f in enumerate(frames):
        x, y = (i % cols) * cell_w, pad + (i // cols) * cell_h
        canvas.paste(f.convert("RGB").resize((cell_w, cell_h)), (x, y)); rects.append((x, y, x + cell_w, y + cell_h))
    return canvas, rects, name


def build_scan(ex_id, build="lv99", model_key="image", cell_w=1376):
    """One scan pass over all keyframes at once, then cut back into frames."""
    from PIL import Image as _I
    ex = exercises()[ex_id]
    d = core.ROOT / "assets/sprites" / ex_id / build
    keys = sorted((d / "keys").glob("key_*.png"))
    frames = [_I.open(p) for p in keys]
    cell_h = round(cell_w * frames[0].height / frames[0].width)
    canvas, rects, aspect = _grid(frames, cell_w, cell_h)
    canvas.save(d / "scan_input.png")
    raw = core.image(core.CFG["models"][model_key], scan_prompt(ex), refs=[d / "scan_input.png"], aspect=aspect, size="4K", out=d / "scan_sheet.png")
    out = _I.open(d / "scan_sheet.png").convert("RGB").resize(canvas.size, _I.LANCZOS)
    for i, r in enumerate(rects):
        out.crop(r).resize(frames[i].size, _I.LANCZOS).save(d / "keys" / f"scan_{i:02d}.png")
    core.log(f"scan {ex_id}/{build}: {len(rects)} frames via a {aspect} grid (${core.spent['usd']:.3f})")


def cut_singles(ex_id, build="lv99"):
    """Key every pose/scan keyframe; record anchors/contacts (same meta format as cut())."""
    ex = exercises()[ex_id]
    d = core.ROOT / "assets/sprites" / ex_id / build
    meta = {"exercise": ex_id, "build": build, "frames": []}
    n = len(list((d / "keys").glob("key_*.png")))
    for kind, src in (("pose", "key"), ("scan", "scan")):
        for i in range(n):
            p = d / "keys" / f"{src}_{i:02d}.png"
            if not p.exists(): continue
            rgba = key_green(Image.open(p))
            al = _largest_blobs(np.asarray(rgba)[..., 3])
            if kind == "scan" and (d / f"pose_{i:02d}.png").exists():
                # the scan must stay inside the pose silhouette (+ a margin for the glow): kills grid-edge bars
                import cv2
                pa = np.asarray(Image.open(d / f"pose_{i:02d}.png"))[..., 3]
                if pa.shape == al.shape:
                    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (61, 61))
                    m = cv2.GaussianBlur(cv2.dilate((pa > 60).astype(np.uint8) * 255, k), (31, 31), 0)
                    al = (al.astype(np.float32) * m / 255).astype(np.uint8)
            rgba.putalpha(Image.fromarray(al))
            rgba.save(d / f"{kind}_{i:02d}.png")
            if kind == "pose":
                ax, ay = anchor_point(rgba, ex["anchor"])
                f = {"w": rgba.width, "h": rgba.height, "anchor": [float(ax), float(ay)], "bbox": list(rgba.getbbox() or (0, 0, 0, 0)),
                     "feet_w": feet_width(rgba)}
                if ex["anchor"] == "contacts": f["contacts"] = contacts(rgba)
                meta["frames"].append(f)
    core.save(d / "meta.json", meta)
    core.log(f"cut {ex_id}/{build}: {len(meta['frames'])} frames")
    return meta
