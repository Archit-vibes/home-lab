# Wave 0 accuracy report

## Task
Wrote docs/requirements.md (R-001 to R-206; done earlier). Quality pass on commit 882922c: mark the wave 0 rows, check contracts.md against waves 1-3, check D-005 to D-045.

## Result
- R-001 pass, R-154 pass, R-155 partial, R-156 partial, R-201 partial, R-202 partial (evidence in [requirements.md](../../requirements.md)).
- contracts.md: 12 findings. D-005 to D-045: reflected except D-016 (AC-10), D-019 (AC-01), D-037 (AC-06).
- No contract text needed, my judgement: D-031, D-034, D-036, D-040. D-035 waits; D-044 is being fixed. D-042 (yes and no; contract says yes) counted as reflected: a short no saves nothing.

## Findings (severity suggested; line numbers are contracts.md at 882922c; details in [the log](../../../logs/w0q-accuracy.md))
- AC-01 high, R-026, D-019, :36-45, :341-364: no route or screen lists all notes. Add `GET /api/skills/notes` and `web/src/screens/notes/`, owned by wave 1.
- AC-02 medium, R-004/027/041/048/049/062/162, :518-519: config, skills, personalities are in the image, so restart changes nothing. Add "compose mounts ./config, ./skills, ./personalities read-only".
- AC-03 medium, R-030, :488: day bounds also return events overlapping from the day before. Add "keep only events that start on that day (all-day: that cover it)".
- AC-04 medium, R-085, :344: the page cannot learn the configured 30 s. Add `"clip_seconds":30` to the auth/status response.
- AC-05 medium, R-196, :356, :524-525: backup result has no storage or route. Add `"backup":{"at":"…Z","ok":true}` to stats and settings key `backup_last`.
- AC-06 low, R-188, D-037, :494: no suggestion of a linked name. Add "otherwise nothing runs and the reply names the closest linked name".
- AC-07 medium, R-017, BP 6, :270-273: extra words after a fixed phrase are not scored, so it can run. Add "input with words no phrase word or placeholder takes is never a Match".
- AC-08 low, R-129/130, :483: add "refresh an expired token and retry once; `invalid_client` or HA 401 says sign-in failed".
- AC-09 low, R-199, :298-299, :416: a short yes failing the voice check gets the rejection. Add "while a question is pending, a too-short clip gets the tap reply whatever the check says".
- AC-10 low, D-016, :488: add "the question states the 60-minute length and the main calendar".
- AC-11 low, R-044, :250-251, :299: say "Any other input, with or without a name, cancels it".
- AC-12 low, R-068, D-009, :310: `auth/status` is exempt but not in the allowed list. Call it an unlock route in s7 and name it in R-068.

## Other findings
- AC-13 low, unasked: `POST /api/auth/lock` (:347), a manual lock nobody asked for. Recommend keeping it and recording it.
- AC-14 low, my wording: R-081/R-184 "no audio file in any volume" clashes with the R-096 audio cache; should read "no recorded audio".
- AC-15 low: summary.md still says "not pushed" and R-155 "not met"; the requirements.md intro still says every Result is empty.

## Files changed
- docs/requirements.md (six Result cells), this report, logs/w0q-accuracy.md, docs/timings.csv. Nothing committed. No bug IDs filed; the quality orchestrator assigns them.

## Commands
- `check_secrets.py --all` on the repo: passed. Planted token and `.db` in a throwaway repo: 2 of 2 rejected, clean commit passed. History search, branch, remote and reflog reads, rapidfuzz scores: run.

## Not tested
- pytest, web tests, Docker (not needed for the six rows). No wave 1-3 requirement is marked; the contract check is reading only.
- GitHub side beyond `ls-remote` (main = 882922c): visibility, other refs not on this machine.
## Retest at e5434ab (contract read only)
- AC-01 fixed in the contract: route `GET /api/skills/notes/items` and screen `notes`; owner (wave 1) and folder `web/src/screens/notes/` only implied. AC-02 to AC-12 unchanged.
