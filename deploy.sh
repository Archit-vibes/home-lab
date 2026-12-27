#!/usr/bin/env bash
# Update Jarvis on the server: back up, pull, rebuild, restart, check health, and go back if the check fails.
# Run as a normal user in the docker group, from anywhere. It never deletes data or volumes. See docs/deploy.md.
set -euo pipefail
export MSYS_NO_PATHCONV=1 # Git Bash only: leave the paths given to Docker alone
cd "$(dirname "$0")"

WAIT=${JARVIS_DEPLOY_WAIT:-240} # seconds for the app to become healthy

say() { echo "deploy: $*"; }
die() {
  say "$*" >&2
  exit 1
}
# The database tool, run with whatever image is tagged now, so the app may be running, stopped or broken.
database() { docker compose run --rm --no-deps -T jarvis python -m core.dashboard.backup "$@" </dev/null; }
start() { docker compose up -d --no-build --wait --wait-timeout "$WAIT"; }
record() {
  mkdir -p logs
  echo "$(date -u +%FT%TZ) $*" >>logs/deploy.log
}

main() {
  local engine branch head image version old new previous backup before after had_image=1

  engine=$(docker version --format '{{.Server.Version}}') || die "Docker does not answer (are you in the docker group?)"
  # Older engines let other machines on the LAN reach ports published on 127.0.0.1.
  [ "${engine%%.*}" -ge 28 ] || die "Docker Engine 28 or later is needed, this is $engine"
  git diff --quiet HEAD -- || die "tracked files are changed here; nothing was done (see git status)"
  branch=$(git symbolic-ref --short -q HEAD) || die "not on a branch; nothing was done"
  head=$(git rev-parse HEAD)

  image=$(docker compose config --images jarvis)
  previous="${image%%:*}:previous"
  if ! docker image inspect "$image" >/dev/null 2>&1; then
    had_image=0
    say "no image yet: building the version that is here"
    JARVIS_VERSION=$(git rev-parse --short HEAD) docker compose build jarvis
  fi

  # What is running now is what to go back to, even if someone has pulled by hand since.
  version=$(docker image inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$image" |
    sed -n 's/^JARVIS_VERSION=//p')
  old=$(git rev-parse -q --verify "${version:-none}^{commit}") || old=$head
  docker tag "$image" "$previous"

  say "backing up the database"
  backup=$(database --pre-deploy | sed -n 's/^backup=//p' | tr -d '\r') || die "the backup failed; nothing was changed"
  before=$(database --schema | sed -n 's/^schema=//p' | tr -d '\r') || die "the database cannot be read; nothing was changed"
  [ -n "$backup" ] && say "backup: $backup" || say "no database yet, so nothing to back up"

  say "version now: $(git rev-parse --short "$old"); pulling $branch"
  git pull --ff-only || die "git pull failed; nothing was changed"
  new=$(git rev-parse --short HEAD)

  say "building $new"
  if ! JARVIS_VERSION=$new docker compose build jarvis; then
    git reset --quiet --keep "$old"
    record "from=${old:0:7} to=$new result=build-failed"
    die "the build failed; the running app was not touched and the code is back at ${old:0:7}"
  fi

  say "starting $new"
  if start; then
    record "from=${old:0:7} to=$new result=ok"
    say "done: $new is healthy"
    return 0
  fi

  say "$new did not become healthy: going back to ${old:0:7}" >&2
  say "(its log, while the container lasts: docker compose logs jarvis)" >&2
  mkdir -p logs
  docker compose logs --no-color --tail 40 jarvis >"logs/failed-$new.log" 2>&1 || true
  docker compose stop jarvis || true
  git reset --quiet --keep "$old" || die "could not put the old code back; the app is stopped"
  if [ "$had_image" = 1 ]; then
    docker tag "$previous" "$image"
  else
    JARVIS_VERSION=$(git rev-parse --short HEAD) docker compose build jarvis
  fi

  # A migrated database is one the old code may not read: put the backup back. The newer one is kept in backups/.
  after=$(database --schema | sed -n 's/^schema=//p' | tr -d '\r') || after=unreadable
  if [ -n "$backup" ] && [ "$after" != "$before" ]; then
    say "the database was changed by $new: restoring $backup"
    database --restore "$backup" || die "RESTORE FAILED; the app is stopped. The backup is backups/$backup in the data volume"
  fi

  if start; then
    record "from=${old:0:7} to=$new result=rolled-back"
    say "rolled back: ${old:0:7} is running again. $new was NOT deployed (log: logs/failed-$new.log)" >&2
    exit 1
  fi
  record "from=${old:0:7} to=$new result=rollback-failed"
  say "ROLLBACK FAILED: ${old:0:7} is not healthy either. See: docker compose logs jarvis" >&2
  exit 2
}

# One line, so bash has read everything before the pull can change this file.
main "$@"; exit
