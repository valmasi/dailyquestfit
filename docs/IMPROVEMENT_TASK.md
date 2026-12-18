# Daily improvement task (Claude desktop scheduled task)

Suggested schedule: every day at 21:30 UK (after the 16:00 UTC publish, outside peak hours, after the
No Friction No Fire task so two renders never overlap on the laptop). Name: "Daily Quest Fit: daily engagement improvement".

Prompt:

You are improving the YouTube Shorts channel "Daily Quest Fit" (@DailyQuestFit): automated gamer-style home-workout Shorts
competing with @Workout4D, for gamers, nerds and people under 30. The owner wants it to get more engaging every day: viewers
who stay to the end, comment, share and SUBSCRIBE (so they don't miss tomorrow's quest), and Shorts that are easy to find in
YouTube search (SEO).

Repo: C:\Users\siral\dailyquestfit (public GitHub repo valmasi/dailyquestfit; push to main). Read CLAUDE.md and
docs/ARCHITECTURE.md first and follow them strictly. Use `.venv\Scripts\python` from the repo root. Start with `git pull --rebase`.

Each run:
1. Read docs/INSIGHTS.md, docs/IDEAS.md, state/ideas.json, state/history.jsonl and the end of docs/GROWTH.md. If there are
   published Shorts, compare retention per scene, engaged views, likes/comments/subscribers per 1k views with each other and
   with the @Workout4D benchmark.
2. Brainstorm too: what makes a gamer under 30 stay, rewatch, comment, share or subscribe? (hook in the first 1.5 s, length:
   the rival's Shorts are ~19 s and ours ~27 s, loops, series/streaks, comments, titles/descriptions/tags/captions for search).
3. Pick ONE improvement with the best expected effect for its effort (best `new` idea in state/ideas.json, or your own if the
   data points elsewhere).
4. Build it, keeping every rule: no fat-loss/spot-reduction/timeline/medical claims; facts only from data/facts.yml with
   verified: true; tasteful thumbnails; no fake numbers or penalised engagement bait; never copy @Workout4D's titles or claims.
5. Test: pytest must pass (add a test for new logic); render a `_test-` episode, check `python -m dqf.make <ep> --stills`
   yourself, then full `python -m dqf.make <ep>` + `python -m dqf.qa <ep>` must print QA PASSED; delete the `_test-` folder.
   Never two renders at once. Stay under the Gemini cap in config/channel.yml; never build looks or sprite sets in this task. Since 2026-12-18 the daily Shorts are 3D (config publish.format: quest3d): test a 3D Short as CLAUDE.md '3D FORMAT LIVE' says (dqf.q3writer, `python -m dqf.quest3d make/qa`, dqf.main.viewer_check); use the dqf.make/dqf.qa steps only for changes to the old push-up fallback.
6. Mark the idea done/rejected in state/ideas.json, add a dated line to docs/GROWTH.md (what changed, which metric should
   show it), commit and push. If it fails and can't be fixed safely, revert and push nothing.
Never upload, delete or change YouTube videos, GitHub secrets or other projects. If a PAUSE file exists, stop.
End with a short report: what you looked at, the change and why, test results (QA PASSED, AI viewer score), what to watch.
