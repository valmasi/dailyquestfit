"""Writes episodes/<id>/episode.json for a 3D quest Short (format quest3d, rendered by dqf/quest3d.py).

Owner 2026-12-18: "route 1" = the daily Shorts switch to the 3D format of the three pilots (pilots/p1-p3). The
structure (which clips, callouts, chips, sets, finale grid) is fixed in code from the QA-passed motion library
(assets/clips/motion.json); Gemini writes only the words inside hard limits checked here. Three kinds rotate:

  routine     3 moves (jumping jacks, squats, push-ups, split squats, glute bridges...) in a gamer moment ("queue popped", "respawn timer"...)
  form_check  3 squat mistakes (red WRONG) + the slow-mo fix (green RIGHT)
  xray        slow-mo x-ray squat (quads, then glutes) + 10 real-speed reps

Order: routine, form_check, routine, xray, ... (by how many quest3d Shorts were already made). ~$0.005 a script.
"""
import json, re
from . import core
from .qa import BANNED
from .quest3d import BANNED as SCREEN_BANNED

CYCLE = ("routine", "form_check", "routine", "xray")
MOMENTS = ("queue popped", "respawn timer", "loading screen", "patch downloading", "between ranked games", "after a long raid",
           "stream starting soon", "boss fight retry", "cutscene you have seen before", "lobby waiting for friends")
MOVES = {
    "jumping_jack": {"title": "Jumping Jacks", "sub": "SHOULDERS · CALVES", "chips": ["30 SEC", "x3 SETS"], "reps": 2,
                     "callouts": [("SHOULDERS", "delts", .7), ("CALVES", "calves", 1.2)], "label": "JACKS", "note": "30 SEC · x3",
                     "name": "jumping jack", "cue": "arms all the way up, land softly"},
    "squat": {"title": "Squats", "sub": "QUADS · GLUTES", "chips": ["10 REPS", "x3 SETS"], "min": 4.2,
              "callouts": [("QUADS", "quads", 1.4), ("GLUTES", "glutes", 1.9)], "label": "SQUATS", "note": "10 REPS · x3",
              "name": "squat", "cue": "sit back, heels down, back flat"},
    "calf_raise": {"title": "Calf Raises", "sub": "CALVES", "chips": ["15 REPS", "x3 SETS"], "min": 3.6,
                   "callouts": [("CALVES", "calves", .9)], "label": "CALF RAISES", "note": "15 REPS · x3",
                   "name": "calf raise", "cue": "up on your toes, lower slowly"},
    "squat_slow": {"title": "Tempo Squats", "sub": "QUADS · GLUTES", "chips": ["5 SLOW REPS", "x3 SETS"], "min": 5.0,
                   "callouts": [("QUADS", "quads", 2.2), ("GLUTES", "glutes", 3.0)], "label": "TEMPO SQUATS", "note": "5 SLOW · x3",
                   "name": "tempo squat", "cue": "three seconds down, heels down, back flat"},
    # 2026-12-18 (owner: "Build new 3D moves")
    "push_up": {"title": "Push-Ups", "sub": "CHEST · TRICEPS", "chips": ["10 REPS", "x3 SETS"], "min": 3.6,
                "callouts": [("CHEST", "chest", 1.0), ("TRICEPS", "triceps", 1.6)], "label": "PUSH-UPS", "note": "10 REPS · x3",
                "name": "push up", "cue": "body in one line, lower with control"},
    "split_squat": {"title": "Split Squats", "sub": "QUADS · GLUTES", "chips": ["8 EACH LEG", "x3 SETS"], "min": 4.2,
                    "callouts": [("QUADS", "quads", 1.3), ("GLUTES", "glutes", 1.9)], "label": "SPLIT SQUATS", "note": "8 EACH LEG · x3",
                    "name": "split squat", "cue": "straight down, back knee toward the floor, switch legs"},
    "glute_bridge": {"title": "Glute Bridges", "sub": "GLUTES · HAMSTRINGS", "chips": ["12 REPS", "x3 SETS"], "min": 4.0,
                     "callouts": [("GLUTES", "glutes", 1.1), ("HAMSTRINGS", "hamstrings", 1.8)], "label": "GLUTE BRIDGES",
                     "note": "12 REPS · x3", "name": "glute bridge", "cue": "drive through the heels, squeeze at the top"},
}
# Routines rotate through these (2026-12-18: push-ups, split squats and glute bridges joined; calf raises back once
# the trainers bend at the toes). An order is used only when every clip in it is in the library and passed joint QA.
BLOCKED = set()
ORDERS = (("jumping_jack", "push_up", "squat"), ("split_squat", "push_up", "glute_bridge"),
          ("jumping_jack", "squat", "push_up"), ("squat_slow", "push_up", "glute_bridge"),
          ("jumping_jack", "split_squat", "push_up"), ("squat", "glute_bridge", "calf_raise"),
          ("jumping_jack", "squat", "squat_slow"), ("push_up", "split_squat", "calf_raise"))
