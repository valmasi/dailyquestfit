# 3D pilot Shorts: report (2026-12-17)

Owner brief 2026-12-15 (Phase 6): three pilot Shorts, 1080x1920, 30 fps, narration + subtitles, under $1 per Short
recurring, made entirely in the cloud. Status: **all three built in the cloud and passed the automated QA gate.
I also reviewed them by eye.** They are not published. They are waiting for the owner's review.

## The pilots
| Pilot | Format | Length | Moves (3D clips) | AI video | QA gate |
|---|---|---|---|---|---|
| `p1_queue` "Queue popped? Do these 3 moves" | routine | 24.0 s | jumping_jack, squat, calf_raise | 1 Omni shot (3 s, gaming desk -> stands up) | 22/22 PASS |
| `p2_squat_check` "3 squat mistakes (and the fix)" | form check | 27.5 s | squat_knees_in, squat_heels_up, squat_back_round, squat_slow, squat | none | 26/26 PASS |
| `p3_xray_squat` "What a squat really works" | slow-mo x-ray | 22.3 s | squat_slow, squat | none | 20/20 PASS |

Files: GitHub Actions artifact `pilots` of runs 49939655957 (p1, p3) and 49939505629 (p2): `final.mp4`, `thumb.jpg`,
`captions.srt`, `qa.json`, `spec.json`, `sheet.jpg`. The scripts are `pilots/<id>/episode.json`.

## Deliverables checklist
| Deliverable | Where |
|---|---|
| MP4s (1080x1920, 30 fps, AAC, -14 LUFS) | artifact `pilots` (above) |
| Narration + burned-in captions + `.srt` subtitles | in each MP4 + `captions.srt` |
| Source project files | `blender/character.py`, `blender/motion.py`, `blender/merge_clips.py`, `engine/quest3d.js`, `dqf/quest3d.py`, `pilots/*/episode.json`; Blender file `motion_library.blend` (every move as an Action) in artifact `clips` of run 49933883566 |
| Architecture diagram | `docs/3D_PIPELINE.md` (mermaid) |
| Licensing register | `docs/3D_PIPELINE.md` |
| Cost breakdown | below |
| Quality assessment | below |

## How a pilot is made
1. **Character** (`blender/character.py`): MakeHuman CC0 body via MPFB2, Rigify rig, 14 muscle groups that can glow, LV.1 -> LV.99 shape key, cel shading + ink outlines. Rebuilt from code in ~3 s.
2. **Motion library** (`blender/motion.py`): moves keyed in code on every frame. Joint QA runs on every frame: joint limits, plus each fault must show clearly in the wrong-form variants. All 7 clips PASS.
3. **Clips** (`.github/workflows/blender-clips.yml`): the frames are split over 20 parallel GitHub runners, then merged into transparent WebP clips. Each frame also stores the screen positions of body points, so labels can follow the body (`assets/clips/`). 750 frames took 16 min of wall time.
4. **Cinematic shot** (`dqf/videogen.py`): Gemini Omni 1.2 Flash, using the 3D hero render as the reference. The result is cached and unpacked to frames (`assets/cine/`).
5. **Short** (`dqf/quest3d.py` + `engine/quest3d.js`, `.github/workflows/pilot.yml`):
   - Kokoro narration placed beat by beat.
   - Captions built from the spoken words, also written as an SRT file.
   - The canvas layout: hook, move arena, WRONG/RIGHT stamps, callouts that follow the body, finale, subscribe.
   - Synthesised music and sound effects at -14 LUFS.
   - The QA gate.

## QA gate (`python -m dqf.quest3d qa <id>`)
| Area | Checks |
|---|---|
| Technical | 1080x1920, 30 fps, 15-60 s, audio track, -14 LUFS +-1 |
| Layout | all text inside the Shorts safe area, sampled 6x a second. This caught a real bug in pilot 2: titles slid in from outside the frame. Fixed. |
| Anatomy | every clip comes from a motion-library move whose per-frame joint QA passed |
| Consistency | one character build for every clip; every clip has all its frames |
| Artefacts | no black frames; no frozen picture longer than 1.6 s |
| Subtitles / narration | captions cover every spoken word; max 30 characters each; SRT written; narration ends before the video |
| Monetisation | no body-change, fat-loss, timeline or medical words in narration or on screen |
| Licensing | every asset class is on the licence register |
| Cost | recurring cost per Short under $1 |

