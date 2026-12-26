# Wave 1 fix round 1: fix1-logic (build-agent-a), from main 5fdb9a5

Result: BL-33, BL-34 (HTTP and history), BL-35, BL-36, BL-37, AC-16 fixed. Passed with a test service (fake clock, test skill).

## What changed
- BL-33: `core/history.py` never raises; logs `history_failed` (action, status, type only). Covers events too.
- BL-34: `/api/command` answers 400 `bad_request` to a lone surrogate; history and replies store or send U+FFFD.
- BL-35: `core/pipeline.py` rechecks the day and time as matched on yes (tap, typed, spoken), whatever the question put in the args.
- BL-36 (D-053): phrases with `{text}` or `{event}` run only with exact fixed words; near misses are suggested.
- BL-37 (D-055): `5th March`, `March 5th`, `12 noon`, `5.30 pm` (also `11.05am`); `next friday` is refused with a question. A wrong ending (`5st`) is refused.
- AC-16 (D-054): in `{text}` and `{event}` only, marks with a space on both sides are kept, on both sides.
  Other placeholders still lose them, so `turn - desk light - on` finds the light.

## Existing tests changed
- `test_daytime_gaps.py`, `test_matcher.py`: `12 noon` and `5th March` leave the refused lists (D-055).
- `test_matcher.py`: `note - buy milk` now keeps `- buy milk` (D-054).
- `test_matcher.py`: `pln dentist on monday at 9 am` moved from "runs" to "only suggests" (D-053).

## Runs
- Fail before: the new `tests/core/test_fix1_logic.py` (57 tests) against the unfixed `core/`: 39 failed, 18 passed (the 18 are controls). With the fix: 57 passed.
- `pytest tests -m "not models and not docker"` with browser tests (after `npm ci` in `web/`): 1005 passed, 12 failed.
- All 12 also fail with my `core/` files put back to 5fdb9a5, so they are not from this change:
  `test_notes_gaps` read_count 0 (BL-38); `test_restart` abandoned transaction (BL-39); three WebSocket tests in
  `test_connections.py` (lone-surrogate id twice, TI-04 escaped text); 7 browser tests (`test_too_long_input` 4, `test_reply_and_box_stay_in_view` 3).
- ruff check, ruff format --check, mypy: clean.

## Contract lines wanted (`docs/contracts.md`; not edited)
- s6 Normalising: replace "Punctuation between fixed words and free text is not part of the text." with "Punctuation attached to a fixed word is not part of free text (`{text}`, `{event}`); marks with a space on both sides are."
- s6 Matcher, after "of a phrase with placeholders.": "Every fixed word of a phrase with `{text}` or `{event}` must be exact; otherwise it is only suggested (D-053)."
- s6 Day and time: add `5th March`, `March 5th`, `12 noon`, `5.30 pm`; add "`next friday` is refused with a question (D-055)."
- s6 Confirmation: "On yes the matched day and time are checked again; a past one is refused (status `error`) and nothing runs."
- s6 Pipeline: "A failed history write is logged and does not change the result."
- s7 `POST /api/command`: "Text with a lone surrogate is 400 `bad_request`."

## Not tested
- WebSocket text or id with a lone surrogate (other worker). Until refused there, such a note ends as status `error`.
- Real speech output for the new forms or for standing marks; Linux, Docker.
- A real locked database (the history failure is injected); a time-only phrase has no date, so nothing is rechecked.
