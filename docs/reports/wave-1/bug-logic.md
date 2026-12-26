# Wave 1 quality: bug-logic retest of fix round 2 (tag wave-1, worktree q-fix2-retest)

Result: BL-41 to BL-45 closed (5 of 5, none reopened; TF-04 closed, server and page). 2 new low findings. Nothing critical, high or medium.
Scripts and output in `logs/fix2rt-logic/`: retest.py, srv.py, page.py with proxy.py, variants.py, and their .txt files. Own servers on 8111, 8115, 8116, temp data.

| ID | Verdict | Evidence (run here; fake clock and test skills where needed) |
| --- | --- | --- |
| BL-41 | closed | DB write-locked: `jarvis yes`, `yuki yes`, `jarvis no`, name plus command, name alone: all 200, right action and personality |
| BL-42 | closed | `check_config` raising `SystemExit`, `sys.exit`, `exit()`, `RuntimeError`: app starts, skill says not set up, others work (a bare `BaseException` still stops it: contrived, not counted) |
| BL-43 | closed | placeholder and action renames: `remember milk` runs after 3 restarts; a disabled phrase stays off; a user-edited row is kept. Deleted phrase: see N1 |
| BL-44 | closed | fresh and established database: skill starting `yuki` or `jarvis` is skipped, both personalities stay; `Note` or mishearing `read` behave as D-060 says |
| BL-45 / TF-04 | closed | real server: every refused text or tap over WebSocket (also from a second connection) and HTTP 400/413/busy drops the question and voids a slow one; refused clip, unknown confirm id, junk keep it; 60 rounds of burst order and triple `yes`: 0 wrong. Edge page: no buttons, typed `yes` runs nothing |

Really dropped connection (Edge, real server, TCP proxy that blackholes and cuts): a lost `No`, a lost reply to `No`, `Yes` or a refused input, and a half-open link (noticed after 40 s) all behaved as contracts section 8 says. A second tap on a question already answered gets "expired" and nothing runs twice.

## New findings (reproduced by running)
**N1, low now (medium once phrases can be deleted in the page), core/commands.py:15 and 51. Older than round 2 (read in the diff).**
Steps: skill has `remember {text}`; set that row `deleted=1`; update the skill to `remember {event}` (or rename the action); restart.
Happens: a new enabled row is inserted and `remember milk` runs again. Should: a deleted built-in stays deleted (D-013). Disabled rows are handled right.
Variation: disable the phrase while on the new version, then roll the skill back: the old enabled row answers again.
Fix idea: in `seed`, also look at deleted rows of the same skill with the same fixed words and keep the new row deleted or off.

**N2, low, web/src/panels/command/conversation.ts:69 (`showHidden`, new with round 2).**
Steps: ask `launch the rocket`; send `land the capsule` (also asks); the reply is lost with the connection.
Happens: Yes and No for the launch question show under the `land` entry, while the server holds the land question. Tapping is harmless ("That question has expired"), but typing `yes` answers the other one: "Landed.", whose question was never shown.
Should: buttons and a typed `yes` mean the same question, or the buttons say which question they answer. The typed `yes` part is older and inherent in a lost reply.
Fix idea: keep the restore, and show the question's text with the buttons.

## Suspected only
A clip result for an unknown id still counts as the newest input (contracts section 8 notes it for wave 2). The page sends no clips yet.

## Tests run
pytest `tests/core tests/integration -n 4`: 929 passed. vitest: 123 passed. Browser fix1, fix2 and confirm tests (Edge): 41 passed. All with test skills; no real services.

## Not tested
Docker, Linux, ProBook, real models and audio, phone hardware, a real Wi-Fi drop (only the proxy), send deadline and connection caps (bug-security's area).