## Cost breakdown (actual)
| Item | Pilot total | Per Short, recurring |
|---|---|---|
| Gemini Omni smoke test (Phase 1) | $0.22 | - |
| Gemini Omni cinematic shot (pilot 1) | $0.215 | ~$0.22 when a Short uses one; $0 otherwise |
| Blender clip render (20-job matrix, 197 runner-minutes) | $0 (public-repo runners) | $0: clips are reused, only new moves render |
| Short assembly + QA (1 runner, 3-5 min per run) | $0 | $0 |
| Narration (Kokoro, on the runner) | $0 | $0 |
| Script writer (later, Gemini Flash) | not used in the pilot (scripts hand-written) | ~$0.03 |
| **Total** | **$0.44 of the $10 pilot budget** | **$0.00-0.25 per Short** |

## Quality assessment (honest)
Strong:
- **Pilot 2 is the strongest.** The red WRONG stamps have callouts on the actual knee, heel and back, then the green slow-motion fix. It is clear, specific and easy to save.
- **Pilot 3:** the scan wipe reveals the quads lighting up, then the glutes, in slow motion. It is anatomy-driven and visually different from @Workout4D without copying them.
- **Consistency:** the same 3D hero appears in every shot, including the Omni shot, which stays on model because it is driven by a 3D render.
- **Captions and narration:** they are synchronised word by word.
- **Claims:** they are honest, technique cues only.

Weaker, for the next iteration:
- The character fills about 45% of the frame height. A bigger figure needs the text moved off the top band.
- The LV.1 vs LV.99 difference in the hook is moderate. The hook relies on the slouch and colour more than the body change.
- The eyes are small and realistic. The vest has no chevron or diagonal trim yet.
- In front views the glutes callout points at the hip side.
- The calf raise is a subtle movement at this size.
- The music and sound effects are the synthesised set already used by the daily Shorts.
- The AI viewer score (the paid Gemini review used by the daily pipeline) was not run on the pilots.

## Weak spots fixed (owner 2026-12-18 "Fix weak spots first")
Verified on a test branch first: four test Shorts (p1-p3 + `p4_floor_check` with push-up, split squat and glute
bridge), all QA PASS (run 50282205019), reviewed by eye, then merged to main.

| Weak spot | Fix |
|---|---|
| Hero only ~45% of the frame height | the clip is drawn up to 1.18x, with the feet on a lower floor line (y 1540) and a tighter header. The scale is capped by each clip's widest pose so the push-up and bridge stay in frame, and the figure is centred on its own bounding box. |
| LV.1 vs LV.99 contrast in the hook | the hook LV.99 is pushed 45% past the build (shape key -0.45); the LV.1 slouch is kept |
| Vest missing the 2D design details | copper diagonal across the front + double chevron on the left chest, drawn in the shader |
| Small realistic eyes | cartoon eyeliner line on the upper lids |
| 3-move finale had an empty 4th box | the 3rd box is centred |
| Callout leader lines crossed (glute bridge) | labels on each side take the slot order whose lines do not cross |
| Clips | all 10 moves re-rendered (run 50276475657), every joint QA PASS |

Still open: the music is the shared synth set (better music needs licensed tracks with attribution); the calf raise
stays a small movement.

## Incident found during the pilot
PyTorch 2.16 (released between runs) breaks the Kokoro narration: spaCy's curated-transformers needs
`torch.jit.script`. The daily push-up Shorts would also have failed at their next build. Both `daily.yml` and
`pilot.yml` now pin torch 2.15.0.

## Next steps (owner decision)
- Publish the pilots, or switch the daily format to quest3d.
- Fix the weaker points above.
- Add more moves (push-up, lunge, glute bridge). This needs floor poses and hand IK on the floor.
- Point the writer at the quest3d episode shape.
