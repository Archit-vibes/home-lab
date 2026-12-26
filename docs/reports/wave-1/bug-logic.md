# Wave 1 quality: logic, data, concurrency, errors (bug agent 1), main at 179e4f0

Result: all BL retests pass or are contract-only; 10 new findings (BL-31 medium, rest low). No critical or high.
Scripts and output: `logs/w1q-logic/` (`retest.py`, `retest2.py`, `secvar.py`, `wal_contract.py`, `probe.py`, `probe2.py`, `conv.test.ts`), plus `logs/w0q-repro/{sec,cfg,wal}.py` rerun. Own server on 8101, temp data.

## Job 1: retests (run here; fake clock and test skill where needed)
| ID | Verdict | Evidence |
| --- | --- | --- |
| BL-01 | closed | "not sure about that", "nope not that", "node is down", "not now": suggestion, nothing saved (two-word case: BL-36) |
| BL-06 | closed | slow question after a newer command or question: cancelled; 20 parallel "yes", and 20 taps + 20 typed: one run |
| BL-07, BL-17 | closed (hook; recheck wave 2 voice) | yes recorded before the question, same instant, or no time: re-asks; 0.4 and 0.99 s keep the question, 1.0 s runs |
| BL-08 | closed | real server: bad or no Origin gets 4403, locked gets 4401, nothing read |
| BL-09 | closed (fake speech; recheck wave 2) | 2 replies x 30 sentences on one socket: 0 mismatched frames |
| BL-10, BL-11, BL-16 | closed | halfway migrations leave no table or row; bad skill gives health 503, others run; user's "jot" wins over 2 restarts |
| BL-13, BL-14, BL-15, BL-19 | closed | "Jarvisnote", "Yukio" not names; "Jarvis,note", "note:milk" run; keys differ; exact runs |
| BL-18, BL-20, BL-23 | closed | today/next year/leap years incl. 2096 to 2104; db call, nested, child task inside a transaction raise; whole seconds |
| BL-24, BL-25, BL-26, BL-27 | closed | old cases and variants flagged; 200,000-char lines under 0.1 s; UTF-16/32, notes, ref names; cp1252 console prints |
| BL-28, BL-29, BL-30 | closed | bad values and origins refused, case and `:443` normalised; long, null and device paths give 404 (Windows only) |
| BL-02 | contract fixed (recheck wave 4 `deploy.sh`) | wal.py with the written procedure restores old schema and rows; without it still leaks |
| BL-03, BS-01 (= BL-12) | contract fixed (recheck wave 2 unlock, voice) | text in contracts section 7 |
| BL-04, BL-05 | contract fixed (recheck wave 2 google) | text in section 11 |
| BL-22 | contract fixed (recheck wave 2 dashboard backup) | text in section 2 |

## Job 2: new findings (all reproduced by running unless marked)
| ID | Sev | File:line | Steps; what happens; expected |
| --- | --- | --- | --- |
| BL-31 | medium | web/src/panels/command/conversation.ts:74 | Send A, then B; B's result asks a question; A's result arrives later (`confirm:null`): Yes/No vanish though the server still waits (vitest, fake socket). Also the BL-06 "cancelled" reply. Expected: only a reply to a newer input clears them |
| BL-32 | low | core/skills/loader.py:112 | Add a skill with "note {name}": it loads, and "note buy milk" only suggests from then on. Expected: skipped as a duplicate phrase |
| BL-33 | low | core/pipeline.py:311,343 | Hold a write lock on jarvis.db over 5 s; "launch rocket" (a confirm action): 500, question still pending; release, "yes": it runs, unseen. "turn lamp on": runs, reply 500, so a retry repeats it. Expected: no hidden question; a done action is not reported failed |
| BL-34 | low | core/pipeline.py:343 | POST /api/command `{"text":"what time is it \udc00"}` (lone surrogate): 500. Expected: replaced or 400 |
| BL-35 | low | core/pipeline.py:292 | 10:00:50 "plan x today at 10:01 am", "yes" at 10:01:10: runs with a past time (D-015). Expected: refused (core or calendar skill, wave 2) |
| BL-36 | low | core/matcher/scoring.py:37 | "write own books", "write town planning is hard", "wrote down the address" save a note ("books", "planning is hard"). Allowed by contracts section 6 (ratio >= 85); decide whether free-text phrases need exact words |
| BL-37 | low | core/matcher/daytime.py:55,76,95 | "on 5th march", "on march 5th", "12 noon", "5.30 pm", "next friday": refused. Contract lists fewer forms; speech-to-text writing them this way is suspected, not tested |
| BL-38 | low | skills/notes/handler.py:25 | `read_count: 0` says "You have no notes." with 3 saved; `"x"` or null fails at run time. Expected: refused or default |
| BL-39 | low | core/db/__init__.py:78-89 | Cancel a task while `BEGIN IMMEDIATE` runs: connection stays in a transaction; later inserts are invisible to other readers and every transaction fails. Only startup seeding uses it now; wave 2 PIN will. Whether a real request can be cancelled there: suspected |
| BL-40 | low | core/app.py:168, personalities/loader.py:95 | A skill whose router startup hook raises, or skills whose phrases start with "jarvis" and "yuki", stop the whole app. Expected: that skill skipped. Also a migration containing `COMMIT` leaves half its tables (retest2) |
D-052 behaviour not reported. Accepted as designed: "yes?" and "yes!!!" confirm; empty input cancels a question.

## Not tested
Linux, Docker, browser, ProBook, real models, clips beyond the stub, cron firing, matcher timing with user phrases of 3 placeholders, disk full. BL-12 parallel PIN has no code yet.
