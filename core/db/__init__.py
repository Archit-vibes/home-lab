"""The one SQLite database: a single connection behind a lock (contracts section 3)."""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any

import aiosqlite

Row = sqlite3.Row
FILE_NAME = "jarvis.db"


class Transaction:
    def __init__(self, connection: aiosqlite.Connection) -> None:
        self._connection = connection

    async def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        async with self._connection.execute(sql, params) as cursor:
            return cursor.lastrowid or 0

    async def fetch_all(self, sql: str, params: Sequence[Any] = ()) -> list[Row]:
        async with self._connection.execute(sql, params) as cursor:
            return list(await cursor.fetchall())

    async def fetch_one(self, sql: str, params: Sequence[Any] = ()) -> Row | None:
        async with self._connection.execute(sql, params) as cursor:
            return await cursor.fetchone()


class Database:
    def __init__(self, connection: aiosqlite.Connection) -> None:
        self._connection = connection
        self._lock = asyncio.Lock()
        self._open: object | None = None  # marks the transaction now holding the lock
        self._inside: ContextVar[object | None] = ContextVar("inside_transaction", default=None)

    @asynccontextmanager
    async def _locked(self) -> AsyncIterator[None]:
        """The lock, or an error where waiting for it could never end."""
        if self._open is not None and self._inside.get() is self._open:
            raise RuntimeError("inside a transaction use the Transaction, not the Database")
        async with self._lock:
            yield

    @classmethod
    async def open(cls, path: Path) -> Database:
        connection = await aiosqlite.connect(path, timeout=5, isolation_level=None)
        connection.row_factory = sqlite3.Row
        await connection.execute("PRAGMA foreign_keys = ON")
        return cls(connection)

    async def close(self) -> None:
        await self._connection.close()

    async def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        """Returns lastrowid. Each statement commits by itself."""
        async with self._locked():
            return await Transaction(self._connection).execute(sql, params)

    async def fetch_all(self, sql: str, params: Sequence[Any] = ()) -> list[Row]:
        async with self._locked():
            return await Transaction(self._connection).fetch_all(sql, params)

    async def fetch_one(self, sql: str, params: Sequence[Any] = ()) -> Row | None:
        async with self._locked():
            return await Transaction(self._connection).fetch_one(sql, params)

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[Transaction]:
        """All or nothing. Inside it use only the yielded object: the database itself raises."""
        async with self._locked():
            try:
                await self._connection.execute("BEGIN IMMEDIATE")
                self._open = object()
                marker = self._inside.set(self._open)
                try:
                    yield Transaction(self._connection)
                finally:
                    self._open = None
                    self._inside.reset(marker)
                await self._connection.execute("COMMIT")
            except BaseException:
                # Also after a cancelled or failed BEGIN or COMMIT: the statement runs on in its thread, and
                # this one is queued behind it. It does nothing when no transaction is open.
                await self._connection.rollback()
                raise
