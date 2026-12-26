# Decision log

One entry per doubt that went up to an orchestrator, plus conflicts between the build prompt and the design doc.
Columns: who recommended it / who decided it (build orchestrator, quality orchestrator, top orchestrator, Archit).

## Conflicts: build prompt against design doc (the prompt wins)

| ID | Wave | Topic | Design doc | Build prompt (used) | Decided by | Undo |
| --- | --- | --- | --- | --- | --- | --- |
| C-01 | 0 | Phase 8 extras | Last phase of the build | Not built now | Archit | Add each as a skill folder later |
| C-02 | 0 | Look of the site | Full-screen graphic dashboard, light graphics | Plain and basic, placeholder images, display separate from logic | Archit | Redesign the display layer |
| C-03 | 0 | First smart devices | WiZ colour bulb and 16 A plug | WiZ tunable-white tube light and one plug, both simulated | Archit | Change the simulator's device profile |
| C-04 | 0 | Name in typed commands | "The phrase must begin with a personality's name" | Required when speaking, optional when typing | Archit | One check in the matcher |
| C-05 | 0 | Unclear command | "Offers the closest command or asks for a repeat" | Run nothing and suggest the closest command | Archit | Matcher reply text |
| C-06 | 0 | PIN (G-35) | "Suggested, for later", though phase 4 also lists it | Built now as the backup unlock | Archit | Turn the PIN route off |
| C-07 | 0 | First run on the ProBook (G-34) | End of phase 1 | Wave 4. Nothing without an unlock is served to other devices before then | Archit | Deploy earlier |

## Decisions

