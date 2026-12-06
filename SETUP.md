# Setup: what's left that needs you

The pipeline is built and tested locally (two Shorts passed every QA check; nothing is uploaded yet).

## 1. Connect the YouTube channel (2 minutes, your clicks)
```powershell
cd C:\Users\siral\dailyquestfit
.venv\Scripts\python scripts\youtube_auth.py
```
Google opens. Pick **Daily Quest Fit (@DailyQuestFit)** in the channel chooser and approve. It reuses your existing
"Plainly AI Daily Publisher" Google app and saves the YouTube keys to `.env` (never printed).
Custom thumbnails need the channel to be phone-verified (YouTube Studio > Settings > Channel > Feature eligibility).

## 2. Where the daily run happens
Recommended: a **public** GitHub repo, valmasi/dailyquestfit. Actions minutes are unlimited and free; secrets stay
encrypted; the code and character art become public (no keys or tokens are in the repo).
```powershell
gh repo create valmasi/dailyquestfit --public --source . --push
.venv\Scripts\python scripts\push_secrets.py
```
The workflow runs daily at 09:23 UTC. It makes TOMORROW's Short(s) and schedules them for 16:00 UTC
(config/channel.yml > publish), so a late GitHub schedule never moves the publish time.
Manual run: Actions > daily > Run workflow (dry_run = make and test only; library = build a new exercise).

## 3. Pace and budget (config/channel.yml)
- `publish.per_day`: 1 to start (slots 16:00, 20:00, 12:00 UTC are used in that order when raised).
- `max_usd_per_day`: Gemini cap. A normal day costs ~$0.02 per Short; a new exercise costs ~$1–1.5 once.
- Pause everything: create an empty file called `PAUSE` in the repo.
