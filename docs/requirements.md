# Jarvis requirements

Written in wave 0, before any code. Wave 0 and wave 1 rows are marked: product judged at `e677e60` (after fix round 1), repository records (R-154 to R-156, R-201, R-202) at `a37af1f`; no Docker run in this retest, and fix round 2 was retested at `wave-1` without re-judging these rows. Wave 2 rows are judged at `362a837` by the accuracy agent's own runs (`logs/w2q-acc/`); laptop only, audio synthetic. Wave 0 and 1 rows that wave 2 touched still hold in the same runs (pytest 1510 passed, 1 skipped; web 217); R-012 changed by D-064: a typed yes now counts only on the connection that asked, not over plain HTTP. A Result cell of a later wave is empty until that wave is judged. "Own server" means the app started by the accuracy agent on a clone, with a temporary data folder; "test skill" is a fixture it added to that clone.

Sources: `BP n` is section n of `build-prompt.md`; `DD name` is a section of `design.md`; `C-nn` and `D-nnn` are entries in `decisions.md`; `G-nn` is an open item in the last section of this file. Where prompt and design disagree, the prompt wins. A `G-nn` in a row points to the last section: it is either decided (see the `D-nnn` there) or still open, and then the pass condition assumes the working value.

## How to read and mark this file

Wave: the wave in which the requirement must first pass (BP 5). Later waves recheck it.

### Needs markers

| Marker | The requirement cannot be passed without |
| --- | --- |
| ARCHIT | Archit doing or judging something (voice, face, decision, password) |
| IPHONE | Archit's iPhone, in Safari or from the Home Screen |
| PEOPLE | 3-4 other people who agreed to help |
| PROBOOK | The HP ProBook itself |
| GOOGLE | Archit's real Google account, used only after their yes |
| WIZ | A real WiZ device |
| - | Nothing: test evidence is enough |

**Rule: a requirement with any marker is never marked passed on test evidence.** Test services, simulators, mocks, synthetic audio and this laptop cannot close it. Until the needed thing has happened it is `not tested`. Where part can be shown with test evidence, it is a separate row with marker `-`.

### Result values

- `pass`, `partial`, `fail` or `not tested`, followed by the evidence (command, test name, log line or screenshot) seen by whoever marks it.
- If an outside service is involved: `passed with a test service` (mock Google, test Home Assistant, simulated WiZ, fake device) or `passed with the real service`. Never present one as the other.
- Audio made with Piper or any other generator: add `synthetic`. It never proves that Jarvis recognises Archit.

"Test personality", "test skill" and "test phrase" mean fixtures created by a test. "Runs nothing" means no handler is called and no data changes.

## 1. Core, skills and matcher

| ID | Requirement | Source | Wave | Pass condition | Needs | Result |
| --- | --- | --- | --- | --- | --- | --- |
| R-001 | Shared contracts are written before building: skill manifest format, handler context, database changes, API, WebSocket messages, settings | BP 5 | 0 | `docs/contracts.md` (or files it links) covers all six by name, with field names and types | - | pass: at e677e60 `docs/contracts.md` still names skill manifest (s4), handler context (s5), database (s3), API (s7), WebSocket (s8) and settings (s2), with fields and types; the fix round added `images.py`, `check_config` and the new limits to it |
| R-002 | Stack is Python + FastAPI, React + Vite, SQLite, WebSockets, RapidFuzz, APScheduler | BP 6, DD Tech stack | 1 | By the wave that first uses it, each is in the dependency files with an exact version; no other web framework, database or matcher is used | - | pass: at e677e60 `pyproject.toml` and `web/package.json` pin FastAPI 0.168.5, aiosqlite 0.22.1, websockets 17.4, RapidFuzz 4.0.1, APScheduler 3.11.4, React 19.3.1, Vite 8.4.6 exactly; no other web framework, database or matcher |
| R-003 | No LLM and no free conversation | DD Out of scope | 1 | Dependencies contain no LLM library or API client; an input such as "what do you think about rain" runs nothing | - | pass: no LLM library or client in the lock files or `package.json`; own server: "what do you think about rain" gave `unknown` and ran nothing |
| R-004 | The core loads every folder in `skills/` at startup | DD Skills | 1 | Copy a test skill folder into `skills/`, restart, type its phrase: its reply appears | - | pass: own server: test skill folder copied into `skills/`, restart, its phrase replied (container not rerun at e677e60). Folders now refused by decision: a phrase starting with a personality's name, the name `core`, a router with hooks (D-058, D-059) |
| R-005 | A new skill needs no core changes, proved by a test | BP 6 | 1 | A test adds a skill with its own table and no screen of its own, restarts and runs it; adding it changes files only inside its own folder. A skill with its own screen may also add files in `web/`, never in `core/` (D-011) | - | pass: `check.py` pytest (1041 passed, includes the new-skill test); own test skill with its own table ran after a restart with no file outside its folder changed |
| R-006 | The core contains no feature code | DD Architecture | 1 | Nothing under `core/` imports from `skills/` by name or mentions notes, calendar, mail or devices; skill screens may live in `web/`; checked by a test or search | - | pass: the architecture test passed; own search of `core/` found no import of a skill and no notes, calendar or mail code. The word "note" appears in matcher comments as an example, and `device` as the `sessions.device` column |
| R-007 | Removing a skill folder does not break the core | DD Data model | 2 | Delete the smart home folder, restart: app is healthy, notes work, its phrases run nothing and are shown as unavailable, its tables remain | - | pass: own app: smarthome folder removed from a copy, restart: health 200, note saved, `turn desk light off`/`is desk light on` ran nothing, phrases listed `available: false`, `devices` table kept |
| R-008 | A broken skill does not stop the app | DD Skills | 1 | With one folder holding invalid YAML, one with a missing handler and one whose import raises, the app starts, logs each by folder name, and notes still work | - | pass: own server with invalid YAML, a missing handler and a raising import: started, health 200, one `skill_skipped folder=` line each, notes and the good test skill worked, the import's message not in the log. BL-42 (round 2, not retested) is a further way a contrived skill stops the app |
| R-009 | An error in a handler is caught and reported | DD Skills | 1 | A test skill that raises returns a reply saying what failed, with no traceback; the next command works; history records an error result | - | pass: own server: a raising test skill replied "Something went wrong with the demo skill.", no traceback; next command worked; history row `demo.boom`, `error` |
| R-010 | Each skill creates and owns its tables | DD Data model | 2 | Starting with an empty database creates `notes` from the notes skill and `devices` from the smart home skill; core schema code names neither | - | pass: fresh start: `notes`, `devices` created; core migrations name neither |
| R-011 | Core tables `commands`, `profiles`, `sessions`, `history`, `settings` exist with the design's columns | DD Data model | 2 | Schema dump after a fresh start shows each column listed in the design | - | pass: schema dump: every design column present (commands also phrase_key, seed_key, deleted; profiles model, source) |
| R-012 | A manifest action with `confirm: true` asks before running | DD Skills | 1 | Test skill: command gives "are you sure?" and runs nothing; tapping Yes or typing "yes" runs it once; tapping No or typing "no" runs nothing; the question expires after 60 s (D-008) | - | pass: own server: asks and runs nothing; typed and tapped yes run once (Edge, 390 and 1366 px), a second yes runs nothing; typed and tapped no run nothing; after a real 61 s wait 404 and nothing ran. TF-04 (round 2) concerns the buttons after a refused input |
| R-013 | Skills can run on a schedule | DD Skills | 2 | A test skill with an event due in under 60 s runs without any command; a failing event leaves the app healthy (D-024); an event's result is written to history, and nothing is pushed to the page (D-024) | - | pass: own test skill, events every 1 s ran with no command, result and failure in history as `event`, health 200 |
| R-014 | Phrases map to actions and pull out `{text}`, `{name}`, `{event}`, `{day}`, `{time}` | DD How a command runs, phase 1 | 1 | Unit tests: each placeholder returns the expected value from at least 3 inputs | - | pass: own matcher calls returned the expected `{text}`, `{name}`, `{event}`, `{day}` and `{time}` from 3 inputs each (event, day and time through test-skill phrases); matcher tests passed in the suite |
| R-015 | Only fixed words are fuzzy-matched; free text is never changed | BP 6 | 1 | Typed `note Buy  2% milk, NOT soy!` stores exactly `Buy  2% milk, NOT soy!` (double space kept); a typo in the fixed word of another input ("raed my last note") still runs (D-017); outer spaces of typed text are trimmed, nothing else (D-017); marks standing apart stay in free text (D-054) | - | pass: own server: `note Buy  2% milk, NOT soy!` stored exactly, outer spaces trimmed, `raed my last note` ran; `note ... and then` stores `... and then` and `note - x` stores `- x`, also with a name first (AC-16 closed, D-054) |
| R-016 | Free text is not mistaken for a command | BP 6 | 1 | `note turn desk light off` saves a note and changes no device; `note read my notes` saves a note | - | pass: `note turn desk light off` and `note read my notes` saved notes with the exact rest; a test skill owning `turn {name} off` was not called (no real device skill yet) |
| R-017 | If unsure, run nothing and suggest the closest command | BP 6, C-05 | 1 | `reed last nots please now` (below cutoff) runs nothing and the reply names one existing phrase; `zzzz qqqq` runs nothing and says it was not understood (D-018); the cutoff and the margin over the second best are in the config file and tuned on a fixed list of right and wrong inputs kept in tests | - | pass: `reed last nots please now` ran nothing and suggested `read my last note`; `zzzz qqqq` not understood; note count unchanged over eight unclear inputs; cutoff 85 and margin 5 in `config/jarvis.yaml`; the fixed input lists passed in the suite |
| R-018 | Two close candidate commands run nothing | BP 6 | 2 | With two test phrases whose scores for one input are closer than the configured margin, nothing runs and a suggestion is shown (D-018) | - | pass: two test phrases one letter apart: `open the garden late` ran nothing and suggested one; the exact phrase ran |
| R-019 | A phrase can be added from the website, pointing at an existing action, and works without a restart; proved by a test | BP 6, DD phase 2 | 2 | In the browser add "jot {text}" for notes add; typing `jot abc` saves `abc`; still works after restart | - | pass: Edge: added `jot {text}` in the editor, `jot abc` saved `abc`; still worked after a restart (API run) |
| R-020 | Phrases can be changed, turned off and deleted on the website | DD phase 2 | 2 | Each takes effect on the next command; a disabled or deleted phrase runs nothing, also after restart (D-013); a changed built-in phrase stays changed after restart, and built-in phrases are seeded only once | - | pass: change, disable and delete took effect on the next command and after restart; built-in not re-seeded (API) |
| R-021 | Warn when a new phrase is too close to an existing one | DD phase 2 | 2 | Adding "read my last notes" shows a warning naming the existing phrase; an exact duplicate is refused with a message (D-013) | - | pass: `read my last notes` warned `Close to “read my last note”`; `Read my last note!` refused 409 |
| R-022 | The editor refuses invalid phrases | BP 7 (bad data) | 2 | Empty, over 200 characters, only `{text}`, unknown placeholder, or unknown action: refused with a message, nothing saved | - | pass: empty, 201 chars, only `{text}`, unknown placeholder, unknown action, `yes`, `no`, wake name: 400, nothing saved |
| R-023 | Input text is stored and shown as data, never executed | BP 8 | 1 | A note of `'); DROP TABLE notes;-- <img src=x onerror=alert(1)>` is stored and read back unchanged, shown as text, table intact | - | pass: the string was stored and read back unchanged, table intact; in Edge `<b>` and `<img onerror>` showed as text, no element and no dialog |
| R-187 | Fixed words match regardless of case and punctuation | BP 6, DD How a command runs | 1 | `WHAT TIME IS IT?`, `What's the date.`, `Read, my last note!` and `Turn desk light off.` match the same actions as the plain phrases; free text keeps its case and punctuation; `what's`, `what’s` and `what is` match the same action (D-026) | - | pass: own server: `WHAT TIME IS IT?`, `What's the date.`, `Read, my last note!`, `what’s`/`what is` matched; free text kept case and punctuation; `Turn desk light off.` through the matcher gave the name `desk light` for a test-skill phrase |

