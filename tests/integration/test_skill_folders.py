"""Skills own their tables, and a removed skill folder leaves the rest working (R-007, R-010, R-011)."""

from __future__ import annotations

import re
import shutil
import sqlite3
from contextlib import closing

from core.config import ROOT
from tests.integration.harness import Server

# The columns of docs/design.md, "Data model".
CORE = {
    "commands": {"id", "phrase", "skill", "action", "args", "enabled"},
    "profiles": {"id", "kind", "embedding", "created_at"},
    "sessions": {"id", "device", "created_at", "expires_at"},
    "history": {"id", "heard_text", "action", "result", "created_at"},
    "settings": {"key", "value"},
}
OWNED = {"notes": {"id", "text", "created_at"}, "devices": {"id", "name", "home_assistant_id"}}


def columns(server: Server) -> dict[str, set[str]]:
    names = [name for (name,) in server.rows("SELECT name FROM sqlite_master WHERE type = 'table'")]
    return {name: {row[1] for row in server.rows(f'PRAGMA table_info("{name}")')} for name in names}


def test_a_first_start_with_an_empty_folder_makes_every_table(stopped: Server) -> None:
    """The other tests set a PIN before the first start, which makes the core tables: this one does not."""
    stopped._set_pin = lambda: None  # type: ignore[method-assign]
    stopped.start()
    assert stopped.http.get("/api/health").json()["status"] == "ok"
    assert stopped.http.get("/api/auth/status").json()["methods"] == []
    assert stopped.http.post("/api/auth/pin", json={"pin": "246810"}).status_code == 401  # there is none yet
    assert stopped.http.get("/api/history").status_code == 401
    found = columns(stopped)
    for name, wanted in (CORE | OWNED).items():
        assert found[name] >= wanted, name
    stopped.assert_intact()


def test_core_names_no_table_of_a_skill() -> None:
    sources = [*(ROOT / "core").rglob("*.py"), *(ROOT / "core").rglob("*.sql")]
    assert len(sources) > 40
    statement = re.compile(rf"\b(?:from|into|update|table|join)\s+\"?(?:{'|'.join(OWNED)})\b", re.IGNORECASE)
    assert [path.name for path in sources if statement.search(path.read_text(encoding="utf-8"))] == []


def test_a_removed_skill_folder_leaves_the_rest_working(stopped: Server) -> None:
    stopped.start()
    assert stopped.say("note before")["reply"] == "Noted."
    stopped.stop()
    with closing(sqlite3.connect(stopped.data_dir / "jarvis.db")) as database, database:
        database.execute("INSERT INTO devices (name, name_key, home_assistant_id) VALUES ('lamp', 'lamp', 'light.l')")
    tables = columns(stopped)
    phrases = stopped.rows("SELECT * FROM commands ORDER BY id")
    kept = stopped.skills_dir.with_name("smarthome-away")
    shutil.move(stopped.skills_dir / "smarthome", kept)

    stopped.start()
    assert stopped.http.get("/api/health").json()["status"] == "ok"
    assert stopped.say("read my last note")["reply"] == "Your last note: before"
    for said in ("turn lamp on", "turn lamp off", "is lamp on"):
        result = stopped.say(said)
        assert result["status"] != "ok" and not (result["action"] or "").startswith("smarthome."), result
    listed = stopped.http.get("/api/commands").json()["items"]
    gone = [item for item in listed if item["skill"] == "smarthome"]
    assert len(gone) == 3 and not any(item["available"] for item in gone)
    assert all(item["available"] for item in listed if item["skill"] in ("notes", "clock"))
    assert "smarthome" not in {item["skill"] for item in stopped.http.get("/api/actions").json()["items"]}
    assert stopped.http.get("/api/skills/smarthome/devices").status_code == 404
    stopped.stop()
    assert columns(stopped) == tables
    assert stopped.rows("SELECT name FROM devices") == [("lamp",)]
    assert stopped.rows("SELECT * FROM commands ORDER BY id") == phrases

    shutil.move(kept, stopped.skills_dir / "smarthome")  # back again: as it was
    stopped.start()
    result = stopped.say("turn lamp on")
    assert (result["status"], result["action"]) == ("error", "smarthome.turn_on")
    assert "JARVIS_HA_TOKEN" in result["reply"]