CLIPS = core.ROOT / "assets" / "clips"


def available(orders=ORDERS):
    """the orders whose clips are all present and QA-passed (assets/clips/motion.json)."""
    try: lib = json.loads((CLIPS / "motion.json").read_text(encoding="utf8")).get("moves", {})
    except Exception: lib = {}
    ok = {m for m, v in lib.items() if (v.get("qa") or {}).get("pass") and (CLIPS / m / "clip.json").exists()}
    return [o for o in orders if set(o) <= ok and not BLOCKED & set(o)] or [("jumping_jack", "squat", "squat_slow")]


def order_for(hist):
    """next routine's moves: by how many 3D routines were already made, so back-to-back routines differ."""
    n = sum(1 for e in hist if e.get("format") == "quest3d" and e.get("kind") == "routine" and e.get("status") in ("scheduled", "made"))
    av = available(); return av[n % len(av)]


MISTAKES = (  # clip, segment title, red callout, anchor, words the spoken fix must contain (one of)
    ("squat_knees_in", "Knees Cave In", "KNEES IN", "knees", ("knee",)),
    ("squat_heels_up", "Heels Lift", "HEELS UP", "heels", ("heel", "foot", "feet")),
    ("squat_back_round", "Back Rounds", "BACK ROUNDS", "spine", ("back", "chest")),
)
NUMWORD = ("one", "two", "three")
HOOK_IMG = {"stand_lv1": "/assets/clips/hook_lv1.png", "stand_lv99": "/assets/clips/hook_lv99.png"}
SYSTEM = """You write the words for 'Daily Quest Fit', a YouTube Shorts channel: short home workouts framed as video-game
quests, for gamers and people under 30, with a 3D cartoon hero. Honest technique and muscles only: never fat, slimming,
weight loss, toning, body change, results by a date, pain or medical words. No emojis. American English. Numbers in
spoken lines as words. Never copy another channel's titles."""
FATWORDS = re.compile(r"\b(fat|belly|slim\w*|weight loss|lose weight|tone up|toned|burn\w*|calorie\w*|shred\w*)\b", re.I)


def kind_for(hist):
    made = sum(1 for e in hist if e.get("format") == "quest3d" and e.get("status") in ("scheduled", "made"))
    return CYCLE[made % len(CYCLE)], made


def moment_for(hist):
    used = [e.get("moment") for e in hist if e.get("format") == "quest3d" and e.get("moment")]
    return min(MOMENTS, key=lambda m: (used.count(m), -max((i for i, u in enumerate(used) if u == m), default=-1)))


ROUTINE_SEEDS = ("home workout no equipment", "quick workout", "gamer workout", "workout at home")
MOVE_SEEDS = ("{n}s", "{n}s at home", "{n}s for beginners")


def _squash(s): return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _keys(m):
    """the words a title or search phrase can use to name a move ('Push-Ups' / 'push ups' -> 'pushup'; tempo squat -> squat)."""
    n = MOVES[m]["name"]
    return {_squash(n), _squash(n.split()[-1])}


