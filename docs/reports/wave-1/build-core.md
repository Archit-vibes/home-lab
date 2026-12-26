# Wave 1: Python side (build-agent "core")

**Result:** done, with the quality fixes. Branch `worktree-agent-ac5722824c1f72aeb`, code head 6c6a308 (main 38e299c
merged). Not merged into main or pushed.

## Commands run at 6c6a308
- `check.py --docker`: all passed (ruff, format, mypy 63 files, pytest 508 passed 0 failed, eslint, tsc, vitest 6, vite
  build, image, speech imports and audio, healthy, health and page). Web is still the wave 0 page.
- Hardened container: typed notes worked, `cap_drop ALL`, no-new-privileges, pids 512, log rotation, the three mounts
  read-only, healthy after restart. Own project, removed.

## Bug -> test (in `tests/core/` unless named)
| IDs | Test |
| --- | --- |
| BL-01, AC-07, BL-14, BL-15, BL-18, BL-19 | test_matcher (unsure list, dates, key, exact tie); BL-14 also test_context |
| BL-06, BL-07, BL-17, AC-09, AC-11, BL-13, BS-07 | test_pipeline; BS-07 events: test_skills |
| BL-08, BS-02, BS-05, BL-30 | test_http (ASGI calls and paths) |
| BL-09 | test_ws header and frame |
| BL-10, BL-11, BL-16 | test_skills |
| BL-20, BL-23 | test_db, test_context |
| BL-28, BL-29 | test_config |
| AC-02, BS-12, BS-14, BS-15 | test_deploy_files |

Already right before, now guarded: BS-12, BL-09, BL-15, BL-19, AC-11, AC-07 and BS-02 (mostly), BS-05.
BL-07, BL-17 and AC-09 are pipeline hooks only; the voice side is wave 2.

## Choices to confirm
- Two exact matches of equal length for different actions still only suggest.
- A spoken yes with no `recorded_at` or `speech_seconds` does not count. An early yes keeps the question and re-asks.
- `short_reply` does not extend the session (`CommandResult.touches`, not sent).
- A suggestion that points at a private action stores its template.
- Added for BS-04: `audio.decode(..., max_seconds)` raising `TooLong`; wave 2 passes `limits.clip_seconds`.
- Earlier readings (accepted): matcher methods on `app.state.matcher`, score over all fixed words together.

## Long input
Matching now runs in a thread, so the event loop is not held. The work itself is still up to 0.66 s for a 2,000-character
input made to fit a day-and-time phrase (this laptop).

## Not tested
- The web page against this backend; a real browser; the ProBook; native Linux Docker (gateway rule tested with fakes,
  and the read-only mounts need the files readable by uid 10001 there).
- `audio.decode` on real phone or Chrome recordings. Cron events firing. README setup on a clean machine.
- The Docker Engine 28+ rule (BS-13): documented in README; `deploy.sh` is not mine.

## Risks
- A mistyped private command whose first word is also wrong is stored as typed. A private skill that failed to load
  cannot mark its words private.
- APScheduler counts cron weekdays from Monday = 0 (README says to use names).