## 2. Starter commands

Each is checked typed here; spoken use is in section 6.

| ID | Requirement | Source | Wave | Pass condition | Needs | Result |
| --- | --- | --- | --- | --- | --- | --- |
| R-024 | "note {text}" saves a note | BP 6 | 1 | `note call the bank` replies with a confirmation; one row with text `call the bank`; `write down call the bank` does the same (D-026) | - | pass: own server: `note call the bank` and `write down call the bank` each replied "Noted." and added a row `call the bank` |
| R-025 | "read my last note" | BP 6 | 1 | After saving A then B, the reply contains B and not A; with no notes, it says there are none | - | pass: after A then B the reply held B only; with no notes, "You have no notes." |
| R-026 | "read my notes" | BP 6 | 1 | With 7 notes, reads the 5 newest, newest first, and says there are 7; with none, says so (D-019); the website lists all 7 | - | pass: with 7 notes: "You have 7 notes. The newest 5 are:" newest first; none: says so; `/api/skills/notes/items` returned all 7; the Notes screen lists the notes in Edge |
| R-027 | "what time is it" | BP 6 | 1 | Reply matches local time in the zone set in the git config file, to the minute, with a frozen-clock test and with the real container; changing the zone and restarting changes the reply (D-014) | - | pass: own server gave local time in Asia/Kolkata, and the New York time after a config change and restart; clock tests passed. The real container was checked at 179e4f0 only (clock code unchanged since; not rerun) |
| R-028 | "what's the date" | BP 6 | 1 | Reply gives weekday, day, month, year in local time; correct at 00:10 local when UTC is still the previous day (D-014) | - | pass: in-process with the clock frozen at 00:10 on 1 April IST: "It's Wednesday, 1 April 2026."; own server gave today's weekday, day, month and year |
| R-029 | "what's on my calendar today" | BP 6 | 2 | Against the mock: lists title and time of today's events only, including an all-day one, in time order; says so when empty | - | passed with a test service: today's events only, all-day first then by time; `nothing on your calendar` when empty; an event running over from yesterday left out |
| R-030 | "what's on my calendar tomorrow" | BP 6 | 2 | Against the mock: lists tomorrow's events only; events at 23:30 today and 00:00 the day after are excluded | - | passed with a test service: tomorrow's only; 23:30 today and 00:00 the day after left out |
| R-031 | "add {event} on {day} at {time}" creates an event after a yes | BP 6, DD phase 5 | 2 | `add dentist on friday at 5 pm`, then `yes`: mock holds one event `dentist`, next Friday 17:00 local, 60 minutes, on the main calendar; day and time forms as in R-186 (D-015, D-016) | - | passed with a test service: `add dentist on friday at 5 pm` then yes: one event, 1 Jan 2027 17:00-18:00 IST, primary calendar |
| R-032 | "read my unread mail" reads senders and subjects | BP 6, DD phase 5 | 2 | With 7 unread mock mails: 5 newest inbox sender and subject, plus total 7; with none, says so; no body text in the reply (D-020) | - | passed with a test service: 7 unread: 5 newest sender and subject, total 7; none: says so; no body |
| R-033 | "turn {name} on" | BP 6 | 2 | With simulated light `desk light` and plug `fan plug` linked: each turns on as read from the simulator, not from the app | - | pass: simulated WiZ, my own compose stack with real HA 2026.12.3: light and plug on, read from the simulator |
| R-034 | "turn {name} off" | BP 6 | 2 | Same two devices turn off as read from the simulator | - | pass: simulated WiZ, same stack: both off, read from the simulator |
| R-035 | "is {name} on" | BP 6 | 2 | Reply matches simulator state after it is changed outside Jarvis, both on and off | - | pass: simulated WiZ: state changed by UDP outside Jarvis read correctly, on and off, 0.6 s |
| R-036 | "server status" | BP 6 | 2 | Reply gives host CPU %, host memory used and use of the disk holding the data, each within 10 points of a reading taken on the machine at the same time (D-025) | - | pass: own stack: CPU 0%, memory 2.0 of 7.6 GB, disk 31.6 of 1006.9 GB against psutil in the container 0%, 26%, 3.3%. The host seen is the Docker Desktop VM, not Windows |
| R-037 | "how are you" | BP 6, DD Dashboard | 3 | Reply is one of the lines in the active personality's file; over 30 runs with 2 or more lines, at least 2 different lines appear | - | |
| R-038 | "tell me a monologue" | BP 6, DD Dashboard | 3 | Reply is the text of a monologue listed by the active personality, including `file:` entries; Jarvis and Yuki each have at least one | - | |
| R-039 | Invalid or unclear day and time save nothing | BP 7 | 2 | `on someday at 5 pm`, `on 30 February at 5 pm`, `at 25:00`, `at 5` or `at five` (no am/pm, so it asks for am or pm), and `today` with a time already past: each gives a message saying what is wrong, mock unchanged (D-015) | - | passed with a test service: someday, 30 February, 25:00, `5`, `five`, past `today`, `next friday`: a message naming the fault, no insert |
| R-185 | The calendar title is free text, stored exactly, and split from day and time at the end of the sentence | BP 6 | 2 | `add Lunch on the Lawn, with Sam! on friday at 1 pm` saves title `Lunch on the Lawn, with Sam!`; `add meet at HQ on monday at 9 am` saves `meet at HQ`; the day and time are the last valid `on {day} at {time}` in the sentence (D-015, D-017, G-42) | - | passed with a test service: titles kept exactly (`Lunch on the Lawn, with Sam!`, `meet at HQ`) |
| R-186 | Day and time accept a fixed list of forms, including those speech to text gives | BP 6, DD phase 5 | 2 | Days: today, tomorrow, a weekday (next occurrence; today only if the time is still ahead), `5 March`, `March 5`. Times: `5 pm`, `5:30 pm`, `17:00`, `noon`, `midnight`. Also `add x today at 5 pm` and `add x tomorrow at 5 pm` without "on". Each of `5 pm`, `5 PM`, `5 p.m.`, `five pm`, `5 pm?`, `5 pm.` gives 17:00; `five thirty pm` gives 17:30; `Friday,` equals `friday`; unit tests use these strings (D-015) | - | passed with a test service: all listed day and time forms gave the expected date and time |
| R-188 | A device name in a command is matched safely and never acts on the wrong device | DD Smart devices, BP 6 | 2 | With `desk light` and `desk lamp` linked: `turn The Desk Light off` and `turn desk light off.` change only desk light; `turn desk lite off` and `turn desk off` change nothing and suggest a linked name (G-36) | - | passed with a test service: `turn The Desk Light off` and lower case changed only desk light; `desk lite` and `desk` changed nothing and named a linked device |
| R-040 | An unknown device name changes nothing | BP 6 | 2 | `turn disco ball on` says there is no such device; no simulator state changes | - | pass: `turn disco ball on`: no such device, nothing switched (own stack and fake HA) |
| R-041 | The starter set stays small | BP 6 | 4 | A fresh database holds only the commands above, "write down {text}" as the one extra wording, and both apostrophe styles and "what is" for "what's"; anything else is flagged (D-026) | - | |

