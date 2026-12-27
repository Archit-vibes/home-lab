# Status

Read this first after a restart.

- **Wave:** 4, deployment and final checks
- **Now:** paused by Archit on 2026-12-27; nothing is running in the background. On the laptop: the real Jarvis (compose project `jarvis`, http://127.0.0.1:8000, their voice set-up copied in) and the demo (`jarvis-demo`, http://127.0.0.1:8151).
- **Open bugs:** no critical, high or medium. Low ones are in `bugs.md`. The voice check sometimes refuses the enrolled (synthetic) voice; set the cutoff with Archit's real voice.
- **Waiting for Archit:** see the section below. Nothing blocks the work.
- **Next step:** Archit sets the PIN and connects their personal Google account (`google-setup.md`), then checks calendar and mail. After that: face, clicking through the screens, the extras they choose (briefing and reminders suggested), a batch of everyday wordings last, for example "how's the server doing", "any new mail", "what do I have today". The ProBook comes only when all of that works on the laptop.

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
| 2026-12-27 | tag `wave-2` | passed | Archit-vibes |
| 2026-12-27 | wave 3, tag `wave-3` | passed | Archit-vibes |
| 2026-12-27 | deployment scripts, Yuki's voice, voice cutoff, close matches | passed | Archit-vibes |
