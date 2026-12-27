from pathlib import Path

import pytest

from core.config import Config
from core.skills import Skills
from tests.fakes.app import FakeClock, query, running, say


def texts(client: object) -> list[str]:
    return [row["text"] for row in query(client, "SELECT text FROM notes ORDER BY id")]  # type: ignore[arg-type]


@pytest.mark.parametrize("command", ["note call the bank", "write down call the bank"])
def test_add(tmp_path: Path, command: str) -> None:
    with running(tmp_path) as client:
        result = say(client, command)
        assert (result["status"], result["reply"], result["action"]) == ("ok", "Noted.", "notes.add")
        assert texts(client) == ["call the bank"]


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        ("  note Buy  2% milk, NOT soy!  ", "Buy  2% milk, NOT soy!"),
        ("Note:  dots... and (brackets).", "dots... and (brackets)."),
        ("note line one\nline  two", "line one\nline  two"),
        ("note !!!", "!!!"),
        ("note what is this", "what is this"),
        (
            "note '); DROP TABLE notes;-- <img src=x onerror=alert(1)>",
            "'); DROP TABLE notes;-- <img src=x onerror=alert(1)>",
        ),
        ("note turn desk light off", "turn desk light off"),
        ("note read my notes", "read my notes"),
    ],
)
def test_typed_text_is_stored_exactly(tmp_path: Path, typed: str, stored: str) -> None:
    with running(tmp_path) as client:
        assert say(client, typed)["action"] == "notes.add"
        assert texts(client) == [stored]


def test_nothing_after_note_saves_nothing(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert say(client, "note")["status"] == "suggestion"
        assert texts(client) == []


def test_read_last_note(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert say(client, "read my last note")["reply"] == "You have no notes."
        say(client, "note first")
        say(client, "note second")
        assert say(client, "raed my last note")["reply"] == "Your last note: second"


def test_read_notes_gives_the_newest_five_and_the_total(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert say(client, "read my notes")["reply"] == "You have no notes."
        say(client, "note 1")
        assert say(client, "read my notes")["reply"] == "You have 1 note.\n1"
        for number in range(2, 8):
            say(client, f"note {number}")
        assert say(client, "read my notes")["reply"] == "You have 7 notes. The newest 5 are:\n7\n6\n5\n4\n3"


def test_read_count_comes_from_the_config(tmp_path: Path) -> None:
    config = Config(skills={"notes": {"read_count": 1}})
    with running(tmp_path, config=config) as client:
        say(client, "note a")
        say(client, "note b")
        assert say(client, "read my notes")["reply"] == "You have 2 notes. The newest 1 are:\nb"


def test_items_route_lists_every_note_newest_first(tmp_path: Path) -> None:
    with running(tmp_path, FakeClock()) as client:
        for number in range(7):
            say(client, f"note {number}")
        items = client.get("/api/skills/notes/items").json()["items"]
        assert [item["text"] for item in items] == ["6", "5", "4", "3", "2", "1", "0"]
        assert set(items[0]) == {"id", "text", "created_at"}
        assert items[0]["created_at"] == "2027-01-01T04:30:00Z"


def test_fixed_lines(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert client.portal is not None
        skills: Skills = client.app.state.skills  # type: ignore[attr-defined]
        lines = client.portal.call(skills.fixed_lines)
        assert {"Noted.", "You have no notes."} <= set(lines)


def test_parallel_adds_give_every_row(tmp_path: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    with running(tmp_path) as client:
        with ThreadPoolExecutor(max_workers=20) as pool:
            results = list(pool.map(lambda number: say(client, f"note {number}"), range(20)))
        assert {result["status"] for result in results} == {"ok"}
        assert sorted(texts(client), key=int) == [str(number) for number in range(20)]
