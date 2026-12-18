"""Traffic analysis: what makes our Shorts work, measured against @Workout4D, fed back into the writer.

  python -m dqf.insights              (runs inside the daily run too; ~$0.01 of Gemini)

Every run:
  ours        per published Short: views, engaged views (the share that did not swipe away straight off), average %
              viewed, likes/comments/shares per 1k views, subscribers gained, traffic sources (Shorts feed, search,
              browse...), and the RETENTION CURVE mapped onto our own timeline (hook, quest card, form, scan, fact,
              outro), so a drop is pinned to the scene that caused it;
  search      per Short: the search terms that found it vs the phrase we aimed it at (target_hit), and each term's
              avg % viewed (term_themes), so we learn which searches bring viewers who stay;
  benchmark   @Workout4D's last 50 uploads (public numbers only): views, like and comment rates, length, titles,
              upload hour, and their top 10 titles;
  analysis    Gemini compares the two and returns concrete changes: writer_notes (fed into every new script),
              scene fixes for the engine, title patterns, best upload hour, and which angle/look/exercise to lean on.
Output: state/insights.json (machine), docs/INSIGHTS.md (latest report), one line per run in docs/GROWTH.md.
"""
import datetime as dt, json, re, statistics
from . import core
from . import youtube as YT

RIVAL = "@Workout4D"
OUT = core.STATE / "insights.json"
SCENES = ("hook", "quest", "form", "scan", "fact", "reps", "outro")


def _iso_dur(s):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    return sum(int(x or 0) * k for x, k in zip(m.groups(), (3600, 60, 1))) if m else 0


def rival(handle=RIVAL, n=50):
    """Public numbers for the rival's latest uploads (Data API, ~3 quota units)."""
    ch = YT.call("GET", YT.API + "/channels", params=dict(part="contentDetails,statistics,snippet", forHandle=handle)).json().get("items", [])
    if not ch: return {}
    c = ch[0]; up = c["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [i["contentDetails"]["videoId"] for i in YT.call("GET", YT.API + "/playlistItems",
           params=dict(part="contentDetails", playlistId=up, maxResults=n)).json().get("items", [])]
    vids = YT.call("GET", YT.API + "/videos", params=dict(part="snippet,statistics,contentDetails", id=",".join(ids))).json().get("items", [])
    rows = []
    for v in vids:
        s = v.get("statistics", {}); views = int(s.get("viewCount", 0)) or 1
        rows.append({"title": v["snippet"]["title"], "views": views, "likes_per_1k": round(int(s.get("likeCount", 0)) / views * 1000, 1),
                     "comments_per_1k": round(int(s.get("commentCount", 0)) / views * 1000, 2), "seconds": _iso_dur(v["contentDetails"]["duration"]),
                     "hour_utc": int(v["snippet"]["publishedAt"][11:13]), "published": v["snippet"]["publishedAt"][:10]})
    longs = [r for r in rows if r["seconds"] > 180]
    rows = [r for r in rows if r["seconds"] <= 180]        # Shorts only: they also post long workouts
    rows.sort(key=lambda r: -r["views"])
    med = lambda k: statistics.median([r[k] for r in rows]) if rows else None
    return {"handle": handle, "subscribers": int(c["statistics"].get("subscriberCount", 0)), "videos_total": int(c["statistics"].get("videoCount", 0)),
            "median_views": med("views"), "median_likes_per_1k": med("likes_per_1k"), "median_comments_per_1k": med("comments_per_1k"),
            "median_seconds": med("seconds"), "shorts_in_last": f"{len(rows)} of {len(rows) + len(longs)}", "top": rows[:10], "upload_hours": sorted({r["hour_utc"] for r in rows})}


def _report(params):
    d = YT.call("GET", YT.ANALYTICS, params={"ids": "channel==MINE", **params}).json()
    cols = [c["name"] for c in d.get("columnHeaders", [])]
    return [dict(zip(cols, r)) for r in d.get("rows", [])]


