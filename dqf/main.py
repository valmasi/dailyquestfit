"""Daily run: make tomorrow's Short(s), test them, schedule them on YouTube, learn from older ones.

  python -m dqf.main                 normal run (skips slots already filled)
  python -m dqf.main --dry-run       make + test, never upload
  python -m dqf.main --library pushup  build one exercise's sprite set (paid, ~$1-1.5)

Stops at the first failed gate (core.Hold) and leaves the reason in state/history.jsonl.
A file called PAUSE in the repo root stops everything.
"""
import argparse, datetime as dt, json, random, re
from . import core, writer, make, qa, learn, looks, seo, poll, mains
from . import youtube as YT
from .sprites import exercises

H = core.HISTORY


def record(e):
    H.parent.mkdir(exist_ok=True)
    with H.open("a", encoding="utf8") as f: f.write(json.dumps(e, ensure_ascii=False) + "\n")


def ready_exercises():
    ex = []
    for p in sorted((core.ROOT / "assets/sprites").glob("*/lv99/strip/web")):
        if any(p.glob("pose_*.webp")) and not p.parts[-4].startswith("_") and not exercises().get(p.parts[-4], {}).get("routine"): ex.append(p.parts[-4])
    return ex


def slots_for(day):
    P = core.CFG["publish"]
    return [dt.datetime.combine(day, dt.time(h), dt.timezone.utc) for h in P["slots_utc"][: P["per_day"]]]


def open_slots(taken, now=None, lead_min=75):
    """Every empty slot from today to today + days_ahead that is still far enough ahead to make and schedule.
    GitHub's cron fires hours late (2026-12-08..12: 17:59, 23:02, 21:27, 00:13, 02:45 UTC for a 09:23 job); a run that
    slipped past midnight used to target only the day after and left a day empty (10 Dec). Now it fills today too."""
    now = now or dt.datetime.now(dt.timezone.utc)
    out = []
    for d in range(core.CFG["publish"]["days_ahead"] + 1):
        for s in slots_for(now.date() + dt.timedelta(days=d)):
            if s - now >= dt.timedelta(minutes=lead_min) and s.strftime("%Y-%m-%dT%H:%M:%SZ") not in taken: out.append(s)
    return out


# Library growth (2026-12-13, owner request "more than push-ups"): all public Shorts were push-ups and the A/B vote needs
# a second exercise. After the day's Shorts are made (so a slow or failed build never costs a Short), the run builds the
# next exercise's sprite set (exercises.yml order) while fewer than `library_target` are ready: ~$1-1.5, budget-checked,
# one attempt a day, at most LIBRARY_TRIES per exercise (library QA + the AI vision review gate it; then a person looks).
LIBRARY_STATE = core.STATE / "library.json"
LIBRARY_TRIES, LIBRARY_COST = 3, 1.6


def next_library(ready, state, today=None):
    """The exercise to build today, or None."""
    from .sprites import exercises
    today = str(today or core.today())
    if len(ready) >= int(core.CFG.get("library_target", 2)): return None
    if any(v.get("last") == today for v in state.values()): return None
    for ex in exercises():
        if ex in ready: continue
        if exercises()[ex].get("routine"): continue      # routine moves wait for the new animation route (owner 2026-12-15)
        if state.get(ex, {}).get("tries", 0) >= LIBRARY_TRIES: continue
        return ex
    return None


def routine_on():
    return core.CFG["publish"].get("format", "single") == "routine"


