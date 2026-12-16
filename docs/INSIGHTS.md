# Insights (2026-12-16T04:26 UTC)

Written by `python -m dqf.insights` (daily run). The writer reads `writer_notes`.

**Summary:** Early metrics show low reach (7 to 170 views) with high search dependency and weak algorithmic distribution in the Shorts feed due to low engaged ratios (16% to 36%). While initial 3-second hook retention is solid (over 100% due to loops/rewatches), retention plummets between 3 and 10 seconds where pacing slows down across quest and lore scenes.

**Vs @Workout4D:** Workout4D vastly outpaces us in algorithmic reach with snappy 13-19s formats, while we are lagging behind due to over-long 25s runtimes and weak feed swipe-through rates.  (confidence: low)

## Our Shorts

Kept 3 s = audience watch ratio at 3 s (over 100% = viewers looping back); Search = share of views from YouTube search; Worst = the scene (or time window) that lost the most viewers.

| Short | Format | s | Views | Engaged | Kept 3 s | Avg % | Search | Likes/1k | Comments/1k | Subs | Worst |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LV.1 Push-Up → LV.99 Armor Chest | single | 25.63 | 86 | 0.247 | 105% | 48.2 | 25% | 0 | 11.6 | 0 | 3-6 s (-57%) |
| 10 Push-Ups: LV.1 Rookie → LV.99 Boss | single | 25.03 | 36 | 0.229 | - | 45.8 | 26% | 0 | 27.8 | 0 | - |
| Push-Ups: LV.1 Desk Slouch → LV.99 Posture | single | 24.77 | 7 | 0.5 | - | 46.3 | 100% | 0 | 142.9 | 0 | - |
| 10 Push-Ups: Bronze Tier → Diamond Strength | single | 25.77 | 170 | 0.163 | 100% | 46.1 | 10% | 5.9 | 5.9 | 0 | 3-6 s (-30%) |
| 10 Push Ups a Day: LV.1 Novice → LV.99 Elite | single | 26.9 | 40 | 0.359 | 108% | 61.1 | 97% | 0 | 25 | 0 | 10-15 s (-38%) |
| Push-Up Form: LV.1 Glitch → LV.99 Power | single | 22.7 | 51 | - | - | - | - | 0 | 19.6 | 0 | - |

## @Workout4D benchmark

4,880,000 subscribers, 3875 videos. Median of their Shorts among the last 50 uploads (34 of 50): 3,685.0 views, 26.95 likes/1k, 19.0 s long.

| Top titles | Views | Likes/1k | s |
|---|---|---|---|
| This Bed Workout Destroys Hanging Belly Fat - Waist Snatch | 16,225 | 12.7 | 13 |
| Flatter Belly Under Your Sweater | 12,784 | 22.6 | 19 |
| Back Rolls Smooth Out Before You Get Up | 10,556 | 22.8 | 19 |
| Saggy Upper Arms Tighten With Bottles | 10,238 | 20.0 | 19 |
| The 10-Minute Liquid Facelift De-Puff Your Face, Define Jawline & Tighten Neck | 9,546 | 15.3 | 13 |
| Day 3 Of 6 One Towel Is All It Takes To Smooth Cellulite & Saddlebags | 9,430 | 41.0 | 62 |
| Heavy Thighs Slim Down Lying Flat | 8,713 | 20.4 | 19 |
| Face Fat Melts Into A V Shape | 8,500 | 14.7 | 19 |
| Flatten Cortisol Belly & Melt Stress 12-Min Yoga Reset For Women | 7,956 | 18.5 | 13 |
| Eliminate 5 Stubborn Trouble Areas At Once 20-Min Standing Full Body Reset | 7,463 | 20.5 | 13 |

## Hook experiments (engaged share = viewed vs swiped away)

| Hook pattern | Shorts scored | Engaged share |
|---|---|---|
| question | 0 | - |
| mistake | 0 | - |
| open_loop | 0 | - |
| stake | 0 | - |
| dare | 0 | - |

## Writer notes (applied automatically)

- Cut hook narration length to under 2 seconds; immediately bridge into movement rather than static title cards.
- Eliminate passive game lore exposition in favor of immediate actionable form cues.
- Frame titles around specific game-tier progressions (e.g. 'LV.1 Novice -> LV.99 Elite') which show our best engagement and search performance.
- Make audio and visual cues punchier at the 3-second mark to arrest the 20-50% audience dropoff.
- Replace vague CTAs with a specific challenge prompt (e.g., 'Comment your current rank') to capitalize on gamer comment propensity.

## Scene fixes (for the weekly improvement pass)

- quest: Shorten or animate the quest card overlay directly on top of active movement instead of pausing the action.
- fact: Compress or merge the lore card into the muscle scan to eliminate the massive 10-15s dropoff.
- scan: Speed up the muscle scan graphic to 1.5 seconds maximum with high-contrast UI highlights.
- outro: Trim outro screen from 5+ seconds down to under 2 seconds to boost completion rate and loop replayability.

## Title patterns

- 10 [Exercise]: LV.1 [Beginner Tier] → LV.99 [Master Tier]
- [Exercise] Form: LV.1 Glitch → LV.99 Fix
- [Exercise]: Bronze Tier → Diamond Strength
- LV.1 [Gamer Archetype] → LV.99 [Workout Upgrade]

## Lean into

- LV.1 to LV.99 progression framing
- Single-exercise form mastery breakdowns
- Tighter total duration (aiming for 15-18 seconds)

## Stop doing

- Publishing only push-ups without exercise variety
- Static quest/lore title cards that pause physical movement
- Exceeding 22 seconds total runtime before fixing core retention
