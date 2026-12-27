# test-unit: wave 2 quality pass

**Task:** fill unit test gaps: R-013, R-018, R-021, R-022, R-039, R-185, R-186, R-199, recorder, editor rules, backup files, D-064.
**Result:** no product bug found in this part. All added tests pass; none is xfail. Not committed (brief).

## Added (new files only)
- `tests/core/test_q2_questions.py`: D-064 and R-199 on the pipeline (other or closed connection, expiry, short yes, one tap).
- `tests/core/test_q2_matching.py`: R-185 title splitting, R-186 speech-to-text forms, R-039 refusals.
- `tests/core/test_q2_events.py`: R-013 cron time zone, interval, skill not set up, failed run then next run.
- `tests/dashboard/test_q2_editor_backup.py`: R-018, R-021, R-022 limits; rotation, write in progress, damaged database.
- `tests/voice/test_q2_page_contract.py`: the server accepts every format and part size the page's recorder uses.
- `web/src/audio/recorder.q2.test.ts`: `record()` itself had no test. `web/src/panels/mic/mic.q2.test.ts`: while stopping.

## Fakes that could hide a wrong product (read by me)
- `record()` was faked in every test that used it; now covered with a stand-in MediaRecorder. A real browser is still needed.
- Voice tests replace `auth.verify_speaker`; only the `models` tests show the real one passes the gateway's `is True`.
- Google and Home Assistant fakes: read, no mismatch found. Real Google not tested; real Home Assistant is test-integration's.

## Runs (laptop, fakes; MAIN, whose code equals 362a837)
- My Python files: 66 passed, then one redundant test of mine removed (ruff and format rechecked). My web files: 11 passed.
- pytest without `tests/integration/`: 1574 passed, 1 failed, 1 skipped. The failure passes alone (6 of 6), see below.
- Full pytest: 1576 passed, 16 failed, 98 errors, all 114 in `tests/integration/`, which others were editing during
  the run (`KeyError: TEST_ROUTES_FILE` in `serve.py`). Says nothing about the product; rerun after those edits.
- vitest 228 passed; web lint and types, ruff, format pass; mypy passed (197 files, before the one removal).

## Test reliability (low, not my file)
- `tests/core/test_fix1_edge_server.py:142` `..a_body_that_stalls..` failed once under `-n 4`: 200 polls all got 200, so
  the 1 s `body_seconds` window was likely missed. Suggest a longer window or polling until a deadline.

## Not tested
Real browser microphone, iPhone Safari, `models` and Docker tests, the setup screen's React handlers.

## Questions
None. Note: a numeric weekday in an event's `cron` counts from Monday (APScheduler); `README.md:71` already says so.
