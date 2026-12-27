# Wave 2: google (w2-google)

**Task:** Google client and sign-in, calendar and mail skills, mock Google, compose test service, setup guide.
Round 2: merge `main` (no conflicts), fix broken mail headers, check the test plan's "Google sign-in" row.
**Result:** all Google results are **passed with a test service**; no real Google account or endpoint was used.
**Needs you:** `compose.yaml` line so `.env` cannot set the base URL (`logs/w2-google/request.md`, request 2).

**Files:** `integrations/google/`, `skills/{calendar,mail}/`, `tests/google/`, `tests/fakes/google_{server,signin,app}.py`, `compose.test.yaml`, `docs/google-setup.md`.

## Commands, round 2
| Command | Result |
| --- | --- |
| ruff check, format --check, mypy | passed (143 files) |
| pytest | 1345 passed, 19 failed: 18 shipped-skills tests (dashboard's fix), 1 integration test below |
| `tests/integration/...::test_a_command_finishes_once_after_its_request_is_lost` | fails alone, also on a plain copy of `main` |
| check_secrets.py | passed |
| real sign-in command in the container, port published, browser step from the host | signed in; token 0600; removed after |
| compose trial of the skills (round 1, before unlock) | passed; not repeated with a session |

## Bugs (`skills/calendar/tests/test_calendar.py` unless named)
AC-03 `..only_what_starts_today..`; BL-04 `test_409_counts_only..`; BL-05 `..not_duplicated_by_a_retry`;
BS-08 `test_signin.py::test_every_interface_only_in_a_container`; AC-08 `test_client.py` expired, refused, wrong secret;
AC-10 `test_add_asks_first..`. Broken header: `skills/mail/tests` `..cannot_be_decoded..` (2 cases fail without the fix).

## Attacks checked ("Google sign-in" row), each with a test
- Listener: 127.0.0.1 on the host, every published port; callback with wrong or no `state`; no PKCE refused by the mock;
  second answer ignored and listener closed; never arriving; silent or trickling connection; Ctrl-C.
- Code, token, secret: not printed or logged, not in the database; token file ignored by git and the image; 0600.
- Scopes; base URL from `.env`; `invalid_grant`, `invalid_client`, retry loops; mail text as command or HTML.
- **Fixed:** trickling connection held the listener past its time limit; Ctrl-C left the command waiting (fix tested, old
  hang not reproduced); a wider granted scope was saved; `.env` could point Google calls at any host.

## Choices to know
- Replies cap: 20 events then "And N more"; titles and subjects cut at 200 characters, on one line.
- A test service must be loopback or a compose name; `compose.test.yaml` keeps `/data` on `jarvis-test-data`.
- Mock control: `GET`/`POST /_mock`, not published. Token error bodies and metadata refusal wording are assumed.

## Not tested
- Real Google: consent, Personal mode with `gmail.metadata`, real error bodies; `ssh -L`; the setup guide; Linux host.
- Backup file contents (dashboard's backup is not on `main`; only the database was searched). The "test service" badge.
