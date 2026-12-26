# Wave 1 quality: bug-logic retest of fix round 1 (main at e677e60)

Result: BL-31 to BL-40 closed (10 of 10, none reopened). 5 new low findings. Nothing critical, high or medium.
Scripts and output in `logs/fix1rt-logic/`: retest.py, retest2.py, probe.py, probe2.py (the earlier steps), attack.py, ws.py, rc.py, conv.test.ts.txt. Own servers on 8111 and 8112, temp data.

| ID | Verdict | Evidence (run here; fake clock and test skills where needed) |
| --- | --- | --- |
| BL-31 | closed | vitest, fake socket: late `ok` or `cancelled` from an older input keeps Yes/No; after Yes an older late question stays hidden. Edge case: BL-45. Browser not tested |
| BL-32 | closed | `note {name}` skill skipped; `note buy milk` saves |
| BL-33 | closed | DB write-locked: `launch rocket` 200 with the question, `turn lamp on` 200; `history_failed` logged. Name write under lock: BL-41 |
| BL-34 | closed | lone surrogate: REST 400; WebSocket text, id, confirm_id, mime give `bad_request`, socket stays open; skill reply, question and SkillError replaced |
| BL-35 | closed | `yes` after the time: "That time has already passed", nothing runs; also across midnight |
| BL-36 | closed | `write own books` and 6 similar only suggest; typo in any fixed word of a `{text}`/`{event}` phrase only suggests; `turn`/`launch` keep tolerance |
| BL-37 | closed | 5th March, March 5th, 12 noon, 5.30 pm work; 1st to 31st endings right, wrong endings refused; next Friday asks |
| BL-38 | closed | 0, -1, 101, "3", "x", null, true, 2.0 refused with a message; 1, 100, unset work |
| BL-39 | closed | original steps: no stuck transaction; 1500 rounds of single and double cancels: 0 errors, 0 half-written, not left in a transaction |
| BL-40 | closed | raising startup, shutdown, lifespan and included routers skipped; both-name skills: app starts; COMMIT, END, ROLLBACK, SAVEPOINT fail with no tables left; trigger, ALTER, FTS5 migrations still pass; folder `core` skipped |

Also reran the old BL-01 to BL-30 steps in retest.py and retest2.py: no regression seen. 268 tests passed (fix1 logic and runtime, matcher, daytime); 36 web tests passed (panels, notes).

## New findings (reproduced by running)
**BL-41, low, core/pipeline.py:~210 (`set_active`, not changed by the fixes).** Hold a write lock on jarvis.db over 5 s; ask `launch rocket`, then send `jarvis yes` (or any named command, even with the active name). Reply 500, nothing runs, and the pending question is already gone, so `yes` says there is nothing to confirm. Every spoken command has a name. Expected: a failed name write is logged and the command goes on.

**BL-42, low, core/skills/__init__.py:54.** A skill whose `check_config` raises `SystemExit`: the app does not start (contrived). Expected: skipped or "not set up", as for other exceptions and as at import.

**BL-43, low, core/commands.py:48 (new with the BL-32 fix).** Start with a skill phrase `remember {text}`; update the skill to param `event` and `remember {event}`; restart. The new phrase is not inserted (same words), the old row no longer validates: `remember milk` gives "didn't understand" for good. Expected: a row of the same skill that no longer validates does not block its replacement.

**BL-44, low, core/personalities/loader.py:108.** Fresh database, skill phrase `yuki report`: the skill loads and the Yuki personality is dropped. contracts section 10 allows this (only held names are protected); D-058 says a skill starting with an installed personality's name is skipped. Expected: decision and code agree.

**BL-45, low, web/src/panels/command/conversation.ts:78.** Send slow command A, then B which the server refuses with an `error` (too long, or busy); A's question then arrives: no Yes/No, although the server holds it (B never reached the pipeline). Shipped skills ask no slow questions.

## Suspected only
A voice clip result for an id not yet in `entries` is taken as the newest input, so a late older clip could clear a newer question (conversation.ts:79). The page sends no clips yet: recheck in wave 2.

## Not tested
Browser (scrolling replies, notes reload in a real page), Docker, Linux, ProBook, real models, clips with real audio, socket and connection caps (bug-security's area), `check.py --browser`, disk full.
