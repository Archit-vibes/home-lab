# Status

Read this first after a restart.

- **Wave:** 1, core, skill loader, matcher, notes and basic page
- **Now:** wave 1 fix round 1 is merged; the top orchestrator's own run passed (1041 pytest, 107 web, 120 browser, Docker). The finders are retesting.
- **Open bugs:** 24 fixed and waiting for a retest, BS-27 accepted until wave 2.
- **Waiting for Archit:** nothing blocking. Later: Google project mode (G-25), pass levels (G-20). Tell them about the WiZ firmware risk (R-125) again before they buy. The repo is public by their choice (D-001).
- **Next step:** retest the fixes, push and tag wave 1, then wave 2 with five build agents. Until unlock exists the app lets everyone in, so it stays on 127.0.0.1.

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