## 3. Confirmation before saving an event

| ID | Requirement | Source | Wave | Pass condition | Needs | Result |
| --- | --- | --- | --- | --- | --- | --- |
| R-042 | The event is repeated back with title, date and time, and nothing is saved yet | BP 6, DD phase 5 | 2 | After the add command, the reply shows title, date, time, the 60-minute length and that it goes on the main calendar, with Yes and No buttons; the mock has received no insert (D-016) | - | passed with a test service: question shows title, date, time, 60 minutes, main calendar; no insert; Yes and No buttons seen in Edge |
| R-043 | "no" saves nothing | BP 6, BP 12 | 2 | Answer No by tap, typing or voice: says not saved; mock has no insert; a later `yes` does nothing | - | passed with a test service: No by tap, typing and spoken (fake speech-to-text) saved nothing; a later yes did nothing |
| R-044 | Anything other than yes saves nothing | BP 6 | 2 | A different command cancels and runs normally; `maybe` cancels; after 60 s the question has expired; in each case a later `yes` does nothing (D-008) | - | partial: other command, `maybe`, 61 s: cancelled; a later yes did nothing. But an older voice clip that finishes after a newer typed add replaces its question, and a typed yes then saves the older event (BL-47; mock Google, fake speech) |
| R-045 | One yes saves once, only in the session that asked | BP 6 | 2 | `yes` twice gives one event; `yes` from a second session or after the session ended saves nothing | - | passed with a test service: second yes, yes on another socket and from a new session: nothing saved |
| R-046 | Yes can be tapped, typed or spoken, with or without a name; a spoken answer passes the voice check | BP 6 | 2 | Tap Yes, typed `yes`, spoken "yes" and "Jarvis, yes" from an accepted clip each save once; a synthetic other-voice "yes" saves nothing (D-008) | - | partial: tap, typed, spoken `yes` and `Jarvis, yes` each saved once; the other-voice refusal holds with a fake speaker model, but with real Resemblyzer (synthetic) owner norman accepted joe's `Jarvis, yes` (0.79 and 0.78, cutoff 0.75). A bare spoken `Yes.` (0.5-0.7 s) always asks for a tap, by design |
| R-199 | A spoken yes too short for the voice check saves nothing | D-008 | 2 | A clip below the minimum length for the voice check saying "yes": nothing is saved, the reply asks for a tap or a longer answer, and a following tap on Yes saves once (G-41) | - | passed with a test service: 0.5 s `yes`: asked for a tap or longer answer, nothing saved; tap then saved once |

## 4. Wake names and personalities

Wave note: R-047, R-051 and R-059's input (the list of names) need a minimal personality loader in wave 2 that reads names from the personality files. Full personalities (look, voice, replies, switching) are wave 3.

| ID | Requirement | Source | Wave | Pass condition | Needs | Result |
| --- | --- | --- | --- | --- | --- | --- |
| R-047 | The wake phrase is any installed personality's name, read from the files, never from a list in code | BP 6 | 2 | Add test personality `Friday`, restart: a spoken-input test with "Friday, what time is it" runs; a search of code finds no hardcoded name list | - | partial: test personality `Friday` added: ran `Friday, what time is it` (fake speech-to-text), no name list in core. With real faster-whisper (synthetic) the last name of the hint list is usually dropped: `Yuki` heard in 22 of 52 clips as shipped `Jarvis, Yuki`, 51 of 52 with `Yuki, Jarvis` |
| R-048 | Adding a personality adds its wake phrase by itself, with no code change | BP 6 | 3 | Copy a personality folder with a new name, restart: typed and spoken use of the name works (D-022) | - | |
| R-049 | Renaming a personality updates the wake phrase by itself | BP 6 | 3 | Change `name: Yuki` to `name: Mira`, restart: "Mira" switches, "Yuki" at the start no longer does (D-022) | - | |
| R-050 | Yuki's name lives only in her personality file | BP 2 | 3 | The string `Yuki` is in no code file outside tests and her folder | - | |
| R-051 | A name is required at the start when speaking | BP 6 | 2 | Transcript "what time is it" from voice runs nothing and asks for a name; "Jarvis, what time is it" runs; "hey Jarvis ..." runs nothing (D-021) | - | pass: `what time is it` and `hey Jarvis ...` ran nothing and asked for a name; `Jarvis, ...` ran (fake speech-to-text); synthetic no-name clips ran nothing, 4 voices |
| R-052 | A name is optional when typing; no name goes to the active personality | BP 6, C-04 | 3 | With Yuki active, typed `note x` is saved and answered by Yuki | - | |
| R-053 | The one called answers in their own voice | BP 6 | 3 | With Jarvis active, "Yuki, what time is it" is answered with Yuki's name, avatar and voice setting (Kokoro); "Jarvis, ..." uses Piper | - | |
| R-054 | The one called stays active until another is called or clicked | BP 6 | 3 | After R-053, a command with no name is still Yuki, also after page reload and restart (D-023) | - | |
| R-055 | A click switches personality | BP 6, DD phase 7 | 3 | One click changes name, avatar, theme and voice; the next unnamed command uses it | - | |
| R-056 | A failed voice check does not switch | BP 6 | 3 | A rejected clip starting "Yuki" leaves Jarvis active and runs nothing; the stored active personality is unchanged | - | |
| R-057 | A name alone switches and she greets | BP 6 | 3 | Typed and spoken "Yuki": Yuki active, reply is a greeting from her file; same for "Jarvis" | - | |
| R-058 | A name later in the sentence changes nothing | BP 6 | 3 | "Jarvis, note call Yuki" is handled by Jarvis, note is exactly `call Yuki`, active stays Jarvis; typed `note call Yuki` with Jarvis active likewise | - | |
| R-189 | A typed command starting with another name is answered by that one, who stays active | BP 6, C-04 | 3 | With Jarvis active, typed `Yuki, what time is it` is answered as Yuki; a following `note x` with no name is also Yuki | - | |
| R-190 | A name followed by an unclear command runs nothing and follows one switching rule | BP 6, C-05 | 3 | With Jarvis active and an accepted voice clip or typed input `Yuki, blorp the zzz`: nothing runs, the suggestion or not-understood reply is Yuki's, and Yuki stays active (G-37) | - | |
| R-059 | All names are given to faster-whisper as hints | BP 6 | 3 | A test that captures the transcribe call sees every installed name, including a newly added one, in its hint argument | - | |
| R-060 | Each personality file can list mishearings that count as the name | BP 6, DD Dashboard | 3 | Add `also_heard_as: ["jervis"]`: "jervis what time is it" runs as Jarvis; without it, behaviour follows R-061 | - | |
| R-061 | Name matching is strict enough that ordinary words do not trigger it | BP 6 | 3 | Transcripts starting "service", "jars", "travis", "you", "you can", "yoga", "lucky", followed by a valid command, run nothing and switch nothing | - | |
| R-062 | Two personalities whose names sound too alike are refused | BP 6 | 3 | Adding `Jervis` beside Jarvis, or `Yuuki` beside Yuki: the newcomer is not loaded and a message names both; `Friday` loads. The same check covers `also_heard_as` entries (D-022); a name equal to the first word of a command (`Note`, `Turn`) is refused too; checks run at restart (D-022) | - | |
| R-063 | Real commands work in every personality | DD Dashboard | 3 | Notes, time, calendar, mail, device and status commands give the same data under Jarvis and Yuki | - | |
| R-064 | Each personality is a folder with name, avatar, theme, voice engine, voice and replies | DD Dashboard | 3 | Both folders have these keys; a folder with a missing or bad key is skipped with a message and the app runs; with a removed active personality the app falls back to an installed one | - | |
| R-065 | Original characters only; no cloned voice or copied look | BP 6, DD Dashboard | 3 | Only the stock `amy` and `af_heart` voices are used; avatars are placeholders made for this project; no third-party character art in git | - | |
| R-066 | Each name is recognised from Archit's real recordings, Yuki included | BP 6 | 4 | At least 10 recordings per name on the phone mic: correct personality in at least 9 of 10, and no wrong switch (G-20) | ARCHIT IPHONE PROBOOK | |

