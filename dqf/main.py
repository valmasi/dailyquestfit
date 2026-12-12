"""Daily run: make tomorrow's Short(s), test them, schedule them on YouTube, learn from older ones.

  python -m dqf.main                 normal run (skips slots already filled)
  python -m dqf.main --dry-run       make + test, never upload
  python -m dqf.main --library pushup  build one exercise's sprite set (paid, ~$1-1.5)

Stops at the first failed gate (core.Hold) and leaves the reason in state/history.jsonl.
A file called PAUSE in the repo root stops everything.
"""
import argparse, datetime as dt, json, random
from . import core, writer, make, qa, learn, looks, seo, poll, mains
from . import youtube as YT

H = core.HISTORY


def record(e):
    H.parent.mkdir(exist_ok=True)
    with H.open("a", encoding="utf8") as f: f.write(json.dumps(e, ensure_ascii=False) + "\n")


def ready_exercises():
    ex = []
    for p in sorted((core.ROOT / "assets/sprites").glob("*/lv99/strip/web")):
        if any(p.glob("pose_*.webp")) and not p.parts[-4].startswith("_"): ex.append(p.parts[-4])
    return ex


def slots_for(day):
    P = core.CFG["publish"]
    return [dt.datetime.combine(day, dt.time(h), dt.timezone.utc) for h in P["slots_utc"][: P["per_day"]]]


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
        retry_thumbnails(hist)
        read_vote(hist)
        read_mains(hist)
        try: learn.update(hist)
        except Exception as e: core.log(f"  learning step skipped: {str(e)[:200]}")
        try:
            from . import insights; insights.run(hist)       # traffic analysis vs @Workout4D -> writer notes for today's script
        except Exception as e: core.log(f"  insights skipped: {str(e)[:200]}")
    day = core.today() + dt.timedelta(days=core.CFG["publish"]["days_ahead"])
    taken = {e["publish_at"] for e in hist if e.get("status") == "scheduled"}
    ready = ready_exercises()
    if not ready: raise core.Hold("no exercise has a sprite set yet: run --library <exercise>")
    n = sum(1 for e in hist if e.get("status") in ("scheduled", "made")) + 1
    for slot in slots_for(day):
        at = slot.strftime("%Y-%m-%dT%H:%M:%SZ")
        if at in taken: core.log(f"slot {at} already filled"); continue
        vote, vote_video = poll.forced(hist, ready)
        ex, angle = pick(hist, ready, vote)
        look = pick_look(hist, ex)
        ep_id = f"{day:%Y%m%d}-{slot:%H}-{ex}"
        recent = [e.get("title", "") for e in hist if e.get("title")]
        try:
            try: kw = seo.keywords(ex)
            except Exception as err: kw = []; core.log(f"  keywords skipped: {str(err)[:120]}")
            ep = writer.write(ep_id, ex, angle, n, recent, look=look, keywords=kw)
            make.build(ep_id)
            rep = qa.run(ep_id)
            if not rep["passed"]:
                raise core.Hold("QA failed: " + "; ".join(c["name"] for c in rep["checks"] if c["block"] and not c["ok"]))
        except core.Hold as h:
            record({"status": "held", "id": ep_id, "exercise": ex, "angle": angle, "reason": str(h), "at": dt.datetime.now(dt.timezone.utc).isoformat()})
            core.log(f"HELD {ep_id}: {h}"); continue
        entry = {"status": "made", "id": ep_id, "exercise": ex, "angle": angle, "look": look and look["id"], "title": ep["title"], "publish_at": at, "number": n,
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


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--library")
    a = ap.parse_args()
    if a.library:
        from . import library; library.build(a.library)
    else: run(a.dry_run)