def scene_marks(sp):
    """Where each scene starts (seconds), from a render spec of either format. dqf.qa saves this into qa.json, which is
    committed (spec.json and the in-memory timing are not), so insights can pin retention drops to scenes later."""
    D = sp.get("duration")
    if not D: return None
    m = [("hook", 0)]
    if sp.get("format") == "quest3d":                                # 3D format: hook, one scene per segment, the finale
        m += [(f"move{j + 1}", sg["t0"]) for j, sg in enumerate(sp.get("segs") or []) if sg.get("t0") is not None]
        if (sp.get("finale") or {}).get("t0") is not None: m.append(("finale", sp["finale"]["t0"]))
    elif sp.get("moves"):                                            # routine format: 3-4 moves, then the finale
        m += [(f"move{j + 1}", mv["t0"]) for j, mv in enumerate(sp["moves"]) if mv.get("t0") is not None]
        if (sp.get("finale") or {}).get("t0") is not None: m.append(("finale", sp["finale"]["t0"]))
    else:                                                            # single-exercise format
        if (sp.get("quest") or {}).get("t0") is not None: m.append(("quest", sp["quest"]["t0"]))
        if sp.get("reps"): m.append(("form", sp["reps"][0][0]))
        if (sp.get("scan") or {}).get("t0") is not None: m.append(("scan", sp["scan"]["t0"]))
        if (sp.get("fact") or {}).get("t0") is not None: m += [("fact", sp["fact"]["t0"]), ("reps", sp["fact"]["t1"])]
        if (sp.get("outro") or {}).get("t0") is not None: m.append(("outro", sp["outro"]["t0"]))
    m.sort(key=lambda x: x[1])
    return {"duration": round(D, 2), "marks": [[n, round(t, 2)] for n, t in m]}


# Fixed windows for Shorts rendered before qa.json carried scene marks: still shows WHEN people leave (the first 1.5-3 s
# is the hook, the number that decides feed reach).
WINDOWS = (("0-1.5 s", 0), ("1.5-3 s", 1.5), ("3-6 s", 3), ("6-10 s", 6), ("10-15 s", 10), ("15-20 s", 15), ("20 s-end", 20))


def _qa_duration(qa):
    for c in qa.get("checks", []):
        m = re.search(r"'dur': ([\d.]+)", c.get("detail", "")) or re.match(r"([\d.]+)s vs", c.get("detail", ""))
        if m: return float(m.group(1))
    return None


def _scenes(ep, qa=None):
    """Scene boundaries as (name, fraction of the video). Sources, best first: scene marks saved by QA, the single
    format's timing, fixed time windows over the QA-measured duration. Never raises (a routine episode's timing used to
    crash the whole insights run)."""
    qa = qa or {}
    try:
        s = qa.get("scenes")
        if s and s.get("duration"):
            D = s["duration"]; return [(n, round(t / D, 3)) for n, t in s["marks"] if t < D]
        T = ep.get("timing") or {}
        if T.get("duration") and T.get("reps_start") is not None and (ep.get("quest") or {}).get("reps"):
            D = T["duration"]; reps_end = T["reps_start"] + ep["quest"]["reps"] * T["rep"]
            marks = [("hook", 0), ("quest", T["hook_end"]), ("form", T["reps_start"])]
            if T.get("scan"): marks.append(("scan", T["scan"][0]))
            if T.get("fact"): marks += [("fact", T["fact"][0]), ("reps", T["fact"][1])]
            marks.append(("outro", reps_end))
            return [(n, round(t / D, 3)) for n, t in sorted(marks, key=lambda m: m[1])]
        D = (ep.get("timing") or {}).get("duration") or _qa_duration(qa)
        if D: return [(n, round(t / D, 3)) for n, t in WINDOWS if t < D]
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
        core.log(f"  scenes {ep.get('id')}: {str(e)[:100]}")
    return []


def watch_at(rows, frac):
    """Share of the audience still watching at a point of the video (audienceWatchRatio at the nearest sample)."""
    if not rows: return None
    r = min(rows, key=lambda r: abs(r["elapsedVideoTimeRatio"] - frac))
    return round(r["audienceWatchRatio"], 3)


def _curve(vid, start):
    try:
        return _report(dict(startDate=start, endDate=str(dt.date.today()), metrics="audienceWatchRatio,relativeRetentionPerformance",
                            dimensions="elapsedVideoTimeRatio", filters=f"video=={vid}"))
    except RuntimeError as e:
        core.log(f"  retention {vid}: {str(e)[:120]}"); return None


