# Wave 0: skeleton and secrets check (build-agent "skeleton")

**Result:** done; all three checks passed on 2026-12-26. Not merged or pushed. Commits 28b06a6, 5388843, 37c45c7, c380c96.
## Files
`pyproject.toml`, `requirements.lock`, `requirements-dev.lock`, `requirements-speech.lock`, `core/`, `config/jarvis.yaml`,
`web/`, `tests/{core,scripts}/`, `scripts/{__init__,check,check_secrets}.py`, `Dockerfile`, `compose.yaml`,
`.dockerignore`, `.env.example`, `README.md`, `.gitignore` (+`*.tsbuildinfo`).
## Commands run
- `python scripts/check.py`: 8/8 passed (ruff lint, ruff format, mypy 12 files, pytest 104 passed 0 failed,
  eslint, tsc, vitest 6 passed 0 failed, vite build). About 8 s.
- `python scripts/check.py --docker` (at 37c45c7, not rerun after c380c96): all passed. Image build (262 s first time, 19 s cached), speech imports
  (torch 2.16.0+cpu, no CUDA), speech audio preparation, container healthy, `GET /api/health` 200 and `GET /` 200,
  then removed. No jarvis container, volume, network or image was left. Docker build cache stays.
- `python scripts/check_secrets.py --all`: passed, 18 commits, 94 file versions, nothing found in existing history.
- Image: 2.8 GB, runs as uid 10001, `/app` holds only core, config and the built page.

## Bugs found and fixed (no IDs assigned)
- In the image, resemblyzer's audio code crashed: librosa loads lazily and numba had nowhere to write its cache.
  The import check alone passed. Fixed with `NUMBA_CACHE_DIR=/tmp/numba`; `--docker` now runs that code.
- After review (c380c96): default secrets check now covers all local branches, not only HEAD and tags; `tzdata` pinned.

## Not tested
- No speech model was loaded or run. In particular Resemblyzer's `torch.load` and any Piper, Kokoro or Whisper call.
- `docker compose up` under the real project name, restart behaviour, memory use under load, and `npm run dev`.
- Clean setup from the README on another machine; the dev lock was installed on Windows only.
## Secrets check limits
- Default mode trusts that commits on `origin` were already checked. Uncommitted files are not read.
- A PNG of a face is caught only by its name or folder. Unquoted secrets in source code (not env/yaml/text) are not caught.
- Any `*token*.json`, photo, audio, model or archive file is refused, also a harmless one (for example design tokens).

## Contract notes (contract not edited)
- Section 2: `Settings` has no field for `JARVIS_VERSION`; I added `version`. Without `JARVIS_DATA_DIR` it uses `./data`.
- Section 9's `create_app(settings, models, clock)`: only `settings` exists; wave 1 adds the others.
- Section 7: health does not yet check that skills have loaded (there is no loader).
- Section 1 names one lock file; there are three (runtime, dev, speech). `compose.test.yaml` is not made yet.
## For later waves
- `Dockerfile` and `.dockerignore` need lines for `skills/`, `personalities/`, `integrations/` when they exist.
- The container user has no home folder: model caches must point into `/models` (voice agent).
- Added beyond the named deps: `tzdata`, `numpy`, and dev-only `httpx2` (Starlette's TestClient now asks for it).
- TypeScript is 6.0.3 because typescript-eslint supports below 6.1. No face library.
