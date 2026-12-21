"""Fast checks of the logic that decides whether a Short ships (no network, no rendering).
Run: .venv\\Scripts\\python -m pytest -q tests"""
import pytest
from dqf import make, spec, qa, writer, core


def ep(reps=10, rep=1.4):
    return {"quest": {"reps": reps, "rep_seconds": rep}}


def test_layout_fits_and_orders_events():
    d = {"hook": 2.5, "quest": 2.4, "form": 4.5, "scan": 2.2, "fact": 3.2, "outro": 2.6}
    t, at = make.layout(ep(), d, on_move=False)
    assert t["hook_end"] >= 1.5
    assert at["quest"] > t["hook_end"] and t["reps_start"] > at["quest"] + d["quest"]
    assert t["scan"][0] > at["form"] + d["form"] and t["fact"][0] > t["scan"][1]
    assert t["fact"][1] <= t["reps_start"] + 10 * t["rep"] + .06      # the lore card ends inside the reps
    assert 1.4 <= t["rep"] <= 1.65


def test_layout_flexes_tempo_then_refuses():
    long = {"hook": 2.5, "quest": 2.4, "form": 6.0, "scan": 2.5, "fact": 4.0, "outro": 2.6}
    t, _ = make.layout(ep(), long)
    assert t["rep"] > 1.4
    with pytest.raises(core.Hold):
        make.layout(ep(), {**long, "form": 12.0})


def test_captions_chunks_are_short_and_ordered():
    words = [{"w": w, "t0": i * .3, "t1": i * .3 + .25} for i, w in enumerate("Hands under your shoulders. Body in one straight line.".split())]
    cs = spec.captions(words, ["straight"])
    assert all(len(c["words"]) <= 4 for c in cs)
    assert all(a["t1"] <= b["t0"] + 1e-9 for a, b in zip(cs, cs[1:]))
    assert any(w["hl"] for c in cs for w in c["words"] if w["w"].lower().startswith("straight"))
    assert cs[0]["words"][-1]["w"] == "shoulders."                    # a sentence end closes a chunk


def test_wer_spells_numbers():
    assert qa.wer("Ten push-ups. Elbows at forty-five.", "10 push-ups. Elbows at 45.") == 0
    assert qa.wer("about two-thirds of your body weight", "about 2 thirds of your bodywork") > 0


def good_pack():
    return {"title": "LV.1 Chest → LV.99 Chest | Daily Quest #3", "hook_small": "NO GYM NEEDED", "hook_big": "10 PUSH-UPS",
            "quest_detail": "Any floor. Right now.", "quest_penalty": "Minus ten charisma next raid.",
            "narration_hook": "Can you hit ten clean push-ups?", "narration_quest": "Daily quest: ten push-ups.",
            "narration_form": "Hands under shoulders. Body straight. Elbows at forty-five.",
            "narration_scan": "Scan: chest and triceps do the work.", "narration_outro": "Quest complete. Comment done and subscribe for tomorrow.",
            "cta": "Comment DONE when you finish", "highlight": ["chest"], "description": "x", "tags": ["a"], "first_comment": "?"}


def test_writer_rules_pass_and_catch_claims():
    assert writer.check(good_pack(), None, None) == []
    bad = {**good_pack(), "title": "Melt your belly fat in 7 days with push-ups!!"}
    errs = writer.check(bad, None, None)
    assert any("banned" in e for e in errs)
    long = {**good_pack(), "narration_hook": "one two three four five six seven eight nine ten eleven"}
    assert any("narration_hook" in e for e in writer.check(long, None, None))


def test_looks_rotate_least_recently_used(monkeypatch):
    from dqf import main, looks
    monkeypatch.setattr(main, "LOOK_BUILD", {"tried": True})            # no paid build in tests
    monkeypatch.setattr(looks, "ready", lambda ex: ["headband", "shades", "chain"])
    hist = [{"look": "shades"}, {"look": "headband"}]
    assert main.pick_look(hist, "pushup")["id"] == "chain"                # never used beats used
    hist.append({"look": "chain"})
    assert main.pick_look(hist, "pushup")["id"] == "shades"               # then the oldest
    assert all(k in looks.catalog()["headband"] for k in ("wear", "lv1_gag", "lv99_vibe"))


def test_writer_mentions_the_look_and_keeps_rules():
    from dqf import looks
    L = {"id": "headband", **looks.catalog()["headband"]}
    assert "headband" in L["wear"] and writer.check(good_pack(), None, None) == []


def test_captions_srt_never_overlaps():
    from dqf import seo
    words = [{"w": "Keep", "t0": 6.0, "t1": 6.4}, {"w": "straight.", "t0": 6.5, "t1": 7.2}, {"w": "Tuck", "t0": 7.18, "t1": 7.5}]
    s = seo.srt(words)
    assert "00:00:07,170" in s and s.count("-->") == 2                 # first cue ends before the next starts


def test_search_phrases_drop_claims_and_wrong_audience(monkeypatch, tmp_path):
    """Routine themes seed 'bed workout', 'chair workout'...: their suggestions are full of fat-loss and seniors phrases.
    Those must never reach a writer (rwriter.check rejects fat/weight words anywhere, so copying one would hold the Short)."""
    from dqf import seo, rwriter
    sugg = {"bed workout": ["bed workout", "bed workout for belly fat", "bed workout to lose weight", "bed workout for seniors"],
            "chair workout": ["chair workout for seniors", "chair workout", "chair workout for pregnant women", "chair workout to tone arms"],
            "workout for gamers": ["workout for gamers", "bed workout", "slim legs workout"]}
    monkeypatch.setattr(seo, "suggest", lambda q: sugg.get(q, []))
    monkeypatch.setattr(rwriter, "KW", tmp_path / "kw.json")
    kw = rwriter.keywords("t", {"search_seeds": list(sugg)})
    assert kw[0] == "bed workout" and set(kw) == {"bed workout", "chair workout", "workout for gamers"}
    import re
    assert not any(re.search(r"\b(fat|belly fat|slim|weight loss|lose weight|tone up|burn)\b", k) for k in kw)   # rwriter.check's ban
    assert not any(seo.usable(p) for p in ["arm workout to burn calories", "flat stomach in bed", "workout over 50"])
    assert all(seo.usable(p) for p in ["push-ups for beginners", "posture exercises", "core workout at home", "2 minute workout"])
    # a stale cache written before the filter is cleaned on read
    core.save(rwriter.KW, {str(core.today()): {"routine:t": ["chair workout for seniors", "chair workout"]}})
    assert rwriter.keywords("t", {"search_seeds": []}) == ["chair workout"]


def test_writer_seo_rules():
    from dqf.sprites import exercises
    ex = exercises()["pushup"]
    kw = ["push-up form", "push-ups"]
    ok = {**good_pack(), "title": "Push-Up Form: LV.1 → LV.99 Chest", "search_phrase": "push-up form",
          "description": "Fix your push-up form in ten reps.\nmore"}
    assert writer.check(ok, ex, None, kw) == []
    assert any("search phrase" in e for e in writer.check({**ok, "description": "Ten reps.\npush-up form"}, ex, None, kw))
    assert any("name the exercise" in e for e in writer.check({**ok, "title": "LV.1 Chest → LV.99 Chest"}, ex, None, kw))
    assert any("cta" in e for e in writer.check({**ok, "cta": "Subscribe for more"}, ex, None, kw))


def test_title_carries_a_search_phrase():
    from dqf.sprites import exercises
    ex = exercises()["pushup"]
    kw = ["push-ups", "push-up challenge", "push ups a day transformation", "push-ups for beginners female",
          "push-ups push-ups", "push up mistakes in hindi", "push-up form", "how to do push-ups"]
    tp = writer.title_phrases(kw, ex)
    assert tp == ["push-up challenge", "push-up form", "how to do push-ups"]   # no bare name, too-long, audience or doubled
    assert writer.title_has_phrase("Pushups Challenge: LV.1 → LV.99", tp)
    assert writer.title_has_phrase("Push-Up Form Patch 1.04: Elbow Fix", tp)
    assert not writer.title_has_phrase("10 Push-Ups: Bronze Tier → Diamond Strength", tp)
    assert not writer.title_has_phrase("Push-Up Formation Guide", tp)
    ok = {**good_pack(), "title": "Push-Up Form: LV.1 → LV.99 Chest", "search_phrase": "push-up form",
          "description": "Fix your push-up form in ten reps.\nmore"}
    assert writer.check(ok, ex, None, kw) == []
    errs = writer.check({**ok, "title": "10 Push-Ups: Bronze → Diamond"}, ex, None, kw)
    assert len(errs) == 1 and errs[0].startswith(writer.TITLE_SOFT)            # soft: never blocks the day's Short
    assert writer.check({**ok, "title": "10 Push-Ups: Bronze → Diamond", "search_phrase": "push-ups", "description": "push-ups\nx"}, ex, None, ["push-ups", "push-up form tutorial for seniors"]) == []   # no usable phrase


