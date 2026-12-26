# Wave 1 fix round 2 retest: security (bug-security), tag wave-1
Task: retest BS-33/34/35, attack what round 2 changed. Real container (project `fix2rtsec`, port 8127), real Edge, real uvicorn; probes and output in `logs/fix2rt-security/`. No product code changed.
Docker: no lock script existed and `docker ps` was empty when I started; `scripts/machine_lock.py` appeared (03:31) just after my `up` (~03:28), so I ran **without the lock** until about 04:20. My containers, volumes, network and images are removed (build cache left); servers on 8121/8122 stopped.

## Retest
| ID | Verdict | Evidence (by running) |
| --- | --- | --- |
| BS-33 | closed (original); see BS-36 | 96 sockets pipelining 200 GETs, never reading: held at 56 s, all gone by 80 s, host health 200. 64 never-reading WebSockets sending commands: gone by 51 s. Trickle of 4 KiB/30 s: gone by 100 s. |
| BS-34 | closed | Full server, 5 tabs incl. phone size: one attempt each 10.0 s, "busy" on commands and Notes, all recover within 12.5 s. 62 held: 2 in, 3 busy, stable 45 s, then all in. 70 tabs: 64 open, 6 busy. Unreadable database (1011): 10 s, "Can't reach Jarvis", Notes "Jarvis is not ready." |
| BS-35 | closed | Decoy tree, git and Docker build: the named media, env, dump, archive, log, mail and pickle files stay out. `credentials` (no extension), `.netrc`, `*.csv`, `*.pdf` from my list still get in; the project makes none of them. No tracked file newly ignored; `NNNN_*.sql` migrations kept. |

## New findings (reproduced)
**BS-36 low, new with round 2**, `core/main.py:215,246-254`: a slow reader that keeps reading is cut (RST), against contracts section 7 ("is not cut").
- Steps: 3,000 notes of 2,000 characters (6 MB); `GET /api/skills/notes/items`, read at a fixed rate with pauses (`slow.py`).
- Container network, MTU 1500, no proxy: cut at 3 kB/s with no pause; 10 kB/s with one 55 s pause or repeated 45 s pauses. Fine: 20 kB/s steady, 50 kB/s with one 58 s pause; 30 s pauses still reading when the run ended (420 s).
- Through Docker Desktop's published port (its proxy buffers): 3 and 10 kB/s with 45/55 s pauses completed; 20 kB/s with 55 s pauses and 10 kB/s with a 58 s pause were cut near the end.
- Cause (inferred): progress shows only when the kernel takes more, in steps of about a third of its 512 KiB buffer. Suggest a much smaller `SO_SNDBUF` (64 KiB) or reading the kernel's unsent count, plus a test with a slow real socket.
- Impact now is small: the page bundle (228 KB) fits in the kernel buffer; it needs a reply over about 0.7 MB.

**BS-37 low, older than round 2** (uvicorn; round 2 now bounds how long), `core/main.py:218`: WebSocket ping frames are answered into an unbounded buffer.
- Steps: valid-Origin socket, never read, send 125-byte pings for 45 s (`pingflood.py`).
- One socket: memory 231 to 783 MiB, another run 1,051 MiB, of 3 GiB; freed when cut, about 80 s. No OOM or restart; accumulating wave after wave did not work (peak 1,061 MiB).
- A refused (other Origin) socket is closed at once, so a web page cannot do this. Needs a hostile local program now; in wave 2, with models loaded, memory is tighter.
- Suggest: abort a connection whose write buffer passes a cap (for example 32 MiB) in the `counted` write wrapper.

## Tried, no problem
- Dropping the question on refused input: other Origin gets 403 before it (22 of 22); HTTP and WebSocket bad inputs answer 400/404/413 as designed; 20,000 refused texts in 6 s, health fine, no error or input text in the log.
- Windows without Docker: 6 MB reply at 20, 50 and 500 kB/s completes.
- By design, not a bug: 96 readers taking about 6 kB/s each still held all host connections at 60 s (89 at 100 s, 37 at 220 s).

## Body limit (60 s)
Code unchanged by round 2, not rerun: a 2 MiB image needs about 35 kB/s and 5 MiB about 87 kB/s. No page route sends either yet; recheck with wave 2 unlock.

## Not tested
ProBook, native Linux host, Tailscale Serve, a real phone or real sleep/wake, wave 2 audio replies over a slow link (the 20 s ping timeout may close them; suspected only), memory with models, the test suite.
