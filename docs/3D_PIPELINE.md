# Daily Quest Fit: cloud 3D + AI-video pipeline (owner brief 2026-12-15)

Status is kept honest here: **built + tested**, **in progress**, or **planned**. Nothing runs on the owner's laptop
except light API calls and file edits; every render runs in the cloud.

## Architecture

```mermaid
flowchart LR
  subgraph Plan["Plan (GitHub Actions, daily)"]
    I[insights.py<br/>retention + rival benchmark] --> W[rwriter.py<br/>routine script, SEO]
    M[(data/moves.yml<br/>routines.yml)] --> W
  end
  subgraph Anim["Animation sources (routed per shot)"]
    B["Blender job<br/>Rigify character + code-keyed motions<br/>EEVEE / Cycles"]:::bl
    O["videogen.py<br/>Gemini Omni 1.2 Flash<br/>cinematic shots only"]:::ai
    S[Static AI images<br/>thumbnail figures]:::ai
  end
  W -->|anatomy-critical moves| B
  W -->|intro / transition shots| O
  W -->|before / after figures| S
  B --> C[(Cache: R2 bucket<br/>move clips by hash)]
  O --> C
  C --> E[engine/routine.js<br/>HUD, labels, muscles, subscribe]
  E --> V[voice.py Kokoro + sound.py] --> Q[qa.py gate<br/>19+ checks + AI viewer]
  Q -->|pass| U[youtube.py<br/>scheduled upload, thumbnail, captions]
  Q -->|fail| H[held + second chance]
  classDef bl fill:#0b3d4a,color:#fff
  classDef ai fill:#4a2b0b,color:#fff
```

## Routing rules (Phase 4)
| Shot type | Source | Why |
|---|---|---|
| Exercise movement, correct vs incorrect form, slow motion, muscle activation | **Blender** (Rigify, joint limits, keyed by code) | anatomy must be exact and repeatable; cached per move, re-used by every Short |
| Cinematic intro/transition (character in a neon room, mood shots) | **Gemini Omni** (720p, 2-4 s) | no anatomy precision needed; ~$0.07/s |
| Before/after thumbnail figures | **static AI image** (looks.py) | one per look, re-used |
| HUD, labels, captions, subscribe | **canvas engine** | deterministic, free |

## Provider independence
`dqf/videogen.py`: production code calls `generate(Shot(...))`; providers sit behind `PROVIDERS`. Every result is
cached by a hash of the request, costs go to the shared ledger under the daily cap, one bounded retry.
Blender jobs follow the same rule: a move clip is keyed by (move, rig version, camera, look) and rendered once.

