"""More broken skill folders: each is skipped alone and the rest still work (contracts section 4)."""

from pathlib import Path

import pytest

from tests.fakes.app import add_skill, running, say, shipped_skills

GO = "async def go(ctx):\n    return 'went'\n"


def manifest(name: str, phrase: str, extra: str = "") -> str:
    return f'name: {name}\nactions:\n  go:\n    phrases: ["{phrase}"]\n{extra}'


BROKEN: dict[str, tuple[str, str, dict[str, str]]] = {
    "empty_yaml": ("", GO, {}),
    "list_yaml": ("- a\n- b\n", GO, {}),
    "unknown_key": (manifest("unknown_key", "a one", "colour: red\n"), GO, {}),
    "no_phrases": ("name: no_phrases\nactions:\n  go: {phrases: []}\n", GO, {}),
    "bad_action": ('name: bad_action\nactions:\n  Go-Now:\n    phrases: ["b two"]\n', GO, {}),
    "syntax": (manifest("syntax", "c three"), "async def go(ctx)\n", {}),
    "sync_fixed": (manifest("sync_fixed", "d four"), GO + "def fixed_lines(ctx):\n    return []\n", {}),
    "sync_confirm": (
        manifest("sync_confirm", "e five", "    confirm: true\n"),
        GO + "def confirm_go(ctx):\n    return 'ok?'\n",
        {},
    ),
    "no_event": (manifest("no_event", "f six", "events: [{name: tick, every_seconds: 5}]\n"), GO, {}),
    "two_schedules": (
        manifest("two_schedules", "g seven", "events: [{name: go, every_seconds: 5, cron: '0 8 * * *'}]\n"),
        GO,
        {},
    ),
    "no_schedule": (manifest("no_schedule", "h eight", "events: [{name: go}]\n"), GO, {}),
    "zero_seconds": (manifest("zero_seconds", "i nine", "events: [{name: go, every_seconds: 0}]\n"), GO, {}),
    "bad_cron": (manifest("bad_cron", "j ten", "events: [{name: go, cron: '99 * * * *'}]\n"), GO, {}),
    "not_router": (manifest("not_router", "k eleven"), GO, {"routes": "router = 5\n"}),
    "same_twice": (
        'name: same_twice\nactions:\n  go:\n    phrases: ["l twelve", "L, twelve!"]\n',
        GO,
        {},
    ),
    "Capital": (manifest("Capital", "m thirteen"), GO, {}),
}


@pytest.mark.parametrize("name", BROKEN)
def test_one_broken_folder_is_skipped_and_named(tmp_path: Path, caplog: pytest.LogCaptureFixture, name: str) -> None:
    skills = shipped_skills(tmp_path)
    text, handler, files = BROKEN[name]
    add_skill(skills, name, text, handler, **files)
    with running(tmp_path, skills_dir=skills) as client:
        assert client.get("/api/health").status_code == 200
        assert say(client, "note fine")["status"] == "ok"
        assert {info.skill for info in client.app.state.skills.actions()} == {"clock", "notes"}  # type: ignore[attr-defined]
    assert f"skill_skipped folder={name}" in caplog.text


def test_a_manifest_that_is_not_utf8_or_is_missing(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    skills = shipped_skills(tmp_path)
    add_skill(skills, "binary", "x", GO)
    (skills / "binary" / "skill.yaml").write_bytes(b"\xff\xfe\x00\x81")
    (skills / "nothing").mkdir()
    (skills / "stray.txt").write_text("not a skill", encoding="utf-8")
    with running(tmp_path, skills_dir=skills) as client:
        assert say(client, "note fine")["status"] == "ok"
    assert "skill_skipped folder=binary" in caplog.text
    assert "skill_skipped folder=nothing" in caplog.text
    assert "stray" not in caplog.text


def test_hidden_and_underscore_folders_are_left_alone(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    skills = shipped_skills(tmp_path)
    for name in (".cache", "_draft"):
        add_skill(skills, name, "name: [", "raise RuntimeError\n")
    with running(tmp_path, skills_dir=skills) as client:
        assert client.get("/api/health").status_code == 200
    assert "skill_skipped" not in caplog.text


def test_no_skills_at_all_still_starts(tmp_path: Path) -> None:
    skills = tmp_path / "none"
    skills.mkdir()
    with running(tmp_path, skills_dir=skills) as client:
        assert client.get("/api/health").status_code == 200
        assert say(client, "note x")["status"] == "unknown"
