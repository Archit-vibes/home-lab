import asyncio
from collections.abc import AsyncIterator
from contextvars import Context
from pathlib import Path

import pytest

from core.db import Database


@pytest.fixture
async def db(tmp_path: Path) -> AsyncIterator[Database]:
    database = await Database.open(tmp_path / "x.db")
    await database.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, a TEXT)")
    yield database
    await database.close()


async def test_execute_and_fetch(db: Database) -> None:
    assert await db.execute("INSERT INTO t (a) VALUES (?)", ("x",)) == 1
    row = await db.fetch_one("SELECT * FROM t")
    assert row is not None and row["a"] == "x"
    assert await db.fetch_one("SELECT * FROM t WHERE id = 9") is None
    assert len(await db.fetch_all("SELECT * FROM t")) == 1


async def test_a_failed_transaction_leaves_nothing(db: Database) -> None:
    with pytest.raises(RuntimeError):
        async with db.transaction() as tx:
            await tx.execute("INSERT INTO t (a) VALUES ('x')")
            raise RuntimeError
    assert await db.fetch_all("SELECT * FROM t") == []


async def test_other_writes_wait_for_a_transaction(db: Database) -> None:
    async with db.transaction() as tx:
        # A task of its own context, as another request is.
        insert = db.execute("INSERT INTO t (a) VALUES ('later')")
        other = asyncio.create_task(insert, context=Context())
        await asyncio.sleep(0.05)
        assert not other.done()
        await tx.execute("INSERT INTO t (a) VALUES ('first')")
    await other
    assert [row["a"] for row in await db.fetch_all("SELECT a FROM t ORDER BY id")] == ["first", "later"]


async def test_using_the_database_inside_a_transaction_raises_instead_of_hanging(db: Database) -> None:
    async def nested() -> None:
        async with db.transaction():
            pass

    async with asyncio.timeout(5):
        async with db.transaction():
            for call in (db.execute("SELECT 1"), db.fetch_one("SELECT 1"), db.fetch_all("SELECT 1"), nested()):
                with pytest.raises(RuntimeError, match="use the Transaction"):
                    await call
            with pytest.raises(RuntimeError):
                await asyncio.gather(db.execute("SELECT 1"))
        assert await db.fetch_all("SELECT * FROM t") == []  # free again afterwards
