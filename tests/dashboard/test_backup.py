"""The daily backup (R-171, R-196, AC-05, BL-22, BS-10)."""

import asyncio
import json
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from core import dashboard
from core.config import ROOT, BackupConfig, Config
from core.dashboard import backup
from tests.dashboard.database import execute
from tests.fakes.app import FakeClock, query, running, say

MARKER = "session-marker-" + "q" * 40


def add_session(client: Any, session_id: str) -> None:
    insert = "INSERT INTO sessions (id, created_at, expires_at) VALUES (?, '2027-01-01T00:00:00Z', 'x')"
    execute(client, insert, (session_id,))


def sessions_in(path: Path) -> int:
    with closing(sqlite3.connect(path)) as database:
        return int(database.execute("SELECT count(*) FROM sessions").fetchone()[0])


def test_a_restored_backup_shows_the_same_notes(tmp_path: Path) -> None:
    """R-171, with the app running and writing."""
    with running(tmp_path) as client:
        say(client, "note first")
        say(client, "note second")
        (tmp_path / "data" / "google_token.json").write_text("{}", encoding="utf-8")  # D-005: not backed up
        notes = client.get("/api/skills/notes/items").json()
        made = backup.create(tmp_path / "data", 14, "20270101-000000")
        say(client, "note after the backup")
    restored = tmp_path / "restored"
    (restored / "data").mkdir(parents=True)
    shutil.copy(made, restored / "data" / "jarvis.db")
    with running(restored) as client:
        assert client.get("/api/skills/notes/items").json() == notes
    assert made.parent == tmp_path / "data" / "backups"
    assert [path.name for path in made.parent.iterdir()] == ["daily-20270101-000000.db"]


def test_a_backup_holds_no_session_not_even_in_free_pages(tmp_path: Path) -> None:
    """BS-10: one live session and one already deleted from the database."""
    with running(tmp_path) as client:
        add_session(client, MARKER + "-live")
        add_session(client, MARKER + "-ended")
        execute(client, "DELETE FROM sessions WHERE id LIKE '%-ended'")
        made = backup.create(tmp_path / "data", 14, "20270101-000000")
        assert len(query(client, "SELECT * FROM sessions")) == 2  # its own stay: this client's and the live one
    assert sessions_in(made) == 0
    assert MARKER.encode() not in made.read_bytes()


def test_a_backup_is_for_the_owner_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """BS-10, mode 0600: it is made by `mkstemp` and never opened up. Linux shows the mode; Windows cannot."""
    made_by = []
    real = tempfile.mkstemp

    def mkstemp(**kwargs: Any) -> tuple[int, str]:
        made_by.append(kwargs["dir"])
        made: tuple[int, str] = real(**kwargs)
        return made

    monkeypatch.setattr(tempfile, "mkstemp", mkstemp)
    with running(tmp_path):
        made = backup.create(tmp_path / "data", 14, "20270101-000000")
    assert made_by == [made.parent]
    if os.name == "posix":
        assert stat.S_IMODE(made.stat().st_mode) == 0o600


def test_only_daily_backups_rotate(tmp_path: Path) -> None:
    """BS-10: a copy made before a deploy is neither counted nor removed."""
    with running(tmp_path):
        folder = tmp_path / "data" / "backups"
        folder.mkdir()
        (folder / "predeploy-20200101-000000.db").write_bytes(b"x")
        for day in range(1, 5):
            backup.create(tmp_path / "data", 2, f"2027010{day}-030000")
    assert sorted(path.name for path in folder.iterdir()) == [
        "daily-20270103-030000.db",
        "daily-20270104-030000.db",
        "predeploy-20200101-000000.db",
    ]


def test_a_failed_copy_leaves_nothing_behind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(source: Path, target: Path) -> None:
        target.write_bytes(b"half")
        raise sqlite3.OperationalError("disk full")

    (tmp_path / "backups").mkdir()
    (tmp_path / "backups" / "daily-20260101-000000.db").write_bytes(b"old")
    monkeypatch.setattr(backup, "_copy", broken)
    with pytest.raises(sqlite3.OperationalError):
        backup.create(tmp_path, 1, "20270101-000000")
    assert [path.name for path in (tmp_path / "backups").iterdir()] == ["daily-20260101-000000.db"]


