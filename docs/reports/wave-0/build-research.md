# build-agent-research, wave 0

Task: answer six research questions from official sources. No product code, installs, model loading or accounts.

## Result

Done. Details: [docs/research/wave-0.md](../../research/wave-0.md). All pages checked on 2026-12-26.

1. `gmail.metadata` can list unread inbox mail (`labelIds`, not `q`). Total: `labels/INBOX.messagesUnread`.
2. Google now has "Personal mode": no 7-day expiry, no verification, one account. Device flow is not allowed for these scopes.
3. InsightFace models are "non-commercial research only": personal use is not clearly allowed. Alternative: YuNet (MIT) + SFace (Apache-2.0).
4. Adding WiZ by IP works; HA polls every 15 s without push. Push will work with the simulator but probably not with a real device on a bridge.
5. Recommend Python 3.13; `webrtcvad` needs a compiler and imports removed `pkg_resources`, so use `webrtcvad-wheels`.
6. Licences recorded. Amy voice licence is not confirmed. piper-tts and espeak-ng are GPL-3.

## Needs a decision

- D-035: keep InsightFace or switch? Recommendation: switch to YuNet + SFace before face code is written.
- G-25: approve a new Personal-mode Google project on Archit's personal account.
- R-125: newer WiZ firmware may reject HA's unsigned commands. Tell Archit before he buys a device.
- D-033: require the wave 2 trial to pass with push off as well.

## Files changed

- `docs/research/wave-0.md` (new), `docs/reports/wave-0/build-research.md` (new). `docs/decisions.md` not edited; proposed rows are in the research file.

## Commands

- `git merge-base --is-ancestor main HEAD`: passed. `scripts/timing.sh` start and stop.
- Read-only HTTP requests to vendor pages, GitHub, PyPI, npm, Hugging Face, Docker Hub; some package archives downloaded to scratch and read, not run.
- No tests: no code was written.

## Not tested or not confirmed

- Nothing was run against Gmail, Google OAuth, Home Assistant, a WiZ device or any model. The Python set was not installed together.
- Not confirmed: Gmail list ordering; calendar.events scope class; `ts.net` web redirect; face pack RAM; where real WiZ firmware sends push;
  Amy recordings' licence; Resemblyzer training data terms; TypeScript 7 tooling support.
- Official pages were partly read through a summarising fetch tool; deciding Google sentences were re-read from the raw pages.
