# Wave 0 summary

## Build

- Chain test: worked ([chain-test.md](chain-test.md)); workers must read `CLAUDE.md` themselves.
- Done and merged (not pushed when written; pushed since, see the push log in status.md): [contracts](../../contracts.md), a runnable skeleton with the secrets check, and
  [research](../../research/wave-0.md). Details in [build-orchestrator.md](build-orchestrator.md).
- Checked on merged `main`: 104 pytest and 6 web tests, 0 failed; lint, types, web build; Docker image built,
  health and page 200; secrets check passed on all history.
- Open: D-035 (InsightFace licence; recommend YuNet + SFace), G-25 (Google Personal mode), R-125 (WiZ firmware risk).
- Not tested: models, Google, Home Assistant, real devices. `h.text` was not in the folder during this run.

## Quality

- Requirements R-001 to R-206 written; 29 need Archit, their devices, other people or a real service.
- Pass on `882922c`: R-001, R-154 pass; R-155, R-156, R-201, R-202 partial. Details in [quality-orchestrator.md](quality-orchestrator.md).
- [bugs.md](../../bugs.md): 58 findings, 0 critical, 5 high (4 open: BL-01, BL-02, BL-03, BS-01; AC-01 fixed in the contract), 26 medium, 27 low. Mostly contract wording and secrets-check gaps.
- pytest 104 passed, ruff and mypy passed, secrets check passed (its gaps: BL-24, BL-26, BS-20).
- Not tested: Docker, web checks, Linux, models, Google, Home Assistant, devices, wave 1+ code; the unit, integration and browser test agents did not run.
- Wave 0 is not ready to tag while the four high findings are open. Open for Archit: D-035, G-25, G-20.
