"""Search: what people actually type on YouTube, and captions YouTube can index.

  keywords(ex_id)  -> today's YouTube search suggestions for the exercise (free autocomplete endpoint, cached a day).
                      The writer must use one EXACT phrase in the description's first line and lead the tags with them;
                      the title carries the exercise name, so the Short ranks for the move people search for.
                      Search terms that already brought viewers to our Shorts (dqf.insights.search_terms, state/insights.json)
                      go first: search viewers watch longest, and a term that found us once can rank us again.
  srt(words)       -> an English caption track from the narration's word timings (uploaded with every Short:
                      YouTube indexes caption text for search, and it is exact because it comes from the script).
"""
import re, requests
from . import core
from .sprites import exercises

KW = core.STATE / "keywords.json"
SEEDS = ("{n}", "{n}s", "{n}s every day", "{n}s for beginners", "{n} form", "how to do {n}s", "{n}s a day", "{n} challenge",
         "{n}s at home", "{n}s workout", "{n} mistakes")
OFF_TOPIC = r"\b(drake|song|lyrics|reaction|meme|fitnessgram|pacer|tiktok|asmr|girl|girls|woman|women|kid|kids|cat|dog)\b"
# Not our audience (gamers under 30): search phrases for other groups pull the Short to the wrong viewers, who swipe away.
# "chair workout" / "bed workout" suggestions are full of these (2026-12-15, routine overhaul).
WRONG_AUDIENCE = r"\b(seniors?|elderly|older (adults?|people)|over (40|50|60|65|70)|grandma|grandpa|pregnan\w*|postpartum|prenatal|menopaus\w*)\b"
# Claims we never make: the routine writer rejects these words anywhere (rwriter.check), and the single writer/QA ban
# body-change promises, so a phrase like "bed workout for belly fat" must never reach a writer as a search phrase:
# copying it would break the rules and hold the Short.
CLAIMS = (r"\b(fat|belly|cellulite|slim\w*|weight|lose|losing|burn\w*|tone|toned|toning|shred\w*|flat stomach|love handles|"
          r"thigh gap|double chin|calories?|diet|detox)\b")


def usable(phrase):
    """A search phrase we may rank for: on-topic, for our audience, and free of claims we never make."""
    from .qa import BANNED
    s = phrase.strip().lower()
    if not s or re.search(OFF_TOPIC, s) or re.search(WRONG_AUDIENCE, s) or re.search(CLAIMS, s): return False
    return not any(re.search(b, s) for b in BANNED)


def rank(seeds):
    """Phrases suggested for several seeds rank first; unusable phrases are dropped."""
    score = {}
    for seed in seeds:
        for i, s in enumerate(suggest(seed)):
            s = s.strip().lower()
            if usable(s): score[s] = score.get(s, 0) + (10 - i)
    return [k for k, _ in sorted(score.items(), key=lambda kv: -kv[1])]


def suggest(q):
    try:
        r = requests.get("https://suggestqueries.google.com/complete/search", params=dict(client="firefox", ds="yt", q=q, hl="en", gl="US"), timeout=20)
        return r.json()[1] if r.ok else []
    except (requests.RequestException, ValueError, IndexError):
        return []


# Search terms that found us but want something else (2026-12-16: our top term was 'gods of pushups gameplay', 15 views:
# people looking for a video game, who swipe away from a workout; also 'diy push up board build'). Never rank for those,
# and never put another product's name in our description.
NOT_A_WORKOUT = r"\b(game|games|gameplay|gaming|walkthrough|playthrough|trailer|speedrun|mod|mods|let'?s play|diy|build|board|bar|machine|review|unboxing)\b"


def _squash(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def proven(name, terms=None, n=3, min_views=2):
    """Up to n search terms that already brought at least min_views viewers to our Shorts and name this exercise
    ('push ups for beginners' matches 'push-up'), most views first; only usable() workout searches (no game or gear
    searches). `terms` defaults to the last insights run."""
    if terms is None: terms = (core.load(core.STATE / "insights.json", {}) or {}).get("search_terms") or []
    key = _squash(name)
    out = []
    for t in sorted(terms, key=lambda t: -(t.get("views") or 0)):
        p = " ".join(str(t.get("term") or "").lower().split())
        if (t.get("views") or 0) < min_views or not p or not key or key not in _squash(p) or re.search(NOT_A_WORKOUT, p): continue
        if usable(p) and len(p) <= 60 and p not in out: out.append(p)
    return out[:n]


def with_proven(ranked, name, terms=None):
    """Today's suggestions with the proven terms in front (no duplicates)."""
    top = proven(name, terms)
    return top + [k for k in ranked if k not in top]


def keywords(ex_id, n=24):
    """Ranked search phrases for an exercise: terms that already found us first, then phrases suggested for several
    seeds. Suggestions are cached per day."""
    cache = core.load(KW, {}) or {}
    day = str(core.today())
    name = exercises()[ex_id]["name"].lower()
    if cache.get(day, {}).get(ex_id): return with_proven([k for k in cache[day][ex_id] if usable(k)], name)
    ranked = rank(seed.format(n=name) for seed in SEEDS)[:n]
    if ranked:
        cache = {d: v for d, v in cache.items() if d >= day}       # keep only today
        cache.setdefault(day, {})[ex_id] = ranked; core.save(KW, cache)
    return with_proven(ranked, name)


def _ts(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def srt(words, max_words=7):
    """Caption cues of up to 7 words, broken at sentence ends."""
    cues, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or w["w"].rstrip('"').endswith((".", "!", "?")):
            cues.append(cur); cur = []
    if cur: cues.append(cur)
    out = []
    for i, c in enumerate(cues, 1):
        end = c[-1]["t1"] + .15
        if i < len(cues): end = min(end, cues[i][0]["t0"] - .01)      # cues never overlap
        out.append(f"{i}\n{_ts(c[0]['t0'])} --> {_ts(max(end, c[0]['t0'] + .3))}\n{' '.join(w['w'] for w in c)}\n")
    return "\n".join(out)
