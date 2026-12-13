"""Build one Short from episodes/<id>/episode.json.

  python -m dqf.make 001-pushup            full render -> episodes/<id>/final.mp4 + thumb.jpg + qa.json
  python -m dqf.make 001-pushup --stills   layout check only (contact sheet + layout audit)

The timeline is laid out from the real narration lengths, so narration and visuals can't drift apart.
"""
import argparse, json, subprocess
from . import core, spec as SP, stage, voice as V, sound

# Tight pacing (2026-12-07): @Workout4D's best Shorts are all ~19 s, ours were ~27 s. Dead air between lines was cut
# (hook tail, quest pad, scan tail, outro gap/tail); shorter form lines let the rep tempo fall back toward 1.4 s.
HOOK_MIN, HOOK_TAIL, QUEST_PAD, SCAN_TAIL, OUTRO_GAP, OUTRO_TAIL, GAP = 1.5, .15, .2, .7, .3, 1.2, .35     # OUTRO_TAIL 1.5 -> 1.2 (snap outro, 2026-12-13)
# Quest on the move (2026-12-11, insights scene fix "quest card under 0.8 s" + writer note "front-load movement"):
# the big quest card shows for ~0.85 s, then collapses into the boss bar and the reps START while the quest line is
# still being spoken. Before, the character was hidden behind a static card on black for ~2.5 s (seconds ~2-5).
# If the lines don't fit the reps that way, the old layout (quest spoken before the reps) is used instead.
QUEST_CARD, QUEST_TO_FORM = .85, .3
# Snap outro (2026-12-13, insights scene fix "cap the quest-complete sequence" + stop "slow outros"): the character has
# left the screen once QUEST COMPLETE stamps, and that still screen ran ~5 s of a ~25 s Short (spoken "Quest complete.
# Comment done and subscribe for tomorrow's quest." + a 1.5 s tail). Now the spoken outro is <= 8 words (the comment
# prompt stays ON SCREEN as the cta) and the tail is 1.2 s, with a floor so the stamp, the achievement toast and the
# subscribe tap + bell always finish before the loop dissolve: ~3.5 s of outro, ~1.5 s shorter Shorts.
OUTRO_MIN = 3.4      # OUTRO_MIN: seconds from the QUEST COMPLETE stamp (reps_end + spec.FINAL_POP) to the end


def layout(ep, durs, max_rep=1.65, on_move=True):
    """durs: spoken length of each narration line. Returns ep['timing'] plus where each line starts.
    The rep tempo flexes (1.4 -> max_rep s) so the narration always fits inside the reps."""
    if on_move:
        try: return _layout(ep, durs, max_rep, True)
        except core.Hold: core.log("quest on the move: lines too long for the reps, quest spoken before the reps")
    return _layout(ep, durs, max_rep, False)


def _layout(ep, durs, max_rep, on_move):
    n = ep["quest"]["reps"]
    hook_end = max(HOOK_MIN, durs["hook"] + HOOK_TAIL)
    quest_at = hook_end + .15
    if on_move:     # the card flashes, the reps start, the quest line runs over the first reps, then the form cue
        reps_start = quest_at + QUEST_CARD
        form_at = max(reps_start + .25, quest_at + durs["quest"] + QUEST_TO_FORM)
    else:
        reps_start = quest_at + durs["quest"] + QUEST_PAD
        form_at = reps_start + .25
    scan_t0 = form_at + durs["form"] + .2
    scan_at = scan_t0 + .55
    scan_t1 = scan_at + durs["scan"] + SCAN_TAIL
    fact_t0 = scan_t1 + .15
    fact_at = fact_t0 + .2
    fact_t1 = fact_at + durs.get("fact", 0) + .5
    need = (fact_t1 if durs.get("fact") else scan_t1) - reps_start + .05
    rep = max(ep["quest"].get("rep_seconds", 1.4), need / n)
    if rep > max_rep:
        raise core.Hold(f"narration does not fit {n} reps even at {max_rep}s a rep (needs {need:.1f}s): shorten the lines")
    reps_end = reps_start + n * rep
    outro_at = reps_end + OUTRO_GAP
    duration = round(max(outro_at + durs["outro"] + OUTRO_TAIL, reps_end + SP.FINAL_POP + OUTRO_MIN), 2)     # the subscribe tap and bell still finish before the loop (spec caps sub at duration - 1.7)
    timing = {"duration": duration, "hook_end": round(hook_end, 2), "reps_start": round(reps_start, 2), "rep": round(rep, 3),
              "scan": [round(scan_t0, 2), round(scan_t1, 2)], "fact": [round(fact_t0, 2), round(fact_t1, 2)], "quest_on_move": on_move}
    at = {"hook": .12, "quest": quest_at, "form": form_at, "scan": scan_at, "fact": fact_at, "outro": outro_at}
    return timing, at