def routine_slot(slot, at, hist, n, up):
    """Make, test and schedule one ROUTINE Short (dqf/routine.py). Returns False to fall back to the single format
    (not enough moves ready yet), True when the slot was handled (scheduled or held)."""
    if not routine_on(): return False
    from . import routine, rwriter
    try: tid, moves = routine.plan(hist)
    except core.Hold as h: core.log(f"  routine not possible yet ({h}): single-exercise Short instead"); return False
    LOOK_BUILD["tried"] = True                 # routines only use a look's thumbnail figures: never build one here
    look = pick_look(hist, "pushup")
    ep_id = f"{slot:%Y%m%d}-{slot:%H}-routine"
    recent = [e.get("title", "") for e in hist if e.get("title")]
    try:
        ep = rwriter.write(ep_id, tid, moves, n, recent, look=look)
        routine.make(ep_id)
        rep = qa.run(ep_id)
        if not rep["passed"] and only_viewer_failed(rep):
            core.log("  AI viewer failed the routine: asking it once more"); rep = qa.run(ep_id)
        if not rep["passed"]:
            raise core.Hold("QA failed: " + "; ".join(c["name"] for c in rep["checks"] if c["block"] and not c["ok"]))
    except core.Hold as h:
        record({"status": "held", "id": ep_id, "format": "routine", "theme": tid, "moves": moves, "reason": str(h), "at": dt.datetime.now(dt.timezone.utc).isoformat()})
        core.log(f"HELD {ep_id}: {h}"); return True
    entry = {"status": "made", "id": ep_id, "format": "routine", "theme": tid, "moves": moves, "exercise": moves[0], "look": look and look["id"],
             "title": ep["title"], "publish_at": at, "number": n, "usd": round(core.spent["usd"], 3),
             "viewer": next((c["detail"][:300] for c in rep["checks"] if "AI viewer" in c["name"]), "")}
    if up:
        d = core.ROOT / "episodes" / ep_id
        desc = ep["description"] + ("" if "#shorts" in ep["description"].lower() else "\n" + " ".join(core.CFG["publish"]["hashtags"]))
        desc, comment, shouted = with_mains(desc, hist)
        if shouted: entry["shouted_for"] = shouted
        vid = YT.upload(str(d / "final.mp4"), {"title": ep["title"], "description": desc, "tags": ep["tags"]}, publish_at=at)
        thumb = YT.thumbnail(vid, d / "thumb.jpg")
        voice = core.load(d / "voice.json", {}) or {}
        cap = YT.captions(vid, seo.srt(voice["words"])) if voice.get("words") else None
        entry.update(status="scheduled", video=vid, thumb=thumb, captions=bool(cap), first_comment=comment, mains=True)
        core.log(f"scheduled routine https://youtube.com/shorts/{vid} for {at}")
    record(entry); hist.append(entry)
    return True


def quest3d_on():
    return core.CFG["publish"].get("format", "single") == "quest3d"


def with_mains(desc, hist):
    """The gamer-mains loop for the routine and 3D formats too (2026-12-18, cloud): the first 3D Shorts used the writer's
    own one-off comment question, so the mains tally (which reads only Shorts marked mains=True) and the description
    shout-out stopped the day the format changed. -> (description with the shout-out on line 3 if a winner is waiting,
    first comment = the mains question, the video shouted out for or None)."""
    shout = mains.unused(hist)
    if shout: desc = mains.with_shoutout(desc, mains.shoutout_line(shout["top"], shout.get("number")))
    return desc, mains.QUESTION, shout and shout["video"]


SQUAT_NOTE = ("Squat standard (NSCA/ACE): a forward trunk lean with the back flat and the torso roughly parallel to the shins is "
              "CORRECT squat form, not a fault; judge a fault only if the back rounds, the heels lift or the knees cave in. ")
VIEWER_NOTE = {"form_check": "Note: the segments stamped WRONG in red show squat mistakes ON PURPOSE (knees caving in, heels "
                             "lifting, back rounding) and are followed by the correct form stamped RIGHT. Judge form_correct on "
                             "the RIGHT segment and the final grid only; the deliberate mistakes are the lesson, not a defect."}


def viewer_check(f, ep):
    """The AI viewer on a 3D Short (~$0.01): overall >= 75, correct form, no bad glitches. Asks once more on a fail."""
    v = {}
    for _ in range(2):
        note = (SQUAT_NOTE if any(m.startswith("squat") for m in ep["moves"]) or ep.get("kind") != "routine" else "") + VIEWER_NOTE.get(ep.get("kind"), "")
        v = qa.ai_viewer(f, {"moves": ep["moves"], "viewer_note": note})
        if v["overall"] >= 75 and v["form_correct"] and v["glitch_severity"] <= 2: return True, v
        core.log(f"  AI viewer said no ({v['overall']}, form {v['form_correct']}, glitch {v['glitch_severity']})")
    return False, v


