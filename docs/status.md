# Status

Read this first after a restart.

- **Wave:** 1, core, skill loader, matcher, notes and basic page
- **Now:** PAUSED by Archit on 26 December 2026, late evening, during the wave 1 retest. No agent, test server or Jarvis container is running. Wait for Archit before continuing.
- **Open bugs:** `bugs.md` is behind. The finders closed all 24 retested bugs and reported 12 new ones: 1 medium (TF-05) and 11 low (BL-41 to BL-45, BS-33 to BS-35, TF-04, TF-06, TF-07). BS-27 stays accepted until wave 2.
- **Waiting for Archit:** nothing blocking. Later: Google project mode (G-25), pass levels (G-20). Tell them about the WiZ firmware risk (R-125) again before they buy. The repo is public by their choice (D-001).
- **Next step:** see "Resume here".

## Machine notes

- Development laptop: Windows 11, 8 cores, 16 GB RAM (about 4 GB free with normal use), Docker Desktop with WSL 2
- ffmpeg and Tailscale are not installed on the laptop
- Only one agent at a time may run the speech models or the full Docker setup

## Resume here

1. Start a new quality orchestrator to finish the wave 1 retest. The reports `bug-logic.md`, `bug-security.md` and `test-functional.md` in `reports/wave-1/` are complete. Still to do:
   - confirm the 12 new findings and update `bugs.md`
   - `accuracy` was stopped before it reported: re-mark the wave 1 requirements the fixes touch
   - review the changed cases in `test_daytime_gaps.py`, `test_matcher.py` and `tests/browser/conftest.py`
   - `test-integration`: make the Python suite faster (75 s alone) without dropping a test
2. Short fix round for TF-05 and the low bugs worth fixing now, then a retest.
3. Push, tag wave 1, and start wave 2 with five build agents (contracts section 1).

Close the open waiting entry first: `bash scripts/timing.sh stop 1 waiting-for-archit archit`.

## Push log

Before each push the top orchestrator runs `scripts/check_secrets.py --all` and checks the GitHub account and commit emails.

| Date | Commit | Secrets check | Account checked |
| --- | --- | --- | --- |
| 2026-12-26 | 91e6d68 | pattern search only, the script did not exist yet | Archit-vibes |
| 2026-12-26 | 882922c | passed | Archit-vibes |
| 2026-12-26 | wave 1 merge, 4afbd3f and the commit after it | passed | Archit-vibes |
