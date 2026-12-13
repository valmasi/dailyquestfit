"""Writes episodes/<id>/episode.json for one exercise: title, hook, quest, narration, description.

Facts and muscles come from data/ (never from the model). The model only writes the packaging (title,
hook, quest flavour, narration) inside hard limits that are checked in code; one retry on failure.
Cost: one gemini flash call (~$0.005).
"""
import json, re
from . import core
from .sprites import exercises
from .qa import BANNED

ANGLES = {
    "transformation": "before/after promise: what doing this daily builds (honest: strength, shape, posture; no fat-loss promises)",
    "gamer": "speak to gamers and desk sitters: posture, long sessions, 'touch grass', boss fights, grinding XP in real life",
    "mistake": "the #1 form mistake people make on this move and the fix",
    "science": "the verified fact as the hook (nerd energy, 'lore')",
    "challenge": "a simple daily challenge, one day of the Daily Quest series (use the real quest number given above), comment DONE to log it",
    "patch": "balance patch notes for this move: ONE common form bug (from the cues) and its fix, told like game patch notes "
             "(bug fix, hitbox, nerf/buff, exploit). Title like 'Push-Up Patch {v}: Elbow Hitbox Fix'; the patch version is exactly {v}",
    "debuff": "this move cleanses one gamer DEBUFF: a lazy-habit status effect from long sessions, never a body part or body type "
              "(e.g. " + ", ".join(f"'{d}'" for d in ("Desk Hunch", "Couch Lock", "AFK Legs", "Loading Screen Slouch", "Low Stamina", "Chair Glue")) + "). "
              "Name the debuff in hook_small or hook_big (the thumbnail headline, e.g. 'DEBUFF: DESK HUNCH' / 'CLEANSED'), say the "
              "debuff in the spoken hook AND speak to the viewer there ('Your Desk Hunch debuff is active.', 'Got the Couch Lock debuff?'), and keep the exercise name in the title (e.g. '10 Push-Ups to Cleanse the Desk Hunch Debuff'). "
              "Honest: the move builds strength or posture habits; never promise it cures pain or fixes the body",
}

SYSTEM = """You write YouTube Shorts packaging for "Daily Quest Fit": short home workouts presented like a video-game
quest system (daily quests, XP, levels, stats). Audience: gamers, nerds and young people under 30.
Voice: confident, playful game-announcer, short punchy lines. Never shame bodies. Never promise fat loss, spot reduction,
exact results or timelines. No medical claims. No emojis in on-screen text. American English."""


def _schema():
    S, STR, A = core.S, core.STR, core.A
    return S({"title": STR, "hook_small": STR, "hook_big": STR, "quest_detail": STR, "quest_penalty": STR,
              "narration_hook": STR, "narration_quest": STR, "narration_form": STR, "narration_scan": STR, "narration_outro": STR,
              "cta": STR, "highlight": A(STR), "description": STR, "tags": A(STR), "first_comment": STR, "search_phrase": STR})


# Tight pacing (2026-12-07): the hook line must land inside the first ~2 s (it was 2.75 s), and fewer form words
# shorten the reps, so a Short runs ~25 s instead of ~27 s (the rival's best are ~19 s).
HOOK_WORDS, FORM_WORDS = 7, 13
# Snap outro (2026-12-13): the spoken outro is the subscribe line only (<= 8 words, ~2.3 s instead of ~4 s); the
# comment prompt stays on screen (cta) and in the first comment, so the still end screen is ~1.5 s shorter.
OUTRO_WORDS = 8


def _words(s): return len(re.findall(r"[A-Za-z0-9'-]+", s))


