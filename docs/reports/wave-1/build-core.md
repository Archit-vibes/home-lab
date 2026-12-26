# Wave 1: Python side (build-agent "core")

**Result:** done. Branch `worktree-agent-ac5722824c1f72aeb`, commits f74d679, 85e71cf, be63420 (from e5434ab). Not merged or pushed.

## Files
`core/`, `skills/{notes,clock}/`, `personalities/{jarvis,yuki}/`, `integrations/__init__.py`, `tests/{core,fakes}/`,
`config/jarvis.yaml`, `Dockerfile`, `.dockerignore`, `pyproject.toml` (tool settings), `README.md`.

## Commands run
- `check.py --docker` at 85e71cf: all passed (ruff, format, mypy 63 files, pytest 402 passed 0 failed, eslint, tsc,
  vitest 6 passed, vite build, image build, speech imports and audio, healthy, health and page). Web is still the wave 0 page.
- After be63420: ruff, format, mypy and pytest (402 passed, 0 failed) rerun. Docker not rerun.
- Container at 85e71cf, typed over HTTP: time (IST), date, note, read notes worked; unknown Host and another container got 403;
  requests from the host arrive from the gateway (Docker Desktop) and pass. Own project, removed afterwards.
- Real uvicorn on 127.0.0.1:8765: HTTP and WebSocket worked; markers in an import error, event, route and query never
  reached the server output.

## Readings of the contract (please confirm)
- The matcher functions are methods of `app.state.matcher`; plus `owner(phrase)`. `Personalities` also has `avatar(id)`.
- The score is over all fixed words together, so in a long phrase one slip still runs ("pln x on monday at 9 am").
- A suggestion that points at a private action stores the phrase template, not what was typed.
- Duplicate built-in phrase: skills that already have commands load first, then folder order, so a new folder loses.
- Unreadable database: the app starts, health is 503, other `/api` answers `unavailable`. A newer core version refuses to start.
- WebSocket sends `audio.end` only when audio was sent or speech failed.
- "5 March" on 5 March with a past time is refused as past, not moved a year.
- Third-party log lines keep only logger, `module:line` and error type; uvicorn's "running on" line is gone too (WARNING level).

## Not tested
- The web page against this backend; a real browser; the ProBook; native Linux Docker (gateway rule tested with fakes).
- `audio.decode` on real phone or Chrome recordings (only clips made in the test). Cron events firing (only loading).
- README setup on a clean machine; `docker compose` restart behaviour.

## Risks for later waves
- `audio.decode` has no length cap; a 5 MB low-bitrate clip decodes fully before voice can reject it over 30 s.
- A 2,000-character input made to fit the calendar-style phrase can take 0.4 s on the event loop (this laptop).
- APScheduler counts cron weekdays from Monday = 0; skill authors should write names (noted in README).
- A private command mistyped so badly that it matches nothing is stored in history as typed.

## Bugs
No IDs assigned. No open failures known.