def retention(vid, ep, start, qa=None, rows=None):
    """Audience retention by scene: where people leave. Analytics only reports it once a video has some views."""
    rows = rows if rows is not None else _curve(vid, start)
    if not rows: return None
    return by_scene(rows, _scenes(ep, qa))


def by_scene(rows, sc):
    out = []
    for i, (name, f0) in enumerate(sc):
        f1 = sc[i + 1][1] if i + 1 < len(sc) else 1.0
        seg = [r for r in rows if f0 <= r["elapsedVideoTimeRatio"] <= f1]
        if not seg: continue
        out.append({"scene": name, "from": f0, "to": f1, "watch_start": round(seg[0]["audienceWatchRatio"], 3),
                    "watch_end": round(seg[-1]["audienceWatchRatio"], 3), "lost": round(seg[0]["audienceWatchRatio"] - seg[-1]["audienceWatchRatio"], 3),
                    "vs_similar": round(statistics.mean(r["relativeRetentionPerformance"] for r in seg), 3)})
    return out


def viewer_comments(comments, own, posted=0, public_count=None):
    """Comments (top-level + replies) by viewers: our own first comment and our replies do not count. `comments` is
    YT.comments() output [(author, text)]; if it could not be read (None), fall back to the public commentCount minus
    the comments we posted ourselves. Returns (comments, distinct commenters or None)."""
    if comments is None:
        return (max(int(public_count or 0) - posted, 0) if public_count is not None else None), None
    theirs = [a for a, _ in comments if not own or a != own]
    return len(theirs), len(set(theirs))


def ours(hist):
    now = dt.datetime.now(dt.timezone.utc)
    pub = [e for e in hist if e.get("status") == "scheduled" and e.get("video")
           and dt.datetime.fromisoformat(e["publish_at"].replace("Z", "+00:00")) < now - dt.timedelta(hours=20)]
    if not pub: return []
    ids = [e["video"] for e in pub]; start = min(e["publish_at"][:10] for e in pub)
    st = YT.stats(ids); an = YT.analytics(ids, start)
    try:
        src = _report(dict(startDate=start, endDate=str(dt.date.today()), metrics="views", dimensions="video,insightTrafficSourceType",
                           filters="video==" + ",".join(ids[:200]), maxResults=200))
    except RuntimeError: src = []
    try: own, _ = YT.my_channel()
    except Exception: own = None
    posted = {}
    for e in hist:
        if e.get("status") == "commented" and e.get("video"): posted[e["video"]] = posted.get(e["video"], 0) + 1
    rows = []
    for e in pub:
        v = e["video"]; s = st.get(v, {}); a = an.get(v, {}); views = s.get("viewCount", 0) or 0
        ep = core.load(core.ROOT / "episodes" / e["id"] / "episode.json", {}) or {}
        qa = core.load(core.ROOT / "episodes" / e["id"] / "qa.json", {}) or {}
        k = lambda n: round(n / views * 1000, 1) if views else None
        curve = _curve(v, e["publish_at"][:10]) if views >= 30 else None
        D = (qa.get("scenes") or {}).get("duration") or (ep.get("timing") or {}).get("duration") or _qa_duration(qa)
        try: cm = YT.comments(v, pages=2) if own else None
        except Exception: cm = None
        n_com, n_who = viewer_comments(cm, own, posted.get(v, 0), s.get("commentCount", 0))
        srcs = {r["insightTrafficSourceType"]: r["views"] for r in src if r.get("video") == v}
        rows.append({"video": v, "id": e["id"], "title": e.get("title"), "angle": e.get("angle"), "look": e.get("look"), "exercise": e.get("exercise"),
                     "format": e.get("format") or ep.get("format") or "single", "seconds": D,
                     "published": e["publish_at"], "views": views, "engaged_ratio": round(a["engagedViews"] / a["views"], 3) if a.get("engagedViews") and a.get("views") else None,
                     "avg_pct": round(a["averageViewPercentage"], 1) if a.get("averageViewPercentage") is not None else None,
                     "avg_seconds": a.get("averageViewDuration"),
                     "kept_3s": watch_at(curve, 3 / D) if curve and D else None,
                     "search_share": round(srcs.get("YT_SEARCH", 0) / sum(srcs.values()), 2) if sum(srcs.values()) else None,
                     "likes_per_1k": k(s.get("likeCount", 0)), "comments_per_1k": k(n_com) if n_com is not None else None,
                     "viewer_comments": n_com, "commenters": n_who, "shares_per_1k": k(a.get("shares", 0)),
                     "subs": a.get("subscribersGained", 0), "hook": " / ".join(l["text"] for l in ep.get("hook", {}).get("lines", [])),
                     "sources": srcs, "search_phrase": ep.get("search_phrase"),
                     "retention": retention(v, ep, None, qa=qa, rows=curve) if curve else None})
    return rows


