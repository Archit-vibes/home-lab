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

- Wave 2 pass at `362a837`, fix round 1 retested at `f2ab731`. Open: high BS-38 (reopened); medium BL-49, BL-52; low BS-40,
  TF-13 and three known low items: [bugs.md](../../bugs.md). No critical. The wave should not close with BS-38 open.
- Requirements: 102 wave 2 rows pass, 1 partial (R-035).
- Speech results are synthetic. Not tested: real Google, WiZ, people, iPhone, ProBook.
- Full report: [quality-orchestrator.md](quality-orchestrator.md).
