"""The engine's own layout audit at EVERY frame (30/s), not just the 6/s the daily run samples.
Text that pops in (achievement toast slide, QUEST COMPLETE stamp) was outside the safe area for 15-60 ms; whether a
6/s sample landed there was luck, and it held a Short (2026-12-13, Daily Quest #6). Needs Chromium; skipped without it.
Voice timings are estimated from word counts (no TTS needed)."""
import json, pathlib
import pytest
from dqf import core, make, spec as SP, stage

pw_api = pytest.importorskip("playwright.sync_api")


def fake_spec(ep):
    nar = ep["narration"]; order = ["hook", "quest", "form", "scan", "fact", "outro"]
    durs = {k: len(nar[k].split()) / 2.7 for k in order if nar.get(k)}
    timing, at = make.layout(ep, durs); ep["timing"] = timing
    words = []
    for k in order:
        if not nar.get(k): continue
        t = at[k]
        for w in nar[k].split(): words.append({"w": w, "t0": round(t, 3), "t1": round(t + .33, 3)}); t += 1 / 2.7
    return SP.build(ep, {"words": words, "duration": timing["duration"]})


def newest_episode():
    for d in sorted((core.ROOT / "episodes").glob("2*/episode.json"), reverse=True):
        ep = json.loads(d.read_text(encoding="utf8"))
        if (core.ROOT / "assets/sprites" / ep["exercise"] / ep.get("build", "lv99")).exists(): return ep
    pytest.skip("no episode with its sprite set in the checkout")


def launch(pw):
    for kw in ({}, {"executable_path": "/opt/pw-browsers/chromium"}):
        try: return pw.chromium.launch(args=["--force-color-profile=srgb", "--font-render-hinting=none", "--no-sandbox"], **kw)
        except Exception: continue
    pytest.skip("no Chromium for Playwright here")


def test_no_text_leaves_the_safe_area_at_any_frame():
    sp = fake_spec(newest_episode())
    s, base = stage.serve()
    try:
        with pw_api.sync_playwright() as pw:
            b = launch(pw)
            pg = b.new_page(viewport={"width": 1080, "height": 1920})
            pg.route("**/favicon.ico", lambda r: r.fulfill(status=204, body=""))
            errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/engine/stage.html")
            assert pg.evaluate("window.ready.then(() => typeof boot === 'function')")
            pg.evaluate("s => boot(s)", sp)
            frames = [i / 30 for i in range(1, int(sp["duration"] * 30))]
            pops = [sp["outro"]["t0"] + i / 500 for i in range(250)]          # 2 ms steps over the stamp and the toast
            if sp.get("achievement"): pops += [sp["achievement"]["t0"] + i / 500 for i in range(250)]
            bad = pg.evaluate("ts => audit(ts)", frames + pops)
            b.close()
    finally:
        s.shutdown()
    assert not errs, errs
    assert bad == [], bad[:5]
