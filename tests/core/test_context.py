import asyncio
import logging
from datetime import UTC, datetime

import httpx
import pytest

from core.context import HttpClient, SafeLogger, ServiceError, ServiceOffline, ServiceTimeout, iso_utc
from core.text import normalize, words


def test_safe_logger_writes_only_what_is_safe(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="jarvis")
    SafeLogger().info(
        "saved",
        skill="notes",
        status="ok",
        count=3,
        ratio=0.5,
        done=True,
        none=None,
        text="secret",
        action="two words",
        folder="x\nforged line",
        code="a" * 65,
        error_type={"a": "secret"},
    )
    assert caplog.messages == [
        "saved skill=notes status=ok count=3 ratio=0.5 done=True none=None text=<redacted> action=<redacted> "
        "folder=<redacted> code=<redacted> error_type=<redacted>"
    ]


def test_exception_has_type_and_frames_but_no_message(caplog: pytest.LogCaptureFixture) -> None:
    try:
        raise ValueError("secret")
    except ValueError as exc:
        SafeLogger().exception("failed", exc, skill="notes")
    assert caplog.messages[0].startswith("failed skill=notes error_type=ValueError at=")
    assert "test_context.py:" in caplog.messages[0]
    assert "secret" not in caplog.text


def client_answering(answer: object, timeout_s: float = 0.2) -> HttpClient:
    async def handle(request: httpx.Request) -> httpx.Response:
        if answer == "slow":
            await asyncio.sleep(5)
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(302, headers={"Location": "http://elsewhere"})

    return HttpClient(timeout_s, httpx.MockTransport(handle))


async def test_redirects_are_not_followed() -> None:
    client = client_answering("redirect")
    assert (await client.request("GET", "http://service")).status_code == 302
    await client.close()


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        ("slow", ServiceTimeout),
        (httpx.ReadTimeout("x"), ServiceTimeout),
        (httpx.ConnectError("x"), ServiceOffline),
        (httpx.RemoteProtocolError("x"), ServiceOffline),
    ],
)
async def test_failures_become_service_errors(answer: object, error: type[ServiceError]) -> None:
    client = client_answering(answer)
    with pytest.raises(error):
        await client.request("GET", "http://service")
    await client.close()


def test_normalize() -> None:
    assert normalize("  What   IS the Date?! ") == "what's the date"
    assert normalize("Read, my last-note.") == "read my last note"
    assert normalize("'quoted' don\u2019t") == "quoted don't"
    assert normalize("Jarvis,note C++ 5:30") == "jarvis note c 5 30"
    assert normalize("''' a' 'b") == "a b"
    assert normalize("...") == ""
    assert [(w.norm, w.start, w.end) for w in words("a - B!")] == [("a", 0, 1), ("b", 4, 5)]


def test_times_are_whole_seconds_so_text_order_is_time_order() -> None:
    early = iso_utc(datetime(2027, 1, 1, 4, 30, 0, 999_999, tzinfo=UTC))
    late = iso_utc(datetime(2027, 1, 1, 4, 30, 1, tzinfo=UTC))
    assert (early, late) == ("2027-01-01T04:30:00Z", "2027-01-01T04:30:01Z")
    assert early < late