| ID | Wave | Doubt | Options | Choice | Why | Recommended by | Decided by | Undo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| D-001 | 0 | The GitHub repo is public, but the prompt says it must be private | Make it private / keep it public | Keep it public and push to it | Archit does not expect others to use it and may make it private later | top orchestrator recommended private | Archit | Change visibility in the GitHub settings; anything already pushed may have been copied |
| D-002 | 0 | Which commit agent worktrees start from | Remote default branch / local HEAD | Local HEAD (`worktree.baseRef: head`) | Nothing is pushed yet, so the remote has no code | top orchestrator | top orchestrator | Remove it from `.claude/settings.json` |
| D-003 | 0 | Which email goes on commits in a public repo | Global git email / GitHub no-reply address | No-reply address, for this repo only | Keeps a work email out of public history | top orchestrator | top orchestrator | `git config --local --unset user.email` |
| D-004 | 0 | Agents did not get `CLAUDE.md` automatically in the chain test | Copy the rules into every agent file / tell each agent to read the file first | Read the file first | One copy of the rules to maintain | build orchestrator raised it | top orchestrator | Edit the first line of each agent file |
| D-005 | 0 | G-01 Where Google sign-in tokens live | Token file in the data volume / `.env` / database | Token file in the data volume, left out of git and of database backups | The app should not rewrite `.env`, and backups leave the machine | accuracy agent | top orchestrator | Easy: move the file |
| D-006 | 0 | G-02 Mail and event text in history | Store a neutral summary / store everything | A skill can mark a reply private; history keeps only a summary | Fetched, not copied; history is backed up | accuracy agent | top orchestrator | Easy in code; old backups keep what they had |
| D-007 | 0 | G-03 Transcript of a rejected voice | Keep only "rejected" / keep the text | Keep only "rejected" | It is another person's speech | accuracy agent | top orchestrator | Easy |
| D-008 | 0 | G-04 How a yes is given | Spoken without a name / name required / tap | Tap Yes or No, type it, or say it with or without a name. The question expires after 60 s and any other input cancels it. A spoken answer must pass the voice check; if the clip is too short to check, nothing is saved and Jarvis asks for a tap or a longer answer | A lone "yes" may be too short to recognise a voice reliably | accuracy agent | top orchestrator | Easy: matcher and config |
| D-009 | 0 | G-05 First enrolment | PIN set in the server terminal first / first visitor enrols | PIN from the terminal first. Only health, static files and the unlock routes work without a session | Otherwise any device on the network could become the owner | accuracy agent | top orchestrator | Medium |
| D-010 | 0 | G-06 What counts as use for the 20 minutes | Commands and clicks that act / any request | Commands and clicks that act. Background refresh and rejected clips don't count | An open dashboard would never lock | accuracy agent | top orchestrator | Easy |
| D-011 | 0 | G-07 Does "no core changes" cover the web pages | Skill screens may live in `web/` / plug-in screens | Skill screens may live in `web/`; `core/` never changes, and a skill without its own screen needs no change anywhere else | Plug-in screens are a large design nobody asked for | accuracy agent | top orchestrator | Medium |
| D-012 | 0 | G-08 PIN rules | 6+ digits, 5 tries, 15-minute lock / 4 digits | 6+ digits, 5 tries, then a 15-minute lock that the terminal can clear | Cheap and strong enough | accuracy agent | top orchestrator | Easy: config |
| D-013 | 0 | G-09 Built-in phrases after a restart | Seed once and keep edits / reseed every start | Seed once and keep edits; duplicates are refused with a message | Otherwise edits on the website are lost | accuracy agent | top orchestrator | Medium: schema |
| D-014 | 0 | G-10 Time zone | Git config file / read from the host | Git config file | Same on both machines; the design doc already shows the country | accuracy agent | top orchestrator | Easy |
| D-015 | 0 | G-11 Days and times understood | Fixed list, ask when unclear / guess | The list in G-11. A bare "5" asks for am or pm, and a past time is refused | No silent guesses | accuracy agent | top orchestrator | Easy |
| D-016 | 0 | G-12 Event length and calendar | 60 minutes on the main calendar / ask each time | 60 minutes on the main calendar, stated when asking for the yes | Usual default | accuracy agent | top orchestrator | Easy |
| D-017 | 0 | G-13 What "exactly as said" means | Drop one final full stop from speech / keep it | Typed text loses only outer spaces; speech also loses one final full stop | Matches the "call Yuki" example | accuracy agent | top orchestrator | Easy |
| D-018 | 0 | G-14 When a match is unsure | Cutoff and margin in config / fixed in code | Cutoff and margin over second best, in config, tuned on a fixed list of right and wrong inputs | Measurable and adjustable | accuracy agent | top orchestrator | Easy |
| D-019 | 0 | G-15 "read my notes" | 5 newest and the total / all | 5 newest and the total; the site shows the rest | All is too long to listen to | accuracy agent | top orchestrator | Easy |
| D-020 | 0 | G-16 Mail access | `gmail.metadata` / `gmail.readonly` | `gmail.metadata`, 5 newest unread in the inbox and the total. Builder must confirm in current docs that it can list unread mail | Cannot read mail bodies, which Jarvis does not need | accuracy agent | top orchestrator | Easy, but needs a new sign-in |
| D-021 | 0 | G-17 "Hey Jarvis" | Name must come first / allow "hey" | Name must come first | The prompt says at the start | accuracy agent | top orchestrator | Easy |
| D-022 | 0 | G-18 Loading and checking personalities | At restart / live | At restart. Names that sound too alike, or equal a command's first word, are refused with a clear message | Same as skills | accuracy agent | top orchestrator | Easy |
| D-023 | 0 | G-19 Active personality | One for all devices / per device | One stored setting that survives a restart | Matches the design's settings table | accuracy agent | top orchestrator | Easy |
| D-024 | 0 | G-21 Skill events | Scheduler and contract only / push to the page | Scheduler and contract only; results go to history | Push belongs to the extras | accuracy agent | top orchestrator | Easy |
| D-025 | 0 | G-22 Which machine the graphs show | Host / container | Host CPU and memory, and the disk holding the data | "Server graphs" | accuracy agent | top orchestrator | Easy |
| D-026 | 0 | G-23 Extra wordings | Only the design's "write down {text}" / more | Only that one, plus both apostrophe styles and "what is" for "what's" | The command list stays basic | accuracy agent | top orchestrator | Easy |
| D-027 | 0 | G-24 Input limits | 30 s, 5 MB, 2,000 characters / none | 30 s, 5 MB, 2,000 characters, in config | Protects the 4 GB limit | accuracy agent | top orchestrator | Easy |
| D-028 | 0 | G-26 Dimming and fans | On and off only / more commands | On and off only; the fan uses a test device | Not in the starter commands | accuracy agent | top orchestrator | Easy |
| D-029 | 0 | G-27 Slow services | 10 s / longer | 10 s per outside call, in config | Keeps replies responsive | accuracy agent | top orchestrator | Easy |
| D-030 | 0 | G-28 Double calendar events | Send our own event ID / only warn | Send our own event ID, so a retry cannot create a second event | Small effort | accuracy agent | top orchestrator | Easy |
| D-031 | 0 | G-29 What the 1.5 s target measures | Server side / phone to ear | End of clip to first audio ready, median, local commands with Piper, on the ProBook. Phone time and outside services are reported separately | Same method as the design's 1.04 s | accuracy agent | top orchestrator | Easy: measure again |
| D-032 | 0 | G-30 Does Home Assistant count in the limits | Yes / no | Yes: all app containers together get 4 cores and 4 GB. Simulators don't count | "The whole app" | accuracy agent | top orchestrator | Easy |
| D-033 | 0 | G-31 Home Assistant networking | Bridge network / host network | Bridge network, port on 127.0.0.1, WiZ devices added by IP address. Try it early with the simulator | Keeps the 127.0.0.1 rule | accuracy agent | top orchestrator | Medium |
| D-034 | 0 | G-32 GitHub account | Record it / leave it | Agents never push and never change git identity; only the top orchestrator pushes, as Archit-vibes | Later agents don't see the chat | accuracy agent | top orchestrator | Easy |
| D-035 | 0 | G-33 Face model licence | Check, then keep InsightFace / another model | Keep InsightFace for now. The builder checks and records the licence before use, and never commits or ships the model. If it does not allow personal use, send it back up | Design doc's pick | accuracy agent | top orchestrator | Medium: enrol again |
| D-036 | 0 | Orchestrators hand back to the top whenever they pause for a worker | Top resumes them each time / they wait on a marker file | Wait on a marker file in `logs/done/` | Fewer hand-backs, and no half-finished reports | top orchestrator | top orchestrator | Edit the two orchestrator files |
| D-037 | 0 | G-36 Matching device names | Exact linked name / fuzzy | Exact linked name, ignoring case, punctuation and a leading "the". Anything else runs nothing and suggests the closest | Never switch the wrong device | quality orchestrator | top orchestrator | Easy |
| D-038 | 0 | G-37 A name plus an unclear command | Switch / don't switch | Switch, run nothing, and the one called gives the suggestion | "The one I call answers"; only a failed voice check blocks a switch | quality orchestrator | top orchestrator | Easy |
| D-039 | 0 | G-38 Face check on reload within 20 minutes | Ask on every load / keep the live session | Keep the live session | The prompt ends a session after 20 minutes without use, and iPhone web apps reload often. Someone holding the unlocked phone could reopen it in that time | quality orchestrator | top orchestrator | Easy: one setting |
| D-040 | 0 | G-39 Face and voice test data | Openly licensed images fetched by script / generated / Archit's own | Openly licensed images fetched at test time with checksums, Piper voices labelled synthetic, fake embeddings in unit tests | No face images in a public repo | quality orchestrator | top orchestrator | Easy |
| D-041 | 0 | G-40 Address of the mock Google server | Test compose override / git config / `.env` | An override only the test compose file sets, with a visible warning when it is on | Real endpoints by default | quality orchestrator | top orchestrator | Easy |
| D-042 | 0 | G-41 Shortest clip for the voice check | One minimum for everything / only for yes and no | Only for yes and no until real voices are measured; everything else relies on the score cutoff | A fixed minimum could stop a bare name from switching | quality orchestrator | top orchestrator | Easy: config |
| D-043 | 0 | G-42 Calendar titles containing "on" or "at" | Split at the end / at the first match | Day and time come from the end of the sentence | Titles such as "lunch on the lawn" stay whole | quality orchestrator | top orchestrator | Easy |
| D-044 | 0 | The contract compared personality names by spelling only, so "Yuki" and "Yookey" would both load | Spelling only / spelling and sound | Spelling and sound: refuse when either is too alike | The prompt says names that sound too alike are refused, and D-022 already decided it | top orchestrator, from the contract review | top orchestrator | Easy: one check |
| D-045 | 0 | Python version, memory split and Host header check in the contract | As proposed / other values | Python 3.13; 3 GB for Jarvis and 1 GB for Home Assistant on the same 4 cores; requests with an unknown Host are refused | Fits the limits; both memory figures must be measured in wave 2 | build orchestrator | top orchestrator | Easy: compose and config |
| D-046 | 0 | Any unlocked session could replace the face and voice data (BS-09) | Session only / session and PIN | Starting an enrolment needs the PIN, and a new PIN ends all sessions | Someone holding an unlocked phone could otherwise become the owner for good | quality orchestrator | top orchestrator | Easy |
| D-047 | 0 | Face unlock had no limit on tries (BS-03) | None / lock like the PIN | Lock like the PIN, with a separate counter, so the PIN still works | Stops endless guessing | quality orchestrator | top orchestrator | Easy: config |
| D-048 | 0 | Backups hold face and voice numbers and the PIN hash (BS-10) | Plain copy / encrypt the copy that leaves the machine | Sessions left out, owner-only file access, and encryption before a backup leaves the ProBook. Archit must keep the key somewhere safe, or that copy cannot be opened | Personal data on another device | quality orchestrator | top orchestrator | Medium |
| D-049 | 0 | A "lock now" action nobody asked for (AC-13) | Remove / keep | Keep | Small, and useful because a reload no longer asks for the face (D-039) | quality orchestrator | top orchestrator | Easy |
| D-050 | 0 | The remaining contract and skeleton findings | Fix now / later | Accept the smallest fix listed for each in `bugs.md`; those for wave 1 are built now | Cheap before the code exists | quality orchestrator | top orchestrator | Easy |
| D-051 | 0 | Face model, replacing D-035 | InsightFace / OpenCV YuNet and SFace | YuNet and SFace. Keep them only if they pass the tests with real people; otherwise bring the choice back up | About 39 MB of model files instead of 326 MB, and open licences. Accuracy may be somewhat lower and is not measured yet | build orchestrator | top orchestrator; Archit left the choice to it, asking for what works better and uses fewer resources | Medium: enrol the face again |
| D-052 | 1 | Keeping private words out of history (BS-07) clashes with showing unmatched input in history (R-108) | Drop the words of every unclear input / only when it starts like a private command | Only when its first word starts a private phrase. A private command with a misheard first word is still stored | Archit wants to see what was not understood; history stays on Archit's own devices | build orchestrator | top orchestrator | Easy |
| D-053 | 1 | "write own books" saved a note, because "own" is close to "down" (BL-36) | Keep typo tolerance / exact words before free text | In phrases that take free text or an event title, the fixed words must be exact. Other phrases still allow small typos | Saving a wrong note is worse than asking again | quality orchestrator | top orchestrator | Easy |
| D-054 | 1 | "note ... and then" lost the "..." (AC-16) | Leave / keep marks that stand apart | Keep them | Free text is kept exactly | quality orchestrator | top orchestrator | Easy |
| D-055 | 1 | More ways to say a day and time (BL-37) | Keep the short list / add forms speech to text is likely to write | Add "5th March", "March 5th", "12 noon" and "5.30 pm". "next Friday" stays refused, with a question, because it can mean two dates | Clear forms should work; unclear ones are never guessed | bug-logic raised it | top orchestrator | Easy |
| D-056 | 1 | Other containers on the laptop can reach the app before unlock exists (BS-27) | Fix now / accept until wave 2 | Accept until the wave 2 unlock, then retest | Test data only, and the port is not reachable from the network | quality orchestrator | top orchestrator | Not needed |
| D-057 | 1 | The first push came before the secrets check existed (R-155) | Fail / excuse | Excused. The whole history has been scanned since and passes | It cannot be redone | quality orchestrator | top orchestrator | Not needed |
| D-058 | 1 | Side effects of fix round 1 | Accept / change | Accept: a skill whose phrase starts with an installed personality's name is skipped; `.gitignore` drops images and audio except the listed folders; `read_count` is capped at 100; skill routers with start-up hooks are refused; at most 96 connections and 64 sockets | Each keeps the app running or private data out of git. The connection limits assume the models use up to 2 GB, so measure that in wave 2 | build orchestrator | top orchestrator | Easy |

