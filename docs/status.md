# Status

Read this first after a restart.

- **Wave:** 1, core, skill loader, matcher, notes and basic page
- **Now:** wave 1 is built and the top orchestrator has tried it by hand (typed notes, time, date, names, confirmations, restart). Quality orchestrator is testing it and retesting the wave 0 fixes.
- **Open bugs:** see `bugs.md`. 53 wave 0 findings are fixed and wait for a retest. Waves 0 and 1 are not tagged yet.
- **Waiting for Archit:** nothing blocking. Later: Google project mode (G-25), pass levels (G-20). Tell them about the WiZ firmware risk (R-125) again before they buy. The repo is public by their choice (D-001).
- **For the next quality pass:** reword R-193 and R-206 for YuNet and SFace (D-051), and fix AC-12, AC-14 and AC-15.
- **Next step:** fix loop for wave 1, tag waves 0 and 1, then wave 2 with five build agents. Until unlock exists the app lets everyone in, so it stays on 127.0.0.1.

## Machine notes

- Development laptop: Windows 11, 8 cores, 16 GB RAM (about 4 GB free with normal use), Docker Desktop with WSL 2
- ffmpeg and Tailscale are not installed on the laptop
- Only one agent at a time may run the speech models or the full Docker setup

## Push log

Before each push the top orchestrator runs `scripts/check_secrets.py --all` and checks the GitHub account and commit emails.

| Date | Commit | Secrets check | Account checked |
| --- | --- | --- | --- |
| 2026-12-26 | 91e6d68 | pattern search only, the script did not exist yet | Archit-vibes |
| 2026-12-26 | 882922c | passed | Archit-vibes |
| 2026-12-26 | wave 1 merge, 4afbd3f and the commit after it | passed | Archit-vibes |
