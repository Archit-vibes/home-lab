# lockbrief: Lock button and commands, morning briefing

Result: built. Passed with a test service (mock Google); audio playback in a real browser not tested.

Files: new `skills/lock`, `skills/briefing`, `web/src/briefing.ts`; small edits in `core/pipeline.py`,
`core/routes.py`, `core/ws.py`, `config/jarvis.yaml`, `web/src/App.tsx`, `main.tsx`, `audio/player.ts`,
`panels/command/conversation.ts`, `tests/browser/test_personality.py`, `docs/contracts.md`.

Commands run: pytest (lock, briefing, chat, integrations, shipped skills, architecture, ws, pipeline) 101 passed,
0 failed; ruff and mypy clean; web typecheck, lint, build clean; vitest 250 passed.

Not tested: browser and Docker runs (including the edited browser test), real voices, real Google.

Known small issues:
- Unread count uses `mail.unread(google, 1)`, which also reads one message's headers and discards them.
- A briefing that arrives while another reply is still being worked on is spoken before that reply.
- If the page is closed between asking and showing, that day's automatic briefing is lost.