def search_terms(hist, n=25):
    """What viewers typed into YouTube search before watching one of our Shorts (Analytics, channel-wide, top n by
    views, one request). Search viewers keep watching longest (up to 61% viewed vs ~46% from the feed), so the terms
    that already found us are the phrases most worth ranking for again: seo.keywords puts them first for the writer.
    YouTube leaves out rare terms for privacy, so this stays empty until a term has a few views. Never raises."""
    days = [e["publish_at"][:10] for e in hist if e.get("status") == "scheduled" and e.get("video") and e.get("publish_at")]
    if not days: return []
    try:
        rows = _report(dict(startDate=min(days), endDate=str(dt.date.today()), metrics="views", dimensions="insightTrafficSourceDetail",
                            filters="insightTrafficSourceType==YT_SEARCH", sort="-views", maxResults=n))
    except RuntimeError as e:
        core.log(f"  search terms unavailable: {str(e)[:160]}"); return []
    out = {}
    for r in rows:
        t = " ".join(str(r.get("insightTrafficSourceDetail") or "").lower().split())
        if t: out[t] = out.get(t, 0) + int(r.get("views") or 0)
    return [{"term": t, "views": v} for t, v in sorted(out.items(), key=lambda kv: -kv[1])]


def _norm(s):
    """'Push-Ups at home' == 'push ups at home' == 'pushup at home' -> 'pushupathome' (plural s dropped per word)."""
    return "".join(re.sub(r"(?<=[a-z]{2})s$", "", w) for w in re.findall(r"[a-z0-9]+", str(s or "").lower()))


def target_hit(phrase, terms):
    """True when a search term that brought viewers to the Short contains the phrase we aimed it at (its description's
    first line / title search phrase), None when the Short had no search terms to judge by."""
    k = _norm(phrase)
    if not terms or not k: return None                # nothing to judge by, or the Short was not aimed at a phrase
    return any(k in _norm(t["term"]) for t in terms)


def search_by_short(rows, n=10):
    """For every Short that got YouTube search views: the terms that brought them (one Analytics request per Short,
    top n) and whether its targeted search_phrase was one of them. The channel-wide list (search_terms) cannot say which
    Short a term found or whether the viewers it brought kept watching; this can. Adds 'search_terms' and 'target_hit'
    to each row in place; never raises."""
    for x in rows:
        if not (x.get("sources") or {}).get("YT_SEARCH"): continue
        try:
            got = _report(dict(startDate=x["published"][:10], endDate=str(dt.date.today()), metrics="views", dimensions="insightTrafficSourceDetail",
                               filters=f"video=={x['video']};insightTrafficSourceType==YT_SEARCH", sort="-views", maxResults=n))
        except RuntimeError as e:
            core.log(f"  search terms for {x['video']} unavailable: {str(e)[:120]}"); continue
        terms = {}
        for r in got:
            t = " ".join(str(r.get("insightTrafficSourceDetail") or "").lower().split())
            if t: terms[t] = terms.get(t, 0) + int(r.get("views") or 0)
        x["search_terms"] = [{"term": t, "views": v} for t, v in sorted(terms.items(), key=lambda kv: -kv[1])]
        x["target_hit"] = target_hit(x.get("search_phrase"), x["search_terms"])
    return rows


def term_themes(rows, n=15):
    """Search terms across our Shorts with the average % viewed of the Shorts they brought viewers to (weighted by the
    term's views on each Short): the terms whose viewers stay are the phrases worth ranking for again."""
    agg = {}
    for x in rows:
        for t in x.get("search_terms") or []:
            a = agg.setdefault(t["term"], {"term": t["term"], "views": 0, "shorts": 0, "_w": 0, "_p": 0.0})
            a["views"] += t["views"]; a["shorts"] += 1
            if x.get("avg_pct") is not None: a["_w"] += t["views"]; a["_p"] += t["views"] * x["avg_pct"]
    out = []
    for a in sorted(agg.values(), key=lambda a: (-a["views"], a["term"]))[:n]:
        w, p = a.pop("_w"), a.pop("_p")
        out.append({**a, "avg_pct": round(p / w, 1) if w else None})
    return out


