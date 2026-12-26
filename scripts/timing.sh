#!/usr/bin/env bash
# Log real start and end times to docs/timings.csv in the main checkout.
# Usage: timing.sh start|stop <wave> <task> <agent>
set -euo pipefail
[ $# -eq 4 ] || { echo "usage: timing.sh start|stop <wave> <task> <agent>" >&2; exit 2; }
for v in "$2" "$3" "$4"; do
  [[ "$v" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "use only letters, digits, . _ -: $v" >&2; exit 2; }
done
root="$(cd "$(git rev-parse --git-common-dir)/.." && pwd)"
dir="$root/logs/timing"; mkdir -p "$dir"
f="$dir/$2__$3__$4"
case "$1" in
  start) [ ! -e "$f" ] || { echo "already started: $f" >&2; exit 1; }; date +%s > "$f" ;;
  stop)
    [ -e "$f" ] || { echo "not started: $f" >&2; exit 1; }
    s="$(cat "$f")"; e="$(date +%s)"
    printf '%s,%s,%s,%s,%s,%s\n' "$2" "$3" "$4" "$(date -Iseconds -d "@$s")" "$(date -Iseconds -d "@$e")" \
      "$(awk -v s="$s" -v e="$e" 'BEGIN{printf "%.1f",(e-s)/60}')" >> "$root/docs/timings.csv"
    rm "$f" ;;
  *) echo "first argument must be start or stop" >&2; exit 2 ;;
esac
