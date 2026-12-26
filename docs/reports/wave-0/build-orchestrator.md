# Build orchestrator, wave 0

Task: shared contracts, runnable skeleton with the secrets check, documentation research.
Result: done and merged into `main`; not pushed. All checks pass after the last merge.

## Files
- `docs/contracts.md` (mine); skeleton: `core/`, `web/`, `config/`, `tests/`, `scripts/`, Docker files, `README.md`
  ([build-skeleton.md](build-skeleton.md)); research: `docs/research/wave-0.md` ([build-research.md](build-research.md)).
- `docs/decisions.md`: five rows under Model licences.

## Checks run by me on merged `main`
- `scripts/check.py --docker`: all passed. ruff, mypy, pytest 104 passed 0 failed, eslint, tsc, vitest 6 passed
  0 failed, web build; image build (cached layers), speech imports and audio preparation, container healthy,
  `/api/health` 200 and `/` 200, then removed. No jarvis container or volume left.
- `scripts/check_secrets.py --all`: passed before the final docs commit; rerun it before pushing.
- Docs: re-fetched the InsightFace licence, Google Personal mode and Gmail `q`/`labelIds` pages; they match.

## Review
- Sent back and fixed: `tzdata` unpinned; secrets check skipped local branches that were not checked out (test added).

## Doubts for the top orchestrator
| Item | Recommendation and reason | Undo |
| --- | --- | --- |
| D-035: InsightFace models are "non-commercial research only", so personal use is not clearly allowed | OpenCV YuNet (MIT) + SFace (Apache-2.0); reword R-193 and R-206. Decide before wave 2 | Easy before enrolment, then enrol again |
| G-25 | A new Google project in Personal mode: no 7-day expiry, no verification. Needs Archit | Cannot be converted later; make a new project |
| R-125: newer WiZ firmware may reject Home Assistant's unsigned commands | Tell Archit before he buys; keep the plan | Easy |

Choices made in the contract (all easy to change): Python 3.13; 3 GB app and 1 GB Home Assistant sharing CPUs 0-3;
wake names match exactly (mishearings are listed); fixed words of 3 letters or fewer must match exactly; a Host header check.

## Not tested
- No model loaded or run; nothing tried against Google, Home Assistant or a WiZ device; the README on a second machine.
- The contract is not yet proven by code beyond settings, health and the web registry. 1 GB for Home Assistant is unmeasured.
- Health does not yet check skills (no loader until wave 1). Amy voice licence is not confirmed.

## Before wave 2
`core/audio.py` and the `av` and `psutil` dependencies (contract section 1).
