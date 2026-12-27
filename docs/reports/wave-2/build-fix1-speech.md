# Wave 2 fix round 1: speech (AC-17, TF-10, AC-18)
**Task:** hint so every name is heard; voice cutoff per D-066; listed mishearings of "add" per D-067. **Result:** done on SYNTHETIC voices; no real voice tried.
## Changes
- AC-17 (`core/voice/stt.py`): the hint is a sentence ("A, B and C are names." / "A is a name."), built from whatever names are given. If it exceeds faster-whisper's limit (223 tokens), the last names are dropped and a warning logged, so the sentence stays.
- AC-18 (`core/matcher/__init__.py`): spoken only, only `confirm: true` actions, only when the words as heard match nothing: first word `ad`, `at`, `ed` = `add`. `at`/`ed` are refused before an article, pronoun and the like.
- TF-10: cutoff **0.81**, not 0.85 (`config/jarvis.yaml`, `core/config.py`, contracts). At 0.85 the voice `cori` passed only 26 of 34 own commands (under 9 in 10), so D-066's second rule applies; highest other-voice score 0.802.
## Fresh set, SYNTHETIC (49 new sentences x 7 Piper voices; kristin, john, cori new), real faster-whisper, resemblyzer and matcher
Before = old hint and matcher. After = this change. Jarvis heard was 17/17 for every voice both times; no wrong action in either.
| Voice | Yuki /17 | Command right /34 | Calendar add /12 | Note /8 | Non-commands quiet /15 |
| --- | --- | --- | --- | --- | --- |
| amy | 4 > 17 | 23 > 29 | 5 > 10 | 6 > 7 | 15 > 15 |
| joe | 1 > 17 | 13 > 22 | 1 > 6 | 1 > 5 | 15 > 15 |
| norman | 0 > 17 | 15 > 22 | 0 > 5 | 4 > 6 | 15 > 15 |
| ljspeech | 5 > 17 | 19 > 30 | 2 > 11 | 5 > 8 | 15 > 15 |
| kristin | 1 > 17 | 22 > 28 | 4 > 8 | 6 > 8 | 15 > 15 |
| john | 0 > 17 | 22 > 27 | 4 > 8 | 6 > 7 | 15 > 15 |
| cori | 2 > 17 | 18 > 25 | 0 > 7 | 6 > 6 | 15 > 15 |
- Hint alone (old matcher): add 16 > 25 of 84, note 34 > 47 of 56. With the aliases add is 55 of 84. No alias for notes.
- Heard for "add" (84 clips, new hint): add 30, at 21, ed 9, ad 8, had 2, rest once or merged into the title ("Adyoga").
- Name sets of 1, 2, 3, 5, 10 (3 voices): new 6/6, 12/12, 18/18, 29/30, 60/60; old list 6/6, 6/12, 16/18, 26/30, 58/60.
- 67 silence, noise, tone, buzz, click, backwards and babble clips: no name or command from the new hint (the old list wrote "Yuki..." on a buzz). Backwards speech and babble give nonsense text with any hint or none.
| Voice check, 10 enrolment clips | amy | joe | norman | ljspeech | kristin | john | cori |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Own commands pass at 0.81 (/34) | 34 | 34 | 34 | 34 | 33 | 33 | 33 |
| Others accepted at 0.75 > 0.81 (/204) | 8 > 0 | 4 > 0 | 7 > 0 | 0 > 0 | 2 > 0 | 0 > 0 | 7 > 0 |
## Runs
`scripts/check.py`: all passed (pytest 1758 passed, 1 skipped; web 228). `scripts/test_models.py` (auth and voice model files): 20 passed. New tests on the old code: 15 of 41 fast and 3 models tests fail, as intended. The TF-10 test only pins the number above 0.802. Scripts, scores and transcripts: `logs/w2f1-speech-r1/`.
## Risks and not tested
- Margin is thin: 0.81 against a top stranger score of 0.802; three voices lose 1 command in 34. Set with real people (R-084).
- "at"/"ed" sentences ending "on <day> at <time>" still ask (e.g. "At work on Monday at five"); nothing is saved without a yes. `had` is left out although D-067 names it: 2 of 84, and "Had lunch on Monday at one" would ask.
- A title starting with an article after a misheard "add" ("at the dentist ...") is not accepted; titles are as heard and can be garbled, shown in the question.
- 82 look-alike names: 70 hinted, and "Jarvis" was heard "Jorvis". Not tested: real voices, iPhone audio, ProBook, names with `also_heard_as` on the real model.
## For others
Outside my list: `tests/voice/test_adapters.py` (it asserted the old hint; fake tokenizer added). No quality test found that D-066 or D-067 makes wrong. Questions: none.
