# Wave 1 fix round 1 retest: security (bug-security), current main
Probes and output: `logs/fix1rt-security/`. Real container (project `fix1rtsec`, 3 GiB, 96 connections, 64 sockets), real uvicorn and headless Edge. Containers, volumes, network and images removed (build cache left, no prune).

## Retest
| ID | Verdict | Evidence |
| --- | --- | --- |
| BS-04 | closed | 757-byte 1 Hz files: AudioError, peak 49 MiB. 7999/192001 Hz refused; 8 kHz, 192 kHz, 8 channels, 3 h opus stay under 70 MiB; normal opus, AAC and FLAC decode. `jpeg_size`: size cases and 200000 mutations only raise ImageError. Both still have no caller: recheck wave 2. |
| BS-24 | closed | `core_name.py`: folder `core` skipped, three starts healthy. |
| BS-25 | closed (original); rest is BS-33 | 300 unfinished 5 MiB requests (plain and chunked): 6 held, peak 150 MiB, all closed within 60 s. Idle, partial and trickled headers closed at 10 s. 64 sockets then 1013, 4 open clips, 1 MiB + 1 byte frame closes 1009. No OOM, no restart, healthcheck passes while full. |
| BS-26 | closed | With `FORWARDED_ALLOW_IPS=*`, a second container gets 403 with X-Forwarded-For, Forwarded, X-Real-IP. |
| BS-28 | closed | Real uvicorn and variations (warnings, thread, `__del__`, un-awaited coroutine, task, callback, loggers): no marker in the log. |
| BS-30 | closed | Decoy build: every file of the original list stays out of the image and of git. No tracked file is newly ignored; only `skills/*/tests` is absent from the image (intended). Leftovers are BS-35. |
| BS-31 | closed | DENY, `frame-ancestors 'none'`, `no-store` on API, `no-cache` elsewhere, also on 403, 404, 413. |
| BS-32 | closed | No `/.dockerenv`: no gateway trusted (patched marker; native Linux not tested). |

## Can a normal user (phone and laptop) hit a limit? No, by a wide margin
Established connections on port 8000: 1 page 3 (1 after idle), 2 laptop + 2 phone tabs 4-8, 10 quick reloads 4, offline/online cycles 4, 16 tabs 16-18; all closed: 0. Caps: 96 connections, 64 sockets (one per tab).
- Published-port traffic, loopback included, arrives as the gateway, so phone and laptop share the 96; the 8 spare are only for the healthcheck. Tailscale Serve should look the same (not tested).
- Slow upload: 5 MiB in 45 s and 2 MiB in 55 s accepted, 5 MiB in 70 s cut at 60 s (needs about 0.7 Mbit/s).
- Wave 2: clips must be sent in frames under 1 MiB (the page sends no audio yet); 4 clips at once is enough for two devices.
- On 503 for an HTTP body the page would show "Jarvis is busy"; it sends commands over the socket, so this is rare. On 1013: see BS-34.

## New findings (reproduced)
- **BS-33 low**, `core/main.py:54-64`: a client that asks and never reads is never timed out. 96 connections, each pipelining 200 GETs of the JS file: all still open after 90 s, every host connection refused, healthcheck still passes so no restart. A second container can do it too (the cap applies before the Host and peer checks; with 96 held from one, a single health check from the host still passed once, so the from-host run is the proof). Needs a hostile client on this computer now, anyone who reaches the site from wave 2. Expected: a send/write deadline, or close connections whose write buffer stays paused; pause or refuse pipelining.
- **BS-34 low**, `web/src/api/socket.ts:198-217`: on close 1013 (also 1011) the backoff was already reset by `onopen`, so the page reconnects every 1.0 s for ever (30 sockets and 30 note reads in 30 s) and the Notes screen shows nothing wrong. It recovers by itself. Expected: treat 1013/1011 like 4403 (wait 10 s) and say it is busy.
- **BS-35 low**, `.gitignore`, `.dockerignore`: still get into git and the image (decoys): `token.pickle`, `credentials`, `.netrc`, `.envrc`, `env.prod`, `x.env.local`, `*.db_bak`, `*.sql.gz`, `backup.zip`, `*.log`, `*.csv`, `*.eml`, `*.mbox`, `*.pdf`, `.mov/.aac/.amr/.caf/.3gp`. Expected: add the ones this project could produce. `web/public/**` accepts any photo by design.

Note, not a new ID: 7 requests that send only headers (6 audio, 1 image, to the unlock route) use all 32 MiB of body room, so every other request with a body gets 503 for up to 60 s, repeatable. Accept, or count per route, when unlock exists (wave 2).

## Not tested
ProBook, native Linux, Tailscale, a real phone or LAN device, real sleep/wake (offline toggle only), memory with models loaded, the 90 s clip expiry, pending-commands cap, new skill refusal rules beyond the name `core` (bug-logic's area), `tests/`, browser suite.