def test_writer_ships_when_only_the_title_phrase_is_missing(monkeypatch, tmp_path):
    from dqf import core
    pack = {**good_pack(), "title": "10 Push-Ups: Bronze → Diamond", "search_phrase": "push-up form",
            "description": "Fix your push-up form in ten reps.\nmore"}
    calls = []
    monkeypatch.setattr(core, "ask", lambda *a, **k: (calls.append(a[1]) or dict(pack), None))
    monkeypatch.setattr(core, "ROOT", tmp_path); (tmp_path / "data").mkdir()
    (tmp_path / "data/facts.yml").write_text("{}", encoding="utf8")
    ep = writer.write("t", "pushup", "gamer", 3, keywords=["push-up form", "push-up challenge"])
    assert ep["title"] == pack["title"] and len(calls) == 3 and "push-up challenge" in calls[0]


def test_boss_name_is_stable_short_and_overridable():
    a = spec.boss_name({"id": "20261208-16-squat"})
    assert a == spec.boss_name({"id": "20261208-16-squat"}) and a in spec.BOSSES
    assert all(len(b) <= 14 for b in spec.BOSSES)
    assert spec.boss_name({"id": "x", "quest": {"boss": "Lag Lord"}}) == "LAG LORD"
    assert spec.boss_name({"id": "x", "quest": {"boss": "A" * 20}}) in spec.BOSSES     # too long for the HUD
    banned = ("FAT", "BELLY", "FLAB", "LOVE HANDLE")
    assert not any(w in b for b in spec.BOSSES for w in banned)


def test_boss_bar_shatters_on_the_last_rep():
    sp = {"hook": {"t1": 2.0}, "quest": {"t0": 2.05, "boss": "SOFA GOLEM"}, "reps": [[5, 6.4], [6.4, 7.8]],
          "scan": {"t0": 5.5}, "fact": None, "outro": {"t0": 7.85, "sub": 9.5}}
    c = make.cues(sp)
    assert [x["t"] for x in c if x["name"] == "shatter"] == [7.8]
    sp["quest"].pop("boss")
    assert not any(x["name"] == "shatter" for x in make.cues(sp))


def test_poll_votes_parse_tally_and_pick():
    import datetime as dt
    from dqf import poll, main
    opts = ["pushup", "squat"]
    assert poll.parse("A", opts) == "A" and poll.parse("b!!", opts) == "B" and poll.parse("Option A", opts) == "A"
    assert poll.parse("SQUATS all day", opts) == "B" and poll.parse("push-ups", opts) == "A"
    assert poll.parse("a great workout", opts) is None and poll.parse("push-ups and squats", opts) is None
    c = [("u1", "A"), ("u2", "b"), ("u1", "B"), ("u3", "squat"), ("me", "A"), ("u4", "nice")]
    counts = poll.tally(c, opts, own_channel="me")
    assert counts == {"A": 0, "B": 3}                                  # one vote per viewer, newest wins; own comments ignored
    assert poll.winner(counts, opts) == "squat" and poll.winner({"A": 1, "B": 1}, opts) is None
    text = poll.comment("Which boss do you fight next?", opts)
    assert "A) Push-Ups" in text and "B) Squats" in text and len(text) <= 500
    hist = [{"status": "scheduled", "exercise": "pushup", "video": "v1", "poll": opts},
            {"status": "scheduled", "exercise": "squat", "video": "v2", "poll": opts}]
    assert poll.options(hist, ["pushup", "squat"], "squat") == ["pushup", "squat"]
    now = dt.datetime(2026, 12, 9, 9, tzinfo=dt.timezone.utc)
    hist.append({"status": "commented", "video": "v1", "at": "2026-12-08T14:00:00+00:00"})
    assert poll.pending(hist, now) is None                             # the comment has not been up 20 h yet
    hist[-1]["at"] = "2026-12-08T09:00:00+00:00"
    assert poll.pending(hist, now)["video"] == "v1"                    # v2 is newer but not public/commented yet
    hist.append({"status": "poll", "video": "v1", "winner": "squat"})
    assert poll.pending(hist, now) is None
    assert poll.forced(hist, ["pushup", "squat"]) == ("squat", "v1")
    assert main.pick(hist, ["pushup", "squat"], "squat")[0] == "squat"
    hist.append({"status": "made", "exercise": "squat", "voted_by": "v1"})
    assert poll.forced(hist, ["pushup", "squat"]) == (None, None)      # a vote is used once


def test_tight_pacing_keeps_short_short_and_subscribe_tap_before_loop():
    # real Kokoro lengths of the 2026-12-07 push-up lines (hook 7 words, form trimmed to ~13 words)
    d = {"hook": 1.9, "quest": 2.36, "form": 4.3, "scan": 2.61, "fact": 4.13, "outro": 4.21}
    t, at = make.layout(ep(), d, on_move=False)
    assert t["hook_end"] <= 2.1                       # the hook line lands inside ~2 s
    assert t["duration"] <= 25.0                      # was 27.1 s with the same lines before tight pacing
    assert t["rep"] == 1.4                            # the trimmed lines fit at the natural tempo
    words = [{"w": "subscribe", "t0": at["outro"] + 2.3, "t1": at["outro"] + 2.9}]
    sp = {"duration": t["duration"]}
    o = {"t0": at["outro"] - .1}
    sub = min(max(words[0]["t0"] - .1, o["t0"] + 1.0), sp["duration"] - 1.7)
    assert sub + .8 + .4 <= t["duration"] - .45       # tap + bell finish before the loop dissolve
    assert writer.HOOK_WORDS == 7 and writer.FORM_WORDS == 13
    long_form = {**good_pack(), "narration_form": "one two three four five six seven eight nine ten eleven twelve thirteen fourteen"}
    assert any("narration_form" in e for e in writer.check(long_form, None, None))


def test_series_numbers_must_be_the_real_quest_number():
    assert writer.series_numbers("Log your Day One reps. Daily Quest #12, day 3") == [1, 12, 3]
    assert writer.series_numbers("Daily quest: ten push-ups. Daily quest ten push-ups. Quest complete.") == []
    assert writer.series_numbers("Ten push-ups a day keeps the lag away") == []
    p = {**good_pack(), "title": "LV.1 Chest → LV.99 Chest Push-Ups", "description": "Take on this push-up challenge to log your Day One reps."}
    assert any("Daily Quest #2" in e for e in writer.check(p, None, None, number=2))
    assert writer.check(p, None, None, number=1) == []
    assert any("Daily Quest #2" in e for e in writer.check(good_pack(), None, None, number=2))   # title says #3
    assert writer.check(good_pack(), None, None, number=3) == []


def test_series_line_goes_after_the_search_phrase_line():
    d = writer.with_series("Ten push-ups a day, gamer style.\nStop if anything hurts.\n#shorts", 2)
    lines = d.split("\n")
    assert lines[0] == "Ten push-ups a day, gamer style."                 # the search phrase stays on line 1
    assert lines[1] == "Daily Quest #2: a new quest every day. Subscribe so you don't miss #3."
    assert lines[2:] == ["Stop if anything hurts.", "#shorts"]
    assert not any(__import__("re").search(b, d.lower()) for b in qa.BANNED)
    assert writer.with_series("x", None) == "x"


def test_thumbnail_progress_is_a_rep_goal_and_body_promises_are_banned():
    import re
    from dqf.sprites import exercises
    from dqf.qa import BANNED
    P = exercises()["pushup"]["progress"]
    assert P["goal"] > P["start"] > 0 and P["days"] >= 21 and P["minutes"] <= 5
    hit = lambda s: any(re.search(b, s.lower()) for b in BANNED)
    assert hit("After 5 days your chest gets bigger") and hit("in 2 weeks you'll be ripped")
    assert not hit(f"Day {P['days']} goal: {P['goal']} reps") and not hit("Daily Quest #4: ten push-ups")


def test_final_rep_pop_is_not_cut_by_the_outro():
    assert spec.FINAL_POP >= .45                    # repPop shows a number for 0.7 s; the outro hides it at outro.t0


def test_hook_gate_rejects_filler_and_fake_stats():
    bad = ["Time to start your daily challenge.", "Let's do ten push-ups.", "Welcome back, are you ready?",
           "Today you grind ten push-ups.", "Ten push-ups a day. Watch this.", "Most people can't do ten.",
           "90% of gamers fail this. Can you?"]
    good = ["Can you hit ten without dropping your hips?", "Your elbows are flaring. Fix it.",
            "Your chest is stuck at LV.1. Grind it.", "Ten push-ups. Can you finish?"]
    for h in bad: assert writer.hook_errors(h), h
    for h in good: assert writer.hook_errors(h) == [], h
    assert any("filler" in e for e in writer.check({**good_pack(), "narration_hook": bad[0]}, None, None))


def test_patch_angle_uses_the_real_version_and_names_the_exercise():
    assert writer.patch_version(4) == "1.04" and writer.patch_version(12) == "1.12"
    assert writer.patch_versions("Push-Up Patch 1.04: Elbow Hitbox Fix. Patch notes v2.1") == ["1.04", "2.1"]
    assert writer.patch_versions("Patch your form") == []
    for a, text in writer.ANGLES.items():                      # every angle formats cleanly into the prompt
        assert "{" not in text.format(v="1.04"), a
    assert "1.04" in writer.ANGLES["patch"].format(v=writer.patch_version(4))
    ok = {**good_pack(), "title": "Push-Up Patch 1.04: Elbow Hitbox Fix"}
    assert writer.check(ok, None, None, number=4, angle="patch") == []
    wrong = {**ok, "title": "Push-Up Patch 2.0: Elbow Hitbox Fix"}
    assert any("patch version is 1.04" in e for e in writer.check(wrong, None, None, number=4, angle="patch"))
    assert any("patch notes" in e for e in writer.check(good_pack(), None, None, number=3, angle="patch"))
    assert writer.check(good_pack(), None, None, number=3, angle="gamer") == []
    assert "patch" in __import__("dqf.learn", fromlist=["x"]).ANGLES          # the learner samples it too


