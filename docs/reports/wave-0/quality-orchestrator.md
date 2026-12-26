# Wave 0 quality report

## Task
Have the accuracy agent write `docs/requirements.md`, review it against the prompt and design, apply the decisions.

## Result
- [requirements.md](../../requirements.md): R-001 to R-206, 29 need more than test evidence, no result marked.
- Reviewed section by section; 15 gaps sent back. All 15 are closed on re-reading the rows (R-184 to R-197, plus edits).
- C-06, C-07 and D-005 to D-035 are reflected in the affected rows.
- One edit of mine: the G-41 options and recommendation.
- Only the accuracy agent was started.

## Commands
- Table check (IDs R-001 to R-206 once each, columns, empty results): passed.
- Search of requirements, accuracy report and timings for email addresses and absolute paths: none found.
- Product tests: none run, nothing is built.

## Doubts for the top orchestrator (recommendation, reason, undo)
| Item | Recommendation | Reason | Undo |
| --- | --- | --- | --- |
| G-36 device names | Exact linked name, ignoring case, punctuation and "the"; else suggest | Never switch the wrong device | Easy |
| G-37 name plus unclear command | Switch, run nothing | "The one I call answers" and stays active | Easy |
| G-38 face on reload | A live session survives reload | Prompt wins with "20 minutes without use". It is looser than one reading of the design ("when the site opens"), so tell Archit | Easy |
| G-39 face and voice test data | Licensed public images fetched at test time, synthetic voice | No face images in a public repo | Easy |
| G-40 mock Google address | Override set only by the test compose file | Real endpoints by default, `.env` rule kept | Easy |
| G-41 minimum voice clip | Apply it to yes and no only until measured | A 1.0 s floor on everything could stop a bare name from switching | Easy |
| G-42 title with "on" or "at" | Day and time are taken from the end | Title stays whole and is repeated before the yes | Easy |

## Needs action
- R-155 (wave 0) is not met: `scripts/` has no secrets check. Add one before the next push.
- R-001 (wave 0) is not met yet: `docs/contracts.md` is the next step.
- G-38, G-39 and G-40 affect the contracts, so decide them first.
- R-069 (foreign origin refused) and R-138 (parallel writes) were derived, not asked for. Recommend keeping both.
- G-20 and G-25 stay open for Archit, neither blocks building.

## Not tested
- Every requirement.
- Not checked against current docs: `gmail.metadata` listing unread mail (R-204), Google sign-in lifetime (G-25),
  InsightFace licence (R-206), Home Assistant on a bridge network (R-205).
- `bug-logic`, `bug-security`, `test-unit`, `test-integration`, `test-functional` were not started.
