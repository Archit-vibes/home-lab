# Status

Read this first after a restart.

- **Wave:** 1, core, skill loader, matcher, notes and basic page
- **Now:** build orchestrator is building wave 1 and fixing the wave 0 findings. The skeleton (health check, empty page, Docker image) exists; no feature works yet.
- **Open bugs:** see `bugs.md`. Wave 0 review: 58 found, 0 critical, 5 high (1 fixed in the contract). Wave 0 is not tagged until the high ones are fixed and retested.
- **Waiting for Archit:** face model choice (D-035), needed before the wave 2 unlock work. Later: Google project mode (G-25), pass levels (G-20). The repo is public by their choice (D-001).
- **Next step:** quality pass on wave 1, fix loop, then wave 2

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

Next push waits for the secrets check fixes (BL-24 to BL-27, BS-20).
