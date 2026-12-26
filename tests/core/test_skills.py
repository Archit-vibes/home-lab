"""Loading skills: a new one needs no core change, a broken one harms nothing (R-005, R-008)."""

import sqlite3
import time
from pathlib import Path

import pytest

from core.config import Config
from core.db.migrate import MigrationError, connect, migrate
from tests.fakes.app import add_skill, history, query, running, say, shipped_skills

PANTRY = """
name: pantry
actions:
  put:
    params: [name]
    phrases: ["stock {name}"]
"""
PANTRY_HANDLER = """
async def put(ctx, name):
    await ctx.db.execute("INSERT INTO pantry (item) VALUES (?)", (name,))
    return f"Stocked {name} in the pantry."
"""
PANTRY_ROUTES = """
from fastapi import APIRouter, Depends
from core.skills.api import SkillError, skill_context

router = APIRouter()


@router.get("/items")
async def items(ctx=Depends(skill_context)):
    rows = await ctx.db.fetch_all("SELECT item FROM pantry")
    return {"items": [row["item"] for row in rows]}


@router.get("/refuse")
async def refuse():
    raise SkillError("No.")
"""
SIMPLE = 'name: {name}\nactions:\n  go:\n    phrases: ["{phrase}"]\n'
GO = "async def go(ctx):\n    return 'went'\n"


def simple(skills: Path, name: str, phrase: str, handler: str = GO, **files: str) -> None:
    add_skill(skills, name, SIMPLE.format(name=name, phrase=phrase), handler, **files)


