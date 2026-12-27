"""What deploy.sh and offsite.sh ask of the database (R-168, R-197, R-172)."""

import io
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from core.dashboard import backup


def database(path: Path, note: str) -> None:
    with closing(sqlite3.connect(path)) as db:
        db.executescript(
            "CREATE TABLE schema_migrations (owner TEXT, version INTEGER, applied_at TEXT);"
            "CREATE TABLE sessions (id TEXT); CREATE TABLE notes (text TEXT);"
            "INSERT INTO schema_migrations VALUES ('core', 1, 'x');"
        )
        db.execute("INSERT INTO notes VALUES (?)", (note,))
        db.commit()


def note_in(path: Path) -> str:
    with closing(sqlite3.connect(path)) as db:
        return str(db.execute("SELECT text FROM notes").fetchone()[0])


def test_a_restore_puts_the_copy_back_and_keeps_what_it_replaced(tmp_path: Path) -> None:
    database(tmp_path / "jarvis.db", "old")
    copy = io.BytesIO()
    backup.stream(tmp_path, copy)
    (tmp_path / "jarvis.db").unlink()
    database(tmp_path / "jarvis.db", "newer")
    copy.seek(0)
    backup.restore(tmp_path, copy, "stamp")
    assert note_in(tmp_path / "jarvis.db") == "old"
    assert note_in(tmp_path / "backups" / "replaced-stamp.db") == "newer"
    assert backup.schema(tmp_path) == "core:1"
    assert not list((tmp_path / "backups").glob(".partial-*"))


@pytest.mark.parametrize("data", [b"", b"not a database" * 100])
def test_a_restore_of_something_else_changes_nothing(tmp_path: Path, data: bytes) -> None:
    database(tmp_path / "jarvis.db", "kept")
    with pytest.raises(sqlite3.DatabaseError):
        backup.restore(tmp_path, io.BytesIO(data), "stamp")
    assert note_in(tmp_path / "jarvis.db") == "kept"
    assert not list((tmp_path / "backups").iterdir())


def test_copies_made_before_a_deploy_rotate_apart_from_the_daily_ones(tmp_path: Path) -> None:
    database(tmp_path / "jarvis.db", "n")
    backup.create(tmp_path, 1, "1")
    backup.create(tmp_path, 1, "2", backup.DEPLOY_PREFIX)
    backup.create(tmp_path, 1, "3", backup.DEPLOY_PREFIX)
    assert sorted(path.name for path in (tmp_path / "backups").iterdir()) == ["daily-1.db", "deploy-3.db"]
