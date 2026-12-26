"""Wave 1 fix round 2: BL-41, BL-42, BL-43, BL-44 (D-059), and TF-04 / BL-45 on the server."""

import json
import logging
import shutil
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.types import Message, Receive, Scope, Send

from core import auth
from core.app import create_app
from core.config import ROOT, Config, LimitsConfig
from core.context import SafeLogger
from core.middleware import Checks
from tests.fakes.app import (
    ORIGIN,
    FakeClock,
    add_skill,
    local_client,
    query,
    running,
    say,
    settings_for,
    shipped_skills,
)
from tests.fakes.demo_skill import calls, module, with_demo

GO = "async def go(ctx, **args):\n    return 'Went.'\n"


def manifest(name: str, phrase: str, action: str = "go", params: str = "") -> str:
    return f"name: {name}\nactions:\n  {action}:\n    params: [{params}]\n    phrases: ['{phrase}']\n"


def loaded(client: TestClient) -> set[str]:
    return {info.skill for info in client.app.state.skills.actions()}  # type: ignore[attr-defined]


def personalities(client: TestClient) -> list[str]:
    return [p.id for p in client.app.state.personalities.all()]  # type: ignore[attr-defined]


def execute(client: TestClient, sql: str) -> None:
    assert client.portal is not None
    client.portal.call(client.app.state.db.execute, sql)  # type: ignore[attr-defined]


# BL-41


