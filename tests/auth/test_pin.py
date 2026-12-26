"""The PIN: stored hashed, locked after five tries, set and cleared from the terminal (R-072 to R-075)."""

from __future__ import annotations

import io
import logging
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.auth import clear_lock, pin, set_pin
from tests.auth.conftest import App
from tests.auth.helpers import code, pin_try
from tests.fakes.app import PIN, local_client, query

WRONG = "000000"


def test_the_right_pin_unlocks_and_the_wrong_one_does_not(client: TestClient) -> None:
    assert code(client.get("/api/personalities")) == (401, "locked")
    assert code(pin_try(client, WRONG)) == (401, "no_match")
    assert "jarvis_session" not in client.cookies
    assert pin_try(client).json() == {"unlocked": True}
    assert client.get("/api/personalities").status_code == 200


def test_without_a_pin_nothing_unlocks_and_nothing_is_counted(jarvis: App) -> None:
    with jarvis.start() as client:
        for _ in range(7):
            response = pin_try(client)
            assert code(response) == (401, "no_match")
            assert "No PIN is set yet" in response.json()["error"]["message"]
        assert query(client, "SELECT * FROM settings WHERE key LIKE 'pin%'") == []


@pytest.mark.parametrize("typed", ["", "12345a", "١٢٣٤٥٦", "1" * 33, "123456 "])
def test_what_cannot_be_a_pin_is_refused_and_not_counted(client: TestClient, typed: str) -> None:
    for _ in range(7):
        assert code(pin_try(client, typed)) == (400, "bad_request")
    assert pin_try(client).status_code == 200


def test_five_wrong_tries_lock_for_fifteen_minutes(jarvis: App, client: TestClient) -> None:
    for _ in range(5):
        assert code(pin_try(client, WRONG)) == (401, "no_match")
    assert code(pin_try(client)) == (429, "pin_locked")
    jarvis.clock.advance(15 * 60 - 1)
    assert code(pin_try(client)) == (429, "pin_locked")
    jarvis.clock.advance(2)
    assert code(pin_try(client, WRONG)) == (401, "no_match")  # a new count, not locked at once
    assert pin_try(client).status_code == 200


def test_a_success_starts_the_count_again(client: TestClient) -> None:
    for _ in range(3):
        for _ in range(4):
            assert code(pin_try(client, WRONG)) == (401, "no_match")
        assert pin_try(client).status_code == 200


def test_the_lock_holds_after_a_restart_and_for_another_device(jarvis: App) -> None:
    pin.store(jarvis.tmp_path / "data", PIN, 6)
    with jarvis.start() as client:
        for _ in range(5):
            pin_try(client, WRONG)
    with jarvis.start() as again:
        other = local_client(again.app, signed_in=False, client=("192.168.1.7", 5))
        assert code(pin_try(other)) == (429, "pin_locked")
        assert code(pin_try(again)) == (429, "pin_locked")


def test_parallel_tries_cannot_pass_the_limit(client: TestClient) -> None:
    """BS-01."""
    with ThreadPoolExecutor(12) as pool:
        answers = list(pool.map(lambda _: pin_try(client, WRONG).status_code, range(12)))
    assert sorted(answers) == [401] * 5 + [429] * 7


def test_the_pin_is_stored_as_a_salted_scrypt_hash_only(
    jarvis: App, client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    """BS-11, R-073."""
    caplog.set_level(logging.DEBUG)
    pin_try(client, "135790")
    pin_try(client)
    stored = query(client, "SELECT value FROM settings WHERE key = 'pin_hash'")[0]["value"]
    name, n, r, p, salt, digest = stored.split("$")
    assert (name, n, r, p, len(bytes.fromhex(salt)), len(bytes.fromhex(digest))) == (
        "scrypt",
        "32768",
        "8",
        "1",
        16,
        32,
    )
    assert stored != pin.hash_pin(PIN)  # a new salt each time
    for path in (jarvis.tmp_path / "data").iterdir():
        if path.is_file():
            assert PIN.encode() not in path.read_bytes()
    assert PIN not in caplog.text and "135790" not in caplog.text


@pytest.mark.parametrize("stored", ["", "plain", "md5$1$1$1$00$00", "scrypt$3$8$1$00$00", "scrypt$32768$8$1$zz$00"])
def test_a_damaged_hash_matches_nothing(stored: str) -> None:
    assert not pin.matches(PIN, stored)


def run_set_pin(monkeypatch: pytest.MonkeyPatch, data: Path, typed: str, arguments: list[str] | None = None) -> int:
    monkeypatch.setenv("JARVIS_DATA_DIR", str(data))
    monkeypatch.setattr(sys, "argv", ["set_pin", *(arguments or [])])
    monkeypatch.setattr(sys, "stdin", io.StringIO(typed))
    return set_pin.main()


def rows(data: Path, sql: str) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(data / "jarvis.db")) as db:
        return db.execute(sql).fetchall()


def test_set_pin_creates_the_database_and_ends_every_session(
    jarvis: App, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    data = jarvis.tmp_path / "data"
    assert run_set_pin(monkeypatch, data, f"{PIN}\n{PIN}\n") == 0
    assert PIN not in capsys.readouterr().out
    with jarvis.start() as client:
        assert pin_try(client).status_code == 200
        assert run_set_pin(monkeypatch, data, "975310\n975310\n") == 0
        assert code(client.get("/api/personalities")) == (401, "locked")  # BS-09: the old session is gone
        assert code(pin_try(client)) == (401, "no_match")
        assert pin_try(client, "975310").status_code == 200


@pytest.mark.parametrize(
    ("typed", "arguments", "status"),
    [
        ("246810\n246811\n", None, 1),
        ("12345\n12345\n", None, 1),  # R-072: five digits
        ("abcdef\nabcdef\n", None, 1),
        ("1" * 33 + "\n" + "1" * 33 + "\n", None, 1),
        ("", None, 1),
        ("", ["246810"], 2),
    ],
    ids=["differ", "short", "letters", "long", "nothing", "as an argument"],
)
def test_set_pin_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, typed: str, arguments: list[str] | None, status: int
) -> None:
    assert run_set_pin(monkeypatch, tmp_path, typed, arguments) == status
    assert not (tmp_path / "jarvis.db").exists()


def test_clear_lock_frees_both(jarvis: App, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    for _ in range(5):
        pin_try(client, WRONG)
    assert client.portal is not None
    client.portal.call(
        client.app.state.db.execute,  # type: ignore[attr-defined]
        "INSERT INTO settings VALUES ('face_locked_until', '2099-01-01T00:00:00Z'), ('face_failed', '5')",
    )
    monkeypatch.setenv("JARVIS_DATA_DIR", str(jarvis.tmp_path / "data"))
    assert clear_lock.main() == 0
    assert query(client, "SELECT key FROM settings WHERE key LIKE '%lock%' OR key LIKE '%failed'") == []
    assert pin_try(client).status_code == 200