def quest3d_slot(slot, at, hist, n, up):
    """Make, test and schedule one 3D Short (owner 2026-12-18: the daily format is the 3D pilots' format; dqf/q3writer.py
    writes it, dqf/quest3d.py renders it and runs its QA gate, then the AI viewer). True when it was scheduled; False when
    the format is off or the 3D Short was held, so the old single-exercise Short fills the slot (no empty day)."""
    if not quest3d_on(): return False
    from . import q3writer, quest3d
    ep_id = f"{slot:%Y%m%d}-{slot:%H}-3d"
    recent = [e.get("title", "") for e in hist if e.get("title")]
    try:
        ep = q3writer.write(ep_id, hist, n, recent)
        quest3d.make(ep_id)
        rep = quest3d.qa(ep_id)
        if not rep["pass"]: raise core.Hold("3D QA failed: " + "; ".join(k for k, v in rep["checks"].items() if not v))
        ok, v = viewer_check(core.ROOT / "episodes" / ep_id / "final.mp4", ep)
        rep["viewer"] = v; core.save(core.ROOT / "episodes" / ep_id / "qa.json", rep)
        if not ok: raise core.Hold(f"AI viewer: overall {v.get('overall')}, form {v.get('form_correct')}, glitch {v.get('glitch_severity')}: {v.get('glitches')}")
    except core.Hold as h:
        record({"status": "held", "id": ep_id, "format": "quest3d", "reason": str(h), "at": dt.datetime.now(dt.timezone.utc).isoformat()})
        core.log(f"HELD {ep_id}: {h}: a single push-up Short fills the slot instead"); return False   # never an empty day
    entry = {"status": "made", "id": ep_id, "format": "quest3d", "kind": ep["kind"], "moment": ep["moment"], "moves": ep["moves"],
             "hook": ep.get("hook_pattern"),                     # 3D hook experiments (2026-12-21): scored by learn/insights
             "exercise": ep["exercise"], "title": ep["title"], "publish_at": at, "number": n, "usd": round(core.spent["usd"], 3),
             "viewer": json.dumps(v)[:300]}
    if up:
        d = core.ROOT / "episodes" / ep_id
        desc = ep["description"] + ("" if "#shorts" in ep["description"].lower() else "\n" + " ".join(core.CFG["publish"]["hashtags"]))
        desc, comment, shouted = with_mains(desc, hist)
        if shouted: entry["shouted_for"] = shouted
        vid = YT.upload(str(d / "final.mp4"), {"title": ep["title"], "description": desc, "tags": ep["tags"]}, publish_at=at)
        thumb = YT.thumbnail(vid, d / "thumb.jpg")
        cap = YT.captions(vid, (d / "captions.srt").read_text(encoding="utf8")) if (d / "captions.srt").exists() else None
        entry.update(status="scheduled", video=vid, thumb=thumb, captions=bool(cap), first_comment=comment, mains=True)
        core.log(f"scheduled 3D https://youtube.com/shorts/{vid} for {at}")
    record(entry); hist.append(entry)
    return True


def grow_library(hist, ready):
    state = core.load(LIBRARY_STATE, {}) or {}
    ex = next_library(ready, state)
    if not ex: return None
    room = min(core.CFG["max_usd_per_run"] - core.spent["usd"], core.day_cap() - core.day_spent())
    if room < LIBRARY_COST: core.log(f"  library {ex} waits: budget (${room:.2f} left)"); return None
    s = state.setdefault(ex, {}); s["tries"] = s.get("tries", 0) + 1; s["last"] = str(core.today())
    core.save(LIBRARY_STATE, state)
    try:
        from . import library; library.build(ex)
        s.update(ok=True, error=None)
        core.log(f"library: {ex} is ready; the next Shorts and the A/B vote can use it")
    except Exception as err:
        s.update(ok=False, error=str(err)[:300])
        core.log(f"  library {ex} not built (try {s['tries']}/{LIBRARY_TRIES}): {str(err)[:200]}")
    core.save(LIBRARY_STATE, state)
    return ex


def pick(hist, ready, vote=None):
    """The viewers' vote winner if there is one, else the least recently used exercise; angle from the learner."""
    if vote in ready: return vote, learn.choose_angle(hist)
    last = {e["exercise"]: i for i, e in enumerate(hist) if e.get("status") in ("scheduled", "published", "made")}
    ex = min(ready, key=lambda x: (last.get(x, -1), random.random()))
    angle = learn.choose_angle(hist)
    return ex, angle


LOOK_BUILD = {"tried": False}


