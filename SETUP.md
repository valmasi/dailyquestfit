# Setup: what's left that needs you

The pipeline is built and tested locally (two Shorts passed every QA check; nothing is uploaded yet).

## 1. Connect the YouTube channel: DONE 2026-12-06 (channel UCiQfZlA9LnNyLyMCRVkFSMw, Daily Quest Fit)
```powershell
cd C:\Users\siral\dailyquestfit
.venv\Scripts\python scripts\youtube_auth.py
```
Google opens. Pick **Daily Quest Fit (@DailyQuestFit)** in the channel chooser and approve. It reuses your existing
"Plainly AI Daily Publisher" Google app and saves the YouTube keys to `.env` (never printed).
Custom thumbnails need the channel to be phone-verified (YouTube Studio > Settings > Channel > Feature eligibility).
Until then YouTube answers 403; each daily run retries missed thumbnails for 14 days (thumb.jpg is kept in git).

## 2. Copy the keys to GitHub: DONE 2026-12-06 (first real run scheduled Short #1 for 2026-12-07 16:00 UTC)
The public repo **github.com/valmasi/dailyquestfit** exists (created 2026-12-06). Its Actions minutes are free, and secrets stay encrypted.
Copying keys into it must be done by you. Run this in a **Start-menu PowerShell** (the app's Terminal panel can't see your `gh` sign-in):
```powershell
cd C:\Users\siral\dailyquestfit
.venv\Scripts\python scripts\push_secrets.py
```
It copies `GEMINI_API_KEY` and the `YT_*` keys from `.env` to the repo's Actions secrets and never prints the values.
Until they are there, the daily run skips quietly.

The workflow runs daily at 09:23 UTC. It makes TOMORROW's Short(s) and schedules them for 16:00 UTC
(config/channel.yml > publish), so a late GitHub schedule never moves the publish time.
Manual run: Actions > daily > Run workflow. Options: dry_run = make and test only; library = build a new exercise;
episode = re-render and test an existing episode for free.

## 3. Pace and budget (config/channel.yml)
- `publish.per_day`: 1 to start (slots 16:00, 20:00, 12:00 UTC are used in that order when raised).
- `max_usd_per_day`: Gemini cap. A normal day costs ~$0.02 per Short; a new exercise costs ~$1–1.5 once.
- Pause everything: create an empty file called `PAUSE` in the repo.
