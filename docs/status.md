# Status

Read this first after a restart.

- **Wave:** 5, extras: several Google accounts, reminders, Lock button, morning briefing
- **Now:** all four are in the real Jarvis (compose project `jarvis`, http://127.0.0.1:8000), updated 2026-12-29 with its data kept. A copy of the database from before is in the data volume as `before-2026-12-29.db`.
- **Checked:** pytest 1939 passed, 1 skipped; web 254 passed. Browser 140 of 145 passed; the 5 failures (small-screen layout, "Loading..." after an error) were fixed and those files passed again, but the whole browser suite was not repeated. Hands-on in Edge with mock Google 12 of 12: briefing, account added and named, reminder set, cancelled, shown and spoken on a locked page.
- **Not tested:** adding and signing in a second account with real Google, reminders and briefing with real Google, these commands by voice, the phone.
- **Open bugs:** no critical, high or medium. Low ones are in `bugs.md`.
- **Next step:** Archit names the accounts on the Accounts page, adds the others and tries reminders and the briefing. Everyday wordings come last, for example "how's the server doing", "any new mail", "what do I have today". The ProBook comes only when all of that works on the laptop.

## Waiting for Archit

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
| 2026-12-27 | tag `wave-2` | passed | Archit-vibes |
| 2026-12-27 | wave 3, tag `wave-3` | passed | Archit-vibes |
| 2026-12-27 | deployment scripts, Yuki's voice, voice cutoff, close matches | passed | Archit-vibes |
| 2026-12-29 | accounts, reminders, Lock button, briefing | passed | Archit-vibes |
