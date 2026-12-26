# Wave 2 quality test plan

Sources: [requirements](../../requirements.md), [contracts](../../contracts.md) sections 7, 8, 9, 11 and 14, [bugs](../../bugs.md).
Lock: anything with a model, Docker or port 8000 runs as `python scripts/machine_lock.py --name <agent> -- <command>`.
Starts after the wave 2 merge, on a worktree of that commit. Bug agents start together and do not see each other's findings.

## Who tests what
| Agent | Requirements and code | How, and with which test service |
| --- | --- | --- |
| test-unit | R-013, R-018, R-021, R-022, R-039, R-185, R-186, R-199; recorder, editor rules, daily backup files | pytest and vitest, fake clock, fake models |
| test-integration | R-029 to R-036, R-040, R-042 to R-046, R-113 to R-115, R-123, R-126 to R-131, R-133, R-188, R-200 | real app; mock Google (`compose.test.yaml`); real Home Assistant container with simulated WiZ light and plug; kill, stall, cut and bad replies |
| test-integration | R-119, R-120, R-122, R-124, R-205; R-007, R-010, R-011, R-135, R-138, R-144, R-145, R-147, R-148 | Docker, `docker inspect`, host listening sockets; fan is a test entity and labelled so |
| test-functional | R-019, R-020, R-047, R-051, R-080, R-085, R-086, R-094, R-095, R-098 to R-100, R-108 to R-110, R-121, R-192, R-194 | Edge, phone and laptop sizes, fake mic and camera, synthetic (Piper) speech; `session` and `sockets` limits lowered |
| accuracy | every wave 2 row; R-067, R-076, R-087, R-088, R-093, R-112, R-116, R-149, R-153, R-161, R-162, R-193, R-204, R-206 | own server; model tests with fetched face images and synthetic voices; current Google docs; outbound network blocked for R-149 |
| bug-security | R-068 to R-079, R-081, R-132, R-136, R-150 to R-153, R-184, R-191; attacks below | real container, marker strings, log and volume search |
| bug-logic | R-043 to R-045, R-070, R-071, R-134, R-138; races, time, restart and failure paths | fake clock, slow and failing fakes, real dropped connections through a TCP proxy |
| all finders | "contract fixed; recheck code" rows: BL-02 to BL-05, BL-22, BS-01, BS-03, BS-08 to BS-11, AC-03 to AC-06, AC-08 to AC-10; BL-07, BL-09, BL-17; BS-04 12 MP rule; re-rank BS-33, BS-36, BS-37; close BS-27 | each by its finder |

## D-063 harness change (test-integration reviews, bug-security attacks)
- Diff `tests/integration/harness.py` and `serve.py` since `wave-1`: signs in only through the real PIN route; no product bypass, no patched
  `authenticate` or middleware, no preset session row; no assertion, timeout or test weakened, skipped or renamed away.
- Add quality tests for locked behaviour with no session, an expired one and a made-up one: every HTTP route (list taken from the app, skill
  routes included) and every WebSocket message type refused, nothing changes, nothing pushed (R-068, R-191).

## Attacks to try
| Area | Attacks |
| --- | --- |
| Unlock and session | parallel PIN and face tries against the 5-try lock; restart and clock change during a lock; counts kept apart (D-047); expired, ended and forged cookie; `touch` reviving a dead session; GET, ping and rejected clips extending it; open socket after expiry, lock or `set_pin`; foreign `Origin` and `Host`; routes before ready; second container and `host.docker.internal`; cookie flags; PIN in logs, argv, history; scrypt cost as stated; headers-only requests taking the face or body room; oversized or endless unlock bodies |
| Enrolment | start without PIN or session; another session's id; finish after expiry or replaced enrolment; below minimum, over maximum; no face, two faces, huge or non-JPEG image; missing or odd `X-Source`; one mic's finish deleting the other's rows; finishes racing; abort, crash and model error leaving audio or images on disk or in the database |
| Voice | no profile, wrong voice, check error, timeout or missing model must run nothing; handler before the check passes; replayed and synthetic clips; spoken yes: short, recorded before the question, other voice; decompression and resample bombs; over 30 s; clip floods past `open_clips`; drop mid-upload; rejected transcript in history, logs or reply; audio header and frame mix between two replies; private reply audio on disk; large audio to a slow reader (BS-36, ping timeout) |
| Google sign-in | loopback listener bound wider than 127.0.0.1 on the host; callback with wrong or no `state`, no PKCE, second request, never arriving; code, token or secret in logs, git, image, backup or database; token file mode 0600; scopes widened; `JARVIS_GOOGLE_BASE_URL` set silently or by `.env`; `invalid_grant`, `invalid_client`, retry loops; mail or event text acting as a command or HTML |
| Also | backup carries no sessions and no token, mode 0600; skill routes need session and origin; HA token in logs or replies; device name acting on the wrong device; editor taking `yes`, `no` or a wake name |

## Run alone (lock, one at a time)
`models` tests (`scripts/test_models.py`), every Docker and Home Assistant run, port 8000, timing checks. Fake-model pytest and Edge tests may run side by side.

## What test evidence cannot prove (stays `not tested`)
| Needs | Rows |
| --- | --- |
| Archit, with iPhone and ProBook | R-066, R-082, R-083, R-091, R-092, R-101, R-105, R-111, R-141, R-165, R-195; also here: iPhone `audio/mp4` clips, camera, speech playback, Home Screen cookie |
| 3-4 other people | R-084 (face and voice cutoffs stay provisional), R-173 |
| Real Google account (Archit's yes) | R-117, R-118, R-160; real sign-in screen and token lifetime |
| Real WiZ device | R-125 (firmware may refuse local commands) |
| ProBook or second machine | R-139, R-140, R-143, R-146, R-158, R-163, R-166, R-167, R-169, R-172, R-198; Tailscale Serve |
