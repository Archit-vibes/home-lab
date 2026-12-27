# Wave 2 progress (build)

- Merged: preparation, unlock, dashboard, smart home, voice, google. All build worktrees removed.
- Now: full run with `--docker --browser` and the `models` tests, using the running container, bugs.md Status, reports.
- Known failures, all in `tests/integration/` (quality's): 7 in `test_confirmations.py` expect the old rule that D-064 replaces; `test_connections.py::test_a_command_finishes_once_after_its_request_is_lost` sends no session cookie.
