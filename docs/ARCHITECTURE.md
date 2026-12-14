# Daily Quest Fit: architecture, research and tool choices

Built 2026-12-06. Channel: @DailyQuestFit. Shorts only.

## 1. What the competitor does (research, YouTube Data API, 2026-12-06)

**Workout 4D** (@Workout4D): 4.88M subscribers, 538M views, 3,895 videos, channel since 2017.
- Audience: women, low-impact "lazy girl" home workouts (bed, sofa, wall).
- Output: about 3 uploads a day (one 19 s Short, one 62 s Short, one 13–20 min video).
- Shorts median is about 8.4k views. The best Shorts get 100k+, all 19 s long.
- Format: frame 0 is an AI-photo **BEFORE** (problem area plus a red arrow) with a BEFORE/AFTER split. Then a 3D muscle-suit
  woman does the move on a mat, with the target muscles in red, and a "Day 1 of 6 · EXERCISE #1 · 45 SECONDS · 3 SETS" card.
- Titles follow a problem-area-plus-tiny-prop formula: "Lower Belly Roll Grab A Water Bottle And Do This",
  "Lean On A Wall And Melt Your Love Handles". A "Day N of 6" series drives binge-watching.
- Weak spots we exploit: spot-reduction promises ("melt", "eliminate belly fat") that a gamer or nerd audience
  distrusts, realistic AI "before" photos (a misleading-content risk), no voice, no explanation of *why*,
  no personality, and no game or nerd culture at all.

**Our angle:** the same proven skeleton (a before/after thumbnail on frame 0, one move, muscles lit up, a series)
rebuilt for gamers and nerds under 30. Life is the game: a **Daily Quest** system window, reps as a quest
tracker, an X-ray **muscle scan**, "lore" facts with real citations, XP and stat rewards, "Comment DONE".
The before/after is honest and in-world: our character at **LV.1 vs LV.99**, not a fake photo.

## 2. Pipeline (one Short)

```
writer (Gemini flash, ~$0.01)  ->  episode.json: title, hook, quest, narration (word limits checked in code)
          facts come only from data/facts.yml (Crossref-verified); muscles/cues only from data/exercises.yml
voice  (Kokoro-82M on CPU, free)  ->  narration with word timestamps (trimmed, placed on the timeline)
layout (dqf/make.py)  ->  timeline built from the real narration lengths; rep tempo flexes 1.4–1.65 s
engine (engine/dqf.js, canvas 2D in headless Chromium)  ->  deterministic frames: hook=thumbnail, quest
          window, sprite animation, muscle scan + camera push-in, rep counter, lore card, karaoke captions,
          quest-complete + XP, loop dissolve back to frame 0
sound  (dqf/sound.py, synthesised, free)  ->  phonk beat locked to the rep tempo, game SFX, ducking, -14 LUFS
ffmpeg ->  final.mp4 (1080x1920, 30 fps, h264 yuv420p, AAC 48 kHz) + thumb.jpg (= frame 0)
QA gate (dqf/qa.py)  ->  19 checks, upload only if all blocking checks pass
youtube (dqf/youtube.py)  ->  upload private with publishAt (scheduled a day ahead) + custom thumbnail;
          first comment once public: "What's your main right now?" (dqf/mains.py: the most-named listed game gets a
          shout-out on line 3 of the next Short's description) + an A/B vote on the next exercise (dqf/poll.py: the
          winner is made next); replies to our comment count for both;
          once public, each Short is also added in quest order to the series playlist (publish.series_playlist);
          analytics -> learn.py (angle bandit)
```

## 3. Character and sprite library (the one-time paid part)

- The character is your design, recreated with Gemini 3 Pro Image as `assets/character/master.png` (LV.1 vs LV.99).
- Each exercise gets a sprite set once (`python -m dqf.main --library <id>`, about $1–1.5):
  1. Every keyframe is drawn on its own from the character reference with an explicit joint-angle description.
     *Learned 2026-12-06:* image models can't space N frames evenly in one sheet, and when you hand them a frame
     and ask for the midpoint they just copy it.
  2. One **scan** pass over all keyframes at once, laid out in a grid, redraws them as an anatomy figure with the working muscles glowing.
     Doing them together keeps the look consistent.
  3. Green key and despill, contact or stance alignment (planted hands and feet stay still), then automatic key QA.
     "Midness" scores how well each key sits between its neighbours, weak keys are regenerated, and a minimax
     key path is chosen.
  4. Optical-flow (OpenCV DIS) in-betweens between neighbouring keys, the same flow for the scan frames.
  5. Library QA: the range of motion must be clear and the muscle glow found in at least 80% of frames, or the set is not used.