# Hook gate (2026-12-08): Short #2 opened with "Time to start your daily challenge." - filler that gives a gamer no
# reason to stay in the first 1.5 s. The spoken hook must speak TO the viewer (you/your or a question) and must not
# open with a warm-up phrase. Fake stats ("90% of people", "most people can't") are invented numbers: never allowed.
FILLER_OPENERS = re.compile(r"^\s*(time to|it'?s time|let'?s|welcome|hey\b|hi\b|hello|today\b|in this video|here'?s|this is\b|"
                            r"ready to|get ready|are you ready|okay\b|ok\b|so\b|alright|start your|join me)", re.I)
FAKE_STATS = re.compile(r"\d+\s*(%|percent)|\b(most|nobody|no one|everyone|almost everyone|few) (people |gamers |of you )?"
                        r"(can|can't|cannot|gets?|does|do|fails?|knows?)\b", re.I)
# Hook experiments (2026-12-13, owner request): ~75% of feed viewers swipe away in the first second or two, so every Short
# now uses ONE named hook pattern, chosen by learn.choose_hook from how well each pattern kept feed viewers (engaged share,
# i.e. viewed vs swiped away). Honest patterns only: every one is paid off by the Short itself (no bait, no fake stakes).
HOOKS = {
    "question": 'a challenge question to the viewer ("Can you hit ten without dropping your hips?"). It ends with "?"',
    "mistake": 'a callout of the common form mistake this Short fixes ("Your elbows are flaring. Fix it.")',
    "open_loop": 'an open loop the form cue pays off ("Your push-up is missing one thing.")',
    "stake": 'a gamer stake ("Your push-up is stuck at LV.1. Grind it.")',
    "dare": 'a friendly gamer dare to finish all the reps with clean form ("Bet you can\'t keep form for ten.")',
}
HOOK_PATTERNS = tuple(HOOKS.values())


def hook_errors(text, pattern=None):
    """Why a spoken hook would lose viewers in the first 1.5 s ([] = good)."""
    errs = []
    if pattern == "question" and "?" not in text: errs.append("hook pattern 'question': narration_hook must be a question ending with '?'")
    if FILLER_OPENERS.search(text): errs.append("narration_hook opens with filler (time to/let's/welcome/today...): open on the stake or the question")
    if not (re.search(r"\byou(r|'re|'ll)?\b", text, re.I) or "?" in text):
        errs.append("narration_hook must speak to the viewer: use 'you'/'your' or ask a question")
    if FAKE_STATS.search(text): errs.append("narration_hook: no invented stats or 'most people can't' claims")
    return errs


# Honest series numbers (2026-12-08): the challenge angle used to say "Day 1 of a series", so Short #2's description
# said "log your Day One reps". A real, growing quest number is the series hook (the rival's "Day N of 6" drives binges)
# and gives a reason to subscribe; a wrong one reads as a reupload. Any "Day N" / "Quest #N" must be the real number.
NUMS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                   "fifteen sixteen seventeen eighteen nineteen twenty".split())}


def series_numbers(text):
    """Every number the text attaches to 'day' or 'quest' ("Day One", "day 3", "Daily Quest #12", "quest no. 4")."""
    out = []
    for m in re.finditer(r"\b(?:day\s*#?\s*|quest\s*(?:#|no\.|number)\s*)(\d+|[a-z]+)\b", text.lower()):
        v = m.group(1)
        if v.isdigit(): out.append(int(v))
        elif v in NUMS: out.append(NUMS[v])
    return out


def series_line(number):
    """A fixed description line: the real series number and why to subscribe (no fake numbers, no bait)."""
    return f"Daily Quest #{number}: a new quest every day. Subscribe so you don't miss #{number + 1}."


# Patch-notes angle (2026-12-09, idea backlog): gamers read patch notes; "Push-Up Patch 1.04: Elbow Hitbox Fix" is a
# one-flaw form fix (the insights' "lean into single-flaw corrections") in their language, and the title still names the
# exercise for search. The version is tied to the real quest number so it grows honestly with the series.
def patch_version(number):
    return f"1.{int(number):02d}"