def test_achievement_toast_is_honest_and_pops_after_the_boss_bar():
    a = spec.achievement({"id": "x", "number": 4, "quest": {"reps": 10, "short": "PUSH-UPS", "boss": "Sofa Golem"}})
    assert a == {"title": "SOFA GOLEM SLAYER", "sub": "Daily Quest #4 cleared"}       # the real quest number
    assert all(len(spec.achievement({"id": "x", "number": 1, "quest": {"boss": b}})["title"]) <= 21 for b in spec.BOSSES)
    assert "10/10 Push-Ups cleared" == spec.achievement({"id": "y", "quest": {"reps": 10, "short": "PUSH-UPS"}})["sub"]
    allt = " ".join(" ".join(spec.achievement({"id": "z", "number": 2, "quest": {"boss": b}}).values()) for b in spec.BOSSES).lower()
    assert not any(__import__("re").search(b, allt) for b in qa.BANNED)
    assert spec.ACH_DELAY >= 1.0          # the tracker (boss bar) is gone by outro.t0 + 1.0, same spot on screen
    sp = {"hook": {"t1": 2.0}, "quest": {"t0": 2.05, "boss": "SOFA GOLEM"}, "reps": [[5, 6.4]], "scan": {"t0": 5.5},
          "fact": None, "outro": {"t0": 6.9, "sub": 8.5}, "achievement": {"t0": 7.95, "title": "SOFA GOLEM SLAYER", "sub": ""}}
    assert [x["t"] for x in make.cues(sp) if x["name"] == "achieve"] == [7.95]
    from dqf import sound
    assert len(sound.achieve()) > 0


