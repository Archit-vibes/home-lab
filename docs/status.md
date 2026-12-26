# Status

Read this first after a restart.

- **Wave:** 2, dashboard, voice, unlock, calendar and mail, smart devices
- **Now:** waves 0 and 1 are done and tagged. The build orchestrator is building wave 2; the quality orchestrator is retesting the wave 1 round 2 fixes.
- **Open bugs:** 11 fixed and waiting for a retest (1 medium, 10 low); BS-27 accepted until the wave 2 unlock. No critical or high.
- **Waiting for Archit:** nothing blocking. Later: Google project mode (G-25), pass levels (G-20). Tell them about the WiZ firmware risk (R-125) again before they buy. The repo is public by their choice (D-001).
- **Next step:** wave 2 quality pass and fix loop. Unlock must replace the open stub before anything is reachable from another device.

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
| 2026-12-27 | wave 1, tag `wave-1` | passed | Archit-vibes |
