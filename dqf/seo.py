"""Search: what people actually type on YouTube, and captions YouTube can index.

  keywords(ex_id)  -> today's YouTube search suggestions for the exercise (free autocomplete endpoint, cached a day).
                      The writer must use one EXACT phrase in the description's first line and lead the tags with them;
                      the title carries the exercise name, so the Short ranks for the move people search for.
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


def keywords(ex_id, n=24):
    """Ranked search phrases for an exercise: phrases suggested for several seeds rank first. Cached per day."""
    cache = core.load(KW, {}) or {}
    day = str(core.today())
    if cache.get(day, {}).get(ex_id): return [k for k in cache[day][ex_id] if usable(k)]
    name = exercises()[ex_id]["name"].lower()
    ranked = rank(seed.format(n=name) for seed in SEEDS)[:n]
    if ranked:
        cache = {d: v for d, v in cache.items() if d >= day}       # keep only today
        cache.setdefault(day, {})[ex_id] = ranked; core.save(KW, cache)
    return ranked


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