## 5. Unlock, session, PIN, face and voice data

| ID | Requirement | Source | Wave | Pass condition | Needs | Result |
| --- | --- | --- | --- | --- | --- | --- |
| R-067 | Face match unlocks and starts a session | BP 6, DD How a command runs | 2 | With test images that are fetched or generated at test time and never committed (G-39): the enrolled face gets a session, a different face does not and the page offers retry | - | pass: production image, network off, real YuNet/SFace on NASA photos: other person 401, enrolled person (another photo) unlocked. Not a test of Archit |
| R-068 | The server checks the session on every action | BP 6 | 2 | A test lists every HTTP route and WebSocket message type and calls each with no session, an expired one and a made-up one: all refused, nothing changes. Only health, static files and the unlock routes (`GET /api/auth/status`, `POST /api/auth/face`, `POST /api/auth/pin`) are exempt, and the exempt list is written in contracts (D-009) | - | pass: 23 non-exempt routes and the WebSocket with no, made-up and expired session: all 401 / close 4401, data unchanged; exempt list in contracts section 7 |
| R-069 | Requests from another web origin are refused | BP 8 (security), derived | 2 | A state-changing request and a WebSocket handshake with a foreign `Origin` and a valid cookie are refused | - | pass: foreign Origin with a valid cookie: HTTP 403, socket 4403, nothing saved |
| R-070 | Session ends after 20 minutes without use | BP 6 | 2 | With a controlled clock: a command at 19:59 works; 20:01 after the last use, it is refused and the unlock screen shows | - | pass: frozen clock: 19:59 after last use 200, 20:01 401 |
| R-071 | Background traffic does not keep a session alive | BP 6 | 2 | With the dashboard open and graphs updating, or with only rejected voice clips, for 20 min 1 s: the next command is refused. A command or a click that acts restarts the 20 minutes (D-010) | - | pass: 10 min of stats, history, ping and a rejected clip did not extend; refused 20:01 after the last use |
| R-191 | An already-open WebSocket stops receiving data when the session ends | BP 6 | 2 | Leave a socket open past expiry with no user action: the server sends no further reply, history, stats or device data on it, only a locked notice or close; the page shows the unlock screen | - | pass: open socket past expiry got only `locked` and close 4401 |
| R-192 | Reload or reopen within a live session has one defined behaviour | BP 6, DD How a command runs | 2 | Reload at 19 minutes after the last use opens without a new face check; reload at 21 minutes asks for face or PIN (G-38) | - | pass: live session kept at 19 min and on reload in Edge; refused at 21 min |
| R-072 | PIN is a backup unlock | BP 6, DD phase 4, C-06 | 2 | Correct PIN with no camera starts a session; wrong PIN does not; a new PIN of 5 digits is refused (D-012) | - | pass: right PIN unlocked with no camera, wrong did not, 5 digits refused |
| R-073 | PIN is stored hashed | BP 6 | 2 | The database holds a salted slow hash (argon2, scrypt or bcrypt); the PIN appears in no table, log or `git ls-files` content | - | pass: `scrypt$32768$8$1$...` in settings; PIN in no data file or log line |
| R-074 | PIN attempts are limited | BP 6 | 2 | After 5 wrong PINs, the correct one is refused for 15 minutes, also after a restart and from another device (D-012); a documented terminal command clears the lock | - | pass: 5 wrong then correct 429, also after restart, until 15:01; `python -m core.auth.clear_lock` cleared it |
| R-075 | First-time setup cannot be done by whoever opens the site first | BP 8, gap | 2 | On an empty database, enrolling face or voice needs the PIN set from the server terminal; afterwards re-enrolment needs a session (D-009) | - | pass: empty database: enrol refused without a session; PIN set from the terminal; re-enrolment needs session and PIN |
| R-076 | Voice is checked on every spoken command | BP 6, DD Architecture | 2 | A rejected clip in an unlocked session runs nothing and replies "Sorry, I only listen to Archit."; with no voice profile, spoken commands run nothing | - | pass: no voice profile and another voice: `Sorry, I only listen to Archit.`, nothing saved; real model rejected a synthetic other voice. How often other synthetic voices pass is noted at R-046 |
| R-077 | Nothing spoken runs until voice check and match both pass | BP 6 | 2 | With the voice check delayed by 3 s in a test, the handler is not called before it passes; a check that errors or times out runs nothing | - | pass: check delayed 3 s: note not saved until it passed; over 5 s: rejected, nothing run |
| R-078 | Voice check runs beside transcription | DD Architecture | 2 | Timestamps for one clip show the two overlapping | - | pass: real container: both timed from one start, check done at 57-111 ms, transcription at 961-1106 ms |
| R-193 | Face match uses OpenCV YuNet and SFace and voice match uses Resemblyzer | DD Tech stack, D-051 | 2 | `opencv-python-headless` and `resemblyzer` are pinned; the real enrol and verify paths find the face with YuNet (`FaceDetectorYN`), compare with SFace (`FaceRecognizerSF`) and voices with Resemblyzer; model files are fetched from pinned URLs and checked by SHA-256; a `models` test runs each once on test data (synthetic for voice); test fakes are not selectable in the production setup; InsightFace is not installed | - | pass: pinned OpenCV and Resemblyzer; real enrol and verify ran (above); fetch checks SHA-256; InsightFace absent; no fake selectable in production |
| R-079 | Typed commands skip the voice steps but need a session | DD How a command runs | 2 | Typed command with a session runs; without one is refused | - | pass: typed command runs with a session, refused without |
| R-080 | Website has face and voice setup | BP 6, DD Access | 2 | The setup screen takes 5-10 photos and 10-20 clips and saves numeric data; fewer than 5 photos or 10 clips is refused | - | pass: face 5-10 photos and voice 10-20 clips; fewer refused, the 11th photo refused; numbers only. Camera and mic capture on the setup screen not driven by me |
| R-194 | Voice setup asks for clips of real commands using every installed name, on each mic | DD Access, Risks | 2 | The setup screen prompts real command phrases, at least one per installed name including a newly added test personality, and records whether a clip came from phone or laptop; it shows when either has no clips | - | pass: prompts use every name, including a new `Friday`; phone and laptop counted; screen says which has no clips |
| R-195 | Archit enrols with clips from both the phone and the laptop mic | DD Access, Risks | 4 | On the ProBook, 10-20 clips in total, some from each mic, covering every installed name | ARCHIT IPHONE PROBOOK | |
| R-081 | Setup photos and clips are deleted once numbers are saved, also on failure | BP 6, DD Access | 2 | After a successful and after an aborted or failed enrolment, no enrolment image or recorded audio file exists in any volume or temp folder, and no database column holds image or recorded audio bytes (the cache of synthesised replies, R-096, is allowed) | - | pass: after successful, too-few and refused enrolment the data and temp folders held only the database |
| R-082 | Unlock works on the iPhone with Archit's face | BP 9 | 4 | Archit unlocks on the iPhone in at least 9 of 10 tries, in two lighting conditions; pass level is a working value until Archit confirms it (G-20) | ARCHIT IPHONE PROBOOK | |
| R-083 | Voice match accepts Archit on iPhone and laptop mics | BP 9, DD Access | 4 | At least 9 of 10 real commands accepted on each mic, using every name; pass level is a working value until Archit confirms it (G-20) | ARCHIT IPHONE PROBOOK | |
| R-084 | Other people cannot get in, and cutoffs are set from that test | BP 7, BP 9, DD Access | 4 | 3-4 people: 0 face unlocks and 0 accepted voice commands in at least 10 tries each, with Archit still passing R-082 and R-083; the cutoffs are written in the config file; pass level is a working value until Archit confirms it (G-20) | ARCHIT PEOPLE IPHONE PROBOOK | |

## 6. Voice in and out

