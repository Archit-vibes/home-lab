# Wave 2 quality: bug-security (code at 362a837, real containers on 127.0.0.1:8121, project w2qsec)
Task: retest BS rows, run the test plan's attack table, attack the D-063 harness change. No product code changed.
**Result:** 9 of 9 retests pass, 1 new high bug (BS-38), 1 low test gap (BS-39). Voices synthetic, faces NASA, Google mocked.
## New bugs
**BS-38 high (reproduced).** One 2 MB progressive JPEG sent to `POST /api/auth/face` with no session holds the face model's only thread for 6 min 20 s at one full core. Meanwhile `GET /api/auth/status` (the page's first request) gets no answer and no face unlock works. PIN route, commands and health still answer, so the health check does not restart it.
- Why: `core/images.py:16` checks size only, not the number of scans; `core/auth/routes.py:107-110` then decodes it; `status` waits on the same one-thread executor (`routes.py:101-104`, `:126`, `core/models.py:64`).
- Repro: enrol a face; make a flat 4000x3000 grey progressive JPEG, repeat its last scan (26 bytes, about 75,000 times) to 2 MB; POST it as `image/jpeg` with the site's `Origin`; then GET status. Script: `logs/w2q-sec/a5.py`, `gen.py` (end).
- Should: refuse it at once, and status should never wait behind a photo. 5 such requests fit before the face lock, and again after each lock (suspected from the attempt limit: only one was timed). Page behaviour in a browser: not tried.
- Fix: count scans in `jpeg_size` and refuse over about 20; let `status` skip `load` once the model is loaded.

**BS-39 low (read; build reported it).** `tests/integration/test_connections.py:95-98`: `raw_request` sends no cookie, so the half-request case gets 401 and passes without testing anything. Line 86 fails for the same reason. Add the cookie.
## Retests (all passed on the real container)
| Row | Evidence |
| --- | --- |
| BS-01 | 40 parallel tries: 5 checked, 35 locked; still locked after restart; `clear_lock` opens it |
| BS-03 | 24 parallel wrong faces: 3 checked after 2 earlier, 21 locked; PIN still worked |
| BS-08 | documented `compose run -p 127.0.0.1:8765` command; callback from the host signed in; wrong or no `state` 404 |
| BS-09 | enrolment needs PIN; another session 404; `set_pin` ends sessions, open socket gets `locked` on next message |
| BS-10 | daily copy 0600, folder 0700, 0 sessions and no session ids, no Google tokens (wave 4 encryption not built) |
| BS-11 | stored `scrypt$32768$8$1`, 16-byte salt; only the token's SHA-256 stored |
| BS-27 | second container through `host.docker.internal`: 403, or 401 with forged `Host`; only status and PIN try open |
| BS-36 | reader at 20 kB/s (200 s) and 10 kB/s (250 s) with a 55 s pause: not cut; end of the long reply not reached |
| BS-37 | ping flood cut after 0.2 s (1 socket) and 2.5 s (16); memory peak 557 MiB; 1 MiB text flood peak 556 MiB |
## Attacks that found nothing
- 27 routes (and with a trailing `/`) and the socket with no, forged, hash-as-token, ended and expired cookie: 401 / 4401.
- Foreign or no `Origin`, foreign `Host`: refused. GET, ping and empty clip do not extend. Cookie flags right, `Secure` on https.
- Oversized and chunked unlock bodies; 80 headers-only requests: PIN and commands still answered.
- Enrolment: bad source, no face, two faces, PNG, huge, truncated, over max, 6 racing finishes (one saved), cancel, replace. No image or audio bytes in database, backup or volumes; `/tmp` empty of files.
- Voice: no profile, 3 other voices and a timed-out check ran nothing and stored no words; other voices' "yes" refused.
- Logs of the runs: no PIN, note words, event names, tokens, client secret, HA token or OAuth code. Token file 0600.
- Image holds no tests, keys, databases or `.env`; 127.0.0.1 ports only; mem 3 GiB, 4 CPUs, caps dropped, log rotation.
- D-063 diff: only `harness.py`, real PIN route, no bypass, no assertion or timeout weakened. `check_secrets --all` passed.
## Observed, not filed
A replay of the owner's synthetic clip is accepted (no liveness check is designed).
## Not tested
Clock change during a lock; model crash mid-enrolment; `invalid_grant`, `invalid_client` and loops in the container; HA with a valid token or devices; owner's spoken yes recorded before the question; tracked quality tests for locked routes (none written); real people, Google, iPhone, ProBook. Scripts and logs: `logs/w2q-sec/`.
