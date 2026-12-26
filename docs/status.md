# Status

Read this first after a restart.

- **Wave:** 0, requirements and shared contracts
- **Now:** chain test passed. Quality orchestrator and accuracy agent are writing `docs/requirements.md`.
- **Open bugs:** none, nothing is built yet
- **Waiting for Archit:** nothing. The repo is public by their choice (D-001), so check every push for secrets and personal data.
- **Next step:** top orchestrator checks the requirements, then the build orchestrator writes `docs/contracts.md` and the repo structure

## Machine notes

- Development laptop: Windows 11, 8 cores, 16 GB RAM (about 4 GB free with normal use), Docker Desktop with WSL 2
- ffmpeg and Tailscale are not installed on the laptop
- Only one agent at a time may run the speech models or the full Docker setup
