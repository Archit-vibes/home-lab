"""`scripts/check.py` when things go wrong: silent failures, odd output and a bad health answer."""

import sys

import pytest

from scripts import check


def test_a_silent_failure_is_still_shown_as_failed(capsys: pytest.CaptureFixture[str]) -> None:
    assert not check.run_parallel([check.Check("mute", [sys.executable, "-c", "raise SystemExit(1)"])])
    assert "FAIL  mute" in capsys.readouterr().out


def test_output_that_is_not_utf8_does_not_hide_the_result() -> None:
    code = "import sys; sys.stdout.buffer.write(b'\\xff\\x81 broke\\n'); sys.exit(1)"
    result = check.run(check.Check("bytes", [sys.executable, "-c", code]))
    assert not result.passed
    assert "broke" in result.output


def test_a_failure_shows_only_the_end_of_long_output(capsys: pytest.CaptureFixture[str]) -> None:
    lines = [f"line{number}." for number in range(200)]
    check.show(check.Result("long", False, 0, "\n".join(lines)))
    shown = capsys.readouterr().out.split()
    assert "line199." in shown
    assert "line0." not in shown


HEALTH = '{"status":"ok","version":"abc"}'
PAGE = '<div id="root"></div>'


@pytest.mark.parametrize(
    ("answers", "passed"),
    [
        ({"/api/health": (200, HEALTH), "/": (200, PAGE)}, True),
        ({"/api/health": (200, HEALTH.replace("abc", "old")), "/": (200, PAGE)}, False),
        ({"/api/health": (200, HEALTH), "/": (200, "<html>not the app</html>")}, False),
        ({"/api/health": (200, "<html>"), "/": (200, PAGE)}, False),
        ({"/api/health": OSError("refused"), "/": (200, PAGE)}, False),
        ({"/api/health": (200, HEALTH), "/": OSError("refused")}, False),
    ],
)
def test_the_app_must_answer_health_and_the_page(
    monkeypatch: pytest.MonkeyPatch, answers: dict[str, tuple[int, str] | OSError], passed: bool
) -> None:
    def fetch(path: str) -> tuple[int, str]:
        answer = answers[path]
        if isinstance(answer, OSError):
            raise answer
        return answer

    monkeypatch.setattr(check, "fetch", fetch)
    assert check.request_app("abc").passed is passed
