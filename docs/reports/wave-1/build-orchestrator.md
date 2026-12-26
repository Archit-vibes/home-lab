# Build orchestrator, wave 1

## Fix round 1 (all open rows of [bugs.md](../../bugs.md) except BS-27, accepted until wave 2, D-056)
Result: 24 rows "fixed, needs retest", merged into `main`, not pushed. No quality-team test was changed.
Workers: [logic](fix1-logic.md), [runtime](fix1-runtime.md), [edge](fix1-edge.md), [web](fix1-web.md).
Each worker saw its new tests fail before the fix, except: the image helper (new code) and `watch.test.ts` (the browser
test is its failing proof).

### Changed by me
- [contracts](../../contracts.md): every line the fixes change, the `browser` marker, `--browser`, the new limits.
- `bugs.md` Status column; one README paragraph on TF-03 reworded so it claims no more than is known.

### Checks run by me (the four diffs were read; accepted apart from the socket cap)
- After each merge `scripts/check.py`: only the failures belonging to unmerged branches, except after the edge merge:
  4 new errors (socket cap 32 under one integration module's open sockets). Sent back; now 96 connections, 64 sockets.
- After the last merge, `check.py --browser`: 1041 pytest, 107 web, 120 browser tests passed, 0 failed.
- Final `check.py --docker --browser`: passed at `b8169ef`: image healthy; 1041 pytest, 107 web, 120 browser, 0 failed.
- BS-04 original probe: the 757-byte file is refused, peak 48 MiB (was 1.8 GB). `check_secrets.py --all`: passed.
- No tracked file is ignored (`git ls-files -ci --exclude-standard` empty). Worktrees, branches and test containers gone.

### TF-03
Windows without Docker only. The README command now uses the selector loop (0 of 25 hangs, test-functional). The cause
is probably CPython #160429, not proven, and the hang was not reproduced in this round.

### Doubts for the top orchestrator
| Item | Choice and reason | Undo |
| --- | --- | --- |
| A skill whose phrase starts with the default or a known personality's name is skipped, so renaming a known personality to a command word skips that skill (BL-40) | A skill can never remove Jarvis or stop the app. Recommend accept | Easy |
| `.gitignore` now ignores images and audio everywhere except avatars, `web/public/`, `docs/images/` (BS-30) | A new picture elsewhere is silently left out of git and the image. Recommend accept | Easy |
| Not asked for: `notes.read_count` capped at 100; skill routers with hooks, lifespan or `include_router` are refused | Both close start or run-time failures. Recommend accept | Easy |
| Client limits (96 connections, 64 sockets, 4 clips, 32 MiB of bodies) assume models take up to 2 GB | Arithmetic only; measure in wave 2. Recommend accept | Easy: config |
| Wave 2 voice must send audio in messages under 1 MiB, and call `jpeg_size` before decoding a photo | In contracts sections 8 and 9 | Easy |
| Rows marked fixed that are only partly provable here: BS-25, BS-32 (no native Linux), TF-03 | Quality retests; TF-03 is a workaround, not a product fix | - |

### Not tested
iPhone and Safari (on-screen keyboard may cover the box), the ProBook, native Linux, real models beside the new limits,
a real recorder's clips, peak memory of `check.py --browser`, Docker figures for limits after they were raised.
## Original build
Built the typed-command app, the wave 0 build findings and D-051; full text at commit `c4eb43e`. Open from it: R-193 and
R-206 still name InsightFace; the secrets check misses parts of BS-19, BS-21, BS-23; face and voice models unmeasured.
