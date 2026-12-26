# Wave 0 summary

## Build

- Chain test: worked ([chain-test.md](chain-test.md)); workers must read `CLAUDE.md` themselves.
- Done and merged, not pushed: [contracts](../../contracts.md), a runnable skeleton with the secrets check, and
  [research](../../research/wave-0.md). Details in [build-orchestrator.md](build-orchestrator.md).
- Checked on merged `main`: 104 pytest and 6 web tests, 0 failed; lint, types, web build; Docker image built,
  health and page 200; secrets check passed on all history.
- Open: D-035 (InsightFace licence; recommend YuNet + SFace), G-25 (Google Personal mode), R-125 (WiZ firmware risk).
- Not tested: models, Google, Home Assistant, real devices. `h.text` was not in the folder during this run.

## Quality

- Task: write and review the requirements. Details in [quality-orchestrator.md](quality-orchestrator.md) and [accuracy.md](accuracy.md).
- Result: `docs/requirements.md` has R-001 to R-206; 29 need Archit, their devices, other people or a real service. No result is marked.
- Review: 15 gaps found and closed; decisions C-06, C-07 and D-005 to D-035 applied.
- Open: G-36 to G-42 (new, recommendations given), G-20 and G-25 (Archit).
- Not met yet, due wave 0: a secrets check before pushing (R-155) and the contracts (R-001).
- Not tested: everything. No bugs, since nothing is built. No test or bug agents ran.
