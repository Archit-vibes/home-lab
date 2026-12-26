"""The core names no feature and imports no skill (R-005, R-006)."""

import re

from core.config import ROOT


def test_core_names_no_feature() -> None:
    files = [p for p in (ROOT / "core").rglob("*") if p.is_file() and p.suffix in (".py", ".sql")]
    assert files
    for path in files:
        found = re.search(r"notes|calendar|mail|smarthome", path.read_text(encoding="utf-8"), re.IGNORECASE)
        assert not found, f"{path.relative_to(ROOT)} names a feature: {found.group() if found else ''}"


def test_core_imports_no_skill_or_integration() -> None:
    for path in (ROOT / "core").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(from|import) (skills|integrations|jarvis_skills)\b", text, re.MULTILINE), path


def test_skills_import_only_what_they_may() -> None:
    allowed = r"core\.(context|skills\.api|text|dashboard\.stats)|integrations"
    for path in (ROOT / "skills").rglob("*.py"):
        if "tests" in path.parts:
            continue
        for module in re.findall(r"^\s*from (core\S*|skills\S*) import", path.read_text(encoding="utf-8"), re.M):
            assert re.fullmatch(allowed, module), (path.name, module)