| ID | Requirement | Source | Wave | Pass condition | Needs | Result |
| --- | --- | --- | --- | --- | --- | --- |
| R-085 | Tap the mic to start, tap again to stop | BP 6 | 2 | In the browser with a fake mic: silence does not end recording; the second tap sends the clip; a forgotten recording stops at 30 s (D-027); the 30 s is set in the config file | - | pass: Edge with fake mic: still recording after 3 s of no tap, second tap sent; forgotten recording stopped at 6.6 s with `clip_seconds: 6` (shipped 30) |
| R-086 | The clip goes over a WebSocket and a lost connection is shown | DD How a command runs | 2 | With the server stopped, the page shows a connection error and reconnects after the server returns without reload | - | partial: Edge: server stopped showed `Reconnecting`, reconnected without reload after restart. After a lost question, a second loss or a full server is not shown (TF-11) |
| R-087 | Speech to text is faster-whisper `base`, int8, 4 threads, beam size 1, on CPU | BP 6 | 2 | The config file holds these values and a test or startup log shows the model was loaded with them | - | pass: config holds base, int8, 4 threads, beam 1; `tests/voice/test_adapters.py` checks they reach the model (fake package, in my pytest run). The `speech_to_text_loaded` log line never appears in the real container: models load before logging is set up |
| R-088 | Robotic voice is Piper `en_US-amy-medium` | BP 6 | 2 | Jarvis replies are produced by that model | - | pass: real container replies are 22,050 Hz WAV from the only voice file, `en_US-amy-medium` |
| R-089 | Anime voice is full-size Kokoro ONNX `af_heart` with a small pitch raise; no int8 Kokoro | BP 6 | 3 | Model file checksum is the full-size one; a configured pitch factor above 1.0 is applied; no int8 Kokoro file in the image | - | |
| R-090 | Each starter command works from an audio clip | BP 6, BP 12 | 3 | Each of the 15 phrases in R-024 to R-038 with a Piper clip starting "Jarvis" does its action; label synthetic | - | |
| R-091 | Each starter command works from Archit's voice | BP 6 | 4 | Each of the 15 phrases spoken on the iPhone succeeds within 2 tries | ARCHIT IPHONE PROBOOK | |
| R-092 | A spoken note is saved and confirmed aloud | DD phase 3 | 4 | On the iPhone, "Jarvis, note ..." is heard confirmed, and "read my last note" reads it back | ARCHIT IPHONE PROBOOK | |
| R-093 | Spoken free text is stored as transcribed | BP 6 | 2 | The stored note equals the transcript after the name and command words, with outer spaces and at most one final full stop removed, and no rewording, case change or number conversion (D-017) | - | pass: stored note equals the transcript after name and command words; outer spaces and one final full stop removed, double space and case kept. Transcript accuracy is another matter (see the report) |
| R-094 | Replies are shown and spoken | DD How a command runs | 2 | Every reply appears as text and has playable audio in the page | - | pass: text shown and audio played (`Speaking...`) in Edge; WAV frames from the real container |
| R-095 | If speech synthesis fails, the text is still shown | DD How a command runs | 2 | With the voice engine forced to raise, the command still runs once and its text shows | - | pass: forced synthesis error: command ran once, text shown, `audio.end ok:false` |
| R-096 | Fixed lines are made ahead of time as audio | BP 6 | 3 | For greetings, fun replies, monologues and set lines, audio files exist before first use and playing one calls no synthesis; changing a line's text regenerates it | - | |
| R-097 | A short "Let me check" plays while Kokoro prepares a live answer | BP 6 | 3 | With Yuki, a live reply plays the ready-made line first, then the answer; a fixed line has no filler | - | |
| R-098 | Long replies are sent one sentence at a time | BP 6 | 2 | For a 5-sentence reply, the first audio reaches the client before the last sentence is synthesised; order is kept | - | pass: first audio frame reached the client before the last sentence was synthesised; 6 frames in order |
| R-099 | An empty or unclear clip runs nothing and asks for a repeat | DD How a command runs | 2 | Silence, noise, a 0.2 s clip: each runs nothing and asks for a repeat | - | pass: silence, 0.2 s and empty clip asked for a repeat; noise with real faster-whisper in the `models` tests (14 passed, network off) |
| R-100 | The page shows listening, thinking and speaking states | DD phase 3 | 2 | Each state is visible at the matching moment in a browser test | - | pass: Listening, Thinking and Speaking seen in Edge |
| R-101 | Mic and camera work on the iPhone in Safari and from the Home Screen | BP 9, DD phase 3 | 4 | Over the Tailscale HTTPS address, record, play reply and unlock all work in both modes | ARCHIT IPHONE PROBOOK | |

## 7. Website

| ID | Requirement | Source | Wave | Pass condition | Needs | Result |
| --- | --- | --- | --- | --- | --- | --- |
| R-102 | Basic page with a text box and reply area | DD phase 1 | 1 | In a browser, typing `note abc` then `read my last note` shows `abc` | - | pass: headless Edge at 390 and 1366 px against own server: `note abc` then `read my last note` showed `abc`; no console error. TF-05 (round 2) hides a new reply when the list is scrolled up |
| R-103 | The site reaches every feature | BP 6 | 3 | From the start page by clicking only: typed command, mic, replies, history, command editor, face setup, voice setup, unlock, devices, personality switch, system graphs | - | |
| R-104 | Plain and usable on a phone | BP 6, C-02 | 3 | At 390x844 and 1366x768, all of R-103 has no horizontal scroll, no overlapping or cut-off controls, and touch targets of at least 44 px | - | |
| R-105 | Archit finds it usable on the iPhone | BP 9 | 4 | Archit completes R-103 on the iPhone and accepts it | ARCHIT IPHONE PROBOOK | |
| R-106 | No fancy art or animation; simple placeholder images | BP 6, C-02 | 3 | No 3D or animation library; avatars are simple images under 200 KB each | - | |
| R-107 | Display is separate from logic | BP 6, C-02 | 3 | API, WebSocket, audio and state code is in modules that import no styling; components get data through them (reviewed by file list) | - | |
| R-108 | Recent commands and history are shown | BP 6, DD Dashboard, D-052 | 2 | After a success, a failure and an unmatched input, all three appear newest first with time, input and result; an unclear input whose first word starts a private phrase is listed without its words (D-052) | - | pass: newest first with time, input and result; private unclear input stored as the phrase template |
| R-109 | Live CPU, memory and disk graphs | DD Dashboard, phase 2 | 2 | All three update at least every 10 s and match R-036's reading within 10 points (D-025) | - | pass: three graphs, values changed within 11 s; memory and disk matched psutil, CPU within 10 points |
| R-110 | Installable to the iPhone Home Screen and opens full screen | DD Tech stack, phase 2 | 2 | Valid manifest, icons and standalone display mode are served | - | pass: manifest `standalone`, 192 and 512 px icons served as PNG, apple meta tags |
| R-111 | The Home Screen install works on the real iPhone | DD Tech stack | 4 | Archit adds it and it opens without browser bars | ARCHIT IPHONE PROBOOK | |

## 8. Calendar, mail and smart home