def pick_look(hist, ex):
    """A different accessory every Short: build at most one new look a run (while the catalogue lasts and the budget
    allows), else rotate to the least recently used ready look. None = the plain base set."""
    if not LOOK_BUILD["tried"]:
        LOOK_BUILD["tried"] = True
        new = looks.next_to_build(ex)
        room = min(core.CFG["max_usd_per_run"] - core.spent["usd"], core.day_cap() - core.day_spent())
        if new and room > 1.5:                # a look costs ~$0.9; keep room for the Short itself
            try: looks.build(new, ex)
            except Exception as err:          # a failed look never blocks the day's Short
                core.log(f"  look {new} not built: {str(err)[:200]}")
                if "cost ceiling" not in str(err): looks.mark_failed(new, err)     # budget stops are retried tomorrow
    ready = looks.ready(ex)
    if not ready: return None
    last = {e.get("look"): i for i, e in enumerate(hist) if e.get("look")}
    cat = looks.catalog()
    k = min(ready, key=lambda x: (last.get(x, -1), random.random()))
    return {"id": k, **cat[k]}


VIEWER_CHECK = "AI viewer"


def only_viewer_failed(rep):
    """True when every blocking check passed except the AI viewer (a model's opinion that varies run to run)."""
    bad = [c["name"] for c in rep["checks"] if c["block"] and not c["ok"]]
    return bool(bad) and all(VIEWER_CHECK in n for n in bad)


def look_named(ep):
    """True when the title, hook or narration names the episode's look (e.g. 'towel'), so it can't be swapped."""
    cur = ep.get("look")
    if not cur: return False
    name = str(looks.catalog().get(cur, {}).get("name", ""))
    terms = {cur.replace("_", " "), name.split()[-1] if name else ""} - {""}
    text = json.dumps([ep.get("title"), ep.get("hook"), ep.get("narration")], ensure_ascii=False).lower()
    return any(re.search(rf"\b{re.escape(t.lower())}\b", text) for t in terms)


def second_chance_look(hist, ep, ready):
    """The look for one re-render after an AI-viewer hold: the most recently SHIPPED look that is not the one just
    held (a set the viewer has already passed), else the plain base set (None). "same" = keep the video and only ask
    the viewer again (the words name the look, or there is nothing different to try)."""
    cur = ep.get("look")
    if look_named(ep): return "same"
    shipped = [e.get("look") for e in hist if e.get("status") in ("scheduled", "made", "published") and e.get("look")]
    for k in reversed(shipped):
        if k != cur and k in ready: return k
    return None if cur else "same"


def second_chance(ep_id, rep, hist):
    """One retry when only the AI viewer failed, so a noisy verdict does not cost the day's quest (a held slot is never
    filled again and the 'new quest every day' streak breaks). Costs one viewer call (~$0.01-0.02) plus a re-render."""
    if not only_viewer_failed(rep): return rep
    room = min(core.CFG["max_usd_per_run"] - core.spent["usd"], core.day_cap() - core.day_spent())
    if room < .15: core.log("  second chance skipped: budget"); return rep
    d = core.ROOT / "episodes" / ep_id
    ep = core.load(d / "episode.json", {})
    k = second_chance_look(hist, ep, looks.ready(ep["exercise"]))
    first = next((c["detail"][:300] for c in rep["checks"] if VIEWER_CHECK in c["name"]), "")
    if k == "same":
        core.log("  AI viewer failed: asking it once more on the same video")
        ep["second_chance"] = {"from_look": ep.get("look"), "rerender": False, "viewer": first}
        core.save(d / "episode.json", ep)
    else:
        old = ep.get("look")
        ep.pop("look", None); ep.pop("build", None)
        if k: ep.update(look=k, build=looks.variant(k))
        ep["second_chance"] = {"from_look": old, "rerender": True, "viewer": first}
        core.save(d / "episode.json", ep)
        core.log(f"  AI viewer failed: re-rendering with look {k or 'base'} (was {old})")
        make.build(ep_id)
    return qa.run(ep_id)


def post_publish(hist):
    """First comments on videos that have gone public (YouTube refuses comments while a video is private)."""
    now = dt.datetime.now(dt.timezone.utc)
    done = {e["video"] for e in hist if e.get("status") == "commented"}
    for e in hist:
        if e.get("status") != "scheduled" or e["video"] in done or not e.get("first_comment"): continue
        if dt.datetime.fromisoformat(e["publish_at"].replace("Z", "+00:00")) > now: continue
        try:
            cid = YT.comment(e["video"], e["first_comment"])
            record({"status": "commented", "video": e["video"], "comment": cid, "at": now.isoformat()})
        except RuntimeError as err: core.log(f"  comment on {e['video']} failed: {str(err)[:160]}")