def cues(sp):
    c = []
    im = sp["hook"].get("impact")
    if im is not None:      # kinetic hook: boom on the punch-in, riser under the charging XP bar into the whoosh
        c += [{"name": "impact", "t": im, "g": .9}]
        d = round(sp["hook"]["t1"] - .15 - (im + .12), 2)
        if d > .3: c += [{"name": "riser", "t": round(im + .12, 2), "d": d, "g": .55}]
    c += [{"name": "whoosh", "t": sp["hook"]["t1"] - .2}, {"name": "quest", "t": sp["quest"]["t0"]}]
    c += [{"name": "coin", "t": b, "k": i} for i, (a, b) in enumerate(sp["reps"])]
    if sp["quest"].get("boss"): c += [{"name": "shatter", "t": sp["reps"][-1][1], "g": .8}]     # the boss bar breaks
    c += [{"name": "scan", "t": sp["scan"]["t0"]}]
    if sp.get("fact"): c += [{"name": "chime", "t": sp["fact"]["t0"]}]
    c += [{"name": "stamp", "t": sp["outro"]["t0"]}, {"name": "levelup", "t": sp["outro"]["t0"] + .4}]
    if sp.get("achievement"): c += [{"name": "achieve", "t": sp["achievement"]["t0"], "g": .8}]     # the toast pops
    if sp["outro"].get("sub") is not None: c += [{"name": "chime", "t": sp["outro"]["sub"] + .8}]     # the bell on the tap
    return c


def build(ep_id, stills_only=False, workers=None):
    d = core.ROOT / "episodes" / ep_id
    ep = json.loads((d / "episode.json").read_text(encoding="utf8"))
    nar = ep["narration"]
    order = ["hook", "quest", "form", "scan", "fact", "outro"]
    # 1. speak every line once to learn its length, then place them on the timeline
    vo = ep.get("voice", "am_michael")
    durs = {k: len(V.say(nar[k], vo)[0]) / V.SR for k in order if nar.get(k)}
    timing, at = layout(ep, durs)
    ep["timing"] = timing
    vr = V.speak([{"text": nar[k], "at": at[k]} for k in order if nar.get(k)], d / "voice.wav", voice=vo)
    core.save(d / "voice.json", vr)
    sp = SP.build(ep, vr)
    core.save(d / "spec.json", sp)
    bad = stage.audit(sp)
    if bad: raise core.Hold(f"layout audit failed: {bad[:5]}")
    ts = [0, timing["hook_end"] + .6, timing["reps_start"] + 1, timing["scan"][0] + 1.2, timing["fact"][0] + 1, sp["outro"]["t0"] + 2.2]
    stage.stills(sp, ts, d / "stills", scale=.4, sheet=d / "sheet.jpg", cols=6)
    if stills_only: return d / "sheet.jpg"
    # 2. picture
    silent = stage.frames(sp, d, workers=workers, log=core.log)
    # 3. sound
    a = sound.mix(sp["duration"], d / "voice.wav", cues(sp), timing["rep"], seed=abs(hash(ep_id)) % 1000,
                  intro=timing["hook_end"], outro_at=sp["outro"]["t0"], out_wav=d / "mix.wav")
    core.log(f"audio {a}")
    subprocess.run([stage.FF, "-y", "-loglevel", "error", "-i", str(silent), "-i", str(d / "mix.wav"), "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(d / "final.mp4")], check=True)
    silent.unlink(missing_ok=True)
    # 4. thumbnail = frame 0 at full size
    thumb(sp, d)
    core.log(f"built {d / 'final.mp4'}")
    return d / "final.mp4"


def thumb(sp, d):
    from playwright.sync_api import sync_playwright
    s, base = stage.serve()
    with sync_playwright() as pw:
        b, pg, errs = stage.open_page(pw, base, sp)
        pg.evaluate("seek(0)"); pg.screenshot(path=str(d / "thumb.jpg"), type="jpeg", quality=92)
        b.close()
    s.shutdown()
    return d / "thumb.jpg"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("episode"); ap.add_argument("--stills", action="store_true"); ap.add_argument("--workers", type=int)
    a = ap.parse_args()
    print(build(a.episode, a.stills, a.workers))
