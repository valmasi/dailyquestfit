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

## 3D FORMAT LIVE (owner 2026-12-18: "route 1")
The daily Shorts are 3D quest Shorts (config publish.format: quest3d): dqf/q3writer.py writes the words (structure fixed in
code from the QA-passed motion library assets/clips/motion.json), dqf/quest3d.py renders it and runs the 3D QA gate, then
the AI viewer (dqf.main.viewer_check). Kinds rotate routine, form_check, routine, xray. A held 3D Short falls back to the
old single push-up Short, so no day is empty; the old 2D sprite-library builds are off while quest3d is on.
- Look v3 (2026-12-20, owner "recent 3D videos are so bad"): muscle-only cartoon build (weight 0.42, V-taper; never push along the LV1 key, it adds fat), hook LV.99 = BUFF shape key, brighter teal/charcoal outfit + thin cyan rim, clips rendered 1500x1320 (--clip_scale) and drawn ~30% bigger (engine Q3S/Q3_TOP) with a warm stage light. Test routine AI viewer 86.
- 3D move library (2026-12-18, owner "Build new 3D moves"): jumping_jack, squat (+ slow, 3 wrong-form), calf_raise (shoes
  bend at the toes now), push_up (flat palms since 2026-12-19: fingers open, thumbs in the palm plane, wrist height calibrated from the hand skin; joint QA checks the hands on the floor plane every frame; IK arms), split_squat, glute_bridge. Routines rotate q3writer.ORDERS, using
  only orders whose clips are in assets/clips and passed joint QA. Floor clips are dropped onto the arena ring by the engine.
  Iterate poses fast with blender-clips `extra=--qa-only` (no renders, ~3 min).
- New moves come from blender/motion.py (joint QA on every frame) rendered by .github/workflows/blender-clips.yml; merge
  the clip folders into assets/clips and the move's entry into assets/clips/motion.json (never overwrite the whole file).
- Test a 3D Short: write one with `dqf.q3writer.write('_test-x', hist, n)`, then `python -m dqf.quest3d make _test-x --stills`,
  a full make, `python -m dqf.quest3d qa _test-x` (QA PASSED) and `dqf.main.viewer_check` (overall >= 75).
- The old single-format files (engine/dqf.js, dqf/make.py, dqf/spec.py, dqf/writer.py, dqf/sprites.py, dqf/library.py)
  are the fallback only: improvement tasks should now improve the 3D format (engine/quest3d.js, dqf/quest3d.py,
  dqf/q3writer.py, blender/motion.py clips via the cloud workflow).
