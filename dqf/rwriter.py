"""Writes episodes/<id>/episode.json for a ROUTINE Short (format: routine; see dqf/routine.py).

Gemini writes only the packaging (titles, hook, call-outs, description) inside hard limits checked in code; moves,
muscles, times and sets come from data/moves.yml + data/exercises.yml, settings and the honest goal from
data/routines.yml. One retry on rule breaks. ~$0.005.
"""
import json, re
from . import core
from .sprites import exercises
from .qa import BANNED
from .writer import SYSTEM

KW = core.STATE / "keywords.json"


def keywords(tid, t):
    """YouTube search phrases for the theme (cached per day like seo.keywords)."""
    from .seo import suggest, OFF_TOPIC
    cache = core.load(KW, {}) or {}; day = str(core.today()); key = f"routine:{tid}"
    if cache.get(day, {}).get(key): return cache[day][key]
    score = {}
    for seed in t.get("search_seeds", []):
        for i, s in enumerate(suggest(seed)):
            s = s.strip().lower()
            if re.search(OFF_TOPIC, s) or any(re.search(b, s) for b in BANNED): continue
            score[s] = score.get(s, 0) + (10 - i)
    ranked = [k for k, _ in sorted(score.items(), key=lambda kv: -kv[1])][:24]
    if ranked:
        cache = {d: v for d, v in cache.items() if d >= day}; cache.setdefault(day, {})[key] = ranked; core.save(KW, cache)
    return ranked


def _words(s): return len(re.findall(r"[A-Za-z0-9'-]+", s))


def check(o, moves, kw):
    errs = []
    lim = {"narration_hook": 7, "narration_finale": 11}
    for k, n in lim.items():
        if _words(o[k]) > n: errs.append(f"{k} has {_words(o[k])} words (max {n})")
    if len(o["callouts"]) != len(moves): errs.append(f"callouts must have exactly {len(moves)} lines, one per move in order")
    for i, (c, m) in enumerate(zip(o["callouts"], moves)):
        name = exercises()[m]["name"].lower().split()[-1].rstrip("s")
        if _words(c) > 6: errs.append(f"callout {i + 1} has {_words(c)} words (max 6)")
        if name.replace("-", " ") not in c.lower().replace("-", " "): errs.append(f"callout {i + 1} must say the move name ({exercises()[m]['name']})")
    if "subscrib" not in o["narration_finale"].lower() or "save" not in o["narration_finale"].lower():
        errs.append("narration_finale must ask them to SAVE the routine and SUBSCRIBE")
    if not (20 <= len(o["title"]) <= 60): errs.append(f"title must be 20-60 characters (is {len(o['title'])})")
    for k, n in (("hook_small", 22), ("hook_big", 18), ("header_1", 22), ("header_2", 16), ("save_line", 26)):
        if len(o[k]) > n: errs.append(f"{k} max {n} characters")
    if kw:
        sp = (o.get("search_phrase") or "").lower().strip()
        if sp not in kw: errs.append(f"search_phrase must be one of the given phrases exactly (got {sp!r})")
        elif sp not in o["description"].split("\n")[0].lower(): errs.append("the first line of the description must contain the search phrase word for word")
    allt = " ".join(str(v) for v in o.values()).lower()
    hits = [b for b in BANNED if re.search(b, allt)]
    if hits: errs.append(f"banned claims: {hits}")
    if re.search(r"\b(fat|belly fat|slim|weight loss|lose weight|tone up|burn)\b", allt): errs.append("no fat/slimming/weight-loss words at all")
    return errs


