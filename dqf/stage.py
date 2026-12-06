"""Drives engine/stage.html in headless Chromium: stills for review, and every frame for the video."""
import base64, functools, http.server, multiprocessing as mp, os, subprocess, threading, pathlib, json
import imageio_ffmpeg
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
FF = imageio_ffmpeg.get_ffmpeg_exe()


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


def serve():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(ROOT)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://127.0.0.1:{s.server_port}"


def open_page(pw, base, spec, scale=1.0):
    b = pw.chromium.launch(args=["--force-color-profile=srgb", "--font-render-hinting=none"])
    pg = b.new_page(viewport={"width": spec.get("w", 1080), "height": spec.get("h", 1920)}, device_scale_factor=scale)
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
    pg.goto(base + "/engine/stage.html")
    if not pg.evaluate("window.ready.then(() => typeof boot === 'function')"):
        raise RuntimeError("engine did not load: " + "; ".join(errs[:3]))
    pg.evaluate("s => boot(s)", spec)
    if errs: raise RuntimeError("engine error: " + errs[0])
    return b, pg, errs


def audit(spec):
    """Text placed outside the Shorts safe area, sampled 6 times a second (from the engine itself)."""
    s, base = serve()
    with sync_playwright() as pw:
        b, pg, errs = open_page(pw, base, spec)
        fps = spec.get("fps", 30)
        bad = pg.evaluate("ts => audit(ts)", [i / 6 for i in range(int(spec["duration"] * 6))])
        b.close()
    s.shutdown()
    return bad


def stills(spec, times, out_dir, scale=.5, sheet=None, cols=4):
    """Save a JPEG for each time; optionally one contact sheet of them all."""
    from PIL import Image
    out_dir = pathlib.Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    s, base = serve()
    paths = []
    with sync_playwright() as pw:
        b, pg, errs = open_page(pw, base, spec)
        for i, t in enumerate(times):
            pg.evaluate(f"seek({t})")
            if errs: raise RuntimeError(f"engine error at {t:.2f}s: {errs[0]}")
            p = out_dir / f"still_{i:02}_{t:05.2f}.jpg"
            pg.screenshot(path=str(p), type="jpeg", quality=85)
            paths.append(p)
        b.close()
    s.shutdown()
    if sheet:
        ims = [Image.open(p) for p in paths]
        w, h = int(1080 * scale), int(1920 * scale)
        rows = -(-len(ims) // cols)
        sh = Image.new("RGB", (cols * w + (cols - 1) * 8, rows * h + (rows - 1) * 8), (40, 40, 40))
        for i, im in enumerate(ims):
            sh.paste(im.resize((w, h)), ((i % cols) * (w + 8), (i // cols) * (h + 8)))
        sh.save(sheet, quality=88)
    return paths


def segment(k, a, z, spec, out, fps):
    """Frames a..z-1 -> out/seg{k}.mp4 (written under a temporary name, renamed only when complete)."""
    tmp, dst = pathlib.Path(out) / f"seg{k}.part.mp4", pathlib.Path(out) / f"seg{k}.mp4"
    srv, base = serve()
    with sync_playwright() as pw:
        b, pg, errs = open_page(pw, base, spec)
        cdp = pg.context.new_cdp_session(pg)
        ff = subprocess.Popen([FF, "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-r", str(fps), "-i", "-",
                               "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p", "-color_range", "tv", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-r", str(fps), "-f", "mp4", str(tmp)],
                              stdin=subprocess.PIPE)
        for f in range(a, z):
            pg.evaluate(f"seek({f / fps})")
            shot = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 94, "optimizeForSpeed": True})
            ff.stdin.write(base64.b64decode(shot["data"]))
        ff.stdin.close(); ff.wait(); b.close()
        if errs: raise RuntimeError("engine error: " + errs[0])
        if ff.returncode: raise RuntimeError("ffmpeg segment failed")
    srv.shutdown()
    os.replace(tmp, dst)


def frames(spec, out, workers=None, log=print, timeout=900):
    """Render every frame in parallel segments (separate processes, so a crashed one cannot hang the run),
    retry a failed segment once, then join them (no audio yet): out/silent.mp4."""
    import sys
    out = pathlib.Path(out)
    fps = spec.get("fps", 30)
    total = int(round(spec["duration"] * fps))
    n = int(workers or os.environ.get("RENDER_WORKERS") or max(2, min(5, (os.cpu_count() or 4) - 3)))
    cuts = [total * i // n for i in range(n + 1)]
    (out / "render_spec.json").write_text(json.dumps(spec), encoding="utf8")
    for i in range(n): (out / f"seg{i}.mp4").unlink(missing_ok=True)

    def launch(i):
        return subprocess.Popen([sys.executable, "-m", "dqf.stage", "--segment", str(i), str(cuts[i]), str(cuts[i + 1]), str(out), str(fps)],
                                cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=open(out / f"seg{i}.log", "w"))
    log(f"rendering {total} frames with {n} workers")
    procs = {i: launch(i) for i in range(n)}
    for attempt in (1, 2):
        failed = []
        for i, p in procs.items():
            try: p.wait(timeout=timeout)
            except subprocess.TimeoutExpired: p.kill(); p.wait()
            if p.returncode == 0 and (out / f"seg{i}.mp4").exists(): log(f"  segment {i + 1}/{n} done")
            else: failed.append(i)
        if not failed: break
        if attempt == 2:
            raise RuntimeError(f"render segments {failed} failed: " + (out / f"seg{failed[0]}.log").read_text(errors="replace")[-600:])
        log(f"  retrying segments {failed}")
        procs = {i: launch(i) for i in failed}
    for i in range(n): (out / f"seg{i}.log").unlink(missing_ok=True)
    (out / "render_spec.json").unlink(missing_ok=True)
    (out / "list.txt").write_text("".join(f"file 'seg{i}.mp4'\n" for i in range(n)))
    subprocess.run([FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(out / "list.txt"), "-c", "copy", str(out / "silent.mp4")], check=True)
    for i in range(n): (out / f"seg{i}.mp4").unlink()
    (out / "list.txt").unlink()
    return out / "silent.mp4"


if __name__ == "__main__":     # python -m pipeline.stage spec.json t1 t2 ...  -> contact sheet next to the spec
    import sys
    if sys.argv[1] == "--segment":                      # render worker (started by frames())
        k, a, z, o, fps = sys.argv[2:7]
        segment(int(k), int(a), int(z), json.loads((pathlib.Path(o) / "render_spec.json").read_text(encoding="utf8")), o, int(fps))
        sys.exit(0)
    sp = pathlib.Path(sys.argv[1]); spec = json.loads(sp.read_text(encoding="utf8"))
    ts = [float(x) for x in sys.argv[2:]] or [i * spec["duration"] / 12 for i in range(12)]
    stills(spec, ts, sp.parent / "stills", sheet=sp.parent / "sheet.jpg")
    print(sp.parent / "sheet.jpg")
