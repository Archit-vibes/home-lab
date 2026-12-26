# Status

Read this first after a restart.

- **Wave:** 0, requirements and shared contracts
- **Now:** requirements approved (R-001 to R-206). Build orchestrator is writing `docs/contracts.md`, the repo skeleton and the secrets check.
- **Open bugs:** none, nothing is built yet
- **Waiting for Archit:** nothing blocking. G-20 (pass level for real voice, face and name tests) and G-25 (Google sign-in lifetime) are asked before the real tests. The repo is public by their choice (D-001).
- **Next step:** top orchestrator reviews the contracts, runs the secrets check, pushes and tags wave 0, then starts wave 1

## Machine notes

- Development laptop: Windows 11, 8 cores, 16 GB RAM (about 4 GB free with normal use), Docker Desktop with WSL 2
- ffmpeg and Tailscale are not installed on the laptop
- Only one agent at a time may run the speech models or the full Docker setup
