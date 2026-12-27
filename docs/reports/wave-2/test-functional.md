# Wave 2 retest of fix round 1: test-functional
**Task:** retest TF-10, TF-11, TF-12 in Edge at phone (iPhone 13 emulation) and laptop size. Code: `f2ab731`.
**Result:** all three **closed**. One new low finding (F1). No product code or tracked test changed.
Scripts and logs: `logs/w2r1-func/` (`fake/`: own server, fake models, TCP proxy; `real/`: containers with real models and mock Google).
## Verdicts
- **TF-10 closed** (real speech and voice models, SYNTHETIC voices). My original case: `joe` enrolled on Setup, `norman` speaks. Laptop: 40 of 40 clips from
  5 other voices refused, no words shown (8 each: norman, ljspeech, kristin, john, cori). Phone: 16 of 16 (norman, ljspeech). Owner's own commands: 8 of 8 on each.
  Scores against 0.81: norman 0.665-0.777, the other four at most 0.680, joe 0.849-0.961 (his lowest is "Jarvis, yes"). A lone "Yes." (0.5 s) scored 0.600 and gets
  "too short", as designed. Phone and laptop used the same clips, and only joe was enrolled, so this does not test the build's closest pair (0.802).
- **TF-11 closed.** Four losses in a row, a full server refusing twice, then killed, then back; also in the real container (cut twice, restart). Whenever Send was off
  the page said why; "Ask again" came back after each reconnect and went with the next input.
- **TF-12 closed**, typed and spoken. Nothing ran when the question was never received, held back, delivered while recording, replaced unseen, or asked in another window.
  A yes to a shown question ran once. In the real container too, with a spoken yes from the browser's fake microphone.
## New finding
- **F1, low: after a yes whose reply is lost, the page says the question was dropped although the action ran.** Ask "launch the rocket", lose only server-to-page traffic, answer
  yes (tapped, typed or spoken), then cut. After reconnecting the status says "...the question was dropped. Ask again if you still want it", while the launch count is 1. The entry
  does say "This may or may not have run". Following the status would do it twice, for example a second calendar event (not tried there). Seen at both sizes. Cause:
  `web/src/panels/command/conversation.ts:134` counts a question hidden by its own answer as lost. Suggest: leave the notice out when the input that hid it was a yes or no.
## Runs
- Own server (passed with a test service): 50 new cases, 44 passed first; 6 failed on faults in my tests, passed once fixed. My 56 old TF-08/TF-09 cases: 56 passed (last pass: 6 failed).
- Real containers (mock Google): laptop 37 passed, 0 failed; phone 30 passed, 1 failed (next line).
- **Calendar add:** typed add with tapped, typed and spoken yes each saved one event, both sizes. **Spoken add** with spoken yes worked in 1 of 6 tries (laptop 1 of 3, phone 0 of 3):
  "add" was heard as "had" in 4 (left out by decision) and "Ed's whemming" in 1. Nothing wrong was saved. "note call the bank" was heard as "no call the bank", so not saved.
## Seen, not filed
- On a full server "Ask again" and an enabled Send flash briefly at each retry, because the server accepts and then closes.
- If a second recording starts before a silent first one is answered, its yes is refused as "not on your screen" and the question is dropped. Safe, and follows D-069.
## Not tested
Real people, iPhone or Safari, real Google, the ProBook, devices in the real run. The browser suite (left to the orchestrator). All my containers, volumes, network and image are removed.
