# Wave 1 quality: security (bug agent 2), main 179e4f0
Scripts and output: `logs/w1q-security/`. Docker Desktop 29.10.2 on Windows, own project `w1qsec`; containers, volumes, network and images removed.

## Retest of BS rows
| ID | Verdict | Evidence, or what must be rechecked |
| --- | --- | --- |
| BS-02 | closed | Container: chunked 200 MB to command, pin and face stops with 413; WS clip over 5 MB refused. Holding many bodies is new BS-25. |
| BS-05 | closed | Real uvicorn: raising route, handler, event, WS, streaming route, task: log has type and file:line only (`srv.py`). Other leak paths: BS-28. |
| BS-07 | closed | 26 inputs (`history_probe.py`): no private words for private or unclear-private input. Stored only where C allows (public first word, public action). |
| BS-12, BS-14 | closed | Container: query marker not in log; log 10m x 3, pids 512, NoNewPrivs 1, no capabilities. |
| BS-15 | closed | Decoy build: gitignored keys, tokens, .env, databases stay out. Key files nothing ignores get in: BS-30. |
| BS-20 | closed | Renamed photo, audio, pdf, docx, gzip, stray PNG, .log all caught (`media_probe.py`); `check_secrets.py --all` passes. Still pass: `x.log.1`, base64 image in SVG, one byte before a JPEG header. |
| BS-01, BS-03, BS-09, BS-11 | contract fixed | C:395-403 covers the original and parallel tries. Recheck wave 2 (unlock): counting before hashing, both locks, enrol PIN counted. |
| BS-04 | **still open** (medium) | `core/audio.py:42` resamples a whole frame before testing the limit (line 45). A 757-byte mp4 (FLAC, 1 Hz, one 4096 block) peaks at 1.8 GB, 32768 block 2.0 GB, on a 3 GB app (`decode_probe2.py 4096 1`). Expected: refuse odd rates or check before resampling. Long opus and PCM stop early. Not reachable until wave 2 calls `decode`. 12 MP image rule is text only: wave 2. |
| BS-08 | contract fixed | The `compose run -p 127.0.0.1:8765:8765` form reaches a test listener on host loopback. Recheck wave 2 (google) with the real sign-in. |
| BS-10 | contract fixed | Recheck wave 2 (dashboard backup; also VACUUM so deleted sessions do not stay in the file) and wave 4 (encryption). |
| BS-13 | contract fixed | No `deploy.sh` yet; recheck wave 4. |

## Stub reachability (reproduced in Docker)
Listens on 127.0.0.1:8000 only; host LAN addresses and ::1 refused. A container on the same network gets 403, also with X-Forwarded-For. Bad Host and Origin variants refused. Exceptions: BS-26, BS-27.

## New findings (reproduced unless marked)
- **BS-24 medium**, `core/skills/loader.py:63`, `loader.py:115`: a skill folder named `core` shares core's migration record. With `0001`, `0002`: its 0001 is silently skipped, and from the second start the app never starts again, even after removing the folder (`core_name.py`). With no migrations: health 503. Expected: refuse the name `core`.
- **BS-25 medium**, `core/middleware.py:49`, `core/ws.py:169`, `Dockerfile:43`: no cap on connections, open bodies or sockets, and no read timeout. 300+ unfinished 5 MB requests with `Content-Type: audio/webm` to `/api/auth/pin` held 2.58 of 3 GiB until the client was killed; 100 sockets with unfinished clips about 1.1 GiB. WS frames up to 16 MiB are accepted before the 5 MB/64 KiB tests. OOM kill not seen (suspected). `mem_limit` also leaves 3 GiB of swap. Expected: `--limit-concurrency`, `--ws-max-size`, a body timeout, one upload at a time. Only this machine today; anyone who can reach the unlock routes from wave 2.
- **BS-26 low**, `Dockerfile:43`, `compose.yaml` env_file: uvicorn trusts `FORWARDED_ALLOW_IPS` from `.env`. With `*`, a non-local container sending `X-Forwarded-For: 127.0.0.1` gets 200 instead of 403 (needs that setting; default is safe). Expected: `--no-proxy-headers`.
- **BS-27 low**, `core/peers.py:30`: any container on this computer, on any network, reads notes and runs commands through `host.docker.internal:8000` with `Host: 127.0.0.1` (arrives as the gateway). Docker Desktop only; native Linux not tested. Expected: accept until wave 2 and record it, or unlock.
- **BS-28 low**, `core/logs.py:24`: `warnings.warn` and an exception in a thread print the full message (user words) to the log, past the redaction. Shown with a test skill; no shipped code does it. Expected: capture warnings, set `threading.excepthook`.
- **BS-29 low**, `core/pipeline.py:343`: text with a lone surrogate (`"\ud800"`) gives 500 and nothing is saved; a WS `id` with one runs the command but never answers. Expected: 400.
- **BS-30 low**, `.dockerignore:19`: `id_rsa`, `id_ed25519`, `*.p12`, `*.pfx`, `*.PEM`, `TOKEN.JSON`, `prod.env`, `*.db.bak`, `secrets.yaml`, photos and `.npy` under `core/` or `config/` enter the image. `.gitignore` also misses `google_token.json`, `*.p12`, `prod.env`.
- **BS-31 low**, `core/middleware.py`: no `X-Frame-Options`/`frame-ancestors` or `Cache-Control: no-store`. Headers absent (seen); clickjacking the Yes button from another site is suspected.
- **BS-32 low, suspected** (by reading), `core/middleware.py:70`: run outside Docker on Linux, the "container gateway" is the LAN router, which is then trusted.

## Not tested
ProBook, native Linux Docker, a second LAN machine, Tailscale, real browser, backup and rollback (not built), face and voice models, rate of queued WS commands. `tests/` not re-run.
