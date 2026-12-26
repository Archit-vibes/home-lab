# Quality orchestrator, wave 1: retest of fix round 2 (tag `wave-1`)

Result: all 11 rows of round 2 are closed (BL-45 with TF-04). 5 new: TF-08 medium; TF-09, BL-46, BS-36, BS-37 low.
No critical or high bug is open. List: [bugs.md](../../bugs.md). Wave 2 plan: [test-plan.md](../wave-2/test-plan.md).
Workers: [bug-logic](bug-logic.md), [bug-security](bug-security.md), [test-functional](test-functional.md).

## New, all reproduced again by me
| ID | Severity | Since | For the wave 2 build (D-062) |
| --- | --- | --- | --- |
| TF-08 (holds bug-logic's N2) | medium | round 2 | Yes under one entry answers the older question. Wave 2 calendar `add` is the first shipped question: fix before it is used |
| TF-09 | low | round 2 | "Jarvis is busy." replaces a readable notes list |
| BL-46 | low | older | A deleted built-in returns after a rename; the editor being built makes it reachable |
| BS-36 | low | round 2 | A slow reader is cut; matters when audio is sent |
| BS-37 | low | older | Ping flood, 1.1 of 3 GiB; re-rank with models loaded |

Fix for TF-08 (recommendation): show the question's text beside the returned Yes and No. Easy to undo.
BS-33 stays low for now; rank it and BS-37 again once unlock and other devices exist.

## Runs (test services only)
- bug-logic: 929 pytest (`tests/core`, `tests/integration`), 123 web, 41 browser, 0 failed. test-functional: 131 browser, 0 failed.
- bug-security: real container and Edge; BS-35 with decoy trees in git and the image.
- Mine: TF-08 and TF-09 in Edge (7 probes), BL-46 by script, BS-36 and BS-37 in a container (Docker, under the machine lock).
  For BS-36 the 10 kB/s case with a 55 s pause was cut; 3 and 20 kB/s steady were still reading at 200 s, so bug-security's
  3 kB/s cut is not confirmed by me.

## Process
- bug-security used Docker **without the lock** from about 03:31 to 04:20: its container started just before
  `machine_lock.py` appeared. Whether it overlapped a build-team run is not known. It removed what it made.
- The retest worktree, my containers, network and image are removed; Docker's build cache is left.
- `tests/integration/` was not changed by this team; nothing of ours is pending there for the D-063 harness change.

## Requirements
Not re-judged: wave 0 and 1 results stand as written. TF-08 touches the confirmation flow; wave 2 rows R-042 to R-046
are judged with the calendar.

## Not tested
ProBook, native Linux, Tailscale, a LAN device, iPhone and Safari, a real phone or slow Wi-Fi, speech and face models,
outside services, wave 2 audio to a slow reader, the 60 s body limit (code unchanged, not rerun), README on a clean machine.
The full suite was not run by this team at `wave-1` (build ran 1133 pytest, 123 web, 131 browser).