## Status
| Piece | Status | Evidence |
|---|---|---|
| Veo 3.1 on our key | gone (404) | `GET /v1beta/models/veo-3.1-generate-preview` -> 404, 2026-12-15 |
| Gemini Omni 1.2 Flash video | **built + tested** | smoke clip 3 s 9:16 720p, 21.5 s, $0.22 (usage-billed), 24 fps 720x1280, character on-model |
| Blender on GitHub runners | **built + tested** | run 49430817350: Blender 4.5.17 LTS, Rigify rig (706 bones), code-driven IK squat with feet planted, thigh emission keyed to depth; 1080x1920 frame: Cycles CPU 32 samples ~33 s, EEVEE (software GL) 36-56 s; 48-frame half-res EEVEE preview 20 min |
| Render speed plan | planned | render only the character area (~900x900, transparent) once per move loop (~48 frames), split frames across parallel runner jobs (free on a public repo); RunPod GPU only if this is still too slow |
| Anatomical character (MPFB2 base + Rigify + muscle-group masks) | **built + tested** (v6, look still being polished) | `blender/character.py`, run 49462813578 (~3 min incl. 12 check renders, build alone ~3 s): MakeHuman CC0 body (young adult male, LV.99 macros) with an **LV1 shape key** (slim beginner body, morphable on camera); MPFB Rigify metarig -> generated rig (930 bones, 181 deform), skin bound to DEF bones; **14 muscle groups** (pecs, abs, obliques, traps, lats, lower back, delts, biceps, triceps, forearms, glutes, quads, hamstrings, calves) as smooth masks packed in 4 colour attributes (EEVEE attribute limit), each glowing by a keyable `act_<group>` value; outfit from the 2D design (teal vest, copper trim + zip + stand collar, black joggers with copper stripe, teal trainers with copper soles, copper wristbands, hair) cut in the shader from rest positions so every line stays clean; vest/joggers/shoes have an `xray` value (transparent anatomy layer); deep IK squat keeps the feet planted. Known gaps: hair is a sculpted cap (no strands yet), face is realistic rather than cartoon, no joint limits yet (motion step) |
| Cartoon look (owner 2026-12-15: "Switch to cartoon") | **built + tested** (v7.4) | `blender/character.py`, run 49498008198 (~3 min incl. 13 check renders): every material cel-shaded (flat colour cut into shadow/mid/lit/highlight bands from one sun of strength 1, thin cool rim), colours sampled from the 2D reference art, Standard view transform; **ink outlines** = inverted-hull Solidify modifier `ink` on every object (thinner on the face via vertex group `ink_w`, clothes reuse their cut so cut-away parts get none); cartoon build (LV.99 pushed 50% past the macro limit away from LV.1); head scaled 1.08 in pose (keep when posing); relaxed fists via Rigify finger masters (`set_fists`); hair = 9-ring tapered clumps swept back with a front quiff, rigid on the head bone; two crisp arched brows; face kept in the lit tone (packed channel `face`); muscle glow is a flat hard-edged orange; x-ray hides the cloth fill fully and keeps its outline. Known gaps: eyes are still small/realistic, no chevron or diagonal trim on the vest yet, hair is locks rather than the 2D wave |
| Character build mode | built | `--build-only`: builds the rigged character in ~3 s with no renders, so every motion script builds it fresh (no binary .blend in git) |
| Exercise motion library (code-keyed, joint limits, correct vs incorrect) | **built + QA-passed** (6 moves) | `blender/motion.py` (owner 2026-12-15 "Start motions"): builds the character fresh, keys each move on every frame from a phase function on the Rigify controls (torso, chest, hips, FK arms, foot_ik, thigh_ik for knee direction, foot_heel_ik for heel roll), one Blender Action per move for rig, camera, glow and x-ray. Moves: `squat` (hip hinge, knees-out cue, heels down), WRONG-form `squat_knees_in`, `squat_heels_up`, `squat_back_round`, `jumping_jack`, `calf_raise`. Muscle glow + x-ray clothing are keyed with the movement. Slow motion = `--slow=2.5` (procedural, so no stutter). **Joint QA on the evaluated skeleton every frame**: knee flex <= 145, hip flex <= 130, elbow <= 150, trunk lean <= 60, spine bend <= 45; correct squat must reach knee flex >= 90 with heels down (< 1.5 cm), toes planted, knees within 3 cm of the toe line, neutral spine (< 15) and trunk parallel to shins (+-15); each wrong-form move must show its fault clearly (knees cave >= 5 cm / heels lift >= 3 cm / spine bend >= 25). Run 49505086811: all moves PASS (correct squat: knee flex 105, knees 0.6 cm in, heels 0.0 cm; heels-up 4.6 cm; knees-in 17 cm; back-round spine 33; calf raise heels 5.5 cm, toes 0 slide). Outputs transparent RGBA frames + mp4 previews + `motion_library.blend` |
| Render speed (measured) | **solved for the pilot** (blender-clips.yml: 20-job matrix, 750 frames 1000x880 in 16 min wall, 197 free runner-minutes) | GitHub CPU runner, EEVEE via Mesa: ~13 s/frame at 540x960 (TAA 8). A 1080x1920 Short with ~15 s of 3D would take hours on one runner, so the pilot renders split the frames across a parallel job matrix (free, public repo) and only the character area; RunPod GPU (owner's account) stays the fallback |
| R2 cache for clips | planned (needs an R2 bucket + token from the owner's Cloudflare account) | |
| Routine Short layout + writer (2D) | built (inert) |
| quest3d Short format (3D clips, stamps, body-tracking callouts, cine shots, SRT, 3D QA gate) | **built + tested** | engine/quest3d.js, dqf/quest3d.py, .github/workflows/pilot.yml | engine/routine.js, dqf/routine.py, dqf/rwriter.py; switched off until the 3D moves exist |
| 3 pilot Shorts | **built in the cloud, QA PASSED, reviewed by eye; not published** | docs/PILOT_REPORT.md (runs 49939505629, 49939655957) |

## Licence register
| Asset | Licence | Commercial use on YouTube | Obligations | Status |
|---|---|---|---|---|
| Blender, Rigify | GPL (software) | yes; renders are ours | none on the output | used |
| MPFB2 add-on code | GPL-3 (software, installed on the runner only) | yes | none on the output | used (v2.0.18, sha256-checked) |
| MakeHuman base mesh + targets + Rigify metarig shipped in MPFB2 | CC0 | yes | none | used: the hero body |
| Z-Anatomy muscle models (if used) | CC BY-SA 4.0 | yes | credit in descriptions; share-alike applies to modified MODELS | candidate, verify before use |
| Mixamo | not used (owner chose code-keyed motions) | - | - | - |
| Gemini Omni / Gemini image outputs | Google Gemini API terms | yes | SynthID watermark in Omni video; no realistic-people deception | used |
| Character design | owner's own | yes | - | used |
| Kokoro-82M voice | Apache-2.0 | yes | - | used |
| Fonts (Anton, Montserrat, Orbitron, Rajdhani) | SIL OFL | yes | licence texts kept in engine/fonts | used |
| Music + SFX | synthesised in code (dqf/sound.py) | yes | - | used |

## Cost model (targets)
| Item | Per Short | Notes |
|---|---|---|
| Blender renders (GitHub public-repo runners) | $0 | moves rendered once and cached; only new moves cost runner time |
| Omni cinematic shot (optional, 3 s 720p) | ~$0.22 | skip on days the budget is tight |
| Writer + AI viewer + insights | ~$0.03 | Gemini flash |
| **Recurring total** | **~$0.03 - $0.25** | target < $1 |
| Pilot budget (approved 2026-12-15) | $10 | spent so far: $0.22 (Omni smoke test) |
