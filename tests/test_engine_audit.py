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
        if "narration" not in ep: continue          # 3D (quest3d) episodes have their own engine and audit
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


def test_end_screen_is_two_beats_and_subscribe_is_not_crowded():
    """Two-beat end screen (2026-12-14): the AI viewer flagged the QUEST COMPLETE screen as crowded on Daily Quest #6
    and #7 (stamp, XP bar, achievement, comment prompt and subscribe stacked at once). Beat 1 = stamp + XP filled;
    beat 2 (the spoken "subscribe") = the XP panel hands its spot to the subscribe button, above the comment prompt."""
    sp = fake_spec(newest_episode())
    o = sp["outro"]
    assert o.get("sub") is not None
    s, base = stage.serve()
    try:
        with pw_api.sync_playwright() as pw:
            b = launch(pw)
            pg = b.new_page(viewport={"width": 1080, "height": 1920})
            pg.route("**/favicon.ico", lambda r: r.fulfill(status=204, body=""))
            errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/engine/stage.html")
            pg.evaluate("window.ready.then(() => true)"); pg.evaluate("s => boot(s)", sp)
            beat1 = {x["name"] for x in pg.evaluate("t => boxes(t)", o["sub"] - .02)}
            swap = [pg.evaluate("t => boxes(t)", o["sub"] + i / 100) for i in range(0, 50, 2)]
            late = [pg.evaluate("t => boxes(t)", t) for t in (o["sub"] + .5, o["sub"] + 1.2, sp["duration"] - .5)]
            b.close()
    finally:
        s.shutdown()
    assert not errs, errs
    assert {"outro_q", "outro_xp"} <= beat1                          # the reward is shown first
    for bx in swap:                                                   # no crossfade: never XP text and the button at once
        names = {x["name"] for x in bx}
        assert not ({"outro_xp", "outro_stat"} & names and "sub_btn" in names), names
    for bx in late:
        names = [x["name"] for x in bx]
        assert "outro_xp" not in names and "outro_stat" not in names      # handed over
        sub = next(x for x in bx if x["name"] == "sub_btn"); cta = next(x for x in bx if x["name"] == "outro_cta")
        assert sub["y"] + sub["h"] < cta["y"]                            # the button sits above the comment prompt
        end = [x for x in bx if x["name"].startswith(("outro", "sub", "ach"))]
        for i, p in enumerate(end):
            for q in end[i + 1:]:
                if {p["name"], q["name"]} == {"outro_q", "outro_c"}: continue     # the tilted QUEST/COMPLETE stamp is one unit
                ov = min(p["x"] + p["w"], q["x"] + q["w"]) > max(p["x"], q["x"]) and min(p["y"] + p["h"], q["y"] + q["h"]) > max(p["y"], q["y"])
                assert not ov, (p, q)