def patch_versions(text):
    """Every version number the text attaches to 'patch' ("Patch 1.04", "patch v2.1")."""
    return re.findall(r"\bpatch\s*(?:notes\s*)?v?(\d+(?:\.\d+)+)", text.lower())


# Title search match (2026-12-10, cloud): YouTube search weighs the title most, and the titles only carried the bare
# exercise name ("10 Push-Ups: Bronze Tier → Diamond Strength" competes for "push ups" against every fitness channel).
# A real long-tail phrase people type ("push ups for beginners", "push up form") in the title can rank a new channel.
# Soft rule: it drives the retry, but if it is the only thing left wrong the Short still ships (never a Hold).
TITLE_SOFT = "title should contain one search phrase"
NOT_FOR_TITLE = r"\b(female|male|women|men|seniors?|kids?|hindi|urdu|trend|switch|tutorial|shorts?)\b"


def _norm(s):
    """Lower case, hyphens as spaces, 'Pushups'/'Push-Ups' -> 'push up' (search treats them alike)."""
    s = re.sub(r"[-_]+", " ", s.lower())
    s = re.sub(r"\b(push|pull|sit|chin) ?ups?\b", r"\1 up", s)
    return re.sub(r"\s+", " ", s).strip()


def title_phrases(keywords, ex, n=10, max_len=26):
    """Search phrases that fit in a title: about the exercise, longer than its bare name, no audience/region words."""
    name = _norm(ex["name"]).split()[0] if ex else ""
    out = []
    for k in keywords or []:
        w = _norm(k).split()
        if (name and name not in w) or len(w) < 3 or len(k) > max_len or len(set(w)) < len(w): continue
        if re.search(NOT_FOR_TITLE, k.lower()) or k in out: continue
        out.append(k)
    return out[:n]


def title_has_phrase(title, phrases):
    t = _norm(title)
    return any(re.search(r"(?<!\w)" + re.escape(_norm(p)) + r"(?!\w)", t) for p in phrases)


# Debuff angle (2026-12-11, cloud, idea backlog): #1 was swiped away 72.5% and the engaged share is ~26%; the rival wins
# the feed with a relatable situation ("too cold to leave bed"). The gamer version is a status effect they already
# feel after a long session ("Desk Hunch", "Couch Lock") put on the frame-0 headline, so the stake reads in one glance.
# Debuffs are lazy habits (like the bosses), never body parts or body types: BODY_SHAME is checked on every angle.
BODY_SHAME = re.compile(r"\b(fat|fatty|flab|flabby|chubby|belly|gut|moobs|love handles|muffin top|skinny|scrawny|ugly|noodle arms?)\b", re.I)


def debuff_errors(o):
    """The debuff angle: the debuff must be on the thumbnail headline and in the spoken hook."""
    errs = []
    if "debuff" not in (o["hook_small"] + " " + o["hook_big"]).lower():
        errs.append("debuff angle: name the debuff on the headline (hook_small or hook_big), e.g. 'DEBUFF: DESK HUNCH'")
    if "debuff" not in o["narration_hook"].lower():
        errs.append("debuff angle: say the debuff in narration_hook and speak to the viewer, e.g. 'Your Desk Hunch debuff is active.'")
    return errs