def names_a_move(text, moves):
    t = _squash(text)
    return any(k in t for m in moves for k in _keys(m))


def keywords(kind, moves=()):
    """Search phrases for the writer: squat phrases for the squat Shorts; for routines, phrases that name today's moves
    (2026-12-19: routine titles named no move, e.g. 'Queue Popped? 3 Moves Before Your Match', so nobody searching
    'push ups at home' could find them) first, then home-workout phrases. Terms that already found us go first."""
    try:
        if kind == "routine":
            from .rwriter import keywords as rk
            from .seo import proven
            seeds = [f.format(n=MOVES[m]["name"]) for m in moves for f in MOVE_SEEDS] + list(ROUTINE_SEEDS)
            ranked = rk("q3routine:" + "+".join(moves) if moves else "q3routine", {"search_seeds": seeds})
            top = [p for m in moves for p in proven(MOVES[m]["name"])]
            out = list(dict.fromkeys(top + [k for k in ranked if names_a_move(k, moves)] + ranked))
            return out
        from .seo import keywords as sk
        return sk("squat")
    except Exception as e:
        core.log(f"  q3 keywords unavailable: {str(e)[:120]}"); return []


def lead_tags(tags, phrase, n=12):
    """tags lead with the exact search phrase (CLAUDE.md SEO rule), no duplicates, max n."""
    out, seen = [], set()
    for t in ([phrase] if phrase else []) + list(tags or []):
        t = " ".join(str(t).split()); k = t.lower()
        if t and k not in seen: seen.add(k); out.append(t)
    return out[:n]


def _words(s): return len(re.findall(r"[A-Za-z0-9'-]+", s or ""))


def check(kind, o, kw, moves=(), hook=None):
    from .writer import hook_errors
    errs = [e.replace("narration_hook", "hook_say") for e in hook_errors(o.get("hook_say") or "", hook)]   # hook gate (2026-12-21)
    if hook and hook not in HOOK_FIT[kind]: errs.append(f"hook pattern {hook!r} does not fit a {kind} Short")
    if not (20 <= len(o["title"]) <= 60): errs.append(f"title must be 20-60 characters (is {len(o['title'])})")
    if kind != "routine" and "squat" not in o["title"].lower(): errs.append("title must say 'squat' (search)")
    if kind == "routine" and moves and not names_a_move(o["title"], moves):   # 2026-12-19: searchable routine titles
        errs.append("title must name at least one of the moves (e.g. " + " / ".join(MOVES[m]["title"] for m in moves) + ") so search can find it")
    for k, n in (("hook_small", 16), ("hook_big", 12), ("finale_title", 14), ("save_line", 28)):
        if not o.get(k) or len(o[k]) > n: errs.append(f"{k} must be 1-{n} characters (is {len(o.get(k) or '')})")
    lim = {"hook_say": 8, "finale_say": 9}   # finale 9 words (was 14): snap finale, 2026-12-18
    for k, n in lim.items():
        if _words(o[k]) > n: errs.append(f"{k} has {_words(o[k])} words (max {n})")
    if "subscrib" not in o["finale_say"].lower(): errs.append("finale_say must ask them to subscribe")
    says = o.get("says") or []
    want = {"routine": 3, "form_check": 4, "xray": 2}[kind]
    if len(says) != want: errs.append(f"says must have exactly {want} lines")
    else:
        if kind == "routine":
            for i, (s, m) in enumerate(zip(says, moves)):
                if _words(s) > 10: errs.append(f"says[{i}] has {_words(s)} words (max 10)")
                if MOVES[m]["name"].split()[0] not in s.lower().replace("-", " "): errs.append(f"says[{i}] must name the move ({MOVES[m]['title']})")
        elif kind == "form_check":
            for i, (s, mk) in enumerate(zip(says, MISTAKES)):
                if _words(s) > 12: errs.append(f"says[{i}] has {_words(s)} words (max 12)")
                if not any(w in s.lower() for w in mk[4]): errs.append(f"says[{i}] must give the fix for '{mk[1]}' (say {' or '.join(mk[4])})")
            if _words(says[3]) > 18: errs.append(f"says[3] has {_words(says[3])} words (max 18)")
            if not all(w in says[3].lower() for w in ("knee", "heel")): errs.append("says[3] (the fix) must mention knees and heels")
        else:
            if _words(says[0]) > 20: errs.append(f"says[0] has {_words(says[0])} words (max 20)")
            if not all(w in says[0].lower() for w in ("quad", "glute")): errs.append("says[0] must name the quads and the glutes")
            if _words(says[1]) > 12: errs.append(f"says[1] has {_words(says[1])} words (max 12)")
    if kw:
        sp = (o.get("search_phrase") or "").lower().strip()
        if sp not in kw: errs.append(f"search_phrase must be one of the given phrases exactly (got {sp!r})")
        elif sp not in o["description"].split("\n")[0].lower(): errs.append("the first line of the description must contain the search phrase word for word")
    if not o["first_comment"].strip().endswith("?") or len(o["first_comment"]) > 120: errs.append("first_comment: one question, max 120 chars, ends with '?'")
    allt = " ".join(json.dumps(v) if isinstance(v, (list, dict)) else str(v) for v in o.values()).lower()
    hits = [b for b in BANNED if re.search(b, allt)]
    if hits: errs.append(f"banned claims: {hits}")
    if FATWORDS.search(allt): errs.append(f"no fat/slimming/weight/burn words at all (found {FATWORDS.search(allt).group(0)!r})")
    screen = " ".join([o["title"], o["hook_small"], o["hook_big"], o["hook_say"], o["finale_title"], o["save_line"], o["finale_say"]] + list(says))
    m = SCREEN_BANNED.search(screen)
    if m: errs.append(f"no body-change/medical words on screen or in narration (found {m.group(0)!r})")
    return errs


