# Wave 2 summary

## Build

- Done and merged, not pushed: PIN and face unlock with enrolment, spoken commands and replies with a voice check, calendar
  and mail, WiZ devices through Home Assistant, command editor, history, server figures, daily backup, installable page.
  Details in [build-orchestrator.md](build-orchestrator.md).
- Merged `main`: pytest 1611 passed, **8 failed**, 1 skipped; web 217 and browser 131 passed; `models` tests 14 passed;
  Docker image built and healthy; secrets check passed on all history.
- The 8 failures are integration tests that expect the old yes rule (7, D-064) or send no session cookie (1).
- Passed with test services only: Google (mock), WiZ (simulated, real Home Assistant), speech (synthetic).
- Laptop only: jarvis 835 MiB of 3 GiB after use, Home Assistant up to 439 MiB of 1 GiB; end of clip to first audio
  0.87 s median, short synthetic command.
- 26 bug rows await retest. New decision: D-065.
- Not tested: real Google, real WiZ, real face and voice, iPhone, ProBook.
- Needs Archit: Google client, Home Assistant token, his face and voice, a WiZ plug (firmware risk R-125).

## Quality

- Code `362a837`: 26 of 26 retests closed. Open: high BS-38 (a photo stalls face unlock), AC-17 ("Yuki" mostly not
  heard); 4 medium, 4 low; no critical: [bugs.md](../../bugs.md). The wave should not close with the two high open.
- Requirements: 103 wave 2 rows, 99 pass, 4 partial (R-044, R-046, R-047, R-086), 0 fail.
- Integration tests updated for D-064; final tree: pytest 1723 passed, 1 skipped; web 228 passed.
- Speech results are synthetic. Not tested: real Google, WiZ, people, iPhone, ProBook.
- Full report: [quality-orchestrator.md](quality-orchestrator.md).
