# build-web (wave 1): the plain web page

Branch: `worktree-agent-a29a2398f9e1c2ef4` (from e5434ab). Code commit 742ea87. Not merged, not pushed.

## Result
Done for R-012 (Yes/No side), R-023 (shown as text), R-026 (web list), R-102, R-107, against a fake server only.

## Files (all under web/)
- `src/api/`: `types.ts`, `client.ts`, `socket.ts`, `lock.ts` (locked flag shared by both). No style imports.
- `src/panels/command/`, `src/screens/notes/`, `src/test/fakeSocket.ts`, tests beside the code.
- `src/App.tsx`, `main.tsx`, `styles.css`, `vite.config.ts` (`ws: true`). No new dependencies.

## Commands run
- `npm ci --prefix web`: 0 vulnerabilities.
- In `web/`: `npm run lint` clean; `npm run typecheck` clean; `npm test` 59 passed, 0 failed; `npm run build` ok.
- Passed with a test service: built page in headless Edge at 360 px against a throwaway FastAPI fake on port 8931.
  `note abc` then `read my last note` showed `abc`; HTML showed as text; Yes; notes screen; server stopped (message,
  typed text kept, not sent) and restarted; `locked` showed "Locked."; no page errors.

## Behaviour others should know
- Nothing is queued or resent. Disconnected: Send is off, Enter leaves the text in the box. A sent command whose
  reply is lost says it may or may not have run.
- Wave 2 unlock screen (`screens/unlock`, id `unlock`): after success call `lock.set(false)` from `api/lock.ts`;
  the socket then reconnects.
- Wave 2 voice: use `socket` from `api/socket.ts` (`newId`, `startClip`, `sendAudio`, `endClip`, `subscribe`).
- After a failed handshake the page asks `GET /api/auth/status`, because a browser may not report close 4401.
- A connection with no frame between two pings (25 s) is treated as lost.

## Note for the build orchestrator (server and dev setup)
`npm run dev` sends Origin `http://127.0.0.1:5173`, which contracts section 7 refuses unless
`JARVIS_SITE_ORIGIN` lists it. The proxy deliberately does not rewrite Origin.

## Not tested
- The real server (built in parallel); the Vite dev proxy was not run (no server on 8000 allowed).
- A real phone; Safari and Firefox; audio frames from a real server.

Review fixes (BL-08, AC-04): main merged; close 4403 now waits 10 s (new test failed before the fix), 4401 after
open shows locked (tested), `AuthStatus.clip_seconds` added. Lint, typecheck, 61 tests, build pass.

## Bugs
None filed.
