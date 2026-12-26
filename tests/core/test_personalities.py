"""Names that are too alike, and broken folders (contracts section 10)."""

import shutil
from pathlib import Path

import pytest
import yaml

from core.config import ROOT, Config, PersonalitiesConfig
from core.personalities.loader import MAX_AVATAR_BYTES, too_alike
from tests.fakes.app import running, say


def folder_with(tmp_path: Path) -> Path:
    target = tmp_path / "personalities"
    shutil.copytree(ROOT / "personalities", target)
    return target


def add(directory: Path, folder: str, **changes: object) -> Path:
    shutil.copytree(directory / "jarvis", directory / folder)
    path = directory / folder / "personality.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) | changes
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return directory / folder


def names(client: object) -> list[str]:
    return [p.name for p in client.app.state.personalities.all()]  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("first", "second", "refused"),
    [
        ("Jarvis", "Jervis", True),
        ("Yuki", "Yuuki", True),
        ("Yuki", "Yookey", True),
        ("Jarvis", "Friday", False),
        ("Jarvis", "Yuki", False),
    ],
)
def test_name_pairs(first: str, second: str, refused: bool) -> None:
    assert too_alike(first, second, 75) is refused
    assert too_alike(second, first, 75) is refused


@pytest.mark.parametrize(
    ("changes", "clashes_with"),
    [
        ({"name": "Jervis"}, "jarvis"),
        ({"name": "Yuuki"}, "yuki"),
        ({"name": "Yookey"}, "yuki"),
        ({"name": "Friday", "also_heard_as": ["jarvis"]}, "jarvis"),
        ({"name": "Friday", "also_heard_as": ["you key"]}, "yuki"),
        ({"name": "Friday", "also_heard_as": ["yes"]}, None),
        ({"name": "No"}, None),
    ],
)
def test_the_newcomer_is_refused_and_named(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, changes: dict[str, object], clashes_with: str | None
) -> None:
    directory = folder_with(tmp_path)
    add(directory, "zeta", **changes)
    with running(tmp_path, personalities_dir=directory) as client:
        assert names(client) == ["Jarvis", "Yuki"]
    if clashes_with:
        assert f"personality_name_too_alike folder=zeta personality={clashes_with}" in caplog.text
    else:
        assert "personality_name_is_a_command_word folder=zeta" in caplog.text


@pytest.mark.parametrize("changes", [{"name": "Note"}, {"name": "Friday", "also_heard_as": ["write"]}])
def test_a_newcomer_named_like_a_stored_command_word_is_refused(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, changes: dict[str, object]
) -> None:
    """R-062, on an established install: an earlier start stored the notes phrases."""
    directory = folder_with(tmp_path)
    with running(tmp_path, personalities_dir=directory):
        pass
    add(directory, "zeta", **changes)
    for _ in range(2):
        with running(tmp_path, personalities_dir=directory) as client:
            assert names(client) == ["Jarvis", "Yuki"]
            assert say(client, "note x")["status"] == "ok"
            assert say(client, "write down y")["status"] == "ok"
    assert "personality_name_is_a_command_word folder=zeta" in caplog.text


@pytest.mark.parametrize(
    ("changes", "called"), [({"name": "Note"}, "Note"), ({"name": "Friday", "also_heard_as": ["write"]}, "write")]
)
def test_on_a_fresh_database_the_newcomer_wins_over_the_skill(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, changes: dict[str, object], called: str
) -> None:
    """D-059: nothing is stored yet, so the notes skill gives way."""
    directory = folder_with(tmp_path)
    add(directory, "zeta", **changes)
    for _ in range(2):  # by the second start the newcomer is known
        with running(tmp_path, personalities_dir=directory) as client:
            assert len(names(client)) == 3
            assert say(client, called)["personality"] == "zeta"
            assert say(client, "Jarvis, read my last note")["status"] != "ok"
    assert "skill_skipped folder=notes personality=zeta code=phrase_starts_with_personality_name" in caplog.text


def test_a_new_personality_brings_its_wake_name(tmp_path: Path) -> None:
    directory = folder_with(tmp_path)
    add(directory, "friday", name="Friday", also_heard_as=["fry day"])
    with running(tmp_path, personalities_dir=directory) as client:
        assert say(client, "Friday, what time is it")["personality"] == "friday"
        say(client, "Yuki")
        assert say(client, "fry day, note x")["personality"] == "friday"


def test_those_already_known_win(tmp_path: Path) -> None:
    directory = folder_with(tmp_path)
    with running(tmp_path, personalities_dir=directory):
        pass
    add(directory, "aaa", name="Jervis")  # sorts before jarvis
    with running(tmp_path, personalities_dir=directory) as client:
        assert names(client) == ["Jarvis", "Yuki"]


def test_renaming_renames_the_wake_name(tmp_path: Path) -> None:
    directory = folder_with(tmp_path)
    path = directory / "yuki" / "personality.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("name: Yuki", "name: Mira"), encoding="utf-8")
    with running(tmp_path, personalities_dir=directory) as client:
        assert say(client, "Mira")["personality"] == "yuki"
        say(client, "Jarvis")
        assert say(client, "Yuki, note x")["personality"] == "jarvis"


def test_broken_folders_are_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    directory = folder_with(tmp_path)
    (add(directory, "badyaml", name="Alpha") / "personality.yaml").write_text("name: [", encoding="utf-8")
    add(directory, "nokey", name="Bravo", greetings=[])
    add(directory, "extra", name="Charlie", surprise=1)
    add(directory, "engine", name="Delta", voice_engine="other")
    add(directory, "outside", name="Echo", replies={"x": ["file: ../jarvis/monologue-1.txt"]})
    add(directory, "missing", name="Foxtrot", avatar="none.png")
    (add(directory, "big", name="Golf") / "avatar.png").write_bytes(b"x" * MAX_AVATAR_BYTES)
    add(directory, "blank", name="!!")
    with running(tmp_path, personalities_dir=directory) as client:
        assert names(client) == ["Jarvis", "Yuki"]
    for folder in ("badyaml", "nokey", "extra", "engine", "outside", "missing", "big", "blank"):
        assert f"personality_skipped folder={folder}" in caplog.text


def test_replies_read_their_files(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        jarvis = client.app.state.personalities.get("jarvis")  # type: ignore[attr-defined]
        assert jarvis.replies["tell me a monologue"][0].startswith("I keep your notes")


def test_a_gone_active_personality_falls_back(tmp_path: Path) -> None:
    directory = folder_with(tmp_path)
    with running(tmp_path, personalities_dir=directory) as client:
        say(client, "Yuki")
    shutil.rmtree(directory / "yuki")
    with running(tmp_path, personalities_dir=directory) as client:
        assert say(client, "note x")["personality"] == "jarvis"
    config = Config(personalities=PersonalitiesConfig(default="nobody"))
    with running(tmp_path, personalities_dir=directory, config=config) as client:
        assert say(client, "note x")["personality"] == "jarvis"


def test_no_personality_at_all_stops_the_start(tmp_path: Path) -> None:
    (tmp_path / "empty").mkdir()
    with pytest.raises(RuntimeError, match="no personality"), running(tmp_path, personalities_dir=tmp_path / "empty"):
        pass
