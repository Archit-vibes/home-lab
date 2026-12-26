# Wave 1 fix round 2: core and server (fix2-core)

Task: BL-41, BL-42, BL-43, BL-44 (D-059), TF-04 and BL-45 (server side), BS-33, BS-35.
Result: all reproduced by failing tests, then fixed. Commit `d18de49` on `worktree-agent-a8d9729a5022fa47a`. Not merged.

## Fixes
- BL-41: a failed name write is logged (`personality_not_saved`), the command goes on, the question is kept.
- BL-42: `SystemExit` from `check_config` makes the skill "not set up".
- BL-43 (`core/commands.py`): a stale row of the same skill blocks nothing; the new phrase is off if the old one was. Same key (renamed action): an untouched built-in row is pointed at the new action; a user's own or edited row is left, the built-in skipped and logged.
- BL-44: every personality that will load beats a skill (whole name or mishearing at the start of a phrase). Log: `skill_skipped folder=… personality=… code=phrase_starts_with_personality_name`. Only the user's own or edited phrases now refuse a newcomer.
- TF-04, BL-45: refused text or tap drops the question, over WebSocket (`core/ws.py`) and `/api/command`, `/api/confirm` (`core/middleware.py`, statuses 400, 413, 503). Clips, pings, unknown ids do not.
- BS-33 (`core/main.py`): `limits.send_seconds: 60`; a connection whose client takes nothing for that long is aborted, WebSocket too (uvicorn held it before). Kernel send buffer now set to 256 KiB.
- BS-35: ignore logs, `*.db_*`, SQL and other dumps, archives, env variants, mov/aac/amr/caf/3gp, eml/mbox, pickles; migrations kept. Left out, as nothing here produces them: `credentials`, `.netrc`, `*.csv`, `*.pdf`, `*.ics`.

## Commands
- Before the fixes: `test_fix2_logic.py` 28 failed, 10 passed; `test_fix2_send.py` 12 failed, 6 passed; `test_fix2_ignore.py` 24 failed, 9 passed.
- With only the send watch disabled: 10 of those send tests failed, then 2 more after the small-reply case was made to leave data unsent.
- `scripts/check.py` (main `.venv`): all passed; pytest 1130, web tests 107, lint, mypy, web build.
- `test_fix2_send.py` five more times with `-n 8`: 18 passed each. `git ls-files -ci --exclude-standard`: empty.

## Conflict to decide (D-059 against R-062)
- R-062 says a personality named `Note` is refused. Under D-059 as given to me it now loads and the `notes` skill is skipped.
- I removed the `Note` and `write` cases from `tests/core/test_personalities.py` (build team's test) and added the new behaviour to `test_fix2_logic.py`.
- Recommendation: if `Note` must still be refused, decide how it differs from `Yuki` against a `yuki report` skill; on a fresh database nothing in the data tells them apart.

## My mistake: shared scratchpad
- The scratchpad is shared between agents. I appended to another agent's `edit2.py` and ran it, which replayed its `tests/integration/` edit in my worktree. Restored there with `git checkout`; my lines cut off its script. Nothing of it was committed.
- At about 02:41 I also wrote `edit.py` there with `cat >`, which may have overwritten another agent's file of that name. Not recoverable by me. Please tell the quality team.

## Not tested
- Linux and Docker: the send limit ran on Windows only, on both loops; `SelectorEventLoop` is the one the image uses (no uvloop in the lock files).
- A real phone, Tailscale, and the default 60 s and 256 KiB together. By calculation a reader above a few KB/s is not cut.
- Large WebSocket frames to a slow reader (wave 2 audio; uvicorn's 20 s ping timeout may cut first). The web side of BL-45.

## Note
- A built-in the user deleted still comes back when the skill renames its placeholders (as before; contract silent).
