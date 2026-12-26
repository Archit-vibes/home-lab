# Wave 2: google (w2-google)

**Task:** Google client and sign-in, calendar and mail skills, mock Google, compose test service, setup guide.
**Result:** built. All Google results are **passed with a test service**; no real Google account or endpoint was used.
**Blocking:** full suite has 18 failures in `tests/core` until `shipped_skills` changes (`logs/w2-google/request.md`).

**Files:** `integrations/google/`, `skills/calendar/`, `skills/mail/`, `tests/google/`, `tests/fakes/google_{server,signin,app}.py`,
`compose.test.yaml` (`mock-google`, `jarvis` overrides), `docs/google-setup.md`.

## Commands run
| Command | Result |
| --- | --- |
| ruff check, ruff format --check, mypy | passed (122 files) |
| pytest (as committed) | 1223 passed, 18 failed |
| pytest with the requested `shipped_skills` change applied temporarily, then reverted | 1242 passed, 0 failed (2 tests since changed) |
| pytest skills/calendar skills/mail tests/google | 101 passed |
| check_secrets.py | 2 findings, both in commit ca1de858 (smart home files, not mine); none in mine |
| compose trial (`-p w2-google`, under the lock, removed after) | healthy; sign-in, reads, add, offline as expected; token 0600; no marker text in log |
| real sign-in command with `-p 127.0.0.1:8765:8765`, browser step from the host | "Signed in to Google" |

## Bugs
| ID | Test (in `skills/calendar/tests/test_calendar.py` unless named) |
| --- | --- |
| AC-03 | `test_today_lists_only_what_starts_today_or_covers_it` |
| BL-04 | `test_409_counts_only_for_the_same_live_event` |
| BL-05 | `test_deleted_and_added_again_is_not_duplicated_by_a_retry` |
| BS-08 | `tests/google/test_signin.py::test_every_interface_only_in_a_container`, `test_client.py::test_in_the_container_the_reply_gives_the_compose_command`, port run above |
| AC-08 | `tests/google/test_client.py`: `..expired_token..`, `..refused_token_is_refreshed_once..`, `..wrong_client_secret..` |
| AC-10 | `test_add_asks_first_and_saves_once_on_yes` |

## Choices to know
- Replies cap: 20 events then "And N more"; titles and subjects cut at 200 characters, on one line.
- `compose.test.yaml` puts `/data` on `jarvis-test-data`, so a mock sign-in never lands in the real volume.
- Mock control for testers: `GET`/`POST /_mock` (faults, expire, revoke, seed); not published to the host.
- The mock's token error bodies and gmail.metadata refusal wording are not documented by Google (RFC 6749 and assumption).

## Not tested
- Real Google: consent, Personal mode with the restricted `gmail.metadata` scope, real error bodies, `ssh -L` route.
- The setup guide was not run. Linux host. The `test service` badge on the page (unlock/web work).