# Series playlist (2026-12-14, cloud): every public Short goes into one channel playlist, in quest order. In the Shorts
# player a Short that is in a playlist shows a playlist chip, so a viewer who liked one quest can binge the series in
# one tap (we had no path from one Short to the next: description and comment links are not clickable in Shorts).
# Added once the Short is public (never a private placeholder in a public list); backfills the earlier Shorts.
def series_todo(hist, now=None):
    """Public Shorts not yet in the series playlist, oldest first."""
    now = now or dt.datetime.now(dt.timezone.utc)
    done = {e["video"] for e in hist if e.get("status") == "playlist"}
    todo = [e for e in hist if e.get("status") == "scheduled" and e.get("video") and e["video"] not in done
            and dt.datetime.fromisoformat(e["publish_at"].replace("Z", "+00:00")) <= now]
    out, seen = [], set()
    for e in sorted(todo, key=lambda e: e["publish_at"]):
        if e["video"] not in seen: seen.add(e["video"]); out.append(e)
    return out


def add_to_series(hist):
    S = core.CFG["publish"].get("series_playlist")
    todo = series_todo(hist) if S else []
    if not todo: return
    try: pid = YT.series_playlist(S["title"], S.get("description", ""))
    except RuntimeError as err: core.log(f"  series playlist unavailable: {str(err)[:160]}"); return
    for e in todo:
        try: YT.add_to_playlist(pid, e["video"])
        except RuntimeError as err: core.log(f"  {e['video']} not added to the series playlist: {str(err)[:160]}"); continue
        r = {"status": "playlist", "video": e["video"], "playlist": pid, "at": dt.datetime.now(dt.timezone.utc).isoformat()}
        record(r); hist.append(r)
        core.log(f"  added {e['video']} (Daily Quest #{e.get('number')}) to the series playlist")


def read_vote(hist):
    """Count the A/B replies on the newest public Short's first-comment vote; record the result once."""
    e = poll.pending(hist, dt.datetime.now(dt.timezone.utc))
    if not e: return
    try:
        own, _ = YT.my_channel()
        counts = poll.tally(YT.comments(e["video"]), e["poll"], own)
    except RuntimeError as err: core.log(f"  vote not read on {e['video']}: {str(err)[:160]}"); return
    win = poll.winner(counts, e["poll"])
    r = {"status": "poll", "video": e["video"], "options": e["poll"], "votes": counts, "winner": win, "at": dt.datetime.now(dt.timezone.utc).isoformat()}
    record(r); hist.append(r)
    core.log(f"  vote on {e['video']}: {counts} -> {win or 'tie, least recently used'}")


def read_mains(hist):
    """Count the games named under the newest public Short's "what's your main?" comment; record the result once."""
    e = mains.pending(hist, dt.datetime.now(dt.timezone.utc))
    if not e: return
    try:
        own, _ = YT.my_channel()
        counts = mains.tally(YT.comments(e["video"]), own)
    except Exception as err: core.log(f"  mains not read on {e['video']}: {str(err)[:160]}"); return
    r = {"status": "mains", "video": e["video"], "number": e.get("number"), "counts": dict(counts.most_common(5)),
         "top": mains.top(counts), "at": dt.datetime.now(dt.timezone.utc).isoformat()}
    record(r); hist.append(r)
    core.log(f"  mains on {e['video']}: {r['counts']} -> {r['top'] or 'nobody named a game'}")


def retry_thumbnails(hist, days=14):
    """YouTube refuses custom thumbnails (403) until the channel is phone-verified: keep trying the ones that missed."""
    now = dt.datetime.now(dt.timezone.utc)
    done = {e["video"] for e in hist if e.get("status") == "thumb"}
    for e in hist:
        if e.get("status") != "scheduled" or e.get("thumb") or e["video"] in done: continue
        if (now - dt.datetime.fromisoformat(e["publish_at"].replace("Z", "+00:00"))).days > days: continue
        jpg = core.ROOT / "episodes" / e["id"] / "thumb.jpg"
        if jpg.exists() and YT.thumbnail(e["video"], jpg):
            record({"status": "thumb", "video": e["video"], "at": now.isoformat()}); core.log(f"  thumbnail set on {e['video']}")


