# Wave 2: voice (w2-voice)
**Task:** contracts sections 8, 9, 14: tap-to-talk, speech to text beside the voice check, Piper replies, model fetch.
**Result:** built. One full-suite failure, in a test I do not own (see Questions). Voice check faked everywhere (unlock's).

**Files:** `core/voice/` (gateway, stt, synth, sentences, fetch), `web/src/audio/{player,speaker}.ts`, `web/src/panels/mic/`,
`web/src/panels/command/{conversation,shared,index}`, `tests/voice/`, `tests/fakes/speech.py`, web tests beside the code.

**Run (logs in `logs/w2-voice/`)**
- `check.py --browser`: ruff, format, mypy, web lint, types, build pass; vitest 160/0; browser 131/0; pytest 1194/1.
- `test_models.py tests/voice` (models-4.log): 8/0, real Piper and faster-whisper, synthetic clips, webm and mp4.
  Models fetched from the pinned URLs (passed with the real service).
- Edge with a fake mic, real server, fake speech models (smoke.log): states, stop at clip_seconds, reply audio, rejected clip
  keeps Yes and No, no page errors.
- `check_secrets.py`: 2 findings, both in commit ca1de85 (smart home branch, not mine).

**Bugs, each with its test**
- AC-04: `mic.test.tsx` "stops by itself after the server's clip_seconds".
- BL-07: `test_clips.py::test_bl07_...`. BL-09: `test_replies.py::test_bl09_...`.
- BL-17, AC-09: `test_clips.py::test_bl17_ac09_...` (accepted and refused by the check).
- Wave 1 late older clip: `conversation.clips.test.ts` "does not let its late answer clear a newer question".
- TF-04 page rule: same file, "keeps the question when ...".
- Found and fixed: 0.2 s of noise was heard as "Yuki" and switched personality; `vad_filter` added (`test_noise_runs_nothing`).

**fix2-core note, measured** (Windows loopback, throttled proxy, image's protocol flags, two 700 KB frames; slow-reader.log):
200 and 50 KB/s fine (longest gap between messages 4 and 18 s); 20 KB/s delivered all, but a 44 s gap exceeds the page's
25 s ping rule, so the page would probably reconnect (not tested in a browser); 8 KB/s: connection cut after the frames.
Replies are cut to 250 characters a piece to keep frames near 700 KB (estimate). Linux not tested.

**Seen, not fixed**
- Synthetic "note buy milk" was once heard as "by milk". Transcription 1.0-2.3 s for 2-3 s clips on this laptop, not the ProBook.
- Piper's onnxruntime prints `pthread_setaffinity_np failed` error lines under the container's cpuset; replies still work.
- After a change of model files, `python -m core.voice.fetch` must be run in the container; README (not mine) does not say so.

**Not tested:** iPhone or Safari (mp4 recording, playback unlock, silent switch), real microphone or voices, real voice check
with these clips, ProBook speed and memory, full compose deploy, a slow real phone, Piper pitch with a real voice.

**Licences for docs/decisions.md** (read 2026-12-27; hashes in `core/voice/fetch.py`)
- Systran/faster-whisper-base @ ebe41f70: MIT. https://huggingface.co/Systran/faster-whisper-base
- Piper en_US-amy-medium, piper-voices @ 6992629d: **not confirmed** (card "See URL", base voice data CC BY 4.0).
  https://huggingface.co/rhasspy/piper-voices . piper-tts 1.9.2: GPL-3.0-or-later.
- Silero VAD (ships inside faster-whisper, used by `vad_filter`): MIT. https://github.com/snakers4/silero-vad

**Questions** (`logs/w2-voice/request.md`): (1) `tests/core/test_app.py:91` expects the stub's `stt is None`; change to
`is not None`. (2) `scripts/test_models.py` without a path fails to collect in the image (no playwright).
