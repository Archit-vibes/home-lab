# fix2-web (wave 1): page side of TF-04 to TF-07 and BS-34

**Result:** all five fixed, passed with a test service in installed Edge. The full check is green (commit 9001ce3,
after merging main with the new contract section 8).

| Bug | Fix | Seen failing first |
| --- | --- | --- |
| TF-05 | A newly sent entry scrolls the reply list to its end; replies to older inputs move nothing. | browser |
| TF-06 | Room for numbers up to 999 in the reply list. | browser |
| TF-07 | The list may shrink to 4rem (was 8rem) and has a smaller margin. | browser, 667x375 and 750x342 among others |
| BS-34 | 1013 and 1011 wait 10 s. 1013: "Jarvis is busy...", Notes too. 1011: "Can't reach Jarvis. Reconnecting...". | vitest |
| TF-04 | A hidden question returns if the connection is lost before the input's reply, unless expired or locked. | vitest |

**Files:** [socket.ts](../../../web/src/api/socket.ts), [conversation.ts](../../../web/src/panels/command/conversation.ts),
[CommandView.tsx](../../../web/src/panels/command/CommandView.tsx), [watch.ts](../../../web/src/screens/notes/watch.ts),
[styles.css](../../../web/src/styles.css). New tests: [test_fix2_web.py](../../../tests/browser/test_fix2_web.py),
`*.fix2.test.ts` beside socket, conversation and watch. No existing test changed.

## Commands run
- `scripts/check.py --browser` (main checkout's Python): all passed: lint, format, mypy, web lint, types, build;
  pytest 1041 passed, 0 failed; web tests 123 passed, 0 failed; browser 131 passed, 0 failed.
- Screenshots viewed at 750x342, 390x450 (short screens) and 1366x768 (numbers).

## Question (answered)
The first version said "busy" on 1011 too, which failed `test_unusable_database` (both sizes: browser 131 passed, 2
failed). I wrongly called that file a build-team test: it is a quality-team test (097b0b5, test-functional) and was not
changed. The contract now keeps "Can't reach Jarvis" for 1011; my duplicate 1011 browser test is removed.

## Choices
- The contract does not name the Notes screen; BS-34 says it showed nothing wrong, so it now says busy, replacing the list.
- A question first received while a newer input was already waiting was never shown, so it is not brought back.

## Not tested
Safari, a real phone, the on-screen keyboard, enlarged text, Docker image. BS-34 with a real 1013 close (fake socket
only). TF-04 end to end with the core worker's change and a real dropped connection (fake socket only). Short screens
with a long question, which scrolls inside the list, or screens under 342 px high.
