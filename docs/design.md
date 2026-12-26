# Jarvis design doc

Dec 26, 2026 · @Archit

## Summary

Jarvis is a voice-operated website that runs on the spare HP ProBook and carries out fixed commands for one person. It opens on a face match, checks the voice on every command, and speaks its replies.

Three decisions shape the design:

- **One core app plus skills.** Every feature is a separate skill, so new ones are added without changing the core.
- **Fixed commands, no LLM.** Phrases are matched to actions, which suits a CPU-only machine with 8 GB of RAM.
- **Tailscale is the lock.** Face and voice decide who Jarvis responds to; Tailscale decides which devices can reach it.

## Scope

### Must have

- Voice-operated website, hosted on the ProBook
- Access from phone and laptop over Tailscale
- Custom commands, with new ones added from the website
- Any personality’s name as the wake phrase, such as “Jarvis” or “Yuki”
- Spoken replies
- Face unlock and voice match for one person
- Quick notes by voice
- Calendar: read and add events
- Mail: read
- Smart lights, plugs and fans, each added by name
- Skill system for adding features
- Graphic dashboard with live server graphs and recent commands
- Switchable personalities, each with its own look, voice and fun replies

### Suggested, for later

- Control of the other laptop
- Morning briefing after unlock
- Modes such as “study mode”
- Reminders sent to the phone
- Proactive alerts
- Limited guest mode
- Confirmation before risky commands
- PIN as a backup unlock

### Out of scope

- Free-form conversation or any LLM
- More than one enrolled user
- Protection against replayed recordings or printed photos
- Access from the public internet
- A native iPhone app; the website is added to the Home Screen instead

## Architecture

Jarvis is a single app with a small core and pluggable skills, not a set of microservices. The core listens, checks who is speaking, matches the command and replies; skills do everything else.

![Diagram: One core handles every command and skills do the work (Jarvis architecture · browser, core, skills and outside services)](images/chart-39a332d9dad25787.png)

+ Phone or laptop browser · Dashboard, mic, camera, command editor
+ Core app on the ProBook
  + Face unlock · Once, when the site opens
  + Voice check · On every spoken command
  + Speech to text · Runs beside the voice check
  + Command matcher · Phrase to skill action
  + Skill runner · Loads and calls skills
  + Spoken reply · In the personality's voice
+ Skills, one folder each
  + Later, added the same way: briefing, modes, reminders, laptop control
  + Notes · Save and read back
  + Calendar · Read and add events
  + Mail · Read only
  + Smart home · Lights, plugs, fans
+ SQLite · Notes, plus the core's own data
+ Calendar and mail accounts · Fetched when asked, not copied
+ Home Assistant · Talks to the devices
+ Phone or laptop browser ↔ Core app on the ProBook: HTTPS over Tailscale
+ Command matcher → Skill runner
+ Skill runner → Spoken reply
+ Skill runner → Skills, one folder each
+ Notes → SQLite
+ Calendar → Calendar and mail accounts
+ Mail → Calendar and mail accounts
+ Smart home → Home Assistant
+ Command matcher ← Face unlock; Voice check; Speech to text

The core never contains feature code, so notes, calendar and future features can change without touching the unlock or voice path.

## How a command runs

Face is checked when the site opens, and again after 20 minutes without use; voice is checked on every command. The mic button starts each recording, and the phrase must begin with a personality’s name.

| Step | What happens | If it fails |
| --- | --- | --- |
| 1. Unlock | A camera frame is compared with the saved face data, and a match starts a session | Site stays locked and offers a retry |
| 2. Record | The browser sends the clip to the server over a WebSocket | Shows a connection error |
| 3. Check voice | The clip is compared with the saved voice data | “Sorry, I only listen to Archit.” |
| 4. Transcribe | Speech becomes text while the voice check runs | Asks for a repeat |
| 5. Match | Text is compared with saved phrases, and details such as a time are pulled out | Offers the closest command or asks for a repeat |
| 6. Run | The matching skill carries out the action | Says what went wrong |
| 7. Reply | The result is shown and spoken | Shows the text only |

