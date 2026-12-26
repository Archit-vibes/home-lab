"""A bad skill, skill setting or migration never stops the app (BS-24, BL-32, BL-38, BL-40)."""

from pathlib import Path

import pytest

from core.config import Config
from tests.fakes.app import add_skill, query, running, say, shipped_skills

SIMPLE = 'name: {name}\nactions:\n  go:\n    phrases: ["{phrase}"]\n'
GO = "async def go(ctx):\n    return 'went'\n"
NAMED = 'name: {name}\nactions:\n  go:\n    params: [name]\n    phrases: ["{phrase}"]\n'
GO_NAMED = "async def go(ctx, name):\n    return 'went'\n"


def loaded(client: object) -> set[str]:
    return {info.skill for info in client.app.state.skills.actions()}  # type: ignore[attr-defined]


def personalities(client: object) -> list[str]:
    return [p.id for p in client.app.state.personalities.all()]  # type: ignore[attr-defined]


def test_a_skill_named_core_is_refused(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    skills = shipped_skills(tmp_path)
    manifest = SIMPLE.format(name="core", phrase="go core")
    add_skill(skills, "core", manifest, GO, migration="CREATE TABLE core_things (a);")
    for _ in range(2):
        with running(tmp_path, skills_dir=skills) as client:
            assert "core" not in loaded(client)
            assert client.get("/api/health").status_code == 200
            assert query(client, "SELECT name FROM sqlite_master WHERE name = 'core_things'") == []
    assert "skill_skipped folder=core" in caplog.text


def test_the_same_words_with_another_placeholder_are_a_duplicate(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    add_skill(skills, "zeta", NAMED.format(name="zeta", phrase="note {name}"), GO_NAMED)
    with running(tmp_path, skills_dir=skills) as client:
        assert "zeta" not in loaded(client)
        assert say(client, "note buy milk")["action"] == "notes.add"


def test_a_built_in_phrase_yields_to_a_users_row_of_the_same_shape(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    add_skill(skills, "pantry", NAMED.format(name="pantry", phrase="stock {name}"), GO_NAMED)
    with running(tmp_path, skills_dir=skills) as client:
        assert client.portal is not None
        db = client.app.state.db  # type: ignore[attr-defined]
        edit = "UPDATE commands SET phrase = 'jot {name}', phrase_key = 'jot {name}' WHERE skill = 'pantry'"
        client.portal.call(db.execute, edit)
    add_skill(
        skills,
        "later",
        'name: later\nactions:\n  go:\n    params: [text]\n    phrases: ["jot {text}"]\n',
        "async def go(ctx, text):\n    return 'later'\n",
    )
    with running(tmp_path, skills_dir=skills) as client:
        assert query(client, "SELECT * FROM commands WHERE skill = 'later'") == []
        assert say(client, "jot rice")["action"] == "pantry.go"


@pytest.mark.parametrize("count", [0, -1, "x", None, True, 2.5, 10**30])
def test_a_bad_read_count_is_caught_at_start(tmp_path: Path, caplog: pytest.LogCaptureFixture, count: object) -> None:
    with running(tmp_path, config=Config(skills={"notes": {"read_count": count}})) as client:
        assert "skill_config_bad skill=notes" in caplog.text
        result = say(client, "read my notes")
        assert result["status"] == "error"
        assert "read_count" in result["reply"]
        assert say(client, "what time is it")["status"] == "ok"
        assert client.get("/api/health").status_code == 200


def test_a_good_read_count_is_used(tmp_path: Path) -> None:
    with running(tmp_path, config=Config(skills={"notes": {"read_count": 1}})) as client:
        say(client, "note one")
        say(client, "note two")
        assert say(client, "read my notes")["reply"] == "You have 2 notes. The newest 1 are:\ntwo"


def test_a_config_check_that_raises_marks_only_that_skill(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    handler = GO + "def check_config(config):\n    raise KeyError('x')\n"
    add_skill(skills, "fussy", SIMPLE.format(name="fussy", phrase="fuss now"), handler)
    with running(tmp_path, skills_dir=skills) as client:
        assert say(client, "fuss now")["status"] == "error"
        assert say(client, "note x")["status"] == "ok"


HOOKS = {
    "startup": "@router.on_event('startup')\nasync def boom():\n    raise RuntimeError('boom-marker')\n",
    "shutdown": "@router.on_event('shutdown')\ndef boom():\n    raise RuntimeError('boom-marker')\n",
    "lifespan": (
        "async def boom(app):\n    raise RuntimeError('boom-marker')\n    yield\nrouter = APIRouter(lifespan=boom)\n"
    ),
}


@pytest.mark.parametrize("hook", HOOKS)
def test_a_skill_router_with_a_hook_is_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture, hook: str) -> None:
    skills = shipped_skills(tmp_path)
    routes = "from fastapi import APIRouter\nrouter = APIRouter()\n" + HOOKS[hook]
    add_skill(skills, "hooked", SIMPLE.format(name="hooked", phrase="hook now"), GO, routes=routes)
    with running(tmp_path, skills_dir=skills) as client:
        assert "hooked" not in loaded(client)
        assert say(client, "note x")["status"] == "ok"
    assert "skill_skipped folder=hooked" in caplog.text
    assert "boom-marker" not in caplog.text


@pytest.mark.parametrize("used_before", [False, True])
def test_skills_cannot_take_the_personality_names(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, used_before: bool
) -> None:
    skills = shipped_skills(tmp_path)
    if used_before:
        with running(tmp_path, skills_dir=skills):
            pass
    add_skill(skills, "one", SIMPLE.format(name="one", phrase="Jarvis go"), GO)
    add_skill(skills, "two", SIMPLE.format(name="two", phrase="yuki go"), GO)
    with running(tmp_path, skills_dir=skills) as client:
        assert "one" not in loaded(client)
        assert "jarvis" in personalities(client)
        if used_before:  # both are known by now
            assert personalities(client) == ["jarvis", "yuki"]
            assert "two" not in loaded(client)
        assert say(client, "note x")["status"] == "ok"
    assert "skill_skipped folder=one" in caplog.text


def test_a_users_phrase_cannot_remove_the_default_personality(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert client.portal is not None
        db = client.app.state.db  # type: ignore[attr-defined]
        edit = "UPDATE commands SET phrase = 'jarvis {text}', phrase_key = 'jarvis {text}' WHERE phrase = 'note {text}'"
        client.portal.call(db.execute, edit)
        client.portal.call(
            db.execute,
            "UPDATE commands SET phrase = 'yuki time', phrase_key = 'yuki time' WHERE phrase = 'what time is it'",
        )
    with running(tmp_path) as client:
        assert personalities(client) == ["jarvis", "yuki"]


@pytest.mark.parametrize(
    "script",
    [
        "CREATE TABLE half (a); COMMIT; nonsense;",
        "CREATE TABLE half (a); COMMIT; BEGIN; nonsense;",
        "CREATE TABLE half (a); END; nonsense;",
        "CREATE TABLE half (a); SAVEPOINT s; RELEASE s; nonsense;",
        "CREATE TABLE half (a); ROLLBACK; CREATE TABLE half (a);",
    ],
)
def test_a_migration_cannot_end_its_own_transaction(tmp_path: Path, script: str) -> None:
    skills = shipped_skills(tmp_path)
    add_skill(skills, "half", SIMPLE.format(name="half", phrase="half go"), GO, migration=script)
    with running(tmp_path, skills_dir=skills) as client:
        assert "half" not in loaded(client)
        assert client.get("/api/health").status_code == 503
        assert query(client, "SELECT name FROM sqlite_master WHERE name = 'half'") == []
        assert query(client, "SELECT * FROM schema_migrations WHERE owner = 'half'") == []
        assert say(client, "note x")["status"] == "ok"
