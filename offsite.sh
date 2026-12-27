#!/usr/bin/env bash
# The encrypted copy of the database on another device, with restic (Debian package). See docs/deploy.md.
#   ./offsite.sh init            make the key and the repository, once
#   ./offsite.sh                 copy the database now (the daily timer runs this)
#   ./offsite.sh list            the copies that are there
#   ./offsite.sh restore [ID]    put a copy back (default: the newest); the current database is kept
# The one setting is JARVIS_BACKUP_TARGET in .env, a restic repository such as sftp:user@device:jarvis-backup
set -euo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")"

die() {
  echo "offsite: $*" >&2
  exit 1
}

target=${JARVIS_BACKUP_TARGET:-}
if [ -z "$target" ] && [ -f .env ]; then
  # Read the one line; .env is never run as a script.
  target=$(sed -n 's/^JARVIS_BACKUP_TARGET=//p' .env | tail -n 1 | tr -d '\r')
fi
[ -n "$target" ] || die "set JARVIS_BACKUP_TARGET in .env first (docs/deploy.md)"
export RESTIC_REPOSITORY=$target
export RESTIC_PASSWORD_FILE=${JARVIS_BACKUP_KEY_FILE:-$HOME/.config/jarvis/backup.key}
command -v restic >/dev/null || die "restic is not installed (sudo apt install restic)"

case ${1:-backup} in
init)
  if [ ! -f "$RESTIC_PASSWORD_FILE" ]; then
    mkdir -p "$(dirname "$RESTIC_PASSWORD_FILE")"
    (umask 077 && head -c 32 /dev/urandom | base64 >"$RESTIC_PASSWORD_FILE")
  fi
  restic init
  echo "KEEP THE KEY SAFE: copy $RESTIC_PASSWORD_FILE somewhere that is not this machine and not the backup"
  echo "device (a password manager). Without it no copy can ever be opened, if this disk dies."
  ;;
backup)
  [ -f "$RESTIC_PASSWORD_FILE" ] || die "no key yet: run ./offsite.sh init"
  # restic runs the command itself, so a failed copy makes no snapshot.
  restic backup --stdin-filename jarvis.db --stdin-from-command -- \
    docker compose run --rm --no-deps -T jarvis python -m core.dashboard.backup --stdout
  ;;
list)
  restic snapshots
  ;;
restore)
  # Fetched first, so a device that cannot be reached never leaves the app stopped.
  copy=$(mktemp) # mode 0600
  trap 'rm -f "$copy"' EXIT
  restic dump "${2:-latest}" /jarvis.db >"$copy"
  read -r -p "Replace the database with this copy? The current one is kept. Type yes: " answer
  [ "$answer" = yes ] || die "nothing was changed"
  docker compose stop jarvis
  restored=0
  docker compose run --rm --no-deps -T jarvis python -m core.dashboard.backup --restore-stdin <"$copy" && restored=1
  docker compose up -d --no-build --wait
  [ "$restored" = 1 ] || die "the copy was not restored; the app is running with the database it had"
  echo "offsite: restored"
  ;;
*)
  die "use: offsite.sh [init|backup|list|restore [ID]]"
  ;;
esac
