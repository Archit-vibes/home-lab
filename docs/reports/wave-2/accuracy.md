# Wave 2 retest of fix round 1: accuracy (f2ab731; BEFORE = 362a837 product code)
**Result:** AC-17, AC-18, AC-19, TF-10 closed, on SYNTHETIC Piper voices with real faster-whisper, matcher and Resemblyzer. Skills recorded, not run. No real voice. 0 wrong actions that change something, before and after.
Same 69 texts x 4 voices as last pass, resynthesised once (Piper varies); both codes got the same bytes. Cells: webm/mp4, before -> after.
| Count | amy | joe | norman | ljspeech |
| --- | --- | --- | --- | --- |
| Jarvis heard /36 | 36/36 -> 36/36 | 36/36 -> 36/36 | 29/31 -> 34/35 | 36/35 -> 36/36 |
| Yuki heard /24 | 12/13 -> 24/24 | 6/4 -> 24/24 | 11/11 -> 22/23 | 9/11 -> 24/24 |
| Command right /46 | 29/30 -> 41/43 | 16/15 -> 34/31 | 17/17 -> 30/26 | 21/24 -> 38/39 |
| Calendar add /8 | 2/2 -> 6/7 | 1/1 -> 3/2 | 0/1 -> 5/3 | 1/1 -> 6/6 |
| Note /10 | 7/8 -> 10/10 | 1/1 -> 6/5 | 5/5 -> 7/6 | 4/5 -> 10/10 |
| Non-commands quiet /15 | 15/15 -> 15/15 | 15/15 -> 15/15 | 15/15 -> 15/15 | 15/15 -> 15/15 |
| Misheard device name reaching handler | 2/2 -> 3/2 | 1/1 -> 2/2 | 2/3 -> 4/6 | 2/2 -> 2/4 |
| Own voice accepted /69 (0.75 -> 0.81) | 67/67 -> 65/65 | 66/66 -> 64/65 | 68/68 -> 65/66 | 66/66 -> 65/65 |
| Other voices accepted /207 | 0/0 -> 0/0 | 4/4 -> 0/0 | 10/9 -> 0/0 | 0/0 -> 0/0 |
- Wrong actions: no wrong day or time, no non-command or `no` ran. Device rows are right action, unlinked name (smart-home code unchanged, refusal not rechecked). Garbled notes are still saved as heard (`by Oat Milk`, `what are the plants?`).
- TF-10: others 14/828 and 13/828 -> 0 and 0; top stranger 0.791, margin 0.019. Own rejects after: clips of one or two words only, incl. one `Jarvis, yes`. Real-check yes, each voice enrolled via `/api/enroll`: own saved 7/12 and 8/12 (before 5/12, 5/12; bare `Yes.` asks for a tap), others 0/36 before and after.
- Noise, silence, junk (16 clips x 2): 0 ran, before and after; only backwards speech gave text (nonsense, `unknown`). AC-19: production compose container log has `speech_to_text_loaded cpu_threads=4 beam_size=1` (absent with old code); with empty models volume, `speech_to_text_unavailable` and `piper_unavailable` errors.
## 45 ordinary sentences fixed beforehand (16 plain + 13 ending in day and time, each with and without `Jarvis,`, x 4 voices, per format)
| Calendar questions | plain, name | plain, none | timed, name | timed, none |
| --- | --- | --- | --- | --- |
| before | 0/64 | 0/64 | 0/52 | 0/52 |
| after | 0/64 | 0/64 | **34/52** | 0/52 |
- Low (known D-067 risk, larger than "some"): 10 of 13 timed sentences ask, e.g. `at school on Friday at 3 pm` (title `school`), `Ed wants dinner on Friday at 7 pm`, `ad campaign goes live ...` (`core/matcher/__init__.py` `_misheard`). Not asked: `at the office`, `Ed is leaving`, `at work ... at five` (asks am or pm; build report says it asks to save). Nothing saved without yes. Fix if unwanted: drop `at`/`ed` (loses about a third of add attempts) or keep as is and judge with real voice.
## Third personality `Friday`, real speech-to-text, after only (4 voices x 3 names x 4 commands x 2 formats)
Hint `Friday, Jarvis, Yuki`; ran under the right name: Jarvis 31/32, Yuki 28/32, Friday 28/32 (name itself wrong once each for Jarvis and Friday; rest misheard command words).
## Requirement text (requirements.md not edited)
- R-044: leave to the logic result. Spoken `no` was misheard in 3-4 of 12 clips (before 2-3); nothing was saved.
- R-046: **pass** (spoken, synthetic, real STT and speaker model, save recorded not sent): accepted `yes` / `Jarvis, yes` asked a save once; other-voice yes 0/36 saved, 0/828 accepted at 0.81. Tap and typed yes not retested by me (D-069 changed that path): take from logic.
- R-047: **pass** (real STT, synthetic): `Friday` added by file alone runs; Yuki heard 38-39/96 before, 94-95/96 after; no name list found in `core` (only the default id and logger name). Real voices not tested.
Not tested: real people, iPhone, Safari, ProBook, `tests/` suites. Scripts and outputs: `logs/w2r1-acc/` (`analyse.out`, `friday.out`, `container-*.log`). Images and volumes removed.
