# Wave 2: build orchestrator
**Task:** unlock, voice, Google, smart home and dashboard with five build agents. **Result:** all merged into `main`, not pushed.
**Merged:** preparation `7a256b9`, unlock `eeb3840`, dashboard `71e56a8`, smart home `fe9f3c3`, voice `547542c` (before
Google's calendar add, as TF-08 asked), Google `398eadb`, device status fixes `f652693` and `08c1c2d` (D-065).
**Reviewed:** every diff. Changed by me at merge: one calendar test file (yes by the question's id), one smart home test,
services list in `test_deploy_files.py`, joined `compose.test.yaml`, blanked `JARVIS_GOOGLE_BASE_URL` in `compose.yaml`.

## Final run on `main` (`84f8afb`)
- `check.py --docker --browser`: ruff, format, mypy, web lint, types and build pass; image built, healthy, removed;
  pytest **1611 passed, 8 failed, 1 skipped**; web 217 passed; browser 131 passed. `models` tests: 14 passed (synthetic
  voices, licensed face images). `check_secrets.py --all`: passed.
## The running containers (`compose.yaml` + `compose.test.yaml`, HTTP and WebSocket, not a browser)
- PIN set by the terminal command, unlock, wrong PIN refused, 401 before unlock and after lock; typed and spoken note
  (synthetic); calendar add refused, then added and read back (mock Google); unread mail (mock); real HA 2026.12.3 with
  simulated WiZ plug: on, status, devices list, off, spoken on; server status; backup by hand. No PIN, token or note words
  in the log, no error lines.
- Found there, missed by all tests: a reachable, unchanged plug was always "not responding". Fixed twice (D-065).
- Synthetic "note buy oat milk" was saved as "by Oat Milk".
- Laptop only: jarvis 484 MiB at start, 835 MiB after use (limit 3 GiB); HA 388-439 MiB (limit 1 GiB). Models load at
  start; no face photo was processed in this run. End of clip to first audio, short reply, 7 synthetic clips: median
  0.87 s, max 0.96 s. Says nothing about the ProBook or the 1.5 s target.

## Bugs
`bugs.md` Status only: 26 rows "awaiting retest", BL-46, TF-08, TF-09, BS-36, BS-37 among them.

## `tests/integration/` failures: no product bug found; quality to update (not edited)
- `test_confirmations.py::test_a_question_can_be_answered_on_any_path_once`, 6 cases (bare yes or no over HTTP, or on a
  path other than the asking one): now runs nothing and says so (D-064).
- `test_confirmations.py::test_a_question_survives_a_lost_connection`: D-064 cancels it, so `/api/confirm` gives 404.
- `test_connections.py::test_a_command_finishes_once_after_its_request_is_lost`: `raw_request` sends no session cookie
  (401). A copy that adds the cookie passes. The raw half of `..half_a_request..` now passes without testing anything.
- Sometimes a ninth (`..many_lost_connections..`, once `..foreign_origin..`): the socket the failing test above never
  closes is collected during a later test, and warnings are errors (traced to its line 86). Goes with the fix above.

## Not tested
Real Google account, real WiZ, real people's face and voice, iPhone or Safari, ProBook, a loaded HA, R-149 with the
network blocked, the setup guides by hand. No browser was driven by me against the container (browser tests: own server).

## Doubts and needs (recommendation)
- Resemblyzer cutoff 0.75: the closest other synthetic voice scored 0.719. Set it with real people before trusting it.
- R-125: no released HA signs commands for newer WiZ firmware. Check a plug's behaviour before buying several.
- Anyone who reaches the site can keep the PIN locked by guessing (keep: localhost and tailnet only).
- BS-36: at 10 kB/s the third long audio frame is still lost; text stays (accept).
- Piper `amy` voice licence unconfirmed; `piper-tts` is GPL-3.0 (personal use; decide before redistributing the image).
- `stats.interval_seconds` is read by nothing (remove later).
- Needs Archit: Google client (`docs/google-setup.md`), HA token and devices, his face and voice enrolment, iPhone.
