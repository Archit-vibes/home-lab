# Wave 2 quality: accuracy (code at 362a837)
**Task:** retest AC rows, measure spoken accuracy, judge wave 2 requirements. **Result:** 103 rows judged: 101 pass, 2 partial (R-046, R-047), 0 fail. Retests AC-03, 04, 05, 06, 08, 09, 10: 7 pass, all with test services (`logs/w2q-acc/ac_retest.py`, `ha_token.py`).
**Changed:** Result cells in `docs/requirements.md` (not committed). Scripts and outputs in `logs/w2q-acc/`.
## Speech, SYNTHETIC Piper voices, set fixed beforehand (69 clips x 4 voices, webm / mp4), real faster-whisper and matcher
Not real-voice evidence. Skills were recorded, not run; nothing was tuned to the set. Details: `analyse.py`, `speech-*.json`.
| Voice | Jarvis heard /36 | Yuki heard /24 | Command right /46 | Nothing ran /46 | Saved free text exact | Non-commands quiet /15 |
| --- | --- | --- | --- | --- | --- | --- |
| amy | 36 / 36 | 10 / 9 | 26 / 26 | 18 / 18 | 5 of 7 / 5 of 8 | 15 / 15 |
| joe | 36 / 36 | 2 / 4 | 14 / 15 | 30 / 30 | 2 of 2 / 1 of 1 | 15 / 15 |
| norman | 32 / 31 | 11 / 12 | 20 / 18 | 22 / 25 | 2 of 5 / 2 of 5 | 15 / 15 |
| ljspeech | 36 / 36 | 12 / 10 | 24 / 25 | 19 / 19 | 5 of 7 / 2 of 7 | 15 / 15 |
- **Wrong action that changes something: 0.** No wrong day or time. No non-command ran (with or without a pending question's `yes please do`).
- Device command with a misheard name (webm 11, mp4 8: `to Blight`, `to light`, `fanplug`, `fan club`, `fan plugged`, `disc light`, `desk plight`, `desk like`, `teaching light`, `fanplot`): the right action reached the handler, which switches linked names only.
- **Wrong words saved as notes:** `by Oat Milk` (buy oat milk), `called the dentist`, `what are the plans?` (water the plants), `the mean move to Thursday`, `turn off the desks` / `DS` (gas), `ask, pre-eurobothaties`; calendar title `Jim` (gym), shown before the yes.
- Yes/no: bare `Yes.` asks for a tap (under 1 s, by design); `Jarvis, yes` ran 7 of 8; an unheard `no` still cancelled; nothing was saved by mistake.
- Voice check at 0.75: own clips accepted 267/276 and 268/276 (all rejects are one-word clips). **Other voices accepted 22/828 and 14/828**: joe and norman accept each other (up to 12 of 69, top score 0.80), including one `yes` each run. amy and ljspeech accepted nobody.
## Findings
| Severity | Finding | Where, repro | Fix |
| --- | --- | --- | --- |
| high | The last name in the hint list is dropped from the audio's start: `Yuki` heard 22/52 as shipped, 51/52 with the order reversed, 52/52 with a sentence (Jarvis 52/52). With no hint, norman's Jarvis 1/13 | `core/voice/stt.py:57`, `gateway.py:79`; `diag.py`, `diag.out` | Hint `"Jarvis and Yuki are names."` (checked on the same clips only; recheck noise and real voices) |
| medium | Calendar add by voice hardly works: 2 of 32 and 3 of 32. `add` is heard `Ad`, `at`, `Ed`, `Act`; exact words are required (D-053) | `core/matcher/scoring.py:155` | For actions that ask for a yes, allow listed mishearings of the fixed word, or ship a second wording; judge with real voice |
| medium | `note` is heard `no`, `not`, `node` (joe saved 2 of 10): nothing runs, a suggestion is shown | same | Safe as is; hint or alias after real-voice tests (R-091) |
| medium | Cutoff 0.75 lets a similar synthetic voice through (above) | `config/jarvis.yaml` voice_check | Keep provisional; set with real people (R-084) before real use |
| low | No `speech_to_text_loaded` or model-missing info line in the real container: models load before logging is configured | `core/main.py:167-170` | Call `configure_logging()` first in `build_app` |
## Unasked or early
`stats.interval_seconds` is read by nothing. Already built from wave 3: greeting on a name alone, `PUT /api/personalities/active`, filler lines in the personality files.
## Commands
pytest without models, docker, browser, integration: 1510 passed, 1 skipped. web: 217 passed. `models` tests with network off: 14 passed. Own production stack (real HA, simulated WiZ, mock Google) on 127.0.0.1:8161/8163, removed. Edge probes: passed. `check_secrets.py --all`: passed.
## Not tested
Real Google, WiZ, people, iPhone, Safari, ProBook, LAN reachability; setup-screen camera and mic capture by hand; `tests/integration` and `tests/browser` suites (others'). Timings and memory are laptop figures. Questions: none.
