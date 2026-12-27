# Status

Read this first after a restart.

- **Wave:** 2, dashboard, voice, unlock, calendar and mail, smart devices
- **Now:** the wave 2 build is merged (362a837), not pushed. The quality pass is running; see `reports/wave-2/quality-progress.md`. Archit is asleep and asked for work to continue all night; an hourly check in the top session resumes it after a usage limit.
- **Open bugs:** 26 rows of `bugs.md` await retest. 8 integration tests fail on main: 7 expect the old yes rule (D-064), 1 sends no session cookie. The quality team is updating them.
- **Waiting for Archit:** see the section below. Nothing blocks the work.
- **Next step:** fix loop, top orchestrator check, push, tag `wave-2`, then wave 3.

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