Nothing runs until both the voice check and the match have passed. Typed commands skip steps 2 to 4 but still need an unlocked session.

## Skills

A skill is one folder with a manifest and a handler, and the core loads every folder in `skills/` at startup. Adding a feature means adding a folder.

```yaml
# skills/notes/skill.yaml
name: notes
actions:
  add:
    phrases:
      - "note {text}"
      - "write down {text}"
    confirm: false
  read_latest:
    phrases:
      - "read my last note"
    confirm: false
events: []
```

```python
# skills/notes/handler.py
async def add(ctx, text: str) -> str:
    await ctx.db.execute("INSERT INTO notes (text) VALUES (?)", (text,))
    return "Noted."
```

- **Reply:** the handler returns text, and the core shows and speaks it.
- **Confirm:** `confirm: true` makes the core ask “are you sure?” before running the action.
- **Events:** a skill can also run on a schedule or a system event, which is how briefings and alerts fit in later.
- **Failures:** an error in one skill is caught and reported, so the core keeps running.

Commands added from the website link a new phrase to an action that a skill already offers. A new kind of action still needs code.

## Dashboard and personalities

The site opens on a full-screen dashboard, and one click on it changes who is talking. Jarvis is one personality; an original anime-style character can be another.

The dashboard shows the active character, CPU, memory and disk graphs, recent commands, connected devices and the mic button. Graphics stay light, using CSS and small images rather than 3D, and they are drawn by the phone or laptop, not the ProBook.

Each personality is a folder, loaded the same way as a skill:

```yaml
# personalities/jarvis/personality.yaml
name: Jarvis          # also the wake phrase
also_heard_as: []     # common mishearings, from tests
avatar: avatar.png
theme: blue
voice_engine: piper   # or kokoro
voice: en_US-amy-medium
replies:
  how are you:
    - "All systems normal."
    - "Running warm, but happy to help."
  tell me a monologue:
    - "file: monologue-1.txt"
```

- **What changes:** the name, look, voice and fun replies.
- **What stays the same:** real commands such as notes, calendar and lights work in every personality.
- **Fun replies are pre-written.** One is picked at random, so no LLM is needed, but the character cannot hold a real conversation.

The first two personalities are a calm, slightly robotic assistant and an anime-style female character. Saying "Jarvis" or "Yuki" wakes that character, who then answers and stays active until the other is called or clicked. A new personality's name works as soon as it is added.

