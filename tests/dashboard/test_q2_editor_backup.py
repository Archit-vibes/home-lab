"""R-018, R-021 and R-022 at their limits, and the daily backup files."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from core.dashboard import backup
from tests.fakes.app import running, say


def add(client: TestClient, phrase: str, skill: str = "notes", action: str = "add") -> Any:
    return client.post("/api/commands", json={"phrase": phrase, "skill": skill, "action": action})


def find(client: TestClient, phrase: str) -> int:
    items = client.get("/api/commands").json()["items"]
    return int(next(item["id"] for item in items if item["phrase"] == phrase))


def test_a_phrase_of_200_characters_is_the_longest_saved(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        longest = "x" * 193 + " {text}"
        assert len(longest) == 200
        assert add(client, "y" + longest).status_code == 400
        assert add(client, f"  {longest}  ").status_code == 200  # the spaces around it do not count


@pytest.mark.parametrize("phrase", ["!!! {text}", "jot {TEXT}", "jot { text }", "jot {text} {text}", "jot }text{"])
def test_more_phrases_that_cannot_work_are_refused(tmp_path: Path, phrase: str) -> None:
    with running(tmp_path) as client:
        response = add(client, phrase)
    assert response.status_code == 400, response.text


@pytest.mark.parametrize("name", ["JARVIS", "Jarvis,"])
def test_a_name_at_the_start_is_refused_in_any_spelling(tmp_path: Path, name: str) -> None:
    with running(tmp_path) as client:
        assert add(client, f"{name} jot {{text}}").status_code == 400


def test_a_deleted_built_in_can_be_written_again_and_stays_after_a_restart(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert client.delete(f"/api/commands/{find(client, 'note {text}')}").status_code == 200
        assert add(client, "note {text}").status_code == 200
    with running(tmp_path) as client:
        phrases = [item["phrase"] for item in client.get("/api/commands").json()["items"]]
        assert phrases.count("note {text}") == 1
        assert say(client, "note abc")["action"] == "notes.add"


def test_turning_on_a_phrase_warns_of_a_close_one_added_while_it_was_off(tmp_path: Path) -> None:
    """R-021: an off phrase takes no part, so the warning comes when it is turned on."""
    with running(tmp_path) as client:
        command_id = find(client, "read my last note")
        client.patch(f"/api/commands/{command_id}", json={"enabled": False})
        add(client, "read my last notes", action="read_latest")
        response = client.patch(f"/api/commands/{command_id}", json={"enabled": True})
    assert response.json()["warning"] == "Close to “read my last notes”"


def test_an_input_equally_near_two_commands_runs_neither(tmp_path: Path) -> None:
    """R-018."""
    with running(tmp_path) as client:
        add(client, "open the blue door", "server", "status")
        add(client, "open the glue door", "clock", "time")
        result = say(client, "open the flue door")
        assert say(client, "open the blue door")["action"] == "server.status"  # exact words need no margin
    assert (result["status"], result["action"]) == ("suggestion", None)


# Backup


def names(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


def test_keeping_one_leaves_the_newest(tmp_path: Path) -> None:
    with running(tmp_path):
        data = tmp_path / "data"
        backup.create(data, 1, "20270101-030000")
        made = backup.create(data, 1, "20270102-030000")
        assert names(data / "backups") == [made.name]


def test_a_second_backup_in_the_same_second_replaces_the_first(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        data = tmp_path / "data"
        backup.create(data, 14, "20270101-030000")
        say(client, "note later")
        made = backup.create(data, 14, "20270101-030000")
        assert names(data / "backups") == [made.name]
        with closing(sqlite3.connect(made)) as copy:
            assert copy.execute("SELECT text FROM notes").fetchall() == [("later",)]


def test_a_backup_during_an_unfinished_write_holds_none_of_it(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        data = tmp_path / "data"
        say(client, "note kept")
        with closing(sqlite3.connect(data / "jarvis.db")) as writer:
            writer.execute("INSERT INTO notes (text, created_at) VALUES ('unfinished', 'x')")
            made = backup.create(data, 14, "20270101-030000")
            writer.rollback()
    with closing(sqlite3.connect(made)) as copy:
        assert copy.execute("SELECT text FROM notes").fetchall() == [("kept",)]
        assert copy.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


def test_no_database_leaves_no_file_and_removes_no_old_backup(tmp_path: Path) -> None:
    folder = tmp_path / "backups"
    folder.mkdir()
    (folder / "daily-20260101-030000.db").write_bytes(b"old")
    with pytest.raises(FileNotFoundError):
        backup.create(tmp_path, 1, "20270101-030000")
    assert names(folder) == ["daily-20260101-030000.db"]
    assert not (tmp_path / "jarvis.db").exists()


def test_a_damaged_database_does_not_push_out_the_good_backups(tmp_path: Path) -> None:
    folder = tmp_path / "backups"
    folder.mkdir()
    (folder / "daily-20260101-030000.db").write_bytes(b"old")
    (tmp_path / "jarvis.db").write_bytes(b"not a database, only bytes" * 100)
    with pytest.raises(sqlite3.DatabaseError):
        backup.create(tmp_path, 1, "20270101-030000")
    assert names(folder) == ["daily-20260101-030000.db"]