SYS = """You are the growth analyst for "Daily Quest Fit", a YouTube Shorts channel: home workouts as video-game quests
(gamer/nerd audience, under 30), competing with @Workout4D. You get our per-Short numbers (with retention per scene) and the
rival's public numbers. Be concrete and evidence-led; say when the data is too thin to conclude. Never suggest fat-loss,
timeline or medical claims, fake numbers, or clickbait that the video does not deliver."""


def analyse(our, riv, hist, terms=()):
    S, STR, A, NUM = core.S, core.STR, core.A, core.NUM
    schema = S({"summary": STR, "verdict_vs_rival": STR, "writer_notes": A(STR), "scene_fixes": A(STR),
                "title_patterns": A(STR), "best_hour_utc": NUM, "lean_into": A(STR), "stop_doing": A(STR), "confidence": STR})
    prompt = f"""Our Shorts so far (newest last; engaged_ratio = share of views that did not swipe away at once;
retention = audience watch ratio per scene (or per time window like '0-1.5 s' for older Shorts), 'lost' = share of viewers
who left during that scene, vs_similar > 0.5 = better than similar Shorts; kept_3s = audience watch ratio at 3 s;
search_share = share of views from YouTube search; comments_per_1k / viewer_comments / commenters count VIEWERS only
(our own pinned first comment and our replies are excluded, so 0 means no viewer has commented yet); format = single (one exercise) or routine (3-4 moves)):
{json.dumps(our[-30:], ensure_ascii=False)}

Rival {RIVAL} (public data, their Shorts among the last 50 uploads, top 10 shown; they use fat-loss claims we must NOT copy):
{json.dumps(riv, ensure_ascii=False)}

What viewers typed into YouTube search before watching us (all our Shorts, views; searches for a video game, gear or
unrelated topics are wrong-intent viewers: never suggest using another game's or product's name):
{json.dumps(list(terms)[:25], ensure_ascii=False)}
Per Short, each row above also has search_phrase (the phrase we aimed it at), search_terms (what actually found it) and
target_hit (did the aimed phrase bring viewers). Search terms with the avg % viewed of the Shorts they found:
{json.dumps(term_themes(our), ensure_ascii=False)}

Our Shorts so far: {len([e for e in hist if e.get('status') == 'scheduled'])} scheduled/published. Our scenes in order:
hook (thumbnail frame + spoken hook, first ~1.5 s), quest (quest card), form (reps start, form cues), scan (muscle scan),
fact (lore card), reps, outro (quest complete + CTA). Angles we rotate: transformation, gamer, mistake, science, challenge, patch (form fix as game patch notes).

Return:
- summary: 2-3 sentences on how we are doing and why.
- verdict_vs_rival: one sentence, honest.
- writer_notes: up to 6 short instructions for the script writer (titles, hooks, narration, CTA), each testable.
- scene_fixes: up to 4 changes to the video itself, naming the scene.
- title_patterns: up to 4 patterns that work for the rival or for us, as templates.
- best_hour_utc: the upload hour to use (0-23) or -1 if unclear.
- lean_into / stop_doing: angles, looks, exercises or habits.
- confidence: low / medium / high (low while we have under ~10 Shorts with 500+ views)."""
    r, _ = core.ask(core.CFG["models"]["text"], prompt, schema=schema, system=SYS, temperature=.3)
    return r


IDEAS = core.STATE / "ideas.json"
FORMAT = """Current format (since 2026-12-18, ~20-25 s, 1080x1920): a 3D cel-shaded hero (Blender clips) in a dark arena.
Frame 0 = thumbnail headline + LV.1 vs LV.99 figures and a spoken hook; then 2-4 move segments with a numbered title,
muscle chips, sets/reps chips, callouts that follow the body and karaoke captions; a finale grid of all moves with a
SAVE line and an animated SUBSCRIBE button. Kinds rotate: 3-move routine for a gamer moment (queue popped...), squat
form check (3 red WRONG mistakes + the green slow-mo fix), slow-mo x-ray squat. First comment asks one question."""


