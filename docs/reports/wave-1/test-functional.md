# test-functional (wave 1): retest of fix round 2

**Task:** retest TF-04 (= BL-45), TF-05, TF-06, TF-07 at tag wave-1, and try to break what round 2 changed.
**Result:** all four closed. Two new bugs from round 2: TF-08 (medium) and TF-09 (low).
Passed with a test service: real app, built page and README server flags, test skills, installed Edge. Phone (touch) and laptop 1366x768.

| Row | Verdict | Evidence |
| --- | --- | --- |
| TF-04, BL-45 | closed | Question open, then 2,001, 13,100 or 200,000 characters, or "Jarvis is busy" on a text or a tap: Yes and No go, and typed `yes` or `no` gets "There is nothing to confirm.", 0 launches. Same with `yes` sent right behind, and with a question still on its way. Over 1 MiB the connection closes, the buttons return and the server does still hold the question. |
| TF-05 | closed | Scrolled up by swipe or wheel, then a question, Yes, or a refused text: the reply is fully in view, at all five sizes. |
| TF-06 | closed | Numbers whole at 12 and 107 entries (screenshots viewed; not tried past 108). |
| TF-07 | closed | 844x390, 667x375, 750x342: newest reply, Yes, No and the box all on screen, also after turning the phone. |
## New bugs
- **TF-08, medium, new with round 2** (`web/src/panels/command/conversation.ts:71`, `CommandView.tsx:43`). After a lost connection Yes and No
  come back under a different command, without saying what they ask. Repro: `launch the rocket`; send `land the capsule`; cut the connection
  before it arrives; let it reconnect. The page shows "land the capsule / The connection was lost...", then Yes and No. Tap Yes: "Launched.".
  At 667x375 the launch question is out of sight; upright it is one entry higher. A long unsent note hides it at 844x390 too.
  If only the reply was lost, the buttons are for the dead launch question (tap: "That question has expired."), but typed `yes` runs the
  landing, whose question was never shown. Suggest: show the question's own text beside the returned buttons.
  Shots: `test_buttons_under_what-land-the-capsule-667-375-iphone-*`.
- **TF-09, low, new with round 2** (`web/src/screens/notes/watch.ts:27`). Server full: opening Notes shows the notes, and about 10 s later, at
  the next try, "Jarvis is busy." replaces them, although they can still be read. Needs all 64 places taken. Suggest: keep a list already shown.
## Held up
- 90 real drops (input lost, reply lost, server killed and restarted; 5 inputs, 3 answers, 2 sizes): nothing ran twice, no buttons left after an
  answer. A dead question's buttons can show until its minute ends; a tap says it has expired. Silent network: noticed after 50 s.
- Scrolling: four late replies at once (three of 5,400 characters) move nothing for a reader; Notes and back, and turning, keep the end in view.
- Server full (`sockets: 1`): busy message, Send off, typed text kept, connected 7 s after a place came free.
- For wave 2 (no shipped skill asks yet): a question over two lines on a sideways phone, or about 1,900 characters anywhere, shows only its end
  above Yes and No; the start needs scrolling. At 568x320 the box is cut by 8 px.
- After a reload the buttons are gone but typed `yes` still runs the question (older than round 2).
## Commands run
- `python -m pytest -m browser`: 131 passed, 0 failed (137 s).
- `logs/fix2rt-func/probe_a.py`: 52 passed, 3 failed (all 568x320, above), 23 skipped (size and view pairs that do not apply).
- `probe_b.py`, `probe_c.py` and part of `probe_a.py` again: 124 passed, 0 failed; 2 of those are an empty placeholder and prove nothing.
  This was a rerun: my proxy first cut idle connections after 5 s. All 90 drops gave the same results in both runs.
- Two earlier `probe_a.py` runs failed on my own harness (unclosed log, invalid test skill). Logs, `seen*.jsonl`, `shots/`: `logs/fix2rt-func/`.

## Not tested
Safari, a real iPhone, the on-screen keyboard, enlarged text, Linux, Docker image, a wrong phone clock, an input that reaches the server after
the page gave up on it. No test added, nothing committed.