def check(o, ex, fact, keywords=None, number=None, angle=None, hook=None):
    errs = []
    if angle == "debuff": errs += debuff_errors(o)
    shame = sorted({m.lower() for k in ("title", "hook_small", "hook_big", "quest_detail", "quest_penalty", "cta", "description",
                                        "first_comment") + tuple(x for x in o if x.startswith("narration_"))
                    for m in BODY_SHAME.findall(str(o.get(k, ""))) })
    if shame: errs.append(f"never name body parts/body types as the problem (debuffs and bosses are lazy habits): {shame}")
    tp = title_phrases(keywords, ex)
    if tp and not title_has_phrase(o["title"], tp):
        errs.append(f"{TITLE_SOFT} word for word (hyphens optional), from: {tp}")
    if number:
        bad = sorted({v for k in ("title", "description", "first_comment", "hook_small", "hook_big", "quest_detail",
                                  "narration_hook", "narration_quest", "narration_outro")
                      for v in patch_versions(str(o.get(k, ""))) if v != patch_version(number)})
        if bad: errs.append(f"the patch version is {patch_version(number)} (Daily Quest #{number}), never {bad}")
    if angle == "patch" and "patch" not in o["title"].lower():
        errs.append(f"patch angle: the title must read like patch notes, e.g. '<Exercise> Patch {patch_version(number or 1)}: <Form> Fix'")
    if number:
        wrong = sorted({n for k in ("title", "description", "first_comment", "quest_detail", "hook_small", "hook_big",
                                    "narration_hook", "narration_quest", "narration_outro")
                        for n in series_numbers(str(o.get(k, ""))) if n != number})
        if wrong: errs.append(f"this is Daily Quest #{number}: never call it day/quest {wrong} (use {number} or no number)")
    if ex and not any(w in o["title"].lower().replace("-", " ") for w in ex["name"].lower().replace("-", " ").split()[:1]):
        errs.append(f"title must name the exercise ({ex['name']}) so people searching for it find the Short")
    if keywords:
        sp = (o.get("search_phrase") or "").lower().strip()
        if sp not in keywords: errs.append(f"search_phrase must be one of the given search phrases exactly (got {sp!r})")
        elif sp not in o["description"].split("\n")[0].lower(): errs.append(f"the first line of the description must contain the search phrase {sp!r} word for word")
    lim = {"narration_hook": HOOK_WORDS, "narration_quest": 7, "narration_form": FORM_WORDS, "narration_scan": 9, "narration_outro": OUTRO_WORDS}
    for k, n in lim.items():
        if _words(o[k]) > n: errs.append(f"{k} has {_words(o[k])} words (max {n})")
    errs += hook_errors(o["narration_hook"], hook)
    if not (20 <= len(o["title"]) <= 60): errs.append(f"title must be 20-60 characters (is {len(o['title'])})")
    if len(o["hook_small"]) > 22: errs.append("hook_small max 22 characters")
    if len(o["hook_big"]) > 18: errs.append("hook_big max 18 characters")
    if len(o["quest_detail"]) > 40: errs.append("quest_detail max 40 characters")
    if len(o["quest_penalty"]) > 42: errs.append("quest_penalty max 42 characters")
    if len(o["cta"]) > 34: errs.append("cta max 34 characters")
    if "subscrib" not in o["narration_outro"].lower(): errs.append("narration_outro must ask them to subscribe")
    if "subscrib" in o["cta"].lower(): errs.append("cta is the COMMENT prompt (the subscribe button is drawn separately)")
    allt = " ".join(str(v) for v in o.values()).lower()
    hits = [b for b in BANNED if re.search(b, allt)]
    if hits: errs.append(f"banned claims: {hits}")
    if re.search(r"[\U0001F300-\U0001FAFF]", o["hook_small"] + o["hook_big"] + o["cta"]): errs.append("no emojis on screen")
    return errs


def with_series(desc, number):
    """Put the series line right after the description's first line (which keeps the search phrase)."""
    if not number: return desc
    lines = desc.strip().split("\n")
    return "\n".join(lines[:1] + [series_line(number)] + lines[1:])


