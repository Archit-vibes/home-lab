# Wave 1 accuracy report

## Task and result
Retest of the fixed wave 0 findings and marking of waves 0 and 1 at `179e4f0`. Wave 1: 22 pass, 1 partial (R-015),
0 fail. Wave 0: R-001, R-154, R-156, R-201, R-202 pass; R-155 partial only because the first push predates the
secrets script, which cannot be redone (accept as excused). Evidence is in [requirements.md](../../requirements.md).

## Retest of bugs.md (for the orchestrator to apply)
- Closed, seen running (31): BL-01, BL-06, BL-08, BL-09, BL-10, BL-11, BL-13, BL-14, BL-15, BL-16, BL-18, BL-19,
  BL-20, BL-23 to BL-30, BS-02, BS-05, BS-07 (per D-052), BS-12, BS-14, BS-15, BS-20, AC-02, AC-07, AC-11.
- AC-01 code exists: the items route returned all notes and the Notes screen listed them. Stays closed.
- BL-07, BL-17, AC-09: pipeline behaviour closed (early yes, 0.6 s yes and `short_reply` ran nothing); recheck voice in wave 2.
- Contract fixed, recheck code in wave 2: BL-02 (and deploy.sh, wave 4), BL-03, BL-04, BL-05, BL-22, BS-01, BS-03,
  BS-04, BS-08, BS-09, BS-10 (encryption wave 4), BS-11, AC-03, AC-04 (server already sends `clip_seconds`), AC-05,
  AC-06, AC-08, AC-10. In wave 4: BS-13.
- Still open: none. AC-12, AC-14, AC-15: fixed in my files (R-068, R-081, R-184, requirements intro and open items,
  wave 0 summary).
- How: BL-08 4403 on the real server, 4401 with an expiring session patched in at run time (the stub never expires);
  BL-09 with a fake voice gateway patched in (80 frame pairs, 79 switches between two commands, 0 mismatched).
## New finding
| ID | Severity | File:line | Problem and smallest fix |
| --- | --- | --- | --- |
| AC-16 | low | core/matcher/scoring.py:28 | Typed `note ... and then` stores `and then`; `note - x` stores `x`. R-015 and D-017 say typed text loses only outer spaces; contracts s6 (BL-14) drops separators. Keep marks that have a space on both sides, or record it as a decision and reword R-015. |

## Built that nobody asked for
Nothing that needs a decision. Built earlier than its wave but asked for: name switching, greeting and the
personality routes (wave 3), day and time parsing, audio decoding, skill events (wave 2).

R-193, R-206, R-161 reworded for D-051; R-108, R-152 for D-052; G-36 to G-42 moved to decided (D-037 to D-043).
## Commands
- `check.py`: passed, 597 pytest, 61 web tests, 0 failed. `check_secrets.py --all` on the repo: passed.
- Own servers 8401-8407 on a clone in `logs/w1q-acc/clone` (all stopped); Edge headless with playwright-core;
  own compose project `w1qacc` on 8408 (container, volumes and image removed; build cache left).
- Throwaway repo for the secrets check: every planted case flagged, long lines included in a 0.7 s run.
## Not tested
iPhone, Safari, ProBook, native Linux Docker host, voice and face models, any outside service (none used in wave 1),
cron events (interval events only), README on a clean machine. Commit 097b0b5 (browser tests, after my run) reports
7 failures, TF-01 and TF-02, which I did not recheck. Other agents were editing tests and dependency files in
the main checkout while I worked; product evidence comes from my clone of `179e4f0`.