| Voice | Language | Fit |
| --- | --- | --- |
| [Piper](https://piperhub.org/voices/language/en/), such as Amy | English | Robotic assistant |
| [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md), `af_heart` with a small pitch raise | English | Anime-style character; bright, though not a true anime voice |

Voices cloned from an existing anime character are left out, because they copy a real voice actor.

## Smart devices

Any light, plug or fan can be added from the website with a name, and “turn {name} off” then works without new code. The device is first paired in its own app and connected to Home Assistant; the website then links the chosen name to it.

Philips WiZ is the suggested first buy. [Home Assistant controls WiZ lights and plugs over the local network](https://home-assistant.io/integrations/wiz), with no hub needed.

| Device | Price seen | Fit |
| --- | --- | --- |
| Philips WiZ 9 W colour bulb, B22 | [₹2,499 for 4](https://www.amazon.in/Philips-Connected-Dimmable-Compatible-Assistant/dp/B07XLS98FQ), about ₹625 each | First choice for lights |
| Philips WiZ 16 A smart plug | [₹849](https://www.amazon.in/PHILIPS-Controlled-Compatible-Consumption-Monitoring/dp/B0C6GBKWXN) | First choice for a table fan or lamp |
| Tapo L530B colour bulb, B22 | [₹639](https://www.reliancedigital.in/product/tp-link-tapo-l530b-smart-wi-fi-led-bulb-multicolor-l2zosd) | Backup; [one user needed an extra app setting](https://itsfoss.com/add-tapo-bulb-home-assistant/) to connect it |

Prices were seen in searches on 26 December 2026 and change often.

- **Wall switch:** a smart bulb responds only while its wall switch is on.
- **Ceiling fan:** a wired ceiling fan cannot use a smart plug; it needs a smart fan controller fitted by an electrician.

## Data model

One SQLite file holds everything Jarvis owns. Calendar events and mail stay with their provider and are fetched when asked for.

| Table | Owner | Main columns |
| --- | --- | --- |
| `commands` | Core | `id`, `phrase`, `skill`, `action`, `args`, `enabled` |
| `profiles` | Core | `id`, `kind` (face or voice), `embedding`, `created_at` |
| `sessions` | Core | `id`, `device`, `created_at`, `expires_at` |
| `notes` | Notes skill | `id`, `text`, `created_at` |
| history | Core | id, heard\_text, action, result, created\_at |
| settings | Core | key, value (such as the active personality) |
| devices | Smart home skill | id, name, home\_assistant\_id |

Each skill creates and owns its own tables, so removing a skill does not affect the core.

## Tech stack

The proposed stack is Python on the server and React in the browser, with pretrained models running on the CPU. No model training is needed.

| Part | Pick | Why |
| --- | --- | --- |
| Backend | Python + FastAPI | The face, voice and speech tools have Python libraries |
| Frontend | React + Vite, as an installable web app | Suits a dashboard, and opens full screen from the iPhone Home Screen |
| Live audio | WebSockets | Carries the voice clip and the reply on one connection |
| Database | SQLite | One file, easy to back up |
| Command matching | RapidFuzz + phrase templates | Tolerates small mishearings |
| Schedules | APScheduler | Runs skill events such as a daily briefing |
| Face match | InsightFace | Pretrained face comparison |
| Voice match | Resemblyzer | Light pretrained speaker comparison |
| Speech to text | faster-whisper, `base` model | No mistakes in five test clips, at about 0.9 seconds each; 4 threads, beam size 1 |
| Spoken replies | Piper, plus Kokoro for the anime-style voice | Both run locally on the CPU; Kokoro’s full-size model is used, because the int8 version was slower |
| Lights, plugs and fans | Home Assistant | One interface to many device brands |
| Deployment | Docker Compose + Tailscale Serve | One-command start, and HTTPS for the browser |

Home Assistant is added only once there is a smart device to control.

### Development and deployment

Jarvis is built and tested on a faster laptop, then deployed to the ProBook with Docker. The ProBook sets every limit.

- **Same on both:** Docker images, library versions, models and settings, limited to 4 CPU cores and 4 GB of RAM.
- **Different on each:** the site address, secrets and database.
- **Deployment:** the ProBook pulls the code from a private Git repository, rebuilds, checks the app is healthy, and goes back to the last version if it is not.
- **Timing:** only speed results from the ProBook count.

## Access and privacy

Only devices on the Tailscale network can open the site, and no router ports are opened. Tailscale Serve provides the HTTPS that browsers require for the camera and mic.

- **Enrolment:** 5–10 photos in different light, and 10–20 short clips recorded on both the phone and laptop mics.
- **Cutoffs:** 3–4 other people, including siblings if possible, try to get in. The cutoffs are set where they fail and Archit passes.
- **Known limit:** a good photo or recording could pass, which is accepted because Tailscale is the lock.
- **Stored data:** only the numeric face and voice data is kept; photos and clips are deleted after use.
- **Local processing:** face, voice and speech all run on the ProBook, so recordings are not sent to a cloud service.
- **Secrets:** calendar, mail and Home Assistant tokens stay in an environment file outside the code repository.

## Risks

Speech is fast enough with Piper: the ProBook had a reply ready in 1.04 seconds, against a target of 1.5. The main speed risk left is Kokoro, which took 1.78 seconds for even a short reply. Neither time includes the phone’s network delay.

| Risk | Response |
| --- | --- |
| Kokoro is too slow for live replies | Play ready-made audio for fixed lines, and a short filler line before live answers |
| Short commands give the voice check too little audio | Require a name at the start and enrol with real commands, using every name |
| 8 GB of RAM runs short | All speech models together peaked at about 1.5 GB; face match and Home Assistant still need measuring |
| The old hard drive is slow or fails | Move to an SSD, and back up the SQLite file to another device |
| The site cannot listen in the background | Use the mic button first; add a mic on the ProBook later for hands-free use |
| A library does not support Debian 13’s Python version | Pin a supported Python version in the Docker image |

## Build plan

Each phase ends with something that works, starting with typed commands. Phases 0 to 4 make the first full demo; phases 5, 6 and 7 can then be done in any order.

| Phase | Build | Done when |
| --- | --- | --- |
| 0 | Speed test for speech to text, Piper and Kokoro | Times are known for both reply voices, and for transcription with `base` and `tiny` |
| 1 | Core, skill loader, notes skill, typed commands | A typed note is saved and read back from the phone |
| 2 | Dashboard with command editor and recent commands | A phrase added on the website works without a restart |
| 3 | Mic, speech to text, spoken replies | A spoken note is saved and confirmed aloud |
| 4 | Face unlock, then voice match | Archit gets in and the test group does not |
| 5 | Calendar and mail skills | An event can be added and today’s events read out |
| 6 | Home Assistant and the first smart light | “Jarvis, turn desk light off” works |
| 7 | Robotic assistant and anime-style personalities | One click changes the look, voice and fun replies |
| 8 | Suggested features, one skill at a time | Each is added without changing the core |

### Phase 0: Speed test

This phase settles which speech models the ProBook can run.

- [x] Record five real commands on the ProBook or phone
- [x] Time faster-whisper `tiny` and `base`
- [x] Time the voice check, Piper and Kokoro
- [x] Time the full chain and record peak RAM
- [x] Pick the models, or switch to Vosk if both Whisper sizes are too slow

The choice is faster-whisper `base` with Piper. These times run from the end of the clip to a short reply being ready, on the ProBook on 26 December 2026.

| Speech to text + voice | Plugged in, median (s) | Plugged in, slowest (s) | Battery, median (s) |
| --- | --- | --- | --- |
| `base` + Piper | 1.04 | 1.14 | 1.29 |
| `base` + Kokoro | 1.78 | 2.05 | 2.47 |
| `tiny` + Piper | 0.57 | 0.60 | 0.82 |
| `tiny` + Kokoro | 1.23 | 1.70 | 1.74 |

`tiny` is faster but misheard two of the five clips; “eggs tomorrow” became “extra moro”, which would spoil notes. The test used one speaker and the laptop mic, so the voice cutoff and the iPhone mic are still untested.

### Phase 1: Core and typed commands

This phase proves the skill system before any voice work.

- [ ] Keep the ProBook plugged in and running with its lid closed, and set up SSH, Docker and Tailscale
- [ ] Create the repository with `core/`, `skills/`, `personalities/` and `web/`
- [ ] Set up FastAPI, SQLite and Docker Compose
- [ ] Build the skill loader, which reads each `skill.yaml`
- [ ] Build the command matcher with details such as `{text}` and `{name}`
- [ ] Build the notes skill: add and read back
- [ ] Make a plain React page with a text box and a reply area
- [ ] Open it on the phone through Tailscale Serve

### Phase 2: Dashboard and command editor

This phase makes Jarvis changeable without touching code.

- [ ] Lay out the full-screen dashboard with a placeholder character
- [ ] Add CPU, memory and disk graphs
- [ ] Save every command to `history` and show the latest ones
- [ ] Build the editor: add, change, turn off and delete a phrase
- [ ] Warn when a new phrase is too close to an existing one
- [ ] Make it installable on the iPhone Home Screen
- [ ] Back up the SQLite file to another device every day

### Phase 3: Voice in and out

This phase turns the typed assistant into a spoken one.

- [ ] Add the mic button and test recording in Safari on the iPhone
- [ ] End the recording with a second tap, so no time is spent waiting for silence
- [ ] Send the clip over the WebSocket
- [ ] Transcribe it, and require a personality’s name at the start
- [ ] Speak replies with Piper
- [ ] Send long replies one sentence at a time, so they start sooner
- [ ] Show listening, thinking and speaking states on the dashboard
- [ ] Ask for a repeat when no command matches
- [ ] Measure the real response time from the phone against the 1.5-second goal

### Phase 4: Face and voice match

This phase makes Jarvis respond to one person only.

- [ ] Build the setup screen for photos and voice clips
- [ ] Save the face and voice data, then delete the photos and clips
- [ ] Add the face unlock screen and the 20-minute session
- [ ] Run the voice check beside transcription
- [ ] Test with 3–4 other people and set both cutoffs
- [ ] Add a PIN for dark rooms and sore throats

### Phase 5: Calendar and mail

This phase connects Google Calendar and Gmail, tested against a mock server before the real account.

- [ ] Connect the account with the fewest permissions that work: calendar read and write, mail read only
- [ ] Read out today’s and tomorrow’s events
- [ ] Add an event from a sentence with a day and time
- [ ] Repeat the event back and ask for a yes before saving
- [ ] Read out the senders and subjects of unread mail

### Phase 6: Smart devices

This phase is built with a simulated Philips WiZ bulb and plug, then checked with a real device once one is bought.

- [ ] Pair the device in its own app
- [ ] Install Home Assistant and connect the device
- [ ] Build the smart home skill: on, off and status
- [ ] Add the “name this device” screen
- [ ] Show connected devices on the dashboard
- [ ] Say clearly when a device is offline

### Phase 7: Personalities

This phase adds the anime-style character beside the robotic one.

- [ ] Build the personality loader and the one-click switch
- [ ] Make or commission original art, with idle and talking poses
- [ ] Add the Kokoro voice with a small pitch raise
- [ ] Write the fun replies and monologues for both characters
- [ ] Generate audio ahead of time for fun replies, monologues and set lines such as “Desk light is off”
- [ ] Play a short ready-made line, such as “Let me check”, while Kokoro prepares a live answer

### Phase 8: Extras

Each extra is its own skill, added in order of daily use.

- [ ] Morning briefing after the first unlock of the day
- [ ] Reminders sent to the phone
- [ ] Modes such as “study mode”
- [ ] Control of the other laptop, with confirmation before shutdown
- [ ] Proactive alerts
- [ ] Limited guest mode

## Open questions

- [x] Svelte or React for the frontend?

  React.
- [x] Which calendar and mail provider should Jarvis connect to?

  Google Calendar and Gmail.
- [x] Which smart plug or fan controller will be used?

  Any device Home Assistant supports, added by name. Philips WiZ is the suggested first buy.
- [x] What response time feels fast enough for a spoken command?

  About as fast as Siri; the working target is 1.5 seconds.
- [x] How long should an unlocked session last?

  20 minutes without use.
- [x] Should the screen be a full HUD or something minimal?

  A full dashboard with light graphics, graphs and recent commands.
- [x] Which two personalities come first?

  A robotic assistant and an anime-style female character.
- [x] Does the wake phrase stay the same, or follow the active personality’s name?

  Any personality’s name works, and the one called is the one who answers.
- [x] Should the anime character speak English (Kokoro) or Japanese with English subtitles (VOICEVOX)?

  English, using Kokoro.
- [x] What is the anime character’s name?

  Yuki. It can be changed in her personality file.
