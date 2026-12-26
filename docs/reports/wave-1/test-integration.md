# Wave 1 quality: parts together (test-integration)

**Task:** wave 1 parts together over real HTTP and WebSocket against a real server process, product code at 179e4f0.
**Result:** 109 tests added in `tests/integration/`; 104 pass, 5 fail on 4 bugs (1 medium, 3 low). They stay failing.

## Runs (Windows laptop, other agents running too)
- Final code, `pytest tests/integration`: 4 runs (three `-n 4`, one `-n 8`), each 104 passed, the same 5 failed; 38-76 s.
- ruff, format and mypy pass on my files. No server process was left after runs with failures.
- An earlier version failed twice at random ("disk I/O error"): the test read the database before a killed server was
  fully gone. Fixed in d22e5e1; the two tests affected then passed 48 of 48 runs under load.

## Covered
- Typed commands on both paths, 80 at once; slow handlers; two sockets; events every second.
- Skills folder: added, removed, put back, broken, failed migration. Personalities: switch, add, rename, remove.
- Confirmations on every path pair, 8 yeses at once, expiry, voiding, lost connection.
- Kill mid-command, mid-transaction, mid-question and under load; orderly stop. Integrity check passed, nothing ran twice.
- Resets, half requests, bad origin, host, frames and bodies, limits, no typed words in the log.
- `ctx.http` offline, slow, 401, redirect, bad data, cut halfway: passed with a test service (a local mock).
- The Dockerfile's uvicorn command (on 127.0.0.1). Other tests use `serve.py`: same app, own folders and port.

## Bugs
| ID | Severity | File:line | Repro; result; expected; test |
| --- | --- | --- | --- |
| TI-01 (= BL-39, now shown on a real server) | medium | core/db/\_\_init\_\_.py:78 | A skill cancels its own transaction as it begins (`asyncio.timeout`), then "note after" says "Noted."; kill or stop the server: the note is gone, as is all else written since. No shipped skill does this today. Expected: rolled back, later writes kept. `test_a_transaction_given_up_early_...` |
| TI-02 | low | core/ws.py:102 | WebSocket `id` of `"\ud83d"` (half an emoji): a command gets no answer (the note is saved); a bad message closes the socket with 1011. Expected: `bad_request`, socket open. The page's own ids (`c1`) never do this. 2 tests, `..._id_...` |
| TI-03 (= BL-34, TU-03) | low | core/history.py:16 | POST `/api/command` with `"note \ud83d"`: 500. Expected 400. `test_text_that_cannot_be_encoded_...` |
| TI-04 | low | core/ws.py:110 | 2,000 characters of emoji sent as JSON escapes: `too_large` on the WebSocket, accepted over HTTP. An escaped emoji takes 12 characters, not 6. Browsers send emoji unescaped, which passes. `test_escaped_text_...` |

## Seen, no test
- BL-33 agrees: with history writes made to fail, "note x" is saved but answered 500, so a retry would save it twice.
- An orderly stop waits for a running command without limit; Docker kills after 10 s by default (read, not run).
- Windows only: a reset before a connection is accepted ends the server's listener (seen; cause in asyncio suspected).

## Not tested
Google, Home Assistant, speech (later waves); Linux, Docker, SIGTERM (stops here go through `serve.py`), a real browser,
cron events, disk full, power loss (a killed process is not that), locked sessions (the auth stub lets everyone in).
