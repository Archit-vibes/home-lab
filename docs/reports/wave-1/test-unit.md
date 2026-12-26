# Wave 1 quality: unit test gaps (test-unit)

**Task:** fill unit test gaps at main 179e4f0. **Result:** 201 tests added; 3 fail on real bugs (TU-01 to TU-03).

## Files (all new; commits a6b7472, 91ba699, 966d23a, c668968, f9b5fb4)
- `tests/core/test_{daytime,pipeline,notes,migrations,skill_loader,config,safelogger}_gaps.py`
- `tests/scripts/test_check_gaps.py`
- `web/src/api/{client,socket}.gaps.test.ts`, `web/src/panels/command/conversation.gaps.test.ts`

## Runs
- Baseline before my files: pytest 597 passed; vitest 61 passed.
- pytest on the `*_gaps.py` files, 3 runs: 160 passed, 2 failed each time (TU-02, TU-03).
- vitest, whole web suite: 99 passed, 1 failed (TU-01). `tsc` and `eslint` passed.
- ruff and format pass on my Python files; mypy reports nothing in them.
- The repo-wide ruff, format and mypy runs did fail, in `tests/integration/` and `tests/browser/` (uncommitted,
  not mine).

## Bugs
**TU-01, medium.** `web/src/panels/command/conversation.ts:74`. The reply of an older, slower command removes the
Yes and No buttons of a newer question, which the server still holds.
Repro: send a slow command, then one that asks (`launch rocket`); the question arrives first, then the slow reply.
Test: "keeps a question when an older, slower command replies after it". Run with a fake socket, not a real browser.

**TU-02, low.** `skills/notes/handler.py:25`. `skills.notes.read_count: 0` starts without complaint, and "read my
notes" then says "You have no notes." although notes exist. Contracts section 2: counts are above zero, checked at start.
Test: `test_notes_gaps.py`.

**TU-03, low.** `core/routes.py:210`, fails at `core/history.py:16`. Text with a lone surrogate (valid JSON, `\ud800`)
gives HTTP 500 (`UnicodeEncodeError`); over the WebSocket, "Something went wrong." and no history row. Should be
`bad_request`. Unlikely from the page as used normally.
Repro: POST `/api/command` with body `{"text": "note a \ud800 b"}`. Test: `test_pipeline_gaps.py` (HTTP only).

## Seen, not filed
- `parse_time("5p.m.")` (no space) is refused; `5pm` and `5 p.m.` work.
- `voice_enrol` and `face` accept a minimum above the maximum; contracts do not forbid it (matters in wave 2).

## Not tested
`scripts/timing.sh`, further `check_secrets.py` cases, scheduler firing, React screen effects (no DOM in the tests),
models, Docker, a real browser or phone, Linux.