def lock_settings(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Writing a setting fails as a locked database does; everything else works."""
    db = client.app.state.db  # type: ignore[attr-defined]
    execute = db.execute

    async def failing(sql: str, params: Any = ()) -> Any:
        if "INTO settings" in sql:
            raise sqlite3.OperationalError("database is locked: marker-error")
        return await execute(sql, params)

    monkeypatch.setattr(db, "execute", failing)


def test_a_name_that_cannot_be_saved_does_not_stop_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    with running(tmp_path, skills_dir=with_demo(tmp_path)) as client:
        asked = say(client, "launch rocket")
        lock_settings(client, monkeypatch)
        with caplog.at_level(logging.INFO, "jarvis"):
            answered = say(client, "Yuki yes")
        assert (answered["status"], answered["reply"], answered["personality"]) == ("ok", "Launched.", "yuki")
        assert calls() == [("launch",)]
        assert say(client, "Yuki, note x")["personality"] == "yuki"
        assert asked["status"] == "confirm"
    assert "personality_not_saved personality=yuki error_type=OperationalError" in caplog.text
    assert "marker-" not in caplog.text


# BL-42


def test_a_check_config_that_exits_does_not_stop_the_app(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    handler = GO + "def check_config(config):\n    raise SystemExit(3)\n"
    add_skill(skills, "quits", manifest("quits", "quit now"), handler)
    with running(tmp_path, skills_dir=skills) as client:
        answer = say(client, "quit now")
        assert (answer["status"], answer["reply"]) == (
            "error",
            "quits is not set up: its settings could not be checked.",
        )
        assert say(client, "note x")["status"] == "ok"


# BL-43


def rows(client: TestClient, skill: str = "memo") -> list[tuple[str, str, int]]:
    sql = f"SELECT phrase, action, enabled FROM commands WHERE skill = '{skill}' AND deleted = 0 ORDER BY id"
    return [(row["phrase"], row["action"], row["enabled"]) for row in query(client, sql)]


def rewrite(skills: Path, phrase: str, action: str = "go", params: str = "") -> None:
    folder = skills / "memo"
    (folder / "skill.yaml").write_text(manifest("memo", phrase, action, params), encoding="utf-8")
    body = f"async def {action}(ctx, **args):\n    return 'Went: ' + ' '.join(args.values())\n"
    (folder / "handler.py").write_text(body, encoding="utf-8")


def memo(tmp_path: Path, phrase: str = "remember {text}", params: str = "text") -> Path:
    skills = shipped_skills(tmp_path)
    add_skill(skills, "memo", manifest("memo", phrase, params=params), GO)
    with running(tmp_path, skills_dir=skills):
        pass
    return skills


@pytest.mark.parametrize("was_on", [True, False])
def test_a_changed_placeholder_brings_the_new_phrase(tmp_path: Path, was_on: bool) -> None:
    skills = memo(tmp_path)
    if not was_on:
        with running(tmp_path, skills_dir=skills) as client:
            execute(client, "UPDATE commands SET enabled = 0 WHERE skill = 'memo'")
    rewrite(skills, "remember {event}", params="event")
    for _ in range(2):  # the second start adds nothing
        with running(tmp_path, skills_dir=skills) as client:
            on = int(was_on)
            assert rows(client) == [("remember {text}", "go", on), ("remember {event}", "go", on)]
            assert (say(client, "remember milk")["reply"] == "Went: milk") is was_on


def test_the_old_phrase_still_fits_when_the_skill_is_rolled_back(tmp_path: Path) -> None:
    skills = memo(tmp_path)
    rewrite(skills, "remember {event}", params="event")
    with running(tmp_path, skills_dir=skills):
        pass
    rewrite(skills, "remember {text}", params="text")
    with running(tmp_path, skills_dir=skills) as client:
        assert say(client, "remember milk")["reply"] == "Went: milk"


@pytest.mark.parametrize("was_on", [True, False])
def test_a_renamed_action_takes_over_its_built_in_row(tmp_path: Path, was_on: bool) -> None:
    skills = memo(tmp_path)
    if not was_on:
        with running(tmp_path, skills_dir=skills) as client:
            execute(client, "UPDATE commands SET enabled = 0 WHERE skill = 'memo'")
    rewrite(skills, "remember {text}", action="keep", params="text")
    for _ in range(2):
        with running(tmp_path, skills_dir=skills) as client:
            assert rows(client) == [("remember {text}", "keep", int(was_on))]
            assert (say(client, "remember milk")["reply"] == "Went: milk") is was_on
    rewrite(skills, "remember {text}", action="go", params="text")  # and back again
    with running(tmp_path, skills_dir=skills) as client:
        assert rows(client) == [("remember {text}", "go", int(was_on))]


def test_a_users_own_row_is_never_destroyed(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    skills = memo(tmp_path, "keep in mind {text}")
    with running(tmp_path, skills_dir=skills) as client:
        execute(
            client,
            "INSERT INTO commands (phrase, phrase_key, skill, action) VALUES "
            "('remember {text}', 'remember {text}', 'memo', 'go'), ('jot {text}', 'jot {text}', 'memo', 'go')",
        )
    # The action is renamed: the user's `remember {text}` has the very key the new built-in wants.
    rewrite(skills, "remember {text}", action="keep", params="text")
    with running(tmp_path, skills_dir=skills) as client:
        assert ("remember {text}", "go", 1) in rows(client)
        assert ("jot {text}", "go", 1) in rows(client)
        assert say(client, "note x")["status"] == "ok"
    assert "built_in_phrase_taken skill=memo action=keep" in caplog.text


def test_a_users_stale_row_with_other_placeholders_does_not_block(tmp_path: Path) -> None:
    skills = memo(tmp_path, "keep in mind {text}")
    with running(tmp_path, skills_dir=skills) as client:
        execute(
            client,
            "INSERT INTO commands (phrase, phrase_key, skill, action) VALUES "
            "('remember {text}', 'remember {text}', 'memo', 'go')",
        )
    rewrite(skills, "remember {event}", params="event")
    with running(tmp_path, skills_dir=skills) as client:
        assert ("remember {text}", "go", 1) in rows(client)
        assert say(client, "remember milk")["reply"] == "Went: milk"


def test_a_stale_row_of_another_skill_keeps_its_words(tmp_path: Path) -> None:
    skills = memo(tmp_path)
    rewrite(skills, "keep {event}", params="event")  # memo's `remember {text}` row is left over
    add_skill(skills, "other", manifest("other", "remember {event}", params="event"), GO)
    with running(tmp_path, skills_dir=skills) as client:
        assert rows(client, "other") == []


# BL-44, D-059


@pytest.mark.parametrize("phrase", ["yuki report", "Yuki, report"])
def test_on_a_fresh_database_the_personality_wins(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, phrase: str
) -> None:
    skills = shipped_skills(tmp_path)
    add_skill(skills, "report", manifest("report", phrase), GO)
    with running(tmp_path, skills_dir=skills) as client:
        assert personalities(client) == ["jarvis", "yuki"]
        assert "report" not in loaded(client)
        assert say(client, "note x")["status"] == "ok"
    assert "skill_skipped folder=report personality=yuki code=phrase_starts_with_personality_name" in caplog.text


def test_a_personality_added_after_the_skill_was_seeded_wins(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    add_skill(skills, "report", manifest("report", "friday report"), GO)
    with running(tmp_path, skills_dir=skills) as client:
        assert say(client, "friday report")["reply"] == "Went."
    directory = tmp_path / "personalities"
    shutil.copytree(ROOT / "personalities", directory)
    shutil.copytree(directory / "yuki", directory / "friday")
    sheet = directory / "friday" / "personality.yaml"
    sheet.write_text(sheet.read_text(encoding="utf-8").replace("name: Yuki", "name: Friday"), encoding="utf-8")
    for _ in range(2):
        with running(tmp_path, skills_dir=skills, personalities_dir=directory) as client:
            assert personalities(client) == ["friday", "jarvis", "yuki"]
            assert "report" not in loaded(client)
            assert say(client, "Friday, note x")["personality"] == "friday"


def test_a_mishearing_of_two_words_counts(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    add_skill(skills, "report", manifest("report", "fry day report"), GO)
    add_skill(skills, "cook", manifest("cook", "fry eggs"), GO)
    directory = tmp_path / "personalities"
    shutil.copytree(ROOT / "personalities", directory)
    sheet = directory / "yuki" / "personality.yaml"
    sheet.write_text(sheet.read_text(encoding="utf-8") + "\nalso_heard_as: [fry day]\n", encoding="utf-8")
    with running(tmp_path, skills_dir=skills, personalities_dir=directory) as client:
        assert "report" not in loaded(client)
        assert "cook" in loaded(client)


@pytest.mark.parametrize(("changes", "name"), [("name: Note", "Note"), ("name: Yuki\nalso_heard_as: [write]", "write")])
def test_a_newcomer_named_like_a_skills_first_word_wins(tmp_path: Path, changes: str, name: str) -> None:
    with running(tmp_path):
        pass
    directory = tmp_path / "personalities"
    shutil.copytree(ROOT / "personalities", directory)
    sheet = directory / "yuki" / "personality.yaml"
    sheet.write_text(sheet.read_text(encoding="utf-8").replace("name: Yuki", changes), encoding="utf-8")
    with running(tmp_path, personalities_dir=directory) as client:
        assert personalities(client) == ["jarvis", "yuki"]
        assert "notes" not in loaded(client)
        assert say(client, name)["personality"] == "yuki"


def test_a_users_own_phrase_still_refuses_a_new_personality(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        execute(
            client,
            "INSERT INTO commands (phrase, phrase_key, skill, action) VALUES "
            "('friday notes', 'friday notes', 'notes', 'read_recent')",
        )
    directory = tmp_path / "personalities"
    shutil.copytree(ROOT / "personalities", directory)
    shutil.copytree(directory / "yuki", directory / "friday")
    sheet = directory / "friday" / "personality.yaml"
    sheet.write_text(sheet.read_text(encoding="utf-8").replace("name: Yuki", "name: Friday"), encoding="utf-8")
    with running(tmp_path, personalities_dir=directory) as client:
        assert personalities(client) == ["jarvis", "yuki"]


# TF-04 and BL-45: what the server refuses still cancels


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    limits = LimitsConfig(text_chars=50, clip_bytes=10, pending_commands=2)
    app = create_app(
        settings_for(tmp_path, config=Config(limits=limits), skills_dir=with_demo(tmp_path)), clock=FakeClock()
    )
    with local_client(app, raise_server_exceptions=False) as running_client:
        yield running_client


def connect(client: TestClient) -> Any:
    return client.websocket_connect("/api/ws", headers={"Origin": "http://127.0.0.1:8000", "Host": "127.0.0.1:8000"})


def ask(socket: Any, message: dict[str, Any] | str) -> dict[str, Any]:
    socket.send_text(message if isinstance(message, str) else json.dumps(message))
    answer: dict[str, Any] = socket.receive_json()
    return answer


def question(socket: Any) -> str:
    asked = ask(socket, {"type": "text", "id": "q", "text": "launch rocket"})
    assert asked["status"] == "confirm"
    return str(asked["confirm"]["id"])


def still_pending(socket: Any, confirm_id: str) -> bool:
    answer = ask(socket, {"type": "confirm", "id": "a", "confirm_id": confirm_id, "answer": "no"})
    return answer.get("status") == "cancelled"


REFUSED = {
    "too long": {"type": "text", "id": "c", "text": "x" * 51},
    "not readable": r'{"type": "text", "id": "c", "text": "a \ud800"}',
    "not a string": {"type": "text", "id": "c", "text": 5},
    "no id": {"type": "text", "text": "hello"},
    "huge": "x" * 3000,
    "bad tap": {"type": "confirm", "id": "c", "confirm_id": "x", "answer": "maybe"},
}


@pytest.mark.parametrize("message", REFUSED.values(), ids=REFUSED)
def test_a_refused_text_or_tap_drops_the_question(client: TestClient, message: dict[str, Any] | str) -> None:
    with connect(client) as socket:
        confirm_id = question(socket)
        assert ask(socket, message)["type"] == "error"
        assert not still_pending(socket, confirm_id)
    assert calls() == []


@pytest.mark.parametrize(
    "message",
    [
        {"type": "ping"},
        {"type": "clip.start", "id": "c", "mime": "video/mp4", "source": "phone"},
        {"type": "clip.end", "id": "c"},
        {"type": "nonsense", "id": "c"},
        {"type": "confirm", "id": "c", "confirm_id": "unknown", "answer": "yes"},
    ],
    ids=["ping", "refused clip", "no such clip", "unknown type", "unknown question"],
)
def test_what_is_no_refused_input_keeps_the_question(client: TestClient, message: dict[str, Any]) -> None:
    with connect(client) as socket:
        confirm_id = question(socket)
        ask(socket, message)
        assert still_pending(socket, confirm_id)


@pytest.mark.parametrize("kind", ["text", "confirm"])
def test_an_input_refused_as_busy_drops_the_question(client: TestClient, kind: str) -> None:
    refused = {
        "text": {"type": "text", "id": "c", "text": "note x"},
        "confirm": {"type": "confirm", "id": "c", "confirm_id": "x", "answer": "yes"},
    }[kind]
    with connect(client) as socket:
        confirm_id = question(socket)
        client.app.state.ws_usage.commands = 2  # type: ignore[attr-defined]
        assert ask(socket, refused)["message"] == "Jarvis is busy. Try again."
        client.app.state.ws_usage.commands = 0  # type: ignore[attr-defined]
        assert not still_pending(socket, confirm_id)


@pytest.mark.parametrize("refused", ["x" * 51, "a \ud800"], ids=["too long", "not readable"])
def test_a_refusal_voids_a_question_not_asked_yet(client: TestClient, refused: str) -> None:
    with connect(client) as socket:
        socket.send_json({"type": "text", "id": "slow", "text": "ponder slowly"})
        socket.send_text(json.dumps({"type": "text", "id": "c", "text": refused}))  # at once, behind the slow one
        assert socket.receive_json()["type"] == "error"
        assert client.portal is not None
        client.portal.call(module().answer_now.set)
        late = socket.receive_json()
    assert (late["id"], late["status"], late["confirm"]) == ("slow", "cancelled", None)
    assert calls() == []


@pytest.mark.parametrize(
    ("path", "body", "status"),
    [
        ("/api/command", json.dumps({"text": "x" * 51}), 413),
        ("/api/command", r'{"text": "a \ud800"}', 400),
        ("/api/command", "not json", 400),
        ("/api/command", json.dumps({"text": "x" * 70_000}), 413),
        ("/api/confirm", json.dumps({"id": "x", "answer": "maybe"}), 400),
    ],
    ids=["too long", "not readable", "not json", "body too large", "bad tap"],
)
def test_a_refused_request_drops_the_question(client: TestClient, path: str, body: str, status: int) -> None:
    asked = say(client, "launch rocket")
    response = client.post(path, content=body, headers={"Content-Type": "application/json"})
    assert response.status_code == status
    assert say(client, "yes")["reply"] == "There is nothing to confirm."
    assert asked["status"] == "confirm" and calls() == []


async def test_a_request_refused_for_room_drops_the_question(tmp_path: Path) -> None:
    refused: list[auth.Session] = []

    async def refuse(session: auth.Session) -> None:
        refused.append(session)

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        raise AssertionError("not reached")

    checks = Checks(app, settings_for(tmp_path), SafeLogger())
    checks._held = checks._settings.config.limits.open_body_bytes  # others hold all the room
    sent: list[Message] = []

    async def send(message: Message) -> None:
        assert refused  # dropped before the refusal goes out
        sent.append(message)

    async def receive() -> Message:
        raise AssertionError("the body is not read")

    state = SimpleNamespace(ready=True, pipeline=SimpleNamespace(refuse=refuse))
    headers = [(b"host", b"127.0.0.1"), (b"origin", ORIGIN.encode()), (b"content-length", b"10")]
    scope: Scope = {"type": "http", "method": "POST", "path": "/api/command", "headers": headers}
    scope.update(client=("127.0.0.1", 5), app=SimpleNamespace(state=state))
    await checks(scope, receive, send)
    assert sent[0]["status"] == 503
    assert len(refused) == 1


def test_a_tap_on_an_unknown_question_keeps_the_real_one(client: TestClient) -> None:
    asked = say(client, "launch rocket")
    assert client.post("/api/confirm", json={"id": "other", "answer": "no"}).status_code == 404
    assert say(client, "yes")["reply"] == "Launched."
    assert asked["status"] == "confirm"


def test_only_the_session_that_was_refused_loses_its_question(client: TestClient) -> None:
    say(client, "launch rocket")
    pipeline = client.app.state.pipeline  # type: ignore[attr-defined]
    assert client.portal is not None
    client.portal.call(pipeline.refuse, auth.Session("someone-else", None))
    assert say(client, "yes")["reply"] == "Launched."
