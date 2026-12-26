# Wave 0 quality report

## Task
Quality pass on `882922c` (separate worktree, removed afterwards): wave 0 requirements, contract against waves 1-3, both bug agents. Earlier this wave: requirements written and reviewed.

## Result
- 58 findings in [bugs.md](../../bugs.md): 0 critical, 5 high (4 open), 26 medium, 27 low. Each line carries its smallest fix.
- Requirements: R-001, R-154 pass; R-155, R-156, R-201, R-202 partial. R-202's missing bugs.md now exists (not re-marked).
- Open high: BL-01 (matcher, wave 1, being built now), BL-02 (rollback, wave 4), BL-03 (voice enrolment, wave 2), BS-01 (PIN limit, wave 2). AC-01 is fixed in the contract at `e5434ab`.
- Wave 0 should not be tagged while BL-01, BL-02, BL-03 and BS-01 are open; each is a one-sentence contract change.
- Wave 1 build also needs: AC-02, AC-07, BL-10, BL-11, BL-14, BL-15, BS-02, BS-05.
- D-005 to D-045: reflected except D-016 (AC-10) and D-037 (AC-06); D-019 (AC-01) now done.

## How confirmed
- Run by me: BL-01, 02, 08, 10, 21, 23-30, BS-02, BS-05 (at `882922c`). The rest are design reading or the finder's run, as each line says.
- Duplicates merged: BS-01=BL-12, BL-08=BS-06, BL-24=BS-19/23, BL-25=BS-18, BL-26=BS-21/22, BL-28=BS-16, BL-29=BS-17. BS-20 kept beside BL-26.
- Ranked lower than the finder: BS-02 (needs a tailnet device; app restarts; sizes now capped), BL-04 (needs an outside edit and a repeat command), BL-13, BL-15, BL-16.
- Retests at `e5434ab` by all three finders, reading only. BL-01's first wording was withdrawn: it broke R-015's example.

## For the top orchestrator (recommendation, reason, undo)
| Item | Recommendation | Reason | Undo |
| --- | --- | --- | --- |
| BL-01, BL-02, BL-03, BS-01 | Send to build with the wording in bugs.md | Cheap now, costly after code | Easy |
| AC-13: `POST /api/auth/lock` was not asked for | Keep it and record a decision | Small, useful with D-039 | Easy |

## Commands
- pytest 104 passed, 0 failed; ruff check, ruff format, mypy passed (bug-logic, at `882922c`).
- `check_secrets.py --all` passed at `882922c`; planted fakes in throwaway repos: cases missed (BL-24, BL-26, BS-20).

## Not tested
- Docker image, compose, health in a container, `deploy.sh` (not written); web build, lint and tests; Linux behaviour.
- Speech and face models, Google, Home Assistant, WiZ, Tailscale, any wave 1 or later code.
- Every wave 1-3 requirement (contract read only). GitHub beyond `ls-remote`.
- `test-unit`, `test-integration`, `test-functional` were not started.
- Code at `e5434ab` (check.py and its tests) was not reviewed; only its contract diff.
