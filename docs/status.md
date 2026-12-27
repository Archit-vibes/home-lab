# Status

Read this first after a restart.

- **Wave:** 2, dashboard, voice, unlock, calendar and mail, smart devices
- **Now:** wave 2 fix round 1: the build orchestrator fixes the ten open bugs (D-066 to D-069). Nothing of wave 2 is pushed yet.
- **Open bugs:** 2 high (BS-38, AC-17), 4 medium (BL-47, TF-10, TF-11, AC-18), 4 low (TF-12, BL-48, AC-19, TU-04).
- **Waiting for Archit:** see the section below. Nothing blocks the work.
- **Next step:** retest, top orchestrator check, push, tag `wave-2`, then wave 3.

## Waiting for Archit

- Google: Personal mode for the new Cloud project (G-25), the client from `google-setup.md`, and a yes before the real account is used
- Home Assistant token and real devices. Check WiZ firmware before buying (R-125)
- Their face and voice enrolment, recordings of "Jarvis" and "Yuki", and 3-4 other people for the tests
- Pass levels (G-20): 9 of 10 for them, 0 of 10 for others
- iPhone checks, and which device receives the daily backups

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
