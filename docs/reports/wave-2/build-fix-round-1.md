# Wave 2 fix round 1 (build orchestrator)
**Result:** all ten open bugs fixed, merged on `main`, not pushed. `docs/bugs.md`: "awaiting retest". Speech results are on SYNTHETIC voices.
| Bug | Commit | What changed |
| --- | --- | --- |
| BS-38 | 96f5df4 | JPEG markers are walked before decoding (20 scans, 200 segments, one frame, 8-bit, normal codings); slowest accepted file 0.32 s in the app image; auth status loads the face model off the model's thread |
| AC-17, AC-18, TF-10 | 7b354b6 | Hint is a sentence; "ad/at/Ed" read as "add" only where a yes is asked; voice cutoff 0.81 |
| BL-47, TF-11, TF-12 | ae2c097 | Inputs ordered by when given; a typed or spoken yes must name the question on screen |
| AC-19, BL-48 | 1060550 | Logging set up before models load; a time the clocks skip is refused |
| TU-04 | b37afc3 | Test waits for "100 Continue" instead of racing a 1 s window |
Also `scripts/test_models.py` now mounts `web/src`: quality's `tests/voice/test_q2_page_contract.py` stopped the models run at collection.
## Checks on merged main
- `check.py --docker --browser`: all Docker steps, ruff, format, mypy, web lint, types, build pass; pytest 1825 passed, **7 failed**, 1 skipped; web 242 passed; browser 141 passed.
- `test_models.py` (all): 21 passed. Real speech and face models, synthetic voices.
- The one test added for the runner fix came after the `check.py` run; it passed on its own, and mypy and ruff pass.
## The 7 failures: quality tests that D-069 replaces (not edited)
`tests/integration/test_confirmations.py`: `test_a_question_can_be_answered_on_any_path_once` (5 cases) and `test_a_question_is_cancelled_by_a_lost_connection` (2). Each sends a typed `yes` without `confirm_id`. `harness.Socket.say` should send the id of the last question; with that patched in, all 148 integration tests passed (worker's run on its branch).
## For the top orchestrator
- **D-066:** cutoff is 0.81, not 0.85: at 0.85 one synthetic voice passed only 26 of 34 own commands. Margin over the closest other voice (0.802) is thin. One config line to change.
- **D-067:** "had" is left out (2 of 84; "Had lunch on Monday at one" would ask). Sentences like "At work on Monday at five" ask; nothing is saved without a yes.
- **D-069:** a spoken yes is judged against what was on screen at `clip.start`.
- Fresh-set counts per voice, before and after: `build-fix1-speech.md`. Yuki heard 0-5 of 17 before, 17 of 17 after.
## Seen, not fixed (no bug ID; for quality)
- Two typed commands sent quickly were once saved out of order under full load (matching runs in a thread).
- An older voice clip that starts with a name still switches personality after a newer typed input.
- On Windows a refusal that closes before the body is read can reset the client instead of showing its message.
## Not tested
A real iPhone or webcam photo, real voices, a spoken yes in a real browser, Safari, the ProBook.
Details: `build-fix1-{photo,speech,question,small}.md`.
