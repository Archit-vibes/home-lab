# Wave 2 quality: test-functional
**Task:** retest TF-08 and TF-09, then the functional rows, in Edge at phone (iPhone 13 emulation) and laptop size. Code: `362a837`.
**Result:** TF-08's original fault is fixed, with two leftovers (F2, F3). TF-09 is fixed. One serious finding: F1. No product code or tracked test changed.
Scripts and logs: `logs/w2q-func/` (`fake/` own server and TCP proxy, `real/` containers).

## Findings
- **F1, high (synthetic voices only): another voice passes the voice check.** Enrol Piper `joe` on Setup, then speak as Piper `norman`: 3 of 6 clips
  ran and read out mail and calendar (mock). Scores: norman 0.730-0.777 (5 clips scored), joe 0.896-0.944, `ljspeech` 0.573-0.605. Cutoff 0.75 (`config/jarvis.yaml`,
  used at `core/auth/__init__.py:59`). The build report's closest other voice was 0.719. Suggest: raise it now (0.85 separates these three voices), then
  set it with real people (R-084). Whether it would refuse Archit is unknown. All sizes and runs used the same clips, so this is one set of evidence.
- **F2, medium: a second lost connection is not shown (R-086).** Ask a question, cut, reconnect ("Ask again..." shows), cut again or fill the server: that
  text stays and "Can't reach Jarvis" or "Jarvis is busy" never shows, while Send is off. `conversation.ts:114`, `CommandView.tsx:31`. After the next reconnect
  "Ask again" is gone too. Suggest: show the connection text first whenever the state is not open, and keep the notice until the next input.
- **F3, low: a question never shown can still be answered.** Only server-to-page traffic is lost: "launch the rocket" stays at "...", a typed `yes`
  on the same connection launches (seen, both sizes). D-064 as written allows it. Suggest: send the shown question's id with a typed yes.
- For accuracy, not filed: speech to text dropped "Yuki" in the one clip of it, and heard "note" as "not" or "no" in both note clips (nothing was saved). One synthetic voice.

## TF-08 and TF-09 (own server, real TCP cuts; passed with a test service)
56 cases, last result of each: 50 passed, 6 failed (F2 four, F3 two). The first run had 12 failures; the other 6 were faults in my tests, fixed and rerun.
- Passed: page side, server side or both cut; server killed or stopped; question, yes or newer command lost on the way; loss while the question is being
  made; silent connection found by ping. No Yes button came back, a bare yes ran nothing, asking again worked. HTTP yes by id: 404.
- TF-09: notes and history stay on a full server.
- Real container: calendar question lost by a cut and by a restart; a yes then added nothing.

## Features
- Own server with fake models: 16 of 16 after fixing one test. Reload at 19 and 21 min, expiry, lock on reload, PIN lockout, editor with restart, fewer than 10 clips,
  automatic stop, failed speech (R-095), first audio before the last sentence is made (R-098), mic cancelled or cut.
- Real containers (mock Google, real Home Assistant, simulated WiZ, real models), browser through a proxy. Three runs, laptop / phone, passed and failed:
  all scenarios 67+6 / 64+9; five repeated after script fixes 28+5 / 28+5; spoken only 14+5 / 14+5. The failures left at the end are F1 (3) and the two speech to text ones.
- Seen there: PIN; face set-up and unlock, other face refused (NASA images); voice set-up; typed and spoken commands, replies played; new name
  `Friday` with no code change; no name; silence; calendar Yes, No and spoken yes; devices, stopped plug offline; history; stats; editor; 30 s limit; manifest and icons.
- Browser suite once: 131 passed.

## Not tested
iPhone or Safari (`audio/mp4`, Home Screen), real people, real Google, real WiZ, ProBook; a noise clip or 0.2 s of speech (R-099); CPU and disk
against R-036 (memory only, R-109); a spoken note saved correctly on the real models; a spoken calendar add (misheard in the one try, so nothing was asked).

## Incident
My containers ran outside the machine lock for a few minutes from about 08:28, when a scoring step crashed before teardown and test-integration held the lock. Its
timing or memory figures from then may be off. Teardown now runs whatever fails. My containers, volumes, network and image are removed.
