# w3-web

Result: done. Personality panel (below the mic, so a short screen keeps the text box in view), theme colours, new flat avatars (under 4 KB each).

Files: `web/src/panels/personality/`, `personalities/*/avatar.png`, `tests/browser/test_personality.py`, `tests/browser/test_layout.py` (the layout check now covers `select` too).

Passed with a test service:
- `npm run typecheck`, `npm run lint`: clean. `npm test`: 247 passed, 0 failed.
- `pytest -m browser tests/browser -n 4`: 145 passed, 0 failed (first run had 2 failures from the panel on top; fixed by moving it).
- `ruff check` and `ruff format --check` on tests/browser: clean.

Not tested: a real iPhone (Chromium at phone size only); the look of the other voice (R-053 voice is server side); the merged result with the new chat and Kokoro work.

Known small issues: the face and voice enrolment steps after "start" are not in the layout check.
