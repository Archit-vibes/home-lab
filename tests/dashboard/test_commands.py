"""The command editor (R-018 to R-022)."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.fakes.app import add_skill, query, running, say, shipped_skills
from tests.fakes.demo_skill import with_demo


def items(client: TestClient) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = client.get("/api/commands").json()["items"]
    return found


def find(client: TestClient, phrase: str) -> dict[str, Any]:
    return next(item for item in items(client) if item["phrase"] == phrase)


def add(client: TestClient, phrase: str, skill: str = "notes", action: str = "add") -> Any:
    return client.post("/api/commands", json={"phrase": phrase, "skill": skill, "action": action})


def saved(client: TestClient) -> list[str]:
    return [item["text"] for item in client.get("/api/skills/notes/items").json()["items"]]


def test_actions_are_listed(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        found = client.get("/api/actions").json()["items"]
    assert {"skill": "notes", "action": "add", "params": ["text"], "available": True, "reason": None} in found


def test_commands_are_listed(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        item = find(client, "note {text}")
    assert item == {
        "id": item["id"],
        "phrase": "note {text}",
        "skill": "notes",
        "action": "add",
        "enabled": True,
        "builtin": True,
        "available": True,
    }


def test_a_new_phrase_works_at_once_and_after_a_restart(tmp_path: Path) -> None:
    """R-019."""
    with running(tmp_path) as client:
        response = add(client, " jot {text} ")
        assert response.status_code == 200, response.text
        assert response.json()["item"]["phrase"] == "jot {text}"
        assert response.json()["item"]["builtin"] is False
        say(client, "jot abc")
        assert saved(client) == ["abc"]
    with running(tmp_path) as client:
        say(client, "jot def")
        assert saved(client) == ["def", "abc"]


def test_change_turn_off_and_delete_last_over_a_restart(tmp_path: Path) -> None:
    """R-020: a changed built-in stays changed, a deleted one does not come back."""
    with running(tmp_path) as client:
        changed = find(client, "note {text}")["id"]
        off = find(client, "write down {text}")["id"]
        gone = find(client, "read my last note")["id"]
        assert client.patch(f"/api/commands/{changed}", json={"phrase": "scribble {text}"}).status_code == 200
        assert say(client, "note abc")["status"] != "ok"
        assert say(client, "scribble abc")["action"] == "notes.add"
        assert client.patch(f"/api/commands/{off}", json={"enabled": False}).json()["item"]["enabled"] is False
        assert say(client, "write down abc")["action"] is None
        assert client.delete(f"/api/commands/{gone}").json() == {"deleted": True}
        assert say(client, "read my last note")["action"] != "notes.read_latest"
    with running(tmp_path) as client:
        phrases = [item["phrase"] for item in items(client)]
        assert "scribble {text}" in phrases
        assert "note {text}" not in phrases and "read my last note" not in phrases
        assert say(client, "scribble xyz")["action"] == "notes.add"
        assert say(client, "write down xyz")["action"] is None
        assert client.patch(f"/api/commands/{off}", json={"enabled": True}).status_code == 200
        assert say(client, "write down xyz")["action"] == "notes.add"


def test_a_users_phrase_is_removed_for_good(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        command_id = add(client, "jot {text}").json()["item"]["id"]
        assert client.delete(f"/api/commands/{command_id}").status_code == 200
        assert query(client, f"SELECT * FROM commands WHERE id = {command_id}") == []
        assert say(client, "jot abc")["action"] is None


@pytest.mark.parametrize("method", ["patch", "delete"])
def test_a_phrase_that_is_not_there(tmp_path: Path, method: str) -> None:
    with running(tmp_path) as client:
        gone = find(client, "read my last note")["id"]
        client.delete(f"/api/commands/{gone}")
        for command_id in (gone, 99999):
            body = {"enabled": True} if method == "patch" else None
            response = client.request(method, f"/api/commands/{command_id}", json=body)
            assert response.status_code == 404, response.text


def test_a_close_phrase_is_saved_with_a_warning_naming_the_other(tmp_path: Path) -> None:
    """R-021."""
    with running(tmp_path) as client:
        response = add(client, "read my last notes", action="read_latest")
        assert response.status_code == 200, response.text
        assert response.json()["warning"] == "Close to “read my last note”"


def test_an_unlike_phrase_has_no_warning(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert add(client, "remember that {text}").json()["warning"] is None


def test_a_shared_placeholder_does_not_make_phrases_close(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert add(client, "jot {text}").json()["warning"] is None
        assert add(client, "notes {text}").json()["warning"] == "Close to “note {text}”"


def test_a_change_is_not_close_to_the_phrase_it_replaces(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        command_id = add(client, "show me the panel", "server", "status").json()["item"]["id"]
        response = client.patch(f"/api/commands/{command_id}", json={"phrase": "show me the panels"})
        assert response.json()["warning"] is None


@pytest.mark.parametrize(
    "phrase",
    ["note {text}", "  Note, {text}! ", "note {name}", "WRITE DOWN {text}", "what is the date"],
)
def test_a_duplicate_is_refused(tmp_path: Path, phrase: str) -> None:
    """The rule of `core/commands.py`: same words, placeholders in the same places (wave 1 fix1-runtime note)."""
    action = {"what is the date": ("clock", "date")}
    skill, name = action.get(phrase, ("notes", "add"))
    if phrase == "note {name}":
        skill, name = "demo", "switch_on"
    with running(tmp_path, skills_dir=with_demo(tmp_path)) as client:
        before = items(client)
        response = add(client, phrase, skill, name)
        assert (response.status_code, response.json()["error"]["code"]) == (409, "conflict"), response.text
        assert items(client) == before


def test_a_change_into_a_duplicate_is_refused_but_recasing_is_not(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        command_id = find(client, "write down {text}")["id"]
        refused = client.patch(f"/api/commands/{command_id}", json={"phrase": "note {text}", "enabled": False})
        assert refused.status_code == 409
        assert find(client, "write down {text}")["enabled"] is True
        assert client.patch(f"/api/commands/{command_id}", json={"phrase": "Write down {text}"}).status_code == 200


@pytest.mark.parametrize(
    ("phrase", "action"),
    [
        ("", "add"),
        ("   ", "add"),
        ("x" * 195 + " {text}", "add"),
        ("{text}", "add"),
        ("jot {thing}", "add"),
        ("jot", "add"),
        ("jot {text", "add"),
        ("jot {text}", "no_such_action"),
        ("jarvis jot {text}", "add"),
        ("Yuki, jot {text}", "add"),
        ("jot \ud800 {text}", "add"),
    ],
)
def test_an_invalid_phrase_is_refused(tmp_path: Path, phrase: str, action: str) -> None:
    """R-022."""
    with running(tmp_path) as client:
        before = items(client)
        body = f'{{"phrase": {_json(phrase)}, "skill": "notes", "action": "{action}"}}'
        response = client.post("/api/commands", content=body, headers={"Content-Type": "application/json"})
        assert response.status_code == 400, response.text
        assert response.json()["error"]["message"]
        assert items(client) == before


def _json(text: str) -> str:
    return json.dumps(text)


@pytest.mark.parametrize("phrase", ["yes", "No!"])
def test_yes_and_no_are_not_phrases(tmp_path: Path, phrase: str) -> None:
    with running(tmp_path) as client:
        assert add(client, phrase, "clock", "time").status_code == 400


def test_a_change_is_checked_like_a_new_phrase(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        command_id = find(client, "note {text}")["id"]
        for body in ({"phrase": "{text}"}, {"phrase": "jarvis {text}"}, {}, {"enabled": "no"}, {"skill": "clock"}):
            assert client.patch(f"/api/commands/{command_id}", json=body).status_code == 400, body
        assert find(client, "note {text}")["enabled"] is True


def test_two_close_phrases_run_nothing(tmp_path: Path) -> None:
    """R-018: closer than the margin, so only a suggestion."""
    with running(tmp_path) as client:
        add(client, "show status panel", "server", "status")
        add(client, "show status pane", "clock", "time")
        result = say(client, "show status panl")
    assert (result["status"], result["action"]) == ("suggestion", None)
    assert result["suggestion"] in ("show status panel", "show status pane")


def test_phrases_of_a_skill_that_is_gone_show_as_unavailable(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    folder = add_skill(
        skills,
        "lamp",
        'name: lamp\nactions:\n  go:\n    phrases: ["lamp on"]\n',
        "async def go(ctx):\n    return 'x'\n",
    )
    with running(tmp_path, skills_dir=skills):
        pass
    (folder / "skill.yaml").write_text("not: [valid", encoding="utf-8")
    with running(tmp_path, skills_dir=skills) as client:
        item = find(client, "lamp on")
        assert item["available"] is False
        assert client.patch(f"/api/commands/{item['id']}", json={"enabled": False}).status_code == 200
        assert client.patch(f"/api/commands/{item['id']}", json={"phrase": "lamp up"}).status_code == 400
        assert client.delete(f"/api/commands/{item['id']}").status_code == 200


def test_a_write_without_the_pages_origin_is_refused(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        response = client.post(
            "/api/commands",
            json={"phrase": "jot {text}", "skill": "notes", "action": "add"},
            headers={"Origin": "http://evil.example"},
        )
        assert response.status_code == 403
