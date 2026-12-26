"""Every folder in `skills/` loads beside the others."""

from pathlib import Path

import pytest

from core.config import ROOT
from tests.fakes.app import running


def test_all_shipped_skills_load_together(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    shipped = {path.parent.name for path in (ROOT / "skills").glob("*/skill.yaml")}
    assert shipped >= {"clock", "notes"}
    with running(tmp_path) as client:
        assert client.get("/api/health").status_code == 200
        loaded = {info.skill for info in client.app.state.skills.actions()}  # type: ignore[attr-defined]
    assert loaded == shipped
    assert "skill_skipped" not in caplog.text
    assert "built_in_phrase_taken" not in caplog.text
