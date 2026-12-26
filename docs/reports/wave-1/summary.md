# Wave 1 summary

## Build

- Done and merged, not pushed: typed commands on a plain page (notes, time, date), skill loader, matcher, confirmations,
  personalities, HTTP and WebSocket, auth stub limited to this machine, and the wave 0 build findings.
  Details in [build-orchestrator.md](build-orchestrator.md).
- Checked on merged `main`: 597 pytest and 61 web tests, 0 failed; lint, types, web build; Docker image built and healthy;
  secrets check passed on all history; notes typed and read back in a browser against the container.
- Face models are now YuNet and SFace (D-051); contract and dependencies are ready, no face code yet.
- Open: BS-07 wording against R-108, and R-193 and R-206 still naming InsightFace.
- Not tested: iPhone, ProBook, native Linux Docker, voice and face models, README on a clean machine.

Fix round 1:

- 24 rows fixed and marked "needs retest"; only BS-27 stays open (D-056). Contracts updated.
- Merged `main`: 1041 pytest, 107 web and 120 browser tests, 0 failed; Docker image built and healthy.
- TF-03 is a workaround (Windows without Docker): selector loop in the README command; cause not proven.
- For a decision: skill-skipping name rule, wider `.gitignore`, assumed memory for models. See the build report.
- Not tested: iPhone, ProBook, native Linux, real models beside the new limits.

## Quality

- No critical or high bug open. 7 medium (BL-31, BL-39, BL-40, BS-04, BS-24, BS-25, TF-01) and 17 low: [bugs.md](../../bugs.md).
- Wave 0 retest: 39 closed, 18 contract fixed (code to recheck later), BS-04 still open.
- Requirements: wave 1 has 22 pass and 1 partial (R-015); wave 0 all pass but R-155 partial.
- Tests fail: pytest 861 passed, 7 failed; web 99 passed, 1 failed; browser 109 passed, 7 failed. Docker image builds
  and is healthy.
- Tags: wave 0 can be tagged once R-155 is accepted as excused. Wave 1 cannot, until the failing tests are fixed.
- Not tested: iPhone, ProBook, native Linux Docker, LAN and Tailscale, speech and face models, outside services, cron
  events, README on a clean machine. Full list and doubts: [quality-orchestrator.md](quality-orchestrator.md).
