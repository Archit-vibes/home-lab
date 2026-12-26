"""Migrations that fail, and odd but valid SQL files (contracts section 3)."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

from core.app import create_app
from core.db import FILE_NAME
from core.db.migrate import CORE_MIGRATIONS, MigrationError, connect, migrate
from tests.fakes.app import settings_for


@pytest.fixture
def connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(connect(tmp_path / "x.db")) as opened:
        yield opened


def write(tmp_path: Path, **files: str) -> Path:
    folder = tmp_path / "migrations"
    folder.mkdir(exist_ok=True)
    for name, sql in files.items():
        (folder / f"{name}.sql").write_text(sql, encoding="utf-8")
    return folder


def versions(connection: sqlite3.Connection) -> list[int]:
    return [v for (v,) in connection.execute("SELECT version FROM schema_migrations ORDER BY version")]


def tables(connection: sqlite3.Connection) -> set[str]:
    found = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name != 'schema_migrations'")
    return {name for (name,) in found}


def test_a_later_failure_keeps_the_earlier_files_and_can_be_retried(
    tmp_path: Path, connection: sqlite3.Connection
) -> None:
    folder = write(tmp_path, **{"0001_a": "CREATE TABLE a (x);", "0002_b": "CREATE TABLE b (x); nonsense;"})
    with pytest.raises(sqlite3.Error):
        migrate(connection, "x", folder)
    assert (versions(connection), tables(connection), connection.in_transaction) == ([1], {"a"}, False)
    write(tmp_path, **{"0002_b": "CREATE TABLE b (x);"})
    migrate(connection, "x", folder)
    assert (versions(connection), tables(connection)) == ([1, 2], {"a", "b"})


@pytest.mark.parametrize("name", ["1_short", "00001_long", "0002-dash", "notes", "0001_again"])
def test_a_badly_named_or_repeated_file_runs_nothing(tmp_path: Path, connection: sqlite3.Connection, name: str) -> None:
    folder = write(tmp_path, **{"0001_a": "CREATE TABLE a (x);", name: "CREATE TABLE b (x);"})
    with pytest.raises(MigrationError):
        migrate(connection, "x", folder)
    assert (versions(connection), tables(connection)) == ([], set())


def test_an_applied_version_whose_file_is_gone_refuses(tmp_path: Path, connection: sqlite3.Connection) -> None:
    folder = write(tmp_path, **{"0001_a": "CREATE TABLE a (x);"})
    migrate(connection, "x", folder)
    (folder / "0001_a.sql").unlink()
    with pytest.raises(MigrationError, match="version 1"):
        migrate(connection, "x", folder)
    migrate(connection, "other", folder)  # another owner's rows do not matter


def test_semicolons_in_text_comments_and_triggers(tmp_path: Path, connection: sqlite3.Connection) -> None:
    sql = """-- first; then second
CREATE TABLE a (x TEXT DEFAULT 'one;two');
CREATE TABLE log (x);
CREATE TRIGGER t AFTER INSERT ON a BEGIN INSERT INTO log VALUES (new.x); INSERT INTO log VALUES (';'); END;
INSERT INTO a DEFAULT VALUES;
-- the end; really
"""
    migrate(connection, "x", write(tmp_path, **{"0001_a": sql}))
    assert [x for (x,) in connection.execute("SELECT x FROM log ORDER BY rowid")] == ["one;two", ";"]


def test_a_database_newer_than_core_refuses_to_start(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    settings.data_dir.mkdir()
    with closing(connect(settings.data_dir / FILE_NAME)) as database:
        migrate(database, "core", CORE_MIGRATIONS)
        database.execute("INSERT INTO schema_migrations VALUES ('core', 9999, '2027-01-01T00:00:00Z')")
    with pytest.raises(MigrationError, match="9999"):
        create_app(settings)
