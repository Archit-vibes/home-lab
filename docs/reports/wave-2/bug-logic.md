# bug-logic: retest of wave 2 fix round 1 (f2ab731)

Task: retest BL-47 and BL-48, attack D-068/D-069, judge the three "seen, not fixed" items. Fake speech models and mock Google (test service).
**Result:** BL-47 closed, BL-48 closed. One new medium finding (F1). No case found where a yes ran a question whose id the page was not showing.

## Retest
- BL-47: old steps (older spoken add, older non-question, late clip of a dropped socket) pass: the newer question stays and runs.
- BL-48: London gap refused 3 of 3, nothing saved; the repeated October hour gives 1 event; the skip check matches tzdata for every zone at 15 min steps through 2027.

## D-068 / D-069
- Fuzz of real `conversation.ts`, `socket.ts`, `mic.ts` against the real server, both directions held and released, drops, rejected, empty and cancelled clips: several hundred random runs, no unshown run, no lost or stale question at rest.
- Two windows, two sessions, HTTP with WebSocket, expiry: as designed (a stale typed yes in window A also drops window B's question).

## F1, medium (reproduced, real Edge, built page): Yes/No sit under a different question
- `web/src/panels/command/conversation.ts:218` (`endClip`): a recording is newest from `clip.end` (D-068), but its entry stays where recording began.
- Repro (`logs/w2r1-bug-logic/browser_order.py`): tap Talk; type "plan dentist on friday at 5 pm" while recording; stop with "Jarvis, plan lunch on saturday at 1 pm".
- Happens: list is lunch question, then dentist question, then Yes/No. Yes ran **lunch**. Should: the buttons' question is the last one listed.
- Fix: in `endClip`, move that entry to the end of `entries`. Needs typing (or a tap) while recording, so not common.

## Seen, not fixed
- (a) Commands out of order: real, low, leave. `core/pipeline.py:311` (match in a thread). Under 16 busy processes: a 1900-character command followed at once by a short one swapped 3 of 60; two short ones 0 of 100; unloaded 0. Needs two sends within milliseconds, which a person typing can't do. Fix if wanted: run each session's matches in input order.
- (b) Older clip switches personality: real, low. `core/pipeline.py:295`. Clip "Yuki, what time is it" still transcribing, then typed "Jarvis, ..." (or `PUT /personalities/active`): Yuki is active afterwards. Fix: switch only if `number == self._latest[session.id]`.
- (c) Early refusal resets the client: not a bug for the product (Linux). `core/middleware.py:61`. Windows server: Edge got "Failed to fetch" for 4 of 15 (1 MB) and 15 of 15 (2 MB). Linux container: Edge got the 503 for 30 of 30. A script client still sending 5 MB to the container got broken pipe or reset (20 of 20), which the page never sends as a photo. No fix.

## Commands
`fuzz.mjs`, `rig.py`, `two.py`, `p1_order.py`, `p4_cal.py`, `bl48.py`, `order.py`, `name.py`, `refuse.py`, `browser_refuse.py` in `logs/w2r1-bug-logic/`; containers removed, lock released. No test suites run (brief).
## Not tested
Real speech models, a real microphone, iPhone or Safari, ProBook, real Google, a proxy in front of the server, the body-timeout refusal (same code path as busy).
