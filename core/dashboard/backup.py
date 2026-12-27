"""A copy of the database each day, without the sessions (R-171, BS-10). By hand: `python -m core.dashboard.backup`.

The copy that leaves the machine is encrypted apart from this (D-048, offsite.sh). `deploy.sh` uses the other options;
restore only while the app is stopped.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from collections.abc import Sequence
from contextlib import closing, suppress
from pathlib import Path
from typing import BinaryIO

from core.config import Settings, load_settings
from core.context import Clock, SafeLogger, iso_utc
from core.dashboard import LAST_BACKUP
from core.db import FILE_NAME, Database
from core.logs import configure_logging

FOLDER = "backups"
# Only these are counted and removed, so a copy made before a deploy rotates apart.
PREFIX = "daily-"
DEPLOY_PREFIX = "deploy-"
STALE_SECONDS = 3600  # a half-made copy this old was left by a run that was killed
_RECORD = "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value"


def _copy(source: Path, target: Path) -> None:
    """A consistent copy of `source`, taken while others write, with no trace of any session."""
    if not source.is_file():
        raise FileNotFoundError("there is no database to back up")
    with closing(sqlite3.connect(source, timeout=5)) as database, closing(sqlite3.connect(target)) as copy:
        database.backup(copy)
        copy.execute("PRAGMA journal_mode = DELETE")  # one file, with no -wal beside it
        copy.execute("PRAGMA secure_delete = ON")
        copy.execute("DELETE FROM sessions")
        copy.commit()
        copy.execute("VACUUM")  # rows that were deleted earlier are still in free pages until this


def create(data_dir: Path, keep: int, stamp: str, prefix: str = PREFIX) -> Path:
    """Write `backups/<prefix><stamp>.db` (mode 0600) and keep the newest `keep` with that prefix. Blocks."""
    folder = data_dir / FOLDER
    folder.mkdir(mode=0o700, exist_ok=True)
    for leftover in folder.glob(".partial-*"):
        with suppress(OSError):
            if time.time() - leftover.stat().st_mtime > STALE_SECONDS:
                leftover.unlink()
    handle, name = tempfile.mkstemp(prefix=".partial-", dir=folder)  # made with mode 0600
    os.close(handle)
    partial = Path(name)
    try:
        _copy(data_dir / FILE_NAME, partial)
        target = folder / f"{prefix}{stamp}.db"
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    for old in sorted(folder.glob(f"{prefix}*.db"))[:-keep]:
        old.unlink()
    return target


def schema(data_dir: Path) -> str:
    """The migrations the database has had, on one line. Empty when there is no database."""
    path = data_dir / FILE_NAME
    if not path.is_file():
        return ""
    with closing(sqlite3.connect(path, timeout=5)) as database:
        rows = database.execute("SELECT owner, version FROM schema_migrations ORDER BY owner, version").fetchall()
    return " ".join(f"{owner}:{version}" for owner, version in rows)


def restore(data_dir: Path, source: BinaryIO, stamp: str) -> None:
    """Put the database read from `source` in place. The one it replaces is moved to `backups/`, never deleted.

    Only while the app is stopped. Raises, changing nothing, when `source` is not a whole Jarvis database.
    """
    folder = data_dir / FOLDER
    folder.mkdir(mode=0o700, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=".partial-", dir=folder)
    partial = Path(name)
    try:
        with os.fdopen(handle, "wb") as output:
            shutil.copyfileobj(source, output)
        with closing(sqlite3.connect(partial)) as database:
            if database.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("the backup is damaged")
            database.execute("SELECT 1 FROM schema_migrations")  # an empty or foreign file has none
        # The -wal and -shm files belong to the old database: they move with it.
        for suffix in ("", "-wal", "-shm"):
            old = data_dir / f"{FILE_NAME}{suffix}"
            if old.exists():
                old.replace(folder / f"replaced-{stamp}.db{suffix}")
        partial.replace(data_dir / FILE_NAME)
    finally:
        partial.unlink(missing_ok=True)


def stream(data_dir: Path, output: BinaryIO) -> None:
    """A fresh copy to `output`, for the copy that goes to another device."""
    folder = data_dir / FOLDER
    folder.mkdir(mode=0o700, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix=".partial-", dir=folder)
    os.close(handle)
    partial = Path(name)
    try:
        _copy(data_dir / FILE_NAME, partial)
        with partial.open("rb") as copy:
            shutil.copyfileobj(copy, output)
    finally:
        partial.unlink(missing_ok=True)


async def run(db: Database, data_dir: Path, keep: int, clock: Clock, log: SafeLogger) -> Path | None:
    """Make a backup and record how it went in `backup_last`. None when it failed, which is logged."""
    moment = clock.utcnow()
    made = None
    try:
        made = await asyncio.to_thread(create, data_dir, keep, f"{moment:%Y%m%d-%H%M%S}")
        log.info("backup_made")
    except Exception as exc:
        log.exception("backup_failed", exc)
    try:
        await db.execute(_RECORD, (LAST_BACKUP, json.dumps({"at": iso_utc(moment), "ok": made is not None})))
    except Exception as exc:
        log.exception("backup_not_recorded", exc)
    return made


async def _by_hand(settings: Settings) -> Path | None:
    path = settings.data_dir / FILE_NAME
    log = SafeLogger()
    if not path.is_file():  # opening it would make an empty one
        log.error("backup_failed_no_database")
        return None
    db = await Database.open(path)
    try:
        clock = Clock(settings.config.timezone)
        return await run(db, settings.data_dir, settings.config.backup.keep, clock, log)
    finally:
        await db.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="core.dashboard.backup", description="With no option: today's backup.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--pre-deploy", action="store_true", help="a copy that rotates apart from the daily ones")
    group.add_argument("--schema", action="store_true", help="print the migrations the database has had")
    group.add_argument("--restore", metavar="NAME", help="put a file from backups/ back; app stopped")
    group.add_argument("--restore-stdin", action="store_true", help="the same, reading the database from stdin")
    group.add_argument("--stdout", action="store_true", help="write a fresh copy to stdout")
    args = parser.parse_args(argv)
    configure_logging()
    settings = load_settings()
    data_dir = settings.data_dir
    stamp = f"{Clock(settings.config.timezone).utcnow():%Y%m%d-%H%M%S}"
    if args.schema:
        print(f"schema={schema(data_dir)}")
    elif args.pre_deploy:
        made = None
        if (data_dir / FILE_NAME).is_file():  # none before the first start
            made = create(data_dir, settings.config.backup.keep, stamp, DEPLOY_PREFIX)
        print(f"backup={made.name if made else ''}")
    elif args.restore:
        with (data_dir / FOLDER / Path(args.restore).name).open("rb") as source:
            restore(data_dir, source, stamp)
    elif args.restore_stdin:
        restore(data_dir, sys.stdin.buffer, stamp)
    elif args.stdout:
        stream(data_dir, sys.stdout.buffer)
    else:
        daily = asyncio.run(_by_hand(settings))
        print(f"Backup written: {daily.name}" if daily else "The backup failed; see the line above.")
        return 0 if daily else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