def write(ep_id, ex_id, angle, number, recent_titles=(), fact_id=None, reps=10, look=None, keywords=None, hook=None):
    ex = exercises()[ex_id]
    import yaml
    facts = yaml.safe_load((core.ROOT / "data/facts.yml").read_text(encoding="utf8")) or {}
    fact = facts.get(fact_id) if fact_id else next((f for f in facts.values() if f.get("exercise") == ex_id and f.get("verified")), None)
    look_line = (f"\nThis episode's look: both wear a {look['name']}. BEFORE is a funny mess ({look['lv1_gag'][:120]}...); AFTER is the "
                 f"confident, attractive glow-up. You may play on the {look['name']} in the title or hook (optional).") if look else ""
    P = ex.get("progress")
    progress_line = (f"\nUnder BEFORE it says 'DAY 1: {P['start']} {P['unit']}', under AFTER 'DAY {P['days']} GOAL: {P['goal']} {P['unit']}', and a badge "
                     f"'{P['minutes']} MIN A DAY'. That is a REP goal for a beginner, not a body promise: you may mention the {P['days']}-day rep goal "
                     f"({P['start']} to {P['goal']} {P['unit'].lower()}) in the description, but never say the body or muscles change by a date, "
                     f"and keep day numbers out of the title (the series number rule above).") if P else ""
    ins = core.load(core.STATE / "insights.json", {}) or {}
    notes = ("What our channel's numbers say so far (follow it unless it breaks a rule): " + " ".join(ins.get("writer_notes", [])[:6])) if ins.get("writer_notes") else ""
    prompt = f"""Write the packaging for Daily Quest #{number} (a daily series: if you name a day or quest number anywhere, it is {number}, never Day 1 unless {number} is 1).
Exercise: {ex['name']} ({reps} reps). Equipment: {ex.get('equipment', 'none')}.
Working muscles (fixed, do not change): primary {', '.join(ex['primary'])}; secondary {', '.join(ex['secondary'])}.
Form cues you may use (pick the 2-3 most useful, shorten them): {'; '.join(ex['cues'])}.
Angle for this episode: {angle} = {ANGLES[angle].format(v=patch_version(number))}.
The thumbnail shows the character at LV.1 (thin) next to LV.99 (strong), labelled BEFORE and AFTER.{look_line}{progress_line}
{notes}
Recent titles to avoid repeating: {list(recent_titles)[-8:]}

Write:
- title: 20-60 chars, catchy, curiosity + before->after or level-up framing (e.g. "Weak Arms -> Armor Arms", "LV.1 Chest vs LV.99 Chest"),
  may use the arrow "->" written as "→". No clickbait lies. Do not add hashtags.
- hook_small (<=22 chars, white line) and hook_big (<=18 chars, big gold line): the thumbnail headline, all caps.
- quest_detail (<=40 chars) under the quest objective; quest_penalty (<=42 chars): a funny gamer-style "penalty for skipping".
- narration_hook (<=7 words, spoken over the thumbnail, finished within 2 s: one punchy line that makes them stay).
  Speak TO the viewer ("you"/"your" or a question) and open on the stake, never with filler like "Time to", "Let's",
  "Welcome", "Today". {('Use THIS hook pattern (a test of which hook keeps viewers): ' + HOOKS[hook] + '. Fit it to the angle (a debuff angle still names the debuff)') if hook in HOOKS else 'Pick one pattern: ' + '; '.join(HOOK_PATTERNS)}.
  No invented stats ("90% of people", "most people can't").
  narration_quest (<=7 words, starts with "Daily quest"), narration_form (<=13 words: the 2-3 cues, very short sentences),
  narration_scan (<=9 words, starts with "Scan:" and names the primary muscles in plain words),
  narration_outro (<=8 words, starts with "Quest complete" and asks them to SUBSCRIBE for tomorrow's quest, e.g.
  "Quest complete. Subscribe for tomorrow's quest." Do not speak the comment prompt: the cta shows it on screen).
  Write numbers as words (ten, forty-five). Short sentences, easy for text-to-speech.
- cta (<=34 chars, on screen at the end: the COMMENT prompt, e.g. "Comment DONE to claim your XP"; never "subscribe", a subscribe button is drawn under it), highlight (3-6 words from the narration to colour gold),
- description (2-3 short lines + a one-line safety note "Stop if anything hurts; ask a pro if you have an injury." + 3-5 hashtags incl. #shorts),
- search_phrase: {('ONE phrase copied exactly from this list of what people type into YouTube search today: ' + str(keywords[:20])) if keywords else 'the main search phrase this Short should rank for'}.
  SEO rules: the title names the exercise in its first 40 characters (e.g. "10 Push-Ups a Day: LV.1 → LV.99 Chest");
  {('the title contains one of these search phrases word for word (hyphens optional, keep the gamer twist after it): ' + str(title_phrases(keywords, ex))) if title_phrases(keywords, ex) else ''}
  the FIRST line of the description contains the search_phrase word for word in a natural sentence;
  tags start with the search_phrase, then 4 more phrases from the list, then broad ones (home workout, no equipment, gamer workout).
- tags (8-12 search tags), first_comment (a question that invites replies, gamer flavour, <=120 chars)."""
    errs = []
    for attempt in range(3):                  # 3rd try (2026-12-13): the 12-13 Short was held after 2 hook misses (~$0.005 a try)
        p = prompt + (f"\n\nYour last answer broke these rules, fix them: {errs}" if errs else "")
        o, _ = core.ask(core.CFG["models"]["text"], p, schema=_schema(), system=SYSTEM, temperature=.9)
        errs = check(o, ex, fact, keywords, number, angle, hook)
        if not errs: break
    hard = [e for e in errs if not e.startswith(TITLE_SOFT)]
    if hard: raise core.Hold(f"writer broke rules three times: {hard}")
    if errs: core.log(f"  title has no search phrase (soft rule, shipping anyway): {o['title']}")
    short_names = {"pectoralis major": "CHEST", "triceps brachii": "TRICEPS", "quadriceps": "QUADS", "gluteus maximus": "GLUTES",
                   "lower trapezius": "LOWER TRAPS", "rhomboids": "RHOMBOIDS", "rectus abdominis": "ABS"}
    prim = " + ".join(short_names.get(m, m.upper()) for m in ex["primary"][:2])
    ep = {
        "id": ep_id, "exercise": ex_id, "number": number, "angle": angle, **({"hook_pattern": hook} if hook else {}),
        **({"look": look["id"], "build": f"lv99-{look['id']}"} if look else {}),
        "title": o["title"],
        "hook": {"lines": [{"text": o["hook_small"].upper(), "size": 92, "color": "white"}, {"text": o["hook_big"].upper(), "size": 128, "color": "gold"}]},
        "quest": {"objective": f"{ex['name'].upper()}S x{reps}" if not ex['name'].upper().endswith("S") else f"{ex['name'].upper()} x{reps}",
                  "short": ex["name"].upper() + "S", "reps": reps, "detail": o["quest_detail"], "reward": f"+3 {ex.get('stat', 'STR')}",
                  "penalty": o["quest_penalty"], "rep_seconds": ex.get("rep_seconds", 1.4)},
        "scan": {"primary": prim, "secondary": ", ".join(ex["secondary"][:3])},
        "outro": {"xp": 50, "stat": f"{ex.get('stat', 'STR')} +3", "cta": o["cta"]},
        "narration": {"hook": o["narration_hook"], "quest": o["narration_quest"], "form": o["narration_form"],
                      "scan": o["narration_scan"], "outro": o["narration_outro"]},
        "highlight": o["highlight"], "description": with_series(o["description"], number), "tags": o["tags"], "first_comment": o["first_comment"],
        "search_phrase": o.get("search_phrase"),
    }
    if fact:
        ep["fact"] = {"id": next(k for k, v in facts.items() if v is fact), "lines": fact["card"], "source_short": fact["sources"][0]["short"]}
        ep["narration"]["fact"] = fact["text"].replace("bodyweight", "body weight")
    d = core.ROOT / "episodes" / ep_id; d.mkdir(parents=True, exist_ok=True)
    (d / "episode.json").write_text(json.dumps(ep, indent=1, ensure_ascii=False), encoding="utf8")
    core.log(f"wrote {ep_id}: {ep['title']} (${core.spent['usd']:.3f})")
    return ep
