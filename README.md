# Jarvis

A voice-operated website for one person: fixed commands, no LLM, CPU only, in Docker. Design: `docs/design.md`.
State: wave 2 built. Commands work by text or by voice, behind a PIN or face unlock, with calendar, mail and smart
home skills, a command editor, history, server figures and a daily backup. Tried with test services and synthetic voices
only: not yet with a real Google account, a real WiZ device, real people, an iPhone or the ProBook. `deploy.sh` and the
off-machine backup are written; installing on the ProBook is in `docs/deploy.md`. The app is published on this machine only (`127.0.0.1`).

## Setup

Needs Python 3.13, Node 22.13 or newer, and Docker with Compose.

```sh
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install --no-deps -r requirements-dev.lock
npm ci --prefix web
cp .env.example .env          # optional; every value may stay empty
```

The speech packages are installed only in the Docker image.

## Run

```sh
npm run build --prefix web
# The same flags as the Dockerfile, plus the event loop (see below). http://127.0.0.1:8000
uvicorn core.main:build_app --factory --http core.main:Connections --ws-max-size 1048576 --ws-ping-timeout 120 --no-proxy-headers --no-access-log --loop asyncio:SelectorEventLoop
# or in Docker
JARVIS_VERSION=$(git rev-parse --short HEAD) docker compose up -d --build
```

Docker Engine 28 or later is needed: older ones let LAN hosts reach ports published on 127.0.0.1. Compose mounts
`config/`, `skills/` and `personalities/` read-only, so a change there needs only `docker compose restart`.

Keep `--loop asyncio:SelectorEventLoop` on Windows without Docker. With Python's default loop there the server sometimes
hung on stop after a dropped connection; with this one it did not. The likely cause is a fault in Python
([python/cpython#160429](https://github.com/python/cpython/issues/160429), patched for newer versions, no patch seen
for 3.13), though that is not proven. If a server hangs, press Ctrl+C again or end the process. Linux and the Docker
image are not affected.

The limits on connections, bodies, sockets and recordings are under `limits` in `config/jarvis.yaml`. Compose gives
the app 3 GB and no swap: a container that passes it is killed and restarted.

Settings are in `config/jarvis.yaml`; secrets go in `.env`, which is never committed. `npm run dev --prefix web`
serves the page with live reload and passes `/api` to port 8000.

## First use

In Docker, once: fetch the models into their volume (pinned, checked by SHA-256, about 250 MB) and set the PIN.

```sh
docker compose run --rm jarvis python -m core.voice.fetch
docker compose run --rm jarvis python -m core.auth.fetch
docker compose restart jarvis
docker compose exec jarvis python -m core.auth.set_pin     # asks twice; also ends every session
docker compose exec jarvis python -m core.auth.clear_lock  # after too many wrong tries
```

Face and voice are then enrolled in the page's set-up screen. Calendar and mail need your own Google client
([docs/google-setup.md](docs/google-setup.md)). Smart home needs Home Assistant, the compose profile `smarthome`
([docs/home-assistant-setup.md](docs/home-assistant-setup.md)). A backup can be made by hand with
`docker compose exec jarvis python -m core.dashboard.backup`.

## Skills and personalities

A skill is a folder in `skills/` with `skill.yaml`, `handler.py` and, if it needs them, `routes.py`, `migrations/`
and `tests/` (docs/contracts.md section 4). A personality is a folder in `personalities/` with `personality.yaml` and
`avatar.png` (section 10). Both are read at start; a broken one is skipped and logged by folder name.

The log never holds exception messages: it shows the error type and `file:line`. In a `cron` event, weekdays are
safest by name (`mon`), because APScheduler counts them from Monday, not Sunday.

## Check

Run these with the `.venv` Python (activate it as in Setup, or call it by path):

```sh
python scripts/check.py            # ruff, mypy, pytest, web lint, types, tests and build, in parallel
python scripts/check.py --docker   # also builds the image, starts it, asks for health and removes it
python scripts/check.py --browser  # also runs the browser tests, on the page its web build made
```

`--docker` needs port 8000 free. Run it on its own. `--browser` needs what the browser tests below need; it is slower
than the plain run, but quicker than running the two one after the other.

Browser tests use the running site at iPhone and laptop size. The checks above leave them out unless asked:

```sh
python -m pytest -m browser
```

Setup already installed what they need. They build the page, start their own servers on free ports with temporary
data, and use the installed Microsoft Edge, so no browser is downloaded. Without Edge, run `playwright install chromium`
once and set `JARVIS_TEST_BROWSER=chromium`. The iPhone size is Chromium with the phone's screen and touch, not Safari.

The tests that load real models run in the app's image, and take the machine lock themselves:
`python scripts/test_models.py`. Anything else that uses Docker, a model or port 8000 while others work goes through
`python scripts/machine_lock.py --name <you> -- <command>`.

## Before every push

```sh
python scripts/check_secrets.py          # commits on any local branch or tag that are not on the remote yet
python scripts/check_secrets.py --all    # all of history
```

Do not push if it reports anything. It names the commit, file, line and rule, never the value. A value that was
committed stays in history after it is deleted, so rewrite the unpushed commit and change the secret.

## Changing a dependency

Edit `pyproject.toml`, then rebuild the lock files with [uv](https://docs.astral.sh/uv/):

```sh
uv pip compile pyproject.toml --universal --python-version 3.13 --no-header -o requirements.lock
uv pip compile pyproject.toml --extra dev --universal --python-version 3.13 --no-header \
  -c requirements.lock -o requirements-dev.lock
uv pip compile pyproject.toml --extra speech --python-version 3.13 --python-platform x86_64-unknown-linux-gnu \
  --no-header -c requirements.lock --extra-index-url https://download.pytorch.org/whl/cpu \
  --index-strategy unsafe-best-match -o requirements-speech.lock
```

For the web, `npm install <name>@<version> --prefix web` writes exact versions and `package-lock.json`.
