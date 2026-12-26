"""BL-46: a built-in phrase the user deleted stays deleted when its skill renames an action or a placeholder."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.fakes.app import add_skill, query, running, say, shipped_skills

HANDLER = "async def go(ctx, **kwargs):\n    return 'ran'\n\n\nasync def went(ctx, **kwargs):\n    return 'ran'\n"


def manifest(action: str, placeholder: str, *more: str) -> str:
    phrases = ", ".join(f'"{phrase}"' for phrase in (f"light {{{placeholder}}} up", *more))
    return f"name: lamp\nactions:\n  {action}:\n    params: [{placeholder}]\n    phrases: [{phrases}]\n"


def delete(client: TestClient, phrase: str) -> None:
    items = client.get("/api/commands").json()["items"]
    (command_id,) = [item["id"] for item in items if item["phrase"] == phrase]
    assert client.delete(f"/api/commands/{command_id}").status_code == 200


def lamp_phrases(client: TestClient) -> list[str]:
    items = client.get("/api/commands").json()["items"]
    return sorted(item["phrase"] for item in items if item["skill"] == "lamp")


RENAMES = {
    "placeholder": ("go", "text"),  # the key differs
    "action": ("went", "name"),  # the key is the same
    "both": ("went", "text"),  # the key differs
}


@pytest.mark.parametrize("edited", [False, True])
@pytest.mark.parametrize("rename", RENAMES)
def test_a_deleted_phrase_stays_deleted(tmp_path: Path, rename: str, edited: bool) -> None:
    skills = shipped_skills(tmp_path)
    folder = add_skill(skills, "lamp", manifest("go", "name"), HANDLER)
    with running(tmp_path, skills_dir=skills) as client:
        if edited:  # changed to other words first: the shipped ones are still the ones that were deleted
            (row,) = query(client, "SELECT id FROM commands WHERE skill = 'lamp'")
            assert client.patch(f"/api/commands/{row['id']}", json={"phrase": "shine {name}"}).status_code == 200
        delete(client, "shine {name}" if edited else "light {name} up")
    action, placeholder = RENAMES[rename]
    (folder / "skill.yaml").write_text(manifest(action, placeholder), encoding="utf-8")
    for _ in range(2):  # and on the start after that
        with running(tmp_path, skills_dir=skills) as client:
            assert lamp_phrases(client) == []
            assert say(client, "light hall up")["action"] is None


@pytest.mark.parametrize("rename", RENAMES)
def test_a_new_built_in_is_still_added(tmp_path: Path, rename: str) -> None:
    skills = shipped_skills(tmp_path)
    folder = add_skill(skills, "lamp", manifest("go", "name"), HANDLER)
    with running(tmp_path, skills_dir=skills) as client:
        delete(client, "light {name} up")
    action, placeholder = RENAMES[rename]
    new = f"brighten {{{placeholder}}}"
    (folder / "skill.yaml").write_text(manifest(action, placeholder, new), encoding="utf-8")
    with running(tmp_path, skills_dir=skills) as client:
        assert lamp_phrases(client) == [new]
        assert say(client, "brighten hall")["action"] == f"lamp.{action}"
