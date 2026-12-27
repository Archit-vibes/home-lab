"""Every folder in `skills/` loads beside the others."""

from pathlib import Path

import pytest

from core.config import ROOT
from tests.fakes.app import running, say


def test_all_shipped_skills_load_together(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    shipped = {path.parent.name for path in (ROOT / "skills").glob("*/skill.yaml")}
    assert shipped >= {"clock", "notes"}
    with running(tmp_path) as client:
        assert client.get("/api/health").status_code == 200
        loaded = {info.skill for info in client.app.state.skills.actions()}  # type: ignore[attr-defined]
    assert loaded == shipped
    assert "skill_skipped" not in caplog.text
    assert "built_in_phrase_taken" not in caplog.text


@pytest.mark.parametrize(
    "said, action",
    [
        ("turn on desk lamp", "smarthome.turn_on"),
        ("turn off desk lamp", "smarthome.turn_off"),
        ("do I have any unread mail", "mail.unread"),
        ("what time is it now", "clock.time"),
        ("note turn off the gas", "notes.add"),
        ("note what time is it now", "notes.add"),
        ("write down do I have any unread mail", "notes.add"),
    ],
)
def test_the_extra_wordings(tmp_path: Path, said: str, action: str) -> None:
    """D-070: the natural wordings run their action, and a note that contains one stays a note."""
    with running(tmp_path) as client:
        assert say(client, said)["action"] == action