| ID | Requirement | Source | Wave | Pass condition | Needs | Result |
| --- | --- | --- | --- | --- | --- | --- |
| R-112 | Official Google APIs with the fewest permissions that work | BP 7 | 2 | Requested scopes are only `calendar.events` and `gmail.metadata`; the official client or REST endpoints are used (D-020); listing unread mail with `gmail.metadata` is covered by R-204 | - | pass: only `calendar.events` and `gmail.metadata`; Google REST endpoints |
| R-204 | Before mail is built, current Google docs confirm that `gmail.metadata` can list unread inbox mail | D-020 | 2 | The setup guide or decision log cites the Google page and date and the request used; if the scope cannot do it, the matter is sent back up and no wider scope is requested without a new decision (D-020) | - | pass: guide cites `users.messages.list` (checked 27 Dec) and the requests; I re-read the page: metadata scope accepted, `q` not allowed. Not tried on a real account |
| R-113 | Mail is read-only | BP 6 | 2 | The mock log after mail commands shows only GET requests to Gmail; mails stay unread | - | passed with a test service: only GET to Gmail in the mock log |
| R-114 | Calendar only reads and adds | BP 7 | 2 | No code path updates or deletes events | - | pass: no PUT, PATCH or DELETE in the Google code or the calendar and mail skills |
| R-115 | Events and mail are fetched when asked, not copied | DD Data model | 2 | Each read command makes a new request (a changed mock shows at once); after mail and calendar commands, no sender, subject or event title read appears in the database, logs or files (D-006) | - | passed with a test service: a new mock event showed at once; marker sender, subject and title in no data file or history |
| R-200 | Moving from mock Google to real Google is configuration only, and the mock cannot be used silently | BP 7 | 2 | The same image runs against both with no code change; with no override the app uses Google's real endpoints; the override is set only in the test setup; when set, startup logs it and the page shows "test service"; the production compose file and `.env.example` contain no override (G-40) | - | passed with a test service: default URLs are Google's; override only in `compose.test.yaml` (`compose.yaml` blanks it); startup warns and the page shows the test-service banner |
| R-116 | Before real access, Google's current sign-in lifetime for a personal unverified app is checked and Archit is guided step by step | BP 7 | 2 | A setup guide cites the Google page, its check date and the lifetime, with numbered steps; Archit is told before connecting (G-25) | - | pass: `docs/google-setup.md` cites the pages, date 27 Dec and no fixed expiry in Personal mode, numbered steps; re-read the Audience page. G-25 is still open in decisions.md |
| R-117 | Real calendar read and add work | BP 7, DD phase 5 | 4 | After Archit's yes: today's events read correctly, and an added test event appears in Google Calendar after a yes | ARCHIT GOOGLE PROBOOK | |
| R-118 | Real unread mail read works | BP 7 | 4 | After Archit's yes: senders and subjects match Gmail, and the mails stay unread | ARCHIT GOOGLE PROBOOK | |
| R-119 | A real Home Assistant in a test container, with simulated WiZ tunable-white light and plug that speak the WiZ local protocol through HA's own WiZ integration; if not practical, virtual devices and it is said so | BP 7, C-03 | 2 | HA lists both under the `wiz` integration; the simulator answers WiZ UDP messages for on/off, and brightness and colour temperature for the light; result says `simulated WiZ` | - | pass: simulated WiZ: real HA lists light and plug under `wiz`; on/off, dimming 42 and 3000 K answered by the simulator |
| R-205 | Home Assistant uses a bridge network with its port on 127.0.0.1 and adds WiZ devices by IP address, tried early with the simulator | D-033 | 2 | Compose has no `network_mode: host`; simulated light and plug are added by IP address and on, off and status work, including a state changed outside Jarvis; the trial is in a wave 2 report before the smart home work is merged; a failure is sent back up (D-033) | - | pass: simulated WiZ: bridge network, added by IP, on/off/status including outside changes; trial recorded in `build-smarthome.md` |
| R-120 | Home Assistant runs only for smart devices and talks to them | DD Tech stack | 2 | Device commands go through the HA API; no direct WiZ traffic from the Jarvis app | - | pass: Jarvis calls the HA API only; no UDP or port 38899 in core, skills or integrations |
| R-121 | A device is linked to a chosen name from the website, then works with no new code | DD Smart devices, phase 6 | 2 | The screen lists HA devices; name one `lamp`; `turn lamp off` works at once; duplicate or empty names are refused | - | passed with a test service: Edge with fake HA: entities listed, named `lamp`, `turn lamp on` worked at once; duplicate and empty names refused |
| R-122 | Connected devices are shown on the dashboard | DD Dashboard, phase 6 | 2 | Linked names and on, off or offline states match the simulator within 10 s | - | pass: simulated WiZ: names and on/off/offline matched; list answered in 0.6 s |
| R-123 | An offline device is reported clearly | DD phase 6 | 2 | With the simulated plug stopped, on, off and status each say it is offline or not responding, never "done" | - | pass: simulated plug stopped: on, off and status said not responding (up to 10 s), later offline; never done |
| R-124 | Lights, plugs and fans are supported | DD Scope, Smart devices | 2 | On and off work for HA `light`, `switch` and `fan` entities (fan with a test entity; labelled so) (D-028) | - | passed with a test service: fan test entity on a fake HA turned on and off (test entity); light and switch on simulated WiZ |
| R-125 | A real WiZ device works with no code change | BP 7 | 4 | Pair in the WiZ app, add to HA, name on the website, then on, off and status work on the real device; `git status` clean of code changes; the device is added to Home Assistant by its IP address, and that address is kept fixed (D-033) | ARCHIT WIZ PROBOOK | |

## 9. Failures

Common condition for every row: the app stays up, the reply says what went wrong in plain words, no traceback or secret reaches the browser, and nothing is reported as done unless it was.

| ID | Requirement | Source | Wave | Pass condition | Needs | Result |
| --- | --- | --- | --- | --- | --- | --- |
| R-126 | Google offline | BP 7, BP 12 | 2 | With the mock stopped, both calendar reads, add and mail each meet the common condition; notes still work | - | passed with a test service: mock stopped: both reads, add and mail said Google could not be reached, `Nothing was saved`; notes worked |
| R-127 | Home Assistant offline | BP 7, BP 12 | 2 | With HA stopped, on, off, status and the device screen meet it; the app starts even when HA is down | - | pass: simulated WiZ: HA stopped: on/off/status `Home Assistant is offline` in about 4 s, devices listed offline; app restarted healthy with HA down |
| R-128 | Slow service | BP 7 | 2 | Each outside call has a 10 s timeout set in the config file; a 30 s mock or HA delay ends in a "not responding" reply within 12 s; a time command sent meanwhile is answered within 2 s (D-029) | - | passed with a test service: 30 s mock delay ended `Google is not responding` at 10.0 s; a time command meanwhile took 0.01 s |
| R-129 | Wrong password or secret | BP 7 | 2 | Wrong HA token and wrong Google client secret: reply says sign-in failed; the value is not logged; no retry loop (at most 2 attempts) | - | passed with a test service: wrong Google secret and wrong HA token: sign-in failed, one attempt each |
| R-130 | Expired or revoked login | BP 7 | 2 | Expired access token is refreshed and the command succeeds; a refused refresh token gives "sign in again" with the way to do it | - | passed with a test service: expired token refreshed and the command ran; revoked: `Sign in to Google again` with the command |
| R-131 | Bad data from a service | BP 7 | 2 | HTTP 500, HTML instead of JSON, missing fields, a mail with no subject, a 5,000-character title: handled, no crash | - | passed with a test service: 500, HTML, empty, 403, half and dropped replies, no subject, no title, 5,000-character title: plain message, no crash |
| R-132 | Bad data from the browser | BP 7 | 2 | Malformed JSON, unknown message type, non-audio bytes, a clip over 5 MB, text over 2,000 characters: refused, connection or app survives ; the three limits are in the config file (D-027) | - | pass: malformed JSON, unknown type, non-audio, 6 MB clip, 2,001 characters, 3 MB image: refused, connection alive |
| R-133 | Connection to a service dropped halfway | BP 7 | 2 | Mock closes mid-response on a read: clear error. On event insert where the save happened but the reply was lost: says it could not confirm, and a retry, which sends the same event ID made by Jarvis, leaves exactly one event (D-030) | - | passed with a test service: insert reply lost: `couldn't confirm`; asking again left exactly one event |
| R-134 | Browser connection dropped halfway | BP 7 | 2 | Drop the WebSocket mid-upload: nothing runs. Drop it after the command started: it runs at most once and shows in history | - | pass: drop mid-upload ran nothing; drop after the command started: ran once, in history |
| R-135 | Restart in the middle of a command | BP 12 | 2 | Kill the container during a slow command and during a pending confirmation: it comes back healthy, database passes `PRAGMA integrity_check`, nothing is run twice, the pending event is not saved | - | pass: own stack: killed during a slow insert: healthy, `integrity_check` ok, one event from one insert; killed with a question pending: yes afterwards saved nothing |
| R-136 | Instructions inside mail or calendar text are treated as data | BP 8 | 2 | A mail subject and event title "turn desk light off" or "yes" are read out and trigger nothing | - | passed with a test service: event titles `turn desk light off` and `yes` were read out and triggered nothing |
| R-137 | Spoken failures are spoken | DD How a command runs | 3 | R-126 and R-127 by voice clip also play the error reply; label synthetic | - | |
| R-138 | Two commands at the same time do not corrupt data | BP 3 (bug agent 1), derived | 2 | 20 parallel note adds give 20 rows with no "database is locked" error | - | pass: 20 parallel note adds: 20 ok, 20 rows |

## 10. Speed and resources

"Response time" is from the end of the clip (last byte received by the server) to the first reply audio being ready, median, local commands with Piper, on the ProBook, plugged in (D-031). Phone time and commands that call outside services are reported separately. Laptop numbers never pass these rows.

| ID | Requirement | Source | Wave | Pass condition | Needs | Result |
| --- | --- | --- | --- | --- | --- | --- |
| R-139 | Response time with Piper is 1.5 s | BP 9, DD Risks | 4 | On the ProBook, spoken local commands with Piper: median response time of at least 5 runs per command is 1.5 s or less; slowest and count also reported; calendar, mail and device commands listed separately with no target (D-031) | PROBOOK | |
| R-140 | Response time with Kokoro is measured | BP 12 | 4 | Median and slowest to filler line and to real answer reported for at least 5 runs; no target | PROBOOK | |
| R-141 | End-to-end time from the iPhone is measured | DD phase 3 | 4 | At least 5 runs, second tap to audible reply, median and slowest, reported apart from R-139 | ARCHIT IPHONE PROBOOK | |
| R-142 | Timing script covers the section 12 list | BP 12 | 4 | One script reports startup, page load, unlock, each command typed and spoken with Piper and Kokoro, each external call, and the test suite: median, slowest, runs (at least 5 where repeatable) | - | |
| R-143 | Section 12 timings repeated on the ProBook, kept apart from the laptop's | BP 12 | 4 | Report has two separate tables; missing values say "not measured", none estimated | PROBOOK | |
| R-144 | The whole app is limited to 4 CPU cores | BP 6 | 2 | `docker inspect` of every app container shows together they can use at most 4 cores, Home Assistant included (D-032); simulators and mocks do not count | - | pass: own stack `docker inspect`: jarvis and Home Assistant both on cpuset 0-3 |
| R-145 | The whole app is limited to 4 GB of RAM | BP 6 | 2 | Sum of memory limits of all app containers, Home Assistant included, is 4 GiB or less (D-032); simulators and mocks do not count | - | pass: 3 GiB + 1 GiB = 4 GiB, no extra swap. Idle after start 485 + 390 MiB (laptop) |
| R-146 | Peak and idle RAM measured with everything loaded | BP 9 | 4 | On the ProBook: idle, and peak during face match plus a Kokoro reply with all models and HA loaded; no container is OOM-killed in a 30 min run of 50 commands | PROBOOK | |
| R-147 | CPU only | BP 6 | 2 | No GPU packages in the image and no GPU setting in compose; models load on the CPU | - | pass: CPU torch wheel, no nvidia or cuda package, no GPU setting or device in the containers |