def freeze_note(claude_md=None):
    """The owner's 'OVERHAUL IN PROGRESS' section of CLAUDE.md (empty when there is none). While it is there the
    improvement task may not touch the engine/writer/sound, so ideas for those can't be built and only pile up."""
    if claude_md is None:
        try: claude_md = (core.ROOT / "CLAUDE.md").read_text(encoding="utf8")
        except OSError: return ""
    m = re.search(r"^## OVERHAUL IN PROGRESS.*?(?=^## |\Z)", claude_md, re.S | re.M)
    return m.group(0).strip() if m else ""


_STOP = set("with that this from into each their your when then than over under across such like during after before using "
            "which while upon them they only more most every final first last daily quest quests video short shorts viewer "
            "viewers render display add implement screen canvas".split())


def _words(s):
    return {re.sub(r"(ing|ed|es|s)$", "", w) for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 3 and w not in _STOP}


def similar(a, b):
    """Share of the shorter idea's content words found in the other one (0..1)."""
    A, B = _words(a), _words(b)
    return len(A & B) / max(1, min(len(A), len(B)))


DUPE = .6        # measured on the backlog 2026-12-17: real re-proposals score .31-.38, unrelated pairs up to .31, so
                 # code only drops near-verbatim rewordings; the prompt (full built list) does the rest


def brainstorm_prompt(book, our, riv, n=5, claude_md=None):
    ideas = book.get("ideas", [])
    cut = lambda i: i["idea"][:160]
    built = [cut(i) for i in ideas if i.get("status") == "done"]                  # ALL of them: the old [-60:] window let
    rejected = [cut(i) for i in ideas if i.get("status") == "rejected"][-20:]     # the 12-06 Boss HP bar be proposed again
    backlog = [cut(i) for i in ideas if i.get("status") in ("new", "doing")][-40:]
    freeze = freeze_note(claude_md)
    scope = ("Each idea must be doable by code in our pipeline (script writer, canvas engine, sound, thumbnail, upload/SEO, comments).")
    if freeze:
        scope = ("RIGHT NOW the video format is being rebuilt by the owner (note below). Until that note is gone the daily improvement "
                 "task may NOT change the canvas engine, the script writer, the sound or the sprites, so ideas for those cannot be built. "
                 "Give ideas it CAN build and that will still work after the rebuild: search/SEO (titles' search phrases, description "
                 "lines, tags, hashtags, captions, playlists), upload settings, the first/pinned comment and replies, the series, "
                 "insights and measurement. Set 'where' to one of: seo, upload, comments, series, insights.\nOwner's note:\n" + freeze[:1500])
    return f"""Brainstorm {n} NEW, concrete ideas to make our Shorts more engaging (stay to the end, rewatch, comment,
share, subscribe, follow a series) or easier to find in YouTube search. Think like a top Shorts creator for gamers and nerds under 30.
{FORMAT}
Our numbers (may be empty early on): {json.dumps(our[-10:], ensure_ascii=False)[:6000]}
Rival @Workout4D Shorts benchmark: {json.dumps({k: riv.get(k) for k in ('median_views', 'median_likes_per_1k', 'median_seconds', 'top')}, ensure_ascii=False)[:3000]}
Already BUILT and live (never propose these again, not reworded, not 'for another scene', not as a variant): {built}
Rejected before: {rejected}
Already in our backlog (do not repeat or rephrase): {backlog}
{scope}
Honest only: no fake numbers, no fat-loss claims, no engagement bait that YouTube penalises like 'like if...' spam.
For each: idea (one sentence), where (writer/engine/sound/thumbnail/seo/upload/comments/series/insights), why (the viewer
psychology), effort (S/M/L), test (how we would know it worked, with which metric)."""


def add_ideas(book, ideas, day, n=5):
    """Append new ideas, skipping near-verbatim repeats of any idea already in the book (or of each other)."""
    added = []
    for i in ideas[:n]:
        if not i.get("idea"): continue
        if any(similar(i["idea"], x["idea"]) >= DUPE for x in book["ideas"]):
            core.log(f"  brainstorm: dropped a repeat: {i['idea'][:80]}"); continue
        x = {**i, "day": day, "status": "new"}
        book["ideas"].append(x); added.append(x)
    return added


