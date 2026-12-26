# Quality orchestrator, wave 1: retest of fix round 1

Result: every row retested is closed; 11 new rows (1 medium, 10 low) are being fixed in round 2. No critical or high bug
is open. Every wave 0 and wave 1 requirement passes or is excused by a decision.
Workers: [bug-logic](bug-logic.md), [bug-security](bug-security.md), [test-functional](test-functional.md),
[test-integration](test-integration.md), [accuracy](accuracy.md). List: [bugs.md](../../bugs.md).

## Bugs
- Closed: the 23 rows marked "needs retest" (the build report says 24; bugs.md held 23). The three finders closed 21;
  AC-16 (accuracy) and TI-04 (test-integration) were retested in this run.
- New: TF-05 medium (scrolled-up replies: Yes and No show without their question); BL-41 to BL-44, BS-33 to BS-35, TF-04,
  TF-06, TF-07 low. BL-45 is merged into TF-04: the page counts a refused input as newer, though the server never saw it.
- BS-33 should be ranked again in wave 2, when other devices can reach the site.
- Still open besides round 2: BS-27 (accepted until wave 2, D-056). "Contract fixed" rows wait for their waves.
- Closures rest on the retesters' runs; I did not repeat them. The TF-04 merge is from reading `conversation.ts`.

## Round 1 test changes against the decisions
`tests/core/test_daytime_gaps.py`, `test_matcher.py`, `tests/browser/conftest.py`: nothing dropped without a reason, nothing
to restore. "12 noon", "5th March" (D-055), "note - buy milk" (D-054) and "pln dentist" (D-053) changed with their decisions,
and `test_fix1_logic.py` covers the new behaviour. `conftest.py` only lets `check.py` hand over the page it just built.

## Faster tests (test-integration, commit 42548a5)
Full suite at `-n 8`, quiet laptop: 68.7 and 70.4 s before; 56.9, 60.3 and 61.8 s after. Loaded: 116 s after.
1041 passed before and after. I read the diff's removed assertions (renamed to the shared server) and reran
`tests/integration` on main: 109 passed. accuracy's probes overlapped about 2 minutes of the timing window; the three
quiet runs agree, so they were not repeated. Next gain is test setup in `tests/core` (build team).

## Requirements
Wave 1: 23 pass. Wave 0: 5 pass; R-155 partial, excused (D-057). No pass condition waits on round 2. Related open rows:
R-008 (BL-42 goes against its title), R-012 (TF-04), R-102 (TF-05, TF-04, TF-06, TF-07).

## Runs
`check.py --browser` at `e677e60` (accuracy): 1041 pytest, 107 web, 120 browser, 0 failed. Secrets check: passed.

## Not tested
Round 2 fixes; Docker and port 8000 in the last retest step (build team needs them; container evidence for requirements is
from `179e4f0`); full suite on main with 42548a5; iPhone, Safari, ProBook, native Linux, Tailscale, LAN device; voice and
face models; Google, Home Assistant, WiZ; cron events; disk full; power loss; README on a clean machine.
Integration servers run without the Dockerfile's connection, frame size and proxy flags (also in `test_entry_point.py`), so
those limits are covered only by bug-security's container retest and the build team's tests.
