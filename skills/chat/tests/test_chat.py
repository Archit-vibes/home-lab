import shutil
from pathlib import Path

from core.config import ROOT
from tests.fakes.app import query, running, say, shipped_skills


def test_how_are_you_varies_and_every_reply_is_the_active_personality_s(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        for name in ("Jarvis", "Yuki"):
            lines = client.app.state.personalities.get(name.lower()).replies["how are you"]  # type: ignore[attr-defined]
            heard = {say(client, f"{name}, how are you")["reply"] for _ in range(30)}
            assert heard <= set(lines) and len(heard) >= 2
            monologues = client.app.state.personalities.get(name.lower()).replies["tell me a monologue"]  # type: ignore[attr-defined]
            assert say(client, "tell me a monologue")["reply"] in monologues


def test_a_personality_without_the_line_says_so(tmp_path: Path) -> None:
    personalities = tmp_path / "personalities"
    shutil.copytree(ROOT / "personalities" / "jarvis", personalities / "jarvis")
    file = personalities / "jarvis" / "personality.yaml"
    file.write_text(file.read_text(encoding="utf-8").split("replies:")[0] + "replies: {}\n", encoding="utf-8")
    with running(tmp_path, personalities_dir=personalities) as client:
        assert say(client, "how are you")["reply"] == "I have nothing to say to that yet."


def test_a_real_command_gives_the_same_data_in_every_personality(tmp_path: Path) -> None:
    """R-063."""
    with running(tmp_path, skills_dir=shipped_skills(tmp_path)) as client:
        say(client, "note buy milk")
        replies = [say(client, f"{name}, read my last note")["reply"] for name in ("Jarvis", "Yuki")]
        assert replies == ["Your last note: buy milk"] * 2
        assert len(query(client, "SELECT * FROM notes")) == 1
