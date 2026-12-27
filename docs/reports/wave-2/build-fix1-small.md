# Wave 2 fix round 1, piece "small" (w2f1-small), from 18f4dc4

**Result:** AC-19, BL-48, TU-04 fixed. Calendar passed with a test service; no Docker or real models run.

## Changes
- AC-19: `core/main.py` `build_app` configures logging before the models load. The set-up runs once, so no double lines.
  Test: `tests/core/test_app.py` (own process, stand-in loaders); failed without the fix.
- BL-48: `skills/calendar/handler.py` refuses a time the clocks skip, before the question ("There is no 1:30 AM on
  Sunday 28 March 2027: the clocks skip it. Nothing was saved. Say another time."). A time that occurs twice (fall
  back) means the first of the two; the question and reply do not say so. `docs/contracts.md` calendar line updated.
  Tests: 3 refusals failed without the fix; 3 edge times (incl. fall back) saved once on repeat.
- TU-04: `tests/core/test_fix1_edge_server.py`. No polling loop: the test waits for "100 Continue" (the server sends it
  once it holds the room), then one probe must get 503. `body_seconds` 1 -> 4.

## TU-04 causes, each reproduced on the old test with an induced delay ("200 polls all got 200", as seen)
- First poll later than the 1 s window (1.2 s sleep; one `httpx` request from here already takes about 0.25 s).
- A poll still being handled when the stalled headers arrive (50 ms sleep in middleware, headers sent late): the
  *stalled* request is refused as busy, so every later poll gets 200. Polling to a deadline would not have fixed this.
- New test passed with both delays (the second cannot arise: no poll before the room is held), and fails when the room
  check is disabled.
- While fixing: a probe with a body got `ReadError` (WinError 10053) once in the full suite, as the refusal closes the
  connection before the body is read. The probe now sends headers only.

## Commands
- `pytest tests/core/test_app.py skills/calendar/tests`: 61 passed; without the fix 57 passed, 4 failed.
- `pytest test_fix1_edge_server.py test_fix1_edge.py -n 4`, 3 times: 33 passed each.
- `scripts/check.py`, first run: pytest 1729 passed, 1 failed (the ReadError above), 1 skipped; web all passed.
- `scripts/check.py`, final: ALL PASSED; pytest 1730 passed, 1 skipped; web 228 passed (`logs/w2f1-small/check.log`).

## Note for the orchestrator (not my files, not changed)
- A real browser or client sending a body to a full or refusing server can see a reset instead of the message on
  Windows (read from the one failure above; not tested on Linux or in the container).