def test_what_a_killed_run_left_is_removed_once_old(tmp_path: Path) -> None:
    with running(tmp_path):
        folder = tmp_path / "data" / "backups"
        folder.mkdir()
        old, fresh = folder / ".partial-old", folder / ".partial-fresh"
        old.write_bytes(b"x")
        fresh.write_bytes(b"x")
        then = time.time() - 2 * backup.STALE_SECONDS
        os.utime(old, (then, then))
        backup.create(tmp_path / "data", 14, "20270101-000000")
    assert not old.exists() and fresh.exists()


def test_the_job_runs_at_the_configured_hour_in_the_config_time_zone(tmp_path: Path) -> None:
    """BL-22: 03:00 in Asia/Kolkata is 21:30 UTC."""

    async def next_run() -> datetime:
        scheduler = AsyncIOScheduler()
        state = type("State", (), {})()
        state.settings = type("Settings", (), {"config": Config(backup=BackupConfig(hour=3))})()
        state.clock = FakeClock()
        dashboard.schedule(scheduler, state)
        trigger = scheduler.get_jobs()[0].trigger
        found: datetime = trigger.get_next_fire_time(None, datetime(2027, 1, 1, tzinfo=UTC))
        return found

    assert asyncio.run(next_run()).astimezone(UTC) == datetime(2027, 1, 1, 21, 30, tzinfo=UTC)


def run_the_job(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, until_done: Any, **changes: Any) -> Any:
    """Start the app, bring its own backup job forward to now and wait for the recorded result."""
    schedulers: list[AsyncIOScheduler] = []
    real = dashboard.schedule

    def schedule(scheduler: AsyncIOScheduler, state: Any) -> None:
        schedulers.append(scheduler)
        real(scheduler, state)

    monkeypatch.setattr(dashboard, "schedule", schedule)
    with running(tmp_path, **changes) as client:
        assert client.portal is not None

        async def now() -> None:
            schedulers[0].modify_job(dashboard.BACKUP_JOB, next_run_time=datetime.now(UTC) - timedelta(hours=5))

        client.portal.call(now)
        deadline = time.monotonic() + 10
        while (found := client.get("/api/stats").json()["backup"]) is None and time.monotonic() < deadline:
            time.sleep(0.05)
        until_done(client)
        return found


def test_the_scheduled_job_makes_a_backup_and_records_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """R-196 and AC-05, also for a run that is hours late."""
    found = run_the_job(tmp_path, monkeypatch, lambda client: None)
    assert found == {"at": "2027-01-01T04:30:00Z", "ok": True}
    assert [p.name for p in (tmp_path / "data" / "backups").iterdir()] == ["daily-20270101-043000.db"]


def test_a_failed_backup_is_logged_and_shown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(source: Path, target: Path) -> None:
        raise sqlite3.OperationalError("private-detail")

    monkeypatch.setattr(backup, "_copy", broken)
    found = run_the_job(tmp_path, monkeypatch, lambda client: None)
    assert found == {"at": "2027-01-01T04:30:00Z", "ok": False}
    assert "backup_failed error_type=OperationalError" in caplog.text
    assert "private-detail" not in caplog.text


def command(data_dir: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "JARVIS_DATA_DIR": str(data_dir)}
    return subprocess.run(
        [sys.executable, "-W", "error", "-m", "core.dashboard.backup"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_by_hand(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        say(client, "note kept")
        done = command(tmp_path / "data")
        shown = client.get("/api/stats").json()["backup"]
    assert done.returncode == 0, done.stderr
    (made,) = (tmp_path / "data" / "backups").iterdir()
    assert done.stdout == f"Backup written: {made.name}\n"
    assert shown["ok"] is True
    with closing(sqlite3.connect(tmp_path / "data" / "jarvis.db")) as database:
        stored = database.execute("SELECT value FROM settings WHERE key = 'backup_last'").fetchone()[0]
    assert json.loads(stored) == shown


def test_by_hand_without_a_database_fails_and_makes_none(tmp_path: Path) -> None:
    done = command(tmp_path)
    assert done.returncode == 1
    assert "backup_failed_no_database" in done.stderr
    assert list(tmp_path.iterdir()) == []