## 11. Privacy, security, logging, git

| ID | Requirement | Source | Wave | Pass condition | Needs | Result |
| --- | --- | --- | --- | --- | --- | --- |
| R-148 | Ports are published on 127.0.0.1 only, Home Assistant included | BP 8, CLAUDE.md | 2 | Every compose port mapping starts `127.0.0.1:`; no `network_mode: host` unless the service binds only to 127.0.0.1; with the stack running, the host's listening sockets for app ports are on 127.0.0.1 only (D-033) | - | pass: own stack: both ports bound to 127.0.0.1 only (netstat) |
| R-198 | App ports cannot be reached from another machine | BP 8 | 4 | A scan of the ProBook from another machine on its LAN, and from a tailnet device, finds no app or Home Assistant port open; only the Tailscale Serve HTTPS address answers on the tailnet | ARCHIT PROBOOK | |
| R-203 | Until unlock exists, nothing is served to other devices | C-07 | 1 | Before wave 4 no compose file, script or guide step turns on Tailscale Serve or publishes beyond 127.0.0.1, so an unlocked wave 1 build is reachable only from the machine itself (C-07) | - | pass: compose publishes `127.0.0.1:8000:8000` only, no Tailscale step; in-process peers 192.168.1.5, 100.101.1.2 and 10.0.0.9 got 403; a non-local site origin stops the app at start. The changed gateway rule was not rerun in a container (BS-27 stays accepted, D-056) |
| R-149 | Face, voice and speech run locally; audio and images go to no outside service | DD Access | 2 | After models are present, voice and unlock work with outbound network blocked | - | pass: production image with `--network none` (cap_drop ALL): PIN and face unlock, voice enrolment, five spoken commands with replies; `models` tests 14 passed. Synthetic voices, NASA photos |
| R-150 | Only numeric face and voice data is stored | DD Access, BP 6 | 2 | As R-081; `profiles` holds embeddings only | - | pass: `profiles` holds 512- and 1024-byte embeddings only |
| R-184 | Command audio and unlock camera frames are never persisted | BP 6, DD Access | 2 | After success, rejection, a forced handler or model error, and a connection dropped mid-upload: no recorded audio or camera image file exists in any volume or temp folder, and no database column holds recorded audio or image bytes, for both command clips and unlock frames (the cache of synthesised replies, R-096, is allowed) | - | pass: after success, rejection, model error, handler error and a dropped upload: only database files in data and temp folders |
| R-151 | No audio, photos, mail text or secrets in logs | BP 6 | 2 | Run every command and failure with marker strings in a mail subject, mail sender, token and PIN, at debug level too: a search of all container logs finds none, and no audio or image data | - | pass: marker words, PIN, tokens and cookie in no log line of the real containers or in-process runs. The app has no debug-level setting |
| R-152 | Mail, event and rejected speech text are not kept in history or audio cache | BP 6, DD Data model, gap, D-052 | 2 | A skill can mark a reply private: with a test skill and with the mail and calendar commands, history keeps only a summary; unclear input whose first word starts a private phrase stores no heard words, other unclear input keeps them, so a private command with a misheard first word is still stored (D-052); a rejected voice clip stores only "rejected", no transcript; synthesised audio of live replies is not written to disk (D-006, D-007) | - | pass: private skill, calendar and mail kept a summary only; rejected clip stored `rejected`; private reply text in no file |
| R-153 | Secrets and tokens stay out of git and are never asked for in chat | BP 8, DD Access | 2 | Google sign-in tokens are in a token file in the data volume, not in `.env` or the database; `.env` and the token file are gitignored; `.env.example` has names only; setup guide has Archit type secrets into the terminal or `.env` (D-005) | - | pass: token file in the data volume mode 0600; `.env` ignored; `.env.example` names only; guide has secrets typed into `.env` |
| R-154 | Nothing secret or personal is ever committed (replaces "repo must be private") | BP 8, D-001, CLAUDE.md | 0 | At every wave, a search of all commits (content, messages, author and committer) finds no secret, database, recording, image of a face, embedding, model file, mail text, real calendar data, email address other than a no-reply one, or absolute local path | - | pass: at repository state a37af1f `check_secrets.py --all` passed (95 commits, 420 file versions); own search of all patches found no token, private key or user path (the one hit is this file naming the pattern); only no-reply emails; the only binaries are the design diagram and the two placeholder avatars |
| R-155 | A secrets check runs before every push | BP 8 | 0 | The check is a documented command or hook, rejects a planted fake token and a `.db` file, and its run is noted for each push | - | partial, excused by D-057: documented; in a throwaway repo a clean commit passed and the planted token, `.db` file and others gave 20 findings, exit 1; the push log notes a passed run for the pushes after the first. The first push (91e6d68) came before the script existed and that cannot be redone. No hook |
| R-156 | Commits use the no-reply address; agents never push or change git identity; only the top orchestrator pushes, as the Archit-vibes GitHub account | D-003, D-034 | 0 | `git log --format='%ae %ce'` shows only no-reply addresses; before each push the top orchestrator checks that the active account is Archit-vibes; no agent report shows a push or an identity change by anyone else (D-034) | - | pass: all 95 commits have only the no-reply author and committer, named Archit-vibes; the remote reflog shows three pushes, each with a line in the push log; `gh auth status`: Archit-vibes active; the last push was 179e4f0, later commits are local |
| R-157 | Never force-push, delete data or remove files outside the project | BP 8, CLAUDE.md | 4 | Remote history is never rewritten; no script deletes outside the project or removes the data volume (reviewed; `deploy.sh` rollback keeps data) | - | |
| R-158 | No Funnel and no router port | BP 8 | 4 | On the ProBook `tailscale serve status` shows tailnet-only, Funnel off; Archit confirms no router port was opened | ARCHIT PROBOOK | |
| R-159 | sudo commands are shown first and run only after a yes; desktop and theme settings are untouched | BP 8 | 4 | Final report lists every system change and its undo; Archit confirms each sudo had a yes | ARCHIT PROBOOK | |
| R-160 | Real Google account is used only after Archit's yes, and nothing costs money without it | BP 2, BP 7 | 4 | The decision log or report records the yes before first real use | ARCHIT GOOGLE | |
| R-161 | Versions are pinned and each model's licence is recorded | BP 6, BP 8 | 2 | No unpinned Python, npm or image version (lock files or exact pins); every model in use at that wave (Whisper, Piper voice, YuNet, SFace and Resemblyzer in wave 2; Kokoro from wave 3) has a row under Model licences with source and date (D-035) | - | pass: lock files and package.json exact, image tags pinned; every wave 2 model has a licence row (Piper amy recorded as not confirmed) |
| R-206 | The face models' licences are recorded before use, and no model file is committed or shipped | D-035, D-051 | 2 | `decisions.md` has the YuNet and SFace licences, sources and date, recorded before the first code that loads them; no model file is in git or in any published image or release; YuNet and SFace are kept only if they pass the tests with real people (R-082 to R-084), else the choice is sent back up (D-051) | - | pass: licence rows dated before the code that loads them; no model file in git or a published image. The keep-or-replace decision still waits for real people (R-082 to R-084) |
| R-162 | One config file in git holds model settings; `.env` holds only the site address and secrets | BP 6 | 2 | Changing a value there changes behaviour after restart; `.env.example` has no other kind of key | - | pass: own stack: timezone changed in a mounted copy of the config, restart, `what time is it` changed; `.env.example` has the site address and secrets only |

## 12. Deployment to the ProBook

