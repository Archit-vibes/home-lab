# Status

Read this first after a restart.

- **Wave:** 4, deployment and final checks
- **Now:** Archit is trying a local demo (compose project `jarvis-demo`, http://127.0.0.1:8151). Speech hints, close matches (D-075) and the voice cutoff 0.65 (D-074) come from their feedback. `deploy.sh` and `docs/deploy.md` are ready, not yet run on the ProBook.
- **Open bugs:** no critical, high or medium. Low ones are in `bugs.md`. The voice check sometimes refuses the enrolled (synthetic) voice; set the cutoff with Archit's real voice.
- **Waiting for Archit:** see the section below. Nothing blocks the work.
- **Next step:** Archit says who spoke in the last voice tests, picks the backup device and whether smart home goes on the ProBook, then deployment step by step with their yes to each sudo command.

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
