# Wave 2 build: unlock (w2-unlock)

**Task:** PIN, sessions, attempt locks, enrolment, face and speaker models, unlock and setup screens; the stub is gone.
**Result:** built and run. One integration test fails (quality team's file, see Questions). Branch `worktree-agent-a4f6bdfba6aa53a0d`.

**Files:** `core/auth/`, `core/middleware.py`, `core/config.py` (min <= max), `core/app.py` (2 lines: stub refusal call removed),
`web/src/screens/{unlock,setup}/`, `tests/auth/`, `tests/fakes/{app,faces}.py`, `tests/browser/site.py`, `tests/core/` (9 files the stub's
removal broke), `tests/integration/harness.py` (own commit c2443f9; 109 collected test names identical before and after).

**Run** (logs in `logs/w2-unlock/`)
- `check.py --browser`: ruff, format, mypy clean; pytest 1234 passed, 1 failed; web 147 passed, lint, types, build; browser 131 passed.
- Models, in the app image: 6 passed, 101 deselected (real YuNet, SFace, Resemblyzer; `tests/auth -k auth`, with a temporary
  uncommitted `core/voice/fetch.py`). SFace cosine: same person 0.751, other 0.170 (cutoff 0.363). Resemblyzer on **synthetic** Piper
  voices: same 0.862 and 0.947; others 0.472 to 0.719 (cutoff 0.75, the closest only 0.031 below).
- These show the flow works; they do **not** show that Jarvis recognises anyone.
- App image: health ok, set_pin, unlock, both enrolment starts, clear_lock; PIN not in the container log.
- Edge with fake camera and mic, **fake models**: PIN, face and voice set-up, Lock now, face unlock all worked.
- `check_secrets.py`: passed.

**Found and fixed:** Resemblyzer's weights did not load on the pinned torch; its file is now hash-checked, then loaded with `weights_only=False`.

**Bugs** (tests in `tests/auth/` unless said)
- BL-03 `test_enroll::test_voice_replaces_only_the_mics_it_heard`
- BS-01 `test_pin::test_parallel_tries_cannot_pass_the_limit`
- BS-03 `test_face::test_face_tries_lock_on_their_own_counter`, `::test_parallel_face_tries_cannot_pass_the_limit`
- BS-09 `test_enroll::test_starting_needs_a_session_and_the_pin`, `::test_it_belongs_to_the_session_that_started_it`, `test_pin::test_set_pin_creates_the_database_and_ends_every_session`
- BS-11 `test_pin::test_the_pin_is_stored_as_a_salted_scrypt_hash_only`
- BS-04 `test_face::test_more_than_12_megapixels_is_refused_before_the_model_sees_it`
- BS-27 (retest) `tests/core/test_auth_stub::test_no_peer_gets_data_without_a_session` (TestClient, not a second container)
- AC-04 `test_sessions::test_status_says_the_configured_clip_length_and_reload_rule`
- Header-only body room: `test_bodies`. Min above max: `test_setup::test_a_minimum_above_its_maximum_is_refused`

**Not tested:** real people, faces from a real camera, real voices (R-082 to R-084); iPhone Safari or any real phone; HTTPS deployment
(Secure cookie only with the test client); blocked outbound network (R-149); ProBook; memory with all models; a second container (BS-27).

**Risks:** an open socket learns of Lock now at its next message or ping (within 25 s); nothing is sent to it in between. Anyone who reaches
the site can keep the PIN locked by guessing (the server command clears it).

**Questions / requests** (`logs/w2-unlock/request.md`)
- Failing: `test_connections::test_a_command_finishes_once_after_its_request_is_lost`: its `raw_request` sends no cookie. The raw half of
  `test_half_a_request_or_message_runs_nothing` now passes without testing anything. One-line cookie fix for the quality team.
- Other agents' tests that call the pipeline with `Session("local")` after HTTP posts need `tests.fakes.app.session_of(client)`.
- Licence rows for the test voices and photos (`decisions.md`), README lines for the three commands.
