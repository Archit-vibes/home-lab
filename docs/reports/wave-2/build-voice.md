# Wave 2: voice (w2-voice), rounds 1 and 2
**Task:** round 1: tap-to-talk, speech to text beside the voice check, Piper replies, model fetch (contracts 8, 9, 14).
Round 2: TF-08 (D-064), BS-36, BS-37, round 1 follow-ups, the Voice row of the test plan.
**Result:** done. Full suite has 8 failures, all in `tests/integration` (listed below; not edited). Main merged (37af77d).
**Changed in round 2:** `core/{main,pipeline,ws}.py`, `core/voice/{gateway,synth}.py`, `web/src/panels/command/conversation.ts`,
`Dockerfile`, `README.md` (run line), `docs/contracts.md`, `tests/voice/`, `tests/fakes/{page,server}.py`, web tests.
Tests I did not create, updated: `tests/core/test_{app,ws,pipeline,pipeline_gaps,fix1_edge,fix1_edge_files,fix1_logic,fix2_logic}.py`;
`tests/browser/test_confirm.py` (yes on another window; reload; server restart: buttons gone and "ask again" shown).
**Run (logs in `logs/w2-voice/`)**
- `check.py --browser` (check-r2.log): all pass but pytest 1472 passed, 8 failed, 1 skipped; vitest 217/0; browser 131/0.
- `test_models.py tests/voice` (models-r2.log): 8/0, synthetic clips; no `pthread_setaffinity_np` lines now. `check_secrets.py`: pass.
- Linux image, real sockets (linux-slow*.log), test services: slow-socket, send and dropped-connection tests 51/0.
**Bugs**
- TF-08 (D-064): fixed; `tests/voice/test_dropped.py` (real dropped connections), browser and web tests.
- BS-36: fixed. 6 MB at 10 kB/s with a 55 s pause (MSS 1448): cut before, still reading at 150 s after. The cut now comes at
  1.25 x `send_seconds` (75 s), never sooner: without it a reader was still cut on a 64 KiB segment size.
- BS-37: fixed. Ping flood: memory 93 to 1252 MiB before, 93 to 98 MiB after, cut in 0.2 s (4 MiB cap, sockets only).
- Slow audio (three 700 KB test frames): `--ws-ping-timeout 120` delivers all at 20 kB/s (longest gap 36 s). **At 10 kB/s the
  third frame is still lost** (cut at 183 s; also at 142 s with the default 20 s). Longer timeout or smaller frames would fix it.
  A gap over the page's 25 s ping rule may make it reconnect (not tested).
**Integration tests that contradict D-064** (`test_confirmations.py`)
- `test_a_question_can_be_answered_on_any_path_once`: yes and no, asked over HTTP or socket, bare text on another path (6 cases).
- `test_a_question_survives_a_lost_connection`.
**Failing on main too:** `test_connections.py::test_a_command_finishes_once_after_its_request_is_lost` (same in an export of
main 37af77d). Once, with the file run alone, `test_a_foreign_origin_is_refused_on_both_paths[http://evil.example]` also failed.
**Test plan, Voice row** (`tests/voice/` unless said)
- Covered: no profile, wrong voice, check error, missing model (`test_enrolled_voice`, `test_clips`); timeout; handler before
  the check; spoken yes short, early, refused; over 30 s; drop mid-upload; rejected transcript in history, reply, log; no
  audio written; frame mix (`test_replies`); clip floods (`core/test_fix1_edge`); slow reader, small pauses (`test_slow_sockets`).
- Partly: decompression bombs (`core/test_audio` stops at the length limit).
- Not covered: replayed and synthetic clips (there is no defence), resample bombs, audio to a slow reader (measured by hand only).
**Not tested:** iPhone or Safari, real microphone or voices, real speaker model with these clips, ProBook speed and memory,
compose deploy, a slow real phone or network, Piper pitch with a real voice; the fake-microphone smoke run was not repeated.
**Licences for docs/decisions.md** (read 2026-12-27; hashes in `core/voice/fetch.py`)
- Systran/faster-whisper-base @ ebe41f70: MIT. https://huggingface.co/Systran/faster-whisper-base
- Piper en_US-amy-medium, piper-voices @ 6992629d: **not confirmed** (card "See URL", base voice data CC BY 4.0).
  https://huggingface.co/rhasspy/piper-voices . piper-tts 1.9.2: GPL-3.0-or-later.
- Silero VAD (inside faster-whisper): MIT. https://github.com/snakers4/silero-vad
