# Wave 3: build orchestrator

Result: built and merged. Part 1 (BS-38, BS-40, BL-49, TF-13, BL-52) ends at `9b423cc`. Part 2: Kokoro voice, set
lines kept as audio, filler, chat skill (`w3-voice`), personality switch, themes, avatars (`w3-web`), D-070 wordings.

## Checks (once, after the last merge)
- `check.py --docker --browser`: all passed; pytest 1858 passed, 1 skipped; web 247; browser 145 (test services).
- `scripts/test_models.py`: 22 passed (real models, synthetic speech). Peak memory 1771 MiB of 3 GB (w3-voice).
- Hands-on, real image and models, typed: both names, greetings, how are you, monologue, note, wordings, spoken
  audio in both voices, filler on live Yuki answers; one phone-size screenshot. After it, a one-line CSS gap (lint, build).

## Notes
- BL-52 cause (likely, from Home Assistant's code, not reproduced live): a refresh already waiting after a switch
  answers early, so both reports fall between two reads. Now the plug is asked once more; not tried on real HA.
- D-070: "what is ..." spellings are not listed where "what's ..." exists: the matcher treats them as the same phrase.
- Existing installs need `python -m core.voice.fetch` again (Kokoro, 354 MB).

## Known small issues
- A deleted wording can be answered with a suggestion of its sister wording.
- Enrolment steps after "start" are not in the phone layout check.

## Not tested
How Yuki sounds (nobody listened), a real iPhone, live spoken commands in the hands-on check, HP ProBook speed.
