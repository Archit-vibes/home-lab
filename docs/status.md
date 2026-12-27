# Status

Read this first after a restart.

- **Wave:** 3, personalities and connecting everything
- **Now:** wave 2 is built, checked and pushed. Three wave 2 bugs and wave 3 are with the build orchestrator, two workers at most. Testing is light from here on (D-071).
- **Open bugs:** 1 high (BS-38, one-line fix), 2 medium (BL-49, BL-52), the rest low. BS-38, BL-49 and BL-52 are fixed first; tag `wave-2` after that.
- **Waiting for Archit:** see the section below. Nothing blocks the work.
- **Next step:** fixes, tag `wave-2`, wave 3, one full run and one short hands-on check, then wave 4 (deployment, which needs Archit).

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
| 2026-12-27 | wave 2, before its last three fixes | passed | Archit-vibes |