- After that, every Short using the exercise costs about $0.02 (writer + AI viewer).

## 4. QA gate (every Short, before upload)

| Area | Checks |
|---|---|
| Technical | 1080x1920 h264 yuv420p, 30 fps, 12–60 s and matches the spec, AAC 48 kHz stereo, < 60 MB, −14 LUFS ±1.5, peak < −0.5 dBFS, no silence > 1 s, no black frames, no frozen stretch > 2 s, frame 0 is a real thumbnail, thumbnail 1080x1920 < 2 MB |
| Layout | the engine's own audit at 6 samples a second: every text box inside the Shorts safe area and clear of the like/comment buttons |
| Speech | faster-whisper transcript vs script, WER ≤ 12%; caption timing vs heard words, median ≤ 0.25 s |
| Content | title 20–70 chars; banned misleading claims (spot reduction, "melt fat", guarantees, kg-loss promises); fact only from the verified fact bank |
| AI viewer | Gemini watches the video: hook, muscle clarity, **exercise form correct**, glitch severity ≤ 2, overall ≥ 75 |

## 5. Your tool list: critique and what was used

| Your pick | Verdict | Used instead / why |
|---|---|---|
| Blender | Not now | It needs a rigged, animated anatomy model per exercise, and CPU rendering on free runners is slow. Our 2D sprite pipeline is faster, cheaper and matches your art style. Keep it for a later 3D series. |
| Remotion | Not needed | A ~400-line canvas engine plus a Playwright frame stepper (already proven on your other channels) does the job with no React/licence overhead. Remotion's company licence also kicks in if you grow a team. |
| Manim | Not needed | Same job as the canvas engine, but for math. |
| ComfyUI + Wan 2.2 | **Not viable here** | Both need an NVIDIA GPU (Wan 2.2 5B needs ~8–12 GB VRAM; 14B needs 24 GB+). This PC has no NVIDIA GPU and 7.7 GB RAM, and free GitHub runners have no GPU. AI video also gets exercise form wrong. **Gemini image** (~$0.12 a keyframe, once per exercise) gives consistent character frames; the QA catches form. |
| Kokoro / Qwen3-TTS | **Kokoro: used** | Kokoro-82M, voice `am_michael` (the AI listener ranked it top of 4: "punchy game-announcer"). Free on CPU, with word timestamps. |
| Faster Whisper | **Used** | As a QA tool: transcript and caption-sync checks. Captions come straight from Kokoro's timestamps, which is more exact. |
| DaVinci Resolve / Audacity / GIMP / Inkscape | Not in the loop | GUI tools can't run unattended. Everything is code: canvas for visuals, numpy/scipy for audio, ffmpeg for assembly. |
| FFmpeg | **Used** | Encoding, muxing, probing, QA decoding. |
| Poly Haven | Not needed | Its assets are 3D and would only matter with Blender. |
| OpenAlex / Crossref / PubMed | **Used** | Every on-screen fact needs a DOI that Crossref resolves (`scripts/verify_sources.py`); PubMed for abstracts. |
| YouTube Data API | **Used** | Competitor research, upload, scheduling, thumbnails, comments, stats. Plus the Analytics API for learning. |
| Python / GitHub Actions | **Used** | A **public** repo gets unlimited free Actions minutes; your private-repo minutes are used up for December. |
| (added) Gemini | Used, capped | Image (sprites, once), flash text (writer), video understanding (AI viewer). Daily cap in config. |

**Running cost:** about $0.02 a Short once an exercise is in the library, plus $1–1.5 one-time per new exercise.
The first build day (push-up + squat, many experiments) cost about $6–7.

## 6. Improving over time
- `learn.py`: after 48 h, score each Short on reach, % viewed and engagement, then steer the angle mix
  (transformation / gamer / mistake / science / challenge / patch) with sampling. Every angle keeps being tested.
- Hook experiments (2026-12-13): each Short gets one named hook pattern (`writer.HOOKS`), picked by `learn.choose_hook`
  from engaged share (viewed vs swiped away) per pattern; the table is in docs/INSIGHTS.md.
- The library grows one exercise at a time, automatically: after the day's Shorts, `main.grow_library` builds the next
  set while fewer than `library_target` (config) are ready (state/library.json). Planned order: squat, plank, glute bridge, lunge, wall angel (gamer posture),
  pike push-up, superman, calf raise, dead bug, jumping jack, burpee.
- A weekly Claude review task can read `state/metrics.json`, compare best and worst, and change prompts or the engine.
  It's a proposal only; it isn't set up until you approve it.
