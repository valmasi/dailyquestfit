"""Viewer vote: every Short's first comment asks which quest comes next (A or B), and the next Short we make
follows the winner. A real poll with a real outcome (never fake numbers), so commenting has a reason.

Timing: Short N goes public at 16:00 UTC with the vote in its description; the next daily run posts the vote as the
first comment, and the run after that (~41 h of votes) reads the replies: the winner is the exercise of the Short it makes.
A tie or no votes falls back to least recently used.
Votes count once per viewer (their newest reply); the channel's own comments never count.
"""
import re
from .sprites import exercises


def name(ex_id):
    n = exercises()[ex_id]["name"]
    return n if n.endswith("s") else n + "s"


def options(hist, ready, ex_today):
    """The two choices: the ready exercises least recently used, counting today's Short as the newest."""
    last = {e["exercise"]: i for i, e in enumerate(hist) if e.get("exercise") and e.get("status") in ("scheduled", "published", "made")}
    last[ex_today] = len(hist) + 1
    ranked = sorted(ready, key=lambda x: (last.get(x, -1), x))
    return ranked[:2] if len(ranked) >= 2 else None


def comment(question, opts):
    """The first comment: the writer's question, then the vote."""
    if not opts: return question
    vote = (f"VOTE THE NEXT QUEST: A) {name(opts[0])} or B) {name(opts[1])}. "
            "Reply A or B. The winner is the next quest we make once voting closes.")
    return ((question or "").strip() + "\n\n" + vote).strip()[:500]


def _key(s): return re.sub(r"[^a-z0-9]", "", s.lower())


def parse(text, opts):
    """'A' / 'B' / None. A bare letter ('a', 'B!', 'Option A', 'vote b') or naming exactly one of the two exercises.
    A sentence that merely starts with the article 'a' is not a vote."""
    t = _key(text)
    for pre in ("", "option", "vote", "team", "ivote", "votefor"):
        for s in ("a", "b"):
            if t in (pre + s, pre + s + "please", pre + s + "pls"): return s.upper()
    hits = [k for k, ex in zip("AB", opts) if any(v in t for v in {_key(ex), _key(exercises()[ex]["name"]),
                                                                      _key(exercises()[ex]["name"]).rstrip("s")})]
    return hits[0] if len(hits) == 1 else None


def tally(comments, opts, own_channel=None):
    """comments: [(author_channel_id, text)] oldest first. Returns {"A": n, "B": n}, one vote per viewer (newest wins)."""
    by = {}
    for author, text in comments:
        if own_channel and author == own_channel: continue
        v = parse(text, opts)
        if v: by[author] = v
    return {"A": sum(1 for v in by.values() if v == "A"), "B": sum(1 for v in by.values() if v == "B")}


def winner(counts, opts):
    if counts["A"] == counts["B"]: return None
    return opts[0] if counts["A"] > counts["B"] else opts[1]


def description_line(opts):
    return f"Vote the next quest in the comments: A) {name(opts[0])} or B) {name(opts[1])}." if opts else ""


def pending(hist, now, hours=20):
    """The newest poll whose result hasn't been read yet (only the newest one matters), once its first comment
    has been up for `hours` (the comment is posted by the daily run after the Short goes public)."""
    import datetime as dt
    read = {e["video"] for e in hist if e.get("status") == "poll"}
    polls = [e for e in hist if e.get("status") == "scheduled" and e.get("poll") and e.get("video")]
    for e in reversed(polls):                      # newer Shorts are scheduled but not public yet: skip them
        c = [x for x in hist if x.get("status") == "commented" and x.get("video") == e["video"]]
        if c and now - dt.datetime.fromisoformat(c[-1]["at"]) >= dt.timedelta(hours=hours):
            return None if e["video"] in read else e
    return None


def forced(hist, ready):
    """(exercise, poll video) of the newest vote, if no Short has followed it yet, else (None, None)."""
    res = [e for e in hist if e.get("status") == "poll"]
    if not res: return None, None
    r = res[-1]
    used = any(e.get("voted_by") == r["video"] for e in hist)
    return (r["winner"], r["video"]) if not used and r.get("winner") in ready else (None, None)
