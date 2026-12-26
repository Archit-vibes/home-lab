# Wave 1: Python side (build-agent "core")

**Result:** done, with the quality fixes. Branch `worktree-agent-ac5722824c1f72aeb`, code head 6c6a308 (main 38e299c
merged). Not merged into main or pushed.

## Commands run at 6c6a308
- `check.py --docker`: all passed (ruff, format, mypy 63 files, pytest 508 passed 0 failed, eslint, tsc, vitest 6, vite
  build, image, speech imports and audio, healthy, health and page). Web is still the wave 0 page.
- Hardened container: typed notes worked, caps dropped, no-new-privileges, pids and log limits, three read-only mounts,
  healthy after restart. Own project, removed.

## Bug -> test (`tests/core/`)
| IDs | Test file |
| --- | --- |
| BL-01, AC-07, BL-14, BL-15, BL-18, BL-19 | test_matcher; BL-14 also test_context |
| BL-06, BL-07, BL-17, AC-09, AC-11, BL-13, BS-07 | test_pipeline; BS-07 events in test_skills |
| BL-08, BS-02, BS-05, BL-30 | test_http |
| BL-09; BL-10, BL-11, BL-16 | test_ws; test_skills |
| BL-20, BL-23; BL-28, BL-29 | test_db, test_context; test_config |
| AC-02, BS-12, BS-14, BS-15 | test_deploy_files |

Already right (fully or mostly), now guarded: BS-12, BS-02, BS-05, BL-09, BL-15, BL-19, AC-07, AC-11.
BL-07, BL-17, AC-09: pipeline hooks only; the voice side is wave 2.

## Choices to confirm
- Two exact matches of equal length for different actions still only suggest.
- A spoken yes without `recorded_at` or `speech_seconds` does not count; an early yes keeps the question and re-asks.
- `short_reply` does not extend the session (`CommandResult.touches`, not sent).
- Added for wave 2: `audio.decode(..., max_seconds)` raising `TooLong`.

## Long input, not tested, risks
- Matching now runs in a thread, so the event loop is not held; the work is still up to 0.66 s for a 2,000-character
  input made to fit a day-and-time phrase (this laptop).
- Not tested: web page against this backend, real browser, ProBook, native Linux Docker (mounted files must be readable
  by uid 10001), real phone or Chrome audio, cron events firing, README on a clean machine.
- BS-13 (Docker Engine 28+) is only documented; `deploy.sh` is not mine.
- A private command with a wrong first word is stored as typed; a private skill that failed to load cannot mark words.
- APScheduler counts cron weekdays from Monday = 0 (README says to use names).
