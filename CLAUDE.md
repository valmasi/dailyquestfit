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
