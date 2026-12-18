"""Gamer mains: the first comment asks "What's your main right now?" (a one-word, identity answer gamers like to give),
and the next Short's description gives a real shout-out to the most-named game. A real outcome, never fake numbers.

Only games on the GAMES list count (so no viewer text ever reaches our description), one per viewer (their newest
comment or reply that names exactly one listed game); the channel's own comments never count. Nobody named a game =
no shout-out line.
"""
import re
from collections import Counter

QUESTION = "What's your main right now? Name the game: the most-named main gets a shout-out in the next quest."

# canonical name -> aliases (matched as whole words after lower-casing; ambiguous ones like "lol"/"wow" left out)
GAMES = {
    "Valorant": ["valorant", "valo"], "League of Legends": ["league of legends", "league"], "Fortnite": ["fortnite"],
    "Minecraft": ["minecraft"], "Elden Ring": ["elden ring", "eldenring", "nightreign"], "Counter-Strike": ["counter strike", "counterstrike", "cs2", "csgo", "cs go"],
    "Apex Legends": ["apex legends", "apex"], "Overwatch": ["overwatch", "ow2"], "Call of Duty": ["call of duty", "cod", "warzone"],
    "Dota 2": ["dota 2", "dota2", "dota"], "Genshin Impact": ["genshin impact", "genshin"], "World of Warcraft": ["world of warcraft", "warcraft"],
    "Rocket League": ["rocket league"], "Roblox": ["roblox"], "GTA": ["gta", "grand theft auto", "gta 5", "gta v", "gta online"],
    "Final Fantasy XIV": ["ffxiv", "ff14", "final fantasy xiv", "final fantasy 14"], "Destiny 2": ["destiny 2", "destiny"],
    "Marvel Rivals": ["marvel rivals"], "Baldur's Gate 3": ["baldurs gate 3", "baldur s gate 3", "baldurs gate", "bg3"],
    "Monster Hunter": ["monster hunter", "mh wilds", "mhw"], "Pokemon": ["pokemon", "pokémon"], "Zelda": ["zelda", "tears of the kingdom", "totk", "botw"],
    "Street Fighter 6": ["street fighter", "sf6"], "Tekken 8": ["tekken"], "Rainbow Six Siege": ["rainbow six", "r6", "r6 siege"],
    "Path of Exile": ["path of exile", "poe2", "poe 2"], "Diablo IV": ["diablo"], "Helldivers 2": ["helldivers"],
    "Dark Souls": ["dark souls"], "Hollow Knight": ["hollow knight", "silksong"], "Stardew Valley": ["stardew"],
    "Smash Bros": ["smash bros", "smash ultimate", "ssbu"], "Clash Royale": ["clash royale"], "Brawl Stars": ["brawl stars"],
    "PUBG": ["pubg"], "Rust": ["rust"], "Terraria": ["terraria"], "Hades": ["hades"], "Cyberpunk 2077": ["cyberpunk"],
    "The Finals": ["the finals"], "Deadlock": ["deadlock"], "Old School RuneScape": ["osrs", "runescape"],
}
_PATTERNS = {g: re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(a) for a in al) + r")(?![a-z0-9])") for g, al in GAMES.items()}


def _norm(text): return re.sub(r"[^a-z0-9é ]+", " ", (text or "").lower().replace("'", "")).strip()


def parse(text):
    """The one listed game a comment names, else None (none, or several = not counted)."""
    t = " " + _norm(text) + " "
    hits = [g for g, p in _PATTERNS.items() if p.search(t)]
    return hits[0] if len(hits) == 1 else None


def tally(comments, own_channel=None):
    """comments: [(author_channel_id, text)] oldest first -> Counter of games, one per viewer (newest naming wins)."""
    by = {}
    for author, text in comments:
        if own_channel and author == own_channel: continue
        g = parse(text)
        if g: by[author] = g
    return Counter(by.values())


def top(counts, most=3):
    """The most-named game(s): all tied at the top count, at most `most`; [] if nobody named one."""
    if not counts: return []
    best = max(counts.values())
    return sorted(g for g, n in counts.items() if n == best)[:most]


def _join(gs): return gs[0] if len(gs) == 1 else ", ".join(gs[:-1]) + " and " + gs[-1]


def shoutout_line(games, number):
    if not games: return ""
    src = f"Daily Quest #{number}'s comments" if number else "the last quest's comments"
    return f"Shout-out to the {_join(games)} mains, the most-named main in {src}!"


def with_shoutout(desc, line):
    """Put the shout-out right after the series line ("Daily Quest #N: ..."), line 2 in the single format but the LAST
    line in the 3D format; line 3 if there is no series line (line 1 = search phrase)."""
    if not line: return desc
    lines = desc.strip().split("\n")
    at = next((i + 1 for i, l in enumerate(lines) if l.startswith("Daily Quest #")), 2)
    return "\n".join(lines[:at] + [line] + lines[at:])


def pending(hist, now, hours=20):
    """The newest public Short that asked for mains and hasn't been read, once its first comment has been up `hours`."""
    import datetime as dt
    read = {e["video"] for e in hist if e.get("status") == "mains"}
    asked = [e for e in hist if e.get("status") == "scheduled" and e.get("mains") and e.get("video")]
    for e in reversed(asked):
        c = [x for x in hist if x.get("status") == "commented" and x.get("video") == e["video"]]
        if c and now - dt.datetime.fromisoformat(c[-1]["at"]) >= dt.timedelta(hours=hours):
            return None if e["video"] in read else e
    return None


def unused(hist):
    """The newest mains result with a winner that no Short has shouted out yet, else None."""
    res = [e for e in hist if e.get("status") == "mains"]
    if not res or not res[-1].get("top"): return None
    r = res[-1]
    return None if any(e.get("shouted_for") == r["video"] for e in hist) else r
