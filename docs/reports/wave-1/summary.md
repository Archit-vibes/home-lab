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

Fix round 2:

- BL-41 to BL-45, BS-33 to BS-35 and TF-04 to TF-07 fixed and merged, not pushed; they need retest.
- Merged `main`: 1133 pytest, 123 web and 131 browser tests, 0 failed; Docker image built and healthy; the send limit
  also seen working on the Linux container.
- For a decision: D-059 against R-062, and "busy" only on close 1013. See the build report.
- Correction to round 1: one quality test was changed (`test_daytime_gaps.py`, D-055).
- Not tested: iPhone, ProBook, native Linux, Tailscale, a real slow phone.

## Quality

- Fix round 1 retested: all 23 rows marked for retest are closed. New: 1 medium (TF-05) and 10 low, being fixed in round 2.
  No critical or high bug open. BS-27 stays open (D-056): [bugs.md](../../bugs.md).
- Requirements: every wave 0 and wave 1 requirement passes, except R-155, excused by D-057. None waits on round 2.
- Tests at `e677e60`: 1041 pytest, 107 web, 120 browser, 0 failed. The Python suite went from about 70 s to 60 s at `-n 8`.
- Tags: nothing in the requirements blocks wave 0 or wave 1; round 2 is still to be retested.
- Not tested: round 2, Docker in the last step, iPhone, ProBook, native Linux, LAN and Tailscale, speech and face models,
  outside services, cron events, README on a clean machine. Full list: [quality-orchestrator.md](quality-orchestrator.md).
