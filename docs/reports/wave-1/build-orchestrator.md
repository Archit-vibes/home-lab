# Build orchestrator, wave 1

Task: wave 1, the build findings in [bugs.md](../../bugs.md), and the face model change (D-051).
Result: done and merged into `main`, not pushed. Workers: [core](build-core.md), [web](build-web.md), [secrets](build-secrets.md).

## Changed by me
- [contracts](../../contracts.md): sound comparison (D-044), every open build finding, D-046 to D-049, D-051.
- `scripts/check.py`: image builds beside the checks, speech checks run together, one-line message for the wrong Python.
- Dependencies: `av`, `psutil`, `jellyfish`, `opencv-python-headless==5.1.0.95`. `face.cutoff` 0.363. Two licence rows.
- `bugs.md`: Status column only, 53 rows set to "fixed, needs retest". 19 of them are contract text only, code later.

## Checks run by me on merged `main`
- `scripts/check.py --docker`: all passed. 597 pytest, 61 web tests, 0 failed; lint, format, types, web build; image
  built, speech imports (torch CPU, OpenCV with no CUDA) and audio, healthy, health and page.
- `scripts/check_secrets.py --all`: passed (49 commits; rerun before pushing).
- Own container, real Edge at 390 px: notes typed and read back exactly (double space, `<b>` shown as text), also after a
  restart; time, date, "Yuki" greeting, unsure input suggests; notes screen; no sideways scroll. The only page error was
  a missing favicon. Foreign Origin and Host refused; note marker absent from the log. Container, volumes, image removed.
- Both model files downloaded to a scratch folder: SHA-256 match, load in OpenCV 5.1.0, 128 numbers out.

## Review
- Sent back and fixed: the page reconnected every second for ever after a refused Origin (test added).
- Core, web and secrets diffs otherwise accepted.

## Doubts for the top orchestrator
| Item | Choice and reason | Undo |
| --- | --- | --- |
| BS-07 as worded clashes with R-108 (history shows an unmatched input) | Unclear input drops its words only if its first word starts a private phrase; otherwise kept. A private command with a wrong first word is still stored. Recommend accept | Easy |
| R-193 and R-206 still say InsightFace | Quality or you reword them for D-051 | Easy |
| A spoken yes with no recording time or speech length does not count | Safer; the voice agent must pass both | Easy |
| Secrets check still misses parts of BS-19, BS-21, BS-23 (stash, custom refs, PINs, phone numbers) | Outside the five findings asked for; recommend leaving | Easy |
| SFace accuracy and its OpenCV 5 engine on real faces are unmeasured | Keep until the tests with people (D-051) | Medium: enrol again |

## Not tested
iPhone and Safari, the ProBook, Docker on native Linux (the gateway rule used fakes; mounted folders must be readable by
uid 10001), Vite dev proxy, README on a clean machine, cron events firing, audio decoding of real recordings, any voice
or face model in the app. BS-13 (Docker 28+) is only documented.

## Before wave 2
`tests/core/test_auth_stub.py` fails once `docs/reports/wave-2/summary.md` exists while the auth stub remains.