def write_ideas_doc(book):
    L = ["# Engagement ideas backlog", "", "Brainstormed daily by `dqf.insights.brainstorm` (Gemini). The daily Claude improvement task",
         "picks the best `new` idea, builds it, tests it and marks it `done` (or `rejected` with a reason) in state/ideas.json.", ""]
    for st in ("new", "doing", "done", "rejected"):
        rows = [i for i in book["ideas"] if i.get("status") == st]
        if not rows: continue
        L += [f"## {st.title()} ({len(rows)})", "", "| Day | Idea | Where | Effort | Test |", "|---|---|---|---|---|"]
        L += [f"| {i['day']} | {i['idea'].replace('|', '/')} | {i['where']} | {i['effort']} | {i['test'].replace('|', '/')} |" for i in rows[-40:]]
        L.append("")
    (core.ROOT / "docs/IDEAS.md").write_text("\n".join(L), encoding="utf8")


def brainstorm(our, riv, n=5):
    """Every day: new ways to make viewers stay, comment, share and subscribe. Ideas are kept in a backlog that the
    daily Claude improvement task works through (docs/IDEAS.md); built, rejected and listed ideas are not repeated, and
    while the owner's format overhaul freezes the engine/writer, only ideas the task can build are asked for."""
    S, STR, A = core.S, core.STR, core.A
    book = core.load(IDEAS, {"ideas": []}) or {"ideas": []}
    r, _ = core.ask(core.CFG["models"]["text"], brainstorm_prompt(book, our, riv, n), system=SYS, temperature=.9, schema=S({"ideas": A(S({
        "idea": STR, "where": STR, "why": STR, "effort": STR, "test": STR}))}))
    added = add_ideas(book, r.get("ideas", []), str(core.today()), n)
    core.save(IDEAS, book)
    write_ideas_doc(book)
    core.log(f"brainstorm: {len(added)} new engagement ideas")
    return r


def run(hist=None):
    if not YT.connected(): core.log("insights: YouTube not connected"); return None
    hist = hist if hist is not None else core.history()
    try: riv = rival()
    except RuntimeError as e: riv = {}; core.log(f"  rival numbers unavailable: {str(e)[:160]}")
    our = ours(hist)
    if not our and not riv: return None
    search_by_short(our)
    terms = search_terms(hist) if our else []
    r = analyse(our, riv, hist, terms) if our else {"summary": "No published Shorts yet: benchmark only.", "writer_notes": [], "confidence": "low"}
    out = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "ours": our, "rival": riv, "search_terms": terms, **r}
    core.save(OUT, out)
    try: brainstorm(our, riv)
    except Exception as e: core.log(f"  brainstorm skipped: {str(e)[:160]}")
    _write_docs(out)
    core.log(f"insights: {len(our)} of ours vs {RIVAL} ({r.get('confidence')} confidence)")
    return out


def _worst(ret):
    ret = [r for r in ret or [] if r.get("lost") is not None]
    if not ret: return "-"
    w = max(ret, key=lambda r: r["lost"])
    return f"{w['scene']} (-{round(w['lost'] * 100)}%)"


def _row(x):
    f = lambda v, pct=False: "-" if v is None else (f"{round(v * 100)}%" if pct else f"{v:g}" if isinstance(v, (int, float)) else str(v))
    return (f"| {(x.get('title') or '').replace('|', '/')} | {x.get('format') or 'single'} | {f(x.get('seconds'))} | {x.get('views', 0)} | "
            f"{f(x.get('engaged_ratio'))} | {f(x.get('kept_3s'), True)} | {f(x.get('avg_pct'))} | {f(x.get('search_share'), True)} | "
            f"{f(x.get('likes_per_1k'))} | {f(x.get('comments_per_1k'))} | {x.get('subs', 0)} | {_worst(x.get('retention'))} |")


