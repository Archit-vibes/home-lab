# Bugs

Wave 0, judged at `882922c`; line numbers are that commit's. C = `docs/contracts.md`. Owner `build` = build orchestrator. "seen" = quality reproduced it by running; "read" = design reading, nothing run. Status "fixed" = fix text seen at `e5434ab` and retested by the finder on paper.

| ID | Severity | File:line | Status | Owner | Problem and smallest fix |
| --- | --- | --- | --- | --- | --- |
| BL-01 | high | C:270 | fixed, needs retest (3881866) | build | "not sure about that" saves a note ("note"/"not" score 85.7; seen). Add: "In a phrase with placeholders and only one fixed word, that word must match exactly." |
| BL-02 | high | C:116 | fixed, needs retest (38e299c; contract only, code later) | build | Restoring jarvis.db beside a leftover -wal brings the new schema and rows back (seen). "Stop the app, delete jarvis.db-wal and -shm, then restore." |
| BL-03 | high | C:362 | fixed, needs retest (38e299c; contract only, code later) | build | Voice enrolment on the second mic replaces the first mic's profiles (R-195; read). "Voice finish replaces only the profiles of the sources sampled." |
| BS-01 | high | C:368 | fixed, needs retest (38e299c; contract only, code later) | build | (= BL-12) Parallel PIN tries can all pass the 5-try limit (read). "Count the try and test the lock in one transaction before hashing; one PIN check at a time; success resets." |
| AC-01 | high | C:341 | fixed | build | No route or screen listed all notes (R-026). Route and screen added at e5434ab; its owner and folder are only implied; code not built. |
| AC-02 | medium | C:518 | fixed, needs retest (3881866) | build | Config, skills and personalities are in the image, so a restart changes nothing (R-004, R-162; read). "Compose mounts ./config, ./skills, ./personalities read-only." |
| AC-03 | medium | C:488 | fixed, needs retest (38e299c; contract only, code later) | build | Google day bounds also return events running over from the day before (R-030; read). "Keep only events that start on that day (all-day: that cover it)." |
| AC-04 | medium | C:344 | fixed, needs retest (38e299c; contract only, code later) | build | The page cannot learn the configured 30 s recording limit (R-085; read). Add `"clip_seconds":30` to auth/status. |
| AC-05 | medium | C:524 | fixed, needs retest (38e299c; contract only, code later) | build | The last backup result has no storage or route (R-196; read). Add `"backup":{"at":"…Z","ok":true}` to stats and settings key `backup_last`. |
| AC-07 | medium | C:270 | fixed, needs retest (3881866) | build | Words after a fixed phrase are not scored, so it can still run (R-017; read). "Input with words that no phrase word or placeholder takes is never a Match." |
| BL-04 | medium | C:489 | fixed, needs retest (38e299c; contract only, code later) | build | An event since moved or renamed counts as saved on 409 (read). "Saved only if not cancelled and title and start are equal; else insert with a random id." |
| BL-05 | medium | C:489 | fixed, needs retest (38e299c; contract only, code later) | build | Retry after a deleted then re-added event can duplicate it (read). "Fallback id = SHA-256 of title, start and n, for n = 1, 2, ..." |
| BL-06 | medium | C:297 | fixed, needs retest (3881866) | build | A slow add can set its question after a newer command; a double yes can run twice (read). "A newer input voids older questions; yes removes the pending one before running." |
| BL-07 | medium | C:297 | fixed, needs retest (3881866; hook only, voice side in wave 2) | build | A spoken yes answers a question asked after recording began (read). "A yes counts only for a question created before clip.start." |
| BL-08 | medium | C:378 | fixed, needs retest (3881866) | build | (= BS-06) Close 4401/4403 before accept reaches the client as HTTP 403 (seen). "Accept, then close with the code, reading and sending nothing else." |
| BL-09 | medium | C:392 | fixed, needs retest (3881866) | build | Two replies can mix audio headers and binary frames (read). "A header and its frame are sent under one send lock." |
| BL-10 | medium | C:110 | fixed, needs retest (3881866) | build | sqlite3 `with conn` and executescript leave half a failed migration (seen). "Explicit BEGIN, one execute per statement, never executescript." |
| BL-11 | medium | C:113 | fixed, needs retest (3881866) | build | A skill skipped for a failed migration leaves health green, so no rollback (read). "Health is 503 if an installed skill's migration failed." |
| BL-14 | medium | C:245 | fixed, needs retest (3881866) | build | "Drop punctuation" turns "Jarvis,note" into one word (read). "Punctuation separates words; punctuation between fixed words and free text is not part of it." |
| BL-17 | medium | C:299 | fixed, needs retest (3881866; hook only, voice side in wave 2) | build | Clip length includes silence, so a lone yes often passes the 1.0 s rule (read). "clip_seconds is the duration of detected speech." |
| BS-02 | medium | C:312 | fixed, needs retest (3881866) | build | Unbounded request bodies (seen). Sizes capped at e5434ab; still add "counted while streaming, also without Content-Length, before parsing". |
| BS-03 | medium | C:313 | fixed, needs retest (38e299c; contract only, code later) | build | Face unlock has no attempt limit (read). "Failed face tries count and lock like PIN tries, own counter; one face request at a time." |
| BS-04 | medium | C:415 | fixed, needs retest (38e299c; contract only, code later) | build | Clip and image limits apply after decoding (suspected). "Decoding stops past clip_seconds; images over 12 megapixels are refused from the header." |
| BS-05 | medium | C:215 | fixed, needs retest (3881866) | build | uvicorn logs exception messages (seen). Still add "the gate catches and does not re-raise, HTTP and WebSocket; uvicorn, asyncio and apscheduler records drop exception text"; list code `error` 500. |
| BS-07 | medium | C:173 | fixed, needs retest (3881866) | build | Private words enter history through suggestion, unknown, BadArgs and event results (read). "These store no heard words for private or unknown input; events take private: true." |
| BS-08 | medium | C:482 | fixed, needs retest (38e299c; contract only, code later) | build | Google sign-in's loopback port cannot be reached in the container (read). State the run command, bind 0.0.0.0 inside and publish 127.0.0.1:8765:8765. |
| BS-09 | medium | C:366 | fixed, needs retest (38e299c; contract only, code later) | build | Any live session can replace face and voice data for good (read). "Enrolment start needs the PIN; it belongs to its session; set_pin deletes all sessions." |
| BS-10 | medium | C:524 | fixed, needs retest (38e299c; contract only, code later) | build | Backups carry embeddings, PIN hash and sessions off the machine (read). "Mode 0600, sessions removed, encrypted before leaving; pre-deploy backups rotate apart." |
| BL-24 | medium | scripts/check_secrets.py:39 | fixed, needs retest (d6ec521) | build | (= BS-19, BS-23) Misses quoted passphrases, symbol or letter-only .env values, Bearer headers, URL passwords (seen). Widen the rules and add each case as a test. |
| BL-25 | medium | scripts/check_secrets.py:38 | fixed, needs retest (d6ec521) | build | (= BS-18) Scan time is quadratic per line, 40,000 characters take 75 s (seen). Bound the repeats before the keyword; add a timed test. |
| BS-20 | medium | scripts/check_secrets.py:61 | fixed, needs retest (d6ec521) | build | Media and documents judged by name: renamed photo or audio, screenshot .png, .pdf, .docx, .log pass (part seen). Check magic bytes; allow listed PNG paths only. |
| AC-06 | low | C:494 | fixed, needs retest (38e299c; contract only, code later) | build | No suggestion of a linked device name (R-188, D-037). "Otherwise nothing runs and the reply names the closest linked name." |
| AC-08 | low | C:483 | fixed, needs retest (38e299c; contract only, code later) | build | Token refresh and wrong-secret replies unstated (R-129, R-130). "Refresh an expired token and retry once; invalid_client or HA 401 says sign-in failed." |
| AC-09 | low | C:299 | fixed, needs retest (3881866; hook only, voice side in wave 2) | build | A short yes failing the voice check gets the rejection, not the tap prompt (R-199). "While a question is pending, a too-short clip gets the tap reply whatever the check says." |
| AC-10 | low | C:488 | fixed, needs retest (38e299c; contract only, code later) | build | D-016 missing. "The question states the 60-minute length and the main calendar." |
| AC-11 | low | C:299 | fixed, needs retest (3881866) | build | Say "Any other input, with or without a name, cancels it". |
| AC-12 | low | C:313 | open | quality | auth/status is exempt but R-068 does not name it. Call it an unlock route in C and R-068. |
| AC-14 | low | docs/requirements.md R-081, R-184 | open | quality | "No audio file in any volume" clashes with the reply audio cache. Say "no recorded audio". |
| AC-15 | low | docs/reports/wave-0/summary.md:7 | open | top | Build part says "not pushed" and the requirements intro says every Result is empty; both stale. |
| BL-13 | low | C:249 | fixed, needs retest (3881866) | build | Wake name has no word boundary or order (read). "Starts with the whole words of an entry; the longest wins." |
| BL-15 | low | C:121 | fixed, needs retest (3881866) | build | phrase_key of "note {text}" equals "note text" (read). "phrase_key keeps {placeholders}." |
| BL-16 | low | C:127 | fixed, needs retest (3881866) | build | A user phrase equal to a later built-in breaks seeding (read). "The user's row wins; skip and log." |
| BL-18 | low | C:277 | fixed, needs retest (3881866) | build | "5 March" said that day and "29 February" undefined. "Today if the time is ahead, else next year; 29 February only in leap years." |
| BL-19 | low | C:272 | fixed, needs retest (3881866) | build | "An exact match needs no margin." |
| BL-20 | low | C:99 | fixed, needs retest (3881866) | build | db.execute inside db.transaction() hangs. "Inside a transaction use only the Transaction." |
| BL-21 | low | C:468 | fixed | build | Name similarity was case-sensitive; e5434ab compares normalised texts. |
| BL-22 | low | C:524 | fixed, needs retest (38e299c; contract only, code later) | build | "backup.hour is in the config time zone." |
| BL-23 | low | C:4 | fixed, needs retest (3881866) | build | Mixed-precision UTC strings sort wrongly (seen). "Whole seconds, YYYY-MM-DDTHH:MM:SSZ." |
| BL-26 | low | scripts/check_secrets.py:211 | fixed, needs retest (d6ec521) | build | (= BS-21, BS-22) Branch names, git notes and UTF-16 without BOM are not scanned (seen). Scan them. |
| BL-27 | low | scripts/check_secrets.py:338 | fixed, needs retest (d6ec521) | build | A finding in a non-cp1252 file name crashes the printout (seen). Write with errors="backslashreplace". |
| BL-28 | low | core/config.py:83 | fixed, needs retest (3881866) | build | (= BS-16) min_digits 1, a million attempts, lock 0, negative limits accepted (seen). Add bounds. |
| BL-29 | low | core/config.py:152 | fixed, needs retest (3881866) | build | (= BS-17) Origins not normalised; `:443`, capitals, user@, query, * accepted (seen). Normalise or refuse. |
| BL-30 | low | core/app.py:49 | fixed, needs retest (3881866) | build | A 5,000-character path gives 500 (seen, Windows only; Linux not tested). |
| BS-11 | low | C:368 | fixed, needs retest (38e299c; contract only, code later) | build | scrypt cost unset. "n=2^15, r=8, p=1, maxmem 64 MB, 16-byte salt, constant-time compare; token 32 random bytes." |
| BS-12 | low | Dockerfile:40 | fixed, needs retest (3881866) | build | Access log is on, against C section 5 (seen by bug-security). Add --no-access-log. |
| BS-13 | low | C:518 | fixed, needs retest (38e299c; contract only, code later) | build | Docker before 28 lets LAN hosts reach 127.0.0.1 ports; e5434ab covers only the stub period. "Deployment requires Docker Engine 28+; deploy.sh checks." |
| BS-14 | low | compose.yaml:18 | fixed, needs retest (3881866) | build | No log rotation, pids_limit, no-new-privileges or cap_drop. Add them. |
| BS-15 | low | .dockerignore:3 | fixed, needs retest (3881866) | build | Gitignored keys, tokens or databases under core/, config/, web/ enter the image. Exclude them. |
