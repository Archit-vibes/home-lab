# Wave 0 accuracy report

## Task
Write docs/requirements.md before building starts, apply the 15 review fixes, then apply the decisions.

## Result
- [requirements.md](../../requirements.md): R-001 to R-206, each with source, wave, pass condition, needs marker, empty result.
- 29 rows need Archit, iPhone, other people, ProBook, real Google or real WiZ; they cannot pass on test evidence.
- All 15 review fixes applied. C-06, C-07 and D-005 to D-035 applied to the rows they affect.
- The G tables are now a G-to-decision list, two open items from decisions.md (G-20, G-25) and seven new ones.
- Existing IDs kept. R-010 moved from wave 1 to wave 2 (its devices table comes from a wave 2 skill).

## Files changed
- docs/requirements.md, docs/reports/wave-0/accuracy.md, docs/timings.csv (timing rows).
- docs/decisions.md was read, not edited. Nothing committed.

## Commands
- Structure check: R-001 to R-206 all present, no duplicates, every row has all columns: passed.
- Product or tests run: none (nothing is built).

## Bugs
None.

## Open, not covered by any decision (details in requirements.md)
- G-36 device name matching; G-37 switching on an unclear command; G-38 face again on reload;
  G-39 face and voice test data; G-40 where the mock Google address is set;
  G-41 minimum clip length for the voice check; G-42 calendar title containing "on" or "at".
- G-38, G-39 and G-40 affect the contracts.

## Not tested
- Everything: no result is marked.
- Not checked against current docs: gmail.metadata (R-204), Google sign-in lifetime (G-25),
  InsightFace licence (R-206), Home Assistant on a bridge network (R-205).

## Questions
G-36 to G-42.