def run(dry=False):
    if (core.ROOT / "PAUSE").exists(): core.log("PAUSE file present: nothing to do"); return
    hist = core.history()
    up = YT.connected() and not dry
    if up:
        post_publish(hist)
        add_to_series(hist)
        retry_thumbnails(hist)
        read_vote(hist)
        read_mains(hist)
        try: learn.update(hist)
        except Exception as e: core.log(f"  learning step skipped: {str(e)[:200]}")
        try:
            from . import insights; insights.run(hist)       # traffic analysis vs @Workout4D -> writer notes for today's script
        except Exception as e: core.log(f"  insights skipped: {str(e)[:200]}")
    taken = {e["publish_at"] for e in hist if e.get("status") == "scheduled"}
    ready = ready_exercises()
    if not ready: raise core.Hold("no exercise has a sprite set yet: run --library <exercise>")
    n = sum(1 for e in hist if e.get("status") in ("scheduled", "made")) + 1
    for slot in open_slots(taken):
        at = slot.strftime("%Y-%m-%dT%H:%M:%SZ")
        if at in taken: core.log(f"slot {at} already filled"); continue
        if quest3d_slot(slot, at, hist, n, up):           # the 3D format (owner 2026-12-18)
            n += 1; continue
        if routine_slot(slot, at, hist, n, up):           # the routine format (2026-12-15 overhaul) when it can run
            n += 1; continue
        vote, vote_video = poll.forced(hist, ready)
        ex, angle = pick(hist, ready, vote)
        hook = learn.choose_hook(hist)
        look = pick_look(hist, ex)
        ep_id = f"{slot:%Y%m%d}-{slot:%H}-{ex}"
        recent = [e.get("title", "") for e in hist if e.get("title")]
        try:
            try: kw = seo.keywords(ex)
            except Exception as err: kw = []; core.log(f"  keywords skipped: {str(err)[:120]}")
            ep = writer.write(ep_id, ex, angle, n, recent, look=look, keywords=kw, hook=hook)
            make.build(ep_id)
            rep = qa.run(ep_id)
            rep = second_chance(ep_id, rep, hist)
            if not rep["passed"]:
                raise core.Hold("QA failed: " + "; ".join(c["name"] for c in rep["checks"] if c["block"] and not c["ok"]))
        except core.Hold as h:
            record({"status": "held", "id": ep_id, "exercise": ex, "angle": angle, "hook": hook, "look": look and look["id"], "reason": str(h), "at": dt.datetime.now(dt.timezone.utc).isoformat()})
            core.log(f"HELD {ep_id}: {h}"); continue
        shipped_look = core.load(core.ROOT / "episodes" / ep_id / "episode.json", {}).get("look")   # may differ after a second chance
        entry = {"status": "made", "id": ep_id, "exercise": ex, "angle": angle, "hook": hook, "look": shipped_look, "title": ep["title"], "publish_at": at, "number": n,
                 "usd": round(core.spent["usd"], 3), "viewer": next((c["detail"][:300] for c in rep["checks"] if "AI viewer" in c["name"]), "")}
        if vote: entry["voted_by"] = vote_video          # this Short is the vote's result: the vote is used up
        if up:
            d = core.ROOT / "episodes" / ep_id
            tags = core.CFG["publish"]["hashtags"]
            opts = poll.options(hist, ready, ex)
            desc = ep["description"] + ("" if "#shorts" in ep["description"].lower() else "\n" + " ".join(tags))
            if opts: desc += "\n\n" + poll.description_line(opts)
            shout = mains.unused(hist)
            if shout:
                desc = mains.with_shoutout(desc, mains.shoutout_line(shout["top"], shout.get("number")))
                entry["shouted_for"] = shout["video"]
            vid = YT.upload(str(d / "final.mp4"), {"title": ep["title"], "description": desc, "tags": ep["tags"]}, publish_at=at)
            thumb = YT.thumbnail(vid, d / "thumb.jpg")
            voice = core.load(d / "voice.json", {}) or {}
            cap = YT.captions(vid, seo.srt(voice["words"])) if voice.get("words") else None
            entry.update(status="scheduled", video=vid, thumb=thumb, captions=bool(cap), first_comment=poll.comment(mains.QUESTION, opts), poll=opts, mains=True)
            core.log(f"scheduled https://youtube.com/shorts/{vid} for {at}")
        record(entry); n += 1; hist.append(entry)
    if up and not quest3d_on(): grow_library(hist, ready)    # paid sprite sets: only for the old 2D format


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--library")
    a = ap.parse_args()
    if a.library:
        from . import library; library.build(a.library)
    else: run(a.dry_run)
