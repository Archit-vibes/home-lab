# Bugs

Wave 0, judged at `882922c`; line numbers are that commit's. C = `docs/contracts.md`. Owner `build` = build orchestrator. "seen" = quality reproduced it by running; "read" = design reading, nothing run. Status "fixed" = fix text seen at `e5434ab` and retested by the finder on paper.
Wave 1, judged at `179e4f0`; rows added then follow the wave 0 rows. Rows found in the retest of fix round 1 are last, highest first, with line numbers at `e677e60`.
Wave 2, judged at `362a837`; its new rows are last, highest first, with line numbers there. Open high: BS-38, AC-17.

| ID | Severity | File:line | Status | Owner | Problem and smallest fix |
| --- | --- | --- | --- | --- | --- |
| BL-01 | high | C:270 | closed | build | "not sure about that" saves a note ("note"/"not" score 85.7; seen). Add: "In a phrase with placeholders and only one fixed word, that word must match exactly." |
| BL-02 | high | C:116 | contract fixed; recheck code wave 4 | build | Restoring jarvis.db beside a leftover -wal brings the new schema and rows back (seen). "Stop the app, delete jarvis.db-wal and -shm, then restore." |
| BL-03 | high | C:362 | closed (eeb3840) | build | Voice enrolment on the second mic replaces the first mic's profiles (R-195; read). "Voice finish replaces only the profiles of the sources sampled." |
| BS-01 | high | C:368 | closed (eeb3840) | build | (= BL-12) Parallel PIN tries can all pass the 5-try limit (read). "Count the try and test the lock in one transaction before hashing; one PIN check at a time; success resets." |
| AC-01 | high | C:341 | closed | build | No route or screen listed all notes (R-026). Route and screen added at e5434ab; its owner and folder are only implied; code not built. |
| AC-02 | medium | C:518 | closed | build | Config, skills and personalities are in the image, so a restart changes nothing (R-004, R-162; read). "Compose mounts ./config, ./skills, ./personalities read-only." |
| AC-03 | medium | C:488 | closed (398eadb) | build | Google day bounds also return events running over from the day before (R-030; read). "Keep only events that start on that day (all-day: that cover it)." |
| AC-04 | medium | C:344 | closed (547542c) | build | The page cannot learn the configured 30 s recording limit (R-085; read). Add `"clip_seconds":30` to auth/status. |
| AC-05 | medium | C:524 | closed (71e56a8) | build | The last backup result has no storage or route (R-196; read). Add `"backup":{"at":"…Z","ok":true}` to stats and settings key `backup_last`. |
| AC-07 | medium | C:270 | closed | build | Words after a fixed phrase are not scored, so it can still run (R-017; read). "Input with words that no phrase word or placeholder takes is never a Match." |
| BL-04 | medium | C:489 | closed (398eadb) | build | An event since moved or renamed counts as saved on 409 (read). "Saved only if not cancelled and title and start are equal; else insert with a random id." |
| BL-05 | medium | C:489 | closed (398eadb) | build | Retry after a deleted then re-added event can duplicate it (read). "Fallback id = SHA-256 of title, start and n, for n = 1, 2, ..." |
| BL-06 | medium | C:297 | closed | build | A slow add can set its question after a newer command; a double yes can run twice (read). "A newer input voids older questions; yes removes the pending one before running." |
| BL-07 | medium | C:297 | closed (547542c) | build | A spoken yes answers a question asked after recording began (read). "A yes counts only for a question created before clip.start." |
| BL-08 | medium | C:378 | closed | build | (= BS-06) Close 4401/4403 before accept reaches the client as HTTP 403 (seen). "Accept, then close with the code, reading and sending nothing else." |
| BL-09 | medium | C:392 | closed (547542c) | build | Two replies can mix audio headers and binary frames (read). "A header and its frame are sent under one send lock." |
| BL-10 | medium | C:110 | closed | build | sqlite3 `with conn` and executescript leave half a failed migration (seen). "Explicit BEGIN, one execute per statement, never executescript." |
| BL-11 | medium | C:113 | closed | build | A skill skipped for a failed migration leaves health green, so no rollback (read). "Health is 503 if an installed skill's migration failed." |
| BL-14 | medium | C:245 | closed | build | "Drop punctuation" turns "Jarvis,note" into one word (read). "Punctuation separates words; punctuation between fixed words and free text is not part of it." |
| BL-17 | medium | C:299 | closed (547542c) | build | Clip length includes silence, so a lone yes often passes the 1.0 s rule (read). "clip_seconds is the duration of detected speech." |
| BS-02 | medium | C:312 | closed | build | Unbounded request bodies (seen). Sizes capped at e5434ab; still add "counted while streaming, also without Content-Length, before parsing". |
| BS-03 | medium | C:313 | closed (eeb3840) | build | Face unlock has no attempt limit (read). "Failed face tries count and lock like PIN tries, own counter; one face request at a time." |
| BS-04 | medium | core/audio.py:42 | closed (8eb1479) | build | Audio limit is tested after a whole frame is resampled: a 757-byte mp4 peaks near 1.8 GB (seen; decode() has no caller until wave 2). Refuse odd sample rates or test before resampling. 12 MP image rule: recheck wave 2. |
| BS-05 | medium | C:215 | closed | build | uvicorn logs exception messages (seen). Still add "the gate catches and does not re-raise, HTTP and WebSocket; uvicorn, asyncio and apscheduler records drop exception text"; list code `error` 500. |
| BS-07 | medium | C:173 | closed | build | Private words enter history through suggestion, unknown, BadArgs and event results (read). "These store no heard words for private or unknown input; events take private: true." |
| BS-08 | medium | C:482 | closed (398eadb) | build | Google sign-in's loopback port cannot be reached in the container (read). State the run command, bind 0.0.0.0 inside and publish 127.0.0.1:8765:8765. |
| BS-09 | medium | C:366 | closed (eeb3840) | build | Any live session can replace face and voice data for good (read). "Enrolment start needs the PIN; it belongs to its session; set_pin deletes all sessions." |
| BS-10 | medium | C:524 | daily copy closed (71e56a8); recheck code wave 4 | build | Backups carry embeddings, PIN hash and sessions off the machine (read). "Mode 0600, sessions removed, encrypted before leaving; pre-deploy backups rotate apart." |
| BL-24 | medium | scripts/check_secrets.py:39 | closed | build | (= BS-19, BS-23) Misses quoted passphrases, symbol or letter-only .env values, Bearer headers, URL passwords (seen). Widen the rules and add each case as a test. |
| BL-25 | medium | scripts/check_secrets.py:38 | closed | build | (= BS-18) Scan time is quadratic per line, 40,000 characters take 75 s (seen). Bound the repeats before the keyword; add a timed test. |
| BS-20 | medium | scripts/check_secrets.py:61 | closed | build | Media and documents judged by name: renamed photo or audio, screenshot .png, .pdf, .docx, .log pass (part seen). Check magic bytes; allow listed PNG paths only. |
| AC-06 | low | C:494 | closed (fe9f3c3) | build | No suggestion of a linked device name (R-188, D-037). "Otherwise nothing runs and the reply names the closest linked name." |
| AC-08 | low | C:483 | closed (398eadb) | build | Token refresh and wrong-secret replies unstated (R-129, R-130). "Refresh an expired token and retry once; invalid_client or HA 401 says sign-in failed." |
| AC-09 | low | C:299 | closed (547542c) | build | A short yes failing the voice check gets the rejection, not the tap prompt (R-199). "While a question is pending, a too-short clip gets the tap reply whatever the check says." |
| AC-10 | low | C:488 | closed (398eadb) | build | D-016 missing. "The question states the 60-minute length and the main calendar." |
| AC-11 | low | C:299 | closed | build | Say "Any other input, with or without a name, cancels it". |
| AC-12 | low | C:313 | closed | quality | auth/status is exempt but R-068 does not name it. Call it an unlock route in C and R-068. |
| AC-14 | low | docs/requirements.md R-081, R-184 | closed | quality | "No audio file in any volume" clashes with the reply audio cache. Say "no recorded audio". |
| AC-15 | low | docs/reports/wave-0/summary.md:7 | closed | top | Build part says "not pushed" and the requirements intro says every Result is empty; both stale. |
| BL-13 | low | C:249 | closed | build | Wake name has no word boundary or order (read). "Starts with the whole words of an entry; the longest wins." |
| BL-15 | low | C:121 | closed | build | phrase_key of "note {text}" equals "note text" (read). "phrase_key keeps {placeholders}." |
| BL-16 | low | C:127 | closed | build | A user phrase equal to a later built-in breaks seeding (read). "The user's row wins; skip and log." |
| BL-18 | low | C:277 | closed | build | "5 March" said that day and "29 February" undefined. "Today if the time is ahead, else next year; 29 February only in leap years." |
| BL-19 | low | C:272 | closed | build | "An exact match needs no margin." |
| BL-20 | low | C:99 | closed | build | db.execute inside db.transaction() hangs. "Inside a transaction use only the Transaction." |
| BL-21 | low | C:468 | closed | build | Name similarity was case-sensitive; e5434ab compares normalised texts. |
| BL-22 | low | C:524 | closed (71e56a8) | build | "backup.hour is in the config time zone." |
| BL-23 | low | C:4 | closed | build | Mixed-precision UTC strings sort wrongly (seen). "Whole seconds, YYYY-MM-DDTHH:MM:SSZ." |
| BL-26 | low | scripts/check_secrets.py:211 | closed | build | (= BS-21, BS-22) Branch names, git notes and UTF-16 without BOM are not scanned (seen). Scan them. |
| BL-27 | low | scripts/check_secrets.py:338 | closed | build | A finding in a non-cp1252 file name crashes the printout (seen). Write with errors="backslashreplace". |
| BL-28 | low | core/config.py:83 | closed | build | (= BS-16) min_digits 1, a million attempts, lock 0, negative limits accepted (seen). Add bounds. |
| BL-29 | low | core/config.py:152 | closed | build | (= BS-17) Origins not normalised; `:443`, capitals, user@, query, * accepted (seen). Normalise or refuse. |
| BL-30 | low | core/app.py:49 | closed | build | A 5,000-character path gives 500 (seen, Windows only; Linux not tested). |
| BS-11 | low | C:368 | closed (eeb3840) | build | scrypt cost unset. "n=2^15, r=8, p=1, maxmem 64 MB, 16-byte salt, constant-time compare; token 32 random bytes." |
| BS-12 | low | Dockerfile:40 | closed | build | Access log is on, against C section 5 (seen by bug-security). Add --no-access-log. |
| BS-13 | low | C:518 | contract fixed; recheck code wave 4 | build | Docker before 28 lets LAN hosts reach 127.0.0.1 ports; e5434ab covers only the stub period. "Deployment requires Docker Engine 28+; deploy.sh checks." |
| BS-14 | low | compose.yaml:18 | closed | build | No log rotation, pids_limit, no-new-privileges or cap_drop. Add them. |
| BS-15 | low | .dockerignore:3 | closed | build | Gitignored keys, tokens or databases under core/, config/, web/ enter the image. Exclude them. |
| BL-31 | medium | web/src/panels/command/conversation.ts:74 | closed (0c0edfb) | build | (= TU-01) A late reply to an older command removes Yes and No while the server still holds the question. Only a reply to a newer input may clear them. |
| BL-39 | medium | core/db/__init__.py:78 | closed (8eb1479) | build | (= TI-01) A transaction cancelled as it begins leaves the connection inside it; every later save is lost at stop. No shipped code does this yet; wave 2 PIN could. Roll back on cancel. |
| BL-40 | medium | core/app.py:168 | closed (db333f6) | build | A skill router startup hook that raises, or skills whose phrases start with both personality names, stop the whole app (R-008); a migration holding COMMIT leaves half its tables. Skip that skill. |
| BS-24 | medium | core/skills/loader.py:63 | closed (db333f6) | build | A skill folder named core shares core's migration record; from the second start the app never starts, even with the folder removed. Refuse the name. |
| BS-25 | medium | core/middleware.py:49 | closed (b3c8f43, 726599f) | build | No cap on connections or open bodies and no read timeout: 300 unfinished 5 MB requests held 1.8 of 3 GiB, none closed (OOM kill not seen). Limit concurrency and add a body timeout. |
| TF-01 | medium | web/src/panels/command/CommandView.tsx:24 | closed (0c0edfb) | build | After about 15 commands the text box, Yes and No are below the screen (phone and laptop). Scroll the list or keep the form in view. |
| AC-16 | low | core/matcher/scoring.py:28 | closed (2d42817) | build | Typed 'note ... and then' stores 'and then' (R-015, D-017 say only outer spaces go). Keep marks that have a space on both sides. |
| BL-32 | low | core/skills/loader.py:112 | closed (db333f6) | build | 'note {name}' is accepted beside 'note {text}', and then 'note buy milk' only suggests. Treat it as a duplicate phrase. |
| BL-33 | low | core/pipeline.py:311 | closed (2d42817) | build | If the history write fails, the reply is 500 although the action ran (a retry repeats it) or the question stays pending unseen. |
| BL-34 | low | core/history.py:16 | closed (2d42817, b3c8f43) | build | (= TU-03, TI-02, TI-03, BS-29) Text or a WebSocket id with a lone surrogate gives 500, a lost answer or a closed socket. Answer bad_request. |
| BL-35 | low | core/pipeline.py:292 | closed (2d42817) | build | A yes after the event time has passed still runs it (D-015). Recheck the time on yes (needed by wave 2 calendar). |
| BL-36 | low | core/matcher/scoring.py:37 | closed (2d42817) | build | 'write own books' and 'write town planning is hard' save a note; allowed by contracts section 6. Needs a decision: exact fixed words before free text. |
| BL-37 | low | core/matcher/daytime.py:39 | closed (2d42817) | build | '5th march', 'march 5th', '12 noon', '5.30 pm', 'next friday' are refused. Not in the contract list; speech-to-text output not tested. |
| BL-38 | low | skills/notes/handler.py:25 | closed (db333f6) | build | (= TU-02) read_count 0 says there are no notes; 'x' or null fails at run time. Check at start. |
| BS-26 | low | Dockerfile:43 | closed (b3c8f43) | build | FORWARDED_ALLOW_IPS=* in .env lets another container pose as loopback (403 becomes 200). Add --no-proxy-headers. |
| BS-27 | low | core/peers.py:30 | closed (eeb3840) | build | Any container on this computer reaches the unlocked app through host.docker.internal (Docker Desktop). Accept until wave 2 unlock. |
| BS-28 | low | core/logs.py:24 | closed (8eb1479) | build | warnings.warn and a thread exception write the full message, user words included, to the log. No shipped code does it. |
| BS-30 | low | .dockerignore:19 | closed (b3c8f43) | build | Key files, .p12, prod.env, database copies, photos and .npy under core/ or config/ enter the image; .gitignore misses some too. |
| BS-31 | low | core/middleware.py:76 | closed (b3c8f43) | build | No frame-ancestors or X-Frame-Options and no Cache-Control: no-store (absent, seen; clickjacking not tried). |
| BS-32 | low | core/middleware.py:70 | closed (b3c8f43) | build | Suspected, by reading: run outside Docker on Linux the router is the gateway and is trusted. |
| TF-02 | low | core/ws.py:111 | closed (b3c8f43) | build | A command over 13,000 characters is answered with an empty id, so its entry shows '...' for good. |
| TF-03 | low | README.md (plain uvicorn command) | closed (b3c8f43) | build | Windows without Docker: the server can hang on stop after a dropped connection (test-functional, 6 of 25; not reproduced by quality). |
| TI-04 | low | core/ws.py:110 | closed (b3c8f43) | build | 2,000 emoji sent as JSON escapes are too_large on the WebSocket but accepted over HTTP. Browsers send them unescaped. |
| TF-05 | medium | web/src/styles.css:54 | closed (29fce8e) | build | With the replies scrolled up, a sent command's reply stays out of sight, and Yes and No show without their question. Go to the end on send. |
| BL-41 | low | core/pipeline.py:208 | closed (29fce8e) | build | A failed active-name write (database locked over 5 s) answers 500, runs nothing and drops the pending question. Log it and go on. |
| BL-42 | low | core/skills/__init__.py:54 | closed (29fce8e) | build | A skill whose check_config raises SystemExit stops the app (contrived). Treat it like other exceptions. |
| BL-43 | low | core/commands.py:48 | closed (29fce8e) | build | A skill renaming a placeholder loses its phrase for good: the stale row blocks the new one. Let a row that no longer validates be replaced. |
| BL-44 | low | core/personalities/loader.py:108 | closed (29fce8e) | build | Fresh database, skill phrase `yuki report`: the Yuki personality is dropped instead of the skill. The personality wins (D-059). |
| BS-33 | low | core/main.py:54 | closed (29fce8e) | build | A client that sends and never reads is never timed out: 96 pipelining connections lock everyone out, health still passes. Add a write deadline. Re-rank when other devices can connect (wave 2). |
| BS-34 | low | web/src/api/socket.ts:198 | closed (29fce8e) | build | On close 1013 or 1011 the page reconnects every second for ever and Notes shows nothing wrong. Wait 10 s and say it is busy. |
| BS-35 | low | .gitignore | closed (29fce8e) | build | token.pickle, credentials, .netrc, .envrc, database dumps, logs, mail files, PDFs and some media still get into git and the image. Add those this project can produce. |
| TF-04 | low | web/src/panels/command/conversation.ts:111 | closed (29fce8e) | build | (= BL-45) The page treats a refused input as newer, the server never saw it: Yes and No vanish or never show, and a typed yes still runs the question. Server and page must agree. |
| TF-06 | low | web/src/styles.css:54 | closed (29fce8e) | build | From the 10th entry the list numbers are cut off at the left. |
| TF-07 | low | web/src/styles.css:58 | closed (29fce8e) | build | Phone on its side with a question open: the text box is partly or fully below the screen (reachable by scrolling). |
| TF-08 | medium | web/src/panels/command/conversation.ts:69 | closed (547542c); leftovers TF-11, TF-12 | build | After a lost connection Yes and No come back under a newer command without saying what they ask: Yes under 'land the capsule' launched (seen). If only the reply was lost, typed yes runs a question never shown. Show the question with the buttons. |
| TF-09 | low | web/src/screens/notes/watch.ts:27 | closed (71e56a8) | build | With the server full, 'Jarvis is busy.' replaces a notes list already shown, about 10 s after it opened (seen). Keep the list. |
| BL-46 | low | core/commands.py:51 | closed (71e56a8) | build | A deleted built-in phrase returns, enabled, when its skill renames a placeholder or action (seen; D-013). Older than round 2. Becomes medium once the wave 2 editor can delete: keep the replacement deleted. |
| BS-36 | low | core/main.py:215 | closed (547542c); at 10 kB/s a long third sentence is still lost (accepted) | build | A slow reader is cut against contracts section 7: 6 MB reply read at 10 kB/s with one 55 s pause, cut after 752 KiB (seen, container network). Smaller send buffer, and test with a real slow socket. |
| BS-37 | low | core/main.py:218 | closed (547542c) | build | WebSocket ping frames from a client that never reads grew the container from 60 to 1100 MiB of 3 GiB until the cut (seen, no OOM). Needs a hostile local program now; re-rank in wave 2. Abort past a write buffer cap. |
| BS-38 | high | core/images.py:16 | fixed (96f5df4), awaiting retest | build | One 2 MB progressive JPEG posted to /api/auth/face without a session keeps the face model's only thread busy for minutes (6 min 20 s seen; decode time grows with scan count, reproduced). Face unlock and auth/status wait. Refuse more than about 20 scans; status must not wait behind a photo. |
| AC-17 | high | core/voice/stt.py:57 | fixed (7b354b6), awaiting retest | build | Real speech-to-text drops the last name of the hint list: 'Yuki' heard in 20-22 of 52 synthetic clips, 51 with the order reversed (reproduced), so the name is mostly not heard. Hint a sentence such as 'Jarvis and Yuki are names.' |
| BL-47 | medium | core/pipeline.py:240 | fixed (ae2c097), awaiting retest | build | A voice clip still being transcribed when a newer add is typed replaces the newer question; typed yes then saves the older event while the page shows the newer one (seen). Order inputs by clip.end, not by when transcription ends. |
| TF-10 | medium | config/jarvis.yaml (voice_check.cutoff) | fixed (7b354b6), awaiting retest | build | A different synthetic voice passes the 0.75 cutoff and hears mail and calendar (finder: high; up to 0.80; my run 1 of 6). Needs an unlocked session, where typing works anyway. Cutoff is provisional: set it with real people (R-084) before relying on it. |
| TF-11 | medium | web/src/panels/command/conversation.ts:114 | fixed (ae2c097), awaiting retest | build | After a lost question, a second loss or a full server is not shown: 'Ask again' stays and Send is off (seen; R-086). Show the connection text whenever the socket is not open. |
| AC-18 | medium | core/matcher/scoring.py:155 | fixed (7b354b6), awaiting retest | build | Spoken calendar add almost never matches: 'add' is heard as Ad, at, had or runs into the title (2-3 of 32; 0 of 8 in my run); 'note' is heard as no or not. Fails safe. Accept listed mishearings for actions that ask for a yes, then judge with real voice. |
| TF-12 | low | web/src/panels/command/conversation.ts | fixed (ae2c097), awaiting retest | build | If only server-to-page traffic is lost, a typed yes on the same connection answers a question never shown (seen; D-064 as written allows it). Send the shown question's id with a typed yes. |
| BL-48 | low | integrations/google/events.py:175 | fixed (1060550), awaiting retest | build | With a DST time zone, a time in the spring-forward gap is saved an hour later and each repeat adds a copy (seen with Europe/London; default Asia/Kolkata is safe). Refuse a local time that does not exist. |
| AC-19 | low | core/main.py:167 | fixed (1060550), awaiting retest | build | Models load before logging is configured, so their info lines are lost in the real container (read; seen by accuracy). Configure logging first in build_app. |
| TU-04 | low | tests/core/test_fix1_edge_server.py:142 | fixed (b37afc3), awaiting retest | build | The stalling-body test failed once under -n 4 (passes alone, 6 of 6). Poll until a deadline. |
| BS-39 | low | tests/integration/test_connections.py:95 | closed | quality | The half-request test sent no cookie, got 401 and tested nothing. Fixed in this pass. |
