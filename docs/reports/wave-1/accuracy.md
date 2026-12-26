# Wave 1 accuracy report

## Task and result
Re-marked waves 0 and 1 after fix round 1: product at `e677e60`, repository records at `a37af1f`. Evidence is in
[requirements.md](../../requirements.md). Wave 1: 23 pass, 0 partial, 0 fail. Wave 0: 5 pass, 1 partial (R-155).
**Every wave 0 and wave 1 requirement passes or is excused by a decision.** The only one not a pass is R-155
(first push predates the secrets script), excused by D-057.
## Dependence on round 2 (bugs.md rows "being fixed, round 2"; none retested)
No pass condition as written waits on a round 2 fix. Three requirements have related open rows:
- R-008: BL-42 (a skill's `check_config` raising SystemExit stops the app) goes against the requirement's title.
- R-012: TF-04 (a refused input removes Yes and No; typed yes still works).
- R-102: TF-05 (with replies scrolled up a new reply is out of sight), also TF-04, TF-06, TF-07.
Seen by accident while probing D-059: on a fresh database a skill phrase `yuki report` drops Yuki, not the skill
(that is BL-44, round 2; affects wave 3 personalities, no wave 0 or 1 requirement).
## AC-16
Closed (2d42817, D-054). Typed `note ... and then` stores `... and then`, `note - x` stores `- x`, also after a name
and on the voice text path (pipeline only, no audio). Punctuation attached to the fixed word (`note: x`) is still
dropped, as contracts section 6 says. R-015 gained one clause citing D-054; no other pass condition changed.
Also checked, D-053: `write own books`, `write town planning is hard`, `nite buy milk` save nothing and suggest; `raed my last note`
and `waht time is it` run.
Built that nobody asked for, nothing needing a decision: fix round additions are bug fixes, accepted in D-053 to D-059.
## Commands
- `check.py --browser` on a clone in `logs/fix1rt2-acc/clone`: passed, 1041 pytest, 107 web, 120 browser, 0 failed.
- `check_secrets.py --all`: passed. Throwaway repo: clean commit passed, planted cases gave 20 findings.
- Own probes (`live.py`, `ac16.py`, `inproc.py`, `ui.py`, `ws.py`, `sec.py`) on ports 8431-8437. First run of
  `inproc.py` failed on an import path in my script and passed once fixed.
## Own mistakes
- `ac16.py`, `ui.py`, `ws.py`, `sec.py` and the failed `inproc.py` started just after `fix1rt2-timing-on` (02:43:26)
  and ran to about 02:45. **Speed measurements taken then may be skewed; consider repeating them.** `check.py` and
  `live.py` finished before the marker. I then waited for `timing-off` and reran `ac16`, `inproc` and `ws`.
- The first `ws.py` run crashed and left my own test server on 8435 up until about 02:45; I stopped it by PID.
## Not tested
Docker (container health, the changed gateway rule, host-added skill folder, container clock: earlier evidence is from
`179e4f0` and labelled so), iPhone, Safari, ProBook, native Linux, voice and face models, any outside service, cron
events, README on a clean machine, round 2 rows.
