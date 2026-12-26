# fix1-web (wave 1, fix round 1)

**Task:** BL-31, TF-01, stuck notes screen, favicon 404, browser suite in `check.py`. **Result:** done; passed with a
test service (real app and page, test skills, installed Edge).

## Changes
- BL-31: `web/src/panels/command/conversation.ts`. A reply to an older input no longer clears, sets or replaces the question.
- TF-01: the reply list scrolls by itself, newest at the bottom (`CommandView.tsx`, `styles.css`, plain CSS).
- Notes: read again on each new connection (`screens/notes/watch.ts`). Icon: placeholder `web/public/favicon.svg`.
- `check.py --browser`: runs the suite beside the other checks, after the web build, on `web/dist`
  (`JARVIS_TEST_WEB_DIR`); skipped as failed if the build fails. README "Check".

## Seen failing before the fix
- Browser: `tests/browser/test_fix1_web.py` (notes, icon; 4 of 4) and `test_reply_and_box_stay_in_view` (3 of 4).
- vitest: `conversation.gaps.test.ts` (BL-31), 2 of 3 in `conversation.fix1.test.ts` (the third guards what already worked).
- pytest: `tests/scripts/test_fix1_check.py`. `watch.test.ts` came after its code; the browser test is its failing proof.

## Last runs (`check.py --browser`, 169 s)
- ruff, format, mypy, web lint, types, build: pass. vitest 107 passed.
- pytest 865 passed, 7 failed: TU-02, TU-03 and `tests/integration` (core, not mine).
- browser 116 passed, 4 failed: `test_too_long_input` (TF-02, `core/ws.py`, another worker).

## Timing (under load from other workers, one run each)
- Checks alone 149 s, browser alone 228 s: 377 s in turn.
- Beside: 295 s total (checks 237 s, browser 288 s). Later through the option: 169 s. Load varied between runs.
- Same failures alone and beside, no flakiness seen in two beside runs. Beside runs up to 8 pytest workers at once.
  Peak memory and CPU were not measured, and nothing was tried on the ProBook.

## Wanted in `docs/contracts.md` section 13 (not edited)
- Markers: "`models`, `docker` and `browser` are excluded by default".
- After the `check.py` sentence: "`--browser` also runs the browser tests, after the web build, on its page."

## Not tested
- Safari, a real iPhone, the on-screen keyboard (iOS does not shrink `dvh` for it, so the box may sit behind it).
- Very short screens (phone on its side); `--docker --browser` together; Linux.

## Risks
- The list height assumes at most 20rem around it; new panels on the home screen will need this revisited.
- If a newer command is refused as too large, the server keeps the older question but the page has already hidden it
  (as before this change).