def test_kinetic_hook_punches_in_and_charges_into_the_quest():
    assert 0 < spec.HOOK_IMPACT <= .15                      # motion + boom within the first frames, frame 0 stays the thumbnail
    sp = {"hook": {"t1": 2.0, "impact": spec.HOOK_IMPACT}, "quest": {"t0": 2.05, "boss": None}, "reps": [[3, 4.4]],
          "scan": {"t0": 5.5}, "fact": None, "outro": {"t0": 6.9}}
    c = {x["name"]: x for x in make.cues(sp)}
    assert c["impact"]["t"] == spec.HOOK_IMPACT
    r = c["riser"]; assert r["t"] > c["impact"]["t"] and r["t"] + r["d"] <= sp["hook"]["t1"] - .1   # peaks into the whoosh
    no = make.cues({**sp, "hook": {"t1": 2.0}})               # old specs (no impact) keep their old sound
    assert not any(x["name"] in ("impact", "riser") for x in no)
    from dqf import sound
    import numpy as np
    for x in (sound.impact(), sound.riser(r["d"])):
        assert len(x) > 0 and np.isfinite(x).all() and np.abs(x).max() <= .95
    q = sound.riser(1.0); n = len(q)
    assert np.abs(q[: n // 4]).mean() < np.abs(q[-n // 4:]).mean()    # it rises


def test_debuff_angle_puts_a_habit_debuff_on_the_headline_and_never_shames_bodies():
    assert "debuff" in writer.ANGLES and "debuff" in __import__("dqf.learn", fromlist=["x"]).ANGLES
    assert "{" not in writer.ANGLES["debuff"].format(v="1.05")
    ok = {**good_pack(), "title": "10 Push-Ups to Cleanse the Desk Hunch Debuff", "hook_small": "DEBUFF: DESK HUNCH",
          "hook_big": "CLEANSE IT", "narration_hook": "Desk Hunch debuff active. Cleanse it?"}
    assert writer.check(ok, None, None, number=5, angle="debuff") == []
    errs = writer.check(good_pack(), None, None, number=3, angle="debuff")       # no debuff on headline or in the hook
    assert any("headline" in e for e in errs) and any("narration_hook" in e for e in errs)
    assert writer.check(good_pack(), None, None, number=3, angle="gamer") == []
    for word in ("Belly Debuff", "Flabby Arms Debuff", "Skinny Arms"):            # body parts/types are never the problem
        bad = {**ok, "hook_small": word.upper()[:22]}
        assert any("body parts" in e for e in writer.check(bad, None, None, number=5, angle="gamer")), word
    assert not writer.BODY_SHAME.search("Gutsy grind. Desk Hunch debuff cleansed. No chance you skip it?")


def test_quest_on_the_move_starts_reps_right_after_the_hook():
    # real Kokoro lengths of the 2026-12-07 push-up lines
    d = {"hook": 1.9, "quest": 2.36, "form": 4.3, "scan": 2.61, "fact": 4.13, "outro": 4.21}
    old, _ = make.layout(ep(), d, on_move=False)
    t, at = make.layout(ep(), d)
    assert t["quest_on_move"] and not old["quest_on_move"]
    assert t["reps_start"] - t["hook_end"] <= 1.05            # the static quest card is gone in ~1 s
    assert t["reps_start"] < at["quest"] + d["quest"]          # the quest line is spoken over the first reps
    assert at["form"] >= at["quest"] + d["quest"]              # ... and never under the form cue
    assert t["scan"][0] > at["form"] + d["form"] and t["fact"][1] <= t["reps_start"] + 10 * t["rep"] + .06
    assert t["duration"] < old["duration"] and 1.4 <= t["rep"] <= 1.65
    # quest card on screen: reps_start - .1 - (hook_end + .05), as built in dqf.spec
    assert t["reps_start"] - .1 - (t["hook_end"] + .05) <= .9
    # lines too long to also carry the quest line inside the reps: falls back to the old layout instead of holding
    long = {**d, "form": 6.0, "fact": 5.0}
    t2, at2 = make.layout(ep(), long)
    assert not t2["quest_on_move"] and t2["reps_start"] > at2["quest"] + long["quest"]


def test_mains_parse_tally_and_shoutout():
    import datetime as dt
    from dqf import mains
    assert mains.parse("Valorant") == "Valorant" and mains.parse("elden ring for life") == "Elden Ring"
    assert mains.parse("CS2 obviously") == "Counter-Strike" and mains.parse("bg3!!") == "Baldur's Gate 3"
    assert mains.parse("valorant and fortnite") is None                     # two games = not counted
    assert mains.parse("wow nice form lol") is None and mains.parse("I trust the process") is None
    assert mains.parse("<script>alert(1)</script>") is None                 # only listed games ever count
    c = [("u1", "Fortnite"), ("u2", "valorant"), ("u1", "actually Valorant"), ("me", "Minecraft"), ("u3", "done!")]
    counts = mains.tally(c, own_channel="me")
    assert counts == {"Valorant": 2}                                         # one per viewer, newest wins, own ignored
    assert mains.top(counts) == ["Valorant"] and mains.top({}) == []
    assert mains.top({"Minecraft": 1, "Roblox": 1}) == ["Minecraft", "Roblox"]
    line = mains.shoutout_line(["Minecraft", "Roblox"], 6)
    assert line == "Shout-out to the Minecraft and Roblox mains, the most-named main in Daily Quest #6's comments!"
    assert mains.shoutout_line([], 6) == ""
    desc = "Push-up form for beginners.\nDaily Quest #7: a new quest every day.\nStop if anything hurts.\n#shorts"
    out = mains.with_shoutout(desc, line).split("\n")
    assert out[0].startswith("Push-up form") and out[1].startswith("Daily Quest #7") and out[2] == line
    assert mains.with_shoutout(desc, "") == desc
    now = dt.datetime(2026, 12, 14, 12, tzinfo=dt.timezone.utc)
    hist = [{"status": "scheduled", "video": "old", "number": 5},                       # asked no mains question
            {"status": "scheduled", "video": "v6", "number": 6, "mains": True},
            {"status": "commented", "video": "v6", "at": "2026-12-14T02:00:00+00:00"}]
    assert mains.pending(hist, now) is None                                  # up only 10 h
    hist[-1]["at"] = "2026-12-13T02:00:00+00:00"
    assert mains.pending(hist, now)["video"] == "v6"
    hist.append({"status": "mains", "video": "v6", "number": 6, "top": ["Valorant"]})
    assert mains.pending(hist, now) is None and mains.unused(hist)["video"] == "v6"
    hist.append({"status": "scheduled", "video": "v7", "shouted_for": "v6"})
    assert mains.unused(hist) is None                                        # a shout-out is used once
    assert mains.unused([{"status": "mains", "video": "v8", "top": []}]) is None


def test_youtube_comments_include_replies(monkeypatch):
    from dqf import youtube as YT

    class R:
        def __init__(self, j): self.j = j
        def json(self): return self.j
    snip = lambda a, t, at: {"snippet": {"authorChannelId": {"value": a}, "textOriginal": t, "publishedAt": at}}
    def call(method, url, params=None, **kw):
        if url.endswith("/commentThreads"):
            return R({"items": [{"id": "t1", "snippet": {"totalReplyCount": 1, "topLevelComment": snip("me", "What's your main?", "2026-12-13T16:00:00Z")},
                                 "replies": {"comments": [snip("u1", "Valorant", "2026-12-13T18:00:00Z")]}},
                                {"id": "t2", "snippet": {"totalReplyCount": 2, "topLevelComment": snip("u2", "done", "2026-12-13T17:00:00Z")},
                                 "replies": {"comments": [snip("u3", "a", "2026-12-13T19:00:00Z")]}}]})
        assert params["parentId"] == "t2"
        return R({"items": [snip("u3", "a", "2026-12-13T19:00:00Z"), snip("u4", "b", "2026-12-13T20:00:00Z")]})
    monkeypatch.setattr(YT, "call", call)
    assert YT.comments("v") == [("me", "What's your main?"), ("u2", "done"), ("u1", "Valorant"), ("u3", "a"), ("u4", "b")]


def test_second_chance_after_an_ai_viewer_hold(monkeypatch, tmp_path):
    from dqf import main, looks
    chk = lambda name, ok: {"name": name, "ok": ok, "block": True, "detail": "x"}
    viewer_only = {"checks": [chk("30 fps", True), chk("AI viewer: overall >= 75, correct form, no bad glitches", False)]}
    tech_too = {"checks": [chk("30 fps", False), chk("AI viewer: overall >= 75, correct form, no bad glitches", False)]}
    assert main.only_viewer_failed(viewer_only) and not main.only_viewer_failed(tech_too)
    assert not main.only_viewer_failed({"checks": [chk("30 fps", True)]})
    ready = ["shades", "backwards_cap", "towel"]
    hist = [{"status": "scheduled", "look": "shades"}, {"status": "scheduled", "look": "backwards_cap"},
            {"status": "held", "look": "chain"}]
    ep = {"look": "towel", "title": "Push-Up Form Patch 1.06", "hook": {}, "narration": {"hook": "Fix your elbows."}}
    assert main.second_chance_look(hist, ep, ready) == "backwards_cap"      # newest look the viewer already passed
    assert main.second_chance_look([], ep, ready) is None                   # nothing shipped: the plain base set
    named = {**ep, "title": "Gym Towel Push-Ups for Beginners"}
    assert main.look_named(named) and main.second_chance_look(hist, named, ready) == "same"   # the words name it
    assert not main.look_named({**ep, "narration": {"hook": "Push past the capacity."}})     # whole words only
    assert main.second_chance_look([], {"title": "x"}, ready) == "same"     # base set held, nothing else shipped
    # the retry only runs when the viewer alone failed, and swaps the look before re-rendering
    d = tmp_path / "episodes" / "e1"; d.mkdir(parents=True)
    core.save(d / "episode.json", {**ep, "exercise": "pushup", "build": "lv99-towel"})
    cat = looks.catalog()
    monkeypatch.setattr(core, "ROOT", tmp_path)
    monkeypatch.setattr(looks, "catalog", lambda: cat)
    monkeypatch.setattr(looks, "ready", lambda ex: ready)
    built = []
    monkeypatch.setattr(main.make, "build", lambda i: built.append(i))
    monkeypatch.setattr(main.qa, "run", lambda i: {"passed": True, "checks": []})
    assert main.second_chance("e1", tech_too, hist) is tech_too and built == []
    assert main.second_chance("e1", viewer_only, hist)["passed"] and built == ["e1"]
    e = core.load(d / "episode.json")
    assert e["look"] == "backwards_cap" and e["build"] == "lv99-backwards_cap" and e["second_chance"]["from_look"] == "towel"


def test_late_cron_run_fills_today_and_tomorrow():
    import datetime as dt
    from dqf import main
    late = dt.datetime(2026, 12, 10, 0, 13, tzinfo=dt.timezone.utc)          # the 9 Dec 09:23 job, 15 h late
    got = [s.strftime("%m-%d %H") for s in main.open_slots(set(), now=late)]
    assert got == ["12-10 16", "12-11 16"]
    on_time = dt.datetime(2026, 12, 10, 9, 23, tzinfo=dt.timezone.utc)
    assert [s.strftime("%m-%d") for s in main.open_slots({"2026-12-10T16:00:00Z"}, now=on_time)] == ["12-11"]
    too_late = dt.datetime(2026, 12, 10, 15, 30, tzinfo=dt.timezone.utc)      # no time left to make today's
    assert [s.strftime("%m-%d") for s in main.open_slots(set(), now=too_late)] == ["12-11"]


def test_hook_experiment_assigns_a_pattern_and_checks_it(monkeypatch, tmp_path):
    from dqf import core
    assert set(writer.HOOKS) >= {"question", "mistake", "open_loop", "stake", "dare"}
    for h in writer.HOOKS.values():                         # the examples themselves pass the hook gate
        ex = h.split('("')[1].split('")')[0].replace("\\'", "'")
        assert writer.hook_errors(ex) == [], ex
    statement = {**good_pack(), "narration_hook": "Your elbows are flaring. Fix it."}
    assert writer.check(statement, None, None, hook="mistake") == []
    assert any("question" in e for e in writer.check(statement, None, None, hook="question"))
    calls = []
    monkeypatch.setattr(core, "ask", lambda *a, **k: (calls.append(a[1]) or dict(good_pack(), title="10 Push-Ups: LV.1 to LV.99 Grind"), None))
    monkeypatch.setattr(core, "ROOT", tmp_path); (tmp_path / "data").mkdir()
    (tmp_path / "data/facts.yml").write_text("{}", encoding="utf8")
    ep = writer.write("t", "pushup", "gamer", 3, hook="dare")
    assert ep["hook_pattern"] == "dare" and writer.HOOKS["dare"] in calls[0] and len(calls) == 1


def test_choose_hook_explores_then_exploits(monkeypatch, tmp_path):
    import random
    from dqf import learn, core
    monkeypatch.setattr(learn, "METRICS", tmp_path / "m.json")
    hooks = list(writer.HOOKS)
    picks = {learn.choose_hook([], random.Random(i)) for i in range(60)}
    assert picks == set(hooks)                              # nothing scored yet: every pattern gets tried
    m = {f"v{i}": {"hook": h, "engaged": (.6 if h == "question" else .2)} for i, h in enumerate(hooks * 4)}
    core.save(learn.METRICS, m)
    won = sum(learn.choose_hook([], random.Random(i)) == "question" for i in range(200))
    assert won > 150                                        # the pattern that keeps feed viewers wins most draws
    hist = [{"status": "made", "hook": "question"}]
    assert sum(learn.choose_hook(hist, random.Random(i)) == "question" for i in range(200)) > 100   # still wins clearly
    assert any("question" in l and "0.6" in l for l in learn.hook_table())


def test_debuff_hook_names_the_debuff_and_speaks_to_the_viewer():
    # 2026-12-13: the debuff Short was held after two hooks like "Desk Hunch debuff detected." (no you/your, no question)
    assert "your desk hunch debuff" in writer.ANGLES["debuff"].lower()
    p = {**good_pack(), "title": "10 Push-Ups to Cleanse the Desk Hunch Debuff", "hook_small": "DEBUFF: DESK HUNCH", "hook_big": "CLEANSE IT"}
    assert any("speak to the viewer" in e for e in writer.check({**p, "narration_hook": "Desk Hunch debuff detected."}, None, None, angle="debuff"))
    assert writer.check({**p, "narration_hook": "Your Desk Hunch debuff is active."}, None, None, angle="debuff") == []


def test_library_grows_to_the_target_once_a_day(monkeypatch, tmp_path):
    from dqf import main, core
    monkeypatch.setitem(core.CFG, "library_target", 2)
    assert main.next_library(["pushup"], {}, "2026-12-13") == "squat"
    assert main.next_library(["pushup", "squat"], {}, "2026-12-13") is None          # target reached
    assert main.next_library(["pushup"], {"squat": {"tries": 1, "last": "2026-12-13"}}, "2026-12-13") is None   # once a day
    assert main.next_library(["pushup"], {"squat": {"tries": 3, "last": "2026-12-10"}}, "2026-12-13") == "wall_angel"  # gave up: next one
    # a failed build is recorded and never raises (the day's Shorts are already made)
    monkeypatch.setattr(main, "LIBRARY_STATE", tmp_path / "library.json")
    monkeypatch.setattr(core, "day_spent", lambda: 0); monkeypatch.setitem(core.spent, "usd", 0)
    from dqf import library
    monkeypatch.setattr(library, "build", lambda ex: (_ for _ in ()).throw(core.Hold("library QA failed")))
    assert main.grow_library([], ["pushup"]) == "squat"
    st = core.load(main.LIBRARY_STATE, {})
    assert st["squat"]["tries"] == 1 and st["squat"]["ok"] is False and "QA" in st["squat"]["error"]
    assert main.grow_library([], ["pushup"]) is None                                 # not again today
    monkeypatch.setitem(core.spent, "usd", core.CFG["max_usd_per_run"] - 1)           # no budget room: waits
    monkeypatch.setattr(main, "LIBRARY_STATE", tmp_path / "l2.json")
    assert main.grow_library([], ["pushup"]) is None and not (tmp_path / "l2.json").exists()


def test_snap_outro_is_short_but_leaves_room_for_the_subscribe_tap():
    # real Kokoro lengths of the 2026-12-07 lines; outro 4.21 s = the old 11-word line, 2.3 s = "Quest complete. Subscribe for tomorrow's quest."
    d = {"hook": 1.9, "quest": 2.36, "form": 4.3, "scan": 2.61, "fact": 4.13, "outro": 4.21}
    old, _ = make.layout(ep(), d)
    t, _ = make.layout(ep(), {**d, "outro": 2.3})
    stamp = t["reps_start"] + 10 * t["rep"] + spec.FINAL_POP
    assert old["duration"] - t["duration"] >= 1.5                     # ~1.5-2 s less still end screen
    assert t["duration"] - stamp >= make.OUTRO_MIN - .01               # stamp, toast, tap + bell still fit
    tiny, _ = make.layout(ep(), {**d, "outro": .9})                     # even a very short line keeps the floor
    assert tiny["duration"] - (tiny["reps_start"] + 10 * tiny["rep"] + spec.FINAL_POP) >= make.OUTRO_MIN - .01
    # the subscribe button rule in dqf.spec (sub >= stamp + 1.0 and <= duration - 1.7) is satisfiable
    assert stamp + 1.0 <= t["duration"] - 1.7
    long = {**good_pack(), "narration_outro": "Quest complete. Comment done and subscribe for tomorrow's quest."}
    assert any("narration_outro" in e for e in writer.check(long, None, None))
    snap = {**good_pack(), "narration_outro": "Quest complete. Subscribe for tomorrow's quest."}
    assert writer.check(snap, None, None) == []


def test_series_playlist_adds_public_shorts_once_in_quest_order(monkeypatch, tmp_path):
    import datetime as dt
    from dqf import main, youtube as YT
    now = dt.datetime.now(dt.timezone.utc)
    iso = lambda h: (now + dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
    hist = [{"status": "scheduled", "video": "v2", "publish_at": iso(-24), "number": 2},
            {"status": "scheduled", "video": "v1", "publish_at": iso(-48), "number": 1},
            {"status": "scheduled", "video": "v3", "publish_at": iso(5), "number": 3},        # still private: not yet
            {"status": "held", "id": "x"}, {"status": "commented", "video": "v1"}]
    assert [e["video"] for e in main.series_todo(hist, now)] == ["v1", "v2"]             # oldest quest first
    monkeypatch.setattr(main, "H", tmp_path / "history.jsonl")
    made, added = [], []
    monkeypatch.setattr(YT, "series_playlist", lambda t, d="": made.append(t) or "PL1")
    def add(pid, vid):
        if vid == "v2" and "fail" not in added: added.append("fail"); raise RuntimeError("YouTube 500")
        added.append((pid, vid))
    monkeypatch.setattr(YT, "add_to_playlist", add)
    main.add_to_series(hist)                     # v1 added, v2 fails this time (logged, run goes on)
    assert added == [("PL1", "v1"), "fail"] and made
    main.add_to_series(hist)                     # next day: only v2 is retried, v1 is never added twice
    assert added[-1] == ("PL1", "v2") and added.count(("PL1", "v1")) == 1
    assert main.series_todo(hist, now) == []
    made.clear(); main.add_to_series(hist); assert not made     # nothing to do: no API call at all


def test_series_playlist_is_found_by_title_before_creating(monkeypatch):
    from dqf import youtube as YT
    calls = []
    class R:
        def __init__(s, j): s.j = j
        def json(s): return s.j
    def call(method, url, **kw):
        calls.append((method, url.rsplit("/", 1)[1]))
        if method == "GET": return R({"items": [{"id": "PLx", "snippet": {"title": "Other"}}, {"id": "PLs", "snippet": {"title": "Series"}}]})
        return R({"id": "PLnew"})
    monkeypatch.setattr(YT, "call", call)
    assert YT.series_playlist("Series") == "PLs" and calls == [("GET", "playlists")]
    assert YT.series_playlist("New one") == "PLnew" and calls[-1] == ("POST", "playlists")


def test_insights_scenes_from_qa_marks_routine_and_time_windows():
    from dqf import insights as I
    single = {"duration": 24.83, "hook": {"t1": 2.65}, "quest": {"t0": 2.7, "t1": 5.26}, "reps": [[5.36, 6.8]] * 10,
              "scan": {"t0": 11.12, "t1": 14.97}, "fact": {"t0": 15.12, "t1": 19.95}, "outro": {"t0": 20.05}}
    m = I.scene_marks(single)
    assert [n for n, _ in m["marks"]] == ["hook", "quest", "form", "scan", "fact", "reps", "outro"]
    routine = {"format": "routine", "duration": 18.4, "moves": [{"t0": 2.1}, {"t0": 6.0}, {"t0": 10.2}], "finale": {"t0": 14.5}}
    r = I.scene_marks(routine)
    assert [n for n, _ in r["marks"]] == ["hook", "move1", "move2", "move3", "finale"]
    sc = I._scenes({}, {"scenes": r})                          # QA-saved marks come first
    assert sc[0] == ("hook", 0) and sc[-1] == ("finale", round(14.5 / 18.4, 3))
    # a routine episode's own timing has no reps_start: must not crash, falls back to time windows over its duration
    ep = {"id": "x", "timing": {"duration": 18.4, "moves": [[2.1, 6.0]], "finale": 14.5}}
    assert [n for n, _ in I._scenes(ep)][:2] == ["0-1.5 s", "1.5-3 s"]
    # older Shorts: only the QA probe knows the length
    qa = {"checks": [{"name": "duration", "detail": "25.77s vs 25.78"}]}
    w = I._scenes({}, qa)
    assert w[1] == ("1.5-3 s", round(1.5 / 25.77, 3)) and w[-1][0] == "20 s-end"
    rows = [{"elapsedVideoTimeRatio": f / 100, "audienceWatchRatio": 1 - f / 100, "relativeRetentionPerformance": .4} for f in range(0, 101)]
    by = I.by_scene(rows, w)
    assert by[0]["scene"] == "0-1.5 s" and by[0]["lost"] > 0
    assert I.watch_at(rows, 3 / 25.77) == round(1 - .12, 3)
    row = I._row({"title": "T", "views": 85, "engaged_ratio": .247, "avg_pct": 48.2, "kept_3s": .61, "search_share": .25,
                  "seconds": 25.77, "retention": by, "subs": 0})
    assert "61%" in row and "25%" in row and "(-" in row and row.count("|") == 13


def test_insights_comments_count_viewers_only(monkeypatch):
    """Our own pinned first comment made every Short look like it had a viewer comment (1/7 views = 142.9/1k)."""
    from dqf import insights as I
    assert I.viewer_comments([("me", "What's your main?")], "me") == (0, 0)
    assert I.viewer_comments([("me", "q"), ("u1", "Valorant"), ("u1", "also LoL"), ("u2", "A"), ("me", "gg")], "me") == (3, 2)
    assert I.viewer_comments(None, "me", posted=1, public_count=1) == (0, None)      # comments unreadable: public count - ours
    assert I.viewer_comments(None, None, posted=1, public_count=4) == (3, None)
    assert I.viewer_comments(None, None, public_count=None) == (None, None)
    hist = [{"status": "scheduled", "id": "nope", "video": "v1", "publish_at": "2026-12-01T16:00:00Z", "title": "T"},
            {"status": "commented", "video": "v1"},
            {"status": "scheduled", "id": "nope2", "video": "v2", "publish_at": "2026-12-02T16:00:00Z", "title": "U"},
            {"status": "commented", "video": "v2"}]
    monkeypatch.setattr(I.YT, "stats", lambda ids: {"v1": {"viewCount": 100, "commentCount": 1}, "v2": {"viewCount": 50, "commentCount": 3}})
    monkeypatch.setattr(I.YT, "analytics", lambda ids, start: {})
    monkeypatch.setattr(I, "_report", lambda *a, **kw: [])
    monkeypatch.setattr(I.YT, "my_channel", lambda: ("me", "Daily Quest Fit"))
    def comments(vid, pages=5):
        if vid == "v2": raise RuntimeError("403")
        return [("me", "What's your main?")]
    monkeypatch.setattr(I.YT, "comments", comments)
    monkeypatch.setattr(I, "_curve", lambda *a: None)
    r = {x["video"]: x for x in I.ours(hist)}
    assert r["v1"]["comments_per_1k"] == 0 and r["v1"]["commenters"] == 0
    assert r["v2"]["viewer_comments"] == 2 and r["v2"]["comments_per_1k"] == 40.0     # fallback: 3 public - 1 ours


def test_learner_ignores_our_own_first_comment(monkeypatch, tmp_path):
    from dqf import learn as L
    monkeypatch.setattr(L, "METRICS", tmp_path / "m.json")
    hist = [{"status": "scheduled", "id": "a", "video": "v1", "publish_at": "2026-12-01T16:00:00Z", "angle": "gamer"},
            {"status": "commented", "video": "v1"}]
    import dqf.youtube as YT
    monkeypatch.setattr(YT, "stats", lambda ids: {"v1": {"viewCount": 7, "likeCount": 0, "commentCount": 1}})
    monkeypatch.setattr(YT, "analytics", lambda ids, start: {})
    m = L.update(hist)
    assert m["v1"]["comments"] == 0


def test_search_terms_that_found_us_go_first(monkeypatch):
    """Real terms 2026-12-16: the top one was a video GAME search (wrong intent); only workout searches for the
    exercise with 2+ views are put in front of the writer's search phrases."""
    from dqf import insights as I, seo
    seen = {}
    def report(params):
        seen.update(params)
        return [{"insightTrafficSourceDetail": "Gods of Pushups  gameplay", "views": 15}, {"insightTrafficSourceDetail": "cocomelon", "views": 4},
                {"insightTrafficSourceDetail": "10 push ups", "views": 2}, {"insightTrafficSourceDetail": "how to increase your push ups", "views": 2},
                {"insightTrafficSourceDetail": "diy push up board build", "views": 2}, {"insightTrafficSourceDetail": "push up asmr", "views": 3},
                {"insightTrafficSourceDetail": "push ups for belly fat", "views": 5}, {"insightTrafficSourceDetail": "push duel", "views": 1},
                {"insightTrafficSourceDetail": "push-up form", "views": 1}]
    monkeypatch.setattr(I, "_report", report)
    hist = [{"status": "scheduled", "video": "v1", "publish_at": "2026-12-07T16:00:00Z"}, {"status": "held", "publish_at": "2026-12-01T16:00:00Z"}]
    t = I.search_terms(hist)
    assert seen["filters"] == "insightTrafficSourceType==YT_SEARCH" and seen["startDate"] == "2026-12-07"
    assert t[0] == {"term": "gods of pushups gameplay", "views": 15}
    assert seo.proven("push-up", t) == ["10 push ups", "how to increase your push ups"]     # no game/gear/asmr/fat/1-view
    assert seo.proven("squat", t) == []
    assert seo.with_proven(["push-ups", "10 push ups", "push-up form"], "push-up", t) == ["10 push ups", "how to increase your push ups", "push-ups", "push-up form"]
    assert I.search_terms([]) == []
    monkeypatch.setattr(I, "_report", lambda p: (_ for _ in ()).throw(RuntimeError("403 forbidden")))
    assert I.search_terms(hist) == []                                                       # never raises


def test_search_aimed_vs_found_per_short(monkeypatch):
    """2026-12-17: we only had channel-wide search terms, so we could not tell whether a Short's aimed search phrase
    ever brought viewers, nor which terms bring viewers who keep watching."""
    from dqf import insights as I
    assert I._norm("Push-Ups at Home") == I._norm("push ups at home") == I._norm("pushup at home") == "pushupathome"
    assert I.target_hit("push-ups at home", [{"term": "push ups at home for beginners", "views": 3}]) is True
    assert I.target_hit("push-up form", [{"term": "10 push ups", "views": 2}]) is False
    assert I.target_hit("push-up form", []) is None and I.target_hit("", [{"term": "x", "views": 1}]) is None
    seen = []
    def report(params):
        seen.append(params)
        if "v2" in params["filters"]: raise RuntimeError("quota")
        return [{"insightTrafficSourceDetail": "Push Up  Form", "views": 4}, {"insightTrafficSourceDetail": "10 push ups", "views": 2}]
    monkeypatch.setattr(I, "_report", report)
    rows = [{"video": "v1", "published": "2026-12-10T16:00:00Z", "title": "A", "search_phrase": "push-up form", "avg_pct": 60.0, "sources": {"YT_SEARCH": 6}},
            {"video": "v2", "published": "2026-12-11T16:00:00Z", "title": "B", "search_phrase": "x", "avg_pct": 40.0, "sources": {"YT_SEARCH": 2}},
            {"video": "v3", "published": "2026-12-12T16:00:00Z", "title": "C", "search_phrase": "y", "avg_pct": 30.0, "sources": {"SHORTS": 9}}]
    I.search_by_short(rows)
    assert len(seen) == 2 and seen[0]["filters"] == "video==v1;insightTrafficSourceType==YT_SEARCH" and seen[0]["startDate"] == "2026-12-10"
    assert rows[0]["search_terms"][0] == {"term": "push up form", "views": 4} and rows[0]["target_hit"] is True
    assert "search_terms" not in rows[1] and "search_terms" not in rows[2]          # failed request / no search views: skipped
    rows[1].update(search_terms=[{"term": "10 push ups", "views": 2}], target_hit=False)
    th = {t["term"]: t for t in I.term_themes(rows)}
    assert th["10 push ups"] == {"term": "10 push ups", "views": 4, "shorts": 2, "avg_pct": 50.0}   # (2*60 + 2*40) / 4
    doc = "\n".join(I.search_docs(rows))
    assert "## Search: aimed vs found" in doc and "| A | push-up form | yes | 6 | push up form (4), 10 push ups (2) |" in doc
    assert I.search_docs([{"title": "Z"}]) == []


def test_brainstorm_knows_what_is_built_and_frozen(monkeypatch, tmp_path):
    """2026-12-16 the brainstorm re-proposed the Boss HP bar built on 12-06 (it only saw the last 60 idea texts) and
    kept proposing engine/sound ideas that the overhaul freeze forbids: 53 'new' ideas, most of them unbuildable."""
    from dqf import insights as I
    boss = "Add an animated Boss HP Bar at the screen header that visibly chunks down on each completed rep."
    book = {"ideas": [{"idea": boss, "status": "done", "day": "2026-12-06", "where": "engine", "effort": "M", "test": "t"}]
             + [{"idea": f"Backlog idea number {k} about thing{k}", "status": "new", "day": "2026-12-10", "where": "x", "effort": "S", "test": "t"} for k in range(80)]
             + [{"idea": "Set the Shorts related video via the API", "status": "rejected", "day": "2026-12-15", "where": "seo", "effort": "S", "test": "t"}]}
    md = "# Rules\n- a rule\n\n## OVERHAUL IN PROGRESS (owner)\nMust NOT edit engine/dqf.js.\n\n## Later\nother"
    p = I.brainstorm_prompt(book, [], {}, 5, claude_md=md)
    assert boss in p and "Set the Shorts related video" in p              # every built idea, however old
    assert "Backlog idea number 79" in p and "Backlog idea number 0 " not in p
    assert "Must NOT edit engine/dqf.js." in p and "other" not in I.freeze_note(md) and "seo, upload, comments" in p
    plain = I.brainstorm_prompt(book, [], {}, 5, claude_md="# Rules\n")
    assert "Owner's note" not in plain and "canvas engine" in plain
    assert I.freeze_note("# Rules\n") == ""
    monkeypatch.setattr(I.core, "log", lambda *a: None)
    added = I.add_ideas(book, [{"idea": "Add an animated Boss HP Bar at the screen header that visibly chunks down on every completed rep.", "where": "engine"},
                               {"idea": "Pin a reply under the first viewer comment that names tomorrow's quest.", "where": "comments"},
                               {"idea": ""}], "2026-12-17")
    assert [a["where"] for a in added] == ["comments"] and added[0]["status"] == "new" and added[0]["day"] == "2026-12-17"
    # real re-proposals from the backlog stay below the code threshold (the prompt handles those), unrelated ideas far below
    assert I.similar(boss, "Render an overarching PvE Boss Health Bar across the top HUD that takes chunk damage on each rep") < I.DUPE
    assert I.similar(boss, "Pin a reply under the first viewer comment") < .2


def _q3_words(kind):
    says = {"routine": ["One. Jumping jacks. Arms all the way up.", "Two. Squats. Sit back, heels down.", "Three. Tempo squats. Three seconds down."],
            "form_check": ["Knees caving in? Push your knees out.", "Heels lifting? Keep your whole foot down.", "Back rounding? Chest up, back flat.",
                           "The fix: knees over toes, heels down, chest up."],
            "xray": ["Slow-mo scan: your quads light up first, then your glutes drive you up.", "Now ten reps. Sit back, heels down."]}[kind]
    return {"title": "Queue Popped? Jacks + Squats Before Ranked" if kind == "routine" else "3 Squat Mistakes Gamers Make (And The Fix)",
            "hook_small": "QUEUE TIMER", "hook_big": "RUNNING?", "hook_say": "Waiting for your match? Stand up.", "says": says,
            "finale_title": "FULL QUEST", "save_line": "SAVE IT FOR YOUR NEXT QUEUE", "finale_say": "Save it, and subscribe for tomorrow's quest.",
            "description": "A quick home workout no equipment for gamers.\nStop if anything hurts; ask a pro if you have an injury. #shorts",
            "tags": ["home workout no equipment", "gamer workout"], "first_comment": "What are you queueing for right now?",
            "search_phrase": "home workout no equipment"}


def test_q3writer_rules_and_episode_shape():
    """Owner 2026-12-18 'route 1': the daily Shorts are 3D. Structure comes from the QA-passed motion library; the
    writer's words are checked in code."""
    from dqf import q3writer as W, quest3d, core
    import json
    motion = json.loads((core.ROOT / "assets/clips/motion.json").read_text())["moves"]
    for kind, moves in (("routine", ("jumping_jack", "squat", "squat_slow")), ("form_check", ("squat",)), ("xray", ("squat",))):
        o = _q3_words(kind)
        assert W.check(kind, o, ["home workout no equipment"], moves) == [], kind
        ep = W.episode(kind, o, 12, moves, "queue popped")
        clips = [s["clip"] for s in ep["segs"]] + [c["clip"] for c in ep["finale"].get("cells", [])] + ([ep["finale"]["hero"]] if ep["finale"].get("hero") else [])
        for c in clips:
            assert c in motion and motion[c]["qa"]["pass"] and (quest3d.CLIPS / c / "clip.json").exists(), c
        assert ep["series"] == "DAILY QUEST #12" and "Daily Quest #12" in ep["description"] and "#13" in ep["description"]
        assert ep["format"] == "quest3d" and ep["finale"]["say"] == o["finale_say"]
        assert "days" not in json.dumps(ep["hook"])                         # no day-goal panel (timeline rule)
    assert [s["clip"] for s in W.episode("routine", _q3_words("routine"), 1, ("squat", "calf_raise", "jumping_jack"), "x")["segs"]] == ["squat", "calf_raise", "jumping_jack"]
    bad = dict(_q3_words("routine"), title="Burn Belly Fat Fast Gamer Routine", says=["Squats.", "Two.", "Three. Calf raises."], first_comment="Comment below")
    errs = " | ".join(W.check("routine", bad, ["home workout no equipment"], ("jumping_jack", "squat", "calf_raise")))
    assert "fat" in errs and "says[0] must name" in errs and "says[1] must name" in errs and "first_comment" in errs
    fc = dict(_q3_words("form_check"), title="Fix Your Form In 3 Steps For Gamers")
    assert any("squat" in e for e in W.check("form_check", fc, [], ("squat",)))
    hist = [{"format": "quest3d", "status": "scheduled", "moment": m} for m in W.MOMENTS[:3]]
    assert W.kind_for([]) == ("routine", 0) and W.kind_for(hist)[0] == "xray" and W.kind_for(hist + [{"format": "quest3d", "status": "held"}])[0] == "xray"
    assert W.moment_for(hist) == W.MOMENTS[3]


def test_q3writer_routine_orders_follow_the_library(tmp_path, monkeypatch):
    """2026-12-18 new 3D moves: a routine uses only clips that are in the library AND passed joint QA, and
    back-to-back routines get different orders (indexed by routines made, not by 4-Short cycles)."""
    from dqf import q3writer as W
    import json
    lib = {m: {"qa": {"pass": True}} for m in ("jumping_jack", "squat", "squat_slow", "push_up", "glute_bridge")}
    lib["split_squat"] = {"qa": {"pass": False}}                                   # failed QA: never used
    for m in list(lib) + ["calf_raise"]:
        (tmp_path / m).mkdir(); (tmp_path / m / "clip.json").write_text("{}")
    (tmp_path / "motion.json").write_text(json.dumps({"moves": lib}))                # calf_raise: clip but no QA entry
    monkeypatch.setattr(W, "CLIPS", tmp_path)
    av = W.available()
    assert av and all(set(o) <= {"jumping_jack", "squat", "squat_slow", "push_up", "glute_bridge"} for o in av)
    assert ("jumping_jack", "push_up", "squat") in av and not any("split_squat" in o or "calf_raise" in o for o in av)
    r = lambda n: [{"format": "quest3d", "kind": "routine", "status": "scheduled"}] * n + [{"format": "quest3d", "kind": "xray", "status": "scheduled"}]
    assert W.order_for(r(0)) == av[0] and W.order_for(r(1)) == av[1] and W.order_for(r(0)) != W.order_for(r(1))
    for o in av:
        for m in o: assert m in W.MOVES and W.MOVES[m]["name"].split()[0] in W.MOVES[m]["title"].lower().replace("-", " ")
    (tmp_path / "motion.json").write_text("{}")
    assert W.available() == [("jumping_jack", "squat", "squat_slow")]               # empty library: safe default


def test_q3writer_next_quest_teaser(monkeypatch):
    """2026-12-19: the finale teases the NEXT 3D Short, computed from the same rotation the writer will use."""
    from dqf import q3writer as W
    o = {"description": "Push ups at home.\nStop if anything hurts; ask a pro if you have an injury.\n#shorts", "title": "t",
         "hook_small": "a", "hook_big": "b", "hook_say": "c", "says": ["w", "x", "y"], "finale_title": "f", "save_line": "s",
         "finale_say": "Subscribe.", "tags": ["push ups at home"], "first_comment": "Rank?", "search_phrase": "push ups at home"}
    q = lambda k, n=1: [{"format": "quest3d", "kind": k, "status": "scheduled"}] * n
    # 3 made -> this one is CYCLE[3] = xray, the next is CYCLE[0] = a routine (its order = routines made so far)
    av = W.available()
    nxt = W.next_quest(q("routine", 3), "xray", ("squat",))
    assert nxt == f"{W.MOVES[av[3 % len(av)][0]]['label']} + 2 MORE"
    assert W.next_quest(q("xray", 4), "routine", ("squat",)) == "SQUAT FORM CHECK"        # made 5 -> CYCLE[1]
    assert W.next_quest(q("xray", 6), "routine", ("squat",)) == "X-RAY SQUAT"             # made 7 -> CYCLE[3]
    for o_ in av:                                                                           # fits the finale line
        assert len(f"NEXT #999: {W.MOVES[o_[0]]['label']} + 2 MORE") <= 36
    ep = W.episode("routine", o, 15, ("jumping_jack", "push_up", "squat"), "respawn timer", "SQUAT FORM CHECK")
    assert ep["finale"]["next"] == "NEXT #16: SQUAT FORM CHECK"
    assert ep["description"].endswith("Subscribe so you don't miss #16 (Squat Form Check).")
    assert "next" not in W.episode("routine", o, 15, ("jumping_jack", "push_up", "squat"), "x")["finale"]


def test_quest3d_scene_marks():
    from dqf import insights as I
    sp = {"format": "quest3d", "duration": 22.0, "segs": [{"t0": 1.8}, {"t0": 5.0}, {"t0": 9.2}], "finale": {"t0": 15.5}, "moves": None}
    assert I.scene_marks(sp)["marks"] == [["hook", 0], ["move1", 1.8], ["move2", 5.0], ["move3", 9.2], ["finale", 15.5]]


def test_quest3d_slot_falls_back_when_held(monkeypatch):
    """A held 3D Short must not leave an empty day: the old push-up Short fills the slot."""
    from dqf import main as M, core, q3writer
    import datetime as dt
    monkeypatch.setitem(core.CFG["publish"], "format", "quest3d")
    rec = []
    monkeypatch.setattr(M, "record", rec.append)
    monkeypatch.setattr(q3writer, "write", lambda *a, **k: (_ for _ in ()).throw(core.Hold("writer broke rules")))
    slot = dt.datetime(2026, 12, 19, 16, tzinfo=dt.timezone.utc)
    assert M.quest3d_slot(slot, "2026-12-19T16:00:00Z", [], 11, False) is False
    assert rec[0]["status"] == "held" and rec[0]["format"] == "quest3d"
    monkeypatch.setitem(core.CFG["publish"], "format", "single")
    assert M.quest3d_slot(slot, "x", [], 11, False) is False and len(rec) == 1


def test_3d_and_routine_shorts_keep_the_mains_loop():
    """2026-12-18 (cloud): the 3D format used the writer's one-off comment, so the mains tally and shout-out stopped."""
    from dqf import main, mains, q3writer
    o = {"description": "Squat form for beginners: three bugs, one fix.\nStop if anything hurts; ask a pro if you have an injury.\n#shorts #squat",
         "title": "t", "hook_small": "a", "hook_big": "b", "hook_say": "c", "says": ["w", "x", "y", "z"], "finale_title": "f", "save_line": "s",
         "finale_say": "Subscribe.", "tags": ["squat form for beginners"], "first_comment": "Rank?", "search_phrase": "squat form for beginners"}
    ep = q3writer.episode("form_check", o, 11, ("squat",), "queue popped")
    hist = [{"status": "scheduled", "video": "v10", "number": 10, "mains": True},
            {"status": "mains", "video": "v10", "number": 10, "top": ["Elden Ring"]}]
    desc, comment, shouted = main.with_mains(ep["description"], hist)
    lines = desc.split("\n")
    assert lines[0].startswith("Squat form for beginners")                   # search phrase stays on line 1
    assert lines[-2].startswith("Daily Quest #11") and lines[-1] == mains.shoutout_line(["Elden Ring"], 10)
    assert comment == mains.QUESTION and shouted == "v10"
    hist.append({"status": "scheduled", "video": "v11", "shouted_for": "v10", "mains": True})
    desc2, comment2, shouted2 = main.with_mains(ep["description"], hist)
    assert desc2 == ep["description"] and comment2 == mains.QUESTION and shouted2 is None   # a shout-out is used once
    assert mains.with_shoutout("no series\nline two\nline three", "S").split("\n")[2] == "S"   # no series line: line 3


def test_q3_snap_finale():
    """2026-12-18 improvement task: the 3D finale was ~5 s of a ~22 s Short (14-word line + 1.5 s tail). The line is now
    <= 9 words and the finale = max(3.2 s, line + 1.0 s), still long enough for the subscribe tap to land."""
    from dqf import q3writer as W, quest3d as Q
    o = _q3_words("xray")
    assert W.check("xray", o, [], ("squat",)) == []
    long = dict(o, finale_say="Save this rep and subscribe for a new quest every day.")   # the 12-19 line: 11 words
    assert any("finale_say has 11 words" in e for e in W.check("xray", long, [], ("squat",)))
    assert any("subscribe" in e for e in W.check("xray", dict(o, finale_say="Save it for your next queue."), [], ("squat",)))
    assert Q.finale_len(4.06) < 4.06 + 1.5 and Q.finale_len(2.3) == 3.3 and Q.finale_len(1.0) == Q.FIN_MIN
    # the subscribe button needs sub >= finale +0.9 and sub <= end -1.6 (tap at +0.7, then SUBSCRIBED shows)
    assert Q.FIN_MIN >= .9 + 1.6


def test_q3_routine_titles_name_a_move_and_tags_lead_with_the_phrase(monkeypatch):
    """2026-12-19: routine titles like 'Queue Popped? 3 Moves Before Your Match' named no move, so a search for
    'push ups at home' could never find them. A routine title must name one of its moves, search phrases naming
    today's moves come first, and tags always lead with the exact search phrase."""
    from dqf import q3writer as W, rwriter, seo
    moves = ("split_squat", "push_up", "glute_bridge")
    o = dict(_q3_words("routine"), title="Queue Popped? 3 Moves Before Your Match",
             says=["One. Split squats. Back knee down.", "Two. Push-ups. Body in one line.", "Three. Glute bridges. Squeeze up top."])
    assert any("must name at least one of the moves" in e for e in W.check("routine", o, ["home workout no equipment"], moves))
    for t in ("Push-Ups Before Ranked: Queue Pop Quest", "Queue Pop Quest: Split Squat Speedrun", "3 Glute Bridges Moves Before Ranked",
              "Pushups While The Queue Pops Fast"):
        assert W.check("routine", dict(o, title=t), ["home workout no equipment"], moves) == [], t
    assert W.names_a_move("Tempo Squats For The Lobby", ("squat_slow",)) and not W.names_a_move("Lobby Workout", ("squat_slow",))
    seen = {}
    monkeypatch.setattr(rwriter, "keywords", lambda tid, t: seen.setdefault("seeds", t["search_seeds"]) and
                        ["home workout no equipment", "quick workout", "push ups at home", "glute bridges for beginners"])
    monkeypatch.setattr(seo, "proven", lambda name, terms=None, n=3: ["10 push ups"] if name == "push up" else [])
    kw = W.keywords("routine", moves)
    assert "push ups at home" in seen["seeds"] and "home workout no equipment" in seen["seeds"]
    assert kw[:3] == ["10 push ups", "push ups at home", "glute bridges for beginners"] and "quick workout" in kw
    ep = W.episode("routine", dict(o, tags=["gamer workout", "Home Workout No Equipment", "push ups"], search_phrase="home workout no equipment"),
                   15, moves, "queue popped")
    assert ep["tags"] == ["home workout no equipment", "gamer workout", "push ups"]
    assert len(W.lead_tags([f"t{i}" for i in range(20)], "p")) == 12


def test_q3writer_description_quest_log():
    """2026-12-20: the 3D description lists the routine (moves, sets/reps, on-screen muscles, cue) right after line 1."""
    from dqf import q3writer as W
    o = {"description": "Push ups at home for your respawn timer.\n\nStop if anything hurts; ask a pro if you have an injury.\n\n#shorts #gaming",
         "title": "t", "hook_small": "a", "hook_big": "b", "hook_say": "c", "says": ["w", "x", "y", "z"], "finale_title": "f",
         "save_line": "s", "finale_say": "Subscribe.", "tags": ["push ups at home"], "first_comment": "Rank?", "search_phrase": "push ups at home"}
    ep = W.episode("routine", o, 15, ("split_squat", "push_up", "glute_bridge"), "respawn timer", "SQUAT FORM CHECK")
    lines = ep["description"].split("\n")
    assert lines[0] == "Push ups at home for your respawn timer."                       # search phrase line stays first
    assert lines[2] == "QUEST LOG (no equipment):"
    assert lines[4] == "2. Push-Ups: 10 reps x3 sets (chest, triceps). Body in one line, lower with control."
    assert "1. Split Squats: 8 each leg x3 sets (quads, glutes)." in lines[3] and "Glute Bridges" in lines[5]
    assert lines[-1].startswith("Daily Quest #15") and "Stop if anything hurts" in ep["description"]
    from dqf import mains                                                                  # shout-out still lands after the series line
    assert mains.with_shoutout(ep["description"], "SHOUT").split("\n")[-1] == "SHOUT"
    for kind, moves in [("form_check", ("squat",)), ("xray", ("squat",))] + [("routine", m) for m in W.ORDERS]:
        d = W.episode(kind, o, 15, moves, "x", "X-RAY SQUAT")["description"]
        assert "<" not in d and ">" not in d and len(d) < 5000                                 # YouTube API limits
        assert d.split("\n")[0] == lines[0]
        for m in moves:
            if kind == "routine": assert W.MOVES[m]["title"] in d
    fc = W.episode("form_check", o, 15, ("squat",), "x")["description"]
    assert "1. Knees Cave In? Fix: knees out over the toes." in fc and "Then Squats: 10 reps x3 sets (quads, glutes)." in fc


def test_quest3d_progress_bar():
    # 2026-12-20: one pip per segment, verdict colours, back to back; none for a one-segment Short
    from dqf import quest3d
    segs = [{"t0": 1.8, "t1": 5.6, "badge": {"color": "red"}}, {"t0": 5.6, "t1": 9.4, "badge": {"color": "green"}}, {"t0": 9.4, "t1": 13.0}]
    bar = quest3d.quest_bar(segs)
    assert [b["c"] for b in bar] == ["red", "green", "cyan"]
    assert all(a["t1"] == b["t0"] for a, b in zip(bar, bar[1:])) and bar[0]["t0"] == 1.8
    assert quest3d.quest_bar(segs[:1]) is None


def test_q3writer_hook_experiments(monkeypatch, tmp_path):
    """2026-12-21 (cloud): 3D hooks were all flat commands ('Check your stance before you squat.') and their pattern was
    never recorded. Each 3D Short now uses one honest hook pattern (learn.choose_hook), checked in code and recorded."""
    import random
    from dqf import q3writer as W, learn, core, main as M
    assert set(W.Q3_HOOKS) == set(writer.HOOKS)                               # same patterns: one shared score table
    assert "mistake" not in W.HOOK_FIT["routine"] and "mistake" not in W.HOOK_FIT["xray"] and "mistake" in W.HOOK_FIT["form_check"]
    o = _q3_words("form_check")
    assert W.check("form_check", o, [], ("squat",), "question") == []         # "Waiting for your match? Stand up."
    errs = " | ".join(W.check("form_check", dict(o, hook_say="Your knees cave in when you squat."), [], ("squat",), "question"))
    assert "question" in errs and "hook_say" in errs
    assert any("filler" in e for e in W.check("routine", dict(_q3_words("routine"), hook_say="Let's warm up your legs."), [], ("jumping_jack", "squat", "calf_raise")))
    assert any("speak to the viewer" in e for e in W.check("xray", dict(_q3_words("xray"), hook_say="Squat scan incoming."), [], ("squat",)))
    assert any("does not fit" in e for e in W.check("routine", _q3_words("routine"), [], ("jumping_jack", "squat", "calf_raise"), "mistake"))
    monkeypatch.setattr(learn, "METRICS", tmp_path / "m.json")
    assert {learn.choose_hook([], random.Random(i), allowed=W.HOOK_FIT["routine"]) for i in range(80)} == set(W.HOOK_FIT["routine"])
    # write(): the chosen pattern goes into the prompt, the check and the episode (and from there the history entry)
    calls = []
    monkeypatch.setattr(core, "ask", lambda *a, **k: (calls.append(a[1]) or dict(_q3_words("form_check"), search_phrase=""), None))
    monkeypatch.setattr(core, "ROOT", tmp_path)
    monkeypatch.setattr(W, "keywords", lambda kind, moves: [])
    hist = [{"format": "quest3d", "status": "scheduled", "kind": "routine"}]  # next kind: form_check
    ep = W.write("_t", hist, 5, hook="question")
    assert ep["kind"] == "form_check" and ep["hook_pattern"] == "question" and W.Q3_HOOKS["question"] in calls[0] and len(calls) == 1
    ep2 = W.write("_t2", hist, 5, hook="mistake")
    assert ep2["hook_pattern"] == "mistake" and W.Q3_HOOKS["mistake"] in calls[1]
    assert '"hook": ep.get("hook_pattern")' in open(M.__file__, encoding="utf8").read()   # recorded -> learn.update -> hook table
