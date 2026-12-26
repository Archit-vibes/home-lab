"""`scripts/check.py --browser`: the browser tests run beside the other checks, on the page the web build made."""

import sys
from pathlib import Path

import pytest

from scripts import check
from tests.browser import conftest


def python(code: str, name: str, after: str | None = None) -> check.Check:
    return check.Check(name, [sys.executable, "-c", code], after=after)


def chosen(monkeypatch: pytest.MonkeyPatch, argv: list[str]) -> list[check.Check]:
    given: list[check.Check] = []

    def fake(checks: list[check.Check]) -> bool:
        given.extend(checks)
        return True

    monkeypatch.setattr(check, "run_parallel", fake)
    assert check.main(argv) == 0
    return given


def test_the_browser_tests_run_only_when_asked_for(monkeypatch: pytest.MonkeyPatch) -> None:
    assert "browser tests" not in [step.name for step in chosen(monkeypatch, [])]
    browser = chosen(monkeypatch, ["--browser"])[-1]
    assert browser.name == "browser tests"
    assert browser.command[1:] == ["-m", "pytest", "-m", "browser"]
    assert browser.after == "web build"
    assert browser.env and browser.env[conftest.WEB_DIR] == str(check.ROOT / "web" / "dist")


def test_a_check_waits_for_the_one_it_needs(tmp_path: Path) -> None:
    made = (tmp_path / "made").as_posix()
    results = check.run_together(
        [
            python(f"import time; time.sleep(0.5); open('{made}', 'w').close()", "build"),
            python(f"open('{made}').close()", "uses it", after="build"),
        ]
    )
    assert [result.passed for result in results] == [True, True]


def test_a_check_is_not_run_when_the_one_it_needs_failed(tmp_path: Path) -> None:
    made = tmp_path / "ran"
    build, browser = check.run_together(
        [
            python("raise SystemExit(1)", "build"),
            python(f"open('{made.as_posix()}', 'w').close()", "browser", after="build"),
        ]
    )
    assert not build.passed and not browser.passed
    assert "not run: build failed" in browser.output
    assert not made.exists()


def test_the_browser_tests_use_a_page_that_is_already_built(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv(conftest.WEB_DIR, raising=False)
    assert conftest.given_web() is None
    monkeypatch.setenv(conftest.WEB_DIR, str(tmp_path))
    with pytest.raises(AssertionError, match=r"no index\.html"):
        conftest.given_web()
    (tmp_path / "index.html").touch()
    assert conftest.given_web() == tmp_path
