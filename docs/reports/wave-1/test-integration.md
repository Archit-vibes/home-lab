# Wave 1 quality: parts together (test-integration), fix round 1 retest 2
**Tasks:** A, retest TI-04. B, make the Python suite finish sooner by changing `tests/integration/` only (commit 42548a5).
**Result:** A, TI-04 can be closed. B, the suite went from about 70 s to about 60 s on a quiet laptop; no test or assertion was removed.

## A. TI-04 (real server process, code at a37af1f)
- `test_escaped_text_...` passes. By hand, escaped and unescaped: 2,000 characters accepted and 2,001 refused as `too_large`,
  the same over WebSocket and HTTP. Also right: escaped quotes, Hindi, mixed text, half an emoji (`bad_request`).
- Junk that is not JSON is still refused. The socket stayed open every time.

## B. What changed
- 27 more tests use a shared server: one per worker, put back to its first state after each test (tables, gates, sockets,
  open question). A test that leaves it unwell fails itself, and after any failure the server is replaced. I checked this with
  throwaway tests that left a handler waiting, killed the server, or failed.
- Restart, crash, load, limit and own-config tests keep their own server.
- Splitting files would not help: xdist's default `load` mode deals out runs of neighbouring tests and ignores files. One
  worker got most of the slow ones, so `tests/integration/conftest.py` now spreads them among this folder's own places.

## Times: full suite, `-n 8 -vv --durations=0`, own worktrees at a37af1f, 1041 passed and 0 failed in every run
| | Before | Final version |
| --- | --- | --- |
| Quiet at the start (CPU 2-3%) | 68.7, 70.4 s | 56.9, 60.3, 61.8 s |
| Other agents' tests running (CPU 37-74%) | 151.4, 108.5 s | 116.1 s |
- The loaded runs had different loads, so don't compare them. Other agents ran core and browser tests in the window; some
  core test processes were also there at the start of 4 of the 5 quiet runs, using little CPU. Sharing alone, without spreading: 110.8 s, loaded.
- Collected: 1041 before and after (109 mine, same test ids; 191 lines with an assertion in both).
- Order: my folder passed reversed and in 2 shuffled orders (`-n 6`), and in one process. The full suite was not shuffled.
- On main at 8d9581d plus my change: `tests/integration` 109 passed; ruff, format and mypy pass. Full suite not run there
  (8d9581d and a37af1f differ in docs only). Logs: `logs/fix1rt2-integ/`.

## For the build team (not changed by me)
- Most time left outside my folder: `tests/core/test_pipeline.py` 28 s of worker time, nearly all setup (about 0.5 s a test),
  `tests/scripts/test_check_secrets.py` 24 s, `test_fix1_logic.py` 19 s (nearly all setup). A cheaper setup there is the next gain.
- Test gap: my servers run without the Dockerfile's `--http core.main:Connections`, `--ws-max-size` and `--no-proxy-headers`, also
  in `test_entry_point.py`, which says it runs that command. Connection caps and header deadlines are not covered in my folder. I can add them next.
## Bugs
TI-01, TI-02, TI-03: closed earlier, their tests pass. TI-04 (low, core/ws.py): fixed in b3c8f43, retest passed. No new bugs.
## Not tested
Google, Home Assistant, speech (later waves); Linux, Docker, SIGTERM, a real browser here, disk full, power loss. `ctx.http`
offline, slow, 401, bad data and cut halfway: passed with a test service.