| ID | Requirement | Source | Wave | Pass condition | Needs | Result |
| --- | --- | --- | --- | --- | --- | --- |
| R-163 | Same Dockerfiles, versions, models and settings on both machines | BP 6, DD Development | 4 | Same commit on both; model checksums equal; only `.env`, secrets and database differ | PROBOOK | |
| R-164 | A Python version supported by all libraries is pinned in the image | DD Risks | 1 | Base image tag or digest fixes the Python version | - | pass: Dockerfile pins `python:3.13.18-slim-trixie` (unchanged; the container was checked at 179e4f0, not rerun) |
| R-165 | Docker and Tailscale are installed and the site opens over Tailscale Serve HTTPS from iPhone and laptop | BP 9, DD phase 1, C-07 | 4 | Both load the page with a valid certificate; a device off the tailnet cannot (C-07) | ARCHIT IPHONE PROBOOK | |
| R-166 | The ProBook keeps running with the lid closed while plugged in | BP 9 | 4 | Lid closed for 30 minutes: site still answers | ARCHIT PROBOOK | |
| R-167 | Jarvis starts after a reboot | BP 9 | 4 | After reboot with nobody logging in, the site answers and a saved note is still there | ARCHIT PROBOOK | |
| R-168 | `deploy.sh` backs up, pulls, rebuilds, restarts, checks health, and rolls back on failure | BP 9, DD Development | 4 | On the laptop with a test commit that fails health: the previous version runs again, data intact, exit code non-zero; a good commit deploys | - | |
| R-197 | Rollback works when the new version changed the database schema | BP 9 | 4 | Deploy a test commit that changes the schema and then fails health: the previous version runs and is healthy, with the pre-deploy data, using the backup if the old code cannot read the new schema | - | |
| R-169 | Rollback is tested on the ProBook | BP 9 | 4 | Same as R-168 on the ProBook | PROBOOK | |
| R-170 | A health check reports whether the app works | BP 9 | 1 | Endpoint returns 200 only when the database opens and skills loaded; non-200 when the database is unreadable | - | pass: own server: 200 normally, 503 with a corrupt database at start and after corrupting it while running, 503 with a failed skill migration (container health not rerun) |
| R-171 | The database is backed up every day, and the backup restores | BP 9, DD phase 2 | 2 | Script makes a consistent copy while the app writes; restoring it into an empty volume shows the same notes; the backup contains no Google token file (D-005) | - | pass: backup made while notes were being written: integrity ok, restored into an empty data folder with the same notes, no sessions, no token |
| R-196 | The daily backup is actually scheduled | BP 9, DD phase 2 | 2 | The installed setup contains a daily schedule; with a controlled clock or a shortened test interval a new backup file appears with no manual command; a failed backup is logged and shown | - | pass: cron job at `backup.hour`; with a 2 s test interval a backup appeared with no command; a failing one is logged and recorded `ok: false` |
| R-172 | Daily backup to another device that Archit chooses | BP 9, DD Risks | 4 | A file dated today and yesterday is on that device and one restores | ARCHIT PROBOOK | |
| R-173 | Archit's checks, one at a time, with results recorded | BP 9 | 4 | iPhone page and mic, face unlock, voice match, others failing, note saved and read back, reboot: each has a dated result | ARCHIT IPHONE PEOPLE PROBOOK | |

## 13. Tests, records and final test

| ID | Requirement | Source | Wave | Pass condition | Needs | Result |
| --- | --- | --- | --- | --- | --- | --- |
| R-174 | The automated suite covers unit, integration and browser tests at iPhone and laptop sizes, and passes | BP 3-5 | 4 | One documented command runs all; 0 failed; any skip is listed with its reason | - | |
| R-175 | A fresh clone with an empty database starts using only the README | BP 12 | 4 | Follow README steps only, on a new clone: site up, first note saved | - | |
| R-176 | Every fixed bug has a test that would have caught it | BP 4 | 4 | Each closed line in `docs/bugs.md` names a test | - | |
| R-177 | Each wave ends with tests passing, no critical or high bug open, requirements passed or excused, and a tag | BP 5 | 4 | `docs/bugs.md`, the wave summary and a git tag exist for each wave | - | |
| R-178 | Decisions that went to an orchestrator and all conflicts are logged | BP 2 | 4 | Each entry has all fields listed in BP 2 | - | |
| R-179 | Times come from the system clock; waiting for Archit is separate | BP 10 | 4 | `docs/timings.csv` rows are written by the script; waiting rows are marked | - | |
| R-201 | `docs/status.md` is kept current | BP 10 | 0 | At each wave end and after any restart it states wave, who is doing what, open bugs, questions for Archit and next step, matching the repository | - | pass: judged at a37af1f: `docs/status.md` states wave 1, fix round 2 and the retest, the 12 new bugs (and that `bugs.md` was then behind), questions for Archit and the next step; `git tag` has `wave-0` only |
| R-202 | Reports and bugs follow the required layout | BP 11 | 0 | One report per agent in `docs/reports/wave-<n>/`, at most 40 lines; a short `summary.md` with build and quality parts; `docs/bugs.md` has one line per bug with ID, severity, file:line, status, owner | - | pass: every report in `docs/reports/wave-0/` and `wave-1/` is one file per agent, 40 lines or fewer; both `summary.md` files have Build and Quality parts; `docs/bugs.md` has one line per bug with ID, severity, file:line, status and owner (TF-03 names README without a line) |
| R-180 | Final test covers: every feature and command by typing and by voice clip, both personalities, both wake names, adding a command and a skill, unlock, session end, PIN, calendar, mail, light, plug, history | BP 12 | 4 | `docs/reports/final-test.md` has a result for each item by name | - | |
| R-181 | Final test tries failures: wrong face, wrong voice, wrong PIN, unclear command, no to an event, Google offline, Home Assistant offline, restart mid-command | BP 12 | 4 | A result for each of the eight | - | |
| R-182 | The top orchestrator does the final test itself, not another agent: it goes through this file line by line, states disagreements, sends breakage to the fix loop and retests | BP 12 | 4 | `final-test.md` states who ran it (the top orchestrator) and has a result per ID; R-180 and R-181 are its own runs | - | |
| R-183 | Final report has the ten items of BP 13 | BP 13 | 4 | `docs/FINAL_REPORT.md` has all ten; missing numbers say "not measured" | - | |

## Out of scope

Anything built from this list is flagged as unasked.

- Phase 8 extras (C-01): morning briefing, phone reminders, modes, laptop control, proactive alerts, guest mode, and general confirmation of risky commands beyond R-012.
- LLM or free conversation; more than one enrolled user; protection against replayed recordings or printed photos; public internet access; native iPhone app (DD Out of scope).
- Final art, fancy graphics, animation, idle and talking poses (C-02); a larger command set.
- Buying devices or hardware, SSD move, a ProBook microphone, hands-free listening; ceiling-fan control hardware.
- Brightness, colour or warmth commands (D-028); editing or deleting events or mail; sending mail.
- Speed test (DD phase 0): already done, per the design. Its numbers do not pass any row here.

## Open items

### Decided

The full text is in `decisions.md`.

| Item | Decision | Rows that cite it |
| --- | --- | --- |
| G-01 | D-005 | R-153, R-171 |
| G-02 | D-006 | R-115, R-152 |
| G-03 | D-007 | R-152 |
| G-04 | D-008 | R-012, R-044, R-046, R-199 |
| G-05 | D-009 | R-068, R-075 |
| G-06 | D-010 | R-071 |
| G-07 | D-011 | R-005 |
| G-08 | D-012 | R-072, R-074 |
| G-09 | D-013 | R-020, R-021 |
| G-10 | D-014 | R-027, R-028 |
| G-11 | D-015 | R-031, R-039, R-185, R-186 |
| G-12 | D-016 | R-031, R-042 |
| G-13 | D-017 | R-015, R-185, R-093 |
| G-14 | D-018 | R-017, R-018 |
| G-15 | D-019 | R-026 |
| G-16 | D-020 | R-032, R-112, R-204 |
| G-17 | D-021 | R-051 |
| G-18 | D-022 | R-048, R-049, R-062 |
| G-19 | D-023 | R-054 |
| G-21 | D-024 | R-013 |
| G-22 | D-025 | R-036, R-109 |
| G-23 | D-026 | R-187, R-024, R-041 |
| G-24 | D-027 | R-085, R-132 |
| G-26 | D-028 | R-124 |
| G-27 | D-029 | R-128 |
| G-28 | D-030 | R-133 |
| G-29 | D-031 | R-139 |
| G-30 | D-032 | R-144, R-145 |
| G-31 | D-033 | R-205, R-125, R-148 |
| G-32 | D-034 | R-156 |
| G-33 | D-035, replaced by D-051 | R-161, R-193, R-206 |
| G-34 | C-07 | R-203, R-165 |
| G-35 | C-06 | R-072 |
| G-36 | D-037 | R-188 |
| G-37 | D-038 | R-190 |
| G-38 | D-039 | R-192 |
| G-39 | D-040 | R-067 |
| G-40 | D-041 | R-200 |
| G-41 | D-042 | R-199 |
| G-42 | D-043 | R-185 |

### Still open, listed in `decisions.md`

| Item | Working value used above | Needs | When |
| --- | --- | --- | --- |
| G-20 Pass level for real voice, face and name tests | 9 of 10 for Archit, 0 of 10 for others | Archit's confirmation | Before the tests with real people |
| G-25 Google sign-in may expire after 7 days while the app is in testing mode | R-116 only requires the check and telling Archit | Check of current Google docs, then Archit's choice | Before real Google access |
