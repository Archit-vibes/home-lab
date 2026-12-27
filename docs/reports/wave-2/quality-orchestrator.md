# Wave 2 quality pass (code `362a837`)

**Result:** not ready to close: 2 high open. 26 of 26 retests closed. New open: 2 high, 4 medium, 4 low. No critical.
Requirements: 103 wave 2 rows judged, 99 pass, 4 partial (R-044, R-046, R-047, R-086), 0 fail ([requirements.md](../../requirements.md)).
Workers: [logic](bug-logic.md), [security](bug-security.md), [unit](test-unit.md), [integration](test-integration.md), [functional](test-functional.md), [accuracy](accuracy.md). List: [bugs.md](../../bugs.md). Speech is synthetic (Piper).
## Open bugs, ranked
TF-10 is medium because it needs an already unlocked session, where typed commands work without any voice check.
| ID | Sev | What | Reproduced by me |
| --- | --- | --- | --- |
| BS-38 | high | One 2 MB photo, no session, ties up face unlock and the page's first request for minutes | decode time per scan, and code |
| AC-17 | high | "Yuki" is mostly not heard (20-22 of 52; 51 with the hint order changed). One-line fix | yes, real model |
| BL-47 | medium | A late older voice clip replaces the newer question; typed yes saves the older event | yes |
| TF-10 | medium | Another synthetic voice passes the voice check (finder ranked it high) | yes, 1 of 6 |
| TF-11 | medium | After a lost question, a further loss or full server is not shown | yes |
| AC-18 | medium | Calendar add by voice almost never matches (fails safe) | yes, 0 of 8 |
| TF-12, BL-48, AC-19, TU-04 | low | unshown question answerable; DST gap; lost model log lines; a flaky test | TF-12, BL-48 yes; rest by reading |
## Speech accuracy (69 clips x 4 voices, webm / mp4; skills recorded, not run)
No non-command ran and no wrong action changed anything. Wrong words **are** saved as notes ("note buy oat milk" gave
"by Oat Milk", reproduced): a limit of the `base` model on these voices, to be judged with a real voice before changing it.
Voice check at 0.75: own clips 267/276, 268/276; other voices accepted 22/828, 14/828.
| Voice | Jarvis /36 | Yuki /24 | Command right /46 | Saved free text exact | Non-commands quiet /15 |
| --- | --- | --- | --- | --- | --- |
| amy | 36/36 | 10/9 | 26/26 | 5 of 7 / 5 of 8 | 15/15 |
| joe | 36/36 | 2/4 | 14/15 | 2 of 2 / 1 of 1 | 15/15 |
| norman | 32/31 | 11/12 | 20/18 | 2 of 5 / 2 of 5 | 15/15 |
| ljspeech | 36/36 | 12/10 | 24/25 | 5 of 7 / 2 of 7 | 15/15 |
## Tests
`tests/integration` rewritten for D-064 and sign-in (148 passed 5 times; changes and reasons in
[test-integration.md](test-integration.md)); added 30 locked-route, 51 `docker` and unit/web gap tests. D-063: nothing weakened.
Final tree: pytest 1723 passed, 1 skipped; web 228; ruff, format, mypy, web lint and types pass. Browser 131, `models` 14.
## Needs Archit (nothing was asked)
- Real voice and face: set the two cutoffs (R-084, TF-10); test "Yuki", "add" and "note" in your own voice.
- Google client, HA token and devices, iPhone, ProBook; G-20, G-25; WiZ firmware risk (R-125). The laptop slept 09:34 to 11:20 during this pass. For unattended work, change the sleep setting yourself.
## Doubts (recommendation; all easy to undo)
- TF-10: keep 0.75 until measured with real voices (0.85 would split these synthetic three). TF-12: send the shown
  question's id with a typed yes. A loss the server cannot see leaves an id answerable for 60 s: keep.
## Process and not tested
- test-functional's containers ran outside the machine lock for a few minutes (about 08:28); timings then may be off.
- Wave 1 probe processes still run (`logs/w1q-security/load.py`, `hold2.py`; PIDs 8600, 20440). Left; recommend stopping.
- Not tested: real Google, WiZ, people, iPhone, Safari, ProBook, LAN, Tailscale, R-036 CPU and disk, clock change in a lock.

## Retest round 1 (`f2ab731`, wrapped up early at Archit's wish for lighter testing)
- Closed: BL-47, BL-48, AC-17, AC-18, AC-19, TF-10, TF-11, TF-12, TU-04. Reopened: **BS-38 (high)**, a length-0 segment
  gets past the scan limit (`core/images.py:54`; fix: refuse `length < 2`). What was not retested is on each row in [bugs.md](../../bugs.md).
- New: BL-52 medium (live plug sometimes "not responding"), BL-49 medium, BS-40 and TF-13 low. Known low, not chasing: BL-50, BL-51, BL-53.
- D-069: `harness.Socket.say` now sends the id of the question shown; no existing assertion changed. 4 new cases: a yes with no, a made-up
  or an older id runs nothing; a no needs no id. They failed (3 of 3 yes cases) with the server's check removed.
- Run once: pytest 1837 passed, 1 skipped; web 242 passed. No Docker, browser or models run for this; the top orchestrator's hand test passed 35 of 35.
- Requirements: 102 wave 2 pass, 1 partial (R-035).

