# w2-dashboard (wave 2, rounds 1 and 2)
Task: phase 2 dashboard. Result: built; round 2 items done; 1 `tests/integration` test fails, on `main` too.
Code: `core/dashboard/`, `skills/server/`, `web/src/{screens/{editor,history},panels/{stats,history}}/`, `web/public/`.
## Round 2 (`main` `da565dd` merged; `scripts/check.py --browser`, `logs/w2-dashboard/check-r2.log`)
- ruff, format, mypy, web lint, types, build: pass. Web tests 172, browser tests 131: pass.
- pytest: 1306 passed, 1 failed: `test_connections.py::test_a_command_finishes_once_after_its_request_is_lost`
  ("gave up waiting until the handler reached the gate job"). Failed 5/5 alone here and 1/1 on an export of `main`.
  Not changed; cause not established. `check_secrets.py`: pass.
- BL-46 `tests/core/test_seed_deleted.py` (placeholder, action, both; edited then deleted; new built-in added).
- TF-09 `watch.fix2.test.ts`, `notes.test.tsx`, `history.test.tsx`: both lists stay, with the message, also on a
  failed read. Closeness: `test_commands.py::test_a_shared_placeholder_does_not_make_phrases_close`.
- Menu wraps (`styles.css`). Test skill folders hold clock and notes; `tests/core/test_shipped_skills.py` loads all.
- With the old `commands.py` and `matcher`, 10 of the new tests fail.
## Round 1 real checks (not repeated after the merge)
- Real service: Edge at 390x844: add, rename, use a phrase, `server status`, history, graphs; nothing under 44 px.
- Real image (under the machine lock): manifest and icon types right; backup mode 0600, no session rows or bytes.
## Items and their tests (`tests/dashboard/` unless named)
- AC-05 `test_backup.py::test_the_scheduled_job_makes_a_backup_and_records_it`, `..._failed_backup_is_logged_and_shown`,
  `test_stats.py::test_the_stored_backup_result_is_shown`.
- BL-22 `test_backup.py::test_the_job_runs_at_the_configured_hour_in_the_config_time_zone`.
- BS-10 `test_backup.py`: `..._holds_no_session_not_even_in_free_pages`, `..._is_for_the_owner_only` (mode asserted on
  Linux only; seen in the image), `test_only_daily_backups_rotate`. Encrypting the outgoing copy is wave 4.
- fix1-runtime duplicate rule `test_commands.py::test_a_duplicate_is_refused`.
- R-171 `test_a_restored_backup_shows_the_same_notes`; R-018 `test_two_close_phrases_run_nothing`; R-019 to R-022
  `test_commands.py`; R-108 `test_history.py`; R-109 `test_stats.py`, `panels/stats/stats.test.tsx`; R-110
  `test_installable.py`; R-036 `skills/server/tests`; R-196 the scheduled-job test (job brought forward, real app).
- R-013: already covered by `tests/core/test_skills.py::test_events_run_by_themselves_and_go_to_history` (passed).
## Not tested / limits
- Install on an iPhone and full-screen launch. R-036 CPU within 10 points (only its range; too noisy); memory and disk are.
- A backup missed while the app was stopped is not made up at the next start (jobs are held in memory).
- Recent commands refresh on replies to this page and on reconnect, not for events or other devices as they happen.
- Delete has no "are you sure"; a deleted built-in comes back only by adding it again (as a user phrase).
- BL-46: a built-in only edited (not deleted) still gets its shipped words back on a rename, as before.
## Questions
- `stats.interval_seconds` is read by nothing: the contract has the page ask every 5 s. Keep or drop?
