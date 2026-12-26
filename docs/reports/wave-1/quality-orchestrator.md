# Quality orchestrator, wave 1

Task: retest the wave 0 fixes and test wave 1 on `main`, product code at `179e4f0`.
Result: no critical or high bug open. Tests do **not** pass, so wave 1 cannot be tagged.
Workers: [bug-logic](bug-logic.md), [bug-security](bug-security.md), [test-unit](test-unit.md),
[test-integration](test-integration.md), [test-functional](test-functional.md), [accuracy](accuracy.md). List: [bugs.md](../../bugs.md).

## Findings
- Retest of 58 wave 0 rows: 39 closed by running them, 18 "contract fixed" (wave named per row), 1 still open (BS-04).
- Medium (7): BL-31 late reply removes Yes and No. BL-39 cancelled transaction loses every later save (no shipped code
  does it). BL-40 some skill folders still stop the app (R-008 passes its written cases only). BS-04 tiny audio file
  peaks near 1.8 GB (no caller until wave 2). BS-24 a skill folder named `core` stops the app for good. BS-25 no cap on
  connections or bodies (this machine only until wave 2). TF-01 box, Yes and No go below the screen.
- Low: 17, see bugs.md.
## Confirmed by me
Reproduced every open row except TF-03 (seen by test-functional only) and BS-32 (by reading). Merged: TU-01 into
BL-31; TI-01 into BL-39; TU-02 into BL-38; TU-03, TI-02, TI-03, BS-29 into BL-34. Closures rest on the finders' retests.
The auth stub was not reachable from LAN addresses (bug-security); other containers on this computer can reach it (BS-27).

## Final run (`scripts/check.py --docker`, at `1fbb4e2`; log `logs/w1q-orch/check.log`)
- Passed: image build, speech imports and audio, healthy, health and page, lint, format, mypy, web lint, types, build.
- **Failed:** pytest 861 passed, 7 failed (BL-38, BL-34, TI-04, BL-39); web tests 99 passed, 1 failed (BL-31).
- Browser suite (`python -m pytest -m browser`, separate): 109 passed, 7 failed (TF-01, TF-02).
- All 15 failures are left failing. BL-40, BS-04, BS-24, BS-25 have no test yet; their fixes need one.

## Doubts for the top orchestrator
| Item | Recommendation and reason | Undo |
| --- | --- | --- |
| BL-36: "write own books" saves a note | Exact fixed words for phrases that take free text; a wrong note is worse than asking again. Changes D-017's typo tolerance for these | Easy |
| AC-16: "note ... and then" loses "..." | Fix: keep marks that stand apart; Archit asked for text exactly as typed | Easy |
| BS-27: other local containers reach the unlocked app | Accept until the wave 2 unlock and record it | Easy |
| R-155 partial: first push predates the secrets script | Accept as excused; it cannot be redone, and later history scans pass | Easy |
| Notes screen keeps "Can't reach Jarvis." after the server is back; favicon 404 | Fix the first with the next web change; icons come with R-110 | Easy |
| Contracts section 13 lacks the `browser` pytest marker | Build orchestrator adds it | Easy |

## Not tested
iPhone and Safari; the ProBook; native Linux Docker; a second machine on the LAN or Tailscale; voice, face and speech
models on real input; Google, Home Assistant, WiZ (later waves); cron events; disk full; power loss; SIGTERM on Linux;
locked sessions (stub); parallel PIN (no code); backup and rollback (not built); an actual
out-of-memory kill; README on a clean machine; browser tests without Edge; test timings measured alone.
