# w2-fix-ha2: a late first read must not call a live device silent
**Result:** fixed in 3db2c61; passed with a test service and with the real HA 2026.12.3 image and simulated WiZ. No real device.
## Change
- The suggested "ask once more if late" is in, but alone it fails when every read is late (the second ask is late too).
- So the baseline is now read before the refresh, and reads go out while the refresh is in flight (first at 50 ms,
  then every 250 ms). Alive = two new report times: the refresh's own and the device's answer.
- If only one new time was seen and its read arrived after 0.35 s, ask once more (2 s window). Unproven = not
  responding (R-123). An early read with no answer is not asked again, so a dead device is as quick as before.
- Files: `integrations/homeassistant/__init__.py`, `tests/fakes/homeassistant.py` (`late_read`, `stall`),
  `tests/smarthome/test_routes.py`, `docs/contracts.md` (section 14, Home Assistant).
## Measured (real HA, under the machine lock, laptop otherwise idle): first read arrival after sending the refresh
| device | tries | min / median / max | verdict | whole check |
|---|---|---|---|---|
| live plug | 20 | 60 / 76 / 79 ms | alive 20 of 20 | 0.58 s median |
| live light | 20 | 60 / 76 / 78 ms | alive 20 of 20 | 0.58 s median |
| stopped plug | 1 | 67 ms | silent | 2.82 s |
## Commands
- New tests (8 cases) on the old code: 4 failed (both live late-read cases, both all-of-HA-slow cases), 4 guards passed.
- Without the second ask: 1 failed (`stall`, live), so it is needed.
- `pytest tests/smarthome skills/smarthome/tests -m "not docker"`: 106 passed.
- `pytest -m docker -n 0 tests/smarthome`: 15 passed (before a line-wrap of the new test; no code change after).
- `scripts/check.py`: ruff, format, mypy, web lint, types, tests (217), build pass; pytest 1611 passed, 1 skipped,
  **8 failed** in `tests/integration` (confirmations 7, connections 1): same files and counts as the earlier report.
## Every read late (fake, 1 s)
- All of HA slow: a live device shows its real state, a dead one "not responding"; devices list under 10 s.
- Only the template reads slow, refresh not: nothing can be proven, so a live WiZ device is called not responding.
## Risks and not tested
- R-122: the dead-device list takes about 9 s with 1 s on every request (computed and test passed); above about
  1.25 s per request it would pass 10 s. Old code also passed 10 s when slow enough (about 2 s, computed).
- A check now sends up to 12 template reads per entity (8 more if asked again).
- As before, someone else refreshing the same entity during a check could pass for the device's answer.
- Not tested: a loaded or slowed real HA, the ProBook, a real WiZ device.
