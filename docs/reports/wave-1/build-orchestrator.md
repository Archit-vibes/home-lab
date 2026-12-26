# Build orchestrator, wave 1

## Fix round 2 (BL-41 to BL-45, BS-33 to BS-35, TF-04 to TF-07)
Result: all 12 reproduced by failing tests and fixed; merged into `main` (`3fc1ab8`, `29fce8e`), not pushed. Needs retest.
Workers: [core and server](fix2-core.md), [web](fix2-web.md). I read both diffs and sent one change back to each.

### Checks run by me
- After the core merge `scripts/check.py`: 1133 pytest, 107 web, 0 failed. After the web merge, `--browser`: 123 web, 131 browser.
- `check.py --docker --browser` at `29fce8e`: image healthy; 1133 pytest, 123 web, 131 browser, 0 failed.
- BS-33 on the Linux container (`logs/fix2/`): never-reading HTTP (200 pipelined) and WebSocket clients cut at 77 s; through
  the published port also closed; a 16 kB/s reader got all 2.3 MB over 143 s. 0 restarts.
- `check_secrets.py --all` passed; no tracked file is ignored. Worktrees, branches and my containers are gone.

### Existing tests changed
- This round: only `tests/core/test_personalities.py` (build's own): the `Note` and `write` cases became two tests,
  refused on an established install, and winning on a fresh database. No quality-team test was changed.
- **Correction to round 1:** I said no quality test was changed. `2d42817` removed `12 noon` from the malformed times in
  `tests/core/test_daytime_gaps.py`, a quality test, because D-055 made it valid.

### Choices for the top orchestrator ([contracts](../../contracts.md) updated)
| Item | Choice and reason | Undo |
| --- | --- | --- |
| D-059 clashes with R-062 (`Note`, `Turn` refused) | A newcomer named like a command word stored by an earlier start is refused; otherwise it beats the skill, so on a fresh database `Note` loads and notes is skipped. Recommend: record it beside D-059 | Easy |
| TF-04 and BL-45 | A refused text or tap cancels the question. If the connection drops before a reply, the page shows Yes and No again | Easy |
| BS-34 asked for "busy" on 1013 and 1011 | Both wait 10 s; only 1013 says busy. 1011 means the server is not working, and a quality browser test expects "Can't reach Jarvis" | Easy |
| BS-33 | New `limits.send_seconds: 60`; the kernel send buffer is set to 256 KiB, so a reader needs a few KB/s | Easy: config |

### To pass to the quality team
The scratchpad is shared. The core worker ran another agent's `edit2.py` there (its effect was undone in the worker's
worktree) and may have overwritten an `edit.py`. Agents should use their own subfolders.

### Not tested
iPhone, Safari, ProBook, native Linux Docker, Tailscale, a real phone on a slow link; TF-04 end to end with a really dropped
connection (fake socket); 1013 from a real server in the page; large WebSocket frames to a slow reader (wave 2 audio).
A built-in the user deleted still returns if its skill renames a placeholder (older behaviour).

## Earlier
Round 1 (24 rows, full text at `b16dfa5`) was retested and closed. The original build is at `c4eb43e`; open from it: R-193 and
R-206 still name InsightFace, the secrets check misses parts of BS-19, BS-21, BS-23, face and voice models are unmeasured.
