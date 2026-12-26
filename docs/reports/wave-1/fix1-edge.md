# fix1-edge (wave 1, fix round 1)

**Task:** BS-25, BS-26, BS-30, BS-31, BS-32, TF-02, TF-03, TI-04, BL-34 (WebSocket). **Result:** all fixed; TF-03 by a flag and a README note.

## What changed
- BS-25: `core.main:Connections` (cap, header deadline); body budget and timeout in `core/middleware.py`; socket, clip, command caps and clip deadline in `core/ws.py`; keys under `limits`; `--ws-max-size`; `memswap_limit: 3g`. uvicorn `--limit-concurrency` not used: it answers 503 to health and keeps silent connections.
- Arithmetic (MiB, held by clients): bodies 2x32, clips 2x4x5, frames (96+8)x1 = 208; app at rest measured 71; models 2048 (assumed). About 2.3 GiB of 3, leaving about 0.7 for inference.
- BS-26 `--no-proxy-headers`. BS-31 `X-Frame-Options: DENY`, `frame-ancestors 'none'`; `Cache-Control: no-store` on `/api`, `no-cache` on static files (kept, revalidated). BS-32 the system route table counts only with `/.dockerenv`.
- BS-30: both ignore files, any case: keys, env, tokens, secrets, databases and copies, photos, audio, `.npy`/`.npz`. Kept: avatars, `web/public/`, `docs/images/`. A new PNG elsewhere (e.g. in `web/src/`) is ignored and left out of the build.
- TF-02, TI-04: frames up to 1 MiB are parsed, so a long command gets `too_large` with its id. BL-34: `bad_request`, socket open.
- TF-03 (30 min limit kept): upstream [cpython#160429](https://github.com/python/cpython/issues/160429), fix merged Nov 2026 with backports opened for 3.14 and 3.15, none seen for 3.13. Confirmed: 3.13.6 here has the unguarded `shutdown()` before `server._detach` (read). Not confirmed: that this is what hangs the stop (the issue names no hang; not reproduced by me). README command uses `--loop asyncio:SelectorEventLoop` (test-functional: 0 of 25 hangs).

## Runs
- Before the fix, new tests and the TI ones: 51 failed, 18 passed (seen). Browser `-k too_long`: 4 failed, 2 passed.
- After: `pytest` 930 passed, 4 failed, none mine: notes read count zero, HTTP lone surrogate (2 tests), early transaction (TI-01). One matcher case failed once under load, passed in the next full run and alone.
- ruff, format, mypy pass. `pytest -m browser -k too_long`: 6 passed. README command started and answered health.
- Docker (project `jarvis-fix1-edge`, removed afterwards): image built and healthy; 15 decoy secret files absent from it, avatars present; swap limit equals 3 GiB.
- From the host: 80 unfinished 5 MB requests: 6 held, 74 refused or closed, memory 71 to 102 MiB, health 200. 100 sockets sending 5 MB clips: 4 clips open, 28 refused, 68 closed 1013, 97 MiB.
- Round 2: defaults raised to `connections` 96 and `sockets` 64 (were 64 and 32): one integration module keeps more than 32 sockets open on its shared server (4 errors, 1013, after the merge). The Docker figures above are from the old defaults; not re-run.

## Contract lines for docs/contracts.md (not edited)
- §2 `limits:` add `connections: 96, header_seconds: 10, body_seconds: 60, open_body_bytes: 33554432, sockets: 64, open_clips: 4, clip_open_seconds: 90, pending_commands: 256`.
- §7 Checks, add: "All bodies together are at most `open_body_bytes` (503 `unavailable`) and each arrives within `body_seconds` (400 `bad_request`); both close the connection. Over `connections` open (8 more for loopback) a new one is closed, as is one whose headers take over `header_seconds`. Responses refuse framing; `Cache-Control` is `no-store` under `/api`, else `no-cache`." In the stub bullet: "default gateway (trusted only inside a container)".
- §8, add: "A message over 1 MiB closes the socket (1009); the page sends audio in smaller frames. Over `sockets`: accepted, then closed 1013. Over `open_clips` or `pending_commands`, or a clip open past `clip_open_seconds`: `error` `bad_request`."
- §13: add `memswap_limit: 3g` and the flags `--http core.main:Connections --ws-max-size 1048576 --no-proxy-headers`.

## Not tested, risks
- Real models beside the caps, the ProBook, native Linux, a real phone over a slow link, the page's behaviour on 1013 or 503.
- BS-04 (audio decode, up to 2 GB) is separate and would still exceed the arithmetic above.
- A hostile local program can still fill connections, sockets or clip places and shut the user out until it stops; memory stays bounded.
