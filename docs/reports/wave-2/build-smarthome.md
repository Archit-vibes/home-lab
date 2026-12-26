# Wave 2 smart home (w2-smarthome)

Task: bridge network trial (D-033, R-205), WiZ signing research (R-125), smart home skill (phase 6).

## Trial: the bridge network works (passed with the real Home Assistant, simulated WiZ)
HA 2026.12.3, bridge network, `127.0.0.1:8123` only, light and plug added by container IP through HA's WiZ integration.
On, off, brightness, colour temperature and a change made outside HA worked with push on and push off.
- Outside change seen at once with push, after 14-15 s without. A real device cannot push to a bridge address (inference).
- `update_entity` returns at once and `turn_on` of an unavailable entity returns 200. So Jarvis reads back, and for WiZ
  waits for a second `last_reported` (needs `POST /api/template`; request 3).
- Stopped plug: HA marks it unavailable after about 26 s (push off) or 44 s (push on).
- HA memory about 400 MiB of 1 GiB, idle, two simulated devices (D-045; ProBook not measured).

## Result
Built: `integrations/homeassistant/`, `skills/smarthome/`, `web/src/{screens,panels}/devices/`, `homeassistant` in
`compose.yaml` (profile `smarthome`; not privileged, 6 capabilities, `no-new-privileges`, 1g, cpuset 0-3), simulators in
`compose.test.yaml` (push off by default), `tests/fakes/{wiz,homeassistant}.py`, `tests/smarthome/`,
[setup guide](../../home-assistant-setup.md), [signing research](../../research/wave-2-wiz.md). Commits 31c1fb8, f36916f.
Signing: no released HA passes the key; two HA pull requests are open. An app setting is reported to help, not reliably.

Bugs: AC-06 `skills/smarthome/tests/test_commands.py::test_another_name_switches_nothing_and_names_the_closest`;
AC-08 `...::test_a_wrong_token_says_sign_in_failed_and_is_tried_once` and
`tests/smarthome/test_routes.py::test_a_wrong_token_on_the_screen`.

## Commands run
- `scripts/check.py` as committed: ruff, format, mypy, web lint, types, 142 web tests, build pass; pytest 1218 pass,
  **18 fail**: core tests that expect only `jarvis` in compose and only clock and notes skills (requests 1, 4).
- The same with those three lines changed (then restored): 1235 pass, 1 fail,
  `test_fix1_edge_server.py::test_a_body_that_stalls_is_refused_and_its_room_freed`; passed alone (timing under load).
- `pytest -m docker -n 0 tests/smarthome`: 13 pass (real HA, simulated WiZ, pywizlight 0.6.7 inside its container;
  stopped plug; stopped HA). Fan: a test entity in the fake HA only, never a real HA `fan`.
- Devices screen and panel in Edge at 390 px against the fake HA: add, duplicate refused, outside change shown in 4.9 s,
  remove, no page errors. `scripts/check_secrets.py`: pass.

## Not tested
Real WiZ device; the `jarvis` image talking to HA (only another container on that network); the setup guide clicked by
hand; the ProBook; spoken commands; `scripts/check.py --docker` and `--browser`.

## Risks
- With push on (simulator only), "is X on" can repeat the old state for up to about 44 s after a device loses power.
- On a very slow HA the WiZ fresh-state wait could miss the report and say "not responding" (not seen).
- With HA down the devices list shows every device offline; only the Devices screen says why.

## Questions
`logs/w2-smarthome/request.md` 1-4: two need edits to `tests/core`, one a line in contracts section 14.
