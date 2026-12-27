# Wave 2 progress (build)

- Merged: preparation; unlock (eeb3840); dashboard (71e56a8; 1306 passed, 1 failed; web 172; browser 131); smart home (fe9f3c3; 1401 passed, 2 failed, one test fixed before the commit).
- Running: voice round 2 (agent a2546302ab4d29d3f, branch worktree-agent-a2546302ab4d29d3f, marker logs/done/w2-voice-r2).
- Reviewed, waiting for voice (TF-08 before calendar add): google (branch worktree-agent-a5e43abdc08c79f61). At its merge: blank JARVIS_GOOGLE_BASE_URL in compose.yaml, join the two compose.test.yaml files without `name:`.
- After that: README, licence rows, bugs.md Status column, full run with --docker and models, use the running container, reports.
- One known failure, for quality: `test_connections.py::test_a_command_finishes_once_after_its_request_is_lost`; its raw request sends no session cookie (checked: passes in a copy that adds it).
