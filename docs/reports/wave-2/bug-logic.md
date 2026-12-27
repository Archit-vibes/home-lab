# Wave 2 quality: bug-logic (logic, data, concurrency, errors) at 362a837

Task: retest 8 bug rows; test plan part and attacks on D-064, calendar, sessions, restart, races, backup.
All runs: fake speech models, mock Google (test service), this laptop. No Docker.
## Retest
Closed: BL-03, BL-04, BL-05, BL-07, BL-09 (415 audio frames, 0 mispaired), BL-17, BL-22, BL-46. Reopened: none.
## Findings (both reproduced)
**F1, medium. An older voice clip, transcribed after a newer input, replaces or cancels the newer question.**
- `core/pipeline.py:240,249-251` numbers a voice input when transcription ends, not when it was given (`core/voice/gateway.py:79`).
- Repro (`logs/w2q-logic/p1_order.py`): on one socket send a clip "add lunch ...", then type "add dentist ..." before the
  clip's result. The dentist question arrives, then the lunch question replaces it on the server.
- What happens: tap Yes on dentist says "That question has expired."; then typed "yes" adds **lunch**. The page keeps
  showing the dentist buttons (`logs/w2q-logic/page.mjs`, real `conversation.ts`); the lunch question is only reply text.
- Same cause: an older non-question clip ("what time is it") cancels the newer question; a late clip from a dropped
  socket cancels the question asked on the new socket.
- Should: a newer input voids an older command's question (contracts section 6); an older input cancels nothing newer.
- Fix: take an order number at `clip.end` (`core/ws.py:217`) and pass it in; a stale voice input neither pops nor sets
  the question (its own question answers "Cancelled"). A rejected or empty clip must still leave the question alone.
- Window is the transcription time (laptop median under 1 s; ProBook not measured, likely longer).

**F2, low (only with a DST time zone; default Asia/Kolkata is safe). A time in the spring-forward gap is saved an hour
later than said, and every repeat adds another copy.** `integrations/google/events.py:175`, `skills/calendar/handler.py:93`.
- Repro (`p4_cal.py`): timezone Europe/London, "add night train on 28 march at 1:30 am", yes, three times: 3 events,
  each reply says 1:30 AM (the instant is 2:30 BST).
- Fix: refuse a local time that does not exist (round trip through UTC changes it), before asking.
## Commands and results
- `pytest tests/core tests/voice tests/google tests/dashboard skills -n 4` (not models, docker, browser): 1169 passed,
  0 failed, 1 skipped (`logs/w2q-logic/pytest.log`).
- `p2_retest.py`, `p3_seed.py`: rows above. `p4_cal.py`: two sessions yes at once: 1 event; 500, HTML, half, dropped,
  empty and 403 replies then retry: 1 event each; yes after the time passed: refused.
- `p5_drop.py` (real server, port 8111, proxy 8112): reset, half-open (bare yes on new socket refused; by id 404 after
  45 s), drop during transcription, restart with a question, kill during the insert then retry: as designed.
- `p6_backup.py`: 5 backups under 4 writers (2654 writes, 0 failed): integrity ok, no sessions; restore works, old
  cookie 401. Editor: 8 equal adds gave 1; patch and delete races left nothing behind.
- Seen, by design, for the record: a yes held in a stalled link and delivered within 60 s still runs.
## Not tested (questions: none)
Docker, real Google, real Home Assistant (device and status races), real speech models, browser UI, skill events (no
shipped skill has one), disk full, clock jumps on the real clock, graceful stop on Linux.