def search_docs(rows):
    """'Search: aimed vs found' per Short + term themes with the % viewed they brought, for docs/INSIGHTS.md."""
    got = [x for x in rows if x.get("search_terms") is not None]
    if not got: return []
    c = lambda s: str(s or "-").replace("|", "/")
    L = ["## Search: aimed vs found", "",
         "Per Short: the phrase we aimed it at (description line 1), whether a search with that phrase brought viewers, and the "
         "terms that did (views). Term themes: avg % viewed of the Shorts each term brought viewers to (weighted by its views).", "",
         "| Short | Aimed at | Hit | Search views | Terms that found it |", "|---|---|---|---|---|"]
    for x in got[-15:]:
        hit = {True: "yes", False: "no", None: "-"}[x.get("target_hit")]
        terms = ", ".join(f"{t['term']} ({t['views']})" for t in x["search_terms"][:5]) or "hidden (rare terms)"
        L.append(f"| {c(x.get('title'))} | {c(x.get('search_phrase'))} | {hit} | {(x.get('sources') or {}).get('YT_SEARCH', 0)} | {c(terms)} |")
    th = term_themes(rows)
    if th:
        L += ["", "| Term | Views | Shorts | Avg % viewed |", "|---|---|---|---|"]
        L += [f"| {c(t['term'])} | {t['views']} | {t['shorts']} | {'-' if t['avg_pct'] is None else t['avg_pct']} |" for t in th]
    return L + [""]


def _write_docs(o):
    riv = o.get("rival") or {}
    L = [f"# Insights ({o['at'][:16]} UTC)", "", "Written by `python -m dqf.insights` (daily run). The writer reads `writer_notes`.", "",
         f"**Summary:** {o.get('summary', '')}", "", f"**Vs {RIVAL}:** {o.get('verdict_vs_rival', '-')}  (confidence: {o.get('confidence')})", ""]
    if o.get("ours"):
        L += ["## Our Shorts", "", "Kept 3 s = audience watch ratio at 3 s (over 100% = viewers looping back); Search = share of views from YouTube search; Comments/1k = viewer comments only (our own first comment excluded); Worst = the scene "
              "(or time window) that lost the most viewers.", "",
              "| Short | Format | s | Views | Engaged | Kept 3 s | Avg % | Search | Likes/1k | Comments/1k | Subs | Worst |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for x in o["ours"][-15:]:
            L.append(_row(x))
        L.append("")
    if riv:
        L += [f"## {RIVAL} benchmark", "", f"{riv.get('subscribers'):,} subscribers, {riv.get('videos_total')} videos. Median of their Shorts among the last 50 uploads ({riv.get('shorts_in_last')}): "
              f"{riv.get('median_views'):,} views, {riv.get('median_likes_per_1k')} likes/1k, {riv.get('median_seconds')} s long.", "",
              "| Top titles | Views | Likes/1k | s |", "|---|---|---|---|"]
        L += [f"| {t['title'].replace('|', '/')} | {t['views']:,} | {t['likes_per_1k']} | {t['seconds']} |" for t in riv.get("top", [])]
        L.append("")
    if o.get("ours"):
        L += ["## Search terms that found us", "",
              "What viewers typed into YouTube search before watching one of our Shorts (all Shorts, top 25; YouTube hides rare terms). "
              "The ones that name today's exercise and pass seo.usable() go FIRST in the writer's search phrases.", ""]
        if o.get("search_terms"):
            L += ["| Search term | Views |", "|---|---|"] + [f"| {t['term'].replace('|', '/')} | {t['views']} |" for t in o["search_terms"]]
        else: L.append("None reported yet.")
        L.append("")
        L += search_docs(o["ours"])
    try:
        from . import learn; L += learn.hook_table()
    except Exception as e: core.log(f"  hook table skipped: {str(e)[:120]}")
    for k, h in (("writer_notes", "Writer notes (applied automatically)"), ("scene_fixes", "Scene fixes (for the weekly improvement pass)"),
                 ("title_patterns", "Title patterns"), ("lean_into", "Lean into"), ("stop_doing", "Stop doing")):
        if o.get(k): L += [f"## {h}", ""] + [f"- {x}" for x in o[k]] + [""]
    (core.ROOT / "docs/INSIGHTS.md").write_text("\n".join(L), encoding="utf8")
    g = core.ROOT / "docs/GROWTH.md"
    if not g.exists(): g.write_text("# Growth log\n\nOne line per insights run (newest last). Full report: docs/INSIGHTS.md.\n\n", encoding="utf8")
    tot = sum(x["views"] for x in o.get("ours", []))
    with g.open("a", encoding="utf8") as f:
        f.write(f"- {o['at'][:10]}: {len(o.get('ours', []))} Shorts, {tot:,} views total; {o.get('summary', '')[:220]}\n")


if __name__ == "__main__":
    run()
