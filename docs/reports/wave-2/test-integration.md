# Wave 2 quality: test-integration (w2q-integ-1)
**Task:** update `tests/integration`, review D-063, test real Home Assistant and mock Google. **Result:** no product bug found. Changes not committed.
**Code tested:** `main` a41b5cb; its product code equals 362a837 (they differ in `docs/status.md` only).
## Runs
- `pytest tests/integration`: first 9 failed, 100 passed (the known 8, and the unclosed socket). Now **148 passed, 5 runs of 5** (`-n 4`, `-n 2`).
- `pytest -m docker -n 0 tests/integration` (new, 5.5 min): first 49 passed, 2 failed (two mistakes in my tests, below); now **51 passed**, 1 full run.
- Full suite 1723 passed, 1 skipped (other agents' new tests included). ruff, format, mypy, `check_secrets.py` pass.
- Broken copies of the product: 10 of 10 made the matching test fail; the unbroken copy passed (`logs/w2q-integ/mutants.log`).
## 1. Changed assertions (`test_confirmations.py`, `test_connections.py`)
- `..on_any_path_once`: buttons, and a word on the asking socket: as before. The 6 wrong-path cases expected ok or cancelled; now `unknown`, "not asked here",
  0 runs, question gone for every path, then asked again and run exactly once. Reason: D-064. Added: a yes on another socket (4 cases).
- `..survives_a_lost_connection` renamed `..is_cancelled_by_a_lost_connection`: expected the yes to run; now id (socket, HTTP) and bare yes run nothing, asking again
  runs once. Cut and closed. `limits.sockets: 1` shows when the server knows of the loss, so no sleep. Added: lost while the question is being made.
- `raw_request`: sends the cookie, always closes, and sends the body only after "100 Continue", so a 401 now fails the test.
- `..half_a_request..`: old checks kept. Added: a cut where the part received is a whole command, and the same request complete does run. Fails when a cut body is accepted.
- `..foreign_origin..`: the stranger now sends the session cookie, so the origin alone must refuse it (stricter).
- Docker tests corrected after run 1: a restarted mock seeds its events again, so I check that the event is absent and no POST was made; "locked" also matched
  "unlocked", so I look for "database is locked".
## 2. D-063 review
- Only the real PIN route; no bypass, preset session or patched check; nothing weakened. `sign_in` ignores a refusal, but tests then fail with 401.
- Gap: with a PIN set first, no test here started on an empty folder. Added one.
- Older gap: the harness ran without the image's `Connections` class and socket limits. `serve.py` and `harness.py` now read them from the Dockerfile; nothing new failed.
- `test_locked.py` (30): all 24 routes needing a session (list from the running app) and 6 message types, with no, expired, ended, made-up and stored-id cookie:
  refused, tables unchanged. Open sockets, late answers, time running out, new PIN: only `locked`, then 4401.
## 3. Services (real image; real HA 2026.12.3, simulated WiZ, fan is a test entity; mock Google: all "passed with a test service")
- HA: R-033 to R-035, R-119, R-120, R-122 to R-124, R-127 to R-129, R-205. On, off, status, outside change, device stopped, HA stopped, hung, restarted, wrong token.
- By script, once: after 6 min idle 40 of 40 answers right (D-065); HA at 0.3 CPU with 6 busy loops: live device never called silent (20 of 20), stopped plug 4 of 4, list at most 1.6 s;
  HA killed during a turn: "not responding" though the plug had switched; token revoked while running: sign-in failed (`trial-1.log`, `trial-2.log`).
- Google: R-029 to R-032, R-042, R-043, R-045, R-113, R-115, R-126, R-128, R-130, R-131 (part), R-133. Also R-135, R-138, R-144, R-145, R-147, R-148; without Docker R-007, R-010, R-011.
## Not tested
Real Google, WiZ or ProBook; speech chain and models (volume empty); R-131 missing fields and 5,000-character title in the container; HA update; memory under load.
## Doubt
- A loss the server cannot see (no reset) leaves a question answerable by its id in the same session until it expires (60 s). Contract section 6 allows it and the page removes the buttons. Recommend: keep.