def write(ep_id, tid, moves, number, recent_titles=(), look=None):
    from .routine import themes
    t = themes().get(tid) or {"title_seed": "Full Body Quest", "setting_line": "NO EQUIPMENT", "benefit": "a stronger body", "search_seeds": ["home workout"]}
    kw = keywords(tid, t)
    M = [{"name": exercises()[m]["name"], "muscles": exercises()[m]["primary"], "cues": exercises()[m].get("cues", [])[:3],
          **(exercises()[m].get("label") or {"time": "30 SEC", "sets": "x3"})} for m in moves]
    S, STR, A = core.S, core.STR, core.A
    schema = S({"title": STR, "hook_small": STR, "hook_big": STR, "header_1": STR, "header_2": STR, "narration_hook": STR,
                "callouts": A(STR), "narration_finale": STR, "save_line": STR, "description": STR, "tags": A(STR),
                "first_comment": STR, "search_phrase": STR})
    look_line = f" Both thumbnail figures wear a {look['name']} (BEFORE is a funny mess, AFTER the confident glow-up)." if look else ""
    prompt = f"""Write the packaging for Daily Quest #{number}: a ROUTINE Short with {len(M)} different moves, shown one after another.
Theme: {t['title_seed']} ({t['setting_line']}). Honest benefit: {t['benefit']}.
Moves in order (names, muscles, time/sets are fixed): {json.dumps(M)}
The style that gets views on Shorts (copy the STRUCTURE, never the claims): relatable low-effort setting in the title
("Too Cold To Leave Bed?", "In Your Gaming Chair", "Before Ranked"), a clear promise of what the routine trains, numbered moves.
Thumbnail: BEFORE LV.1 (thin, funny) vs AFTER LV.99 (strong).{look_line}
Recent titles to avoid repeating: {list(recent_titles)[-8:]}
Search phrases people type on YouTube today: {kw[:20]}
Write:
- title: 20-60 chars, catchy, names the setting or body area trained + routine framing (e.g. "Gamer Posture Reset: 4 Moves At The Wall").
- hook_small (<=22 chars) + hook_big (<=18 chars): the thumbnail headline, ALL CAPS.
- header_1 (<=22 chars) + header_2 (<=16 chars): the in-video title on top, ALL CAPS (e.g. "TOO COLD TO LEAVE BED?" / "CORE QUEST").
- narration_hook: <=7 words, spoken over the thumbnail, makes them stay.
- callouts: exactly {len(M)} lines, <=6 words each, one per move IN ORDER, each says the move name (e.g. "One: dead bugs, back flat.").
- narration_finale: <=11 words, asks them to save the routine and subscribe for tomorrow's quest.
- save_line: <=26 chars on screen over the grid (e.g. "SAVE IT. DO IT TONIGHT.").
- search_phrase: ONE phrase copied exactly from the search list; the FIRST line of the description contains it word for word.
- description: 2-3 short lines + "Stop if anything hurts; ask a pro if you have an injury." + 3-5 hashtags incl. #shorts.
- tags: 8-12, starting with the search phrase. first_comment: a question that invites replies (<=120 chars).
Rules: never mention fat, slimming, weight loss, toning or results by a date; no emojis on screen; numbers as words in narration."""
    errs = []
    for _ in range(2):
        p = prompt + (f"\n\nYour last answer broke these rules, fix them: {errs}" if errs else "")
        o, _ = core.ask(core.CFG["models"]["text"], p, schema=schema, system=SYSTEM, temperature=.9)
        errs = check(o, moves, kw)
        if not errs: break
    if errs: raise core.Hold(f"routine writer broke rules twice: {errs}")
    ep = {"id": ep_id, "format": "routine", "theme": tid, "moves": moves, "number": number, "exercise": moves[0],
          "title": o["title"],
          "hook": {"lines": [{"text": o["hook_small"].upper(), "size": 92, "color": "white"}, {"text": o["hook_big"].upper(), "size": 128, "color": "gold"}]},
          "header": [o["header_1"].upper(), o["header_2"].upper()], "series": f"DAILY QUEST #{number}",
          "setting_line": t["setting_line"], "progress": t.get("progress"),
          "narration": {"hook": o["narration_hook"], **{f"m{i}": c for i, c in enumerate(o["callouts"])}, "finale": o["narration_finale"]},
          "finale": {"line": f"{len(moves)} MOVES · {t['setting_line'].split(' · ')[0]}", "save": o["save_line"].upper()},
          "description": o["description"], "tags": o["tags"], "first_comment": o["first_comment"], "search_phrase": o["search_phrase"],
          **({"look": look["id"]} if look else {})}
    d = core.ROOT / "episodes" / ep_id; d.mkdir(parents=True, exist_ok=True)
    (d / "episode.json").write_text(json.dumps(ep, indent=1, ensure_ascii=False), encoding="utf8")
    core.log(f"wrote routine {ep_id}: {ep['title']} ({', '.join(moves)}) (${core.spent['usd']:.3f})")
    return ep
