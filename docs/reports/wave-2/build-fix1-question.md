# Wave 2 fix round 1: question (BL-47, TF-11, TF-12; D-068, D-069)

**Result:** all three fixed. `scripts/check.py --browser`: every check passes except 7 integration tests that D-069 replaces (below). All with fake speech models (test service).

## What changed
- BL-47: `Pipeline.stamp` numbers a text, tap or refusal on arrival and a clip at `clip.end` (`core/ws.py`). An input never cancels or answers a question from a newer one; an older clip's own question answers "Cancelled"; an older yes/no gets "I hadn't asked yet". Rejected and empty clips still change nothing. The page also moves a clip to the newest place at `clip.end`.
- TF-12: `confirm_id` (optional) on `text` and `clip.start`. A typed or spoken yes without the pending id runs nothing and drops the question (new reply `NOT_SHOWN`); `no` needs none. `/api/confirm` unchanged; a bare HTTP yes never answered and still does not.
- Spoken yes uses the id at **clip.start**: that is what the speaker saw (buttons are hidden while recording), and it matches the rule that a yes counts only for a question older than the recording.
- "I hadn't asked yet" now repeats the question when the page was not showing it, since that reply brings the buttons back. The short-clip "tap or say more" reply is given only to a page showing the question.
- TF-11: connection text whenever the socket is not open; "ask again" returns after each reconnect until the next input.
- `docs/contracts.md` sections 6 and 8 updated.

## Quality tests D-069 replaces (`tests/integration/test_confirmations.py`, not edited)
All send a typed `yes` over a socket without `confirm_id` (`harness.Socket.say`):
- `test_a_question_can_be_answered_on_any_path_once`: yes-http text-websocket, yes-websocket text-websocket, yes-other websocket text-websocket, no-http text-websocket, no-other websocket text-websocket
- `test_a_question_is_cancelled_by_a_lost_connection`: cut, closed
Fix: the helper should send the id of the question it last received. With that patched in (`logs/w2f1-question-r1/shown_plugin.py`) all 148 integration tests pass.

## My assertions and doubles changed
- `tests/voice/test_clips.py` BL-07: the reply now ends with the question (D-069).
- Direct pipeline calls with a yes or `short_reply` now pass `shown` (test_pipeline, _gaps, fix1_logic, q2_questions); helpers `fakes/page.py`, `voice/socket.py` name the shown question as the page does; fake gateways accept the new arguments (test_ws, fix1_edge).

## Commands
- `scripts/check.py --browser`: ruff, format, mypy, web lint, types, build pass; web tests 242 passed; browser 141 passed; pytest 1734 passed, 7 failed (above), 1 skipped.
- New tests against the old product code: server 13 failed of 18, browser 8 failed of 10, web 10 failed. The rest cover behaviour that was already right.
- Loss and holding back of server messages: real page and server, Playwright socket routing (`tests/browser/test_fix3_question.py`).

## Seen, not fixed
- `test_commands_sent_quickly_keep_their_order[laptop]` failed once under full load (two notes saved out of order), then passed 12 of 12 and in the next full run. Likely older than this work: matching runs in a thread, so quick commands can finish out of order. No bug ID.
- An older clip that starts with a name still switches the personality after a newer typed input (D-068 speaks of questions only).

## Not tested
A spoken yes in a real browser (fake sockets and web unit tests only), real speech models, iPhone or Safari, Docker, ProBook. No questions.
