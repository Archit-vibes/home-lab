"""A copy of the database each day, without the sessions (R-171, BS-10). By hand: `python -m core.dashboard.backup`.

The copy that leaves the machine is encrypted apart from this (D-048).
"""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import sys
import tempfile
import time
from contextlib import closing, suppress
from pathlib import Path

from core.config import Settings, load_settings
from core.context import Clock, SafeLogger, iso_utc
from core.dashboard import LAST_BACKUP
from core.db import FILE_NAME, Database
from core.logs import configure_logging

FOLDER = "backups"
# Only these are counted and removed, so a copy made before a deploy rotates apart.
PREFIX = "daily-"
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


def create(data_dir: Path, keep: int, stamp: str) -> Path:
    """Write `backups/daily-<stamp>.db` (mode 0600) and keep the newest `keep` of them. Blocks."""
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
        target = folder / f"{PREFIX}{stamp}.db"
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    for old in sorted(folder.glob(f"{PREFIX}*.db"))[:-keep]:
        old.unlink()
    return target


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


def main() -> int:
    configure_logging()
    made = asyncio.run(_by_hand(load_settings()))
    print(f"Backup written: {made.name}" if made else "The backup failed; see the line above.")
    return 0 if made else 1


if __name__ == "__main__":
    sys.exit(main())
