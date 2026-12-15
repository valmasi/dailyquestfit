# Daily Quest Fit: rules for working on this repo

Read docs/ARCHITECTURE.md first. Run everything with `.venv\Scripts\python` (Windows) from the repo root.

- Never publish without the QA gate (`python -m dqf.qa <episode>` must print QA PASSED). Uploads are scheduled
  (publishAt), private until then.
- On-screen facts come ONLY from data/facts.yml with `verified: true` (run scripts/verify_sources.py after adding).
  Muscles and cues come ONLY from data/exercises.yml. No spot-reduction, fat-melting, timeline or medical claims.
- The character is the owner's design: always pass assets/character/ref_lv99.png (or ref_lv1.png) as the reference.
- Sprite lessons (2026-12-06): draw each keyframe on its own with explicit joint angles; never ask the model for a
  "midpoint" of two frames (it copies one); edits of a pose come back unchanged; check the deepest key really
  reaches full range (the AI viewer flagged a shallow push-up as "frozen"). One scan pass over all keys in a grid.
- Check layout with `python -m dqf.make <episode> --stills` (contact sheet + layout audit) before full renders.
- Gemini spend is capped in config/channel.yml (max_usd_per_day, day_cap_overrides); the key is shared with other
  projects, so stop at the cap. Never run two renders at once on the 7.7 GB laptop (RENDER_WORKERS=3 max).
- A PAUSE file in the repo root stops the daily run.
- Looks (2026-12-06, owner request): every Short wears a different accessory (data/looks.yml, dqf/looks.py). The daily
  run builds at most one new look a day (~$0.9: 4 key edits + 2 thumbnail figures + AI reviews), then rotates least
  recently used. Edit each key from its own base frame ONLY (an extra accessory reference made the model copy its pose).
  Thumbnail: LV.1 = a funny gag, LV.99 = confident and attractive but tasteful (no nudity; YouTube demotes it).
- Insights (dqf/insights.py, daily): our retention per scene, engaged views, traffic sources vs @Workout4D's Shorts;
  Gemini turns it into writer_notes (read by the writer) and scene_fixes (for a person/Claude). Report: docs/INSIGHTS.md.
  @Workout4D's titles use fat-loss claims: never copy those.
- Engagement + SEO (2026-12-06, owner request): the outro says AND shows SUBSCRIBE (animated button, tap, bell) on the
  spoken word; the on-screen CTA stays the comment prompt. SEO: dqf/seo.py pulls YouTube search suggestions daily;
  the title must name the exercise, the description's first line carries one exact search phrase, tags lead with
  phrases; every upload gets an English caption track from the narration (search-indexed). dqf.insights.brainstorm
  adds 5 engagement ideas a day to state/ideas.json / docs/IDEAS.md for the daily improvement task to build.
- Boss HP bar (2026-12-06): the quest tracker is a boss fight (dqf/spec.py BOSSES, or quest.boss in the episode,
  max 14 chars). Bosses are lazy-habit villains only: never body parts, fat or body-shaming.

## OVERHAUL IN PROGRESS (owner 2026-12-15): "fundamentally change the Shorts, aggressive and creative"
The single-exercise push-up format is being replaced by multi-move ROUTINE Shorts modelled on @Workout4D's structure
(before/after hook, 3-4 different moves in ~18 s, move labels with time/sets, settings like bed/chair/wall, series
badge, muscle highlight), honest and gamer-flavoured. Until this section is removed, the daily improvement tasks must
NOT edit engine/dqf.js, dqf/make.py, dqf/spec.py, dqf/writer.py, dqf/main.py, dqf/sprites.py, dqf/library.py or
data/exercises.yml: limit yourselves to docs, insights, SEO and tests, or skip the day.