## Still open

| Item | Needs | When |
| --- | --- | --- |
| G-20 Pass level for real voice, face and name tests. Working value: 9 of 10 for Archit, 0 of 10 for others | Archit's confirmation | Before the tests with real people |
| G-25 Google sign-in. Checked: 7 days in testing mode, no such limit in Google's new Personal mode | Archit's choice. Recommended: a new project in Personal mode, which cannot be converted later | Before real Google access |
| R-125 Newer WiZ firmware may refuse commands from Home Assistant | Archit should know before buying | Before buying |

## Model licences

| Model | Licence | Source | Checked on |
| --- | --- | --- | --- |
| faster-whisper `base` (Systran conversion of OpenAI Whisper base) | MIT | https://huggingface.co/Systran/faster-whisper-base | 2026-12-26 |
| Resemblyzer `pretrained.pt` | Apache-2.0 (repo); no separate statement for the weights | https://github.com/resemble-ai/Resemblyzer | 2026-12-26 |
| Piper `en_US-amy-medium` | Not confirmed (card says "See URL"); personal use, not redistributed | https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/amy/medium | 2026-12-26 |
| Kokoro-82M v1.0 ONNX and voices | Apache-2.0 | https://huggingface.co/hexgrad/Kokoro-82M | 2026-12-26 |
| InsightFace models (not used yet; D-035 to be revisited) | Non-commercial research only | https://github.com/deepinsight/insightface | 2026-12-26 |
| YuNet `face_detection_yunet_2023mar.onnx` (face finding) | MIT | https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet | 2026-12-26 |
| SFace `face_recognition_sface_2021dec.onnx` (face match) | Apache-2.0; training data not stated on the model page | https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface | 2026-12-26 |
