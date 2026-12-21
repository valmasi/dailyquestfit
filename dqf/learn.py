"""Learning loop: pull numbers for published Shorts and steer the angle mix toward what works.

Score per video (once it is 48 h old) = 0.4 * reach (views vs the channel median) + 0.25 * average % viewed
+ 0.2 * engaged share (views that did not swipe away) + 0.15 * engagement (likes+comments+shares per 100 views). Angles are chosen by Thompson-style sampling
over their scores, with a floor so every angle keeps being tested. Numbers go to state/metrics.json;
docs/GROWTH.md is written by the weekly review task, not here.
"""
import datetime as dt, random, statistics
from . import core
from .writer import ANGLES, HOOKS

METRICS = core.STATE / "metrics.json"


def update(hist):
    from . import youtube as YT
    vids = [e for e in hist if e.get("status") == "scheduled" and e.get("video")]
    old = [e for e in vids if dt.datetime.fromisoformat(e["publish_at"].replace("Z", "+00:00")) < dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=48)]
    if not old: return {}
    ids = [e["video"] for e in old]
    st = YT.stats(ids)
    an = YT.analytics(ids, min(e["publish_at"][:10] for e in old))
    m = core.load(METRICS, {})
    ours = {}                                    # our own first comment is in commentCount: it is not viewer engagement
    for e in hist:
        if e.get("status") == "commented" and e.get("video"): ours[e["video"]] = ours.get(e["video"], 0) + 1
    for e in old:
        v = e["video"]; s = st.get(v, {}); a = an.get(v, {})
        m[v] = {"id": e["id"], "angle": e.get("angle"), "exercise": e.get("exercise"), "title": e.get("title"),
                "views": s.get("viewCount", 0), "likes": s.get("likeCount", 0), "comments": max(s.get("commentCount", 0) - ours.get(v, 0), 0),
                "avg_pct": a.get("averageViewPercentage"), "shares": a.get("shares", 0), "subs": a.get("subscribersGained", 0),
                "engaged": (a["engagedViews"] / a["views"]) if a.get("engagedViews") and a.get("views") else None, "look": e.get("look"),
                "hook": e.get("hook"),
                "at": str(core.today())}
    med = statistics.median([x["views"] for x in m.values()] or [1]) or 1
    for x in m.values():
        reach = min(3, x["views"] / med) / 3
        watch = min(1.5, (x["avg_pct"] or 50) / 100) / 1.5
        eng = min(1, (x["likes"] + x["comments"] + x.get("shares", 0)) / max(1, x["views"]) * 100 / 8)
        stay = x.get("engaged") if x.get("engaged") is not None else .5      # Shorts: not swiping away is the first gate
        x["score"] = round(.4 * reach + .25 * watch + .2 * stay + .15 * eng, 3)
    core.save(METRICS, m)
    core.log(f"learning: {len(m)} videos scored")
    return m


def choose_angle(hist):
    m = core.load(METRICS, {})
    by = {a: [x["score"] for x in m.values() if x.get("angle") == a and "score" in x] for a in ANGLES}
    recent = [e.get("angle") for e in hist if e.get("status") in ("scheduled", "made")][-2:]
    best, pick = -1, None
    for a, sc in by.items():
        mean = statistics.mean(sc) if sc else .5           # untested angles look average, so they get tried
        draw = random.gauss(mean, .25 / (1 + len(sc)) ** .5)
        if a in recent: draw -= .15                         # variety: don't repeat the last two angles
        if draw > best: best, pick = draw, a
    return pick


# Hook experiments (2026-12-13, owner request): the hook pattern is scored ONLY on engaged share (viewed vs swiped away in
# the feed), the number a hook moves; reach and likes depend on much more. Untested patterns look like the channel's
# average plus a bonus, so each is tried early; a pattern is not used twice in a row while others are close.
HOOK_SD = .12


def hook_scores(m=None):
    m = m if m is not None else core.load(METRICS, {})
    return {h: [x["engaged"] for x in m.values() if x.get("hook") == h and x.get("engaged") is not None] for h in HOOKS}


def choose_hook(hist, rng=random, allowed=None):
    """allowed: the patterns this Short can honestly pay off (3D routines and x-rays show no mistake; 2026-12-21)."""
    by = {h: vs for h, vs in hook_scores().items() if not allowed or h in allowed}
    allv = [v for vs in hook_scores().values() for v in vs]
    base = statistics.mean(allv) if allv else .3
    last = [e.get("hook") for e in hist if e.get("status") in ("scheduled", "made") and e.get("hook")][-1:]
    best, pick = -9, None
    for h, vs in by.items():
        mean = statistics.mean(vs) if vs else base + .05
        draw = rng.gauss(mean, HOOK_SD / (1 + len(vs)) ** .5)
        if h in last: draw -= .03
        if draw > best: best, pick = draw, h
    return pick


def hook_table():
    """Markdown lines for docs/INSIGHTS.md: which hook pattern keeps feed viewers."""
    by = hook_scores()
    L = ["## Hook experiments (engaged share = viewed vs swiped away)", "", "| Hook pattern | Shorts scored | Engaged share |", "|---|---|---|"]
    for h, vs in sorted(by.items(), key=lambda kv: -(statistics.mean(kv[1]) if kv[1] else -1)):
        L.append(f"| {h} | {len(vs)} | {round(statistics.mean(vs), 3) if vs else '-'} |")
    return L + [""]
