# test-functional (wave 1): the running site in a real browser

**Task:** use the running site at iPhone (390x844, touch) and laptop (1366x768) size, main at 179e4f0.
**Result:** 116 browser tests: 109 pass, 7 fail on two real bugs (TF-01, TF-02). Three full runs, the same 7 each time.
Passed with a test service: the real app and page, with two test skills added beside the shipped ones.

## Files
- `tests/browser/` (new folder). Commits abb621e, 097b0b5, 24b62bc.
- `pyproject.toml`, `requirements-dev.lock`: `playwright==1.66.1` (dev only, not in the image); marker `browser`, off by default.
- `README.md`: the one command, `python -m pytest -m browser`. It uses the installed Edge; nothing is downloaded.

## Bugs
**TF-01, medium.** `web/src/panels/command/CommandView.tsx:24` (list above the form, nothing scrolls). After about 15
short commands on the iPhone size each reply pushes the text box, and Yes and No, below the screen. Repro: 14 times `note x`,
then a command that asks; the question shows but its buttons do not. Test: `test_reply_and_box_stay_in_view` (3 of 4 fail).

**TF-02, low.** `core/ws.py:111`, shown at `web/src/panels/command/conversation.ts:76`. A command over 13,000 characters is
answered with an empty id, so its own entry shows "..." for good and "That is too large." appears as a separate entry.
Repro: paste `note ` plus 13,100 letters, Send. 2,001 characters is fine. Test: `test_too_long_input` (4 of 6 fail).

**TF-03, low, Windows without Docker only.** Python's default Windows loop can hang at shutdown after a browser drops a
connection: 6 of 25 stops hung, 0 of 25 with the selector loop. The cause is in Python's asyncio, not Jarvis; the README's
plain `uvicorn` command is affected. No test; the browser tests use the selector loop. Linux not tried.

## For a decision (no requirement covers them, no test written)
- `web/src/screens/notes/index.tsx:8`: "Can't reach Jarvis." stays on the notes screen after the server is back (seen 12 s
  after), until you leave the screen and return.
- `/favicon.ico` gives 404, a console error on first load. R-110 (icons, wave 2) may settle it.

## Commands run
- `python -m pytest -m browser`: 109 passed, 7 failed, 3 times (198, 182, 230 s beside other agents' tests; not timed alone).
- `python scripts/check.py`: lint, format, mypy, web lint, types and build pass. pytest 861 passed, 7 failed; web 99 passed,
  1 failed. All 8 are in other agents' new tests (`*_gaps`, `tests/integration`), none in mine.
- pytest killed by force mid-test: its server stopped by itself.

## Not tested
- Safari or a real iPhone: the phone size is Edge with a phone's screen and touch, and no on-screen keyboard.
- The README's route without Edge; Linux; the Docker image; the README setup from a fresh clone.
- The lock screen (the wave 1 stub never locks). The server's own 60 s expiry: only the page's side, with a moved clock.

## Notes
- Vite refuses two builds at once (seen). The browser tests wait; `check.py`'s web build would fail, so run them in turn.
- `docs/contracts.md` section 13 lists the pytest markers and lacks `browser`; not mine to edit.
