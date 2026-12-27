# Wave 4: deployment preparation (deploy-agent)

Task: `deploy.sh`, encrypted off-machine backup, `docs/deploy.md`.

Result: built. Files: `deploy.sh`, `offsite.sh`, `deploy/`, `core/dashboard/backup.py`, `docs/deploy.md`,
`tests/dashboard/test_deploy_database.py`.

Passed with the real Docker (Windows, Git Bash, throwaway compose projects, port 8261):
- first deploy with no image and no database;
- good update: healthy, a note survived;
- broken update (a migration that deletes the notes, health 503): went back, restored the copy, note survived, exit 1;
- `--stdout` then `--restore-stdin` against the app's volume.

Not tested: anything on the ProBook or Linux host; `offsite.sh` with restic (not installed here, only `bash -n`);
the systemd timer; Tailscale; the sudo commands; a failed build or failed pull; shellcheck (not installed).