NEXT_LABEL = {"form_check": "SQUAT FORM CHECK", "xray": "X-RAY SQUAT"}


def next_quest(hist, kind, moves):
    """What the NEXT 3D Short will be (2026-12-19 improvement task: 'next quest' teaser on the finale). The rotation is
    fixed in code (kind_for / order_for count the 3D Shorts made), so pretend this one is made and ask the same functions.
    A held Short does not advance the count, so the teased quest comes on the next made day: 'NEXT', never 'TOMORROW'."""
    h = list(hist) + [{"format": "quest3d", "kind": kind, "moves": list(moves), "status": "made"}]
    nk, _ = kind_for(h)
    if nk != "routine": return NEXT_LABEL[nk]
    return f"{MOVES[order_for(h)[0]]['label']} + 2 MORE"


# Hook experiments for 3D (2026-12-21 improvement task, cloud): the 2D writer's hook patterns (2026-12-13) never carried
# over, so every 3D hook came out as the same flat command ("Check your stance before you squat.", "Clear this quick
# circuit before you respawn.") while we lose 30-55% of viewers by 3-6 s. Now each 3D Short uses ONE named pattern,
# chosen by learn.choose_hook (engaged share, shared with the 2D Shorts' scores), the hook gate (writer.hook_errors:
# no filler opener, speaks to the viewer, no invented stats, a question ends with '?') is checked in code, and the
# pattern is recorded so docs/INSIGHTS.md's hook table scores 3D Shorts too. Only patterns the Short pays off:
# routines and x-rays show no mistake, so they never use 'mistake'.
Q3_HOOKS = {
    "question": 'a challenge question to the viewer ("Can you squat ten without your heels lifting?"). It ends with "?"',
    "mistake": 'a callout of the mistake this Short fixes ("Your knees cave in when you squat.")',
    "open_loop": 'an open loop this Short pays off ("Your squat is missing one thing.")',
    "stake": 'a gamer stake tied to the moment ("Your legs are AFK this whole queue.")',
    "dare": 'a friendly gamer dare to finish every rep with clean form ("Bet you can\'t keep form for all three.")',
}
HOOK_FIT = {"routine": ("question", "open_loop", "stake", "dare"), "form_check": tuple(Q3_HOOKS),
            "xray": ("question", "open_loop", "stake", "dare")}


