# Wave 0 bug-logic (commit 882922c). C = contracts.md. "ran" = reproduced; "paper" = design reading only. Steps: logs/w0q-logic.md
BL-01 high C:270 (ran) "note" fuzzy-matches "not" at 85.7, so "not sure about that" saves a note. Fix: "A fixed word of four letters or fewer must match exactly."
BL-02 high C:116 (ran, SQLite) Rollback: restoring jarvis.db beside a leftover -wal brings the new schema and rows back. Fix: "stop the app, delete jarvis.db-wal and -shm, then restore."
BL-03 high C:362 (paper) finish replaces all voice profiles and an enrol id stays on one device, so the second mic wipes the first (R-195). Fix: "Voice finish replaces only the profiles of the sources sampled."
BL-04 high C:489 (paper) 409 + existing event counts as saved even if it was since moved or renamed in Google: nothing at the asked time. Fix: "saved only if not cancelled and title and start equal; else insert with a random id."
BL-05 medium C:489 (paper) Delete an event, add it again, lose the reply, retry: a second random id makes a duplicate. Fix: "fallback id = SHA-256 of title|start|n, n = 1, 2, ..."
BL-06 medium C:297 (paper) A slow add can set its question after a later command, so "yes" confirms a stale one; double yes can run twice. Fix: "a newer input voids older questions; yes removes the pending one before running it."
BL-07 medium C:297 (paper) A spoken "yes" answers whatever is pending when it arrives, even a question asked after recording began (two tabs). Fix: "a yes counts only for a question created before clip.start."
BL-08 medium C:378 (ran) Closing 4401/4403 before accept reaches the client as HTTP 403, no code, so the page cannot tell locked from bad origin. Fix: "accept, then close with the code."
BL-09 medium C:392 (paper) Concurrent commands can interleave one audio header with another's binary frame. Fix: "header and frame are sent under one send lock."
BL-10 medium C:110 (ran) Python sqlite3 `with conn` and executescript leave DDL behind after a failed migration. Fix: "explicit BEGIN, one execute per statement, never executescript."
BL-11 medium C:113 (paper) A skipped skill (failed migration) still counts as loaded, so health passes and no rollback. Fix: "health is 503 if any installed skill failed."
BL-12 medium C:345 (paper) Parallel PIN posts all read pin_failed before hashing and pass the 5-try lock. Fix: "count the attempt in one transaction before checking the PIN."
BL-13 medium C:249 (paper) Wake name "starts with" has no word boundary ("Yukiko..." calls Yuki) and overlapping names have no order. Fix: "starts with the whole words of ...; longest name wins."
BL-14 medium C:245 (paper) "drop punctuation" turns "Jarvis,note" into "jarvisnote", and punctuation after a fixed word ("Note, buy milk") may stay in the text. Fix: "punctuation separates words; punctuation between fixed words and free text is not part of it."
BL-15 medium C:121 (paper) Dropping punctuation makes phrase_key of "note {text}" equal "note text". Fix: "phrase_key keeps {placeholders}."
BL-16 medium C:127 (paper) A user phrase equal to a new built-in breaks the unique phrase_key at seeding: crash or lost skill. Fix: "the user's row wins; skip that one phrase and log."
BL-17 medium C:299 (paper) clip length includes silence around the taps, so a lone "yes" will usually exceed 1.0 s (D-008). Fix: "clip_seconds is the duration of detected speech."
BL-18 low C:277 (paper) "5 March" said later that day, and "29 February": refused or next year is undefined. Fix: "today if the time is ahead, else next year; 29 February only in a leap year; question shows the year if not current."
BL-19 low C:272 (paper) Unclear whether margin applies to an exact match (a fuzzy 96 is within 5). Fix: "an exact match needs no margin."
BL-20 low C:99 (ran) db.execute inside db.transaction() hangs on a non-reentrant lock. Fix: "inside a transaction use only the Transaction."
BL-21 low C:468 (ran) ratio is case-sensitive: "yuki"/"YUKI" = 0. Fix: "compare normalised names." (Sound comparison is D-044, not reported.)
BL-22 low C:524 (paper) backup.hour has no stated time zone; the container default would be UTC, not IST. Fix: "in the config time zone."
BL-23 low C:4 (ran) UTC strings with and without fractions sort wrongly as text. Fix: "whole seconds, YYYY-MM-DDTHH:MM:SSZ."
BL-24 medium scripts/check_secrets.py:39 (ran) Quoted values with spaces, .env values with !@&, values starting $ or containing "example", letters-only, Bearer headers, user:password URLs, "ENV NAME value" all pass.
BL-25 medium scripts/check_secrets.py:38 (ran) Quadratic regex: one 40,000-character line takes 77 s; a long minified or base64 line hangs the pre-push check.
BL-26 low scripts/check_secrets.py:211 (ran) Branch names and git notes are not scanned; UTF-16 without BOM, .pdf, .docx, .xlsx, .log and non-"face" PNGs pass.
BL-27 low scripts/check_secrets.py:338 (ran) A finding in a non-cp1252 file name crashes the print (exit 1, no list).
BL-28 low core/config.py:83 (ran) idle_minutes -1, backup.keep 0, pin.max_attempts 0, cutoff .nan, negative limits are accepted; duplicate YAML keys silently override.
BL-29 low core/config.py:152 (ran) Origins with capitals, :443, user@, ?query or * are accepted and would never equal a browser Origin.
BL-30 low core/app.py:49 (ran, Windows only) GET of a 5,000-character path returns 500; Linux not tested.
Results: pytest 104 passed; ruff check, ruff format, mypy passed; check_secrets --all on this repo passed; server on 127.0.0.1:18101 answered health and static probes.
Not tested: Docker, image, compose, deploy.sh (not written), web build/lint/tests (no node_modules in worktree), Linux, speech/face models, Google, Home Assistant; unbuilt wave 1-2 behaviour is paper only.
Retest e5434ab (contract diff, read only): BL-21 fixed on paper; BL-11 and all others not fixed. BL-01 proposed wording withdrawn (breaks R-015 "raed"); use "In a phrase with placeholders and only one fixed word, that word must match exactly" (closes it on paper). Code for BL-24..30 unchanged.
