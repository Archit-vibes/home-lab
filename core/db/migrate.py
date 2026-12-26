"""Apply `NNNN_text.sql` files in number order, each in one transaction (contracts section 3).

Plain blocking `sqlite3`: this runs once, before the app serves anything.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from core.context import iso_utc

CORE_MIGRATIONS = Path(__file__).resolve().parent / "migrations"
_FILE_NAME = re.compile(r"(\d{4})_\w+\.sql")


class MigrationError(Exception):
    pass


def connect(path: Path) -> sqlite3.Connection:
    """An autocommit connection in WAL mode with the bookkeeping table in place."""
    connection = sqlite3.connect(path, timeout=5, isolation_level=None)
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations"
            "(owner TEXT, version INTEGER, applied_at TEXT, PRIMARY KEY(owner, version))"
        )
    except sqlite3.Error:
        connection.close()
        raise
    return connection


def _statements(script: str) -> list[str]:
    statements, current = [], ""
    for piece in script.split(";"):
        current += piece + ";"
        if sqlite3.complete_statement(current):
            statements.append(current)
            current = ""
    if current.strip():  # a comment, or something unfinished that must fail rather than be left out
        statements.append(current)
    return statements


def _files(folder: Path) -> dict[int, Path]:
    files: dict[int, Path] = {}
    for path in sorted(folder.glob("*.sql")):
        match = _FILE_NAME.fullmatch(path.name)
        if not match or int(match[1]) in files:
            raise MigrationError(f"bad or repeated migration number: {path.name}")
        files[int(match[1])] = path
    return files


def _no_transaction_control(action: int, *_: str | None) -> int:
    """A file that could end its own transaction could leave half its tables behind."""
    refused = action in (sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_SAVEPOINT)
    return sqlite3.SQLITE_DENY if refused else sqlite3.SQLITE_OK


def migrate(connection: sqlite3.Connection, owner: str, folder: Path) -> None:
    """Bring `owner`'s tables up to date. Raises when the database is newer than the code, or a file fails."""
    files = _files(folder)
    rows = connection.execute("SELECT version FROM schema_migrations WHERE owner = ?", (owner,))
    applied = {version for (version,) in rows}
    if unknown := applied - files.keys():
        raise MigrationError(f"{owner}: the database has version {max(unknown)}, which this code does not have")
    for version in sorted(files.keys() - applied):
        connection.execute("BEGIN IMMEDIATE")
        try:
            connection.set_authorizer(_no_transaction_control)
            try:
                for statement in _statements(files[version].read_text(encoding="utf-8")):
                    connection.execute(statement)
            finally:
                connection.set_authorizer(None)
            connection.execute(
                "INSERT INTO schema_migrations VALUES (?, ?, ?)", (owner, version, iso_utc(datetime.now(UTC)))
            )
        except BaseException:
            connection.rollback()  # does nothing if the failed statement already ended the transaction
            raise
        connection.execute("COMMIT")