FIXES = ("knees out over the toes", "whole foot down", "chest up, back flat")   # the spoken fixes the prompt asks for


def _line(m):
    """'Push-Ups: 10 reps x3 sets (chest, triceps). Body in one line, lower with control.' from the on-screen data."""
    v = MOVES[m]
    return f"{v['title']}: {' '.join(v['chips']).lower()} ({v['sub'].lower().replace(' · ', ', ')}). {v['cue'][0].upper() + v['cue'][1:]}."


def quest_log(kind, moves):
    """2026-12-20 improvement task (backlog idea 2026-12-19 'Quest Biomechanics Metadata'): the description gets the
    routine written out, from the same fixed data the video shows (moves, sets/reps, the muscles on screen, the cue).
    Search reads the description, so every move name and its muscles are indexed (we were found by game searches like
    'gods of pushups gameplay'), and the finale's 'save it' now saves something a viewer can follow without rewatching."""
    if kind == "form_check":
        return ["SQUAT BUGS FIXED (no equipment):"] + [f"{i + 1}. {t}? Fix: {f}." for i, ((_, t, _, _, _), f) in enumerate(zip(MISTAKES, FIXES))] \
            + ["Then " + _line("squat")]
    if kind == "xray":
        return ["QUEST LOG (no equipment):", _line("squat")]
    return ["QUEST LOG (no equipment):"] + [f"{i + 1}. {_line(m)}" for i, m in enumerate(moves)]


def with_log(desc, log):
    """Line 1 stays the search-phrase line; the quest log goes right after it (in the first lines search shows).
    No '<' or '>' anywhere: the YouTube API rejects a description that has them."""
    lines = desc.strip().split("\n")
    return "\n".join(lines[:1] + [""] + log + ([""] if len(lines) > 1 and lines[1].strip() else []) + lines[1:])


