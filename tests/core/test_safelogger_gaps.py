"""What SafeLogger and the third-party redaction must never let through (contracts section 5)."""

import logging

import pytest

from core.context import SafeLogger
from core.logs import configure_logging


@pytest.mark.parametrize(
    "value",
    [
        "marker words",
        "marker\n",
        "ok\nERROR forged=marker",
        "1marker",
        "-marker",
        "m" + "a" * 64,
        "marker@example",
        "mark\u00e9r",
        "",
        b"marker",
        ["marker"],
        {"marker": 1},
    ],
)
def test_unsafe_values_are_redacted_even_for_a_known_key(caplog: pytest.LogCaptureFixture, value: object) -> None:
    with caplog.at_level(logging.INFO, "jarvis"):
        SafeLogger().info("event", skill=value)
    assert caplog.messages == ["event skill=<redacted>"]


def test_the_longest_safe_value_is_written(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, "jarvis"):
        SafeLogger().warning("event", skill="a" * 64)
    assert caplog.messages == ["event skill=" + "a" * 64]


def test_a_chained_or_grouped_exception_gives_no_message(caplog: pytest.LogCaptureFixture) -> None:
    try:
        try:
            raise KeyError("inner-marker")
        except KeyError as exc:
            raise ExceptionGroup("outer-marker", [ValueError("member-marker")]) from exc
    except ExceptionGroup as exc:
        exc.add_note("note-marker")
        with caplog.at_level(logging.ERROR, "jarvis"):
            SafeLogger().exception("failed", exc)
    assert "error_type=ExceptionGroup" in caplog.text
    assert "marker" not in caplog.text


def test_an_exception_never_raised_has_no_frames_and_no_message(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.ERROR, "jarvis"):
        SafeLogger().exception("failed", RuntimeError("marker"))
    assert caplog.messages == ["failed error_type=RuntimeError at="]


@pytest.mark.parametrize("name", ["jarvis.child", "some.library"])
def test_other_loggers_lose_message_arguments_and_traceback(caplog: pytest.LogCaptureFixture, name: str) -> None:
    configure_logging()
    configure_logging()  # safe to repeat: still one record, redacted once
    with caplog.at_level(logging.ERROR, name):
        try:
            raise ValueError("exception-marker")
        except ValueError:
            logging.getLogger(name).exception("%(a)s message-marker", {"a": "argument-marker"}, stack_info=True)
    [record] = caplog.records
    formatted = logging.Formatter().format(record)
    assert f"third_party logger={name}" in formatted
    assert "error_type=ValueError" in formatted
    assert "marker" not in formatted