def test_a_new_skill_with_its_own_table_needs_no_core_change(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    add_skill(
        skills,
        "pantry",
        PANTRY,
        PANTRY_HANDLER,
        routes=PANTRY_ROUTES,
        migration="CREATE TABLE pantry (item TEXT NOT NULL);",
    )
    with running(tmp_path, skills_dir=skills) as client:
        assert say(client, "stock Rice")["reply"] == "Stocked Rice in the pantry."
        assert client.get("/api/skills/pantry/items").json() == {"items": ["Rice"]}
        response = client.get("/api/skills/pantry/refuse")
        assert (response.status_code, response.json()["error"]) == (400, {"code": "bad_request", "message": "No."})
    with running(tmp_path, skills_dir=skills) as client:  # a restart migrates and seeds nothing twice
        assert client.get("/api/skills/pantry/items").json() == {"items": ["Rice"]}
        assert len(query(client, "SELECT * FROM commands WHERE skill = 'pantry'")) == 1
        assert query(client, "SELECT version FROM schema_migrations WHERE owner = 'pantry'") == [{"version": 1}]


BROKEN = {
    "badyaml": ("name: [", GO, {}),
    "nofunction": (SIMPLE.format(name="nofunction", phrase="one go"), "x = 1\n", {}),
    "nothandler": (SIMPLE.format(name="nothandler", phrase="two go"), "def go(ctx):\n    return ''\n", {}),
    "raises": (SIMPLE.format(name="raises", phrase="three go"), "raise RuntimeError('boom-marker')\n", {}),
    "exits": (SIMPLE.format(name="exits", phrase="four go"), "raise SystemExit(3)\n", {}),
    "badname": (SIMPLE.format(name="other", phrase="five go"), GO, {}),
    "badphrase": (SIMPLE.format(name="badphrase", phrase="six {word}"), GO, {}),
    "repeat": (SIMPLE.format(name="repeat", phrase="Read my notes!"), GO, {}),  # sorts after notes
    "badsql": (SIMPLE.format(name="badsql", phrase="seven go"), GO, {"migration": "CREATE TABLE t(a); nonsense;"}),
    "badroutes": (SIMPLE.format(name="badroutes", phrase="eight go"), GO, {"routes": "import no_such_module_x\n"}),
    "twinevents": (
        SIMPLE.format(name="twinevents", phrase="ten go")
        + "events:\n  - {name: go, every_seconds: 9}\n  - {name: go, every_seconds: 9}\n",
        GO,
        {},
    ),
    "badcron": (
        SIMPLE.format(name="badcron", phrase="nine go") + "events:\n  - {name: go, cron: 'often'}\n",
        GO,
        {},
    ),
}


def test_broken_folders_are_skipped_by_name_and_the_rest_work(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    skills = shipped_skills(tmp_path)
    for name, (manifest, handler, files) in BROKEN.items():
        add_skill(skills, name, manifest, handler, **files)
    (skills / "empty").mkdir()
    with running(tmp_path, skills_dir=skills) as client:
        assert client.get("/api/health").status_code == 503  # one of them is a failed migration
        assert say(client, "note still works")["status"] == "ok"
        assert {info.skill for info in client.app.state.skills.actions()} == {"clock", "notes"}  # type: ignore[attr-defined]
        assert query(client, "SELECT name FROM sqlite_master WHERE name = 't'") == []  # rolled back
    for name in [*BROKEN, "empty"]:
        assert f"skill_skipped folder={name}" in caplog.text
    assert "boom-marker" not in caplog.text


def test_a_new_folder_cannot_take_an_installed_skills_phrase(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    with running(tmp_path, skills_dir=skills):
        pass
    simple(skills, "aaa", "read my notes")  # sorts before notes
    with running(tmp_path, skills_dir=skills) as client:
        assert say(client, "read my notes")["action"] == "notes.read_recent"


def test_a_removed_skill_keeps_its_rows_and_runs_nothing(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    simple(skills, "temp", "do the thing", migration="CREATE TABLE temp_things (a);")
    with running(tmp_path, skills_dir=skills) as client:
        assert say(client, "do the thing")["reply"] == "went"
    (skills / "temp" / "handler.py").unlink()
    with running(tmp_path, skills_dir=skills) as client:
        assert say(client, "do the thing")["status"] == "unknown"
        assert len(query(client, "SELECT * FROM commands WHERE skill = 'temp'")) == 1
        assert query(client, "SELECT * FROM temp_things") == []


def test_edited_and_deleted_built_ins_stay_that_way(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert client.portal is not None
        db = client.app.state.db  # type: ignore[attr-defined]
        edit = "UPDATE commands SET phrase = 'jot {text}', phrase_key = 'jot {text}' WHERE phrase = 'note {text}'"
        client.portal.call(db.execute, edit)
        client.portal.call(db.execute, "UPDATE commands SET deleted = 1 WHERE phrase = 'read my notes'")
    with running(tmp_path) as client:
        assert say(client, "jot abc")["action"] == "notes.add"
        assert say(client, "note abc")["status"] != "ok"
        assert say(client, "read my notes")["status"] != "ok"


def test_a_migration_newer_than_the_skill_skips_it(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert client.portal is not None
        db = client.app.state.db  # type: ignore[attr-defined]
        client.portal.call(db.execute, "INSERT INTO schema_migrations VALUES ('notes', 2, 'later')")
    with running(tmp_path) as client:
        assert client.get("/api/health").status_code == 503  # so that a deploy rolls back
        assert say(client, "note x")["status"] == "unknown"
        assert say(client, "what time is it")["status"] == "ok"


def test_migrations_run_in_number_order_and_only_once(tmp_path: Path) -> None:
    folder = tmp_path / "migrations"
    folder.mkdir()
    (folder / "0002_more.sql").write_text("INSERT INTO t VALUES ('a;b');", encoding="utf-8")
    (folder / "0001_start.sql").write_text("-- a comment; with a semicolon\nCREATE TABLE t (a);\n", encoding="utf-8")
    connection = connect(tmp_path / "x.db")
    migrate(connection, "x", folder)
    migrate(connection, "x", folder)
    assert connection.execute("SELECT a FROM t").fetchall() == [("a;b",)]
    (folder / "3_short.sql").write_text("", encoding="utf-8")
    with pytest.raises(MigrationError):
        migrate(connection, "x", folder)
    connection.close()


def test_a_missing_requirement_says_so(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    requires = "requires: {env: [JARVIS_HA_TOKEN], config: [url]}\n"
    add_skill(skills, "needy", SIMPLE.format(name="needy", phrase="need it") + requires, GO)
    with running(tmp_path, skills_dir=skills, env={}) as client:
        result = say(client, "need it")
        assert result["status"] == "error"
        assert result["reply"] == "needy is not set up yet: JARVIS_HA_TOKEN, url missing."
        info = next(i for i in client.app.state.skills.actions() if i.skill == "needy")  # type: ignore[attr-defined]
        assert (info.available, info.reason) == (False, result["reply"])
    config = Config(skills={"needy": {"url": "http://x"}})
    with running(tmp_path, skills_dir=skills, env={"JARVIS_HA_TOKEN": "t"}, config=config) as client:
        assert say(client, "need it")["reply"] == "went"


def test_a_handler_error_is_reported_and_the_next_command_works(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    simple(skills, "bad", "break it", "async def go(ctx):\n    raise KeyError('secret-marker')\n")
    simple(skills, "odd", "odd one", "async def go(ctx):\n    return 5\n")
    with running(tmp_path, skills_dir=skills) as client:
        result = say(client, "break it")
        assert (result["status"], result["reply"]) == ("error", "Something went wrong with the bad skill.")
        assert say(client, "odd one")["status"] == "error"
        assert say(client, "what time is it")["status"] == "ok"
        assert history(client)[2]["status"] == "error"


EVENTS = """
name: ticker
events:
  - {name: tick, every_seconds: 1}
  - {name: fail, every_seconds: 1}
  - {name: quiet, every_seconds: 1}
  - {name: morning, cron: "0 8 * * *"}
"""
EVENTS_HANDLER = """
async def tick(ctx):
    return "tick"


async def fail(ctx):
    raise RuntimeError("event-marker")


async def quiet(ctx):
    return None


async def morning(ctx):
    return None
"""


def test_events_run_by_themselves_and_go_to_history(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    skills = shipped_skills(tmp_path)
    add_skill(skills, "ticker", EVENTS, EVENTS_HANDLER)
    with running(tmp_path, skills_dir=skills) as client:
        deadline = time.monotonic() + 10
        while len({row["action"] for row in history(client)}) < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        rows = {(r["action"], r["result"], r["status"], r["source"], r["heard_text"]) for r in history(client)}
        assert rows == {
            ("ticker.tick", "tick", "ok", "event", None),
            ("ticker.fail", "Something went wrong with the ticker skill.", "error", "event", None),
        }
        assert client.get("/api/health").status_code == 200
    assert "event-marker" not in caplog.text


def test_a_skill_that_fails_to_import_leaves_health_green(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    simple(skills, "raises", "three go", "raise RuntimeError\n")
    with running(tmp_path, skills_dir=skills) as client:
        assert client.get("/api/health").status_code == 200


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE TABLE a (x);\nCREATE TRIGGER t AFTER INSERT ON a BEGIN SELECT 1;\n",  # no END
        "CREATE TABLE a (x);\nCREATE TABLE b (y",
        "CREATE TABLE a (x);\nnonsense;",
    ],
)
def test_a_migration_that_fails_part_way_leaves_nothing(tmp_path: Path, sql: str) -> None:
    folder = tmp_path / "migrations"
    folder.mkdir()
    (folder / "0001_start.sql").write_text(sql, encoding="utf-8")
    connection = connect(tmp_path / "x.db")
    with pytest.raises(sqlite3.Error):
        migrate(connection, "x", folder)
    assert connection.execute("SELECT name FROM sqlite_master WHERE name IN ('a', 'b', 't')").fetchall() == []
    assert connection.execute("SELECT * FROM schema_migrations").fetchall() == []
    connection.close()


def test_the_users_phrase_wins_over_a_later_built_in(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    skills = shipped_skills(tmp_path)
    with running(tmp_path, skills_dir=skills) as client:
        assert client.portal is not None
        db = client.app.state.db  # type: ignore[attr-defined]
        insert = "INSERT INTO commands (phrase, phrase_key, skill, action) VALUES ('lights', 'lights', 'clock', 'time')"
        client.portal.call(db.execute, insert)
    simple(skills, "lamp", "lights")
    with running(tmp_path, skills_dir=skills) as client:
        assert say(client, "lights")["action"] == "clock.time"
        assert len(query(client, "SELECT * FROM commands WHERE phrase_key = 'lights'")) == 1
    assert "built_in_phrase_taken skill=lamp action=go" in caplog.text


PRIVATE_EVENTS = """
name: diary
events:
  - {name: digest, every_seconds: 1, private: true}
  - {name: broken, every_seconds: 1, private: true}
  - {name: summed, every_seconds: 1, private: true}
"""
PRIVATE_HANDLER = """
from core.skills.api import Reply, SkillError


async def digest(ctx):
    return "marker-digest"


async def broken(ctx):
    raise SkillError("marker-broken")


async def summed(ctx):
    return Reply("marker-summed", summary="3 entries")
"""


def test_private_events_store_no_words(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    add_skill(skills, "diary", PRIVATE_EVENTS, PRIVATE_HANDLER)
    with running(tmp_path, skills_dir=skills) as client:
        deadline = time.monotonic() + 10
        while len({row["action"] for row in history(client)}) < 3 and time.monotonic() < deadline:
            time.sleep(0.05)
        rows = {(r["action"], r["result"], r["status"], r["heard_text"]) for r in history(client)}
    assert rows == {
        ("diary.digest", "(private)", "ok", None),
        ("diary.broken", "(private)", "error", None),
        ("diary.summed", "3 entries", "ok", None),
    }