def episode(kind, o, number, moves, moment, nxt=None):
    """The quest3d episode shape (see dqf/quest3d.py) from the writer's words + the fixed structure."""
    hook = {"lines": [{"text": o["hook_small"].upper(), "size": 104}, {"text": o["hook_big"].upper(), "size": 150, "color": "gold"}],
            "say": o["hook_say"], "images": dict(HOOK_IMG)}
    says = o["says"]
    if kind == "routine":
        segs = [{"kind": "move", "clip": m, "num": f"#{i + 1}", "title": MOVES[m]["title"], "sub": MOVES[m]["sub"], "chips": MOVES[m]["chips"],
                 **({"reps": MOVES[m]["reps"]} if "reps" in MOVES[m] else {"min": MOVES[m]["min"]}),
                 "callouts": [{"label": l, "at": a, "from": f} for l, a, f in MOVES[m]["callouts"]], "say": s}
                for i, (m, s) in enumerate(zip(moves, says))]
        fin = {"title": o["finale_title"].upper(), "line": "3 MOVES · x3 SETS", "save": o["save_line"].upper(),
               "cells": [{"clip": m, "label": f"{i + 1}. {MOVES[m]['label']}", "note": MOVES[m]["note"]} for i, m in enumerate(moves)]}
    elif kind == "form_check":
        hook.update(images={"stand_lv1": "/assets/clips/squat_knees_in/key.png", "stand_lv99": "/assets/clips/squat/key.png"},
                    tags=[["WRONG", "#ff3b4e", "#ffffff"], ["RIGHT", "#38f28a", "#04140a"]], lv_before="KNEES IN", lv_after="KNEES OUT")
        segs = [{"kind": "move", "clip": c, "title": t, "badge": {"text": "WRONG", "color": "red", "icon": "x"}, "min": 3.8,
                 "callouts": [{"label": l, "at": a, "color": "red", "from": 1.4}], "say": s} for (c, t, l, a, _), s in zip(MISTAKES, says)]
        segs.append({"kind": "move", "clip": "squat_slow", "title": "The Fix", "badge": {"text": "RIGHT", "color": "green", "icon": "check"},
                     "slowmo": True, "min": 6.0, "callouts": [{"label": "KNEES OVER TOES", "at": "knees", "color": "green", "from": 2.4},
                                                             {"label": "HEELS DOWN", "at": "heels", "color": "green", "from": 3.0},
                                                             {"label": "QUADS + GLUTES", "at": "quads", "from": 3.8}], "say": says[3]})
        fin = {"title": o["finale_title"].upper(), "line": "3 MISTAKES · 1 FIX", "save": o["save_line"].upper(),
               "cells": [{"clip": c, "label": l, "icon": "x", "color": "red"} for c, _, l, _, _ in MISTAKES]
               + [{"clip": "squat", "label": "THE FIX", "icon": "check", "color": "green"}]}
    else:
        # x-ray locked clips (2026-12-18): the scan that reversed every rep read to the AI viewer as pants turning into shorts
        xs, xr = (("squat_slow_xray", "squat_xray") if (CLIPS / "squat_slow_xray" / "clip.json").exists()
                  and (CLIPS / "squat_xray" / "clip.json").exists() else ("squat_slow", "squat"))
        segs = [{"kind": "move", "clip": xs, "title": "X-Ray Squat", "sub": "SLOW-MO SCAN", "slowmo": True, "min": 8.0,
                 "callouts": [{"label": "QUADS", "at": "quads", "from": 2.2}, {"label": "GLUTES", "at": "glutes", "from": 3.4}], "say": says[0]},
                {"kind": "move", "clip": xr, "title": "Now Real Speed", "chips": ["10 REPS", "x3 SETS"], "reps": 2,
                 "callouts": [{"label": "QUADS", "at": "quads", "from": .6}, {"label": "GLUTES", "at": "glutes", "from": .9}], "say": says[1]}]
        fin = {"title": o["finale_title"].upper(), "line": "10 SQUATS · 3 SETS", "save": o["save_line"].upper(), "hero": xr}   # the locked x-ray clip here too (AI viewer saw the finale flicker)
    fin["say"] = o["finale_say"]
    if nxt: fin["next"] = f"NEXT #{number + 1}: {nxt}"          # the engine swaps the summary line for this teaser
    desc = with_log(o["description"], quest_log(kind, moves)) + f"\nDaily Quest #{number}: a new quest every day. Subscribe so you don't miss #{number + 1}" \
        + (f" ({nxt.title().replace('X-Ray', 'X-ray')})." if nxt else ".")
    return {"format": "quest3d", "kind": kind, "moment": moment, "moves": list(moves), "exercise": moves[0], "number": number,
            "title": o["title"], "series": f"DAILY QUEST #{number}", "voice": "am_michael", "hook": hook, "segs": segs, "finale": fin,
            "description": desc, "tags": lead_tags(o["tags"], o.get("search_phrase")), "first_comment": o["first_comment"].strip(), "search_phrase": o["search_phrase"]}


