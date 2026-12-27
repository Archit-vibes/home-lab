# w2-fix-ha: status of an unchanged WiZ device
**Task:** "is fan plug on" said "not responding" for a live, unchanged plug; the devices list showed it offline.
**Result:** fixed; passed with the real Home Assistant 2026.12.3 image and simulated WiZ, push off. No real device.
## Cause (not the one suspected)
- HA's WiZ coordinator does write the state after each poll (`always_update` is on).
- For an unchanged state, `core.py` moves `State.last_reported` but keeps the cached `as_dict_json`, so
  `GET /api/states` shows the old time. `POST /api/template` reads the live value.
- Probe: live plug, template time moves at the call and again about 0.35 s later; stopped plug, only at the call;
  `unavailable` after 13.7 s; `/api/states` time never moved.
## Change (differs from the decided approach, under its exception)
- A live device can be told from a dead one in about 3 s, so the second-report wait and `/api/template` stay, now
  reading the live time. "Trust what it shows" would have repeated a dead device's state until `unavailable`.
- Askers of the same entity share one check: each `update_entity` reports once by itself, which a second asker
  (dashboard and voice together) could take for a dead device's answer.
- The fake now freezes `/api/states` `last_reported` and answers 0.35 s after the refresh.
- Commit 8ea9c7a: `integrations/homeassistant/__init__.py`, `tests/fakes/homeassistant.py`,
  `tests/smarthome/test_routes.py`, `tests/smarthome/test_docker_homeassistant.py`, `docs/contracts.md` section 14.
- The stopped-plug docker test is unchanged and passes; no test waits for `unavailable`.
## Commands
- New tests on the old code: fake failed (with 6 others, on the new fake); docker unchanged-device, 2 of 2 failed.
- `pytest tests/smarthome skills/smarthome/tests -m "not docker"`: 98 passed.
- `pytest -m docker -n 0 tests/smarthome`: 15 passed.
- `scripts/check.py`: ruff, format, mypy, web lint, types, tests (217) and build pass; pytest 1603 passed,
  **8 failed**, 1 skipped.
- The 8 are in `tests/integration` (test_confirmations 7, test_connections 1; commands answered `unknown`). An
  untouched export of `main` (9ce2477) fails them too (9, one more in test_connections). Not mine, not fixed.
## Not tested
- A real WiZ device. A loaded laptop: if the first template read came over 0.35 s after the refresh, a live device
  would be called not responding, because its answer is already in that first reading.
