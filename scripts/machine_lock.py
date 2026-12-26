#!/usr/bin/env python3
"""Run a command while holding the one lock for this laptop's shared resources: speech and face models, Docker and
port 8000. Only one agent at a time may use them.

    python scripts/machine_lock.py --name voice -- python scripts/check.py --docker

The lock is an operating system lock on a file in the main checkout, so every worktree shares it and it is released
the moment its holder ends, however it ends. A command that is already under the lock may call this again.
Exit status: the command's own, or 75 if the lock could not be had within `--timeout` seconds.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import IO

HELD = "JARVIS_MACHINE_LOCK_HELD"
LOCK_FILE = "JARVIS_MACHINE_LOCK_FILE"  # for the tests
BUSY = 75
ROOT = Path(__file__).resolve().parent.parent


def lock_path() -> Path:
    """`logs/machine.lock` of the main checkout."""
    if override := os.environ.get(LOCK_FILE):
        return Path(override)
    command = ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"]
    common = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    return Path(common).parent / "logs" / "machine.lock"


def try_lock(handle: IO[bytes]) -> bool:
    try:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _owner(path: Path) -> str:
    try:
        return path.with_suffix(".owner").read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"


def run_locked(command: Sequence[str], name: str, timeout: float, poll: float = 1.0) -> int:
    program = shutil.which(command[0]) or command[0]  # by PATH: Windows would otherwise prefer System32's bash
    arguments = [program, *command[1:]]
    if os.environ.get(HELD):
        return subprocess.run(arguments, check=False).returncode
    path = lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    with path.open("ab") as handle:
        told = False
        while not try_lock(handle):
            if time.monotonic() >= deadline:
                print(f"machine lock busy, held by: {_owner(path)}", file=sys.stderr)
                return BUSY
            if not told:
                print(f"waiting for the machine lock, held by: {_owner(path)}", file=sys.stderr, flush=True)
                told = True
            time.sleep(poll)
        since = datetime.now().isoformat(timespec="seconds")
        path.with_suffix(".owner").write_text(f"{name} pid {os.getpid()} since {since}\n", encoding="utf-8")
        # Closing the file releases the lock.
        return subprocess.run(arguments, env={**os.environ, HELD: "1"}, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a command under the machine lock.")
    parser.add_argument("--name", default="unnamed", help="who holds it, shown to those who wait")
    parser.add_argument("--timeout", type=float, default=1800, help="seconds to wait for it")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="after --")
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("give a command after --")
    return run_locked(command, args.name, args.timeout)


if __name__ == "__main__":
    sys.exit(main())