def write(ep_id, hist, number, recent_titles=(), hook=None):
    from . import learn
    kind, made = kind_for(hist)
    hook = hook if hook in HOOK_FIT[kind] else learn.choose_hook(hist, allowed=HOOK_FIT[kind])
    moment = moment_for(hist)
    moves = order_for(hist) if kind == "routine" else ("squat",)
    kw = keywords(kind, moves)
    ins = core.load(core.STATE / "insights.json", {}) or {}
    notes = ("What our channel's numbers say (follow it unless it breaks a rule): " + " ".join(ins.get("writer_notes", [])[:6])) if ins.get("writer_notes") else ""
    what = {
        "routine": f"""A 3-move routine for the gamer moment '{moment}'. Moves in this order (fixed): """
                   + "; ".join(f"{i + 1}. {MOVES[m]['title']} ({MOVES[m]['note']}, cue: {MOVES[m]['cue']})" for i, m in enumerate(moves))
                   + """. says = 3 lines, one per move in order, max 10 words each, each starts with the number word and names
the move (e.g. "One. Jumping jacks. Arms all the way up.").""",
        "form_check": """A squat form check: three common mistakes shown in red (knees caving in, heels lifting, back rounding),
then the slow-motion fix in green. says = 4 lines: three mistakes (max 12 words each, name the mistake and give the fix:
knees out over the toes / keep the heels (whole foot) down / chest up, back flat), then the fix (max 18 words, mentions
knees and heels; quads and glutes do the work). You may frame it as game patch notes or bug fixes.""",
        "xray": """A slow-motion x-ray squat: first the quads light up, then the glutes, then ten real-speed reps.
says = 2 lines: the slow-mo scan (max 20 words, names the quads and the glutes in that order), then real speed
(max 12 words, a short cue like sit back, heels down, back flat).""",
    }[kind]
    S, STR, A = core.S, core.STR, core.A
    schema = S({"title": STR, "hook_small": STR, "hook_big": STR, "hook_say": STR, "says": A(STR), "finale_title": STR,
                "save_line": STR, "finale_say": STR, "description": STR, "tags": A(STR), "first_comment": STR, "search_phrase": STR})
    prompt = f"""Write the words for Daily Quest #{number}, a 3D Short (~20-25 s). {what}
{notes}
Recent titles to avoid repeating: {list(recent_titles)[-8:]}
Search phrases people type on YouTube today: {kw[:20]}
Write:
- title: 20-60 chars, catchy, says what it trains{' and the word squat' if kind != 'routine' else ' and names at least one move (e.g. ' + ' / '.join(MOVES[m]['title'] for m in moves) + ') so search finds it'}, gamer flavour welcome (no other game's name).
- hook_small (<=16 chars) + hook_big (<=12 chars): the first-frame headline, ALL CAPS, the two lines read as ONE thought about this Short's moment or mistake (e.g. "QUEUE TIMER" / "RUNNING?").
- hook_say: <=8 words spoken over the first frame; talk to the viewer (you/your or a question), no filler opener
  ("Check/Clear/Time to/Let's..." commands lose viewers). Use THIS hook pattern: {Q3_HOOKS[hook]}. The headline
  (hook_small + hook_big) says the same thing.
- says: as described above.
- finale_title (<=14 chars, ALL CAPS) + save_line (<=28 chars, ALL CAPS, e.g. "SAVE IT FOR YOUR NEXT QUEUE").
- finale_say: <=9 words, ask them to save it and subscribe for tomorrow's quest (e.g. "Save it and subscribe for tomorrow's quest.").
- search_phrase: ONE phrase copied exactly from the search list (for a routine, prefer one that names a move); the FIRST line of the description contains it word for word.
- description: 1-2 short lines + "Stop if anything hurts; ask a pro if you have an injury." + 3-5 hashtags incl. #shorts.
- tags: 8-12, starting with the search phrase.
- first_comment: one easy question gamers can answer in a word or two (max 120 chars, ends with '?')."""
    errs = []
    for _ in range(3):
        p = prompt + (f"\n\nYour last answer broke these rules, fix them: {errs}" if errs else "")
        o, _ = core.ask(core.CFG["models"]["text"], p, schema=schema, system=SYSTEM, temperature=.9)
        errs = check(kind, o, kw, moves, hook)
        if not errs: break
    if errs: raise core.Hold(f"3D writer broke rules three times: {errs}")
    ep = {"id": ep_id, **episode(kind, o, number, moves, moment, next_quest(hist, kind, moves)), "hook_pattern": hook}
    d = core.ROOT / "episodes" / ep_id; d.mkdir(parents=True, exist_ok=True)
    (d / "episode.json").write_text(json.dumps(ep, indent=1, ensure_ascii=False), encoding="utf8")
    core.log(f"wrote 3D {kind} {ep_id} (hook: {hook}): {ep['title']} (${core.spent['usd']:.3f})")
    return ep
