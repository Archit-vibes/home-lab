# fix2-web (wave 1): page side of TF-04 to TF-07 and BS-34

**Result:** all five fixed (commit 7f9950e), passed with a test service in installed Edge. **The full check fails on 2 old
browser tests** (`test_unusable_database`, both sizes) that expect the text BS-34 replaces. Needs your decision.

| Bug | Fix | Seen failing first |
| --- | --- | --- |
| TF-05 | A newly sent entry scrolls the reply list to its end; replies to older inputs move nothing. | browser |
| TF-06 | Room for numbers up to 999 in the reply list. | browser |
| TF-07 | The list may shrink to 4rem (was 8rem) and has a smaller margin. | browser, 667x375 and 750x342 among others |
| BS-34 | Close 1013 or 1011: 10 s wait, "Jarvis is busy. Trying again in 10 seconds."; Notes says "Jarvis is busy." | vitest |
| TF-04 | A hidden question returns if the connection is lost before the input's reply, unless expired or locked. | vitest |

**Files:** [socket.ts](../../../web/src/api/socket.ts), [conversation.ts](../../../web/src/panels/command/conversation.ts),
[CommandView.tsx](../../../web/src/panels/command/CommandView.tsx), [watch.ts](../../../web/src/screens/notes/watch.ts),
[styles.css](../../../web/src/styles.css). New tests: [test_fix2_web.py](../../../tests/browser/test_fix2_web.py),
`*.fix2.test.ts` beside socket, conversation and watch. No existing test changed.

## Commands run
- `scripts/check.py --browser` (main checkout's Python): lint, format, mypy, web lint, types and build passed;
  pytest 1041 passed, 0 failed; web tests 123 passed, 0 failed; browser 131 passed, **2 failed**.
- Screenshots viewed at 750x342, 390x450 (short screens) and 1366x768 (numbers).

## Question
[test_failures.py:76](../../../tests/browser/test_failures.py) expects "Can't reach Jarvis. Reconnecting..." with an
unusable database. The server closes that socket 1011 ([core/ws.py:311](../../../core/ws.py)), and contract section 8
says 1011 shows busy. The file is a build-team test but not one I own, so I left it.
- A (recommended): change that line to the busy text. My new test runs the same scenario with it and passes.
- B: keep "Can't reach Jarvis" for a server that cannot work: another close code, so core and contract change.
  It reads better ("busy" is not quite true for a broken database).

## Choices
- The contract does not name the Notes screen; BS-34 says it showed nothing wrong, so it now says busy, replacing the list.
- A question first received while a newer input was already waiting was never shown, so it is not brought back.

## Not tested
Safari, a real phone, the on-screen keyboard, enlarged text, Docker image. BS-34 with a real 1013 close (fake socket
only). TF-04 end to end with the core worker's change and a real dropped connection (fake socket only). Short screens
with a long question, which scrolls inside the list, or screens under 342 px high.
